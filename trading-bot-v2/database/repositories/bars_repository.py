"""
Bars repository: CRUD for finalized bars and uniqueness checks.
"""
from __future__ import annotations
from typing import Optional, Dict, Any
import sqlite3

class BarsRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def get_id_by_key(self, symbol: str, timeframe: str, end_time_utc: str) -> Optional[int]:
        cur = self.conn.execute(
            "SELECT id FROM bars WHERE symbol=? AND timeframe=? AND end_time_utc=?",
            (symbol, timeframe, end_time_utc),
        )
        row = cur.fetchone()
        return row[0] if row else None

    def insert(self, bar: Dict[str, Any]) -> int:
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO bars(symbol, timeframe, open, high, low, close, volume, end_time_utc)
            VALUES(?,?,?,?,?,?,?,?)
            """,
            (
                bar["symbol"], bar["timeframe"], bar["open"], bar["high"], bar["low"],
                bar["close"], bar.get("volume", 0.0), bar["end_time_utc"],
            ),
        )
        self.conn.commit()
        # Fetch id (unique index ensures consistency)
        bid = self.get_id_by_key(bar["symbol"], bar["timeframe"], bar["end_time_utc"])
        assert bid is not None
        return bid

