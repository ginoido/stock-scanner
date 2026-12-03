"""Contingent liabilities read from the filing notes with Claude
(docs/valuation_method.md step 5: lawsuits, guarantees, environmental and
tax disputes that sit only in the notes, not in the tagged statements).

    python -m scanner contingent test     # ~50 companies, then check by hand
    python -m scanner contingent run      # all valued companies
    python -m scanner contingent build    # table contingent_latest

From each company's latest annual report (10-K / 20-F / 40-F) only the
passages around the keywords are sent. Claude lists each matter with the
amount the company ACCRUED (already a liability on its books) and the
range of REASONABLY POSSIBLE loss beyond it, or the maximum exposure of a
guarantee. Every amount must be printed in the passages and its sentence
quoted, or it is dropped. Use in the bridge (owner.bridge):
  base case: accrued amounts (a debt-like claim)
  bad case:  accrued + high end of the possible range + guarantees
Purchase commitments are normal business costs (already in the forecast)
and are not taken.
"""
from __future__ import annotations

import json
import logging
import re
import time

import pandas as pd

from . import store
from .extract import SCALES, _anthropic, filing_text
from .interim import in_text

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
FORMS = ["10-K", "20-F", "40-F"]   # amendments are mostly Part III only
KEYWORDS = (r"contingenc|litigation|legal proceedings|lawsuit|class action|settlement|"
            r"reasonably possible|loss contingenc|accrued (?:for |a )?(?:liabilit|loss)|"
            r"guarantee|indemnif|environmental (?:remediation|liabilit)|superfund|asbestos|"
            r"opioid|talc|PFAS|product liability|antitrust|tax (?:dispute|assessment|audit)|"
            r"uncertain tax|government investigation|subpoena|consent decree")
WINDOW, BUDGET = 1500, 60_000
NOTE_HEADINGS = (r"commitments and contingencies|contingencies and commitments|contingent liabilities|"
                 r"\bcontingencies\b|"
                 r"legal proceedings|litigation and (?:regulatory|environmental) matters|"
                 r"provisions and contingent liabilities|guarantees and contingencies")
NOTE_CHARS = 25_000   # text taken after the best heading occurrence
PIECE = 4_000         # longest keyword piece
KINDS = ["litigation", "regulatory", "environmental", "tax", "guarantee", "other"]
# well-known litigation-heavy names in the test, so it covers real cases
TEST_MUST = ["JNJ", "MMM", "BA", "PCG", "MO", "CVS", "TEVA", "DD", "CC", "KVUE", "BAYRY",
             "WBA", "EIX", "GILD", "ABBV", "XOM", "CHTR", "META", "GOOGL", "SW"]

SYSTEM = """You read passages from a company's annual report (notes on \
commitments and contingencies, legal proceedings, guarantees, environmental \
and tax matters) and list the contingent liabilities that carry a MONEY \
amount. Rules:
- One item per matter (or per group the company reports together). kind: \
litigation, regulatory (fines, investigations), environmental, tax, \
guarantee (of others' debt or obligations), other.
- accrued: the amount the company says it has ACCRUED / RECORDED / RESERVED \
for the matter (already a liability on its books), as printed. null if none \
is stated.
- possible_low / possible_high: the range of REASONABLY POSSIBLE loss IN \
EXCESS of the accrual, as printed ("reasonably possible additional losses \
of up to $X"). If only one figure is given, put it in possible_high. null \
if not stated. Never put the plaintiffs' claimed damages here unless the \
company itself states them as its possible loss; put claimed damages in \
claimed instead.
- Settlements paid over several years: accrued = the REMAINING liability \
still recorded (as printed, e.g. "the remaining accrual is $X"), never the \
total of the settlement when part of it is already paid; put the total in \
settlement_total (and NOT in possible_high).
- claimed: damages sought by plaintiffs or a government, if printed.
- guarantee_max: for guarantees, the maximum potential future payments.
- guarantee = a guarantee of a THIRD PARTY's debt or obligations (customers, \
investees, former businesses). Do NOT list letters of credit, surety or \
performance bonds issued for the company's OWN obligations.
- Do NOT list purchase commitments, milestone / licence / R&D payments, \
capital commitments, operating leases, debt maturities, pension \
obligations or insurance reserves of an insurer: those are elsewhere or \
are normal business costs.
- Every amount must be copied exactly as printed (number only) with the \
scale of its sentence or table (units, thousands, millions, billions) and \
its currency. quote = the sentence the amounts come from, word for word.
- no_material_matters = true if the company states that no matter is \
expected to have a material effect and gives no amounts.
- Amounts as of the LATEST balance-sheet date of this report (the current \
year). Never a figure for an earlier year-end. as_of_year = the year of the \
date the amount refers to, as printed.
- Never compute, add up or estimate an amount. If unsure, leave it null."""

