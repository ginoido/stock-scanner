"""Standing control: our statements vs EODHD's independent figures.

EODHD Fundamentals were downloaded once (2026-12-02, raw files in
data/raw/eodhd/fundamentals/). Their quarters are parsed once into the
table `eodhd_quarters`; every run then compares our point-in-time TTM and
balance-sheet values (`fundamentals_pit`) with EODHD's for the SAME
company (CIK), period end and currency, since 2019.

Output:
- table `check_eodhd` (one row per company x period x item that is off),
- report data/raw/checks/eodhd_compare.json (per item: compared, share
  within 5%, off > 25%; and the off items of the latest period of stocks
  called "cheap"),
- a log WARNING when an item's share within 5% falls by more than one
  point against the previous report (a regression in our pipeline), or a
  "cheap" stock has a big gap in revenue / net income / operating cash flow.

Known definitional gaps (control checklist item 39), not errors: EODHD's
D&A includes acquired amortization; its debt includes operating leases;
semiannual reporters are doubled in EODHD's 4-quarter sums; a few foreign
companies are in another currency there (skipped: currencies must match).
After the subscription ends (2027-01) no new EODHD quarters arrive: the
check keeps guarding the history, the newest periods drop out.
"""
from __future__ import annotations

import glob
import gzip
import json
import logging

import numpy as np
import pandas as pd

from . import store
from .settings import CONFIG_DIR, RAW_DIR

log = logging.getLogger(__name__)

RAW_GLOB = str(RAW_DIR / "eodhd" / "fundamentals" / "part_*.jsonl.gz")
REPORT = RAW_DIR / "checks" / "eodhd_compare.json"
REPORT_YAHOO = RAW_DIR / "checks" / "yahoo_compare.json"
SINCE = "2019-01-01"
# ours -> EODHD (flows are trailing 12 months, summed from 4 quarters)
FLOWS = {"ttm_revenue": ("Income_Statement", "totalRevenue"),
         "ttm_operating_income": ("Income_Statement", "operatingIncome"),
         "ttm_net_income": ("Income_Statement", "netIncome"),
         "ttm_operating_cash_flow": ("Cash_Flow", "totalCashFromOperatingActivities"),
         "ttm_capex": ("Cash_Flow", "capitalExpenditures")}
STOCKS = {"equity": "totalStockholderEquity", "cash": "cashAndEquivalents"}
KEY_ITEMS = ["ttm_revenue", "ttm_net_income", "ttm_operating_cash_flow"]   # alert on these
# reviewed gaps (EODHD's error or a definition), never alerted again
ACCEPTED = CONFIG_DIR / "eodhd_check_accepted.csv"
# banks / BDCs: "revenue" and operating cash flow are not comparable (loans
# held for sale, investment purchases) and their models do not use them
FIN_MODELS = "bank|bdc"
WITHIN, OFF = 0.05, 0.25


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def parse_raw() -> pd.DataFrame:
    """EODHD quarterly statements -> one row per company (CIK) and quarter."""
    rows = []
    for path in sorted(glob.glob(RAW_GLOB)):
        with gzip.open(path, "rt") as fh:
            for line in fh:
                d = json.loads(line)
                data = d.get("data") or {}
                cik = _num((data.get("General") or {}).get("CIK"))
                fin = data.get("Financials") or {}
                if np.isnan(cik) or not fin:
                    continue
                q = {k: ((fin.get(k) or {}).get("quarterly") or {})
                     for k in ("Income_Statement", "Cash_Flow", "Balance_Sheet")}
                for date in set().union(*[set(v) for v in q.values()]):
                    r = {"cik": int(cik), "code": d["code"], "date": date}
                    for item, (sheet, key) in FLOWS.items():
                        r[item] = _num((q[sheet].get(date) or {}).get(key))
                    bs = q["Balance_Sheet"].get(date) or {}
                    r["equity"] = _num(bs.get("totalStockholderEquity"))
                    r["cash"] = _num(bs.get("cashAndEquivalents")) if bs.get("cashAndEquivalents") is not None \
                        else _num(bs.get("cash"))
                    r["currency"] = next((x.get("currency_symbol") for x in (q[s].get(date) for s in q)
                                          if x and x.get("currency_symbol")), None)
                    rows.append(r)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out = out.dropna(subset=["date"]).sort_values(["cik", "code", "date"])
    # one listing per company: the one with the most quarters
    n = out.groupby(["cik", "code"]).size().rename("n").reset_index()
    best = n.sort_values("n").drop_duplicates("cik", keep="last")[["cik", "code"]]
    return out.merge(best, on=["cik", "code"]).reset_index(drop=True)


def eodhd_ttm(q: pd.DataFrame) -> pd.DataFrame:
    """Trailing 12 months: the sum of 4 consecutive quarters spanning <= 380 days."""
    q = q.sort_values(["cik", "date"]).copy()
    g = q.groupby("cik")
    span = (q["date"] - g["date"].shift(3)).dt.days
    for item in FLOWS:
        s = g[item].rolling(4, min_periods=4).sum().reset_index(level=0, drop=True)
        q[item] = s.where(span.between(250, 380))
    q["ttm_capex"] = q["ttm_capex"].abs()
    return q


