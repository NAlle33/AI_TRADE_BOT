"""
Scheduler stub (bar-close driven). In MVP, can be a simple loop receiving finalized bars.
"""
from __future__ import annotations
from typing import Callable

class TradingScheduler:
    def __init__(self, on_bar_close: Callable):
        self.on_bar_close = on_bar_close

    async def run(self):
        # In MVP, bar-close events should invoke on_bar_close externally.
        # This is a placeholder for APScheduler/async loop later.
        return

