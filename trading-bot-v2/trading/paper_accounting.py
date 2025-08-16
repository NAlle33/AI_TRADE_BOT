"""
Authoritative P&L and valuation for paper portfolio.
"""
from __future__ import annotations
from typing import Dict

class PaperAccounting:
    def mark_to_market(self, positions: Dict[str, any], prices: Dict[str, float]) -> float:
        """Return total unrealized P&L given current prices."""
        unrealized = 0.0
        for sym, pos in positions.items():
            if pos.qty != 0:
                px = prices.get(sym)
                if px is not None:
                    unrealized += (px - pos.avg_price) * pos.qty
        return unrealized

