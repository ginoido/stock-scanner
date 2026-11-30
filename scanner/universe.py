"""Builds the list of stocks to analyze.

Rules (config/settings.yaml -> universe):
  * listed on Nasdaq / NYSE / CBOE, common shares only (no ETFs, warrants,
    units, rights, preferreds, notes)
  * an operating company (SPACs, funds and trusts excluded by SIC code)
  * market cap above the minimum and average daily dollar volume above the minimum

The same rules are applied on past dates in stage 3, so backtests only
see stocks that qualified at the time.
"""
from __future__ import annotations

import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .http import client
from .sectors import classify
from .settings import settings
from .sources import sec, yahoo
from . import store

log = logging.getLogger(__name__)

NASDAQ_LISTED = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_LISTED = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"
NOT_COMMON = re.compile(
    r"warrant|(?<!common )\bunits?\b|\bright(s)?\b|preferred|\bnotes?\b|debenture|\bpfd\b|%|"
    r"depositary shares? (each )?representing a fractional|trust preferred|"
    r"subordinated|\betn\b|exchange traded|\bfund\b",
    re.IGNORECASE)


def normalize_symbol(sym: str) -> str:
    return re.sub(r"[.\s/$]", "-", str(sym).strip().upper())


def listed_common_stocks() -> pd.DataFrame:
    """Exchange symbol directories: drops ETFs, test issues and non-common securities."""
    nas = pd.read_csv(io.StringIO(client().get(NASDAQ_LISTED).text), sep="|", dtype=str)
    oth = pd.read_csv(io.StringIO(client().get(OTHER_LISTED).text), sep="|", dtype=str)
    nas = nas.rename(columns={"Symbol": "symbol", "Security Name": "security_name"})
    oth = oth.rename(columns={"ACT Symbol": "symbol", "Security Name": "security_name"})
    df = pd.concat([nas[["symbol", "security_name", "ETF", "Test Issue"]],
                    oth[["symbol", "security_name", "ETF", "Test Issue"]]], ignore_index=True)
    df = df.dropna(subset=["symbol"])
    df = df[(df["ETF"] == "N") & (df["Test Issue"] == "N")]
    df = df[~df["security_name"].fillna("").str.contains(NOT_COMMON)]
    df["ticker"] = df["symbol"].map(normalize_symbol)
    df["is_adr"] = df["security_name"].str.contains(r"American Depositary|\bADSs?\b|\bADRs?\b",
                                                  case=False, regex=True)
    return df[["ticker", "security_name", "is_adr"]].drop_duplicates("ticker")


def latest_shares_outstanding(quarters_back: int = 6) -> pd.DataFrame:
    today = pd.Timestamp.today()
    periods = []
    q = today.to_period("Q")
    for i in range(quarters_back):
        p = q - i
        periods.append(f"CY{p.year}Q{p.quarter}I")
    frames = [sec.shares_outstanding_frame(p) for p in periods]
    df = pd.concat(frames, ignore_index=True)
    df["end"] = pd.to_datetime(df["end"])
    df = df.sort_values("end").drop_duplicates("cik", keep="last")
    return df.rename(columns={"val": "shares_outstanding", "end": "shares_as_of"})


def missing_sic_code(row) -> str:
    """Some filers have no SIC code. Work out what they are from their filings:
    closed-end funds (N-CSR reports) are excluded, banks that report only to
    the FDIC are banks, and the rest that file 10-Ks are BDCs (credit funds)."""
    sic = row.sic if isinstance(row.sic, str) else ""
    # A fund is a fund whatever SIC code it carries (some use 9999 etc.)
    if getattr(row, "files_fund_reports", False) and not getattr(row, "files_10k", False):
        return "FUND"
    if sic and sic != "0000":
        return sic
    if re.search(r"\bbank\b|bancorp|bancshares", str(row.name), re.IGNORECASE):
        return "6022"
    if getattr(row, "files_10k", False):
        return "BDC"
    return ""


