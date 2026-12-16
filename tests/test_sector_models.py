"""Sector models (method v4.1, part D)."""
import numpy as np
import pandas as pd

from scanner import sector_models as SM


def _s(**kw):
    return pd.Series(kw, dtype=float)


def test_residual_income_at_cost_of_equity_is_book():
    b0 = _s(a=100.0)
    v = SM._residual_income(b0, _s(a=0.09), _s(a=0.09), _s(a=0.05), 0.02)
    assert abs(v["a"] - 100.0) < 1e-9


def test_residual_income_above_cost_adds_value():
    b0 = _s(a=100.0)
    hi = SM._residual_income(b0, _s(a=0.10), _s(a=0.08), _s(a=0.0), 0.0)
    # no growth: perpetuity of (r - ke) x B / ke = 100 + 2 / 0.08 = 125
    assert abs(hi["a"] - 125.0) < 1e-6


def test_fade_by_moat():
    b0, roe, ke = _s(a=100.0, b=100.0), _s(a=0.20, b=0.20), _s(a=0.08, b=0.08)
    v = SM._faded_residual_income(b0, roe, ke, pd.Series({"a": 0, "b": 5}), 0.02)
    assert v["b"] > v["a"] > 100          # wide moat keeps more of the excess
    # no moat: long-run ROE = Ke, so the terminal adds nothing
    flat = SM._faded_residual_income(b0, ke, ke, pd.Series({"a": 0, "b": 0}), 0.02)
    assert abs(flat["a"] - 100) < 1e-9


def test_refine_and_kind():
    s = pd.DataFrame({
        "sub_industry": ["utility", "utility", "reit", "reit", "consumer_finance", "consumer_finance", "bank",
                         "insurance_property_casualty", "bdc", "asset_manager_broker"],
        "total_assets": [100.0] * 10,
        "regulatory_assets": [8, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
        "regulatory_liabilities": [np.nan] * 10,
        "real_estate_net": [np.nan, np.nan, 70, 5, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
        "ppe_net": [np.nan] * 10,
        "total_liabilities": [60, 50, 50, 85, 90, 30, 90, 70, 50, 40],
        "loans_net": [np.nan, np.nan, np.nan, np.nan, 70, 5, 60, np.nan, np.nan, np.nan],
        "deposits": [np.nan] * 10,
    })
    s["sub_industry"] = SM.refine_sub_industry(s)
    assert list(s["sub_industry"][:4]) == ["utility", "utility_merchant", "reit", "mortgage_reit"]
    k = SM.kind(s)
    assert list(k) == ["utility_regulated", "", "reit_equity", "lender", "lender", "", "lender",
                       "insurer_pc", "bdc", ""]


def test_bank_key_survives_fdic_abbreviations():
    from scanner.sector_models import bank_key
    assert bank_key("FIFTH THIRD BANCORP") == bank_key("FIFTH THIRD BCORP")
    assert bank_key("SCHWAB CHARLES CORP") == bank_key("CHARLES SCHWAB CORP THE")
    assert bank_key("FNB CORP/PA/") == bank_key("F N B CORP")
    assert bank_key("KEYCORP /NEW/") == bank_key("KEYCORP")


def test_bank_moat_points():
    import pandas as pd
    from scanner.sector_models import bank_moat
    years = pd.date_range("2012-12-31", periods=10, freq="YE")
    rows = []
    for cik, ni, dep_cost, eff in [(1, 15.0, 0.005, 0.5), (2, 5.0, 0.03, 0.8), (3, 9.0, 0.02, 0.65)]:
        for d in years:
            rows.append({"cik": cik, "period_end": d, "equity": 100.0, "ttm_net_income": ni, "deposits": 1000.0,
                         "ttm_bank_interest_expense_deposits": dep_cost * 1000, "ttm_noninterest_expense": eff * 50,
                         "ttm_net_interest_income": 40.0, "ttm_noninterest_income": 10.0})
    y = pd.DataFrame(rows)
    s = pd.DataFrame({"cik": [1, 2, 3]})
    pts = bank_moat(s, y, pd.Series([0.10, 0.10, 0.10]), pd.Series([0.003, 0.01, 0.005]))
    assert list(pts) == [5, 1, 2]   # 2: steady ROE only; 3: steady + median loss rate


def test_bank_key_state_suffix_and_ampersand():
    from scanner.sector_models import bank_key, core_key
    assert bank_key("California BanCorp \\ CA") == bank_key("CALIFORNIA BCORP")
    assert bank_key("C & F FINANCIAL CORP") == bank_key("C&F FINANCIAL CORP")
    assert core_key(bank_key("Amalgamated Financial Corp.")) == core_key(bank_key("AMALGAMATED BANK"))


def test_liabilities_from_liabilities_and_equity():
    import pandas as pd
    from scanner.analysis import fill_parent_equity
    f = pd.DataFrame({"equity": [5.0], "equity_incl_nci": [5.3], "total_liabilities": [float("nan")],
                      "liabilities_and_equity": [7.5]})
    assert abs(fill_parent_equity(f)["total_liabilities"].iloc[0] - 2.2) < 1e-9


def test_sector_override_safehold():
    import pandas as pd
    from scanner.sector_models import refine_sub_industry
    s = pd.DataFrame({"cik": [1095651], "sub_industry": ["reit"], "total_assets": [7.7e9],
                      "total_liabilities": [5.0e9], "ttm_depreciation_amortization": [7.7e6]})
    assert refine_sub_industry(s).iloc[0] == "reit"


def test_broker_that_carries_insurance_risk_is_an_insurer():
    # Equitable (SIC 6411): benefits 84% of revenue, policy liabilities -> life;
    # Enact: premiums 78% -> P&C; Marsh: a broker
    s = pd.DataFrame({"sub_industry": ["insurance_broker"] * 3, "ttm_revenue": [13.0, 1.25, 28.0],
                      "ttm_premiums_earned": [0.95, 0.98, np.nan],
                      "ttm_benefits_losses_expenses": [10.9, 0.40, np.nan],
                      "policy_liabilities": [16.9, np.nan, np.nan], "total_assets": [334.0, 6.8, 59.8]})
    assert SM.refine_sub_industry(s).tolist() == ["insurance_life", "insurance_property_casualty",
                                                  "insurance_broker"]
