"""Stage 5b: hot sectors, rising themes and a news score per stock (free
part; the paid Claude reading plugs in later, see news_claude.py).

Article weights (user, 2026-12-07):
- regular article = 1 (medium); split over the stocks it names (a market
  round-up naming 20 stocks is not news about each of them: 1 / sqrt(n));
- looks like a senior person's statement (free prefilter) = 2; with Claude's
  reading (live only): importance 3 = 4, 2 = 2.5, else 1;
- official US document (Federal Register: executive orders, proclamations,
  memoranda, significant rules) = 5 per document, to the sectors its topic
  touches (keyword map below), for 14 days;
- unofficial remark = weak (kept simple: no extra weight).

Hot sector (as of a day): the sector's share of the last 7 days' news
weight against its share in the 13 weeks before (log ratio), plus the
official documents; breadth = share of the sector's stocks in the news.
Rising theme: a title word / word pair whose share of the week's articles
is at least twice its 13-week share, across >= 8 stocks and >= 2 sites.
News score per stock: rank within its sector of the stock's news weight
of the last 7 days against its own 13-week average; tone (average
sentiment) shown apart.

Backtest = CONTROL only (user): weekly 2021-2026, does a hot sector beat
SPY over the next 1 / 4 weeks, does a high news score beat the sector over
the next 4 weeks. No edge -> information only.

Run: python -m scanner news-themes [build|study]
"""
from __future__ import annotations

import logging
import re

import numpy as np
import pandas as pd

from . import macro_study as ms
from . import news, store
from .macro_board import SECTOR_ETF
from .news_claude import prefilter

log = logging.getLogger("scanner")

W_REGULAR, W_SENIOR, W_OFFICIAL = 1.0, 2.0, 5.0
W_CLAUDE = {3: 4.0, 2: 2.5, 1: 1.0, 0: 1.0}     # importance -> weight
OFFICIAL_DAYS = 14
BASE_WEEKS = 13
SECTORS = list(SECTOR_ETF)

# Federal Register topic -> sectors (title + abstract + agencies)
FR_MAP = [
    (r"defen[cs]e|military|armed forces|munition|weapon|pentagon|department of war", ["Industrials"]),
    (r"semiconductor|microchip|artificial intelligence|\bAI\b|cyber|software|data center|quantum",
     ["Information Technology"]),
    (r"tariff|imports? of|trade agreement|section 232|section 301|reciprocal trade|duties",
     ["Industrials", "Materials", "Consumer Discretionary", "Information Technology"]),
    (r"oil|natural gas|petroleum|crude|LNG|pipeline|drilling|offshore|energy dominance", ["Energy"]),
    (r"electric|grid|power plant|nuclear|utility|utilities", ["Utilities"]),
    (r"drug|pharmac|medicare|medicaid|health care|healthcare|health insurance|FDA|vaccine|biotech|medical device|telemedicine", ["Health Care"]),
    (r"bank|financial|securities|capital requirement|crypto|digital asset|stablecoin|mortgage|insurance",
     ["Financials"]),
    (r"housing|real estate|rental|homebuyer", ["Real Estate"]),
    (r"mineral|mining|steel|aluminum|copper|lumber|timber|critical material|rare earth", ["Materials"]),
    (r"broadband|spectrum|telecommunication|wireless|social media|broadcast", ["Communication Services"]),
    (r"agricultur|food|farm|tobacco|beverage|alcohol", ["Consumer Staples"]),
    (r"automobile|vehicle|\bEV\b|airline|travel|retail|consumer product", ["Consumer Discretionary"]),
    (r"shipbuild|aerospace|aviation|aircraft|supersonic|infrastructure|railroad|transportation|space", ["Industrials"]),
    (r"energy|coal", ["Energy"]),
]
# phrases that would match a sector word but are not about the industry
FR_NOISE = (r"illicit drugs?|drug traffick\w*|drug transit|drug[- ]producing|drug enforcement|synthetic opioid|"
            r"alcohol, tobacco, firearms(?: and explosives)?|health and human services department")
FR_SKIP = r"continuation of the national emergency|day, 20\d\d|week, 20\d\d|month, 20\d\d|anniversary|honoring|in memory|flags? at half-staff"


def _universe() -> pd.DataFrame:
    v = store.load_table("valuation_latest", columns=["ticker", "sector"])
    v["sym"] = v["ticker"].str.replace(".", "-", regex=False) + ".US"
    return v


