"""Stage 5a: macro board, macro page and macro score (built 2026-12-07,
user approved). Uses the study tables of `macro_study` (run it first).

- `macro_effects`: per announcement series x asset the measured reaction to
  one unit of surprise. Window per series and asset = the one (day, 2, 3 or
  5 days) with the largest |t| in 2019-22; kept as "clear" when |t| >= 2 over
  2019-26 and 2023-26 has the same sign (the later years confirm it).
- `macro_board`: US releases from 7 days back to 14 days ahead: consensus,
  previous, actual, surprise (in units of the series' usual surprise),
  importance, Hebrew note (before: the scenarios; after: the surprise and
  the expected effect from history, plus the market's actual move).
- `macro_scores`: per stock, INFORMATION ONLY (the study found no edge for
  a direction): event risk of the next 14 days (sum of |expected move| per
  unit of surprise of its sector), the expected effect of releases of the
  last 5 days (surprise x sensitivity), the state of the economy.
- `data/site/macro_he.html`: the macro page (`macro_page.py`).

`python -m scanner macro-board` (after `macro-study`).
"""
from __future__ import annotations

import html
import logging

import numpy as np
import pandas as pd

from . import macro_study as ms
from . import store
from .settings import DATA_DIR

log = logging.getLogger("scanner")

SECTOR_ETF = {"Information Technology": "XLK", "Financials": "XLF", "Health Care": "XLV",
              "Industrials": "XLI", "Consumer Discretionary": "XLY", "Consumer Staples": "XLP",
              "Energy": "XLE", "Materials": "XLB", "Real Estate": "XLRE", "Utilities": "XLU",
              "Communication Services": "XLC"}
WINDOWS = ["day", "cum2", "cum3", "cum5"]
WINDOW_HE = {"day": "ביום ההודעה", "cum2": "ב-2 ימים", "cum3": "ב-3 ימים", "cum5": "ב-5 ימים"}
CLEAR_T = 2.0
DAYS_BACK, DAYS_AHEAD = 7, 14
RECENT_DAYS = 5
SKIP_SERIES = {"CPI"}   # the index level: the same release as CPI mom / yoy

