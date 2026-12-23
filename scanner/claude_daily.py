"""Paid Claude steps in the daily update: only on NEW filings.

    python -m scanner claude-daily [dry]   # `dry`: show what would be sent

Four tasks, each sent only for filings not processed before:
  - interim: foreign filers' new 6-Ks newer than their latest statements
    (each 6-K is checked once; most are press releases without statements);
  - debt: companies whose debt is read from the filing text (or still
    unknown), when a newer 10-Q / 10-K / 20-F is filed;
  - captive: the finance-arm parents (Ford, GM, Toyota...), new 10-Q / 10-K
    / 20-F; 3 runs with the 2-of-3 agreement rule, as in the full run;
  - oil: producers' new annual reports (reserves are yearly).
A spending guard skips a task when the estimate would pass the daily budget
or the month's total would pass MONTH_BUDGET (the user's cap is $10/month,
alert at $5). Run names and the month's estimated spend are kept in
data/state.json; results are added to the existing tables.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd

from . import store
from .daily import load_state, mark_done

log = logging.getLogger(__name__)

DAY_BUDGET = 0.50      # USD per daily run (estimate)
MONTH_BUDGET = 4.00    # USD per calendar month for the daily runs (estimate)
# Haiku 5.5 batch prices used by the extraction modules ($ per million tokens)
PRICE_IN, PRICE_OUT = 0.05, 0.25
CHARS_PER_TOKEN = 3.2
SAFETY = 2.0           # estimates are doubled before checking the budget
INTERIM_LOOKBACK_DAYS = 30
DEBT_FORMS = ("10-Q", "10-K", "20-F")
DEBT_MAX_AGE_MONTHS = 15


def _state() -> dict:
    return load_state().get("claude", {})


def _save_state(c: dict) -> None:
    mark_done("claude", **{k: v for k, v in c.items() if k != "at"})


def _estimate(chars: int, n: int, runs: int = 1) -> float:
    return runs * SAFETY * (chars / CHARS_PER_TOKEN / 1e6 * PRICE_IN + n * 2000 / 1e6 * PRICE_OUT)


def _month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


class Budget:
    def __init__(self):
        c = _state()
        self.month_spent = c.get("spent", {}).get(_month(), 0.0)
        self.day_spent = 0.0

    def allows(self, cost: float, what: str) -> bool:
        if self.day_spent + cost > DAY_BUDGET or self.month_spent + cost > MONTH_BUDGET:
            log.warning("Claude budget: %s skipped (estimate $%.3f; today $%.3f of $%.2f, "
                        "month $%.3f of $%.2f)", what, cost, self.day_spent, DAY_BUDGET,
                        self.month_spent, MONTH_BUDGET)
            return False
        return True

    def spend(self, cost: float) -> None:
        self.day_spent += cost
        self.month_spent += cost
        c = _state()
        c.setdefault("spent", {})[_month()] = round(self.month_spent, 4)
        _save_state(c)


def _filings(forms) -> pd.DataFrame:
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate",
                                                 "reportDate", "primaryDocument"])
    f = f[f["form"].isin(forms)]
    return f.assign(filingDate=pd.to_datetime(f["filingDate"]),
                    reportDate=pd.to_datetime(f["reportDate"], errors="coerce"))


def _run_name(prefix: str) -> str:
    return f"{prefix}_d{datetime.now(timezone.utc):%Y%m%d}"


# ---------------------------------------------------------------- interim

def interim_candidates() -> pd.DataFrame:
    """New 6-Ks of foreign filers, filed after their latest statements and
    not checked before."""
    fl = store.load_table("fundamentals_latest", columns=["cik", "period_end", "currency"])
    last = fl.sort_values("period_end").groupby("cik").tail(1)
    f = _filings(["10-K", "20-F", "40-F", "6-K", "6-K/A"])
    annual = f[f["form"].isin(["10-K", "20-F", "40-F"])].sort_values("filingDate").groupby("cik")["form"].last()
    u = store.load_table("universe", columns=["cik", "ticker"])
    foreign = u[u["cik"].map(annual).isin(["20-F", "40-F"])].merge(last, on="cik")
    k = f[f["form"].isin(["6-K", "6-K/A"]) & f["cik"].isin(foreign["cik"])].merge(foreign, on="cik")
    since = pd.Timestamp.today().normalize() - pd.Timedelta(days=INTERIM_LOOKBACK_DAYS)
    k = k[(k["filingDate"] >= since) & (k["filingDate"] > k["period_end"] + pd.Timedelta(days=45))]
    checked = set(_state().get("interim_checked", []))
    # 6-Ks already sent in an earlier run (the full `interim` run or a daily one)
    from .settings import CLEAN_DIR
    for p in CLEAN_DIR.glob("interim*_set.parquet"):
        checked |= set(pd.read_parquet(p, columns=["accessionNumber"])["accessionNumber"])
    return k[~k["accessionNumber"].isin(checked)].reset_index(drop=True)


def run_interim(budget: Budget, dry: bool) -> None:
    from . import interim
    k = interim_candidates()
    log.info("Interim: %d new 6-Ks of foreign filers to check", len(k))
    if k.empty or dry:
        return
    name = _run_name("interim")
    s = interim.prepare_new(name, k)
    c = _state()
    c["interim_checked"] = sorted(set(c.get("interim_checked", [])) | set(k["accessionNumber"]))[-5000:]
    _save_state(c)
    if s.empty:
        return
    cost = _estimate(int(s["chars"].clip(upper=200_000).sum()), len(s))
    if not budget.allows(cost, f"interim ({len(s)} reports)"):
        c = _state()   # not sent: check these 6-Ks again next time
        c["interim_checked"] = [a for a in c["interim_checked"] if a not in set(s["accessionNumber"])]
        _save_state(c)
        return
    try:
        interim.submit(name)
    except Exception:   # nothing was sent (e.g. 403): these reports must come back next time
        c = _state()
        c["interim_checked"] = [a for a in c["interim_checked"] if a not in set(s["accessionNumber"])]
        _save_state(c)
        from .settings import CLEAN_DIR
        (CLEAN_DIR / f"{name}_set.parquet").unlink(missing_ok=True)   # counts as "checked" too
        raise
    interim.collect(name)
    budget.spend(cost)
    c = _state()
    c["interim_runs"] = c.get("interim_runs", []) + [name]
    _save_state(c)
    interim.build(["interim"] + c["interim_runs"])


# ---------------------------------------------------------------- debt

def debt_candidates() -> tuple[set[int], set[str]]:
    """Companies whose debt comes from the text (or is unknown) and whose
    latest 10-Q / 10-K / 20-F is newer than the extracted one."""
    v = store.load_table("valuation_latest", columns=["cik", "model", "warnings"])
    w = v["warnings"].fillna("").astype(str)
    who = set(v.loc[(v["model"] == "not_valued_debt_unknown") | w.str.contains("debt_from_filing_text"),
                    "cik"])
    f = _filings(DEBT_FORMS + ("40-F",))
    # recent filings only: an old 20-F of a company that now files 40-F is no use
    f = f[f["filingDate"] >= pd.Timestamp.today() - pd.DateOffset(months=DEBT_MAX_AGE_MONTHS)]
    latest = f[f["cik"].isin(who)].sort_values("filingDate").groupby("cik").tail(1)
    done = set()
    if store.has_table("debt_extracted"):
        done = set(store.load_table("debt_extracted", columns=["accessionNumber"])["accessionNumber"])
    tried = set(_state().get("debt_tried", []))
    new = latest[~latest["accessionNumber"].isin(done | tried)]
    return set(new["cik"]), set(new["accessionNumber"])


def run_debt(budget: Budget, dry: bool) -> None:
    from . import extract
    ciks, accns = debt_candidates()
    log.info("Debt: %d companies with a new filing", len(ciks))
    if not ciks or dry:
        return
    name = _run_name("debt")
    s = extract.prepare_debt_missing(name, ciks=ciks)
    c = _state()
    c["debt_tried"] = sorted(set(c.get("debt_tried", [])) | accns)[-5000:]
    _save_state(c)
    if s.empty:
        return
    cost = _estimate(int(s["chars"].clip(upper=extract.MAX_CHARS).sum()), len(s))
    if not budget.allows(cost, f"debt ({len(s)} filings)"):
        c = _state()
        c["debt_tried"] = [a for a in c["debt_tried"] if a not in accns]
        _save_state(c)
        return
    try:
        extract.submit(name, run="v1")
    except Exception:   # nothing was sent: try these filings again next time
        c = _state()
        c["debt_tried"] = [a for a in c["debt_tried"] if a not in accns]
        _save_state(c)
        raise
    extract.collect(name, run="v1")
    budget.spend(cost)
    c = _state()
    c["debt_runs"] = c.get("debt_runs", []) + [name]
    _save_state(c)
    got = extract.apply_debt(name, run="v1")   # also rebuilds debt_extracted with all runs
    # Not found in the main text (balance sheet in an exhibit, 40-F): retry
    # on SEC's rendered statement pages (R pages), as the full run does
    left = ciks - set(got.loc[got["run"] == name, "cik"])
    if left:
        _debt_retry(budget, left)


def _debt_retry(budget: Budget, ciks: set[int]) -> None:
    from . import extract
    name = _run_name("debt_retry")
    s = extract.prepare_debt_retry(name, ciks=ciks)
    if s.empty:
        return
    cost = _estimate(int(s["chars"].sum()), len(s))
    if not budget.allows(cost, f"debt retry ({len(s)} filings)"):
        return
    extract.submit(name, run="v1")
    extract.collect(name, run="v1")
    budget.spend(cost)
    c = _state()
    c["debt_runs"] = c.get("debt_runs", []) + [name]
    _save_state(c)
    extract.apply_debt(name, run="v1")


# ---------------------------------------------------------------- captive

def run_captive(budget: Budget, dry: bool) -> None:
    from . import captive
    if not store.has_table("captive_set"):
        return
    old = store.load_table("captive_set")
    u = store.load_table("universe", columns=["cik", "ticker"])
    u = u[u["ticker"].isin(captive.CAPTIVES)]
    f = _filings(["10-K", "10-Q", "20-F"])
    latest = f[f["cik"].isin(u["cik"])].sort_values("filingDate").groupby("cik").tail(1).merge(u, on="cik")
    new = latest[~latest["accessionNumber"].isin(old["accessionNumber"])]
    log.info("Captive finance: %d parents with a new filing (%s)", len(new), ", ".join(new["ticker"]))
    if new.empty or dry:
        return
    from .extract import filing_text, statements_part
    chars = sum(min(len(filing_text(r.cik, r.accessionNumber, r.primaryDocument)), 300_000)
                for r in new.itertuples())
    cost = _estimate(chars, len(new), runs=captive.RUNS)
    if not budget.allows(cost, f"captive ({len(new)} filings x {captive.RUNS} runs)"):
        return
    s = pd.concat([old[~old["cik"].isin(new["cik"])], new[old.columns.intersection(new.columns)]],
                  ignore_index=True)
    store.save_table(s, "captive_set")
    only = set(new["accessionNumber"])
    try:
        for k in range(1, captive.RUNS + 1):
            captive.submit(k, only=only)
    except Exception:   # not sent: the old set back, so the new filings are found again
        store.save_table(old, "captive_set")
        raise
    for k in range(1, captive.RUNS + 1):
        captive.collect(k, build_after=False)
    budget.spend(cost)
    captive.build()


# ---------------------------------------------------------------- oil

def run_oil(budget: Budget, dry: bool) -> None:
    from . import oil
    if not store.has_table("oil_reserves"):
        return
    have = set(store.load_table("oil_reserves", columns=["accessionNumber"])["accessionNumber"])
    tried = set(_state().get("oil_tried", []))
    latest = oil.latest_annual()
    new = latest[~latest["accessionNumber"].isin(have | tried)]
    log.info("Oil: %d producers with a new annual report", len(new))
    if new.empty or dry:
        return
    chars = len(new) * 280_000   # passages are capped at ~280k characters
    cost = _estimate(chars, len(new))
    if not budget.allows(cost, f"oil ({len(new)} reports)"):
        return
    oil.collect_xbrl()            # free: standardized measure from the XBRL
    name = _run_name("oil")
    oil.submit(name, tickers=new["ticker"].tolist())
    oil.collect(name)
    budget.spend(cost)
    c = _state()
    c["oil_runs"] = c.get("oil_runs", []) + [name]
    c["oil_tried"] = sorted(tried | set(new["accessionNumber"]))
    _save_state(c)
    oil.build(["oil_test", "oil_all"] + c["oil_runs"])


# ---------------------------------------------------------------- operating KPIs

def run_kpi(budget: Budget, dry: bool) -> None:
    """KPI of companies in the KPI groups whose latest 10-Q / 10-K / 20-F /
    40-F is newer than the one already read."""
    from . import kpi
    d = kpi.candidates()
    have = set()
    if store.has_table("kpi_latest"):
        have = set(store.load_table("kpi_latest", columns=["accessionNumber"])["accessionNumber"])
    new = d[~d["accessionNumber"].isin(have)]
    log.info("KPI: %d companies with a new filing", len(new))
    if new.empty or dry:
        return
    name = _run_name("kpi")
    s = kpi.prepare(name, tickers=new["ticker"].tolist())
    if s.empty:
        return
    cost = _estimate(int(s["chars"].sum()), len(s))
    if not budget.allows(cost, f"kpi ({len(s)} filings)"):
        return
    kpi.submit(name)
    kpi.collect(name)
    budget.spend(cost)
    c = _state()
    c["kpi_runs"] = c.get("kpi_runs", []) + [name]
    _save_state(c)
    kpi.build(["kpi_test", "kpi_all"] + c["kpi_runs"])


# ---------------------------------------------------------------- run

def run(dry: bool = False) -> None:
    budget = Budget()
    log.info("Claude daily: month so far ~$%.3f (estimate) of $%.2f", budget.month_spent, MONTH_BUDGET)
    failed = []
    for name, fn in (("interim", run_interim), ("debt", run_debt),
                     ("captive", run_captive), ("oil", run_oil), ("kpi", run_kpi)):
        try:
            fn(budget, dry)
        except Exception:
            log.exception("Claude daily %s failed", name)
            failed.append(name)
    log.info("Claude daily: today ~$%.3f, month ~$%.3f (estimates)", budget.day_spent, budget.month_spent)
    if failed:
        raise RuntimeError(f"Claude daily steps failed: {failed}")
