import pandas as pd

from scanner import sec_themes


def test_build_marks_rising(monkeypatch):
    saved = {}
    rows = []
    # 2 companies a month during 2015, then 12 new companies in 2016-03
    for m in pd.period_range("2015-01", "2016-02", freq="M"):
        rows += [{"theme": "x", "month": str(m), "cik": c, "adsh": f"{m}-{c}"} for c in (1, 2)]
    rows += [{"theme": "x", "month": "2016-03", "cik": c, "adsh": f"a{c}"} for c in range(10, 22)]
    hits = pd.DataFrame(rows)
    counts = hits.groupby(["theme", "month"]).size().rename("total").reset_index()
    counts["capped"] = False
    tables = {"sec_theme_hits": hits, "sec_theme_counts": counts}
    monkeypatch.setattr(sec_themes.store, "load_table", lambda n: tables[n].copy())
    monkeypatch.setattr(sec_themes.store, "save_table", lambda d, n: saved.__setitem__(n, d))
    monkeypatch.setattr(sec_themes, "months", lambda start=sec_themes.START: list(
        pd.period_range("2015-01", "2016-04", freq="M")))
    d = sec_themes.build().set_index("month")
    assert not d.loc["2015-12", "rising"]            # no year before yet
    assert not d.loc["2016-02", "rising"]            # 2 vs 2 companies
    r = d.loc["2016-03"]
    assert r.cos_3m == 14 and r.cos_3m_prev == 2     # 12 new + the 2 old
    assert r.rising and r.new_3m == 12


def test_theme_industries_by_lift():
    u = pd.DataFrame({"cik": range(40), "sic": [3674] * 10 + [6021] * 30})
    writers = {0, 1, 2, 3, 30}            # 4 of 10 chip makers, 1 of 30 banks
    assert sec_themes.theme_industries(writers, u) == [3674]
    assert sec_themes.theme_industries({0, 1}, u) == []   # too few writers
