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
import re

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


FEED_CSS = """
.nf{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:8px 0;padding:0}
.nf>summary{list-style:none;cursor:pointer;padding:10px 14px;display:grid;grid-template-columns:14px 92px 1fr;gap:4px 10px;align-items:start}
.nf>summary::-webkit-details-marker{display:none}
.nf .dot{width:10px;height:10px;border-radius:50%;margin-top:6px}
.nf .dot.high{background:var(--dn)} .nf .dot.medium{background:var(--warn)} .nf .dot.low{background:var(--line)}
.nf .when{font-size:12px;color:var(--ink2)}
.nf .meta{font-size:13px;color:var(--ink2)}
.nf .ttl{font-size:15px;direction:ltr;text-align:left;unicode-bidi:plaintext}
.nf .pw{font-weight:700;color:var(--ink)}
.kf{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin:8px 0}
.kf .card{margin:0;font-size:13px} .kf h3{margin:0 0 4px;font-size:16px}
.kf .ttl{direction:ltr;text-align:left;unicode-bidi:plaintext} .kf ul{margin:4px 0;padding-inline-start:18px}
.nf .body{padding:4px 14px 12px;border-top:1px solid var(--line);font-size:13px}
.nf table{border-collapse:collapse;margin-top:6px;font-size:13px}
.nf td,.nf th{padding:3px 8px;border-bottom:1px solid var(--line);text-align:right}
"""
DEC_HE = {"cheap": "זולה", "fair": "הוגנת"}


def _il(t) -> str:
    try:
        return pd.Timestamp(t).tz_localize("UTC").tz_convert("Asia/Jerusalem").strftime("%d/%m %H:%M")
    except Exception:  # noqa: BLE001
        return ""


def _stock_table(m: pd.DataFrame) -> str:
    if m.empty:
        return "<p>אין מניות זולות או הוגנות מקושרות לסקטור הזה.</p>"
    rows = "".join(
        f"<tr><td>{esc(r.ticker)}</td><td>{esc(str(r.name or '').title()[:32])}</td><td>{DEC_HE.get(r.decision, r.decision)}</td>"
        f"<td>{r.price:,.2f}</td><td>{r.value_per_share_weighted:,.2f}</td><td>{r.gap * 100:+.0f}%</td></tr>"
        for r in m.itertuples())
    return ("<table><tr><th>מניה</th><th>שם</th><th>החלטה</th><th>מחיר</th><th>שווי למניה</th><th>פער</th></tr>"
            f"{rows}</table>")


def _names() -> dict:
    """(level, key) -> Hebrew name of a subject."""
    from . import statement_impact as si
    sec, nic = si._sector_table(), si._niche_table()
    n = {("niche", k): v for k, v in zip(nic["theme"], nic["name_he"])} | {("market", "SPY"): "כל השוק (S&P 500)"}
    for k, v in zip(sec["sector"], sec["name_he"]):
        n[("sector", k)] = v
        n[("sector_pure", k)] = f"{v}, מניות מרכזיות"
    return n


def _times(p: float) -> str:
    return f'פי <bdi dir="ltr">{p:.1f}</bdi>'


def _pct(m: float) -> str:
    return f'<bdi dir="ltr">{(np.exp(m) - 1) * 100:+.1f}%</bdi>'


def _power_text(r, names: dict) -> str:
    """What the past test says about this statement, in one sentence."""
    b, p = str(r.impact_basis or ""), r.impact
    if not b or p != p:
        return "כוח השפעה: לא ידוע (אין מספיק מקרים בעבר, או שהדובר אינו ממשלה או אדם משפיע)."
    subj = esc(names.get(("sector", r.impact_subject)) or names.get(("niche", r.impact_subject))
               or names.get(("market", r.impact_subject), ""))
    if b == "speaker_subject":
        return f"כוח השפעה: כשהדובר הזה דיבר על {subj}, תנועה גדולה הייתה שכיחה {_times(p)} מביום רגיל ({r.impact_n} מקרים)."
    if b == "subject":
        return f"כוח השפעה: אמירות על {subj} הגיעו עם תנועה גדולה {_times(p)} מביום רגיל ({r.impact_n} מקרים)."
    if b == "no_effect":
        return f"כוח השפעה: אמירות על {subj} לא הזיזו יותר מיום רגיל ({r.impact_n} מקרים)."
    if b == "one_period":
        return f"כוח השפעה: על {subj} אין מספיק מקרים בשתי התקופות, ולכן בלי תוספת ({r.impact_n} מקרים)."
    if b == "company":
        return f"כוח השפעה על חברה: {_times(p)} מכתבה רגילה ({r.impact_n} מקרים)."
    return f"כוח השפעה על חברה: כמו כתבה רגילה ({r.impact_n} מקרים)."


