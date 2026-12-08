"""Stage 5b: Department of Defense contracts -> stocks, and a control study.

User's weight rule (2026-12-07): a contract counts by its size against the
company's revenue. Data: USAspending (table news_gov_contracts, new awards
of $7.5M+ from 2015).

Honest notes:
- `award_amount` is what is obligated TODAY (later changes included), not
  the amount announced on the day;
- DoD awards reach USAspending ~90 days late: usable for history and as
  delayed information, not as live news (the official daily contract page
  blocks automated reading);
- matching recipient names to listed companies is by name (+ a short list
  of well-known subsidiaries); private firms and most subsidiaries stay
  unmatched.

Run: python -m scanner news-contracts [match|study]
"""
from __future__ import annotations

import logging
import re

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger("scanner")

# well-known subsidiaries / old names -> listed parent (exchange code)
ALIASES = {
    "RTX": "RTX", "RAYTHEON": "RTX", "HII ": "HII", "PRATT & WHITNEY": "RTX", "PRATT AND WHITNEY": "RTX", "UNITED TECHNOLOGIES": "RTX",
    "COLLINS AEROSPACE": "RTX", "ROCKWELL COLLINS": "RTX", "SIKORSKY": "LMT", "LOCKHEED": "LMT",
    "ELECTRIC BOAT": "GD", "BATH IRON WORKS": "GD", "GULFSTREAM": "GD", "GENERAL DYNAMICS": "GD",
    "NATIONAL STEEL AND SHIPBUILDING": "GD", "BELL TEXTRON": "TXT", "BELL HELICOPTER": "TXT",
    "TEXTRON": "TXT", "HARRIS CORP": "LHX", "L3 TECHNOLOGIES": "LHX", "L-3 COMMUNICATIONS": "LHX",
    "L3HARRIS": "LHX", "AEROJET ROCKETDYNE": "LHX", "HUNTINGTON INGALLS": "HII", "NEWPORT NEWS SHIPBUILDING": "HII",
    "BOOZ ALLEN": "BAH", "SCIENCE APPLICATIONS INTERNATIONAL": "SAIC", "LEIDOS": "LDOS", "CACI": "CACI",
    "NORTHROP GRUMMAN": "NOC", "ORBITAL ATK": "NOC", "BOEING": "BA", "INSITU": "BA", "GENERAL ELECTRIC": "GE",
    "GE AVIATION": "GE", "HONEYWELL": "HON", "OSHKOSH": "OSK", "PALANTIR": "PLTR", "KBR": "KBR",
    "PARSONS": "PSN", "V2X": "VVX", "VECTRUS": "VVX", "AMENTUM": "AMTM", "MERCURY SYSTEMS": "MRCY",
    "KRATOS": "KTOS", "AEROVIRONMENT": "AVAV", "BWX": "BWXT", "BAE SYSTEMS": None, "FLUOR": "FLR",
    "JACOBS": "J", "AECOM": "ACM", "MCKESSON": "MCK", "CARDINAL HEALTH": "CAH", "HUMANA": "HUM",
    "HEALTH NET": "CNC", "CENTENE": "CNC", "UNITEDHEALTH": "UNH", "OPTUM": "UNH", "MICROSOFT": "MSFT",
    "AMAZON WEB SERVICES": "AMZN", "ORACLE": "ORCL", "DELL": "DELL", "HEWLETT PACKARD": "HPE",
    "ACCENTURE": "ACN", "IBM": "IBM", "INTERNATIONAL BUSINESS MACHINES": "IBM", "SPACE EXPLORATION": None,
    "ANDURIL": None, "CURTISS-WRIGHT": "CW", "MOOG": "MOG-A", "HEICO": "HEI", "TRANSDIGM": "TDG",
    "HOWMET": "HWM", "ALLISON TRANSMISSION": "ALSN", "CATERPILLAR": "CAT", "CUMMINS": "CMI",
    "FORD MOTOR": "F", "GENERAL MOTORS": "GM", "AM GENERAL": None, "TRIUMPH": "TGI", "SPIRIT AEROSYSTEMS": "SPR",
    "VIASAT": "VSAT", "IRIDIUM": "IRDM", "MAXAR": None, "CUBIC": None, "TELEDYNE": "TDY",
    "MAXIMUS": "MMS", "ICF": "ICFI", "SAIC": "SAIC", "AT&T": "T", "VERIZON": "VZ", "LUMEN": "LUMN",
    "EXXON": "XOM", "VALERO": "VLO", "MARATHON PETROLEUM": "MPC", "PHILLIPS 66": "PSX", "WORLD FUEL": "WKC",
    "WORLD KINECT": "WKC", "SYSCO": "SYY", "PFIZER": "PFE", "MODERNA": "MRNA", "EMERGENT": "EBS",
    "AMERICAN INTERNATIONAL CONTRACTORS": None, "CARTER'S CONTRACTING": None, "CARTER S CONTRACTING": None,
    "NOVA GROUP": None, "GRANITE CONSTRUCTION": "GVA", "TUTOR PERINI": "TPC", "MASTEC": "MTZ", "QUANTA": "PWR",
}
SUFFIX = (r"\b(?:the|inc|incorporated|corp|corporation|co|company|llc|l\.?l\.?c|ltd|limited|lp|l\.?p|plc|"
          r"holdings?|group|n\.?v|s\.?a|ag|se|class [a-z]|new|del|de)\b")


