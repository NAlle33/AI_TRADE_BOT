"""
Integration tests for Phase 5 Scheduler & Automation components.

Tests the complete integration of:
- TradingScheduler
- BarProcessor
- AsyncPaperTradingBot
- Health monitoring
- Process management
"""
import pytest
import asyncio
import tempfile
import sqlite3
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timezone

from scheduler.trading_scheduler import TradingScheduler, BarProcessingResult
from scheduler.bar_processor import BarProcessor
from paper_trading_bot_async import AsyncPaperTradingBot
from utils.health.checks import HealthChecker, HealthStatus


class TestTradingSchedulerIntegration:
    """Test TradingScheduler integration with BarProcessor"""
    
    @pytest.fixture
    def mock_bar_processor(self):
        """Create mock bar processor"""
        processor = Mock()
        processor.process_bar.return_value = BarProcessingResult(
            bar_key=("BTC/USD", "4h", "2024-01-01T04:00:00+00:00"),
            success=True,
            signal_generated=True,
            trade_executed=True,
            execution_time_ms=150.0
        )
        return processor
    
    @pytest.fixture
    def scheduler(self, mock_bar_processor):
        """Create TradingScheduler with mock processor"""
        return TradingScheduler(
            on_bar_close=mock_bar_processor.process_bar,
            max_concurrent_bars=1,
            processing_timeout_seconds=5.0,
            enable_health_checks=True
        )
    
    @pytest.mark.asyncio
    async def test_scheduler_startup_shutdown(self, scheduler):
        """Test scheduler startup and shutdown"""
        # Test startup
        await scheduler.start()
        assert scheduler.is_running()
        
        # Test shutdown
        await scheduler.stop()
        assert not scheduler.is_running()
    
    @pytest.mark.asyncio
    async def test_bar_processing_success(self, scheduler, mock_bar_processor):
        """Test successful bar processing"""
        await scheduler.start()
        
        bar = {
            'symbol': 'BTC/USD',
            'timeframe': '4h',
            'end_time_utc': '2024-01-01T04:00:00+00:00',
            'open': 50000.0,
            'high': 51000.0,
            'low': 49000.0,
            'close': 50500.0,
            'volume': 1000.0
        }
        
        result = await scheduler.process_bar(bar)
        
        assert result.success
        assert result.signal_generated
        assert result.trade_executed
        assert result.execution_time_ms > 0
        
        mock_bar_processor.process_bar.assert_called_once_with(bar)
        
        await scheduler.stop()
    
    @pytest.mark.asyncio
    async def test_idempotency_protection(self, scheduler, mock_bar_processor):
        """Test that duplicate bars are not processed"""
        await scheduler.start()
        
        bar = {
            'symbol': 'BTC/USD',
            'timeframe': '4h',
            'end_time_utc': '2024-01-01T04:00:00+00:00',
            'close': 50000.0
        }
        
        # Process bar first time
        result1 = await scheduler.process_bar(bar)
        assert result1.success
        
        # Process same bar again - should be skipped
        result2 = await scheduler.process_bar(bar)
        assert result2.success
        
        # Should only be called once due to idempotency
        assert mock_bar_processor.process_bar.call_count == 1
        
        await scheduler.stop()
    
    @pytest.mark.asyncio
    async def test_processing_timeout(self, mock_bar_processor):
        """Test processing timeout handling"""
        # Mock slow processing
        async def slow_process(bar):
            await asyncio.sleep(10)  # Longer than timeout
            return BarProcessingResult(bar_key=("BTC/USD", "4h", bar['end_time_utc']), success=True)
        
        mock_bar_processor.process_bar = slow_process
        
        scheduler = TradingScheduler(
            on_bar_close=mock_bar_processor.process_bar,
            processing_timeout_seconds=1.0  # Short timeout
        )
        
        await scheduler.start()
        
        bar = {
            'symbol': 'BTC/USD',
            'timeframe': '4h',
            'end_time_utc': '2024-01-01T04:00:00+00:00',
            'close': 50000.0
        }
        
        result = await scheduler.process_bar(bar)
        
        assert not result.success
        assert "timeout" in result.error_message.lower()
        
        await scheduler.stop()


