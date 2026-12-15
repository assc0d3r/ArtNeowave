"""Read-only NEOWAVE source corpus loader and provenance gate.

The corpus is source evidence only. It never mutates L1-L7, structural state, or
certification state. OCR-derived content remains provisional until its registry
item is human-verified.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ENGINE = "NEOWAVE-SOURCE-CORPUS-1.1"
MASTER_BIBLE_MANIFEST = "MASTER_BIBLE_SOURCE_V2.json"
CORPUS_DIR_NAME = "neowave-corpus"
PROVISIONAL_STATUS = "SOURCE_ATTESTATION_PENDING"
VERIFIED_STATUSES = {"VERIFIED_IMAGE_READ", "VERIFIED_FIGURE_IMAGE_READ", "VERIFIED_PDF_CITED"}
CONFLICT_STATUS = "CONFLICT_DETECTED"
STRUCTURAL_MUTATION_ALLOWED = False
CERTIFICATION_AUTHORITY = "NONE"


def corpus_root(runtime_root: str | Path) -> Path:
    return Path(runtime_root) / CORPUS_DIR_NAME


def load_index(runtime_root: str | Path) -> dict[str, Any]:
    return json.loads((corpus_root(runtime_root) / "INDEX.json").read_text(encoding="utf-8"))


def load_master_bible(runtime_root: str | Path) -> dict[str, Any]:
    return json.loads((corpus_root(runtime_root) / MASTER_BIBLE_MANIFEST).read_text(encoding="utf-8"))

def load_registry(runtime_root: str | Path) -> dict[str, Any]:
    return json.loads((corpus_root(runtime_root) / "verification_registry.json").read_text(encoding="utf-8"))


def load_chapter(runtime_root: str | Path, chapter: int) -> dict[str, Any]:
    idx = load_index(runtime_root)
    match = next((x for x in idx["chapters"] if int(x["n"]) == int(chapter)), None)
    if match is None:
        raise KeyError(f"chapter {chapter} not present in corpus")
    return json.loads((corpus_root(runtime_root) / match["file"]).read_text(encoding="utf-8"))


def provenance_for(runtime_root: str | Path, verification_key: str) -> dict[str, Any]:
    registry = load_registry(runtime_root)
    item = (registry.get("items") or {}).get(verification_key)
    if item is None:
        return {
            "status": "SOURCE_NOT_AVAILABLE",
            "provenance": PROVISIONAL_STATUS,
            "eligible_for_book_authority": False,
            "verification_key": verification_key,
            "reason": "VERIFICATION_KEY_NOT_FOUND",
        }
    status = str(item.get("status", PROVISIONAL_STATUS)).upper()
    if status == CONFLICT_STATUS:
        return {
            "status": status,
            "provenance": status,
            "eligible_for_book_authority": False,
            "verification_key": verification_key,
            "page": item.get("page"),
            "reason": "CONFLICT_DETECTED_FAIL_CLOSED",
        }
    verified = status in VERIFIED_STATUSES
    pending_basis = str(item.get("evidence_basis") or PROVISIONAL_STATUS)
    return {
        "status": status,
        "provenance": "BOOK" if verified else pending_basis,
        "eligible_for_book_authority": verified,
        "verification_key": verification_key,
        "page": item.get("page"),
        "risk": item.get("risk"),
    }


def contract_snapshot() -> dict[str, Any]:
    return {
        "engine": ENGINE,
        "read_only": True,
        "structural_mutation_allowed": STRUCTURAL_MUTATION_ALLOWED,
        "certification_authority": CERTIFICATION_AUTHORITY,
        "unverified_policy": "PROVISIONAL",
        "conflict_policy": "FAIL_CLOSED",
        "source_rule_citation_required": True,
        "master_bible_source_manifest": MASTER_BIBLE_MANIFEST,
        "master_bible_source_sha256": "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585",
        "master_bible_scope": "NEELY_1990_ONLY",
        "corpus_is_runtime_read_only": True,
    }


def verify_corpus_integrity(runtime_root: str | Path) -> dict[str, Any]:
    root = corpus_root(runtime_root)
    manifest = json.loads((root / "CORPUS_MANIFEST.json").read_text(encoding="utf-8"))
    mismatches = []
    import hashlib
    for row in manifest.get("files", []):
        p = Path(runtime_root) / row["path"]
        if not p.exists():
            mismatches.append({"path": row["path"], "expected": row["sha256"], "actual": None})
            continue
        actual = hashlib.sha256(p.read_bytes()).hexdigest()
        if actual != row["sha256"]:
            mismatches.append({"path": row["path"], "expected": row["sha256"], "actual": actual})
    return {
        "status": "PASS" if not mismatches else "FAIL",
        "manifest_file_count": manifest.get("file_count"),
        "mismatches": mismatches,
        "human_verified": load_index(runtime_root).get("metadata", {}).get("human_verified", False),
    }
