"""Env-driven service settings — the single place limits/bind/auth are read.

Everything the transport and the safety guards need is derived from the environment ONCE
via ``Settings.from_env()`` (localhost defaults). The multi-user step later widens exactly
this object (real auth key, tighter quotas, remote workdir) — no other file has to change.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _csv_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return tuple(h.strip().lower() for h in raw.split(",") if h.strip())


@dataclass(frozen=True)
class Settings:
    """Immutable per-process configuration. Frozen so a request can never mutate a limit."""

    # ── transport / bind ──────────────────────────────────────────────────────────────
    host: str = "127.0.0.1"          # localhost-only v1: DO NOT default to 0.0.0.0
    port: int = 8000

    # ── upload + extraction safety (untrusted zip) ────────────────────────────────────
    max_upload_bytes: int = 200 * 1024 * 1024        # reject the request body past this
    max_extracted_bytes: int = 2 * 1024 * 1024 * 1024  # zip-bomb cap on real bytes written
    max_zip_members: int = 200_000                    # zip-bomb cap on entry count

    # ── git clone safety (untrusted URL) ──────────────────────────────────────────────
    allowed_git_hosts: tuple[str, ...] = ("github.com",)  # SSRF allowlist; https only
    clone_timeout_s: int = 300

    # ── scan execution ────────────────────────────────────────────────────────────────
    scan_timeout_s: int = 900        # wall-clock budget for one driver.scan()
    max_concurrency: int = 2         # simultaneous scans; excess -> 503 busy
    workdir: str | None = None       # base temp dir for clones/extractions (None -> system temp)

    # ── auth seam (no-op on localhost; the multi-user extension point) ─────────────────
    api_key: str | None = None       # when set, POST /scan requires X-API-Key to match
    keystore_path: str | None = None # JSON keystore (id -> sha256(key)); enables multi-user
    per_user_concurrency: int = 2    # per-principal scan cap; from_env ties default to max_concurrency

    @classmethod
    def from_env(cls) -> "Settings":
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
