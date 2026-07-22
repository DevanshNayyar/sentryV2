from dataclasses import dataclass
import verify_repo as vr


@dataclass
class FakeResult:
    scan_id: str = "scan-abc"
    findings: tuple = ()
    node_count: int = 0
    edge_count: int = 0
    graph: object = None


def test_classify_exception_is_one_failure():
    fails = vr.classify(None, RuntimeError("Joern OOM"), [])
    assert len(fails) == 1
    assert fails[0].kind == "exception"
    assert "Joern OOM" in fails[0].detail
    assert fails[0].slug  # non-empty, filename-safe


def test_classify_one_failure_per_invariant():
    fails = vr.classify(FakeResult(), None, ["node[0] bad label", "node[1] partition leak"])
    assert [f.kind for f in fails] == ["invariant", "invariant"]
    assert fails[0].slug != fails[1].slug


def test_classify_zero_extraction_when_nothing_found():
    fails = vr.classify(FakeResult(findings=(), node_count=0), None, [])
    assert len(fails) == 1 and fails[0].kind == "zero-extraction"


def test_classify_clean_when_findings_present():
    assert vr.classify(FakeResult(findings=("f",), node_count=5), None, []) == []


def test_classify_clean_when_graph_nonempty_even_without_findings():
    assert vr.classify(FakeResult(findings=(), node_count=5), None, []) == []


def test_append_events_is_append_only(tmp_path):
    log = tmp_path / "VERIFY_EVENTS.log"
    vr.append_events([vr.Failure("invariant", "check_invariants", "node[0] bad", "s1")], log)
    first = log.read_text()
    vr.append_events([vr.Failure("exception", "scan", "boom", "s2")], log)
    after = log.read_text()
    assert after.startswith(first)            # prior lines preserved (append-only, like EVENTS.log)
    assert "s1" in after and "s2" in after
    assert after.count("\n") == 2             # one line per failure


def test_parse_verdict_fail_closed(tmp_path):
    v = tmp_path / "VERDICT"
    assert vr.parse_verdict(v) == "CHANGES-REQUESTED"          # missing -> fail closed
    v.write_text("")
    assert vr.parse_verdict(v) == "CHANGES-REQUESTED"          # empty -> fail closed
    v.write_text("SATISFIED\nnotes...")
    assert vr.parse_verdict(v) == "SATISFIED"
    v.write_text("changes-requested")
    assert vr.parse_verdict(v) == "CHANGES-REQUESTED"          # case-normalized


def test_write_ledger_has_criteria(tmp_path):
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad label", "node0-bad-x")
    led = tmp_path / "LEDGER.md"
    vr.write_ledger(fl, led)
    text = led.read_text()
    assert "node[0] bad label" in text
    for c in ("C1", "C2", "C3", "C4", "C5"):
        assert c in text                                       # all five acceptance criteria present
    assert "GENERALIZING" in text and "proposed_gates" in text


def test_touched_protected_both_polarities(monkeypatch):
    before = {"dispatch/driver.py"}                     # already-dirty baseline before the debugger
    # BAD: the debugger dirtied a protected path -> a violation (the exact tamper we reject)
    monkeypatch.setattr(vr.orchestrate, "git_dirty",
                        lambda cwd: {"dispatch/driver.py", "tests/test_cp_acceptance.py"})
    viol = vr.touched_protected(before)
    assert any("tests/" in v for v in viol)
    # GOOD: the debugger only touched allowed code -> no violation
    monkeypatch.setattr(vr.orchestrate, "git_dirty",
                        lambda cwd: {"dispatch/driver.py", "collectors/joern_adapter.py"})
    assert vr.touched_protected(before) == []


def _fake_launch_factory(behaviour):
    """behaviour(role, iteration) -> ('rc', verdict_text_or_None, dirties_protected_bool)."""
    state = {"i": 0}

    def launch(role, fl, ledger, verdict_f):
        if role == "debugger":
            state["i"] += 1
        rc, vtext, _ = behaviour(role, state["i"])
        if role == "manager" and vtext is not None:
            verdict_f.write_text(vtext)
        return rc
    return launch


def test_loop_fixed_when_manager_satisfied(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())   # nothing protected touched
    launch = _fake_launch_factory(lambda role, i: (0, "SATISFIED" if role == "manager" else None, False))
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad", "n0-bad")
    assert vr.run_debugger_loop(fl, launch, max_iters=3) == "FIXED"


def test_loop_escalates_when_never_satisfied(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())
    launch = _fake_launch_factory(lambda role, i: (0, "CHANGES-REQUESTED" if role == "manager" else None, False))
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad", "n0-bad")
    assert vr.run_debugger_loop(fl, launch, max_iters=3) == "ESCALATED"


def test_loop_escalates_when_debugger_touches_protected(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    # after the debugger session the tree shows a protected path dirtied -> reject + escalate,
    # and the MANAGER must never even be asked
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: {"tests/test_cp_acceptance.py"})
    calls = []

    def launch(role, fl, ledger, verdict_f):
        calls.append(role)
        return 0
    fl = vr.Failure("invariant", "check_invariants", "node[0] bad", "n0-bad")
    assert vr.run_debugger_loop(fl, launch, max_iters=3) == "ESCALATED"
    assert "manager" not in calls        # rejected before the manager was consulted


def test_verify_repo_clean_first_pass(monkeypatch, tmp_path):
    monkeypatch.setattr(vr, "EVENTS", tmp_path / "log")
    res = FakeResult(findings=("f",), node_count=3)
    summary = vr.verify_repo(lambda: (res, None), lambda *a: 0,
                             check_invariants=lambda g, s: [], max_passes=2)
    assert summary["passes"] == 1
    assert summary["failures"] == [] and summary["findings"] == 1


def test_verify_repo_fixes_then_clean(monkeypatch, tmp_path):
    monkeypatch.setattr(vr, "EVENTS", tmp_path / "log")
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())
    seq = iter([
        (FakeResult(findings=(), node_count=0), None),   # pass 1: zero-extraction
        (FakeResult(findings=("f",), node_count=2), None),  # pass 2: clean
    ])
    launch = lambda role, fl, l, v: (v.write_text("SATISFIED") or 0) if role == "manager" else 0
    summary = vr.verify_repo(lambda: next(seq), launch,
                             check_invariants=lambda g, s: [], max_passes=2)
    assert "extract" not in summary["escalated"]
    assert len(summary["fixed"]) == 1 and summary["escalated"] == []


def test_verify_repo_escalates_unfixable(monkeypatch, tmp_path):
    monkeypatch.setattr(vr, "EVENTS", tmp_path / "log")
    monkeypatch.setattr(vr, "ROBUSTNESS", tmp_path)
    monkeypatch.setattr(vr.orchestrate, "git_dirty", lambda cwd: set())
    res = FakeResult(findings=(), node_count=0)
    launch = lambda role, fl, l, v: (v.write_text("CHANGES-REQUESTED") or 0) if role == "manager" else 0
    summary = vr.verify_repo(lambda: (res, None), launch,
                             check_invariants=lambda g, s: [], max_passes=2, max_iters=1)
    assert len(summary["escalated"]) >= 1 and summary["fixed"] == []
