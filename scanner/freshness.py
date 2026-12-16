"""Freshness control (user 2026-12-16): the system must know, for every
company, when its last report was and when the next one is due, and must
not value a company on an outdated report.

Per company (`companies`):
  last_end / last_filed  the period and filing date of the statements used
  cadence                the company's own gap between reports (3 or 6 months...)
  next_end               the period the next report covers
  expected_date          Yahoo's announced results date, else next_end + own usual lag
  due_date               next_end + the legal deadline (10-Q 45 days, 10-K 90 days,
                         foreign 120 days) or the company's own usual lag + 15 days,
                         whichever is later
  status:
    ok               next report not due yet
    results_out      Yahoo shows the results were announced, the filing is
                     not in our numbers yet (normal for a few days; information)
    new_entity       (in `apply`) predecessor / successor split: blocked by
                     the new-entity rule, not counted as late
    missing_ours     SEC lists a newer 10-Q / 10-K / 20-F / 40-F but our numbers
                     do not have it: our problem -> `retry` re-reads the company;
                     or Yahoo has the next period's statements and that period
                     ended > 60 days ago (a foreign filer without 6-K numbers)
    late_company     past the due date and no newer report at SEC
                     (`nt_filed` = the company filed an NT notice: it said it is late)
Effect (method v5.2): `missing_ours` or `late_company` -> warning
`report_overdue` and no call (too_hard, reason report_overdue).

Per source (`sources`): when each data source was last refreshed vs how
often it should be.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger(__name__)

PERIODIC = {"10-Q", "10-K", "10-KT", "10-QT", "20-F", "40-F"}
DOMESTIC_Q, DOMESTIC_Y, FOREIGN = 45, 90, 120   # legal deadlines (days after period end)
NT_EXTRA_Y = 10       # a 10-K deadline is 60-90 days; allow the usual slip
FOREIGN_MAX = 200     # foreign: never wait more than this after the period end
OWN_LAG_EXTRA = 15     # own usual lag + this, when longer than the legal deadline
DUE_GRACE = 5          # days after the due date before "late"
YAHOO_NEWER_DAYS = 60  # Yahoo has the next period's statements this long after its end, we do not: our gap
MISSING_GRACE = 2      # days after a SEC filing before "missing on our side"
REPORT = store.raw_path("checks", "freshness.json")

# how often each source should be refreshed (days); alert above x1.5 (+2 for weekends)
SOURCE_DAYS = {"prices": 1, "sec-daily": 1, "sec-instances": 1, "yahoo": 1, "fundamentals": 1,
               "analyze": 1, "macro": 1, "macro-econ": 1, "macro-board": 1, "news": 1,
               "news-fedreg": 1, "news-gdelt": 1, "news-themes": 1, "news_contracts": 7,
               "universe": 7, "insider": 7, "13f": 7, "short-interest": 3, "fdic": 7,
               "trials": 7, "listed-investments": 7, "events": 7, "push": 1}


def _cadence_and_lag(ciks: set[int]) -> pd.DataFrame:
    """Each company's own median gap between reported periods (days, last 3
    years) and median lag from period end to filing."""
    f = store.load_table("fundamentals_pit", columns=["cik", "period_end", "available_date"])
    f = f[f["cik"].isin(ciks)].drop_duplicates(["cik", "period_end"]).sort_values(["cik", "period_end"])
    f = f[f["period_end"] >= f["period_end"].max() - pd.DateOffset(years=3)]
    f["gap"] = f.groupby("cik")["period_end"].diff().dt.days
    f["lag"] = (f["available_date"] - f["period_end"]).dt.days
    g = f.groupby("cik").agg(cadence=("gap", "median"), own_lag=("lag", "median"))
    return g


def _sec_periodic(ciks: set[int]) -> pd.DataFrame:
    f = store.load_table("sec_filings", columns=["cik", "form", "filingDate", "reportDate"])
    f = f[f["cik"].isin(ciks)]
    nt = f[f["form"].str.startswith("NT ")].copy()
    # a foreign filer's 6-K with a period >= 10 days before filing is an interim report
    f = f[(f["form"].isin(PERIODIC) | f["form"].eq("6-K")) & f["reportDate"].ne("")].copy()
    f["reportDate"] = pd.to_datetime(f["reportDate"], errors="coerce")
    f["filingDate"] = pd.to_datetime(f["filingDate"], errors="coerce")
    nt["filingDate"] = pd.to_datetime(nt["filingDate"], errors="coerce")
    return f, nt


def _yahoo_dates() -> pd.DataFrame:
    if not store.has_table("yahoo_earnings_dates"):
        return pd.DataFrame(columns=["ticker", "date", "reported"])
    e = store.load_table("yahoo_earnings_dates")
    d = pd.to_datetime(e["Earnings Date"], utc=True, errors="coerce").dt.tz_localize(None).dt.normalize()
    return pd.DataFrame({"ticker": e["ticker"], "date": d, "reported": e["Reported EPS"].notna()}).dropna(subset=["date"])


def _yahoo_ends() -> pd.Series:
    """Newest period end per ticker in Yahoo's quarterly statements."""
    if not store.has_table("yahoo_statements"):
        return pd.Series(dtype="datetime64[ns]")
    y = store.load_table("yahoo_statements", columns=["ticker", "freq", "end"])
    return pd.to_datetime(y[y["freq"].eq("quarterly")].groupby("ticker")["end"].max())


