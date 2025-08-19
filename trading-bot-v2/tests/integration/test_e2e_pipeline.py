"""
Comprehensive End-to-End Pipeline Tests for Paper Trading System.

Tests the complete workflow from data ingestion to trade execution,
covering both sync and async orchestrators with error scenarios.
"""
from __future__ import annotations

import pytest
import asyncio
import tempfile
import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch, AsyncMock

# Import system components
from dataset.replayer import ReplayMarketDataProvider
from dataset.bar_aggregator import BarAggregator
from trading.real_time_features import RealTimeFeatureEngine, compute_features
from trading.signal_processor import SignalProcessor
from trading.paper_execution import PaperExecution
from trading.paper_portfolio import PaperPortfolio
from trading.paper_accounting import PaperAccounting

from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository
from database.repositories.executions_repository import ExecutionsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository

from scheduler.trading_scheduler import TradingScheduler
from scheduler.bar_processor import BarProcessor
from paper_trading_bot_async import AsyncPaperTradingBot

from utils.logging.trade_logger import get_logger
from utils.time_provider import SystemTimeProvider


class TestE2EPipeline:
    """End-to-end pipeline tests covering the complete trading workflow."""
    
    @pytest.fixture
    def temp_db(self):
        """Create temporary database for testing."""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        # Initialize schema
        conn = sqlite3.connect(db_path)
        with open('trading-bot-v2/database/schema.sql', 'r') as schema_file:
            conn.executescript(schema_file.read())
        conn.close()
        
        yield db_path
        
        # Cleanup
        Path(db_path).unlink(missing_ok=True)
    
    @pytest.fixture
    def test_config(self, temp_db):
        """Create test configuration."""
        return {
            'database': {'path': temp_db},
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'initial_capital': 10000.0,
            'execution': {'slippage_bps': 1.0, 'fee_bps': 2.0},
            'risk': {
                'kelly_fraction': 0.1,
                'max_daily_loss': 0.05,
                'use_kelly': True,
                'max_leverage': 2.0
            },
            'use_model_inference': False  # Use rule-based for testing
        }
    
    def test_complete_sync_pipeline(self, temp_db, test_config):
        """Test complete synchronous pipeline from data to execution."""
        logger = get_logger()
        
        # Initialize database and repositories
        db = DatabaseManager(temp_db).connect()
        bars_repo = BarsRepository(db)
        exec_repo = ExecutionsRepository(db)
        sig_repo = SignalsRepository(db)
        ord_repo = OrdersRepository(db)
        fill_repo = FillsRepository(db)
        pos_repo = PositionsRepository(db)
        port_repo = PortfolioRepository(db)
        
        # Initialize trading components
        aggregator = BarAggregator(timeframe='4h')
        feature_engine = RealTimeFeatureEngine()
        signal_proc = SignalProcessor(
            kelly_fraction=test_config['risk']['kelly_fraction'],
            use_model_inference=False,  # Rule-based for testing
            risk_config=test_config['risk']
        )
        executor = PaperExecution(
            slippage_bps=test_config['execution']['slippage_bps'],
            fee_bps=test_config['execution']['fee_bps']
        )
        portfolio = PaperPortfolio(initial_cash=test_config['initial_capital'])
        accounting = PaperAccounting()
        
        # Create replay data provider
        client = ReplayMarketDataProvider(
            symbol='BTCUSD',
            duration_minutes=4*60 + 10,  # Slightly over 4h to finalize bar
            start_price=50000.0,
            step=10.0,
            start_time_utc="2024-01-01T00:00:00+00:00"
        )
        
        # Process pipeline
        events = client.stream()
        bars_processed = 0
        trades_executed = 0
        
        for bar in aggregator.process(events):
            bars_processed += 1
            
            # 1. Persist bar
            bar_id = bars_repo.insert(bar)
            bar_key = (bar['symbol'], bar['timeframe'], bar['end_time_utc'])
            
            # 2. Check idempotency
            if exec_repo.already_executed(*bar_key):
                continue
            
            # 3. Feature engineering
            feature_engine.add_bar(bar)
            features = feature_engine.get_current_features()
            
            # Fallback to simple features if needed
            if not features:
                features = compute_features([bar['close']])
            
            # 4. Signal generation
            signal_proc.process_bar(bar)
            sig = signal_proc.generate_signal(
                symbol=bar['symbol'],
                bar_end_time_utc=bar['end_time_utc'],
                features=features,
                account_balance=portfolio.state.cash
            )
            
            if not sig:
                exec_repo.mark_executed(*bar_key, signal_id=None)
                continue
            
            # 5. Position sizing
            if sig.position_size_fraction:
                qty = max(0.0, (portfolio.state.cash * sig.position_size_fraction) / bar['close'])
            else:
                qty = max(0.0, (portfolio.state.cash * sig.confidence * 0.1) / bar['close'])
            
            if qty <= 0:
                exec_repo.mark_executed(*bar_key, signal_id=None)
                continue
            
            # 6. Execute trade
            model_output_json = json.dumps(sig.model_output) if sig.model_output else json.dumps(features)
            sig_id = sig_repo.insert(bar_id, sig.signal_type, sig.confidence, model_output_json, 
                                   datetime.now(timezone.utc).isoformat())
            
            side = 'BUY' if sig.signal_type == 'LONG' else 'SELL'
            fill = executor.market_order(symbol='BTCUSD', side=side, qty=qty, ref_price=bar['close'])
            order_id = ord_repo.insert(sig_id, 'BTCUSD', side, qty, fill.fill_price, fill.order.status,
                                     datetime.now(timezone.utc).isoformat())
            fill_repo.insert(order_id, qty, fill.fill_price, fill.fee, datetime.now(timezone.utc).isoformat())
            
            # 7. Update portfolio
            if side == 'BUY':
                portfolio.open_or_add('BTCUSD', qty, fill.fill_price)
                portfolio.withdraw(qty * fill.fill_price + fill.fee)
            else:
                portfolio.reduce_or_close('BTCUSD', qty)
                portfolio.deposit(qty * fill.fill_price - fill.fee)
            
            # 8. Accounting and snapshot
            prices = {'BTCUSD': bar['close']}
            unreal = accounting.mark_to_market(portfolio.state.positions, prices)
            total_value = portfolio.state.cash + unreal
            port_repo.insert_snapshot(bar_id, total_value, portfolio.state.cash, unreal,
                                    exposure=abs(qty * bar['close']),
                                    created_at_utc=datetime.now(timezone.utc).isoformat())
            
            # 9. Mark executed
            exec_repo.mark_executed(*bar_key, signal_id=sig_id)
            trades_executed += 1
            
            logger.info("trade_executed", extra={"extra": {
                "bar_key": bar_key,
                "signal_type": sig.signal_type,
                "qty": qty,
                "price": fill.fill_price,
                "portfolio_value": total_value
            }})
        
        # Verify results
        assert bars_processed > 0, "No bars were processed"
        assert trades_executed > 0, "No trades were executed"
        
        # Verify database state
        bars_count = db.execute("SELECT COUNT(*) FROM bars").fetchone()[0]
        signals_count = db.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
        orders_count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        
        assert bars_count == bars_processed
        assert signals_count == trades_executed
        assert orders_count == trades_executed
        
        # Verify portfolio state
        assert portfolio.state.cash != test_config['initial_capital']  # Should have changed
        
        logger.info("e2e_test_complete", extra={"extra": {
            "bars_processed": bars_processed,
            "trades_executed": trades_executed,
            "final_portfolio_value": total_value
        }})
        
        db.close()
    
    @pytest.mark.asyncio
    async def test_complete_async_pipeline(self, temp_db, test_config):
        """Test complete asynchronous pipeline using AsyncPaperTradingBot."""
        
        # Create temporary config file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            import yaml
            yaml.dump(test_config, f)
            config_path = f.name
        
        try:
            # Initialize async bot
            bot = AsyncPaperTradingBot(config_path=Path(config_path))
            
            # Initialize with replay data
            await bot.initialize(
                use_replay=True,
                duration_minutes=4*60 + 10,
                start_price=50000.0,
                step=10.0,
                start_time_utc="2024-01-01T00:00:00+00:00"
            )
            
            # Run for a short duration
            run_task = asyncio.create_task(bot.run())
            
            # Let it run for a few seconds
            await asyncio.sleep(5)
            
            # Stop the bot
            await bot.stop()
            
            # Wait for run task to complete
            try:
                await asyncio.wait_for(run_task, timeout=5.0)
            except asyncio.TimeoutError:
                run_task.cancel()
            
            # Verify some processing occurred
            stats = bot.scheduler.get_stats() if bot.scheduler else {}
            assert stats.get('bars_processed', 0) > 0, "No bars were processed in async pipeline"
            
        finally:
            # Cleanup
            Path(config_path).unlink(missing_ok=True)
    
    def test_error_recovery_scenarios(self, temp_db, test_config):
        """Test error scenarios and recovery mechanisms."""
        
        # Test database connection failure
        with pytest.raises(Exception):
            DatabaseManager("/invalid/path/database.db").connect()
        
        # Test invalid configuration
        invalid_config = test_config.copy()
        del invalid_config['database']
        
        # This should handle missing config gracefully
        signal_proc = SignalProcessor(kelly_fraction=0.1, use_model_inference=False)
        assert signal_proc is not None
        
        # Test feature engine with insufficient data
        feature_engine = RealTimeFeatureEngine()
        features = feature_engine.get_current_features()
        assert isinstance(features, dict)  # Should return empty dict or simple features
        
        # Test signal processor with invalid features
        sig = signal_proc.generate_signal(
            symbol='BTCUSD',
            bar_end_time_utc='2024-01-01T00:00:00+00:00',
            features={},  # Empty features
            account_balance=10000.0
        )
        # Should handle gracefully (return None or valid signal)
        assert sig is None or hasattr(sig, 'signal_type')
    
    def test_idempotency_enforcement(self, temp_db, test_config):
        """Test that idempotency prevents duplicate processing."""
        
        db = DatabaseManager(temp_db).connect()
        exec_repo = ExecutionsRepository(db)
        
        bar_key = ('BTCUSD', '4h', '2024-01-01T04:00:00+00:00')
        
        # First execution should succeed
        assert not exec_repo.already_executed(*bar_key)
        exec_repo.mark_executed(*bar_key, signal_id=1)
        
        # Second execution should be blocked
        assert exec_repo.already_executed(*bar_key)
        
        db.close()
