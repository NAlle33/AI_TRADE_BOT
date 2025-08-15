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