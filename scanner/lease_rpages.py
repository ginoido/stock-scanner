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
    units), or None. Takes the first lease-payment line of the cash-flow
    statement and its first number (the current-year column)."""
    section = cash_flow_section(text)
    if not section:
        return None
    m = SCALE.search(section[:800])
    scale = SCALES[m.group(1).lower()] if m else 1.0
    for line in section.splitlines():
        if LEASE_LINE.search(line) and PAYMENT.search(line) and not NOT_THIS.search(line):
            nums = [n for n in NUMBER.findall(line) if re.search(r"\d", n)]
            # drop numbers that are part of the label (e.g. "IFRS 16")
            nums = [n for n in nums if len(re.sub(r"\D", "", n)) >= 1 and not re.fullmatch(r"\d{1,2}", n.strip())]
            if not nums:
                continue
            val = float(re.sub(r"[^\d.]", "", nums[0]))
            return abs(val) * scale
    return None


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
    return (ifrs & universe) - have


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
    store.save_table(out, "sec_facts_rpages")
    log.info("Lease payments from rendered cash-flow statements: %d of %d IFRS filers without a tag",
             found, len(filings))
    return out
