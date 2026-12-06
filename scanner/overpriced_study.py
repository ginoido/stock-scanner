"""Study of over-priced stocks (control only, 2026-12-06; user approved the
study, NOT a method change): does "expensive" become a useful call when it
is joined with signals known from research to predict weak returns?

Signals (point in time, from fundamentals_pit / _bt as first published):
  net_issuance     diluted shares, change over ~1 year
  asset_growth     total assets, change over ~1 year (Cooper / Gulen / Schill 2008)
  accruals         (net income - operating cash flow) / total assets (Sloan 1996)
  gross_prof       gross profit / total assets (Novy-Marx 2013), low = bad
Financials, REITs and utilities are left out (their balance sheets differ).
Target: the 12 / 24-month return beat the median stock of the same month
(bt_returns.vs_median_* > 0: it is the return minus the month's median). Months 2012-2024, rankable rows only.

`python -m scanner overpriced-study` -> data/raw/backtest/overpriced_study.json
and table `overpriced_study`.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger("scanner")
SKIP_SECTORS = {"Financials", "Real Estate", "Utilities"}
COLS = ["cik", "period_end", "total_assets", "ttm_net_income", "ttm_operating_cash_flow", "ttm_gross_profit",
        "ttm_revenue", "ttm_cost_of_revenue", "ttm_shares_diluted_avg", "shares_outstanding_bs"]
# bad side of each signal: high issuance / growth / accruals, low gross profitability
BAD_HIGH = {"net_issuance": True, "asset_growth": True, "accruals": True, "gross_prof": False}


def _pit() -> pd.DataFrame:
    parts = []
    for t in ["fundamentals_pit", "fundamentals_pit_bt"]:
        try:
            parts.append(store.load_table(t, columns=COLS))
        except Exception as e:   # noqa: BLE001
            log.warning("%s: %s", t, e)
    f = pd.concat(parts, ignore_index=True)
    f["period_end"] = pd.to_datetime(f["period_end"])
    f = f.sort_values(["cik", "period_end"]).drop_duplicates(["cik", "period_end"], keep="last")
    gp = f["ttm_gross_profit"].fillna(f["ttm_revenue"] - f["ttm_cost_of_revenue"])
    ta = f["total_assets"].where(f["total_assets"] > 0)
    f["accruals"] = (f["ttm_net_income"] - f["ttm_operating_cash_flow"]) / ta
    f["gross_prof"] = gp / ta
    sh = f["ttm_shares_diluted_avg"].where(f["ttm_shares_diluted_avg"] > 0)
    # one year back: the period nearest 365 days earlier (300-430 days)
    prev = f[["cik", "period_end", "total_assets"]].assign(sh=sh)
    prev = prev.rename(columns={"period_end": "pe_prev", "total_assets": "ta_prev", "sh": "sh_prev"})
    f = f.assign(sh=sh, target=f["period_end"] - pd.Timedelta(days=365))
    f = pd.merge_asof(f.sort_values("target"), prev.sort_values("pe_prev"), left_on="target", right_on="pe_prev",
                      by="cik", direction="nearest", tolerance=pd.Timedelta(days=65))
    f["asset_growth"] = f["total_assets"] / f["ta_prev"].where(f["ta_prev"] > 0) - 1
    f["net_issuance"] = f["sh"] / f["sh_prev"] - 1
    for c in ["accruals", "asset_growth", "net_issuance"]:
        f.loc[f[c].abs() > 5, c] = np.nan     # unit errors / tiny bases
    return f[["cik", "period_end", "accruals", "gross_prof", "asset_growth", "net_issuance"]]


def _rate(x: pd.Series) -> dict:
    x = x.dropna()
    if not len(x):
        return {"n": 0}
    return {"n": int(len(x)), "beat": round(float((x > 0).mean()) * 100, 1),
            "median_excess": round(float(x.median()) * 100, 1)}


def run() -> dict:
    r = store.load_table("bt_returns", columns=["as_of", "cik", "sector", "sub_industry", "period_end", "rankable",
                                                  "decision", "certainty_grade", "upside", "vs_median_12m",
                                                  "vs_median_24m", "excess_12m"])
    r["as_of"] = pd.to_datetime(r["as_of"])
    r["period_end"] = pd.to_datetime(r["period_end"])
    r = r[(r["as_of"].dt.year.between(2012, 2024)) & r["rankable"].fillna(False).astype(bool)
          & ~r["sector"].isin(SKIP_SECTORS)]
    r = r.merge(_pit(), on=["cik", "period_end"], how="left")
    out: dict = {"rows": int(len(r)), "signals": {}, "expensive_split": {}, "combined": {}}
    bad_cols = []
    for sig, high_bad in BAD_HIGH.items():
        q = r.groupby("as_of")[sig].rank(pct=True)
        if not high_bad:
            q = 1 - q
        r[sig + "_q"] = q            # 1 = worst
        bad = r[sig + "_q"] > 0.8
        good = r[sig + "_q"] <= 0.2
        bad_cols.append(sig + "_bad")
        r[sig + "_bad"] = bad
        out["signals"][sig] = {
            "coverage": round(float(r[sig].notna().mean()) * 100, 1),
            "worst_fifth_12m": _rate(r.loc[bad, "vs_median_12m"]), "best_fifth_12m": _rate(r.loc[good, "vs_median_12m"]),
            "worst_fifth_24m": _rate(r.loc[bad, "vs_median_24m"]), "best_fifth_24m": _rate(r.loc[good, "vs_median_24m"]),
        }
        exp = r["decision"].eq("expensive")
        out["expensive_split"][sig] = {
            "expensive_and_worst_fifth_12m": _rate(r.loc[exp & bad, "vs_median_12m"]),
            "expensive_rest_12m": _rate(r.loc[exp & ~bad, "vs_median_12m"]),
            "expensive_and_worst_fifth_24m": _rate(r.loc[exp & bad, "vs_median_24m"]),
        }
    r["bad_count"] = r[bad_cols].sum(axis=1)
    known = r[[c for c in BAD_HIGH]].notna().sum(axis=1) >= 3
    exp = r["decision"].eq("expensive")
    for k in range(0, 5):
        m = known & (r["bad_count"] == k)
        out["combined"][f"bad_{k}"] = {"all_12m": _rate(r.loc[m, "vs_median_12m"]),
                                       "all_24m": _rate(r.loc[m, "vs_median_24m"]),
                                       "expensive_12m": _rate(r.loc[m & exp, "vs_median_12m"]),
                                       "expensive_24m": _rate(r.loc[m & exp, "vs_median_24m"]),
                                       "cheap_12m": _rate(r.loc[m & r["decision"].eq("cheap"), "vs_median_12m"])}
    # by period: does "expensive with >= 2 bad signals" hold in and out of sample?
    sel = known & exp & (r["bad_count"] >= 2)
    out["expensive_2plus_by_period"] = {
        "2012-2018": _rate(r.loc[sel & (r["as_of"].dt.year <= 2018), "vs_median_12m"]),
        "2019-2024": _rate(r.loc[sel & (r["as_of"].dt.year >= 2019), "vs_median_12m"])}
    out["expensive_2plus_by_year"] = {int(y): _rate(g["vs_median_12m"]) for y, g in r[sel].groupby(r["as_of"].dt.year)}
    out["all_expensive_12m"] = _rate(r.loc[exp, "vs_median_12m"])
    out["all_rows_12m"] = _rate(r["vs_median_12m"])
    p = store.save_json(out, "backtest", "overpriced_study.json")
    store.save_table(r[["as_of", "cik", "decision", "accruals", "gross_prof", "asset_growth", "net_issuance",
                           "bad_count"]].reset_index(drop=True), "overpriced_study")
    log.info("overpriced study -> %s", p)
    return out
