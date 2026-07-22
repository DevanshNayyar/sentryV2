"""verdict/secret_reachable — leaked secret reachable from an exposed entry point.

A verdict shape (Doc 20 / Doc 21 verdict layer). It FIRES iff a leaked ``Secret`` fact's
containing method is REACHABLE from an exposed ``EntryPoint``; otherwise it stays SILENT.

THE WALL (CLAUDE.md §0). The collector records the *fact* — a ``Secret`` node (fingerprint,
location, kind) — below the Wall through ``collectors/framework.py``. This module never
decides whether a string is a secret and never writes a fact; it only READS the canonical
graph and COMPUTES a deterministic reachability conjunction. FIRE/SILENT is the output of a
graph traversal, not prose. If a secret is present but its method is an unreached island,
the verdict is SILENT — the discriminator is reachability, exactly as the gate requires
(a decide() that fired on *any* secret would fail the SILENT polarity).

WHAT "REACHABLE" MEANS (the R1 read shape, stores/system/read_queries.cypher — the same
spine the flagship reachable_vulnerable_dependency verdict walks):

    (EntryPoint {exposure:'exposed'}) -[:ENTERS_AT]-> (:CpgMethod)
        ( ()-[:CONTAINS_CALL]->(:CpgCall)-[:RESOLVES_TO]->(:CpgMethod) )*

A method is reachable iff it is the ENTERS_AT target of an exposed entry point, or is
resolved-to by a call contained (transitively) in a reachable method. A ``Secret`` carries
the ``method_full_name`` of its enclosing method (the collector attributes the leak's
source line to the method that spans it); the secret is reachable iff that method is in the
reachable set. ``REACHABLE_SECRET_READ`` below is the graph-backed query this pure decide()
shadows — the deterministic Cypher the control-plane runs against ``sentry-fabric``.live;
the pure decide() is what the no-db gate (G-VERDICT-SECRET) proves, over a framework.py
shadow of that same subgraph.

CONFIDENCE / PROVENANCE (Doc 2 §3, weakest-edge cap). The reaching path's confidence is the
strength of its WEAKEST edge (bottleneck): ``strict`` iff every edge on the path is
``proven``, else ``provisional``; ``provenance`` is that weakest value itself. When several
secrets fire, the Finding takes the most-confident (strongest-bottleneck) reaching path —
never a number a model picks.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

# schema Finding.finding_type — the STRING id this verdict stamps on its Finding.
FINDING_TYPE = "leaked_secret"
# Version-controlled query id (schema Finding.verdict_query_version). Bump on a semantics change.
VERDICT_QUERY_VERSION = "secret_reachable/v1"

# Provenance strength (Doc 2 §2.1: proven > declared > inferred; 'human' a cap floor).
# Used only to take the min (weakest edge) along a reaching path.
_STRENGTH = {"proven": 3, "declared": 2, "inferred": 1, "human": 0}

# The graph-backed read the pure decide() below shadows. Runs over the composite's live
# constituent (sentry-fabric.live) in the control-plane; the no-db gate proves the pure
# shadow instead so it needs no Joern/DB at gate-time (the established verdict precedent —
# cf. reachable_vulnerable_dependency.COMPOSITE_READ).
REACHABLE_SECRET_READ = """
USE `sentry-fabric`.live
MATCH (s:Secret {scan_id: $scan_id})
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
           -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
WITH s, rp, last(nodes(rp)) AS holder
WHERE holder.full_name = s.method_full_name
RETURN s.fingerprint AS fingerprint, s.location AS location,
       [r IN relationships(rp) | r.provenance] AS reach_path
"""

# --- The two LITERAL query forms Doc 2 §3.2 (LOCKED) requires, named in the verdict hub
# (verdict/registry.py) so the front door drives THIS verdict through the registry, never
# ad hoc (Doc 23 §5.4 Seam B). Both RETURN the identical row shape; they differ ONLY in
# which provenance values the reaching path admits (Doc 2 §3.2), exactly like the flagship
# reachable_vulnerable_dependency. The pure decide() below is the no-db shadow both forms
# share; confidence is the weakest-edge cap.
#   PROVISIONAL — admits inferred edges anywhere on the reach path (the approved read above).
#   STRICT      — zero inferred tolerance: only a fully-proven reaching path survives.
COMPOSITE_READ_PROVISIONAL = REACHABLE_SECRET_READ

COMPOSITE_READ_STRICT = """
USE `sentry-fabric`.live
MATCH (s:Secret {scan_id: $scan_id})
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
           -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
WITH s, rp, last(nodes(rp)) AS holder
WHERE holder.full_name = s.method_full_name
  AND all(r IN relationships(rp) WHERE r.provenance = 'proven')
RETURN s.fingerprint AS fingerprint, s.location AS location,
       [r IN relationships(rp) | r.provenance] AS reach_path