NAME_HE = {
    "Inflation Rate (mom)": "מדד המחירים לצרכן (CPI), חודשי",
    "Inflation Rate (yoy)": "מדד המחירים לצרכן (CPI), שנתי",
    "Core Inflation Rate (mom)": "CPI ליבה, חודשי",
    "Core Inflation Rate (yoy)": "CPI ליבה, שנתי",
    "Producer Price Index (mom)": "מדד המחירים לייצרן (PPI), חודשי",
    "Core PPI (mom)": "PPI ליבה, חודשי",
    "PCE Price Index (mom)": "מדד PCE, חודשי",
    "PCE Price Index (yoy)": "מדד PCE, שנתי",
    "Core PCE Price Index (mom)": "PCE ליבה, חודשי",
    "Core PCE Price Index (yoy)": "PCE ליבה, שנתי",
    "Non Farm Payrolls": "משרות חדשות (NFP)",
    "Unemployment Rate": "שיעור האבטלה",
    "Average Hourly Earnings (mom)": "שכר שעתי ממוצע, חודשי",
    "Average Hourly Earnings (yoy)": "שכר שעתי ממוצע, שנתי",
    "Initial Jobless Claims": "תביעות אבטלה ראשונות (שבועי)",
    "Continuing Jobless Claims": "תביעות אבטלה נמשכות (שבועי)",
    "ADP Employment Change": "משרות ADP",
    "JOLTs Job Openings": "משרות פנויות (JOLTS)",
    "ISM Manufacturing PMI": "ISM תעשייה",
    "ISM Services PMI": "ISM שירותים",
    "ISM Non-Manufacturing PMI": "ISM שירותים",
    "Retail Sales (mom)": "מכירות קמעונאיות, חודשי",
    "Retail Sales Ex Autos (mom)": "מכירות קמעונאיות בלי רכב",
    "GDP Growth Rate (qoq)": "צמיחה (תמ\"ג), רבעוני",
    "Michigan Consumer Sentiment": "אמון הצרכנים (מישיגן)",
    "CB Consumer Confidence": "אמון הצרכנים (Conference Board)",
    "Fed Interest Rate Decision": "החלטת הריבית של הפד",
    "Durable Goods Orders (mom)": "הזמנות מוצרים בני קיימא",
    "Housing Starts": "התחלות בנייה",
    "Building Permits": "היתרי בנייה",
    "Existing Home Sales": "מכירות בתים קיימים",
    "New Home Sales": "מכירות בתים חדשים",
    "Industrial Production (mom)": "ייצור תעשייתי",
    "Philadelphia Fed Manufacturing Index": "מדד פילדלפיה",
    "NY Empire State Manufacturing Index": "מדד אמפייר סטייט",
    "Monthly Budget Statement": "מאזן תקציב הממשלה (חודשי)",
    "Factory Orders (mom)": "הזמנות מפעלים",
    "Manufacturing Payrolls": "משרות בתעשייה",
    "Nonfarm Payrolls Private": "משרות במגזר הפרטי",
    "Average Weekly Hours": "שעות עבודה שבועיות",
    "ISM Manufacturing Employment": "ISM תעשייה: תעסוקה",
    "ISM Manufacturing Prices": "ISM תעשייה: מחירים",
    "ISM Manufacturing New Orders": "ISM תעשייה: הזמנות חדשות",
    "ISM Services Prices": "ISM שירותים: מחירים",
    "ISM Services Employment": "ISM שירותים: תעסוקה",
    "ISM Services New Orders": "ISM שירותים: הזמנות חדשות",
    "ISM Services Business Activity": "ISM שירותים: פעילות",
    "Construction Spending (mom)": "הוצאות בנייה",
    "Chicago PMI": "מדד מנהלי הרכש של שיקגו",
    "Consumer Credit Change": "שינוי באשראי הצרכני",
    "Balance of Trade": "מאזן הסחר",
    "Wholesale Inventories (mom)": "מלאי סיטונאי",
    "Producer Price Index (yoy)": "PPI, שנתי",
    "Core PPI (yoy)": "PPI ליבה, שנתי",
    "Personal Income (mom)": "הכנסה אישית",
    "Personal Spending (mom)": "הוצאה אישית",
    "API Crude Oil Stock Change": "מלאי נפט גולמי (API, שבועי)",
    "Atlanta Fed GDPNow": "תחזית הצמיחה של הפד באטלנטה (GDPNow)",
    "Business Inventories (mom)": "מלאי עסקי",
    "Capacity Utilization": "ניצולת כושר ייצור",
    "Challenger Job Cuts": "פיטורים מתוכננים (Challenger)",
    "Chicago Fed National Activity Index": "מדד הפעילות של הפד בשיקגו",
    "Consumer Inflation Expectation": "ציפיות אינפלציה של הצרכנים (הפד בניו יורק)",
    "Core PCE Prices (qoq)": "PCE ליבה, רבעוני",
    "Corporate Profits (qoq)": "רווחי החברות, רבעוני",
    "Dallas Fed Manufacturing Index": "מדד התעשייה של הפד בדאלאס",
    "Dallas Fed Services Index": "מדד השירותים של הפד בדאלאס",
    "Dallas Fed Services Revenues Index": "הכנסות השירותים, הפד בדאלאס",
    "Durable Goods Orders Ex Transp (mom)": "הזמנות מוצרים בני קיימא בלי תחבורה",
    "Durable Goods Orders ex Defense (mom)": "הזמנות מוצרים בני קיימא בלי ביטחון",
    "EIA Crude Oil Stocks Change": "מלאי נפט גולמי (EIA, שבועי)",
    "EIA Distillate Stocks Change": "מלאי סולר (EIA, שבועי)",
    "EIA Gasoline Stocks Change": "מלאי בנזין (EIA, שבועי)",
    "EIA Natural Gas Stocks Change": "מלאי גז טבעי (EIA, שבועי)",
    "Existing Home Sales (mom)": "מכירות בתים קיימים, שינוי חודשי",
    "Export Prices (mom)": "מחירי יצוא, חודשי",
    "Export Prices (yoy)": "מחירי יצוא, שנתי",
    "Exports": "יצוא",
    "Factory Orders ex Transportation": "הזמנות מפעלים בלי תחבורה",
    "GDP Price Index (qoq)": "מדד המחירים של התמ\"ג",
    "GDP Sales (qoq)": "מכירות סופיות בתמ\"ג",
    "Goods Trade Balance Adv": "מאזן סחר בסחורות (ראשוני)",
    "Government Payrolls": "משרות בממשלה",
    "House Price Index": "מדד מחירי הדירות (FHFA)",
    "House Price Index (mom)": "מחירי הדירות (FHFA), חודשי",
    "House Price Index (yoy)": "מחירי הדירות (FHFA), שנתי",
    "Housing Starts (mom)": "התחלות בנייה, שינוי חודשי",
    "Building Permits (mom)": "היתרי בנייה, שינוי חודשי",
    "New Home Sales (mom)": "מכירות בתים חדשים, שינוי חודשי",
    "IBD/TIPP Economic Optimism": "אופטימיות כלכלית (IBD/TIPP)",
    "Import Prices (mom)": "מחירי יבוא, חודשי",
    "Import Prices (yoy)": "מחירי יבוא, שנתי",
    "Imports": "יבוא",
    "Industrial Production (yoy)": "ייצור תעשייתי, שנתי",
    "JOLTs Job Quits": "עזיבות עבודה (JOLTS)",
    "Jobless Claims 4-Week Average": "תביעות אבטלה, ממוצע 4 שבועות",
    "Kansas Fed Composite Index": "מדד הפד בקנזס (כללי)",
    "Kansas Fed Manufacturing Index": "מדד התעשייה של הפד בקנזס",
    "Leading Index (mom)": "המדד המקדים",
    "Manufacturing Production (mom)": "ייצור בתעשייה, חודשי",
    "Manufacturing Production (yoy)": "ייצור בתעשייה, שנתי",
    "Markit Composite PMI": "מדד מנהלי רכש משולב (S&P Global)",
    "Markit Services PMI": "מדד מנהלי רכש בשירותים (S&P Global)",
    "Michigan 5 Year Inflation Expectations": "ציפיות אינפלציה ל-5 שנים (מישיגן)",
    "Michigan Consumer Expectations": "ציפיות הצרכנים (מישיגן)",
    "Michigan Current Conditions": "המצב הנוכחי בעיני הצרכנים (מישיגן)",
    "Michigan Inflation Expectations": "ציפיות אינפלציה לשנה (מישיגן)",
    "NAHB Housing Market Index": "מדד בוני הבתים (NAHB)",
    "NFIB Business Optimism Index": "אופטימיות העסקים הקטנים (NFIB)",
    "Non Defense Goods Orders Ex Air": "הזמנות ציוד עסקי (בלי ביטחון ומטוסים)",
    "Nonfarm Productivity (qoq)": "פריון העבודה, רבעוני",
    "PCE Prices (qoq)": "מדד PCE, רבעוני",
    "Participation Rate": "שיעור ההשתתפות בכוח העבודה",
    "Pending Home Sales (mom)": "עסקאות בתים ממתינות, חודשי",
    "Pending Home Sales (yoy)": "עסקאות בתים ממתינות, שנתי",
    "Real Consumer Spending (qoq)": "צריכה פרטית ריאלית, רבעוני",
    "Retail Inventories Ex Autos (mom)": "מלאי קמעונאי בלי רכב",
    "Retail Sales (yoy)": "מכירות קמעונאיות, שנתי",
    "Retail Sales Ex Gas/Autos (mom)": "מכירות קמעונאיות בלי דלק ורכב",
    "Richmond Fed Manufacturing Index": "מדד התעשייה של הפד בריצ'מונד",
    "Richmond Fed Manufacturing Shipments Index": "משלוחי התעשייה, הפד בריצ'מונד",
    "S&P Global Composite PMI": "מדד מנהלי רכש משולב (S&P Global)",
    "S&P Global Manufacturing PMI": "מדד מנהלי רכש בתעשייה (S&P Global)",
    "S&P Global Services PMI": "מדד מנהלי רכש בשירותים (S&P Global)",
    "S&P/Case-Shiller Home Price (mom)": "מחירי הדירות (קייס-שילר), חודשי",
    "S&P/Case-Shiller Home Price (yoy)": "מחירי הדירות (קייס-שילר), שנתי",
    "Total Vehicle Sales": "מכירות רכב",
    "Unit Labour Costs (qoq)": "עלות עבודה ליחידה, רבעוני",
    "CPI": "מדד המחירים לצרכן (רמה)",
}
STATE_HE = {"rates": ("ריבית הפד", {"rising": "עולה", "falling": "יורדת", "flat": "יציבה"}),
            "inflation": ("אינפלציה (מגמה)", {"rising": "עולה", "falling": "יורדת"}),
            "inflation_level": ("אינפלציה (רמה)", {"above_3pct": "מעל 3%", "below_3pct": "מתחת ל-3%"}),
            "curve": ("עקום התשואות", {"inverted": "הפוך", "normal": "רגיל"}),
            "labour": ("שוק העבודה", {"deteriorating": "מחמיר", "improving": "משתפר", "stable": "יציב"}),
            "industry": ("ייצור תעשייתי", {"growing": "צומח", "shrinking": "מתכווץ"}),
            "fin_conditions": ("תנאים פיננסיים", {"tight": "הדוקים", "loose": "רפויים"}),
            "vix": ("תנודתיות (VIX)", {"high": "גבוהה", "normal": "רגילה"})}


