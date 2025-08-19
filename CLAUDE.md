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
  - `dataset/`: Data collection, caching, and real-time streaming (historical_cache/, cache/)
  - `models/`: HRM architecture and neural network components
  - `trading/`: Live trading, risk management, execution, and paper trading
  - `config/`: YAML configuration files for different environments
  - `checkpoints/`: Model weights and training state
  - `scheduler/`: Async trading scheduler and bar processing coordination
  - `utils/`: Logging, health monitoring, recovery, and time utilities
  - `scripts/`: Process management and health check tools
  - `database/`: Paper trading database schema and repositories
  - `tests/`: Comprehensive test suite including integration tests

### Data Flow
1. **Data Collection**: Twelve Data API → `dataset/build_trading_dataset.py` → Cached historical data
2. **Real-time Streaming**: `dataset/real_time_client.py` → WebSocket streaming → `dataset/bar_aggregator.py` → 4h bars
3. **Feature Engineering**: `trading/real_time_features.py` → 20+ technical indicators and rolling windows
4. **Model Training**: `pretrain.py` → HRM models trained on prepared sequences
5. **Signal Generation**: `trading/signal_processor.py` → Model inference + risk management → Trading signals
6. **Paper Trading**: `scheduler/trading_scheduler.py` → Bar-close execution → `trading/paper_execution.py`
7. **Live Trading**: `trading/bot.py` → Real-time decision making and order execution

### Key Components

#### Core ML Components
- **HRM Model**: `models/hrm/hrm_act_v1.py` - Core hierarchical reasoning architecture with adaptive computation
- **Ensemble System**: `trading/ensemble_model.py` - Combines multiple specialized models
- **Real-time Inference**: `trading/real_time_inference.py` - Live model inference with ensemble support

#### Data & Features
- **Data Pipeline**: `dataset/` - Historical data download, intelligent caching system
- **Real-time Client**: `dataset/real_time_client.py` - WebSocket streaming with auto-reconnect
- **Bar Aggregator**: `dataset/bar_aggregator.py` - 4h OHLCV aggregation with idempotency
- **Feature Engine**: `trading/real_time_features.py` - 20+ technical indicators with rolling windows

#### Trading & Risk Management
- **Signal Processor**: `trading/signal_processor.py` - Model inference + rule-based fallback + Kelly sizing
- **Advanced Risk**: `trading/advanced_risk.py` - Kelly criterion, VaR, dynamic position sizing
- **Decision Engine**: `trading/paper_decision_engine.py` - Stop-loss, take-profit, portfolio risk controls
- **Paper Execution**: `trading/paper_execution.py` - Market/Limit/TWAP/VWAP simulation with realistic slippage
- **Paper Accounting**: `trading/paper_accounting.py` - P&L tracking, risk metrics (Sharpe, Sortino, VaR)

#### Orchestration & Monitoring
- **Trading Scheduler**: `scheduler/trading_scheduler.py` - Async bar-close driven execution
- **Bar Processor**: `scheduler/bar_processor.py` - Trading pipeline coordination with idempotency
- **Health Monitoring**: `utils/health/checks.py` - System health, DB connectivity, resource monitoring
- **Recovery Manager**: `utils/recovery/recovery_manager.py` - State recovery and idempotency guards

#### Paper Trading System
- **Async Orchestrator**: `paper_trading_bot_async.py` - Complete async paper trading system
- **Database Layer**: `database/` - Normalized schema with repositories for all trading entities
- **Process Management**: `scripts/run_paper_bot.sh` - Daemonization, auto-restart, log rotation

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

### Paper Trading Operations
```bash
# Run paper trading bot (async version - recommended)
cd trading-bot-v2
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" python paper_trading_bot_async.py --live

# Run paper trading bot (sync version)
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" python paper_trading_bot.py --live

# Run with replay data for testing
python paper_trading_bot.py --duration-minutes 300 --start-price 50000 --step 10

# Process management (production)
./scripts/run_paper_bot.sh start    # Start bot as daemon
./scripts/run_paper_bot.sh status   # Check status
./scripts/run_paper_bot.sh stop     # Stop bot
./scripts/run_paper_bot.sh restart  # Restart bot
./scripts/run_paper_bot.sh health   # Run health check
```

