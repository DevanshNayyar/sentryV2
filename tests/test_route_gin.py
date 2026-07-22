"""G-ROUTE-GIN — Go gin/echo/net-http -> Endpoint (INV-REACH-POS/NEG).

collectors/route_gin.py::detect_routes emits an Endpoint for each gin router registration. Both
polarities: r.POST("/charge", chargeHandler) -> one POST /charge endpoint; a non-route call -> none.
RED until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_gin  # built by route.gin — RED until then

_ROUTE = {"method_full_name": "github.com/gin-gonic/gin.RouterGroup.POST",
          "code": "r.POST(\"/charge\", chargeHandler)", "handler_full_name": "main.chargeHandler"}


def test_gin_detects_route():
    one_endpoint(route_gin.detect_routes([_ROUTE]), "/charge", "POST")


def test_gin_silent_on_non_route():
    assert route_gin.detect_routes([NON_ROUTE_CALL]) == []


def test_gin_both_polarities_required():
    r, n = route_gin.detect_routes([_ROUTE]), route_gin.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
