"""Shared, immutable helper for per-framework route-detector gates (G-ROUTE-<FW>).

NOT a test module (underscore prefix). The route detector consumes canonical CpgCall dicts
(the SAME post-adapter form it sees in production) and emits endpoint dicts
{channel_id, http_method, route, handler_full_name}. Both polarities (§1.4): a framework route
REGISTRATION yields exactly one endpoint with the right route (+ method where the framework
carries one); a non-route call (present in every service) yields NONE — so a detector that
emitted an endpoint for any call would fail the SILENT case.
"""
from __future__ import annotations

# A call that is a route registration in NO framework -> the detector must yield no endpoint.
NON_ROUTE_CALL = {"method_full_name": "logging.Logger.info",
                  "code": "logger.info('charged %s', order_id)",
                  "handler_full_name": "app.charge"}


def one_endpoint(eps: list, route: str, method: str | None = None) -> dict:
    assert len(eps) == 1, f"expected exactly one detected endpoint, got {eps!r}"
    ep = eps[0]
    assert ep.get("route") == route, f"route {ep.get('route')!r} != {route!r}"
    if method is not None:
        assert (ep.get("http_method") or "").upper() == method, \
            f"http_method {ep.get('http_method')!r} != {method!r}"
    return ep
