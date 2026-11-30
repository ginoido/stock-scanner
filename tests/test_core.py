import time

import pandas as pd

from scanner.http import RateLimiter
from scanner.sectors import classify
from scanner.sources.other import sponsor_query
from scanner.sources.sec import parse_company_facts
from scanner.universe import NOT_COMMON, apply_filters, normalize_symbol


def test_classify_special_sectors():
    assert classify("6022").sub_industry == "bank"
    assert classify("6798").sub_industry == "reit"
    assert classify("1311").sub_industry == "oil_gas_exploration_production"
    assert classify("2911").sub_industry == "oil_integrated_or_refining"
    assert classify("4911").sub_industry == "utility"
    assert classify("4953").sub_industry == "waste_management"
    assert classify("7372").sub_industry == "software"
    assert classify("3674").sub_industry == "semiconductors"
    assert classify("2834").sub_industry == "pharma_biotech"
    assert classify("6331").sub_industry == "insurance_property_casualty"
    assert classify("5331").sector == "Consumer Staples"
    assert classify("5961").sector == "Consumer Discretionary"
    assert classify("BDC").sub_industry == "bdc"
    assert classify(None).sector == "Unknown"
    assert classify("abc").sector == "Unknown"


def test_parse_company_facts_keeps_only_wanted():
    facts = {"cik": 1, "facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            {"val": 100, "start": "2024-01-01", "end": "2024-12-31", "fy": 2024,
             "fp": "FY", "form": "10-K", "filed": "2025-02-01", "accn": "a"},
            {"val": 5, "end": "2024-12-31", "form": "8-K", "filed": "2025-01-15", "accn": "b"},
        ]}},
        "SomethingElse": {"units": {"USD": [{"val": 1, "form": "10-K"}]}},
    }}}
    df = parse_company_facts(facts, concepts={"us-gaap": {"Revenues"}}, forms={"10-K"})
    assert len(df) == 1
    row = df.iloc[0]
    assert row["val"] == 100 and row["concept"] == "Revenues"
    assert row["filed"] == pd.Timestamp("2025-02-01")


def test_not_common_filter():
    assert NOT_COMMON.search("Acme Corp Warrants")
    assert NOT_COMMON.search("Bank 5.25% Preferred Series A")
    assert NOT_COMMON.search("Acme Acquisition Units")
    assert not NOT_COMMON.search("Energy Transfer LP Common Units")
    assert not NOT_COMMON.search("Apple Inc. - Common Stock")


def test_normalize_symbol():
    assert normalize_symbol("BRK.B") == "BRK-B"
    assert normalize_symbol("brk b") == "BRK-B"


def test_apply_filters_dedupes_share_classes():
    cfg = {"exchanges": ["NYSE", "Nasdaq"], "excluded_sic": ["6770"],
           "min_market_cap_usd": 300e6, "min_avg_dollar_volume_usd": 1e6}
    df = pd.DataFrame([
        {"cik": 1, "ticker": "GOOGL", "exchange": "Nasdaq", "sic": "7370", "market_cap": 2e12, "avg_dollar_volume": 5e9},
        {"cik": 1, "ticker": "GOOG", "exchange": "Nasdaq", "sic": "7370", "market_cap": 2e12, "avg_dollar_volume": 4e9},
        {"cik": 2, "ticker": "TINY", "exchange": "NYSE", "sic": "3571", "market_cap": 1e8, "avg_dollar_volume": 5e6},
        {"cik": 3, "ticker": "ILLQ", "exchange": "NYSE", "sic": "3571", "market_cap": 1e9, "avg_dollar_volume": 2e5},
        {"cik": 4, "ticker": "SPAC", "exchange": "NYSE", "sic": "6770", "market_cap": 5e8, "avg_dollar_volume": 2e6},
        {"cik": 5, "ticker": "OTCX", "exchange": "OTC", "sic": "3571", "market_cap": 5e9, "avg_dollar_volume": 2e7},
        {"cik": 6, "ticker": "GOOD", "exchange": "NYSE", "sic": "2834", "market_cap": 4e8, "avg_dollar_volume": 3e6},
    ])
    out = apply_filters(df, cfg)
    assert out["ticker"].tolist() == ["GOOGL", "GOOD"]
    assert out.loc[0, "all_tickers"] == "GOOGL,GOOG"


def test_missing_sic_code():
    from types import SimpleNamespace as R
    from scanner.universe import missing_sic_code
    assert missing_sic_code(R(sic="3571", name="X", files_10k=True, files_fund_reports=False)) == "3571"
    assert missing_sic_code(R(sic="", name="Gabelli Equity Trust", files_10k=False, files_fund_reports=True)) == "FUND"
    assert missing_sic_code(R(sic="", name="Bank OZK", files_10k=False, files_fund_reports=False)) == "6022"
    assert missing_sic_code(R(sic="", name="Main Street Capital", files_10k=True, files_fund_reports=True)) == "BDC"
    assert missing_sic_code(R(sic=None, name="Mystery", files_10k=False, files_fund_reports=False)) == ""


def test_closed_end_funds_excluded():
    cfg = {"exchanges": ["NYSE"], "excluded_sic": [], "min_market_cap_usd": 1, "min_avg_dollar_volume_usd": 1}
    df = pd.DataFrame([
        {"cik": 1, "ticker": "GAB", "exchange": "NYSE", "sic": "FUND", "market_cap": 2e9, "avg_dollar_volume": 5e6},
        {"cik": 2, "ticker": "MAIN", "exchange": "NYSE", "sic": "BDC", "market_cap": 5e9, "avg_dollar_volume": 5e7},
    ])
    assert apply_filters(df, cfg)["ticker"].tolist() == ["MAIN"]


def test_sponsor_query():
    assert sponsor_query("Vertex Pharmaceuticals Inc.") == "vertex pharmaceuticals"
    assert sponsor_query("ELI LILLY & Co") == "eli lilly"


def test_rate_limiter_spacing():
    rl = RateLimiter(20)
    t0 = time.monotonic()
    for _ in range(5):
        rl.wait()
    assert time.monotonic() - t0 >= 4 / 20 * 0.9


def test_clean_name_for_predecessors():
    from scanner.sources.sec import clean_name
    assert clean_name("ExxonMobil Holdings Corp") == clean_name("EXXON MOBIL CORP")
    assert clean_name("Navient Holdings, Inc.") == clean_name("Navient LLC")
    assert clean_name("Uranium Royalty Corp. /CA") == clean_name("Uranium Royalty Corp.")


def test_yahoo_details_resume(tmp_path, monkeypatch):
    import pandas as pd
    from scanner import settings, store
    from scanner.sources import yahoo
    monkeypatch.setattr(store, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(store, "CLEAN_DIR", tmp_path / "clean")
    calls = []

    def fake(tk):
        calls.append(tk)
        if tk == "C" and calls.count("C") == 1:
            raise RuntimeError("stopped")
        return {"info": pd.DataFrame({"ticker": [tk], "x": [1]})}

    monkeypatch.setattr(yahoo, "ticker_details", fake)
    try:
        yahoo.collect_details(["A", "B", "C", "D"], pause=0, save_every=2)
    except RuntimeError:
        pass
    assert not store.has_table("yahoo_info")
    yahoo.collect_details(["A", "B", "C", "D"], pause=0, save_every=2)
    assert calls == ["A", "B", "C", "C", "D"]        # A, B not downloaded again
    assert sorted(store.load_table("yahoo_info")["ticker"]) == ["A", "B", "C", "D"]
    assert not (tmp_path / "raw" / "yahoo_parts").exists()
