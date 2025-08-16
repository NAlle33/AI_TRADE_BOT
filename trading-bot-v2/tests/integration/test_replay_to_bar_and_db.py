from __future__ import annotations
import sqlite3
from pathlib import Path

from dataset.replayer import ReplayMarketDataProvider
from dataset.bar_aggregator import BarAggregator
from database.database_manager import DatabaseManager
from database.repositories.bars_repository import BarsRepository


def test_replay_generates_finalized_bar(tmp_path):
    # Setup in-memory-like SQLite at tmp path
    db_path = tmp_path / "paper.db"
    conn = sqlite3.connect(str(db_path))
    # Minimal bars table
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS bars (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          symbol TEXT NOT NULL,
          timeframe TEXT NOT NULL,
          open REAL NOT NULL,
          high REAL NOT NULL,
          low REAL NOT NULL,
          close REAL NOT NULL,
          volume REAL,
          end_time_utc TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_bars_unique ON bars(symbol, timeframe, end_time_utc);
        """
    )
    conn.commit()

    bars_repo = BarsRepository(conn)

    # Create replay that runs slightly over 4h to finalize a bar
    provider = ReplayMarketDataProvider(
        symbol="BTCUSD",
        duration_minutes=4 * 60 + 2,
        start_price=50000.0,
        step=10.0,
        start_time_utc="2024-01-01T00:00:00+00:00",
    )

    aggregator = BarAggregator(timeframe="4h")

    events = provider.stream()
    produced = 0
    last_bar = None
    for bar in aggregator.process(events):
        bars_repo.insert(bar)
        produced += 1
        last_bar = bar

    assert produced >= 1, "Expected at least one finalized 4h bar"
    assert last_bar is not None
    assert last_bar["symbol"] == "BTCUSD"
    assert last_bar["timeframe"] == "4h"
    assert last_bar["end_time_utc"].isoformat() == "2024-01-01T04:00:00+00:00"

    # Ensure idempotent insert doesn't duplicate
    first_id = bars_repo.get_id_by_key("BTCUSD", "4h", "2024-01-01T04:00:00+00:00")
    again_id = bars_repo.insert(last_bar)
    assert first_id == again_id, "Insert should be idempotent via UNIQUE index"

