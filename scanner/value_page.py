"""Page 1: the value page `data/site/value_he.html` (Hebrew, right to
left, in the macro page's style). Built from `valuation_latest`.

- counts per decision and the market level;
- a table of every stock with filters (decision, sector, certainty, search,
  minimum chance) and sorting;
- a click on a row opens the full analysis: value per share (bad / base /
  good / weighted), why, "why this could be wrong", certainty and its
  deductions, warnings, the chance and time to reach the value, why
  similar past cases rose, three of them, and the report dates;
- honest notes. Information only, not investment advice.

    python -m scanner value-page
"""
from __future__ import annotations

import html
import json
import logging

import numpy as np
import pandas as pd

from . import store
from .settings import DATA_DIR
from .macro_page import CSS

log = logging.getLogger(__name__)
esc = html.escape

DECISION_HE = {"cheap": "זולה", "fair": "הוגנת", "expensive": "יקרה", "too_hard": "קשה מדי", "no_value": "בלי שווי"}
SECTOR_HE = {"Industrials": "תעשייה", "Financials": "פיננסים", "Health Care": "בריאות",
             "Information Technology": "טכנולוגיה", "Consumer Discretionary": "צריכה מחזורית",
             "Materials": "חומרים", "Real Estate": 'נדל"ן', "Energy": "אנרגיה",
             "Communication Services": "תקשורת", "Consumer Staples": "צריכה בסיסית", "Utilities": "תשתיות"}
REASON_HE = [   # decision_reason prefix -> Hebrew
    ("price below the required margin of safety", "המחיר נמוך מהשווי במרווח ביטחון מספיק"),
    ("inside the margin of safety band", "המחיר קרוב לשווי (בתוך מרווח הביטחון)"),
    ("no fair value", "אין שווי: המודלים לא נותנים שווי לחברה"),
    ("price far above value", "המחיר הרבה מעל השווי וגם מעל התרחיש הטוב (מידע בלבד, לא המלצה למכור)"),
    ("certainty grade D", "ודאות D: יותר מדי סימני שאלה כדי להחליט"),
    ("needs review", "צריך בדיקה ידנית"),
    ("declining business", "חברה בירידה: זולה רק בוודאות A ובמחיר של עד 65% מהשווי"),
    ("report overdue", "הדוח הבא באיחור: לא מחליטים לפי דוח ישן"),
    ("cheap but the bad case", "זולה, אבל בתרחיש הרע מפסידים יותר מ-40% (צריך ודאות A)"),
    ("below value, but no cheap call for REITs", 'מתחת לשווי, אבל אין "זולה" לקרנות נדל"ן עד שיהיו נתוני תפוסה ומחזור חוב'),
    ("new reporting entity", "חברה חדשה מבחינה חשבונאית (פשיטת רגל, רכישה, הנפקה): פחות משנה של דוחות משלה"),
    ("no exchange rate", "אין שער חליפין"),
]
REVIEW_HE = {"losses_or_negative_fcf": "הפסדים או תזרים שלילי", "models_disagree": "המודלים לא מסכימים",
             "value_below_debt": "החוב גדול מהשווי של העסק", "depressed_earnings": "רווחים נמוכים מהרגיל",
             "corporate_action": "שינוי מבני (פיצול, מכירה, מיזוג)", "far_below_price": "השווי פחות מ-10% מהמחיר",
             "very_high_fcf_yield": "תזרים גבוה מאוד ביחס לשווי השוק (השוק מפקפק)",
             "foreign_statements": "דוחות במטבע זר", "commodity_cycle": "תלויה במחיר סחורה",
             "negative_equity": "הון עצמי שלילי", "report_overdue": "הדוח הבא באיחור",
             "stale_report": "הדוח האחרון ישן", "debt_from_text": "החוב נקרא מהטקסט של הדוח",
             "new_entity": "חברה חדשה מבחינה חשבונאית", "captive_not_separated": "זרוע מימון לא מופרדת",
             "unexplained": "לא ברור למה: צריך בדיקה ידנית"}
