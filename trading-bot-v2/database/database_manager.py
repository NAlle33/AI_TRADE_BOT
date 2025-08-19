"""
Database manager helper for SQLite/PostgreSQL with connection pooling.
"""
from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Optional
from contextlib import contextmanager
from .connection_pool import get_connection_pool, DatabaseConnectionPool

class DatabaseManager:
    def __init__(self, db_path: str = "paper_trading.db", use_pool: bool = True, pool_size: int = 10):
        self.db_path = db_path
        self.use_pool = use_pool
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        if use_pool:
            self.pool = get_connection_pool(
                db_path=db_path,
                pool_size=pool_size,
                max_connections=pool_size * 2
            )

    def connect(self) -> sqlite3.Connection:
        """Get a direct connection (legacy method)."""
        if self.use_pool:
            # For backward compatibility, return the underlying connection
            # Note: This bypasses pool management and should be avoided
            pooled_conn = self.pool._get_connection()
            return pooled_conn.connection
        else:
            conn = sqlite3.connect(self.db_path, detect_types=sqlite3.PARSE_DECLTYPES)
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn

    @contextmanager
    def get_connection(self):
        """Get a pooled connection (recommended method)."""
        if self.use_pool:
            with self.pool.get_connection() as conn:
                yield conn.connection
        else:
            conn = self.connect()
            try:
                yield conn
            finally:
                conn.close()

    def get_pool_stats(self) -> dict:
        """Get connection pool statistics."""
        if self.use_pool:
            return self.pool.get_stats()
        return {"message": "Connection pooling not enabled"}

    def shutdown(self):
        """Shutdown database manager and connection pool."""
        if self.use_pool and self.pool:
            self.pool.shutdown()

