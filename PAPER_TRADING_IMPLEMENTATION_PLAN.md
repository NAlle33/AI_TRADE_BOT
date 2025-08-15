# Paper Trading Bot Implementation Plan (Optimized)

## Overview
This plan implements a live paper trading system that connects to Twelve Data’s real-time WebSocket, runs a virtual $10,000 portfolio, validates live performance, persists all events to a database, and executes decisions on a 4-hour cadence when a new bar closes. The WebSocket streams continuously; the 4-hour cadence applies to bar aggregation and decision timing.

Key architectural alignments (per CLAUDE.md):
- Real-time data components live under dataset/
- Inference orchestration lives under trading/
- Cross-cutting logging utilities live under utils/ (or trading/utils/)
- Config-driven, testable modules with clear interfaces and UTC-first design

## Phase 0: Vertical Slice (End-to-End MVP)

Deliver a minimal, working pipeline in Week 1:
- Continuous WebSocket stream → 4h bar aggregation → simple signal (rule-based initially) → risk gate → paper execution → portfolio/accounting update → DB persistence → idempotent per (symbol, timeframe, bar_end_time)

### Components
- dataset/real_time_client.py: Twelve Data WebSocket wrapper (can be mocked/replayed in tests)
- dataset/bar_aggregator.py: Aggregates ticks/minute bars into 4h OHLCV and emits finalized bars
- trading/real_time_features.py: Minimal features needed for rule-based signal
- trading/signal_processor.py: Simple threshold rule (e.g., MA crossover) for MVP
- trading/paper_execution.py: Market fill simulation with basic slippage
- trading/paper_portfolio.py: State/positions/cash; no P&L math here
- trading/paper_accounting.py: Mark-to-market, realized/unrealized P&L, fees
- database/ (schema + repositories): Persist bars, signals, orders, fills, positions, portfolio snapshots
- paper_trading_bot.py: Orchestrates the loop; decisions only on finalized 4h bars

### Idempotency
- Enforce a unique key: (symbol, timeframe, bar_end_time) for decisions and trades. Prevent duplicate execution on restarts.

---

## Phase 1: Infrastructure Setup & Database Design

### Task 1.1: Database Schema Design (Normalized + Idempotency)
- Component: `trading-bot-v2/database/`
- Files:
  - `schema.sql`: Database DDL with uniqueness and foreign keys
  - `database_manager.py`: SQLite/PostgreSQL connection handler
  - `repositories/`: signals_repository.py, orders_repository.py, fills_repository.py, positions_repository.py, portfolio_repository.py, bars_repository.py, performance_repository.py
- Tables (normalized):
  - `bars` (id, symbol, timeframe, open, high, low, close, volume, end_time [UTC])
    - Constraint: unique(symbol, timeframe, end_time)
  - `signals` (id, bar_id, signal_type, confidence, model_output_json, created_at_utc)
    - Index: bar_id
  - `orders` (id, signal_id, symbol, side, qty, price, status, created_at_utc)
    - FK: signal_id → signals.id
  - `fills` (id, order_id, qty, price, fee, created_at_utc)
    - FK: order_id → orders.id
  - `positions` (id, symbol, qty, avg_price, realized_pnl, status, updated_at_utc)
  - `portfolio_snapshots` (id, bar_id, total_value, cash, unrealized_pnl, exposure, created_at_utc)
    - FK: bar_id → bars.id
  - `performance_metrics` (id, bar_id, sharpe, sortino, max_drawdown, win_rate, created_at_utc)
    - FK: bar_id → bars.id
  - Idempotency guard: `executions` (id, symbol, timeframe, bar_end_time_utc, signal_id)
    - Constraint: unique(symbol, timeframe, bar_end_time_utc)

### Task 1.2: Virtual Portfolio Manager (State only)
- Component: `trading-bot-v2/trading/paper_portfolio.py`
- Responsibilities:
  - Track virtual $10,000 initial cash, positions, and exposure
  - Open/close/update positions; enforce risk limits
  - Persist portfolio state (positions, cash)
  - No P&L computation here (delegated to accounting)

### Task 1.3: Configuration & Timezone
- Component: `trading-bot-v2/config/paper_trading_config.yaml`
- Settings:
  - Initial capital: $10,000
  - Timeframe: 4h bars
  - Risk parameters for paper mode
  - Database connection
  - Real-time data feed configuration
  - Timezone: UTC-only; all timestamps stored as UTC

### Task 1.4: Interfaces for Testability
- Components:
  - `trading-bot-v2/utils/time_provider.py`: Now() and sleep abstractions for deterministic tests
  - `trading-bot-v2/dataset/market_data_provider.py`: Interface implemented by real_time_client and by a test fixture/replayer

---

## Phase 2: Real-time Data Integration

### Task 2.1: Twelve Data WebSocket Client (Continuous Streaming)
- Component: `trading-bot-v2/dataset/real_time_client.py`
- Features:
  - Continuous WebSocket connection to Twelve Data
  - Subscribe to ticks or minute bars; do not “stream every 4 hours”
  - Data validation, error handling, auto-reconnect with backoff
  - Minimal REST backfill on startup; cache and respect rate limits
  - UTC timestamp normalization

