import numpy as np
import pandas as pd
import pytest

from scanner import econ_actuals as A

T = pd.Timestamp


def _v(rows):
    return pd.DataFrame([dict(date=T(d), value=v, start=T(a), end=T(b)) for d, v, a, b in rows])


# October first 102, revised to 101 when November came out
V = _v([("2026-09-01", 100, "2026-10-10", "2200-01-01"),
        ("2026-10-01", 102, "2026-11-10", "2026-12-09"),
        ("2026-10-01", 101, "2026-12-10", "2200-01-01"),
        ("2026-11-01", 103, "2026-12-10", "2200-01-01")])


def test_value_as_published_on_the_day():
    assert A.value_on(V, T("2026-11-10"), "diff") == 2          # not the later revision
    assert A.value_on(V, T("2026-12-10"), "diff") == 2          # 103 - 101
    assert A.value_on(V, T("2026-12-10"), "level") == 103
    assert A.value_on(V, T("2026-12-10"), "pct") == pytest.approx(100 * (103 / 101 - 1))


def test_nothing_new_that_day_or_a_skipped_month_gives_no_number():
    assert np.isnan(A.value_on(V, T("2026-12-11"), "level"))
    gap = _v([("2026-08-01", 100, "2026-09-10", "2200-01-01"), ("2026-10-01", 103, "2026-11-10", "2200-01-01")])
    assert np.isnan(A.value_on(gap, T("2026-11-10"), "pct"))


def test_backlog_day():
    v = _v([("2026-10-01", 1, "2026-12-10", "2200-01-01"), ("2026-11-01", 2, "2026-12-10", "2200-01-01")])
    assert A.backlog(v, T("2026-12-10")) and not A.backlog(V, T("2026-12-10"))


def test_fill_keeps_existing_and_remembers(monkeypatch, tmp_path):
    chk = tmp_path / "c.csv"
    pd.DataFrame({"series": ["Non Farm Payrolls"], "use": [True]}).to_csv(chk, index=False)
    monkeypatch.setattr(A, "CHECK_PATH", chk)
    monkeypatch.setattr(A, "_key", lambda: "k")
    monkeypatch.setattr(A, "PAUSE", 0)
    monkeypatch.setattr(A, "vintages", lambda *a: V)
    saved = {}
    monkeypatch.setattr(A.store, "has_table", lambda n: n in saved)
    monkeypatch.setattr(A.store, "load_table", lambda n, **k: saved[n])
    monkeypatch.setattr(A.store, "save_table", lambda d, n: saved.__setitem__(n, d))
    e = pd.DataFrame({"type": "Non Farm Payrolls", "comparison": None, "source": ["x", "x", "x"],
                      "date": pd.to_datetime(["2026-11-10 13:30", "2026-12-10 13:30", "2027-01-10 13:30"]),
                      "actual": [7.0, np.nan, np.nan]})
    out = A.fill(e, today=T("2026-12-12"))
    assert out.actual[:2].tolist() == [7.0, 2.0] and np.isnan(out.actual[2])
    assert out.source.tolist() == ["x", "x+fred-actual", "x"]
    # months later the number is still there, without asking FRED again
    monkeypatch.setattr(A, "vintages", lambda *a: pytest.fail("asked again"))
    assert A.fill(e, today=T("2027-05-01")).actual[1] == 2.0


def test_unchanged_revision_needs_the_companion():
    gdp = _v([("2026-07-01", 4.3, "2026-11-25", "2200-01-01")])
    nominal = _v([("2026-07-01", 100, "2026-11-25", "2026-12-22"), ("2026-07-01", 101, "2026-12-23", "2200-01-01")])
    assert np.isnan(A.value_on(gdp, T("2026-12-23"), "level"))
    assert A.value_on(gdp, T("2026-12-23"), "level", nominal) == 4.3
    assert np.isnan(A.value_on(gdp, T("2026-12-22"), "level", nominal))
