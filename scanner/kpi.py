"""Operating KPIs read from filing text with Claude (task c).

    python -m scanner kpi test        # ~50 filings, then check the results
    python -m scanner kpi run         # all companies of the KPI groups
    python -m scanner kpi build       # table kpi_latest from all runs

One KPI per sub-industry group, from the company's latest 10-Q / 10-K / 20-F:
  - same_store_sales: comparable / same-store sales growth, % (retail,
    restaurants, apparel, car dealers);
  - occupancy: % of space leased or occupied (REITs, real-estate operators);
  - backlog: order backlog, money (aerospace & defense, machinery,
    construction & engineering, homebuilders);
  - net_revenue_retention: net (dollar) revenue retention, % (software,
    internet).
Only passages around the KPI's keywords are sent (cheap). A value is kept
only if it is printed in the passages, inside a plausible range, and Claude
quotes the sentence. KPIs do not change the fair value yet; they are shown
with the analysis and become features for the stage-3 calibration.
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
GROUPS = {
    "same_store_sales": {"retail", "restaurants", "apparel", "staples_retail", "automotive_retail",
                         "drug_retail"},
    "occupancy": {"reit", "real_estate_operator"},
    "backlog": {"aerospace_defense", "machinery_equipment", "construction_engineering", "homebuilder"},
    "net_revenue_retention": {"software", "internet"},
}
KEYWORDS = {
    "same_store_sales": r"comparable[- ](store |restaurant )?sales|same[- ]store sales|comp(arable)? sales|"
                        r"same[- ]restaurant sales|comparable sales",
    "occupancy": r"occupan|percent leased|% leased|leased rate|lease[d]? percentage",
    "backlog": r"backlog|remaining performance obligation|order book|funded backlog",
    "net_revenue_retention": r"net (dollar |revenue |expansion )?retention|dollar[- ]based net|"
                             r"net expansion rate|net retention",
}
RANGES = {"same_store_sales": (-60, 80), "occupancy": (20, 100.01), "net_revenue_retention": (50, 250)}
WINDOW, BUDGET = 1500, 40_000

SYSTEM = """You read one passage set from a company's SEC filing and copy ONE \
operating KPI exactly as printed. Rules:
- same_store_sales: the company's total comparable (same-store) sales \
growth for the most recent period reported (prefer the latest quarter; else \
year-to-date or year), in percent. Use the total company figure, not a \
segment or brand, unless only one is given (then say so in note).
- occupancy: the total portfolio occupancy or percent leased at the latest \
period end, in percent. Prefer "occupied" over "leased" if both are given \
for the same portfolio; use the total / same-property portfolio figure.
- backlog: the total backlog as a MONEY amount (sales value; for \
homebuilders the dollar value of homes in backlog, never the number of \
homes or units), or total remaining performance obligations if the company \
calls that its backlog, at the latest period end, as printed, with the \
scale of the table or sentence (units, thousands, millions, billions) and \
the currency. If only a count of units is given, found = false.
- net_revenue_retention: the net (dollar-based) revenue retention rate at \
the latest period, in percent.
- Copy the number exactly as printed. quote = the sentence or table row it \
comes from, copied word for word. If the KPI is not in the text, found = \
false. Never compute or estimate a value."""

SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "value": {"type": ["number", "null"]},
        "scale": {"type": "string", "enum": list(SCALES)},
        "currency": {"type": ["string", "null"]},
        "period": {"type": ["string", "null"], "description": "period or date the value refers to"},
        "quote": {"type": ["string", "null"]},
        "note": {"type": ["string", "null"]},
    },
    "required": ["found", "value", "scale", "currency", "period", "quote", "note"],
    "additionalProperties": False,
}


def kpi_of(sub_industry: str) -> str | None:
    return next((k for k, subs in GROUPS.items() if sub_industry in subs), None)


def passages(text: str, kpi: str) -> str:
    """Windows of text around the KPI's keywords, up to BUDGET characters.
    Windows with the most figures (percentages, amounts) first: the first
    mentions of a keyword are often risk factors, the data sits later in the
    MD&A tables (Mid-America's occupancy was missed that way)."""
    spans = []
    for m in re.finditer(KEYWORDS[kpi], text, re.I):
        start, end = max(0, m.start() - WINDOW), min(len(text), m.end() + WINDOW)
        if spans and start < spans[-1][1]:
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    figures = lambda s_, e_: len(re.findall(r"\d+(?:\.\d+)?\s?%|\$\s?[\d,.]+|\b\d{1,3}(?:,\d{3})+", text[s_:e_]))
    ranked = sorted(spans, key=lambda se: -figures(*se) / max(1, (se[1] - se[0]) / 1000))
    keep, size = [], 0
    for s_, e_ in ranked:
        if size + (e_ - s_) > BUDGET:
            continue
        keep.append((s_, e_))
        size += e_ - s_
    return "\n...\n".join(text[s_:e_] for s_, e_ in sorted(keep))


def candidates(tickers: list[str] | None = None) -> pd.DataFrame:
    u = store.load_table("universe", columns=["cik", "ticker", "sub_industry"])
    u["kpi"] = u["sub_industry"].map(kpi_of)
    u = u.dropna(subset=["kpi"])
    if tickers:
        u = u[u["ticker"].isin(tickers)]
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate",
                                                 "reportDate", "primaryDocument"])
    f = f[f["form"].isin(["10-Q", "10-K", "20-F", "40-F"]) &
          f["primaryDocument"].str.lower().str.endswith((".htm", ".html"), na=False)]
    latest = f.sort_values("filingDate").groupby("cik").tail(1)
    return u.merge(latest, on="cik")


