"""
Doc 21 §7 L4 — the Correlator: turn N per-service canonical subgraphs + the L0
inventory into ONE correlated graph by emitting the four correlation EDGES through
collectors/framework.py (normalize-before-write; a non-conformant record raises
SchemaConformanceError and never becomes a write). It writes NO nodes — the L0 inventory
and the per-language adapters already emitted Service/Image/Endpoint/CpgFile/CpgMethod/
CpgCall — and it writes NO Finding: deciding is the deterministic verdict query's job,
above the Wall (CLAUDE.md §0). The correlator only draws inert facts below it.

Four correlations (Doc 21 §7-8 — the exact edges this unit owns):

  containment
    SERVICE_IN_IMAGE  Service  -> Image     each service deployed in an image (from the
                                            deploy manifest -> declared, else inferred)
    FILE_IN_SERVICE   CpgFile  -> Service   each file whose path is under a service's
                                            root_path (repo layout -> declared, else inferred)
  service-side dispatch
    ROUTES_TO         Endpoint -> CpgMethod each endpoint bound to its handler method
                                            (proven iff the binding is a single static
                                            route-table entry, else inferred — Doc 21 §9)
  THE cross-service edge
    CALLS_ENDPOINT    CpgCall  -> Endpoint  an outbound client call in service A matched to
                                            the target Endpoint in service B by channel_id
                                            (URL path / topic / rpc method). ALWAYS inferred
                                            in v2 (channel-id string match is heuristic —
                                            Doc 21 §9), which deterministically caps any
                                            cross-service finding at provisional
                                            (INV-XSERVICE-CAP).

Modeling the cross-service hop FROM the CpgCall lets the existing reachability walk cross
the service boundary with NO new traversal logic (Doc 21 §7):

    EntryPoint -ENTERS_AT-> CpgMethod -CONTAINS_CALL-> CpgCall
        -CALLS_ENDPOINT-> Endpoint -ROUTES_TO-> CpgMethod -CONTAINS_CALL-> ... -> sink

continues in service B — the same ENTERS_AT / CONTAINS_CALL / RESOLVES_TO walk the flagship
verdict already runs, now with two extra edge kinds it steps through transparently.

Provenance is a FIXED function of the fact (Doc 21 §9 / Doc 2 §2.5), NEVER a model
judgement — the same discipline as framework.dispatch_to_provenance / bridge_provenance.

The channel_id a CpgCall targets is RECOVERED from the call (its literal URL/topic/rpc
argument) by the per-protocol detector (xsvc.http/grpc/kafka/...) — it is NOT a CpgCall
property and is never written onto the node (normalize-before-write, CLAUDE.md §4). The
core matcher here takes the recovered channel per outbound call and links it to an
Endpoint iff the channel strings are equal; over/under-linking is exactly what the
INV-XSERVICE-PROV both-polarity guards against.
"""
from __future__ import annotations

from framework import Collector

# Doc 21 §9 — the cross-service edge is ALWAYS inferred in v2 (channel-id string matching
# is a heuristic; `proven` is reserved for a v3 runtime trace that confirms the call
# actually crossed). This constant is what deterministically caps cross-service findings
# at `provisional` (INV-XSERVICE-CAP): the weakest edge on any cross-boundary path.
CALLS_ENDPOINT_PROVENANCE = "inferred"


def containment_provenance(from_manifest: bool) -> str:
    """SERVICE_IN_IMAGE / FILE_IN_SERVICE (Doc 21 §9): `declared` when the containment is
    read from a build manifest / the repo layout (the deterministic L0 inventory), else
    `inferred`. A fixed function of the fact, never a judgement."""
    return "declared" if from_manifest else "inferred"


def routes_to_provenance(static_single_binding: bool) -> str:
    """ROUTES_TO (Doc 21 §9): `proven` iff the handler binding resolves statically to
    exactly one method (a static route table), else `inferred` (a dynamic/reflective or
    ambiguous dispatch)."""
    return "proven" if static_single_binding else "inferred"


def _under(path: str, root: str) -> bool:
    """True iff `path` is inside directory `root` (exact file or a descendant). Trailing
    slashes normalized so 'services/web' owns 'services/web/app.py' but NOT
    'services/webhooks/x.py' (prefix match on a path boundary, never a raw substring)."""
    root = root.rstrip("/")
    if not root:
        return False
    return path == root or path.startswith(root + "/")


