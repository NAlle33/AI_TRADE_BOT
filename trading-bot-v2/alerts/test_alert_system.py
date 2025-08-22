#!/usr/bin/env python3
"""
Comprehensive test suite for the Alert System.
Tests AlertManager, EmailService, and template rendering.
"""

import asyncio
import os
import sys
import yaml
import pytest
from datetime import datetime, timezone
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from alerts import AlertManager, Alert, AlertType, AlertPriority, SMSService


def load_alert_config():
    """Load alert configuration from YAML file."""
    config_path = Path(__file__).parent.parent / 'config' / 'alert_config.yaml'
    
    if not config_path.exists():
        print(f"❌ Alert config not found at {config_path}")
        return None
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        # Replace environment variables
        def replace_env_vars(obj):
            if isinstance(obj, dict):
                return {k: replace_env_vars(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [replace_env_vars(item) for item in obj]
            elif isinstance(obj, str) and obj.startswith('${') and obj.endswith('}'):
                env_var = obj[2:-1]
                return os.getenv(env_var, obj)
            else:
                return obj
        
        return replace_env_vars(config)
    
    except Exception as e:
        print(f"❌ Error loading alert config: {e}")
        return None


@pytest.mark.asyncio
async def test_alert_manager():
    """Test AlertManager functionality."""
    print("\n🧪 Testing AlertManager")
    print("-" * 40)
    
    # Load configuration
    config = load_alert_config()
    if not config:
        print("⚠️  Using default configuration for testing")
        config = {
            'alerts': {
                'enabled': True,
                'email': {
                    'enabled': True,
                    'smtp_server': 'smtp.gmail.com',
                    'smtp_port': 587,
                    'sender_email': os.getenv('ALERT_EMAIL_SENDER', 'test@example.com'),
                    'sender_password': os.getenv('ALERT_EMAIL_PASSWORD', 'test-password'),
                    'recipients': [os.getenv('ALERT_EMAIL_RECIPIENT', 'recipient@example.com')],
                    'use_tls': True
                },
                'rate_limiting': {
                    'enabled': True,
                    'cooldown_minutes': {
                        'signal': 1,
                        'performance': 1,
                        'error': 1
                    }
                }
            }
        }
    
    try:
        # Initialize AlertManager
        alert_manager = AlertManager(config['alerts'])
        print("✅ AlertManager initialized successfully")
        
        # Test 1: Create and send signal alert
        print("\n📊 Testing signal alert...")
        signal_data = {
            'symbol': 'BTC/USD',
            'signal_type': 'LONG',
            'confidence': 0.85,
            'timestamp': datetime.now(timezone.utc),
            'price': 45000.50,
            'model_output': {
                'lstm_prediction': 0.78,
                'transformer_prediction': 0.82,
                'ensemble_confidence': 0.85
            },
            'technical_indicators': {
                'rsi': 65.2,
                'macd': 120.5,
                'bollinger_position': 0.75
            }
        }
        
        signal_alert = alert_manager.create_signal_alert(signal_data, 'TEST-SIGNAL-001')
        print(f"   Created signal alert: {signal_alert.title}")
        print(f"   Priority: {signal_alert.priority.value}")
        
        if alert_manager.email_service:
            result = await alert_manager.send_alert(signal_alert)
            print(f"   Send result: {'✅ Success' if result else '❌ Failed'}")
        else:
            print("   ⚠️  Email service not configured - skipping send test")
        
        # Test 2: Create and send performance alert
        print("\n📈 Testing performance alert...")
        performance_data = {
            'period': 'Daily',
            'total_pnl': 1250.75,
            'total_return': 2.45,
            'sharpe_ratio': 1.85,
            'win_rate': 68.5,
            'total_trades': 12,
            'best_trade': {
                'symbol': 'BTC/USD',
                'pnl': 450.25,
                'entry_price': 44500.00,
                'exit_price': 45200.00,
                'return_pct': 1.57
            },
            'worst_trade': {
                'symbol': 'ETH/USD',
                'pnl': -125.50,
                'entry_price': 2850.00,
                'exit_price': 2795.00,
                'return_pct': -1.93
            },
            'timestamp': datetime.now(timezone.utc)
        }
        
        perf_alert = alert_manager.create_performance_alert(performance_data, 'TEST-PERF-001')
        print(f"   Created performance alert: {perf_alert.title}")
        print(f"   Priority: {perf_alert.priority.value}")
        
        if alert_manager.email_service:
            result = await alert_manager.send_alert(perf_alert)
            print(f"   Send result: {'✅ Success' if result else '❌ Failed'}")
        else:
            print("   ⚠️  Email service not configured - skipping send test")
        
        # Test 3: Create and send error alert
        print("\n🚨 Testing error alert...")
        error_data = {
            'error_type': 'Database Connection Error',
            'severity': 'high',
            'message': 'Failed to connect to trading database after 3 retry attempts',
            'stack_trace': 'Traceback (most recent call last):\n  File "trading_bot.py", line 123, in connect_db\n    connection = sqlite3.connect(db_path)\nsqlite3.OperationalError: database is locked',
            'system_status': {
                'cpu_usage': '45%',
                'memory_usage': '78%',
                'disk_space': '15GB free',
                'active_connections': 3,
                'last_successful_trade': '2024-01-15 14:30:00 UTC'
            },
            'timestamp': datetime.now(timezone.utc),
            'correlation_id': 'ERR-2024-001-DB-CONN'
        }
        
        error_alert = alert_manager.create_error_alert(error_data, 'TEST-ERROR-001')
        print(f"   Created error alert: {error_alert.title}")
        print(f"   Priority: {error_alert.priority.value}")
        
        if alert_manager.email_service:
            result = await alert_manager.send_alert(error_alert)
            print(f"   Send result: {'✅ Success' if result else '❌ Failed'}")
        else:
            print("   ⚠️  Email service not configured - skipping send test")
        
        print("\n✅ AlertManager tests completed successfully!")
        
    except Exception as e:
        print(f"❌ Error during AlertManager testing: {e}")
        import traceback
        traceback.print_exc()


@pytest.mark.asyncio
async def test_template_system():
    """Test template rendering system."""
    print("\n🎨 Testing Template System")
    print("-" * 40)
    
    templates_dir = Path(__file__).parent / 'templates'
    
    # Check if templates exist
    template_files = [
        'signal_alert.html',
        'daily_summary.html',
        'weekly_summary.html',
        'error_alert.html'
    ]
    
    print("📁 Checking template files...")
    for template_file in template_files:
        template_path = templates_dir / template_file
        if template_path.exists():
            print(f"   ✅ {template_file} - Found ({template_path.stat().st_size} bytes)")
        else:
            print(f"   ❌ {template_file} - Missing")
    
    # Test template directory structure
    if templates_dir.exists():
        print(f"✅ Templates directory exists: {templates_dir}")
        template_count = len(list(templates_dir.glob('*.html')))
        print(f"   Found {template_count} HTML template files")
    else:
        print(f"❌ Templates directory missing: {templates_dir}")


def test_configuration():
    """Test configuration loading and validation."""
    print("\n⚙️  Testing Configuration")
    print("-" * 40)
    
    config_path = Path(__file__).parent.parent / 'config' / 'alert_config.yaml'
    
    if config_path.exists():
        print(f"✅ Alert config found: {config_path}")
        
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            print("✅ Configuration loaded successfully")
            
            # Check required sections
            required_sections = ['alerts', 'alerts.email', 'alerts.signal_alerts', 
                               'alerts.performance_alerts', 'alerts.error_alerts']
            
            for section in required_sections:
                keys = section.split('.')
                current = config
                try:
                    for key in keys:
                        current = current[key]
                    print(f"   ✅ {section} - Present")
                except KeyError:
                    print(f"   ❌ {section} - Missing")
            
            # Check environment variables
            env_vars = ['ALERT_EMAIL_SENDER', 'ALERT_EMAIL_PASSWORD', 'ALERT_EMAIL_RECIPIENT']
            print("\n📧 Checking environment variables...")
            for var in env_vars:
                value = os.getenv(var)
                if value:
                    print(f"   ✅ {var} - Set")
                else:
                    print(f"   ⚠️  {var} - Not set (required for email alerts)")
            
        except Exception as e:
            print(f"❌ Error loading configuration: {e}")
    else:
        print(f"❌ Alert config not found: {config_path}")


def test_sms_service():
    """Test SMS service initialization and configuration."""
    print("\n📱 Testing SMS Service...")

    try:
        # Test SMS service configuration
        sms_config = {
            'account_sid': 'test_account_sid',
            'auth_token': 'test_auth_token',
            'from_number': '+1234567890',
            'to_numbers': ['+1987654321']
        }

        # Test with mock Twilio (since we don't have real credentials)
        try:
            from unittest.mock import patch, Mock

            with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
                with patch('twilio.rest.Client') as mock_client:
                    mock_client.return_value = Mock()
                    service = SMSService(sms_config)
                    print("   ✅ SMS service initialization - Success")

        except ImportError:
            print("   ⚠️  SMS service - Twilio not installed (pip install twilio)")
        except Exception as e:
            print(f"   ❌ SMS service initialization - Failed: {e}")

        # Check SMS environment variables
        sms_env_vars = ['TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'TWILIO_FROM_NUMBER', 'ALERT_SMS_RECIPIENT']
        print("\n📱 Checking SMS environment variables...")
        for var in sms_env_vars:
            value = os.getenv(var)
            if value:
                print(f"   ✅ {var} - Set")
            else:
                print(f"   ⚠️  {var} - Not set (required for SMS alerts)")

    except Exception as e:
        print(f"❌ Error testing SMS service: {e}")


@pytest.mark.asyncio
async def test_sms_integration():
    """Test SMS integration with AlertManager."""
    print("\n📱 Testing SMS Integration...")

    try:
        config = load_alert_config()
        if not config:
            print("   ⚠️  Cannot test SMS integration - config not loaded")
            return

        # Enable SMS for testing
        config['alerts']['sms']['enabled'] = True

        try:
            from unittest.mock import patch, Mock

            with patch('alerts.sms_service.TWILIO_AVAILABLE', True):
                with patch('twilio.rest.Client') as mock_client:
                    mock_client.return_value = Mock()

                    # Initialize AlertManager with SMS enabled
                    alert_manager = AlertManager(config['alerts'])

                    if alert_manager.sms_service:
                        print("   ✅ SMS service integrated with AlertManager")

                        # Test creating and sending a signal alert
                        signal_data = {
                            'symbol': 'BTCUSD',
                            'signal_type': 'LONG',
                            'confidence': 0.85,
                            'price': 45000.50,
                            'timestamp': datetime.now(timezone.utc)
                        }

                        alert = alert_manager.create_signal_alert(signal_data)
                        print(f"   ✅ Signal alert created: {alert.title}")

                        # Test SMS routing logic
                        if alert.priority in [AlertPriority.HIGH, AlertPriority.CRITICAL]:
                            print("   ✅ High priority signal would trigger SMS")
                        else:
                            print("   ℹ️  Signal priority too low for SMS")

                    else:
                        print("   ⚠️  SMS service not initialized in AlertManager")

        except ImportError:
            print("   ⚠️  SMS integration test skipped - Twilio not available")
        except Exception as e:
            print(f"   ❌ SMS integration test failed: {e}")

    except Exception as e:
        print(f"❌ Error testing SMS integration: {e}")


async def main():
    """Run all tests."""
    print("🧪 Alert System Test Suite")
    print("=" * 50)
    
    # Test configuration
    test_configuration()

    # Test template system
    await test_template_system()

    # Test alert manager
    await test_alert_manager()

    # Test SMS service
    test_sms_service()

    # Test SMS integration
    await test_sms_integration()

    print("\n🎉 All tests completed!")
    print("\n💡 To enable email alerts, set these environment variables:")
    print("   export ALERT_EMAIL_SENDER='your-email@gmail.com'")
    print("   export ALERT_EMAIL_PASSWORD='your-app-password'")
    print("   export ALERT_EMAIL_RECIPIENT='recipient@example.com'")
    print("\n💡 To enable SMS alerts, set these environment variables:")
    print("   export TWILIO_ACCOUNT_SID='your-twilio-account-sid'")
    print("   export TWILIO_AUTH_TOKEN='your-twilio-auth-token'")
    print("   export TWILIO_FROM_NUMBER='+1234567890'")
    print("   export ALERT_SMS_RECIPIENT='+1987654321'")


if __name__ == "__main__":
    asyncio.run(main())
