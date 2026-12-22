"""Which statements really move stocks? (page 4, user 2026-12-22)

The user's idea in general: ANY statement of an influential person or body —
an official act, an interview, a post, or a passing remark — about ANY subject
(the whole market, a sector, a niche technology, one company) can move
stocks. The page must catch them every evening, weigh them, and check what
happened. The weights come from this test on the past.

What is measured (no direction needed, so no Claude): the SIZE of the move of
the stocks the statement is about, on the day itself, against a normal day
for the same stocks:
    z = abnormal return on day 0 / the usual daily abnormal move (std of the
        120 trading days before, ending a week before)
    "big" = |z| >= 2.
For every statement the same target is also measured on 5 random ordinary
days (placebo), so lift = share big on statement days / share big on
ordinary days. Day -1 is measured too: if it is big as well, the article was
written about a move, not the other way round.

Statements (who x kind x about what):
  * EODHD news titles 2021+ that NAME a speaker (`SPEAKERS`) and quote or
    report him (`SAY`: says, warns, posts, signs ...). Articles are time
    stamped -> day 0 = the session at or after (after 16:00 New York -> next).
  * Trump's Truth Social posts 2022+ (exact time).
  * Presidential documents 2009+ and Federal Register significant / presidential
    documents 2015+ (date only -> day 0 = days 0..1).
  * Control: ordinary titles (no speaker) about 1-5 stocks.
Targets (one statement can have several):
  company  stocks tagged by EODHD (1-5) or named (`COMPANIES`) -> stock - SPY
  sector   `config/stmt_sectors.csv` keywords -> sector ETF - SPY, and the
           sector's pure plays (column tickers) as an equal-weight basket
  niche    `config/sec_themes.csv` phrases -> the 15 companies that wrote about
           it most in SEC filings in the 12 months before (point in time)
  market   market words -> SPY itself
Kind: action (signed / imposed / approved ...) > plan or threat > rumor >
remark (everything else).

Tables stmt_impact_statements, stmt_impact_events; report
data/raw/checks/statement_impact.json.
python -m scanner statement-impact [extract|measure|report|all]
"""
from __future__ import annotations

import glob
import json
import logging
import re

import numpy as np
import pandas as pd

from . import store
from .settings import CLEAN_DIR, CONFIG_DIR

log = logging.getLogger(__name__)
NEWS_DIR = CLEAN_DIR / "news" / "eodhd"

