"""Turns raw SEC facts into clean financial statements per company and quarter.

Outputs two tables with one row per (company, fiscal period end):
  fundamentals_pit     values exactly as first published, and only those
                       that were public by `available_date` (for backtests)
  fundamentals_latest  most recent values, including later restatements
                       (for today's analysis)

Columns:
  q_<item>    the quarter's flow (income / cash flow items)
  ttm_<item>  trailing twelve months (sum of 4 quarters, or the fiscal year)
  <item>      balance sheet value at period end
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import yaml

from .settings import CONFIG_DIR
from . import store

log = logging.getLogger(__name__)

KEYS = ["cik", "item"]
# History of companies that got a new CIK (predecessors), filings companyfacts
# leaves out (instances), foreign interim results read from 6-K text (interim),
# IFRS lease payments from SEC's rendered cash-flow page (rpages)
EXTRA_FACT_TABLES = ["sec_facts_interim", "sec_facts_instances", "sec_facts_rpages",
                     "sec_facts_predecessors", "sec_facts_eodhd", "sec_facts_custom_da",
                     "sec_facts_yahoo", "sec_facts_extra"]
FACT_COLUMNS = ["cik", "taxonomy", "concept", "unit", "val", "start", "end", "fp", "form", "filed"]
# A value first published more than this many days after the period's own
# report is not treated as known on the report date (strict point-in-time).
PIT_GRACE_DAYS = 10
PARTIAL_SHARE = 0.70   # `pick: first_unless_partial`: first < 70% of another = partial
# concepts that count only next to another concept of the same item and
# period (2026-12-14: lessors' lease income replaces partial contract
# revenue - Camden - but alone it made bank / utility "revenue" a sliver)
SECONDARY_ONLY = {"OperatingLeaseLeaseIncome"}
# current debt lines: when a report gives one of them, the other is not
# taken from an older report (long-term debt is carried: T-Mobile and Con
# Edison tag it only in the annual report)
DEBT_GROUP = ["debt_current", "short_term_borrowings"]
NO_CARRY = {"ttm_revenue", "ttm_net_income", "ttm_net_income_common", "ttm_operating_cash_flow",
            "ttm_operating_income", "ttm_pretax_income", "ttm_gross_profit", "ttm_eps_diluted",
            "ttm_eps_basic"}


def line_items() -> pd.DataFrame:
    with open(CONFIG_DIR / "line_items.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    rows = []
    for item, spec in cfg.items():
        for priority, full in enumerate(spec["concepts"]):
            taxonomy, concept = full.split(":", 1)
            rows.append({"item": item, "kind": spec["kind"], "unit_kind": spec["unit"],
                         "pick": spec.get("pick", "first"),
                         "taxonomy": taxonomy, "concept": concept, "priority": priority})
    return pd.DataFrame(rows)


CURRENCY_WINDOW_DAYS = 400


def reporting_currency(facts: pd.DataFrame) -> pd.Series:
    """Each company's reporting currency = the most used money unit in its
    filings of the last CURRENCY_WINDOW_DAYS before its newest filing. Not
    over all history: a company that switched currency (Diageo GBP -> USD,
    JOYY CNY -> USD, Constellium EUR -> USD...) would otherwise keep the old
    one and lose every new number. Older facts in the old currency are then
    not used (recent filings restate the comparative years)."""
    money = facts[~facts["unit"].str.contains("/", regex=False) &
                  ~facts["unit"].isin(["shares", "pure"])]
    if "filed" in money:
        newest = money.groupby("cik")["filed"].transform("max")
        recent = money[money["filed"] >= newest - pd.Timedelta(days=CURRENCY_WINDOW_DAYS)]
        money = pd.concat([recent, money[~money["cik"].isin(recent["cik"])]])
    return money.groupby("cik")["unit"].agg(lambda s: s.value_counts().index[0])


def convert_switched_currency(f: pd.DataFrame, currency: pd.Series) -> pd.DataFrame:
    """Companies that switched reporting currency (Diageo GBP -> USD, YPF
    ARS -> USD...) keep their history: money facts in the old currency are
    converted at the rate of the period's end date (an approximation for
    flows), only for periods that have no figure in the new currency."""
    money = (f["unit_kind"] == "money") & f["unit"].str.fullmatch(r"[A-Z]{3}") & (f["unit"] != f["currency"])
    if not money.any():
        return f
    # only companies whose most used currency over all history differs from
    # today's (a real switch), not companies with a few foreign-currency
    # facts (a euro bond tagged in EUR)
    m_all = f[(f["unit_kind"] == "money") & f["unit"].str.fullmatch(r"[A-Z]{3}")]
    allmode = m_all.groupby("cik")["unit"].agg(lambda u: u.value_counts().index[0])
    switched = allmode[allmode != currency.reindex(allmode.index)].index
    old = f[money & f["cik"].isin(switched)]
    if old.empty:
        return f
    try:
        from . import fx
        rates = fx.usd_rates()
    except Exception as e:  # no FX data yet (first build): skip
        log.warning("Currency history not converted: %s", e)
        return f
    conv = fx.rate_on(rates, old["unit"], old["end"]) / fx.rate_on(rates, old["currency"], old["end"])
    old = old.assign(val=old["val"] * conv, unit=old["currency"]).dropna(subset=["val"])
    key = ["cik", "concept", "start", "end"]
    have = f.loc[~money, key].drop_duplicates()
    old = old.merge(have.assign(_have=True), on=key, how="left")
    old = old[old["_have"].isna()].drop(columns="_have")
    log.info("Facts converted from a previous reporting currency: %d (%d companies)",
             len(old), old["cik"].nunique())
    return pd.concat([f[~(money & f["cik"].isin(switched))], old], ignore_index=True)


def _select_units(f: pd.DataFrame) -> pd.DataFrame:
    cur = f["currency"]
    ok = ((f["unit_kind"] == "money") & (f["unit"] == cur)) | \
         ((f["unit_kind"] == "shares") & (f["unit"] == "shares")) | \
         ((f["unit_kind"] == "per_share") & (f["unit"] == cur + "/shares"))
    anyu = f[f["unit_kind"] == "any"]
    if not anyu.empty:  # keep each company's most used unit for that item
        mode = anyu.groupby(KEYS)["unit"].agg(lambda s: s.value_counts().index[0]).rename("mode_unit")
        anyu = anyu.join(mode, on=KEYS)
        anyu = anyu[anyu["unit"] == anyu["mode_unit"]].drop(columns="mode_unit")
    return pd.concat([f[ok], anyu], ignore_index=True)


def _versions(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Best concept per period, then its first-published and latest values.
    Best = first in the configured order, or for `pick: largest` items the
    concept with the largest value in that period."""
    if "pick" in df and (df["pick"] == "largest").any():
        largest = df["pick"] == "largest"
        # rank concepts by their (first published) value, largest first
        first_val = df.sort_values("filed").groupby(by + ["concept"])["val"].transform("first")
        df = df.assign(priority=df["priority"].where(~largest, -first_val.abs()))
    if "concept" in df and df["concept"].astype(str).isin(SECONDARY_ONLY).any():
        # a part of revenue that may only replace a smaller first concept,
        # never stand alone (banks' and utilities' lease income is a sliver)
        sec_ = df["concept"].astype(str).isin(SECONDARY_ONLY)
        others = df.assign(_o=~sec_).groupby(by)["_o"].transform("any")
        # and never a value 10x the company's usual one for that concept
        # (Investar: lease income "$85B" for one quarter, ~$0.1M otherwise)
        med = df["val"].abs().where(sec_).groupby([df["cik"], df["concept"].astype(str)]).transform("median")
        df = df[~sec_ | (others & (df["val"].abs() <= 10 * med))]
    if "pick" in df and (df["pick"] == "first_unless_partial").any():
        # 2026-12-07 (revenue): the first concept, unless another concept of
        # the same period is much larger - then the first one holds only a
        # part (Autohome "Revenues" RMB 0.33B vs contract revenue 6.45B;
        # BlackRock 12.8B vs 20.4B; Flowserve 0): take the largest
        fp_ = df["pick"] == "first_unless_partial"
        sub = df[fp_]
        fv = sub.sort_values("filed").groupby(by + ["concept"])["val"].transform("first").abs()
        # revenue including excise / sales taxes is never "the larger total"
        # (Philip Morris: ~2x net revenue)
        gross = sub["concept"].astype(str).str.contains("IncludingAssessedTax")
        cand = fv.where(~gross)
        top = sub.assign(_fv=fv, _cand=cand).sort_values("priority").groupby(by)
        first_v = top["_fv"].transform("first")
        max_v = top["_cand"].transform("max")
        partial = first_v < PARTIAL_SHARE * max_v
        new_pri = sub["priority"].where(~partial, (-cand).where(~gross, np.inf))
        df = df.assign(priority=df["priority"].astype(float))
        df.loc[fp_, "priority"] = new_pri.astype(float)
    df = df.sort_values(by + ["priority", "filed"])
    best = df.groupby(by)["priority"].transform("min")
    df = df[df["priority"] == best]
    g = df.groupby(by, sort=False)
    out = g.agg(val=("val", "first"), filed=("filed", "first"),
                val_latest=("val", "last"), filed_latest=("filed", "last"),
                fp=("fp", "first")).reset_index()
    return out


