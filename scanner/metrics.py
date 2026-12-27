"""Financial metrics and scores, from the clean statements in fundamentals.py.

Two steps:
  accounting_metrics(fund)  -> per company and period: margins, returns,
                               growth, balance sheet health, quality, and the
                               Piotroski, Altman and Beneish scores
  snapshot(fund, as_of)     -> per company on a date: the latest published
                               period joined with price and market cap, plus
                               valuation multiples

Every ratio is NaN when its inputs are missing or not meaningful (for example
EV/EBITDA for a bank); the sector models in valuation.py decide which ones
apply to which company.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

YEAR = pd.Timedelta(days=365)


def safe_div(a, b):
    a = pd.to_numeric(a, errors="coerce")
    b = pd.to_numeric(b, errors="coerce")
    with np.errstate(divide="ignore", invalid="ignore"):
        out = a / b
    return out.where(b.abs() > 0)


def col(df: pd.DataFrame, name: str) -> pd.Series:
    return df[name] if name in df else pd.Series(np.nan, index=df.index)


def first_of(df: pd.DataFrame, *names: str) -> pd.Series:
    out = pd.Series(np.nan, index=df.index)
    for n in names:
        out = out.fillna(col(df, n))
    return out


def year_ago(df: pd.DataFrame) -> pd.DataFrame:
    """The same company's row from about one year earlier (by period end)."""
    left = df[["cik", "period_end"]].assign(target=df["period_end"] - YEAR).reset_index()
    left = left.sort_values("target")
    right = df.sort_values("period_end").rename(columns={"period_end": "pe_prev"})
    m = pd.merge_asof(left, right, left_on="target", right_on="pe_prev", by="cik",
                      direction="nearest", tolerance=pd.Timedelta(days=25))
    return m.set_index("index").reindex(df.index).drop(columns=["target", "period_end"])


# ---------------------------------------------------------------- building blocks

def _carry(f: pd.DataFrame, name: str, periods: int = 4) -> pd.Series:
    """A flow carried forward from the company's previous periods (up to
    `periods`) where the latest has none: interim reports read from 6-K text
    give no lease payments, the last annual figure is the best estimate."""
    x = col(f, name)
    if "cik" not in f or "period_end" not in f or x.isna().all():
        return x
    order = f.sort_values(["cik", "period_end"]).index
    return x.loc[order].groupby(f.loc[order, "cik"]).ffill(limit=periods).reindex(f.index)


def total_debt(df):
    noncurrent = col(df, "long_term_debt_noncurrent")
    total_lt = col(df, "long_term_debt_total")
    current = col(df, "debt_current").fillna(0)
    st = col(df, "short_term_borrowings").fillna(0)
    # LongTermDebt already includes its current part; Noncurrent does not
    lt = noncurrent + current
    lt = lt.where(noncurrent.notna(), total_lt)
    debt = lt.fillna(0) + st
    # one tag for long- and short-term debt together (Etsy): never add the
    # short-term borrowings to it again; the larger of the two readings
    combined = col(df, "debt_combined_total")
    debt = pd.concat([debt.where(lt.notna() | col(df, "short_term_borrowings").notna()), combined],
                     axis=1).max(axis=1)
    has_any = noncurrent.notna() | total_lt.notna() | col(df, "short_term_borrowings").notna() \
        | combined.notna()
    return debt.where(has_any)


FINANCE_INCOME_MAX = 0.05   # of revenue; above it the income is the business itself


def _side_finance_income(df):
    """Income on spare cash. Above 5% of revenue it is the business (insurers,
    asset managers, PagSeguro) or holds exchange gains (LG Display): left in."""
    fi = col(df, "ttm_finance_income").abs().fillna(0)
    return fi.where(fi <= FINANCE_INCOME_MAX * col(df, "ttm_revenue"), 0.0)


def ebit_of(df):
    """Operating income; where not reported (many pharma companies),
    pre-tax income plus interest expense, less the income on cash and
    investments (v5.3: the cash is added to the value separately)."""
    fallback = col(df, "ttm_pretax_income") + col(df, "ttm_interest_expense").abs().fillna(0) \
        - _side_finance_income(df)
    return col(df, "ttm_operating_income").fillna(fallback)