def name_he(series: str) -> str:
    return NAME_HE.get(series, series)


# ---------------------------------------------------------------- effects
def build_effects(study: pd.DataFrame) -> pd.DataFrame:
    s = study[study.window.isin(WINDOWS)].copy()
    s["abs_t_1922"] = s.t_z_1922.abs().fillna(0)
    best = s.sort_values("abs_t_1922", ascending=False).drop_duplicates(["series", "asset"])
    best["confirmed"] = np.sign(best.slope_z_1922) == np.sign(best.slope_z_2326)
    best["clear"] = (best.t_z.abs() >= CLEAR_T) & best.confirmed
    return best[["series", "asset", "window", "slope_z", "t_z", "n", "slope_z_1922", "slope_z_2326",
                 "confirmed", "clear"]].reset_index(drop=True)


def importance(summary: pd.DataFrame, effects: pd.DataFrame) -> pd.Series:
    clear = effects[effects.clear & effects.asset.isin(["SPY", "DGS2"])].groupby("series").t_z \
        .apply(lambda t: t.abs().max())
    out = {}
    for _, r in summary.iterrows():
        t = clear.get(r.series, 0.0)
        ratio = max(r.spy_abs_ratio or 0, r.dgs2_abs_ratio or 0)
        # a big move on the day alone is not enough: releases of the same
        # morning share it (weekly hours ride on payrolls' day)
        if t >= 3 or (t >= 2.5 and ratio >= 1.3) or r.series.startswith("Fed Interest Rate"):
            out[r.series] = "high"
        elif t >= CLEAR_T or ratio >= 1.3:
            out[r.series] = "medium"
        else:
            out[r.series] = "low"
    return pd.Series(out, name="importance")


