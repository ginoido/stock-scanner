import numpy as np
import pandas as pd

from scanner import journal as J


def _j():
    return pd.DataFrame({
        "date": pd.to_datetime(["2027-01-04", "2027-01-04", "2027-01-05", "2027-01-05"]),
        "price_date": pd.to_datetime(["2027-01-04", "2027-01-04", "2027-01-05", "2027-01-05"]),
        "ticker": ["A", "B", "A", "B"], "name": ["a", "b", "a", "b"],
        "decision": ["cheap", "fair", "cheap", "cheap"],
        "price": [10.0, 20.0, 11.0, 20.0], "value_ps": [12.0, 22.0, 13.2, 30.0],
        "p12": [.2, np.nan, .2, .1], "p24": [.3, np.nan, .3, .2]})


def _p():
    d = pd.to_datetime(["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07"])
    rows = [(x, "A", v) for x, v in zip(d, [10, 11, 12.5, 12])] + \
           [(x, "B", v) for x, v in zip(d, [20, 20, 19, 18])] + \
           [(x, "SPY", v) for x, v in zip(d, [100, 101, 102, 103])]
    return pd.DataFrame(rows, columns=["date", "ticker", "adj_close"])


def test_follow_returns_reach_and_spy():
    f = J.follow(_j(), _p())
    a1 = f.iloc[0]
    assert a1["ret"] == pjust(0.2) and a1["spy_ret"] == pjust(0.03)
    # needed +20% (12 / 10): reached on 01-06 (12.5), 2 days after the entry
    assert a1["reached"] and a1["days_to_reach"] == 2
    # A on 01-05: entry 11, needed 13.2 / 11 = +20% -> 13.2 never reached
    assert not f.iloc[2]["reached"]
    assert not f.iloc[3]["reached"] and f.iloc[3]["ret"] == pjust(-0.1)


def test_episodes_and_changes():
    f = J.follow(_j(), _p())
    ep = J.cheap_episodes(f).set_index("ticker")
    assert ep.loc["A", "date"] == pd.Timestamp("2027-01-04") and ep.loc["A", "days_cheap"] == 2
    ch = J.changes(f)
    assert ch["ticker"].tolist() == ["B"] and ch["after"].iloc[0] == "cheap"


def pjust(x):
    import pytest
    return pytest.approx(x)


def test_signal_text():
    from scanner.journal import _signal_text
    t = _signal_text({"insider_buy_90d": 2e6, "insider_buyers_90d": 3, "surprise_pct": -4.0,
                      "rev_up_30d": 2, "rev_down_30d": 5})
    assert "2.00 מיליון" in t and "מתחת" in t and "5 הורידו" in t
    assert _signal_text(None) == "-"
