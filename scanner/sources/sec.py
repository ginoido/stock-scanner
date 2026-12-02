"""SEC EDGAR: company list, filings, XBRL financial facts, insider and 13F data sets.

All numbers keep the date they were *filed*, so later stages can rebuild
exactly what was known on any past date (no look-ahead).
"""
from __future__ import annotations

import io
import logging
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from ..http import client
from ..settings import sec_concepts, settings
from .. import store

log = logging.getLogger(__name__)

TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
FRAMES_URL = "https://data.sec.gov/api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json"
INSIDER_PAGE = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
THIRTEENF_PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"


# ---------------------------------------------------------------- companies

def company_tickers() -> pd.DataFrame:
    data = client().get(TICKERS_URL).json()
    df = pd.DataFrame(data["data"], columns=data["fields"])
    df["ticker"] = df["ticker"].str.upper()
    return df


def submissions(cik: int, max_age_hours: float = 20) -> dict:
    """Company profile + filings index, cached on disk for a day."""
    import json
    import time
    path = store.raw_path("sec", "submissions", f"CIK{cik:010d}.json")
    if path.exists() and time.time() - path.stat().st_mtime < max_age_hours * 3600:
        return json.loads(path.read_text(encoding="utf-8"))
    data = client().get(SUBMISSIONS_URL.format(cik=cik)).json()
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def company_profile(sub: dict) -> dict:
    return {
        "cik": int(sub["cik"]),
        "name": sub.get("name"),
        "sic": sub.get("sic"),
        "sic_description": sub.get("sicDescription"),
        "entity_type": sub.get("entityType"),
        "filer_category": sub.get("category"),
        "fiscal_year_end": sub.get("fiscalYearEnd"),
        "state_of_incorporation": sub.get("stateOfIncorporation"),
        "tickers": ",".join(sub.get("tickers") or []),
        "exchanges": ",".join(e or "" for e in (sub.get("exchanges") or [])),
        # Foreign private issuers file 20-F / 40-F annual reports
        "foreign_filer": bool(_forms(sub) & {"20-F", "20-F/A", "40-F", "40-F/A"}),
        "files_10k": bool(_forms(sub) & {"10-K", "10-K/A", "10-KT"}),
        # Closed-end funds file shareholder reports (N-CSR), not 10-Ks
        "files_fund_reports": bool(_forms(sub) & {"N-CSR", "N-CSRS", "NPORT-P", "N-2"}),
    }


def _forms(sub: dict) -> set[str]:
    return set(sub["filings"]["recent"].get("form", []))


def filings_table(sub: dict) -> pd.DataFrame:
    """Recent filings list (the API returns the latest ~1000 inline;
    older pages are listed in filings.files and fetched too)."""
    frames = [pd.DataFrame(sub["filings"]["recent"])]
    for extra in sub["filings"].get("files", []):
        url = "https://data.sec.gov/submissions/" + extra["name"]
        frames.append(pd.DataFrame(client().get(url).json()))
    df = pd.concat(frames, ignore_index=True)
    df.insert(0, "cik", int(sub["cik"]))
    keep = ["cik", "accessionNumber", "form", "filingDate", "reportDate",
            "acceptanceDateTime", "items", "primaryDocument", "isXBRL"]
    return df[[c for c in keep if c in df.columns]]


# ---------------------------------------------------------------- XBRL facts

def shares_outstanding_frame(period: str) -> pd.DataFrame:
    """One shares-outstanding value per company for a period, e.g. CY2026Q2I."""
    url = FRAMES_URL.format(taxonomy="dei", tag="EntityCommonStockSharesOutstanding",
                            unit="shares", period=period)
    resp = client().get(url)
    if resp.status_code != 200:
        return pd.DataFrame(columns=["cik", "end", "val"])
    return pd.DataFrame(resp.json()["data"])[["cik", "end", "val", "accn"]]


