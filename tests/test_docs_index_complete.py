"""Doc 19 — the index is gated: every doc listed exists, no orphan numbered docs,
all 20 present, numbers 1-20 unique. Runs without a database. The last artifact of
the set checks the whole set is accounted for."""
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX = yaml.safe_load((REPO_ROOT / "docs_index.yaml").read_text())["docs"]
DOC_FILE = re.compile(r"^\d{2}_.*\.md$")


def test_all_twenty_docs_present_and_unique():
    # Docs 1-20 are the frozen data-plane set (Doc 19). The universal-collector track
    # extends the set: Doc 21 (Universal Collector & Dispatch), Doc 22 (Build
    # Orchestration Harness), Doc 23 (Scan Front Door & Control-Plane Orchestration).
    # The index stays complete, gapless, and unique as it grows.
    nums = sorted(d["n"] for d in INDEX)
    assert nums == list(range(1, 24)), f"expected docs 1-23, got {nums}"


def test_every_indexed_doc_exists():
    missing = [d["path"] for d in INDEX if not (REPO_ROOT / d["path"]).is_file()]
    assert not missing, f"indexed docs that do not exist on disk: {missing}"


def test_no_orphan_numbered_docs():
    # every NN_*.md under docs/ must be listed in the index (CLAUDE.md is doc 16, handled separately)
    indexed = {str((REPO_ROOT / d["path"]).resolve()) for d in INDEX}
    on_disk = {str(p.resolve()) for p in (REPO_ROOT / "docs").rglob("*.md") if DOC_FILE.match(p.name)}
    orphans = on_disk - indexed
    assert not orphans, f"numbered doc files not listed in docs_index.yaml: {sorted(orphans)}"


def test_claude_md_is_doc_16():
    entry = next(d for d in INDEX if d["n"] == 16)
    assert entry["path"] == "CLAUDE.md" and (REPO_ROOT / "CLAUDE.md").is_file()