def _happened(o: pd.DataFrame, names: dict) -> str:
    """What the related stocks did, against their usual day."""
    if o is None or o.empty:
        return "<p>מה המניות עשו: יימדד אחרי סגירת המסחר.</p>"
    rows = "".join(
        f'<tr><td>{esc(names.get((r.level, r.target), r.target))}</td><td>{r.day0:%d/%m}</td><td>{_pct(r.move)}</td>'
        f'<td>{_times(abs(r.z))}{" <b>(חריג)</b>" if r.big else ""}</td></tr>' for r in o.itertuples())
    return ("<p>מה המניות עשו באותו יום, מעל או מתחת לשוק:</p><table><tr><th>על מה</th><th>יום</th><th>תנועה</th>"
            f"<th>לעומת יום רגיל</th></tr>{rows}</table>")


def _chain_table(m: pd.DataFrame) -> str:
    if m.empty:
        return "<p>אין ספקים זולים או הוגנים ברשימה של הסקטור הזה.</p>"
    rows = "".join(f"<tr><td>{esc(r.ticker)}</td><td>{esc(r.link)}</td><td>{DEC_HE[r.decision]}</td>"
                   f'<td>{r.price:,.2f}</td><td>{r.value_per_share_weighted:,.2f}</td>'
                   f'<td><bdi dir="ltr">{r.gap * 100:+.0f}%</bdi></td></tr>' for r in m.itertuples())
    return ("<table><tr><th>מניה</th><th>מה היא מספקת</th><th>החלטה</th><th>מחיר</th><th>שווי למניה</th><th>פער</th></tr>"
            f"{rows}</table>")


STOP = {"the", "for", "and", "with", "from", "says", "say", "said", "after", "news", "that", "this", "into", "will", "its",
        "has", "his", "are", "new", "how", "why", "what", "not", "over", "stock", "stocks", "shares"}
# words that say nothing about WHICH story it is (cut to 5 letters)
TITLE_SHOWN = 160
MEDIUM_SHOWN = 20            # medium stories at first sight
GENERIC = {"trump", "fda", "appro", "gets", "wins", "recei", "annou", "plans", "elon", "musk", "secur", "clear", "us"}
SAME_STORY, SAME_STORY_IDF = 0.5, 0.45


def _story_words(t) -> set:
    """First words of a title without the site name, cut to 5 letters (approves = approval, Somali = Somalia)."""
    t = re.sub(r"\s+[-|]\s+[^-|]{2,60}$", "", str(t))
    return {w[:5] for w in [w for w in re.findall(r"[a-z0-9]{3,}", t.lower()) if w not in STOP][:16]}


