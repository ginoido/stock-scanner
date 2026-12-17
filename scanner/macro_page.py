"""Stage 5a: the macro page `data/site/macro_he.html` (Hebrew, right to left).

Layout (user, 2026-12-07: "clear at first glance"):
1. the next two weeks at a glance (a short list, low-importance releases
   greyed out);
2. one card per release time with a sector heat table of three scenarios:
   as consensus (already priced: calm day), worse than consensus, better
   than consensus. "Worse" = bad news for the economy: more inflation, or
   weaker activity / jobs. Numbers = the average move in the past for a
   usual-size surprise (`macro_effects`, clear effects only);
3. what came out in the last week and what it meant;
4. the state of the economy with the numbers behind every word, a small
   5-year chart, and the usual effect in theory (our test found no stable
   edge, so information only);
5. folded: the full sector table and the honest notes.

Colors (dataviz palette): blue = up, red = down, gray = nothing; always
with an arrow and words, never color alone.
"""
from __future__ import annotations

import html
import logging
import re

import numpy as np
import pandas as pd

from . import macro_study as ms
from . import store
from .macro_board import _effect_text, _fmt, _n, name_he

log = logging.getLogger("scanner")
esc = html.escape

CSS = """
:root{--bg:#f4f4f2;--card:#fff;--ink:#191919;--ink2:#666;--line:#e4e4e0;--up:#257de0;--dn:#ec4647;
--mid:#efefef;--good:#0aac23;--warn:#fbb315;--hi:#f18a59}
@media (prefers-color-scheme: dark){:root{--bg:#111;--card:#191919;--ink:#efefef;--ink2:#9c9c9c;--line:#2c2c2c;
--up:#338ced;--dn:#eb6263;--mid:#383838}}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,"Segoe UI",Arial,sans-serif;margin:0;background:var(--bg);color:var(--ink);line-height:1.5}
main{max-width:980px;margin:0 auto;padding:26px 16px 70px}
h1{font-size:28px;margin:0 0 4px}
h2{font-size:21px;margin:42px 0 4px;padding-top:6px}
.lead{color:var(--ink2);font-size:15px;margin:0 0 12px}
.sub{color:var(--ink2);font-size:13px}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--ink2);background:var(--card);
 border:1px solid var(--line);border-radius:10px;padding:8px 14px;margin:10px 0}
.legend i{display:inline-block;width:14px;height:14px;border-radius:4px;vertical-align:-2px;margin-inline-end:5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:14px 0}
.pill{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:600;padding:1px 9px;border-radius:999px;border:1px solid var(--line);white-space:nowrap}
.pill .dot{width:8px;height:8px;border-radius:50%}
/* the next two weeks */
.tl{width:100%;border-collapse:collapse;font-size:14px}
.tl td{padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:middle}
.tl tr:last-child td{border-bottom:0}
.tl .dt{white-space:nowrap;font-weight:600;width:110px}
.tl .dt span{display:block;font-weight:400;color:var(--ink2);font-size:12px}
.tl .nm a{color:inherit;font-weight:600;text-decoration:none;border-bottom:1px dashed var(--ink2)}
.tl .ab{color:var(--ink2);font-size:13px}
.tl .cv{white-space:nowrap;text-align:left}
.tl tr.low{color:var(--ink2)} .tl tr.low .nm{font-weight:400}
/* release card */
.head{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start}
.title{font-size:22px;font-weight:700;margin:0}
.when{color:var(--ink2);font-size:14px}
.about{background:var(--bg);border-radius:10px;padding:10px 14px;margin:12px 0;font-size:14px}
.big{display:flex;gap:10px;flex-wrap:wrap}
.num{background:var(--bg);border-radius:10px;padding:6px 14px;text-align:center;min-width:88px}
.num b{display:block;font-size:24px;line-height:1.2}
.num span{font-size:12px;color:var(--ink2)}
.rows{width:100%;border-collapse:collapse;font-size:13px;margin:8px 0}
.rows td,.rows th{padding:4px 6px;border-bottom:1px solid var(--line);text-align:right}
.rows th{color:var(--ink2);font-weight:500}
.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.story{font-size:15px;margin:12px 0 8px;line-height:1.7}
.story b.dn{color:var(--dn)} .story b.up{color:var(--up)}
/* scenario heat table */
.heat{width:100%;border-collapse:separate;border-spacing:3px;font-size:14px;margin-top:6px}
.heat th{font-size:13px;font-weight:600;padding:8px 6px;border-radius:8px;background:var(--bg);vertical-align:bottom}
.heat th small{display:block;font-weight:400;color:var(--ink2);font-size:12px}
.heat th.worse{box-shadow:inset 0 -3px 0 var(--hi)}
.heat td{padding:6px 8px;border-radius:6px;text-align:center;font-variant-numeric:tabular-nums;white-space:nowrap}
.heat td.lab{text-align:right;background:none;font-weight:500;white-space:normal}
.heat tr.mkt td.lab{font-weight:700}
.heat tr.sep td{padding:0;height:6px}
.heat td.calm{background:var(--bg);color:var(--ink2);font-size:13px;white-space:normal;line-height:1.5}
.heat td.z{color:var(--ink2)}
.heat .a{font-size:11px;margin-inline-start:3px}
.calm-m{display:none}
@media (max-width:640px){.heat{font-size:12px}.heat td{padding:5px 3px}
 .heat .cm{display:none}.heat th{width:auto!important}.calm-m{display:block;background:var(--bg);border-radius:8px;padding:6px 10px;font-size:13px;color:var(--ink2);margin-top:8px}
 .tl tr{display:grid;grid-template-columns:auto 1fr auto;grid-template-areas:"dt pill cv" "nm nm nm";gap:4px 10px;
  padding:8px 0;border-bottom:1px solid var(--line)}
 .tl td{border:0;padding:0}.tl .dt{grid-area:dt;width:auto}.tl .nm{grid-area:nm}.tl td:nth-child(3){grid-area:pill;justify-self:end}
 .tl .cv{grid-area:cv}.title{font-size:19px}}
/* last week */
.res{display:grid;grid-template-columns:72px 1fr;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.res:last-child{border-bottom:0}
.res .d{color:var(--ink2);font-size:13px}
.res .t{font-weight:700;font-size:16px}
.res .m{font-size:14px;margin-top:2px}
.res details{margin-top:6px;font-size:13px}
/* economy */
.eco{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:12px}
.ec{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;display:flex;flex-direction:column;gap:6px}
.ec .top{display:flex;justify-content:space-between;align-items:center;gap:8px}
.ec .nm{font-size:13px;color:var(--ink2)}
.ec .word{font-size:20px;font-weight:700}
.ec .val{font-size:14px}
.ec .why{font-size:13px;color:var(--ink2)}
.ec .eff{font-size:13px;border-top:1px solid var(--line);padding-top:6px}
.ec svg{width:100%;height:46px}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 16px;margin:10px 0;font-size:14px}
summary{cursor:pointer;font-weight:600}
details ul{margin:8px 0 0;padding-inline-start:20px}
"""

DAY_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]
IMP = {"high": ("חשובה מאוד", "--hi"), "medium": ("חשובה", "--warn"), "low": ("השפעה קטנה", "--mid")}

# What each release says, in one line (by keyword of the EODHD type)
ABOUT = [
    ("Core Inflation", "אינפלציה בלי מזון ואנרגיה (הנתון שהפד מסתכל עליו יותר)."),
    ("Inflation Rate", "מדד המחירים לצרכן: כמה עלו המחירים. אינפלציה גבוהה = הפד מוריד ריבית לאט יותר, או מעלה."),
    ("PCE", "מדד האינפלציה המועדף על הפד."),
    ("PPI", "מחירים ברמת היצרן: אינפלציה שעוד עלולה להגיע לצרכן."),
    ("Non Farm Payrolls", "כמה משרות נוספו בחודש (בלי חקלאות). מדד מרכזי לחוזק הכלכלה."),
    ("Nonfarm Payrolls Private", "משרות שנוספו במגזר הפרטי."),
    ("Unemployment", "אחוז המובטלים מכוח העבודה."),
    ("Hourly Earnings", "עליית השכר. שכר שעולה מהר דוחף אינפלציה."),
    ("Jobless Claims", "כמה אנשים ביקשו דמי אבטלה השבוע. עלייה = שוק עבודה נחלש."),
    ("ADP", "משרות במגזר הפרטי לפי חברת השכר ADP (יומיים לפני דוח המשרות)."),
    ("JOLTs", "כמה משרות פנויות יש במשק."),
    ("ISM Manufacturing Prices", "סקר מנהלי רכש בתעשייה: האם המחירים שהם משלמים עולים."),
    ("ISM Manufacturing", "סקר מנהלי רכש בתעשייה. מעל 50 = התרחבות, מתחת = התכווצות."),
    ("ISM Services", "סקר מנהלי רכש בשירותים (רוב הכלכלה). מעל 50 = התרחבות."),
    ("Retail Sales", "כמה הצרכנים קנו בחנויות. הצריכה היא כ-70% מהכלכלה."),
    ("GDP", "צמיחת הכלכלה ברבעון."),
    ("Consumer Sentiment", "אמון הצרכנים: עד כמה הם אופטימיים."),
    ("Consumer Confidence", "אמון הצרכנים: עד כמה הם אופטימיים."),
    ("Fed Interest Rate", "החלטת הריבית של הבנק המרכזי, והדברים שהיו\"ר אומר אחריה."),
    ("Budget", "הפער בין הכנסות הממשלה להוצאות שלה בחודש (מספר שלילי = גירעון)."),
    ("Construction", "כמה הוציאו על בנייה."),
    ("Factory Orders", "הזמנות חדשות למפעלים."),
    ("Durable Goods", "הזמנות של מוצרים יקרים (מטוסים, מכונות)."),
    ("Home Sales", "מכירות בתים."),
    ("Housing Starts", "כמה בתים התחילו לבנות."),
    ("Building Permits", "היתרי בנייה חדשים."),
    ("Industrial Production", "כמה ייצרו מפעלים, מכרות וחשמל."),
    ("Balance of Trade", "יצוא פחות יבוא."),
    ("Consumer Credit", "כמה אשראי לקחו הצרכנים."),
    ("Wholesale Inventories", "מלאי אצל סיטונאים."),
]
# A HIGHER number is bad news for the economy (more inflation / weaker jobs);
# for all other series a LOWER number is the bad news.
HIGH_IS_WORSE = ("Inflation", "PPI", "Producer Price", "PCE", "Hourly Earnings", "Unemployment",
                 "Jobless Claims", "Prices", "Unit Labour")