# key: (Hebrew name, type, title regex, own tickers)
SPEAKERS = {
    # US government
    "trump": ("טראמפ", "official", r"\bTrump\b", []),
    "vance": ("ואנס", "official", r"\bVance\b", []),
    "biden": ("ביידן", "official", r"\bBiden\b", []),
    "white_house": ("הבית הלבן", "official", r"White House", []),
    "pentagon": ("הפנטגון", "official", r"Pentagon|Defense Secretary|Hegseth|Department of War|War Secretary", []),
    "commerce": ("משרד המסחר", "official", r"Commerce Department|Commerce Secretary|Lutnick|Raimondo", []),
    "treasury": ("האוצר", "official", r"Bessent|Treasury Secretary|Yellen", []),
    "trade_rep": ("נציג הסחר", "official", r"\bUSTR\b|Trade Representative|Jamieson Greer|Katherine Tai|Navarro", []),
    "energy_dept": ("משרד האנרגיה", "official", r"Energy Secretary|Department of Energy|Chris Wright|Granholm", []),
    "hhs": ("משרד הבריאות", "official", r"\bRFK\b|Kennedy Jr|Health Secretary|\bHHS\b", []),
    "fda": ("FDA", "official", r"\bFDA\b", []),
    "antitrust": ("רשויות ההגבלים", "official", r"\bFTC\b|Lina Khan|Justice Department|\bDOJ\b|antitrust", []),
    "sec_chair": ("יו\"ר ה-SEC", "official", r"Gensler|Paul Atkins|SEC Chair", []),
    "fed": ("הפד", "official", r"\bPowell\b|Fed Chair|Federal Reserve Chair", []),
    "ai_czar": ("דייוויד סאקס", "official", r"David Sacks", []),
    # foreign governments and bodies
    "china": ("ממשלת סין", "foreign", r"\bXi Jinping\b|\bBeijing\b|China's Commerce Ministry|Chinese government", []),
    "opec": ("OPEC", "foreign", r"\bOPEC\b|Saudi Arabia|Saudi energy minister", []),
    # people
    "musk": ("מאסק", "person", r"\bMusk\b", ["TSLA"]),
    "huang": ("ג'נסן הואנג", "person", r"Jensen Huang|Nvidia CEO|Nvidia's Huang|\bHuang\b", ["NVDA"]),
    "altman": ("סם אלטמן", "person", r"\bAltman\b", []),
    "zuckerberg": ("צוקרברג", "person", r"Zuckerberg", ["META"]),
    "bezos": ("בזוס", "person", r"\bBezos\b", ["AMZN"]),
    "jassy": ("ג'אסי", "person", r"\bJassy\b", ["AMZN"]),
    "nadella": ("נאדלה", "person", r"Nadella", ["MSFT"]),
    "pichai": ("פיצ'אי", "person", r"Pichai", ["GOOGL", "GOOG"]),
    "cook": ("טים קוק", "person", r"Tim Cook|Apple CEO", ["AAPL"]),
    "lisa_su": ("ליסה סו", "person", r"Lisa Su|AMD CEO", ["AMD"]),
    "ellison": ("אליסון", "person", r"Larry Ellison", ["ORCL"]),
    "karp": ("אלכס קארפ", "person", r"Alex Karp|Palantir CEO", ["PLTR"]),
    "hock_tan": ("הוק טאן", "person", r"Hock Tan|Broadcom CEO", ["AVGO"]),
    "dell": ("מייקל דל", "person", r"Michael Dell", ["DELL"]),
    "gates": ("ביל גייטס", "person", r"Bill Gates", []),
    "buffett": ("באפט", "person", r"Buffett", ["BRK-B", "BRK-A"]),
    "dimon": ("דימון", "person", r"Dimon", ["JPM"]),
    "fink": ("לארי פינק", "person", r"Larry Fink|BlackRock CEO", ["BLK"]),
    "dalio": ("דליו", "person", r"\bDalio\b", []),
    "druckenmiller": ("דרוקנמילר", "person", r"Druckenmiller", []),
    "tepper": ("טפר", "person", r"\bTepper\b", []),
    "griffin": ("קן גריפין", "person", r"Ken Griffin", []),
    "icahn": ("אייקן", "person", r"\bIcahn\b", ["IEP"]),
    "ackman": ("אקמן", "person", r"Ackman", []),
    "burry": ("מייקל בורי", "person", r"Michael Burry|\bBurry\b", []),
    "cathie_wood": ("קאתי ווד", "person", r"Cathie Wood", []),
    "saylor": ("סיילור", "person", r"Saylor", ["MSTR"]),
    "son": ("מסאיושי סון", "person", r"Masayoshi Son", []),
    "thiel": ("פיטר תיל", "person", r"Peter Thiel", []),
    "cramer": ("ג'ים קריימר", "person", r"Jim Cramer|\bCramer\b", []),
}
SPEAKER_RX = {k: re.compile(v[2]) for k, v in SPEAKERS.items()}
ANY_SPEAKER = re.compile("|".join(f"(?:{v[2]})" for v in SPEAKERS.values()))
SAY = (r"\b(?:says?|said|saying|warns?|warned|warning|predicts?|predicted|calls?|called|slams?|slammed|praises?|"
       r"touts?|thinks?|believes?|expects?|sees|urges?|urged|vows?|threatens?|threatened|announces?|announced|"
       r"signs?|signed|orders?|ordered|tweets?|tweeted|posts?|posted|claims?|blasts?|hints?|hinted|reveals?|"
       r"admits?|questions?|dismisses?|backs?|backed|criticizes?|criticized|tells?|told|weighs?|plans?|"
       r"proposes?|proposed|pledges?|defends?|rips?|bashes?|lauds?|hails?|doubts?|bets?|bought|buys?|sells?|sold|"
       r"dumps?|dumped|unveils?|unveiled|imposes?|imposed|bans?|banned|targets?|attacks?|mocks?|wants?|"
       r"approves?|approved|rejects?|rejected|demands?|names?|picks?|comments?|remarks?|interview)\b")
