import pandas as pd

from scanner import eodhd_check as C


def _theirs(vals, cur="USD"):
    d = pd.to_datetime(["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])
    out = pd.DataFrame({"cik": 1, "code": "X", "date": d, "currency": cur})
    for item in C.FLOWS:
        out[item] = vals
    out["ttm_capex"] = [-v for v in vals]          # EODHD capex sign varies
    out["equity"], out["cash"] = 500.0, 50.0
    return out


def test_ttm_needs_four_consecutive_quarters():
    t = C.eodhd_ttm(_theirs([10.0, 20.0, 30.0, 40.0]))
    assert t["ttm_revenue"].iloc[-1] == 100.0 and t["ttm_revenue"].iloc[:3].isna().all()
    assert t["ttm_capex"].iloc[-1] == 100.0


def test_compare_same_period_and_currency():
    ours = pd.DataFrame({"cik": [1], "period_end": ["2026-09-30"], "currency": ["USD"],
                         "ttm_revenue": [100.0], "ttm_operating_income": [100.0], "ttm_net_income": [300.0],
                         "ttm_operating_cash_flow": [102.0], "ttm_capex": [100.0], "equity": [500.0], "cash": [50.0]})
    stats, off = C.compare(ours, _theirs([10.0, 20.0, 30.0, 40.0]))
    s = stats.set_index("item")
    assert s.loc["ttm_revenue", "within_5pct"] == 1.0 and s.loc["ttm_operating_cash_flow", "within_5pct"] == 1.0
    assert list(off["item"]) == ["ttm_net_income"]               # 300 vs 100
    # another currency at EODHD: not compared at all
    stats, off = C.compare(ours, _theirs([10.0, 20.0, 30.0, 40.0], cur="ARS"))
    assert stats["compared"].sum() == 0 and off.empty
