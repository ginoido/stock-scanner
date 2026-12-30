"""Page 3 (macro): RESULTS of the releases from FRED (user 2026-12-30).

EODHD Fundamentals (cancelled 2026-12-27) and Nasdaq's calendar (does not
answer since 2026-12-17) were the only sources of the actual numbers. FRED
is the official, free one, and it keeps every VINTAGE: what was published on
each day, before later revisions. For a release on day D the number is
computed from the data exactly as they stood on D (so a monthly change uses
the previous month as revised in that same release, like the headline).

`config/econ_fred_series.csv`: our series -> FRED id, transform (level,
diff, pct, yoy, annualized), unit factor, decimals. A series is used only
when `check()` found it equal to the numbers we already have (EODHD /
Nasdaq) in >= 90% of its last 12 releases (at least 5) ->
`config/econ_fred_check.csv`. Days on which two periods came out together
(the backlog after the 2025 government shutdown) are left out of the check:
the stored number may be of either period.
A number is filled only when FRED received a new vintage on the release day
itself; otherwise the result stays empty. FRED writes no new vintage when a
revised number is UNCHANGED (GDP growth 4.3 -> 4.3 on 2026-12-23), so the GDP
percentages have a `companion` of the same release (nominal GDP): its new
vintage proves that the release came out.

`python -m scanner econ fred-check | actuals`
"""
from __future__ import annotations

import logging
import time

import numpy as np
import pandas as pd
import requests

from . import store
from .econ_schedule import _key, _mask, _series_days
from .settings import CONFIG_DIR

log = logging.getLogger("scanner")

URL = "https://api.stlouisfed.org/fred/series/observations"
SERIES_PATH = CONFIG_DIR / "econ_fred_series.csv"
CHECK_PATH = CONFIG_DIR / "econ_fred_check.csv"
FILL_DAYS = 45                   # releases of the last weeks without a result
MIN_SHARE, MIN_N, LAST_N = 0.9, 5, 12
PAUSE = 0.55                     # FRED allows 120 requests a minute


def vintages(fred_id: str, since: pd.Timestamp) -> pd.DataFrame:
    """Every value of the series valid at any time since `since`
    (date, value, start, end of validity)."""
    p = {"api_key": _key(), "file_type": "json", "series_id": fred_id,
         "realtime_start": f"{since:%Y-%m-%d}", "realtime_end": "9999-12-31",
         "observation_start": f"{since - pd.DateOffset(months=20):%Y-%m-%d}"}
    for attempt in range(3):
        try:
            r = requests.get(URL, params=p, timeout=30)
            if r.status_code == 429 or r.status_code >= 500:
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2 or (isinstance(e, requests.HTTPError)):
                raise RuntimeError(f"FRED {fred_id}: {_mask(str(e))}") from None
            time.sleep(5 * (attempt + 1))
    d = pd.DataFrame(r.json().get("observations", []), columns=["date", "value", "realtime_start", "realtime_end"])
    far = pd.Timestamp("2200-01-01")
    return pd.DataFrame({"date": pd.to_datetime(d.date), "value": pd.to_numeric(d.value, errors="coerce"),
                         "start": pd.to_datetime(d.realtime_start),
                         "end": pd.to_datetime(d.realtime_end, errors="coerce").fillna(far)})


def value_on(v: pd.DataFrame, day: pd.Timestamp, transform: str,
             companion: pd.DataFrame | None = None) -> float:
    """The headline number published on `day`; NaN when nothing new came out that day."""
    if not (v.start == day).any() and (companion is None or not (companion.start == day).any()):
        return np.nan
    s = v[(v.start <= day) & (v.end >= day)].dropna(subset=["value"]).set_index("date").value.sort_index()
    if s.empty:
        return np.nan
    last, when = s.iloc[-1], s.index[-1]
    if transform == "level":
        return float(last)
    step = when - s.index[-2] if len(s) > 1 else None
    if step is None:
        return np.nan
    months = 3 if transform == "annualized" else 12 if transform == "yoy" else (3 if step.days > 60 else 1)
    base = s.get(when - pd.DateOffset(months=months))      # a skipped month must not pass as one month
    if base is None:
        return np.nan
    if transform == "diff":
        return float(last - base)
    if transform == "annualized":
        return float(100 * ((last / base) ** 4 - 1))
    return float(100 * (last / base - 1))


def backlog(v: pd.DataFrame, day: pd.Timestamp) -> bool:
    """Two or more new periods published on the same day."""
    first = v.dropna(subset=["value"]).groupby("date").start.min()
    return int((first == day).sum()) > 1