SAY_RX = re.compile(SAY, re.I)
# company names for posts / documents (no tags there); EODHD titles also have tags
COMPANIES = {
    r"\bApple\b|\biPhone": "AAPL", r"\bBoeing\b": "BA", r"Lockheed": "LMT", r"\bAmazon\b": "AMZN",
    r"\bGoogle\b|\bAlphabet\b": "GOOGL", r"\bFacebook\b|\bMeta\b": "META", r"Microsoft": "MSFT",
    r"\bIntel\b": "INTC", r"\bNvidia\b|\bNVIDIA\b": "NVDA", r"\bTesla\b": "TSLA", r"Harley": "HOG",
    r"General Motors|\bGM\b": "GM", r"\bFord\b": "F", r"Walmart": "WMT", r"\bMattel\b": "MAT",
    r"Goodyear": "GT", r"Exxon": "XOM", r"Chevron": "CVX", r"\bPfizer\b": "PFE", r"\bModerna\b": "MRNA",
    r"\bAT&T\b": "T", r"Comcast|\bNBC\b|MSNBC": "CMCSA", r"\bDisney\b|\bABC News\b": "DIS",
    r"\bNetflix\b": "NFLX", r"\bCNN\b|Warner Bros": "WBD", r"Coca-Cola|\bCoke\b": "KO",
    r"JPMorgan|JP Morgan": "JPM", r"Bank of America": "BAC", r"Wells Fargo": "WFC", r"Goldman": "GS",
    r"UnitedHealth": "UNH", r"\bCarrier\b": "CARR", r"\bMerck\b": "MRK", r"Eli Lilly|\bLilly\b": "LLY",
    r"Johnson & Johnson": "JNJ", r"Home Depot": "HD", r"Caterpillar": "CAT", r"John Deere|\bDeere\b": "DE",
    r"Palantir": "PLTR", r"\bOracle\b": "ORCL", r"\bIBM\b": "IBM", r"\bMicron\b": "MU", r"\bAMD\b": "AMD",
    r"Qualcomm": "QCOM", r"Raytheon|\bRTX\b": "RTX", r"Northrop": "NOC", r"General Dynamics": "GD",
    r"Anheuser|Bud Light": "BUD", r"\bTarget\b stores|\bTarget Corp": "TGT", r"Costco": "COST",
    r"\bNike\b": "NKE", r"Starbucks": "SBUX", r"McDonald": "MCD", r"\bUber\b": "UBER", r"Coinbase": "COIN",
    r"Broadcom": "AVGO", r"\bTSMC\b|Taiwan Semiconductor": "TSM", r"Novo Nordisk": "NVO", r"\bCVS\b": "CVS",
    r"Paramount": "PARA", r"\bFox News\b|\bFox Corp": "FOXA", r"New York Times": "NYT", r"\bX\.com\b": "",
    r"Wolfspeed": "WOLF", r"Cleveland-Cliffs": "CLF", r"\bNucor\b": "NUE", r"Alcoa": "AA",
    r"Southwest Airlines": "LUV", r"Delta Air": "DAL", r"United Airlines": "UAL", r"American Airlines": "AAL",
    r"Mastercard": "MA", r"\bVisa\b": "V", r"Blackstone": "BX", r"BlackRock": "BLK",
}
COMPANY_RX = [(re.compile(k), v) for k, v in COMPANIES.items() if v]
from .news_feed import ACTION, PLAN, RUMOR, MARKET  # noqa: E402

MAX_SYMBOLS = 5
DEDUP_DAYS = 3        # the same speaker on the same target: one statement per 3 days
USUAL_WIN = (126, 6)  # usual move = std of days i-126 .. i-6
BIG_Z = 2.0
PLACEBO_N = 5
NICHE_N = 15          # companies per niche basket
MIN_N = 20            # report a group only with at least 20 statements
START = "2009-01-01"


# ---------------------------------------------------------------- statements
def _kind(t: str) -> str:
    if RUMOR.search(t):
        return "rumor"
    if ACTION.search(t):
        return "action"
    if PLAN.search(t):
        return "plan_or_threat"
    return "remark"


def _speakers(title: str) -> list[str]:
    """Speakers named in a title AND quoted / reported (a verb within 80 characters after the name)."""
    out = []
    for k, rx in SPEAKER_RX.items():
        m = rx.search(title)
        if not m:
            continue
        tail = title[m.end(): m.end() + 80]
        if SAY_RX.search(tail) or tail[:3].lstrip().startswith(":") or re.match(r"['’]s (?:comments?|remarks?|"
                                                                                 r"warning|posts?|tweets?|letter|words|"
                                                                                 r"call|plan|order|threat)", tail):
            out.append(k)
    if "huang" in out and not re.search(r"Jensen|Nvidia", title):
        out.remove("huang")                      # another Huang
    return out


