import numpy as np
import pandas as pd

from scanner import analysis, interim


def test_fix_signs_bracketed_liabilities_and_negative_equity():
    gsk = interim.fix_signs({"total_assets_current": 71699, "total_liabilities_current": -53337,
                             "equity_current": 18754})
    assert gsk["total_liabilities_current"] == 53337 and gsk["equity_current"] == 18754
    psny = interim.fix_signs({"total_assets_current": 3516562, "total_liabilities_current": -8248328,
                              "equity_current": 4731766})
    assert psny["equity_current"] == -4731766
    # does not balance either way: left as is
    odd = {"total_assets_current": 100, "total_liabilities_current": -10, "equity_current": 20}
    assert interim.fix_signs(odd) == odd


def test_crore_scale_and_indian_digits():
    assert interim.text_scale({"scale": "millions"}, "(in ₹ crore, except per share data)") == "crore"
    assert interim.text_scale({"scale": "thousands"}, "(in ₹ crore)") is None
    assert interim.in_text(163480, "Total assets 1,63,480")


def test_special_charges_added_back_only_when_unusual():
    snap = pd.DataFrame({
        "ticker": ["APD", "SERIAL"],
        "ttm_revenue": [13e9, 10e9], "ttm_net_income": [0.5e9, 1e9],
        "ttm_special_charges": [3.2e9, 0.5e9],
        "special_ratio_10y": [0.01, 0.05],          # SERIAL restructures every year
        "ebit": [1e9, 1.5e9], "ebitda": [3e9, 2e9]})
    out = analysis.add_back_special_charges(snap)
    assert out.loc[0, "special_added_back"] and not out.loc[1, "special_added_back"]
    assert abs(out.loc[0, "ttm_net_income"] - (0.5e9 + (3.2e9 - 0.01 * 13e9) * 0.79)) < 1
    assert out.loc[1, "ttm_net_income"] == 1e9
    assert out.loc[0, "ttm_net_income_reported"] == 0.5e9


def test_fix_interest_replaces_collapse_with_stable_debt():
    f = pd.DataFrame({"cik": [1, 1], "period_end": pd.to_datetime(["2025-09-30", "2026-09-30"]),
                      "ttm_interest_expense": [2.6e9, 63e6],
                      "long_term_debt_total": [60e9, 64e9]})
    out = analysis.fix_interest(f)
    assert out["interest_replaced"].tolist() == [False, True]
    assert out.loc[1, "ttm_interest_expense"] == 2.6e9


def test_switched_currency_history_converted(monkeypatch):
    from scanner import fundamentals as F, fx
    f = pd.DataFrame({
        "cik": [1, 1, 1, 2, 2], "concept": ["Revenue"] * 5, "unit_kind": ["money"] * 5,
        "unit": ["GBP", "GBP", "USD", "USD", "EUR"],
        "start": pd.to_datetime(["2020-07-01", "2021-07-01", "2024-07-01", "2024-01-01", "2024-01-01"]),
        "end": pd.to_datetime(["2021-06-30", "2022-06-30", "2025-06-30", "2024-12-31", "2024-12-31"]),
        "val": [10.0, 11.0, 20.0, 100.0, 5.0]})
    currency = pd.Series({1: "USD", 2: "USD"})
    f["currency"] = f["cik"].map(currency)
    rates = pd.DataFrame({"GBP": [1.25], "USD": [1.0], "EUR": [1.1]}, index=pd.to_datetime(["2019-01-01"]))
    monkeypatch.setattr(fx, "usd_rates", lambda: rates)
    out = F.convert_switched_currency(f, currency)
    c1 = out[out["cik"] == 1].sort_values("end")
    assert c1["unit"].tolist() == ["USD", "USD", "USD"] and c1["val"].tolist()[:2] == [12.5, 13.75]
    # company 2 did not switch: its single EUR fact is left alone (then dropped by unit selection)
    assert sorted(out.loc[out["cik"] == 2, "unit"]) == ["EUR", "USD"]


