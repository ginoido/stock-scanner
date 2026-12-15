"""XBRL numbers read straight from a filing, for filings that SEC's
companyfacts API leaves out.

The companyfacts API sometimes holds only the cover page (dei) of a recent
filing: in Nov 2026 this was the case for the latest 20-F of about 1 in 3
foreign filers (TSMC among them), so their statements were a year old. Here
we open the filing's own XBRL instance (for inline XBRL, SEC publishes it as
<document>_htm.xml) and turn it into rows in the same format as sec_facts.
Only facts without dimensions are kept, as in companyfacts.

    python -m scanner sec-instances
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from .. import store
from ..http import client
from ..settings import settings
from .sec import sec_concepts

log = logging.getLogger(__name__)

XBRLI = "{http://www.xbrl.org/2003/instance}"
COLUMNS = ["cik", "taxonomy", "concept", "unit", "val", "start", "end", "fy", "fp",
           "form", "filed", "accn", "frame"]


def _taxonomy(namespace: str) -> str | None:
    if "ifrs" in namespace:
        return "ifrs-full"
    if "us-gaap" in namespace:
        return "us-gaap"
    if "/dei/" in namespace:
        return "dei"
    if "srt" in namespace:
        return "srt"
    return None


def _measure(el) -> str:
    return el.text.strip().split(":")[-1]


def parse_instance(xml: bytes | str, cik: int, accn: str, form: str, filed) -> pd.DataFrame:
    root = ET.fromstring(xml)
    # Combined filings (a REIT and its operating partnership, a utility and its
    # subsidiaries) tag every number with dei:LegalEntityAxis. The registrant's
    # member is the one whose dei:EntityCentralIndexKey is this CIK; its
    # numbers count as the company's own.
    dim_tag = "{http://xbrl.org/2006/xbrldi}explicitMember"
    ctx_dims = {c.get("id"): [(m.get("dimension"), m.text) for m in c.iter(dim_tag)]
                for c in root.iter(f"{XBRLI}context")}
    own_member, other_members = None, set()
    for el in root:
        if el.tag.endswith("}EntityCentralIndexKey") and el.text:
            dims = ctx_dims.get(el.get("contextRef")) or []
            if len(dims) == 1 and dims[0][0].endswith("LegalEntityAxis"):
                if int(el.text.strip()) == int(cik):
                    own_member = dims[0][1]
                else:
                    other_members.add(dims[0][1])
    if own_member is None and other_members:
        # The registrant's own cover data is untagged but its numbers carry a
        # member (Tanger: TangerIncMember): the one entity member that does
        # not belong to the co-registrants
        members = {d[0][1] for d in ctx_dims.values()
                   if len(d) == 1 and d[0][0].endswith("LegalEntityAxis")} - other_members
        if len(members) == 1:
            cand = next(iter(members))
            # ...but only when the undimensioned contexts do not already hold
            # the statements (2026-12-13: BXP's own numbers are undimensioned;
            # its one other member, UnconsolidatedJointVenturesMember, was
            # taken as the company -> revenue $105M instead of $911M)
            plain = {c for c, d in ctx_dims.items() if not d}
            cand_ctx = {c for c, d in ctx_dims.items()
                        if len(d) == 1 and d[0][0].endswith("LegalEntityAxis") and d[0][1] == cand}
            n_plain = n_cand = 0
            for el in root:
                c = el.get("contextRef")
                if c is None or "/dei/" in el.tag:
                    continue
                n_plain += c in plain
                n_cand += c in cand_ctx
            if n_cand > n_plain:
                own_member = cand
    # 2026-12-15 (Cinemark): the cover is undimensioned, but the balance
    # sheet is tagged only with the registrant's own entity member, named
    # after its own prefix (cnk:CnkMember). Its values FILL what the
    # undimensioned contexts lack; they never replace them.
    fill_member = None
    if own_member is None:
        for d in ctx_dims.values():
            if len(d) == 1 and d[0][0].endswith("LegalEntityAxis") and d[0][1]:
                pre, _, local = d[0][1].partition(":")
                if local.lower() == f"{pre.lower()}member":
                    fill_member = d[0][1]
                    break
    contexts, fill_ctx = {}, set()
    for c in root.iter(f"{XBRLI}context"):
        dims = ctx_dims[c.get("id")]
        own = own_member is not None and len(dims) == 1 and dims[0][0].endswith("LegalEntityAxis") \
            and dims[0][1] == own_member
        fill = fill_member is not None and len(dims) == 1 and dims[0][0].endswith("LegalEntityAxis") \
            and dims[0][1] == fill_member
        if fill:
            fill_ctx.add(c.get("id"))
        if dims and not own and not fill:
            continue  # dimensional (segment / member) values
        p = c.find(f"{XBRLI}period")
        inst = p.find(f"{XBRLI}instant")
        if inst is not None:
            contexts[c.get("id")] = (None, inst.text.strip())
        else:
            contexts[c.get("id")] = (p.find(f"{XBRLI}startDate").text.strip(),
                                     p.find(f"{XBRLI}endDate").text.strip())
    units = {}
    for u in root.iter(f"{XBRLI}unit"):
        div = u.find(f"{XBRLI}divide")
        if div is not None:
            num = div.find(f"{XBRLI}unitNumerator/{XBRLI}measure")
            den = div.find(f"{XBRLI}unitDenominator/{XBRLI}measure")
            units[u.get("id")] = f"{_measure(num)}/{_measure(den)}"
        else:
            units[u.get("id")] = _measure(u.find(f"{XBRLI}measure"))

    concepts = sec_concepts()
    rows, fy, fp = [], None, None
    for el in root:
        ctx = el.get("contextRef")
        if ctx is None or ctx not in contexts:
            continue
        m = re.match(r"\{(.*)\}(.*)", el.tag)
        if not m:
            continue
        tax, name = _taxonomy(m.group(1)), m.group(2)
        if tax == "dei" and name == "DocumentFiscalYearFocus":
            fy = el.text
        if tax == "dei" and name == "DocumentFiscalPeriodFocus":
            fp = el.text
        if tax is None or name not in concepts.get(tax, ()):
            continue
        if el.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true" or el.text is None:
            continue
        start, end = contexts[ctx]
        rows.append((cik, tax, name, units.get(el.get("unitRef"), ""), el.text.strip(),
                     start, end, None, None, form, filed, accn, ctx in fill_ctx))
    df = pd.DataFrame(rows, columns=COLUMNS)
    if fill_ctx:
        key = ["concept", "start", "end"]
        plain = df[df["frame"] != True][key].drop_duplicates().assign(_p=True)  # noqa: E712
        df = df.merge(plain, on=key, how="left")
        df = df[(df["frame"] != True) | df["_p"].isna()].drop(columns="_p")  # noqa: E712
    df["frame"] = None
    df["fy"] = pd.to_numeric(fy, errors="coerce")
    df["fp"] = fp or ("FY" if form.startswith(("10-K", "20-F", "40-F")) else None)
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["val"] = pd.to_numeric(df["val"], errors="coerce")
    # The same fact can appear twice (e.g. in two statements): keep one
    return df.dropna(subset=["val"]).drop_duplicates(
        ["concept", "unit", "start", "end", "val"]).reset_index(drop=True)


def instance_url(cik: int, accn: str) -> str | None:
    """URL of the XBRL instance in a filing folder, or None."""
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn.replace('-', '')}/"
    resp = client().get(base + "index.json")
    if resp.status_code != 200:
        return None
    names = [i["name"] for i in resp.json().get("directory", {}).get("item", [])]
    inline = [n for n in names if n.endswith("_htm.xml")]
    if inline:
        return base + inline[0]
    plain = [n for n in names if n.endswith(".xml") and not re.search(
        r"(_cal|_def|_lab|_pre|FilingSummary|MetaLinks)\.xml$|^R\d+\.xml$", n)]
    return base + plain[0] if plain else None


def missing_filings(since: str = "2025-01-01", min_facts: int = 25) -> pd.DataFrame:
    """Every annual and quarterly filing since `since` of the companies in
    the universe for which companyfacts has no financial (non-dei) number.
    All of them, not only the latest: a later amendment (often Part III
    only, no numbers) must not hide an original 10-K that is missing (Tanger)."""
    # 6-K are excluded: thousands of them, most without XBRL (press releases)
    forms = {f for f in settings()["sec"]["forms"] if not f.startswith("6-K")}
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate"])
    f = f[f["form"].isin(forms) & (pd.to_datetime(f["filingDate"]) >= since)]
    f = f[f["cik"].isin(store.load_table("universe", columns=["cik"])["cik"])]
    facts = store.load_table("sec_facts", columns=["taxonomy", "accn"])
    # Partly covered counts as missing: companyfacts sometimes keeps only a
    # handful of a filing's numbers (Tanger's 10-K: 14, no revenue)
    counts = facts.loc[facts["taxonomy"] != "dei", "accn"].value_counts()
    have = set(counts[counts >= min_facts].index)
    # ... and so does a report without total assets (2026-12-15): Cinemark
    # tags its balance sheet only with the LegalEntityAxis (read here with
    # the registrant's member); WPP's and RentoKil's IFRS 20-Fs reach
    # companyfacts without it. Amendments are skipped (often no numbers).
    assets = set(store.load_table("sec_facts", columns=["concept", "accn"]).query(
        "concept in ['Assets', 'LiabilitiesAndStockholdersEquity', 'EquityAndLiabilities']")["accn"])
    no_assets = ~f["accessionNumber"].isin(assets) & ~f["form"].str.endswith("/A")
    return f[~f["accessionNumber"].isin(have) | no_assets].reset_index(drop=True)


def collect_missing_instances(workers: int = 4, todo: pd.DataFrame | None = None,
                              save: bool = True) -> pd.DataFrame:
    todo = missing_filings() if todo is None else todo
    log.info("Filings missing from companyfacts: %d (%s)", len(todo),
             todo["form"].value_counts().to_dict())
    frames, failed = [], []

    def one(r):
        url = instance_url(r.cik, r.accessionNumber)
        if url is None:
            return None
        resp = client().get(url)
        resp.raise_for_status()
        return parse_instance(resp.content, r.cik, r.accessionNumber, r.form, r.filingDate)

    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(one, r): r for r in todo.itertuples()}
        for fut in as_completed(futs):
            r = futs[fut]
            try:
                df = fut.result()
            except Exception as e:
                log.warning("%s %s: %s", r.cik, r.accessionNumber, e)
                df = None
            if df is None or df.empty:
                failed.append(r.accessionNumber)
            else:
                frames.append(df)
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    if save:
        store.save_table(out, "sec_facts_instances")
    log.info("XBRL read from %d filings (%d rows); no XBRL found in %d",
             len(frames), len(out), len(failed))
    return out
