"""
Doc 21 breadth_net — Opengrep/Semgrep per-language rule-pack registry (net.rulepacks unit).

`opengrep_core.py` is the *emit path* (raw Semgrep/Opengrep JSON → canonical `Observation`).
This module is the *dispatch surface* in front of it: `rules_for(language)` says WHICH rule
pack the breadth net runs for a given language. It is the L0→L1 seam for the SAST substrate
(Doc 21 §4/§5): the deterministic inventory reports "this service is Python"; dispatch asks
`rules_for("python")` for the config Opengrep should run; Opengrep scans; and every resulting
match — whatever language produced it — flows back through the ONE emit path in
`opengrep_core.collect` (normalize-before-write, one `Observation` per rule hit). "Behind the
same emit path" (the unit's charge) is literal: per-language breadth in front, one canonical
normalize behind. No language gets its own `Observation` shape or its own write.

THE WALL (CLAUDE.md §0): this module is pure *selection* — it chooses which detector to run
for a language, the one Wall-legal LLM/dispatch action (Doc 21 §4). It records no fact, writes
no `Observation`, and decides no verdict. It is a registry lookup: a dict of vetted rule-pack
references keyed by canonical language name. There is nothing here to normalize or to store, so
it does not (and must not) go through `framework.py`; the facts it leads to are emitted, one and
all, by `opengrep_core`, which does go through the framework.

Shape of a rule pack: an immutable tuple of Opengrep/Semgrep *config references* (registry pack
slugs like `p/python`, and the local rule id `python-yaml-load` whose match the gold capture in
`fixtures/semgrep_gold/vuln.json` normalizes). These are the `--config` arguments the breadth
net runs; they are identifiers, not executed here. A registered language has a non-empty pack; an
unregistered one has none — a language the substrate has no vetted coverage for is honestly
`()` (empty), never a fabricated pack. Degrade-visibly, never silently (Doc 21 §1).

Both polarities (§1.4), and why a stub cannot pass its gate:
  FIRE   — `rules_for("python")`  → a non-empty pack (Python is registered).
  SILENT — `rules_for("cobol")`   → `()` (COBOL has no registered pack).
A stub that returned the same pack for every language would light COBOL up and fail the SILENT
side; a stub that returned nothing would fail the FIRE side. The discrimination — a real
per-language registry, not a constant — is the property the gate proves.
"""
from __future__ import annotations

from typing import Tuple

# The per-language rule-pack registry. Each value is the tuple of Opengrep/Semgrep config
# references the breadth net runs for that language — mainstream registry packs plus, for
# Python, the local `python-yaml-load` rule the emit-path gold capture (semgrep_gold) exercises,
# which ties this registry to the very Observation `opengrep_core` normalizes. Keys are canonical
# lowercase language names (the same vocabulary the L0 inventory + the lang.* adapters use); an
# absent key means "no vetted SAST pack for this language yet" — an honest, visible gap.
_RULE_PACKS: dict[str, Tuple[str, ...]] = {
    "python":     ("p/python", "p/flask", "p/django", "python-yaml-load"),
    "javascript": ("p/javascript", "p/nodejs", "p/express"),
    "typescript": ("p/typescript", "p/nodejs", "p/express"),
    "java":       ("p/java", "p/spring", "p/find-sec-bugs"),
    "go":         ("p/golang", "p/gosec"),
    "ruby":       ("p/ruby", "p/rails"),
    "php":        ("p/php", "p/laravel"),
    "c":          ("p/c",),
    "cpp":        ("p/cpp",),
    "csharp":     ("p/csharp",),
    "kotlin":     ("p/kotlin",),
}

# Aliases fold onto the canonical key so dispatch can pass the name the inventory happens to
# report (Linguist/tokei spellings) without every caller re-normalizing. Only spellings of a
# language that IS registered belong here — an alias never invents coverage for an unregistered
# language, so the SILENT polarity (an unknown language → no pack) is preserved.
_ALIASES: dict[str, str] = {
    "py": "python",
    "python3": "python",
    "js": "javascript",
    "node": "javascript",
    "ts": "typescript",
    "golang": "go",
    "c++": "cpp",
    "cplusplus": "cpp",
    "c#": "csharp",
    "cs": "csharp",
    "kt": "kotlin",
    "rb": "ruby",
}


def _canonical(language: str) -> str:
    """Normalize a language name to the registry's canonical key: strip + lowercase, then
    resolve known aliases. Deterministic, never a judgement — the same relabel the adapters do.
    A non-string or empty input canonicalizes to '' (which is unregistered → no pack)."""
    if not isinstance(language, str):
        return ""
    name = language.strip().lower()
    return _ALIASES.get(name, name)


def rules_for(language: str) -> Tuple[str, ...]:
    """Return the registered Opengrep/Semgrep rule pack for `language`, or `()` if none.

    The pack is the tuple of `--config` references the breadth net runs for that language; the
    matches it produces are normalized, one and all, through `opengrep_core.collect`'s single
    Observation emit path. A supported language (python, java, go, …) returns a non-empty pack;
    an unregistered language (cobol, …) returns `()` — the honest empty, never a fabricated pack.
    Returns the tuple directly: tuples are immutable, so a caller cannot mutate the registry."""
    return _RULE_PACKS.get(_canonical(language), ())


def supported_languages() -> Tuple[str, ...]:
    """The canonical language names that have a registered rule pack (sorted, deterministic).
    The L1 dispatch router reads this to know which services the breadth net can cover; a
    language absent here has no vetted SAST pack and degrades visibly (Doc 21 §1/§11 tier C)."""
    return tuple(sorted(_RULE_PACKS))
