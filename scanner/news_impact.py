"""Page 4: how strongly a statement usually moves stocks, and what the stocks
really did (user OK 2026-12-23; `docs/rules_news_he.md`).

1. weights   table `statement_weights` from the past test (`stmt_impact_events`):
   power = share of big moves (|z| >= 2) on statement days / the share on
   ordinary days of the same stocks. Rules:
     * one case per target and DAY (several people on the same day = one case);
     * shrunk to 1 (gamma-Poisson, `PRIOR` expected big moves), so few cases
       cannot give a high power;
     * only what repeats in BOTH periods (before / since 2024, >= 10 cases in
       each, both on the same side of 1) and is unlikely by chance (`MAX_P`);
       otherwise the power is 1. Control: `false_alarms` runs the same rules on
       random days instead of statement days.
   Order: speaker + subject, else the subject. (Type of speaker + kind is in the
   table but NOT used: not more powers than on random days.) On a company
   the power is against an ORDINARY ARTICLE (any article comes with a move x2).
2. outcomes  every journaled statement: the move of its sector / niche /
   company on the day, in units of its usual day -> `news_feed_outcomes`.
3. cards     the key figures: last statements, past power, threat -> action.
4. chains    `config/supply_chains.csv` (hand-made), cheap / fair stocks in it.

The size of a move only, never its direction. Weight in any score: zero.
python -m scanner news-feed [weights|outcomes]
"""
from __future__ import annotations

import json
import logging
import re
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.stats import poisson

from . import store
from . import statement_impact as si
from .settings import CONFIG_DIR

log = logging.getLogger(__name__)
SPLIT = pd.Timestamp("2024-01-01")
PRIOR = 5.0           # expected big moves of prior weight at power 1 (or the subject's power)
MIN_TARGET, MIN_SPEAKER, MIN_PERIOD = 20, 30, 10
EDGE = 0.10           # both periods at least this far from 1, on the same side
STRONG, SOME = 1.5, 1.2
MAX_P = 0.01          # without this, speaker + subject powers >= 1.2 were as many as on random days (2026-12-23)
USUAL_N, USUAL_SHARE = 100, 0.057   # the general share of big days (placebo, all targets)
MEMBER_CLIP, GLITCH = 0.4, 1.1       # live: a member counts up to +-50% a day; one stock x3 in a day = a data error
TESTED_N = 60         # that many cases without a repeating effect = "tested, no effect"
ZP = [f"zp{k}" for k in range(si.PLACEBO_N)]
CARD_DAYS, THREAT_DAYS = 14, 60
THREAT = re.compile(
    r"(?i)\bthreat(?:en|ens|ened|ening)?\b|\bvow(?:s|ed)?\b|\bplan(?:s|ning)? to\b|\bpropos(?:es|ed|ing)\b|"
    r"\bto (?:impose|ban|cut|raise|end|slap|hike|block|sign)\b|\bpledges?\b|\bintends?\b|\bconsider(?:s|ing)\b|"
    r"\bweigh(?:s|ing)\b|\bwill (?:impose|ban|cut|raise|end|sign|be imposing|be putting|put|order|charge|announce)\b")
SOURCE_SPEAKERS = {"truth": ["trump"], "wh_actions": ["president_doc", "trump"], "wh_statements": ["white_house"],
                   "war_releases": ["pentagon"], "treasury": ["treasury"], "energy": ["energy_dept"],
                   "ustr": ["trade_rep"]}