AMOUNT = {"type": ["number", "null"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "no_material_matters": {"type": "boolean"},
        "items": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": KINDS},
                "matter": {"type": "string", "description": "short name of the matter"},
                "accrued": AMOUNT, "possible_low": AMOUNT, "possible_high": AMOUNT,
                "claimed": AMOUNT, "guarantee_max": AMOUNT, "settlement_total": AMOUNT,
                "scale": {"type": "string", "enum": list(SCALES)},
                "currency": {"type": ["string", "null"]},
                "as_of_year": {"type": ["integer", "null"]},
                "quote": {"type": "string"},
            },
            "required": ["kind", "matter", "accrued", "possible_low", "possible_high", "claimed",
                         "guarantee_max", "settlement_total", "scale", "currency", "as_of_year", "quote"],
            "additionalProperties": False}},
    },
    "required": ["no_material_matters", "items"],
    "additionalProperties": False,
}
AMOUNT_FIELDS = ["accrued", "possible_low", "possible_high", "claimed", "guarantee_max",
                 "settlement_total"]


_MONEY = r"(?:\$\s?[\d,.]+(?:\s(?:million|billion))?|\b\d[\d,.]*\s(?:million|billion))"
_CLAIM = (r"(?:accru|reserve|recorded|liabilit|settle|reasonably possible|range of (?:possible )?loss|"
          r"provision|judgment|verdict|penalt|fine[sd]?\b|damages|guarantee)")
_NEAR = re.compile(rf"{_CLAIM}[^.]{{0,200}}{_MONEY}|{_MONEY}[^.]{{0,200}}{_CLAIM}", re.I)


def _money(text: str) -> int:
    """Money amounts said in the same sentence as an accrual / settlement /
    possible-loss word: the figures that matter here."""
    return len(_NEAR.findall(text))


def passages(text: str) -> str:
    """First the contingencies note itself: the (up to 2) heading
    occurrences followed by the most money figures (the table of contents
    names the note too). Then windows around the keywords, most money
    figures per 1,000 characters first, up to BUDGET characters. Pieces are
    put back in document order, overlaps joined once."""
    heads = [m.start() for m in re.finditer(NOTE_HEADINGS, text, re.I)]
    best = []   # the two best, not overlapping each other
    for h in sorted(heads, key=lambda h: -_money(text[h:h + NOTE_CHARS])):
        if all(abs(h - b) >= NOTE_CHARS for b in best):
            best.append(h)
        if len(best) == 2:
            break
    notes = [(h, min(len(text), h + NOTE_CHARS)) for h in best if _money(text[h:h + NOTE_CHARS]) > 0]
    wins = []
    for m in re.finditer(KEYWORDS, text, re.I):
        st, en = max(0, m.start() - WINDOW), min(len(text), m.end() + WINDOW)
        if wins and st < wins[-1][1]:
            wins[-1] = (wins[-1][0], en)
        else:
            wins.append((st, en))
    # a long run of merged windows (a litigation note of many pages) is cut
    # into pieces, or it would not fit the budget and be dropped whole
    pieces = [(b, min(en, b + PIECE)) for st, en in wins for b in range(st, en, PIECE)]
    ranked = sorted(pieces, key=lambda se: -_money(text[se[0]:se[1]]) / max(1, (se[1] - se[0]) / 1000))
    keep = list(notes)
    size = sum(e - b for b, e in notes)
    for st, en in ranked:
        if any(b <= st and en <= e for b, e in notes) or size + (en - st) > BUDGET:
            continue
        keep.append((st, en))
        size += en - st
    out, last = [], -1
    for b, e in sorted(keep):
        b = max(b, last)
        if e > b:
            out.append(text[b:e])
            last = e
    return "\n...\n".join(out)


def candidates(tickers: list[str] | None = None) -> pd.DataFrame:
    v = store.load_table("valuation_latest", columns=["cik", "ticker", "model", "market_cap"])
    # every company except pre-revenue biotech (a value may come later)
    v = v[~v["model"].isin(["not_valued_pre_revenue", "biotech_pipeline"])]
    if tickers:
        v = v[v["ticker"].isin(tickers)]
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate",
                                                 "reportDate", "primaryDocument"])
    f = f[f["form"].isin(FORMS) & f["primaryDocument"].str.lower().str.endswith((".htm", ".html"), na=False)]
    latest = f.sort_values("filingDate").groupby("cik").tail(1)
    return v.merge(latest, on="cik")


