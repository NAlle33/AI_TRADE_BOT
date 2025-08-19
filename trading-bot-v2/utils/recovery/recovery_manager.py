"""
Recovery Manager for Paper Trading System.

This module provides comprehensive recovery and idempotency management for:
- Restart scenarios with partial state recovery
- Portfolio state reconstruction from database
- Feature history rebuilding for model inference
- Orphaned transaction cleanup
- State consistency validation
"""
from __future__ import annotations

import sqlite3
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone
from dataclasses import dataclass

from database.repositories.bars_repository import BarsRepository
from database.repositories.executions_repository import ExecutionsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository

from trading.paper_portfolio import PaperPortfolio, PortfolioState
from utils.logging.trade_logger import get_logger


@dataclass
class RecoveryState:
    """State information recovered from database"""
    portfolio_state: PortfolioState
    features_history: List[float]
    last_processed_bar: Optional[Dict[str, Any]]
    orphaned_transactions: List[Dict[str, Any]]
    consistency_issues: List[str]


class RecoveryManager:
    """
    Manages system recovery and state reconstruction after restarts.
    
    Provides functionality to:
    1. Reconstruct portfolio state from database records
    2. Rebuild feature history for model inference
    3. Identify and clean up orphaned transactions
    4. Validate data consistency
    5. Resume processing from the correct point
    """
    
    def __init__(
        self,
        db_connection: sqlite3.Connection,
        symbol: str,
        timeframe: str = "4h",
        initial_capital: float = 10000.0,
        features_history_size: int = 20
    ):
        """
        Initialize recovery manager.
        
        Args:
            db_connection: Database connection
            symbol: Trading symbol
            timeframe: Bar timeframe
            initial_capital: Initial portfolio capital
            features_history_size: Number of historical closes to maintain
        """
        self.conn = db_connection
        self.symbol = symbol
        self.timeframe = timeframe
        self.initial_capital = initial_capital
        self.features_history_size = features_history_size
        
        # Initialize repositories
        self.bars_repo = BarsRepository(db_connection)
        self.exec_repo = ExecutionsRepository(db_connection)
        self.sig_repo = SignalsRepository(db_connection)
        self.ord_repo = OrdersRepository(db_connection)
        self.fill_repo = FillsRepository(db_connection)
        self.pos_repo = PositionsRepository(db_connection)
        self.port_repo = PortfolioRepository(db_connection)
        
        self.logger = get_logger()

    def recover_system_state(self) -> RecoveryState:
        """
        Perform comprehensive system state recovery.
        
        Returns:
            RecoveryState with reconstructed system state
        """
        self.logger.info("starting_system_recovery", extra={"extra": {
            "symbol": self.symbol,
            "timeframe": self.timeframe
        }})
        
        # 1. Validate database consistency
        consistency_issues = self._validate_database_consistency()
        
        # 2. Clean up orphaned transactions
        orphaned_transactions = self._identify_orphaned_transactions()
        self._cleanup_orphaned_transactions(orphaned_transactions)
        
        # 3. Reconstruct portfolio state
        portfolio_state = self._reconstruct_portfolio_state()
        
        # 4. Rebuild features history
        features_history = self._rebuild_features_history()
        
        # 5. Find last processed bar
        last_processed_bar = self._get_last_processed_bar()
        
        recovery_state = RecoveryState(
            portfolio_state=portfolio_state,
            features_history=features_history,
            last_processed_bar=last_processed_bar,
            orphaned_transactions=orphaned_transactions,
            consistency_issues=consistency_issues
        )
        
        self.logger.info("system_recovery_completed", extra={"extra": {
            "portfolio_cash": portfolio_state.cash,
            "position_count": len(portfolio_state.positions),
            "features_history_length": len(features_history),
            "orphaned_transactions": len(orphaned_transactions),
            "consistency_issues": len(consistency_issues)
        }})
        
        return recovery_state

    def _validate_database_consistency(self) -> List[str]:
        """Validate database consistency and identify issues"""
        issues = []
        
        try:
            # Check for bars without corresponding executions that should have them
            cursor = self.conn.execute("""
                SELECT b.symbol, b.timeframe, b.end_time_utc
                FROM bars b
                LEFT JOIN executions e ON b.symbol = e.symbol 
                    AND b.timeframe = e.timeframe 
                    AND b.end_time_utc = e.bar_end_time_utc
                WHERE b.symbol = ? AND b.timeframe = ? AND e.id IS NULL
                ORDER BY b.end_time_utc
            """, (self.symbol, self.timeframe))
            
            unprocessed_bars = cursor.fetchall()
            if unprocessed_bars:
                issues.append(f"Found {len(unprocessed_bars)} bars without execution records")
            
            # Check for signals without corresponding orders
            cursor = self.conn.execute("""
                SELECT s.id, s.signal_type, s.confidence
                FROM signals s
                JOIN bars b ON s.bar_id = b.id
                LEFT JOIN orders o ON s.id = o.signal_id
                WHERE b.symbol = ? AND b.timeframe = ? AND o.id IS NULL
            """, (self.symbol, self.timeframe))
            
            orphaned_signals = cursor.fetchall()
            if orphaned_signals:
                issues.append(f"Found {len(orphaned_signals)} signals without orders")
            
            # Check for orders without fills
            cursor = self.conn.execute("""
                SELECT o.id, o.side, o.qty, o.status
                FROM orders o
                JOIN signals s ON o.signal_id = s.id
                JOIN bars b ON s.bar_id = b.id
                LEFT JOIN fills f ON o.id = f.order_id
                WHERE b.symbol = ? AND b.timeframe = ? AND o.status = 'FILLED' AND f.id IS NULL
            """, (self.symbol, self.timeframe))
            
            unfilled_orders = cursor.fetchall()
            if unfilled_orders:
                issues.append(f"Found {len(unfilled_orders)} filled orders without fill records")
            
        except Exception as e:
            issues.append(f"Database consistency check failed: {str(e)}")
        
        return issues

    def _identify_orphaned_transactions(self) -> List[Dict[str, Any]]:
        """Identify orphaned or incomplete transactions"""
        orphaned = []
        
        try:
            # Find executions marked but with incomplete signal/order/fill chain
            cursor = self.conn.execute("""
                SELECT e.symbol, e.timeframe, e.bar_end_time_utc, e.signal_id,
                       s.id as signal_exists, o.id as order_exists, f.id as fill_exists
                FROM executions e
                LEFT JOIN signals s ON e.signal_id = s.id
                LEFT JOIN orders o ON s.id = o.signal_id
                LEFT JOIN fills f ON o.id = f.order_id
                WHERE e.symbol = ? AND e.timeframe = ? AND e.signal_id IS NOT NULL
            """, (self.symbol, self.timeframe))
            
            for row in cursor.fetchall():
                symbol, timeframe, bar_end_time, signal_id, signal_exists, order_exists, fill_exists = row
                
                if signal_id and not signal_exists:
                    orphaned.append({
                        'type': 'missing_signal',
                        'bar_key': (symbol, timeframe, bar_end_time),
                        'signal_id': signal_id
                    })
                elif signal_exists and not order_exists:
                    orphaned.append({
                        'type': 'missing_order',
                        'bar_key': (symbol, timeframe, bar_end_time),
                        'signal_id': signal_id
                    })
                elif order_exists and not fill_exists:
                    orphaned.append({
                        'type': 'missing_fill',
                        'bar_key': (symbol, timeframe, bar_end_time),
                        'signal_id': signal_id
                    })
            
        except Exception as e:
            self.logger.error("failed_to_identify_orphaned_transactions", extra={"extra": {
                "error": str(e)
            }})
        
        return orphaned

    def _cleanup_orphaned_transactions(self, orphaned_transactions: List[Dict[str, Any]]) -> None:
        """Clean up orphaned transactions"""
        if not orphaned_transactions:
            return
        
        self.logger.info("cleaning_up_orphaned_transactions", extra={"extra": {
            "count": len(orphaned_transactions)
        }})
        
        for orphan in orphaned_transactions:
            try:
                if orphan['type'] == 'missing_signal':
                    # Remove execution record for missing signal
                    bar_key = orphan['bar_key']
                    self.conn.execute(
                        "DELETE FROM executions WHERE symbol=? AND timeframe=? AND bar_end_time_utc=?",
                        bar_key
                    )
                    self.logger.info("removed_orphaned_execution", extra={"extra": {
                        "bar_key": bar_key,
                        "reason": "missing_signal"
                    }})
                
                # For missing orders/fills, we could either:
                # 1. Remove the execution record to allow reprocessing
                # 2. Create synthetic records to maintain consistency
                # For now, we'll log them but not auto-fix to avoid data corruption
                
            except Exception as e:
                self.logger.error("failed_to_cleanup_orphaned_transaction", extra={"extra": {
                    "orphan": orphan,
                    "error": str(e)
                }})
        
        self.conn.commit()

    def _reconstruct_portfolio_state(self) -> PortfolioState:
        """Reconstruct portfolio state from database records"""
        try:
            # Get the most recent portfolio snapshot
            cursor = self.conn.execute("""
                SELECT ps.cash, ps.total_value, ps.unrealized_pnl
                FROM portfolio_snapshots ps
                JOIN bars b ON ps.bar_id = b.id
                WHERE b.symbol = ? AND b.timeframe = ?
                ORDER BY b.end_time_utc DESC
                LIMIT 1
            """, (self.symbol, self.timeframe))
            
            snapshot = cursor.fetchone()
            
            if snapshot:
                cash, total_value, unrealized_pnl = snapshot
                self.logger.info("found_portfolio_snapshot", extra={"extra": {
                    "cash": cash,
                    "total_value": total_value,
                    "unrealized_pnl": unrealized_pnl
                }})
            else:
                # No snapshots found, start with initial capital
                cash = self.initial_capital
                self.logger.info("no_portfolio_snapshot_using_initial_capital", extra={"extra": {
                    "initial_capital": self.initial_capital
                }})
            
            # Get current positions
            cursor = self.conn.execute("""
                SELECT symbol, qty, avg_price, realized_pnl, status
                FROM positions
                WHERE symbol = ? AND status = 'OPEN'
            """, (self.symbol,))
            
            positions = {}
            for symbol, qty, avg_price, realized_pnl, status in cursor.fetchall():
                if qty != 0:  # Only include non-zero positions
                    positions[symbol] = {
                        'qty': qty,
                        'avg_price': avg_price,
                        'realized_pnl': realized_pnl
                    }
            
            return PortfolioState(cash=cash, positions=positions)
            
        except Exception as e:
            self.logger.error("failed_to_reconstruct_portfolio_state", extra={"extra": {
                "error": str(e)
            }})
            # Return initial state as fallback
            return PortfolioState(cash=self.initial_capital, positions={})

    def _rebuild_features_history(self) -> List[float]:
        """Rebuild features history from recent bars"""
        try:
            cursor = self.conn.execute("""
                SELECT close
                FROM bars
                WHERE symbol = ? AND timeframe = ?
                ORDER BY end_time_utc DESC
                LIMIT ?
            """, (self.symbol, self.timeframe, self.features_history_size))
            
            # Reverse to get chronological order
            closes = [row[0] for row in cursor.fetchall()][::-1]
            
            self.logger.info("rebuilt_features_history", extra={"extra": {
                "history_length": len(closes),
                "requested_size": self.features_history_size
            }})
            
            return closes
            
        except Exception as e:
            self.logger.error("failed_to_rebuild_features_history", extra={"extra": {
                "error": str(e)
            }})
            return []

    def _get_last_processed_bar(self) -> Optional[Dict[str, Any]]:
        """Get the last successfully processed bar"""
        try:
            cursor = self.conn.execute("""
                SELECT b.symbol, b.timeframe, b.open, b.high, b.low, b.close, 
                       b.volume, b.end_time_utc
                FROM bars b
                JOIN executions e ON b.symbol = e.symbol 
                    AND b.timeframe = e.timeframe 
                    AND b.end_time_utc = e.bar_end_time_utc
                WHERE b.symbol = ? AND b.timeframe = ?
                ORDER BY b.end_time_utc DESC
                LIMIT 1
            """, (self.symbol, self.timeframe))
            
            row = cursor.fetchone()
            if row:
                return {
                    'symbol': row[0],
                    'timeframe': row[1],
                    'open': row[2],
                    'high': row[3],
                    'low': row[4],
                    'close': row[5],
                    'volume': row[6],
                    'end_time_utc': row[7]
                }
            
            return None
            
        except Exception as e:
            self.logger.error("failed_to_get_last_processed_bar", extra={"extra": {
                "error": str(e)
            }})
            return None

    def validate_recovery_state(self, recovery_state: RecoveryState) -> bool:
        """
        Validate the recovered state for consistency.
        
        Args:
            recovery_state: The recovered state to validate
            
        Returns:
            True if state is valid, False otherwise
        """
        try:
            # Basic validation checks
            if recovery_state.portfolio_state.cash < 0:
                self.logger.error("invalid_recovery_state_negative_cash", extra={"extra": {
                    "cash": recovery_state.portfolio_state.cash
                }})
                return False
            
            # Check if positions make sense
            total_position_value = 0
            for symbol, position in recovery_state.portfolio_state.positions.items():
                if position['qty'] < 0:
                    self.logger.error("invalid_recovery_state_negative_position", extra={"extra": {
                        "symbol": symbol,
                        "qty": position['qty']
                    }})
                    return False
                total_position_value += position['qty'] * position['avg_price']
            
            # Check if total value is reasonable
            total_value = recovery_state.portfolio_state.cash + total_position_value
            if total_value <= 0 or total_value > self.initial_capital * 10:  # Sanity check
                self.logger.warning("suspicious_recovery_state_total_value", extra={"extra": {
                    "total_value": total_value,
                    "initial_capital": self.initial_capital
                }})
            
            return True
            
        except Exception as e:
            self.logger.error("recovery_state_validation_failed", extra={"extra": {
                "error": str(e)
            }})
            return False
