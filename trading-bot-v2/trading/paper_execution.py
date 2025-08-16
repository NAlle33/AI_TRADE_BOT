"""
Paper execution simulator: create orders and fills with simple slippage model.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional

@dataclass
class Order:
    symbol: str
    side: str  # BUY/SELL
    qty: float
    price: float
    status: str = "FILLED"

@dataclass
class Fill:
    order: Order
    fill_price: float
    fee: float = 0.0

class PaperExecution:
    def __init__(self, slippage_bps: float = 1.0, fee_bps: float = 2.0):
        self.slippage_bps = slippage_bps
        self.fee_bps = fee_bps

    def market_order(self, symbol: str, side: str, qty: float, ref_price: float) -> Fill:
        slip = ref_price * (self.slippage_bps / 10000.0)
        px = ref_price + slip if side.upper() == "BUY" else ref_price - slip
        ord = Order(symbol=symbol, side=side.upper(), qty=qty, price=px)
        fee = abs(px * qty) * (self.fee_bps / 10000.0)
        return Fill(order=ord, fill_price=px, fee=fee)

