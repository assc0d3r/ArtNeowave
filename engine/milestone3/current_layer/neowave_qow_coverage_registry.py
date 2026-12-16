#!/usr/bin/env python3
"""Read-only validator for the official NEoWave Q&A source-coverage matrix.

The module does not scrape websites, infer missing rule text, certify patterns,
or mutate canonical structure. Its purpose is to fail closed when source review,
implementation mapping, or rule-specific test evidence remains open.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "NEOWAVE-QOW-COVERAGE-MATRIX-1.0"
_REQUIRED = {
    "record_id", "source_url", "canonical_source_keys", "question_title",
    "source_type", "source_review_status", "source_text_reviewed",
    "effective_rule", "authority_class", "precedence", "related_source_urls",
    "implementation_location", "implementation_status", "test_evidence",
    "test_evidence_status", "unresolved_status", "unresolved_items",
    "release_gate", "audited_at", "noncertifying_policy",
}


def default_matrix_path() -> Path:
    root = Path(__file__).resolve().parents[3]
    return root / "neowave-corpus" / "QOW_COVERAGE_MATRIX.json"


def load_matrix(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path) if path else default_matrix_path()
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Q&A coverage matrix root must be a JSON object")
    return payload


def validate_matrix(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    records = payload.get("records")
    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append("MATRIX_SCHEMA_VERSION_MISMATCH")
    if not isinstance(records, list) or not records:
        errors.append("MATRIX_RECORDS_MISSING")
        records = []
    ids: set[str] = set()
    urls: set[str] = set()
    release_open = False
    for i, rec in enumerate(records):
        prefix = f"records[{i}]"
        if not isinstance(rec, dict):
            errors.append(f"{prefix}:NOT_OBJECT")
            continue
        for key in sorted(_REQUIRED - rec.keys()):
            errors.append(f"{prefix}:MISSING_{key.upper()}")
        rid, url = rec.get("record_id"), rec.get("source_url")
        if not isinstance(rid, str) or not rid:
            errors.append(f"{prefix}:INVALID_RECORD_ID")
        elif rid in ids:
            errors.append(f"{prefix}:DUPLICATE_RECORD_ID:{rid}")
        else:
            ids.add(rid)
        if not isinstance(url, str) or not url.startswith("https://www.neowave.com/"):
            errors.append(f"{prefix}:NON_CANONICAL_SOURCE_URL")
        elif url in urls:
            errors.append(f"{prefix}:DUPLICATE_CANONICAL_URL:{url}")
        else:
            urls.add(url)
        if not str(rec.get("question_title", "")).strip():
            errors.append(f"{prefix}:TITLE_EMPTY")
        if not str(rec.get("effective_rule", "")).strip():
            errors.append(f"{prefix}:EFFECTIVE_RULE_EMPTY")
        if not str(rec.get("implementation_location", "")).strip():
            errors.append(f"{prefix}:IMPLEMENTATION_LOCATION_EMPTY")
        if not isinstance(rec.get("precedence"), dict):
            errors.append(f"{prefix}:PRECEDENCE_NOT_OBJECT")
        unresolved = rec.get("unresolved_items")
        if not isinstance(unresolved, list):
            errors.append(f"{prefix}:UNRESOLVED_ITEMS_NOT_LIST")
            unresolved = ["MALFORMED_UNRESOLVED_ITEMS"]
        if unresolved and rec.get("unresolved_status") != "OPEN":
            errors.append(f"{prefix}:UNRESOLVED_STATUS_MISMATCH")
        if not unresolved and rec.get("unresolved_status") != "NONE":
            errors.append(f"{prefix}:UNRESOLVED_STATUS_MISMATCH")
        review_status = rec.get("source_review_status")
        if bool(rec.get("source_text_reviewed")) and review_status not in {
            "ANSWER_REVIEWED", "ANSWER_PARTIALLY_REVIEWED", "ARTICLE_CONTEXT_REVIEWED", "INDEX_REVIEWED"
        }:
            errors.append(f"{prefix}:REVIEW_FLAG_INCONSISTENT")
        if not bool(rec.get("source_text_reviewed")):
            release_open = True
        if unresolved or rec.get("implementation_status") in {"PARTIAL", "NOT_VERIFIED"}:
            release_open = True
        if rec.get("release_gate") == "BLOCKING":
            release_open = True
        if not isinstance(rec.get("test_evidence"), list) or not rec.get("test_evidence"):
            errors.append(f"{prefix}:TEST_EVIDENCE_MISSING")
    summary = payload.get("coverage_summary", {})
    declared = summary.get("unique_source_records")
    if declared != len(records):
        errors.append("DECLARED_RECORD_COUNT_MISMATCH")
    if summary.get("release_gate") == "COMPLETE" and release_open:
        errors.append("FALSE_COMPLETE_RELEASE_GATE")
    computed = {
        "schema_valid": not errors,
        "record_count": len(records),
        "unique_record_ids": len(ids),
        "unique_source_urls": len(urls),
        "release_gate": "BLOCKED_INCOMPLETE_SOURCE_REVIEW_OR_TESTING" if release_open else "READY_FOR_HUMAN_RELEASE_REVIEW",
        "errors": errors,
    }
    return computed



def default_visible_ledger_path() -> Path:
    root = Path(__file__).resolve().parents[3]
    return root / "neowave-corpus" / "QOW_VISIBLE_SOURCE_PARITY_LEDGER.json"


def load_visible_ledger(path: str | Path | None = None) -> dict[str, Any]:
    target = Path(path) if path else default_visible_ledger_path()
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Visible Q&A ledger root must be an object")
    return payload


def validate_visible_ledger(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate archive-level provenance, rationales and non-certifying context policy.

    This is deliberately separate from validate_matrix(): the curated rule matrix
    and the one-row-per-visible-index ledger answer different questions. Validation
    never converts index presence into source-body parity.
    """
    errors: list[str] = []
    rows = payload.get("records")
    if payload.get("schema_version") != "NEOWAVE-VISIBLE-QOW-SOURCE-PARITY-LEDGER-2.0":
        errors.append("VISIBLE_LEDGER_SCHEMA_VERSION_MISMATCH")
    if not isinstance(rows, list):
        rows = []
        errors.append("VISIBLE_LEDGER_RECORDS_MISSING")
    expected = payload.get("visible_archive_link_count")
    if expected != 215 or len(rows) != 215:
        errors.append(f"VISIBLE_INDEX_COUNT_MISMATCH:declared={expected};actual={len(rows)}")
    ids: set[int] = set()
    urls: set[str] = set()
    contexts = {"NON_STRUCTURAL_CONTEXT", "EDUCATIONAL_OR_SCOPE_CONTEXT"}
    structural_count = context_count = body_not_adjudicated = source_test_gaps = 0
    for i, row in enumerate(rows):
        prefix = f"records[{i}]"
        if not isinstance(row, dict):
            errors.append(f"{prefix}:NOT_OBJECT")
            continue
        link_id, url = row.get("archive_link_id"), row.get("source_url")
        if not isinstance(link_id, int) or not 16 <= link_id <= 230:
            errors.append(f"{prefix}:INVALID_ARCHIVE_LINK_ID")
        elif link_id in ids:
            errors.append(f"{prefix}:DUPLICATE_ARCHIVE_LINK_ID:{link_id}")
        else:
            ids.add(link_id)
        if not isinstance(url, str) or not url.startswith("https://www.neowave.com/qow/qow-archive-") or not url.endswith(".asp"):
            errors.append(f"{prefix}:INVALID_VISIBLE_QOW_URL")
        elif url in urls:
            errors.append(f"{prefix}:DUPLICATE_SOURCE_URL:{url}")
        else:
            urls.add(url)
        for key in ("question_title", "disposition", "candidate_rule_or_scope_id", "implementation_location", "implementation_mapping_status", "disposition_rationale", "release_gate", "mapping_resolution_status", "mapping_rationale", "mapped_rule_summary", "canonical_gate_integration"):
            if not str(row.get(key, "")).strip():
                errors.append(f"{prefix}:MISSING_{key.upper()}")
        if row.get("disposition") not in {"NON_STRUCTURAL_CONTEXT", "EDUCATIONAL_OR_SCOPE_CONTEXT"} and len(str(row.get("disposition_rationale", "")).strip()) < 60:
            errors.append(f"{prefix}:NON_CONTEXT_RATIONALE_TOO_SHORT")
        if row.get("index_link_status") != "VERIFIED_VISIBLE_ON_OFFICIAL_ARCHIVE_INDEX":
            errors.append(f"{prefix}:INDEX_LINK_NOT_VERIFIED")
        if row.get("answer_body_claims_fully_adjudicated") is not True:
            body_not_adjudicated += 1
        if row.get("source_specific_test_status", "").startswith("MISSING"):
            source_test_gaps += 1
        if row.get("disposition") in contexts:
            context_count += 1
            if not str(row.get("non_structural_disposition_rationale", "")).strip():
                errors.append(f"{prefix}:CONTEXT_RATIONALE_MISSING")
            if row.get("disposition_rationale") != row.get("non_structural_disposition_rationale"):
                errors.append(f"{prefix}:PRIMARY_AND_CONTEXT_RATIONALE_DIVERGE")
            guard = row.get("context_noncertification_guard")
            if not isinstance(guard, dict):
                errors.append(f"{prefix}:CONTEXT_GUARD_MISSING")
            else:
                for flag in ("may_mutate_canonical_structure", "may_certify_candidate", "may_authorize_target_or_eta"):
                    if guard.get(flag) is not False:
                        errors.append(f"{prefix}:CONTEXT_GUARD_NOT_FAIL_CLOSED:{flag}")
        elif str(row.get("disposition", "")).startswith("STRUCTURAL"):
            structural_count += 1
            if row.get("implementation_mapping_status") in {"NOT_MAPPED", "NOT_VERIFIED"}:
                errors.append(f"{prefix}:STRUCTURAL_SOURCE_NOT_MAPPED")
            if row.get("release_gate") not in {"NON_BLOCKING_CONTEXT_ONLY", "REVIEWED_SCOPE_REQUIRED"} and row.get("answer_body_claims_fully_adjudicated") is False and row.get("release_gate") == "COMPLETE":
                errors.append(f"{prefix}:UNJUSTIFIED_COMPLETE_GATE")
    mapping_counts: dict[str, int] = {}
    for row in rows:
        status = str(row.get("mapping_resolution_status", "MISSING"))
        mapping_counts[status] = mapping_counts.get(status, 0) + 1
    # Unresolved owners are valid audit evidence only when explicitly release-blocking.
    for i, row in enumerate(rows):
        if row.get("mapping_resolution_status") == "RULE_OWNER_NOT_RESOLVED_BLOCKING" and not bool(row.get("must_remain_release_blocked")):
            errors.append(f"records[{i}]:UNRESOLVED_OWNER_NOT_BLOCKED")
    count_consistency = {
        "mapping_resolution_status_counts": mapping_counts,
        "index_entries": len(rows),
        "unique_archive_link_ids": len(ids),
        "unique_source_urls": len(urls),
        "structural_sources": structural_count,
        "context_or_scope_sources": context_count,
        "answer_bodies_not_fully_adjudicated": body_not_adjudicated,
        "source_specific_test_gaps": source_test_gaps,
    }
    gate = "BLOCKED_ANSWER_BODY_ADJUDICATION_AND_END_TO_END_RULE_TESTS" if body_not_adjudicated or source_test_gaps or payload.get("release_gate") != "COMPLETE" else "READY_FOR_HUMAN_RELEASE_REVIEW"
    return {"schema_valid": not errors, "release_gate": gate, "counts": count_consistency, "errors": errors,
            "source_body_parity_claimed": False, "structural_mutation_allowed": False}


def full_source_parity_summary(path: str | Path | None = None) -> dict[str, Any]:
    ledger = load_visible_ledger(path)
    return {"ledger_path": str(Path(path) if path else default_visible_ledger_path()),
            "validation": validate_visible_ledger(ledger),
            "noncertifying": True, "structural_mutation_allowed": False}

def audit_summary(path: str | Path | None = None) -> dict[str, Any]:
    payload = load_matrix(path)
    validation = validate_matrix(payload)
    visible = full_source_parity_summary()
    return {"matrix_path": str(Path(path) if path else default_matrix_path()),
            "coverage_summary": payload.get("coverage_summary", {}),
            "validation": validation,
            "visible_source_parity": visible,
            "overall_release_gate": "BLOCKED" if validation.get("release_gate") != "READY_FOR_HUMAN_RELEASE_REVIEW" or visible["validation"].get("release_gate") != "READY_FOR_HUMAN_RELEASE_REVIEW" else "READY_FOR_HUMAN_RELEASE_REVIEW",
            "noncertifying": True,
            "structural_mutation_allowed": False}


if __name__ == "__main__":
    result = audit_summary()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["validation"]["schema_valid"] else 2)
