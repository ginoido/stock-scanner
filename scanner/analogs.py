"""Similar situations from the past: the chance and the time to reach our
value, and what made the price get there (user 2026-12-15).

For a stock below our value today, find the past cases (backtest, monthly
2010-2026, the same valuation code point in time) that looked most alike at
the time:
  - the gap to our value (weighted twice: it decides most of the outcome),
  - the certainty score,
  - valuation: free-cash-flow yield, earnings yield, price-to-book,
  - financial state: Altman Z, Piotroski F, return on equity, net margin,
  - growth (3-year revenue), moat score, size (market cap), beta,
  - the same sector (when it has enough cases).
Then report what happened to those cases:
  - share that reached the value within 6 / 12 / 24 months, half the gap
    within 12 months, and the median number of months it took;
  - WHY the price rose, for the cases that reached the value:
      market / sector  - the sector's return was at least half the stock's;
      earnings growth  - earnings or free cash flow up >= 20%;
      capital raise    - shares up >= 10% (new shares issued);
      buybacks         - shares down >= 5%;
      big contract     - US defense awards >= 5% of revenue in the window
                         (USAspending, 2015+; other contracts are not seen);
      acquired         - the company left the exchange with a gain;
      company events   - (2026-12-16, `events.py`) the price jumped >= 5% over
                         the market and >= 3x its usual 2-day move in the
                         2 days of a company event, covering >= 1/3 of
                         the rise needed to reach the value:
                         deal (8-K 1.01 agreement / 2.01 acquisition done),
                         fda (FDA approval of a new drug or a new use),
                         company_news (8-K 8.01 / 7.01 other events);
      re-rating only   - none of the above: the market just paid more.
Out-of-sample test (five caution rules): the past cases come only from
dates whose outcome was known before the test year; tested 2019-2024 against
the existing reach model (gradient boosting) and their average.

    python -m scanner analogs build   # outcomes + drivers of every past case (~10 min)
    python -m scanner analogs test    # out-of-sample test -> report
    python -m scanner analogs apply   # today's stocks -> valuation_latest
"""
from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd

from . import store

log = logging.getLogger(__name__)

TABLE = "bt_analog_cases"
K = 150                      # neighbours per stock
MIN_SECTOR_POOL = 3000       # same sector only when it has this many past cases
SPLIT_YEAR = 2019
# feature -> (transform, weight)
FEATURES = {
    "log_gap": 2.0, "certainty_score": 1.0, "fcf_yield": 1.0, "earnings_yield": 1.0, "log_pb": 1.0,
    "altman_z": 1.0, "piotroski_f": 1.0, "roe": 1.0, "net_margin_3y": 1.0, "revenue_cagr_3y": 1.0,
    "moat_score": 0.5, "log_mcap": 1.0, "beta_raw": 0.5,
}
DRIVERS = ["market", "earnings", "raise", "buyback", "contract", "acquired", "deal", "fda", "company_news",
           "rerating"]
EVENT_SHARE = 1 / 3   # an event's 2-day jump must be >= 1/3 of the needed rise (2026-12-16:
                      # reached vs not reached: deals 6.6% vs 2.3%, other news 19.9% vs 5.6%;
                      # any strong jump: 11.2% vs 8.9%, 32% vs 25%, close to noise)
EVENT_DRIVERS = {"deal": {"deal", "acquisition"}, "fda": {"fda_new_drug", "fda_new_use"},
                 "company_news": {"other_event"}}
DRIVER_HE = {"market": "עלייה כללית של השוק / הענף", "earnings": "צמיחה ברווחים או בתזרים",
             "raise": "גיוס הון (הנפקת מניות)", "buyback": "קניה חוזרת של מניות",
             "contract": "חוזה גדול (ביטחון)", "acquired": "החברה נרכשה",
             "deal": "עסקה או רכישה (המניה קפצה ביום ההודעה)",
             "fda": "אישור תרופה ב-FDA (המניה קפצה ביום ההודעה)",
             "company_news": "הודעה חשובה של החברה (המניה קפצה ביום ההודעה)",
             "rerating": "השוק פשוט שילם יותר (בלי שינוי בעסק)"}
HORIZONS = (6, 12, 24)


# ------------------------------------------------------------------ features

