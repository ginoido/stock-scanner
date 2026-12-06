import numpy as np
import pandas as pd

from scanner import decision


def _row(**kw):
    r = {"fair_value_low": 80.0, "fair_value_base": 100.0, "fair_value_high": 130.0, "market_cap": 60.0,
         "sub_industry": "software", "business_type": "great", "moat_score": 2, "warnings": "",
         "red_flag_count": 0, "leverage_driven": False, "history_years": 10.0, "stress_fail": False,
         "dcf_margin_norm": 0.2, "life_stage": 4.0, "altman_z2": 5.0}
    r.update(kw)
    return pd.DataFrame([r])


def test_weighted_value_and_grade():
    out = decision.run(_row(), set()).iloc[0]
    assert abs(out["fair_value_weighted"] - (0.25 * 80 + 0.5 * 100 + 0.25 * 130)) < 1e-9
    assert out["certainty_grade"] == "A"            # width 0.5 -> -0 (not above 0.5)
    assert out["decision"] == "cheap"               # 60 <= 102.5 x 0.75


def test_never_lose_money_blocks_cheap_below_grade_a():
    # grade B (gruesome -20) and the bad case loses > 40% of the price
    out = decision.run(_row(business_type="gruesome", fair_value_low=25.0, market_cap=50.0), set()).iloc[0]
    assert out["certainty_grade"] == "B"
    assert out["decision"] == "fair"
    assert "bad case" in out["decision_reason"]


def test_expensive_needs_price_above_good_case():
    out = decision.run(_row(market_cap=200.0), set()).iloc[0]
    assert out["decision"] == "expensive"           # 200 >= 102.5 x 1.5 and > 130
    d = decision.run(_row(market_cap=200.0, red_flag_count=7), set()).iloc[0]
    assert d["certainty_grade"] == "D" and d["decision"] == "too_hard"


def test_reverse_solver_finds_the_input():
    from scanner import checks
    # f(g) = 100 (1+g)^3 on [-0.5, 1]: from 12.5 to 800
    target = pd.Series([50.0, 900.0, 5.0])
    x, note = checks._solve(lambda g: 100 * (1 + g) ** 3, target, -0.5, 1.0)
    assert abs(100 * (1 + x.iloc[0]) ** 3 - 50) < 1e-3
    assert np.isnan(x.iloc[1]) and note.iloc[1] == "above_range"
    assert np.isnan(x.iloc[2]) and note.iloc[2] == "below_range"


def test_reit_gets_no_cheap_call():
    out = decision.run(_row(sub_industry="reit", sector_kind="reit_equity"), set()).iloc[0]
    assert out["decision"] == "fair" and not out["actionable"]
    assert "REIT" in out["decision_reason"]
