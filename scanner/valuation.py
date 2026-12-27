"""Fair value range per company, with a different model per sector.

  general companies   DCF on normalized free cash flow + peer multiples
  banks, insurers     excess-return model (book value and normalized ROE) + peer P/TBV, P/E
  REITs               peer P/FFO and P/B
  BDCs                peer price to book (NAV)
  oil & gas, mining   DCF on cycle-normalized cash flow (up to 10 years) + peer multiples
  pre-revenue biotech not valued on financials (needs pipeline model, later)

Each model gives low / base / high equity values. They are blended into one
range and compared with the market cap. The probability that a "cheap" or
"expensive" call is right comes from the backtest in stage 3, not from here.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .metrics import col, safe_div
from .owner import G_TERM_CAP

# ---------------------------------------------------------------- model choice

FINANCIAL_EXCESS_RETURN = {"bank", "insurance_life", "insurance_property_casualty"}
# Peer multiples per sector: a CHECK only (method v4.1, part D). Values
# come from the owner-earnings DCF or the sector model (sector_models.py).
RELATIVE_ONLY = {"reit": ["p_ffo", "pb"], "bdc": ["pb"], "real_estate_operator": ["pb", "ev_ebitda"],
                 "asset_manager_broker": ["pe", "pb"], "consumer_finance": ["pe", "pb"],
                 "financial_other": ["pe", "pb"], "insurance_broker": ["pe", "ev_ebitda"],
                 "mortgage_reit": ["pb"]}
CYCLICAL = {"utility_merchant", "oil_gas_exploration_production", "oil_integrated_or_refining", "oil_gas_services",
            "coal", "metals_mining", "chemicals", "semiconductors", "semiconductor_equipment",
            "automotive", "auto_manufacturers", "marine_transport", "homebuilder", "construction_materials",
            "paper_packaging", "forest_products"}
GROWTH_MULTIPLES = {"software", "internet", "it_services"}

MULTIPLES = {
    "default": ["ev_ebitda", "ev_ebit", "pe", "p_fcf"],
    "growth": ["ev_sales", "ev_gross_profit", "p_fcf", "ev_ebit"],
    "bank": ["ptbv", "pe"],
    "insurance": ["pb", "pe"],
    "oil": ["ev_ebitda", "p_fcf", "ev_to_oil_reserves_value"],
    "utility": ["pe", "ev_ebitda"],
    # vehicle makers: only P/B justified by their own ROE (see justified_pb)
    "auto_manufacturers": ["pb"],
}

# Approximate Damodaran synthetic rating table (large firms):
# interest coverage lower bound -> default spread over the risk-free rate
RATING_SPREADS = [(8.5, 0.0040), (6.5, 0.0055), (5.5, 0.0070), (4.25, 0.0078), (3.0, 0.0089),
                  (2.5, 0.0111), (2.25, 0.0138), (2.0, 0.0184), (1.75, 0.0275), (1.5, 0.0321),
                  (1.25, 0.0414), (0.8, 0.0600), (0.65, 0.0800), (0.2, 0.1000), (-1e9, 0.1200)]


def model_family(sub: str) -> str:
    """Legacy family by sub-industry (backtest features of old runs). The
    value itself: combine() uses the sector model where one ran."""
    if sub in FINANCIAL_EXCESS_RETURN:
        return "excess_return"
    if sub in RELATIVE_ONLY:
        return "relative_only"
    return "dcf"


def multiple_set(sub: str) -> list[str]:
    if sub == "bank":
        return MULTIPLES["bank"]
    if sub.startswith("insurance"):
        return MULTIPLES["insurance"]
    if sub in RELATIVE_ONLY:
        return RELATIVE_ONLY[sub]
    if sub.startswith("oil_gas") or sub.startswith("oil_"):
        return MULTIPLES["oil"]
    if sub == "utility":
        return MULTIPLES["utility"]
    if sub == "auto_manufacturers":
        return MULTIPLES["auto_manufacturers"]
    if sub in GROWTH_MULTIPLES:
        return MULTIPLES["growth"]
    return MULTIPLES["default"]


# ---------------------------------------------------------------- history features

WINDOW_3Y, WINDOW_10Y = "1100D", "3660D"   # by date, not by row count
GROWTH_CAPEX_RATIO = 1.5   # capex above 1.5x depreciation counts as growth


def _rolling_median(a: pd.DataFrame, column: str, window: str) -> pd.Series:
    """Median of a column over the company's periods within `window` days
    before each period (by date: foreign filers have one row a year, US
    filers four; a 12-row window was 12 YEARS for annual-only companies)."""
    x = a.set_index("period_end").groupby("cik", sort=False)[column] \
         .rolling(window, min_periods=4).median()
    return pd.Series(x.values, index=a.index)


def history_features(acc: pd.DataFrame) -> pd.DataFrame:
    """Normalized margins and returns from each company's own history."""
    a = acc.sort_values(["cik", "period_end"]).reset_index(drop=True)
    fcff = a["fcf_after_sbc"] + col(a, "ttm_interest_expense").abs().fillna(0) * 0.79
    a["fcff"] = fcff
    a["fcff_margin"] = safe_div(fcff, col(a, "ttm_revenue"))
    a["fcff_margin_3y"] = _rolling_median(a, "fcff_margin", WINDOW_3Y)
    # Maintenance-capex view: capex far above depreciation is mostly growth
    # (new plants: Air Products); replace it by depreciation
    capex_, da_ = col(a, "ttm_capex").abs(), col(a, "ttm_depreciation_amortization").abs()
    growth_heavy = capex_ > GROWTH_CAPEX_RATIO * da_
    a["fcff_maint_margin"] = safe_div(fcff + (capex_ - da_).where(growth_heavy, 0).fillna(0),
                                      col(a, "ttm_revenue"))
    a["fcff_maint_margin_3y"] = _rolling_median(a, "fcff_maint_margin", WINDOW_3Y)
    a["fcff_margin_10y"] = _rolling_median(a, "fcff_margin", WINDOW_10Y)
    rev_ = col(a, "ttm_revenue")
    for name, num in (("net_margin", col(a, "ttm_net_income")), ("ebitda_margin", col(a, "ebitda")),
                      ("ebit_margin", col(a, "ebit"))):
        a[name + "_h"] = safe_div(num, rev_)
        a[name + "_3y"] = _rolling_median(a, name + "_h", WINDOW_3Y)
        a[name + "_10y"] = _rolling_median(a, name + "_h", WINDOW_10Y)
    a["roe_3y"] = _rolling_median(a, "roe", WINDOW_3Y) if "roe" in a else np.nan
    # Usual level of impairments / restructuring for this company
    a["special_ratio_h"] = safe_div(col(a, "ttm_special_charges").abs().fillna(0), rev_)
    a["special_ratio_10y"] = _rolling_median(a, "special_ratio_h", WINDOW_10Y)
    # Revenue 3 years earlier (the period closest to 3 years back, within
    # ~6 months), growth per year over the actual time between them
    rev = col(a, "ttm_revenue")
    if "ttm_revenue" in a:
        left = a[["cik", "period_end"]].assign(target=a["period_end"] - pd.DateOffset(years=3),
                                               _i=a.index).sort_values("target")
        right = a.loc[a["ttm_revenue"] > 0, ["cik", "period_end", "ttm_revenue"]] \
                 .rename(columns={"period_end": "pe_3y", "ttm_revenue": "rev_3y"}).sort_values("pe_3y")
        m = pd.merge_asof(left, right, left_on="target", right_on="pe_3y", by="cik",
                          direction="nearest", tolerance=pd.Timedelta(days=200)).set_index("_i")
        rev_3y = m["rev_3y"].reindex(a.index)
        years = ((a["period_end"] - m["pe_3y"].reindex(a.index)).dt.days / 365.25)
        a["revenue_cagr_3y"] = (safe_div(rev, rev_3y) ** (1 / years) - 1).where((rev_3y > 0) & (years > 2))
    else:
        a["revenue_cagr_3y"] = np.nan
    # 2026-12-07 (over-priced study, approved as an information warning):
    # one-year change of total assets and of the diluted share count, from
    # the period nearest 365 days earlier (300-430 days)
    ta = col(a, "total_assets").where(col(a, "total_assets") > 0)
    sh = col(a, "ttm_shares_diluted_avg").where(col(a, "ttm_shares_diluted_avg") > 0)
    left = a[["cik", "period_end"]].assign(target=a["period_end"] - pd.Timedelta(days=365),
                                           _i=a.index).sort_values("target")
    right = a[["cik", "period_end"]].assign(ta_prev=ta, sh_prev=sh).rename(
        columns={"period_end": "pe_prev"}).sort_values("pe_prev")
    m = pd.merge_asof(left, right, left_on="target", right_on="pe_prev", by="cik",
                      direction="nearest", tolerance=pd.Timedelta(days=65)).set_index("_i").reindex(a.index)
    a["asset_growth_1y"] = (ta / m["ta_prev"] - 1).where(lambda x: x.abs() <= 5)
    a["net_issuance_1y"] = (sh / m["sh_prev"] - 1).where(lambda x: x.abs() <= 5)
    return a[["cik", "period_end", "fcff", "fcff_margin", "fcff_margin_3y", "fcff_margin_10y",
              "roe_3y", "revenue_cagr_3y", "net_margin_3y", "net_margin_10y",
              "ebitda_margin_3y", "ebitda_margin_10y", "ebit_margin_3y", "ebit_margin_10y",
              "special_ratio_10y", "fcff_maint_margin_3y", "asset_growth_1y", "net_issuance_1y"]]


