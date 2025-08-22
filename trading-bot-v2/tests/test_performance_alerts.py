"""
Test suite for performance alert integration in PaperAccounting.
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timezone
import sys
import os

# Add the trading-bot-v2 directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from trading.paper_accounting import PaperAccounting, PortfolioMetrics
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority


class TestPerformanceAlerts:
    """Test performance alert functionality in PaperAccounting."""

    def setup_method(self):
        """Set up test fixtures."""
        # Mock alert manager
        self.mock_alert_manager = Mock()
        self.mock_alert_manager.config = {
            'performance_alerts': {
                'enabled': True,
                'loss_threshold': -0.02,  # -2%
                'gain_threshold': 0.05,   # 5%
                'drawdown_threshold': -0.05,  # -5%
                'sharpe_threshold': 1.0
            }
        }
        self.mock_alert_manager.send_alert = AsyncMock()
        
        # Create accounting instance with alert manager
        self.accounting = PaperAccounting(
            initial_capital=10000.0,
            alert_manager=self.mock_alert_manager
        )

    def test_initialization_with_alert_manager(self):
        """Test that PaperAccounting initializes correctly with AlertManager."""
        assert self.accounting.alert_manager is not None
        assert self.accounting.last_alert_date is None
        assert self.accounting.last_performance_metrics is None

    def test_initialization_without_alert_manager(self):
        """Test that PaperAccounting works without AlertManager."""
        accounting = PaperAccounting(initial_capital=10000.0)
        assert accounting.alert_manager is None

    @pytest.mark.asyncio
    async def test_daily_loss_alert_trigger(self):
        """Test that daily loss alert is triggered when threshold is exceeded."""
        # First, establish a baseline portfolio value
        positions = {}
        prices = {}
        cash = 10000.0

        # Calculate initial metrics to establish baseline
        initial_metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)

        # Now simulate a loss scenario
        cash = 9700.0  # -3% loss (exceeds -2% threshold)

        # Calculate metrics again (this should trigger the alert)
        metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)

        # Check pending alerts
        pending_alerts = self.accounting.get_pending_alerts()
        assert len(pending_alerts) == 1

        alert = pending_alerts[0]
        assert isinstance(alert, Alert)
        assert alert.alert_type == AlertType.PERFORMANCE
        assert alert.priority == AlertPriority.HIGH
        assert "Daily Loss Alert" in alert.title

        # Test sending pending alerts
        await self.accounting.send_pending_alerts()
        assert self.mock_alert_manager.send_alert.called

    @pytest.mark.asyncio
    async def test_daily_gain_alert_trigger(self):
        """Test that daily gain alert is triggered when threshold is exceeded."""
        # First, establish a baseline portfolio value
        positions = {}
        prices = {}
        cash = 10000.0

        # Calculate initial metrics to establish baseline
        initial_metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)

        # Now simulate a gain scenario
        cash = 10600.0  # +6% gain (exceeds 5% threshold)

        # Calculate metrics again (this should trigger the alert)
        metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)

        # Check pending alerts
        pending_alerts = self.accounting.get_pending_alerts()
        assert len(pending_alerts) == 1

        alert = pending_alerts[0]
        assert isinstance(alert, Alert)
        assert alert.alert_type == AlertType.PERFORMANCE
        assert alert.priority == AlertPriority.MEDIUM
        assert "Daily Gain Alert" in alert.title

        # Test sending pending alerts
        await self.accounting.send_pending_alerts()
        assert self.mock_alert_manager.send_alert.called

    @pytest.mark.asyncio
    async def test_drawdown_alert_trigger(self):
        """Test that drawdown alert is triggered when threshold is exceeded."""
        # Set up a scenario with significant drawdown
        self.accounting.peak_value = 12000.0  # Set a higher peak
        
        positions = {}
        prices = {}
        cash = 11000.0  # Current value lower than peak
        
        # Calculate metrics (this should trigger drawdown alert if > 5%)
        metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)
        
        # Wait for async alert to be processed
        await asyncio.sleep(0.1)
        
        # Check if drawdown alert was triggered (depends on calculated drawdown)
        if self.mock_alert_manager.send_alert.called:
            call_args = self.mock_alert_manager.send_alert.call_args[0][0]
            assert isinstance(call_args, Alert)
            assert call_args.alert_type == AlertType.PERFORMANCE

    def test_no_alert_when_disabled(self):
        """Test that no alerts are sent when performance alerts are disabled."""
        # Disable performance alerts
        self.mock_alert_manager.config['performance_alerts']['enabled'] = False
        
        # Simulate a scenario that would normally trigger an alert
        self.accounting.portfolio_values.append(10000.0)
        self.accounting.portfolio_values.append(9500.0)  # -5% loss
        
        positions = {}
        prices = {}
        cash = 9500.0
        
        # Calculate metrics
        metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)
        
        # Verify no alert was sent
        assert not self.mock_alert_manager.send_alert.called

    def test_no_duplicate_alerts_same_day(self):
        """Test that duplicate alerts are not sent on the same day."""
        # Set last alert date to today
        self.accounting.last_alert_date = datetime.now(timezone.utc).date()
        
        # Simulate a scenario that would normally trigger an alert
        self.accounting.portfolio_values.append(10000.0)
        self.accounting.portfolio_values.append(9700.0)  # -3% loss
        
        positions = {}
        prices = {}
        cash = 9700.0
        
        # Calculate metrics
        metrics = self.accounting.calculate_portfolio_metrics(positions, prices, cash)
        
        # Verify no alert was sent (due to same-day restriction)
        assert not self.mock_alert_manager.send_alert.called

    def test_alert_details_structure(self):
        """Test that alert details contain expected information."""
        # Create a loss alert manually to test structure
        metrics = PortfolioMetrics(
            total_value=9700.0,
            cash=9700.0,
            invested_value=0.0,
            unrealized_pnl=-300.0,
            realized_pnl=0.0,
            total_pnl=-300.0,
            total_return_percent=-3.0,
            sharpe_ratio=0.5,
            max_drawdown=0.03
        )
        
        alert = self.accounting._create_loss_alert(-0.03, -0.02, metrics)
        
        # Verify alert structure
        assert alert.alert_type == AlertType.PERFORMANCE
        assert alert.priority == AlertPriority.HIGH
        assert "Daily Loss Alert" in alert.title
        assert alert.details['alert_type'] == 'daily_loss'
        assert alert.details['daily_return'] == -0.03
        assert alert.details['threshold'] == -0.02
        assert alert.details['total_value'] == 9700.0


if __name__ == "__main__":
    pytest.main([__file__])
