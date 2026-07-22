"""verdict/reachable_tainted_sink — a TAINTED SINK reachable from an exposed entry (Tier-2).

THE WALL (CLAUDE.md §0). The adapter records FLOWS_TO facts (a CpgCall->CpgCall collapse of
Joern's REACHING_DEF DDG, carrying the entered argument index); this module records no fact and
decides no verdict in prose. FIRE/SILENT is the output of a deterministic read: a taint SOURCE
reaches a SINK's DANGEROUS argument index via FLOWS_TO* AND the sink's enclosing method is
reachable from an exposed EntryPoint. Two axes, both required (both polarities, §1.4):

  * arg axis     — taint reaching a SAFE argument (SQLi bound-params slot) is not dangerous, so a
                   parameterized query stays SILENT even though the value reaches the call; the
                   discriminator is the ARGUMENT the flow enters, never the symbol (spec §4 spike).
  * reachability — the same tainted flow in a method NOT reachable from an exposed entry is SILENT.

The danger judgement (which fqns are sources/sinks, which argument is dangerous) is delegated
wholesale to dispatch/taint_catalog — this module never re-decides it. decide() is the no-db
shadow of the two COMPOSITE_READ forms; the graph forms compute the same set with a FLOWS_TO*
variable-length match conjoined with the reachability spine.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

FINDING_TYPE = "reachable_tainted_sink"
VERDICT_QUERY_VERSION = "reachable_tainted_sink/v1"

# $dangerous_tainted_sink_uids is the set the taint sub-read selects: a sink whose dangerous_arg
# is FLOWS_TO*-reachable from a taint source. The forms differ only in the provenance floor on
# the reaching path (Doc 2 §3.2): PROVISIONAL admits inferred edges; STRICT admits only proven.
COMPOSITE_READ_PROVISIONAL = """
USE `sentry-fabric`.live
MATCH (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
      -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
      (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
         -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
      -[:CONTAINS_CALL]->(sink:CpgCall {scan_id: $scan_id})
WHERE sink.uid IN $dangerous_tainted_sink_uids
RETURN sink.uid AS sink_uid, sink.code AS sink_code
"""

COMPOSITE_READ_STRICT = """
USE `sentry-fabric`.live
MATCH rp = (e:EntryPoint {scan_id: $scan_id, exposure: 'exposed'})
      -[:ENTERS_AT]->(:CpgMethod {scan_id: $scan_id})
      (()-[:CONTAINS_CALL]->(:CpgCall {scan_id: $scan_id})
         -[:RESOLVES_TO]->(:CpgMethod {scan_id: $scan_id}))*
      -[:CONTAINS_CALL]->(sink:CpgCall {scan_id: $scan_id})
WHERE sink.uid IN $dangerous_tainted_sink_uids
  AND all(r IN relationships(rp) WHERE r.provenance = 'proven')
RETURN sink.uid AS sink_uid, sink.code AS sink_code
"""


@dataclass(frozen=True)
class TaintVerdictResult:
    fired: bool
    finding_type: str = FINDING_TYPE
    verdict_query_version: str = VERDICT_QUERY_VERSION
    confidence: Optional[str] = None                 # set only when fired
    provenance: Optional[str] = None                 # honest cap of the firing finding
    tainted_sinks: tuple = field(default_factory=tuple)   # (fqn, enclosing_method) per fired sink
    reasons: tuple = field(default_factory=tuple)


def _source_reaches_arg(flows, sources, dst, dangerous_arg) -> bool:
    """True iff some taint source reaches ``dst`` via FLOWS_TO* ENTERING it at ``dangerous_arg``.
    Walk FLOWS_TO forward from each source; a transitive path counts, but the FINAL hop into
    ``dst`` must carry arg_index == dangerous_arg (the arg-position axis)."""
    fwd: dict = {}
    for f in flows or []:
        fwd.setdefault(f.get("src"), []).append((f.get("dst"), f.get("arg_index")))
    for src in sources or ():
        seen = {src}
        stack = [src]
        while stack:
            n = stack.pop()
            for (b, idx) in fwd.get(n, []):
                if b == dst and idx == dangerous_arg:
                    return True
                if b not in seen:
                    seen.add(b)
                    stack.append(b)
    return False


def decide(flows, sources, sinks, reachable_methods) -> TaintVerdictResult:
    """Pure no-db shadow of the composite reads. ``flows`` is the list of FLOWS_TO facts
    ({src, dst, arg_index} over CpgCall uids); ``sources`` the set of taint-source call uids;
    ``sinks`` the catalog-judged sink calls ({uid, fqn, enclosing_method, dangerous_arg}); and
    ``reachable_methods`` the precomputed reachable-method full-name set. FIRES iff a sink is
    both reachable AND its dangerous argument is taint-reachable from a source. A firing finding
    is honestly capped at 'provisional' here (no per-edge provenance in this shadow); the graph
    forms compute the real weakest-edge confidence over the reaching path."""
    reachable = set(reachable_methods or ())
    src_set = set(sources or ())
    fired: list = []
    for s in sinks or []:
        if s.get("enclosing_method") not in reachable:
            continue
        if _source_reaches_arg(flows, src_set, s.get("uid"), s.get("dangerous_arg")):
            fired.append((s.get("fqn"), s.get("enclosing_method")))

    reasons = (f"flows={len(flows or [])}", f"sources={len(src_set)}",
               f"sinks={len(sinks or [])}", f"tainted_reachable={len(fired)}")

    if not fired:
        return TaintVerdictResult(fired=False, reasons=reasons)

    return TaintVerdictResult(
        fired=True, confidence="provisional", provenance="inferred",
        tainted_sinks=tuple(fired), reasons=reasons)
