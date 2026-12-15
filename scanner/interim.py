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
# always positive in the annual XBRL; a minus copied from a cash-flow table
# would break TTM = FY + YTD - prior YTD (2026-12-07)
POSITIVE_FLOWS = {"depreciation_amortization", "capex", "interest_expense"}   # interest: 2026-12-15 (Nomad, Adecoagro read as minus)
# balance-sheet amounts that are never negative: UK-style reports print
# liabilities in brackets (GSK, WPP, IHG, Pearson, Polestar: debt read as
# -$23.7B etc. -> negative debt raised the value; 2026-12-13 control)
POSITIVE_STOCKS = {"cash", "total_assets", "total_liabilities", "current_assets",
                   "current_liabilities", "ppe_net", "debt_current", "long_term_debt_noncurrent"}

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
- Give "prior" for EVERY flow item whenever the report prints the prior year's column (it almost always does: income statement, cash flow), and every balance-sheet item that is printed.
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
MONTHS = re.compile(r"(three|six|nine|3|6|9)[- ]months? (period )?ended|"
                    r"\b(nine|six|three) months\b|\b(first|1st) half\b|\bhalf[- ]year\b|"
                    r"\b(Q[1-3]|9M|H1|6M) ?20\d\d\b", re.I)
MIN_DOC_BYTES = 20_000    # smaller documents are notices, not interim statements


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
    items = resp.json().get("directory", {}).get("item", [])
    # skip small documents (buyback / director dealing notices) without
    # downloading them; the index gives their size
    # 2026-12-07: carve-out statements of a business being bought are not the
    # filer's own (Butterfield filed CIBC Caribbean's carve-out accounts)
    names = [i["name"] for i in items
             if i["name"].lower().endswith((".htm", ".html")) and not re.match(r"R\d+\.htm", i["name"])
             and "carve" not in i["name"].lower()
             and int(i.get("size") or MIN_DOC_BYTES) >= MIN_DOC_BYTES]
    out = []
    for n in names:
        path = store.raw_path("filings_text", f"{accession}.{n}.txt")
        if not path.exists():
            page = client().get(base + n)
            path.write_text(html_to_text(page.text) if page.status_code == 200 else "")
        out.append((n, path.read_text()))
    return out


STATEMENTS = re.compile(r"statements? of (cash flows|income|earnings|operations|comprehensive)|"
                        r"cash flows? statements?|income statements?", re.I)


def _pick_docs(docs: list[tuple[str, str]]) -> tuple[str, int] | None:
    """Documents of a 6-K that hold the interim report. Canadian filers put
    the MD&A and the financial statements in separate exhibits: the MD&A
    scores higher but has no statements, so every document scoring >= 60
    is kept (best first, up to 3), joined with '|'. Returns (names, chars)."""
    good = sorted([d for d in docs if _score(d[1]) >= 60], key=lambda d: -_score(d[1]))[:3]
    if not good:
        return None
    # the statements document first when the best one is only an MD&A
    good.sort(key=lambda d: (not STATEMENTS.search(d[1]), -_score(d[1])))
    return "|".join(d[0] for d in good), sum(len(d[1]) for d in good)


def _score(text: str) -> int:
    """How much the text looks like interim financial statements."""
    if not BS.search(text) or not MONTHS.search(text):
        return 0
    return len(re.findall(r"\d{1,3}(,\d{3})+", text))


def find_interim(r, max_filings: int = 60) -> dict | None:
    """Newest 6-K after the last statements that holds interim statements."""
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate"])
    k = f[(f["cik"] == r.cik) & f["form"].isin(["6-K", "6-K/A"])]
    k = k[pd.to_datetime(k["filingDate"]) > r.period_end + pd.Timedelta(days=45)]
    for row in k.sort_values("filingDate", ascending=False).head(max_filings).itertuples():
        docs = _docs(r.cik, row.accessionNumber)
        pick = _pick_docs(docs)
        if pick:
            return {"cik": r.cik, "ticker": r.ticker, "accessionNumber": row.accessionNumber,
                    "filingDate": row.filingDate, "document": pick[0], "chars": pick[1]}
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


