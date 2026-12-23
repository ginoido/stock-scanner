import numpy as np
import pandas as pd

from scanner import news_impact as ni
from scanner import news_page as npg
from scanner import statement_impact as si


def _events(n_early, big_early, n_late, big_late):
    z = [3.0] * big_early + [0.1] * (n_early - big_early) + [3.0] * big_late + [0.1] * (n_late - big_late)
    d = list(pd.date_range("2022-01-03", periods=n_early)) + list(pd.date_range("2025-01-03", periods=n_late))
    x = pd.DataFrame({"z0": z, "zm1": 0.0, "day0": d})
    for k in range(si.PLACEBO_N):
        x[f"zp{k}"] = [2.5 if i % 20 == 0 else 0.5 for i in range(len(x))]     # 5% ordinary big days
    return x


def test_power_needs_both_periods_and_is_shrunk():
    r = ni._power(_events(100, 20, 100, 20))
    assert r["repeats"] and 1.5 < r["power"] < r["lift"]
    assert ni._power(_events(100, 5, 100, 35))["power"] == 1.0          # one period only
    r = ni._power(_events(2, 1, 60, 15))
    assert r["status"] == "one_period" and r["power"] == 1.0            # too few cases before 2024
    assert ni._power(_events(12, 1, 12, 1))["power"] == 1.0             # could be chance


def test_same_day_counts_once():
    x = pd.DataFrame({"time": pd.to_datetime(["2025-01-02 10:00", "2025-01-02 12:00"]), "level": "sector",
                      "target": "chips", "day0": pd.Timestamp("2025-01-02"), "speaker": ["trump", "musk"]})
    assert len(ni._days(x, ["level"])) == 1


def _w():
    base = dict(speaker="", sp_type="", kind="", level="sector", n=200, status="repeats", repeats=True)
    return ni.Weights(pd.DataFrame([
        base | dict(scope="subject", target="steel", power=1.3),
        base | dict(scope="speaker_subject", speaker="trump", target="steel", power=1.7),
        base | dict(scope="subject", target="chips", power=1.0, status="no_effect", repeats=False)]))


def test_lookup_order_and_points():
    w = _w()
    assert w.score(["trump"], "official", ["steel"], [], False, False)[:2] == (1.7, "speaker_subject")
    assert w.score(["musk"], "person", ["steel"], [], False, False)[:2] == (1.3, "subject")
    p, basis, n, _ = w.score([], "official", ["chips"], [], False, False)
    assert ni.adjust(p, basis, n) == -1
    assert np.isnan(w.score([], "press", ["steel"], [], False, False)[0])   # only tested kinds of speakers
    assert (ni.adjust(1.7, "", 9), ni.adjust(1.3, "", 9), ni.adjust(np.nan, "", 0)) == (2, 1, 0)


def _close(jump=1.05, split=False):
    rng = np.random.default_rng(1)
    d = pd.bdate_range("2025-01-01", periods=200)
    c = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.01, (200, 4)), axis=0)), index=d, columns=["SPY", "A", "B", "C"])
    c.loc[d[-1], "A"] = c["A"].iloc[-2] * jump
    return c


def _t(day, level="company", members=("A",), date_only=False):
    return pd.DataFrame([{"id": "1", "level": level, "target": "x", "members": list(members),
                          "time": day + pd.Timedelta(hours=15), "date_only": date_only}])


def test_outcome_measured_only_after_the_close():
    c = _close()
    r = ni.measure_targets(_t(c.index[-1]), c)
    assert len(r) == 1 and r.big.iloc[0] and r.move.iloc[0] > 0.02
    assert ni.measure_targets(_t(c.index[-1]), c.iloc[:-1]).empty           # no close yet
    assert ni.measure_targets(_t(c.index[-1], date_only=True), c).empty     # needs the next day too
    ny = pd.Timestamp("2026-12-22 20:00", tz="UTC")                          # 15:00 New York
    assert ni._closed_until(ny) == pd.Timestamp("2026-12-21")
    assert ni._closed_until(ny + pd.Timedelta(hours=2)) == pd.Timestamp("2026-12-22")


def test_split_error_does_not_count():
    c = _close(jump=17)
    assert ni.measure_targets(_t(c.index[-1]), c).empty
    r = ni.measure_targets(_t(c.index[-1], "niche", ("A", "B", "C")), c)
    assert r.move.iloc[0] < 0.2


def test_supply_chain_file():
    c = ni.chains()
    known = set(si._sector_table().sector)
    assert set(c.sector) == known
    assert not c.duplicated(["sector", "link"]).any()
    assert c.tickers.str.fullmatch(r"[A-Z]+(-[A-Z])?(;[A-Z]+(-[A-Z])?)*").all()


def test_threat_words():
    assert ni.THREAT.search("Trump threatens 100% tariffs on chips")
    assert not ni.THREAT.search("Trump praises steel workers")


def test_same_story_is_one_line():
    t = pd.Timestamp("2026-12-20")
    c = pd.DataFrame([dict(id=str(i), title=x, link="", time=t + pd.Timedelta(hours=i), importance="high") for i, x in enumerate([
        "US FDA approves Gilead's blood cancer cell therapy - Reuters", "US FDA approves Gilead's blood cancer cell therapy - STAT",
        "Trump imposes tariff on anthracite coal imports - AP"])])
    r = npg._stories(c)
    assert len(r) == 2 and r.set_index("id").loc["0", "more"][0][0].endswith("STAT")