class Correlator(Collector):
    """L4 correlation. A `Collector` subclass: every edge goes through `emit_edge`, which
    validates endpoints + provenance against schema.json before the edge joins the batch.
    The correlator is deliberately NOT bound to a single `service_id` — its whole job is
    the cross-cutting stitch between services, so it references each node by its own key.
    """

    # ---- containment: SERVICE_IN_IMAGE + FILE_IN_SERVICE ----------------------------
    def correlate_containment(self, services: list[dict], images: list[dict],
                              files: list[dict]) -> int:
        """Draw the containment edges. Returns the number of edges drawn.

        services: [{service_id, root_path, from_manifest?}]
        images:   [{uid, service_ids: [service_id, ...], from_manifest?}]
        files:    [{uid, file_path}]   (CpgFile identities already emitted by the adapter)
        """
        drawn = 0
        svc_ids = {s["service_id"] for s in services}

        # SERVICE_IN_IMAGE — a service is deployed in an image (from the deploy manifest).
        for img in images:
            fm = img.get("from_manifest", True)
            for sid in img.get("service_ids", []):
                if sid not in svc_ids:
                    continue  # never link a service that isn't part of this scan
                self.emit_edge(
                    "SERVICE_IN_IMAGE",
                    "Service", {"scan_id": self.scan_id, "service_id": sid},
                    "Image", {"scan_id": self.scan_id, "uid": img["uid"]},
                    {"provenance": containment_provenance(fm)})
                drawn += 1

        # FILE_IN_SERVICE — attribute each file to the service whose root_path contains it.
        # Longest matching root wins so a nested service claims its own files, and a file
        # under NO service root gets NO edge (an honest absence, not a guess).
        roots = sorted(((s["root_path"], s) for s in services if s.get("root_path")),
                       key=lambda t: len(t[0]), reverse=True)
        for f in files:
            path = f["file_path"]
            owner = next((s for root, s in roots if _under(path, root)), None)
            if owner is None:
                continue
            self.emit_edge(
                "FILE_IN_SERVICE",
                "CpgFile", {"scan_id": self.scan_id, "uid": f["uid"]},
                "Service", {"scan_id": self.scan_id, "service_id": owner["service_id"]},
                {"provenance": containment_provenance(owner.get("from_manifest", True))})
            drawn += 1
        return drawn

    # ---- service-side dispatch: ROUTES_TO -------------------------------------------
    def correlate_routes(self, endpoints: list[dict]) -> int:
        """Bind each Endpoint to its handler CpgMethod. Returns edges drawn.

        endpoints: [{uid, handler_full_name, static_binding: bool}]  (+ channel_id, used
        only by the matcher below). `static_binding` decides ROUTES_TO provenance by the
        fixed Doc 21 §9 rule — it is a fact about the route table, not a judgement.
        """
        drawn = 0
        for ep in endpoints:
            handler = ep.get("handler_full_name")
            if handler is None:
                continue  # an endpoint whose handler is unresolved routes nowhere yet
            self.emit_edge(
                "ROUTES_TO",
                "Endpoint", {"scan_id": self.scan_id, "uid": ep["uid"]},
                "CpgMethod", {"scan_id": self.scan_id, "full_name": handler},
                {"provenance": routes_to_provenance(bool(ep.get("static_binding")))})
            drawn += 1
        return drawn

    # ---- THE cross-service edge: CALLS_ENDPOINT (the channel-id matcher) -------------
    def correlate_calls(self, outbound_calls: list[dict], endpoints: list[dict]) -> int:
        """The Doc 21 §7 channel-id matcher. Draw a CALLS_ENDPOINT edge from a CpgCall to
        an Endpoint iff the call's RECOVERED channel_id equals the Endpoint's channel_id.
        Returns edges drawn (0 when nothing matches — the SILENT polarity of INV-XSERVICE-PROV).

        outbound_calls: [{call_uid, channel_id}]  where channel_id is recovered from the
        call by the per-protocol detector, NOT read off the node.
        """
        by_channel: dict[str, list[dict]] = {}
        for ep in endpoints:
            by_channel.setdefault(ep["channel_id"], []).append(ep)
        drawn = 0
        for call in outbound_calls:
            channel = call["channel_id"]
            for ep in by_channel.get(channel, []):
                self.emit_edge(
                    "CALLS_ENDPOINT",
                    "CpgCall", {"scan_id": self.scan_id, "uid": call["call_uid"]},
                    "Endpoint", {"scan_id": self.scan_id, "uid": ep["uid"]},
                    {"channel_id": channel, "provenance": CALLS_ENDPOINT_PROVENANCE})
                drawn += 1
        return drawn

    # ---- convenience: run all four over one inventory bundle -------------------------
    def correlate(self, inventory: dict) -> dict:
        """Run all four correlations over one L4 input bundle (INTERFACES I4) and return
        the emitted batch. `inventory` keys: services, images, files, endpoints,
        outbound_calls (each optional; a missing key contributes no edges)."""
        services = inventory.get("services", [])
        endpoints = inventory.get("endpoints", [])
        self.correlate_containment(services, inventory.get("images", []),
                                   inventory.get("files", []))
        self.correlate_routes(endpoints)
        self.correlate_calls(inventory.get("outbound_calls", []), endpoints)
        return self.batch()