# ------------------------------------------------------------------- weights
def _power(x: pd.DataFrame, prior: float = 1.0, base: dict | None = None) -> dict:
    """base: multiply the expected share by this (per period), e.g. the lift of an ordinary article."""
    big = x.z0.abs() >= si.BIG_Z
    late = x.day0 >= SPLIT
    pl = x[ZP].abs()
    share = pl.ge(si.BIG_Z).where(pl.notna())

    def expected(mask, b):
        # the ordinary share, steadied with USUAL_N ordinary days at the general share
        q = share[mask].to_numpy(dtype=float)
        m = (np.nansum(q) + USUAL_N * USUAL_SHARE) / (np.isfinite(q).sum() + USUAL_N)
        return m * b * int(mask.sum())
    b = base or {"all": 1.0, "early": 1.0, "late": 1.0}
    everything = pd.Series(True, index=x.index)
    n, k, e = len(x), int(big.sum()), expected(everything, b["all"])
    res = {"n": n, "big": k, "expected": e, "lift": k / e if e > 0 else np.nan,
           "day_before_pct": float((x.zm1.abs() >= si.BIG_Z).mean() * 100)}
    for name, m in (("early", ~late), ("late", late)):
        ex = expected(m, b[name])
        res[f"n_{name}"] = int(m.sum())
        res[f"lift_{name}"] = big[m].sum() / ex if ex > 0 else np.nan
    enough = min(res["n_early"], res["n_late"]) >= MIN_PERIOD
    le, ll = res["lift_early"], res["lift_late"]
    up = le >= 1 + EDGE and ll >= 1 + EDGE
    down = le <= 1 - EDGE and ll <= 1 - EDGE
    # chance of so many (so few) big moves on ordinary days
    res["p"] = float(poisson.sf(k - 1, e) if k >= e else poisson.cdf(k, e)) if e > 0 else 1.0
    res["repeats"] = bool(enough and (up or down) and res["p"] < MAX_P)
    res["status"] = "repeats" if res["repeats"] else "one_period" if not enough else "no_effect"
    shrunk = (k + PRIOR * prior) / (e + PRIOR) if e == e else 1.0
    res["power"] = float(shrunk) if res["repeats"] else float(prior)
    return res


