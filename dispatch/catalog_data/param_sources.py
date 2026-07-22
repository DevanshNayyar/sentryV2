"""Source-annotation catalog (DATA) — annotation FQNs that mark a web-handler method PARAMETER
as attacker-controlled input (a taint SOURCE), spec 2026-07-07.

A taint source has historically been a *call* (getParameter / Map.get / …). Modern frameworks
deliver user input as an annotated method parameter instead, so the taint engine
(collectors/joern_adapter.collapse_flows) seeds a taint chain at every METHOD_PARAMETER_IN whose
AST-child ANNOTATION FULL_NAME (or short NAME) is in this set. This is INERT DATA — membership is a
deterministic frozenset test (the Wall, CLAUDE.md §0): no verdict logic, no judgement. Adding a
framework's source annotations is a one-line data edit, never an engine change.

A PURE LEAF: it imports nothing, so both the low-level adapter (collectors/) and the catalog layer
(dispatch/taint_catalog) can read it without an import cycle.

Narrow-first: Spring MVC only (VulnerableApp is Spring). JAX-RS (@QueryParam/@PathParam/@FormParam),
ASP.NET ([FromQuery]/[FromRoute]/[FromBody]) and the non-annotation frameworks are the documented
breadth follow-ons — each its own both-polarity gate, no engine change (plan §Breadth).
"""

# Fully-qualified names of Spring MVC parameter source annotations. The short NAME (final segment)
# is matched too, so a frontend that leaves the FQN short still resolves (spec §3 fallback).
SOURCE_ANNOTATIONS = frozenset({
    "org.springframework.web.bind.annotation.RequestParam",
    "org.springframework.web.bind.annotation.PathVariable",
    "org.springframework.web.bind.annotation.RequestBody",
    "org.springframework.web.bind.annotation.RequestHeader",
    "org.springframework.web.bind.annotation.CookieValue",
})

# The final-segment short names (@RequestParam, …) for the NAME fallback when a frontend does not
# resolve the annotation's package-qualified FULL_NAME. Derived here so the two match keys stay in
# lockstep with SOURCE_ANNOTATIONS (add an FQN above -> its short name follows automatically).
SOURCE_ANNOTATION_NAMES = frozenset(fqn.rsplit(".", 1)[-1] for fqn in SOURCE_ANNOTATIONS)

# Request-object parameter/identifier names (spec 2026-07-10): a fieldAccess chain rooted at one of
# these (req.body.x, req.query.y) is a taint SOURCE in a JS/Express handler. Framework-scoped data,
# extended per-language as new frontends are proven (Flask/Koa/Rails — see the design §9).
REQUEST_PARAM_NAMES = frozenset({"req", "request"})
