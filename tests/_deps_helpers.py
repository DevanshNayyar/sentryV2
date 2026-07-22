"""Shared, immutable helpers for the deps/net tool-wrapper gates.

NOT a test module (underscore prefix). Each deps/net collector wraps a real scanner and NORMALIZES
its captured JSON output to canonical facts (framework.py batch: {nodes:[Node(.label,.props)], ...}).
Both polarities come from running the tool on a VULNERABLE target vs a SAFE target (captured under
fixtures/<tool>_gold/): the discriminating finding is present on vuln and absent on safe.
"""
from __future__ import annotations

from pathlib import Path

_F = Path(__file__).resolve().parents[1] / "fixtures"


def capture(gold: str, name: str) -> str:
    """Absolute path to a captured real-tool-output fixture (e.g. capture('osv_gold','vuln'))."""
    return str(_F / gold / f"{name}.json")


def label_nodes(batch: dict, label: str) -> list:
    return [n for n in batch["nodes"] if n.label == label]


def id_present(batch: dict, needle: str) -> bool:
    """Does `needle` (a CVE/rule/check id, a purl, ...) appear in ANY emitted node's props?
    Flexible on exact schema mapping while enforcing the fact was actually captured."""
    return any(needle in str(v) for n in batch["nodes"] for v in n.props.values())
