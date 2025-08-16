"""
Initialize SQLite DB from schema.sql for paper trading.
"""
from __future__ import annotations
import sqlite3
from pathlib import Path

SCHEMA = Path('trading-bot-v2/database/schema.sql')
DB_PATH = Path('trading-bot-v2/database/paper_trading.db')


def main():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    sql = SCHEMA.read_text(encoding='utf-8')
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.executescript(sql)
        conn.commit()
        print(f"Initialized DB at {DB_PATH}")
    finally:
        conn.close()

if __name__ == '__main__':
    main()

