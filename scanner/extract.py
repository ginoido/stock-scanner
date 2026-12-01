"""Stage 2: reading numbers from filing text with the Claude API.

Some companies report debt or profit under their own XBRL tags (Ford, GM,
Textron, Hertz...), so the standard tags miss them. Here we download the
filing itself, keep the financial statements part, and ask Claude Haiku
(Batch API, half price) to read the numbers.

Before using it on everything we check accuracy on a test set: companies
where the XBRL numbers ARE known, so the answer can be compared.

    python -m scanner extract-test prepare   # pick 50 filings, download text
    python -m scanner extract-test submit    # send the batch (costs money)
    python -m scanner extract-test collect   # wait, read results, accuracy report
"""
from __future__ import annotations

import html
import json
import logging
import re
import time
from html.parser import HTMLParser

import numpy as np
import pandas as pd

from . import store
from .http import client
from .metrics import total_debt

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
# Haiku 5.5 costs 5x more above 100K input tokens: stay well below.
MAX_CHARS = 240_000
# "revenue" means something else for banks, insurers and BDCs
EXCLUDED_SUB_INDUSTRIES = {"bank", "insurance_property_casualty", "insurance_life", "bdc"}
SCALES = {"units": 1, "thousands": 1e3, "millions": 1e6, "billions": 1e9,
          "lakh": 1e5, "crore": 1e7}   # Indian reports: 1 lakh = 1e5, 1 crore = 1e7
TOLERANCE = 0.01  # within 1% counts as correct


# ---------------------------------------------------------------- filing text

class _TextParser(HTMLParser):
    """HTML to plain text; table cells joined with ' | ' so rows stay readable."""

    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style") or (tag.endswith("header") and ":" in tag):
            self.skip += 1
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag in ("tr", "p", "div", "br", "li", "h1", "h2", "h3", "h4"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") or (tag.endswith("header") and ":" in tag):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(raw: str) -> str:
    p = _TextParser()
    p.feed(raw)
    text = html.unescape("".join(p.out)).replace("\xa0", " ")
    lines = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line)
        line = re.sub(r"(\s*\|\s*)+", " | ", line).strip(" |")
        line = re.sub(r"([$€£(]) \| ", r"\1", line).replace(" | %", "%").replace(" | )", ")")
        if line:
            lines.append(line)
    return "\n".join(lines)


def filing_url(cik: int, accession: str, document: str) -> str:
    return (f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
            f"{accession.replace('-', '')}/{document}")


def filing_text(cik: int, accession: str, document: str) -> str:
    """Downloads a filing once (cached in data/raw) and returns its text."""
    path = store.raw_path("filings_text", f"{accession}.txt")
    if path.exists():
        return path.read_text()
    resp = client().get(filing_url(cik, accession, document))
    resp.raise_for_status()
    text = html_to_text(resp.text)
    path.write_text(text)
    return text


def statements_part(text: str, max_chars: int = MAX_CHARS) -> str:
    """The financial statements section: from the balance sheet heading after
    the table of contents, up to max_chars (keeps cost and size down)."""
    pattern = re.compile(r"(consolidated|condensed|combined)[^\n]{0,60}(balance sheets?|"
                         r"statements? of financial (position|condition))", re.I)
    hits = [m.start() for m in pattern.finditer(text)]
    # The table of contents lists it too; the real one sits next to numbers
    start = 0
    for h in hits:
        if len(re.findall(r"\d{1,3}(,\d{3})+", text[h:h + 3000])) >= 10:
            start = h
            break
    start = max(0, start - 20_000)  # income statement often comes first
    return text[start:start + max_chars]


