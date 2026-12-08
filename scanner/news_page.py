"""Stage 5b: the page "hot sectors and why" `data/site/news_he.html`
(Hebrew, right to left, in the macro page's style).

1. sectors ranked by how unusual this week's news is for them, with the
   reasons: rising themes, the stocks in the news, official documents;
2. rising themes (title words spread over many stocks and sites);
3. per sector, the stocks with the most unusual news this week;
4. official US documents of the last 14 days;
5. the control result (backtest) and honest notes.
"""
from __future__ import annotations

import html
import json

import numpy as np
import pandas as pd

from . import macro_study as ms
from . import store
from .macro_board import SECTOR_ETF
from .macro_page import CSS

esc = html.escape
SEC_HE = {k: ms.SECTOR_HE[v] for k, v in SECTOR_ETF.items()}

EXTRA_CSS = """
.sec{display:grid;grid-template-columns:30px 130px 1fr;gap:6px 12px;align-items:start;padding:12px 0;border-bottom:1px solid var(--line)}
.sec:last-child{border-bottom:0}
.sec .rk{font-size:20px;font-weight:700;color:var(--ink2);text-align:center}
.sec .nm{font-weight:700;font-size:16px}
.bar{height:14px;border-radius:4px;background:var(--mid);position:relative;margin:4px 0}
.bar i{position:absolute;top:0;bottom:0;border-radius:4px}
.sec .facts{font-size:13px;color:var(--ink2)}
.sec .why{font-size:14px;margin-top:4px}
.chip{display:inline-block;font-size:12px;border:1px solid var(--line);border-radius:999px;padding:0 8px;margin:2px 0 2px 4px;white-space:nowrap}
.th{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px}
.th .ec .word{font-size:18px}
.st td a{color:inherit}
.scroll{overflow-x:auto}
@media (max-width:640px){.sec{grid-template-columns:24px 1fr}.sec .body{grid-column:1/-1}}
"""


def _x(v: float) -> str:
    """log ratio -> 'פי 2.3' / '40% פחות'"""
    r = float(np.exp(v))
    if r >= 10:
        return "יותר מפי 10 מהרגיל"
    if r >= 1.15:
        return f"פי <bdi dir=\"ltr\">{r:.1f}</bdi> מהרגיל"
    if r <= 0.87:
        return f"<bdi dir=\"ltr\">{(1 - r) * 100:.0f}%</bdi> פחות מהרגיל"
    return "כרגיל"


def _tone(t: float) -> str:
    if t != t:
        return "-"
    # EODHD polarity: -1 .. +1; most articles are mildly positive
    return "חיובי" if t >= 0.75 else ("שלילי" if t < 0.3 else "מעורב")


def _sector_rows(heat: pd.DataFrame, th: pd.DataFrame, sc: pd.DataFrame, off: pd.DataFrame) -> str:
    h = heat.sort_values("heat", ascending=False).reset_index(drop=True)
    vmax = max(float(h["heat"].abs().max()), 0.5)
    out = ['<div class="card">']
    for i, r in h.iterrows():
        w = abs(r.heat) / vmax * 50
        color = "var(--up)" if r.heat > 0 else "var(--dn)"
        pos = f"right:50%;width:{w:.1f}%" if r.heat > 0 else f"left:50%;width:{w:.1f}%"
        # the reasons: themes touching the sector, stocks in the news, official documents
        why = []
        tt = th[th["sectors"].fillna("").str.split(", ").str[0] == r.sector].head(3) if len(th) else th
        if len(tt):
            why.append("נושאים עולים: " + "".join(f'<span class="chip">{esc(t)}</span>' for t in tt["theme"]))
        st = sc[(sc["sector"] == r.sector) & (sc["articles_7d"] >= 3)].sort_values("news_rise", ascending=False).head(4)
        if len(st):
            why.append("מניות בחדשות: " + "".join(
                f'<span class="chip">{esc(t)} ({_x(v)})</span>' for t, v in zip(st["ticker"], st["news_rise"])))
        o = off[off["sector"] == r.sector] if len(off) else off
        if len(o):
            why.append(f'מסמכים רשמיים: {len(o)} (פירוט בסעיף 4)')
        out.append(
            f'<div class="sec"><div class="rk">{i + 1}</div><div class="nm">{SEC_HE[r.sector]}'
            f'<div class="sub">{_x(r.heat)}</div></div><div class="body">'
            f'<div class="bar"><i style="{pos};background:{color}"></i>'
            f'<i style="left:50%;width:1px;background:var(--ink2)"></i></div>'
            f'<div class="facts">{int(r.articles_7d)} כתבות השבוע · '
            f'<bdi dir="ltr">{r.breadth * 100:.0f}%</bdi> מהמניות בסקטור הופיעו בחדשות · טון {_tone(r.tone_7d)}</div>'
            f'<div class="why">{"<br>".join(why) or "אין סיבה בולטת."}</div></div></div>')
    out.append('</div>')
    return "".join(out)


