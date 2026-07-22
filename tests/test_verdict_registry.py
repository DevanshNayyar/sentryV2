"""G-VERDICT-REGISTRY — Doc 20 Stage 1: the verdict registry.

The control-plane analogue of ``gate_registry.yaml`` (Doc 20 §2: "which queries exist,
what each asserts, the snapshot each pins"). ``verdict/registry.py`` is the single
authoritative map ``finding_type -> {strict_query_id, provisional_query_id, version,
snapshot_pin_policy, asserts}``; the interaction plane and the collector-selection loop
(Stage 1 follow-up slice) look verdict queries up HERE, never by grepping modules.

Both polarities in the schema-conformance sense (mirrors test_schema_conformance.py):
a well-formed entry resolves to the real version-controlled query forms; a malformed
entry (any required field missing/empty) and an unknown finding_type/form fail LOUDLY —
a registry that accepts anything certifies nothing. No database needed.
"""
import pytest

import reachable_vulnerable_dependency as rvd
import registry as verdict_registry

FLAGSHIP = "reachable_vulnerable_dependency"


# ---------------------------------------------------------------------------
# Positive polarity: the flagship entry exists, is complete, and resolves.
# ---------------------------------------------------------------------------
def test_flagship_entry_exists_and_is_wellformed():
    assert FLAGSHIP in verdict_registry.REGISTRY, (
        "the registry must declare the one approved verdict query (P5 flagship)")
    entry = verdict_registry.get(FLAGSHIP)
    for field in verdict_registry.REQUIRED_FIELDS:
        assert entry.get(field), f"{FLAGSHIP}: required registry field {field!r} missing/empty"
    # The registry's version is the SAME version-controlled id the query stamps onto
    # every Finding (schema Finding.verdict_query_version) — one source of truth.
    assert entry["version"] == rvd.VERDICT_QUERY_VERSION, (
        f"registry version {entry['version']!r} != module VERDICT_QUERY_VERSION "
        f"{rvd.VERDICT_QUERY_VERSION!r} — the registry must not drift from the query")
    # Both form ids exist, are distinct, and are derived from the version id.
    assert entry["strict_query_id"] != entry["provisional_query_id"], (
        "strict and provisional must be two DISTINCT version-controlled query forms "
        "(Doc 2 §3.2), not one query with a post-hoc label")
    for form_id in (entry["strict_query_id"], entry["provisional_query_id"]):
        assert form_id.startswith(entry["version"]), (
            f"form id {form_id!r} must be derived from the version id {entry['version']!r}")
    # The snapshot pin policy is the INV-PIN contract: verdicts run against an explicit,
    # immutable reference snapshot — never 'current' (Doc 2 §6, Doc 18 seam D).
    assert entry["snapshot_pin_policy"] == "pinned-reference-snapshot"


def test_query_ids_resolve_to_the_real_query_forms():
    strict = verdict_registry.resolve_query(FLAGSHIP, "strict")
    provisional = verdict_registry.resolve_query(FLAGSHIP, "provisional")
    assert strict == rvd.COMPOSITE_READ_STRICT, (
        "the registry's strict form must BE the module's strict query, not a copy")
    assert provisional == rvd.COMPOSITE_READ_PROVISIONAL, (
        "the registry's provisional form must BE the module's provisional query")
    assert isinstance(strict, str) and strict.strip(), "strict form must be real Cypher"
    assert isinstance(provisional, str) and provisional.strip(), (
        "provisional form must be real Cypher")
    assert strict != provisional, (
        "strict and provisional forms must differ structurally (Doc 2 §3.2: they differ "
        "in which provenance values they admit)")


# ---------------------------------------------------------------------------
# Negative polarity: incompleteness and unknowns fail loudly.
# ---------------------------------------------------------------------------
def test_every_missing_required_field_is_rejected():
    good = dict(verdict_registry.REGISTRY[FLAGSHIP])
    verdict_registry.validate_entry(FLAGSHIP, good)  # sanity: the real entry validates
    for field in verdict_registry.REQUIRED_FIELDS:
        broken = dict(good)
        del broken[field]
        with pytest.raises(ValueError, match=field):
            verdict_registry.validate_entry(FLAGSHIP, broken)
        emptied = dict(good)
        emptied[field] = ""
        with pytest.raises(ValueError, match=field):
            verdict_registry.validate_entry(FLAGSHIP, emptied)


def test_unknown_finding_type_and_unknown_form_are_rejected():
    with pytest.raises(ValueError, match="no-such-verdict"):
        verdict_registry.get("no-such-verdict")
    with pytest.raises(ValueError, match="no-such-verdict"):
        verdict_registry.resolve_query("no-such-verdict", "strict")
    with pytest.raises(ValueError, match="sloppy"):
        verdict_registry.resolve_query(FLAGSHIP, "sloppy")


def test_all_registered_entries_validate_at_import_shape():
    """Every entry in the shipped registry must itself pass validation — the registry
    can never carry a malformed entry (the import-time guard this test shadows)."""
    for finding_type, entry in verdict_registry.REGISTRY.items():
        verdict_registry.validate_entry(finding_type, entry)
