import pandas as pd

from scanner import macro_board as mb


def _study(rows):
    return pd.DataFrame(rows, columns=["series", "asset", "window", "slope_z", "t_z", "n",
                                       "slope_z_1922", "t_z_1922", "slope_z_2326"])


def test_effects_pick_window_by_early_years_and_need_confirmation():
    s = _study([
        ("CPI x", "DGS2", "day", 4.0, 5.0, 90, 3.8, 4.5, 4.4),
        ("CPI x", "DGS2", "cum5", 5.0, 3.0, 90, 4.0, 1.0, 6.0),
        ("CPI x", "SPY", "day", -0.4, -3.0, 90, -0.6, -3.5, 0.2),   # later years flip sign
    ])
    e = mb.build_effects(s).set_index("asset")
    assert e.loc["DGS2", "window"] == "day" and bool(e.loc["DGS2", "clear"])
    assert not bool(e.loc["SPY", "clear"])


def test_effect_text_and_importance():
    s = _study([("CPI x", "DGS2", "day", 4.0, 5.0, 90, 3.8, 4.5, 4.4),
                ("CPI x", "XLK", "day", -0.3, -3.0, 90, -0.3, -2.5, -0.2)])
    e = mb.build_effects(s)
    txt = mb._effect_text("CPI x", e)
    assert "+4.00" in txt and "טכנולוגיה" in txt
    summ = pd.DataFrame([{"series": "CPI x", "spy_abs_ratio": 1.1, "dgs2_abs_ratio": 1.6},
                         {"series": "Weekly hours", "spy_abs_ratio": 1.2, "dgs2_abs_ratio": 1.8},
                         {"series": "Fed Interest Rate Decision", "spy_abs_ratio": 1.2, "dgs2_abs_ratio": 1.6}])
    imp = mb.importance(summ, e)
    assert imp["CPI x"] == "high" and imp["Fed Interest Rate Decision"] == "high"
    assert imp["Weekly hours"] == "medium"     # a big day alone (shared with payrolls) is not "high"


def test_page_worse_direction_and_moves():
    from scanner import macro_page as mp
    assert mp.worse_sign("Inflation Rate (yoy)") == 1
    assert mp.worse_sign("Unemployment Rate") == 1
    assert mp.worse_sign("Non Farm Payrolls") == -1
    s = _study([("CPI x", "SPY", "day", -0.4, -3.0, 90, -0.5, -3.5, -0.2),
                ("CPI x", "XLK", "day", -0.3, -3.0, 90, -0.3, -2.5, -0.2)])
    m = mp.moves("CPI x", mb.build_effects(s), -1.0)
    assert abs(m["SPY"] - 0.4) < 1e-9 and abs(m["sectors"]["XLK"] - 0.7) < 1e-9
    assert abs(m["sectors"]["XLU"] - 0.4) < 1e-9      # no own effect: moves with the market


def test_calendar_israel_time_and_special_days():
    from scanner import macro_page as mp
    assert mp._il(pd.Timestamp("2027-01-13 08:30")) == pd.Timestamp("2027-01-13 15:30")
    assert mp._il(pd.Timestamp("2027-03-17 08:30")) == pd.Timestamp("2027-03-17 14:30")   # US DST starts first
    sp = mp._special_days(pd.Timestamp("2026-12-01"), pd.Timestamp("2027-01-31"))
    assert any(k == "closed" for k, _ in sp[pd.Timestamp("2026-12-25")])
    assert any(k == "opex" for k, _ in sp[pd.Timestamp("2026-12-18")])
    assert any(k == "early" for k, _ in sp[pd.Timestamp("2026-12-24")])
