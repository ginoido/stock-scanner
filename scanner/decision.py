"""Scenarios, certainty score and decision (docs/valuation_method.md steps
8-9; build order part 7.4).

Scenario weights (step 8): bad 25%, base 50%, good 25%. Cyclicals add a
recession case (10%, taken from the base); a company that fails the
stress test adds "raise or fail" (10% / 20% / 30% by Altman Z'', taken
from the base; value = half the base value after a 50% dilutive raise,
or 0 when Z'' is in the distress zone).
weighted value = sum(probability x value); width = (good - bad) / base.

Certainty score 0-100 (step 9): 100 minus the deductions of the method's
table; grade A >= 75, B 55-74, C 35-54, D < 35.

Decision table (step 9):
  grade  cheap if price <=          expensive if price >=  (and above the good case)
  A      weighted x 0.75            weighted x 1.5
  B      weighted x 0.65            weighted x 1.75
  C      weighted x 0.5 and <= bad  weighted x 2
  D      no call ("too hard")
plus: a cheap call that would lose > 40% of the price in the bad case
needs grade A ("never lose money"); a great business with moat 4-5 gets
5 points less margin of safety ("wonderful business at a fair price").
v4.2: equity REITs never get "cheap" (shown as fair with the reason)
until occupancy / refinancing data exist.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .metrics import col, safe_div

P_BAD, P_BASE, P_GOOD, P_RECESSION = 0.25, 0.50, 0.25, 0.10
MODEL_HE = {"bank_excess_return": "בנק: תשואה עודפת על ההון (רווח מעל מחיר ההון)",
            "insurer_excess_return": "חברת ביטוח: תשואה עודפת על ההון",
            "reit_affo": 'קרן נדל"ן: תזרים מתואם מפעילות (AFFO)',
            "utility_rate_base": "חברת תשתית מפוקחת: בסיס הנכסים המאושר",
            "bdc_nav": "קרן הלוואות (BDC): השווי הנקי של הנכסים"}
DATA_WARNINGS = ["statements_from_eodhd", "statements_from_yahoo", "capex_estimated", "cash_flow_estimated", "stale_report", "report_overdue", "debt_from_filing_text",
                 "debt_stale", "lease_payments_estimated", "interest_replaced", "dilution_suspect", "ttm_annualized"]
CYCLICAL_OR_COMMODITY = None   # filled from valuation.CYCLICAL at call time
STAGE_DEDUCTION = {1: 30, 2: 20, 3: 10, 5: 10}
DECLINE_CHEAP = 0.65    # v5.1: declining business: cheap only with grade A at <= 65% of value
FAR_FROM_MARKET = 2.0   # v5.0: value / price at or above this lowers certainty
CHEAP = {"A": 0.75, "B": 0.65, "C": 0.50}
DEAR = {"A": 1.5, "B": 1.75, "C": 2.0}


def scenarios(s: pd.DataFrame) -> pd.DataFrame:
    bad, base, good = s["fair_value_low"], s["fair_value_base"], s["fair_value_high"]
    out = pd.DataFrame(index=s.index)
    rec = col(s, "dcf_recession").clip(lower=0)
    p_rec = pd.Series(np.where(rec.notna() & base.notna(), P_RECESSION, 0.0), index=s.index)
    z = col(s, "altman_z2")
    stress = col(s, "stress_fail").fillna(False).astype(bool) & base.notna()
    p_fail = pd.Series(np.where(stress, np.select([z < 1.1, z < 2.6], [0.30, 0.20], 0.10), 0.0), index=s.index)
    fail_value = pd.Series(np.where(z < 1.1, 0.0, 0.5), index=s.index) * base
    p_base = (P_BASE - p_rec - p_fail).clip(lower=0.10)
    out["p_bad"], out["p_base"], out["p_good"] = P_BAD, p_base, P_GOOD
    out["p_recession"], out["p_raise_or_fail"] = p_rec, p_fail
    out["value_recession"], out["value_raise_or_fail"] = rec.where(p_rec > 0), fail_value.where(p_fail > 0)
    total = P_BAD + p_base + P_GOOD + p_rec + p_fail
    out["fair_value_weighted"] = (P_BAD * bad + p_base * base + P_GOOD * good
                                  + p_rec * rec.fillna(0) + p_fail * fail_value.fillna(0)) / total
    out["fair_value_weighted"] = out["fair_value_weighted"].where(base.notna())
    out["scenario_width"] = safe_div(good - bad, base.where(base > 0))
    return out


def certainty(s: pd.DataFrame, cyclical: set) -> pd.DataFrame:
    d = pd.DataFrame(index=s.index)
    w = col(s, "scenario_width")
    d["width"] = np.select([w > 2.0, w > 1.0, w > 0.5], [45, 25, 10], 0)
    bt = col(s, "business_type").fillna("")
    d["business_type"] = np.select([bt.eq("gruesome"), bt.isin(["other", "unknown_short_history"])], [20, 10], 0)
    d["cyclical"] = np.where(s["sub_industry"].isin(cyclical), 10, 0)
    warn = col(s, "warnings").fillna("").astype(str)
    n_data = sum(warn.str.contains(k).astype(int) for k in DATA_WARNINGS)
    d["data_warnings"] = (5 * n_data).clip(upper=20)
    d["red_flags"] = 10 * (col(s, "red_flag_count").fillna(0) + col(s, "leverage_driven").fillna(False).astype(int))
    d["short_history"] = np.where(col(s, "history_years") < 5, 15, 0)
    d["stress_test"] = np.where(col(s, "stress_fail").fillna(False).astype(bool), 20, 0)
    sector = col(s, "sector_model").fillna("").astype(str).ne("")
    loss = (col(s, "dcf_margin_norm") <= 0).where(~sector, col(s, "sec_earnings_norm") <= 0)
    d["operating_loss"] = np.where(loss.fillna(False).astype(bool), 25, 0)
    d["life_stage"] = col(s, "life_stage").map(STAGE_DEDUCTION).fillna(0)
    # step 8 checks: a DCF more than 3x the earning power lowers certainty
    d["dcf_far_above_epv"] = np.where(col(s, "dcf_far_above_epv").fillna(False).astype(bool), 10, 0)
    # v4.0 (how Buffett selects): fast-changing industry, inconsistent
    # earning power, growth above the base rate
    d["fast_changing_industry"] = np.where(col(s, "fast_changing_industry").fillna(False).astype(bool), 10, 0)
    d["earnings_inconsistent"] = np.where(col(s, "earnings_inconsistent").fillna(False).astype(bool), 10, 0)
    d["growth_above_base_rate"] = np.where(col(s, "growth_above_base_rate").fillna(False).astype(bool), 10, 0)
    # v5.0 principle 6: a value at least twice the price is far more often
    # our error than the market's (until a deep read explains it)
    far = safe_div(col(s, "fair_value_weighted"), s["market_cap"]) >= FAR_FROM_MARKET
    d["far_from_market"] = np.where(far.fillna(False).astype(bool), 10, 0)
    from .sector_models import certainty_deductions   # v4.1: insurers' underwriting, BDC NAV
    d = pd.concat([d, certainty_deductions(s)], axis=1)
    score = (100 - d.sum(axis=1)).clip(lower=0)
    out = pd.DataFrame(index=s.index)
    out["certainty_score"] = score
    out["certainty_grade"] = np.select([score >= 75, score >= 55, score >= 35], ["A", "B", "C"], "D")
    out["certainty_deductions"] = d.apply(lambda r: ",".join(f"{k}-{int(v)}" for k, v in r.items() if v), axis=1)
    return out


def decide(s: pd.DataFrame) -> pd.DataFrame:
    price = s["market_cap"]
    wv, bad, good = col(s, "fair_value_weighted"), s["fair_value_low"], s["fair_value_high"]
    grade = col(s, "certainty_grade")
    moat = col(s, "bank_moat_score").fillna(col(s, "moat_score"))   # lenders: their own moat score (2026-12-06)
    wonderful = col(s, "business_type").eq("great") & (moat >= 4)
    cheap_k = grade.map(CHEAP) + np.where(wonderful, 0.05, 0.0)
    dear_k = grade.map(DEAR)
    cheap = (price <= wv * cheap_k) & ((grade != "C") | (price <= bad))
    # never lose money: a cheap call with > 40% loss in the bad case needs A
    big_loss = bad < 0.6 * price
    cheap_blocked = cheap & big_loss & (grade != "A")
    cheap = cheap & ~cheap_blocked
    # v5.1 (user 2026-12-15, Buffett 1979 "turnarounds seldom turn"): a
    # declining business (revenue down two years in a row, life stage 5) is
    # cheap only with grade A and a wider margin (price <= 65% of value)
    decline = col(s, "life_stage").eq(5)
    decline_held = cheap & decline & ((grade != "A") | (price > wv * DECLINE_CHEAP))
    cheap = cheap & ~decline_held
    # v4.2 (user 2026-12-06): equity REITs get no "cheap" call until
    # occupancy / refinancing data exist (backtest: cheap REITs beat the
    # median only 44%: malls / offices in decline look cheap on AFFO)
    reit_held = cheap & col(s, "sector_kind").fillna("").eq("reit_equity") if "sector_kind" in s \
        else pd.Series(False, index=s.index)
    cheap = cheap & ~reit_held
    dear = (price >= wv * dear_k) & (price > good)
    out = pd.DataFrame(index=s.index)
    out["decision"] = np.select([wv.isna(), grade.eq("D"), cheap, dear], ["no_value", "too_hard", "cheap", "expensive"],
                                "fair")
    out["decision_reason"] = np.select(
        [wv.isna(), grade.eq("D"), cheap, dear, cheap_blocked, reit_held, decline_held],
        ["no fair value", "certainty grade D", "price below the required margin of safety",
         "price far above value and above the good case (information only, not a short signal: v3.4)", "cheap but the bad case loses > 40% (needs grade A)",
         "below value, but no cheap call for REITs until occupancy / refinancing data (v4.2)",
         "declining business: cheap only with grade A at <= 65% of value (v5.1)"],
        "inside the margin of safety band")
    out["margin_of_safety"] = 1 - safe_div(price, wv)
    # method v3.4 (user 2026-12-03): only "cheap" is a call to act on;
    # "expensive" is shown as information (in the backtest it had no edge
    # as a short) until a separate study of over-priced stocks
    out["actionable"] = out["decision"].eq("cheap")
    return out


TYPE_HE = {"stable": "יציבה", "cyclical": "מחזורית", "growth": "צומחת", "decline": "בירידה"}
DEDUCTION_HE = {"width": "טווח רחב בין התרחישים", "business_type": "איכות העסק לא מוכחת", "cyclical": "ענף מחזורי",
                "data_warnings": "אזהרות נתונים", "red_flags": "סימני אזהרה בדוחות", "short_history": "היסטוריה קצרה",
                "stress_test": "נכשלה במבחן החוב", "operating_loss": "הפסד תפעולי", "life_stage": "שלב מוקדם או ירידה",
                "dcf_far_above_epv": "השווי נשען על צמיחה", "fast_changing_industry": "ענף שמשתנה מהר",
                "earnings_inconsistent": "רווח לא עקבי", "growth_above_base_rate": "צמיחה צפויה חריגה",
                "far_from_market": "רחוק מאוד ממחיר השוק"}


def explain(s: pd.DataFrame) -> pd.DataFrame:
    """v5.0 principle 7: per-share values and short reasons, in Hebrew, for
    the value page: why it is worth this, and why it could be wrong."""
    out = pd.DataFrame(index=s.index)
    shares = safe_div(s["market_cap"], col(s, "price"))
    for k, c in (("low", "fair_value_low"), ("base", "fair_value_base"), ("high", "fair_value_high"),
                 ("weighted", "fair_value_weighted")):
        out[f"value_per_share_{k}"] = safe_div(col(s, c), shares)
    out["value_gap"] = safe_div(col(s, "fair_value_weighted"), s["market_cap"]) - 1

    def pct(x):
        return f"{x * 100:.1f}%" if pd.notna(x) else "?"

    def why(r):
        if pd.isna(r.get("fair_value_weighted")):
            return ""
        parts = []
        vt = r.get("value_type")
        if isinstance(vt, str):
            ws = [(n, r.get(w)) for n, w in (("DCF", "w_dcf"), ("כוח רווח", "w_epv"), ("מכפילים", "w_peers"))]
            parts.append(f"חברה {TYPE_HE.get(vt, vt)}; שילוב: " + ", ".join(f"{n} {w * 100:.0f}%" for n, w in ws if w and w > 0))
            parts.append(f"צמיחה בשנתיים הראשונות {pct(r.get('dcf_growth_start'))}, לטווח ארוך {pct(r.get('dcf_growth_long'))}")
            parts.append(f"שולי רווח: היום {pct(r.get('dcf_margin_now'))}, בהנחה {pct(r.get('dcf_margin_norm'))}")
        else:
            parts.append(f"מודל ענפי: {MODEL_HE.get(r.get('model'), r.get('model'))}")
        parts.append(f"חפיר {int(r.get('moat_score')) if pd.notna(r.get('moat_score')) else '?'} מתוך 5; ודאות {r.get('certainty_grade')}")
        return " | ".join(parts)

    def risks(r):
        if pd.isna(r.get("fair_value_weighted")):
            return ""
        parts = []
        bad, price = r.get("fair_value_low"), r.get("market_cap")
        if pd.notna(bad) and price:
            parts.append(f"בתרחיש הרע השווי {(bad / price - 1) * 100:+.0f}% מהמחיר")
        ded = str(r.get("certainty_deductions") or "")
        names = [DEDUCTION_HE.get(x.rsplit("-", 1)[0]) for x in ded.split(",") if x]
        names = [n for n in names if n]
        if names:
            parts.append("מורידים ודאות: " + ", ".join(names[:4]))
        if str(r.get("red_flags") or "").strip():
            parts.append("סימני אזהרה: " + str(r.get("red_flags")))
        note = r.get("implied_growth_note")
        if isinstance(note, str) and note:
            parts.append("מה המחיר מניח: " + note)
        return " | ".join(parts)

    out["value_reasons"] = s.apply(why, axis=1)
    out["value_risks"] = s.apply(risks, axis=1)
    return out


def run(s: pd.DataFrame, cyclical: set) -> pd.DataFrame:
    s = s.copy()
    sc = scenarios(s)
    s = pd.concat([s, sc], axis=1)
    ce = certainty(s, cyclical)
    s = pd.concat([s, ce], axis=1)
    dd = decide(s)
    s = pd.concat([s, dd], axis=1)
    return pd.concat([sc, ce, dd, explain(s)], axis=1)
