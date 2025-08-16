"""
TimeProvider abstraction to enable deterministic testing and UTC-only timestamps.
"""
from __future__ import annotations
from typing import Protocol
from datetime import datetime, timezone
import time

class TimeProvider(Protocol):
    def now(self) -> datetime: ...
    def sleep(self, seconds: float) -> None: ...

class SystemTimeProvider:
    def now(self) -> datetime:
        # Always return aware UTC datetimes
        return datetime.now(timezone.utc)

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

