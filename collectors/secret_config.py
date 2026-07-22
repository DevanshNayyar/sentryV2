"""
Doc 10 — Secret & Config Collectors (breadth).

Proves the schema and framework carry finding types beyond reachability. The
load-bearing rule: a Secret records only a NON-REVERSIBLE fingerprint and a
location — the raw secret value is NEVER stored (Doc 1 Secret node, Doc 10).
Detection here is deterministic pattern matching, so provenance = proven.

This is breadth scaffolding for Phase 6; the gold flagship (P5) does not depend
on it. Only the AWS access-key-id detector is seeded; more patterns slot in
behind the same emit path.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from framework import Collector

# (kind, compiled pattern). New detectors slot in here behind the same emit path.
#   * AWS access key id: 'AKIA' + 16 base32-ish chars.
#   * GitHub personal access token (classic): 'ghp_' + 36 alphanumeric chars.
_PATTERNS = [
    ("aws_access_key_id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_pat", re.compile(r"\bghp_[0-9A-Za-z]{36}\b")),
]


def fingerprint(secret_value: str) -> str:
    """Non-reversible identity of a secret value. The raw value never persists;
    only this fingerprint does, so the same secret is one node without storing it."""
    return hashlib.sha256(secret_value.encode("utf-8")).hexdigest()


class SecretCollector(Collector):
    def collect(self, source_path: Path | str) -> dict:
        # Coerce a str path to Path at the boundary — a bare str has no .read_text()/.name and
        # raises "'str' object has no attribute 'read_text'" (same class as the dependency
        # SBOM crash, docs/robustness/attributeerror-str-object-has-no-attribu-70025555.md).
        source_path = Path(source_path)
        rel = source_path.name
        for lineno, line in enumerate(source_path.read_text().splitlines(), start=1):
            for kind, pattern in _PATTERNS:
                for match in pattern.findall(line):
                    self.emit_node("Secret", {
                        "fingerprint": fingerprint(match),     # only the hash, never `match`
                        "location": f"{rel}:{lineno}",
                        "kind": kind,
                        "provenance": "proven",
                    })
        return self.batch()


# Config keys of security interest (Doc 10). The collector RECORDS a setting whose key
# is one of these as a ConfigItem FACT; it does NOT decide the value is dangerous — that
# classification is a verdict (Doc 20, the Wall). Matching is EXACT on the key name, so a
# near-miss like 'debug_color' is never mistaken for the 'debug' flag. More keys slot in
# behind the same emit path, exactly as the secret collector seeds patterns.
_CONFIG_KEYS = frozenset({
    "debug",                # application debug-mode flag
    "allow_ingress_cidr",   # network ingress CIDR allow-list
    "ssl_verify",           # TLS certificate verification toggle
    "permit_root_login",    # remote root login toggle
})


class ConfigCollector(Collector):
    """Emits ConfigItem facts for security-relevant settings in a declared `key = value`
    config manifest. A ConfigItem records key + value + the resource_path identifying the
    setting; provenance = 'declared' — the value is read from a declared manifest, the
    same manifest-analysis rule the Dependency collector uses (Doc 2 §2.5).

    THE WALL: this records the FACT that a security-relevant setting exists with a given
    value. It never judges whether the value is dangerous; that is a verdict (Doc 20)."""

    def collect(self, source_path: Path | str) -> dict:
        # Coerce a str path to Path at the boundary (same class as the dependency SBOM crash,
        # docs/robustness/attributeerror-str-object-has-no-attribu-70025555.md).
        source_path = Path(source_path)
        rel = source_path.name
        for line in source_path.read_text().splitlines():
            stripped = line.strip()
            if not stripped or stripped[0] in "#;" or stripped.startswith("//"):
                continue  # blank or comment line
            if "=" not in stripped:
                continue
            raw_key, value = stripped.split("=", 1)
            key = raw_key.strip()
            if key in _CONFIG_KEYS:
                self.emit_node("ConfigItem", {
                    "resource_path": f"{rel}#{key}",
                    "key": key,
                    "value": value.strip(),
                    "provenance": "declared",   # read from a declared manifest (Doc 2 §2.5)
                })
        return self.batch()
