"""dispatch/driver.py — the scan front door orchestration (control plane, Doc 23).

This unit (cp.scan-frontdoor) builds the entry step: ``resolve_target`` maps a scan
target — a local repo path or a ``git-url@commit`` — to a deterministic
``ScanContext``. The ``scan_id`` is DERIVED (Doc 2 §5.3), never random, so re-scanning
the same target MERGEs onto the same partition instead of duplicating nodes. Invalid
targets FAIL CLOSED: ``resolve_target`` raises and yields no partial context, so nothing
downstream ever runs on a half-resolved scan.

The Wall (CLAUDE.md §0) is unchanged: this file only resolves identity here, and (in
later control-plane units) ORCHESTRATES the existing, approved collectors under one
``scan_id``. It writes no fact by judgment and decides no verdict.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import framework
# Seam A (Doc 23 §5.4): the front door ORCHESTRATES the existing, approved data-plane
# collectors — it does NOT reimplement a shadow pipeline that fabricates its own facts.
# These names are bound at module scope so `collect_and_correlate` runs the REAL
# collectors under one scan_id; the gate spies them (patching driver.<name>) to prove the
# scan graph is populated FROM the collectors, not by the driver's own judgment.
# `project_graphson` reduces a raw Joern GraphSON export to the adapter-input envelope, so
# the no-db captured-CPG path drives the SAME normalize the live scan does (INTERFACES I3).
from collectors.joern_adapter import JoernCpgAdapter, drive_joern, project_graphson
from collectors.dependency_collector import DependencyCollector

# Seam B (Doc 23 §5.4): verdicts run THROUGH the registry hub — never imported ad hoc, never
# re-decided here. `registry` names which deterministic verdict queries exist; the verdict
# modules own the decision (their pure `decide()` is the no-db shadow of their COMPOSITE_READ
# Cypher). The driver only READS the scan graph into each verdict's inputs and packages the
# verdict's own output — it decides no verdict (the Wall, CLAUDE.md §0).
import registry as verdict_registry
import secret_reachable
import reachable_dangerous_sink
import reachable_tainted_sink
import dangerous_config
import reachable_vulnerable_dependency          # the flagship (dependency-CVE reachability)
import xservice_reachable_vulnerable_dependency as xservice_rvd  # the flagship's cross-service twin
import purl_match                               # purl parse (versionless-purl reference lookup)
from dispatch import taint_catalog

# Sentinel commit_sha for a local working tree with no git metadata: a fixed,
# non-secret constant (NEVER a live or random value) so the scan_id stays
# deterministic even when the target is not a git checkout.
_NO_COMMIT = "0" * 40

# git-url@commit: a URL (scheme://…, or git@host:path) PINNED at an immutable commit
# hash (7–40 hex). We only accept an immutable pin — an unpinned URL or a symbolic ref
# (branch/tag) is not deterministically resolvable here and must fail closed.
_GIT_URL_RE = re.compile(
    r"^(?P<url>(?:[a-zA-Z][\w+.-]*://|git@).+?)@(?P<commit>[0-9a-fA-F]{7,40})$"
)


@dataclass(frozen=True)
class ScanContext:
    """The resolved identity of one scan. ``scan_id`` partitions every fact the scan
    writes (Doc 2 §5 / Doc 21 §8.1). Frozen: identity is fixed once resolved."""

    scan_id: str
    commit_sha: str
    root: str


def _scan_id(target: str, commit_sha: str) -> str:
    """Doc 2 §5.3 — deterministic identity. Same (target, commit_sha) -> same scan_id."""
    return hashlib.sha1("|".join([target, commit_sha]).encode("utf-8")).hexdigest()


def _git_head(root: str) -> str:
    """The checked-out commit of ``root`` if it is a git repo, else the _NO_COMMIT
    sentinel. A missing git binary or a non-repo path degrades to the sentinel rather
    than crashing — a local dir is a legitimate, deterministic scan target."""
    try:
        out = subprocess.run(
            ["git", "-C", root, "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return _NO_COMMIT
    sha = out.stdout.strip()
    return sha if out.returncode == 0 and sha else _NO_COMMIT


def resolve_target(target: str, workdir: str) -> ScanContext:
    """Resolve a scan target to a deterministic ``ScanContext``, or raise (fail closed).

    Accepted forms:
      * a local path to an existing directory -> ``root`` = that dir, ``commit_sha`` =
        the git HEAD there (or the _NO_COMMIT sentinel when it is not a git checkout);
      * ``git-url@commit`` pinned at an immutable commit -> ``commit_sha`` = that commit,
        ``root`` = a deterministic clone path under ``workdir`` (the clone itself is a
        later layer's job; ``resolve_target`` only fixes the scan identity).

    A non-existent path, a non-directory, or an unpinned/unresolvable ref raises
    ``ValueError`` and returns NO partial context — the fail-closed polarity (Doc 23 §2).
    """
    if not target or not isinstance(target, str):
        raise ValueError("scan target must be a non-empty string")

    # 1) A local path wins if it exists on disk.
    if os.path.exists(target):
        if not os.path.isdir(target):
            raise ValueError(f"scan target is not a directory: {target!r}")
        root = os.path.abspath(target)
        commit_sha = _git_head(root)
        return ScanContext(
            scan_id=_scan_id(target, commit_sha), commit_sha=commit_sha, root=root
        )

    # 2) git-url@commit pinned at an immutable commit.
    m = _GIT_URL_RE.match(target)
    if m:
        commit_sha = m.group("commit").lower()
        # Deterministic clone location under workdir, materialized by a later layer.
        slug = hashlib.sha1(m.group("url").encode("utf-8")).hexdigest()[:16]
        root = os.path.join(os.path.abspath(workdir), f"clone-{slug}-{commit_sha}")
        return ScanContext(
            scan_id=_scan_id(target, commit_sha), commit_sha=commit_sha, root=root
        )

    # 3) Anything else fails closed — raise before any scan_id is computed or returned.
    raise ValueError(f"unresolvable scan target: {target!r}")


# ─────────────────────── L4 correlate — assemble one graph + the bridge ───────────────────────
# The canonical language -> Joern frontend id for drive_joern (`joern-parse --language …`).
# Only the wired frontends matter here; python is the narrow-spine target. drive_joern is a
# LIVE tool (neutralized in the gate), so this map is exercised only at acceptance; the
# canonical language string is what the adapter stamps onto CpgModule (INTERFACES I3).
_JOERN_FRONTEND_ID = {
    "python": "pythonsrc",
    "javascript": "jssrc",
    "typescript": "jssrc",
    "java": "javasrc",
    "go": "gosrc",
    "c": "c",
    "cpp": "c",
    "csharp": "csharpsrc",
    "kotlin": "kotlin",
    "ruby": "rubysrc",
}


@dataclass
class GraphHandle:
    """One correlated scan graph. ``nodes`` are ``{"label", "props"}`` fact dicts and
    ``edges`` are ``{"type", "from_label", "from_key", "to_label", "to_key", "props"}``
    dicts — the shape the L5 verdict reads (INTERFACES I5). It is a *view* over facts the
    collectors already emitted through ``framework.py``; the driver adds no fact by
    judgment, and the one edge it materializes here (the bridge) is schema-validated
    before it lands (normalize-before-write, I2)."""

    nodes: list = field(default_factory=list)
    edges: list = field(default_factory=list)


def _node_dict(n) -> dict:
    """Coerce a collector-emitted node — a ``framework.Node`` (real batch) OR a plain
    ``{"label", "props"}`` dict (already-normalized input) — to the graph's dict shape."""
    if hasattr(n, "label"):
        return {"label": n.label, "props": dict(n.props)}
    return {"label": n["label"], "props": dict(n.get("props", {}))}


def _edge_dict(e) -> dict:
    """Coerce a collector-emitted edge — a ``framework.Edge`` OR a plain dict — to the
    graph's dict shape, keyed on ``type`` (the verdict read's edge-type key)."""
    if hasattr(e, "rtype"):
        return {"type": e.rtype, "from_label": e.from_label, "from_key": e.from_key,
                "to_label": e.to_label, "to_key": e.to_key, "props": dict(e.props)}
    et = dict(e)
    et.setdefault("type", et.pop("rtype", None) if "rtype" in et else et.get("type"))
    return et


def _module_id(props: dict):
    """The importable-module identity of a CpgModule fact: its schema node_key
    ``import_name`` (real adapter output), tolerating the plain ``name`` alias used by
    already-normalized inputs."""
    return props.get("import_name") or props.get("name")


def correlate(nodes, edges) -> GraphHandle:
    """Wire per-collector output into ONE graph and materialize the flagship bridge
    ``(:Dependency)-[:EXPORTS_MODULE]->(:CpgModule)`` (Doc 3 §3 — it must exist BEFORE the
    reachability join, else the gold case returns zero rows).

    The bridge is drawn ONLY where a Dependency actually declares a module that a CpgModule
    present in this scan provides — it is never fabricated. Without the dependency fact
    (nothing to bridge FROM) no edge appears (the SILENT polarity). Any EXPORTS_MODULE the
    dependency_collector already emitted is carried forward and never duplicated. The one
    edge the driver authors is validated through ``framework.py`` first, so a shape the
    schema forbids never lands (I2)."""
    gh = GraphHandle(nodes=[_node_dict(n) for n in (nodes or [])],
                     edges=[_edge_dict(e) for e in (edges or [])])

    modules_present = {_module_id(n["props"]) for n in gh.nodes if n["label"] == "CpgModule"}
    modules_present.discard(None)

    # Bridges the collectors already drew — dedup so re-materialization can't double them.
    already = {
        (e.get("from_key", {}).get("purl") or e.get("from_key", {}).get("name"),
         (e.get("to_key", {}) or {}).get("import_name"))
        for e in gh.edges if e.get("type") == "EXPORTS_MODULE"
    }

    for n in gh.nodes:
        if n["label"] != "Dependency":
            continue
        p = n["props"]
        module = p.get("module")
        if not module or module not in modules_present:
            continue                         # nothing to bridge to — honest absence
        dep_id = p.get("purl") or p.get("name")
        if (dep_id, module) in already:
            continue
        scan_id = p.get("scan_id")
        # Heuristic name-equality match (the driver lacks the package metadata that would
        # make it 'declared', Doc 2 §2.5) -> the honest cap is 'inferred'. Validated before
        # it lands: an EXPORTS_MODULE the schema forbids raises here, never becomes a fact.
        props = {"provenance": "inferred", "scan_id": scan_id}
        framework.validate_edge("EXPORTS_MODULE", "Dependency", "CpgModule", props)
        gh.edges.append({
            "type": "EXPORTS_MODULE",
            "from_label": "Dependency", "from_key": {"scan_id": scan_id, "purl": dep_id},
            "to_label": "CpgModule", "to_key": {"scan_id": scan_id, "import_name": module},
            "props": props,
        })
        already.add((dep_id, module))

    return gh


def _resolve_sbom(ctx: ScanContext, args: dict):
    """The SBOM the dependency_collector parses. When no explicit ``sbom_path`` is supplied,
    generate one with syft (the documented raw-tool run on ``ctx.root``) so real repos get
    :Dependency facts AND an osv-scanner input; fail-silent -> conventional in-tree path (honest
    absence). One SBOM feeds both the dependency collector and the OSV canon refresh."""
    if args.get("sbom_path"):
        return args["sbom_path"]
    import sbom_generate
    return sbom_generate.generate_sbom(ctx.root) or os.path.join(ctx.root, "sbom.json")


def _run_task(task: dict, ctx: ScanContext) -> dict:
    """Run ONE dispatch task by invoking its named REAL collector under ``ctx``'s scan_id
    (Seam A). Returns the collector's framework batch. An unknown collector yields no
    facts (honest absence) — the driver never fabricates a pipeline of its own."""
    collector = task.get("collector")
    sid = task.get("service_id")
    args = task.get("args") or {}

    if collector == "joern_adapter":
        language = (args.get("languages") or ["python"])[0]
        frontend = _JOERN_FRONTEND_ID.get(language, "pythonsrc")
        root_path = args.get("root_path") or ctx.root
        try:
            export = drive_joern(root_path, language=frontend, workdir=ctx.root)
        except RuntimeError:
            # A WIRED frontend can still CRASH at parse/export time on a legitimate repo — e.g.
            # `gosrc2cpg` raising `java.util.NoSuchElementException: None.get`, surfaced by a live
            # acceptance scan (robustness slug runtimeerror-joern-parse-failed-rc-1-par-aa0c1e4c).
            # That is a RUNTIME frontend failure the static router cannot foresee (the language IS
            # wired). Letting `drive_joern`'s RuntimeError propagate aborts the WHOLE scan, so one
            # unparseable service kills every OTHER service's facts. Instead degrade THAT service to
            # a labeled Observation — the same INV-OBS-NOPROVEN escape hatch already used for
            # frontend-LESS services (`degrade_observations`): the runtime analog of "a frontend that
            # cannot parse it". Honest (never silent, never a phantom CpgMethod, always inferred),
            # generic (any language / any frontend crash), no per-repo literal or branch.
            return _ParseFailedCollector(ctx.scan_id, ctx.commit_sha, sid).collect(
                {"root_path": root_path, "name": sid, "primary_language": language,
                 "frontend": frontend})
        adapter = JoernCpgAdapter(ctx.scan_id, ctx.commit_sha, sid, language=language)
        return adapter.normalize(export, args.get("entry_funcs") or [])

    if collector == "dependency_collector":
        dep = DependencyCollector(ctx.scan_id, ctx.commit_sha, sid)
        return dep.collect(_resolve_sbom(ctx, args))

    return {"nodes": [], "edges": []}


def collect_and_correlate(plan, ctx: ScanContext) -> GraphHandle:
    """Run a ``DispatchPlan`` by invoking the EXISTING collectors under ONE ``scan_id``,
    then correlate their output into one graph (Seam A, Doc 23 §5.4).

    Every fact in the returned graph comes FROM a real collector (joern_adapter,
    dependency_collector, …) crossing ``framework.py`` — the front door orchestrates the
    built data plane, it does NOT reimplement a shadow pipeline. A collector runs ONLY when
    the plan names it (no off-plan collection, no phantom facts): a plan with no joern task
    yields no CPG nodes."""
    nodes: list = []
    edges: list = []
    for task in plan or []:
        batch = _run_task(task, ctx)
        nodes.extend(batch.get("nodes", []) or [])
        edges.extend(batch.get("edges", []) or [])
    return correlate(nodes, edges)


# ─────────────────────── graceful degradation — frontend-less services ────────────────────────
# A service whose language has NO wired Joern CPG frontend cannot be mapped to CpgMethod facts.
# The fail-safe contract (Doc 21 L3 / INV-OBS-NOPROVEN): never DROP such a service silently and
# never fabricate a phantom CpgMethod for it — record a labeled Observation (the typed
# low-fidelity escape hatch) so the scan graph honestly carries "a service was here we could not
# deep-scan". An Observation is never 'proven' (framework.py rejects that); the honest cap is
# 'inferred'. This is the exact COMPLEMENT of the router's dispatch decision: the router emits a
# joern_adapter task iff primary_language is a wired frontend, so degrade fires iff it is not —
# the two share one source of truth (router._JOERN_FRONTENDS) so wiring a new frontend both starts
# dispatch and stops degradation for that language together.


class _DegradeCollector(framework.Collector):
    """Emit the labeled Observation for one frontend-less service THROUGH ``framework.py``
    (normalize-before-write, I2): a proven Observation is rejected (INV-OBS-NOPROVEN), so this
    degrade marker can only ever land as inferred|declared|human, never proven. The driver
    records that a service could not be deep-scanned — it authors no CpgMethod and decides no
    verdict about it (the Wall, CLAUDE.md §0)."""

    def collect(self, service: dict) -> dict:
        root = service.get("root_path") or ""
        name = service.get("name") or root
        lang = service.get("primary_language")
        # Deterministic identity (Doc 2 §5.3 helper): same service in the same scan -> same uid,
        # so a re-scan MERGEs the degrade marker instead of duplicating it.
        uid = framework.synthesize_uid(self.scan_id, "degraded_service", root, 0, 0, str(name))
        self.emit_node("Observation", {
            "uid": uid,
            "kind": "unsupported_language",
            "provenance": "inferred",
            "summary": (f"service {name!r} (language {lang or 'undetermined'!r}) has no wired CPG "
                        f"frontend; recorded as a degraded Observation, no CpgMethod emitted"),
            "file_path": root,
        })
        return self.batch()


class _ParseFailedCollector(framework.Collector):
    """Runtime analog of ``_DegradeCollector``: a WIRED frontend that CRASHED at parse/export time
    (``drive_joern`` RuntimeError, e.g. a `gosrc2cpg` NoSuchElementException) is degraded to a
    labeled Observation instead of aborting the whole scan. Same INV-OBS-NOPROVEN escape hatch —
    the marker crosses ``framework.py`` so it can only land inferred|declared|human, never proven,
    and no CpgMethod is fabricated for the service the frontend could not parse (the Wall, §0)."""

    def collect(self, service: dict) -> dict:
        root = service.get("root_path") or ""
        name = service.get("name") or root
        lang = service.get("primary_language")
        frontend = service.get("frontend")
        # Deterministic identity over STABLE fields only (no run-varying tmp path / stderr text), so
        # a re-scan MERGEs this marker instead of duplicating it (Doc 2 §5.3), mirroring _DegradeCollector.
        uid = framework.synthesize_uid(self.scan_id, "frontend_parse_failed", root, 0, 0, str(name))
        self.emit_node("Observation", {
            "uid": uid,
            "kind": "frontend_parse_failed",
            "provenance": "inferred",
            "summary": (f"service {name!r} (language {lang or 'undetermined'!r}, frontend "
                        f"{frontend or 'undetermined'!r}) could not be parsed by its CPG frontend "
                        f"(frontend crashed); recorded as a degraded Observation, no CpgMethod emitted"),
            "file_path": root,
        })
        return self.batch()


def degrade_observations(inv, commit_sha: str = _NO_COMMIT) -> list:
    """Degrade every frontend-less service in the L0 inventory to a labeled Observation.

    A service whose ``primary_language`` has no wired Joern frontend (or is undetermined) cannot
    yield a CPG, so it is RECORDED as an Observation rather than dropped or forced through a
    frontend that cannot parse it — never a phantom CpgMethod, never silence (Doc 21 L3,
    INV-OBS-NOPROVEN). A SUPPORTED-language service produces NO degrade Observation (the router
    dispatches a real frontend for it), so degradation fires only where mapping genuinely fails.

    Returns the emitted nodes as ``{"label", "props"}`` dicts (the graph-view shape); every one
    crossed ``framework.py``, so a proven degrade is structurally impossible. ``commit_sha``
    defaults to the local sentinel because the L0 inventory carries no commit; the live scan
    threads the resolved ``ctx.commit_sha``."""
    # Lazy import mirrors scan()'s idiom (keep the package import graph acyclic); router owns the
    # authoritative wired-frontend set, so degrade stays the exact complement of dispatch.
    from dispatch.router import _JOERN_FRONTENDS

    obs: list = []
    for svc in getattr(inv, "services", None) or []:
        if svc.get("primary_language") in _JOERN_FRONTENDS:
            continue  # supported language: a CPG frontend scans it, nothing to degrade
        sid = svc.get("name") or svc.get("service_id")
        batch = _DegradeCollector(inv.scan_id, commit_sha, sid).collect(svc)
        obs.extend(_node_dict(n) for n in batch.get("nodes", []) or [])
    return obs


# ─────────────────────── L5 verdicts — run the registry over the scan graph (Seam A) ──────────
# The composition guarantee (Doc 23 §5.4): an EXISTING, approved verdict FIRES when driven by
# the front door over the graph the scan PRODUCED — not only when hand-fed by its own unit gate.
# `run_verdicts` iterates the verdict hub (`registry.REGISTRY`) and, for each finding_type the
# driver can compose from a plain scan graph, READS the graph into that verdict's inputs and runs
# the verdict's OWN `decide()`. The Wall is intact: the reachability/danger DECISION lives in the
# verdict module; the driver only extracts facts from the graph and packages the verdict's output.


@dataclass(frozen=True)
class Finding:
    """One verdict result crossing the Wall outward — immutable data, one direction
    (CLAUDE.md §0). ``finding_type`` is the verdict hub's registry key (what the front door
    ran); ``verdict_query_version`` is the version-controlled id the verdict module stamps
    (schema ``Finding.verdict_query_version``). The driver authors NO field by judgment: every
    value here is the verdict module's own output. Persisting this as a schema ``Finding`` node
    is the `verdict_role` write over the composite (INTERFACES I5); ``run_verdicts`` computes it
    no-db and returns it — it never writes a fact."""

    finding_type: str
    verdict_query_version: str
    confidence: str
    provenance: str
    scan_id: str
    evidence: tuple = ()
    reasons: tuple = ()


def _e(edge, name, *aliases):
    """Read one field off a heterogeneous edge — a ``framework.Edge`` dataclass (attributes),
    a correlate() dict (``type``/``from_key``/``to_label``…), or the plain graph-view dict a
    verdict gate hands in (``type``/``from``/``to``). Tries ``name`` then any ``aliases``."""
    for n in (name, *aliases):
        if hasattr(edge, n):
            return getattr(edge, n)
    for n in (name, *aliases):
        if isinstance(edge, dict) and n in edge:
            return edge[n]
    return None


def _node_label_index(graph) -> dict:
    """Map each identity value present on a scan-graph node to its label, so an edge endpoint
    (which carries only a key, e.g. ``{"full_name": …}`` or ``{"uid": …}``) can be resolved to
    the label of the node it points at. Deterministic — first writer of a key wins."""
    idx: dict = {}
    for node in graph.nodes:
        props = node["props"]
        for key in ("uid", "full_name", "fingerprint", "import_name", "name"):
            val = props.get(key)
            if val is not None:
                idx.setdefault((key, val), node["label"])
    return idx


def _endpoint_label(endpoint, idx) -> str | None:
    """The label of the node an edge endpoint refers to, via the node index (or None)."""
    for key, val in (endpoint or {}).items():
        lbl = idx.get((key, val))
        if lbl is not None:
            return lbl
    return None


def _nodes_of(graph, label) -> list:
    """The props dicts of every scan-graph node with ``label`` (honest absence -> [])."""
    return [n["props"] for n in graph.nodes if n["label"] == label]


def _reach_edges(graph) -> list:
    """Normalize the scan graph's reachability edges into the canonical ``framework.Edge``
    triples the reachability read walks — ``ENTERS_AT`` (EntryPoint->CpgMethod) then the
    ``(CONTAINS_CALL->RESOLVES_TO)*`` hop chain (Doc 21 §7 / secret_reachable). A CONTAINS_CALL
    that already targets a ``CpgCall`` (the real joern_adapter shape) passes through as-is; a
    CONTAINS_CALL drawn directly method->method (a compact graph view) is expanded into the
    same CONTAINS_CALL->RESOLVES_TO pair through a synthetic bridge call, so reachability is
    preserved IDENTICALLY without inventing any product fact (nothing crosses framework.py; the
    bridge id is internal to this read). This is a normalize-before-read of an existing edge, not
    a new fact — the driver decides nothing."""
    idx = _node_label_index(graph)
    out: list = []
    synth = 0
    for edge in graph.edges:
        etype = _e(edge, "rtype", "type")
        efrom = _e(edge, "from_key", "from") or {}
        eto = _e(edge, "to_key", "to") or {}
        props = dict(_e(edge, "props") or {})
        if etype == "ENTERS_AT":
            out.append(framework.Edge("ENTERS_AT", "EntryPoint", dict(efrom),
                                      "CpgMethod", {"full_name": eto.get("full_name")}, props))
        elif etype == "RESOLVES_TO":
            out.append(framework.Edge("RESOLVES_TO", "CpgCall", {"uid": efrom.get("uid")},
                                      "CpgMethod", {"full_name": eto.get("full_name")}, props))
        elif etype == "CONTAINS_CALL":
            to_is_call = bool(eto.get("uid")) or _endpoint_label(eto, idx) == "CpgCall"
            if to_is_call:
                out.append(framework.Edge("CONTAINS_CALL", "CpgMethod",
                                          {"full_name": efrom.get("full_name")},
                                          "CpgCall", {"uid": eto.get("uid")}, props))
            else:
                bridge = f"__reach_bridge__|{efrom.get('full_name')}|{eto.get('full_name')}|{synth}"
                synth += 1
                out.append(framework.Edge("CONTAINS_CALL", "CpgMethod",
                                          {"full_name": efrom.get("full_name")},
                                          "CpgCall", {"uid": bridge}, dict(props)))
                out.append(framework.Edge("RESOLVES_TO", "CpgCall", {"uid": bridge},
                                          "CpgMethod", {"full_name": eto.get("full_name")}, dict(props)))
    return out


def _run_secret_reachable(scan_id, graph, reference=None):
    """Bind the scan graph to the EXISTING ``secret_reachable`` verdict's inputs and run ITS
    ``decide()`` — the verdict, not the driver, judges reachability. Inputs: the ``Secret``
    facts the collector recorded (each carrying ``method_full_name``) and the normalized
    reachability edges. An isolated secret (its method unreached) yields ``fired=False``.
    ``reference`` (the pinned canon) is unused here — only the flagship/x-service composite
    verdicts read it; the uniform binding signature keeps ``run_verdicts`` glue trivial."""
    return secret_reachable.decide(_reach_edges(graph), _nodes_of(graph, "Secret"))


# ── reachable_dangerous_sink binding: read the scan graph into the sink verdict's inputs ──
# The sink verdict (verdict/reachable_dangerous_sink) decides FIRE/SILENT from two inputs a
# scan graph already carries: the recorded call-site facts and the set of methods reachable
# from an exposed entry surface. The driver only EXTRACTS those from the graph the scan
# produced — it applies no danger judgement (the arg-sensitive catalog does) and no
# reachability decision in prose (the Cypher/decide does). The Wall is intact.

def _callee_fqn(code):
    """The dotted callee of a DIRECT call invocation, read generically from the recorded
    call-site ``code`` — ``mod.fn(args)`` -> ``mod.fn``. Returns None when ``code`` is not a
    direct call (an operator/field-access/bare reference has no ``ident(`` head), so those
    CpgCall rows are not offered to the sink catalog. NOT repo-specific: a plain call-syntax
    parse, the same signal the arg-sensitive catalog reads the ``Loader`` argument from."""
    m = re.match(r"^\s*([A-Za-z_][\w.]*)\s*\(", str(code or ""))
    return m.group(1) if m else None


def _enclosing_by_call(graph) -> dict:
    """call ``uid`` -> the full_name of the CpgMethod that CONTAINS_CALL it (first writer wins).
    The reverse of the ``CpgMethod -[:CONTAINS_CALL]-> CpgCall`` structural edge, so a recorded
    call can be attributed to its enclosing method for the reachability conjunction."""
    enclosing: dict = {}
    for e in graph.edges:
        if _e(e, "rtype", "type") != "CONTAINS_CALL":
            continue
        efrom = _e(e, "from_key", "from") or {}
        eto = _e(e, "to_key", "to") or {}
        enclosing.setdefault(eto.get("uid"), efrom.get("full_name"))
    return enclosing


def _fqn_candidates(code, method_full_name) -> frozenset:
    """The set of fully-qualified-name candidates a recorded call may match the sink catalog
    under (Java Tier-1 Unit 0). Two independent signals are offered TOGETHER so the catalog can
    match either — a strict superset of the historic regex-only single candidate:

      * the call-site regex callee ``_callee_fqn(code)`` — correct for Python (``yaml.load(...)``)
        and Java static-factory calls (``Cipher.getInstance(...)``);
      * the Joern-resolved ``method_full_name`` split at its first ':' (Joern appends a
        ``:signature`` suffix) — the ONLY correct signal for Java instance / chained calls whose
        regex callee is the receiver, not the sink (``Runtime.getRuntime().exec(cmd)`` -> the
        regex gives ``Runtime.getRuntime``; method_full_name gives ``java.lang.Runtime.exec``).

    Neither signal alone suffices: Python's method_full_name is a file-scope shape
    (``yaml.py:<module>.load`` -> ``yaml.py``, not a symbol), so preferring it would break the
    proven north-star gate; Java's regex callee is often the wrong method. Joern operator
    placeholders (``<operator>.*``) and the ``<unknownFullName>`` sentinel are not real symbols
    and are excluded. Pure string handling — no inference, no I/O (the Wall)."""
    cands: set = set()
    regex = _callee_fqn(code)
    if regex:
        cands.add(regex)
    mfn = str(method_full_name or "").strip()
    if mfn and not mfn.startswith("<operator>") and mfn != "<unknownFullName>":
        head = mfn.split(":", 1)[0].strip()
        if head and not head.startswith("<"):
            cands.add(head)
    return frozenset(cands)


def _sink_records(graph) -> list:
    """The recorded call-site facts, shaped as the sink catalog's ``call_record`` (Doc 23 §4):
    ``{fqn, fqns, enclosing_method, code, sibling_calls}``. EVERY CpgCall that yields at least one
    fqn candidate is offered — the catalog, not the driver, decides which are dangerous (an
    uncatalogued symbol is simply never dangerous), and the ARGUMENT (carried in ``code``) is what
    separates ``yaml.load(Loader=FullLoader)`` from ``yaml.load(Loader=SafeLoader)``.

    ``fqns`` is the multi-candidate match set (Unit 0); ``fqn`` stays the single call-site callee
    for evidence / the historic record shape. ``sibling_calls`` (Java Tier-1 Unit 2) is a bounded
    STRUCTURAL widening: the other candidate-bearing calls sharing this call's ``enclosing_method``
    (read straight off the existing ``CONTAINS_CALL`` edge — NOT dataflow, no new schema). A
    config-vs-sink predicate whose safety fact lives in a sibling call (XXE hardening
    ``setFeature`` on the factory) needs them; single-argument predicates ignore the field. The
    driver judges nothing here."""
    enclosing = _enclosing_by_call(graph)
    raw: list = []
    for c in _nodes_of(graph, "CpgCall"):
        code = c.get("code")
        fqns = _fqn_candidates(code, c.get("method_full_name"))
        if not fqns:
            continue
        raw.append({
            "uid": c.get("uid"),
            "fqn": _callee_fqn(code) or sorted(fqns)[0],
            "fqns": fqns,
            "enclosing_method": enclosing.get(c.get("uid")),
            "code": code,
        })

    by_method: dict = {}                                   # enclosing_method -> [raw record]
    for r in raw:
        if r["enclosing_method"] is not None:
            by_method.setdefault(r["enclosing_method"], []).append(r)

    records: list = []
    for r in raw:
        method = r["enclosing_method"]
        siblings = tuple({"fqns": s["fqns"], "code": s["code"]}
                         for s in by_method.get(method, ())
                         if s["uid"] != r["uid"]) if method is not None else ()
        records.append({
            "fqn": r["fqn"], "fqns": r["fqns"], "enclosing_method": method,
            "code": r["code"], "sibling_calls": siblings,
        })
    return records


def _reachable_methods(graph) -> set:
    """The set of CpgMethod full_names reachable from an exposed entry surface — the same
    reachability spine the COMPOSITE_READ walks (ENTERS_AT then ``(CONTAINS_CALL->RESOLVES_TO)*``),
    computed deterministically no-db.

    Entry surface: the exposed ``EntryPoint`` methods declared by route detection if any exist;
    otherwise the call-graph ROOTS — first-party (non-external) methods that nothing in this scan
    resolves a call to. The roots fallback is the standard static-analysis entry surface when no
    route was detected (e.g. a single captured module); fail-open on reachability is the safe
    direction for a security verdict (a missed reachable sink is the false negative the verdict
    layer exists to prevent). It is repo-agnostic — no symbol or path is special-cased."""
    method_calls: dict = {}          # method full_name -> {call uid}
    call_callees: dict = {}          # call uid -> {callee method full_name}
    enters: set = set()              # methods an EntryPoint ENTERS_AT
    for e in graph.edges:
        et = _e(e, "rtype", "type")
        efrom = _e(e, "from_key", "from") or {}
        eto = _e(e, "to_key", "to") or {}
        if et == "CONTAINS_CALL":
            method_calls.setdefault(efrom.get("full_name"), set()).add(eto.get("uid"))
        elif et == "RESOLVES_TO":
            call_callees.setdefault(efrom.get("uid"), set()).add(eto.get("full_name"))
        elif et == "ENTERS_AT":
            enters.add(eto.get("full_name"))

    exposed = {m.get("method_full_name") for m in _nodes_of(graph, "EntryPoint")
               if m.get("exposure") == "exposed" and m.get("method_full_name")}
    entries = {m for m in (exposed | enters) if m}
    if not entries:
        first_party = {m.get("full_name") for m in _nodes_of(graph, "CpgMethod")
                       if m.get("full_name") and not m.get("is_external")}
        called = set().union(*call_callees.values()) if call_callees else set()
        entries = {m for m in first_party if m not in called}

    reachable: set = set()
    frontier = [m for m in entries if m]
    while frontier:
        m = frontier.pop()
        if m in reachable:
            continue
        reachable.add(m)
        for cuid in method_calls.get(m, ()):
            for callee in call_callees.get(cuid, ()):
                if callee and callee not in reachable:
                    frontier.append(callee)
    return reachable


def _run_reachable_dangerous_sink(scan_id, graph, reference=None):
    """Bind the scan graph to the ``reachable_dangerous_sink`` verdict's inputs and run ITS
    ``decide()`` — the verdict conjoins the arg-sensitive danger predicate with reachability.
    The driver supplies the recorded call facts and the reachable-method set it read off the
    graph; it decides no verdict (the Wall). A dangerous sink whose enclosing method is
    unreachable, or a symbol-equal-but-safe call (SafeLoader), stays SILENT. ``reference`` is
    unused (this verdict reads only sentry-system facts)."""
    return reachable_dangerous_sink.decide(_sink_records(graph), _reachable_methods(graph))


# ── reachable_tainted_sink binding (Tier-2): read the FLOWS_TO taint spine off the scan graph ──
# The taint verdict (verdict/reachable_tainted_sink) decides FIRE/SILENT from four inputs the scan
# graph already carries: the FLOWS_TO edges (the CALL->CALL collapse of the DDG the adapter wrote),
# the source/sink call uids the taint catalog judges, and the reachable-method set. The driver only
# EXTRACTS — the danger judgement is the catalog's, the flow is the adapter's fact, reachability is
# the shared spine. The Wall holds: nothing here decides a verdict.

def _flow_records(graph) -> list:
    """The FLOWS_TO taint edges as ``{src, dst, arg_index}`` over CpgCall uids (honest [] if none)."""
    out: list = []
    for e in graph.edges:
        if _e(e, "rtype", "type") != "FLOWS_TO":
            continue
        efrom = _e(e, "from_key", "from") or {}
        eto = _e(e, "to_key", "to") or {}
        props = _e(e, "props") or {}
        out.append({"src": efrom.get("uid"), "dst": eto.get("uid"),
                    "arg_index": props.get("arg_index")})
    return out


def _taint_call_records(graph) -> list:
    """Every CpgCall shaped for the taint catalog: ``{uid, fqn, fqns, enclosing_method}``. The
    catalog (not the driver) decides which are sources/sinks; an uncatalogued call is simply
    neither. Keeps ``uid`` so a call can be matched to its FLOWS_TO endpoints."""
    enclosing = _enclosing_by_call(graph)
    recs: list = []
    for c in _nodes_of(graph, "CpgCall"):
        code = c.get("code")
        fqns = _fqn_candidates(code, c.get("method_full_name"))
        if not fqns:
            continue
        recs.append({"uid": c.get("uid"), "fqns": fqns,
                     "fqn": _callee_fqn(code) or sorted(fqns)[0],
                     "enclosing_method": enclosing.get(c.get("uid"))})
    return recs


def _taint_source_records(graph) -> set:
    """The set of CpgCall uids that are taint SOURCES. Two origins, both read straight off the scan
    graph (the driver judges nothing — the Wall):

      * a call the taint catalog judges attacker-controlled (getParameter / Map.get / …); and
      * a call marked by a param-source SELF-FLOW — a FLOWS_TO whose ``src == dst``. That is the
        adapter's schema-safe encoding (spec 2026-07-07 §5) of "this call's dangerous argument is
        reached by an annotated handler parameter (@RequestParam …)": the source is a *parameter*,
        not a call, and FLOWS_TO is CpgCall->CpgCall (schema-locked), so the taint is anchored on
        the sink CALL as a self-flow. Treating that call as a source lets the EXISTING
        reachable_tainted_sink verdict fire unchanged (its ``_source_reaches_arg`` walks the
        self-loop into the dangerous arg). The ordinary CALL->CALL collapse never self-loops
        (``rc != s`` is enforced), so ``src == dst`` is an unambiguous param-source marker."""
    catalogued = {r["uid"] for r in _taint_call_records(graph) if taint_catalog.is_source(r)}
    param_sourced = {f["src"] for f in _flow_records(graph)
                     if f["src"] is not None and f["src"] == f["dst"]}
    return catalogued | param_sourced


def _taint_sink_records(graph) -> list:
    """The catalogued taint sinks: ``{uid, fqn, enclosing_method, dangerous_arg}`` per CpgCall the
    catalog recognizes as a sink (with the dangerous argument index the taint must reach)."""
    out: list = []
    for r in _taint_call_records(graph):
        spec = taint_catalog.sink_spec(r)
        if spec is not None:
            out.append({"uid": r["uid"], "fqn": r["fqn"],
                        "enclosing_method": r["enclosing_method"],
                        "dangerous_arg": spec.dangerous_arg})
    return out


def _run_reachable_tainted_sink(scan_id, graph, reference=None):
    """Bind the scan graph to the ``reachable_tainted_sink`` verdict's inputs and run ITS
    ``decide()``. FIRES iff a catalogued source flows (FLOWS_TO*) into a catalogued sink's
    dangerous argument AND the sink's method is reachable; a parameterized query (taint into the
    safe bound-params arg) or an unreachable sink stays SILENT. The driver decides nothing.
    ``reference`` is unused (this verdict reads only sentry-system facts)."""
    return reachable_tainted_sink.decide(
        _flow_records(graph), _taint_source_records(graph),
        _taint_sink_records(graph), _reachable_methods(graph))


# ── reachable_vulnerable_dependency binding (THE FLAGSHIP): join the repo's Dependency facts
#    against the pinned reference canon, gated by reachability ──────────────────────────────────
# The flagship verdict (verdict/reachable_vulnerable_dependency) decides FIRE/SILENT from the
# composite conjunction REACHABLE ∧ VULNERABLE (CLAUDE.md §0/§3). Its ``decide()`` is already
# gate-proven (G-VERDICT-STRICT-PROVISIONAL, P5 G-GRAPH-REACH); this binding only READS the scan
# graph + an injected reference dict into the composite-read ``row`` shape and runs THAT decide()
# UNCHANGED — the driver decides no verdict. The discriminator is VERSION (a reachable dependency
# whose version is known-vulnerable fires; a patched version, or the same dependency unused, stays
# SILENT), not a per-function catalog — so it works for ANY library, no per-vuln track.
#
# ``reference`` is the pinned canon (in production a read of ``sentry-reference``; in the no-DB
# gate an injected fixture): ``{"snapshot_id", "cpe_matches_by_purl": {versionless_purl: [cpe...]}}``,
# mirroring the composite-read ``cpe_matches`` records ``decide()`` consumes. FAIL-SILENT when
# ``reference`` is absent (``None``) — so the live ``driver.scan`` (which reads only sentry-system
# today) and every no-DB scan/gate are UNAFFECTED: the flagship simply does not run without a canon.

def _bridged_dependencies(graph) -> list:
    """(dep_props, module_import_name, bridge_prov) for each ``Dependency`` the scan graph bridges
    to an in-code ``CpgModule`` via ``EXPORTS_MODULE``. The bridge (built by dependency_collector +
    correlate, CLAUDE.md §3) is what ties a package to the module its code lives in — without it the
    flagship join has no reach target (the deliberate zero-rows SILENT). Read straight off the edge;
    the driver judges nothing."""
    deps = {n["props"].get("purl"): n["props"] for n in graph.nodes if n["label"] == "Dependency"}
    out: list = []
    for e in graph.edges:
        if _e(e, "rtype", "type") != "EXPORTS_MODULE":
            continue
        frm = _e(e, "from_key", "from") or {}
        to = _e(e, "to_key", "to") or {}
        dep = deps.get(frm.get("purl"))
        if dep is not None and to.get("import_name"):
            out.append((dep, to.get("import_name"), (_e(e, "props") or {}).get("provenance")))
    return out


def _module_of(method_full_name: str) -> str:
    """The module a (possibly external) method's full_name belongs to, by the flagship's own
    convention (``reachable_vulnerable_dependency.evaluate``: ``sink_fqn.split('.')[0]``). For the
    Joern Python external shape ``yaml.py:<module>.load`` this yields ``yaml`` — exactly the
    ``import_name`` the EXPORTS_MODULE bridge targets. Pure string handling, no inference."""
    return str(method_full_name or "").split(".")[0]


def _reach_paths_to(graph, sink_fqn: str) -> list:
    """The reaching paths from an entry to ``sink_fqn``, each as the list of edge provenances along
    it — the composite-read ``reach_paths`` shape ``decide()`` reads (``[r.provenance | rp]``).
    Walks the SAME normalized spine as ``_reachable_methods`` (ENTERS_AT then the
    ``(CONTAINS_CALL->RESOLVES_TO)*`` hops) over ``_reach_edges``, simple-path DFS so it terminates
    on cyclic call graphs. Entry surface: exposed ``ENTERS_AT`` targets if any, else the call-graph
    roots (the standard fallback, identical to ``_reachable_methods``)."""
    contains: dict = {}          # method full_name -> [(call_uid, prov)]
    resolves: dict = {}          # call_uid -> (callee_full_name, prov)
    enters: list = []            # [(method_full_name, prov)]
    for e in _reach_edges(graph):
        if e.rtype == "ENTERS_AT":
            enters.append((e.to_key["full_name"], e.props.get("provenance")))
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append((e.to_key["uid"], e.props.get("provenance")))
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = (e.to_key["full_name"], e.props.get("provenance"))

    if enters:
        starts = [(m, [p]) for m, p in enters]
    else:
        called = {callee for callee, _ in resolves.values()}
        first_party = {n["props"].get("full_name") for n in graph.nodes
                       if n["label"] == "CpgMethod" and n["props"].get("full_name")
                       and not n["props"].get("is_external")}
        starts = [(m, []) for m in first_party if m and m not in called]

    found: list = []

    def dfs(method, provs, on_path):
        if method == sink_fqn:
            found.append(list(provs))
            return
        if method in on_path:
            return
        on_path = on_path | {method}
        for call_uid, cprov in contains.get(method, []):
            if call_uid in resolves:
                callee, rprov = resolves[call_uid]
                dfs(callee, provs + [cprov, rprov], on_path)

    for m, p in starts:
        dfs(m, p, frozenset())
    return found


def _reference_cpe_matches(reference: dict, purl: str) -> list:
    """The pinned canon's ``cpe_matches`` for a dependency, keyed by its VERSIONLESS purl
    (``pkg:pypi/pyyaml`` for ``pkg:pypi/pyyaml@5.3.1``). The version match itself is
    ``decide()``'s job (``_match_cpe``), not this lookup's — this only routes the canon rows."""
    eco, name, _ = purl_match.parse_purl(purl or "")
    versionless = f"pkg:{eco}/{name}" if eco and name else str(purl or "").split("@")[0]
    return (reference.get("cpe_matches_by_purl") or {}).get(versionless, [])


def _run_reachable_vulnerable_dependency(scan_id, graph, reference=None):
    """Bind the scan graph + the pinned reference canon to the FLAGSHIP verdict's composite-read
    ``row`` and run ITS ``decide()`` UNCHANGED. FIRES iff a bridged dependency whose version is
    known-vulnerable in the canon has REACHED code (an external method of its module is reachable);
    a patched version, an unused dependency, or an absent bridge stays SILENT. FAIL-SILENT (returns
    ``None``) when no canon is injected — the live scan / no-DB gates are unaffected. The driver
    decides no verdict: FIRE/SILENT is entirely ``reachable_vulnerable_dependency.decide()``'s
    output over the row this binding assembles (the Wall, CLAUDE.md §0)."""
    if not reference:
        return None
    snapshot_id = reference.get("snapshot_id")
    reachable = _reachable_methods(graph)
    # reached external methods grouped by their module (the flagship's split('.')[0] convention),
    # excluding operator placeholders / synthetic sentinels that are not real symbols.
    ext_by_module: dict = {}
    for n in graph.nodes:
        props = n["props"]
        if n["label"] != "CpgMethod" or not props.get("is_external"):
            continue
        fqn = props.get("full_name") or ""
        if not fqn or fqn.startswith("<"):
            continue
        if fqn in reachable:
            ext_by_module.setdefault(_module_of(fqn), []).append(fqn)

    for dep, module, bridge_prov in _bridged_dependencies(graph):
        # sink_fqn = a REACHED external method in the vulnerable dependency's bridged module
        # (auto-derived; the whole vulnerable VERSION is affected, not a specific function). None
        # reached -> the dependency's code is unused -> this dep contributes no row (SILENT).
        sinks = sorted(ext_by_module.get(module, []))
        if not sinks:
            continue
        sink_fqn = sinks[0]
        row = {
            "purl": dep.get("purl"), "dep_name": dep.get("name"), "dep_version": dep.get("version"),
            "scope": dep.get("scope"), "commit_sha": dep.get("commit_sha"),
            "module": module, "bridge_prov": bridge_prov,
            "reach_paths": _reach_paths_to(graph, sink_fqn),
            "cpe_matches": _reference_cpe_matches(reference, dep.get("purl") or ""),
        }
        result = reachable_vulnerable_dependency.decide(
            row, scan_id, sink_fqn, snapshot_id, form="provisional")
        if result.fired:
            return result           # first fired dependency wins (one Finding per finding_type)
    return None


# ── xservice_reachable_vulnerable_dependency binding (THE FLAGSHIP'S CROSS-SERVICE TWIN): the same
#    join, but the reaching path must CROSS a service boundary ─────────────────────────────────────
# The x-service verdict (verdict/xservice_reachable_vulnerable_dependency) is the flagship's twin:
# FIRES iff the vulnerable sink is reachable from an exposed EntryPoint via a path that crosses at
# least one service boundary (the inferred CpgCall-CALLS_ENDPOINT->Endpoint-ROUTES_TO->handler hop the
# correlator drew) AND the dependency is vulnerable in the pinned snapshot. Its cross-service
# reachability walk + weakest-edge cap are already gate-proven (G-GRAPH-XSERVICE-REACH); this binding
# only READS the scan graph's edges + the SAME reference-join ``vulnerable`` boolean the flagship
# computes into that decide() UNCHANGED — the driver decides no verdict (the Wall). ``vulnerable``
# is passed in as a computed boolean precisely so this unit does not re-derive the CPE/purl match it
# does not own (verdict docstring). FAIL-SILENT without a canon, exactly like the flagship.

def _xservice_edges(graph) -> list:
    """The scan graph's edges as ``framework.Edge`` objects — the shape the x-service verdict's
    ``_index_edges`` walks (attribute access ``e.rtype``/``e.from_key``/``e.to_key``/``e.props``).
    ``correlate`` stores edges as dicts keyed on ``type``; this is a pure shape-coercion of the
    SAME facts (INTERFACES I2/I4), no new edge and no judgement."""
    out: list = []
    for e in graph.edges:
        out.append(framework.Edge(
            _e(e, "rtype", "type"), e.get("from_label"), _e(e, "from_key", "from") or {},
            e.get("to_label"), _e(e, "to_key", "to") or {}, _e(e, "props") or {}))
    return out


def _run_xservice_reachable_vulnerable_dependency(scan_id, graph, reference=None):
    """Bind the scan graph + the pinned reference canon to the CROSS-SERVICE flagship verdict and
    run ITS ``decide()`` UNCHANGED. FIRES iff a bridged, known-vulnerable dependency's sink is
    reachable from an exposed EntryPoint ACROSS a service boundary; a same-service-only path, an
    unreachable sink, or a patched version stays SILENT. Reuses the flagship's reference join
    (``_match_cpe``) to compute the ``vulnerable`` boolean the x-service decide() consumes — it does
    NOT re-derive the CPE match. FAIL-SILENT (``None``) without a canon. The driver decides no
    verdict (the Wall): FIRE/SILENT is entirely the x-service decide()'s output over the edges."""
    if not reference:
        return None
    edges = _xservice_edges(graph)
    # external sink candidates grouped by module (NOT pre-filtered by same-service reachability —
    # the cross-service reach is decide()'s job, which _reachable_methods does not cross).
    ext_by_module: dict = {}
    for n in graph.nodes:
        props = n["props"]
        if n["label"] != "CpgMethod" or not props.get("is_external"):
            continue
        fqn = props.get("full_name") or ""
        if fqn and not fqn.startswith("<"):
            ext_by_module.setdefault(_module_of(fqn), []).append(fqn)

    for dep, module, _bridge_prov in _bridged_dependencies(graph):
        eco, name, ver = purl_match.parse_purl(dep.get("purl") or "")
        cpe_matches = _reference_cpe_matches(reference, dep.get("purl") or "")
        matched = reachable_vulnerable_dependency._match_cpe(
            dep.get("name") or name, dep.get("version") or ver, cpe_matches)
        vulnerable = matched is not None and dep.get("scope") != "optional"
        for sink_fqn in sorted(set(ext_by_module.get(module, []))):
            result = xservice_rvd.decide(
                edges, module, sink_fqn.rsplit(".", 1)[-1], vulnerable=vulnerable)
            if result.fired:
                return result
    return None


# ── dangerous_config binding: read the ConfigItem facts + the reachable config surface ──
# The config verdict (verdict/dangerous_config) decides FIRE/SILENT from two inputs the scan graph
# already carries: the recorded ``ConfigItem`` FACTS and the set of config resources on a reachable
# surface. The driver only EXTRACTS those — it applies no danger judgement (the verdict's own
# deterministic DANGER POLICY does) and makes no reachability decision in prose. Reachability of a
# config resource uses the FILE/SERVICE model (owner decision 2026-07-07, plan gap2a): a resource is
# reachable iff its file is FILE_IN_SERVICE a Service that EXPOSES_ENDPOINT an ``exposed`` Endpoint.
# The Wall holds: nothing here decides a verdict.

def _reachable_resource_paths(graph) -> set:
    """The set of ``ConfigItem.resource_path`` values on a reachable surface, by the file/service
    walk: an ``exposed`` Endpoint <-EXPOSES_ENDPOINT- a Service <-FILE_IN_SERVICE- a file, matched to
    a config's file component. ``resource_path`` is written by the collector as ``{file}#{key}``
    (``secret_config``), so the file is its head split on '#'. Edge-driven and repo-agnostic — no
    path is special-cased; a config whose file is in no exposed service is simply not reachable."""
    exposed_endpoints = {ep.get("uid") for ep in _nodes_of(graph, "Endpoint")
                         if ep.get("exposure") == "exposed" and ep.get("uid")}
    exposed_services: set = set()
    files_by_service: dict = {}                       # service_id -> {file_path}
    for e in graph.edges:
        et = _e(e, "rtype", "type")
        efrom = _e(e, "from_key", "from") or {}
        eto = _e(e, "to_key", "to") or {}
        if et == "EXPOSES_ENDPOINT" and eto.get("uid") in exposed_endpoints:
            if efrom.get("service_id"):
                exposed_services.add(efrom.get("service_id"))
        elif et == "FILE_IN_SERVICE":
            svc, fp = eto.get("service_id"), efrom.get("file_path")
            if svc and fp:
                files_by_service.setdefault(svc, set()).add(fp)
    reachable_files: set = set()
    for svc in exposed_services:
        reachable_files |= files_by_service.get(svc, set())
    return {ci.get("resource_path") for ci in _nodes_of(graph, "ConfigItem")
            if ci.get("resource_path") is not None
            and str(ci["resource_path"]).split("#", 1)[0] in reachable_files}


def _run_dangerous_config(scan_id, graph, reference=None):
    """Bind the scan graph to the ``dangerous_config`` verdict's inputs and run ITS ``decide()``.
    The verdict's deterministic DANGER POLICY judges the value; the driver only supplies the recorded
    ``ConfigItem`` facts and the reachable-resource set it read off the graph (the file/service walk).
    A safe value (``debug=False``), or a dangerous value whose file is in no exposed service, stays
    SILENT. The driver decides no verdict (the Wall)."""
    return dangerous_config.decide(_nodes_of(graph, "ConfigItem"), _reachable_resource_paths(graph))


# The driver-local BINDING table: finding_type -> how to READ the scan graph (+ the pinned
# reference canon) into that verdict's inputs and run its own decide(). It is the ONLY place
# per-verdict graph-extraction lives (the dispatch layer's glue); the verdict modules stay
# untouched (they are certified by their own gates). Every binding takes the uniform
# ``(scan_id, graph, reference)`` signature; the three sentry-system-only verdicts ignore
# ``reference`` and the flagship + its cross-service twin read it (FAIL-SILENT when the canon is
# absent; the x-service twin also stays SILENT unless the scan graph carries a boundary-crossing
# CALLS_ENDPOINT edge). ``dangerous_config`` ignores ``reference`` too (its danger policy +
# file/service reachability read the scan graph only). A finding_type absent here would be
# reported as unbound, never silently pretended-run.
_VERDICT_BINDINGS = {
    "secret_reachable": _run_secret_reachable,
    "reachable_dangerous_sink": _run_reachable_dangerous_sink,
    "reachable_tainted_sink": _run_reachable_tainted_sink,
    "reachable_vulnerable_dependency": _run_reachable_vulnerable_dependency,
    "xservice_reachable_vulnerable_dependency": _run_xservice_reachable_vulnerable_dependency,
    "dangerous_config": _run_dangerous_config,
}


def run_verdicts(scan_id: str, graph, reference: dict | None = None) -> list:
    """Run the verdict hub over ONE scan graph and return the Findings it produced (Seam A).

    Iterates ``registry.REGISTRY`` (never a hard-coded verdict list, never a model's memory):
    for each registered finding_type with a driver binding, reads the scan graph (+ the pinned
    ``reference`` canon, when supplied) into that verdict's inputs, runs the verdict's own
    ``decide()``, and — iff the verdict FIRED — packages a ``Finding`` stamped with the registry
    finding_type and the verdict module's own ``verdict_query_version``. The driver decides no
    verdict: FIRE/SILENT is entirely the verdict module's output over the graph the scan produced.
    A verdict whose method/resource is unreached stays SILENT (no Finding), which is exactly why
    hard-coding an expected Finding fails the isolated-secret polarity.

    ``reference`` is the pinned reference canon the composite verdicts (the flagship) join against
    — a read of ``sentry-reference`` in production, an injected fixture in the no-DB gate. It is
    ``None`` for the live in-memory scan and every no-DB catalog gate, in which case the flagship
    binding FAILs SILENT: the three sentry-system-only verdicts are entirely unaffected."""
    findings: list = []
    for finding_type in verdict_registry.REGISTRY:
        entry = verdict_registry.get(finding_type)          # validates loudly (Seam B)
        binding = _VERDICT_BINDINGS.get(finding_type)
        if binding is None:
            continue                                         # no no-db graph binding yet (honest)
        result = binding(scan_id, graph, reference)
        if not getattr(result, "fired", False):
            continue
        findings.append(Finding(
            finding_type=finding_type,
            verdict_query_version=getattr(result, "verdict_query_version", entry["version"]),
            confidence=getattr(result, "confidence", None) or "provisional",
            provenance=getattr(result, "provenance", None) or "inferred",
            scan_id=scan_id,
            evidence=(getattr(result, "reachable_secrets", None)
                      or getattr(result, "dangerous_sinks", None)
                      or getattr(result, "dangerous_configs", None)
                      or getattr(result, "tainted_sinks", None) or ()),
            reasons=tuple(getattr(result, "reasons", ()) or ()),
        ))
    return findings


# ─────────────────────── any-repo well-formedness invariants (Doc 23 §2) ───────────────────────
# The claims provable on ANY repo WITHOUT ground truth (no expected inventory, no oracle): the
# scan graph is INTERNALLY well-formed regardless of what the repo turned out to be. These are the
# universal safety net the acceptance run leans on when the target is an arbitrary owner repo — they
# say nothing about WHAT was found (that is the verdict's job, behind the Wall), only that every
# fact the scan wrote is schema-conformant, partitioned onto THIS scan, and honestly provenance-
# labeled, and that nothing unmapped was silently let through. `check_invariants` is a CHECKER, not
# a fact-writer and not a verdict: it reads the finished graph and returns a list of violation
# strings ([] == clean). It must be able to go RED on a real defect — a checker that always returns
# [] certifies nothing (Doc 12) — which is exactly the both-polarity the gate falsifies.


def _node_ref(props: dict) -> str:
    """A stable human handle for a node in a violation message: its most identifying key."""
    for key in ("full_name", "uid", "import_name", "purl", "name", "fingerprint"):
        val = props.get(key)
        if val is not None:
            return f"{key}={val!r}"
    return "<no-identity>"


def check_invariants(graph, scan_id: str) -> list:
    """Return the list of any-repo well-formedness violations on ``graph`` (empty == clean).

    Universal invariants (Doc 23 §2), each provable without ground truth:
      * schema-conformant — every node label / edge type is a canonical schema label (an
        unmapped construct is a fact that would be silently dropped, not normalized: flag it,
        never drop it);
      * scan_id-partitioned — every node carries ``scan_id`` and it equals THIS scan's id (a
        node missing it, or stamped with another scan's id, is a partition leak: INV-PART-SYS);
        every service-layer node additionally carries ``service_id`` (INV-PART-SERVICE);
      * provenance-labeled — every node/edge carries a ``provenance`` within the enum AND within
        the set that label allows (a ``proven`` Observation is the INV-OBS-NOPROVEN violation).

    The driver decides no verdict here (the Wall, CLAUDE.md §0): this only asserts structural
    well-formedness of facts the collectors emitted; it never judges reachability or danger.
    """
    violations: list = []

    for i, node in enumerate(graph.nodes or []):
        label = node.get("label")
        props = node.get("props") or {}
        ref = f"node[{i}] {label!r} {_node_ref(props)}"

        if label not in framework._NODES:
            violations.append(f"{ref}: label not in schema.json — unmapped fact (would be silently dropped)")
            continue  # can't reason about partition/provenance for an unknown label

        node_scan = props.get("scan_id")
        if not node_scan:
            violations.append(f"{ref}: not scan_id-partitioned (INV-PART-SYS)")
        elif node_scan != scan_id:
            violations.append(f"{ref}: scan_id {node_scan!r} != this scan {scan_id!r} (partition leak)")

        if framework.service_id_applies(label) and not props.get("service_id"):
            violations.append(f"{ref}: service-layer node missing service_id (INV-PART-SERVICE)")

        prov = props.get("provenance")
        if prov not in framework._PROV_ENUM:
            violations.append(f"{ref}: provenance {prov!r} not provenance-labeled (INV-PROV-NODE)")
        elif prov not in set(framework._NODES[label]["provenance_allowed"]):
            violations.append(
                f"{ref}: provenance {prov!r} not allowed for {label} (INV-OBS-NOPROVEN family)")

    for i, edge in enumerate(graph.edges or []):
        etype = edge.get("type") or edge.get("rtype")
        props = edge.get("props") or {}
        ref = f"edge[{i}] {etype!r}"

        if etype not in framework._RELS:
            violations.append(f"{ref}: relationship not in schema.json — unmapped fact")
            continue

        # Partition on edges is carried by the endpoint keys (from/to node_keys hold scan_id) and,
        # for driver-authored edges, in props. We never DEMAND scan_id on an edge (many canonical
        # edges partition solely through their endpoints), but a scan_id present ANYWHERE that
        # disagrees with this scan is a leak.
        for src in (props, edge.get("from_key") or {}, edge.get("to_key") or {}):
            esid = src.get("scan_id") if isinstance(src, dict) else None
            if esid is not None and esid != scan_id:
                violations.append(f"{ref}: scan_id {esid!r} != this scan {scan_id!r} (partition leak)")
                break

        prov = props.get("provenance")
        if prov not in framework._PROV_ENUM:
            violations.append(f"{ref}: provenance {prov!r} not provenance-labeled (INV-PROV-REL)")
        elif prov not in set(framework._RELS[etype]["provenance_allowed"]):
            violations.append(f"{ref}: provenance {prov!r} not allowed for {etype}")

    return violations


# ─────────────────────── the scan front door, end-to-end (Doc 23 NORTH STAR) ───────────────────
@dataclass(frozen=True)
class ScanResult:
    """The outward-crossing result of one ``sentry scan`` (immutable data, one direction —
    the Wall, CLAUDE.md §0). ``findings`` are the verdict hub's Findings over the scan graph;
    ``node_count``/``edge_count`` summarize the correlated graph the scan produced so a clean
    repo that yields no Finding is still visibly a non-empty labeled graph (Doc 23 §6.2)."""

    scan_id: str
    commit_sha: str
    findings: tuple = ()
    node_count: int = 0
    edge_count: int = 0
    graph: "GraphHandle | None" = None  # the correlated scan graph, so any-repo invariants
                                        # (check_invariants) can be asserted over the live result.
    persisted: dict | None = None       # {"nodes","edges","database"} iff the graph was landed in
                                        # sentry-system this scan; None when the backend was parked
                                        # (persistence is ADDITIVE — never gates the verdict above).
    canon_refreshed: dict | None = None  # {"osv_vulns","ranges","cves","snapshot_id"} iff the OSV
                                         # canon was refreshed into sentry-reference this scan; None
                                         # when disabled/parked (ADDITIVE — never gates the verdict).
    fabric_findings: list | None = None  # [{"cve_id","confidence",...}] fired by the composite
                                         # flagship over sentry-fabric (Finding(s) written AS
                                         # verdict_role); None when disabled/parked, [] when 0 fired.


class _SbomCollector(framework.Collector):
    """Normalize an in-hand ``{name: version}`` SBOM mapping to canonical ``Dependency`` facts
    through ``framework.py`` (normalize-before-write, I2). A ``declared`` provenance (the SBOM
    is a manifest artifact) and a generic ``pkg:generic/…`` purl when the ecosystem is not known
    from the mapping alone — the front door records the dependency FACT; it authors no CpgModule
    and draws no bridge it cannot ground (``correlate`` bridges only where a module truly matches)."""

    def collect(self, sbom: dict) -> dict:
        for name, version in (sbom or {}).items():
            self.emit_node("Dependency", {
                "purl": f"pkg:generic/{name}@{version}",
                "name": str(name), "version": str(version),
                "scope": "required", "provenance": "declared"})
        return self.batch()


def _is_raw_graphson(doc) -> bool:
    """True iff ``doc`` is a raw Joern GraphSON graph (needs ``project_graphson``) rather than
    the already-compact adapter-input envelope. Raw GraphSON carries TinkerPop ``vertices`` (a
    ``@type`` graph wrapper or a bare ``{"vertices": …}``); the envelope carries ``nodes``."""
    if not isinstance(doc, dict):
        return False
    inner = doc.get("@value", doc)
    return isinstance(inner, dict) and "vertices" in inner


def graph_for_captured_cpg(graphson_path: str, sbom: dict | str | Path | None = None) -> GraphHandle:
    """Build the correlated scan ``GraphHandle`` from a CAPTURED Joern CPG export, WITHOUT a
    JVM or a database — the graph half of ``findings_for_captured_cpg`` (which then runs the
    verdict hub over it).

    Drives the SAME code the live scan does — ``project_graphson`` -> the REAL
    ``JoernCpgAdapter.normalize`` (Seam A, not a shadow) -> ``correlate``. Extracted so the
    persistence round-trip gate can persist a REAL schema-valid graph (CpgCall / FLOWS_TO / …)
    built by the same collectors, rather than a hand-faked one.

    ``sbom`` is routed by TYPE, so the flagship's Dependency→module bridge is drawn WITHOUT
    disturbing the existing callers:
      * a str/Path -> a CycloneDX SBOM file, parsed by the REAL ``DependencyCollector`` which
        emits ``Dependency`` facts AND draws the ``EXPORTS_MODULE`` bridge the flagship join needs;
      * a ``{name: version}`` dict -> the naive ``_SbomCollector`` (records the Dependency FACT
        only, no bridge — unchanged behavior for ``test_cp_scan_e2e`` and peers);
      * ``None`` -> no Dependency facts (unchanged)."""
    doc = json.loads(Path(graphson_path).read_text(encoding="utf-8"))
    export = project_graphson(doc) if _is_raw_graphson(doc) else doc

    scan_id = _scan_id(graphson_path, _NO_COMMIT)
    adapter = JoernCpgAdapter(scan_id, _NO_COMMIT)          # captured CPGs are the python spine
    batch = adapter.normalize(export, [])                  # no declared routes -> roots entry surface

    nodes = list(batch.get("nodes", []) or [])
    edges = list(batch.get("edges", []) or [])
    if isinstance(sbom, (str, Path)):                      # CycloneDX file -> real collector + bridge
        dep_batch = DependencyCollector(scan_id, _NO_COMMIT).collect(sbom)
        nodes.extend(dep_batch.get("nodes", []) or [])
        edges.extend(dep_batch.get("edges", []) or [])
    elif sbom:                                             # {name: version} mapping -> naive facts
        dep_batch = _SbomCollector(scan_id, _NO_COMMIT).collect(sbom)
        nodes.extend(dep_batch.get("nodes", []) or [])
        edges.extend(dep_batch.get("edges", []) or [])

    return correlate(nodes, edges)


def findings_for_captured_cpg(graphson_path: str, sbom: dict | str | Path | None = None,
                              reference: dict | None = None) -> list:
    """The no-db form of the NORTH STAR (Doc 23): run the verdict hub over a CAPTURED Joern CPG
    export and return its Findings, WITHOUT a JVM or a database.

    Drives the SAME code the live scan does — ``project_graphson`` -> the REAL
    ``JoernCpgAdapter.normalize`` (Seam A, not a shadow) -> ``correlate`` -> ``run_verdicts``
    over the registry hub (Seam B). The captured export is the only substitution for the live
    ``drive_joern`` (the multi-minute JVM parse is a documented capture step); everything the
    verdict reads is produced by the built collectors crossing ``framework.py``. NO per-repo
    branch: the discriminator (``yaml.load(Loader=FullLoader)`` vs ``SafeLoader``) is decided by
    the arg-sensitive catalog over the recorded call ``code``, never by a literal here.

    ``reference`` is the pinned reference canon the FLAGSHIP verdict joins against (an injected
    fixture here; a read of ``sentry-reference`` in production). Absent -> the flagship binding
    FAILs SILENT and only the sentry-system verdicts run (the honest no-canon state)."""
    scan_id = _scan_id(graphson_path, _NO_COMMIT)
    graph = graph_for_captured_cpg(graphson_path, sbom)
    return run_verdicts(scan_id, graph, reference=reference)


def scan(target: str, workdir: str | None = None) -> ScanResult:
    """``sentry scan <target>`` end-to-end (Doc 23): resolve identity -> L0 inventory
    (deterministic tool facts) -> L1 dispatch (the one Wall-legal LLM seat CHOOSES collectors)
    -> drive the EXISTING collectors under one ``scan_id`` and correlate (Seam A) -> read the
    verdict hub (Seam B) -> Findings. LIVE (Joern + real tools); the no-db proof of the same
    wiring is ``findings_for_captured_cpg``. Fails closed on an unresolvable target (raises)."""
    # Local imports keep the package import graph acyclic (cli.py imports driver at module load).
    from dispatch.inventory import inventory as run_inventory
    from dispatch.router import route

    ctx = resolve_target(target, workdir or os.getcwd())
    inv = run_inventory(ctx.root, ctx.scan_id)
    plan = route(inv)
    graph = collect_and_correlate(plan, ctx)
    findings = run_verdicts(ctx.scan_id, graph)
    persisted = _maybe_persist(graph)            # land the graph in sentry-system if reachable
    canon_refreshed = _maybe_refresh_canon(ctx)  # refresh the OSV canon in sentry-reference if reachable
    fabric_findings = _maybe_fabric_flagship(ctx)  # composite flagship over sentry-fabric (runs LAST)
    return ScanResult(
        scan_id=ctx.scan_id, commit_sha=ctx.commit_sha,
        findings=tuple(findings), node_count=len(graph.nodes), edge_count=len(graph.edges),
        graph=graph, persisted=persisted, canon_refreshed=canon_refreshed,
        fabric_findings=fabric_findings)


def _maybe_persist(graph) -> dict | None:
    """Land the correlated scan graph in sentry-system IF the backend is reachable — approach A,
    ADDITIVE persistence: the in-memory verdict path above is untouched (a scan still runs with
    zero infra, which the no-db gates and CI depend on), and when Neo4j is up the graph becomes
    durably QUERYABLE (the vuln taint path becomes a Cypher query, not just an in-memory Finding).

    Fail-SILENT and best-effort: a parked/absent backend, a missing driver, or any write error
    NEVER fails a scan (persistence must not gate the verdict — CLAUDE.md §0 one-direction Wall).
    Skipped entirely when ``SENTRY_PERSIST`` is 0/false/no (keeps the no-db gate path pristine).
    Writes AS collector_user (the Wall's write side; never admin, never narrator)."""
    if os.environ.get("SENTRY_PERSIST", "1").lower() in ("0", "false", "no"):
        return None
    try:
        import graph_persist
        drv = graph_persist.collector_driver_from_env()
        if drv is None:
            return None                        # backend parked / driver absent — honest skip
        try:
            return graph_persist.persist_graph(drv, graph)
        finally:
            drv.close()
    except Exception as exc:                   # best-effort: log to stderr, never fail the scan
        import sys
        print(f"sentry: graph persistence skipped ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return None


def _maybe_refresh_canon(ctx) -> dict | None:
    """Refresh the OSV canon for this scan's deps into sentry-reference (snapshot ``osv-<scan_id>``),
    ADDITIVE + fail-silent (mirrors ``_maybe_persist``): never fails a scan, never gates a verdict
    (the Wall, CLAUDE.md §0). One syft SBOM feeds both the dependency collector and this refresh; the
    advisories land as REFERENCE FACT AS ``reference_refresh_user`` (canon's only writer) — no
    Finding, no verdict (the dependency<->advisory join is Spec B's job over sentry-fabric). Skipped
    entirely when ``SENTRY_REFRESH_CANON`` is 0/false/no (keeps the no-db gate path pristine)."""
    if os.environ.get("SENTRY_REFRESH_CANON", "1").lower() in ("0", "false", "no"):
        return None
    try:
        import sbom_generate
        import canon_refresh
        sbom = sbom_generate.generate_sbom(ctx.root)
        if sbom is None:
            return None                        # no SBOM (syft absent/failed) -> honest absence
        drv = canon_refresh.reference_refresh_driver_from_env()
        if drv is None:
            return None                        # backend parked / driver absent — honest skip
        try:
            return canon_refresh.refresh_canon(drv, ctx.scan_id, sbom)
        finally:
            drv.close()
    except Exception as exc:                   # best-effort: log to stderr, never fail the scan
        import sys
        print(f"sentry: canon refresh skipped ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return None


def _maybe_fabric_flagship(ctx) -> list | None:
    """Run THE COMPOSITE FLAGSHIP (purl-native ``reachable_vulnerable_dependency``) over
    ``sentry-fabric`` AS ``verdict_user``: read this scan's deps + module-reachability from
    ``.live`` join the OSV canon at ``osv-<scan_id>`` from ``.canon``, and materialize a ``Finding``
    into sentry-system for each REACHABLE VULNERABLE dependency. ADDITIVE + fail-silent (mirrors
    ``_maybe_persist``): never fails a scan, never gates the in-memory verdict (the Wall, §0). Runs
    LAST — it depends on both prior DB writes (system deps via ``_maybe_persist`` + canon via
    ``_maybe_refresh_canon``). Skipped when ``SENTRY_FABRIC_VERDICT`` is 0/false/no. Returns the
    fired-Finding summaries (possibly empty) when it ran, or ``None`` when disabled/parked."""
    if os.environ.get("SENTRY_FABRIC_VERDICT", "1").lower() in ("0", "false", "no"):
        return None
    try:
        import reachable_vulnerable_dependency_purl as rvdp
        drv = rvdp.verdict_driver_from_env()
        if drv is None:
            return None                        # backend parked / driver absent — honest skip
        try:
            results = rvdp.run_purl_verdict(drv, ctx.scan_id, f"osv-{ctx.scan_id}")
        finally:
            drv.close()
        return [{"cve_id": r.cve_id, "confidence": r.confidence, "provenance": r.provenance,
                 "reference_snapshot_id": r.reference_snapshot_id} for r in results if r.fired]
    except Exception as exc:                   # best-effort: log to stderr, never fail the scan
        import sys
        print(f"sentry: fabric flagship skipped ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return None
