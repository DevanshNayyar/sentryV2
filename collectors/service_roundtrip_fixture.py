"""The canonical service-partition round-trip batch (Doc 21 s8.1-8.3, draft.5).

The universal-collector analogue of p2_roundtrip_fixture: a tiny, schema-conformant
slice of a MULTI-SERVICE scan — ONE scan_id holding TWO services (web + billing) — built
THROUGH the framework so it exercises exactly what spine.service-id must get right:
  * the service_id STAMPING helper (framework.py service_id_applies): Service/Endpoint/
    Observation are emitted WITHOUT service_id in their props and the framework stamps it
    from the collector's service binding, so a re-read proves the third partition
    dimension (Doc 21 s8.1) actually landed — never a repeated literal;
  * the store MERGE templates for all 4 new nodes (Service/Endpoint/Image/Observation)
    and all 5 new edges (SERVICE_IN_IMAGE/FILE_IN_SERVICE/EXPOSES_ENDPOINT/ROUTES_TO/
    CALLS_ENDPOINT), driven by the schema-native generic store (system_store.py).

Shared by:
  * scripts/populate_service_partition.sh — writes the persistent partition into
    sentry-system AS collector_user (the Wall, write side), and
  * the spine.service-id both-polarity proof (SILENT: this conformant batch round-trips
    with scan_id + service_id present on every service-layer node; FIRE: a service-layer
    node that OMITS the partition key is rejected by the NODE KEY constraint),
so the persisted shape and the asserted shape cannot drift apart.

THE WALL (CLAUDE.md s0): every record here is a below-the-Wall FACT. The one
CALLS_ENDPOINT edge is HAND-DRAWN to exercise the store template — deciding WHICH call
matches WHICH endpoint by channel_id is the correlator's job (spine.correlate), not this
fixture's. It writes no Finding and decides no verdict.

It is NOT a collector; it is the minimal honest batch that proves the service partition
and the new-surface write/read layer round-trip a conformant fact.
"""
from __future__ import annotations

import framework as fw

# Two services in ONE scan — the whole point of service_id: (scan_id, service_id) is the
# Service NODE KEY, so two services with the SAME scan_id are two DISTINCT nodes.
SERVICE_WEB = "svc-web"
SERVICE_BILLING = "svc-billing"
CHANNEL = "POST /charge"   # the channel_id the cross-service call is matched on (v2 heuristic)


def _uid(*parts) -> str:
    """A deterministic uid for the new-surface nodes that have no natural key (Doc 2
    s5.3 spirit): same inputs -> same uid, so a re-scan MERGEs and never duplicates."""
    return fw.synthesize_uid(*parts) if len(parts) == 6 else "|".join(str(p) for p in parts)


