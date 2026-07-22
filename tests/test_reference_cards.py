"""Doc 14 — the reference library is itself gated. Every card must record a LICENSE
(the mandatory field: 'no license recorded -> do not use') plus the other required
provenance fields. Runs without a database."""
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
CARDS = sorted((REPO_ROOT / "references" / "cards").glob("*.md"))
REQUIRED = {"id", "license", "sources", "doc_refs", "status", "gap_addressed", "verify_cmd"}
FRONTMATTER = re.compile(r"^---\n(.*?)\n---", re.DOTALL)


def _meta(card: Path) -> dict:
    m = FRONTMATTER.search(card.read_text())
    assert m, f"{card.name}: no YAML frontmatter"
    return yaml.safe_load(m.group(1))


def test_cards_exist():
    assert CARDS, "no reference cards found"


def test_every_card_has_all_required_fields():
    for c in CARDS:
        meta = _meta(c)
        missing = REQUIRED - set(meta.keys())
        assert not missing, f"{c.name}: missing fields {sorted(missing)}"


def test_every_card_records_a_license():
    # the mandatory rule: license must be present and non-empty for EVERY card.
    for c in CARDS:
        lic = _meta(c).get("license")
        assert lic and str(lic).strip(), f"{c.name}: no license recorded -> must not be used"


def test_unlicensed_sources_are_marked_blocked():
    # a card whose license is unverified MUST be status blocked-* (cannot be 'vetted').
    for c in CARDS:
        meta = _meta(c)
        if "UNVERIFIED" in str(meta["license"]).upper():
            assert str(meta["status"]).startswith("blocked"), \
                f"{c.name}: unverified license but status is not blocked"