def _stories(c: pd.DataFrame) -> pd.DataFrame:
    """One line per story. Two titles within 3 days are the same story when they share half their words, or at
    least 3 words that carry most of the weight (rare words weigh more) of the shorter one. A title is compared with
    the words common to the story's titles so far; stories that end up with the same common words are joined.
    The line shown is the one with most points (an official source first); the rest are in `more`."""
    c = c.sort_values("time")
    words = {r.id: _story_words(r.title) for r in c.itertuples()}
    df = pd.Series([w for s in words.values() for w in s], dtype=object).value_counts()
    idf = (np.log((len(words) + 1) / df) * ~df.index.isin(GENERIC)).to_dict()

    def same(a: set, b: set) -> float:
        """0 = not the same story, else how close."""
        both = a & b
        if min(len(a), len(b)) < 4 and a != b:
            return 0.0
        small = min(sum(idf[w] for w in a), sum(idf[w] for w in b))
        share = sum(idf[w] for w in both) / small if small > 0 else 0.0
        ok = len(both) >= SAME_STORY * len(a | b) or (len(both - GENERIC) >= 3 and share >= SAME_STORY_IDF)
        return max(share, 1e-6) if ok else 0.0

    def core(rows: list) -> set:
        n = pd.Series([w for r in rows for w in words[r.id]], dtype=object).value_counts()
        k = set(n[n >= 0.4 * len(rows)].index)
        return k if len(k) >= 4 else words[rows[0].id]

    span = pd.Timedelta(days=3)
    st: list[list] = []                          # [common words, rows]
    for r in c.itertuples():
        near = [(same(words[r.id], h[0]), i) for i, h in enumerate(st) if r.time - h[1][0].time <= span]
        best = max(near, default=(0.0, -1))
        if best[0] > 0:
            h = st[best[1]]
            h[1].append(r)
            h[0] = core(h[1])
        else:
            st.append([words[r.id], [r]])
    joined: list[list] = []
    for h in sorted(st, key=lambda h: -len(h[1])):
        to = next((g for g in joined if abs(g[1][0].time - h[1][0].time) <= span and same(g[0], h[0]) > 0), None)
        if to is None:
            joined.append(h)
        else:
            to[1].extend(h[1])
    more = {}
    for _w, rows in joined:
        top = max(rows, key=lambda r: (r.importance == "high", getattr(r, "points", 0),
                                         getattr(r, "source", "") not in ("gnews", "youtube"), -r.time.value))
        more[top.id] = [(r.title, r.link) for r in rows if r.id != top.id]
    c = c[c["id"].isin(more)]
    return c.assign(more=c["id"].map(more)).sort_values("time", ascending=False)


