"""IFRS lease payments read from SEC's rendered cash-flow statement (free).

Under IFRS 16 lease payments sit in financing cash flows. Many filers tag
them with a company-specific XBRL element, so companyfacts has nothing
(Telus, BCE, Unilever, Shell...). SEC renders each statement of the filing
as an "R page"; the cash-flow page shows the line as printed ("Payments of
lease liabilities", "Repayment of lease obligations - principal" ...).
This reads that line from the latest annual report (current-year column)
and saves it as a standard fact (table sec_facts_rpages, used by
`fundamentals`), so free cash flow is net of leases.

    python -m scanner lease-rpages
"""
from __future__ import annotations

import logging
import re

import pandas as pd

from . import store
from .extract import r_pages_text

log = logging.getLogger(__name__)

CONCEPT = ("ifrs-full", "PaymentsOfLeaseLiabilitiesClassifiedAsFinancingActivities")
LEASE_LINE = re.compile(r"lease", re.I)
PAYMENT = re.compile(r"payment|repayment|principal|paid|repaid", re.I)
NOT_THIS = re.compile(r"receiv|interest|incentive|proceeds|new lease|addition|right[- ]of[- ]use asset", re.I)
SCALE = re.compile(r"in (thousands|millions|billions)", re.I)
SCALES = {"thousands": 1e3, "millions": 1e6, "billions": 1e9}
NUMBER = re.compile(r"\(?-?\$?\s?[\d,]+(?:\.\d+)?\)?")


def cash_flow_section(text: str) -> str:
    """The cash-flow statement part of the R pages text."""
    parts = re.split(r"(?m)^=== ", text)
    flows = [p for p in parts if re.search(r"cash flow", p.split("\n", 1)[0], re.I)]
    return "\n".join(flows)


def lease_payment(text: str) -> float | None:
    """Lease principal paid in the current year (a positive number, full
    units), or None. SEC's rendered pages put the row label on one line and
    each column's value on the following lines ("Repayment of lease
    liabilities" / "(1,234)" / "(1,100)"): the first value after the label is
    the current year. Narrative notes (long sentences) are ignored."""
    section = cash_flow_section(text)
    if not section:
        return None
    m = SCALE.search(section[:800])
    scale = SCALES[m.group(1).lower()] if m else 1.0
    lines = [l.strip() for l in section.splitlines()]
    for i, line in enumerate(lines):
        if len(line) > 120 or not (LEASE_LINE.search(line) and PAYMENT.search(line)) or NOT_THIS.search(line):
            continue
        # value on the same line (plain text layout) or on the next line
        for cand in ([line] if re.search(r"\d[\d,]*\)?\s*$", line) else []) + lines[i + 1:i + 3]:
            nums = re.findall(r"\(?-?[£$€¥]?\s?\d[\d,]*(?:\.\d+)?\)?", cand)
            nums = [n for n in nums if not re.fullmatch(r"(19|20)\d\d", re.sub(r"\D", "", n))]
            if nums:
                return abs(float(re.sub(r"[^\d.]", "", nums[0]))) * scale
    return None


def leases_on_balance_sheet_face(text: str) -> bool | None:
    """True when the balance sheet shows lease liabilities on their own line
    (BP); False when it has no lease line, so the leases sit inside a debt
    line (Telus "long-term debt", Vodafone "borrowings", Unilever / SAP
    "financial liabilities"); None when no balance sheet page was found."""
    parts = re.split(r"(?m)^=== ", text)
    bs = [p for p in parts if re.search(r"financial position|balance sheet|financial condition",
                                        p.split("\n", 1)[0], re.I)]
    if not bs:
        return None
    return bool(re.search(r"lease (liabilit|obligation)", bs[0], re.I))


