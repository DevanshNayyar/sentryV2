"""Doc 20 Stage 1 — the VERDICT REGISTRY (control-plane analogue of gate_registry.yaml).

"The verdict registry — which queries exist, what each asserts, the snapshot each pins.
The control-plane analogue of the gate registry." (Doc 20 §2 Stage 1.)

This module is the single authoritative map from a ``finding_type`` to its
version-controlled verdict query, in BOTH literal forms (Doc 2 §3.2 LOCKED):
``strict`` (zero inferred-edge tolerance) and ``provisional`` (admits inferred edges).
The interaction plane and the collector-selection loop (the Stage 1 follow-up slice)
look verdict queries up HERE — never by grepping modules, never by a model's memory.

THE WALL (CLAUDE.md §0): the registry holds no verdict logic and computes nothing; it
only names which deterministic queries exist. Entries are validated LOUDLY at import —
a registry that accepts a malformed entry certifies nothing (gate G-VERDICT-REGISTRY).

Entry contract (all fields required, non-empty):
  version              — the version-controlled query id stamped onto every Finding the
                         query produces (schema ``Finding.verdict_query_version``); the
                         registry must never drift from the module's own constant.
  strict_query_id /    — the two form ids, derived from ``version`` (``<version>#<form>``).
  provisional_query_id   Two DISTINCT query forms, not one query with a post-hoc label.
  snapshot_pin_policy  — how the query pins the reference graph. v2: always
                         ``pinned-reference-snapshot`` (an explicit immutable
                         ``snapshot_id``; INV-PIN, Doc 2 §6, Doc 18 seam D — never
                         'current').
  module               — the verdict module (importable from ``verdict/``) exposing
                         ``COMPOSITE_READ_STRICT`` / ``COMPOSITE_READ_PROVISIONAL``.
  asserts              — what the query asserts (Doc 20: "what each asserts"), for the
                         human and the interaction plane; display-only, never logic.

Forward compat (Doc 18): the registry grows additively (new finding_types are new
entries via the same validation); nothing here hard-codes the provenance enum or the
partition key, so v3's ``runtime`` provenance and event partitions slot in unchanged.
"""
from __future__ import annotations

import importlib

REQUIRED_FIELDS = ("strict_query_id", "provisional_query_id", "version",
                   "snapshot_pin_policy", "module", "asserts")

FORMS = ("strict", "provisional")

