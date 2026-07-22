"""Fail-silent + env-gate contract for driver._maybe_fabric_flagship (composite flagship wiring).

ADDITIVE (like _maybe_persist / _maybe_refresh_canon): it must NEVER fail a scan (CLAUDE.md §0) and
never gate the in-memory verdict. No DB — proves the honest-skip behavior; the faithful composite
read + verdict_role write are certified by the neo4j gate."""
import driver
import reachable_vulnerable_dependency_purl as rvdp


class _Ctx:
    root = "/nonexistent/repo"
    scan_id = "wiretest"


def _boom(*_a, **_k):
    raise AssertionError("must not be reached")


def test_env_gate_off_skips_before_driver(monkeypatch):
    monkeypatch.setenv("SENTRY_FABRIC_VERDICT", "0")
    monkeypatch.setattr(rvdp, "verdict_driver_from_env", _boom)
    assert driver._maybe_fabric_flagship(_Ctx()) is None


def test_backend_parked_skips(monkeypatch):
    monkeypatch.setenv("SENTRY_FABRIC_VERDICT", "1")
    monkeypatch.setattr(rvdp, "verdict_driver_from_env", lambda: None)
    assert driver._maybe_fabric_flagship(_Ctx()) is None


def test_verdict_error_never_fails_scan(monkeypatch):
    monkeypatch.setenv("SENTRY_FABRIC_VERDICT", "1")

    class _Drv:
        closed = False

        def close(self):
            self.closed = True

    drv = _Drv()
    monkeypatch.setattr(rvdp, "verdict_driver_from_env", lambda: drv)
    monkeypatch.setattr(rvdp, "run_purl_verdict",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert driver._maybe_fabric_flagship(_Ctx()) is None
    assert drv.closed is True
