"""
Paper Trading Orchestrator (MVP wiring):
- Load config
- Initialize DB
- Aggregate events into 4h bars
- For each finalized bar: compute features -> signal -> idempotency check -> execute -> update portfolio/accounting -> persist -> log
"""
from __future__ import annotations

import json
from pathlib import Path
from datetime import timezone, datetime
import yaml
import argparse

from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository
from database.repositories.executions_repository import ExecutionsRepository
from database.repositories.signals_repository import SignalsRepository
from database.repositories.orders_repository import OrdersRepository
from database.repositories.fills_repository import FillsRepository
from database.repositories.positions_repository import PositionsRepository
from database.repositories.portfolio_repository import PortfolioRepository

from dataset.real_time_client import RealTimeClient
from dataset.replayer import ReplayMarketDataProvider
from dataset.bar_aggregator import BarAggregator

from trading.real_time_features import compute_features
from trading.signal_processor import SignalProcessor
from trading.paper_execution import PaperExecution
from trading.paper_portfolio import PaperPortfolio
from trading.paper_accounting import PaperAccounting

from utils.logging.trade_logger import get_logger
from utils.time_provider import SystemTimeProvider

CONFIG_PATH = Path('trading-bot-v2/config/paper_trading_config.yaml')
SCHEMA_PATH = Path('trading-bot-v2/database/schema.sql')


def load_config():
    """Load and validate configuration from YAML file"""
    try:
        with open(CONFIG_PATH, 'r') as f:
            config = yaml.safe_load(f)

        # Validate required configuration fields
        validate_config(config)
        return config

    except FileNotFoundError:
        raise RuntimeError(f"Configuration file not found: {CONFIG_PATH}")
    except yaml.YAMLError as e:
        raise RuntimeError(f"Invalid YAML configuration: {e}")


def validate_config(config: dict) -> None:
    """Validate configuration structure and required fields"""
    required_fields = {
        'database': {'path'},
        'symbol': str,
        'timeframe': str,
        'initial_capital': (int, float),
        'risk': {'kelly_fraction'},
        'execution': {'slippage_bps', 'fee_bps'}
    }

    for field, field_type in required_fields.items():
        if field not in config:
            raise ValueError(f"Missing required configuration field: {field}")

        if isinstance(field_type, set):
            # Nested configuration validation
            if not isinstance(config[field], dict):
                raise ValueError(f"Configuration field '{field}' must be a dictionary")

            for subfield in field_type:
                if subfield not in config[field]:
                    raise ValueError(f"Missing required configuration field: {field}.{subfield}")

        elif isinstance(field_type, tuple):
            # Type validation for multiple allowed types
            if not isinstance(config[field], field_type):
                raise ValueError(f"Configuration field '{field}' must be of type {field_type}")

        elif field_type == str:
            if not isinstance(config[field], str) or not config[field].strip():
                raise ValueError(f"Configuration field '{field}' must be a non-empty string")

    # Validate specific value ranges
    if config['risk']['kelly_fraction'] <= 0 or config['risk']['kelly_fraction'] > 1:
        raise ValueError("kelly_fraction must be between 0 and 1")

    if config['initial_capital'] <= 0:
        raise ValueError("initial_capital must be positive")


def ensure_schema(db_path: str):
    import sqlite3
    schema_sql = SCHEMA_PATH.read_text(encoding='utf-8')
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()


