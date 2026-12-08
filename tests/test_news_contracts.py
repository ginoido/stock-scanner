from scanner.news_contracts import norm


def test_norm_strips_suffixes():
    assert norm("Lockheed Martin Corporation") == "LOCKHEED MARTIN"
    assert norm("The Boeing Company") == "BOEING"
    assert norm("RTX CORPORATION") == "RTX"
