# Scan service — auth + per-user isolation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline, per user's request) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the scan service's single shared `X-API-Key` into per-user identity, and give each identity an isolated slice — its own workspace, its own concurrency quota, and owner attribution on the response.

**Architecture:** A new `auth.py` resolves an API key → `Principal` (keystore of sha256 hashes; anonymous localhost pass-through when unconfigured). A new `slots.py` enforces a global + per-user concurrency cap under one lock. `app.py` gates `POST /scan` on a resolved `Principal` (401), maps the two caps to 429/503, and threads the principal into `scan_service.run_scan`, which now materializes under a per-user workspace and stamps `owner` on the result. All OUTSIDE the Wall — no verdict logic.

**Tech Stack:** Python 3.14, FastAPI, stdlib `hashlib`/`hmac`/`json`/`threading`/`re`. Tests via `pytest` + `fastapi.testclient`.

## Global Constraints

- OUTSIDE the Wall (CLAUDE.md §0): no verdict/severity/reachability/confidence authored; no schema fact written. Product plumbing only.
- No new runtime dependencies (stdlib + already-present FastAPI only).
- Backward compatible: **no keystore + no `SENTRY_SVC_API_KEY`** → anonymous `Principal("local")` pass-through (localhost unchanged); **`SENTRY_SVC_API_KEY` set** → single principal `"default"` (existing single-key gate preserved).
- Keystore stores **sha256 hashes at rest, never raw keys**.
- Run the gate via the venv: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/ -q`, from the worktree root.
- Commits omit any Claude co-author / "Generated with" trailer.

---

### Task 1: `service/auth.py` — identity resolution

**Files:**
- Create: `service/auth.py`
- Test: `service/tests/test_auth.py`

**Interfaces:**
- Produces: `Principal(id: str)` (frozen); `AuthStore.resolve(api_key: str | None) -> Principal | None`; `AuthStore.from_keys({id: raw_key}) -> AuthStore`; `AuthStore.anonymous_store() -> AuthStore`; `load_keystore(path) -> AuthStore`; `build_store(settings) -> AuthStore`.

- [ ] **Step 1: Write the failing test** — `service/tests/test_auth.py`

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'service.auth'`.

- [ ] **Step 3: Write minimal implementation** — `service/auth.py`

```python
"""Identity for the scan service — resolve an API key to a Principal.

OUTSIDE the Wall (CLAUDE.md §0): this decides only WHO is calling, never a verdict. The
keystore stores sha256 hashes of keys, never the raw keys. Three modes, chosen by
``build_store``: a JSON keystore file (multi-user), a single ``SENTRY_SVC_API_KEY`` (one
``default`` principal), or anonymous localhost pass-through when neither is configured.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Principal:
    """The authenticated caller. ``id`` is a stable, keystore-assigned user identifier."""

    id: str


_ANON = Principal("local")


def _sha256_hex(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


@dataclass
class AuthStore:
    """Resolves an API key to a Principal. An ``anonymous`` store passes everything as
    ``Principal('local')`` — the localhost default when no auth is configured."""

    by_hash: dict[str, Principal] = field(default_factory=dict)
    anonymous: bool = False

    def resolve(self, api_key: str | None) -> Principal | None:
        if self.anonymous:
            return _ANON
        if not api_key:
            return None
        # sha256 the presented key, then dict-look-up: the lookup key is a non-invertible
        # digest, not the secret, so there is no per-character timing oracle.
        return self.by_hash.get(_sha256_hex(api_key))

    @classmethod
    def anonymous_store(cls) -> "AuthStore":
        return cls(by_hash={}, anonymous=True)

    @classmethod
    def from_keys(cls, keys: dict[str, str]) -> "AuthStore":
        """From ``{principal_id: raw_key}`` — hashes the raw keys (tests / single-key mode)."""
        return cls(by_hash={_sha256_hex(k): Principal(pid) for pid, k in keys.items()})


def load_keystore(path) -> AuthStore:
    """Load a keystore file: ``{"keys": [{"id": .., "key_sha256": ..}, ...]}`` (hashes at rest)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    by_hash = {e["key_sha256"].strip().lower(): Principal(e["id"]) for e in data["keys"]}
    return AuthStore(by_hash=by_hash)


def build_store(settings) -> AuthStore:
    """Precedence: keystore file → single ``SENTRY_SVC_API_KEY`` → anonymous localhost."""
    if getattr(settings, "keystore_path", None):
        return load_keystore(settings.keystore_path)
    if getattr(settings, "api_key", None):
        return AuthStore.from_keys({"default": settings.api_key})
    return AuthStore.anonymous_store()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -q`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add service/auth.py service/tests/test_auth.py
