from scanner import claude_daily as cd


def test_budget_blocks_over_day_and_month(monkeypatch, tmp_path):
    state = {}
    monkeypatch.setattr(cd, "load_state", lambda: state)
    monkeypatch.setattr(cd, "mark_done", lambda step, **kw: state.__setitem__(step, kw))
    b = cd.Budget()
    assert b.allows(0.3, "a")
    b.spend(0.3)
    assert not b.allows(0.3, "b")            # day: 0.6 > 0.50
    assert b.allows(0.1, "c")
    state["claude"]["spent"][cd._month()] = cd.MONTH_BUDGET - 0.05
    b2 = cd.Budget()
    assert not b2.allows(0.1, "d")           # month cap
    assert b2.allows(0.04, "e")


def test_estimate_scales_with_runs():
    one = cd._estimate(320_000, 1)
    assert abs(cd._estimate(320_000, 1, runs=3) - 3 * one) < 1e-12
    assert one > 0
