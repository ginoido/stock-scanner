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


def test_yahoo_needs_a_fitting_previous():
    h = pd.DataFrame({"day": pd.to_datetime(["2026-10-01", "2026-11-02", "2026-12-01"]), "actual": [54.0, 55.5, 55.4]})
    assert A._consistent(55.4, h, T("2027-01-05"))
    assert not A._consistent(12.0, h, T("2027-01-05"))       # another measure or unit
    assert not A._consistent(np.nan, h, T("2027-01-05"))


def test_yahoo_fills_only_what_is_missing(monkeypatch, tmp_path):
    chk = tmp_path / "y.csv"
    pd.DataFrame({"name": ["A", "B"], "use": [True, False]}).to_csv(chk, index=False)
    monkeypatch.setattr(A, "YAHOO_CHECK", chk)
    days = pd.to_datetime(["2026-10-01", "2026-11-02", "2026-12-01", "2027-01-05"])
    monkeypatch.setattr(A, "yahoo_rows", lambda: pd.DataFrame({
        "name": ["A", "A", "B"], "series": ["X", "X", "Y"], "day": [days[2], days[3], days[3]],
        "actual": [99.0, 56.0, 7.0], "previous": [55.5, 55.4, 1.0]}))
    e = pd.DataFrame({"type": ["X"] * 4 + ["Y"], "comparison": None, "source": "n",
                      "date": [*(days + pd.Timedelta(hours=15)), days[3]], "actual": [54.0, 55.5, 55.4, np.nan, np.nan]})
    assert A._fill_yahoo(e, T("2027-01-06")) == {("X", days[3]): 56.0}
    assert e.actual[:4].tolist() == [54.0, 55.5, 55.4, 56.0] and np.isnan(e.actual[4])


def test_fed_decision_is_the_target_of_the_next_day():
    v = _v([("2026-12-09", 4.0, "2026-12-09", "2200-01-01"), ("2026-12-10", 4.25, "2026-12-10", "2200-01-01")])
    assert A.value_on(v, T("2026-12-09"), "next_day") == 4.25