def test_lease_payment_from_rendered_cash_flow():
    from scanner.lease_rpages import lease_payment
    text = """=== Consolidated Statements of Cash Flows ===
CAD ($) in Millions | 12 Months Ended Dec. 31, 2025 | Dec. 31, 2024
Cash from operations 5,100 4,900
Lease principal payments received (12) (10)
Repayment of lease liabilities (1,234) (1,100)
Interest paid on lease liabilities (150) (140)
=== Consolidated Statements of Financial Position ===
Lease liabilities 9,999"""
    assert lease_payment(text) == 1234e6
    rpage = """=== Consolidated cash flow statement ===
Consolidated cash flow statement - GBP (£)
£ in Millions
Repayment of lease liabilities
(1,234)
(1,100)
The total cash outflow for leases is £ 94 million (2024 - £95 million)"""
    assert lease_payment(rpage) == 1234e6
    assert lease_payment("=== Balance Sheet ===\nLease liabilities 5") is None


def test_leases_on_balance_sheet_face():
    from scanner.lease_rpages import leases_on_balance_sheet_face
    bp = "=== Group balance sheet ===\nBorrowings\n50,000\nCurrent lease liabilities\n2,000"
    vod = "=== Consolidated statement of financial position ===\nBorrowings\n55,000\nTrade payables\n9,000"
    assert leases_on_balance_sheet_face(bp) is True
    assert leases_on_balance_sheet_face(vod) is False
    assert leases_on_balance_sheet_face("=== Cash flows ===\nx") is None


def test_negative_liabilities_made_positive():
    f = pd.DataFrame({"long_term_debt_noncurrent": [-21.7e9, 5e9], "debt_current": [-2e9, 1e9],
                      "minority_interest": [-1e8, 2e8]})
    out = analysis.fix_liability_signs(f)
    assert out["long_term_debt_noncurrent"].tolist() == [21.7e9, 5e9]
    assert out["debt_current"].tolist() == [2e9, 1e9]
    assert out["minority_interest"].tolist() == [-1e8, 2e8]     # can be negative, untouched


def test_lease_rpages_rerun_keeps_earlier_figures(tmp_path, monkeypatch):
    """A second weekly run must not erase figures found by the first one."""
    from scanner import lease_rpages, store
    monkeypatch.setattr(store, "CLEAN_DIR", tmp_path)
    old = pd.DataFrame([(1, "x", "y", "EUR", 5.0, pd.Timestamp("2025-01-01"), pd.Timestamp("2025-12-31"),
                         2025, "FY", "20-F", pd.Timestamp("2026-03-01"), "a1", None)],
                       columns=["cik", "taxonomy", "concept", "unit", "val", "start", "end",
                                "fy", "fp", "form", "filed", "accn", "frame"])
    store.save_table(old, "sec_facts_rpages")
    monkeypatch.setattr(lease_rpages, "candidates", lambda: {1})
    monkeypatch.setattr(lease_rpages, "latest_annual", lambda ciks: pd.DataFrame(
        columns=["cik", "accessionNumber", "form", "filingDate", "reportDate"]))
    monkeypatch.setattr(store, "load_table", lambda name, columns=None: (
        pd.read_parquet(tmp_path / f"{name}.parquet") if name == "sec_facts_rpages"
        else pd.DataFrame({"cik": [1], "period_end": [pd.Timestamp("2025-12-31")], "currency": ["EUR"]})))
    out = lease_rpages.collect()
    assert list(out["cik"]) == [1] and out["val"].iloc[0] == 5.0
    assert out["end"].dtype.kind == "M"


def test_combined_debt_tag_is_not_doubled_with_short_term():
    import pandas as pd
    from scanner.metrics import total_debt
    # Etsy: LongTermDebt 1.69 + ShortTermBorrowings 1.30; combined tag 2.99
    d = pd.DataFrame([{"long_term_debt_total": 1.69, "short_term_borrowings": 1.30, "debt_combined_total": 2.99}])
    assert abs(total_debt(d).iloc[0] - 2.99) < 1e-9
    only = pd.DataFrame([{"debt_combined_total": 5.0}])
    assert total_debt(only).iloc[0] == 5.0


