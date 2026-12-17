"""Page 3 (macro): release DATES a full month ahead (user 2026-12-16/17).

The calendar sources with a consensus (Nasdaq, Forex Factory) see about two
weeks ahead; EODHD (until the 2027-01-02 cancel) about a month. This module
fills the rest of the month for the series of the macro study:

1. **Official dates (FRED, `fred/releases/dates`, key `SCANNER_FRED_API_KEY`,
   sent only as the `api_key` query parameter and masked in every log line).**
   FRED keeps the agencies' published schedule, but in practice only up to
   the end of the current year (checked 2026-12-17: no BLS / BEA / Census
   date in 2027 yet). Which FRED release carries which series is LEARNED
   from history: the release whose dates contain >= 80% of the series'
   release days since 2019 (`learn_map` -> `config/econ_fred_map.csv`).
2. **FOMC decisions**: `config/fomc_dates.csv` (the Fed's published meeting
   schedule; `fomc()` reads federalreserve.gov when the host is allowed).
3. **Projected dates** (shown as "estimated" on the page) for anything still
   missing: weekly series = last date + 7 days; monthly series = one of four
   rules (n-th weekday, n-th business day, the same weekday a year before,
   the median day of the month), the one that hit the exact day most often
   over the series' last 18 releases (each judged only with the releases
   before it; the hit rate is kept as `date_hit` and shown). Tested
   2023-2026 on the EODHD dates: n-th business day 92% for ISM, n-th weekday
   74% for payrolls, 98% Philly Fed, CPI ~55%. Time of day = the series'
   usual New York time. Quarterly series are not projected. A projected date
   is dropped when a sibling (same name, mom / yoy) is already dated within
   5 days.

`rows(today)` returns the new rows in the `econ_events` schema (estimate
empty, previous = the last actual); `econ_calendar.build` appends those
that no other source already has (same series within 2 days, 5 for
projected ones).

`python -m scanner econ fred|fred-map|fomc`
"""
from __future__ import annotations

import logging
import os
import re
from datetime import date
from functools import lru_cache

import numpy as np
import pandas as pd
import requests

from . import store
from .settings import CONFIG_DIR

log = logging.getLogger("scanner")

FRED_URL = "https://api.stlouisfed.org/fred/release/dates"
MAP_PATH = CONFIG_DIR / "econ_fred_map.csv"
FOMC_PATH = CONFIG_DIR / "fomc_dates.csv"
FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
NY = "America/New_York"
# FRED releases that can carry a study series (checked 2026-12-17)
CANDIDATES = [9, 10, 11, 13, 14, 27, 46, 47, 50, 51, 53, 54, 91, 97, 148, 180, 192, 194, 219, 229,
              290, 291, 321, 351, 352, 363, 435, 436]
MIN_SHARE, MIN_N = 0.8, 10
NOT_IN_FRED = ("ISM ",)      # ISM is private: its days match Construction Spending only by coincidence
HORIZON_DAYS = 62            # project up to two months ahead (the page shows this month + next)


def _key() -> str | None:
    return os.environ.get("SCANNER_FRED_API_KEY")


def _mask(s: str) -> str:
    k = _key()
    return s.replace(k, "***") if k else s


def _get(release_id: int, start: str, end: str) -> list[str]:
    p = {"api_key": _key(), "file_type": "json", "release_id": release_id, "realtime_start": start,
         "realtime_end": end, "include_release_dates_with_no_data": "true", "sort_order": "asc",
         "limit": 10000}
    try:
        r = requests.get(FRED_URL, params=p, timeout=30)
        r.raise_for_status()
        return [x["date"] for x in r.json().get("release_dates", [])]
    except Exception as e:  # noqa: BLE001
        log.warning("FRED release %s: %s", release_id, _mask(str(e)))
        return []


