"""Gold fixture — INDETERMINATE polarity (must NOT stay silent: INV-FAIL-CLOSED).

The same exposed entry point reaches a call into the sink's own module, but the
function actually invoked is chosen at runtime via reflection (getattr). A static
call-graph cannot decide whether the dangerous sink (yaml.load) or the safe
alternative (yaml.safe_load) is the one executed:

    handle_request (exposed)  ->  load_settings  ->  parse_config  ->  getattr(yaml, <runtime>)(text)

This is the documented weak point of reachability analysis: when code invokes a
dependency dynamically, a naive analyzer finds "no static path to yaml.load" and
returns SILENT — a false negative that reads as "safe". The fail-closed contract
(Design 8.5 / Architecture C5.5 / Part IV-B B.1) requires the opposite: an
analysis that CANNOT rule the sink out must emit an INDETERMINATE verdict, never
silence. The only difference from vulnerable/patched is HOW the sink module is
reached (reflected, not statically named).
"""
import yaml


def handle_request(raw_bytes, method_name):
    """Exposed entry point: the loader name arrives with the untrusted request."""
    return load_settings(raw_bytes, method_name)


def load_settings(raw_bytes, method_name):
    return parse_config(raw_bytes, method_name)


def parse_config(raw_bytes, method_name):
    text = raw_bytes.decode("utf-8")        # DYNAMIC_DISPATCH (attr on a parameter)
    loader = getattr(yaml, method_name)     # UNRESOLVED: which yaml.* function this is cannot be known statically
    return loader(text)                     # could be yaml.load (vuln) OR yaml.safe_load (safe) -> undecidable
