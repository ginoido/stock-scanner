"""Themes in company filings (page 4, user 2026-12-17): how many companies
write about a theme each month, and which ones.

Why: the market prices a single remark (Musk on power and cooling) within
hours, but a theme that BUILDS shows up first, slowly, in what companies
write: "liquid cooling" grew in filings from 2022, before the big move in
the stocks that sell it. This module counts that, free, from SEC's
full-text search (efts.sec.gov, filings since 2001; sec.gov is allowed).

Themes: `config/sec_themes.csv` (theme, Hebrew name, search query with OR).
The list holds hot themes AND themes that faded (metaverse, NFT, SPAC,
cannabis, 3D printing, hydrogen ...) so the test on the past does not look
only at winners we know today.

Tables:
  sec_theme_hits    theme, month, cik, adsh, file_date, form, file_type
                    (one row per matching document; forms 10-K, 10-Q, 8-K,
                    20-F, 6-K and their exhibits, e.g. press releases)
  sec_theme_counts  theme, month, total (documents), capped (more than
                    MAX_HITS documents that month: company list incomplete)
  sec_theme_monthly theme, month, docs, cos, cos_3m, cos_3m_prev, new_3m,
                    growth, rising
A theme is RISING in a month when the companies writing about it in the last
3 months are >= GROWTH times the same 3 months a year before (+5 each side,
so 1 -> 3 companies is not a jump) and at least MIN_COS companies.

python -m scanner sec-themes [fetch|build|test|all]
"""
from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from . import store
from .http import Client

log = logging.getLogger(__name__)

URL = "https://efts.sec.gov/LATEST/search-index"
CONFIG = Path(__file__).resolve().parent.parent / "config" / "sec_themes.csv"
FORMS = "10-K,10-Q,8-K,20-F,6-K"
START = "2015-01"
PAGE = 100            # SEC returns 100 hits a page
MAX_HITS = 3000       # above this a month is "capped": count kept, company list partial
WORKERS = 4
GROWTH = 2.0          # rising = companies x2 vs the same 3 months a year before
MIN_COS = 10          # ... and at least 10 companies
PRIOR = 5             # +5 on both sides of the ratio
TEST_FROM = "2017-01"
# Themes Claude already knows became big market stories after 2022 (AI,
# power for data centers, GLP-1, defense). The test is also run WITHOUT them,
# so the result does not rest on hindsight in choosing the list.
HINDSIGHT = {"generative_ai", "llm", "agentic_ai", "ai_inference", "gpu_capacity", "hbm",
             "advanced_packaging", "ai_factory", "hyperscaler", "liquid_cooling",
             "power_availability", "grid_interconnection", "data_center_demand", "smr",
             "nuclear_fuel", "gas_turbines", "behind_the_meter", "optics", "custom_silicon",
             "sovereign_ai", "glp1", "obesity", "counter_drone", "missile_defense",
             "munitions", "defense_spending", "uranium", "memory_shortage"}

_lock = threading.Lock()


def themes() -> pd.DataFrame:
    return pd.read_csv(CONFIG)


def months(start: str = START) -> list[pd.Period]:
    return list(pd.period_range(start, pd.Timestamp.today().to_period("M"), freq="M"))


def _query(client: Client, q: str, m: pd.Period, offset: int = 0) -> dict:
    end = min(m.end_time.normalize(), pd.Timestamp.today().normalize())
    params = {"q": q, "dateRange": "custom", "forms": FORMS,
              "startdt": m.start_time.strftime("%Y-%m-%d"), "enddt": end.strftime("%Y-%m-%d")}
    if offset:
        params["from"] = offset
    r = client.get(URL, params=params)
    r.raise_for_status()
    return r.json()


def fetch_month(client: Client, theme: str, q: str, m: pd.Period) -> tuple[list[dict], dict]:
    """All matching documents of one theme in one month (up to MAX_HITS)."""
    rows: list[dict] = []
    j = _query(client, q, m)
    total = int(j["hits"]["total"]["value"])
    capped = total > MAX_HITS or j["hits"]["total"].get("relation") == "gte"
    offset = 0
    while True:
        for h in j["hits"]["hits"]:
            s = h["_source"]
            for cik in s.get("ciks") or []:
                rows.append({"theme": theme, "month": str(m), "cik": int(cik),
                             "adsh": s.get("adsh"), "file_date": s.get("file_date"),
                             "form": s.get("form"), "file_type": s.get("file_type")})
        offset += PAGE
        if offset >= min(total, MAX_HITS) or not j["hits"]["hits"]:
            break
        j = _query(client, q, m, offset)
    return rows, {"theme": theme, "month": str(m), "total": total, "capped": bool(capped),
                  "fetched": pd.Timestamp.today().normalize()}