def ebitda(df):
    return ebit_of(df) + col(df, "ttm_depreciation_amortization")


def tax_rate(df):
    rate = safe_div(col(df, "ttm_income_tax"), col(df, "ttm_pretax_income"))
    return rate.clip(0, 0.35).fillna(0.21)


# ---------------------------------------------------------------- accounting metrics

def accounting_metrics(fund: pd.DataFrame) -> pd.DataFrame:
    f = fund.sort_values(["cik", "period_end"]).reset_index(drop=True)
    p = year_ago(f)
    m = f[["cik", "period_end", "available_date", "currency"]].copy()

    rev, rev_p = col(f, "ttm_revenue"), col(p, "ttm_revenue")
    ni, ni_p = col(f, "ttm_net_income"), col(p, "ttm_net_income")
    ocf = col(f, "ttm_operating_cash_flow")
    # Interim period with no cash-flow statement (a 6-K press release):
    # operating cash flow and capex at the last known share of revenue
    # (up to 4 periods back), flagged cash_flow_estimated
    est_cf = ocf.isna() & rev.notna()
    ocf_share = _carry(f.assign(_r=safe_div(ocf, rev)), "_r")
    capex_share = _carry(f.assign(_r=safe_div(col(f, "ttm_capex"), rev)), "_r")
    ocf = ocf.fillna(rev * ocf_share.where(est_cf))
    est_cf = est_cf & ocf.notna()
    m["cash_flow_estimated"] = est_cf
    f = f.assign(ttm_capex=col(f, "ttm_capex").fillna(rev * capex_share.where(est_cf)))
    # Missing capex is only treated as zero for asset-light companies; for
    # capital-intensive ones (fixed assets > 5% of assets) free cash flow
    # stays unknown rather than overstated.
    asset_light = (safe_div(col(f, "ppe_net"), col(f, "total_assets")).fillna(0) <= 0.05)
    # No capex tag at all in a capital-intensive business (company-specific
    # tag: Essential Utilities since 2018): estimate it as the change in net
    # fixed assets over the year plus depreciation, else depreciation alone
    # (flag capex_estimated)
    dep_ = col(f, "ttm_depreciation_amortization").abs()
    capex_est = ((col(f, "ppe_net") - col(p, "ppe_net")) + dep_).clip(lower=0).fillna(dep_)
    no_capex = col(f, "ttm_capex").isna() & ~asset_light
    capex = col(f, "ttm_capex").where(col(f, "ttm_capex").notna(), np.where(asset_light, 0.0, np.nan))
    capex = capex.fillna(capex_est.where(no_capex))
    capex = capex.where(ocf.notna())
    # Capex far below depreciation in an asset-heavy business usually means
    # the real capex is under a company-specific tag (e.g. rental fleets):
    # use depreciation as a maintenance-capex estimate instead.
    dep = col(f, "ttm_depreciation_amortization")
    heavy = safe_div(col(f, "ppe_net"), col(f, "total_assets")).fillna(0) > 0.15
    ppe = col(f, "ppe_net")
    suspect = heavy & ((capex < 0.25 * dep) | (dep.isna() & (capex < 0.02 * ppe)))
    capex = capex.where(~suspect, dep.fillna(0.06 * ppe))
    assets, assets_p = col(f, "total_assets"), col(p, "total_assets")
    equity = first_of(f, "equity", "equity_incl_nci")
    debt = total_debt(f)
    # Debt read from the filing text (Claude) where XBRL has none
    from_text = debt.isna() & col(f, "debt_extracted").notna()
    debt = debt.fillna(col(f, "debt_extracted"))
    m["debt_from_text"] = from_text
    m["debt_stale"] = from_text & col(f, "debt_extracted_stale").fillna(False).astype(bool)
    cash = col(f, "cash").fillna(0) + col(f, "short_term_investments").fillna(0)
    ebit = ebit_of(f)

    # No debt tag at all and (almost) no interest expense: the company most
    # likely has no debt. Material interest but no debt tag means the debt is
    # under a company-specific tag; it stays missing (filled later from the
    # report text) and is flagged.
    interest_share = safe_div(col(f, "ttm_interest_expense").abs(), rev).fillna(0)
    # ...and little long-term liabilities, so a missing debt tag in a
    # leveraged balance sheet (common for IFRS filers) is not read as zero
    liabilities = col(f, "total_liabilities").fillna(assets - first_of(f, "equity_incl_nci", "equity"))
    lt_other = liabilities - col(f, "current_liabilities") - col(f, "operating_lease_liability").fillna(0)
    lt_liab = safe_div(lt_other, assets)
    no_debt = debt.isna() & (interest_share <= 0.002) & (lt_liab.fillna(1) < 0.15)
    m["debt_assumed_zero"] = no_debt
    m["debt_missing"] = debt.isna() & ~no_debt
    debt = debt.where(~no_debt, 0.0)

    m["ebit"] = ebit
    m["capex_estimated"] = suspect | (no_capex & capex.notna())
    # Minority (non-controlling) interest: reported directly, or the gap
    # between total equity and the parent's equity
    m["minority"] = col(f, "minority_interest").fillna(
        (col(f, "equity_incl_nci") - col(f, "equity")).clip(lower=0))
    m["total_debt"] = debt
    m["cash_and_investments"] = cash
    m["net_debt"] = debt.fillna(0) - cash
    m["ebitda"] = ebitda(f)
    # IFRS: lease payments and intangible investment off free cash flow
    # (see config/line_items.yaml lease_payments / capex_intangibles)
    lease = _carry(f, "ttm_lease_payments").abs()
    # Lease payments under a company tag: new leases of the period instead
    # (IFRS, lease liabilities reported); flagged lease_payments_estimated
    est = lease.isna() & col(f, "lease_liabilities").gt(0)
    lease = lease.fillna(_carry(f, "ttm_new_lease_liabilities").abs().where(est))
    m["lease_payments_estimated"] = est & lease.notna()
    m["fcf"] = ocf - capex - _carry(f, "ttm_capex_intangibles").abs().fillna(0) \
        - _carry(f, "ttm_capex_concession").abs().fillna(0) - lease.fillna(0)
    # Leases inside a debt line (no lease line on the balance sheet: Telus,
    # Vodafone) while their payments are already off free cash flow: take
    # the lease liabilities out of debt, or the leases count twice
    inside = col(f, "leases_in_debt").fillna(False).astype(bool) & lease.notna() & (lease > 0)
    ll = _carry(f, "lease_liabilities").where(inside)
    removed = (debt - (debt - ll).clip(lower=0)).where(inside & ll.notna())
    debt = debt.where(~(inside & ll.notna()), (debt - ll).clip(lower=0))
    m["lease_removed_from_debt"] = inside & ll.notna()
    # owner-earnings DCF (owner.py) keeps IFRS leases in debt: its EBIT is
    # already after the right-of-use depreciation, lease payments are not
    # deducted again there
    m["lease_removed_amount"] = removed
    m["total_debt"] = debt
    m["net_debt"] = debt.fillna(0) - cash
    m["fcf_after_sbc"] = m["fcf"] - col(f, "ttm_stock_based_comp").fillna(0)
    m["tangible_equity"] = equity - col(f, "goodwill").fillna(0) - col(f, "intangibles").fillna(0)

    # Margins
    gp = first_of(f, "ttm_gross_profit")
    gp = gp.fillna(rev - col(f, "ttm_cost_of_revenue"))
    m["gross_margin"] = safe_div(gp, rev)
    m["operating_margin"] = safe_div(ebit, rev)
    m["net_margin"] = safe_div(ni, rev)
    m["fcf_margin"] = safe_div(m["fcf"], rev)
    m["ebitda_margin"] = safe_div(m["ebitda"], rev)
    m["sbc_to_revenue"] = safe_div(col(f, "ttm_stock_based_comp"), rev)
    m["rnd_to_revenue"] = safe_div(col(f, "ttm_rnd"), rev)

    # Returns
    avg_assets = (assets + assets_p.fillna(assets)) / 2
    avg_equity = (equity + first_of(p, "equity", "equity_incl_nci").fillna(equity)) / 2
    m["roa"] = safe_div(ni, avg_assets)
    m["roe"] = safe_div(ni, avg_equity.where(avg_equity > 0))
    invested = equity + debt.fillna(0) - cash
    nopat = ebit * (1 - tax_rate(f))
    m["roic"] = safe_div(nopat, invested.where(invested > 0))
    # Greenblatt return on capital: EBIT / (net working capital + net fixed assets)
    nwc = (col(f, "current_assets") - col(f, "current_liabilities")).clip(lower=0)
    m["roc_greenblatt"] = safe_div(ebit, (nwc + col(f, "ppe_net")).where(lambda x: x > 0))
    m["rotce"] = safe_div(ni, m["tangible_equity"].where(m["tangible_equity"] > 0))

    # Growth (year over year)
    m["revenue_growth"] = safe_div(rev - rev_p, rev_p.abs())
    m["net_income_growth"] = safe_div(ni - ni_p, ni_p.abs())
    eps, eps_p = col(f, "ttm_eps_diluted"), col(p, "ttm_eps_diluted")
    m["eps_growth"] = safe_div(eps - eps_p, eps_p.abs())
    m["fcf_growth"] = safe_div(m["fcf"] - (col(p, "ttm_operating_cash_flow") - col(p, "ttm_capex").fillna(0)),
                               (col(p, "ttm_operating_cash_flow") - col(p, "ttm_capex").fillna(0)).abs())
    sh = first_of(f, "ttm_shares_diluted_avg", "shares_outstanding_bs")
    sh_p = first_of(p, "ttm_shares_diluted_avg", "shares_outstanding_bs")
    m["share_count_change"] = safe_div(sh - sh_p, sh_p)   # > 0 means dilution

    # Balance sheet health
    m["debt_to_equity"] = safe_div(debt, equity.where(equity > 0))
    m["net_debt_to_ebitda"] = safe_div(m["net_debt"], m["ebitda"].where(m["ebitda"] > 0))
    m["interest_coverage"] = safe_div(ebit, col(f, "ttm_interest_expense").abs())
    m["current_ratio"] = safe_div(col(f, "current_assets"), col(f, "current_liabilities"))
    quick = col(f, "current_assets") - col(f, "inventory").fillna(0)
    m["quick_ratio"] = safe_div(quick, col(f, "current_liabilities"))

    # Earnings quality
    m["accruals_ratio"] = safe_div(ni - ocf, avg_assets)
    m["cash_conversion"] = safe_div(ocf, ni.where(ni > 0))
    m["goodwill_to_assets"] = safe_div(col(f, "goodwill"), assets)
    m["receivables_vs_sales_growth"] = (
        safe_div(col(f, "receivables") - col(p, "receivables"), col(p, "receivables"))
        - m["revenue_growth"])
    m["inventory_vs_sales_growth"] = (
        safe_div(col(f, "inventory") - col(p, "inventory"), col(p, "inventory"))
        - m["revenue_growth"])

    m["piotroski_f"] = piotroski(f, p)
    m["altman_z"], m["altman_z2"] = altman(f)
    m["beneish_m"] = beneish(f, p)

    # Sector-specific
    nii = col(f, "ttm_net_interest_income").fillna(
        col(f, "ttm_bank_interest_income") - col(f, "ttm_interest_expense"))
    m["bank_nii_to_assets"] = safe_div(nii, avg_assets)
    m["bank_efficiency"] = safe_div(col(f, "ttm_noninterest_expense"),
                                    nii + col(f, "ttm_noninterest_income"))
    m["bank_provision_to_loans"] = safe_div(col(f, "ttm_provision_credit_losses"), col(f, "loans_net"))
    m["bank_loans_to_deposits"] = safe_div(col(f, "loans_net"), col(f, "deposits"))
    m["bank_equity_to_assets"] = safe_div(equity, assets)
    m["insurance_loss_ratio"] = safe_div(col(f, "ttm_claims_incurred"), col(f, "ttm_premiums_earned"))
    m["reit_ffo"] = (ni + col(f, "ttm_depreciation_amortization")
                     - col(f, "ttm_gain_on_sale_real_estate").fillna(0))
    m["reit_affo_proxy"] = m["reit_ffo"] - col(f, "ttm_capex").fillna(0)
    m["oil_standardized_measure"] = col(f, "oil_gas_standardized_measure")
    return m