def quarters(rebuild: bool = False) -> pd.DataFrame:
    if store.has_table("eodhd_quarters") and not rebuild:
        return store.load_table("eodhd_quarters")
    q = parse_raw()
    if not q.empty:
        store.save_table(q, "eodhd_quarters")
        log.info("EODHD quarters parsed: %d rows, %d companies", len(q), q["cik"].nunique())
    return q


def compare(ours: pd.DataFrame, theirs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Same CIK, period end and currency. Returns (stats per item, off rows)."""
    e = eodhd_ttm(theirs).rename(columns={"date": "period_end", "currency": "e_currency"})
    o = ours.copy()
    o["period_end"] = pd.to_datetime(o["period_end"])
    if "ttm_capex" in o:
        o["ttm_capex"] = o["ttm_capex"].abs()
    items = list(FLOWS) + list(STOCKS)
    m = o.merge(e[["cik", "period_end", "e_currency"] + items], on=["cik", "period_end"],
                suffixes=("", "_e"))
    m = m[m["currency"].astype(str).eq(m["e_currency"].astype(str))]
    stats, off = [], []
    for item in items:
        x, y = m[item].astype(float), m[item + "_e"].astype(float)
        ok = x.notna() & y.notna() & (y != 0)
        big_of = np.maximum(x.abs(), y.abs())
        rel = (x - y).abs() / big_of
        # material: the gap is more than 2% of revenue (or both lack revenue)
        rev = m["ttm_revenue"].abs().fillna(0)
        bad = ok & (rel > OFF) & ((x - y).abs() > 0.02 * rev)
        stats.append({"item": item, "compared": int(ok.sum()),
                      "within_5pct": round(float((ok & (rel <= WITHIN)).sum() / max(ok.sum(), 1)), 4),
                      "off_25pct": int(bad.sum())})
        t = m.loc[bad, ["cik", "period_end", "currency"]].copy()
        t["item"], t["ours"], t["eodhd"], t["rel"] = item, x[bad], y[bad], rel[bad]
        off.append(t)
    off = pd.concat(off, ignore_index=True) if off else pd.DataFrame()
    return pd.DataFrame(stats), off


def run(source: str = "eodhd") -> dict:
    """source "yahoo" (2026-12-15): the same check against Yahoo's recent
    quarters (yahoo_statements.py), the second source after EODHD ends.
    Yahoo has ~5 quarters, so it guards the newest periods; EODHD the history."""
    if source == "yahoo":
        from . import yahoo_statements
        q, label, report_path, table = yahoo_statements.quarters(), "Yahoo", REPORT_YAHOO, "check_yahoo"
    else:
        q, label, report_path, table = quarters(), "EODHD", REPORT, "check_eodhd"
    if q.empty:
        log.warning("%s check: no statements on disk", label)
        return {}
    cols = ["cik", "period_end", "currency"] + list(FLOWS) + list(STOCKS)
    f = store.load_table("fundamentals_pit", columns=cols)
    f = f[pd.to_datetime(f["period_end"]) >= SINCE].drop_duplicates(["cik", "period_end"], keep="last")
    stats, off = compare(f, q)

    # the latest period of each stock we value, with its decision
    v = store.load_table("valuation_latest", columns=["cik", "ticker", "period_end", "decision", "sector_model"])
    v["period_end"] = pd.to_datetime(v["period_end"])
    latest = off.merge(v, on=["cik", "period_end"]) if not off.empty else off
    if not off.empty:
        store.save_table(off.merge(v[["cik", "ticker", "decision", "sector_model"]], on="cik", how="left"),
                         table)
    if len(latest):
        acc = pd.read_csv(ACCEPTED) if ACCEPTED.exists() else pd.DataFrame(columns=["ticker", "item"])
        done = set(zip(acc["ticker"], acc["item"]))
        fin = latest["sector_model"].fillna("").str.contains(FIN_MODELS)
        keep = latest["decision"].eq("cheap") & latest["item"].isin(KEY_ITEMS) & ~fin \
            & ~pd.Series([(t, i) in done for t, i in zip(latest["ticker"], latest["item"])], index=latest.index)
        cheap = latest[keep]
    else:
        cheap = latest

    prev = json.loads(report_path.read_text()) if report_path.exists() else {}
    report = {"at": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "since": SINCE,
              "items": stats.to_dict("records"),
              "latest_period_off": int(len(latest)),
              "cheap_off": cheap[["ticker", "item", "ours", "eodhd", "rel"]].round(3).to_dict("records")
              if len(cheap) else []}
    for s in report["items"]:
        log.info(label + " check %-24s compared %6d  within 5%% %5.1f%%  off >25%% %d",
                 s["item"], s["compared"], 100 * s["within_5pct"], s["off_25pct"])
    before = {s["item"]: s["within_5pct"] for s in prev.get("items", [])}
    for s in report["items"]:
        if s["item"] in before and s["within_5pct"] < before[s["item"]] - 0.01:
            log.warning(label + " check: %s within 5%% fell %.1f%% -> %.1f%% since the last report: "
                        "a change in our pipeline?", s["item"], 100 * before[s["item"]], 100 * s["within_5pct"])
    for r in report["cheap_off"]:
        log.warning(label + " check: cheap stock %s, %s ours %.4g vs theirs %.4g", r["ticker"], r["item"],
                    r["ours"], r["eodhd"])
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=1, default=str))
    return report
