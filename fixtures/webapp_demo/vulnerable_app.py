"""Demo target — VULNERABLE polarity (must FIRE).

A small config service the data plane has NEVER seen. Deliberately deeper and
branchier than the gold fixture so the reachability traversal has to walk an
arbitrary call graph, not a memorized one:

    http_handler (exposed)
        -> dispatch
             -> handle_default -> json.loads          (decoy: safe, not the sink)
             -> load_config -> normalize
                            -> parse_yaml -> yaml.load  (THE SINK, CVE-2020-14343)

CVE-2020-14343 (CWE-502): yaml.load with the default loader on PyYAML < 5.4
deserializes arbitrary Python objects. Only parse_yaml differs from safe_app.py.
"""
import yaml
import json


def http_handler(request):
    """Exposed entry point: an untrusted HTTP request."""
    route = request.get("route")
    return dispatch(route, request.get("body"))


def dispatch(route, body):
    if route == "/config":
        return load_config(body)
    return handle_default(body)


def handle_default(body):
    return json.loads(body)          # decoy: reaches json.loads, NOT the sink


def load_config(body):
    text = normalize(body)
    return parse_yaml(text)


def normalize(body):
    return body.strip()


def parse_yaml(text):
    return yaml.load(text)           # THE SINK: yaml.load