def article_rows(start: str, end: str | None = None) -> pd.DataFrame:
    """One row per (article, universe stock) with the article weight."""
    d = news.load(start, end, columns=["link", "date", "title", "content", "domain", "symbols", "polarity"])
    d = d[d["date"] >= pd.Timestamp(start)]
    if end:
        d = d[d["date"] <= pd.Timestamp(end)]
    d = d.drop_duplicates("link")
    d["senior"] = prefilter(d)
    u = _universe()
    sym = d[["link", "symbols"]].assign(sym=d["symbols"].str.split(",")).explode("sym")
    sym = sym.merge(u[["sym", "ticker", "sector"]], on="sym")
    n = sym.groupby("link")["ticker"].transform("count")
    sym["share"] = 1 / np.sqrt(n)
    out = sym[["link", "ticker", "sector", "share"]].merge(
        d[["link", "date", "senior", "polarity", "title", "domain"]], on="link")
    out["weight"] = np.where(out["senior"], W_SENIOR, W_REGULAR) * out["share"]
    # Claude's reading (live only, when switched on): a real senior statement
    # by importance; a prefiltered article Claude rejects = regular
    # a contract award in the news: weight by its size against revenue (user)
    if store.has_table("news_contract_news"):
        k = store.load_table("news_contract_news", columns=["link", "ticker", "weight"])
        k = k[k["link"].isin(out["link"])]
        if len(k):
            kw = out[["link", "ticker"]].merge(k, on=["link", "ticker"], how="left")["weight"]
            out["weight"] = np.where(kw.notna(), kw.values * out["share"], out["weight"])
    from .news_claude import DAILY_TABLE
    if store.has_table(DAILY_TABLE):
        c = store.load_table(DAILY_TABLE, columns=["link", "senior_statement", "importance"])
        c = c[c["link"].isin(out["link"])].drop_duplicates("link")
        if len(c):
            w = np.where(c["senior_statement"].fillna(False).astype(bool),
                         c["importance"].map(W_CLAUDE).fillna(W_REGULAR), W_REGULAR)
            m = out["link"].map(pd.Series(w, index=c["link"].values))
            out["weight"] = np.where(m.notna(), m * out["share"], out["weight"])
            out["senior"] = np.where(m.notna(), m > W_REGULAR, out["senior"])
    out["day"] = out["date"].dt.normalize()
    return out


def official_rows(start: str) -> pd.DataFrame:
    """Federal Register documents mapped to sectors, spread over 14 days."""
    if not store.has_table("news_fedreg"):
        return pd.DataFrame(columns=["day", "sector", "weight", "title"])
    f = store.load_table("news_fedreg")
    f = f[f["publication_date"] >= pd.Timestamp(start) - pd.Timedelta(days=OFFICIAL_DAYS)]
    text = (f["title"].fillna("") + " " + f["abstract"].fillna("") + " " + f["agencies"].fillna("")
            ).str.replace(FR_NOISE, " ", case=False, regex=True)
    f = f[~f["title"].fillna("").str.contains(FR_SKIP, case=False, regex=True)]
    rows = []
    for r, t in zip(f.itertuples(), text.loc[f.index]):
        secs = sorted({s for pat, ss in FR_MAP if re.search(rf"\b(?:{pat})", t, re.I) for s in ss})
        for s in secs:
            for k in range(OFFICIAL_DAYS):
                rows.append(dict(day=r.publication_date + pd.Timedelta(days=k), sector=s,
                                 weight=W_OFFICIAL / OFFICIAL_DAYS, title=r.title, doc_type=r.subtype,
                                 published=r.publication_date))
    return pd.DataFrame(rows)


def _rise(cur: pd.Series, base: pd.Series) -> pd.Series:
    return np.log((cur + 1) / (base + 1))


