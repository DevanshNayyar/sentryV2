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
