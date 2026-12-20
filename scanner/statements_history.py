"""Statements by influential people, from the SOURCE itself (page 4, user
2026-12-18/20): "check the history of speeches and posts by people whose
words move the market, and whether after a statement on a sector the stocks
went on moving".

Unlike news_speakers.py (which looked at NEWS TITLES about a speaker), this
module reads what was actually said:
  - Truth Social posts of Donald Trump, Feb 2022 .. today (trumpstruth.org
    archive, full text).                                      -> stmt_truth
  - Every presidential document 2009 .. today (govinfo, Compilation of
    Presidential Documents: remarks, interviews, statements, orders of
    Obama / Trump / Biden / Trump; with govinfo's subject topics).
                                                              -> stmt_presdocs
  - Interviews on YouTube of influential business people 2019 .. today
    (search "<name> interview <year>", title must name the person; auto
    captions as text).                                        -> stmt_interviews

A statement is about a sector when its text matches the sector's words
(config/stmt_sectors.csv; long texts need several matches). Each sector has
a sector ETF (EODHD prices, table stmt_etf_prices). Event = the first
statement of a source on a sector after >= GAP_DAYS trading days without one
("new talk"). Day 0: posts by their New York time (after 16:00 -> next
trading day); documents and videos have only a date, so day 0 = that day and
the next one. Abnormal return = ETF minus SPY. Continuation = sign(day 0) x
abnormal return after day 0 (days 1-5 / 6-20 / 21-60): > 0 = the move went on,
< 0 = it reversed. Baseline = the same numbers for ALL trading days of the
same ETFs (what a random day looks like).

Free (no Claude). Report: data/raw/checks/statements_test.json.
python -m scanner statements [truth|presdocs|interviews|prices|test|all]
"""
from __future__ import annotations

import base64
import html as htmlmod
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

from . import store
from .settings import ROOT

log = logging.getLogger(__name__)

UA = {"User-Agent": "Mozilla/5.0 (research bot)"}
TRUTH = "https://www.trumpstruth.org"
GOVINFO = "https://www.govinfo.gov"
PRES_YEARS = range(2009, 2027)
GAP_DAYS = 20             # trading days without talk before a "new" statement
MIN_HITS = {"truth": 1, "presdocs": 3, "interviews": 3}
WINDOWS_EXACT = {"d0": (0, 0), "d1_5": (1, 5), "d6_20": (6, 20), "d21_60": (21, 60)}
WINDOWS_DATE = {"d0": (0, 1), "d1_5": (2, 5), "d6_20": (6, 20), "d21_60": (21, 60)}
PERIODS = [("2009-2016", "2009-01-01", "2016-12-31"), ("2017-2020", "2017-01-01", "2020-12-31"),
           ("2021-2024", "2021-01-01", "2024-12-31"), ("2025-2026", "2025-01-01", "2026-12-31")]

# key: (Hebrew name, YouTube search name, word that must be in the title)
PEOPLE = {
    "musk": ("אילון מאסק", "Elon Musk", "Musk"),
    "huang": ("ג'נסן הואנג", "Jensen Huang", "Huang"),
    "altman": ("סם אלטמן", "Sam Altman", "Altman"),
    "zuckerberg": ("מארק צוקרברג", "Mark Zuckerberg", "Zuckerberg"),
    "bezos": ("ג'ף בזוס", "Jeff Bezos", "Bezos"),
    "nadella": ("סאטיה נאדלה", "Satya Nadella", "Nadella"),
    "pichai": ("סונדאר פיצ'אי", "Sundar Pichai", "Pichai"),
    "cook": ("טים קוק", "Tim Cook", "Cook"),
    "lisa_su": ("ליסה סו", "Lisa Su", "Lisa Su"),
    "buffett": ("וורן באפט", "Warren Buffett", "Buffett"),
    "dimon": ("ג'יימי דיימון", "Jamie Dimon", "Dimon"),
    "fink": ("לארי פינק", "Larry Fink", "Fink"),
    "dalio": ("ריי דאליו", "Ray Dalio", "Dalio"),
    "cathie_wood": ("קתי ווד", "Cathie Wood", "Wood"),
    "ackman": ("ביל אקמן", "Bill Ackman", "Ackman"),
    "son": ("מסאיושי סון", "Masayoshi Son", "Son"),
    "griffin": ("קן גריפין", "Ken Griffin", "Griffin"),
    "druckenmiller": ("סטנלי דרוקנמילר", "Stanley Druckenmiller", "Druckenmiller"),
}
INTERVIEW_YEARS = range(2019, 2027)
PER_YEAR = 10


