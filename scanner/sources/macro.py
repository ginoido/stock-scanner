"""Macro and market data: FRED (no key needed), EIA (needs a free key),
Damodaran's equity risk premium and industry data sets."""
from __future__ import annotations

import io
import logging
import os

import pandas as pd

from ..http import client
from ..settings import settings
from .. import store

log = logging.getLogger(__name__)

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
EIA_URL = "https://api.eia.gov/v2/seriesid/{sid}?api_key={key}"


def fred_series(sid: str) -> pd.DataFrame:
    text = client().get(FRED_CSV.format(sid=sid)).text
    df = pd.read_csv(io.StringIO(text))
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df.insert(0, "series", sid)
    return df.dropna()


def collect_fred() -> None:
    series = settings()["fred"]["series"]
    frames = []
    for sid, label in series.items():
        try:
            frames.append(fred_series(sid).assign(label=label))
        except Exception as e:
            log.error("FRED %s failed: %s", sid, e)
    store.save_table(pd.concat(frames, ignore_index=True), "fred")
    log.info("FRED: %d of %d series", len(frames), len(series))


def collect_eia() -> None:
    key = os.environ.get("EIA_API_KEY")
    if not key:
        log.warning("EIA_API_KEY not set; skipping EIA (FRED already has weekly crude data)")
        return
    frames = []
    for sid, label in settings()["eia"]["series"].items():
        data = client().get(EIA_URL.format(sid=sid, key=key)).json()
        rows = data.get("response", {}).get("data", [])
        df = pd.DataFrame(rows)
        if not df.empty:
            frames.append(df.assign(series=sid, label=label))
    if frames:
        store.save_table(pd.concat(frames, ignore_index=True), "eia")


# ---------------------------------------------------------------- Damodaran

def _find_header(sheet: pd.DataFrame) -> int | None:
    for i in range(min(len(sheet), 30)):
        cells = [str(c).strip().lower() for c in sheet.iloc[i].tolist()]
        if "industry name" in cells or "year" in cells:
            return i
    return None


def collect_damodaran() -> None:
    cfg = settings()["damodaran"]
    for fname, label in cfg["files"].items():
        try:
            content = client().get(cfg["base_url"] + fname).content
        except Exception as e:
            log.error("Damodaran %s failed: %s", fname, e)
            continue
        store.raw_path("damodaran", fname).write_bytes(content)
        sheets = pd.read_excel(io.BytesIO(content), sheet_name=None, header=None)
        for sheet_name, sheet in sheets.items():
            h = _find_header(sheet)
            if h is None:
                continue
            df = sheet.iloc[h + 1:].copy()
            cols, seen = [], {}
            for c in (str(c).strip() for c in sheet.iloc[h]):
                seen[c] = seen.get(c, 0) + 1
                cols.append(c if seen[c] == 1 else f"{c}_{seen[c]}")
            df.columns = cols
            df = df.loc[:, [c for c in df.columns if c and c != "nan"]].dropna(how="all")
            df = df.astype(str)
            name = f"damodaran_{fname.split('.')[0]}_{sheet_name}".lower().replace(" ", "_")
            store.save_table(df, name)
        log.info("Damodaran %s (%s) saved", fname, label)
