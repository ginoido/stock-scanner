"""D&A from a company's OWN XBRL tag (2026-12-07, user: "we must have a
depreciation figure for the relevant sectors").

Some filers stopped using a standard D&A tag and tag the cash-flow line with
their own concept (Rayonier since Q4 2025: ryn:...Depreciation
DepletionAndAmortization...). SEC companyfacts holds only standard
taxonomies, so these numbers never reach us. For every company whose latest
period still has no D&A after the standard tags and the parts
(analysis.fill_depreciation), this reads the XBRL instances of its recent
10-K / 10-Q / 20-F / 40-F filings and keeps the company-namespace concepts
whose name is a depreciation (+ depletion / amortization) total, without
dimensions. The largest such value of each period is stored as
us-gaap:DepreciationDepletionAndAmortization in table `sec_facts_custom_da`
(added by `fundamentals`). Free; `python -m scanner custom-da`.
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET

import pandas as pd

from . import store
from .http import client
from .sources.xbrl_instance import COLUMNS, XBRLI, _measure, _taxonomy, instance_url

log = logging.getLogger("scanner")

FORMS = {"10-K", "10-Q", "20-F", "40-F", "10-K/A", "10-Q/A"}
SINCE_DAYS = 800          # enough filings for FY + both year-to-dates
NAME_OK = re.compile(r"^(Depreciation|Depletion)\w*(Depletion|Amortization|Amortisation|Depreciation)", re.I)
NAME_BAD = re.compile(r"Accumulated|Deferred|Lease|RightOfUse|Tax|Impair|Gain|Loss|PerShare|Percent|Rate|"
                      r"Useful|Life|Segment|Capitalized|Policy|Reserve|Accrued|Provision|Discontinued", re.I)


def candidates() -> pd.DataFrame:
    """Companies whose newest period has no D&A (standard tags or parts)."""
    from .analysis import fill_depreciation
    fl = store.load_table("fundamentals_latest")
    last = fill_depreciation(fl.sort_values("period_end").groupby("cik").tail(1))
    miss = last[last["ttm_depreciation_amortization"].isna() & (last["ttm_revenue"] > 0)]
    ciks = set(miss["cik"])
    # companies found before are read again (their D&A now comes from this
    # table, so they no longer look missing; lease_rpages had that bug)
    if store.has_table("sec_facts_custom_da"):
        ciks |= set(store.load_table("sec_facts_custom_da", columns=["cik"])["cik"])
    return pd.DataFrame({"cik": sorted(ciks)})


def parse_custom_da(xml: bytes, cik: int, accn: str, form: str, filed) -> pd.DataFrame:
    root = ET.fromstring(xml)
    dim_tag = "{http://xbrl.org/2006/xbrldi}explicitMember"
    contexts = {}
    for c in root.iter(f"{XBRLI}context"):
        if any(True for _ in c.iter(dim_tag)):
            continue
        p = c.find(f"{XBRLI}period")
        s, e = p.find(f"{XBRLI}startDate"), p.find(f"{XBRLI}endDate")
        if s is not None and e is not None:
            contexts[c.get("id")] = (s.text.strip(), e.text.strip())
    units = {u.get("id"): _measure(u.find(f"{XBRLI}measure")) for u in root.iter(f"{XBRLI}unit")
             if u.find(f"{XBRLI}measure") is not None}
    rows = []
    for el in root:
        ctx = el.get("contextRef")
        if ctx not in contexts or el.text is None:
            continue
        m = re.match(r"\{(.*)\}(.*)", el.tag)
        if not m or _taxonomy(m.group(1)) is not None:
            continue   # standard taxonomies come from companyfacts
        name = m.group(2)
        if not NAME_OK.search(name) or NAME_BAD.search(name):
            continue
        unit = units.get(el.get("unitRef"), "")
        if not re.fullmatch(r"[A-Z]{3}", unit):
            continue
        start, end = contexts[ctx]
        rows.append((cik, "us-gaap", "DepreciationDepletionAndAmortization", unit, el.text.strip(),
                     start, end, None, None, form, filed, accn, name))
    df = pd.DataFrame(rows, columns=COLUMNS)
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["val"] = pd.to_numeric(df["val"], errors="coerce").abs()
    df = df.dropna(subset=["val"])
    # several own concepts in one period: the largest is the total
    return df.sort_values("val").groupby(["start", "end", "unit"]).tail(1).reset_index(drop=True)


def collect() -> pd.DataFrame:
    todo = candidates()
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate"])
    f = f[f["cik"].isin(todo["cik"]) & f["form"].isin(FORMS)
          & (pd.to_datetime(f["filingDate"]) >= pd.Timestamp.today() - pd.Timedelta(days=SINCE_DAYS))]
    frames, found = [], set()
    for r in f.itertuples():
        try:
            url = instance_url(r.cik, r.accessionNumber)
            if url is None:
                continue
            resp = client().get(url)
            if resp.status_code != 200:
                continue
            df = parse_custom_da(resp.content, r.cik, r.accessionNumber, r.form, r.filingDate)
        except Exception as e:   # noqa: BLE001
            log.warning("custom D&A %s %s: %s", r.cik, r.accessionNumber, e)
            continue
        if len(df):
            frames.append(df)
            found.add(r.cik)
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    if store.has_table("sec_facts_custom_da"):   # keep earlier facts not read again
        old = store.load_table("sec_facts_custom_da")
        out = pd.concat([out, old], ignore_index=True).drop_duplicates(["cik", "start", "end", "unit"])
    out = out.astype({"cik": "int64"}) if len(out) else out
    store.save_table(out, "sec_facts_custom_da")
    log.info("Custom D&A tags: %d companies without D&A, %d filings read, found for %d (%d facts; %s)",
             len(todo), len(f), len(found), len(out),
             out["frame"].value_counts().head(8).to_dict() if len(out) else {})
    return out
