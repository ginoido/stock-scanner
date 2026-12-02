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


def get(path: str, retries: int = 3, **params):
    """GET {BASE}/{path} as JSON. Errors are re-raised with the token masked."""
    params = {"fmt": "json", **params, "api_token": _key()}
    url = f"{BASE}/{path.lstrip('/')}"
    last = None
    for attempt in range(retries):
        try:
            resp = _session.get(url, params=params, timeout=60)
        except requests.RequestException as e:
            last = EodhdError(mask(f"{type(e).__name__}: {e}"))
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code == 429 or resp.status_code >= 500:
            last = EodhdError(f"HTTP {resp.status_code} for {path}")
            time.sleep(5 * (attempt + 1))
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
