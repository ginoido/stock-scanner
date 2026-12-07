"""EODHD data to keep before the one-month Fundamentals plan is cancelled
(bought 2026-12-02, cancel ~2027-01-02).

- `econ`: economic calendar, actual vs forecast (consensus) vs previous,
  2018 .. today, main countries -> table `eodhd_econ_events` (stage 5).
- `fundamentals`: the full fundamentals JSON of every backtest code
  (bt_cik_map) and today's universe, stored RAW (gzip JSON lines in
  data/raw/eodhd/fundamentals/) so nothing is lost after the cancel. One
  call costs 10 of the 100,000 daily calls: the download stops near the
  daily limit and resumes on the next run.
- `parse`: tables from the raw files: `eodhd_general` (CIK, ISIN, sector,
  delisting date...), `eodhd_earnings_history` (EPS actual vs analysts'
  estimate per quarter: historical consensus), `eodhd_earnings_trend`,
  `eodhd_earnings_annual`, `eodhd_shares` (shares outstanding history).
  Financial statements stay in the raw files only: EODHD often holds the
  RESTATED number (look-ahead), so they are for pre-2009 gaps only.

Run: python -m scanner eodhd econ|fundamentals|parse|all
"""
from __future__ import annotations

import gzip
import json
import logging
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import store
from .settings import RAW_DIR
from .sources import eodhd

log = logging.getLogger(__name__)

FUND_DIR = RAW_DIR / "eodhd" / "fundamentals"
COUNTRIES = ["US", "EU", "DE", "UK", "FR", "IT", "JP", "CN", "CA"]
DAILY_LIMIT = 100_000
FUND_COST = 10
BATCH = 200


# ---------------------------------------------------------------- economic calendar