git commit -m "service-auth: auth.py — per-user API-key keystore (sha256 at rest) + anonymous mode"
```

---

### Task 2: `service/slots.py` — fair per-user concurrency

**Files:**
- Create: `service/slots.py`
- Test: append to `service/tests/test_auth.py` (concurrency lives with the identity it isolates)

**Interfaces:**
- Produces: `SlotManager(global_cap: int, per_user_cap: int)` with `acquire(principal_id: str)` (raises `QuotaExceeded` | `Busy`) and `release(principal_id: str)`; exceptions `Busy`, `QuotaExceeded`.

- [ ] **Step 1: Write the failing test** — append to `service/tests/test_auth.py`

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'service.slots'`.

- [ ] **Step 3: Write minimal implementation** — `service/slots.py`

```python
"""Fair per-user concurrency for the scan service.

Two caps under one lock: a global ceiling (excess → ``Busy`` → 503) and a per-principal cap
(excess → ``QuotaExceeded`` → 429) so one caller cannot starve others. Counters + a lock (not
semaphores) so the state is inspectable and the tests are deterministic without threads. The
per-user cap is checked first: a user at their quota is told 429 ("it's you") even if the
system has global room.
"""
from __future__ import annotations

import threading


class Busy(Exception):
    """Global capacity reached — retry shortly. Maps to 503."""


class QuotaExceeded(Exception):
    """This principal already holds its per-user cap. Maps to 429."""


class SlotManager:
    def __init__(self, global_cap: int, per_user_cap: int) -> None:
        self._global_cap = global_cap
        self._per_user_cap = per_user_cap
        self._lock = threading.Lock()
        self._global = 0
        self._per_user: dict[str, int] = {}

    def acquire(self, principal_id: str) -> None:
        with self._lock:
            if self._per_user.get(principal_id, 0) >= self._per_user_cap:
                raise QuotaExceeded(f"you already have {self._per_user_cap} scan(s) running")
            if self._global >= self._global_cap:
                raise Busy(f"busy: {self._global_cap} scans already running, retry shortly")
            self._per_user[principal_id] = self._per_user.get(principal_id, 0) + 1
            self._global += 1

    def release(self, principal_id: str) -> None:
        with self._lock:
            n = self._per_user.get(principal_id, 0)
            if n <= 1:
                self._per_user.pop(principal_id, None)   # evict zeroed one-off users
            else:
                self._per_user[principal_id] = n - 1
            if self._global > 0:
                self._global -= 1
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -q`
Expected: PASS (7 tests total).

- [ ] **Step 5: Commit**

```bash
git add service/slots.py service/tests/test_auth.py
git commit -m "service-auth: slots.py — global + per-user concurrency caps (Busy/QuotaExceeded)"
```

---

### Task 3: `service/config.py` — keystore path + per-user cap

**Files:**
- Modify: `service/config.py`
- Test: append to `service/tests/test_auth.py`

**Interfaces:**
- Produces: `Settings.keystore_path: str | None`, `Settings.per_user_concurrency: int`; `from_env` reads `SENTRY_SVC_KEYSTORE` and `SENTRY_SVC_MAX_USER_CONCURRENCY` (default = resolved `max_concurrency`).
- Consumes: existing `Settings` (frozen dataclass, `from_env`).

- [ ] **Step 1: Write the failing test** — append to `service/tests/test_auth.py`

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -k settings -q`
Expected: FAIL — `TypeError`/`AttributeError` (unknown field `keystore_path`).

- [ ] **Step 3: Write minimal implementation** — edit `service/config.py`

In the dataclass body, under the auth seam section, add:

```python
    # ── auth seam (no-op on localhost; the multi-user extension point) ─────────────────
    api_key: str | None = None       # when set, POST /scan requires X-API-Key to match
    keystore_path: str | None = None # JSON keystore (id -> sha256(key)); enables multi-user
    per_user_concurrency: int = 2    # per-principal scan cap; from_env ties default to max_concurrency