def parse_company_facts(facts: dict, concepts: dict[str, set[str]] | None = None,
                        forms: set[str] | None = None) -> pd.DataFrame:
    """Flattens the companyfacts JSON into one row per reported number."""
    concepts = concepts or sec_concepts()
    forms = forms or set(settings()["sec"]["forms"])
    cik = int(facts.get("cik", 0))
    rows = []
    for taxonomy, tags in (facts.get("facts") or {}).items():
        wanted = concepts.get(taxonomy)
        if not wanted:
            continue
        for tag, body in tags.items():
            if tag not in wanted:
                continue
            for unit, points in body.get("units", {}).items():
                for p in points:
                    if p.get("form") not in forms:
                        continue
                    rows.append((cik, taxonomy, tag, unit, p.get("val"), p.get("start"),
                                 p.get("end"), p.get("fy"), p.get("fp"), p.get("form"),
                                 p.get("filed"), p.get("accn"), p.get("frame")))
    df = pd.DataFrame(rows, columns=["cik", "taxonomy", "concept", "unit", "val", "start",
                                     "end", "fy", "fp", "form", "filed", "accn", "frame"])
    for col in ("start", "end", "filed"):
        df[col] = pd.to_datetime(df[col], errors="coerce")
    df["val"] = pd.to_numeric(df["val"], errors="coerce")
    return df


def company_facts(cik: int) -> pd.DataFrame:
    resp = client().get(FACTS_URL.format(cik=cik))
    if resp.status_code == 404:  # company files no XBRL
        return parse_company_facts({"cik": cik, "facts": {}})
    return parse_company_facts(resp.json())


