"""Docs 7-10 — collector framework + the three collectors. Runs without a database:
each collector emits VALIDATED schema-conformant records (the in-memory shadow of the
graph writes), and the CPG adapter's emitted edges are checked to reproduce the
both-polarity reachability — the in-memory analogue of G-GRAPH-REACH."""
import json
import os
from pathlib import Path

import pytest

import framework as fw
from cpg_adapter import CpgAdapter, classify_dispatch
from dependency_collector import DependencyCollector
from secret_config import ConfigCollector, SecretCollector, fingerprint

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLD = REPO_ROOT / "fixtures" / "pyyaml_gold"
SECRET_FIX = REPO_ROOT / "fixtures" / "secret_sample" / "config_with_secret.py"
CLEAN_FIX = REPO_ROOT / "fixtures" / "secret_sample" / "clean_config.py"
CONFIG_FIX_DIR = REPO_ROOT / "fixtures" / "config_sample"
GH_FIX = REPO_ROOT / "fixtures" / "secret_sample" / "github_token.py"
GH_CLEAN_FIX = REPO_ROOT / "fixtures" / "secret_sample" / "github_token_clean.py"
CORPUS_DIR = REPO_ROOT / "fixtures" / "corpus"

# Physical system DB (Doc 3; dash-separated), kept in sync with conftest. Used only by
# the -m neo4j round-trip tests below for the ephemeral-partition cleanup.
SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")


# ---------- Doc 7: framework ----------
def test_uid_is_deterministic():
    a = fw.synthesize_uid("scan1", "CALL", "f.py", 3, 5, "yaml.load(x)")
    b = fw.synthesize_uid("scan1", "CALL", "f.py", 3, 5, "yaml.load(x)")
    c = fw.synthesize_uid("scan2", "CALL", "f.py", 3, 5, "yaml.load(x)")
    assert a == b and a != c  # same source same uid; scan-scoped


def test_dispatch_to_provenance_both_ways():
    assert fw.dispatch_to_provenance("STATIC_DISPATCH") == "proven"
    assert fw.dispatch_to_provenance("DYNAMIC_DISPATCH") == "inferred"


def test_bridge_provenance_both_ways():
    assert fw.bridge_provenance(True) == "declared"
    assert fw.bridge_provenance(False) == "inferred"


def test_validator_accepts_conformant_node():
    fw.validate_node("Dependency", {
        "scan_id": "s", "commit_sha": "c", "purl": "pkg:pypi/x@1",
        "name": "x", "version": "1", "scope": "required", "provenance": "declared"})


def test_validator_rejects_unknown_label():
    with pytest.raises(fw.SchemaConformanceError):
        fw.validate_node("NotALabel", {"scan_id": "s", "provenance": "proven"})


def test_validator_rejects_missing_provenance():
    with pytest.raises(fw.SchemaConformanceError):
        fw.validate_node("Dependency", {
            "scan_id": "s", "commit_sha": "c", "purl": "p", "name": "x",
            "version": "1", "scope": "required"})  # no provenance


def test_validator_rejects_disallowed_provenance():
    # Cve only allows 'declared'
    with pytest.raises(fw.SchemaConformanceError):
        fw.validate_node("Cve", {"snapshot_id": "s", "cve_id": "CVE-1",
                                 "reference_layer": "structured_spine", "provenance": "inferred"})


# ---------- Doc 8: CPG adapter ----------
def _reaches_sink(batch, sink_substr="yaml.load"):
    """In-memory reachability over emitted edges: EntryPoint -ENTERS_AT-> method
    -CONTAINS_CALL-> call -RESOLVES_TO-> method ... Returns True if sink reached."""
    enters = {}     # method full_name -> reached from an entry point
    contains = {}   # method full_name -> [call uid]
    resolves = {}   # call uid -> callee method full_name
    methods = {n.props["full_name"] for n in batch["nodes"] if n.label == "CpgMethod"}
    entry_methods = set()
    for e in batch["edges"]:
        if e.rtype == "ENTERS_AT":
            entry_methods.add(e.to_key["full_name"])
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append(e.to_key["uid"])
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = e.to_key["full_name"]
    seen, stack = set(), list(entry_methods)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        if sink_substr in m:
            return True
        for call_uid in contains.get(m, []):
            callee = resolves.get(call_uid)
            if callee:
                stack.append(callee)
    return False


