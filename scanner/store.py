"""Reading and writing tables and raw files under the data directory."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .settings import CLEAN_DIR, RAW_DIR


# Big tables rewritten every day are stored as one file per year
# (<name>/<year>.parquet, rows sorted by `sort`): only the current year's file
# changes, so the daily backup in R2 uploads ~25 MB instead of ~370 MB
# (2026-12-13). Reading gives the same table as before (sorted by `sort`).
SPLIT_BY_YEAR = {"prices_daily": ("date", ["ticker", "date"])}


def table_path(name: str) -> Path:
    return CLEAN_DIR / f"{name}.parquet"


def _split_dir(name: str) -> Path:
    return CLEAN_DIR / name


def save_table(df: pd.DataFrame, name: str) -> Path:
    if name in SPLIT_BY_YEAR:
        return _save_split(df, name)
    path = table_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def _save_split(df: pd.DataFrame, name: str) -> Path:
    date_col, sort = SPLIT_BY_YEAR[name]
    d = _split_dir(name)
    d.mkdir(parents=True, exist_ok=True)
    years = pd.to_datetime(df[date_col]).dt.year
    written = set()
    for y, part in df.groupby(years, sort=True):
        f = d / f"{int(y)}.parquet"
        tmp = f.with_suffix(".tmp")
        part.sort_values(sort, kind="mergesort").reset_index(drop=True).to_parquet(tmp, index=False)
        tmp.replace(f)
        written.add(f.name)
    for f in d.glob("*.parquet"):           # a year with no rows left
        if f.name not in written:
            f.unlink()
    table_path(name).unlink(missing_ok=True)   # the old single file, now replaced by the year files
    return d


def load_table(name: str, columns: list[str] | None = None) -> pd.DataFrame:
    if name in SPLIT_BY_YEAR and _split_dir(name).is_dir():
        files = sorted(_split_dir(name).glob("*.parquet"))
        df = pd.concat([pd.read_parquet(f, columns=columns) for f in files], ignore_index=True)
        sort = [c for c in SPLIT_BY_YEAR[name][1] if c in df.columns]
        return df.sort_values(sort, kind="mergesort").reset_index(drop=True) if sort else df
    return pd.read_parquet(table_path(name), columns=columns)


def has_table(name: str) -> bool:
    return table_path(name).exists() or (name in SPLIT_BY_YEAR and _split_dir(name).is_dir())


def raw_path(*parts: str) -> Path:
    path = RAW_DIR.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save_json(obj, *parts: str) -> Path:
    path = raw_path(*parts)
    path.write_text(json.dumps(obj), encoding="utf-8")
    return path


def econ_table() -> str:
    """The economic calendar table: `econ_events` (EODHD + Nasdaq / Forex
    Factory, built by econ_calendar.build) when it exists, else EODHD's."""
    return "econ_events" if has_table("econ_events") else "eodhd_econ_events"