def _features(v: pd.DataFrame) -> pd.DataFrame:
    x = pd.DataFrame(index=v.index)
    x["log_gap"] = np.log1p(v["gap"].clip(lower=-0.99))
    x["log_pb"] = np.log(v["pb"].where(v["pb"] > 0)).clip(-3, 4)
    x["log_mcap"] = np.log(v["market_cap"].where(v["market_cap"] > 0))
    for c in FEATURES:
        if c not in x:
            x[c] = pd.to_numeric(v.get(c), errors="coerce")
    x["altman_z"] = x["altman_z"].clip(-5, 15)
    x["roe"] = x["roe"].clip(-1, 1)
    x["net_margin_3y"] = x["net_margin_3y"].clip(-1, 1)
    x["revenue_cagr_3y"] = x["revenue_cagr_3y"].clip(-0.5, 1)
    x["fcf_yield"] = x["fcf_yield"].clip(-0.5, 0.5)
    x["earnings_yield"] = x["earnings_yield"].clip(-0.5, 0.5)
    return x[list(FEATURES)]


def _scale(pool: pd.DataFrame, *others: pd.DataFrame):
    """z-scores with the pool's median / IQR (robust), NaN -> 0 (= typical),
    times the feature weights."""
    med = pool.median()
    iqr = (pool.quantile(0.75) - pool.quantile(0.25)).replace(0, 1)
    w = pd.Series(FEATURES)
    f = lambda d: (((d - med) / iqr).clip(-5, 5).fillna(0) * w).to_numpy(dtype="float32")
    return [f(pool)] + [f(o) for o in others]


# ------------------------------------------------------------------ outcomes

def _months_to_reach(v: pd.DataFrame) -> pd.Series:
    """Months until the weekly close (split-adjusted, 3-week median, same
    security) first reached the value; NaN = not within 24 months or unknown."""
    w = store.load_table("bt_prices_week", columns=["cik", "code", "date", "close", "split_index"])
    w = w.sort_values(["cik", "date"]).reset_index(drop=True)
    w["px"] = w["close"] * w["split_index"]
    w["px"] = w.groupby(["cik", "code"])["px"].transform(lambda x: x.rolling(3, center=True, min_periods=1).median())
    out = pd.Series(np.nan, index=v.index)
    groups = {k: g for k, g in w.groupby("cik")}
    for cik, rows in v.groupby("cik"):
        g = groups.get(cik)
        if g is None:
            continue
        d, px, code = g["date"].values, g["px"].values, g["code"].values
        for i, r in rows.iterrows():
            k0 = np.searchsorted(d, np.datetime64(r["as_of"]), side="right") - 1
            if k0 < 0 or not px[k0] > 0:
                continue
            k1 = np.searchsorted(d, np.datetime64(r["as_of"] + pd.DateOffset(months=24)), side="right")
            seg, seg_code = px[k0 + 1:k1], code[k0 + 1:k1]
            same = seg_code == code[k0]
            if not same.all():
                seg = seg[:np.argmin(same)]
            hit = np.nonzero(seg >= px[k0] * (1 + r["gap"]))[0]
            if len(hit):
                days = (d[k0 + 1 + hit[0]] - d[k0]) / np.timedelta64(1, "D")
                out.at[i] = days / 30.44
    return out


