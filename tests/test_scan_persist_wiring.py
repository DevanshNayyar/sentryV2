"""Fail-silent + env-gate contract for ``driver._maybe_persist`` (the scan -> Neo4j wiring).

Persistence is ADDITIVE (approach A): it must NEVER fail a scan (CLAUDE.md §0 — the verdict
crosses the Wall one-directionally; a parked backend cannot gate it). No DB needed — these prove
the wiring's honest-skip behavior in isolation; the faithful WRITE itself is certified by the
neo4j round-trip gate (``tests/test_graph_persist_roundtrip_e2e.py``).
"""
import driver
import graph_persist


class _G:  # a stand-in graph; the skip paths below never actually persist it
    nodes: list = []
    edges: list = []


def _boom(*_a, **_k):
    raise AssertionError("must not be reached")


def test_env_gate_off_skips_without_connecting(monkeypatch):
    monkeypatch.setenv("SENTRY_PERSIST", "0")
    # gated off -> returns None WITHOUT attempting to open a driver.
    monkeypatch.setattr(graph_persist, "collector_driver_from_env", _boom)
    assert driver._maybe_persist(_G()) is None


def test_backend_parked_skips(monkeypatch):
    monkeypatch.setenv("SENTRY_PERSIST", "1")
    monkeypatch.setattr(graph_persist, "collector_driver_from_env", lambda: None)  # parked/absent
    assert driver._maybe_persist(_G()) is None


def test_write_error_never_fails_scan(monkeypatch):
    monkeypatch.setenv("SENTRY_PERSIST", "1")

    class _Drv:
        closed = False

        def close(self):
            self.closed = True

    drv = _Drv()
    monkeypatch.setattr(graph_persist, "collector_driver_from_env", lambda: drv)
    monkeypatch.setattr(graph_persist, "persist_graph",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    # a write error is swallowed (best-effort): the scan gets None, not an exception, and the
    # driver is still closed (the finally in _maybe_persist).
    assert driver._maybe_persist(_G()) is None
    assert drv.closed is True
