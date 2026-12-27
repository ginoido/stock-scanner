"""Owner earnings, returns on capital and the owner-earnings DCF
(docs/valuation_method.md v3.0, steps 2-4, 6 and 8; build order part 7.1).

Per company-period (point in time, `history`):
  tax_norm          3-year median effective tax rate, 15%-30% (step 2)
  ebit_adj          operating income + amortization of acquired intangibles
                    (1986 letter: accounting, not economics)
  nopat             ebit_adj x (1 - tax_norm)
  invested_capital  operating working capital + net PP&E + intangibles,
                    without goodwill (step 4); _gw = with goodwill
  roic              nopat / average invested capital (year-ago and now)
  ronic_5y          (NOPAT now - 5 years ago) / (capital added in 5 years)
  maintenance capex the higher of (1) Greenwald: capex - PP&E/sales x sales
                    growth, (2) depreciation without acquired amortization
                    (x inflation for older asset-heavy plants); (3) total
                    capex is used only in the bad case (step 3)
  maint_gap_ratio   (maintenance capex - depreciation) / revenue, 3-y median
  owner_earnings    NOPAT - maintenance gap (before growth investment)

At a snapshot (`moat`): provisional moat score 0-5 (step 4; the full
quality step comes in build part 3) and long-run RONIC by moat.

`dcf` (step 6 / 8): 10 explicit years + terminal value. Revenue growth
fades to g; operating margin converges in 5 years to the normalized
(10-year median; cyclicals not above the 3-year median); each year
growth investment = rise in NOPAT / RONIC, owner earnings = NOPAT -
maintenance gap - growth investment; terminal value
NOPAT(11) x (1 - g / RONIC_long) / (WACC - g). Bad / base / good cases
as defined in step 8.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .metrics import col, safe_div

W3, W5, W10 = "1100D", "1830D", "3660D"
BRIDGE_ITEMS = ["preferred_stock", "equity_method_investments", "long_term_investments",
                "pension_funded_status", "pension_net_liability", "options_outstanding",
                "options_strike", "rsu_unvested", "debt_due_year2", "pension_liability_bs",
                "opeb_liability_bs", "policy_liabilities", "convertible_debt",
                "convertible_conversion_price"]
# method v3.2 (approved 2026-12-02): the minority's share of the value =
# its share of net profit ("earnings"); "pb" = book x the company's P/B,
# used only when the profit split is unknown
MINORITY_RULE = "earnings"
# method v3.3 (approved 2026-12-02): tax contingencies at the company's
# historical paid share, the full amount only in the bad case
TAX_PAID_SHARE_RULE = True
OPERATING_CASH = 0.02        # of sales, kept in the business (step 5)
COMMODITY = {"oil_gas_exploration_production", "oil_integrated_or_refining", "oil_gas_services",
             "coal", "metals_mining"}
INFLATION = 0.025          # long-run inflation for replacing old plants (step 3)
ASSET_HEAVY = 0.15         # net PP&E / total assets above this = asset heavy
RONIC_SHARES = (0.5, 0.25, 0.0)  # step 6: share of the ROIC - WACC gap kept long run, moat 4-5 / 2-3 / 0-1
RECESSION_DROP = (0.30, 0.20)    # step 8: year-1 sales drop, commodity / other cyclicals
RONIC_CAP = 0.50           # step 6: historical RONIC used between WACC and 50%
INTEREST_COVER_MIN = 1.5    # v3.4 step 5: stress test fails below this interest cover after refinancing
LEASE_SPREAD = 0.02         # v3.4 step 4: interest on capitalized operating leases = 10-y Treasury + 2%
RPO_MIN = 1.0               # moat condition 4: backlog (RPO) > 1 year of revenue
PRICING_POWER_DROP = 0.02   # v4.0 moat condition 2: max gross-margin fall in a high-inflation year
HIGH_INFLATION = 0.04       # v4.0: CPI annual average above this = high-inflation year
TAX_MIN, TAX_MAX, TAX_DEFAULT = 0.15, 0.30, 0.21
# method v3.1 (approved by the user 2026-12-02), steps 3 and 6
BUILD_AHEAD_RULE = True
STRUCTURAL_MARGIN_RULE = True
G_TERM_CAP = 0.04           # v5.0: long-run growth cap (min with the risk-free rate)
LISTED_GAIN_TAX = 0.21      # v5.0: tax on the gain of listed investees over book
MARGIN_MIDPOINT = True      # v5.0: non-cyclical margin above normal -> halfway
BUILD_AHEAD_CAPEX = 1.5      # capex / depreciation above this ...
BUILD_AHEAD_PPE_RISE = 1.10  # ... and PP&E / sales up > 10% over 3 years
STRUCTURAL_MIN_YEARS = 5     # history needed before a 10-year median means anything


def _roll(a: pd.DataFrame, column: str, window: str, how: str = "median", min_periods: int = 2,
          q: float | None = None) -> pd.Series:
    r = a.set_index("period_end").groupby("cik", sort=False)[column].rolling(window, min_periods=min_periods)
    x = r.quantile(q) if how == "quantile" else getattr(r, how)()
    return pd.Series(x.values, index=a.index)


def _back(a: pd.DataFrame, cols: list[str], years: int, tol_days: int = 200) -> pd.DataFrame:
    """Values of the same company's period nearest `years` back (+- tol)."""
    left = a[["cik", "period_end"]].assign(target=a["period_end"] - pd.DateOffset(years=years),
                                           _i=a.index).sort_values("target")
    right = a[["cik", "period_end"] + cols].rename(columns={"period_end": "_pe"}).sort_values("_pe")
    m = pd.merge_asof(left, right, left_on="target", right_on="_pe", by="cik",
                      direction="nearest", tolerance=pd.Timedelta(days=tol_days)).set_index("_i")
    return m[cols + ["_pe"]].reindex(a.index)