def fred_dates(today: pd.Timestamp | None = None) -> pd.DataFrame:
    """All dates of the candidate releases, 2019 .. today + 120 days -> `econ_fred_dates`."""
    if not _key():
        log.warning("SCANNER_FRED_API_KEY not set: no official release dates")
        return pd.DataFrame()
    today = (today or pd.Timestamp.today()).normalize()
    t = today.strftime("%Y-%m-%d")
    rows = []
    for rid in CANDIDATES:
        past = _get(rid, "2019-01-01", t)
        ahead = _get(rid, t, (today + pd.Timedelta(days=120)).strftime("%Y-%m-%d"))
        rows += [{"release_id": rid, "day": pd.Timestamp(d)} for d in sorted(set(past + ahead))]
    d = pd.DataFrame(rows)
    if d.empty:
        return d
    d["fetched"] = today
    store.save_table(d, "econ_fred_dates")
    log.info("FRED release dates: %d (%d releases, %d ahead of today)", len(d), d.release_id.nunique(),
             int((d.day >= today).sum()))
    return d


def _series_days(e: pd.DataFrame) -> pd.DataFrame:
    """Release days (New York) per study series."""
    e = e.copy()
    e["type"] = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False)
    e["series"] = e.type + np.where(e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
    e["ny"] = pd.to_datetime(e.date).dt.tz_localize("UTC").dt.tz_convert(NY).dt.tz_localize(None)
    e["day"] = e.ny.dt.normalize()
    return e


def learn_map() -> pd.DataFrame:
    """series -> FRED release whose dates hold >= 80% of the series' past release days."""
    f = store.load_table("econ_fred_dates")
    e = _series_days(store.load_table("econ_events"))
    summ = set(store.load_table("macro_event_summary").series)
    e = e[e.series.isin(summ) & (e.day >= "2019-01-01") & (e.day < f.fetched.max())]
    days = {rid: set(g.day) for rid, g in f.groupby("release_id")}
    out = []
    for s, g in e.groupby("series"):
        sd = set(g.day)
        if len(sd) < MIN_N:
            continue
        lo, hi = min(sd), max(sd)
        cand = []
        for rid, dd in days.items():
            dd_in = {d for d in dd if lo <= d <= hi}
            if not dd_in:
                continue
            # both ways: a weekly release (claims, every Thursday) must not carry a monthly
            # series that happens to come out on Thursdays
            cand.append((rid, len(sd & dd) / len(sd), len(sd & dd_in) / len(dd_in)))
        cand = [c for c in cand if c[1] >= MIN_SHARE and c[2] >= 0.5]
        if s.startswith(NOT_IN_FRED):      # same day as a FRED release by coincidence only
            cand = []
        if cand:
            best = max(cand, key=lambda x: x[1] + x[2])
            out.append({"series": s, "release_id": best[0], "share": round(best[1], 3),
                        "reverse_share": round(best[2], 3), "n": len(sd)})
    m = pd.DataFrame(out)
    m.to_csv(MAP_PATH, index=False)
    log.info("FRED map: %d study series linked to a FRED release -> %s", len(m), MAP_PATH)
    return m


# ---------------------------------------------------------------- FOMC
def fomc() -> pd.DataFrame:
    """Parse the Fed's meeting calendar (decision = the last day of a meeting)."""
    r = requests.get(FOMC_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    html = r.text
    months = "January|February|March|April|May|June|July|August|September|October|November|December"
    out = []
    for block in re.split(r'<div class="panel panel-default">', html):
        y = re.search(r"(\d{4}) FOMC Meetings", block)
        if not y:
            continue
        year = int(y.group(1))
        for m, d in re.findall(rf'fomc-meeting__month[^>]*>\s*<strong>({months})(?:/[A-Za-z]+)?</strong>.*?'
                               rf'fomc-meeting__date[^>]*>([^<]+)<', block, flags=re.S):
            dd = re.findall(r"\d+", d)
            if not dd:
                continue
            last = int(dd[-1])
            mon = pd.Timestamp(f"1 {m} {year}").month
            # "January/February" meetings: the second day can be in the next month
            if len(dd) == 2 and int(dd[1]) < int(dd[0]):
                mon += 1
            out.append({"date": date(year + (mon > 12), (mon - 1) % 12 + 1, last),
                        "unscheduled": "unscheduled" in d.lower() or "notation" in d.lower()})
    f = pd.DataFrame(out).drop_duplicates("date").sort_values("date")
    f = f[~f.unscheduled]
    f[["date"]].to_csv(FOMC_PATH, index=False)
    log.info("FOMC dates: %d meetings (%s .. %s) -> %s", len(f), f.date.min(), f.date.max(), FOMC_PATH)
    return f


def fomc_days() -> list[pd.Timestamp]:
    if not FOMC_PATH.exists():
        return []
    return [pd.Timestamp(x) for x in pd.read_csv(FOMC_PATH).date]


# ---------------------------------------------------------------- market days
def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mon = (h + l_ - 7 * m + 114) // 31
    return date(y, mon, (h + l_ - 7 * m + 114) % 31 + 1)


def _observed(d: pd.Timestamp) -> pd.Timestamp:
    return d - pd.Timedelta(days=1) if d.weekday() == 5 else d + pd.Timedelta(days=1) if d.weekday() == 6 else d


@lru_cache(maxsize=None)
def market_holidays(year: int) -> dict[pd.Timestamp, str]:
    """NYSE full-day closures (the exchange's standing rules; Hebrew names).
    A New Year's Day on a Saturday is NOT moved to Friday (NYSE rule)."""
    T = pd.Timestamp
    nth = lambda m, wd, n: _from_rule(year, m, wd, n)  # noqa: E731
    last_mon_may = max(d for d in pd.date_range(T(year, 5, 1), T(year, 5, 31)) if d.weekday() == 0)
    h = {T(year, 1, 1) if T(year, 1, 1).weekday() != 5 else None: "ראש השנה האזרחית",
         nth(1, 0, 3): "יום מרטין לותר קינג", nth(2, 0, 3): "יום הנשיאים",
         T(_easter(year)) - pd.Timedelta(days=2): "יום שישי הטוב", last_mon_may: "יום הזיכרון האמריקאי",
         _observed(T(year, 6, 19)): "Juneteenth", _observed(T(year, 7, 4)): "יום העצמאות האמריקאי",
         nth(9, 0, 1): "יום העבודה האמריקאי", nth(11, 3, 4): "חג ההודיה", _observed(T(year, 12, 25)): "חג המולד"}
    if T(year, 1, 1).weekday() == 6:
        h[T(year, 1, 2)] = "ראש השנה האזרחית"
    return {k.normalize(): v for k, v in h.items() if k is not None}


def early_closes(year: int) -> dict[pd.Timestamp, str]:
    """NYSE 13:00 closes: the day before July 4, the day after Thanksgiving, Christmas Eve (weekdays only)."""
    T = pd.Timestamp
    out = {T(year, 7, 3): "סגירה מוקדמת (לפני יום העצמאות)",
           _from_rule(year, 11, 3, 4) + pd.Timedelta(days=1): "סגירה מוקדמת (אחרי חג ההודיה)",
           T(year, 12, 24): "סגירה מוקדמת (ערב חג המולד)"}
    hol = market_holidays(year)
    return {k: v for k, v in out.items() if k.weekday() < 5 and k not in hol}


def is_business_day(d: pd.Timestamp) -> bool:
    return d.weekday() < 5 and d.normalize() not in market_holidays(d.year)


def opex_days(year: int) -> list[pd.Timestamp]:
    """Monthly options expiry: the third Friday (Thursday when that Friday is a holiday)."""
    out = []
    for m in range(1, 13):
        d = _from_rule(year, m, 4, 3)
        out.append(d - pd.Timedelta(days=1) if d in market_holidays(year) else d)
    return out


# ---------------------------------------------------------------- projection
def _nth_weekday(day: pd.Timestamp) -> tuple[int, int]:
    return day.weekday(), (day.day - 1) // 7 + 1


def _from_rule(year: int, month: int, wd: int, nth: int) -> pd.Timestamp | None:
    first = pd.Timestamp(year, month, 1)
    d = first + pd.Timedelta(days=(wd - first.weekday()) % 7 + 7 * (nth - 1))
    return d if d.month == month else None


def _usual_time(g: pd.DataFrame) -> pd.Timedelta:
    t = (g.ny - g.day).tail(12)
    return t.mode().iloc[0] if len(t) else pd.Timedelta(hours=8, minutes=30)


def _bdays(y: int, m: int) -> list[pd.Timestamp]:
    first = pd.Timestamp(y, m, 1)
    return [d for d in pd.date_range(first, first + pd.offsets.MonthEnd(0)) if is_business_day(d)]


def _next_bday(d: pd.Timestamp) -> pd.Timestamp:
    while not is_business_day(d):
        d += pd.Timedelta(days=1)
    return d


def _candidates(days: pd.Series, m: pd.Period) -> dict[str, pd.Timestamp]:
    """Candidate dates of month m from the release days before it (4 rules)."""
    recent = days.tail(12)
    out = {}
    wd = pd.Series([_nth_weekday(d) for d in recent]).value_counts()
    d = _from_rule(m.year, m.month, *wd.index[0])
    if d is not None:
        # a holiday on the rule day (payrolls on Friday 1 January): the same weekday a week later
        out["nth_weekday"] = d if is_business_day(d) else _next_bday(d + pd.Timedelta(days=7))
    bd = []
    for x in recent:
        b = _bdays(x.year, x.month)
        if x in b:
            bd.append(b.index(x) + 1)
    if bd:
        k = pd.Series(bd).value_counts().index[0]
        b = _bdays(m.year, m.month)
        if k <= len(b):
            out["nth_business_day"] = b[k - 1]
    ly = days[(days.dt.year == m.year - 1) & (days.dt.month == m.month)]
    if len(ly):                                   # a year before, same weekday (52 weeks)
        out["last_year"] = _next_bday(ly.iloc[0] + pd.Timedelta(days=364))
    dom = int(np.median([x.day for x in recent]))
    out["day_of_month"] = _next_bday(pd.Timestamp(m.year, m.month, min(dom, m.days_in_month)))
    return out


def best_rule(days: pd.Series, n_test: int = 18) -> tuple[str, float]:
    """The rule that hit the exact day most often over the series' last
    n_test releases (each judged only with the releases before it)."""
    days = days.sort_values().reset_index(drop=True)
    hits: dict[str, list[bool]] = {}
    for i in range(max(12, len(days) - n_test), len(days)):
        m = pd.Period(days[i], "M")
        h = days[:i]
        if (h.dt.to_period("M") == m).any():
            continue
        for k, v in _candidates(h, m).items():
            hits.setdefault(k, []).append(v == days[i])
    if not hits:
        return "nth_weekday", float("nan")
    k = max(hits, key=lambda x: (np.mean(hits[x]), x == "nth_weekday"))
    return k, float(np.mean(hits[k]))


def project(g: pd.DataFrame, today: pd.Timestamp, until: pd.Timestamp) -> list[tuple[pd.Timestamp, str, float]]:
    """Next release times (New York) of one series after its last known date,
    with the rule's past hit rate (exact day)."""
    g = g.sort_values("day").drop_duplicates("day")
    if len(g) < 13:
        return []
    gaps = g.day.diff().dt.days.tail(12).median()
    last = g.day.max()
    tm = _usual_time(g)
    out = []
    if 5 <= gaps <= 9:                                   # weekly: same weekday (a holiday moves it a day back)
        d = last + pd.Timedelta(days=7)
        while d <= until:
            out.append((d if is_business_day(d) else d - pd.Timedelta(days=1), 0.9))
            d += pd.Timedelta(days=7)
    elif 25 <= gaps <= 35:                               # monthly: the rule that worked best for this series
        days = g.day.reset_index(drop=True)
        rule, hit = best_rule(days)
        m = pd.Period(last, "M") + 1
        while m.start_time <= until:
            c = _candidates(days, m)
            d = c.get(rule) or c["day_of_month"]
            if d > last + pd.Timedelta(days=14):
                out.append((d, hit))
                days = pd.concat([days, pd.Series([d])], ignore_index=True)
            m += 1
    return [(d + tm, "projected", h) for d, h in out if today <= d <= until]


def rows(today: pd.Timestamp | None = None, e: pd.DataFrame | None = None) -> pd.DataFrame:
    """New calendar rows (econ_events schema) for the study series up to HORIZON_DAYS ahead."""
    today = (today or pd.Timestamp.now(tz=NY).tz_localize(None)).normalize()
    until = today + pd.Timedelta(days=HORIZON_DAYS)
    e = _series_days(store.load_table("econ_events") if e is None else e)
    summ = set(store.load_table("macro_event_summary").series)
    e = e[e.series.isin(summ)]
    fmap = pd.read_csv(MAP_PATH) if MAP_PATH.exists() else pd.DataFrame(columns=["series", "release_id"])
    fd = store.load_table("econ_fred_dates") if store.has_table("econ_fred_dates") else pd.DataFrame(
        columns=["release_id", "day"])
    rel = dict(zip(fmap.series, fmap.release_id))

    def base(x: str) -> str:
        """Siblings share a key: the same FRED release, else the same name without mom / yoy."""
        return f"fred{rel[x]}" if x in rel else re.sub(r" \((mom|yoy|qoq)\)$", "", x)
    family: dict[str, list[pd.Timestamp]] = {}
    for x, g in e[e.day >= today - pd.Timedelta(days=40)].groupby("series"):
        family.setdefault(base(x), []).extend(g.day)
    out = []
    for s, g in e.groupby("series"):
        g = g.sort_values("ny")
        known = list(g.day)
        prev = g.actual.dropna()
        prev = prev.iloc[-1] if len(prev) else np.nan
        tm = _usual_time(g)
        new: list[tuple[pd.Timestamp, str, float]] = []
        if s.startswith("Fed Interest Rate"):
            new = [(d + tm, "fomc", 1.0) for d in fomc_days() if today <= d <= until]
        else:
            rid = fmap.loc[fmap.series == s, "release_id"]
            if len(rid):
                new = [(d + tm, "fred", 1.0) for d in fd.loc[fd.release_id == rid.iloc[0], "day"] if today <= d <= until]
            hist = pd.concat([g[["day", "ny"]], pd.DataFrame({"day": [d.normalize() for d, _, _ in new],
                                                               "ny": [d for d, _, _ in new]})])
            hist["day"], hist["ny"] = pd.to_datetime(hist.day), pd.to_datetime(hist.ny)
            new += project(hist, today, until)
        fam = family.get(base(s), [])
        for t, src, hit in new:
            near = 5 if src == "projected" else 2
            # a sibling (CPI mom / yoy, ...) already dated near it: the same release
            sib = fam if src == "projected" else []
            if any(abs((t.normalize() - k).days) <= near for k in known + sib):
                continue
            known.append(t.normalize())
            out.append({"series": s, "ny": t, "previous": prev, "source": src, "date_hit": hit})
    if not out:
        return pd.DataFrame()
    r = pd.DataFrame(out)
    typ = r.series.str.extract(r"^(.*?)(?: \((mom|yoy|qoq)\))?$")
    utc = r.ny.dt.tz_localize(NY, ambiguous=False, nonexistent="shift_forward").dt.tz_convert("UTC").dt.tz_localize(None)
    return pd.DataFrame({"type": typ[0].astype("string"), "comparison": typ[1].astype("string"),
                         "period": pd.NA, "country": "US", "date": utc.astype("datetime64[us]"),
                         "actual": np.nan, "previous": r.previous.astype(float), "estimate": np.nan,
                         "source": r.source.astype("string"), "date_hit": r.date_hit.astype(float)})


def run(action: str = "fred") -> None:
    if action == "fred":
        fred_dates()
        learn_map()
    elif action == "fred-map":
        learn_map()
    elif action == "fomc":
        fomc()
