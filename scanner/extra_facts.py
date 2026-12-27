"""Two kinds of SEC numbers the normal collection misses (2026-12-27, CIG check):

1. Concession investments. IFRS concession companies (Cemig, Copel, Mexican
   airports) book their network spending under a tag of their own ("contract
   assets"), which SEC companyfacts does not hold. The concepts were matched
   by hand to the cash-flow statement: config/concession_capex.csv. Read from
   the filing's XBRL, stored as custom:ConcessionInvestments.
2. Finance income of companies without an operating-income tag: needed to
   take it off "pre-tax income + interest expense" (metrics.ebit_of).
   New filings bring it by themselves (config/line_items.yaml); this is the
   history of facts collected before the item existed.

Table `sec_facts_extra`. Free; `python -m scanner extra-facts`.
"""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import store
from .http import client
from .settings import CONFIG_DIR
from .sources.sec import FACTS_URL, parse_company_facts
from .sources.xbrl_instance import COLUMNS, XBRLI, _measure, instance_url, parse_instance

log = logging.getLogger("scanner")

ANNUAL_REPORTS = 8     # each 20-F holds three years


def parse_concession(xml: bytes, concepts: list[str], cik: int, accn: str, form: str, filed) -> pd.DataFrame:
    root = ET.fromstring(xml)
    dim = "{http://xbrl.org/2006/xbrldi}explicitMember"
    ctx = {}
    for c in root.iter(f"{XBRLI}context"):
        s, e = c.find(f".//{XBRLI}startDate"), c.find(f".//{XBRLI}endDate")
        if s is not None and e is not None and not any(True for _ in c.iter(dim)):
            ctx[c.get("id")] = (s.text.strip(), e.text.strip())
    units = {u.get("id"): _measure(m) for u in root.iter(f"{XBRLI}unit")
             if (m := u.find(f"{XBRLI}measure")) is not None}
    rows = []
    for el in root:
        name = el.tag.split("}")[-1]
        if name not in concepts or el.get("contextRef") not in ctx or not (el.text or "").strip():
            continue
        s, e = ctx[el.get("contextRef")]
        rows.append({"cik": cik, "taxonomy": "custom", "concept": "ConcessionInvestments",
                     "unit": units.get(el.get("unitRef")), "val": abs(float(el.text)), "start": s, "end": e,
                     "fp": "FY", "form": form, "filed": filed, "accn": accn, "frame": name,
                     "_rank": concepts.index(name)})
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    # the first concept of the list wins where a year has both
    d = pd.DataFrame(rows).sort_values("_rank").drop_duplicates(["start", "end", "unit"])   # MXN and its USD translation
    return d.drop(columns="_rank").reindex(columns=COLUMNS)


def concession() -> pd.DataFrame:
    cfg = pd.read_csv(CONFIG_DIR / "concession_capex.csv")
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate"])
    f = f[f["form"].isin(["20-F", "20-F/A", "40-F", "10-K"]) & f["cik"].isin(cfg["cik"])]
    f = f.sort_values("filingDate").groupby("cik").tail(ANNUAL_REPORTS)
    names = cfg.groupby("cik")["concept"].apply(list)

    def one(r):
        try:
            url = instance_url(r.cik, r.accessionNumber)
            if url is None:
                return None
            resp = client().get(url)
            resp.raise_for_status()
            return parse_concession(resp.content, names[r.cik], r.cik, r.accessionNumber, r.form, r.filingDate)
        except Exception as e:   # noqa: BLE001
            log.warning("concession %s %s: %s", r.cik, r.accessionNumber, e)
            return None

    with ThreadPoolExecutor(4) as pool:
        got = [d for d in pool.map(one, f.itertuples()) if d is not None and len(d)]
    out = pd.concat(got, ignore_index=True) if got else pd.DataFrame(columns=COLUMNS)
    log.info("Concession investments: %d of %d companies, %d facts", out["cik"].nunique(), len(names), len(out))
    return out


def finance_income() -> pd.DataFrame:
    from .fundamentals import line_items
    li = line_items()
    li = li[li["item"] == "finance_income"]
    concepts = li.groupby("taxonomy")["concept"].apply(set).to_dict()
    fl = store.load_table("fundamentals_latest", columns=["cik", "period_end", "ttm_operating_income",
                                                          "ttm_pretax_income"])
    last = fl.sort_values("period_end").groupby("cik").tail(1)
    ciks = last.loc[last["ttm_operating_income"].isna() & last["ttm_pretax_income"].notna(), "cik"].astype(int)

    def one(cik):
        try:
            r = client().get(FACTS_URL.format(cik=cik))
            return parse_company_facts(r.json(), concepts) if r.status_code == 200 else None
        except Exception as e:   # noqa: BLE001
            log.warning("finance income %s: %s", cik, e)
            return None

    with ThreadPoolExecutor(6) as pool:
        got = [d for d in pool.map(one, ciks) if d is not None and len(d)]
    # filings companyfacts leaves out (sec_facts_instances) were read before
    # this item existed: read them again for it (Cemig's 2025 20-F)
    if store.has_table("sec_facts_instances"):
        i = store.load_table("sec_facts_instances", columns=["cik", "accn", "form", "filed"])
        i = i[i["cik"].isin(ciks)].drop_duplicates("accn")
        names = set().union(*concepts.values())

        def again(r):
            try:
                url = instance_url(r.cik, r.accn)
                d = parse_instance(client().get(url).content, r.cik, r.accn, r.form, r.filed) if url else None
                return None if d is None else d[d["concept"].isin(names)]
            except Exception as e:   # noqa: BLE001
                log.warning("finance income %s %s: %s", r.cik, r.accn, e)
                return None

        with ThreadPoolExecutor(4) as pool:
            got += [d for d in pool.map(again, i.itertuples()) if d is not None and len(d)]
    out = pd.concat(got, ignore_index=True) if got else pd.DataFrame(columns=COLUMNS)
    log.info("Finance income: %d companies without operating income, found for %d", len(ciks), out["cik"].nunique())
    return out


def collect() -> None:
    out = pd.concat([concession(), finance_income()], ignore_index=True)
    if store.has_table("sec_facts_extra"):   # a failed download keeps the earlier numbers
        old = store.load_table("sec_facts_extra")
        out = pd.concat([out, old], ignore_index=True)
        for c in ("start", "end", "filed"):
            out[c] = pd.to_datetime(out[c])
        out = out.drop_duplicates(["cik", "concept", "start", "end", "unit", "accn"])
    for c in ("start", "end", "filed"):
        out[c] = pd.to_datetime(out[c])
    for c in ("fy", "fp", "frame"):
        out[c] = out[c].astype(object).where(out[c].notna(), None).map(lambda x: None if x is None else str(x))
    store.save_table(out.astype({"cik": "int64", "val": "float64"}), "sec_facts_extra")