def history(full: pd.DataFrame) -> pd.DataFrame:
    a = full.sort_values(["cik", "period_end"]).reset_index(drop=True)
    rev = col(a, "ttm_revenue")
    pos_rev = rev.where(rev > 0)
    # step 2: normal tax rate
    eff = safe_div(col(a, "ttm_income_tax"), col(a, "ttm_pretax_income").where(col(a, "ttm_pretax_income") > 0))
    a["_eff_tax"] = eff.where((eff > -0.5) & (eff < 1))
    a["tax_norm"] = _roll(a, "_eff_tax", W3).clip(TAX_MIN, TAX_MAX).fillna(TAX_DEFAULT)
    # operating profit before amortization of acquired intangibles (US GAAP tag)
    amort = col(a, "ttm_amortization_intangibles").abs()
    da = col(a, "ttm_depreciation_amortization").abs()
    a["ebit_adj"] = col(a, "ebit") + amort.fillna(0)
    # Some filers' D&A tag holds depreciation only (AMD, Amgen, Abbott:
    # amortization of intangibles is reported apart and is larger). Then
    # subtracting amortization would leave ~0. Treat D&A as depreciation
    # only when amortization is >= D&A, or when D&A less amortization
    # would be implausibly low (< 3% of gross PP&E, a > 33-year life)
    # while D&A itself is not.
    ex = da - amort.fillna(0)
    # gross PP&E, else net PP&E (about half of gross) at 5%
    floor = (0.03 * col(a, "ppe_gross")).fillna(0.05 * col(a, "ppe_net"))
    dep_only = (amort >= da) | ((ex < floor) & (da >= floor))
    a["da_is_depreciation_only"] = dep_only.fillna(False)
    a["dep_ex_acq"] = ex.where(~a["da_is_depreciation_only"], da).clip(lower=0).where(da.notna())
    a["nopat"] = a["ebit_adj"] * (1 - a["tax_norm"])
    a["op_margin_adj"] = safe_div(a["ebit_adj"], pos_rev)
    # step 4: invested capital (tangible) and with goodwill
    cash = col(a, "cash").fillna(0) + col(a, "short_term_investments").fillna(0)
    op_ca = col(a, "current_assets") - cash
    op_cl = col(a, "current_liabilities") - col(a, "debt_current").fillna(0) \
        - col(a, "short_term_borrowings").fillna(0)
    a["op_working_capital"] = op_ca - op_cl
    a["invested_capital"] = a["op_working_capital"] + col(a, "ppe_net") + col(a, "intangibles").fillna(0) \
        + col(a, "ipr_capital").fillna(0)   # v3.4: acquired R&D added back is capital
    a["invested_capital_gw"] = a["invested_capital"] + col(a, "goodwill").fillna(0)
    prev = _back(a, ["invested_capital", "invested_capital_gw", "ttm_revenue"], 1, tol_days=25)
    for name in ("invested_capital", "invested_capital_gw"):
        avg = (a[name] + prev[name].fillna(a[name])) / 2
        r = safe_div(a["nopat"], avg.where(avg > 0))
        # no capital tied up at all (negative working capital) but profits:
        # the return is above any cap
        r = r.where(~((avg <= 0) & (a["nopat"] > 0)), RONIC_CAP)
        a["roic" if name == "invested_capital" else "roic_gw"] = r
    # method v3.4 step 4 (quality only): US GAAP operating leases are
    # capital too (an airline's leased fleet). Lease liability added to
    # invested capital and its interest (10-y Treasury + 2%) to NOPAT.
    # Before ASC 842 (2019) no liability is reported: the company's first
    # known lease / sales ratio x that year's sales (estimate).
    ol = col(a, "operating_lease_liability").where(lambda x: x > 0)
    ratio = safe_div(ol, pos_rev)
    first_ratio = ratio.groupby(a["cik"]).transform(lambda x: x.bfill())
    ol = ol.fillna(first_ratio * pos_rev).fillna(0)
    lease_int = ol * (_rf_at(a["period_end"]) + LEASE_SPREAD) * (1 - a["tax_norm"])
    ic_l = a["invested_capital"] + ol
    prev_l = _back(a.assign(_icl=ic_l), ["_icl"], 1, tol_days=25)["_icl"]
    avg_l = (ic_l + prev_l.fillna(ic_l)) / 2
    r = safe_div(a["nopat"] + lease_int, avg_l.where(avg_l > 0))
    a["roic_lease"] = r.where(~((avg_l <= 0) & (a["nopat"] > 0)), RONIC_CAP).where(a["roic"].notna())
    a["operating_lease_capital"] = ol
    a["roic_3y"] = _roll(a, "roic", W3)
    a["roic_10y"] = _roll(a, "roic", W10, min_periods=3)
    # RONIC over 5 years
    b5 = _back(a, ["nopat", "invested_capital"], 5)
    d_n = a["nopat"] - b5["nopat"]
    d_ic = a["invested_capital"] - b5["invested_capital"]
    ronic = safe_div(d_n, d_ic.where(d_ic > 0.01 * rev))
    ronic = ronic.where(~((d_ic <= 0.01 * rev) & (d_n > 0)), RONIC_CAP)   # grew without capital
    a["ronic_5y"] = ronic
    # step 3: maintenance capex
    # v5.3: concession networks under a company's own tag (Cemig); a company
    # with only intangible / concession spending (Mexican airports) has a total too
    parts = pd.concat([col(a, c).abs() for c in ("ttm_capex", "ttm_capex_intangibles", "ttm_capex_concession")], axis=1)
    known = parts.iloc[:, 0].notna() | (parts.iloc[:, 1:].sum(axis=1) > 0)
    capex_total = parts.sum(axis=1).where(known)
    a["capex_total"] = capex_total
    a["_ppe_sales"] = safe_div(col(a, "ppe_net"), pos_rev)
    ppe_sales_5y = _roll(a, "_ppe_sales", W5, how="mean")
    growth_capex = ppe_sales_5y * (rev - prev["ttm_revenue"])
    maint1 = (capex_total - growth_capex.clip(lower=0)).clip(lower=0)
    heavy = safe_div(col(a, "ppe_net"), col(a, "total_assets")) > ASSET_HEAVY
    age = safe_div(col(a, "ppe_gross") - col(a, "ppe_net"), a["dep_ex_acq"]).clip(0, 30)
    factor = (1 + INFLATION * age / 2).where(heavy & age.notna(), 1.0)
    maint2 = a["dep_ex_acq"] * factor
    a["maint_capex_greenwald"] = maint1
    a["maint_capex_dep"] = maint2
    a["maint_capex"] = pd.concat([maint1, maint2], axis=1).max(axis=1, skipna=True)
    # method v3.1 step 3: building ahead of revenue (capex > 1.5x depreciation and PP&E / sales
    # up over 3 years: data centres, new plants) breaks Greenwald's split;
    # there the extra capex is growth, charged through RONIC in the DCF
    if BUILD_AHEAD_RULE:
        b3 = _back(a.assign(_ps=a["_ppe_sales"]), ["_ps"], 3)
        ahead = (capex_total > BUILD_AHEAD_CAPEX * a["dep_ex_acq"]) \
            & (a["_ppe_sales"] > b3["_ps"] * BUILD_AHEAD_PPE_RISE)
        a["building_ahead"] = ahead.fillna(False)
        a["maint_capex"] = a["maint_capex"].where(~a["building_ahead"], maint2)
    else:
        a["building_ahead"] = False
    a["_gap"] = safe_div(a["maint_capex"] - a["dep_ex_acq"], pos_rev)
    a["_gap_total"] = safe_div(capex_total - a["dep_ex_acq"], pos_rev)
    a["maint_gap_ratio"] = _roll(a, "_gap", W3).clip(lower=0)
    a["capex_gap_ratio"] = _roll(a, "_gap_total", W3)
    a["_maint_sales"] = safe_div(a["maint_capex"], pos_rev)
    a["maint_to_sales_3y"] = _roll(a, "_maint_sales", W3)
    a["_capex_dep"] = safe_div(capex_total, a["dep_ex_acq"].where(a["dep_ex_acq"] > 0))
    a["capex_to_dep_10y"] = _roll(a, "_capex_dep", W10, min_periods=3)
    a["owner_earnings"] = a["nopat"] - a["maint_gap_ratio"].fillna(0) * rev
    # normalized operating margin and its spread (step 6 / 8)
    a["op_margin_3y"] = _roll(a, "op_margin_adj", W3)
    a["op_margin_10y"] = _roll(a, "op_margin_adj", W10, min_periods=3)
    a["op_margin_q25_10y"] = _roll(a, "op_margin_adj", W10, how="quantile", min_periods=3, q=0.25)
    a["op_margin_min_10y"] = _roll(a, "op_margin_adj", W10, how="min", min_periods=3)
    a["op_margin_q75_10y"] = _roll(a, "op_margin_adj", W10, how="quantile", min_periods=3, q=0.75)
    # margin above its 10-year median in each of the last 3 years (yearly
    # points 0, 1, 2 years back): a structural, not a passing, improvement
    b1 = _back(a, ["op_margin_adj", "op_margin_10y"], 1)
    b2 = _back(a, ["op_margin_adj", "op_margin_10y"], 2)
    a["margin_up_3y"] = ((a["op_margin_adj"] > a["op_margin_10y"]) & (b1["op_margin_adj"] > b1["op_margin_10y"])
                         & (b2["op_margin_adj"] > b2["op_margin_10y"])).fillna(False)
    # step 5 items reported only in annual reports (options, maturities,
    # pensions...): the last known figure, up to 4 periods back
    from .metrics import _carry
    for item in BRIDGE_ITEMS:
        a[item + "_c"] = _carry(a, item) if item in a else np.nan
    first = a.groupby("cik")["period_end"].transform("min")
    a["history_years"] = (a["period_end"] - first).dt.days / 365.25
    keep = ["cik", "period_end", "tax_norm", "ebit_adj", "dep_ex_acq", "da_is_depreciation_only", "nopat", "op_margin_adj",
            "op_working_capital", "invested_capital", "invested_capital_gw", "roic", "roic_gw",
            "roic_lease", "operating_lease_capital", "roic_3y", "roic_10y", "ronic_5y", "capex_total", "maint_capex_greenwald",
            "maint_capex_dep", "maint_capex", "maint_gap_ratio", "capex_gap_ratio",
            "maint_to_sales_3y", "capex_to_dep_10y", "owner_earnings", "op_margin_3y",
            "op_margin_10y", "op_margin_q25_10y", "op_margin_q75_10y", "op_margin_min_10y", "history_years",
            "building_ahead", "margin_up_3y"] + [i + "_c" for i in BRIDGE_ITEMS]
    return a[keep]


