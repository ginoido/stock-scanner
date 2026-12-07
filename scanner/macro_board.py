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
CSS = """
body{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;margin:0;background:#f7f7f5;color:#1d1d1b}
main{max-width:1100px;margin:0 auto;padding:24px 20px 60px}
h1{font-size:26px;margin:0 0 4px} h2{font-size:19px;margin:32px 0 10px}
.sub{color:#666;font-size:14px;margin-bottom:18px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:14px}
th,td{padding:8px 10px;border-bottom:1px solid #e6e6e2;text-align:right;vertical-align:top}
th{background:#efefeb;font-weight:600}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px}
.high{background:#fde2e1;color:#9b1c1c}.medium{background:#fdf0d5;color:#8a5a00}.low{background:#ececec;color:#555}
.pos{color:#11703a}.neg{color:#b42318}
.note{font-size:13px;color:#333;line-height:1.5}
.box{background:#fff;border:1px solid #e6e6e2;padding:12px 16px;border-radius:8px;font-size:14px;line-height:1.6}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}
.cell{background:#fff;border:1px solid #e6e6e2;border-radius:8px;padding:8px 12px;font-size:14px}
.cell b{display:block;font-size:12px;color:#666;font-weight:500}
"""
IMP_HE = {"high": "חשובה", "medium": "בינונית", "low": "נמוכה"}


