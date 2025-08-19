"""
Integration tests for Phase 5: Scheduler & Automation.

Tests the complete scheduler-driven trading system with:
- Bar-close driven execution
- Health monitoring
- Recovery and idempotency
- Process management
"""
from __future__ import annotations

import asyncio
import sqlite3
import tempfile
import pytest
from pathlib import Path
from datetime import datetime, timezone

from scheduler.trading_scheduler import TradingScheduler, BarProcessingResult
from scheduler.bar_processor import BarProcessor
from utils.health.checks import HealthChecker, HealthStatus
from utils.recovery.recovery_manager import RecoveryManager
from utils.recovery.idempotency_guard import IdempotencyGuard, TransactionState

# Import all the repositories and components
from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository
from database.repositories.executions_repository import ExecutionsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository

from trading.signal_processor import SignalProcessor
from trading.paper_execution import PaperExecution
from trading.paper_portfolio import PaperPortfolio
from trading.paper_accounting import PaperAccounting


@pytest.fixture
def temp_db():
    """Create a temporary database for testing"""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name
    
    # Initialize schema
    schema_path = Path('trading-bot-v2/database/schema.sql')
    schema_sql = schema_path.read_text(encoding='utf-8')
    
    conn = sqlite3.connect(db_path)
    conn.executescript(schema_sql)
    conn.commit()
    
    yield conn
    
    conn.close()
    Path(db_path).unlink()


@pytest.fixture
def bar_processor(temp_db):
    """Create a bar processor with all dependencies"""
    # Initialize repositories
    bars_repo = BarsRepository(temp_db)
    exec_repo = ExecutionsRepository(temp_db)
    sig_repo = SignalsRepository(temp_db)
    ord_repo = OrdersRepository(temp_db)
    fill_repo = FillsRepository(temp_db)
    pos_repo = PositionsRepository(temp_db)
    port_repo = PortfolioRepository(temp_db)
    
    # Initialize trading components
    signal_proc = SignalProcessor(kelly_fraction=0.25, use_model_inference=False)
    executor = PaperExecution(slippage_bps=5, fee_bps=10)
    portfolio = PaperPortfolio(initial_cash=10000.0)
    accounting = PaperAccounting()
    
    # Create bar processor
    processor = BarProcessor(
        bars_repo=bars_repo,
        exec_repo=exec_repo,
        sig_repo=sig_repo,
        ord_repo=ord_repo,
        fill_repo=fill_repo,
        pos_repo=pos_repo,
        port_repo=port_repo,
        signal_processor=signal_proc,
        executor=executor,
        portfolio=portfolio,
        accounting=accounting,
        symbol="BTCUSD"
    )
    
    return processor


def create_test_bar(symbol="BTCUSD", close_price=50000.0, end_time="2024-01-01T04:00:00Z"):
    """Create a test bar"""
    return {
        'symbol': symbol,
        'timeframe': '4h',
        'open': close_price - 100,
        'high': close_price + 50,
        'low': close_price - 150,
        'close': close_price,
        'volume': 1000.0,
        'end_time_utc': end_time
    }


@pytest.mark.asyncio
async def test_scheduler_basic_functionality(bar_processor):
    """Test basic scheduler functionality"""
    # Create scheduler
    scheduler = TradingScheduler(
        on_bar_close=bar_processor.process_bar,
        max_concurrent_bars=1,
        processing_timeout_seconds=10.0
    )
    
    # Start scheduler
    await scheduler.start()
    assert scheduler.is_running()
    
    # Process a test bar
    test_bar = create_test_bar()
    result = await scheduler.process_bar(test_bar)
    
    assert result.success
    assert result.bar_key == ("BTCUSD", "4h", "2024-01-01T04:00:00Z")
    
    # Stop scheduler
    await scheduler.stop()
    assert not scheduler.is_running()


@pytest.mark.asyncio
async def test_idempotency_protection(bar_processor):
    """Test idempotency protection prevents duplicate processing"""
    scheduler = TradingScheduler(
        on_bar_close=bar_processor.process_bar,
        max_concurrent_bars=1
    )
    
    await scheduler.start()
    
    # Process same bar twice
    test_bar = create_test_bar()
    
    result1 = await scheduler.process_bar(test_bar)
    result2 = await scheduler.process_bar(test_bar)
    
    assert result1.success
    assert result2.success
    
    # Second processing should be skipped due to idempotency
    assert result1.bar_key == result2.bar_key
    
    await scheduler.stop()


def test_health_checker_functionality(temp_db):
    """Test health checker functionality"""
    # Create health checker
    health_checker = HealthChecker(
        db_path=temp_db.execute("PRAGMA database_list").fetchone()[2],  # Get DB path
        min_free_disk_gb=0.1,  # Low threshold for testing
        max_bar_age_minutes=60
    )
    
    # Run all health checks
    results = health_checker.check_all()
    
    assert 'disk_space' in results
    assert 'system_resources' in results
    assert 'database' in results
    assert 'process_health' in results
    
    # Check overall health
    overall_status = health_checker.get_overall_health(results)
    assert overall_status in [HealthStatus.HEALTHY, HealthStatus.WARNING]
    
    # Test health report formatting
    report = health_checker.format_health_report(results)
    assert "Paper Trading System Health Report" in report
    assert "Overall Status:" in report


