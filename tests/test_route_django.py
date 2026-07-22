"""G-ROUTE-DJANGO — Django urlpatterns path() -> Endpoint (INV-REACH-POS/NEG).

collectors/route_django.py::detect_routes emits an Endpoint for each django.urls path()/re_path().
Django function views carry no HTTP method, so the endpoint's route is asserted (method optional).
Both polarities: path('charge/', views.charge) -> one endpoint at 'charge/'; a non-route call -> none.
RED until built. See tests/_route_helpers.py. No DB.
"""
from __future__ import annotations

from _route_helpers import NON_ROUTE_CALL, one_endpoint

import route_django  # built by route.django — RED until then

_ROUTE = {"method_full_name": "django.urls.path",
          "code": "path('charge/', views.charge, name='charge')",
          "handler_full_name": "views.charge"}


def test_django_detects_route():
    one_endpoint(route_django.detect_routes([_ROUTE]), "charge/")


def test_django_silent_on_non_route():
    assert route_django.detect_routes([NON_ROUTE_CALL]) == []


def test_django_both_polarities_required():
    r, n = route_django.detect_routes([_ROUTE]), route_django.detect_routes([NON_ROUTE_CALL])
    assert len(r) == 1 and n == [], f"discrimination lost: routes={r} nonroute={n}"
