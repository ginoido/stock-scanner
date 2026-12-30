import numpy as np
import pandas as pd
import pytest

from scanner import econ_calendar as E


def test_num():
    assert E.num("3.65M") == 3.65e6
    assert E.num("1,720K") == 1.72e6
    assert E.num("0.4%") == 0.4
    assert E.num("-0.1%") == -0.1
    assert np.isnan(E.num("&nbsp;")) and np.isnan(E.num(" "))


def test_match_rows_factor_and_pair():
    t = pd.Timestamp("2026-12-15 13:30")
    n = pd.DataFrame({"date": [t, t], "name": ["PPI", "PPI"], "pct": [True, True],
                      "actual": [5.7, -0.1], "consensus": [5.9, -0.1], "previous": [6.3, 0.1]})
    e = pd.DataFrame({"date": [t, t], "series": ["PPI (yoy)", "PPI (mom)"], "actual": [5.7, -0.1],
                      "previous": [6.3, 0.1], "estimate": [5.9, -0.1]})
    m = E.match_rows(n, e)
    got = dict(zip(m["actual"], m["series"]))
    assert got == {5.7: "PPI (yoy)", -0.1: "PPI (mom)"}
    n2 = pd.DataFrame({"date": [t], "name": ["Claims"], "pct": [False], "actual": [181e3],
                       "consensus": [192e3], "previous": [191e3]})
    e2 = pd.DataFrame({"date": [t], "series": ["Initial Jobless Claims"], "actual": [181.0],
                       "previous": [191.0], "estimate": [192.0]})
    m2 = E.match_rows(n2, e2)
    assert len(m2) == 1 and m2["factor"].iloc[0] == 1e-3


def test_nasdaq_down_fails_fast_but_other_sources_run(monkeypatch):
    calls, ran = [], []

    class Session:
        def get(self, *a, **k):
            calls.append(1)
            raise E.requests.exceptions.ReadTimeout("no answer")

    monkeypatch.setattr(E.requests, "Session", Session)
    from scanner import econ_others, econ_schedule
    monkeypatch.setattr(E, "ff", lambda: ran.append("ff"))
    monkeypatch.setattr(E, "yahoo", lambda *a: ran.append("yahoo"))
    monkeypatch.setattr(econ_schedule, "run", lambda a: ran.append("fred"))
    monkeypatch.setattr(econ_others, "run", lambda: ran.append("fed"))
    monkeypatch.setattr(E, "build", lambda: ran.append("build"))
    with pytest.raises(RuntimeError, match="does not answer"):
        E.run("all")
    assert len(calls) == 1
    assert ran == ["ff", "yahoo", "fred", "fed", "build"]


def test_level_and_percent_of_one_name_are_kept_apart():
    e = pd.DataFrame({"type": ["New Home Sales"] * 3 + ["CPI"], "comparison": [None, None, "mom", None],
                      "unit": [None, None, "%", None], "scale": [None, "M", None, None], "actual": [-13.7, 0.68, -0.6, 330.0]})
    assert E._drop_mixed(e).actual.tolist() == [0.68, -0.6, 330.0]
    m = E.MIXED_MAP.set_index(["name", "pct"])
    assert m.at[("New Home Sales", False), "series"] == "New Home Sales"
    assert m.at[("New Home Sales", False), "factor"] == 1e-6
    assert m.at[("New Home Sales", True), "series"] == "New Home Sales (mom)"


def test_previous_moves_to_the_last_result_only_when_it_was_the_one_before():
    e = pd.DataFrame({"type": "X", "comparison": None,
                      "date": pd.to_datetime(["2026-11-05 15:00", "2026-12-05 15:00", "2027-01-05 15:00", "2027-02-05 15:00"]),
                      "actual": [55.7, 56.4, np.nan, np.nan], "previous": [55.0, 55.7, 55.7, 56.9]})
    assert E._fresh_previous(e).previous.tolist() == [55.0, 55.7, 56.4, 56.9]
