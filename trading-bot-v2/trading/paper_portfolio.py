"""
Paper portfolio (state only): cash, positions, exposure. No P&L math here.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict
from datetime import datetime

@dataclass
class Position:
    symbol: str
    qty: float
    avg_price: float
    status: str = "OPEN"  # OPEN/CLOSED

@dataclass
class PortfolioState:
    cash: float
    positions: Dict[str, Position] = field(default_factory=dict)

class PaperPortfolio:
    def __init__(self, initial_cash: float):
        self.state = PortfolioState(cash=initial_cash)

    def open_or_add(self, symbol: str, qty: float, price: float) -> None:
        p = self.state.positions.get(symbol)
        if p:
            new_qty = p.qty + qty
            if new_qty == 0:
                p.qty = 0
                p.status = "CLOSED"
            else:
                p.avg_price = (p.avg_price * p.qty + price * qty) / new_qty
                p.qty = new_qty
        else:
            self.state.positions[symbol] = Position(symbol=symbol, qty=qty, avg_price=price)

    def reduce_or_close(self, symbol: str, qty: float) -> None:
        p = self.state.positions.get(symbol)
        if not p:
            return
        p.qty -= qty
        if p.qty <= 0:
            p.qty = 0
            p.status = "CLOSED"

    def withdraw(self, amount: float) -> None:
        self.state.cash -= amount

    def deposit(self, amount: float) -> None:
        self.state.cash += amount

