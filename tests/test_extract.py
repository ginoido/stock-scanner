import pandas as pd

from scanner import extract


def test_html_to_text_keeps_table_rows():
    raw = ("<html><body><p>CONSOLIDATED BALANCE SHEETS</p><table>"
           "<tr><td>Cash</td><td>$</td><td>1,234</td><td>(56</td><td>)</td></tr>"
           "</table><script>x=1</script></body></html>")
    text = extract.html_to_text(raw)
    assert "Cash | $1,234 | (56)" in text
    assert "x=1" not in text


def test_statements_part_skips_table_of_contents():
    toc = "Condensed Consolidated Balance Sheets ... 3\n" + "words " * 5000
    real = "Condensed Consolidated Balance Sheets\n" + "\n".join(f"Item {i} | 1,{i:03d},000" for i in range(20))
    part = extract.statements_part(toc + real, max_chars=10_000_000)
    assert part.find(real) >= 0
    assert len(part) < len(toc + real)


def test_scaled_sums_debt_lines_and_picks_quarter_column():
    import json
    lines = [{"label": "Debt payable within one year", "amount": 4154, "section": "current", "kind": "debt"},
             {"label": "Long-term debt", "amount": 19535, "section": "non_current", "kind": "debt"},
             {"label": "Finance lease liabilities", "amount": 10, "section": "non_current", "kind": "finance_lease"}]
    res = pd.DataFrame([
        {"accessionNumber": "a", "status": "succeeded", "scale": "millions", "debt_lines": json.dumps(lines),
         "cash": 22275, "revenue_three_months": 100, "revenue_year_to_date": 300,
         "net_income_three_months": -1.5, "net_income_year_to_date": 2, "period_end": "2026-09-30"},
        {"accessionNumber": "b", "status": "succeeded", "scale": "thousands", "debt_lines": "[]",
         "cash": 5, "revenue_three_months": None, "revenue_year_to_date": 900,
         "net_income_three_months": None, "net_income_year_to_date": 9, "period_end": "2026-12-31"},
    ])
    s = extract.scaled(res, pd.Series(["10-Q", "10-K"]))
    assert s.loc[0, "got_debt"] == 23_689e6
    assert s.loc[0, "got_debt_fl"] == 23_699e6
    assert s.loc[0, "got_cash"] == 22_275e6
    assert s.loc[0, "got_revenue"] == 100e6          # 10-Q: three-month column
    assert s.loc[0, "got_net_income"] == -1.5e6
    assert s.loc[1, "got_revenue"] == 900e3          # 10-K: full-year column
    assert s.loc[1, "got_debt"] == 0                 # empty list = no debt
    ok = extract._close(pd.Series([100.5, None, 90.0]), pd.Series([100.0, 5.0, 100.0]))
    assert ok.tolist() == [True, False, False]
