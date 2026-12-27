"""Runs the fundamental analysis for a date and saves the valuation table.

    python -m scanner analyze
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import captive, fx, metrics as M, store, valuation as V
from .metrics import col, safe_div

log = logging.getLogger(__name__)

NOT_MONEY = ("shares", "fp", "currency", "cik", "period_end", "available_date", "proved_reserves",
             "options_outstanding", "rsu_unvested")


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


STALE_DEBT_DAYS = 400  # oldest extracted debt used for a newer period


def add_extracted_debt(fund: pd.DataFrame) -> pd.DataFrame:
    """Debt read from the filing text by Claude (table debt_extracted), for
    companies whose XBRL has no usable debt tag; used only where XBRL debt is
    missing (see metrics.accounting_metrics). Joined on company and period
    end. When the statements moved to a newer period with no extracted debt
    (e.g. a foreign filer updated from a 6-K, which carries no debt lines),
    the latest earlier extracted debt (at most STALE_DEBT_DAYS older) is used
    and flagged `debt_extracted_stale`."""
    if not store.has_table("debt_extracted"):
        return fund
    ext = store.load_table("debt_extracted", columns=[
        "cik", "period_end", "currency", "debt_extracted"])
    ext["period_end"] = pd.to_datetime(ext["period_end"])
    ext = (ext.dropna(subset=["debt_extracted"])
              .sort_values("period_end").drop_duplicates(["cik", "period_end"], keep="last")
              .rename(columns={"currency": "_ext_currency"}))
    ext["_ext_period"] = ext["period_end"]
    fund = fund.merge(ext, on=["cik", "period_end"], how="left")
    fund["debt_extracted_stale"] = False
    # No debt for this exact period: take the latest earlier one
    miss = fund["debt_extracted"].isna() & fund["period_end"].notna()
    if miss.any():
        left = (fund.loc[miss, ["cik", "period_end"]].reset_index()
                    .sort_values("period_end"))
        right = ext.rename(columns={"period_end": "_pe"}).sort_values("_pe")
        older = pd.merge_asof(left, right, left_on="period_end", right_on="_pe",
                              by="cik", direction="backward",
                              tolerance=pd.Timedelta(days=STALE_DEBT_DAYS))
        older = older.dropna(subset=["debt_extracted"]).set_index("index")
        for c in ["debt_extracted", "_ext_currency", "_ext_period"]:
            fund.loc[older.index, c] = older[c]
        fund.loc[older.index, "debt_extracted_stale"] = True
    # Debt reported in another currency than the statements: convert it at
    # the debt's own period-end rate (e.g. YPF statements in ARS, debt in USD)
    diff = fund["_ext_currency"].notna() & (fund["_ext_currency"] != fund["currency"])
    if diff.any():
        rates = fx.usd_rates()
        when = pd.to_datetime(fund.loc[diff, "_ext_period"])
        conv = (fx.rate_on(rates, fund.loc[diff, "_ext_currency"], when)
                / fx.rate_on(rates, fund.loc[diff, "currency"], when))
        fund.loc[diff, "debt_extracted"] = fund.loc[diff, "debt_extracted"] * conv
    log.info("Debt from filing text joined for %d companies (%d from an older period, "
             "%d converted from another currency)",
             fund["debt_extracted"].notna().sum(), fund["debt_extracted_stale"].sum(), diff.sum())
    return fund.drop(columns=["_ext_currency", "_ext_period"])


def add_oil_reserves(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Standardized measure of proved oil and gas reserves (USD, table
    oil_reserves from `python -m scanner oil`), when not suspect and from a
    year end in the last 18 months. Used by the EV / reserves multiple and the
    E&P net asset value (valuation.combine)."""
    if not store.has_table("oil_reserves"):
        return snap
    o = store.load_table("oil_reserves", columns=["cik", "year_end", "standardized_measure_usd",
                                                  "reserves_suspect", "proved_reserves_mmboe",
                                                  "production_mmboe"])
    o = o[~o["reserves_suspect"].fillna(False).astype(bool) & (o["standardized_measure_usd"] > 0)
          & (pd.to_datetime(o["year_end"]) >= as_of - pd.DateOffset(months=18))]
    sm = snap["cik"].map(o.set_index("cik")["standardized_measure_usd"])
    snap["oil_standardized_measure"] = sm.where(sm.notna(), col_or_nan(snap, "oil_standardized_measure"))
    snap["proved_reserves_mmboe"] = snap["cik"].map(o.set_index("cik")["proved_reserves_mmboe"])
    # Share of revenue that is upstream production (at ~$55/boe). An
    # "E&P" by SIC code with refining / retail / chemicals (Shell, Eni,
    # Petrobras, Ecopetrol) is not worth its reserves alone: the net asset
    # value is used only where production is most of the business.
    prod = snap["cik"].map(o.set_index("cik")["production_mmboe"])
    snap["upstream_share"] = (prod * 1e6 * 55 / snap["ttm_revenue"].where(snap["ttm_revenue"] > 0)).clip(upper=5)
    snap["nav_eligible"] = snap["upstream_share"] >= 0.6
    # the EV / reserves multiple likewise only where reserves are the business
    snap.loc[~snap["nav_eligible"], "oil_standardized_measure"] = np.nan
    log.info("Oil reserves value joined for %d companies (%d mostly upstream)",
             int(sm.notna().sum()), int(snap["nav_eligible"].sum()))
    return snap


