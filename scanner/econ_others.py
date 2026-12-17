"""Page 3 (macro): Fed speeches / testimony, FOMC minutes, Beige Book and
Treasury coupon auctions in the calendar (user 2026-12-17).

Sources:
- the Fed's own calendar (`www.federalreserve.gov/json/calendar.json`, host
  allowed 2026-12-17): Board members' speeches and testimony (with topic and
  place), FOMC minutes, Beige Book. Announced about a week ahead.
- Nasdaq calendar rows (`econ_nasdaq`, already collected): regional Fed
  presidents' speeches ("FOMC Member X Speaks", "Fed X Speaks") and the
  Treasury auctions of notes / bonds / TIPS with the auction yield
  (actual / previous), about two weeks ahead. Bills are left out (weekly,
  no measurable effect).
- Auctions further ahead: projected per tenor with `econ_schedule.project`
  (marked estimated, with the rule's past hit rate).

Importance, measured on days without an important release, 2019-2026
(mean |move| vs quiet days; checklist item 51): Fed CHAIR speech /
testimony S&P 500 x1.3, 2-year yield x1.5-1.7 -> "medium"; other Fed
speakers x1.0, FOMC minutes x1.1 / x0.7, Beige Book < 1, coupon auctions
~x1 (30-year: 7 days only) -> "low". Information only.
"""
from __future__ import annotations

import html
import json
import logging
import re

import numpy as np
import pandas as pd
import requests

from . import store

log = logging.getLogger("scanner")

FED_URL = "https://www.federalreserve.gov/json/calendar.json"
NY = "America/New_York"
AUCTION_RE = re.compile(r"^(\d+)-(Year|Week|Month) (Note|Bond|TIPS|Bill) Auction$")
SPEECH_RE = re.compile(r"(?:Speaks|Testifies|Testimony)$")
KIND_HE = {"speech": "נאום", "testimony": "עדות בקונגרס", "minutes": "פרוטוקול הפד", "beige": "הספר הבז'",
           "auction": "מכרז אג\"ח"}
ABOUT_HE = {
    "speech": "נאום של איש הפד. השוק מחפש רמזים לצעד הבא בריבית.",
    "testimony": "עדות בקונגרס. היו\"ר מציג את מדיניות הפד ועונה על שאלות.",
    "minutes": "הפרוטוקול של החלטת הריבית הקודמת (3 שבועות אחריה): מה חשבו חברי הוועדה.",
    "beige": "סיכום מצב הכלכלה מ-12 אזורי הפד, לפני כל החלטת ריבית.",
    "auction": "משרד האוצר מוכר אג\"ח חדשות. התשואה שנקבעה במכרז מול השוק מראה אם יש ביקוש.",
}
EFFECT_HE = {
    "chair": "בעבר (2019-2026, ימים בלי הודעה חשובה אחרת): ביום נאום או עדות של יו\"ר הפד S&P 500 זז בערך פי 1.3 "
             "מיום רגיל, ואג\"ח לשנתיים פי 1.5-1.7. הכיוון תלוי במה שנאמר.",
    "other": "בעבר לא נמדדה תנועה חריגה של השוק בימים כאלה (בערך כמו יום רגיל).",
    "auction": "בעבר לא נמדדה תנועה חריגה של השוק בימי מכרז (בערך כמו יום רגיל). "
               "מכרז חלש במיוחד (תשואה גבוהה מהשוק) יכול להזיז את האג\"ח באותו יום.",
}


def _fed_time(t: str) -> tuple[int, int]:
    m = re.match(r"(\d{1,2}):(\d{2})\s*([ap])", str(t or "").lower())
    if not m:
        return 12, 0
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "p" else 0)
    return h, int(m.group(2))


