from __future__ import annotations
from trading.paper_portfolio import PaperPortfolio


def test_portfolio_open_add_reduce_close():
    pf = PaperPortfolio(initial_cash=10000)
    pf.deposit(1000)
    assert pf.state.cash == 11000
    pf.withdraw(500)
    assert pf.state.cash == 10500

    pf.open_or_add("BTCUSD", 1.0, 100.0)
    assert pf.state.positions["BTCUSD"].qty == 1.0

    pf.open_or_add("BTCUSD", 1.0, 200.0)  # avg should become 150
    assert abs(pf.state.positions["BTCUSD"].avg_price - 150.0) < 1e-9

    pf.reduce_or_close("BTCUSD", 2.0)
    assert pf.state.positions["BTCUSD"].status == "CLOSED" and pf.state.positions["BTCUSD"].qty == 0.0

