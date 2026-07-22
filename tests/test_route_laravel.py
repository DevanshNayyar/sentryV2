"""G-ROUTE-LARAVEL — Laravel/Symfony routes -> Endpoint (INV-REACH-POS/NEG).

collectors/route_laravel.py::detect_routes emits an Endpoint for each Laravel Route facade call. Both
polarities: Route::post('/charge', [BillingController::class, 'charge']) -> one POST /charge endpoint;
a non-route call -> none. RED until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_laravel  # built by route.laravel — RED until then

_ROUTE = {"method_full_name": "Illuminate.Support.Facades.Route.post",
          "code": "Route::post('/charge', [BillingController::class, 'charge'])",
          "handler_full_name": "BillingController@charge"}


def test_laravel_detects_route():
    one_endpoint(route_laravel.detect_routes([_ROUTE]), "/charge", "POST")


def test_laravel_silent_on_non_route():
    assert route_laravel.detect_routes([NON_ROUTE_CALL]) == []


def test_laravel_both_polarities_required():
    r, n = route_laravel.detect_routes([_ROUTE]), route_laravel.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
