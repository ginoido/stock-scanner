"""Companies with a captive finance arm (Ford Credit, GM Financial, Cat
Financial...): value the industrial business and the finance arm apart.

The finance arm is a lender: its debt funds loans to customers and is backed
by those loans. Treating it like factory debt makes the company look far too
cheap or too expensive. Sum of the parts:

  industrial debt   = as printed for the industrial side
                      (else total debt - finance-arm debt)
  industrial cash   = as printed (else cash - finance-arm cash)
  industrial FCF    = the industrial side's operating cash flow - capex, as
                      printed (else free cash flow - finance-arm net income)
  finance-arm value = its equity x (ROE - g) / (cost of equity - g),
                      kept between 0.5x and 2x book (like a bank)
  equity            = industrial value + finance-arm value

The numbers come from the parent's latest filing (Claude reads the balance
sheet split, supplemental consolidating data, segment note and MD&A). Where Claude finds no equity or income,
the finance arm's own SEC filing (several file 10-Qs) fills them in.

    python -m scanner captive prepare|run|build
"""
from __future__ import annotations

import json
import logging
import re
import time

import numpy as np
import pandas as pd

from . import store
from .owner import G_TERM_CAP
from .settings import CONFIG_DIR
from .extract import (SCALES, _anthropic, filing_text, r_pages_text, statements_part)

log = logging.getLogger(__name__)

# parent ticker -> CIK of the finance arm's own SEC filings (None: no filer)
CAPTIVES = {
    "F": 38009,        # Ford Motor Credit Co LLC
    "GM": 804269,      # General Motors Financial Company
    "CAT": 764764,     # Caterpillar Financial Services Corp
    "DE": 27673,       # John Deere Capital Corp
    "PCAR": 731288,    # PACCAR Financial Corp
    "CNH": 1552493,    # CNH Industrial Capital LLC (US part only)
    "HOG": None,       # Harley-Davidson Financial Services
    "KMX": None,       # CarMax Auto Finance
    "IBM": None,       # IBM Financing
    "TXT": None,       # Textron Financial
    "SNA": None,       # Snap-on financial services
    "TM": None,        # Toyota financial services (global)
    "HMC": None,       # Honda financial services (global)
    "STLA": None,      # Stellantis financial services
}
MODEL = "claude-haiku-5-5"

SYSTEM = """You read SEC filings of industrial companies that own a captive \
finance arm (for example Ford Credit, GM Financial, Cat Financial, John Deere \
Financial, PACCAR Financial, Harley-Davidson Financial Services, CarMax Auto \
Finance, IBM Financing). Copy the finance arm's numbers exactly as printed in \
the filing: the balance sheet when it shows the finance arm on separate lines, \
supplemental consolidating data (e.g. "Equipment Operations" vs "Financial \
Services", "ME&T" vs "Financial Products"), or the segment note. Rules:
- Numbers as printed, with the scale of their table (units, thousands, \
millions, billions). Negative numbers in parentheses.
- finance_debt: all borrowings of the finance arm (short and long term, \
including asset-backed / securitization debt and intercompany borrowings from \
the parent only if shown as finance-arm debt). Not deposits of customers unless \
the arm is a bank that funds loans with them (then include and say so).
- finance_equity: the finance arm's total equity, if printed (e.g. in a \
separate balance sheet of the "Financial Services Business" / "finance \
subsidiaries"). Also finance_total_assets and finance_total_liabilities of \
the arm if printed, and finance_receivables (net finance / auto loan \
receivables held by the arm, e.g. CarMax "auto loans receivable, net").
- finance_cash: the finance arm's cash and cash equivalents, if printed.
- Also the industrial side = the rest of the company without the finance \
arm, as printed (e.g. Ford "Company excluding Ford Credit", GM "Automotive", \
Caterpillar "ME&T", Deere "Equipment Operations", PACCAR "Truck, Parts and \
Other", Harley-Davidson "Motor Company"): industrial_debt, industrial_cash, \
industrial_revenue, industrial_operating_cash_flow and industrial_capex \
(capital expenditures / purchases of property, plant and equipment of the \
industrial side; positive number). Only if printed for the industrial side.
- Income and cash flow items: for the full fiscal year of an annual report \
(10-K / 20-F); for a 10-Q the year-to-date column, and give months_covered.
- Put each number you find in "values" as {field, value}; leave out the ones \
that are not printed. Never estimate.
- found = false if the filing does not show the finance arm separately.
- In evidence quote the lines you used."""

