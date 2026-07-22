"""Gate G-JAVA-T1-WEAK-CRYPTO (registered in gate_registry.yaml) — Java Tier-1, Unit 1: weak crypto.

Two catalogued sinks, each with an ARGUMENT-literal safety predicate (Doc 23 §4 — the
discriminator is the recorded call's argument, not the symbol):
  * javax.crypto.Cipher.getInstance(transformation) — DANGEROUS iff the transformation literal
    names a weak algorithm (DES / RC4) or the ECB mode; an approved literal (AES/GCM, AES/CBC)
    is SAFE.
  * java.security.MessageDigest.getInstance(algorithm) — DANGEROUS iff a broken hash
    (MD2/MD4/MD5, SHA-1); SHA-256/384/512 SAFE.

DELIBERATE CORRECTION vs the yaml.load precedent: a NON-LITERAL / absent / unrecognized argument
is UNKNOWN and stays SILENT. There is no documented "unsafe default" for Cipher/MessageDigest to
fire on, so firing on an unknown value would be a false positive (the product's precision-first
ethos rejects it). yaml.load's absent-Loader IS dangerous only because PyYAML's *documented*
default is the unsafe loader — crypto has no such fact.

Polarities proven here (no DB, no Joern — pure predicate + decide()):
  * per sink: a weak literal FIRES, an approved literal stays SILENT;
  * the silent-on-unknown polarity: a non-literal argument stays SILENT;
  * the reachability axis: a dangerous sink reachable FIRES, the same sink unreachable is SILENT,
    and a safe sink stays SILENT even when reachable.

Run: .venv/bin/python -m pytest tests/test_java_tier1_unit1_weak_crypto.py -v
"""
from __future__ import annotations

from dispatch import sink_catalog
import reachable_dangerous_sink as rds  # verdict/reachable_dangerous_sink.py (pythonpath)

_CIPHER = "javax.crypto.Cipher.getInstance"
_DIGEST = "java.security.MessageDigest.getInstance"


def _rec(fqn: str, code: str, enclosing: str = "app.crypto") -> dict:
    """A recorded call fact shaped as the catalog's call_record — the fqn matches the catalog,
    the `code` carries the argument literal the predicate reads (the real Joern signal)."""
    return {"fqn": fqn, "code": code, "enclosing_method": enclosing}


# ── Cipher.getInstance(transformation) argument predicate — both polarities ──
def test_cipher_ecb_mode_is_dangerous():
    assert sink_catalog.is_dangerous(_rec(_CIPHER, 'Cipher.getInstance("AES/ECB/PKCS5Padding")')) is True


def test_cipher_des_algorithm_is_dangerous():
    assert sink_catalog.is_dangerous(_rec(_CIPHER, 'Cipher.getInstance("DES/CBC/PKCS5Padding")')) is True


def test_cipher_gcm_is_safe():
    assert sink_catalog.is_dangerous(_rec(_CIPHER, 'Cipher.getInstance("AES/GCM/NoPadding")')) is False


def test_cipher_cbc_is_safe():
    assert sink_catalog.is_dangerous(_rec(_CIPHER, 'Cipher.getInstance("AES/CBC/PKCS5Padding")')) is False


def test_cipher_non_literal_argument_is_silent():
    # an unresolved / variable transformation is UNKNOWN, never dangerous (the deliberate correction)
    assert sink_catalog.is_dangerous(_rec(_CIPHER, "Cipher.getInstance(algorithm)")) is False


# ── MessageDigest.getInstance(algorithm) argument predicate — both polarities ──
def test_digest_md5_is_dangerous():
    assert sink_catalog.is_dangerous(_rec(_DIGEST, 'MessageDigest.getInstance("MD5")')) is True


def test_digest_sha1_is_dangerous():
    assert sink_catalog.is_dangerous(_rec(_DIGEST, 'MessageDigest.getInstance("SHA-1")')) is True


def test_digest_sha256_is_safe():
    assert sink_catalog.is_dangerous(_rec(_DIGEST, 'MessageDigest.getInstance("SHA-256")')) is False


def test_digest_non_literal_argument_is_silent():
    assert sink_catalog.is_dangerous(_rec(_DIGEST, "MessageDigest.getInstance(algo)")) is False


# ── reachability axis: decide() conjoins the argument predicate with reachability ──
def test_weak_crypto_fires_when_reachable():
    r = rds.decide([_rec(_CIPHER, 'Cipher.getInstance("AES/ECB/PKCS5Padding")')],
                   reachable_methods={"app.crypto"})
    assert r.fired, "a weak, reachable Cipher sink must FIRE"


def test_weak_crypto_silent_when_unreachable():
    r = rds.decide([_rec(_CIPHER, 'Cipher.getInstance("AES/ECB/PKCS5Padding")')],
                   reachable_methods=set())
    assert not r.fired, "a weak but unreachable Cipher sink must stay SILENT"


def test_safe_crypto_silent_when_reachable():
    r = rds.decide([_rec(_CIPHER, 'Cipher.getInstance("AES/GCM/NoPadding")')],
                   reachable_methods={"app.crypto"})
    assert not r.fired, "an approved Cipher transformation must stay SILENT even when reachable"
