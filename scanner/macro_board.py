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
- `data/site/macro_he.html`: the macro page (Hebrew, right to left).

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

    e = store.load_table("eodhd_econ_events")
    e = e[(e.country == "US") & e.estimate.notna()].copy()
    e["type"] = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False)
    e["series"] = e.type + np.where(e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
    e = e[e.series.isin(summary.series) & ~e.series.isin(SKIP_SERIES)].drop_duplicates(["series", "date"])
    e = _scales(e)
    et = pd.to_datetime(e.date).dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    e["date_et"] = et
    win = e[(et >= today - pd.Timedelta(days=DAYS_BACK)) & (et < today + pd.Timedelta(days=DAYS_AHEAD + 1))].copy()
    win["importance"] = win.series.map(imp).fillna("low")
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
        if not r.released:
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
    cols = ["date_et", "series", "name_he", "period", "importance", "estimate", "previous", "actual",
            "surprise", "surprise_z", "scale", "expected_change", "released", "reaction_day", "spy_move", "note_he"]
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

    upcoming = board[~board.released & (board.date_et >= today) & board.importance.isin(["high", "medium"])]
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


# ---------------------------------------------------------------- page
# Visual rules (dataviz palette): up = blue, down = red, gray = no effect;
# every color comes with an arrow and words, never color alone.
CSS = """
:root{--bg:#f4f4f2;--card:#fff;--ink:#191919;--ink2:#666;--line:#e4e4e0;--up:#257de0;--dn:#ec4647;
--upbg:#e8f1fc;--dnbg:#fdecec;--mid:#efefef;--hi:#f18a59;--med:#fbb315}
@media (prefers-color-scheme: dark){:root{--bg:#111;--card:#191919;--ink:#efefef;--ink2:#9c9c9c;--line:#2c2c2c;
--up:#338ced;--dn:#eb6263;--upbg:#14263b;--dnbg:#3a1b1b;--mid:#383838}}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;margin:0;background:var(--bg);color:var(--ink);line-height:1.5}
main{max-width:920px;margin:0 auto;padding:28px 18px 70px}
h1{font-size:28px;margin:0 0 6px}
h2{font-size:20px;margin:40px 0 4px}
.lead{color:var(--ink2);font-size:15px;margin:0 0 14px}
.sub{color:var(--ink2);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:12px 0}
.hero{border-width:2px;border-color:var(--ink)}
.when{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}
.day{font-size:15px;font-weight:600}
.time{color:var(--ink2);font-size:14px}
.title{font-size:20px;font-weight:700;margin:0 0 10px}
.badge{display:inline-flex;align-items:center;gap:5px;font-size:13px;font-weight:600;padding:2px 10px;border-radius:999px;border:1px solid var(--line)}
.badge .dot{width:9px;height:9px;border-radius:50%}
.nums{display:flex;gap:10px;flex-wrap:wrap;margin:4px 0 12px}
.num{background:var(--bg);border-radius:10px;padding:6px 14px;min-width:96px}
.num b{display:block;font-size:22px;font-weight:700}
.num span{font-size:12px;color:var(--ink2)}
.rows{width:100%;border-collapse:collapse;font-size:14px;margin:0 0 12px}
.rows td,.rows th{padding:5px 6px;border-bottom:1px solid var(--line);text-align:right}
.rows th{color:var(--ink2);font-weight:500;font-size:12px}
.rows td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.scen{display:grid;grid-template-columns:1fr 1fr;gap:10px}
@media (max-width:640px){.scen{grid-template-columns:1fr}}
.side{border-radius:10px;padding:10px 12px;background:var(--bg)}
.side h4{margin:0 0 8px;font-size:14px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:4px;font-size:13px;padding:3px 9px;border-radius:999px;background:var(--card);border:1px solid var(--line)}
.chip .a{font-weight:700}
.chip.up .a{color:var(--up)} .chip.dn .a{color:var(--dn)}
.quiet{color:var(--ink2);font-size:14px}
.res{display:flex;gap:12px;align-items:flex-start;padding:12px 0;border-bottom:1px solid var(--line)}
.res:last-child{border-bottom:0}
.res .d{min-width:74px;color:var(--ink2);font-size:13px}
.res .body{flex:1}
.res .t{font-weight:600}
.res .m{font-size:14px;color:var(--ink2)}
.chart{margin-top:8px}
.bar-row{display:grid;grid-template-columns:120px 1fr 64px;gap:10px;align-items:center;height:30px;font-size:14px}
.track{position:relative;height:16px}
.track .zero{position:absolute;left:50%;top:-4px;bottom:-4px;width:1px;background:var(--ink2);opacity:.5}
.track .bar{position:absolute;top:0;height:16px;border-radius:4px}
.bar.up{background:var(--up)} .bar.dn{background:var(--dn)}
.bar-row .v{font-variant-numeric:tabular-nums;text-align:left;direction:ltr}
.bar-row:hover{background:var(--bg)}
.axis{display:grid;grid-template-columns:120px 1fr 64px;gap:10px;font-size:12px;color:var(--ink2)}
.axis div:nth-child(2){display:flex;justify-content:space-between}
.state{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:8px}
.st{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px}
.st span{display:block;font-size:12px;color:var(--ink2)}
.st b{font-size:16px}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 16px;margin:10px 0;font-size:14px}
summary{cursor:pointer;font-weight:600}
details ul{margin:8px 0 0;padding-inline-start:20px}
"""
IMP_HE = {"high": "חשובה מאוד", "medium": "חשובה", "low": "נמוכה"}
DAY_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]
ASSET_HE = {"DGS2": "ריבית אג\"ח לשנתיים", "SPY": "S&P 500 (השוק)"}


