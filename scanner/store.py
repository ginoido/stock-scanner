"""Reading and writing tables and raw files under the data directory."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .settings import CLEAN_DIR, RAW_DIR


def table_path(name: str) -> Path:
    return CLEAN_DIR / f"{name}.parquet"


def save_table(df: pd.DataFrame, name: str) -> Path:
    path = table_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def load_table(name: str, columns: list[str] | None = None) -> pd.DataFrame:
    return pd.read_parquet(table_path(name), columns=columns)


def has_table(name: str) -> bool:
    return table_path(name).exists()


def raw_path(*parts: str) -> Path:
    path = RAW_DIR.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save_json(obj, *parts: str) -> Path:
    path = raw_path(*parts)
    path.write_text(json.dumps(obj), encoding="utf-8")
    return path
