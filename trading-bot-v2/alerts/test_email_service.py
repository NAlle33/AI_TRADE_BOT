#!/usr/bin/env python3
"""
Test script for EmailService functionality.
This script demonstrates how to use the EmailService for different alert types.
"""

import asyncio
import os
import sys
import pytest
from datetime import datetime, timezone
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from alerts.email_service import EmailService


@pytest.mark.asyncio
async def test_email_service():
    """Test the EmailService with sample data."""
    
    # Sample SMTP configuration (replace with your actual settings)
    smtp_config = {
        'smtp_server': 'smtp.gmail.com',
        'smtp_port': 587,
        'sender_email': os.getenv('ALERT_EMAIL_SENDER', 'your-email@gmail.com'),
        'sender_password': os.getenv('ALERT_EMAIL_PASSWORD', 'your-app-password'),
        'recipients': [os.getenv('ALERT_EMAIL_RECIPIENT', 'recipient@example.com')],
        'use_tls': True
    }
    
    # Check if configuration is provided
    if smtp_config['sender_email'] == 'your-email@gmail.com':
        print("⚠️  Please set environment variables:")
        print("   ALERT_EMAIL_SENDER=your-email@gmail.com")
        print("   ALERT_EMAIL_PASSWORD=your-app-password")
        print("   ALERT_EMAIL_RECIPIENT=recipient@example.com")
        print("\nSkipping email tests...")
        return
    
    try:
        # Initialize EmailService
        email_service = EmailService(smtp_config)
        print("✅ EmailService initialized successfully")
        
        # Test 1: Trading Signal Alert
        print("\n📧 Testing trading signal alert...")
        signal_data = {
            'symbol': 'BTC/USD',
            'signal_type': 'LONG',
            'confidence': 0.85,
            'timestamp': datetime.now(timezone.utc),
            'price': 45000.50,
            'model_output': {
                'lstm_prediction': 0.78,
                'transformer_prediction': 0.82,
                'ensemble_confidence': 0.85,
                'risk_score': 0.15
            },
            'technical_indicators': {
                'rsi': 65.2,
                'macd': 120.5,
                'bollinger_position': 0.75,
                'volume_ratio': 1.25
            }
        }
        
        result = await email_service.send_trading_signal_alert(signal_data)
        print(f"   Signal alert result: {'✅ Success' if result else '❌ Failed'}")
        
        # Test 2: Performance Summary
        print("\n📊 Testing performance summary...")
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
        
        result = await email_service.send_performance_summary(performance_data)
        print(f"   Performance summary result: {'✅ Success' if result else '❌ Failed'}")
        
        # Test 3: Error Alert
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
        
        result = await email_service.send_error_alert(error_data)
        print(f"   Error alert result: {'✅ Success' if result else '❌ Failed'}")
        
        print("\n🎉 All email tests completed!")
        
    except Exception as e:
        print(f"❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()


@pytest.mark.asyncio
async def test_template_rendering():
    """Test template rendering without sending emails."""
    print("\n🎨 Testing template rendering...")
    
    # Minimal config for template testing
    smtp_config = {
        'sender_email': 'test@example.com',
        'sender_password': 'test-password',
        'recipients': ['recipient@example.com']
    }
    
    try:
        email_service = EmailService(smtp_config)
        
        # Test signal template rendering
        signal_data = {
            'symbol': 'BTC/USD',
            'signal_type': 'LONG',
            'confidence': 0.85,
            'timestamp': datetime.now(timezone.utc),
            'price': 45000.50
        }
        
        # This will use fallback HTML generation
        html_content = email_service._generate_basic_signal_html({
            'symbol': signal_data['symbol'],
            'signal_type': signal_data['signal_type'],
            'confidence_percent': signal_data['confidence'] * 100,
            'price': signal_data['price'],
            'formatted_timestamp': signal_data['timestamp'].strftime('%Y-%m-%d %H:%M:%S UTC')
        })
        
        print("✅ Signal template rendering successful")
        print(f"   Generated HTML length: {len(html_content)} characters")
        
        # Test HTML processing
        processed_html = email_service._process_html_for_email(html_content)
        print(f"✅ HTML processing successful")
        print(f"   Processed HTML length: {len(processed_html)} characters")
        
    except Exception as e:
        print(f"❌ Template rendering error: {e}")


if __name__ == "__main__":
    print("🧪 EmailService Test Suite")
    print("=" * 50)
    
    # Test template rendering first (doesn't require email config)
    asyncio.run(test_template_rendering())
    
    # Test actual email sending (requires email config)
    asyncio.run(test_email_service())
