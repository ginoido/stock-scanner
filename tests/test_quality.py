import numpy as np
import pandas as pd

from scanner import quality


def _full(rev, ebit, ni, roic, years=8, cik=1):
    pe = pd.date_range("2018-12-31", periods=years, freq="YE")
    return pd.DataFrame({"cik": cik, "period_end": pe, "available_date": pe + pd.Timedelta(days=60),
                         "ttm_revenue": rev, "ebit_adj": ebit, "ttm_net_income": ni, "roic": roic,
                         "invested_capital": np.linspace(100, 150, years), "nopat": np.array(ebit) * 0.8,
                         "ttm_shares_diluted_avg": 100.0})


def _snap(**kw):
    row = {"cik": 1, "wacc": 0.08, "cost_of_equity": 0.09, "sub_industry": "software",
           "market_cap": 1000.0}
    row.update(kw)
    return pd.DataFrame([row])


def test_great_needs_high_roic_and_no_repeated_losses():
    as_of = pd.Timestamp("2026-06-30")
    f = _full([100] * 8, [30] * 8, [20] * 8, [0.30] * 8)
    assert quality.business_type(_snap(), f, as_of)["business_type"].iloc[0] == "great"
    losses = _full([100] * 8, [30] * 8, [20] * 5 + [-5, -5, 20], [0.30] * 8)
    assert quality.business_type(_snap(), losses, as_of)["business_type"].iloc[0] == "gruesome"


def test_life_stage_decline_and_operating_leverage():
    as_of = pd.Timestamp("2026-06-30")
    f = _full([100, 100, 100, 100, 100, 120, 110, 100], [10] * 8, [5] * 8, [0.1] * 8)
    s = _snap(ebit_adj=10.0, ttm_revenue=100.0, ttm_net_income=5.0)
    assert quality.life_stage(s, f, as_of).iloc[0] == 5
    g = _full([100, 100, 100, 100, 100, 110, 120, 130], [1, 1, 1, 1, 1, 2, 6, 13], [1] * 8, [0.1] * 8)
    s = _snap(ebit_adj=13.0, ttm_revenue=130.0, ttm_net_income=1.0)
    assert quality.life_stage(s, g, as_of).iloc[0] == 3