WARN_HE = {"models_disagree": "המודלים לא מסכימים (פער של פי 3)", "heavy_dilution": "הנפקת מניות כבדה",
           "negative_fcf": "תזרים חופשי שלילי", "distress_risk": "סיכון למצוקה פיננסית (Altman)",
           "weak_fundamentals": "נתונים חלשים (Piotroski)", "short_cash_runway": "המזומן מספיק לפחות מ-18 חודשים",
           "commodity_price_dependent": "תלויה במחיר סחורה", "high_stock_comp": "שכר במניות גבוה",
           "manipulation_risk": "סימן לייפוי דוחות (Beneish)", "special_charges_added_back": "הוצאות חד-פעמיות הוחזרו",
           "issuance_and_asset_growth": "הנפקה וצמיחת נכסים מהירה", "debt_unknown": "החוב לא ידוע",
           "debt_from_filing_text": "החוב נקרא מהטקסט", "capex_estimated": "השקעות הוערכו",
           "growth_capex_normalized": "השקעות צמיחה נורמלו", "earnings_quality": "איכות רווח נמוכה",
           "corporate_action_after_statements": "שינוי מבני אחרי הדוחות", "cash_flow_estimated": "תזרים הוערך",
           "fcf_capped_customer_funds": "תזרים של כספי לקוחות הוגבל", "market_cap_all_classes": "כמה סוגי מניות",
           "statements_from_eodhd": "דוחות מ-EODHD", "statements_from_yahoo": "דוחות מ-Yahoo",
           "lease_removed_from_debt": "חכירות הוצאו מהחוב", "acquired_rd_added_back": "מחקר שנרכש הוחזר",
           "low_occupancy": "תפוסה נמוכה", "debt_stale": "החוב מדוח ישן יותר",
           "captive_finance_sum_of_parts": "זרוע מימון הוערכה בנפרד", "report_overdue": "הדוח הבא באיחור",
           "ttm_annualized": "שנה הוערכה מחצי שנה", "stale_report": "הדוח האחרון ישן",
           "comparable_sales_falling": "מכירות בחנויות קיימות יורדות", "net_retention_below_100": "שימור לקוחות מתחת ל-100%",
           "interest_replaced": "ריבית הוחלפה", "captive_finance_not_separated": "זרוע מימון לא מופרדת"}
REPORT_HE = {"ok": "בזמן", "results_out": "התוצאות פורסמו, הדוח המלא עוד לא הגיע",
             "missing_ours": "הדוח הגיע ל-SEC וחסר אצלנו", "late_company": "החברה מאחרת בדוח",
             "new_entity": "חברה חדשה מבחינה חשבונאית"}
DRIVER_KEYS = ["market", "earnings", "company_news", "deal", "buyback", "raise", "contract", "acquired",
               "fda", "rerating"]

EXTRA_CSS = """
main{max-width:1180px}
.cnt{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}
.cnt .num{cursor:pointer;border:2px solid transparent}
.cnt .num.on{border-color:var(--up)}
.flt{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:var(--card);border:1px solid var(--line);
 border-radius:12px;padding:10px 14px;margin:10px 0;font-size:14px}
.flt select,.flt input{font:inherit;padding:4px 8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
.tbl{width:100%;border-collapse:collapse;font-size:14px;background:var(--card);border-radius:12px;overflow:hidden}
.tbl th{position:sticky;top:0;background:var(--card);color:var(--ink2);font-weight:600;font-size:12px;padding:8px 6px;
 border-bottom:2px solid var(--line);cursor:pointer;white-space:nowrap;text-align:right}
.tbl td{padding:7px 6px;border-bottom:1px solid var(--line);white-space:nowrap}
.tbl tr.r{cursor:pointer} .tbl tr.r:hover{background:var(--bg)}
.tbl .tk{font-weight:700} .tbl .nmc{white-space:normal;max-width:240px;color:var(--ink2);font-size:13px}
.g{display:inline-block;min-width:22px;text-align:center;border-radius:6px;font-weight:700;font-size:12px;padding:0 4px}
.gA{background:#0aac2333;color:var(--good)} .gB{background:#257de033;color:var(--up)}
.gC{background:#fbb31533} .gD{background:#ec464733;color:var(--dn)}
.dc{font-size:12px;font-weight:600;padding:1px 8px;border-radius:999px;border:1px solid var(--line)}
.dc.cheap{border-color:var(--good);color:var(--good)} .dc.expensive{border-color:var(--dn);color:var(--dn)}
.up{color:var(--good)} .dn{color:var(--dn)}
.det td{white-space:normal;background:var(--bg);padding:14px 16px}
.det h4{margin:12px 0 4px;font-size:15px}
.det ul{margin:4px 0;padding-inline-start:20px}
.vals{display:flex;flex-wrap:wrap;gap:8px}
.vals .num b{font-size:20px}
.why2{display:grid;grid-template-columns:200px 1fr 44px;gap:3px 8px;font-size:13px;align-items:center;max-width:560px}
.why2 .bar{height:10px;border-radius:4px;background:var(--mid);position:relative}
.why2 .bar i{position:absolute;top:0;bottom:0;right:0;border-radius:4px;background:var(--up)}
.more{color:var(--ink2);font-size:13px;margin:8px 0}
@media (max-width:760px){.tbl .hm{display:none}.why2{grid-template-columns:140px 1fr 40px}}
"""

