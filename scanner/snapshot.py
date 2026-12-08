"""Keep the results of paid Claude API runs in git.

`data/` is git-ignored and lost with the machine; rebuilding it is free
(`python -m scanner all`), but the Claude extractions cost money and time.
Their outputs are small (~1.5 MB), so they are copied to `snapshots/claude/`
and committed. `python -m scanner all` restores them first.

    python -m scanner snapshot   # data -> snapshots (then commit and push)
    python -m scanner restore    # snapshots -> data (only missing files)
"""
from __future__ import annotations

import logging
import shutil

from .settings import CLEAN_DIR, RAW_DIR, ROOT

log = logging.getLogger(__name__)

SNAP_DIR = ROOT / "snapshots" / "claude"
# Tables used by the valuation (first group) and the raw Claude answers and
# inputs needed to rebuild them without paying again (second group)
TABLES = [
    "debt_extracted", "captive_finance", "oil_reserves", "oil_reserves_xbrl", "sec_facts_interim",
    "interim_checks",
    "debt_missing_set", "debt_missing_v1_results", "debt_missing_debt",
    "debt_retry_set", "debt_retry_v1_results", "debt_retry_debt",
    "debt_retry2_set", "debt_retry2_v1_results", "debt_retry2_debt",
    "captive_set", "captive_results", "captive_results_1", "captive_results_2", "captive_results_3",
    "oil_test_set", "oil_test_results", "oil_all_set", "oil_all_results",
    "interim_set", "interim_results", "interim_quote_check",
    "interim_test_set", "interim_test_results", "interim_test2_set", "interim_test2_results",
    "extract_test_set", "extract_test_results", "extract_test_v2_results", "extract_test_v3_results",
    "kpi_latest", "kpi_test_set", "kpi_test_results", "kpi_all_set", "kpi_all_results",
    "contingent_latest", "contingent_items", "contingent_test_set", "contingent_test_results",
    "contingent_all_set", "contingent_all_results",
    "news_claude_test_set", "news_claude_test_results", "news_claude_test_results_v1",
]


def save() -> int:
    (SNAP_DIR / "raw").mkdir(parents=True, exist_ok=True)
    n = 0
    for t in TABLES:
        src = CLEAN_DIR / f"{t}.parquet"
        if src.exists():
            shutil.copy2(src, SNAP_DIR / f"{t}.parquet")
            n += 1
        else:
            log.warning("Not in data: %s", t)
    # runs of the daily update (interim_d20261201_set, debt_d..._v1_results...)
    for src in CLEAN_DIR.glob("*_d20[0-9][0-9][0-9][0-9][0-9][0-9]*.parquet"):
        shutil.copy2(src, SNAP_DIR / src.name)
        n += 1
    for src in (RAW_DIR / "claude").glob("*.json"):   # batch ids and usage
        shutil.copy2(src, SNAP_DIR / "raw" / src.name)
    log.info("Snapshot: %d tables -> %s (commit and push it)", n, SNAP_DIR)
    return n


def restore(overwrite: bool = False) -> int:
    """Copies the snapshot into data/ (missing files only unless overwrite)."""
    if not SNAP_DIR.exists():
        log.info("No snapshot to restore")
        return 0
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "claude").mkdir(parents=True, exist_ok=True)
    n = 0
    for src in SNAP_DIR.glob("*.parquet"):
        dst = CLEAN_DIR / src.name
        if overwrite or not dst.exists():
            shutil.copy2(src, dst)
            n += 1
    for src in (SNAP_DIR / "raw").glob("*.json"):
        dst = RAW_DIR / "claude" / src.name
        if overwrite or not dst.exists():
            shutil.copy2(src, dst)
    log.info("Restored %d Claude result tables from %s", n, SNAP_DIR)
    return n