def about(series: str) -> str:
    for k, txt in ABOUT:
        if k in series:
            return txt
    return ""


def worse_sign(series: str) -> int:
    """+1 when a number ABOVE consensus is the worse news, -1 when below."""
    return 1 if any(k in series for k in HIGH_IS_WORSE) else -1


# ---------------------------------------------------------------- helpers
def _key_series(g: pd.DataFrame, eff: pd.DataFrame) -> str:
    """The release of a same-time group the market reacts to most."""
    order = {"high": 0, "medium": 1, "low": 2}
    top = g[g.importance.map(order) == g.importance.map(order).min()]
    e = eff[eff.clear & eff.series.isin(top.series) & eff.asset.isin(["SPY", "DGS2"])]
    if len(e):
        return e.assign(a=e.t_z.abs()).sort_values("a", ascending=False).series.iloc[0]
    return top.series.iloc[0]


def moves(series: str, eff: pd.DataFrame, mult: float = 1.0) -> dict:
    """Measured moves for `mult` usual surprises: bonds (bp), market (%),
    each sector's own move (% = market + sector vs market). Clear effects only."""
    e = eff[(eff.series == series) & eff.clear].set_index("asset")
    out = {a: float(e.loc[a, "slope_z"]) * mult for a in ["DGS2", "SPY"] if a in e.index}
    mkt = out.get("SPY", 0.0)
    rel = {k: float(e.loc[k, "slope_z"]) * mult for k in ms.SECTORS if k in e.index}
    out["sectors"] = {k: mkt + rel.get(k, 0.0) for k in ms.SECTORS} if (mkt or rel) else {}
    out["rel"] = rel
    return out


def _when(t: pd.Timestamp, today: pd.Timestamp) -> str:
    days = (t.normalize() - today).days
    rel = {0: "היום", 1: "מחר", -1: "אתמול"}.get(days, f"בעוד {days} ימים" if days > 0 else f"לפני {-days} ימים")
    return f"יום {DAY_HE[t.weekday()]} {t:%d/%m}, {t:%H:%M} שעון ניו יורק ({rel})"


def _pill(imp: str) -> str:
    label, var = IMP[imp]
    return f'<span class="pill"><span class="dot" style="background:var({var})"></span>{label}</span>'


def _cell(v: float, vmax: float, unit: str) -> str:
    if not np.isfinite(v) or abs(v) < 0.005:
        return '<td class="z">-</td>'
    share = min(abs(v) / vmax, 1.0) if vmax > 0 else 0
    pct = 12 + 48 * share                       # tint strength; text stays ink
    var = "--up" if v > 0 else "--dn"
    txt = f"{v:+.1f}" if unit == "bp" else f"{v:+.2f}%"
    return (f'<td style="background:color-mix(in srgb,var({var}) {pct:.0f}%,var(--card))">'
            f'<bdi dir="ltr">{txt}</bdi><span class="a">{"▲" if v > 0 else "▼"}</span></td>')


def _group_imp(g: pd.DataFrame) -> str:
    return "high" if (g.importance == "high").any() else ("medium" if (g.importance == "medium").any() else "low")


# ---------------------------------------------------------------- sections
def _timeline(groups: list[pd.DataFrame], eff: pd.DataFrame, today) -> str:
    h = ['<div class="card" style="padding:6px 16px"><table class="tl">']
    for g in groups:
        key = _key_series(g, eff)
        r = g[g.series == key].iloc[0]
        imp = _group_imp(g)
        t = r.date_et
        more = f' <span class="sub">+{len(g) - 1} נתונים</span>' if len(g) > 1 else ""
        nm = (f'<a href="#r{t:%m%d%H%M}">{esc(name_he(key))}</a>' if imp != "low" else esc(name_he(key)))
        h.append(f'<tr class="{imp}"><td class="dt">יום {DAY_HE[t.weekday()]} {t:%d/%m}<span>{t:%H:%M}</span></td>'
                 f'<td class="nm">{nm}{more}<div class="ab">{esc(about(key))}</div></td>'
                 f'<td>{_pill(imp)}</td>'
                 f'<td class="cv n">צפי <b>{_n(r.estimate)}</b><br><span class="sub">קודם {_n(r.previous)}</span></td></tr>')
    h.append('</table></div>')
    return "".join(h)


def _story(m: dict, worse_word: str) -> str:
    bits = []
    if "DGS2" in m:
        bits.append(f'ריבית האג"ח לשנתיים <b class="{"up" if m["DGS2"] > 0 else "dn"}">'
                    f'{"עולה" if m["DGS2"] > 0 else "יורדת"}</b>')
    if "SPY" in m and abs(m["SPY"]) >= 0.05:
        bits.append(f'השוק <b class="{"up" if m["SPY"] > 0 else "dn"}">{"עולה" if m["SPY"] > 0 else "יורד"}</b>')
    rel = sorted(m["rel"].items(), key=lambda kv: kv[1])
    hurt = [ms.SECTOR_HE[k] for k, v in rel if v < 0][:3]
    hold = [ms.SECTOR_HE[k] for k, v in rel[::-1] if v > 0][:3]
    if hurt:
        bits.append("נפגעים יותר מהשוק: " + ", ".join(hurt))
    if hold:
        bits.append("מחזיקים טוב יותר: " + ", ".join(hold))
    if not bits:
        return ""
    return f'<div class="story">אם יצא <b>{worse_word}</b>: ' + " · ".join(bits) + ". בכיוון ההפוך, הכול הפוך.</div>"


