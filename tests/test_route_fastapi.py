"""G-ROUTE-FASTAPI — FastAPI @app.post/@router.get -> Endpoint (INV-REACH-POS/NEG).

collectors/route_fastapi.py::detect_routes emits an Endpoint for each FastAPI route decorator. Both
polarities: @app.post('/charge') -> one POST /charge endpoint; a non-route call -> none. RED until
built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_fastapi  # built by route.fastapi — RED until then

_ROUTE = {"method_full_name": "fastapi.FastAPI.post",
          "code": "@app.post('/charge')", "handler_full_name": "app.charge"}


def test_fastapi_detects_route():
    one_endpoint(route_fastapi.detect_routes([_ROUTE]), "/charge", "POST")


def test_fastapi_silent_on_non_route():
    assert route_fastapi.detect_routes([NON_ROUTE_CALL]) == []


def test_fastapi_both_polarities_required():
    r, n = route_fastapi.detect_routes([_ROUTE]), route_fastapi.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
