"""Company events as news history (user 2026-12-16): what happened to a
company, from 2010, free.

Sources:
  SEC 8-K filings: every material event a US company must report, with the
    item codes (1.01 material agreement, 2.01 acquisition / sale completed,
    3.02 shares sold, 8.01 other events (often FDA decisions), ...).
    Today's companies come from `sec_filings`; the backtest's delisted
    companies are read once into `sec_8k_bt` (`collect_bt`).
  FDA (api.fda.gov, Drugs@FDA): approvals of new drugs (NDA / BLA original)
    and new uses (efficacy supplements), matched to companies by sponsor name.

Strength: an item code does not say how big the event was, so every event
gets the stock's 2-day move against the S&P 500 (`abn_2d`: close of the
next trading day / close before the filing day, minus SPY's). The text of
the filing is never read (that would cost money).
Strong event (`strong`): +5% over the market AND >= 3x the stock's usual
2-day move (median absolute 2-day return), so a volatile small stock needs
a bigger jump.
Table `company_events`: cik, date, source, kind, items, abn_2d, usual_2d, strong.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests

from . import store

log = logging.getLogger(__name__)

TABLE = "company_events"
START = "2009-06-01"
FDA_URL = "https://api.fda.gov/drug/drugsfda.json"
STRONG = 0.05        # a 2-day move of +5% over the market ...
STRONG_X = 3.0       # ... and at least 3x the stock's usual 2-day move = a strong event
# 8-K item -> kind (the first that applies, in this order)
KINDS = [("acquisition", {"2.01"}), ("deal", {"1.01"}), ("raise", {"3.02"}),
         ("other_event", {"8.01", "7.01"}), ("management", {"5.02"}), ("debt", {"2.03"}),
         ("results", {"2.02"})]


# ------------------------------------------------------------------ 8-K

def collect_bt(workers: int = 2) -> pd.DataFrame:
    """8-K list of the backtest's companies that are not in `sec_filings`
    (mostly delisted). Free, ~1,000 companies, a few minutes."""
    from .sources import sec
    have = set(store.load_table("sec_filings", columns=["cik"])["cik"])
    m = store.load_table("bt_cik_map", columns=["cik"]).dropna()
    todo = sorted(set(m["cik"].astype(int)) - have)
    log.info("8-K history: %d backtest companies to read from SEC", len(todo))
    out = []

    def one(cik):
        sub = sec.submissions(cik, max_age_hours=24 * 365)
        f = sec.filings_table(sub)
        return f[f["form"].isin(["8-K", "8-K/A"])]

    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(one, c): c for c in todo}
        for i, fut in enumerate(as_completed(futs)):
            try:
                out.append(fut.result())
            except Exception as e:
                log.warning("CIK %s: %s", futs[fut], e)
            if i % 200 == 0:
                log.info("  %d / %d", i, len(todo))
    df = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    store.save_table(df, "sec_8k_bt")
    log.info("8-K history saved: %d filings of %d companies", len(df), df["cik"].nunique() if len(df) else 0)
    return df


def _kind(items: str) -> str:
    s = set(str(items).split(","))
    for k, codes in KINDS:
        if s & codes:
            return k
    return "other"


def sec_events() -> pd.DataFrame:
    cols = ["cik", "form", "filingDate", "acceptanceDateTime", "items"]
    f = store.load_table("sec_filings", columns=cols)
    f = f[f["form"].eq("8-K")]
    if store.has_table("sec_8k_bt"):
        b = store.load_table("sec_8k_bt", columns=cols)
        f = pd.concat([f, b[b["form"].eq("8-K")]], ignore_index=True)
    f = f[f["filingDate"] >= START].drop_duplicates()
    # an 8-K with only 9.01 (exhibits) / 5.07 (votes) carries no event
    f["kind"] = f["items"].map(_kind)
    f = f[f["kind"].ne("other")]
    return pd.DataFrame({"cik": f["cik"].astype(int), "date": pd.to_datetime(f["filingDate"]),
                         "source": "8-K", "kind": f["kind"], "items": f["items"].astype(str),
                         "detail": ""})


# ------------------------------------------------------------------ FDA

# FDA sponsor names that are a subsidiary or a short form -> listed code
FDA_ALIASES = {
    "MERCK SHARP": "MRK", "MERCK AND CO": "MRK", "SCHERING": "MRK", "JANSSEN": "JNJ", "JOHNSON AND JOHNSON": "JNJ",
    "MCNEIL": "JNJ", "ETHICON": "JNJ", "TAKEDA": "TAK", "MILLENNIUM PHARMS": "TAK", "SANOFI": "SNY",
    "GENZYME": "SNY", "GLAXO": "GSK", "VIIV": "GSK", "ASTRAZENECA": "AZN", "WYETH": "PFE", "PFIZER": "PFE",
    "HOSPIRA": "PFE", "ELI LILLY": "LLY", "LILLY": "LLY", "BRISTOL MYERS": "BMY", "CELGENE": "CELG",
    "NOVO NORDISK": "NVO", "AMGEN": "AMGN", "GILEAD": "GILD", "REGENERON": "REGN", "VERTEX": "VRTX",
    "BIOGEN": "BIIB", "ABBVIE": "ABBV", "ABBOTT": "ABT", "ALLERGAN": "AGN", "TEVA": "TEVA", "MYLAN": "MYL",
    "VIATRIS": "VTRS", "BAXTER": "BAX", "ORGANON": "OGN", "JAZZ": "JAZZ", "SHIRE": "SHPG",
    "MALLINCKRODT": "MNK", "ENDO": "ENDP", "DR REDDYS": "RDY", "ALKERMES": "ALKS", "NOVARTIS": "NVS",
    "ALEXION": "ALXN", "INCYTE": "INCY", "BAUSCH": "BHC", "VALEANT": "BHC", "HORIZON": "HZNP",
    "SEAGEN": "SGEN", "SEATTLE GENETICS": "SGEN", "ALNYLAM": "ALNY", "BIOMARIN": "BMRN", "UNITED THERAP": "UTHR",
    "PF PRISM": "PFE", "MSD": "MRK", "NOVO": "NVO", "BRISTOL": "BMY", "PHARMACYCLICS": "ABBV",
    "NEUROCRINE": "NBIX", "IONIS": "IONS", "EXELIXIS": "EXEL", "ZOETIS": "ZTS",
}

def _fda_get(params: dict) -> dict:
    for i in range(5):
        r = requests.get(FDA_URL, params=params, timeout=60)
        if r.status_code == 404:          # no results
            return {"results": [], "meta": {"results": {"total": 0}}}
        if r.status_code == 200:
            return r.json()
        time.sleep(2 * (i + 1))
    r.raise_for_status()


def fda_collect(start_year: int = 2005) -> pd.DataFrame:
    """Approvals of new drugs and new uses (NDA / BLA), one row per approval."""
    rows = []
    for y in range(start_year, pd.Timestamp.today().year + 1):
        q = f"submissions.submission_status_date:[{y}0101 TO {y}1231]"
        skip, total = 0, None
        while total is None or skip < total:
            d = _fda_get({"search": q, "limit": 1000, "skip": skip})
            total = min(d["meta"]["results"]["total"], 25000)
            for a in d["results"]:
                app = a.get("application_number", "")
                if not app.startswith(("NDA", "BLA")):
                    continue        # generics (ANDA) are not company news
                brands = sorted({p.get("brand_name", "") for p in a.get("products", [])})
                for s in a.get("submissions", []):
                    dt = s.get("submission_status_date", "")
                    if s.get("submission_status") != "AP" or not dt.startswith(str(y)):
                        continue
                    cls = s.get("submission_class_code", "")
                    if s.get("submission_type") == "ORIG":
                        kind = "fda_new_drug"
                    elif cls == "EFFICACY":
                        kind = "fda_new_use"
                    else:
                        continue
                    rows.append({"application": app, "sponsor": a.get("sponsor_name", ""),
                                 "date": pd.Timestamp(dt), "kind": kind, "class": cls,
                                 "brand": ", ".join(b for b in brands if b)})
            skip += 1000
        log.info("FDA %d: %d approvals so far", y, len(rows))
    df = pd.DataFrame(rows).drop_duplicates()
    store.save_table(df, "fda_approvals")
    return df


FDA_ABBREV = {"PHARMS": "PHARMACEUTICALS", "PHARM": "PHARMACEUTICALS", "HLTHCARE": "HEALTHCARE",
              "THERAP": "THERAPEUTICS", "LABS": "LABORATORIES", "BIOPHARMS": "BIOPHARMACEUTICALS"}


def _expand(name: str) -> str:
    """FDA abbreviations (MADRIGAL PHARMS) -> the company's full words."""
    return " ".join(FDA_ABBREV.get(w, w) for w in str(name).upper().replace(".", " ").split())


