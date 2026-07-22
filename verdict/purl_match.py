"""Sprint S2 — the purl-native vulnerability containment join (Design 5.6/B4,
Doc 5 sections 2-3). Reusable verdict-layer logic the S8/S9 verdict query calls.

THE WALL. This module READS two physical databases and computes a match BY VALUE;
it does NOT write the cross-store ``MATCHES_PURL`` edge. Materializing that edge is
the verdict transaction's job at S8 (as ``verdict_role``), not a collector's, and
Neo4j cannot store a relationship spanning two databases anyway (``Dependency``
lives in ``sentry-system``, ``AffectedRange`` in ``sentry-reference``). So the join
is computed here and returned as data; persistence is a separate, privileged step.

THE PREDICATE (schema ``MATCHES_PURL``): a ``Dependency`` matches an
``AffectedRange`` when ecosystem + package name are equal AND its version is in the
half-open range ``[introduced, fixed)``. Version ordering is ECOSYSTEM-CORRECT
(PEP 440 for PyPI) -- NOT string comparison, so ``5.10`` correctly orders ABOVE
``5.4``. The half-open upper bound is what makes the patched/backported version
fall OUT of range (the false-positive guard).

The CVE is reached by the reference-internal path
``AffectedRange <-AFFECTS_RANGE- OsvVuln -ALIASES_CVE-> Cve``, with NO ``Cpe`` /
``MATCHES_CPE`` involved -- the purl-native coverage the CPE mapping misses.

PROVENANCE follows the schema rule for the (future) edge: ``proven`` when the
version is orderable for the ecosystem, else ``inferred``. The result records it so
S8 stamps ``MATCHES_PURL`` correctly without re-deriving it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from packaging.version import InvalidVersion, Version

# Ecosystems whose version ordering is implemented here. PyPI (the gold case) uses
# PEP 440. Other ecosystems must add their comparator before a match is trusted; until
# then they are treated as non-orderable (-> provenance=inferred, never a silent match).
_PYPI_ECOSYSTEMS = {"pypi", "python"}


# ---------------------------------------------------------------------------
# Reads. Each runs against ONE physical database via a session already bound to
# it (the caller opens `driver.session(database=...)`), because the data plane is
# multiple physical DBs, not one.
# ---------------------------------------------------------------------------

# System side: declared dependencies in a scan partition.
READ_DEPENDENCIES = """
MATCH (d:Dependency {scan_id: $scan_id})
RETURN d.purl AS purl, d.ecosystem AS ecosystem, d.name AS name, d.version AS version
ORDER BY d.purl
"""

# Reference side, INTERNAL ONLY: each OSV record -> its affected ranges, and the
# CVE(s) it aliases. No Cpe, no MATCHES_CPE -- this is the purl-native path. When
# $snapshot_id is null the filter is bypassed (used by the gate's non-vacuity read);
# the verdict pins it to the Finding's reference_snapshot_id.
READ_AFFECTED_RANGES = """
MATCH (osv:OsvVuln)-[:AFFECTS_RANGE]->(ar:AffectedRange)
WHERE $snapshot_id IS NULL OR (osv.snapshot_id = $snapshot_id AND ar.snapshot_id = $snapshot_id)
OPTIONAL MATCH (osv)-[:ALIASES_CVE]->(cve:Cve)
  WHERE $snapshot_id IS NULL OR cve.snapshot_id = $snapshot_id
RETURN osv.osv_id AS osv_id, ar.uid AS uid, ar.ecosystem AS ecosystem,
       ar.package AS package, ar.introduced AS introduced, ar.fixed AS fixed,
       collect(DISTINCT cve.cve_id) AS cve_ids