def _gd(r) -> str:
    v = getattr(r, "gdelt_rise", np.nan)
    if v != v or v is None:
        return ""
    ok = bool(getattr(r, "confirmed", False))
    return (f'<div class="why">{"✔ מאושר" if ok else "✖ לא מאושר"} ברשת הרחבה (GDELT): {_x(v)}, '
            f'ב-{int(r.gdelt_sites)} אתרים</div>')


def _themes(th: pd.DataFrame) -> str:
    if not len(th):
        return '<div class="card">אין נושא שעלה במיוחד השבוע.</div>'
    out = ['<div class="th">']
    for r in th.head(12).itertuples():
        secs = ", ".join(SEC_HE.get(s, s) for s in str(r.sectors).split(", ") if s in SEC_HE)
        out.append(
            f'<div class="ec"><div class="top"><span class="word">{esc(r.theme)}</span>'
            f'<span class="pill">{_x(r.rise)}</span></div>'
            f'<div class="val">{int(r.count_7d)} כתבות, על {int(r.stocks_7d)} מניות, מ-{int(r.domains_7d)} אתרים</div>'
            f'{_gd(r)}'
            f'<div class="why">סקטורים: {esc(secs or "-")} · מניות: {esc(str(r.tickers))}</div>'
            f'<div class="eff">דוגמה: <a href="{esc(str(r.example_link))}" target="_blank" rel="noopener">'
            f'{esc(str(r.example))}</a></div></div>')
    out.append('</div>')
    return "".join(out)


def _stocks(sc: pd.DataFrame) -> str:
    out = ['<div class="card scroll"><table class="rows st"><tr><th>סקטור</th><th>מניה</th><th>כתבות השבוע</th>'
           '<th>לעומת הרגיל</th><th>ציטוט של בכיר?</th><th>טון</th><th>ציון בסקטור</th></tr>']
    for sec in SECTOR_ETF:
        s = sc[(sc["sector"] == sec) & (sc["articles_7d"] >= 3)].sort_values("news_rise", ascending=False).head(3)
        for j, r in enumerate(s.itertuples()):
            out.append(f'<tr><td>{SEC_HE[sec] if j == 0 else ""}</td><td><b>{esc(r.ticker)}</b></td>'
                       f'<td class="n">{int(r.articles_7d)}</td><td>{_x(r.news_rise)}</td>'
                       f'<td>{"כן, " + str(int(r.senior_7d)) if r.senior_7d else "-"}</td><td>{_tone(r.tone_7d)}</td>'
                       f'<td class="n">{r.news_score:.0f}</td></tr>')
    out.append('</table><p class="sub">ציון בסקטור = 0 עד 100: עד כמה כמות החדשות על המניה השבוע חריגה לעומת הרגיל שלה, '
               'ביחס לשאר המניות בסקטור. רק מניות עם 3 כתבות ומעלה. "ציטוט של בכיר" = סינון חינמי לפי מילים, '
               'עוד לא קריאה של Claude.</p></div>')
    return "".join(out)


