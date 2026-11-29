"""Loads config files and defines where data is stored."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = Path(os.environ.get("SCANNER_DATA_DIR", ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"        # downloaded files kept as-is
CLEAN_DIR = DATA_DIR / "clean"    # parsed tables (parquet)


@lru_cache
def settings() -> dict:
    with open(CONFIG_DIR / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache
def sec_concepts() -> dict[str, set[str]]:
    with open(CONFIG_DIR / "sec_concepts.yaml", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return {taxonomy: set(tags) for taxonomy, tags in raw.items()}


def sec_user_agent() -> str:
    return os.environ.get("SEC_USER_AGENT") or settings()["http"]["default_user_agent"]
