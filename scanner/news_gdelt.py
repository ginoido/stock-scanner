"""Stage 5b: GDELT headlines (thousands of news sites) to check that a theme
rises ACROSS SOURCES, not only on Yahoo / Seeking Alpha (user's rule: a theme
= unusual rise in coverage across sources).

The GDELT API rate-limits us (shared address: 429 / connection cut), so we
read GDELT's raw "GKG" files instead: one zip every 15 minutes
(~880 English articles, ~4 MB), from data.gdeltproject.org. We keep only
date, site and page title, in monthly files data/clean/news/gdelt/YYYY-MM.parquet.

Run: python -m scanner news-gdelt [update|history]
"""
from __future__ import annotations

import csv
import io
import logging
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from .settings import CLEAN_DIR

log = logging.getLogger("scanner")

GDELT_DIR = CLEAN_DIR / "news" / "gdelt"
URL = "https://data.gdeltproject.org/gdeltv2/{ts}.gkg.csv.zip"
KEEP_DAYS = 7 + 7 * 13 + 3          # this week + 13 weeks base
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.S)
csv.field_size_limit(10 ** 9)


def _one(ts: str) -> list[tuple]:
    for attempt in range(3):
        try:
            r = requests.get(URL.format(ts=ts), timeout=60)
            if r.status_code == 404:
                return []
            r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content))
            out = []
            with z.open(z.namelist()[0]) as f:
                for row in csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"), delimiter="\t"):
                    if len(row) < 27:
                        continue
                    m = TITLE.search(row[26])
                    if m:
                        out.append((row[1], row[3], m.group(1).strip()[:300]))
            return out
        except (requests.RequestException, zipfile.BadZipFile, OSError) as e:
            err = e
    log.warning("gdelt %s: %s", ts, err)
    return []


def collect(start: pd.Timestamp, end: pd.Timestamp, threads: int = 6) -> int:
    """Every 15-minute file between start and end (UTC), merged into the monthly files."""
    stamps = pd.date_range(start.floor("15min"), end.floor("15min"), freq="15min")
    have = set()
    for f in GDELT_DIR.glob("*.parquet"):
        have |= set(pd.read_parquet(f, columns=["file"])["file"].unique())
    todo = [t.strftime("%Y%m%d%H%M%S") for t in stamps if t.strftime("%Y%m%d%H%M%S") not in have]
    log.info("gdelt: %d files to read (%d already)", len(todo), len(stamps) - len(todo))
    GDELT_DIR.mkdir(parents=True, exist_ok=True)
    added = 0
    for i in range(0, len(todo), 400):
        part = todo[i:i + 400]
        with ThreadPoolExecutor(threads) as pool:
            res = list(pool.map(_one, part))
        rows = [(ts, *x) for ts, rs in zip(part, res) for x in rs]
        if rows:
            d = pd.DataFrame(rows, columns=["file", "dt", "domain", "title"])
            d["date"] = pd.to_datetime(d["dt"], format="%Y%m%d%H%M%S", errors="coerce").astype("datetime64[us]")
            d = d.drop(columns="dt").dropna(subset=["date"])
            d["title"] = d["title"].str.replace("&amp;", "&", regex=False).str.replace("&#39;", "'", regex=False)
            for m, g in d.groupby(d["date"].dt.strftime("%Y-%m")):
                p = GDELT_DIR / f"{m}.parquet"
                if p.exists():
                    g = pd.concat([pd.read_parquet(p), g], ignore_index=True)
                g.drop_duplicates(["domain", "title"]).to_parquet(p, index=False)
            added += len(d)
        log.info("gdelt: %d / %d files, +%d articles", min(i + 400, len(todo)), len(todo), added)
    return added


def prune() -> None:
    cut = (pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(days=KEEP_DAYS + 31)).strftime("%Y-%m")
    for f in GDELT_DIR.glob("*.parquet"):
        if f.stem < cut:
            f.unlink()


def load(start: pd.Timestamp) -> pd.DataFrame:
    files = [f for f in sorted(GDELT_DIR.glob("*.parquet")) if f.stem >= start.strftime("%Y-%m")]
    if not files:
        return pd.DataFrame(columns=["date", "domain", "title"])
    d = pd.concat([pd.read_parquet(f, columns=["date", "domain", "title"]) for f in files], ignore_index=True)
    return d[d["date"] >= start]


def update() -> int:
    now = pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(minutes=20)
    n = collect(now - pd.Timedelta(days=KEEP_DAYS), now)
    prune()
    return n


def run(action: str | None) -> None:
    update()