JS = r"""
const D=__DATA__, SEC=__SEC__, DEC=__DEC__, DRV=__DRV__;
let st={dec:'cheap',sec:'',grade:'',q:'',minp:0,sort:'p12',dir:-1,open:null,shown:200};
const f1=x=>x==null?'-':(Math.round(x*10)/10).toLocaleString('en-US');
const money=x=>x==null?'-':(x>=100?Math.round(x).toLocaleString('en-US'):x.toFixed(2));
const pct=x=>x==null?'-':Math.round(x*100)+'%';
const gap=x=>x==null?'-':'<span class="'+(x>=0?'up':'dn')+'"><bdi dir="ltr">'+(x>=0?'+':'')+Math.round(x*100)+'%</bdi></span>';
function rows(){
  let r=D.filter(d=>(!st.dec||d.d===st.dec)&&(!st.sec||d.s===st.sec)&&(!st.grade||d.g===st.grade)
    &&(!st.q||(d.t+' '+d.n).toLowerCase().includes(st.q))&&(!st.minp||(d.p12!=null&&d.p12>=st.minp)));
  const k=st.sort;
  r.sort((a,b)=>{const x=a[k],y=b[k];if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;
    return (x<y?-1:x>y?1:0)*st.dir;});
  return r;
}
function det(d){
  const li=a=>a&&a.length?'<ul>'+a.map(x=>'<li>'+x+'</li>').join('')+'</ul>':'<p class="more">אין</p>';
  let h='<div class="vals">'+
    '<div class="num"><b>'+money(d.pr)+'</b><span>מחיר</span></div>'+
    '<div class="num"><b>'+money(d.vl)+'</b><span>שווי, תרחיש רע</span></div>'+
    '<div class="num"><b>'+money(d.vb)+'</b><span>שווי, בסיס</span></div>'+
    '<div class="num"><b>'+money(d.vh)+'</b><span>שווי, תרחיש טוב</span></div>'+
    '<div class="num"><b>'+money(d.vw)+'</b><span>שווי משוקלל</span></div>'+
    '<div class="num"><b>'+gap(d.up)+'</b><span>פער לשווי</span></div></div>';
  h+='<h4>ההחלטה: '+DEC[d.d]+'</h4><p>'+d.dr+'</p>';
  if(d.rv&&d.rv.length) h+='<p class="more">למה צריך בדיקה: '+d.rv.join(', ')+'</p>';
  h+='<h4>למה זה השווי</h4>'+li(d.why);
  h+='<h4>למה זה יכול להיות שגוי</h4>'+li(d.risk);
  if(d.w&&d.w.length) h+='<h4>אזהרות</h4>'+li(d.w);
  if(d.p12!=null||d.a12!=null){
    h+='<h4>הסיכוי והזמן להגיע לשווי (הערכה ראשונה)</h4><p>בתוך שנה: <b>'+pct(d.p12)+'</b>, בתוך שנתיים: <b>'+pct(d.p24)+
      '</b>. במקרים דומים מהעבר: '+pct(d.a6)+' בתוך חצי שנה; מי שהגיעו, הגיעו בחציון אחרי <b>'+f1(d.mo)+'</b> חודשים.</p>';
    if(d.dr2){h+='<p class="more">למה מניות דומות עלו עד השווי (מתוך אלה שהגיעו; למקרה אחד יכולות להיות כמה סיבות):</p><div class="why2">';
      for(const k of DRV){const v=d.dr2[k];if(v==null)continue;
        h+='<span>'+DRV_HE[k]+'</span><span class="bar"><i style="width:'+Math.round(v*100)+'%"></i></span><span>'+pct(v)+'</span>';}
      h+='</div>';}
    if(d.ex) h+='<p class="more">שלושה מקרים דומים: '+d.ex.split('; ').map(x=>{const i=x.indexOf(': ');return i<0?'<bdi>'+x+'</bdi>':'<bdi dir="ltr">'+x.slice(0,i)+'</bdi>: '+x.slice(i+2);}).join('; ')+'</p>';
  }
  if(d.pb!=null) h+='<p class="more">בבדיקה על העבר, מניות עם החלטה כזו ניצחו את המניה הטיפוסית בשנה '+pct(d.pb)+' מהפעמים.</p>';
  h+='<h4>הדוחות</h4><p class="more">הדוח האחרון: תקופה שהסתיימה ב-'+(d.pe||'-')+'. הדוח הבא צפוי בסביבות '+(d.nx||'-')+
     '. מצב: '+(d.rs||'-')+'.</p>';
  return h;
}
function draw(){
  const r=rows(), tb=document.getElementById('tb');
  document.getElementById('n').textContent=r.length+' מניות';
  let h='';
  for(const d of r.slice(0,st.shown)){
    h+='<tr class="r" data-t="'+d.t+'"><td class="tk">'+d.t+'</td><td class="nmc"><bdi>'+d.n+'</bdi></td><td class="hm">'+(SEC[d.s]||d.s||'-')+
      '</td><td class="n">'+money(d.pr)+'</td><td class="n">'+money(d.vw)+'</td><td class="n">'+gap(d.up)+
      '</td><td><span class="g g'+d.g+'">'+(d.g||'-')+'</span></td><td><span class="dc '+d.d+'">'+DEC[d.d]+
      '</span></td><td class="n">'+pct(d.p12)+'</td><td class="n hm">'+pct(d.p24)+'</td><td class="n hm">'+f1(d.mo)+
      '</td><td class="hm nmc">'+(d.mr||'-')+'</td></tr>';
    if(st.open===d.t) h+='<tr class="det"><td colspan="12">'+det(d)+'</td></tr>';
  }
  tb.innerHTML=h;
  document.getElementById('more').style.display=r.length>st.shown?'block':'none';
  document.querySelectorAll('.cnt .num').forEach(e=>e.classList.toggle('on',e.dataset.d===st.dec));
}
document.addEventListener('DOMContentLoaded',()=>{
  document.getElementById('tb').addEventListener('click',e=>{const tr=e.target.closest('tr.r');if(!tr)return;
    st.open=st.open===tr.dataset.t?null:tr.dataset.t;draw();});
  document.querySelectorAll('.tbl th').forEach(th=>th.addEventListener('click',()=>{const k=th.dataset.k;
    if(st.sort===k)st.dir*=-1;else{st.sort=k;st.dir=['t','n','s','d'].includes(k)?1:-1;}draw();}));
  document.querySelectorAll('.cnt .num').forEach(e=>e.addEventListener('click',()=>{
    st.dec=st.dec===e.dataset.d?'':e.dataset.d;document.getElementById('fd').value=st.dec;st.shown=200;draw();}));
  const on=(id,k,fn)=>document.getElementById(id).addEventListener('input',e=>{st[k]=fn(e.target.value);st.shown=200;draw();});
  on('fd','dec',v=>v);on('fs','sec',v=>v);on('fg','grade',v=>v);on('fq','q',v=>v.trim().toLowerCase());
  on('fp','minp',v=>(+v||0)/100);
  document.getElementById('more').addEventListener('click',()=>{st.shown+=300;draw();});
  draw();
});
"""