def fetch(only: list[str] | None = None, refresh_months: int = 2) -> None:
    """Fetch every (theme, month) not fetched yet; the last `refresh_months`
    months are always fetched again (filings still coming in)."""
    th = themes()
    if only:
        th = th[th.theme.isin(only)]
    counts = store.load_table("sec_theme_counts") if store.has_table("sec_theme_counts") else pd.DataFrame(
        columns=["theme", "month", "total", "capped", "fetched"])
    recent = {str(m) for m in months()[-refresh_months:]}
    done = set(zip(counts.theme, counts.month))
    tasks = [(r.theme, r.query, m) for r in th.itertuples() for m in months()
             if (r.theme, str(m)) not in done or str(m) in recent]
    log.info("sec-themes: %d theme-months to fetch", len(tasks))
    client = Client()
    new_hits: list[dict] = []
    new_counts: list[dict] = []
    n = 0

    def save() -> None:
        nonlocal counts, new_hits, new_counts
        if not new_counts:
            return
        nc = pd.DataFrame(new_counts)
        key = set(zip(nc.theme, nc.month))
        hits = store.load_table("sec_theme_hits") if store.has_table("sec_theme_hits") else pd.DataFrame()
        if len(hits):
            hits = hits[[k not in key for k in zip(hits.theme, hits.month)]]
        hits = pd.concat([hits, pd.DataFrame(new_hits)], ignore_index=True)
        if len(hits):
            hits["cik"] = hits["cik"].astype("int64")
        store.save_table(hits.drop_duplicates(["theme", "adsh", "cik"]), "sec_theme_hits")
        counts = pd.concat([counts[[k not in key for k in zip(counts.theme, counts.month)]], nc],
                           ignore_index=True)
        store.save_table(counts, "sec_theme_counts")
        new_hits, new_counts = [], []

    with ThreadPoolExecutor(WORKERS) as ex:
        futs = {ex.submit(fetch_month, client, t, q, m): (t, m) for t, q, m in tasks}
        for f in as_completed(futs):
            t, m = futs[f]
            try:
                rows, c = f.result()
            except Exception as e:   # one bad month must not stop the rest; it is retried next run
                log.warning("sec-themes %s %s failed: %s", t, m, e)
                continue
            with _lock:
                new_hits.extend(rows)
                new_counts.append(c)
                n += 1
                if n % 500 == 0:
                    log.info("sec-themes: %d / %d", n, len(tasks))
                    save()
    save()


def build() -> pd.DataFrame:
    """Monthly companies per theme, the 3-month window vs a year before, rising."""
    hits = store.load_table("sec_theme_hits")
    counts = store.load_table("sec_theme_counts")
    hits["m"] = pd.PeriodIndex(hits["month"], freq="M")
    out = []
    for theme, g in hits.groupby("theme"):
        by_m = g.groupby("m")["cik"].apply(set)
        c = counts[counts.theme == theme].set_index("month")
        seen_before: dict[int, pd.Period] = {}
        for cik, m0 in g.groupby("cik")["m"].min().items():
            seen_before[cik] = m0
        first = pd.Series(seen_before)
        for m in months():
            win = [m - i for i in range(3)]
            prev = [m - 12 - i for i in range(3)]
            cos3 = set().union(*[by_m.get(x, set()) for x in win])
            cos3p = set().union(*[by_m.get(x, set()) for x in prev])
            new3 = int(((first >= win[-1]) & (first <= m)).sum()) if m - 12 >= pd.Period(START, "M") else np.nan
            cap = bool(c.loc[[str(x) for x in win if str(x) in c.index], "capped"].any()) if len(c) else False
            out.append({"theme": theme, "month": str(m),
                        "docs": int(c.loc[str(m), "total"]) if str(m) in c.index else 0,
                        "cos": len(by_m.get(m, set())), "cos_3m": len(cos3), "cos_3m_prev": len(cos3p),
                        "new_3m": new3, "capped": cap})
    d = pd.DataFrame(out)
    d["growth"] = (d.cos_3m + PRIOR) / (d.cos_3m_prev + PRIOR)
    has_year = pd.PeriodIndex(d.month, freq="M") >= pd.Period(START, "M") + 12
    d["rising"] = has_year & (d.growth >= GROWTH) & (d.cos_3m >= MIN_COS) & ~d.capped
    store.save_table(d, "sec_theme_monthly")
    log.info("sec-themes build: %d theme-months, %d rising", len(d), int(d.rising.sum()))
    return d


def _mentioners(hits: pd.DataFrame, theme: str, m: pd.Period) -> set[int]:
    g = hits[(hits.theme == theme) & (hits.m <= m) & (hits.m > m - 3)]
    return set(g.cik)


