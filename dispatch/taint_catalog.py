"""dispatch/taint_catalog — the argument-sensitive TAINT catalog (Tier-2 Wall predicate).

Mirrors dispatch/sink_catalog: it judges, over a recorded call fact, which calls are taint
SOURCES (attacker-controlled input) and which are SINKS (with the dangerous argument index the
taint must reach to be dangerous). Matching is by the Tier-1 fqn candidate set (regex callee OR
the Joern method_full_name head), so Java instance/chained calls resolve. No verdict logic here
(the Wall) — the reachable_tainted_sink verdict conjoins this danger judgement with reachability
and the FLOWS_TO* flow; this module only says what a call IS.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TaintSinkSpec:
    dangerous_arg: int                              # the injection argument index (Joern: 0=receiver)
    sanitizer_fqns: frozenset = field(default_factory=frozenset)   # calls that neutralize the flow


# SOURCES + SINKS are assembled from per-language data files under dispatch/catalog_data/
# (blueprint §2). The import sits here, AFTER the TaintSinkSpec dataclass above is defined, so the
# data files can import it back without a circular-import failure; the aggregate lives in the leaf
# module catalog_data.taint, which does NOT import the sink side.
from dispatch.catalog_data.taint import SOURCES, SINKS  # noqa: E402  (deliberate late import)
# Param-source annotation catalog (spec 2026-07-07): re-exported here so the catalog layer has one
# public surface. The load-bearing reader is the adapter's collapse_flows (which imports the pure
# leaf directly to stay cycle-free); this re-export is for cohesion with SOURCES/SINKS.
from dispatch.catalog_data.param_sources import (  # noqa: E402
    SOURCE_ANNOTATIONS, SOURCE_ANNOTATION_NAMES)


def _candidates(call_record) -> set:
    """The fqn candidate set for a recorded call — the same multi-candidate set the sink catalog
    uses (dispatch/driver._fqn_candidates), passed on the record as ``fqns``."""
    fqns = call_record.get("fqns")
    if fqns:
        return set(fqns)
    return {call_record["fqn"]} if call_record.get("fqn") else set()


def is_source(call_record) -> bool:
    """True iff this call is a taint source under any of its fqn candidates."""
    return bool(_candidates(call_record) & SOURCES)


def sink_spec(call_record):
    """The TaintSinkSpec for this call if any candidate is a catalogued sink, else None."""
    for fqn in _candidates(call_record):
        if fqn in SINKS:
            return SINKS[fqn]
    return None
