"""Incremental daily update: download only what changed since the last run.

    python -m scanner daily          # update, re-value, push to R2

Instead of the full 3.5-hour collection (`all`), each source is refreshed in
the cheapest correct way:
  - prices: the last month for every ticker, merged into the stored history
    (a split re-downloads that ticker's full history; a dividend rescales
    its stored adjusted closes, as Yahoo does);
  - SEC: only companies that filed something (EDGAR daily index) since the
    last run get their filings list and XBRL facts re-read;
  - XBRL instances: only filings not read before;
  - Claude (paid): only new filings, within a budget (claude_daily.py);
  - Yahoo details: companies with an earnings date around today or a new
    filing, plus one fifth of the list each weekday (all within a week);
  - slow-moving sources (stock list, insider, 13F, short interest, FDIC,
    trials) only when older than their interval;
  - then statements, valuation, and push to the R2 bucket.
Run times are kept in data/state.json. The full `all` stays available (e.g.
monthly) to catch restated old filings.
"""
from __future__ import annotations

import json
import logging
import re
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from . import store
from .http import client
from .settings import DATA_DIR, settings
from .sources import sec, yahoo

log = logging.getLogger(__name__)

STATE_FILE = DATA_DIR / "state.json"
DAILY_INDEX = "https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/form.{d:%Y%m%d}.idx"
PRICE_WINDOW = "1mo"         # re-downloaded each day; covers missed days too
SPLIT_TOLERANCE = 0.002      # raw close changed more than this on old days = split
NO_XBRL_RETRY_DAYS = 30    # a filing without XBRL is retried after a month
YAHOO_GROUPS = 5             # Yahoo details: one group per weekday
EARNINGS_DAYS = (-3, 1)      # refresh details from 3 days after to 1 day before earnings
# How often the slow sources are refreshed (days)
INTERVALS = {"universe": 7, "lease-rpages": 7, "custom-da": 7, "extra-facts": 7, "insider": 7, "13f": 7, "short-interest": 3, "fdic": 7,
             "trials": 7, "listed-investments": 7, "macro": 1}


# ---------------------------------------------------------------- state

def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def mark_done(step: str, **extra) -> None:
    state = load_state()
    # keep what the step stored before (2026-12-13: daily's step("claude")
    # replaced the Claude state - month spending, runs, reports already
    # read - with the date alone)
    old = state.get(step) if isinstance(state.get(step), dict) else {}
    state[step] = {**old, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **extra}
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=1))


def is_due(step: str, days: float) -> bool:
    last = load_state().get(step, {}).get("at")
    if not last:
        return True
    return datetime.now(timezone.utc) - datetime.fromisoformat(last) >= timedelta(days=days) - timedelta(hours=2)


# ---------------------------------------------------------------- prices