def r_pages_text(cik: int, accession: str) -> str:
    """The financial statements as SEC renders them from the filing's XBRL
    (the R pages listed in FilingSummary.xml, category "Statements"). Short
    and clean; works for 40-F filings, whose statements sit in an exhibit,
    and for 20-Fs where the statements are not found in the main document."""
    import xml.etree.ElementTree as ET
    path = store.raw_path("filings_text", f"{accession}.rpages.txt")
    if path.exists():
        return path.read_text()
    base = filing_url(cik, accession, "")
    resp = client().get(base + "FilingSummary.xml")
    if resp.status_code != 200:
        return ""
    parts = []
    for rep in ET.fromstring(resp.content).iter("Report"):
        if (rep.findtext("MenuCategory") or "").lower() != "statements":
            continue
        name, html_file = rep.findtext("ShortName") or "", rep.findtext("HtmlFileName")
        if not html_file or re.search(r"parenthetical", name, re.I):
            continue
        page = client().get(base + html_file)
        if page.status_code == 200:
            html_page = page.text.split('<div style="display: none;">')[0]   # drop definitions
            html_page = re.sub(r"</?(div|a|span)\b[^>]*>", " ", html_page)    # keep rows on one line
            parts.append(f"=== {name} ===\n{html_to_text(html_page)}")
    text = "\n\n".join(parts)
    path.write_text(text)
    return text


# ---------------------------------------------------------------- the request

SYSTEM = """You read US SEC filings (10-Q and 10-K) and copy numbers from the \
financial statements exactly as printed. Rules:
- Use the consolidated statements of the whole company (include finance \
subsidiaries such as Ford Credit or GM Financial).
- Copy numbers as printed in the table, without converting units, and report \
the scale stated in the table header (units, thousands, millions or billions). \
Numbers in parentheses are negative.
- Income statement columns: a 10-Q usually shows "Three Months Ended" AND \
"Nine (or Six) Months Ended" columns side by side. Fill the *_three_months \
fields ONLY from the three-month column and the *_year_to_date fields ONLY \
from the year-to-date column, both for the current year (not the prior-year \
columns). A 10-K has only full-year columns: put them in *_year_to_date and \
leave *_three_months null.
- debt_lines: list EVERY balance sheet line (current and non-current) that \
holds debt: borrowings, notes payable, senior notes, bonds, loans, term \
loans, commercial paper, lines of credit, mortgages, convertible or \
exchangeable notes, securitization / asset-backed debt, debt owed to related \
parties, current portion / current maturities of long-term debt, and finance \
lease liabilities. Set kind: "debt" for borrowings and notes; \
"finance_lease" only for lines that say finance (or capital) lease; \
"other_obligation" for debt-like items that are not borrowings (film or \
programming obligations, royalty or revenue-interest obligations, \
sale-leaseback financing obligations, embedded derivatives, deferred \
purchase payments). Never list operating lease liabilities (a lease line \
that does not say finance or capital is operating), accounts payable, \
deposits or contingent consideration. Do not list a subtotal together with \
the lines it adds up. If the balance sheet shows no debt line but a note \
gives the debt balance, use the note and say so in evidence. If the company \
has no debt, return an empty list.
- If the consolidated balance sheet of the period is not in the text, set \
balance_sheet_found to false and return an empty debt_lines list.
- If a number is not in the text, return null. Never estimate or calculate.
- In "evidence" quote the exact lines you used for debt, revenue and net income."""

FIELD = {"type": ["number", "null"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "period_end": {"type": ["string", "null"], "description": "balance sheet date, YYYY-MM-DD"},
        "currency": {"type": ["string", "null"], "description": "ISO code, e.g. USD"},
        "scale": {"type": "string", "enum": list(SCALES)},
        "debt_lines": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "line label as printed"},
                "amount": {"type": "number", "description": "current period column"},
                "section": {"type": "string", "enum": ["current", "non_current"]},
                "kind": {"type": "string", "enum": ["debt", "finance_lease", "other_obligation"]},
            },
            "required": ["label", "amount", "section", "kind"],
            "additionalProperties": False}},
        "cash": {**FIELD, "description": "cash and cash equivalents (not restricted cash or investments)"},
        "revenue_three_months": {**FIELD, "description": "total revenues / net sales, three-month column"},
        "revenue_year_to_date": {**FIELD, "description": "total revenues / net sales, year-to-date or full-year column"},
        "net_income_three_months": {**FIELD, "description": "net income attributable to the parent, three-month column"},
        "net_income_year_to_date": {**FIELD, "description": "net income attributable to the parent, year-to-date or full-year column"},
        "balance_sheet_found": {"type": "boolean", "description": "the consolidated balance sheet of the period is in the text"},
        "evidence": {"type": "string"},
    },
    "required": ["period_end", "currency", "scale", "balance_sheet_found", "debt_lines", "cash",
                 "revenue_three_months", "revenue_year_to_date",
                 "net_income_three_months", "net_income_year_to_date", "evidence"],
    "additionalProperties": False,
}


