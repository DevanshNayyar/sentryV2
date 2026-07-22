"""
Doc 21 §8.5 / §11 — spine.template-fixture: THE proving slice.

A polyglot TWO-service scan that proves cross-service reachable-vulnerable-dependency
across a LANGUAGE boundary, both polarities, JVM-free. It is the in-memory shadow of a
real polyglot scan exactly as `collectors/correlate_fixture` shadows the Python adapter and
`collectors/joern_adapter` shadows a captured Joern export — every node/edge is a
below-the-Wall FACT emitted through `collectors/framework.py` (normalize-before-write,
SchemaConformanceError enforced), and the REAL `Correlator` (collectors/correlate.py) draws
the four correlation edges over it. This module writes NO Finding and decides NO verdict —
FIRE/SILENT is the output of the deterministic cross-service verdict query
(`verdict/xservice_reachable_vulnerable_dependency.decide`, already hand-verified as
spine.verdict-xservice), above the Wall (CLAUDE.md §0).

THE POLYGLOT SLICE (what makes unit 7 different from unit 6, which was Python-only):

    Service A  "web"      primary_language = go      (a Go net/http front-end; the
                                                      Joern Go frontend is the real source,
                                                      this fixture is its JVM-free shadow)
        EntryPoint(exposed) -ENTERS_AT-> web.main.HandleCheckout
            -CONTAINS_CALL-> CpgCall(http.Post "/charge")   <-- the outbound client call,
                                                                 channel recovered by the
                                                                 xsvc.http detector
                  |  the Correlator matches the recovered channel to B's Endpoint by
                  |  channel_id and draws exactly one inferred CALLS_ENDPOINT
                  v
    Service B  "billing"  primary_language = python  (a Flask service reaching yaml.load)
        Endpoint(POST /charge) -ROUTES_TO-> billing.app.charge
            -CONTAINS_CALL-> CpgCall(yaml.load) -RESOLVES_TO-> CpgMethod(yaml…load = SINK)

The reaching walk STARTS at the Go service's exposed EntryPoint and can only reach the
Python sink ACROSS the service boundary, so the cross-LANGUAGE reachability question is
isolated to the two edges the Correlator decides (CALLS_ENDPOINT + ROUTES_TO) plus the sink
identity in service B — the same "vary exactly one hop" control the Joern-adapter proof uses.

BOTH POLARITIES (CLAUDE.md §1.4) — varied by exactly one hop, the resolved sink method:

  FIRE   (known-bad): billing.app.charge reaches `yaml.load` (short name `load` in module
                      `yaml`). Matching channel -> the boundary IS crossed -> the vulnerable
                      sink is reached across the Go->Python boundary. Cross-service
                      reachable-vulnerable-dependency. Capped to `provisional` (the crossing's
                      CALLS_ENDPOINT is inferred — INV-XSERVICE-CAP), never `strict`.
  SILENT (known-safe / PATCHED): the ONLY change is billing.app.charge reaches
                      `yaml.safe_load` (short name `safe_load` != `load`). The channel still
                      matches, so the boundary is STILL crossed and CALLS_ENDPOINT/ROUTES_TO
                      are STILL drawn — but the reached method is not the vulnerable sink, so
                      the verdict stays SILENT.

Choosing the PATCHED silent (rather than unit 6's channel-mismatch silent) is deliberate: it
holds the whole cross-language crossing FIXED and varies only the sink's short name, so the
FIRE/SILENT split is attributable to sink identity ACROSS the boundary — the property unit 6
does not exercise. A verdict that ignored the sink's short name would fire on the patched
build and FAIL the SILENT case; a verdict that never crossed the boundary would fail FIRE.

Run:  python3 collectors/template_fixture.py    (exit 0 iff both polarities correct)
"""
from __future__ import annotations

import os
import sys

# Make the module importable bare from the tests (pytest pythonpath already puts collectors/
# on sys.path) AND runnable as a script that self-checks through the real verdict query.
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "verdict"))

import framework as fw
from correlate import Correlator

# ---- fixed identities / the discriminating hop --------------------------------------
SERVICE_WEB = "svc-web"            # the Go front-end (service A)
SERVICE_BILLING = "svc-billing"    # the Python billing service (service B, reaches the sink)

# The channel matches in BOTH polarities — the boundary is always crossed; the SILENT case
# is the PATCHED sink, not a channel mismatch (see module docstring).
ENDPOINT_CHANNEL = "POST /charge"        # billing's exposed endpoint (the target channel)
OUTBOUND_CHANNEL = "POST /charge"        # web's recovered outbound channel -> matches

