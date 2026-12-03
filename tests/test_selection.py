import numpy as np
import pandas as pd

from scanner import selection


def _full(rows):
    return pd.DataFrame(rows)


def test_earnings_inconsistent_counts_drops_but_skips_2020():
    rows = []
    vals = {2016: 100, 2017: 70, 2018: 100, 2019: 70, 2020: 40, 2021: 100, 2022: 70}
    for y, n in vals.items():
        rows.append({"cik": 1, "period_end": pd.Timestamp(f"{y}-12-31"),
                     "available_date": pd.Timestamp(f"{y + 1}-02-15"), "nopat": float(n)})
    full = _full(rows)
    snap = pd.DataFrame({"cik": [1]})
    n = selection._earnings_inconsistent(snap, full, pd.Timestamp("2023-06-30"))
    # drops: 2017, 2019, 2022 (2020 skipped)
    assert n.iloc[0] == 3


def test_forecast_cagr5_matches_growth_path():
    s = pd.DataFrame({"dcf_growth_start": [0.10], "dcf_growth_long": [0.02]})
    g = selection._forecast_cagr5(s).iloc[0]
    path = [0.10, 0.10, 0.09, 0.08, 0.07]
    expect = np.prod([1 + x for x in path]) ** (1 / 5) - 1
    assert abs(g - expect) < 1e-12


def test_mortality_counts_revenue_halving_and_cheap_exits_not_takeovers():
    rows, prices = [], []
    for cik in range(1, 13):
        rows.append({"cik": cik, "period_end": pd.Timestamp("2015-12-31"),
                     "available_date": pd.Timestamp("2016-02-15"), "ttm_revenue": 1e8})
        prices.append({"cik": cik, "date": pd.Timestamp("2016-02-29"), "adj_close": 10.0})
        rev_now = 4e7 if cik == 1 else 1e8          # 1: revenue halved
        rows.append({"cik": cik, "period_end": pd.Timestamp("2020-12-31"),
                     "available_date": pd.Timestamp("2021-02-15"), "ttm_revenue": rev_now})
        if cik == 2:      # stopped trading at 3 (failure)
            prices.append({"cik": cik, "date": pd.Timestamp("2018-06-30"), "adj_close": 3.0})
        elif cik == 3:    # taken over at 15 (not a failure)
            prices.append({"cik": cik, "date": pd.Timestamp("2018-06-30"), "adj_close": 15.0})
        else:
            prices.append({"cik": cik, "date": pd.Timestamp("2021-02-28"), "adj_close": 12.0})
    full = _full(rows)
    sub = pd.Series("x", index=range(1, 13))
    m = selection.mortality_at(full, sub, pd.DataFrame(prices), pd.Timestamp("2021-03-01"))
    assert m.loc[0, "cohort_n"] == 12
    assert abs(m.loc[0, "mortality"] - 2 / 12) < 1e-9
