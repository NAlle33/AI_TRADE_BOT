"""
Tests for PerformanceScheduler class.
"""
import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass

from .performance_scheduler import PerformanceScheduler, PerformanceSummaryData
from .alert_manager import AlertManager, Alert, AlertType, AlertPriority


@pytest.fixture
def mock_alert_manager():
    """Create a mock AlertManager for testing."""
    mock_manager = Mock(spec=AlertManager)
    mock_manager.config = {
        'performance_alerts': {
            'enabled': True,
            'daily_summary_time': '23:59',
            'weekly_summary_day': 'sunday'
        }
    }
    mock_manager.send_alert = AsyncMock(return_value=True)
    return mock_manager


@pytest.fixture
def mock_portfolio_accountant():
    """Create a mock PortfolioAccountant for testing."""
    mock_accountant = Mock()
    mock_accountant.get_performance_summary.return_value = {
        'initial_capital': 10000.0,
        'current_value': 10500.0,
        'total_return_percent': 5.0,
        'sharpe_ratio': 1.2,
        'sortino_ratio': 1.5,
        'max_drawdown': 0.02,
        'volatility': 0.15,
        'var_95': 0.025,
        'win_rate': 65.0,
        'total_trades': 10
    }
    
    # Mock trade history
    mock_trade = Mock()
    mock_trade.symbol = 'BTCUSD'
    mock_trade.side = 'LONG'
    mock_trade.quantity = 1.0
    mock_trade.entry_price = 50000.0
    mock_trade.exit_price = 51000.0
    mock_trade.pnl = 1000.0
    mock_trade.timestamp = datetime.now(timezone.utc)
    
    mock_accountant.trade_history = [mock_trade]
    return mock_accountant


@pytest.fixture
def performance_scheduler(mock_alert_manager, mock_portfolio_accountant):
    """Create a PerformanceScheduler instance for testing."""
    with patch('alerts.performance_scheduler.APSCHEDULER_AVAILABLE', True):
        scheduler = PerformanceScheduler(mock_alert_manager, mock_portfolio_accountant)
    return scheduler