def period_type(days: pd.Series) -> pd.Series:
    return pd.Series(np.select(
        # 52/53-week years: quarters of 12-16 weeks (PepsiCo's Q4 is 16
        # weeks = 112 days), halves of 24-28, nine months of 36-40 weeks
        [days.between(80, 115), days.between(165, 197), days.between(250, 287),
         days.between(350, 380), days.between(381, 500)], ["Q", "H", "9M", "FY", "TP"],
        default=""), index=days.index)


ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT", "10-KT/A", "20-F", "20-F/A", "40-F", "40-F/A"}
QUARTERLY_FORMS = {"10-Q", "10-Q/A"}


def drop_tagging_errors(fl: pd.DataFrame) -> pd.DataFrame:
    """A full-year value from a 10-Q never replaces the annual report's
    value of the same concept and period (2026-12-13 control): some 10-Qs
    tag a quarter's number with last year's full-year dates (Comfort
    Systems' Q1 2026 10-Q: "2025 revenue" = Q1 2025's $1.83B vs the 10-K's
    $9.10B), and as the newest filing it won -> Q4 revenue -$4.6B. 261
    such cases in 101 companies. A 10-Q full-year value is kept only when
    no annual report gives that period."""
    if "form" not in fl:
        return fl
    form = fl["form"].astype(str)
    fy = fl["ptype"] == "FY"
    key = ["cik", "concept", "start", "end"]
    has_annual = fl[fy & form.isin(ANNUAL_FORMS)][key].drop_duplicates().assign(_ann=True)
    q = fl[fy & form.isin(QUARTERLY_FORMS)][key].merge(has_annual, on=key, how="left")
    drop = pd.Series(False, index=fl.index)
    drop.loc[fl.index[fy & form.isin(QUARTERLY_FORMS)]] = q["_ann"].fillna(False).astype(bool).to_numpy()
    if drop.any():
        log.info("Full-year values from 10-Qs dropped (annual report has the period): %d", int(drop.sum()))
    fl = fl[~drop]
    # More generally, a 10-Q holds its own period and the same period a year
    # earlier. A value it gives for another period that is a COPY of one of
    # its own-period values (H&R Block's Jul-Sep 2026 10-Q: the quarter's
    # loss -$188M also tagged as Jan-Mar 2026, where the 10-Q of that
    # quarter said +$848M) is a tagging error and does not replace what
    # another report gives. Other values for other periods are kept: they
    # are mostly restated earlier quarters (6,977 such values differed from
    # the original report; a first, wider rule dropped them all).
    qf = form.reindex(fl.index).isin(QUARTERLY_FORMS)
    if qf.any():
        filing = ["cik", "form", "filed"]
        q = fl[qf]
        rep_end = q.groupby(filing, observed=True)["end"].transform("max")
        tol = pd.Timedelta(days=20)
        own = ((q["end"] - rep_end).abs() <= tol) | \
            ((q["end"] - (rep_end - pd.DateOffset(years=1))).abs() <= tol)
        fc = filing + ["concept"]
        own_vals = q[own][fc + ["val"]].drop_duplicates().assign(_copy=True)
        odd = q[~own].reset_index().merge(own_vals, on=fc + ["val"], how="inner")["index"]
        odd = pd.Series(fl.index.isin(odd), index=fl.index)
        n_ok = (~odd).groupby([fl[k] for k in key], observed=True).transform("sum")
        bad = odd & (n_ok > 0)
        if bad.any():
            log.info("10-Q copies of own-period values tagged to another period dropped: %d",
                     int(bad.sum()))
            fl = fl[~bad]
    # A "quarter" equal to the full year ending the same day, when the same
    # fiscal year already has a non-zero earlier part, is a tagging error
    # (NiSource's 2025 10-K: Oct-Dec revenue = the year's $6.52B -> TTM
    # revenue double). The quarter is then derived from year-to-date values.
    fyr = fl[fl["ptype"] == "FY"][["cik", "concept", "start", "end", "val"]].rename(
        columns={"start": "fy_start", "val": "fy_val"}).drop_duplicates()
    qr = fl[fl["ptype"] == "Q"][["cik", "concept", "end", "val"]].reset_index()
    hit = qr.merge(fyr, on=["cik", "concept", "end"])
    hit = hit[(hit["val"] == hit["fy_val"]) & (hit["fy_val"] != 0)]
    if len(hit):
        part = fl[["cik", "concept", "start", "end", "val"]].rename(
            columns={"start": "fy_start", "end": "p_end", "val": "p_val"})
        part = part[part["p_val"] != 0]
        chk = hit.merge(part, on=["cik", "concept", "fy_start"])
        chk = chk[chk["p_end"] < chk["end"]]
        bad = set(chk["index"])
        if bad:
            log.info("Quarters equal to their full year dropped (tagging error): %d", len(bad))
            fl = fl.drop(index=list(bad))
    # Revenue of exactly 0 next to a positive cost of revenue for the same
    # period is a tagging error (CleanSpark's FY2026 10-K: "Revenues" 0,
    # cost of revenue $342M; the real revenue sits in its own custom tags):
    # revenue is then missing, not 0 (2026-12-15).
    rev = line_items().query("item == 'revenue'")["concept"]
    cost = fl[fl["concept"].astype(str).isin(COST_OF_REVENUE) & (fl["val"] > 0)][
        ["cik", "start", "end"]].drop_duplicates().assign(_cost=True)
    z = fl[fl["concept"].astype(str).isin(set(rev)) & (fl["val"] == 0)].reset_index()
    z = z.merge(cost, on=["cik", "start", "end"])["index"]
    if len(z):
        log.info("Revenue 0 next to a positive cost of revenue dropped (tagging error): %d", len(z))
        fl = fl.drop(index=list(z))
    # A charge (impairment / restructuring) larger than 10x the same
    # company's charge for a LONGER period with the same start is a scale
    # error (Insight's Q1 2026 10-Q: impairment $1.3687B for Jan-Mar, the
    # Jan-Jun value $2.0M; 2026-12-16 control): a charge cannot shrink
    # tenfold as the period grows. Only always-positive charge tags.
    # Charges are positive by definition; some 10-Qs tag them with a minus
    # sign while the 10-K tags the year positive (Sonic Automotive 2025:
    # Jan-Sep -$173.8M, the year +$173.8M -> a phantom Q4 charge of $347.6M
    # added back to earnings; its 10-K capex -$149.9M too). The size is what
    # counts, for every always-positive flow.
    is_pos = fl["item"].isin(POSITIVE_ITEMS) if "item" in fl else fl["concept"].astype(str).isin(CHARGE_CONCEPTS)
    if (is_pos & (fl["val"] < 0)).any():
        log.info("Negative values of always-positive flows made positive: %d", int((is_pos & (fl["val"] < 0)).sum()))
        fl = fl.copy()
        fl.loc[is_pos, "val"] = fl.loc[is_pos, "val"].abs()
    is_chg = fl["concept"].astype(str).isin(CHARGE_CONCEPTS)
    chg = is_chg & (fl["val"] > 0)
    if chg.any():
        c = fl[chg][["cik", "concept", "start", "end", "val"]].reset_index()
        longer = c.rename(columns={"end": "l_end", "val": "l_val"})[["cik", "concept", "start", "l_end", "l_val"]]
        m = c.merge(longer, on=["cik", "concept", "start"])
        hit = m[(m["l_end"] > m["end"]) & (m["val"] > CHARGE_SCALE_X * m["l_val"])]
        # which of the two is wrong is not known (Intel 2022: the 10-K's
        # year 2.0M is the wrong one, the 10-Q's $460M right): both go, the
        # charge is then missing for those periods (no add-back: earnings as
        # reported)
        pair = hit[["cik", "concept", "start", "l_end"]].rename(columns={"l_end": "end"})
        both = c.merge(pair.drop_duplicates(), on=["cik", "concept", "start", "end"])["index"]
        bad = set(hit["index"]) | set(both)
        # a part larger than CHARGE_SCALE_X x its own total, same period
        # (FinVolution 2025 20-F: goodwill impairment 50.4 BILLION inside a
        # goodwill + intangibles total of 50.7 million): both go
        pt = c.merge(c, on=["cik", "start", "end"], suffixes=("", "_t"))
        pt = pt[[(a, b) in CHARGE_PARTS for a, b in zip(pt["concept"].astype(str), pt["concept_t"].astype(str))]]
        pt = pt[pt["val"] > CHARGE_SCALE_X * pt["val_t"]]
        bad |= set(pt["index"]) | set(pt["index_t"])
        if bad:
            log.info("Charges > %dx a longer same-start period or their own total: both dropped (scale error): %d",
                     CHARGE_SCALE_X, len(bad))
            fl = fl.drop(index=list(bad))
    return fl


