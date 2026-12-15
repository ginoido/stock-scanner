"""Stale foreign filers updated from EODHD's statements (method v3.4,
decision 9, approved by the user 2026-12-03).

About 50 foreign filers have no newer statements than their last 20-F /
40-F in SEC data, and Claude found no interim statements in their 6-Ks.
EODHD Fundamentals (downloaded in full on 2026-12-02/03,
data/raw/eodhd/fundamentals) has their quarterly / half-year statements.
Earlier check: 86 of 92 balance-sheet values agreed with the 6-Ks within 2%.

For each stale company (`interim.stale_foreign`) with an EODHD code of the
same CIK:
  - fiscal years newer than ours: full-year flows + year-end balance sheet;
  - the latest interim period: year-to-date flows (this year and the same
    months last year, summed from EODHD's quarters / halves) + balance sheet.
Facts go to table `sec_facts_eodhd` (form "EODHD"), which `fundamentals`
adds like the 6-K facts; `analysis` flags the companies
(`statements_from_eodhd`). The same checks as the Claude 6-K numbers
(`interim.sanity`) must pass. Currency: converted to the company's own
statement currency when EODHD uses another one.

python -m scanner eodhd-interim
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger(__name__)

# our line item -> EODHD field(s), first found wins
FLOW_FIELDS = {
    "revenue": [("Income_Statement", "totalRevenue")],
    "net_income": [("Income_Statement", "netIncome")],
    "operating_income": [("Income_Statement", "operatingIncome")],
    "pretax_income": [("Income_Statement", "incomeBeforeTax")],
    "income_tax": [("Income_Statement", "incomeTaxExpense")],
    "interest_expense": [("Income_Statement", "interestExpense")],
    "depreciation_amortization": [("Income_Statement", "depreciationAndAmortization"), ("Cash_Flow", "depreciation")],
    "operating_cash_flow": [("Cash_Flow", "totalCashFromOperatingActivities")],
    "capex": [("Cash_Flow", "capitalExpenditures")],
}
STOCK_FIELDS = {
    "cash": [("Balance_Sheet", "cash"), ("Balance_Sheet", "cashAndEquivalents")],
    "equity": [("Balance_Sheet", "totalStockholderEquity")],
    "total_assets": [("Balance_Sheet", "totalAssets")],
    "total_liabilities": [("Balance_Sheet", "totalLiab")],
    "current_assets": [("Balance_Sheet", "totalCurrentAssets")],
    "current_liabilities": [("Balance_Sheet", "totalCurrentLiabilities")],
    "ppe_net": [("Balance_Sheet", "propertyPlantAndEquipmentNet")],
    "debt_current": [("Balance_Sheet", "shortLongTermDebt"), ("Balance_Sheet", "shortTermDebt")],
    "long_term_debt_noncurrent": [("Balance_Sheet", "longTermDebt")],
    "goodwill": [("Balance_Sheet", "goodWill")],
    "intangibles": [("Balance_Sheet", "intangibleAssets")],
    "inventory": [("Balance_Sheet", "inventory")],
}
ABS_FIELDS = {"capex", "interest_expense", "depreciation_amortization"}   # sign varies at EODHD


def _num(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return np.nan
    return v


def _get(stmts: dict, freq: str, date: str, spec: list) -> float:
    for st, field in spec:
        v = _num((((stmts.get(st) or {}).get(freq) or {}).get(date) or {}).get(field))
        if v == v:
            return v
    return np.nan


def _filed(stmts: dict, freq: str, date: str) -> pd.Timestamp:
    row = ((stmts.get("Income_Statement") or {}).get(freq) or {}).get(date) or {}
    f = pd.to_datetime(row.get("filing_date"), errors="coerce")
    end = pd.Timestamp(date)
    # EODHD sometimes stores the period end as the filing date: then a
    # conservative 60 days later (point in time)
    return f if pd.notna(f) and f > end else end + pd.Timedelta(days=60)


def _periods(stmts: dict, freq: str) -> list[str]:
    return sorted((((stmts.get("Income_Statement") or {}).get(freq)) or {}).keys())


def _ytd(stmts: dict, fy_start: pd.Timestamp, end: pd.Timestamp, dates: list[str]) -> dict | None:
    """Sum of EODHD's interim periods from fy_start to end (quarters or
    halves, the spacing tells); None unless they cover it exactly."""
    inside = [d for d in dates if fy_start < pd.Timestamp(d) <= end]
    if not inside:
        return None
    prev = fy_start - pd.Timedelta(days=1)
    for d in inside:   # every step 3 or 6 months, no gap
        gap = (pd.Timestamp(d) - prev).days
        if not (80 <= gap <= 100 or 170 <= gap <= 195):
            return None
        prev = pd.Timestamp(d)
    out = {}
    for item, spec in FLOW_FIELDS.items():
        vals = [_get(stmts, "quarterly", d, spec) for d in inside]
        if all(v == v for v in vals):
            out[item] = float(np.sum(np.abs(vals) if item in ABS_FIELDS else vals))
    return out


def _fx(rates, cur: str, to: str, start, end) -> float:
    if cur == to:
        return 1.0
    from .interim import fx_factor
    return fx_factor(rates, cur, to, start, end)


def _stale() -> pd.DataFrame:
    """Like interim.stale_foreign, but the latest period is taken from the
    SEC facts alone (sec_facts + 6-K + instance facts), so a company stays a
    candidate after its EODHD facts made fundamentals_latest newer."""
    from .interim import STALE_DAYS, stale_foreign
    as_of = pd.Timestamp.today().normalize()
    ends = []
    for t in ("sec_facts", "sec_facts_interim", "sec_facts_instances", "sec_facts_rpages"):
        if store.has_table(t):
            ends.append(store.load_table(t, columns=["cik", "end"]).groupby("cik")["end"].max())
    sec_end = pd.concat(ends, axis=1).max(axis=1)
    d = stale_foreign(as_of + pd.Timedelta(days=36500))   # every 20-F / 40-F filer
    d["period_end"] = pd.to_datetime(d["cik"].map(sec_end)).fillna(d["period_end"])
    # the last ANNUAL period end known from SEC: the newest fiscal year end
    return d[(as_of - d["period_end"]).dt.days > STALE_DAYS].reset_index(drop=True)


SOURCES = {   # source -> (facts table, checks table, form)
    "eodhd": ("sec_facts_eodhd", "eodhd_interim_checks", "EODHD"),
    "yahoo": ("sec_facts_yahoo", "yahoo_interim_checks", "YAHOO"),
}


def build(source: str = "eodhd") -> pd.DataFrame:
    """source "eodhd": the frozen download (2026-12-02); source "yahoo":
    yahoo_statements.py (free, refreshed by `daily`), only for periods newer
    than both the SEC and the EODHD facts (2026-12-15)."""
    from . import eodhd_extra, fx
    from .interim import _concepts, sanity, CURRENCY_ALIASES
    table, check_table, form = SOURCES[source]
    stale = _stale()
    if not len(stale):
        log.info("No stale foreign filers")
        return pd.DataFrame()
    if source == "eodhd":
        gen = store.load_table("eodhd_general", columns=["code", "cik", "exchange", "fiscalyearend"])
        gen = gen[gen["cik"].isin(stale["cik"])]
        # one EODHD code per CIK: prefer the US listing
        gen = gen.assign(_us=gen["exchange"].isin(["NYSE", "NASDAQ", "NYSE MKT", "NYSE ARCA", "BATS", "US"])) \
            .sort_values("_us").groupby("cik").tail(1)
        code_cik = dict(zip(gen["code"].astype(str), gen["cik"].astype(int)))
        raw = {c: d for c, d in eodhd_extra.iter_raw() if c in code_cik}
    else:
        from . import yahoo_statements as ys
        code_cik = dict(zip(stale["ticker"].astype(str), stale["cik"].astype(int)))
        y = store.load_table(ys.TABLE) if store.has_table(ys.TABLE) else pd.DataFrame(columns=["ticker"])
        cur = ys.currencies()
        raw = {tk: {"Financials": ys.as_eodhd(g, cur.get(tk))} for tk, g in y[y["ticker"].isin(code_cik)].groupby("ticker")}
        if store.has_table("sec_facts_eodhd"):   # newer than the EODHD facts too
            e_end = store.load_table("sec_facts_eodhd", columns=["cik", "end"]).groupby("cik")["end"].max()
            stale = stale.assign(period_end=pd.concat(
                [pd.to_datetime(stale["period_end"]), pd.to_datetime(stale["cik"].map(e_end))], axis=1).max(axis=1))
    concepts = _concepts()
    facts = store.load_table("sec_facts", columns=["cik", "taxonomy"])
    tax_of = facts[facts["taxonomy"].isin(["us-gaap", "ifrs-full"])].groupby("cik")["taxonomy"].agg(
        lambda t: t.value_counts().index[0])
    last = store.load_table("fundamentals_latest", columns=["cik", "period_end", "ttm_revenue",
                                                            "ttm_net_income", "total_assets"]) \
        .set_index(["cik", "period_end"])
    sector = store.load_table("universe", columns=["cik", "sector"]).drop_duplicates("cik").set_index("cik")["sector"]
    rates = fx.usd_rates()
    rows, checks = [], []
    for r in stale.itertuples():
        code = next((c for c, k in code_cik.items() if k == r.cik), None)
        data = raw.get(code) if code else None
        stmts = (data or {}).get("Financials") or {}
        if not stmts:
            checks.append({"cik": r.cik, "ticker": r.ticker, "problem": f"no {form} statements"})
            continue
        cur_e = ((stmts.get("Income_Statement") or {}).get("currency_symbol") or "").upper()
        cur_e = CURRENCY_ALIASES.get(cur_e, cur_e)
        stmt = str(r.currency).upper()
        if not cur_e and source == "yahoo":   # Yahoo without a financial currency: the statements' own
            cur_e = stmt
        tax = tax_of.get(r.cik, "ifrs-full")
        ours = pd.Timestamp(r.period_end)

        def emit(item, val, start, end, fp, filed, kind):
            t = tax if concepts.get(item, {}).get(tax) else "us-gaap"
            concept = concepts.get(item, {}).get(t)
            if not concept or val != val:
                return
            k = _fx(rates, cur_e, stmt, start if kind == "flow" else end, end)
            if k != k:
                return
            rows.append((r.cik, t, concept, stmt, float(val) * k, start if kind == "flow" else pd.NaT, end,
                         end.year, fp, form, filed, f"{source}:{code}:{end.date()}", None))

        # 1) full fiscal years newer than ours
        years = [d for d in _periods(stmts, "yearly") if pd.Timestamp(d) > ours]
        n_before = len(rows)
        for d in years:
            end = pd.Timestamp(d)
            start = end - pd.DateOffset(years=1) + pd.Timedelta(days=1)
            filed = _filed(stmts, "yearly", d)
            for item, spec in FLOW_FIELDS.items():
                v = _get(stmts, "yearly", d, spec)
                emit(item, abs(v) if item in ABS_FIELDS else v, start, end, "FY", filed, "flow")
            for item, spec in STOCK_FIELDS.items():
                emit(item, _get(stmts, "yearly", d, spec), start, end, "FY", filed, "stock")
        # 2) the latest interim period after the last fiscal year end
        qs = _periods(stmts, "quarterly")
        ys = [pd.Timestamp(d) for d in _periods(stmts, "yearly")]
        fy_end = max([y for y in ys if qs and y < pd.Timestamp(qs[-1]) - pd.Timedelta(days=20)], default=ours)
        q_after = [d for d in qs if pd.Timestamp(d) > max(fy_end, ours) + pd.Timedelta(days=20)]
        if q_after:
            end = pd.Timestamp(q_after[-1])
            fy_start = fy_end + pd.Timedelta(days=1)
            cur = _ytd(stmts, fy_start, end, qs)
            prior = _ytd(stmts, fy_start - pd.DateOffset(years=1), end - pd.DateOffset(years=1), qs)
            months = int(round((end - fy_end).days / 30.4))
            if cur and prior and months in (3, 6, 9):
                bs = {i: _get(stmts, "quarterly", q_after[-1], spec) for i, spec in STOCK_FIELDS.items()}
                k_bs = _fx(rates, cur_e, stmt, end, end)
                rr = {"cik": r.cik, "last_period_end": fy_end, "months_ytd": months,
                      "sector": sector.get(r.cik)}
                rr.update({f"{i}_current": v * k_bs for i, v in bs.items() if v == v})
                k_c = _fx(rates, cur_e, stmt, fy_start, end)
                k_p = _fx(rates, cur_e, stmt, fy_start - pd.DateOffset(years=1), end - pd.DateOffset(years=1))
                rr.update({f"{i}_current": v * k_c for i, v in cur.items()})
                rr.update({f"{i}_prior": v * k_p for i, v in prior.items()})
                problem = sanity(rr, 1.0, last) if not years else ""
                checks.append({"cik": r.cik, "ticker": r.ticker, "period_end": end, "problem": problem})
                if not problem:
                    filed = _filed(stmts, "quarterly", q_after[-1])
                    fp = {3: "Q1", 6: "Q2", 9: "Q3"}[months]
                    for i, v in cur.items():
                        emit(i, v, fy_start, end, fp, filed, "flow")
                    for i, v in prior.items():
                        emit(i, v, fy_start - pd.DateOffset(years=1), end - pd.DateOffset(years=1), fp, filed, "flow")
                    for i, v in bs.items():
                        emit(i, v, fy_start, end, fp, filed, "stock")
            else:
                checks.append({"cik": r.cik, "ticker": r.ticker, "period_end": end,
                               "problem": "interim periods do not cover the year to date"})
        elif len(rows) == n_before:
            checks.append({"cik": r.cik, "ticker": r.ticker, "problem": f"{form} not newer"})
    out = pd.DataFrame(rows, columns=["cik", "taxonomy", "concept", "unit", "val", "start", "end",
                                      "fy", "fp", "form", "filed", "accn", "frame"])
    for c in ("start", "end", "filed"):
        out[c] = pd.to_datetime(out[c]).astype("datetime64[us]")
    store.save_table(out, table)
    ch = pd.DataFrame(checks)
    store.save_table(ch, check_table)
    bad = ch[ch["problem"].astype(bool)] if len(ch) else ch
    log.info("%s: %d facts for %d of %d stale foreign filers; not used: %s",
             table, len(out), out["cik"].nunique(), len(stale),
             bad["problem"].str.split(":").str[0].value_counts().to_dict() if len(bad) else {})
    return out