def piotroski(f, p) -> pd.Series:
    """Piotroski F-score, 0-9: profitability, leverage/liquidity, efficiency."""
    ni, ocf, assets = col(f, "ttm_net_income"), col(f, "ttm_operating_cash_flow"), col(f, "total_assets")
    roa, roa_p = safe_div(ni, assets), safe_div(col(p, "ttm_net_income"), col(p, "total_assets"))
    lev = safe_div(first_of(f, "long_term_debt_noncurrent", "long_term_debt_total"), assets)
    lev_p = safe_div(first_of(p, "long_term_debt_noncurrent", "long_term_debt_total"), col(p, "total_assets"))
    cr = safe_div(col(f, "current_assets"), col(f, "current_liabilities"))
    cr_p = safe_div(col(p, "current_assets"), col(p, "current_liabilities"))
    sh = first_of(f, "ttm_shares_diluted_avg", "shares_outstanding_bs")
    sh_p = first_of(p, "ttm_shares_diluted_avg", "shares_outstanding_bs")
    gm = safe_div(first_of(f, "ttm_gross_profit"), col(f, "ttm_revenue"))
    gm_p = safe_div(first_of(p, "ttm_gross_profit"), col(p, "ttm_revenue"))
    at = safe_div(col(f, "ttm_revenue"), assets)
    at_p = safe_div(col(p, "ttm_revenue"), col(p, "total_assets"))
    tests = [ni > 0, ocf > 0, roa > roa_p, ocf > ni, lev.fillna(0) <= lev_p.fillna(0),
             cr > cr_p, sh <= sh_p * 1.005, gm > gm_p, at > at_p]
    score = sum(t.astype(float) for t in tests)
    enough = ni.notna() & ocf.notna() & roa_p.notna()
    return score.where(enough)


