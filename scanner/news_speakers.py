"""Statements by influential people and institutions (page 4, user
2026-12-17): when Trump, the White House, the Pentagon, Musk, Jensen Huang
... say something about a company or a sector, what happens to the stocks,
and does the move go on after the first day?

Test on the past (free, EODHD articles 2021+ already stored):
  1. Articles whose TITLE names a speaker (`SPEAKERS`) and that are tagged
     with 1-5 stocks of our universe (focused on companies, not market wraps).
  2. An event = the first such article on a stock by that speaker in 30 days.
     Day 0 = the first trading day at or after the article (after 16:00 New
     York -> next day). Abnormal return = stock minus SPY.
  3. Continuation = sign(day 0) x the abnormal return of days 1-5, 6-20,
     21-60: > 0 means the move went on after day 0 (a daily system could
     still catch it), < 0 means it reversed.
  4. The user's idea: after a statement on a sector, do the CHEAP / FAIR
     stocks of that sector (our valuation at that time, bt_returns) beat the
     month's median stock over 6 / 12 months, more than cheap / fair stocks
     in general that month?
Baseline for 2-3: the same numbers for ordinary articles (no speaker) with
the same filters.

Tables: news_speaker_articles, news_speaker_events; report
data/raw/checks/news_speakers_test.json.
python -m scanner news-speakers [extract|test|all]
"""
from __future__ import annotations

import glob
import json
import logging
import re

import numpy as np
import pandas as pd

from . import store
from .settings import CLEAN_DIR

log = logging.getLogger(__name__)

# key: (Hebrew name, kind, title regex, the speaker's own tickers)
SPEAKERS = {
    "trump": ("טראמפ", "official", r"\bTrump\b", []),
    "biden": ("ביידן", "official", r"\bBiden\b", []),
    "white_house": ("הבית הלבן", "official", r"White House", []),
    "pentagon": ("הפנטגון", "official",
                 r"Pentagon|Department of Defense|Defense Department|Department of War|War Department|Hegseth", []),
    "commerce": ("משרד המסחר", "official", r"Commerce Department|Department of Commerce|Lutnick|Raimondo", []),
    "treasury": ("האוצר", "official", r"Bessent|Treasury Secretary|Yellen", []),
    "energy_dept": ("משרד האנרגיה", "official",
                    r"Energy Department|Department of Energy|Energy Secretary|Chris Wright", []),
    "hhs": ("משרד הבריאות", "official", r"\bHHS\b|RFK|Kennedy Jr|Health Secretary", []),
    "musk": ("מאסק", "person", r"\bMusk\b", ["TSLA"]),
    "huang": ("ג'נסן הואנג", "person", r"Jensen Huang|Nvidia CEO|Nvidia's Huang", ["NVDA"]),
    "altman": ("סם אלטמן", "person", r"\bAltman\b", []),
    "zuckerberg": ("צוקרברג", "person", r"Zuckerberg", ["META"]),
    "bezos": ("בזוס", "person", r"\bBezos\b", ["AMZN"]),
    "nadella": ("נאדלה", "person", r"Nadella", ["MSFT"]),
    "pichai": ("פיצ'אי", "person", r"Pichai", ["GOOGL", "GOOG"]),
    "lisa_su": ("ליסה סו", "person", r"Lisa Su", ["AMD"]),
    "buffett": ("באפט", "person", r"Buffett", ["BRK-B", "BRK-A"]),
    "dimon": ("דימון", "person", r"Dimon", ["JPM"]),
    "cathie_wood": ("קאתי ווד", "person", r"Cathie Wood", []),
    "ackman": ("אקמן", "person", r"Ackman", []),
    "burry": ("מייקל בורי", "person", r"Michael Burry|\bBurry\b", []),
    "son": ("מסאיושי סון", "person", r"Masayoshi Son", []),
}
MAX_SYMBOLS = 5          # an article tagged with more stocks is a market wrap
GAP_DAYS = 30            # a new event on the same stock by the same speaker only after 30 days
WINDOWS = {"d0": (0, 0), "d1_5": (1, 5), "d6_20": (6, 20), "d21_60": (21, 60)}
BASE_SAMPLE = 60000      # ordinary articles sampled for the baseline
NEWS_DIR = CLEAN_DIR / "news" / "eodhd"


