import pandas as pd
import pytest

from scanner.fundamentals import build_fundamentals


def fact(concept, val, start, end, filed, fp="Q1", form="10-Q", unit="USD", cik=1):
    return {"cik": cik, "taxonomy": "us-gaap", "concept": concept, "unit": unit, "val": val,
            "start": pd.Timestamp(start) if start else pd.NaT, "end": pd.Timestamp(end),
            "fy": 2025, "fp": fp, "form": form, "filed": pd.Timestamp(filed),
            "accn": f"{form}-{filed}", "frame": None}


@pytest.fixture
def facts():
    rows = []
    # Revenue reported per quarter (Q1-Q3) and for the fiscal year
    for start, end, val, filed, fp in [
        ("2025-01-01", "2025-03-31", 100, "2025-05-01", "Q1"),
        ("2025-04-01", "2025-06-30", 110, "2025-08-01", "Q2"),
        ("2025-07-01", "2025-09-30", 120, "2025-11-01", "Q3"),
    ]:
        rows.append(fact("Revenues", val, start, end, filed, fp))
    rows.append(fact("Revenues", 460, "2025-01-01", "2025-12-31", "2026-02-15", "FY", "10-K"))
    # Operating cash flow reported only year-to-date
    for end, val, filed, fp, form in [
        ("2025-03-31", 30, "2025-05-01", "Q1", "10-Q"),
        ("2025-06-30", 70, "2025-08-01", "Q2", "10-Q"),
        ("2025-09-30", 100, "2025-11-01", "Q3", "10-Q"),
        ("2025-12-31", 150, "2026-02-15", "FY", "10-K"),
    ]:
        rows.append(fact("NetCashProvidedByUsedInOperatingActivities", val, "2025-01-01", end, filed, fp, form))
    # Balance sheet, with Q1 assets later restated in the 10-K comparatives
    rows.append(fact("Assets", 1000, None, "2025-03-31", "2025-05-01"))
    rows.append(fact("Assets", 999, None, "2025-03-31", "2026-02-15", "FY", "10-K"))
    rows.append(fact("Assets", 1100, None, "2025-12-31", "2026-02-15", "FY", "10-K"))
    return pd.DataFrame(rows)


def test_quarters_derived_from_year_to_date(facts):
    pit, latest = build_fundamentals(facts, save=False)
    q = latest.set_index("period_end")
    # Each cash flow quarter = this year-to-date minus the previous one
    assert q.loc["2025-06-30", "q_operating_cash_flow"] == 40
    assert q.loc["2025-09-30", "q_operating_cash_flow"] == 30
    assert q.loc["2025-12-31", "q_operating_cash_flow"] == 50
    assert q.loc["2025-12-31", "ttm_operating_cash_flow"] == 150
    assert q.loc["2025-12-31", "ttm_revenue"] == 460


def test_point_in_time_keeps_original_values(facts):
    pit, latest = build_fundamentals(facts, save=False)
    p = pit.set_index("period_end")
    l = latest.set_index("period_end")
    assert p.loc["2025-03-31", "total_assets"] == 1000   # as first published
    assert l.loc["2025-03-31", "total_assets"] == 999    # restated later
    assert p.loc["2025-03-31", "available_date"] == pd.Timestamp("2025-05-01")
    assert p.loc["2025-12-31", "available_date"] == pd.Timestamp("2026-02-15")


def test_wrong_currency_and_forms_ignored(facts):
    extra = pd.DataFrame([fact("Revenues", 9999, "2025-01-01", "2025-03-31", "2025-05-01", unit="EUR")])
    pit, latest = build_fundamentals(pd.concat([facts, extra]), save=False)
    assert latest.set_index("period_end").loc["2025-03-31", "q_revenue"] == 100


