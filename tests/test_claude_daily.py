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


def test_interim_reports_come_back_when_the_send_fails(monkeypatch, tmp_path):
    """A refused submit (403) must not leave the reports marked as checked."""
    import pandas as pd
    import pytest
    from scanner import interim, settings
    state = {}
    monkeypatch.setattr(cd, "load_state", lambda: state)
    monkeypatch.setattr(cd, "mark_done", lambda step, **kw: state.__setitem__(step, kw))
    monkeypatch.setattr(settings, "CLEAN_DIR", tmp_path)
    k = pd.DataFrame({"accessionNumber": ["with-statements", "press-release"]})
    monkeypatch.setattr(cd, "interim_candidates", lambda: k)

    def prepare(name, _):
        (tmp_path / f"{name}_set.parquet").write_bytes(b"x")
        return pd.DataFrame({"accessionNumber": ["with-statements"], "chars": [1000]})

    def refuse(name):
        raise RuntimeError("403")
    monkeypatch.setattr(interim, "prepare_new", prepare)
    monkeypatch.setattr(interim, "submit", refuse)
    with pytest.raises(RuntimeError):
        cd.run_interim(cd.Budget(), dry=False)
    assert state["claude"]["interim_checked"] == ["press-release"]
    assert not list(tmp_path.glob("*_set.parquet"))