def _official(off: pd.DataFrame) -> str:
    if not len(off):
        return '<div class="card">אין מסמכים רשמיים רלוונטיים ב-14 הימים האחרונים.</div>'
    g = off.groupby(["title", "published", "doc_type"])["sector"].apply(list).reset_index()
    g = g.sort_values("published", ascending=False)
    out = ['<div class="card"><table class="rows">']
    for r in g.itertuples():
        kind = {"Executive Order": "צו נשיאותי", "Proclamation": "הכרזה נשיאותית",
                "Memorandum": "מזכר נשיאותי", "Determination": "החלטה נשיאותית"}.get(str(r.doc_type), "תקנה משמעותית")
        out.append(f'<tr><td class="n">{pd.Timestamp(r.published):%d/%m}</td><td>{kind}</td><td>{esc(r.title)}</td>'
                   f'<td>{"".join(f"<span class=chip>{SEC_HE.get(s, s)}</span>" for s in r.sector)}</td></tr>')
    out.append('</table><p class="sub">הקישור בין מסמך לסקטור לפי מילות מפתח בכותרת ובתקציר. זה קירוב: '
               'מסמך יכול להיות משויך לסקטור לא נכון.</p></div>')
    return "".join(out)


def _contract_news(asof: pd.Timestamp) -> str:
    if not store.has_table("news_contract_news"):
        return ""
    c = store.load_table("news_contract_news")
    c = c[(c["date"] > asof - pd.Timedelta(days=30)) & (c["date"] <= asof + pd.Timedelta(days=1))]
    c = c.sort_values("date", ascending=False).head(15)
    if not len(c):
        return '<div class="card">לא דווחו חוזים בחדשות ב-30 הימים האחרונים.</div>'
    out = ['<div class="card scroll"><table class="rows"><tr><th>תאריך</th><th>מניה</th><th>סכום</th>'
           '<th>מההכנסות השנתיות</th><th>הכותרת</th></tr>']
    for r in c.itertuples():
        size = f'<bdi dir="ltr">{r.size_vs_revenue * 100:.1f}%</bdi>' if r.size_vs_revenue == r.size_vs_revenue else "-"
        out.append(f'<tr><td class="n">{r.date:%d/%m}</td><td><b>{esc(str(r.ticker))}</b></td>'
                   f'<td class="n"><bdi dir="ltr">${r.amount / 1e6:,.0f}M</bdi></td><td class="n">{size}</td>'
                   f'<td>{esc(str(r.title))}</td></tr>')
    out.append('</table></div>')
    return "".join(out)


def _contracts(asof: pd.Timestamp) -> str:
    if not store.has_table("news_contracts_matched"):
        return '<div class="card">אין נתוני חוזים.</div>'
    c = store.load_table("news_contracts_matched")
    c = c[c["code"].notna() & (c["start_date"] > asof - pd.Timedelta(days=150)) & (c["start_date"] <= asof)]
    c = c[c["size_vs_revenue"] >= 0.01].sort_values("size_vs_revenue", ascending=False).head(15)
    if not len(c):
        return '<div class="card">אין חוזים גדולים (1% מההכנסות ומעלה) בחודשים האחרונים.</div>'
    out = ['<div class="card scroll"><table class="rows"><tr><th>תאריך</th><th>מניה</th><th>מקבל החוזה</th>'
           '<th>סכום</th><th>מההכנסות השנתיות</th><th>על מה</th></tr>']
    for r in c.itertuples():
        out.append(f'<tr><td class="n">{r.start_date:%d/%m/%y}</td><td><b>{esc(str(r.code))}</b></td>'
                   f'<td>{esc(str(r.recipient_name))}</td><td class="n"><bdi dir="ltr">${r.award_amount / 1e6:,.0f}M</bdi></td>'
                   f'<td class="n"><bdi dir="ltr">{r.size_vs_revenue * 100:.1f}%</bdi></td>'
                   f'<td class="sub">{esc(str(r.description)[:90].capitalize())}</td></tr>')
    out.append('</table></div>')
    return "".join(out)


