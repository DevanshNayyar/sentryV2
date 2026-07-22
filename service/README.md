# Sentry v2 scan service

A thin **localhost** front door: drop a `.zip` or paste a **public GitHub URL**, and it runs the
proven `sentry scan` (`dispatch.driver.scan`) against the repo and returns the Findings.

It sits **outside the Wall** (CLAUDE.md §0): it only materializes an untrusted repo on disk and
relays the verdict hub's immutable `ScanResult` outward. It decides no verdict and writes no
schema fact.

## Install & run

```bash
.venv/bin/python -m pip install -r service/requirements.txt
.venv/bin/python -m service            # serves http://127.0.0.1:8000
# or: .venv/bin/uvicorn service.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` for the drag-drop UI, or call the API:

```bash
# a public repo
curl -s -X POST http://127.0.0.1:8000/scan \
     -H 'content-type: application/json' \
     -d '{"github_url":"https://github.com/owner/repo"}' | jq

# a dropped zip
curl -s -X POST http://127.0.0.1:8000/scan -F file=@/path/to/repo.zip | jq
```

Response is the same shape `dispatch/cli.py` prints, plus a `source` breadcrumb:

```json
{ "source": {"kind":"github_url","url":"..."},
  "scan_id":"…","commit_sha":"…","nodes":123,"edges":456,
  "findings":[{"finding_type":"reachable_tainted_sink","verdict_query_version":"…",
               "confidence":"…","provenance":"…","evidence":["…"]}] }
```

> Requires **Joern** on the machine (found via `$JOERN_HOME` / `~/joern/joern-cli/bin`, per
> CLAUDE.md §10), exactly like the CLI. `sentry scan` is DB-independent — no Neo4j needed.

## Configuration (env)

| var | default | meaning |
|---|---|---|
| `SENTRY_SVC_HOST` | `127.0.0.1` | bind host (**keep localhost** for v1) |
| `SENTRY_SVC_PORT` | `8000` | bind port |
| `SENTRY_SVC_MAX_UPLOAD_BYTES` | `200MB` | reject a larger upload (413) |
| `SENTRY_SVC_MAX_EXTRACTED_BYTES` | `2GB` | zip-bomb cap on extracted bytes |
| `SENTRY_SVC_MAX_ZIP_MEMBERS` | `200000` | zip-bomb cap on entry count |
| `SENTRY_SVC_ALLOWED_GIT_HOSTS` | `github.com` | SSRF allowlist (https only) |
| `SENTRY_SVC_CLONE_TIMEOUT` | `300` | git clone timeout (s) |
| `SENTRY_SVC_SCAN_TIMEOUT` | `900` | per-scan wall-clock budget (s) |
| `SENTRY_SVC_MAX_CONCURRENCY` | `2` | simultaneous scans (global); excess → 503 |
| `SENTRY_SVC_WORKDIR` | system temp | base dir for clones/extractions |
| `SENTRY_SVC_API_KEY` | *(unset)* | single shared key: `POST /scan` requires matching `X-API-Key` (principal `default`) |
| `SENTRY_SVC_KEYSTORE` | *(unset)* | JSON keystore of `id → sha256(key)`; enables per-user auth (takes precedence over the single key) |
| `SENTRY_SVC_MAX_USER_CONCURRENCY` | = max concurrency | per-user simultaneous scans; excess → 429 |

## Safety

Untrusted input is guarded before any scan starts: **zip-slip** (path-traversal) and
**zip-bomb** (declared + real-written byte caps, member cap, symlink refusal) on uploads;
**SSRF** allowlist (https + host allowlist, no credentials/ssh/file, no localhost/IP) on URLs.
Every scan runs in a private temp tree that is always removed afterward.

## Multi-user (auth + per-user isolation)

`POST /scan` is authenticated to a **principal**, and each principal's work is isolated. Auth
runs in one of three modes, chosen at startup (`service/auth.py`):

| mode | when | behaviour |
|---|---|---|
| **anonymous** | no keystore, no `SENTRY_SVC_API_KEY` | every request resolves to `Principal("local")` — the localhost pass-through |
| **single key** | `SENTRY_SVC_API_KEY` set | one principal `default`; missing/wrong `X-API-Key` → 401 |
| **keystore** | `SENTRY_SVC_KEYSTORE` set | per-user API keys → principals; missing/unknown key → 401 |

The keystore is JSON, storing **sha256 hashes at rest — never raw keys**:

```json
{ "keys": [ {"id": "alice", "key_sha256": "<hex>"}, {"id": "bob", "key_sha256": "<hex>"} ] }
```

Hash a raw key out of band to populate it:

```bash
python -c "import hashlib,sys;print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" <raw-key>
```

**Per-user isolation** (`slots.py` + `scan_service.py`):
- **Workspace** — each principal's untrusted repo materializes under
  `<workdir>/sentry-users/<id>/…`, never sharing a temp root with another user.
- **Concurrency quota** — a per-principal scan cap (`SENTRY_SVC_MAX_USER_CONCURRENCY`) so one
  caller can't consume all slots and starve others.
- **Attribution** — every response carries an `owner` field (the principal id).

### Error map (`POST /scan`)

| condition | status |
|---|---|
| missing / invalid `X-API-Key` | 401 |
| per-user quota exceeded | 429 |
| global capacity reached | 503 |

> In anonymous/single-user mode the per-user cap equals the global cap, so a single caller's
> overflow surfaces as **429** (per-user) rather than 503 — for one user the two are equivalent.

Still stubbed for a later step (the core does not change): killable subprocess workers and a
persistent result store. `SENTRY_SVC_HOST=0.0.0.0` only after those land.
