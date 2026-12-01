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
    assert abs(out.loc[0, "ttm_net_income"] - (0.5e9 + 3.2e9 * 0.79)) < 1
    assert out.loc[1, "ttm_net_income"] == 1e9
    assert out.loc[0, "ttm_net_income_reported"] == 0.5e9


def test_fix_interest_replaces_collapse_with_stable_debt():
    f = pd.DataFrame({"cik": [1, 1], "period_end": pd.to_datetime(["2025-09-30", "2026-09-30"]),
                      "ttm_interest_expense": [2.6e9, 63e6],
                      "long_term_debt_total": [60e9, 64e9]})
    out = analysis.fix_interest(f)
    assert out["interest_replaced"].tolist() == [False, True]
    assert out.loc[1, "ttm_interest_expense"] == 2.6e9
