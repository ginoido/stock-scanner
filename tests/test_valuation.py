import numpy as np
import pandas as pd

from scanner import valuation as V


def base_row(**kw):
    row = {"sub_industry": "machinery_equipment", "sector": "Industrials", "ttm_revenue": 1000.0,
           "ebit": 100.0, "op_margin_3y": 0.10, "op_margin_10y": 0.10, "tax_norm": 0.21,
           "maint_gap_ratio": 0.0, "capex_gap_ratio": 0.0,
           "revenue_cagr_3y": 0.03, "revenue_growth": 0.03, "wacc": 0.08,
           "total_debt": 0.0, "cash_and_investments": 0.0, "minority": 0.0}
    row.update(kw)
    return pd.DataFrame([row])


def test_dcf_matches_value_driver_formula_when_growth_equals_terminal():
    # constant 3% growth, new capital earns its cost (no moat):
    # value = NOPAT1 x (1 - g / RONIC) / (WACC - g) = 81.37 x 0.625 / 0.05
    out = V.dcf(base_row(), rf=0.03)
    nopat1 = 1000 * 1.03 * 0.10 * 0.79
    expect = nopat1 * (1 - 0.03 / 0.08) / 0.05
    assert abs(out["dcf_base"].iloc[0] - expect) / expect < 1e-9
    assert out["dcf_low"].iloc[0] < out["dcf_base"].iloc[0] < out["dcf_high"].iloc[0]


def test_growth_adds_value_only_above_cost_of_capital():
    no_moat = V.dcf(base_row(), rf=0.03)["dcf_base"].iloc[0]
    zero_growth = V.dcf(base_row(revenue_cagr_3y=-0.02, revenue_growth=-0.02), rf=0.03)["dcf_base"].iloc[0]
    # with RONIC = WACC, a 3% grower is worth about the same as a non-grower
    # with the same NOPAT (here the non-grower shrinks 2% then holds 0%)
    assert no_moat < 1.15 * (79 / 0.08)
    assert zero_growth < no_moat


def test_dcf_subtracts_net_debt_and_skips_negative_margins():
    a = V.dcf(base_row(total_debt=500.0, cash_and_investments=100.0), rf=0.03)["dcf_base"].iloc[0]
    b = V.dcf(base_row(), rf=0.03)["dcf_base"].iloc[0]
    # debt 500 less cash 100 beyond the 2% of sales the business needs (20)
    assert abs((b - a) - 420.0) < 1e-6
    neg = V.dcf(base_row(op_margin_3y=-0.05, op_margin_10y=-0.05, ebit=-50.0), rf=0.03)
    assert np.isnan(neg["dcf_base"].iloc[0])
    assert neg["dcf_no_value_reason"].iloc[0] == "no_normalized_profit"


def test_cyclical_uses_lower_of_cycle_margins():
    boom = base_row(sub_industry="metals_mining", op_margin_3y=0.30, op_margin_10y=0.10, ebit=100.0)
    calm = base_row(sub_industry="metals_mining", op_margin_3y=0.10, op_margin_10y=0.10, ebit=100.0)
    assert abs(V.dcf(boom, 0.03)["dcf_base"].iloc[0] - V.dcf(calm, 0.03)["dcf_base"].iloc[0]) < 1e-6


def test_excess_return_model():
    s = pd.DataFrame([{"equity": 100.0, "roe_3y": 0.15, "roe": 0.15, "cost_of_equity": 0.10}])
    out = V.excess_return(s, rf=0.03)
    # 100 * (0.15 - 0.03) / (0.10 - 0.03)
    assert abs(out["er_base"].iloc[0] - 171.43) < 0.1


def test_size_premium():
    p = V.size_premium(pd.Series([5e8, 3e9, 8e9, 3e10, 6e11]))
    assert list(p) == [0.03, 0.012, 0.007, 0.003, 0.0]


def test_model_family():
    assert V.model_family("bank") == "excess_return"
    assert V.model_family("reit") == "relative_only"
    assert V.model_family("software") == "dcf"
    assert V.multiple_set("bank") == ["ptbv", "pe"]
    assert "ev_sales" in V.multiple_set("software")


def test_pipeline_features_weights_by_phase():
    trials = pd.DataFrame([
        {"cik": 1, "nct_id": "a", "status": "RECRUITING", "phases": "PHASE3"},
        {"cik": 1, "nct_id": "b", "status": "RECRUITING", "phases": "PHASE1,PHASE2"},
        {"cik": 1, "nct_id": "c", "status": "COMPLETED", "phases": "PHASE3"},
    ])
    f = V.pipeline_features(trials).set_index("cik")
    assert f.loc[1, "active_trials"] == 2
    assert abs(f.loc[1, "pipeline_score"] - (0.578 + 0.153)) < 1e-9


