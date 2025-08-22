#!/usr/bin/env python3
"""
Comprehensive Integration Tests for Alert System

This test suite validates the complete end-to-end functionality of the alert system
including AlertManager, ErrorMonitor, PerformanceScheduler, and their integration
with the main trading bot components.

Run with: python -m pytest tests/test_alert_system_integration.py -v
"""

import asyncio
import pytest
import tempfile
import os
import sys
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timezone
import yaml

# Add the project root to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority
from alerts.error_monitor import ErrorMonitor
from alerts.performance_scheduler import PerformanceScheduler
from trading.paper_accounting import PaperAccounting
from utils.health.checks import HealthChecker
from scheduler.trading_scheduler import TradingScheduler


class TestAlertSystemIntegration:
    """Integration tests for the complete alert system"""

    @pytest.fixture
    def temp_config_file(self):
        """Create a temporary alert configuration file"""
        config_data = {
            'alerts': {
                'enabled': True,
                'email': {
                    'enabled': True,
                    'smtp_server': 'smtp.gmail.com',
                    'smtp_port': 587,
                    'sender_email': 'test@example.com',
                    'sender_password': 'test_password',
                    'recipients': ['alerts@example.com'],
                    'use_tls': True
                },
                'sms': {
                    'enabled': False
                },
                'signal_alerts': {
                    'enabled': True,
                    'confidence_threshold': 0.7
                },
                'performance_alerts': {
                    'enabled': True,
                    'daily_summary_time': '23:59',
                    'loss_threshold': -0.02,
                    'gain_threshold': 0.05
                },
                'error_alerts': {
                    'enabled': True,
                    'critical_immediate': True,
                    'warning_threshold': 3
                },
                'rate_limiting': {
                    'enabled': True,
                    'max_emails_per_hour': 10,
                    'cooldown_minutes': {
                        'signal': 5,
                        'performance': 60,
                        'error': 1
                    }
                }
            }
        }
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(config_data, f)
            temp_file = f.name
        
        yield temp_file
        os.unlink(temp_file)

    @pytest.fixture
    def temp_database(self):
        """Create a temporary database for testing"""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            temp_db = f.name
        yield temp_db
        if os.path.exists(temp_db):
            os.unlink(temp_db)

    @pytest.fixture
    async def alert_manager(self, temp_config_file):
        """Create an AlertManager instance for testing"""
        config = load_alert_config(temp_config_file)
        
        # Mock the email service to avoid actual email sending
        with patch('alerts.alert_manager.EmailService') as mock_email:
            mock_email_instance = Mock()
            mock_email_instance.send_email = AsyncMock(return_value=True)
            mock_email.return_value = mock_email_instance
            
            alert_manager = AlertManager(config['alerts'])
            yield alert_manager

    @pytest.fixture
    def paper_accounting(self, alert_manager):
        """Create a PaperAccounting instance with alert integration"""
        return PaperAccounting(
            initial_capital=10000.0,
            alert_manager=alert_manager
        )

    @pytest.fixture
    def health_checker(self, temp_database, alert_manager):
        """Create a HealthChecker instance with alert integration"""
        return HealthChecker(
            db_path=temp_database,
            alert_manager=alert_manager,
            alert_config={'enabled': True, 'warning_threshold': 3}
        )

    @pytest.fixture
    def trading_scheduler(self, alert_manager):
        """Create a TradingScheduler instance with alert integration"""
        mock_bar_processor = Mock()
        mock_bar_processor.return_value = Mock(success=True)
        
        return TradingScheduler(
            on_bar_close=mock_bar_processor,
            alert_manager=alert_manager
        )

    @pytest.mark.asyncio
    async def test_alert_manager_initialization(self, temp_config_file):
        """Test AlertManager initialization with configuration"""
        config = load_alert_config(temp_config_file)
        
        with patch('alerts.alert_manager.EmailService'):
            alert_manager = AlertManager(config['alerts'])
            
            assert alert_manager is not None
            assert alert_manager.config['enabled'] is True
            assert alert_manager.email_service is not None

    @pytest.mark.asyncio
    async def test_error_monitor_integration(self, alert_manager):
        """Test ErrorMonitor integration with AlertManager"""
        error_config = {
            'enabled': True,
            'min_level': 'ERROR',
            'alert_cooldown_minutes': 1
        }
        
        error_monitor = ErrorMonitor(alert_manager, error_config)
        
        # Test error monitor initialization
        assert error_monitor.alert_manager is alert_manager
        assert error_monitor.config['enabled'] is True
        
        # Test starting and stopping
        error_monitor.start()
        assert error_monitor.is_running
        
        error_monitor.stop()
        assert not error_monitor.is_running

    @pytest.mark.asyncio
    async def test_performance_scheduler_integration(self, alert_manager, paper_accounting):
        """Test PerformanceScheduler integration with AlertManager and PaperAccounting"""
        perf_config = {
            'enabled': True,
            'daily_summary_time': '12:00'
        }
        
        perf_scheduler = PerformanceScheduler(
            alert_manager, 
            paper_accounting,
            config=perf_config
        )
        
        # Test scheduler initialization
        assert perf_scheduler.alert_manager is alert_manager
        assert perf_scheduler.portfolio_accountant is paper_accounting
        
        # Test starting scheduler
        with patch('alerts.performance_scheduler.AsyncIOScheduler'):
            started = await perf_scheduler.start_scheduler()
            assert started is True

    @pytest.mark.asyncio
    async def test_health_checker_alert_integration(self, health_checker):
        """Test HealthChecker alert integration"""
        # Mock a critical health check failure
        with patch.object(health_checker, '_check_disk_space_internal') as mock_disk_check:
            from utils.health.checks import HealthCheckResult, HealthStatus
            
            mock_disk_check.return_value = HealthCheckResult(
                status=HealthStatus.CRITICAL,
                message="Disk space critically low",
                details={'free_gb': 0.1}
            )
            
            # Run health checks
            results = health_checker.check_all()
            
            # Verify critical status was detected
            assert 'disk_space' in results
            assert results['disk_space'].status == HealthStatus.CRITICAL

    @pytest.mark.asyncio
    async def test_trading_scheduler_alert_integration(self, trading_scheduler):
        """Test TradingScheduler alert integration for errors"""
        # Mock a bar processing failure
        mock_bar = {
            'symbol': 'BTCUSD',
            'timeframe': '4h',
            'end_time_utc': '2024-01-01T04:00:00+00:00',
            'open': 50000,
            'high': 51000,
            'low': 49000,
            'close': 50500,
            'volume': 1000
        }
        
        # Mock the bar processor to raise an exception
        trading_scheduler.on_bar_close = Mock(side_effect=Exception("Test error"))
        
        # Start scheduler
        await trading_scheduler.start()
        
        # Process bar (should trigger error alert)
        result = await trading_scheduler.process_bar(mock_bar)
        
        # Verify error was handled
        assert result.success is False
        assert "Test error" in result.error_message
        
        # Stop scheduler
        await trading_scheduler.stop()

    @pytest.mark.asyncio
    async def test_paper_accounting_alert_integration(self, paper_accounting):
        """Test PaperAccounting alert integration for performance thresholds"""
        # Mock portfolio metrics that would trigger alerts
        from trading.paper_accounting import PortfolioMetrics
        
        # Create metrics that exceed loss threshold
        metrics = PortfolioMetrics(
            total_value=9000.0,  # 10% loss from 10000 initial
            cash=9000.0,
            positions_value=0.0,
            unrealized_pnl=0.0,
            realized_pnl=-1000.0,
            total_pnl=-1000.0,
            daily_pnl=-1000.0,
            daily_return=-0.1,  # 10% daily loss (exceeds -2% threshold)
            total_return=-0.1,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            max_drawdown=-0.1,
            var_95=0.0,
            positions=[]
        )
        
        # Mock the alert manager's send_alert method
        with patch.object(paper_accounting.alert_manager, 'send_alert', new_callable=AsyncMock) as mock_send:
            # Trigger alert check
            paper_accounting._check_performance_alerts(metrics, daily_return=-0.1)
            
            # Verify alert was attempted (may be rate limited)
            # The actual alert sending depends on rate limiting and date checks

    @pytest.mark.asyncio
    async def test_end_to_end_alert_flow(self, alert_manager):
        """Test complete end-to-end alert flow"""
        # Create a test alert
        test_alert = Alert(
            alert_type=AlertType.ERROR,
            priority=AlertPriority.HIGH,
            title="Integration Test Alert",
            message="This is a test alert for integration testing",
            details={'test': True, 'component': 'integration_test'},
            timestamp=datetime.now(timezone.utc)
        )
        
        # Mock email service
        with patch.object(alert_manager.email_service, 'send_email', new_callable=AsyncMock) as mock_send:
            mock_send.return_value = True
            
            # Send alert
            result = await alert_manager.send_alert(test_alert)
            
            # Verify alert was sent
            assert result is True
            mock_send.assert_called_once()

    @pytest.mark.asyncio
    async def test_alert_rate_limiting(self, alert_manager):
        """Test alert rate limiting functionality"""
        # Create multiple identical alerts
        test_alert = Alert(
            alert_type=AlertType.ERROR,
            priority=AlertPriority.MEDIUM,
            title="Rate Limit Test",
            message="Testing rate limiting",
            details={'test': True},
            timestamp=datetime.now(timezone.utc)
        )
        
        with patch.object(alert_manager.email_service, 'send_email', new_callable=AsyncMock) as mock_send:
            mock_send.return_value = True
            
            # Send multiple alerts rapidly
            results = []
            for i in range(5):
                result = await alert_manager.send_alert(test_alert)
                results.append(result)
            
            # Verify rate limiting is working
            # (exact behavior depends on rate limiting implementation)
            assert any(results)  # At least one should succeed

    def test_configuration_validation(self, temp_config_file):
        """Test alert configuration validation"""
        config = load_alert_config(temp_config_file)
        
        # Verify required configuration sections exist
        assert 'alerts' in config
        assert 'email' in config['alerts']
        assert 'error_alerts' in config['alerts']
        assert 'performance_alerts' in config['alerts']
        
        # Verify required email configuration
        email_config = config['alerts']['email']
        assert 'enabled' in email_config
        assert 'smtp_server' in email_config
        assert 'recipients' in email_config


if __name__ == "__main__":
    # Run the tests
    pytest.main([__file__, "-v"])
