"""Page 4 (news), the daily feed (user decision 2026-12-21, `docs/rules_news_he.md`
"סיווג החדשות בעמוד 4").

1. collect: every source checked on 2026-12-18 (official US government, Trump's
   Truth Social posts, influential people through Google News and X posts,
   trade sites, MarketWatch, YouTube interview channels, Federal Register,
   company press releases already in the EODHD news) -> table `news_feed`
   (kept forever, one row per item, first-seen time).
2. classify every item by RULES (Claude only from stage 8: the API is blocked
   from cloud sessions) with the 5 questions:
     who   official > company > person > trade > press > social
     kind  action > plan_or_threat > opinion > rumor
     breadth market / sector / company / other
     new   first item on that sector from that kind of speaker in 20 days
     power how strongly such statements moved these stocks in the past
           (`news_impact.py`; replaces the word-count direction, 2026-12-23)
   -> importance high / medium / low (points, see `classify`).
3. link each item to the cheap / fair stocks of its sector (valuation_latest,
   sub-industries and tickers of `config/stmt_sectors.csv`).
4. journal: every classified item is appended to `news_feed_journal` with the
   sector ETF price of that day, to be tested live later. WEIGHT ZERO: nothing
   here enters any score.
5. end of day: what the related stocks really did (`news_impact.outcomes`).

python -m scanner news-feed [collect|classify|weights|outcomes|page|all]
"""
from __future__ import annotations

import hashlib
import html as htmlmod
import logging
import re
import time
import xml.etree.ElementTree as ET
from functools import lru_cache
from datetime import datetime, timezone
from urllib.parse import quote_plus

import numpy as np
import pandas as pd
import requests

from . import store
from .settings import ROOT

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0 (research bot)"}
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
NEW_DAYS = 20
PAGE_DAYS = 7