# ---------------------------------------------------------------- cost of capital

def betas(prices: pd.DataFrame, bench: pd.DataFrame, as_of: pd.Timestamp,
          years: int = 5) -> pd.Series:
    start = as_of - pd.DateOffset(years=years)
    px = prices[(prices["date"] > start) & (prices["date"] <= as_of)]
    wk = px.pivot_table(index="date", columns="ticker", values="adj_close").resample("W-FRI").last()
    spy = bench[bench["ticker"] == "SPY"].set_index("date")["adj_close"]
    spy = spy[(spy.index > start) & (spy.index <= as_of)].resample("W-FRI").last()
    r = wk.pct_change(fill_method=None)
    m = spy.pct_change().reindex(r.index)
    valid = r.notna() & m.notna().values[:, None]
    n = valid.sum()
    rm = r.where(valid)
    mm = pd.DataFrame(np.repeat(m.values[:, None], r.shape[1], axis=1), index=r.index,
                      columns=r.columns).where(valid)
    cov = ((rm - rm.mean()) * (mm - mm.mean())).sum() / (n - 1)
    var = ((mm - mm.mean()) ** 2).sum() / (n - 1)
    beta = cov / var
    return beta.where(n >= 104)  # at least two years of weekly data


def size_premium(market_cap: pd.Series) -> pd.Series:
    """Extra return investors demand from smaller, less liquid companies
    (in the spirit of the Kroll/Duff & Phelps size premia; approximate)."""
    bins = [0, 1e9, 2e9, 5e9, 10e9, 50e9, np.inf]
    prem = [0.030, 0.020, 0.012, 0.007, 0.003, 0.0]
    return pd.cut(market_cap, bins, labels=prem).astype(float).fillna(0.0)