def test_captive_adjust_and_finance_value(monkeypatch):
    import pandas as pd
    from scanner import captive, store
    cf = pd.DataFrame([{"cik": 1, "ticker": "F", "period_end": pd.Timestamp("2026-09-30"),
                        "currency": "USD", "finance_debt": 139e9, "finance_cash": 8e9,
                        "finance_equity": 14.5e9, "finance_revenue": 13e9,
                        "finance_pretax_income": 4e9, "finance_net_income": 3e9,
                        "industrial_debt": 24e9, "industrial_cash": 9e9,
                        "industrial_revenue": 174e9, "industrial_operating_cash_flow": 17e9,
                        "industrial_capex": 9e9}])
    monkeypatch.setattr(store, "has_table", lambda n: n == "captive_finance")
    monkeypatch.setattr(store, "load_table", lambda n, columns=None: cf)
    snap = pd.DataFrame([{"cik": 1, "ticker": "F", "currency_original": "USD", "fx_rate": 1.0,
                          "total_debt": 163e9, "cash_and_investments": 30e9, "ttm_revenue": 187e9,
                          "fcff_margin": 0.06, "fcff_margin_3y": 0.06, "cost_of_equity": 0.10}])
    s = captive.adjust_snapshot(snap)
    assert s.loc[0, "captive_adjusted"]
    assert s.loc[0, "total_debt"] == 24e9 and s.loc[0, "cash_and_investments"] == 9e9
    assert abs(s.loc[0, "fcff_margin_3y"] - 8e9 / 174e9) < 1e-12   # industrial FCF as printed
    v = captive.finance_arm_value(s, rf=0.045)
    roe = 3e9 / 14.5e9
    assert abs(v[0] - 14.5e9 * min(2.0, (roe - 0.03) / (0.10 - 0.03))) < 1   # P/B capped at 2x


def test_history_windows_are_by_date_not_rows():
    import numpy as np
    import pandas as pd
    from scanner.valuation import history_features
    # annual-only company: revenue +10% a year for 12 years
    ann = pd.DataFrame({"cik": 1, "period_end": pd.date_range("2014-12-31", periods=12, freq="YE")})
    ann["ttm_revenue"] = 100 * 1.10 ** np.arange(12)
    # quarterly company: +10% a year, one row per quarter
    q = pd.DataFrame({"cik": 2, "period_end": pd.date_range("2020-03-31", periods=24, freq="QE")})
    q["ttm_revenue"] = 100 * 1.10 ** (np.arange(24) / 4)
    a = pd.concat([ann, q], ignore_index=True)
    a["fcf_after_sbc"] = a["ttm_revenue"] * 0.1
    a["ttm_net_income"] = a["ttm_revenue"] * 0.05
    a["roe"] = 0.1
    h = history_features(a).set_index("cik")
    assert abs(h.loc[1, "revenue_cagr_3y"].iloc[-1] - 0.10) < 0.002     # was ~ +26%/yr over 12 rows
    assert abs(h.loc[2, "revenue_cagr_3y"].iloc[-1] - 0.10) < 0.002
    assert abs(h.loc[1, "fcff_margin_3y"].iloc[-1] - 0.10) < 1e-9


def test_v5_blend_weights_by_type():
    import numpy as np
    s = pd.DataFrame([
        {"sub_industry": "software", "life_stage": 4, "dcf_growth_start": 0.05, "dcf_base": 100.0,
         "dcf_low": 60.0, "dcf_high": 130.0, "rel_low": 80.0, "rel_base": 120.0, "rel_high": 150.0,
         "ttm_revenue": 100.0, "tax_norm": 0.2, "dcf_margin_norm": 0.25, "wacc": 0.10,
         "bridge_net_claims": 0.0, "dilution_ratio": 0.0},
        {"sub_industry": "software", "life_stage": 2, "dcf_growth_start": 0.20, "dcf_base": 100.0,
         "dcf_low": 60.0, "dcf_high": 130.0, "rel_low": np.nan, "rel_base": np.nan, "rel_high": np.nan,
         "ttm_revenue": 100.0, "tax_norm": 0.2, "dcf_margin_norm": 0.25, "wacc": 0.10,
         "bridge_net_claims": 0.0, "dilution_ratio": 0.0}])
    b = V.blend(s, pd.Series(True, index=s.index))
    assert b["value_type"].tolist() == ["stable", "growth"]
    # stable: 50% DCF 100 + 25% EPV (100 x 25% x 80% / 10% = 200) + 25% peers 120
    assert abs(b.loc[0, "value_dcf"] - 100) < 1e-9 and abs(b.loc[0, "value_epv"] - 200) < 1e-9
    # growth without peers: all weight on the DCF (EPV weight is 0)
    assert abs(b.loc[1, "w_dcf"] - 1.0) < 1e-9