def test_ttm_survives_a_missing_quarterly_report():
    rows = []
    # FY2025 and two 10-Qs of 2026; the Q1 2026 10-Q is missing entirely
    rows.append(fact("NetIncomeLoss", 400, "2025-01-01", "2025-12-31", "2026-02-15", "FY", "10-K"))
    rows.append(fact("NetIncomeLoss", 300, "2025-01-01", "2025-09-30", "2025-11-01", "Q3"))
    rows.append(fact("NetIncomeLoss", 90, "2025-07-01", "2025-09-30", "2025-11-01", "Q3"))
    # Q3 2026 10-Q: 9-month YTD and the prior-year 9-month comparative
    rows.append(fact("NetIncomeLoss", 360, "2026-01-01", "2026-09-30", "2026-11-01", "Q3"))
    rows.append(fact("NetIncomeLoss", 300, "2025-01-01", "2025-09-30", "2026-11-01", "Q3"))
    rows.append(fact("NetIncomeLoss", 120, "2026-07-01", "2026-09-30", "2026-11-01", "Q3"))
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    # 400 + 360 - 300
    assert q.loc["2026-09-30", "ttm_net_income"] == 460


def test_full_year_from_a_10q_does_not_replace_the_10k():
    # Comfort Systems 2026: the Q1 10-Q tagged Q1 2025 revenue with the
    # full-year 2025 dates; the 10-K's full year must stay
    rows = [fact("Revenues", 100, "2025-01-01", "2025-03-31", "2025-05-01", "Q1"),
            fact("Revenues", 220, "2025-01-01", "2025-06-30", "2025-08-01", "Q2"),
            fact("Revenues", 350, "2025-01-01", "2025-09-30", "2025-11-01", "Q3"),
            fact("Revenues", 480, "2025-01-01", "2025-12-31", "2026-02-15", "FY", "10-K"),
            fact("Revenues", 100, "2025-01-01", "2025-12-31", "2026-05-01", "Q1"),
            fact("Revenues", 150, "2026-01-01", "2026-03-31", "2026-05-01", "Q1")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert q.loc["2025-12-31", "q_revenue"] == 130
    assert q.loc["2026-03-31", "ttm_revenue"] == 530


def test_quarter_equal_to_its_full_year_is_ignored():
    # NiSource 2025 10-K: Oct-Dec revenue tagged with the year's total
    rows = [fact("Revenues", 350, "2025-01-01", "2025-09-30", "2025-11-01", "Q3"),
            fact("Revenues", 120, "2025-07-01", "2025-09-30", "2025-11-01", "Q3"),
            fact("Revenues", 480, "2025-01-01", "2025-12-31", "2026-02-15", "FY", "10-K"),
            fact("Revenues", 480, "2025-10-01", "2025-12-31", "2026-02-15", "FY", "10-K")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert q.loc["2025-12-31", "q_revenue"] == 130


def test_10q_value_for_a_period_not_its_own_is_ignored():
    # H&R Block: the Jul-Sep 2026 10-Q also tagged its loss as Jan-Mar 2026
    rows = [fact("NetIncomeLoss", 848, "2026-01-01", "2026-03-31", "2026-05-06", "Q3"),
            fact("NetIncomeLoss", 440, "2025-07-01", "2026-03-31", "2026-05-06", "Q3"),
            fact("NetIncomeLoss", -166, "2025-07-01", "2025-09-30", "2026-11-09", "Q1"),
            fact("NetIncomeLoss", -188, "2026-07-01", "2026-09-30", "2026-11-09", "Q1"),
            fact("NetIncomeLoss", -188, "2026-01-01", "2026-03-31", "2026-11-09", "Q1")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert q.loc["2026-03-31", "q_net_income"] == 848


def test_lease_income_only_beside_another_revenue_concept():
    import pandas as pd
    from scanner import fundamentals as F
    def rows(cik, concept, val, pri, end="2026-09-30"):
        return {"cik": cik, "item": "revenue", "concept": concept, "start": pd.Timestamp("2026-07-01"),
                "end": pd.Timestamp(end), "val": val, "priority": pri, "pick": "first_unless_partial",
                "filed": pd.Timestamp("2026-11-01"), "form": "10-Q", "fp": "Q3"}
    df = pd.DataFrame([
        rows(1, "RevenueFromContractWithCustomerExcludingAssessedTax", 4e6, 1),   # lessor: lease income wins
        rows(1, "OperatingLeaseLeaseIncome", 380e6, 9),
        rows(2, "OperatingLeaseLeaseIncome", 1e5, 9),                            # bank: lease income alone
        rows(3, "RevenueFromContractWithCustomerExcludingAssessedTax", 2e6, 1),  # typo: $85B one quarter
        rows(3, "OperatingLeaseLeaseIncome", 85e9, 9),
        rows(3, "OperatingLeaseLeaseIncome", 1e5, 9, end="2026-06-30"),
        rows(3, "OperatingLeaseLeaseIncome", 1e5, 9, end="2026-03-31"),
    ])
    df["pick"] = df["pick"].astype("category")
    out = F._versions(df, ["cik", "item", "start", "end"])
    got = out.set_index(["cik", "end"])
    vcol = "val"
    assert got.loc[(1, pd.Timestamp("2026-09-30")), vcol] == 380e6
    assert 2 not in out["cik"].values
    assert got.loc[(3, pd.Timestamp("2026-09-30")), vcol] == 2e6


def test_charge_sign_mix_gives_no_phantom_quarter():
    # Sonic Automotive 2025: 10-Q impairment Jan-Sep -173.8, 10-K year +173.8;
    # capex the same (10-K negative): the size counts, Q4 = 0 / positive
    rows = [fact("AssetImpairmentCharges", -173.8, "2025-01-01", "2025-09-30", "2025-11-01", "Q3"),
            fact("AssetImpairmentCharges", 173.8, "2025-01-01", "2025-12-31", "2026-02-15", "FY", "10-K"),
            fact("PaymentsToAcquirePropertyPlantAndEquipment", 112.6, "2025-01-01", "2025-09-30", "2025-11-01", "Q3"),
            fact("PaymentsToAcquirePropertyPlantAndEquipment", -149.9, "2025-01-01", "2025-12-31", "2026-02-15",
                 "FY", "10-K")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert q.loc["2025-12-31", "q_special_charges"] == pytest.approx(0)
    assert q.loc["2025-12-31", "q_capex"] == pytest.approx(37.3)
    assert q.loc["2025-12-31", "ttm_capex"] == pytest.approx(149.9)


def test_charge_scale_error_drops_both_values():
    # Insight Q1 2026: impairment Jan-Mar 1,368.7M, Jan-Jun 2.0M: one is a
    # scale error, which one is unknown -> neither is used
    rows = [fact("AssetImpairmentCharges", 1368.7e6, "2026-01-01", "2026-03-31", "2026-05-07", "Q1"),
            fact("AssetImpairmentCharges", 2.0e6, "2026-01-01", "2026-06-30", "2026-08-06", "Q2"),
            fact("AssetImpairmentCharges", 1.8e6, "2026-01-01", "2026-09-30", "2026-11-05", "Q3")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert "2026-03-31" not in q.index or pd.isna(q.loc["2026-03-31"].get("q_special_charges"))


def test_negative_derived_quarter_of_a_charge_is_dropped():
    # Middleby: the 10-K moved a 709 impairment to discontinued operations
    rows = [fact("AssetImpairmentCharges", 709, "2025-01-01", "2025-09-30", "2025-11-01", "Q3"),
            fact("AssetImpairmentCharges", 10.6, "2025-01-01", "2025-12-31", "2026-02-15", "FY", "10-K")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert "2025-12-31" not in q.index or pd.isna(q.loc["2025-12-31"].get("q_special_charges"))


def test_charge_part_far_above_its_total_is_dropped():
    # FinVolution 2025: goodwill impairment 50.4 billion inside a 50.7 million total
    rows = [fact("GoodwillImpairmentLoss", 50.411e9, "2025-01-01", "2025-12-31", "2026-04-20", "FY", "20-F"),
            fact("GoodwillAndIntangibleAssetImpairment", 50.676e6, "2025-01-01", "2025-12-31", "2026-04-20",
                 "FY", "20-F")]
    pit, latest = build_fundamentals(pd.DataFrame(rows), save=False)
    q = latest.set_index("period_end")
    assert "2025-12-31" not in q.index or pd.isna(q.loc["2025-12-31"].get("ttm_special_charges"))
