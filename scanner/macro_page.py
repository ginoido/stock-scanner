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

import numpy as np
import pandas as pd

from . import macro_study as ms
from . import store
from .macro_board import _fmt, _n, name_he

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
    if not store.has_table("eodhd_econ_events"):
        return None
    e = store.load_table("eodhd_econ_events", columns=["country", "type", "comparison", "date", "period", "actual"])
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


# ---------------------------------------------------------------- page
def render_page(board: pd.DataFrame, scores: pd.DataFrame, today: pd.Timestamp,
                eff: pd.DataFrame | None = None) -> str:
    if eff is None:
        eff = store.load_table("macro_effects")
    summary = store.load_table("macro_event_summary")
    last_px = ms._prices()["SPY"].dropna().index.max()
    out = [f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>מאקרו</title>'
           f'<style>{CSS}</style></head><body><main>',
           f'<h1>מאקרו: ההודעות הכלכליות ואיך הן מזיזות את השוק</h1>'
           f'<p class="lead">ארה"ב. עודכן {today:%d/%m/%Y}. מידע בלבד, לא המלצת השקעה.</p>'
           '<div class="legend"><span><i style="background:var(--up)"></i>▲ עולה</span>'
           '<span><i style="background:var(--dn)"></i>▼ יורד</span>'
           '<span>צבע חזק יותר = תנועה גדולה יותר</span>'
           '<span><i style="background:var(--hi)"></i>מחמיר = חדשות רעות לכלכלה (יותר אינפלציה או פחות צמיחה)</span></div>']

    nxt = board[~board.released & (board.date_et >= today)]
    groups = [g for _, g in nxt.groupby("date_et", sort=True)]
    big = [g for g in groups if _group_imp(g) != "low"]
    out.append('<h2>1. ההודעות הקרובות (שבועיים)</h2>'
               '<p class="lead">בשורות האפורות השוק כמעט לא הגיב בעבר. לחיצה על שם פותחת את הפירוט למטה.</p>')
    out.append(_timeline(groups, eff, today) if groups else '<div class="card">אין הודעות בשבועיים הקרובים.</div>')

    out.append('<h2>2. מה יקרה לכל סקטור: כמו הצפי, מחמיר או טוב מהצפי</h2>')
    for g in big:
        out.append(_release_card(g, eff, summary, today))
    if not big:
        out.append('<div class="card">אין הודעות חשובות בשבועיים הקרובים.</div>')

    done = board[board.released & (board.importance != "low")]
    out.append('<h2>3. מה יצא בשבוע האחרון</h2>')
    if len(done):
        out.append('<div class="card">')
        for _, g in sorted(done.groupby("date_et"), key=lambda kv: kv[0], reverse=True):
            out.append(_result_row(g, eff))
        out.append('</div>')
        if done.spy_move.isna().any():
            out.append(f'<p class="sub">תנועת השוק בפועל מוצגת רק עד {last_px:%d/%m} (המחירים מתעדכנים בריצה היומית).</p>')
    else:
        out.append('<div class="card">לא יצאו הודעות חשובות בשבוע האחרון.</div>')

    out.append('<h2>4. מצב הכלכלה היום</h2><p class="lead">לכל מדד: המילה, המספרים מאחוריה, גרף של 5 שנים '
               '(קו אפור מקווקו = הממוצע, קו כתום = הסף או היעד), ומה זה אומר בדרך כלל.</p>')
    try:
        out.append(_economy_html(economy(ms._fred())))
    except Exception as e:   # noqa: BLE001
        log.warning("economy: %s", e)
        out.append('<div class="card">אין נתוני FRED.</div>')
    out.append('<p class="sub">הערה כנה: "מה זה אומר בדרך כלל" הוא ההסבר המקובל בכלכלה. בבדיקה שלנו על העבר '
               '(מ-1999) מצב הכלכלה לא ניבא באופן יציב איזה סקטור יצליח יותר, ולכן זה מידע בלבד.</p>')

    sec = scores.drop_duplicates("sector_etf").dropna(subset=["sector_etf"]).sort_values(
        "macro_event_risk_pct", ascending=False)
    t = ['<details><summary>טבלה מלאה: רגישות כל סקטור לכל ההודעות הקרובות</summary><table class="rows">'
         '<tr><th>סקטור</th><th>רגישות</th><th>ההודעה החשובה לסקטור</th><th>אם תצא מעל הצפי</th>'
         '<th>השפעה צפויה מהשבוע האחרון</th></tr>']
    for _, r in sec.iterrows():
        t.append(f'<tr><td>{ms.SECTOR_HE.get(r.sector_etf, r.sector_etf)}</td><td class="n">{r.macro_event_risk_pct:.2f}%</td>'
                 f'<td>{esc(name_he(r.macro_key_event)) if isinstance(r.macro_key_event, str) else "-"}</td>'
                 f'<td class="n">{_n(r.macro_key_if_above_pct, "%")}</td>'
                 f'<td class="n">{_n(r.macro_recent_effect_pct, "%")}</td></tr>')
    t.append('</table><p class="sub">רגישות = סכום התנועות הצפויות של הסקטור (בערך מוחלט), אם כל הודעה תפתיע בגודל רגיל. '
             'כל מניה מקבלת את הנתונים של הסקטור שלה.</p></details>')
    out.append("".join(t))
    out.append('<details><summary>הערות כנות (מה חשוב לדעת)</summary><ul>'
               '<li>השוק מתמחר את הצפי לפני ההודעה. ההפתעה נכנסת למחיר ביום ההודעה עצמו, ואחר כך בדרך כלל לא ממשיכה.</li>'
               '<li>"הפתעה רגילה" = הגודל הרגיל של ההפרש בין הנתון לצפי באותה הודעה.</li>'
               '<li>יש צפי רק מ-2019: כ-90 הודעות לכל סוג חודשי. תגובות חלשות קשה להבחין מרעש.</li>'
               '<li>הודעות של אותו בוקר (למשל אינפלציה חודשית ושנתית) חולקות את אותה תגובה. הטבלה מוצגת לפי הנתון שהשוק הגיב אליו הכי חזק.</li>'
               '<li>מניות הגיבו לאינפלציה חזק ב-2019 עד 2022, וחלש מאז. אג"ח הגיבו באופן יציב.</li>'
               '<li>הרגישות היא של הסקטור. כל מניה יכולה להגיב אחרת.</li>'
               '<li>דירוג המאקרו הוא מידע בלבד, כי בבדיקה על העבר לא נמצא לו יתרון.</li>'
               f'<li>מוצגות רק הודעות שמופיעות ביומן של EODHD (למשל החלטת הפד של דצמבר עוד לא שם). מחירי השוק עד {last_px:%d/%m/%Y}.</li></ul></details>')
    out.append('</main></body></html>')
    return "".join(out)