def _universe_codes() -> set[str]:
    m = store.load_table("bt_cik_map")
    return set(m.code[m.max_dv63.fillna(0) >= 1e6].astype(str))


def _codes(sym: str, universe: set[str]) -> list[str]:
    out = []
    for s in str(sym or "").split(","):
        s = s.strip()
        if s.endswith(".US"):
            c = s[:-3].replace(".", "-")
            if c in universe:
                out.append(c)
    return out


def extract() -> pd.DataFrame:
    """Articles by speaker + a random sample of ordinary articles (baseline)."""
    universe = _universe_codes()
    pats = {k: re.compile(v[2]) for k, v in SPEAKERS.items()}
    rows, base = [], []
    rng = np.random.default_rng(7)
    for f in sorted(glob.glob(str(NEWS_DIR / "*.parquet"))):
        d = pd.read_parquet(f, columns=["date", "title", "symbols", "link"])
        d = d.dropna(subset=["title", "symbols"])
        d["codes"] = [_codes(s, universe) for s in d.symbols]
        d = d[d.codes.str.len().between(1, MAX_SYMBOLS)]
        hit = np.zeros(len(d), bool)
        for k, p in pats.items():
            m = d.title.str.contains(p, na=False).to_numpy()
            hit |= m
            for r in d[m].itertuples():
                rows.append({"date": r.date, "speaker": k, "title": r.title, "codes": ",".join(r.codes),
                             "link": r.link})
        rest = d[~hit]
        take = rest.sample(min(len(rest), BASE_SAMPLE // 72 + 1), random_state=int(rng.integers(1e9)))
        base += [{"date": r.date, "speaker": "_ordinary", "title": r.title, "codes": ",".join(r.codes),
                  "link": r.link} for r in take.itertuples()]
    a = pd.DataFrame(rows + base)
    a["kind"] = a.speaker.map(lambda k: SPEAKERS[k][1] if k in SPEAKERS else "ordinary")
    store.save_table(a, "news_speaker_articles")
    log.info("news-speakers: %d speaker articles, %d ordinary", len(rows), len(base))
    return a


def _day0(ts: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    """First trading day at or after the article (UTC time -> New York; after the close -> next day)."""
    ny = pd.to_datetime(ts).dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    d = ny.dt.tz_localize(None).dt.normalize() + pd.to_timedelta((ny.dt.hour >= 16).astype(int), unit="D")
    pos = days.searchsorted(d.values)
    return pd.Series([days[p] if p < len(days) else pd.NaT for p in pos], index=ts.index)


def events() -> pd.DataFrame:
    a = store.load_table("news_speaker_articles")
    a = a.assign(code=a.codes.str.split(",")).explode("code").reset_index(drop=True)
    own = {k: set(v[3]) for k, v in SPEAKERS.items()}
    a["about_own"] = [c in own.get(s, set()) for s, c in zip(a.speaker, a.code)]
    a = a.sort_values("date")
    keep, last = [], {}
    for r in a.itertuples():
        k = (r.speaker, r.code)
        if k in last and (r.date - last[k]).days < GAP_DAYS:
            continue
        last[k] = r.date
        keep.append(r.Index)
    e = a.loc[keep].copy()
    spy = store.load_table("bt_benchmarks")
    spy = spy[spy.code == "SPY"].set_index("date").adj_close.sort_index()
    days = spy.index
    e["day0"] = _day0(e.date, days)
    e = e.dropna(subset=["day0"])
    px = store.load_table("bt_prices")
    px = px[px.code.isin(set(e.code))].pivot_table(index="date", columns="code", values="adj_close")
    px = px.reindex(days).ffill(limit=3)
    ret = px.pct_change(fill_method=None).sub(spy.pct_change(), axis=0)   # abnormal vs SPY
    lr = np.log1p(ret.clip(-0.9, 5))
    cum = lr.cumsum()
    idx = {d: i for i, d in enumerate(days)}
    out = {w: [] for w in WINDOWS}
    for r in e.itertuples():
        i = idx[r.day0]
        col = r.code
        for w, (a0, a1) in WINDOWS.items():
            if col not in cum.columns or i + a1 >= len(days) or i + a0 - 1 < 0:
                out[w].append(np.nan)
                continue
            v = cum[col].iloc[i + a1] - cum[col].iloc[i + a0 - 1]
            out[w].append(np.expm1(v) if np.isfinite(v) else np.nan)
    for w in WINDOWS:
        e[w] = out[w]
    store.save_table(e.drop(columns=["codes"]), "news_speaker_events")
    log.info("news-speakers: %d events", len(e))
    return e


def _stats(x: pd.DataFrame) -> dict:
    x = x.dropna(subset=["d0"])
    s = np.sign(x.d0)
    res = {"events": int(len(x)), "day0_abs_median_pct": round(float(x.d0.abs().median()) * 100, 2)}
    for w in ["d1_5", "d6_20", "d21_60"]:
        c = (s * x[w]).dropna()
        res[f"cont_{w}_mean_pct"] = round(float(c.mean()) * 100, 2) if len(c) else None
        res[f"cont_{w}_median_pct"] = round(float(c.median()) * 100, 2) if len(c) else None
        res[f"cont_{w}_same_dir_pct"] = round(float((c > 0).mean()) * 100, 1) if len(c) else None
        res[f"cont_{w}_t"] = round(float(c.mean() / (c.std() / np.sqrt(len(c)))), 2) if len(c) > 2 else None
    return res


def _peers(e: pd.DataFrame) -> dict:
    """Cheap / fair stocks of the event stock's industry, valued at the end of
    the event month, vs cheap / fair stocks in general that month."""
    r = store.load_table("bt_returns")[["as_of", "cik", "code", "sub_industry", "decision",
                                       "vs_median_6m", "vs_median_12m"]]
    r["m"] = pd.PeriodIndex(r.as_of, freq="M")
    ind = r.drop_duplicates(["code", "m"]).set_index(["code", "m"]).sub_industry
    e = e.assign(m=pd.PeriodIndex(e.day0, freq="M"))
    e["sub_industry"] = [ind.get((c, m)) for c, m in zip(e.code, e.m)]
    good = r[r.decision.isin(["cheap", "fair"])]
    out = {}
    for name, sub in [("official", e[e.kind == "official"]), ("person_about_others", e[(e.kind == "person") & ~e.about_own]),
                      ("ordinary", e[e.kind == "ordinary"])]:
        pairs = sub.dropna(subset=["sub_industry"]).drop_duplicates(["m", "sub_industry"])[["m", "sub_industry", "code"]]
        g = good.merge(pairs[["m", "sub_industry"]], on=["m", "sub_industry"])
        g = g[~g.code.isin(set(sub.code))]          # peers, not the stock in the news
        res = {"industry_months": int(len(pairs)), "peer_rows": int(len(g))}
        for h in ["6m", "12m"]:
            col = f"vs_median_{h}"
            v = g.dropna(subset=[col])
            all_good = good[good.m.isin(set(pairs.m))].dropna(subset=[col])
            # one vote per (month, industry), so a big industry does not decide alone
            res[f"peers_beat_{h}"] = round(float(v.groupby(["m", "sub_industry"])[col].apply(lambda s: (s > 0).mean()).mean()) * 100, 1) if len(v) else None
            res[f"all_cheap_fair_beat_{h}"] = round(float((all_good[col] > 0).mean()) * 100, 1) if len(all_good) else None
        out[name] = res
    return out


def test() -> dict:
    e = events()
    e["period"] = np.where(e.day0 < "2024-01-01", "2021-2023", "2024-2026")
    res: dict = {"groups": {}, "by_speaker": {}, "big_day0": {}, "peers": {}}
    groups = {"official": e[e.kind == "official"],
              "person_about_others": e[(e.kind == "person") & ~e.about_own],
              "person_about_own_company": e[(e.kind == "person") & e.about_own],
              "ordinary": e[e.kind == "ordinary"]}
    for g, x in groups.items():
        res["groups"][g] = {p: _stats(x if p == "all" else x[x.period == p]) for p in ["2021-2023", "2024-2026", "all"]}
        res["big_day0"][g] = _stats(x[x.d0.abs() >= 0.05])
    for k in SPEAKERS:
        x = e[(e.speaker == k) & ~e.about_own]
        if len(x) >= 30:
            res["by_speaker"][k] = _stats(x)
    res["peers"] = _peers(e)
    store.raw_path("checks", "news_speakers_test.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res


def run(action: str | None) -> None:
    action = action or "all"
    if action in ("extract", "all"):
        extract()
    if action in ("test", "all"):
        test()
