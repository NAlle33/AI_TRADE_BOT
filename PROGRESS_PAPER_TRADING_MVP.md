# Paper Trading MVP Progress

This document summarizes what has been implemented for the MVP vertical slice, what remains, and how it maps to the plan in PAPER_TRADING_IMPLEMENTATION_PLAN.md.

See: PAPER_TRADING_IMPLEMENTATION_PLAN.md (optimized) for the full roadmap and architecture alignment.

## What’s Implemented (MVP Vertical Slice)

- Config and UTC conventions
  - `trading-bot-v2/config/paper_trading_config.yaml` with initial capital, symbol, timeframe, DB path, execution and risk params
  - UTC-only timestamps across components

- Database schema and repositories
  - `trading-bot-v2/database/schema.sql` (normalized tables + uniqueness + idempotency guard)
  - Database manager and repositories:
    - Bars, Executions (idempotency), Signals, Orders, Fills, Positions, Portfolio, Performance (insert)

- Real-time data path (replay for MVP)
  - `dataset/replayer.py`: Synthetic per-minute event generator
  - `dataset/bar_aggregator.py`: 4h OHLC aggregation emitting finalized bars only

- Trading pipeline (rule-based MVP)
  - `trading/real_time_features.py`: simple momentum feature
  - `trading/signal_processor.py`: rule-based LONG signal if momentum > 0
  - `trading/paper_execution.py`: market fill simulation with slippage and fees
  - `trading/paper_portfolio.py`: state-only portfolio (cash/positions)
  - `trading/paper_accounting.py`: mark-to-market P&L

- Orchestrator and scheduler placeholder
  - `paper_trading_bot.py`: end-to-end loop wired
    - Now supports CLI flags:
      - `--duration-minutes`, `--start-price`, `--step`, `--start-time-utc`, `--live`
    - Default uses replay for a 4h+5m cycle
  - `scheduler/trading_scheduler.py`: stub for future bar-close scheduling

- Logging and health utils
  - `utils/logging/trade_logger.py`: JSON logging, datetime-safe
  - `utils/health/checks.py`: stubs for DB/feed/disk health
  - `utils/time_provider.py`: UTC-aware time abstraction

- Tests (initial stubs)
  - `tests/paper_trading/test_idempotency.py`: executions uniqueness
  - `tests/paper_trading/test_utc_and_health.py`: UTC provider and disk health
  - `tests/paper_trading/test_portfolio_state.py`: basic portfolio transitions
  - `tests/conftest.py`: import path fix for hyphenated directory

## How to Run

- Initialize DB
  - `python3 trading-bot-v2/scripts/init_paper_db.py`
- Run orchestrator (replay)
  - `python3 trading-bot-v2/paper_trading_bot.py`
- Optional flags
  - `--duration-minutes 490` (simulate >2 bars)
  - `--start-price 30000 --step 3.5`
  - `--start-time-utc 2024-02-01T00:00:00+00:00`
  - `--live` (uses real Twelve Data WebSocket client with model inference)
    - Requires `TWELVE_DATA_API_KEY` in environment
    - Optional: override WS URL via `TWELVE_DATA_WS_URL`
    - Optional: set `TWELVE_DATA_BACKFILL_MINUTES` for pre-seeding aggregator
    - Model inference enabled by default (set `use_model_inference: false` in config to disable)

## What’s Left (Next Iterations)

Note: You can pre-seed the aggregator with minute backfill via env var `TWELVE_DATA_BACKFILL_MINUTES` (e.g., 120) before live stream starts.

Aligned with PAPER_TRADING_IMPLEMENTATION_PLAN.md Phases 2–5 and beyond:

1. Data and inference ✅ COMPLETED
   - Twelve Data WebSocket client implemented with health monitoring and backfill
   - Real-time model inference integrated (trading/real_time_inference.py)
   - Ensemble model integration with device detection and confidence scoring
   - Enhanced feature engineering with sequence generation for model input

2. Decisioning and risk ✅ COMPLETED
   - Model-based signals implemented with rule-based fallback
   - Advanced risk management integrated with Kelly criterion position sizing
   - Signal processor enhanced with confidence thresholds and uncertainty filtering
   - Risk-adjusted position sizing with portfolio-level controls

3. Persistence and idempotency
   - Repositories for performance metrics usage (write paths in orchestrator)
   - Ensure idempotency is enforced on all write paths and bar processing

4. Scheduling and health
   - Implement bar-close scheduler (asyncio/APScheduler) and health checks
   - Add health endpoint/CLI to probe feed/DB/freshness

5. Monitoring and analytics
   - Extend existing `trading_performance_analysis.py` to read paper trading DB
   - Add alerting (alerts/alert_manager.py) with thresholds and summaries

6. Testing and validation
   - Expand unit tests (portfolio math, accounting, aggregator edge cases)
   - Add integration tests for multi-bar cycles and restart resume
   - Backtest validation via `validation/paper_backtest.py`

7. Production polish
   - Paper production config (paper_production_config.yaml)
   - Deployment scripts and backup procedures
   - Documentation updates (CLAUDE.md additions)

## References

- Architecture and plan: `PAPER_TRADING_IMPLEMENTATION_PLAN.md`
- Repository structure and standards: `CLAUDE.md`

