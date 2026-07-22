"""G-VERDICT-STRICT-PROVISIONAL — Doc 2 §3.1–3.3 (LOCKED): the two literal verdict-query
forms of the flagship, proven at the ``decide()`` level with synthetic composite-read
rows (the same pure-logic technique the graph gate reuses; no DB, no fixture files).

THE CONTRACT UNDER TEST (Doc 2 §3.1/§3.2, reconciled with schema verdict_confidence):
  * STRICT form  — fires only when every reach-path edge is ``proven`` AND the bridge +
    joins are ``proven``/``declared``. Zero inferred-edge tolerance — an inferred edge
    ANYWHERE (path, bridge, MATCHES_CPE, IS_INSTANCE_OF) is a hard SILENT, not a label.
  * PROVISIONAL form — permits ``inferred`` edges; fires whenever the evidence exists,
    stamping ``confidence`` deterministically (strict iff the strict conditions hold —
    §3.1's rule — else provisional). Which form fired is never a model's judgement.
  * CONSISTENCY — strict-form FIRE ⟺ provisional-form FIRE with confidence='strict'.

Both polarities on the REAL distinction: Row A (fully-proven path, declared joins) makes
strict FIRE; Row B (the committed gold shape: declared ENTERS_AT on the path + the
heuristic — inferred — MATCHES_CPE join) keeps strict SILENT while provisional FIRES
with exactly the committed gold label ('provisional'/'inferred', the same assertion
G-GRAPH-REACH makes on the live graph).

Falsification (CLAUDE.md §1.5): widening the strict predicate to admit inferred edges
must turn Row B's strict case RED; a strict form that only inspects the reach path (and
ignores the joins) is killed by the zero-tolerance case below.
"""
import pytest

import reachable_vulnerable_dependency as rvd

CPE23 = "cpe:2.3:a:pyyaml:pyyaml:5.3.1:*:*:*:*:*:*:*"

# Reach paths as the composite read returns them: one provenance list per reaching path.
FULLY_PROVEN_PATH = [["proven", "proven", "proven"]]
GOLD_SHAPE_PATH = [["declared", "proven", "proven"]]   # gold: declared ENTERS_AT on-path


def _row(reach_paths, bridge_prov="declared", cpe_prov=None, scope="required"):
    """A synthetic composite-read row in the exact shape COMPOSITE_READ returns.
    ``cpe_prov`` set -> the MATCHES_CPE join carries per-record provenance (Doc 2 §2.5:
    'proven' when an authoritative cpe23 is declared); unset -> the module's heuristic
    default ('inferred')."""
    rec = {"cpe23": CPE23, "product": "pyyaml", "vendor": "pyyaml",
           "cve_id": "CVE-2020-14343", "cwe_id": "CWE-502"}
    if cpe_prov is not None:
        rec["cpe_prov"] = cpe_prov
    return {"purl": "pkg:pypi/pyyaml@5.3.1", "dep_name": "pyyaml", "dep_version": "5.3.1",
            "scope": scope, "commit_sha": "c0ffee42", "module": "yaml",
            "bridge_prov": bridge_prov, "reach_paths": reach_paths, "cpe_matches": [rec]}


def _decide(row, form):
    return rvd.decide(row, "cpg-vuln", "yaml.load", "nvd-gold", form=form)


# ---------------------------------------------------------------------------
# STRICT form — FIRE polarity.
# ---------------------------------------------------------------------------
def test_strict_fires_on_fully_proven_path_with_declared_joins():
    """Doc 2 §3.1: every path edge proven, joins proven/declared -> strict FIRES."""
    row = _row(FULLY_PROVEN_PATH, bridge_prov="declared", cpe_prov="proven")
    res = _decide(row, "strict")
    assert res.fired, f"strict form must FIRE on fully-proven evidence: {res.reasons}"
    assert res.confidence == "strict", (
        f"a strict-form FIRE is by construction confidence='strict', got {res.confidence!r}")
    # Finding.provenance stays the weakest value on the whole evidence chain
    # (IS_INSTANCE_OF is 'declared' by the reference-spine rule).
    assert res.provenance == "declared", res.reasons
    assert res.cve_id == "CVE-2020-14343" and res.cwe_id == "CWE-502"
    assert res.uid, "a fired verdict must carry the deterministic Finding uid"


# ---------------------------------------------------------------------------
# STRICT form — SILENT polarities (each kills a specific too-weak implementation).
# ---------------------------------------------------------------------------
def test_strict_silent_on_gold_shape_while_provisional_fires():
    """Row B, the committed gold shape (declared ENTERS_AT + inferred MATCHES_CPE):
    strict is a hard SILENT — and the SAME row fires provisionally, proving the silence
    is the form's provenance predicate, not missing evidence."""
    row = _row(GOLD_SHAPE_PATH)                      # heuristic cpe join -> inferred
    strict = _decide(row, "strict")
    assert not strict.fired, (
        f"strict form must stay SILENT on the gold shape (inferred MATCHES_CPE on the "
        f"chain): {strict.reasons}")
    assert any("strict" in r for r in strict.reasons), (
        "the strict SILENT must say WHY (the form's provenance predicate) in reasons")
    provisional = _decide(row, "provisional")
    assert provisional.fired, (
        "the same evidence must FIRE provisionally — otherwise this test proved "
        f"missing data, not the strict/provisional distinction: {provisional.reasons}")


