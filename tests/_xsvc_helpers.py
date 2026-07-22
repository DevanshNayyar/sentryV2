"""Shared, immutable helper for the per-protocol xsvc gates (G-XSVC-<PROTO>).

NOT a test module (underscore prefix -> pytest does not collect it); lives in tests/ so it is
immutable to the fleet builder. Builds the SAME two-service shadow the spine correlate/template
fixtures use (canonical subgraphs through framework.py -> the REAL Correlator -> a walk that
crosses the boundary via CALLS_ENDPOINT/ROUTES_TO), parameterized by the two channel_ids.

The Correlator's channel matcher is protocol-AGNOSTIC (string equality on channel_id, see
collectors/correlate.py §7). The per-protocol UNIT work is channel RECOVERY: turning a client
call's rpc-path / topic / route literal AND the target endpoint definition into the SAME
channel_id when — and only when — they refer to the same destination. So each protocol gate
recovers both channels through its detector (RED until that detector module exists) and hands
them here; a matching pair FIRES across the boundary, a mismatch stays SILENT.
"""
from __future__ import annotations

import framework as fw
from correlate import Correlator

_SINK_MODULE = "yaml"
_SINK_FUNCTION = "load"
_SINK_FQN = "yaml.py:<module>.load"
SERVICE_WEB = "svc-web"
SERVICE_BILLING = "svc-billing"


def _uid(*parts) -> str:
    return "|".join(str(p) for p in parts)


def _base_graph(scan: str, commit: str, call_channel: str, endpoint_channel: str):
    """Two canonical per-service subgraphs + the L4 inventory. Identical across polarities
    except the two recovered channel_ids. web's exposed handler makes one outbound call;
    billing exposes one endpoint whose handler reaches yaml.load."""
    nodes: list = []
    edges: list = []
    web = fw.Collector(scan, commit, service_id=SERVICE_WEB)
    web_img = _uid(scan, "IMAGE", "registry/web")
    web.emit_node("Image", {"uid": web_img, "image_ref": "registry/web@sha256:aaa",
                            "base_image": "python:3.12-slim", "provenance": "declared"})
    web.emit_node("Service", {"name": "web", "primary_language": "python",
                              "framework": "grpc", "root_path": "services/web",
                              "provenance": "declared"})
    web_file = _uid(scan, "FILE", "services/web/app.py")
    web.emit_node("CpgFile", {"uid": web_file, "cpg_type": "FILE",
                              "file_path": "services/web/app.py", "provenance": "proven"})
    web.emit_node("CpgMethod", {"full_name": "web.app.handle_checkout",
                                "name": "handle_checkout", "cpg_type": "METHOD",
                                "is_external": False, "provenance": "proven"})
    web_ep = _uid(scan, "ENTRYPOINT", "web.app.handle_checkout")
    web.emit_node("EntryPoint", {"uid": web_ep, "kind": "rpc",
                                 "method_full_name": "web.app.handle_checkout",
                                 "exposure": "exposed", "provenance": "declared"})
    web_call = _uid(scan, "CALL", "services/web/app.py", 22, 4)
    web.emit_node("CpgCall", {
        "uid": web_call, "cpg_type": "CALL", "method_full_name": "client.call",
        "dispatch": "DYNAMIC_DISPATCH", "line": 22, "column": 4,
        "code": "client.call(req)",
        "provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})
    web.emit_edge("ENTERS_AT", "EntryPoint", {"scan_id": scan, "uid": web_ep},
                  "CpgMethod", {"scan_id": scan, "full_name": "web.app.handle_checkout"},
                  {"provenance": "declared"})
    web.emit_edge("CONTAINS_CALL",
                  "CpgMethod", {"scan_id": scan, "full_name": "web.app.handle_checkout"},
                  "CpgCall", {"scan_id": scan, "uid": web_call}, {"provenance": "proven"})
    nodes += web.nodes
    edges += web.edges

    billing = fw.Collector(scan, commit, service_id=SERVICE_BILLING)
    billing_img = _uid(scan, "IMAGE", "registry/billing")
    billing.emit_node("Image", {"uid": billing_img, "image_ref": "registry/billing@sha256:bbb",
                                "base_image": "python:3.12-slim", "provenance": "declared"})
    billing.emit_node("Service", {"name": "billing", "primary_language": "python",
                                  "framework": "grpc", "root_path": "services/billing",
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
        "dispatch": "DYNAMIC_DISPATCH", "line": 40, "column": 11, "code": "yaml.load(payload)",
        "provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})
    ep_uid = _uid(scan, SERVICE_BILLING, "endpoint", endpoint_channel)
    billing.emit_node("Endpoint", {"uid": ep_uid, "kind": "rpc",
                                   "channel_id": endpoint_channel, "http_method": "POST",
                                   "route": endpoint_channel, "exposure": "exposed",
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

    inventory = {
        "services": [{"service_id": SERVICE_WEB, "root_path": "services/web"},
                     {"service_id": SERVICE_BILLING, "root_path": "services/billing"}],
        "images": [{"uid": web_img, "service_ids": [SERVICE_WEB]},
                   {"uid": billing_img, "service_ids": [SERVICE_BILLING]}],
        "files": [{"uid": web_file, "file_path": "services/web/app.py"},
                  {"uid": billing_file, "file_path": "services/billing/app.py"}],
        "endpoints": [{"uid": ep_uid, "channel_id": endpoint_channel,
                       "handler_full_name": "billing.app.charge", "static_binding": True}],
        "outbound_calls": [{"call_uid": web_call, "channel_id": call_channel}],
    }
    return nodes, edges, inventory


def _reaches_sink(edges: list) -> bool:
    enters, contains, resolves, calls_ep, routes = set(), {}, {}, {}, {}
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
    seen, stack = set(), list(enters)
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        if m.rsplit(".", 1)[-1] == _SINK_FUNCTION and _SINK_MODULE in m:
            return True
        for uid in contains.get(m, []):
            callee = resolves.get(uid)
            if callee:
                stack.append(callee)
            for ep_uid in calls_ep.get(uid, []):
                for handler in routes.get(ep_uid, []):
                    stack.append(handler)
    return False


def correlate_walk(call_channel: str | None, endpoint_channel: str | None,
                   scan: str = "xsvc-proto", commit: str = "deadbeef") -> tuple[bool, dict]:
    """Build the shadow with the two recovered channels, run the REAL Correlator, walk.
    Returns (fired, correlator-edge-counts). A None channel (recovery failed) never matches."""
    nodes, base_edges, inv = _base_graph(scan, commit, call_channel, endpoint_channel)
    corr = Correlator(scan, commit)
    corr.correlate(inv)
    counts: dict[str, int] = {}
    for e in corr.edges:
        counts[e.rtype] = counts.get(e.rtype, 0) + 1
    return _reaches_sink(base_edges + corr.edges), counts
