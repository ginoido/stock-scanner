"""Country risk (method v5.3, user 2026-12-27): a company that operates in an
emerging market is discounted at more than a US one.

Premiums: Damodaran's table (ctryprem, twice a year, free): the country's
default spread and its equity risk premium above a mature market. They enter
valuation.cost_of_capital: cost of equity + beta x country premium, cost of
debt + default spread.

Which country (operations, not the legal address):
1. config/country_exposure.csv: hand-checked weights (MercadoLibre: address
   Uruguay, business Brazil / Mexico / Argentina).
2. statements in an emerging-market currency: that currency's country.
3. statements in USD / EUR / HKD ...: the business address (SEC), when it is
   an emerging market.
Developed markets (MSCI list) and pure domiciles (Bermuda, Cayman, Greek and
Monaco shipping offices): no premium, those companies earn worldwide.

    python -m scanner country-risk
"""
from __future__ import annotations

import io
import json
import logging

import pandas as pd

from . import store
from .settings import CONFIG_DIR, settings

log = logging.getLogger("scanner")

CURRENCY_COUNTRY = {
    "ARS": "Argentina", "BRL": "Brazil", "CLP": "Chile", "CNY": "China", "COP": "Colombia", "CZK": "Czech Republic",
    "EGP": "Egypt", "HUF": "Hungary", "IDR": "Indonesia", "INR": "India", "KRW": "Korea", "KZT": "Kazakhstan",
    "MXN": "Mexico", "MYR": "Malaysia", "PEN": "Peru", "PHP": "Philippines", "PLN": "Poland", "THB": "Thailand",
    "TRY": "Turkey", "TWD": "Taiwan", "VND": "Vietnam", "ZAR": "South Africa",
}
# business address -> country, for companies that report in a hard currency.
# Greece, Cyprus and Monaco are left out on purpose: shipping offices.
EMERGING_ADDRESS = {
    "Argentina", "Brazil", "Chile", "China", "Colombia", "Costa Rica", "Czech Republic", "Egypt", "Hungary", "India",
    "Indonesia", "Jordan", "Kazakhstan", "Korea", "Malaysia", "Mexico", "Panama", "Peru", "Philippines", "Poland",
    "South Africa", "Taiwan", "Thailand", "Turkey", "United Arab Emirates", "Uruguay", "Vietnam",
}
ADDRESS_NAMES = {"Korea, Republic of": "Korea", "Turkiye": "Turkey", "Viet Nam": "Vietnam"}


def parse_table(content: bytes) -> tuple[pd.Timestamp, pd.DataFrame]:
    sheet = pd.read_excel(io.BytesIO(content), sheet_name="ERPs by country", header=None)
    updated = pd.to_datetime(sheet.iloc[1, 1])
    h = next(i for i in range(20) if str(sheet.iloc[i, 0]).strip() == "Country")
    cols = [str(c).strip() for c in sheet.iloc[h]]
    d = sheet.iloc[h + 1:, [0, cols.index("Rating-based Default Spread"), cols.index("Country Risk Premium")]].copy()
    d.columns = ["country", "default_spread", "country_premium"]
    d["country"] = d["country"].astype(str).str.strip()
    for c in ("default_spread", "country_premium"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna().drop_duplicates("country").reset_index(drop=True)
    return updated, d.assign(updated=updated)


def collect() -> None:
    """The newest of Damodaran's files (the undated name can lag the dated ones)."""
    from .http import client
    base = settings()["damodaran"]["base_url"]
    yy = pd.Timestamp.today().year % 100
    best = None
    for name in ["ctryprem.xlsx"] + [f"ctryprem{m}{y}.xlsx" for y in (yy, yy - 1) for m in ("July", "Jan")]:
        try:
            r = client().get(base + name)
            if r.status_code != 200:
                continue
            got = parse_table(r.content)
        except Exception as e:   # noqa: BLE001 - a missing file name is normal
            log.info("Country risk %s: %s", name, str(e)[:100])
            continue
        if best is None or got[0] > best[0]:
            best = got
    if best is None:
        raise RuntimeError("Damodaran country risk table not available")
    missing = (set(CURRENCY_COUNTRY.values()) | EMERGING_ADDRESS) - set(best[1]["country"])
    if missing:
        log.warning("Country risk: not in Damodaran's table: %s", sorted(missing))
    store.save_table(best[1], "country_risk")
    log.info("Country risk: %d countries, updated %s", len(best[1]), best[0].date())


def business_address(cik: int) -> str | None:
    p = store.raw_path("sec", "submissions", f"CIK{int(cik):010d}.json")
    if not p.exists():
        return None
    b = (json.loads(p.read_text()).get("addresses") or {}).get("business") or {}
    name = b.get("stateOrCountryDescription") or b.get("country") or None
    return ADDRESS_NAMES.get(name, name)


def exposure(s: pd.DataFrame, address=business_address) -> pd.Series:
    """'Country:weight;...' per company, '' = no emerging-market exposure."""
    p = CONFIG_DIR / "country_exposure.csv"
    manual = pd.read_csv(p, keep_default_na=False).set_index("ticker")["weights"].to_dict() if p.exists() else {}
    cur = s["currency_original"] if "currency_original" in s else s["currency"]
    out = []
    for cik, ticker, c in zip(s["cik"], s["ticker"], cur):
        if ticker in manual:
            out.append(manual[ticker])
        elif c in CURRENCY_COUNTRY:
            out.append(CURRENCY_COUNTRY[c] + ":1")
        else:
            a = address(cik)
            out.append(f"{a}:1" if a in EMERGING_ADDRESS else "")
    return pd.Series(out, index=s.index, dtype=object)


def add(s: pd.DataFrame, table: pd.DataFrame | None = None, address=business_address) -> pd.DataFrame:
    if table is None:
        if not store.has_table("country_risk"):
            log.warning("No country_risk table: run `python -m scanner country-risk`")
            return s
        table = store.load_table("country_risk")
    t = table.set_index("country")
    s = s.copy()
    s["country_exposure"] = exposure(s, address)

    def weigh(text: str, column: str) -> float:
        total = 0.0
        for part in filter(None, text.split(";")):
            country, w = part.rsplit(":", 1)
            total += float(w) * float(t.at[country, column])
        return total

    s["country_premium"] = s["country_exposure"].map(lambda x: weigh(x, "country_premium"))
    s["country_default_spread"] = s["country_exposure"].map(lambda x: weigh(x, "default_spread"))
    n = s["country_premium"] > 0
    log.info("Country risk: %d companies with a premium (median %.1f%%)", int(n.sum()),
             100 * s.loc[n, "country_premium"].median() if n.any() else 0)
    return s
