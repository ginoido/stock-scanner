import numpy as np
import pandas as pd

from scanner import backtest as B


def test_split_events_finds_split_not_dividend():
    d = pd.date_range("2020-08-25", periods=6, freq="B")
    close = [500.0, 499.0, 499.2, 129.0, 128.0, 127.0]    # 4:1 split on day 4
    adj = [124.0, 123.75, 123.8, 129.0, 128.0, 126.0]      # small dividend on day 6
    p = pd.DataFrame({"code": "AAPL", "date": d, "close": close, "adj_close": adj})
    ev = B.split_events(p)
    assert len(ev) == 1
    assert ev["date"].iloc[0] == d[3]
    assert abs(ev["factor"].iloc[0] - 4.0) < 0.05


def test_split_events_per_code():
    p = pd.DataFrame({"code": ["A", "A", "B", "B"],
                      "date": pd.to_datetime(["2020-01-01", "2020-01-02"] * 2),
                      "close": [10.0, 10.0, 1.0, 1.0], "adj_close": [10.0, 10.0, 5.0, 5.0]})
    assert B.split_events(p).empty     # different codes are not compared


def test_real_split_drops_spin_offs():
    assert B.real_split("8.000000/1.000000") == 8.0
    assert B.real_split("1.000000/10.000000") == 0.1
    assert B.real_split("3.000000/2.000000") == 1.5
    assert B.real_split("1333.000000/200.000000") is None     # Corteva spin-off
    assert B.real_split("bad") is None


def test_reach_targets(monkeypatch):
    import pandas as pd
    from scanner import backtest, store
    d = pd.date_range("2020-01-01", periods=120, freq="W-WED")
    px = [10.0] * 30 + [12.0] * 3 + [11.0] * 87          # rises to 12 for 3 weeks, then 11
    w = pd.DataFrame({"cik": 1, "code": "X", "date": d, "close": px, "split_index": 1.0})
    monkeypatch.setattr(store, "load_table", lambda name, columns=None: w)
    # the target is the weighted value: gap 15% and 30%
    v = pd.DataFrame({"cik": [1, 1], "as_of": [d[5], d[5]], "upside": [0.9, 0.9],
                      "fair_value_weighted": [1.15, 1.30], "market_cap": [1.0, 1.0]})
    r = backtest.reach_targets(v, save=False)
    assert r.loc[0, "reach_value_12m"] == 1.0              # 12 >= 10 x 1.15
    assert r.loc[1, "reach_value_12m"] == 0.0              # 12 < 13
    assert r.loc[1, "half_gap_12m"] == 1.0                 # 12 >= 11.5
    assert abs(r.loc[1, "max_ratio_12m"] - 1.2) < 1e-9
