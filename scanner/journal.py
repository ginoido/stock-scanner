"""Prediction journal and the control page (user 2026-12-16: "a control
page: the prediction journal, tracking of the stocks shown as cheap, and
whether the system is right over time").

Every day (`daily`, after the value page) the system writes down what it
said about every valued stock: decision, certainty, price, value per
share, the chance to reach the value in 12 / 24 months and the expected
months. Nothing in the journal is ever changed afterwards: it is the
honest, look-ahead-free test of the system.

`score` follows every entry with the real prices (split / dividend
adjusted closes): return since the entry, the S&P 500 (SPY) over the same
days, the median valued stock of the same day, and whether the price has
reached the value (and after how many days).

Page `data/site/control_he.html`: the stocks the system called cheap and
how they did since, today's changes, and the check of the chances (once
entries are 12 months old).

The journal starts on 2026-12-16 (method v5.2 after the full control):
the daily valuations stored in R2 before were made with older versions
of the method and are not a fair test of this one.

    python -m scanner journal [record|score|page|all]
"""
from __future__ import annotations

import html
import json
import logging

import numpy as np
import pandas as pd

from . import store
from .settings import DATA_DIR

log = logging.getLogger(__name__)
esc = html.escape

TABLE = "journal"
METHOD = "5.2"                 # valuation method version of the entries
START = pd.Timestamp("2026-12-16")
CHECK_MONTHS = (12, 24)        # the chance is checked once entries are this old

COLS = {"decision": "decision", "certainty_grade": "grade", "price": "price",
        "value_per_share_weighted": "value_ps", "value_gap": "gap",
        "p_reach_final_12m": "p12", "p_reach_final_24m": "p24",
        "analog_months_median": "months", "period_end": "period_end"}


def _last_trading_day() -> pd.Timestamp:
    p = store.load_table("prices_benchmarks", columns=["date", "ticker"])
    return pd.Timestamp(p.loc[p["ticker"].astype(str).eq("SPY"), "date"].max())


def entries(v: pd.DataFrame, date: pd.Timestamp, price_date: pd.Timestamp) -> pd.DataFrame:
    """The journal rows of one day: every stock with a value."""
    v = v[v["value_per_share_weighted"].notna() & (v["price"] > 0)]
    e = v[["cik", "ticker", "name", "sector"] + list(COLS)].rename(columns=COLS)
    e.insert(0, "date", date)
    e["price_date"] = price_date
    e["method"] = METHOD
    e["ticker"] = e["ticker"].astype(str)
    return e.reset_index(drop=True)


def record() -> pd.DataFrame:
    """Append today's entries. A day already written is never rewritten
    (the journal must not change after the fact)."""
    v = store.load_table("valuation_latest")
    date = pd.Timestamp(v["as_of"].iloc[0]).normalize() if "as_of" in v else pd.Timestamp.today().normalize()
    if date < START:
        log.info("Journal starts on %s", START.date())
        return pd.DataFrame()
    old = store.load_table(TABLE) if store.has_table(TABLE) else pd.DataFrame()
    if len(old) and (old["date"] == date).any():
        log.info("Journal: %s already written (kept as it was)", date.date())
        if not store.has_table(SIG_TABLE) or not (store.load_table(SIG_TABLE)["date"] == date).any():
            record_signals(old[old["date"] == date], date)
        return old
    new = entries(v, date, _last_trading_day())
    record_signals(new, date)
    j = pd.concat([old, new], ignore_index=True) if len(old) else new
    store.save_table(j, TABLE)
    log.info("Journal: %s written, %d stocks (%d cheap); %d days in the journal",
             date.date(), len(new), int(new["decision"].eq("cheap").sum()), j["date"].nunique())
    return j


# ---------------------------------------------------------------- side signals (tracked, not used)
# Ideas tested on the past (2026-12-16, docs/rules_valuation_he.md): insider buying and
# earnings surprises; analyst revisions have no history, so they are recorded from now on.
SIG_TABLE = "journal_signals"
INSIDER_DAYS = 90
INSIDER_MIN = 50_000           # open-market buys (code P) of at least $50k in the last 90 days
SURPRISE_DAYS = 120


