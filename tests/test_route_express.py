"""G-ROUTE-EXPRESS — Express/NestJS app.post -> Endpoint (INV-REACH-POS/NEG).

collectors/route_express.py::detect_routes emits an Endpoint for each Express route registration.
Both polarities: app.post('/charge', handler) -> one POST /charge endpoint; a non-route call -> none.
RED until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_express  # built by route.express — RED until then

_ROUTE = {"method_full_name": "express.Application.post",
          "code": "app.post('/charge', chargeHandler)", "handler_full_name": "chargeHandler"}


def test_express_detects_route():
    one_endpoint(route_express.detect_routes([_ROUTE]), "/charge", "POST")


def test_express_silent_on_non_route():
    assert route_express.detect_routes([NON_ROUTE_CALL]) == []


def test_express_both_polarities_required():
    r, n = route_express.detect_routes([_ROUTE]), route_express.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
