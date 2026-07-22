"""PROPOSED GATE (inert) — class: a str filepath reaching a collector's file entry point.

Robustness loop slug: attributeerror-str-object-has-no-attribu-70025555

THE FAILURE (live `sentry scan`):
    AttributeError: 'str' object has no attribute 'read_text'

ROOT CAUSE / CLASS: a collector whose file-path entry point calls Path-only methods
(`.read_text()`, `.name`) on its argument, while a caller hands it a plain `str` — the
natural output of `os.path.join(...)` / `args["..."]` at the dispatch seam
(`dispatch/driver._resolve_sbom` returns a str). A bare str has no `.read_text()`, so the
collector crashes on ANY str-path caller. The generalizing fix coerces the argument to
`Path(...)` at the boundary (the idiom every peer collector already uses), so the entry
point accepts str OR Path from any caller.

BOTH POLARITIES (this file discriminates the fix; it does not curve-fit the target repo):
  * KNOWN-BAD input that FIRES on the defect — a **str** path (the exact crash input).
    Pre-fix this raised AttributeError; the fix must accept it and yield the same facts.
    Revert the `Path(...)` coercion and this test goes RED.
  * KNOWN-SAFE input that stays SILENT — a proper **Path** object always worked and must
    keep working identically. This proves the fix achieved str-tolerance WITHOUT breaking
    the normal Path contract (a fix that made str "work" by returning nothing would fail
    the str==Path equality below).

This is NOT registered in gate_registry.yaml and does NOT live under tests/ — a human
registers a gate (CLAUDE.md §2). It is importable as-is: pytest.ini `pythonpath` puts
`collectors` on the path.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import dependency_collector
import secret_config


def _ids(batch, label):
    """The identity value of every emitted node of `label` (order-independent set)."""
    out = set()
    for n in batch.get("nodes", []):
        props = getattr(n, "props", None) or (n.get("props") if isinstance(n, dict) else None) or {}
        if (getattr(n, "label", None) or (n.get("label") if isinstance(n, dict) else None)) != label:
            continue
        out.add(props.get("purl") or props.get("fingerprint"))
    return out


def _dependency_case(tmp_path):
    """A collector whose entry takes a filepath, plus a written safe input + expected label."""
    sbom = {"components": [{"purl": "pkg:pypi/example@1.2.3",
                            "name": "example", "version": "1.2.3"}]}
    f = tmp_path / "sbom.json"
    f.write_text(json.dumps(sbom))
    return (lambda: dependency_collector.DependencyCollector("scan-x", "0" * 40, "svc"),
            f, "Dependency")


def _secret_case(tmp_path):
    f = tmp_path / "app.py"
    f.write_text('key = "AKIAABCDEFGHIJKLMNOP"\n')  # AKIA + 16 -> matches the aws detector
    return (lambda: secret_config.SecretCollector("scan-x", "0" * 40, "svc"),
            f, "Secret")


_CASES = {"dependency_collector": _dependency_case, "secret_config.SecretCollector": _secret_case}


@pytest.mark.parametrize("case", list(_CASES))
def test_str_path_is_accepted_not_crashed(case, tmp_path):
    """KNOWN-BAD input (str path — the exact crash input): must be handled, not raise.

    On the UNFIXED code `collect(str(path))` raised
    `AttributeError: 'str' object has no attribute 'read_text'`. The fix coerces to Path,
    so a str path is accepted and yields the facts. RED if the coercion is reverted."""
    factory, f, label = _CASES[case](tmp_path)
    batch = factory().collect(str(f))          # a plain str, exactly what the dispatch seam passes
    assert _ids(batch, label), f"{case}: str path must yield {label} facts, not crash"


@pytest.mark.parametrize("case", list(_CASES))
def test_path_object_still_works_and_matches_str(case, tmp_path):
    """KNOWN-SAFE input (Path object): the always-valid contract stays SILENT (never crashed)
    AND produces byte-identical facts to the str path — so the fix can't have faked
    str-tolerance by dropping facts (that would break this equality)."""
    factory, f, label = _CASES[case](tmp_path)
    from_path = _ids(factory().collect(Path(f)), label)
    from_str = _ids(factory().collect(str(f)), label)
    assert from_path, f"{case}: Path input must yield {label} facts"
    assert from_path == from_str, f"{case}: str and Path inputs must yield identical facts"