FIELDS = ["finance_debt", "finance_cash", "finance_equity", "finance_receivables",
          "finance_total_assets", "finance_total_liabilities", "finance_revenue",
          "finance_pretax_income", "finance_net_income", "industrial_debt", "industrial_cash",
          "industrial_revenue", "industrial_operating_cash_flow", "industrial_capex"]
# Numbers as a list of {field, value} (only those printed): the API allows at
# most 16 nullable fields in a schema
SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "finance_arm_name": {"type": "string"},
        "period_end": {"type": "string", "description": "YYYY-MM-DD, or empty"},
        "currency": {"type": "string", "description": "ISO code"},
        "scale": {"type": "string", "enum": list(SCALES)},
        "months_covered": {"type": "integer", "description": "months of the income / cash flow columns"},
        "values": {"type": "array", "items": {
            "type": "object",
            "properties": {"field": {"type": "string", "enum": FIELDS},
                           "value": {"type": "number"}},
            "required": ["field", "value"], "additionalProperties": False}},
        "evidence": {"type": "string"},
    },
    "required": ["found", "finance_arm_name", "period_end", "currency", "scale",
                 "months_covered", "values", "evidence"],
    "additionalProperties": False,
}


def prepare() -> pd.DataFrame:
    """Latest filing (10-Q, 10-K or 20-F) of each captive-finance parent: a
    10-Q holds the balance sheet split, year-to-date segment numbers and the
    MD&A with industrial cash flows (all after the balance sheet)."""
    u = store.load_table("universe", columns=["cik", "ticker"])
    u = u[u["ticker"].isin(CAPTIVES)]
    f = store.load_table("sec_filings", columns=[
        "cik", "accessionNumber", "form", "filingDate", "reportDate", "primaryDocument"])
    f = f[f["cik"].isin(u["cik"]) & f["form"].isin(["10-K", "10-Q", "20-F"])]
    f = f.assign(filingDate=pd.to_datetime(f["filingDate"]), reportDate=pd.to_datetime(f["reportDate"]))
    out = f.sort_values("filingDate").groupby("cik").tail(1).merge(u, on="cik")
    store.save_table(out, "captive_set")
    log.info("Captive finance: %d filings", len(out))
    return out


ARM_WORDS = re.compile(r"financial services business|finance subsidiar|financial services segment|"
                       r"financial services operations|auto finance|\bCAF\b|captive finance|"
                       r"financing segment|financial products segment", re.I)


