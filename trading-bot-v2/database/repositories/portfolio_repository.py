from __future__ import annotations
import sqlite3

class PortfolioRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def insert_snapshot(self, bar_id: int, total_value: float, cash: float, unrealized_pnl: float, exposure: float, created_at_utc: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO portfolio_snapshots(bar_id, total_value, cash, unrealized_pnl, exposure, created_at_utc) VALUES(?,?,?,?,?,?)",
            (bar_id, total_value, cash, unrealized_pnl, exposure, created_at_utc),
        )
        self.conn.commit()
        return cur.lastrowid

