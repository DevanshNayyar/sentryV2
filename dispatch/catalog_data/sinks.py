"""Aggregated sink catalog = the union of every language's ``*_sinks.py``. ``sink_catalog``
imports ``SINKS`` from here (a leaf module that does NOT import the taint side, so the two
catalog<->catalog_data cycles never collide). Adding a language is one import + one merge key
below — never an engine change (blueprint §2)."""
from dispatch.catalog_data import python_sinks, java_sinks, javascript_sinks, ruby_sinks, csharp_sinks, c_sinks, cpp_sinks

SINKS = {
    **python_sinks.SINKS,
    **java_sinks.SINKS,
    **javascript_sinks.SINKS,
    **ruby_sinks.SINKS,
    **csharp_sinks.SINKS,
    **c_sinks.SINKS,
    **cpp_sinks.SINKS,
}