def sector_heat(a: pd.DataFrame, off: pd.DataFrame, asof: pd.Timestamp) -> pd.DataFrame:
    """Hot score per sector as of a day."""
    lo7, lo_b = asof - pd.Timedelta(days=7), asof - pd.Timedelta(days=7 + 7 * BASE_WEEKS)
    cur = a[(a["day"] > lo7) & (a["day"] <= asof)]
    base = a[(a["day"] > lo_b) & (a["day"] <= lo7)]
    o_cur = off[(off["day"] > lo7) & (off["day"] <= asof)] if len(off) else off
    o_base = off[(off["day"] > lo_b) & (off["day"] <= lo7)] if len(off) else off
    s = pd.DataFrame(index=SECTORS)
    s["weight_7d"] = cur.groupby("sector")["weight"].sum()
    s["weight_base"] = base.groupby("sector")["weight"].sum() / BASE_WEEKS
    s["official_7d"] = o_cur.groupby("sector")["weight"].sum() if len(o_cur) else 0.0
    s["official_base"] = (o_base.groupby("sector")["weight"].sum() / BASE_WEEKS) if len(o_base) else 0.0
    s = s.fillna(0.0)
    s["articles_7d"] = cur.groupby("sector")["link"].nunique()
    s["stocks_7d"] = cur.groupby("sector")["ticker"].nunique()
    s["stocks_all"] = _universe().groupby("sector")["ticker"].count()
    s["tone_7d"] = cur.groupby("sector")["polarity"].mean()
    s["tone_base"] = base.groupby("sector")["polarity"].mean()
    # share of all news this week vs its usual share: a busy news week does
    # not make every sector hot; the official documents add on top
    cur_all, base_all = s["weight_7d"].sum(), s["weight_base"].sum()
    s["volume_rise"] = _rise(s["weight_7d"], s["weight_base"])
    s["heat"] = (np.log((s["weight_7d"] / max(cur_all, 1e-9) + 1e-4) / (s["weight_base"] / max(base_all, 1e-9) + 1e-4))
                 + np.maximum(0.0, np.log1p(s["official_7d"]) - np.log1p(s["official_base"])))
    s["breadth"] = s["stocks_7d"] / s["stocks_all"]
    s["asof"] = asof
    return s.fillna({"articles_7d": 0, "stocks_7d": 0}).rename_axis("sector").reset_index()


def stock_scores(a: pd.DataFrame, asof: pd.Timestamp) -> pd.DataFrame:
    lo7, lo_b = asof - pd.Timedelta(days=7), asof - pd.Timedelta(days=7 + 7 * BASE_WEEKS)
    cur = a[(a["day"] > lo7) & (a["day"] <= asof)]
    base = a[(a["day"] > lo_b) & (a["day"] <= lo7)]
    u = _universe().set_index("ticker")[["sector"]]
    u["weight_7d"] = cur.groupby("ticker")["weight"].sum()
    u["weight_base"] = base.groupby("ticker")["weight"].sum() / BASE_WEEKS
    u["senior_7d"] = cur[cur["senior"]].groupby("ticker")["link"].nunique()
    u["articles_7d"] = cur.groupby("ticker")["link"].nunique()
    u["tone_7d"] = cur.groupby("ticker")["polarity"].mean()
    u = u.fillna({"weight_7d": 0.0, "weight_base": 0.0, "senior_7d": 0, "articles_7d": 0})
    u["news_rise"] = _rise(u["weight_7d"], u["weight_base"])
    # rank within the sector: 100 = the most unusual news weight in its sector
    u["news_score"] = u.groupby("sector")["news_rise"].rank(pct=True) * 100
    u["asof"] = asof
    return u.reset_index()


STOP = set("""a an the and or of to in on for with at by from as is are was were be been it its this that
these those after before over under into amid about than more most new says said will would could can may might
not no yes vs via up down out off why how what who when where which while here there just now still also
stock stocks share shares inc corp co ltd plc company companies market markets investor investors buy sell hold
price target targets rating upgrade downgrade analyst analysts q1 q2 q3 q4 quarter quarterly results report reports
earnings revenue revenues profit eps guidance year years week today day 2021 2022 2023 2024 2025 2026 2027 per
billion million percent top best stock's s&p nasdaq dow wall street etf fund funds dividend dividends high low
should could get gets got see sees make makes amp grow grows growth forecast forecasts
dies dead delay delays news jan feb mar apr may jun jul aug sep sept oct nov dec monday tuesday wednesday
thursday friday last since first next ago january february march april june july august september october november december death legacy rises rise falls fall gains gain drops drop jumps surges soars slides
hours filing filings picks pick usd worries worry jitters declares declared declare weekly daily monthly slide among
end ends concerns concern movers mover delayed labs preview review compelling idea ideas watch reasons heres here's
likely fix weigh weighs flags flag changes change receives receive proposed tumbles tumble holders fears fear sell-off
selloff citi""".split())


def _terms(title: str) -> set[str]:
    w = [x for x in re.findall(r"[a-z][a-z0-9'-]{2,}", title.lower()) if x not in STOP]
    return set(w) | {f"{a} {b}" for a, b in zip(w, w[1:])}


