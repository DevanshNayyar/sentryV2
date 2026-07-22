"""Doc 4 — Live System Graph WRITE/READ layer (the "store layer" Doc 7 §4 names).

The framework (framework.py) stays pure: it produces a validated batch ({nodes, edges})
and never talks to Neo4j (Doc 7 §4, so collectors stay testable with no DB). THIS module
is the only thing that writes that batch into sentry-system, and it obeys the Doc 4 §3
write contract literally:

  1. Idempotent MERGE-on-NODE-KEY — MERGE on the schema's node_key, then SET the rest;
     a re-scan MERGEs, never duplicates (the DB NODE KEY constraint backs this).
  2. Provenance at write time — already on every record (the framework stamped it by the
     fixed Doc 2 §2.5 rules); this layer only persists it. The existence constraint
     rejects an untagged write anyway (first line of defence, Doc 12).
  3. Partition stamped — scan_id (+commit_sha) already on every record; a collector for
     scan S writes only scan_id = S.
  4. Normalize before write — the batch contains only canonical labels (the framework
     validated them); raw vendor constructs never reach here.

THE WALL (write side): write_batch runs through a session the CALLER opens on a
collector_role-authenticated driver — collector_role has WRITE on sentry-system ONLY
(Doc 3 §7). This layer has no admin credentials and no path to a verdict/canon/version
store; it cannot widen the Wall.

The MERGE is built FROM schema.json node_key, not hand-written per label, so the
identity used to write is exactly the NODE KEY the constraints enforce — they cannot
drift apart. Nodes are written before edges so edge endpoints exist to MATCH.
"""
from __future__ import annotations

import json
from pathlib import Path

_SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schema" / "schema.json").read_text())
_NODES = _SCHEMA["nodes"]

SYSTEM_DB = "sentry-system"


def node_key(label: str) -> list[str]:
    """The schema NODE KEY for a label (the identity the DB constraint enforces)."""
    return list(_NODES[label]["node_key"])


def node_merge_cypher(label: str) -> str:
    """`MERGE (n:Label {<node_key>}) SET n += $props`. Key values are passed as flat
    `$key_<prop>` params (not a map deref) so the MERGE pattern is unambiguous."""
    if label not in _NODES:
        raise KeyError(f"{label!r} is not a schema node label")
    key = _NODES[label]["node_key"]
    keypat = ", ".join(f"`{k}`: $key_{k}" for k in key)
    return f"MERGE (n:`{label}` {{{keypat}}}) SET n += $props"


def edge_merge_cypher(rtype: str, from_label: str, to_label: str,
                      from_key_props, to_key_props) -> str:
    """`MATCH (a) MATCH (b) MERGE (a)-[r:RTYPE]->(b) SET r += $props`. Endpoints are
    matched by their key props; the relationship is MERGE'd without props in the
    pattern, so a re-write updates rather than duplicates."""
    fpat = ", ".join(f"`{k}`: $fk_{k}" for k in from_key_props)
    tpat = ", ".join(f"`{k}`: $tk_{k}" for k in to_key_props)
    return (f"MATCH (a:`{from_label}` {{{fpat}}}) "
            f"MATCH (b:`{to_label}` {{{tpat}}}) "
            f"MERGE (a)-[r:`{rtype}`]->(b) SET r += $props")


def _write_tx(tx, batch) -> None:
    for n in batch["nodes"]:
        props = dict(n.props)
        params = {f"key_{k}": props[k] for k in _NODES[n.label]["node_key"]}
        params["props"] = props
        tx.run(node_merge_cypher(n.label), **params)
    for e in batch["edges"]:
        params = {f"fk_{k}": v for k, v in e.from_key.items()}
        params.update({f"tk_{k}": v for k, v in e.to_key.items()})
        params["props"] = dict(e.props)
        tx.run(edge_merge_cypher(e.rtype, e.from_label, e.to_label,
                                 list(e.from_key), list(e.to_key)), **params)


def write_batch(driver, batch, database: str = SYSTEM_DB) -> None:
    """Persist a framework batch to sentry-system through `driver` (a collector_role
    session). Nodes then edges, in one write transaction; idempotent (MERGE-on-NODE-KEY)."""
    with driver.session(database=database) as s:
        s.execute_write(_write_tx, batch)


def read_node(driver, label: str, key: dict, database: str = SYSTEM_DB) -> dict | None:
    """Read a single node back by its node_key. Returns its property map (for the
    round-trip equality check) or None if absent."""
    keypat = ", ".join(f"`{k}`: $k_{k}" for k in key)
    cypher = f"MATCH (n:`{label}` {{{keypat}}}) RETURN properties(n) AS p"
    params = {f"k_{k}": v for k, v in key.items()}
    with driver.session(database=database) as s:
        rec = s.run(cypher, **params).single()
        return rec["p"] if rec else None


def count_nodes(driver, label: str, scan_id: str, database: str = SYSTEM_DB) -> int:
    """Count nodes of a label in a scan partition (for the idempotency check)."""
    cypher = f"MATCH (n:`{label}` {{scan_id: $scan_id}}) RETURN count(n) AS c"
    with driver.session(database=database) as s:
        return s.run(cypher, scan_id=scan_id).single()["c"]