def _num(x, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "-"
    return f"{x:+.2f}{'%' if pct else ''}"


def _when(t: pd.Timestamp, today: pd.Timestamp) -> str:
    days = (t.normalize() - today).days
    rel = {0: "היום", 1: "מחר", -1: "אתמול"}.get(days, f"בעוד {days} ימים" if days > 0 else f"לפני {-days} ימים")
    return f'<span class="day">יום {DAY_HE[t.weekday()]}, {t:%d/%m}</span><span class="time">{t:%H:%M} שעון ניו יורק · {rel}</span>'


def _key_series(g: pd.DataFrame, eff: pd.DataFrame) -> str:
    """The release of a same-time group the market reacts to most."""
    order = {"high": 0, "medium": 1, "low": 2}
    top = g[g.importance.map(order) == g.importance.map(order).min()]   # most important first
    e = eff[eff.clear & eff.series.isin(top.series) & eff.asset.isin(["SPY", "DGS2"])]
    if len(e):
        return e.assign(a=e.t_z.abs()).sort_values("a", ascending=False).series.iloc[0]
    return top.series.iloc[0]


def _moves(series: str, eff: pd.DataFrame, mult: float = 1.0) -> dict:
    """Measured moves for a surprise of `mult` usual surprises: market,
    bonds, and sectors relative to the market (clear effects only)."""
    e = eff[(eff.series == series) & eff.clear].set_index("asset")
    out = {a: e.loc[a, "slope_z"] * mult for a in ["DGS2", "SPY"] if a in e.index}
    out["sectors"] = {k: e.loc[k, "slope_z"] * mult for k in ms.SECTORS if k in e.index}
    return out


def _chips(m: dict) -> str:
    parts = []
    for a in ["DGS2", "SPY"]:
        if a in m:
            v = m[a]
            word = "עולה" if v > 0 else "יורד"
            if a == "DGS2":
                word = "עולה" if v > 0 else "יורדת"
            val = f'<bdi dir="ltr">{v:+.1f}</bdi> נ"ב' if a == "DGS2" else f'<bdi dir="ltr">{v:+.2f}%</bdi>'
            parts.append(f'<span class="chip {"up" if v > 0 else "dn"}"><span class="a">{"▲" if v > 0 else "▼"}</span>'
                         f'{ASSET_HE[a]} {word} <small>({val})</small></span>')
    secs = sorted(m["sectors"].items(), key=lambda kv: -kv[1])
    for k, v in secs:
        word = "חזק מהשוק" if v > 0 else "חלש מהשוק"
        parts.append(f'<span class="chip {"up" if v > 0 else "dn"}"><span class="a">{"▲" if v > 0 else "▼"}</span>'
                     f'{ms.SECTOR_HE[k]}: {word} <small>(<bdi dir="ltr">{v:+.2f}%</bdi>)</small></span>')
    if not parts:
        return '<span class="quiet">בעבר כמעט לא הייתה תגובה ברורה.</span>'
    return f'<div class="chips">{"".join(parts)}</div>'


def _rows(g: pd.DataFrame, after: bool) -> str:
    esc = html.escape
    h = ['<table class="rows"><tr><th>נתון</th><th>צפי</th><th>קודם</th>']
    h.append('<th>בפועל</th></tr>' if after else '</tr>')
    for _, r in g.iterrows():
        h.append(f'<tr><td>{esc(r.name_he)}</td><td class="n">{_n(r.estimate)}</td><td class="n">{_n(r.previous)}</td>')
        h.append(f'<td class="n"><b>{_n(r.actual)}</b></td></tr>' if after else '</tr>')
    h.append('</table>')
    return "".join(h)


def _upcoming_card(g: pd.DataFrame, eff: pd.DataFrame, summary: pd.DataFrame, today, hero: bool) -> str:
    esc = html.escape
    key = _key_series(g, eff)
    t = g.date_et.iloc[0]
    imp = "high" if (g.importance == "high").any() else "medium"
    period = g.period.dropna().iloc[0] if g.period.notna().any() else ""
    h = [f'<div class="card{" hero" if hero else ""}"><div class="when">{_when(t, today)}'
         f'<span class="badge"><span class="dot" style="background:var({"--hi" if imp == "high" else "--med"})"></span>{IMP_HE[imp]}</span></div>',
         f'<div class="title">{esc(name_he(key))} <span class="sub">{esc(str(period))}</span></div>']
    if len(g) > 1:
        h.append(_rows(g, after=False))
    else:
        r = g.iloc[0]
        h.append(f'<div class="nums"><div class="num"><span>צפי</span><b>{_n(r.estimate)}</b></div>'
                 f'<div class="num"><span>הקודם</span><b>{_n(r.previous)}</b></div></div>')
    if key.startswith("Fed Interest Rate"):
        sm = summary.set_index("series").loc[key]
        h.append(f'<p class="quiet">הצפי כמעט תמיד נכון, ולכן אין "הפתעה" למדוד. אבל ביום ההחלטה השוק זז פי '
                 f'{sm.spy_abs_ratio:.1f} מיום רגיל. ההשפעה באה מדברי יו"ר הפד.</p></div>')
        return "".join(h)
    m = _moves(key, eff)
    if not m["sectors"] and "DGS2" not in m and "SPY" not in m:
        h.append('<p class="quiet">בעבר השוק כמעט לא הגיב להפתעות בהודעה הזו.</p></div>')
        return "".join(h)
    neg = {a: -v for a, v in m.items() if a != "sectors"}
    neg["sectors"] = {k: -v for k, v in m["sectors"].items()}
    h.append('<div class="scen">'
             f'<div class="side"><h4>▲ אם יצא <u>גבוה</u> מהצפי</h4>{_chips(m)}</div>'
             f'<div class="side"><h4>▼ אם יצא <u>נמוך</u> מהצפי</h4>{_chips(neg)}</div></div>'
             '<p class="sub" style="margin:8px 0 0">אם יצא כמו הצפי: כנראה יום רגוע. השוק כבר מתמחר את הצפי. '
             'המספרים: תנועה ממוצעת בעבר בהפתעה בגודל רגיל.</p></div>')
    return "".join(h)


def _result_row(g: pd.DataFrame, eff: pd.DataFrame) -> str:
    esc = html.escape
    key = _key_series(g, eff)
    r = g[g.series == key].iloc[0]
    t = r.date_et
    z = r.surprise_z
    if not np.isfinite(z) or abs(z) < ms.INLINE_Z:
        badge = '<span class="badge"><span class="dot" style="background:var(--mid);border:1px solid var(--ink2)"></span>כמו הצפי</span>'
        meaning = "כמעט בלי הפתעה, ולכן בעבר כמעט לא הייתה תגובה."
    else:
        up = z > 0
        badge = (f'<span class="badge"><span class="dot" style="background:var({"--up" if up else "--dn"})"></span>'
                 f'{"▲ גבוה מהצפי" if up else "▼ נמוך מהצפי"}</span>')
        m = _moves(key, eff, z)
        bits = []
        if "DGS2" in m:
            bits.append(f'ריבית אג"ח לשנתיים {"עולה" if m["DGS2"] > 0 else "יורדת"}')
        if "SPY" in m:
            bits.append(f'השוק {"עולה" if m["SPY"] > 0 else "יורד"}')
        top = sorted(m["sectors"].items(), key=lambda kv: -abs(kv[1]))[:2]
        bits += [f'{ms.SECTOR_HE[k]} {"חזק" if v > 0 else "חלש"} מהשוק' for k, v in top]
        meaning = ("לפי העבר: " + ", ".join(bits) + ".") if bits else "בעבר כמעט לא הייתה תגובה ברורה להודעה הזו."
    move = ""
    if np.isfinite(r.spy_move):
        move = f' בפועל השוק זז <b dir="ltr">{r.spy_move:+.2f}%</b> באותו יום.'
    others = ""
    if len(g) > 1:
        others = f'<details style="margin:6px 0 0;padding:6px 10px"><summary>עוד {len(g) - 1} נתונים באותה שעה</summary>{_rows(g, after=True)}</details>'
    return (f'<div class="res"><div class="d">יום {DAY_HE[t.weekday()]}<br>{t:%d/%m}</div><div class="body">'
            f'<div class="t">{esc(name_he(key))} {badge}</div>'
            f'<div class="m">יצא <b>{_n(r.actual)}</b> מול צפי {_n(r.estimate)}. {meaning}{move}</div>{others}</div></div>')


def _sector_chart(series: str, eff: pd.DataFrame) -> str:
    m = _moves(series, eff)
    mkt = m.get("SPY", 0.0)
    vals = {k: mkt + m["sectors"].get(k, 0.0) for k in ms.SECTORS}
    lim = max(0.25, max(abs(v) for v in vals.values()) * 1.1)
    h = ['<div class="card chart">']
    for k, v in sorted(vals.items(), key=lambda kv: -kv[1]):
        w = abs(v) / lim * 50
        side = "up" if v > 0 else "dn"
        # RTL page, LTR number line: positive to the right of zero
        pos = f"left:50%;width:{w:.1f}%" if v > 0 else f"left:{50 - w:.1f}%;width:{w:.1f}%"
        tip = f"{ms.SECTOR_HE[k]}: {v:+.2f}% (השוק {mkt:+.2f}%, הסקטור ביחס לשוק {m['sectors'].get(k, 0.0):+.2f}%)"
        bar = f'<div class="bar {side}" style="{pos}"></div>' if abs(v) > 0.005 else ""
        h.append(f'<div class="bar-row" title="{html.escape(tip)}"><div>{ms.SECTOR_HE[k]}</div>'
                 f'<div class="track" dir="ltr"><div class="zero"></div>{bar}</div><div class="v">{v:+.2f}%</div></div>')
    h.append(f'<div class="axis"><div></div><div dir="ltr"><span>▼ יורד</span><span>0</span><span>עולה ▲</span></div><div></div></div></div>')
    return "".join(h)


def render_page(board: pd.DataFrame, scores: pd.DataFrame, today: pd.Timestamp,
                eff: pd.DataFrame | None = None) -> str:
    esc = html.escape
    if eff is None:
        eff = store.load_table("macro_effects")
    summary = store.load_table("macro_event_summary")
    state = {}
    try:
        fred = ms._fred()
        px = ms._prices()
        st = ms._states(fred, px.resample("ME").last().index)
        state = st.iloc[-1].to_dict() if len(st) else {}
    except Exception as e:   # noqa: BLE001
        log.warning("state: %s", e)
    last_px = ms._prices()["SPY"].dropna().index.max()
    out = [f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>מאקרו</title>'
           f'<style>{CSS}</style></head><body><main>',
           f'<h1>מאקרו: מה צפוי השבוע</h1>'
           f'<p class="lead">הודעות כלכליות בארה"ב, ואיך השוק הגיב אליהן בעבר. '
           f'עודכן {today:%d/%m/%Y}. מידע בלבד, לא המלצת השקעה.</p>']

    nxt = board[~board.released & (board.date_et >= today) & (board.importance != "low")]
    groups = [g for _, g in nxt.groupby("date_et", sort=True)]
    # the first group with a measured effect is the headline
    hero_i = next((i for i, g in enumerate(groups) if (g.importance == "high").any()), 0)
    out.append('<h2>ההודעות הקרובות</h2><p class="lead">רק הודעות שמזיזות את השוק. לכל אחת: מה יקרה בדרך כלל אם '
               'הנתון יפתיע למעלה או למטה. ▲ כחול = עולה או חזק מהשוק, ▼ אדום = יורד או חלש מהשוק.</p>')
    if not groups:
        out.append('<div class="card quiet">אין הודעות חשובות בשבועיים הקרובים.</div>')
    for i, g in enumerate(groups):
        out.append(_upcoming_card(g, eff, summary, today, hero=(i == hero_i)))

    if groups and (groups[hero_i].importance == "high").any():
        key = _key_series(groups[hero_i], eff)
        if eff[(eff.series == key) & eff.clear].shape[0]:
            out.append(f'<h2>איך כל סקטור יגיב אם {esc(name_he(key))} יפתיע למעלה</h2>'
                       '<p class="lead">התנועה הממוצעת של כל סקטור ביום ההודעה (כולל תנועת השוק כולו), בהפתעה בגודל רגיל. '
                       'אם הנתון יפתיע למטה, הכיוון הפוך. העבר את העכבר על שורה לפירוט.</p>')
            out.append(_sector_chart(key, eff))

    done = board[board.released & (board.importance != "low")]
    out.append('<h2>מה יצא בשבוע האחרון</h2>')
    if len(done):
        out.append('<div class="card">')
        for _, g in sorted(done.groupby("date_et"), key=lambda kv: kv[0], reverse=True):
            out.append(_result_row(g, eff))
        out.append('</div>')
        if done.spy_move.isna().any():
            out.append(f'<p class="sub">תנועת השוק בפועל מוצגת רק עד {last_px:%d/%m} (המחירים מתעדכנים בריצה היומית).</p>')
    else:
        out.append('<div class="card quiet">לא יצאו הודעות חשובות בשבוע האחרון.</div>')

    out.append('<h2>מצב הכלכלה היום</h2><div class="state">')
    for k, (label, vals) in STATE_HE.items():
        if k in state:
            out.append(f'<div class="st"><span>{label}</span><b>{vals.get(state[k], state[k])}</b></div>')
    out.append('</div><p class="sub">מידע בלבד: בבדיקה על העבר (מ-1999) מצב הכלכלה לא ניבא איזה סקטור יצליח יותר.</p>')

    sec = scores.drop_duplicates("sector_etf").dropna(subset=["sector_etf"]).sort_values(
        "macro_event_risk_pct", ascending=False)
    t = ['<details><summary>טבלה מלאה: רגישות כל סקטור להודעות הקרובות</summary><table class="rows">'
         '<tr><th>סקטור</th><th>רגישות</th><th>ההודעה החשובה לסקטור</th><th>אם תצא מעל הצפי</th>'
         '<th>השפעה צפויה מהשבוע האחרון</th></tr>']
    for _, r in sec.iterrows():
        t.append(f'<tr><td>{ms.SECTOR_HE.get(r.sector_etf, r.sector_etf)}</td><td class="n">{r.macro_event_risk_pct:.2f}%</td>'
                 f'<td>{esc(name_he(r.macro_key_event)) if isinstance(r.macro_key_event, str) else "-"}</td>'
                 f'<td class="n" dir="ltr">{_num(r.macro_key_if_above_pct, True)}</td>'
                 f'<td class="n" dir="ltr">{_num(r.macro_recent_effect_pct, True)}</td></tr>')
    t.append('</table><p class="sub">רגישות = סכום התנועות הצפויות של הסקטור (בערך מוחלט), אם כל הודעה תפתיע בגודל רגיל. '
             'כל מניה מקבלת את הנתונים של הסקטור שלה.</p></details>')
    out.append("".join(t))
    out.append('<details><summary>הערות כנות (מה חשוב לדעת)</summary><ul>'
               '<li>השוק מתמחר את הצפי לפני ההודעה. ההפתעה נכנסת למחיר ביום ההודעה עצמו, ואחר כך בדרך כלל לא ממשיכה.</li>'
               '<li>"הפתעה רגילה" = הגודל הרגיל של ההפרש בין הנתון לצפי באותה הודעה.</li>'
               '<li>יש צפי רק מ-2019: כ-90 הודעות לכל סוג חודשי. תגובות חלשות קשה להבחין מרעש.</li>'
               '<li>הודעות של אותו בוקר (למשל אינפלציה חודשית ושנתית) חולקות את אותה תגובה.</li>'
               '<li>מניות הגיבו לאינפלציה חזק ב-2019 עד 2022, וחלש מאז. אג"ח הגיבו באופן יציב.</li>'
               '<li>הרגישות היא של הסקטור. כל מניה יכולה להגיב אחרת.</li>'
               '<li>דירוג המאקרו הוא מידע בלבד, כי בבדיקה על העבר לא נמצא לו יתרון.</li>'
               f'<li>מוצגות רק הודעות שמופיעות ביומן של EODHD. מחירי השוק עד {last_px:%d/%m/%Y}.</li></ul></details>')
    out.append('</main></body></html>')
    return "".join(out)


def run(today: pd.Timestamp | None = None) -> dict:
    today = (today or pd.Timestamp.now(tz="America/New_York").tz_localize(None)).normalize()
    board, eff = build_board(today)
    scores = build_scores(board, eff, today)
    store.save_table(eff, "macro_effects")
    store.save_table(board, "macro_board")
    store.save_table(scores, "macro_scores")
    page = DATA_DIR / "site" / "macro_he.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(render_page(board, scores, today, eff), encoding="utf-8")
    out = {"board_rows": int(len(board)), "upcoming": int((~board.released).sum()),
           "released": int(board.released.sum()), "clear_effects": int(eff.clear.sum()),
           "page": str(page)}
    log.info("macro board: %s", out)
    return out
