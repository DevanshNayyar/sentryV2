"""
Doc 21 §7 — BOTH-POLARITY proof for the Correlator (collectors/correlate.py), JVM-free.

CLAUDE.md §1.4 demands both polarities: a known-bad that must FIRE and a known-safe that
must stay SILENT. This driver builds a tiny TWO-service scan — a `web` front-end (an
exposed HTTP client) and a `billing` service that exposes `POST /charge`, whose handler
reaches the vulnerable `yaml.load` sink — as canonical per-service subgraphs THROUGH
collectors/framework.py, then runs the REAL Correlator to add the four correlation edges,
then walks the combined graph exactly as the flagship verdict will:

    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall
        -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> CpgMethod -CONTAINS_CALL-> CpgCall
        -RESOLVES_TO-> CpgMethod(yaml.load = SINK)

The reachability walk STARTS at web's exposed EntryPoint, and billing's handler is
reachable ONLY across the service boundary — so the cross-service reachability question is
isolated to the ONE thing the correlator decides: does web's outbound call channel MATCH
billing's endpoint channel? That isolation is deliberate, the same "vary exactly one hop"
discipline the Joern-adapter proof uses.

  FIRE   (known-bad): web's outbound call recovers channel "POST /charge", which EQUALS
                      billing's endpoint channel -> the matcher draws exactly one
                      CALLS_ENDPOINT edge -> the walk crosses into billing.charge ->
                      reaches yaml.load. Cross-service sink REACHED.
  SILENT (known-safe): web's outbound call recovers channel "POST /refund", which matches
                      NO endpoint -> the matcher draws ZERO CALLS_ENDPOINT edges -> the
                      walk cannot cross the boundary -> the sink is unreachable.

One side alone proves nothing: a matcher that ALWAYS links would pass FIRE but fail
SILENT (over-linking); the SILENT case is what proves the channel match is real. The ONLY
difference between the two runs is the recovered channel string — every node and every
intra-service edge is identical — so the walk's FIRE/SILENT split is attributable to the
correlator's CALLS_ENDPOINT (and the ROUTES_TO it draws to continue into billing), nothing
else.

THE WALL (CLAUDE.md §0): every record here is a below-the-Wall FACT emitted via
framework.py; this driver writes no Finding and decides no verdict. FIRE/SILENT is a walk
over emitted edges — the in-memory shadow of the deterministic verdict query.

Run:  python3 collectors/correlate_fixture.py   (exit 0 iff both polarities correct)
"""
from __future__ import annotations

import sys

import framework as fw
from correlate import Correlator

# ---- fixed identities / the discriminating channels ----------------------------------
SERVICE_WEB = "svc-web"
SERVICE_BILLING = "svc-billing"

ENDPOINT_CHANNEL = "POST /charge"        # billing's exposed endpoint (the target channel)
FIRE_CHANNEL = "POST /charge"            # web recovers THIS -> matches -> FIRE
SILENT_CHANNEL = "POST /refund"          # web recovers THIS -> no match -> SILENT

# Gold-case sink convention (fixtures/pyyaml_gold/expected.json): a reached CpgMethod whose
# short name is `load` resolved in module `yaml`.
_SINK_MODULE = "yaml"
_SINK_FUNCTION = "load"
_SINK_FQN = "yaml.py:<module>.load"


def _uid(*parts) -> str:
    return "|".join(str(p) for p in parts)


