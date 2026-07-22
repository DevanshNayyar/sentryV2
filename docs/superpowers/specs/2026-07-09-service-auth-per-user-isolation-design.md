# Scan service — auth + per-user isolation

**Date:** 2026-07-09
**Branch:** `service-auth` (off `main`)
**Scope:** product plumbing **OUTSIDE the Wall** (CLAUDE.md §0) — no verdict logic, no schema
fact, no verdict gate. Both-polarity **API** tests only (authorized succeeds / unauthorized
rejected), per the task.

## Problem

`service/` is a thin FastAPI front door (drop a `.zip` / paste a public GitHub URL → `driver.scan`).
Its multi-user seams are stubbed: auth is a **single shared** `X-API-Key`, concurrency is one
**global** semaphore, and every scan materializes into an un-namespaced `mkdtemp` scratch. This
step turns the single shared key into **per-user identity** and gives each identity an **isolated
slice**: its own workspace, its own concurrency quota, and owner attribution on the response.

Non-goals (separate seams / YAGNI): persistent result store, killable subprocess workers, token
issuance / login / RBAC roles, rate-limiting beyond concurrency, binding to `0.0.0.0`.

## Design

### Continuity requirement (backward compatibility)

The change must not break localhost dev or the existing 34 service tests:

- **No keystore + no `SENTRY_SVC_API_KEY`** → **anonymous** mode: any request resolves to a fixed
  `Principal("local")` and passes (today's localhost pass-through).
- **`SENTRY_SVC_API_KEY` set** (no keystore) → single principal `"default"`, one key; missing/wrong
  key → 401 (today's single-key gate, `test_auth_seam_gates_when_key_configured`, still passes).
- **`SENTRY_SVC_KEYSTORE` set** → multi-user keystore.

### New module: `service/auth.py` — identity (one concern)

- `Principal` — frozen dataclass, `id: str` (stable user id). Nothing else.
- `AuthStore`:
  - Holds `{ sha256_hex(key) -> Principal }` and an `anonymous` flag.
  - `resolve(api_key: str | None) -> Principal | None` — anonymous mode returns
    `Principal("local")` for anything; otherwise hash the presented key and dict-look-up. sha256
    is non-invertible, so the lookup key is not the secret and there is no per-character timing
    leak. Missing/unknown key → `None`.
  - `AuthStore.from_keys({id: raw_key})` — hashes raw keys; convenience for tests and single-key
    mode.
  - `AuthStore.anonymous()` — the localhost pass-through store.
- `build_store(settings) -> AuthStore` — applies the precedence above (keystore file → single key →
  anonymous). Keeps `config.py` free of any `auth` import (no cycle).

**Keystore file format** (`SENTRY_SVC_KEYSTORE`, JSON, **hashes at rest, never raw keys**):

```json
{ "keys": [ {"id": "alice", "key_sha256": "<hex>"}, {"id": "bob", "key_sha256": "<hex>"} ] }
```

A raw key is hashed once, out of band, to populate the file (`sha256(key).hexdigest()`); the service
never sees or stores the raw key.

### New module: `service/slots.py` — fair concurrency (one concern)

- `SlotManager(global_cap: int, per_user_cap: int)` — a `threading.Lock` guarding a global counter
  and a `dict[str, int]` of per-principal counts.
- `acquire(principal_id: str)` — under the lock: if this principal is at `per_user_cap` → raise
  `QuotaExceeded`; else if global is at `global_cap` → raise `Busy`; else increment both. Ordering
  means a global-full failure never leaves a per-user increment behind (checked-before-incremented,
  single lock, no rollback needed).
- `release(principal_id: str)` — decrement both; delete the principal's entry when it reaches 0 (no
  unbounded dict growth from one-off users).
- Counters + lock (not `BoundedSemaphore`) so the quota tests are **deterministic without threads**.

### `service/config.py`

Add two fields (env-driven, same pattern as the rest):

- `keystore_path: str | None` ← `SENTRY_SVC_KEYSTORE`.
- `per_user_concurrency: int` ← `SENTRY_SVC_MAX_USER_CONCURRENCY`, **default = `max_concurrency`**.
  Defaulting to the global cap means anonymous/single-user localhost keeps its current behavior
  (one principal never hits a tighter per-user cap); a real deployment sets it to e.g. `1` to
  enforce fairness.

`Settings` stays a pure data object (no `auth`/`slots` import).

### `service/app.py`

- At startup: `auth_store = auth.build_store(settings)`; `slots = SlotManager(settings.max_concurrency,
  settings.per_user_concurrency)`.
- `require_principal(x_api_key) -> Principal` dependency (replaces `require_api_key`):
  `p = auth_store.resolve(x_api_key)`; `None` → `HTTPException(401, "invalid or missing X-API-Key")`;
  else return `p`. `POST /scan` receives the `Principal` via `Depends`.
- Concurrency: replace the lone global semaphore with `slots.acquire(principal.id)` /
  `slots.release(...)` in `try/finally`:
  - `QuotaExceeded` → **429** (`"you already have N scans running"`).
  - `Busy` → **503** (`"busy: N scans already running, retry shortly"`).
- Thread `principal` into `scan_service.run_scan(..., principal=principal)`.

### `service/scan_service.py`

- `run_scan(*, ..., principal: Principal | None = None)`.
- **Per-user workspace:** the scratch is created under `settings.workdir / _safe(principal.id)`
  (created first) instead of directly under `settings.workdir`. `principal.id` comes from the
  trusted keystore (not request input), but `_safe` restricts it to `[A-Za-z0-9._-]` and rejects
  path separators / `..` defensively. Anonymous → `local`.
- **Attribution:** `_serialize` adds `"owner": principal.id if principal else None`.
- Timeout and always-cleanup behavior unchanged.

### Error map (POST /scan)

| condition | status |
|---|---|
| missing / invalid `X-API-Key` (keystore or single-key mode) | **401** |
| per-user quota exceeded | **429** |
| global capacity reached | **503** |
| (unchanged) bad source combo / bad json | 400 |
| (unchanged) upload too large | 413 |
| (unchanged) unsupported content-type | 415 |
| (unchanged) unresolvable target | 422 |
| (unchanged) scan timeout | 504 |

## Tests (both-polarity, `service/tests/`)

The scan core is stubbed (no Joern) — these certify the transport/identity/isolation wiring.

`test_auth.py` (new):
- **Auth polarity (keystore):** valid key → 200 (stubbed scan); missing key → 401; wrong key → 401.
- **Anonymous:** no keystore, no api_key → 200 with **no** key sent (localhost pass-through).
- **AuthStore unit:** `resolve` returns the right `Principal` for a valid key, `None` for wrong,
  `Principal("local")` in anonymous mode.
- **Attribution:** authorized `POST /scan` response carries `owner == <principal id>`.
- **Workspace isolation:** `run_scan(principal=alice)` materializes under `workdir/alice/…` and
  `principal=bob` under `workdir/bob/…`; the two scratch roots differ and each contains its id
  (unit test on `scan_service`, stubbed extract/driver, asserting the `mkdtemp` dir).
- **SlotManager unit (deterministic):** same principal twice at `per_user_cap=1` → second raises
  `QuotaExceeded`; a **different** principal still acquires (isolation); at `global_cap` a fresh
  principal raises `Busy`; `release` restores the slot.
- **Endpoint mapping:** with the manager forced full for a principal → **429**; global full →
  **503**.

`test_app.py` (extend, keep existing green):
- Keep `test_auth_seam_gates_when_key_configured` passing under the new `build_store` single-key path.
- Add: anonymous mode lets a keyless request through; owner present on the relayed result.

## Files

| file | change |
|---|---|
| `service/auth.py` | **new** — `Principal`, `AuthStore`, `build_store` |
| `service/slots.py` | **new** — `SlotManager`, `Busy`, `QuotaExceeded` |
| `service/config.py` | add `keystore_path`, `per_user_concurrency` |
| `service/app.py` | `require_principal`; two-layer slots → 401/429/503; thread principal |
| `service/scan_service.py` | `principal` param; per-user workspace; `owner` in serialize |
| `service/tests/test_auth.py` | **new** — auth + attribution + workspace + quota both-polarity |
| `service/tests/test_app.py` | keep back-compat; add anonymous + owner assertions |
| `service/README.md` | document keystore, per-user quota, `owner` field, error map |
| `service/requirements.txt` | unchanged (stdlib `hashlib`/`hmac`/`json`/`threading` only) |

## Verification

`.venv/bin/python -m pytest service/tests/ -q` — full green, output pasted into the report. No new
runtime deps. Localhost defaults unchanged (anonymous pass-through, 2 concurrent).