# ---------------------------------------------------------------- moat at a snapshot

def yearly(full: pd.DataFrame, as_of: pd.Timestamp, years: int = 10) -> pd.DataFrame:
    """One row per company and fiscal year end (the last period of each
    calendar year) known at as_of, within `years` years."""
    f = full[(full["available_date"] <= as_of) & (full["period_end"] > as_of - pd.DateOffset(years=years))]
    f = f.assign(year=f["period_end"].dt.year).sort_values(["cik", "period_end"])
    return f.groupby(["cik", "year"]).tail(1)


_RF: list = []
_INFL: list = []


def _inflation_years() -> set:
    """Calendar years whose average CPI rose more than HIGH_INFLATION."""
    from . import store
    if not _INFL:
        f = store.load_table("fred") if store.has_table("fred") else pd.DataFrame(columns=["series", "date", "value"])
        c = f[f["series"] == "CPIAUCSL"].dropna(subset=["value"])
        yr = c.groupby(pd.to_datetime(c["date"]).dt.year)["value"].mean()
        yoy = yr.pct_change()
        _INFL.append(set(yoy[yoy > HIGH_INFLATION].index.astype(int)))
    return _INFL[0]


def _rf_at(dates: pd.Series) -> pd.Series:
    """10-year Treasury yield (FRED DGS10) on or before each date."""
    from . import store
    if not _RF:
        f = store.load_table("fred") if store.has_table("fred") else pd.DataFrame(columns=["series", "date", "value"])
        r = f[f["series"] == "DGS10"].dropna(subset=["value"]).sort_values("date")
        _RF.append(r.set_index("date")["value"] / 100)
    r = _RF[0]
    if r.empty:
        return pd.Series(0.0, index=dates.index)
    pos = r.index.searchsorted(pd.to_datetime(dates.values), side="right") - 1
    return pd.Series(np.where(pos >= 0, r.values[np.clip(pos, 0, None)], r.iloc[0]), index=dates.index)


