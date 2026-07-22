"""dispatch/catalog_data — per-language catalog DATA (no logic, no verdict).

The sink/taint catalog MACHINERY lives in dispatch/sink_catalog.py + dispatch/taint_catalog.py
(the Wall predicate library, CLAUDE.md §0). This package holds ONLY the per-language FQN entries
those modules aggregate — one file per language per axis — so the detection surface grows by
ADDING DATA, never by forking the engine (blueprint §2). Import the aggregates from ``.sinks`` /
``.taint``, never from this ``__init__`` — it is kept intentionally empty so that importing the
sink aggregate never drags in the taint side (and vice-versa), which is what keeps the
sink_catalog<->catalog_data and taint_catalog<->catalog_data import cycles from colliding.
"""
