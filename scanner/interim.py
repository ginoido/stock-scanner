"""Interim results of foreign filers (6-K), read with Claude.

Foreign private issuers file only an annual report (20-F / 40-F) with XBRL;
their quarterly or half-year results come as 6-K press releases or interim
reports without XBRL. Without them their statements are up to a year old.
Here we find the latest 6-K that holds interim financial statements, ask
Claude for the main numbers (year-to-date of this year and of last year,
balance sheet at the period end) and turn them into facts in the sec_facts
format, so `fundamentals` builds the trailing twelve months as usual
(last fiscal year + this year-to-date - last year's year-to-date).

    python -m scanner interim prepare|run|build
"""
from __future__ import annotations

import json
import logging
import re
import time

import numpy as np
import pandas as pd
import yaml

from . import store
from .extract import SCALES, _anthropic, html_to_text, statements_part
from .http import client
from .settings import CONFIG_DIR

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
FLOWS = ["revenue", "net_income", "operating_income", "pretax_income", "income_tax",
         "interest_expense", "operating_cash_flow", "capex", "depreciation_amortization"]
STOCKS = ["cash", "equity", "total_assets", "total_liabilities", "current_assets",
          "current_liabilities", "ppe_net", "debt_current", "long_term_debt_noncurrent"]
STALE_DAYS = 200

SYSTEM = """You read an interim financial report or earnings release (form \
6-K) of a foreign company and copy numbers exactly as printed. Rules:
- Use the consolidated statements of the whole company.
- period_end: the end date of the latest interim period in the report. \
months_ytd: how many months the year-to-date (cumulative) column covers \
(3, 6 or 9); if the report shows only a quarter that is not the first \
quarter and no year-to-date column, set months_ytd to 0.
- Flow items (income statement and cash flow): the YEAR-TO-DATE column for \
the current year ("current") and the same year-to-date column of the prior \
year ("prior"). If the first quarter, the three-month columns.
- Stock items (balance sheet): at period_end only ("current").
- Fields: revenue (total revenue / net sales / turnover), net_income (profit \
attributable to owners of the parent), operating_income, pretax_income, \
income_tax (expense, positive), interest_expense (finance costs), \
operating_cash_flow, capex (purchases of property, plant and equipment, \
positive), depreciation_amortization, cash (cash and cash equivalents), \
equity (equity attributable to owners of the parent), total_assets, \
total_liabilities, current_assets, current_liabilities, ppe_net, \
debt_current (current borrowings incl. current portion of long-term debt, \
not leases), long_term_debt_noncurrent (non-current borrowings, not leases).
- Numbers as printed with the scale of their table (units, thousands, \
millions, billions) and the currency. Negative numbers in parentheses.
- Put each number in "values" as {field, period, value}; leave out what is \
not printed. Never estimate or calculate.
- found = false if the text holds no financial statements."""

SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "period_end": {"type": "string", "description": "YYYY-MM-DD"},
        "months_ytd": {"type": "integer"},
        "currency": {"type": "string"},
        "scale": {"type": "string", "enum": list(SCALES)},
        "values": {"type": "array", "items": {
            "type": "object",
            "properties": {"field": {"type": "string", "enum": FLOWS + STOCKS},
                           "period": {"type": "string", "enum": ["current", "prior"]},
                           "value": {"type": "number"}},
            "required": ["field", "period", "value"], "additionalProperties": False}},
        "evidence": {"type": "string"},
    },
    "required": ["found", "period_end", "months_ytd", "currency", "scale", "values", "evidence"],
    "additionalProperties": False,
}

BS = re.compile(r"(balance sheets?|statements? of financial position|financial condition)", re.I)
MONTHS = re.compile(r"(three|six|nine|3|6|9)[- ]months? (period )?ended", re.I)


