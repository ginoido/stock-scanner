"""Yahoo financial statements: the free source that replaces EODHD
Fundamentals after the subscription ends (user 2026-12-15).

Two uses:
  1. Foreign filers without interim reports at the SEC (no 6-K numbers):
     their newest quarters / halves and fiscal years come from Yahoo,
     through the same builder and checks as the EODHD ones
     (`eodhd_interim.build(source="yahoo")` -> table `sec_facts_yahoo`,
     form "YAHOO", warning `statements_from_yahoo`).
  2. A second, independent source for the standing control of our numbers
     (`eodhd_check.run(source="yahoo")` -> report yahoo_compare.json).

Yahoo gives about 5 recent quarters and 4-5 fiscal years per company, in
the company's financial currency (`yahoo_info.financialCurrency`), without
filing dates (a conservative period end + 60 days is used, as for EODHD).

    python -m scanner yahoo-statements [all|stale|<TICKER> ...]
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger(__name__)

TABLE = "yahoo_statements"
STATEMENTS = {"income_stmt": "Income_Statement", "balance_sheet": "Balance_Sheet", "cashflow": "Cash_Flow"}
FREQS = {"quarterly": "quarterly", "yearly": "yearly"}
# Yahoo row -> the EODHD field name the builders and checks already use
# (first Yahoo row found wins)
FIELD_MAP = {
    "Income_Statement": {
        "totalRevenue": ["TotalRevenue", "OperatingRevenue"],
        "netIncome": ["NetIncome", "NetIncomeCommonStockholders"],   # as EODHD: before preferred dividends (GEL)
        "operatingIncome": ["OperatingIncome", "TotalOperatingIncomeAsReported"],
        "incomeBeforeTax": ["PretaxIncome"],
        "incomeTaxExpense": ["TaxProvision"],
        "interestExpense": ["InterestExpense", "InterestExpenseNonOperating"],
        "depreciationAndAmortization": ["ReconciledDepreciation", "DepreciationAndAmortizationInIncomeStatement"],
    },
    "Cash_Flow": {
        "totalCashFromOperatingActivities": ["OperatingCashFlow", "CashFlowFromContinuingOperatingActivities"],
        "capitalExpenditures": ["CapitalExpenditure", "CapitalExpenditureReported"],
        "depreciation": ["DepreciationAndAmortization", "DepreciationAmortizationDepletion"],
    },
    "Balance_Sheet": {
        "cash": ["CashAndCashEquivalents", "CashCashEquivalentsAndShortTermInvestments"],
        "cashAndEquivalents": ["CashAndCashEquivalents"],
        "totalStockholderEquity": ["StockholdersEquity", "CommonStockEquity"],
        "totalAssets": ["TotalAssets"],
        "totalLiab": ["TotalLiabilitiesNetMinorityInterest"],
        "totalCurrentAssets": ["CurrentAssets"],
        "totalCurrentLiabilities": ["CurrentLiabilities"],
        "propertyPlantAndEquipmentNet": ["NetPPE"],
        "shortLongTermDebt": ["CurrentDebt"],
        "longTermDebt": ["LongTermDebt"],
        "goodWill": ["Goodwill"],
        "intangibleAssets": ["OtherIntangibleAssets"],
        "inventory": ["Inventory"],
    },
}
KEEP_ROWS = {r for st in FIELD_MAP.values() for rows in st.values() for r in rows}


def fetch(ticker: str) -> pd.DataFrame:
    """One ticker's statements as long rows (ticker, freq, statement, row, end, value)."""
    import yfinance as yf
    from .sources.yahoo import yahoo_symbol
    t = yf.Ticker(yahoo_symbol(ticker))
    out = []
    for meth, sheet in STATEMENTS.items():
        for freq in FREQS:
            try:
                d = getattr(t, f"get_{meth}")(freq=freq)
            except Exception as e:   # noqa: BLE001 - one bad statement must not stop the rest
                log.debug("%s %s %s: %s", ticker, meth, freq, e)
                continue
            if d is None or d.empty:
                continue
            d = d[d.index.isin(KEEP_ROWS)]
            if d.empty:
                continue
            long = d.stack().rename("value").reset_index()
            long.columns = ["row", "end", "value"]
            long["ticker"], long["freq"], long["statement"] = ticker, freq, sheet
            out.append(long)
    if not out:
        return pd.DataFrame(columns=["ticker", "freq", "statement", "row", "end", "value"])
    df = pd.concat(out, ignore_index=True)
    df["end"] = pd.to_datetime(df["end"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df.dropna(subset=["end", "value"])[["ticker", "freq", "statement", "row", "end", "value"]]


def collect(tickers: list[str], workers: int = 3, pause: float = 0.3, merge: bool = True) -> pd.DataFrame:
    """Fetch and store. With merge, the history ACCUMULATES: Yahoo shows only
    ~5 quarters, so older quarters already stored are kept (a newer fetch
    of the same period replaces it). That is what lets a 9-month
    year-to-date be compared with last year's after a few months."""
    tickers = list(dict.fromkeys(tickers))
    frames, failed = [], 0
    t0 = time.time()

    def one(tk):
        time.sleep(pause)
        return fetch(tk)

    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(one, tk): tk for tk in tickers}
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                df = fut.result()
            except Exception as e:   # noqa: BLE001
                log.warning("Yahoo statements %s: %s", futs[fut], e)
                df = None
            if df is None or df.empty:
                failed += 1
            else:
                frames.append(df)
            if i % 250 == 0:
                log.info("Yahoo statements: %d / %d (%.0f s)", i, len(tickers), time.time() - t0)
    new = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["ticker", "freq", "statement", "row", "end", "value"])
    new["fetched"] = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    if merge and store.has_table(TABLE):
        old = store.load_table(TABLE)
        key = ["ticker", "freq", "statement", "row", "end"]
        new = pd.concat([old, new], ignore_index=True).drop_duplicates(key, keep="last")
    new["end"] = pd.to_datetime(new["end"]).astype("datetime64[us]")
    new["fetched"] = pd.to_datetime(new["fetched"]).astype("datetime64[us]")
    store.save_table(new, TABLE)
    log.info("Yahoo statements: %d tickers fetched, %d without statements; table %d rows, %d tickers",
             len(tickers) - failed, failed, len(new), new["ticker"].nunique())
    return new