def _companions(cfg: pd.DataFrame, since: pd.Timestamp) -> dict[str, pd.DataFrame]:
    out = {}
    for fid in cfg.companion.dropna().unique():
        try:
            out[fid] = vintages(fid, since)
        except RuntimeError as ex:
            log.warning("%s", ex)
        time.sleep(PAUSE)
    return out


def _config() -> pd.DataFrame:
    return pd.read_csv(SERIES_PATH)


def check(since: str = "2025-01-01") -> pd.DataFrame:
    """Compare the FRED numbers with the results already stored (EODHD / Nasdaq)."""
    start = pd.Timestamp(since)
    e = _series_days(store.load_table("econ_events"))
    e = e[e.actual.notna() & (e.day >= start) & ~e.source.astype(str).str.contains("fred-actual")]
    e = e.sort_values("date").drop_duplicates(["series", "day"], keep="last")
    cfg = _config()
    comp = _companions(cfg, start)
    out, detail = [], []
    for fid, g in cfg.groupby("fred_id"):
        try:
            v = vintages(fid, start)
        except RuntimeError as ex:
            log.warning("%s", ex)
            v = None
        time.sleep(PAUSE)
        for c in g.itertuples():
            res = []
            for r in (e[e.series == c.series].itertuples() if v is not None else ()):
                x = value_on(v, r.day, c.transform, comp.get(c.companion)) * c.factor
                if not np.isfinite(x) or backlog(v, r.day):
                    continue
                # equal at the published precision (one unit of the last digit = rounding of the inputs)
                ok = abs(round(x, c.decimals) - r.actual) <= 0.51 * 10.0 ** -c.decimals
                res.append(ok)
                detail.append({"series": c.series, "day": r.day, "fred": x, "ours": r.actual, "ok": ok, "source": r.source})
            res = res[-LAST_N:]
            share = float(np.mean(res)) if res else np.nan
            out.append({"series": c.series, "fred_id": fid, "n": len(res), "share": round(share, 3),
                        "use": len(res) >= MIN_N and share >= MIN_SHARE})
    out = pd.DataFrame(out).sort_values("series").reset_index(drop=True)
    out.to_csv(CHECK_PATH, index=False)
    store.save_table(pd.DataFrame(detail), "econ_fred_check")
    log.info("FRED results check: %d of %d series agree with the past results", int(out.use.sum()), len(out))
    return out


def fill(e: pd.DataFrame, today: pd.Timestamp | None = None) -> pd.DataFrame:
    """Fill the missing `actual` of recent releases in the `econ_events` schema."""
    if not _key() or not CHECK_PATH.exists():
        return e
    today = (today or pd.Timestamp.today()).normalize()
    e = e.copy()
    e["source"] = e.source.astype(object)
    # results found before stay (the table is rebuilt from its sources every time)
    s = _series_days(e)
    old = store.load_table("econ_fred_actuals") if store.has_table("econ_fred_actuals") else \
        pd.DataFrame(columns=["series", "day", "actual"])
    known = {(a, pd.Timestamp(b)): c for a, b, c in zip(old.series, old.day, old.actual)}
    for r in s[s.actual.isna()].itertuples():
        if (r.series, r.day) in known:
            e.at[r.Index, "actual"] = known[(r.series, r.day)]
            e.at[r.Index, "source"] = f"{r.source}+fred-actual"
    ok = pd.read_csv(CHECK_PATH)
    cfg = _config()
    cfg = cfg[cfg.series.isin(ok.loc[ok.use, "series"])].set_index("series")
    s = _series_days(e)
    need = s[s.actual.isna() & (s.day <= today) & (s.day >= today - pd.Timedelta(days=FILL_DAYS))
             & s.series.isin(cfg.index)]
    if need.empty:
        return e
    start, new = need.day.min(), {}
    comp = _companions(cfg.loc[need.series.unique()], start)
    for fid, g in need.groupby(need.series.map(cfg.fred_id)):
        try:
            v = vintages(fid, start)
        except RuntimeError as ex:
            log.warning("%s", ex)
            continue
        time.sleep(PAUSE)
        for r in g.itertuples():
            c = cfg.loc[r.series]
            x = value_on(v, r.day, c["transform"], comp.get(c.companion)) * c.factor
            if np.isfinite(x):
                x = round(x, int(c.decimals)) + 0.0       # no "-0.0"
                e.at[r.Index, "actual"] = new[(r.series, r.day)] = x
                e.at[r.Index, "source"] = f"{r.source}+fred-actual"
    if new:
        add = pd.DataFrame([{"series": a, "day": b, "actual": c} for (a, b), c in new.items()])
        store.save_table(pd.concat([old, add], ignore_index=True) if len(old) else add, "econ_fred_actuals")
    log.info("FRED results: %d of %d missing results filled", len(new), len(need))
    return e