def test_recovery_manager_functionality(temp_db):
    """Test recovery manager functionality"""
    # Insert some test data
    temp_db.execute("""
        INSERT INTO bars (symbol, timeframe, open, high, low, close, volume, end_time_utc)
        VALUES ('BTCUSD', '4h', 49900, 50100, 49800, 50000, 1000, '2024-01-01T04:00:00Z')
    """)
    temp_db.execute("""
        INSERT INTO executions (symbol, timeframe, bar_end_time_utc, signal_id)
        VALUES ('BTCUSD', '4h', '2024-01-01T04:00:00Z', NULL)
    """)
    temp_db.commit()
    
    # Create recovery manager
    recovery_manager = RecoveryManager(
        db_connection=temp_db,
        symbol="BTCUSD",
        timeframe="4h",
        initial_capital=10000.0
    )
    
    # Perform recovery
    recovery_state = recovery_manager.recover_system_state()
    
    assert recovery_state.portfolio_state.cash == 10000.0
    assert len(recovery_state.features_history) >= 0
    assert recovery_state.last_processed_bar is not None
    
    # Validate recovery state
    is_valid = recovery_manager.validate_recovery_state(recovery_state)
    assert is_valid


def test_idempotency_guard_functionality(temp_db):
    """Test enhanced idempotency guard"""
    guard = IdempotencyGuard(temp_db)
    
    # Create test bar
    test_bar = create_test_bar()
    
    # Start transaction
    transaction_id = guard.start_transaction(test_bar)
    assert transaction_id is not None
    
    # Update transaction state
    success = guard.update_transaction_state(
        transaction_id, TransactionState.SIGNAL_GENERATED, signal_id=1
    )
    assert success
    
    # Get transaction record
    record = guard.get_transaction_record(transaction_id)
    assert record is not None
    assert record.state == TransactionState.SIGNAL_GENERATED
    assert record.signal_id == 1
    
    # Complete transaction
    success = guard.update_transaction_state(
        transaction_id, TransactionState.COMPLETED
    )
    assert success
    
    # Try to start same transaction again (should return None)
    duplicate_id = guard.start_transaction(test_bar)
    assert duplicate_id is None


@pytest.mark.asyncio
async def test_error_handling_and_recovery(bar_processor):
    """Test error handling and recovery scenarios"""
    # Create a scheduler
    scheduler = TradingScheduler(
        on_bar_close=bar_processor.process_bar,
        processing_timeout_seconds=1.0  # Short timeout for testing
    )
    
    await scheduler.start()
    
    # Test with valid bar
    valid_bar = create_test_bar()
    result = await scheduler.process_bar(valid_bar)
    assert result.success
    
    # Test scheduler statistics
    stats = scheduler._get_stats()
    assert stats['bars_processed'] >= 1
    assert stats['bars_failed'] == 0
    
    await scheduler.stop()


@pytest.mark.asyncio
async def test_concurrent_processing_limits(bar_processor):
    """Test concurrent processing limits"""
    scheduler = TradingScheduler(
        on_bar_close=bar_processor.process_bar,
        max_concurrent_bars=2  # Allow 2 concurrent bars
    )
    
    await scheduler.start()
    
    # Create multiple test bars
    bars = [
        create_test_bar(end_time="2024-01-01T04:00:00Z"),
        create_test_bar(end_time="2024-01-01T08:00:00Z"),
        create_test_bar(end_time="2024-01-01T12:00:00Z")
    ]
    
    # Process bars concurrently
    tasks = [scheduler.process_bar(bar) for bar in bars]
    results = await asyncio.gather(*tasks)
    
    # All should succeed
    assert all(result.success for result in results)
    
    await scheduler.stop()


def test_state_recovery_integration(bar_processor, temp_db):
    """Test complete state recovery integration"""
    # Insert some historical data
    temp_db.execute("""
        INSERT INTO bars (symbol, timeframe, open, high, low, close, volume, end_time_utc)
        VALUES ('BTCUSD', '4h', 49000, 50000, 48500, 49500, 1500, '2024-01-01T00:00:00Z')
    """)
    temp_db.execute("""
        INSERT INTO bars (symbol, timeframe, open, high, low, close, volume, end_time_utc)
        VALUES ('BTCUSD', '4h', 49500, 50500, 49000, 50000, 1200, '2024-01-01T04:00:00Z')
    """)
    temp_db.commit()
    
    # Perform state recovery
    recovery_successful = bar_processor.recover_state()
    assert recovery_successful
    
    # Check that features history was rebuilt
    portfolio_state = bar_processor.get_portfolio_state()
    assert portfolio_state['features_history_length'] > 0
    assert portfolio_state['cash'] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