def test_strict_zero_inferred_tolerance_beyond_the_path():
    """A fully-proven reach path does NOT rescue an inferred join: zero inferred-edge
    tolerance applies to the WHOLE evidence chain. Kills a strict form that only
    filters relationships(rp)."""
    row = _row(FULLY_PROVEN_PATH)                    # path proven, cpe join inferred
    res = _decide(row, "strict")
    assert not res.fired, (
        f"strict form must be SILENT when any join is inferred, even with a fully-"
        f"proven path: {res.reasons}")
    row2 = _row(FULLY_PROVEN_PATH, bridge_prov="inferred", cpe_prov="proven")
    res2 = _decide(row2, "strict")
    assert not res2.fired, (
        f"strict form must be SILENT on an inferred EXPORTS_MODULE bridge: {res2.reasons}")


def test_declared_path_edge_blocks_strict_even_with_proven_joins():
    """Doc 2 §3.1 is literal: the PATH must be fully proven ('fires only when the path
    is fully proven', §3.2); declared is only admissible on the joins."""
    row = _row(GOLD_SHAPE_PATH, cpe_prov="proven")   # declared ENTERS_AT on the path
    strict = _decide(row, "strict")
    assert not strict.fired, (
        f"a declared edge ON THE PATH must block the strict form: {strict.reasons}")
    provisional = _decide(row, "provisional")
    assert provisional.fired and provisional.confidence == "provisional", (
        f"the same row fires provisionally with the deterministic label: "
        f"{provisional.confidence!r} {provisional.reasons}")


# ---------------------------------------------------------------------------
# PROVISIONAL form — fires and labels deterministically.
# ---------------------------------------------------------------------------
def test_provisional_fires_on_gold_shape_with_the_committed_label():
    """The provisional form on the gold shape reproduces EXACTLY the committed
    G-GRAPH-REACH assertion: fired, confidence='provisional', provenance='inferred'."""
    res = _decide(_row(GOLD_SHAPE_PATH), "provisional")
    assert res.fired, res.reasons
    assert (res.confidence, res.provenance) == ("provisional", "inferred"), (
        f"gold label drifted: confidence={res.confidence!r} provenance={res.provenance!r} "
        f"({res.reasons}) — the committed graph gate asserts ('provisional','inferred')")


def test_provisional_on_strict_evidence_labels_strict():
    """Consistency: confidence is a deterministic function of provenance (§3.3), not of
    which form ran — provisional-form over strict-strength evidence labels 'strict',
    i.e. strict-form FIRE ⟺ provisional-form FIRE with confidence='strict'."""
    row = _row(FULLY_PROVEN_PATH, bridge_prov="declared", cpe_prov="proven")
    res = _decide(row, "provisional")
    assert res.fired and res.confidence == "strict", (
        f"provisional form over fully-proven evidence must label 'strict': "
        f"{res.confidence!r} ({res.reasons})")


def test_default_form_is_provisional_backward_compatible():
    """Existing callers (graph gates, populate scripts) pass no form and must keep
    today's provisional behavior byte-for-byte."""
    row = _row(GOLD_SHAPE_PATH)
    default = rvd.decide(row, "cpg-vuln", "yaml.load", "nvd-gold")
    explicit = _decide(row, "provisional")
    assert default == explicit, "decide() without form must be the provisional form"


def test_dev_only_scope_is_silent_under_both_forms():
    for form in ("strict", "provisional"):
        row = _row(FULLY_PROVEN_PATH, cpe_prov="proven", scope="optional")
        res = _decide(row, form)
        assert not res.fired, f"{form}: dev-only (scope=optional) must never fire"


def test_unknown_form_is_rejected_loudly():
    with pytest.raises(ValueError, match="sloppy"):
        _decide(_row(GOLD_SHAPE_PATH), "sloppy")


# ---------------------------------------------------------------------------
# The two literal Cypher forms exist and structurally diverge (Doc 2 §3.2: two
# version-controlled query forms, not one query with a post-hoc label).
# ---------------------------------------------------------------------------
def test_both_cypher_forms_exist_and_structurally_diverge():
    strict = rvd.COMPOSITE_READ_STRICT
    provisional = rvd.COMPOSITE_READ_PROVISIONAL
    assert strict != provisional
    # The strict form's traversal admits only proven path edges and proven/declared
    # bridge edges IN THE QUERY TEXT (not only in Python post-filtering).
    assert "'proven'" in strict and "provenance" in strict, (
        "the strict form must restrict edge provenance in the Cypher itself")
    assert "all(" in strict.lower(), (
        "the strict form must quantify over ALL reach-path relationships")
    # Back-compat: the provisional form IS today's approved query (renamed, aliased).
    assert rvd.COMPOSITE_READ == provisional, (
        "COMPOSITE_READ must remain as the provisional alias so approved callers "
        "(graph gates, populate scripts) are untouched")
    # Same row shape out of both forms — decide() consumes either interchangeably.
    for col in ("purl", "dep_name", "dep_version", "scope", "commit_sha", "module",
                "bridge_prov", "reach_paths", "cpe_matches"):
        assert col in strict and col in provisional, (
            f"both forms must RETURN the same row shape (missing {col!r})")