def _contracts_study() -> str:
    extra = ""
    try:
        n = json.loads(store.raw_path("news", "contract_news_study.json").read_text()).get(">5%", {})
        extra = (f'<li><b>חוזה גדול שדווח בחדשות (מעל 5% מההכנסות, {n.get("n", 0)} מקרים מ-2021):</b> המניה קפצה '
                 f'ביום הפרסום ב-<bdi dir="ltr">{n.get("ex2", 0):+.2f}%</bdi> יותר מהשוק. אבל מי שקנה אחרי הפרסום: '
                 f'יום אחרי <bdi dir="ltr">{n.get("post1", 0):+.2f}%</bdi> '
                 f'<bdi dir="ltr">(t={n.get("t_post1", 0):.1f})</bdi>, חודש אחרי '
                 f'<bdi dir="ltr">{n.get("post20", 0):+.2f}%</bdi>. המחיר מגיב מיד, אין יתרון אחרי הפרסום.</li>')
    except (FileNotFoundError, OSError):
        pass
    try:
        r = json.loads(store.raw_path("news", "contracts_study.json").read_text())
    except (FileNotFoundError, OSError):
        return ""
    big = r.get(">5%", {})
    small = r.get("<0.5%", {})
    return (f'<li><b>חוזה גדול של משרד ההגנה (מעל 5% מההכנסות, {big.get("n", 0)} מקרים מ-2015):</b> המניה עלתה יותר מהשוק '
            f'ביום שאחרי ב-<bdi dir="ltr">{big.get("ex1", 0):+.2f}%</bdi> <bdi dir="ltr">(t={big.get("t_ex1", 0):.1f})</bdi> '
            f'ובשבוע ב-<bdi dir="ltr">{big.get("ex5", 0):+.2f}%</bdi> <bdi dir="ltr">(t={big.get("t_ex5", 0):.1f})</bdi>. '
            f'חוזים קטנים: <bdi dir="ltr">{small.get("ex1", 0):+.2f}%</bdi>. סימן חלש, לא מספיק.</li>' + extra)


def _study() -> str:
    try:
        r = json.loads(store.raw_path("news", "study.json").read_text())
    except (FileNotFoundError, OSError):
        return '<div class="card">הבדיקה על העבר עוד לא רצה.</div>'
    s, k = r.get("sector_all", {}), r.get("stocks_all", {})

    def verdict(t):
        return "יש סימן" if t == t and abs(t) >= 2 else "אין יתרון ברור"
    return ('<div class="card"><ul>'
            f'<li><b>סקטור חם (3 החמים בשבוע) מול שאר הסקטורים:</b> בשבוע שאחרי '
            f'<bdi dir="ltr">{s.get("hot_minus_rest_1w", 0):+.2f}%</bdi> <bdi dir="ltr">(t={s.get("t_1w", 0):.1f})</bdi>, '
            f'ב-4 שבועות <bdi dir="ltr">{s.get("hot_minus_rest_4w", 0):+.2f}%</bdi> <bdi dir="ltr">(t={s.get("t_4w", 0):.1f})</bdi>. '
            f'{verdict(s.get("t_4w", np.nan))}.</li>'
            f'<li><b>מניות עם הרבה חדשות חריגות מול מעט, בתוך הסקטור:</b> ב-4 שבועות '
            f'<bdi dir="ltr">{k.get("news_top_minus_bottom_4w", 0):+.2f}%</bdi> <bdi dir="ltr">(t={k.get("t", 0):.1f})</bdi>. '
            f'{verdict(k.get("t", np.nan))}.</li>'
            f'<li><b>טון חיובי מול שלילי:</b> <bdi dir="ltr">{k.get("tone_top_minus_bottom_4w", 0):+.2f}%</bdi> '
            f'<bdi dir="ltr">(t={k.get("t_tone", 0):.1f})</bdi>. {verdict(k.get("t_tone", np.nan))}.</li>{_contracts_study()}</ul>'
            '<p class="sub">t של 2 ומעלה = כנראה לא מקרי. גם אז זה מידע בלבד עד שנראה את זה מחזיק גם בשנים האחרונות.</p></div>')


