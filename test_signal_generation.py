#!/usr/bin/env python3
"""
Test script to verify signal generation is working correctly.
"""
import sys
import os
sys.path.append('trading-bot-v2')

from trading.signal_processor import SignalProcessor
from datetime import datetime, timezone

def test_signal_generation():
    """Test signal generation with various scenarios."""
    print("🧪 Testing Signal Generation")
    print("=" * 50)
    
    # Initialize signal processor (rule-based mode for testing)
    signal_processor = SignalProcessor(
        kelly_fraction=0.1,
        use_model_inference=False,  # Use rule-based for testing
        alert_manager=None
    )
    
    print(f"✅ SignalProcessor initialized")
    print(f"   - Model inference: {signal_processor.use_model_inference}")
    print(f"   - Kelly fraction: {signal_processor.kelly_fraction}")
    
    # Test scenarios
    test_scenarios = [
        {
            "name": "Strong Positive Momentum",
            "features": {"momentum": 0.05, "close": 55000.0},
            "expected": "LONG"
        },
        {
            "name": "Weak Positive Momentum", 
            "features": {"momentum": 0.001, "close": 50500.0},
            "expected": "LONG"
        },
        {
            "name": "No Momentum",
            "features": {"momentum": 0.0, "close": 50000.0},
            "expected": "None"
        },
        {
            "name": "Strong Negative Momentum",
            "features": {"momentum": -0.15, "close": 48000.0},
            "expected": "SELL"
        },
        {
            "name": "Weak Negative Momentum",
            "features": {"momentum": -0.05, "close": 49500.0},
            "expected": "None"
        }
    ]
    
    print(f"\n📊 Testing {len(test_scenarios)} scenarios:")
    print("-" * 50)
    
    for i, scenario in enumerate(test_scenarios, 1):
        print(f"\n{i}. {scenario['name']}")
        print(f"   Features: {scenario['features']}")
        print(f"   Expected: {scenario['expected']}")
        
        # Generate signal
        signal = signal_processor.generate_signal(
            symbol="BTCUSD",
            bar_end_time_utc=datetime.now(timezone.utc).isoformat(),
            features=scenario['features'],
            account_balance=10000.0
        )
        
        if signal:
            print(f"   ✅ Signal Generated:")
            print(f"      - Type: {signal.signal_type}")
            print(f"      - Confidence: {signal.confidence:.3f}")
            print(f"      - Position Size: {signal.position_size_fraction:.3f}")
            
            # Check if matches expected
            if signal.signal_type == scenario['expected']:
                print(f"      - ✅ Matches expected result")
            else:
                print(f"      - ❌ Expected {scenario['expected']}, got {signal.signal_type}")
        else:
            print(f"   ❌ No Signal Generated")
            if scenario['expected'] == "None":
                print(f"      - ✅ Matches expected result (no signal)")
            else:
                print(f"      - ❌ Expected {scenario['expected']}, got None")
    
    print(f"\n🔍 Testing with actual bar data from database...")
    
    # Test with realistic features based on our current data
    # Price went from 50000 → 51195 → 54790, so momentum should be positive
    realistic_features = {
        "momentum": 0.02,  # 2% positive momentum
        "close": 54790.0,
        "roc_1": 0.07,  # 7% rate of change
        "price_change": 0.0958  # ~9.6% price change
    }
    
    print(f"   Features: {realistic_features}")
    
    signal = signal_processor.generate_signal(
        symbol="BTCUSD",
        bar_end_time_utc="2024-01-01T08:00:00+00:00",
        features=realistic_features,
        account_balance=10000.0
    )
    
    if signal:
        print(f"   ✅ Signal Generated:")
        print(f"      - Type: {signal.signal_type}")
        print(f"      - Confidence: {signal.confidence:.3f}")
        print(f"      - Position Size: {signal.position_size_fraction:.3f}")
    else:
        print(f"   ❌ No Signal Generated (unexpected for positive momentum)")
    
    print(f"\n✅ Signal generation test completed!")

if __name__ == "__main__":
    test_signal_generation()