# ---------------------------------------------------------------- board
def _scales(ev: pd.DataFrame) -> pd.DataFrame:
    """Point-in-time surprise size per release (same rule as the study)."""
    out = []
    for series, g in ev.groupby("series"):
        g = g.sort_values("date").copy()
        s = (g.actual - g.estimate).values
        sc = ms.rolling_scale(s)
        # the scale for the NEXT release = from all released ones so far
        nxt = ms.rolling_scale(np.append(s[np.isfinite(s)], np.nan))[-1] if np.isfinite(s).sum() >= 5 else np.nan
        g["scale"] = np.where(np.isnan(sc), nxt, sc)
        g.loc[g.actual.isna(), "scale"] = nxt
        out.append(g)
    return pd.concat(out) if out else ev.assign(scale=np.nan)


def _fmt(x, unit=""):
    if x is None or not np.isfinite(x):
        return "-"
    return f"{x:,.2f}".rstrip("0").rstrip(".") + unit


def _n(x, unit=""):
    """A number for the RTL page: isolated left-to-right so '-0.1' keeps its sign in front."""
    return f'<bdi dir="ltr">{_fmt(x, unit)}</bdi>'


def _effect_text(series: str, eff: pd.DataFrame, z: float | None = None) -> str:
    """Hebrew scenario text from the measured effects of one series."""
    e = eff[eff.series == series].set_index("asset")
    if e.empty:
        return "אין מספיק היסטוריה עם צפי כדי למדוד את התגובה."
    parts = []
    mult = 1.0 if z is None else z
    for a, label in [("DGS2", "אג\"ח לשנתיים"), ("SPY", "S&P 500")]:
        if a in e.index and e.loc[a, "clear"]:
            v = e.loc[a, "slope_z"] * mult
            unit = " נ\"ב" if a == "DGS2" else "%"
            parts.append(f"{label} {v:+.2f}{unit} {WINDOW_HE[e.loc[a, 'window']]}")
    sec = e[e.index.isin(ms.SECTORS) & e.clear]
    if len(sec):
        sec = (sec.slope_z * mult).sort_values()
        dn = [f"{ms.SECTOR_HE[k]} {v:+.2f}%" for k, v in sec.items() if v < 0]
        up = [f"{ms.SECTOR_HE[k]} {v:+.2f}%" for k, v in sec[::-1].items() if v > 0]
        if up:
            parts.append("חזקים מהשוק: " + ", ".join(up))
        if dn:
            parts.append("חלשים מהשוק: " + ", ".join(dn))
    if not parts:
        return "בעבר השוק כמעט לא הגיב להפתעות בהודעה הזו"
    return "; ".join(parts)


