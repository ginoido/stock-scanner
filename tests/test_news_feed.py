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
