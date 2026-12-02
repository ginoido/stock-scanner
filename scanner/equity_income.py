"""Is the income from equity-method investees INSIDE operating income?

The bridge adds investees at book value (docs/valuation_method.md step
5). If their share of profit is already inside the operating income the
DCF values, they would count twice (e.g. Worthington's WAVE joint venture).
The filing's XBRL calculation linkbase (*_cal.xml) says where the line
sits: if an equity-income concept is a descendant of OperatingIncomeLoss,
it is inside. Free (SEC), one annual report per company, cached.

    python -m scanner equity-income        # -> table equity_income_position
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET

import pandas as pd

from . import store
from .http import client

log = logging.getLogger(__name__)

EQUITY_INCOME = ("IncomeLossFromEquityMethodInvestments",
                 "IncomeLossFromEquityMethodInvestmentsNetOfDividendsOrDistributions",
                 "IncomeLossFromEquityMethodInvestmentsNetOfTax",
                 "EquityMethodInvestmentIncomeLoss")
OPERATING = "OperatingIncomeLoss"


def _concept(href: str) -> str:
    # "...#us-gaap_OperatingIncomeLoss" or "..._OperatingIncomeLoss_abc123"
    frag = href.split("#")[-1]
    frag = re.sub(r"^[a-z\-]+_", "", frag)
    return re.sub(r"_[0-9a-f]{20,}$", "", frag)


def position(cik: int, accession: str) -> str:
    """'inside', 'outside' (in the calculation but not under operating
    income), 'not_in_calc', or 'no_linkbase'."""
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"
    idx = client().get(base + "index.json")
    if idx.status_code != 200:
        return "no_linkbase"
    names = [i["name"] for i in idx.json().get("directory", {}).get("item", [])]
    # newer filings embed the linkbases in the schema (.xsd)
    cal = next((n for n in names if n.lower().endswith("_cal.xml")), None) \
        or next((n for n in names if n.lower().endswith(".xsd")), None)
    if not cal:
        return "no_linkbase"
    root = ET.fromstring(client().get(base + cal).content)
    if not any(True for _ in root.iter("{http://www.xbrl.org/2003/linkbase}calculationLink")):
        return "no_linkbase"
    ns = {"link": "http://www.xbrl.org/2003/linkbase", "xlink": "http://www.w3.org/1999/xlink"}
    X = "{http://www.w3.org/1999/xlink}"
    found_any = False
    for link in root.iter("{http://www.xbrl.org/2003/linkbase}calculationLink"):
        loc = {l.get(X + "label"): _concept(l.get(X + "href", ""))
               for l in link.iter("{http://www.xbrl.org/2003/linkbase}loc")}
        children: dict[str, set[str]] = {}
        for arc in link.iter("{http://www.xbrl.org/2003/linkbase}calculationArc"):
            p, c = loc.get(arc.get(X + "from")), loc.get(arc.get(X + "to"))
            if p and c:
                children.setdefault(p, set()).add(c)
        concepts = set(children) | {c for v in children.values() for c in v}
        if not any(e in concepts for e in EQUITY_INCOME):
            continue
        found_any = True
        # descendants of operating income
        stack, seen = [OPERATING], set()
        while stack:
            n = stack.pop()
            for c in children.get(n, ()):
                if c not in seen:
                    seen.add(c)
                    stack.append(c)
        if any(e in seen for e in EQUITY_INCOME):
            return "inside"
    return "outside" if found_any else "not_in_calc"


def collect() -> pd.DataFrame:
    v = store.load_table("valuation_latest", columns=["cik", "ticker", "equity_method_investments_c"])
    v = v[v["equity_method_investments_c"] > 0]
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate"])
    f = f[f["form"].isin(["10-K", "20-F", "40-F"])].sort_values("filingDate").groupby("cik").tail(1)
    d = v.merge(f, on="cik")
    old = store.load_table("equity_income_position") if store.has_table("equity_income_position") else None
    done = {} if old is None else dict(zip(old["accessionNumber"], old["position"]))
    rows = []
    for i, r in enumerate(d.itertuples(), 1):
        pos = done.get(r.accessionNumber)
        if pos is None:
            try:
                pos = position(r.cik, r.accessionNumber)
            except Exception as e:
                log.warning("%s: %s", r.ticker, e)
                pos = "error"
        rows.append({"cik": r.cik, "ticker": r.ticker, "accessionNumber": r.accessionNumber, "position": pos})
        if i % 100 == 0:
            log.info("equity income position: %d / %d", i, len(d))
    out = pd.DataFrame(rows)
    store.save_table(out, "equity_income_position")
    log.info("equity income position: %s", out["position"].value_counts().to_dict())
    return out