def companies(snap: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """One row per company of `snap` (needs cik, ticker, period_end,
    available_date, form)."""
    as_of = (as_of or pd.Timestamp.today()).normalize()
    s = snap[["cik", "ticker", "period_end", "available_date"]].copy()
    s["form"] = snap["form"].astype(str) if "form" in snap else ""
    s = s.dropna(subset=["period_end"])
    ciks = set(s["cik"])
    s = s.join(_cadence_and_lag(ciks), on="cik")
    # a "lag" longer than any deadline is listing history, not a habit (Wise
    # listed in the US in 2026: its older periods all became available at
    # once -> 451 days): ignored (2026-12-16 control)
    s["own_lag"] = s["own_lag"].where(s["own_lag"] <= FOREIGN_MAX)
    sec_f, nt = _sec_periodic(ciks)
    foreign_ciks = set(sec_f.loc[sec_f["form"].isin(["20-F", "40-F"]), "cik"]) \
        - set(sec_f.loc[sec_f["form"].eq("10-Q") & (sec_f["filingDate"] > as_of - pd.DateOffset(years=2)), "cik"])
    s["foreign"] = s["cik"].isin(foreign_ciks)
    # cadence: the company's own, rounded to 3 / 6 / 12 months; default 3 (domestic) or 6 (foreign)
    # domestic filers report every quarter by law; foreign ones by their own habit
    cad = s["cadence"].fillna(pd.Series(np.where(s["foreign"], 182, 91), index=s.index))
    # (NYSE / Nasdaq require a foreign issuer's half-year report: at most 6 months)
    s["cadence_months"] = np.where(s["foreign"], np.where(cad < 130, 3, 6), 3)
    s["next_end"] = [pe + pd.DateOffset(months=int(m)) for pe, m in zip(s["period_end"], s["cadence_months"])]
    # the next period is a year end when the last one was a year-end report's
    # predecessor: we know the company's annual filings' report dates
    ann = sec_f[sec_f["form"].isin({"10-K", "10-KT", "20-F", "40-F"})]
    ann_md = ann.groupby("cik")["reportDate"].max().dt.strftime("%m")
    s["annual_next"] = s["next_end"].dt.strftime("%m").eq(s["cik"].map(ann_md))
    legal = np.where(s["foreign"], FOREIGN, np.where(s["annual_next"], DOMESTIC_Y + NT_EXTRA_Y, DOMESTIC_Q))
    # domestic: the law decides; foreign: own usual lag + 15 days when longer (at most FOREIGN_MAX)
    own = (s["own_lag"].fillna(0) + OWN_LAG_EXTRA).clip(upper=FOREIGN_MAX)
    days = np.where(s["foreign"], np.maximum(legal, own), legal)
    s["due_date"] = s["next_end"] + pd.to_timedelta(days, unit="D")
    s["expected_date"] = s["next_end"] + pd.to_timedelta(s["own_lag"].fillna(pd.Series(legal, index=s.index, dtype=float)), unit="D")
    # Yahoo's announced results date for the next period (between next_end and due + 30)
    y = _yahoo_dates()
    y = y.merge(s[["ticker", "next_end", "due_date"]], on="ticker")
    y = y[(y["date"] > y["next_end"]) & (y["date"] <= y["due_date"] + pd.Timedelta(days=30))]
    first = y.sort_values("date").groupby("ticker").first()
    s["yahoo_date"] = pd.to_datetime(first["date"].reindex(s["ticker"]).to_numpy())
    rep = pd.Series(first["reported"].reindex(s["ticker"]).to_numpy(), index=s.index) \
        .astype("boolean").fillna(False).astype(bool)
    s["results_announced"] = (s["yahoo_date"] <= as_of) & rep
    s["expected_date"] = s["yahoo_date"].fillna(s["expected_date"]).clip(upper=s["due_date"])
    # Yahoo already has statements for the next period (or later): the
    # results are public. Normal for a few weeks; YAHOO_NEWER_DAYS after
    # that period's end without them in our numbers is our gap (Wise: its
    # half year to Sep 2026 published in November, no 6-K numbers, the
    # cheap call still on the March annual report; 2026-12-16 control)
    ye = _yahoo_ends()
    s["yahoo_newer_end"] = pd.to_datetime(pd.Series(ye.reindex(s["ticker"]).to_numpy(), index=s.index))
    s["yahoo_newer_end"] = s["yahoo_newer_end"].where(
        (s["yahoo_newer_end"] > s["period_end"] + pd.Timedelta(days=20))
        & (s["yahoo_newer_end"] >= s["next_end"] - pd.Timedelta(days=20)))
    yahoo_gap = as_of > s["yahoo_newer_end"] + pd.Timedelta(days=YAHOO_NEWER_DAYS)
    s["results_announced"] = s["results_announced"] | s["yahoo_newer_end"].notna()
    # newer periodic report at SEC than our numbers?
    # only a report for the expected next period (or later) counts: a foreign
    # half-year reporter's quarterly trading update (UL, RIO) or a monthly
    # sales 6-K (TSM) is not a new set of statements
    newer = sec_f.merge(s[["cik", "period_end", "foreign", "next_end"]], on="cik")
    newer = newer[newer["reportDate"] >= newer["next_end"] - pd.Timedelta(days=20)]
    newer = newer[newer["form"].ne("6-K") | newer["foreign"]]
    # SEC's report date is sometimes the filing date (SAH): a real period ends >= 10 days before filing
    newer = newer[(newer["reportDate"] > newer["period_end"] + pd.Timedelta(days=20))
                  & (newer["filingDate"] - newer["reportDate"] >= pd.Timedelta(days=10))
                  & (newer["filingDate"] <= as_of - pd.Timedelta(days=MISSING_GRACE))]
    nf = newer.sort_values("filingDate").groupby("cik").last()
    for c, src in (("sec_newer_form", "form"), ("sec_newer_end", "reportDate"), ("sec_newer_filed", "filingDate")):
        s[c] = nf[src].reindex(s["cik"]).to_numpy()
    ntl = nt.merge(s[["cik", "period_end"]], on="cik")
    ntl = ntl[ntl["filingDate"] > ntl["period_end"]]
    s["nt_filed"] = s["cik"].isin(set(ntl["cik"]))
    late = as_of > s["due_date"] + pd.Timedelta(days=DUE_GRACE)
    s["status"] = np.select(
        [s["sec_newer_form"].notna() | yahoo_gap, late, s["results_announced"]],
        ["missing_ours", "late_company", "results_out"], "ok")
    s["days_late"] = np.where(s["status"].isin(["late_company"]), (as_of - s["due_date"]).dt.days,
                              np.where(s["status"].eq("missing_ours"),
                                       (as_of - s["sec_newer_filed"].fillna(
                                           s["yahoo_newer_end"] + pd.Timedelta(days=YAHOO_NEWER_DAYS))).dt.days, 0))
    s["as_of"] = as_of
    return s.drop(columns=["cadence"]).reset_index(drop=True)


def sources(as_of: datetime | None = None) -> pd.DataFrame:
    """Last refresh of every source vs how often it should be refreshed."""
    from .daily import load_state
    now = as_of or datetime.now(timezone.utc)
    state = load_state()
    rows = []
    for name, days in SOURCE_DAYS.items():
        at = state.get(name, {}).get("at") if isinstance(state.get(name), dict) else None
        age = (now - datetime.fromisoformat(at)).total_seconds() / 86400 if at else np.nan
        limit = days * 1.5 + (2 if days <= 1 else 0)
        rows.append({"source": name, "last": at, "age_days": round(age, 1) if at else None,
                     "every_days": days, "late": bool(np.isnan(age) or age > limit)})
    # the data itself: last trading day in the prices
    if store.has_table("prices_daily"):
        p = store.load_table("prices_daily", columns=["date"])
        last = pd.to_datetime(p["date"]).max()
        bdays = len(pd.bdate_range(last, pd.Timestamp(now.date()))) - 1
        rows.append({"source": "prices: last trading day", "last": str(last.date()), "age_days": bdays,
                     "every_days": 1, "late": bdays > 2})
    return pd.DataFrame(rows)


def run(save: bool = True) -> dict:
    """Build both checks from the latest valuation snapshot, save and log a
    short list."""
    snap = store.load_table("valuation_latest", columns=["cik", "ticker", "period_end", "available_date", "form"])
    c = companies(snap)
    src = sources()
    counts = c["status"].value_counts().to_dict()
    log.info("Freshness, companies: %s", counts)
    for st in ("missing_ours", "late_company"):
        x = c[c["status"].eq(st)].sort_values("days_late", ascending=False)
        if len(x):
            log.warning("%s (%d): %s", st, len(x), ", ".join(
                f"{t} ({d}d{', NT' if n else ''})" for t, d, n in zip(x["ticker"], x["days_late"], x["nt_filed"])))
    bad = src[src["late"]]
    log.info("Freshness, sources late: %s", "none" if bad.empty else
             ", ".join(f"{r.source} ({'never' if pd.isna(r.age_days) else f'{r.age_days}d'})"
                       for r in bad.itertuples()))
    rep = {"as_of": str(c["as_of"].iloc[0].date()) if len(c) else None, "companies": counts,
           "late": c[c["status"].isin(["missing_ours", "late_company"])][
               ["ticker", "status", "period_end", "due_date", "days_late", "nt_filed", "sec_newer_form"]]
               .astype(str).to_dict("records"),
           "sources_late": bad.astype(str).to_dict("records")}
    if save:
        store.save_table(c, "freshness_companies")
        store.save_table(src, "freshness_sources")
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(rep, indent=1, default=str))
    return rep


