"""Oil and gas reserves: standardized measure and proved reserves.

The standardized measure (SM) is the after-tax present value (10%) of
future net cash flows from proved reserves at SEC prices (12-month average).
It is reported once a year in the 10-K / 20-F supplemental oil and gas note.
SEC's companyfacts API holds almost none of these numbers after 2018, but the
filing's own XBRL instance does. Here we read them from the instance of each
oil producer's latest annual report.

Reserves are tagged by product with a dimension
(srt:ReserveQuantitiesByTypeOfReserveAxis: oil / gas / NGL); we convert gas to
barrels of oil equivalent at 6 Mcf = 1 bbl.

    python -m scanner oil
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

from . import store
from .http import client
from .sources.xbrl_instance import XBRLI, instance_url

log = logging.getLogger(__name__)

PRODUCERS = ("oil_gas_exploration_production", "oil_integrated_or_refining")
SM_CONCEPTS = {"StandardizedMeasureOfDiscountedFutureNetCashFlowsRelatingToProvedOilAndGasReserves",
               "DiscountedFutureNetCashFlowsRelatingToProvedOilAndGasReservesStandardizedMeasure"}
RES_CONCEPTS = {"ProvedDevelopedAndUndevelopedReservesNet", "ProvedDevelopedAndUndevelopedReserveNetEnergy",
                "ProvedDevelopedAndUndevelopedReserveNet"}
DEV_CONCEPTS = {"ProvedDevelopedReserves", "ProvedDevelopedReservesEnergy", "ProvedDevelopedReservesBOE"}
TYPE_AXIS = "ReserveQuantitiesByTypeOfReserveAxis"
DIMS = "{http://xbrl.org/2006/xbrldi}explicitMember"

# unit (lower case, as tagged) -> factor to million barrels / million barrels of oil equivalent
VOLUME = {"mmbbls": 1, "mmbbl": 1, "mmbls": 1, "mbbls": 1e-3, "mbbl": 1e-3, "bbl": 1e-6, "bbls": 1e-6,
          "mmboe": 1, "mboe": 1e-3, "boe": 1e-6, "mmbtu": None}
GAS = {"bcf": 1e3 / 6, "mmcf": 1 / 6, "mcf": 1e-3 / 6, "tcf": 1e6 / 6, "cf": 1e-6 / 6,
       "bcfe": 1e3 / 6, "mmcfe": 1 / 6, "mcfe": 1e-3 / 6}


def _unit_factor(unit: str, product: str) -> float | None:
    u = unit.lower()
    if product == "gas" or u in GAS:
        return GAS.get(u)
    return VOLUME.get(u)


def parse_oil_instance(xml: bytes) -> dict:
    """Standardized measure and proved reserves (MMBoe) at the latest year
    end in the instance."""
    root = ET.fromstring(xml)
    ctx = {}
    for c in root.iter(f"{XBRLI}context"):
        p = c.find(f"{XBRLI}period")
        inst = p.find(f"{XBRLI}instant")
        end = (inst if inst is not None else p.find(f"{XBRLI}endDate")).text.strip()
        dims = {m.get("dimension").split(":")[-1]: m.text.split(":")[-1] for m in c.iter(DIMS)}
        ctx[c.get("id")] = (end, dims)
    units = {}
    for u in root.iter(f"{XBRLI}unit"):
        m = u.find(f"{XBRLI}measure")
        units[u.get("id")] = m.text.split(":")[-1] if m is not None else ""
    rows = []
    for el in root:
        name = el.tag.split("}")[-1]
        if name not in SM_CONCEPTS | RES_CONCEPTS | DEV_CONCEPTS or el.get("contextRef") not in ctx:
            continue
        try:
            val = float(el.text)
        except (TypeError, ValueError):
            continue
        end, dims = ctx[el.get("contextRef")]
        rows.append((name, end, dims, units.get(el.get("unitRef"), ""), val))
    out = {"period_end": None, "standardized_measure": np.nan, "sm_currency": None,
           "reserves_mmboe": np.nan, "oil_mmbbl": np.nan, "gas_mmboe": np.nan, "ngl_mmbbl": np.nan,
           "developed_mmboe": np.nan}
    if not rows:
        return out
    df = pd.DataFrame(rows, columns=["concept", "end", "dims", "unit", "val"])
    last = df["end"].max()
    df = df[df["end"] == last]
    out["period_end"] = last
    sm = df[df["concept"].isin(SM_CONCEPTS) & df["dims"].map(len).eq(0)]
    if len(sm):
        out["standardized_measure"] = sm["val"].iloc[0]
        out["sm_currency"] = sm["unit"].iloc[0]

    def reserves(concepts):
        r = df[df["concept"].isin(concepts)]
        total = r[r["dims"].map(len).eq(0)]
        for row in total.itertuples():
            f = _unit_factor(row.unit, "boe")
            if f and "boe" in row.unit.lower():
                return row.val * f, {}
        parts = {}
        by_type = r[r["dims"].map(lambda d: list(d) == [TYPE_AXIS])]
        for row in by_type.itertuples():
            member = row.dims[TYPE_AXIS].lower()
            product = "gas" if "gas" in member and "liquid" not in member else (
                "ngl" if "liquid" in member or "ngl" in member else ("oil" if "oil" in member or "crude" in member else None))
            f = _unit_factor(row.unit, product or "")
            if product and f and product not in parts:
                parts[product] = row.val * f
        if parts:
            return sum(parts.values()), parts
        # a single total in barrels (oil-only producers)
        for row in total.itertuples():
            f = _unit_factor(row.unit, "oil")
            if f:
                return row.val * f, {}
        return np.nan, {}

    out["reserves_mmboe"], parts = reserves(RES_CONCEPTS)
    out["oil_mmbbl"] = parts.get("oil", np.nan)
    out["gas_mmboe"] = parts.get("gas", np.nan)
    out["ngl_mmbbl"] = parts.get("ngl", np.nan)
    out["developed_mmboe"], _ = reserves(DEV_CONCEPTS)
    return out


def latest_annual() -> pd.DataFrame:
    u = store.load_table("universe", columns=["cik", "ticker", "sub_industry"])
    u = u[u["sub_industry"].isin(PRODUCERS)]
    f = store.load_table("sec_filings", columns=["cik", "accessionNumber", "form", "filingDate",
                                                 "reportDate", "primaryDocument"])
    f = f[f["cik"].isin(u["cik"]) & f["form"].isin(["10-K", "20-F", "40-F", "10-K/A", "20-F/A"])]
    f = f.assign(filingDate=pd.to_datetime(f["filingDate"]), reportDate=pd.to_datetime(f["reportDate"]))
    # original over amendment for the same report date (amendments are often Part III only)
    f = f.assign(amend=f["form"].str.endswith("/A")).sort_values(["reportDate", "amend", "filingDate"],
                                                                  ascending=[True, False, True])
    return f.groupby("cik").tail(1).merge(u, on="cik").drop(columns="amend")


def collect_xbrl(workers: int = 4) -> pd.DataFrame:
    filings = latest_annual()
    rows = []

    def one(r):
        url = instance_url(r.cik, r.accessionNumber)
        if url is None:
            return None
        resp = client().get(url)
        resp.raise_for_status()
        return parse_oil_instance(resp.content)

    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(one, r): r for r in filings.itertuples()}
        for fut in as_completed(futs):
            r = futs[fut]
            try:
                res = fut.result() or {}
            except Exception as e:
                log.warning("%s: %s", r.ticker, e)
                res = {}
            rows.append({"cik": r.cik, "ticker": r.ticker, "form": r.form,
                         "accessionNumber": r.accessionNumber, "report_date": r.reportDate, **res})
    out = pd.DataFrame(rows)
    out["period_end"] = pd.to_datetime(out["period_end"], errors="coerce")
    store.save_table(out, "oil_reserves_xbrl")
    log.info("Oil XBRL: %d producers, standardized measure for %d, reserves for %d",
             len(out), out["standardized_measure"].notna().sum(), out["reserves_mmboe"].notna().sum())
    return out


# ---------------------------------------------------------------- Claude extraction

from .extract import SCALES, _anthropic, filing_text  # noqa: E402

MODEL = "claude-haiku-5-5"
OIL_WORDS = re.compile(r"standardized measure|proved reserves|pv-10|pv10|present value of (estimated )?"
                       r"future net|12-month (unweighted )?average|first-day-of-the-month|"
                       r"mmboe|mboe|bcfe|net production|average realized", re.I)
FIELDS = ["standardized_measure", "pv10", "proved_reserves_mmboe", "proved_developed_mmboe",
          "oil_reserves_mmbbl", "ngl_reserves_mmbbl", "gas_reserves_bcf", "production_mmboe",
          "sec_oil_price", "sec_gas_price", "future_development_costs"]
SYSTEM = """You read the annual report (10-K, 20-F or 40-F) of an oil and gas \
producer and copy reserve numbers exactly as printed, for the latest year end. \
Rules:
- standardized_measure: "standardized measure of discounted future net cash \
flows relating to proved oil and gas reserves", total for the company \
(consolidated entities; if equity affiliates are shown separately, the \
consolidated total only, and say so). In money units of its table.
- pv10: PV-10 if the company discloses it (a non-GAAP pre-tax value). Money.
- Volumes: proved_reserves_mmboe (total proved reserves, oil equivalent), \
proved_developed_mmboe, oil_reserves_mmbbl, ngl_reserves_mmbbl, \
gas_reserves_bcf, production_mmboe (production of the year, oil equivalent). \
Copy each number EXACTLY as printed and give its unit exactly as printed in \
"unit" (MBbls, MMBbls, MBoe, MMBoe, Mcf, MMcf, Bcf, Bcfe, MMcfe, Tcfe...). Do \
NOT convert units: the field name only says which quantity it is. For a \
total printed only in gas equivalent (Bcfe, MMcfe, Tcfe) use \
proved_reserves_mmboe with that unit.
- sec_oil_price ($/bbl) and sec_gas_price ($/MMBtu or $/Mcf) used for the \
SEC reserve estimates (12-month average first-day-of-month prices).
- future_development_costs: future development costs in the standardized \
measure table (money, positive).
- Money values as printed with the scale of their table (scale field: units, \
thousands, millions, billions); give currency.
- Put each number found in "values" as {field, value}; leave out what is not \
printed. Never estimate.
- In evidence quote the lines used."""
SCHEMA = {
    "type": "object",
    "properties": {
        "has_reserves": {"type": "boolean"},
        "year_end": {"type": "string", "description": "YYYY-MM-DD"},
        "currency": {"type": "string"},
        "scale": {"type": "string", "enum": list(SCALES), "description": "scale of the money values"},
        "values": {"type": "array", "items": {
            "type": "object",
            "properties": {"field": {"type": "string", "enum": FIELDS}, "value": {"type": "number"},
                           "unit": {"type": "string", "description": "unit as printed"}},
            "required": ["field", "value", "unit"], "additionalProperties": False}},
        "evidence": {"type": "string"},
    },
    "required": ["has_reserves", "year_end", "currency", "scale", "values", "evidence"],
    "additionalProperties": False,
}
MONEY = ["standardized_measure", "pv10", "future_development_costs"]
VOLUMES = ["proved_reserves_mmboe", "proved_developed_mmboe", "oil_reserves_mmbbl",
           "ngl_reserves_mmbbl", "gas_reserves_bcf", "production_mmboe"]


def to_million_boe(value, unit: str, field: str) -> float:
    """Converts a volume as printed to the field's unit: million barrels (of
    oil equivalent) for liquids and totals, Bcf for gas. Gas equivalent
    totals (Bcfe...) to MMBoe at 6 Mcf = 1 boe. NaN for an unknown unit."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return np.nan
    u = re.sub(r"[^a-z]", "", (unit or "").lower())
    liquids = {"bbl": 1e-6, "bbls": 1e-6, "boe": 1e-6, "mbbl": 1e-3, "mbbls": 1e-3, "mboe": 1e-3,
               "mmbbl": 1, "mmbbls": 1, "mmboe": 1, "bbbl": 1e3, "bboe": 1e3, "mmbo": 1, "mbo": 1e-3}
    gas_bcf = {"cf": 1e-9, "mcf": 1e-6, "mmcf": 1e-3, "bcf": 1, "tcf": 1e3}
    gas_eq = {"mcfe": 1e-6, "mmcfe": 1e-3, "bcfe": 1, "tcfe": 1e3}     # in Bcfe
    if field == "gas_reserves_bcf":
        f = gas_bcf.get(u) or gas_eq.get(u)
        return v * f if f else np.nan
    if u in liquids:
        return v * liquids[u]
    if u in gas_eq:              # Bcfe -> MMBoe: 1 Bcf = 1e6 Mcf = 1/6 MMBoe
        return v * gas_eq[u] / 6
    if u in gas_bcf:
        return v * gas_bcf[u] / 6
    return np.nan


