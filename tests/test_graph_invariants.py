"""Graph / fact gates (Doc 12 s2.2). These assert facts on a POPULATED Neo4j graph
and carry the `neo4j` marker. They SKIP cleanly when no bolt connection is present
(via the `neo4j_session` fixture), so the runnable subset is never turned red by
missing infra. With `infra/` up and the gold graph loaded (Phases P0-P5) they are
the in-graph counterparts of the structural gates and the AST oracle.

Function names embed the keyword the registry's `-k` selector targets
(provenance / partition / bridge / reach / pin / rbac)."""
import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.neo4j

GOLD_PURL = "pkg:pypi/pyyaml@5.3.1"

# The scan partition the P2 framework populate step writes (scripts/populate_system_
# roundtrip.sh). DISTINCT from the S2 'gold' throwaway deps on purpose: the system
# non-vacuity guard checks for THIS partition, so the gate proves it is exercising
# framework-written nodes, not coasting on the S2 leftovers.
FRAMEWORK_SCAN = "p2-roundtrip"

# The two scan partitions the P3 CPG adapter populate step writes (scripts/populate_
# cpg_partitions.sh) — the normalized code region for each polarity. The provenance
# and partition gates additionally guard NON-VACUITY on THESE partitions so they
# prove something about P3's adapter writes, not just P2's round-trip leftovers.
# (This gate only checks the region LANDED conformantly; whether the vulnerable side
# REACHES the sink is the P5 reachability verdict's job, not this gate's.)
CPG_SCANS = ("cpg-vuln", "cpg-patched")
# A normalized code region must carry the canonical CPG spine: the adapter emits all
# of these labels (Doc 8). Asserting they are present in each partition proves a real
# region landed, not just an arbitrary node.
CPG_REGION_LABELS = ("CpgFile", "CpgModule", "CpgMethod", "CpgCall", "EntryPoint")

# Physical database names (Doc 3; dash-separated). Overridable for non-default
# deployments; the gates target these by default. Kept in sync with conftest.
SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")
REFERENCE_DB = os.environ.get("SENTRY_REFERENCE_DB", "sentry-reference")
VERSION_DB = os.environ.get("SENTRY_VERSION_DB", "sentry-version")

# The pinned gold snapshot id (load_reference_snapshot.sh default; the Finding pins to it,
# and the Snapshot METADATA node lives in the version store, populate_version_snapshot.sh).
GOLD_SNAPSHOT = "gold-2020-14343-v1"


def _count(session, cypher, **params):
    return session.run(cypher, **params).single()["v"]


def test_provenance_present_and_in_enum(neo4j_driver):
    """G-GRAPH-PROVENANCE / INV-PROV-NODE, INV-PROV-REL.

    Checks BOTH real databases (registry pass_when: 'violation count == 0 on
    sentry-system and sentry-reference'), each via its own named session — NOT the
    default `neo4j` db, where the check would pass vacuously on emptiness.

    Non-vacuity guards (both halves must exercise loaded data, never pass on
    emptiness): the reference graph must be NON-EMPTY (P1's gold snapshot), AND — as
    of P2 — the system graph must contain the FRAMEWORK-written partition
    (FRAMEWORK_SCAN), so an unpopulated system graph turns this RED rather than green.
    The system guard checks that specific partition, not mere non-emptiness, so it
    cannot coast on the S2 'gold' throwaway deps."""
    enum = ["proven", "declared", "inferred", "human"]
    bad_node_q = ("MATCH (n) WHERE n.provenance IS NULL OR NOT n.provenance IN $enum "
                  "RETURN count(n) AS v")
    bad_rel_q = ("MATCH ()-[r]->() WHERE r.provenance IS NULL OR NOT r.provenance IN $enum "
                 "RETURN count(r) AS v")
    for db in (SYSTEM_DB, REFERENCE_DB):
        with neo4j_driver.session(database=db) as s:
            assert _count(s, bad_node_q, enum=enum) == 0, f"{db}: node(s) with bad/missing provenance"
            assert _count(s, bad_rel_q, enum=enum) == 0, f"{db}: rel(s) with bad/missing provenance"

    with neo4j_driver.session(database=REFERENCE_DB) as s:
        ref_nodes = _count(s, "MATCH (n) RETURN count(n) AS v")
    assert ref_nodes > 0, (
        f"{REFERENCE_DB} is empty — the P1 gold snapshot is not loaded; this gate "
        "must test loaded data, not pass vacuously on an empty database")

    with neo4j_driver.session(database=SYSTEM_DB) as s:
        fw_nodes = _count(s, "MATCH (n {scan_id: $sid}) RETURN count(n) AS v", sid=FRAMEWORK_SCAN)
    assert fw_nodes > 0, (
        f"{SYSTEM_DB} has no framework-written partition scan_id={FRAMEWORK_SCAN!r} — "
        "run scripts/populate_system_roundtrip.sh; this gate must exercise framework "
        "writes, not the S2 'gold' throwaway deps")

    # P3 non-vacuity: the CPG-adapter partitions must be present. The global node/rel
    # provenance sweeps above already ran over EVERY node+rel in sentry-system, so once
    # these partitions exist their provenance is validated by those sweeps — this guard
    # ensures the gate is actually exercising P3 adapter writes (not coasting on the P2
    # round-trip partition or the S2 'gold' deps).
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        for sid in CPG_SCANS:
            n = _count(s, "MATCH (n {scan_id: $sid}) RETURN count(n) AS v", sid=sid)
            assert n > 0, (
                f"{SYSTEM_DB} has no CPG-adapter partition scan_id={sid!r} — run "
                "scripts/populate_cpg_partitions.sh; the provenance gate must exercise "
                "P3 adapter writes, not only the P2 round-trip partition")