def _drivers(v: pd.DataFrame) -> pd.DataFrame:
    """Why the price moved, over 12 months (24 when the value was reached
    after month 12). Uses the same company's backtest row at the window's end."""
    nxt = v[["cik", "as_of", "market_cap", "price", "earnings_yield", "fcf_yield"]].copy()
    out = pd.DataFrame(False, index=v.index, columns=DRIVERS)
    h = np.where(v["months_to_reach"] > 12, 24, 12)
    for hh in (12, 24):
        sel = h == hh
        a = v.loc[sel, ["cik", "as_of", "market_cap", "price", "earnings_yield", "fcf_yield",
                        f"ret_{hh}m", f"sector_{hh}m", f"delisted_before_{hh}m"]].copy()
        a["as_of_end"] = (a["as_of"] + pd.DateOffset(months=hh)) + pd.offsets.MonthEnd(0)
        b = nxt.rename(columns={"as_of": "as_of_end", "market_cap": "mc1", "price": "px1",
                                "earnings_yield": "ey1", "fcf_yield": "fy1"})
        m = a.reset_index().merge(b, on=["cik", "as_of_end"], how="left").set_index("index")
        ret, sec = m[f"ret_{hh}m"], m[f"sector_{hh}m"]
        sh0, sh1 = m["market_cap"] / m["price"], m["mc1"] / m["px1"]
        e0, e1 = m["earnings_yield"] * m["market_cap"], m["ey1"] * m["mc1"]
        f0, f1 = m["fcf_yield"] * m["market_cap"], m["fy1"] * m["mc1"]
        d = pd.DataFrame(index=m.index)
        d["acquired"] = m[f"delisted_before_{hh}m"].fillna(False).astype(bool) & (ret > 0)
        d["market"] = (ret > 0) & (sec > 0) & (sec >= 0.5 * ret)
        d["earnings"] = ((e0 > 0) & (e1 >= 1.2 * e0)) | ((f0 > 0) & (f1 >= 1.2 * f0))
        d["raise"] = sh1 >= 1.10 * sh0
        d["buyback"] = sh1 <= 0.95 * sh0
        d["contract"] = False
        out.loc[d.index, [c for c in DRIVERS if c in d]] = d.fillna(False).astype(bool)
    # big defense contracts in the window (USAspending, matched to the company)
    if store.has_table("news_contracts_matched"):
        c = store.load_table("news_contracts_matched", columns=["cik", "start_date", "size_vs_revenue"])
        c = c.dropna(subset=["cik", "size_vs_revenue"])
        c["cik"] = c["cik"].astype(int)
        c["start_date"] = pd.to_datetime(c["start_date"], errors="coerce")
        cc = {k: g for k, g in c.groupby("cik")}
        for i, r in v[v["cik"].isin(cc)].iterrows():
            g = cc[r["cik"]]
            end = r["as_of"] + pd.DateOffset(months=int(h[v.index.get_loc(i)]))
            s = g.loc[(g["start_date"] > r["as_of"]) & (g["start_date"] <= end), "size_vs_revenue"].sum()
            out.at[i, "contract"] = s >= 0.05
    # company events with a strong 2-day jump in the window (8-K, FDA)
    if store.has_table("company_events"):
        e = store.load_table("company_events", columns=["cik", "date", "kind", "abn_2d", "strong"])
        e = e[e["strong"].fillna(False).astype(bool)]
        ends = v["as_of"] + pd.to_timedelta(np.where(h == 24, 730, 365), unit="D")
        a = pd.DataFrame({"cik": v["cik"].astype(int), "as_of": v["as_of"], "end": ends,
                          "need": v["gap"], "row": v.index})
        m = a.merge(e[["cik", "date", "kind", "abn_2d"]], on="cik")
        # the jump must cover at least EVENT_SHARE of the rise needed to reach the value
        m = m[(m["date"] > m["as_of"]) & (m["date"] <= m["end"]) & (m["abn_2d"] >= EVENT_SHARE * m["need"])]
        for drv, kinds in EVENT_DRIVERS.items():
            out.loc[m.loc[m["kind"].isin(kinds), "row"].unique(), drv] = True
    out["rerating"] = ~out[["market", "earnings", "acquired", "contract", "deal", "fda", "company_news"]].any(axis=1)
    return out


