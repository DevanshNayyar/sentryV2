"""
Doc 21 §7-8 L4 — Django route detector (route.django unit).

`detect_routes` recognises Django URLconf registrations in the canonical CpgCall
stream and recovers, for each one, the service-side Endpoint it declares. It is the
service-SIDE counterpart to the per-protocol xsvc client detectors: where those recover
the channel_id an outbound CpgCall *targets*, this recovers the channel_id an inbound
route *exposes*, plus the handler the request routes to.

It is a pure detector — it returns inert endpoint dicts and writes NOTHING. The graph
write is the correlator's job: `collectors/correlate.py::correlate_routes` consumes these
dicts and emits the ROUTES_TO edge through `framework.py` (normalize-before-write). Keeping
detection separate from emission is what lets ONE correlator stitch every framework's
routes with no per-framework write logic (I4 / CLAUDE.md §4).

The recovered channel_id is the route path — the correlation key a cross-service CpgCall
matches against via CALLS_ENDPOINT (Doc 21 §7). It is RECOVERED from the call's own
source, never invented.

Django dispatch shape (django.urls, Django ≥2.0; django.conf.urls for the ≤1.x legacy):

    path('charge/',      views.charge)              # exact path,  function view
    re_path(r'^charge/$', views.charge)             # regex path,  function view
    path('charge/',      ChargeView.as_view())      # class-based view
    url(r'^charge/$',    views.charge)              # legacy alias of re_path

A Django URL pattern binds ONE route to ONE handler; the HTTP method is dispatched
*inside* the view (a function view answers every method), so a Django endpoint carries a
route but NO http_method — unlike Flask/FastAPI/Spring where the decorator names the verb.
The Endpoint's `http_method` is therefore left None (schema-optional), and the gate asserts
the route only.

Both polarities (§1.4): a `path()`/`re_path()` registration -> exactly one endpoint at its
route; any non-route call (present in every service — a logger call, a business call) ->
none. A detector keyed on the Django URL registrars alone can never fire on the latter.
"""
from __future__ import annotations

import re

# The Django URL registrars, by resolved full name. `path`/`re_path` are the modern
# django.urls API; `url` is the ≤1.x django.conf.urls alias of re_path. Matching the
# RESOLVED full name (post-adapter) rather than the surface token is what keeps a shadowed
# local `path()` or an unrelated `url()` from being mistaken for a route.
_DJANGO_ROUTE_MODULES = ("django.urls", "django.conf.urls")
_DJANGO_ROUTE_FUNCS = frozenset({"path", "re_path", "url"})

# First string literal in an argument list — the route pattern is Django's first positional
# arg. Tolerates the r/b/f/u string prefixes (re_path routes are raw strings) and either
# quote style. `.*?` is non-greedy so it stops at the closing quote of the FIRST literal
# (the route), not a later one such as a name='...' kwarg.
_FIRST_STRING_LITERAL = re.compile(r"""[rbufRBUF]{0,2}(['"])(.*?)\1""")


def _is_django_route(method_full_name: str) -> bool:
    """True iff `method_full_name` is a Django URL registrar (django.urls.path /
    .re_path or the legacy django.conf.urls.url / .re_path). Requires BOTH the django
    URLconf namespace AND a registrar short name, so a same-named call from any other
    module stays silent."""
    if not method_full_name:
        return False
    module, _, func = method_full_name.rpartition(".")
    if func not in _DJANGO_ROUTE_FUNCS:
        return False
    return any(module == m or module.startswith(m + ".") for m in _DJANGO_ROUTE_MODULES)


def _recover_route(code: str) -> str | None:
    """Recover the route pattern: the first string-literal argument of the call. Returns
    None when the route is not a literal (e.g. built from a variable) — no literal means
    no channel_id to correlate on, so we emit no endpoint rather than a guessed one."""
    if not code:
        return None
    open_paren = code.find("(")
    args = code[open_paren + 1:] if open_paren != -1 else code
    m = _FIRST_STRING_LITERAL.search(args)
    return m.group(2) if m else None


def detect_routes(calls: list[dict]) -> list[dict]:
    """Recover Django-declared Endpoints from a canonical CpgCall stream.

    calls: canonical CpgCall dicts (post-adapter form), each with `method_full_name`,
           `code`, and `handler_full_name`.
    returns: one endpoint dict {channel_id, http_method, route, handler_full_name} per
             detected `path()`/`re_path()`/`url()`. `http_method` is None — Django views
             dispatch the verb internally. channel_id == route (the URL path is the
             cross-service correlation key). Non-route calls yield nothing.
    """
    endpoints: list[dict] = []
    for call in calls:
        if not _is_django_route(call.get("method_full_name", "")):
            continue
        route = _recover_route(call.get("code", ""))
        if route is None:
            continue
        endpoints.append({
            "channel_id": route,
            "http_method": None,
            "route": route,
            "handler_full_name": call.get("handler_full_name"),
        })
    return endpoints
