"""Stage 5a study (2026-12-07, user approved): how US macro announcements
moved the market and each sector, and WHEN the news was priced.

Part 1, events (EODHD economic calendar, 2019+, consensus = `estimate`):
  surprise z  = (actual - consensus) / robust size of that series' previous
                36 surprises (point in time, `rolling_scale`), clipped +-3
  expected x  = (consensus - previous), scaled the same way (what the
                market was told to expect)
  reaction day = the first close after the release (08:30 ET releases ->
                that day; after 16:00 ET or a holiday -> next trading day)
  windows (close-to-close, log returns, %):
    pre5   5 trading days BEFORE the reaction day (was it priced ahead?)
    day    the reaction day itself
    cum2 / cum3 / cum5 / cum10  reaction day + the next 1 / 2 / 4 / 9 days
    drift5 the 5 days AFTER the reaction day (did it keep going / reverse?)
  assets: SPY (raw) and the 11 sector ETFs as excess over SPY, plus the
  2-year and 10-year Treasury yield change (bp).
  For every series x asset x window: slope of the return on z (% per 1 sd
  of surprise), t-stat, n, and the same slope in 2019-22 and 2023-26.
  "Priced ahead": slope of pre5 on x (moved toward the consensus before
  the release) and of pre5 on z (anticipated the surprise itself).
  Also: how much bigger the move is on release days (|day| / |normal day|)
  and on in-line releases (|z| < 0.3).

Part 2, state of the economy (FRED, monthly 2005+): rates, inflation, yield
  curve, labour (Sahm-type rule), industrial production, financial
  conditions, VIX -> sector ETF excess return over SPY 1 / 3 / 6 months
  later, by state; split 2005-2015 / 2016-2026 for stability.
  Monthly macro series are lagged one month (published ~2 weeks after the
  month). FRED holds REVISED data -> small look-ahead (noted).

CONTROL / research only: nothing here changes a value or a score yet.
`python -m scanner macro-study` -> tables macro_event_study,
macro_event_summary, macro_regime_study; data/raw/macro/macro_study.json.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger("scanner")

SECTORS = ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]
SECTOR_HE = {"SPY": "S&P 500", "XLB": "חומרים", "XLC": "תקשורת", "XLE": "אנרגיה", "XLF": "פיננסים",
             "XLI": "תעשייה", "XLK": "טכנולוגיה", "XLP": "צריכה בסיסית", "XLRE": "נדל\"ן", "XLU": "תשתיות",
             "XLV": "בריאות", "XLY": "צריכה מחזורית", "DGS2": "תשואת אג\"ח שנתיים", "DGS10": "תשואת אג\"ח 10 שנים"}
TRAIN_END = pd.Timestamp("2022-12-31")
MIN_EVENTS = 40
INLINE_Z = 0.3
CLIP_Z = 3.0
WINDOWS = {"pre5": (-6, -1), "day": (-1, 0), "cum2": (-1, 1), "cum3": (-1, 2), "cum5": (-1, 4),
           "cum10": (-1, 9), "drift5": (0, 5)}


# ---------------------------------------------------------------- data
def _prices() -> pd.DataFrame:
    b = store.load_table("bt_benchmarks", columns=["date", "code", "adj_close"])
    if store.has_table("prices_benchmarks"):          # newer days from the daily step
        try:
            p = store.load_table("prices_benchmarks")
            col = "adj_close" if "adj_close" in p.columns else "close"
            p = p.rename(columns={col: "adj_close", "ticker": "code"})
            if {"date", "code", "adj_close"} <= set(p.columns):
                p = p[p.code.isin(["SPY"] + SECTORS)][["date", "code", "adj_close"]]
                b = pd.concat([b.assign(code=b.code.astype(str)), p.assign(code=p.code.astype(str))])
        except Exception as e:   # noqa: BLE001
            log.warning("prices_benchmarks: %s", e)
    b["date"] = pd.to_datetime(b.date).dt.normalize()
    w = b.drop_duplicates(["date", "code"], keep="first").pivot(index="date", columns="code", values="adj_close")
    return np.log(w.sort_index()).ffill(limit=3)


def _fred() -> pd.DataFrame:
    f = store.load_table("fred")
    return f.pivot_table(index="date", columns="series", values="value")


def _events() -> pd.DataFrame:
    e = store.load_table("eodhd_econ_events")
    e = e[(e.country == "US") & e.actual.notna() & e.estimate.notna()].copy()
    e = e[~e.type.str.contains("Speech|Auction|Testimony|Minutes", regex=True)]
    # EODHD renamed "ISM Non-Manufacturing ..." to "ISM Services ..." in 2023: one series
    e["type"] = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False)
    e["series"] = e.type + np.where(e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
    e = e.drop_duplicates(["series", "date"])
    return e


def reaction_days(ts: pd.Series, trading: pd.DatetimeIndex) -> pd.Series:
    """First trading-day close after the release time (UTC)."""
    et = pd.to_datetime(ts).dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    day = et.dt.tz_localize(None).dt.normalize()
    after_close = et.dt.hour >= 16
    day = day + pd.to_timedelta(after_close.astype(int), unit="D")
    pos = trading.searchsorted(day.values)
    pos = np.clip(pos, 0, len(trading) - 1)
    out = pd.Series(trading[pos], index=ts.index)
    out[day.values > trading[-1]] = pd.NaT
    return out


def rolling_scale(v: np.ndarray, window: int = 36, min_n: int = 12) -> np.ndarray:
    """Point-in-time robust size of a series' surprises: 1.4826 x MAD of the
    previous `window` values (never the current one). A fixed 2019-22 sd was
    blown up by 2020 (payroll surprises of millions), so 2023+ surprises
    looked tiny. Falls back to the mean absolute deviation when the MAD is 0
    (most surprises exactly 0), and to the first `min_n` values early on."""
    out = np.full(len(v), np.nan)
    for k in range(len(v)):
        prev = v[max(0, k - window):k]
        prev = prev[np.isfinite(prev)]
        if len(prev) < min_n:
            prev = v[np.isfinite(v)][:min_n]
        if len(prev) < 5:
            continue
        mad = 1.4826 * np.median(np.abs(prev - np.median(prev)))
        if mad <= 0:
            mad = np.mean(np.abs(prev - np.mean(prev)))
        out[k] = mad if mad > 0 else np.nan
    return out


def _slope(x: np.ndarray, y: np.ndarray) -> tuple[float, float, int]:
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    n = len(x)
    if n < 15 or np.std(x) == 0:
        return np.nan, np.nan, n
    xc = x - x.mean()
    b = (xc @ (y - y.mean())) / (xc @ xc)
    resid = y - y.mean() - b * xc
    se = np.sqrt((resid @ resid) / (n - 2) / (xc @ xc))
    return float(b), float(b / se) if se > 0 else np.nan, n


# ---------------------------------------------------------------- part 1
def event_study() -> tuple[pd.DataFrame, pd.DataFrame]:
    px = _prices()
    trading = px.index[px["SPY"].notna()]
    px = px.loc[trading]
    fred = _fred().reindex(trading).ffill(limit=3)
    yields = {k: fred[k] * 100 for k in ["DGS2", "DGS10"] if k in fred}   # bp levels

    ev = _events()
    ev["rday"] = reaction_days(ev.date, trading)
    ev = ev[ev.rday.notna()]
    pos_of = pd.Series(np.arange(len(trading)), index=trading)
    ev["i"] = pos_of.reindex(ev.rday).values

    # level series per asset: SPY raw, sectors as excess (log) over SPY, yields in bp
    levels = {"SPY": px["SPY"].values * 100}
    for s in SECTORS:
        if s in px:
            levels[s] = (px[s] - px["SPY"]).values * 100
    for k, v in yields.items():
        levels[k] = v.values
    spy_abs = np.abs(np.diff(px["SPY"].values * 100))
    normal_abs = np.nanmean(spy_abs)
    normal_abs_2 = np.nanmean(np.abs(np.diff(levels["DGS2"]))) if "DGS2" in levels else None

    rows, summ = [], []
    n_t = len(trading)
    for series, g in ev.groupby("series"):
        g = g.sort_values("date")
        if len(g) < MIN_EVENTS:
            continue
        s = (g.actual - g.estimate).values
        x = (g.estimate - g.previous).values
        tr = (g.date <= TRAIN_END).values
        sd_s = np.nanstd(s[tr]) if tr.sum() >= 20 else np.nanstd(s)
        sd_x = np.nanstd(x[tr]) if tr.sum() >= 20 else np.nanstd(x)
        i = g.i.values.astype(int)
        dr = np.full(len(i), np.nan)
        ok = i >= 1
        dr[ok] = np.abs(levels["SPY"][i[ok]] - levels["SPY"][i[ok] - 1])
        d2 = np.full(len(i), np.nan)
        if "DGS2" in levels:
            d2[ok] = np.abs(levels["DGS2"][i[ok]] - levels["DGS2"][i[ok] - 1])
        has_surprise = bool(sd_s) and np.isfinite(sd_s) and (np.abs(s) > 0).sum() >= 20
        summ.append(dict(series=series, n=len(g), first=g.date.min(), last=g.date.max(),
                         sd_surprise=sd_s, has_surprise=has_surprise, spy_abs_day=float(np.nanmean(dr)),
                         spy_abs_ratio=float(np.nanmean(dr) / normal_abs),
                         dgs2_abs_ratio=float(np.nanmean(d2) / normal_abs_2) if normal_abs_2 else np.nan,
                         share_inline=float(np.mean(np.abs(s / sd_s) < INLINE_Z)) if has_surprise else np.nan))
        if not has_surprise:
            continue
        # surprises clipped at +-3 sd: 2020's jobless claims (30+ sd) would decide every slope
        z = np.clip(s / rolling_scale(s), -CLIP_Z, CLIP_Z)
        xz = np.clip(x / rolling_scale(x), -CLIP_Z, CLIP_Z)
        late = ~tr
        for asset, lv in levels.items():
            for w, (a, b) in WINDOWS.items():
                ia, ib = i + a, i + b
                ok = (ia >= 0) & (ib < n_t)
                r = np.full(len(i), np.nan)
                r[ok] = lv[ib[ok]] - lv[ia[ok]]
                bz, tz, n = _slope(z, r)
                b1, t1, _ = _slope(z[tr], r[tr])
                b2, t2, _ = _slope(z[late], r[late])
                row = dict(series=series, asset=asset, window=w, slope_z=bz, t_z=tz, n=n,
                           slope_z_1922=b1, t_z_1922=t1, slope_z_2326=b2, t_z_2326=t2,
                           mean_abs=float(np.nanmean(np.abs(r))))
                if w == "pre5":
                    bx, tx, _ = _slope(xz, r)
                    row.update(slope_x=bx, t_x=tx)
                if w == "day":
                    inl = np.abs(z) < INLINE_Z
                    row.update(mean_abs_inline=float(np.nanmean(np.abs(r[inl]))) if inl.any() else np.nan)
                rows.append(row)
    res = pd.DataFrame(rows)
    sm = pd.DataFrame(summ)
    res["reliable"] = (res.t_z.abs() >= 3) & (np.sign(res.slope_z_1922) == np.sign(res.slope_z_2326)) \
        & res.slope_z_1922.notna() & res.slope_z_2326.notna()
    return res, sm


# ---------------------------------------------------------------- part 2
def _states(fred: pd.DataFrame, months: pd.DatetimeIndex) -> pd.DataFrame:
    m = fred.resample("ME").last()
    lag = m.shift(1)                      # monthly data known about a month later
    out = pd.DataFrame(index=m.index)
    ff = m["FEDFUNDS"].shift(1)
    d6 = ff - ff.shift(6)
    out["rates"] = np.select([d6 > 0.25, d6 < -0.25], ["rising", "falling"], "flat")
    cpi = lag["CPIAUCSL"]
    yoy = (cpi / cpi.shift(12) - 1) * 100
    out["inflation"] = np.where(yoy > yoy.shift(6), "rising", "falling")
    out["inflation_level"] = np.where(yoy > 3, "above_3pct", "below_3pct")
    out["curve"] = np.where(m["T10Y2Y"] < 0, "inverted", "normal")
    u = lag["UNRATE"]
    sahm = u.rolling(3).mean() - u.rolling(3).mean().rolling(12).min()
    out["labour"] = np.select([sahm >= 0.5, u < u.shift(6)], ["deteriorating", "improving"], "stable")
    ip = lag["INDPRO"]
    out["industry"] = np.where(ip > ip.shift(6), "growing", "shrinking")
    out["fin_conditions"] = np.where(m["NFCI"] > 0, "tight", "loose")
    out["vix"] = np.where(m["VIXCLS"] > 25, "high", "normal")
    out = out[(yoy.notna()) & sahm.notna()]
    return out.reindex(months).dropna()


def regime_study() -> pd.DataFrame:
    px = _prices()
    me = px.resample("ME").last()
    st = _states(_fred(), me.index)
    rows = []
    for h in [1, 3, 6]:
        fwd = (me.shift(-h) - me) * 100
        for s in SECTORS:
            if s not in fwd:
                continue
            ex = (fwd[s] - fwd["SPY"]).reindex(st.index)
            for var in st.columns:
                for val, idx in st.groupby(var).groups.items():
                    r = ex.loc[idx].dropna()
                    if len(r) < 12:
                        continue
                    rest = ex.drop(idx).dropna()
                    n_eff = max(len(r) / h, 2)
                    t = (r.mean() - rest.mean()) / np.sqrt(r.var() / n_eff + rest.var() / max(len(rest) / h, 2))
                    first = r[r.index <= "2015-12-31"]
                    second = r[r.index > "2015-12-31"]
                    rows.append(dict(horizon_m=h, sector=s, state=var, value=val, months=len(r),
                                     mean_excess=r.mean(), rest_mean=rest.mean(), diff=r.mean() - rest.mean(),
                                     hit=(r > 0).mean(), t=t,
                                     mean_2005_15=first.mean() if len(first) >= 6 else np.nan,
                                     mean_2016_26=second.mean() if len(second) >= 6 else np.nan))
    df = pd.DataFrame(rows)
    df["reliable"] = (df.t.abs() >= 2.5) & (np.sign(df.mean_2005_15 - df.rest_mean) == np.sign(df["diff"])) \
        & (np.sign(df.mean_2016_26 - df.rest_mean) == np.sign(df["diff"]))
    today = st.iloc[-1].to_dict() if len(st) else {}
    df.attrs["today"] = today
    return df


def run() -> dict:
    res, sm = event_study()
    reg = regime_study()
    store.save_table(res, "macro_event_study")
    store.save_table(sm, "macro_event_summary")
    store.save_table(reg, "macro_regime_study")
    out = {"events": int(sm.shape[0]), "event_rows": int(len(res)),
           "reliable_event_rows": int(res.reliable.sum()), "regime_rows": int(len(reg)),
           "reliable_regime_rows": int(reg.reliable.sum()), "state_today": reg.attrs.get("today", {})}
    store.save_json(out, "macro", "macro_study.json")
    log.info("macro study: %s", out)
    return out
