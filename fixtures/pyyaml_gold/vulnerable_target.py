"""Gold fixture — VULNERABLE polarity (must FIRE: INV-REACH-POS).

An exposed HTTP entry point reaches the dangerous sink yaml.load through two
intermediate hops, so the reachability traversal has a real call chain to walk
(a one-line handle_request -> yaml.load would not exercise it):

    handle_request (exposed)  ->  load_settings  ->  parse_config  ->  yaml.load

CVE-2020-14343 (CWE-502): yaml.load with the default FullLoader on PyYAML < 5.4
deserializes arbitrary Python objects. The only difference from patched_target.py
is the sink (yaml.load vs yaml.safe_load).
"""
import yaml


def handle_request(raw_bytes):
    """Exposed entry point: receives an untrusted request body."""
    return load_settings(raw_bytes)


def load_settings(raw_bytes):
    return parse_config(raw_bytes)


def parse_config(raw_bytes):
    text = raw_bytes.decode("utf-8")   # DYNAMIC_DISPATCH: attr on a parameter -> RESOLVES_TO inferred
    return yaml.load(text)             # STATIC_DISPATCH: attr on imported module -> RESOLVES_TO proven (THE SINK)