def _universe() -> tuple[set[str], pd.DataFrame]:
    m = store.load_table("bt_cik_map")
    return set(m.code[m.max_dv63.fillna(0) >= 1e6].astype(str)), m


def _codes(sym: str, universe: set[str]) -> list[str]:
    out = []
    for s in str(sym or "").split(","):
        s = s.strip()
        if s.endswith(".US"):
            c = s[:-3].replace(".", "-")
            if c in universe:
                out.append(c)
    return out


def _named(text: str) -> list[str]:
    return sorted({v for rx, v in COMPANY_RX if rx.search(text)})


def extract() -> pd.DataFrame:
    """One row per (statement, speaker): source, time, date_only, title, text, speaker, kind, tagged codes."""
    universe, _ = _universe()
    rows, base = [], []
    rng = np.random.default_rng(11)
    for f in sorted(glob.glob(str(NEWS_DIR / "*.parquet"))):
        d = pd.read_parquet(f, columns=["date", "title", "symbols"]).dropna(subset=["title"])
        hit = d.title.str.contains(ANY_SPEAKER, na=False)
        for r in d[hit].itertuples():
            sp = _speakers(r.title)
            codes = _codes(r.symbols, universe)
            codes = codes if len(codes) <= MAX_SYMBOLS else []
            for s in sp:
                rows.append({"source": "news", "time": r.date, "date_only": False, "speaker": s,
                             "title": r.title, "text": "", "codes": ",".join(codes)})
        rest = d[~hit].dropna(subset=["symbols"])
        rest = rest.assign(codes=[_codes(s, universe) for s in rest.symbols])
        rest = rest[rest.codes.str.len().between(1, MAX_SYMBOLS)]
        take = rest.sample(min(len(rest), 600), random_state=int(rng.integers(1e9)))
        base += [{"source": "news", "time": r.date, "date_only": False, "speaker": "_ordinary", "title": r.title,
                  "text": "", "codes": ",".join(r.codes)} for r in take.itertuples()]
    t = store.load_table("stmt_truth")
    t = t[t.text.fillna("").str.len() > 20]
    rows += [{"source": "truth", "time": r.time, "date_only": False, "speaker": "trump", "title": r.text[:300],
              "text": r.text, "codes": ""} for r in t.itertuples()]
    p = store.load_table("stmt_presdocs")
    pdate = pd.to_datetime(p.date)
    p_sp = np.select([pdate < "2017-01-20", pdate < "2021-01-20", pdate < "2025-01-20"], ["obama", "trump", "biden"], "trump")
    rows += [{"source": "presdocs", "time": d, "date_only": True, "speaker": sp, "title": str(r.title),
              "text": str(r.text or "")[:8000], "codes": ""} for r, d, sp in zip(p.itertuples(), pdate, p_sp)]
    fr = store.load_table("news_fedreg")
    fr = fr[(fr.type == "Presidential Document") | fr.significant.fillna(False).astype(bool)]
    rows += [{"source": "fedreg", "time": pd.Timestamp(r.signing_date if pd.notna(r.signing_date) else r.publication_date),
              "date_only": True, "speaker": "president_doc" if r.type == "Presidential Document" else "agency_rule",
              "title": str(r.title), "text": str(r.abstract or ""), "codes": ""} for r in fr.itertuples()]
    s = pd.DataFrame(rows + base)
    s["time"] = pd.to_datetime(s.time)
    s = s[s.time >= START].reset_index(drop=True)
    s["kind"] = [_kind(t) for t in s.title]
    s["sp_type"] = s.speaker.map(lambda k: SPEAKERS[k][1] if k in SPEAKERS else
                                 {"_ordinary": "ordinary", "obama": "official", "president_doc": "official",
                                  "agency_rule": "official"}.get(k, "official"))
    store.save_table(s, "stmt_impact_statements")
    log.info("statement-impact: %d statements (%d ordinary)", len(s), int((s.speaker == "_ordinary").sum()))
    return s


# ------------------------------------------------------------------- targets
def _sector_table() -> pd.DataFrame:
    s = pd.read_csv(CONFIG_DIR / "stmt_sectors.csv").fillna("")
    s["rx"] = s.regex.map(re.compile)
    return s