```

In `from_env`, resolve `max_concurrency` once and tie the per-user default to it:

```python
        max_conc = _int_env("SENTRY_SVC_MAX_CONCURRENCY", 2)
        return cls(
            host=os.environ.get("SENTRY_SVC_HOST", "127.0.0.1"),
            port=_int_env("SENTRY_SVC_PORT", 8000),
            max_upload_bytes=_int_env("SENTRY_SVC_MAX_UPLOAD_BYTES", 200 * 1024 * 1024),
            max_extracted_bytes=_int_env("SENTRY_SVC_MAX_EXTRACTED_BYTES", 2 * 1024 * 1024 * 1024),
            max_zip_members=_int_env("SENTRY_SVC_MAX_ZIP_MEMBERS", 200_000),
            allowed_git_hosts=_csv_env("SENTRY_SVC_ALLOWED_GIT_HOSTS", ("github.com",)),
            clone_timeout_s=_int_env("SENTRY_SVC_CLONE_TIMEOUT", 300),
            scan_timeout_s=_int_env("SENTRY_SVC_SCAN_TIMEOUT", 900),
            max_concurrency=max_conc,
            workdir=os.environ.get("SENTRY_SVC_WORKDIR") or None,
            api_key=os.environ.get("SENTRY_SVC_API_KEY") or None,
            keystore_path=os.environ.get("SENTRY_SVC_KEYSTORE") or None,
            per_user_concurrency=_int_env("SENTRY_SVC_MAX_USER_CONCURRENCY", max_conc),
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -k settings -q`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add service/config.py service/tests/test_auth.py
git commit -m "service-auth: config — SENTRY_SVC_KEYSTORE + per-user concurrency (defaults to global cap)"
```

---

### Task 4: `service/scan_service.py` — per-user workspace + owner attribution

**Files:**
- Modify: `service/scan_service.py`
- Test: append to `service/tests/test_auth.py`

**Interfaces:**
- Consumes: `Principal` (Task 1); `Settings.workdir`.
- Produces: `run_scan(*, ..., principal: Principal | None = None)`; serialized dict gains `"owner": principal.id | None`; scratch is created under `<workdir>/sentry-users/<safe(owner)>/…`.

- [ ] **Step 1: Write the failing test** — append to `service/tests/test_auth.py`

```python
from pathlib import Path

from service import scan_service
from service.auth import Principal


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py -k "owner or workspace" -q`
Expected: FAIL — `run_scan()` got an unexpected keyword `principal` / `KeyError: 'owner'`.

- [ ] **Step 3: Write minimal implementation** — edit `service/scan_service.py`

Add imports near the top (after existing stdlib imports):

```python
import os
import re
```

Add the principal import after the `driver` import bootstrap:

```python
from service.auth import Principal  # noqa: E402
```

Add a path-safe helper and update `_serialize` to take an owner:

```python
_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def _safe_component(name: str) -> str:
    """A single, path-safe directory component. ``principal.id`` is trusted keystore data, but
    strip separators / leading dots defensively so no id can escape the per-user root."""
    cleaned = _SAFE.sub("_", name).lstrip(".")
    return cleaned or "user"
```

Change `_serialize(result, source)` → `_serialize(result, source, owner)` and add the field:

```python
def _serialize(result, source: dict, owner: str | None) -> dict:
    return {
        "source": source,
        "owner": owner,
        "scan_id": result.scan_id,
        "commit_sha": result.commit_sha,
        "nodes": result.node_count,
        "edges": result.edge_count,
        "findings": [
            {
                "finding_type": f.finding_type,
                "verdict_query_version": f.verdict_query_version,
                "confidence": f.confidence,
                "provenance": f.provenance,
                "evidence": list(f.evidence),
            }
            for f in result.findings
        ],
    }
```

Update `run_scan`'s signature and body:

```python
def run_scan(
    *,
    zip_bytes: bytes | None = None,
    github_url: str | None = None,
    filename: str | None = None,
    settings: Settings | None = None,
    principal: Principal | None = None,
) -> dict:
    settings = settings or Settings.from_env()
    if (zip_bytes is None) == (github_url is None):
        raise ValueError("provide exactly one of a zip upload or a github_url")

    owner_id = principal.id if principal else None
    base = settings.workdir or tempfile.gettempdir()
    user_base = os.path.join(base, "sentry-users", _safe_component(owner_id or "local"))
    os.makedirs(user_base, exist_ok=True)

    scratch = Path(tempfile.mkdtemp(prefix="sentry-svc-", dir=user_base))
    try:
        repo_dir = scratch / "src"
        if zip_bytes is not None:
            root = extract_zip(zip_bytes, repo_dir, settings)
            source = {"kind": "zip", "filename": filename}
        else:
            root = clone_repo(github_url, repo_dir, settings)
            source = {"kind": "github_url", "url": github_url}

        work = scratch / "work"
        work.mkdir(parents=True, exist_ok=True)
        result = _scan_with_timeout(str(root), str(work), settings.scan_timeout_s)
        return _serialize(result, source, owner_id)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_auth.py service/tests/test_scan_service.py -q`
Expected: PASS (existing scan_service tests still green — `owner` is additive; they don't assert the key set exhaustively).

- [ ] **Step 5: Commit**

```bash
git add service/scan_service.py service/tests/test_auth.py
git commit -m "service-auth: scan_service — per-user workspace subtree + owner attribution"
```

---

### Task 5: `service/app.py` — gate on Principal, map caps to 401/429/503

**Files:**
- Modify: `service/app.py`
- Modify: `service/tests/test_app.py` (update the single-key seam test to the new store; add anonymous + owner + mapping tests)
- Modify: `service/README.md`

**Interfaces:**
- Consumes: `auth.build_store`, `Principal` (Task 1); `SlotManager`, `Busy`, `QuotaExceeded` (Task 2); `Settings.per_user_concurrency` (Task 3); `run_scan(..., principal=…)` (Task 4).
- Produces: module-level `_auth_store`, `_slots`; `require_principal(x_api_key) -> Principal` dependency; `POST /scan` → 401/429/503 mapping.

- [ ] **Step 1: Write the failing tests** — replace the seam test and add cases in `service/tests/test_app.py`

Replace `test_auth_seam_gates_when_key_configured` with a version that swaps the store, and add anonymous / owner / mapping tests:

```python
from service.auth import AuthStore, Principal
from service.slots import Busy, QuotaExceeded


def test_auth_gates_when_keystore_configured(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.from_keys({"alice": "secret"}))
    monkeypatch.setattr("service.scan_service.run_scan", lambda **kw: {"ok": True})
    assert client.post("/scan", json=_URL).status_code == 401                                  # missing
    assert client.post("/scan", json=_URL, headers={"X-API-Key": "nope"}).status_code == 401   # wrong
    r = client.post("/scan", json=_URL, headers={"X-API-Key": "secret"})                        # valid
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
    def _quota(_pid): raise QuotaExceeded("you already have 1 scan(s) running")
    monkeypatch.setattr(app_module._slots, "acquire", _quota)
    assert client.post("/scan", json=_URL).status_code == 429


def test_global_busy_maps_to_503(monkeypatch):
    monkeypatch.setattr(app_module, "_auth_store", AuthStore.anonymous_store())
    def _busy(_pid): raise Busy("busy: 2 scans already running, retry shortly")
    monkeypatch.setattr(app_module._slots, "acquire", _busy)
    assert client.post("/scan", json=_URL).status_code == 503
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/test_app.py -q`
Expected: FAIL — `app_module` has no `_auth_store` / `_slots`.

- [ ] **Step 3: Write minimal implementation** — edit `service/app.py`

Replace the imports + seam + semaphore. New top section:

```python
from __future__ import annotations

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from service import auth, scan_service
from service.auth import Principal
from service.config import Settings
from service.materialize import MaterializeError
from service.scan_service import ScanTimeout
from service.slots import Busy, QuotaExceeded, SlotManager

settings = Settings.from_env()
app = FastAPI(title="Sentry v2 scan service", version="0.1.0")

# Identity + fair concurrency, built once from the process settings. Both are module-level so a
# test can swap them; a redeploy re-reads settings/keystore at startup.
_auth_store = auth.build_store(settings)
_slots = SlotManager(settings.max_concurrency, settings.per_user_concurrency)


def require_principal(x_api_key: str | None = Header(default=None)) -> Principal:
    """Auth gate. Anonymous store (localhost default) resolves any caller to Principal('local');
    a configured keystore/single-key rejects an unknown/missing key with 401."""
    principal = _auth_store.resolve(x_api_key)
    if principal is None:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")
    return principal
```

Delete the old `import threading`, `_SCAN_SLOTS`, and `require_api_key`.

Rewrite the `scan` endpoint signature + slot handling:

```python
@app.post("/scan")
async def scan(request: Request, principal: Principal = Depends(require_principal)) -> JSONResponse:
    """Run one scan for the authenticated ``principal``. Accepts multipart (``file`` and/or
    ``github_url``) or JSON ``{"github_url": "..."}``. Exactly one source must be supplied."""
    ctype = request.headers.get("content-type", "")
    zip_bytes: bytes | None = None
    github_url: str | None = None
    filename: str | None = None

    if ctype.startswith("application/json"):
        try:
            body = await request.json()
        except Exception as exc:  # noqa: BLE001 — malformed JSON is a client error
            raise HTTPException(status_code=400, detail=f"invalid json body: {exc}")
        github_url = (body or {}).get("github_url")
    elif ctype.startswith("multipart/form-data"):
        form = await request.form()
        url_field = form.get("github_url")
        github_url = str(url_field) if url_field else None
        upload = form.get("file")
        if upload is not None and hasattr(upload, "read"):
            filename = getattr(upload, "filename", None)
            zip_bytes = await _read_capped(upload, settings.max_upload_bytes)
    else:
        raise HTTPException(
            status_code=415,
            detail="send multipart/form-data (file and/or github_url) or application/json",
        )

    if (zip_bytes is None) == (github_url is None):
        raise HTTPException(
            status_code=400, detail="provide exactly one of a .zip upload or a github_url")

    try:
        _slots.acquire(principal.id)
    except QuotaExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except Busy as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    try:
        from starlette.concurrency import run_in_threadpool

        result = await run_in_threadpool(
            scan_service.run_scan,
            zip_bytes=zip_bytes,
            github_url=github_url,
            filename=filename,
            settings=settings,
            principal=principal,
        )
    except MaterializeError as exc:  # unsafe/unusable input -> client error
        raise HTTPException(status_code=400, detail=str(exc))
    except ScanTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc))
    except ValueError as exc:  # unresolvable target / bad arg combination
        raise HTTPException(status_code=422, detail=str(exc))
    finally:
        _slots.release(principal.id)

    return JSONResponse(result)
```

Leave `health`, `_read_capped`, `index`, and `_INDEX_HTML` unchanged.

- [ ] **Step 4: Run the full service suite to verify green**

Run: `/Users/krishkuchroo/Documents/sentryV2/.venv/bin/python -m pytest service/tests/ -q`
Expected: PASS (all existing + new).

- [ ] **Step 5: Update `service/README.md`**

Add to the config table (after the `SENTRY_SVC_API_KEY` row):

```markdown
| `SENTRY_SVC_KEYSTORE` | *(unset)* | JSON keystore of `id → sha256(key)`; enables multi-user auth |
| `SENTRY_SVC_MAX_USER_CONCURRENCY` | = max concurrency | per-user simultaneous scans; excess → 429 |
```

Replace the "Multi-user later" section with a short "Multi-user" section describing: per-user API keys (keystore of sha256 hashes; `X-API-Key` → principal, 401 on unknown), per-user workspace (`<workdir>/sentry-users/<id>/…`), owner attribution (`owner` field), per-user quota (429 vs global 503), and the three modes (anonymous / single key / keystore). Note that a raw key is hashed out of band: `python -c "import hashlib,sys;print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" <key>`.

- [ ] **Step 6: Commit**

```bash
git add service/app.py service/tests/test_app.py service/README.md
git commit -m "service-auth: app — gate POST /scan on Principal (401), map per-user/global caps to 429/503, stamp owner"
```

---

## Self-Review

**1. Spec coverage:**
- Per-user API keys / keystore / anonymous / single-key precedence → Task 1. ✓
- Per-user concurrency quota → Task 2 + wired in Task 5. ✓
- Config fields (keystore path, per-user cap default = global) → Task 3. ✓
- Per-user workspace + owner attribution → Task 4. ✓
- 401/429/503 mapping + `require_principal` + thread principal → Task 5. ✓
- Both-polarity tests (valid/missing/wrong key, anonymous, owner, quota vs isolation vs busy) → Tasks 1,2,4,5. ✓
- README (config table, error map, keystore hashing) → Task 5 Step 5. ✓
- No new deps; OUTSIDE the Wall → honored throughout. ✓

**2. Placeholder scan:** No TBD/TODO; every code step shows full code. ✓

**3. Type consistency:** `Principal(id)`, `AuthStore.resolve/from_keys/anonymous_store`, `load_keystore`, `build_store`, `SlotManager.acquire/release`, `Busy`/`QuotaExceeded`, `run_scan(..., principal=)`, `_serialize(result, source, owner)`, module-level `_auth_store`/`_slots` — names used identically across Tasks 1→5. ✓

**Note on a benign behavior change:** in anonymous/single-user mode the per-user cap equals the global cap, so a single caller's overflow is reported as **429** (per-user) rather than the old **503**. No existing test asserts 503; documented in the README error map.
