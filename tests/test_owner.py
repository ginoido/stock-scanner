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
    # v5.0: no structural rule, but a margin above normal moves halfway back
    assert abs(young["dcf_margin_norm"].iloc[0] - 0.225) < 1e-12
    cyc = V.dcf(pd.DataFrame([{**row, "sub_industry": "metals_mining"}]), 0.03)
    assert abs(cyc["dcf_margin_norm"].iloc[0] - 0.15) < 1e-12


def test_bridge_claims_assets_and_dilution():
    s = pd.DataFrame([{
        "total_debt": 100.0, "cash_and_investments": 50.0, "ttm_revenue": 1000.0, "tax_norm": 0.25,
        "pension_funded_status_c": -40.0, "preferred_stock_c": 10.0, "minority": 5.0,
        "market_cap": 400.0, "equity": 200.0, "equity_method_investments_c": 30.0,
        "long_term_investments_c": 20.0, "shares_outstanding_bs": 100.0, "price": 20.0,
        "options_outstanding_c": 10.0, "options_strike_c": 10.0, "rsu_unvested_c": 2.0,
        "statement_currency": "USD", "debt_current": 10.0, "debt_due_year2_c": 20.0,
        "owner_earnings": 50.0, "ebit_adj": 80.0, "cost_of_debt_pretax": 0.06,
        "ttm_operating_income": 80.0}])
    b = owner.bridge(s).iloc[0]
    assert abs(b["bridge_pension"] - 30.0) < 1e-9          # 40 x (1 - 25%)
    assert abs(b["bridge_minority"] - 10.0) < 1e-9         # 5 x P/B 2
    assert abs(b["bridge_cash"] - 30.0) < 1e-9             # 50 - 2% x 1000
    assert abs(b["bridge_investments"] - 30.0) < 1e-9      # larger of the two tags
    assert abs(b["bridge_net_claims"] - (100 + 30 + 10 + 10 - 30 - 30)) < 1e-9
    # options: 10 x (1 - 10/20) = 5 new shares; RSUs 2 -> 7%
    assert abs(b["dilution_ratio"] - 0.07) < 1e-9
    assert abs(b["stress_cover_2y"] - 30 / (50 + 100)) < 1e-9
    assert not b["stress_fail"]


def test_bridge_skips_investments_backing_insurance_or_inside_ebit():
    base = {"total_debt": 0.0, "cash_and_investments": 0.0, "ttm_revenue": 100.0,
            "long_term_investments_c": 50.0, "ttm_operating_income": 10.0}
    assert owner.bridge(pd.DataFrame([base]))["bridge_investments"].iloc[0] == 50.0
    ins = owner.bridge(pd.DataFrame([{**base, "policy_liabilities_c": 40.0}]))
    assert ins["bridge_investments"].iloc[0] == 0.0
    no_op = owner.bridge(pd.DataFrame([{**base, "ttm_operating_income": np.nan}]))
    assert no_op["bridge_investments"].iloc[0] == 0.0


def test_upc_minority_already_in_market_cap():
    s = pd.DataFrame([{"total_debt": 0.0, "cash_and_investments": 0.0, "ttm_revenue": 100.0,
                       "minority": 50.0, "market_cap": 300.0, "equity": 100.0,
                       "market_cap_replaced": True}])
    assert owner.bridge(s)["bridge_minority"].iloc[0] == 0.0


def test_finance_leases_and_convertibles():
    base = {"total_debt": 100.0, "cash_and_investments": 0.0, "ttm_revenue": 100.0,
            "finance_lease_liability": 20.0, "shares_outstanding_bs": 100.0, "price": 20.0,
            "statement_currency": "USD", "convertible_debt_c": 50.0,
            "convertible_conversion_price_c": 10.0}
    b = owner.bridge(pd.DataFrame([base])).iloc[0]
    assert b["bridge_debt"] == 120.0                       # finance leases added
    # convertible 50 at $10 -> 5 new shares (5%), and 50 leaves the claims
    assert abs(b["dilution_ratio"] - 0.05) < 1e-12
    assert abs(b["bridge_net_claims"] - (120.0 - 50.0)) < 1e-9
    inc = owner.bridge(pd.DataFrame([{**base, "debt_includes_finance_leases": True,
                                      "convertible_conversion_price_c": 30.0}])).iloc[0]
    assert inc["bridge_debt"] == 100.0 and inc["dilution_ratio"] == 0.0   # out of the money


