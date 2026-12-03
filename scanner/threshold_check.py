"""Control of a few thresholds the method left to judgement (method v3.4,
part 8 / decision 12, user 2026-12-03).

NOT a tuning tool: the backtest is a control only. Each variant switches
one rule off or to a nearby value; the question is only whether the rule
as written is clearly WRONG (its "cheap" calls clearly worse than without
it), never which number would have been "best" in the past.

Months: every third month end 2012-2024 (52 snapshots, the same for all
variants). Returns from `bt_returns` (12 months, vs the month's median
stock). Output: table `threshold_check` and the log.

python -m scanner threshold-check
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import owner, store

log = logging.getLogger(__name__)

VARIANTS = {
    "base": {},
    "build_ahead_off": {"BUILD_AHEAD_RULE": False},
    "build_ahead_2x": {"BUILD_AHEAD_CAPEX": 2.0},
    "structural_margin_off": {"STRUCTURAL_MARGIN_RULE": False},
    "ronic_shares_strict": {"RONIC_SHARES": (0.25, 0.0, 0.0)},
    "ronic_shares_loose": {"RONIC_SHARES": (0.75, 0.5, 0.25)},
    "recession_milder": {"RECESSION_DROP": (0.20, 0.10)},
}
HISTORY_RULES = {"BUILD_AHEAD_RULE", "BUILD_AHEAD_CAPEX", "STRUCTURAL_MARGIN_RULE"}


def _score(v: pd.DataFrame, r: pd.DataFrame) -> dict:
    m = v.merge(r, on=["cik", "as_of"], how="inner")
    m = m[m["rankable"] & m["vs_median_12m"].notna()]
    out = {"valued": len(m)}
    for call in ("cheap", "fair", "expensive"):
        x = m[m["decision"] == call]
        out[f"n_{call}"] = len(x)
        out[f"beat_{call}"] = float((x["vs_median_12m"] > 0).mean()) if len(x) else np.nan
        out[f"excess_{call}"] = float(x["vs_median_12m"].median()) if len(x) else np.nan
    return out


def run() -> pd.DataFrame:
    from . import backtest as B
    r = store.load_table("bt_returns", columns=["cik", "as_of", "vs_median_12m"])
    months = pd.date_range("2012-03-31", "2024-12-31", freq="3ME")
    info = B.companies()
    month = store.load_table("bt_prices_month")
    week = store.load_table("bt_prices_week")
    bench = store.load_table("bt_benchmarks").rename(columns={"code": "ticker"})
    bench["ticker"] = bench["ticker"].astype(str)
    saved = {k: getattr(owner, k) for k in {k for v in VARIANTS.values() for k in v}}
    full_base = B.statements(info)
    adr = B.adr_factor(full_base)
    rows = []
    for name, changes in VARIANTS.items():
        for k, val in changes.items():
            setattr(owner, k, val)
        try:
            full = B.statements(info) if HISTORY_RULES & set(changes) else full_base
            frames = [B.snapshot(d, full, info, month, week, bench, adr) for d in months]
            v = pd.concat(frames, ignore_index=True)[["cik", "as_of", "rankable", "decision"]]
            res = {"variant": name, **_score(v, r)}
            rows.append(res)
            log.info("%-22s cheap %5d beat %.1f%% (median excess %+.1f%%) | expensive %5d beat %.1f%%",
                     name, res["n_cheap"], 100 * res["beat_cheap"], 100 * res["excess_cheap"],
                     res["n_expensive"], 100 * res["beat_expensive"])
        finally:
            for k, val in saved.items():
                setattr(owner, k, val)
    out = pd.DataFrame(rows)
    store.save_table(out, "threshold_check")
    return out