def request_params(text: str, form: str) -> dict:
    return {
        "model": MODEL,
        "max_tokens": 6000,
        "output_config": {"effort": "low",
                          "format": {"type": "json_schema", "schema": SCHEMA}},
        "system": SYSTEM,
        "messages": [{"role": "user", "content":
                      f"Form {form}. Financial statements text:\n\n{text}"}],
    }


# ---------------------------------------------------------------- test set

def _latest_10q(filings: pd.DataFrame) -> pd.DataFrame:
    q = filings[filings["form"] == "10-Q"].copy()
    q["filingDate"] = pd.to_datetime(q["filingDate"])
    q["reportDate"] = pd.to_datetime(q["reportDate"])
    return q.sort_values("filingDate").groupby("cik").tail(1)


def truth_table() -> pd.DataFrame:
    """XBRL values per company and period end (the answers to check against)."""
    f = store.load_table("fundamentals_latest")
    t = pd.DataFrame({
        "cik": f["cik"], "period_end": pd.to_datetime(f["period_end"]),
        "currency": f["currency"],
        "debt": total_debt(f),
        "cash": f.get("cash"),
        "revenue": f.get("q_revenue"),
        "net_income": f.get("q_net_income"),
    })
    return t


def pick_test_set(n_known: int = 40, n_missing: int = 10, seed: int = 7) -> pd.DataFrame:
    """Latest 10-Q of n_known companies with all four numbers known in XBRL
    (random, across sectors) plus n_missing companies flagged debt_missing."""
    u = store.load_table("universe")
    u = u[~u["sub_industry"].isin(EXCLUDED_SUB_INDUSTRIES)]
    filings = _latest_10q(store.load_table("sec_filings", columns=[
        "cik", "accessionNumber", "form", "filingDate", "reportDate", "primaryDocument"]))
    cand = u[["cik", "ticker", "sector", "market_cap"]].merge(filings, on="cik")
    truth = truth_table()
    cand = cand.merge(truth, left_on=["cik", "reportDate"], right_on=["cik", "period_end"], how="left")
    cand = cand[cand["primaryDocument"].str.lower().str.endswith((".htm", ".html"), na=False)]

    known = cand.dropna(subset=["debt", "cash", "revenue", "net_income"])
    known = known[(known["currency"] == "USD") & (known["debt"] > 0)]
    # spread across sectors
    known = (known.sample(frac=1, random_state=seed)
             .assign(r=lambda d: d.groupby("sector").cumcount())
             .sort_values(["r"]).head(n_known).drop(columns="r"))
    known["group"] = "known"

    v = store.load_table("valuation_latest") if store.has_table("valuation_latest") else None
    missing = cand.iloc[0:0]
    if v is not None and "model" in v:
        # companies left out of the valuation because their debt is unknown
        miss_ciks = set(v.loc[v["model"] == "not_valued_debt_unknown", "cik"])
        missing = cand[cand["cik"].isin(miss_ciks)]
        # well-known names first, then the largest
        famous = ["F", "GM", "TXT", "HTZ"]
        missing = (missing.assign(p=~missing["ticker"].isin(famous))
                   .sort_values(["p", "market_cap"], ascending=[True, False]))
        missing = missing.head(n_missing).drop(columns="p")
    missing["group"] = "debt_missing"
    out = pd.concat([known, missing], ignore_index=True)
    return out[["cik", "ticker", "sector", "group", "accessionNumber", "form",
                "reportDate", "filingDate", "primaryDocument", "debt", "cash",
                "revenue", "net_income"]]


