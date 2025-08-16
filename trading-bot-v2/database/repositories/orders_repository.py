from __future__ import annotations
import sqlite3

class OrdersRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def insert(self, signal_id: int, symbol: str, side: str, qty: float, price: float, status: str, created_at_utc: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO orders(signal_id, symbol, side, qty, price, status, created_at_utc) VALUES(?,?,?,?,?,?,?)",
            (signal_id, symbol, side, qty, price, status, created_at_utc),
        )
        self.conn.commit()
        return cur.lastrowid

