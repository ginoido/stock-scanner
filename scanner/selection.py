"""How Buffett selects, beyond the value itself (docs/valuation_method.md
v4.0, principles 18-23; approved by the user 2026-12-03).

Certainty (step 9), each -10 points:
- fast_changing_industry (2007: "industries prone to rapid and continuous
  change" preclude certainty): the sub-industry's 5-year "mortality" is in
  the top quarter of sub-industries (table `industry_mortality`).
- earnings_inconsistent (acquisition criteria: "demonstrated consistent
  earning power"): NOPAT fell > 25% in >= 3 of the last 10 years (2020
  ignored; cyclicals not tested, they are already marked down).
- growth_above_base_rate (Mauboussin's base rates; Buffett: "future
  projections are of no interest"): the base case's 5-year revenue CAGR
  above the 90th percentile of what companies of that size achieved
  (table `growth_base_rates`).
Management red flags (step 4), counted with the other red flags:
- flag_buyback_above_value (2011, judged by the outcome, decided
  2026-12-03): buybacks of the 5 fiscal years ending 3 years ago, each
  year at its average price; 3 years later the shares bought are worth
  < 75% of what was paid (dollar-weighted), buybacks >= 2% of market cap.
- flag_failed_acquisitions (1989, institutional imperative): impairments
  over 5 years > 20% of goodwill + intangibles at the start.
- flag_heavy_stock_pay (1993: rewards to management "rather than to
  itself"): stock pay > 20% of NOPAT over 3 years.
Information only (step 10): Graham net-net and defensive criteria count,
selection rank of cheap stocks (certainty, quality, safety), market level.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import store
from .metrics import col, safe_div

log = logging.getLogger(__name__)

NOPAT_DROP, DROP_YEARS, SKIP_YEARS = 0.25, 3, {2020}
MORTALITY_YEARS, MORTALITY_Q, MIN_COHORT, MIN_REVENUE = 5, 0.75, 10, 5e7
BASE_RATE_Q = 0.90
SIZE_BUCKETS = [0, 2.5e8, 1e9, 5e9, 2.5e10, np.inf]
BUYBACK_MIN, BUYBACK_LAG, BUYBACK_OUTCOME = 0.02, 3, 0.75
IMPAIR_SHARE, SBC_SHARE = 0.20, 0.20

_CACHE: dict = {}


def _table(name: str) -> pd.DataFrame:
    if name not in _CACHE:
        _CACHE[name] = store.load_table(name) if store.has_table(name) else pd.DataFrame()
    return _CACHE[name]


def _latest_as_of(t: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    if t.empty:
        return t
    d = t.loc[t["as_of"] <= as_of, "as_of"]
    return t[t["as_of"] == d.max()] if len(d) else t.iloc[:0]


# ---------------------------------------------------------------- tables (built from the backtest statements)

def _rev_at(full: pd.DataFrame, at: pd.Timestamp, window_days: int = 460) -> pd.DataFrame:
    f = full[(full["available_date"] <= at) & (full["available_date"] > at - pd.Timedelta(days=window_days))
             & (col(full, "ttm_revenue") > 0)]
    return f.sort_values("available_date").groupby("cik").tail(1)[["cik", "ttm_revenue", "available_date"]]


def mortality_at(full: pd.DataFrame, sub: pd.Series, prices: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Share of a sub-industry's companies (revenue >= $50M, 5 years ago)
    that since lost half their revenue, or stopped trading at less than half
    their price then (an acquisition at a higher price is not a failure)."""
    c = as_of - pd.DateOffset(years=MORTALITY_YEARS)
    r0 = _rev_at(full, c)
    r0 = r0[r0["ttm_revenue"] >= MIN_REVENUE].set_index("cik")["ttm_revenue"]
    last = full[(full["available_date"] <= as_of) & (col(full, "ttm_revenue") > 0)]
    last = last.sort_values("available_date").groupby("cik")["ttm_revenue"].last()
    p = prices[prices["date"] <= as_of]
    p0 = p[p["date"] <= c].sort_values("date").groupby("cik")["adj_close"].last()
    pl = p.sort_values("date").groupby("cik").agg(last_date=("date", "last"), last_px=("adj_close", "last"))
    d = pd.DataFrame({"rev0": r0})
    d["rev_last"] = d.index.map(last)
    d["px0"] = d.index.map(p0)
    d = d.join(pl)
    gone = d["last_date"] < as_of - pd.DateOffset(months=3)
    failed = (d["rev_last"] < 0.5 * d["rev0"]) | (gone & (safe_div(d["last_px"], d["px0"]) < 0.5))
    d["failed"] = failed.fillna(False)
    d["sub_industry"] = d.index.map(sub)
    g = d.dropna(subset=["sub_industry"]).groupby("sub_industry")["failed"].agg(["size", "mean"])
    g = g.rename(columns={"size": "cohort_n", "mean": "mortality"})
    g = g[g["cohort_n"] >= MIN_COHORT].reset_index()
    g["as_of"] = as_of
    g["fast_changing"] = g["mortality"] >= g["mortality"].quantile(MORTALITY_Q) if len(g) else False
    return g


