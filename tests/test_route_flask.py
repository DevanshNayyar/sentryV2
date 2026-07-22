"""G-ROUTE-FLASK — Flask @app.route -> Endpoint (INV-REACH-POS/NEG).

The unit builds collectors/route_flask.py::detect_routes — reads canonical CpgCalls and emits an
Endpoint {route, http_method, handler_full_name} for each Flask route registration. Both polarities:
a @app.route('/charge', methods=['POST']) yields one POST /charge endpoint; a non-route call yields
none. RED (ModuleNotFound) until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_flask  # built by route.flask — RED until then

_ROUTE = {"method_full_name": "flask.Flask.route",
          "code": "@app.route('/charge', methods=['POST'])", "handler_full_name": "app.charge"}


def test_flask_detects_route():
    one_endpoint(route_flask.detect_routes([_ROUTE]), "/charge", "POST")


def test_flask_silent_on_non_route():
    assert route_flask.detect_routes([NON_ROUTE_CALL]) == []


def test_flask_both_polarities_required():
    r, n = route_flask.detect_routes([_ROUTE]), route_flask.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
