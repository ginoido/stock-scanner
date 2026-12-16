import numpy as np
import pandas as pd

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
