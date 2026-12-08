import pandas as pd

from scanner import news_themes as nt


def _rows(n_cur, n_base, sector="Energy"):
    asof = pd.Timestamp("2026-06-30")
    rows = []
    for i in range(n_base):
        rows.append(dict(link=f"b{i}", ticker=f"T{i % 5}", sector=sector, weight=1.0, senior=False, polarity=0.5,
                         day=asof - pd.Timedelta(days=10 + i % 80), title="x", domain="d"))
    for i in range(n_cur):
        rows.append(dict(link=f"c{i}", ticker=f"T{i % 5}", sector=sector, weight=1.0, senior=i == 0, polarity=0.9,
                         day=asof - pd.Timedelta(days=i % 6), title="x", domain="d"))
    return pd.DataFrame(rows), asof


def test_terms_drop_stopwords_and_keep_pairs():
    t = nt._terms("Nvidia CEO faces Senate hearing on export controls")
    assert "export controls" in t and "the" not in t and "senate hearing" in t


def test_stock_score_rises_with_unusual_news(monkeypatch):
    a, asof = _rows(30, 26)
    a.loc[a.link.str.startswith("c") & (a.ticker == "T0"), "weight"] = 5.0
    monkeypatch.setattr(nt, "_universe", lambda: pd.DataFrame(
        {"ticker": [f"T{i}" for i in range(5)], "sector": "Energy"}))
    s = nt.stock_scores(a, asof).set_index("ticker")
    assert s.loc["T0", "news_score"] == 100
    assert s.loc["T0", "news_rise"] > 0 and s.loc["T0", "senior_7d"] == 1
