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
