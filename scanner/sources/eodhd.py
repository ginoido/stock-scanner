"""EODHD (paid, bought 2026-12-02): end-of-day prices incl. delisted
tickers, fundamentals (one month only), economic data.

EODHD takes the key ONLY as the `api_token` query parameter, so it lives in
the process (env `SCANNER_EODHD_API_KEY`). Never log a URL with the token:
every message and error raised here goes through `mask()`."""
from __future__ import annotations

import logging
import os
import re
import time

import requests

log = logging.getLogger(__name__)

BASE = "https://eodhd.com/api"
_TOKEN_RE = re.compile(r"(api_token=)[^&\s'\"]+")


class EodhdError(RuntimeError):
    pass


def mask(text: str) -> str:
    """Hide the api token in any text (URLs, exception messages)."""
    text = _TOKEN_RE.sub(r"\1***", str(text))
    key = os.environ.get("SCANNER_EODHD_API_KEY")
    if key and len(key) > 4:
        text = text.replace(key, "***")
    return text


def _key() -> str:
    key = os.environ.get("SCANNER_EODHD_API_KEY")
    if not key:
        raise EodhdError("SCANNER_EODHD_API_KEY is not set")
    return key


_session = requests.Session()
# EODHD allows 1,000 requests a minute: stay below it across threads
_MIN_GAP = 60 / 800
_lock = __import__("threading").Lock()
_next = [0.0]


def _wait() -> None:
    with _lock:
        now = time.monotonic()
        slot = max(now, _next[0])
        _next[0] = slot + _MIN_GAP
    if slot > now:
        time.sleep(slot - now)


def get(path: str, retries: int = 4, **params):
    """GET {BASE}/{path} as JSON. Errors are re-raised with the token masked."""
    params = {"fmt": "json", **params, "api_token": _key()}
    url = f"{BASE}/{path.lstrip('/')}"
    last = None
    for attempt in range(retries):
        _wait()
        try:
            resp = _session.get(url, params=params, timeout=60)
        except requests.RequestException as e:
            last = EodhdError(mask(f"{type(e).__name__}: {e}"))
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code == 429 or resp.status_code >= 500:
            last = EodhdError(f"HTTP {resp.status_code} for {path}")
            time.sleep(30 * (attempt + 1) if resp.status_code == 429 else 5 * (attempt + 1))
            continue
        if resp.status_code != 200:
            raise EodhdError(f"HTTP {resp.status_code} for {path}: {mask(resp.text[:200])}")
        try:
            return resp.json()
        except ValueError:
            raise EodhdError(f"Not JSON for {path}: {mask(resp.text[:200])}") from None
    raise last or EodhdError(f"failed: {path}")


def user() -> dict:
    """Account info: plan, daily limit, calls used today."""
    return get("user")


# ---------------------------------------------------------------- prices for the backtest

MAIN_EXCHANGES = {"NYSE", "NASDAQ", "NYSE MKT", "AMEX", "BATS", "NYSE ARCA"}


def symbols() -> "pd.DataFrame":
    """US common stocks on the main exchanges, listed and delisted."""
    import pandas as pd
    frames = []
    for delisted in (0, 1):
        d = pd.DataFrame(get("exchange-symbol-list/US", delisted=delisted))
        d["delisted"] = bool(delisted)
        frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    d = d[(d["Type"] == "Common Stock") & d["Exchange"].isin(MAIN_EXCHANGES)]
    d = d.rename(columns={"Code": "code", "Name": "name", "Exchange": "exchange",
                          "Isin": "isin", "Country": "country"})
    return d[["code", "name", "exchange", "isin", "country", "delisted"]] \
        .drop_duplicates("code", keep="first").reset_index(drop=True)


def eod(code: str, start: str = "2007-01-01"):
    import pandas as pd
    rows = get(f"eod/{code}.US", **{"from": start})
    if not rows:
        return pd.DataFrame()
    d = pd.DataFrame(rows)
    d["code"] = code
    return d


def collect_prices(codes: list[str], name: str = "bt_prices", start: str = "2007-01-01",
                   workers: int = 8) -> None:
    """Daily close / adjusted close / volume per code, written in parts
    (resumable: codes already in a part are skipped), then joined."""
    import json
    from concurrent.futures import ThreadPoolExecutor
    import pandas as pd
    from .. import store
    parts = store.table_path(name).with_suffix("")
    parts = parts.parent / (parts.name + "_parts")
    parts.mkdir(parents=True, exist_ok=True)
    done_file = parts / "done.json"
    done = set(json.loads(done_file.read_text())) if done_file.exists() else set()
    todo = [c for c in codes if c not in done]
    log.info("EODHD prices: %d codes, %d to download", len(codes), len(todo))
    batch = 500
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        frames, failed = [], []

        def one(c):
            try:
                return eod(c, start)
            except Exception as e:  # message already masked
                failed.append(c)
                log.warning("EOD %s failed: %s", c, mask(e))
                return pd.DataFrame()
        with ThreadPoolExecutor(workers) as pool:
            frames = [f for f in pool.map(one, chunk) if len(f)]
        if frames:
            df = pd.concat(frames, ignore_index=True)
            df = pd.DataFrame({"date": pd.to_datetime(df["date"]).astype("datetime64[us]"),
                               "code": df["code"].astype(str),
                               "close": df["close"].astype(float),
                               "adj_close": df["adjusted_close"].astype(float),
                               "volume": df["volume"].astype(float)})
            df.to_parquet(parts / f"part_{len(list(parts.glob('part_*.parquet'))):05d}.parquet",
                          index=False)
        done |= set(chunk) - set(failed)
        done_file.write_text(json.dumps(sorted(done)))
        log.info("EODHD prices: %d / %d", min(i + batch, len(todo)), len(todo))
    files = sorted(parts.glob("part_*.parquet"))
    if files:
        df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
        df = df.drop_duplicates(["code", "date"]).sort_values(["code", "date"])
        df["code"] = df["code"].astype("category")
        store.save_table(df, name)
        log.info("Saved %s: %d rows, %d codes", name, len(df), df["code"].nunique())
