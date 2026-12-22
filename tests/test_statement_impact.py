from scanner import statement_impact as si


def test_speaker_needs_a_statement_verb():
    assert si._speakers("Rigetti, IonQ stocks plunge after Nvidia CEO says 'useful' quantum computing is decades away") == ["huang"]
    assert si._speakers("Elon Musk warns of a recession") == ["musk"]
    assert si._speakers("Tesla deliveries rise, Musk's company reports") == []
    assert si._speakers("Huang family sells restaurant") == []


def test_kind_and_named_companies():
    assert si._kind("Trump signs executive order on drones") == "action"
    assert si._kind("Trump threatens tariffs on chips") == "plan_or_threat"
    assert si._kind("Buffett sees no bargains") == "remark"
    assert si._named("Boeing and Lockheed win") == ["BA", "LMT"]