def _reason_he(s: str) -> str:
    s = str(s or "")
    for k, v in REASON_HE:
        if s.startswith(k):
            return v
    return esc(s)


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if not np.isfinite(x) else round(x, 4)


def _date(x):
    return None if pd.isna(x) else pd.Timestamp(x).strftime("%d/%m/%Y")


def records(v: pd.DataFrame) -> list[dict]:
    from .analogs import DRIVER_HE
    out = []
    for r in v.itertuples(index=False):
        g = lambda k: getattr(r, k, None)
        drv = {k: _num(g(f"analog_why_{k}")) for k in DRIVER_KEYS} if _num(g("analog_n")) else None
        out.append({
            "t": g("ticker"), "n": esc(str(g("name") or "").title()), "s": g("sector") or "",
            "d": g("decision") or "no_value", "dr": _reason_he(g("decision_reason")),
            "rv": [REVIEW_HE.get(k, k) for k in str(g("review_reason") or "").split(",") if k],
            "g": g("certainty_grade") if isinstance(g("certainty_grade"), str) else "",
            "pr": _num(g("price")), "vl": _num(g("value_per_share_low")), "vb": _num(g("value_per_share_base")),
            "vh": _num(g("value_per_share_high")), "vw": _num(g("value_per_share_weighted")),
            "up": _num(g("value_gap")),
            "why": [esc(x.strip()) for x in str(g("value_reasons") or "").split("|") if x.strip()],
            "risk": [esc(x.strip()) for x in str(g("value_risks") or "").split("|") if x.strip()],
            "w": [WARN_HE.get(k, k) for k in str(g("warnings") or "").split(",") if k],
            "p12": _num(g("p_reach_final_12m")), "p24": _num(g("p_reach_final_24m")),
            "a6": _num(g("analog_p_reach_6m")), "a12": _num(g("analog_p_reach_12m")),
            "mo": _num(g("analog_months_median")), "mr": esc(str(g("analog_main_reason") or "")) or None,
            "dr2": drv, "ex": esc(str(g("analog_examples") or "")) or None,
            "pb": _num(g("p_beat_median_12m")) if g("decision") == "cheap" else None,
            "pe": _date(g("period_end")), "nx": _date(g("report_expected")),
            "rs": REPORT_HE.get(str(g("report_status")), str(g("report_status") or "")),
        })
    return out


