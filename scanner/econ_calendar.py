"""Page 3 (macro): the economic calendar without EODHD (user 2026-12-16:
keep the calendar after the EODHD Fundamentals cancel on 2027-01-02).

Sources (all free, unofficial; hosts allowed by the user 2026-12-16):
- Nasdaq (`api.nasdaq.com/api/calendar/economicevents`): actual, consensus,
  previous, history back to 2019. Quirks: the `date` asked returns the
  events of the day BEFORE; times are in fixed UTC-5 (no daylight saving).
  Consensus appears only a few days before a release.
- Forex Factory (`nfs.faireconomy.media/ff_calendar_thisweek.json`): this
  week only, consensus ("forecast") and impact; a second source.
- Yahoo (`yfinance.Calendars`): dates, times, actuals, previous, FOMC; NO
  consensus. Used for the dates further ahead.

`learn_map` matches Nasdaq rows to the EODHD series of the macro study by
date and values (actual and previous equal after a unit factor), so the
names map themselves; `compare` measures how often Nasdaq's consensus
equals EODHD's. `build` writes `econ_events` in the EODHD schema: EODHD rows
while they exist, Nasdaq / Forex Factory rows for anything newer, so the
study, board and page keep working after the cancel.

`python -m scanner econ [nasdaq|ff|yahoo|fred|fed|fomc|map|compare|fred-check|yahoo-check|build|all]`
(`fed` = the Fed's calendar of speeches / minutes: `econ_others.py`)
(`fred` / `fomc` / the projected dates: `econ_schedule.py`)
"""
from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

from . import store
from .settings import CONFIG_DIR, RAW_DIR

log = logging.getLogger("scanner")

NASDAQ_URL = "https://api.nasdaq.com/api/calendar/economicevents?date={d}"
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
NASDAQ_UTC_OFFSET = 5            # hours: Nasdaq's times are fixed UTC-5
FACTORS = (1.0, 1e3, 1e-3, 1e6, 1e-6, 1e9, 1e-9)
MAP_PATH = CONFIG_DIR / "econ_name_map.csv"
MIN_MATCHES = 5                  # a name -> series link needs this many matched releases


def num(s) -> float:
    """'3.65M' -> 3.65e6, '1,720K' -> 1.72e6, '0.4%' -> 0.4, '&nbsp;' -> NaN."""
    if s is None:
        return np.nan
    s = str(s).replace("&nbsp;", "").replace(",", "").strip()
    if not s:
        return np.nan
    m = re.fullmatch(r"([-+]?\d*\.?\d+)\s*([KMBT%]?)", s, flags=re.I)
    if not m:
        return np.nan
    v = float(m.group(1))
    return v * {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}.get(m.group(2).upper(), 1.0)


def _is_pct(s) -> bool:
    return isinstance(s, str) and s.strip().endswith("%")


# ---------------------------------------------------------------- Nasdaq

def nasdaq_day(day: pd.Timestamp, session: requests.Session | None = None) -> list[dict]:
    q = (day + pd.Timedelta(days=1)).strftime("%Y-%m-%d")      # their date is shifted by one day
    s = session or requests
    for attempt in range(3):
        try:
            r = s.get(NASDAQ_URL.format(d=q), headers=HEADERS, timeout=30)
            rows = ((r.json().get("data") or {}).get("rows") or [])
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                log.warning("Nasdaq %s: %s", day.date(), e)
                return []
            time.sleep(2 * (attempt + 1))
    out = []
    for x in rows:
        if x.get("country") != "United States":
            continue
        t = str(x.get("gmt") or "")
        hh, mm = (int(t[:2]), int(t[3:5])) if re.fullmatch(r"\d\d:\d\d", t) else (12, 0)
        out.append({"date": day + pd.Timedelta(hours=hh + NASDAQ_UTC_OFFSET, minutes=mm),
                    "name": str(x.get("eventName") or "").strip(),
                    "pct": _is_pct(x.get("actual")) or _is_pct(x.get("previous")) or _is_pct(x.get("consensus")),
                    "actual": num(x.get("actual")), "consensus": num(x.get("consensus")),
                    "previous": num(x.get("previous"))})
    return out


