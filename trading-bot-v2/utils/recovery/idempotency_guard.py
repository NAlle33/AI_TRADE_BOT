"""
Enhanced Idempotency Guard for Paper Trading System.

This module provides comprehensive idempotency protection that goes beyond
the basic executions table to ensure complete transaction integrity across
restarts and failure scenarios.
"""
from __future__ import annotations

import sqlite3
import hashlib
import json
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone
from dataclasses import dataclass
from enum import Enum

from utils.logging.trade_logger import get_logger


class TransactionState(Enum):
    """States of a trading transaction"""
    PENDING = "pending"
    SIGNAL_GENERATED = "signal_generated"
    ORDER_PLACED = "order_placed"
    ORDER_FILLED = "order_filled"
    PORTFOLIO_UPDATED = "portfolio_updated"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class TransactionRecord:
    """Complete record of a trading transaction"""
    bar_key: Tuple[str, str, str]  # (symbol, timeframe, end_time_utc)
    transaction_id: str
    state: TransactionState
    signal_id: Optional[int] = None
    order_id: Optional[int] = None
    fill_id: Optional[int] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class IdempotencyGuard:
    """
    Enhanced idempotency protection for trading transactions.
    
    Provides:
    1. Transaction-level idempotency beyond simple bar processing
    2. State tracking for partial transactions
    3. Recovery assistance for incomplete transactions
    4. Duplicate detection with content hashing
    5. Atomic transaction boundaries
    """
    
    def __init__(self, db_connection: sqlite3.Connection):
        """
        Initialize idempotency guard.
        
        Args:
            db_connection: Database connection
        """
        self.conn = db_connection
        self.logger = get_logger()
        self._ensure_transaction_table()

    def _ensure_transaction_table(self) -> None:
        """Ensure the transaction tracking table exists"""
        try:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS transaction_states (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id TEXT UNIQUE NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    bar_end_time_utc TEXT NOT NULL,
                    state TEXT NOT NULL,
                    signal_id INTEGER,
                    order_id INTEGER,
                    fill_id INTEGER,
                    content_hash TEXT,
                    error_message TEXT,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    UNIQUE(symbol, timeframe, bar_end_time_utc)
                )
            """)
            
            # Create index for efficient lookups
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_transaction_states_bar_key 
                ON transaction_states(symbol, timeframe, bar_end_time_utc)
            """)
            
            self.conn.commit()
            
        except Exception as e:
            self.logger.error("failed_to_create_transaction_table", extra={"extra": {
                "error": str(e)
            }})

    def generate_transaction_id(self, bar: Dict[str, Any], signal_data: Optional[Dict[str, Any]] = None) -> str:
        """
        Generate a unique transaction ID based on bar and signal content.
        
        Args:
            bar: Bar data
            signal_data: Optional signal data for content-based ID
            
        Returns:
            Unique transaction ID
        """
        # Create content hash from bar and signal data
        content = {
            'symbol': bar['symbol'],
            'timeframe': bar['timeframe'],
            'end_time_utc': bar['end_time_utc'],
            'close': bar['close']
        }
        
        if signal_data:
            content['signal'] = signal_data
        
        content_str = json.dumps(content, sort_keys=True)
        content_hash = hashlib.sha256(content_str.encode()).hexdigest()[:16]
        
        # Transaction ID format: {symbol}_{timeframe}_{timestamp}_{hash}
        timestamp = bar['end_time_utc'].replace(':', '').replace('-', '').replace('T', '_').replace('Z', '')
        return f"{bar['symbol']}_{bar['timeframe']}_{timestamp}_{content_hash}"

    def start_transaction(self, bar: Dict[str, Any], signal_data: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """
        Start a new transaction or return existing transaction ID if already started.
        
        Args:
            bar: Bar data
            signal_data: Optional signal data
            
        Returns:
            Transaction ID if successful, None if already completed
        """
        bar_key = (bar['symbol'], bar['timeframe'], bar['end_time_utc'])
        
        try:
            # Check if transaction already exists
            cursor = self.conn.execute("""
                SELECT transaction_id, state, content_hash
                FROM transaction_states
                WHERE symbol = ? AND timeframe = ? AND bar_end_time_utc = ?
            """, bar_key)
            
            existing = cursor.fetchone()
            
            if existing:
                transaction_id, state, existing_hash = existing
                
                # If completed, don't allow restart
                if state == TransactionState.COMPLETED.value:
                    self.logger.info("transaction_already_completed", extra={"extra": {
                        "bar_key": bar_key,
                        "transaction_id": transaction_id
                    }})
                    return None
                
                # If failed, allow restart with new transaction ID
                if state == TransactionState.FAILED.value:
                    self.logger.info("restarting_failed_transaction", extra={"extra": {
                        "bar_key": bar_key,
                        "old_transaction_id": transaction_id
                    }})
                    # Delete old failed transaction
                    self.conn.execute("DELETE FROM transaction_states WHERE transaction_id = ?", (transaction_id,))
                else:
                    # Check content hash to detect changes
                    new_transaction_id = self.generate_transaction_id(bar, signal_data)
                    new_hash = hashlib.sha256(json.dumps({
                        'bar': bar,
                        'signal': signal_data
                    }, sort_keys=True).encode()).hexdigest()[:16]
                    
                    if existing_hash == new_hash:
                        # Same content, return existing transaction
                        self.logger.info("resuming_existing_transaction", extra={"extra": {
                            "bar_key": bar_key,
                            "transaction_id": transaction_id,
                            "state": state
                        }})
                        return transaction_id
                    else:
                        # Content changed, this shouldn't happen for the same bar
                        self.logger.warning("content_hash_mismatch_for_same_bar", extra={"extra": {
                            "bar_key": bar_key,
                            "existing_hash": existing_hash,
                            "new_hash": new_hash
                        }})
                        return None
            
            # Create new transaction
            transaction_id = self.generate_transaction_id(bar, signal_data)
            content_hash = hashlib.sha256(json.dumps({
                'bar': bar,
                'signal': signal_data
            }, sort_keys=True).encode()).hexdigest()[:16]
            
            now = datetime.now(timezone.utc).isoformat()
            
            self.conn.execute("""
                INSERT INTO transaction_states 
                (transaction_id, symbol, timeframe, bar_end_time_utc, state, content_hash, created_at_utc, updated_at_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                transaction_id, bar['symbol'], bar['timeframe'], bar['end_time_utc'],
                TransactionState.PENDING.value, content_hash, now, now
            ))
            
            self.conn.commit()
            
            self.logger.info("started_new_transaction", extra={"extra": {
                "bar_key": bar_key,
                "transaction_id": transaction_id
            }})
            
            return transaction_id
            
        except Exception as e:
            self.logger.error("failed_to_start_transaction", extra={"extra": {
                "bar_key": bar_key,
                "error": str(e)
            }})
            return None

    def update_transaction_state(
        self,
        transaction_id: str,
        new_state: TransactionState,
        signal_id: Optional[int] = None,
        order_id: Optional[int] = None,
        fill_id: Optional[int] = None,
        error_message: Optional[str] = None
    ) -> bool:
        """
        Update transaction state.
        
        Args:
            transaction_id: Transaction ID
            new_state: New state
            signal_id: Optional signal ID
            order_id: Optional order ID
            fill_id: Optional fill ID
            error_message: Optional error message
            
        Returns:
            True if successful, False otherwise
        """
        try:
            now = datetime.now(timezone.utc).isoformat()
            
            # Build update query dynamically
            update_fields = ["state = ?", "updated_at_utc = ?"]
            params = [new_state.value, now]
            
            if signal_id is not None:
                update_fields.append("signal_id = ?")
                params.append(signal_id)
            
            if order_id is not None:
                update_fields.append("order_id = ?")
                params.append(order_id)
            
            if fill_id is not None:
                update_fields.append("fill_id = ?")
                params.append(fill_id)
            
            if error_message is not None:
                update_fields.append("error_message = ?")
                params.append(error_message)
            
            params.append(transaction_id)
            
            query = f"UPDATE transaction_states SET {', '.join(update_fields)} WHERE transaction_id = ?"
            
            cursor = self.conn.execute(query, params)
            self.conn.commit()
            
            if cursor.rowcount == 0:
                self.logger.warning("transaction_not_found_for_update", extra={"extra": {
                    "transaction_id": transaction_id,
                    "new_state": new_state.value
                }})
                return False
            
            self.logger.info("updated_transaction_state", extra={"extra": {
                "transaction_id": transaction_id,
                "new_state": new_state.value,
                "signal_id": signal_id,
                "order_id": order_id,
                "fill_id": fill_id
            }})
            
            return True
            
        except Exception as e:
            self.logger.error("failed_to_update_transaction_state", extra={"extra": {
                "transaction_id": transaction_id,
                "new_state": new_state.value,
                "error": str(e)
            }})
            return False

    def get_transaction_record(self, transaction_id: str) -> Optional[TransactionRecord]:
        """
        Get complete transaction record.
        
        Args:
            transaction_id: Transaction ID
            
        Returns:
            TransactionRecord if found, None otherwise
        """
        try:
            cursor = self.conn.execute("""
                SELECT symbol, timeframe, bar_end_time_utc, state, signal_id, order_id, fill_id,
                       error_message, created_at_utc, updated_at_utc
                FROM transaction_states
                WHERE transaction_id = ?
            """, (transaction_id,))
            
            row = cursor.fetchone()
            if not row:
                return None
            
            symbol, timeframe, bar_end_time_utc, state, signal_id, order_id, fill_id, error_message, created_at, updated_at = row
            
            return TransactionRecord(
                bar_key=(symbol, timeframe, bar_end_time_utc),
                transaction_id=transaction_id,
                state=TransactionState(state),
                signal_id=signal_id,
                order_id=order_id,
                fill_id=fill_id,
                error_message=error_message,
                created_at=datetime.fromisoformat(created_at.replace('Z', '+00:00')) if created_at else None,
                updated_at=datetime.fromisoformat(updated_at.replace('Z', '+00:00')) if updated_at else None
            )
            
        except Exception as e:
            self.logger.error("failed_to_get_transaction_record", extra={"extra": {
                "transaction_id": transaction_id,
                "error": str(e)
            }})
            return None

    def get_incomplete_transactions(self, symbol: str, timeframe: str) -> List[TransactionRecord]:
        """
        Get all incomplete transactions for recovery.
        
        Args:
            symbol: Trading symbol
            timeframe: Bar timeframe
            
        Returns:
            List of incomplete transaction records
        """
        try:
            cursor = self.conn.execute("""
                SELECT transaction_id, symbol, timeframe, bar_end_time_utc, state, signal_id, order_id, fill_id,
                       error_message, created_at_utc, updated_at_utc
                FROM transaction_states
                WHERE symbol = ? AND timeframe = ? AND state NOT IN (?, ?)
                ORDER BY created_at_utc
            """, (symbol, timeframe, TransactionState.COMPLETED.value, TransactionState.FAILED.value))
            
            records = []
            for row in cursor.fetchall():
                transaction_id, symbol, timeframe, bar_end_time_utc, state, signal_id, order_id, fill_id, error_message, created_at, updated_at = row
                
                records.append(TransactionRecord(
                    bar_key=(symbol, timeframe, bar_end_time_utc),
                    transaction_id=transaction_id,
                    state=TransactionState(state),
                    signal_id=signal_id,
                    order_id=order_id,
                    fill_id=fill_id,
                    error_message=error_message,
                    created_at=datetime.fromisoformat(created_at.replace('Z', '+00:00')) if created_at else None,
                    updated_at=datetime.fromisoformat(updated_at.replace('Z', '+00:00')) if updated_at else None
                ))
            
            return records
            
        except Exception as e:
            self.logger.error("failed_to_get_incomplete_transactions", extra={"extra": {
                "symbol": symbol,
                "timeframe": timeframe,
                "error": str(e)
            }})
            return []

    def cleanup_old_transactions(self, days_old: int = 30) -> int:
        """
        Clean up old completed/failed transactions.
        
        Args:
            days_old: Age threshold in days
            
        Returns:
            Number of transactions cleaned up
        """
        try:
            cutoff_date = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
            cutoff_date = cutoff_date.replace(day=cutoff_date.day - days_old)
            cutoff_str = cutoff_date.isoformat()
            
            cursor = self.conn.execute("""
                DELETE FROM transaction_states
                WHERE state IN (?, ?) AND created_at_utc < ?
            """, (TransactionState.COMPLETED.value, TransactionState.FAILED.value, cutoff_str))
            
            self.conn.commit()
            
            cleaned_count = cursor.rowcount
            
            self.logger.info("cleaned_up_old_transactions", extra={"extra": {
                "cleaned_count": cleaned_count,
                "cutoff_date": cutoff_str
            }})
            
            return cleaned_count
            
        except Exception as e:
            self.logger.error("failed_to_cleanup_old_transactions", extra={"extra": {
                "error": str(e)
            }})
            return 0
