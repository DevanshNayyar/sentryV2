"""Fail-silent + env-gate contract for driver._maybe_refresh_canon (the scan -> sentry-reference
wiring). ADDITIVE (approach A): it must NEVER fail a scan (CLAUDE.md §0). No DB needed — these
prove the honest-skip behavior in isolation; the faithful WRITE is certified by the neo4j
round-trip gate (tests/test_canon_refresh_roundtrip_e2e.py)."""
import driver
import canon_refresh
import sbom_generate


class _Ctx:
    root = "/nonexistent/repo"
    scan_id = "wiretest"


def _boom(*_a, **_k):
    raise AssertionError("must not be reached")


def test_env_gate_off_skips_before_sbom(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "0")
    monkeypatch.setattr(sbom_generate, "generate_sbom", _boom)  # gated off -> never even generate
    assert driver._maybe_refresh_canon(_Ctx()) is None


def test_no_sbom_skips(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "1")
    monkeypatch.setattr(sbom_generate, "generate_sbom", lambda *_a, **_k: None)
    monkeypatch.setattr(canon_refresh, "reference_refresh_driver_from_env", _boom)  # no driver opened
    assert driver._maybe_refresh_canon(_Ctx()) is None


def test_backend_parked_skips(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "1")
    monkeypatch.setattr(sbom_generate, "generate_sbom", lambda *_a, **_k: "/tmp/sbom.json")
    monkeypatch.setattr(canon_refresh, "reference_refresh_driver_from_env", lambda: None)
    assert driver._maybe_refresh_canon(_Ctx()) is None


def test_refresh_error_never_fails_scan(monkeypatch):
    monkeypatch.setenv("SENTRY_REFRESH_CANON", "1")
    monkeypatch.setattr(sbom_generate, "generate_sbom", lambda *_a, **_k: "/tmp/sbom.json")

    class _Drv:
        closed = False

        def close(self):
            self.closed = True

    drv = _Drv()
    monkeypatch.setattr(canon_refresh, "reference_refresh_driver_from_env", lambda: drv)
    monkeypatch.setattr(canon_refresh, "refresh_canon",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    # a write error is swallowed (best-effort): the scan gets None, not an exception, and the
    # driver is still closed (the finally in _maybe_refresh_canon).
    assert driver._maybe_refresh_canon(_Ctx()) is None
    assert drv.closed is True