def _company_names() -> dict[str, set[str]]:
    """First word and first two words of each listed company's name -> tickers."""
    u = store.load_table("universe", columns=["name", "ticker"])
    out: dict[str, set[str]] = {}
    for name, tk in zip(u["name"].fillna(""), u["ticker"]):
        w = re.findall(r"[a-z][a-z0-9'-]*", name.lower())
        for k in ([w[0]] if w and len(w[0]) >= 4 else []) + ([" ".join(w[:2])] if len(w) >= 2 else []):
            out.setdefault(k, set()).add(tk)
    return out


def themes(a: pd.DataFrame, asof: pd.Timestamp, min_stocks: int = 8, min_domains: int = 2) -> pd.DataFrame:
    """Rising themes from title words and word pairs. EODHD topic tags are
    NOT used: their vocabulary changed in late November 2026 (more tags per
    article, new spellings), which would look like a fake surge. A theme
    must be spread over several stocks and sites (not one company's story);
    its share of all articles this week is compared with its share in the
    13 weeks before (so a busier news week does not make everything hot)."""
    lo7, lo_b = asof - pd.Timedelta(days=7), asof - pd.Timedelta(days=7 + 7 * BASE_WEEKS)
    t = a[(a["day"] > lo_b) & (a["day"] <= asof)]
    art = t.drop_duplicates("link")[["link", "day", "title", "domain"]].copy()
    art["cur"] = art["day"] > lo7
    n_cur, n_base = int(art["cur"].sum()), int((~art["cur"]).sum())
    if n_cur == 0 or n_base == 0:
        return pd.DataFrame()
    art["term"] = art["title"].fillna("").map(_terms)
    x = art[["link", "cur", "domain", "term"]].explode("term").dropna(subset=["term"])
    g = x.groupby("term").agg(count_7d=("cur", "sum"), total=("link", "count"))
    g = g[g["count_7d"] >= 10]
    x = x[x["term"].isin(g.index)]
    cur = x[x["cur"]]
    tick = cur.merge(t[["link", "ticker", "sector"]], on="link")
    g["stocks_7d"] = tick.groupby("term")["ticker"].nunique()
    g["domains_7d"] = cur.groupby("term")["domain"].nunique()
    g = g[(g["stocks_7d"] >= min_stocks) & (g["domains_7d"] >= min_domains)]
    g["share_7d"] = g["count_7d"] / n_cur
    g["share_base"] = (g["total"] - g["count_7d"]) / n_base
    g["rise"] = np.log((g["share_7d"] + 1 / n_cur) / (g["share_base"] + 1 / n_base))
    g = g[g["rise"] > np.log(2)]                     # at least twice its usual share
    # a word pair beats its own words: drop a word that is part of a stronger pair
    pairs = [k for k in g.index if " " in k]
    drop = {w for k in pairs for w in k.split() if w in g.index and g.loc[w, "count_7d"] <= 1.5 * g.loc[k, "count_7d"]}
    g = g.drop(index=list(drop))
    sec = tick[tick["term"].isin(g.index)].groupby(["term", "sector"])["link"].nunique().reset_index()
    sec = sec.sort_values("link", ascending=False).groupby("term").head(3)
    g["sectors"] = sec.groupby("term")["sector"].apply(lambda s: ", ".join(s))
    top = tick[tick["term"].isin(g.index)].groupby(["term", "ticker"])["link"].nunique().reset_index()
    top = top.sort_values("link", ascending=False).groupby("term").head(5)
    g["tickers"] = top.groupby("term")["ticker"].apply(lambda s: ", ".join(s))
    ex = cur[cur["term"].isin(g.index)].merge(art[["link", "title"]], on="link").groupby("term")[["title", "link"]].first()
    # a theme that is just one company's name, with that company as its top
    # stock, is a company story, not a theme (e.g. "tesla", "broadcom",
    # "principal financial"); a word that is only the start of another
    # company's name ("quantum") stays (2026-12-13)
    names = _company_names()
    top1 = g["tickers"].fillna("").str.split(", ").str[0]
    company = [t in names and tk in names[t] for t, tk in zip(g.index, top1)]
    g = g[~np.array(company, dtype=bool)]
    g["example"] = ex["title"]
    g["example_link"] = ex["link"]
    g["asof"] = asof
    g["score"] = g["rise"] * np.log1p(g["stocks_7d"])
    return g.sort_values("score", ascending=False).head(40).rename_axis("theme").reset_index()


