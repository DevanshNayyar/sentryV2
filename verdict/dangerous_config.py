"""verdict/dangerous_config — a dangerous configuration setting on a reachable surface.

A verdict shape (Doc 20 / Doc 21 verdict layer). It FIRES iff a ``ConfigItem`` FACT is
dangerous BY THE VERDICT'S POLICY and its resource is on a REACHABLE surface; otherwise it
stays SILENT.

THE WALL (CLAUDE.md §0). The collector (``collectors/secret_config.ConfigCollector``)
records only the *fact* — a ``ConfigItem`` node (``resource_path``, ``key``, ``value``,
``provenance``) — below the Wall through ``collectors/framework.py``. It matches on the key
name alone and NEVER decides a value is dangerous (see that collector's docstring). This
module is where that judgement lives: it READS the recorded facts and applies a
deterministic, version-controlled DANGER POLICY, then conjoins reachability. FIRE/SILENT is
the output of that fixed predicate, not prose — a value the model never picks.

TWO AXES the verdict must get right (both proven by G-VERDICT-CONFIG, §1.4):

  * value axis — ``debug=True`` is dangerous, ``debug=False`` is safe. A ``decide()`` keyed
    only on the *key name* would wrongly fire on the safe value; the policy inspects the
    value.
  * reachability axis — a dangerous value on an UNreachable resource stays SILENT. A
    ``decide()`` that ignored reachability would wrongly fire; the conjunction requires the
    resource_path to be on the reachable surface.

THE DANGER POLICY (deterministic, keyed by the config key the collector already gates on in
``secret_config._CONFIG_KEYS``). Each entry is a pure predicate over the recorded value; a
key with no policy is never dangerous (the verdict fires only on what it has an explicit
rule for — a false negative is preferred to a value the policy did not actually judge). The
predicate is exactly what the graph-backed read below encodes as a Cypher ``WHERE`` clause;
this Python table is its no-db shadow (the established verdict precedent —
cf. ``secret_reachable._best_reach_provenance`` shadowing ``REACHABLE_SECRET_READ``).

CONFIDENCE / PROVENANCE (Doc 2 §3, weakest-edge cap). A ``ConfigItem`` is read from a
declared manifest (``provenance='declared'``); reachability here is supplied as an opaque
set of resource_paths, so the honest bottleneck of a firing finding is the config fact's own
provenance: ``strict`` iff it is ``proven`` (a config proven by static analysis, not merely
declared), else ``provisional``. When several configs fire, the Finding takes the
strongest-bottleneck (most-confident) one — never a number a model picks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

# schema Finding.finding_type — the STRING id this verdict stamps on its Finding.
FINDING_TYPE = "dangerous_config"
# Version-controlled query id (schema Finding.verdict_query_version). Bump on a semantics
# change — including any change to the DANGER POLICY below (the policy IS the query).
VERDICT_QUERY_VERSION = "dangerous_config/v1"

# Provenance strength (Doc 2 §2.1: proven > declared > inferred; 'human' a cap floor).
_STRENGTH = {"proven": 3, "declared": 2, "inferred": 1, "human": 0}

# Deterministic value interpretation. Booleans in config manifests are written many ways;
# the policy normalizes them ONE fixed way so 'True'/'1'/'on' all read as enabled.
_TRUTHY = frozenset({"true", "1", "yes", "on", "enabled"})
_FALSY = frozenset({"false", "0", "no", "off", "disabled"})
# CIDRs that expose a resource to the entire internet.
_WORLD_OPEN_CIDRS = frozenset({"0.0.0.0/0", "::/0"})


def _norm(value: str) -> str:
    return (value or "").strip().lower()


def _is_truthy(value: str) -> bool:
    return _norm(value) in _TRUTHY


def _is_falsy(value: str) -> bool:
    return _norm(value) in _FALSY


# key -> (value -> is_dangerous?). Mirrors secret_config._CONFIG_KEYS: the collector RECORDS
# a ConfigItem for each of these keys; the verdict JUDGES which recorded values are dangerous.
_DANGER_POLICY: dict[str, Callable[[str], bool]] = {
    # debug mode enabled leaks stack traces / internals to callers.
    "debug": _is_truthy,
    # TLS certificate verification turned OFF -> silent MITM.
    "ssl_verify": _is_falsy,
    # remote root login permitted.
    "permit_root_login": _is_truthy,
    # ingress opened to the entire internet.
    "allow_ingress_cidr": lambda v: _norm(v) in _WORLD_OPEN_CIDRS,
}

# The graph-backed read the pure decide() below shadows. Runs over the composite's live
# constituent (sentry-fabric.live) in the control-plane; the no-db gate proves the pure
# shadow instead so it needs no Joern/DB at gate-time. The DANGER POLICY appears here as the
# WHERE predicate (the value axis) conjoined with reachability of the config's resource — the
# same two axes decide() computes. $reachable_resource_paths is precomputed by the
# reachability read (the exposed-EntryPoint -> ... -> resource walk), identical in spirit to
# reachable_vulnerable_dependency.
DANGEROUS_CONFIG_READ = """
USE `sentry-fabric`.live
MATCH (ci:ConfigItem {scan_id: $scan_id})
WHERE ci.resource_path IN $reachable_resource_paths
  AND (
        (ci.key = 'debug'             AND toLower(trim(ci.value)) IN $truthy) OR
        (ci.key = 'permit_root_login' AND toLower(trim(ci.value)) IN $truthy) OR
        (ci.key = 'ssl_verify'        AND toLower(trim(ci.value)) IN $falsy)  OR
        (ci.key = 'allow_ingress_cidr' AND toLower(trim(ci.value)) IN $world_open_cidrs)
      )