def currencies() -> pd.Series:
    """Ticker -> financial (statement) currency at Yahoo."""
    if not store.has_table("yahoo_info"):
        return pd.Series(dtype=object)
    i = store.load_table("yahoo_info", columns=["ticker", "financialCurrency"]).drop_duplicates("ticker", keep="last")
    return i.set_index("ticker")["financialCurrency"].astype(str).str.upper()


def as_eodhd(df: pd.DataFrame, currency: str | None) -> dict:
    """One ticker's long rows -> the EODHD 'Financials' layout:
    {sheet: {"currency_symbol": c, "quarterly"|"yearly": {date: {field: v}}}}."""
    out: dict = {}
    for sheet, fields in FIELD_MAP.items():
        s = df[df["statement"] == sheet]
        ok = isinstance(currency, str) and currency.upper() not in ("", "NAN", "NONE")
        block: dict = {"currency_symbol": currency.upper() if ok else ""}
        for freq in FREQS:
            f = s[s["freq"] == freq]
            per: dict = {}
            for end, g in f.groupby("end"):
                vals = dict(zip(g["row"], g["value"]))
                rec = {}
                for field, rows in fields.items():
                    v = next((vals[r] for r in rows if r in vals and vals[r] == vals[r]), None)
                    if v is not None:
                        rec[field] = float(v)
                if rec:
                    per[pd.Timestamp(end).strftime("%Y-%m-%d")] = rec
            block[freq] = per
        out[sheet] = block
    return out


def quarters() -> pd.DataFrame:
    """Yahoo quarters in the layout of `eodhd_check.quarters()` (cik,
    code, date, flows, equity, cash, currency), for the standing check."""
    if not store.has_table(TABLE):
        return pd.DataFrame()
    y = store.load_table(TABLE)
    y = y[y["freq"] == "quarterly"]
    u = store.load_table("universe", columns=["cik", "ticker"]).drop_duplicates("ticker")
    cur = currencies()
    rows = []
    for tk, g in y.groupby("ticker"):
        fin = as_eodhd(g, cur.get(tk))
        cik = u.loc[u["ticker"] == tk, "cik"]
        if cik.empty:
            continue
        q = {k: fin[k]["quarterly"] for k in ("Income_Statement", "Cash_Flow", "Balance_Sheet")}
        for date in set().union(*[set(v) for v in q.values()]):
            inc, cf, bs = (q[k].get(date) or {} for k in ("Income_Statement", "Cash_Flow", "Balance_Sheet"))
            rows.append({"cik": int(cik.iloc[0]), "code": tk, "date": pd.Timestamp(date),
                         "ttm_revenue": inc.get("totalRevenue", np.nan),
                         "ttm_operating_income": inc.get("operatingIncome", np.nan),
                         "ttm_net_income": inc.get("netIncome", np.nan),
                         "ttm_operating_cash_flow": cf.get("totalCashFromOperatingActivities", np.nan),
                         "ttm_capex": cf.get("capitalExpenditures", np.nan),
                         "equity": bs.get("totalStockholderEquity", np.nan),
                         "cash": bs.get("cashAndEquivalents", bs.get("cash", np.nan)),
                         "currency": cur.get(tk)})
    return pd.DataFrame(rows).sort_values(["cik", "date"]).reset_index(drop=True) if rows else pd.DataFrame()


def stale_tickers() -> list[str]:
    """Tickers of the foreign filers without a recent SEC period."""
    from .eodhd_interim import _stale
    return _stale()["ticker"].dropna().astype(str).tolist()