def _release_card(g: pd.DataFrame, eff: pd.DataFrame, summary: pd.DataFrame, today) -> str:
    key = _key_series(g, eff)
    r = g[g.series == key].iloc[0]
    t = r.date_et
    imp = _group_imp(g)
    period = str(r.period) if isinstance(r.period, str) else ""
    h = [f'<div class="card" id="r{t:%m%d%H%M}"><div class="head"><div>'
         f'<p class="title">{esc(name_he(key))} <span class="sub">{esc(period)}</span></p>'
         f'<div class="when">{_when(t, today)}</div></div>{_pill(imp)}</div>']
    ab = about(key)
    h.append(f'<div class="big" style="margin-top:12px"><div class="num"><span>הצפי</span><b>{_n(r.estimate)}</b></div>'
             f'<div class="num"><span>הנתון הקודם</span><b>{_n(r.previous)}</b></div></div>')
    if ab:
        h.append(f'<div class="about">{esc(ab)}</div>')
    if len(g) > 1:
        h.append('<details><summary>כל הנתונים שיוצאים באותה שעה</summary><table class="rows"><tr><th>נתון</th>'
                 '<th>צפי</th><th>קודם</th></tr>' + "".join(
                     f'<tr><td>{esc(x.name_he)}</td><td class="n">{_n(x.estimate)}</td><td class="n">{_n(x.previous)}</td></tr>'
                     for _, x in g.iterrows()) + '</table></details>')
    if key.startswith("Fed Interest Rate"):
        sm = summary.set_index("series").loc[key]
        h.append(f'<div class="story">הצפי כמעט תמיד נכון, ולכן אין "הפתעה" למדוד. אבל ביום ההחלטה השוק זז פי '
                 f'{sm.spy_abs_ratio:.1f} מיום רגיל, ואג"ח לשנתיים פי {sm.dgs2_abs_ratio:.1f}. ההשפעה באה מדברי יו"ר הפד.</div></div>')
        return "".join(h)

    ws = worse_sign(key)
    worse = moves(key, eff, ws)
    better = moves(key, eff, -ws)
    if not worse["sectors"] and "DGS2" not in worse:
        h.append('<div class="story">בעבר השוק כמעט לא הגיב להפתעות בהודעה הזו, לא למעלה ולא למטה.</div></div>')
        return "".join(h)
    sc = r.scale if np.isfinite(r.scale) else np.nan
    hi, lo = r.estimate + sc, r.estimate - sc
    w_lim = f"{_n(hi)} ומעלה" if ws > 0 else f"{_n(lo)} ומטה"
    b_lim = f"{_n(lo)} ומטה" if ws > 0 else f"{_n(hi)} ומעלה"
    w_word = "גבוה מהצפי" if ws > 0 else "נמוך מהצפי"
    b_word = "נמוך מהצפי" if ws > 0 else "גבוה מהצפי"
    h.append(_story(worse, f"מחמיר ({w_word})"))
    vmax = max([abs(v) for v in worse["sectors"].values()] + [abs(worse.get("SPY", 0))] + [0.1])
    bmax = max(abs(worse.get("DGS2", 0)), 1.0)
    h.append('<div class="calm-m">כמו הצפי (בערך ' + _n(r.estimate) + '): השוק כבר מתמחר את זה. בעבר, יום רגוע.</div>')
    h.append('<table class="heat"><tr><th style="width:24%"></th>'
             f'<th class="cm" style="width:20%">כמו הצפי<small>בערך {_n(r.estimate)}</small></th>'
             f'<th class="worse" style="width:28%">מחמיר: {w_word}<small>{w_lim}</small></th>'
             f'<th>טוב מהצפי: {b_word}<small>{b_lim}</small></th></tr>')
    rows = [x for x in [("DGS2", 'ריבית אג"ח לשנתיים <span class="sub">(נ"ב)</span>', "bp"),
                        ("SPY", "S&P 500 (כל השוק)", "pct")] if x[0] in worse]
    secs = sorted(worse["sectors"].items(), key=lambda kv: kv[1]) if worse["sectors"] else []
    rest = ""
    if "SPY" not in worse:          # no market move: show only the sectors that react
        secs = [kv for kv in secs if kv[0] in worse["rel"]]
        rest = '<tr><td class="lab sub">שאר הסקטורים והשוק: בלי תגובה ברורה בעבר</td><td class="z">-</td><td class="z">-</td></tr>'
    n_rows = len(rows) + (1 if rows else 0) + len(secs) + (1 if rest else 0)
    calm = ('<td class="calm cm" rowspan="{n}">השוק כבר מתמחר את הצפי לפני ההודעה.<br><br>'
            'בעבר, ביום כזה השוק היה <b>רגוע מהרגיל</b>, בלי תנועה צפויה לסקטורים.</td>').format(n=n_rows)
    first = True
    for a, label, unit in rows:
        h.append(f'<tr class="mkt"><td class="lab">{label}</td>{calm if first else ""}'
                 f'{_cell(worse.get(a, np.nan), bmax if unit == "bp" else vmax, unit)}'
                 f'{_cell(better.get(a, np.nan), bmax if unit == "bp" else vmax, unit)}</tr>')
        first = False
    if rows:
        h.append('<tr class="sep"><td colspan="3"></td></tr>')
    for k, v in secs:
        h.append(f'<tr><td class="lab">{ms.SECTOR_HE[k]}</td>{calm if first else ""}{_cell(v, vmax, "pct")}'
                 f'{_cell(better["sectors"][k], vmax, "pct")}</tr>')
        first = False
    h.append(rest)
    h.append('</table><p class="sub" style="margin:8px 0 0">המספרים = התנועה הממוצעת בעבר (2019 עד 2026) '
             'בהפתעה בגודל רגיל, כולל תנועת השוק כולו. הפתעה גדולה פי 2 = בערך פי 2. '
             f'"{w_lim}" = הפתעה בגודל רגיל.</p></div>')
    return "".join(h)


def _result_row(g: pd.DataFrame, eff: pd.DataFrame) -> str:
    key = _key_series(g, eff)
    r = g[g.series == key].iloc[0]
    t = r.date_et
    z = r.surprise_z
    if not np.isfinite(z) or abs(z) < ms.INLINE_Z:
        pill = '<span class="pill"><span class="dot" style="background:var(--mid);border:1px solid var(--ink2)"></span>= כמו הצפי</span>'
        meaning = "כמעט בלי הפתעה, ולכן בעבר כמעט לא הייתה תגובה."
    else:
        worse = np.sign(z) == worse_sign(key)
        pill = (f'<span class="pill"><span class="dot" style="background:var({"--hi" if worse else "--good"})"></span>'
                f'{"▲ גבוה" if z > 0 else "▼ נמוך"} מהצפי: {"מחמיר" if worse else "טוב מהצפי"}</span>')
        m = moves(key, eff, z)
        bits = []
        if "DGS2" in m:
            bits.append(f'ריבית האג"ח {"עולה" if m["DGS2"] > 0 else "יורדת"}')
        if "SPY" in m and abs(m["SPY"]) >= 0.05:
            bits.append(f'השוק {"עולה" if m["SPY"] > 0 else "יורד"}')
        top = sorted(m["rel"].items(), key=lambda kv: -abs(kv[1]))[:2]
        bits += [f'{ms.SECTOR_HE[k]} {"חזק" if v > 0 else "חלש"} מהשוק' for k, v in top]
        meaning = ("משמעות לפי העבר: " + ", ".join(bits) + ".") if bits else "בעבר כמעט לא הייתה תגובה ברורה להודעה הזו."
    move = f' <b>בפועל השוק זז <bdi dir="ltr">{r.spy_move:+.2f}%</bdi> באותו יום.</b>' if np.isfinite(r.spy_move) else ""
    others = ""
    if len(g) > 1:
        others = ('<details style="padding:4px 10px"><summary>עוד ' + str(len(g) - 1) + ' נתונים באותה שעה</summary>'
                  '<table class="rows"><tr><th>נתון</th><th>צפי</th><th>בפועל</th></tr>' + "".join(
                      f'<tr><td>{esc(x.name_he)}</td><td class="n">{_n(x.estimate)}</td><td class="n"><b>{_n(x.actual)}</b></td></tr>'
                      for _, x in g.iterrows()) + '</table></details>')
    return (f'<div class="res"><div class="d">יום {DAY_HE[t.weekday()]}<br>{t:%d/%m}</div><div>'
            f'<div class="t">{esc(name_he(key))} {pill}</div>'
            f'<div class="m">יצא <b>{_n(r.actual)}</b> מול צפי {_n(r.estimate)}. {meaning}{move}</div>{others}</div></div>')


# ---------------------------------------------------------------- economy
def _spark(s: pd.Series, avg: float, ref: float | None = None) -> str:
    s = s.dropna()
    if len(s) < 3:
        return ""
    vals = list(s.values) + [avg] + ([ref] if ref is not None else [])
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    W, H = 280, 46

    def y(v):
        return H - 4 - (v - lo) / span * (H - 8)
    xs = np.linspace(4, W - 8, len(s))
    pts = " ".join(f"{x:.1f},{y(v):.1f}" for x, v in zip(xs, s.values))
    ref_line = (f'<line x1="0" x2="{W}" y1="{y(ref):.1f}" y2="{y(ref):.1f}" stroke="var(--hi)" stroke-width="1" '
                f'stroke-dasharray="2 3"/>' if ref is not None else "")
    return (f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" dir="ltr" role="img">'
            f'<title>5 שנים אחרונות. קו מקווקו אפור = הממוצע</title>'
            f'<line x1="0" x2="{W}" y1="{y(avg):.1f}" y2="{y(avg):.1f}" stroke="var(--ink2)" stroke-width="1" stroke-dasharray="4 3"/>'
            f'{ref_line}<polyline points="{pts}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-linejoin="round"/>'
            f'<circle cx="{xs[-1]:.1f}" cy="{y(s.values[-1]):.1f}" r="4" fill="var(--ink)"/></svg>')


def live_vix() -> tuple[float, pd.Timestamp] | None:
    """Latest VIX from Yahoo (FRED's VIXCLS is a day late)."""
    try:
        import yfinance as yf
        h = yf.Ticker("^VIX").history(period="5d", interval="5m")["Close"].dropna()
        if len(h):
            return float(h.iloc[-1]), h.index[-1].tz_convert("America/New_York").tz_localize(None)
    except Exception as e:   # noqa: BLE001
        log.warning("live VIX: %s", e)
    return None


def official(type_: str, comparison: str | None = None):
    """The latest published value of a US release in the EODHD calendar."""
    if not store.has_table(store.econ_table()):
        return None
    e = store.load_table(store.econ_table(), columns=["country", "type", "comparison", "date", "period", "actual"])
    e = e[(e.country == "US") & (e.type == type_) & e.actual.notna()]
    if comparison:
        e = e[e.comparison == comparison]
    return e.sort_values("date").iloc[-1] if len(e) else None