### Live Trading Operations
```bash
# Run live trading bot (testnet)
TWELVE_DATA_API_KEY="20489448e1c74604a7c1450c59239a0f" timeout 30s python trading-bot-v2/trading/bot.py

# Performance analysis
python trading_performance_analysis.py

# Verify backtest data
python verify_backtest_data.py
```

### Health Monitoring & Diagnostics
```bash
# Comprehensive health check
python scripts/health_check.py

# Health check with JSON output
python scripts/health_check.py --format json

# Continuous health monitoring
python scripts/health_check.py --watch --interval 60

# Check system resources
python scripts/health_check.py --format summary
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
- `config/paper_trading_config.yaml`: Paper trading configuration with risk parameters
- `optimized_config.json`: Auto-generated optimal hyperparameters

### Paper Trading Configuration
The paper trading system uses `config/paper_trading_config.yaml`:
```yaml
# Paper Trading Config (UTC-only)
initial_capital: 10000.0
symbol: BTCUSD
timeframe: "4h"

# Model inference settings
use_model_inference: true
model_configs: null  # Will use default checkpoint discovery

database:
  path: "trading-bot-v2/database/paper_trading.db"

execution:
  slippage_bps: 1.0
  fee_bps: 2.0

risk:
  kelly_fraction: 0.1
  max_daily_loss: 0.05
  use_kelly: true
  max_leverage: 2.0
```

## Data Structure

### Input Data Format
- Sequences: `(batch_size, seq_len, features)` 
- Labels: `(batch_size, 3)` for [wait, short, long] actions
- Features include OHLCV, technical indicators, market microstructure

### Model Checkpoints
- `checkpoints/best_model_epoch_*.pt`: Training checkpoints
- `optimal_model_best.pt`: Best performing model from optimization
- Models auto-save every few epochs during training

### Paper Trading Database Structure
The paper trading system uses SQLite with normalized schema:
- `bars`: Finalized 4h OHLCV data with unique constraints
- `signals`: Generated trading signals linked to bars
- `orders`: Simulated orders with status tracking
- `fills`: Execution results with slippage and fees
- `positions`: Current position state per symbol
- `portfolio_snapshots`: Portfolio value and P&L over time
- `performance_metrics`: Risk metrics (Sharpe, Sortino, VaR)
- `executions`: Idempotency guard to prevent duplicate processing
- `transaction_states`: Enhanced idempotency with recovery support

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
- Advanced risk metrics: Sharpe ratio, Sortino ratio, VaR, max drawdown

### Paper Trading Features
- Realistic order execution simulation with multiple order types
- Market impact and slippage modeling
- Comprehensive P&L tracking and performance attribution
- Real-time health monitoring and system recovery
- Async bar-close driven execution with idempotency guards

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

### Paper Trading Issues
- **Database Locked**: Stop paper trading bot before running manual database operations
- **WebSocket Connection**: Check network connectivity; system falls back to REST polling
- **Model Loading**: Ensure model checkpoints exist; system falls back to rule-based signals
- **Health Check Failures**: Run `python scripts/health_check.py` for detailed diagnostics
- **Process Management**: Use `./scripts/run_paper_bot.sh status` to check daemon status

### Performance Issues
- Use mixed precision training: enabled by default in training scripts
- Enable model quantization: `quantized_model = quantize_model(model)`
- Reduce sequence length or batch size if OOM errors occur

### Data Issues
- Check API rate limits (800 calls/day free tier)
- Use cached data during development to avoid API calls
- Verify data files exist in `data/` directory before training
- **Real-time Data**: WebSocket may disconnect; auto-reconnect with exponential backoff
- **Bar Aggregation**: 4h bars only emit on close; partial bars are cached for recovery

### Health Monitoring
- **System Health**: `python scripts/health_check.py` provides comprehensive diagnostics
- **Database Health**: Checks connectivity, disk space, and data freshness
- **Process Health**: Monitors CPU, memory usage, and last processed bar age
- **Recovery**: System automatically recovers from failures using idempotency guards