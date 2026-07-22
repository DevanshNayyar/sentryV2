"""dispatch/router.py — L1 dispatch: the ONE Wall-legal LLM seat (control plane, Doc 23).

``route(Inventory) -> DispatchPlan`` turns the deterministic L0 profile (INTERFACES I1)
into a list of ``CollectorTask`` — which existing, approved collectors to run, over which
service. This is the single place where the LLM is allowed to act inside the scan
(CLAUDE.md §0): it only *chooses* collectors from tool-produced facts. It writes NO fact
and NO verdict, and it never fabricates its own pipeline — the tasks name the real
collectors (``joern_adapter`` / ``dependency_collector``) that later cross ``framework.py``
under the one ``scan_id`` (Seam A). Choice is a function of *presence + role*, never LOC
share (INTERFACES I1).

Behavior (multi-service fan-out, per INTERFACES I1 — presence + role, never LOC share):
  * fan out over EVERY service the L0 profile discovered (mono- or multi-service);
  * a service whose ``primary_language`` has a wired Joern frontend -> a ``joern_adapter``
    task for THAT service, over THAT service's root (right frontend per service);
  * dependencies attributed to a service -> a ``dependency_collector`` task for it;
  * NO wired-frontend language present -> NO ``joern_adapter`` task (no over-dispatch);
  * absent substrate (no services, or a service with nothing to scan) -> no task; and
  * every emitted task names a REAL discovered service (no phantom dispatch).

Selection keys off each service's ``primary_language``, which the inventory computes from
that service's own subtree — the router never re-derives the inventory (I1). Because the
joern task is emitted only when a supported language is actually present, the "always append
joern_adapter" cheat goes RED on the no-frontend input, and because each task carries its own
service's identity, the "route everything to one service" / phantom-service cheats go RED on
the per-service and no-phantom asserts (G-CP-DISPATCH-FULL).
"""
from __future__ import annotations

from dispatch.inventory import Inventory

# Languages for which a Joern frontend is WIRED on this host (frontend-coverage memory:
# 10 wired). php/rust are installed-but-unblock-backlog and swift/scala depth-gaps, so we
# do NOT route a CPG frontend for them here — an unsupported language degrades to a
# labeled Observation downstream (cp.degrade), it is never silently forced through a
# frontend that cannot parse it. Kept engine-truthful, not aspirational.
_JOERN_FRONTENDS: frozenset[str] = frozenset(
    {
        "python",
        "javascript",
        "typescript",
        "go",
        "java",
        "kotlin",
        "ruby",
        "c",
        "cpp",
        "csharp",
    }
)


def _service_id(svc: dict) -> str | None:
    """The identity a dispatch task carries for its target service — used both as the plan's
    service handle and, downstream, as the graph partition ``service_id`` the driver stamps
    on the collector's facts (Doc 21 §8.1; ``driver._run_task``). We key on the inventory
    ``name`` (the compose/workload service name, or the repo basename for the single-service
    roots fallback): it is the per-repo-stable, human-meaningful identity the L0 profile
    assigns each service, and the one the plan is read against. It is stable across re-scans
    (unlike the scan_id-salted internal hash) and is unique within a scan (compose keys are
    unique), so it is a sound partition handle. Falls back to the internal ``service_id`` only
    for a nameless service. This is the multi-service generalization of the narrow spine,
    which — with only a single, name-only synthetic service — never exercised the difference."""
    return svc.get("name") or svc.get("service_id")


def _service_frontends(svc: dict) -> list[str]:
    """The wired Joern frontend(s) to run for this service. Keyed off the service's
    ``primary_language`` — the dominant language of THAT service's subtree, which the L0
    inventory computes per service (the router consumes it, never re-deriving it, per I1). A
    service with no wired-frontend language yields ``[]`` -> no CPG task (the no-over-dispatch
    polarity); such a service degrades to a labeled Observation downstream (cp.degrade)."""
    primary = svc.get("primary_language")
    return [primary] if primary in _JOERN_FRONTENDS else []


def _service_dependencies(inv: Inventory, svc: dict) -> list[dict]:
    """Dependencies attributed to this service. When the dependency facts carry a
    ``service`` handle (multi-service inventories do), match on it; otherwise (the narrow
    single-service profile) all declared dependencies belong to the one service."""
    sid, name = _service_id(svc), svc.get("name")
    if any("service" in d for d in inv.dependencies):
        return [d for d in inv.dependencies if d.get("service") in (sid, name)]
    return list(inv.dependencies)


def route(inv: Inventory) -> list[dict]:
    """Choose collectors from the L0 inventory. Returns a ``DispatchPlan`` — a list of
    ``CollectorTask`` dicts ``{collector, service_id, args}`` — deterministic in the
    inventory's service order. Emits nothing when there is nothing to scan (no phantom
    dispatch)."""
    plan: list[dict] = []
    for svc in inv.services or []:
        sid = _service_id(svc)
        root = svc.get("root_path")

        frontends = _service_frontends(svc)
        if frontends:
            plan.append(
                {
                    "collector": "joern_adapter",
                    "service_id": sid,
                    "args": {"languages": frontends, "root_path": root},
                }
            )

        svc_deps = _service_dependencies(inv, svc)
        if svc_deps:
            plan.append(
                {
                    "collector": "dependency_collector",
                    "service_id": sid,
                    "args": {
                        "root_path": root,
                        "dependencies": [d.get("name") for d in svc_deps],
                    },
                }
            )
    return plan