def cost_of_capital(snap: pd.DataFrame, rf: float, erp: float) -> pd.DataFrame:
    s = snap.copy()
    raw = s["beta_raw"]
    blume = 0.67 * raw + 0.33
    sector_med = blume.groupby(s["sub_industry"]).transform("median")
    beta = (0.5 * blume + 0.5 * sector_med).fillna(sector_med).fillna(1.0).clip(0.6, 2.0)
    s["beta"] = beta
    s["size_premium"] = size_premium(s["market_cap"])
    # v5.3 country risk (country_risk.py; 0 when the columns are absent)
    s["country_premium_equity"] = beta * col(s, "country_premium").fillna(0)
    s["cost_of_equity"] = rf + beta * erp + s["size_premium"] + s["country_premium_equity"]
    cov = s["interest_coverage"].fillna(100)
    spread = pd.Series(RATING_SPREADS[-1][1], index=s.index)
    for bound, sp in reversed(RATING_SPREADS):
        spread = spread.where(cov < bound, sp)
    s["cost_of_debt_pretax"] = rf + spread + col(s, "country_default_spread").fillna(0)
    debt = s["total_debt"].fillna(0).clip(lower=0)
    weight_d = safe_div(debt, debt + s["market_cap"]).fillna(0)
    s["wacc"] = (1 - weight_d) * s["cost_of_equity"] + weight_d * s["cost_of_debt_pretax"] * (1 - 0.21)
    # peers' multiples are paid for companies without this risk: what they are
    # worth at the higher rate, (r without - g) / (r with - g)
    g = min(G_TERM_CAP, rf)
    ke0 = s["cost_of_equity"] - s["country_premium_equity"]
    wacc0 = s["wacc"] - (1 - weight_d) * s["country_premium_equity"] \
        - weight_d * col(s, "country_default_spread").fillna(0) * (1 - 0.21)
    for name, r0, r1 in (("country_peer_factor_equity", ke0, s["cost_of_equity"]),
                         ("country_peer_factor_ev", wacc0, s["wacc"])):
        s[name] = (r0.clip(lower=g + 0.02) - g) / (r1.clip(lower=g + 0.02) - g)
    s["risk_free"] = rf
    s["equity_risk_premium"] = erp
    return s


# ---------------------------------------------------------------- models