def test_cpg_adapter_vulnerable_reaches_sink_and_conforms():
    batch = CpgAdapter("scanV", "abc").normalize(GOLD / "vulnerable_target.py", ["handle_request"])
    # every emitted node validates (emit_node already enforced; re-assert spot)
    assert any(n.label == "EntryPoint" for n in batch["nodes"])
    assert _reaches_sink(batch) is True


def test_cpg_adapter_patched_stays_silent():
    batch = CpgAdapter("scanP", "abc").normalize(GOLD / "patched_target.py", ["handle_request"])
    assert _reaches_sink(batch) is False  # only yaml.safe_load present


def test_cpg_adapter_marks_dynamic_dispatch_inferred():
    # the emitted CpgCall for raw_bytes.decode(...) must be DYNAMIC -> inferred
    batch = CpgAdapter("scanV", "abc").normalize(GOLD / "vulnerable_target.py", ["handle_request"])
    decode_calls = [n for n in batch["nodes"] if n.label == "CpgCall"
                    and n.props["method_full_name"].endswith(".decode")]
    assert decode_calls and all(c.props["dispatch"] == "DYNAMIC_DISPATCH" for c in decode_calls)
    assert all(c.props["provenance"] == "inferred" for c in decode_calls)


def test_cpg_adapter_static_call_is_proven():
    batch = CpgAdapter("scanV", "abc").normalize(GOLD / "vulnerable_target.py", ["handle_request"])
    yaml_calls = [n for n in batch["nodes"] if n.label == "CpgCall"
                  and n.props["method_full_name"] == "yaml.load"]
    assert yaml_calls and all(c.props["dispatch"] == "STATIC_DISPATCH" for c in yaml_calls)
    assert all(c.props["provenance"] == "proven" for c in yaml_calls)


# ---------- Doc 9: dependency collector + bridge ----------
def test_dependency_collector_emits_dependency_and_bridge():
    batch = DependencyCollector("scanV", "abc").collect(GOLD / "sbom.json")
    deps = [n for n in batch["nodes"] if n.label == "Dependency"]
    assert any(d.props["purl"] == "pkg:pypi/pyyaml@5.3.1" and d.props["provenance"] == "declared"
               and d.props["scope"] == "required" for d in deps)
    bridges = [e for e in batch["edges"] if e.rtype == "EXPORTS_MODULE"]
    assert any(b.from_key["purl"] == "pkg:pypi/pyyaml@5.3.1"
               and b.to_key["import_name"] == "yaml" for b in bridges)


def test_sbom_has_no_cve_baked_in():
    sbom = json.loads((GOLD / "sbom.json").read_text())
    assert "vulnerabilities" not in sbom  # the CVE is earned via the reference join


def test_dependency_collector_unmapped_dep_gets_no_bridge_and_inferred_prov(tmp_path):
    """Bridge NEGATIVE polarity (Doc 9 §2-§3). The positive case above is the
    pyyaml->yaml 'declared' bridge; a bridge that ALWAYS resolves proves nothing. Two
    negatives, both off a heuristic-identified, unmapped component:
      * provenance derives 'inferred' — the metadata does NOT declare the module
        (technique != manifest-analysis), Doc 2 §2.5;
      * NO EXPORTS_MODULE edge is fabricated — the package has no entry in the
        per-ecosystem module table, so the collector emits the dependency but draws
        no bridge (the module was never resolved in code).
    tmp_path keeps this an ephemeral test input, not a committed fixture (§7)."""
    sbom = {
        "bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
        "components": [{
            "type": "library", "name": "leftpad", "version": "1.0.0",
            "purl": "pkg:pypi/leftpad@1.0.0", "scope": "required",
            "evidence": {"identity": {"field": "purl", "confidence": 0.4, "methods": [
                {"technique": "source-code-analysis", "confidence": 0.4}]}},
        }],
    }
    p = tmp_path / "sbom_unmapped.json"
    p.write_text(json.dumps(sbom))

    batch = DependencyCollector("scanN", "abc").collect(p)
    deps = [n for n in batch["nodes"] if n.label == "Dependency"]
    assert len(deps) == 1 and deps[0].props["purl"] == "pkg:pypi/leftpad@1.0.0"
    assert deps[0].props["provenance"] == "inferred"  # heuristic identification -> inferred
    assert not [e for e in batch["edges"] if e.rtype == "EXPORTS_MODULE"], \
        "an unmapped package must not fabricate an EXPORTS_MODULE bridge"