def collect_presentation() -> pd.DataFrame:
    """For every IFRS filer with lease liabilities: are they a separate
    balance-sheet line or inside debt? Table lease_presentation. Used to
    avoid counting leases twice (lease payments already off free cash flow
    AND lease liabilities inside debt)."""
    fl = store.load_table("fundamentals_latest", columns=["cik", "period_end", "lease_liabilities"])
    have = set(fl.loc[fl["lease_liabilities"] > 0, "cik"])
    facts = store.load_table("sec_facts", columns=["cik", "taxonomy"])
    ifrs = set(facts.loc[facts["taxonomy"] == "ifrs-full", "cik"].unique())
    universe = set(store.load_table("universe", columns=["cik"])["cik"])
    rows = []
    for r in latest_annual(have & ifrs & universe).itertuples():
        try:
            sep = leases_on_balance_sheet_face(r_pages_text(r.cik, r.accessionNumber))
        except Exception as e:
            log.warning("%s: %s", r.accessionNumber, e)
            continue
        if sep is not None:
            rows.append({"cik": r.cik, "accessionNumber": r.accessionNumber, "leases_separate": sep})
    out = pd.DataFrame(rows, columns=["cik", "accessionNumber", "leases_separate"])
    store.save_table(out, "lease_presentation")
    log.info("Lease presentation: %d IFRS filers, leases inside a debt line for %d",
             len(out), int((~out["leases_separate"].astype(bool)).sum()) if len(out) else 0)
    return out


def latest_annual(ciks: set[int]) -> pd.DataFrame:
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate", "reportDate"])
    f = f[f["cik"].isin(ciks) & f["form"].isin(["20-F", "40-F", "10-K"])]
    f = f.assign(filingDate=pd.to_datetime(f["filingDate"]), reportDate=pd.to_datetime(f["reportDate"]))
    return f.sort_values("filingDate").groupby("cik").tail(1)


def candidates() -> set[int]:
    """IFRS filers with no lease-payment figure in their last four periods."""
    fl = store.load_table("fundamentals_latest", columns=["cik", "period_end", "ttm_lease_payments"])
    last = fl.sort_values("period_end").groupby("cik").tail(4)
    have = set(last.loc[last["ttm_lease_payments"].notna(), "cik"])
    facts = store.load_table("sec_facts", columns=["cik", "taxonomy"])
    ifrs = set(facts.loc[facts["taxonomy"] == "ifrs-full", "cik"].unique())
    universe = set(store.load_table("universe", columns=["cik"])["cik"])
    # Companies whose figure came from an earlier run of this step are read again
    # (their figure counts as "have" above, but must be refreshed, not dropped).
    earlier = set(_existing()["cik"]) if store.has_table("sec_facts_rpages") else set()
    return ((ifrs & universe) - have) | (earlier & universe)


def _existing() -> pd.DataFrame:
    old = store.load_table("sec_facts_rpages")
    return old.dropna(subset=["cik", "val"]) if len(old) else old


def collect() -> pd.DataFrame:
    ciks = candidates()
    filings = latest_annual(ciks)
    cur = store.load_table("fundamentals_latest", columns=["cik", "period_end", "currency"]) \
               .sort_values("period_end").groupby("cik")["currency"].last()
    rows, found = [], 0
    for r in filings.itertuples():
        try:
            val = lease_payment(r_pages_text(r.cik, r.accessionNumber))
        except Exception as e:
            log.warning("%s: %s", r.accessionNumber, e)
            continue
        if val is None or not r.reportDate == r.reportDate:
            continue
        found += 1
        end = r.reportDate
        rows.append((r.cik, CONCEPT[0], CONCEPT[1], cur.get(r.cik, "USD"), val,
                     end - pd.DateOffset(years=1) + pd.Timedelta(days=1), end, end.year, "FY",
                     r.form, r.filingDate, r.accessionNumber, None))
    out = pd.DataFrame(rows, columns=["cik", "taxonomy", "concept", "unit", "val", "start", "end",
                                      "fy", "fp", "form", "filed", "accn", "frame"])
    # Keep earlier figures for companies not found this time (an SEC error must not erase them)
    if store.has_table("sec_facts_rpages"):
        old = _existing()
        old = old[~old["cik"].isin(out["cik"])]
        if len(old):
            out = pd.concat([out, old], ignore_index=True) if len(out) else old
    out = out.astype({"cik": "int64", "val": "float64", "start": "datetime64[ns]",
                      "end": "datetime64[ns]", "filed": "datetime64[ns]"})
    store.save_table(out, "sec_facts_rpages")
    log.info("Lease payments from rendered cash-flow statements: %d of %d IFRS filers without a tag",
             found, len(filings))
    return out
