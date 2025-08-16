from __future__ import annotations
import sqlite3

class FillsRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def insert(self, order_id: int, qty: float, price: float, fee: float, created_at_utc: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO fills(order_id, qty, price, fee, created_at_utc) VALUES(?,?,?, ?,?)",
            (order_id, qty, price, fee, created_at_utc),
        )
        self.conn.commit()
        return cur.lastrowid