def _feed_item(r, v, names, nf, out: dict, cache: dict) -> str:
    from . import news_impact as ni
    keys = [k for k in str(r.sectors or "").split(";") if k]
    nich = [k for k in str(r.niches or "").split(";") if k]
    sec_txt = (", ".join(names.get(("sector", k), k) for k in keys) or ", ".join(names.get(("niche", k), k) for k in nich)
               or nf.BREADTH_HE.get(r.breadth, ""))
    if r.breadth == "company":
        sec_txt = "חברה" + (f' ({str(r.companies).replace(";", ", ")})' if r.companies else "")
    who = nf.WHO_HE.get(r.who, r.who) + (f" ({esc(r.speaker)})" if r.speaker else "")
    comp = [k for k in str(r.companies or "").split(";") if k]
    if keys and tuple(keys) in cache:
        stocks = cache[tuple(keys)]
    elif keys:
        stocks = cache[tuple(keys)] = ("<p>המניות הזולות וההוגנות בסקטור (לפי עמוד השווי):</p>" + _stock_table(nf.linked_stocks(keys, v))
                  + "<p>הספקים של הסקטור, הזולים וההוגנים:</p>" + _chain_table(ni.chain_stocks(keys, v)))
    elif comp:
        m = v[v["ticker"].isin(comp)].copy()
        m["gap"] = m["value_per_share_weighted"] / m["price"] - 1
        m = m[m["decision"].isin(["cheap", "fair"])]
        stocks = "<p>החברה בעמוד השווי:</p>" + _stock_table(m) if len(m) else "<p>החברה לא זולה ולא הוגנת בעמוד השווי.</p>"
    else:
        stocks = ""
    ip = int(r.impact_points)
    pts = (f"מי: {nf.POINTS_WHO[r.who]}, סוג: {nf.POINTS_KIND[r.kind]}, רוחב: {nf.POINTS_BREADTH[r.breadth]}, "
           f'חדש: {int(r.new)}, כוח השפעה: <bdi dir="ltr">{ip:+d}</bdi> = {r.points} נקודות')
    strong = f' · <span class="pw">בעבר הזיז {_times(r.impact)}</span>' if r.impact == r.impact and r.impact >= ni.SOME else ""
    o = out.get(r.id)
    moved = ' · <span class="pw">זז חריג</span>' if o is not None and o.big.any() else ""
    more = getattr(r, "more", None) or []
    if more:
        rep = f' · {len(more) + 1} כתבות'
        more = "<p>עוד כתבות על אותו סיפור:</p><ul>" + "".join(
            f'<li><a class="ttl" href="{esc(k)}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, k in more[:8]) + "</ul>"
    else:
        rep = more = ""
    short, full = str(r.title), ""
    if len(short) > TITLE_SHOWN:                 # a whole post: its start at first sight, the rest on a click
        full = f'<p class="ttl">{esc(short)}</p>'
        short = short[:TITLE_SHOWN].rsplit(" ", 1)[0] + "…"
    measurable = bool(keys or nich or comp or r.breadth == "market")
    return (f'<details class="nf"><summary><i class="dot {r.importance}"></i>'
            f'<span class="when">{_il(r.time) if r.time_known is not False else "נאסף " + _il(r.time)[:5]}</span>'
            f'<span><span class="meta">{who} · {esc(sec_txt)}{strong}{moved}{rep}</span><br>'
            f'<span class="ttl">{esc(short)}</span></span></summary><div class="body">{full}'
            f'<p>מקור: <a href="{esc(r.link)}" target="_blank" rel="noopener">{esc(nf.SOURCE_HE.get(r.source, r.source))}</a> · '
            f'סוג: {nf.KIND_HE[r.kind]} · רוחב: {nf.BREADTH_HE[r.breadth]} · '
            f'{"פעם ראשונה ב-20 יום" if r.new else "חזרה על נושא"}</p>'
            f'<p>{_power_text(r, names)}</p>'
            f'{_happened(o, names) if measurable else ""}{stocks}{more}'
            f'<p class="meta">חשיבות לפי כללים: {pts}</p></div></details>')


def _cards(c: pd.DataFrame, asof: pd.Timestamp, names: dict) -> str:
    from . import news_impact as ni
    cs = ni.cards(c, asof)
    if not cs:
        return ""
    h = ni.threat_study()
    out = [f'<details><summary>דמויות וגופים שדיברו ב-{ni.CARD_DAYS} הימים האחרונים ({len(cs)})</summary>']
    if "followed" in h:
        out.append(f'<p class="lead">איום של טראמפ על סקטור: בתוך {ni.THREAT_DAYS} יום יצא מסמך רשמי על אותו סקטור '
                   f'ב-{h["followed"] * 100:.0f}% מהמקרים ({h["n"]} איומים מינואר 2025). בתאריך אקראי: '
                   f'{h["any_date"] * 100:.0f}%. כלומר, האיום עצמו כמעט לא מלמד אם תבוא פעולה.</p>')
    out.append('<div class="kf">')
    for d in cs:
        if d["moved"]:
            past = "הזיז בעבר: " + ", ".join(f'{esc(names.get((lv, t), t))} ({_times(p)}, {n} מקרים)' for lv, t, p, n in d["moved"])
        elif d["tested"]:
            past = ("נבדק על נושא אחד: לא הזיז יותר מיום רגיל." if d["tested"] == 1 else
                    f'נבדק על {d["tested"]} נושאים: באף אחד לא הזיז יותר מיום רגיל.')
        else:
            past = "אין מספיק אמירות בעבר על סקטור כדי לבדוק."
        if d["company"]:
            p, n, rep = d["company"]
            past += (f'<br>על חברות: {_times(p)} מכתבה רגילה ({n} מקרים).' if rep and p > 1 else
                     f'<br>על חברות: פחות מכתבה רגילה ({n} מקרים).' if rep else f'<br>על חברות: כמו כתבה רגילה ({n} מקרים).')
        rec = "".join(f'<li><span class="meta">{_il(r.time)[:5]}</span> <a class="ttl" href="{esc(r.link)}" target="_blank" '
                      f'rel="noopener">{esc(r.title[:140])}</a></li>' for r in _stories(d["recent"]).sort_values(
                          "time", ascending=False).head(4).itertuples())
        thr = "".join(
            f'<li>{esc(names.get(("sector", s), s))}, {t:%d/%m}: <span class="ttl">{esc(ti[:110])}</span>. '
            + (f'יצא אחר כך מסמך רשמי על הסקטור: <a class="ttl" href="{esc(l)}" target="_blank" rel="noopener">{esc(a[:110])}</a>'
               if a else "עוד לא יצא מסמך רשמי") + "</li>" for s, t, ti, a, l in d["threats"])
        out.append(f'<div class="card"><h3>{esc(d["name"])}</h3><p>{past}</p><p>אמר לאחרונה ({d["n"]}):</p><ul>{rec}</ul>'
                   + (f"<p>תוכניות ואיומים פתוחים:</p><ul>{thr}</ul>" if thr else "") + "</div>")
    out.append("</div></details>")
    return "".join(out)


def _day_summary(o: pd.DataFrame, names: dict) -> str:
    """The last measured session: what the discussed subjects did, the unusual first."""
    if o.empty:
        return ""
    day = o["last_day"].max()
    d = o[o["last_day"] == day].groupby(["level", "target"]).agg(
        n=("id", "nunique"), move=("move", "last"), z=("z", "last"), big=("big", "last")).reset_index()
    d = d.sort_values("z", key=abs, ascending=False)
    big = d[d.big]
    top = ", ".join(f"<bdi>{esc(names.get((r.level, r.target), r.target))} {_pct(r.move)}</bdi>" for r in big.head(5).itertuples())
    rows = "".join(f"<tr><td>{esc(names.get((r.level, r.target), r.target))}</td><td>{r.n}</td><td>{_pct(r.move)}</td>"
                   f'<td>{_times(abs(r.z))}{" <b>(חריג)</b>" if r.big else ""}</td></tr>' for r in d.head(60).itertuples())
    return (f'<details><summary>מה המניות עשו ב-{day:%d/%m}: {len(big)} מתוך {len(d)} הנושאים והחברות שדובר בהם זזו חריג'
            f'{" (" + top + ")" if top else ""}</summary><p class="lead">"חריג" = לפחות פי 2 מיום רגיל. ביום רגיל זה קורה '
            f'בכ-{o["usual_big"].mean() * 100:.0f}% מהמקרים. התנועה היא מעל או מתחת לשוק. זה לא אומר שהאמירה היא הסיבה.</p>'
            f"<table class='rows'><tr><th>על מה</th><th>אמירות</th><th>תנועה</th><th>לעומת יום רגיל</th></tr>{rows}</table></details>")


def _split_medium(med: pd.DataFrame, n: int = MEDIUM_SHOWN) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Medium stories at first sight: only those that touch the market, a sector or a stock we follow;
    the strongest n (points, then how many sites wrote about it, then the newest). The rest open on a click."""
    linked = (med["breadth"].isin(["market", "sector"]) | med["companies"].fillna("").ne(""))
    k = med[linked].assign(_n=med["more"].str.len()).sort_values(["points", "_n", "time"], ascending=False).head(n).index
    return med[med.index.isin(k)], med[~med.index.isin(k)]


def _feed(asof: pd.Timestamp) -> str:
    from . import news_feed as nf
    if not store.has_table("news_feed_classified"):
        return "<p>עוד אין חדשות. הרץ: python -m scanner news-feed</p>"
    allc = store.load_table("news_feed_classified")
    c = allc[allc["time"] >= asof - pd.Timedelta(days=nf.PAGE_DAYS)].sort_values("time", ascending=False)
    v = store.load_table("valuation_latest", columns=["ticker", "name", "sub_industry", "decision", "price",
                                                       "value_per_share_weighted"])
    names = _names()
    o = store.load_table("news_feed_outcomes") if store.has_table("news_feed_outcomes") else pd.DataFrame()
    out = {k: g for k, g in o.groupby("id")} if len(o) else {}
    cache: dict = {}             # stock tables by sectors
    top = _stories(c[c["importance"].isin(["high", "medium"])])
    low = c[c["importance"] == "low"]
    n_high = int((top["importance"] == "high").sum())       # stories, not articles
    parts = [f'<p class="lead">{n_high} בחשיבות גבוהה ו-{len(top) - n_high} בבינונית, '
             f'ב-{nf.PAGE_DAYS} הימים האחרונים. מהבינוניות מוצגות עד {MEDIUM_SHOWN} שנוגעות לשוק, לסקטור או למניה במעקב, והשאר בלחיצה. לחיצה פותחת את המקור, מה המניות עשו, והמניות הזולות וההוגנות בסקטור ואצל הספקים שלו.</p>',
             _day_summary(o, names), _cards(allc, asof, names),
             '<div class="legend"><span><i style="background:var(--dn)"></i>חשיבות גבוהה</span>'
             '<span><i style="background:var(--warn)"></i>בינונית</span></div>']
    hi, med = top[top["importance"] == "high"], top[top["importance"] == "medium"]
    first, rest = _split_medium(med)
    parts += [_feed_item(r, v, names, nf, out, cache) for r in hi.itertuples()]
    parts += [_feed_item(r, v, names, nf, out, cache) for r in first.itertuples()]
    if len(rest):
        parts.append(f'<details><summary>עוד חדשות בחשיבות בינונית ({len(rest)})</summary>'
                     + "".join(_feed_item(r, v, names, nf, out, cache) for r in rest.itertuples()) + "</details>")
    parts.append(f'<details><summary>חדשות בחשיבות נמוכה ({len(low)}{", מוצגות 300 האחרונות" if len(low) > 300 else ""})</summary>'
                 + "".join(_feed_item(r, v, names, nf, out, cache) for r in low.head(300).itertuples()) + "</details>")
    return "".join(parts)


def run() -> None:
    from .settings import DATA_DIR
    asof = pd.Timestamp.today().normalize()
    page = DATA_DIR / "site" / "news_he.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(render(asof), encoding="utf-8")


def render(asof: pd.Timestamp) -> str:
    heat = store.load_table("news_sector_heat")
    th = store.load_table("news_themes") if store.has_table("news_themes") else pd.DataFrame()
    sc = store.load_table("news_scores")
    off = store.load_table("news_official_recent") if store.has_table("news_official_recent") else pd.DataFrame()
    out = [f'<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>חדשות</title>'
           f'<style>{CSS}{EXTRA_CSS}{FEED_CSS}</style></head><body><main>',
           '<h1>חדשות</h1>'
           '<p class="lead">החדשות החשובות של השבוע: ממשלה, אנשים משפיעים, חברות ואתרים מקצועיים. '
           'מידע בלבד, משקל אפס בציון (בבדיקות על העבר לא נמצא יתרון). לא המלצת השקעה.</p>',
           _feed(pd.Timestamp.today().normalize()),
           '<details><summary>עוד מידע: סקטורים חמים, נושאים, חוזים ובדיקה על העבר</summary>'
           f'<p class="lead">7 ימים עד {asof:%d/%m/%Y} לעומת 3 החודשים שלפני.</p>',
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
           '<li>הקישור ממסמך רשמי לסקטור הוא לפי מילות מפתח, קירוב בלבד.</li></ul></details></details>',
           '<details><summary>איך מסווגים חדשה (הערות כנות)</summary><ul>'
           '<li>לכל חדשה 5 שאלות: מי אמר, סוג (פעולה, תוכנית או איום, דעה, שמועה), רוחב (שוק, סקטור, חברה), האם חדש (פעם ראשונה ב-20 יום), וכמה אמירות כאלה הזיזו מניות בעבר. מהן נקודות וחשיבות.</li>'
           '<li>כוח ההשפעה מודד גודל של תנועה, לא כיוון, ולא מוכיח שהאמירה היא הסיבה. נספר רק מה שחזר גם לפני 2024 וגם מאז, וכנראה לא במקרה. רוב הנושאים לא עברו את הסף.</li>'
           '<li>אין חץ טוב / רע: ספירת מילים טעתה בו יותר מדי.</li>'
           '<li>הסיווג כרגע לפי כללים (מקור, מילים, שמות), ולכן טועה לפעמים. קריאה של Claude תתווסף בשלב 8.</li>'
           '<li>הכותרות באנגלית, כמו במקור.</li>'
           '<li>המניות המקושרות לפי ענף ורשימת מניות לכל סקטור. רשימת הספקים נכתבה ביד לפי תחום הפעילות, לא לפי חוזים ידועים בין החברות.</li>'
           '<li>כל חדשה נרשמת ביומן, כדי לבדוק בזמן אמת אם היא עוזרת. עד אז משקל אפס.</li></ul></details>',
           '</main></body></html>']
    return "".join(out)
