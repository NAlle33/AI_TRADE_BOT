# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is an AI-powered cryptocurrency trading bot built on the HRM (Hierarchical Reasoning Model) architecture. The bot uses advanced machine learning techniques to analyze market data and execute trades automatically. There are two main versions:

- **Root level**: Basic version with initial setup
- **trading-bot-v2/**: Advanced version with ensemble models, sophisticated risk management, and real-time execution

## Architecture

### Project Structure
- **Root Level**: Basic setup scripts and legacy components
- **trading-bot-v2/**: Main advanced implementation with sophisticated ML pipeline
  - `dataset/`: Data collection and caching (historical_cache/, cache/)
  - `models/`: HRM architecture and neural network components
  - `trading/`: Live trading, risk management, and execution
  - `config/`: YAML configuration files for different environments
  - `checkpoints/`: Model weights and training state

### Data Flow
1. **Data Collection**: Twelve Data API → `dataset/build_trading_dataset.py` → Cached historical data
2. **Feature Engineering**: `trading/enhanced_features.py` → Advanced technical indicators and market microstructure features  
3. **Model Training**: `pretrain.py` → HRM models trained on prepared sequences
4. **Live Trading**: `trading/bot.py` → Real-time decision making and order execution

### Key Components
- **HRM Model**: `models/hrm/hrm_act_v1.py` - Core hierarchical reasoning architecture with adaptive computation
- **Ensemble System**: `trading/ensemble_model.py` - Combines multiple specialized models
- **Risk Management**: `trading/advanced_risk.py` - Kelly criterion, VaR, dynamic position sizing
- **Execution Engine**: `trading/execution_engine.py` - Smart order routing, TWAP, slippage minimization
- **Data Pipeline**: `dataset/` - Historical data download, intelligent caching system
- **Optimization**: Multi-timeframe and hyperparameter optimization with Optuna

## Common Commands

### Environment Setup
```bash
# Initial setup (run once)
chmod +x setup_trading_bot.sh
./setup_trading_bot.sh

# Verify installation
python test_setup.py
```

### Data Management  
```bash
# Build trading dataset (requires TWELVE_DATA_API_KEY)
cd trading-bot-v2
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" python dataset/build_trading_dataset.py

# Download historical data with parallel workers  
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" python dataset/download_historical_data.py --workers 2

# Check data statistics
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" python dataset/download_historical_data.py --stats
```

### Model Training
```bash
# Basic training
python pretrain.py data_path=data/trading epochs=10000

# Train optimal model with hyperparameter tuning  
python train_optimal_model.py

# Multi-timeframe optimization
python multi_timeframe_optimizer.py
```

### Trading Operations
```bash
# Run trading bot (testnet)
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" timeout 30s python trading-bot-v2/trading/bot.py

# Performance analysis
python trading_performance_analysis.py

# Verify backtest data
python verify_backtest_data.py
```

### Development & Testing
```bash
# Verify setup and dependencies
python test_setup.py

# Run tests (uses pytest) - Note: tests/ directory exists but may be empty
pytest trading-bot-v2/tests/ -v

# Quick timeframe test
python trading-bot-v2/quick_timeframe_test.py

# ML optimization
python trading-bot-v2/ml_optimization.py

# Test data pipeline and model loading
python trading-bot-v2/verify_backtest_data.py

# Performance analysis
python trading-bot-v2/trading_performance_analysis.py
```

## Configuration

### Environment Variables (.env)
- `TWELVE_DATA_API_KEY`: Required for data fetching (pre-configured: 20489448e1c74604a7c1450c59239a0f)
- `HYPERLIQUID_PRIVATE_KEY`: Required for live trading  
- `WANDB_API_KEY`: Optional for experiment tracking

### Config Files
- `config/trading_config.yaml`: Main trading parameters, risk limits, indicators
- `config/production_config.yaml`: Production deployment settings
- `optimized_config.json`: Auto-generated optimal hyperparameters

## Data Structure

### Input Data Format
- Sequences: `(batch_size, seq_len, features)` 
- Labels: `(batch_size, 3)` for [wait, short, long] actions
- Features include OHLCV, technical indicators, market microstructure

### Model Checkpoints
- `checkpoints/best_model_epoch_*.pt`: Training checkpoints
- `optimal_model_best.pt`: Best performing model from optimization
- Models auto-save every few epochs during training

## Key Dependencies

Critical packages that must be available:
- `torch>=2.0.0`: Core ML framework with MPS support
- `twelvedata`: Financial data API client
- `talib`: Technical analysis indicators  
- `websockets`: Real-time data streaming
- `ccxt`: Multi-exchange trading
- `optuna`: Hyperparameter optimization
- `wandb`: Experiment tracking

## Development Notes

### Device Support
- Automatically detects CUDA, MPS (Apple Silicon), or CPU via `utils/device_utils.py`
- Mixed precision training enabled for 2x speedup
- Model quantization available for 4x inference speedup

### Caching Strategy  
- Intelligent caching in `dataset/cache/` and `dataset/historical_cache/`
- Cache keys include date to ensure fresh data
- Graceful fallback to cached data when API unavailable

### Risk Management
- Multiple safety layers: position limits, daily loss limits, VaR monitoring
- Kelly criterion for dynamic position sizing
- Real-time portfolio correlation tracking

### Trading Execution
- Smart order routing across multiple exchanges
- TWAP/VWAP algorithms for large orders
- Slippage estimation and minimization

## Troubleshooting

### Common Issues
- **API Key Missing**: TWELVE_DATA_API_KEY is pre-configured in commands, but check `.env` if issues persist
- **TA-Lib Installation**: May need `brew install ta-lib` or `apt-get install ta-lib`  
- **CUDA/MPS Issues**: Device detection handled automatically by `utils/device_utils.py`
- **Import Errors**: Run `python test_setup.py` to verify all dependencies installed
- **Path Issues**: Most scripts should be run from project root or trading-bot-v2/ directory

### Performance Issues
- Use mixed precision training: enabled by default in training scripts
- Enable model quantization: `quantized_model = quantize_model(model)`
- Reduce sequence length or batch size if OOM errors occur

### Data Issues  
- Check API rate limits (800 calls/day free tier)
- Use cached data during development to avoid API calls
- Verify data files exist in `data/` directory before training