def sectors() -> pd.DataFrame:
    return pd.read_csv(ROOT / "config" / "stmt_sectors.csv")


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", htmlmod.unescape(text)).strip()


# ---------------------------------------------------------------- Truth Social
def fetch_truth() -> pd.DataFrame:
    """All posts, oldest first, following the archive's own cursor."""
    rows, url, n = [], f"{TRUTH}/?sort=asc&per_page=100", 0
    if store.has_table("stmt_truth"):
        old = store.load_table("stmt_truth")
        last = old["time"].max()
        cur = {"status_created_at": last.strftime("%Y-%m-%d %H:%M:%S"), "_pointsToNextItems": True}
        url = (f"{TRUTH}/?sort=asc&per_page=100&cursor="
               + base64.b64encode(json.dumps(cur, separators=(",", ":")).encode()).decode())
        rows = old.to_dict("records")
    s = requests.Session()
    while url:
        for attempt in range(5):
            try:
                r = s.get(url, headers=UA, timeout=60)
                if r.status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(5 * (attempt + 1))
        else:
            log.warning("truth: giving up at %s", url)
            break
        t = r.text
        before = rows[-1]["time"] if rows else ""
        for blk in t.split('<div class="status" data-status-url="')[1:]:
            sid = blk.split('"', 1)[0].rsplit("/", 1)[-1]
            dt = re.search(r'<time datetime="([^"]+)"', blk)
            body = re.search(r'<div class="status__content"[^>]*>(.*?)</div>', blk, re.S)
            if dt:
                rows.append({"id": sid, "time": dt.group(1), "text": _clean(body.group(1) if body else "")})
        nxt = re.search(r'href="([^"]*cursor=[^"]+)"[^>]*>\s*(?:Next|<i class="fa-solid fa-(?:chevron|arrow)-right)', t)
        if not nxt:
            cands = re.findall(r'href="([^"]*cursor=[^"]+)"', t)
            nxt_url = None
            for c in cands:  # the cursor that points to the next (later) items
                tok = htmlmod.unescape(c).split("cursor=")[1].split("&")[0]
                try:
                    d = json.loads(base64.b64decode(tok + "=" * (-len(tok) % 4)))
                except Exception:
                    continue
                if d.get("_pointsToNextItems"):
                    nxt_url = htmlmod.unescape(c)
            url = nxt_url
        else:
            url = htmlmod.unescape(nxt.group(1))
        n += 1
        if rows and before and _ts(rows[-1]["time"]) <= _ts(before):
            break  # past the newest post the archive's links go back in time
        if n % 25 == 0:
            log.info("truth: %d pages, %d posts, last %s", n, len(rows), rows[-1]["time"] if rows else "")
            _save_truth(rows)
        time.sleep(0.5)
    return _save_truth(rows)