def build() -> pd.DataFrame:
    """Every past case below our value: features, outcomes and drivers."""
    v = store.load_table("bt_returns")
    from .backtest import value_gap
    v["gap"] = value_gap(v)     # gap to the weighted value (2026-12-16)
    v = v[(v["gap"] > 0) & v["rankable"].fillna(False).astype(bool)
          & (v["as_of"] >= "2010-01-01")].reset_index(drop=True)
    log.info("Analog cases: %d", len(v))
    v["months_to_reach"] = _months_to_reach(v)
    last = store.load_table("bt_prices_week", columns=["date"])["date"].max()
    for h in HORIZONS:
        known = v["as_of"] + pd.DateOffset(months=h) <= last
        v[f"reach_{h}m"] = np.where(known, (v["months_to_reach"] <= h).astype(float), np.nan)
    dr = _drivers(v)
    for c in DRIVERS:
        v[f"why_{c}"] = dr[c]
    keep = ["as_of", "cik", "code", "name", "sector", "upside", "gap", "certainty_grade", "decision",
            "market_cap", "pb", "fcf_yield", "earnings_yield", "altman_z", "piotroski_f", "roe",
            "net_margin_3y", "revenue_cagr_3y", "moat_score", "beta_raw", "certainty_score",
            "months_to_reach", "reach_6m", "reach_12m", "reach_24m", "half_gap_12m", "ret_12m", "ret_24m",
            "sector_12m"] + [f"why_{c}" for c in DRIVERS]
    out = v[[c for c in keep if c in v]]
    store.save_table(out, TABLE)
    r = out[out["reach_24m"] == 1]
    log.info("Analog cases saved: %d; reached in 24 m %.1f%%; why (reached): %s", len(out),
             100 * out["reach_24m"].mean(), {c: round(float(r[f"why_{c}"].mean()), 3) for c in DRIVERS})
    return out


# ------------------------------------------------------------------ matching

MAX_PER_COMPANY = 2   # one company's consecutive months are near copies: at most 2 of them


def _neighbours(pool: pd.DataFrame, query: pd.DataFrame, k: int = K) -> np.ndarray:
    """Indices (into pool) of the k nearest cases per query row (at most
    MAX_PER_COMPANY per company; same sector when it has enough cases)."""
    wide = _neighbours_raw(pool, query, 5 * k)
    ciks = pool["cik"].to_numpy()
    idx = np.zeros((len(query), k), dtype=np.int64)
    for i, row in enumerate(wide):
        c = ciks[row]
        order = pd.Series(c).groupby(c).cumcount().to_numpy()
        keep = row[order < MAX_PER_COMPANY][:k]
        if len(keep) < k:   # rare: fill with the nearest ones left out
            keep = np.concatenate([keep, row[order >= MAX_PER_COMPANY][:k - len(keep)]])
        idx[i] = keep
    return idx


def _neighbours_raw(pool: pd.DataFrame, query: pd.DataFrame, k: int) -> np.ndarray:
    from sklearn.neighbors import NearestNeighbors
    xp, xq = _scale(_features(pool), _features(query))
    idx = np.zeros((len(query), k), dtype=np.int64)
    done = np.zeros(len(query), dtype=bool)
    psec, qsec = pool["sector"].astype(str).values, query["sector"].astype(str).values
    for s in np.unique(qsec):
        pm = np.nonzero(psec == s)[0]
        qm = np.nonzero(qsec == s)[0]
        if len(pm) < MIN_SECTOR_POOL:
            continue
        nn = NearestNeighbors(n_neighbors=k).fit(xp[pm])
        idx[qm] = pm[nn.kneighbors(xq[qm], return_distance=False)]
        done[qm] = True
    if (~done).any():
        nn = NearestNeighbors(n_neighbors=k).fit(xp)
        idx[~done] = nn.kneighbors(xq[~done], return_distance=False)
    return idx


def _summarise(pool: pd.DataFrame, idx: np.ndarray) -> pd.DataFrame:
    out = {}
    for h in HORIZONS:
        y = pool[f"reach_{h}m"].to_numpy()[idx]
        out[f"analog_p_reach_{h}m"] = np.nanmean(y, axis=1)
    hg = pool["half_gap_12m"].to_numpy(dtype=float)[idx]
    out["analog_p_half_gap_12m"] = np.nanmean(hg, axis=1)
    mt = pool["months_to_reach"].to_numpy()[idx]
    out["analog_months_median"] = np.nanmedian(np.where(mt <= 24, mt, np.nan), axis=1)
    reached = pool["reach_24m"].to_numpy()[idx] == 1
    for c in DRIVERS:
        if f"why_{c}" not in pool:      # cases table built before this driver existed
            out[f"analog_why_{c}"] = np.full(len(idx), np.nan)
            continue
        w = pool[f"why_{c}"].to_numpy()[idx] & reached
        out[f"analog_why_{c}"] = w.sum(axis=1) / np.maximum(reached.sum(axis=1), 1)
    out["analog_n"] = np.isfinite(pool["reach_24m"].to_numpy()[idx]).sum(axis=1)
    return pd.DataFrame(out)