def prepare() -> pd.DataFrame:
    test = pick_test_set()
    chars = []
    for r in test.itertuples():
        try:
            chars.append(len(statements_part(filing_text(r.cik, r.accessionNumber, r.primaryDocument))))
        except Exception as e:
            log.error("%s: %s", r.ticker, e)
            chars.append(0)
    test["chars"] = chars
    test = test[test["chars"] > 5000]
    store.save_table(test, "extract_test_set")
    est_tokens = test["chars"].sum() / 3.2
    log.info("Test set: %d filings (%d known, %d debt_missing), ~%.1fM input tokens, "
             "estimated cost ~$%.2f (batch, Haiku 5.5)",
             len(test), (test["group"] == "known").sum(), (test["group"] == "debt_missing").sum(),
             est_tokens / 1e6, est_tokens / 1e6 * 0.05 + len(test) * 1500 / 1e6 * 0.25)
    return test


# ---------------------------------------------------------------- batch

def _anthropic():
    """Client with the user's own key. Reads SCANNER_ANTHROPIC_API_KEY first
    (some hosted sessions hide ANTHROPIC_API_KEY from commands), and always
    talks to the public API, not a base URL set for other tools."""
    import os
    import anthropic
    key = os.environ.get("SCANNER_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("No Claude API key: set SCANNER_ANTHROPIC_API_KEY in the environment")
    return anthropic.Anthropic(api_key=key, base_url="https://api.anthropic.com")


def submit(name: str = "extract_test", run: str = "v3") -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    test = store.load_table(f"{name}_set")
    reqs = []
    for r in test.itertuples():
        if name.startswith("debt_retry"):
            text = r_pages_text(r.cik, r.accessionNumber)
        else:
            text = statements_part(filing_text(r.cik, r.accessionNumber, r.primaryDocument))
        reqs.append(Request(custom_id=r.accessionNumber,
                            params=MessageCreateParamsNonStreaming(**request_params(text, r.form))))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id, "submitted": time.time()}, "claude",
                    f"{name}_{run}_batch.json")
    log.info("Batch %s submitted with %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str = "extract_test", run: str = "v3", wait: bool = True) -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_{run}_batch.json").read_text())["batch_id"]
    while True:
        b = c.messages.batches.retrieve(batch_id)
        if b.processing_status == "ended" or not wait:
            break
        log.info("Batch %s: %d processing", batch_id, b.request_counts.processing)
        time.sleep(30)
    rows, usage = [], {"input": 0, "output": 0}
    for res in c.messages.batches.results(batch_id):
        row = {"accessionNumber": res.custom_id, "status": res.result.type}
        if res.result.type == "succeeded":
            msg = res.result.message
            usage["input"] += msg.usage.input_tokens
            usage["output"] += msg.usage.output_tokens
            row["stop_reason"] = msg.stop_reason
            text = next((b.text for b in msg.content if b.type == "text"), "")
            try:
                data = json.loads(text)
                data["debt_lines"] = json.dumps(data.get("debt_lines") or [])
                row.update(data)
            except json.JSONDecodeError:
                row["status"] = "bad_json"
        rows.append(row)
    out = pd.DataFrame(rows)
    cost = usage["input"] / 1e6 * 0.05 + usage["output"] / 1e6 * 0.25  # batch = half price
    log.info("Tokens: %d in, %d out, cost ~$%.3f", usage["input"], usage["output"], cost)
    store.save_table(out, f"{name}_{run}_results")
    store.save_json({**usage, "cost_usd": cost}, "claude", f"{name}_{run}_usage.json")
    return out


# ---------------------------------------------------------------- accuracy

OTHER_OBLIGATION = re.compile(r"film|programming|content obligation|royalt|revenue interest|"
                              r"derivative|sale.?leaseback|financing obligation|deferred purchase", re.I)
FINANCE_LEASE = re.compile(r"financ\w* lease|capital lease|finance obligation", re.I)


def line_kind(label: str, kind: str | None) -> str | None:
    """Fixed rules on the line label, applied after Claude: debt-like items
    that are not borrowings go to other_obligation; a lease line that does not
    say finance / capital is an operating lease and is dropped."""
    label = label or ""
    if OTHER_OBLIGATION.search(label):
        return "other_obligation"
    if re.search(r"lease", label, re.I) and not FINANCE_LEASE.search(label):
        return None if kind in ("finance_lease", "debt") else kind
    return kind


