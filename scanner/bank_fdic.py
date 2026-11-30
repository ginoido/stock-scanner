"""Banks that report to the FDIC instead of the SEC (e.g. Bank OZK).

For listed banks with no SEC financial data, quarterly statements are built
from FDIC call reports: assets, deposits, loans, equity, and twelve-month
net income from the reported (annualized) ROE. FDIC figures are in
thousands of dollars. Call reports are due ~30 days after quarter end, so
the data counts as public 45 days after the quarter.
"""
from __future__ import annotations

import pandas as pd

from . import store
from .sources.sec import clean_name

PUBLIC_LAG = pd.Timedelta(days=45)


def fdic_fundamentals(universe: pd.DataFrame, fundamentals: pd.DataFrame) -> pd.DataFrame:
    have = set(fundamentals["cik"])
    banks = universe[(universe["sub_industry"] == "bank") & ~universe["cik"].isin(have)]
    if banks.empty or not store.has_table("fdic_financials"):
        return pd.DataFrame()
    fdic = store.load_table("fdic_financials")
    fdic["key_bank"] = fdic["namefull"].map(clean_name)
    fdic["key_hc"] = fdic["namehcr"].fillna("").map(clean_name)
    rows = []
    for b in banks.itertuples():
        key = clean_name(b.name)
        match = fdic[(fdic["key_bank"] == key) | (fdic["key_hc"] == key)]
        if match.empty:
            continue
        # a holding company may own several banks: add them up per quarter
        q = match.groupby("repdte").agg(asset=("asset", "sum"), dep=("dep", "sum"),
                                        lnlsnet=("lnlsnet", "sum"), eq=("eq", "sum"),
                                        roe=("roe", "median")).reset_index()
        for r in q.itertuples():
            rows.append({"cik": b.cik, "period_end": r.repdte, "fp": None,
                         "available_date": r.repdte + PUBLIC_LAG, "currency": "USD",
                         "total_assets": r.asset * 1e3, "deposits": r.dep * 1e3,
                         "loans_net": r.lnlsnet * 1e3, "equity": r.eq * 1e3,
                         "ttm_net_income": r.roe / 100 * r.eq * 1e3, "source": "fdic"})
    return pd.DataFrame(rows)


def append_fdic_banks() -> int:
    u = store.load_table("universe")
    n = 0
    for name in ("fundamentals_latest", "fundamentals_pit"):
        f = store.load_table(name)
        f = f[f.get("source", pd.Series("sec", index=f.index)).fillna("sec") != "fdic"] \
            if "source" in f else f
        extra = fdic_fundamentals(u, f)
        if not extra.empty:
            f = pd.concat([f, extra], ignore_index=True)
            n = extra["cik"].nunique()
        store.save_table(f, name)
    return n