def test() -> dict:
    """Out of sample: past cases with 24-month outcomes known before
    SPLIT_YEAR; test cases from SPLIT_YEAR on. Compared with the reach model
    (same features and split as backtest.calibrate) and the average of both."""
    import warnings
    from sklearn.isotonic import IsotonicRegression
    from sklearn.metrics import brier_score_loss, roc_auc_score
    from . import backtest as B
    a = store.load_table(TABLE)
    split = pd.Timestamp(f"{SPLIT_YEAR}-01-01")
    pool = a[a["as_of"] < split - pd.DateOffset(months=24)].reset_index(drop=True)
    te = a[a["as_of"] >= split].reset_index(drop=True)
    idx = _neighbours(pool, te)
    s = _summarise(pool, idx)
    rep = {"pool_rows": len(pool), "test_rows": len(te), "k": K}
    v = store.load_table("bt_returns")
    v["gap"] = B.value_gap(v)
    v = v[v["rankable"] & (v["as_of"] >= "2012-01-01") & (v["gap"] > 0)].reset_index(drop=True)
    for h in (12, 24):
        y = te[f"reach_{h}m"]
        ok = y.notna().values
        pa = s[f"analog_p_reach_{h}m"].values
        # the model, trained as in backtest.calibrate (reach target)
        vv = v[v[f"reach_value_{h}m"].notna()].reset_index(drop=True)
        X = B.features(vv)
        tr = (vv["as_of"] < split - pd.DateOffset(months=h)).values
        cut = vv.loc[tr, "as_of"].quantile(0.67)
        fit, cal = tr & (vv["as_of"] <= cut).values, tr & (vv["as_of"] > cut).values
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            mdl = B._model().fit(X[fit], vv[f"reach_value_{h}m"][fit])
            iso = IsotonicRegression(out_of_bounds="clip", y_min=0.02, y_max=0.98).fit(
                mdl.predict_proba(X[cal])[:, 1], vv[f"reach_value_{h}m"][cal])
        key = ["cik", "as_of"]
        tt = te[key].merge(vv[key].assign(_r=np.arange(len(vv))), on=key, how="left")["_r"]
        has = tt.notna().values & ok
        pm = np.full(len(te), np.nan)
        pm[has] = iso.predict(mdl.predict_proba(X.iloc[tt[has].astype(int).values])[:, 1])
        both = has & np.isfinite(pa)
        yt = y.values[both]
        res = {}
        for name, p in (("analogs", pa[both]), ("model", pm[both]), ("average", (pa[both] + pm[both]) / 2),
                        ("gap_only", -te["gap"].values[both])):
            res[name] = {"auc": round(float(roc_auc_score(yt, p)), 4)}
            if name != "gap_only":
                res[name]["brier"] = round(float(brier_score_loss(yt, p)), 4)
                q = pd.qcut(pd.Series(p).rank(method="first"), 5, labels=False)
                res[name]["by_quintile"] = [{"pred": round(float(p[q == i].mean()), 3),
                                             "actual": round(float(yt[q == i].mean()), 3)} for i in range(5)]
        # the cases that matter most: a big gap (>= 50%, like "cheap")
        big = te["gap"].values[both] >= 0.5
        res["big_gap"] = {"n": int(big.sum()), "base_rate": round(float(yt[big].mean()), 4)}
        for name, p in (("analogs", pa[both]), ("model", pm[both]), ("average", (pa[both] + pm[both]) / 2)):
            res["big_gap"][name] = {"auc": round(float(roc_auc_score(yt[big], p[big])), 4),
                                    "brier": round(float(brier_score_loss(yt[big], p[big])), 4),
                                    "mean_pred": round(float(p[big].mean()), 4)}
        res["n"] = int(both.sum())
        res["base_rate"] = round(float(yt.mean()), 4)
        te[f"p_analog_{h}m"], te[f"p_model_{h}m"] = pa, pm
        rep[f"reach_{h}m"] = res
        log.info("Analogs test %dm (n %d, base %.3f): %s", h, both.sum(), yt.mean(),
                 {k: (v_["auc"], v_.get("brier")) for k, v_ in res.items() if isinstance(v_, dict) and "auc" in v_})
    # months: median predicted vs actual among test cases that reached within 24 m
    r = te["months_to_reach"] <= 24
    rep["months"] = {"pred_median": round(float(np.nanmedian(s.loc[r, "analog_months_median"])), 1),
                     "actual_median": round(float(te.loc[r, "months_to_reach"].median()), 1),
                     "corr": round(float(pd.Series(s.loc[r, "analog_months_median"].values)
                                         .corr(pd.Series(te.loc[r, "months_to_reach"].values), method="spearman")), 3)}
    # drivers: do the analogs' reasons match what happened in the test cases?
    rr = te["reach_24m"] == 1
    rep["drivers_test_actual"] = {c: round(float(te.loc[rr, f"why_{c}"].mean()), 3) for c in DRIVERS}
    rep["drivers_test_predicted"] = {c: round(float(s.loc[rr, f"analog_why_{c}"].mean()), 3) for c in DRIVERS}
    path = store.raw_path("backtest", "report_analogs.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    json.dump(rep, open(path, "w"), indent=1, default=str)
    log.info("Analogs report: %s", path)
    # out-of-sample predictions per test case, for later checks (catalysts)
    te["p_months"] = s["analog_months_median"].values
    store.save_table(te[["cik", "as_of", "upside", "gap", "months_to_reach", "reach_12m", "reach_24m",
                         "p_analog_12m", "p_model_12m", "p_analog_24m", "p_model_24m", "p_months"]], "bt_analog_oos")
    return rep


def apply(snap: pd.DataFrame | None = None, save: bool = True) -> pd.DataFrame:
    """Today's stocks below our value -> analog_* columns + 3 closest past cases."""
    s = store.load_table("valuation_latest") if snap is None else snap
    if not store.has_table(TABLE):
        return s
    a = store.load_table(TABLE)
    pool = a[a["reach_24m"].notna()].reset_index(drop=True)
    from .backtest import value_gap
    s["gap"] = value_gap(s)
    q = s[s["gap"] > 0].copy()
    for c in [c for c in s.columns if c.startswith("analog_")]:
        s = s.drop(columns=c)
    if q.empty:
        return s
    idx = _neighbours(pool, q.reset_index(drop=True))
    res = _summarise(pool, idx)
    res.index = q.index
    ex = []
    for row in idx:
        seen, pick = set(), []
        for j in row:   # the 3 closest, one per company
            if pool.at[j, "cik"] not in seen:
                seen.add(pool.at[j, "cik"])
                pick.append(j)
            if len(pick) == 3:
                break
        ex.append("; ".join(f"{pool.at[j, 'name']} {pool.at[j, 'as_of']:%Y-%m}: "
                            + (f"הגיעה לשווי אחרי {pool.at[j, 'months_to_reach']:.0f} חודשים"
                               if pool.at[j, "months_to_reach"] <= 24 else "לא הגיעה בתוך שנתיים")
                            for j in pick))
    res["analog_examples"] = ex
    top = res[[f"analog_why_{c}" for c in DRIVERS]].fillna(-1).idxmax(axis=1).str.replace("analog_why_", "")
    res["analog_main_reason"] = top.map(DRIVER_HE).where(res["analog_p_reach_24m"] > 0)
    s = s.join(res)
    # final chance = average of the reach model and the analogs: the best of
    # the three out of sample (2019-2024), most of all for big gaps (>= 50%:
    # AUC 0.71 / 0.69 vs 0.69 / 0.65 model, 0.69 / 0.68 analogs; 12 / 24 m)
    for h in (12, 24):
        m = s.get(f"p_reach_value_{h}m")
        a_ = s[f"analog_p_reach_{h}m"]
        s[f"p_reach_final_{h}m"] = ((m + a_) / 2).where(m.notna(), a_) if m is not None else a_
    if save and snap is None:
        store.save_table(s, "valuation_latest")
    log.info("Analogs applied to %d stocks; median chance to reach in 12 m %.1f%%, months %.1f", len(res),
             100 * res["analog_p_reach_12m"].median(), res["analog_months_median"].median())
    return s


def run(action: str = "all") -> None:
    if action in ("build", "all"):
        build()
    if action in ("test", "all"):
        test()
    if action in ("apply", "all"):
        apply()
