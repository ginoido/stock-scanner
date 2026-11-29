"""Yahoo Finance (unofficial, via yfinance): prices, analyst data,
earnings dates, options and news. Yahoo can throttle or change without
notice, so every call is wrapped and failures are logged, not fatal.
EODHD will be the backup price source from stage 3."""
from __future__ import annotations

import logging
import time

import pandas as pd
import yfinance as yf

from ..settings import settings
from .. import store

log = logging.getLogger(__name__)


def yahoo_symbol(ticker: str) -> str:
    """SEC writes class shares as BRK-B; Yahoo uses the same dash form."""
    return ticker.replace(".", "-").upper()


def download_prices(tickers: list[str], period: str = "3mo",
                    chunk_size: int | None = None) -> pd.DataFrame:
    """Daily OHLCV (split/dividend adjusted close kept separately)."""
    chunk_size = chunk_size or settings()["prices"]["chunk_size"]
    frames = []
    for i in range(0, len(tickers), chunk_size):
        chunk = [yahoo_symbol(t) for t in tickers[i:i + chunk_size]]
        for attempt in range(3):
            try:
                raw = yf.download(chunk, period=period, interval="1d", auto_adjust=False,
                                  actions=True, group_by="ticker", threads=True,
                                  progress=False)
                break
            except Exception as e:
                log.warning("Price chunk failed (%s), retrying", e)
                time.sleep(5 * (attempt + 1))
        else:
            continue
        if raw.empty:
            continue
        long = raw.stack(level=0, future_stack=True).reset_index()
        long = long.rename(columns={"level_1": "ticker", "Ticker": "ticker"})
        frames.append(long)
        log.info("Prices: %d / %d tickers", min(i + chunk_size, len(tickers)), len(tickers))
        time.sleep(1)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    df.columns = [str(c).lower().replace(" ", "_") for c in df.columns]
    df = df.dropna(subset=["close"])
    return df


def market_caps(tickers: list[str]) -> dict[str, float]:
    """Market cap per ticker from Yahoo (used for ADRs)."""
    out = {}
    for tk in tickers:
        try:
            out[tk] = float(yf.Ticker(yahoo_symbol(tk)).fast_info["marketCap"])
        except Exception as e:
            log.debug("market cap %s failed: %s", tk, e)
        time.sleep(0.2)
    return out


def _safe(fn, default=None):
    try:
        return fn()
    except Exception as e:
        log.debug("yahoo call failed: %s", e)
        return default


def ticker_details(ticker: str) -> dict[str, pd.DataFrame]:
    """Everything per-ticker that stage 2-5 use from Yahoo."""
    t = yf.Ticker(yahoo_symbol(ticker))
    out: dict[str, pd.DataFrame] = {}

    info = _safe(lambda: t.info, {}) or {}
    keep = ["sector", "industry", "marketCap", "enterpriseValue", "sharesOutstanding",
            "floatShares", "beta", "trailingPE", "forwardPE", "pegRatio",
            "priceToBook", "targetMeanPrice", "targetHighPrice", "targetLowPrice",
            "numberOfAnalystOpinions", "recommendationMean", "recommendationKey",
            "shortPercentOfFloat", "sharesShort", "shortRatio", "dividendYield",
            "payoutRatio", "earningsGrowth", "revenueGrowth", "heldPercentInstitutions",
            "heldPercentInsiders", "currency", "financialCurrency", "quoteType"]
    out["info"] = pd.DataFrame([{k: info.get(k) for k in keep}])

    for name, fn in {
        "earnings_dates": lambda: t.get_earnings_dates(limit=24),
        "earnings_estimate": lambda: t.earnings_estimate,
        "revenue_estimate": lambda: t.revenue_estimate,
        "eps_trend": lambda: t.eps_trend,
        "eps_revisions": lambda: t.eps_revisions,
        "growth_estimates": lambda: t.growth_estimates,
        "earnings_history": lambda: t.earnings_history,
        "upgrades_downgrades": lambda: t.upgrades_downgrades,
        "recommendations": lambda: t.recommendations,
    }.items():
        df = _safe(fn)
        if isinstance(df, pd.DataFrame) and not df.empty:
            out[name] = df.reset_index()

    # Options: implied volatility of the nearest expiries (expected move)
    expiries = _safe(lambda: t.options, ()) or ()
    opt_frames = []
    for exp in expiries[:4]:
        chain = _safe(lambda: t.option_chain(exp))
        if chain is None:
            continue
        for side, df in (("call", chain.calls), ("put", chain.puts)):
            df = df.assign(expiry=exp, side=side)
            opt_frames.append(df[["expiry", "side", "strike", "lastPrice", "bid", "ask",
                                  "volume", "openInterest", "impliedVolatility"]])
    if opt_frames:
        out["options"] = pd.concat(opt_frames, ignore_index=True)

    news = _safe(lambda: t.news, []) or []
    if news:
        rows = []
        for n in news:
            c = n.get("content", n)
            rows.append({"title": c.get("title"), "summary": c.get("summary"),
                         "published": c.get("pubDate") or c.get("providerPublishTime"),
                         "publisher": (c.get("provider") or {}).get("displayName")
                         if isinstance(c.get("provider"), dict) else c.get("publisher")})
        out["news"] = pd.DataFrame(rows)

    for df in out.values():
        df.insert(0, "ticker", ticker)
        df.columns = [str(c) for c in df.columns]
    return out


def collect_details(tickers: list[str], pause: float = 0.5) -> None:
    tables: dict[str, list[pd.DataFrame]] = {}
    for i, tk in enumerate(tickers, 1):
        for name, df in ticker_details(tk).items():
            tables.setdefault(name, []).append(df)
        if i % 50 == 0:
            log.info("Yahoo details: %d / %d", i, len(tickers))
        time.sleep(pause)
    for name, frames in tables.items():
        df = pd.concat(frames, ignore_index=True)
        # mixed-type object columns break parquet; store them as text
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].astype(str)
        store.save_table(df, f"yahoo_{name}")
    log.info("Yahoo details saved for %d tickers", len(tickers))
