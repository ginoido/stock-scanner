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
SCALES = {"units": 1, "thousands": 1e3, "millions": 1e6, "billions": 1e9}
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


# ---------------------------------------------------------------- the request

SYSTEM = """You read US SEC filings (10-Q and 10-K) and copy numbers from the \
financial statements exactly as printed. Rules:
- Use the consolidated statements of the whole company (include finance \
subsidiaries such as Ford Credit or GM Financial).
- Copy numbers as printed in the table, without converting units, and report \
the scale stated in the table header (units, thousands, millions or billions). \
Numbers in parentheses are negative.
- For a 10-Q use the column for the three months ended on the balance sheet \
date; for a 10-K use the full fiscal year.
- Debt: borrowings, notes, bonds, loans, commercial paper, term loans, \
securitization / asset-backed debt, and finance lease liabilities. Never \
operating lease liabilities. If a debt line combines debt with finance leases, \
put it in the debt field.
- If a number is not in the text, return null. Never estimate or calculate a \
number that is not printed, except adding lines of the same kind \
(e.g. two debt lines in the current section).
- In "evidence" quote the exact balance sheet lines you used for debt."""

FIELD = {"type": ["number", "null"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "period_end": {"type": ["string", "null"], "description": "balance sheet date, YYYY-MM-DD"},
        "currency": {"type": ["string", "null"], "description": "ISO code, e.g. USD"},
        "scale": {"type": "string", "enum": list(SCALES)},
        "short_term_debt": {**FIELD, "description": "current debt incl. current portion of long-term debt"},
        "long_term_debt": {**FIELD, "description": "non-current debt, excluding operating leases"},
        "finance_leases": {**FIELD, "description": "finance lease liabilities shown on separate lines"},
        "cash": {**FIELD, "description": "cash and cash equivalents (not restricted cash or investments)"},
        "revenue": {**FIELD, "description": "total revenues / net sales for the period"},
        "net_income": {**FIELD, "description": "net income attributable to the company (parent)"},
        "evidence": {"type": "string"},
    },
    "required": ["period_end", "currency", "scale", "short_term_debt", "long_term_debt",
                 "finance_leases", "cash", "revenue", "net_income", "evidence"],
    "additionalProperties": False,
}


def request_params(text: str, form: str) -> dict:
    return {
        "model": MODEL,
        "max_tokens": 4000,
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


def submit(name: str = "extract_test") -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    test = store.load_table(f"{name}_set")
    reqs = []
    for r in test.itertuples():
        text = statements_part(filing_text(r.cik, r.accessionNumber, r.primaryDocument))
        reqs.append(Request(custom_id=r.accessionNumber,
                            params=MessageCreateParamsNonStreaming(**request_params(text, r.form))))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id, "submitted": time.time()}, "claude", f"{name}_batch.json")
    log.info("Batch %s submitted with %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str = "extract_test", wait: bool = True) -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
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
                row.update(json.loads(text))
            except json.JSONDecodeError:
                row["status"] = "bad_json"
        rows.append(row)
    out = pd.DataFrame(rows)
    cost = usage["input"] / 1e6 * 0.05 + usage["output"] / 1e6 * 0.25  # batch = half price
    log.info("Tokens: %d in, %d out, cost ~$%.3f", usage["input"], usage["output"], cost)
    store.save_table(out, f"{name}_results")
    store.save_json({**usage, "cost_usd": cost}, "claude", f"{name}_usage.json")
    return out


# ---------------------------------------------------------------- accuracy

def scaled(res: pd.DataFrame) -> pd.DataFrame:
    """Extracted numbers in full units, columns prefixed got_."""
    s = res["scale"].map(SCALES).fillna(1) if "scale" in res else 1
    out = res[["accessionNumber"]].copy()
    for c in ("short_term_debt", "long_term_debt", "finance_leases", "cash", "revenue", "net_income"):
        out[f"got_{c}"] = pd.to_numeric(res.get(c), errors="coerce") * s
    out["got_debt"] = out[["got_short_term_debt", "got_long_term_debt"]].sum(axis=1, min_count=1)
    out["got_debt_fl"] = out["got_debt"] + out["got_finance_leases"].fillna(0)
    out["got_period_end"] = pd.to_datetime(res.get("period_end"), errors="coerce")
    return out


def _close(got, truth, tol=TOLERANCE):
    return ((got - truth).abs() <= tol * truth.abs().clip(lower=1)).fillna(False)


def accuracy(name: str = "extract_test") -> tuple[pd.DataFrame, pd.DataFrame]:
    test = store.load_table(f"{name}_set")
    d = test.merge(scaled(store.load_table(f"{name}_results")), on="accessionNumber", how="left")
    d["period_ok"] = d["got_period_end"] == pd.to_datetime(d["reportDate"])
    # The XBRL debt total may or may not include finance leases; either counts
    d["debt_ok"] = _close(d["got_debt"], d["debt"]) | _close(d["got_debt_fl"], d["debt"])
    for c in ("cash", "revenue", "net_income"):
        d[f"{c}_ok"] = _close(d[f"got_{c}"], d[c])
    known = d[d["group"] == "known"]
    rows = [{"field": c, "correct": int(known[f"{c}_ok"].sum()), "of": len(known)}
            for c in ("period", "debt", "cash", "revenue", "net_income")]
    miss = d[d["group"] == "debt_missing"]
    rows.append({"field": "debt found (debt_missing)", "correct": int(miss["got_debt"].notna().sum()),
                 "of": len(miss)})
    summary = pd.DataFrame(rows)
    summary["accuracy"] = summary["correct"] / summary["of"].replace(0, np.nan)
    return summary, d
