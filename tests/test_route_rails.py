"""G-ROUTE-RAILS — Rails routes.rb -> Endpoint (INV-REACH-POS/NEG).

collectors/route_rails.py::detect_routes emits an Endpoint for each Rails route in config/routes.rb.
Both polarities: post '/charge', to: 'billing#charge' -> one POST /charge endpoint; a non-route call
-> none. RED until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_rails  # built by route.rails — RED until then

_ROUTE = {"method_full_name": "ActionDispatch.Routing.Mapper.post",
          "code": "post '/charge', to: 'billing#charge'", "handler_full_name": "billing#charge"}


def test_rails_detects_route():
    one_endpoint(route_rails.detect_routes([_ROUTE]), "/charge", "POST")


def test_rails_silent_on_non_route():
    assert route_rails.detect_routes([NON_ROUTE_CALL]) == []


def test_rails_both_polarities_required():
    r, n = route_rails.detect_routes([_ROUTE]), route_rails.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
