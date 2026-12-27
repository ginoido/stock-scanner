"""Sector models (docs/valuation_method.md part D, method v4.1, approved by
the user 2026-12-04: "every sector is different").

Peer multiples never give a value. Each sector is valued on its own
economics:

  utility_regulated  rate base: residual income on regulated equity
                     (equity - goodwill - preferred) at the allowed ROE
                     (own 5-y median, clipped 8-11%: decision B), rate base
                     growing with net PP&E (5-y, 0-8%) fading to g
  utility_merchant   no regulatory assets: owner-earnings DCF, cyclical
                     (sub-industry renamed "utility_merchant")
  reit_equity        DCF on AFFO (FFO - 1/3 of D&A), growth paid at
                     R = max(Ke, AFFO / undepreciated equity); NAV at the
                     10-y Treasury + 2 pts only as a check (decision A)
  lender             banks, consumer finance, balance-sheet brokers,
                     mortgage REITs: residual income on a through-the-cycle
                     ROE (average credit losses) plus US banks' capital
                     above a 10.5% CET1 target (FDIC)
  insurer_pc / _life residual income on ROE without the year's
                     underwriting luck (5-y loss ratio); combined ratio and
                     reserve development lower the certainty
  bdc                reported NAV less expected extra credit losses from
                     the portfolio's fair value vs cost

Everything else (asset managers without a lending balance sheet, insurance
brokers, real-estate operators) runs on the general owner-earnings DCF.
Output columns: sector_model, sec_low / sec_base / sec_high,
sec_no_value_reason, sec_earnings_norm and information columns.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import store
from .metrics import col, safe_div
from .owner import G_TERM_CAP

# ---- thresholds (judgment calls: CLAUDE.md control checklist item 34)
REGULATED_MIN = 0.03          # regulatory assets + liabilities / total assets, or ...
UTILITY_PPE_MIN = 0.50        # ... utility plant (PublicUtilitiesPPE tag) > 50% of assets
                              # (Southern tags its regulatory assets by dimension only)
ALLOWED_ROE = (0.08, 0.11)    # decision B: own 5-y ROE on equity ex goodwill, clipped
RATE_BASE_GROWTH = (0.0, 0.08)
CONCESSION_PLANT_MAX = 0.20   # PP&E under 20% of assets: the network is a concession asset
UTILITY_GOOD_ROE = 0.07       # earned ROE below this = "other" (cannot earn its allowance)
REIT_REAL_ESTATE_MIN = 0.20   # real estate / assets above this = equity REIT
REIT_MAINT_SHARE = 1 / 3      # maintenance capex = 1/3 of D&A (no uniform tag)
REIT_GROWTH = (-0.05, 0.06)  # as the general DCF (owner.dcf: -5%): a shrinking REIT keeps shrinking
REIT_G_LONG = 0.025
NAV_SPREAD = 0.02             # decision A: cap rate = 10-y Treasury + 2 pts (check only)
LENDER_LIABILITIES = 0.80     # liabilities / assets above this = lending balance sheet
LENDER_LOANS = 0.30           # loans / assets above this = lender
CET1_TARGET = 0.105
EXCESS_CAPITAL_CAP = 0.30     # excess capital at most 30% of common equity
LOSS_RATE_YEARS = 5           # minimum years for a through-the-cycle loss rate
LOSS_BAD = 1.5                # bad case: credit losses x 1.5
ROE_CLIP = (0.0, 0.25)
TAX = 0.21
PROPERTY_DA_MIN = 0.01    # a REIT depreciating > 1% of assets a year owns property
LENDER_DA_MAX = 0.0105    # liabilities > 80% make a lender only below this D&A / assets
INS_PREMIUM_SHARE = 0.70   # combined-ratio fallback only when premiums are >= 70% of revenue
INS_PURE_REVENUE = 0.90    # ... and premiums + investment income >= 90% of revenue (2026-12-07)
INS_PURE_CLAIMS = 0.90     # ... and P&C claims >= 90% of all policyholder benefits, if tagged
INS_FALLBACK_TOLERANCE = 0.03   # fallback ratio: underwriting loss only above 103%
INS_CARRIER_SHARE = 0.50     # premiums or benefits >= half of revenue: an insurer, not a broker (2026-12-16)
BDC_EXTRA_LOSS = 0.5          # expected further loss = half the unrealized depreciation
BDC_NAV_FALL = -0.10          # NAV per share down > 10% in 3 years = certainty -10

LENDER_SUBS = {"consumer_finance", "asset_manager_broker", "financial_other"}
DCF_SUBS = {"insurance_broker", "real_estate_operator"}

_CACHE: dict[str, pd.DataFrame] = {}


# ---------------------------------------------------------------- classification

def refine_sub_industry(s: pd.DataFrame) -> pd.Series:
    """Merchant power producers out of `utility` (cyclical DCF), mortgage
    REITs out of `reit` (lenders)."""
    sub = s["sub_industry"].copy()
    assets = col(s, "total_assets").where(col(s, "total_assets") > 0)
    reg = safe_div(col(s, "regulatory_assets").fillna(0) + col(s, "regulatory_liabilities").fillna(0), assets)
    plant = safe_div(col(s, "utility_ppe_net"), assets)
    sub[(sub == "utility") & ~(reg > REGULATED_MIN) & ~(plant > UTILITY_PPE_MIN)] = "utility_merchant"
    re = pd.concat([col(s, "real_estate_net"), col(s, "ppe_net")], axis=1).max(axis=1)
    re_share = safe_div(re, assets)
    lev = safe_div(col(s, "total_liabilities"), assets)
    levered = lev > 0.7
    # 2026-12-06: towers / billboards / timber / gaming REITs carry their
    # property outside the real-estate and PP&E tags (AMT, OUT, WY, VICI were
    # "mortgage REITs"); a property owner depreciates (D&A > 1% of assets) or
    # is modestly levered (liabilities < 60% of assets); a mortgage REIT is
    # neither
    owner_like = (safe_div(col(s, "ttm_depreciation_amortization"), assets) > PROPERTY_DA_MIN) | (lev < 0.6)
    sub[(sub == "reit") & ((re_share <= REIT_REAL_ESTATE_MIN) | (re_share.isna() & levered)) & ~owner_like] = \
        "mortgage_reit"
    # 2026-12-16 control: SIC 6411 ("agents, brokers & service") also holds
    # companies that carry the insurance risk themselves: Equitable (life
    # and annuities, $334B assets, benefits 84% of revenue; valued as a
    # broker its policyholder cash counted as its own), Enact (mortgage
    # insurer), Hagerty, Accelerant. Premiums or benefits >= half of revenue
    # make an insurer: life when policy liabilities are tagged, else P&C.
    rev = col(s, "ttm_revenue").where(col(s, "ttm_revenue") > 0)
    carrier = (safe_div(col(s, "ttm_premiums_earned"), rev) >= INS_CARRIER_SHARE) | \
        (safe_div(col(s, "ttm_benefits_losses_expenses"), rev) >= INS_CARRIER_SHARE)
    broker_carrier = (sub == "insurance_broker") & carrier.fillna(False)
    life = col(s, "policy_liabilities").fillna(0) > 0
    sub[broker_carrier & life] = "insurance_life"
    sub[broker_carrier & ~life] = "insurance_property_casualty"
    # hand-checked exceptions the rules cannot see (config/sector_overrides.csv)
    if "cik" in s:
        ov = _overrides()
        hit = s["cik"].map(ov)
        sub = sub.where(hit.isna(), hit)
    return sub


def _overrides() -> dict:
    if "overrides" not in _CACHE:
        from pathlib import Path
        f = Path(__file__).resolve().parent.parent / "config" / "sector_overrides.csv"
        _CACHE["overrides"] = pd.read_csv(f).set_index("cik")["sub_industry"].to_dict() if f.exists() else {}
    return _CACHE["overrides"]


def _is_exchange(s: pd.DataFrame) -> pd.Series:
    """Exchanges / clearing houses (Yahoo industry "Financial Data & Stock
    Exchanges"): CME, ICE. Brokers with the same SIC (StoneX, Marex) are not."""
    if "exchange" not in _CACHE:
        ok = store.has_table("yahoo_info") and store.has_table("universe")
        if ok:
            y = store.load_table("yahoo_info", columns=["ticker", "industry"])
            u = store.load_table("universe", columns=["ticker", "cik"])
            y = y[y["industry"].eq("Financial Data & Stock Exchanges")].merge(u, on="ticker")
            _CACHE["exchange"] = set(y["cik"])
        else:
            _CACHE["exchange"] = set()
    if "cik" not in s:
        return pd.Series(False, index=s.index)
    return s["cik"].isin(_CACHE["exchange"])


def kind(s: pd.DataFrame) -> pd.Series:
    sub = s["sub_industry"]
    assets = col(s, "total_assets").where(col(s, "total_assets") > 0)
    # 2026-12-06: high liabilities alone make a lender only for a business
    # without real fixed assets (bitcoin miners with convertible debt:
    # D&A > 1.05% of assets) and not for an exchange (its liabilities are
    # members' margin, held for others: CME, ICE)
    da_share = safe_div(col(s, "ttm_depreciation_amortization"), assets)
    exchange = _is_exchange(s)
    lending = (col(s, "deposits").fillna(0) > 0) \
        | ((safe_div(col(s, "total_liabilities"), assets) > LENDER_LIABILITIES) & ~(da_share > LENDER_DA_MAX)
           & ~exchange) \
        | (safe_div(col(s, "loans_net"), assets) > LENDER_LOANS)
    k = pd.Series("", index=s.index, dtype=object)
    k[sub.eq("utility")] = "utility_regulated"
    k[sub.eq("reit")] = "reit_equity"
    k[sub.isin(["bank", "mortgage_reit"])] = "lender"
    k[sub.isin(LENDER_SUBS) & lending] = "lender"
    k[sub.eq("insurance_property_casualty")] = "insurer_pc"
    k[sub.eq("insurance_life")] = "insurer_life"
    k[sub.eq("bdc")] = "bdc"
    return k


def is_financial_kind(k: pd.Series) -> pd.Series:
    """Quality measured as ROE vs the cost of equity (debt is raw material)."""
    return k.isin(["lender", "insurer_pc", "insurer_life", "bdc"])


# ---------------------------------------------------------------- helpers

def _yearly(full: pd.DataFrame, as_of: pd.Timestamp, years: int) -> pd.DataFrame:
    from .owner import yearly
    return yearly(full, as_of, years)


def _by_cik(s: pd.DataFrame, series: pd.Series) -> pd.Series:
    return s["cik"].map(series)


def _common_equity(s: pd.DataFrame) -> pd.Series:
    return col(s, "equity") - col(s, "preferred_stock").fillna(0).clip(lower=0)


def _residual_income(b0: pd.Series, roe: pd.Series, ke: pd.Series, g1: pd.Series, g: float,
                     years: int = 10) -> pd.Series:
    """Equity = B0 + sum (ROE - Ke) x B(t-1) / (1+Ke)^t + terminal, book
    growing at g1 in years 1-5 fading linearly to g in year 10."""
    ke = ke.clip(lower=g + 0.02)
    b, pv = b0.copy(), b0.copy()
    for t in range(1, years + 1):
        pv = pv + (roe - ke) * b / (1 + ke) ** t
        gt = g1 if t <= 5 else g1 + (g - g1) * (t - 5) / (years - 5)
        b = b * (1 + gt)
    return pv + (roe - ke) * b / (ke - g) / (1 + ke) ** years


def _faded_residual_income(b0: pd.Series, roe: pd.Series, ke: pd.Series, moat: pd.Series, g: float,
                           years: int = 10) -> pd.Series:
    """Step 6 for financials: the return above the cost of equity fades in
    10 years to its long-run share by moat score (owner.RONIC_SHARES:
    moat 4-5 keeps 50%, 2-3 keeps 25%, 0-1 nothing); book grows at g."""
    from .owner import RONIC_SHARES
    ke = ke.clip(lower=g + 0.02)
    share = pd.Series(np.select([moat >= 4, moat >= 2], RONIC_SHARES[:2], RONIC_SHARES[2]), index=roe.index)
    roe_long = ke + share * (roe - ke).clip(lower=0) + (roe - ke).clip(upper=0)
    b, pv = b0.copy(), b0.copy()
    for t in range(1, years + 1):
        r_t = roe + (roe_long - roe) * (t - 1) / (years - 1)
        pv = pv + (r_t - ke) * b / (1 + ke) ** t
        b = b * (1 + g)
    return pv + (roe_long - ke) * b / (ke - g) / (1 + ke) ** years


def _finish(s: pd.DataFrame, values: dict[str, pd.Series]) -> dict[str, pd.Series]:
    """Per existing share after dilution; the bad case also carries the
    possible (not accrued) contingent losses (step 5)."""
    dil = 1 + col(s, "dilution_ratio").fillna(0)
    extra = col(s, "bridge_contingent_bad_extra").fillna(0)
    out = {c: v / dil for c, v in values.items()}
    out["low"] = out["low"] - extra / dil
    return out


# ---------------------------------------------------------------- utilities

def utility(s: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, rf: float,
            ke: pd.Series | None = None) -> pd.DataFrame:
    y = _yearly(full, as_of, 6)
    y = y.assign(reg_eq=col(y, "equity") - col(y, "goodwill").fillna(0),
                 plant=pd.concat([col(y, "ppe_net"), col(y, "utility_ppe_net")], axis=1).max(axis=1))
    # v5.3: concession networks are contract / intangible assets, not PP&E
    # (Cemig, Sabesp): there the rate base grows like the total assets
    last_ = y.sort_values("period_end").groupby("cik").tail(1)
    thin = set(last_.loc[last_["plant"].fillna(0) < CONCESSION_PLANT_MAX * col(last_, "total_assets"), "cik"])
    y["plant"] = y["plant"].where(~y["cik"].isin(thin), col(y, "total_assets"))
    y["roe_reg"] = safe_div(col(y, "ttm_net_income"), y["reg_eq"].where(y["reg_eq"] > 0))
    g = y.sort_values(["cik", "period_end"]).groupby("cik")
    roe5 = g["roe_reg"].median()
    first, last = g.head(1).set_index("cik"), g.tail(1).set_index("cik")
    span = (last["period_end"] - first["period_end"]).dt.days / 365.25
    ppe_g = (safe_div(last["plant"], first["plant"].where(first["plant"] > 0)) ** (1 / span) - 1).where(span >= 3)
    loss5 = (y["ttm_net_income"] < 0).groupby(y["cik"]).sum()
    earned = _by_cik(s, roe5)
    # v5.3: a regulator in a riskier country may allow a return that pays for
    # it: the ceiling rises, only for a company that really earned it. The
    # floor stays (Edenor: 3 losses in 5 years, earned 7%)
    extra = col(s, "country_premium_equity").fillna(0)
    allowed = earned.clip(ALLOWED_ROE[0], ALLOWED_ROE[1] + extra)
    g1 = _by_cik(s, ppe_g).clip(*RATE_BASE_GROWTH).fillna(0.0)
    g_long = min(G_TERM_CAP, rf)
    b0 = (_common_equity(s) - col(s, "goodwill").fillna(0))
    ke = s["cost_of_equity"] if ke is None else ke
    ok = (b0 > 0) & allowed.notna()
    vals = {
        "low": _residual_income(b0, allowed - 0.01, ke + 0.01, g1 / 2, g_long),
        "base": _residual_income(b0, allowed, ke, g1, g_long),
        "high": _residual_income(b0, allowed + 0.005, ke - 0.005, g1, g_long),
    }
    vals = _finish(s, vals)
    out = pd.DataFrame({f"sec_{c}": v.where(ok) for c, v in vals.items()})
    out["util_regulated_equity"] = b0
    out["util_roe_earned_5y"] = earned
    out["util_roe_allowed"] = allowed
    out["util_rate_base_growth"] = g1
    out["util_loss_years_5y"] = _by_cik(s, loss5)
    out["sec_earnings_norm"] = allowed * b0
    out["sec_no_value_reason"] = np.where(b0.fillna(0) <= 0, "no_regulated_equity",
                                          np.where(allowed.isna(), "no_roe_history", ""))
    return out


# ---------------------------------------------------------------- REITs

def reit(s: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, rf: float,
         ke: pd.Series | None = None) -> pd.DataFrame:
    def affo(d):
        return col(d, "ttm_net_income") + (1 - REIT_MAINT_SHARE) * col(d, "ttm_depreciation_amortization").fillna(0) \
            - col(d, "ttm_gain_on_sale_real_estate").fillna(0)

    y = _yearly(full, as_of, 10)
    y = y.assign(affo=affo(y), ffo=col(y, "ttm_net_income") + col(y, "ttm_depreciation_amortization").fillna(0)
                 - col(y, "ttm_gain_on_sale_real_estate").fillna(0))
    y["affo_margin"] = safe_div(y["affo"], col(y, "ttm_revenue").where(col(y, "ttm_revenue") > 0))
    recent3 = y[y["period_end"] > as_of - pd.DateOffset(years=3)]
    margin3 = recent3.groupby("cik")["affo_margin"].median()
    years = y.groupby("cik")["period_end"].count()
    recent5 = y[y["period_end"] > as_of - pd.DateOffset(years=5)]
    ffo_neg = (recent5["ffo"] < 0).groupby(recent5["cik"]).sum()
    rev = col(s, "ttm_revenue")
    affo_now = affo(s)
    m3 = _by_cik(s, margin3)
    affo0 = (m3 * rev).where(_by_cik(s, years) > 5, affo_now).fillna(affo_now)
    ke = s["cost_of_equity"] if ke is None else ke
    g_long = min(REIT_G_LONG, rf)
    g1 = col(s, "revenue_cagr_3y").clip(*REIT_GROWTH).fillna(0.0)
    undepreciated = col(s, "equity") + col(s, "real_estate_accumulated_depreciation").fillna(0)
    r_new = safe_div(affo0, undepreciated.where(undepreciated > 0)).clip(upper=0.20)

    def value(a0, g_start, k):
        k = k.clip(lower=g_long + 0.02)
        r = pd.concat([k, r_new], axis=1).max(axis=1)
        # shrinking (g < 0) releases no capital: no negative investment
        # (same as the general DCF, which charges only rises)
        pv, a = 0.0, a0.copy()
        for t in range(1, 11):
            gt = g_start if t <= 5 else g_start + (g_long - g_start) * (t - 5) / 5
            a = a * (1 + gt)
            pv = pv + a * (1 - gt.clip(lower=0) / r) / (1 + k) ** t
        a11 = a * (1 + g_long)
        return pv + a11 * (1 - g_long / r) / (k - g_long) / (1 + k) ** 10

    share = col(s, "minority_profit_share").fillna(0).clip(0, 0.9)
    pref = col(s, "preferred_stock").fillna(0).clip(lower=0)
    vals = {
        "low": value(affo0 * 0.9, g1.where(g1 <= 0, g1 / 2), ke + 0.01),
        "base": value(affo0, g1, ke),
        "high": value(affo0, g1 + 0.01, ke - 0.005),
    }
    vals = {c: v * (1 - share) - pref for c, v in vals.items()}
    vals = _finish(s, vals)
    ok = affo0 > 0
    out = pd.DataFrame({f"sec_{c}": v.where(ok) for c, v in vals.items()})
    out["reit_affo"] = affo_now
    out["reit_affo_norm"] = affo0
    out["reit_return_new"] = r_new
    # decision A: NAV only as a check
    cap = rf + NAV_SPREAD
    nav = safe_div(col(s, "ebitda"), pd.Series(cap, index=s.index)) - col(s, "total_debt").fillna(0) \
        + col(s, "cash_and_investments").fillna(0) - pref
    out["reit_nav"] = nav.where(col(s, "ebitda") > 0)
    out["reit_nav_vs_value"] = safe_div(out["reit_nav"], out["sec_base"].where(out["sec_base"] > 0)) - 1
    gross = col(s, "real_estate_net") + col(s, "real_estate_accumulated_depreciation").fillna(0)
    out["reit_yield_on_gross"] = safe_div(col(s, "ebitda"), gross.where(gross > 0))
    out["reit_ffo_negative_years_5y"] = _by_cik(s, ffo_neg)
    out["sec_earnings_norm"] = affo0
    out["sec_no_value_reason"] = np.where(affo0.fillna(-1) <= 0, "no_positive_affo", "")
    return out


# ---------------------------------------------------------------- lenders (banks)

BANK_ABBREV = {"BCORP": "BANCORP", "BANCORPORATION": "BANCORP", "BANCSHARES": "BANCSHARES", "FINL": "FINANCIAL",
               "SVCS": "SERVICES", "SVC": "SERVICE", "SVS": "SERVICES", "NATL": "NATIONAL", "GRP": "GROUP",
               "BKG": "BANKING", "BK": "BANK", "CMNTY": "COMMUNITY", "FED": "FEDERAL", "SVGS": "SAVINGS",
               "TR": "TRUST", "AMER": "AMERICA", "BUS": "BUSINESS", "MHC": "", "INTRST": "INTERSTATE",
               "FLORIDA": "FL", "NEW YORK": "NY", "CALIFORNIA": "CA", "TEXAS": "TX", "PENNSYLVANIA": "PA"}
BANK_NOISE = {"INC", "CORP", "CORPORATION", "CO", "COMPANY", "THE", "HOLDINGS", "HOLDING", "HLDGS", "HLDG", "GROUP",
              "LTD", "NA", "N", "A", "NATIONAL", "ASSOCIATION", "DE", "OF", "AND", "NEW", "SSB", "FSB"}
FDIC_ASSET_RATIO = (0.3, 1.15)   # bank subsidiaries' assets / the company's total assets
# words that say "a bank" rather than which bank: a third matching pass on
# the rest ("AMALGAMATED FINANCIAL" = "AMALGAMATED BANK"; size check still applies)
BANK_GENERIC = {"BANCORP", "BANCSHARES", "BANKSHARES", "FINANCIAL", "SERVICES", "BANK", "BANKING", "INVESTMENTS",
                "BANCORPORATION", "BANC"}


# hand-checked: the bank's name shares nothing with the company's (2026-12-07)
FDIC_ALIASES = {"SLM": ["SALLIE MAE BANK"], "BREAD FINANCIAL": ["COMENITY BANK", "COMENITY CAPITAL BANK"],
                "HILLTOP": ["PLAINSCAPITAL BANK"]}


def core_key(key: str) -> str:
    return " ".join(w for w in key.split() if w not in BANK_GENERIC)


def bank_key(name: str) -> str:
    """Name key that survives FDIC abbreviations ("FIFTH THIRD BCORP", "PNC FINL
    SERVICES GROUP INC", "CHARLES SCHWAB CORP THE") and SEC's "SCHWAB CHARLES
    CORP": abbreviations expanded, noise words dropped, words sorted."""
    import re
    n = re.sub(r"/[A-Z .]+/?", " ", str(name).upper())
    n = re.sub(r"\\\s*[A-Z]{2}\s*$", " ", n)   # SEC state suffix "California BanCorp \ CA"
    n = n.replace("U S ", "US ").replace("U.S.", "US").replace("N.A.", " ").replace("&", " ")
    n = re.sub(r"\s+", " ", n)
    n = re.sub(r"\b(?:[A-Z] )+[A-Z]\b", lambda m: m.group(0).replace(" ", ""), n)   # "F N B" -> "FNB"
    words = [BANK_ABBREV.get(w, w) for w in re.findall(r"[A-Z0-9]+", n)]
    return " ".join(sorted(w for w in words if w and w not in BANK_NOISE))


def _fdic_excess(s: pd.DataFrame, as_of: pd.Timestamp) -> pd.Series:
    """Tier 1 capital above 10.5% of risk-weighted assets, summed over the
    company's US bank subsidiaries (FDIC call reports, public 45 days after
    the quarter). Tier 1 = leverage ratio x assets; RWA = Tier 1 / CET1
    ratio (CET1 ~ Tier 1 for most banks).
    Matching (2026-12-06): holding-company name, else bank name, by
    `bank_key`, per holding company (rssdhcr); the banks' assets must be
    30-115% of the company's total assets, and exactly one holding company
    of that name may fit (three "First Bancorp"s of different sizes are
    told apart; foreign groups with a small US bank get none)."""
    if not store.has_table("fdic_financials"):
        return pd.Series(np.nan, index=s.index)
    if "fdic" not in _CACHE:
        f = store.load_table("fdic_financials", columns=["namefull", "namehcr", "rssdhcr", "cert", "repdte", "asset",
                                                          "rbc1aaj", "idt1cer"])
        f["key_bank"] = f["namefull"].map(bank_key)
        f["key_hc"] = f["namehcr"].fillna("").map(bank_key)
        f["key_bank_core"] = f["key_bank"].map(core_key)
        f["key_hc_core"] = f["key_hc"].map(core_key)
        f["t1"] = f["rbc1aaj"] / 100 * f["asset"] * 1e3
        f["rwa"] = safe_div(f["t1"], f["idt1cer"].where(f["idt1cer"] > 0) / 100)
        f["assets_usd"] = f["asset"] * 1e3
        # 2026-12-07: small banks under the community bank leverage ratio
        # (CBLR) report no risk-based ratio (CET1 = 0): RWA = assets x the
        # median RWA / assets of reporting banks under $10B that quarter
        small = f["rwa"].notna() & (f["assets_usd"] < 10e9)
        dens = safe_div(f["rwa"], f["assets_usd"]).where(small).groupby(f["repdte"]).transform("median")
        f["rwa_estimated"] = f["rwa"].isna() & f["t1"].notna()
        f["rwa"] = f["rwa"].fillna(f["assets_usd"] * dens)
        hc_id = pd.to_numeric(f["rssdhcr"], errors="coerce")
        f["owner"] = hc_id.where(hc_id > 0, -pd.to_numeric(f["cert"], errors="coerce"))
        _CACHE["fdic"] = f
    f = _CACHE["fdic"]
    f = f[f["repdte"] + pd.Timedelta(days=45) <= as_of]
    f = f[f["repdte"] == f["repdte"].max()] if len(f) else f
    out = pd.Series(np.nan, index=s.index)
    if f.empty:
        return out
    cols = ["t1", "rwa", "assets_usd"]
    by_hc = f[f["key_hc"] != ""].groupby(["key_hc", "owner"])[cols].sum(min_count=1)
    by_bank = f.groupby(["key_bank", "owner"])[cols].sum(min_count=1)
    by_core = pd.concat([f[f["key_hc_core"] != ""].groupby(["key_hc_core", "owner"])[cols].sum(min_count=1),
                         f[f["key_bank_core"] != ""].groupby(["key_bank_core", "owner"])[cols].sum(min_count=1)])
    by_core = by_core[~by_core.index.duplicated()]
    keys = s["name"].fillna("").map(bank_key)
    assets = col(s, "total_assets")
    lo, hi = FDIC_ASSET_RATIO
    for idx, key in keys.items():
        if not key or not (assets[idx] > 0):
            continue
        row = None
        if key in FDIC_ALIASES:
            hit = f[f["namefull"].isin(FDIC_ALIASES[key])]
            if len(hit) and lo <= hit["assets_usd"].sum() / assets[idx] <= hi:
                row = hit[cols].sum(min_count=1)
        for table, k in () if row is not None else ((by_hc, key), (by_bank, key), (by_core, core_key(key))):
            if not k or k not in table.index.get_level_values(0):
                continue
            cand = table.loc[k]
            ratio = cand["assets_usd"] / assets[idx]
            fit = cand[(ratio >= lo) & (ratio <= hi)]
            if len(fit) > 1:             # several of that name: the one close in size, if only one is
                fit = fit[(ratio[fit.index] >= 0.85) & (ratio[fit.index] <= 1.1)]
            if len(fit) == 1:            # exactly one owner of that name fits the size
                row = fit.iloc[0]
                break
        if row is None or pd.isna(row["t1"]) or pd.isna(row["rwa"]):
            continue
        out[idx] = max(0.0, row["t1"] - CET1_TARGET * row["rwa"])
    return out


def bank_moat(s: pd.DataFrame, y: pd.DataFrame, ke: pd.Series, loss_rate: pd.Series) -> pd.Series:
    """Moat score 0-5 for lenders (2026-12-06; the ROIC-based score means
    little for banks). One point each: ROE above today's cost of equity in
    >= 80% of the years since 2009 (>= 5 years); ROE steady (standard
    deviation < 4 pts); cheap deposits (3-y median cost of deposits in the
    cheapest third of lenders); low costs (3-y median efficiency ratio =
    non-interest expense / (net interest + non-interest income) in the best
    third); through-the-cycle loss rate at or below the lenders' median.
    Missing data = no point."""
    eq_y = col(y, "equity").where(col(y, "equity") > 0)
    y = y.assign(roe_y=safe_div(col(y, "ttm_net_income"), eq_y),
                 dep_cost=safe_div(col(y, "ttm_bank_interest_expense_deposits"),
                                   col(y, "deposits").where(col(y, "deposits") > 0)),
                 eff=safe_div(col(y, "ttm_noninterest_expense"),
                              (col(y, "ttm_net_interest_income") + col(y, "ttm_noninterest_income").fillna(0))
                              .where(lambda v: v > 0)))
    g = y.groupby("cik")
    n = g["roe_y"].count()
    ke_c = pd.Series(ke.values, index=s["cik"].values).groupby(level=0).first()
    above = y.assign(k=y["cik"].map(ke_c)).pipe(lambda d: (d["roe_y"] > d["k"]).where(d["roe_y"].notna()))
    share_above = above.groupby(y["cik"]).mean().where(n >= LOSS_RATE_YEARS)
    sd = g["roe_y"].std().where(n >= LOSS_RATE_YEARS)
    last3 = y[y["period_end"] > y["cik"].map(g["period_end"].max()) - pd.DateOffset(years=3)].groupby("cik")
    dep, eff = _by_cik(s, last3["dep_cost"].median()), _by_cik(s, last3["eff"].median())
    pts = (_by_cik(s, share_above) >= 0.8).astype(int) + (_by_cik(s, sd) < 0.04).astype(int)
    pts += (dep <= dep.quantile(1 / 3)).astype(int) + (eff <= eff.quantile(1 / 3)).astype(int)
    pts += (loss_rate <= loss_rate.median()).astype(int)
    return pts


def lender(s: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, rf: float,
           ke: pd.Series | None = None) -> pd.DataFrame:
    y = _yearly(full, as_of, 20)
    y = y[y["period_end"] >= pd.Timestamp("2009-01-01")]
    y = y.assign(loss_rate=safe_div(col(y, "ttm_provision_credit_losses"),
                                    col(y, "loans_net").where(col(y, "loans_net") > 0)))
    g = y.groupby("cik")["loss_rate"]
    lr = g.mean().where(g.count() >= LOSS_RATE_YEARS).clip(0, 0.10)
    loss_rate = _by_cik(s, lr)
    loans = col(s, "loans_net")
    prov = col(s, "ttm_provision_credit_losses")
    ni = col(s, "ttm_net_income")
    adj = ((prov - loss_rate * loans) * (1 - TAX)).where(loss_rate.notna() & loans.notna() & prov.notna(), 0.0)
    ni_norm = ni + adj
    eq = _common_equity(s)
    excess = _fdic_excess(s, as_of).clip(upper=EXCESS_CAPITAL_CAP * eq.clip(lower=0)).fillna(0)
    req = (eq - excess).where(eq > 0)
    roe = safe_div(ni_norm - excess * rf * (1 - TAX), req)
    # without a loss history (or no loans: brokers): 3-year median ROE
    roe = roe.where(loss_rate.notna())
    roe = roe.fillna(col(s, "roe_3y").fillna(col(s, "roe"))).clip(*ROE_CLIP)
    roe_bad = safe_div(ni_norm - (LOSS_BAD - 1) * (loss_rate * loans).fillna(0) * (1 - TAX)
                       - excess * rf * (1 - TAX), req).clip(*ROE_CLIP)
    roe_bad = roe_bad.where(loss_rate.notna(), roe * 0.85)
    g_long = min(G_TERM_CAP, rf)
    ke = s["cost_of_equity"] if ke is None else ke

    moat = bank_moat(s, y, ke, loss_rate)

    def value(r, k):
        return excess + _faded_residual_income(req, r, k, moat, g_long)

    vals = _finish(s, {"low": value(roe_bad, ke + 0.01), "base": value(roe, ke), "high": value(roe, ke - 0.005)})
    ok = req > 0
    out = pd.DataFrame({f"sec_{c}": v.where(ok) for c, v in vals.items()})
    out["bank_loss_rate_cycle"] = loss_rate
    out["bank_moat_score"] = moat
    out["bank_excess_capital"] = excess.where(excess > 0)
    out["bank_roe_norm"] = roe
    out["sec_earnings_norm"] = ni_norm
    out["sec_no_value_reason"] = np.where(~(req > 0), "no_positive_equity", "")
    return out


# ---------------------------------------------------------------- insurers

def insurer(s: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, rf: float,
            ke: pd.Series | None = None) -> pd.DataFrame:
    y = _yearly(full, as_of, 6)
    prem = col(y, "ttm_premiums_earned").where(col(y, "ttm_premiums_earned") > 0)
    claims = col(y, "ttm_claims_pc").fillna(col(y, "ttm_claims_incurred"))
    combined = safe_div(claims + col(y, "ttm_dac_amortization") + col(y, "ttm_other_underwriting_expense"), prem)
    # fallback (2026-12-06): total benefits, losses and expenses less interest,
    # over premiums, when premiums are >= 70% of revenue (P&C only: the
    # expenses then hold little else; corporate costs make it a bit high)
    # 2026-12-07 (research: the combined ratio is a P&C UNDERWRITING ratio -
    # losses + loss-adjustment + acquisition + underwriting expenses over
    # earned premiums; interest, holding-company costs and non-P&C lines are
    # outside it). Checked against reported ratios: total expenses overstate
    # it badly for mixed insurers (CNA 124% vs ~94% reported: long-term care;
    # Horace Mann: life / annuities; Assurant, White Mountains: fee
    # businesses). The fallback is used only for "pure" P&C insurers:
    # premiums + investment income >= 90% of revenue (no large fee
    # business) and, where both are tagged, P&C claims (reserve roll-forward)
    # >= 90% of all policyholder benefits (no large life / health book).
    pc_y = y["cik"].isin(s.loc[s["sub_industry"].eq("insurance_property_casualty"), "cik"])
    rev_y = col(y, "ttm_revenue")
    mostly_prem = safe_div(prem, rev_y) >= INS_PREMIUM_SHARE
    core_rev = safe_div(prem + col(y, "ttm_net_investment_income").fillna(0), rev_y) >= INS_PURE_REVENUE
    pc_claims = safe_div(col(y, "ttm_claims_pc"), col(y, "ttm_claims_incurred"))
    pure_claims = pc_claims.isna() | (pc_claims >= INS_PURE_CLAIMS)
    total_exp = col(y, "ttm_benefits_losses_expenses") - col(y, "ttm_interest_expense").fillna(0)
    fallback = combined.isna()
    combined = combined.fillna(safe_div(total_exp, prem).where(pc_y & mostly_prem & core_rev & pure_claims))
    fallback = fallback & combined.notna()
    y = y.assign(loss_ratio=safe_div(claims, prem), combined=combined, cr_fallback=fallback,
                 adverse=col(y, "ttm_claims_prior_years") > 0)
    recent = y[y["period_end"] > as_of - pd.DateOffset(years=5)]
    g = recent.groupby("cik")
    lr5 = g["loss_ratio"].mean().where(g["loss_ratio"].count() >= 3)
    cr5 = g["combined"].mean().where(g["combined"].count() >= 3)
    cr5_fb = g["cr_fallback"].any()
    last3 = y[y["period_end"] > as_of - pd.DateOffset(years=3)]
    adverse = last3.groupby("cik")["adverse"].sum()
    float_ = col(s, "claims_reserve")
    prem_s = col(s, "ttm_premiums_earned").where(col(s, "ttm_premiums_earned") > 0)
    lr_now = safe_div(col(s, "ttm_claims_pc").fillna(col(s, "ttm_claims_incurred")), prem_s)
    pc = s["sub_industry"].eq("insurance_property_casualty")
    adj = (-(lr_now - _by_cik(s, lr5)) * prem_s * (1 - TAX)).where(pc & _by_cik(s, lr5).notna() & lr_now.notna(), 0.0)
    ni_norm = col(s, "ttm_net_income") + adj
    eq = _common_equity(s)
    roe = safe_div(ni_norm, eq.where(eq > 0))
    roe = roe.where(pc & (adj != 0), col(s, "roe_3y").fillna(col(s, "roe"))).clip(*ROE_CLIP)
    g_long = min(G_TERM_CAP, rf)
    ke = s["cost_of_equity"] if ke is None else ke

    moat = col(s, "moat_score").fillna(0)

    def value(r, k):
        return _faded_residual_income(eq, r, k, moat, g_long)

    vals = _finish(s, {"low": value(roe * 0.85, ke + 0.01), "base": value(roe, ke), "high": value(roe, ke - 0.005)})
    ok = eq > 0
    out = pd.DataFrame({f"sec_{c}": v.where(ok) for c, v in vals.items()})
    cr = _by_cik(s, cr5)
    out["ins_loss_ratio_5y"] = _by_cik(s, lr5)
    out["ins_combined_ratio_5y"] = cr
    out["ins_combined_ratio_fallback"] = _by_cik(s, cr5_fb).fillna(False).astype(bool) & cr.notna()
    out["ins_adverse_development_years"] = _by_cik(s, adverse)
    out["ins_roe_norm"] = roe
    # Buffett: cost of float = underwriting loss / float (negative = paid to hold it)
    uw_loss = ((cr - 1) * prem_s)
    out["ins_cost_of_float"] = safe_div(uw_loss, float_.where(float_ > 0))
    out["sec_earnings_norm"] = ni_norm
    out["sec_no_value_reason"] = np.where(~(eq > 0), "no_positive_equity", "")
    return out


# ---------------------------------------------------------------- BDCs

def bdc(s: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, rf: float,
        ke: pd.Series | None = None) -> pd.DataFrame:
    nav = _common_equity(s)
    fv, cost = col(s, "investments_fair_value"), col(s, "investments_cost")
    h = (BDC_EXTRA_LOSS * (1 - safe_div(fv, cost.where(cost > 0))).clip(lower=0)).fillna(0)
    vals = _finish(s, {"low": nav * (1 - 2 * h - 0.05), "base": nav * (1 - h), "high": nav})
    y = _yearly(full, as_of, 4).sort_values(["cik", "period_end"]).copy()
    y["navps"] = col(y, "nav_per_share").fillna(safe_div(col(y, "equity"), col(y, "ttm_shares_diluted_avg")))
    g = y.groupby("cik")["navps"]
    change = safe_div(g.last(), g.first().where(g.first() > 0)) - 1
    ok = nav > 0
    out = pd.DataFrame({f"sec_{c}": v.where(ok) for c, v in vals.items()})
    out["bdc_fv_to_cost"] = safe_div(fv, cost.where(cost > 0))
    out["bdc_nav_change_3y"] = _by_cik(s, change.where(g.count() >= 3))
    out["sec_earnings_norm"] = col(s, "ttm_net_income")
    out["sec_no_value_reason"] = np.where(~ok, "no_positive_nav", "")
    return out


# ---------------------------------------------------------------- run

MODELS = {"utility_regulated": ("utility_rate_base", utility), "reit_equity": ("reit_affo", reit),
          "lender": ("bank_excess_return", lender), "insurer_pc": ("insurer_excess_return", insurer),
          "insurer_life": ("insurer_excess_return", insurer), "bdc": ("bdc_nav", bdc)}


def run(s: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, rf: float,
        ke: pd.Series | None = None) -> pd.DataFrame:
    """Sector values for every row whose sector_kind has a model; `ke`
    overrides the cost of equity (expected-return solver)."""
    k = col(s, "sector_kind").fillna("") if "sector_kind" in s else kind(s)
    parts = []
    for kd, (name, fn) in MODELS.items():
        rows = s[k == kd]
        if rows.empty:
            continue
        o = fn(rows, full, as_of, rf, None if ke is None else ke.reindex(rows.index))
        o["sector_model"] = name
        parts.append(o)
    if not parts:
        return pd.DataFrame({"sector_model": "", "sec_low": np.nan, "sec_base": np.nan, "sec_high": np.nan},
                            index=s.index)
    out = pd.concat(parts).reindex(s.index)
    out["sector_model"] = out["sector_model"].fillna("")
    return out


def certainty_deductions(s: pd.DataFrame) -> pd.DataFrame:
    """Method v4.1: underwriting losses -10, adverse reserve development in
    2 of the last 3 years -5, BDC NAV per share down > 10% in 3 years -10."""
    d = pd.DataFrame(index=s.index)
    # the fallback ratio (total expenses) holds holding-company costs,
    # typically 1-3 points of premiums: a loss only above 103% (2026-12-07)
    fb = col(s, "ins_combined_ratio_fallback").fillna(False).astype(bool)
    limit = np.where(fb, 1.0 + INS_FALLBACK_TOLERANCE, 1.0)
    d["underwriting_loss"] = np.where(col(s, "ins_combined_ratio_5y") > limit, 10, 0)
    d["adverse_reserve_development"] = np.where(col(s, "ins_adverse_development_years") >= 2, 5, 0)
    d["bdc_nav_falling"] = np.where(col(s, "bdc_nav_change_3y") < BDC_NAV_FALL, 10, 0)
    return d
