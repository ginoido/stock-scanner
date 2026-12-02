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
    out["dcf_far_above_epv"] = out["dcf_to_epv"] > 3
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


def run(s: pd.DataFrame, as_of: pd.Timestamp, rf: float, cyclical: set, reverse: bool = True) -> pd.DataFrame:
    parts = [asset_and_epv(s), own_history(s, as_of)]
    if reverse:
        parts.append(reverse_dcf(s, rf, cyclical))
    return pd.concat(parts, axis=1)
