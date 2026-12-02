from scanner.sources import eodhd


def test_mask_hides_token(monkeypatch):
    monkeypatch.setenv("SCANNER_EODHD_API_KEY", "secret12345")
    url = "https://eodhd.com/api/eod/AAPL.US?fmt=json&api_token=secret12345&from=2020"
    out = eodhd.mask(url)
    assert "secret12345" not in out
    assert "api_token=***" in out and "from=2020" in out
    assert "secret12345" not in eodhd.mask("error: key secret12345 bad")