### Task 2.2: 4-Hour Bar Aggregator
- Component: `trading-bot-v2/dataset/bar_aggregator.py`
- Features:
  - Aggregate incoming data into 4h OHLCV
  - Emit finalized bars only upon close (no partial-bar leakage)
  - Persist latest partial state to resume cleanly after restart
  - Enforce idempotency: do not re-emit a bar with the same (symbol, timeframe, end_time)

### Task 2.3: Real-time Feature Engineering
- Component: `trading-bot-v2/trading/real_time_features.py`
- Features:
  - Adapt `enhanced_features.py` patterns for streaming context
  - Maintain rolling windows for sequence generation
  - Normalize/scale features; cache recent data for inference
  - Strict use of finalized 4h bars for signals

### Task 2.4: Data Pipeline Integration
- Component: update `trading-bot-v2/dataset/build_trading_dataset.py`
- Modifications:
  - Add a real-time ingestion mode to merge live bars with historical cache
  - Maintain consistent schema and caching semantics
  - Handle gaps/quality issues with clear fallbacks

---

## Phase 3: Model Integration & Signal Generation

### Task 3.1: Real-time Model Inference
- Component: `trading-bot-v2/trading/real_time_inference.py` (or integrate with `trading/ensemble_model.py`)
- Features:
  - Load pre-trained HRM model checkpoints
  - Process real-time sequences for prediction
  - Use device detection (utils/device_utils.py), AMP/quantization for latency
  - Confidence scoring and thresholds
  - Optional ensemble aggregation via `trading/ensemble_model.py`

### Task 3.2: Signal Processing System
- Component: `trading-bot-v2/trading/signal_processor.py`
- Features:
  - Convert model outputs to trading signals
  - Filter/validate signals; cooldowns/caps
  - Risk-adjusted position sizing using Kelly (from `advanced_risk.py`)
  - Persist signals to DB (link to bar_id)
  - Track performance per signal type
  - Idempotency: one signal execution per (symbol, timeframe, bar_end_time)

### Task 3.3: Decision Engine
- Component: `trading-bot-v2/trading/paper_decision_engine.py`
- Features:
  - Integrate `advanced_risk.py` for portfolio-level controls
  - Position sizing optimization
  - Entry/exit timing rules on finalized bars
  - Stop-loss and take-profit policies

---

## Phase 4: Paper Trading Execution Engine

### Task 4.1: Paper Order Management
- Component: `trading-bot-v2/trading/paper_execution.py`
- Features:
  - Simulate market fills with configurable slippage/latency
  - TWAP/VWAP simulation for larger orders
  - Order state tracking (pending/filled/cancelled)
  - Record orders and fills distinctly in DB

### Task 4.2: Portfolio Accounting (Authoritative P&L)
- Component: `trading-bot-v2/trading/paper_accounting.py`
- Features:
  - Mark-to-market portfolio valuation
  - Realized and unrealized P&L calculations
  - Transaction cost simulation (maker/taker, flat percent)
  - Performance attribution (symbol, signal_type)
  - Risk metrics: VaR, Sharpe, Sortino

### Task 4.3: Trade Logging System (Consolidated under utils/)
- Component: `trading-bot-v2/utils/logging/trade_logger.py`
- Features:
  - JSON-structured logs with correlation IDs (bar_id, signal_id, order_id)
  - Signal-to-trade attribution
  - Performance metrics logging
  - Error/exception logging
  - Trade reconstruction capabilities

---

## Phase 5: Scheduler & Automation

### Task 5.1: Trading Scheduler (Bar-Close Driven)
- Component: `trading-bot-v2/scheduler/trading_scheduler.py`
- Features:
  - Trigger actions on finalized 4h bars (asyncio or APScheduler)
  - Drive inference, decision, and execution only at bar close
  - Idempotency guard to avoid duplicate runs per bar

### Task 5.2: Main Paper Trading Bot
- Component: `trading-bot-v2/paper_trading_bot.py`
- Features:
  - Integrate all components
  - Main loop coordinating streaming → aggregation → features → inference → decision → execution → persistence
  - Robust error handling, recovery, graceful shutdown
  - Configuration management (YAML + env)
  - UTC timestamping throughout

### Task 5.3: Process & Health Management
- Component: `trading-bot-v2/scripts/run_paper_bot.sh`
- Features:
  - Daemonization and automatic restart on failure
  - Log rotation/cleanup
  - Env var management
  - System resource monitoring
- Component: `trading-bot-v2/utils/health/checks.py`
  - Health checks: data feed status, DB connectivity/writability, disk space, last processed bar age

---

## Phase 6: Monitoring & Analytics

### Task 6.1: Performance Analysis (Extend Existing Tooling)
- Component: extend `trading-bot-v2/trading_performance_analysis.py` (or existing root script referenced in CLAUDE.md)
- Features:
  - Real-time portfolio visualization hooks
  - Trade history and P&L attribution
  - Signal accuracy tracking
  - Risk metrics dashboard