def test() -> dict:
    """On the past: do companies writing about a RISING theme beat the
    month's median stock over the next 6 / 12 months, more than companies
    writing about themes that are not rising? Point in time: filings up to
    the month's end, returns from that month's end (bt_returns)."""
    hits = store.load_table("sec_theme_hits")
    hits["m"] = pd.PeriodIndex(hits["month"], freq="M")
    mon = store.load_table("sec_theme_monthly")
    mon["m"] = pd.PeriodIndex(mon["month"], freq="M")
    ret = store.load_table("bt_returns")[["as_of", "cik", "vs_median_6m", "vs_median_12m",
                                         "excess_sector_12m", "sector"]]
    ret["m"] = pd.PeriodIndex(ret["as_of"], freq="M")
    ret = ret[ret.m >= pd.Period(TEST_FROM, "M")]
    first = hits.groupby(["theme", "cik"])["m"].min().rename("first_m").reset_index()
    rows = []
    for r in mon[(mon.m >= pd.Period(TEST_FROM, "M")) & (mon.cos_3m >= MIN_COS) & ~mon.capped].itertuples():
        g = hits[(hits.theme == r.theme) & (hits.m <= r.m) & (hits.m > r.m - 3)][["cik"]].drop_duplicates()
        g = g.merge(first[first.theme == r.theme][["cik", "first_m"]], on="cik")
        g["new"] = g.first_m > r.m - 3
        g["theme"], g["m"], g["rising"], g["growth"] = r.theme, r.m, r.rising, r.growth
        rows.append(g)
    p = pd.concat(rows, ignore_index=True).merge(ret, on=["m", "cik"])
    p["beat6"] = p.vs_median_6m > 0
    p["beat12"] = p.vs_median_12m > 0
    p["period"] = np.where(p.m < pd.Period("2021-01", "M"), "2017-2020", "2021-2026")

    def summary(x: pd.DataFrame) -> dict:
        x6, x12 = x.dropna(subset=["vs_median_6m"]), x.dropna(subset=["vs_median_12m"])
        # one vote per theme-month, so a theme with 2,000 companies does not decide alone
        t6 = x6.groupby(["theme", "m"]).beat6.mean()
        t12 = x12.groupby(["theme", "m"]).beat12.mean()
        return {"n": int(len(x)), "theme_months": int(x[["theme", "m"]].drop_duplicates().shape[0]),
                "beat_6m": round(float(x6.beat6.mean()) * 100, 1) if len(x6) else None,
                "beat_12m": round(float(x12.beat12.mean()) * 100, 1) if len(x12) else None,
                "beat_6m_per_theme": round(float(t6.mean()) * 100, 1) if len(t6) else None,
                "beat_12m_per_theme": round(float(t12.mean()) * 100, 1) if len(t12) else None,
                "excess_sector_12m_median": round(float(x12.excess_sector_12m.median()) * 100, 1)
                if len(x12) else None}

    res: dict = {}
    for name, sub in [("all", p), ("without_hindsight", p[~p.theme.isin(HINDSIGHT)])]:
        res[name] = {}
        for per in ["2017-2020", "2021-2026", "all"]:
            s = sub if per == "all" else sub[sub.period == per]
            res[name][per] = {"rising": summary(s[s.rising]), "not_rising": summary(s[~s.rising]),
                              "rising_new_writers": summary(s[s.rising & s.new])}
    res["rising_theme_months"] = (mon[mon.rising & (mon.m >= pd.Period(TEST_FROM, "M"))]
                                  .groupby("theme").month.agg(["min", "count"])
                                  .sort_values("min").reset_index().to_dict("records"))
    out = store.raw_path("checks", "sec_themes_test.json")
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    log.info("sec-themes test -> %s", out)
    return res


def run(action: str | None) -> None:
    action = action or "all"
    if action in ("fetch", "all"):
        fetch()
    if action in ("build", "all"):
        build()
    if action in ("test", "all"):
        test()
        test_industry()
    if action == "test-industry":
        test_industry()


# --- The theme's INDUSTRY (user 2026-12-17: "if people who know talk about a
# theme, the theme gets hot"; the question is not whether the writers rise,
# but whether the theme's industry does). Point in time: the industry is the
# SIC code where, in the 12 months up to the month, the share of companies
# writing about the theme is highest (lift vs all companies), no hindsight.
IND_MIN_WRITERS = 3     # at least 3 companies of the industry wrote about it
IND_MIN_SIZE = 5        # an industry of at least 5 companies
IND_MIN_LIFT = 3.0      # writing about it at least 3x the usual share
IND_TOP = 2             # the 2 industries with the highest lift
EPISODE_GAP = 6         # an episode starts when not rising in the 6 months before


