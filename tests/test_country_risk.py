import numpy as np
import pandas as pd

from scanner import country_risk as CR
from scanner import metrics as M
from scanner import valuation as V

TABLE = pd.DataFrame({"country": ["Brazil", "China", "Mexico", "Argentina", "Uruguay"],
                      "default_spread": [0.02, 0.006, 0.013, 0.06, 0.013],
                      "country_premium": [0.031, 0.009, 0.02, 0.093, 0.02]})


def _snap(**kw):
    n = len(kw["ticker"])
    base = {"cik": range(n), "currency": ["USD"] * n}
    return pd.DataFrame({**base, **kw})


def test_country_follows_operations_not_the_address():
    s = _snap(ticker=["AAA", "BBB", "CCC", "DDD", "MELI"],
              currency_original=["BRL", "USD", "USD", "EUR", "USD"])
    where = {0: "Cayman Islands", 1: "China", 2: "Bermuda", 3: "Netherlands", 4: "Uruguay"}
    out = CR.add(s, TABLE, address=where.get)
    assert out["country_exposure"].tolist()[:4] == ["Brazil:1", "China:1", "", ""]
    assert out["country_premium"].tolist()[:4] == [0.031, 0.009, 0.0, 0.0]
    assert abs(out["country_premium"].iloc[4] - (0.55 * 0.031 + 0.22 * 0.02 + 0.18 * 0.093)) < 1e-9


def _cost(premium, spread):
    s = pd.DataFrame({"beta_raw": [1.0, 1.0], "sub_industry": ["x", "x"], "market_cap": [60e9, 60e9],
                      "interest_coverage": [20.0, 20.0], "total_debt": [20e9, 20e9],
                      "country_premium": [0.0, premium], "country_default_spread": [0.0, spread]})
    return V.cost_of_capital(s, 0.045, 0.045)


def test_country_risk_raises_the_rates_and_lowers_peer_values():
    s = _cost(0.03, 0.02)
    assert abs((s["cost_of_equity"].iloc[1] - s["cost_of_equity"].iloc[0]) - 0.03 * s["beta"].iloc[1]) < 1e-9
    assert abs((s["cost_of_debt_pretax"].iloc[1] - s["cost_of_debt_pretax"].iloc[0]) - 0.02) < 1e-9
    for c in ("country_peer_factor_equity", "country_peer_factor_ev"):
        assert abs(s[c].iloc[0] - 1) < 1e-9 and 0.3 < s[c].iloc[1] < 0.9


def test_no_country_columns_changes_nothing():
    """The backtest has no premiums."""
    s = pd.DataFrame({"beta_raw": [1.0], "sub_industry": ["x"], "market_cap": [60e9], "interest_coverage": [20.0],
                      "total_debt": [20e9]})
    out = V.cost_of_capital(s, 0.045, 0.045)
    assert out["country_premium_equity"].iloc[0] == 0 and abs(out["country_peer_factor_ev"].iloc[0] - 1) < 1e-12


def test_rebuilt_operating_income_leaves_out_finance_income():
    # Cemig 2025: 5,670 + 2,061 - 982 = 6,749, the report's own line
    d = pd.DataFrame({"ttm_operating_income": [np.nan, 100.0], "ttm_pretax_income": [5670.0, 90.0],
                      "ttm_interest_expense": [-2061.0, 5.0], "ttm_finance_income": [982.0, 7.0],
                      "ttm_revenue": [42751.0, 1000.0]})
    assert M.ebit_of(d).tolist() == [6749.0, 100.0]
    # an insurer / payments company: the income is the business, left in
    assert M.ebit_of(d.assign(ttm_revenue=5000.0)).iloc[0] == 7731.0


def test_concession_spending_is_read_from_the_companys_own_tag():
    from scanner.extra_facts import parse_concession
    xml = b"""<x:xbrl xmlns:x="http://www.xbrl.org/2003/instance" xmlns:c="http://cemig.com/2025"
      xmlns:d="http://xbrl.org/2006/xbrldi">
      <x:context id="y"><x:period><x:startDate>2025-01-01</x:startDate><x:endDate>2025-12-31</x:endDate></x:period></x:context>
      <x:context id="part"><x:entity><x:segment><d:explicitMember dimension="a">b</d:explicitMember></x:segment></x:entity>
        <x:period><x:startDate>2025-01-01</x:startDate><x:endDate>2025-12-31</x:endDate></x:period></x:context>
      <x:unit id="u"><x:measure>iso4217:BRL</x:measure></x:unit>
      <x:unit id="v"><x:measure>iso4217:USD</x:measure></x:unit>
      <c:NewTag contextRef="y" unitRef="v">-980</c:NewTag><c:NewTag contextRef="y" unitRef="u">-5386</c:NewTag><c:OldTag contextRef="y" unitRef="u">7</c:OldTag>
      <c:NewTag contextRef="part" unitRef="u">-1</c:NewTag></x:xbrl>"""
    d = parse_concession(xml, ["NewTag", "OldTag"], 1, "a", "20-F", "2026-04-17")
    assert d.set_index("unit")["val"].to_dict() == {"BRL": 5386.0, "USD": 980.0}


def test_foreign_regulated_utilities_are_recognised():
    from scanner import sector_models as SM
    s = pd.DataFrame({"cik": [1157557, 1], "sub_industry": ["utility", "utility"], "total_assets": [100.0, 100.0]})
    assert SM.refine_sub_industry(s).tolist() == ["utility", "utility_merchant"]


def test_doubted_cash_flow_needs_review():
    """v5.4, Weibo: 3.9x the price on a 37% free cash flow yield."""
    from scanner import valuation as V
    s = pd.DataFrame({"fcf": [37.0, 37.0, 5.0, 37.0, None], "market_cap": [100.0] * 5})
    fam = pd.Series(["dcf", "dcf", "dcf", "sector", "dcf"])
    up = pd.Series([2.9, 1.0, 2.9, 2.9, 2.9])
    assert V.cash_doubted(s, up, fam).tolist() == [True, False, False, False, False]
