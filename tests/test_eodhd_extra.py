import pandas as pd

from scanner import eodhd_extra


def test_events_split_when_cap_hit(monkeypatch):
    calls = []

    def fake_get(path, **p):
        calls.append((p["from"], p["to"]))
        days = (pd.Timestamp(p["to"]) - pd.Timestamp(p["from"])).days + 1
        return [{"x": i} for i in range(1000 if days > 8 else 10)]
    monkeypatch.setattr(eodhd_extra.eodhd, "get", fake_get)
    rows = eodhd_extra._events("US", pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-31"))
    # every leaf window is <= 8 days and under the cap; windows cover the month without overlap
    leaves = [c for c in calls if (pd.Timestamp(c[1]) - pd.Timestamp(c[0])).days + 1 <= 8]
    assert len(rows) == 10 * len(leaves)
    assert leaves[0][0] == "2024-01-01" and leaves[-1][1] == "2024-01-31"
    for a, b in zip(leaves, leaves[1:]):
        assert pd.Timestamp(b[0]) == pd.Timestamp(a[1]) + pd.Timedelta(days=1)


def test_frame_types():
    d = eodhd_extra._frame([{"code": "A", "date": "2020-03-31", "epsActual": "1.5", "currency": "USD"}],
                           ["date"])
    assert d["epsActual"].dtype.kind == "f"
    assert str(d["currency"].dtype) == "string"
    assert d["date"].dtype == "datetime64[us]"
