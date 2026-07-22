"""Gold fixture — PATCHED polarity (must stay SILENT: INV-REACH-NEG).

Identical exposed call chain to vulnerable_target.py; the ONLY variable is the
sink. yaml.safe_load constructs standard Python types only and is not vulnerable
to CVE-2020-14343, so the flagship traversal (which targets yaml.load) finds no
path to the sink and the verdict must NOT fire. A true negative is what proves
the query discriminates.

    handle_request (exposed)  ->  load_settings  ->  parse_config  ->  yaml.safe_load
"""
import yaml


def handle_request(raw_bytes):
    """Exposed entry point: receives an untrusted request body."""
    return load_settings(raw_bytes)


def load_settings(raw_bytes):
    return parse_config(raw_bytes)


def parse_config(raw_bytes):
    text = raw_bytes.decode("utf-8")   # DYNAMIC_DISPATCH: attr on a parameter
    return yaml.safe_load(text)        # SAFE: not the sink -> no path -> SILENT
