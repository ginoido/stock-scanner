"""Runs the fundamental analysis for a date and saves the valuation table.

    python -m scanner analyze
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import captive, fx, metrics as M, store, valuation as V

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


def add_extracted_debt(fund: pd.DataFrame) -> pd.DataFrame:
    """Debt read from the filing text by Claude (table debt_extracted), for
    companies whose XBRL has no usable debt tag. Joined on company and period
    end, and only when the currency matches; used only where XBRL debt is
    missing (see metrics.accounting_metrics)."""
    if not store.has_table("debt_extracted"):
        return fund
    ext = store.load_table("debt_extracted", columns=[
        "cik", "period_end", "currency", "debt_extracted"])
    ext["period_end"] = pd.to_datetime(ext["period_end"])
    fund = fund.merge(ext.rename(columns={"currency": "_ext_currency"}),
                      on=["cik", "period_end"], how="left")
    # Debt reported in another currency than the statements: convert it at
    # the period-end rate (e.g. YPF statements in ARS, debt table in USD)
    diff = fund["_ext_currency"].notna() & (fund["_ext_currency"] != fund["currency"])
    if diff.any():
        rates = fx.usd_rates()
        conv = (fx.rate_on(rates, fund.loc[diff, "_ext_currency"], fund.loc[diff, "period_end"])
                / fx.rate_on(rates, fund.loc[diff, "currency"], fund.loc[diff, "period_end"]))
        fund.loc[diff, "debt_extracted"] = fund.loc[diff, "debt_extracted"] * conv
    log.info("Debt from filing text joined for %d companies (%d converted from another currency)",
             fund["debt_extracted"].notna().sum(), diff.sum())
    return fund.drop(columns="_ext_currency")


def fix_market_cap(snap: pd.DataFrame, tolerance: float = 1.5) -> pd.DataFrame:
    """Our market cap counts the shares in the filing (or Yahoo's quote at the
    time the list was built). For companies with several share classes or
    exchangeable units (Up-C: IBKR, BX, TPG...) and after a merger or
    spin-off that changed the share count (KMB, WAT, SNDK), it can be far too
    low, which inflates the upside. When Yahoo's latest all-class market cap
    is more than `tolerance` times ours, use it (flag market_cap_replaced)."""
    snap["market_cap_replaced"] = False
    if not store.has_table("yahoo_info"):
        return snap
    y = store.load_table("yahoo_info", columns=["ticker", "marketCap"]).drop_duplicates("ticker")
    ym = pd.to_numeric(y.set_index("ticker")["marketCap"].replace("nan", np.nan), errors="coerce")
    ym = snap["ticker"].map(ym)
    low = ym > tolerance * snap["market_cap"]
    snap.loc[low, "market_cap"] = ym[low]
    snap.loc[low, "market_cap_source"] = "yahoo_all_classes"
    snap["market_cap_replaced"] = low
    log.info("Market cap replaced by Yahoo all-class value for %d companies", int(low.sum()))
    return snap


def analyze(as_of: pd.Timestamp | None = None, save: bool = True) -> pd.DataFrame:
    as_of = as_of or pd.Timestamp.today().normalize()
    fund = add_extracted_debt(store.load_table("fundamentals_latest"))
    fund = fx.to_usd(fund, money_columns(fund))
    acc = M.accounting_metrics(fund)
    full = fund.merge(acc.drop(columns=["available_date", "currency"]), on=["cik", "period_end"])
    full["gross_profit"] = full["gross_margin"] * full["ttm_revenue"]
    full = full.merge(V.history_features(full), on=["cik", "period_end"])

    snap = M.latest_as_of(full, as_of)
    u = store.load_table("universe")
    snap = snap.merge(u[["cik", "ticker", "name", "sector", "sub_industry", "market_cap",
                         "market_cap_source", "price", "avg_dollar_volume"]], on="cik")
    snap = fix_market_cap(snap)
    snap = captive.adjust_snapshot(snap)   # finance arms valued apart
    snap = M.valuation_multiples(snap)
    if store.has_table("clinical_trials"):
        snap = snap.merge(V.pipeline_features(store.load_table("clinical_trials")), on="cik", how="left")

    prices = store.load_table("prices_daily")
    bench = store.load_table("prices_benchmarks")
    snap["beta_raw"] = snap["ticker"].map(V.betas(prices, bench, as_of))
    rf, erp = risk_free(as_of), equity_risk_premium(as_of)
    snap = V.cost_of_capital(snap, rf, erp)
    dcf = V.dcf(snap, rf)
    fin_value = captive.finance_arm_value(snap, rf)
    dcf = dcf.add(fin_value, axis=0)   # sum of the parts for captive-finance companies
    snap["finance_arm_value"] = fin_value.where(snap["captive_adjusted"])
    snap = pd.concat([snap, dcf, V.excess_return(snap, rf), V.relative(snap),
                      V.biotech(snap)], axis=1)
    snap = pd.concat([snap, V.combine(snap)], axis=1)
    # captive finance arm not separated: value unreliable, keep out of rankings
    snap["needs_review"] = snap["needs_review"].fillna(False).astype(bool) | snap["captive_unadjusted"]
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