def _base_graph(scan: str, commit: str, channel: str) -> tuple[list, list, dict]:
    """The two per-service canonical subgraphs (identical across polarities except the
    channel web recovers) + the L4 inventory the correlator consumes. Built through
    framework.py so every node/edge is schema-validated at emit time. Returns
    (nodes, edges, inventory)."""
    nodes: list = []
    edges: list = []

    # ---- Service A: web (exposed front-end; calls billing over HTTP) ----
    web = fw.Collector(scan, commit, service_id=SERVICE_WEB)
    web_img = _uid(scan, "IMAGE", "registry/web")
    web.emit_node("Image", {"uid": web_img, "image_ref": "registry/web@sha256:aaa",
                            "base_image": "python:3.12-slim", "provenance": "declared"})
    web.emit_node("Service", {"name": "web", "primary_language": "python",
                              "framework": "flask", "root_path": "services/web",
                              "provenance": "declared"})
    web_file = _uid(scan, "FILE", "services/web/app.py")
    web.emit_node("CpgFile", {"uid": web_file, "cpg_type": "FILE",
                              "file_path": "services/web/app.py", "provenance": "proven"})
    # An orphan file under NO service root — the correlator must draw it NO FILE_IN_SERVICE.
    orphan_file = _uid(scan, "FILE", "libs/util.py")
    web.emit_node("CpgFile", {"uid": orphan_file, "cpg_type": "FILE",
                              "file_path": "libs/util.py", "provenance": "proven"})
    web.emit_node("CpgMethod", {"full_name": "web.app.handle_checkout",
                                "name": "handle_checkout", "cpg_type": "METHOD",
                                "is_external": False, "provenance": "proven"})
    web_ep = _uid(scan, "ENTRYPOINT", "web.app.handle_checkout")
    web.emit_node("EntryPoint", {"uid": web_ep, "kind": "http",
                                 "method_full_name": "web.app.handle_checkout",
                                 "exposure": "exposed", "provenance": "declared"})
    web_call = _uid(scan, "CALL", "services/web/app.py", 22, 4)
    web.emit_node("CpgCall", {
        "uid": web_call, "cpg_type": "CALL", "method_full_name": "requests.post",
        "dispatch": "DYNAMIC_DISPATCH", "line": 22, "column": 4,
        "code": "requests.post('/charge', json=body)",
        "provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})    # -> inferred
    web.emit_edge("ENTERS_AT", "EntryPoint", {"scan_id": scan, "uid": web_ep},
                  "CpgMethod", {"scan_id": scan, "full_name": "web.app.handle_checkout"},
                  {"provenance": "declared"})
    web.emit_edge("CONTAINS_CALL",
                  "CpgMethod", {"scan_id": scan, "full_name": "web.app.handle_checkout"},
                  "CpgCall", {"scan_id": scan, "uid": web_call}, {"provenance": "proven"})
    nodes += web.nodes
    edges += web.edges

    # ---- Service B: billing (exposes POST /charge -> charge -> yaml.load) ----
    billing = fw.Collector(scan, commit, service_id=SERVICE_BILLING)
    billing_img = _uid(scan, "IMAGE", "registry/billing")
    billing.emit_node("Image", {"uid": billing_img, "image_ref": "registry/billing@sha256:bbb",
                                "base_image": "python:3.12-slim", "provenance": "declared"})
    billing.emit_node("Service", {"name": "billing", "primary_language": "python",
                                  "framework": "flask", "root_path": "services/billing",
                                  "provenance": "declared"})
    billing_file = _uid(scan, "FILE", "services/billing/app.py")
    billing.emit_node("CpgFile", {"uid": billing_file, "cpg_type": "FILE",
                                  "file_path": "services/billing/app.py", "provenance": "proven"})
    billing.emit_node("CpgMethod", {"full_name": "billing.app.charge", "name": "charge",
                                    "cpg_type": "METHOD", "is_external": False,
                                    "provenance": "proven"})
    billing.emit_node("CpgMethod", {"full_name": _SINK_FQN, "name": _SINK_FUNCTION,
                                    "cpg_type": "METHOD", "is_external": True,
                                    "provenance": "proven"})
    billing_call = _uid(scan, "CALL", "services/billing/app.py", 40, 11)
    billing.emit_node("CpgCall", {
        "uid": billing_call, "cpg_type": "CALL", "method_full_name": _SINK_FQN,
        "dispatch": "DYNAMIC_DISPATCH", "line": 40, "column": 11,
        "code": "yaml.load(payload)",
        "provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})
    ep_uid = _uid(scan, SERVICE_BILLING, "endpoint", ENDPOINT_CHANNEL)
    billing.emit_node("Endpoint", {"uid": ep_uid, "kind": "http",
                                   "channel_id": ENDPOINT_CHANNEL, "http_method": "POST",
                                   "route": "/charge", "exposure": "exposed",
                                   "provenance": "declared"})
    billing.emit_edge("EXPOSES_ENDPOINT",
                      "Service", {"scan_id": scan, "service_id": SERVICE_BILLING},
                      "Endpoint", {"scan_id": scan, "uid": ep_uid}, {"provenance": "declared"})
    billing.emit_edge("CONTAINS_CALL",
                      "CpgMethod", {"scan_id": scan, "full_name": "billing.app.charge"},
                      "CpgCall", {"scan_id": scan, "uid": billing_call}, {"provenance": "proven"})
    billing.emit_edge("RESOLVES_TO",
                      "CpgCall", {"scan_id": scan, "uid": billing_call},
                      "CpgMethod", {"scan_id": scan, "full_name": _SINK_FQN},
                      {"provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})
    nodes += billing.nodes
    edges += billing.edges

    # ---- the L4 inventory the correlator consumes (INTERFACES I4) ----
    inventory = {
        "services": [
            {"service_id": SERVICE_WEB, "root_path": "services/web"},
            {"service_id": SERVICE_BILLING, "root_path": "services/billing"},
        ],
        "images": [
            {"uid": web_img, "service_ids": [SERVICE_WEB]},
            {"uid": billing_img, "service_ids": [SERVICE_BILLING]},
        ],
        "files": [
            {"uid": web_file, "file_path": "services/web/app.py"},
            {"uid": billing_file, "file_path": "services/billing/app.py"},
            {"uid": orphan_file, "file_path": "libs/util.py"},   # under no service root
        ],
        "endpoints": [
            {"uid": ep_uid, "channel_id": ENDPOINT_CHANNEL,
             "handler_full_name": "billing.app.charge", "static_binding": True},
        ],
        "outbound_calls": [
            {"call_uid": web_call, "channel_id": channel},       # the discriminating input
        ],
    }
    return nodes, edges, inventory


def build_correlated(scan: str, commit: str, polarity: str) -> dict:
    """Build the base two-service graph and run the REAL Correlator over its inventory.
    Returns {batch, corr_edges, counts} — the combined edges for the walk plus the
    correlator's own edges (for provenance/count assertions)."""
    channel = FIRE_CHANNEL if polarity == "fire" else SILENT_CHANNEL
    nodes, base_edges, inventory = _base_graph(scan, commit, channel)

    corr = Correlator(scan, commit)
    corr.correlate(inventory)

    counts: dict[str, int] = {}
    for e in corr.edges:
        counts[e.rtype] = counts.get(e.rtype, 0) + 1
    return {
        "batch": {"nodes": nodes, "edges": base_edges + corr.edges},
        "corr_edges": corr.edges,
        "counts": counts,
    }


def reaches_sink(edges: list) -> tuple[bool, str | None]:
    """Walk the EMITTED edges from every exposed EntryPoint, stepping through the
    correlator's CALLS_ENDPOINT -> ROUTES_TO to cross the service boundary. Return
    (fired, sink_fullname). Sink = a reached CpgMethod with short name == _SINK_FUNCTION
    in module _SINK_MODULE."""
    enters: set = set()
    contains: dict = {}
    resolves: dict = {}
    calls_ep: dict = {}
    routes: dict = {}
    for e in edges:
        if e.rtype == "ENTERS_AT":
            enters.add(e.to_key["full_name"])
        elif e.rtype == "CONTAINS_CALL":
            contains.setdefault(e.from_key["full_name"], []).append(e.to_key["uid"])
        elif e.rtype == "RESOLVES_TO":
            resolves[e.from_key["uid"]] = e.to_key["full_name"]
        elif e.rtype == "CALLS_ENDPOINT":
            calls_ep.setdefault(e.from_key["uid"], []).append(e.to_key["uid"])
        elif e.rtype == "ROUTES_TO":
            routes.setdefault(e.from_key["uid"], []).append(e.to_key["full_name"])
    seen: set = set()
    stack = list(enters)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        if m.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in m:
            return True, m
        for uid in contains.get(m, []):
            callee = resolves.get(uid)
            if callee:
                stack.append(callee)
            for ep_uid in calls_ep.get(uid, []):        # cross the boundary here
                for handler in routes.get(ep_uid, []):
                    stack.append(handler)
    return False, None


_POLARITIES = [("fire", "FIRE"), ("silent", "SILENT")]


def run(scan: str = "xsvc-demo", commit: str = "deadbeef") -> list[dict]:
    results = []
    for polarity, expected in _POLARITIES:
        built = build_correlated(scan, polarity=polarity, commit=commit)
        fired, sink = reaches_sink(built["batch"]["edges"])
        actual = "FIRE" if fired else "SILENT"
        results.append({
            "polarity": polarity, "expected": expected, "actual": actual,
            "pass": actual == expected, "sink": sink,
            "calls_endpoint": built["counts"].get("CALLS_ENDPOINT", 0),
            "routes_to": built["counts"].get("ROUTES_TO", 0),
            "service_in_image": built["counts"].get("SERVICE_IN_IMAGE", 0),
            "file_in_service": built["counts"].get("FILE_IN_SERVICE", 0),
        })
    return results


def main() -> int:
    results = run()
    ok = all(r["pass"] for r in results)
    print(f"{'POLARITY':8} {'EXPECT':7} {'ACTUAL':7} {'CE':>3} {'RT':>3} {'SII':>3} {'FIS':>3}  sink")
    print("-" * 78)
    for r in results:
        mark = "OK " if r["pass"] else "XX "
        print(f"[{mark}]{r['polarity']:7} {r['expected']:7} {r['actual']:7} "
              f"{r['calls_endpoint']:3} {r['routes_to']:3} {r['service_in_image']:3} "
              f"{r['file_in_service']:3}  {r['sink'] or ''}")
    print("\nBOTH-POLARITY RESULT:",
          "PASS — matching channel FIRES across services, mismatch stays SILENT"
          if ok else "FAIL")
    print("(CE=CALLS_ENDPOINT  RT=ROUTES_TO  SII=SERVICE_IN_IMAGE  FIS=FILE_IN_SERVICE; "
          "FIS=2 excludes the orphan libs/util.py under no service root)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
