"""MDA-2.2 admission, steps 1-3: receipt schema, signature/trust-root, explicit timestamp mapping.

Standalone and read-only: never modifies source files. Fails closed with reason codes.
No production trust root is shipped; callers must supply one.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

RECEIPT_SCHEMA = "MDA-2.2-RECEIPT-1.0"
TIMESTAMP_CANDIDATES = ("Timestamp", "CandleStart", "CandleEnd")
ALLOWED_MAPPING = ("CandleEnd",)  # policy: bar-end timestamp only
REQUIRED_FIELDS = ("schema", "timeframe", "file_sha256", "timestamp_column",
                   "provider_id", "trust_root_id", "signature")


def canonical_bytes(body: Mapping[str, Any]) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify_signature(receipt: Mapping[str, Any], trust_roots: Mapping[str, Mapping[str, Any]]) -> list[str]:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    root = trust_roots.get(receipt.get("trust_root_id"))
    if root is None:
        return ["TRUST_ROOT_UNKNOWN"]
    if root.get("active") is not True:
        return ["TRUST_ROOT_NOT_ACTIVE"]
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(root["public_key_hex"]))
        body = {k: v for k, v in receipt.items() if k != "signature"}
        key.verify(bytes.fromhex(receipt["signature"]), canonical_bytes(body))
    except (InvalidSignature, ValueError, KeyError, TypeError):
        return ["SIGNATURE_INVALID"]
    return []


def admit_frame(csv_path: str | Path, receipt: Mapping[str, Any] | None,
                trust_roots: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Return an evidence dict. status is ADMITTED only if every check passes."""
    path = Path(csv_path)
    reasons: list[str] = []
    with open(path, newline="") as f:
        header = next(csv.reader(f), [])
    present = [c for c in TIMESTAMP_CANDIDATES if c in header]
    out: dict[str, Any] = {
        "file": path.name,
        "file_sha256": sha256_file(path),
        "timestamp_columns_present": present,
        "timestamp_column_ambiguous": len(present) > 1,
    }

    if not isinstance(receipt, Mapping):
        reasons.append("RECEIPT_MISSING")
    else:
        for field in REQUIRED_FIELDS:
            if receipt.get(field) in (None, ""):
                reasons.append(f"RECEIPT_FIELD_MISSING:{field}")
        if receipt.get("schema") not in (None, RECEIPT_SCHEMA):
            reasons.append("RECEIPT_SCHEMA_MISMATCH")
        if receipt.get("file_sha256") and receipt["file_sha256"] != out["file_sha256"]:
            reasons.append("FILE_HASH_MISMATCH")
        col = receipt.get("timestamp_column")
        if col and col not in ALLOWED_MAPPING:
            reasons.append("TIMESTAMP_MAPPING_NOT_ALLOWED")
        elif col and col not in header:
            reasons.append("TIMESTAMP_MAPPING_COLUMN_ABSENT")
        if not reasons:  # verify signature only on a structurally sound receipt
            reasons += _verify_signature(receipt, trust_roots or {})

    out["reasons"] = reasons
    out["status"] = "ADMITTED" if not reasons else "BLOCKED"
    return out
