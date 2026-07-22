"""Aggregated taint catalog = the union of every language's ``*_taint.py``. ``taint_catalog``
imports ``SOURCES`` + ``SINKS`` from here (a leaf that does NOT import the sink side). Adding a
language is one import + a merge below — never an engine change (blueprint §2)."""
from dispatch.catalog_data import java_taint, python_taint, ruby_taint, javascript_taint, csharp_taint

SOURCES = (frozenset(java_taint.SOURCES) | python_taint.SOURCES | ruby_taint.SOURCES
           | javascript_taint.SOURCES | csharp_taint.SOURCES)
SINKS = {**java_taint.SINKS, **python_taint.SINKS, **ruby_taint.SINKS, **javascript_taint.SINKS,
         **csharp_taint.SINKS}