def economy(fred: pd.DataFrame) -> list[dict]:
    """Today's state of the economy with the numbers behind each word (the
    same rules as `macro_study._states`, on the latest data)."""
    m = fred.resample("ME").last()
    out = []

    def last5(s):
        s = s.dropna()
        return s[s.index > s.index[-1] - pd.DateOffset(years=5)]

    def mdate(s):
        return f"{s.dropna().index[-1]:%m/%Y}"

    def ago6(s):
        """The value 6 calendar months before the last one (by date, not by
        position: a month that was never published must not shift it)."""
        s = s.dropna()
        v = s.asof(s.index[-1] - pd.DateOffset(months=6) + pd.offsets.MonthEnd(0))
        return float(v) if pd.notna(v) else float("nan")

    ff = m["FEDFUNDS"].dropna()
    fed = official("Fed Interest Rate Decision")
    d6 = ff.iloc[-1] - ago6(ff)
    state = "rising" if d6 > 0.25 else ("falling" if d6 < -0.25 else "flat")
    word = {"rising": "עולה", "falling": "יורדת", "flat": "יציבה"}[state]
    eff = {"flat": "אין לחץ חדש מהריבית. השוק מנסה לנחש את הצעד הבא של הפד מהנתונים (אינפלציה, משרות), ולכן הם חשובים.",
           "rising": "הלוואות מתייקרות: לוחץ על נדל\"ן, תשתיות ומניות צמיחה. בנקים מרוויחים יותר על הפרש הריבית.",
           "falling": "הלוואות זולות יותר: תומך בנדל\"ן, תשתיות ומניות צמיחה. לפעמים סימן שהכלכלה נחלשת."}[state]
    out.append(dict(name="ריבית הפד", word=word, tone="neutral",
                    val=(f'יעד הריבית <b>{_n(fed.actual - 0.25, "%")} עד {_n(fed.actual, "%")}</b> (החלטה {fed.date:%d/%m/%Y}) · '
                         if fed is not None else "") +
                        f'ממוצע בפועל ב-{mdate(ff)}: <b>{_n(ff.iloc[-1], "%")}</b> · לפני חצי שנה {_n(ago6(ff), "%")} · '
                        f'ממוצע 5 שנים {_n(last5(ff).mean(), "%")} · 10 שנים {_n(ff[ff.index > ff.index[-1] - pd.DateOffset(years=10)].mean(), "%")}',
                    why=f'השתנתה ב-{_n(d6)} נקודות אחוז בחצי שנה. הכלל: שינוי של יותר מ-0.25 = עולה או יורדת, פחות מזה = יציבה. (נכון ל-{mdate(ff)})',
                    eff=eff, spark=_spark(last5(ff), last5(ff).mean())))

    # BLS's official 12-month change is computed from the NOT seasonally
    # adjusted index (CPIAUCNS); the adjusted one (CPIAUCSL) gave ~0.3 more in
    # 2026 and looked like a disagreement with the EODHD calendar (2026-12-13)
    # shift by 12 calendar months on the regular monthly index, THEN drop the
    # gaps (October 2025 was never published: shutdown); dropping first shifted
    # the later months against the wrong month a year before (fixed 2026-12-13)
    cpi_m = m["CPIAUCNS"] if "CPIAUCNS" in m and m["CPIAUCNS"].notna().sum() > 24 else m["CPIAUCSL"]
    yoy = ((cpi_m / cpi_m.shift(12) - 1) * 100).dropna()
    cpi = cpi_m.dropna()
    now, ago = yoy.iloc[-1], ago6(yoy)
    off = official("Inflation Rate", "yoy")
    rising = now > ago
    above = now > 3
    word = ("עולה" if rising else "יורדת") + (", מעל 3%" if above else ", מתחת ל-3%")
    if rising:
        eff = ("אינפלציה שעולה = הפד פחות ימהר להוריד ריבית, ואולי אף יעלה. זה בדרך כלל לוחץ על אג\"ח ועל מניות "
               "צמיחה (טכנולוגיה), שהשווי שלהן תלוי ברווחים רחוקים. אנרגיה וחומרי גלם נוטים להחזיק טוב יותר. "
               "לכן ה-CPI הקרוב חשוב במיוחד.")
    else:
        eff = "אינפלציה שיורדת = מקום להורדת ריבית. בדרך כלל טוב לאג\"ח ולמניות צמיחה."
    out.append(dict(name="אינפלציה (CPI שנתי)", word=word, tone="warn" if (rising and above) else ("good" if not rising else "neutral"),
                    val=(f'הנתון הרשמי האחרון: <b>{_n(off.actual, "%")}</b> ({esc(str(off.period))}) · ' if off is not None else "") +
                        f'לפי FRED ל-{mdate(cpi)}: <b>{_n(now, "%")}</b> · לפני חצי שנה {_n(ago, "%")} · ממוצע 5 שנים {_n(last5(yoy).mean(), "%")} · יעד הפד 2%',
                    why=(f'"עולה" כי הקצב עכשיו גבוה מלפני חצי שנה. ' if rising else f'"יורדת" כי הקצב עכשיו נמוך מלפני חצי שנה. ')
                        + ('"מעל 3%" = רחוק מהיעד. ' if above else '"מתחת ל-3%" = קרוב יותר ליעד. ')
                        + f'(נכון ל-{mdate(cpi)}, '
                        'לפי FRED, המדד שאינו מנוכה עונתיות, כמו בהודעה הרשמית של BLS).',
                    eff=eff, spark=_spark(last5(yoy), last5(yoy).mean(), 2.0)))

    sp = fred["T10Y2Y"].dropna()
    inv = sp.iloc[-1] < 0
    out.append(dict(name="עקום התשואות (10 שנים פחות שנתיים)", word="הפוך" if inv else "רגיל", tone="warn" if inv else "good",
                    val=f'עכשיו <b>{_n(sp.iloc[-1])}</b> נקודות · אג"ח לשנתיים {_n(fred["DGS2"].dropna().iloc[-1], "%")}, '
                        f'ל-10 שנים {_n(fred["DGS10"].dropna().iloc[-1], "%")} · ממוצע 5 שנים {_n(last5(sp).mean())}',
                    why=f"רגיל = ריבית ארוכה גבוהה מקצרה. הפוך (מתחת ל-0) הופיע בעבר לפני רוב המיתונים. (נכון ל-{sp.index[-1]:%d/%m/%Y})",
                    eff=("לא סימן אזהרה למיתון. שימו לב: ריבית האג\"ח עצמה גבוהה מהממוצע של 5 השנים, וזה לוחץ על נדל\"ן ותשתיות."
                         if not inv else "סימן אזהרה למיתון בשנה-שנתיים הקרובות (לא תמיד מתממש)."),
                    spark=_spark(last5(sp.resample("W").last()), last5(sp).mean(), 0.0)))

    u = m["UNRATE"].dropna()
    r3 = u.rolling(3).mean()
    sahm = r3.iloc[-1] - r3.rolling(12).min().iloc[-1]
    state = "deteriorating" if sahm >= 0.5 else ("improving" if u.iloc[-1] < ago6(u) else "stable")
    out.append(dict(name="שוק העבודה (אבטלה)", word={"deteriorating": "מחמיר", "improving": "משתפר", "stable": "יציב"}[state],
                    tone="warn" if state == "deteriorating" else "good",
                    val=f'אבטלה <b>{_n(u.iloc[-1], "%")}</b> · לפני חצי שנה {_n(ago6(u), "%")} · ממוצע 5 שנים {_n(last5(u).mean(), "%")}',
                    why=f'כלל Sahm: עלייה של 0.5 נקודה ומעלה בממוצע 3 חודשים = אזהרת מיתון. עכשיו {_n(sahm)}. (נכון ל-{mdate(u)})',
                    eff=("אין סימן למיתון בשוק העבודה. אנשים עובדים וצורכים." if state != "deteriorating"
                         else "שוק עבודה שנחלש מקדים בדרך כלל ירידה בצריכה וברווחים."),
                    spark=_spark(last5(u), last5(u).mean())))

    ip = m["INDPRO"].dropna()
    ch = (ip.iloc[-1] / ago6(ip) - 1) * 100
    out.append(dict(name="ייצור תעשייתי", word="צומח" if ch > 0 else "מתכווץ", tone="good" if ch > 0 else "warn",
                    val=f'שינוי בחצי שנה <b>{_n(ch, "%")}</b> · מדד {_n(ip.iloc[-1])} · ממוצע 5 שנים {_n(last5(ip).mean())}',
                    why=f'צומח = המדד גבוה מלפני חצי שנה. (נכון ל-{mdate(ip)})',
                    eff=("מפעלים מייצרים יותר: טוב לתעשייה ולחומרי גלם." if ch > 0
                         else "ייצור יורד: לוחץ על תעשייה וחומרי גלם."),
                    spark=_spark(last5(ip), last5(ip).mean())))

    nf = fred["NFCI"].dropna()
    loose = nf.iloc[-1] <= 0
    out.append(dict(name="תנאים פיננסיים (מדד שיקגו)", word="רפויים" if loose else "הדוקים", tone="good" if loose else "warn",
                    val=f'עכשיו <b>{_n(nf.iloc[-1])}</b> · ממוצע 5 שנים {_n(last5(nf).mean())}',
                    why=f"מתחת ל-0 = קל יותר מהרגיל לגייס כסף ואשראי. מעל 0 = קשה יותר. (שבועי, נכון ל-{nf.index[-1]:%d/%m/%Y})",
                    eff=("קל לגייס אשראי: תומך בצמיחה ובמניות. רפוי מדי לאורך זמן יכול להזין אינפלציה." if loose
                         else "קשה לגייס אשראי: לוחץ על חברות ממונפות וקטנות."),
                    spark=_spark(last5(nf.resample("W").last()), last5(nf).mean(), 0.0)))

    vx = fred["VIXCLS"].dropna()
    lv = live_vix()
    vnow, vwhen = (lv if lv and lv[1].normalize() >= vx.index[-1] else (vx.iloc[-1], vx.index[-1]))
    hi = vnow > 25
    out.append(dict(name="תנודתיות (VIX, \"מדד הפחד\")", word="גבוהה" if hi else "רגילה", tone="warn" if hi else "good",
                    val=f'עכשיו <b>{_n(vnow)}</b> · ממוצע 5 שנים {_n(last5(vx).mean())} · סף 25',
                    why=f"מעל 25 = השוק חושש ומצפה לתנודות חדות. (נכון ל-{vwhen:%d/%m %H:%M} שעון ניו יורק)",
                    eff=("השוק רגוע. הפתעה במאקרו יכולה להזיז יותר כשאף אחד לא מוכן לה." if not hi
                         else "השוק לחוץ: תנועות חדות לשני הכיוונים."),
                    spark=_spark(last5(vx.resample("W").last()), last5(vx).mean(), 25.0)))
    return out