def test_acquired_ipr_d_above_usual_level_is_added_back():
    """v3.4 step 2: acquired in-process R&D written off (Merck 2023) is an
    investment; only the part above the company's usual level is added back
    and it becomes capital."""
    import pandas as pd
    from scanner import analysis
    pe = pd.date_range("2016-12-31", periods=8, freq="YE")
    f = pd.DataFrame({"cik": 1, "period_end": pe, "ttm_revenue": 1000.0, "ebit": 200.0, "ebitda": 250.0,
                      "ttm_net_income": 150.0,
                      "ttm_acquired_ipr_d": [10.0, 10, 10, 10, 10, 10, 10, 210]})
    out = analysis.add_back_acquired_ipr_d(f)
    last = out.iloc[-1]
    assert abs(last["ipr_added_back"] - 200.0) < 1e-6      # 210 - usual 1% x 1000
    assert abs(last["ebit"] - 400.0) < 1e-6
    assert out["ipr_added_back"].iloc[:-1].eq(0).all()      # the usual level stays a cost
    assert last["ipr_capital"] > 0


# ---------------------------------------------------------------- 2026-12-07

def test_liabilities_from_total_assets_ifrs():
    import pandas as pd
    from scanner.analysis import fill_parent_equity
    nan = float("nan")
    f = pd.DataFrame({"equity": [4.0], "equity_incl_nci": [4.5], "total_liabilities": [nan],
                      "liabilities_and_equity": [nan], "total_assets": [10.0]})
    assert abs(fill_parent_equity(f)["total_liabilities"].iloc[0] - 5.5) < 1e-9


def test_depreciation_from_parts_and_annualized():
    import pandas as pd
    from scanner.analysis import fill_depreciation
    nan = float("nan")
    f = pd.DataFrame({
        "ttm_depreciation_amortization": [nan, nan, 7.0, nan],
        "q_depreciation_amortization": [nan, nan, 2.0, 3.0],
        "ttm_depreciation_total": [nan, 10.0, nan, nan],
        "ttm_depreciation_ppe_only": [8.0, nan, nan, nan],
        "ttm_depreciation_rou": [1.0, 5.0, nan, nan],
        "ttm_depletion": [nan, nan, nan, nan],
        "ttm_amortization_all": [2.0, nan, nan, nan],
    })
    out = fill_depreciation(f)
    assert list(out["ttm_depreciation_amortization"]) == [11.0, 10.0, 7.0, 12.0]
    assert list(out["da_annualized"]) == [False, False, False, True]


def test_annualized_ytd_only_when_nothing_better():
    import pandas as pd
    from scanner.fundamentals import build_flows
    T = pd.Timestamp
    rows = [  # company 1: last FY 2025, only a 9-month 2026 report (no prior YTD)
        (1, "revenue", T("2025-01-01"), T("2025-12-31"), 100.0),
        (1, "revenue", T("2026-01-01"), T("2026-09-30"), 90.0),
    ]
    f = pd.DataFrame(rows, columns=["cik", "item", "start", "end", "val"])
    f = f.assign(kind="flow", unit_kind="money", pick="first", priority=0, concept="Revenue",
                 filed=f["end"] + pd.Timedelta(days=40), fp="Q3", unit="USD", currency="USD")
    uk = pd.Series({"revenue": "money"})
    _, ttm = build_flows(f, uk, annualize_ciks={1})
    v = ttm[(ttm["item"] == "revenue") & (ttm["end"] == T("2026-09-30"))]["val"].iloc[0]
    assert abs(v - 90.0 * 365 / 273) < 1e-6
    assert ((ttm["item"] == "annualized_ytd") & (ttm["end"] == T("2026-09-30"))).any()
    _, ttm2 = build_flows(f, uk, annualize_ciks=set())
    assert not ((ttm2["item"] == "revenue") & (ttm2["end"] == T("2026-09-30"))).any()


def test_issuance_and_asset_growth_flag():
    import pandas as pd
    from scanner.valuation import _issuance_growth
    n = 10
    s = pd.DataFrame({"sector": ["Industrials"] * n,
                      "asset_growth_1y": [i / 10 for i in range(n)],
                      "net_issuance_1y": [i / 100 for i in range(n)]})
    s.loc[8, "net_issuance_1y"] = -0.5   # high asset growth, buyback: not flagged
    flag = _issuance_growth(s)
    assert flag.tolist() == [False] * 9 + [True]


