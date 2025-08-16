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
        ts = ts.astimezone(timezone.utc)
        hour_bucket = (ts.hour // 4 + 1) * 4
        end_hour = 0 if hour_bucket == 24 else hour_bucket
        end_date = ts.date() if hour_bucket < 24 else (ts.date() + timedelta(days=1))
        return datetime(end_date.year, end_date.month, end_date.day, end_hour, 0, 0, tzinfo=timezone.utc)

    def process(self, events: Iterable[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
        for ev in events:
            symbol = ev["symbol"]
            price = float(ev["price"])
            volume = float(ev.get("volume", 0.0))
            ts: datetime = ev["ts"].astimezone(timezone.utc)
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
                    p["volume"] = p.get("volume", 0.0) + volume

    def flush(self) -> Dict[str, Any]:
        # Returns current partials (not finalized). Use for persistence on shutdown.
        return {k: dict(v) for k, v in self._partials.items()}