def moat(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Provisional moat score 0-5 (step 4), one point each:
    1 ROIC above WACC in >= 80% of the last 10 years
    2 pricing power: gross margin's standard deviation over 10 years < 3
      points AND no fall > 2 points in a high-inflation year (v4.0)
    3 operating margin above the sub-industry median in >= 80% of years
    4 recurring revenue / loyalty: NRR > 100%, backlog > 1 year of revenue,
      or positive same-store sales (latest KPI only for now), or
      remaining performance obligations > 1 year of revenue (SEC tag, free
      history: latest year and each of the last 3 when tagged)
    5 low capital need: maintenance capex < 3% of sales
    Each needs >= 5 yearly observations (1-3)."""
    y = yearly(full, as_of)
    y = y.merge(snap[["cik", "wacc", "sub_industry"]], on="cik", how="inner").copy()
    # condition 1 compares each year's ROIC with THAT year's cost of
    # capital: today's WACC moved by the change in the 10-year Treasury
    # yield since then (ERP and beta held at today's level)
    y["wacc"] = y["wacc"] + _rf_at(y["period_end"]) - _rf_at(pd.Series([as_of])).iloc[0]
    gm = safe_div(col(y, "gross_profit"), col(y, "ttm_revenue").where(col(y, "ttm_revenue") > 0))
    y["_gm"] = gm.where(gm.abs() < 2)
    # quality uses ROIC with operating leases as capital (v3.4)
    y["_roic_q"] = col(y, "roic_lease").fillna(y["roic"])
    y["_roic_above"] = (y["_roic_q"] > y["wacc"]).where(y["_roic_q"].notna())
    med = y.groupby(["sub_industry", "year"])["op_margin_adj"].transform("median")
    n_peers = y.groupby(["sub_industry", "year"])["op_margin_adj"].transform("count")
    y["_above_peers"] = (y["op_margin_adj"] > med).where(y["op_margin_adj"].notna() & (n_peers >= 5))
    # condition 2, pricing power (method v4.0, Buffett FCIC 2010): the
    # gross margin may not fall more than 2 points in a high-inflation year
    # (CPI annual average > 4%) against the median of the 3 years before
    infl = _inflation_years()
    y = y.sort_values(["cik", "period_end"])
    prior = y.groupby("cik")["_gm"].transform(lambda x: x.shift(1).rolling(3, min_periods=2).median())
    y["_gm_fell_in_inflation"] = (y["year"].isin(infl) & ((y["_gm"] - prior) < -PRICING_POWER_DROP)
                                  & y["_gm"].notna() & prior.notna())
    # condition 4, free history: remaining performance obligations (tagged
    # since 2018) / revenue of the same year
    y["_rpo_ratio"] = safe_div(col(y, "remaining_performance_obligation"),
                               col(y, "ttm_revenue").where(col(y, "ttm_revenue") > 0))
    g = y.groupby("cik")
    out = pd.DataFrame({
        "years_roic": g["_roic_above"].count(),
        "share_roic_above_wacc": g["_roic_above"].mean(),
        "gross_margin_std_10y": g["_gm"].std(),
        "years_gm": g["_gm"].count(),
        "share_margin_above_peers": g["_above_peers"].mean(),
        "years_peers": g["_above_peers"].count(),
        "gm_fell_in_inflation": g["_gm_fell_in_inflation"].any(),
    })
    # backlog > 1 year of revenue in the latest year AND (when >= 3 years are
    # tagged) in each of the last 3 years - lasting, like same-store sales
    r = y.dropna(subset=["_rpo_ratio"]).groupby("cik")["_rpo_ratio"]
    last3 = r.apply(lambda x: x.tail(3).min() if len(x) >= 3 else x.iloc[-1])
    out["rpo_to_revenue"] = r.last()
    out["backlog_lasting"] = last3 > RPO_MIN
    out = snap[["cik"]].join(out, on="cik").set_index(snap.index)
    kpi = col(snap, "kpi_name")
    kv = col(snap, "kpi_value")
    c4 = (kpi.eq("net_revenue_retention") & (kv > 100)) | (col(snap, "backlog_to_revenue") > 1) \
        | (kpi.eq("same_store_sales") & (kv > 0)) | out["backlog_lasting"].fillna(False).astype(bool)
    pts = pd.DataFrame({
        "moat_roic": (out["share_roic_above_wacc"] >= 0.8) & (out["years_roic"] >= 5),
        "moat_stable_gross_margin": (out["gross_margin_std_10y"] < 0.03) & (out["years_gm"] >= 5)
        & ~out["gm_fell_in_inflation"].fillna(False).astype(bool),
        "moat_margin_above_peers": (out["share_margin_above_peers"] >= 0.8) & (out["years_peers"] >= 5),
        "moat_recurring": c4.fillna(False),
        "moat_low_capital": col(snap, "maint_to_sales_3y") < 0.03,
    }).fillna(False)
    out["moat_score"] = pts.sum(axis=1).astype(int)
    out["moat_points"] = pts.apply(lambda r: ",".join(k[5:] for k, v in r.items() if v), axis=1)
    return out.drop(columns=["cik"])


def ronic_long(s: pd.DataFrame) -> pd.Series:
    """Long-run return on new capital by moat (step 6): WACC + 50% / 25% / 0%
    of the historical gap (10-year median ROIC - WACC)."""
    gap = (col(s, "roic_10y").fillna(col(s, "roic_3y")).clip(upper=RONIC_CAP) - s["wacc"]).clip(lower=0).fillna(0)
    share = np.select([s["moat_score"] >= 4, s["moat_score"] >= 2], list(RONIC_SHARES[:2]), RONIC_SHARES[2])
    return s["wacc"] + share * gap


# ---------------------------------------------------------------- DCF

def _growth_path(g0: pd.Series, g_term: pd.Series, years: int) -> list[pd.Series]:
    """Years 1-2 at the starting rate, years 3-10 fade linearly to g."""
    path = []
    for t in range(1, years + 1):
        if t <= 2:
            path.append(g0)
        else:
            path.append(g0 + (g_term - g0) * (t - 2) / (years - 2))
    return path


def bridge_debt(s: pd.DataFrame) -> pd.Series:
    """Debt for the owner-earnings DCF: IFRS lease liabilities stay in debt
    (EBIT is before lease interest), both when the old FCF code took them
    out and when they are shown apart from debt. US GAAP finance leases
    are added unless the debt tag used already includes them
    (`debt_includes_finance_leases`, analysis)."""
    debt = s["total_debt"].fillna(0) + col(s, "lease_removed_amount").fillna(0)
    sep = col(s, "lease_liabilities").where(~col(s, "leases_in_debt").fillna(False).astype(bool)
                                            & ~col(s, "lease_removed_from_debt").fillna(False).astype(bool))
    fin = col(s, "finance_lease_liability").fillna(col(s, "finance_lease_liability_noncurrent"))
    fin = fin.clip(lower=0).where(~col(s, "debt_includes_finance_leases").fillna(False).astype(bool))
    return debt + sep.fillna(0) + fin.fillna(0)


def bridge(s: pd.DataFrame) -> pd.DataFrame:
    """Step 5: from the value of the operations to the value per existing
    share. Claims (minus) and extra assets (plus), each its own column so
    the output can show every line; dilution from options (treasury
    method) and RSUs as a ratio of new to existing shares."""
    tax = col(s, "tax_norm").fillna(TAX_DEFAULT)
    rev = col(s, "ttm_revenue").clip(lower=0).fillna(0)
    b = pd.DataFrame(index=s.index)
    b["bridge_debt"] = bridge_debt(s)
    # pension / OPEB deficit after tax: US GAAP funded status (assets -
    # obligation, negative = deficit); IFRS net defined-benefit liability
    # (the funded-status tag is often reported only per plan, so the
    # balance-sheet pension + retiree-health liabilities are the fallback;
    # the larger of the two when both exist)
    funded = (-col(s, "pension_funded_status_c")).clip(lower=0)
    opeb = col(s, "opeb_liability_bs_c").clip(lower=0)
    # a combined pension + retiree-health tag already holds the OPEB part
    opeb = opeb.where(~col(s, "pension_tag_combined").fillna(False).astype(bool), 0)
    bs = col(s, "pension_liability_bs_c").clip(lower=0) + opeb.fillna(0)
    bs = bs.fillna(col(s, "opeb_liability_bs_c").clip(lower=0))
    us = pd.concat([funded, bs], axis=1).max(axis=1)
    ifrs = col(s, "pension_net_liability_c").clip(lower=0)
    b["bridge_pension"] = us.fillna(ifrs).fillna(0) * (1 - tax)
    b["bridge_preferred"] = col(s, "preferred_stock_c").clip(lower=0).fillna(0)
    # minority interest at the company's own price-to-book
    eqv = col(s, "equity")
    pb = safe_div(col(s, "market_cap"), eqv.where(eqv > 0)).clip(0.5, 10).fillna(1.0)
    mino = col(s, "minority").fillna(0).clip(lower=0)
    # Up-C / several classes: the market cap already covers all holders
    # (analysis.fix_market_cap), so the "minority" units are in it
    mino = mino.where(~col(s, "market_cap_replaced").fillna(False).astype(bool), 0)
    b["bridge_minority"] = mino * pb
    nci = col(s, "ttm_nci_income")
    ni = col(s, "ttm_net_income")
    share = safe_div(nci, ni + nci).where((nci >= 0) & (ni + nci > 0))
    b["minority_profit_share"] = share.clip(0, 0.9).where(mino > 0, 0)
    # cash beyond what the business needs to run (2% of sales)
    cash = col(s, "cash_and_investments").fillna(0)
    b["bridge_cash"] = (cash - OPERATING_CASH * rev).clip(lower=0)
    # investees and long-term investments at book (the larger of the two
    # tags: LongTermInvestments often already includes the investees)
    emi = col(s, "equity_method_investments_c").clip(lower=0)
    lti = col(s, "long_term_investments_c").clip(lower=0)
    # securities held against insurance / deposit obligations are not free
    backed = (col(s, "policy_liabilities_c").fillna(0) > 0) | (col(s, "claims_reserve").fillna(0) > 0) \
        | (col(s, "deposits").fillna(0) > 0)
    lti = lti.where(~backed)
    # investee income inside operating income (XBRL calculation tree,
    # equity_income.py): the DCF already values the investees; only
    # long-term securities beyond them are added
    inside = col(s, "equity_income_in_ebit").fillna(False).astype(bool)
    emi = emi.where(~inside, 0)
    lti = lti.where(~inside, (lti - col(s, "equity_method_investments_c").clip(lower=0).fillna(0)).clip(lower=0))
    inv = pd.concat([emi, lti], axis=1).max(axis=1).fillna(0)
    # v5.0: listed investees at market value: the gain over book (all
    # investees' book, conservative), after tax (listed_investments.py)
    quoted = col(s, "listed_investments_quoted")
    gain = (quoted - emi.fillna(0)).clip(lower=0).where(emi.fillna(0) > 0).fillna(0)
    b["bridge_listed_gain"] = gain * (1 - LISTED_GAIN_TAX)
    inv = inv + b["bridge_listed_gain"]
    # no operating-income line: EBIT = pre-tax income + interest, which
    # already holds the investees' and the securities' income
    b["bridge_investments"] = inv.where(col(s, "ttm_operating_income").notna(), 0)
    # contingent liabilities from the notes (contingent.py): accrued in all
    # cases; the bad case also takes the high end of the possible losses
    # and third-party guarantees (dcf)
    acc = col(s, "contingent_accrued").clip(lower=0).fillna(0)
    extra = col(s, "contingent_bad_extra").clip(lower=0).fillna(0)
    if TAX_PAID_SHARE_RULE:
        # uncertain tax positions at the share the company really paid in
        # the past (analysis.tax_paid_share); the full amount stays in the
        # bad case
        tax = col(s, "contingent_tax_accrued").clip(lower=0).fillna(0).clip(upper=acc)
        unpaid = tax * (1 - col(s, "tax_paid_share").fillna(1.0).clip(0, 1))
        acc, extra = acc - unpaid, extra + unpaid
    b["bridge_contingent"] = acc
    b["bridge_contingent_bad_extra"] = extra
    b["bridge_net_claims"] = (b["bridge_debt"] + b["bridge_pension"] + b["bridge_preferred"]
                              + b["bridge_minority"] + b["bridge_contingent"]
                              - b["bridge_cash"] - b["bridge_investments"])
    # dilution (USD statements only: strike prices are per statement share,
    # the price per ADR may cover several shares)
    shares = col(s, "shares_outstanding_bs").fillna(col(s, "ttm_shares_diluted_avg"))
    price = col(s, "price")
    usd = col(s, "statement_currency").fillna("USD").eq("USD")
    opts = col(s, "options_outstanding_c").clip(lower=0).fillna(0)
    strike = col(s, "options_strike_c")
    itm = (price > strike) & strike.notna()
    new_opt = (opts * (1 - safe_div(strike, price))).where(itm, 0).fillna(0)
    new_rsu = col(s, "rsu_unvested_c").clip(lower=0).fillna(0)
    # convertible debt in the money (price above the conversion price):
    # it becomes shares, so it leaves the debt and dilutes instead
    conv = col(s, "convertible_debt_c").clip(lower=0)
    cprice = col(s, "convertible_conversion_price_c")
    conv_itm = (price > cprice) & (cprice > 0) & conv.notna() & usd
    new_conv = safe_div(conv, cprice).where(conv_itm, 0).fillna(0)
    b["convertible_converted"] = conv.where(conv_itm, 0).fillna(0)
    ratio = safe_div(new_opt + new_rsu + new_conv, shares).where(usd & (shares > 0), 0).fillna(0)
    # a count > 25% of the shares is more likely a unit error than real
    # the reported diluted share count already holds options, RSUs and
    # in-the-money convertibles (treasury / if-converted method); the
    # conversion price is tagged by few companies, so the larger is used
    gaap = safe_div(col(s, "ttm_shares_diluted_avg") - col(s, "ttm_shares_basic_avg"),
                    col(s, "ttm_shares_basic_avg")).clip(lower=0)
    gaap = gaap.where(gaap <= 0.25).fillna(0)
    ratio = ratio.where(ratio <= 0.25, 0)
    b["dilution_from_reported_shares"] = gaap > ratio
    ratio = pd.concat([ratio, gaap], axis=1).max(axis=1)
    b["dilution_ratio"] = ratio.where(ratio <= 0.25, 0)
    b["convertible_converted"] = b["convertible_converted"].where(ratio <= 0.25, 0)
    b["bridge_net_claims"] = b["bridge_net_claims"] - b["convertible_converted"]
    b["dilution_suspect"] = ratio > 0.25
    # stress test ("who is swimming naked"): debt due within 2 years vs
    # cash + 2 years of owner earnings; interest cover at today's rates
    due2 = col(s, "debt_current").fillna(0) + col(s, "short_term_borrowings").fillna(0) \
        + col(s, "debt_due_year2_c").fillna(0)
    oe = col(s, "owner_earnings")
    kind = col(s, "sector_kind").fillna("").astype(str)
    # v4.1: a REIT's owner earnings = AFFO (sector_models: FFO - 1/3 of D&A)
    affo = col(s, "ttm_net_income") + (2 / 3) * col(s, "ttm_depreciation_amortization").fillna(0) \
        - col(s, "ttm_gain_on_sale_real_estate").fillna(0)
    oe = oe.where(~kind.eq("reit_equity"), affo).clip(lower=0).fillna(0)
    b["stress_due_2y"] = due2
    b["stress_cover_2y"] = safe_div(due2, cash + 2 * oe)
    refi = b["bridge_debt"] * col(s, "cost_of_debt_pretax").fillna(0.08)
    b["stress_interest_cover_refi"] = safe_div(col(s, "ebit_adj"), refi.where(refi > 0))
    b["stress_fail"] = (b["stress_cover_2y"] > 1) & (due2 > 0)
    # v3.4: operating profit below 1.5x the interest on all debt at
    # today's rate also fails (not for financials: debt is their raw
    # material, and they have no operating-profit line)
    from .quality import _financial
    fin = s["sub_industry"].map(_financial).fillna(False).astype(bool) if "sub_industry" in s \
        else pd.Series(False, index=s.index)
    # operating profit: the larger of today's and the 3-year median margin
    # x sales (a one-off write-off is not a refinancing problem); no test
    # when cash covers the debt. Utilities / REITs are tested since their
    # own sector models exist (method v4.1, part D)
    rev = col(s, "ttm_revenue")
    ebit_n = pd.concat([col(s, "ebit_adj"), col(s, "op_margin_3y") * rev.where(rev > 0)], axis=1).max(axis=1)
    # v4.1: REITs' coverage on EBITDA (depreciation of buildings is not a
    # cash cost; industry practice), regulated utilities not tested
    # (interest is a cost recovered in the rates; they refinance by design)
    ebit_n = ebit_n.where(~kind.eq("reit_equity"), col(s, "ebitda"))
    # refinancing rate: today's 10-y yield + the spread of the synthetic
    # rating from the NORMAL operating profit / interest actually paid
    # (the WACC's rating uses today's profit; a one-off write-off would
    # otherwise give an A-rated company a junk rate and fail it twice)
    from .valuation import RATING_SPREADS
    cov_n = safe_div(ebit_n, col(s, "ttm_interest_expense").abs()).fillna(100)
    spread = pd.Series(RATING_SPREADS[-1][1], index=s.index)
    for bound, sp in reversed(RATING_SPREADS):
        spread = spread.where(cov_n < bound, sp)
    rf = col(s, "risk_free").fillna(col(s, "cost_of_debt_pretax") - 0.02)
    refi = b["bridge_debt"] * (rf + spread)
    b["stress_refi_rate"] = rf + spread
    b["stress_interest_cover_refi"] = safe_div(ebit_n, refi.where(refi > 0))
    excluded = kind.eq("utility_regulated")
    weak = (b["stress_interest_cover_refi"] < INTEREST_COVER_MIN) & refi.gt(0) & ebit_n.notna() \
        & ~fin & ~excluded & (cash < b["bridge_debt"])
    b["stress_interest_fail"] = weak
    # lenders / insurers / BDCs: funding is their business (regulators
    # test their liquidity); regulated utilities: see above
    from .sector_models import is_financial_kind
    excluded = excluded | is_financial_kind(kind)
    b["stress_fail"] = (b["stress_fail"] & ~excluded) | weak
    # captive finance arms: the consolidated current debt is mostly the
    # arm's (funded by its receivables): no industrial stress test here
    capt = col(s, "captive_adjusted").fillna(False).astype(bool)
    for c in ("stress_due_2y", "stress_cover_2y"):
        b[c] = b[c].where(~capt)
    b["stress_fail"] = b["stress_fail"] & ~capt
    return b


def dcf(s: pd.DataFrame, rf: float, years: int = 10, cyclical: set | None = None,
        g0_override: pd.Series | None = None, m_override: pd.Series | None = None) -> pd.DataFrame:
    """... g0_override / m_override (reverse DCF, checks.py): starting
    growth / normalized margin used instead of the method's own."""
    cyclical = cyclical or set()
    cyc = s["sub_industry"].isin(cyclical)
    rev0 = s["ttm_revenue"]
    # growth (step 6)
    hist = col(s, "revenue_cagr_3y").fillna(col(s, "revenue_growth"))
    cons = col(s, "consensus_revenue_growth").where(col(s, "consensus_analysts") >= 3)
    g0 = cons.fillna(hist).clip(-0.05, 0.25).fillna(0.03)
    # v5.0: long-run growth up to the risk-free rate, at most 4% (was 3%):
    # Damodaran's implied ERP assumes earnings grow with the risk-free rate,
    # so a lower g with his ERP undervalued every company from the start
    g_term = (hist.fillna(G_TERM_CAP) + 0.02).clip(lower=0.0, upper=min(G_TERM_CAP, rf))
    # margins
    m_now = safe_div(col(s, "ebit") + col(s, "ttm_amortization_intangibles").abs().fillna(0),
                     rev0.where(rev0 > 0))
    m_norm = col(s, "op_margin_10y").fillna(col(s, "op_margin_3y"))
    m_norm = pd.concat([m_norm, col(s, "op_margin_3y")], axis=1).min(axis=1).where(cyc, m_norm)
    if STRUCTURAL_MARGIN_RULE:   # method v3.1 step 6: steady improvement, not cyclical -> 3-year level
        up = col(s, "margin_up_3y").fillna(False).astype(bool) & ~cyc \
            & (col(s, "history_years") >= STRUCTURAL_MIN_YEARS)
        m_norm = m_norm.where(~up, col(s, "op_margin_3y"))
    # method step 1: a company in life stage 3 (operating leverage: newly
    # profitable, margin rising) is valued on the margin it has reached,
    # not on a 10-year history that is mostly losses (no further rise
    # assumed)
    stage3 = col(s, "life_stage").eq(3) & (m_now > 0) & ~cyc
    m_norm = m_norm.where(~(stage3 & (m_norm < m_now)), m_now)
    # v5.0 (neutral value): a non-cyclical company whose margin today is
    # above its normalized level moves halfway back, not all the way (a
    # changed business, e.g. KO after refranchising, keeps part of the gain)
    if MARGIN_MIDPOINT:
        above = ~cyc & (m_now > m_norm) & m_norm.notna()
        m_norm = m_norm.where(~above, (m_norm + m_now) / 2)
    m_norm = m_norm.fillna(m_now)
    m_now = m_now.fillna(m_norm)
    if g0_override is not None:
        g0 = g0_override.reindex(s.index)
    if m_override is not None:
        m_norm = m_override.reindex(s.index)
    tax = col(s, "tax_norm").fillna(TAX_DEFAULT)
    wacc = s["wacc"]
    r_hist = col(s, "ronic_5y").fillna(col(s, "roic_3y"))
    r_long = col(s, "ronic_long")
    gap = col(s, "maint_gap_ratio").fillna(0).clip(lower=0)
    q25 = col(s, "op_margin_q25_10y").fillna(m_norm * 0.8)
    q75 = col(s, "op_margin_q75_10y").fillna(m_norm * 1.15)
    cases = {
        # step 8: bad = half the growth, bottom-quartile margins, WACC + 1%,
        # new capital earns only its cost. Maintenance as in the base (v4.5):
        # counting all capex as maintenance AND paying for growth again
        # (growth / RONIC) charged the same money twice (MSFT bad 93% below base)
        "low": dict(g0=g0.where(g0 <= 0, g0 / 2), m=pd.concat([q25, m_norm], axis=1).min(axis=1),
                    gap=gap, dw=0.01, ronic="wacc"),
        "base": dict(g0=g0, m=m_norm, gap=gap, dw=0.0, ronic="base"),
        # good = +2% growth, top-quartile margins, WACC - 0.5%
        "high": dict(g0=g0 + 0.02, m=pd.concat([q75, m_norm], axis=1).max(axis=1),
                     gap=gap, dw=-0.005, ronic="base"),
    }
    # step 8 recession (cyclicals only): sales down in year 1 (30% for
    # commodity producers, 20% for other cyclicals), then the base path;
    # margin starts at its 10-year low and recovers to normal in 5 years
    commodity = s["sub_industry"].isin(COMMODITY)
    drop = pd.Series(np.where(commodity, -RECESSION_DROP[0], -RECESSION_DROP[1]), index=s.index)
    base_path = _growth_path(g0, g_term, years)
    trough = pd.concat([col(s, "op_margin_min_10y"), m_now], axis=1).min(axis=1).fillna(m_now)
    cases["recession"] = dict(g0=g0, m=m_norm, gap=gap, dw=0.0, ronic="base",
                              path=[drop, drop * 0] + base_path[2:], m0=trough)
    br = bridge(s)
    out = {c: br[c] for c in br.columns}
    for case, p in cases.items():
        w = (wacc + p["dw"]).clip(lower=g_term + 0.02)
        if p["ronic"] == "wacc":
            r0 = r1 = w
        else:
            r1 = r_long.fillna(w).clip(lower=w)
            r0 = r_hist.clip(lower=w, upper=RONIC_CAP).fillna(r1)
        path = p.get("path") or _growth_path(p["g0"], g_term, years)
        m_start = p.get("m0", m_now)
        # NOPAT path for years 1..11 (11 = first year of the terminal value)
        revs, nopats = [], []
        rev = rev0.copy()
        for t in range(1, years + 2):
            rev = rev * (1 + (path[t - 1] if t <= years else g_term))
            m_t = m_start + (p["m"] - m_start) * min(t, 5) / 5
            revs.append(rev)
            nopats.append(rev * m_t * (1 - tax))
        pv = 0.0
        for t in range(1, years + 1):
            ronic_t = r0 + (r1 - r0) * (t - 1) / (years - 1)
            # capital invested this year funds next year's rise in NOPAT
            # (McKinsey value driver: FCF = NOPAT x (1 - g / RONIC))
            invest = (nopats[t] - nopats[t - 1]).clip(lower=0) / ronic_t
            oe = nopats[t - 1] - p["gap"] * revs[t - 1] - invest
            pv = pv + oe / (1 + w) ** t
        rev = revs[years - 1]
        rev11, nopat11 = revs[years], nopats[years]
        tv = (nopat11 * (1 - g_term / r1) - p["gap"] * rev11) / (w - g_term)
        ev = pv + tv / (1 + w) ** years
        # step 5: equity = operations - claims + extra assets, per existing
        # share after dilution (so it compares with today's market cap)
        if MINORITY_RULE == "earnings":
            # minority's stake = its share of the profit, of everything
            # left after the other claims (book x P/B when no profit split)
            total = ev - (br["bridge_net_claims"] - br["bridge_minority"])
            share = br["minority_profit_share"]
            mino = (total.clip(lower=0) * share).where(share.notna(), br["bridge_minority"])
            eq = (total - mino) / (1 + br["dilution_ratio"])
        else:
            eq = (ev - br["bridge_net_claims"]) / (1 + br["dilution_ratio"])
        ok = (m_norm > 0) & (rev0 > 0)
        if case == "low":
            eq = eq - br["bridge_contingent_bad_extra"] / (1 + br["dilution_ratio"])
        if case == "recession":
            ok = ok & cyc
        out[f"dcf_{case}"] = eq.where(ok)
        if case == "base":
            out["dcf_ev"] = ev.where(ok)
            out["dcf_pv_terminal_share"] = safe_div(tv / (1 + w) ** years, ev).where(ok)
    out["dcf_growth_start"] = g0
    out["dcf_growth_long"] = g_term
    out["dcf_margin_now"] = m_now
    out["dcf_margin_norm"] = m_norm
    out["dcf_ronic_start"] = r_hist.clip(lower=wacc, upper=RONIC_CAP)
    out["dcf_ronic_long"] = r_long
    out["dcf_no_value_reason"] = np.where(rev0.fillna(0) <= 0, "no_revenue",
                                          np.where(m_norm.fillna(-1) <= 0, "no_normalized_profit", ""))
    return pd.DataFrame(out, index=s.index)