def base_rates_at(full: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Realised 5-year revenue CAGR of every company whose 5-year window
    ended in the last 5 years (one per company, the latest), by size at the
    start of the window."""
    f = full[(full["available_date"] <= as_of) & (col(full, "ttm_revenue") > 0)
             & (full["period_end"] > as_of - pd.DateOffset(years=5))]
    end = f.sort_values("period_end").groupby("cik").tail(1)[["cik", "period_end", "ttm_revenue"]]
    hist = full[(full["available_date"] <= as_of) & (col(full, "ttm_revenue") > 0)][["cik", "period_end", "ttm_revenue"]]
    m = end.merge(hist, on="cik", suffixes=("", "_0"))
    gap = (m["period_end"] - m["period_end_0"]).dt.days
    m = m[(gap - 1826).abs() <= 120]
    m = m.assign(err=(gap - 1826).abs()).sort_values("err").drop_duplicates("cik")
    m["cagr5"] = (m["ttm_revenue"] / m["ttm_revenue_0"]) ** (365.25 / gap.loc[m.index]) - 1
    m["bucket"] = pd.cut(m["ttm_revenue_0"], SIZE_BUCKETS, labels=False, right=False)
    g = m.groupby("bucket")["cagr5"].agg(n="size", p50=lambda x: x.quantile(0.5),
                                         p90=lambda x: x.quantile(BASE_RATE_Q)).reset_index()
    g = g[g["n"] >= 30]
    g["as_of"] = as_of
    return g


def build_tables() -> None:
    """python -m scanner backtest selection-tables: yearly (and today's)
    sub-industry mortality and growth base rates, from all backtest
    statements (dead companies included, point in time)."""
    from . import backtest as B
    info = B.companies()
    full = B.statements(info)
    sub = info.drop_duplicates("cik").set_index("cik")["sub_industry"]
    prices = store.load_table("bt_prices_month", columns=["cik", "date", "adj_close"])
    dates = list(pd.date_range("2012-12-31", pd.Timestamp.today(), freq="YE")) + [pd.Timestamp.today().normalize()]
    mort, base = [], []
    for d in dates:
        mort.append(mortality_at(full, sub, prices, d))
        base.append(base_rates_at(full, d))
    m = pd.concat(mort, ignore_index=True)
    b = pd.concat(base, ignore_index=True)
    store.save_table(m, "industry_mortality")
    store.save_table(b, "growth_base_rates")
    last = m[m["as_of"] == m["as_of"].max()].sort_values("mortality", ascending=False)
    log.info("Industry mortality (5 y) today, highest: %s",
             ", ".join(f"{r.sub_industry} {r.mortality:.0%}" for r in last.head(8).itertuples()))
    log.info("Growth base rates today (5-y revenue CAGR p50 / p90 by size): %s",
             "; ".join(f"{int(r.bucket)}: {r.p50:.1%} / {r.p90:.1%} (n {r.n})"
                       for r in b[b["as_of"] == b["as_of"].max()].itertuples()))


# ---------------------------------------------------------------- per snapshot

def _yearly(full: pd.DataFrame, as_of: pd.Timestamp, years: int) -> pd.DataFrame:
    from .owner import yearly
    return yearly(full, as_of, years=years)


def _earnings_inconsistent(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.Series:
    y = _yearly(full, as_of, 10).sort_values(["cik", "period_end"])
    n = col(y, "nopat")
    prev = n.groupby(y["cik"]).shift(1)
    drop = (prev > 0) & (n < (1 - NOPAT_DROP) * prev) & ~y["year"].isin(SKIP_YEARS)
    count = drop.groupby(y["cik"]).sum()
    return snap["cik"].map(count).fillna(0)


def _forecast_cagr5(s: pd.DataFrame) -> pd.Series:
    g0, gt = col(s, "dcf_growth_start"), col(s, "dcf_growth_long")
    f = (1 + g0) ** 2
    for t in (3, 4, 5):
        f = f * (1 + g0 + (gt - g0) * (t - 2) / 8)
    return f ** (1 / 5) - 1


def _management(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    y5 = _yearly(full, as_of, 5).sort_values(["cik", "period_end"])
    out = pd.DataFrame(index=snap.index)
    # (a) buybacks judged by their outcome (v4.0 as decided 2026-12-03):
    # each fiscal year's buybacks vs the average price that year and the
    # price 3 years after the year end; only buybacks at least 3 years old
    # (window: the 5 fiscal years ending 3 years before as_of). Prices
    # only, no valuation model.
    flag_a = pd.Series(False, index=snap.index)
    px = _table("bt_prices_month")
    if len(px):
        px = px[px["date"] <= as_of][["cik", "date", "adj_close"]]
        ya = _yearly(full, as_of, 9)
        ya = ya[(ya["period_end"] <= as_of - pd.DateOffset(years=BUYBACK_LAG))
                & (ya["period_end"] > as_of - pd.DateOffset(years=BUYBACK_LAG + 5))]
        ya = pd.DataFrame({"cik": ya["cik"], "period_end": ya["period_end"],
                           "buybacks": col(ya, "ttm_buybacks").abs()})
        ya = ya[ya["buybacks"] > 0].drop_duplicates(["cik", "period_end"])
        if len(ya):
            p = px[px["cik"].isin(ya["cik"])].sort_values("date")
            # average price over the fiscal year, and the price 3 years after its end
            pm = p.merge(ya[["cik", "period_end"]], on="cik")
            inyear = (pm["date"] <= pm["period_end"]) & (pm["date"] > pm["period_end"] - pd.DateOffset(years=1))
            avg = pm[inyear].groupby(["cik", "period_end"])["adj_close"].mean()
            ya["paid"] = pd.MultiIndex.from_frame(ya[["cik", "period_end"]]).map(avg)
            later = ya[["cik", "period_end"]].assign(date=ya["period_end"] + pd.DateOffset(years=BUYBACK_LAG))
            later = pd.merge_asof(later.sort_values("date"), p[["cik", "date", "adj_close"]],
                                  on="date", by="cik", direction="backward",
                                  tolerance=pd.Timedelta(days=40))
            ya = ya.merge(later[["cik", "period_end", "adj_close"]].rename(columns={"adj_close": "later"}),
                          on=["cik", "period_end"], how="left").dropna(subset=["paid", "later"])
            ya = ya[ya["paid"] > 0]
            if len(ya):
                g = ya.assign(w=ya["buybacks"] * ya["later"] / ya["paid"]).groupby("cik")
                ratio = g["w"].sum() / g["buybacks"].sum()
                tot = g["buybacks"].sum()
                mc = tot.index.map(snap.set_index("cik")["market_cap"]).to_series(index=tot.index)
                material = safe_div(tot, mc) >= BUYBACK_MIN
                flagged = ratio[(ratio < BUYBACK_OUTCOME) & material]
                flag_a = snap["cik"].isin(flagged.index)
                out["buyback_value_after_3y"] = snap["cik"].map(ratio)
    out["flag_buyback_above_value"] = flag_a
    # (b) impairments vs goodwill + intangibles at the start of the window
    imp = col(y5, "ttm_impairments").abs().groupby(y5["cik"]).sum(min_count=1)
    first = y5.groupby("cik").first()
    base = col(first, "goodwill").fillna(0) + col(first, "intangibles").fillna(0)
    ratio = safe_div(imp, base.where(base > 0))
    out["impairments_to_acquired_5y"] = snap["cik"].map(ratio)
    out["flag_failed_acquisitions"] = (out["impairments_to_acquired_5y"] > IMPAIR_SHARE).fillna(False)
    # (c) stock pay vs NOPAT, 3 years
    y3 = _yearly(full, as_of, 3)
    sbc = col(y3, "ttm_stock_based_comp").abs().groupby(y3["cik"]).sum(min_count=1)
    nop = col(y3, "nopat").groupby(y3["cik"]).sum(min_count=1)
    r3 = safe_div(sbc, nop.where(nop > 0))
    out["stock_pay_to_nopat_3y"] = snap["cik"].map(r3)
    out["flag_heavy_stock_pay"] = (out["stock_pay_to_nopat_3y"] > SBC_SHARE).fillna(False)
    return out


def _graham(s: pd.DataFrame) -> pd.DataFrame:
    """Information only (Graham, The Intelligent Investor ch. 14)."""
    ncav = col(s, "current_assets") - col(s, "total_liabilities")
    out = pd.DataFrame(index=s.index)
    out["graham_net_net"] = (s["market_cap"] < ncav) & (ncav > 0)
    pe = safe_div(s["market_cap"], col(s, "ttm_net_income").where(col(s, "ttm_net_income") > 0))
    pb = safe_div(s["market_cap"], col(s, "equity").where(col(s, "equity") > 0))
    tests = pd.DataFrame({
        "size": col(s, "ttm_revenue") >= 5e8,
        "current_ratio": safe_div(col(s, "current_assets"), col(s, "current_liabilities")) >= 2,
        "debt_vs_ncav": col(s, "long_term_debt_noncurrent").fillna(0)
        <= (col(s, "current_assets") - col(s, "current_liabilities")),
        "no_losses": col(s, "net_margin_min_10y") > 0 if "net_margin_min_10y" in s else col(s, "net_margin_3y") > 0,
        "dividends": col(s, "ttm_dividends_paid").abs() > 0,
        "pe_15": pe <= 15,
        "pe_x_pb": (pe * pb) <= 22.5,
    }, index=s.index).fillna(False)
    out["graham_defensive_count"] = tests.sum(axis=1).astype(int)
    return out


def run(snap: pd.DataFrame, full: pd.DataFrame | None, as_of: pd.Timestamp, cyclical: set) -> pd.DataFrame:
    out = pd.DataFrame(index=snap.index)
    if full is None or snap.empty:
        return out
    cyc = snap["sub_industry"].isin(cyclical)
    # fast-changing industry
    mort = _latest_as_of(_table("industry_mortality"), as_of)
    if len(mort):
        m = mort.set_index("sub_industry")
        out["industry_mortality_5y"] = snap["sub_industry"].map(m["mortality"])
        out["fast_changing_industry"] = snap["sub_industry"].map(m["fast_changing"]).fillna(False).astype(bool)
    else:
        out["industry_mortality_5y"], out["fast_changing_industry"] = np.nan, False
    # consistent earning power
    out["nopat_drop_years_10y"] = _earnings_inconsistent(snap, full, as_of)
    out["earnings_inconsistent"] = (out["nopat_drop_years_10y"] >= DROP_YEARS) & ~cyc
    # growth vs base rates
    br = _latest_as_of(_table("growth_base_rates"), as_of)
    out["forecast_cagr_5y"] = _forecast_cagr5(snap)
    if len(br):
        bucket = pd.cut(col(snap, "ttm_revenue"), SIZE_BUCKETS, labels=False, right=False)
        p90 = bucket.map(br.set_index("bucket")["p90"])
        out["base_rate_p90"] = p90
        out["growth_above_base_rate"] = (out["forecast_cagr_5y"] > p90).fillna(False)
    else:
        out["base_rate_p90"], out["growth_above_base_rate"] = np.nan, False
    # management red flags (added to the red-flag count)
    mg = _management(snap, full, as_of)
    out = pd.concat([out, mg, _graham(snap)], axis=1)
    new_flags = mg[[c for c in mg.columns if c.startswith("flag_")]]
    out["red_flag_count"] = col(snap, "red_flag_count").fillna(0).astype(int) + new_flags.sum(axis=1).astype(int)
    names = new_flags.apply(lambda r: ",".join(k[5:] for k, v in r.items() if v), axis=1)
    old = col(snap, "red_flags").fillna("").astype(str)
    out["red_flags"] = [",".join(x for x in (a, b) if x) for a, b in zip(old, names)]
    return out


def rank_cheap(s: pd.DataFrame) -> pd.Series:
    """Order of the cheap list (Buffett's four filters; Buffett's Alpha:
    cheap, safe, quality): certainty score, then business type and moat,
    then safety (no stress failure, low leverage), then margin of safety."""
    bt = col(s, "business_type").map({"great": 3, "good": 2, "other": 1, "unknown_short_history": 1,
                                      "gruesome": 0}).fillna(0)
    safe = (~col(s, "stress_fail").fillna(False).astype(bool)).astype(int) \
        - col(s, "net_debt_to_ebitda").clip(lower=0, upper=5).fillna(0) / 5
    key = (col(s, "certainty_score").fillna(0) * 1e6 + bt * 1e4 + col(s, "moat_score").fillna(0) * 1e3
           + safe * 1e2 + col(s, "margin_of_safety").fillna(0).clip(-1, 1) * 10)
    r = key.where(col(s, "decision").eq("cheap")).rank(ascending=False, method="first")
    return r


def market_level() -> dict:
    """Buffett's market-level indicator (Fortune 2001), information only:
    market value of corporate equities (Fed Z.1) / nominal GDP."""
    f = _table("fred")
    if f.empty:
        return {}
    eq = f[f["series"] == "NCBEILQ027S"].dropna(subset=["value"]).sort_values("date")
    gdp = f[f["series"] == "GDP"].dropna(subset=["value"]).sort_values("date")
    if eq.empty or gdp.empty:
        return {}
    # Z.1 is in millions of dollars, GDP in billions (annual rate)
    ratio = eq["value"].iloc[-1] / 1000 / gdp["value"].iloc[-1]
    return {"market_value_to_gdp": float(ratio), "as_of": str(eq["date"].iloc[-1])[:10]}