def fed_calendar() -> pd.DataFrame:
    """The Fed's calendar -> `econ_fed_calendar` (New York times, merged with older rows)."""
    r = requests.get(FED_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    ev = json.loads(r.content.decode("utf-8-sig"))["events"]
    rows = []
    for x in ev:
        typ, title = x.get("type"), str(x.get("title", "")).strip()
        if typ not in ("Speeches", "Testimony", "FOMC", "Beige") or not x.get("month"):
            continue
        h, mi = _fed_time(x.get("time"))
        for d in re.findall(r"\d+", str(x.get("days", ""))):
            try:
                ny = pd.Timestamp(f"{x['month']}-{int(d):02d}") + pd.Timedelta(hours=h, minutes=mi)
            except ValueError:
                continue
            rows.append({"ny": ny, "type": typ, "title": html.unescape(title),
                         "description": html.unescape(str(x.get("description") or "")),
                         "location": html.unescape(str(x.get("location") or ""))})
    d = pd.DataFrame(rows)
    if store.has_table("econ_fed_calendar"):
        d = pd.concat([store.load_table("econ_fed_calendar"), d], ignore_index=True)
    d = d.drop_duplicates(["ny", "title"], keep="last").sort_values("ny").reset_index(drop=True)
    store.save_table(d, "econ_fed_calendar")
    log.info("Fed calendar: %d rows (%s .. %s)", len(d), d.ny.min().date(), d.ny.max().date())
    return d


def _who(title: str) -> tuple[str, str]:
    """('chair' | 'governor' | 'president', name) from a Fed or Nasdaq title."""
    t = re.sub(r"^(Speech|Testimony|Discussion|Remarks)\s*-+\s*", "", title.strip())
    t = re.sub(r"\s+(Speaks|Testifies|Testimony)$", "", t)
    if re.search(r"\bChair\b", t) and not re.search(r"Vice Chair", t):
        role = "chair"
    elif re.search(r"Governor|Vice Chair|Board", t):
        role = "governor"
    else:
        role = "president"
    name = re.sub(r"^(Fed|FOMC Member|U\.S\.)\s+", "", t)
    name = re.sub(r"^(Chair|Vice Chair for Supervision|Vice Chair|Governor)\s+", "", name)
    name = re.sub(r"^(Chair|Governor)\s+", "", name).strip()
    return role, name


def _surname(name: str) -> str:
    parts = [p for p in re.split(r"\s+", name) if p and not p.endswith(".")]
    return parts[-1].lower() if parts else name.lower()


def events(start: pd.Timestamp, end: pd.Timestamp, today: pd.Timestamp | None = None) -> pd.DataFrame:
    """Speeches, testimony, minutes, Beige Book and coupon auctions between
    start and end (New York times) for the page."""
    today = (today or pd.Timestamp.now(tz=NY).tz_localize(None)).normalize()
    out = []
    if store.has_table("econ_fed_calendar"):
        f = store.load_table("econ_fed_calendar")
        f = f[(f.ny >= start) & (f.ny < end)]
        for r in f.itertuples():
            if r.type in ("Speeches", "Testimony"):
                role, name = _who(r.title)
                kind = "testimony" if r.type == "Testimony" else "speech"
                out.append(dict(ny=r.ny, kind=kind, role=role, who=name, topic=r.description, where=r.location,
                                src="fed"))
            elif r.title.strip().startswith("FOMC Minutes"):
                out.append(dict(ny=r.ny, kind="minutes", role="", who="", topic="", where="", src="fed"))
            elif r.type == "Beige":
                out.append(dict(ny=r.ny, kind="beige", role="", who="", topic="", where="", src="fed"))
    if store.has_table("econ_nasdaq"):
        n = store.load_table("econ_nasdaq").sort_values("fetched").drop_duplicates(["date", "name"], keep="last")
        n["ny"] = n.date.dt.tz_localize("UTC").dt.tz_convert(NY).dt.tz_localize(None)
        win = n[(n.ny >= start) & (n.ny < end)]
        sp = win[win.name.str.contains(r"Fed|FOMC", regex=True) & win.name.str.contains(SPEECH_RE)]
        have = {(x["ny"].normalize(), _surname(x["who"])) for x in out if x["kind"] in ("speech", "testimony")}
        for r in sp.itertuples():
            role, name = _who(r.name)
            if (r.ny.normalize(), _surname(name)) in have:          # the Fed's own row has the topic
                continue
            kind = "testimony" if "Testif" in r.name else "speech"
            out.append(dict(ny=r.ny, kind=kind, role=role, who=name, topic="", where="", src="nasdaq"))
        au = _auctions(n, start, end, today)
        out += au
    d = pd.DataFrame(out)
    if d.empty:
        return d
    d["importance"] = np.where(d.kind.isin(["speech", "testimony"]) & d.role.eq("chair"), "medium", "low")
    for c in ("actual", "previous", "date_hit"):
        if c not in d:
            d[c] = np.nan
    if "tenor" not in d:
        d["tenor"] = ""
    return d.sort_values("ny").reset_index(drop=True)


def _auctions(n: pd.DataFrame, start, end, today) -> list[dict]:
    from .econ_schedule import project
    a = n[n.name.str.match(AUCTION_RE)].copy()
    m = a.name.str.extract(AUCTION_RE)
    a = a[m[2].ne("Bill") & m[1].eq("Year")]
    a["tenor"] = a.name.str.extract(r"^(\d+-Year (?:Note|Bond|TIPS))")[0]
    out = []
    for ten, g in a.groupby("tenor"):
        g = g.sort_values("ny")
        for r in g[(g.ny >= start) & (g.ny < end)].itertuples():
            out.append(dict(ny=r.ny, kind="auction", role="", who="", topic="", where="", tenor=ten,
                            actual=r.actual, previous=r.previous, src="nasdaq"))
        # the next ones beyond Nasdaq's ~2 weeks: projected by the series' own pattern
        days = g.assign(day=g.ny.dt.normalize())[["day", "ny"]]
        for t, _, hit in project(days, max(today, g.ny.max().normalize() + pd.Timedelta(days=1)), end):
            if t >= start:
                out.append(dict(ny=t, kind="auction", role="", who="", topic="", where="", tenor=ten,
                                previous=g.actual.dropna().iloc[-1] if g.actual.notna().any() else np.nan,
                                src="projected", date_hit=hit))
    return out


TENOR_HE = {"Note": "", "Bond": "", "TIPS": " צמודות"}


def label_he(r) -> str:
    if r.kind == "auction":
        y, typ = re.match(r"(\d+)-Year (\w+)", r.tenor).groups()
        return f"מכרז {y} שנים{TENOR_HE.get(typ, '')}"
    if r.kind in ("speech", "testimony"):
        who = {"chair": "יו\"ר הפד", "governor": "חבר/ת מועצת הפד", "president": "נשיא/ת סניף פד"}.get(r.role, "")
        return f"{KIND_HE[r.kind]}: {who} {r.who}".strip()
    return KIND_HE[r.kind]


def run() -> None:
    try:
        fed_calendar()
    except Exception as e:  # noqa: BLE001
        log.warning("Fed calendar failed: %s", e)
