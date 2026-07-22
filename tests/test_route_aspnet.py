"""G-ROUTE-ASPNET — ASP.NET controllers -> Endpoint (INV-REACH-POS/NEG).

collectors/route_aspnet.py::detect_routes emits an Endpoint for each ASP.NET attribute route. Both
polarities: [HttpPost("/charge")] -> one POST /charge endpoint; a non-route call -> none. RED until
built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_aspnet  # built by route.aspnet — RED until then

_ROUTE = {"method_full_name": "Microsoft.AspNetCore.Mvc.HttpPostAttribute",
          "code": "[HttpPost(\"/charge\")]", "handler_full_name": "BillingController.Charge"}


def test_aspnet_detects_route():
    one_endpoint(route_aspnet.detect_routes([_ROUTE]), "/charge", "POST")


def test_aspnet_silent_on_non_route():
    assert route_aspnet.detect_routes([NON_ROUTE_CALL]) == []


def test_aspnet_both_polarities_required():
    r, n = route_aspnet.detect_routes([_ROUTE]), route_aspnet.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
