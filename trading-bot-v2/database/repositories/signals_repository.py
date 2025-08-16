from __future__ import annotations
from typing import Optional, Dict, Any
import sqlite3

class SignalsRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def insert(self, bar_id: int, signal_type: str, confidence: float, model_output_json: str, created_at_utc: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO signals(bar_id, signal_type, confidence, model_output_json, created_at_utc) VALUES(?,?,?,?,?)",
            (bar_id, signal_type, confidence, model_output_json, created_at_utc),
        )
        self.conn.commit()
        return cur.lastrowid