# ---------- Doc 10: secret collector ----------
def test_secret_detected_but_raw_value_never_stored():
    batch = SecretCollector("scanV", "abc").collect(SECRET_FIX)
    secrets = [n for n in batch["nodes"] if n.label == "Secret"]
    assert secrets, "planted key should be detected"
    raw = "AKIAIOSFODNN7EXAMPLE"
    for s in secrets:
        # the raw value must appear nowhere in the emitted record
        assert raw not in json.dumps(s.props)
        assert s.props["fingerprint"] == fingerprint(raw)  # only the fingerprint persists
        assert s.props["kind"] == "aws_access_key_id"


def test_secret_collector_silent_on_clean_config():
    """SILENT polarity (CLAUDE.md §1.4). The true-negative twin of the test above: a
    credential-ADJACENT but secret-free config yields ZERO Secret nodes. One side alone
    proves nothing — the positive test would pass a detector that ALWAYS fires; this
    proves the detector DISCRIMINATES. Silent for the RIGHT reason: the fixture still
    carries near-misses (a placeholder, a wrong-length 'AKIA' string, a lowercase
    lookalike) that a sloppy detector would catch, so zero findings means 'no real
    secret present', not 'empty/missing file'."""
    text = CLEAN_FIX.read_text()
    assert "AKIA" in text and "us-east-1" in text, \
        "clean fixture lost its near-miss content — a silence from an empty file is a false negative"
    batch = SecretCollector("scanClean", "abc").collect(CLEAN_FIX)
    secrets = [n for n in batch["nodes"] if n.label == "Secret"]
    assert secrets == [], f"clean config must yield no Secret nodes, got {[s.props for s in secrets]}"


@pytest.mark.neo4j
def test_secret_roundtrips_into_system_graph_without_raw_value(collector_driver):
    """In-graph round-trip (G-GRAPH-PROVENANCE, write side) for the Secret collector.

    Writes the emitted batch as collector_role into sentry-system (the Wall, write
    side), reads each Secret back by NODE KEY, and asserts fingerprint/location/kind/
    provenance/partition landed — AND that the raw secret value appears NOWHERE in the
    stored node either. The one hard rule (Doc 10 §2): only the non-reversible
    fingerprint persists, in memory AND in the graph. Hermetic: an ephemeral partition,
    deleted afterward. A second identical write does not duplicate (MERGE-on-NODE-KEY)."""
    import system_store as ss

    scan = "secret-rt-eph"
    raw = "AKIAIOSFODNN7EXAMPLE"
    batch = SecretCollector(scan, "ephcommit").collect(SECRET_FIX)
    secrets = [n for n in batch["nodes"] if n.label == "Secret"]
    assert secrets, "fixture should produce at least one Secret to round-trip"
    try:
        ss.write_batch(collector_driver, batch)

        for n in secrets:
            key = {k: n.props[k] for k in ss.node_key("Secret")}
            stored = ss.read_node(collector_driver, "Secret", key)
            assert stored is not None, f"Secret {key} did not round-trip"
            assert stored["fingerprint"] == fingerprint(raw)
            assert stored["location"] == n.props["location"]
            assert stored["kind"] == "aws_access_key_id"
            assert stored["provenance"] == "proven"
            assert stored.get("scan_id") == scan
            # the raw value must not have leaked into the graph either
            assert raw not in json.dumps(stored), "raw secret value leaked into the graph"

        before = ss.count_nodes(collector_driver, "Secret", scan)
        ss.write_batch(collector_driver, batch)  # idempotent re-write
        after = ss.count_nodes(collector_driver, "Secret", scan)
        assert after == before, f"re-write duplicated Secret nodes: {before} -> {after}"
    finally:
        with collector_driver.session(database=SYSTEM_DB) as s:
            s.run("MATCH (n {scan_id: $sid}) DETACH DELETE n", sid=scan).consume()