def altman(f) -> tuple[pd.Series, pd.Series]:
    """Altman Z (original, manufacturers; uses book equity instead of market
    value so it can be computed on any date) and Z'' (non-manufacturers)."""
    ta = col(f, "total_assets")
    wc = col(f, "current_assets") - col(f, "current_liabilities")
    re_ = col(f, "retained_earnings")
    ebit = ebit_of(f)
    eq = first_of(f, "equity", "equity_incl_nci")
    tl = col(f, "total_liabilities").fillna(ta - first_of(f, "equity_incl_nci", "equity"))
    sales = col(f, "ttm_revenue")
    x1, x2, x3 = safe_div(wc, ta), safe_div(re_, ta), safe_div(ebit, ta)
    x4, x5 = safe_div(eq, tl), safe_div(sales, ta)
    z = 0.717 * x1 + 0.847 * x2 + 3.107 * x3 + 0.420 * x4 + 0.998 * x5   # Z' (private-firm form)
    z2 = 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4
    return z, z2


def beneish(f, p) -> pd.Series:
    """Beneish M-score (8 variables). Above -1.78 suggests earnings manipulation."""
    rev, rev_p = col(f, "ttm_revenue"), col(p, "ttm_revenue")
    rec, rec_p = col(f, "receivables"), col(p, "receivables")
    gm = safe_div(first_of(f, "ttm_gross_profit").fillna(rev - col(f, "ttm_cost_of_revenue")), rev)
    gm_p = safe_div(first_of(p, "ttm_gross_profit").fillna(rev_p - col(p, "ttm_cost_of_revenue")), rev_p)
    ta, ta_p = col(f, "total_assets"), col(p, "total_assets")
    ca, ca_p = col(f, "current_assets"), col(p, "current_assets")
    ppe, ppe_p = col(f, "ppe_net"), col(p, "ppe_net")
    dep, dep_p = col(f, "ttm_depreciation_amortization"), col(p, "ttm_depreciation_amortization")
    sga, sga_p = col(f, "ttm_sga"), col(p, "ttm_sga")
    tl, tl_p = col(f, "total_liabilities"), col(p, "total_liabilities")

    dsri = safe_div(safe_div(rec, rev), safe_div(rec_p, rev_p))
    gmi = safe_div(gm_p, gm)
    aqi = safe_div(1 - safe_div(ca + ppe, ta), 1 - safe_div(ca_p + ppe_p, ta_p))
    sgi = safe_div(rev, rev_p)
    depi = safe_div(safe_div(dep_p, dep_p + ppe_p), safe_div(dep, dep + ppe))
    sgai = safe_div(safe_div(sga, rev), safe_div(sga_p, rev_p))
    lvgi = safe_div(safe_div(tl, ta), safe_div(tl_p, ta_p))
    tata = safe_div(col(f, "ttm_net_income") - col(f, "ttm_operating_cash_flow"), ta)
    # Missing optional parts count as neutral (index = 1), as is common practice
    parts = {"dsri": dsri, "gmi": gmi, "aqi": aqi, "sgi": sgi, "depi": depi,
             "sgai": sgai, "lvgi": lvgi}
    parts = {k: v.fillna(1.0) for k, v in parts.items()}
    m = (-4.84 + 0.920 * parts["dsri"] + 0.528 * parts["gmi"] + 0.404 * parts["aqi"]
         + 0.892 * parts["sgi"] + 0.115 * parts["depi"] - 0.172 * parts["sgai"]
         + 4.679 * tata - 0.327 * parts["lvgi"])
    return m.where(tata.notna() & sgi.notna())