def collect_companies(ciks: list[int], workers: int = 6, suffix: str = "") -> None:
    """Profiles, filings lists and XBRL facts for each company. Facts are
    written to disk as they come (a temporary file, swapped in at the end):
    holding ~15M rows in memory and concatenating them got the process
    killed once 6-K facts were added."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    profiles, filings = [], []
    # suffix: the backtest keeps companies outside today's list apart ("_bt")
    tmp = store.table_path("sec_facts" + suffix).with_suffix(".tmp.parquet")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    schema = pa.schema([("cik", pa.int64()), ("taxonomy", pa.string()), ("concept", pa.string()),
                        ("unit", pa.string()), ("val", pa.float64()), ("start", pa.timestamp("us")),
                        ("end", pa.timestamp("us")), ("fy", pa.float64()), ("fp", pa.string()),
                        ("form", pa.string()), ("filed", pa.timestamp("us")), ("accn", pa.string()),
                        ("frame", pa.string())])
    writer = pq.ParquetWriter(tmp, schema)

    def one(cik: int):
        sub = submissions(cik)
        return company_profile(sub), filings_table(sub), company_facts(cik)

    try:
        with ThreadPoolExecutor(workers) as pool:
            futures = {pool.submit(one, cik): cik for cik in ciks}
            for i, fut in enumerate(as_completed(futures), 1):
                cik = futures[fut]
                try:
                    p, fl, fa = fut.result()
                    profiles.append(p)
                    filings.append(fl)
                    if len(fa):
                        fa = fa.astype({"fy": "float64"})
                        for c in ("start", "end", "filed"):
                            fa[c] = pd.to_datetime(fa[c]).astype("datetime64[us]")
                        writer.write_table(pa.Table.from_pandas(fa[schema.names], schema=schema,
                                                                preserve_index=False))
                except Exception as e:  # keep going, report at the end
                    log.error("CIK %s failed: %s", cik, e)
                if i % 100 == 0:
                    log.info("SEC companies: %d / %d", i, len(ciks))
    finally:
        writer.close()

    store.save_table(pd.DataFrame(profiles), "sec_profiles" + suffix)
    store.save_table(pd.concat(filings, ignore_index=True), "sec_filings" + suffix)
    tmp.replace(store.table_path("sec_facts" + suffix))
    log.info("Saved SEC data for %d of %d companies", len(profiles), len(ciks))


# ---------------------------------------------------------------- successor companies

CIK_LOOKUP_URL = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"
SUCCESSION_FORMS = {"8-K12B", "8-K12B/A", "8-K12G3", "8-K12G3/A"}
NAME_NOISE = r"\b(holdings?|hldgs|group|corp(oration)?|inc(orporated)?|co(mpany)?|ltd|limited|plc|" \
             r"llc|lp|l\.p\.|n\.?v|s\.?a|ag|se|new|the|de|md|/\w+/?)\b"


def clean_name(name: str) -> str:
    import re
    name = re.sub(r"/[A-Z]{2}/?$", "", str(name).upper())
    name = re.sub(NAME_NOISE, " ", name.lower())
    # spaces removed so "ExxonMobil" matches "Exxon Mobil"
    return re.sub(r"[^a-z0-9]", "", name)


def find_predecessors(universe: pd.DataFrame, filings: pd.DataFrame,
                      fundamentals: pd.DataFrame) -> pd.DataFrame:
    """A company that became the new parent of an existing one (a holding
    company reorganization, re-domiciling) files an 8-K12B/8-K12G3 and gets a
    new CIK with little history. The old CIK, with the same name, holds the
    history. Returns (successor_cik, predecessor_cik, predecessor_name)."""
    succ = set(filings.loc[filings["form"].isin(SUCCESSION_FORMS), "cik"])
    hist = fundamentals.groupby("cik")["period_end"].count()
    short = universe[universe["cik"].isin(succ) & (universe["cik"].map(hist).fillna(0) < 12)]
    if short.empty:
        return pd.DataFrame(columns=["successor_cik", "predecessor_cik", "predecessor_name"])
    path = store.raw_path("sec", "cik-lookup-data.txt")
    if not path.exists():
        path.write_bytes(client().get(CIK_LOOKUP_URL).content)
    rows = []
    for line in path.read_text(encoding="latin-1").splitlines():
        parts = line.rsplit(":", 2)
        if len(parts) == 3 and parts[1].isdigit():
            rows.append((parts[0], int(parts[1])))
    lookup = pd.DataFrame(rows, columns=["entity", "cik"])
    lookup["key"] = lookup["entity"].map(clean_name)
    out = []
    for r in short.itertuples():
        key = clean_name(r.name)
        cands = lookup[(lookup["key"] == key) & (lookup["cik"] != r.cik)]["cik"].unique()
        for c in cands:
            try:
                sub = submissions(int(c))
            except Exception:
                continue
            forms = sub["filings"]["recent"]
            annual = [d for f, d in zip(forms["form"], forms["filingDate"])
                      if f in ("10-K", "20-F", "40-F")]
            if annual and max(annual) >= str(pd.Timestamp.today().year - 3):
                out.append({"successor_cik": int(r.cik), "predecessor_cik": int(c),
                            "predecessor_name": sub.get("name"), "ticker": r.ticker})
                break
    df = pd.DataFrame(out)
    log.info("Predecessors found for %d of %d successor companies", len(df), len(short))
    return df


def collect_predecessor_facts() -> None:
    """Facts of predecessor CIKs, stored under the successor's CIK."""
    preds = find_predecessors(store.load_table("universe"), store.load_table("sec_filings"),
                              store.load_table("fundamentals_latest"))
    store.save_table(preds, "sec_predecessors")
    frames = []
    for r in preds.itertuples():
        f = company_facts(r.predecessor_cik)
        frames.append(f.assign(cik=r.successor_cik))
    if frames:
        store.save_table(pd.concat(frames, ignore_index=True), "sec_facts_predecessors")


# ---------------------------------------------------------------- bulk data sets

def _dataset_links(page_url: str, marker: str) -> list[str]:
    import re
    html = client().get(page_url).text
    links = re.findall(r'href="([^"]*' + marker + r'[^"]*\.zip)"', html)
    return ["https://www.sec.gov" + l if l.startswith("/") else l for l in dict.fromkeys(links)]


def _quarter_key(link: str) -> str:
    import re
    m = re.search(r"(\d{4}q[1-4])", link)
    return m.group(1) if m else ""