def apply_filters(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Pure filtering step (unit tested)."""
    out = df[df["exchange"].isin(cfg["exchanges"])]
    out = out[~out["sic"].isin(cfg["excluded_sic"] + ["FUND"])]
    out = out[out["market_cap"] >= cfg["min_market_cap_usd"]]
    out = out[out["avg_dollar_volume"] >= cfg["min_avg_dollar_volume_usd"]]
    # one row per company: keep its most traded share class
    out = out.sort_values("avg_dollar_volume", ascending=False)
    classes = out.groupby("cik")["ticker"].apply(lambda s: ",".join(s)).rename("all_tickers")
    out = out.drop_duplicates("cik").merge(classes, on="cik")
    return out.sort_values("market_cap", ascending=False).reset_index(drop=True)


def build_universe() -> pd.DataFrame:
    cfg = settings()["universe"]

    sec_list = sec.company_tickers()
    sec_list = sec_list[sec_list["exchange"].isin(cfg["exchanges"])]
    common = listed_common_stocks()
    cand = sec_list.merge(common, on="ticker", how="inner")
    log.info("Candidates after listing filters: %d", len(cand))

    shares = latest_shares_outstanding()
    cand = cand.merge(shares[["cik", "shares_outstanding", "shares_as_of"]], on="cik", how="left")

    prices = yahoo.download_prices(cand["ticker"].tolist(), period="6mo")
    window = cfg["dollar_volume_window_days"]
    prices = prices.sort_values("date")
    prices["dollar_volume"] = prices["close"] * prices["volume"]
    recent = prices.groupby("ticker").tail(window)
    stats = recent.groupby("ticker").agg(price=("close", "last"),
                                         avg_dollar_volume=("dollar_volume", "mean"),
                                         price_date=("date", "last")).reset_index()
    cand = cand.merge(stats, on="ticker", how="inner")
    cand["market_cap"] = cand["price"] * cand["shares_outstanding"]
    cand["market_cap_source"] = "sec_shares_x_price"

    # Companies with several share classes (Alphabet, Meta, Berkshire, Visa)
    # report shares per class, so SEC gives no single total, or only one class.
    # Use Yahoo's market cap for them (liquid ones only, to limit requests).
    multi = cand["cik"].duplicated(keep=False)
    need = (cand["shares_outstanding"].isna() | multi) & \
           (cand["avg_dollar_volume"] >= cfg["min_avg_dollar_volume_usd"])
    if need.any():
        caps = yahoo.market_caps(cand.loc[need, "ticker"].tolist())
        cand.loc[need, "market_cap"] = cand.loc[need, "ticker"].map(caps)
        cand.loc[need, "market_cap_source"] = "yahoo"

    # Pre-filter on size before fetching SEC profiles (saves requests)
    pre = cand[(cand["market_cap"] >= cfg["min_market_cap_usd"]) &
               (cand["avg_dollar_volume"] >= cfg["min_avg_dollar_volume_usd"])]
    ciks = sorted(pre["cik"].unique())
    with ThreadPoolExecutor(6) as pool:
        profiles = list(pool.map(lambda c: sec.company_profile(sec.submissions(c)), ciks))
    prof = pd.DataFrame(profiles)[["cik", "sic", "sic_description", "entity_type",
                                   "filer_category", "fiscal_year_end", "foreign_filer",
                                   "files_10k", "files_fund_reports"]]
    cand = cand.merge(prof, on="cik", how="inner")
    # Foreign companies / ADRs: SEC share counts are home-market ordinary
    # shares, not US depositary shares, so the cap above can be far off.
    # Use Yahoo's figure for them.
    adr = cand["is_adr"].fillna(False) | cand["foreign_filer"].fillna(False)
    if adr.any():
        caps = yahoo.market_caps(cand.loc[adr, "ticker"].tolist())
        cand.loc[adr, "market_cap"] = cand.loc[adr, "ticker"].map(caps)
        cand.loc[adr, "market_cap_source"] = "yahoo"

    cand["sic"] = [missing_sic_code(r) for r in cand.itertuples()]
    cls = cand["sic"].map(classify)
    cand["sector"] = [c.sector for c in cls]
    cand["sub_industry"] = [c.sub_industry for c in cls]

    universe = apply_filters(cand, cfg)
    universe["as_of"] = pd.Timestamp.today().normalize()
    store.save_table(universe, "universe")
    store.save_table(prices, "prices_recent")
    log.info("Universe: %d companies", len(universe))
    return universe
