import numpy as np
import pandas as pd

from scanner import valuation as V


def base_row(**kw):
    row = {"sub_industry": "machinery_equipment", "sector": "Industrials", "ttm_revenue": 1000.0,
           "fcff_margin": 0.10, "fcff_margin_3y": 0.10, "fcff_margin_10y": 0.10,
           "revenue_cagr_3y": 0.03, "revenue_growth": 0.03, "wacc": 0.08,
           "total_debt": 0.0, "cash_and_investments": 0.0, "minority": 0.0}
    row.update(kw)
    return pd.DataFrame([row])


def test_dcf_matches_gordon_growth_when_growth_equals_terminal():
    s = base_row()
    out = V.dcf(s, rf=0.03)
    # constant 3% growth: value = FCF1 / (wacc - g) = 1000*1.03*0.10 / 0.05
    assert abs(out["dcf_base"].iloc[0] - 2060.0) / 2060.0 < 0.01
    assert out["dcf_low"].iloc[0] < out["dcf_base"].iloc[0] < out["dcf_high"].iloc[0]


def test_dcf_subtracts_net_debt_and_skips_negative_margins():
    a = V.dcf(base_row(total_debt=500.0, cash_and_investments=100.0), rf=0.03)["dcf_base"].iloc[0]
    b = V.dcf(base_row(), rf=0.03)["dcf_base"].iloc[0]
    assert abs((b - a) - 400.0) < 1e-6
    neg = V.dcf(base_row(fcff_margin_3y=-0.05, fcff_margin=-0.05), rf=0.03)
    assert np.isnan(neg["dcf_base"].iloc[0])


def test_cyclical_uses_lower_of_cycle_margins():
    boom = base_row(sub_industry="metals_mining", fcff_margin_3y=0.30, fcff_margin_10y=0.10)
    calm = base_row(sub_industry="metals_mining", fcff_margin_3y=0.10, fcff_margin_10y=0.10)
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
