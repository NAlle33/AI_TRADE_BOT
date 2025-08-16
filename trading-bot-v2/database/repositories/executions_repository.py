"""
Executions idempotency repository: enforce one execution per (symbol, timeframe, bar_end_time_utc).
"""
from __future__ import annotations
from typing import Optional
import sqlite3

class ExecutionsRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def already_executed(self, symbol: str, timeframe: str, bar_end_time_utc: str) -> bool:
            cur = self.conn.execute(
                "SELECT 1 FROM executions WHERE symbol=? AND timeframe=? AND bar_end_time_utc=?",
                (symbol, timeframe, bar_end_time_utc),
            )
            return cur.fetchone() is not None

    def mark_executed(self, symbol: str, timeframe: str, bar_end_time_utc: str, signal_id: Optional[int]) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO executions(symbol, timeframe, bar_end_time_utc, signal_id) VALUES(?,?,?,?)",
            (symbol, timeframe, bar_end_time_utc, signal_id),
        )
        self.conn.commit()

