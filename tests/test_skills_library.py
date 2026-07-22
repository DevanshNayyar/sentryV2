"""Doc 15 — Skills Library conformance (no database).

The skills library is procedural memory tied to the build the same way the gate
registry (Doc 12) and build plan (Doc 17) are: you cannot drop or hollow out a skill
without this gate noticing. It enforces, for each of the nine canonical skills:

  * the companion file exists at ``skills/<name>/SKILL.md`` (Doc 15 §1);
  * it carries the required sections — When to use / Gate it must pass / References /
    Procedure / Pitfalls (Doc 15 §2); and
  * its "Gate it must pass" line names a gate id that ACTUALLY EXISTS in
    gate_registry.yaml — so a skill cannot cite a fake gate (non-vacuous; Doc 15 §5).

No Neo4j: this is structural, runs in the nodb gate.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"
GATE_REGISTRY = REPO_ROOT / "gate_registry.yaml"

# The nine canonical skills (Doc 15 §3). The set is fixed: adding/removing one is a
# contract change (edit Doc 15 §3 AND this list), never a silent drift.
CANONICAL_SKILLS = (
    "cpg-adapter-normalization",
    "purl-module-bridge",
    "neo4j-ingestion",
    "provenance-enforcement",
    "reference-graph-build",
    "version-store-delta",
    "dataplane-collector-verification",
    "loop-harness",
    "docker-graph-env",
)

# Required section markers (Doc 15 §2). Bold-inline labels and "## " headers both count.
REQUIRED_SECTIONS = ("When to use", "Gate it must pass", "References", "Procedure", "Pitfalls")

_GATE_ID = re.compile(r"G-[A-Z][A-Z0-9-]+")


def _known_gate_ids() -> set[str]:
    """Every gate id declared in gate_registry.yaml (the only gates a skill may cite)."""
    text = GATE_REGISTRY.read_text()
    ids = set()
    for line in text.splitlines():
        m = re.match(r"\s*-\s*id:\s*(G-[A-Z0-9-]+)", line)
        if m:
            ids.add(m.group(1))
    return ids


def test_all_nine_canonical_skills_present():
    """Doc 15 §1/§3 — exactly the nine companion files exist at skills/<name>/SKILL.md."""
    assert SKILLS_DIR.is_dir(), f"skills/ directory missing at {SKILLS_DIR}"
    for name in CANONICAL_SKILLS:
        skill = SKILLS_DIR / name / "SKILL.md"
        assert skill.is_file(), f"canonical skill missing: {skill.relative_to(REPO_ROOT)}"

    # No stray skill dirs masquerading as canonical ones (drift guard).
    present = {p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md")}
    extra = sorted(present - set(CANONICAL_SKILLS))
    assert not extra, f"non-canonical skill dirs present (update Doc 15 §3 + CANONICAL_SKILLS): {extra}"


def test_every_skill_has_required_sections():
    """Doc 15 §2 — each skill carries all required sections."""
    for name in CANONICAL_SKILLS:
        body = (SKILLS_DIR / name / "SKILL.md").read_text()
        missing = [s for s in REQUIRED_SECTIONS if s not in body]
        assert not missing, f"skill {name!r} missing section(s): {missing}"


def test_every_skill_names_a_real_gate():
    """Doc 15 §5 — the 'Gate it must pass' line names a gate id that exists in the
    registry. Catches a skill that cites a gate that was renamed/removed, or none."""
    known = _known_gate_ids()
    assert known, "no gate ids parsed from gate_registry.yaml — registry path/format changed"
    for name in CANONICAL_SKILLS:
        body = (SKILLS_DIR / name / "SKILL.md").read_text()
        gate_line = next((ln for ln in body.splitlines() if "Gate it must pass" in ln), "")
        cited = set(_GATE_ID.findall(gate_line))
        assert cited, f"skill {name!r}: 'Gate it must pass' line names no G-* gate"
        unknown = sorted(cited - known)
        assert not unknown, (
            f"skill {name!r} cites gate(s) not in gate_registry.yaml: {unknown} "
            f"(known: {sorted(known)})")