def prepare_new(name: str, filings: pd.DataFrame) -> pd.DataFrame:
    """Daily update: `filings` = new 6-Ks (cik, ticker, accessionNumber,
    filingDate, period_end, currency) of foreign filers, newer than their
    latest statements. Keeps those that hold interim statements."""
    rows = []
    for r in filings.itertuples():
        try:
            docs = _docs(r.cik, r.accessionNumber)
        except Exception as e:
            log.warning("%s %s: %s", r.ticker, r.accessionNumber, e)
            continue
        pick = _pick_docs(docs)
        if pick:
            rows.append({"cik": r.cik, "ticker": r.ticker, "accessionNumber": r.accessionNumber,
                         "filingDate": r.filingDate, "document": pick[0], "chars": pick[1],
                         "stmt_currency": r.currency, "last_period_end": r.period_end})
    out = pd.DataFrame(rows)
    if len(out):
        # one report per company: the newest
        out = out.sort_values("filingDate").groupby("cik").tail(1).reset_index(drop=True)
        store.save_table(out, f"{name}_set")
    log.info("%s: %d new 6-Ks checked, interim statements in %d", name, len(filings), len(out))
    return out


def _text(r) -> str:
    if "|" in str(r.document):   # several documents (statements + MD&A)
        parts = [store.raw_path("filings_text", f"{r.accessionNumber}.{d}.txt").read_text()
                 for d in r.document.split("|")]
        return statements_part("\n\n".join(parts), max_chars=200_000)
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
    from . import fx
    rates = fx.usd_rates()
    concepts = _concepts()
    last = store.load_table("fundamentals_latest", columns=["cik", "period_end", "ttm_revenue",
                                                            "ttm_net_income", "total_assets"])
    sector = store.load_table("universe", columns=["cik", "sector"]).drop_duplicates("cik") \
                  .set_index("cik")["sector"]
    fl = store.load_table("fundamentals_latest", columns=["cik", "period_end", "currency"])
    currency_now = fl.sort_values("period_end").groupby("cik")["currency"].last()
    # compare with the last ANNUAL statements (the set's last_period_end),
    # not the newest row, which after a build is the interim period itself
    last = last.set_index(["cik", "period_end"])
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
            if "carve" in str(r.get("document", "")).lower():
                continue   # another business's carve-out accounts (Butterfield / CIBC Caribbean)
            r = fix_signs(r)
            r["sector"] = sector.get(r["cik"])
            # the company's CURRENT reporting currency (it may have switched
            # since the set was made: YPF ARS -> USD, Genmab DKK -> USD...)
            r["stmt_currency"] = currency_now.get(r["cik"], r.get("stmt_currency"))
            doc = _doc_text_path(r["cik"], r["accessionNumber"], r["document"])
            if doc.exists():
                ts = text_scale(r, doc.read_text())
                if ts:
                    r["scale"] = ts
            end = pd.to_datetime(r.get("period_end"), errors="coerce")
            months = int(r.get("months_ytd") or 0)
            # 2026-12-07: a report with only the last quarter (no year-to-date
            # column: Autohome) is used as a 3-month period; fundamentals
            # annualizes it when nothing better exists (ttm_annualized_ytd)
            quarter_only = months == 0
            if quarter_only:
                months = 3
            if pd.isna(end) or months not in (3, 6, 9, 12) or end <= r["last_period_end"]:
                continue
            # Report currency vs the statements' currency: RMB is CNY; else
            # convert (flows at the period's average rate, stocks at the end)
            cur = CURRENCY_ALIASES.get((r.get("currency") or "").upper(), (r.get("currency") or "").upper())
            stmt = (r.get("stmt_currency") or "").upper()
            conv = 1.0 if cur == stmt else None
            scale = SCALES.get(r.get("scale"), 1)
            if cur != stmt:
                f_ = fx_factor(rates, cur, stmt, end, end)
                scale_chk = scale * (f_ if f_ == f_ else np.nan)
            else:
                scale_chk = scale
            problem = sanity(r, scale_chk, last) if scale_chk == scale_chk else "fx: no rate"
            checks.append({"cik": r["cik"], "ticker": r["ticker"], "accessionNumber": r["accessionNumber"],
                           "period_end": end, "problem": problem})
            if problem:
                continue
            tax = tax_of.get(r["cik"], "ifrs-full")
            doc = _doc_text_path(r["cik"], r["accessionNumber"], r["document"])
            text = doc.read_text().replace("\u202f", " ").replace("\xa0", " ") if doc.exists() else ""
            if not text:   # no text, no check that the numbers are printed: not used
                checks[-1]["problem"] = "no report text"
                continue
            start = (end - pd.DateOffset(months=months)) + pd.Timedelta(days=1)
            prior_end, prior_start = end - pd.DateOffset(years=1), start - pd.DateOffset(years=1)
            fp = {3: "Q1", 6: "Q2", 9: "Q3", 12: "FY"}[months]
            if quarter_only:
                q = int(round(((end - pd.Timestamp(r["last_period_end"])).days / 30.4) / 3))
                fp = f"Q{min(max(q, 1), 3)}"
            if conv is None:
                conv = {"flow_current": fx_factor(rates, cur, stmt, start, end),
                        "flow_prior": fx_factor(rates, cur, stmt, prior_start, prior_end),
                        "stock": fx_factor(rates, cur, stmt, end, end)}
                if any(np.isnan(v) for v in conv.values()):
                    continue   # no rate for one of the currencies
            else:
                conv = {"flow_current": 1.0, "flow_prior": 1.0, "stock": 1.0}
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
                    if text and not in_text(val, text):
                        continue   # not found as printed in the report
                    if field in POSITIVE_FLOWS or field in POSITIVE_STOCKS:
                        val = abs(float(val))   # printed with a minus in cash-flow statements (Equinor)
                    k = "stock" if field in STOCKS else f"flow_{period}"
                    rows.append((r["cik"], tax, concept, unit, float(val) * scale * conv[k],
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


CURRENCY_ALIASES = {"RMB": "CNY", "NIS": "ILS", "US$": "USD", "US DOLLARS": "USD"}


def fx_factor(rates: pd.DataFrame, cur: str, to: str, start, end) -> float:
    """Units of `to` per unit of `cur`, averaged over [start, end] (one day
    for a balance sheet date). NaN if a rate is missing."""
    if cur not in rates or to not in rates:
        return np.nan
    window = rates.loc[(rates.index >= pd.Timestamp(start) - pd.Timedelta(days=5))
                       & (rates.index <= pd.Timestamp(end)), [cur, to]].dropna()
    if window.empty:
        return np.nan
    if pd.Timestamp(start) == pd.Timestamp(end):
        window = window.tail(1)
    return float((window[cur] / window[to]).mean())


def in_text(value, text: str) -> bool:
    """The number as printed (any common format) appears in the report text:
    a number Claude did not read from the report is not used."""
    a = abs(float(value))
    if a == 0:
        return True
    forms = {f.format(a) for f in ("{:,.0f}", "{:,.1f}", "{:,.2f}", "{:,.3f}", "{:.0f}", "{:.1f}", "{:.2f}")}
    forms |= {t.replace(",", ".") for t in forms if "," in t and "." not in t}
    forms.add("{:,.0f}".format(a).replace(",", " "))
    forms.add(_indian(a))   # 1,63,480 (Indian digit grouping)
    return any(t in text for t in forms if t not in ("0", "0.0", "0.00"))


def _indian(a: float) -> str:
    s = "{:.0f}".format(a)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head] + groups + [tail]) if head else ",".join(groups + [tail])


