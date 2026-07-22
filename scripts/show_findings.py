#!/usr/bin/env python3
"""Pretty-print a `sentry scan` JSON result for the demo. Reads the scan JSON on stdin.

Usage:
    ./sentry scan ./VulnerableApp-master | python3 scripts/show_findings.py
"""
import json
import sys


def short_method(method: str) -> str:
    """Class.method from a fully-qualified Joern method name (drop package and signature)."""
    base = method.split(":", 1)[0]
    parts = base.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else base


def main() -> int:
    data = json.load(sys.stdin)
    print(f"graph: {data['nodes']} nodes, {data['edges']} edges")
    print(f"findings: {len(data['findings'])}")
    for finding in data["findings"]:
        evidence = (finding.get("evidence") or [["", ""]])[0]
        sink = evidence[0] if len(evidence) > 0 else ""
        method = short_method(evidence[1]) if len(evidence) > 1 else ""
        print(f"\n[{finding['finding_type']}] conf={finding.get('confidence')}")
        print(f"  sink:   {sink}")
        print(f"  method: {method}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
