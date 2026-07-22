"""G-CP-INVENTORY-MIN — L0 discovers Python + deps as FACTS, invents no phantoms.

The unit builds dispatch/inventory.py::inventory(root, scan_id) -> Inventory with
.languages / .dependencies / .services (each fact carries provenance). Both polarities:
  * FIRE: on a dir with *.py + a manifest, languages contains 'python' and dependencies
    contains the manifest's packages, all provenance in {declared, proven}.
  * SILENT (no phantoms): on an EMPTY dir, languages == [] and dependencies == [].
Falsify: hard-code 'python' -> the empty-dir no-phantom assert goes RED.

The Wall: these are TOOL-produced facts (tokei/Syft), never LLM judgment. No database.
RED (ModuleNotFoundError: dispatch) until dispatch/inventory.py exists.
"""
from __future__ import annotations

from dispatch import inventory  # RED until cp.inventory-min builds it


def test_python_and_deps_discovered_as_facts(tmp_path):
    (tmp_path / "app.py").write_text("import flask\n")
    (tmp_path / "requirements.txt").write_text("flask==3.0.0\npyyaml==6.0.1\n")
    inv = inventory.inventory(str(tmp_path), scan_id="s1")
    langs = {lang["name"] for lang in inv.languages}
    deps = {d["name"].lower() for d in inv.dependencies}
    assert "python" in langs
    assert {"flask", "pyyaml"} <= deps
    assert all(lang["provenance"] in ("declared", "proven") for lang in inv.languages)
    assert all(d["provenance"] in ("declared", "proven") for d in inv.dependencies)


def test_empty_dir_yields_no_phantoms(tmp_path):
    inv = inventory.inventory(str(tmp_path), scan_id="s2")
    assert inv.languages == [], "empty dir must invent no languages"
    assert inv.dependencies == [], "empty dir must invent no dependencies"