def _doc_text_path(cik: int, accession: str, document: str):
    """Cached text of one filing document; downloaded if missing (a new
    machine has the extraction results but not the texts, and without the
    text the 'number appears in the report' check cannot run)."""
    if "|" in str(document):
        path = store.raw_path("filings_text", f"{accession}.combined.txt")
        if not path.exists():
            texts = [_doc_text_path(cik, accession, d) for d in document.split("|")]
            path.write_text("\n\n".join(t.read_text() for t in texts if t.exists()))
        return path
    path = store.raw_path("filings_text", f"{accession}.{document}.txt")
    if not path.exists():
        base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"
        try:
            page = client().get(base + document)
            if page.status_code == 200:
                path.write_text(html_to_text(page.text))
        except Exception as e:
            log.warning("%s %s: %s", accession, document, e)
    return path


def fix_signs(r: dict) -> dict:
    """Balance-sheet signs as printed in some reports: liabilities shown in
    brackets (GSK: -53,337 with assets 71,699 and equity 18,754), or both
    liabilities and equity swapped (Polestar, whose equity is negative).
    Kept only when the corrected numbers balance within 2% of assets."""
    num = lambda k: float(r[k]) if r.get(k) is not None and r.get(k) == r.get(k) else np.nan
    a, l_, e = num("total_assets_current"), num("total_liabilities_current"), num("equity_current")
    if np.isnan(a) or np.isnan(l_) or l_ >= 0 or a <= 0:
        return r
    ok = lambda l2, e2: np.isnan(e) or abs(a - (l2 + e2)) <= 0.02 * a
    for l2, e2 in ((-l_, e), (-l_, -e if not np.isnan(e) else e)):
        if ok(l2, e2):
            return {**r, "total_liabilities_current": l2, "equity_current": e2, "signs_fixed": True}
    return r