def test_partition_keys_present(neo4j_driver):
    """G-GRAPH-PARTITION / INV-PART-SYS + INV-PART-REF.

    Every system node carries scan_id (checked on sentry-system); every reference
    node carries snapshot_id (checked on sentry-reference). Each invariant runs
    against its OWN physical database — the old single-default-db form excluded the
    reference labels and so could never actually see a reference node.

    Non-vacuity guards (P2): the reference graph must be NON-EMPTY (INV-PART-REF on
    loaded data), AND the system graph must contain the FRAMEWORK-written partition
    (FRAMEWORK_SCAN) so INV-PART-SYS is asserted on framework writes — RED on an
    unpopulated system graph, and proven against that specific partition rather than
    the S2 'gold' throwaway deps."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        # sentry-system holds only system labels (physical DB separation), so a
        # bare scan_id check is sufficient — no reference-label exclusions needed.
        sys_violations = _count(s, "MATCH (n) WHERE n.scan_id IS NULL RETURN count(n) AS v")
        fw_nodes = _count(s, "MATCH (n {scan_id: $sid}) RETURN count(n) AS v", sid=FRAMEWORK_SCAN)
    assert sys_violations == 0, f"{SYSTEM_DB}: system node(s) missing scan_id"
    assert fw_nodes > 0, (
        f"{SYSTEM_DB} has no framework-written partition scan_id={FRAMEWORK_SCAN!r} — "
        "run scripts/populate_system_roundtrip.sh; INV-PART-SYS must be proven on "
        "framework writes, not the S2 'gold' throwaway deps")

    # P3 non-vacuity + region shape: each CPG-adapter partition must exist AND carry the
    # canonical CPG spine (a real normalized code region landed, Doc 8), so INV-PART-SYS
    # is proven on P3 adapter writes. sys_violations above already proved every system
    # node — P3 included — carries scan_id; this asserts the partitions are non-vacuous
    # and well-shaped. It does NOT assert reachability (the FIRE/SILENT verdict is P5).
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        for sid in CPG_SCANS:
            for label in CPG_REGION_LABELS:
                c = _count(s, f"MATCH (n:`{label}` {{scan_id: $sid}}) RETURN count(n) AS v",
                           sid=sid)
                assert c > 0, (
                    f"{SYSTEM_DB} partition scan_id={sid!r} is missing {label} — run "
                    "scripts/populate_cpg_partitions.sh; INV-PART-SYS must be proven on a "
                    "real P3 normalized code region, not the P2 round-trip partition")

    with neo4j_driver.session(database=REFERENCE_DB) as s:
        ref_total = _count(s, "MATCH (n) RETURN count(n) AS v")
        ref_violations = _count(s, "MATCH (n) WHERE n.snapshot_id IS NULL RETURN count(n) AS v")
    assert ref_total > 0, (
        f"{REFERENCE_DB} is empty — the P1 gold snapshot is not loaded; INV-PART-REF "
        "would pass vacuously on zero rows")
    assert ref_violations == 0, f"{REFERENCE_DB}: reference node(s) missing snapshot_id"


def test_framework_roundtrip_provenance_and_partition(collector_driver):
    """G-GRAPH-PROVENANCE + G-GRAPH-PARTITION (P2 exit criteria, write side).

    The framework's store layer round-trips a conformant write, and a re-write does
    not duplicate. Writes go through collector_role (the Wall, write side), under an
    EPHEMERAL partition that is deleted afterward (hermetic — the persistent proof
    partition is the populate step's job). Asserts:
      * every written node reads back with identical properties (round-trip equal),
        scan_id + provenance present on each;
      * a second identical write leaves node counts stable (idempotent
        MERGE-on-NODE-KEY — a re-scan does not duplicate)."""
    import system_store as ss
    from p2_roundtrip_fixture import build_batch

    scan = "p2-rt-eph"
    batch = build_batch(scan, "ephcommit")
    labels = {n.label for n in batch["nodes"]}
    try:
        ss.write_batch(collector_driver, batch)

        for n in batch["nodes"]:  # round-trip: read back by NODE KEY, compare exactly
            key = {k: n.props[k] for k in ss.node_key(n.label)}
            stored = ss.read_node(collector_driver, n.label, key)
            assert stored is not None, f"{n.label} {key} did not round-trip"
            assert stored.get("scan_id") == scan and stored.get("provenance"), \
                f"{n.label}: missing partition/provenance after write"
            for k, v in n.props.items():
                assert stored.get(k) == v, f"{n.label}.{k}: wrote {v!r}, read {stored.get(k)!r}"

        before = {lbl: ss.count_nodes(collector_driver, lbl, scan) for lbl in labels}
        ss.write_batch(collector_driver, batch)  # idempotent re-write
        after = {lbl: ss.count_nodes(collector_driver, lbl, scan) for lbl in labels}
        assert after == before, f"re-write duplicated nodes: before={before} after={after}"
        assert all(c == 1 for c in after.values()), f"expected one node per label, got {after}"
    finally:
        with collector_driver.session(database=SYSTEM_DB) as s:
            s.run("MATCH (n {scan_id: $sid}) DETACH DELETE n", sid=scan).consume()


def test_malformed_write_missing_provenance_or_partition_rejected_by_constraint(collector_driver):
    """G-GRAPH-PROVENANCE + G-GRAPH-PARTITION (P2 exit criteria, DB is first line).

    A malformed write is rejected by a DATABASE CONSTRAINT, not by app code — the
    engine is the first line of defence (Doc 12), independent of the framework's
    emit-time validation. Two raw writes via collector_role (bypassing the validator
    on purpose):
      * a Dependency with NO provenance -> NODE_PROPERTY_EXISTENCE (dependency_prov);
      * a Dependency with NO scan_id     -> NODE KEY (dependency_key) requires it.
    Both must raise ConstraintValidationFailed and create nothing."""
    from neo4j.exceptions import Neo4jError

    scan = "p2-malformed-eph"
    missing_prov = ("CREATE (d:Dependency {scan_id: $sid, purl: 'pkg:pypi/evil@0', "
                    "commit_sha: 'x', name: 'evil', version: '0', scope: 'required'})")
    missing_scan = ("CREATE (d:Dependency {purl: 'pkg:pypi/evil@0', commit_sha: 'x', "
                    "name: 'evil', version: '0', scope: 'required', provenance: 'declared'})")
    try:
        for cypher in (missing_prov, missing_scan):
            with collector_driver.session(database=SYSTEM_DB) as s:
                with pytest.raises(Neo4jError) as err:
                    s.run(cypher, sid=scan).consume()
            assert "ConstraintValidation" in (err.value.code or ""), \
                f"expected a constraint rejection, got code={err.value.code!r}"
        with collector_driver.session(database=SYSTEM_DB) as s:  # nothing leaked
            leaked = s.run("MATCH (n {scan_id: $sid}) RETURN count(n) AS v", sid=scan).single()["v"]
        assert leaked == 0, f"malformed writes leaked {leaked} node(s)"
    finally:
        with collector_driver.session(database=SYSTEM_DB) as s:
            s.run("MATCH (n {scan_id: $sid}) DETACH DELETE n", sid=scan).consume()


def test_rbac_wall_collector_cannot_write_reference(collector_driver):
    """G-RBAC-WALL / INV-RBAC-WALL — the Wall, write side.

    collector_role writes sentry-system ONLY. An attempt to write canon
    (sentry-reference) AS collector_user must be rejected with an authorization
    error — the database enforces that a fact-writer can never mutate the immutable
    reference graph, complementing the narrator read-only wall."""
    from neo4j.exceptions import Neo4jError

    with collector_driver.session(database=REFERENCE_DB) as s:
        with pytest.raises(Neo4jError) as err:
            s.run("CREATE (:Cwe {snapshot_id: 'rbac-probe', cwe_id: 'CWE-0', "
                  "reference_layer: 'structured_spine', provenance: 'declared'})").consume()
    code = err.value.code or ""
    assert "Forbidden" in code or "Security" in code, \
        f"collector write to canon must be an authorization error, got code={code!r}"


def test_bridge_resolves_on_gold_graph(neo4j_driver):
    """G-GRAPH-BRIDGE / INV-BRIDGE.

    The EXPORTS_MODULE bridge (Dependency pyyaml@5.3.1 -> CpgModule 'yaml') is built by
    the dependency collector + scripts/populate_dependency_bridge.sh (Phase P4), AFTER
    the P3 CPG adapter has landed CpgModule('yaml') in each polarity partition. The
    bridge is written INTO those same partitions (cpg-vuln, cpg-patched) because
    EXPORTS_MODULE is a sentry-system edge: a package and the module it exports must
    share a scan_id or the join cannot resolve — and P5's reachability must walk the
    bridge in BOTH polarities (the dependency is declared in both; only reachability
    differs). Per partition this asserts, on the named sentry-system db (NOT the empty
    default `neo4j`, which would pass vacuously):

      * NON-VACUITY — CpgModule('yaml'), the bridge TARGET authored by P3, is present;
        an unloaded graph turns this RED rather than vacuously green.
      * POSITIVE    — the bridge path pyyaml@5.3.1 -[:EXPORTS_MODULE]-> 'yaml' resolves
        (path count > 0) with provenance 'declared' (pyyaml metadata states the module,
        Doc 2 §2.5).
      * NEGATIVE    — pyyaml bridges ONLY to module 'yaml', never to any other module;
        a bridge that resolves to anything would prove nothing.
    """
    BRIDGE_SCANS = ("cpg-vuln", "cpg-patched")  # where P3 landed CpgModule('yaml')
    MODULE = "yaml"
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        for sid in BRIDGE_SCANS:
            # non-vacuity: the bridge target (P3's CpgModule) must exist in this partition
            mods = _count(s,
                "MATCH (m:CpgModule {scan_id:$sid, import_name:$im}) RETURN count(m) AS v",
                sid=sid, im=MODULE)
            assert mods > 0, (
                f"{SYSTEM_DB} partition {sid!r} has no CpgModule(import_name={MODULE!r}) — run "
                "scripts/populate_cpg_partitions.sh first; the bridge target must exist (Doc 9 §2) "
                "or this gate would assert on an unloaded graph")

            # POSITIVE: the bridge resolves pyyaml@5.3.1 -> module 'yaml' (path count > 0)
            paths = _count(s,
                "MATCH (d:Dependency {scan_id:$sid, purl:$purl})"
                "-[r:EXPORTS_MODULE]->(m:CpgModule {scan_id:$sid, import_name:$im}) "
                "RETURN count(r) AS v",
                sid=sid, purl=GOLD_PURL, im=MODULE)
            assert paths > 0, (
                f"{SYSTEM_DB} partition {sid!r}: bridge {GOLD_PURL} -[:EXPORTS_MODULE]-> {MODULE!r} "
                "does not resolve — run scripts/populate_dependency_bridge.sh (P4); without it the "
                "flagship join returns zero rows on the gold case itself (Doc 9 §2)")

            # provenance discipline: pyyaml metadata DECLARES the module -> 'declared'
            declared = _count(s,
                "MATCH (:Dependency {scan_id:$sid, purl:$purl})"
                "-[r:EXPORTS_MODULE {provenance:'declared'}]->(:CpgModule {scan_id:$sid, import_name:$im}) "
                "RETURN count(r) AS v",
                sid=sid, purl=GOLD_PURL, im=MODULE)
            assert declared > 0, (
                f"{sid!r}: bridge provenance must be 'declared' (pyyaml metadata states module "
                f"{MODULE!r}, Doc 2 §2.5)")

            # NEGATIVE discipline: pyyaml bridges ONLY to 'yaml', never to another module
            wrong = _count(s,
                "MATCH (:Dependency {scan_id:$sid, purl:$purl})"
                "-[r:EXPORTS_MODULE]->(m:CpgModule) WHERE m.import_name <> $im "
                "RETURN count(r) AS v",
                sid=sid, purl=GOLD_PURL, im=MODULE)
            assert wrong == 0, (
                f"{sid!r}: pyyaml must bridge ONLY to module {MODULE!r}, found {wrong} edge(s) to "
                "another module — a bridge that resolves to anything proves nothing")


def test_reach_fires_on_vulnerable_and_silent_on_patched(verdict_driver):
    """G-GRAPH-REACH / INV-REACH-POS, INV-REACH-NEG — THE FLAGSHIP.

    The production verdict (verdict/reachable_vulnerable_dependency.py) over the populated
    graph FIRES on the vulnerable partition and stays SILENT on the patched one — the
    in-graph counterpart of the AST oracle. BOTH polarities; one side alone proves nothing
    (a query that always fires would pass a positive-only test). Runs AS verdict_role.

    This asserts two things, on the NAMED databases (never the empty default `neo4j`):
      * the verdict's COMPUTE over the composite returns FIRE on cpg-vuln / SILENT on
        cpg-patched (and patched is silent for the RIGHT reason — the vulnerable dependency
        IS present, the sink is just unreachable, not a missing-data false negative); and
      * the PERSISTED Finding (materialized by scripts/populate_verdict.sh as verdict_role)
        is present for cpg-vuln and absent for cpg-patched — so deleting it turns this RED
        (the RED->GREEN falsification keys off persistence, not recomputation).

    Non-vacuity guards force RED (not a false green) if the inputs the verdict reads —
    the bridge + exposed entry point in each partition, and the gold reference snapshot —
    are not loaded."""
    import json

    import reachable_vulnerable_dependency as rvd

    spec = json.loads((REPO_ROOT / "fixtures" / "pyyaml_gold" / "expected.json").read_text())
    purl = spec["dependency"]["purl"]
    sink = spec["vulnerable_sink"]
    sink_fqn = f"{sink['module']}.{sink['function']}"   # 'yaml.load'

    # --- non-vacuity: the data the polarities assert on must be present in BOTH partitions ---
    with verdict_driver.session(database=SYSTEM_DB) as s:
        for sid in CPG_SCANS:
            bridges = _count(s,
                "MATCH (:Dependency {scan_id:$sid, purl:$purl})-[:EXPORTS_MODULE]->"
                "(:CpgModule {scan_id:$sid}) RETURN count(*) AS v", sid=sid, purl=purl)
            assert bridges > 0, (
                f"{SYSTEM_DB} partition {sid!r}: no Dependency+EXPORTS_MODULE bridge — run "
                "scripts/populate_cpg_partitions.sh then scripts/populate_dependency_bridge.sh; "
                "the reach gate must test loaded data, not 'prove' SILENT on missing data")
            entries = _count(s,
                "MATCH (:EntryPoint {scan_id:$sid, exposure:'exposed'}) RETURN count(*) AS v",
                sid=sid)
            assert entries > 0, (
                f"{SYSTEM_DB} partition {sid!r}: no exposed EntryPoint — run "
                "scripts/populate_cpg_partitions.sh")
    with verdict_driver.session(database=REFERENCE_DB) as s:
        cves = _count(s, "MATCH (c:Cve {snapshot_id:$snap}) RETURN count(c) AS v", snap=GOLD_SNAPSHOT)
    assert cves > 0, (
        f"{REFERENCE_DB}: gold snapshot {GOLD_SNAPSHOT!r} not loaded — run "
        "scripts/load_reference_snapshot.sh; the right side of the join is missing")

    # --- run the verdict COMPUTE over the composite on both polarities (no write) ---
    vuln = rvd.evaluate(verdict_driver, scan_id="cpg-vuln", purl=purl,
                        sink_fqn=sink_fqn, snapshot_id=GOLD_SNAPSHOT)
    patched = rvd.evaluate(verdict_driver, scan_id="cpg-patched", purl=purl,
                           sink_fqn=sink_fqn, snapshot_id=GOLD_SNAPSHOT)

    # INV-REACH-POS: FIRES on the vulnerable fixture, deterministically provisional/inferred
    # (the path carries declared ENTERS_AT + declared EXPORTS_MODULE + inferred MATCHES_CPE).
    assert vuln.fired, f"verdict did NOT fire on cpg-vuln (INV-REACH-POS): {vuln.reasons}"
    assert vuln.cve_id == "CVE-2020-14343" and vuln.cwe_id == "CWE-502", \
        f"cpg-vuln reached the wrong CVE/CWE: cve={vuln.cve_id} cwe={vuln.cwe_id}"
    assert (vuln.confidence, vuln.provenance) == ("provisional", "inferred"), (
        f"weakest-edge confidence/provenance wrong: confidence={vuln.confidence} "
        f"provenance={vuln.provenance} ({vuln.reasons})")

    # INV-REACH-NEG: SILENT on the patched fixture — and for the RIGHT reason.
    assert not patched.fired, f"verdict must be SILENT on cpg-patched (INV-REACH-NEG): {patched.reasons}"
    assert patched.vulnerable and not patched.reachable, (
        "cpg-patched must be SILENT because the sink is UNREACHABLE, not because the "
        f"vulnerable dependency is absent — vulnerable={patched.vulnerable}, "
        f"reachable={patched.reachable} ({patched.reasons}); a silence from missing data "
        "would be a false negative, not a true negative")

    # --- the PERSISTED verdict (populate_verdict.sh, as verdict_role): a Finding for the
    # vulnerable partition, NONE for the patched one. This is what the falsification toggles. ---
    with verdict_driver.session(database=SYSTEM_DB) as s:
        vuln_findings = _count(s,
            "MATCH (f:Finding {scan_id:'cpg-vuln', finding_type:$ft}) RETURN count(f) AS v",
            ft=rvd.FINDING_TYPE)
        patched_findings = _count(s,
            "MATCH (f:Finding {scan_id:'cpg-patched', finding_type:$ft}) RETURN count(f) AS v",
            ft=rvd.FINDING_TYPE)
    assert vuln_findings > 0, (
        "no persisted reachable_vulnerable_dependency Finding for cpg-vuln — run "
        "scripts/populate_verdict.sh (the verdict materializes it into sentry-system as "
        "verdict_role); deleting it is exactly the RED state the falsification proves")
    assert patched_findings == 0, (
        f"cpg-patched must carry NO reachable_vulnerable_dependency Finding (SILENT), "
        f"found {patched_findings} — a finding here would be a false positive")


def test_purl_native_match_pos_and_neg(neo4j_driver):
    """G-GRAPH-PURL-MATCH / INV-PURL-MATCH-POS, INV-PURL-MATCH-NEG.

    Purl-native vulnerability join, both polarities, COMPUTED across the two stores
    (no stored MATCHES_PURL edge — materializing that is the S8 verdict's job, and
    Neo4j cannot hold a relationship spanning sentry-system and sentry-reference).
    The predicate is verdict/purl_match.py: ecosystem + package equal AND version in
    [introduced, fixed) with PEP 440 ordering.

      POS  pyyaml@5.3.1 — in [0, 5.4) — must match and reach CVE-2020-14343 via the
           reference-internal AffectedRange<-AFFECTS_RANGE-OsvVuln-ALIASES_CVE->Cve
           path, WITHOUT any Cpe / MATCHES_CPE.
      NEG  pyyaml@5.4   — the fixed boundary; the half-open range excludes it — must
           NOT match (the backported-fix false-positive guard).

    Non-vacuity guard: both seeded Dependencies (scan_id='gold') AND at least one OSV
    AffectedRange must exist, else this gate has nothing to test and goes RED — it
    must exercise loaded data, never pass on an empty graph (same discipline as the
    S1 reference gates). RED before the OSV snapshot is loaded / deps seeded; GREEN
    after."""
    import purl_match

    POS = "pkg:pypi/pyyaml@5.3.1"
    NEG = "pkg:pypi/pyyaml@5.4"
    GOLD_CVE = "CVE-2020-14343"

    with neo4j_driver.session(database=SYSTEM_DB) as sys_s, \
         neo4j_driver.session(database=REFERENCE_DB) as ref_s:
        deps = purl_match.read_dependencies(sys_s, scan_id="gold")
        ranges = purl_match.read_affected_ranges(ref_s, snapshot_id=None)
        matches = purl_match.join(deps, ranges)

    dep_purls = {d["purl"] for d in deps}
    # --- non-vacuity guard: the data the polarities assert on must be present ---
    assert POS in dep_purls and NEG in dep_purls, (
        f"both S2 fixtures must be seeded in {SYSTEM_DB} (scan_id='gold'); have "
        f"{sorted(dep_purls)} — the purl gate must test loaded data, not pass vacuously")
    assert ranges, (
        f"no OSV AffectedRange in {REFERENCE_DB}; the OSV snapshot is not loaded — "
        "this gate must exercise loaded data, not pass on an empty reference graph")

    pos = [m for m in matches if m.purl == POS]
    neg = [m for m in matches if m.purl == NEG]

    # INV-PURL-MATCH-POS: in-range purl matches AND reaches the CVE via the OSV path.
    assert len(pos) > 0, f"{POS} should match an OSV affected range but did not"
    assert any(GOLD_CVE in m.cve_ids for m in pos), (
        f"{POS} matched a range but did not reach {GOLD_CVE} via ALIASES_CVE (no CPE)")
    # INV-PURL-MATCH-NEG: the patched/fixed-boundary version does NOT match.
    assert len(neg) == 0, (
        f"{NEG} is at the fixed boundary (half-open excludes it) and must NOT match; got {neg}")


def test_pin_every_finding_resolves_to_a_snapshot(neo4j_driver):
    """G-GRAPH-PIN / INV-PIN.

    Every Finding's reference_snapshot_id resolves to a Snapshot node. A Finding lives in
    sentry-system; the authoritative Snapshot METADATA node lives in the VERSION store
    (Doc 6, populate_version_snapshot.sh) — so this is a CROSS-DATABASE check, read from
    each NAMED db. The old single-default-`neo4j`-session form could never see either node
    and passed vacuously on emptiness (the false green this fixture set was corrected to
    avoid); it is replaced here.

    Non-vacuity: at least one Finding must exist (the P5 FIRE finding) so INV-PIN is proven
    on a real pin, never green on an empty graph."""
    with neo4j_driver.session(database=SYSTEM_DB) as s:
        finding_snaps = [r["snap"] for r in
                         s.run("MATCH (f:Finding) RETURN f.reference_snapshot_id AS snap")]
    with neo4j_driver.session(database=VERSION_DB) as s:
        known = {r["sid"] for r in s.run("MATCH (sn:Snapshot) RETURN sn.snapshot_id AS sid")}

    assert finding_snaps, (
        f"no Finding in {SYSTEM_DB} — run scripts/populate_verdict.sh (P5); INV-PIN must be "
        "proven on a real Finding, not pass vacuously on an empty graph")
    unresolved = sorted({s for s in finding_snaps if s not in known})
    assert not unresolved, (
        f"Finding(s) pin to reference_snapshot_id(s) with no Snapshot node in {VERSION_DB}: "
        f"{unresolved} (known snapshots: {sorted(known)}) — run "
        "scripts/populate_version_snapshot.sh so every pin resolves")


def test_rbac_wall_verdict_can_write_finding_narrator_cannot(verdict_driver):
    """G-RBAC-WALL / INV-RBAC-WALL — the Finding write side of the Wall.

    Complement to test_rbac_wall_narrator_cannot_write: the ONE write a verdict performs
    (a Finding into sentry-system) SUCCEEDS as verdict_role and is REJECTED as
    narrator_role. Together they prove the persisted P5 Finding was writable by
    verdict_role and could NOT have been written by the LLM's narrator_role (Doc 2 §8,
    Doc 3 §7). Hermetic: an EPHEMERAL Finding in a throwaway partition, deleted afterward
    as verdict_role — never touches the real verdict's partitions."""
    from neo4j import GraphDatabase
    from neo4j.exceptions import Neo4jError

    scan = "p5-rbac-eph"
    write = ("MERGE (f:Finding {scan_id:$sid, uid:'p5-rbac-probe'}) "
             "SET f.commit_sha='x', f.finding_type='reachable_vulnerable_dependency', "
             "f.verdict_query_version='probe', f.reference_snapshot_id='probe', "
             "f.confidence='provisional', f.provenance='inferred'")
    try:
        # verdict_role CAN write the Finding it materializes (the sanctioned one write).
        with verdict_driver.session(database=SYSTEM_DB) as s:
            s.run(write, sid=scan).consume()
            wrote = s.run("MATCH (f:Finding {scan_id:$sid}) RETURN count(f) AS v",
                          sid=scan).single()["v"]
        assert wrote == 1, "verdict_role must be able to write the Finding it materializes"

        # narrator_role CANNOT — the identical write is an authorization error.
        uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
        n_user = os.environ.get("NARRATOR_USER", "narrator_user")
        n_pw = os.environ.get("NARRATOR_PASSWORD", "narrator_pw_changeme")
        try:
            ndriver = GraphDatabase.driver(uri, auth=(n_user, n_pw))
            ndriver.verify_connectivity()
        except Exception as exc:  # narrator_user not provisioned yet -> skip, do not fail
            pytest.skip(f"narrator_user not provisioned/reachable ({exc.__class__.__name__})")
        try:
            with ndriver.session(database=SYSTEM_DB) as ns:
                with pytest.raises(Neo4jError) as err:
                    ns.run(write, sid=scan + "-narr").consume()
            code = err.value.code or ""
            assert "Forbidden" in code or "Security" in code, (
                f"narrator Finding write must be an authorization error, got code={code!r}")
        finally:
            ndriver.close()
    finally:
        # cleanup AS verdict_role (it owns DELETE on Finding nodes); the Finding has no rels.
        with verdict_driver.session(database=SYSTEM_DB) as s:
            s.run("MATCH (f:Finding {scan_id:$sid}) DELETE f", sid=scan).consume()


