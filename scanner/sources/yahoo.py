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


def _as_text(df: pd.DataFrame) -> pd.DataFrame:
    # mixed-type object columns break parquet; store them as text
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].astype(str)
    return df


def collect_details(tickers: list[str], pause: float = 0.5, save_every: int = 250,
                    max_age_hours: float = 24, merge: bool = False) -> None:
    """Downloads Yahoo details ticker by ticker. Progress is saved every
    save_every tickers, so if the run is stopped, running it again continues
    where it stopped (if the saved parts are less than max_age_hours old).
    At the end the parts are joined into the yahoo_* tables. With merge=True
    (daily update) only these tickers' rows are replaced in the tables."""
    import json
    import shutil
    parts_dir = store.raw_path("yahoo_parts", "x").parent
    progress_file = parts_dir / "progress.json"
    done: set[str] = set()
    prog = json.loads(progress_file.read_text()) if progress_file.exists() else None
    if prog and time.time() - prog["started"] < max_age_hours * 3600:
        done = set(prog["done"])
        log.info("Yahoo details: resuming, %d tickers already saved", len(done))
    else:  # fresh start: drop old or half-written parts
        shutil.rmtree(parts_dir, ignore_errors=True)
        parts_dir.mkdir(parents=True)
        prog = {"started": time.time(), "done": []}

    todo = [t for t in tickers if t not in done]
    tables: dict[str, list[pd.DataFrame]] = {}
    batch: list[str] = []

    def flush():
        if not batch:
            return
        n = len(list(parts_dir.glob("part_*")))
        part = parts_dir / f"part_{n:04d}"
        part.mkdir(parents=True, exist_ok=True)
        for name, frames in tables.items():
            _as_text(pd.concat(frames, ignore_index=True)).to_parquet(part / f"{name}.parquet", index=False)
        prog["done"].extend(batch)
        progress_file.write_text(json.dumps(prog))
        tables.clear()
        batch.clear()

    for i, tk in enumerate(todo, 1):
        for name, df in ticker_details(tk).items():
            tables.setdefault(name, []).append(df)
        batch.append(tk)
        if i % 50 == 0:
            log.info("Yahoo details: %d / %d", len(done) + i, len(tickers))
        if len(batch) >= save_every:
            flush()
        time.sleep(pause)
    flush()

    # join all parts into the final tables
    joined: dict[str, list[pd.DataFrame]] = {}
    for part in sorted(parts_dir.glob("part_*")):
        for f in part.glob("*.parquet"):
            joined.setdefault(f.stem, []).append(pd.read_parquet(f))
    refreshed = set(prog["done"])
    if merge and "info" in joined:
        # A ticker Yahoo answered with nothing (throttled, renamed) keeps its
        # old rows rather than losing them
        info = pd.concat(joined["info"], ignore_index=True)
        answered = info["quoteType"].notna() & ~info["quoteType"].astype(str).isin(["None", "nan", ""])
        refreshed = set(info.loc[answered, "ticker"])
        log.info("Yahoo answered for %d of %d tickers", len(refreshed), len(prog["done"]))
    names = set(joined)
    if merge:  # tables with no new rows still lose the refreshed tickers' old rows
        names |= {p.stem[len("yahoo_"):] for p in store.table_path("x").parent.glob("yahoo_*.parquet")}
    for name in sorted(names):
        df = pd.concat(joined[name], ignore_index=True) if name in joined else pd.DataFrame()
        if merge and len(df):
            df = df[df["ticker"].isin(refreshed)]
        if merge and store.has_table(f"yahoo_{name}"):
            old = store.load_table(f"yahoo_{name}")
            df = pd.concat([old[~old["ticker"].isin(refreshed)], df], ignore_index=True)
        if len(df):
            store.save_table(_as_text(df), f"yahoo_{name}")
    shutil.rmtree(parts_dir)
    log.info("Yahoo details saved for %d tickers", len(prog["done"]))
