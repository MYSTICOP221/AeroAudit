from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

try:
    from cryptography.hazmat.primitives.asymmetric import mldsa
    HAS_MLDSA = True
except ImportError:
    mldsa = None
    HAS_MLDSA = False


def canonical_payload_bytes(record: dict[str, Any]) -> bytes:
    """Serialize record deterministically (excluding any existing signature block)."""
    clean = {k: v for k, v in record.items() if k != "seal"}
    return json.dumps(clean, sort_keys=True, separators=(",", ":")).encode("utf-8")


class AuditSigner:
    def __init__(self) -> None:
        self.algorithm = "ML-DSA-65 (FIPS 204)" if HAS_MLDSA else "Ed25519 (Fallback)"
        if HAS_MLDSA:
            self._private_key = mldsa.MLDSA65PrivateKey.generate()
        else:
            self._private_key = ed25519.Ed25519PrivateKey.generate()
        self._public_key = self._private_key.public_key()

    def public_key_b64(self) -> str:
        raw = self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        return base64.b64encode(raw).decode("ascii")

    def sign_record(self, record: dict[str, Any]) -> dict[str, Any]:
        payload = canonical_payload_bytes(record)
        digest_hex = hashlib.sha256(payload).hexdigest()
        sig_bytes = self._private_key.sign(payload)

        sealed = dict(record)
        sealed["seal"] = {
            "algorithm": self.algorithm,
            "sha256_payload": digest_hex,
            "public_key_b64": self.public_key_b64(),
            "signature_b64": base64.b64encode(sig_bytes).decode("ascii"),
        }
        return sealed


def verify_sealed_record(sealed_record: dict[str, Any]) -> tuple[bool, str]:
    """Verify SHA-256 payload digest + ML-DSA-65 / Ed25519 signature."""
    seal = sealed_record.get("seal")
    if not isinstance(seal, dict):
        return False, "Missing cryptographic seal block."

    try:
        payload = canonical_payload_bytes(sealed_record)
        actual_digest = hashlib.sha256(payload).hexdigest()
        if actual_digest != seal.get("sha256_payload"):
            return False, "Payload SHA-256 mismatch — record fields were modified after signing."

        sig_bytes = base64.b64decode(seal["signature_b64"])
        pub_bytes = base64.b64decode(seal["public_key_b64"])
        alg = seal.get("algorithm", "")

        if alg.startswith("ML-DSA-65"):
            if not HAS_MLDSA:
                return False, "ML-DSA-65 not supported in this Python cryptography runtime."
            pub_key = mldsa.MLDSA65PublicKey.from_public_bytes(pub_bytes)
        else:
            pub_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)

        pub_key.verify(sig_bytes, payload)
        return True, f"VALID — Verified with {alg} (SHA-256 intact)."

    except InvalidSignature:
        return False, "INVALID SIGNATURE — Cryptographic verification failed (tampered payload or mismatched key)."
    except Exception as exc:
        return False, f"VERIFICATION ERROR — {type(exc).__name__}: {exc}"


if __name__ == "__main__":
    signer = AuditSigner()
    sample = {"aircraft_reg": "C-GABC", "hours_elapsed": "125.5", "status": "FAIL"}
    sealed = signer.sign_record(sample)
    print("Algorithm:", sealed["seal"]["algorithm"])
    print("Valid before tamper:", verify_sealed_record(sealed))

    tampered = dict(sealed)
    tampered["hours_elapsed"] = "95.0"
    print("Valid after tamper:", verify_sealed_record(tampered))