def col_or_nan(df: pd.DataFrame, name: str) -> pd.Series:
    return df[name] if name in df else pd.Series(np.nan, index=df.index)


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


SPECIAL_MIN_SHARE = 0.02     # of revenue
SPECIAL_MULTIPLE = 3.0       # times the company's own 10-year median


def add_back_special_charges(snap: pd.DataFrame) -> pd.DataFrame:
    """Impairments / restructuring that are unusual for the company (above
    SPECIAL_MULTIPLE x its 10-year median and above SPECIAL_MIN_SHARE of
    revenue): the part above its usual level is added back: to EBIT and EBITDA in full, to net income after
    a 21% tax. Companies that restructure every year are not adjusted. The
    reported net income stays in ttm_net_income_reported."""
    sp = col(snap, "ttm_special_charges").abs()
    share = safe_div(sp, snap["ttm_revenue"])
    usual = col(snap, "special_ratio_10y").fillna(0)
    unusual = (share > SPECIAL_MIN_SHARE) & (share > SPECIAL_MULTIPLE * usual)
    snap["ttm_net_income_reported"] = snap["ttm_net_income"]
    snap["special_added_back"] = unusual.fillna(False)
    # only the part above the company's usual level: a drug maker that
    # writes off acquired research every year (Pfizer, ~4.5% of revenue)
    # keeps that usual cost in its earnings
    add = (sp - usual * snap["ttm_revenue"]).clip(lower=0).where(snap["special_added_back"], 0).fillna(0)
    snap["ttm_net_income"] = snap["ttm_net_income"] + add * 0.79
    for c in ("ebit", "ebitda"):
        if c in snap:
            snap[c] = snap[c] + add
    log.info("Unusual impairments / restructuring added back for %d companies (%s)",
             int(unusual.sum()), ", ".join(snap.loc[snap["special_added_back"], "ticker"].head(12)))
    return snap


def add_back_acquired_ipr_d(full: pd.DataFrame) -> pd.DataFrame:
    """Method v3.4 step 2: in-process R&D bought outside a business
    combination and written off at once (Merck 2023 $11.4B, 2024 $3.5B) is
    an investment, not an operating cost. The company's usual level (its
    10-year median share of revenue, point in time) stays a cost - a drug
    maker that buys pipeline every year needs it to stay in business - and
    the part above it is added back to EBIT / EBITDA (net income after 21%
    tax). The added-back amounts become capital (`ipr_capital`, the last
    10 years' sum) in invested capital, so ROIC is not flattered."""
    from .owner import W10, _roll
    f = full.sort_values(["cik", "period_end"]).reset_index(drop=True)
    rev = col(f, "ttm_revenue").where(col(f, "ttm_revenue") > 0)
    direct = col(f, "ttm_acquired_ipr_d").abs()
    implied = (col(f, "ttm_rnd") - col(f, "ttm_rd_excl_acquired")).clip(lower=0)
    ipr = direct.fillna(implied).fillna(0)
    f["_ipr_ratio"] = safe_div(ipr, rev).fillna(0)
    usual = _roll(f, "_ipr_ratio", W10, min_periods=1).fillna(0)
    excess = (ipr - usual * rev).clip(lower=0).fillna(0)
    f["acquired_ipr_d"] = ipr
    f["ipr_added_back"] = excess
    for c in ("ebit", "ebitda"):
        if c in f:
            f[c] = f[c] + excess
    if "ttm_net_income" in f:
        f["ttm_net_income"] = f["ttm_net_income"] + excess * 0.79
    f["_ex"] = excess
    yrs = ((f["period_end"] - f.groupby("cik")["period_end"].transform("min")).dt.days / 365.25 + 1).clip(upper=10)
    f["ipr_capital"] = _roll(f, "_ex", W10, how="mean", min_periods=1).fillna(0) * yrs
    n = f.loc[excess > 0, "cik"].nunique()
    log.info("Acquired in-process R&D above the usual level added back: %d companies", n)
    return f.drop(columns=["_ipr_ratio", "_ex"])


LIABILITY_ITEMS = ["long_term_debt_noncurrent", "long_term_debt_total", "debt_current", "debt_combined_total",
                   "short_term_borrowings", "current_liabilities", "total_liabilities",
                   "accounts_payable", "lease_liabilities", "operating_lease_liability",
                   "deferred_revenue"]