def _num(x, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "-"
    cls = "pos" if x > 0 else ("neg" if x < 0 else "")
    return f'<span class="{cls}">{x:+.2f}{"%" if pct else ""}</span>'


def render_page(board: pd.DataFrame, scores: pd.DataFrame, today: pd.Timestamp) -> str:
    reg = store.load_table("macro_regime_study") if store.has_table("macro_regime_study") else pd.DataFrame()
    state = {}
    try:
        fred = ms._fred()
        px = ms._prices()
        st = ms._states(fred, px.resample("ME").last().index)
        state = st.iloc[-1].to_dict() if len(st) else {}
    except Exception as e:   # noqa: BLE001
        log.warning("state: %s", e)
    esc = html.escape
    last_px = ms._prices()["SPY"].dropna().index.max()
    out = [f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>מאקרו</title>'
           f'<style>{CSS}</style></head><body><main>',
           f'<h1>מאקרו: הודעות קרובות והשפעה צפויה</h1>'
           f'<div class="sub">ארה"ב בלבד. עודכן {today:%d/%m/%Y}. ההשפעות נמדדו על 2019 עד 2026. '
           f'מחירי השוק עד {last_px:%d/%m/%Y}. זה מידע בלבד, לא המלצת השקעה.</div>']
    out.append('<h2>מצב הכלכלה היום</h2><div class="grid">')
    for k, (label, vals) in STATE_HE.items():
        if k in state:
            out.append(f'<div class="cell"><b>{label}</b>{vals.get(state[k], state[k])}</div>')
    out.append('</div><p class="note">הערה כנה: בבדיקה על העבר (מ-1999) מצב הכלכלה לא ניבא באופן יציב '
               'איזה סקטור יצליח יותר ב-1, 3 או 6 החודשים הבאים. לכן הוא מוצג כמידע בלבד.</p>')

    def table(rows: pd.DataFrame, after: bool) -> str:
        h = ['<table><tr><th>מתי</th><th>הודעה</th><th>חשיבות</th><th>צפי</th><th>קודם</th>']
        if after:
            h.append('<th>בפועל</th><th>הפתעה</th><th>S&amp;P 500 ביום</th>')
        h.append('<th>הסבר קצר</th></tr>')
        for _, r in rows.iterrows():
            h.append(f'<tr><td>{r.date_et:%d/%m %H:%M}</td><td>{esc(r.name_he)}'
                     f'{" (" + esc(str(r.period)) + ")" if isinstance(r.period, str) else ""}</td>'
                     f'<td><span class="tag {r.importance}">{IMP_HE[r.importance]}</span></td>'
                     f'<td>{_fmt(r.estimate)}</td><td>{_fmt(r.previous)}</td>')
            if after:
                h.append(f'<td>{_fmt(r.actual)}</td><td>{_num(r.surprise_z)}</td><td>{_num(r.spy_move, True)}</td>')
            h.append(f'<td class="note">{esc(r.note_he)}</td></tr>')
        h.append('</table>')
        return "".join(h)

    nxt = board[~board.released & (board.date_et >= today)]
    nxt = nxt[nxt.importance != "low"]
    out.append(f'<h2>הודעות בשבועיים הקרובים ({len(nxt)})</h2>')
    out.append('<p class="note">רק הודעות בחשיבות חשובה או בינונית. השעה לפי שעון ניו יורק. '
               '"הפתעה רגילה" = הגודל הרגיל של ההפרש בין הנתון לצפי בהודעה הזו.</p>')
    out.append(table(nxt, after=False) if len(nxt) else '<p>אין הודעות חשובות בשבועיים הקרובים.</p>')
    done = board[board.released].sort_values("date_et", ascending=False)
    done = done[done.importance != "low"]
    out.append(f'<h2>הודעות שיצאו בשבוע האחרון ({len(done)})</h2>')
    out.append(table(done, after=True) if len(done) else '<p>אין.</p>')

    out.append('<h2>חשיפת הסקטורים להודעות הקרובות</h2>')
    sec = scores.drop_duplicates("sector_etf").dropna(subset=["sector_etf"]).sort_values(
        "macro_event_risk_pct", ascending=False)
    out.append('<table><tr><th>סקטור</th><th>רגישות להודעות הקרובות</th><th>ההודעה החשובה לסקטור</th>'
               '<th>אם תצא מעל הצפי</th><th>השפעה צפויה מהודעות השבוע האחרון</th></tr>')
    for _, r in sec.iterrows():
        out.append(f'<tr><td>{ms.SECTOR_HE.get(r.sector_etf, r.sector_etf)}</td>'
                   f'<td>{r.macro_event_risk_pct:.2f}%</td>'
                   f'<td>{esc(name_he(r.macro_key_event)) if isinstance(r.macro_key_event, str) else "-"}</td>'
                   f'<td>{_num(r.macro_key_if_above_pct, True)}</td><td>{_num(r.macro_recent_effect_pct, True)}</td></tr>')
    out.append('</table><p class="note">רגישות = סכום התנועות הצפויות (בערך מוחלט) של הסקטור, '
               'אם כל הודעה תפתיע בגודל רגיל. התנועה כוללת את השוק כולו ואת הסקטור ביחס לשוק. '
               'דירוג המאקרו של כל מניה לוקח את הנתונים של הסקטור שלה.</p>')
    out.append('<h2>הערות כנות</h2><div class="box">'
               '• השוק מתמחר את הצפי לפני ההודעה, וההפתעה נכנסת למחיר ביום ההודעה עצמו. אחר כך התנועה בדרך כלל לא ממשיכה.<br>'
               '• יש צפי רק מ-2019, כלומר כ-90 הודעות לכל סוג חודשי. תגובות חלשות קשה להבחין מרעש.<br>'
               '• הודעות שיוצאות באותו בוקר (למשל CPI חודשי ושנתי) חולקות את אותה תגובה.<br>'
               '• תגובת המניות לאינפלציה הייתה חזקה ב-2019 עד 2022 וחלשה מאז. תגובת האג"ח יציבה.<br>'
               '• הרגישות היא של הסקטור. כל מניה יכולה להגיב אחרת.<br>'
               '• דירוג המאקרו הוא מידע בלבד, כי בבדיקה על העבר לא נמצא לו יתרון.</div>')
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
    page.write_text(render_page(board, scores, today), encoding="utf-8")
    out = {"board_rows": int(len(board)), "upcoming": int((~board.released).sum()),
           "released": int(board.released.sum()), "clear_effects": int(eff.clear.sum()),
           "page": str(page)}
    log.info("macro board: %s", out)
    return out