def prepare(name: str, tickers: list[str] | None = None, sample: int | None = None,
            seed: int = 11) -> pd.DataFrame:
    d = candidates(tickers)
    if sample:
        must = d[d["ticker"].isin(TEST_MUST)]
        rest = d[~d["ticker"].isin(TEST_MUST)].sample(max(0, sample - len(must)), random_state=seed)
        d = pd.concat([must, rest], ignore_index=True)
    rows = []
    for r in d.itertuples():
        try:
            text = passages(filing_text(r.cik, r.accessionNumber, r.primaryDocument))
        except Exception as e:
            log.warning("%s: %s", r.ticker, e)
            continue
        if text:
            store.raw_path("contingent_text", f"{r.accessionNumber}.txt").write_text(text)
            rows.append({"cik": r.cik, "ticker": r.ticker, "accessionNumber": r.accessionNumber,
                         "form": r.form, "reportDate": r.reportDate, "chars": len(text)})
    out = pd.DataFrame(rows)
    store.save_table(out, f"{name}_set")
    est = out["chars"].sum() / 3.2 / 1e6 * 0.05 + len(out) * 1500 / 1e6 * 0.25 if len(out) else 0
    log.info("%s: %d filings with passages of %d; ~%.2fM input tokens (~$%.3f)", name, len(out), len(d),
             out["chars"].sum() / 3.2 / 1e6 if len(out) else 0, est)
    return out