def debt_totals(debt_lines_json) -> dict:
    """Sums the listed debt lines (as printed, before scale)."""
    try:
        lines = json.loads(debt_lines_json) if isinstance(debt_lines_json, str) else []
    except json.JSONDecodeError:
        lines = []
    if not isinstance(lines, list):
        lines = []
    tot = {"short_term_debt": 0.0, "long_term_debt": 0.0, "finance_leases": 0.0,
           "other_obligations": 0.0}
    for ln in lines:
        amt = ln.get("amount")
        if not isinstance(amt, (int, float)):
            continue
        kind = line_kind(ln.get("label", ""), ln.get("kind"))
        if kind is None:
            continue
        if kind == "other_obligation":
            tot["other_obligations"] += amt
        elif kind == "finance_lease":
            tot["finance_leases"] += amt
        elif ln.get("section") == "current":
            tot["short_term_debt"] += amt
        else:
            tot["long_term_debt"] += amt
    tot["n_lines"] = len(lines)
    return tot


def scaled(res: pd.DataFrame, forms: pd.Series | None = None) -> pd.DataFrame:
    """Extracted numbers in full units, columns prefixed got_. For a 10-Q the
    quarter figures come from the three-month column, for a 10-K from the
    full-year column. A filing with an empty debt list has zero debt."""
    s = res["scale"].map(SCALES).fillna(1) if "scale" in res else 1
    out = res[["accessionNumber"]].copy()
    debt = pd.DataFrame([debt_totals(x) for x in res.get("debt_lines", pd.Series([None] * len(res)))],
                        index=res.index)
    for c in ("short_term_debt", "long_term_debt", "finance_leases", "other_obligations"):
        out[f"got_{c}"] = debt[c] * s
    out["got_debt"] = out["got_short_term_debt"] + out["got_long_term_debt"]
    out["got_debt_fl"] = out["got_debt"] + out["got_finance_leases"]
    ok = res.get("status", pd.Series("succeeded", index=res.index)) == "succeeded"
    for c in ("got_short_term_debt", "got_long_term_debt", "got_finance_leases",
              "got_other_obligations", "got_debt", "got_debt_fl"):
        out.loc[~ok, c] = np.nan
    out["got_cash"] = pd.to_numeric(res.get("cash"), errors="coerce") * s
    annual = (forms.reindex(res.index).isin(["10-K", "20-F", "40-F"]) if forms is not None
              else pd.Series(False, index=res.index))
    for c in ("revenue", "net_income"):
        q = pd.to_numeric(res.get(f"{c}_three_months"), errors="coerce") * s
        y = pd.to_numeric(res.get(f"{c}_year_to_date"), errors="coerce") * s
        out[f"got_{c}"] = np.where(annual, y, q)
        out[f"got_{c}_ytd"] = y
    out["got_period_end"] = pd.to_datetime(res.get("period_end"), errors="coerce")
    return out


def _close(got, truth, tol=TOLERANCE):
    return ((got - truth).abs() <= tol * truth.abs().clip(lower=1)).fillna(False)


def accuracy(name: str = "extract_test", run: str = "v3") -> tuple[pd.DataFrame, pd.DataFrame]:
    test = store.load_table(f"{name}_set")
    res = store.load_table(f"{name}_{run}_results")
    forms = res["accessionNumber"].map(test.set_index("accessionNumber")["form"])
    d = test.merge(scaled(res, forms), on="accessionNumber", how="left")
    d["period_ok"] = d["got_period_end"] == pd.to_datetime(d["reportDate"])
    # The XBRL debt total may or may not include finance leases; either counts
    d["debt_ok"] = _close(d["got_debt"], d["debt"]) | _close(d["got_debt_fl"], d["debt"])
    for c in ("cash", "revenue", "net_income"):
        d[f"{c}_ok"] = _close(d[f"got_{c}"], d[c])
    known = d[d["group"] == "known"]
    rows = [{"field": c, "correct": int(known[f"{c}_ok"].sum()), "of": len(known)}
            for c in ("period", "debt", "cash", "revenue", "net_income")]
    miss = d[d["group"] == "debt_missing"]
    rows.append({"field": "debt found (debt_missing)", "correct": int((miss["got_debt"] > 0).sum()),
                 "of": len(miss)})
    summary = pd.DataFrame(rows)
    summary["accuracy"] = summary["correct"] / summary["of"].replace(0, np.nan)
    return summary, d