CHARGE_SCALE_X = 10
CHARGE_PARTS = {("GoodwillImpairmentLoss", "GoodwillAndIntangibleAssetImpairment"),
                ("ImpairmentOfIntangibleAssetsExcludingGoodwill", "GoodwillAndIntangibleAssetImpairment"),
                ("RestructuringCharges", "RestructuringCostsAndAssetImpairmentCharges"),
                ("AssetImpairmentCharges", "RestructuringCostsAndAssetImpairmentCharges")}
# flows that are positive by definition (payments / charges)
POSITIVE_ITEMS = {"capex", "capex_intangibles", "special_charges", "impairments"}
CHARGE_CONCEPTS = {"RestructuringSettlementAndImpairmentProvisions", "RestructuringCostsAndAssetImpairmentCharges",
                   "RestructuringCharges", "AssetImpairmentCharges", "GoodwillImpairmentLoss",
                   "GoodwillAndIntangibleAssetImpairment", "ImpairmentOfLongLivedAssetsHeldForUse",
                   "ImpairmentOfLongLivedAssetsToBeDisposedOf", "ImpairmentOfIntangibleAssetsExcludingGoodwill",
                   "ImpairmentLossRecognisedInProfitOrLoss"}


COST_OF_REVENUE = {"CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices"}