def fda_events() -> pd.DataFrame:
    """FDA approvals matched to listed companies by the sponsor's name
    (the same name matching as the defense contracts)."""
    if not store.has_table("fda_approvals"):
        return pd.DataFrame()
    from .news_contracts import _companies, norm
    a = store.load_table("fda_approvals")
    comp = _companies().dropna(subset=["cik"])
    by_core = comp.set_index("core")[["cik", "first_price", "last_price"]]
    cores = sorted(by_core.index, key=len, reverse=True)
    cmap = store.load_table("bt_cik_map", columns=["code", "cik", "first_price", "last_price", "max_dv63"])
    cmap = cmap.dropna(subset=["cik"]).sort_values("max_dv63", ascending=False).drop_duplicates("code")
    alias_rows = {}
    for k, code in FDA_ALIASES.items():
        r = cmap[cmap["code"].eq(code)]
        if len(r):
            alias_rows[k] = r.iloc[0]
    hit, alias_hit = {}, {}
    for sp in a["sponsor"].dropna().unique():
        n = norm(_expand(sp))
        k = next((k for k in sorted(alias_rows, key=len, reverse=True) if n.startswith(k)), None)
        if k:
            alias_hit[sp] = k
            continue
        for core in cores:
            if n == core or (" " in core and n.startswith(core + " ")):
                hit[sp] = core
                break
    a["core"] = a["sponsor"].map(hit)
    b = a[a["sponsor"].isin(alias_hit)].copy()
    al = pd.DataFrame(alias_rows).T[["cik", "first_price", "last_price"]]
    b = b.join(al, on=b["sponsor"].map(alias_hit).rename("k")) if len(b) else b
    a = a.dropna(subset=["core"]).join(by_core, on="core")
    a = pd.concat([a, b], ignore_index=True)
    a["first_price"], a["last_price"] = pd.to_datetime(a["first_price"]), pd.to_datetime(a["last_price"])
    a = a[(a["date"] >= a["first_price"]) & (a["date"] <= a["last_price"] + pd.Timedelta(days=31))]
    log.info("FDA: %d of %d approvals matched to %d companies", len(a),
             len(store.load_table("fda_approvals")), a["cik"].nunique())
    return pd.DataFrame({"cik": a["cik"].astype(int), "date": a["date"], "source": "FDA",
                         "kind": a["kind"], "items": a["class"], "detail": a["brand"]})


