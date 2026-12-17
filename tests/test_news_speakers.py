import pandas as pd

from scanner import news_speakers as ns


def test_codes_and_day0():
    assert ns._codes("NVDA.US,BRK.B.US,XYZ.LSE,FOO.US", {"NVDA", "BRK-B"}) == ["NVDA", "BRK-B"]
    days = pd.DatetimeIndex(["2026-12-14", "2026-12-15", "2026-12-16"])
    ts = pd.Series(pd.to_datetime(["2026-12-14 15:00", "2026-12-14 22:00", "2026-12-12 10:00"]))
    d = ns._day0(ts, days)   # UTC: 10:00 NY -> same day; 17:00 NY -> next day; Saturday -> Monday
    assert list(d) == [pd.Timestamp("2026-12-14"), pd.Timestamp("2026-12-15"), pd.Timestamp("2026-12-14")]
