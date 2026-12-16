#!/usr/bin/env python3
"""Chapter 7 structural-evidence engine with exact upstream identity binding.

Chapter 7 is permanently non-gating. It has no final-lock grant or veto
authority, cannot select a canonical count, and cannot mutate structure.
Every evaluated candidate must carry a recomputable CH3-CH4-CH5 composite
identity and an applicable content-bound CH6 evidence receipt. The receipt is
an orchestration/audit binding, not a cryptographic signature or provider
identity assertion.
"""
from __future__ import annotations

import hashlib
from copy import deepcopy
import json
import re
import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ENGINE = "CH7-CONCLUSIONS-1.8-COMPLETE-DEGREE-REGISTRY-AND-SAME-DEGREE-EVIDENCE-NON-GATING"
COMPLEXITY_TREE_SCHEMA = "NEOWAVE_CH7_VERIFIED_STRUCTURE_TREE_V1"
COMPLEXITY_ENGINE = "CH7-RECURSIVE-COMPLEXITY-1.1-SOURCE-DEFINED-VERIFIED-CHILD-STRUCTURES"
MAX_COMPLEXITY_TREE_DEPTH = 16
MAX_COMPLEXITY_TREE_NODES = 256
IDENTITY_SCHEMA = "NEOWAVE_CH3_CH4_CH5_IMMUTABLE_CANDIDATE_IDENTITY_V1"
CH6_RECEIPT_SCHEMA = "CH7_APPLICABLE_CH6_EVIDENCE_RECEIPT_V1"
MASTER_BIBLE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
COMPLEXITY_SOURCE = {
    "source_pdf_sha256": MASTER_BIBLE_SHA256,
    "printed_pages": "7-6..7-17",
    "physical_pdf_pages": [266, 277],
    "interpretive_anchors": {
        "monowave_and_polywave": "7-6..7-8",
        "multiwave_maximum_same_degree_impulse": "7-9..7-13",
        "complex_multiwave_non_additive_example": "7-13",
        "macrowave_minimum_and_level": "7-14..7-17",
    },
    "rules": ["MONOWAVE_LEVEL_0", "VISIBLE_COMPLETED_PATTERN_AUTOMATIC_LEVEL_1",
              "ADD_MAXIMUM_SAME_DEGREE_IMPULSIVE_SEGMENT_COMPLEXITY",
              "MULTIWAVE_LEVEL_2", "COMPLEX_MULTIWAVE_USES_MAX_NOT_SUM",
              "MACROWAVE_MINIMUM_MULTI_AND_POLYWAVE",
              "UNDERLINE_COUNT_EQUALS_COMPLEXITY_LEVEL",
              "NON_IMPULSIVE_CORRECTIVE_SUBDIVISIONS_DO_NOT_INCREASE_PARENT_COMPLEXITY",
              "SAME_OR_ADJACENT_COMPLEXITY_LEVELS_ARE_GENERAL_SAME_DEGREE_COMPATIBILITY_GUIDANCE_ONLY"],
}
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _load_degree_title_symbol_engine():
    """Load the source-exact Figure 7-8 Degree registry and evidence checker."""
    path = Path(__file__).resolve().parent / "NEOWAVE_CH7_DEGREE_TITLE_SYMBOL_ENGINE_V1.py"
    name = "neowave_ch7_degree_title_symbol_engine"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError("CH7_DEGREE_TITLE_SYMBOL_ENGINE_UNAVAILABLE")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module


def _canonical_bytes(value: Any) -> bytes:
    # This is the exact encoding used by the CH3->CH5 immutable identity bridge.
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      default=str, allow_nan=False).encode("utf-8")


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _valid_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value.lower()))


def _r(rule_id: str, status: str, detail: str, evidence: Optional[Any] = None) -> Dict[str, Any]:
    return {"rule_id": rule_id, "status": status, "detail": detail,
            "evidence": evidence if evidence is not None else []}


def _status(rows: Sequence[Mapping[str, Any]]) -> str:
    if any(row.get("status") in ("FAIL", "FAILED_VALIDATION") for row in rows):
        return "FAIL"
    if any(row.get("status") == "UNTESTABLE" for row in rows):
        return "UNTESTABLE"
    return "PASS"


def _candidate_value(payload: Mapping[str, Any], pattern: Mapping[str, Any], key: str) -> Any:
    """Read identity fields from the candidate envelope, then its pattern body."""
    if key in payload:
        return payload.get(key)
    return pattern.get(key)


