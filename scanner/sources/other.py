"""FINRA short interest, FDIC bank data, ClinicalTrials.gov studies."""
from __future__ import annotations

import logging
import re

import pandas as pd

from ..http import client
from ..settings import settings
from .. import store

log = logging.getLogger(__name__)

FINRA_URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
FDIC_URL = "https://api.fdic.gov/banks/financials"
CT_URL = "https://clinicaltrials.gov/api/v2/studies"


# ---------------------------------------------------------------- FINRA

def collect_short_interest(symbols: set[str]) -> None:
    """Short interest is published twice a month. Paged 5,000 rows at a time."""
    since = pd.Timestamp(settings()["finra"]["short_interest_since"])
    months = pd.date_range(since, pd.Timestamp.today(), freq="MS")
    frames = []
    for start in months:
        end = start + pd.offsets.MonthEnd(0)
        offset = 0
        while True:
            body = {"limit": 5000, "offset": offset, "compareFilters": [
                {"compareType": "GTE", "fieldName": "settlementDate", "fieldValue": str(start.date())},
                {"compareType": "LTE", "fieldName": "settlementDate", "fieldValue": str(end.date())}]}
            resp = client().post(FINRA_URL, json=body, headers={"Accept": "application/json"})
            rows = resp.json() if resp.text.strip() else []
            if not rows:
                break
            df = pd.DataFrame(rows)
            frames.append(df[df["symbolCode"].isin(symbols)])
            total = int(resp.headers.get("record-total", 0))
            offset += 5000
            if offset >= total:
                break
        log.info("FINRA short interest: %s done", start.strftime("%Y-%m"))
    df = pd.concat(frames, ignore_index=True)
    keep = ["settlementDate", "symbolCode", "issueName", "currentShortPositionQuantity",
            "previousShortPositionQuantity", "averageDailyVolumeQuantity",
            "daysToCoverQuantity", "changePercent", "marketClassCode"]
    df = df[keep]
    df["settlementDate"] = pd.to_datetime(df["settlementDate"])
    store.save_table(df, "finra_short_interest")


# ---------------------------------------------------------------- FDIC

def collect_fdic() -> None:
    """Quarterly regulatory data for every US bank (call reports):
    net interest margin, efficiency, bad loans, capital ratios."""
    cfg = settings()["fdic"]
    quarters = pd.date_range(cfg["since"], pd.Timestamp.today(), freq="QE")
    fields = ",".join(cfg["fields"])
    frames = []
    for q in quarters:
        params = {"filters": f"REPDTE:{q:%Y%m%d}", "fields": fields, "limit": 10000}
        data = client().get(FDIC_URL, params=params).json()
        rows = [d["data"] for d in data.get("data", [])]
        if rows:
            frames.append(pd.DataFrame(rows))
    df = pd.concat(frames, ignore_index=True)
    df["REPDTE"] = pd.to_datetime(df["REPDTE"], format="%Y%m%d")
    df.columns = [c.lower() for c in df.columns]
    store.save_table(df, "fdic_financials")
    log.info("FDIC: %d bank-quarters", len(df))


# ---------------------------------------------------------------- ClinicalTrials.gov

SUFFIXES = r"\b(inc|incorporated|corp|corporation|co|company|ltd|plc|llc|holdings?|group|sa|nv|ag|the)\b\.?"


def sponsor_query(company_name: str) -> str:
    name = re.sub(SUFFIXES, "", company_name.lower())
    return " ".join(re.sub(r"[^a-z0-9 &-]", " ", name).split()).strip(" &-")


def company_trials(company_name: str) -> pd.DataFrame:
    query = sponsor_query(company_name)
    fields = ("NCTId,BriefTitle,Phase,OverallStatus,LeadSponsorName,StartDate,"
              "PrimaryCompletionDate,CompletionDate,Condition,EnrollmentCount,LastUpdatePostDate")
    rows, token = [], None
    while True:
        params = {"query.spons": query, "fields": fields, "pageSize": 1000}
        if token:
            params["pageToken"] = token
        data = client().get(CT_URL, params=params).json()
        for s in data.get("studies", []):
            p = s.get("protocolSection", {})
            sponsor = p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", "")
            if query.split()[0] not in sponsor.lower():
                continue  # keep only trials the company leads
            status = p.get("statusModule", {})
            rows.append({
                "nct_id": p.get("identificationModule", {}).get("nctId"),
                "title": p.get("identificationModule", {}).get("briefTitle"),
                "phases": ",".join(p.get("designModule", {}).get("phases", []) or []),
                "status": status.get("overallStatus"),
                "start": (status.get("startDateStruct") or {}).get("date"),
                "primary_completion": (status.get("primaryCompletionDateStruct") or {}).get("date"),
                "conditions": ",".join(p.get("conditionsModule", {}).get("conditions", []) or []),
                "enrollment": (p.get("designModule", {}).get("enrollmentInfo") or {}).get("count"),
                "sponsor": sponsor,
            })
        token = data.get("nextPageToken")
        if not token:
            break
    return pd.DataFrame(rows)


def collect_clinical_trials(companies: pd.DataFrame) -> None:
    """companies: DataFrame with cik, ticker, name (health care universe)."""
    frames = []
    for row in companies.itertuples():
        try:
            df = company_trials(row.name)
            if not df.empty:
                frames.append(df.assign(cik=row.cik, ticker=row.ticker))
        except Exception as e:
            log.error("ClinicalTrials %s failed: %s", row.ticker, e)
    if frames:
        df = pd.concat(frames, ignore_index=True)
        df["enrollment"] = pd.to_numeric(df["enrollment"], errors="coerce")
        store.save_table(df, "clinical_trials")
        log.info("ClinicalTrials: %d trials for %d companies", len(df), df["cik"].nunique())
