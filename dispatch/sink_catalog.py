"""dispatch/sink_catalog.py — the ARGUMENT-SENSITIVE sink catalog (Doc 23 §4, load-bearing).

The depth proof turns on a subtlety a naive build gets wrong: the north-star CVE's vulnerable
release calls ``yaml.load(f, Loader=yaml.FullLoader)`` (**unsafe**) and its next patch release
calls ``yaml.load(f, Loader=yaml.SafeLoader)`` (**safe**) — **both call the same symbol `yaml.load`**.
A symbol-only catalog fires on the fix (false positive) and the gate becomes meaningless. So
the catalog carries a per-sink **argument-safety predicate**, not just a symbol name: for
``yaml.load``, safe iff ``Loader ∈ {SafeLoader, CSafeLoader, BaseLoader}`` (Doc 23 §4).

THE WALL (CLAUDE.md §0). This is a deterministic PREDICATE LIBRARY, not a model's call and
not a fact-writer. The collector/adapter records the *fact* below the Wall — a ``CpgCall``
with its arguments (structured ``args`` from the CPG, and/or the raw call-site ``code`` that
real Joern exports carry). ``is_dangerous(call_record)`` reads that recorded fact and applies
a fixed predicate; it never decides a verdict (that is ``verdict/reachable_dangerous_sink``)
and never emits a node. FIRE/SILENT downstream is the output of this predicate conjoined with
reachability, never prose.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

# Doc 23 §4: yaml.load is SAFE iff a recognized safe Loader is named. ABSENCE of a Loader is
# DANGEROUS — historic PyYAML defaults `yaml.load(f)` to the full (arbitrary-object) loader.
_YAML_SAFE_LOADERS = frozenset({"SafeLoader", "CSafeLoader", "BaseLoader"})


def _short_name(value: Optional[object]) -> Optional[str]:
    """The trailing dotted component of an argument value: 'yaml.SafeLoader' -> 'SafeLoader'."""
    if value is None:
        return None
    return str(value).strip().split(".")[-1]


def _named_arg(call_record: dict, name: str) -> Optional[str]:
    """The short name of a named argument's value, read from the record's structured ``args``
    first (``[{"name": "Loader", "value": ...}]`` — the canonical shape) and falling back to
    the raw call-site ``code`` text (what real Joern `CALL.CODE` carries). None if absent."""
    name_l = name.lower()
    for a in call_record.get("args") or ():
        if str(a.get("name", "")).lower() == name_l:
            return _short_name(a.get("value"))
    code = call_record.get("code")
    if code:
        m = re.search(rf"\b{re.escape(name)}\s*=\s*([A-Za-z_][\w.]*)", str(code))
        if m:
            return _short_name(m.group(1))
    return None


def _yaml_load_is_safe(call_record: dict) -> bool:
    """The arg-safety predicate for ``yaml.load``: safe iff a recognized safe Loader is named.
    SafeLoader/CSafeLoader/BaseLoader -> safe; FullLoader/UnsafeLoader/Loader or NO Loader at
    all -> dangerous (Doc 23 §4). This is exactly what makes the symbol-equal fix stay SILENT."""
    return _named_arg(call_record, "Loader") in _YAML_SAFE_LOADERS


# ── Java Tier-1 weak crypto (Unit 1). The discriminator is the recorded call's first STRING
# LITERAL argument (the transformation / algorithm name). A recognized WEAK literal is dangerous;
# an approved literal is safe; a NON-LITERAL / absent / unrecognized argument is UNKNOWN and stays
# SAFE (silent). This is a deliberate correction from yaml.load: there is no documented "unsafe
# default" for Cipher/MessageDigest, so firing on an unknown value would be a false positive.
_STRING_LITERAL_RE = re.compile(r"""["']([^"']*)["']""")
_WEAK_CIPHER_TOKENS = ("DES", "RC4", "ECB")            # DES/3DES, RC4 stream cipher, ECB mode (any cipher)
_WEAK_DIGEST_NORM = frozenset({"MD2", "MD4", "MD5", "SHA1"})  # broken hashes ('-' stripped: SHA-1 == SHA1)


def _first_string_literal(call_record: dict) -> Optional[str]:
    """The first string-literal argument of a recorded call, read from the raw call-site ``code``
    (``getInstance("AES/ECB/..")`` -> ``AES/ECB/..``). None when no string literal is present (a
    variable/constant argument), which the crypto predicates treat as UNKNOWN -> not dangerous."""
    code = call_record.get("code")
    if not code:
        return None
    m = _STRING_LITERAL_RE.search(str(code))
    return m.group(1) if m else None


def _cipher_is_safe(call_record: dict) -> bool:
    """``Cipher.getInstance(transformation)``: dangerous iff the transformation literal names a
    weak algorithm (DES/RC4) or the ECB mode; an approved literal (AES/GCM, AES/CBC) is safe.
    An unknown / non-literal argument is SAFE (silent-on-unknown — no dangerous default)."""
    transform = _first_string_literal(call_record)
    if transform is None:
        return True                                    # unknown argument -> not dangerous (SILENT)
    up = transform.upper()
    return not any(tok in up for tok in _WEAK_CIPHER_TOKENS)


def _message_digest_is_safe(call_record: dict) -> bool:
    """``MessageDigest.getInstance(algorithm)``: dangerous iff the algorithm literal is a broken
    hash (MD2/MD4/MD5, SHA-1); SHA-256/384/512 is safe. An unknown / non-literal argument is SAFE.
    ``-`` is stripped so ``SHA-1`` and ``SHA1`` compare equal (exact match, not substring: ``SHA1``
    must NOT match inside ``SHA512``)."""
    algorithm = _first_string_literal(call_record)
    if algorithm is None:
        return True
    return algorithm.upper().replace("-", "") not in _WEAK_DIGEST_NORM


# ── Java Tier-1 XXE (Unit 2). The parse/unmarshal sink cannot be judged from its own arguments
# (it takes an input stream, not a config literal). Its safety fact lives in a SIBLING call in the
# same enclosing method — the ``setFeature(...)`` hardening on the factory — which the driver
# attaches as ``sibling_calls`` (a bounded structural fact read straight off CONTAINS_CALL, NOT
# dataflow, no new schema). SAFE iff a sibling disables the XML external-entity surface; DANGEROUS
# otherwise — including ZERO setFeature siblings (the true-vulnerable case a single-call predicate
# structurally cannot see) and partial hardening.
_XXE_DISALLOW_DOCTYPE = "disallow-doctype-decl"          # setFeature(..disallow-doctype-decl, true) -> safe
_XXE_EXTERNAL_GENERAL = "external-general-entities"      # both external-*-entities=false -> safe
_XXE_EXTERNAL_PARAM = "external-parameter-entities"
_BOOL_LITERAL_RE = re.compile(r"\b(true|false)\b", re.IGNORECASE)


def _bool_literal(code: str) -> Optional[bool]:
    """The boolean literal argument of a ``setFeature(feature, bool)`` call, read from ``code``.
    None when no true/false literal is present (the feature URI is a quoted string, so the first
    bareword true/false is the value argument)."""
    m = _BOOL_LITERAL_RE.search(str(code or ""))
    return None if m is None else m.group(1).lower() == "true"


def _xxe_setfeature_flags(call_record: dict) -> dict:
    """The XXE-relevant feature flags set by SIBLING ``setFeature(feature, bool)`` calls sharing
    the sink's enclosing method: ``{feature_token: bool_value}``, read from each sibling's recorded
    ``code``. Only the three hardening features that decide the external-entity surface are kept."""
    flags: dict = {}
    for sib in call_record.get("sibling_calls") or ():
        code = str(sib.get("code") or "")
        if "setFeature" not in code:
            continue
        feature = _first_string_literal({"code": code})    # the feature URI string literal
        value = _bool_literal(code)
        if feature is None or value is None:
            continue
        for token in (_XXE_DISALLOW_DOCTYPE, _XXE_EXTERNAL_GENERAL, _XXE_EXTERNAL_PARAM):
            if token in feature:
                flags[token] = value
    return flags


def _xxe_is_safe(call_record: dict) -> bool:
    """SAFE iff a sibling setFeature disables the external-entity surface — disallow-doctype-decl
    =true, OR both external-general-entities=false AND external-parameter-entities=false. DANGEROUS
    otherwise, including zero setFeature siblings and partial hardening (only one external feature
    disabled). The discriminator is a structural sibling fact, never prose (the Wall)."""
    flags = _xxe_setfeature_flags(call_record)
    if flags.get(_XXE_DISALLOW_DOCTYPE) is True:
        return True
    if flags.get(_XXE_EXTERNAL_GENERAL) is False and flags.get(_XXE_EXTERNAL_PARAM) is False:
        return True
    return False


# ── Java Tier-1 insecure deserialization (Unit 3). Reuses Unit 2's ``sibling_calls`` plumbing (no
# new driver work). The ``ObjectMapper.readValue`` sink is dangerous only when a sibling enables
# polymorphic DEFAULT TYPING without a ``PolymorphicTypeValidator`` constraining it — default
# typing is opt-in, so plain readValue (VulnerableApp's real usage) is not a gadget-chain vector.
_DESER_DEFAULT_TYPING = ("enableDefaultTyping", "activateDefaultTyping")
_DESER_VALIDATOR = "PolymorphicTypeValidator"


def _deser_is_safe(call_record: dict) -> bool:
    """``ObjectMapper.readValue``: dangerous iff a sibling call enables polymorphic default typing
    (``enableDefaultTyping`` / ``activateDefaultTyping``) WITHOUT a ``PolymorphicTypeValidator``
    also present among the siblings; safe otherwise — including plain readValue with no
    default-typing sibling. The discriminator is a structural sibling fact, never prose (the Wall)."""
    sibling_code = " ".join(str(s.get("code") or "") for s in call_record.get("sibling_calls") or ())
    enables_default_typing = any(tok in sibling_code for tok in _DESER_DEFAULT_TYPING)
    if not enables_default_typing:
        return True                                        # no default typing -> not a gadget vector
    return _DESER_VALIDATOR in sibling_code                # constrained by a validator -> safe


@dataclass(frozen=True)
class SinkSpec:
    """A catalogued dangerous sink. ``is_safe`` is the ARGUMENT-safety predicate (Doc 23 §4 —
    the discriminator is the recorded call's arguments, not the symbol): given a recorded call
    to this sink, does its argument shape make THIS call safe? A sink with no safe form leaves
    the default constant-unsafe predicate. ``aliases`` are alternative fully-qualified names the
    same sink may surface under (kept dotted so a suffix match is unambiguous)."""
    fqn: str
    is_safe: Callable[[dict], bool] = lambda _call: False
    aliases: tuple[str, ...] = ()


# The catalog is now assembled from per-language data files under dispatch/catalog_data/
# (blueprint §2 — the machinery in THIS module stays language-agnostic; detection breadth = more
# data, never more code). The import sits here, AFTER the SinkSpec dataclass and every predicate
# above are defined, so the data files can import them back without a circular-import failure; the
# aggregate lives in the leaf module catalog_data.sinks, which does NOT import the taint side.
from dispatch.catalog_data.sinks import SINKS  # noqa: E402  (see note above — deliberate late import)


def _candidate_fqns(call_record: dict) -> tuple[str, ...]:
    """The fully-qualified-name candidates to match a recorded call against the catalog. Reads
    the multi-candidate ``fqns`` set when the record carries it (driver Unit 0 — the call-site
    regex callee AND the Joern-resolved ``method_full_name``, offered together so an instance /
    chained Java call whose regex callee is the receiver still resolves its true sink fqn), else
    falls back to the single ``fqn`` (the historic record shape; unit tests still pass one).
    Pure string handling — the widening adds candidates, never new inference (the Wall)."""
    fqns = call_record.get("fqns")
    if fqns:
        return tuple(str(f).strip() for f in fqns if str(f).strip())
    one = str(call_record.get("fqn") or "").strip()
    return (one,) if one else ()


def _spec_for(call_record: dict) -> Optional[SinkSpec]:
    """The catalog entry for a recorded call, matched on ANY of its fully-qualified-name
    candidates (exact, or a dotted-suffix / alias match so ``pkg.mod.yaml.load`` still resolves).
    None -> no candidate is catalogued and the call is therefore never dangerous. Matching on a
    candidate SET is a strict superset of the historic single-name match — nothing that resolved
    before stops resolving."""
    cands = _candidate_fqns(call_record)
    if not cands:
        return None
    for fqn in cands:
        if fqn in SINKS:
            return SINKS[fqn]
    for spec in SINKS.values():
        names = (spec.fqn, *spec.aliases)
        for fqn in cands:
            if any(fqn == c or fqn.endswith("." + c) for c in names):
                return spec
    return None


def is_dangerous(call_record: dict) -> bool:
    """True iff a recorded call is a catalogued dangerous sink AND its arguments FAIL that
    sink's safety predicate. A call to an uncatalogued symbol is never dangerous (the catalog
    fires only on what it explicitly judges — a false negative is preferred to firing on a
    symbol the catalog never actually judged). Pure and deterministic (the Wall: a predicate
    library, never a model's call)."""
    spec = _spec_for(call_record)
    if spec is None:
        return False
    return not spec.is_safe(call_record)
