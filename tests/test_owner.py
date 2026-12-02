import numpy as np
import pandas as pd

from scanner import owner


def _company(rev, capex, dep, ppe, ebit, years=8):
    pe = pd.date_range("2018-12-31", periods=years, freq="YE")
    return pd.DataFrame({
        "cik": 1, "period_end": pe, "available_date": pe + pd.Timedelta(days=60),
        "ttm_revenue": rev, "ttm_capex": capex, "ttm_depreciation_amortization": dep,
        "ttm_amortization_intangibles": 0.0, "ppe_net": ppe, "ppe_gross": np.array(ppe) * 1.5,
        "total_assets": np.array(ppe) * 3, "ebit": ebit, "ttm_income_tax": np.array(ebit) * 0.21,
        "ttm_pretax_income": ebit, "current_assets": 300.0, "current_liabilities": 200.0,
        "cash": 50.0, "intangibles": 0.0, "goodwill": 0.0, "gross_profit": np.array(rev) * 0.4,
    })


def test_maintenance_capex_greenwald_vs_depreciation():
    # revenue +100 a year, PP&E / sales 0.5 -> growth capex 50; capex 120 -> maint 70 > dep 60
    rev = [1000 + 100 * i for i in range(8)]
    h = owner.history(_company(rev, [120] * 8, [60] * 8, [r * 0.5 for r in rev], [r * 0.2 for r in rev]))
    last = h.iloc[-1]
    assert abs(last["maint_capex_greenwald"] - 70) < 1e-6
    assert last["maint_capex"] >= 70
    assert abs(last["tax_norm"] - 0.21) < 1e-9


def test_ronic_and_terminal_growth_costs_capital():
    rev = [1000 + 100 * i for i in range(8)]
    h = owner.history(_company(rev, [120] * 8, [60] * 8, [r * 0.5 for r in rev], [r * 0.2 for r in rev]))
    assert h["ronic_5y"].iloc[-1] > 0
    # terminal value: with RONIC = WACC growth adds nothing (McKinsey value driver)
    s = pd.DataFrame({"wacc": [0.08], "moat_score": [0], "roic_10y": [0.30], "roic_3y": [0.30]})
    assert abs(owner.ronic_long(s).iloc[0] - 0.08) < 1e-12
    s["moat_score"] = 5
    assert abs(owner.ronic_long(s).iloc[0] - (0.08 + 0.5 * 0.22)) < 1e-12