def _economy_html(items: list[dict]) -> str:
    tone = {"good": ("--good", "✓ תקין"), "warn": ("--warn", "! לשים לב"), "neutral": ("--mid", "• ניטרלי")}
    h = ['<div class="eco">']
    for it in items:
        var, lab = tone[it["tone"]]
        h.append(f'<div class="ec"><div class="top"><span class="nm">{esc(it["name"])}</span>'
                 f'<span class="pill"><span class="dot" style="background:var({var})"></span>{lab}</span></div>'
                 f'<div class="word">{esc(it["word"])}</div>{it["spark"]}'
                 f'<div class="val">{it["val"]}</div><div class="why">{it["why"]}</div>'
                 f'<div class="eff"><b>מה זה אומר בדרך כלל:</b> {esc(it["eff"])}</div></div>')
    h.append('</div>')
    return "".join(h)


# ---------------------------------------------------------------- page 3 (2026-12-17): the monthly calendar
IL = "Asia/Jerusalem"
MONTH_HE = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
WEEK_HE = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]      # Israeli week, Sunday first
TOP_COMPANIES = 20
SRC_HE = {"calendar": "", "fred": "תאריך רשמי (FRED)", "fomc": "תאריך רשמי (הפד)", "projected": "תאריך משוער"}

CAL_CSS = """
main{max-width:1180px}
.strip{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px}
.sc{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;cursor:pointer;text-align:right;
 font:inherit;color:inherit;border-inline-start:5px solid var(--mid)}
.sc.high{border-inline-start-color:var(--hi)} .sc.medium{border-inline-start-color:var(--warn)}
.sc .d{font-size:12px;color:var(--ink2)} .sc .t{font-weight:700;font-size:15px;margin:2px 0} .sc .v{font-size:13px}
.mhead{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:18px}
.mhead h3{margin:0;font-size:20px}
.tog{font-size:13px;color:var(--ink2)}
.cal{display:grid;grid-template-columns:minmax(0,.5fr) repeat(5,minmax(0,1fr)) minmax(0,.5fr);gap:4px;margin-top:8px}
.cal .wd{font-size:12px;color:var(--ink2);text-align:center;padding:4px 0}
.cal .day{background:var(--card);border:1px solid var(--line);border-radius:8px;min-height:96px;padding:4px 5px;font-size:12px;overflow:hidden}
.cal .day.out{opacity:.35}
.cal .day.we{background:transparent}
.cal .day.today{outline:2px solid var(--up);outline-offset:-1px}
.cal .day.past .ev{opacity:.85}
.cal .day.closed{background:repeating-linear-gradient(135deg,var(--card),var(--card) 6px,var(--bg) 6px,var(--bg) 12px)}
.cal .num{font-weight:700;font-size:13px;display:flex;justify-content:space-between;gap:4px}
.cal .num .sub{display:none}
.cal .tag{display:block;font-size:11px;border-radius:5px;padding:0 4px;margin:2px 0;background:var(--bg);color:var(--ink2)}
.cal .tag.closed{color:var(--dn);font-weight:600}
.cal .tag.opex{color:var(--ink)}
.ev{display:block;width:100%;text-align:right;font:inherit;color:inherit;background:var(--bg);border:0;border-inline-start:4px solid var(--mid);
 border-radius:5px;padding:2px 4px;margin:3px 0;cursor:pointer;line-height:1.3}
.ev.high{border-inline-start-color:var(--hi);background:color-mix(in srgb,var(--hi) 14%,var(--card))}
.ev.medium{border-inline-start-color:var(--warn)}
.ev .tm{color:var(--ink2);font-size:11px}
.ev .cv{display:block;font-size:11px;color:var(--ink2)}
.ev .cv b{color:var(--ink)}
.ev.est{border-style:dashed;border-top:0;border-bottom:0;border-inline-end:0}
.ev .x{font-size:11px;font-weight:700}
.ev .x.w{color:var(--hi)} .ev .x.g{color:var(--good)}
.cal.hide-low .ev.low{display:none}
.er{display:inline-block;font-size:11px;background:var(--card);border:1px solid var(--line);border-radius:5px;padding:0 4px;margin:2px 2px 0 0;cursor:default}
.more{font-size:11px;color:var(--ink2)}
@media (max-width:760px){.cal{grid-template-columns:1fr}.cal .num .sub{display:inline}.cal .wd{display:none}.cal .day.out,.cal .day.empty{display:none}
 .cal .day{min-height:0}.cal .day.we:not(.has){display:none}}
dialog{max-width:860px;width:calc(100% - 24px);border:1px solid var(--line);border-radius:14px;padding:0;background:var(--bg);color:var(--ink)}
dialog::backdrop{background:rgba(0,0,0,.45)}
dialog .x-btn{position:sticky;top:0;float:left;margin:8px;font-size:20px;background:var(--card);border:1px solid var(--line);border-radius:8px;
 cursor:pointer;color:var(--ink);width:36px;height:36px}
dialog .card{margin:10px}
.hist{width:100%;border-collapse:collapse;font-size:13px}
.hist td,.hist th{padding:3px 6px;border-bottom:1px solid var(--line);text-align:right}
.hist th{color:var(--ink2);font-weight:500}
.sens td.lab{white-space:nowrap}
"""

CAL_JS = """
document.querySelectorAll('[data-g]').forEach(b=>b.addEventListener('click',()=>{
 const t=document.getElementById('g'+b.dataset.g);if(!t)return;
 const d=document.getElementById('dlg');d.querySelector('.body').innerHTML=t.innerHTML;d.showModal();}));
document.getElementById('dlg').addEventListener('click',e=>{if(e.target.id==='dlg'||e.target.classList.contains('x-btn'))e.currentTarget.close();});
document.querySelectorAll('.lowtog').forEach(c=>c.addEventListener('change',()=>{
 document.querySelectorAll('.cal').forEach(x=>x.classList.toggle('hide-low',!c.checked));
 document.querySelectorAll('.lowtog').forEach(o=>o.checked=c.checked);}));
"""


def _il(t: pd.Timestamp) -> pd.Timestamp:
    """New York wall time -> Israel wall time."""
    return t.tz_localize("America/New_York", ambiguous=False, nonexistent="shift_forward").tz_convert(IL).tz_localize(None)


def _short(series: str) -> str:
    return name_he(series).replace(", חודשי", "").replace("מדד המחירים לצרכן (CPI)", "CPI (מחירים לצרכן)")


def _gid(t: pd.Timestamp) -> str:
    return f"{t:%Y%m%d%H%M}"


def _groups(board: pd.DataFrame) -> list[pd.DataFrame]:
    return [g for _, g in board.groupby("date_et", sort=True)]


def _ev_line(g: pd.DataFrame, eff: pd.DataFrame) -> str:
    key = _key_series(g, eff)
    r = g[g.series == key].iloc[0]
    imp = _group_imp(g)
    il = _il(r.date_et)
    est = "est" if (g.date_source == "projected").all() else ""
    more = f' <span class="more">+{len(g) - 1}</span>' if len(g) > 1 else ""
    if r.released and np.isfinite(r.actual):
        z = r.surprise_z
        mark = ""
        if np.isfinite(z) and abs(z) >= ms.INLINE_Z and not key.startswith("Fed Interest Rate"):
            worse = np.sign(z) == worse_sign(key)
            mark = f' <span class="x {"w" if worse else "g"}">{"מחמיר" if worse else "טוב"}</span>'
        cv = f'יצא <b>{_n(r.actual)}</b>' + (f' · צפי {_n(r.estimate)}{mark}' if np.isfinite(r.estimate) else "")
    elif np.isfinite(r.estimate):
        cv = f'צפי <b>{_n(r.estimate)}</b> · קודם {_n(r.previous)}'
    else:
        cv = f'קודם {_n(r.previous)}' + (" · משוער" if est else "")
        if not est and r.cons_share < 0.3:
            cv += " · אין צפי"
    return (f'<button class="ev {imp} {est}" data-g="{_gid(r.date_et)}" title="{esc(name_he(key))}">'
            f'<span class="tm">{il:%H:%M}</span> {esc(_short(key))}{more}<span class="cv">{cv}</span></button>')


