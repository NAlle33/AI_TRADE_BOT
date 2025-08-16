from __future__ import annotations
from database.repositories.executions_repository import ExecutionsRepository


def test_idempotency_insert(tmp_path):
    import sqlite3
    db = tmp_path / "t.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE executions (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, timeframe TEXT, bar_end_time_utc TEXT, signal_id INTEGER, UNIQUE(symbol, timeframe, bar_end_time_utc))")
    repo = ExecutionsRepository(conn)
    assert not repo.already_executed("BTCUSD", "4h", "2024-01-01T04:00:00Z")
    repo.mark_executed("BTCUSD", "4h", "2024-01-01T04:00:00Z", None)
    assert repo.already_executed("BTCUSD", "4h", "2024-01-01T04:00:00Z")