# ---------- Doc 10: secret collector — breadth (second pattern: GitHub PAT) ----------
def test_secret_collector_detects_github_pat():
    """Breadth (Doc 10): a second seeded detector, the GitHub PAT (ghp_), behind the same
    emit path. FIRE polarity — the synthetic token is detected as kind 'github_pat', and
    only its non-reversible fingerprint is stored (the raw value never persists)."""
    raw = "ghp_0123456789abcdefghijklmnopqrstuvwxyz"
    batch = SecretCollector("scanGH", "abc").collect(GH_FIX)
    secrets = [n for n in batch["nodes"] if n.label == "Secret"]
    assert any(s.props["kind"] == "github_pat" for s in secrets), "ghp_ token must be detected"
    for s in secrets:
        assert raw not in json.dumps(s.props)          # raw value never stored
        if s.props["kind"] == "github_pat":
            assert s.props["fingerprint"] == fingerprint(raw)
            assert s.props["provenance"] == "proven"


def test_secret_collector_silent_on_github_clean():
    """SILENT twin for the GitHub PAT pattern. A file with ghp_ near-misses (a placeholder,
    a wrong-length ghp_, a different gho_ prefix) yields ZERO Secret — silent for the RIGHT
    reason (the discriminating near-misses are present, not an empty file)."""
    text = GH_CLEAN_FIX.read_text()
    assert "ghp_" in text and "gho_" in text, "github-clean fixture lost its near-miss content"
    batch = SecretCollector("scanGHClean", "abc").collect(GH_CLEAN_FIX)
    assert [n for n in batch["nodes"] if n.label == "Secret"] == [], \
        "github-clean fixture must yield no Secret nodes"


# ---------- Doc 10: config collector ----------
def _config_items(target_name, scan="scanCfg"):
    batch = ConfigCollector(scan, "abc").collect(CONFIG_FIX_DIR / target_name)
    return [n for n in batch["nodes"] if n.label == "ConfigItem"]


def test_config_collector_both_polarities_match_expected():
    """Both polarities (Doc 11), driven by expected.json. FIRE: a declared manifest with
    seeded security-relevant keys emits exactly those ConfigItem facts. SILENT: a config-
    adjacent manifest with NO seeded key emits zero ConfigItem — silent for the RIGHT
    reason (it carries near-misses a substring collector would wrongly emit on: a
    commented-out 'debug = true', a 'debug_color' key, a '...cidr...' key, a
    'permit_root_login_docs' key — none is an exact seeded key). THE WALL: the collector
    records the setting as a FACT; it never decides it dangerous."""
    spec = json.loads((CONFIG_FIX_DIR / "expected.json").read_text())
    by_polarity = {p["polarity"]: p for p in spec["polarities"]}

    # FIRE — emissions match expected exactly (value carried verbatim, provenance declared)
    fire = by_polarity["FIRE"]
    got = sorted((n.props["resource_path"], n.props["key"], n.props["value"], n.props["provenance"])
                 for n in _config_items(fire["target"]))
    want = sorted((e["resource_path"], e["key"], e["value"], e["provenance"])
                  for e in fire["expected_config_items"])
    assert got, "FIRE fixture must emit at least one ConfigItem"
    assert got == want, f"FIRE emissions {got} != expected {want}"

    # SILENT — zero emissions, and silent for the RIGHT reason (near-misses still present)
    silent = by_polarity["SILENT"]
    text = (CONFIG_FIX_DIR / silent["target"]).read_text()
    assert "debug" in text and "cidr" in text, \
        "SILENT fixture lost its near-miss content — silence from an empty file is a false negative"
    assert _config_items(silent["target"]) == [], \
        f"SILENT config must emit zero ConfigItem, got {[n.props for n in _config_items(silent['target'])]}"
    assert silent["expected_config_items"] == []