def _recent_results(series: str, n: int = 6) -> str:
    e = store.load_table(store.econ_table(), columns=["type", "comparison", "country", "date", "actual", "estimate"])
    e = e[e.country == "US"]
    ser = e.type.str.replace("ISM Non-Manufacturing", "ISM Services", regex=False) + np.where(
        e.comparison.notna(), " (" + e.comparison.fillna("") + ")", "")
    h = e[(ser == series) & e.actual.notna()].sort_values("date").drop_duplicates("date").tail(n)
    if h.empty:
        return ""
    rows = "".join(f'<tr><td>{pd.Timestamp(x.date):%d/%m/%Y}</td><td class="n"><b>{_n(x.actual)}</b></td>'
                   f'<td class="n">{_n(x.estimate)}</td><td class="n">{_n(x.actual - x.estimate) if np.isfinite(x.estimate) else "-"}</td></tr>'
                   for x in h[::-1].itertuples())
    return ('<details open><summary>התוצאות האחרונות</summary><table class="hist"><tr><th>תאריך</th><th>יצא</th>'
            f'<th>צפי</th><th>הפרש</th></tr>{rows}</table></details>')


def _past_reaction(series: str, summary: pd.DataFrame, eff: pd.DataFrame) -> str:
    if series not in set(summary.series):
        return ""
    sm = summary.set_index("series").loc[series]
    e = eff[(eff.series == series) & eff.clear]
    bits = [f'ביום ההודעה S&P 500 זז בממוצע <b>פי {sm.spy_abs_ratio:.1f}</b> מיום רגיל'
            + (f', ואג"ח לשנתיים פי {sm.dgs2_abs_ratio:.1f}' if np.isfinite(sm.dgs2_abs_ratio) else "") + "."]
    if len(e):
        bits.append(f'תגובה ברורה להפתעה נמדדה ב-{len(e)} נכסים (מתוך S&P 500, אג"ח לשנתיים ו-11 סקטורים), 2019 עד 2026.')
    else:
        bits.append("לא נמדדה תגובה ברורה להפתעות בהודעה הזו.")
    return '<div class="about"><b>איך השוק הגיב בעבר:</b> ' + " ".join(bits) + "</div>"


def _detail(g: pd.DataFrame, eff: pd.DataFrame, summary: pd.DataFrame, today) -> str:
    """The pop-up of one release time: what it measures, when, numbers, the
    past reaction, the sector scenarios, the latest results."""
    key = _key_series(g, eff)
    r = g[g.series == key].iloc[0]
    t, il = r.date_et, _il(r.date_et)
    imp = _group_imp(g)
    src = SRC_HE.get(str(r.date_source), "")
    head = (f'<div class="card"><div class="head"><div><p class="title">{esc(name_he(key))}</p>'
            f'<div class="when">יום {DAY_HE[t.weekday()]} {il:%d/%m/%Y}, <b>{il:%H:%M} שעון ישראל</b> '
            f'({t:%H:%M} בניו יורק)' + (f' · <b>{src}</b>' if src else "") + f'</div></div>{_pill(imp)}</div>')
    nums = [f'<div class="num"><span>הצפי</span><b>{_n(r.estimate)}</b></div>',
            f'<div class="num"><span>הנתון הקודם</span><b>{_n(r.previous)}</b></div>']
    if r.released and np.isfinite(r.actual):
        nums.insert(0, f'<div class="num"><span>יצא</span><b>{_n(r.actual)}</b></div>')
        if np.isfinite(r.surprise_z):
            nums.append(f'<div class="num"><span>הפתעה</span><b>{r.surprise_z:+.1f}</b></div>')
    body = [head, f'<div class="big" style="margin-top:12px">{"".join(nums)}</div>']
    if about(key):
        body.append(f'<div class="about"><b>מה זה מודד:</b> {esc(about(key))}</div>')
    if r.date_source == "projected":
        hit = r.date_hit if "date_hit" in r and np.isfinite(r.date_hit) else np.nan
        body.append('<p class="sub">התאריך משוער לפי הדפוס של ההודעה (למשל "יום שישי הראשון בחודש")'
                    + (f'; בעבר הכלל הזה פגע ביום המדויק ב-{hit:.0%} מהחודשים' if np.isfinite(hit) else "")
                    + '. הוא יוחלף בתאריך הרשמי כשיתפרסם.</p>')
    body.append(_past_reaction(key, summary, eff))
    if r.released:
        body.append(f'<div class="story">{esc(r.note_he)}</div>')
    elif key.startswith("Fed Interest Rate") or np.isfinite(r.estimate):
        card = _release_card(g, eff, summary, today)
        i = card.find('</div>', card.find('class="big"'))          # keep the scenarios, drop the repeated header
        body.append('<div>' + card[card.find('</div>', i + 6) + 6:] if i > 0 else card)
    else:
        why = ("במקורות החינמיים כמעט אף פעם אין צפי להודעה הזו (בעבר: ב-" + f"{r.cons_share:.0%}" + " מהפעמים)."
               if r.cons_share < 0.3 else "הצפי עוד לא פורסם. הוא מגיע בשבוע של ההודעה (ראו ההערות למטה).")
        body.append(f'<div class="story">{why} {esc(_effect_text(key, eff))}.</div>')
    if len(g) > 1:
        body.append('<details><summary>כל הנתונים שיוצאים באותה שעה (' + str(len(g)) + ')</summary><table class="rows">'
                    '<tr><th>נתון</th><th>צפי</th><th>קודם</th><th>יצא</th></tr>' + "".join(
                        f'<tr><td>{esc(x.name_he)}</td><td class="n">{_n(x.estimate)}</td><td class="n">{_n(x.previous)}</td>'
                        f'<td class="n">{_n(x.actual)}</td></tr>' for _, x in g.iterrows()) + '</table></details>')
    body.append(_recent_results(key))
    body.append('</div>')
    return f'<template id="g{_gid(t)}">{"".join(body)}</template>'


def top_earnings(start: pd.Timestamp, end: pd.Timestamp, n: int = TOP_COMPANIES) -> pd.DataFrame:
    """Next earnings dates (Yahoo) of the n largest companies in our universe."""
    if not (store.has_table("yahoo_earnings_dates") and store.has_table("valuation_latest")):
        return pd.DataFrame()
    v = store.load_table("valuation_latest", columns=["ticker", "name", "market_cap"]).dropna(subset=["market_cap"])
    v = v.sort_values("market_cap", ascending=False).head(n)
    d = store.load_table("yahoo_earnings_dates", columns=["ticker", "Earnings Date"])
    d = d[d.ticker.isin(v.ticker)].copy()
    d["utc"] = pd.to_datetime(d["Earnings Date"], utc=True)
    d["ny"] = d.utc.dt.tz_convert("America/New_York").dt.tz_localize(None)
    d = d[(d.ny >= start) & (d.ny < end)].drop_duplicates(["ticker", "ny"])
    d["il"] = d.utc.dt.tz_convert(IL).dt.tz_localize(None)
    d["when_he"] = np.where(d.ny.dt.hour < 12, "לפני הפתיחה", np.where(d.ny.dt.hour >= 16, "אחרי הסגירה", "במהלך היום"))
    return d.merge(v[["ticker", "name"]], on="ticker")


def _special_days(start: pd.Timestamp, end: pd.Timestamp) -> dict[pd.Timestamp, list[tuple[str, str]]]:
    from .econ_schedule import early_closes, market_holidays, opex_days
    out: dict[pd.Timestamp, list[tuple[str, str]]] = {}
    for y in range(start.year, end.year + 1):
        for d, nm in market_holidays(y).items():
            out.setdefault(d, []).append(("closed", f"הבורסה סגורה: {nm}"))
        for d, nm in early_closes(y).items():
            out.setdefault(d, []).append(("early", nm + " (20:00 שעון ישראל)"))
        for d in opex_days(y):
            quad = d.month in (3, 6, 9, 12)
            out.setdefault(d, []).append(("opex", "פקיעת אופציות" + (" רבעונית (גדולה)" if quad else "")))
    return out


