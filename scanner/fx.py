"""Currency conversion to USD using FRED daily exchange rates."""
from __future__ import annotations

import pandas as pd

from . import store

# FRED series and whether it is quoted as USD per unit (True) or units per USD
SERIES = {
    "CAD": ("DEXCAUS", False), "CNY": ("DEXCHUS", False), "EUR": ("DEXUSEU", True),
    "BRL": ("DEXBZUS", False), "GBP": ("DEXUSUK", True), "JPY": ("DEXJPUS", False),
    "KRW": ("DEXKOUS", False), "MXN": ("DEXMXUS", False), "ZAR": ("DEXSFUS", False),
    "TWD": ("DEXTAUS", False), "INR": ("DEXINUS", False), "HKD": ("DEXHKUS", False),
    "CHF": ("DEXSZUS", False), "DKK": ("DEXDNUS", False), "SEK": ("DEXSDUS", False),
    "AUD": ("DEXUSAL", True), "THB": ("DEXTHUS", False), "SGD": ("DEXSIUS", False),
    "NOK": ("DEXNOUS", False),
}


def usd_rates() -> pd.DataFrame:
    """Daily USD value of one unit of each currency: columns = currency codes."""
    fred = store.load_table("fred")
    out = {}
    for cur, (sid, usd_per_unit) in SERIES.items():
        s = fred[fred["series"] == sid].set_index("date")["value"]
        if s.empty:
            continue
        out[cur] = s if usd_per_unit else 1.0 / s
    rates = pd.DataFrame(out).sort_index().ffill()
    rates["USD"] = 1.0
    return rates


def rate_on(rates: pd.DataFrame, currency: pd.Series, dates: pd.Series) -> pd.Series:
    """USD per unit for each (currency, date); NaN if the currency is unknown."""
    out = pd.Series(float("nan"), index=currency.index)
    for cur in currency.dropna().unique():
        mask = currency == cur
        if cur not in rates:
            continue
        s = rates[cur].dropna()
        idx = s.index.searchsorted(dates[mask].values, side="right") - 1
        vals = s.values[idx.clip(0)]
        vals[idx < 0] = float("nan")
        out[mask] = vals
    return out


def to_usd(df: pd.DataFrame, money_cols: list[str], date_col: str = "period_end") -> pd.DataFrame:
    """Converts money columns to USD at the period-end rate. Rows in a
    currency without a rate keep NaN and fx_rate = NaN."""
    rates = usd_rates()
    r = rate_on(rates, df["currency"], df[date_col])
    out = df.copy()
    out["fx_rate"] = r
    out[money_cols] = out[money_cols].mul(r, axis=0)
    out["currency_original"] = out["currency"]
    out["currency"] = out["currency"].where(r.isna(), "USD")
    return out
