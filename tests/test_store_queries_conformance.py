"""Ties Docs 4-6 (stores/*.cypher) to Doc 1 (schema.json): every node label and
relationship type used in a store query file must exist in the frozen schema. A
store query that references a label not in the schema is drift and fails here.
Runs without a database.

Extraction: strip line comments and string literals first (labels/types never live
inside a quoted string or a comment), then match `:Token` where Token is a
capitalized identifier. Node labels are PascalCase, rel types are UPPER_SNAKE;
property keys are lowercase-then-colon, so they are not matched."""
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((REPO_ROOT / "schema" / "schema.json").read_text())
KNOWN = set(SCHEMA["nodes"].keys()) | set(SCHEMA["relationships"].keys())

LINE_COMMENT = re.compile(r"//[^\n]*")
STRING_LIT = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")
TOKEN = re.compile(r":([A-Z][A-Za-z0-9_]*)")

CYPHER_FILES = sorted((REPO_ROOT / "stores").rglob("*.cypher"))


def _labels_and_types(text: str) -> set[str]:
    text = LINE_COMMENT.sub(" ", text)   # drop comments
    text = STRING_LIT.sub("''", text)    # drop string contents (e.g. CVSS vectors)
    return set(TOKEN.findall(text))


def test_store_files_exist():
    assert CYPHER_FILES, "no store .cypher files found"


def test_every_label_and_type_is_in_schema():
    offenders = {}
    for f in CYPHER_FILES:
        unknown = _labels_and_types(f.read_text()) - KNOWN
        if unknown:
            offenders[str(f.relative_to(REPO_ROOT))] = sorted(unknown)
    assert not offenders, f"store queries reference labels/types not in schema.json: {offenders}"
