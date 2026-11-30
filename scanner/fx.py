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


# Currencies FRED does not publish: daily rates from Yahoo ("ARS=X" = ARS per USD)
YAHOO_EXTRA = ["ARS", "CLP", "COP", "PEN", "PHP", "IDR", "KZT", "TRY", "VND", "ILS",
               "PLN", "HUF", "CZK", "NZD", "MYR", "EGP", "NGN", "SAR", "AED", "RUB",
               "UAH", "GEL", "KWD", "QAR", "PKR", "UYU"]


def collect_yahoo_fx() -> pd.DataFrame:
    """Daily units-per-USD for YAHOO_EXTRA plus any other currency our
    statements use that FRED lacks. Saved as table fx_yahoo."""
    import yfinance as yf
    curs = set(YAHOO_EXTRA)
    if store.has_table("fundamentals_latest"):
        curs |= set(store.load_table("fundamentals_latest", columns=["currency"])["currency"].dropna())
    curs -= set(SERIES) | {"USD"}
    frames = []
    for cur in sorted(curs):
        try:
            h = yf.Ticker(f"{cur}=X").history(period="max", auto_adjust=False)
        except Exception:
            continue
        if h.empty:
            continue
        frames.append(pd.DataFrame({"date": h.index.tz_localize(None).normalize(),
                                    "currency": cur, "per_usd": h["Close"].values}))
    df = pd.concat(frames, ignore_index=True)
    df = df[df["per_usd"] > 0]
    store.save_table(df, "fx_yahoo")
    return df


def usd_rates() -> pd.DataFrame:
    """Daily USD value of one unit of each currency: columns = currency codes."""
    fred = store.load_table("fred")
    out = {}
    for cur, (sid, usd_per_unit) in SERIES.items():
        s = fred[fred["series"] == sid].set_index("date")["value"]
        if s.empty:
            continue
        out[cur] = s if usd_per_unit else 1.0 / s
    if store.has_table("fx_yahoo"):
        y = store.load_table("fx_yahoo")
        for cur, g in y.groupby("currency"):
            if cur not in out:
                # 5-day median: Yahoo FX history has occasional bad ticks
                per_usd = g.drop_duplicates("date").set_index("date")["per_usd"].sort_index()
                out[cur] = 1.0 / per_usd.rolling(5, min_periods=1).median()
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
