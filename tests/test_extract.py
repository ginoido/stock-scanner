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


def test_scaled_and_close():
    res = pd.DataFrame([{"accessionNumber": "a", "scale": "millions", "short_term_debt": 4154,
                         "long_term_debt": 19535, "finance_leases": None, "cash": 22275,
                         "revenue": None, "net_income": -1.5, "period_end": "2026-09-30"}])
    s = extract.scaled(res)
    assert s.loc[0, "got_debt"] == 23_689e6
    assert s.loc[0, "got_cash"] == 22_275e6
    assert pd.isna(s.loc[0, "got_revenue"])
    ok = extract._close(pd.Series([100.5, None, 90.0]), pd.Series([100.0, 5.0, 100.0]))
    assert ok.tolist() == [True, False, False]
