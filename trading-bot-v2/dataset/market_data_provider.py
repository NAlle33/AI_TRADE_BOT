"""
MarketDataProvider interface used by real_time_client and test replayers.
All timestamps must be timezone-aware UTC.
"""
from __future__ import annotations
from typing import Protocol, Iterable, Dict, Any
from datetime import datetime

class MarketDataProvider(Protocol):
    def subscribe(self, symbols: Iterable[str]) -> None: ...
    def stream(self) -> Iterable[Dict[str, Any]]:
        """
        Yields dict events, e.g. for ticks or minute bars:
        {
          "symbol": "BTCUSD",
          "price": 68000.0,
          "volume": 1.23,
          "ts": datetime(..., tzinfo=timezone.utc)
        }
        """
        ...

