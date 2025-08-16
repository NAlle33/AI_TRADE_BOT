from __future__ import annotations
import sqlite3

class PositionsRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def upsert(self, symbol: str, qty: float, avg_price: float, realized_pnl: float, status: str, updated_at_utc: str) -> None:
        # Simple UPSERT using delete/insert for SQLite MVP (or use INSERT ... ON CONFLICT in production)
        self.conn.execute("DELETE FROM positions WHERE symbol=?", (symbol,))
        self.conn.execute(
            "INSERT INTO positions(symbol, qty, avg_price, realized_pnl, status, updated_at_utc) VALUES(?,?,?,?,?,?)",
            (symbol, qty, avg_price, realized_pnl, status, updated_at_utc),
        )
        self.conn.commit()

