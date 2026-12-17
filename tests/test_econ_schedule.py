import pandas as pd

from scanner import econ_schedule as S

T = pd.Timestamp


def test_market_holidays_and_opex():
    h = S.market_holidays(2026)
    assert T("2026-04-03") in h          # Good Friday
    assert T("2026-07-03") in h          # July 4 on a Saturday -> Friday
    assert T("2026-11-26") in h and T("2026-12-25") in h
    h27 = S.market_holidays(2027)
    assert T("2027-12-24") in h27        # Christmas on a Saturday -> Friday
    assert T("2028-01-01") not in S.market_holidays(2028)   # NYSE: a Saturday New Year is not moved
    assert T("2025-04-17") in S.opex_days(2025)              # third Friday = Good Friday -> Thursday
    assert T("2026-12-18") in S.opex_days(2026)
    assert not S.is_business_day(T("2027-01-18")) and S.is_business_day(T("2027-01-19"))


def test_projection_picks_the_rule_that_worked():
    # first business day of every month (ISM-like): nth-weekday rules miss it
    days = []
    for m in pd.period_range("2024-01", "2026-12", freq="M"):
        d = m.start_time
        while not S.is_business_day(d):
            d += pd.Timedelta(days=1)
        days.append(d)
    rule, hit = S.best_rule(pd.Series(days))
    assert rule == "nth_business_day" and hit == 1.0
    g = pd.DataFrame({"day": days, "ny": [d + pd.Timedelta(hours=10) for d in days]})
    p = S.project(g, T("2026-12-17"), T("2027-02-20"))
    assert [x[0] for x in p] == [T("2027-01-04 10:00"), T("2027-02-01 10:00")]   # Jan 1 is a holiday
    assert all(x[1] == "projected" for x in p)


def test_projection_weekly_and_first_friday():
    thu = pd.date_range("2026-06-04", "2026-12-17", freq="7D")
    g = pd.DataFrame({"day": thu, "ny": thu + pd.Timedelta(hours=8, minutes=30)})
    p = S.project(g, T("2026-12-18"), T("2027-01-10"))
    assert [x[0].normalize() for x in p] == [T("2026-12-24"), T("2026-12-31"), T("2027-01-07")]
    fri = [S._from_rule(m.year, m.month, 4, 1) for m in pd.period_range("2025-06", "2026-12", freq="M")]
    g = pd.DataFrame({"day": fri, "ny": [d + pd.Timedelta(hours=8, minutes=30) for d in fri]})
    p = S.project(g, T("2026-12-17"), T("2027-01-31"))
    assert p[0][0] == T("2027-01-08 08:30")


def test_fed_speakers_and_times():
    from scanner import econ_others as O
    assert O._who("Fed Chair Warsh Speaks") == ("chair", "Warsh")
    assert O._who("Testimony - Chair Jerome H. Powell")[0] == "chair"
    assert O._who("Speech - Vice Chair for Supervision Michelle W. Bowman") == ("governor", "Michelle W. Bowman")
    assert O._who("FOMC Member Williams Speaks") == ("president", "Williams")
    assert O._surname("Lisa D. Cook") == "cook"
    assert O._fed_time("2:15 p.m.") == (14, 15) and O._fed_time("12:00 p.m.") == (12, 0)
    assert O._fed_time("9:00 a.m.") == (9, 0)