def gdelt_confirm(th: pd.DataFrame, asof: pd.Timestamp) -> pd.DataFrame:
    """For each theme: its share of GDELT headlines (thousands of sites) this
    week vs the 13 weeks before, and how many different sites carried it.
    'confirmed' = at least 2x its usual share on 20+ sites."""
    from . import news_gdelt
    lo7, lo_b = asof - pd.Timedelta(days=7), asof - pd.Timedelta(days=7 + 7 * BASE_WEEKS)
    g = news_gdelt.load(lo_b)
    if len(g) < 10_000 or not len(th):
        return th.assign(gdelt_rise=np.nan, gdelt_sites=np.nan, confirmed=pd.NA)
    g = g[g["date"] <= asof + pd.Timedelta(days=1)]
    cur = g[g["date"] > lo7]
    base = g[g["date"] <= lo7].iloc[::3]               # a third of the base is plenty
    if cur["date"].min() > lo7 + pd.Timedelta(days=2) or base.empty:
        return th.assign(gdelt_rise=np.nan, gdelt_sites=np.nan, confirmed=pd.NA)
    ct, bt = cur["title"].str.lower(), base["title"].str.lower()
    rise, sites = [], []
    for term in th["theme"]:
        pat = rf"\b{re.escape(term)}\b"
        mc, mb = ct.str.contains(pat, regex=True), bt.str.contains(pat, regex=True)
        rise.append(float(np.log((mc.mean() + 1 / len(ct)) / (mb.mean() + 1 / len(bt)))))
        sites.append(int(cur.loc[mc.values, "domain"].nunique()))
    th = th.assign(gdelt_rise=rise, gdelt_sites=sites)
    th["confirmed"] = (th["gdelt_rise"] >= np.log(2)) & (th["gdelt_sites"] >= 20)
    return th


def build(asof: pd.Timestamp | None = None) -> dict:
    asof = (asof or pd.Timestamp.today()).normalize()
    start = (asof - pd.Timedelta(days=7 + 7 * BASE_WEEKS + 1)).strftime("%Y-%m-%d")
    a = article_rows(start)
    off = official_rows(start)
    heat = sector_heat(a, off, asof)
    sc = stock_scores(a, asof)
    th = themes(a, asof)
    try:
        th = gdelt_confirm(th, asof)
        if th["confirmed"].notna().any():     # confirmed across sources first
            th = th.sort_values(["confirmed", "score"], ascending=False).reset_index(drop=True)
    except Exception as e:   # noqa: BLE001
        log.warning("gdelt check failed: %s", e)
    store.save_table(heat, "news_sector_heat")
    store.save_table(sc, "news_scores")
    store.save_table(th, "news_themes")
    recent = off[off["day"] == asof] if len(off) else off
    store.save_table(recent.drop_duplicates(["title", "sector"]) if len(recent) else recent, "news_official_recent")
    from .news_page import render
    from .settings import DATA_DIR
    page = DATA_DIR / "site" / "news_he.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(render(asof), encoding="utf-8")
    log.info("news themes as of %s: %d articles x stocks, hottest %s", asof.date(), len(a),
             heat.sort_values("heat", ascending=False)["sector"].head(3).tolist())
    return {"rows": len(a)}