def render(asof: pd.Timestamp) -> str:
    heat = store.load_table("news_sector_heat")
    th = store.load_table("news_themes") if store.has_table("news_themes") else pd.DataFrame()
    sc = store.load_table("news_scores")
    off = store.load_table("news_official_recent") if store.has_table("news_official_recent") else pd.DataFrame()
    out = [f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>סקטורים חמים</title>'
           f'<style>{CSS}{EXTRA_CSS}</style></head><body><main>',
           '<h1>סקטורים חמים ולמה</h1>'
           f'<p class="lead">על מה מדברים השבוע (7 ימים עד {asof:%d/%m/%Y}) לעומת 3 החודשים שלפני. '
           'מידע בלבד, לא המלצת השקעה.</p>'
           '<div class="legend"><span><i style="background:var(--up)"></i>יותר חדשות מהרגיל</span>'
           '<span><i style="background:var(--dn)"></i>פחות מהרגיל</span>'
           '<span>"חם" = יותר חדשות, לא בהכרח חדשות טובות. הטון מוצג בנפרד.</span></div>',
           '<h2>1. הסקטורים, מהחם לקר</h2>'
           '<p class="lead">החלק של הסקטור מכל החדשות השבוע, לעומת החלק הרגיל שלו. מסמך רשמי של הממשל מקבל משקל גבוה.</p>',
           _sector_rows(heat, th, sc, off),
           '<h2>2. נושאים שעולים השבוע</h2><p class="lead">מילים בכותרות שמופיעות לפחות פי 2 מהרגיל, '
           'אצל 8 מניות ומעלה ובשני אתרים לפחות (כדי שזה לא יהיה סיפור של חברה אחת). '
           '"מאושר" = גם באלפי אתרי החדשות של GDELT הנושא לפחות פי 2 מהרגיל, ב-20 אתרים ומעלה.</p>',
           _themes(th),
           '<h2>3. המניות עם החדשות החריגות בכל סקטור</h2>', _stocks(sc),
           '<h2>4. מסמכים רשמיים של הממשל (14 יום)</h2>'
           '<p class="lead">צווים, הכרזות ומזכרים של הנשיא, ותקנות משמעותיות (Federal Register).</p>',
           _official(off),
           '<h2>5. חוזים גדולים של הממשל</h2><p class="lead">חוזה נשקל לפי הגודל שלו מול ההכנסות השנתיות של החברה.</p>',
           '<h3>חוזים שדווחו בחדשות (30 יום, עדכני)</h3>', _contract_news(asof),
           '<h3>חוזים מהנתונים הרשמיים (USAspending, באיחור של כ-90 יום)</h3>', _contracts(asof),
           '<h2>6. האם זה עבד בעבר?</h2><p class="lead">בדיקה על 2021 עד 2026, לבקרה בלבד.</p>', _study(),
           '<details><summary>הערות כנות (מה חשוב לדעת)</summary><ul>'
           '<li>החדשות מ-EODHD, בעיקר כתבות של Yahoo ו-Seeking Alpha. יש היסטוריה מ-2021.</li>'
           '<li>"חם" מודד כמות חדשות חריגה, לא כיוון. הרבה חדשות יכולות להיות גם חדשות רעות.</li>'
           '<li>כתבה שמזכירה הרבה מניות (סיכום שוק) מתחלקת ביניהן, כדי שלא תיראה כחדשות על כל אחת.</li>'
           '<li>זיהוי "ציטוט של בכיר" כרגע לפי מילים בלבד. הקריאה של Claude (אושרה) תופעל כשהמערכת תרוץ כל יום.</li>'
           '<li>התגיות של EODHD לא בשימוש: בסוף נובמבר 2026 הן השתנו (יותר תגיות ובכתיב אחר), וזה היה נראה כמו נושאים חמים מזויפים.</li>'
           '<li>חוזי משרד ההגנה (USAspending) מתפרסמים באיחור של כ-90 יום, ולכן משמשים רק לבדיקה על העבר.</li>'
           '<li>הקישור ממסמך רשמי לסקטור הוא לפי מילות מפתח, קירוב בלבד.</li></ul></details>',
           '</main></body></html>']
    return "".join(out)