def _niche_table() -> pd.DataFrame:
    t = pd.read_csv(CONFIG_DIR / "sec_themes.csv")
    t["phrases"] = t["query"].map(lambda q: re.findall(r'"([^"]+)"', q))
    t["rx"] = t.phrases.map(lambda ps: re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(p) for p in ps) + r")(?![\w-])",
                                                  re.I if not any(p.isupper() and len(p) <= 4 for p in ps) else 0))
    return t


def targets(s: pd.DataFrame) -> pd.DataFrame:
    """Explode statements into (statement, target) rows."""
    sec, nic = _sector_table(), _niche_table()
    out = []
    for r in s.itertuples():
        text = r.title if r.source == "news" else f"{r.title} {r.text}"
        need = 1 if len(text) <= 300 else 2
        own = set(SPEAKERS.get(r.speaker, ("", "", "", []))[3])
        codes = [c for c in r.codes.split(",") if c] if r.codes else []
        codes = sorted(set(codes) | set(_named(text if r.source != "presdocs" else r.title)))
        for c in codes:
            out.append((r.Index, "company", c, c in own))
        for x in sec.itertuples():
            if len(x.rx.findall(text)) >= need:
                out.append((r.Index, "sector", x.sector, False))
        for x in nic.itertuples():
            if len(x.rx.findall(text)) >= need:
                out.append((r.Index, "niche", x.theme, False))
        if MARKET.search(r.title):
            out.append((r.Index, "market", "SPY", False))
    t = pd.DataFrame(out, columns=["sid", "level", "target", "own"])
    return t.merge(s[["source", "time", "date_only", "speaker", "sp_type", "kind", "title"]], left_on="sid",
                   right_index=True)


def _dedup(e: pd.DataFrame) -> pd.DataFrame:
    """One statement per (speaker, source group, target) every DEDUP_DAYS days: the first article."""
    e = e.sort_values("time")
    e["grp"] = np.where(e.source == "news", "news", e.source)
    keep, last = [], {}
    for r in e[["speaker", "grp", "level", "target", "time"]].itertuples():
        k = (r.speaker, r.grp, r.level, r.target)
        if k in last and (r.time - last[k]).days < DEDUP_DAYS:
            continue
        last[k] = r.time
        keep.append(r.Index)
    return e.loc[keep].drop(columns="grp")


