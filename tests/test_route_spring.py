"""G-ROUTE-SPRING — Spring @PostMapping/@GetMapping -> Endpoint (INV-REACH-POS/NEG).

collectors/route_spring.py::detect_routes emits an Endpoint for each Spring MVC request-mapping
annotation. Both polarities: @PostMapping("/charge") -> one POST /charge endpoint; a non-route call
-> none. RED until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_spring  # built by route.spring — RED until then

_ROUTE = {"method_full_name": "org.springframework.web.bind.annotation.PostMapping",
          "code": "@PostMapping(\"/charge\")", "handler_full_name": "BillingController.charge"}


def test_spring_detects_route():
    one_endpoint(route_spring.detect_routes([_ROUTE]), "/charge", "POST")


def test_spring_silent_on_non_route():
    assert route_spring.detect_routes([NON_ROUTE_CALL]) == []


def test_spring_both_polarities_required():
    r, n = route_spring.detect_routes([_ROUTE]), route_spring.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
