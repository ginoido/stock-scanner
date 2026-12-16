"""Stage 3: backtest of the valuation and calibrated probabilities.

    python -m scanner backtest prices    # EODHD daily prices, listed + delisted, 2007+
    python -m scanner backtest map       # ticker -> SEC CIK (incl. delisted companies)
    python -m scanner backtest sec       # SEC facts of companies not in today's list
    python -m scanner backtest fundamentals
    python -m scanner backtest run       # monthly valuation as of past dates
    python -m scanner backtest calibrate # forward returns -> probabilities

Point in time everywhere: statements only from `fundamentals_pit`
(as first published, from `available_date`), no analysts' consensus,
market cap = shares in the last statement x that day's price."""
from __future__ import annotations

import logging

import pandas as pd

from . import store
from .sources import eodhd

log = logging.getLogger(__name__)

# SPY for the market, sector ETFs (XLRE from 2015, XLC from 2018)
BENCH = ["SPY", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"]


def prices() -> None:
    if not store.has_table("bt_symbols"):
        store.save_table(eodhd.symbols(), "bt_symbols")
    codes = store.load_table("bt_symbols")["code"].tolist()
    eodhd.collect_prices(BENCH, name="bt_benchmarks", start="2005-01-01")
    eodhd.collect_prices(codes, name="bt_prices", start="2007-01-01")




# ---------------------------------------------------------------- ticker -> CIK

XBRL_IDX = "https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/xbrl.idx"
PERIODIC = {"10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "40-F", "10-KT", "20-F/A", "40-F/A"}


def xbrl_filers() -> pd.DataFrame:
    """Every company that filed a periodic report with XBRL since 2009, with
    each name it used and its first / last such filing (SEC xbrl.idx)."""
    import io
    from .http import client
    rows = []
    today = pd.Timestamp.today()
    for y in range(2009, today.year + 1):
        for q in range(1, 5):
            if pd.Timestamp(year=y, month=3 * q - 2, day=1) > today:
                break
            raw = store.raw_path("sec", "xbrl_idx", f"{y}Q{q}.idx")
            if not raw.exists() or (y == today.year and q == (today.month - 1) // 3 + 1):
                resp = client().get(XBRL_IDX.format(y=y, q=q))
                if resp.status_code != 200:
                    log.warning("xbrl.idx %dQ%d: HTTP %s", y, q, resp.status_code)
                    continue
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(resp.content)
            text = raw.read_text(errors="replace")
            body = text.split("-" * 80, 1)[-1]
            d = pd.read_csv(io.StringIO(body), sep="|", header=None,
                            names=["cik", "name", "form", "filed", "file"], dtype=str)
            rows.append(d[d["form"].isin(PERIODIC)])
    d = pd.concat(rows, ignore_index=True).dropna(subset=["cik", "name"])
    d["cik"] = d["cik"].astype(int)
    d["filed"] = pd.to_datetime(d["filed"])
    return d.groupby(["cik", "name"]).agg(first_filed=("filed", "min"),
                                          last_filed=("filed", "max"),
                                          filings=("form", "size")).reset_index()


def price_spans() -> pd.DataFrame:
    """First / last trading day and best 63-day median dollar volume per code."""
    p = store.load_table("bt_prices", columns=["code", "date", "close", "volume"])
    p["code"] = p["code"].astype(str)
    p["dv"] = p["close"] * p["volume"]
    p["dv63"] = p.groupby("code")["dv"].transform(lambda s: s.rolling(63, min_periods=20).median())
    return p.groupby("code").agg(first_price=("date", "min"), last_price=("date", "max"),
                                 max_dv63=("dv63", "max")).reset_index()


def map_ciks(min_dollar_volume: float = 1e6) -> pd.DataFrame:
    """CIK for each EODHD code that ever traded > $1M a day (63-day median)
    since 2009. Listed codes: SEC's ticker file. Others (delisted, or a
    ticker reused, `_old`): the company name against every name an XBRL
    filer used, and its filings must overlap the code's trading span."""
    from .sources import sec
    sym = store.load_table("bt_symbols")
    spans = price_spans()
    s = sym.merge(spans, on="code")
    s = s[(s["max_dv63"] >= min_dollar_volume) & (s["last_price"] >= "2009-06-30")].copy()
    s["key"] = s["name"].map(sec.clean_name)

    tick = sec.company_tickers()
    tick["code"] = tick["ticker"].str.replace(".", "-", regex=False)
    by_ticker = tick.drop_duplicates("code").set_index("code")["cik"]
    filers = store.load_table("bt_xbrl_filers")
    filers["key"] = filers["name"].map(sec.clean_name)
    span = filers.groupby("cik").agg(first_filed=("first_filed", "min"), last_filed=("last_filed", "max"))
    cand = filers[["cik", "key"]].drop_duplicates().join(span, on="cik")

    s["cik"] = s["code"].map(by_ticker).where(~s["delisted"])
    s["how"] = s["cik"].notna().map({True: "ticker", False: None})
    todo = s[s["cik"].isna()].drop(columns=["cik", "how"]).reset_index()
    m = todo.merge(cand, on="key")
    # filings while it traded: first filing before the last price, last one
    # no earlier than ~15 months before the last price
    ok = (m["first_filed"] <= m["last_price"] + pd.Timedelta(days=120)) & \
         (m["last_filed"] >= m["last_price"] - pd.Timedelta(days=460))
    m = m[ok]
    m["gap"] = (m["last_filed"] - m["last_price"]).dt.days.abs()
    m = m.sort_values(["index", "gap"])
    n = m.groupby("index")["cik"].nunique()
    best = m.drop_duplicates("index").set_index("index")
    best = best[best.index.map(n) == 1]          # ambiguous names left out
    s.loc[best.index, "cik"] = best["cik"]
    s.loc[best.index, "how"] = "name"
    # one CIK traded under several codes (renamed ticker): keep them all,
    # the price series are joined per CIK later
    s["cik"] = s["cik"].astype("Int64")
    log.info("CIK map: %d codes with > $1M a day since 2009; by ticker %d, by name %d, "
             "ambiguous %d, not found %d", len(s), (s["how"] == "ticker").sum(),
             (s["how"] == "name").sum(), int((n > 1).sum()), int(s["cik"].isna().sum()))
    store.save_table(s.drop(columns=["key"]), "bt_cik_map")
    return s


def add_manual_ciks() -> pd.DataFrame:
    """CIKs found by a second, looser name search (2026-12-03) and checked
    by hand: `config/bt_cik_manual.csv` (code, cik). EODHD's price span is
    often wrong for old codes (prices carried years past the delisting),
    so the first pass's span check missed them. Only codes still without a
    CIK are filled; how = "manual"."""
    from .settings import ROOT
    m = store.load_table("bt_cik_map")
    add = pd.read_csv(ROOT / "config" / "bt_cik_manual.csv").set_index("code")["cik"]
    take = m["cik"].isna() & m["code"].isin(add.index)
    m.loc[take, "cik"] = m.loc[take, "code"].map(add)
    m.loc[take, "how"] = "manual"
    m["cik"] = m["cik"].astype("Int64")
    log.info("Manual CIKs added: %d codes; still unmatched %d", int(take.sum()), int(m["cik"].isna().sum()))
    store.save_table(m, "bt_cik_map")
    return m


def merge_eodhd_ciks() -> pd.DataFrame:
    """Use EODHD's CIK (General.CIK) to (1) settle codes where it differs
    from our map and (2) add codes we could not match. A CIK is kept only
    if its XBRL filings overlap the code's trading span (first filing
    before the last price + 120 days, last filing within ~15 months of
    the last price); when both qualify, the smaller gap between the last
    filing and the last price wins. Our SEC-ticker matches for listed
    codes are kept (EODHD often holds a predecessor's CIK)."""
    m = store.load_table("bt_cik_map")
    g = store.load_table("eodhd_general", columns=["code", "cik"]).rename(columns={"cik": "ecik"})
    f = store.load_table("bt_xbrl_filers")
    span = f.groupby("cik").agg(first_filed=("first_filed", "min"), last_filed=("last_filed", "max"))
    m = m.merge(g.drop_duplicates("code"), on="code", how="left")

    def gap(cik):
        a = cik.map(span["first_filed"])
        b = cik.map(span["last_filed"])
        ok = (a <= m["last_price"] + pd.Timedelta(days=120)) & (b >= m["last_price"] - pd.Timedelta(days=460))
        return (b - m["last_price"]).dt.days.abs().where(ok)

    ours, theirs = gap(m["cik"].astype("float").astype("Int64")), gap(m["ecik"])
    by_ticker = m["how"].eq("ticker")
    take = m["ecik"].notna() & theirs.notna() & ~by_ticker & (ours.isna() | (theirs < ours))
    changed = take & m["cik"].notna() & (m["cik"] != m["ecik"])
    added = take & m["cik"].isna()
    m.loc[take, "cik"] = m.loc[take, "ecik"]
    m.loc[changed, "how"] = "eodhd_fixed"
    m.loc[added, "how"] = "eodhd"
    m["cik"] = m["cik"].astype("Int64")
    log.info("EODHD CIKs: %d codes changed, %d added (of %d unmatched); still unmatched %d",
             int(changed.sum()), int(added.sum()), int(m["cik"].isna().sum() + added.sum()),
             int(m["cik"].isna().sum()))
    store.save_table(m.drop(columns=["ecik"]), "bt_cik_map")
    return m


# ---------------------------------------------------------------- SEC data of other companies

def sec_collect() -> None:
    """Profiles, filings and XBRL facts for mapped companies that are not in
    today's list (delisted, or too small today) -> *_bt tables."""
    from .sources import sec
    m = store.load_table("bt_cik_map")
    have = set(store.load_table("sec_profiles", columns=["cik"])["cik"])
    ciks = sorted(set(m["cik"].dropna().astype(int)) - have)
    log.info("SEC for the backtest: %d companies not in today's data", len(ciks))
    sec.collect_companies(ciks, suffix="_bt")


def sec_missing() -> None:
    """Fetch only the companies missing from the *_bt tables (e.g. failed on
    SEC HTTP 429 in a full `sec` run) and add them to those tables."""
    from .sources import sec
    m = store.load_table("bt_cik_map")
    have = set(store.load_table("sec_profiles", columns=["cik"])["cik"])
    have_bt = set(store.load_table("sec_profiles_bt", columns=["cik"])["cik"])
    ciks = sorted(set(m["cik"].dropna().astype(int)) - have - have_bt)
    log.info("SEC for the backtest: %d companies missing", len(ciks))
    if not ciks:
        return
    sec.collect_companies(ciks, workers=2, suffix="_bt_add")
    for t in ("sec_profiles", "sec_filings", "sec_facts"):
        add = store.load_table(t + "_bt_add")
        if len(add):
            old = store.load_table(t + "_bt")
            old = old[~old["cik"].isin(add["cik"])]
            store.save_table(pd.concat([old, add], ignore_index=True), t + "_bt")
        store.table_path(t + "_bt_add").unlink(missing_ok=True)
    log.info("Added %d companies to the *_bt tables",
             store.load_table("sec_profiles_bt", columns=["cik"])["cik"].nunique() - len(have_bt))


def fundamentals() -> None:
    from . import fundamentals as F
    facts = store.load_table("sec_facts_bt", columns=F.FACT_COLUMNS)
    pit, _ = F.build_fundamentals(facts=facts, save=False)
    store.save_table(pit, "fundamentals_pit_bt")
    log.info("Backtest fundamentals: %d company-periods, %d companies", len(pit), pit["cik"].nunique())


# ---------------------------------------------------------------- price panel per company

def real_split(text: str) -> float | None:
    """EODHD split text "8.000000/1.000000" -> 8.0 (new shares per old).
    EODHD also books spin-offs as splits (Corteva 2026: "1333/200"): only
    clean ratios count (reduced numerator and denominator both <= 50)."""
    from fractions import Fraction
    try:
        a, b = (float(x) for x in str(text).split("/"))
        f = Fraction(a).limit_denominator(1000) / Fraction(b).limit_denominator(1000)
    except (ValueError, ZeroDivisionError):
        return None
    if f <= 0 or f == 1 or f.numerator > 50 or f.denominator > 50:
        return None
    return float(f)


def collect_splits(workers: int = 8) -> None:
    """Official split list per mapped code (one EODHD call each)."""
    from concurrent.futures import ThreadPoolExecutor
    codes = store.load_table("bt_cik_map").dropna(subset=["cik"])["code"].tolist()

    def one(c):
        try:
            return [(c, r["date"], r["split"]) for r in eodhd.get(f"splits/{c}.US", **{"from": "2000-01-01"})]
        except Exception as e:
            log.warning("splits %s: %s", c, eodhd.mask(e))
            return []
    rows = []
    with ThreadPoolExecutor(workers) as pool:
        for i, r in enumerate(pool.map(one, codes), 1):
            rows += r
            if i % 1000 == 0:
                log.info("Splits: %d / %d codes", i, len(codes))
    d = pd.DataFrame(rows, columns=["code", "date", "split"])
    d["date"] = pd.to_datetime(d["date"])
    d["factor"] = d["split"].map(real_split)
    store.save_table(d, "bt_splits_eodhd")
    log.info("Splits: %d events, %d real splits, %d spin-offs / odd ratios left out",
             len(d), d["factor"].notna().sum(), d["factor"].isna().sum())


def split_events(p: pd.DataFrame) -> pd.DataFrame:
    """Splits from the jump in adjusted / raw close (a k:1 split multiplies
    it by k; dividends move it by a few percent at most)."""
    g = p["adj_close"] / p["close"]
    jump = g / g.groupby(p["code"]).shift()
    ev = p.loc[(jump > 1.25) | (jump < 0.8), ["code", "date"]].copy()
    ev["factor"] = jump[ev.index]
    return ev


def price_panel() -> None:
    """Month-end and week-end prices per CIK (the most traded code of the
    CIK on that day), 63-day median dollar volume and a split index: shares
    reported on date d are worth shares x split_index(t) / split_index(d)."""
    import numpy as np
    m = store.load_table("bt_cik_map").dropna(subset=["cik"])
    code_cik = m.set_index("code")["cik"].astype(int)
    p = store.load_table("bt_prices")
    p["code"] = p["code"].astype(str)
    p = p[p["code"].isin(code_cik.index) & (p["close"] > 0)].sort_values(["code", "date"])
    p["cik"] = p["code"].map(code_cik)
    # split index from EODHD's official list (clean ratios only, see
    # real_split); without the list, jumps in adjusted / raw close
    if store.has_table("bt_splits_eodhd"):
        ev = store.load_table("bt_splits_eodhd").dropna(subset=["factor"])
    else:
        ev = split_events(p)
    p = p.reset_index(drop=True)
    first_on = pd.merge_asof(ev.sort_values("date")[["code", "date", "factor"]],
                             p[["code", "date"]].reset_index().sort_values("date"),
                             on="date", by="code", direction="forward").dropna(subset=["index"])
    f = pd.Series(1.0, index=p.index)
    for idx, fac in zip(first_on["index"].astype(int), first_on["factor"]):
        f[idx] *= fac
    p["split_index"] = np.exp(np.log(f).groupby(p["code"]).cumsum())
    p["dv"] = p["close"] * p["volume"]
    p["dv63"] = p.groupby("code")["dv"].transform(lambda s: s.rolling(63, min_periods=20).median())
    p = p.sort_values(["cik", "date", "dv63"]).drop_duplicates(["cik", "date"], keep="last")
    cols = ["cik", "code", "date", "close", "adj_close", "dv63", "split_index"]
    month = p[cols].assign(m=p["date"].dt.to_period("M")).sort_values("date") \
        .groupby(["cik", "m"]).tail(1).drop(columns="m")
    week = p[cols].assign(w=p["date"].dt.to_period("W-FRI")).sort_values("date") \
        .groupby(["cik", "w"]).tail(1).drop(columns="w")
    store.save_table(month.reset_index(drop=True), "bt_prices_month")
    store.save_table(week.reset_index(drop=True), "bt_prices_week")
    log.info("Price panel: %d companies, %d month rows, %d week rows, %d splits",
             month["cik"].nunique(), len(month), len(week), len(ev))


# ---------------------------------------------------------------- valuation as of past dates

KEEP = ["as_of", "cik", "code", "name", "sector", "sub_industry", "foreign_filer", "period_end",
        "available_date", "market_cap", "price", "avg_dollar_volume", "fair_value_low",
        "fair_value_base", "fair_value_high", "upside", "range_width", "model", "needs_review",
        "review_reason", "warnings", "rankable", "beta_raw", "cost_of_equity", "wacc",
        "piotroski_f", "altman_z", "beneish_m", "fcf_yield", "earnings_yield", "pb", "ev_ebitda",
        "revenue_cagr_3y", "net_margin_3y", "roe", "moat_score", "roic_10y", "ronic_5y",
        "maint_gap_ratio", "check_peers_vs_value", "fair_value_weighted", "certainty_score",
        "certainty_grade", "decision", "business_type", "life_stage", "red_flag_count",
        "fast_changing_industry", "earnings_inconsistent", "growth_above_base_rate", "red_flags",
        "margin_of_safety", "sector_model", "value_type", "value_dcf", "value_epv", "value_peers"]
STALE_DAYS = 450        # no statements for ~15 months: company stopped filing


def companies() -> pd.DataFrame:
    """cik, name, sic, sector, sub_industry, foreign_filer for every company
    in today's list or the backtest's extra list."""
    from .sectors import classify
    u = store.load_table("universe", columns=["cik", "name", "sic", "sector", "sub_industry",
                                              "foreign_filer"]).drop_duplicates("cik")
    extra = store.load_table("sec_profiles_bt", columns=["cik", "name", "sic", "foreign_filer"]) \
        if store.has_table("sec_profiles_bt") else pd.DataFrame(columns=["cik", "name", "sic", "foreign_filer"])
    extra = extra[~extra["cik"].isin(u["cik"])].copy()
    cls = [classify(x) for x in extra["sic"]]
    extra["sector"] = [c.sector for c in cls]
    extra["sub_industry"] = [c.sub_industry for c in cls]
    from .settings import settings
    excluded = set(settings()["universe"]["excluded_sic"])
    extra = extra[~extra["sic"].astype(str).isin(excluded)]
    return pd.concat([u, extra], ignore_index=True)


def statements(info: pd.DataFrame) -> pd.DataFrame:
    """Point-in-time statements of all companies with the same cleaning,
    metrics and history features as `analysis.analyze` (USD)."""
    from . import analysis as A, fx, metrics as M, valuation as V
    pit = store.load_table("fundamentals_pit")
    if store.has_table("fundamentals_pit_bt"):
        bt = store.load_table("fundamentals_pit_bt")
        pit = pd.concat([pit, bt[~bt["cik"].isin(pit["cik"])]], ignore_index=True)
    pit = pit[pit["cik"].isin(info["cik"])]
    fund = A.fill_parent_equity(A.fix_interest(A.fix_liability_signs(pit)))
    if store.has_table("lease_presentation"):
        lp = store.load_table("lease_presentation").drop_duplicates("cik", keep="last")
        fund["leases_in_debt"] = fund["cik"].map(lp.set_index("cik")["leases_separate"].eq(False))
    fund["statement_currency"] = fund["currency"]
    fund = fx.to_usd(fund, A.money_columns(fund))
    acc = M.accounting_metrics(fund)
    full = fund.merge(acc.drop(columns=["available_date", "currency"]), on=["cik", "period_end"])
    full["gross_profit"] = full["gross_margin"] * full["ttm_revenue"]
    full = A.cap_float_fcf(full, info[["cik", "sic", "sub_industry"]])
    full = A.add_back_acquired_ipr_d(full)
    full = full.merge(V.history_features(full), on=["cik", "period_end"])
    return A.merge_owner(full)


def raw_market_cap(snap: pd.DataFrame, week: pd.DataFrame) -> pd.Series:
    """Shares in the statements x price, the shares moved through splits
    between the period end and the price date (same code only). snap needs
    cik, period_end, code, price, split_index."""
    from . import metrics as M
    # balance-sheet shares are the most recent count, but sometimes another
    # entity's (PSEG: a subsidiary's 132M vs 499M): used only within 25%
    # of the diluted average (the EPS denominator), else that average
    dil = M.first_of(snap, "q_shares_diluted_avg", "ttm_shares_diluted_avg")
    bs = M.col(snap, "shares_outstanding_bs")
    agree = (bs / dil).between(0.8, 1.25)
    shares = bs.where(agree | dil.isna(), dil)
    w = week[["cik", "code", "date", "split_index"]].rename(
        columns={"code": "code_then", "split_index": "split_then"}).sort_values("date")
    w["cik"] = w["cik"].astype("int64")
    left = snap[["cik", "period_end"]].astype({"cik": "int64"}).reset_index().sort_values("period_end")
    then = pd.merge_asof(left, w, left_on="period_end", right_on="date", by="cik",
                         direction="backward").set_index("index").reindex(snap.index)
    ratio = (snap["split_index"] / then["split_then"]).where(then["code_then"] == snap["code"], 1.0)
    return shares * ratio.fillna(1.0) * snap["price"]


def adr_factor(full: pd.DataFrame) -> pd.Series:
    """Today's market cap / (our shares x price): the ADR ratio or other
    share classes. The snapshot uses it for foreign filers, and for others
    only where it is far from 1 (> 30%), so buybacks do not leak backwards."""
    v = store.load_table("valuation_latest", columns=["cik", "market_cap"]).set_index("cik")["market_cap"]
    week = store.load_table("bt_prices_week")
    px = week.sort_values("date").groupby("cik").tail(1).rename(columns={"close": "price"})
    last = full.sort_values("period_end").groupby("cik").tail(1)
    snap = last.merge(px[["cik", "code", "price", "split_index"]], on="cik").reset_index(drop=True)
    k = v.reindex(snap["cik"]).values / raw_market_cap(snap, week)
    k.index = snap["cik"].values
    return k[(k > 0.01) & (k < 100)].groupby(level=0).first()


def snapshot(as_of: pd.Timestamp, full: pd.DataFrame, info: pd.DataFrame, month: pd.DataFrame,
             week: pd.DataFrame, bench: pd.DataFrame, adr: pd.Series) -> pd.DataFrame:
    import numpy as np
    from . import analysis as A, metrics as M, valuation as V
    per = as_of.to_period("M")
    px = month[month["date"].dt.to_period("M") == per]
    px = px[(px["date"] >= as_of - pd.Timedelta(days=10)) & (px["dv63"] >= 1e6)]
    snap = M.latest_as_of(full[full["cik"].isin(px["cik"])], as_of)
    snap = snap[snap["available_date"] >= as_of - pd.Timedelta(days=STALE_DAYS)]
    # a report from before the listing has the pre-IPO share count: wait
    # for the first report after the first trading day
    first_trade = month.groupby("cik")["date"].min()
    snap = snap[snap["period_end"] >= snap["cik"].map(first_trade) - pd.Timedelta(days=31)]
    snap = snap.merge(px.rename(columns={"date": "price_date", "close": "price",
                                         "dv63": "avg_dollar_volume"}), on="cik")
    snap = snap.merge(info[["cik", "name", "sector", "sub_industry", "foreign_filer"]], on="cik")
    # today's ratio: always for foreign filers (ADR ratio), for others only
    # when far from 1 (share classes), so buybacks do not leak backwards
    k = snap["cik"].map(adr)
    foreign = snap["foreign_filer"].fillna(False).astype(bool)
    k = k.where(foreign | (np.abs(np.log(k)) > np.log(1.3)))
    snap["market_cap"] = raw_market_cap(snap, week) * k.fillna(1.0)
    # a share count 1,000x off (XBRL scale error) shows as a market cap no
    # one trades: daily dollar volume below 0.001% of it
    snap = snap[snap["avg_dollar_volume"] >= 1e-5 * snap["market_cap"]].copy()
    snap["market_cap_source"] = np.where(k.reindex(snap.index).notna(), "shares_x_price_x_today_ratio",
                                         "shares_x_price")
    # foreign filers' shares are ordinary shares, the US price is per ADR:
    # without today's ratio the market cap is unknown
    snap = snap[~(snap["foreign_filer"].fillna(False).astype(bool) & ~snap["cik"].isin(adr.index))]
    snap = snap[snap["market_cap"] >= 3e8].reset_index(drop=True)
    if snap.empty:
        return snap
    snap["ticker"] = snap["code"]
    snap = A.add_back_special_charges(snap)
    snap = M.valuation_multiples(snap)
    snap["consensus_revenue_growth"], snap["consensus_analysts"] = np.nan, 0.0
    snap["corporate_action"] = False
    snap["captive_adjusted"] = snap["captive_unadjusted"] = False
    wk = week[week["cik"].isin(snap["cik"])].assign(ticker=lambda d: d["cik"])
    beta = V.betas(wk, bench, as_of)
    snap["beta_raw"] = snap["cik"].map(beta)
    rf, erp = A.risk_free(as_of), A.equity_risk_premium(as_of)
    from . import sector_models as SM   # method v4.1 part D
    snap["sub_industry"] = SM.refine_sub_industry(snap)
    snap["sector_kind"] = SM.kind(snap)
    snap = V.cost_of_capital(snap, rf, erp)
    snap = pd.concat([snap, V.dcf(snap, rf, full, as_of), V.excess_return(snap, rf), V.relative(snap),
                      V.biotech(snap)], axis=1)
    snap = pd.concat([snap, SM.run(snap, full, as_of, rf)], axis=1)
    snap = pd.concat([snap, V.combine(snap)], axis=1)
    snap["needs_review"] = snap["needs_review"].fillna(False).astype(bool)
    snap["warnings"] = V.warnings(snap)
    snap["review_reason"] = V.review_reasons(snap)
    from . import checks, decision, selection
    sel = selection.run(snap, full, as_of, V.CYCLICAL)
    snap = pd.concat([snap.drop(columns=[c for c in sel.columns if c in snap.columns]), sel], axis=1)
    snap = pd.concat([snap, checks.run(snap, as_of, rf, V.CYCLICAL, reverse=False)], axis=1)
    snap = pd.concat([snap, decision.run(snap, V.CYCLICAL)], axis=1)
    snap["rankable"] = snap["fair_value_base"].notna() & ~snap["needs_review"]
    snap["as_of"] = as_of
    return snap[[c for c in KEEP if c in snap.columns]]


def run_valuations(start: str = "2010-01-31", end: str | None = None) -> None:
    """One valuation per month end (last trading day <= month end).
    Resumable: months already in bt_valuations are skipped."""
    import time
    info = companies()
    full = statements(info)
    month = store.load_table("bt_prices_month")
    week = store.load_table("bt_prices_week")
    bench = store.load_table("bt_benchmarks").rename(columns={"code": "ticker"})
    bench["ticker"] = bench["ticker"].astype(str)
    adr = adr_factor(full)
    log.info("Backtest: %d companies with statements, ADR / share-class ratio for %d",
             full["cik"].nunique(), len(adr))
    done = store.load_table("bt_valuations") if store.has_table("bt_valuations") else pd.DataFrame()
    have = set(done["as_of"]) if len(done) else set()
    frames = [done] if len(done) else []
    ends = pd.date_range(start, end or pd.Timestamp.today(), freq="ME")
    for i, d in enumerate(ends):
        if d in have:
            continue
        t0 = time.time()
        s = snapshot(d, full, info, month, week, bench, adr)
        frames.append(s)
        log.info("As of %s: %d companies, valued %d, rankable %d, median upside %.1f%% (%.0fs)",
                 d.date(), len(s), s["fair_value_base"].notna().sum() if len(s) else 0,
                 int(s["rankable"].sum()) if len(s) else 0,
                 100 * s.loc[s["rankable"], "upside"].median() if len(s) else float("nan"),
                 time.time() - t0)
        if i % 12 == 11:
            store.save_table(pd.concat(frames, ignore_index=True), "bt_valuations")
    store.save_table(pd.concat(frames, ignore_index=True), "bt_valuations")


# ---------------------------------------------------------------- forward returns and probabilities

SECTOR_ETF = {"Information Technology": "XLK", "Financials": "XLF", "Energy": "XLE",
              "Health Care": "XLV", "Industrials": "XLI", "Consumer Discretionary": "XLY",
              "Consumer Staples": "XLP", "Utilities": "XLU", "Materials": "XLB",
              "Real Estate": "XLRE", "Communication Services": "XLC"}
HORIZONS = (6, 12, 24)
CHEAP, EXPENSIVE = 0.15, -0.15     # |upside| below 15%: "fair", no call made
SPLIT_YEAR = 2019                  # train on as_of < 2019, test on 2019+


def total_return_index() -> pd.DataFrame:
    """Monthly total-return index per CIK. EODHD's adjusted close has rare
    glitches (Caleres 2019: x2,000 in a year), so each month's step is
    checked against the split-adjusted raw close: when they differ by more
    than 20% (no dividend does that) the raw step is used. A month where
    the CIK changed code (another security) counts as 0%."""
    import numpy as np
    m = store.load_table("bt_prices_month").sort_values(["cik", "date"]).reset_index(drop=True)
    same = m["cik"].eq(m["cik"].shift()) & m["code"].eq(m["code"].shift())
    r_adj = np.log(m["adj_close"] / m["adj_close"].shift())
    r_raw = np.log(m["close"] * m["split_index"] / (m["close"] * m["split_index"]).shift())
    bad = (r_adj - r_raw).abs() > np.log(1.2)
    step = r_adj.where(~bad, r_raw).where(same, 0.0)
    step = step.where(m["cik"].eq(m["cik"].shift()), 0.0)
    m["tri"] = np.exp(step.groupby(m["cik"]).cumsum())
    m["m"] = m["date"].dt.to_period("M")
    log.info("Total return index: %d monthly steps, %d adjusted-close glitches replaced",
             int(same.sum()), int((bad & same).sum()))
    return m[["cik", "m", "date", "tri"]]


def forward_returns() -> pd.DataFrame:
    """Total return from each valuation date to 6 / 12 / 24 months later,
    vs SPY, the sector ETF and the median stock of the same date. A company
    that left the exchange before the horizon: return to its last price
    (`delisted_before_<h>m`; the delisting price is a limitation)."""
    import numpy as np
    v = store.load_table("bt_valuations")
    t = total_return_index()
    px = t.set_index(["cik", "m"])["tri"]
    last = t.groupby("cik").tail(1).set_index("cik")
    b = store.load_table("bt_benchmarks")
    b["code"] = b["code"].astype(str)
    b["m"] = b["date"].dt.to_period("M")
    bpx = b.sort_values("date").groupby(["code", "m"])["adj_close"].last()
    v["m"] = v["as_of"].dt.to_period("M")
    p0 = px.reindex(pd.MultiIndex.from_arrays([v["cik"], v["m"]])).values
    etf = v["sector"].map(SECTOR_ETF).fillna("SPY")
    today = pd.Timestamp.today().to_period("M")
    for h in HORIZONS:
        mh = v["m"] + h
        ph = px.reindex(pd.MultiIndex.from_arrays([v["cik"], mh])).values
        gone = np.isnan(ph) & (mh <= today - 1).values & \
            (v["cik"].map(last["m"]) < mh).values
        ph = np.where(gone, v["cik"].map(last["tri"]).values, ph)
        v[f"ret_{h}m"] = ph / p0 - 1
        v[f"delisted_before_{h}m"] = gone
        spy0 = bpx.reindex(pd.MultiIndex.from_arrays([["SPY"] * len(v), v["m"]])).values
        spyh = bpx.reindex(pd.MultiIndex.from_arrays([["SPY"] * len(v), mh])).values
        v[f"spy_{h}m"] = spyh / spy0 - 1
        e0 = bpx.reindex(pd.MultiIndex.from_arrays([etf, v["m"]])).values
        eh = bpx.reindex(pd.MultiIndex.from_arrays([etf, mh])).values
        v[f"sector_{h}m"] = eh / e0 - 1
        v[f"excess_{h}m"] = v[f"ret_{h}m"] - v[f"spy_{h}m"]
        v[f"excess_sector_{h}m"] = v[f"ret_{h}m"] - v[f"sector_{h}m"].fillna(v[f"spy_{h}m"])
        # the typical stock: median return of all valued stocks that month
        v[f"vs_median_{h}m"] = v[f"ret_{h}m"] - v.groupby("as_of")[f"ret_{h}m"].transform("median")
    store.save_table(v.drop(columns="m"), "bt_returns")
    log.info("Forward returns: %d rows; 12m known for %d", len(v), v["ret_12m"].notna().sum())
    return v


REACH_HORIZONS = (12, 24)
REACH_TARGETS = {"reach": "reach_value", "half": "half_gap"}


def value_gap(v: pd.DataFrame) -> pd.Series:
    """The gap to OUR value = the weighted value (bad / base / good by their
    chances), the same value the cheap call and the page use (2026-12-16;
    the reach targets had used the base value)."""
    return v["fair_value_weighted"] / v["market_cap"] - 1


def reach_targets(v: pd.DataFrame | None = None, save: bool = True) -> pd.DataFrame:
    """Valuation score (approved 2026-12-07): did the PRICE reach our fair
    value within h months? For every backtest valuation below its value
    (upside > 0): the highest weekly close in the next h months (split-
    adjusted, same security; a 3-week running median removes one-week data
    glitches) vs the close on the valuation date.
    reach_value_<h>m = it reached the fair value (market cap -> value, same
    share count); half_gap_<h>m = it closed at least half the gap.
    Unknown (NaN) when the h months are not over yet; a company that left the
    exchange counts only the prices it had (not reached = 0)."""
    import numpy as np
    if v is None:
        v = store.load_table("bt_returns")
    w = store.load_table("bt_prices_week", columns=["cik", "code", "date", "close", "split_index"])
    w = w.sort_values(["cik", "date"]).reset_index(drop=True)
    w["px"] = w["close"] * w["split_index"]
    w["px"] = w.groupby(["cik", "code"])["px"].transform(lambda x: x.rolling(3, center=True, min_periods=1).median())
    last_date = w["date"].max()
    for h in REACH_HORIZONS:
        for c in REACH_TARGETS.values():
            v[f"{c}_{h}m"] = np.nan
        v[f"max_ratio_{h}m"] = np.nan
    v["gap"] = value_gap(v)
    todo = v.index[v["gap"] > 0]
    groups = {k: g for k, g in w.groupby("cik")}
    for cik, rows in v.loc[todo].groupby("cik"):
        g = groups.get(cik)
        if g is None:
            continue
        d = g["date"].values
        px, code = g["px"].values, g["code"].values
        for i, r in rows.iterrows():
            k0 = np.searchsorted(d, np.datetime64(r["as_of"]), side="right") - 1
            if k0 < 0 or not px[k0] > 0:
                continue
            for h in REACH_HORIZONS:
                end = r["as_of"] + pd.DateOffset(months=h)
                if end > last_date:
                    continue
                k1 = np.searchsorted(d, np.datetime64(end), side="right")
                seg_code = code[k0 + 1:k1]
                seg = px[k0 + 1:k1]
                same = seg_code == code[k0]
                if not same.all():                      # another security under the cik: stop there
                    seg = seg[:np.argmin(same)]
                m = float(np.nanmax(seg)) / px[k0] if len(seg) and np.isfinite(seg).any() else 1.0
                v.at[i, f"max_ratio_{h}m"] = m
                v.at[i, f"reach_value_{h}m"] = float(m >= 1 + r["gap"])
                v.at[i, f"half_gap_{h}m"] = float(m >= 1 + r["gap"] / 2)
    if save:
        store.save_table(v, "bt_returns")
    for h in REACH_HORIZONS:
        log.info("Reach targets %dm: %d known, reached %.1f%%, half the gap %.1f%%", h,
                 v[f"reach_value_{h}m"].notna().sum(), 100 * v[f"reach_value_{h}m"].mean(),
                 100 * v[f"half_gap_{h}m"].mean())
    return v


MODEL_FEATURES = ["log_value_ratio", "range_width", "n_warnings", "log_mcap", "family", "sector_code",
                  "piotroski_f", "fcf_yield", "earnings_yield", "pb", "revenue_cagr_3y",
                  "net_margin_3y", "beta_raw"]


def features(v: pd.DataFrame) -> pd.DataFrame:
    import numpy as np
    from .valuation import model_family
    x = pd.DataFrame(index=v.index)
    x["log_value_ratio"] = np.log1p(v["upside"].clip(-0.95, 5))   # log(fair value / market cap)
    x["range_width"] = v["range_width"].clip(0, 5)
    w = v["warnings"].fillna("").astype(str)
    x["n_warnings"] = w.str.count(",") + w.ne("")
    x["log_mcap"] = np.log(v["market_cap"].clip(lower=1e8))
    # v4.1: sector models (rate base, AFFO, excess return, NAV) vs DCF;
    # older runs without them fall back to the sub-industry family
    from .sector_models import MODELS
    sector_names = {name for name, _ in MODELS.values()}
    fam = v["sub_industry"].map(model_family)
    legacy = fam.map({"dcf": 0, "excess_return": 1, "relative_only": 2}).astype(float)
    x["family"] = np.where(v["model"].isin(sector_names), 1.0, 0.0) if "model" in v else legacy
    x["sector_code"] = v["sector"].map({s: i for i, s in enumerate(SECTOR_ETF)}).astype(float)
    for c in ("piotroski_f", "fcf_yield", "earnings_yield", "pb", "revenue_cagr_3y", "net_margin_3y",
              "beta_raw"):
        x[c] = pd.to_numeric(v[c], errors="coerce").clip(-50, 50) if c in v else np.nan
    return x[MODEL_FEATURES]


TARGETS = {"median": "vs_median", "spy": "excess"}


def _model():
    from sklearn.ensemble import HistGradientBoostingClassifier
    # shallow trees, big leaves: the signal is weak, overfitting is the risk
    return HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                          min_samples_leaf=2000, l2_regularization=1.0,
                                          categorical_features=[MODEL_FEATURES.index("family"),
                                                                MODEL_FEATURES.index("sector_code")],
                                          random_state=0)


def calibrate(h: int = 12, target: str = "median") -> dict:
    """Probability that a stock beats the median stock (or SPY) over h
    months, from its valuation and context. Gradient-boosted trees, then an
    isotonic map so the probabilities are calibrated. Out-of-sample test:
    train on dates up to SPLIT_YEAR minus h months (no overlap with the test
    period's returns), test on SPLIT_YEAR+. Finally refit on all years."""
    import json
    import pickle
    import numpy as np
    from sklearn.isotonic import IsotonicRegression
    from sklearn.metrics import brier_score_loss, roc_auc_score
    reach = target in REACH_TARGETS
    col = f"{REACH_TARGETS[target] if reach else TARGETS[target]}_{h}m"
    v = store.load_table("bt_returns")
    v = v[v["rankable"] & v[col].notna() & (v["as_of"] >= "2012-01-01")].reset_index(drop=True)
    v["y"] = (v[col] > 0).astype(int)
    if reach:                     # the return columns below: the best price reached
        col = f"max_ratio_{h}m"
    X = features(v)
    split = pd.Timestamp(f"{SPLIT_YEAR}-01-01")
    tr = (v["as_of"] < split - pd.DateOffset(months=h)).values
    te = (v["as_of"] >= split).values
    # model on the older 2/3 of training, isotonic map on the newer 1/3
    cut = v.loc[tr, "as_of"].quantile(0.67)
    fit, cal = tr & (v["as_of"] <= cut).values, tr & (v["as_of"] > cut).values
    mdl = _model().fit(X[fit], v["y"][fit])
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98) \
        .fit(mdl.predict_proba(X[cal])[:, 1], v["y"][cal])
    p = iso.predict(mdl.predict_proba(X[te])[:, 1])
    yt = v["y"][te].values
    base = float(v["y"][tr].mean())
    rep = {"horizon_months": h, "target": target, "train_rows": int(tr.sum()), "test_rows": int(te.sum()),
           "train_base_rate": round(base, 4), "test_base_rate": round(float(yt.mean()), 4),
           "brier_base": round(float(brier_score_loss(yt, np.full(len(yt), base))), 4),
           "brier_model": round(float(brier_score_loss(yt, p)), 4),
           "auc_model": round(float(roc_auc_score(yt, p)), 4),
           "auc_upside_only": round(float(roc_auc_score(yt, v.loc[te, "upside"])), 4)}
    t = pd.DataFrame({"p": p, "y": yt, "ret": v.loc[te, col].values})
    t["bin"] = pd.qcut(t["p"].rank(method="first"), 5, labels=False)
    rep["test_by_quintile"] = [{"pred": round(float(g["p"].mean()), 3), "actual": round(float(g["y"].mean()), 3),
                                "median_vs_target": round(float(g["ret"].median()), 4), "n": int(len(g))}
                               for _, g in t.groupby("bin")]
    b = pd.cut(v["upside"], [-1, -0.5, -0.3, -0.15, 0, 0.15, 0.3, 0.5, 1, 3, 1e9])
    rep["by_upside_all_years"] = [{"bucket": str(k), "n": int(len(g)), "beat": round(float(g["y"].mean()), 3),
                                   "median_vs_target": round(float(g[col].median()), 4)}
                                  for k, g in v.groupby(b, observed=True)]
    if reach:
        rep["by_grade_and_decision"] = [{"grade": str(k[0]), "decision": str(k[1]), "n": int(len(g)),
                                         "rate": round(float(g["y"].mean()), 3)}
                                        for k, g in v.groupby(["certainty_grade", "decision"])]
    rep["by_year"] = [{"year": int(y), "cheap_beat": round(float(g.loc[g["upside"] > CHEAP, "y"].mean()), 3),
                       "expensive_beat": round(float(g.loc[g["upside"] < EXPENSIVE, "y"].mean()), 3),
                       "n": int(len(g))} for y, g in v.groupby(v["as_of"].dt.year)]
    # final model on all years (isotonic on the newest third)
    cut = v["as_of"].quantile(0.67)
    fit_all, cal_all = (v["as_of"] <= cut).values, (v["as_of"] > cut).values
    final = _model().fit(X[fit_all], v["y"][fit_all])
    iso_f = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98) \
        .fit(final.predict_proba(X[cal_all])[:, 1], v["y"][cal_all])
    store.raw_path("backtest").mkdir(parents=True, exist_ok=True)
    pickle.dump({"model": final, "iso": iso_f, "columns": MODEL_FEATURES},
                open(store.raw_path("backtest", f"model_{target}_{h}m.pkl"), "wb"))
    json.dump(rep, open(store.raw_path("backtest", f"report_{target}_{h}m.json"), "w"), indent=1)
    log.info("Calibration %s %dm: %s", target, h, {k: rep[k] for k in list(rep)[:10]})
    return rep