def text_scale(r: dict, text: str) -> str | None:
    """Indian reports print in crore / lakh; when the report says so, that is
    the scale (Infosys: 97,454 crore, read as 'millions')."""
    t = text.lower()[:400_000]
    for name in ("crore", "lakh"):
        if re.search(rf"in\s+(?:\S+\s+){{0,2}}{name}", t) and r.get("scale") in (None, "units", "millions"):
            return name
    return None


FINANCIAL_SECTORS = {"Financials"}


def sanity(r: dict, scale: float, last: pd.DataFrame) -> str:
    """Empty string if the extraction looks right, else the reason.
    - balance sheet: assets - liabilities must not be below the parent's
      equity by more than 10% of assets (above it = minority interests,
      Barrick, Brookfield...); negative assets / liabilities = sign error;
    - last year's year-to-date revenue (read from the same report) must fit
      the last annual report we have: at least 30% of its pro-rata share and
      at most 105% of the full year. A wrong column or scale fails here,
      while real growth (a new mine, a tanker boom) does not;
    - trailing revenue must be positive and within 0.2x-5x last year's."""
    g = lambda k: (float(r[k]) * scale) if r.get(k) is not None and r.get(k) == r.get(k) else np.nan
    a, l_, e = g("total_assets_current"), g("total_liabilities_current"), g("equity_current")
    if not np.isnan(a) and not np.isnan(l_) and not np.isnan(e):
        net = a - l_
        # net above the parent's equity is minority interests (Brookfield:
        # larger than the parent's equity); below it, or a sign error, fails
        if a <= 0 or l_ < 0 or e <= 0 and net > 0.10 * abs(a) or net < e - 0.10 * abs(a):
            return f"balance: assets {a:.3g} vs liabilities + equity {l_ + e:.3g}"
    key = (r["cik"], pd.Timestamp(r["last_period_end"]))
    prev = last.loc[key] if key in last.index else None
    if prev is None:
        return ""
    months = int(r.get("months_ytd") or 0)
    if r.get("sector") in FINANCIAL_SECTORS:
        # Banks, insurers, fintechs define revenue differently from our
        # annual figure; check the size of the balance sheet and profit
        # instead (a wrong scale or column fails here too)
        ta_fy = prev.get("total_assets", np.nan)
        if not np.isnan(a) and ta_fy == ta_fy and ta_fy > 0 and not 0.5 <= a / ta_fy <= 2:
            return f"financial: total assets {a:.3g} vs last year {ta_fy:.3g}"
        ni_p, ni_fy = g("net_income_prior"), prev.get("ttm_net_income", np.nan)
        if not np.isnan(ni_p) and ni_fy == ni_fy and abs(ni_fy) > 0 and 0 < months < 12 \
                and abs(ni_p) > 1.5 * abs(ni_fy):
            return f"financial: prior year-to-date profit {ni_p:.3g} vs last year {ni_fy:.3g}"
        return ""
    rev_c, rev_p, rev_fy = g("revenue_current"), g("revenue_prior"), prev["ttm_revenue"]
    if rev_fy == rev_fy and rev_fy > 0:
        if not np.isnan(rev_p) and 0 < months < 12 and not (0.3 * rev_fy * months / 12 <= rev_p <= 1.05 * rev_fy):
            return f"revenue prior year-to-date: {rev_p:.3g} vs last year {rev_fy:.3g} ({months} months)"
        if not np.isnan(rev_c) and not np.isnan(rev_p):
            ttm = rev_fy + rev_c - rev_p
            if not 0.2 <= ttm / rev_fy <= 5:
                return f"revenue: trailing {ttm:.3g} vs last year {rev_fy:.3g}"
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

