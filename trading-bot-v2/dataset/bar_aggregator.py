"""
Aggregates incoming tick/minute data into finalized 4-hour bars.
Emits only on bar close; idempotent per (symbol, timeframe, bar_end_time_utc).
"""
from __future__ import annotations
from typing import Dict, Any, Iterable, Tuple
from datetime import datetime, timezone, timedelta

FOUR_HOURS = timedelta(hours=4)

class BarAggregator:
    def __init__(self, timeframe: str = "4h"):
        assert timeframe == "4h", "Only 4h supported in MVP"
        self.timeframe = timeframe
        self._partials: Dict[str, Dict[str, Any]] = {}

    def _bucket_end(self, ts: datetime) -> datetime:
        # Compute 4h bar end aligned to UTC day
        if ts is None:
            raise ValueError("Timestamp cannot be None")
        if not isinstance(ts, datetime):
            raise ValueError(f"Expected datetime, got {type(ts)}: {ts}")

        ts = ts.astimezone(timezone.utc)
        if ts.hour is None:
            raise ValueError(f"Timestamp hour is None: {ts}")

        hour_bucket = (ts.hour // 4 + 1) * 4
        end_hour = 0 if hour_bucket == 24 else hour_bucket
        end_date = ts.date() if hour_bucket < 24 else (ts.date() + timedelta(days=1))
        return datetime(end_date.year, end_date.month, end_date.day, end_hour, 0, 0, tzinfo=timezone.utc)

    def process(self, events: Iterable[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
        for ev in events:
            # Validate event structure
            if not isinstance(ev, dict):
                continue

            symbol = ev.get("symbol")
            if symbol is None:
                continue

            # Handle None price values
            price_val = ev.get("price")
            if price_val is None:
                continue  # Skip events with no price data
            price = float(price_val)

            # Handle None volume values
            volume_val = ev.get("volume", 0.0)
            volume = float(volume_val) if volume_val is not None else 0.0

            # Validate timestamp
            ts_raw = ev.get("ts")
            if ts_raw is None or not isinstance(ts_raw, datetime):
                continue

            ts: datetime = ts_raw.astimezone(timezone.utc)
            end_ts = self._bucket_end(ts)
            key = f"{symbol}:{self.timeframe}"
            p = self._partials.get(key)
            if p is None:
                self._partials[key] = {
                    "symbol": symbol,
                    "timeframe": self.timeframe,
                    "open": price,
                    "high": price,
                    "low": price,
                    "close": price,
                    "volume": volume,
                    "end_time_utc": end_ts,
                }
            else:
                if p["end_time_utc"] != end_ts:
                    # finalize previous bar
                    yield dict(p)
                    # start new partial
                    self._partials[key] = {
                        "symbol": symbol,
                        "timeframe": self.timeframe,
                        "open": price,
                        "high": price,
                        "low": price,
                        "close": price,
                        "volume": volume,
                        "end_time_utc": end_ts,
                    }
                else:
                    # update current partial
                    p["high"] = max(p["high"], price)
                    p["low"] = min(p["low"], price)
                    p["close"] = price
                    current_volume = p.get("volume", 0.0)
                    if current_volume is None:
                        current_volume = 0.0
                    p["volume"] = current_volume + volume

    def flush(self) -> Dict[str, Any]:
        # Returns current partials (not finalized). Use for persistence on shutdown.
        return {k: dict(v) for k, v in self._partials.items()}