# ---------------------------------------------------------------- study (control)
def _t(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.mean() / (x.std() / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else np.nan


def study(start: str = "2021-04-01") -> dict:
    """Weekly: does a hot sector beat SPY next 1 / 4 weeks; does a high news
    score beat its sector next 4 weeks. Control only."""
    a = article_rows("2021-01-01")
    off = official_rows("2021-01-01")
    px = ms._prices()                      # log adj close, SPY and sector ETFs
    fridays = pd.date_range(start, px.index.max() - pd.Timedelta(days=28), freq="W-FRI")
    rows = []
    trade = px.index

    def at(d):
        i = trade.searchsorted(d, side="right") - 1
        return trade[i] if i >= 0 else None
    for f in fridays:
        h = sector_heat(a, off, f)
        d0 = at(f)
        d1, d4 = at(f + pd.Timedelta(days=7)), at(f + pd.Timedelta(days=28))
        for r in h.itertuples():
            etf = SECTOR_ETF[r.sector]
            if etf not in px or d0 is None:
                continue
            ex1 = (px.loc[d1, etf] - px.loc[d0, etf] - (px.loc[d1, "SPY"] - px.loc[d0, "SPY"])) * 100
            ex4 = (px.loc[d4, etf] - px.loc[d0, etf] - (px.loc[d4, "SPY"] - px.loc[d0, "SPY"])) * 100
            rows.append(dict(week=f, sector=r.sector, heat=r.heat, breadth=r.breadth,
                             tone=r.tone_7d - (r.tone_base if r.tone_base == r.tone_base else 0),
                             ex1=ex1, ex4=ex4))
    s = pd.DataFrame(rows)
    s["rank"] = s.groupby("week")["heat"].rank(ascending=False)
    s["hot"] = s["rank"] <= 3
    s["period"] = np.where(s["week"] < "2024-01-01", "2021-23", "2024-26")
    store.save_table(s, "news_study_sectors")
    out = {}
    for per, g in [("all", s)] + list(s.groupby("period")):
        wk = g.groupby(["week", "hot"])[["ex1", "ex4"]].mean().unstack()
        d1 = wk[("ex1", True)] - wk[("ex1", False)]
        d4 = (wk[("ex4", True)] - wk[("ex4", False)]).iloc[::4]     # non-overlapping
        out[f"sector_{per}"] = dict(weeks=int(len(wk)), hot_minus_rest_1w=round(float(d1.mean()), 3),
                                    t_1w=round(_t(d1), 2), hit_1w=round(float((d1 > 0).mean()), 3),
                                    hot_minus_rest_4w=round(float(d4.mean()), 3), t_4w=round(_t(d4), 2))
    # stocks: top fifth of news score vs bottom fifth within the sector, next 4 weeks
    w = store.load_table("bt_prices_week", columns=["code", "date", "adj_close"])
    w = w[w["date"] >= pd.Timestamp(start) - pd.Timedelta(days=14)]
    w = w.pivot_table(index="date", columns="code", values="adj_close")
    lw = np.log(w)
    srows = []
    for f in fridays[::4]:
        sc = stock_scores(a, f)
        i0 = lw.index.searchsorted(f, side="right") - 1
        i4 = lw.index.searchsorted(f + pd.Timedelta(days=28), side="right") - 1
        if i0 < 0 or i4 <= i0:
            continue
        ret = (lw.iloc[i4] - lw.iloc[i0]) * 100
        sc["ret4"] = sc["ticker"].str.replace(".", "-", regex=False).map(ret)
        sc = sc[sc["ret4"].notna() & (sc["articles_7d"] > 0)]
        sc["ex4"] = sc["ret4"] - sc.groupby("sector")["ret4"].transform("median")
        sc["q"] = sc.groupby("sector")["news_score"].transform(lambda x: pd.qcut(x.rank(method="first"), 5,
                                                                                    labels=False) if len(x) >= 10 else np.nan)
        sc["tone_q"] = sc.groupby("sector")["tone_7d"].transform(lambda x: pd.qcut(x.rank(method="first"), 5,
                                                                                    labels=False) if x.notna().sum() >= 10 else np.nan)
        srows.append(dict(week=f, top=sc.loc[sc["q"] == 4, "ex4"].mean(), bottom=sc.loc[sc["q"] == 0, "ex4"].mean(),
                          tone_top=sc.loc[sc["tone_q"] == 4, "ex4"].mean(),
                          tone_bottom=sc.loc[sc["tone_q"] == 0, "ex4"].mean(), n=len(sc)))
    st = pd.DataFrame(srows)
    store.save_table(st, "news_study_stocks")
    for per, g in [("all", st), ("2021-23", st[st["week"] < "2024-01-01"]), ("2024-26", st[st["week"] >= "2024-01-01"])]:
        d = g["top"] - g["bottom"]
        dt = g["tone_top"] - g["tone_bottom"]
        out[f"stocks_{per}"] = dict(periods=int(len(g)), news_top_minus_bottom_4w=round(float(d.mean()), 3),
                                    t=round(_t(d), 2), hit=round(float((d > 0).mean()), 3),
                                    tone_top_minus_bottom_4w=round(float(dt.mean()), 3), t_tone=round(_t(dt), 2))
    store.save_json(out, "news", "study.json")
    log.info("news study: %s", out)
    return out


def run(action: str | None) -> None:
    action = action or "build"
    if action == "build":
        build()
    elif action == "study":
        study()
    else:
        raise SystemExit("news-themes build|study")