def test_investees_not_added_when_their_income_is_in_ebit():
    base = {"total_debt": 0.0, "cash_and_investments": 0.0, "ttm_revenue": 100.0,
            "equity_method_investments_c": 30.0, "long_term_investments_c": 50.0,
            "ttm_operating_income": 10.0}
    assert owner.bridge(pd.DataFrame([base]))["bridge_investments"].iloc[0] == 50.0
    inside = owner.bridge(pd.DataFrame([{**base, "equity_income_in_ebit": True}]))
    assert inside["bridge_investments"].iloc[0] == 20.0     # securities beyond the investees only


def _plain(rev, ebit, ic, years):
    """A company whose invested capital is exactly `ic` (working capital 0,
    net PP&E = ic) and whose tax is 21%."""
    pe = pd.date_range("2000-12-31", periods=years, freq="YE")
    return pd.DataFrame({
        "cik": 7, "period_end": pe, "available_date": pe, "ttm_revenue": rev, "ebit": ebit,
        "ttm_income_tax": np.array(ebit) * 0.21, "ttm_pretax_income": ebit,
        "ttm_amortization_intangibles": 0.0, "ttm_depreciation_amortization": 1.0,
        "ttm_capex": 1.0, "ppe_net": ic, "ppe_gross": ic, "total_assets": np.array(ic) * 2.0,
        "current_assets": 0.0, "current_liabilities": 0.0, "cash": 0.0, "intangibles": 0.0,
        "goodwill": 0.0})


def test_sees_candies_2007_roic():
    # Berkshire 2007 letter: See's sales $383M, pre-tax earnings $82M, capital $40M
    # -> about 195-205% pre-tax on capital
    h = owner.history(_plain([383.0] * 3, [82.0] * 3, [40.0] * 3, 3)).iloc[-1]
    assert abs(h["roic"] / (1 - h["tax_norm"]) - 82 / 40) < 1e-9


def test_flightsafety_2007_incremental_return():
    # Berkshire 2007 letter: FlightSafety pre-tax earnings $111M -> $270M after
    # $509M more invested in fixed assets: ~31% pre-tax on the added capital
    years = 6
    ebit = np.linspace(111.0, 270.0, years)
    ic = np.linspace(570.0, 570.0 + 509.0, years)
    h = owner.history(_plain([1000.0] * years, ebit, ic, years)).iloc[-1]
    pretax_ronic = h["ronic_5y"] / (1 - h["tax_norm"])
    assert abs(pretax_ronic - (270 - 111) / 509) < 1e-6
    assert 0.30 < pretax_ronic < 0.32


def test_interest_cover_after_refinancing_fails_below_1_5():
    """v3.4 step 5: operating profit < 1.5x the interest on all debt at
    today's rate fails the stress test; not when cash covers the debt."""
    row = {"total_debt": 1000.0, "cash_and_investments": 10.0, "ttm_revenue": 1000.0, "tax_norm": 0.21,
           "market_cap": 500.0, "equity": 300.0, "statement_currency": "USD", "owner_earnings": 50.0,
           "ebit_adj": 60.0, "op_margin_3y": 0.05, "ttm_interest_expense": 50.0, "risk_free": 0.04,
           "cost_of_debt_pretax": 0.06, "ttm_operating_income": 60.0, "sub_industry": "chemicals"}
    b = owner.bridge(pd.DataFrame([row])).iloc[0]
    assert b["stress_interest_cover_refi"] < 1.5 and b["stress_interest_fail"] and b["stress_fail"]
    rich = owner.bridge(pd.DataFrame([{**row, "cash_and_investments": 2000.0}])).iloc[0]
    assert not rich["stress_interest_fail"]
    # v4.1: regulated utilities are not stress tested (interest recovered in rates)
    util = owner.bridge(pd.DataFrame([{**row, "sub_industry": "utility", "sector_kind": "utility_regulated"}])).iloc[0]
    assert not util["stress_interest_fail"] and not util["stress_fail"]
    merchant = owner.bridge(pd.DataFrame([{**row, "sub_industry": "utility_merchant"}])).iloc[0]
    assert merchant["stress_interest_fail"]
    # a one-off loss this year: the 3-year margin decides
    oneoff = owner.bridge(pd.DataFrame([{**row, "ebit_adj": -100.0, "op_margin_3y": 0.30}])).iloc[0]
    assert not oneoff["stress_interest_fail"]