def _windows(text: str, budget: int = 280_000, width: int = 5000) -> str:
    spans = []
    for m in OIL_WORDS.finditer(text):
        a, b = max(0, m.start() - width // 4), m.start() + width
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    spans.sort(key=lambda sp: -len(re.findall(r"\d{1,3}(,\d{3})+", text[sp[0]:sp[1]])))
    out, used = [], 0
    for a, b in spans:
        if used >= budget:
            break
        out.append(text[a:b][: budget - used])
        used += b - a
    return "\n...\n".join(out)


def _exhibit_texts(r) -> str:
    """40-F: the financial statements and reserves sit in exhibits."""
    from .extract import html_to_text
    base = f"https://www.sec.gov/Archives/edgar/data/{int(r.cik)}/{r.accessionNumber.replace('-', '')}/"
    resp = client().get(base + "index.json")
    if resp.status_code != 200:
        return ""
    names = [i["name"] for i in resp.json().get("directory", {}).get("item", [])]
    parts = []
    for n in names:
        if re.search(r"ex-?99|dex99", n, re.I) and n.endswith(".htm"):
            path = store.raw_path("filings_text", f"{r.accessionNumber}.{n}.txt")
            if not path.exists():
                page = client().get(base + n)
                path.write_text(html_to_text(page.text) if page.status_code == 200 else "")
            parts.append(path.read_text())
    return "\n\n".join(parts)


def oil_text(r) -> str:
    text = filing_text(r.cik, r.accessionNumber, r.primaryDocument)
    if r.form.startswith("40-F"):
        text = text + "\n\n" + _exhibit_texts(r)
    return _windows(text)


def submit(name: str, tickers: list[str] | None = None) -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    f = latest_annual()
    if tickers:
        f = f[f["ticker"].isin(tickers)]
    store.save_table(f, f"{name}_set")
    reqs = []
    for r in f.itertuples():
        params = {"model": MODEL, "max_tokens": 6000,
                  "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
                  "system": SYSTEM,
                  "messages": [{"role": "user", "content":
                                f"Company {r.ticker}, form {r.form}. Annual report passages:\n\n{oil_text(r)}"}]}
        reqs.append(Request(custom_id=r.accessionNumber, params=MessageCreateParamsNonStreaming(**params)))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"{name}_batch.json")
    log.info("Oil batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str) -> pd.DataFrame:
    import json
    import time
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(30)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(batch_id):
        row = {"accessionNumber": res.custom_id, "status": res.result.type}
        if res.result.type == "succeeded":
            m = res.result.message
            tok[0] += m.usage.input_tokens
            tok[1] += m.usage.output_tokens
            txt = next((b.text for b in m.content if b.type == "text"), "")
            try:
                data = json.loads(txt)
                for item in data.pop("values", []) or []:
                    f_ = item.get("field")
                    if f_ in FIELDS:
                        if f_ in VOLUMES:
                            row[f_] = to_million_boe(item.get("value"), item.get("unit", ""), f_)
                            row[f_ + "_unit"] = item.get("unit")
                        else:
                            row[f_] = item.get("value")
                row.update(data)
            except json.JSONDecodeError:
                row["status"] = "bad_json"
        rows.append(row)
    out = pd.DataFrame(rows)
    for c_ in FIELDS:
        if c_ not in out:
            out[c_] = np.nan
    scale = out["scale"].map(SCALES).fillna(1)
    for c_ in MONEY:
        out[c_] = pd.to_numeric(out[c_], errors="coerce") * scale
    log.info("Oil tokens %d in / %d out, cost ~$%.3f", *tok, tok[0] / 1e6 * 0.05 + tok[1] / 1e6 * 0.25)
    store.save_table(out, f"{name}_results")
    return out


def check_units(d: pd.DataFrame) -> pd.DataFrame:
    """Sanity check on volumes: the standardized measure per barrel of oil
    equivalent (in USD) is a few dollars to a few tens of dollars.
    Over $200/boe the volumes are 1,000x too small (e.g. "Mboe" meaning
    millions in a Spanish report): fixed, flagged units_fixed. Under
    $0.1/boe, or a measure <= 0, it is unclear which number is wrong:
    flagged reserves_suspect and not used in valuation."""
    from . import fx
    d = d.copy()
    rates = fx.usd_rates()
    usd = fx.rate_on(rates, d["currency"].where(d["currency"].str.len() == 3),
                     pd.to_datetime(d["year_end"], errors="coerce").fillna(d["reportDate"]))
    sm_usd = d["standardized_measure"] * usd
    per_boe = sm_usd / d["proved_reserves_mmboe"] / 1e6
    small = per_boe > 200
    for c in VOLUMES:
        if c in d:
            d.loc[small, c] = d.loc[small, c] * 1e3
    d["units_fixed"] = small
    d["reserves_suspect"] = (per_boe < 0.1) | (d["standardized_measure"] <= 0)
    d["standardized_measure_usd"] = sm_usd
    return d


def build(names: list[str]) -> pd.DataFrame:
    """Table oil_reserves: Claude's numbers, the XBRL standardized measure
    first where the filing tags it, volumes sanity-checked."""
    frames = []
    for n in names:
        s = store.load_table(f"{n}_set")
        r = store.load_table(f"{n}_results")
        frames.append(s.merge(r, on="accessionNumber"))
    d = pd.concat(frames, ignore_index=True).drop_duplicates("cik", keep="last")
    x = store.load_table("oil_reserves_xbrl")[["accessionNumber", "standardized_measure", "sm_currency"]]
    d = d.merge(x.rename(columns={"standardized_measure": "sm_xbrl"}), on="accessionNumber", how="left")
    d["sm_source"] = np.where(d["sm_xbrl"].notna(), "xbrl",
                              np.where(d["standardized_measure"].notna(), "claude", None))
    d["standardized_measure"] = d["sm_xbrl"].fillna(d["standardized_measure"])
    d["currency"] = d["sm_currency"].fillna(d["currency"])
    d["year_end"] = pd.to_datetime(d["year_end"], errors="coerce").fillna(d["reportDate"])
    d = check_units(d)
    keep = ["cik", "ticker", "form", "accessionNumber", "year_end", "currency", "sm_source",
            "units_fixed", "reserves_suspect", "standardized_measure_usd"] + FIELDS
    out = d[[c for c in keep if c in d]]
    store.save_table(out, "oil_reserves")
    log.info("oil_reserves: %d producers, standardized measure %d (xbrl %d), reserves %d, "
             "units fixed %d, suspect %d", len(out), out["standardized_measure"].notna().sum(),
             (out["sm_source"] == "xbrl").sum(), out["proved_reserves_mmboe"].notna().sum(),
             out["units_fixed"].sum(), out["reserves_suspect"].sum())
    return out


def accuracy(name: str) -> pd.DataFrame:
    """Claude's standardized measure vs the XBRL value (within 1%)."""
    s = store.load_table(f"{name}_set")
    r = store.load_table(f"{name}_results")
    x = store.load_table("oil_reserves_xbrl")[["accessionNumber", "standardized_measure", "sm_currency"]]
    d = s.merge(r, on="accessionNumber").merge(x.rename(columns={"standardized_measure": "sm_xbrl"}),
                                               on="accessionNumber", how="left")
    d["sm_ok"] = (d["standardized_measure"] - d["sm_xbrl"]).abs() <= 0.01 * d["sm_xbrl"].abs()
    return d
