"""Checks on the value (docs/valuation_method.md step 8, build part 7.5).
None of them enters the value; they are shown next to it and some lower
the certainty score:

  asset value      Greenwald: reproduction cost ~ tangible equity. Value above
                   it = the franchise. Moat 0-1 and > 50% of the value above
                   the assets -> warning "growth_suspect".
  EPV              earning power: normalized owner earnings (no growth) /
                   WACC, through the same bridge. DCF > 3x EPV -> warning
                   "dcf_far_above_epv" (lowers certainty).
  peers            peer multiples (rel_base) vs the value: gap > 50% flagged.
  own history      the multiple that fits the life stage (P/E in stages 4-5,
                   EV/EBITDA in stage 3) vs the company's own 10-year median
                   +- 1 standard deviation (monthly, backtest panel): cheap /
                   expensive vs itself. Caveat: past multiples carry past
                   rates and growth.
  reverse DCF      the growth (years 1-2, fading to the long-run rate, with
                   the method's margins) and, separately, the normalized
                   margin (with the method's growth) that the price implies.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import store
from .metrics import col, safe_div

_PANEL: dict[str, pd.DataFrame] = {}


def _panel() -> pd.DataFrame:
    if "v" not in _PANEL:
        _PANEL["v"] = store.load_table("bt_market_panel", columns=["as_of", "cik", "earnings_yield", "ev_ebitda"]) \
            if store.has_table("bt_market_panel") else pd.DataFrame()
    return _PANEL["v"]


def asset_and_epv(s: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=s.index)
    asset = col(s, "tangible_equity")
    value = s["fair_value_base"]
    out["asset_value"] = asset
    out["franchise_share"] = safe_div(value - asset.clip(lower=0), value.where(value > 0))
    out["growth_suspect"] = (col(s, "moat_score") <= 1) & (out["franchise_share"] > 0.5)
    rev = col(s, "ttm_revenue")
    oe = rev * col(s, "dcf_margin_norm") * (1 - col(s, "tax_norm").fillna(0.21)) \
        - col(s, "maint_gap_ratio").fillna(0) * rev
    epv = (safe_div(oe, s["wacc"]) - col(s, "bridge_net_claims").fillna(0)) / (1 + col(s, "dilution_ratio").fillna(0))
    out["epv_equity"] = epv.where(oe > 0)
    out["dcf_to_epv"] = safe_div(col(s, "dcf_base"), out["epv_equity"].where(out["epv_equity"] > 0))
    # only where the DCF is the value (sector models have their own logic)
    out["dcf_far_above_epv"] = (out["dcf_to_epv"] > 3) & col(s, "model").eq("dcf")
    out["peers_disagree"] = col(s, "check_peers_vs_value").abs() > 0.5
    return out


def own_history(s: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    out = pd.DataFrame(index=s.index)
    v = _panel()
    if v.empty:
        return out
    v = v[(v["as_of"] < as_of) & (v["as_of"] >= as_of - pd.DateOffset(years=10))]
    pe = (1 / v["earnings_yield"]).where(v["earnings_yield"] > 0)
    pe = pe.where(pe < 200)
    ev = v["ev_ebitda"].where((v["ev_ebitda"] > 0) & (v["ev_ebitda"] < 200))
    g = pd.DataFrame({"cik": v["cik"], "pe": pe, "ev": ev}).groupby("cik")
    stats = pd.DataFrame({"pe_med": g["pe"].median(), "pe_sd": g["pe"].std(), "pe_n": g["pe"].count(),
                          "ev_med": g["ev"].median(), "ev_sd": g["ev"].std(), "ev_n": g["ev"].count()})
    st = s[["cik"]].join(stats, on="cik").set_index(s.index)
    pe_now = safe_div(s["market_cap"], col(s, "ttm_net_income").where(col(s, "ttm_net_income") > 0))
    ev_now = col(s, "ev_ebitda")
    stage = col(s, "life_stage")
    use_ev = stage.eq(3)
    now = ev_now.where(use_ev, pe_now)
    med = st["ev_med"].where(use_ev, st["pe_med"])
    sd = st["ev_sd"].where(use_ev, st["pe_sd"])
    n = st["ev_n"].where(use_ev, st["pe_n"])
    ok = (n >= 36) & stage.isin([3, 4, 5]) & now.notna()
    z = safe_div(now - med, sd.where(sd > 0)).where(ok)
    out["own_multiple"] = np.where(use_ev, "ev_ebitda", "pe")
    out["own_multiple_now"] = now.where(ok)
    out["own_multiple_median_10y"] = med.where(ok)
    out["own_history_z"] = z
    out["own_history"] = np.select([z < -1, z > 1, z.notna()], ["cheap_vs_own_history", "expensive_vs_own_history",
                                                                 "inside_own_range"], "")
    return out


def _solve(fn, target: pd.Series, lo: float, hi: float, steps: int = 30) -> pd.Series:
    """Vectorized bisection for an increasing fn: fn(x) = target. Returns
    the solution (NaN outside the range) and a note."""
    lo_s = pd.Series(lo, index=target.index, dtype=float)
    hi_s = pd.Series(hi, index=target.index, dtype=float)
    f_lo, f_hi = fn(lo_s), fn(hi_s)
    inside = (f_lo <= target) & (f_hi >= target)
    for _ in range(steps):
        mid = (lo_s + hi_s) / 2
        f_mid = fn(mid)
        up = f_mid < target
        lo_s = lo_s.where(~up, mid)
        hi_s = hi_s.where(up, mid)
    res = ((lo_s + hi_s) / 2).where(inside)
    label = pd.Series(np.select([f_hi < target, f_lo > target], ["above_range", "below_range"], ""),
                      index=target.index).where(f_hi.notna() & f_lo.notna(), "no_value")
    return res, label


def reverse_dcf(s: pd.DataFrame, rf: float, cyclical: set) -> pd.DataFrame:
    from . import owner
    out = pd.DataFrame(index=s.index)
    d = s[s["model"].eq("dcf") & s["dcf_base"].notna() & (s["market_cap"] > 0)]
    if d.empty:
        return out
    target = d["market_cap"]

    def by_growth(g):
        return owner.dcf(d, rf, cyclical=cyclical, g0_override=g)["dcf_base"]

    def by_margin(m):
        return owner.dcf(d, rf, cyclical=cyclical, m_override=m)["dcf_base"]

    g, g_lab = _solve(by_growth, target, -0.10, 0.40)
    m, m_lab = _solve(by_margin, target, 0.005, 0.90)
    # "above_range": even 40% growth / 90% margins do not reach the price;
    # "below_range": the price is below the value even at -10% / 0.5%
    out["implied_growth"] = g.reindex(s.index)
    out["implied_growth_note"] = g_lab.reindex(s.index)
    out["implied_margin"] = m.reindex(s.index)
    out["implied_margin_note"] = m_lab.reindex(s.index)
    return out


BUFFETT10_MULTIPLE = 15       # v4.1 information: conservative exit multiple
BUFFETT10_GROWTH = (0.0, 0.10)


def expected_return(s: pd.DataFrame, rf: float, cyclical: set, full: pd.DataFrame | None,
                    as_of: pd.Timestamp) -> pd.DataFrame:
    """Method v4.1 step 10 (information): the discount rate at which the
    base value equals today's price = the yearly return a buyer can expect
    if the base case comes true. DCF: the WACC solved, turned into a return
    on equity with the same debt / equity weights as the WACC; sector
    models: the cost of equity solved."""
    from . import owner, sector_models
    out = pd.DataFrame(index=s.index)
    out["expected_return"] = np.nan
    out["expected_return_note"] = ""
    mcap = s["market_cap"]
    d = s[s["model"].eq("dcf") & s["dcf_base"].notna() & (mcap > 0)
          & ~col(s, "captive_adjusted").fillna(False).astype(bool)]
    if len(d):
        def by_wacc(x):   # increasing in x = -WACC
            return owner.dcf(d.assign(wacc=-x), rf, cyclical=cyclical)["dcf_base"]
        w, lab = _solve(by_wacc, d["market_cap"], -0.30, -0.03, steps=25)
        out.loc[d.index, "expected_return_note"] = lab.replace({"above_range": "return_below_range", "below_range": "return_above_range"})
        w = -w
        debt = d["total_debt"].fillna(0).clip(lower=0)
        wd = safe_div(debt, debt + d["market_cap"]).fillna(0)
        re = safe_div(w - wd * d["cost_of_debt_pretax"] * (1 - 0.21), 1 - wd)
        out.loc[d.index, "expected_return"] = re
    sec = s[col(s, "sector_model").fillna("").astype(str).ne("") & col(s, "sec_base").notna() & (mcap > 0)]
    if len(sec) and full is not None:
        def by_ke(x):
            return sector_models.run(sec, full, as_of, rf, ke=-x)["sec_base"]
        k, lab = _solve(by_ke, sec["market_cap"], -0.30, -0.02, steps=20)
        out.loc[sec.index, "expected_return_note"] = lab.replace({"above_range": "return_below_range", "below_range": "return_above_range"})
        out.loc[sec.index, "expected_return"] = -k
    # note "return_below_range": even the lowest rate tried (3% WACC / Ke
    # floor g + 2%) leaves the value under the price; "return_above_range": > 30% a year.
    # Outside -50% .. +100% the solve says more about the debt weights than the business
    out["expected_return"] = out["expected_return"].where(out["expected_return"].between(-0.5, 1.0))
    out["expected_return_vs_10y"] = out["expected_return"] - rf
    return out


def buffett_10y(s: pd.DataFrame, full: pd.DataFrame | None, as_of: pd.Timestamp) -> pd.DataFrame:
    """Method v4.1 step 10 (information): normalized owner earnings (after
    interest) grown 10 years at the 10-year profit growth (0-10%), x 15,
    plus the 10 years' earnings; yearly return vs today's price."""
    out = pd.DataFrame(index=s.index)
    rev = col(s, "ttm_revenue")
    tax = col(s, "tax_norm").fillna(0.21)
    oe = rev * col(s, "dcf_margin_norm") * (1 - tax) - col(s, "maint_gap_ratio").fillna(0) * rev \
        - col(s, "ttm_interest_expense").abs().fillna(0) * (1 - tax)
    sector = col(s, "sector_model").fillna("").astype(str).ne("")
    e0 = oe.where(~sector, col(s, "sec_earnings_norm"))
    g = pd.Series(0.0, index=s.index)
    if full is not None:
        from .owner import yearly
        y = yearly(full, as_of, 11).sort_values(["cik", "period_end"])
        gy = y.groupby("cik")
        first, last = gy.head(1).set_index("cik"), gy.tail(1).set_index("cik")
        span = (last["period_end"] - first["period_end"]).dt.days / 365.25
        a, b = last["ttm_net_income"], first["ttm_net_income"]
        cagr = (safe_div(a, b) ** (1 / span) - 1).where((a > 0) & (b > 0) & (span >= 5))
        g = s["cik"].map(cagr).clip(*BUFFETT10_GROWTH).fillna(0.0)
    e10 = e0 * (1 + g) ** 10
    total = sum(e0 * (1 + g) ** t for t in range(1, 11)) + e10 * BUFFETT10_MULTIPLE
    ok = (e0 > 0) & (s["market_cap"] > 0)
    out["buffett10_growth"] = g.where(ok)
    out["buffett10_value_in_10y"] = total.where(ok)
    out["buffett10_return"] = (safe_div(total, s["market_cap"]) ** 0.1 - 1).where(ok)
    return out


def run(s: pd.DataFrame, as_of: pd.Timestamp, rf: float, cyclical: set, reverse: bool = True,
        full: pd.DataFrame | None = None) -> pd.DataFrame:
    parts = [asset_and_epv(s), own_history(s, as_of)]
    if reverse:
        parts.append(reverse_dcf(s, rf, cyclical))
        parts.append(expected_return(s, rf, cyclical, full, as_of))
        parts.append(buffett_10y(s, full, as_of))
    return pd.concat(parts, axis=1)