def derive_quarters(per: pd.DataFrame) -> pd.DataFrame:
    """Cash flow (and often Q4) is reported only year-to-date: 3, 6, 9, 12
    months from the fiscal year start. Each quarter = this YTD minus the
    previous YTD of the same fiscal year. Only for money items (share counts
    and per-share figures can't be subtracted)."""
    cum = per[per["ptype"].isin(["Q", "H", "9M", "FY"])].sort_values(KEYS + ["start", "end"])
    g = cum.groupby(KEYS + ["start"], sort=False)
    prev_end = g["end"].shift(1)
    out = cum.assign(
        val=cum["val"] - g["val"].shift(1),
        val_latest=cum["val_latest"] - g["val_latest"].shift(1),
        filed=pd.concat([cum["filed"], g["filed"].shift(1)], axis=1).max(axis=1),
        filed_latest=pd.concat([cum["filed_latest"], g["filed_latest"].shift(1)], axis=1).max(axis=1),
        start=prev_end + pd.Timedelta(days=1))
    out = out[prev_end.notna()]
    days = (out["end"] - out["start"]).dt.days
    out = out[days.between(80, 100)].assign(ptype="Q")
    out["fp"] = out["fp"].where(out["fp"] != "FY", "Q4")
    return out[per.columns]


def build_flows(f: pd.DataFrame, unit_kind: pd.Series,
                annualize_ciks: set | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    fl = f[(f["kind"] == "flow") & f["start"].notna()].copy()
    fl["ptype"] = period_type((fl["end"] - fl["start"]).dt.days)
    fl = fl[fl["ptype"] != ""]
    fl = drop_tagging_errors(fl)
    per = _versions(fl, KEYS + ["start", "end", "ptype"])

    q = per[per["ptype"] == "Q"]
    fy = per[per["ptype"] == "FY"]
    derived = derive_quarters(per[per["item"].map(unit_kind) == "money"])
    # a negative derived quarter of an always-positive flow means the year
    # and the year-to-date disagree (Middleby's 2025 10-K moved a $709M
    # impairment to discontinued operations, its Jan-Sep 10-Q had it: Q4
    # "-$569M"): not a quarter (2026-12-16 control)
    neg = derived["item"].isin(POSITIVE_ITEMS) & ((derived["val"] < 0) | (derived["val_latest"] < 0))
    derived = derived[~neg]
    # Directly reported quarters win over derived ones
    quarters = pd.concat([q.assign(derived=False), derived.assign(derived=True)], ignore_index=True)
    quarters = quarters.sort_values(KEYS + ["end", "derived"]).drop_duplicates(KEYS + ["end"])
    quarters = quarters.drop(columns="derived")

    # TTM: four consecutive quarters, or the fiscal year where it ends there
    qs = quarters.sort_values(KEYS + ["end"]).reset_index(drop=True)
    g = qs.groupby(KEYS, sort=False)
    span = (qs["end"] - g["end"].shift(3)).dt.days
    consecutive = span.between(250, 295)
    is_avg = qs["item"].map(unit_kind) == "shares"
    for col in ("val", "val_latest"):
        total = qs[col] + g[col].shift(1) + g[col].shift(2) + g[col].shift(3)
        qs[f"ttm_{col}"] = np.where(consecutive, np.where(is_avg, total / 4, total), np.nan)
    qs["ttm_filed"] = pd.concat([qs["filed"]] + [g["filed"].shift(k) for k in (1, 2, 3)], axis=1).max(axis=1)
    ttm = qs[["cik", "item", "end", "ttm_val", "ttm_val_latest", "ttm_filed"]].dropna(subset=["ttm_val"])
    ttm = ttm.rename(columns={"ttm_val": "val", "ttm_val_latest": "val_latest", "ttm_filed": "filed"})
    fy_ttm = fy[["cik", "item", "end", "val", "val_latest", "filed"]]
    ytd_ttm = ttm_from_year_to_date(per[per["item"].map(unit_kind) == "money"])
    # Transition period after a change of fiscal year end (13-16 months):
    # money flows scaled to 12 months; used only when nothing better exists
    tp = per[(per["ptype"] == "TP") & (per["item"].map(unit_kind) == "money")]
    scale = 365.0 / (tp["end"] - tp["start"]).dt.days
    tp_ttm = tp.assign(val=tp["val"] * scale, val_latest=tp["val_latest"] * scale)[
        ["cik", "item", "end", "val", "val_latest", "filed"]]
    # 2026-12-07: foreign filers (6-K) whose newest report has no matching
    # prior year-to-date or fiscal year (TIM Brasil gives only this year's
    # nine months; Xanadu's first 20-F has almost no tags; Highlander changed
    # its fiscal year): the newest year-to-date annualized (x 12 / months),
    # only for the company's newest period and only when nothing better
    # exists; flagged by the item `annualized_ytd` (ttm_annualized_ytd = 1)
    ann = per.iloc[0:0]
    if annualize_ciks:
        y = per[per["ptype"].isin(["Q", "H", "9M"]) & per["cik"].isin(annualize_ciks)
                & (per["item"].map(unit_kind) == "money")]
        y = y[y["end"] == y.groupby("cik")["end"].transform("max")]
        # only a report with this year's revenue or profit makes a new period
        core = y[y["item"].isin(["revenue", "net_income"])][["cik", "end"]].drop_duplicates()
        y = y.merge(core, on=["cik", "end"])
        y = y.sort_values(KEYS + ["end", "start"]).drop_duplicates(KEYS + ["end"])   # longest YTD
        days = (y["end"] - y["start"]).dt.days + 1
        k = 365.0 / days
        ann = y.assign(val=y["val"] * k, val_latest=y["val_latest"] * k)[
            ["cik", "item", "end", "val", "val_latest", "filed"]]
    # Priority: fiscal year, then four quarters, then last FY + YTD - prior YTD,
    # then an annualized transition period, then an annualized year-to-date
    ttm = pd.concat([fy_ttm, ttm, ytd_ttm, tp_ttm], ignore_index=True)
    # a negative TTM of an always-positive flow is a sign / definition error
    # (Sonic Automotive's 10-K capex -$149.9M vs positive 10-Qs): the next
    # source in the priority is used, else the value is missing
    bad = ttm["item"].isin(POSITIVE_ITEMS) & ((ttm["val"] < 0) | (ttm["val_latest"] < 0))
    if bad.any():
        log.info("Negative TTM of always-positive flows dropped: %d", int(bad.sum()))
        ttm = ttm[~bad]
    ttm = ttm.drop_duplicates(KEYS + ["end"])
    if len(ann):
        have = ttm[ttm["item"].isin(["revenue", "net_income"])][["cik", "end"]].drop_duplicates()
        ann = ann.merge(have.assign(_h=1), on=["cik", "end"], how="left")
        ann = ann[ann["_h"].isna()].drop(columns="_h")   # a real TTM exists: keep it
        flag = ann[["cik", "end", "filed"]].drop_duplicates(["cik", "end"]).assign(
            item="annualized_ytd", val=1.0, val_latest=1.0)
        ttm = pd.concat([ttm, ann, flag], ignore_index=True).drop_duplicates(KEYS + ["end"])
    return quarters, ttm


def ttm_from_year_to_date(per: pd.DataFrame) -> pd.DataFrame:
    """Trailing twelve months without needing every quarter:
    last fiscal year + this year-to-date - the same year-to-date a year
    earlier. Every 10-Q carries both year-to-date figures, so a single
    missing quarterly report no longer breaks the TTM."""
    ytd = per[per["ptype"].isin(["Q", "H", "9M"])].copy()
    fy = per[per["ptype"] == "FY"][KEYS + ["start", "end", "val", "val_latest", "filed"]]
    # previous fiscal year must end the day before this year-to-date starts
    ytd["fy_end_target"] = ytd["start"] - pd.Timedelta(days=1)
    ytd = ytd.sort_values("fy_end_target")
    fy_s = fy.sort_values("end").rename(columns={"end": "fy_end", "start": "fy_start",
                                                 "val": "fy_val", "val_latest": "fy_val_latest",
                                                 "filed": "fy_filed"})
    m = pd.merge_asof(ytd, fy_s, left_on="fy_end_target", right_on="fy_end", by=KEYS,
                      direction="nearest", tolerance=pd.Timedelta(days=7))
    # the same year-to-date one year earlier (same length, ends ~1 year before)
    prev = per[per["ptype"].isin(["Q", "H", "9M"])][KEYS + ["ptype", "start", "end", "val", "val_latest", "filed"]]
    prev = prev.rename(columns={"end": "p_end", "start": "p_start", "val": "p_val",
                                "val_latest": "p_val_latest", "filed": "p_filed"})
    m["p_target"] = m["end"] - pd.Timedelta(days=364)
    m = pd.merge_asof(m.sort_values("p_target"), prev.sort_values("p_end"), left_on="p_target",
                      right_on="p_end", by=KEYS + ["ptype"], direction="nearest",
                      tolerance=pd.Timedelta(days=10))
    m = m[(m["p_start"] - m["fy_start"]).abs().dt.days.le(10)]  # prior YTD starts with that FY
    # an always-positive flow cannot be larger in the first months than in
    # the whole year: the sources then define it differently (NICE: the
    # 20-F's capex $18.9M vs EODHD's nine months $70.1M -> TTM -$26.6M);
    # no bridge then (the fiscal year is used)
    pos = m["item"].isin(POSITIVE_ITEMS)
    m = m[~(pos & (m["p_val"] > m["fy_val"] * 1.02))]
    out = m.assign(val=m["fy_val"] + m["val"] - m["p_val"],
                   val_latest=m["fy_val_latest"] + m["val_latest"] - m["p_val_latest"],
                   filed=m[["filed", "fy_filed", "p_filed"]].max(axis=1))
    return out.dropna(subset=["val"])[["cik", "item", "end", "val", "val_latest", "filed"]]


def build_stocks(f: pd.DataFrame) -> pd.DataFrame:
    st = f[f["kind"] == "stock"]
    return _versions(st, KEYS + ["end"])


def _wide(long: pd.DataFrame, value: str, prefix: str) -> pd.DataFrame:
    w = long.pivot_table(index=["cik", "end"], columns="item", values=value, aggfunc="first")
    w.columns = [f"{prefix}{c}" for c in w.columns]
    return w


def assemble(quarters: pd.DataFrame, ttm: pd.DataFrame, stocks: pd.DataFrame,
             currency: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    # Period ends that have a report: quarters and fiscal years
    ends = pd.concat([quarters[["cik", "end"]], ttm[["cik", "end"]]]).drop_duplicates()
    stocks = stocks.merge(ends, on=["cik", "end"])

    # The report date of a period = first time any of its numbers was published
    allv = pd.concat([quarters[["cik", "item", "end", "filed"]],
                      ttm[["cik", "item", "end", "filed"]],
                      stocks[["cik", "item", "end", "filed"]]])
    report = allv.groupby(["cik", "end"])["filed"].min().rename("available_date")

    def masked(df):
        df = df.join(report, on=["cik", "end"])
        late = df["filed"] > df["available_date"] + pd.Timedelta(days=PIT_GRACE_DAYS)
        return df.assign(val=df["val"].where(~late))

    def ttm_wide(df, value):
        # Some items are reported only in the annual report: carry the last
        # twelve-month value forward for up to 3 quarters (it was public then).
        # Core results (revenue, profit, operating cash flow) are never carried
        # forward: a stale figure on a newer period would mislead.
        w = _wide(df, value, "ttm_")
        w = w.reindex(w.index.union(ends.set_index(["cik", "end"]).index))
        carry = [c for c in w.columns if c not in NO_CARRY]
        w[carry] = w[carry].groupby(level=0).ffill(limit=3)
        return w

    def stock_wide(df, value):
        # Some balance sheet items (debt detail, reserves) appear only in the
        # annual report: carry the last value forward up to 3 quarters.
        # Current debt lines move as a pair: when a report gives one, the
        # other is not taken from an older report (GSK: Sept 2026 current
        # borrowings from the 6-K + Dec 2025 short-term borrowings = the
        # same debt counted twice)
        w = _wide(df, value, "")
        w = w.reindex(w.index.union(ends.set_index(["cik", "end"]).index))
        group = [c for c in DEBT_GROUP if c in w.columns]
        fresh = w[group].notna().any(axis=1) if group else None
        before = w[group].copy() if group else None
        # total assets = current + non-current where a report gives only the
        # two parts (WPP, Rentokil IFRS 20-Fs; 2026-12-15), before carrying
        if {"current_assets", "noncurrent_assets"} <= set(w.columns):
            parts = w["current_assets"] + w["noncurrent_assets"]
            w["total_assets"] = w["total_assets"].fillna(parts) if "total_assets" in w else parts
        w = w.groupby(level=0).ffill(limit=3)
        if group:
            w.loc[fresh, group] = before.loc[fresh]
        return w

    pit = pd.concat([_wide(masked(quarters), "val", "q_"), ttm_wide(masked(ttm), "val"),
                     stock_wide(masked(stocks), "val")], axis=1)
    latest = pd.concat([_wide(quarters, "val_latest", "q_"), ttm_wide(ttm, "val_latest"),
                        stock_wide(stocks, "val_latest")], axis=1)
    fp = quarters.groupby(["cik", "end"])["fp"].first()

    out = []
    for w in (pit, latest):
        w = w.join(report).join(fp).reset_index().rename(columns={"end": "period_end"})
        w["currency"] = w["cik"].map(currency)
        lead = ["cik", "period_end", "fp", "available_date", "currency"]
        w = w[lead + sorted(c for c in w.columns if c not in lead)]
        out.append(w.sort_values(["cik", "period_end"]).reset_index(drop=True))
    return out[0], out[1]


NEW_ENTITY_GAP = (80, 100)   # predecessor + successor stubs together = about one quarter


def successor_starts(f: pd.DataFrame) -> pd.DataFrame:
    """Predecessor / successor split (2026-12-16, QVCG): a flow period that
    starts the day after a shorter one ended, both stubs under 80 days and
    together about a quarter, not on the 1st of a month. Happens after a
    bankruptcy emergence (fresh start), a takeover with pushdown accounting,
    a SPAC merger, an IPO or a spin-off: a NEW reporting entity whose older
    statements do not describe it. Returns the latest successor start per company."""
    fl = f.loc[(f["kind"] == "flow") & f["start"].notna(), ["cik", "start", "end"]].drop_duplicates()
    fl["start"], fl["end"] = pd.to_datetime(fl["start"]), pd.to_datetime(fl["end"])
    fl["days"] = (fl["end"] - fl["start"]).dt.days
    fl = fl[fl["days"] < NEW_ENTITY_GAP[0]]
    m = fl.merge(fl, on="cik", suffixes=("_p", "_s"))
    tot = m["days_p"] + m["days_s"]
    m = m[(m["start_s"] == m["end_p"] + pd.Timedelta(days=1)) & tot.between(*NEW_ENTITY_GAP)
          & (m["start_s"].dt.day != 1)]
    return m.groupby("cik", as_index=False)["start_s"].max().rename(columns={"start_s": "successor_start"})


def build_fundamentals(facts: pd.DataFrame | None = None, save: bool = True):
    if facts is None:
        facts = store.load_table("sec_facts", columns=FACT_COLUMNS)
        # History of companies that got a new CIK (holding reorganizations)
        # Filings that companyfacts leaves out, read from the filing itself
        # Interim results of foreign filers read from 6-K text (interim.py)
        # Small extra tables: added only when not empty, with sec_facts' types
        # (an empty all-null table turned the date columns into objects: > 14 GB)
        extra = [store.load_table(t, columns=FACT_COLUMNS) for t in EXTRA_FACT_TABLES if store.has_table(t)]
        extra = [x.astype(facts.dtypes.to_dict()) for x in extra if len(x.dropna(subset=["val"]))]
        if extra:
            facts = pd.concat([facts, *extra], ignore_index=True)
    # Memory: keep only needed columns, strings as categories
    facts = facts[[c for c in FACT_COLUMNS if c in facts]].copy()
    for c in ("taxonomy", "concept", "unit", "form"):
        facts[c] = facts[c].astype("category")
    items = line_items()
    unit_kind = items.drop_duplicates("item").set_index("item")["unit_kind"]
    f = facts.merge(items.astype({"taxonomy": "category", "concept": "category"}),
                    on=["taxonomy", "concept"])
    del facts
    for c in ("item", "kind", "unit_kind", "pick"):
        f[c] = f[c].astype("category")
    f["unit"] = f["unit"].astype(str)
    currency = reporting_currency(f)
    f["currency"] = f["cik"].map(currency)
    f = convert_switched_currency(f, currency)
    f = _select_units(f.dropna(subset=["val", "end", "filed"]))
    # A period cannot end after the report that gives it (2026-12-14, EODHD
    # check): future amortization schedules tagged as periods made phantom
    # "latest" periods in 2027-2034 (CleanSpark, Legacy Housing, BayCom),
    # and those companies got no value
    future = pd.to_datetime(f["end"]) > pd.to_datetime(f["filed"]) + pd.Timedelta(days=31)
    if future.any():
        log.info("Facts for a period ending after their filing dropped: %d (%d companies)",
                 int(future.sum()), f.loc[future, "cik"].nunique())
        f = f[~future]
    log.info("Facts used: %d rows, %d companies", len(f), f["cik"].nunique())

    foreign = set(f.loc[f["form"].astype(str).isin(["6-K", "6-K/A", "20-F", "40-F"]), "cik"].unique())
    quarters, ttm = build_flows(f, unit_kind, annualize_ciks=foreign)
    stocks = build_stocks(f)
    pit, latest = assemble(quarters, ttm, stocks, currency)
    succ = successor_starts(f)
    log.info("New reporting entities (predecessor / successor periods): %d companies", len(succ))
    if save:
        store.save_table(succ, "successor_periods")
        store.save_table(pit, "fundamentals_pit")
        store.save_table(latest, "fundamentals_latest")
    log.info("Fundamentals: %d company-periods, %d companies", len(latest), latest["cik"].nunique())
    return pit, latest