def test_rbac_wall_narrator_cannot_write(neo4j_session):
    """G-RBAC-WALL / INV-RBAC-WALL — the Wall at the privilege layer.

    Connect AS narrator_role (the LLM role, provisioned as narrator_user in
    07_users.cypher) and attempt a write to sentry-system. It MUST be rejected
    with an authorization error: narrator_role has read on Finding only and zero
    write/create grant anywhere (06_rbac_roles.cypher). This is the DB-enforced
    complement to the in-code Wall — the LLM role can never write a verdict store.

    The `neo4j_session` parameter gates this on bolt being up (it skips otherwise);
    the actual assertion uses a SEPARATE driver authenticated as the narrator."""
    from neo4j import GraphDatabase
    from neo4j.exceptions import Neo4jError

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    n_user = os.environ.get("NARRATOR_USER", "narrator_user")
    n_pw = os.environ.get("NARRATOR_PASSWORD", "narrator_pw_changeme")
    try:
        ndriver = GraphDatabase.driver(uri, auth=(n_user, n_pw))
        ndriver.verify_connectivity()
    except Exception as exc:  # narrator_user not provisioned yet -> skip, do not fail
        pytest.skip(f"narrator_user not provisioned/reachable ({exc.__class__.__name__})")

    try:
        with ndriver.session(database="sentry-system") as nsession:
            with pytest.raises(Neo4jError) as err:
                nsession.run(
                    "CREATE (:Finding {scan_id:'rbac-probe', uid:'rbac-probe'})"
                ).consume()
        code = err.value.code or ""
        assert "Forbidden" in code or "Security" in code, (
            f"narrator write must be rejected as an authorization error, got code={code!r}")
    finally:
        ndriver.close()