def _month(year: int, month: int, groups_by_day: dict, earn: pd.DataFrame, special: dict,
           eff: pd.DataFrame, today: pd.Timestamp, others: dict | None = None) -> str:
    first = pd.Timestamp(year, month, 1)
    start = first - pd.Timedelta(days=(first.weekday() + 1) % 7)          # back to Sunday
    last = first + pd.offsets.MonthEnd(0)
    end = last + pd.Timedelta(days=(5 - last.weekday()) % 7)                 # on to Saturday
    # Israeli week Sunday..Saturday; in RTL the first column (Sunday) is on the right
    h = [f'<div class="mhead"><h3>{MONTH_HE[month - 1]} {year}</h3>'
         '<label class="tog"><input type="checkbox" class="lowtog" checked> להציג גם הודעות בהשפעה קטנה</label></div>',
         '<div class="cal">' + "".join(f'<div class="wd">{w}</div>' for w in
                                       ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"])]
    cells = []
    for d in pd.date_range(start, end):
        evs = groups_by_day.get(d, [])
        oth = (others or {}).get(d, [])
        er = earn[earn.ny.dt.normalize() == d] if len(earn) else earn
        sp = special.get(d, [])
        cls = ["day"]
        if d.month != month:
            cls.append("out")
        if d.weekday() >= 5:
            cls.append("we")
        if d.month != month and not (evs or sp):
            cls.append("empty")
        if d == today:
            cls.append("today")
        if d < today:
            cls.append("past")
        if any(k == "closed" for k, _ in sp) and d.weekday() < 5:
            cls.append("closed")
        if evs or len(er) or sp or oth:
            cls.append("has")
        c = [f'<div class="{" ".join(cls)}"><div class="num"><span>{d.day}</span>'
             f'<span class="sub">{WEEK_HE[(d.weekday() + 1) % 7]}{" · היום" if d == today else ""}</span></div>']
        for k, txt in sp:
            c.append(f'<span class="tag {k}">{esc(txt)}</span>')
        if d.month == month:
            items = [(g.date_et.iloc[0], _ev_line(g, eff)) for g in evs]
            items += [(og.ny.iloc[0], _other_chip(gid, og)) for gid, og in oth]
            c += [x for _, x in sorted(items, key=lambda kv: kv[0])]
            for x in er.itertuples():
                c.append(f'<span class="er" title="{esc(str(x.name))}: דוח רבעוני, {x.when_he} '
                         f'({x.il:%H:%M} שעון ישראל)">📊 {esc(x.ticker)} · {x.when_he}</span>')
        c.append('</div>')
        cells.append("".join(c))
    h.append("".join(cells) + "</div>")
    return "".join(h)


OTHER_ICON = {"speech": "🎤", "testimony": "🏛️", "minutes": "📝", "beige": "📘", "auction": "💵"}


def _other_groups(oth: pd.DataFrame) -> dict[pd.Timestamp, list[tuple[str, pd.DataFrame]]]:
    """Per Israel day: chips of speeches / testimony / minutes / auctions.
    The Fed chair gets its own chip; the other speakers of a day share one,
    and so do the auctions of a day (minimal at first sight)."""
    out: dict[pd.Timestamp, list[tuple[str, pd.DataFrame]]] = {}
    if oth is None or oth.empty:
        return out
    o = oth.copy()
    o["il"] = [_il(t) for t in o.ny]
    o["day"] = o.il.dt.normalize()
    o["grp"] = np.where(o.kind.isin(["speech", "testimony"]) & o.role.ne("chair"), "fed_talk",
                        np.where(o.kind.isin(["speech", "testimony"]), "chair_" + o.index.astype(str), o.kind))
    for (day, grp), g in o.groupby(["day", "grp"], sort=False):
        out.setdefault(day, []).append((f"o{day:%Y%m%d}{grp}", g.sort_values("il")))
    for day in out:
        out[day].sort(key=lambda x: x[1].il.iloc[0])
    return out


def _other_chip(gid: str, g: pd.DataFrame) -> str:
    from .econ_others import label_he
    r = g.iloc[0]
    imp = "medium" if (g.importance == "medium").any() else "low"
    est = "est" if (g.src == "projected").all() else ""
    if r.kind in ("speech", "testimony") and r.role != "chair":
        txt = "נאומי פד" if len(g) > 1 else label_he(r).split(":")[0] + ": " + r.who.split()[-1]
        more = f' <span class="more">({len(g)})</span>' if len(g) > 1 else ""
    elif r.kind == "auction":
        txt = "מכרז " + ", ".join(re.match(r"(\d+)", t).group(1) for t in g.tenor) + " שנים"
        more = ""
    else:
        txt, more = label_he(r), ""
    sub = " · משוער" if est else ""
    return (f'<button class="ev {imp} {est}" data-g="{gid}"><span class="tm">{r.il:%H:%M}</span> '
            f'{OTHER_ICON.get(r.kind, "")} {esc(txt)}{more}<span class="cv">{sub.strip(" ·")}</span></button>')


def _other_detail(gid: str, g: pd.DataFrame) -> str:
    from .econ_others import ABOUT_HE, EFFECT_HE, label_he
    r0 = g.iloc[0]
    h = [f'<div class="card"><p class="title">{OTHER_ICON.get(r0.kind, "")} '
         f'{esc("נאומים של אנשי הפד" if len(g) > 1 and r0.kind in ("speech", "testimony") else label_he(r0))}</p>'
         f'<div class="about">{esc(ABOUT_HE[r0.kind])}</div><table class="hist"><tr><th>שעה (ישראל)</th><th>מה</th><th>פרטים</th></tr>']
    for r in g.itertuples():
        det = []
        if r.kind == "auction":
            if np.isfinite(r.actual):
                det.append(f'תשואה במכרז <b>{_n(r.actual, "%")}</b> (הקודם {_n(r.previous, "%")})')
            elif np.isfinite(r.previous):
                det.append(f'במכרז הקודם: {_n(r.previous, "%")}')
        if r.topic:
            det.append(esc(r.topic))
        if r.where:
            det.append(f'<span class="sub">{esc(r.where)}</span>')
        if r.src == "projected":
            det.append('<span class="sub">תאריך משוער' + (f' (פגע בעבר ב-{r.date_hit:.0%})' if np.isfinite(r.date_hit) else "")
                       + '</span>')
        h.append(f'<tr><td class="n">{r.il:%d/%m %H:%M}</td><td>{esc(label_he(r))}</td><td>{"<br>".join(det)}</td></tr>')
    eff = EFFECT_HE["chair"] if (g.role == "chair").any() else EFFECT_HE["auction" if r0.kind == "auction" else "other"]
    h.append(f'</table><div class="about"><b>איך השוק הגיב בעבר:</b> {esc(eff)}</div></div>')
    return f'<template id="g{gid}">{"".join(h)}</template>'


def _week_strip(board: pd.DataFrame, eff: pd.DataFrame, today: pd.Timestamp) -> str:
    nxt = board[~board.released & (board.date_et >= today) & (board.date_et < today + pd.Timedelta(days=8))]
    order = {"high": 0, "medium": 1, "low": 2}
    gs = sorted(_groups(nxt), key=lambda g: (order[_group_imp(g)], -_max_t(g, eff), g.date_et.iloc[0]))[:5]
    gs = sorted(gs, key=lambda g: g.date_et.iloc[0])
    if not gs:
        return '<div class="card">אין הודעות חשובות בשבוע הקרוב.</div>'
    h = ['<div class="strip">']
    for g in gs:
        key = _key_series(g, eff)
        r = g[g.series == key].iloc[0]
        il = _il(r.date_et)
        rel = {0: "היום", 1: "מחר"}.get((r.date_et.normalize() - today).days, f"יום {DAY_HE[il.weekday()]}")
        v = (f'צפי <b>{_n(r.estimate)}</b> · קודם {_n(r.previous)}' if np.isfinite(r.estimate) else
             f'קודם {_n(r.previous)} · ' + ("אין צפי במקורות החינמיים" if r.cons_share < 0.3 else "הצפי עוד לא פורסם"))
        h.append(f'<button class="sc {_group_imp(g)}" data-g="{_gid(r.date_et)}"><div class="d">{rel} {il:%d/%m}, '
                 f'{il:%H:%M} שעון ישראל</div><div class="t">{esc(name_he(key))}</div><div class="v">{v}</div></button>')
    h.append('</div>')
    return "".join(h)


def _max_t(g: pd.DataFrame, eff: pd.DataFrame) -> float:
    e = eff[eff.clear & eff.series.isin(g.series) & eff.asset.isin(["SPY", "DGS2"])]
    return float(e.t_z.abs().max()) if len(e) else 0.0


def _sector_month(board: pd.DataFrame, eff: pd.DataFrame, today: pd.Timestamp) -> str:
    """Per sector: the move of each important release of the coming 30 days,
    when it comes out WORSE than consensus by one usual surprise."""
    nxt = board[~board.released & (board.date_et >= today) & (board.date_et < today + pd.Timedelta(days=31))
                & board.importance.isin(["high", "medium"])]
    cols = []
    for g in _groups(nxt):
        key = _key_series(g, eff)
        if key.startswith("Fed Interest Rate") or key in [c[0] for c in cols]:
            continue
        m = moves(key, eff, worse_sign(key))
        if m["sectors"]:
            cols.append((key, _il(g.date_et.iloc[0]), m, _group_imp(g), _max_t(g, eff)))
    if not cols:
        return '<div class="card">אין בחודש הקרוב הודעות עם תגובה ברורה של הסקטורים.</div>'
    # the 8 most important (importance, then the strength of the past reaction), shown by date
    rank = {"high": 0, "medium": 1, "low": 2}
    cols = sorted(sorted(cols, key=lambda c: (rank[c[3]], -c[4]))[:8], key=lambda c: c[1])
    cols = [c[:3] for c in cols]
    vmax = max([abs(v) for _, _, m in cols for v in m["sectors"].values()] + [0.1])
    h = ['<div class="card" style="overflow-x:auto"><table class="heat sens"><tr><th></th>' + "".join(
        f'<th>{esc(_short(k))}<small>{t:%d/%m}</small></th>' for k, t, _ in cols) + '<th>סך הרגישות</th></tr>']
    tot = {s: sum(abs(m["sectors"].get(s, 0.0)) for _, _, m in cols) for s in ms.SECTORS}
    for s in sorted(ms.SECTORS, key=lambda x: -tot[x]):
        h.append(f'<tr><td class="lab">{ms.SECTOR_HE[s]}</td>' + "".join(
            _cell(m["sectors"].get(s, np.nan), vmax, "pct") for _, _, m in cols)
            + f'<td class="n"><b>{tot[s]:.2f}%</b></td></tr>')
    h.append('</table><p class="sub" style="margin:8px 0 0">כל תא = התנועה הממוצעת של הסקטור בעבר (2019 עד 2026, כולל השוק כולו) '
             'כשההודעה יצאה <b>מחמירה</b> בהפתעה בגודל רגיל (יותר אינפלציה, או פחות משרות ופעילות). '
             'מחמירה בכיוון ההפוך = בערך התנועה ההפוכה. "סך הרגישות" = כמה הסקטור חשוף להודעות החודש. ריק = בלי תגובה ברורה.</p></div>')
    return "".join(h)


def render_page(board: pd.DataFrame, scores: pd.DataFrame, today: pd.Timestamp,
                eff: pd.DataFrame | None = None) -> str:
    if eff is None:
        eff = store.load_table("macro_effects")
    summary = store.load_table("macro_event_summary")
    last_px = ms._prices()["SPY"].dropna().index.max()
    now_il = pd.Timestamp.now(tz=IL).tz_localize(None)
    m1 = today.replace(day=1)
    m2 = m1 + pd.DateOffset(months=1)
    end = m1 + pd.DateOffset(months=2)
    groups = _groups(board)
    by_day: dict[pd.Timestamp, list] = {}
    for g in groups:
        by_day.setdefault(_il(g.date_et.iloc[0]).normalize(), []).append(g)
    earn = top_earnings(m1, end)
    special = _special_days(m1, end)
    try:
        from .econ_others import events as other_events
        oth = other_events(m1 - pd.Timedelta(days=7), end, today)
    except Exception as e:   # noqa: BLE001
        log.warning("speeches / auctions: %s", e)
        oth = pd.DataFrame()
    others = _other_groups(oth)

    out = [f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>מאקרו: לוח ההודעות</title>'
           f'<style>{CSS}{CAL_CSS}</style></head><body><main>',
           f'<h1>מאקרו: לוח ההודעות הכלכליות</h1>'
           f'<p class="lead">ארה"ב. עודכן {now_il:%d/%m/%Y %H:%M} שעון ישראל. כל השעות בעמוד: <b>שעון ישראל</b>. '
           'מידע בלבד, לא המלצת השקעה.</p>'
           '<div class="legend"><span><i style="background:var(--hi)"></i>חשובה מאוד</span>'
           '<span><i style="background:var(--warn)"></i>חשובה</span>'
           '<span><i style="background:var(--mid);border:1px solid var(--line)"></i>השפעה קטנה</span>'
           '<span>מסגרת מקווקוות = תאריך משוער</span><span>📊 = דוח של חברה ענקית</span>'
           '<span>🎤 נאום · 🏛️ עדות · 📝 פרוטוקול · 💵 מכרז אג"ח</span>'
           '<span>לחיצה על הודעה = כל הפרטים</span></div>']

    out.append('<h2>השבוע הקרוב: ההודעות החשובות</h2>')
    out.append(_week_strip(board, eff, today))

    out.append('<h2>הלוח החודשי</h2><p class="lead">בכל יום: ההודעות (שעה, שם, צפי וקודם; אחרי הפרסום: מה יצא, '
               'ואם זה "מחמיר" או "טוב" מהצפי), ימים מיוחדים בבורסה, ודוחות של '
               f'{TOP_COMPANIES} החברות הגדולות.</p>')
    out.append(_month(m1.year, m1.month, by_day, earn, special, eff, today, others))
    out.append(_month(m2.year, m2.month, by_day, earn, special, eff, today, others))

    out.append('<h2>רגישות לפי ענף: ההודעות של החודש הקרוב</h2>')
    out.append(_sector_month(board, eff, today))

    done = board[board.released & (board.importance != "low") & (board.date_et >= today - pd.Timedelta(days=7))]
    out.append('<h2>מה יצא בשבוע האחרון</h2>')
    if len(done):
        out.append('<div class="card">')
        for _, g in sorted(done.groupby("date_et"), key=lambda kv: kv[0], reverse=True):
            out.append(_result_row(g, eff))
        out.append('</div>')
        if done.spy_move.isna().any():
            out.append(f'<p class="sub">תנועת השוק בפועל מוצגת רק עד {last_px:%d/%m} (המחירים מתעדכנים בריצה היומית).</p>')
    else:
        out.append('<div class="card">לא יצאו הודעות חשובות בשבוע האחרון.</div>')

    out.append('<h2>מצב הכלכלה היום</h2><p class="lead">לכל מדד: המילה, המספרים מאחוריה, התאריך, גרף של 5 שנים '
               '(קו אפור מקווקו = הממוצע, קו כתום = הסף או היעד), ומה זה אומר בדרך כלל.</p>')
    try:
        out.append(_economy_html(economy(ms._fred())))
    except Exception as e:   # noqa: BLE001
        log.warning("economy: %s", e)
        out.append('<div class="card">אין נתוני FRED.</div>')

    sec = scores.drop_duplicates("sector_etf").dropna(subset=["sector_etf"]).sort_values(
        "macro_event_risk_pct", ascending=False)
    t = ['<details><summary>טבלה: רגישות כל סקטור להודעות של השבועיים הקרובים (ציון המאקרו של המניות)</summary><table class="rows">'
         '<tr><th>סקטור</th><th>רגישות</th><th>ההודעה החשובה לסקטור</th><th>אם תצא מעל הצפי</th>'
         '<th>השפעה צפויה מהשבוע האחרון</th></tr>']
    for _, r in sec.iterrows():
        t.append(f'<tr><td>{ms.SECTOR_HE.get(r.sector_etf, r.sector_etf)}</td><td class="n">{r.macro_event_risk_pct:.2f}%</td>'
                 f'<td>{esc(name_he(r.macro_key_event)) if isinstance(r.macro_key_event, str) else "-"}</td>'
                 f'<td class="n">{_n(r.macro_key_if_above_pct, "%")}</td>'
                 f'<td class="n">{_n(r.macro_recent_effect_pct, "%")}</td></tr>')
    t.append('</table><p class="sub">כל מניה מקבלת את הנתונים של הסקטור שלה (מידע בלבד).</p></details>')
    out.append("".join(t))
    n_proj = int((board.date_source == "projected").sum())
    out.append('<details><summary>הערות כנות (מה חשוב לדעת)</summary><ul>'
               '<li>השוק מתמחר את הצפי לפני ההודעה. ההפתעה נכנסת למחיר ביום ההודעה עצמו, ואחר כך בדרך כלל לא ממשיכה.</li>'
               '<li>"הפתעה רגילה" = הגודל הרגיל של ההפרש בין הנתון לצפי באותה הודעה. החשיבות (הצבע) נקבעה לפי הבדיקה על העבר.</li>'
               '<li>הצפי הוא סקר של כלכלנים (Nasdaq, Forex Factory). <b>הוא נאסף רק בשבוע שלפני ההודעה</b>, ולכן אין צפי לשבועות רחוקים בשום מקור. '
               'Forex Factory מפרסם ביום ראשון את הצפי לכל השבוע, ו-Nasdaq מוסיף צפי כמה ימים לפני כל הודעה; הריצה היומית מעדכנת. '
               'לחלק מההודעות (מדדי הפד האזוריים, נתונים שנתיים) כמעט אף פעם אין צפי במקורות החינמיים. '
               'הצפי לממוצע 4 השבועות של תביעות האבטלה מחושב מהצפי לתביעות ו-3 השבועות האחרונים. אין צפי "רשמי".</li>'
               '<li>נאומים, עדויות ופרוטוקול: מלוח הפד (חברי המועצה, כשבוע קדימה) ומ-Nasdaq (נשיאי הסניפים, כמה ימים קדימה). '
               'בבדיקה על העבר רק נאום או עדות של יו"ר הפד הזיזו את השוק יותר מיום רגיל. מכרזי אג"ח (בלי שטרות קצרים): מ-Nasdaq, '
               'ומעבר לשבועיים משוערים.</li>'
               '<li>מקורות התאריכים: לוחות Nasdaq ו-Yahoo (כשבועיים-שלושה קדימה), הלוח הרשמי ב-FRED (רק עד סוף השנה הנוכחית), '
               'ולוח הפגישות של הפד. מה שעוד חסר מסומן <b>משוער</b>, לפי הדפוס של השנה האחרונה'
               + (f' (כרגע {n_proj} הודעות)' if n_proj else "") + '. ISM ושאר הסקרים הפרטיים אינם ב-FRED.</li>'
               '<li>תאריכי הדוחות של החברות מ-Yahoo; לפעמים הם משוערים עד שהחברה מודיעה.</li>'
               '<li>פקיעת אופציות = יום שישי השלישי בחודש (ביום חג: יום חמישי לפניו). ימי חג וסגירה מוקדמת לפי הכללים הקבועים של NYSE.</li>'
               '<li>הרגישות היא של הסקטור. כל מניה יכולה להגיב אחרת. העמוד הוא מידע בלבד: הבדיקות על העבר לא מצאו יתרון למסחר לפיו.</li>'
               f'<li>מחירי השוק עד {last_px:%d/%m/%Y}.</li></ul></details>')
    out += [_detail(g, eff, summary, today) for g in groups]
    out += [_other_detail(gid, og) for day in others.values() for gid, og in day]
    out.append('<dialog id="dlg"><button class="x-btn" aria-label="סגירה">×</button><div class="body"></div></dialog>')
    out.append(f'<script>{CAL_JS}</script></main></body></html>')
    return "".join(out)