def nasdaq(start: str | pd.Timestamp, end: str | pd.Timestamp, merge: bool = True) -> pd.DataFrame:
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize())
    sess = requests.Session()
    # one request first: when the site does not answer, waiting for every day
    # cost 23 minutes and the step still looked fine (2026-12-28)
    try:
        sess.get(NASDAQ_URL.format(d=days[-1].strftime("%Y-%m-%d")), headers=HEADERS, timeout=30).json()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Nasdaq calendar does not answer: {e}") from e
    with ThreadPoolExecutor(4) as pool:
        res = list(pool.map(lambda d: nasdaq_day(d, sess), days))
    new = pd.DataFrame([r for rows in res for r in rows])
    if new.empty:
        return new
    new["fetched"] = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    if merge and store.has_table("econ_nasdaq"):
        old = store.load_table("econ_nasdaq")
        # keep every consensus ever seen: rows that differ are history, same rows collapse
        new = pd.concat([old, new], ignore_index=True)
    new = new.drop_duplicates(["date", "name", "pct", "actual", "consensus", "previous"], keep="first")
    store.save_table(new.sort_values(["date", "name"]).reset_index(drop=True), "econ_nasdaq")
    log.info("Nasdaq calendar: %d rows (%s .. %s)", len(new), new.date.min().date(), new.date.max().date())
    return new


# ---------------------------------------------------------------- Forex Factory

def ff() -> pd.DataFrame:
    r = requests.get(FF_URL, headers=HEADERS, timeout=30)
    rows = [x for x in r.json() if x.get("country") == "USD"]
    d = pd.DataFrame([{"date": pd.Timestamp(x["date"]).tz_convert("UTC").tz_localize(None),
                       "name": x.get("title", "").strip(), "impact": x.get("impact"),
                       "pct": _is_pct(x.get("forecast")) or _is_pct(x.get("previous")),
                       "consensus": num(x.get("forecast")), "previous": num(x.get("previous"))}
                      for x in rows])
    d["fetched"] = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    if store.has_table("econ_ff"):
        d = pd.concat([store.load_table("econ_ff"), d], ignore_index=True)
    d = d.drop_duplicates(["date", "name", "consensus", "previous"], keep="first")
    store.save_table(d.reset_index(drop=True), "econ_ff")
    log.info("Forex Factory: %d rows stored", len(d))
    return d


# ---------------------------------------------------------------- Yahoo (dates ahead)