ORDER BY osv_id, uid
"""


# ---------------------------------------------------------------------------
# Pure predicate + value-join (no DB; unit-testable in isolation).
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RangeResult:
    """Outcome of testing one version against one [introduced, fixed) range."""
    matched: bool
    orderable: bool  # False => version non-orderable for the ecosystem

    @property
    def provenance(self) -> str:
        # schema MATCHES_PURL: proven if the version is orderable, else inferred.
        return "proven" if self.orderable else "inferred"


@dataclass(frozen=True)
class PurlMatch:
    purl: str
    osv_id: str
    range_uid: str
    cve_ids: tuple[str, ...]
    provenance: str  # 'proven' | 'inferred' -- the provenance the MATCHES_PURL edge will carry


def _norm_eco(eco: Optional[str]) -> str:
    return (eco or "").strip().lower()


def _norm_name(name: Optional[str]) -> str:
    # purl names are case-insensitive; OSV stores them normalized lowercase.
    return (name or "").strip().lower()


def parse_purl(purl: str) -> tuple[str, str, Optional[str]]:
    """``pkg:pypi/pyyaml@5.3.1`` -> ``('pypi', 'pyyaml', '5.3.1')``.

    Returns ``(ecosystem, name, version|None)`` with ecosystem + name normalized
    lowercase. A Dependency "joins by its own purl" (Design 5.6), so the purl is the
    source of truth for the join key. Qualifiers (``?...``) and subpath (``#...``)
    are stripped.
    """
    s = purl.strip()
    if s.startswith("pkg:"):
        s = s[len("pkg:"):]
    s = s.split("#", 1)[0].split("?", 1)[0]
    type_part, _, rest = s.partition("/")
    name_ver = rest.rsplit("/", 1)[-1]  # last path segment carries name@version
    name, _, version = name_ver.partition("@")
    return _norm_eco(type_part), _norm_name(name), (version or None)


def version_in_range(
    version: Optional[str],
    introduced: Optional[str],
    fixed: Optional[str],
    ecosystem: Optional[str],
) -> RangeResult:
    """Half-open containment ``[introduced, fixed)`` with ecosystem-correct ordering.

    ``introduced`` falsy / ``'0'`` => unbounded below; ``fixed`` falsy => unbounded
    above. The ``fixed`` version itself is EXCLUDED (a build pinned exactly to the
    fix is not vulnerable). Returns ``orderable=False`` (=> inferred, never a silent
    match) when the ecosystem ordering is not implemented or the version string is
    non-orderable for it.
    """
    if _norm_eco(ecosystem) not in _PYPI_ECOSYSTEMS:
        return RangeResult(matched=False, orderable=False)
    try:
        v = Version(version)
        lo = Version(introduced) if introduced not in (None, "") else None
        hi = Version(fixed) if fixed not in (None, "") else None
    except (InvalidVersion, TypeError):
        return RangeResult(matched=False, orderable=False)
    if lo is not None and v < lo:
        return RangeResult(matched=False, orderable=True)
    if hi is not None and v >= hi:  # half-open: fixed boundary excluded
        return RangeResult(matched=False, orderable=True)
    return RangeResult(matched=True, orderable=True)


def join(dependencies: list[dict], affected_ranges: list[dict]) -> list[PurlMatch]:
    """Value-join (no DB). For each dependency in range of an affected range (by
    ecosystem + package + version-in-``[introduced, fixed)``), emit a ``PurlMatch``
    carrying the CVE(s) reached via the reference-internal ``ALIASES_CVE`` path."""
    out: list[PurlMatch] = []
    for d in dependencies:
        eco, name, ver = parse_purl(d.get("purl", ""))
        eco = eco or _norm_eco(d.get("ecosystem"))   # node props as fallback
        name = name or _norm_name(d.get("name"))
        ver = ver or d.get("version")
        if ver is None:
            continue
        for ar in affected_ranges:
            if _norm_eco(ar.get("ecosystem")) != eco or _norm_name(ar.get("package")) != name:
                continue
            res = version_in_range(ver, ar.get("introduced"), ar.get("fixed"), ar.get("ecosystem"))
            if res.matched:
                out.append(PurlMatch(
                    purl=d["purl"],
                    osv_id=ar.get("osv_id"),
                    range_uid=ar.get("uid"),
                    cve_ids=tuple(c for c in ar.get("cve_ids", []) if c),
                    provenance=res.provenance,
                ))
    return out


# ---------------------------------------------------------------------------
# Convenience orchestrators that bind reads to sessions. This is the exact shape
# S8's verdict query calls (S8 then writes a MATCHES_PURL edge per match as
# verdict_role; S2 only computes and returns the matches).
# ---------------------------------------------------------------------------

def read_dependencies(system_session, scan_id: str) -> list[dict]:
    return [dict(r) for r in system_session.run(READ_DEPENDENCIES, scan_id=scan_id)]


def read_affected_ranges(reference_session, snapshot_id: Optional[str] = None) -> list[dict]:
    return [dict(r) for r in reference_session.run(READ_AFFECTED_RANGES, snapshot_id=snapshot_id)]


def matches_for_scan(
    system_session,
    reference_session,
    scan_id: str,
    snapshot_id: Optional[str] = None,
) -> list[PurlMatch]:
    """Read both stores and compute the purl-native matches for one scan. No write."""
    deps = read_dependencies(system_session, scan_id)
    ranges = read_affected_ranges(reference_session, snapshot_id)
    return join(deps, ranges)