def test_revenue_first_unless_partial():
    import pandas as pd
    from scanner.fundamentals import _versions
    T = pd.Timestamp
    df = pd.DataFrame({"cik": [1, 1, 2, 2], "item": ["revenue"] * 4, "end": [T("2025-12-31")] * 4,
                       "concept": ["Revenues", "RevenueFromContract", "Revenues", "RevenueFromContract"],
                       "priority": [0, 1, 0, 1], "val": [325.0, 6452.0, 950.0, 1000.0],
                       "filed": [T("2026-03-01")] * 4, "fp": ["FY"] * 4,
                       "pick": ["first_unless_partial"] * 4})
    out = _versions(df, ["cik", "item", "end"]).set_index("cik")["val"]
    assert out[1] == 6452.0 and out[2] == 950.0


def test_revenue_partial_ignores_gross_of_excise():
    import pandas as pd
    from scanner.fundamentals import _versions
    T = pd.Timestamp
    df = pd.DataFrame({"cik": [1, 1], "item": ["revenue"] * 2, "end": [T("2015-12-31")] * 2,
                       "concept": ["Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax"],
                       "priority": [0, 2], "val": [31.0, 80.0],
                       "filed": [T("2016-03-01")] * 2, "fp": ["FY"] * 2,
                       "pick": ["first_unless_partial"] * 2})
    assert _versions(df, ["cik", "item", "end"])["val"].iloc[0] == 31.0


def test_prices_daily_split_by_year(tmp_path, monkeypatch):
    import pandas as pd
    from scanner import store
    monkeypatch.setattr(store, "CLEAN_DIR", tmp_path)
    df = pd.DataFrame({"ticker": ["B", "A", "A", "B"],
                       "date": pd.to_datetime(["2025-12-31", "2026-01-02", "2025-06-01", "2026-01-05"]),
                       "close": [1.0, 2.0, 3.0, 4.0]})
    (tmp_path / "prices_daily.parquet").write_bytes(b"old single file")
    store.save_table(df, "prices_daily")
    assert sorted(p.name for p in (tmp_path / "prices_daily").iterdir()) == ["2025.parquet", "2026.parquet"]
    assert not (tmp_path / "prices_daily.parquet").exists()
    assert store.has_table("prices_daily")
    got = store.load_table("prices_daily")
    assert got[["ticker", "close"]].values.tolist() == [["A", 3.0], ["A", 2.0], ["B", 1.0], ["B", 4.0]]
    assert store.load_table("prices_daily", columns=["ticker", "close"]).shape == (4, 2)


def test_consensus_growth_from_ttm(monkeypatch):
    import pandas as pd
    from scanner import analysis, store
    est = pd.DataFrame({"ticker": ["A", "A", "B", "C", "C"], "period": ["0y", "+1y", "+1y", "0y", "+1y"],
                        "avg": [110.0, 121.0, 50.0, 140.0, 147.0], "yearAgoRevenue": [100.0, 110.0, 40.0, 100.0, 140.0],
                        "growth": [0.10, 0.10, 0.25, 0.4, 0.05], "numberOfAnalysts": [5, 5, 4, 6, 6]})
    monkeypatch.setattr(store, "has_table", lambda t: True)
    monkeypatch.setattr(store, "load_table", lambda t, columns=None: est[columns] if columns else est)
    snap = pd.DataFrame({"ticker": ["A", "B", "C"], "fiscal_year_end": ["0930", "1231", "1231"],
                         "period_end": pd.to_datetime(["2026-09-30", "2026-09-30", "2026-09-30"])})
    s = analysis.add_consensus(snap)
    assert abs(s.loc[0, "consensus_revenue_growth"] - 0.10) < 1e-9   # year just closed: (121 / 100) ** 0.5 - 1
    assert s.loc[1, "consensus_revenue_growth"] == 0.25               # no '0y': next year alone
    # 3 of 4 quarters of the 40% year already in the TTM: TTM ~ 100 x .25 + 140 x .75 = 130,
    # 147 / 130 over 1.25 years, not (147 / 100) ** 0.5 (this year counted twice)
    assert abs(s.loc[2, "consensus_revenue_growth"] - ((147 / 130) ** (1 / 1.25) - 1)) < 1e-9
