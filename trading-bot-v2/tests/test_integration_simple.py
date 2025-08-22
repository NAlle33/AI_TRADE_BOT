#!/usr/bin/env python3
"""
Simple Integration Test for Alert System

This script provides a quick way to test the alert system integration
without requiring pytest. It can be run directly to validate the setup.

Usage: python tests/test_integration_simple.py
"""

import asyncio
import sys
import os
from pathlib import Path
from datetime import datetime, timezone

# Add the project root to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

from alerts.config_loader import load_alert_config
from alerts.alert_manager import AlertManager, Alert, AlertType, AlertPriority
from alerts.error_monitor import ErrorMonitor
from alerts.performance_scheduler import PerformanceScheduler
from trading.paper_accounting import PaperAccounting
from utils.health.checks import HealthChecker


async def test_alert_manager_basic():
    """Test basic AlertManager functionality"""
    print("🧪 Testing AlertManager basic functionality...")
    
    try:
        # Load configuration
        config = load_alert_config('config/alert_config.yaml')
        
        # Initialize AlertManager
        alert_manager = AlertManager(config['alerts'])
        
        print(f"✅ AlertManager initialized successfully")
        print(f"   - Email service: {'✓' if alert_manager.email_service else '✗'}")
        print(f"   - SMS service: {'✓' if alert_manager.sms_service else '✗'}")
        
        return alert_manager
        
    except Exception as e:
        print(f"❌ AlertManager test failed: {e}")
        return None


async def test_error_monitor(alert_manager):
    """Test ErrorMonitor integration"""
    print("\n🧪 Testing ErrorMonitor integration...")
    
    try:
        if not alert_manager:
            print("❌ Skipping ErrorMonitor test - AlertManager not available")
            return
            
        # Initialize ErrorMonitor
        error_config = {
            'enabled': True,
            'min_level': 'ERROR',
            'alert_cooldown_minutes': 1
        }
        
        error_monitor = ErrorMonitor(alert_manager, error_config)
        
        # Test start/stop
        error_monitor.start()
        print(f"✅ ErrorMonitor started: {error_monitor.is_running}")
        
        error_monitor.stop()
        print(f"✅ ErrorMonitor stopped: {not error_monitor.is_running}")
        
    except Exception as e:
        print(f"❌ ErrorMonitor test failed: {e}")


async def test_performance_scheduler(alert_manager):
    """Test PerformanceScheduler integration"""
    print("\n🧪 Testing PerformanceScheduler integration...")
    
    try:
        if not alert_manager:
            print("❌ Skipping PerformanceScheduler test - AlertManager not available")
            return
            
        # Initialize PaperAccounting
        accounting = PaperAccounting(
            initial_capital=10000.0,
            alert_manager=alert_manager
        )
        
        # Initialize PerformanceScheduler
        perf_config = {
            'enabled': True,
            'daily_summary_time': '12:00'
        }
        
        perf_scheduler = PerformanceScheduler(
            alert_manager,
            accounting,
            config=perf_config
        )
        
        print(f"✅ PerformanceScheduler initialized successfully")
        print(f"   - Alert manager: {'✓' if perf_scheduler.alert_manager else '✗'}")
        print(f"   - Portfolio accountant: {'✓' if perf_scheduler.portfolio_accountant else '✗'}")
        
        # Test scheduler status
        status = perf_scheduler.get_scheduler_status()
        print(f"   - Scheduler status: {status}")
        
    except Exception as e:
        print(f"❌ PerformanceScheduler test failed: {e}")