# ---------------------------------------------------------------- snapshot with prices

def latest_as_of(df: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    avail = df[df["available_date"] <= as_of]
    return avail.sort_values(["cik", "period_end"]).groupby("cik").tail(1)


def valuation_multiples(snap: pd.DataFrame) -> pd.DataFrame:
    """snap needs market_cap (in the statements' currency) plus the
    accounting metrics and statement columns."""
    s = snap.copy()
    mcap = s["market_cap"]
    s["enterprise_value"] = mcap + s["total_debt"].fillna(0) \
        + col(s, "minority").fillna(0) - s["cash_and_investments"].fillna(0)
    ev = s["enterprise_value"]
    s["pe"] = safe_div(mcap, s["ttm_net_income"].where(s["ttm_net_income"] > 0))
    s["earnings_yield"] = safe_div(s["ttm_net_income"], mcap)
    s["ps"] = safe_div(mcap, s["ttm_revenue"])
    s["pb"] = safe_div(mcap, s["equity"].where(s["equity"] > 0))
    s["ptbv"] = safe_div(mcap, s["tangible_equity"].where(s["tangible_equity"] > 0))
    s["ev_sales"] = safe_div(ev, s["ttm_revenue"])
    s["ev_ebitda"] = safe_div(ev, s["ebitda"].where(s["ebitda"] > 0))
    s["ev_ebit"] = safe_div(ev, s["ebit"].where(s["ebit"] > 0))
    s["ebit_yield"] = safe_div(s["ebit"], ev.where(ev > 0))
    s["fcf_yield"] = safe_div(s["fcf"], mcap)
    s["fcf_after_sbc_yield"] = safe_div(s["fcf_after_sbc"], mcap)
    s["dividend_yield"] = safe_div(col(s, "ttm_dividends_paid"), mcap)
    s["buyback_yield"] = safe_div(col(s, "ttm_buybacks").fillna(0) - col(s, "ttm_stock_issued").fillna(0), mcap)
    s["shareholder_yield"] = s["dividend_yield"].fillna(0) + s["buyback_yield"].fillna(0)
    s["p_ffo"] = safe_div(mcap, s["reit_ffo"].where(s["reit_ffo"] > 0))
    s["ev_to_oil_reserves_value"] = safe_div(ev, s["oil_standardized_measure"])
    return s
