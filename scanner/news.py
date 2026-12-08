"""Stage 5b: news collection (approved by the user 2026-12-07).

Sources (free, or already paid):
- EODHD news per stock (paid plan we keep): title, first part of the text,
  link, the stocks it mentions, EODHD topic tags, sentiment. Usable history
  from about 2021. Stored by month: data/clean/news/eodhd/YYYY-MM.parquet,
  one row per article (key = link).
- Federal Register (federalregister.gov API): presidential documents
  (executive orders, proclamations, memoranda) and significant rules, from
  2015. Table `news_fedreg`.
- Department of War (ex-Defense) contracts: war.gov blocks automated
  reading of its daily announcement pages (403, we do not bypass it), so
  contract history will come from USAspending (official; DoD awards there
  are published with a ~90-day delay) and fresh contracts from EODHD
  articles tagged GOVERNMENT-CONTRACTS.

Weights (user, 2026-12-07; used by the scoring step, not here): official
directive = very strong; a senior person quoted on something critical
(e.g. NVIDIA's CEO) = very strong, needs the article to be UNDERSTOOD;
contract = by size vs the company's revenue; regular article = medium;
unofficial remark = weak (kept simple for now).

Run: python -m scanner news history | daily | fedreg | contracts
"""
from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from . import store
from .settings import CLEAN_DIR, RAW_DIR
from .sources import eodhd

log = logging.getLogger("scanner")

NEWS_DIR = CLEAN_DIR / "news" / "eodhd"
DONE_FILE = RAW_DIR / "news" / "history_done.json"
HISTORY_START = "2021-01-01"
CONTENT_CHARS = 400          # keep the start of the text: enough to see who says what
PAGE = 1000
COLS = ["link", "date", "title", "content", "domain", "symbols", "tags", "polarity", "neg", "neu", "pos"]


# ---------------------------------------------------------------- EODHD news
def _rows(items: list[dict]) -> list[dict]:
    out = []
    for x in items:
        s = x.get("sentiment") or {}
        link = x.get("link") or ""
        out.append(dict(link=link, date=x.get("date"), title=x.get("title") or "",
                        content=(x.get("content") or "")[:CONTENT_CHARS],
                        domain=link.split("/")[2] if link.count("/") >= 2 else "",
                        symbols=",".join(x.get("symbols") or []), tags=",".join(x.get("tags") or []),
                        polarity=s.get("polarity"), neg=s.get("neg"), neu=s.get("neu"), pos=s.get("pos")))
    return out


