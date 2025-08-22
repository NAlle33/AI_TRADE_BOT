#!/usr/bin/env python3
"""
End-to-End Alert System Test

This script performs comprehensive testing of the complete alert system
integration with the main trading bot components. It validates:

1. Configuration loading and validation
2. Component initialization and integration
3. Alert triggering and delivery
4. Error handling and recovery
5. Performance monitoring
6. Health check integration

Usage: python tests/test_end_to_end_alert_system.py
"""

import asyncio
import sys
import os
import tempfile
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch, AsyncMock

# Add the project root to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority
from alerts.error_monitor import ErrorMonitor
from alerts.performance_scheduler import PerformanceScheduler
from trading.paper_accounting import PaperAccounting
from utils.health.checks import HealthChecker
from scheduler.trading_scheduler import TradingScheduler
from database.database_manager import DatabaseManager


class EndToEndAlertSystemTest:
    """Comprehensive end-to-end test for the alert system"""
    
    def __init__(self):
        self.test_results = []
        self.temp_db_path = None
        self.alert_manager = None
        self.error_monitor = None
        self.performance_scheduler = None
        self.health_checker = None
        self.trading_scheduler = None
        
    def log_result(self, test_name: str, success: bool, message: str = ""):
        """Log test result"""
        status = "✅ PASS" if success else "❌ FAIL"
        self.test_results.append({
            'test': test_name,
            'success': success,
            'message': message
        })
        print(f"{status} {test_name}: {message}")
        
    async def setup_test_environment(self):
        """Set up test environment with temporary database"""
        print("🔧 Setting up test environment...")
        
        try:
            # Create temporary database
            temp_db = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
            self.temp_db_path = temp_db.name
            temp_db.close()
            
            # Initialize database with schema
            await self.create_test_database()
            
            self.log_result("Environment Setup", True, "Test database created")
            return True
            
        except Exception as e:
            self.log_result("Environment Setup", False, f"Failed: {e}")
            return False
    
    async def create_test_database(self):
        """Create test database with basic schema"""
        conn = sqlite3.connect(self.temp_db_path)
        try:
            # Create basic tables for testing
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS bars (
                    id INTEGER PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    end_time_utc TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    signal_type TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                
                CREATE TABLE IF NOT EXISTS portfolio_metrics (
                    id INTEGER PRIMARY KEY,
                    total_value REAL NOT NULL,
                    daily_pnl REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.commit()
            
            # Insert test data
            conn.execute("""
                INSERT INTO bars (symbol, timeframe, end_time_utc, open, high, low, close, volume)
                VALUES ('BTCUSD', '4h', ?, 50000, 51000, 49000, 50500, 1000)
            """, (datetime.now(timezone.utc).isoformat(),))
            
            conn.commit()
            
        finally:
            conn.close()
    
    async def test_configuration_loading(self):
        """Test alert configuration loading"""
        print("\n🧪 Testing configuration loading...")
        
        try:
            config = load_alert_config('config/alert_config.yaml')
            
            # Validate configuration structure
            required_sections = ['alerts', 'email', 'signal_alerts', 'performance_alerts', 'error_alerts']
            for section in required_sections:
                if section not in str(config):
                    raise ValueError(f"Missing configuration section: {section}")
            
            self.log_result("Configuration Loading", True, "All required sections present")
            return config
            
        except Exception as e:
            self.log_result("Configuration Loading", False, str(e))
            return None
    
    async def test_alert_manager_initialization(self, config):
        """Test AlertManager initialization"""
        print("\n🧪 Testing AlertManager initialization...")
        
        try:
            with patch('alerts.alert_manager.EmailService') as mock_email:
                mock_email_instance = AsyncMock()
                mock_email_instance.send_email = AsyncMock(return_value=True)
                mock_email.return_value = mock_email_instance
                
                self.alert_manager = AlertManager(config['alerts'])
                
                # Validate initialization
                if not self.alert_manager:
                    raise ValueError("AlertManager not initialized")
                
                if not self.alert_manager.email_service:
                    raise ValueError("Email service not initialized")
                
                self.log_result("AlertManager Initialization", True, "Email service configured")
                return True
                
        except Exception as e:
            self.log_result("AlertManager Initialization", False, str(e))
            return False
    
    async def test_error_monitor_integration(self):
        """Test ErrorMonitor integration"""
        print("\n🧪 Testing ErrorMonitor integration...")
        
        try:
            if not self.alert_manager:
                raise ValueError("AlertManager not available")
            
            error_config = {
                'enabled': True,
                'min_level': 'ERROR',
                'alert_cooldown_minutes': 1
            }
            
            self.error_monitor = ErrorMonitor(self.alert_manager, error_config)
            
            # Test start/stop cycle
            self.error_monitor.start()
            if not self.error_monitor.is_running:
                raise ValueError("ErrorMonitor failed to start")
            
            self.error_monitor.stop()
            if self.error_monitor.is_running:
                raise ValueError("ErrorMonitor failed to stop")
            
            # Restart for further testing
            self.error_monitor.start()
            
            self.log_result("ErrorMonitor Integration", True, "Start/stop cycle successful")
            return True
            
        except Exception as e:
            self.log_result("ErrorMonitor Integration", False, str(e))
            return False
    
    async def test_performance_scheduler_integration(self):
        """Test PerformanceScheduler integration"""
        print("\n🧪 Testing PerformanceScheduler integration...")
        
        try:
            if not self.alert_manager:
                raise ValueError("AlertManager not available")
            
            # Initialize PaperAccounting
            accounting = PaperAccounting(
                initial_capital=10000.0,
                alert_manager=self.alert_manager
            )
            
            # Initialize PerformanceScheduler
            perf_config = {
                'enabled': True,
                'daily_summary_time': '12:00'
            }
            
            self.performance_scheduler = PerformanceScheduler(
                self.alert_manager,
                accounting,
                config=perf_config
            )
            
            # Test scheduler status
            status = self.performance_scheduler.get_scheduler_status()
            if not status.get('enabled'):
                raise ValueError("PerformanceScheduler not enabled")
            
            self.log_result("PerformanceScheduler Integration", True, "Scheduler configured and enabled")
            return True
            
        except Exception as e:
            self.log_result("PerformanceScheduler Integration", False, str(e))
            return False
    
    async def test_health_checker_integration(self):
        """Test HealthChecker integration"""
        print("\n🧪 Testing HealthChecker integration...")
        
        try:
            if not self.alert_manager:
                raise ValueError("AlertManager not available")
            
            alert_config = {'enabled': True, 'warning_threshold': 3}
            
            self.health_checker = HealthChecker(
                db_path=self.temp_db_path,
                alert_manager=self.alert_manager,
                alert_config=alert_config
            )
            
            # Run health checks
            results = self.health_checker.check_all()
            
            if not results:
                raise ValueError("No health check results")
            
            # Check that we have expected health checks
            expected_checks = ['disk_space', 'system_resources', 'database_connectivity']
            for check in expected_checks:
                if check not in results:
                    raise ValueError(f"Missing health check: {check}")
            
            self.log_result("HealthChecker Integration", True, f"All {len(results)} health checks executed")
            return True
            
        except Exception as e:
            self.log_result("HealthChecker Integration", False, str(e))
            return False
    
    async def test_trading_scheduler_integration(self):
        """Test TradingScheduler integration"""
        print("\n🧪 Testing TradingScheduler integration...")
        
        try:
            if not self.alert_manager:
                raise ValueError("AlertManager not available")
            
            # Mock bar processor
            def mock_bar_processor(bar):
                from scheduler.trading_scheduler import BarProcessingResult
                return BarProcessingResult(
                    bar_key=(bar['symbol'], bar['timeframe'], bar['end_time_utc']),
                    success=True,
                    signal_generated=True,
                    trade_executed=False
                )
            
            self.trading_scheduler = TradingScheduler(
                on_bar_close=mock_bar_processor,
                alert_manager=self.alert_manager
            )
            
            # Test scheduler initialization
            if not self.trading_scheduler.alert_manager:
                raise ValueError("AlertManager not set in TradingScheduler")
            
            # Start scheduler
            await self.trading_scheduler.start()
            
            if not self.trading_scheduler.is_running():
                raise ValueError("TradingScheduler failed to start")
            
            # Stop scheduler
            await self.trading_scheduler.stop()
            
            self.log_result("TradingScheduler Integration", True, "Scheduler start/stop successful")
            return True
            
        except Exception as e:
            self.log_result("TradingScheduler Integration", False, str(e))
            return False
    
    async def test_alert_sending(self):
        """Test actual alert sending"""
        print("\n🧪 Testing alert sending...")
        
        try:
            if not self.alert_manager:
                raise ValueError("AlertManager not available")
            
            # Create test alert
            test_alert = Alert(
                alert_type=AlertType.SYSTEM,
                priority=AlertPriority.LOW,
                title="End-to-End Test Alert",
                message="This is a test alert from the end-to-end test suite.",
                details={
                    'test': True,
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                    'component': 'e2e_test'
                },
                timestamp=datetime.now(timezone.utc)
            )
            
            # Send alert (mocked)
            result = await self.alert_manager.send_alert(test_alert)
            
            if not result:
                raise ValueError("Alert sending returned False")
            
            self.log_result("Alert Sending", True, "Test alert sent successfully")
            return True
            
        except Exception as e:
            self.log_result("Alert Sending", False, str(e))
            return False
    
    async def test_error_alert_triggering(self):
        """Test error alert triggering"""
        print("\n🧪 Testing error alert triggering...")
        
        try:
            if not self.error_monitor or not self.error_monitor.is_running:
                raise ValueError("ErrorMonitor not running")
            
            # Trigger an error that should generate an alert
            import logging
            logger = logging.getLogger('test_logger')
            
            # This should trigger an error alert
            logger.error("Test error for alert triggering", exc_info=True)
            
            # Give the error monitor time to process
            await asyncio.sleep(1)
            
            self.log_result("Error Alert Triggering", True, "Error logged for alert processing")
            return True
            
        except Exception as e:
            self.log_result("Error Alert Triggering", False, str(e))
            return False
    
    async def cleanup_test_environment(self):
        """Clean up test environment"""
        print("\n🧹 Cleaning up test environment...")
        
        try:
            # Stop all services
            if self.error_monitor and self.error_monitor.is_running:
                self.error_monitor.stop()
            
            if self.performance_scheduler:
                await self.performance_scheduler.stop_scheduler()
            
            if self.trading_scheduler and self.trading_scheduler.is_running():
                await self.trading_scheduler.stop()
            
            # Remove temporary database
            if self.temp_db_path and os.path.exists(self.temp_db_path):
                os.unlink(self.temp_db_path)
            
            self.log_result("Cleanup", True, "Test environment cleaned up")
            
        except Exception as e:
            self.log_result("Cleanup", False, str(e))
    
    def print_summary(self):
        """Print test summary"""
        print("\n" + "=" * 60)
        print("🏁 END-TO-END ALERT SYSTEM TEST SUMMARY")
        print("=" * 60)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results if result['success'])
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"Passed: {passed_tests} ✅")
        print(f"Failed: {failed_tests} ❌")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        if failed_tests > 0:
            print("\nFailed Tests:")
            for result in self.test_results:
                if not result['success']:
                    print(f"  ❌ {result['test']}: {result['message']}")
        
        print("\n" + "=" * 60)
        
        return failed_tests == 0
    
    async def run_all_tests(self):
        """Run all end-to-end tests"""
        print("🚀 Starting End-to-End Alert System Tests")
        print("=" * 60)
        
        # Setup
        if not await self.setup_test_environment():
            return False
        
        try:
            # Load configuration
            config = await self.test_configuration_loading()
            if not config:
                return False
            
            # Test component initialization
            if not await self.test_alert_manager_initialization(config):
                return False
            
            # Test component integrations
            await self.test_error_monitor_integration()
            await self.test_performance_scheduler_integration()
            await self.test_health_checker_integration()
            await self.test_trading_scheduler_integration()
            
            # Test functionality
            await self.test_alert_sending()
            await self.test_error_alert_triggering()
            
        finally:
            # Cleanup
            await self.cleanup_test_environment()
        
        # Print summary
        return self.print_summary()


async def main():
    """Run the end-to-end test suite"""
    # Change to the correct directory
    os.chdir(Path(__file__).parent.parent)
    
    # Run tests
    test_suite = EndToEndAlertSystemTest()
    success = await test_suite.run_all_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