def test_operating_leases_lower_quality_roic():
    """v3.4 step 4: operating leases are capital for the quality ROIC."""
    c = _company([1000.0] * 8, [50.0] * 8, [50.0] * 8, [500.0] * 8, [150.0] * 8)
    c["operating_lease_liability"] = [np.nan, 400.0, 400.0, 400.0, 400.0, 400.0, 400.0, 400.0]
    h = owner.history(c)
    assert (h["roic_lease"].iloc[2:] < h["roic"].iloc[2:]).all()
    # before the liability was reported: the first known lease / sales ratio
    assert h["operating_lease_capital"].iloc[0] == 400.0


def test_moat_backlog_from_rpo_needs_three_lasting_years():
    import pandas as pd
    from scanner import owner
    rows = []
    for cik, ratios in [(1, [1.5, 1.4, 1.3, 1.2]), (2, [1.5, 0.8, 1.3, 1.2]), (3, [None, None, None, 1.2])]:
        for i, r in enumerate(ratios):
            rows.append({"cik": cik, "period_end": pd.Timestamp(f"{2022 + i}-12-31"),
                         "available_date": pd.Timestamp(f"{2023 + i}-02-15"),
                         "ttm_revenue": 100.0, "remaining_performance_obligation": None if r is None else 100.0 * r,
                         "op_margin_adj": 0.1, "roic": 0.1, "gross_profit": 40.0})
    full = pd.DataFrame(rows)
    snap = pd.DataFrame({"cik": [1, 2, 3], "wacc": [0.08] * 3, "sub_industry": ["x"] * 3,
                         "maint_to_sales_3y": [0.1] * 3})
    m = owner.moat(snap, full, pd.Timestamp("2026-06-30"))
    # 1: all of the last 3 years > 1; 2: one of the last 3 below 1; 3: only one year tagged
    assert list(m["moat_points"].str.contains("recurring")) == [True, False, True]


def test_v5_long_growth_cap_and_listed_gain():
    import scanner.valuation as V
    row = dict(sub_industry="software", sector="Information Technology", ttm_revenue=1000.0,
               ebit=300.0, op_margin_3y=0.30, op_margin_10y=0.30, tax_norm=0.21,
               maint_gap_ratio=0.0, capex_gap_ratio=0.0, revenue_cagr_3y=0.10,
               revenue_growth=0.10, wacc=0.09, total_debt=0.0, cash_and_investments=0.0, minority=0.0)
    assert abs(V.dcf(pd.DataFrame([row]), 0.05)["dcf_growth_long"].iloc[0] - 0.04) < 1e-12
    assert abs(V.dcf(pd.DataFrame([row]), 0.035)["dcf_growth_long"].iloc[0] - 0.035) < 1e-12
    s = pd.DataFrame([{"equity_method_investments_c": 20.0, "listed_investments_quoted": 34.0,
                       "ttm_operating_income": 80.0, "ttm_revenue": 1000.0, "market_cap": 400.0,
                       "price": 20.0, "shares_outstanding_bs": 20.0, "total_debt": 0.0, "cash_and_investments": 0.0,
                       "minority": 0.0, "equity": 100.0, "statement_currency": "USD"}])
    b = owner.bridge(s).iloc[0]
    assert abs(b["bridge_listed_gain"] - 14.0 * 0.79) < 1e-9
    assert abs(b["bridge_investments"] - (20.0 + 14.0 * 0.79)) < 1e-9