def fetch_symbol(sym: str, start: str, end: str) -> list[dict]:
    """All articles of one symbol between two dates. EODHD serves at most
    10,000 per query (offset + limit) and newest first, so after 10,000 the
    query continues from the oldest date reached (duplicates removed later)."""
    out, offset = [], 0
    while True:
        items = eodhd.get("news", s=sym, limit=PAGE, offset=offset, **{"from": start, "to": end})
        out += _rows(items)
        if len(items) < PAGE:
            return out
        offset += PAGE
        if offset + PAGE > 10_000:
            oldest = min(x["date"] for x in items)[:10]
            if oldest >= end or oldest <= start:
                if oldest > start:
                    log.warning("news %s: over 10,000 articles on %s, kept 10,000", sym, oldest)
                    end = (pd.Timestamp(oldest) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                    offset = 0
                    continue
                return out
            end, offset = oldest, 0


def _frame(rows: list[dict]) -> pd.DataFrame:
    d = pd.DataFrame(rows, columns=COLS)
    d["date"] = pd.to_datetime(d["date"], utc=True, errors="coerce").dt.tz_localize(None).astype("datetime64[us]")
    for c in ["polarity", "neg", "neu", "pos"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    return d.dropna(subset=["date"]).drop_duplicates("link")


def _merge_months(d: pd.DataFrame) -> int:
    """Add articles to the monthly files (one row per link)."""
    NEWS_DIR.mkdir(parents=True, exist_ok=True)
    added = 0
    for month, g in d.groupby(d["date"].dt.strftime("%Y-%m")):
        p = NEWS_DIR / f"{month}.parquet"
        if p.exists():
            old = pd.read_parquet(p)
            n0 = len(old)
            g = pd.concat([old, g], ignore_index=True).drop_duplicates("link", keep="first")
            added += len(g) - n0
        else:
            added += len(g)
        g.sort_values("date").to_parquet(p, index=False)
    return added


def _symbols() -> list[str]:
    u = store.load_table("universe", columns=["ticker"])
    return [t.replace(".", "-") + ".US" for t in u["ticker"]]


def history(batch: int = 25) -> None:
    """Back-fill 2021 .. today for every universe stock (resumable)."""
    done = set(json.loads(DONE_FILE.read_text())) if DONE_FILE.exists() else set()
    todo = [s for s in _symbols() if s not in done]
    end = pd.Timestamp.today().strftime("%Y-%m-%d")
    log.info("news history: %d symbols left", len(todo))
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        failed = []

        def one(sym):
            try:
                return fetch_symbol(sym, HISTORY_START, end)
            except Exception as e:   # noqa: BLE001
                failed.append(sym)
                log.warning("news %s: %s", sym, eodhd.mask(e))
                return []
        with ThreadPoolExecutor(6) as pool:
            rows = [r for res in pool.map(one, chunk) for r in res]
        added = _merge_months(_frame(rows)) if rows else 0
        done |= set(chunk) - set(failed)
        DONE_FILE.parent.mkdir(parents=True, exist_ok=True)
        DONE_FILE.write_text(json.dumps(sorted(done)))
        log.info("news history: %d / %d symbols, +%d articles (failed %d)",
                 min(i + batch, len(todo)), len(todo), added, len(failed))


def daily(days: int = 3) -> int:
    """New articles of the last few days for every universe stock."""
    start = (pd.Timestamp.today() - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    end = (pd.Timestamp.today() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    def one(sym):
        try:
            return fetch_symbol(sym, start, end)
        except Exception as e:   # noqa: BLE001
            log.warning("news %s: %s", sym, eodhd.mask(e))
            return []
    with ThreadPoolExecutor(6) as pool:
        rows = [r for res in pool.map(one, _symbols()) for r in res]
    added = _merge_months(_frame(rows)) if rows else 0
    log.info("news daily: +%d articles since %s", added, start)
    return added


def load(start: str | None = None, end: str | None = None, columns: list[str] | None = None) -> pd.DataFrame:
    files = sorted(NEWS_DIR.glob("*.parquet"))
    if start:
        files = [f for f in files if f.stem >= start[:7]]
    if end:
        files = [f for f in files if f.stem <= end[:7]]
    if not files:
        return pd.DataFrame(columns=columns or COLS)
    return pd.concat([pd.read_parquet(f, columns=columns) for f in files], ignore_index=True)


# ---------------------------------------------------------------- Federal Register
FR_URL = "https://www.federalregister.gov/api/v1/documents.json"
FR_FIELDS = ["document_number", "publication_date", "signing_date", "type", "subtype", "title", "abstract",
             "agencies", "significant", "executive_order_number", "html_url", "action"]


def _fr_page(params: dict) -> dict:
    for attempt in range(4):
        try:
            r = requests.get(FR_URL, params=params, timeout=60)
            if r.status_code == 200:
                return r.json()
            log.warning("federal register HTTP %s", r.status_code)
        except requests.RequestException as e:
            log.warning("federal register: %s", e)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("federal register failed")


def fedreg(start: str = "2015-01-01") -> pd.DataFrame:
    """Presidential documents + significant rules, month by month (the API
    returns at most 10,000 results per query)."""
    rows = []
    months = pd.date_range(start, pd.Timestamp.today() + pd.offsets.MonthEnd(0), freq="MS")
    for m in months:
        for kind in [{"conditions[type][]": "PRESDOCU"},
                     {"conditions[type][]": "RULE", "conditions[significant]": "1"}]:
            page = 1
            while True:
                params = {"per_page": 1000, "page": page, "order": "oldest",
                          "conditions[publication_date][gte]": m.strftime("%Y-%m-%d"),
                          "conditions[publication_date][lte]": (m + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d"),
                          "fields[]": FR_FIELDS, **kind}
                d = _fr_page(params)
                for x in d.get("results") or []:
                    x["agencies"] = ", ".join(a.get("name") or a.get("raw_name") or "" for a in x.get("agencies") or [])
                    rows.append(x)
                if page >= (d.get("total_pages") or 1):
                    break
                page += 1
        if m.month == 12:
            log.info("contracts: %s done, %d awards so far", m.year, len(rows))
    d = pd.DataFrame(rows)
    for c in ["publication_date", "signing_date"]:
        d[c] = pd.to_datetime(d[c], errors="coerce").astype("datetime64[us]")
    for c in d.columns:
        if d[c].dtype == object:
            d[c] = d[c].astype("string")
    d = d.drop_duplicates("document_number")
    if store.has_table("news_fedreg"):
        old = store.load_table("news_fedreg")
        old = old[old.publication_date < pd.Timestamp(start)]
        d = pd.concat([old, d], ignore_index=True)
    store.save_table(d.sort_values("publication_date").reset_index(drop=True), "news_fedreg")
    log.info("federal register: %d documents (%s .. %s)", len(d), d.publication_date.min(), d.publication_date.max())
    return d


# ---------------------------------------------------------------- federal contracts (USAspending)
USA_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
USA_FIELDS = ["Award ID", "Recipient Name", "Award Amount", "Start Date", "Description",
              "Awarding Agency", "Awarding Sub Agency", "recipient_id"]
MIN_CONTRACT = 7_500_000      # the size the Department of War announces


def contracts(start: str = "2015-01-01", agency: str = "Department of Defense") -> pd.DataFrame:
    """Contracts of $7.5M+ by month of start. Honest note: `Award Amount`
    is the amount obligated as of today (later changes included), and DoD
    awards appear here about 90 days late: fine for history, not for news."""
    rows = []
    months = pd.date_range(start, pd.Timestamp.today() + pd.offsets.MonthEnd(0), freq="MS")
    for m in months:
        page = 1
        while True:
            body = {"filters": {"award_type_codes": ["A", "B", "C", "D"],
                                "time_period": [{"start_date": m.strftime("%Y-%m-%d"),
                                                 "end_date": (m + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d"),
                                                 "date_type": "new_awards_only"}],
                                "agencies": [{"type": "awarding", "tier": "toptier", "name": agency}],
                                "award_amounts": [{"lower_bound": MIN_CONTRACT}]},
                    "fields": USA_FIELDS, "sort": "Award Amount", "order": "desc", "limit": 100, "page": page}
            d = None
            for attempt in range(4):
                try:
                    r = requests.post(USA_URL, json=body, timeout=120)
                    if r.status_code == 200:
                        d = r.json()
                        break
                    log.warning("usaspending HTTP %s", r.status_code)
                except requests.RequestException as e:
                    log.warning("usaspending: %s", e)
                time.sleep(5 * (attempt + 1))
            if d is None:
                log.warning("usaspending %s page %d failed", m.date(), page)
                break
            rows += d.get("results") or []
            if not (d.get("page_metadata") or {}).get("hasNext"):
                break
            page += 1
        if m.month == 12:
            log.info("contracts: %s done, %d awards so far", m.year, len(rows))
    d = pd.DataFrame(rows).rename(columns=lambda c: c.lower().replace(" ", "_"))
    d["start_date"] = pd.to_datetime(d["start_date"], errors="coerce").astype("datetime64[us]")
    d["award_amount"] = pd.to_numeric(d["award_amount"], errors="coerce")
    for c in d.columns:
        if d[c].dtype == object:
            d[c] = d[c].astype("string")
    if store.has_table("news_gov_contracts") and start > "2015-01-01":     # update: keep older months
        old = store.load_table("news_gov_contracts")
        d = pd.concat([old, d], ignore_index=True)
        for c in d.columns:
            if d[c].dtype == object:
                d[c] = d[c].astype("string")
    d = d.drop_duplicates("award_id", keep="last").sort_values("start_date").reset_index(drop=True)
    store.save_table(d, "news_gov_contracts")
    log.info("federal contracts: %d awards of $7.5M+ (%s .. %s)", len(d), d.start_date.min(), d.start_date.max())
    return d


def run(action: str | None) -> None:
    action = action or "daily"
    if action == "history":
        history()
    elif action == "daily":
        daily()
    elif action == "fedreg":
        fedreg()
    elif action == "contracts":
        contracts()
    else:
        raise SystemExit(f"unknown news action: {action}")