def _events(country: str, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    rows = eodhd.get("economic-events", country=country, limit=1000,
                     **{"from": start.strftime("%Y-%m-%d"), "to": end.strftime("%Y-%m-%d")})
    if len(rows) >= 1000 and (end - start).days > 1:       # cap hit: split the window
        mid = start + (end - start) / 2
        mid = mid.normalize()
        return _events(country, start, mid) + _events(country, mid + pd.Timedelta(days=1), end)
    return rows


def econ(start: str = "2018-01-01", merge: bool = False) -> pd.DataFrame:
    """Economic calendar from `start` to today + 45 days. merge=True keeps the
    stored rows before `start` (daily refresh of the last weeks only)."""
    today = pd.Timestamp.today().normalize()
    horizon = today + pd.Timedelta(days=45)       # upcoming releases for the macro board
    months = pd.date_range(start, horizon + pd.offsets.MonthEnd(0), freq="MS")
    jobs = [(c, m, min(m + pd.offsets.MonthEnd(0), horizon)) for c in COUNTRIES for m in months]

    def one(job):
        try:
            return _events(*job)
        except Exception as e:
            log.warning("econ %s %s: %s", job[0], job[1].date(), eodhd.mask(e))
            return None
    with ThreadPoolExecutor(6) as pool:
        res = list(pool.map(one, jobs))
    failed = sum(r is None for r in res)
    d = pd.DataFrame([r for rows in res if rows for r in rows])
    d["date"] = pd.to_datetime(d["date"]).astype("datetime64[us]")
    for c in ["actual", "previous", "estimate", "change", "change_percentage"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    for c in d.columns:
        if not pd.api.types.is_numeric_dtype(d[c]) and c != "date":
            d[c] = d[c].astype("string")
    # comparison (mom / yoy / qoq) is part of the key: CPI mom and yoy share
    # type, date and period (a key without it dropped half of them, 2026-12-07)
    d = d.assign(_k=d["comparison"].fillna("")).drop_duplicates(["country", "type", "date", "period", "_k"])
    d = d.drop(columns="_k").sort_values(["date", "country"])
    if merge and store.has_table("eodhd_econ_events"):
        old = store.load_table("eodhd_econ_events")
        old = old[old["date"] < pd.Timestamp(start)]
        for c in d.columns:
            if c in old.columns and old[c].dtype != d[c].dtype:
                try:
                    old[c] = old[c].astype(d[c].dtype)
                except (TypeError, ValueError):
                    pass
        d = pd.concat([old, d], ignore_index=True).sort_values(["date", "country"])
    store.save_table(d.reset_index(drop=True), "eodhd_econ_events")
    log.info("Economic events: %d rows, %s .. %s, %d windows failed; with estimate %d",
             len(d), d["date"].min().date(), d["date"].max().date(), failed,
             int(d["estimate"].notna().sum()))
    return d


# ---------------------------------------------------------------- fundamentals (raw)

def fund_codes() -> list[str]:
    """Listed codes first, then delisted from newest to oldest."""
    m = store.load_table("bt_cik_map", columns=["code", "delisted", "last_price"])
    m = m.sort_values(["delisted", "last_price"], ascending=[True, False])
    codes = list(m["code"].astype(str))
    u = store.load_table("universe", columns=["ticker"])
    extra = [t.replace(".", "-") for t in u["ticker"] if t.replace(".", "-") not in set(codes)]
    return list(dict.fromkeys(extra + codes))


def _done() -> set[str]:
    f = FUND_DIR / "done.json"
    return set(json.loads(f.read_text())) if f.exists() else set()


def _used_today() -> int:
    """Calls used today. EODHD keeps showing yesterday's count (and date)
    until the first call of a new day, so an old date means 0."""
    u = eodhd.get("user")
    if str(u.get("apiRequestsDate")) != pd.Timestamp.utcnow().strftime("%Y-%m-%d"):
        return 0
    return int(u.get("apiRequests") or 0)


def collect_fundamentals() -> None:
    FUND_DIR.mkdir(parents=True, exist_ok=True)
    done = _done()
    todo = [c for c in fund_codes() if c not in done]
    log.info("EODHD fundamentals: %d codes left", len(todo))
    for i in range(0, len(todo), BATCH):
        used = _used_today()
        if used + BATCH * FUND_COST > DAILY_LIMIT - 1000:
            log.info("Daily limit near (%d used): stop; run again tomorrow. %d codes left",
                     used, len(todo) - i)
            return
        chunk = todo[i:i + BATCH]
        failed = []

        def one(c):
            try:
                return c, eodhd.get(f"fundamentals/{c}.US")
            except Exception as e:
                failed.append(c)
                log.warning("fundamentals %s: %s", c, eodhd.mask(e))
                return c, None
        with ThreadPoolExecutor(6) as pool:
            res = [r for r in pool.map(one, chunk) if r[1] is not None]
        n = len(list(FUND_DIR.glob("part_*.jsonl.gz")))
        with gzip.open(FUND_DIR / f"part_{n:05d}.jsonl.gz", "wt") as f:
            for c, data in res:
                f.write(json.dumps({"code": c, "data": data}) + "\n")
        done |= set(chunk) - set(failed)
        (FUND_DIR / "done.json").write_text(json.dumps(sorted(done)))
        log.info("EODHD fundamentals: %d / %d (failed %d, calls used today ~%d)",
                 min(i + BATCH, len(todo)), len(todo), len(failed), used + len(chunk) * FUND_COST)
    log.info("EODHD fundamentals: all done (%d codes)", len(done))


def iter_raw():
    seen = set()
    for p in sorted(FUND_DIR.glob("part_*.jsonl.gz"), reverse=True):   # newest copy wins
        with gzip.open(p, "rt") as f:
            for line in f:
                r = json.loads(line)
                if r["code"] not in seen:
                    seen.add(r["code"])
                    yield r["code"], r["data"]


# ---------------------------------------------------------------- tables

GENERAL = ["Code", "Name", "Exchange", "CurrencyCode", "CountryISO", "ISIN", "CUSIP", "CIK",
           "Sector", "Industry", "GicSector", "GicGroup", "GicIndustry", "GicSubIndustry",
           "FiscalYearEnd", "IPODate", "IsDelisted", "DelistedDate", "Type"]


def _frame(rows: list[dict], dates: list[str]) -> pd.DataFrame:
    d = pd.DataFrame(rows)
    if d.empty:
        return d
    for c in d.columns:
        if c in dates:
            d[c] = pd.to_datetime(d[c], errors="coerce").astype("datetime64[us]")
        elif c != "code" and not pd.api.types.is_numeric_dtype(d[c]) \
                and not pd.api.types.is_bool_dtype(d[c]):
            num = pd.to_numeric(d[c], errors="coerce")
            d[c] = num if num.notna().sum() >= d[c].notna().sum() * 0.9 else d[c].astype("string")
    d["code"] = d["code"].astype("string")
    return d


def parse() -> None:
    gen, hist, trend, annual, shares = [], [], [], [], []
    for code, f in iter_raw():
        if not isinstance(f, dict):
            continue
        g = f.get("General") or {}
        row = {"code": code, **{k.lower(): g.get(k) for k in GENERAL}}
        fin = f.get("Financials") or {}
        q = ((fin.get("Income_Statement") or {}).get("quarterly") or {})
        y = ((fin.get("Income_Statement") or {}).get("yearly") or {})
        row["n_quarters"] = len(q)
        row["first_quarter"] = min(q) if q else None
        row["first_year"] = min(y) if y else None
        gen.append(row)
        e = f.get("Earnings") or {}
        for v in (e.get("History") or {}).values():
            hist.append({"code": code, **v})
        for v in (e.get("Trend") or {}).values():
            trend.append({"code": code, **v})
        for v in (e.get("Annual") or {}).values():
            annual.append({"code": code, **v})
        for freq, items in (f.get("outstandingShares") or {}).items():
            for v in (items or {}).values():
                shares.append({"code": code, "freq": freq, "date": v.get("dateFormatted"),
                               "shares": v.get("shares")})
    g = _frame(gen, ["ipodate", "delisteddate", "first_quarter", "first_year"])
    g["cik"] = pd.to_numeric(g["cik"], errors="coerce").astype("Int64")
    store.save_table(g, "eodhd_general")
    h = _frame(hist, ["date", "reportDate"])
    store.save_table(h, "eodhd_earnings_history")
    store.save_table(_frame(trend, ["date"]), "eodhd_earnings_trend")
    store.save_table(_frame(annual, ["date"]), "eodhd_earnings_annual")
    s = _frame(shares, ["date"])
    store.save_table(s, "eodhd_shares")
    log.info("EODHD parsed: %d companies (%d with CIK, %d with quarterly statements), "
             "EPS history %d rows (%d with estimate, from %s), shares %d rows",
             len(g), int(g["cik"].notna().sum()), int((g["n_quarters"] > 0).sum()), len(h),
             int(h["epsEstimate"].notna().sum()) if len(h) else 0,
             h.loc[h["epsEstimate"].notna(), "date"].min() if len(h) else None, len(s))


def run(action: str | None) -> None:
    action = action or "all"
    if action in ("econ", "all"):
        econ()
    if action in ("fundamentals", "all"):
        collect_fundamentals()
    if action in ("parse", "all"):
        parse()