def stale_foreign(as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Companies whose latest statements are older than STALE_DAYS and whose
    latest annual report is a 20-F or 40-F."""
    as_of = as_of or pd.Timestamp.today().normalize()
    fl = store.load_table("fundamentals_latest", columns=["cik", "period_end", "currency"])
    last = fl.sort_values("period_end").groupby("cik").tail(1)
    f = store.load_table("sec_filings", columns=["cik", "form", "filingDate"])
    annual = f[f["form"].isin(["10-K", "20-F", "40-F"])].sort_values("filingDate").groupby("cik")["form"].last()
    u = store.load_table("universe", columns=["cik", "ticker", "sub_industry"])
    d = u.merge(last, on="cik")
    d["annual_form"] = d["cik"].map(annual)
    d = d[d["annual_form"].isin(["20-F", "40-F"]) & ((as_of - d["period_end"]).dt.days > STALE_DAYS)]
    return d.reset_index(drop=True)


def _docs(cik: int, accession: str) -> list[tuple[str, str]]:
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"
    resp = client().get(base + "index.json")
    if resp.status_code != 200:
        return []
    names = [i["name"] for i in resp.json().get("directory", {}).get("item", [])
             if i["name"].lower().endswith((".htm", ".html")) and not re.match(r"R\d+\.htm", i["name"])]
    out = []
    for n in names:
        path = store.raw_path("filings_text", f"{accession}.{n}.txt")
        if not path.exists():
            page = client().get(base + n)
            path.write_text(html_to_text(page.text) if page.status_code == 200 else "")
        out.append((n, path.read_text()))
    return out


def _score(text: str) -> int:
    """How much the text looks like interim financial statements."""
    if not BS.search(text) or not MONTHS.search(text):
        return 0
    return len(re.findall(r"\d{1,3}(,\d{3})+", text))


def find_interim(r, max_filings: int = 12) -> dict | None:
    """Newest 6-K after the last statements that holds interim statements."""
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate"])
    k = f[(f["cik"] == r.cik) & f["form"].isin(["6-K", "6-K/A"])]
    k = k[pd.to_datetime(k["filingDate"]) > r.period_end + pd.Timedelta(days=45)]
    for row in k.sort_values("filingDate", ascending=False).head(max_filings).itertuples():
        docs = _docs(r.cik, row.accessionNumber)
        best = max(docs, key=lambda d: _score(d[1]), default=None)
        if best and _score(best[1]) >= 60:
            return {"cik": r.cik, "ticker": r.ticker, "accessionNumber": row.accessionNumber,
                    "filingDate": row.filingDate, "document": best[0], "chars": len(best[1])}
    return None


def prepare(name: str = "interim", tickers: list[str] | None = None) -> pd.DataFrame:
    d = stale_foreign()
    if tickers:
        d = d[d["ticker"].isin(tickers)]
    rows = []
    for i, r in enumerate(d.itertuples(), 1):
        try:
            hit = find_interim(r)
        except Exception as e:
            log.warning("%s: %s", r.ticker, e)
            hit = None
        if hit:
            rows.append({**hit, "stmt_currency": r.currency, "last_period_end": r.period_end})
        if i % 50 == 0:
            log.info("Interim reports: %d / %d checked, %d found", i, len(d), len(rows))
    out = pd.DataFrame(rows)
    store.save_table(out, f"{name}_set")
    log.info("%s: %d stale foreign filers, interim statements found for %d", name, len(d), len(out))
    return out


def _text(r) -> str:
    path = store.raw_path("filings_text", f"{r.accessionNumber}.{r.document}.txt")
    return statements_part(path.read_text(), max_chars=200_000)


def submit(name: str = "interim") -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    s = store.load_table(f"{name}_set")
    reqs = []
    for r in s.itertuples():
        params = {"model": MODEL, "max_tokens": 8000,
                  "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
                  "system": SYSTEM,
                  "messages": [{"role": "user", "content": f"Company {r.ticker}. Report text:\n\n{_text(r)}"}]}
        reqs.append(Request(custom_id=r.accessionNumber, params=MessageCreateParamsNonStreaming(**params)))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"{name}_batch.json")
    log.info("Interim batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str = "interim") -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(30)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(batch_id):
        if res.result.type != "succeeded":
            rows.append({"accessionNumber": res.custom_id, "status": res.result.type})
            continue
        m = res.result.message
        tok[0] += m.usage.input_tokens
        tok[1] += m.usage.output_tokens
        txt = next((b.text for b in m.content if b.type == "text"), "")
        try:
            data = json.loads(txt)
        except json.JSONDecodeError:
            rows.append({"accessionNumber": res.custom_id, "status": "bad_json"})
            continue
        row = {"accessionNumber": res.custom_id, "status": "succeeded",
               **{k: data.get(k) for k in ("found", "period_end", "months_ytd", "currency", "scale", "evidence")}}
        for item in data.get("values") or []:
            if item.get("field") in FLOWS + STOCKS:
                row[f"{item['field']}_{item.get('period', 'current')}"] = item.get("value")
        rows.append(row)
    out = pd.DataFrame(rows)
    log.info("Interim tokens %d in / %d out, cost ~$%.3f", *tok, tok[0] / 1e6 * 0.05 + tok[1] / 1e6 * 0.25)
    store.save_table(out, f"{name}_results")
    return out


def _concepts() -> dict[str, dict[str, str]]:
    """First concept of each line item per taxonomy (us-gaap / ifrs-full)."""
    items = yaml.safe_load((CONFIG_DIR / "line_items.yaml").read_text())
    out = {}
    for item, spec in items.items():
        by_tax = {}
        for c in spec.get("concepts", []):
            tax, name = c.split(":", 1)
            by_tax.setdefault(tax, name)
        out[item] = by_tax
    return out


def build(names: list[str] = ("interim",)) -> pd.DataFrame:
    """Facts table sec_facts_interim from the extractions, in the taxonomy
    the company uses in its annual XBRL. Kept only when found, the currency
    matches the company's statements and the period is newer than the last
    statements."""
    concepts = _concepts()
    last = store.load_table("fundamentals_latest", columns=["cik", "period_end", "ttm_revenue",
                                                            "ttm_net_income"])
    last = last.sort_values("period_end").groupby("cik").tail(1).set_index("cik")
    checks = []
    facts = store.load_table("sec_facts", columns=["cik", "taxonomy"])
    tax_of = facts[facts["taxonomy"].isin(["us-gaap", "ifrs-full"])].groupby("cik")["taxonomy"].agg(
        lambda t: t.value_counts().index[0])
    rows = []
    for n in names:
        if not store.has_table(f"{n}_results"):
            continue
        d = store.load_table(f"{n}_set").merge(store.load_table(f"{n}_results"), on="accessionNumber")
        d = d[d["status"].eq("succeeded") & d["found"].fillna(False).astype(bool)]
        for r in d.to_dict("records"):
            end = pd.to_datetime(r.get("period_end"), errors="coerce")
            months = int(r.get("months_ytd") or 0)
            if pd.isna(end) or months not in (3, 6, 9) or end <= r["last_period_end"]:
                continue
            if (r.get("currency") or "").upper() != (r.get("stmt_currency") or "").upper():
                continue   # interim report in another currency than the statements
            scale = SCALES.get(r.get("scale"), 1)
            problem = sanity(r, scale, last)
            checks.append({"cik": r["cik"], "ticker": r["ticker"], "accessionNumber": r["accessionNumber"],
                           "period_end": end, "problem": problem})
            if problem:
                continue
            tax = tax_of.get(r["cik"], "ifrs-full")
            start = (end - pd.DateOffset(months=months)) + pd.Timedelta(days=1)
            prior_end, prior_start = end - pd.DateOffset(years=1), start - pd.DateOffset(years=1)
            fp = {3: "Q1", 6: "Q2", 9: "Q3"}[months]
            unit = r["stmt_currency"].upper()
            for field in FLOWS + STOCKS:
                concept = concepts.get(field, {}).get(tax)
                if not concept:
                    continue
                for period, (s_, e_) in (("current", (start, end)), ("prior", (prior_start, prior_end))):
                    val = r.get(f"{field}_{period}")
                    if val is None or (isinstance(val, float) and np.isnan(val)):
                        continue
                    if field in STOCKS and period == "prior":
                        continue
                    rows.append((r["cik"], tax, concept, unit, float(val) * scale,
                                 s_ if field in FLOWS else pd.NaT, e_, end.year, fp, "6-K",
                                 pd.Timestamp(r["filingDate"]), r["accessionNumber"], None))
    out = pd.DataFrame(rows, columns=["cik", "taxonomy", "concept", "unit", "val", "start", "end",
                                      "fy", "fp", "form", "filed", "accn", "frame"])
    store.save_table(out, "sec_facts_interim")
    ch = pd.DataFrame(checks)
    store.save_table(ch, "interim_checks")
    log.info("sec_facts_interim: %d facts for %d companies; %d failed the checks (%s)",
             len(out), out["cik"].nunique(), int(ch["problem"].astype(bool).sum()) if len(ch) else 0,
             ch.loc[ch["problem"].astype(bool), "problem"].str.split(":").str[0].value_counts().to_dict()
             if len(ch) else {})
    return out


def sanity(r: dict, scale: float, last: pd.DataFrame) -> str:
    """Empty string if the extraction looks right, else the reason.
    - the balance sheet must balance: |assets - liabilities - equity| <= 10%
      of assets (equity of the parent; minority interests are small);
    - trailing revenue (last fiscal year + this year-to-date - last year's)
      between 0.5x and 2x the last fiscal year's revenue (a wrong column or
      scale shows up here);
    - trailing net income not more than 5x the last year's in absolute size
      (when last year's is material)."""
    g = lambda k: (float(r[k]) * scale) if r.get(k) is not None and r.get(k) == r.get(k) else np.nan
    a, l_, e = g("total_assets_current"), g("total_liabilities_current"), g("equity_current")
    if not np.isnan(a) and not np.isnan(l_) and not np.isnan(e) and abs(a - l_ - e) > 0.10 * abs(a):
        return f"balance: assets {a:.3g} vs liabilities + equity {l_ + e:.3g}"
    prev = last.loc[r["cik"]] if r["cik"] in last.index else None
    if prev is None:
        return ""
    rev_c, rev_p, rev_fy = g("revenue_current"), g("revenue_prior"), prev["ttm_revenue"]
    if not np.isnan(rev_c) and not np.isnan(rev_p) and rev_fy == rev_fy and rev_fy > 0:
        ttm = rev_fy + rev_c - rev_p
        if not 0.5 <= ttm / rev_fy <= 2:
            return f"revenue: trailing {ttm:.3g} vs last year {rev_fy:.3g}"
    ni_c, ni_p, ni_fy = g("net_income_current"), g("net_income_prior"), prev["ttm_net_income"]
    if not np.isnan(ni_c) and not np.isnan(ni_p) and ni_fy == ni_fy and abs(ni_fy) > 0.02 * max(rev_fy or 0, 1):
        ttm = ni_fy + ni_c - ni_p
        if abs(ttm) > 5 * abs(ni_fy):
            return f"net income: trailing {ttm:.3g} vs last year {ni_fy:.3g}"
    return ""


# ---------------------------------------------------------------- accuracy

TRUTH_CONCEPTS = {
    "revenue": ["Revenues", "Revenue", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractsWithCustomers", "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "net_income": ["NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalents"],
    "equity": ["StockholdersEquity", "EquityAttributableToOwnersOfParent",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "Equity"],
    "total_assets": ["Assets"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities"],
}


def accuracy(names: list[str]) -> pd.DataFrame:
    """Claude's numbers vs the 6-K XBRL facts of the same period (1%)."""
    f = store.load_table("sec_facts", columns=["cik", "form", "end", "start", "concept", "val"])
    f = f[f["form"].str.startswith("6-K")]
    rows = []
    for n in names:
        d = store.load_table(f"{n}_set").merge(store.load_table(f"{n}_results"), on="accessionNumber")
        for x in d.to_dict("records"):
            if not x.get("found"):
                continue
            end, m = pd.to_datetime(x["period_end"]), int(x.get("months_ytd") or 0)
            sc = SCALES.get(x.get("scale"), 1)
            for fld, cs in TRUTH_CONCEPTS.items():
                got = x.get(f"{fld}_current")
                t = f[(f["cik"] == x["cik"]) & f["concept"].isin(cs) & (f["end"] == end)]
                if fld in ("revenue", "net_income", "operating_cash_flow"):
                    t = t[(t["end"] - t["start"]).dt.days.between(m * 30 - 10, m * 31 + 5)] if m else t.iloc[0:0]
                if not len(t):
                    continue
                truth = t["val"].iloc[0]
                got = float(got) * sc if got is not None and got == got else np.nan
                rows.append({"ticker": x["ticker"], "field": fld, "claude": got, "xbrl": truth,
                             "ok": bool(abs(got - truth) <= 0.01 * abs(truth)) if got == got else False})
    return pd.DataFrame(rows)

