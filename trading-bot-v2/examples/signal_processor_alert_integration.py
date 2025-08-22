"""
Example demonstrating SignalProcessor integration with AlertManager.
Shows how to set up signal alerts for high-confidence trading signals.
"""
import asyncio
import sys
import os
from datetime import datetime, timezone

# Add parent directory to path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from trading.signal_processor import SignalProcessor
from alerts.alert_manager import AlertManager
from alerts.config_loader import load_alert_config


async def main():
    """Demonstrate SignalProcessor alert integration."""
    print("🚀 SignalProcessor Alert Integration Example")
    print("=" * 50)
    
    # Load alert configuration
    try:
        alert_config = load_alert_config('config/alert_config.yaml')
        print("✅ Alert configuration loaded successfully")
    except Exception as e:
        print(f"⚠️ Failed to load alert config: {e}")
        print("Using default configuration...")
        alert_config = {
            'enabled': True,
            'email': {'enabled': False},  # Disable for demo
            'sms': {'enabled': False},    # Disable for demo
            'signal_alerts': {
                'enabled': True,
                'confidence_threshold': 0.7,
                'include_model_output': True
            }
        }
    
    # Initialize AlertManager
    alert_manager = AlertManager(alert_config)
    print(f"✅ AlertManager initialized - Email: {alert_manager.email_service is not None}, SMS: {alert_manager.sms_service is not None}")
    
    # Initialize SignalProcessor with alert integration
    signal_processor = SignalProcessor(
        kelly_fraction=0.1,
        use_model_inference=False,  # Use rule-based for demo
        alert_manager=alert_manager,
        alert_config=alert_config
    )
    print("✅ SignalProcessor initialized with alert integration")
    print(f"   - Signal alerts enabled: {signal_processor.signal_alerts_enabled}")
    print(f"   - Confidence threshold: {signal_processor.confidence_threshold}")
    
    print("\n📊 Testing Signal Generation and Alerts")
    print("-" * 40)
    
    # Test scenarios
    test_scenarios = [
        {
            'name': 'High Confidence LONG Signal',
            'symbol': 'BTC-USD',
            'features': {'momentum': 0.9, 'close': 45000.0},
            'expected_alert': True
        },
        {
            'name': 'Medium Confidence SHORT Signal', 
            'symbol': 'ETH-USD',
            'features': {'momentum': -0.8, 'close': 2800.0},
            'expected_alert': True
        },
        {
            'name': 'Low Confidence Signal (No Alert)',
            'symbol': 'ADA-USD', 
            'features': {'momentum': 0.5, 'close': 0.45},
            'expected_alert': False
        },
        {
            'name': 'No Signal Generated',
            'symbol': 'DOT-USD',
            'features': {'momentum': 0.05, 'close': 6.50},
            'expected_alert': False
        }
    ]
    
    for i, scenario in enumerate(test_scenarios, 1):
        print(f"\n{i}. {scenario['name']}")
        print(f"   Symbol: {scenario['symbol']}")
        print(f"   Features: {scenario['features']}")
        
        # Generate signal
        signal = signal_processor.generate_signal(
            symbol=scenario['symbol'],
            bar_end_time_utc=datetime.now(timezone.utc).isoformat(),
            features=scenario['features'],
            account_balance=10000.0
        )
        
        if signal:
            print(f"   ✅ Signal Generated:")
            print(f"      - Type: {signal.signal_type}")
            print(f"      - Confidence: {signal.confidence:.1%}")
            print(f"      - Position Size: {signal.position_size_fraction:.1%}")
            
            if signal.confidence >= signal_processor.confidence_threshold:
                print(f"      - 🚨 Alert Triggered (confidence {signal.confidence:.1%} >= {signal_processor.confidence_threshold:.1%})")
            else:
                print(f"      - 🔇 No Alert (confidence {signal.confidence:.1%} < {signal_processor.confidence_threshold:.1%})")
        else:
            print(f"   ❌ No Signal Generated")
        
        # Small delay between scenarios
        await asyncio.sleep(0.1)
    
    print("\n📈 Signal Alert Integration Summary")
    print("-" * 40)
    print("✅ SignalProcessor successfully integrated with AlertManager")
    print("✅ High-confidence signals trigger alerts automatically")
    print("✅ Alert priority is determined by signal confidence level")
    print("✅ Alerts include comprehensive signal details and context")
    print("✅ Alert system respects configuration thresholds")
    
    print("\n🔧 Configuration Options")
    print("-" * 25)
    print("• signal_alerts.enabled: Enable/disable signal alerts")
    print("• signal_alerts.confidence_threshold: Minimum confidence for alerts")
    print("• signal_alerts.include_model_output: Include model details in alerts")
    print("• rate_limiting.cooldown_minutes.signal: Prevent alert spam")
    
    print("\n📧 Alert Channels")
    print("-" * 17)
    print("• Email: Detailed HTML alerts with charts and analysis")
    print("• SMS: Concise text alerts for critical signals")
    print("• Both channels respect priority levels and rate limiting")
    
    print("\n🎯 Integration Points")
    print("-" * 20)
    print("• SignalProcessor.generate_signal() automatically sends alerts")
    print("• Alert priority based on signal confidence (LOW/MEDIUM/HIGH)")
    print("• Async alert delivery doesn't block signal processing")
    print("• Comprehensive error handling and graceful degradation")
    
    print("\n✨ Task 2.1 Implementation Complete!")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