# ------------------------------------------------------------------ reaction

def reactions(ev: pd.DataFrame) -> pd.Series:
    """2-day move vs SPY (close of the day after the event / close of the
    day before) and the stock's usual 2-day move, using the company's main
    listing (bt_prices, incl. delisted)."""
    m = store.load_table("bt_cik_map", columns=["code", "cik", "max_dv63"]).dropna(subset=["cik"])
    m = m.sort_values("max_dv63", ascending=False).drop_duplicates("cik")
    code_of = m.set_index(m["cik"].astype(int))["code"]
    p = store.load_table("bt_prices", columns=["date", "code", "adj_close"])
    p = p[p["code"].isin(set(code_of)) & (p["date"] >= pd.Timestamp(START) - pd.Timedelta(days=10))]
    p["code"] = p["code"].astype(str)
    p = p.dropna().sort_values(["code", "date"]).reset_index(drop=True)
    spy = store.load_table("bt_benchmarks", columns=["date", "code", "adj_close"])
    spy = spy[spy["code"].eq("SPY")].set_index("date")["adj_close"].sort_index()
    e = ev[["cik", "date"]].copy()
    e["code"] = e["cik"].map(code_of.astype(str))
    e = e.dropna(subset=["code"]).reset_index()
    out = pd.DataFrame(np.nan, index=ev.index, columns=["abn_2d", "usual_2d"])
    if e.empty:
        return out
    # the stock's usual 2-day move: median absolute 2-day return over its history
    r2 = p.groupby("code")["adj_close"].pct_change(2).abs()
    usual = r2.groupby(p["code"]).median()
    p["i"] = np.arange(len(p))
    # first trading day on or after the event
    e = e.sort_values("date")
    f = pd.merge_asof(e, p[["date", "code", "i"]].sort_values("date"), on="date", by="code",
                      direction="forward", tolerance=pd.Timedelta(days=7)).dropna(subset=["i"])
    i0 = f["i"].astype(int).to_numpy()
    ok = (i0 >= 1) & (i0 + 1 < len(p))
    f, i0 = f[ok], i0[ok]
    same = (p["code"].to_numpy()[i0 - 1] == f["code"].to_numpy()) & (p["code"].to_numpy()[i0 + 1] == f["code"].to_numpy())
    f, i0 = f[same], i0[same]
    px = p["adj_close"].to_numpy()
    r = px[i0 + 1] / px[i0 - 1] - 1
    d0, d1 = p["date"].to_numpy()[i0 - 1], p["date"].to_numpy()[i0 + 1]
    s0 = spy.reindex(pd.DatetimeIndex(d0), method="ffill").to_numpy()
    s1 = spy.reindex(pd.DatetimeIndex(d1), method="ffill").to_numpy()
    out.loc[f["index"].to_numpy(), "abn_2d"] = r - (s1 / s0 - 1)
    out.loc[f["index"].to_numpy(), "usual_2d"] = f["code"].map(usual).to_numpy()
    return out


