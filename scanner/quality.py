"""Quality of the business (docs/valuation_method.md steps 1 and 4; build
order part 7.3). For each company at a snapshot date:

  business_type   great / good / gruesome / other (Buffett 2007):
                  great    = 10-y median ROIC > 20% and ROIC > WACC in >= 8 of 10 years
                  good     = 10-y median ROIC > WACC + 3 points
                  gruesome = median ROIC < WACC and invested capital grew faster than
                             NOPAT, or losses in >= 2 of the last 5 years
  leverage_driven DuPont (1977 letter): ROE > 10% and more than half of the return
                  above 10% comes from leverage (ROE - ROA)
  red_flags       "never just one cockroach" (1989): Beneish M > -1.78, accruals > 10%
                  of assets, restatement (8-K item 4.02) / auditor change (8-K item
                  4.01) / late filing (NT 10-K, NT 10-Q) in 3 years, a regulatory
                  matter >= 1% of market cap (notes), share count up > 3% a year (3 y)
  dollar_test     Owner's Manual principle 9: over 5 years, did the market value rise
                  at least as much as the earnings kept (net income - dividends -
                  buybacks)? "all_paid_out" when nothing was kept
  insider_buyers  officers / directors who bought shares in the open market in the
                  last 12 months (Form 4 code P) - a signal, never in the value
  life_stage      1 start-up, 2 fast growth, 3 operating leverage, 4 capital return,
                  5 decline (step 1, from the last 3 years)

Only data known at the snapshot date is used (backtests call it too).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import store
from .metrics import col, safe_div

_CACHE: dict[str, pd.DataFrame] = {}


def _table(name: str, columns: list[str] | None = None) -> pd.DataFrame:
    if name not in _CACHE:
        _CACHE[name] = store.load_table(name, columns=columns) if store.has_table(name) else pd.DataFrame()
    return _CACHE[name]


def _yearly(full: pd.DataFrame, as_of: pd.Timestamp, years: int = 10) -> pd.DataFrame:
    from .owner import yearly
    return yearly(full, as_of, years)


def _financial(sub: str) -> bool:
    from .valuation import FINANCIAL_EXCESS_RETURN, RELATIVE_ONLY
    return sub in FINANCIAL_EXCESS_RETURN or sub in {"bdc", "mortgage_reit", "asset_manager_broker", "consumer_finance",
                                                     "financial_other", "insurance_broker"} \
        or str(sub).startswith("insurance")


def business_type(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    # banks, insurers and other financials: return on equity against the
    # cost of equity (their debt is raw material, ROIC means little)
    fin = snap["sub_industry"].map(_financial).fillna(False)
    if "sector_kind" in snap:   # v4.1: lenders / insurers / BDCs on ROE; others (asset managers) on ROIC
        from .sector_models import is_financial_kind
        fin = is_financial_kind(snap["sector_kind"].fillna("")) | (fin & ~snap["sub_industry"].isin(
            ["asset_manager_broker", "consumer_finance", "financial_other", "insurance_broker"]))
    hurdle = snap["wacc"].where(~fin, col(snap, "cost_of_equity"))
    y = _yearly(full, as_of).merge(snap[["cik"]].assign(wacc=hurdle.values, _fin=fin.values), on="cik")
    # v3.4: operating leases count as capital for quality (airlines)
    y["roic"] = col(y, "roic_lease").fillna(y["roic"]).where(~y["_fin"], col(y, "roe"))
    y["invested_capital"] = y["invested_capital"].where(~y["_fin"], col(y, "equity"))
    y["nopat"] = y["nopat"].where(~y["_fin"], col(y, "ttm_net_income"))
    y = y.sort_values(["cik", "period_end"])
    g = y.groupby("cik")
    first, last = g.head(1).set_index("cik"), g.tail(1).set_index("cik")
    span = (last["period_end"] - first["period_end"]).dt.days / 365.25
    cagr = lambda a, b: (safe_div(a, b) ** (1 / span) - 1).where((a > 0) & (b > 0) & (span >= 4))
    recent = y[y["period_end"] > as_of - pd.DateOffset(years=5)]
    out = pd.DataFrame({
        "roic_median_10y": g["roic"].median(),
        "roic_years": g["roic"].count(),
        "share_roic_above_wacc": (y["roic"] > y["wacc"]).where(y["roic"].notna()).groupby(y["cik"]).mean(),
        "ic_cagr": cagr(last["invested_capital"], first["invested_capital"]),
        "nopat_cagr": cagr(last["nopat"], first["nopat"]),
        "loss_years_5y": (recent["ttm_net_income"] < 0).groupby(recent["cik"]).sum(),
    })
    out = snap[["cik"]].assign(wacc=hurdle.values).join(out, on="cik").set_index(snap.index)
    med, w = out["roic_median_10y"], out["wacc"]
    enough = out["roic_years"] >= 5
    great = enough & (med > 0.20) & (out["share_roic_above_wacc"] >= 0.8)
    good = enough & (med > w + 0.03)
    grue = (enough & (med < w) & (out["ic_cagr"] > out["nopat_cagr"]).fillna(False)) \
        | (out["loss_years_5y"].fillna(0) >= 2)
    # repeated losses outrank a good past (Intel)
    out["business_type"] = np.select([grue, great, good], ["gruesome", "great", "good"], "other")
    out.loc[~enough & ~grue, "business_type"] = "unknown_short_history"
    out = _sector_quality(snap, full, as_of, out)
    return out.drop(columns=["cik", "wacc"])


def _sector_quality(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp, out: pd.DataFrame) -> pd.DataFrame:
    """Method v4.1 part D: a regulated utility is judged against the return
    its regulator allows (never "great": the return is capped by law), an
    equity REIT by its yield on undepreciated real estate and its FFO."""
    k = col(snap, "sector_kind").fillna("")
    if not (k.eq("utility_regulated") | k.eq("reit_equity")).any():
        return out
    from .sector_models import UTILITY_GOOD_ROE
    y = _yearly(full, as_of, 6)
    y = y[y["period_end"] > as_of - pd.DateOffset(years=5)]
    reg_eq = col(y, "equity") - col(y, "goodwill").fillna(0)
    roe = safe_div(col(y, "ttm_net_income"), reg_eq.where(reg_eq > 0))
    earned = snap["cik"].map(roe.groupby(y["cik"]).median())
    ffo = col(y, "ttm_net_income") + col(y, "ttm_depreciation_amortization").fillna(0) \
        - col(y, "ttm_gain_on_sale_real_estate").fillna(0)
    ffo_neg = snap["cik"].map((ffo < 0).groupby(y["cik"]).sum())
    losses = out["loss_years_5y"].fillna(0)
    u = k.eq("utility_regulated")
    out.loc[u, "business_type"] = np.select(
        [losses[u] >= 2, earned[u] >= UTILITY_GOOD_ROE], ["gruesome", "good"], "other")
    r = k.eq("reit_equity")
    gross = col(snap, "real_estate_net") + col(snap, "real_estate_accumulated_depreciation").fillna(0)
    yld = safe_div(col(snap, "ebitda"), gross.where(gross > 0))
    w = col(snap, "wacc")
    out.loc[r, "business_type"] = np.select(
        [ffo_neg[r].fillna(0) >= 2, yld[r] >= w[r], yld[r] < w[r] - 0.01], ["gruesome", "good", "other"],
        out.loc[r, "business_type"])   # no real-estate tag (towers, data centres): the general ROIC rule
    return out


def red_flags(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    f = _table("sec_filings", ["cik", "form", "filingDate", "items"])
    recent = f[(pd.to_datetime(f["filingDate"]) <= as_of)
               & (pd.to_datetime(f["filingDate"]) > as_of - pd.DateOffset(years=3))] if len(f) else f
    eightk = recent[recent["form"].isin(["8-K", "8-K/A"])] if len(recent) else recent
    items = eightk["items"].fillna("").astype(str) if len(eightk) else pd.Series(dtype=str)
    restated = set(eightk.loc[items.str.contains(r"4\.02"), "cik"]) if len(eightk) else set()
    auditor = set(eightk.loc[items.str.contains(r"4\.01"), "cik"]) if len(eightk) else set()
    late = set(recent.loc[recent["form"].isin(["NT 10-K", "NT 10-Q", "NT 20-F"]), "cik"]) if len(recent) else set()
    reg = set()
    it = _table("contingent_items")
    if len(it):
        r = it[(it["kind"] == "regulatory") & (pd.to_datetime(it["reportDate"]) <= as_of)]
        amt = r[["accrued_usd", "possible_high_usd", "claimed_usd"]].max(axis=1)
        big = (amt / r["cik"].map(snap.set_index("cik")["market_cap"])) >= 0.01
        reg = set(r.loc[big.fillna(False), "cik"])
    flags = pd.DataFrame({
        "flag_beneish": col(snap, "beneish_m") > -1.78,
        "flag_accruals": col(snap, "accruals_ratio") > 0.10,
        "flag_restatement": snap["cik"].isin(restated),
        "flag_auditor_change": snap["cik"].isin(auditor),
        "flag_late_filing": snap["cik"].isin(late),
        "flag_regulatory": snap["cik"].isin(reg),
        "flag_dilution": col(snap, "share_cagr_3y") > 0.03,
    }, index=snap.index).fillna(False)
    out = flags.copy()
    out["red_flag_count"] = flags.sum(axis=1).astype(int)
    out["red_flags"] = flags.apply(lambda r: ",".join(k[5:] for k, v in r.items() if v), axis=1)
    return out


def dollar_test(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    y = _yearly(full, as_of, years=5)
    kept = (col(y, "ttm_net_income") - col(y, "ttm_dividends_paid").abs().fillna(0)
            - col(y, "ttm_buybacks").abs().fillna(0)).groupby(y["cik"]).sum(min_count=3)
    v = _table("bt_market_panel", ["as_of", "cik", "market_cap"])
    then = pd.Series(dtype=float)
    if len(v):
        past = v[(v["as_of"] <= as_of - pd.DateOffset(years=5)) & (v["as_of"] > as_of - pd.DateOffset(years=5, months=2))]
        then = past.sort_values("as_of").groupby("cik")["market_cap"].last()
    then5 = snap["cik"].map(then)
    # fallback for companies outside the backtest panel: EODHD's
    # split-adjusted share count x the split-adjusted close 5 years ago
    sh = _table("eodhd_shares")
    px = _table("prices_daily", ["ticker", "date", "close"])
    if len(sh) and len(px) and "ticker" in snap:
        t0 = as_of - pd.DateOffset(years=5)
        q = sh[(sh["freq"] == "quarterly") & (sh["date"] <= t0) & (sh["date"] > t0 - pd.DateOffset(months=6))]
        shares0 = q.sort_values("date").groupby("code")["shares"].last()
        p0 = px[(px["date"] <= t0) & (px["date"] > t0 - pd.Timedelta(days=10))] \
            .sort_values("date").groupby("ticker")["close"].last()
        code = snap["ticker"].astype(str).str.replace(".", "-", regex=False)
        alt = code.map(shares0) * snap["ticker"].map(p0)
        then5 = then5.fillna(alt.where(alt > 0))
    out = pd.DataFrame(index=snap.index)
    out["retained_5y"] = snap["cik"].map(kept)
    out["market_value_gain_5y"] = snap["market_cap"] - then5
    out["dollar_test"] = np.select(
        [out["retained_5y"].isna() | out["market_value_gain_5y"].isna(), out["retained_5y"] <= 0,
         out["market_value_gain_5y"] >= out["retained_5y"]],
        ["unknown", "all_paid_out", "pass"], "fail")
    return out


def insider_buying(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    t = _table("sec_insider_transactions", ["issuercik", "trans_date", "trans_code", "trans_shares",
                                            "trans_pricepershare", "rptownercik"])
    out = pd.DataFrame(index=snap.index)
    if not len(t):
        out["insider_buyers_12m"], out["insider_buy_usd_12m"] = np.nan, np.nan
        return out
    b = t[(t["trans_code"] == "P") & (t["trans_date"] <= as_of) & (t["trans_date"] > as_of - pd.DateOffset(years=1))]
    cik = pd.to_numeric(b["issuercik"], errors="coerce")
    usd = (b["trans_shares"] * b["trans_pricepershare"]).groupby(cik).sum()
    buyers = b.groupby(cik)["rptownercik"].nunique()
    out["insider_buyers_12m"] = snap["cik"].map(buyers).fillna(0).astype(int)
    out["insider_buy_usd_12m"] = snap["cik"].map(usd).fillna(0)
    return out


def life_stage(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.Series:
    """Step 1, from the last 3 years:
    1 start-up        loss, revenue < $100M and the operating loss got bigger
    2 fast growth     operating loss, revenue growing
    3 op. leverage    profitable, margin up > 2 points in 3 years, little paid out
                    (or any payout when the 10-y median margin is a loss, v3.4)
    4 capital return  profitable and paying out (dividends + buybacks > 10% of profit)
    5 decline         revenue down in each of the last 2 years"""
    y = _yearly(full, as_of, years=4).sort_values(["cik", "period_end"])
    g = y.groupby("cik")
    rev = g["ttm_revenue"].apply(list)
    ebit = g["ebit_adj"].apply(list)
    stage = {}
    for cik in snap["cik"]:
        r, e = rev.get(cik, []), ebit.get(cik, [])
        if len(r) < 2 or pd.isna(r[-1]):
            stage[cik] = np.nan
            continue
        m_now = e[-1] / r[-1] if r[-1] and r[-1] > 0 and pd.notna(e[-1]) else np.nan
        m_old = e[0] / r[0] if r[0] and r[0] > 0 and pd.notna(e[0]) else np.nan
        falling2 = len(r) >= 3 and r[-1] < r[-2] < r[-3]
        if pd.isna(m_now):
            stage[cik] = np.nan
        elif m_now <= 0:
            widening = pd.notna(e[0]) and e[-1] < e[0]
            stage[cik] = 1 if (r[-1] < 1e8 and widening) else (5 if falling2 else 2)
        elif falling2:
            stage[cik] = 5
        else:
            stage[cik] = np.nan   # decided below with the payout
    s = snap["cik"].map(stage)
    # payout over the last 3 years (one year of paused buybacks is not a
    # change of stage): dividends + buybacks > 10% of the profit
    y3 = y[y["period_end"] > as_of - pd.DateOffset(years=3)]
    paid3 = (col(y3, "ttm_dividends_paid").abs().fillna(0) + col(y3, "ttm_buybacks").abs().fillna(0)).groupby(y3["cik"]).sum()
    ni3 = col(y3, "ttm_net_income").clip(lower=0).groupby(y3["cik"]).sum()
    pays = snap["cik"].map(paid3 > 0.10 * ni3).fillna(False).astype(bool).values
    m_now = safe_div(col(snap, "ebit_adj"), col(snap, "ttm_revenue").where(col(snap, "ttm_revenue") > 0))
    m3 = snap["cik"].map(g["ebit_adj"].first() / g["ttm_revenue"].first().where(g["ttm_revenue"].first() > 0))
    profitable = s.isna() & (m_now > 0)
    rising = (m_now > m3 + 0.02).values
    # v3.4: newly profitable (10-y median margin a loss) with the margin
    # rising is stage 3 even when it already pays out (BILL buys back
    # shares): the payout test only separates stages 3 / 4 for companies
    # with a profitable history
    newly = (col(snap, "op_margin_10y") <= 0).values
    s = s.where(~profitable, np.where(rising & (newly | ~pays), 3, 4))
    return pd.Series(s.values, index=snap.index, dtype=float)


def assess(snap: pd.DataFrame, full: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    snap = snap.copy()
    if "share_cagr_3y" not in snap:
        y = _yearly(full, as_of, years=4).sort_values(["cik", "period_end"])
        sh = y.groupby("cik")["ttm_shares_diluted_avg"]
        first, last = sh.first(), sh.last()
        yrs = (y.groupby("cik")["period_end"].last() - y.groupby("cik")["period_end"].first()).dt.days / 365.25
        snap["share_cagr_3y"] = snap["cik"].map((safe_div(last, first) ** (1 / yrs) - 1).where(yrs >= 2))
    # DuPont: the part of ROE above the unlevered return on all capital
    # (ROIC with goodwill) comes from debt; flagged when it is more than
    # half of the return above 10%
    roe, base = col(snap, "roe"), col(snap, "roic_gw")
    lev = (roe > 0.10) & ((roe - base) > 0.5 * (roe - 0.10)) & base.notna() \
        & ~snap["sub_industry"].map(_financial).fillna(False)
    parts = [business_type(snap, full, as_of), red_flags(snap, as_of), dollar_test(snap, full, as_of),
             insider_buying(snap, as_of)]
    out = pd.concat(parts, axis=1)
    out["leverage_driven"] = lev.fillna(False)
    out["share_cagr_3y"] = snap["share_cagr_3y"]
    out["life_stage"] = life_stage(snap, full, as_of)
    return out