def signals(e: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    """Per journal row: insider buys (90 days), last earnings surprise, analyst
    estimate revisions (Yahoo, this year's EPS, last 30 days)."""
    out = e[["date", "cik", "ticker"]].copy()
    try:
        i = pd.read_parquet(store.table_path("sec_insider_transactions"),
                            columns=["trans_code", "trans_shares", "trans_pricepershare",
                                     "filing_date", "issuercik", "rptownercik"])
        i = i[i["trans_code"].eq("P")]
        i = i[(pd.to_datetime(i["filing_date"]) > date - pd.Timedelta(days=INSIDER_DAYS))
              & (pd.to_datetime(i["filing_date"]) <= date)]
        i["cik"] = pd.to_numeric(i["issuercik"], errors="coerce")
        i["v"] = i["trans_shares"] * i["trans_pricepershare"]
        g = i.groupby("cik").agg(insider_buy_90d=("v", "sum"), insider_buyers_90d=("rptownercik", "nunique"))
        out = out.join(g, on="cik")
    except Exception as ex:  # noqa: BLE001
        log.warning("Journal signals: insider data unavailable (%s)", ex)
    if store.has_table("yahoo_earnings_dates"):
        d = store.load_table("yahoo_earnings_dates").dropna(subset=["Surprise(%)"])
        d["rd"] = pd.to_datetime(d["Earnings Date"], utc=True).dt.tz_localize(None).dt.normalize()
        d = d[(d["rd"] <= date) & (d["rd"] > date - pd.Timedelta(days=SURPRISE_DAYS))]
        d = d.sort_values("rd").groupby("ticker").tail(1)
        d = d.rename(columns={"Surprise(%)": "surprise_pct", "rd": "surprise_date"})
        d["ticker"] = d["ticker"].astype(str)
        out = out.merge(d[["ticker", "surprise_pct", "surprise_date"]], on="ticker", how="left")
    if store.has_table("yahoo_eps_revisions"):
        r = store.load_table("yahoo_eps_revisions")
        r = r[r["period"].eq("0y")].rename(columns={"upLast30days": "rev_up_30d", "downLast30days": "rev_down_30d"})
        r["ticker"] = r["ticker"].astype(str)
        out = out.merge(r[["ticker", "rev_up_30d", "rev_down_30d"]], on="ticker", how="left")
    return out


def record_signals(e: pd.DataFrame, date: pd.Timestamp) -> None:
    old = store.load_table(SIG_TABLE) if store.has_table(SIG_TABLE) else pd.DataFrame()
    if len(old) and (old["date"] == date).any():
        return
    new = signals(e, date)
    store.save_table(pd.concat([old, new], ignore_index=True) if len(old) else new, SIG_TABLE)


# ---------------------------------------------------------------- following the entries

def _prices(tickers: set[str], since: pd.Timestamp) -> pd.DataFrame:
    p = store.load_table("prices_daily", columns=["date", "ticker", "adj_close"])
    p = p[p["ticker"].astype(str).isin(tickers) & (p["date"] >= since)]
    b = store.load_table("prices_benchmarks", columns=["date", "ticker", "adj_close"])
    b = b[b["ticker"].astype(str).eq("SPY") & (b["date"] >= since)]
    p = pd.concat([p, b], ignore_index=True)
    p["ticker"] = p["ticker"].astype(str)
    return p.dropna(subset=["adj_close"]).sort_values(["ticker", "date"])


def follow(j: pd.DataFrame, p: pd.DataFrame) -> pd.DataFrame:
    """Per journal row: return since the entry, SPY over the same days,
    beat the median stock of the same day, reached the value and when."""
    j = j.copy()
    wide = p.pivot_table(index="date", columns="ticker", values="adj_close").sort_index()
    if not len(wide):
        return j.assign(ret=np.nan, spy_ret=np.nan, reached=False, reach_date=pd.NaT, days_followed=0)
    last = wide.index.max()
    idx = wide.index
    pos = idx.searchsorted(pd.to_datetime(j["price_date"]), side="right") - 1   # entry = close of price_date
    ok = pos >= 0
    entry = np.full(len(j), np.nan)
    now = np.full(len(j), np.nan)
    reach_date = np.full(len(j), np.datetime64("NaT"), dtype="datetime64[ns]")
    target = (j["value_ps"] / j["price"]).to_numpy()        # the rise needed, split-safe
    days = idx.to_numpy()
    for tk, rows in j.groupby("ticker").indices.items():   # positions of the ticker's entries
        if tk not in wide:
            continue
        vals = wide[tk].to_numpy(dtype=float)
        good = ~np.isnan(vals)
        if not good.any():
            continue
        r = rows[ok[rows]]
        r = r[~np.isnan(vals[pos[r]])]
        if not len(r):
            continue
        e = vals[pos[r]]
        entry[r] = e
        now[r] = vals[good][-1]
        # first close after the entry at or above the value (one matrix per ticker)
        later = np.arange(len(vals))[None, :] > pos[r][:, None]
        with np.errstate(invalid="ignore"):
            hit = later & (vals[None, :] / e[:, None] >= target[r][:, None]) & (target[r][:, None] > 1)
        any_hit = hit.any(axis=1)
        reach_date[r[any_hit]] = days[hit[any_hit].argmax(axis=1)]
    spy = wide["SPY"] if "SPY" in wide else pd.Series(np.nan, index=idx)
    spy_entry = np.where(ok, spy.to_numpy()[pos.clip(0)], np.nan)
    j["ret"] = now / entry - 1
    j["spy_ret"] = spy.dropna().iloc[-1] / spy_entry - 1 if spy.notna().any() else np.nan
    j["median_ret"] = j.groupby("date")["ret"].transform("median")
    j["beat_spy"] = (j["ret"] > j["spy_ret"]).where(j["ret"].notna())
    j["beat_median"] = (j["ret"] > j["median_ret"]).where(j["ret"].notna())
    j["reach_date"] = reach_date
    j["reached"] = j["reach_date"].notna()
    j["days_to_reach"] = (j["reach_date"] - pd.to_datetime(j["price_date"])).dt.days
    j["days_followed"] = (last - pd.to_datetime(j["price_date"])).dt.days
    j["last_price_date"] = last
    return j


def score() -> pd.DataFrame:
    if not store.has_table(TABLE):
        return pd.DataFrame()
    j = store.load_table(TABLE)
    p = _prices(set(j["ticker"]), pd.to_datetime(j["price_date"]).min() - pd.Timedelta(days=7))
    f = follow(j, p)
    store.save_table(f, "journal_followed")
    log.info("Journal followed: %d entries, last price %s", len(f),
             f["last_price_date"].max().date() if len(f) else "-")
    return f


# ---------------------------------------------------------------- summaries

def cheap_episodes(f: pd.DataFrame) -> pd.DataFrame:
    """Every stock the system called cheap: from its FIRST cheap day,
    followed to today; its decision today."""
    last_day = f["date"].max()
    today = f[f["date"] == last_day].set_index("ticker")
    c = f[f["decision"].eq("cheap")].sort_values("date").groupby("ticker").first().reset_index()
    c["days_cheap"] = c["ticker"].map(f[f["decision"].eq("cheap")].groupby("ticker")["date"].nunique())
    c["decision_now"] = c["ticker"].map(today["decision"]).fillna("gone")
    c["price_now"] = c["price"] * (1 + c["ret"])
    return c.sort_values(["date", "ticker"], ascending=[False, True])


def changes(f: pd.DataFrame) -> pd.DataFrame:
    """Stocks that entered or left "cheap" on the last journal day."""
    days = sorted(f["date"].unique())
    if len(days) < 2:
        return pd.DataFrame(columns=["ticker", "name", "before", "after"])
    a = f[f["date"] == days[-2]].set_index("ticker")["decision"]
    b = f[f["date"] == days[-1]].set_index("ticker")["decision"]
    both = pd.concat([a.rename("before"), b.rename("after")], axis=1).fillna("gone")
    ch = both[(both["before"] != both["after"]) & (both["before"].eq("cheap") | both["after"].eq("cheap"))]
    names = f.drop_duplicates("ticker", keep="last").set_index("ticker")["name"]
    return ch.assign(name=names.reindex(ch.index)).reset_index().rename(columns={"index": "ticker"})


def chance_check(f: pd.DataFrame, months: int) -> list[dict]:
    """Predicted chance vs the share that reached the value, for entries
    at least `months` old (by bands of the prediction)."""
    col = "p12" if months == 12 else "p24"
    old = f[(f["days_followed"] >= months * 30.4) & f[col].notna()]
    if not len(old):
        return []
    bands = pd.cut(old[col], [0, .1, .2, .3, .5, .7, 1.0], include_lowest=True)
    # reached within the horizon
    inside = old["reached"] & (old["days_to_reach"] <= months * 30.4)
    g = pd.DataFrame({"band": bands, "pred": old[col], "hit": inside}).groupby("band", observed=True)
    return [{"band": str(k), "n": int(len(x)), "pred": float(x["pred"].mean()), "actual": float(x["hit"].mean())}
            for k, x in g]


# ---------------------------------------------------------------- page

def _pct(x, sign=True):
    if x is None or pd.isna(x):
        return "-"
    return f'<bdi dir="ltr">{x * 100:+.1f}%</bdi>' if sign else f"{x * 100:.0f}%"


def _cls(x):
    return "" if x is None or pd.isna(x) or abs(x) < 5e-4 else ("pos" if x > 0 else "neg")


LIST_CSS = """
main{max-width:900px}
.top{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}
.lst details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:4px 0;padding:0}
.lst summary{display:grid;grid-template-columns:34px 70px 1fr 90px 90px;gap:8px;align-items:center;
 padding:6px 12px;cursor:pointer;list-style:none;margin:0}
.lst summary::-webkit-details-marker{display:none}
.lst .rk{color:var(--ink2);font-size:13px} .lst .tk{font-weight:700} .lst .nm{color:var(--ink2);font-size:14px}
.lst .ch{font-weight:700;text-align:center;border-radius:8px;padding:2px 0;background:#257de022}
.lst .pc{text-align:center}
.lst .in{padding:4px 16px 14px;font-size:14px}
.lst .in table{border-collapse:collapse} .lst .in td{padding:3px 10px 3px 0}
.lst .in td:first-child{color:var(--ink2)}
.hd{display:grid;grid-template-columns:34px 70px 1fr 90px 90px;gap:8px;padding:0 12px;font-size:12px;color:var(--ink2)}
.pos{color:#1a7f37}.neg{color:#c62828}
@media (max-width:600px){.lst summary,.hd{grid-template-columns:26px 58px 1fr 70px 70px}}
"""


def _signal_text(g) -> str:
    """Side signals in plain Hebrew (information only)."""
    if g is None:
        return "-"
    parts = []
    b = g.get("insider_buy_90d")
    parts.append(f"בעלי עניין קנו ב-90 יום: {b / 1e6:,.2f} מיליון דולר ({int(g['insider_buyers_90d'])} אנשים)"
                 if pd.notna(b) and b >= INSIDER_MIN else "בעלי עניין: אין קנייה בולטת ב-90 יום")
    sp = g.get("surprise_pct")
    if pd.notna(sp):
        parts.append(f"דוח רווח אחרון: {'מעל' if sp > 0 else 'מתחת'} לתחזית ב-{abs(sp):.1f}%")
    u, d = g.get("rev_up_30d"), g.get("rev_down_30d")
    if pd.notna(u) and pd.notna(d):
        parts.append(f"אנליסטים ב-30 יום: {int(u)} העלו תחזית, {int(d)} הורידו")
    return "<br>".join(parts)


def _row_details(r, now, dec, sig=None) -> str:
    from .value_page import SECTOR_HE
    def line(k, v):
        return f"<tr><td>{k}</td><td>{v}</td></tr>"
    n = now if now is not None else {}
    reached = f"כן, אחרי {int(r['days_to_reach'])} ימים" if r["reached"] else "עדיין לא"
    rows = [
        line("ענף", esc(SECTOR_HE.get(r.get("sector"), str(r.get("sector") or "-")))),
        line("ודאות", esc(str(r.get("grade") or "-"))),
        line("סומנה זולה לראשונה", f"{pd.Timestamp(r['date']):%d/%m/%Y} ({int(r['days_cheap'])} ימים ביומן כזולה)"),
        line("מחיר", f"אז: {r['price']:,.2f}, היום: " + ("-" if pd.isna(r['price_now']) else f"{r['price_now']:,.2f}")),
        line("שינוי מאז", f'<span class="{_cls(r["ret"])}">{_pct(r["ret"])}</span>'
                          f' (S&amp;P 500 באותם ימים: <span class="{_cls(r["spy_ret"])}">{_pct(r["spy_ret"])}</span>)'),
        line("שווי למניה", f"אז: {r['value_ps']:,.2f}, היום: " + (f"{n['value_ps']:,.2f}" if pd.notna(n.get('value_ps')) else "-")),
        line("סיכוי להגיע לשווי (אז)", f"בשנה: {_pct(r['p12'], False)}, בשנתיים: {_pct(r['p24'], False)}"),
        line("סיכוי להגיע לשווי (היום)", f"בשנה: {_pct(n.get('p12'), False)}, בשנתיים: {_pct(n.get('p24'), False)}"),
        line("זמן צפוי (מקרים דומים)", "-" if pd.isna(r.get("months")) else f"כ-{r['months']:.0f} חודשים"),
        line("הגיעה לשווי?", reached),
        line("ההחלטה היום", dec.get(r["decision_now"], r["decision_now"])),
        line("סימנים נוספים (מידע בלבד)", _signal_text(sig)),
    ]
    return '<div class="in"><table>' + "".join(rows) + "</table></div>"


def render(f: pd.DataFrame) -> str:
    """A plain list: the stocks called cheap, highest chance first; a click
    opens the details (user 2026-12-16: simple at first sight)."""
    from .macro_page import CSS
    from .value_page import DECISION_HE
    dec = dict(DECISION_HE, gone="יצאה מהרשימה")
    days = sorted(f["date"].unique())
    first, last = pd.Timestamp(days[0]), pd.Timestamp(days[-1])
    lp = pd.Timestamp(f["last_price_date"].max())
    today = f[f["date"] == last].set_index("ticker")
    sg = {}
    if store.has_table(SIG_TABLE):
        st = store.load_table(SIG_TABLE)
        sg = st[st["date"] == st["date"].max()].set_index("ticker").to_dict("index")
    ep = cheap_episodes(f)
    ep["p12_now"] = ep["ticker"].map(today["p12"])
    ep["sort"] = ep["p12_now"].fillna(ep["p12"])
    still = ep[ep["decision_now"].eq("cheap")].sort_values("sort", ascending=False)
    left = ep[~ep["decision_now"].eq("cheap")].sort_values("sort", ascending=False)
    followed = ep[ep["days_followed"] > 0]
    avg = followed["ret"].mean() if len(followed) else np.nan
    spy = followed["spy_ret"].mean() if len(followed) else np.nan
    top = (f'<div class="top"><div class="num"><b>{len(ep)}</b><span>מניות שסומנו "זולות"</span></div>'
           f'<div class="num"><b class="{_cls(avg)}">{_pct(avg)}</b><span>שינוי ממוצע מאז</span></div>'
           f'<div class="num"><b class="{_cls(spy)}">{_pct(spy)}</b><span>S&amp;P 500 באותם ימים</span></div>'
           f'<div class="num"><b>{int(ep["reached"].sum())}</b><span>הגיעו לשווי</span></div></div>')

    def items(df, start=1):
        out = []
        for n, (_, r) in enumerate(df.iterrows(), start):
            now = today.loc[r["ticker"]].to_dict() if r["ticker"] in today.index else None
            ch = r["p12_now"] if pd.notna(r["p12_now"]) else r["p12"]
            out.append(f'<details><summary><span class="rk">{n}</span><span class="tk"><bdi>{esc(r["ticker"])}</bdi></span>'
                       f'<span class="nm"><bdi>{esc(str(r["name"])[:40])}</bdi></span>'
                       f'<span class="ch">{_pct(ch, False)}</span>'
                       f'<span class="pc {_cls(r["ret"])}">{_pct(r["ret"])}</span></summary>'
                       + _row_details(r, now, dec, sg.get(r["ticker"])) + '</details>')
        return "".join(out)

    hd = ('<div class="hd"><span>#</span><span>סימול</span><span>חברה</span>'
          '<span style="text-align:center">סיכוי בשנה</span><span style="text-align:center">שינוי מאז</span></div>')
    ch = changes(f)
    chg = ("<ul>" + "".join(f'<li><bdi>{esc(r["ticker"])}</bdi> ({esc(str(r["name"])[:30])}): '
                            f'{dec.get(r["before"], r["before"])} ← {dec.get(r["after"], r["after"])}</li>'
                            for _, r in ch.iterrows()) + "</ul>") if len(ch) else \
        '<p class="sub">אין שינויים ביום האחרון.</p>'
    checks = []
    for m in CHECK_MONTHS:
        cc = chance_check(f, m)
        due = first + pd.DateOffset(months=m)
        checks.append(f'<li><b>{m} חודשים:</b> מוקדם מדי. הבדיקה הראשונה ב-{due:%d/%m/%Y}.</li>' if not cc else
                      f'<li><b>{m} חודשים:</b> ' + "; ".join(
                          f'נתנו {c["pred"] * 100:.0f}%, הגיעו {c["actual"] * 100:.0f}% ({c["n"]} מקרים)' for c in cc) + '</li>')
    return "".join([
        '<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>בקרה ומעקב</title>'
        f'<style>{CSS}{LIST_CSS}</style></head><body><main>',
        '<h1>בקרה ומעקב: האם המערכת צודקת?</h1>',
        f'<p class="lead">המניות שהמערכת סימנה "זולות", מהסיכוי הגבוה לנמוך. לחיצה על מניה פותחת את הפרטים. '
        f'יומן מ-{first:%d/%m/%Y}, מחירים עד {lp:%d/%m/%Y}.</p>',
        top, '<h2>זולות היום</h2>', hd, f'<div class="lst">{items(still)}</div>',
        (f'<h2>יצאו מ"זולה"</h2>{hd}<div class="lst">{items(left)}</div>' if len(left) else ""),
        '<details><summary><b>שינויים ביום האחרון</b></summary>', chg, '</details>',
        '<details><summary><b>בדיקת הסיכוי: נתנו X%, כמה באמת הגיעו?</b></summary><ul>', "".join(checks), '</ul></details>',
        '<details><summary><b>הערות כנות</b></summary><ul>'
        '<li>כל יום נרשם מה המערכת אמרה, ולא משנים את זה אחר כך: בדיקה בלי "הצצה" לעתיד.</li>'
        '<li>ימים ספורים הם רעש. משמעות אמיתית אחרי כמה חודשים; בדיקת הסיכוי אחרי שנה.</li>'
        '<li>"הגיעה לשווי" = סגירה יומית אחת לפחות במחיר השווי שנתנו באותו יום (מחירים מתואמים לדיבידנדים ולפיצולים).</li>'
        f'<li>גרסת השיטה נרשמת בכל שורה (היום {METHOD}).</li>'
        '<li>"סימנים נוספים" נבדקו על העבר: קניית בעלי עניין ודוח מעל התחזית עזרו מעט לכלל המניות '
        '(כ-2 עד 6 נקודות), אבל לא בעקביות בין המניות הזולות, ולכן הם לא משנים את הסיכוי. '
        'שינויי תחזיות של אנליסטים: אין להם היסטוריה, לכן הם נרשמים מהיום כדי לבדוק בהמשך.</li>'
        '<li>נתוני קניית בעלי עניין מגיעים מ-SEC פעם ברבעון, ולכן יכולים לפגר עד שלושה חודשים.</li></ul></details>',
        '</main></body></html>'])


def page() -> str:
    f = store.load_table("journal_followed") if store.has_table("journal_followed") else score()
    path = DATA_DIR / "site" / "control_he.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not len(f):
        log.info("Journal empty: no control page")
        return ""
    path.write_text(render(f), encoding="utf-8")
    log.info("Control page: %s", path)
    return str(path)


def run(action: str | None = "all") -> None:
    action = action or "all"
    if action in ("record", "all"):
        record()
    if action in ("score", "all"):
        score()
    if action in ("page", "all"):
        page()