def submit(name: str) -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    s = store.load_table(f"{name}_set")
    reqs = []
    for r in s.itertuples():
        text = store.raw_path("contingent_text", f"{r.accessionNumber}.txt").read_text()
        params = {"model": MODEL, "max_tokens": 12000,
                  "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
                  "system": SYSTEM,
                  "messages": [{"role": "user", "content": f"Company {r.ticker}, form {r.form}.\n\n{text}"}]}
        reqs.append(Request(custom_id=r.accessionNumber, params=MessageCreateParamsNonStreaming(**params)))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"{name}_batch.json")
    log.info("Contingent batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str) -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(20)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(batch_id):
        base = {"accessionNumber": res.custom_id, "status": res.result.type}
        if res.result.type != "succeeded":
            rows.append(base)
            continue
        m = res.result.message
        tok[0] += m.usage.input_tokens
        tok[1] += m.usage.output_tokens
        txt = next((b.text for b in m.content if b.type == "text"), "")
        try:
            data = json.loads(txt)
        except json.JSONDecodeError:
            rows.append({**base, "status": "bad_json"})
            continue
        base["no_material_matters"] = data.get("no_material_matters")
        if not data.get("items"):
            rows.append({**base, "item": -1})
        for i, it in enumerate(data.get("items") or []):
            rows.append({**base, "item": i, **it})
    out = pd.DataFrame(rows)
    cost = tok[0] / 1e6 * 0.05 + tok[1] / 1e6 * 0.25
    log.info("Contingent tokens %d in / %d out, cost ~$%.3f", *tok, cost)
    store.save_json({"input_tokens": tok[0], "output_tokens": tok[1], "cost": cost},
                    "claude", f"{name}_usage.json")
    store.save_table(out, f"{name}_results")
    return out


def check(r: dict, text: str) -> dict:
    """Amounts that may be used: printed in the passages, sentence quoted."""
    norm = lambda t: re.sub(r"[^a-z0-9]", "", str(t).lower())
    q = norm(r.get("quote") or "")
    quote_ok = len(q) >= 12 and q[:40] in norm(text)
    # an amount for an earlier year-end is not the current claim
    rep = pd.Timestamp(r.get("reportDate")) if r.get("reportDate") is not None else None
    yr = r.get("as_of_year")
    year_ok = rep is None or yr is None or yr != yr or int(yr) >= rep.year - (1 if rep.month <= 3 else 0)
    out = {"year_ok": bool(year_ok)}
    for f in AMOUNT_FIELDS:
        v = r.get(f)
        ok = v is not None and v == v and float(v) > 0 and quote_ok and year_ok and in_text(v, text)
        out[f + "_ok"] = bool(ok)
    out["quote_ok"] = quote_ok
    return out


def build(names: list[str]) -> pd.DataFrame:
    """Per company (latest report): accrued and bad-case totals in USD
    (scale and currency applied). Only checked amounts."""
    frames = []
    for n in names:
        if store.has_table(f"{n}_results"):
            frames.append(store.load_table(f"{n}_set").merge(store.load_table(f"{n}_results"),
                                                             on="accessionNumber"))
    d = pd.concat(frames, ignore_index=True)
    d = d[d.get("item", pd.Series(-1, index=d.index)).fillna(-1) >= 0].copy() if "item" in d else d.iloc[0:0]
    checks = []
    for r in d.to_dict("records"):
        p = store.raw_path("contingent_text", f"{r['accessionNumber']}.txt")
        checks.append(check(r, p.read_text() if p.exists() else ""))
    d = pd.concat([d.reset_index(drop=True), pd.DataFrame(checks)], axis=1)
    # the same amount from the same sentence listed twice (one table row
    # read as two matters): keep it once
    # (the same matter only: PG&E's Dixie and Mosquito fires both carry a
    # $243M accrual in identical table rows — two real matters)
    d["_dup"] = d.duplicated(["cik", "matter", "accrued", "quote"]) & d["accrued"].notna()
    # normal business provisions read as a "matter" (Novo Nordisk: 340B
    # sales-discount provisions) are not contingent liabilities
    text = (d["matter"].fillna("") + " " + d["quote"].fillna("")).str.lower()
    d["_business"] = text.str.contains(r"sales deduction|rebate|product return|chargeback|"
                                       r"statutory discount|warrant(?:y|ies) (?:reserve|provision)")
    for f in AMOUNT_FIELDS:
        d[f + "_ok"] = d[f + "_ok"] & ~d["_dup"] & ~d["_business"]
    # to USD at the report date; no currency printed = the statements'
    from . import fx
    sym = {"$": "USD", "US$": "USD", "£": "GBP", "€": "EUR", "¥": "JPY", "C$": "CAD"}
    cur = d["currency"].fillna("").astype(str).str.strip().replace(sym).str.upper().str[:3]
    stmt = store.load_table("fundamentals_latest", columns=["cik", "period_end", "currency"]) \
                .sort_values("period_end").groupby("cik")["currency"].last()
    d["currency"] = cur.where(cur.str.fullmatch(r"[A-Z]{3}"), d["cik"].map(stmt)).fillna("USD")
    rate = fx.rate_on(fx.usd_rates(), d["currency"], pd.to_datetime(d["reportDate"]))
    rate = rate.where(d["currency"] != "USD", 1.0)
    mult = d["scale"].map(SCALES).fillna(1) * rate
    for f in AMOUNT_FIELDS:
        d[f + "_usd"] = (pd.to_numeric(d[f], errors="coerce") * mult).where(d[f + "_ok"])
    # guarantees count in the bad case only; tax / other / litigation alike
    d["bad_extra"] = d[["possible_high_usd"]].fillna(0).sum(axis=1) \
        + d["guarantee_max_usd"].where(d["kind"] == "guarantee").fillna(0)
    d = d.sort_values("reportDate")
    latest = d.groupby("cik")["accessionNumber"].transform("last")
    d = d[d["accessionNumber"] == latest].copy()
    # a total listed with its own parts (FCX environmental $2.0B and each
    # site; FMC; Takeda): when the largest accrual of a kind covers the sum
    # of the others, the others are taken as its parts and dropped
    acc = d["accrued_usd"]
    grp = d.groupby(["cik", "kind"])["accrued_usd"]
    top, tot = grp.transform("max"), grp.transform("sum")
    covers = top >= (tot - top) - 1e-6
    # only when the largest item says it is a total (separate matters,
    # e.g. CVS opioids and another lawsuit, are both kept)
    label = (d["matter"].fillna("") + " " + d["quote"].fillna("")).str.lower()
    is_total = label.str.contains(r"\btotal\b|aggregate|\ball (?:sites|matters|litigation)|overall|"
                                  r"provisions? for (?:outstanding )?legal|legal cases and other|"
                                  r"reserves? for (?:legal|litigation)")
    top_is_total = d.assign(_t=is_total & (acc == top)).groupby(["cik", "kind"])["_t"].transform("any")
    d["part_of_total"] = covers & top_is_total & acc.notna() & (acc < top) & (tot - top > 0)
    d.loc[d["part_of_total"], "accrued_usd"] = float("nan")
    store.save_table(d, "contingent_items")
    d["tax_accrued_usd"] = d["accrued_usd"].where(d["kind"] == "tax")
    agg = d.groupby(["cik", "ticker", "accessionNumber", "reportDate"]).agg(
        contingent_accrued=("accrued_usd", "sum"), contingent_bad_extra=("bad_extra", "sum"),
        contingent_tax_accrued=("tax_accrued_usd", "sum"),
        contingent_items=("matter", "count")).reset_index()
    store.save_table(agg, "contingent_latest")
    log.info("contingent_latest: %d companies; accrued > 0: %d; bad-case extra > 0: %d",
             len(agg), int((agg["contingent_accrued"] > 0).sum()), int((agg["contingent_bad_extra"] > 0).sum()))
    return agg


def run(action: str | None) -> None:
    if action == "test":
        prepare("contingent_test", sample=50)
        submit("contingent_test")
        collect("contingent_test")
        build(["contingent_test"])
    elif action == "run":
        done = set(store.load_table("contingent_test_set")["ticker"]) if store.has_table("contingent_test_set") else set()
        todo = [t for t in candidates()["ticker"] if t not in done]
        prepare("contingent_all", tickers=todo)
        submit("contingent_all")
        collect("contingent_all")
        build(["contingent_test", "contingent_all"])
    elif action == "build":
        build(["contingent_test", "contingent_all"])
    else:
        raise SystemExit("contingent test|run|build")
