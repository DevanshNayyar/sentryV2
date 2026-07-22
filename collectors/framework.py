"""
Doc 7 — Collector Framework.

The base every collector inherits. It makes "normalize before write" (Doc 1 L2)
enforceable in CODE: a collector emits records through emit_node / emit_edge, which
VALIDATE against the frozen schema.json before the record is allowed into the batch.
A record that is not schema-conformant never becomes a write. The framework also
owns the two things every collector must get right and must not improvise:
  * the deterministic uid (Doc 2 s5.3),
  * the fixed provenance-derivation rules (Doc 2 s2.5).

The emitted batch is a list of validated payloads that map 1:1 onto the parameterized
MERGE templates in stores/system/write_upserts.cypher. The framework does not talk to
Neo4j; it produces validated facts. The store layer writes them.

Doc 21 s8.1 adds a third partition dimension, service_id, that disambiguates services
within one scan of a monorepo/mesh. A Collector bound to a service (constructed with
`service_id=...`) STAMPS it onto exactly the labels the schema declares it on
(Service/Endpoint/Observation) — never onto a label the schema does not declare it on
(that would be a silent schema widening, Doc 1 L2). It is optional and defaults to None
so pre-draft.5 collectors are unchanged: they simply never bind a service and never
stamp it, and single-service scans use one constant service_id (backward-compatible).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

_SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schema" / "schema.json").read_text())
_NODES = _SCHEMA["nodes"]
_RELS = _SCHEMA["relationships"]
_PROV_ENUM = set(_SCHEMA["enums"]["provenance"]["values"])


class SchemaConformanceError(ValueError):
    """Raised when a collector tries to emit a record the schema does not allow."""


def synthesize_uid(scan_id: str, cpg_type: str, file_path: str, line, column, code: str) -> str:
    """Doc 2 s5.3 — deterministic identity for structural nodes. Same normalized
    source -> same uid (re-scans MERGE, never duplicate). NEVER random."""
    parts = [scan_id, cpg_type, file_path or "", str(line), str(column), code or ""]
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()


def dispatch_to_provenance(dispatch: str) -> str:
    """Doc 2 s2.5 — the RESOLVES_TO honesty rule."""
    return "proven" if dispatch == "STATIC_DISPATCH" else "inferred"


def bridge_provenance(metadata_declares_module: bool) -> str:
    """Doc 2 s2.5 — the EXPORTS_MODULE rule."""
    return "declared" if metadata_declares_module else "inferred"


def _required_props(label: str) -> set[str]:
    return set(_NODES[label]["required_properties"].keys())


def service_id_applies(label: str) -> bool:
    """Doc 21 s8.1 — True iff `label` DECLARES service_id (required or optional): the
    service-scoped partition dimension. Service (identity key) and Endpoint (required)
    carry it; Observation may (optional, when service-scoped). Image is a container
    aggregate that spans services and is EXEMPT (declares no service_id); the code nodes
    are attributed to a service by the FILE_IN_SERVICE containment edge, not a property.
    The stamping helper writes service_id onto exactly these labels — never onto one the
    schema does not declare it on, which would be a silent schema widening (Doc 1 L2)."""
    spec = _NODES[label]
    declared = set(spec["required_properties"]) | set(spec.get("optional_properties", {}))
    return "service_id" in declared


def validate_node(label: str, props: dict) -> None:
    if label not in _NODES:
        raise SchemaConformanceError(f"unknown node label {label!r} (not in schema.json)")
    missing = _required_props(label) - set(k for k, v in props.items() if v is not None)
    if missing:
        raise SchemaConformanceError(f"{label}: missing required properties {sorted(missing)}")
    prov = props.get("provenance")
    allowed = set(_NODES[label]["provenance_allowed"])
    if prov not in _PROV_ENUM:
        raise SchemaConformanceError(f"{label}: provenance {prov!r} not in enum")
    if prov not in allowed:
        raise SchemaConformanceError(f"{label}: provenance {prov!r} not allowed (allowed: {sorted(allowed)})")
    for key in _NODES[label]["node_key"]:
        if props.get(key) is None:
            raise SchemaConformanceError(f"{label}: node_key property {key!r} absent")


def validate_edge(rtype: str, from_label: str, to_label: str, props: dict) -> None:
    if rtype not in _RELS:
        raise SchemaConformanceError(f"unknown relationship {rtype!r} (not in schema.json)")
    spec = _RELS[rtype]
    if spec["from"] != from_label or spec["to"] != to_label:
        raise SchemaConformanceError(
            f"{rtype}: endpoints {from_label}->{to_label} != schema {spec['from']}->{spec['to']}")
    prov = props.get("provenance")
    if prov not in set(spec["provenance_allowed"]):
        raise SchemaConformanceError(f"{rtype}: provenance {prov!r} not allowed")


@dataclass
class Node:
    label: str
    props: dict


@dataclass
class Edge:
    rtype: str
    from_label: str
    from_key: dict
    to_label: str
    to_key: dict
    props: dict


@dataclass
class Collector:
    """Base class. Subclasses call emit_node / emit_edge; both validate first.

    `service_id` (Doc 21 s8.1) is the optional service-scope binding. When set, it is
    stamped onto service-scoped nodes (Service/Endpoint/Observation) so a per-service
    collector need not repeat it — exactly as scan_id/commit_sha are stamped. Default
    None keeps every pre-draft.5 collector byte-for-byte unchanged."""
    scan_id: str
    commit_sha: str
    service_id: str | None = None
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)

    def emit_node(self, label: str, props: dict) -> dict:
        props.setdefault("scan_id", self.scan_id)
        if "commit_sha" in _required_props(label):
            props.setdefault("commit_sha", self.commit_sha)
        # Doc 21 s8.1 — stamp the service partition ONLY when this collector is bound to a
        # service AND the label declares service_id. A collector with no service binding
        # (service_id is None) never stamps it, so a service-layer node that OMITS
        # service_id still fails validation (its node_key/required rule fires) — the
        # stamping helper is a convenience, not a way to paper over a missing partition.
        if self.service_id is not None and service_id_applies(label):
            props.setdefault("service_id", self.service_id)
        validate_node(label, props)            # normalize-before-write, enforced
        self.nodes.append(Node(label, props))
        return props

    def emit_edge(self, rtype, from_label, from_key, to_label, to_key, props) -> None:
        props.setdefault("scan_id", self.scan_id)
        validate_edge(rtype, from_label, to_label, props)
        self.edges.append(Edge(rtype, from_label, from_key, to_label, to_key, props))

    def batch(self) -> dict:
        return {"nodes": self.nodes, "edges": self.edges}