def retry_missing() -> set[int]:
    """Re-read SEC for companies whose newer filing is not in our numbers
    (status missing_ours). Returns the CIKs re-read."""
    if not store.has_table("valuation_latest"):
        return set()
    snap = store.load_table("valuation_latest", columns=["cik", "ticker", "period_end", "available_date", "form"])
    c = companies(snap)
    ciks = set(c.loc[c["status"].eq("missing_ours"), "cik"])
    log.info("Freshness: re-reading %d companies with a newer SEC filing not in our numbers", len(ciks))
    if ciks:
        from .daily import refetch_sec
        refetch_sec(ciks)
    return ciks


def apply(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Live analyze only: mark overdue reports (method v5.2)."""
    c = companies(snap, as_of).set_index("cik")
    st = snap["cik"].map(c["status"]).fillna("ok")
    # a new reporting entity's split quarter is not a missing report (QVCG)
    if "new_entity" in snap:
        st = st.where(~snap["new_entity"].fillna(False).astype(bool), "new_entity")
    snap["report_status"] = st
    snap["report_next_end"] = snap["cik"].map(c["next_end"])
    snap["report_expected"] = snap["cik"].map(c["expected_date"])
    snap["report_due"] = snap["cik"].map(c["due_date"])
    snap["report_nt_filed"] = snap["cik"].map(c["nt_filed"]).fillna(False).astype(bool)
    snap["report_overdue"] = st.isin(["missing_ours", "late_company"])
    log.info("Freshness: %s", st.value_counts().to_dict())
    return snap