REGISTRY: dict[str, dict] = {
    # THE FLAGSHIP (P5, approved): the one verdict query that exists today.
    "reachable_vulnerable_dependency": {
        "version": "reachable_vulnerable_dependency/v1",
        "strict_query_id": "reachable_vulnerable_dependency/v1#strict",
        "provisional_query_id": "reachable_vulnerable_dependency/v1#provisional",
        "snapshot_pin_policy": "pinned-reference-snapshot",
        "module": "reachable_vulnerable_dependency",
        "asserts": (
            "An exposed EntryPoint reaches the vulnerable sink (ENTERS_AT then "
            "CONTAINS_CALL->RESOLVES_TO hops) inside the module the vulnerable "
            "dependency EXPORTS_MODULE-bridges to, AND the dependency's purl maps to a "
            "Cpe an AFFECTS-ing Cve covers (HAS_WEAKNESS -> Cwe) in the pinned "
            "reference snapshot; dev-only (scope=optional) never fires. Strict form: "
            "every reach-path edge proven and every join proven/declared (Doc 2 "
            "§3.1-3.2), else hard SILENT. Provisional form: admits inferred edges and "
            "stamps confidence deterministically by the weakest-edge rule."
        ),
    },

    # The control-plane drives EVERY verdict through this hub (Doc 23 §5.4 Seam B), so all
    # verdict shapes register here — each naming the two literal forms (Doc 2 §3.2) its
    # module exposes. New finding_types are new entries via the same validation (Doc 18
    # additive growth); no verdict logic lives here (the Wall) — only which queries exist.
    "secret_reachable": {
        "version": "secret_reachable/v1",
        "strict_query_id": "secret_reachable/v1#strict",
        "provisional_query_id": "secret_reachable/v1#provisional",
        "snapshot_pin_policy": "pinned-reference-snapshot",
        "module": "secret_reachable",
        "asserts": (
            "A leaked Secret fact's enclosing method is reachable from an exposed "
            "EntryPoint (ENTERS_AT then CONTAINS_CALL->RESOLVES_TO hops); an isolated "
            "secret stays SILENT. Strict form: every reach-path edge proven, else hard "
            "SILENT. Provisional form: admits inferred edges and caps confidence by the "
            "weakest edge on the reaching path."
        ),
    },
    "dangerous_config": {
        "version": "dangerous_config/v1",
        "strict_query_id": "dangerous_config/v1#strict",
        "provisional_query_id": "dangerous_config/v1#provisional",
        "snapshot_pin_policy": "pinned-reference-snapshot",
        "module": "dangerous_config",
        "asserts": (
            "A ConfigItem fact whose value is dangerous by the version-controlled danger "
            "policy (the Wall: collector records key/value, verdict judges) AND whose "
            "resource is on the reachable surface; a safe value or an unreachable resource "
            "stays SILENT. Strict form: only a 'proven' config fact survives. Provisional "
            "form: admits a declared/inferred config fact, capped by its own provenance."
        ),
    },
    "xservice_reachable_vulnerable_dependency": {
        "version": "xservice_reachable_vulnerable_dependency/v1",
        "strict_query_id": "xservice_reachable_vulnerable_dependency/v1#strict",
        "provisional_query_id": "xservice_reachable_vulnerable_dependency/v1#provisional",
        "snapshot_pin_policy": "pinned-reference-snapshot",
        "module": "xservice_reachable_vulnerable_dependency",
        "asserts": (
            "The flagship's cross-service twin: an exposed EntryPoint reaches the vulnerable "
            "sink via a path that CROSSES a service boundary (the inferred CpgCall-"
            "CALLS_ENDPOINT->Endpoint-ROUTES_TO->handler hop) AND the sink's dependency is "
            "affected in the pinned snapshot. Provisional form fires and is capped to "
            "'provisional' by the mandatory inferred crossing; the strict form is "
            "structurally empty across the boundary (INV-XSERVICE-CAP written into Cypher)."
        ),
    },
    "reachable_dangerous_sink": {
        "version": "reachable_dangerous_sink/v1",
        "strict_query_id": "reachable_dangerous_sink/v1#strict",
        "provisional_query_id": "reachable_dangerous_sink/v1#provisional",
        "snapshot_pin_policy": "pinned-reference-snapshot",
        "module": "reachable_dangerous_sink",
        "asserts": (
            "A call to a DANGEROUS sink (judged by the argument-sensitive sink catalog — "
            "e.g. yaml.load(Loader=FullLoader) dangerous vs SafeLoader safe, both the same "
            "symbol) is reachable from an exposed EntryPoint; a safe-argument call or an "
            "unreachable dangerous call stays SILENT. Strict form: fully-proven reach path "
            "only. Provisional form: admits inferred edges, weakest-edge confidence."
        ),
    },
    "reachable_tainted_sink": {
        "version": "reachable_tainted_sink/v1",
        "strict_query_id": "reachable_tainted_sink/v1#strict",
        "provisional_query_id": "reachable_tainted_sink/v1#provisional",
        "snapshot_pin_policy": "pinned-reference-snapshot",
        "module": "reachable_tainted_sink",
        "asserts": (
            "The Tier-2 taint verdict: a taint SOURCE reaches a SINK's DANGEROUS argument "
            "index via FLOWS_TO* (the CpgCall->CpgCall collapse of Joern's REACHING_DEF DDG) "
            "AND the sink's method is reachable from an exposed EntryPoint; taint into a SAFE "
            "argument (e.g. a parameterized query's bound-params slot) or an unreachable sink "
            "stays SILENT. The danger axis is arg-position-sensitive (never symbol-only). "
            "Strict form: fully-proven reach+flow path only. Provisional form: admits inferred "
            "edges, weakest-edge confidence."
        ),
    },
}


def validate_entry(finding_type: str, entry: dict) -> dict:
    """Loudly reject an incomplete or inconsistent entry (never accept-and-continue)."""
    missing = [f for f in REQUIRED_FIELDS if not entry.get(f)]
    if missing:
        raise ValueError(
            f"verdict registry entry {finding_type!r}: missing/empty required "
            f"field(s) {missing}")
    for form in FORMS:
        form_id = entry[f"{form}_query_id"]
        if not form_id.startswith(entry["version"]):
            raise ValueError(
                f"verdict registry entry {finding_type!r}: {form}_query_id {form_id!r} "
                f"is not derived from version {entry['version']!r}")
    if entry["strict_query_id"] == entry["provisional_query_id"]:
        raise ValueError(
            f"verdict registry entry {finding_type!r}: strict_query_id and "
            f"provisional_query_id must be two distinct query forms (Doc 2 §3.2)")
    return entry


def get(finding_type: str) -> dict:
    """The validated registry entry for a finding_type; unknown types fail loudly."""
    if finding_type not in REGISTRY:
        raise ValueError(
            f"unknown verdict finding_type {finding_type!r}: not in the verdict "
            f"registry (known: {sorted(REGISTRY)})")
    return validate_entry(finding_type, REGISTRY[finding_type])


def resolve_query(finding_type: str, form: str) -> str:
    """The literal Cypher for one form of one verdict query — THE module's own query
    object (single source of truth), never a copy held here."""
    entry = get(finding_type)
    if form not in FORMS:
        raise ValueError(
            f"unknown verdict query form {form!r} for {finding_type!r} "
            f"(must be one of {FORMS})")
    module = importlib.import_module(entry["module"])
    return getattr(module, f"COMPOSITE_READ_{form.upper()}")


# Import-time guard: the shipped registry can never carry a malformed entry.
for _finding_type, _entry in REGISTRY.items():
    validate_entry(_finding_type, _entry)