def _ts(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t.tz_convert(None) if t.tzinfo else t


def _save_truth(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_localize(None)
    df = df.drop_duplicates("id").sort_values("time").reset_index(drop=True)
    store.save_table(df, "stmt_truth")
    return df


# ------------------------------------------------------- presidential documents
def _pres_one(s: requests.Session, pkg: str) -> dict | None:
    out = {"pkg": pkg}
    for attempt in range(4):
        try:
            m = s.get(f"{GOVINFO}/metadata/pkg/{pkg}/mods.xml", headers=UA, timeout=60)
            if m.status_code == 200:
                break
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    else:
        return None
    x = m.text
    d = re.search(r"<dateIssued[^>]*>([^<]+)<", x)
    title = re.search(r"<title>([^<]*)</title>", x)
    out["date"] = d.group(1) if d else None
    out["title"] = _clean(title.group(1)) if title else ""
    out["topics"] = "; ".join(_clean(t) for t in re.findall(r"<topic>([^<]*)</topic>", x))
    try:
        h = s.get(f"{GOVINFO}/content/pkg/{pkg}/html/{pkg}.htm", headers=UA, timeout=60)
        text = _clean(h.text) if h.status_code == 200 else ""
    except requests.RequestException:
        text = ""
    pres = re.search(r"Administration of ([A-Z][\w. ]+?), \d{4}", text)
    out["president"] = pres.group(1).strip() if pres else ""
    out["text"] = text
    return out


def fetch_presdocs(years=PRES_YEARS, workers: int = 4) -> pd.DataFrame:
    have = store.load_table("stmt_presdocs") if store.has_table("stmt_presdocs") else pd.DataFrame()
    done = set(have["pkg"]) if not have.empty else set()
    s = requests.Session()
    pkgs = []
    for y in years:
        r = s.get(f"{GOVINFO}/sitemap/DCPD_{y}_sitemap.xml", headers=UA, timeout=60)
        if r.status_code != 200:
            log.warning("presdocs: no sitemap for %s", y)
            continue
        pkgs += [p for p in re.findall(r"details/(DCPD-\d+)", r.text) if p not in done]
    log.info("presdocs: %d new documents", len(pkgs))
    rows = have.to_dict("records") if not have.empty else []
    with ThreadPoolExecutor(workers) as ex:
        for i, res in enumerate(ex.map(lambda p: _pres_one(s, p), pkgs), 1):
            if res:
                rows.append(res)
            if i % 500 == 0:
                log.info("presdocs: %d / %d", i, len(pkgs))
                store.save_table(pd.DataFrame(rows), "stmt_presdocs")
    df = pd.DataFrame(rows)
    store.save_table(df, "stmt_presdocs")
    return df


# ---------------------------------------------------------- YouTube interviews
def fetch_interviews(people=None, years=INTERVIEW_YEARS) -> pd.DataFrame:
    import yt_dlp
    from youtube_transcript_api import YouTubeTranscriptApi

    have = store.load_table("stmt_interviews") if store.has_table("stmt_interviews") else pd.DataFrame()
    seen = set(have["video"]) if not have.empty else set()
    done_q = set(zip(have["person"], have["query_year"])) if not have.empty else set()
    rows = have.to_dict("records") if not have.empty else []
    api = YouTubeTranscriptApi()
    opts = {"quiet": True, "skip_download": True, "ignoreerrors": True, "no_warnings": True}
    for key in people or PEOPLE:
        he, name, must = PEOPLE[key]
        for y in years:
            if (key, y) in done_q:
                continue
            with yt_dlp.YoutubeDL({**opts, "extract_flat": True}) as ydl:
                res = ydl.extract_info(f"ytsearch{PER_YEAR * 3}:{name} interview {y}", download=False) or {}
            cands = [e for e in res.get("entries") or [] if e and must.lower() in (e.get("title") or "").lower()]
            got = 0
            for e in cands:
                if got >= PER_YEAR:
                    break
                vid = e["id"]
                if vid in seen:
                    continue
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False) or {}
                up = info.get("upload_date") or ""
                if not up.startswith(str(y)):
                    continue
                try:
                    tr = api.fetch(vid)
                    text = " ".join(x.text for x in tr)
                except Exception as ex:  # no captions / blocked
                    log.info("interviews: no captions %s (%s)", vid, type(ex).__name__)
                    text = ""
                seen.add(vid)
                got += 1
                rows.append({"person": key, "query_year": y, "video": vid, "date": up,
                             "title": info.get("title") or "", "channel": info.get("channel") or "",
                             "duration": info.get("duration"), "text": text})
                time.sleep(1.0)
            if not got:  # remember the empty search too
                rows.append({"person": key, "query_year": y, "video": f"none-{key}-{y}", "date": "",
                             "title": "", "channel": "", "duration": None, "text": ""})
            store.save_table(pd.DataFrame(rows), "stmt_interviews")
            log.info("interviews: %s %d -> %d videos", key, y, got)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ ETF prices
def fetch_prices() -> pd.DataFrame:
    from .sources import eodhd
    codes = sorted(set(sectors()["etf"]) | {"SPY"})
    out = []
    for c in codes:
        path = f"eod/{c}" if "." in c else f"eod/{c}.US"
        rows = eodhd.get(path, **{"from": "2008-01-01"}) or []
        df = pd.DataFrame(rows)
        if df.empty:
            log.warning("prices: nothing for %s", c)
            continue
        df["code"] = c
        out.append(df[["date", "code", "adjusted_close"]].rename(columns={"adjusted_close": "adj_close"}))
    p = pd.concat(out)
    p["date"] = pd.to_datetime(p["date"])
    store.save_table(p, "stmt_etf_prices")
    return p


# ------------------------------------------------------------------------ test
def _statements() -> pd.DataFrame:
    """All statements: source, speaker, time (exact or date), text."""
    parts = []
    if store.has_table("stmt_truth"):
        t = store.load_table("stmt_truth")
        t = t[~t["text"].str.startswith("RT") & (t["text"].str.len() > 20)]
        ny = t["time"].dt.tz_localize("UTC").dt.tz_convert("America/New_York")
        day = ny.dt.tz_localize(None).dt.normalize()
        day = day.where(ny.dt.hour < 16, day + pd.Timedelta(days=1))
        parts.append(pd.DataFrame({"source": "truth", "speaker": "trump", "day": day.values,
                                   "exact": True, "text": t["text"].values, "title": t["text"].str[:120].values}))
    if store.has_table("stmt_presdocs"):
        d = store.load_table("stmt_presdocs").dropna(subset=["date"])
        dt = pd.to_datetime(d["date"])
        pres = np.select([dt < "2017-01-20", dt < "2021-01-20", dt < "2025-01-20"],
                         ["obama", "trump", "biden"], "trump")
        parts.append(pd.DataFrame({"source": "presdocs", "speaker": pres,
                                   "day": dt.values, "exact": False,
                                   "text": (d["title"] + " . " + d["topics"] + " . " + d["text"]).values,
                                   "title": d["title"].values}))
    if store.has_table("stmt_interviews"):
        v = store.load_table("stmt_interviews")
        v = v[v["text"].str.len() > 500]
        parts.append(pd.DataFrame({"source": "interviews", "speaker": v["person"].values,
                                   "day": pd.to_datetime(v["date"], format="%Y%m%d").values, "exact": False,
                                   "text": (v["title"] + " . " + v["text"]).values, "title": v["title"].values}))
    out = pd.concat(parts, ignore_index=True)
    out["sid"] = np.arange(len(out))
    return out


def tag(st: pd.DataFrame) -> pd.DataFrame:
    """One row per (statement, sector) with enough matches."""
    out = []
    for _, s in sectors().iterrows():
        rx = re.compile(s["regex"])
        hits = st["text"].map(lambda x: len(rx.findall(x)))
        need = st["source"].map(MIN_HITS)
        m = st[hits >= need].copy()
        m["sector"], m["etf"], m["hits"] = s["sector"], s["etf"], hits[hits >= need]
        out.append(m.drop(columns=["text"]))
    return pd.concat(out, ignore_index=True)


def _abn() -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    p = store.load_table("stmt_etf_prices").pivot_table(index="date", columns="code", values="adj_close")
    spy = p["SPY"].dropna()
    p = p.loc[spy.index]
    lr = np.log(p).diff()
    return lr.sub(lr["SPY"], axis=0).drop(columns="SPY"), spy.index


def _window_sums(abn: pd.DataFrame, windows: dict) -> dict:
    """For every ETF and every start day, the abnormal log return of each window."""
    cs = abn.fillna(0).cumsum()
    valid = abn.notna().astype(int).cumsum()
    out = {}
    for w, (a, b) in windows.items():
        s = cs.shift(-b) - cs.shift(-a + 1).fillna(0)
        cnt = valid.shift(-b) - valid.shift(-a + 1).fillna(0)
        out[w] = s.where(cnt >= (b - a + 1) * 0.8)
    return out


def events(tagged: pd.DataFrame) -> pd.DataFrame:
    abn, days = _abn()
    tagged = tagged[tagged["etf"].isin(abn.columns)].copy()
    pos = np.searchsorted(days.values, tagged["day"].values.astype("datetime64[ns]"))
    tagged = tagged[pos < len(days)]
    tagged["t"] = pos[pos < len(days)]
    tagged["day0"] = days[tagged["t"].values]
    # new talk: first per (source, speaker, sector) after GAP_DAYS quiet trading days
    tagged = tagged.sort_values("t")
    prev = tagged.groupby(["source", "speaker", "sector"])["t"].shift()
    tagged["new"] = prev.isna() | (tagged["t"] - prev > GAP_DAYS)
    ev = tagged.drop_duplicates(["source", "speaker", "sector", "t"]).reset_index(drop=True)
    for kind, wins in (("exact", WINDOWS_EXACT), ("date", WINDOWS_DATE)):
        sums = _window_sums(abn, wins)
        sel = ev["exact"] == (kind == "exact")
        for w in wins:
            arr = sums[w]
            ev.loc[sel, w] = [arr.at[days[t], e] if e in arr else np.nan
                              for t, e in zip(ev.loc[sel, "t"], ev.loc[sel, "etf"])]
    # usual size of a day-0 move of that ETF (60 days before), to mark big days
    sd = abn.rolling(60, min_periods=40).std().shift(1)
    ev["sd"] = [sd.at[days[t], e] for t, e in zip(ev["t"], ev["etf"])]
    ev["sd"] = ev["sd"] * np.where(ev["exact"], 1.0, np.sqrt(2))
    ev["big"] = ev["d0"].abs() >= 2 * ev["sd"]
    return ev


def _stats(df: pd.DataFrame) -> dict:
    out = {"events": int(len(df))}
    if len(df) < 10:
        return out
    sgn = np.sign(df["d0"])
    out["d0_abs_median_pct"] = round(float(df["d0"].abs().median() * 100), 2)
    for w in ("d1_5", "d6_20", "d21_60"):
        c = (sgn * df[w]).dropna()
        if len(c) < 10:
            continue
        out[f"cont_{w}_mean_pct"] = round(float(c.mean() * 100), 3)
        out[f"cont_{w}_same_dir_pct"] = round(float((c > 0).mean() * 100), 1)
        out[f"cont_{w}_t"] = round(float(c.mean() / (c.std(ddof=1) / np.sqrt(len(c)))), 2)
    return out


def baseline(etfs, start, end, big=False) -> dict:
    """All trading days of these ETFs: what continuation looks like at random."""
    abn, days = _abn()
    res = {}
    for kind, wins in (("exact", WINDOWS_EXACT), ("date", WINDOWS_DATE)):
        sums = _window_sums(abn, wins)
        cols = [e for e in etfs if e in abn.columns]
        d = pd.DataFrame({w: sums[w].loc[start:end, cols].stack() for w in wins})
        if big:
            sd = abn.rolling(60, min_periods=40).std().shift(1).loc[start:end, cols].stack()
            sd = sd * (1.0 if kind == "exact" else np.sqrt(2))
            d = d[d["d0"].abs() >= 2 * sd.reindex(d.index)]
        res[kind] = _stats(d.dropna(subset=["d0"]))
    return res


def test() -> dict:
    st = _statements()
    tg = tag(st)
    ev = events(tg)
    store.save_table(ev, "stmt_events")
    rep = {"statements": st.groupby("source").size().to_dict(),
           "sector_mentions": tg.groupby("source").size().to_dict(),
           "rule": "new talk = first statement on a sector after %d quiet trading days; "
                   "continuation = sign(day 0) x ETF minus SPY after day 0" % GAP_DAYS}
    new = ev[ev["new"]]
    blocks = {}
    for src, g in new.groupby("source"):
        kind = "exact" if g["exact"].iloc[0] else "date"
        etfs = sorted(g["etf"].unique())
        b = {"all": _stats(g), "big_day0": _stats(g[g["big"]]),
             "baseline_all_days": baseline(etfs, "2009-01-01", "2026-12-31")[kind],
             "baseline_big_days": baseline(etfs, "2009-01-01", "2026-12-31", big=True)[kind],
             "periods": {}, "speakers": {}, "sectors": {}}
        for name, a, z in PERIODS:
            gp = g[(g["day0"] >= a) & (g["day0"] <= z)]
            if len(gp) >= 20:
                b["periods"][name] = {"all": _stats(gp), "big_day0": _stats(gp[gp["big"]])}
        for sp, gs in g.groupby("speaker"):
            if len(gs) >= 20:
                b["speakers"][sp] = {"all": _stats(gs), "big_day0": _stats(gs[gs["big"]])}
        for sc, gs in g.groupby("sector"):
            if len(gs) >= 20:
                b["sectors"][sc] = _stats(gs)
        blocks[src] = b
    # every mention (not only new talk), for comparison
    rep["new_talk"] = blocks
    rep["every_mention"] = {src: {"all": _stats(g), "big_day0": _stats(g[g["big"]])}
                            for src, g in ev.groupby("source")}
    big = new[new["big"]].sort_values("d0", key=abs, ascending=False)
    rep["examples_big"] = [
        {"source": r.source, "speaker": r.speaker, "day0": str(r.day0.date()), "sector": r.sector,
         "title": str(r.title)[:140], "d0_pct": round(r.d0 * 100, 1),
         "d1_5_pct": None if pd.isna(r.d1_5) else round(r.d1_5 * 100, 1),
         "d6_20_pct": None if pd.isna(r.d6_20) else round(r.d6_20 * 100, 1)}
        for r in big.head(40).itertuples()]
    path = store.raw_path("checks", "statements_test.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    log.info("statements test -> %s", path)
    return rep


def run(action: str = "all") -> None:
    if action in ("truth", "all"):
        fetch_truth()
    if action in ("presdocs", "all"):
        fetch_presdocs()
    if action in ("interviews", "all"):
        fetch_interviews()
    if action in ("prices", "all"):
        fetch_prices()
    if action in ("test", "all"):
        test()
    if action == "claude-sample":
        claude_set(50)
        claude_submit("stmt_claude_sample")
        claude_collect("stmt_claude_sample")
    if action == "claude-all":
        claude_set(None)
        claude_submit("stmt_claude_all")
        claude_collect("stmt_claude_all")
    if action == "claude-test":
        claude_test()


# ------------------------------------------- Claude sorting (paid, user OK 2026-12-20)
# Keyword tagging is rough and says nothing about direction. Claude reads each
# "new talk" statement (only the passages that mention the sector, for long
# documents) and says: is it really about the sector's businesses, good or bad
# for them, and what kind of statement. It is told NOT to use what happened
# later in markets. Then the test is run again with the STATEMENT's direction
# (not the day-0 move).
from .news_claude import MODEL, PRICE_IN, PRICE_OUT  # noqa: E402

CL_SYSTEM = (
    "You classify a statement by a politician or business leader about one business sector. "
    "Judge ONLY from the text given. Do NOT use any knowledge of what markets or stocks did "
    "afterwards. Fields: about_sector = true only if the text really talks about the business "
    "of companies in that sector (not a passing word, a name, a metaphor or another meaning); "
    "direction = what the statement means for the sector's listed companies: positive, negative, "
    "neutral or mixed; kind = policy_action (an order, rule, tariff, contract, law, signed deal), "
    "plan_or_threat (a promise, plan or threat of a future action), opinion (view, praise, "
    "criticism, forecast), or other; strength 1-3 (3 = clearly market moving for the sector); "
    "why = at most 15 words in English.")
CL_SCHEMA = {
    "type": "object",
    "properties": {
        "about_sector": {"type": "boolean"},
        "direction": {"type": "string", "enum": ["positive", "negative", "neutral", "mixed"]},
        "kind": {"type": "string", "enum": ["policy_action", "plan_or_threat", "opinion", "other"]},
        "strength": {"type": "integer", "enum": [1, 2, 3]},
        "why": {"type": "string"},
    },
    "required": ["about_sector", "direction", "kind", "strength", "why"],
    "additionalProperties": False,
}
SNIPPET = 350      # characters on each side of a match in long texts
MAX_SNIPPETS = 4


def _passages(text: str, rx: re.Pattern) -> str:
    if len(text) <= 2500:
        return text
    spans, last = [], -1
    for m in rx.finditer(text):
        if m.start() < last:
            continue
        a, b = max(0, m.start() - SNIPPET), min(len(text), m.end() + SNIPPET)
        spans.append(text[a:b])
        last = b
        if len(spans) >= MAX_SNIPPETS:
            break
    return " ... ".join(spans)


def claude_set(n: int | None, seed: int = 7) -> pd.DataFrame:
    ev = store.load_table("stmt_events")
    ev = ev[ev["new"]].copy()
    st = _statements().set_index("sid")
    sec = sectors().set_index("sector")
    if n:
        ev = ev.sample(n, random_state=seed)
    ev["passage"] = [_passages(st.at[sid, "text"], re.compile(sec.at[sc, "regex"]))
                     for sid, sc in zip(ev["sid"], ev["sector"])]
    ev["sector_he"] = ev["sector"].map(sec["name_he"])
    ev["custom_id"] = [f"s{i:05d}" for i in range(len(ev))]
    name = "stmt_claude_sample" if n else "stmt_claude_all"
    store.save_table(ev.reset_index(drop=True), f"{name}_set")
    return ev


def _cl_prompt(r) -> str:
    who = {"truth": "Donald Trump, post on Truth Social",
           "presdocs": f"US President ({r.speaker.title()}), official presidential document",
           "interviews": f"{r.speaker}, interview"}[r.source]
    secname = {"ai": "artificial intelligence / data centers", "big_tech": "big technology platforms",
               "health_ins": "health insurers", "oil_gas": "oil and gas"}.get(r.sector, r.sector.replace("_", " "))
    return (f"Speaker: {who}\nDate: {pd.Timestamp(r.day).date()}\nSector: {secname} (ETF {r.etf})\n"
            f"Title: {r.title}\nText: {r.passage}")


def claude_submit(name: str) -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    from .extract import _anthropic
    s = store.load_table(f"{name}_set")
    reqs = [Request(custom_id=r.custom_id, params=MessageCreateParamsNonStreaming(
        model=MODEL, max_tokens=1000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": CL_SCHEMA}},
        system=CL_SYSTEM, messages=[{"role": "user", "content": _cl_prompt(r)}]))
        for r in s.itertuples()]
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"{name}_batch.json")
    log.info("statements batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def claude_collect(name: str) -> pd.DataFrame:
    from .extract import _anthropic
    c = _anthropic()
    bid = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(bid).processing_status != "ended":
        time.sleep(20)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(bid):
        base = {"custom_id": res.custom_id, "status": res.result.type}
        if res.result.type == "succeeded":
            m = res.result.message
            tok[0] += m.usage.input_tokens
            tok[1] += m.usage.output_tokens
            txt = next((b.text for b in m.content if b.type == "text"), "")
            try:
                base.update(json.loads(txt))
            except json.JSONDecodeError:
                base["status"] = "bad_json"
        rows.append(base)
    out = store.load_table(f"{name}_set").merge(pd.DataFrame(rows), on="custom_id", how="left")
    cost = tok[0] / 1e6 * PRICE_IN + tok[1] / 1e6 * PRICE_OUT
    log.info("statements claude %s: %d results, tokens %d in / %d out, cost ~$%.4f", name, len(out), *tok, cost)
    store.save_json({"input_tokens": tok[0], "output_tokens": tok[1], "cost": cost}, "claude", f"{name}_usage.json")
    store.save_table(out, f"{name}_results")
    try:  # count it in the month's Claude budget
        from .claude_daily import Budget
        Budget().spend(cost)
    except Exception as ex:  # pragma: no cover
        log.warning("budget not updated: %s", ex)
    return out


def _dir_stats(df: pd.DataFrame) -> dict:
    """Signed by the STATEMENT's direction: > 0 = the sector moved the way the
    statement pointed."""
    out = {"events": int(len(df))}
    if len(df) < 10:
        return out
    sgn = np.where(df["direction"] == "positive", 1.0, -1.0)
    for w in ("d0", "d1_5", "d6_20", "d21_60"):
        c = pd.Series(sgn * df[w].values).dropna()
        if len(c) < 10:
            continue
        out[f"{w}_mean_pct"] = round(float(c.mean() * 100), 3)
        out[f"{w}_right_dir_pct"] = round(float((c > 0).mean() * 100), 1)
        out[f"{w}_t"] = round(float(c.mean() / (c.std(ddof=1) / np.sqrt(len(c)))), 2)
    return out


def claude_test(name: str = "stmt_claude_all") -> dict:
    r = store.load_table(f"{name}_results")
    ok = r[r["status"] == "succeeded"]
    real = ok[ok["about_sector"] & ok["direction"].isin(["positive", "negative"])]
    rep = {"results": int(len(r)), "succeeded": int(len(ok)),
           "about_sector_pct": round(float(ok["about_sector"].mean() * 100), 1),
           "directional": int(len(real)),
           "direction_counts": ok.loc[ok["about_sector"], "direction"].value_counts().to_dict(),
           "kind_counts": ok.loc[ok["about_sector"], "kind"].value_counts().to_dict(),
           "note": "signed by the statement's direction; > 0 = sector moved the way the statement "
                   "pointed (ETF minus SPY); d0 for documents = the day and the next one",
           "all": _dir_stats(real), "by_source": {}, "by_kind": {}, "by_strength": {},
           "by_period": {}, "not_about_sector_dayzero": _stats(ok[~ok["about_sector"]])}
    for k, col in (("by_source", "source"), ("by_kind", "kind"), ("by_strength", "strength")):
        for v, g in real.groupby(col):
            rep[k][str(v)] = _dir_stats(g)
    for nm, a, z in PERIODS:
        g = real[(real["day0"] >= a) & (real["day0"] <= z)]
        rep["by_period"][nm] = _dir_stats(g)
    for v, g in real.groupby(["source", "direction"]):
        rep.setdefault("by_source_direction", {})["/".join(v)] = _dir_stats(g)
    path = store.raw_path("checks", "statements_claude_test.json")
    path.write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    log.info("statements claude test -> %s", path)
    return rep