# Gold-case sink convention (fixtures/pyyaml_gold/expected.json): a reached CpgMethod whose
# short name is `load` in module `yaml`. The PATCHED build swaps in `safe_load`.
_SINK_MODULE = "yaml"
_SINK_FUNCTION = "load"
_FIRE_SINK_NAME = "load"
_SILENT_SINK_NAME = "safe_load"          # patched: short name != `load` -> not the sink
_SINK_FQN_FMT = "yaml.py:<module>.{name}"

# The populate scan the read-only neo4j twin (test_polyglot_fixture_crossing_is_in_graph)
# targets. FIRE 2-service scan, so the crossing is non-vacuous in-graph once populated.
FIRE_SCAN = "spine-polyglot-fire"
FIRE_COMMIT = "p01yg10tf1re"


def _uid(*parts) -> str:
    return "|".join(str(p) for p in parts)


def _sink_name(polarity: str) -> str:
    return _FIRE_SINK_NAME if polarity == "fire" else _SILENT_SINK_NAME


def _base_graph(scan: str, commit: str, polarity: str) -> tuple[list, list, dict]:
    """The two per-service canonical subgraphs (Go web + Python billing) + the L4 inventory
    the Correlator consumes. Identical across polarities EXCEPT the resolved sink method's
    short name (load vs safe_load). Built through framework.py so every node/edge is
    schema-validated at emit time. Returns (nodes, edges, inventory)."""
    nodes: list = []
    edges: list = []
    sink_name = _sink_name(polarity)
    sink_fqn = _SINK_FQN_FMT.format(name=sink_name)

    # ---- Service A: web — a GO net/http front-end (calls billing over HTTP) ----
    # primary_language='go' is what makes this the polyglot slice. The Go frontend's Joern
    # export is the real source; here it is normalized to the SAME canonical labels.
    web = fw.Collector(scan, commit, service_id=SERVICE_WEB)
    web_img = _uid(scan, "IMAGE", "registry/web")
    web.emit_node("Image", {"uid": web_img, "image_ref": "registry/web@sha256:9ab",
                            "base_image": "golang:1.22-alpine", "provenance": "declared"})
    web.emit_node("Service", {"name": "web", "primary_language": "go",
                              "framework": "net/http", "root_path": "services/web",
                              "provenance": "declared"})
    web_file = _uid(scan, "FILE", "services/web/main.go")
    web.emit_node("CpgFile", {"uid": web_file, "cpg_type": "FILE",
                              "file_path": "services/web/main.go", "provenance": "proven"})
    web.emit_node("CpgMethod", {"full_name": "web.main.HandleCheckout",
                                "name": "HandleCheckout", "cpg_type": "METHOD",
                                "is_external": False, "provenance": "proven"})
    web_ep = _uid(scan, "ENTRYPOINT", "web.main.HandleCheckout")
    web.emit_node("EntryPoint", {"uid": web_ep, "kind": "http",
                                 "method_full_name": "web.main.HandleCheckout",
                                 "exposure": "exposed", "provenance": "declared"})
    web_call = _uid(scan, "CALL", "services/web/main.go", 31, 8)
    web.emit_node("CpgCall", {
        "uid": web_call, "cpg_type": "CALL", "method_full_name": "net/http.Post",
        "dispatch": "DYNAMIC_DISPATCH", "line": 31, "column": 8,
        "code": 'http.Post(base+"/charge", "application/json", body)',
        "provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})    # -> inferred
    web.emit_edge("ENTERS_AT", "EntryPoint", {"scan_id": scan, "uid": web_ep},
                  "CpgMethod", {"scan_id": scan, "full_name": "web.main.HandleCheckout"},
                  {"provenance": "declared"})
    web.emit_edge("CONTAINS_CALL",
                  "CpgMethod", {"scan_id": scan, "full_name": "web.main.HandleCheckout"},
                  "CpgCall", {"scan_id": scan, "uid": web_call}, {"provenance": "proven"})
    nodes += web.nodes
    edges += web.edges

    # ---- Service B: billing — a PYTHON Flask service (POST /charge -> charge -> yaml sink) ----
    billing = fw.Collector(scan, commit, service_id=SERVICE_BILLING)
    billing_img = _uid(scan, "IMAGE", "registry/billing")
    billing.emit_node("Image", {"uid": billing_img, "image_ref": "registry/billing@sha256:bcd",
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
    # The reached library method — `yaml.load` (FIRE) or `yaml.safe_load` (SILENT/patched).
    billing.emit_node("CpgMethod", {"full_name": sink_fqn, "name": sink_name,
                                    "cpg_type": "METHOD", "is_external": True,
                                    "provenance": "proven"})
    billing_call = _uid(scan, "CALL", "services/billing/app.py", 44, 11)
    billing.emit_node("CpgCall", {
        "uid": billing_call, "cpg_type": "CALL", "method_full_name": sink_fqn,
        "dispatch": "DYNAMIC_DISPATCH", "line": 44, "column": 11,
        "code": f"yaml.{sink_name}(payload)",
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
                      "CpgMethod", {"scan_id": scan, "full_name": sink_fqn},
                      {"provenance": fw.dispatch_to_provenance("DYNAMIC_DISPATCH")})
    nodes += billing.nodes
    edges += billing.edges

    # ---- the L4 inventory the Correlator consumes (INTERFACES I4) ----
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
            {"uid": web_file, "file_path": "services/web/main.go"},
            {"uid": billing_file, "file_path": "services/billing/app.py"},
        ],
        "endpoints": [
            {"uid": ep_uid, "channel_id": ENDPOINT_CHANNEL,
             "handler_full_name": "billing.app.charge", "static_binding": True},
        ],
        "outbound_calls": [
            {"call_uid": web_call, "channel_id": OUTBOUND_CHANNEL},   # matches -> crosses
        ],
    }
    return nodes, edges, inventory


def build(polarity: str, scan: str = FIRE_SCAN, commit: str = FIRE_COMMIT) -> dict:
    """Build the polyglot two-service graph and run the REAL Correlator over its inventory.
    Returns {batch, corr_edges, counts} — the combined nodes+edges for the walk plus the
    correlator's own edges. `polarity` in {'fire','silent'} (silent == patched sink)."""
    nodes, base_edges, inventory = _base_graph(scan, commit, polarity)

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


def service_languages() -> set[str]:
    """The primary_language of the two Services — read off the ACTUALLY emitted Service
    nodes (never a hand-asserted constant), so a mislabelled service is reflected here.
    MUST include both 'python' and 'go': the cross-language requirement (Doc 21 §11)."""
    built = build("fire")
    return {n.props["primary_language"]
            for n in built["batch"]["nodes"]
            if n.label == "Service" and n.props.get("primary_language")}


def populate(driver, scan: str = FIRE_SCAN, commit: str = FIRE_COMMIT) -> dict:
    """Write the FIRE 2-service scan (incl. the correlator's CALLS_ENDPOINT/ROUTES_TO
    crossing) into sentry-system through the store layer, so the read-only neo4j twin
    becomes non-vacuous. The caller's `driver` must be a collector_role session (the Wall,
    write side — never admin). Idempotent (MERGE-on-NODE-KEY). Returns the written batch."""
    import system_store as ss
    built = build("fire", scan=scan, commit=commit)
    ss.write_batch(driver, built["batch"])
    return built["batch"]


# ---- standalone self-check: both polarities through the REAL verdict query ----------
def _run() -> list[dict]:
    import xservice_reachable_vulnerable_dependency as xv
    results = []
    for polarity, expected in [("fire", True), ("silent", False)]:
        built = build(polarity)
        r = xv.decide(built["batch"]["edges"], _SINK_MODULE, _SINK_FUNCTION, vulnerable=True)
        results.append({
            "polarity": polarity, "expected_fired": expected, "actual_fired": r.fired,
            "pass": r.fired == expected, "confidence": r.confidence, "sink": r.sink_fqn,
            "calls_endpoint": built["counts"].get("CALLS_ENDPOINT", 0),
            "routes_to": built["counts"].get("ROUTES_TO", 0),
        })
    return results


def main() -> int:
    results = _run()
    langs = service_languages()
    ok = all(r["pass"] for r in results) and {"python", "go"} <= langs
    print(f"{'POLARITY':8} {'EXPECT':7} {'ACTUAL':7} {'CONF':12} {'CE':>3} {'RT':>3}  sink")
    print("-" * 78)
    for r in results:
        mark = "OK " if r["pass"] else "XX "
        print(f"[{mark}]{r['polarity']:7} "
              f"{'FIRE' if r['expected_fired'] else 'SILENT':7} "
              f"{'FIRE' if r['actual_fired'] else 'SILENT':7} "
              f"{str(r['confidence']):12} {r['calls_endpoint']:3} {r['routes_to']:3}  "
              f"{r['sink'] or ''}")
    print(f"\nservice_languages() = {sorted(langs)}   "
          f"(python+go crossing: {'yes' if {'python', 'go'} <= langs else 'NO'})")
    print("BOTH-POLARITY RESULT:",
          "PASS — FIRE reaches yaml.load across the Go->Python boundary; "
          "PATCHED yaml.safe_load stays SILENT" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
