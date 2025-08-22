"""
Synthetic replay market data provider for MVP runs.
Generates per-minute events for a fixed duration with simple price evolution.
"""
from __future__ import annotations
from typing import Iterable, Dict, Any, List
from datetime import datetime, timedelta, timezone

class ReplayMarketDataProvider:
    def __init__(self, symbol: str, duration_minutes: int = 600, start_price: float = 50000.0, step: float = 10.0, start_time_utc: str = "2024-01-01T00:00:00+00:00"):
        self.symbol = symbol
        # Handle None duration_minutes
        self.duration_minutes = duration_minutes if duration_minutes is not None else 600
        self.start_price = start_price
        self.step = step

        # Handle None, empty string, or non-string start_time_utc
        if start_time_utc is None or not isinstance(start_time_utc, str) or not start_time_utc.strip():
            start_time_utc = "2024-01-01T00:00:00+00:00"

        # Parse start_time_utc ISO string
        self.start_dt = datetime.fromisoformat(start_time_utc)
        if self.start_dt.tzinfo is None:
            self.start_dt = self.start_dt.replace(tzinfo=timezone.utc)
        else:
            self.start_dt = self.start_dt.astimezone(timezone.utc)

    def subscribe(self, symbols: Iterable[str]) -> None:
        # No-op; symbol provided at init
        return

    def stream(self) -> Iterable[Dict[str, Any]]:
        if self.duration_minutes is None:
            return

        ts = self.start_dt
        price = self.start_price
        for i in range(self.duration_minutes):
            yield {
                "symbol": self.symbol,
                "price": price,
                "volume": 1.0,
                "ts": ts,
            }
            ts += timedelta(minutes=1)
            price += self.step

