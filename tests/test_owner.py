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


def test_da_tag_without_amortization_is_not_zeroed():
    # D&A 50 but amortization of intangibles 80 (reported apart): D&A is depreciation only
    rev = [1000.0] * 8
    f = _company(rev, [60] * 8, [50] * 8, [500] * 8, [200] * 8)
    f["ttm_amortization_intangibles"] = 80.0
    h = owner.history(f)
    assert abs(h["dep_ex_acq"].iloc[-1] - 50) < 1e-9
    assert bool(h["da_is_depreciation_only"].iloc[-1])


def test_build_ahead_uses_depreciation_as_maintenance():
    # flat revenue, PP&E / sales doubles, capex 4x depreciation: building ahead
    rev = [1000.0] * 8
    ppe = [300, 300, 300, 300, 400, 500, 600, 700]
    h = owner.history(_company(rev, [200] * 8, [50] * 8, ppe, [200] * 8))
    last = h.iloc[-1]
    assert bool(last["building_ahead"])
    assert last["maint_capex"] < 60          # depreciation x small age factor, not 200


def test_structural_margin_only_for_non_cyclicals_with_history():
    import scanner.valuation as V
    row = dict(sub_industry="software", sector="Information Technology", ttm_revenue=1000.0,
               ebit=300.0, op_margin_3y=0.30, op_margin_10y=0.15, tax_norm=0.21,
               maint_gap_ratio=0.0, capex_gap_ratio=0.0, revenue_cagr_3y=0.03,
               revenue_growth=0.03, wacc=0.08, total_debt=0.0, cash_and_investments=0.0,
               minority=0.0, margin_up_3y=True, history_years=10.0)
    up = V.dcf(pd.DataFrame([row]), 0.03)
    assert abs(up["dcf_margin_norm"].iloc[0] - 0.30) < 1e-12
    young = V.dcf(pd.DataFrame([{**row, "history_years": 3.0}]), 0.03)
    assert abs(young["dcf_margin_norm"].iloc[0] - 0.15) < 1e-12
    cyc = V.dcf(pd.DataFrame([{**row, "sub_industry": "metals_mining"}]), 0.03)
    assert abs(cyc["dcf_margin_norm"].iloc[0] - 0.15) < 1e-12
