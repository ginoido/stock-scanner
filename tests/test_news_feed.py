import pandas as pd

from scanner import news_feed as nf
from scanner import news_impact as ni

ni_weights = ni.Weights
COLS = ["scope", "speaker", "sp_type", "kind", "level", "target", "n", "repeats", "status", "power"]


def _row(**kw):
    base = dict(id="1", source="rss", who_hint="press", title="", text="", link="", time=pd.Timestamp("2026-12-01"),
                time_known=True)
    base.update(kw)
    return base


def test_kind_order():
    assert nf._kind("Pentagon reportedly weighs new chip order") == "rumor"
    assert nf._kind("Trump signs executive order on drones") == "action"
    assert nf._kind("Treasury plans new tariffs") == "plan_or_threat"
    assert nf._kind("Why chips look expensive") == "opinion"


def test_who_search_needs_named_official():
    r = pd.Series(_row(source="gnews", who_hint="official", title="Analysts see oil rising"))
    assert nf._who(r) == "press"
    r = pd.Series(_row(source="gnews", who_hint="official", title="Bessent says tariffs stay"))
    assert nf._who(r) == "official"
    r = pd.Series(_row(source="wh_actions", who_hint="official", title="Fact sheet"))
    assert nf._who(r) == "official"


def test_noise_and_importance(monkeypatch):
    monkeypatch.setattr(nf.store, "save_table", lambda *a, **k: None)
    monkeypatch.setattr(nf.store, "load_table", lambda *a, **k: pd.DataFrame({"ticker": ["AAPL"]}))
    monkeypatch.setattr(ni, "Weights", lambda: ni_weights(pd.DataFrame(columns=COLS)))
    f = pd.DataFrame([
        _row(id="a", source="wh_actions", who_hint="official",
             title="President signs executive order to boost nuclear reactors and uranium"),
        _row(id="b", source="truth", who_hint="official",
             title="Complete and Total Endorsement for a great candidate, strong on oil and nuclear"),
        _row(id="c", source="rss", who_hint="company", title="Company signs nuclear reactor deal with utility"),
    ])
    c = nf.classify(f).set_index("id")
    assert c.loc["a", "breadth"] == "sector" and c.loc["a", "importance"] == "high"
    assert c.loc["b", "breadth"] == "other" and c.loc["b", "sectors"] == ""
    assert "direction" not in c            # the word-count arrow is gone
    assert c.loc["a", "speaker"] == "טראמפ"
    assert c.loc["c", "importance"] != "high"  # a company item is capped at medium


def test_site_name_is_not_the_subject():
    r = pd.Series(_row(source="gnews", title="Neuralink implant awaits approval - CEO Economy", text="source: CEO Economy"))
    assert nf._headline(r) == "Neuralink implant awaits approval"
    r = pd.Series(_row(source="youtube", title="Trump on Iran [Bloomberg Television]"))
    assert nf._headline(r) == "Trump on Iran"


def test_page4_commentary_ticker_and_product_approval(monkeypatch):
    monkeypatch.setattr(nf.store, "save_table", lambda *a, **k: None)
    monkeypatch.setattr(nf.store, "load_table", lambda *a, **k: pd.DataFrame({"ticker": ["AAPL", "EOLS"]}))
    monkeypatch.setattr(ni, "Weights", lambda: ni_weights(pd.DataFrame(columns=COLS)))
    g = dict(source="gnews", who_hint="official")
    c = nf.classify(pd.DataFrame([
        _row(id="q", title="Will Trump put new tariffs on Mexico? None announced yet", **g),
        _row(id="t", title="Evolus (NASDAQ:EOLS) jumped on the Nasdaq Composite: FDA approved its filler", **g),
        _row(id="p", title="FDA approves new carotid stent, stocks rise", **g),
        _row(id="m", title="Trump imposes 100% tariff on coal imports, stocks fall", **g),
        _row(id="o", source="wh_statements", who_hint="official", title="What President Trump signed today: tariffs on steel"),
    ])).set_index("id")
    assert (c.loc["q", "who"], c.loc["q", "kind"], c.loc["q", "importance"]) == ("press", "opinion", "low")
    assert c.loc["t", "breadth"] == "company" and c.loc["t", "companies"] == "EOLS"
    assert c.loc["p", "breadth"] == "company" and c.loc["p", "importance"] == "medium"
    assert c.loc["m", "importance"] == "high"                 # a real act stays high
    assert c.loc["o", "who"] == "official"                    # an official page is never commentary


def test_same_story_one_line_but_two_approvals_stay_two():
    from scanner import news_page as np_
    t = ["FDA approves InspireMD CGuard stent for carotid artery stenting - A", "InspireMD wins FDA approval for its CGuard carotid stent system - B",
         "Morcellator Container System Gets FDA Approval - C", "Trump plans executive order to ban remittances to Somalia - D",
         "Trump seeks to ban remittances from US to Somalia - E"]
    c = pd.DataFrame({"id": list("abcde"), "title": t, "link": "", "source": "gnews", "importance": "medium", "points": 7,
                      "time": pd.date_range("2026-12-29", periods=5, freq="h")})
    assert sorted(len(m) + 1 for m in np_._stories(c).more) == [1, 2, 2]


def test_medium_list_keeps_only_what_touches_a_stock():
    from scanner import news_page as np_
    m = pd.DataFrame({"breadth": ["other", "sector", "company", "company"], "companies": ["", "", "AAPL", ""], "sectors": "",
                      "points": 7, "more": [[]] * 4, "time": pd.Timestamp("2026-12-29")})
    a, b = np_._split_medium(m)
    assert list(a.index) == [1, 2] and list(b.index) == [0, 3]
    assert len(np_._split_medium(m, 1)[0]) == 1