def fix_liability_signs(fund: pd.DataFrame) -> pd.DataFrame:
    """Some UK filers tag liabilities as negative numbers (GSK borrowings
    -21.7B, Pearson, WPP, IHG, Polestar): debt then counted as cash and
    inflated the value by its full amount. A liability is never negative:
    absolute value."""
    n = 0
    for c in LIABILITY_ITEMS:
        if c in fund:
            neg = fund[c] < 0
            n += int(neg.sum())
            fund.loc[neg, c] = -fund.loc[neg, c]
    log.info("Negative liabilities turned positive: %d values", n)
    return fund


def fix_interest(fund: pd.DataFrame) -> pd.DataFrame:
    """Interest expense that fell by more than 80% in a year while debt
    stayed within +-30% is almost always a wrong figure (Vodafone's 6-K
    XBRL: $2.6B -> $63M): use the year-ago figure, flag interest_replaced."""
    f = fund.sort_values(["cik", "period_end"]).reset_index(drop=True)
    p = M.year_ago(f)
    ie, ie_p = col(f, "ttm_interest_expense").abs(), col(p, "ttm_interest_expense").abs()
    debt, debt_p = M.total_debt(f), M.total_debt(p)
    bad = (ie < 0.2 * ie_p) & (ie_p > 0) & safe_div(debt, debt_p).between(0.7, 1.3)
    f["interest_replaced"] = bad.fillna(False)
    f.loc[f["interest_replaced"], "ttm_interest_expense"] = ie_p[f["interest_replaced"]]
    log.info("Interest expense replaced by last year's for %d company-periods", int(bad.sum()))
    return f


FLOAT_SUB_INDUSTRIES = {"managed_care"}           # claims payable grow with premiums
FLOAT_SIC = {"6099", "6141", "6153", "6199"}       # payments / consumer-credit fintechs
CASH_CONVERSION_LIMIT = 3.0


def cap_float_fcf(full: pd.DataFrame, u: pd.DataFrame | None = None) -> pd.DataFrame:
    """Operating cash flow of health insurers and payment / fintech companies
    includes money that is not theirs to keep: growth in claims payable,
    customer balances (Wise: cash flow 15x its profit, Oscar 5x). For them,
    and for 'business services' (SIC 7389) companies whose cash flow is over
    CASH_CONVERSION_LIMIT x their profit, free cash flow is capped at the
    earnings-based figure: net income + depreciation - capex. Flag
    fcf_capped_customer_funds."""
    if u is None:   # the backtest passes its own company list
        u = store.load_table("universe", columns=["cik", "sic", "sub_industry"])
    u = u.drop_duplicates("cik")
    sub = full["cik"].map(u.set_index("cik")["sub_industry"])
    sic = full["cik"].map(u.set_index("cik")["sic"]).astype(str)
    ni = col(full, "ttm_net_income")
    ocf = col(full, "ttm_operating_cash_flow")
    earn = ni + col(full, "ttm_depreciation_amortization").fillna(0) - col(full, "ttm_capex").abs().fillna(0)
    group = sub.isin(FLOAT_SUB_INDUSTRIES) | sic.isin(FLOAT_SIC) | \
        ((sic == "7389") & (ni > 0) & (ocf > CASH_CONVERSION_LIMIT * ni))
    cap = group & earn.notna() & (col(full, "fcf_after_sbc") > earn)
    sbc = col(full, "ttm_stock_based_comp").fillna(0)
    full.loc[cap, "fcf_after_sbc"] = earn[cap]
    full.loc[cap, "fcf"] = earn[cap] + sbc[cap]
    full["fcf_capped_customer_funds"] = cap
    latest = full.sort_values("period_end").groupby("cik").tail(1)
    log.info("Free cash flow capped at earnings for float / fintech businesses: %d companies (latest)",
             int(latest["fcf_capped_customer_funds"].sum()))
    return full


COMBINED_LEASE_DEBT_TAGS = ["LongTermDebtAndCapitalLeaseObligations", "DebtAndCapitalLeaseObligations",
                            "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
                            "LongTermDebtAndCapitalLeaseObligationsCurrent"]


def debt_includes_finance_leases(snap: pd.DataFrame) -> pd.Series:
    """True where the company reports its debt with a tag that already
    includes finance (capital) leases for the snapshot's period, so the
    separate finance-lease liability is not added again."""
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    t = pq.read_table(store.table_path("sec_facts"), columns=["cik", "concept", "end"],
                      filters=[("concept", "in", COMBINED_LEASE_DEBT_TAGS)]).to_pandas()
    keys = set(zip(t["cik"], pd.to_datetime(t["end"]).dt.normalize()))
    return pd.Series([(c, pd.Timestamp(e).normalize()) in keys for c, e in zip(snap["cik"], snap["period_end"])],
                     index=snap.index)


COMBINED_PENSION_TAGS = ["PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesNoncurrent",
                         "PensionAndOtherPostretirementAndPostemploymentBenefitPlansLiabilitiesNoncurrent"]


