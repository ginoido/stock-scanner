import numpy as np
import pandas as pd

from scanner import analogs
from scanner.yahoo_statements import as_eodhd


def test_yahoo_rows_to_eodhd_layout():
    df = pd.DataFrame({
        "ticker": "X", "freq": "quarterly",
        "statement": ["Income_Statement", "Income_Statement", "Balance_Sheet"],
        "row": ["OperatingRevenue", "NetIncome", "TotalAssets"],
        "end": pd.Timestamp("2026-09-30"), "value": [100.0, 10.0, 500.0]})
    f = as_eodhd(df, "EUR")
    q = f["Income_Statement"]["quarterly"]["2026-09-30"]
    assert q["totalRevenue"] == 100.0 and q["netIncome"] == 10.0   # fallback row used
    assert f["Balance_Sheet"]["quarterly"]["2026-09-30"]["totalAssets"] == 500.0
    assert f["Income_Statement"]["currency_symbol"] == "EUR"


def test_neighbours_at_most_two_per_company():
    rng = np.random.default_rng(0)
    n = 400
    pool = pd.DataFrame({c: rng.normal(size=n) for c in
                         ["fcf_yield", "earnings_yield", "altman_z", "piotroski_f", "roe", "net_margin_3y",
                          "revenue_cagr_3y", "moat_score", "beta_raw", "certainty_score"]})
    pool["upside"], pool["pb"], pool["market_cap"] = 0.5, 1.5, 1e9
    pool["sector"], pool["cik"] = "x", np.arange(n) % 20     # 20 companies, 20 months each
    q = pool.iloc[:3].copy()
    idx = analogs._neighbours(pool, q, k=30)
    for row in idx:
        assert pd.Series(pool["cik"].to_numpy()[row]).value_counts().max() <= 2