def merge_prices(old: pd.DataFrame, new: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Merge recent prices into the stored history. Returns the merged table
    and the tickers whose history must be downloaded in full (new tickers,
    or a split changed their old raw closes)."""
    new = new.dropna(subset=["close"])
    if new.empty:
        return old, []
    have = set(old["ticker"].unique())
    full = sorted(set(new["ticker"]) - have)
    ov = new.merge(old[["ticker", "date", "close", "adj_close"]], on=["ticker", "date"],
                   suffixes=("", "_old"))
    ratio = ov.assign(rc=ov["close"] / ov["close_old"], ra=ov["adj_close"] / ov["adj_close_old"]) \
              .groupby("ticker")[["rc", "ra"]].median()
    split = ratio.index[(ratio["rc"] - 1).abs() > SPLIT_TOLERANCE]
    full += sorted(set(split))
    # Tickers with no overlap at all (a gap longer than the window): full download
    full += sorted(set(new["ticker"]) - set(ratio.index) - set(full))
    # Dividend: Yahoo rescales all earlier adjusted closes; do the same
    scale = ratio["ra"].drop(index=split, errors="ignore")
    scale = scale[(scale - 1).abs() > 1e-9]
    if len(scale):
        f = old["ticker"].map(scale).fillna(1.0)
        old = old.assign(adj_close=old["adj_close"] * f)
    keep_new = new[~new["ticker"].isin(full)]
    first_new = keep_new.groupby("ticker")["date"].min()
    cut = pd.to_datetime(old["ticker"].map(first_new.to_dict()))
    old = old[~(old["ticker"].isin(full) | (cut.notna() & (old["date"] >= cut)))]
    merged = pd.concat([old, keep_new[old.columns.intersection(keep_new.columns)]], ignore_index=True)
    return merged, full


def update_prices() -> None:
    u = store.load_table("universe", columns=["ticker"])
    tickers = u["ticker"].tolist()
    old = store.load_table("prices_daily")
    old["date"] = pd.to_datetime(old["date"])
    new = yahoo.download_prices(tickers, period=PRICE_WINDOW)
    if new.empty:
        raise RuntimeError("No recent prices downloaded (Yahoo unreachable?)")
    new["date"] = pd.to_datetime(new["date"])
    merged, full = merge_prices(old, new[[c for c in old.columns if c in new.columns]])
    if full:
        log.info("Full price history for %d tickers (new or split): %s", len(full), full[:20])
        hist = yahoo.download_prices(full, period="max")
        if not hist.empty:
            hist["date"] = pd.to_datetime(hist["date"])
            merged = pd.concat([merged[~merged["ticker"].isin(full)],
                                hist[[c for c in merged.columns if c in hist.columns]]],
                               ignore_index=True)
    merged = merged.sort_values(["ticker", "date"]).drop_duplicates(["ticker", "date"], keep="last")
    store.save_table(merged.reset_index(drop=True), "prices_daily")
    log.info("Prices: %d rows, last date %s", len(merged), merged["date"].max().date())

    from .__main__ import BENCHMARKS
    bench = yahoo.download_prices(BENCHMARKS, period="max")
    if not bench.empty and "SPY" in set(bench["ticker"]):
        store.save_table(bench, "prices_benchmarks")
    refresh_universe_prices(merged)


def refresh_universe_prices(prices: pd.DataFrame | None = None) -> None:
    """The stock list keeps the price and market cap of the day it was built,
    and the valuation reads them from there. Move them to the latest close:
    market cap scaled by the price change (same share count), dollar volume
    recomputed over the same window."""
    u = store.load_table("universe")
    p = prices if prices is not None else store.load_table("prices_daily")
    p = p[p["ticker"].isin(u["ticker"])].sort_values("date")
    window = settings()["universe"]["dollar_volume_window_days"]
    tail = p.groupby("ticker").tail(window).assign(dv=lambda d: d["close"] * d["volume"])
    stats = tail.groupby("ticker").agg(last=("close", "last"), last_date=("date", "last"),
                                       adv=("dv", "mean"))
    s = stats.reindex(u["ticker"]).set_index(u.index)
    ok = s["last"].notna() & (u["price"] > 0)
    u.loc[ok, "market_cap"] = u.loc[ok, "market_cap"] * s.loc[ok, "last"] / u.loc[ok, "price"]
    u.loc[ok, "price"] = s.loc[ok, "last"]
    u.loc[ok, "price_date"] = s.loc[ok, "last_date"]
    u.loc[ok, "avg_dollar_volume"] = s.loc[ok, "adv"]
    store.save_table(u, "universe")
    log.info("Stock list prices moved to the latest close for %d of %d companies (%s)",
             int(ok.sum()), len(u), pd.to_datetime(s["last_date"]).max())


# ---------------------------------------------------------------- SEC

def ciks_with_filings(since: date, until: date, forms: set[str] | None = None) -> set[int]:
    """CIKs that filed any of `forms` from `since` to `until` (EDGAR daily
    form index; weekends and holidays have no file)."""
    out: set[int] = set()
    d = since
    while d <= until:
        url = DAILY_INDEX.format(y=d.year, q=(d.month - 1) // 3 + 1, d=d)
        r = client().get(url)
        if r.status_code == 200:
            for line in r.text.splitlines():
                m = re.match(r"^(\S+(?: \S+)?)\s{2,}.*?\s(\d{1,10})\s+\d{8}\s+edgar/", line)
                if m and (forms is None or m.group(1).strip() in forms):
                    out.add(int(m.group(2)))
        d += timedelta(days=1)
    return out


def replace_rows(name: str, ciks: set[int], new: pd.DataFrame) -> None:
    """Replace the rows of `ciks` in a (possibly large) table, without
    loading it into pandas."""
    path = store.table_path(name)
    table = pq.read_table(path)
    keep = table.filter(pc.invert(pc.is_in(table["cik"], value_set=pa.array(sorted(ciks), table["cik"].type))))
    if len(new):
        add = pa.Table.from_pandas(new, preserve_index=False)
        add = add.select([c for c in keep.schema.names if c in add.schema.names])
        add = pa.Table.from_arrays([add[c].cast(keep.schema.field(c).type) if c in add.schema.names
                                    else pa.nulls(len(add), keep.schema.field(c).type)
                                    for c in keep.schema.names], schema=keep.schema)
        keep = pa.concat_tables([keep, add])
    tmp = path.with_suffix(".tmp.parquet")
    pq.write_table(keep, tmp)
    tmp.replace(path)


def refetch_sec(ciks: set[int]) -> set[int]:
    """Re-read SEC submissions + companyfacts for these companies and
    replace their rows. Returns the CIKs read."""
    profiles, filings, facts = [], [], []

    def one(cik):
        sub = sec.submissions(cik, max_age_hours=0)
        return sec.company_profile(sub), sec.filings_table(sub), sec.company_facts(cik)

    with ThreadPoolExecutor(6) as pool:
        futs = {pool.submit(one, c): c for c in sorted(ciks)}
        for fut in as_completed(futs):
            try:
                p, fl, fa = fut.result()
            except Exception as e:  # keep the company's old rows
                log.error("CIK %s failed: %s", futs[fut], e)
                continue
            profiles.append(p)
            filings.append(fl)
            facts.append(fa)
    done = {p["cik"] for p in profiles}
    if done:
        replace_rows("sec_profiles", done, pd.DataFrame(profiles))
        replace_rows("sec_filings", done, pd.concat(filings, ignore_index=True))
        fa = pd.concat(facts, ignore_index=True)
        fa = fa[fa["cik"].isin(done)].astype({"fy": "float64"})
        replace_rows("sec_facts", done, fa)
    return done


def update_sec() -> set[int]:
    """Re-read companies that filed since the last run. Returns their CIKs."""
    state = load_state().get("sec-daily", {})
    today = datetime.now(timezone.utc).date()
    since = date.fromisoformat(state["through"]) + timedelta(days=1) if state.get("through") \
        else today - timedelta(days=3)
    until = today - timedelta(days=1)   # the day's index is complete the next morning
    universe = set(store.load_table("universe", columns=["cik"])["cik"])
    forms = set(settings()["sec"]["forms"]) | {"8-K", "8-K/A", *sec.SUCCESSION_FORMS}
    changed = ciks_with_filings(since, until, forms) & universe if since <= until else set()
    # Companies new to the list (weekly rebuild) have no SEC data yet
    changed |= universe - set(store.load_table("sec_profiles", columns=["cik"])["cik"])
    log.info("SEC: %d companies in the list filed from %s to %s", len(changed), since, until)
    if changed:
        changed = refetch_sec(changed)
    mark_done("sec-daily", through=until.isoformat(), companies=len(changed))
    return changed


def update_sec_instances() -> None:
    """XBRL instances only for filings not read before."""
    from .sources import xbrl_instance as xi
    old = store.load_table("sec_facts_instances") if store.has_table("sec_facts_instances") else None
    todo = xi.missing_filings()
    if old is not None and len(old):
        todo = todo[~todo["accessionNumber"].isin(set(old["accn"]))]
    # filings found without XBRL are retried only after NO_XBRL_RETRY_DAYS
    tried = load_state().get("sec-instances-none", {})
    cutoff = (datetime.now(timezone.utc) - timedelta(days=NO_XBRL_RETRY_DAYS)).date().isoformat()
    todo = todo[~todo["accessionNumber"].map(lambda a: tried.get(a, "") >= cutoff)]
    log.info("XBRL instances: %d new filings to read", len(todo))
    if todo.empty:
        return
    new = xi.collect_missing_instances(todo=todo, save=False)
    none = set(todo["accessionNumber"]) - set(new["accn"]) if len(new) else set(todo["accessionNumber"])
    today = datetime.now(timezone.utc).date().isoformat()
    tried = {a: d for a, d in tried.items() if d >= cutoff} | {a: today for a in none}
    state = load_state()
    state["sec-instances-none"] = tried
    STATE_FILE.write_text(json.dumps(state, indent=1))
    out = pd.concat([old, new], ignore_index=True) if old is not None else new
    store.save_table(out, "sec_facts_instances")


# ---------------------------------------------------------------- Yahoo

def yahoo_group(ticker: str) -> int:
    return zlib.crc32(ticker.encode()) % YAHOO_GROUPS


def yahoo_due(tickers: list[str], new_filers: set[str], today: date) -> list[str]:
    """Tickers whose Yahoo details are refreshed today."""
    due = {t for t in tickers if yahoo_group(t) == today.weekday() % YAHOO_GROUPS}
    due |= set(tickers) & new_filers
    if store.has_table("yahoo_info"):
        due |= set(tickers) - set(store.load_table("yahoo_info", columns=["ticker"])["ticker"])
    if store.has_table("yahoo_earnings_dates"):
        e = store.load_table("yahoo_earnings_dates", columns=["ticker", "Earnings Date"])
        d = pd.to_datetime(e["Earnings Date"], utc=True, errors="coerce").dt.date
        lo, hi = today + timedelta(days=EARNINGS_DAYS[0]), today + timedelta(days=EARNINGS_DAYS[1])
        due |= set(tickers) & set(e.loc[(d >= lo) & (d <= hi), "ticker"])
    return sorted(due)


def update_yahoo(new_filer_ciks: set[int]) -> None:
    u = store.load_table("universe", columns=["cik", "ticker"])
    filers = set(u.loc[u["cik"].isin(new_filer_ciks), "ticker"])
    today = datetime.now(timezone.utc).date()
    due = yahoo_due(u["ticker"].tolist(), filers, today)
    log.info("Yahoo details: %d of %d tickers due today", len(due), len(u))
    yahoo.collect_details(due, merge=True)
    # financial statements (2026-12-15, replaces EODHD Fundamentals): the
    # same tickers (earnings window, new filings, 1/5 of the list) plus
    # every stale foreign filer, whose newest numbers come only from here
    from . import yahoo_statements
    yahoo_statements.collect(list(dict.fromkeys(yahoo_statements.stale_tickers() + list(due))), merge=True)


# ---------------------------------------------------------------- run

def run(push: bool = True) -> None:
    from . import __main__ as cli
    t0 = time.time()
    failed = []

    def step(name, fn):
        t = time.time()
        log.info("--- daily: %s ---", name)
        try:
            out = fn()
            mark_done(name)
            log.info("--- daily: %s done in %.0fs ---", name, time.time() - t)
            return out
        except Exception:
            log.exception("daily step %s failed", name)
            failed.append(name)
            return None

    class Args:
        limit = None
        action = None

    if not store.has_table("universe"):
        raise RuntimeError("No data: run `python -m scanner pull` (or `all`) first")
    for name, days in INTERVALS.items():
        if name != "macro" and is_due(name, days):
            step(name, lambda n=name: cli.COMMANDS[n](Args()))
    step("macro", lambda: cli.COMMANDS["macro"](Args()))
    step("prices", update_prices)
    changed = step("sec", update_sec) or set()
    # freshness: a newer SEC report not in our numbers -> read the company again
    changed |= step("freshness-retry", lambda: __import__("scanner.freshness", fromlist=["retry_missing"])
                    .retry_missing()) or set()
    step("sec-instances", update_sec_instances)
    # Paid Claude steps, only on new filings, within a spending budget
    step("claude", lambda: __import__("scanner.claude_daily", fromlist=["run"]).run())
    step("yahoo", lambda: update_yahoo(changed))
    step("yahoo-interim", lambda: cli.COMMANDS["yahoo-interim"](Args()))
    step("fundamentals", lambda: cli.COMMANDS["fundamentals"](Args()))
    step("analyze", lambda: cli.COMMANDS["analyze"](Args()))
    step("check-eodhd", lambda: cli.COMMANDS["check-eodhd"](Args()))   # standing control
    step("check-yahoo", lambda: cli.COMMANDS["check-yahoo"](Args()))   # second source after EODHD
    step("value-page", lambda: cli.COMMANDS["value-page"](Args()))   # page 1
    step("freshness", lambda: __import__("scanner.freshness", fromlist=["run"]).run())   # late reports / sources
    step("journal", lambda: __import__("scanner.journal", fromlist=["run"]).run("all"))   # prediction journal + control page
    # stage 5a macro: calendar of the last 40 days + next 45, study, board / page / score
    step("macro-econ", lambda: __import__("scanner.eodhd_extra", fromlist=["econ"]).econ(
        start=(pd.Timestamp.today().normalize() - pd.Timedelta(days=40)).strftime("%Y-%m-%d"), merge=True))
    # calendar without EODHD (Nasdaq consensus + Forex Factory + Yahoo dates) -> econ_events
    step("econ", lambda: __import__("scanner.econ_calendar", fromlist=["run"]).run("all"))
    step("macro-study", lambda: cli.COMMANDS["macro-study"](Args()))
    step("macro-board", lambda: cli.COMMANDS["macro-board"](Args()))
    # stage 5b news: new articles, recent official documents, hot sectors page
    step("news", lambda: __import__("scanner.news", fromlist=["daily"]).daily())
    step("news-claude", lambda: __import__("scanner.news_claude", fromlist=["run_daily"]).run_daily())
    step("news-fedreg", lambda: __import__("scanner.news", fromlist=["fedreg"]).fedreg(
        start=(pd.Timestamp.today().normalize() - pd.Timedelta(days=60)).strftime("%Y-%m-01")))
    if is_due("news_contracts", 7):     # DoD awards arrive ~90 days late: weekly, last 6 months
        step("news-contracts", lambda: (__import__("scanner.news", fromlist=["contracts"]).contracts(
            start=(pd.Timestamp.today() - pd.DateOffset(months=6)).strftime("%Y-%m-01")),
            __import__("scanner.news_contracts", fromlist=["match"]).match(), mark_done("news_contracts")))
    step("news-gdelt", lambda: __import__("scanner.news_gdelt", fromlist=["update"]).update())
    step("news-contract-news", lambda: __import__("scanner.news_contracts", fromlist=["from_news"]).from_news())
    step("news-themes", lambda: __import__("scanner.news_themes", fromlist=["build"]).build())
    # page 4 (2026-12-21): the classified news feed; rewrites news_he.html with it on top
    step("news-feed", lambda: __import__("scanner.news_feed", fromlist=["run"]).run("all"))
    if is_due("events", 7):      # company events (8-K items + FDA approvals): weekly
        step("events", lambda: (__import__("scanner.events", fromlist=["run"]).run("update"), mark_done("events")))
    if push:
        step("push", lambda: __import__("scanner.cloud", fromlist=["push"]).push())
    log.info("Daily update done in %.0f min%s", (time.time() - t0) / 60,
             f"; FAILED: {', '.join(failed)}" if failed else "")
    if failed:
        raise RuntimeError(f"daily steps failed: {failed}")