def collect_insider_transactions(issuer_ciks: set[int]) -> None:
    """Form 3/4/5 data sets (quarterly, since 2006). Keeps open-market
    buys (P) and sells (S) plus other non-derivative transactions."""
    since = settings()["sec"]["insider_since"]
    links = [l for l in _dataset_links(INSIDER_PAGE, "form345") if _quarter_key(l) >= since]
    frames = []
    for link in sorted(links, key=_quarter_key):
        z = zipfile.ZipFile(io.BytesIO(client().get(link).content))
        names = {n.split("/")[-1].upper(): n for n in z.namelist()}
        read = lambda n: pd.read_csv(z.open(names[n]), sep="\t", dtype=str,
                                     on_bad_lines="skip", low_memory=False)
        sub = read("SUBMISSION.TSV")[["ACCESSION_NUMBER", "FILING_DATE", "PERIOD_OF_REPORT",
                                      "ISSUERCIK", "ISSUERTRADINGSYMBOL", "DOCUMENT_TYPE"]]
        sub = sub[pd.to_numeric(sub["ISSUERCIK"], errors="coerce").isin(issuer_ciks)]
        owner = read("REPORTINGOWNER.TSV")[["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME",
                                            "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"]]
        trans = read("NONDERIV_TRANS.TSV")[["ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE",
                                            "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                                            "TRANS_ACQUIRED_DISP_CD",
                                            "SHRS_OWND_FOLWNG_TRANS", "DIRECT_INDIRECT_OWNERSHIP"]]
        owner = owner.drop_duplicates("ACCESSION_NUMBER")
        df = trans.merge(sub, on="ACCESSION_NUMBER").merge(owner, on="ACCESSION_NUMBER", how="left")
        frames.append(df)
        log.info("Insider %s: %d rows", _quarter_key(link), len(df))
    df = pd.concat(frames, ignore_index=True)
    df.columns = [c.lower() for c in df.columns]
    for c in ("trans_shares", "trans_pricepershare", "shrs_ownd_folwng_trans", "issuercik"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("trans_date", "filing_date", "period_of_report"):
        df[c] = pd.to_datetime(df[c], format="mixed", errors="coerce")
    store.save_table(df, "sec_insider_transactions")


def collect_13f(periods: int | None = None) -> None:
    """Institutional holdings (13F) for the latest N data sets, aggregated
    per security (CUSIP): total value, shares and number of holders."""
    periods = periods or settings()["sec"]["thirteenf_periods"]
    links = _dataset_links(THIRTEENF_PAGE, "form13f")[:periods]
    frames = []
    for link in links:
        z = zipfile.ZipFile(io.BytesIO(client().get(link).content))
        names = {n.split("/")[-1].upper(): n for n in z.namelist()}
        info = pd.read_csv(z.open(names["INFOTABLE.TSV"]), sep="\t", dtype=str,
                           usecols=["ACCESSION_NUMBER", "NAMEOFISSUER", "CUSIP", "VALUE",
                                    "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL"])
        sub = pd.read_csv(z.open(names["SUBMISSION.TSV"]), sep="\t", dtype=str,
                          usecols=["ACCESSION_NUMBER", "FILING_DATE", "PERIODOFREPORT", "CIK"])
        info = info[info["PUTCALL"].isna() & (info["SSHPRNAMTTYPE"] == "SH")]
        df = info.merge(sub, on="ACCESSION_NUMBER")
        df["VALUE"] = pd.to_numeric(df["VALUE"], errors="coerce")
        df["SSHPRNAMT"] = pd.to_numeric(df["SSHPRNAMT"], errors="coerce")
        agg = (df.groupby(["PERIODOFREPORT", "CUSIP"])
                 .agg(issuer=("NAMEOFISSUER", "first"), value=("VALUE", "sum"),
                      shares=("SSHPRNAMT", "sum"), holders=("CIK", "nunique"))
                 .reset_index())
        frames.append(agg)
        log.info("13F %s: %d securities", link.split("/")[-1], len(agg))
    df = pd.concat(frames, ignore_index=True)
    df.columns = [c.lower() for c in df.columns]
    df["periodofreport"] = pd.to_datetime(df["periodofreport"], format="mixed", errors="coerce")
    store.save_table(df, "sec_13f_holdings")
