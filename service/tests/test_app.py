"""Transport contract: health/index up, exactly-one-source enforced, errors mapped to the right
status, findings relayed on success, and the auth seam gating when a key is configured. The scan
core is stubbed — no Joern runs here."""
from __future__ import annotations

from fastapi.testclient import TestClient

from service import app as app_module
from service.auth import AuthStore
from service.config import Settings
from service.materialize import MaterializeError
from service.slots import Busy, QuotaExceeded

client = TestClient(app_module.app)
_URL = {"github_url": "https://github.com/owner/repo"}


def test_health_ok():
    assert client.get("/health").json() == {"status": "ok"}


def test_index_serves_dragdrop_page():
    r = client.get("/")
    assert r.status_code == 200 and "Sentry v2" in r.text


def test_scan_requires_exactly_one_source():
    assert client.post("/scan", json={}).status_code == 400            # neither
    # both a file and a url -> also 400
    r = client.post("/scan", data={"github_url": _URL["github_url"]},
                    files={"file": ("r.zip", b"PK\x03\x04", "application/zip")})
    assert r.status_code == 400


def test_unsupported_content_type_is_415():
    r = client.post("/scan", content=b"raw", headers={"content-type": "text/plain"})
    assert r.status_code == 415


def test_bad_json_body_is_400():
    r = client.post("/scan", content=b"not json", headers={"content-type": "application/json"})
    assert r.status_code == 400


def test_success_relays_core_result(monkeypatch):
    monkeypatch.setattr("service.scan_service.run_scan", lambda **kw: {"relayed": True, "kw": sorted(kw)})
    r = client.post("/scan", json=_URL)
    assert r.status_code == 200 and r.json()["relayed"] is True


def test_materialize_error_maps_to_400(monkeypatch):
    def _boom(**kw):
        raise MaterializeError("git host 'evil.com' not in allowlist")
    monkeypatch.setattr("service.scan_service.run_scan", _boom)
    r = client.post("/scan", json={"github_url": "https://evil.com/o/r"})
    assert r.status_code == 400 and "allowlist" in r.json()["detail"]


def test_scan_timeout_maps_to_504(monkeypatch):
    from service.scan_service import ScanTimeout
    monkeypatch.setattr("service.scan_service.run_scan",
                        lambda **kw: (_ for _ in ()).throw(ScanTimeout("scan exceeded 900s")))
    r = client.post("/scan", json=_URL)
    assert r.status_code == 504


def test_auth_gates_when_keystore_configured(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.from_keys({"alice": "secret"}))
    monkeypatch.setattr("service.scan_service.run_scan", lambda **kw: {"ok": True})
    # missing/incorrect key -> 401
    assert client.post("/scan", json=_URL).status_code == 401
    assert client.post("/scan", json=_URL, headers={"X-API-Key": "nope"}).status_code == 401
    # correct key -> through
    r = client.post("/scan", json=_URL, headers={"X-API-Key": "secret"})
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_anonymous_mode_lets_keyless_request_through(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.anonymous_store())
    monkeypatch.setattr("service.scan_service.run_scan", lambda **kw: {"ok": True})
    assert client.post("/scan", json=_URL).status_code == 200        # no key needed on localhost


def test_owner_relayed_on_result(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.from_keys({"alice": "secret"}))
    monkeypatch.setattr("service.scan_service.run_scan", lambda **kw: {"owner": kw["principal"].id})
    r = client.post("/scan", json=_URL, headers={"X-API-Key": "secret"})
    assert r.status_code == 200 and r.json()["owner"] == "alice"


def test_quota_exceeded_maps_to_429(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.anonymous_store())

    def _quota(_pid):
        raise QuotaExceeded("you already have 1 scan(s) running")

    monkeypatch.setattr(app_module._slots, "acquire", _quota)
    assert client.post("/scan", json=_URL).status_code == 429


def test_global_busy_maps_to_503(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.anonymous_store())

    def _busy(_pid):
        raise Busy("busy: 2 scans already running, retry shortly")

    monkeypatch.setattr(app_module._slots, "acquire", _busy)
    assert client.post("/scan", json=_URL).status_code == 503
