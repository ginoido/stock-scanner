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
        return old
    new = entries(v, date, _last_trading_day())
    j = pd.concat([old, new], ignore_index=True) if len(old) else new
    store.save_table(j, TABLE)
    log.info("Journal: %s written, %d stocks (%d cheap); %d days in the journal",
             date.date(), len(new), int(new["decision"].eq("cheap").sum()), j["date"].nunique())
    return j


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
    return f"{x * 100:+.1f}%" if sign else f"{x * 100:.0f}%"


def _cls(x):
    return "" if x is None or pd.isna(x) or abs(x) < 5e-4 else ("pos" if x > 0 else "neg")


def render(f: pd.DataFrame) -> str:
    from .macro_page import CSS
    from .value_page import DECISION_HE, EXTRA_CSS
    dec = dict(DECISION_HE, gone="יצאה מהרשימה")
    days = sorted(f["date"].unique())
    first, last = pd.Timestamp(days[0]), pd.Timestamp(days[-1])
    lp = pd.Timestamp(f["last_price_date"].max())
    ep = cheap_episodes(f)
    ch = changes(f)
    n_ep = len(ep)
    followed = ep[ep["days_followed"] > 0]
    avg = followed["ret"].mean() if len(followed) else np.nan
    spy = followed["spy_ret"].mean() if len(followed) else np.nan
    beat = followed["beat_spy"].mean() if len(followed) else np.nan
    reached = int(ep["reached"].sum())
    cards = (f'<div class="cnt"><div class="num"><b>{len(days)}</b><span>ימים ביומן</span></div>'
             f'<div class="num"><b>{n_ep}</b><span>מניות שסומנו "זולות"</span></div>'
             f'<div class="num"><b class="{_cls(avg)}">{_pct(avg)}</b><span>תשואה ממוצעת מאז</span></div>'
             f'<div class="num"><b class="{_cls(spy)}">{_pct(spy)}</b><span>S&amp;P 500 באותם ימים</span></div>'
             f'<div class="num"><b>{_pct(beat, False)}</b><span>ניצחו את S&amp;P 500</span></div>'
             f'<div class="num"><b>{reached}</b><span>הגיעו לשווי</span></div></div>')
    rows = []
    for _, r in ep.iterrows():
        rows.append(
            f'<tr><td><bdi>{esc(r["ticker"])}</bdi></td><td><bdi>{esc(str(r["name"])[:32])}</bdi></td>'
            f'<td>{pd.Timestamp(r["date"]):%d/%m/%Y}</td><td>{r["price"]:,.2f}</td><td>{r["value_ps"]:,.2f}</td>'
            f'<td>{"-" if pd.isna(r["price_now"]) else f"{r["price_now"]:,.2f}"}</td>'
            f'<td class="{_cls(r["ret"])}">{_pct(r["ret"])}</td><td class="{_cls(r["spy_ret"])}">{_pct(r["spy_ret"])}</td>'
            f'<td>{_pct(r["p12"], False)}</td>'
            f'<td>{"כן, אחרי " + str(int(r["days_to_reach"])) + " ימים" if r["reached"] else "עדיין לא"}</td>'
            f'<td>{dec.get(r["decision_now"], r["decision_now"])}</td></tr>')
    tbl = ('<div class="scroll"><table class="tbl"><thead><tr><th>סימול</th><th>חברה</th><th>סומנה זולה</th>'
           '<th>מחיר אז</th><th>שווי אז</th><th>מחיר היום</th><th>שינוי</th><th>S&amp;P 500</th>'
           '<th>סיכוי שנתנו (שנה)</th><th>הגיעה לשווי?</th><th>היום</th></tr></thead><tbody>'
           + "".join(rows) + '</tbody></table></div>')
    if len(ch):
        chg = "<ul>" + "".join(f'<li><bdi>{esc(r["ticker"])}</bdi> ({esc(str(r["name"])[:30])}): '
                               f'{dec.get(r["before"], r["before"])} ← {dec.get(r["after"], r["after"])}</li>'
                               for _, r in ch.iterrows()) + "</ul>"
    else:
        chg = '<p class="sub">אין שינויים ביום האחרון (או שיש ביומן רק יום אחד).</p>'
    checks = []
    for m in CHECK_MONTHS:
        cc = chance_check(f, m)
        due = first + pd.DateOffset(months=m)
        if not cc:
            checks.append(f'<li><b>{m} חודשים:</b> מוקדם מדי. הבדיקה הראשונה ב-{due:%d/%m/%Y}.</li>')
        else:
            checks.append(f'<li><b>{m} חודשים:</b> ' + "; ".join(
                f'נתנו {c["pred"] * 100:.0f}%, הגיעו {c["actual"] * 100:.0f}% ({c["n"]} מקרים)' for c in cc) + '</li>')
    return "".join([
        '<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>בקרה ומעקב</title>'
        f'<style>{CSS}{EXTRA_CSS}.pos{{color:#1a7f37}}.neg{{color:#c62828}}</style></head><body><main>',
        '<h1>בקרה ומעקב: האם המערכת צודקת?</h1>',
        f'<p class="lead">יומן התחזיות: כל יום נרשם מה המערכת אמרה על כל מניה, ולא משנים אותו אחר כך. '
        f'מכאן בודקים מה קרה באמת. היומן מ-{first:%d/%m/%Y} עד {last:%d/%m/%Y} (שיטה {METHOD}), '
        f'מחירים עד {lp:%d/%m/%Y}.</p>',
        cards,
        '<h2>כל מניה שסומנה "זולה"</h2><p class="sub">מהיום הראשון שבו סומנה זולה, עד היום. '
        'השינוי לפי מחירים מתואמים לדיבידנדים ולפיצולים.</p>', tbl,
        '<h2>שינויים ביום האחרון</h2>', chg,
        '<h2>בדיקת הסיכוי: נתנו X%, כמה באמת הגיעו?</h2><ul>', "".join(checks), '</ul>',
        '<details open><summary>הערות כנות</summary><ul>'
        '<li>ימים ספורים לא אומרים כלום: תנודה של כמה אחוזים היא רעש. הבדיקה מתחילה להיות משמעותית אחרי כמה חודשים, '
        'והבדיקה של הסיכוי רק אחרי שנה.</li>'
        '<li>הבדיקה כאן נקייה: התחזית נרשמה לפני שהמחיר זז, ואין אפשרות "להציץ" לעתיד (בבדיקה על העבר יש תמיד סכנה כזאת).</li>'
        '<li>שינוי בשיטה יירשם ביומן (גרסת השיטה בכל שורה), כדי שנדע איזו גרסה צדקה.</li>'
        '<li>"הגיעה לשווי": סגירה יומית אחת לפחות במחיר השווי שנתנו באותו יום.</li></ul></details>',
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