def probabilities(snap: pd.DataFrame | None = None, save: bool = True) -> pd.DataFrame:
    """Adds to today's valuation p_beat_<target>_<h>m (chance to beat the
    median stock / SPY) and p_call_right_<h>m: the chance that the cheap or
    expensive call is right against the median stock (NaN for 'fair')."""
    import pickle
    import numpy as np
    s = store.load_table("valuation_latest") if snap is None else snap
    ok = s["rankable"].fillna(False).astype(bool)
    X = features(s)
    for h in HORIZONS:
        for target in TARGETS:
            path = store.raw_path("backtest", f"model_{target}_{h}m.pkl")
            if not path.exists():
                continue
            m = pickle.load(open(path, "rb"))
            p = pd.Series(np.nan, index=s.index)
            p[ok] = m["iso"].predict(m["model"].predict_proba(X.loc[ok, m["columns"]])[:, 1])
            s[f"p_beat_{target}_{h}m"] = p
        for target, name in REACH_TARGETS.items():
            path = store.raw_path("backtest", f"model_{target}_{h}m.pkl")
            if h not in REACH_HORIZONS or not path.exists():
                continue
            m = pickle.load(open(path, "rb"))
            below = ok & (value_gap(s) > 0)      # already at / above our value: nothing to reach
            p = pd.Series(np.nan, index=s.index)
            p[below] = m["iso"].predict(m["model"].predict_proba(X.loc[below, m["columns"]])[:, 1])
            s[f"p_{name}_{h}m"] = p
        if f"p_beat_median_{h}m" in s:
            p = s[f"p_beat_median_{h}m"]
            s[f"p_call_right_{h}m"] = np.where(s["upside"] > CHEAP, p,
                                               np.where(s["upside"] < EXPENSIVE, 1 - p, np.nan))
    if save and snap is None:
        store.save_table(s, "valuation_latest")
    return s


def run_calibration() -> None:
    v = forward_returns()
    reach_targets(v)
    for h in HORIZONS:
        for target in TARGETS:
            calibrate(h, target)
    calibrate_reach()
    probabilities()


def calibrate_reach() -> None:
    """python -m scanner backtest reach: the valuation score only (reach
    targets on the existing bt_returns, models, today's probabilities)."""
    for h in REACH_HORIZONS:
        for target in REACH_TARGETS:
            calibrate(h, target)


def _selection_tables() -> None:
    from . import selection
    selection.build_tables()


def run(action: str) -> None:
    {"prices": prices, "map": map_ciks, "eodhd-ciks": merge_eodhd_ciks, "sec": sec_collect, "sec-missing": sec_missing, "manual-ciks": add_manual_ciks, "selection-tables": _selection_tables, "fundamentals": fundamentals,
     "splits": collect_splits, "panel": price_panel, "run": run_valuations,
     "calibrate": run_calibration,
     "reach": lambda: (reach_targets(), calibrate_reach(), probabilities())}[action]()