# ---------------------------------------------------------------- all debt-unknown companies

FORMS = ("10-Q", "10-K", "20-F")


def prepare_debt_missing(name: str = "debt_missing", ciks: set[int] | None = None) -> pd.DataFrame:
    """Latest 10-Q / 10-K / 20-F of every company left out of the valuation
    because its debt is unknown (model not_valued_debt_unknown), or of the
    companies `ciks` (daily update: new filings of companies whose debt is
    read from the text)."""
    v = store.load_table("valuation_latest", columns=["cik", "ticker", "sector", "model"])
    v = v[v["cik"].isin(ciks)] if ciks is not None else v[v["model"] == "not_valued_debt_unknown"]
    f = store.load_table("sec_filings", columns=[
        "cik", "accessionNumber", "form", "filingDate", "reportDate", "primaryDocument"])
    f = f[f["form"].isin(FORMS) & f["primaryDocument"].str.lower().str.endswith((".htm", ".html"), na=False)]
    f = f.assign(filingDate=pd.to_datetime(f["filingDate"]), reportDate=pd.to_datetime(f["reportDate"]))
    latest = f.sort_values("filingDate").groupby("cik").tail(1)
    out = v.merge(latest, on="cik", how="left")
    no_filing = out[out["accessionNumber"].isna()]
    if len(no_filing):
        log.warning("No 10-Q/10-K/20-F for %d companies: %s", len(no_filing),
                    ", ".join(no_filing["ticker"].head(20)))
    out = out.dropna(subset=["accessionNumber"])
    chars = []
    for r in out.itertuples():
        try:
            chars.append(len(statements_part(filing_text(r.cik, r.accessionNumber, r.primaryDocument))))
        except Exception as e:
            log.error("%s: %s", r.ticker, e)
            chars.append(0)
    out["chars"] = chars
    out = out[out["chars"] > 5000]
    store.save_table(out, f"{name}_set")
    est = out["chars"].sum() / 3.2 / 1e6
    log.info("%s: %d filings, ~%.1fM input tokens, estimated cost ~$%.2f",
             name, len(out), est, est * 0.05 + len(out) * 1500 / 1e6 * 0.25)
    return out


NO_BALANCE_SHEET = re.compile(
    r"not includ|does not include|doesn't include|no consolidated balance sheet|"
    r"balance sheet[^.]{0,40}not (in|provided|available)|not (in|part of) the provided|"
    r"only totals|selected financial data", re.I)


def balance_sheet_seen(d: pd.DataFrame) -> pd.Series:
    """False when Claude says the balance sheet was not in the text. Uses the
    balance_sheet_found field when present; for older runs without it, the
    evidence text (checked only when no debt line was found). An empty debt
    list then means "unknown", not zero."""
    ev = d["evidence"].fillna("").astype(str)
    has_lines = d["debt_lines"].fillna("[]").astype(str).str.strip() != "[]"
    seen = has_lines | ~ev.str.contains(NO_BALANCE_SHEET)
    if "balance_sheet_found" in d:
        flag = d["balance_sheet_found"]
        seen = seen & flag.where(flag.notna(), True).astype(bool)
    return seen.reindex(d.index).fillna(False)