def run_mvp(duration_minutes: int | None = None, start_price: float | None = None, step: float | None = None, start_time_utc: str | None = None, use_replay: bool = True):
    cfg = load_config()
    logger = get_logger()
    tprov = SystemTimeProvider()

    db_path = cfg['database']['path']
    ensure_schema(db_path)
    db = DatabaseManager(db_path).connect()

    bars_repo = BarsRepository(db)
    exec_repo = ExecutionsRepository(db)
    sig_repo = SignalsRepository(db)
    ord_repo = OrdersRepository(db)
    fill_repo = FillsRepository(db)
    pos_repo = PositionsRepository(db)
    port_repo = PortfolioRepository(db)

    symbol = cfg['symbol']
    timeframe = cfg['timeframe']

    # Data pipeline
    aggregator = BarAggregator(timeframe=timeframe)
    if use_replay:
        # Defaults to a single 4h bar + extra minutes to finalize
        dmins = duration_minutes if duration_minutes is not None else (4*60 + 5)
        sprice = start_price if start_price is not None else 50000.0
        sstep = step if step is not None else 5.0
        stime = start_time_utc if start_time_utc is not None else "2024-01-01T00:00:00+00:00"
        client = ReplayMarketDataProvider(symbol=symbol, duration_minutes=dmins, start_price=sprice, step=sstep, start_time_utc=stime)
    else:
        import os
        api_key = os.getenv("TWELVE_DATA_API_KEY", "")
        if not api_key:
            logger.warning("TWELVE_DATA_API_KEY missing; WS may fall back to REST polling")
        client = RealTimeClient(api_key=api_key)
        client.subscribe([symbol])

    # Trading stack with model inference
    features_history = []  # simplistic cache for backward compatibility

    # Initialize signal processor with model inference
    use_model_inference = cfg.get('use_model_inference', True)
    model_configs = cfg.get('model_configs', None)  # Can be specified in config
    risk_config = {
        'max_daily_loss': cfg.get('risk', {}).get('max_daily_loss', 0.05),
        'use_kelly_criterion': cfg.get('risk', {}).get('use_kelly', True),
        'max_leverage': cfg.get('risk', {}).get('max_leverage', 2.0)
    }

    signal_proc = SignalProcessor(
        kelly_fraction=cfg['risk']['kelly_fraction'],
        use_model_inference=use_model_inference,
        model_configs=model_configs,
        risk_config=risk_config
    )

    executor = PaperExecution(slippage_bps=cfg['execution']['slippage_bps'], fee_bps=cfg['execution']['fee_bps'])
    portfolio = PaperPortfolio(initial_cash=cfg['initial_capital'])
    accounting = PaperAccounting()

    logger.info("trading_stack_initialized", extra={"extra": {
        "use_model_inference": use_model_inference,
        "kelly_fraction": cfg['risk']['kelly_fraction'],
        "initial_capital": cfg['initial_capital']
    }})

    # Stream processing with model inference
    events = client.stream()

    for bar in aggregator.process(events):
        # Persist bar (idempotent INSERT OR IGNORE)
        bar_id = bars_repo.insert(bar)
        bar_key = (bar['symbol'], bar['timeframe'], bar['end_time_utc'])

        # Idempotency guard for execution per bar
        if exec_repo.already_executed(*bar_key):
            logger.info("skip_duplicate_execution", extra={"extra": {"bar_key": bar_key}})
            continue

        # Update signal processor with new bar data
        signal_proc.process_bar(bar)

        # Compute features for backward compatibility and fallback
        features_history.append(bar['close'])
        feats = compute_features(features_history[-20:])  # last 20 closes

        # Generate signal using model inference or rule-based fallback
        sig = signal_proc.generate_signal(
            symbol=bar['symbol'],
            bar_end_time_utc=bar['end_time_utc'],
            features=feats,
            account_balance=portfolio.state.cash
        )

        if not sig:
            exec_repo.mark_executed(*bar_key, signal_id=None)
            logger.info("no_signal", extra={"extra": {"bar_key": bar_key}})
            continue

        # Position sizing using signal processor's risk management
        if sig.position_size_fraction:
            # Use risk-adjusted position size from signal processor
            qty = max(0.0, (portfolio.state.cash * sig.position_size_fraction) / bar['close'])
        else:
            # Fallback to simple confidence-based sizing
            qty = max(0.0, (portfolio.state.cash * sig.confidence * 0.1) / bar['close'])

        if qty <= 0:
            exec_repo.mark_executed(*bar_key, signal_id=None)
            logger.info("no_size", extra={"extra": {"bar_key": bar_key, "position_fraction": sig.position_size_fraction}})
            continue

        # Persist signal with model output metadata
        model_output_json = json.dumps(sig.model_output) if sig.model_output else json.dumps(feats)
        sig_id = sig_repo.insert(bar_id, sig.signal_type, sig.confidence, model_output_json, datetime.now(timezone.utc).isoformat())

        # Execute and persist order/fill
        side = 'BUY' if sig.signal_type == 'LONG' else 'SELL'
        fill = executor.market_order(symbol=symbol, side=side, qty=qty, ref_price=bar['close'])
        order_id = ord_repo.insert(sig_id, symbol, side, qty, fill.fill_price, fill.order.status, datetime.now(timezone.utc).isoformat())
        fill_repo.insert(order_id, qty, fill.fill_price, fill.fee, datetime.now(timezone.utc).isoformat())

        # Update portfolio state
        if side == 'BUY':
            portfolio.withdraw(qty * fill.fill_price)
            portfolio.open_or_add(symbol, qty, fill.fill_price)
        else:
            portfolio.deposit(qty * fill.fill_price)
            portfolio.reduce_or_close(symbol, qty)

        # Accounting and snapshot
        prices = {symbol: bar['close']}
        unreal = accounting.mark_to_market(portfolio.state.positions, prices)
        total_value = portfolio.state.cash + unreal
        port_repo.insert_snapshot(bar_id, total_value, portfolio.state.cash, unreal, exposure=abs(qty * bar['close']), created_at_utc=datetime.now(timezone.utc).isoformat())

        # Mark executed idempotently
        exec_repo.mark_executed(*bar_key, signal_id=sig_id)

        # Enhanced logging with model metadata
        log_extra = {
            "bar_key": bar_key,
            "qty": qty,
            "price": bar['close'],
            "signal_type": sig.signal_type,
            "confidence": sig.confidence,
            "position_fraction": sig.position_size_fraction
        }
        if sig.model_output:
            log_extra["model_method"] = sig.model_output.get("method", "unknown")
            if "uncertainty" in sig.model_output:
                log_extra["uncertainty"] = sig.model_output["uncertainty"]

        logger.info("executed", extra={"extra": log_extra})


def main():
    parser = argparse.ArgumentParser(description="Paper Trading MVP runner")
    parser.add_argument("--duration-minutes", type=int, default=None, help="Replay duration in minutes (default 245 for one 4h bar + buffer)")
    parser.add_argument("--start-price", type=float, default=None, help="Replay start price")
    parser.add_argument("--step", type=float, default=None, help="Replay price step per minute")
    parser.add_argument("--start-time-utc", type=str, default=None, help="Replay start time ISO (UTC)")
    parser.add_argument("--live", action="store_true", help="Use live WebSocket client instead of replay")
    args = parser.parse_args()

    run_mvp(
        duration_minutes=args.duration_minutes,
        start_price=args.start_price,
        step=args.step,
        start_time_utc=args.start_time_utc,
        use_replay=not args.live,
    )

if __name__ == "__main__":
    main()
