import pandas as pd

from scanner import freshness as F


def _fake(monkeypatch, filings, nt=None, pit=None, yahoo=None, yahoo_ends=None):
    f = pd.DataFrame(filings, columns=["cik", "form", "filingDate", "reportDate"])
    for c in ("filingDate", "reportDate"):
        f[c] = pd.to_datetime(f[c])
    n = pd.DataFrame(nt or [], columns=["cik", "form", "filingDate", "reportDate"])
    n["filingDate"] = pd.to_datetime(n["filingDate"])
    monkeypatch.setattr(F, "_sec_periodic", lambda ciks: (f, n))
    monkeypatch.setattr(F, "_cadence_and_lag", lambda ciks: pd.DataFrame(
        pit or [], columns=["cik", "cadence", "own_lag"]).set_index("cik"))
    monkeypatch.setattr(F, "_yahoo_dates", lambda: pd.DataFrame(
        yahoo or [], columns=["ticker", "date", "reported"]).astype({"date": "datetime64[ns]"}))
    monkeypatch.setattr(F, "_yahoo_ends", lambda: pd.to_datetime(pd.Series(yahoo_ends or {}, dtype=object)))


def _snap(end):
    return pd.DataFrame({"cik": [1], "ticker": ["X"], "period_end": [pd.Timestamp(end)],
                         "available_date": [pd.Timestamp(end) + pd.Timedelta(days=35)]})


def test_ok_late_and_missing(monkeypatch):
    base = [(1, "10-K", "2026-02-20", "2025-12-31"), (1, "10-Q", "2026-08-05", "2026-06-30")]
    _fake(monkeypatch, base, pit=[(1, 91, 35)])
    as_of = pd.Timestamp("2026-10-20")
    assert F.companies(_snap("2026-06-30"), as_of)["status"].iloc[0] == "ok"
    late = F.companies(_snap("2026-06-30"), pd.Timestamp("2026-11-25")).iloc[0]
    assert late["status"] == "late_company" and late["due_date"] == pd.Timestamp("2026-11-14")
    # the 10-Q is at SEC but not in our numbers: our problem
    _fake(monkeypatch, base + [(1, "10-Q", "2026-11-05", "2026-09-30")], pit=[(1, 91, 35)])
    assert F.companies(_snap("2026-06-30"), pd.Timestamp("2026-11-10"))["status"].iloc[0] == "missing_ours"
    # SEC report date = filing date (bad metadata) is ignored
    _fake(monkeypatch, base + [(1, "10-Q", "2026-11-05", "2026-11-05")], pit=[(1, 91, 35)])
    assert F.companies(_snap("2026-06-30"), pd.Timestamp("2026-11-10"))["status"].iloc[0] == "ok"


def test_foreign_trading_update_is_not_a_report(monkeypatch):
    # half-year reporter (20-F, no 10-Q): a 6-K for Q3 is a trading update
    f = [(1, "20-F", "2026-03-01", "2025-12-31"), (1, "6-K", "2026-08-01", "2026-06-30"),
         (1, "6-K", "2026-10-25", "2026-09-30")]
    _fake(monkeypatch, f, pit=[(1, 182, 40)])
    r = F.companies(_snap("2026-06-30"), pd.Timestamp("2026-11-10")).iloc[0]
    assert r["foreign"] and r["cadence_months"] == 6 and r["status"] == "ok"


def test_successor_split_is_a_new_entity():
    import pandas as pd
    from scanner.fundamentals import successor_starts
    f = pd.DataFrame({"cik": [1, 1, 1, 2, 2], "kind": ["flow"] * 5,
                      "start": pd.to_datetime(["2026-04-01", "2026-07-01", "2026-08-07", "2026-04-01", "2026-07-01"]),
                      "end": pd.to_datetime(["2026-06-30", "2026-08-06", "2026-09-30", "2026-06-30", "2026-09-30"])})
    s = successor_starts(f)
    assert s["cik"].tolist() == [1] and s["successor_start"].iloc[0] == pd.Timestamp("2026-08-07")


def test_yahoo_has_the_next_period_and_we_do_not(monkeypatch):
    # Wise: half-year reporter, H1 to Sep published in November (Yahoo has
    # it), no 6-K numbers: results_out for 60 days, then our gap
    base = [(1, "20-F", "2026-06-25", "2026-03-31")]
    _fake(monkeypatch, base, pit=[(1, 182, 451)], yahoo_ends={"X": "2026-09-30"})
    r = F.companies(_snap("2026-03-31"), pd.Timestamp("2026-11-20")).iloc[0]
    assert r["status"] == "results_out" and pd.isna(r["own_lag"])   # 451-day "lag" ignored
    assert r["expected_date"] <= r["due_date"]
    assert F.companies(_snap("2026-03-31"), pd.Timestamp("2026-12-16"))["status"].iloc[0] == "missing_ours"