### Task 6.2: Analytics Engine
- Component: `trading-bot-v2/analytics/paper_analytics.py`
- Features:
  - Daily performance reports
  - Signal effectiveness analysis
  - Model performance tracking
  - Risk-adjusted returns and benchmark comparison

### Task 6.3: Alerting System
- Component: `trading-bot-v2/alerts/alert_manager.py`
- Features:
  - Performance threshold alerts
  - Error/failure notifications
  - Daily summaries
  - Risk limit breach warnings

---

## Phase 7: Testing & Validation

### Task 7.1: Unit Testing Suite
- Component: `trading-bot-v2/tests/paper_trading/`
- Tests:
  - Portfolio state transitions (open/scale/reduce/close)
  - Accounting math (realized/unrealized P&L, fees, slippage)
  - Aggregator (bar boundaries, restart resume, no duplicate bars)
  - Signal gating/thresholds and Kelly sizing stability
  - Idempotency: prevent duplicate execution per bar key

### Task 7.2: Integration Testing
- Component: `trading-bot-v2/tests/integration/`
- Tests:
  - End-to-end pipeline over a few bars using fixture data
  - DB read/write with uniqueness constraints
  - WebSocket reconnection and resume-from-checkpoint
  - Health checks behavior

### Task 7.3: Backtesting Validation
- Component: `trading-bot-v2/validation/paper_backtest.py`
- Features:
  - Replay historical 4h bars through the paper pipeline
  - Validate consistency with historical backtests
  - Compare performance metrics and risk controls

---

## Phase 8: Deployment & Operations

### Task 8.1: Production Configuration
- Component: `trading-bot-v2/config/paper_production_config.yaml`
- Settings:
  - Production DB settings
  - API rate limit configurations
  - Risk parameters for live operation
  - Monitoring/alert thresholds
  - Backup/recovery settings
  - UTC enforced everywhere

### Task 8.2: Deployment Scripts
- Component: `trading-bot-v2/deployment/`
- Scripts:
  - `deploy_paper_bot.sh`: Deployment automation
  - `backup_data.sh`: DB backup procedures
  - `health_check.py`: System health probe
  - `recovery_procedures.md`: Operational procedures

### Task 8.3: Documentation Updates
- Component: Update `CLAUDE.md`
- Additions:
  - Paper trading commands
  - Monitoring/troubleshooting guide
  - Performance analysis procedures (extending existing scripts)
  - Configuration management guide
  - Operational best practices

---

## Implementation Timeline (Lean, Vertical-Slice First)

### Week 1: Working Vertical Slice (Phases 0–2 minimal)
- WebSocket client + 4h aggregator (dataset/)
- Rule-based signal + execution + portfolio/accounting + DB persistence
- Idempotency per (symbol, timeframe, bar_end_time)
- Basic scheduler triggering on bar close

### Week 2: Core Logic (Phases 3–4)
- Replace rule-based with model inference (latency-optimized)
- Integrate advanced_risk and Kelly sizing
- Refine slippage/cost models and accounting

### Week 3: Automation & Hardening (Phase 5)
- Robust scheduler and process management
- Health checks and recovery workflows
- Strengthen idempotency and restart safety

### Week 4: Monitoring, Analytics, and Validation (Phases 6–8)
- Extend performance analysis; add alerts
- Comprehensive tests and backtest validation
- Deployment preparation and docs updates

---

## Key Integration Points

### Existing Components to Leverage
- `models/hrm/hrm_act_v1.py`: Core HRM model
- `trading/ensemble_model.py`: Multi-model/ensemble inference
- `trading/advanced_risk.py`: Risk management and Kelly sizing
- `trading/enhanced_features.py`: Feature engineering patterns
- `dataset/build_trading_dataset.py`: Data pipeline/caching
- `config/trading_config.yaml`: Base configuration
- `utils/device_utils.py`: Device detection and performance
- `trading_performance_analysis.py`: Performance analysis extension point

### New Components to Create
- Real-time streaming under dataset/
- 4-hour bar aggregator
- Paper portfolio + accounting separation
- Idempotent trade execution with DB uniqueness
- Bar-close scheduler with health checks
- Consolidated logging utilities under utils/

---

## Success Metrics

### Technical Metrics
- ≥99% uptime for bar-close scheduling
- <100ms model inference latency
- 100% trade logging accuracy
- Stable real-time data feed with auto-recovery

### Trading Performance Metrics
- Sharpe ratio > 1.0 target
- Max drawdown < 20%
- Win rate tracking and optimization
- Risk-adjusted returns vs. benchmark

### Operational Metrics
- Zero data loss during operation
- Automated recovery from failures
- Complete audit trail for all trades
- Regulatory compliance readiness

---

## Risk Management

### Technical Risks
- WebSocket stability and reconnection
- API rate limit handling for backfills
- Real-time data quality validation
- Idempotency to prevent duplicate trades on restart
- UTC consistency across components

### Trading Risks
- Position sizing limits and daily loss caps
- Correlation/volatility-aware exposure
- Slippage/cost assumptions dominating P&L

### Operational Risks
- Database backup and recovery
- Configuration management
- Logging/alerting coverage
- Health checks for data feed, DB, and disk space