def prepare_debt_retry(name: str = "debt_retry", ciks: set[int] | None = None) -> pd.DataFrame:
    """Companies still without debt after the first run (40-F filers and
    filings whose balance sheet was not found): latest annual or quarterly
    filing, statements taken from the R pages. `ciks`: only these companies
    (daily update)."""
    v = store.load_table("valuation_latest", columns=["cik", "ticker", "sector", "model"])
    v = v[v["cik"].isin(ciks)] if ciks is not None else v[v["model"] == "not_valued_debt_unknown"]
    f = store.load_table("sec_filings", columns=[
        "cik", "accessionNumber", "form", "filingDate", "reportDate", "primaryDocument"])
    f = f[f["form"].isin([x for base in FORMS + ("40-F",) for x in (base, base + "/A")])]
    f = f.assign(filingDate=pd.to_datetime(f["filingDate"]), reportDate=pd.to_datetime(f["reportDate"]))
    # newest filing of the latest report date that has R pages (an amendment
    # may carry the XBRL when the original filing has none)
    rows = []
    for cik, g in f[f["cik"].isin(v["cik"])].groupby("cik"):
        g = g[g["reportDate"] == g["reportDate"].max()].sort_values("filingDate", ascending=False)
        for r in g.itertuples():
            n = len(r_pages_text(r.cik, r.accessionNumber))
            if n >= 2000:
                rows.append({**r._asdict(), "chars": n})
                break
        else:
            rows.append({**g.iloc[0].to_dict(), "chars": 0})
    out = v.merge(pd.DataFrame(rows).drop(columns="Index", errors="ignore"), on="cik")
    out["form"] = out["form"].str.replace("/A", "", regex=False)
    empty = out[out["chars"] < 2000]
    if len(empty):
        log.warning("No R pages for: %s", ", ".join(empty["ticker"]))
    out = out[out["chars"] >= 2000]
    store.save_table(out, f"{name}_set")
    log.info("%s: %d filings, ~%.2fM input tokens", name, len(out), out["chars"].sum() / 3.2 / 1e6)
    return out


def apply_debt(name: str = "debt_missing", run: str = "v1") -> pd.DataFrame:
    """Saves extracted debt as table debt_extracted (cik, period_end, debt...).
    Kept only when the filing's balance sheet date matches the report date.
    debt = borrowings and notes; finance leases and other obligations are
    kept in their own columns (the XBRL debt used elsewhere excludes them)."""
    test = store.load_table(f"{name}_set")
    res = store.load_table(f"{name}_{run}_results")
    forms = res["accessionNumber"].map(test.set_index("accessionNumber")["form"])
    d = test.merge(scaled(res, forms), on="accessionNumber", how="left")
    d = d.merge(res[["accessionNumber", "currency", "evidence"]], on="accessionNumber", how="left")
    ok = d["got_period_end"].eq(d["reportDate"]) & d["got_debt"].notna() & balance_sheet_seen(
        d.merge(res, on="accessionNumber", how="left", suffixes=("", "_r")))
    ok &= d["reportDate"] >= pd.Timestamp.today() - pd.DateOffset(months=15)  # stale filings
    bad = d[~ok]
    if len(bad):
        log.warning("Not used (failed or date mismatch): %s", ", ".join(bad["ticker"]))
    out = d[ok].rename(columns={"reportDate": "period_end", "got_debt": "debt_extracted",
                                "got_finance_leases": "finance_leases_extracted",
                                "got_other_obligations": "other_obligations_extracted"})
    out = out[["cik", "ticker", "period_end", "form", "accessionNumber", "currency",
               "debt_extracted", "finance_leases_extracted", "other_obligations_extracted", "evidence"]]
    store.save_table(out, f"{name}_debt")
    log.info("Debt from filing text saved for %d of %d companies", len(out), len(d))
    return combine_debt()


DEBT_RUNS = ["debt_missing", "debt_retry", "debt_retry2"]  # later runs win for the same company


def combine_debt(extra_runs: list[str] | None = None) -> pd.DataFrame:
    """Table debt_extracted = all extraction runs. One row per company and
    period end (a later run wins for the same period); older periods are
    kept so a newer statement without extracted debt can fall back to them."""
    if extra_runs is None:
        from .daily import load_state
        extra_runs = load_state().get("claude", {}).get("debt_runs", [])
    frames = [store.load_table(f"{n}_debt").assign(run=n)
              for n in DEBT_RUNS + list(extra_runs) if store.has_table(f"{n}_debt")]
    out = pd.concat(frames, ignore_index=True)
    out["period_end"] = pd.to_datetime(out["period_end"])
    out = out.drop_duplicates(["cik", "period_end"], keep="last").sort_values(["cik", "period_end"])
    store.save_table(out, "debt_extracted")
    log.info("debt_extracted: %d companies (%s)", len(out), out["run"].value_counts().to_dict())
    return out