def build_board(today: pd.Timestamp | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    today = (today or pd.Timestamp.now(tz="America/New_York").tz_localize(None)).normalize()
    study = store.load_table("macro_event_study")
    summary = store.load_table("macro_event_summary")
    eff = build_effects(study)
    imp = importance(summary, eff)

    e = store.load_table(store.econ_table())
    # every release of the study series, also before a consensus exists (the monthly calendar)
    e = e[e.country == "US"].copy()
    if "source" not in e:
        e["source"] = "eodhd"
    if "date_hit" not in e:
        e["date_hit"] = np.nan
    e["type"] = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False)
    e["series"] = e.type + np.where(e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
    # two rows for the same release (EODHD without the result yet, Nasdaq with it): keep the one with a result
    e = e[e.series.isin(summary.series) & ~e.series.isin(SKIP_SERIES)]
    e = e.assign(_has=e.actual.notna(), _est=e.estimate.notna()).sort_values(["_has", "_est"], ascending=False)
    e = e.drop_duplicates(["series", "date"]).drop(columns=["_has", "_est"])
    e = _scales(e)
    et = pd.to_datetime(e.date).dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    e["date_et"] = et
    # the page's calendar: this month and the next one (and at least 7 days back / 14 ahead)
    start = min(today - pd.Timedelta(days=DAYS_BACK), today.replace(day=1))
    end = max(today + pd.Timedelta(days=DAYS_AHEAD + 1), (today.replace(day=1) + pd.DateOffset(months=2)))
    win = e[(et >= start) & (et < end)].copy()
    win["importance"] = win.series.map(imp).fillna("low")
    # the 4-week average of claims has no survey of its own: it follows exactly from
    # the claims consensus and the three latest weeks
    cl = e[e.series.eq("Initial Jobless Claims")].sort_values("date")
    for i in win.index[win.series.eq("Jobless Claims 4-Week Average") & win.estimate.isna() & win.actual.isna()]:
        same = win[win.series.eq("Initial Jobless Claims") & (win.date == win.at[i, "date"])].estimate.dropna()
        past = cl[(cl.date < win.at[i, "date"]) & cl.actual.notna()].actual.tail(3)
        if len(same) and len(past) == 3:
            win.at[i, "estimate"] = (past.sum() + same.iloc[0]) / 4
    # how often the free calendars carry a consensus for this series (2023-2026)
    try:
        from .econ_calendar import nasdaq_series
        ns = nasdaq_series()
        ns = ns[(ns.date >= "2023-01-01") & (ns.date < today - pd.Timedelta(days=14))]
        win["cons_share"] = win.series.map(ns.groupby("series").consensus.apply(lambda x: x.notna().mean()))
    except Exception as ex:   # noqa: BLE001
        log.warning("consensus share: %s", ex)
        win["cons_share"] = np.nan
    # a future row without "previous" (Nasdaq lists it before it fills it): the last actual
    last_act = e[e.actual.notna()].sort_values("date").groupby("series").actual.last()
    miss = win.actual.isna() & win.previous.isna()
    win.loc[miss, "previous"] = win.loc[miss, "series"].map(last_act)
    win["released"] = win.actual.notna()
    win["surprise"] = win.actual - win.estimate
    win["surprise_z"] = np.clip(win.surprise / win.scale, -ms.CLIP_Z, ms.CLIP_Z)
    win["expected_change"] = win.estimate - win.previous
    win["name_he"] = win.series.map(name_he)

    # actual market move on the reaction day (released, prices available)
    px = ms._prices()
    trading = px.index[px["SPY"].notna()]
    win["reaction_day"] = ms.reaction_days(win.date, trading)
    moves = {}
    for i, r in win[win.released].iterrows():
        d = r.reaction_day
        if pd.isna(d) or d not in trading or trading.get_loc(d) == 0:
            continue
        k = trading.get_loc(d)
        ch = (px.iloc[k] - px.iloc[k - 1]) * 100
        moves[i] = ch
    win["spy_move"] = [moves[i]["SPY"] if i in moves else np.nan for i in win.index]

    notes = []
    for i, r in win.iterrows():
        if r.series.startswith("Fed Interest Rate"):
            sm = summary.set_index("series").loc[r.series]
            notes.append(f"הצפי כמעט תמיד נכון, ולכן אין הפתעה למדוד. ביום ההחלטה S&P 500 זז בממוצע פי "
                         f"{sm.spy_abs_ratio:.1f} מיום רגיל, ואג\"ח לשנתיים פי {sm.dgs2_abs_ratio:.1f}. "
                         f"ההשפעה באה מההודעה ומדברי יו\"ר הפד.")
            continue
        unit = _fmt(r.scale)
        if not r.released and not np.isfinite(r.estimate):
            why = ("במקורות החינמיים כמעט אף פעם אין צפי להודעה הזו. " if r.cons_share < 0.3 else
                   "עוד אין צפי (הוא מתפרסם בשבוע של ההודעה). ")
            notes.append(why + _effect_text(r.series, eff))
        elif not r.released:
            notes.append(f"השוק כבר מתמחר את הצפי. אם הנתון יצא גבוה מהצפי ב-{unit} (הפתעה רגילה): "
                         + _effect_text(r.series, eff) + ". אם יצא נמוך מהצפי, הכיוון הפוך.")
        else:
            if not np.isfinite(r.surprise_z):
                notes.append("יצא נתון, אבל אין מספיק היסטוריה לחישוב ההפתעה.")
                continue
            side = "מעל הצפי" if r.surprise > 0 else ("מתחת לצפי" if r.surprise < 0 else "בדיוק כמו הצפי")
            txt = f"יצא {_fmt(r.actual)} מול צפי {_fmt(r.estimate)}: {side} ({r.surprise_z:+.1f} הפתעות רגילות). "
            if abs(r.surprise_z) < ms.INLINE_Z:
                txt += "הפתעה קטנה, ולכן בעבר כמעט לא הייתה תגובה."
            else:
                txt += "לפי העבר: " + _effect_text(r.series, eff, r.surprise_z) + "."
                txt = txt.replace("לפי העבר: בעבר", "בעבר")
            if i in moves:
                txt += f" בפועל S&P 500 זז {moves[i]['SPY']:+.2f}% ביום ההודעה."
            notes.append(txt)
    win["note_he"] = notes
    win["date_source"] = win.source.astype("string").str.replace(r"^(nasdaq|eodhd).*$", "calendar", regex=True)
    cols = ["date_et", "series", "name_he", "period", "importance", "estimate", "previous", "actual",
            "surprise", "surprise_z", "scale", "expected_change", "released", "reaction_day", "spy_move", "note_he",
            "date_source", "date_hit", "cons_share"]
    board = win.sort_values("date_et")[cols].reset_index(drop=True)
    return board, eff


# ---------------------------------------------------------------- stock score
def build_scores(board: pd.DataFrame, eff: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    v = store.load_table("valuation_latest", columns=["ticker", "name", "sector"])
    v["sector_etf"] = v.sector.map(SECTOR_ETF)
    e = eff.set_index(["series", "asset"])

    def sens(series, etf):
        mkt = e.loc[(series, "SPY"), "slope_z"] if (series, "SPY") in e.index and e.loc[(series, "SPY"), "clear"] else 0.0
        rel = 0.0
        if etf and (series, etf) in e.index and e.loc[(series, etf), "clear"]:
            rel = e.loc[(series, etf), "slope_z"]
        return mkt + rel

    upcoming = board[~board.released & (board.date_et >= today) & (board.date_et < today + pd.Timedelta(days=DAYS_AHEAD + 1))
                     & board.importance.isin(["high", "medium"])]
    recent = board[board.released & (board.date_et >= today - pd.Timedelta(days=RECENT_DAYS))]
    up_series = upcoming.series.unique()
    rows = []
    for etf in list(SECTOR_ETF.values()) + [None]:
        risk = {s: sens(s, etf) for s in up_series}
        risk_sum = float(np.sum(np.abs(list(risk.values())))) if risk else 0.0
        key = max(risk, key=lambda k: abs(risk[k])) if risk and max(map(abs, risk.values())) > 0 else None
        eff_recent = 0.0
        for _, r in recent.iterrows():
            if np.isfinite(r.surprise_z):
                eff_recent += r.surprise_z * sens(r.series, etf)
        rows.append(dict(sector_etf=etf, macro_event_risk_pct=risk_sum, macro_key_event=key,
                         macro_key_if_above_pct=risk.get(key, np.nan) if key else np.nan,
                         macro_recent_effect_pct=eff_recent))
    per = pd.DataFrame(rows)
    out = v.merge(per, on="sector_etf", how="left")
    miss = out.macro_event_risk_pct.isna()
    base = per[per.sector_etf.isna()].iloc[0]
    for c in ["macro_event_risk_pct", "macro_key_event", "macro_key_if_above_pct", "macro_recent_effect_pct"]:
        out.loc[miss, c] = base[c]
    out["macro_info_only"] = True
    out["macro_asof"] = today
    return out


def run(today: pd.Timestamp | None = None) -> dict:
    today = (today or pd.Timestamp.now(tz="America/New_York").tz_localize(None)).normalize()
    try:   # the page shows today's economy: FRED fresh first (~10 s; FRED itself lags a little)
        from .sources import macro as macro_src
        macro_src.collect_fred()
    except Exception as e:   # noqa: BLE001
        log.warning("FRED refresh failed, page uses stored data: %s", e)
    board, eff = build_board(today)
    scores = build_scores(board, eff, today)
    store.save_table(eff, "macro_effects")
    store.save_table(board, "macro_board")
    store.save_table(scores, "macro_scores")
    page = DATA_DIR / "site" / "macro_he.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    from .macro_page import render_page
    page.write_text(render_page(board, scores, today, eff), encoding="utf-8")
    out = {"board_rows": int(len(board)), "upcoming": int((~board.released).sum()),
           "released": int(board.released.sum()), "clear_effects": int(eff.clear.sum()),
           "page": str(page)}
    log.info("macro board: %s", out)
    return out
