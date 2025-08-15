# 🚀 QUICKSTART - Kopiera och kör detta!

## STEG 1: Setup Script (spara som `setup_trading_bot.sh`)

```bash
#!/bin/bash
# setup_trading_bot.sh

echo "🤖 Trading Bot Setup Starting..."

# 1. Skapa projektstruktur
mkdir -p trading-bot-v2/{dataset,models,trading,config,monitoring,tests,data,checkpoints,logs}

# 2. Kopiera HRM core files
cp -r ~/src/HRM/models ./trading-bot-v2/
cp -r ~/src/HRM/utils ./trading-bot-v2/
cp ~/src/HRM/dataset/common.py ./trading-bot-v2/dataset/

# 3. Installera dependencies
cd trading-bot-v2
cat > requirements.txt << 'EOF'
torch>=2.0.0
numpy
pandas
scikit-learn
adam-atan2
einops
tqdm
pydantic
argdantic
wandb
omegaconf
hydra-core
twelvedata
yfinance
TA-Lib
websockets
aiohttp
ccxt
matplotlib
plotly
streamlit
pytest
pytest-asyncio
python-dotenv
EOF

pip install -r requirements.txt

# 4. Skapa environment file
cat > .env << 'EOF'
TWELVE_DATA_API_KEY=your_key_here
HYPERLIQUID_PRIVATE_KEY=your_key_here
WANDB_API_KEY=optional_key_here
EOF

echo "✅ Setup complete! Now add your API keys to .env file"
```

## STEG 2: Skapa huvudfiler med Augment

Säg till Augment Agent:

```
"Create a complete trading bot implementation based on the HRM architecture. 
Use the provided code artifacts to:
1. Create dataset/build_trading_dataset.py 
2. Create trading/bot.py with Hyperliquid integration
3. Create trading/indicators.py with all technical indicators
4. Create config/trading_config.yaml
5. Set up the training pipeline
Follow the exact structure from the artifacts provided."
```

## STEG 3: Quick Test Script (spara som `test_setup.py`)

```python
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
```

## STEG 4: Första körningen

```bash
# 1. Kör setup
chmod +x setup_trading_bot.sh
./setup_trading_bot.sh

# 2. Lägg till dina API nycklar i .env

# 3. Verifiera setup
python test_setup.py

# 4. Om allt är grönt, bygg dataset (tar ~30 min)
python dataset/build_trading_dataset.py

# 5. Träna modellen (tar 2-4 timmar)
python pretrain.py data_path=data/trading epochs=10000

# 6. Starta bot!
python trading/bot.py
```

## 🎯 SISTA CHECKLISTAN:

| Component | Status | Action Needed |
|-----------|--------|---------------|
| HRM Repo | ✅ | - |
| Trading Bot Code | ✅ | Använd artifacts |
| Augment Agent | ✅ | - |
| Python Environment | ⏳ | Kör setup script |
| Twelve Data API | ❌ | Registrera & få nyckel |
| Hyperliquid Key | ❌ | Skapa wallet & få key |
| TA-Lib | ⏳ | Installera med apt/brew |
| Dataset | ⏳ | Bygg efter API keys |
| Trained Model | ⏳ | Träna efter dataset |
| Start Capital | ❌ | Sätt in $100-1000 |

## 🚨 VIKTIG INFO:

### För Twelve Data API:
- Gratis: 800 calls/dag (räcker för start)
- Betald: $29/månad för unlimited
- Registrera: https://twelvedata.com/pricing

### För Hyperliquid:
1. Gå till https://app.hyperliquid.xyz/
2. Skapa wallet (MetaMask eller liknande)
3. Generera API keys i settings
4. Sätt in testkapital (börja med $100)

### Om du fastnar:
```python
# Emergency debug script
import os
print("Python:", sys.version)
print("Torch:", torch.__version__)
print("Current dir:", os.getcwd())
print("HRM models exists:", os.path.exists("models/hrm"))
```

## 🎬 ACTION ITEMS:

1. **NU DIREKT**: Kör setup script
2. **INOM 10 MIN**: Registrera för API nycklar  
3. **INOM 30 MIN**: Kör test_setup.py
4. **INOM 1 TIMME**: Starta dataset building
5. **IKVÄLL**: Låt modellen träna över natten
6. **IMORGON**: Starta live trading!

**Du är 2-3 timmar från en fungerande trading bot!** 🚀