def build() -> pd.DataFrame:
    ev = pd.concat([sec_events(), fda_events()], ignore_index=True)
    ev = ev.sort_values(["cik", "date"]).reset_index(drop=True)
    ev[["abn_2d", "usual_2d"]] = reactions(ev)
    ev["strong"] = (ev["abn_2d"] >= STRONG) & (ev["abn_2d"] >= STRONG_X * ev["usual_2d"])
    store.save_table(ev, TABLE)
    s = ev.groupby("kind").agg(n=("cik", "size"), median_move=("abn_2d", "median"),
                               strong_share=("strong", "mean"), measured=("abn_2d", lambda x: x.notna().mean()))
    log.info("Company events: %d (%d companies)\n%s", len(ev), ev["cik"].nunique(), s.round(3).to_string())
    return ev


def run(action: str | None) -> None:
    if action in (None, "all"):
        collect_bt()
        fda_collect()
        build()
    elif action == "bt":
        collect_bt()
    elif action == "fda":
        fda_collect()
    elif action == "build":
        build()
    elif action == "update":      # weekly in `daily`: recent FDA years + rebuild
        old = store.load_table("fda_approvals") if store.has_table("fda_approvals") else pd.DataFrame()
        y = pd.Timestamp.today().year - 1
        new = fda_collect(start_year=y)
        if len(old):
            new = pd.concat([old[old["date"].dt.year < y], new], ignore_index=True)
            store.save_table(new, "fda_approvals")
        build()
    else:
        raise SystemExit("events [all|bt|fda|build|update]")
