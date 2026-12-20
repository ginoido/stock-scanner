import pandas as pd

from scanner import statements_history as sh


def test_tag_needs_enough_matches():
    st = pd.DataFrame({
        "source": ["truth", "presdocs", "presdocs"],
        "speaker": ["trump", "biden", "biden"],
        "day": pd.to_datetime(["2025-03-03"] * 3),
        "exact": [True, False, False],
        "text": ["We will put tariffs on STEEL now",
                 "steel steel steel workers",
                 "one mention of steel only"],
        "title": ["a", "b", "c"],
    })
    t = sh.tag(st)
    steel = t[t["sector"] == "steel"]
    assert sorted(steel["title"]) == ["a", "b"]


def test_ai_word_is_case_sensitive():
    st = pd.DataFrame({"source": ["truth", "truth"], "speaker": ["trump"] * 2,
                       "day": pd.to_datetime(["2025-03-03"] * 2), "exact": [True, True],
                       "text": ["Big news on AI today", "said again and again"], "title": ["x", "y"]})
    t = sh.tag(st)
    assert list(t.loc[t["sector"] == "ai", "title"]) == ["x"]


def test_window_sums():
    days = pd.bdate_range("2025-01-01", periods=10)
    abn = pd.DataFrame({"E": [0.01] * 10}, index=days)
    s = sh._window_sums(abn, {"d0": (0, 0), "d1_5": (1, 5)})
    assert abs(s["d0"].iloc[0, 0] - 0.01) < 1e-12
    assert abs(s["d1_5"].iloc[0, 0] - 0.05) < 1e-12
