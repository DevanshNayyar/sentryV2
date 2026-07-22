"""
Doc 21 §7 L4 — gRPC cross-service channel-recovery detector (xsvc.grpc unit).

The gRPC twin of `xsvc_http`. Where the HTTP detector recovers the `"<METHOD> <route>"`
channel a client call targets, this recovers the gRPC channel_id a stub call targets —
the fully-qualified rpc `"<package.Service>/<Method>"` (the wire `:path`, minus the
leading slash). The Correlator (`collectors/correlate.py::correlate_calls`) then draws the
cross-service `CALLS_ENDPOINT` edge iff a call's recovered channel equals an Endpoint's
(Doc 21 §7), letting the flagship reachability walk cross the boundary with no new
traversal logic.

It is a pure detector — it returns inert channel strings and writes NOTHING (no node, no
edge, and NEVER a Finding — CLAUDE.md §0). The graph write is the Correlator's job, through
`framework.py` (normalize-before-write). Keeping recovery separate from emission is what lets
ONE Correlator stitch every protocol's channels with no per-protocol write logic (I4).

Why recovery needs BOTH the stub call AND its endpoint binding (the unit's task, verbatim:
"recover gRPC channel_id (package.Service/Method) from stub call + endpoint"). A gRPC stub
call's source names ONLY the method: `stub.Charge(req)` yields `Charge`, never the package
or service — those live on the stub *type* (`BillingStub` -> `billing.Billing`) / the channel
the stub was built against. So neither half alone is the channel: the two signals are
recovered from two places and combined, and — crucially — the ONLY token that discriminates
one rpc from another (the method) is RECOVERED by parsing the actual call source, never read
off a pre-parsed field. Exactly as `xsvc_http` parses the verb+URL out of the client call
rather than trusting a `http_method`/`route` a caller might have pre-filled:
  * the OUTBOUND CALL supplies the invoked METHOD, parsed from the stub call `code`
    (`stub.Charge(req)` -> the callee's short name `Charge`);
  * the stub/channel BINDING (`target`) supplies the package.Service the stub is bound to
    (`billing.Billing/Charge` -> `billing.Billing`) — the part the call source cannot name.
The call is authoritative for the method: if a stale/mismatched `target` disagreed with what
the code actually calls, the recovered channel follows the code (`stub.Refund(...)` targeting
a `.../Charge` binding recovers `.../Refund`) — the honest reading of what rpc is invoked.

The ENDPOINT side is already a structured, recovered fact (a gRPC service/route detector
produced its `service` + `method`), so it reads them from its canonical fields. Both sides
are funneled through the ONE `_grpc_channel` normalizer, so "same package.Service/Method"
always produces byte-equal channel strings and "different rpc" always produces a mismatch.

A call whose `code` is not a recognizable method invocation, or whose binding yields no
service, recovers NO channel (returns None) — an honest absence that never matches, rather
than a guessed channel. `correlate_walk` treats a None channel as un-correlatable.

Both polarities (§1.4): a stub call on the SAME package.Service/Method as the endpoint
recovers the matching channel and FIRES across the boundary to the sink; a call to a
DIFFERENT rpc recovers a non-matching channel and stays SILENT. A constant-channel cheat
fails the SILENT case (it would match everything), which is exactly what the G-XSVC-GRPC
gate's rpc-mismatch polarity guards against; sabotaging the method-parse turns the SILENT
case into a false FIRE (RED), and sabotaging the service-parse breaks the FIRE case (RED) —
both recoveries are load-bearing.
"""
from __future__ import annotations

# gRPC channels that may be presented on either side of the recovery. A call `kind` is stamped
# by the inventory; `rpc` is the generic spelling and `grpc` the concrete one — both are honored,
# and an absent kind is tolerated (single-protocol scans). A non-gRPC kind recovers no channel.
_GRPC_KINDS = frozenset({"grpc", "rpc"})


def _grpc_channel(service: str | None, method: str | None) -> str | None:
    """The ONE gRPC channel_id builder used by BOTH sides: `"<package.Service>/<Method>"`.

    Normalizes to the wire `:path` minus its leading slash so a call and an endpoint compare
    byte-equal iff they name the same fully-qualified rpc. Strips any wrapping slashes and
    surrounding whitespace from each half. Returns None if either half is missing/empty, so an
    incomplete signal recovers no channel (an honest non-match) rather than a partial one.
    Funneling both sides here is what guarantees format agreement on a true match."""
    if service is None or method is None:
        return None
    svc = service.strip().strip("/").strip()
    meth = method.strip().strip("/").strip()
    if not svc or not meth:
        return None
    return f"{svc}/{meth}"


def _recover_method(code: str | None) -> str | None:
    """Recover the invoked rpc METHOD from a stub call's source (a `CpgCall.code`).

    The method is the callee's short name: `stub.Charge(req)` -> `Charge`,
    `self.billing_stub.Charge(request=r)` -> `Charge`. The package/service is deliberately NOT
    taken from here — the stub call source never names it. Returns None when `code` is not a
    call (no parenthesis), so a non-invocation recovers no channel."""
    if not code:
        return None
    open_paren = code.find("(")
    if open_paren == -1:
        return None
    callee = code[:open_paren].rpartition(".")[2].strip()
    return callee or None


def _recover_service(target: str | None) -> str | None:
    """Recover the package.Service from a stub/channel binding (`target`).

    Accepts the fully-qualified rpc path in any spelling the inventory may present it:
    `billing.Billing/Charge`, the wire form `/billing.Billing/Charge`, or a bare
    `billing.Billing` — in every case the service is the path MINUS a trailing `/<Method>`
    segment. The method half of `target` is discarded here; the method is recovered from the
    call `code` (the authoritative signal). Returns None for an empty binding."""
    if not target:
        return None
    path = target.strip().strip("/").strip()
    if not path:
        return None
    # Drop a trailing `/Method` segment if present; a bare `package.Service` has none.
    return path.rsplit("/", 1)[0] if "/" in path else path


def recover_call_channel(call: dict) -> str | None:
    """Recover the gRPC channel_id an outbound stub CpgCall targets.

    call: a canonical CpgCall dict (an outbound gRPC stub call) with `code` the call source
          and `target` the stub/channel binding it was made against, optionally `kind`.
    returns: `"<package.Service>/<Method>"` when the call is a recognizable stub invocation
             (method parsed from `code`) with a resolvable service binding (from `target`);
             None otherwise — an honest absence that never correlates, never a guessed channel.
    """
    if call.get("kind") not in (None, *_GRPC_KINDS):
        return None
    method = _recover_method(call.get("code", ""))
    service = _recover_service(call.get("target"))
    return _grpc_channel(service, method)


def recover_endpoint_channel(endpoint: dict) -> str | None:
    """Recover the gRPC channel_id an inbound Endpoint exposes, from its structured fields.

    endpoint: a recovered/declared gRPC Endpoint dict (a service/route detector already parsed
              it) with `service` (package.Service) and `method` (the rpc), optionally `kind`.
    returns: `"<package.Service>/<Method>"` — the SAME shape recover_call_channel produces, so
             a stub call and this endpoint correlate iff their package.Service AND method agree.
             None for a non-gRPC endpoint or one missing a service/method.
    """
    if endpoint.get("kind") not in (None, *_GRPC_KINDS):
        return None
    return _grpc_channel(endpoint.get("service"), endpoint.get("method"))