RETURN ci.resource_path AS resource_path, ci.key AS key,
       ci.value AS value, ci.provenance AS provenance
"""

# --- The two LITERAL query forms Doc 2 §3.2 (LOCKED) requires, named in the verdict hub
# (verdict/registry.py) so the front door drives THIS verdict through the registry, never
# ad hoc (Doc 23 §5.4 Seam B). Both apply the DANGER POLICY (value axis) conjoined with
# reachability of the config's resource; they differ ONLY in the provenance floor of the
# config FACT — its own provenance is the honest bottleneck here (reachability is supplied
# as an opaque resource-path set), matching this module's documented confidence rule
# (strict iff the config is 'proven', else provisional).
#   PROVISIONAL — admits a declared/inferred config fact (the approved read above).
#   STRICT      — zero inferred tolerance: only a 'proven' config fact survives.
COMPOSITE_READ_PROVISIONAL = DANGEROUS_CONFIG_READ

COMPOSITE_READ_STRICT = """
USE `sentry-fabric`.live
MATCH (ci:ConfigItem {scan_id: $scan_id})
WHERE ci.resource_path IN $reachable_resource_paths
  AND ci.provenance = 'proven'
  AND (
        (ci.key = 'debug'             AND toLower(trim(ci.value)) IN $truthy) OR
        (ci.key = 'permit_root_login' AND toLower(trim(ci.value)) IN $truthy) OR
        (ci.key = 'ssl_verify'        AND toLower(trim(ci.value)) IN $falsy)  OR
        (ci.key = 'allow_ingress_cidr' AND toLower(trim(ci.value)) IN $world_open_cidrs)
      )
RETURN ci.resource_path AS resource_path, ci.key AS key,
       ci.value AS value, ci.provenance AS provenance
"""


def _policy_for(key: str) -> Optional[Callable[[str], bool]]:
    """The danger predicate for a config key, case-insensitively (the collector gates on the
    lowercased key; a manifest may write 'DEBUG'). None -> the verdict has no policy for this
    key and so never fires on it."""
    if key is None:
        return None
    return _DANGER_POLICY.get(key.strip().lower())


def is_dangerous(key: str, value: str) -> bool:
    """The value axis, in isolation: does the verdict's policy judge (key, value) dangerous?
    Pure and deterministic — the predicate the Cypher WHERE clause encodes."""
    policy = _policy_for(key)
    return bool(policy and policy(value))


def _strongest(a: Optional[str], b: Optional[str]) -> str:
    """The stronger of two provenance values (higher on the Doc 2 §2.1 lattice)."""
    if a is None:
        return b
    if b is None:
        return a
    return a if _STRENGTH.get(a, 0) >= _STRENGTH.get(b, 0) else b


@dataclass(frozen=True)
class ConfigVerdictResult:
    fired: bool
    finding_type: str = FINDING_TYPE
    verdict_query_version: str = VERDICT_QUERY_VERSION
    confidence: Optional[str] = None                 # set only when fired
    provenance: Optional[str] = None                 # weakest evidence on the chosen finding
    # objective evidence for the gate/reviewer: (resource_path, key, value, provenance) per fired config
    dangerous_configs: tuple[tuple[str, str, str, str], ...] = field(default_factory=tuple)
    reasons: tuple[str, ...] = field(default_factory=tuple)


def decide(config_items, reachable_resource_paths) -> ConfigVerdictResult:
    """The deterministic verdict. ``config_items`` is the list of ``ConfigItem`` facts, each
    a dict carrying ``resource_path``, ``key``, ``value`` and (optionally) ``provenance``.
    ``reachable_resource_paths`` is the set of resource_paths on a reachable surface (the
    precomputed output of the reachability read). FIRES iff any config is dangerous BY POLICY
    (value axis) AND its resource_path is reachable (reachability axis). Pure — the
    'reasoning that belongs in the query' lives here, deterministically."""
    reachable = set(reachable_resource_paths or ())

    fired: list[tuple[str, str, str, str]] = []
    for ci in config_items or []:
        key = ci.get("key")
        value = ci.get("value")
        resource_path = ci.get("resource_path")
        prov = ci.get("provenance") or "declared"
        if resource_path in reachable and is_dangerous(key, value):
            fired.append((resource_path, key, value, prov))

    reasons = [f"configs={len(config_items or [])}",
               f"reachable_resources={len(reachable)}",
               f"dangerous_reachable={len(fired)}"]

    if not fired:
        return ConfigVerdictResult(fired=False, reasons=tuple(reasons))

    # Most-confident firing finding = strongest bottleneck across the dangerous, reachable configs.
    best_prov = None
    for _rp, _k, _v, prov in fired:
        best_prov = _strongest(best_prov, prov)
    confidence = "strict" if best_prov == "proven" else "provisional"
    reasons.append(f"weakest_edge={best_prov} -> confidence={confidence}")

    return ConfigVerdictResult(
        fired=True, confidence=confidence, provenance=best_prov,
        dangerous_configs=tuple(fired), reasons=tuple(reasons))