def _days(x: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    return x.sort_values("time").drop_duplicates(by + ["target", "day0"])


def _count(w: pd.DataFrame) -> dict:
    return {s: int(((w.scope == s) & w.repeats & (w.power >= SOME)).sum())
            for s in ("subject", "speaker_subject", "type", "speaker_company")}


def _fake(k: int) -> dict:
    e = store.load_table("stmt_impact_events")
    e["z0"] = e[f"zp{k}"]
    e[f"zp{k}"] = np.nan
    return _count(build_weights(e.dropna(subset=["z0"]), save=False))


def false_alarms() -> dict:
    """How many powers >= SOME appear when random days replace the statement days."""
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(3) as ex:
        fake = list(ex.map(_fake, range(si.PLACEBO_N)))
    res = {"real": _count(store.load_table("statement_weights")), "random_days": fake}
    store.raw_path("checks", "statement_weights.json").write_text(json.dumps(res, indent=1))
    return res


def build_weights(e: pd.DataFrame | None = None, save: bool = True) -> pd.DataFrame:
    e = store.load_table("stmt_impact_events") if e is None else e
    e = e[~e.own]
    talk = e[e.speaker != "_ordinary"]
    rows = []
    # subject: a sector has two measures (ETF, pure plays); the repeating / stronger one counts
    subj = {}
    for (lvl, tg), x in _days(talk[talk.level != "company"], ["level"]).groupby(["level", "target"]):
        if len(x) < MIN_TARGET:
            continue
        r = {"scope": "subject", "level": "sector" if lvl == "sector_pure" else lvl, "target": tg, "measure": lvl} | _power(x)
        key = (r["level"], tg)
        old = subj.get(key)
        if old is None or (r["repeats"], abs(np.log(r["power"]))) > (old["repeats"], abs(np.log(old["power"]))):
            subj[key] = r
    rows += subj.values()
    # speaker + subject, shrunk to the subject's own power
    st = {}
    for (sp, lvl, tg), x in _days(talk[talk.level != "company"], ["speaker", "level"]).groupby(
            ["speaker", "level", "target"]):
        if len(x) < MIN_SPEAKER:
            continue
        lv = "sector" if lvl == "sector_pure" else lvl
        prior = subj[(lv, tg)]["power"] if (lv, tg) in subj else 1.0
        r = {"scope": "speaker_subject", "speaker": sp, "level": lv, "target": tg, "measure": lvl} | _power(x, prior)
        old = st.get((sp, lv, tg))
        if old is None or (r["repeats"], r["power"]) > (old["repeats"], old["power"]):
            st[(sp, lv, tg)] = r
    rows += st.values()
    # type of speaker + kind, over all subjects of a level
    for (tp, kd, lvl), x in _days(talk[talk.level.isin(["sector", "niche", "market"])],
                                  ["sp_type", "kind", "level"]).groupby(["sp_type", "kind", "level"]):
        if len(x) >= MIN_SPEAKER:
            rows.append({"scope": "type", "sp_type": tp, "kind": kd, "level": lvl, "measure": lvl} | _power(x))
    # company: against an ordinary article
    o = e[(e.speaker == "_ordinary") & (e.level == "company")]
    base = {}
    for name, m in (("all", o.day0.notna()), ("early", o.day0 < SPLIT), ("late", o.day0 >= SPLIT)):
        y = o[m]
        pl = y[ZP].abs()
        usual = float(np.nanmean(pl.ge(si.BIG_Z).where(pl.notna()).to_numpy())) if len(y) else np.nan
        base[name] = float((y.z0.abs() >= si.BIG_Z).mean()) / usual if usual and usual > 0 else 1.0
    for sp, x in _days(talk[talk.level == "company"], ["speaker"]).groupby("speaker"):
        if len(x) >= MIN_SPEAKER:
            rows.append({"scope": "speaker_company", "speaker": sp, "level": "company", "measure": "company"}
                        | _power(x, base=base))
    w = pd.DataFrame(rows)
    for c in ("speaker", "sp_type", "kind", "target"):
        w[c] = w[c].fillna("") if c in w else ""
    if not save:
        return w
    store.raw_path("checks", "threat_history.json").unlink(missing_ok=True)      # rebuilt with the new data
    store.save_table(w, "statement_weights")
    log.info("statement weights: %d groups, %d repeat in both periods", len(w), int(w.repeats.sum()))
    return w


class Weights:
    """Lookup for a new statement."""
    def __init__(self, w: pd.DataFrame | None = None):
        if w is None:
            w = store.load_table("statement_weights") if store.has_table("statement_weights") else build_weights()
        self.w = w
        self.ix = {(r.scope, r.speaker, r.sp_type, r.kind, r.level, r.target): r for r in w.itertuples()}

    def _one(self, speakers, level, target):
        best = None
        for s in speakers:
            r = self.ix.get(("speaker_subject", s, "", "", level, target))
            if r is not None and r.repeats and (best is None or r.power > best[0]):
                best = (r.power, "speaker_subject", r.n, target)
        if best:
            return best
        r = self.ix.get(("subject", "", "", "", level, target))
        if r is not None:
            basis = "subject" if r.repeats else "one_period" if r.status == "one_period" else "no_effect"
            return r.power, basis, r.n, target
        return None

    def score(self, speakers: list[str], who: str, sectors: list[str], niches: list[str],
              market: bool, company: bool) -> tuple[float, str, int, str]:
        """(power, basis, cases, subject); NaN = nothing known. Only officials and influential people were tested."""
        if who not in ("official", "person"):
            return np.nan, "", 0, ""
        c = [self._one(speakers, "sector", s) for s in sectors]
        c += [self._one(speakers, "niche", s) for s in niches]
        if market and not sectors:
            c.append(self._one(speakers, "market", "SPY"))
        c = [x for x in c if x]
        if not c and company:
            for s in speakers:
                r = self.ix.get(("speaker_company", s, "", "", "company", ""))
                if r is not None:
                    c.append((r.power, "company" if r.repeats else "company_same", r.n, ""))
        return max(c, key=lambda x: x[0]) if c else (np.nan, "", 0, "")


def adjust(power: float, basis: str, n: int) -> int:
    """Points added to the rule-based importance."""
    if power != power:
        return 0
    if power >= STRONG:
        return 2
    if power >= SOME:
        return 1
    return -1 if basis == "no_effect" and n >= TESTED_N else 0


def speaker_keys(source: str, title: str, subtype_rule: bool = False) -> list[str]:
    """Who speaks: by the official source, else named in the title with a statement verb."""
    if source == "fedreg":
        return ["agency_rule"] if subtype_rule else ["president_doc", "trump"]
    if source in SOURCE_SPEAKERS:
        return SOURCE_SPEAKERS[source]
    return si._speakers(title)


# ------------------------------------------------------------------- targets
def niche_members(themes: set[str]) -> dict[str, list[str]]:
    """The companies that wrote most about a niche in the last 12 months (as in the test)."""
    if not themes or not store.has_table("sec_theme_hits"):
        return {}
    universe, cmap = si._universe()
    b = si._Baskets(universe, cmap)
    return {t: b.get(t, pd.Timestamp.today()) for t in themes}


def item_targets(c: pd.DataFrame) -> pd.DataFrame:
    sec = si._sector_table().set_index("sector")
    out = []
    for r in c.itertuples():
        for s in filter(None, str(r.sectors or "").split(";")):
            if s in sec.index:
                out.append((r.id, "sector", s, ["ETF:" + sec.at[s, "etf"]]))
                pure = [x for x in sec.at[s, "tickers"].split(";") if x]
                if len(pure) >= 3:
                    out.append((r.id, "sector_pure", s, pure))
        for s in filter(None, str(r.niches or "").split(";")):
            out.append((r.id, "niche", s, None))
        for s in filter(None, str(r.companies or "").split(";")):
            out.append((r.id, "company", s, [s]))
        if r.breadth == "market":
            out.append((r.id, "market", "SPY", ["SPY"]))
    t = pd.DataFrame(out, columns=["id", "level", "target", "members"])
    nm = niche_members(set(t[t.level == "niche"].target))
    t["members"] = [nm.get(g, []) if lv == "niche" else m for lv, g, m in zip(t.level, t.target, t.members)]
    return t[t.members.str.len() > 0].reset_index(drop=True)


# ------------------------------------------------------------------ outcomes
def _closed_until(now: pd.Timestamp | None = None) -> pd.Timestamp:
    """The last calendar day whose New York session is over."""
    ny = (now or pd.Timestamp.now(tz="UTC")).tz_convert("America/New_York")
    d = ny.normalize().tz_localize(None)
    return d if ny.hour * 60 + ny.minute >= 16 * 60 + 15 else d - pd.Timedelta(days=1)


def _prices(codes: set[str]) -> pd.DataFrame:
    """Adjusted closes, one year, straight from Yahoo (one consistent source for ETFs and stocks)."""
    from .sources import yahoo
    sym = {c: ("BTC-USD" if c.startswith("ETF:BTC") else c.removeprefix("ETF:")) for c in codes | {"SPY"}}
    d = yahoo.download_prices(sorted(set(sym.values())), period="1y")
    if d.empty:
        return pd.DataFrame()
    w = d.assign(date=pd.to_datetime(d.date).dt.tz_localize(None).dt.normalize()).pivot_table(
        index="date", columns="ticker", values="adj_close")
    w = w.reindex(w["SPY"].dropna().index).ffill(limit=2)
    return pd.DataFrame({c: w[s] for c, s in sym.items() if s in w})


def basket_z(abn: pd.DataFrame, members: list[str]) -> tuple[pd.Series, pd.Series]:
    """(daily move, move / its usual size): the same definition as the past test."""
    cols = [m for m in members if m in abn]
    if not cols:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    if len(cols) > 1:            # one tiny stock (often an unadjusted reverse split) must not move the basket
        s = abn[cols].clip(-MEMBER_CLIP, MEMBER_CLIP).mean(axis=1)
    else:
        s = abn[cols[0]].where(abn[cols[0]].abs() <= GLITCH)
    lo, hi = si.USUAL_WIN
    sd = s.shift(hi + 1).rolling(lo - hi, min_periods=60).std(ddof=0)
    return s, s / sd.where(sd > 0)


def measure_targets(t: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """t: id, level, target, members, time, date_only. Adds day0, move, z, usual_big."""
    lr = np.log(close).diff()
    abn = lr.sub(lr["SPY"], axis=0)
    abn["SPY"] = lr["SPY"]
    t = t.assign(i0=si._day0(t, close.index)) if len(t) else t.assign(i0=[])
    cache, rows = {}, []
    for r in t.itertuples():
        k = (r.level, r.target)
        if k not in cache:
            cache[k] = basket_z(abn, r.members)
        s, z = cache[k]
        last = r.i0 + (1 if r.date_only else 0)      # date only -> days 0..1 together
        if r.i0 < 0 or last >= len(s):
            continue
        mv, zz = float(s.iloc[r.i0]), float(z.iloc[r.i0])
        if r.date_only:
            mv += float(s.iloc[last])
            sd = float(s.iloc[r.i0]) / zz if zz else np.nan
            zz = mv / (sd * np.sqrt(2)) if sd == sd and sd != 0 else np.nan
        if zz != zz:
            continue
        rows.append({"id": r.id, "level": r.level, "target": r.target, "day0": close.index[r.i0],
                     "last_day": close.index[last], "move": mv, "z": zz, "big": abs(zz) >= si.BIG_Z,
                     "usual_big": float((z.tail(120).dropna().abs() >= si.BIG_Z).mean()),
                     "n_members": len([m for m in r.members if m in close])})
    return pd.DataFrame(rows)


def outcomes(c: pd.DataFrame | None = None) -> pd.DataFrame:
    """End of day: what did the stocks of every journaled statement do? Measured once, never rewritten."""
    c = store.load_table("news_feed_classified") if c is None else c
    old = store.load_table("news_feed_outcomes") if store.has_table("news_feed_outcomes") else pd.DataFrame()
    c = c[c.time >= pd.Timestamp.today() - pd.Timedelta(days=30)]
    if not old.empty:
        c = c[~c.id.isin(old.id)]
    # a page without dates: usable only once we follow it (first seen after its first collection day)
    feed = store.load_table("news_feed", columns=["id", "source", "seen"])
    first = feed.groupby("source").seen.min().dt.normalize()
    c = c.merge(feed[["id", "seen"]], on="id")
    known = c.time_known.fillna(True).astype(bool)
    c = c[known | (c.seen.dt.normalize() > c.source.map(first))]
    c = c.assign(date_only=(c.source == "fedreg") | ~c.time_known.fillna(True).astype(bool))
    t = item_targets(c)
    if t.empty:
        return old
    t = t.merge(c[["id", "time", "date_only"]], on="id")
    close = _prices({m for x in t.members for m in x})
    if close.empty or "SPY" not in close:
        raise RuntimeError("news outcomes: no prices from Yahoo")
    close = close[close.index <= _closed_until()]
    new = measure_targets(t, close)
    if new.empty:
        return old
    new["measured"] = pd.Timestamp.today().normalize()
    allo = pd.concat([old, new], ignore_index=True)
    store.save_table(allo, "news_feed_outcomes")
    log.info("news outcomes: %d new (statement, target) pairs, %d waiting for a close",
             len(new), t.id.nunique() - new.id.nunique())
    return allo


def live_check(o: pd.DataFrame | None = None, j: pd.DataFrame | None = None) -> dict:
    """Does the power given in advance hold live? One case per target and day; the weight as journaled."""
    o = store.load_table("news_feed_outcomes") if o is None else o
    j = store.load_table("news_feed_journal") if j is None else j
    if "impact" not in j:
        return {}
    x = o.merge(j[["id", "impact"]], on="id").dropna(subset=["impact"]).sort_values("impact", ascending=False)
    x = x.drop_duplicates(["level", "target", "day0"])
    g = np.select([x.impact >= STRONG, x.impact >= SOME], ["strong", "some"], "none")
    res = {k: {"n": len(y), "big": int(y.big.sum()), "expected": round(float(y.usual_big.sum()), 1)}
           for k, y in x.groupby(g)}
    store.raw_path("checks", "news_live.json").write_text(json.dumps(res, indent=1))
    return res


# --------------------------------------------------------------------- cards
def _tag(titles: pd.Series) -> list[list[str]]:
    sec = si._sector_table()
    return [[s.sector for s in sec.itertuples() if len(s.rx.findall(t)) >= (1 if len(t) <= 300 else 2)]
            for t in titles.fillna("").astype(str)]


def official_acts(since: pd.Timestamp | None = None) -> pd.DataFrame:
    """Presidential documents and significant rules by sector: sector, day, title, link."""
    f = store.load_table("news_fedreg")
    f = f[(f.type == "Presidential Document") | f.significant.fillna(False).astype(bool)]
    if since is not None:
        f = f[pd.to_datetime(f.publication_date) >= since]
    f = f.assign(sector=_tag(f.title.fillna("") + " " + f.abstract.fillna(""))).explode("sector").dropna(subset=["sector"])
    f["day"] = pd.to_datetime(f.signing_date.fillna(f.publication_date))
    return f[["sector", "day", "title", "html_url"]].sort_values("day")


def _followed(acts: dict[str, np.ndarray], sector: str, day) -> bool:
    x = acts.get(sector)
    if x is None:
        return False
    d = np.datetime64(pd.Timestamp(day))
    i = np.searchsorted(x, d, side="right")
    return bool(i < len(x) and x[i] <= d + np.timedelta64(THREAT_DAYS, "D"))


def threat_study() -> dict:
    """Saved by `weights`: reading 117k titles is too slow for every page."""
    p = store.raw_path("checks", "threat_history.json")
    if not p.exists():
        p.write_text(json.dumps(threat_history(), indent=1))
    return json.loads(p.read_text())


def threat_history(speaker: str = "trump", start: str = "2025-01-20") -> dict:
    """Share of threats on a sector followed by an official act on it within THREAT_DAYS,
    against the same share from any date (the government acts on some sectors all the time)."""
    s = store.load_table("stmt_impact_statements", columns=["speaker", "source", "time", "title"])
    acts_t = official_acts()
    acts = {k: np.sort(g.day.to_numpy()) for k, g in acts_t.groupby("sector")}
    end = acts_t.day.max() - pd.Timedelta(days=THREAT_DAYS)
    t = s[(s.speaker == speaker) & s.source.isin(["news", "truth"]) & (s.time >= start) & (s.time <= end)]
    t = t[t.title.str.contains(THREAT, na=False)]
    t = t.assign(sector=_tag(t.title)).explode("sector").dropna(subset=["sector"]).sort_values("time")
    t = t[~(t.groupby("sector").time.diff().dt.days < 20)]
    if len(t) < MIN_SPEAKER:
        return {"n": len(t)}
    days = pd.date_range(start, end, freq="7D")
    return {"n": len(t), "followed": float(np.mean([_followed(acts, k, d) for k, d in zip(t.sector, t.time)])),
            "any_date": float(np.mean([np.mean([_followed(acts, k, d) for d in days]) for k in t.sector]))}


def cards(c: pd.DataFrame, asof: pd.Timestamp) -> list[dict]:
    """The key figures who spoke in the last CARD_DAYS days."""
    w = Weights().w
    x = c[(c.time >= asof - pd.Timedelta(days=CARD_DAYS)) & (c.speaker_keys.fillna("") != "")]
    x = x.assign(key=x.speaker_keys.str.split(";")).explode("key")
    x = x[x.key.isin(si.SPEAKERS)]
    acts = official_acts(asof - pd.Timedelta(days=CARD_DAYS))
    out = []
    for key, g in x.groupby("key"):
        he, tp = si.SPEAKERS[key][:2]
        subj = w[(w.scope == "speaker_subject") & (w.speaker == key)]
        moved = subj[subj.repeats & (subj.power >= SOME)].sort_values("power", ascending=False)
        comp = w[(w.scope == "speaker_company") & (w.speaker == key)]
        card = {"key": key, "name": he, "type": tp, "n": len(g), "tested": int(len(subj)),
                "moved": [(r.level, r.target, r.power, r.n) for r in moved.itertuples()],
                "company": (float(comp.power.iloc[0]), int(comp.n.iloc[0]), bool(comp.repeats.iloc[0])) if len(comp) else None,
                "recent": g.assign(o=g.importance.map({"high": 0, "medium": 1, "low": 2})).sort_values(
                    ["o", "time"], ascending=[True, False]).head(20)}
        threats = []
        if tp == "official":
            h = g[g.title.str.contains(THREAT, na=False) & (g.sectors.fillna("") != "")]
            for r in h.sort_values("time", ascending=False).itertuples():
                for s in r.sectors.split(";"):
                    if s in {q[0] for q in threats}:
                        continue
                    a = acts[(acts.sector == s) & (acts.day > r.time.normalize())]
                    threats.append((s, r.time, r.title, a.title.iloc[0] if len(a) else "", a.html_url.iloc[0] if len(a) else ""))
        card["threats"] = threats[:4]
        out.append(card)
    rank = {"official": 0, "person": 1, "foreign": 2}
    return sorted(out, key=lambda d: (not d["moved"], rank.get(d["type"], 3), -d["n"]))


# -------------------------------------------------------------------- chains
@lru_cache(maxsize=1)
def chains() -> pd.DataFrame:
    return pd.read_csv(CONFIG_DIR / "supply_chains.csv").fillna("")


def chain_stocks(sectors: list[str], v: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Cheap / fair suppliers of the sectors: one row per stock, with its place in the chain."""
    c = chains()
    c = c[c.sector.isin(sectors)]
    t = c.assign(ticker=c.tickers.str.split(";")).explode("ticker")
    t = t.groupby("ticker", sort=False).link.agg(lambda s: ", ".join(dict.fromkeys(s))).reset_index()
    m = v[v.decision.isin(["cheap", "fair"])].merge(t, on="ticker")
    m["gap"] = m.value_per_share_weighted / m.price - 1
    return m.sort_values(["decision", "gap"], ascending=[True, False]).head(n)