def _sic() -> pd.Series:
    p = pd.concat([store.load_table("sec_profiles_bt")[["cik", "sic"]],
                   store.load_table("sec_profiles")[["cik", "sic"]]])
    p = p.dropna().drop_duplicates("cik", keep="last")
    return pd.to_numeric(p.set_index("cik")["sic"], errors="coerce").dropna().astype(int)


def theme_industries(writers: set[int], universe: pd.DataFrame) -> list[int]:
    """The SIC codes most tied to a theme (by lift), from the writers of the
    last 12 months among the companies of that month."""
    u = universe.dropna(subset=["sic"])
    w = u[u.cik.isin(writers)]
    if len(w) < IND_MIN_WRITERS or not len(u):
        return []
    base = len(w) / len(u)
    g = pd.DataFrame({"n": u.groupby("sic").size(), "k": w.groupby("sic").size()}).fillna(0)
    g = g[(g.k >= IND_MIN_WRITERS) & (g.n >= IND_MIN_SIZE)]
    g["lift"] = (g.k / g.n) / base
    g = g[g.lift >= IND_MIN_LIFT].sort_values(["lift", "k"], ascending=False)
    return [int(x) for x in g.index[:IND_TOP]]


def test_industry() -> dict:
    """On the past: after a theme starts rising in filings, does ITS INDUSTRY
    beat the month's median stock over 6 / 12 months, more than the theme's
    industry in months it is not rising?"""
    hits = store.load_table("sec_theme_hits")
    hits["m"] = pd.PeriodIndex(hits["month"], freq="M")
    mon = store.load_table("sec_theme_monthly")
    mon["m"] = pd.PeriodIndex(mon["month"], freq="M")
    ret = store.load_table("bt_returns")[["as_of", "cik", "vs_median_6m", "vs_median_12m"]]
    ret["m"] = pd.PeriodIndex(ret["as_of"], freq="M")
    ret = ret[ret.m >= pd.Period(TEST_FROM, "M")]
    ret["sic"] = ret.cik.map(_sic())
    by_m = dict(tuple(ret.groupby("m")))
    mon = mon.sort_values(["theme", "m"])
    mon["prev_rising"] = (mon.groupby("theme").rising
                          .transform(lambda s: s.shift(1).rolling(EPISODE_GAP, min_periods=1).max())
                          .fillna(0).astype(bool))
    mon["start"] = mon.rising & ~mon.prev_rising
    rows = []
    cand = mon[(mon.m >= pd.Period(TEST_FROM, "M")) & (mon.cos_3m >= MIN_COS) & ~mon.capped]
    th_hits = dict(tuple(hits.groupby("theme")))
    for r in cand.itertuples():
        u = by_m.get(r.m)
        if u is None:
            continue
        h = th_hits[r.theme]
        writers = set(h.cik[(h.m <= r.m) & (h.m > r.m - 12)])
        sics = theme_industries(writers, u)
        if not sics:
            continue
        s = u[u.sic.isin(sics)]
        rows.append({"theme": r.theme, "m": r.m, "rising": r.rising, "start": r.start,
                     "sics": ",".join(map(str, sics)), "n": len(s),
                     "beat6": (s.vs_median_6m.dropna() > 0).mean(),
                     "beat12": (s.vs_median_12m.dropna() > 0).mean(),
                     "med6": s.vs_median_6m.median(), "med12": s.vs_median_12m.median()})
    p = pd.DataFrame(rows)
    p["period"] = np.where(p.m < pd.Period("2021-01", "M"), "2017-2020", "2021-2026")
    store.save_table(p.assign(m=p.m.astype(str)), "sec_theme_industry_test")

    def summary(x: pd.DataFrame) -> dict:
        return {"theme_months": int(len(x)), "themes": int(x.theme.nunique()),
                "beat_6m": round(float(x.beat6.mean()) * 100, 1) if len(x) else None,
                "beat_12m": round(float(x.beat12.mean()) * 100, 1) if x.beat12.notna().any() else None,
                "median_vs_median_12m": round(float(x.med12.median()) * 100, 1) if x.med12.notna().any() else None}

    res: dict = {}
    for name, sub in [("all", p), ("without_hindsight", p[~p.theme.isin(HINDSIGHT)])]:
        res[name] = {}
        for per in ["2017-2020", "2021-2026", "all"]:
            s = sub if per == "all" else sub[sub.period == per]
            res[name][per] = {"episode_start": summary(s[s.start]), "rising": summary(s[s.rising]),
                              "not_rising": summary(s[~s.rising])}
    res["starts"] = (p[p.start].assign(m=lambda d: d.m.astype(str))
                     [["theme", "m", "sics", "n", "beat12"]].to_dict("records"))
    store.raw_path("checks", "sec_themes_industry_test.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=1, default=str))
    return res