def yahoo(start: str | pd.Timestamp, end: str | pd.Timestamp) -> pd.DataFrame:
    import yfinance as yf
    out = []
    cal = yf.Calendars()                       # one object: one crumb for every day
    for d in pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()):
        e = None
        for attempt in range(3):
            try:
                e = cal.get_economic_events_calendar(start=d.strftime("%Y-%m-%d"),
                                                     end=(d + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                                                     limit=100, force=True)
                break
            except Exception as ex:  # noqa: BLE001
                if attempt == 2:
                    log.warning("Yahoo calendar %s: %s", d.date(), ex)
                time.sleep(3 * (attempt + 1))
        if e is None:
            continue
        if len(e) >= 100:                       # a page holds 100 rows: read the following ones
            pages = [e]
            try:
                while len(pages[-1]) >= 100 and len(pages) < 5:
                    pages.append(cal.get_economic_events_calendar(
                        start=d.strftime("%Y-%m-%d"), end=(d + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                        limit=100, offset=100 * len(pages), force=True))
            except Exception as ex:  # noqa: BLE001
                log.warning("Yahoo calendar %s: only %d rows, some events may be missing: %s", d.date(),
                            100 * len(pages), ex)
            e = pd.concat([p for p in pages if len(p)])
        e = e.reset_index()
        if "Region" in e:                       # an empty day has no columns
            out.append(e[e["Region"].eq("US")])
        time.sleep(0.3)
    if not out:
        return pd.DataFrame()
    y = pd.concat(out, ignore_index=True)
    y["date"] = pd.to_datetime(y["Event Time"], utc=True).dt.tz_localize(None)
    y = y.rename(columns={"Event": "name", "For": "period", "Actual": "actual", "Last": "previous"})
    y = y[["date", "name", "period", "actual", "previous"]].drop_duplicates(["date", "name"])
    if store.has_table("econ_yahoo"):
        old = store.load_table("econ_yahoo")
        # Yahoo deletes past days after ~2 weeks: a result once seen stays
        old = old[(old.date < y.date.min()) | (old.date > y.date.max() + pd.Timedelta(days=1)) | old.actual.notna()]
        y = pd.concat([old, y], ignore_index=True)
        y = y.assign(_a=y.actual.notna()).sort_values("_a", kind="stable").drop(columns="_a") \
             .drop_duplicates(["date", "name"], keep="last")
    store.save_table(y.sort_values("date").reset_index(drop=True), "econ_yahoo")
    log.info("Yahoo calendar: %d US rows", len(y))
    return y


# ---------------------------------------------------------------- name map

# Until 2025-09 EODHD kept the level (millions) and the % change of these two
# releases under ONE name, sometimes a % result next to a level consensus
# (found 2026-12-30). Nasdaq keeps them apart since 2019, consensus included:
# those EODHD rows are dropped and Nasdaq's two rows are used.
MIXED = ("New Home Sales", "Building Permits")
MIXED_MAP = pd.DataFrame([{"name": t, "pct": p, "series": t + (" (mom)" if p else ""), "factor": 1.0 if p else 1e-6}
                          for t in MIXED for p in (False, True)])


def _drop_mixed(e: pd.DataFrame) -> pd.DataFrame:
    return e[~(e.type.isin(MIXED) & e.comparison.isna() & e.unit.isna() & e.scale.isna())]


def _eodhd_us() -> pd.DataFrame:
    e = store.load_table("eodhd_econ_events")
    e = _drop_mixed(e[e.country.eq("US")]).copy()
    e["type"] = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False)
    e["series"] = e.type + np.where(e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
    e["date"] = pd.to_datetime(e.date)
    return e


def _close(a, b) -> np.ndarray:
    a, b = np.asarray(a, float), np.asarray(b, float)
    return np.isfinite(a) & np.isfinite(b) & (np.abs(a - b) <= np.maximum(1e-9, 0.006 * np.abs(b)))


def match_rows(n: pd.DataFrame, e: pd.DataFrame) -> pd.DataFrame:
    """Nasdaq rows matched to EODHD rows: same UTC hour (+-1 h for clock
    quirks), actual and previous equal after one unit factor."""
    n = n.dropna(subset=["actual", "previous"]).copy()
    e = e.dropna(subset=["actual", "previous"]).copy()
    n["day"], e["day"] = n.date.dt.normalize(), e.date.dt.normalize()
    m = n.reset_index().merge(e[["day", "date", "series", "actual", "previous", "estimate"]]
                              .rename(columns={"date": "date_e", "actual": "a_e", "previous": "p_e"}), on="day")
    m = m[(m.date - m.date_e).abs() <= pd.Timedelta(hours=1)]
    best = []
    for f in FACTORS:
        ok = _close(m.actual * f, m.a_e) & _close(m.previous * f, m.p_e)
        best.append(m[ok].assign(factor=f))
    return pd.concat(best, ignore_index=True).drop_duplicates(["index", "series"])


def learn_map() -> pd.DataFrame:
    n, e = store.load_table("econ_nasdaq"), _eodhd_us()
    m = match_rows(n, e)
    g = m.groupby(["name", "pct", "series", "factor"]).size().rename("matches").reset_index()
    tot = n.dropna(subset=["actual"]).groupby(["name", "pct"]).size().rename("rows")
    g = g.join(tot, on=["name", "pct"])
    g = g[g.matches >= MIN_MATCHES].sort_values(["series", "matches"], ascending=[True, False])
    # one Nasdaq name per EODHD series: the one that matched most often
    g = g.drop_duplicates("series")
    g["share"] = (g.matches / g.rows).round(3)
    MAP_PATH.parent.mkdir(parents=True, exist_ok=True)
    g.to_csv(MAP_PATH, index=False)
    log.info("Econ name map: %d EODHD series linked to Nasdaq names -> %s", len(g), MAP_PATH)
    return g


# ---------------------------------------------------------------- control vs EODHD

def compare(since: str = "2019-01-01") -> dict:
    """How often Nasdaq's consensus equals EODHD's, per study series."""
    n, e = store.load_table("econ_nasdaq"), _eodhd_us()
    n = n[n.date >= since]
    m = match_rows(n, e)
    m = m[m.estimate.notna()]
    m["same"] = _close(m.consensus * m.factor, m.estimate)
    m["has"] = m.consensus.notna()
    summ = store.load_table("macro_event_summary")
    m = m[m.series.isin(summ.series)]
    by = m.groupby("series").agg(n=("same", "size"), has_consensus=("has", "mean"), same=("same", "mean"))
    by["diff_median"] = m[m.has & ~m.same].assign(
        d=lambda x: (x.consensus * x.factor - x.estimate).abs()).groupby("series")["d"].median()
    rep = {"since": since, "matched_rows": int(len(m)), "has_consensus": round(float(m.has.mean()), 3),
           "same_when_both": round(float(m[m.has].same.mean()), 3),
           "series": by.round(3).reset_index().to_dict("records")}
    path = RAW_DIR / "checks" / "econ_consensus_vs_eodhd.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    json.dump(rep, open(path, "w"), indent=1, default=str)
    log.info("Consensus check: %d releases, Nasdaq has a consensus in %.0f%%, equal to EODHD in %.0f%% of those",
             rep["matched_rows"], 100 * rep["has_consensus"], 100 * rep["same_when_both"])
    return rep


# ---------------------------------------------------------------- combined table

def _ff_fill(rows: pd.DataFrame) -> pd.DataFrame:
    """Fill a missing Nasdaq consensus from Forex Factory: same time, same
    previous value after a unit factor."""
    if not store.has_table("econ_ff") or rows.empty:
        return rows
    f = store.load_table("econ_ff").sort_values("fetched").drop_duplicates(["date", "name"], keep="last")
    f = f.dropna(subset=["consensus", "previous"])
    need = rows[rows.consensus.isna() & rows.previous.notna()]
    if need.empty or f.empty:
        return rows
    m = need.reset_index().merge(f[["date", "consensus", "previous"]].rename(
        columns={"consensus": "c_ff", "previous": "p_ff"}), on="date")
    for fac in FACTORS:
        ok = m[_close(m.p_ff * fac, m.previous)]
        for _, r in ok.iterrows():
            if pd.isna(rows.at[r["index"], "consensus"]):
                rows.at[r["index"], "consensus"] = r.c_ff * fac
                rows.at[r["index"], "consensus_src"] = "forexfactory"
    return rows


def _exact_names(mp: pd.DataFrame) -> pd.DataFrame:
    """A Nasdaq name that IS a study series' name belongs to that series only
    (the learned map also linked "S&P Global Services PMI" to the composite and
    flash series by coincidence of values, and the real releases were lost)."""
    if not (store.has_table("macro_event_summary") and store.has_table("econ_nasdaq")):
        return mp
    names = store.load_table("econ_nasdaq", columns=["name", "pct"]).drop_duplicates()
    summ = {x.lower(): x for x in store.load_table("macro_event_summary").series}
    ex = names[names.name.str.lower().isin(summ)].copy()
    if ex.empty:
        return mp
    ex["series"] = ex.name.str.lower().map(summ)
    # keep an exact-name link only when the values agree with EODHD (unit factor
    # found, >= 80% of >= 5 shared releases equal); "Housing Starts" is in
    # millions at Nasdaq and the same-name row can be another measure
    n = store.load_table("econ_nasdaq").dropna(subset=["actual"])
    n["day"] = n.date.dt.normalize()
    e = _eodhd_us().dropna(subset=["actual"])
    e["day"] = e.date.dt.normalize()
    keep = []
    for i, r in ex.iterrows():
        a = n[(n.name == r["name"]) & (n.pct == r.pct)].merge(
            e[e.series == r.series][["day", "actual"]].rename(columns={"actual": "a_e"}), on="day")
        best = max(((f, float(np.mean(_close(a.actual * f, a.a_e)))) for f in FACTORS), key=lambda x: x[1]) \
            if len(a) >= 5 else (None, 0.0)
        if best[1] >= 0.8:
            ex.at[i, "factor"] = best[0]
            keep.append(i)
    ex = ex.loc[keep]
    mp = mp[~mp.name.isin(ex.name) & ~mp.series.isin(ex.series)]
    return pd.concat([mp, ex], ignore_index=True)


def nasdaq_series() -> pd.DataFrame:
    """Nasdaq rows named as the study series, in EODHD units. A name shared
    by two series (CPI mom / yoy) is resolved by the previous value."""
    if not MAP_PATH.exists() or not store.has_table("econ_nasdaq"):
        return pd.DataFrame()
    mp = _exact_names(pd.read_csv(MAP_PATH))
    mp = pd.concat([mp[~mp.name.isin(MIXED) & ~mp.series.isin(MIXED_MAP.series)], MIXED_MAP], ignore_index=True)
    n = store.load_table("econ_nasdaq").sort_values("fetched")
    # the latest view of every release (actual / consensus filled in later)
    n = n.drop_duplicates(["date", "name", "pct", "previous"], keep="last")
    n["rid"] = np.arange(len(n))
    n = n.merge(mp[["name", "pct", "series", "factor"]], on=["name", "pct"])
    for c in ("actual", "consensus", "previous"):
        n[c] = n[c] * n["factor"]
    n["consensus_src"] = np.where(n.consensus.notna(), "nasdaq", None)
    # only the series of the macro study
    if store.has_table("macro_event_summary"):
        n = n[n.series.isin({*store.load_table("macro_event_summary").series, *MIXED_MAP.series})]
    # shared names (CPI mom / yoy): keep the candidate whose last known actual
    # (EODHD, or an earlier build of econ_events) equals this row's previous
    multi = n.groupby("rid").series.transform("nunique") > 1
    if multi.any():
        src = _eodhd_us()[["series", "date", "actual"]]
        if store.has_table("econ_events"):
            old = store.load_table("econ_events", columns=["type", "date", "actual", "source"])
            old = old[old.source.ne("eodhd")].rename(columns={"type": "series"})[["series", "date", "actual"]]
            src = pd.concat([src, old], ignore_index=True)
        hist = src.dropna(subset=["actual"]).sort_values("date")
        groups = {k: g for k, g in hist.groupby("series")}
        dist = pd.Series(np.inf, index=n.index)
        for i, r in n[multi].iterrows():
            h = groups.get(r.series)
            if h is None or pd.isna(r.previous):
                continue
            h = h[h.date < r.date - pd.Timedelta(days=5)]
            if len(h):
                last = h.actual.iloc[-1]
                dist[i] = abs(last - r.previous) / max(abs(last), abs(r.previous), 0.1)
        # per Nasdaq row: the candidate series whose last actual is closest (revisions allowed: <= 10%)
        best = dist[multi].groupby(n.loc[multi, "rid"]).idxmin()
        ok = [i for i in best if dist[i] <= 0.10]
        n = n[~multi | n.index.isin(ok)]
    n = _ff_fill(n)
    return n[["date", "series", "actual", "consensus", "previous", "consensus_src"]]


def _mask_key(ex: Exception) -> str:
    from .econ_schedule import _mask
    return _mask(str(ex))


def _results(e: pd.DataFrame) -> pd.DataFrame:
    """Results from FRED / Yahoo where no calendar gave them (user 2026-12-30)."""
    try:
        from . import econ_actuals
        return econ_actuals.fill(e)
    except Exception as ex:  # noqa: BLE001
        log.error("results from FRED / Yahoo skipped: %s", _mask_key(ex))
        return e


def _fresh_previous(e: pd.DataFrame) -> pd.DataFrame:
    """A coming release listed before the last result came out still shows the
    result before it as `previous`: move it to the last result. Any other
    difference stays (the source may carry a revision)."""
    from .econ_schedule import _series_days
    s = _series_days(e)
    done = s[s.actual.notna()].sort_values("day").drop_duplicates(["series", "day"], keep="last")
    last2 = {k: g for k, g in done.groupby("series").tail(2).groupby("series") if len(g) == 2}
    e = e.copy()
    for r in s[s.actual.isna() & s.previous.notna() & s.series.isin(last2)].itertuples():
        before, last = last2[r.series].actual
        if r.day > last2[r.series].day.iloc[-1] and _close(r.previous, before):
            e.at[r.Index, "previous"] = last
    return e


def build() -> pd.DataFrame:
    """`econ_events` (EODHD schema, US): EODHD rows with an actual win;
    otherwise the Nasdaq row (+ Forex Factory consensus) for that series and day."""
    e = store.load_table("eodhd_econ_events")
    e = _drop_mixed(e[e.country.eq("US")]).copy()
    e["date"] = pd.to_datetime(e.date)
    e["source"] = "eodhd"
    n = nasdaq_series()
    if not n.empty:
        ee = _eodhd_us()
        have = ee[ee.actual.notna()].assign(day=lambda x: x.date.dt.normalize())[["series", "day"]]
        n["day"] = n.date.dt.normalize()
        n = n.merge(have.drop_duplicates().assign(_e=1), on=["series", "day"], how="left")
        n = n[n._e.isna()]
        # an EODHD row without an actual for the same series and day is replaced
        drop = ee.assign(day=ee.date.dt.normalize()).merge(n[["series", "day"]].drop_duplicates(), on=["series", "day"])
        e = e[~e.index.isin(drop.index)] if "index" not in drop else e
        if len(drop):
            key = set(zip(drop.series, drop.date))
            ser = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False) + np.where(
                e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
            e = e[[(a, b) not in key for a, b in zip(ser, e.date)]]
        add = pd.DataFrame({"type": n.series, "comparison": pd.NA, "period": pd.NA, "country": "US",
                            "date": n.date, "actual": n.actual, "previous": n.previous,
                            "estimate": n.consensus, "source": "nasdaq+" + n.consensus_src.fillna("none")})
        e = pd.concat([e, add], ignore_index=True)
    e = _results(e)           # first: the dates added below take "previous" from the last result
    # official (FRED) / FOMC / projected dates for the rest of the month and the next one
    try:
        from . import econ_schedule
        add = econ_schedule.rows(e=e)
        if len(add):
            e = pd.concat([e, add], ignore_index=True)
            log.info("econ_events: + %d dates (%s)", len(add), add.source.value_counts().to_dict())
    except Exception as ex:  # noqa: BLE001
        log.warning("release dates (FRED / projected) skipped: %s", ex)
    e = _results(e)           # projected rows whose day has come
    e = _fresh_previous(e.reset_index(drop=True))
    for c in e.columns:
        if e[c].dtype == object and c != "date":
            e[c] = e[c].astype("string")
    e["date"] = e.date.astype("datetime64[us]")
    store.save_table(e.sort_values("date").reset_index(drop=True), "econ_events")
    log.info("econ_events: %d US rows (%d from Nasdaq / Forex Factory)", len(e), int((e.source != "eodhd").sum()))
    return e


def run(action: str | None = "all") -> None:
    today = pd.Timestamp.today().normalize()
    failure = None
    if action in ("nasdaq-history",):
        nasdaq("2019-01-01", today + pd.Timedelta(days=14))
    if action in ("nasdaq", "all"):
        try:
            nasdaq(today - pd.Timedelta(days=40), today + pd.Timedelta(days=14))
        except RuntimeError as e:     # the other sources still run; reported at the end
            log.error("%s", e)
            failure = e
    if action in ("ff", "all"):
        try:
            ff()
        except Exception as e:  # noqa: BLE001
            log.warning("Forex Factory failed: %s", e)
    if action in ("yahoo", "all"):
        yahoo(today - pd.Timedelta(days=14), today + pd.Timedelta(days=45))
    if action in ("map",):
        learn_map()
    if action in ("compare",):
        compare()
    if action in ("fred", "all"):
        from . import econ_schedule
        econ_schedule.run("fred")
    if action in ("fed", "all"):
        from . import econ_others
        econ_others.run()
    if action in ("fomc",):
        from . import econ_schedule
        econ_schedule.run("fomc")
    if action in ("fred-check",):
        from . import econ_actuals
        econ_actuals.check()
    if action in ("yahoo-check", "all"):
        from . import econ_actuals
        econ_actuals.yahoo_check()
    if action in ("build", "actuals", "all"):
        build()
    if failure is not None:
        raise failure