def _arm_windows(text: str, budget: int, width: int = 6000) -> str:
    """Passages around mentions of the finance arm (segment tables and the
    arm's own condensed balance sheet often sit outside the statements part)."""
    spans = []
    for m in ARM_WORDS.finditer(text):
        a, b = max(0, m.start() - width // 3), m.start() + width
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    # prefer passages with many numbers (tables)
    spans.sort(key=lambda sp: -len(re.findall(r"\d{1,3}(,\d{3})+", text[sp[0]:sp[1]])))
    out, used = [], 0
    for a, b in spans:
        if used >= budget:
            break
        out.append(text[a:b][: budget - used])
        used += b - a
    return "\n...\n".join(out)


def _text(r) -> str:
    # wider window than debt extraction (MD&A follows the statements in a
    # 10-Q); ~95K tokens keeps Haiku 5.5 under its 100K-token price step
    full = filing_text(r.cik, r.accessionNumber, r.primaryDocument)
    text = statements_part(full, max_chars=200_000)
    if r.form == "20-F" and len(text) < 20000:
        text = r_pages_text(r.cik, r.accessionNumber)
    extra = _arm_windows(full, budget=300_000 - len(text))
    return text + ("\n\n=== Passages about the finance arm ===\n" + extra if extra else "")


RUNS = 3          # independent runs; a number is kept only if 2 runs agree
AGREE = 0.05      # within 5%


def submit(run: int = 1, only: set[str] | None = None) -> str:
    """One batch over the captive_set filings (or only the accessions in
    `only`, for the daily update)."""
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    s = store.load_table("captive_set")
    if only is not None:
        s = s[s["accessionNumber"].isin(only)]
    reqs = []
    for r in s.itertuples():
        params = {
            "model": MODEL, "max_tokens": 6000,
            "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
            "system": SYSTEM,
            "messages": [{"role": "user", "content":
                          f"Company {r.ticker}, form {r.form}. Filing text:\n\n{_text(r)}"}],
        }
        reqs.append(Request(custom_id=r.accessionNumber,
                            params=MessageCreateParamsNonStreaming(**params)))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"captive_batch_{run}.json")
    log.info("Captive batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def collect(run: int = 1, build_after: bool = True) -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"captive_batch_{run}.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(30)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(batch_id):
        row = {"accessionNumber": res.custom_id, "status": res.result.type}
        if res.result.type == "succeeded":
            m = res.result.message
            tok[0] += m.usage.input_tokens
            tok[1] += m.usage.output_tokens
            txt = next((b.text for b in m.content if b.type == "text"), "")
            try:
                data = json.loads(txt)
                for item in data.pop("values", []) or []:
                    if item.get("field") in FIELDS:
                        row[item["field"]] = item.get("value")
                row.update(data)
            except json.JSONDecodeError:
                row["status"] = "bad_json"
        rows.append(row)
    out = pd.DataFrame(rows)
    log.info("Captive tokens %d in / %d out, cost ~$%.3f", *tok, tok[0] / 1e6 * 0.05 + tok[1] / 1e6 * 0.25)
    out = out.assign(run=run)
    # keep earlier results of other filings (the daily update sends only new ones)
    if store.has_table(f"captive_results_{run}"):
        old = store.load_table(f"captive_results_{run}")
        out = pd.concat([old[~old["accessionNumber"].isin(out["accessionNumber"])], out],
                        ignore_index=True)
    store.save_table(out, f"captive_results_{run}")
    return build() if build_after else out


def run_all() -> pd.DataFrame:
    """Submit RUNS batches at once, collect them, build the consensus."""
    for k in range(1, RUNS + 1):
        submit(k)
    for k in range(1, RUNS + 1):
        collect(k, build_after=False)
    return build()


def consensus(runs: pd.DataFrame) -> pd.DataFrame:
    """One row per filing: for each number, the median of the runs that found
    it, kept only if at least two runs agree within AGREE of that median
    (with a single run available, its value). found = majority of runs."""
    n_runs = runs["run"].nunique()
    rows = []
    for accn, g in runs.groupby("accessionNumber"):
        ok = g[g["status"].eq("succeeded")]
        found = ok["found"].fillna(False).astype(bool)
        row = {"accessionNumber": accn, "status": "succeeded" if len(ok) else "failed",
               "found": found.sum() * 2 > max(len(ok), 1)}
        okf = ok[found] if found.any() else ok
        for c in ("finance_arm_name", "period_end", "currency", "scale", "months_covered", "evidence"):
            vals = okf[c].dropna() if c in okf else pd.Series(dtype=object)
            row[c] = vals.mode().iloc[0] if len(vals) else None
        scale = okf["scale"].map(SCALES).fillna(1) if "scale" in okf else 1
        for c in FIELDS:
            v = (pd.to_numeric(okf.get(c), errors="coerce") * scale).dropna()
            if len(v) == 0:
                row[c] = np.nan
                continue
            med = v.median()
            agree = ((v - med).abs() <= AGREE * max(abs(med), 1)).sum()
            row[c] = med / SCALES.get(row["scale"], 1) if (agree >= 2 or n_runs == 1) else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def _sub_fundamentals() -> pd.DataFrame:
    """Equity and net income from the finance arms' own SEC filings."""
    from .fundamentals import build_fundamentals
    from .sources.sec import company_facts
    ciks = [c for c in CAPTIVES.values() if c]
    facts = pd.concat([company_facts(c) for c in ciks], ignore_index=True)
    _, latest = build_fundamentals(facts, save=False)
    latest = latest.sort_values("period_end").groupby("cik").tail(1)
    equity = latest.get("equity")
    if "equity_incl_nci" in latest:   # e.g. Cat Financial tags only this one
        equity = equity.fillna(latest["equity_incl_nci"]) if equity is not None else latest["equity_incl_nci"]
    sub = pd.DataFrame({"sub_cik": latest["cik"], "sub_equity": equity,
                        "sub_net_income": latest.get("ttm_net_income")})
    parent = {v: k for k, v in CAPTIVES.items() if v}
    sub["ticker"] = sub["sub_cik"].map(parent)
    return sub


MONEY = ["finance_debt", "finance_cash", "finance_equity", "finance_receivables",
         "finance_total_assets", "finance_total_liabilities", "finance_revenue",
         "finance_pretax_income", "finance_net_income", "industrial_debt", "industrial_cash",
         "industrial_revenue", "industrial_operating_cash_flow", "industrial_capex"]
FLOWS = ["finance_revenue", "finance_pretax_income", "finance_net_income",
         "industrial_revenue", "industrial_operating_cash_flow", "industrial_capex"]


def apply_manual(out: pd.DataFrame) -> pd.DataFrame:
    """Hand-checked numbers copied from the reports (config/captive_manual.csv,
    each with its source) win over the Claude reading: Honda's 20-F prints the
    funding split in Item 5.B, not in a statement (2026-12-13 control)."""
    p = CONFIG_DIR / "captive_manual.csv"
    if not p.exists():
        return out
    m = pd.read_csv(p)
    u = store.load_table("universe", columns=["ticker", "cik"]).drop_duplicates("ticker")
    for (t, cur, pe), g in m.groupby(["ticker", "currency", "period_end"]):
        vals = dict(zip(g["field"], g["value"].astype(float)))
        hit = out["ticker"].eq(t)
        if not hit.any():
            cik = u.loc[u["ticker"].eq(t), "cik"]
            if cik.empty:
                continue
            out = pd.concat([out, pd.DataFrame([{"cik": int(cik.iloc[0]), "ticker": t,
                                                 "finance_arm": "from config/captive_manual.csv",
                                                 "form": "20-F"}])], ignore_index=True)
            hit = out["ticker"].eq(t)
        if out.loc[hit, "currency"].notna().any() and (out.loc[hit, "currency"] != cur).any():
            log.warning("captive_manual %s: currency %s differs from the reading; skipped", t, cur)
            continue
        out.loc[hit, "currency"] = cur
        out.loc[hit, "period_end"] = pd.Timestamp(pe)
        for f, v in vals.items():
            out.loc[hit, f] = v
    return out


def build() -> pd.DataFrame:
    """Table captive_finance: one row per parent, full units of the filing
    currency, flows annualized (a 10-Q's year-to-date x 12 / months)."""
    s = store.load_table("captive_set")
    runs = pd.concat([store.load_table(f"captive_results_{k}") for k in range(1, RUNS + 1)
                      if store.has_table(f"captive_results_{k}")], ignore_index=True)
    r = consensus(runs)
    store.save_table(r, "captive_results")
    d = s.merge(r, on="accessionNumber", how="left")
    d = d[d["status"].eq("succeeded") & d["found"].fillna(False).astype(bool)].copy()
    scale = d["scale"].map(SCALES).fillna(1)
    for c in MONEY:
        d[c] = pd.to_numeric(d.get(c), errors="coerce") * scale
    months = pd.to_numeric(d["months_covered"], errors="coerce")
    months = months.where(months.between(3, 15), np.where(d["form"] == "10-Q", np.nan, 12))
    for c in FLOWS:
        d[c] = d[c] * 12 / months
    d["industrial_capex"] = d["industrial_capex"].abs()
    out = d[["cik", "ticker", "finance_arm_name", "period_end", "currency", "form"] + MONEY].rename(
        columns={"finance_arm_name": "finance_arm"})
    out["period_end"] = pd.to_datetime(out["period_end"], errors="coerce")
    # Fill from the finance arm's own filings (USD) where the parent shows none
    try:
        sub = _sub_fundamentals()
        out = out.merge(sub[["ticker", "sub_equity", "sub_net_income"]], on="ticker", how="left")
        usd = out["currency"].eq("USD")
        out["finance_equity"] = out["finance_equity"].fillna(out["sub_equity"].where(usd))
        out["finance_net_income"] = out["finance_net_income"].fillna(out["sub_net_income"].where(usd))
        out = out.drop(columns=["sub_equity", "sub_net_income"])
    except Exception as e:
        log.warning("Finance-arm filings not used: %s", e)
    out = apply_manual(out)
    # Equity missing: the arm's assets - liabilities if printed; else, as an
    # estimate, its receivables - its debt (flagged finance_equity_estimated)
    from_bs = out["finance_total_assets"] - out["finance_total_liabilities"]
    est = (out["finance_receivables"] - out["finance_debt"]).where(lambda x: x > 0)
    out["finance_equity_estimated"] = out["finance_equity"].isna() & from_bs.isna() & est.notna()
    out["finance_equity"] = out["finance_equity"].fillna(from_bs).fillna(est)
    # Net income missing: pretax at a 25% tax rate
    out["finance_net_income"] = out["finance_net_income"].fillna(out["finance_pretax_income"] * 0.75)
    store.save_table(out, "captive_finance")
    log.info("captive_finance: %d companies; finance debt %d, equity %d, industrial debt %d, "
             "industrial FCF %d", len(out), out["finance_debt"].notna().sum(),
             out["finance_equity"].notna().sum(), out["industrial_debt"].notna().sum(),
             (out["industrial_operating_cash_flow"].notna() & out["industrial_capex"].notna()).sum())
    return out


# ---------------------------------------------------------------- valuation

def adjust_snapshot(snap: pd.DataFrame) -> pd.DataFrame:
    """Before valuation: industrial debt and cash, DCF margins without the
    finance arm's profit. Money columns of snap are in USD; captive_finance is
    converted at the snapshot's FX rate (fx_rate column = USD per unit)."""
    if not store.has_table("captive_finance"):
        snap["captive_adjusted"] = False
        return snap
    cf = store.load_table("captive_finance")
    s = snap.merge(cf.drop(columns=["ticker", "period_end"]).rename(columns={"currency": "cf_currency"}),
                   on="cik", how="left")
    rate = s["fx_rate"].where(s["cf_currency"] == s["currency_original"])
    # numbers already in USD when the finance arm reports USD
    rate = rate.where(s["cf_currency"] != "USD", 1.0)
    for c in MONEY:
        s[c] = (s[c] if c in s else np.nan) * rate
    ok = s["finance_equity"].gt(0) & s["finance_net_income"].notna() & (
        s["industrial_debt"].notna() | s["finance_debt"].notna())
    s["captive_adjusted"] = ok
    s["total_debt_consolidated"] = s["total_debt"]
    # Industrial debt and cash: as printed; else consolidated minus the arm.
    # When our consolidated debt is below the arm's debt, the XBRL total
    # already misses the arm's debt: keep it as the industrial debt.
    minus = s["total_debt"] - s["finance_debt"]
    ind_debt = s["industrial_debt"].fillna(minus.where(minus >= 0, s["total_debt"]))
    ind_cash = s["industrial_cash"].fillna(s["cash_and_investments"] - s["finance_cash"].fillna(0))
    s.loc[ok, "total_debt"] = ind_debt.clip(lower=0)
    s.loc[ok, "cash_and_investments"] = ind_cash.clip(lower=0)
    # DCF margin: the industrial side's own free cash flow where printed;
    # else consolidated margins less the arm's profit
    rev = s["ttm_revenue"].where(s["ttm_revenue"] > 0)
    shift = (s["finance_net_income"] / rev).where(ok, 0).fillna(0)
    ind_rev = s["industrial_revenue"].where(s["industrial_revenue"] > 0)
    ind_margin = ((s["industrial_operating_cash_flow"] - s["industrial_capex"]) / ind_rev).where(ok)
    for c in ("fcff_margin", "fcff_margin_3y", "fcff_margin_10y"):
        if c in s:
            adj = s[c] - shift
            # the industrial side's own printed FCF wins: consolidated cash
            # flow can carry the arm's lending (Toyota: -1% vs +7%)
            s[c] = adj.where(ind_margin.isna(), ind_margin)
    s["industrial_fcf_margin"] = ind_margin
    # A captive whose finance arm could not be separated: keep out of rankings,
    # unless the arm is small (debt known and under 20% of total debt)
    small = s["finance_debt"].notna() & (s["finance_debt"] < 0.2 * s["total_debt_consolidated"])
    s["captive_unadjusted"] = s["ticker"].isin(CAPTIVES) & ~ok & ~small
    return s


def finance_arm_value(s: pd.DataFrame, rf: float) -> pd.Series:
    """Finance arm valued like a bank: book equity x (ROE - g) / (ke - g)."""
    g = min(G_TERM_CAP, rf)
    roe = (s["finance_net_income"] / s["finance_equity"]).clip(0, 0.25)
    ke = s["cost_of_equity"].clip(lower=g + 0.02)
    pb = ((roe - g) / (ke - g)).clip(0.5, 2.0)
    return (s["finance_equity"] * pb).where(s["captive_adjusted"].fillna(False).astype(bool), 0.0)
