import base64
import copy

import pytest

import crypto_seal
from crypto_seal import AuditSigner, canonical_payload_bytes, verify_sealed_record

SAMPLE = {"aircraft_reg": "C-GABC", "hours_elapsed": "125.5", "status": "FAIL"}


def test_sign_and_verify_roundtrip():
    sealed = AuditSigner().sign_record(SAMPLE)
    ok, msg = verify_sealed_record(sealed)
    assert ok, msg
    assert msg.startswith("VALID")


def test_seal_block_contents():
    sealed = AuditSigner().sign_record(SAMPLE)
    seal = sealed["seal"]
    assert set(seal) == {"algorithm", "sha256_payload", "public_key_b64", "signature_b64"}
    assert seal["algorithm"] in {"ML-DSA-65 (FIPS 204)", "Ed25519 (Fallback)"}
    assert len(seal["sha256_payload"]) == 64


def test_tampered_field_is_detected():
    sealed = AuditSigner().sign_record(SAMPLE)
    sealed["hours_elapsed"] = "95.0"
    ok, msg = verify_sealed_record(sealed)
    assert not ok
    assert "modified after signing" in msg


def test_tampered_nested_field_is_detected():
    sealed = AuditSigner().sign_record({"extraction": {"hours": {"value": "4820.5"}}})
    sealed["extraction"]["hours"]["value"] = "4821.5"
    ok, _ = verify_sealed_record(sealed)
    assert not ok


def test_forged_signature_is_rejected_even_with_matching_digest():
    """Digest matches but the signature bytes are corrupted -> cryptographic failure."""
    sealed = AuditSigner().sign_record(SAMPLE)
    sig = bytearray(base64.b64decode(sealed["seal"]["signature_b64"]))
    sig[0] ^= 0xFF
    sealed["seal"]["signature_b64"] = base64.b64encode(bytes(sig)).decode()
    ok, msg = verify_sealed_record(sealed)
    assert not ok
    assert "INVALID SIGNATURE" in msg or "VERIFICATION ERROR" in msg


def test_missing_seal_block():
    ok, msg = verify_sealed_record(dict(SAMPLE))
    assert not ok
    assert "Missing cryptographic seal" in msg


def test_seal_not_a_dict():
    ok, msg = verify_sealed_record({**SAMPLE, "seal": "oops"})
    assert not ok and "Missing cryptographic seal" in msg


def test_canonical_bytes_ignore_key_order_and_seal():
    a = canonical_payload_bytes({"b": 1, "a": 2, "seal": {"x": 1}})
    b = canonical_payload_bytes({"a": 2, "b": 1})
    assert a == b


def test_ed25519_fallback_path_roundtrip(monkeypatch):
    monkeypatch.setattr(crypto_seal, "HAS_MLDSA", False)
    signer = AuditSigner()
    assert signer.algorithm == "Ed25519 (Fallback)"
    sealed = signer.sign_record(SAMPLE)
    ok, msg = verify_sealed_record(sealed)
    assert ok, msg
    assert "Ed25519" in msg


def test_mldsa_record_rejected_when_runtime_lacks_support(monkeypatch):
    sealed = AuditSigner().sign_record(SAMPLE)
    if sealed["seal"]["algorithm"].startswith("ML-DSA"):
        monkeypatch.setattr(crypto_seal, "HAS_MLDSA", False)
        ok, msg = verify_sealed_record(copy.deepcopy(sealed))
        assert not ok
        assert "not supported" in msg


def test_self_signed_forgery_currently_verifies_documented_limitation():
    """KNOWN LIMITATION, asserted on purpose so it stays visible.

    The verifier trusts the public key embedded in each record. An attacker who rewrites
    a record and re-signs it with their own key still gets a VALID result. Closing this
    needs a trusted public key pinned outside the record.
    """
    forged = AuditSigner().sign_record({"aircraft_reg": "C-GABC", "hours": "1.0"})
    ok, _ = verify_sealed_record(forged)
    assert ok
