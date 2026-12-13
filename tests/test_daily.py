from datetime import date

import pandas as pd

from scanner import daily


def _prices(ticker, closes, adj=None, start="2026-11-02"):
    d = pd.bdate_range(start, periods=len(closes))
    return pd.DataFrame({"date": d, "ticker": ticker, "close": closes,
                         "adj_close": adj if adj is not None else closes})


def test_merge_appends_new_days():
    old = _prices("A", [10, 11, 12])
    new = _prices("A", [11, 12, 13, 14], start="2026-11-03")
    merged, full = daily.merge_prices(old, new)
    assert full == []
    assert merged.sort_values("date")["close"].tolist() == [10, 11, 12, 13, 14]


def test_dividend_rescales_old_adjusted_closes():
    old = _prices("A", [10, 10, 10], adj=[9.0, 9.0, 9.0])
    # Yahoo now reports adjusted closes 1% lower for the same days
    new = _prices("A", [10, 10, 10], adj=[8.91, 8.91, 8.91], start="2026-11-03")
    merged, full = daily.merge_prices(old, new)
    first = merged.sort_values("date").iloc[0]
    assert full == []
    assert abs(first["adj_close"] - 8.91) < 1e-9
    assert first["close"] == 10


def test_split_or_new_ticker_needs_full_history():
    old = _prices("A", [100, 100, 100])
    new = pd.concat([_prices("A", [50, 50, 50], start="2026-11-03"),   # 2-for-1 split
                     _prices("NEW", [5, 6])])
    merged, full = daily.merge_prices(old, new)
    assert full == ["A", "NEW"] or sorted(full) == ["A", "NEW"]
    assert "A" not in set(merged["ticker"])     # replaced by the full download


def test_daily_index_parsing(monkeypatch):
    text = """Form Type   Company Name                                                  CIK
---------------------------------------------------------------------------------------------
10-Q             APPLE INC                                                     320193      20261130    edgar/data/320193/0000320193-26-000100.txt
1-A POS          Greene Concepts, Inc                                          1585380     20261130    edgar/data/1585380/0001683168-26-009172.txt
SC 13G/A         SOME  FUND  LP                                                99999       20261130    edgar/data/99999/0000099999-26-000001.txt
"""

    class R:
        status_code = 200

        def __init__(self, t):
            self.text = t

    class C:
        def get(self, url):
            return R(text)

    monkeypatch.setattr(daily, "client", lambda: C())
    d = date(2026, 11, 30)
    assert daily.ciks_with_filings(d, d, {"10-Q"}) == {320193}
    assert daily.ciks_with_filings(d, d) == {320193, 1585380, 99999}


def test_yahoo_groups_cover_list_in_a_week(monkeypatch):
    monkeypatch.setattr(daily.store, "has_table", lambda n: False)
    tickers = [f"T{i}" for i in range(500)]
    seen = set()
    for day in range(30, 35):            # Mon 2026-11-30 .. Fri 2026-12-04
        d = date(2026, 11, 30) if day == 30 else date(2026, 12, day - 30)
        due = daily.yahoo_due(tickers, set(), d)
        assert 60 < len(due) < 140
        seen |= set(due)
    assert seen == set(tickers)
    assert "T7" in daily.yahoo_due(tickers, {"T7"}, date(2026, 11, 30))


def test_mark_done_keeps_what_the_step_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, "STATE_FILE", tmp_path / "state.json")
    daily.mark_done("claude", spent={"2026-12": 0.5}, interim_runs=["a"])
    daily.mark_done("claude")   # the daily loop marks the step done afterwards
    c = daily.load_state()["claude"]
    assert c["spent"] == {"2026-12": 0.5} and c["interim_runs"] == ["a"] and "at" in c