async def test_health_checker(alert_manager):
    """Test HealthChecker integration"""
    print("\n🧪 Testing HealthChecker integration...")
    
    try:
        # Initialize HealthChecker
        health_checker = HealthChecker(
            db_path="database/test.db",
            alert_manager=alert_manager,
            alert_config={'enabled': True, 'warning_threshold': 3}
        )
        
        print(f"✅ HealthChecker initialized successfully")
        print(f"   - Alert manager: {'✓' if health_checker.alert_manager else '✗'}")
        
        # Run health checks
        results = health_checker.check_all()
        overall_health = health_checker.get_overall_health(results)

        # Handle both enum and string values
        overall_status = overall_health.value if hasattr(overall_health, 'value') else str(overall_health)
        print(f"   - Overall health: {overall_status}")
        print(f"   - Individual checks:")
        for name, result in results.items():
            # Handle both enum and string values
            status_value = result.status.value if hasattr(result.status, 'value') else str(result.status)
            status_icon = "✅" if status_value == "healthy" else "⚠️" if status_value == "warning" else "❌"
            print(f"     {status_icon} {name}: {status_value}")
        
    except Exception as e:
        print(f"❌ HealthChecker test failed: {e}")


async def test_alert_sending(alert_manager):
    """Test actual alert sending"""
    print("\n🧪 Testing alert sending...")
    
    try:
        if not alert_manager:
            print("❌ Skipping alert sending test - AlertManager not available")
            return
            
        # Create a test alert
        test_alert = Alert(
            alert_type=AlertType.SYSTEM,
            priority=AlertPriority.LOW,
            title="Integration Test Alert",
            message="This is a test alert from the integration test suite.",
            details={
                'test': True,
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'component': 'integration_test'
            },
            timestamp=datetime.now(timezone.utc)
        )
        
        print("📧 Attempting to send test alert...")
        result = await alert_manager.send_alert(test_alert)
        
        if result:
            print("✅ Test alert sent successfully!")
        else:
            print("⚠️ Test alert sending returned False (may be rate limited or disabled)")
            
    except Exception as e:
        print(f"❌ Alert sending test failed: {e}")


async def test_configuration_loading():
    """Test configuration loading"""
    print("\n🧪 Testing configuration loading...")
    
    try:
        # Test loading alert configuration
        config = load_alert_config('config/alert_config.yaml')
        
        print("✅ Alert configuration loaded successfully")
        print(f"   - Alerts enabled: {config['alerts'].get('enabled', False)}")
        print(f"   - Email enabled: {config['alerts'].get('email', {}).get('enabled', False)}")
        print(f"   - SMS enabled: {config['alerts'].get('sms', {}).get('enabled', False)}")
        print(f"   - Signal alerts enabled: {config['alerts'].get('signal_alerts', {}).get('enabled', False)}")
        print(f"   - Performance alerts enabled: {config['alerts'].get('performance_alerts', {}).get('enabled', False)}")
        print(f"   - Error alerts enabled: {config['alerts'].get('error_alerts', {}).get('enabled', False)}")
        
        return config
        
    except Exception as e:
        print(f"❌ Configuration loading test failed: {e}")
        return None


async def main():
    """Run all integration tests"""
    print("🚀 Starting Alert System Integration Tests")
    print("=" * 50)
    
    # Test configuration loading
    config = await test_configuration_loading()
    
    # Test AlertManager
    alert_manager = await test_alert_manager_basic()
    
    # Test individual components
    await test_error_monitor(alert_manager)
    await test_performance_scheduler(alert_manager)
    await test_health_checker(alert_manager)
    
    # Test alert sending (optional - only if you want to send actual alerts)
    print("\n⚠️  Alert sending test is commented out to avoid spam.")
    print("   Uncomment the line below to test actual alert sending:")
    print("   # await test_alert_sending(alert_manager)")
    # await test_alert_sending(alert_manager)
    
    print("\n" + "=" * 50)
    print("🏁 Integration tests completed!")
    print("\nNext steps:")
    print("1. Check your email for any test alerts (if enabled)")
    print("2. Review the output above for any failures")
    print("3. Run the full test suite with: python -m pytest tests/test_alert_system_integration.py -v")


if __name__ == "__main__":
    # Change to the correct directory
    os.chdir(Path(__file__).parent.parent)
    
    # Run the tests
    asyncio.run(main())
