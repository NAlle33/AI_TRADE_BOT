#!/usr/bin/env python3
# test_setup.py - Verifiera att allt fungerar

import sys
import importlib

def test_imports():
    """Testa att alla kritiska imports fungerar"""
    
    required_modules = [
        'torch',
        'numpy',
        'pandas',
        'talib',
        'twelvedata',
        'websockets',
        'wandb'
    ]
    
    print("🔍 Testing imports...")
    
    for module in required_modules:
        try:
            importlib.import_module(module)
            print(f"✅ {module}")
        except ImportError as e:
            print(f"❌ {module}: {e}")
            return False
    
    # Test HRM model
    try:
        from models.hrm.hrm_act_v1 import HierarchicalReasoningModel_ACTV1
        print("✅ HRM Model")
    except ImportError as e:
        print(f"❌ HRM Model: {e}")
        return False
    
    print("\n✅ All imports successful!")
    return True

def test_api_keys():
    """Kontrollera API nycklar"""
    import os
    from dotenv import load_dotenv
    
    load_dotenv()
    
    print("\n🔑 Checking API keys...")
    
    keys = {
        'TWELVE_DATA_API_KEY': os.getenv('TWELVE_DATA_API_KEY'),
        'HYPERLIQUID_PRIVATE_KEY': os.getenv('HYPERLIQUID_PRIVATE_KEY')
    }
    
    for key_name, key_value in keys.items():
        if key_value and key_value != 'your_key_here':
            print(f"✅ {key_name}: Set")
        else:
            print(f"❌ {key_name}: Missing")
    
    return all(k and k != 'your_key_here' for k in keys.values())

def test_data_connection():
    """Testa Twelve Data anslutning"""
    import os
    from dotenv import load_dotenv
    from twelvedata import TDClient
    
    load_dotenv()
    api_key = os.getenv('TWELVE_DATA_API_KEY')
    
    if not api_key or api_key == 'your_key_here':
        print("⚠️ Skipping data test - no API key")
        return False
    
    print("\n📊 Testing Twelve Data connection...")
    
    try:
        td = TDClient(apikey=api_key)
        # Test med en enkel request
        data = td.time_series(
            symbol="BTC/USD",
            interval="1h",
            outputsize=10
        ).as_pandas()
        
        if not data.empty:
            print(f"✅ Data connection working! Got {len(data)} rows")
            print(f"   Latest BTC price: ${data['close'].iloc[-1]:,.2f}")
            return True
    except Exception as e:
        print(f"❌ Data connection failed: {e}")
        return False

if __name__ == "__main__":
    print("=" * 50)
    print("🤖 TRADING BOT SETUP VERIFICATION")
    print("=" * 50)
    
    # Run tests
    imports_ok = test_imports()
    keys_ok = test_api_keys()
    
    if keys_ok:
        data_ok = test_data_connection()
    else:
        print("\n⚠️ Add API keys to .env before testing data connection")
        data_ok = False
    
    # Summary
    print("\n" + "=" * 50)
    print("📋 SUMMARY")
    print("=" * 50)
    
    if imports_ok and keys_ok and data_ok:
        print("✅ Everything is ready! You can start training.")
        print("\nNext step: python dataset/build_trading_dataset.py")
    elif imports_ok and not keys_ok:
        print("⚠️ Setup complete but API keys missing.")
        print("\n1. Get Twelve Data key: https://twelvedata.com/")
        print("2. Get Hyperliquid key: Follow their docs")
        print("3. Add keys to .env file")
    else:
        print("❌ Setup incomplete. Fix the issues above.")