class TestAsyncBotIntegration:
    """Test AsyncPaperTradingBot integration"""
    
    @pytest.fixture
    def temp_config_file(self):
        """Create temporary configuration file"""
        config_content = """
database:
  path: ":memory:"
symbol: "BTC/USD"
timeframe: "4h"
initial_capital: 10000.0
risk:
  kelly_fraction: 0.25
  max_daily_loss: 0.05
  use_kelly: true
  max_leverage: 2.0
execution:
  slippage_bps: 5
  fee_bps: 10
use_model_inference: false
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            f.write(config_content)
            return Path(f.name)
    
    @pytest.mark.asyncio
    async def test_bot_initialization(self, temp_config_file):
        """Test bot initialization with valid config"""
        bot = AsyncPaperTradingBot(config_path=temp_config_file)
        
        with patch('dataset.replayer.ReplayMarketDataProvider'):
            await bot.initialize(use_replay=True, duration_minutes=10)
        
        assert bot.config is not None
        assert bot.db is not None
        assert bot.scheduler is not None
        assert bot.bar_processor is not None
        assert bot.health_checker is not None
        
        await bot.shutdown()
    
    @pytest.mark.asyncio
    async def test_config_validation_error(self, temp_config_file):
        """Test configuration validation with invalid config"""
        # Create invalid config (missing required field)
        invalid_config = """
symbol: "BTC/USD"
timeframe: "4h"
# Missing database, initial_capital, risk, execution sections
"""
        with open(temp_config_file, 'w') as f:
            f.write(invalid_config)
        
        bot = AsyncPaperTradingBot(config_path=temp_config_file)
        
        with pytest.raises((ValueError, RuntimeError)):
            await bot.initialize()
    
    @pytest.mark.asyncio
    async def test_graceful_shutdown(self, temp_config_file):
        """Test graceful shutdown handling"""
        bot = AsyncPaperTradingBot(config_path=temp_config_file)
        
        with patch('dataset.replayer.ReplayMarketDataProvider'):
            await bot.initialize(use_replay=True, duration_minutes=10)
        
        # Test shutdown
        await bot.shutdown()
        
        assert not bot.running
        assert bot.shutdown_event.is_set()


class TestHealthMonitoringIntegration:
    """Test health monitoring integration"""
    
    @pytest.fixture
    def temp_db_path(self):
        """Create temporary database"""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        
        # Initialize with basic schema
        conn = sqlite3.connect(db_path)
        conn.execute("""
            CREATE TABLE bars (
                id INTEGER PRIMARY KEY,
                symbol TEXT,
                timeframe TEXT,
                end_time_utc TEXT,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL
            )
        """)
        conn.commit()
        conn.close()
        
        return db_path
    
    def test_health_checker_all_systems_healthy(self, temp_db_path):
        """Test health checker with all systems healthy"""
        checker = HealthChecker(
            db_path=temp_db_path,
            min_free_disk_gb=0.1,  # Low threshold for testing
            max_bar_age_minutes=300,
            max_cpu_percent=95.0,   # High threshold for testing
            max_memory_percent=95.0
        )
        
        results = checker.check_all()
        overall_status = checker.get_overall_health(results)
        
        # Should have results for all checks
        expected_checks = {'disk_space', 'system_resources', 'database', 'last_bar_age', 'process_health'}
        assert set(results.keys()) == expected_checks
        
        # Most checks should be healthy (bar age might be warning due to empty DB)
        healthy_checks = [name for name, result in results.items() if result.status == HealthStatus.HEALTHY]
        assert len(healthy_checks) >= 3
    
    def test_health_report_formatting(self, temp_db_path):
        """Test health report formatting"""
        checker = HealthChecker(db_path=temp_db_path)
        results = checker.check_all()
        
        report = checker.format_health_report(results)
        
        assert "Paper Trading System Health Report" in report
        assert "Overall Status:" in report
        assert "✅" in report or "⚠️" in report or "❌" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