# ------------------------------------------------------------------ sources
# (source key, Hebrew name, who, url)
RSS = [
    ("truth", "Truth Social (טראמפ)", "official", "https://www.trumpstruth.org/feed"),
    ("wh_actions", "הבית הלבן: הוראות נשיאותיות", "official", "https://www.whitehouse.gov/presidential-actions/feed/"),
    ("wh_statements", "הבית הלבן: הודעות והצהרות", "official", "https://www.whitehouse.gov/briefings-statements/feed/"),
    ("war_releases", "משרד ההגנה: הודעות רשמיות", "official",
     "https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=9&Site=945&max=40"),
    ("utilitydive", "Utility Dive (חשמל)", "trade", "https://www.utilitydive.com/feeds/news/"),
    ("dcd", "Data Center Dynamics", "trade", "https://www.datacenterdynamics.com/en/rss/"),
    ("breakingdefense", "Breaking Defense", "trade", "https://breakingdefense.com/feed/"),
    ("defensenews", "Defense News", "trade", "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml"),
    ("marketwatch", "MarketWatch", "press", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
]
YOUTUBE = [
    ("CNBC Television", "UCrp_UI8XtuYfpiqluWLD7Lw"), ("Bloomberg Television", "UCIALMKvObZNtJ6AmdCLP7Lg"),
    ("Fox Business", "UCCXoCcu9Rp7NPbTzIvogpZg"), ("Yahoo Finance", "UCEAZeUIeJs0IjQiqTCdVSIg"),
    ("All-In Podcast", "UCESLZhusAkFfsNsApnjF_Cg"), ("BG2 Pod", "UC-yRDvpR99LUc5l7i7jLzew"),
]
# influential people: regex in a title -> Hebrew name
PEOPLE = {
    r"\bTrump\b": "טראמפ", r"\bVance\b": "ואנס", r"\bBessent\b": "בסנט (האוצר)", r"\bLutnick\b": "לוטניק (המסחר)",
    r"\bHegseth\b": "הגסת' (ההגנה)", r"\bGreer\b": "גריר (נציב הסחר)", r"\bChris Wright\b": "רייט (האנרגיה)",
    r"\bPowell\b": "פאואל (הפד)", r"\bMusk\b": "מאסק", r"Jensen Huang|\bHuang\b": "ג'נסן הואנג",
    r"\bAltman\b": "אלטמן", r"Zuckerberg": "צוקרברג", r"\bBezos\b": "בזוס", r"Nadella": "נאדלה",
    r"Pichai": "פיצ'אי", r"Tim Cook": "טים קוק", r"Lisa Su": "ליסה סו", r"Buffett": "באפט",
    r"Dimon": "דיימון", r"Larry Fink|\bFink\b": "פינק", r"Cathie Wood": "קתי ווד", r"Ackman": "אקמן",
    r"Masayoshi Son": "סון", r"Ken Griffin": "גריפין", r"Dalio": "דאליו", r"Jassy": "ג'סי",
}
PEOPLE_RX = {k: re.compile(k) for k in PEOPLE}
GNEWS = [  # Google News searches (last 2 days): (who, query)
    ("person", '"Musk" says OR said'), ("person", '"Jensen Huang"'), ("person", '"Sam Altman"'),
    ("person", "Zuckerberg says"), ("person", "Bezos says"), ("person", "Nadella says"), ("person", "Pichai says"),
    ("person", '"Tim Cook" says'), ("person", '"Lisa Su"'), ("person", "Buffett Berkshire"),
    ("person", "Dimon says"), ("person", '"Larry Fink"'), ("person", '"Cathie Wood"'), ("person", "Ackman says"),
    ("official", "Trump says stocks OR tariffs OR companies"), ("official", '"executive order" Trump'),
    ("official", "Lutnick OR Bessent OR Greer says"), ("official", "Pentagon OR Hegseth contract OR deal"),
    ("official", '"Energy Department" OR "Chris Wright"'), ("official", "FDA approves"),
    ("social", "site:x.com elonmusk"), ("social", "site:x.com sama OR nvidia OR jensen"),
    ("press", "stocks rally OR plunge sector"),
]
HTML_SOURCES = [  # (key, Hebrew, who, url, link regex, base)
    ("treasury", "משרד האוצר", "official", "https://home.treasury.gov/news/press-releases",
     r"datetime=([0-9T:\-]+Z)[^>]*>.*?<a href=(/news/press-releases/[^ >]+)[^>]*>([^<]+)</a>", "https://home.treasury.gov"),
    ("energy", "משרד האנרגיה", "official", "https://www.energy.gov/newsroom",
     r'href="(/articles/[^"]+)"[^>]*>\s*(?:<[^>]+>\s*)*([^<]{10,})', "https://www.energy.gov"),
    ("ustr", "נציב הסחר (USTR)", "official", "https://ustr.gov/about-us/policy-offices/press-office/press-releases",
     r'href="(/about-us/policy-offices/press-office/press-releases/20\d\d/[^"]+)"[^>]*>([^<]+)</a>', "https://ustr.gov"),
]
SOURCE_HE = {k: he for k, he, *_ in RSS} | {k: he for k, he, *_ in HTML_SOURCES} | {
    "gnews": "Google News", "youtube": "YouTube", "fedreg": "Federal Register", "pr": "הודעה של החברה"}
WHO_HE = {"official": "ממשלה רשמית", "company": "החברה עצמה", "person": "אדם משפיע",
          "trade": "אתר מקצועי", "press": "עיתון כללי", "social": "רשת חברתית"}
KIND_HE = {"action": "פעולה", "plan_or_threat": "תוכנית או איום", "opinion": "דעה או תחזית", "rumor": "שמועה"}
BREADTH_HE = {"market": "כל השוק", "sector": "סקטור", "company": "חברה", "other": "כללי"}

# ------------------------------------------------------------- the rules
RUMOR = re.compile(r"(?i)\breportedly\b|people familiar|sources (?:say|said)|according to sources|\brumou?rs?\b|"
                   r"\bin talks\b|\bweighs?\b|\bweighing\b|\bexploring\b|\bmulls?\b|\bconsidering\b")
ACTION = re.compile(r"(?i)executive order|\bsigns?\b|\bsigned\b|proclamation|\bawards?\b|\bawarded\b|"
                    r"\bcontract\b|final rule|\bapproves?\b|\bapproved\b|approval|\bsanctions?\b|\bbans?\b|\bbanned\b|"
                    r"\bimposes?\b|\bimposed\b|takes? effect|\blaw\b|\bagreement\b|\bdeal\b|\blaunch(?:es|ed)?\b|"
                    r"\bannounces?\b|\bannounced\b|\bselects?\b|\bselected\b|\bloan\b|\bgrants?\b")
PLAN = re.compile(r"(?i)\bwill\b|\bplans?\b|\bplanning\b|\bthreat(?:en|ens|ened)?\b|\bpropos(?:es|ed|al)\b|"
                  r"\bto (?:impose|ban|cut|raise|end|launch)\b|\bintends?\b|\bcalls? for\b|\bvows?\b|\bpledges?\b|\bwants?\b")
MARKET = re.compile(r"(?i)\bstock market\b|\bstocks\b|\bS&P 500\b|\bDow\b|\bNasdaq\b|\bWall Street\b|\binflation\b|"
                    r"\brecession\b|\binterest rates?\b|\bthe Fed\b|\bFederal Reserve\b|\beconomy\b|\btariffs?\b")
OFFICIAL = re.compile(r"\bTrump\b|\bVance\b|\bBessent\b|\bLutnick\b|\bHegseth\b|\bGreer\b|\bChris Wright\b|"
                      r"White House|\bPentagon\b|Department of (?:War|Defense|Energy|Commerce|the Treasury|Justice)|"
                      r"\bTreasury\b|Commerce Department|Energy Department|\bFDA\b|\bFTC\b|\bSEC\b|\bUSTR\b|"
                      r"\bCongress\b|\bSenate\b|\bthe administration\b")
# commentary on news is not the act itself (user's OK 2027-01-01): questions, explainers, lists, recaps
COMMENTARY = re.compile(r"(?i)^(?:why|what|how|should|could|would|will|can|is|are|does|do|did|who|when|where|read:|opinion|"
                        r"analysis|top \d+|the \d+|\d+ (?:things|ways|reasons|stocks))\b|\?|what (?:to know|(?:it|this|that) means|"
                        r"happens|we know)|\bexplain(?:ed|er)\b|here['’]s (?:what|why|how)|\btakeaways?\b|\brecap\b|"
                        r"\bround-?up\b|year in review|need to know|outlets compared|\bapprovals? (?:of|in) 20\d\d\b|"
                        r"\bapproved .{0,40}\bin 20\d\d\b")
# a ticker in the title: the item is about that company
TICKER = re.compile(r"\b(?:NASDAQ|Nasdaq|NYSE(?: ?American| ?Arca)?|NYSEAMERICAN|AMEX|CBOE)\s*:\s*([A-Z][A-Z.\-]{0,5})\b")
# one product approved: the business of one company, not of the market or the sector
PRODUCT_OK = re.compile(r"(?i)^(?=.*\bFDA\b)(?=.*\bapprov)(?!.*\b(?:congress|senat\w*|republicans?|democrats?|policy|final rule)\b)")
NOISE = re.compile(r"(?i)endorsement|\bendorse\b|is running to represent|running for (?:Congress|Governor|Senate)")
LONG_TEXT = 300           # a text longer than this needs 2 sector matches
POINTS_WHO = {"official": 3, "company": 2, "person": 2, "trade": 1, "press": 1, "social": 0}
POINTS_KIND = {"action": 3, "plan_or_threat": 2, "opinion": 1, "rumor": 1}
POINTS_BREADTH = {"market": 2, "sector": 2, "company": 1, "other": 0}
HIGH, MEDIUM = 8, 6


@lru_cache(maxsize=1)
def sectors() -> pd.DataFrame:
    s = pd.read_csv(ROOT / "config" / "stmt_sectors.csv").fillna("")
    s["rx"] = s["regex"].map(re.compile)
    return s


# ------------------------------------------------------------------ helpers
def _get(url: str, timeout: int = 30) -> requests.Response | None:
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r
            if r.status_code in (429, 503) and attempt < 2:
                time.sleep(10 * (attempt + 1))
                continue
            log.info("news-feed: %s -> %s", url[:80], r.status_code)
            return None
        except requests.RequestException as ex:
            log.info("news-feed: %s (%s)", url[:80], type(ex).__name__)
            time.sleep(2 * (attempt + 1))
    return None


def _clean(t: str) -> str:
    t = re.sub(r"<[^>]+>", " ", t or "")
    return re.sub(r"\s+", " ", htmlmod.unescape(t)).strip()


def _ts(s: str | None) -> pd.Timestamp | None:
    if not s:
        return None
    try:
        t = pd.Timestamp(s)
    except (ValueError, TypeError):
        try:
            t = pd.Timestamp(pd.to_datetime(s, utc=True))
        except (ValueError, TypeError):
            return None
    return t.tz_convert(None) if t.tzinfo else t


def _item(source, who, title, link, time_, text="", extra_who_hint=None) -> dict:
    title = _clean(title)
    return {"id": hashlib.sha1((link or title).encode()).hexdigest()[:16], "source": source, "who_hint": who,
            "title": title[:500], "text": _clean(text)[:2000], "link": link or "",
            "time": _ts(time_), "seen": pd.Timestamp(datetime.now(timezone.utc)).tz_convert(None)}


def _rss(url: str) -> list[ET.Element]:
    r = _get(url)
    if r is None:
        return []
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        return []
    return root.findall(".//item") or root.findall(f".//{ATOM}entry")


def _txt(e: ET.Element, *names) -> str:
    for n in names:
        v = e.findtext(n) or e.findtext(ATOM + n)
        if v:
            return v
    return ""


# ------------------------------------------------------------------ collect
def collect() -> pd.DataFrame:
    rows = []
    for key, _he, who, url in RSS:
        for e in _rss(url):
            title = _txt(e, "title") or _txt(e, "description")
            link = _txt(e, "link") or (e.find(f"{ATOM}link").get("href") if e.find(f"{ATOM}link") is not None else "")
            rows.append(_item(key, who, title, link, _txt(e, "pubDate", "published", "updated"),
                              _txt(e, "description", "summary")))
    for name, cid in YOUTUBE:
        for e in _rss(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"):
            vid = e.findtext(YT + "videoId") or ""
            desc = e.find(".//{http://search.yahoo.com/mrss/}description")
            rows.append(_item("youtube", "press", f"{_txt(e, 'title')} [{name}]",
                              f"https://www.youtube.com/watch?v={vid}", _txt(e, "published"),
                              desc.text if desc is not None else ""))
    for who, q in GNEWS:
        url = f"https://news.google.com/rss/search?q={quote_plus(q + ' when:2d')}&hl=en-US&gl=US&ceid=US:en"
        for e in _rss(url):
            src = e.findtext("source") or ""
            rows.append(_item("gnews", who, _txt(e, "title"), _txt(e, "link"), _txt(e, "pubDate"),
                              f"source: {src}"))
        time.sleep(2.0)
    for key, _he, who, url, rx, base in HTML_SOURCES:
        r = _get(url)
        if r is None:
            continue
        for m in re.finditer(rx, r.text, re.S):
            g = m.groups()
            when, link, title = (g[0], g[1], g[2]) if len(g) == 3 else (None, g[0], g[1])
            rows.append(_item(key, who, title, base + link.rstrip("/"), when))
    rows += _from_tables()
    new = pd.DataFrame(rows)
    if new.empty:
        return new
    new = new[new["title"].str.len() > 8]
    old = store.load_table("news_feed") if store.has_table("news_feed") else pd.DataFrame()
    if not old.empty:
        new = new[~new["id"].isin(old["id"])]
        # the same headline from another source on the same day counts once
        key_old = set(old["title"].str.lower().str[:90])
        new = new[~new["title"].str.lower().str[:90].isin(key_old)]
    new = new.drop_duplicates("id")
    new = new.loc[~new["title"].str.lower().str[:90].duplicated()]
    new["time_known"] = new["time"].notna()   # sites without a date: the time we first saw it
    new["time"] = new["time"].fillna(new["seen"])
    allf = pd.concat([old, new], ignore_index=True)
    store.save_table(allf, "news_feed")
    log.info("news-feed: %d new items (%d in all)", len(new), len(allf))
    return new


def _from_tables() -> list[dict]:
    """Federal Register (already collected daily) and company press releases in
    the EODHD news (wire services), last 3 days."""
    rows = []
    since = pd.Timestamp.today().normalize() - pd.Timedelta(days=3)
    if store.has_table("news_fedreg"):
        f = store.load_table("news_fedreg")
        f = f[pd.to_datetime(f["publication_date"]) >= since]
        f = f[(f["type"] == "Presidential Document") | (f["significant"] == True)]  # noqa: E712
        for r in f.itertuples():
            rows.append(_item("fedreg", "official", f"{r.subtype or r.type}: {r.title}", r.html_url,
                              str(r.publication_date), str(r.abstract or "")))
    try:
        from . import news
        d = news.load(since.strftime("%Y-%m-%d"))
    except Exception as ex:  # pragma: no cover
        log.info("news-feed: no EODHD news (%s)", ex)
        d = pd.DataFrame()
    if not d.empty:
        wire = d["domain"].fillna("").str.contains("globenewswire|prnewswire|businesswire|accesswire")
        for r in d[wire].itertuples():
            it = _item("pr", "company", r.title, r.link, str(r.date), str(r.content)[:600])
            it["symbols"] = str(r.symbols or "")
            rows.append(it)
    return rows


# ----------------------------------------------------------------- classify
def _who(r) -> str:
    """Official / company / trade by the source itself; for searches and videos
    by who is named in the title (a Google News search on the government still
    returns press articles)."""
    if r.source not in ("gnews", "youtube") and r.who_hint in ("official", "company", "trade", "press"):
        return r.who_hint
    t = _headline(r)
    if r.who_hint == "social":
        return "person" if (PEOPLE_RX["\\bMusk\\b"].search(t) or "elonmusk" in (r.text or "")
                            or PEOPLE_RX["Jensen Huang|\\bHuang\\b"].search(t)) else "social"
    if OFFICIAL.search(t):
        return "official"
    if any(rx.search(t) for rx in PEOPLE_RX.values()):
        return "person"
    return "press"


def _speaker(t: str) -> str:
    return ", ".join(he for k, he in PEOPLE.items() if PEOPLE_RX[k].search(t))


def _source_speaker(source: str, keys: list[str]) -> str:
    """An official page has no name in the title: the speaker is the source."""
    from .statement_impact import SPEAKERS
    known = [k for k in keys if k in SPEAKERS]
    return SPEAKERS[known[0]][0] if known and source not in ("gnews", "youtube") else ""


def _is_rule(title: str) -> bool:
    """Federal Register: an agency rule (its title starts with the type), not a presidential document."""
    return bool(re.match(r"(?i)(?:proposed )?rule\b|notice of", title))


def _kind(t: str) -> str:
    if RUMOR.search(t):
        return "rumor"
    if ACTION.search(t):
        return "action"
    if PLAN.search(t):
        return "plan_or_threat"
    return "opinion"


def _headline(r) -> str:
    """The title without the site's name ("... - ABC News" is not about Disney)."""
    m = re.match(r"source: (.+)", str(r.text or "")) if r.source == "gnews" else None
    t = str(r.title)
    if m and t.endswith(m.group(1).strip()):
        return t[: -len(m.group(1).strip())].rstrip(" -|")
    return re.sub(r"\s*\[[^\]]+\]$", "", t) if r.source == "youtube" else t


def classify(feed: pd.DataFrame | None = None) -> pd.DataFrame:
    f = store.load_table("news_feed") if feed is None else feed
    from . import news_impact as ni
    from . import statement_impact as si
    sec, nic, weights = sectors(), si._niche_table(), ni.Weights()
    universe = set(store.load_table("universe", columns=["ticker"])["ticker"])
    out = []
    for r in f.itertuples():
        title = _headline(r)
        # searches and videos: the title only (a video's description is about the whole channel)
        t = title if r.source in ("gnews", "youtube") else f"{title} {r.text}"
        need = 2 if len(t) > LONG_TEXT else 1
        hits = [s.sector for s in sec.itertuples() if len(s.rx.findall(t)) >= need]
        who = _who(r)
        kind = _kind(title)
        if (r.source in ("gnews", "youtube") or who in ("trade", "press")) and COMMENTARY.search(title):
            kind = "opinion"
            who = "press" if who == "official" else who      # a writer about the government, not the government
        niches = [x.theme for x in nic.itertuples() if len(x.rx.findall(t)) >= need]
        noise = bool(NOISE.search(t))  # political endorsements mention many sectors in passing
        if noise:
            hits, niches = [], []
        tickers = TICKER.findall(title)
        product = bool(PRODUCT_OK.search(title))
        tagged = [x.strip()[:-3].replace(".", "-") for x in str(getattr(r, "symbols", "") or "").split(",")
                  if x.strip().endswith(".US")]
        companies = sorted(set(tagged if len(tagged) <= si.MAX_SYMBOLS else []) | set(si._named(re.sub(r"Henry Ford|Tom Ford", "", title)))
                           | {x.replace(".", "-") for x in tickers})
        companies = [] if noise else [x for x in companies if x in universe]
        keys = ni.speaker_keys(r.source, title, r.source == "fedreg" and _is_rule(title))
        one_company = not noise and (0 < len(set(tickers)) <= 2 or product)
        market = not noise and not one_company and bool(MARKET.search(title))
        power, basis, cases, subject = weights.score(keys, who, hits[:3], niches, market, bool(companies))
        if noise:
            breadth = "other"
        elif one_company:
            breadth = "company"
        elif hits or (subject in niches and power >= ni.SOME):
            breadth = "sector"
        elif market:
            breadth = "market"
        elif who == "company" or companies:
            breadth = "company"
        else:
            breadth = "other"
        out.append({"id": r.id, "who": who, "speaker": _speaker(title) or _source_speaker(r.source, keys),
                    "speaker_keys": ";".join(keys), "kind": kind, "breadth": breadth, "sectors": ";".join(hits[:3]),
                    "niches": ";".join(niches[:3]), "companies": ";".join(companies), "impact": power,
                    "impact_basis": basis, "impact_n": cases, "impact_subject": subject,
                    "impact_points": ni.adjust(power, basis, cases),
                    "capped": product and not power >= ni.SOME})
    if "time_known" not in f:
        f = f.assign(time_known=True)
    c = f[["id", "source", "title", "link", "time", "time_known"] + (["symbols"] if "symbols" in f else [])].merge(
        pd.DataFrame(out), on="id")
    c = c.sort_values("time").reset_index(drop=True)
    # new = first item on that sector from that kind of speaker in NEW_DAYS days
    c["first_sector"] = c["sectors"].str.split(";").str[0]
    c["new"] = True
    has = c["first_sector"] != ""
    for (who, sc), g in c[has].groupby(["who", "first_sector"]):
        gap = g["time"].diff().dt.days
        c.loc[g.index, "new"] = gap.isna() | (gap > NEW_DAYS)
    c["points"] = (c["who"].map(POINTS_WHO) + c["kind"].map(POINTS_KIND) + c["breadth"].map(POINTS_BREADTH)
                   + c["new"].astype(int) + c["impact_points"])
    c["importance"] = np.select([c["points"] >= HIGH, c["points"] >= MEDIUM], ["high", "medium"], "low")
    # a company item matters only for its own stock: never above medium
    # (the same for one approved product, unless such approvals moved stocks in the past)
    c.loc[((c["who"] == "company") | c["capped"]) & (c["importance"] == "high"), "importance"] = "medium"
    store.save_table(c, "news_feed_classified")
    return c


# -------------------------------------------------------------- link stocks
def linked_stocks(sector_keys: list[str], v: pd.DataFrame, n: int = 8) -> pd.DataFrame:
    sec = sectors().set_index("sector")
    subs, tks = set(), set()
    for k in sector_keys:
        if k in sec.index:
            subs |= {x for x in sec.at[k, "sub_industries"].split(";") if x}
            tks |= {x for x in sec.at[k, "tickers"].split(";") if x}
    m = v[(v["sub_industry"].isin(subs) | v["ticker"].isin(tks)) & v["decision"].isin(["cheap", "fair"])].copy()
    m["gap"] = m["value_per_share_weighted"] / m["price"] - 1
    m["named"] = m["ticker"].isin(tks)
    return m.sort_values(["decision", "named", "gap"], ascending=[True, False, False]).head(n)


# ------------------------------------------------------------------ journal
def journal(c: pd.DataFrame) -> None:
    """Append items not journaled yet, with the sector ETF close of the day
    (to test them live later; weight zero meanwhile)."""
    have = store.load_table("news_feed_journal") if store.has_table("news_feed_journal") else pd.DataFrame()
    new = c[~c["id"].isin(have["id"])] if not have.empty else c
    if new.empty:
        return
    etf = sectors().set_index("sector")["etf"]
    new = new.assign(etf=new["first_sector"].map(etf), logged=pd.Timestamp.today().normalize())
    keep = ["id", "time", "logged", "source", "who", "speaker", "kind", "breadth", "sectors", "first_sector",
            "niches", "companies", "speaker_keys", "impact", "impact_basis", "impact_points", "new", "points",
            "importance", "etf", "title", "link"]
    store.save_table(pd.concat([have, new[keep]], ignore_index=True), "news_feed_journal")
    log.info("news-feed journal: %d new items", len(new))


def run(action: str | None = "all") -> None:
    action = action or "all"
    from . import news_impact
    if action == "weights":            # only after a new run of the past test
        news_impact.build_weights()
        log.info("false alarms: %s", news_impact.false_alarms())
    if action in ("collect", "all"):
        collect()
    if action in ("classify", "all"):
        journal(classify())
    if action in ("outcomes", "all"):
        try:
            news_impact.outcomes()
            news_impact.live_check()
        except Exception as ex:  # noqa: BLE001
            if action == "outcomes":
                raise
            log.warning("news outcomes failed, measured on the next run: %s", ex)      # the page still comes out
    if action in ("page", "all"):
        from . import news_page
        news_page.run()