def norm(name: str) -> str:
    s = str(name).upper().replace("&AMP;", "&")
    s = re.sub(SUFFIX, " ", s, flags=re.I)
    s = re.sub(r"[^A-Z0-9& -]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _companies() -> pd.DataFrame:
    m = store.load_table("bt_cik_map", columns=["code", "name", "cik", "first_price", "last_price"])
    m["core"] = m["name"].map(norm)
    m = m[m["core"].str.len() >= 3]
    return m.drop_duplicates("core")


def match() -> pd.DataFrame:
    c = store.load_table("news_gov_contracts")
    comp = _companies()
    cores = sorted(comp["core"], key=len, reverse=True)
    by_core = comp.set_index("core")["code"].to_dict()
    cik_of = store.load_table("bt_cik_map", columns=["code", "cik"]).drop_duplicates("code").set_index("code")["cik"]
    alias = sorted(ALIASES.items(), key=lambda kv: -len(kv[0]))
    out = {}
    for r in c["recipient_name"].dropna().unique():
        n = norm(r)
        code = how = None
        for k, v in alias:
            if n.startswith(norm(k)) or n.startswith(k):
                code, how = v, "alias"
                break
        if how is None:
            # a one-word name (ROGERS, UNIVERSAL, VECTOR...) must match exactly;
            # two words or more may be followed by more words (a unit's name)
            for core in cores:
                if n == core or (" " in core and n.startswith(core + " ")):
                    code, how = by_core[core], "name"
                    break
        out[r] = (code, how)
    c["code"] = c["recipient_name"].map(lambda x: out.get(x, (None, None))[0])
    c["match"] = c["recipient_name"].map(lambda x: out.get(x, (None, None))[1])
    # the company must have been listed on the award date (old names reused)
    span = comp.drop_duplicates("code").set_index("code")[["first_price", "last_price"]]
    fp, lp = c["code"].map(span["first_price"]), c["code"].map(span["last_price"])
    ok = c["code"].isna() | c["match"].eq("alias") | (
        (c["start_date"] >= fp) & (c["start_date"] <= lp + pd.Timedelta(days=31)))
    c.loc[~ok, ["code", "match"]] = None
    c["cik"] = c["code"].map(cik_of)
    # revenue known at the time: latest TTM revenue with period end >= 75 days before the award
    # today's companies (fundamentals_pit) + the backtest's delisted ones
    f = pd.concat([store.load_table(t, columns=["cik", "period_end", "ttm_revenue"])
                   for t in ("fundamentals_pit", "fundamentals_pit_bt")]).dropna()
    f = f[f["ttm_revenue"] > 0].drop_duplicates(["cik", "period_end"])
    f["known"] = (f["period_end"] + pd.Timedelta(days=75)).astype("datetime64[us]")
    f = f.sort_values("known")
    c = c.sort_values("start_date")
    c["start_date"] = c["start_date"].astype("datetime64[us]")
    m = c[c["cik"].notna()].copy()
    m["cik"] = m["cik"].astype(f["cik"].dtype)
    m = pd.merge_asof(m, f[["cik", "known", "ttm_revenue"]], left_on="start_date", right_on="known", by="cik")
    c = c.merge(m[["award_id", "ttm_revenue"]], on="award_id", how="left")
    c["size_vs_revenue"] = c["award_amount"] / c["ttm_revenue"]
    for k in ("code", "match"):
        c[k] = c[k].astype("string")
    store.save_table(c, "news_contracts_matched")
    mm = c["code"].notna()
    log.info("contracts matched: %d of %d awards (%.0f%% of dollars) to %d listed companies",
             int(mm.sum()), len(c), 100 * c.loc[mm, "award_amount"].sum() / c["award_amount"].sum(),
             c.loc[mm, "code"].nunique())
    return c


def study() -> dict:
    """Stock move vs SPY around the award day, by size against revenue.
    Control only. Award day = start date (the Department announces awards of
    $7.5M+ on the day, after the close -> reaction from the next day)."""
    c = store.load_table("news_contracts_matched")
    c = c[c["code"].notna() & c["size_vs_revenue"].notna()]
    px = store.load_table("bt_prices", columns=["date", "code", "adj_close"])
    px = px[px["code"].isin(set(c["code"]) | {"SPY"})]
    spy = store.load_table("bt_benchmarks", columns=["date", "code", "adj_close"])
    spy = spy[spy["code"] == "SPY"]
    p = pd.concat([px, spy]).drop_duplicates(["date", "code"]).pivot_table(
        index="date", columns="code", values="adj_close")
    lp = np.log(p)
    idx = lp.index
    rows = []
    for r in c.itertuples():
        if r.code not in lp:
            continue
        i0 = idx.searchsorted(r.start_date)          # award day (reaction from the next day)
        if i0 < 1 or i0 + 20 >= len(idx):
            continue
        base = lp.iloc[i0]
        res = {}
        for h in (1, 5, 20):
            res[f"ex{h}"] = ((lp[r.code].iloc[i0 + h] - base[r.code]) - (lp["SPY"].iloc[i0 + h] - base["SPY"])) * 100
        res["pre5"] = ((base[r.code] - lp[r.code].iloc[i0 - 5]) - (base["SPY"] - lp["SPY"].iloc[i0 - 5])) * 100 \
            if i0 >= 5 else np.nan
        rows.append(dict(award_id=r.award_id, code=r.code, date=r.start_date, size=r.size_vs_revenue, **res))
    s = pd.DataFrame(rows).dropna(subset=["ex1"])
    s["bucket"] = pd.cut(s["size"], [0, 0.005, 0.02, 0.05, np.inf], labels=["<0.5%", "0.5-2%", "2-5%", ">5%"])
    store.save_table(s, "news_contracts_study")
    out = {}
    for b, g in s.groupby("bucket", observed=True):
        d = {"n": int(len(g))}
        for k in ("pre5", "ex1", "ex5", "ex20"):
            x = g[k].dropna()
            d[k] = round(float(x.mean()), 3)
            d[f"t_{k}"] = round(float(x.mean() / (x.std() / np.sqrt(len(x)))), 2) if len(x) > 2 else None
        out[str(b)] = d
    store.save_json(out, "news", "contracts_study.json")
    log.info("contracts study: %s", out)
    return out


def run(action: str | None) -> None:
    action = action or "match"
    if action == "match":
        match()
    elif action == "study":
        match()
        study()
        from_news()
        study_news()
    elif action == "news":
        from_news()
    else:
        raise SystemExit("news-contracts match|study|news")


# ---------------------------------------------------------------- live: contracts in the news
# The official daily contract list (war.gov) blocks automated reading and the
# USAspending data come ~90 days late, but large awards are reported in the
# news the same day (company press releases, Reuters, Yahoo...). Free, live.
NEWS_AGENCY = (r"(?:army|navy|air force|space force|marine|pentagon|department of (?:defense|war)|\bdod\b|"
               r"missile defense|darpa|military|defen[cs]e|homeland security|nasa)")
NEWS_ACTION = r"(?:award|win|wins|won|secur|land|receiv|snag|bag|book|select|get|gets|nab)"
NEWS_CONTRACT = r"(?:contract|task order|delivery order|order|deal|agreement|idiq)"
NEWS_AMOUNT = r"(?<![A-Z])\$\s?(\d+(?:[.,]\d+)?)\s?(billion|million|bn|mn|b|m)\b"
NEWS_SKIP = r"(?:revenue|outlook|guidance|backlog|earnings|quarter|forecast|budget|bought|sold|stake|shares of)"
W_CONTRACT_MAX = 5.0


def _amount(title: str) -> float | None:
    m = re.search(NEWS_AMOUNT, title, re.I)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * (1e9 if m.group(2).lower() in ("billion", "bn", "b") else 1e6)


def from_news(start: str = "2021-01-01") -> pd.DataFrame:
    """Contract awards reported in the EODHD news: ticker, amount, size vs
    revenue known then. The first article per (ticker, amount) in 10 days."""
    from . import news
    d = news.load(start, columns=["link", "date", "title", "symbols"]).drop_duplicates("link")
    t = d["title"].fillna("")
    m = (t.str.contains(NEWS_AGENCY, case=False, regex=True) & t.str.contains(NEWS_ACTION, case=False, regex=True)
         & t.str.contains(NEWS_CONTRACT, case=False, regex=True) & t.str.contains(NEWS_AMOUNT, case=False, regex=True)
         & ~t.str.contains(NEWS_SKIP, case=False, regex=True))
    d = d[m].copy()
    d["amount"] = d["title"].map(_amount)
    # the company: a listed name in the title, else the only US ticker listed
    u = store.load_table("valuation_latest", columns=["ticker", "name", "cik"])
    u["core"] = u["name"].map(norm)
    u["first"] = u["core"].str.split().str[0]
    u["sym"] = u["ticker"].str.replace(".", "-", regex=False) + ".US"

    def pick(r):
        us = [s for s in str(r.symbols).split(",") if s.endswith(".US")]
        cand = u[u["sym"].isin(us)]
        title = norm(r.title)
        for x in cand.itertuples():
            if x.core and (title.startswith(x.core) or f" {x.core} " in f" {title} "
                           or (len(x.first) >= 4 and f" {x.first} " in f" {title} ")):
                return x.ticker
        for k, v in sorted(ALIASES.items(), key=lambda kv: -len(kv[0])):
            if v and norm(k) in title and v in set(cand["ticker"]):
                return v
        for x in cand.itertuples():          # the ticker itself in the title: "(LMT)"
            if re.search(rf"\b{re.escape(x.ticker)}\b", str(r.title)):
                return x.ticker
        return None
    d["ticker"] = [pick(r) for r in d.itertuples()]
    d = d[d["ticker"].notna() & d["amount"].notna()].sort_values("date")
    d["key"] = d["ticker"] + "|" + (d["amount"] / 1e6).round(0).astype(int).astype(str)
    d["gap"] = d.groupby("key")["date"].diff()
    d = d[d["gap"].isna() | (d["gap"] > pd.Timedelta(days=10))]
    # revenue known then
    d["cik"] = d["ticker"].map(u.set_index("ticker")["cik"]).astype("Int64")
    f = pd.concat([store.load_table(x, columns=["cik", "period_end", "ttm_revenue"])
                   for x in ("fundamentals_pit", "fundamentals_pit_bt")]).dropna()
    f = f[f["ttm_revenue"] > 0].drop_duplicates(["cik", "period_end"])
    f["known"] = (f["period_end"] + pd.Timedelta(days=75)).astype("datetime64[us]")
    f["cik"] = f["cik"].astype("Int64")
    d["date"] = d["date"].astype("datetime64[us]")
    d = pd.merge_asof(d.sort_values("date"), f.sort_values("known")[["cik", "known", "ttm_revenue"]],
                      left_on="date", right_on="known", by="cik")
    d["size_vs_revenue"] = d["amount"] / d["ttm_revenue"]
    d["weight"] = (1 + 20 * d["size_vs_revenue"].fillna(0)).clip(upper=W_CONTRACT_MAX)
    out = d[["link", "date", "ticker", "title", "amount", "ttm_revenue", "size_vs_revenue", "weight"]].reset_index(drop=True)
    out["ticker"] = out["ticker"].astype("string")
    store.save_table(out, "news_contract_news")
    log.info("contracts in the news since %s: %d awards, %d companies", start, len(out), out["ticker"].nunique())
    return out


def study_news() -> dict:
    """Stock vs SPY after a contract reported in the news, by size. The news
    time is UTC; an article after the US close moves the next day, so the
    reaction is measured from the close before the article's day."""
    c = store.load_table("news_contract_news").dropna(subset=["size_vs_revenue"])
    c["code"] = c["ticker"].str.replace(".", "-", regex=False)
    px = store.load_table("bt_prices", columns=["date", "code", "adj_close"])
    px = px[px["code"].isin(set(c["code"]))]
    spy = store.load_table("bt_benchmarks", columns=["date", "code", "adj_close"])
    p = pd.concat([px, spy[spy["code"] == "SPY"]]).drop_duplicates(["date", "code"]).pivot_table(
        index="date", columns="code", values="adj_close")
    lp = np.log(p)
    idx = lp.index
    rows = []
    for r in c.itertuples():
        if r.code not in lp:
            continue
        i0 = idx.searchsorted(r.date.normalize()) - 1      # close before the article's day
        if i0 < 5 or i0 + 20 >= len(idx):
            continue
        b = lp.iloc[i0]
        res = {f"ex{h}": ((lp[r.code].iloc[i0 + h] - b[r.code]) - (lp["SPY"].iloc[i0 + h] - b["SPY"])) * 100
               for h in (1, 2, 5, 20)}
        # tradable: buy at the first close AFTER the article (16:00 New York)
        et = r.date.tz_localize("UTC").tz_convert("America/New_York")
        day = pd.Timestamp(et.date())
        j = idx.searchsorted(day)
        if j < len(idx) and idx[j] == day and et.hour >= 16:
            j += 1
        if j + 20 < len(idx):
            e = lp.iloc[j]
            res.update({f"post{h}": ((lp[r.code].iloc[j + h] - e[r.code]) - (lp["SPY"].iloc[j + h] - e["SPY"])) * 100
                        for h in (1, 5, 20)})
        rows.append(dict(ticker=r.ticker, date=r.date, size=r.size_vs_revenue, **res))
    s = pd.DataFrame(rows).dropna(subset=["ex1"])
    s["bucket"] = pd.cut(s["size"], [0, 0.005, 0.02, 0.05, np.inf], labels=["<0.5%", "0.5-2%", "2-5%", ">5%"])
    store.save_table(s, "news_contract_news_study")
    out = {}
    for b, g in s.groupby("bucket", observed=True):
        d = {"n": int(len(g))}
        for k in ("ex1", "ex2", "ex5", "ex20", "post1", "post5", "post20"):
            x = g[k].dropna()
            d[k] = round(float(x.mean()), 3)
            d[f"t_{k}"] = round(float(x.mean() / (x.std() / np.sqrt(len(x)))), 2) if len(x) > 2 else None
        out[str(b)] = d
    store.save_json(out, "news", "contract_news_study.json")
    log.info("contract news study: %s", out)
    return out