def pension_tag_combined(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.Series:
    """True where the company's balance-sheet pension tag already covers
    retiree health (OPEB) in the last 2 years: its separate OPEB tag is
    then a part of it, not an addition (44 companies tag both)."""
    import pyarrow.parquet as pq
    t = pq.read_table(store.table_path("sec_facts"), columns=["cik", "concept", "end"],
                      filters=[("concept", "in", COMBINED_PENSION_TAGS)]).to_pandas()
    t = t[pd.to_datetime(t["end"]) >= as_of - pd.DateOffset(years=2)]
    return snap["cik"].isin(set(t["cik"]))


UTB_CONCEPTS = {
    "UnrecognizedTaxBenefitsDecreasesResultingFromSettlementsWithTaxingAuthorities": "paid",
    "UnrecognizedTaxBenefitsReductionsResultingFromLapseOfApplicableStatuteOfLimitations": "lapse",
    "UnrecognizedTaxBenefitsDecreasesResultingFromPriorPeriodTaxPositions": "prior",
}
UTB_MIN_YEARS = 3


def tax_paid_share(as_of: pd.Timestamp, years: int = 10) -> tuple[pd.Series, float]:
    """How much of its uncertain-tax reserve each company really paid in
    the last `years` years (ASC 740 roll-forward): settlements with tax
    authorities / (settlements + statute lapses + decreases of prior-year
    positions). Only annual reports known at as_of; a company needs
    >= UTB_MIN_YEARS years of roll-forward. Also the market-wide share
    (amount-weighted) for companies without enough history."""
    import pyarrow.parquet as pq
    t = pq.read_table(store.table_path("sec_facts"), columns=["cik", "concept", "val", "start", "end", "form", "filed"],
                      filters=[("concept", "in", list(UTB_CONCEPTS))]).to_pandas()
    t = t[t["form"].isin(["10-K", "10-K/A", "20-F", "40-F"]) & (t["filed"] <= as_of)
          & (t["end"] > as_of - pd.DateOffset(years=years))]
    t = t[(t["end"] - t["start"]).dt.days.between(350, 380)]
    t = t.sort_values("filed").drop_duplicates(["cik", "concept", "end"], keep="last")
    t["k"] = t["concept"].map(UTB_CONCEPTS)
    w = t.pivot_table(index="cik", columns="k", values="val", aggfunc="sum").abs().fillna(0)
    for k in ("paid", "lapse", "prior"):
        if k not in w:
            w[k] = 0.0
    n_years = t.groupby("cik")["end"].nunique()
    total = w["paid"] + w["lapse"] + w["prior"]
    market = float(w["paid"].sum() / total.sum()) if total.sum() > 0 else 1.0
    share = (w["paid"] / total).where((total > 0) & (n_years.reindex(w.index) >= UTB_MIN_YEARS))
    return share.dropna(), market


def add_contingent(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Contingent liabilities read from the latest annual report's notes
    (contingent.py, USD): accrued (base case) and the extra in the bad
    case. Reports older than 15 months are not used."""
    if not store.has_table("contingent_latest"):
        return snap
    c = store.load_table("contingent_latest")
    c = c[pd.to_datetime(c["reportDate"]) >= as_of - pd.Timedelta(days=460)]
    c = c.drop_duplicates("cik", keep="last").set_index("cik")
    snap["contingent_accrued"] = snap["cik"].map(c["contingent_accrued"])
    snap["contingent_bad_extra"] = snap["cik"].map(c["contingent_bad_extra"])
    snap["contingent_read"] = snap["cik"].isin(c.index)
    snap["contingent_tax_accrued"] = snap["cik"].map(c["contingent_tax_accrued"]) \
        if "contingent_tax_accrued" in c else np.nan
    share, market = tax_paid_share(as_of)
    snap["tax_paid_share"] = snap["cik"].map(share).fillna(market)
    snap["tax_paid_share_source"] = np.where(snap["cik"].isin(share.index), "company", "market")
    return snap


def add_kpis(snap: pd.DataFrame) -> pd.DataFrame:
    """Operating KPI read from the latest filing (kpi.py): name, value,
    period. Shown with the analysis; backlog also as a share of revenue."""
    if not store.has_table("kpi_latest"):
        return snap
    k = store.load_table("kpi_latest", columns=["cik", "kpi", "kpi_value", "period", "currency"])
    k = k.dropna(subset=["kpi_value"]).drop_duplicates("cik", keep="last")
    k = k.rename(columns={"kpi": "kpi_name", "period": "kpi_period", "currency": "kpi_currency"})
    snap = snap.merge(k, on="cik", how="left")
    # revenue in the snapshot is in USD: the ratio only for USD backlogs
    bl = snap["kpi_name"].eq("backlog") & snap["kpi_currency"].fillna("").str.upper().isin(["USD", "$", "US$"])
    snap["backlog_to_revenue"] = safe_div(snap["kpi_value"], snap["ttm_revenue"]).where(bl)
    log.info("Operating KPIs joined for %d companies", int(snap["kpi_value"].notna().sum()))
    return snap


def elapsed_share(period_end: pd.Series, fye: pd.Series) -> pd.Series:
    """Share of the current fiscal year already inside the trailing 12
    months: quarters from the last fiscal year end (MMDD, December when
    unknown) to the latest statements' period end, 0 .. 0.75."""
    pe = pd.to_datetime(period_end)
    mmdd = fye.fillna("1231").astype(str).str.zfill(4)
    m = pd.to_numeric(mmdd.str[:2], errors="coerce").fillna(12).clip(1, 12).astype(int)
    months = (pe.dt.month - m) % 12   # months since the fiscal year end
    q = (months / 3).round() / 4
    return q.where(q < 1, 0.0).clip(0, 0.75)


SCOPE_CHANGE = 0.75   # analysts' this year / last year below this = spin-off, sale or collapse
NEW_ENTITY_DAYS = 360   # a successor needs a full year of its own statements


def add_consensus(snap: pd.DataFrame) -> pd.DataFrame:
    """Analysts' revenue growth, used as the DCF's starting growth: the
    yearly rate from the trailing 12 months to next year's estimate ('+1y'
    avg). The trailing 12 months in the estimates' own currency are rebuilt
    from Yahoo's '0y' numbers: last completed year x (1 - f) + this year's
    estimate x f, f = share of this year already reported (no currency
    mix); years = 2 - f. '+1y' growth alone when '0y' is missing. Number of
    analysts of '+1y'."""
    snap["consensus_revenue_growth"] = np.nan
    snap["consensus_analysts"] = 0.0
    snap["scope_change"] = False
    if not store.has_table("yahoo_revenue_estimate"):
        return snap
    r = store.load_table("yahoo_revenue_estimate",
                         columns=["ticker", "period", "avg", "yearAgoRevenue", "growth", "numberOfAnalysts"])
    num = lambda x: pd.to_numeric(x.replace("nan", np.nan), errors="coerce")
    nxt = r[r["period"] == "+1y"].drop_duplicates("ticker", keep="last").set_index("ticker")
    cur = r[r["period"] == "0y"].drop_duplicates("ticker", keep="last").set_index("ticker")
    # v4.4 (2026-12-13): growth from the trailing 12 months to next year's
    # estimate, not next year alone (one year of a few analysts moved values
    # 40-50% in days: PAAS, IDCC); measured from the TTM, not from the last
    # completed year, or this year's growth (already in the TTM) counts twice
    t = snap.set_index("ticker")
    f = elapsed_share(t["period_end"] if "period_end" in t else pd.Series(pd.NaT, index=t.index),
                      t["fiscal_year_end"] if "fiscal_year_end" in t else pd.Series(None, index=t.index, dtype=object))
    f = f[~f.index.duplicated()].reindex(nxt.index).fillna(0.0)
    ago = num(cur["yearAgoRevenue"]).reindex(nxt.index)
    this = num(cur["avg"]).reindex(nxt.index)
    ttm = ago * (1 - f) + this * f
    rate = (num(nxt["avg"]) / ttm.where((ttm > 0) & (this > 0))) ** (1 / (2 - f)) - 1
    g = rate.where(rate.notna() & num(nxt["avg"]).gt(0), num(nxt["growth"]))
    n = num(nxt["numberOfAnalysts"])
    snap["consensus_revenue_growth"] = snap["ticker"].map(g)
    snap["consensus_analysts"] = snap["ticker"].map(n).fillna(0)
    # 2026-12-15: analysts' estimate for this year below 75% of their own
    # last-year revenue (>= 3 analysts) = the company changed scope (a
    # spin-off or sale: Honeywell 0.54, Resideo 0.39, Aptiv 0.62) or
    # expects a collapse. Our statements still hold the old company, so the
    # value is not comparable with today's price -> review, like a split.
    shrink = (num(cur["avg"]) / num(cur["yearAgoRevenue"]).where(num(cur["yearAgoRevenue"]) > 0)) \
        .lt(SCOPE_CHANGE) & num(cur["numberOfAnalysts"]).ge(3)
    snap["scope_change"] = snap["ticker"].map(shrink).fillna(False).astype(bool)
    log.info("Consensus revenue growth for %d companies (>= 3 analysts: %d)",
             snap["consensus_revenue_growth"].notna().sum(), int((snap["consensus_analysts"] >= 3).sum()))
    return snap


def corporate_actions(snap: pd.DataFrame, prices: pd.DataFrame, max_days: int = 400) -> pd.Series:
    """True when Yahoo shows a split (or a spin-off, which Yahoo books as a
    split) after the period of the latest statements: the statements and the
    share count may no longer match the price."""
    sp = prices.loc[prices["stock_splits"].fillna(0) > 0, ["ticker", "date"]]
    sp = sp[pd.to_datetime(sp["date"]) >= pd.Timestamp.today() - pd.Timedelta(days=max_days)]
    last = pd.to_datetime(sp.groupby("ticker")["date"].max())
    when = snap["ticker"].map(last)
    out = when.notna() & (when > snap["period_end"])
    log.info("Split / spin-off after the latest statements: %d companies (%s)", int(out.sum()),
             ", ".join(snap.loc[out, "ticker"].head(15)))
    return out


def merge_owner(full: pd.DataFrame) -> pd.DataFrame:
    """Owner earnings / ROIC history (owner.py). Its ROIC (tangible
    invested capital) replaces the simpler one of metrics."""
    from . import owner
    h = owner.history(full)
    dup = [c for c in h.columns if c in full.columns and c not in ("cik", "period_end")]
    return full.drop(columns=dup).merge(h, on=["cik", "period_end"])


def _with(snap: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Add / replace columns."""
    return pd.concat([snap.drop(columns=[c for c in new.columns if c in snap.columns]), new], axis=1)


def fill_parent_equity(fund: pd.DataFrame) -> pd.DataFrame:
    """Some filers stopped tagging shareholders' equity and tag only the
    total including non-controlling interests (PPL, PSEG since 2024):
    parent equity = total - minority interest (found 2026-12-04, 117
    companies' latest period)."""
    fund = fund.copy()
    if "equity_incl_nci" in fund:
        alt = fund["equity_incl_nci"] - fund.get("minority_interest", pd.Series(0, index=fund.index)).fillna(0)
        fund["equity"] = fund["equity"].fillna(alt)
    # 2026-12-07: filers that never tag total liabilities (Rayonier):
    # liabilities = (liabilities + equity) - equity incl. minority
    # 2026-12-07: liabilities + equity = total assets by definition, so
    # total assets stand in where the total is not tagged (IFRS filers:
    # Vodafone, TotalEnergies, Sanofi...; 48 companies were missing)
    if "total_liabilities" in fund:
        eq = fund["equity_incl_nci"] if "equity_incl_nci" in fund else pd.Series(np.nan, index=fund.index)
        eq = eq.fillna(fund["equity"] + fund.get("minority_interest", pd.Series(0, index=fund.index)).fillna(0))
        tot = fund["liabilities_and_equity"] if "liabilities_and_equity" in fund \
            else pd.Series(np.nan, index=fund.index)
        if "total_assets" in fund:
            tot = tot.fillna(fund["total_assets"])
        alt = tot - eq
        fund["total_liabilities"] = fund["total_liabilities"].fillna(alt.where(alt >= 0))
    return fill_depreciation(fund)


def fill_depreciation(fund: pd.DataFrame) -> pd.DataFrame:
    """D&A where no combined tag exists (2026-12-07; 205 companies had
    none): (1) the parts summed - depreciation incl. right-of-use assets,
    else PP&E depreciation + right-of-use depreciation, else depletion
    (oil and gas), plus all amortisation (IFRS filers: TSMC, BHP; banks);
    (2) still missing but the latest quarter known: 4 x that quarter
    (companies that tag D&A only in 10-Qs: Rayonier, Group 1), flag
    `da_annualized`."""
    fund = fund.copy()
    # the annualized-YTD marker is a flag, not money (no FX conversion)
    if "ttm_annualized_ytd" in fund:
        fund["annualized_ytd"] = fund.pop("ttm_annualized_ytd").notna()
    nan = pd.Series(np.nan, index=fund.index)
    g = lambda c: fund[c] if c in fund else nan
    for p in ("ttm_", "q_"):
        if f"{p}depreciation_amortization" not in fund:
            continue
        dep = g(f"{p}depreciation_total").abs() \
            .fillna(g(f"{p}depreciation_ppe_only").abs() + g(f"{p}depreciation_rou").abs().fillna(0)) \
            .fillna(g(f"{p}depletion").abs())
        parts = dep + g(f"{p}amortization_all").abs().fillna(0)
        # D&A reported only with impairments: less the impairments tagged
        incl = g(f"{p}da_incl_impairment").abs() - g(f"{p}impairment_ppe").fillna(0).clip(lower=0) \
            - g(f"{p}impairment_intangibles").fillna(0).clip(lower=0)
        parts = parts.fillna(incl.where(incl > 0))
        miss = fund[f"{p}depreciation_amortization"].isna()
        fund[f"{p}depreciation_amortization"] = fund[f"{p}depreciation_amortization"].fillna(parts)
        fund[f"{p}da_from_parts"] = miss & parts.notna()
    if "ttm_depreciation_amortization" in fund and "q_depreciation_amortization" in fund:
        miss = fund["ttm_depreciation_amortization"].isna() & fund["q_depreciation_amortization"].notna()
        fund.loc[miss, "ttm_depreciation_amortization"] = 4 * fund.loc[miss, "q_depreciation_amortization"].abs()
        fund["da_annualized"] = miss
    return fund


def interim_debt_without_leases(fund: pd.DataFrame) -> pd.DataFrame:
    """Debt read by Claude from a 6-K is borrowings WITHOUT leases (the
    prompt says so), even where the annual report shows leases inside a
    debt line. For those periods leases are not "in debt": the bridge adds
    the lease liabilities (2026-12-13 control: Shell Q3 2026 debt $41.9B
    without its $34B of leases; total debt printed $76.1B)."""
    if not store.has_table("sec_facts_interim") or "leases_in_debt" not in fund:
        return fund
    from .interim import _concepts
    cs = _concepts()
    debt_concepts = {c for f in ("debt_current", "long_term_debt_noncurrent") for c in cs.get(f, {}).values()}
    i = store.load_table("sec_facts_interim", columns=["cik", "concept", "end"])
    keys = set(map(tuple, i.loc[i["concept"].isin(debt_concepts), ["cik", "end"]].drop_duplicates().to_numpy()))
    hit = pd.Series([(c, e) in keys for c, e in zip(fund["cik"], fund["period_end"])], index=fund.index)
    fund.loc[hit, "leases_in_debt"] = False
    return fund


def analyze(as_of: pd.Timestamp | None = None, save: bool = True) -> pd.DataFrame:
    as_of = as_of or pd.Timestamp.today().normalize()
    fund = fill_parent_equity(fix_interest(add_extracted_debt(fix_liability_signs(
        store.load_table("fundamentals_latest")))))
    if store.has_table("lease_presentation"):   # leases inside a debt line (IFRS)
        lp = store.load_table("lease_presentation").drop_duplicates("cik", keep="last")
        fund["leases_in_debt"] = fund["cik"].map(lp.set_index("cik")["leases_separate"].eq(False))
        fund = interim_debt_without_leases(fund)
    fund["statement_currency"] = fund["currency"]
    fund = fx.to_usd(fund, money_columns(fund))
    acc = M.accounting_metrics(fund)
    full = fund.merge(acc.drop(columns=["available_date", "currency"]), on=["cik", "period_end"])
    full["gross_profit"] = full["gross_margin"] * full["ttm_revenue"]
    full = cap_float_fcf(full)
    full = add_back_acquired_ipr_d(full)
    full = full.merge(V.history_features(full), on=["cik", "period_end"])
    full = merge_owner(full)

    snap = M.latest_as_of(full, as_of)
    u = store.load_table("universe")
    snap = snap.merge(u[["cik", "ticker", "name", "sector", "sub_industry", "market_cap",
                         "market_cap_source", "price", "avg_dollar_volume", "fiscal_year_end"]], on="cik")
    snap = fix_market_cap(snap)
    if store.has_table("sec_facts_eodhd"):   # eodhd_interim.py: newest period from EODHD
        e = store.load_table("sec_facts_eodhd", columns=["cik", "end"]).groupby("cik")["end"].max()
        snap["statements_from_eodhd"] = snap["period_end"].eq(snap["cik"].map(e))
    if store.has_table("sec_facts_yahoo"):   # yahoo_statements.py: newest period from Yahoo
        y = store.load_table("sec_facts_yahoo", columns=["cik", "end"]).groupby("cik")["end"].max()
        snap["statements_from_yahoo"] = snap["period_end"].eq(snap["cik"].map(y))
    snap = add_back_special_charges(snap)
    snap = add_oil_reserves(snap, as_of)
    snap = captive.adjust_snapshot(snap)   # finance arms valued apart
    snap = M.valuation_multiples(snap)
    if store.has_table("clinical_trials"):
        snap = snap.merge(V.pipeline_features(store.load_table("clinical_trials")), on="cik", how="left")

    prices = store.load_table("prices_daily")
    snap = add_consensus(snap)
    snap = add_kpis(snap)
    snap = add_contingent(snap, as_of)
    from . import listed_investments   # v5.0: listed investees at market value
    snap = listed_investments.add(snap, as_of)
    snap["debt_includes_finance_leases"] = debt_includes_finance_leases(snap)
    snap["pension_tag_combined"] = pension_tag_combined(snap, as_of)
    if store.has_table("equity_income_position"):   # equity_income.py (XBRL calculation tree)
        ep = store.load_table("equity_income_position").drop_duplicates("cik", keep="last")
        snap["equity_income_in_ebit"] = snap["cik"].map(ep.set_index("cik")["position"]).eq("inside")
    snap["corporate_action"] = corporate_actions(snap, prices)
    bench = store.load_table("prices_benchmarks")
    snap["beta_raw"] = snap["ticker"].map(V.betas(prices, bench, as_of))
    rf, erp = risk_free(as_of), equity_risk_premium(as_of)
    from . import sector_models as SM   # method v4.1 part D: a model per sector
    snap["sub_industry"] = SM.refine_sub_industry(snap)
    snap["sector_kind"] = SM.kind(snap)
    # financials' "revenue" in the estimates is defined differently: not used
    fin = snap["sub_industry"].isin(V.FINANCIAL_EXCESS_RETURN | {"bdc", "consumer_finance", "asset_management",
                                                                   "mortgage_reit", "insurance_broker"})
    snap["scope_change"] = col(snap, "scope_change").fillna(False).astype(bool) & ~fin
    snap["corporate_action"] = snap["corporate_action"] | snap["scope_change"]
    # a new reporting entity (bankruptcy emergence, takeover, SPAC, IPO, spin-off)
    # until it has a full year of its own: the older statements do not describe it
    if store.has_table("successor_periods"):
        succ = store.load_table("successor_periods").set_index("cik")["successor_start"]
        start = pd.to_datetime(snap["cik"].map(succ))
        snap["new_entity"] = (start > snap["period_end"] - pd.Timedelta(days=NEW_ENTITY_DAYS)).fillna(False)
    else:
        snap["new_entity"] = False
    snap["corporate_action"] = snap["corporate_action"] | snap["new_entity"]
    log.info("New reporting entity (< a year of own statements): %s",
             ", ".join(snap.loc[snap["new_entity"], "ticker"]) or "none")
    log.info("Scope change (analysts' year < %.0f%% of last year): %d companies (%s)", SCOPE_CHANGE * 100,
             int(snap["scope_change"].sum()), ", ".join(snap.loc[snap["scope_change"], "ticker"].head(20)))
    from . import country_risk   # method v5.3
    snap = country_risk.add(snap)
    snap = V.cost_of_capital(snap, rf, erp)
    dcf = V.dcf(snap, rf, full, as_of)
    fin_value = captive.finance_arm_value(snap, rf)
    for c in ("dcf_low", "dcf_base", "dcf_high"):   # sum of the parts for captive-finance companies
        dcf[c] = dcf[c] + fin_value
    snap["finance_arm_value"] = fin_value.where(snap["captive_adjusted"])
    snap = pd.concat([snap, dcf, V.excess_return(snap, rf), V.relative(snap),
                      V.biotech(snap)], axis=1)
    snap = pd.concat([snap, SM.run(snap, full, as_of, rf)], axis=1)
    snap = pd.concat([snap, V.combine(snap)], axis=1)
    # captive finance arm not separated: value unreliable, keep out of rankings
    # method v5.2 (user 2026-12-16): no call on an outdated report. Live only:
    # the backtest keeps its own point-in-time rule (backtest.STALE_DAYS)
    if as_of >= pd.Timestamp.today().normalize() - pd.Timedelta(days=3):
        from . import freshness
        snap = freshness.apply(snap, as_of)
    snap["report_overdue"] = col_or_nan(snap, "report_overdue").fillna(False).astype(bool)
    snap["needs_review"] = snap["needs_review"].fillna(False).astype(bool) | snap["captive_unadjusted"] \
        | snap["corporate_action"] | snap["report_overdue"]
    snap["warnings"] = V.warnings(snap)
    snap["review_reason"] = V.review_reasons(snap)
    from . import checks, decision, selection   # method steps 8-9: checks, scenarios, certainty, decision
    snap = _with(snap, selection.run(snap, full, as_of, V.CYCLICAL))   # v4.0: how Buffett selects
    snap = pd.concat([snap, checks.run(snap, as_of, rf, V.CYCLICAL, full=full)], axis=1)
    snap = pd.concat([snap, decision.run(snap, V.CYCLICAL)], axis=1)
    snap["selection_rank"] = selection.rank_cheap(snap)
    lvl = selection.market_level()
    if lvl:
        log.info("Market level (Buffett indicator, information only): equities / GDP = %.0f%% (%s)",
                 100 * lvl["market_value_to_gdp"], lvl["as_of"])
    snap["fx_missing"] = snap["currency"] != "USD"
    for c in [c for c in snap.columns if c.startswith("fair_value") or c in ("upside",)]:
        snap.loc[snap["fx_missing"], c] = np.nan
    snap["rankable"] = snap["fair_value_base"].notna() & ~snap["needs_review"].fillna(False).astype(bool)
    # no call where the value is missing (currency) or flagged for review
    snap.loc[snap["fx_missing"], ["decision", "decision_reason"]] = ["no_value", "no exchange rate"]
    review = snap["needs_review"].fillna(False).astype(bool) & snap["decision"].isin(["cheap", "expensive", "fair"])
    snap.loc[review, "decision"] = "too_hard"
    snap.loc[review, "decision_reason"] = "needs review: " + snap.loc[review, "review_reason"].astype(str)
    # v5.2: an overdue report is the first reason, whatever the other ones
    late = snap["report_overdue"] & snap["decision"].eq("too_hard")
    snap.loc[late, "decision_reason"] = "report overdue (" + snap.loc[late, "report_status"].astype(str) + ")"
    new = snap["new_entity"].fillna(False).astype(bool) & snap["decision"].eq("too_hard")
    snap.loc[new, "decision_reason"] = "new reporting entity (predecessor / successor): less than a year of own statements"
    snap["as_of"] = as_of
    # stage 3: calibrated chance that the cheap / expensive call is right
    from . import backtest
    snap = backtest.probabilities(snap, save=False)
    from . import analogs   # similar past situations: chance, time and why (2026-12-15)
    snap = analogs.apply(snap, save=False)
    log.info("Valued %d of %d companies (rf %.2f%%, ERP %.2f%%)",
             snap["fair_value_base"].notna().sum(), len(snap), rf * 100, erp * 100)
    if save:
        store.save_table(snap, "valuation_latest")
    return snap