@pytest.mark.neo4j
def test_config_roundtrips_into_system_graph(collector_driver):
    """In-graph round-trip (G-GRAPH-PROVENANCE, write side) for the Config collector.

    Writes the FIRE batch as collector_role into sentry-system, reads each ConfigItem
    back by NODE KEY, asserts key/value/provenance/partition landed, and a second
    identical write does not duplicate (MERGE-on-NODE-KEY). Hermetic: an ephemeral
    partition, deleted afterward."""
    import system_store as ss

    scan = "config-rt-eph"
    spec = json.loads((CONFIG_FIX_DIR / "expected.json").read_text())
    fire_target = next(p["target"] for p in spec["polarities"] if p["polarity"] == "FIRE")
    batch = ConfigCollector(scan, "ephcommit").collect(CONFIG_FIX_DIR / fire_target)
    items = [n for n in batch["nodes"] if n.label == "ConfigItem"]
    assert items, "FIRE fixture should produce ConfigItem nodes to round-trip"
    try:
        ss.write_batch(collector_driver, batch)

        for n in items:
            nk = {k: n.props[k] for k in ss.node_key("ConfigItem")}
            stored = ss.read_node(collector_driver, "ConfigItem", nk)
            assert stored is not None, f"ConfigItem {nk} did not round-trip"
            assert stored["key"] == n.props["key"]
            assert stored["value"] == n.props["value"]
            assert stored["provenance"] == "declared"
            assert stored.get("scan_id") == scan

        before = ss.count_nodes(collector_driver, "ConfigItem", scan)
        ss.write_batch(collector_driver, batch)  # idempotent re-write
        after = ss.count_nodes(collector_driver, "ConfigItem", scan)
        assert after == before, f"re-write duplicated ConfigItem nodes: {before} -> {after}"
    finally:
        with collector_driver.session(database=SYSTEM_DB) as s:
            s.run("MATCH (n {scan_id: $sid}) DETACH DELETE n", sid=scan).consume()


# ---------- Doc 14/15: Tier 3 fenced corpus (breadth at larger N) ----------
def test_collectors_match_expected_over_corpus():
    """Tier 3 fenced corpus (CLAUDE.md §9 'scale breadth'). The secret + config collectors
    stay conformant over a small LABELED set: known-bad samples emit EXACTLY the labeled
    facts, clean samples stay SILENT. Truth is the expected.json labels, not the code. The
    corpus must contain both polarities, or it would prove nothing. THE WALL: the collectors
    record secrets/config settings as facts here; they never classify danger (a verdict)."""
    manifest = json.loads((CORPUS_DIR / "expected.json").read_text())
    samples = manifest["samples"]
    assert any(s["expected"] for s in samples), "corpus must contain known-bad samples"
    assert any(not s["expected"] for s in samples), "corpus must contain clean (silent) samples"

    for sample in samples:
        path = CORPUS_DIR / sample["file"]
        if sample["collector"] == "secret":
            nodes = [n for n in SecretCollector("corpusS", "abc").collect(path)["nodes"]
                     if n.label == "Secret"]
            got = sorted(n.props["kind"] for n in nodes)
            want = sorted(e["kind"] for e in sample["expected"])
        elif sample["collector"] == "config":
            nodes = [n for n in ConfigCollector("corpusC", "abc").collect(path)["nodes"]
                     if n.label == "ConfigItem"]
            got = sorted(n.props["key"] for n in nodes)
            want = sorted(e["key"] for e in sample["expected"])
        else:
            raise AssertionError(f"unknown collector {sample['collector']!r} in corpus manifest")

        assert got == want, f"{sample['file']}: emissions {got} != expected {want}"
        # conformance at N: every emitted node still carries partition + provenance
        for n in nodes:
            assert n.props.get("scan_id") and n.props.get("provenance"), \
                f"{sample['file']}: emitted {n.label} missing scan_id/provenance"
