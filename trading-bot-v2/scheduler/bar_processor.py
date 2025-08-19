"""
Bar Processing Coordinator - Orchestrates the trading pipeline for each finalized bar.

This component encapsulates the trading logic that was previously in the main loop,
making it reusable and testable while integrating with the scheduler.
"""
from __future__ import annotations

import json
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from database.repositories.bars_repository import BarsRepository
from database.repositories.executions_repository import ExecutionsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository

from trading.real_time_features import compute_features, get_feature_engine
from trading.signal_processor import SignalProcessor
from trading.paper_execution import PaperExecution
from trading.paper_portfolio import PaperPortfolio
from trading.paper_accounting import PaperAccounting

from scheduler.trading_scheduler import BarProcessingResult
from utils.logging.trade_logger import get_logger
from utils.recovery.idempotency_guard import IdempotencyGuard, TransactionState


class BarProcessor:
    """
    Coordinates the execution of the trading pipeline for finalized bars.
    
    This class encapsulates the trading logic that processes each bar through:
    1. Feature computation
    2. Signal generation (with model inference)
    3. Risk management and position sizing
    4. Order execution and portfolio updates
    5. Accounting and persistence
    """
    
    def __init__(
        self,
        # Repositories
        bars_repo: BarsRepository,
        exec_repo: ExecutionsRepository,
        sig_repo: SignalsRepository,
        ord_repo: OrdersRepository,
        fill_repo: FillsRepository,
        pos_repo: PositionsRepository,
        port_repo: PortfolioRepository,
        
        # Trading components
        signal_processor: SignalProcessor,
        executor: PaperExecution,
        portfolio: PaperPortfolio,
        accounting: PaperAccounting,
        
        # Configuration
        symbol: str,
        features_history_size: int = 20
    ):
        """
        Initialize the bar processor with all required components.
        
        Args:
            *_repo: Database repositories for persistence
            signal_processor: Signal generation with model inference
            executor: Paper trading execution engine
            portfolio: Portfolio state management
            accounting: P&L and accounting calculations
            symbol: Trading symbol
            features_history_size: Number of historical closes to keep for features
        """
        # Repositories
        self.bars_repo = bars_repo
        self.exec_repo = exec_repo
        self.sig_repo = sig_repo
        self.ord_repo = ord_repo
        self.fill_repo = fill_repo
        self.pos_repo = pos_repo
        self.port_repo = port_repo
        
        # Trading components
        self.signal_processor = signal_processor
        self.executor = executor
        self.portfolio = portfolio
        self.accounting = accounting
        
        # Configuration
        self.symbol = symbol
        self.features_history_size = features_history_size
        
        # State
        self.features_history = []
        self.logger = get_logger()

        # Enhanced feature engine
        self.feature_engine = get_feature_engine()

        # Enhanced idempotency protection
        self.idempotency_guard = IdempotencyGuard(
            self.bars_repo.conn if hasattr(self.bars_repo, 'conn') else None
        )

    def process_bar(self, bar: Dict[str, Any]) -> BarProcessingResult:
        """
        Process a finalized bar through the complete trading pipeline.
        
        Args:
            bar: Finalized bar data with symbol, timeframe, end_time_utc, OHLCV
            
        Returns:
            BarProcessingResult with processing outcome and metadata
        """
        bar_key = (bar['symbol'], bar['timeframe'], bar['end_time_utc'])
        
        try:
            # 1. Persist bar (idempotent INSERT OR IGNORE)
            bar_id = self.bars_repo.insert(bar)

            # 2. Enhanced idempotency guard - start transaction
            transaction_id = self.idempotency_guard.start_transaction(bar)
            if transaction_id is None:
                # Transaction already completed
                self.logger.info("skip_completed_transaction", extra={"extra": {"bar_key": bar_key}})
                return BarProcessingResult(bar_key=bar_key, success=True)

            # 3. Legacy idempotency check for backward compatibility
            if self.exec_repo.already_executed(*bar_key):
                self.logger.info("skip_duplicate_execution_legacy", extra={"extra": {"bar_key": bar_key}})
                # Mark transaction as completed if legacy check passes
                self.idempotency_guard.update_transaction_state(transaction_id, TransactionState.COMPLETED)
                return BarProcessingResult(bar_key=bar_key, success=True)
            
            # 4. Update signal processor with new bar data
            self.signal_processor.process_bar(bar)

            # 5. Compute features using enhanced feature engine
            self.feature_engine.add_bar(bar)
            feats = self.feature_engine.get_current_features()

            # Backward compatibility: also update simple features history
            self.features_history.append(bar['close'])
            if len(self.features_history) > self.features_history_size:
                self.features_history = self.features_history[-self.features_history_size:]

            # Fallback to simple features if enhanced engine has insufficient data
            if not feats:
                feats = compute_features(self.features_history)

            # 6. Generate signal using model inference or rule-based fallback
            sig = self.signal_processor.generate_signal(
                symbol=bar['symbol'],
                bar_end_time_utc=bar['end_time_utc'],
                features=feats,
                account_balance=self.portfolio.state.cash
            )

            if not sig:
                # Mark both legacy and enhanced idempotency
                self.exec_repo.mark_executed(*bar_key, signal_id=None)
                self.idempotency_guard.update_transaction_state(transaction_id, TransactionState.COMPLETED)
                self.logger.info("no_signal", extra={"extra": {"bar_key": bar_key}})
                return BarProcessingResult(
                    bar_key=bar_key,
                    success=True,
                    signal_generated=False,
                    trade_executed=False
                )
            
            # 7. Position sizing using signal processor's risk management
            qty = self._calculate_position_size(sig, bar['close'])

            if qty <= 0:
                # Mark both legacy and enhanced idempotency
                self.exec_repo.mark_executed(*bar_key, signal_id=None)
                self.idempotency_guard.update_transaction_state(transaction_id, TransactionState.COMPLETED)
                self.logger.info("no_size", extra={"extra": {
                    "bar_key": bar_key,
                    "position_fraction": sig.position_size_fraction
                }})
                return BarProcessingResult(
                    bar_key=bar_key,
                    success=True,
                    signal_generated=True,
                    trade_executed=False
                )
            
            # 8. Persist signal with model output metadata
            model_output_json = json.dumps(sig.model_output) if sig.model_output else json.dumps(feats)
            sig_id = self.sig_repo.insert(
                bar_id, sig.signal_type, sig.confidence, model_output_json,
                datetime.now(timezone.utc).isoformat()
            )

            # Update transaction state: signal generated
            self.idempotency_guard.update_transaction_state(
                transaction_id, TransactionState.SIGNAL_GENERATED, signal_id=sig_id
            )

            # 9. Execute and persist order/fill
            side = 'BUY' if sig.signal_type == 'LONG' else 'SELL'
            fill = self.executor.market_order(
                symbol=self.symbol, side=side, qty=qty, ref_price=bar['close']
            )

            order_id = self.ord_repo.insert(
                sig_id, self.symbol, side, qty, fill.fill_price, fill.order.status,
                datetime.now(timezone.utc).isoformat()
            )

            # Update transaction state: order placed
            self.idempotency_guard.update_transaction_state(
                transaction_id, TransactionState.ORDER_PLACED, order_id=order_id
            )

            fill_id = self.fill_repo.insert(
                order_id, qty, fill.fill_price, fill.fee,
                datetime.now(timezone.utc).isoformat()
            )

            # Update transaction state: order filled
            self.idempotency_guard.update_transaction_state(
                transaction_id, TransactionState.ORDER_FILLED, fill_id=fill_id
            )
            
            # 10. Update portfolio state
            self._update_portfolio(side, qty, fill.fill_price)

            # Update transaction state: portfolio updated
            self.idempotency_guard.update_transaction_state(
                transaction_id, TransactionState.PORTFOLIO_UPDATED
            )

            # 11. Accounting and snapshot
            prices = {self.symbol: bar['close']}
            unreal = self.accounting.mark_to_market(self.portfolio.state.positions, prices)
            total_value = self.portfolio.state.cash + unreal

            self.port_repo.insert_snapshot(
                bar_id, total_value, self.portfolio.state.cash, unreal,
                exposure=abs(qty * bar['close']),
                created_at_utc=datetime.now(timezone.utc).isoformat()
            )

            # 12. Mark executed idempotently (legacy)
            self.exec_repo.mark_executed(*bar_key, signal_id=sig_id)

            # 13. Mark transaction as completed
            self.idempotency_guard.update_transaction_state(
                transaction_id, TransactionState.COMPLETED
            )

            # 14. Enhanced logging with model metadata
            self._log_execution(bar_key, qty, bar['close'], sig)

            return BarProcessingResult(
                bar_key=bar_key,
                success=True,
                signal_generated=True,
                trade_executed=True
            )
            
        except Exception as e:
            # Mark transaction as failed if we have a transaction ID
            if 'transaction_id' in locals():
                self.idempotency_guard.update_transaction_state(
                    transaction_id, TransactionState.FAILED, error_message=str(e)
                )

            self.logger.error("bar_processing_failed", extra={"extra": {
                "bar_key": bar_key,
                "error": str(e),
                "transaction_id": locals().get('transaction_id')
            }}, exc_info=True)

            return BarProcessingResult(
                bar_key=bar_key,
                success=False,
                error_message=str(e)
            )

    def _calculate_position_size(self, sig, close_price: float) -> float:
        """Calculate position size based on signal and risk management"""
        if sig.position_size_fraction:
            # Use risk-adjusted position size from signal processor
            qty = max(0.0, (self.portfolio.state.cash * sig.position_size_fraction) / close_price)
        else:
            # Fallback to simple confidence-based sizing
            qty = max(0.0, (self.portfolio.state.cash * sig.confidence * 0.1) / close_price)
        
        return qty

    def _update_portfolio(self, side: str, qty: float, fill_price: float) -> None:
        """Update portfolio state based on execution"""
        if side == 'BUY':
            self.portfolio.withdraw(qty * fill_price)
            self.portfolio.open_or_add(self.symbol, qty, fill_price)
        else:
            self.portfolio.deposit(qty * fill_price)
            self.portfolio.reduce_or_close(self.symbol, qty)

    def _log_execution(self, bar_key: tuple, qty: float, price: float, sig) -> None:
        """Log execution with enhanced metadata"""
        log_extra = {
            "bar_key": bar_key,
            "qty": qty,
            "price": price,
            "signal_type": sig.signal_type,
            "confidence": sig.confidence,
            "position_fraction": sig.position_size_fraction
        }
        
        if sig.model_output:
            log_extra["model_method"] = sig.model_output.get("method", "unknown")
            if "uncertainty" in sig.model_output:
                log_extra["uncertainty"] = sig.model_output["uncertainty"]
        
        self.logger.info("executed", extra={"extra": log_extra})

    def recover_state(self) -> bool:
        """
        Recover processor state from database after restart.

        Returns:
            True if recovery successful, False otherwise
        """
        try:
            from utils.recovery.recovery_manager import RecoveryManager

            # Create recovery manager
            recovery_manager = RecoveryManager(
                db_connection=self.bars_repo.conn,
                symbol=self.symbol,
                timeframe="4h",  # Assuming 4h timeframe
                initial_capital=10000.0,  # Default, should be configurable
                features_history_size=self.features_history_size
            )

            # Perform recovery
            recovery_state = recovery_manager.recover_system_state()

            # Validate recovery state
            if not recovery_manager.validate_recovery_state(recovery_state):
                self.logger.error("recovery_state_validation_failed")
                return False

            # Apply recovered state
            self.portfolio.state = recovery_state.portfolio_state
            self.features_history = recovery_state.features_history

            # Clean up old transactions
            self.idempotency_guard.cleanup_old_transactions(days_old=7)

            self.logger.info("state_recovery_completed", extra={"extra": {
                "portfolio_cash": self.portfolio.state.cash,
                "position_count": len(self.portfolio.state.positions),
                "features_history_length": len(self.features_history),
                "consistency_issues": len(recovery_state.consistency_issues),
                "orphaned_transactions": len(recovery_state.orphaned_transactions)
            }})

            return True

        except Exception as e:
            self.logger.error("state_recovery_failed", extra={"extra": {
                "error": str(e)
            }}, exc_info=True)
            return False

    def get_portfolio_state(self) -> Dict[str, Any]:
        """Get current portfolio state for monitoring"""
        return {
            'cash': self.portfolio.state.cash,
            'positions': dict(self.portfolio.state.positions),
            'features_history_length': len(self.features_history)
        }

    def cleanup(self) -> None:
        """Clean up resources and perform final state persistence"""
        try:
            self.logger.info("bar_processor_cleanup_started")

            # Clean up old transactions
            if hasattr(self, 'idempotency_guard') and self.idempotency_guard:
                self.idempotency_guard.cleanup_old_transactions(days_old=7)

            # Persist final portfolio state if needed
            if hasattr(self, 'portfolio') and self.portfolio:
                final_state = self.get_portfolio_state()
                self.logger.info("final_portfolio_state", extra={"extra": final_state})

            # Clear features history to free memory
            self.features_history.clear()

            self.logger.info("bar_processor_cleanup_completed")

        except Exception as e:
            self.logger.error("bar_processor_cleanup_failed", extra={"extra": {
                "error": str(e)
            }}, exc_info=True)
