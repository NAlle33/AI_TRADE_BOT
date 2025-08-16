"""
Minimal real-time feature computation placeholder.
"""
from __future__ import annotations

def compute_features(recent_prices: list[float]) -> dict:
    if not recent_prices:
        return {"momentum": 0.0}
    # simple momentum: last - mean
    mean_px = sum(recent_prices) / len(recent_prices)
    return {"momentum": recent_prices[-1] - mean_px}

