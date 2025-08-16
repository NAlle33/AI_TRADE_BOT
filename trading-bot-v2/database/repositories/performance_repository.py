from __future__ import annotations
import sqlite3

class PerformanceRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def insert_metrics(self, bar_id: int, sharpe: float, sortino: float, max_drawdown: float, win_rate: float, created_at_utc: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO performance_metrics(bar_id, sharpe, sortino, max_drawdown, win_rate, created_at_utc) VALUES(?,?,?,?,?,?)",
            (bar_id, sharpe, sortino, max_drawdown, win_rate, created_at_utc),
        )
        self.conn.commit()
        return cur.lastrowid