"""


def _f(edge, name):
    """Read a field off a framework.Edge dataclass or a plain dict — the gate passes Edge
    objects; a serialized-dict caller works too."""
    return getattr(edge, name) if hasattr(edge, name) else edge.get(name)


@dataclass(frozen=True)
class SecretVerdictResult:
    fired: bool
    finding_type: str = FINDING_TYPE
    verdict_query_version: str = VERDICT_QUERY_VERSION
    confidence: Optional[str] = None                 # set only when fired
    provenance: Optional[str] = None                 # weakest edge on the chosen path
    # objective evidence for the gate/reviewer: (location, bottleneck_provenance) per fired secret
    reachable_secrets: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    reasons: tuple[str, ...] = field(default_factory=tuple)


def _strongest(a: Optional[str], b: Optional[str]) -> str:
    """The stronger of two provenance values (higher on the Doc 2 §2.1 lattice)."""
    if a is None:
        return b
    if b is None:
        return a
    return a if _STRENGTH.get(a, 0) >= _STRENGTH.get(b, 0) else b


def _weakest(a: str, b: str) -> str:
    """The weaker of two provenance values (the bottleneck along a path)."""
    return a if _STRENGTH.get(a, 0) <= _STRENGTH.get(b, 0) else b


def _best_reach_provenance(edges) -> dict[str, str]:
    """method full_name -> best (strongest-bottleneck) provenance over all paths from an
    exposed entry point to that method, via ENTERS_AT + (CONTAINS_CALL->RESOLVES_TO)* hops.
    A method absent from the result is UNREACHABLE. Bottleneck = weakest edge on the path;
    'best' among paths = the one whose weakest edge is strongest (mirrors the flagship's
    most-confident-reaching-path rule). Cycle-safe: relaxes until no strength improves."""
    enters: dict[str, list[str]] = defaultdict(list)          # method fn -> [ENTERS_AT prov]
    contains: dict[str, list[tuple[str, str]]] = defaultdict(list)  # method fn -> [(call uid, prov)]
    resolves: dict[str, list[tuple[str, str]]] = defaultdict(list)  # call uid -> [(method fn, prov)]

    for e in edges:
        rt = _f(e, "rtype")
        prov = (_f(e, "props") or {}).get("provenance")
        if rt == "ENTERS_AT" and _f(e, "to_label") == "CpgMethod":
            fn = (_f(e, "to_key") or {}).get("full_name")
            if fn is not None and prov is not None:
                enters[fn].append(prov)
        elif rt == "CONTAINS_CALL" and _f(e, "from_label") == "CpgMethod" and _f(e, "to_label") == "CpgCall":
            src = (_f(e, "from_key") or {}).get("full_name")
            call = (_f(e, "to_key") or {}).get("uid")
            if src is not None and call is not None and prov is not None:
                contains[src].append((call, prov))
        elif rt == "RESOLVES_TO" and _f(e, "from_label") == "CpgCall" and _f(e, "to_label") == "CpgMethod":
            call = (_f(e, "from_key") or {}).get("uid")
            tgt = (_f(e, "to_key") or {}).get("full_name")
            if call is not None and tgt is not None and prov is not None:
                resolves[call].append((tgt, prov))

    # Seed: each entry method's bottleneck is the strongest ENTERS_AT edge reaching it.
    best: dict[str, str] = {}
    for fn, provs in enters.items():
        for p in provs:
            best[fn] = _strongest(best.get(fn), p)

    # Bottleneck relaxation to a fixpoint (tiny graphs; cycle-safe by the strength guard).
    changed = True
    while changed:
        changed = False
        for method in list(best.keys()):
            cur = best[method]
            for call, cprov in contains.get(method, ()):
                hop_bottleneck = _weakest(cur, cprov)
                for tgt, rprov in resolves.get(call, ()):
                    cand = _weakest(hop_bottleneck, rprov)
                    if tgt not in best or _STRENGTH.get(cand, 0) > _STRENGTH.get(best[tgt], 0):
                        best[tgt] = cand
                        changed = True
    return best


def decide(edges, secrets) -> SecretVerdictResult:
    """The deterministic verdict. ``edges`` is the reachability subgraph (framework.py
    Edge records: ENTERS_AT / CONTAINS_CALL / RESOLVES_TO). ``secrets`` is the list of
    Secret facts, each a dict carrying at least ``method_full_name`` (the enclosing method)
    and ``location``. FIRES iff any secret's method is reachable from an exposed entry point.
    Pure — the 'reasoning that belongs in the query' lives here, deterministically."""
    reach = _best_reach_provenance(edges)

    fired_secrets: list[tuple[str, str]] = []
    for sec in secrets or []:
        mfn = sec.get("method_full_name")
        if mfn in reach:
            fired_secrets.append((sec.get("location", "?"), reach[mfn]))

    reasons = [f"reachable_methods={len(reach)}",
               f"secrets={len(secrets or [])}",
               f"reachable_secrets={len(fired_secrets)}"]

    if not fired_secrets:
        return SecretVerdictResult(fired=False, reasons=tuple(reasons))

    # Most-confident firing path = strongest bottleneck across reachable secrets.
    best_prov = None
    for _loc, prov in fired_secrets:
        best_prov = _strongest(best_prov, prov)
    confidence = "strict" if best_prov == "proven" else "provisional"
    reasons.append(f"weakest_edge={best_prov} -> confidence={confidence}")

    return SecretVerdictResult(
        fired=True, confidence=confidence, provenance=best_prov,
        reachable_secrets=tuple(fired_secrets), reasons=tuple(reasons))
