"""Runs the fundamental analysis for a date and saves the valuation table.

    python -m scanner analyze
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import fx, metrics as M, store, valuation as V

log = logging.getLogger(__name__)

NOT_MONEY = ("shares", "fp", "currency", "cik", "period_end", "available_date", "proved_reserves")


def money_columns(fund: pd.DataFrame) -> list[str]:
    return [c for c in fund.columns
            if not any(k in c for k in NOT_MONEY) and pd.api.types.is_numeric_dtype(fund[c])]


def risk_free(as_of: pd.Timestamp) -> float:
    fred = store.load_table("fred")
    s = fred[(fred["series"] == "DGS10") & (fred["date"] <= as_of)]
    return float(s["value"].iloc[-1]) / 100


def equity_risk_premium(as_of: pd.Timestamp) -> float:
    d = store.load_table("damodaran_histimpl_historical_impl_premiums")
    d = d[pd.to_numeric(d["Year"], errors="coerce").notna()].copy()
    d["Year"] = d["Year"].astype(float).astype(int)
    d = d[d["Year"] < as_of.year]  # year-end estimate published in January
    return float(pd.to_numeric(d["Implied ERP (FCFE)"], errors="coerce").dropna().iloc[-1])


def analyze(as_of: pd.Timestamp | None = None, save: bool = True) -> pd.DataFrame:
    as_of = as_of or pd.Timestamp.today().normalize()
    fund = store.load_table("fundamentals_latest")
    fund = fx.to_usd(fund, money_columns(fund))
    acc = M.accounting_metrics(fund)
    full = fund.merge(acc.drop(columns=["available_date", "currency"]), on=["cik", "period_end"])
    full["gross_profit"] = full["gross_margin"] * full["ttm_revenue"]
    full = full.merge(V.history_features(full), on=["cik", "period_end"])

    snap = M.latest_as_of(full, as_of)
    u = store.load_table("universe")
    snap = snap.merge(u[["cik", "ticker", "name", "sector", "sub_industry", "market_cap",
                         "market_cap_source", "price", "avg_dollar_volume"]], on="cik")
    snap = M.valuation_multiples(snap)
    if store.has_table("clinical_trials"):
        snap = snap.merge(V.pipeline_features(store.load_table("clinical_trials")), on="cik", how="left")

    prices = store.load_table("prices_daily")
    bench = store.load_table("prices_benchmarks")
    snap["beta_raw"] = snap["ticker"].map(V.betas(prices, bench, as_of))
    rf, erp = risk_free(as_of), equity_risk_premium(as_of)
    snap = V.cost_of_capital(snap, rf, erp)
    snap = pd.concat([snap, V.dcf(snap, rf), V.excess_return(snap, rf), V.relative(snap),
                      V.biotech(snap)], axis=1)
    snap = pd.concat([snap, V.combine(snap)], axis=1)
    snap["warnings"] = V.warnings(snap)
    snap["fx_missing"] = snap["currency"] != "USD"
    for c in [c for c in snap.columns if c.startswith("fair_value") or c in ("upside",)]:
        snap.loc[snap["fx_missing"], c] = np.nan
    snap["rankable"] = snap["fair_value_base"].notna() & ~snap["needs_review"].fillna(False).astype(bool)
    snap["as_of"] = as_of
    log.info("Valued %d of %d companies (rf %.2f%%, ERP %.2f%%)",
             snap["fair_value_base"].notna().sum(), len(snap), rf * 100, erp * 100)
    if save:
        store.save_table(snap, "valuation_latest")
    return snap