def dcf(s: pd.DataFrame, rf: float, full: pd.DataFrame | None = None,
        as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Owner-earnings DCF (docs/valuation_method.md, owner.py). `full` (all
    periods with owner.history columns) gives the moat score; without it
    the moat is 0 (new capital earns only its cost in the long run)."""
    from . import owner
    s = s.copy()
    if full is not None and len(s):
        m = owner.moat(s, full, as_of or pd.Timestamp.today().normalize())
    else:
        m = pd.DataFrame({"moat_score": 0, "moat_points": ""}, index=s.index)
    s["moat_score"] = m["moat_score"]
    s["ronic_long"] = owner.ronic_long(s)
    if full is not None and len(s):   # step 4 quality, step 1 life stage
        from . import quality
        q = quality.assess(s, full, as_of or pd.Timestamp.today().normalize())
        q = q.drop(columns=[c for c in q.columns if c in m.columns])
    else:
        q = pd.DataFrame(index=s.index)
    s["life_stage"] = col(q, "life_stage") if "life_stage" in q else np.nan
    d = owner.dcf(s, rf, cyclical=CYCLICAL)
    return pd.concat([m, q, s[["ronic_long"]], d], axis=1)


def excess_return(s: pd.DataFrame, rf: float) -> pd.DataFrame:
    """Equity = book value x (ROE - g) / (cost of equity - g), with a
    normalized (3-year median) ROE."""
    g = min(G_TERM_CAP, rf)
    roe = s["roe_3y"].fillna(s["roe"]).clip(0, 0.25)
    bv = s["equity"]
    out = {}
    for case, droe, dke in (("low", 0.85, 0.01), ("base", 1.0, 0.0), ("high", 1.1, -0.01)):
        ke = (s["cost_of_equity"] + dke).clip(lower=g + 0.02)
        out[f"er_{case}"] = (bv * (roe * droe - g) / (ke - g)).where(bv > 0)
    return pd.DataFrame(out, index=s.index)


IMPLIED = {   # multiple -> (metric it multiplies, whether it gives EV (True) or equity)
    "ev_ebitda": ("ebitda", True), "ev_ebit": ("ebit", True), "ev_sales": ("ttm_revenue", True),
    "ev_gross_profit": ("gross_profit", True), "pe": ("ttm_net_income", False),
    "p_fcf": ("fcf_after_sbc", False), "pb": ("equity", False), "ptbv": ("tangible_equity", False),
    "p_ffo": ("reit_ffo", False), "ev_to_oil_reserves_value": ("oil_standardized_measure", True),
}


def peer_stats(s: pd.DataFrame, multiple: str, min_peers: int = 8) -> pd.DataFrame:
    """25th/50th/75th (and 10th/90th) percentile of a multiple among
    sub-industry peers (sector if the sub-industry is too small). Outliers
    trimmed 2-98%."""
    x = s[multiple].where(s[multiple] > 0)
    lo, hi = x.quantile(0.02), x.quantile(0.98)
    x = x.where((x >= lo) & (x <= hi))

    names = ["p25", "p50", "p75", "p10", "p90"]
    qs = [0.25, 0.5, 0.75, 0.10, 0.90]

    def q(group):
        g = x.groupby(s[group])
        return [g.transform(lambda v, qq=qq: v.quantile(qq)) for qq in qs] + [g.transform("count")]

    sub = q("sub_industry")
    sec = q("sector")
    use_sub = sub[-1] >= min_peers
    return pd.DataFrame({k: sub[i].where(use_sub, sec[i]) for i, k in enumerate(names)})


FAIR_MULTIPLE_FEATURES = {
    "default": ["growth", "roic", "margin", "log_size", "beta"],
    "financial": ["roe", "log_size", "beta", "growth"],
}


def _features(s: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "growth": s["revenue_cagr_3y"].fillna(s["revenue_growth"]).clip(-0.2, 0.5),
        "roic": s["roic"].clip(-0.5, 1.0),
        "margin": s["operating_margin"].clip(-0.5, 0.8),
        "roe": s["roe_3y"].fillna(s["roe"]).clip(-0.3, 0.4),
        "log_size": np.log(s["market_cap"].clip(lower=1e8)),
        "beta": s["beta"],
    }, index=s.index)


def fair_multiple(s: pd.DataFrame, multiple: str, min_obs: int = 150,
                  min_group: int = 15) -> pd.DataFrame | None:
    """How the market prices this multiple given growth, profitability, size
    and risk: log(multiple) regressed on those features plus sub-industry
    (or sector) dummies, across all companies. Returns p25/p50/p75 of the fitted multiple
    (prediction shifted by the 25th/75th residual percentile), or None if
    there is too little data."""
    y = np.log(s[multiple].where(s[multiple] > 0))
    lo, hi = y.quantile(0.02), y.quantile(0.98)
    y = y.where((y >= lo) & (y <= hi))
    fin = s["sector"].isin(["Financials", "Real Estate"])
    names = FAIR_MULTIPLE_FEATURES["financial" if fin.mean() > 0.5 else "default"]
    if multiple in ("pb", "ptbv") and "roe" not in names:
        names = names + ["roe"]   # price-to-book is driven by return on equity
    X = _features(s)[names]
    X = (X - X.mean()) / X.std()
    # Group dummies at sub-industry level where it has enough companies (a
    # carmaker is priced like carmakers, not like restaurants), else sector
    counts = s["sub_industry"].map(s.loc[y.notna(), "sub_industry"].value_counts()).fillna(0)
    group = s["sub_industry"].where(counts >= min_group, s["sector"])
    X = pd.concat([X, pd.get_dummies(group, prefix="grp", dtype=float)], axis=1)
    rows = y.notna() & X.notna().all(axis=1)
    if rows.sum() < min_obs:
        return None
    coef, *_ = np.linalg.lstsq(X[rows].values, y[rows].values, rcond=None)
    pred = pd.Series(X.fillna(0).values @ coef, index=s.index).where(X.notna().all(axis=1))
    resid = y[rows] - pred[rows]
    q25, q75 = resid.quantile(0.25), resid.quantile(0.75)
    return pd.DataFrame({"p25": np.exp(pred + q25), "p50": np.exp(pred), "p75": np.exp(pred + q75)})


NORMALIZE = {"ttm_net_income": "net_margin", "ebitda": "ebitda_margin", "ebit": "ebit_margin",
             "fcf_after_sbc": "fcff_margin"}


def cycle_normalized(s: pd.DataFrame, metric: str, base: pd.Series) -> pd.Series:
    """For cyclical businesses, value on mid-cycle profit: revenue x the
    lower of the 3- and 10-year median margins, never above today's profit."""
    if metric not in NORMALIZE:
        return base
    name = NORMALIZE[metric]
    m3 = col(s, f"{name}_3y")
    m10 = col(s, f"{name}_10y") if name != "fcff_margin" else col(s, "fcff_margin_10y")
    mid = pd.concat([m3, m10], axis=1).min(axis=1) * col(s, "ttm_revenue")
    cyc = s["sub_industry"].isin(CYCLICAL) & mid.notna()
    return base.where(~cyc, pd.concat([base, mid], axis=1).min(axis=1))


def justified_pb(s: pd.DataFrame, stats: pd.DataFrame) -> pd.DataFrame:
    """Price-to-book a company earns from its own return on equity:
    (ROE - g) / (cost of equity - g), ROE normalized (3-year), kept within
    the peers' 10th-90th percentile; low / high cases move ROE by -/+15%.
    Peer statistics stay where ROE or cost of equity is missing."""
    g = col(s, "risk_free").clip(upper=G_TERM_CAP).fillna(G_TERM_CAP)   # v5.0 long growth rule
    roe = s["roe_3y"].fillna(s["roe"]).clip(-0.1, 0.40)
    ke = col(s, "cost_of_equity").clip(lower=g + 0.02)
    out = {}
    for k, f in (("p25", 0.85), ("p50", 1.0), ("p75", 1.15)):
        pb = ((roe * f - g) / (ke - g)).clip(lower=stats["p10"], upper=stats["p90"])
        out[k] = pb.fillna(stats[k])
    return pd.DataFrame(out, index=s.index).assign(p10=stats["p10"], p90=stats["p90"])


def relative(s: pd.DataFrame) -> pd.DataFrame:
    """Implied equity value from each applicable multiple. The multiple a
    company deserves comes from the fair-multiple regression (adjusted for
    its growth, profitability, size and risk); where that is not possible,
    from the plain sub-industry peer percentiles. The median across
    multiples gives low (p25), base (p50) and high (p75)."""
    s = s.assign(p_fcf=safe_div(s["market_cap"], s["fcf_after_sbc"].where(s["fcf_after_sbc"] > 0)),
                 ev_gross_profit=safe_div(s["enterprise_value"], s["gross_profit"].where(s["gross_profit"] > 0)))
    net_debt = s["total_debt"].fillna(0) - s["cash_and_investments"].fillna(0) \
        + col(s, "minority").fillna(0)
    sets = s["sub_industry"].map(multiple_set)
    # Captive-finance companies: consolidated EBITDA / sales include the
    # finance arm, but their debt is the industrial debt only, so EV-based
    # multiples would overstate them; use only the equity-based ones (P/E,
    # P/B, P/FCF), which price the whole company.
    captive = col(s, "captive_adjusted").fillna(False).astype(bool)
    implied = {case: [] for case in ("p25", "p50", "p75")}
    for mult, (metric, is_ev) in IMPLIED.items():
        applies = sets.map(lambda lst: mult in lst)
        if is_ev:
            applies = applies & ~captive
        if not applies.any():
            continue
        stats = peers = peer_stats(s[applies], mult)
        fitted = fair_multiple(s[applies], mult)
        if fitted is not None:
            # The regression explains only part of the spread (R2 ~0.3), so
            # pull it halfway toward the peers (geometric mean) and never
            # outside what real peers trade at (their 10th-90th percentile).
            # Without this, depressed earnings read as "deserves a high P/E"
            # and a low-return carmaker got a restaurant-like P/B.
            fitted = pd.DataFrame({
                k: np.sqrt(fitted[k] * stats[k]).fillna(fitted[k])
                     .clip(lower=stats["p10"], upper=stats["p90"])
                for k in ("p25", "p50", "p75")})
            stats = fitted.fillna(stats[["p25", "p50", "p75"]])
        if mult in ("pb", "ptbv"):
            stats = justified_pb(s[applies], peers)
        base = col(s[applies], metric)
        base = cycle_normalized(s[applies], metric, base)
        ok = base > 0
        for case in implied:
            v = stats[case] * base * col(s[applies], f"country_peer_factor_{'ev' if is_ev else 'equity'}").fillna(1.0)
            if is_ev:
                v = v - net_debt[applies]
            implied[case].append(v.where(ok).reindex(s.index).rename(mult))
    out = {}
    for case, label in (("p25", "rel_low"), ("p50", "rel_base"), ("p75", "rel_high")):
        frame = pd.concat(implied[case], axis=1) if implied[case] else pd.DataFrame(index=s.index)
        out[label] = frame.median(axis=1, skipna=True)
        if case == "p50":
            out["rel_multiples_used"] = frame.notna().sum(axis=1)
    return pd.DataFrame(out, index=s.index)


# ---------------------------------------------------------------- pre-revenue biotech

# Likelihood of approval from each phase (BIO / Informa / QLS, "Clinical
# Development Success Rates 2011-2020")
PHASE_SUCCESS = {"EARLY_PHASE1": 0.05, "PHASE1": 0.079, "PHASE2": 0.153, "PHASE3": 0.578, "PHASE4": 1.0}
ACTIVE = {"RECRUITING", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING", "ENROLLING_BY_INVITATION"}


def pipeline_features(trials: pd.DataFrame) -> pd.DataFrame:
    """Per company: active trials by phase and a risk-adjusted pipeline score
    (each active trial weighted by its phase's chance of reaching approval)."""
    t = trials[trials["status"].isin(ACTIVE)].copy()
    # a trial listed as "PHASE2,PHASE3" counts at its most advanced phase
    t["phase"] = t["phases"].fillna("").str.split(",").map(
        lambda ps: max((p for p in ps if p in PHASE_SUCCESS), key=PHASE_SUCCESS.get, default=None))
    t = t.dropna(subset=["phase"])
    t["weight"] = t["phase"].map(PHASE_SUCCESS)
    out = t.groupby("cik").agg(pipeline_score=("weight", "sum"), active_trials=("nct_id", "count"),
                               phase3_trials=("phase", lambda p: (p == "PHASE3").sum()))
    return out.reset_index()


def biotech(s: pd.DataFrame) -> pd.DataFrame:
    """Fair enterprise value for pre-revenue biotech from how the market
    prices pipelines: log(EV) on log(pipeline score) and log(R&D spend),
    fitted on pre-revenue biotech companies with a pipeline. Equity = EV + net cash."""
    bio = s["sub_industry"] == "pharma_biotech"
    ev = (s["market_cap"] - s["cash_and_investments"].fillna(0) + s["total_debt"].fillna(0))
    X = pd.DataFrame({"pipe": np.log1p(col(s, "pipeline_score")),
                      "rnd": np.log(col(s, "ttm_rnd").clip(lower=1e6)),
                      "one": 1.0}, index=s.index)
    y = np.log(ev.where(ev > 0))
    pre_rev = col(s, "ttm_revenue").fillna(0) < 50e6
    rows = bio & pre_rev & y.notna() & X.notna().all(axis=1) & (col(s, "pipeline_score") > 0)
    out = pd.DataFrame(index=s.index, columns=["bio_low", "bio_base", "bio_high"], dtype=float)
    if rows.sum() < 40:
        return out
    coef, *_ = np.linalg.lstsq(X[rows].values, y[rows].values, rcond=None)
    pred = pd.Series(X.fillna(0).values @ coef, index=s.index)
    resid = y[rows] - pred[rows]
    net_cash = s["cash_and_investments"].fillna(0) - s["total_debt"].fillna(0)
    ok = bio & X.notna().all(axis=1) & (col(s, "pipeline_score") > 0)
    for case, q in (("bio_low", 0.25), ("bio_base", 0.5), ("bio_high", 0.75)):
        out[case] = (np.exp(pred + resid.quantile(q)) + net_cash).where(ok)
    return out


# ---------------------------------------------------------------- warnings

ISSUANCE_SKIP_SECTORS = {"Financials", "Real Estate", "Utilities"}
WORST_FIFTH = 0.8


def _issuance_growth(s: pd.DataFrame) -> pd.Series:
    """Net share issuance and asset growth both in the worst fifth of the
    cross-section (non-financials, the same universe as the study)."""
    if "asset_growth_1y" not in s or "net_issuance_1y" not in s:
        return pd.Series(False, index=s.index)
    pool = ~s["sector"].isin(ISSUANCE_SKIP_SECTORS)
    q_a = s["asset_growth_1y"].where(pool).rank(pct=True)
    q_i = s["net_issuance_1y"].where(pool).rank(pct=True)
    return ((q_a > WORST_FIFTH) & (q_i > WORST_FIFTH)).fillna(False)


def warnings(s: pd.DataFrame) -> pd.Series:
    flags = {
        "manipulation_risk": s["beneish_m"] > -1.78,
        "distress_risk": (s["altman_z2"] < 1.1) & ~s["sector"].isin(["Financials", "Real Estate"]),
        "weak_fundamentals": s["piotroski_f"] <= 3,
        "negative_fcf": (s["fcf"] < 0) & ~s["sector"].isin(["Financials", "Real Estate"]),
        "heavy_dilution": s["share_count_change"] > 0.05,
        "high_stock_comp": s["sbc_to_revenue"] > 0.15,
        "debt_unknown": s["debt_missing"].fillna(False).astype(bool),
        "stale_report": (pd.Timestamp.today() - s["period_end"]).dt.days > 200,
        # v5.2: the next report is overdue (company late, or filed and not in our numbers)
        "report_overdue": col(s, "report_overdue").fillna(False).astype(bool),
        "earnings_quality": s["accruals_ratio"] > 0.10,
        # Cash lasts under 18 months at the current burn: a share sale is likely
        "short_cash_runway": (s["fcf"] < 0) & (safe_div(s["cash_and_investments"], -s["fcf"]) < 1.5),
        # Intrinsic and relative values more than 3x apart: the estimate is shaky
        "models_disagree": (np.maximum(s["dcf_base"].fillna(s["er_base"]), 1) /
                            np.maximum(s["rel_base"], 1)).pipe(lambda r: (r > 3) | (r < 1 / 3))
                           & s["rel_base"].notna() & s["dcf_base"].fillna(s["er_base"]).notna(),
        # Sum of the parts with a finance arm valued like a bank: an approximation
        "captive_finance_sum_of_parts": col(s, "captive_adjusted").fillna(False).astype(bool),
        "captive_finance_not_separated": col(s, "captive_unadjusted").fillna(False).astype(bool),
        "debt_from_filing_text": col(s, "debt_from_text").fillna(False).astype(bool),
        # Debt from an older report than the statements (e.g. 6-K update)
        "debt_stale": col(s, "debt_stale").fillna(False).astype(bool),
        # several share classes / units, or share count changed by a merger
        "market_cap_all_classes": col(s, "market_cap_replaced").fillna(False).astype(bool),
        # DCF on maintenance capex (growth projects made FCF negative)
        "growth_capex_normalized": (col(s, "fcff_margin_3y") <= 0) & (col(s, "fcff_maint_margin_3y") > 0),
        # Operating KPIs (kpi.py): signals to read with the valuation
        "comparable_sales_falling": col(s, "kpi_name").eq("same_store_sales") & (col(s, "kpi_value") < -3),
        "low_occupancy": col(s, "kpi_name").eq("occupancy") & (col(s, "kpi_value") < 85),
        "net_retention_below_100": col(s, "kpi_name").eq("net_revenue_retention") & (col(s, "kpi_value") < 100),
        # Lease liabilities taken out of debt (their payments are off FCF)
        "lease_removed_from_debt": col(s, "lease_removed_from_debt").fillna(False).astype(bool),
        # Capex not reported under a standard tag: estimated
        "capex_estimated": col(s, "capex_estimated").fillna(False).astype(bool),
        # Cash flow of a float / fintech business capped at earnings
        "fcf_capped_customer_funds": col(s, "fcf_capped_customer_funds").fillna(False).astype(bool),
        # No cash-flow statement for the period: estimated from the last one
        "cash_flow_estimated": col(s, "cash_flow_estimated").fillna(False).astype(bool),
        # Unusual impairments / restructuring added back to earnings
        "special_charges_added_back": col(s, "special_added_back").fillna(False).astype(bool),
        # Latest statements from EODHD, not SEC (stale foreign filer, v3.4)
        "statements_from_eodhd": col(s, "statements_from_eodhd").fillna(False).astype(bool),
        # Latest statements from Yahoo (stale foreign filer, after EODHD; 2026-12-15)
        "statements_from_yahoo": col(s, "statements_from_yahoo").fillna(False).astype(bool),
        # Acquired in-process R&D above the usual level added back (v3.4)
        "acquired_rd_added_back": col(s, "ipr_added_back").fillna(0) > 0,
        # Interest expense fell > 80% with stable debt: last year's used
        "interest_replaced": col(s, "interest_replaced").fillna(False).astype(bool),
        # A split or spin-off after the latest statements: the share count
        # and the statements may no longer match the price (Corteva 2026)
        "corporate_action_after_statements": col(s, "corporate_action").fillna(False).astype(bool),
        # Over-priced study (2026-12-06, information only, approved
        # 2026-12-07): share issuance AND asset growth both in the worst
        # fifth of this month's non-financial companies beat the median
        # only 47.6% / 44.9% (12 / 24 m), stable before and after 2019.
        # No value or certainty change.
        "issuance_and_asset_growth": _issuance_growth(s),
        # Trailing year estimated as the newest year-to-date x 12 / months
        # (foreign filer without a comparable prior period, 2026-12-07)
        "ttm_annualized": col(s, "annualized_ytd").fillna(False).astype(bool),
        "commodity_price_dependent": s["sub_industry"].isin(
            ["oil_gas_exploration_production", "oil_integrated_or_refining", "oil_gas_services",
             "coal", "metals_mining"]),
    }
    f = pd.DataFrame(flags).fillna(False)
    return f.apply(lambda r: ",".join(k for k, v in r.items() if v), axis=1)


HIGH_FCF_YIELD = 0.15    # free cash flow / market cap
DOUBTED_UPSIDE = 2.0     # value above 3x the price


def cash_doubted(s, upside, fam) -> pd.Series:
    """v5.4 (user 2026-12-27, Weibo): value above 3x the price that rests on a
    free cash flow above 15% of the market cap = check by hand. The general
    limit (4x) let Weibo in when its value FELL from 4.2x to 3.9x. Cash flow
    models only: a bank's or a BDC's free cash flow means nothing."""
    y = safe_div(col(s, "fcf"), col(s, "market_cap"))
    return ((fam == "dcf") & (y > HIGH_FCF_YIELD) & (upside > DOUBTED_UPSIDE)).fillna(False)


REVIEW_REASONS = [
    # (reason, test on the snapshot) — the first that apply are listed
    ("report_overdue", lambda s: col(s, "report_overdue").fillna(False).astype(bool)),
    ("new_entity", lambda s: col(s, "new_entity").fillna(False).astype(bool)),
    ("corporate_action", lambda s: col(s, "corporate_action").fillna(False).astype(bool)),
    ("captive_not_separated", lambda s: col(s, "captive_unadjusted").fillna(False).astype(bool)),
    ("negative_equity", lambda s: s["equity"] <= 0),
    # the models give the equity nothing: debt above the business value
    ("value_below_debt", lambda s: s["fair_value_base"] <= 0),
    # positive but under 10% of the price: priced for growth the models do not see
    ("far_below_price", lambda s: (s["fair_value_base"] > 0) & (s["fair_value_base"] <= 0.1 * s["market_cap"])),
    # free cash flow > 15% of market cap: the DCF extends it, the market doubts it lasts
    ("very_high_fcf_yield", lambda s: safe_div(s["fcf"], s["market_cap"]) > HIGH_FCF_YIELD),
    ("losses_or_negative_fcf", lambda s: (s["ttm_net_income"] <= 0) | (s["fcf"] <= 0)),
    ("depressed_earnings", lambda s: (safe_div(s["ttm_net_income"], s["ttm_revenue"]) <
                                      0.5 * col(s, "net_margin_10y"))
                                     & (col(s, "net_margin_10y") > 0)),
    ("models_disagree", lambda s: s["warnings"].str.contains("models_disagree")),
    ("stale_report", lambda s: s["warnings"].str.contains("stale_report")),
    ("foreign_statements", lambda s: s["statement_currency"].ne("USD")),
    ("commodity_cycle", lambda s: s["warnings"].str.contains("commodity_price_dependent")),
    ("debt_from_text", lambda s: s["warnings"].str.contains("debt_from_filing_text|debt_stale")),
]


def review_reasons(s: pd.DataFrame) -> pd.Series:
    """Why a result needs review (only for needs_review rows): the known
    situations in which the models are often wrong. 'unexplained' = none of
    them applies, a hand check is needed most."""
    flags = pd.DataFrame({k: f(s).reindex(s.index).fillna(False).astype(bool)
                          for k, f in REVIEW_REASONS if True}, index=s.index)
    text = flags.apply(lambda r: ",".join(k for k, v in r.items() if v), axis=1)
    text = text.where(text != "", "unexplained")
    return text.where(s["needs_review"].fillna(False).astype(bool), "")


# method v5.0 principle 2: several methods, weights by company type (fixed
# from principles, never fitted on the backtest). Order: DCF, EPV, peers.
BLEND_WEIGHTS = {
    "stable": (0.50, 0.25, 0.25),     # life stage 4, not cyclical
    "cyclical": (0.40, 0.30, 0.30),   # EPV on mid-cycle margins steadies the DCF
    "growth": (0.70, 0.00, 0.30),     # life stage 2-3 or fast growth: EPV ignores growth
    "decline": (0.40, 0.40, 0.20),    # life stage 5: no growth to pay for
}
FAST_GROWTH = 0.10   # starting growth above this = growth type


def epv_values(s: pd.DataFrame) -> pd.DataFrame:
    """Earnings power value (Greenwald): today's normalized owner earnings
    as if they never grow, / WACC, less the claims, per existing share.
    Bad / good move the margin to the bottom / top quartile and WACC by
    +1 / -0.5 point, like the DCF scenarios."""
    rev = col(s, "ttm_revenue")
    tax = col(s, "tax_norm").fillna(0.21)
    gap = col(s, "maint_gap_ratio").fillna(0).clip(lower=0)
    m = col(s, "dcf_margin_norm")
    q25 = pd.concat([col(s, "op_margin_q25_10y").fillna(m * 0.8), m], axis=1).min(axis=1)
    q75 = pd.concat([col(s, "op_margin_q75_10y").fillna(m * 1.15), m], axis=1).max(axis=1)
    claims = col(s, "bridge_net_claims").fillna(0)
    dil = 1 + col(s, "dilution_ratio").fillna(0)
    out = {}
    for case, mm, dw in (("low", q25, 0.01), ("base", m, 0.0), ("high", q75, -0.005)):
        oe = rev * mm * (1 - tax) - gap * rev
        v = (safe_div(oe, (s["wacc"] + dw).clip(lower=0.04)) - claims) / dil
        out[f"epv_{case}"] = v.where((oe > 0) & (v > 0))
    return pd.DataFrame(out, index=s.index)


def blend_type(s: pd.DataFrame) -> pd.Series:
    stage = col(s, "life_stage")
    cyc = s["sub_industry"].isin(CYCLICAL)
    growth = stage.isin([2, 3]) | (col(s, "dcf_growth_start") > FAST_GROWTH)
    return pd.Series(np.select([cyc, growth, stage.eq(5)], ["cyclical", "growth", "decline"], "stable"),
                     index=s.index)


def blend(s: pd.DataFrame, use: pd.Series) -> pd.DataFrame:
    """Weighted DCF / EPV / peers value for each case where `use` (the DCF
    is the anchor: no DCF, no blend). A missing method's weight goes to
    the others in proportion."""
    e = epv_values(s)
    kind = blend_type(s)
    w = pd.DataFrame([BLEND_WEIGHTS[k] for k in kind], index=s.index, columns=["dcf", "epv", "peers"])
    have = pd.DataFrame({"dcf": col(s, "dcf_base").notna(), "epv": e["epv_base"].notna(),
                         "peers": col(s, "rel_base").gt(0)}, index=s.index)
    w = w.where(have, 0.0)
    w = w.div(w.sum(axis=1).where(lambda x: x > 0), axis=0)
    out = pd.DataFrame(index=s.index)
    for case in ("low", "base", "high"):
        parts = {"dcf": col(s, f"dcf_{case}"), "epv": e[f"epv_{case}"], "peers": col(s, f"rel_{case}")}
        v = sum(w[k] * parts[k].fillna(0) for k in parts)
        out[f"blend_{case}"] = v.where(use & have["dcf"])
    out["value_dcf"], out["value_epv"], out["value_peers"] = (col(s, "dcf_base").where(use), e["epv_base"].where(use),
                                                              col(s, "rel_base").where(use))
    out["w_dcf"], out["w_epv"], out["w_peers"] = w["dcf"].where(use), w["epv"].where(use), w["peers"].where(use)
    out["value_type"] = kind.where(use)
    return out


def combine(s: pd.DataFrame) -> pd.DataFrame:
    # method v4.1 part D: a sector model where the sector has one, else the
    # owner-earnings DCF; peer multiples never give the value
    sk = col(s, "sector_model").fillna("").astype(str)
    fam = pd.Series(np.where(sk != "", "sector", "dcf"), index=s.index)
    pre_revenue = (s["sub_industry"] == "pharma_biotech") & (s["ttm_revenue"].fillna(0) < 50e6)
    out = pd.DataFrame(index=s.index)
    # Unknown debt only matters where value runs through enterprise value
    debt_blocks = s["debt_missing"].fillna(False).astype(bool) & (fam == "dcf")
    # E&P producers: net asset value of proved reserves (standardized
    # measure, after tax, SEC prices) less net debt; low / high move the
    # reserves value -/+20% (oil and gas prices). Averaged with the DCF.
    ep = (s["sub_industry"].isin(["oil_gas_exploration_production", "oil_integrated_or_refining"])
          & col(s, "oil_standardized_measure").gt(0) & col(s, "nav_eligible").fillna(False).astype(bool))
    net_debt = s["total_debt"].fillna(0) - s["cash_and_investments"].fillna(0) + col(s, "minority").fillna(0)
    nav = {case: (col(s, "oil_standardized_measure") * f - net_debt).where(ep)
           for case, f in (("low", 0.8), ("base", 1.0), ("high", 1.2))}
    out["nav_base"] = nav["base"]
    bl = blend(s, (fam == "dcf") & ~pre_revenue)
    out = pd.concat([out, bl.drop(columns=[c for c in bl.columns if c.startswith("blend_")])], axis=1)
    for case in ("low", "base", "high"):
        intrinsic = bl[f"blend_{case}"].where(fam == "dcf", col(s, f"sec_{case}"))
        intrinsic = pd.concat([intrinsic, nav[case]], axis=1).mean(axis=1, skipna=True).where(
            ep, intrinsic)
        blended = intrinsic.where(~pre_revenue, col(s, f"bio_{case}"))
        out[f"fair_value_{case}"] = blended.where(~debt_blocks)
    # Equity can't be worth less than zero (shareholders' loss is limited)
    for case in ("low", "base", "high"):
        out[f"fair_value_{case}"] = out[f"fair_value_{case}"].clip(lower=0)
    lo = out[["fair_value_low", "fair_value_base", "fair_value_high"]].min(axis=1)
    hi = out[["fair_value_low", "fair_value_base", "fair_value_high"]].max(axis=1)
    out["fair_value_low"], out["fair_value_high"] = lo, hi
    out["upside"] = safe_div(out["fair_value_base"], s["market_cap"]) - 1
    # Width of the range relative to its middle: a wide range = uncertain value
    out["range_width"] = safe_div(hi - lo, out["fair_value_base"].abs())
    # Results this extreme are far more often data problems than real
    # opportunities: keep them, but out of rankings until checked.
    out["needs_review"] = (out["upside"] > 3) | (out["upside"] < -0.9) | cash_doubted(s, out["upside"], fam)
    bio_model = np.where(col(s, "bio_base").notna(), "biotech_pipeline", "not_valued_pre_revenue")
    no_dcf = (fam == "dcf") & s["dcf_base"].isna() & ~ep & ~pre_revenue & ~debt_blocks
    reason = col(s, "dcf_no_value_reason").fillna("").replace("", "no_dcf")
    no_sec = (fam == "sector") & col(s, "sec_base").isna() & ~pre_revenue
    sec_reason = col(s, "sec_no_value_reason").fillna("").astype(str).replace("", "no_sector_value")
    out["model"] = np.where(pre_revenue, bio_model,
                            np.where(debt_blocks, "not_valued_debt_unknown",
                                     np.where(no_dcf, "not_valued_" + reason.astype(str),
                                              np.where(no_sec, "not_valued_" + sec_reason,
                                                       np.where(fam == "sector", sk, fam)))))
    # check, not value: peers' multiples vs the intrinsic value
    # v5.0: peers are part of the blend, so compare them with the DCF alone
    out["check_peers_vs_value"] = safe_div(s["rel_base"], s["dcf_base"].where(fam == "dcf", out["fair_value_base"])) - 1
    return out