def validate_candidate_identity(payload: Mapping[str, Any], pattern: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Recompute and validate the exact CH3-CH4-CH5 candidate identity.

    The lookup key is the CH5 immutable identity SHA-256 plus the complete
    CH3-CH4-CH5 composite SHA-256. Candidate ID is assertion metadata only.
    This check proves content
    consistency only; it does not authenticate a source provider or signer.
    """
    pattern = pattern if isinstance(pattern, Mapping) else {}
    candidate_id = _candidate_value(payload, pattern, "candidate_id")
    envelope = _candidate_value(payload, pattern, "ch3_ch4_ch5_candidate_identity")
    declared = _candidate_value(payload, pattern, "ch3_ch4_ch5_candidate_identity_sha256")
    ch5_sha = _candidate_value(payload, pattern, "chapter5_immutable_identity_sha256")
    missing: List[str] = []
    errors: List[str] = []

    if not isinstance(candidate_id, str) or not candidate_id.strip():
        missing.append("CANDIDATE_ID_MISSING")
    if not isinstance(envelope, Mapping):
        missing.append("CH3_CH4_CH5_IDENTITY_ENVELOPE_MISSING")
    if not _valid_sha(declared):
        missing.append("CH3_CH4_CH5_COMPOSITE_SHA256_MISSING_OR_INVALID")
    if not _valid_sha(ch5_sha):
        missing.append("CH5_IMMUTABLE_IDENTITY_SHA256_MISSING_OR_INVALID")

    if not isinstance(envelope, Mapping):
        return {
            "status": "UNTESTABLE" if missing else "FAIL", "valid": False,
            "candidate_id": candidate_id, "identity_sha256": declared,
            "chapter5_immutable_identity_sha256": ch5_sha,
            "errors": errors, "missing": missing,
            "authority": "CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED",
        }

    if envelope.get("schema") != IDENTITY_SCHEMA:
        errors.append("CH3_CH4_CH5_IDENTITY_SCHEMA_MISMATCH")
    if candidate_id and envelope.get("candidate_id") != candidate_id:
        errors.append("CH3_CH4_CH5_CANDIDATE_ID_MISMATCH")
    try:
        recomputed = _sha256(envelope)
    except (TypeError, ValueError) as exc:
        recomputed = None
        errors.append(f"CH3_CH4_CH5_IDENTITY_NOT_CANONICAL_JSON:{type(exc).__name__}")
    if _valid_sha(declared) and recomputed != str(declared).lower():
        errors.append("CH3_CH4_CH5_COMPOSITE_IDENTITY_HASH_MISMATCH")

    ch3 = envelope.get("ch3") if isinstance(envelope.get("ch3"), Mapping) else None
    ch4 = envelope.get("ch4") if isinstance(envelope.get("ch4"), Mapping) else None
    ch5 = envelope.get("ch5") if isinstance(envelope.get("ch5"), Mapping) else None
    if ch3 is None:
        missing.append("CH3_IDENTITY_COMPONENT_MISSING")
    if ch4 is None:
        missing.append("CH4_IDENTITY_COMPONENT_MISSING")
    if ch5 is None:
        missing.append("CH5_IDENTITY_COMPONENT_MISSING")

    if ch3 is not None:
        for field in ("source_snapshot_sha256", "wave_ledger_sha256", "pivot_ledger_sha256", "handoff_provenance_sha256"):
            if not _valid_sha(ch3.get(field)):
                missing.append(f"CH3_{field.upper()}_MISSING_OR_INVALID")
        provenance = ch3.get("handoff_provenance")
        if not isinstance(provenance, Mapping):
            missing.append("CH3_HANDOFF_PROVENANCE_MISSING")
        elif _valid_sha(ch3.get("handoff_provenance_sha256")):
            try:
                if _sha256(dict(provenance)) != str(ch3.get("handoff_provenance_sha256")).lower():
                    errors.append("CH3_HANDOFF_PROVENANCE_HASH_MISMATCH")
            except (TypeError, ValueError):
                errors.append("CH3_HANDOFF_PROVENANCE_NOT_CANONICAL_JSON")
        supplied_provenance = _candidate_value(payload, pattern, "ch3_handoff_provenance")
        if supplied_provenance is not None and supplied_provenance != provenance:
            errors.append("CH3_HANDOFF_PROVENANCE_CANDIDATE_MISMATCH")

    if ch4 is not None:
        csea_set = ch3.get("csea_alternative_set_envelope")
        csea_set_sha = ch3.get("csea_alternative_set_envelope_sha256")
        if csea_set is not None:
            if (not isinstance(csea_set, Mapping) or csea_set.get("schema") != "CH5_CSEA_ALTERNATIVE_SET_ENVELOPE_V1"
                    or not _valid_sha(csea_set_sha) or _sha256({k: v for k, v in csea_set.items() if k != 'envelope_sha256'}) != str(csea_set_sha).lower()
                    or csea_set.get("envelope_sha256") != csea_set_sha):
                errors.append("CSEA_ALTERNATIVE_SET_ENVELOPE_INVALID")
            else:
                alternatives = csea_set.get("alternatives")
                if not isinstance(alternatives, list) or not alternatives:
                    missing.append("CSEA_ALTERNATIVE_SET_EMPTY_OR_MISSING")
                for alt in alternatives or []:
                    if (not isinstance(alt, Mapping) or not isinstance(alt.get("evidence_envelope"), Mapping)
                            or not _valid_sha(alt.get("evidence_envelope_sha256"))
                            or _sha256(dict(alt.get("evidence_envelope"))) != str(alt.get("evidence_envelope_sha256")).lower()):
                        errors.append("CSEA_ALTERNATIVE_EVIDENCE_ENVELOPE_INVALID")
                    elif alt["evidence_envelope"].get("timeframe") != envelope.get("timeframe"):
                        errors.append("CSEA_ALTERNATIVE_TIMEFRAME_MISMATCH")
                    elif alt["evidence_envelope"].get("ordered_source_wave_ids") != ch4.get("ordered_wave_ids"):
                        errors.append("CSEA_ALTERNATIVE_CH4_WAVE_IDENTITY_MISMATCH")
                if csea_set.get("selection") != "NONE_ALL_ALTERNATIVES_RETAINED":
                    errors.append("CSEA_ALTERNATIVE_SELECTION_OR_DROPPING_NOT_PERMITTED")
                selected_csea = ch3.get("csea_candidate_evidence_envelope")
                selected_csea_sha = ch3.get("csea_candidate_evidence_envelope_sha256")
                if (not isinstance(selected_csea, Mapping) or not _valid_sha(selected_csea_sha)
                        or _sha256(dict(selected_csea)) != str(selected_csea_sha).lower()):
                    errors.append("CSEA_SELECTED_ALTERNATIVE_ENVELOPE_MISSING_OR_INVALID")
                else:
                    selected_matches = [alt for alt in alternatives or [] if isinstance(alt, Mapping)
                        and alt.get("candidate_id") == candidate_id
                        and alt.get("evidence_envelope_sha256") == selected_csea_sha
                        and alt.get("pattern_family") == ch3.get("csea_candidate_family_hypothesis")]
                    if len(selected_matches) != 1:
                        errors.append("CSEA_SELECTED_ALTERNATIVE_NOT_UNIQUELY_IN_SEALED_SET")
        for field in ("source_candidate_sha256", "source_handoff_sha256", "pivot_ledger_sha256"):
            if not _valid_sha(ch4.get(field)):
                missing.append(f"CH4_{field.upper()}_MISSING_OR_INVALID")
        wave_ids = ch4.get("ordered_wave_ids")
        if not isinstance(wave_ids, list) or not wave_ids:
            missing.append("CH4_ORDERED_WAVE_IDS_MISSING")
        structure_labels = ch4.get("structure_labels")
        if (not isinstance(structure_labels, list) or not structure_labels
                or not isinstance(wave_ids, list) or len(structure_labels) != len(wave_ids)):
            missing.append("CH4_IDENTITY_BOUND_ORDERED_STRUCTURE_LABELS_MISSING_OR_LENGTH_MISMATCH")
        elif any(not isinstance(label, str) or not label.strip() for label in structure_labels):
            missing.append("CH4_IDENTITY_BOUND_STRUCTURE_LABEL_INVALID")

    if ch5 is not None:
        for field in ("immutable_identity_sha256", "specialist_bundle_sha256", "source_pdf_sha256"):
            if not _valid_sha(ch5.get(field)):
                missing.append(f"CH5_{field.upper()}_MISSING_OR_INVALID")
        if _valid_sha(ch5_sha) and ch5.get("immutable_identity_sha256") != str(ch5_sha).lower():
            errors.append("CH5_IMMUTABLE_IDENTITY_LINK_MISMATCH")
        if ch5.get("source_pdf_sha256") and ch5.get("source_pdf_sha256") != MASTER_BIBLE_SHA256:
            errors.append("CH5_SOURCE_AUTHORITY_HASH_MISMATCH")
        specialist = _candidate_value(payload, pattern, "chapter5_specialist_evidence")
        if isinstance(specialist, Mapping):
            if specialist.get("immutable_identity_sha256") != ch5.get("immutable_identity_sha256"):
                errors.append("CH5_SPECIALIST_EVIDENCE_IDENTITY_MISMATCH")

    if isinstance(payload, Mapping) and isinstance(pattern, Mapping):
        outer_timeframe = payload.get("timeframe")
        inner_timeframe = pattern.get("timeframe")
        envelope_timeframe = envelope.get("timeframe")
        if outer_timeframe is not None and envelope_timeframe is not None and outer_timeframe != envelope_timeframe:
            errors.append("CH3_CH4_CH5_TIMEFRAME_CANDIDATE_MISMATCH")
        if inner_timeframe is not None and envelope_timeframe is not None and inner_timeframe != envelope_timeframe:
            errors.append("CH3_CH4_CH5_TIMEFRAME_PATTERN_MISMATCH")

    valid = not missing and not errors
    state = "PASS" if valid else "FAIL" if errors else "UNTESTABLE"
    return {
        "status": state, "valid": valid,
        "candidate_id": candidate_id,
        "identity_sha256": declared,
        "recomputed_identity_sha256": recomputed,
        "chapter5_immutable_identity_sha256": ch5_sha,
        "errors": sorted(set(errors)), "missing": sorted(set(missing)),
        "match_key": [ch5_sha, declared],
        "authority": "CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED",
    }


def validate_ch6_receipt(receipt: Any, identity: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate a content-bound receipt created from the corresponding CH6 row."""
    if receipt is None:
        return {"status": "UNTESTABLE", "valid": False,
                "errors": ["APPLICABLE_CH6_EVIDENCE_RECEIPT_MISSING"],
                "authority": "CONTENT_BOUND_NOT_AUTHENTICATED"}
    if not isinstance(receipt, Mapping):
        return {"status": "FAIL", "valid": False,
                "errors": ["CH6_EVIDENCE_RECEIPT_NOT_A_MAPPING"],
                "authority": "CONTENT_BOUND_NOT_AUTHENTICATED"}

    errors: List[str] = []
    missing: List[str] = []
    required = (
        "candidate_id", "ch3_ch4_ch5_candidate_identity_sha256",
        "chapter5_immutable_identity_sha256", "ch6_engine", "ch6_candidate_status",
        "ch6_candidate_audit_sha256", "ch6_candidate_branch_identity_sha256",
        "ch6_upstream_identity_valid", "ch6_upstream_identity_sha256",
        "ch6_aggregate_determinism_sha256", "ch6_upstream_candidate_evidence_envelope",
        "ch6_upstream_candidate_evidence_envelope_sha256",
        "ch6_candidate_final_lock_permitted", "receipt_sha256",
    )
    for field in required:
        if field not in receipt or receipt.get(field) is None:
            missing.append(f"CH6_RECEIPT_{field.upper()}_MISSING")
    if receipt.get("schema") != CH6_RECEIPT_SCHEMA:
        errors.append("CH6_EVIDENCE_RECEIPT_SCHEMA_MISMATCH")

    if identity.get("valid") is True:
        if receipt.get("candidate_id") != identity.get("candidate_id"):
            errors.append("CH6_RECEIPT_CANDIDATE_ID_MISMATCH")
        if receipt.get("ch3_ch4_ch5_candidate_identity_sha256") != identity.get("identity_sha256"):
            errors.append("CH6_RECEIPT_COMPOSITE_IDENTITY_MISMATCH")
        if receipt.get("chapter5_immutable_identity_sha256") != identity.get("chapter5_immutable_identity_sha256"):
            errors.append("CH6_RECEIPT_CH5_IDENTITY_MISMATCH")
        if receipt.get("ch6_upstream_identity_sha256") != identity.get("identity_sha256"):
            errors.append("CH6_RECEIPT_UPSTREAM_IDENTITY_MISMATCH")

    if receipt.get("ch6_upstream_identity_valid") is not True:
        errors.append("CH6_UPSTREAM_IDENTITY_NOT_VALID")
    if receipt.get("ch6_candidate_final_lock_permitted") is not False:
        errors.append("CH6_CANDIDATE_FINAL_LOCK_FIELD_NOT_FALSE")
    if not str(receipt.get("ch6_engine") or "").startswith("CH6-"):
        errors.append("CH6_ENGINE_IDENTITY_MISSING_OR_INVALID")
    for field in ("ch6_candidate_audit_sha256", "ch6_candidate_branch_identity_sha256",
                  "ch6_upstream_identity_sha256", "ch6_aggregate_determinism_sha256"):
        if field in receipt and not _valid_sha(receipt.get(field)):
            errors.append(f"{field.upper()}_INVALID")
    # The full upstream evidence envelope is the binding object. Array index is
    # deliberately not required, validated, or consulted for identity.
    upstream_envelope = receipt.get("ch6_upstream_candidate_evidence_envelope")
    upstream_envelope_sha = receipt.get("ch6_upstream_candidate_evidence_envelope_sha256")
    if not isinstance(upstream_envelope, Mapping):
        missing.append("CH6_UPSTREAM_CANDIDATE_EVIDENCE_ENVELOPE_MISSING")
    elif not _valid_sha(upstream_envelope_sha) or _sha256(dict(upstream_envelope)) != str(upstream_envelope_sha).lower():
        errors.append("CH6_UPSTREAM_CANDIDATE_EVIDENCE_ENVELOPE_HASH_MISMATCH")
    elif identity.get("valid") is True:
        if upstream_envelope.get("candidate_id") != identity.get("candidate_id"):
            errors.append("CH6_UPSTREAM_ENVELOPE_CANDIDATE_METADATA_MISMATCH")
        if upstream_envelope.get("ch3_ch4_ch5_candidate_identity_sha256") != identity.get("identity_sha256"):
            errors.append("CH6_UPSTREAM_ENVELOPE_COMPOSITE_IDENTITY_MISMATCH")

    declared_receipt_sha = receipt.get("receipt_sha256")
    if _valid_sha(declared_receipt_sha):
        body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
        try:
            if _sha256(body) != str(declared_receipt_sha).lower():
                errors.append("CH6_RECEIPT_CONTENT_HASH_MISMATCH")
        except (TypeError, ValueError):
            errors.append("CH6_RECEIPT_NOT_CANONICAL_JSON")
    else:
        missing.append("CH6_RECEIPT_SHA256_MISSING_OR_INVALID")

    valid = not errors and not missing and identity.get("valid") is True
    state = "PASS" if valid else "FAIL" if errors else "UNTESTABLE"
    return {
        "status": state, "valid": valid,
        "receipt_sha256": declared_receipt_sha,
        "ch6_engine": receipt.get("ch6_engine"),
        "ch6_candidate_status": receipt.get("ch6_candidate_status"),
        "ch6_upstream_candidate_evidence_envelope_sha256": receipt.get("ch6_upstream_candidate_evidence_envelope_sha256"),
        "errors": sorted(set(errors)), "missing": sorted(set(missing)),
        "authority": "CONTENT_BOUND_NOT_AUTHENTICATED_OR_PROVIDER_SIGNED",
    }


def _base_authority() -> Dict[str, Any]:
    return {
        "authority_scope": "STRUCTURAL_EVIDENCE_ONLY",
        "gating_role": "NON_GATING_DIAGNOSTIC",
        "certification_authority": "NONE",
        "final_lock_authority": "NONE",
        "final_lock_permitted": False,
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "independent_final_lock_authority": False,
        "canonical_selection": "NONE",
        "structural_mutation_allowed": False,
    }


# Source-defined compaction map: Mastering Elliott Wave, Chapter 7, printed 7-2,
# physical PDF page 262. Figure 7-1/7-2 illustration: printed 7-3, physical 263.
# The X-wave rule is a separate precedence branch and overrides the five named
# standard-series rows when an X-wave is present immediately before compaction.
COMPACTION_MAP_VERSION = "CH7-COMPACTION-MAP-1.0-SOURCE-EXACT-A-TO-F"
COMPACTION_SOURCE = {
    "source_pdf_sha256": MASTER_BIBLE_SHA256,
    "printed_page": "7-2",
    "physical_pdf_page": 262,
    "figure_printed_page": "7-3",
    "figure_physical_pdf_page": 263,
}
COMPACTION_MAP = (
    {"rule_id": "CH7-COMP-MAP-A", "family": "TRENDING_IMPULSE", "sequence": ["5", "3", "5", "3", "5"], "base_structure": ":5", "source_item": "A"},
    {"rule_id": "CH7-COMP-MAP-B", "family": "ZIGZAG", "sequence": ["5", "3", "5"], "base_structure": ":3", "source_item": "B"},
    {"rule_id": "CH7-COMP-MAP-C", "family": "FLAT", "sequence": ["3", "3", "5"], "base_structure": ":3", "source_item": "C"},
    {"rule_id": "CH7-COMP-MAP-D", "family": "TRIANGLE", "sequence": ["3", "3", "3", "3", "3"], "base_structure": ":3", "source_item": "D"},
    {"rule_id": "CH7-COMP-MAP-E", "family": "TERMINAL_IMPULSE", "sequence": ["3", "3", "3", "3", "3"], "base_structure": ":5", "source_item": "E"},
    {"rule_id": "CH7-COMP-MAP-F", "family": "ANY_PATTERN_CONTAINING_X_WAVE", "sequence": None, "base_structure": ":3", "source_item": "F"},
)
_COMPACTION_FAMILY_ALIASES = {
    "TRENDING_IMPULSE": "TRENDING_IMPULSE",
    "TRENDING IMPULSE": "TRENDING_IMPULSE",
    "TRENDING_IMPULSION": "TRENDING_IMPULSE",
    "IMPULSION": "TRENDING_IMPULSE",  # CH4 Figure-4.3 name for the trending row.
    "ZIGZAG": "ZIGZAG",
    "FLAT": "FLAT",
    "TRIANGLE": "TRIANGLE",
    "TERMINAL": "TERMINAL_IMPULSE",  # CH4 Figure-4.3 terminal-series name.
    "TERMINAL_IMPULSE": "TERMINAL_IMPULSE",
    "TERMINAL IMPULSE": "TERMINAL_IMPULSE",
}


def _compaction_label_class(value: Any) -> Optional[str]:
    """Map an identity-bound CH4 Structure label to its base :3/:5 class.

    Only the final 3/5 Structure class is read. X-wave labels are identified by
    the source's lowercase x:c3 notation (case-insensitive for parsing only).
    Other labels are not guessed or coerced.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    token = value.strip().replace(" ", "").upper()
    if token in {"X-WAVE", "X_WAVE", "XWAVE", "X:C3", "X:3"}:
        return "X_WAVE"
    # Structure labels have one leading colon, optional source position
    # indicator letters, and a terminal base Structure digit. Do not accept
    # arbitrary suffix lookalikes such as "junk3" or malformed "::3".
    match = re.fullmatch(r":[A-Z]{0,3}([35])", token)
    return match.group(1) if match else None


def resolve_compaction_map(pattern: Mapping[str, Any], identity: Mapping[str, Any],
                           ch6_binding: Mapping[str, Any]) -> Dict[str, Any]:
    """Resolve A-F only from exact, ordered CH4 labels within the composite identity.

    This returns a source-map result, not a mutation or permission to compact.
    The result is UNTESTABLE until the exact CH3-CH5 identity and applicable CH6
    receipt are valid and the CH6 candidate row itself is PASS.
    """
    base_out = {
        "engine": COMPACTION_MAP_VERSION,
        "source": dict(COMPACTION_SOURCE),
        "source_rule_ids": [x["rule_id"] for x in COMPACTION_MAP],
        "status": "UNTESTABLE",
        "rule_id": None,
        "family": None,
        "observed_sequence": [],
        "expected_sequence": None,
        "computed_base_structure": None,
        "claimed_base_structure": pattern.get("base_structure"),
        "x_wave_override": False,
        "compaction_action_performed": False,
        "canonical_selection": "NONE",
        "structural_mutation_allowed": False,
        "authority": "SOURCE_MAP_EVIDENCE_ONLY_NONCERTIFYING",
        "reasons": [],
    }
    if identity.get("valid") is not True:
        base_out["reasons"].append("EXACT_CH3_CH4_CH5_IDENTITY_NOT_VALID")
        base_out["status"] = "FAIL" if identity.get("status") == "FAIL" else "UNTESTABLE"
        return base_out
    if ch6_binding.get("valid") is not True:
        base_out["reasons"].append("EXACT_APPLICABLE_CH6_RECEIPT_NOT_VALID")
        base_out["status"] = "FAIL" if ch6_binding.get("status") == "FAIL" else "UNTESTABLE"
        return base_out
    if ch6_binding.get("ch6_candidate_status") != "PASS":
        base_out["reasons"].append("CH6_CANDIDATE_NOT_PASS; COMPACTION_PREREQUISITE_NOT_ESTABLISHED")
        base_out["status"] = "FAIL" if ch6_binding.get("ch6_candidate_status") == "FAIL" else "UNTESTABLE"
        return base_out

    envelope = pattern.get("ch3_ch4_ch5_candidate_identity")
    if not isinstance(envelope, Mapping):
        # The validated envelope is usually on the candidate wrapper. The
        # caller supplies the validated identity object as a private argument
        # below; never fall back to a bare candidate ID.
        envelope = pattern.get("_validated_identity_envelope")
    ch4 = envelope.get("ch4") if isinstance(envelope, Mapping) and isinstance(envelope.get("ch4"), Mapping) else None
    if ch4 is None:
        base_out["reasons"].append("CH4_IDENTITY_COMPONENT_UNAVAILABLE")
        return base_out
    source_labels = ch4.get("structure_labels")
    wave_ids = ch4.get("ordered_wave_ids")
    if not isinstance(source_labels, list) or not source_labels or not isinstance(wave_ids, list) or len(source_labels) != len(wave_ids):
        base_out["reasons"].append("IDENTITY_BOUND_ORDERED_STRUCTURE_LABELS_AND_WAVE_IDS_REQUIRED")
        return base_out
    if any(not isinstance(w, str) or not w.strip() for w in wave_ids) or len(set(wave_ids)) != len(wave_ids):
        base_out["reasons"].append("IDENTITY_BOUND_WAVE_IDS_MISSING_OR_DUPLICATED")
        base_out["status"] = "FAIL"
        return base_out

    supplied_labels = pattern.get("structure_labels")
    if supplied_labels is not None and supplied_labels != source_labels:
        base_out["reasons"].append("CALLER_STRUCTURE_LABELS_DIFFER_FROM_COMPOSITE_IDENTITY")
        base_out["status"] = "FAIL"
        return base_out
    raw_family = (pattern.get("structure_series") or pattern.get("structure_series_name") or
                  pattern.get("pattern_family") or ch4.get("structure_series_name"))
    identity_family = ch4.get("structure_series_name")
    if not isinstance(raw_family, str) or not raw_family.strip() or not isinstance(identity_family, str) or not identity_family.strip():
        base_out["reasons"].append("SOURCE_BOUND_STRUCTURE_SERIES_FAMILY_REQUIRED")
        return base_out
    raw_family_key = raw_family.strip().upper().replace("-", "_")
    identity_family_key = identity_family.strip().upper().replace("-", "_")
    raw_family_canonical = _COMPACTION_FAMILY_ALIASES.get(raw_family_key, raw_family_key)
    identity_family_canonical = _COMPACTION_FAMILY_ALIASES.get(identity_family_key, identity_family_key)
    if raw_family_canonical != identity_family_canonical:
        # Aliases may name the same source series, but no caller may reclassify
        # a trending Impulsion as a Terminal (or Triangle as Terminal).
        base_out["reasons"].append("CALLER_STRUCTURE_SERIES_DIFFERS_FROM_COMPOSITE_IDENTITY")
        base_out["status"] = "FAIL"
        return base_out

    observed = [_compaction_label_class(x) for x in source_labels]
    if any(x is None for x in observed):
        base_out["reasons"].append("UNSUPPORTED_OR_MALFORMED_SOURCE_STRUCTURE_LABEL")
        base_out["status"] = "UNTESTABLE"
        return base_out
    base_out["observed_sequence"] = observed
    normalized_raw_family = raw_family.strip().upper().replace("-", "_")
    family = _COMPACTION_FAMILY_ALIASES.get(normalized_raw_family)
    if family is None and normalized_raw_family == "IMPULSION":
        family = "TRENDING_IMPULSE"
    base_out["family"] = family or normalized_raw_family

    # Rule F precedes A-E: any X-wave present immediately before compaction
    # is compacted to :3 regardless of the surrounding named pattern series.
    x_positions = [i for i, value in enumerate(observed) if value == "X_WAVE"]
    if x_positions:
        selected = next(x for x in COMPACTION_MAP if x["source_item"] == "F")
        computed = selected["base_structure"]
        base_out.update({"status": "PASS", "rule_id": selected["rule_id"],
                         "family": selected["family"], "expected_sequence": None,
                         "computed_base_structure": computed, "x_wave_override": True,
                         "x_wave_positions": x_positions,
                         "reasons": ["SOURCE_RULE_F_APPLIES_TO_ANY_PATTERN_CONTAINING_X_WAVES_IMMEDIATELY_BEFORE_COMPACTION"]})
    else:
        selected = next((x for x in COMPACTION_MAP if x["family"] == family), None)
        if selected is None:
            base_out["status"] = "FAIL"
            base_out["reasons"].append("STRUCTURE_SERIES_NOT_IN_SOURCE_DEFINED_COMPACTION_MAP")
            return base_out
        base_out["rule_id"] = selected["rule_id"]
        base_out["expected_sequence"] = list(selected["sequence"])
        if observed != selected["sequence"]:
            base_out["status"] = "FAIL"
            base_out["reasons"].append("OBSERVED_ORDERED_STRUCTURE_SEQUENCE_DOES_NOT_MATCH_SOURCE_MAP")
            return base_out
        computed = selected["base_structure"]
        base_out.update({"status": "PASS", "computed_base_structure": computed,
                         "reasons": [f"SOURCE_RULE_{selected['source_item']}_EXACT_SEQUENCE_MATCH"]})

    claimed = pattern.get("base_structure")
    if claimed is not None and claimed != computed:
        base_out["status"] = "FAIL"
        base_out["reasons"].append("CLAIMED_BASE_STRUCTURE_CONFLICTS_WITH_SOURCE_MAP")
    base_out["mapped_structure_label"] = computed
    base_out["source_rule_precedence"] = "X_WAVE_RULE_F_OVERRIDES_NAMED_SERIES_RULES_A_TO_E"
    return base_out


def _load_post_compaction_ledger_validator():
    """Load the same exact CH3/CH4 source-ledger reconciler used by compaction."""
    path = Path(__file__).resolve().parent / "current_layer" / "neowave_ch7_post_compaction_reassessment.py"
    name = "neowave_ch7_complexity_source_ledger_validator"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError("CH7_POST_COMPACTION_LEDGER_VALIDATOR_UNAVAILABLE")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    validator = getattr(module, "_validate_parent_ledger", None)
    if not callable(validator):
        raise ImportError("CH7_POST_COMPACTION_LEDGER_VALIDATOR_MISSING")
    return validator


def _complexity_family(name: Any) -> Optional[str]:
    if not isinstance(name, str):
        return None
    token = re.sub(r"[^A-Z0-9]+", "_", name.strip().upper()).strip("_")
    aliases = {
        "IMPULSION": "IMPULSION", "IMPULSE": "IMPULSION", "TRENDING_IMPULSE": "IMPULSION",
        "TERMINAL": "TERMINAL", "TERMINAL_IMPULSE": "TERMINAL",
        "ZIGZAG": "ZIGZAG", "FLAT": "FLAT", "TRIANGLE": "TRIANGLE",
    }
    return aliases.get(token)


def _complexity_construction_state(candidate: Mapping[str, Any], identity: Mapping[str, Any]) -> Dict[str, Any]:
    """Verify the CH5 specialist bundle whose digest is embedded in the exact identity."""
    specialist = candidate.get("chapter5_specialist_evidence")
    envelope = candidate.get("ch3_ch4_ch5_candidate_identity")
    if not isinstance(specialist, Mapping) or not isinstance(envelope, Mapping):
        return {"status": "UNTESTABLE", "errors": ["CH5_SPECIALIST_EVIDENCE_OR_IDENTITY_MISSING"]}
    ch5_id = envelope.get("ch5") if isinstance(envelope.get("ch5"), Mapping) else {}
    if identity.get("valid") is not True:
        return {"status": "UNTESTABLE", "errors": ["EXACT_COMPOSITE_IDENTITY_NOT_VALID"]}
    expected_bundle = {
        "construction": specialist.get("construction"),
        "conditional_impulse": specialist.get("conditional_impulse"),
        "breaking_point_channeling": specialist.get("breaking_point_channeling"),
        "engine_replay": specialist.get("engine_replay"),
    }
    errors, holds = [], []
    if any(value is None for value in expected_bundle.values()):
        holds.append("CH5_SPECIALIST_BUNDLE_COMPONENT_MISSING")
    try:
        actual_bundle_sha = _sha256(expected_bundle)
    except (TypeError, ValueError):
        actual_bundle_sha = None
        errors.append("CH5_SPECIALIST_BUNDLE_NOT_CANONICAL_JSON")
    if actual_bundle_sha and actual_bundle_sha != ch5_id.get("specialist_bundle_sha256"):
        errors.append("CH5_SPECIALIST_BUNDLE_SHA256_MISMATCH")
    if specialist.get("immutable_identity_sha256") != identity.get("chapter5_immutable_identity_sha256"):
        errors.append("CH5_SPECIALIST_IMMUTABLE_IDENTITY_MISMATCH")
    if specialist.get("ch3_ch4_ch5_candidate_identity") != envelope:
        errors.append("CH5_SPECIALIST_COMPOSITE_IDENTITY_MISMATCH")
    if specialist.get("ch3_ch4_ch5_candidate_identity_sha256") != identity.get("identity_sha256"):
        errors.append("CH5_SPECIALIST_COMPOSITE_IDENTITY_SHA256_MISMATCH")
    if specialist.get("candidate_and_pivot_lineage_verified") is not True:
        holds.append("CH5_CANDIDATE_AND_PIVOT_LINEAGE_NOT_VERIFIED")
    replay = specialist.get("engine_replay") if isinstance(specialist.get("engine_replay"), Mapping) else {}
    if replay.get("all_three_engines_invoked") is not True:
        holds.append("CH5_ALL_THREE_SPECIALIST_ENGINES_NOT_CONFIRMED")
    pdf_hashes = replay.get("source_pdf_sha256s")
    if not isinstance(pdf_hashes, list) or len(pdf_hashes) != 3:
        holds.append("CH5_SPECIALIST_SOURCE_PDF_HASH_LIST_INCOMPLETE")
    elif any(value != MASTER_BIBLE_SHA256 for value in pdf_hashes):
        errors.append("CH5_SPECIALIST_SOURCE_PDF_HASH_MISMATCH")

    construction = specialist.get("construction") if isinstance(specialist.get("construction"), Mapping) else {}
    audit = construction.get("construction_audit") if isinstance(construction.get("construction_audit"), Mapping) else {}
    audit_status = str(audit.get("status") or "")
    checks = audit.get("checks")
    if "FAILED" in audit_status or "FAIL" in audit_status:
        errors.append("CH5_CONSTRUCTION_RULES_FAILED")
    elif "PARTIALLY" in audit_status or "UNTESTABLE" in audit_status or "UNKNOWN" in audit_status:
        holds.append("CH5_CONSTRUCTION_RULES_PARTIALLY_UNTESTABLE")
    elif "PASSED" not in audit_status:
        holds.append("CH5_CONSTRUCTION_RULES_NOT_EXPLICITLY_PASSED")
    if not isinstance(checks, list) or not checks:
        holds.append("CH5_CONSTRUCTION_RULE_CHECKS_MISSING")
    else:
        for index, check in enumerate(checks):
            if not isinstance(check, Mapping):
                errors.append(f"CH5_CONSTRUCTION_CHECK_MALFORMED:{index}")
                continue
            status = str(check.get("status") or "").upper()
            if status in {"FALSE", "FAIL", "FAILED"}:
                errors.append(f"CH5_CONSTRUCTION_CHECK_FAILED:{check.get('rule_id', index)}")
            elif status not in {"TRUE", "PASS", "NOT_APPLICABLE", "N/A"}:
                holds.append(f"CH5_CONSTRUCTION_CHECK_NOT_VERIFIED:{check.get('rule_id', index)}:{status or 'MISSING'}")
    if errors:
        status = "FAIL"
    elif holds:
        status = "UNTESTABLE"
    else:
        status = "PASS"
    return {"status": status, "errors": sorted(set(errors)), "holds": sorted(set(holds)),
            "specialist_bundle_sha256": actual_bundle_sha,
            "construction_audit_status": audit_status,
            "construction_check_count": len(checks) if isinstance(checks, list) else 0}


def _same_endpoint(left: Any, right: Any) -> bool:
    if not isinstance(left, Mapping) or not isinstance(right, Mapping):
        return False
    lt = left.get("timestamp", left.get("time"))
    rt = right.get("timestamp", right.get("time"))
    lp = left.get("price", left.get("value"))
    rp = right.get("price", right.get("value"))
    try:
        lpn, rpn = float(lp), float(rp)
    except (TypeError, ValueError):
        return False
    if not (lpn == lpn and rpn == rpn and abs(lpn) != float("inf") and abs(rpn) != float("inf")):
        return False
    return (str(lt) == str(rt) and lpn == rpn
            and _sha256(left.get("source_ref")) == _sha256(right.get("source_ref"))
            and left.get("pivot_id") is not None and right.get("pivot_id") is not None)


def _complexity_leaf_is_really_monowave(wave: Mapping[str, Any]) -> bool:
    """A compacted/previously circled/grouped base is not silently treated as level zero."""
    if wave.get("compacted_pattern") is True or wave.get("previously_circled") is True:
        return False
    if isinstance(wave.get("group_members"), list) and wave.get("group_members"):
        return False
    if isinstance(wave.get("subwaves"), list) and wave.get("subwaves"):
        return False
    if isinstance(wave.get("children"), list) and wave.get("children"):
        return False
    if isinstance(wave.get("compaction_record"), Mapping):
        return False
    count = wave.get("group_member_count")
    if isinstance(count, int) and not isinstance(count, bool) and count > 1:
        return False
    return True


def _source_label_matches_identity(label: str, wave: Mapping[str, Any]) -> bool:
    """Check CH4's base-label substitution against the exact CH3 source label.

    CH4 may legitimately normalize :s5/:L5 to the Figure-4.3 :5 base label.
    Such a normalization is accepted only when the original and normalized
    labels have the same source-defined :3/:5 class and CH3 records the exact
    normalized base_structure_label. Arbitrary relabeling is not accepted.
    """
    raw_labels = wave.get("labels") if isinstance(wave.get("labels"), list) else []
    raw_label = wave.get("structure_label")
    if label in raw_labels or raw_label == label:
        return True
    raw_values = [value for value in raw_labels if isinstance(value, str)]
    if isinstance(raw_label, str):
        raw_values.append(raw_label)
    expected_class = _compaction_label_class(label)
    if expected_class is None:
        return False
    if not any(_compaction_label_class(value) == expected_class for value in raw_values):
        return False
    return wave.get("base_structure_label") == label


def _wave_has_subdivision_evidence(wave: Mapping[str, Any]) -> bool:
    if wave.get("compacted_pattern") is True or wave.get("previously_circled") is True:
        return True
    for key in ("group_members", "subwaves", "children"):
        value = wave.get(key)
        if isinstance(value, list) and value:
            return True
    if isinstance(wave.get("compaction_record"), Mapping):
        return True
    count = wave.get("group_member_count")
    return isinstance(count, int) and not isinstance(count, bool) and count > 1


def derive_recursive_complexity(payload: Mapping[str, Any], pattern: Mapping[str, Any],
                                identity: Mapping[str, Any], ch6_binding: Mapping[str, Any]) -> Dict[str, Any]:
    """Derive complexity only from recursively verified CH3/CH4/CH5/CH6 child nodes.

    The caller's legacy numeric complexity operands are never inputs. The proof
    tree supplies child structure references; every candidate, CH3 source ledger,
    CH5 specialist bundle and exact CH6 receipt is independently revalidated.
    """
    caller_fields = ("impulsive_child_complexities", "automatic_complexity_level",
                     "computed_complexity_level", "complexity_category")
    supplied_legacy = {key: pattern.get(key) for key in caller_fields if key in pattern}
    tree = payload.get("verified_structure_tree") if isinstance(payload, Mapping) else None
    if tree is None:
        tree = pattern.get("verified_structure_tree")
    out = {
        "engine": COMPLEXITY_ENGINE, "schema": COMPLEXITY_TREE_SCHEMA,
        "source": dict(COMPLEXITY_SOURCE), "status": "UNTESTABLE",
        "complexity_level": None, "complexity_category": None,
        "underline_count": None, "automatic_base_level": 1,
        "maximum_same_degree_impulsive_child_level": None,
        "legacy_caller_values_used": False,
        "legacy_caller_assertions_ignored": supplied_legacy,
        "errors": [], "holds": [], "node_count": 0, "maximum_depth": 0,
        "root_candidate_id": identity.get("candidate_id"),
        "root_identity_sha256": identity.get("identity_sha256"),
        "proof_tree_sha256": None, "nodes": [],
        "authority": "NON_GATING_STRUCTURAL_DIAGNOSTIC_ONLY",
        "derivation_policy": "RECURSIVE_CHILD_STRUCTURES; AUTOMATIC_LEVEL_1_PLUS_MAXIMUM_SAME_DEGREE_IMPULSIVE_CHILD_LEVEL; NEVER_SUM_CHILD_LEVELS",
        "non_impulsive_policy": "SOURCE_CONFIRMS_CORRECTIVE_SUBDIVISIONS_DO_NOT_INCREASE_PARENT_COMPLEXITY; SUCH_SEGMENTS_ARE_RETAINED_BUT_EXCLUDED_FROM_THE_MAXIMUM",
        "degree_assignment": "NONE",
        "degree_comparability_guidance": "SAME_OR_ADJACENT_COMPLEXITY_LEVELS_MAY_GENERALLY_BE_CONSIDERED_SAME_DEGREE; THIS_IS_GUIDANCE_ONLY_NOT_A_DETERMINISTIC_DEGREE_ASSIGNMENT_OR_CERTIFICATION",
    }
    if not isinstance(tree, Mapping):
        out["holds"].append("VERIFIED_STRUCTURE_TREE_MISSING;CALLER_SCALAR_ASSERTIONS_ARE_NOT_A_FALLBACK")
        return out
    try:
        out["proof_tree_sha256"] = _sha256(tree)
    except (TypeError, ValueError):
        out["errors"].append("COMPLEXITY_PROOF_TREE_NOT_CANONICAL_JSON")
        out["status"] = "FAIL"
        return out
    if tree.get("schema") != COMPLEXITY_TREE_SCHEMA:
        out["errors"].append("COMPLEXITY_PROOF_TREE_SCHEMA_MISMATCH")
        out["status"] = "FAIL"
        return out
    if tree.get("root_candidate_id") != identity.get("candidate_id"):
        out["errors"].append("COMPLEXITY_ROOT_CANDIDATE_ID_MISMATCH")
    if tree.get("root_identity_sha256") != identity.get("identity_sha256"):
        out["errors"].append("COMPLEXITY_ROOT_COMPOSITE_IDENTITY_MISMATCH")
    if identity.get("valid") is not True:
        out["holds"].append("ROOT_COMPOSITE_IDENTITY_NOT_VALID")
    if ch6_binding.get("valid") is not True or ch6_binding.get("ch6_candidate_status") != "PASS":
        out["holds"].append("ROOT_EXACT_CH6_PASS_RECEIPT_NOT_VALID")
    root_ch3 = tree.get("root_ch3_output")
    segments = tree.get("segments")
    if not isinstance(root_ch3, Mapping):
        out["holds"].append("ROOT_CH3_SOURCE_OUTPUT_MISSING")
    if not isinstance(segments, list):
        out["holds"].append("ROOT_VERIFIED_CHILD_SEGMENTS_MISSING")
    if out["errors"]:
        out["status"] = "FAIL"
        return out
    if out["holds"]:
        out["status"] = "UNTESTABLE"
        return out

    try:
        ledger_validator = _load_post_compaction_ledger_validator()
    except Exception as exc:
        out["holds"].append(f"CH3_CH4_SOURCE_LEDGER_VALIDATOR_UNAVAILABLE:{type(exc).__name__}")
        return out

    visited_node_objects: set[int] = set()
    visited_identity_keys: set[Tuple[str, str]] = set()
    total_nodes = 0
    all_errors: List[str] = []

    def verify_node(candidate: Mapping[str, Any], ch3_output: Mapping[str, Any],
                    node_segments: Any, *, depth: int, parent_context: Optional[Mapping[str, Any]] = None):
        nonlocal total_nodes
        if depth > MAX_COMPLEXITY_TREE_DEPTH:
            return {"status": "UNTESTABLE", "errors": [], "holds": ["COMPLEXITY_TREE_MAX_DEPTH_EXCEEDED"],
                    "level": None, "category": None, "segments": []}
        if total_nodes >= MAX_COMPLEXITY_TREE_NODES:
            return {"status": "UNTESTABLE", "errors": [], "holds": ["COMPLEXITY_TREE_MAX_NODE_COUNT_EXCEEDED"],
                    "level": None, "category": None, "segments": []}
        object_key = id(node_segments)
        if object_key in visited_node_objects:
            return {"status": "FAIL", "errors": ["COMPLEXITY_TREE_CYCLE_OR_REUSED_NODE_OBJECT"],
                    "holds": [], "level": None, "category": None, "segments": []}
        visited_node_objects.add(object_key)
        total_nodes += 1
        out["maximum_depth"] = max(out["maximum_depth"], depth)

        node_identity = validate_candidate_identity(candidate)
        if node_identity.get("valid") is not True:
            err = node_identity.get("errors", [])
            missing = node_identity.get("missing", [])
            return {"status": "FAIL" if err else "UNTESTABLE", "errors": list(err),
                    "holds": list(missing) or ["CHILD_COMPOSITE_IDENTITY_NOT_VALID"],
                    "level": None, "category": None, "segments": []}
        identity_key = (str(node_identity.get("candidate_id")), str(node_identity.get("identity_sha256")))
        if identity_key in visited_identity_keys:
            return {"status": "FAIL", "errors": ["COMPLEXITY_CANDIDATE_NODE_REUSED_OR_CYCLIC"],
                    "holds": [], "level": None, "category": None, "segments": []}
        # Candidate IDs can legitimately collide across preserved alternatives;
        # the full immutable identity tuple, not candidate_id alone, is the key.
        visited_identity_keys.add(identity_key)

        node_receipt = candidate.get("chapter6_evidence_receipt")
        node_ch6 = validate_ch6_receipt(node_receipt, node_identity)
        if node_ch6.get("valid") is not True or node_ch6.get("ch6_candidate_status") != "PASS":
            state = "FAIL" if node_ch6.get("status") == "FAIL" else "UNTESTABLE"
            return {"status": state, "errors": list(node_ch6.get("errors", [])),
                    "holds": ["CHILD_EXACT_CH6_PASS_RECEIPT_REQUIRED"],
                    "level": None, "category": None, "segments": []}

        ch5_state = _complexity_construction_state(candidate, node_identity)
        if ch5_state.get("status") != "PASS":
            return {"status": ch5_state.get("status"), "errors": ch5_state.get("errors", []),
                    "holds": ch5_state.get("holds", []), "level": None, "category": None,
                    "segments": [], "ch5_evidence": ch5_state}

        node_ch4 = candidate["ch3_ch4_ch5_candidate_identity"]["ch4"]
        node_ch3_id = candidate["ch3_ch4_ch5_candidate_identity"]["ch3"]
        node_source, source_errors = ledger_validator(
            candidate, node_identity, ch3_output, node_ch3_id.get("as_of"))
        if node_source is None:
            absent_tokens = ("MISSING", "NOT_SEALED", "NOT_FOUND", "INCOMPLETE", "ABSENT")
            if any(any(token in str(error) for token in absent_tokens) for error in source_errors):
                return {"status": "UNTESTABLE", "errors": [],
                        "holds": [f"CH3_CH4_SOURCE_EVIDENCE_UNAVAILABLE:{x}" for x in source_errors],
                        "level": None, "category": None, "segments": []}
            return {"status": "FAIL", "errors": list(source_errors), "holds": [],
                    "level": None, "category": None, "segments": []}

        family = _complexity_family(node_ch4.get("structure_series_name"))
        if family is None:
            return {"status": "UNTESTABLE", "errors": [], "holds": ["CH4_STRUCTURE_SERIES_FAMILY_NOT_RECOGNIZED"],
                    "level": None, "category": None, "segments": []}
        ordered_ids = [str(x) for x in node_ch4.get("ordered_wave_ids", [])]
        ordered_labels = node_ch4.get("structure_labels")
        if len(ordered_ids) not in (3, 5) or not isinstance(ordered_labels, list) or len(ordered_labels) != len(ordered_ids):
            return {"status": "UNTESTABLE", "errors": [], "holds": ["COMPLETED_PATTERN_REQUIRES_SOURCE_BOUND_3_OR_5_SEGMENTS"],
                    "level": None, "category": None, "segments": []}
        if not isinstance(node_segments, list) or len(node_segments) != len(ordered_ids):
            return {"status": "UNTESTABLE", "errors": [],
                    "holds": ["VERIFIED_CHILD_SEGMENT_LEDGER_COUNT_OR_SHAPE_MISSING"],
                    "level": None, "category": None, "segments": []}
        actual_waves = node_source.get("selected_waves", [])
        if len(actual_waves) != len(ordered_ids):
            return {"status": "FAIL", "errors": ["CH3_CH4_SELECTED_WAVE_COUNT_MISMATCH"],
                    "holds": [], "level": None, "category": None, "segments": []}

        results = []
        unresolved = []
        for index, (wave_id, label, supplied_segment, wave) in enumerate(zip(ordered_ids, ordered_labels, node_segments, actual_waves)):
            if not isinstance(supplied_segment, Mapping):
                unresolved.append(f"COMPLEXITY_SEGMENT_RECORD_MALFORMED:{index}")
                results.append({"input_index": index, "wave_id": wave_id, "status": "UNTESTABLE"})
                continue
            if str(supplied_segment.get("wave_id")) != wave_id or supplied_segment.get("structure_label") != label:
                all_errors.append(f"COMPLEXITY_SEGMENT_ID_OR_LABEL_MISMATCH:{node_identity['candidate_id']}:{index}")
                results.append({"input_index": index, "wave_id": wave_id, "status": "FAIL"})
                continue
            label_class = _compaction_label_class(label)
            if label_class is None:
                unresolved.append(f"COMPLEXITY_STRUCTURE_LABEL_NOT_CLASSIFIABLE:{wave_id}:{label}")
                results.append({"input_index": index, "wave_id": wave_id, "status": "UNTESTABLE"})
                continue
            if not _source_label_matches_identity(label, wave):
                all_errors.append(f"COMPLEXITY_CH3_WAVE_LABEL_SOURCE_MISMATCH:{wave_id}")
                results.append({"input_index": index, "wave_id": wave_id, "status": "FAIL"})
                continue
            label_ref = wave.get("structure_label_source_ref")
            if label_ref in (None, "", {}, []):
                unresolved.append(f"COMPLEXITY_CH3_WAVE_LABEL_SOURCE_REF_MISSING:{wave_id}")
                results.append({"input_index": index, "wave_id": wave_id, "status": "UNTESTABLE"})
                continue
            if isinstance(label_ref, Mapping):
                ref_wave = label_ref.get("wave_id", label_ref.get("record_id"))
                if ref_wave is not None and str(ref_wave) != wave_id:
                    all_errors.append(f"COMPLEXITY_CH3_WAVE_LABEL_SOURCE_REF_MISMATCH:{wave_id}")
                    results.append({"input_index": index, "wave_id": wave_id, "status": "FAIL"})
                    continue
            kind = supplied_segment.get("subdivision")
            row_result = {"input_index": index, "wave_id": wave_id, "structure_label": label,
                          "structure_class": label_class, "subdivision": kind,
                          "impulsive_segment": label_class == "5", "child_complexity_level": None}
            child_result = None
            if kind == "MONOWAVE":
                if not _complexity_leaf_is_really_monowave(wave):
                    all_errors.append(f"COMPACTED_OR_GROUPED_WAVE_CANNOT_BE_LEVEL_ZERO:{wave_id}")
                    row_result["status"] = "FAIL"
                else:
                    row_result.update({"status": "PASS", "child_complexity_level": 0,
                                       "child_complexity_category": "MONOWAVE"})
            elif kind == "NON_IMPULSIVE_SUBDIVISION_IGNORED":
                if label_class == "5":
                    all_errors.append(f"IMPULSIVE_SEGMENT_SUBDIVISION_CANNOT_BE_IGNORED:{wave_id}")
                    row_result["status"] = "FAIL"
                elif not _wave_has_subdivision_evidence(wave):
                    all_errors.append(f"NON_IMPULSIVE_SUBDIVISION_ASSERTION_HAS_NO_CH3_SOURCE_EVIDENCE:{wave_id}")
                    row_result["status"] = "FAIL"
                else:
                    row_result.update({"status": "PASS", "child_complexity_level": None,
                                       "child_complexity_category": "NON_IMPULSIVE_SUBDIVISION_EXCLUDED_BY_SOURCE_FORMULA",
                                       "complexity_input": False,
                                       "source_rule": "CH7-7-7_EXAMPLES_CORRECTIVE_SUBDIVISIONS_DO_NOT_RAISE_PARENT_LEVEL"})
            elif kind == "SUBDIVIDED_PATTERN" and label_class in {"3", "X_WAVE"}:
                # Chapter 7's complexity formula excludes corrective and connector
                # subdivisions from the parent value. Retain their declared child
                # payload digest for audit, but do not let an unscored corrective
                # branch raise or block the Impulsive-segment maximum.
                if not _wave_has_subdivision_evidence(wave):
                    all_errors.append(f"NON_IMPULSIVE_SUBDIVISION_ASSERTION_HAS_NO_CH3_SOURCE_EVIDENCE:{wave_id}")
                    row_result["status"] = "FAIL"
                else:
                    child_node = supplied_segment.get("child_node")
                    try:
                        child_digest = _sha256(child_node) if child_node is not None else None
                    except (TypeError, ValueError):
                        child_digest = None
                        all_errors.append(f"NON_IMPULSIVE_CHILD_AUDIT_NOT_CANONICAL_JSON:{wave_id}")
                    if all_errors:
                        row_result["status"] = "FAIL"
                    else:
                        row_result.update({
                            "status": "PASS", "child_complexity_level": None,
                            "child_complexity_category": "NON_IMPULSIVE_SUBDIVISION_EXCLUDED_BY_SOURCE_FORMULA",
                            "complexity_input": False,
                            "child_structure_disposition": "RETAINED_AS_NON_IMPULSIVE_AUDIT_NOT_RECURSIVE_COMPLEXITY_INPUT",
                            "child_node_evidence_sha256": child_digest,
                            "source_rule": "CH7-7-7_EXAMPLES_CORRECTIVE_SUBDIVISIONS_DO_NOT_RAISE_PARENT_LEVEL",
                        })
            elif kind == "SUBDIVIDED_PATTERN":
                child_node = supplied_segment.get("child_node")
                if not isinstance(child_node, Mapping):
                    unresolved.append(f"SUBDIVIDED_PATTERN_CHILD_NODE_MISSING:{wave_id}")
                    row_result["status"] = "UNTESTABLE"
                else:
                    child_candidate = child_node.get("candidate")
                    child_ch3 = child_node.get("ch3_output")
                    child_segments = child_node.get("segments")
                    if not isinstance(child_candidate, Mapping) or not isinstance(child_ch3, Mapping):
                        unresolved.append(f"SUBDIVIDED_PATTERN_CHILD_CANDIDATE_OR_CH3_OUTPUT_MISSING:{wave_id}")
                        row_result["status"] = "UNTESTABLE"
                    else:
                        child_identity = validate_candidate_identity(child_candidate)
                        child_ch4 = child_identity.get("recomputed_identity_sha256") and child_candidate.get("ch3_ch4_ch5_candidate_identity", {}).get("ch4", {})
                        child_family = _complexity_family(child_ch4.get("structure_series_name")) if isinstance(child_ch4, Mapping) else None
                        if label_class == "5" and child_family not in {"IMPULSION", "TERMINAL"}:
                            all_errors.append(f"IMPULSIVE_SEGMENT_CHILD_IS_NOT_IMPULSIVE_PATTERN:{wave_id}:{child_family}")
                            row_result["status"] = "FAIL"
                        elif label_class in {"3", "X_WAVE"} and child_family not in {"ZIGZAG", "FLAT", "TRIANGLE"}:
                            all_errors.append(f"CORRECTIVE_OR_CONNECTOR_SEGMENT_CHILD_FAMILY_CONFLICT:{wave_id}:{child_family}")
                            row_result["status"] = "FAIL"
                        else:
                            child_result = verify_node(child_candidate, child_ch3, child_segments,
                                                       depth=depth + 1,
                                                       parent_context={"candidate": candidate,
                                                                       "identity": node_identity,
                                                                       "wave": wave,
                                                                       "parent_ch3_output": ch3_output})
                            child_source = child_result.get("source") if isinstance(child_result, Mapping) else None
                            # Child node returns compact endpoint material below; the exact parent-to-child
                            # boundary match is computed from the verified child CH3/CH4 selected group.
                            child_first = child_result.get("first_start") if isinstance(child_result, Mapping) else None
                            child_last = child_result.get("last_end") if isinstance(child_result, Mapping) else None
                            boundary_ok = _same_endpoint(wave.get("start"), child_first) and _same_endpoint(wave.get("end"), child_last)
                            if child_result.get("status") == "FAIL":
                                propagated = list(child_result.get("errors", []))
                                all_errors.extend(propagated or [f"CHILD_STRUCTURE_VERIFICATION_FAILED:{wave_id}"])
                                row_result["status"] = "FAIL"
                            elif child_result.get("status") != "PASS":
                                # An incomplete child has no verified terminal boundaries yet.
                                # Preserve its UNTESTABLE/hold state; do not misreport missing
                                # endpoints as a contradictory parent-child boundary.
                                unresolved.extend(child_result.get("holds", []))
                                unresolved.extend(child_result.get("errors", []))
                                row_result["status"] = "UNTESTABLE"
                            elif not boundary_ok:
                                all_errors.append(f"CHILD_STRUCTURE_PARENT_WAVE_BOUNDARY_MISMATCH:{wave_id}")
                                row_result["status"] = "FAIL"
                            else:
                                row_result.update({"status": "PASS", "child_complexity_level": child_result.get("level"),
                                                   "child_complexity_category": child_result.get("category"),
                                                   "parent_child_boundary_binding": {
                                                       "parent_candidate_id": node_identity.get("candidate_id"),
                                                       "parent_identity_sha256": node_identity.get("identity_sha256"),
                                                       "parent_wave_id": wave_id,
                                                       "parent_wave_ledger_sha256": node_ch3_id.get("wave_ledger_sha256"),
                                                       "parent_pivot_ledger_sha256": node_ch3_id.get("pivot_ledger_sha256"),
                                                       "parent_boundary_sha256": _sha256({"start": wave.get("start"), "end": wave.get("end")}),
                                                       "child_candidate_id": child_result.get("candidate_id"),
                                                       "child_identity_sha256": child_result.get("identity_sha256"),
                                                       "child_wave_ledger_sha256": child_result.get("wave_ledger_sha256"),
                                                       "child_pivot_ledger_sha256": child_result.get("pivot_ledger_sha256"),
                                                       "boundary_match": True,
                                                   }})
                            if isinstance(child_result, Mapping):
                                # Keep a recursively nested, compact evaluation audit.
                                # Do not copy the full CH3 source ledger into every level;
                                # its sealed hashes and the exact child input remain bound.
                                row_result["child_node_audit"] = {
                                    key: deepcopy(child_result.get(key))
                                    for key in ("status", "candidate_id", "identity_sha256", "level", "category",
                                                "timeframe", "wave_ledger_sha256", "pivot_ledger_sha256",
                                                "summary", "segments", "errors", "holds")
                                    if key in child_result
                                }
                                if child_result.get("status") == "PASS":
                                    row_result["child_node_summary"] = child_result.get("summary")
            else:
                unresolved.append(f"COMPLEXITY_SUBDIVISION_STATE_NOT_RECOGNIZED:{wave_id}:{kind}")
                row_result["status"] = "UNTESTABLE"
            results.append(row_result)

        # Any :5 segment must be fully verified before a numeric value is emitted.
        impulse_indices = [index for index, label in enumerate(ordered_labels)
                           if _compaction_label_class(label) == "5"]
        for index in impulse_indices:
            if index >= len(results) or results[index].get("status") != "PASS":
                unresolved.append(f"SAME_DEGREE_IMPULSIVE_SEGMENT_NOT_VERIFIED:{ordered_ids[index]}")
        if all_errors:
            return {"status": "FAIL", "errors": sorted(set(all_errors)), "holds": [],
                    "level": None, "category": None, "segments": results,
                    "candidate_id": node_identity.get("candidate_id"),
                    "identity_sha256": node_identity.get("identity_sha256"),
                    "timeframe": ch3_output.get("timeframe"),
                    "wave_ledger_sha256": node_ch3_id.get("wave_ledger_sha256"),
                    "pivot_ledger_sha256": node_ch3_id.get("pivot_ledger_sha256")}
        if unresolved or any(row.get("status") != "PASS" for row in results):
            return {"status": "UNTESTABLE", "errors": [], "holds": sorted(set(unresolved)),
                    "level": None, "category": None, "segments": results,
                    "candidate_id": node_identity.get("candidate_id"),
                    "identity_sha256": node_identity.get("identity_sha256"),
                    "timeframe": ch3_output.get("timeframe"),
                    "wave_ledger_sha256": node_ch3_id.get("wave_ledger_sha256"),
                    "pivot_ledger_sha256": node_ch3_id.get("pivot_ledger_sha256")}
        impulse_child_levels = [results[index].get("child_complexity_level", 0) for index in impulse_indices]
        max_child = max(impulse_child_levels) if impulse_child_levels else 0
        level = 1 + max_child
        category = "POLYWAVE" if level == 1 else "MULTIWAVE" if level == 2 else "MACROWAVE"
        if level == 2 and not any(value == 1 for value in impulse_child_levels):
            return {"status": "UNTESTABLE", "errors": [], "holds": ["MULTIWAVE_REQUIRES_A_VERIFIED_LEVEL_1_IMPULSIVE_CHILD"],
                    "level": None, "category": None, "segments": results}
        if level >= 3:
            direct_child_levels = [row.get("child_complexity_level") for row in results
                                   if row.get("status") == "PASS" and row.get("child_complexity_level") is not None]
            has_multiwave = any(value == 2 for value in direct_child_levels)
            has_distinct_polywave = any(value == 1 for value in direct_child_levels)
            if not (has_multiwave and has_distinct_polywave):
                return {"status": "UNTESTABLE", "errors": [],
                        "holds": ["MACROWAVE_REQUIRES_DISTINCT_VERIFIED_MULTIWAVE_AND_POLYWAVE_CHILDREN"],
                        "level": None, "category": None, "segments": results}
        return {"status": "PASS", "errors": [], "holds": [], "level": level,
                "category": category, "segments": results,
                "candidate_id": node_identity.get("candidate_id"),
                "identity_sha256": node_identity.get("identity_sha256"),
                "timeframe": ch3_output.get("timeframe"),
                "wave_ledger_sha256": node_ch3_id.get("wave_ledger_sha256"),
                "pivot_ledger_sha256": node_ch3_id.get("pivot_ledger_sha256"),
                "summary": {"complexity_level": level, "complexity_category": category,
                            "automatic_base_level": 1, "maximum_same_degree_impulsive_child_level": max_child,
                            "same_degree_impulsive_segment_ids": [ordered_ids[index] for index in impulse_indices],
                            "same_degree_segment_cohort_basis": "ALL_ORDERED_CH4_:5_SEGMENTS_IN_THIS_COMPLETED_PATTERN; SELECT_MAXIMUM_VERIFIED_CHILD_COMPLEXITY",
                            "impulsive_child_levels": impulse_child_levels,
                            "aggregation": "AUTOMATIC_LEVEL_1_PLUS_MAXIMUM_IMPULSIVE_CHILD_LEVEL_NOT_SUM"},
                "first_start": deepcopy(node_source["selected_waves"][0].get("start")),
                "last_end": deepcopy(node_source["selected_waves"][-1].get("end")),
                "source": node_source}

    root_node = verify_node(payload, root_ch3, segments, depth=1)
    if root_node.get("status") == "PASS":
        out.update({"status": "PASS", "complexity_level": root_node.get("level"),
                    "complexity_category": root_node.get("category"),
                    "underline_count": root_node.get("level"),
                    "maximum_same_degree_impulsive_child_level": root_node.get("summary", {}).get("maximum_same_degree_impulsive_child_level"),
                    "root_node_summary": root_node.get("summary"),
                    "root_segment_audit": deepcopy(root_node.get("segments", [])),
                    "verified_source_waves": deepcopy((root_node.get("source") or {}).get("selected_waves", [])),
                    "nodes": [{key: root_node.get(key) for key in
                               ("candidate_id", "identity_sha256", "level", "category", "timeframe",
                                "wave_ledger_sha256", "pivot_ledger_sha256", "summary")}],
                    "node_count": total_nodes})
    else:
        out.update({"status": root_node.get("status", "UNTESTABLE"),
                    "errors": list(root_node.get("errors", [])),
                    "holds": list(root_node.get("holds", [])),
                    "node_count": total_nodes,
                    "failed_or_unresolved_root": {key: root_node.get(key) for key in
                         ("status", "candidate_id", "identity_sha256", "errors", "holds")}})
    return out


def evaluate(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Evaluate one Chapter-7 candidate; output is diagnostic and non-gating."""
    payload = payload if isinstance(payload, Mapping) else {}
    rows: List[Dict[str, Any]] = []
    pattern = payload.get("pattern")
    if not isinstance(pattern, Mapping):
        pattern = payload

    series = pattern.get("structure_series") or pattern.get("structure_series_name")
    base = pattern.get("base_structure")
    compacted_value = pattern.get("compacted", False)
    compacted = compacted_value is True

    # Resolve exact upstream identity and CH6 evidence before the map. The
    # identity envelope itself carries ordered labels, so no caller-only label
    # sequence or arbitrary family name can determine a compaction base.
    identity = validate_candidate_identity(payload, pattern)
    receipt = _candidate_value(payload, pattern, "chapter6_evidence_receipt")
    ch6_binding = validate_ch6_receipt(receipt, identity)
    mapping_pattern = dict(pattern)
    mapping_pattern["_validated_identity_envelope"] = _candidate_value(payload, pattern, "ch3_ch4_ch5_candidate_identity")
    compaction_mapping = resolve_compaction_map(mapping_pattern, identity, ch6_binding)

    if identity.get("valid") is True and ch6_binding.get("valid") is True and ch6_binding.get("ch6_candidate_status") == "PASS":
        rows.append(_r("CH7-COMP-01", "PASS", "Compaction prerequisites are tied to the exact CH3-CH5 identity and applicable CH6 PASS receipt."))
    elif identity.get("status") == "FAIL" or ch6_binding.get("status") == "FAIL":
        rows.append(_r("CH7-COMP-01", "FAIL", "Compaction prerequisite identity or CH6 receipt is inconsistent."))
    else:
        rows.append(_r("CH7-COMP-01", "UNTESTABLE", "Exact upstream identity and completed CH6 PASS evidence are required; caller prerequisite booleans are ignored."))

    rows.append(_r("CH7-COMP-02", compaction_mapping.get("status", "UNTESTABLE"),
                   "Compaction base derived from the complete source-defined A-F map and identity-bound ordered CH4 labels.", compaction_mapping))

    mapped_base = compaction_mapping.get("computed_base_structure")
    if compacted and compaction_mapping.get("status") == "PASS" and base == mapped_base:
        rows.append(_r("CH7-COMP-03", "PASS", "Compacted base equals the source-mapped base; no structural mutation is performed by CH7."))
    elif compacted_value is True and compaction_mapping.get("status") == "FAIL":
        rows.append(_r("CH7-COMP-03", "FAIL", "Claimed compaction conflicts with the source-defined map."))
    elif compacted_value is True and base not in (":3", ":5"):
        rows.append(_r("CH7-COMP-03", "FAIL", "Compacted pattern lacks a valid :3/:5 base."))
    elif compacted_value is False:
        rows.append(_r("CH7-COMP-03", "UNTESTABLE", "Source map is candidate evidence only; no compacted artifact is claimed."))
    else:
        rows.append(_r("CH7-COMP-03", "UNTESTABLE", "Compaction state or matching mapped base is not evidenced."))

    reassess = pattern.get("post_compaction_reassessment")
    if reassess == "stable":
        rows.append(_r("CH7-REASSESS-01", "PASS", "Internal base structure and adjacent groups reassessed to stability."))
    elif reassess in ("unstable", "contrary_base", "missing_wave"):
        rows.append(_r("CH7-REASSESS-01", "FAIL", "Post-compaction reassessment requires missing-wave/adjacent-group review."))
    else:
        rows.append(_r("CH7-REASSESS-01", "UNTESTABLE", "No stable post-compaction reassessment record."))

    labels = pattern.get("available_structural_labels")
    if isinstance(labels, list) and len(labels) >= 5:
        rows.append(_r("CH7-REGROUP-01", "PASS", "At least five structural labels available for regrouping."))
    elif isinstance(labels, list):
        rows.append(_r("CH7-REGROUP-01", "FAIL", "Fewer than five structural labels available for a new Structure Series."))
    else:
        rows.append(_r("CH7-REGROUP-01", "UNTESTABLE", "Available structural labels not supplied."))

    if pattern.get("uses_compacted_base_only") is True:
        rows.append(_r("CH7-REGROUP-02", "PASS", "Regrouping uses the compacted base value thereafter."))
    elif pattern.get("uses_compacted_base_only") is False:
        rows.append(_r("CH7-REGROUP-02", "FAIL", "Regrouping reuses obsolete internal Progress Labels."))
    else:
        rows.append(_r("CH7-REGROUP-02", "UNTESTABLE", "Regrouping label provenance absent."))

    if pattern.get("integration_evidence") is True:
        rows.append(_r("CH7-INTEGRATE-01", "PASS", "Shorter-term compacted structures transferred to longer-term context."))
    else:
        rows.append(_r("CH7-INTEGRATE-01", "UNTESTABLE", "No integration evidence."))

    if pattern.get("transferred_progress_labels") is False:
        rows.append(_r("CH7-LABEL-01", "PASS", "Progress Labels were not transferred after compaction."))
    elif pattern.get("transferred_progress_labels") is True:
        rows.append(_r("CH7-LABEL-01", "FAIL", "Progress Labels must not be transferred as long-term structural labels."))
    else:
        rows.append(_r("CH7-LABEL-01", "UNTESTABLE", "Progress Label transfer status absent."))

    complexity_derivation = derive_recursive_complexity(payload, pattern, identity, ch6_binding)
    if complexity_derivation.get("status") == "PASS":
        rows.append(_r("CH7-CX-01", "PASS",
                       "Complexity derived recursively from sealed CH3 wave/pivot ledgers and exact CH4-CH5-CH6 child evidence; maximum same-degree Impulsive child is added to the automatic Level-1 base.",
                       {"complexity_level": complexity_derivation.get("complexity_level"),
                        "complexity_category": complexity_derivation.get("complexity_category"),
                        "underline_count": complexity_derivation.get("underline_count"),
                        "proof_tree_sha256": complexity_derivation.get("proof_tree_sha256")}))
    elif complexity_derivation.get("status") == "FAIL":
        rows.append(_r("CH7-CX-01", "FAIL",
                       "Recursive complexity proof tree contradicts the source-bound identity, CH3 ledger, CH5 specialist bundle, CH6 receipt or parent-child boundary.",
                       {"errors": complexity_derivation.get("errors", [])}))
    else:
        rows.append(_r("CH7-CX-01", "UNTESTABLE",
                       "Recursive complexity requires verified child structures; caller-supplied complexity scalars are not accepted as operands or fallback values.",
                       {"holds": complexity_derivation.get("holds", []),
                        "legacy_caller_assertions_ignored": complexity_derivation.get("legacy_caller_assertions_ignored", {})}))

    if complexity_derivation.get("status") == "PASS":
        level = complexity_derivation.get("complexity_level")
        expected_category = "POLYWAVE" if level == 1 else "MULTIWAVE" if level == 2 else "MACROWAVE" if isinstance(level, int) and level >= 3 else None
        if expected_category == complexity_derivation.get("complexity_category"):
            rows.append(_r("CH7-CX-02", "PASS",
                           "Derived complexity category and underline count conform to the source hierarchy; caller category assertions are not used.",
                           {"complexity_level": level, "complexity_category": expected_category,
                            "underline_count": complexity_derivation.get("underline_count")}))
        else:
            rows.append(_r("CH7-CX-02", "FAIL", "Derived complexity level/category mapping is internally inconsistent."))
    else:
        rows.append(_r("CH7-CX-02", "UNTESTABLE",
                       "A complexity category cannot be emitted until recursive child-structure verification passes."))

    # Figure 7-8 is the authoritative Degree title/symbol registry. The
    # same-Degree assessment consumes only sealed CH3 source waves and the
    # recursively derived segment-complexity audit above. Caller booleans,
    # ratio scalars, Degree names and increment flags are never operands.
    degree_engine = _load_degree_title_symbol_engine()
    envelope = _candidate_value(payload, pattern, "ch3_ch4_ch5_candidate_identity")
    envelope = envelope if isinstance(envelope, Mapping) else {}
    ch3_identity = envelope.get("ch3") if isinstance(envelope.get("ch3"), Mapping) else {}
    ch4_identity = envelope.get("ch4") if isinstance(envelope.get("ch4"), Mapping) else {}
    degree_assignment_evidence = pattern.get("degree_assessment")
    if degree_assignment_evidence is None:
        degree_assignment_evidence = pattern.get("degree_title_assignments")
    same_degree_assessment = degree_engine.assess_same_degree(
        degree_assignment_evidence,
        candidate_id=str(identity.get("candidate_id") or ""),
        expected_wave_ids=ch4_identity.get("ordered_wave_ids", []),
        structure_labels=ch4_identity.get("structure_labels", []),
        verified_source_waves=complexity_derivation.get("verified_source_waves", []),
        complexity_segment_audit=complexity_derivation.get("root_segment_audit", []),
        wave_ledger_sha256=ch3_identity.get("wave_ledger_sha256"),
        structure_series_name=ch4_identity.get("structure_series_name", series or ""),
    )
    same_degree_assessment["caller_assertions_ignored"] = {
        key: deepcopy(pattern.get(key)) for key in
        ("degree", "degree_title", "degree_symbol", "same_degree_evidence", "same_degree",
         "similarity_ratio", "price_ratio", "time_ratio", "complexity_levels",
         "compacted_degree_increment") if key in pattern
    }
    if same_degree_assessment.get("status") == "PASS":
        rows.append(_r("CH7-DEG-01", "PASS",
                       "Same-Degree support reconciled from exact titled segment annotations, sealed CH3 price/time measurements, and recursively derived complexity; this is support, not absolute proof.",
                       same_degree_assessment))
    elif same_degree_assessment.get("status") == "FAIL":
        rows.append(_r("CH7-DEG-01", "FAIL",
                       "Same-Degree evidence conflicts with Figure 7-8 title assignments, source-measured Similarity & Balance, or same/adjacent Complexity Level guidance.",
                       same_degree_assessment))
    else:
        rows.append(_r("CH7-DEG-01", "UNTESTABLE",
                       "Same-Degree requires one content-bound Degree title/symbol assignment per ordered segment and complete sealed CH3 measurement plus recursive complexity evidence; caller flags are ignored.",
                       same_degree_assessment))

    compacted_degree = degree_engine.derive_compacted_degree_title(
        same_degree_assessment,
        compacted=compacted,
        compaction_map_status=compaction_mapping.get("status", "UNTESTABLE"),
        computed_base_structure=compaction_mapping.get("computed_base_structure"),
        claimed_compacted_degree_title=pattern.get("compacted_degree_title"),
    )
    if compacted_degree.get("status") == "PASS":
        rows.append(_r("CH7-DEG-02", "PASS",
                       "Compacted Degree Title derived one rung above the highest verified constituent title under the source increment rule.",
                       compacted_degree))
    elif compacted_degree.get("status") == "FAIL":
        rows.append(_r("CH7-DEG-02", "FAIL",
                       "Claimed compacted Degree Title conflicts with the source-defined one-rung increment.",
                       compacted_degree))
    elif compacted_degree.get("status") == "NOT_APPLICABLE":
        rows.append(_r("CH7-DEG-02", "NOT_APPLICABLE", "No compacted artifact is claimed; no Degree increment is applied.", compacted_degree))
    else:
        rows.append(_r("CH7-DEG-02", "UNTESTABLE",
                       "Compacted Degree Title requires a passing source compaction map and complete same-Degree source evidence.",
                       compacted_degree))

    if pattern.get("wave_definition_check") is True:
        rows.append(_r("CH7-WAVE-01", "PASS", "Wave represented between adjacent same-Degree Progress Labels."))
    else:
        rows.append(_r("CH7-WAVE-01", "UNTESTABLE", "Same-Degree endpoint evidence absent."))

    rows.append(_r("CH7-ID-01", identity["status"],
                   "Exact CH3-CH4-CH5 composite candidate identity recomputed and checked." if identity["valid"] else
                   "Exact CH3-CH4-CH5 identity is missing or inconsistent.", identity))
    rows.append(_r("CH7-CH6-01", ch6_binding["status"],
                   "Applicable CH6 evidence receipt matches this exact candidate identity." if ch6_binding["valid"] else
                   "No valid, exact-identity CH6 evidence receipt is bound to this candidate.", ch6_binding))

    out = {
        "engine": ENGINE,
        "status": _status(rows),
        "candidate_id": identity.get("candidate_id"),
        "candidate_identity_binding": identity,
        "chapter6_evidence_binding": ch6_binding,
        "complexity_derivation": complexity_derivation,
        "degree_title_symbol_registry": degree_engine.registry_payload(),
        "same_degree_assessment": same_degree_assessment,
        "compacted_degree_derivation": compacted_degree,
        "source_compaction_mapping": compaction_mapping,
        "computed_compacted_base_structure": compaction_mapping.get("computed_base_structure"),
        "candidate_binding_status": "BOUND" if identity.get("valid") and ch6_binding.get("valid") else
                                    "IDENTITY_INVALID" if identity.get("status") == "FAIL" else
                                    "UNBOUND_OR_UNTESTABLE",
        "rules": rows,
        "source_scope": {"printed_pages": "7-1..7-26", "pdf_scans": [261, 286], "source": "Master Bible"},
    }
    out.update(_base_authority())
    return out


def _preserve_input_record(value: Any, seen: Optional[set[int]] = None) -> Any:
    """Create a bounded JSON-safe snapshot without discarding malformed input.

    Mapping/list/tuple content is retained recursively. Non-JSON scalar types,
    byte strings, non-finite floats and cycles receive explicit typed records so
    the original branch remains inspectable and hashable in the aggregate.
    """
    import math

    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__python_type__": "float", "repr": repr(value)}
    if seen is None:
        seen = set()
    marker = id(value)
    if marker in seen:
        return {"__python_type__": type(value).__name__, "repr": "<cyclic-reference>"}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__python_type__": type(value).__name__, "hex": bytes(value).hex()}
    if isinstance(value, Mapping):
        seen.add(marker)
        try:
            if all(isinstance(key, str) for key in value.keys()):
                return {key: _preserve_input_record(item, seen) for key, item in value.items()}
            return {
                "__python_type__": type(value).__name__,
                "entries": [[_preserve_input_record(key, seen), _preserve_input_record(item, seen)]
                            for key, item in value.items()],
            }
        except Exception as exc:
            return {"__python_type__": type(value).__name__,
                    "snapshot_error": f"{type(exc).__name__}: {exc}", "repr": repr(value)}
        finally:
            seen.discard(marker)
    if isinstance(value, (list, tuple)):
        seen.add(marker)
        try:
            return [_preserve_input_record(item, seen) for item in value]
        except Exception as exc:
            return {"__python_type__": type(value).__name__,
                    "snapshot_error": f"{type(exc).__name__}: {exc}", "repr": repr(value)}
        finally:
            seen.discard(marker)
    if isinstance(value, (set, frozenset)):
        seen.add(marker)
        try:
            items = [_preserve_input_record(item, seen) for item in value]
            return {"__python_type__": type(value).__name__,
                    "items": sorted(items, key=lambda item: json.dumps(item, sort_keys=True, default=str))}
        except Exception as exc:
            return {"__python_type__": type(value).__name__,
                    "snapshot_error": f"{type(exc).__name__}: {exc}", "repr": repr(value)}
        finally:
            seen.discard(marker)
    return {"__python_type__": f"{type(value).__module__}.{type(value).__qualname__}",
            "repr": repr(value)}


def _input_record_identity(value: Any) -> Tuple[Any, str]:
    snapshot = _preserve_input_record(value)
    try:
        digest = _sha256(snapshot)
    except (TypeError, ValueError):
        # _preserve_input_record is designed to be JSON-safe; this last-resort
        # branch makes snapshot failure visible rather than dropping the record.
        snapshot = {"__python_type__": type(value).__name__, "repr": repr(value),
                    "snapshot_error": "CANONICAL_SNAPSHOT_HASH_FAILED"}
        digest = hashlib.sha256(repr(snapshot).encode("utf-8", errors="replace")).hexdigest()
    return snapshot, digest


def evaluate_candidates(candidates: Any) -> Dict[str, Any]:
    """Evaluate every candidate branch in input order without filtering or selection.

    A Mapping is one candidate; a list/tuple is a candidate collection. Any
    other top-level value is retained as one malformed input record (rather
    than converted to an empty collection). Each input has exactly one row in
    ``candidates``. Failures and malformed rows are additionally indexed in
    their respective ledgers, with original content snapshots and SHA-256s.
    Duplicate candidate IDs are reported as collisions but never deduplicated.
    """
    collection_valid = True
    if isinstance(candidates, Mapping):
        raw = [candidates]
        collection_kind = "SINGLE_MAPPING"
    elif isinstance(candidates, (list, tuple)):
        raw = list(candidates)
        collection_kind = type(candidates).__name__.upper()
    else:
        raw = [candidates]
        collection_valid = False
        collection_kind = "MALFORMED_TOP_LEVEL_VALUE"

    results: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    malformed: List[Dict[str, Any]] = []
    for index, candidate in enumerate(raw):
        snapshot, record_sha = _input_record_identity(candidate)
        candidate_id = None
        schema_errors: List[str] = []
        if not isinstance(candidate, Mapping):
            schema_errors.append("CH7_CANDIDATE_ENTRY_NOT_A_MAPPING")
        else:
            try:
                candidate_id = candidate.get("candidate_id")
                if "pattern" in candidate and not isinstance(candidate.get("pattern"), Mapping):
                    schema_errors.append("CH7_PATTERN_FIELD_NOT_A_MAPPING")
            except Exception as exc:
                schema_errors.append(f"CH7_CANDIDATE_MAPPING_READ_ERROR:{type(exc).__name__}")

        if schema_errors:
            rejected_row = {
                "input_index": index,
                "candidate_id": candidate_id if isinstance(candidate_id, (str, int)) else None,
                "rejection_code": "CH7_MALFORMED_CANDIDATE_INPUT",
                "schema_errors": schema_errors,
                "input_type": type(candidate).__name__,
                "input_record": snapshot,
                "input_record_sha256": record_sha,
                "status": "FAILED_VALIDATION",
            }
            rejected.append(rejected_row)
            malformed.append({
                "input_index": index,
                "candidate_id": rejected_row["candidate_id"],
                "schema_errors": schema_errors,
                "input_record": snapshot,
                "input_record_sha256": record_sha,
            })
            result = {
                "input_index": index,
                "candidate_id": rejected_row["candidate_id"],
                "status": "FAILED_VALIDATION",
                "rules": [],
                "hard_blockers": ["CH7_MALFORMED_CANDIDATE_INPUT"],
                "schema_errors": schema_errors,
                "record_disposition": "MALFORMED_RECORD_RETAINED_IN_INPUT_ORDER",
                "input_record": snapshot,
                "input_record_sha256": record_sha,
            }
            result.update(_base_authority())
        else:
            try:
                result = evaluate(candidate)
                result["input_index"] = index
                result["record_disposition"] = "EVALUATED_BRANCH_RETAINED_IN_INPUT_ORDER"
                result["input_record"] = snapshot
                result["input_record_sha256"] = record_sha
                if result.get("status") == "FAILED_VALIDATION":
                    rejected.append({
                        "input_index": index,
                        "candidate_id": candidate_id,
                        "rejection_code": "CH7_CANDIDATE_EVALUATION_FAILED",
                        "input_type": type(candidate).__name__,
                        "input_record": snapshot,
                        "input_record_sha256": record_sha,
                        "status": "FAILED_VALIDATION",
                    })
            except Exception as exc:
                rejected_row = {
                    "input_index": index,
                    "candidate_id": candidate_id,
                    "rejection_code": "CH7_CANDIDATE_EVALUATION_EXCEPTION",
                    "input_type": type(candidate).__name__,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "input_record": snapshot,
                    "input_record_sha256": record_sha,
                    "status": "FAILED_VALIDATION",
                }
                rejected.append(rejected_row)
                result = {
                    "input_index": index,
                    "candidate_id": candidate_id,
                    "status": "FAILED_VALIDATION",
                    "rules": [],
                    "hard_blockers": ["CH7_CANDIDATE_EVALUATION_EXCEPTION"],
                    "error": f"{type(exc).__name__}: {exc}",
                    "record_disposition": "EVALUATION_FAILURE_RETAINED_IN_INPUT_ORDER",
                    "input_record": snapshot,
                    "input_record_sha256": record_sha,
                }
                result.update(_base_authority())
        results.append(result)

    counts = {"PASS": 0, "FAIL": 0, "UNTESTABLE": 0, "FAILED_VALIDATION": 0, "OTHER": 0}
    for result in results:
        state = result.get("status")
        if state in counts:
            counts[state] += 1
        else:
            counts["OTHER"] += 1

    # Candidate IDs are descriptive only. A collision is reported, never used
    # to merge, overwrite, rank, or select an input branch.
    id_groups: Dict[str, List[Dict[str, Any]]] = {}
    for result in results:
        cid = result.get("candidate_id")
        if isinstance(cid, str) and cid.strip():
            id_groups.setdefault(cid, []).append({
                "input_index": result["input_index"],
                "input_record_sha256": result.get("input_record_sha256"),
                "status": result.get("status"),
            })
    collisions = {cid: rows for cid, rows in id_groups.items() if len(rows) > 1}
    for result in results:
        cid = result.get("candidate_id")
        if isinstance(cid, str) and cid in collisions:
            result["duplicate_candidate_id"] = True
            result["duplicate_candidate_id_input_indices"] = [row["input_index"] for row in collisions[cid]]
        else:
            result["duplicate_candidate_id"] = False

    if not raw and collection_valid:
        aggregate_status = "NO_STRUCTURED_CANDIDATES"
    elif not collection_valid:
        aggregate_status = "FAILED_VALIDATION"
    elif counts["FAIL"] or counts["FAILED_VALIDATION"]:
        aggregate_status = "FAIL"
    elif counts["UNTESTABLE"]:
        aggregate_status = "UNTESTABLE"
    else:
        aggregate_status = "PASS"

    failure_indices = [row["input_index"] for row in results
                       if row.get("status") in ("FAIL", "FAILED_VALIDATION")]
    out = {
        "engine": ENGINE,
        "schema": "CH7_CANDIDATE_COLLECTION_RESULT_V2",
        "status": aggregate_status,
        "collection_kind": collection_kind,
        "candidate_count": len(raw),
        "input_record_count": len(raw),
        "preserved_record_count": len(results),
        "evaluated_candidate_count": sum(1 for result in results
                                          if result.get("record_disposition") == "EVALUATED_BRANCH_RETAINED_IN_INPUT_ORDER"),
        "rejected_candidate_count": len(rejected),
        "malformed_record_count": len(malformed),
        "failed_candidate_count": counts["FAIL"] + counts["FAILED_VALIDATION"],
        "candidate_status_counts": counts,
        "candidate_branch_order": [{
            "input_index": result["input_index"],
            "candidate_id": result.get("candidate_id"),
            "input_record_sha256": result.get("input_record_sha256"),
            "status": result.get("status"),
        } for result in results],
        "candidate_id_collisions": collisions,
        "failure_input_indices": failure_indices,
        "candidates": results,
        "candidate_alternatives": [{
            "input_index": result["input_index"],
            "candidate_id": result.get("candidate_id"),
            "status": result.get("status"),
            "input_record_sha256": result.get("input_record_sha256"),
        } for result in results],
        "failed_candidates": [result for result in results
                              if result.get("status") in ("FAIL", "FAILED_VALIDATION")],
        "rejected_candidates": rejected,
        "malformed_records": malformed,
        "input_order_preserved": True,
        "all_input_records_preserved": len(results) == len(raw),
        "candidate_policy": "ALL_BRANCHES_AND_ALTERNATIVES_PRESERVED; NO_DEDUPE; NO_RANK; NO_CANONICAL_SELECTION",
        "failure_policy": "FAILURES_RETAINED_WITH_ORIGINAL_INPUT_INDEX_CONTENT_SNAPSHOT_AND_SHA256",
        "malformed_record_policy": "MALFORMED_RECORDS_RETAINED_IN_CANDIDATES_AND_MALFORMED_RECORDS_LEDGER; NO_SILENT_FILTERING",
        "candidate_identity_binding_policy": "EXACT_CANDIDATE_ID_PLUS_CH5_IMMUTABLE_HASH_PLUS_CH3_CH4_CH5_COMPOSITE_HASH",
        "chapter6_evidence_binding_policy": "EXACT_CH6_INPUT_INDEX_AND_UPSTREAM_IDENTITY_RECEIPT; ID_ONLY_BINDING_PROHIBITED",
        "provider_authentication": "NOT_PERFORMED",
    }
    out.update(_base_authority())
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("payload")
    ap.add_argument("--output")
    args = ap.parse_args()
    with open(args.payload, "r", encoding="utf-8") as source:
        payload = json.load(source)
    result = evaluate_candidates(payload if isinstance(payload, (list, tuple)) else payload)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as target:
            json.dump(result, target, indent=2, ensure_ascii=False)
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))
