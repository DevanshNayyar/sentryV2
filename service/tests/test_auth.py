"""Identity resolution: a key maps to its principal, wrong/missing keys resolve to None,
anonymous mode passes everything as Principal('local'), and the keystore file loads hashes."""
from __future__ import annotations

import hashlib
import json

import pytest

from service.auth import AuthStore, Principal, build_store, load_keystore


def _sha(k: str) -> str:
    return hashlib.sha256(k.encode()).hexdigest()


def test_from_keys_resolves_principal():
    store = AuthStore.from_keys({"alice": "keyA", "bob": "keyB"})
    assert store.resolve("keyA") == Principal("alice")
    assert store.resolve("keyB") == Principal("bob")


def test_wrong_and_missing_key_resolve_to_none():
    store = AuthStore.from_keys({"alice": "keyA"})
    assert store.resolve("nope") is None
    assert store.resolve(None) is None
    assert store.resolve("") is None


def test_anonymous_store_passes_everything():
    store = AuthStore.anonymous_store()
    assert store.resolve(None) == Principal("local")
    assert store.resolve("anything") == Principal("local")


def test_load_keystore_reads_hashes(tmp_path):
    ks = tmp_path / "keys.json"
    ks.write_text(json.dumps({"keys": [{"id": "carol", "key_sha256": _sha("keyC")}]}))
    store = load_keystore(ks)
    assert store.resolve("keyC") == Principal("carol")
    assert store.resolve("keyA") is None


def test_build_store_precedence(tmp_path):
    ks = tmp_path / "keys.json"
    ks.write_text(json.dumps({"keys": [{"id": "carol", "key_sha256": _sha("keyC")}]}))

    class S:  # minimal settings-like object
        keystore_path = None
        api_key = None

    # anonymous when neither configured
    assert build_store(S()).resolve(None) == Principal("local")
    # single-key mode
    s = S(); s.api_key = "secret"
    assert build_store(s).resolve("secret") == Principal("default")
    assert build_store(s).resolve("wrong") is None
    # keystore wins over single key
    s2 = S(); s2.api_key = "secret"; s2.keystore_path = str(ks)
    assert build_store(s2).resolve("keyC") == Principal("carol")
    assert build_store(s2).resolve("secret") is None


from service.slots import Busy, QuotaExceeded, SlotManager


def test_slots_per_user_quota_and_isolation():
    m = SlotManager(global_cap=10, per_user_cap=1)
    m.acquire("alice")
    with pytest.raises(QuotaExceeded):
        m.acquire("alice")            # same user, over their cap
    m.acquire("bob")                  # different user is NOT blocked (isolation)
    m.release("alice")
    m.acquire("alice")                # slot restored after release


def test_slots_global_cap_is_busy():
    m = SlotManager(global_cap=1, per_user_cap=5)
    m.acquire("alice")                # fills the single global slot
    with pytest.raises(Busy):
        m.acquire("bob")              # under bob's cap, but system is full
    m.release("alice")
    m.acquire("bob")                  # freed


from service.config import Settings


def test_settings_new_fields_default(monkeypatch):
    for v in ("SENTRY_SVC_KEYSTORE", "SENTRY_SVC_MAX_USER_CONCURRENCY", "SENTRY_SVC_MAX_CONCURRENCY"):
        monkeypatch.delenv(v, raising=False)
    s = Settings.from_env()
    assert s.keystore_path is None
    assert s.per_user_concurrency == s.max_concurrency     # defaults tie together


def test_settings_new_fields_from_env(monkeypatch):
    monkeypatch.setenv("SENTRY_SVC_KEYSTORE", "/tmp/keys.json")
    monkeypatch.setenv("SENTRY_SVC_MAX_CONCURRENCY", "4")
    monkeypatch.setenv("SENTRY_SVC_MAX_USER_CONCURRENCY", "1")
    s = Settings.from_env()
    assert s.keystore_path == "/tmp/keys.json"
    assert s.max_concurrency == 4 and s.per_user_concurrency == 1


from pathlib import Path

from service import scan_service


class _Result:
    scan_id = "s1"; commit_sha = "c1"; node_count = 1; edge_count = 2; findings = ()


@pytest.fixture
def _stub(monkeypatch):
    monkeypatch.setattr(scan_service.driver, "scan", lambda root, workdir: _Result())
    monkeypatch.setattr(scan_service, "extract_zip",
                        lambda data, dest, settings: (Path(dest).mkdir(parents=True, exist_ok=True) or Path(dest)))


def test_owner_stamped_on_result(_stub):
    out = scan_service.run_scan(zip_bytes=b"PK", settings=Settings(), principal=Principal("alice"))
    assert out["owner"] == "alice"


def test_owner_none_without_principal(_stub):
    out = scan_service.run_scan(zip_bytes=b"PK", settings=Settings())
    assert out["owner"] is None


def test_per_user_workspace_isolation(monkeypatch, tmp_path, _stub):
    seen = {}
    real = scan_service.tempfile.mkdtemp

    def _track(*a, **k):
        p = real(*a, **k)
        seen.setdefault(k.get("dir") or (a[2] if len(a) > 2 else None) or "?", p)
        return p

    monkeypatch.setattr(scan_service.tempfile, "mkdtemp", _track)
    scan_service.run_scan(zip_bytes=b"PK", settings=Settings(workdir=str(tmp_path)), principal=Principal("alice"))
    scan_service.run_scan(zip_bytes=b"PK", settings=Settings(workdir=str(tmp_path)), principal=Principal("bob"))
    dirs = list(seen.keys())
    assert any("alice" in d for d in dirs) and any("bob" in d for d in dirs)
    assert not any("alice" in d and "bob" in d for d in dirs)   # never share a root
