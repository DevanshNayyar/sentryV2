"""verdict/reachable_dangerous_sink — a DANGEROUS SINK CALL reachable from an exposed entry.

The control-plane's generalized reachability verdict (Doc 23 NORTH STAR): it FIRES iff a
call to a DANGEROUS sink is REACHABLE from an exposed ``EntryPoint``; otherwise SILENT. This
is the verdict the ``sentry scan`` front door drives to prove the north-star CVE both polarities
(the vulnerable release's ``yaml.load(Loader=FullLoader)`` FIRES / the patched release's
``yaml.load(Loader=SafeLoader)`` SILENT — both call the same symbol, so the discriminator is
the ARGUMENT, not the name).

THE WALL (CLAUDE.md §0). The collector/adapter records the *fact* — a ``CpgCall`` node with
its ``code`` (the call site, arguments and all) — below the Wall through
``collectors/framework.py``. This module never records a fact and never decides a verdict in
prose: FIRE/SILENT is the output of a deterministic graph reachability read conjoined with a
deterministic ARGUMENT-SENSITIVE danger predicate. A symbol-only predicate would wrongly fire
on the SafeLoader case; the danger axis inspects the recorded call's arguments.

SCOPE OF THIS UNIT (cp.verdict-registry-adopt, Seam B). This module provides the REGISTRY
SEAM: the two version-controlled query forms Doc 2 §3.2 (LOCKED) requires, named in the
verdict hub (``verdict/registry.py``) so the front door drives this verdict through the
registry and never ad hoc. The ARGUMENT-SENSITIVE SINK CATALOG (``dispatch/sink_catalog.py``
— the ``is_dangerous(call_record) -> bool`` predicate) and the pure ``decide(...)`` that
conjoins that predicate with reachability land in the NEXT unit ``cp.sink-catalog``
(gate ``G-CP-SINK-CATALOG``, both polarities on the captured north-star CPG). Keeping those here
would be authoring another gate's certified logic; this unit stops at the seam the hub needs.

THE TWO LITERAL FORMS. Both walk the standard reachability spine — an exposed EntryPoint
``-[:ENTERS_AT]->`` a method, then ``(CONTAINS_CALL -> RESOLVES_TO)*`` — to a ``CpgCall`` the
catalog has judged dangerous (its ``uid`` is in ``$dangerous_call_uids``, the pre-computed set
the arg-sensitive predicate selects; the SafeLoader call is simply absent from that set, which
is exactly why symbol-equal-but-safe stays SILENT). Both RETURN the same row shape and differ
ONLY in which provenance the reaching path admits (Doc 2 §3.2):
  PROVISIONAL — admits inferred edges anywhere on the reach path.
  STRICT      — zero inferred tolerance: only a fully-proven reaching path survives.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from dispatch import sink_catalog  # the argument-sensitive danger predicate (cp.sink-catalog)

# schema Finding.finding_type — the STRING id this verdict stamps on its Finding.
FINDING_TYPE = "reachable_dangerous_sink"
# Version-controlled query id (schema Finding.verdict_query_version). Bump on a semantics
# change — including any change to the argument-sensitive danger predicate (the predicate IS
# part of the query). One source of truth: verdict/registry.py must not drift from this.
VERDICT_QUERY_VERSION = "reachable_dangerous_sink/v1"

# The reachability spine both forms share, differing only in the provenance floor on the
# reaching path. ``$dangerous_call_uids`` is the set of CpgCall uids the arg-sensitive sink
# catalog (dispatch/sink_catalog.py, cp.sink-catalog) has judged dangerous — the SafeLoader
# call is not in it, so symbol-equal-but-safe never fires (the G-CP-SINK-CATALOG SILENT case).
#   PROVISIONAL — admits inferred edges anywhere on the reach path.
#   STRICT      — zero inferred tolerance: only a fully-proven reaching path survives.
COMPOSITE_READ_PROVISIONAL = """
USE `sentry-fabric`.live
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
           -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
           -[:CONTAINS_CALL]->(sink:CpgCall {scan_id: $scan_id})
WHERE sink.uid IN $dangerous_call_uids
RETURN sink.uid AS sink_uid, sink.code AS sink_code,
       [r IN relationships(rp) | r.provenance] AS reach_path
"""

COMPOSITE_READ_STRICT = """
USE `sentry-fabric`.live
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
           -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
           (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
              -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
           -[:CONTAINS_CALL]->(sink:CpgCall {scan_id: $scan_id})
WHERE sink.uid IN $dangerous_call_uids
  AND all(r IN relationships(rp) WHERE r.provenance = 'proven')
RETURN sink.uid AS sink_uid, sink.code AS sink_code,
       [r IN relationships(rp) | r.provenance] AS reach_path
"""


@dataclass(frozen=True)
class SinkVerdictResult:
    fired: bool
    finding_type: str = FINDING_TYPE
    verdict_query_version: str = VERDICT_QUERY_VERSION
    confidence: Optional[str] = None                 # set only when fired
    provenance: Optional[str] = None                 # honest cap of the firing finding
    # objective evidence for the gate/reviewer: (fqn, enclosing_method) per fired sink
    dangerous_sinks: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    reasons: tuple[str, ...] = field(default_factory=tuple)


def decide(sinks, reachable_methods) -> SinkVerdictResult:
    """The deterministic no-db shadow of the two COMPOSITE_READ forms above (the established
    verdict precedent — a pure decide() the no-db gate proves without Joern/DB at gate-time).

    ``sinks`` is the list of recorded sink-call facts (each a dict carrying ``fqn``,
    ``enclosing_method`` and its ``args``/``code``); ``reachable_methods`` is the precomputed
    set of method full names reachable from an exposed EntryPoint (the same reachability spine
    the Cypher walks — ENTERS_AT then (CONTAINS_CALL->RESOLVES_TO)*). FIRES iff any sink is
    DANGEROUS by the argument-sensitive catalog (``dispatch/sink_catalog.is_dangerous``) AND
    its enclosing method is reachable. TWO axes, both required (Doc 23 §4, both polarities):

      * arg axis      — a safe-argument call (Loader=SafeLoader) is NOT dangerous, so it never
                        fires even when reachable (a symbol-only catalog would wrongly fire).
      * reachability  — the SAME dangerous call in a method NOT in ``reachable_methods`` stays
                        SILENT (a decide() ignoring reachability would wrongly fire).

    Pure — the reasoning that belongs in the query lives here, deterministically; the Wall's
    danger judgement is delegated wholesale to the catalog predicate, never re-decided here.
    ``reachable_methods`` is supplied as an opaque set (no per-edge provenance), so a firing
    finding is honestly capped at ``provisional`` here; the graph forms compute the real
    weakest-edge confidence over the reaching path's edge provenances."""
    reachable = set(reachable_methods or ())

    fired: list[tuple[str, str]] = []
    for s in sinks or []:
        if sink_catalog.is_dangerous(s) and s.get("enclosing_method") in reachable:
            fired.append((s.get("fqn"), s.get("enclosing_method")))

    reasons = (f"sinks={len(sinks or [])}",
               f"reachable_methods={len(reachable)}",
               f"dangerous_reachable={len(fired)}")

    if not fired:
        return SinkVerdictResult(fired=False, reasons=reasons)

    return SinkVerdictResult(
        fired=True, confidence="provisional", provenance="inferred",
        dangerous_sinks=tuple(fired), reasons=reasons)
