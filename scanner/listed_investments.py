"""Market value of the listed equity-method investees (method v5.0, step 5).

The bridge adds investees at book value. Many companies also report the
quoted market value of the investees that trade on an exchange
(us-gaap EquityMethodInvestmentQuotedMarketValue; e.g. Coca-Cola: $34.3B
for Monster, CCEP, Coca-Cola FEMSA... vs $20.7B book for all investees).
The bridge then adds the gain over book, after tax (owner.bridge).
Free (SEC companyfacts), one request per company with investees.

    python -m scanner listed-investments   # -> table listed_investments
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import store
from .sources.sec import FACTS_URL, client

log = logging.getLogger(__name__)

TAG = "EquityMethodInvestmentQuotedMarketValue"
MAX_AGE_DAYS = 550   # older than ~18 months: not used
TAX_ON_GAIN = 0.21


def _one(cik: int) -> dict | None:
    r = client().get(FACTS_URL.format(cik=int(cik)))
    if r.status_code != 200:
        return None
    body = ((r.json().get("facts") or {}).get("us-gaap") or {}).get(TAG)
    pts = (body or {}).get("units", {}).get("USD", [])
    pts = [p for p in pts if p.get("form") in ("10-K", "10-Q", "20-F", "10-K/A")]
    if not pts:
        return None
    p = max(pts, key=lambda p: (p["end"], p.get("filed", "")))
    return {"cik": int(cik), "quoted_value": float(p["val"]), "quoted_end": p["end"],
            "quoted_form": p["form"], "quoted_filed": p.get("filed")}


def collect(workers: int = 6) -> pd.DataFrame:
    f = store.load_table("fundamentals_latest", columns=["cik", "equity_method_investments"])
    ciks = sorted(f.loc[f["equity_method_investments"].fillna(0) > 0, "cik"].unique())
    log.info("Listed investees: %d companies with equity-method investments", len(ciks))
    with ThreadPoolExecutor(workers) as ex:
        rows = [r for r in ex.map(_one, ciks) if r]
    out = pd.DataFrame(rows, columns=["cik", "quoted_value", "quoted_end", "quoted_form", "quoted_filed"])
    for c in ("quoted_end", "quoted_filed"):
        out[c] = pd.to_datetime(out[c])
    store.save_table(out, "listed_investments")
    log.info("Listed investees: quoted market value for %d companies", len(out))
    return out


def add(snap: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Adds `listed_investments_quoted` (recent enough, else NaN)."""
    if not store.has_table("listed_investments"):
        snap["listed_investments_quoted"] = float("nan")
        return snap
    t = store.load_table("listed_investments")
    t = t[(t["quoted_end"] <= as_of) & (t["quoted_end"] > as_of - pd.Timedelta(days=MAX_AGE_DAYS))]
    snap["listed_investments_quoted"] = snap["cik"].map(t.set_index("cik")["quoted_value"])
    return snap