def prepare(name: str, tickers: list[str] | None = None, sample: int | None = None,
            seed: int = 7) -> pd.DataFrame:
    d = candidates(tickers)
    if sample:   # spread the test over the four KPIs
        d = pd.concat([g.sample(min(len(g), -(-sample // 4)), random_state=seed)
                       for _, g in d.groupby("kpi")], ignore_index=True)
    rows = []
    for r in d.itertuples():
        try:
            text = passages(filing_text(r.cik, r.accessionNumber, r.primaryDocument), r.kpi)
        except Exception as e:
            log.warning("%s: %s", r.ticker, e)
            continue
        if text:
            path = store.raw_path("kpi_text", f"{r.accessionNumber}.{r.kpi}.txt")
            path.write_text(text)
            rows.append({**{k: getattr(r, k) for k in ("cik", "ticker", "sub_industry", "kpi",
                                                         "accessionNumber", "form", "reportDate")},
                         "chars": len(text)})
    out = pd.DataFrame(rows)
    store.save_table(out, f"{name}_set")
    log.info("%s: %d filings with KPI passages of %d; ~%.2fM input tokens (~$%.3f)", name, len(out),
             len(d), out["chars"].sum() / 3.2 / 1e6 if len(out) else 0,
             (out["chars"].sum() / 3.2 / 1e6 * 0.05 + len(out) * 300 / 1e6 * 0.25) if len(out) else 0)
    return out


def submit(name: str) -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    s = store.load_table(f"{name}_set")
    if s.empty:
        raise RuntimeError(f"{name}: no filings to send")
    reqs = []
    for r in s.itertuples():
        text = store.raw_path("kpi_text", f"{r.accessionNumber}.{r.kpi}.txt").read_text()
        params = {"model": MODEL, "max_tokens": 1500,
                  "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
                  "system": SYSTEM,
                  "messages": [{"role": "user", "content":
                                f"Company {r.ticker}, form {r.form}. KPI wanted: {r.kpi}.\n\n{text}"}]}
        reqs.append(Request(custom_id=f"{r.accessionNumber}__{r.kpi}",
                            params=MessageCreateParamsNonStreaming(**params)))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"{name}_batch.json")
    log.info("KPI batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str) -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(20)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(batch_id):
        accn, kpi = res.custom_id.split("__")
        row = {"accessionNumber": accn, "kpi": kpi, "status": res.result.type}
        if res.result.type == "succeeded":
            m = res.result.message
            tok[0] += m.usage.input_tokens
            tok[1] += m.usage.output_tokens
            txt = next((b.text for b in m.content if b.type == "text"), "")
            try:
                row.update(json.loads(txt))
            except json.JSONDecodeError:
                row["status"] = "bad_json"
        rows.append(row)
    out = pd.DataFrame(rows)
    cost = tok[0] / 1e6 * 0.05 + tok[1] / 1e6 * 0.25
    log.info("KPI tokens %d in / %d out, cost ~$%.3f", *tok, cost)
    store.save_table(out, f"{name}_results")
    return out


def check(r: dict, text: str) -> str:
    """Empty string if the KPI value can be used, else why not."""
    if r.get("status") != "succeeded" or not r.get("found"):
        return "not found"
    v = r.get("value")
    if v is None or v != v:
        return "no value"
    if not in_text(v, text):
        return "value not printed in the passages"
    # compare letters and digits only (table quotes come with | and spaces)
    norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
    q = norm(r.get("quote") or "")
    if len(q) < 8 or q[:30] not in norm(text):
        return "quote not found in the passages"
    lo_hi = RANGES.get(r["kpi"])
    if lo_hi and not lo_hi[0] <= float(v) <= lo_hi[1]:
        return f"out of range {lo_hi}"
    if r["kpi"] == "backlog" and float(v) <= 0:
        return "backlog not positive"
    if r["kpi"] == "backlog" and not (r.get("currency") or "").strip():
        return "backlog without currency (a count of units?)"
    return ""


def build(names: list[str]) -> pd.DataFrame:
    frames = []
    for n in names:
        if store.has_table(f"{n}_results"):
            frames.append(store.load_table(f"{n}_set").merge(store.load_table(f"{n}_results"),
                                                             on=["accessionNumber", "kpi"]))
    d = pd.concat(frames, ignore_index=True)
    probs = []
    docs = store.load_table("sec_filings", columns=["accessionNumber", "primaryDocument"]) \
                .drop_duplicates("accessionNumber").set_index("accessionNumber")["primaryDocument"]
    for r in d.to_dict("records"):
        p = store.raw_path("kpi_text", f"{r['accessionNumber']}.{r['kpi']}.txt")
        if not p.exists() and r["accessionNumber"] in docs.index:
            # a new machine has the results but not the passages: rebuild
            # them from the filing (free), or the check cannot run
            try:
                p.write_text(passages(filing_text(r["cik"], r["accessionNumber"],
                                                  docs[r["accessionNumber"]]), r["kpi"]))
            except Exception as e:
                log.warning("%s: %s", r["accessionNumber"], e)
        probs.append(check(r, p.read_text() if p.exists() else ""))
    d["problem"] = probs
    d["kpi_value"] = d["value"].where(d["problem"] == "")
    is_money = d["kpi"] == "backlog"
    d.loc[is_money, "kpi_value"] = d.loc[is_money, "kpi_value"] * d.loc[is_money, "scale"].map(SCALES).fillna(1)
    out = d.sort_values("reportDate").drop_duplicates(["cik", "kpi"], keep="last")
    store.save_table(out, "kpi_latest")
    log.info("kpi_latest: %d companies, %d with a usable value (%s)", len(out),
             int(out["kpi_value"].notna().sum()),
             out.loc[out["kpi_value"].notna(), "kpi"].value_counts().to_dict())
    return out