# -------------------------------------------------------------------- prices
def _returns(codes: set[str]) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Daily abnormal log returns vs SPY: stocks, sector ETFs; column SPY = SPY itself."""
    b = store.load_table("bt_benchmarks")
    spy = b[b.code == "SPY"].set_index("date").adj_close.sort_index()
    spy = spy[spy.index >= "2007-06-01"]
    days = spy.index
    px = pd.read_parquet(CLEAN_DIR / "bt_prices.parquet", columns=["date", "code", "adj_close"],
                         filters=[("code", "in", sorted(codes)), ("date", ">=", pd.Timestamp("2007-06-01"))])
    w = px.pivot_table(index="date", columns="code", values="adj_close").reindex(days).ffill(limit=3)
    etf = store.load_table("stmt_etf_prices")
    etf = etf[etf.code != "SPY"].pivot_table(index="date", columns="code", values="adj_close")
    etf.columns = ["ETF:" + c for c in etf.columns]
    w = w.join(etf.reindex(days).ffill(limit=3), how="left")
    lr = np.log(w).diff().clip(-1.5, 1.5)
    spy_lr = np.log(spy).diff()
    abn = lr.sub(spy_lr, axis=0).astype("float32")
    abn["SPY"] = spy_lr.astype("float32")
    return abn, days


def _day0(e: pd.DataFrame, days: pd.DatetimeIndex) -> np.ndarray:
    t = pd.to_datetime(e.time)
    exact = ~e.date_only.to_numpy()
    ny = t.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    d = np.where(exact, (ny.dt.normalize() + pd.to_timedelta((ny.dt.hour >= 16).astype(int), unit="D")).to_numpy(),
                 t.dt.normalize().to_numpy())
    pos = days.searchsorted(pd.DatetimeIndex(d))
    pos[pos >= len(days)] = -1
    return pos


class _Baskets:
    """Niche baskets: the NICHE_N companies writing most about a theme in the 12 months before (point in time)."""
    def __init__(self, universe: set[str], cmap: pd.DataFrame):
        h = store.load_table("sec_theme_hits")[["theme", "month", "cik"]]
        m = cmap[cmap.code.isin(universe)].sort_values("max_dv63", ascending=False).drop_duplicates("cik")
        self.code = m.set_index("cik").code
        h = h[h.cik.isin(self.code.index)]
        h["m"] = pd.PeriodIndex(h.month, freq="M")
        self.h = h.groupby(["theme", "m", "cik"]).size().rename("n").reset_index()
        self.cache: dict = {}

    def get(self, theme: str, when: pd.Timestamp) -> list[str]:
        m = pd.Period(when, freq="M")
        key = (theme, m)
        if key not in self.cache:
            x = self.h[(self.h.theme == theme) & (self.h.m < m) & (self.h.m >= m - 12)]
            top = x.groupby("cik").n.sum().sort_values(ascending=False).head(NICHE_N)
            self.cache[key] = [self.code[c] for c in top.index]
        return self.cache[key]


def measure() -> pd.DataFrame:
    s = store.load_table("stmt_impact_statements")
    t = targets(s)
    t = _dedup(t)
    universe, cmap = _universe()
    sec = _sector_table().set_index("sector")
    baskets = _Baskets(universe, cmap)
    # members of each target
    mem = []
    for r in t.itertuples():
        if r.level == "company":
            mem.append([r.target])
        elif r.level == "sector":
            mem.append(["ETF:" + sec.loc[r.target, "etf"]])
        elif r.level == "niche":
            mem.append(baskets.get(r.target, r.time))
        else:
            mem.append(["SPY"])
    t["members"] = mem
    # sector pure plays as an extra target
    pure = t[t.level == "sector"].copy()
    pure["level"] = "sector_pure"
    pure["members"] = [[c for c in str(sec.loc[x, "tickers"]).split(";") if c] for x in pure.target]
    pure = pure[pure.members.str.len() >= 3]
    t = pd.concat([t, pure], ignore_index=True)
    t = t[t.members.str.len() > 0].reset_index(drop=True)
    codes = {c for m in t.members for c in m if not c.startswith("ETF:") and c != "SPY"}
    abn, days = _returns(codes)
    a = abn.to_numpy()
    col = {c: i for i, c in enumerate(abn.columns)}
    t["i0"] = _day0(t, days)
    t = t[t.i0 >= USUAL_WIN[0]].reset_index(drop=True)
    rng = np.random.default_rng(5)
    z0, zm1, z1, zp, n_m = [], [], [], [], []
    for r in t.itertuples():
        cols = [col[c] for c in r.members if c in col]
        if not cols:
            z0.append(np.nan); zm1.append(np.nan); z1.append(np.nan); zp.append([np.nan] * PLACEBO_N); n_m.append(0)
            continue
        i_abs = int(r.i0)
        base = max(0, i_abs - 400)
        sub = a[base:i_abs + 260, cols]
        with np.errstate(all="ignore"):
            ser = np.nanmean(sub, axis=1) if len(cols) > 1 else sub[:, 0]

        def z(i, two=False):
            lo, hi = i - USUAL_WIN[0], i - USUAL_WIN[1]
            if lo < 0 or i + (1 if two else 0) >= len(ser):
                return np.nan
            w = ser[lo:hi]
            if np.isfinite(w).sum() < 60:
                return np.nan
            sd = np.nanstd(w)
            if not np.isfinite(sd) or sd == 0:
                return np.nan
            v = ser[i] + (ser[i + 1] if two else 0.0)
            return v / (sd * (np.sqrt(2) if two else 1.0))
        two = bool(r.date_only)
        i = i_abs - base
        z0.append(z(i, two)); zm1.append(z(i - 1 - (1 if two else 0), two)); z1.append(z(i + (2 if two else 1), two))
        # placebo: 5 random days within a year of the statement, at least 10 days away
        cand = rng.integers(max(USUAL_WIN[0], i - 250), max(USUAL_WIN[0] + 1, min(len(ser) - 2, i + 250)),
                            size=PLACEBO_N * 3)
        cand = [c for c in cand if abs(c - i) > 10][:PLACEBO_N]
        zp.append([z(int(c), two) for c in cand] + [np.nan] * (PLACEBO_N - len(cand)))
        n_m.append(len(cols))
    t["z0"], t["zm1"], t["z1"], t["n_members"] = z0, zm1, z1, n_m
    zp = np.array(zp, dtype=float)
    for k in range(PLACEBO_N):
        t[f"zp{k}"] = zp[:, k]
    t["day0"] = days[t.i0.to_numpy()]
    t = t.dropna(subset=["z0"]).drop(columns=["members", "i0"])
    store.save_table(t, "stmt_impact_events")
    log.info("statement-impact: %d measured (statement, target) pairs", len(t))
    return t


# -------------------------------------------------------------------- report
def _g(x: pd.DataFrame) -> dict:
    big = (x.z0.abs() >= BIG_Z)
    pl = x[[f"zp{k}" for k in range(PLACEBO_N)]].abs().to_numpy()
    pl_share = float(np.nanmean(pl >= BIG_Z)) if np.isfinite(pl).any() else np.nan
    n = len(x)
    share = float(big.mean())
    se = np.sqrt(max(pl_share, 1e-6) * (1 - pl_share) / max(n, 1))
    period = np.where(x.day0 < "2024-01-01", "early", "late")
    res = {"n": n, "big_pct": round(share * 100, 1), "placebo_big_pct": round(pl_share * 100, 1),
           "lift": round(share / pl_share, 2) if pl_share > 0 else None,
           "t": round((share - pl_share) / se, 1) if se > 0 else None,
           "mean_abs_z": round(float(x.z0.abs().mean()), 2),
           "day_before_big_pct": round(float((x.zm1.abs() >= BIG_Z).mean()) * 100, 1),
           "day_after_big_pct": round(float((x.z1.abs() >= BIG_Z).mean()) * 100, 1)}
    for p in ["early", "late"]:
        y = x[period == p]
        if len(y) >= 10:
            ppl = y[[f"zp{k}" for k in range(PLACEBO_N)]].abs().to_numpy()
            res[f"lift_{p}"] = round(float((y.z0.abs() >= BIG_Z).mean()) / max(float(np.nanmean(ppl >= BIG_Z)), 1e-6), 2)
            res[f"n_{p}"] = int(len(y))
    return res


def report() -> dict:
    e = store.load_table("stmt_impact_events")
    e = e[~e.own]                                   # a CEO on his own company is company news
    res: dict = {"by_source_level": {}, "by_speaker_level": {}, "by_kind": {}, "by_target": {},
                 "by_speaker_target": {}, "top_events": []}
    for (src, lvl), x in e.groupby(["source", "level"]):
        if len(x) >= MIN_N:
            res["by_source_level"][f"{src}|{lvl}"] = _g(x)
    for (sp, lvl), x in e.groupby(["speaker", "level"]):
        if len(x) >= MIN_N:
            res["by_speaker_level"][f"{sp}|{lvl}"] = _g(x)
    for (tp, kd, lvl), x in e[e.speaker != "_ordinary"].groupby(["sp_type", "kind", "level"]):
        if len(x) >= MIN_N:
            res["by_kind"][f"{tp}|{kd}|{lvl}"] = _g(x)
    for (lvl, tg), x in e[(e.speaker != "_ordinary") & e.level.isin(["sector", "sector_pure", "niche"])].groupby(
            ["level", "target"]):
        if len(x) >= MIN_N:
            res["by_target"][f"{lvl}|{tg}"] = _g(x)
    for (sp, lvl, tg), x in e[(e.speaker != "_ordinary") & e.level.isin(["sector_pure", "niche", "sector"])].groupby(
            ["speaker", "level", "target"]):
        if len(x) >= MIN_N:
            res["by_speaker_target"][f"{sp}|{lvl}|{tg}"] = _g(x)
    top = e[(e.speaker != "_ordinary") & (e.level != "company")].assign(az=e.z0.abs()).nlargest(60, "az")
    res["top_events"] = [{"day0": str(r.day0.date()), "speaker": r.speaker, "level": r.level, "target": r.target,
                          "z0": round(float(r.z0), 1), "zm1": round(float(r.zm1), 1) if pd.notna(r.zm1) else None,
                          "title": r.title[:160]} for r in top.itertuples()]
    store.raw_path("checks", "statement_impact.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res


def run(action: str | None = "all") -> None:
    action = action or "all"
    if action in ("extract", "all"):
        extract()
    if action in ("measure", "all"):
        measure()
    if action in ("report", "all"):
        report()