def build_batch(scan_id: str, commit_sha: str) -> dict:
    """A framework batch spanning two service_ids in one scan_id partition. Returns the
    combined {nodes, edges}. service_id is STAMPED (not passed) on the service-layer
    nodes, so reading them back is the proof the helper works."""
    nodes, edges = [], []

    # =====================================================================
    # Service A — web (an EXPOSED front-end that calls billing over HTTP).
    # A collector BOUND to svc-web: service_id is stamped, never repeated.
    # =====================================================================
    web = fw.Collector(scan_id=scan_id, commit_sha=commit_sha, service_id=SERVICE_WEB)

    web_img_uid = _uid(scan_id, "IMAGE", "registry/web", 0, 0, "web@digest")
    web.emit_node("Image", {                       # Image is EXEMPT from service_id (aggregate)
        "uid": web_img_uid, "image_ref": "registry/web@sha256:aaa",
        "base_image": "python:3.12-slim", "provenance": "declared"})

    web.emit_node("Service", {                     # NO service_id here -> framework stamps svc-web
        "name": "web", "primary_language": "python", "framework": "flask",
        "root_path": "services/web", "provenance": "declared"})

    web_file_uid = _uid(scan_id, "FILE", "services/web/app.py", 0, 0, "")
    web.emit_node("CpgFile", {
        "uid": web_file_uid, "cpg_type": "FILE", "file_path": "services/web/app.py",
        "provenance": "proven"})

    web.emit_node("CpgMethod", {
        "full_name": "web.app.handle_checkout", "name": "handle_checkout",
        "cpg_type": "METHOD", "is_external": False, "provenance": "proven"})

    web_call_uid = _uid(scan_id, "CALL", "services/web/app.py", 22, 4,
                        "requests.post('/charge', json=body)")
    web.emit_node("CpgCall", {
        "uid": web_call_uid, "cpg_type": "CALL", "method_full_name": "requests.post",
        "dispatch": "DYNAMIC_DISPATCH",
        "provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})   # -> 'inferred'

    web_obs_uid = _uid(scan_id, SERVICE_WEB, "obs", "outbound_http")
    web.emit_node("Observation", {                 # optional service_id -> framework stamps svc-web
        "uid": web_obs_uid, "kind": "suspected_sink",
        "subject_uid": web_call_uid, "summary": "outbound HTTP client call",
        "provenance": "inferred"})                 # escape-hatch: never 'proven'

    # containment edges within web (service_id references the STAMPED value)
    web.emit_edge("SERVICE_IN_IMAGE",
                  "Service", {"scan_id": scan_id, "service_id": SERVICE_WEB},
                  "Image", {"scan_id": scan_id, "uid": web_img_uid},
                  {"provenance": "declared"})
    web.emit_edge("FILE_IN_SERVICE",
                  "CpgFile", {"scan_id": scan_id, "uid": web_file_uid},
                  "Service", {"scan_id": scan_id, "service_id": SERVICE_WEB},
                  {"provenance": "declared"})

    nodes += web.nodes
    edges += web.edges

    # =====================================================================
    # Service B — billing (exposes POST /charge; the target of the x-service call).
    # A collector BOUND to svc-billing.
    # =====================================================================
    billing = fw.Collector(scan_id=scan_id, commit_sha=commit_sha, service_id=SERVICE_BILLING)

    billing.emit_node("Service", {                 # NO service_id here -> framework stamps svc-billing
        "name": "billing", "primary_language": "python", "framework": "flask",
        "root_path": "services/billing", "provenance": "declared"})

    billing.emit_node("CpgMethod", {               # the handler the endpoint routes to
        "full_name": "billing.app.charge", "name": "charge",
        "cpg_type": "METHOD", "is_external": False, "provenance": "proven"})

    ep_uid = _uid(scan_id, SERVICE_BILLING, "endpoint", CHANNEL)
    billing.emit_node("Endpoint", {                # NO service_id here -> framework stamps svc-billing
        "uid": ep_uid, "kind": "http", "channel_id": CHANNEL,
        "http_method": "POST", "route": "/charge",
        "exposure": "exposed", "provenance": "declared"})

    # service-side wiring: billing exposes the endpoint, which routes to its handler
    billing.emit_edge("EXPOSES_ENDPOINT",
                      "Service", {"scan_id": scan_id, "service_id": SERVICE_BILLING},
                      "Endpoint", {"scan_id": scan_id, "uid": ep_uid},
                      {"provenance": "declared"})
    billing.emit_edge("ROUTES_TO",                 # static route table -> proven
                      "Endpoint", {"scan_id": scan_id, "uid": ep_uid},
                      "CpgMethod", {"scan_id": scan_id, "full_name": "billing.app.charge"},
                      {"provenance": "proven"})

    nodes += billing.nodes
    edges += billing.edges

    # =====================================================================
    # THE CROSS-SERVICE EDGE (hand-drawn to exercise the store template; the real
    # channel-id matcher is spine.correlate). web's outbound call -> billing's endpoint,
    # matched on channel_id. ALWAYS inferred in v2 (caps x-service findings at provisional).
    # =====================================================================
    xsvc = fw.Collector(scan_id=scan_id, commit_sha=commit_sha)
    xsvc.emit_edge("CALLS_ENDPOINT",
                   "CpgCall", {"scan_id": scan_id, "uid": web_call_uid},
                   "Endpoint", {"scan_id": scan_id, "uid": ep_uid},
                   {"channel_id": CHANNEL, "provenance": "inferred"})
    edges += xsvc.edges

    return {"nodes": nodes, "edges": edges}