class TestPerformanceScheduler:
    """Test cases for PerformanceScheduler class."""
    
    def test_init_with_default_config(self, mock_alert_manager, mock_portfolio_accountant):
        """Test PerformanceScheduler initialization with default configuration."""
        with patch('alerts.performance_scheduler.APSCHEDULER_AVAILABLE', True):
            scheduler = PerformanceScheduler(mock_alert_manager, mock_portfolio_accountant)
        
        assert scheduler.alert_manager == mock_alert_manager
        assert scheduler.portfolio_accountant == mock_portfolio_accountant
        assert scheduler.enabled is True
        assert scheduler.daily_hour == 23
        assert scheduler.daily_minute == 59
        assert scheduler.weekly_day == 6  # Sunday
        assert scheduler.is_running is False
    
    def test_init_with_custom_config(self, mock_alert_manager, mock_portfolio_accountant):
        """Test PerformanceScheduler initialization with custom configuration."""
        custom_config = {
            'enabled': True,
            'daily_summary_time': '12:30',
            'weekly_summary_day': 'friday'
        }
        
        with patch('alerts.performance_scheduler.APSCHEDULER_AVAILABLE', True):
            scheduler = PerformanceScheduler(mock_alert_manager, mock_portfolio_accountant, custom_config)
        
        assert scheduler.daily_hour == 12
        assert scheduler.daily_minute == 30
        assert scheduler.weekly_day == 4  # Friday
    
    def test_init_without_apscheduler(self, mock_alert_manager, mock_portfolio_accountant):
        """Test PerformanceScheduler initialization without APScheduler."""
        with patch('alerts.performance_scheduler.APSCHEDULER_AVAILABLE', False):
            with pytest.raises(ImportError, match="APScheduler is required"):
                PerformanceScheduler(mock_alert_manager, mock_portfolio_accountant)
    
    def test_invalid_time_format(self, mock_alert_manager, mock_portfolio_accountant):
        """Test handling of invalid time format."""
        mock_alert_manager.config['performance_alerts']['daily_summary_time'] = 'invalid'
        
        with patch('alerts.performance_scheduler.APSCHEDULER_AVAILABLE', True):
            scheduler = PerformanceScheduler(mock_alert_manager, mock_portfolio_accountant)
        
        # Should fall back to default 23:59
        assert scheduler.daily_hour == 23
        assert scheduler.daily_minute == 59
    
    @pytest.mark.asyncio
    async def test_start_scheduler_success(self, performance_scheduler):
        """Test successful scheduler start."""
        with patch.object(performance_scheduler.scheduler, 'add_job') as mock_add_job, \
             patch.object(performance_scheduler.scheduler, 'start') as mock_start:
            
            result = await performance_scheduler.start_scheduler()
            
            assert result is True
            assert performance_scheduler.is_running is True
            assert mock_add_job.call_count == 2  # Daily and weekly jobs
            mock_start.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_start_scheduler_disabled(self, performance_scheduler):
        """Test scheduler start when disabled."""
        performance_scheduler.enabled = False
        
        result = await performance_scheduler.start_scheduler()
        
        assert result is False
        assert performance_scheduler.is_running is False
    
    @pytest.mark.asyncio
    async def test_start_scheduler_already_running(self, performance_scheduler):
        """Test scheduler start when already running."""
        performance_scheduler.is_running = True
        
        result = await performance_scheduler.start_scheduler()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_stop_scheduler_success(self, performance_scheduler):
        """Test successful scheduler stop."""
        performance_scheduler.is_running = True
        
        with patch.object(performance_scheduler.scheduler, 'shutdown') as mock_shutdown:
            result = await performance_scheduler.stop_scheduler()
            
            assert result is True
            assert performance_scheduler.is_running is False
            mock_shutdown.assert_called_once_with(wait=True)
    
    @pytest.mark.asyncio
    async def test_stop_scheduler_not_running(self, performance_scheduler):
        """Test scheduler stop when not running."""
        result = await performance_scheduler.stop_scheduler()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_send_daily_summary_success(self, performance_scheduler):
        """Test successful daily summary generation and sending."""
        with patch.object(performance_scheduler, '_generate_daily_summary_data') as mock_generate, \
             patch.object(performance_scheduler, '_create_daily_summary_alert') as mock_create_alert:
            
            # Mock summary data
            mock_summary = PerformanceSummaryData(
                period_type='daily',
                start_date=datetime.now(timezone.utc) - timedelta(days=1),
                end_date=datetime.now(timezone.utc),
                total_pnl=500.0,
                total_return=5.0,
                sharpe_ratio=1.2,
                sortino_ratio=1.5,
                max_drawdown=0.02,
                volatility=0.15,
                var_95=0.025,
                win_rate=65.0,
                total_trades=5,
                best_trade=None,
                worst_trade=None,
                signal_performance=None,
                portfolio_value=10500.0,
                cash=1000.0,
                invested_value=9500.0
            )
            
            mock_generate.return_value = mock_summary
            mock_alert = Mock(spec=Alert)
            mock_create_alert.return_value = mock_alert
            
            result = await performance_scheduler.send_daily_summary()
            
            assert result is True
            mock_generate.assert_called_once()
            mock_create_alert.assert_called_once_with(mock_summary)
            performance_scheduler.alert_manager.send_alert.assert_called_once_with(mock_alert)
    
    @pytest.mark.asyncio
    async def test_send_daily_summary_no_data(self, performance_scheduler):
        """Test daily summary when no data is available."""
        with patch.object(performance_scheduler, '_generate_daily_summary_data', return_value=None):
            result = await performance_scheduler.send_daily_summary()
            
            assert result is False
    
    @pytest.mark.asyncio
    async def test_send_weekly_summary_success(self, performance_scheduler):
        """Test successful weekly summary generation and sending."""
        with patch.object(performance_scheduler, '_generate_weekly_summary_data') as mock_generate, \
             patch.object(performance_scheduler, '_create_weekly_summary_alert') as mock_create_alert:
            
            # Mock summary data
            mock_summary = PerformanceSummaryData(
                period_type='weekly',
                start_date=datetime.now(timezone.utc) - timedelta(days=7),
                end_date=datetime.now(timezone.utc),
                total_pnl=1500.0,
                total_return=15.0,
                sharpe_ratio=1.5,
                sortino_ratio=1.8,
                max_drawdown=0.03,
                volatility=0.18,
                var_95=0.03,
                win_rate=70.0,
                total_trades=20,
                best_trade=None,
                worst_trade=None,
                signal_performance=None,
                portfolio_value=11500.0,
                cash=1500.0,
                invested_value=10000.0
            )
            
            mock_generate.return_value = mock_summary
            mock_alert = Mock(spec=Alert)
            mock_create_alert.return_value = mock_alert
            
            result = await performance_scheduler.send_weekly_summary()
            
            assert result is True
            mock_generate.assert_called_once()
            mock_create_alert.assert_called_once_with(mock_summary)
            performance_scheduler.alert_manager.send_alert.assert_called_once_with(mock_alert)
    
    @pytest.mark.asyncio
    async def test_send_manual_summary_daily(self, performance_scheduler):
        """Test manual daily summary trigger."""
        with patch.object(performance_scheduler, 'send_daily_summary', return_value=True) as mock_daily:
            result = await performance_scheduler.send_manual_summary('daily')
            
            assert result is True
            mock_daily.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_send_manual_summary_weekly(self, performance_scheduler):
        """Test manual weekly summary trigger."""
        with patch.object(performance_scheduler, 'send_weekly_summary', return_value=True) as mock_weekly:
            result = await performance_scheduler.send_manual_summary('weekly')
            
            assert result is True
            mock_weekly.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_send_manual_summary_invalid_type(self, performance_scheduler):
        """Test manual summary with invalid type."""
        result = await performance_scheduler.send_manual_summary('invalid')

        assert result is False

    def test_get_trades_in_period(self, performance_scheduler):
        """Test getting trades within a specific period."""
        # Set up test data
        now = datetime.now(timezone.utc)
        start_date = now - timedelta(days=1)
        end_date = now

        # Mock trade within period
        trade_in_period = Mock()
        trade_in_period.symbol = 'BTCUSD'
        trade_in_period.side = 'BUY'
        trade_in_period.quantity = 1.0
        trade_in_period.price = 50000.0
        trade_in_period.pnl = 1000.0
        trade_in_period.timestamp = now - timedelta(hours=12)
        trade_in_period.signal_type = 'LONG'

        # Mock trade outside period
        trade_outside_period = Mock()
        trade_outside_period.symbol = 'ETHUSD'
        trade_outside_period.side = 'SELL'
        trade_outside_period.quantity = 10.0
        trade_outside_period.price = 3000.0
        trade_outside_period.pnl = 500.0
        trade_outside_period.timestamp = now - timedelta(days=2)
        trade_outside_period.signal_type = 'SHORT'

        performance_scheduler.portfolio_accountant.trade_history = [trade_in_period, trade_outside_period]

        trades = performance_scheduler._get_trades_in_period(start_date, end_date)

        assert len(trades) == 1
        assert trades[0]['symbol'] == 'BTCUSD'
        assert trades[0]['pnl'] == 1000.0

    def test_get_best_worst_trades(self, performance_scheduler):
        """Test finding best and worst trades."""
        trades = [
            {'symbol': 'BTCUSD', 'pnl': 1000.0},
            {'symbol': 'ETHUSD', 'pnl': -500.0},
            {'symbol': 'ADAUSD', 'pnl': 200.0}
        ]

        best_trade, worst_trade = performance_scheduler._get_best_worst_trades(trades)

        assert best_trade['symbol'] == 'BTCUSD'
        assert best_trade['pnl'] == 1000.0
        assert worst_trade['symbol'] == 'ETHUSD'
        assert worst_trade['pnl'] == -500.0

    def test_get_best_worst_trades_empty(self, performance_scheduler):
        """Test finding best and worst trades with empty list."""
        best_trade, worst_trade = performance_scheduler._get_best_worst_trades([])

        assert best_trade is None
        assert worst_trade is None

    def test_create_daily_summary_alert_high_loss(self, performance_scheduler):
        """Test creating daily summary alert for high loss."""
        summary_data = PerformanceSummaryData(
            period_type='daily',
            start_date=datetime.now(timezone.utc) - timedelta(days=1),
            end_date=datetime.now(timezone.utc),
            total_pnl=-300.0,
            total_return=-3.0,  # High loss
            sharpe_ratio=0.5,
            sortino_ratio=0.8,
            max_drawdown=0.05,
            volatility=0.20,
            var_95=0.04,
            win_rate=40.0,
            total_trades=5,
            best_trade=None,
            worst_trade=None,
            signal_performance=None,
            portfolio_value=9700.0,
            cash=1000.0,
            invested_value=8700.0
        )

        alert = performance_scheduler._create_daily_summary_alert(summary_data)

        assert alert.alert_type == AlertType.PERFORMANCE
        assert alert.priority == AlertPriority.HIGH
        assert "Daily Performance Summary" in alert.title
        assert "-3.00%" in alert.title
        assert alert.details['summary_type'] == 'daily'
        assert alert.details['total_return'] == -3.0

    def test_create_daily_summary_alert_high_gain(self, performance_scheduler):
        """Test creating daily summary alert for high gain."""
        summary_data = PerformanceSummaryData(
            period_type='daily',
            start_date=datetime.now(timezone.utc) - timedelta(days=1),
            end_date=datetime.now(timezone.utc),
            total_pnl=600.0,
            total_return=6.0,  # High gain
            sharpe_ratio=2.0,
            sortino_ratio=2.5,
            max_drawdown=0.01,
            volatility=0.12,
            var_95=0.02,
            win_rate=80.0,
            total_trades=8,
            best_trade=None,
            worst_trade=None,
            signal_performance=None,
            portfolio_value=10600.0,
            cash=1000.0,
            invested_value=9600.0
        )

        alert = performance_scheduler._create_daily_summary_alert(summary_data)

        assert alert.alert_type == AlertType.PERFORMANCE
        assert alert.priority == AlertPriority.MEDIUM
        assert "+6.00%" in alert.title

    def test_create_weekly_summary_alert(self, performance_scheduler):
        """Test creating weekly summary alert."""
        summary_data = PerformanceSummaryData(
            period_type='weekly',
            start_date=datetime.now(timezone.utc) - timedelta(days=7),
            end_date=datetime.now(timezone.utc),
            total_pnl=800.0,
            total_return=8.0,
            sharpe_ratio=1.5,
            sortino_ratio=1.8,
            max_drawdown=0.03,
            volatility=0.15,
            var_95=0.025,
            win_rate=70.0,
            total_trades=25,
            best_trade=None,
            worst_trade=None,
            signal_performance=None,
            portfolio_value=10800.0,
            cash=1200.0,
            invested_value=9600.0
        )

        alert = performance_scheduler._create_weekly_summary_alert(summary_data)

        assert alert.alert_type == AlertType.PERFORMANCE
        assert alert.priority == AlertPriority.LOW  # 8% is not > 10%
        assert "Weekly Performance Summary" in alert.title
        assert "+8.00%" in alert.title
        assert alert.details['summary_type'] == 'weekly'

    def test_get_scheduler_status(self, performance_scheduler):
        """Test getting scheduler status."""
        status = performance_scheduler.get_scheduler_status()

        assert 'enabled' in status
        assert 'is_running' in status
        assert 'daily_summary_time' in status
        assert 'weekly_summary_day' in status
        assert 'apscheduler_available' in status
        assert status['daily_summary_time'] == '23:59 UTC'
        assert status['weekly_summary_day'] == 'sunday'


if __name__ == '__main__':
    pytest.main([__file__])