def _bt_summary() -> str:
    return ('<li>בבדיקה על העבר (2012-2024, לא מכוונת): מניות "זולות" ניצחו את המניה הטיפוסית ב-57% מהפעמים '
            'בתוך שנה וב-58% בתוך שנתיים. בוודאות A: 59% / 62%.</li>'
            '<li>מניה מתחת לשווי הגיעה אליו ב-37% מהמקרים בתוך שנה וב-49% בתוך שנתיים. '
            'מניות "זולות" (פער גדול) מגיעות פחות: כ-15% בשנה וכ-29% בשנתיים.</li>')


def render(v: pd.DataFrame) -> str:
    from .analogs import DRIVER_HE
    as_of = pd.Timestamp(v["as_of"].iloc[0]) if "as_of" in v else pd.Timestamp.today()
    data = records(v)
    counts = v["decision"].value_counts()
    sectors = sorted(v["sector"].dropna().unique(), key=lambda s: SECTOR_HE.get(s, s))
    js = (JS.replace("__DATA__", json.dumps(data, ensure_ascii=False))
            .replace("__SEC__", json.dumps(SECTOR_HE, ensure_ascii=False))
            .replace("__DEC__", json.dumps(DECISION_HE, ensure_ascii=False))
            .replace("__DRV__", json.dumps(DRIVER_KEYS))
          + "const DRV_HE=" + json.dumps({k: DRIVER_HE.get(k, k) for k in DRIVER_KEYS}, ensure_ascii=False) + ";")
    cnt = "".join(f'<div class="num" data-d="{k}"><b>{int(counts.get(k, 0)):,}</b><span>{h}</span></div>'
                  for k, h in DECISION_HE.items())
    opt_dec = '<option value="">הכול</option>' + "".join(f'<option value="{k}"{" selected" if k == "cheap" else ""}>{h}</option>'
                                                         for k, h in DECISION_HE.items())
    opt_sec = '<option value="">כל הענפים</option>' + "".join(f'<option value="{esc(s)}">{SECTOR_HE.get(s, esc(s))}</option>'
                                                               for s in sectors)
    opt_g = '<option value="">כל הוודאויות</option>' + "".join(f'<option value="{g}">{g}</option>' for g in "ABCD")
    head = [("t", "סימול"), ("n", "חברה"), ("s", "ענף", "hm"), ("pr", "מחיר"), ("vw", "שווי למניה"),
            ("up", "פער"), ("g", "ודאות"), ("d", "החלטה"), ("p12", "סיכוי בשנה"), ("p24", "בשנתיים", "hm"),
            ("mo", "חודשים", "hm"), ("mr", "סיבה עיקרית בעבר", "hm")]
    th = "".join(f'<th data-k="{h[0]}"{" class=" + chr(34) + h[2] + chr(34) if len(h) > 2 else ""}>{h[1]}</th>' for h in head)
    return "".join([
        '<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>עמוד השווי</title>'
        f'<style>{CSS}{EXTRA_CSS}</style><script>{js}</script></head><body><main>',
        '<h1>עמוד השווי</h1>'
        f'<p class="lead">השווי האמיתי של כל חברה, לפי הערכת שווי בלבד (שיטת באפט ומאנגר), נכון ל-{as_of:%d/%m/%Y}. '
        f'{len(v):,} חברות, {int(v["fair_value_base"].notna().sum()):,} מהן עם שווי. מידע בלבד, לא המלצת השקעה.</p>',
        '<div class="legend"><span>השווי הוא <b>ההערכה הכי סבירה</b>, לא זהירה במיוחד. הזהירות היא רק בהחלטה "זולה".</span>'
        '<span>"יקרה" היא מידע בלבד, לא המלצה למכור.</span>'
        '<span>לחיצה על שורה פותחת את כל הניתוח.</span></div>',
        f'<div class="cnt">{cnt}</div>',
        '<div class="flt">'
        f'<label>החלטה <select id="fd">{opt_dec}</select></label>'
        f'<label>ענף <select id="fs">{opt_sec}</select></label>'
        f'<label>ודאות <select id="fg">{opt_g}</select></label>'
        '<label>סיכוי בשנה לפחות <input id="fp" type="number" min="0" max="100" step="5" style="width:70px">%</label>'
        '<label><input id="fq" type="search" placeholder="חיפוש סימול או שם"></label>'
        '<span id="n" class="sub"></span></div>',
        f'<div class="scroll"><table class="tbl"><thead><tr>{th}</tr></thead><tbody id="tb"></tbody></table></div>',
        '<p id="more" class="more" style="cursor:pointer;display:none">להציג עוד...</p>',
        '<h2>איך לקרוא את העמוד</h2><div class="card"><ul>'
        '<li><b>שווי למניה:</b> שילוב של שלוש שיטות (תזרים מהוון, כוח רווח בלי צמיחה, מכפילים מול חברות דומות), '
        'במשקלים לפי סוג החברה. לכל מניה גם תרחיש רע ותרחיש טוב.</li>'
        '<li><b>פער:</b> כמה השווי מעל (ירוק) או מתחת (אדום) למחיר היום.</li>'
        '<li><b>ודאות A עד D:</b> כמה אפשר לסמוך על השווי. כל סימן שאלה (חברה מחזורית, הפסדים, טווח רחב בין התרחישים) מוריד אותה.</li>'
        '<li><b>זולה:</b> המחיר נמוך מהשווי במרווח ביטחון: ודאות A עד 75% מהשווי, B עד 65%, C עד 50%.</li>'
        '<li><b>סיכוי בשנה / בשנתיים:</b> הסיכוי שהמחיר יגיע לשווי. ממוצע של מודל ושל 150 מקרים דומים מהעבר. '
        '<b>זו הערכה ראשונה:</b> הסיכוי המדויק יותר יחושב בעמוד הראשי, עם הניתוח הטכני והחדשות.</li>'
        '<li><b>חודשים:</b> כמה זמן לקח למקרים הדומים שהגיעו לשווי (חציון).</li>'
        '<li><b>סיבה עיקרית בעבר:</b> למה מניות דומות עלו עד השווי: עלייה של השוק, צמיחה ברווחים, הודעה או עסקה עם קפיצה, '
        'או "השוק פשוט שילם יותר".</li></ul></div>',
        '<details><summary>הערות כנות (מה חשוב לדעת)</summary><ul>',
        _bt_summary(),
        '<li>השוק היום יקר: המניה הטיפוסית נסחרת מעל השווי שלנו (השווי בחציון כ-70% מהמחיר).</li>'
        '<li>השווי לא כולל עדיין קריאה עמוקה של הדוחות (Claude), סיפור החברה וסיכונים משפטיים. זה מתוכנן לינואר, למניות הזולות.</li>'
        '<li>זרזים אחרונים (הודעה עם קפיצה) לא שיפרו את הסיכוי בבדיקה על העבר, ולכן לא נכנסים אליו.</li>'
        '<li>חברה שהדוח הבא שלה באיחור, או שהיא "חדשה" מבחינה חשבונאית, לא מקבלת החלטה.</li>'
        '<li>חברות זרות: הדוחות לפעמים חצי-שנתיים, ולכן ישנים יותר.</li>'
        '<li>קרנות נדל"ן לא מקבלות "זולה" עד שיהיו נתוני תפוסה ומחזור חוב.</li></ul></details>',
        '</main></body></html>'])


def build() -> str:
    v = store.load_table("valuation_latest")
    path = DATA_DIR / "site" / "value_he.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(v), encoding="utf-8")
    log.info("Value page: %s (%d stocks, %.1f MB)", path, len(v), path.stat().st_size / 1e6)
    return str(path)
