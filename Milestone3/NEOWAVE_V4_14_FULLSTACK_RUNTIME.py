#!/usr/bin/env python3
"""
$NEOWAVE V4.14 CH3+CH4+CH5+CH6+CH7+CH8+CH9+CH10+CH11+CH12 SOURCE-HARDENED FULLSTACK RUNTIME
================================

Purpose
-------
Integrates the current V3.8 deterministic-evidence-hardened operating contract, V11.6.0 exchange + yfinance recovery
market-data acquisition, the V3.1 Metric Capability Engine, SIE-1.0 Sector Intelligence
Engine, automatic metric calculation where dependencies exist, validation, cross-field
consistency, automatic panel eligibility, CAE-1.0 supporting-context autofetch, DSEE-1.0 deterministic structural evidence, NRVE-2.0 arithmetic verification, TPP-1.0 time/price geometry, PPC-1.0 post-pattern confirmation, MSA-1.0 parent-degree alignment, DG-1.0 reproducibility gating, MQG-1.2 fail-closed quality gating, and AIR-2.1 mandatory master infographic rendering.

Structural firewall
-------------------
This runtime NEVER invents or mutates the canonical NEOWAVE wave count. The
canonical structural_state must come from the NEOWAVE structural engine/skill
(or an already locked structural analysis). Technical, execution, financial,
forensic, valuation and empirical layers are supporting/context evidence only.

Image generation
----------------
This runtime emits INFOGRAPHIC_RENDER_PAYLOAD.json and invokes AIR-2.1 to generate a mandatory 2K master infographic. Rendering is composition-only: it must not recalculate structural, technical, financial, valuation or target values. AIR-2.1 falls back to SVG if PNG rendering is unavailable.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import hashlib
import math
from copy import deepcopy
import os
import re
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V116_PATH = HERE / "NEOWAVE_V11_6_0_MARE_EXCHANGE_YF_FUSION.py"
SIE_PATH = HERE / "NEOWAVE_SIE_1_0.py"
MQG_PATH = HERE / "NEOWAVE_MASTER_QUALITY_GATE_V1_2.py"
SCG_PATH = HERE / "NEOWAVE_STRUCTURAL_CERTIFICATION_GATE_V1_2.py"
GOVERNED_STRUCTURE_PATH = HERE / "current_layer" / "governed_structure_layer.py"
NRVE_PATH = HERE / "NEOWAVE_NUMERIC_RULE_VERIFICATION_ENGINE_V2.py"
AIR2_PATH = HERE / "NEOWAVE_AIR_2_1_RENDERER.py"
CONTEXT_PATH = HERE / "NEOWAVE_CONTEXT_AUTOFETCH_ENGINE_V1.py"
DSEE_PATH = HERE / "NEOWAVE_DETERMINISTIC_STRUCTURAL_EVIDENCE_ENGINE_V1.py"
TPP_PATH = HERE / "NEOWAVE_TIME_PRICE_PROPORTIONALITY_ENGINE_V1.py"
PPC_PATH = HERE / "NEOWAVE_POST_PATTERN_CONFIRMATION_ENGINE_V1.py"
MSA_PATH = HERE / "NEOWAVE_MTF_STRUCTURAL_ALIGNMENT_ENGINE_V1.py"
DG_PATH = HERE / "NEOWAVE_DETERMINISM_GATE_V1.py"
CH4_PATH = HERE / "NEOWAVE_CH4_INTERMEDIARY_OBSERVATIONS_ENGINE_V1.py"
CH5_PATH = HERE / "NEOWAVE_CH5_CENTRAL_CONSIDERATIONS_ENGINE_V1.py"
CH5_REMAINING_HOLDS_PATH = HERE / "current_layer" / "neowave_ch5_remaining_holds.py"
CH5_FULLSTACK_BRIDGE_PATH = HERE / "NEOWAVE_CH5_FULLSTACK_EVIDENCE_BRIDGE_V1.py"
CH6_PATH = HERE / "NEOWAVE_CH6_POST_CONSTRUCTIVE_RULES_ENGINE_V1.py"
CH7_PATH = HERE / "NEOWAVE_CH7_CONCLUSIONS_ENGINE_V1.py"
CH8_PATH = HERE / "NEOWAVE_CH8_COMPLEX_POLYWAVES_ENGINE_V1.py"
CH9_PATH = HERE / "NEOWAVE_CH9_BASIC_NEELY_EXTENSIONS_ENGINE_V2.py"
CH9_EVIDENCE_CONTRACT_PATH = HERE / "NEOWAVE_CH9_EVIDENCE_INPUT_CONTRACT_V1.py"
CH10_PATH = HERE / "NEOWAVE_CH10_ADVANCED_LOGIC_ENGINE_V1.py"
CH11_PATH = HERE / "NEOWAVE_CH11_ADVANCED_PROGRESS_LABEL_ENGINE_V1.py"
CH12_PATH = HERE / "NEOWAVE_CH12_SOURCE_TIGHTENING_ENGINE_V2.py"
CH12_MW_EVIDENCE_CONTRACT_PATH = HERE / "neowave_ch12_missing_wave_evidence_input_contract_v1.py"
CH3_PATH = HERE / "NEOWAVE_CH3_PRELIMINARY_ANALYSIS_ENGINE_V1.py"
LSE_PATH = HERE / "current_layer" / "late_stage_extension_engine.py"
MFE15_PATH = HERE / "current_layer" / "neowave_mfe_15m.py"
CLASSIFY_PATH = HERE / "current_layer" / "neowave_skill_classify.py"
FORECAST_FIRST_PATH = HERE / "current_layer" / "neowave_forecast_first.py"
CH2_RANGE_OHLC_CHANNEL_PATH = HERE / "current_layer" / "neowave_ch2_raw_ohlc_range_channel.py"

def _assert_range_channel_instrument_provenance_match(sde_evidence: Mapping[str, Any], range_binding: Mapping[str, Any]) -> str:
    """Require the OHLC range channel and native SDE handoff to name one instrument contract."""
    handoff = sde_evidence.get("ch2_handoff") if isinstance(sde_evidence.get("ch2_handoff"), Mapping) else {}
    sde_digest = sde_evidence.get("instrument_provenance_sha256")
    handoff_digest = handoff.get("instrument_provenance_sha256")
    range_digest = range_binding.get("instrument_provenance_sha256")
    if not isinstance(sde_digest, str) or len(sde_digest) != 64:
        raise RuntimeError("V4_14_SDE_INSTRUMENT_PROVENANCE_DIGEST_REQUIRED")
    if handoff_digest != sde_digest:
        raise RuntimeError("V4_14_SDE_CH2_INSTRUMENT_PROVENANCE_HANDOFF_MISMATCH")
    if range_digest != sde_digest:
        raise RuntimeError("V4_14_RANGE_OHLC_INSTRUMENT_PROVENANCE_MISMATCH")
    handoff_record = handoff.get("instrument_provenance")
    range_record = range_binding.get("instrument_provenance")
    if not isinstance(handoff_record, Mapping) or not isinstance(range_record, Mapping) or dict(handoff_record) != dict(range_record):
        raise RuntimeError("V4_14_RANGE_OHLC_INSTRUMENT_PROVENANCE_RECORD_MISMATCH")
    return sde_digest


CHAPTER_EXECUTION_ORDER = ["CH3_PRELIMINARY_ANALYSIS","CH4_INTERMEDIARY_OBSERVATIONS","CH5_CENTRAL_CONSIDERATIONS","CH6_POST_CONSTRUCTIVE_LOGIC","CH7_CONCLUSIONS","CH8_COMPLEX_CONSTRUCTION","CH9_BASIC_NEELY_EXTENSIONS","CH10_ADVANCED_LOGIC_RULES","CH11_ADVANCED_PROGRESS_LABELS","CH12_SOURCE_TIGHTENING"]
NON_GATING_CHAPTERS = ("CH7_CONCLUSIONS", "CH11_ADVANCED_PROGRESS_LABELS")
ACTIVE_FINALIZATION_GATE_ORDER = [
    chapter for chapter in CHAPTER_EXECUTION_ORDER if chapter not in NON_GATING_CHAPTERS
]


CH8_CANDIDATE_SOURCE_FIELDS = ("chapter8_candidates", "pattern_candidates", "candidates", "scenarios")


def _collect_ch8_candidate_inputs(structural_state: Any) -> Dict[str, Any]:
    """Collect every explicitly supplied CH8 candidate source without truthy fallback.

    Each present source is retained in declared order. Empty collections remain
    explicit empty sources; scalars/None are kept as one malformed input record.
    No candidate-ID deduplication or alias-source substitution is performed.
    """
    state = structural_state if isinstance(structural_state, Mapping) else {}
    present = [name for name in CH8_CANDIDATE_SOURCE_FIELDS if name in state]
    candidates: List[Any] = []
    source_fields: List[str] = []
    source_item_indices: List[int] = []
    collection_sources: List[Dict[str, Any]] = []
    for field in present:
        value = state[field]
        if isinstance(value, Mapping):
            items = [value]
            container_type = "MAPPING_AS_SINGLE_CANDIDATE"
        elif isinstance(value, (list, tuple)):
            items = list(value)
            container_type = "ORDERED_COLLECTION"
        else:
            items = [value]
            container_type = "SCALAR_RETAINED_AS_ONE_INPUT"
        start = len(candidates)
        candidates.extend(items)
        source_fields.extend([field] * len(items))
        source_item_indices.extend(range(len(items)))
        collection_sources.append({
            "source_field": field,
            "container_type": container_type,
            "input_count": len(items),
            "input_start_index": start,
            "input_end_index_exclusive": len(candidates),
            "explicitly_present": True,
        })
    if not present and isinstance(structural_state, Mapping) and structural_state.get("pattern_family"):
        candidates = [structural_state]
        source_fields = ["structural_state_fallback"]
        source_item_indices = [0]
        collection_sources.append({
            "source_field": "structural_state_fallback",
            "container_type": "MAPPING_AS_SINGLE_CANDIDATE",
            "input_count": 1,
            "input_start_index": 0,
            "input_end_index_exclusive": 1,
            "explicitly_present": False,
        })
    return {
        "candidates": candidates,
        "source_fields": source_fields,
        "source_item_indices": source_item_indices,
        "collection_sources": collection_sources,
        "present_source_fields": present,
    }


def _ch8_failure_preservation_aggregate(candidate_inputs: Mapping[str, Any], error: Exception) -> Dict[str, Any]:
    """Retain every CH8 input even if the evaluator module or aggregate adapter fails."""
    candidates = list(candidate_inputs.get("candidates", []))
    fields = list(candidate_inputs.get("source_fields", []))
    local_indices = list(candidate_inputs.get("source_item_indices", []))
    sources = list(candidate_inputs.get("collection_sources", []))
    rows = []
    for index, value in enumerate(candidates):
        complete = True
        try:
            raw_json = json.dumps(value, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=True, allow_nan=False)
            snapshot = json.loads(raw_json)
            basis = "CANONICAL_JSON_UTF8"
        except Exception:
            try:
                rendered = repr(value)
            except Exception as repr_exc:
                rendered = f"<repr-failed:{type(repr_exc).__name__}>"
            snapshot = {"__python_type__": f"{type(value).__module__}.{type(value).__qualname__}",
                        "__repr__": rendered}
            raw_json = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            basis = "TYPED_REPR_FALLBACK_UTF8"
            complete = False
        digest = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
        candidate_id = None
        if isinstance(value, Mapping):
            try:
                candidate_id = value.get("candidate_id")
                if candidate_id is not None and not isinstance(candidate_id, str):
                    candidate_id = None
            except Exception:
                candidate_id = None
        detail = f"{type(error).__name__}: {error}"
        row = {
            "engine": "CH8-CMPX-1.0", "status": "FAILED_VALIDATION",
            "diagnostic_status": "FAILED_VALIDATION", "input_index": index,
            "input_source_field": fields[index] if index < len(fields) else None,
            "source_item_index": local_indices[index] if index < len(local_indices) else index,
            "candidate_id": candidate_id, "admission_status": "REJECTED",
            "rejection_reason": {"code": "CH8_AGGREGATE_EXECUTION_EXCEPTION", "detail": detail},
            "validation_errors": [{"path": "$", "code": "CH8_AGGREGATE_EXECUTION_EXCEPTION",
                                   "expected_type": "completed_ch8_evaluation", "actual_type": type(error).__name__,
                                   "detail": detail}],
            "malformed_record": True, "malformed_reason": "CH8_AGGREGATE_EXECUTION_EXCEPTION",
            "record_hash": digest, "input_record_sha256": digest, "record_hash_algorithm": "SHA256",
            "record_hash_basis": basis, "raw_record_snapshot": snapshot,
            "raw_record_preserved": True, "raw_record_snapshot_complete": complete,
            "rules": [], "hard_blockers": ["CH8_AGGREGATE_EXECUTION_EXCEPTION"],
        }
        rows.append(row)
    count = len(candidates)
    account_ok = len(rows) == count and all(row.get("input_index") == i for i, row in enumerate(rows))
    rejected_records = [{key: row.get(key) for key in (
        "input_index", "input_source_field", "source_item_index", "candidate_id", "rejection_reason",
        "validation_errors", "record_hash", "record_hash_algorithm", "record_hash_basis", "raw_record_preserved")}
        for row in rows]
    malformed_records = [{key: row.get(key) for key in (
        "input_index", "input_source_field", "source_item_index", "malformed_reason", "rejection_reason",
        "validation_errors", "record_hash", "input_record_sha256", "record_hash_basis",
        "raw_record_preserved", "raw_record_snapshot_complete")}
        for row in rows]
    return {
        "engine": "CH8-CMPX-1.0", "status": "FAILED_VALIDATION", "diagnostic_status": "FAILED_VALIDATION",
        "candidate_count": count, "input_record_count": count, "preserved_record_count": len(rows),
        "accepted_candidate_count": 0, "evaluated_candidate_count": 0,
        "rejected_candidate_count": len(rows), "failed_candidate_count": len(rows),
        "candidates": rows, "hard_blockers": ["CH8_AGGREGATE_EXECUTION_EXCEPTION"],
        "malformed_record_count": len(rows), "malformed_records": malformed_records,
        "rejected_records": rejected_records, "candidate_status_counts": {"FAILED_VALIDATION": count},
        "candidate_input_indices": [row["input_index"] for row in rows],
        "input_order_preserved": account_ok, "candidate_accounting_invariant": account_ok,
        "candidate_accounting_status": "PASS" if account_ok else "FAIL",
        "unaccounted_input_indices": [], "all_input_records_preserved": account_ok and all(row["raw_record_snapshot_complete"] for row in rows),
        "candidate_collection_sources": sources,
        "error": f"{type(error).__name__}: {error}",
        "structural_mutation_allowed": False, "final_lock_permitted": False,
        "authorization_status": "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE", "certification_authority": "NONE",
    }


def _chapter7_non_gating_envelope(result: Mapping[str, Any]) -> Dict[str, Any]:
    """Force Chapter 7 into a diagnostic-only authority envelope."""
    out = dict(result) if isinstance(result, Mapping) else {
        "status": "FAILED_VALIDATION", "hard_blockers": ["CH7_RESULT_NOT_A_MAPPING"]
    }
    out.update({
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
    })
    return out



def _chapter8_non_authorizing_envelope(result: Mapping[str, Any], evidence_bridge_summary: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Preserve CH8 measurements and expose the real upstream evidence bridge.

    The bridge establishes candidate-specific content lineage only. It does not
    authenticate a provider, grant certification, or grant final-lock authority.
    Missing tree/ledger/CH6/CH7 inputs remain explicit and keep this active gate
    blocked; the old NOT_IMPLEMENTED placeholder is no longer emitted.
    """
    out = dict(result) if isinstance(result, Mapping) else {
        "status": "FAILED_VALIDATION", "hard_blockers": ["CH8_RESULT_NOT_A_MAPPING"]
    }
    diagnostic_value = out["diagnostic_status"] if "diagnostic_status" in out else out.get("status", "NOT_EVALUATED")
    diagnostic_status = str(diagnostic_value if diagnostic_value not in (None, "") else "NOT_EVALUATED").upper()
    bridge = dict(evidence_bridge_summary) if isinstance(evidence_bridge_summary, Mapping) else {
        "schema": "CH8_FULLSTACK_EVIDENCE_INPUT_BRIDGE_1_0", "input_record_count": 0,
        "binding_status_counts": {}, "candidate_bindings": [],
        "missing": [
            "SEALED_CH3_WAVE_AND_PIVOT_LEDGER",
            "EXACT_CH6_UPSTREAM_CANDIDATE_EVIDENCE_ENVELOPE_AND_RECEIPT",
            "EXACT_CH7_RECURSIVE_COMPLEXITY_AND_DEGREE_EVIDENCE",
            "CH8_SOURCE_STRUCTURE_TREE_AND_MEASURED_EVALUATION",
        ],
    }
    counts = bridge.get("binding_status_counts") if isinstance(bridge.get("binding_status_counts"), Mapping) else {}
    total = int(bridge.get("input_record_count") or 0)
    bound = int(counts.get("CONTENT_BOUND") or 0)
    failed = int(counts.get("FAILED_VALIDATION") or 0)
    missing = int(counts.get("UNTESTABLE") or 0) + int(counts.get("UNBOUND") or 0) + int(counts.get("AMBIGUOUS") or 0) + int(counts.get("MALFORMED") or 0)
    bridge_status = "NO_CANDIDATE_INPUTS" if total == 0 else "FAILED_VALIDATION" if failed else "CONTENT_BOUND" if bound == total else "PARTIAL_OR_UNTESTABLE"
    existing = out.get("authorization_blockers")
    blockers = [str(x) for x in existing] if isinstance(existing, list) else []
    if bridge_status != "CONTENT_BOUND":
        blockers.append("CH8_UPSTREAM_EVIDENCE_INPUTS_NOT_FULLY_CONTENT_BOUND")
    blockers.append("CH8_HAS_NO_FINAL_LOCK_GRANT_AUTHORITY")
    bridge_required = set(bridge.get("missing", []) or [])
    for binding_row in bridge.get("candidate_bindings", []):
        if isinstance(binding_row, Mapping):
            bridge_required.update(str(x) for x in (binding_row.get("missing") or []))
    out.update({
        "status": diagnostic_status, "diagnostic_status": diagnostic_status,
        "authorization_status": "BLOCKED_NO_CH8_FINAL_LOCK_GRANT_AUTHORITY" if bridge_status == "CONTENT_BOUND" else "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE",
        "authorization_blockers": sorted(set(blockers)),
        "evidence_bridge_status": bridge_status,
        "evidence_bridge_summary": bridge,
        "evidence_bridge_content_bound_count": bound,
        "evidence_bridge_unresolved_count": missing,
        "evidence_bridge_failed_count": failed,
        "evidence_bridge_required": [] if bridge_status == "CONTENT_BOUND" else sorted(bridge_required),
        "authority_scope": "CONTENT_BOUND_DIAGNOSTIC_ONLY_NO_PROVIDER_AUTHENTICATION",
        "gating_role": "ACTIVE_FINALIZATION_GATE_AUTHORIZATION_WITHHELD",
        "certification_authority": "NONE", "final_lock_authority": "NONE",
        "final_lock_grant_authority": False, "final_lock_veto_authority": False,
        "final_lock_permitted": False, "canonical_selection": "NONE",
        "structural_mutation_allowed": False, "execution_preserved": True,
    })
    return out


def _chapter9_non_authorizing_envelope(result: Mapping[str, Any]) -> Dict[str, Any]:
    """Preserve CH9 diagnostics and verified evidence status; never grant lock authority."""
    out = dict(result) if isinstance(result, Mapping) else {
        "status": "FAILED_VALIDATION", "hard_blockers": ["CH9_RESULT_NOT_A_MAPPING"]
    }
    diagnostic_status = str(out.get("diagnostic_status") or out.get("status") or "NOT_EVALUATED").upper()
    retained_candidates = []
    raw_candidates = out.get("candidates")
    contract_states = []
    if isinstance(raw_candidates, list):
        for item in raw_candidates:
            if isinstance(item, Mapping):
                candidate = dict(item)
                candidate_diag_value = candidate["diagnostic_status"] if "diagnostic_status" in candidate else candidate.get("status", "NOT_EVALUATED")
                candidate_diag = str(candidate_diag_value if candidate_diag_value not in (None, "") else "NOT_EVALUATED").upper()
                contract_state = str(candidate.get("evidence_contract_status") or "UNTESTABLE").upper()
                contract_states.append(contract_state)
                candidate.update({
                    "status": candidate_diag,
                    "diagnostic_status": candidate_diag,
                    "authorization_status": "BLOCKED_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY" if contract_state == "EVIDENCE_VERIFIED" else ("BLOCKED_EVIDENCE_VALIDATION_FAILED" if contract_state == "FAILED_VALIDATION" else "BLOCKED_PENDING_AUTHENTICATED_EVIDENCE"),
                    "authorization_blockers": ["CH9_HAS_NO_FINAL_LOCK_GRANT_AUTHORITY"] if contract_state == "EVIDENCE_VERIFIED" else (["CH9_EVIDENCE_VALIDATION_FAILED"] if contract_state == "FAILED_VALIDATION" else ["CH9_EVIDENCE_INPUT_NOT_VERIFIED"]),
                    "certification_authority": "NONE", "final_lock_authority": "NONE",
                    "final_lock_grant_authority": False, "final_lock_veto_authority": False,
                    "final_lock_permitted": False, "structural_mutation_allowed": False,
                })
                retained_candidates.append(candidate)
            else:
                retained_candidates.append(item)
                contract_states.append("UNTESTABLE")
        out["candidates"] = retained_candidates
    if not contract_states:
        contract_state = str(out.get("evidence_contract_status") or "UNTESTABLE").upper()
    elif all(x == "EVIDENCE_VERIFIED" for x in contract_states):
        contract_state = "EVIDENCE_VERIFIED"
    elif "FAILED_VALIDATION" in contract_states:
        contract_state = "FAILED_VALIDATION"
    else:
        contract_state = "UNTESTABLE"
    if contract_state == "EVIDENCE_VERIFIED":
        authorization_status = "BLOCKED_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY"
        blockers = ["CH9_HAS_NO_FINAL_LOCK_GRANT_AUTHORITY"]
    elif contract_state == "FAILED_VALIDATION":
        authorization_status = "BLOCKED_EVIDENCE_VALIDATION_FAILED"
        blockers = ["CH9_EVIDENCE_VALIDATION_FAILED"]
    else:
        authorization_status = "BLOCKED_PENDING_AUTHENTICATED_EVIDENCE"
        blockers = ["CH9_EVIDENCE_INPUT_NOT_VERIFIED"]
    input_record_count = int(out.get("input_record_count", out.get("candidate_count", 0)) or 0)
    gate_hard_blockers = [str(x) for x in (out.get("hard_blockers") or [])]
    if input_record_count <= 0:
        required_gate_status = "BLOCKED_MISSING_REQUIRED_EVIDENCE_INPUT"
        blockers = sorted(set(blockers + ["CH9_REQUIRED_GATE_INPUT_PAYLOAD_MISSING"]))
        gate_hard_blockers.append("CH9_REQUIRED_GATE_INPUT_PAYLOAD_MISSING")
    elif contract_state != "EVIDENCE_VERIFIED":
        required_gate_status = "BLOCKED_EVIDENCE_CONTRACT_NOT_VERIFIED"
        gate_hard_blockers.append("CH9_REQUIRED_EVIDENCE_CONTRACT_NOT_VERIFIED")
    else:
        required_gate_status = "BLOCKED_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY"
    out.update({
        "status": diagnostic_status, "diagnostic_status": diagnostic_status,
        "authorization_status": authorization_status,
        "authorization_blockers": blockers,
        "hard_blockers": sorted(set(gate_hard_blockers)),
        "required_gate": True,
        "required_gate_status": required_gate_status,
        "required_gate_input_record_count": input_record_count,
        "required_gate_payload_present": input_record_count > 0,
        "required_gate_bypass_permitted": False,
        "evidence_contract_schema": "CH9_EVIDENCE_INPUT_1_2",
        "evidence_contract_status": contract_state,
        "evidence_contract_required": [
            "EXACT_CH3_CH4_CH5_COMPOSITE_CANDIDATE_IDENTITY",
            "EXACT_CANDIDATE_SPECIFIC_CH6_RECEIPT",
            "EXACT_CH7_RECURSIVE_COMPLEXITY_PROOF_TREE_AND_DEGREE_EVIDENCE",
            "EXACT_CH8_CANDIDATE_INPUT_AND_DIAGNOSTIC_IDENTITY",
            "MDA_2_1_TWO_AUTHORITY_SIGNED_OHLC_LEDGER_RECEIPT",
            "SEALED_PIVOT_LEDGER_AND_OHLC_BAR_CORRESPONDENCE",
            "EXACT_TIMEFRAME_AND_IMMUTABLE_ANALYSIS_CUTOFF",
        ],
        "authority_scope": "EVIDENCE_INPUT_ONLY_NO_FINAL_LOCK_GRANT",
        "gating_role": "ACTIVE_FINALIZATION_GATE_AUTHORIZATION_WITHHELD",
        "certification_authority": "NONE", "final_lock_authority": "NONE",
        "final_lock_grant_authority": False, "final_lock_veto_authority": False,
        "final_lock_permitted": False, "canonical_selection": "NONE",
        "structural_mutation_allowed": False, "execution_preserved": True,
    })
    return out



CH9_CANDIDATE_SOURCE_FIELDS = ("chapter9_candidates", "pattern_candidates", "candidates", "scenarios")


def _collect_ch9_candidate_inputs(structural_state: Any) -> Dict[str, Any]:
    """Collect every explicit CH9 candidate source without alias substitution.

    All present source fields are concatenated in declared field order. Empty
    collections stay visible in collection_sources; scalars and None are kept
    as one malformed input. Duplicate candidate IDs and identical records are
    not deduplicated. A non-mapping structural_state is itself retained as one
    malformed root input (unless it is None, which means no structural state).
    """
    if not isinstance(structural_state, Mapping):
        if structural_state is None:
            return {"candidates": [], "source_fields": [], "source_item_indices": [],
                    "collection_sources": [], "input_sources_present": [], "input_count": 0}
        return {
            "candidates": [structural_state], "source_fields": ["structural_state"],
            "source_item_indices": [0],
            "collection_sources": [{"source_field": "structural_state",
                "container_type": "SCALAR_RETAINED_AS_ONE_MALFORMED_INPUT", "input_count": 1,
                "input_start_index": 0, "input_end_index_exclusive": 1, "explicitly_present": True}],
            "input_sources_present": ["structural_state"], "input_count": 1,
        }

    state = structural_state
    present = [name for name in CH9_CANDIDATE_SOURCE_FIELDS if name in state]
    candidates: List[Any] = []
    source_fields: List[str] = []
    source_item_indices: List[int] = []
    collection_sources: List[Dict[str, Any]] = []
    for field in present:
        value = state[field]
        if isinstance(value, Mapping):
            items = [value]
            kind = "MAPPING_AS_SINGLE_CANDIDATE"
        elif isinstance(value, (list, tuple)):
            items = list(value)
            kind = "ORDERED_COLLECTION"
        else:
            items = [value]
            kind = "SCALAR_RETAINED_AS_ONE_INPUT"
        start = len(candidates)
        candidates.extend(items)
        source_fields.extend([field] * len(items))
        source_item_indices.extend(range(len(items)))
        collection_sources.append({
            "source_field": field, "container_type": kind,
            "input_count": len(items), "input_start_index": start,
            "input_end_index_exclusive": len(candidates), "explicitly_present": True,
        })

    # Preserve the legacy whole-state candidate only when no explicit source
    # field exists. Explicit empty aliases suppress this fallback by presence.
    if not present and "pattern_family" in state:
        candidates = [state]
        source_fields = ["structural_state_fallback"]
        source_item_indices = [0]
        collection_sources = [{
            "source_field": "structural_state_fallback",
            "container_type": "MAPPING_AS_SINGLE_CANDIDATE",
            "input_count": 1, "input_start_index": 0,
            "input_end_index_exclusive": 1, "explicitly_present": False,
        }]
    return {
        "candidates": candidates, "source_fields": source_fields,
        "source_item_indices": source_item_indices,
        "collection_sources": collection_sources,
        "input_sources_present": present, "input_count": len(candidates),
    }


def _ch9_fullstack_snapshot(value: Any, _seen=None, _depth: int = 0):
    """JSON-safe snapshot used if CH9 module import/evaluation itself fails."""
    if _seen is None:
        _seen = set()
    if _depth > 64:
        return {"__snapshot_marker__": "MAX_DEPTH_REACHED", "__python_type__": type(value).__name__}
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__nonfinite_float__": repr(value)}
    if isinstance(value, bytes):
        import base64
        return {"__bytes_base64__": base64.b64encode(value).decode("ascii")}
    if isinstance(value, bytearray):
        import base64
        return {"__bytearray_base64__": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, Mapping):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            if all(isinstance(key, str) for key in value):
                return {key: _ch9_fullstack_snapshot(item, _seen, _depth + 1) for key, item in value.items()}
            return {"__mapping_entries__": [[_ch9_fullstack_snapshot(k, _seen, _depth + 1),
                    _ch9_fullstack_snapshot(v, _seen, _depth + 1)] for k, v in value.items()],
                    "__python_type__": type(value).__name__}
        finally:
            _seen.discard(ident)
    if isinstance(value, (list, tuple)):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            return [_ch9_fullstack_snapshot(x, _seen, _depth + 1) for x in value]
        finally:
            _seen.discard(ident)
    if isinstance(value, (set, frozenset)):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            items = [_ch9_fullstack_snapshot(x, _seen, _depth + 1) for x in value]
            items.sort(key=lambda x: json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
            return {"__set_items__": items, "__python_type__": type(value).__name__}
        finally:
            _seen.discard(ident)
    try:
        rendered = repr(value)
    except Exception as exc:
        rendered = f"<repr-failed:{type(exc).__name__}>"
    return {"__python_type__": f"{type(value).__module__}.{type(value).__qualname__}",
            "__repr__": rendered[:8192], "__snapshot_marker__": "OPAQUE_OBJECT_REPR"}


def _ch9_snapshot_complete(snapshot: Any) -> bool:
    if isinstance(snapshot, Mapping):
        if snapshot.get("__snapshot_marker__") in {"MAX_DEPTH_REACHED", "CIRCULAR_REFERENCE", "OPAQUE_OBJECT_REPR"}:
            return False
        return all(_ch9_snapshot_complete(v) for v in snapshot.values())
    if isinstance(snapshot, list):
        return all(_ch9_snapshot_complete(v) for v in snapshot)
    return True


def _ch9_failure_preservation_aggregate(candidate_inputs: Mapping[str, Any], error: Exception) -> Dict[str, Any]:
    """Retain one indexed rejection row per CH9 input if the engine fails."""
    candidates = list(candidate_inputs.get("candidates", []))
    fields = list(candidate_inputs.get("source_fields", []))
    local_indices = list(candidate_inputs.get("source_item_indices", []))
    sources = list(candidate_inputs.get("collection_sources", []))
    rows = []
    for index, value in enumerate(candidates):
        snapshot = _ch9_fullstack_snapshot(value)
        encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        candidate_id = value.get("candidate_id") if isinstance(value, Mapping) and isinstance(value.get("candidate_id"), str) else None
        detail = f"{type(error).__name__}: {error}"
        rows.append({
            "engine": "CH9-BNE-2.0", "input_index": index,
            "input_source_field": fields[index] if index < len(fields) else None,
            "source_item_index": local_indices[index] if index < len(local_indices) else index,
            "candidate_id": candidate_id, "status": "FAILED_VALIDATION",
            "diagnostic_status": "FAILED_VALIDATION", "admission_status": "REJECTED",
            "malformed_record": True, "malformed_reason": "CH9_FULLSTACK_EVALUATION_EXCEPTION",
            "rejection_reason": {"code": "CH9_FULLSTACK_EVALUATION_EXCEPTION", "detail": detail},
            "validation_errors": [{"path": "$", "code": "CH9_FULLSTACK_EVALUATION_EXCEPTION",
                "actual_type": type(error).__name__, "detail": detail}],
            "record_hash": digest, "input_record_sha256": digest,
            "record_hash_algorithm": "SHA256", "record_hash_basis": "CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1",
            "raw_record_snapshot": snapshot, "raw_record_snapshot_complete": _ch9_snapshot_complete(snapshot),
            "raw_record_preserved": True, "hash_computed_before_normalization": True,
            "rules": [], "executed_rule_ids": [], "registered_rule_ids": [], "rule_count": 0,
            "evidence_contract_status": "UNTESTABLE", "final_lock_permitted": False,
            "certification_authority": "NONE", "structural_mutation_allowed": False,
            "hard_blockers": ["CH9_FULLSTACK_EVALUATION_EXCEPTION"],
        })
    count = len(candidates)
    indices = [row["input_index"] for row in rows]
    accounting_ok = len(rows) == count and indices == list(range(count))
    rejected = [dict(row) for row in rows]
    return {
        "engine": "CH9-BNE-2.0", "status": "FAILED_VALIDATION", "diagnostic_status": "FAILED_VALIDATION",
        "candidate_count": count, "input_record_count": count, "preserved_record_count": len(rows),
        "accepted_candidate_count": 0, "rejected_candidate_count": len(rows),
        "malformed_record_count": len(rows), "evaluated_candidate_count": 0,
        "candidate_accounting_invariant": accounting_ok,
        "candidate_accounting_status": "PASS" if accounting_ok else "FAIL",
        "unaccounted_input_indices": [] if accounting_ok else [i for i in range(count) if i not in indices],
        "all_input_records_preserved": accounting_ok and all(x["raw_record_preserved"] for x in rows),
        "candidate_input_indices": indices, "input_order_preserved": accounting_ok,
        "candidates": rows, "rejected_records": rejected, "malformed_records": rejected,
        "candidate_collection_sources": sources, "present_input_source_fields": list(candidate_inputs.get("input_sources_present", [])),
        "hard_blockers": ["CH9_FULLSTACK_EVALUATION_EXCEPTION"],
        "evidence_contract_status": "UNTESTABLE",
        "authorization_status": "BLOCKED_PENDING_AUTHENTICATED_EVIDENCE",
        "authorization_blockers": ["CH9_EVIDENCE_INPUT_NOT_VERIFIED"],
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False, "error": f"{type(error).__name__}: {error}",
    }

def _chapter7_canonical_sha(value: Any) -> str:
    """Use the CH3->CH5 canonical JSON digest encoding for identity and receipts."""
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         default=str, allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _chapter7_valid_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-fA-F]{64}", value))


def _chapter7_identity_tuple(candidate: Any) -> Tuple[Optional[Tuple[str, str]], List[str]]:
    """Recompute the content-only (CH5 immutable, CH3-CH5 composite) identity key."""
    if not isinstance(candidate, Mapping):
        return None, ["CH7_CANDIDATE_NOT_A_MAPPING"]
    pattern = candidate.get("pattern") if isinstance(candidate.get("pattern"), Mapping) else {}

    def value(name: str):
        return candidate.get(name) if name in candidate else pattern.get(name)

    candidate_id = value("candidate_id")
    envelope = value("ch3_ch4_ch5_candidate_identity")
    declared = value("ch3_ch4_ch5_candidate_identity_sha256")
    ch5_sha = value("chapter5_immutable_identity_sha256")
    errors = []
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        errors.append("CH7_CANDIDATE_ID_MISSING")
    if not isinstance(envelope, Mapping):
        errors.append("CH7_CH3_CH4_CH5_IDENTITY_ENVELOPE_MISSING")
        return None, errors
    if envelope.get("schema") != "NEOWAVE_CH3_CH4_CH5_IMMUTABLE_CANDIDATE_IDENTITY_V1":
        errors.append("CH7_CH3_CH4_CH5_IDENTITY_SCHEMA_MISMATCH")
    if envelope.get("candidate_id") != candidate_id:
        errors.append("CH7_CANDIDATE_IDENTITY_ID_MISMATCH")
    if not _chapter7_valid_sha(declared):
        errors.append("CH7_COMPOSITE_IDENTITY_SHA_MISSING_OR_INVALID")
    else:
        try:
            if _chapter7_canonical_sha(envelope) != str(declared).lower():
                errors.append("CH7_COMPOSITE_IDENTITY_SHA_MISMATCH")
        except (TypeError, ValueError):
            errors.append("CH7_COMPOSITE_IDENTITY_NOT_CANONICAL_JSON")
    if not _chapter7_valid_sha(ch5_sha):
        errors.append("CH7_CH5_IDENTITY_SHA_MISSING_OR_INVALID")

    ch3 = envelope.get("ch3") if isinstance(envelope.get("ch3"), Mapping) else None
    ch4 = envelope.get("ch4") if isinstance(envelope.get("ch4"), Mapping) else None
    ch5 = envelope.get("ch5") if isinstance(envelope.get("ch5"), Mapping) else None
    if ch3 is None or ch4 is None or ch5 is None:
        errors.append("CH7_COMPOSITE_IDENTITY_COMPONENT_MISSING")
    else:
        if ch5.get("immutable_identity_sha256") != ch5_sha:
            errors.append("CH7_CH5_IDENTITY_LINK_MISMATCH")
        for field in ("source_snapshot_sha256", "wave_ledger_sha256", "pivot_ledger_sha256", "handoff_provenance_sha256"):
            if not _chapter7_valid_sha(ch3.get(field)):
                errors.append("CH7_CH3_" + field.upper() + "_INVALID")
        provenance = ch3.get("handoff_provenance")
        if not isinstance(provenance, Mapping):
            errors.append("CH7_CH3_HANDOFF_PROVENANCE_MISSING")
        elif _chapter7_valid_sha(ch3.get("handoff_provenance_sha256")):
            if _chapter7_canonical_sha(dict(provenance)) != ch3.get("handoff_provenance_sha256"):
                errors.append("CH7_CH3_HANDOFF_PROVENANCE_SHA_MISMATCH")
        supplied_provenance = value("ch3_handoff_provenance")
        if supplied_provenance is not None and supplied_provenance != provenance:
            errors.append("CH7_CH3_HANDOFF_PROVENANCE_CANDIDATE_MISMATCH")
        for field in ("source_candidate_sha256", "source_handoff_sha256", "pivot_ledger_sha256"):
            if not _chapter7_valid_sha(ch4.get(field)):
                errors.append("CH7_CH4_" + field.upper() + "_INVALID")
        if not isinstance(ch4.get("ordered_wave_ids"), list) or not ch4.get("ordered_wave_ids"):
            errors.append("CH7_CH4_ORDERED_WAVE_IDS_MISSING")
        for field in ("immutable_identity_sha256", "specialist_bundle_sha256", "source_pdf_sha256"):
            if not _chapter7_valid_sha(ch5.get(field)):
                errors.append("CH7_CH5_" + field.upper() + "_INVALID")

    if errors:
        return None, sorted(set(errors))
    return (str(ch5_sha).lower(), str(declared).lower()), []


def _chapter7_build_ch6_receipts(ch6_result: Any, ch6_inputs: Any = None) -> Tuple[Dict[Tuple[str, str], List[Dict[str, Any]]], Dict[str, Any]]:
    """Build receipts from CH6 rows' embedded immutable envelopes; never use array positions."""
    receipts: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    summary = {"ch6_aggregate_valid": False, "ch6_candidate_rows": 0, "receipts_built": 0,
               "rows_rejected": 0, "rejection_reasons": [],
               "binding_authority": "RUNTIME_CONTENT_BINDING_NOT_PROVIDER_AUTHENTICATION",
               "input_array_consulted": False, "candidate_name_join_used": False,
               "array_index_join_used": False}
    if not isinstance(ch6_result, Mapping):
        summary["rejection_reasons"].append("CH6_AGGREGATE_NOT_A_MAPPING")
        return receipts, summary
    rows = ch6_result.get("candidates")
    if not isinstance(rows, list):
        summary["rejection_reasons"].append("CH6_CANDIDATE_ROWS_MISSING")
        return receipts, summary
    declared_aggregate_sha = ch6_result.get("determinism_sha256")
    try:
        aggregate_body = {key: value for key, value in ch6_result.items() if key != "determinism_sha256"}
        recomputed_aggregate_sha = hashlib.sha256(json.dumps(aggregate_body, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), default=str, allow_nan=False).encode("utf-8")).hexdigest()
    except (TypeError, ValueError) as exc:
        summary["rejection_reasons"].append("CH6_AGGREGATE_NOT_CANONICAL_JSON:" + type(exc).__name__)
        return receipts, summary
    aggregate_valid = (_chapter7_valid_sha(declared_aggregate_sha) and recomputed_aggregate_sha == str(declared_aggregate_sha).lower()
        and ch6_result.get("final_lock_permitted") is False and ch6_result.get("certification_authority") == "NONE"
        and str(ch6_result.get("engine") or "").startswith("CH6-"))
    summary["ch6_aggregate_valid"] = bool(aggregate_valid)
    summary["ch6_candidate_rows"] = len(rows)
    if not aggregate_valid:
        summary["rejection_reasons"].append("CH6_AGGREGATE_HASH_OR_AUTHORITY_CONTRACT_INVALID")
        return receipts, summary
    for row_number, row in enumerate(rows):
        if not isinstance(row, Mapping):
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append(f"CH6_ROW_{row_number}_NOT_A_MAPPING")
            continue
        source_candidate = row.get("upstream_candidate_evidence_envelope")
        source_sha = row.get("upstream_candidate_evidence_envelope_sha256")
        if not isinstance(source_candidate, Mapping):
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append(f"CH6_ROW_{row_number}_SEALED_SOURCE_ENVELOPE_MISSING")
            continue
        try:
            actual_source_sha = _chapter7_canonical_sha(source_candidate)
        except (TypeError, ValueError):
            actual_source_sha = None
        if not _chapter7_valid_sha(source_sha) or actual_source_sha != str(source_sha).lower():
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append(f"CH6_ROW_{row_number}_SEALED_SOURCE_ENVELOPE_HASH_MISMATCH")
            continue
        identity_key, identity_errors = _chapter7_identity_tuple(source_candidate)
        upstream = row.get("upstream_candidate_identity_binding")
        branch = row.get("candidate_branch")
        audit_sha = row.get("audit_sha256")
        branch_sha = branch.get("branch_identity_sha256") if isinstance(branch, Mapping) else None
        if not identity_key or row.get("candidate_id") != source_candidate.get("candidate_id"):
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append({"row": row_number, "errors": identity_errors or ["CH6_ROW_SOURCE_ENVELOPE_METADATA_MISMATCH"]})
            continue
        if not isinstance(upstream, Mapping) or upstream.get("valid") is not True or upstream.get("identity_sha256") != identity_key[1]:
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append(f"CH6_ROW_{row_number}_UPSTREAM_IDENTITY_NOT_VALID_FOR_SEALED_ENVELOPE")
            continue
        if not _chapter7_valid_sha(audit_sha) or not _chapter7_valid_sha(branch_sha):
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append(f"CH6_ROW_{row_number}_AUDIT_OR_BRANCH_DIGEST_INVALID")
            continue
        if row.get("final_lock_permitted") is not False:
            summary["rows_rejected"] += 1
            summary["rejection_reasons"].append(f"CH6_ROW_{row_number}_UNEXPECTED_FINAL_LOCK_PERMISSION")
            continue
        body = {
            "schema": "CH7_APPLICABLE_CH6_EVIDENCE_RECEIPT_V1",
            "candidate_id": source_candidate.get("candidate_id"),
            "ch3_ch4_ch5_candidate_identity_sha256": identity_key[1],
            "chapter5_immutable_identity_sha256": identity_key[0],
            "ch6_engine": ch6_result.get("engine"), "ch6_candidate_status": row.get("status"),
            "ch6_candidate_audit_sha256": audit_sha, "ch6_candidate_branch_identity_sha256": branch_sha,
            "ch6_upstream_identity_valid": True, "ch6_upstream_identity_sha256": upstream.get("identity_sha256"),
            "ch6_aggregate_determinism_sha256": declared_aggregate_sha,
            "ch6_upstream_candidate_evidence_envelope": deepcopy(dict(source_candidate)),
            "ch6_upstream_candidate_evidence_envelope_sha256": source_sha,
            "ch6_candidate_final_lock_permitted": False,
            "provider_authentication": "NOT_PERFORMED", "receipt_authority": "CONTENT_BOUND_CH6_EVIDENCE_NOT_SIGNATURE",
        }
        receipt = dict(body)
        receipt["receipt_sha256"] = _chapter7_canonical_sha(body)
        receipts.setdefault(identity_key, []).append(receipt)
        summary["receipts_built"] += 1
    summary["unique_identity_keys"] = len(receipts)
    summary["ambiguous_identity_keys"] = sum(1 for entries in receipts.values() if len(entries) > 1)
    return receipts, summary

def _chapter7_bind_candidates(candidates: Any, ch6_result: Any, ch6_inputs: Any) -> Tuple[List[Any], Dict[str, Any]]:
    """Attach CH6 evidence by the exact immutable identity tuple; never by ID alone."""
    if isinstance(candidates, Mapping):
        raw = [candidates]
    elif isinstance(candidates, (list, tuple)):
        raw = list(candidates)
    elif candidates is None:
        raw = []
    else:
        raw = [candidates]
    receipt_index, receipt_summary = _chapter7_build_ch6_receipts(ch6_result, ch6_inputs)
    bound: List[Any] = []
    counts = {"BOUND": 0, "UNBOUND": 0, "AMBIGUOUS": 0, "INVALID_IDENTITY": 0, "MALFORMED": 0}
    details = []
    for input_index, candidate in enumerate(raw):
        if not isinstance(candidate, Mapping):
            counts["MALFORMED"] += 1
            bound.append(candidate)
            details.append({"input_index": input_index, "status": "MALFORMED", "reason": "CANDIDATE_NOT_A_MAPPING"})
            continue
        item = deepcopy(dict(candidate))
        # Caller-supplied CH6 receipts/binding state are untrusted and removed.
        item.pop("chapter6_evidence_receipt", None)
        item.pop("chapter6_identity_binding", None)
        item.pop("chapter7_binding_status", None)
        item.pop("chapter7_runtime_binding_status", None)
        item.pop("chapter7_runtime_binding_errors", None)
        if isinstance(item.get("pattern"), Mapping):
            item["pattern"] = deepcopy(dict(item["pattern"]))
            item["pattern"].pop("chapter6_evidence_receipt", None)
        key, errors = _chapter7_identity_tuple(item)
        if key is None:
            _csea_env=item.get("csea_candidate_evidence_envelope")
            _csea_sha=item.get("csea_candidate_evidence_envelope_sha256")
            if (isinstance(_csea_env,Mapping) and _chapter7_valid_sha(_csea_sha)
                    and _chapter7_canonical_sha(_csea_env)==_csea_sha):
                counts["UNBOUND"] += 1
                item["chapter7_runtime_binding_status"] = "UNBOUND_VALID_CSEA_ENVELOPE_NO_EXACT_CH3_CH5_PARENT"
                item["chapter7_runtime_binding_errors"] = errors
                details.append({"input_index": input_index, "candidate_id": item.get("candidate_id"),
                                "status": "UNBOUND", "reason": "VALID_CSEA_ENVELOPE_WITHOUT_EXACT_CH3_CH4_CH5_IDENTITY",
                                "csea_candidate_evidence_envelope_sha256": _csea_sha})
            else:
                counts["INVALID_IDENTITY"] += 1
                item["chapter7_runtime_binding_status"] = "INVALID_OR_INCOMPLETE_IDENTITY"
                item["chapter7_runtime_binding_errors"] = errors
                details.append({"input_index": input_index, "candidate_id": item.get("candidate_id"),
                                "status": "INVALID_IDENTITY", "errors": errors})
            bound.append(item)
            continue
        matches = receipt_index.get(key, [])
        if len(matches) == 1:
            item["chapter6_evidence_receipt"] = deepcopy(matches[0])
            item["chapter7_runtime_binding_status"] = "BOUND_EXACT_CH3_CH5_AND_CH6"
            counts["BOUND"] += 1
            details.append({"input_index": input_index, "candidate_id": item.get("candidate_id"), "status": "BOUND",
                            "match_key": list(key), "receipt_sha256": matches[0].get("receipt_sha256")})
        elif len(matches) > 1:
            item["chapter7_runtime_binding_status"] = "AMBIGUOUS_EXACT_CH6_EVIDENCE"
            counts["AMBIGUOUS"] += 1
            details.append({"input_index": input_index, "candidate_id": item.get("candidate_id"), "status": "AMBIGUOUS",
                            "match_key": list(key), "matching_receipt_count": len(matches),
                            "selection": "NONE"})
        else:
            item["chapter7_runtime_binding_status"] = "UNBOUND_NO_EXACT_CH6_EVIDENCE"
            counts["UNBOUND"] += 1
            details.append({"input_index": input_index, "candidate_id": item.get("candidate_id"), "status": "UNBOUND",
                            "match_key": list(key), "reason": "NO_CH6_RECEIPT_FOR_EXACT_IDENTITY_TUPLE"})
        bound.append(item)
    return bound, {
        "candidate_count": len(raw), "candidate_binding_counts": counts,
        "candidate_bindings": details, "ch6_receipt_index": receipt_summary,
        "matching_policy": ["chapter5_immutable_identity_sha256", "ch3_ch4_ch5_candidate_identity_sha256"],
        "candidate_id_role": "ASSERTION_ONLY_NOT_A_LOOKUP_KEY",
        "array_index_role": "AUDIT_ONLY_NOT_A_LOOKUP_KEY",
        "candidate_id_only_binding_permitted": False,
        "ambiguous_match_policy": "RETAIN_UNBOUND; NO_SELECTION; NO_DEDUPE",
        "authority": "NON_CERTIFYING_CONTENT_BINDING_ONLY",
    }

def _chapter8_time_key(value: Any) -> Optional[str]:
    try:
        stamp = pd.Timestamp(value)
        if stamp.tzinfo is None:
            return None
        return stamp.tz_convert("UTC").isoformat()
    except Exception:
        return None


def _chapter8_number_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return False
    try:
        return math.isfinite(float(left)) and math.isfinite(float(right)) and float(left) == float(right)
    except Exception:
        return False


def _chapter8_validate_tree_lineage(candidate: Mapping[str, Any], upstream: Mapping[str, Any],
                                    immutable_cutoff: Any = None) -> Dict[str, Any]:
    """Check CH8's actual OHLC/pivot tree against the exact CH5/CH6 source path.

    This is a content-lineage check only. It does not authenticate a data provider
    or promote the CH8 diagnostic result to certification.
    """
    missing: List[str] = []
    errors: List[str] = []
    tree = candidate.get("chapter8_structure") if isinstance(candidate, Mapping) else None
    if not isinstance(tree, Mapping):
        missing.append("CH8_SOURCE_STRUCTURE_TREE_MISSING")
        return {"status": "UNTESTABLE", "missing": missing, "errors": errors}

    key, key_errors = _chapter7_identity_tuple(upstream)
    if key is None:
        errors.extend(["UPSTREAM_IDENTITY_INVALID:" + str(x) for x in key_errors])
    candidate_key, candidate_key_errors = _chapter7_identity_tuple(candidate)
    if candidate_key is None:
        errors.extend(["CH8_INPUT_IDENTITY_INVALID:" + str(x) for x in candidate_key_errors])
    elif key is not None and candidate_key != key:
        errors.append("CH8_INPUT_EXACT_UPSTREAM_IDENTITY_MISMATCH")

    candidate_id = upstream.get("candidate_id")
    if candidate.get("candidate_id") != candidate_id or tree.get("candidate_id") != candidate_id:
        errors.append("CH8_TREE_CANDIDATE_METADATA_MISMATCH")

    identity = upstream.get("ch3_ch4_ch5_candidate_identity")
    ch3 = identity.get("ch3") if isinstance(identity, Mapping) else {}
    cutoff = ch3.get("as_of") if isinstance(ch3, Mapping) else None
    if not cutoff:
        missing.append("CH3_IMMUTABLE_CUTOFF_MISSING")
    elif _chapter8_time_key(tree.get("cutoff")) != _chapter8_time_key(cutoff):
        errors.append("CH8_TREE_CUTOFF_DOES_NOT_MATCH_CH3_IMMUTABLE_CUTOFF")
    if immutable_cutoff and cutoff and _chapter8_time_key(immutable_cutoff) != _chapter8_time_key(cutoff):
        errors.append("CH8_CUTOFF_DOES_NOT_MATCH_FULLSTACK_ANALYSIS_CUTOFF")

    specialist = upstream.get("chapter5_specialist_evidence")
    immutable = specialist.get("immutable_identity") if isinstance(specialist, Mapping) else None
    if not isinstance(immutable, Mapping):
        missing.append("CH5_IMMUTABLE_IDENTITY_ENVELOPE_MISSING")
    else:
        actual_immutable_sha = _chapter7_canonical_sha(immutable)
        if actual_immutable_sha != upstream.get("chapter5_immutable_identity_sha256"):
            errors.append("CH5_IMMUTABLE_IDENTITY_HASH_MISMATCH")
        source_pivots = immutable.get("pivot_ledger")
        if not isinstance(source_pivots, list) or not source_pivots:
            missing.append("CH5_SOURCE_PIVOT_LEDGER_MISSING")
        else:
            pivot_index = {str(p.get("pivot_id")): p for p in source_pivots
                           if isinstance(p, Mapping) and p.get("pivot_id") is not None}
            tree_pivots = tree.get("pivots")
            if not isinstance(tree_pivots, list) or not tree_pivots:
                missing.append("CH8_TREE_PIVOTS_MISSING")
            else:
                for number, pivot in enumerate(tree_pivots):
                    if not isinstance(pivot, Mapping):
                        errors.append(f"CH8_TREE_PIVOT_{number}_NOT_A_MAPPING")
                        continue
                    pid = str(pivot.get("pivot_id") or "")
                    source = pivot_index.get(pid)
                    if source is None:
                        errors.append(f"CH8_PIVOT_NOT_FOUND_IN_EXACT_CH5_LEDGER:{pid or number}")
                        continue
                    source_kind = source.get("kind", source.get("pivot_type"))
                    tree_kind = pivot.get("kind", pivot.get("pivot_type"))
                    source_stamp = source.get("timestamp", source.get("timestamp_utc"))
                    tree_stamp = pivot.get("timestamp", pivot.get("timestamp_utc"))
                    source_index = source.get("bar_index", source.get("index"))
                    tree_index = pivot.get("bar_index", pivot.get("index"))
                    if source_index != tree_index:
                        errors.append(f"CH8_PIVOT_BAR_INDEX_MISMATCH:{pid}")
                    if source_kind != tree_kind:
                        errors.append(f"CH8_PIVOT_TYPE_MISMATCH:{pid}")
                    if not _chapter8_number_equal(source.get("price"), pivot.get("price")):
                        errors.append(f"CH8_PIVOT_PRICE_MISMATCH:{pid}")
                    if _chapter8_time_key(source_stamp) != _chapter8_time_key(tree_stamp):
                        errors.append(f"CH8_PIVOT_TIMESTAMP_MISMATCH:{pid}")

    post = upstream.get("post_pattern") if isinstance(upstream.get("post_pattern"), Mapping) else {}
    observed_bars = post.get("observed_ohlc_path")
    binding = post.get("observed_path_binding")
    if not isinstance(observed_bars, list) or not observed_bars:
        missing.append("CH6_OBSERVED_OHLC_PATH_MISSING")
    elif not isinstance(binding, Mapping):
        missing.append("CH6_OBSERVED_OHLC_BINDING_MISSING")
    else:
        if binding.get("candidate_id") != candidate_id:
            errors.append("CH6_OBSERVED_OHLC_BINDING_CANDIDATE_MISMATCH")
        if str(binding.get("timeframe") or "").upper() != str(upstream.get("timeframe") or "").upper():
            errors.append("CH6_OBSERVED_OHLC_BINDING_TIMEFRAME_MISMATCH")
        source_by_index: Dict[int, List[Mapping[str, Any]]] = {}
        for source_bar in observed_bars:
            if not isinstance(source_bar, Mapping):
                continue
            idx = source_bar.get("bar_index", source_bar.get("index"))
            if isinstance(idx, int) and not isinstance(idx, bool):
                source_by_index.setdefault(idx, []).append(source_bar)
        tree_bars = tree.get("ohlc_bars")
        if not isinstance(tree_bars, list) or not tree_bars:
            missing.append("CH8_TREE_OHLC_BARS_MISSING")
        else:
            for number, bar in enumerate(tree_bars):
                if not isinstance(bar, Mapping):
                    errors.append(f"CH8_TREE_BAR_{number}_NOT_A_MAPPING")
                    continue
                idx = bar.get("bar_index", bar.get("index"))
                matches = source_by_index.get(idx, []) if isinstance(idx, int) and not isinstance(idx, bool) else []
                if len(matches) != 1:
                    errors.append(f"CH8_BAR_NOT_UNIQUELY_FOUND_IN_CH6_OHLC_PATH:{idx}")
                    continue
                source = matches[0]
                source_stamp = source.get("timestamp", source.get("timestamp_utc"))
                tree_stamp = bar.get("timestamp", bar.get("timestamp_utc"))
                if _chapter8_time_key(source_stamp) != _chapter8_time_key(tree_stamp):
                    errors.append(f"CH8_BAR_TIMESTAMP_MISMATCH:{idx}")
                for field in ("open", "high", "low", "close"):
                    source_value = source.get(field, source.get(field.title()))
                    tree_value = bar.get(field, bar.get(field.title()))
                    if not _chapter8_number_equal(source_value, tree_value):
                        errors.append(f"CH8_BAR_{field.upper()}_MISMATCH:{idx}")

    status = "FAILED_VALIDATION" if errors else "UNTESTABLE" if missing else "CONTENT_BOUND"
    return {"status": status, "missing": sorted(set(missing)), "errors": sorted(set(errors)),
            "candidate_identity_sha256": (key[1] if key else None),
            "chapter5_immutable_identity_sha256": (key[0] if key else None),
            "chapter8_structure_sha256": _chapter7_canonical_sha256_safe(tree),
            "timeframe": upstream.get("timeframe"), "immutable_cutoff": cutoff}


def _chapter7_canonical_sha256_safe(value: Any) -> Optional[str]:
    try:
        return _chapter7_canonical_sha(value)
    except Exception:
        return None


def _chapter8_exact_evidence_binding(candidate: Mapping[str, Any], upstream: Mapping[str, Any],
                                     ch6_receipt: Any, ch7_input: Any, ch7_result: Any,
                                     analysis_cutoff: Any = None) -> Dict[str, Any]:
    key, identity_errors = _chapter7_identity_tuple(upstream)
    candidate_key, candidate_errors = _chapter7_identity_tuple(candidate)
    missing: List[str] = []
    errors: List[str] = []
    if key is None:
        errors.extend(["UPSTREAM_IDENTITY_INVALID:" + x for x in identity_errors])
    if candidate_key is None:
        errors.extend(["CH8_CANDIDATE_IDENTITY_INVALID:" + x for x in candidate_errors])
    elif key is not None and candidate_key != key:
        errors.append("CH8_CANDIDATE_NOT_BOUND_TO_EXACT_UPSTREAM_IDENTITY")

    if not isinstance(ch6_receipt, Mapping):
        missing.append("EXACT_CH6_RECEIPT_MISSING_OR_AMBIGUOUS")
        ch6_receipt_sha = None
    else:
        receipt_body = {k: v for k, v in ch6_receipt.items() if k != "receipt_sha256"}
        ch6_receipt_sha = _chapter7_canonical_sha256_safe(receipt_body)
        if ch6_receipt.get("receipt_sha256") != ch6_receipt_sha:
            errors.append("CH6_RECEIPT_CONTENT_HASH_MISMATCH")
        if key is not None and (ch6_receipt.get("ch3_ch4_ch5_candidate_identity_sha256") != key[1]
                                or ch6_receipt.get("chapter5_immutable_identity_sha256") != key[0]):
            errors.append("CH6_RECEIPT_EXACT_IDENTITY_MISMATCH")
        embedded = ch6_receipt.get("ch6_upstream_candidate_evidence_envelope")
        embedded_sha = ch6_receipt.get("ch6_upstream_candidate_evidence_envelope_sha256")
        if not isinstance(embedded, Mapping):
            missing.append("CH6_RECEIPT_UPSTREAM_ENVELOPE_MISSING")
        elif _chapter7_canonical_sha256_safe(embedded) != embedded_sha or embedded_sha != _chapter7_canonical_sha256_safe(upstream):
            errors.append("CH6_RECEIPT_UPSTREAM_ENVELOPE_HASH_OR_IDENTITY_MISMATCH")

    ch7_proof_sha = None
    ch7_input_sha = None
    ch7_result_sha = None
    if not isinstance(ch7_input, Mapping) or not isinstance(ch7_result, Mapping):
        missing.append("EXACT_CH7_INPUT_OR_RESULT_MISSING_OR_AMBIGUOUS")
    else:
        ch7_input_sha = _chapter7_canonical_sha256_safe(ch7_input)
        ch7_result_sha = _chapter7_canonical_sha256_safe(ch7_result)
        if _chapter7_identity_tuple(ch7_input)[0] != key:
            errors.append("CH7_INPUT_EXACT_IDENTITY_MISMATCH")
        proof = ch7_input.get("verified_structure_tree")
        if proof is None and isinstance(ch7_input.get("pattern"), Mapping):
            proof = ch7_input["pattern"].get("verified_structure_tree")
        if not isinstance(proof, Mapping):
            missing.append("CH7_VERIFIED_STRUCTURE_PROOF_TREE_MISSING")
        else:
            ch7_proof_sha = _chapter7_canonical_sha256_safe(proof)
            complexity = ch7_result.get("complexity_derivation") if isinstance(ch7_result.get("complexity_derivation"), Mapping) else {}
            if complexity.get("proof_tree_sha256") != ch7_proof_sha:
                errors.append("CH7_COMPLEXITY_PROOF_TREE_HASH_MISMATCH")
            if proof.get("root_identity_sha256") != (key[1] if key else None):
                errors.append("CH7_PROOF_TREE_ROOT_IDENTITY_MISMATCH")
        identity_binding = ch7_result.get("candidate_identity_binding")
        if not isinstance(identity_binding, Mapping) or identity_binding.get("valid") is not True or identity_binding.get("identity_sha256") != (key[1] if key else None):
            errors.append("CH7_RESULT_IDENTITY_BINDING_NOT_VALID_FOR_CH8_INPUT")

    if not isinstance(candidate.get("chapter8_structure"), Mapping):
        missing.append("CH8_SOURCE_STRUCTURE_TREE_MISSING")
        tree_lineage = {"status": "UNTESTABLE", "missing": ["CH8_SOURCE_STRUCTURE_TREE_MISSING"], "errors": []}
    else:
        tree_lineage = _chapter8_validate_tree_lineage(candidate, upstream, analysis_cutoff)
        missing.extend(tree_lineage.get("missing") or [])
        errors.extend(tree_lineage.get("errors") or [])

    observed_path_source_sha = None
    observed_path_sha = None
    post = upstream.get("post_pattern") if isinstance(upstream.get("post_pattern"), Mapping) else {}
    observed_binding = post.get("observed_path_binding") if isinstance(post.get("observed_path_binding"), Mapping) else {}
    observed_path_source_sha = observed_binding.get("declared_source_file_sha256")
    observed_path_sha = observed_binding.get("observed_path_sha256")
    if not _chapter7_valid_sha(observed_path_source_sha):
        missing.append("CH6_OBSERVED_PATH_SOURCE_FILE_SHA256_MISSING")
    if not _chapter7_valid_sha(observed_path_sha):
        missing.append("CH6_OBSERVED_PATH_CONTENT_SHA256_MISSING")
    status = "FAILED_VALIDATION" if errors else "UNTESTABLE" if missing else "CONTENT_BOUND"
    return {
        "schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0", "status": status,
        "candidate_identity_sha256": key[1] if key else None,
        "chapter5_immutable_identity_sha256": key[0] if key else None,
        "upstream_candidate_evidence_envelope_sha256": _chapter7_canonical_sha256_safe(upstream),
        "ch6_receipt_sha256": ch6_receipt.get("receipt_sha256") if isinstance(ch6_receipt, Mapping) else None,
        "ch7_input_record_sha256": ch7_input_sha,
        "ch7_candidate_result_sha256": ch7_result_sha,
        "ch7_proof_tree_sha256": ch7_proof_sha,
        "ohlc_source_file_sha256": observed_path_source_sha,
        "observed_ohlc_path_sha256": observed_path_sha,
        "tree_lineage": tree_lineage,
        "missing": sorted(set(missing)), "errors": sorted(set(errors)),
        "provider_authentication": "NOT_VERIFIED_BY_CONTENT_BINDING_BRIDGE",
        "final_lock_permitted": False, "certification_authority": "NONE",
    }


def _chapter8_build_candidate_inputs(explicit_inputs: Mapping[str, Any], upstream_candidates: Any,
                                    ch6_result: Any, ch7_result: Any,
                                    analysis_cutoff: Any = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Restore CH8's per-candidate inputs from CH6 envelopes and exact CH7 evidence.

    Explicit CH8 records remain in their original order. Upstream CH6 candidates
    not represented by one exact explicit identity are appended as separate rows.
    There is no candidate-name, candidate-ID-only, or array-position join.
    """
    out = {k: (list(v) if isinstance(v, list) else deepcopy(v)) for k, v in (explicit_inputs or {}).items()}
    candidates = list(out.get("candidates", []))
    source_fields = list(out.get("source_fields", []))
    source_indices = list(out.get("source_item_indices", []))
    collection_sources = list(out.get("collection_sources", []))

    explicit_keys: Dict[Tuple[str, str], List[int]] = {}
    for i, item in enumerate(candidates):
        if isinstance(item, Mapping):
            key, _ = _chapter7_identity_tuple(item)
            if key is not None:
                explicit_keys.setdefault(key, []).append(i)

    upstream_rows = [x for x in (upstream_candidates or []) if isinstance(x, Mapping)] if isinstance(upstream_candidates, (list, tuple)) else []
    upstream_by_key: Dict[Tuple[str, str], List[Mapping[str, Any]]] = {}
    for upstream in upstream_rows:
        key, _ = _chapter7_identity_tuple(upstream)
        if key is not None:
            upstream_by_key.setdefault(key, []).append(upstream)

    receipt_index, receipt_summary = _chapter7_build_ch6_receipts(ch6_result, upstream_rows)
    ch7_rows = ch7_result.get("candidates", []) if isinstance(ch7_result, Mapping) else []
    if not isinstance(ch7_rows, list):
        ch7_rows = []

    bridge_rows = []
    represented_upstream_keys = set()
    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, Mapping):
            bridge_rows.append({"input_index": index, "status": "MALFORMED", "missing": ["CH8_CANDIDATE_NOT_A_MAPPING"], "errors": []})
            continue
        item = deepcopy(dict(candidate))
        original_sha = _chapter7_canonical_sha256_safe(item)
        key, key_errors = _chapter7_identity_tuple(item)
        if key is None:
            item["chapter8_evidence_binding"] = {"schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0",
                "status": "UNBOUND", "missing": ["EXACT_CH3_CH5_IDENTITY_MISSING"],
                "errors": list(key_errors), "candidate_id_role": "ASSERTION_ONLY_NOT_A_LOOKUP_KEY"}
            item["chapter8_original_ingress_sha256"] = original_sha
            candidates[index] = item
            bridge_rows.append({"input_index": index, "status": "UNBOUND", "missing": ["EXACT_CH3_CH5_IDENTITY_MISSING"], "errors": list(key_errors)})
            continue
        upstream_matches = upstream_by_key.get(key, [])
        if len(upstream_matches) != 1:
            state = "AMBIGUOUS" if len(upstream_matches) > 1 else "UNBOUND"
            item["chapter8_evidence_binding"] = {"schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0",
                "status": state, "missing": ["EXACT_CH6_UPSTREAM_CANDIDATE_NOT_UNIQUE"],
                "errors": [], "match_key": list(key), "match_count": len(upstream_matches)}
            item["chapter8_original_ingress_sha256"] = original_sha
            candidates[index] = item
            bridge_rows.append({"input_index": index, "status": state, "missing": ["EXACT_CH6_UPSTREAM_CANDIDATE_NOT_UNIQUE"], "errors": []})
            continue
        upstream = upstream_matches[0]
        represented_upstream_keys.add(key)
        if item.get("candidate_id") != upstream.get("candidate_id"):
            item["chapter8_evidence_binding"] = {"schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0",
                "status": "FAILED_VALIDATION", "missing": [], "errors": ["CH8_CANDIDATE_ID_ASSERTION_MISMATCH"],
                "match_key": list(key)}
            item["chapter8_original_ingress_sha256"] = original_sha
            candidates[index] = item
            bridge_rows.append({"input_index": index, "status": "FAILED_VALIDATION", "missing": [], "errors": ["CH8_CANDIDATE_ID_ASSERTION_MISMATCH"]})
            continue
        # The source candidate remains the authority for its structural tree. If
        # the exact CH8 input is a projection, copy the tree only from the unique
        # upstream envelope with the same immutable identity.
        if "chapter8_structure" not in item and isinstance(upstream.get("chapter8_structure"), Mapping):
            item["chapter8_structure"] = deepcopy(upstream["chapter8_structure"])
        receipt_rows = receipt_index.get(key, [])
        receipt = receipt_rows[0] if len(receipt_rows) == 1 else None
        ch7_matches = []
        for row in ch7_rows:
            if not isinstance(row, Mapping):
                continue
            input_row = row.get("input_record")
            if isinstance(input_row, Mapping) and _chapter7_canonical_sha(input_row) == row.get("input_record_sha256") and _chapter7_identity_tuple(input_row)[0] == key:
                ch7_matches.append((input_row, row))
        ch7_input, ch7_row = ch7_matches[0] if len(ch7_matches) == 1 else (None, None)
        binding = _chapter8_exact_evidence_binding(item, upstream, receipt, ch7_input, ch7_row, analysis_cutoff)
        item["chapter8_evidence_binding"] = binding
        item["chapter8_original_ingress_sha256"] = original_sha
        # Preserve full upstream inputs by immutable hashes rather than a lookup
        # hint. CH8 diagnostics can consume the source tree; downstream CH9 can
        # independently revalidate this sealed context.
        item["chapter8_evidence_input"] = {
            "schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0",
            "candidate_identity": deepcopy(upstream.get("ch3_ch4_ch5_candidate_identity")),
            "candidate_identity_sha256": key[1],
            "chapter5_immutable_identity_sha256": key[0],
            "upstream_candidate_evidence_envelope": deepcopy(dict(upstream)),
            "upstream_candidate_evidence_envelope_sha256": _chapter7_canonical_sha(upstream),
            "ch6_receipt": deepcopy(receipt),
            "ch7_input_record": deepcopy(ch7_input),
            "ch7_candidate_result": deepcopy(ch7_row),
            "binding": deepcopy(binding),
        }
        candidates[index] = item
        bridge_rows.append({"input_index": index, "status": binding.get("status"),
                            "missing": list(binding.get("missing") or []), "errors": list(binding.get("errors") or []),
                            "candidate_identity_sha256": key[1]})

    # Generate a CH8 row from every upstream candidate not represented by a
    # unique exact identity. This includes CSEA alternatives without a CH3-CH5
    # parent: retain them as UNBOUND evidence rows rather than dropping them.
    represented = set()
    for key, explicit_indices in explicit_keys.items():
        if len(explicit_indices) == 1 and len(upstream_by_key.get(key, [])) == 1:
            represented.add(key)
    for upstream in upstream_rows:
        key, key_errors = _chapter7_identity_tuple(upstream)
        if key is not None and key in represented:
            continue
        item = deepcopy(dict(upstream))
        original_sha = _chapter7_canonical_sha256_safe(item)
        receipt_rows = receipt_index.get(key, [])
        receipt = receipt_rows[0] if len(receipt_rows) == 1 else None
        ch7_matches = []
        for row in ch7_rows:
            if not isinstance(row, Mapping):
                continue
            input_row = row.get("input_record")
            if isinstance(input_row, Mapping) and _chapter7_canonical_sha(input_row) == row.get("input_record_sha256") and _chapter7_identity_tuple(input_row)[0] == key:
                ch7_matches.append((input_row, row))
        ch7_input, ch7_row = ch7_matches[0] if len(ch7_matches) == 1 else (None, None)
        if key is None:
            binding = {"schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0", "status": "UNBOUND",
                       "missing": ["EXACT_CH3_CH5_PARENT_IDENTITY_MISSING"],
                       "errors": list(key_errors), "candidate_id_role": "ASSERTION_ONLY_NOT_A_LOOKUP_KEY"}
            evidence_input = {"schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0",
                              "upstream_candidate_evidence_envelope": deepcopy(dict(upstream)),
                              "upstream_candidate_evidence_envelope_sha256": _chapter7_canonical_sha256_safe(upstream),
                              "binding": deepcopy(binding)}
        else:
            binding = _chapter8_exact_evidence_binding(item, upstream, receipt, ch7_input, ch7_row, analysis_cutoff)
            evidence_input = {
                "schema": "CH8_FULLSTACK_EVIDENCE_INPUT_1_0",
                "candidate_identity": deepcopy(upstream.get("ch3_ch4_ch5_candidate_identity")),
                "candidate_identity_sha256": key[1],
                "chapter5_immutable_identity_sha256": key[0],
                "upstream_candidate_evidence_envelope": deepcopy(dict(upstream)),
                "upstream_candidate_evidence_envelope_sha256": _chapter7_canonical_sha(upstream),
                "ch6_receipt": deepcopy(receipt),
                "ch7_input_record": deepcopy(ch7_input),
                "ch7_candidate_result": deepcopy(ch7_row),
                "binding": deepcopy(binding),
            }
        item["chapter8_evidence_binding"] = binding
        item["chapter8_original_ingress_sha256"] = original_sha
        item["chapter8_evidence_input"] = evidence_input
        candidates.append(item)
        source_fields.append("CH6_UPSTREAM_EVIDENCE_ENVELOPE")
        source_indices.append(len(source_indices))
        bridge_rows.append({"input_index": len(candidates)-1, "status": binding.get("status"),
                            "missing": list(binding.get("missing") or []), "errors": list(binding.get("errors") or []),
                            "candidate_identity_sha256": key[1] if key else None,
                            "source": "CH6_UPSTREAM_EVIDENCE_ENVELOPE"})

    if len(candidates) > len(out.get("candidates", [])):
        collection_sources.append({"source_field": "CH6_UPSTREAM_EVIDENCE_ENVELOPE",
            "container_type": "DERIVED_FROM_EXACT_CH6_CANDIDATE_ROWS",
            "input_count": len(candidates) - len(out.get("candidates", [])),
            "input_start_index": len(out.get("candidates", [])),
            "input_end_index_exclusive": len(candidates), "explicitly_present": False})
    out.update({"candidates": candidates, "source_fields": source_fields,
                "source_item_indices": source_indices, "collection_sources": collection_sources})
    summary = {
        "schema": "CH8_FULLSTACK_EVIDENCE_INPUT_BRIDGE_1_0",
        "input_record_count": len(candidates),
        "missing": (["CH8_FULLSTACK_EVIDENCE_INPUTS_NOT_BUILT", "EXACT_CH6_UPSTREAM_CANDIDATE_ENVELOPES_NOT_AVAILABLE"] if not candidates else []),
        "explicit_input_record_count": len(explicit_inputs.get("candidates", []) if isinstance(explicit_inputs, Mapping) else []),
        "derived_upstream_record_count": len(candidates) - len(explicit_inputs.get("candidates", []) if isinstance(explicit_inputs, Mapping) else []),
        "ch6_receipt_index": receipt_summary,
        "binding_status_counts": {state: sum(1 for row in bridge_rows if row.get("status") == state)
                                  for state in ("CONTENT_BOUND", "UNTESTABLE", "FAILED_VALIDATION", "UNBOUND", "AMBIGUOUS", "MALFORMED")},
        "candidate_bindings": bridge_rows,
        "matching_policy": ["chapter5_immutable_identity_sha256", "ch3_ch4_ch5_candidate_identity_sha256"],
        "candidate_id_role": "ASSERTION_ONLY_NOT_A_LOOKUP_KEY",
        "array_index_role": "AUDIT_ONLY_NOT_A_LOOKUP_KEY",
        "provider_authentication": "NOT_PERFORMED_BY_THIS_CONTENT_BINDING_BRIDGE",
        "final_lock_permitted": False, "certification_authority": "NONE",
    }
    return out, summary


def _chapter8_build_output_identity_index(ch8_module: Any, input_candidates: Any,
                                          ch8_result: Any) -> Dict[Tuple[str, str], List[Tuple[Mapping[str, Any], Mapping[str, Any]]]]:
    """Index CH8 input/output rows by immutable identity + evaluator record hash."""
    raw_inputs = list(input_candidates) if isinstance(input_candidates, (list, tuple)) else []
    output_rows = ch8_result.get("candidates", []) if isinstance(ch8_result, Mapping) else []
    if not isinstance(output_rows, list):
        output_rows = []
    index: Dict[Tuple[str, str], List[Tuple[Mapping[str, Any], Mapping[str, Any]]]] = {}
    for item in raw_inputs:
        if not isinstance(item, Mapping):
            continue
        key, _ = _chapter7_identity_tuple(item)
        if key is None:
            continue
        try:
            metadata = ch8_module._record_context(item)
            input_sha = metadata.get("record_hash")
        except Exception:
            input_sha = None
        if not _chapter7_valid_sha(input_sha):
            continue
        exact_rows = [row for row in output_rows if isinstance(row, Mapping)
                      and row.get("record_hash") == input_sha
                      and row.get("input_record_sha256") == input_sha]
        if len(exact_rows) == 1:
            index.setdefault(key, []).append((item, exact_rows[0]))
        elif len(exact_rows) > 1:
            # Preserve ambiguity as multiple rows; downstream requires exactly one.
            index.setdefault(key, []).extend((item, row) for row in exact_rows)
    return index


def _chapter8_apply_validated_binding_to_results(ch8_module: Any, input_candidates: Any,
                                                  ch8_result: Any) -> Dict[str, Any]:
    """Echo the runtime-recomputed CH8 bridge status onto output rows by exact record hash."""
    out = dict(ch8_result) if isinstance(ch8_result, Mapping) else {
        "status": "FAILED_VALIDATION", "candidates": [], "hard_blockers": ["CH8_RESULT_NOT_A_MAPPING"]}
    inputs = list(input_candidates) if isinstance(input_candidates, (list, tuple)) else []
    by_record_hash: Dict[str, List[Mapping[str, Any]]] = {}
    for candidate in inputs:
        if not isinstance(candidate, Mapping):
            continue
        try:
            digest = ch8_module._record_context(candidate).get("record_hash")
        except Exception:
            digest = None
        if _chapter7_valid_sha(digest):
            by_record_hash.setdefault(str(digest).lower(), []).append(candidate)
    rows = out.get("candidates")
    if not isinstance(rows, list):
        rows = []
    updated = []
    for row in rows:
        if not isinstance(row, Mapping):
            updated.append(row)
            continue
        item = dict(row)
        digest = item.get("input_record_sha256") or item.get("record_hash")
        matches = by_record_hash.get(str(digest).lower(), []) if _chapter7_valid_sha(digest) else []
        if len(matches) != 1:
            state = "AMBIGUOUS" if len(matches) > 1 else "UNBOUND"
            item["evidence_bridge_status"] = state
            item["evidence_bridge_input_sha256"] = digest if _chapter7_valid_sha(digest) else None
            blockers = list(item.get("authorization_blockers") or [])
            blockers.append("CH8_OUTPUT_HAS_NO_UNIQUE_HASH_BOUND_INPUT_RECORD")
            item["authorization_blockers"] = sorted(set(str(x) for x in blockers))
            item["authorization_status"] = "BLOCKED_AMBIGUOUS_OR_MISSING_INPUT_BINDING"
            item["final_lock_permitted"] = False
            updated.append(item)
            continue
        binding = matches[0].get("chapter8_evidence_binding")
        binding = binding if isinstance(binding, Mapping) else {}
        state = str(binding.get("status") or "UNBOUND").upper()
        item["evidence_bridge_status"] = state
        item["evidence_bridge_input_sha256"] = digest
        item["evidence_bridge_binding_sha256"] = _chapter7_canonical_sha256_safe(binding)
        blockers = list(item.get("authorization_blockers") or [])
        blockers.append("CH8_HAS_NO_FINAL_LOCK_GRANT_AUTHORITY")
        if state != "CONTENT_BOUND":
            blockers.append("CH8_UPSTREAM_EVIDENCE_INPUTS_NOT_CONTENT_BOUND")
            blockers.extend(str(x) for x in (binding.get("missing") or []))
            blockers.extend(str(x) for x in (binding.get("errors") or []))
            auth_status = "BLOCKED_UPSTREAM_EVIDENCE_VALIDATION_FAILED" if state == "FAILED_VALIDATION" else "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE"
        else:
            auth_status = "BLOCKED_NO_CH8_FINAL_LOCK_GRANT_AUTHORITY"
        item["authorization_blockers"] = sorted(set(blockers))
        item["authorization_status"] = auth_status
        item["final_lock_permitted"] = False
        item["final_lock_grant_authority"] = False
        item["final_lock_veto_authority"] = False
        item["certification_authority"] = "NONE"
        item["structural_mutation_allowed"] = False
        updated.append(item)
    out["candidates"] = updated
    out["candidate_evidence_bridge_accounting"] = {
        "input_rows": len(inputs), "output_rows": len(updated),
        "output_record_hash_join_used": True, "candidate_name_join_used": False,
        "candidate_id_join_used": False, "array_index_join_used": False,
        "ambiguous_output_count": sum(1 for x in updated if isinstance(x, Mapping) and x.get("evidence_bridge_status") == "AMBIGUOUS"),
        "unbound_output_count": sum(1 for x in updated if isinstance(x, Mapping) and x.get("evidence_bridge_status") == "UNBOUND"),
        "content_bound_output_count": sum(1 for x in updated if isinstance(x, Mapping) and x.get("evidence_bridge_status") == "CONTENT_BOUND"),
    }
    return out


def _chapter9_append_missing_upstream_inputs(candidate_inputs: Mapping[str, Any], upstream_candidates: Any) -> Dict[str, Any]:
    """Ensure CH9 evaluates every CH6 upstream identity even when its alias payload is absent.

    Exact identity records suppress only a unique one-to-one derived duplicate.
    Missing/ambiguous explicit payloads are retained and upstream rows are added.
    """
    out = {k: (list(v) if isinstance(v, list) else deepcopy(v)) for k, v in (candidate_inputs or {}).items()}
    candidates = list(out.get("candidates", []))
    fields = list(out.get("source_fields", []))
    indices = list(out.get("source_item_indices", []))
    sources = list(out.get("collection_sources", []))
    explicit_key_counts: Dict[Tuple[str, str], int] = {}
    for item in candidates:
        if isinstance(item, Mapping):
            key, _ = _chapter7_identity_tuple(item)
            if key is not None:
                explicit_key_counts[key] = explicit_key_counts.get(key, 0) + 1
    upstream_rows = [x for x in (upstream_candidates or []) if isinstance(x, Mapping)] if isinstance(upstream_candidates, (list, tuple)) else []
    upstream_key_counts: Dict[Tuple[str, str], int] = {}
    for item in upstream_rows:
        key, _ = _chapter7_identity_tuple(item)
        if key is not None:
            upstream_key_counts[key] = upstream_key_counts.get(key, 0) + 1
    derived = []
    for item in upstream_rows:
        key, _ = _chapter7_identity_tuple(item)
        # Only a unique explicit record and a unique upstream envelope represent
        # one another. All duplicate or ambiguous records remain visible.
        if key is not None and explicit_key_counts.get(key) == 1 and upstream_key_counts.get(key) == 1:
            continue
        candidate = deepcopy(dict(item))
        candidate["ch9_input_origin"] = "CH6_UPSTREAM_EVIDENCE_ENVELOPE"
        candidate["ch9_input_origin_sha256"] = _chapter7_canonical_sha256_safe(item)
        candidates.append(candidate)
        fields.append("CH6_UPSTREAM_EVIDENCE_ENVELOPE")
        indices.append(len(derived))
        derived.append(candidate)
    if derived:
        sources.append({"source_field": "CH6_UPSTREAM_EVIDENCE_ENVELOPE",
            "container_type": "DERIVED_FROM_EXACT_CH6_CANDIDATE_ROWS",
            "input_count": len(derived), "input_start_index": len(candidates)-len(derived),
            "input_end_index_exclusive": len(candidates), "explicitly_present": False})
    out.update({"candidates": candidates, "source_fields": fields,
                "source_item_indices": indices, "collection_sources": sources,
                "input_sources_present": list(out.get("input_sources_present", [])) + (["CH6_UPSTREAM_EVIDENCE_ENVELOPE"] if derived else []),
                "input_count": len(candidates), "derived_upstream_record_count": len(derived)})
    return out


def _evaluate_chapter7_non_gating(ch7_module: Any, candidates: Any) -> Dict[str, Any]:
    """Execute all Chapter-7 branches as evidence only; do not discard malformed rows."""
    try:
        if isinstance(candidates, Mapping):
            rows = [candidates]
        elif isinstance(candidates, (list, tuple)):
            rows = list(candidates)
        elif candidates is None:
            rows = []
        else:
            rows = [candidates]
        if not rows:
            raw = {
                "engine": "CH7-CONCLUSIONS-1.3-SOURCE-EXACT-COMPACTION-MAP-IDENTITY-BOUND-NON-GATING",
                "status": "NO_STRUCTURED_CANDIDATES", "candidate_count": 0,
                "hard_blockers": [], "rules": [],
            }
        elif hasattr(ch7_module, "evaluate_candidates"):
            raw = ch7_module.evaluate_candidates(rows)
        elif len(rows) == 1 and isinstance(rows[0], Mapping):
            raw = ch7_module.evaluate(rows[0])
        else:
            raw = {
                "engine": "CH7-CONCLUSIONS-1.3-SOURCE-EXACT-COMPACTION-MAP-IDENTITY-BOUND-NON-GATING",
                "status": "FAILED_VALIDATION", "candidate_count": len(rows),
                "hard_blockers": ["CH7_CANDIDATE_COLLECTION_EVALUATOR_MISSING"],
                "rejected_candidates": [{"input_index": i, "input_type": type(x).__name__}
                                         for i, x in enumerate(rows)],
            }
    except Exception as exc:
        raw = {
            "engine": "CH7-CONCLUSIONS-1.3-SOURCE-EXACT-COMPACTION-MAP-IDENTITY-BOUND-NON-GATING",
            "status": "FAILED_VALIDATION", "candidate_count": 0,
            "hard_blockers": ["CH7_ENGINE_RUNTIME_FAILURE"],
            "error": f"{type(exc).__name__}: {exc}",
        }
    return _chapter7_non_gating_envelope(raw)

VALID_RENDER_STATES = {
    "COMPUTED_VALID", "COMPUTED_WARNING", "SOURCE_REPORTED_VALID",
    "ASSESSED_VALID", "RULE_RESULT_VALID"
}
NON_RENDER_STATES = {
    "NOT_APPLICABLE", "SOURCE_NOT_AVAILABLE", "INSUFFICIENT_HISTORY",
    "DEPENDENCY_MISSING", "UNTESTABLE", "STALE_DATA", "FAILED_VALIDATION",
    "BLOCKED_BY_DATA_GATE", "NOT_EVALUATED"
}

# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def _json_default(x):
    if isinstance(x, (np.integer,)): return int(x)
    if isinstance(x, (np.floating,)): return float(x)
    if isinstance(x, (pd.Timestamp, dt.datetime, dt.date)): return str(x)
    if isinstance(x, np.ndarray): return x.tolist()
    raise TypeError(type(x).__name__)


def atomic_json(path: Path, obj: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")
    os.replace(tmp, path)


def safe_float(v) -> Optional[float]:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def pct_change(a, b) -> Optional[float]:
    a = safe_float(a); b = safe_float(b)
    if a is None or b in (None, 0): return None
    return (a / b - 1.0) * 100.0


def percentile_of_last(values: Sequence[float], lookback: Optional[int] = None) -> Optional[float]:
    s = pd.Series(values, dtype="float64").dropna()
    if lookback: s = s.tail(lookback)
    if len(s) < 5: return None
    x = s.iloc[-1]
    return float((s <= x).mean() * 100.0)


def zscore_last(values: Sequence[float], lookback: int = 60) -> Optional[float]:
    s = pd.Series(values, dtype="float64").dropna().tail(lookback)
    if len(s) < 5: return None
    sd = s.std(ddof=1)
    return None if not sd or np.isnan(sd) else float((s.iloc[-1] - s.mean()) / sd)


def linear_slope(values: Sequence[float]) -> Optional[float]:
    s = pd.Series(values, dtype="float64").dropna()
    if len(s) < 3: return None
    x = np.arange(len(s), dtype=float)
    return float(np.polyfit(x, s.values, 1)[0])


def canonical_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Timestamp","Open","High","Low","Close","Volume"])
    x = df.copy()
    aliases = {
        "timestamp":"Timestamp", "datetime":"Timestamp", "date":"Timestamp", "tradedate":"Timestamp",
        "open":"Open", "high":"High", "low":"Low", "close":"Close", "volume":"Volume",
        "traded_volume":"Volume", "tradedvolume":"Volume"
    }
    ren = {}
    for c in x.columns:
        key = str(c).strip().lower().replace("_","").replace(" ","")
        for a, target in aliases.items():
            if key == a.replace("_","").replace(" ",""):
                ren[c] = target; break
    x = x.rename(columns=ren)
    if "Timestamp" not in x.columns:
        x["Timestamp"] = pd.RangeIndex(len(x))
    for c in ["Open","High","Low","Close","Volume"]:
        if c not in x.columns: x[c] = np.nan
        x[c] = pd.to_numeric(x[c], errors="coerce")
    x = x.dropna(subset=["Open","High","Low","Close"]).copy()
    try:
        x["Timestamp"] = pd.to_datetime(x["Timestamp"], errors="coerce")
    except Exception:
        pass
    x = x.sort_values("Timestamp").drop_duplicates(subset=["Timestamp"], keep="last").reset_index(drop=True)
    return x


def load_csv(path: Optional[str]) -> pd.DataFrame:
    if not path: return pd.DataFrame()
    return pd.read_csv(path)


def load_json(path: Optional[str]) -> Dict[str, Any]:
    if not path: return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
# Technical calculations
# ---------------------------------------------------------------------------

def true_range_series(df: pd.DataFrame) -> pd.Series:
    pc = df["Close"].shift(1)
    return pd.concat([(df["High"]-df["Low"]), (df["High"]-pc).abs(), (df["Low"]-pc).abs()], axis=1).max(axis=1)


def atr_wilder(df: pd.DataFrame, period: int = 14) -> pd.Series:
    tr = true_range_series(df)
    return tr.ewm(alpha=1.0/period, adjust=False, min_periods=period).mean()


def rsi_wilder(close: pd.Series, period: int = 14) -> pd.Series:
    d = close.diff(); gain = d.clip(lower=0); loss = (-d).clip(lower=0)
    ag = gain.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    al = loss.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    rs = ag / al.replace(0, np.nan)
    rsi = 100 - 100/(1+rs)
    return rsi.fillna(100.0).where(al.ne(0), 100.0)


def macd_series(close: pd.Series, fast=12, slow=26, signal=9):
    ef = close.ewm(span=fast, adjust=False).mean(); es = close.ewm(span=slow, adjust=False).mean()
    line = ef-es; sig = line.ewm(span=signal, adjust=False).mean(); hist = line-sig
    return line, sig, hist


def adx_wilder(df: pd.DataFrame, period: int=14) -> pd.DataFrame:
    up = df["High"].diff(); dn = -df["Low"].diff()
    plus_dm = pd.Series(np.where((up>dn)&(up>0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((dn>up)&(dn>0), dn, 0.0), index=df.index)
    tr = true_range_series(df)
    atr = tr.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    pdi = 100 * plus_dm.ewm(alpha=1/period, adjust=False, min_periods=period).mean() / atr.replace(0,np.nan)
    mdi = 100 * minus_dm.ewm(alpha=1/period, adjust=False, min_periods=period).mean() / atr.replace(0,np.nan)
    dx = 100 * (pdi-mdi).abs() / (pdi+mdi).replace(0,np.nan)
    adx = dx.ewm(alpha=1/period, adjust=False, min_periods=period).mean()
    return pd.DataFrame({"ADX":adx,"PlusDI":pdi,"MinusDI":mdi})


def kaufman_er(close: pd.Series, period: int=20) -> pd.Series:
    direction = close.diff(period).abs()
    travel = close.diff().abs().rolling(period).sum()
    return direction / travel.replace(0,np.nan)


def annualization_periods_per_year(label: str) -> float:
    """Nominal observations/year for volatility annualization.

    Indian cash-session intraday factors use a 6.25-hour regular session. They are
    explicitly label-driven rather than silently applying the daily sqrt(252) factor
    to weekly/monthly data.
    """
    key=str(label or "1D").upper()
    return {"1M":12.0, "1W":52.0, "1D":252.0, "3H":525.0, "1H":1575.0}.get(key,252.0)


def realized_vol(close: pd.Series, period: int=20, annualization: float=252.0) -> pd.Series:
    r = np.log(close/close.shift(1))
    return r.rolling(period).std(ddof=1) * math.sqrt(float(annualization)) * 100


def bollinger(close: pd.Series, period=20, k=2.0):
    mid = close.rolling(period).mean(); sd=close.rolling(period).std(ddof=1)
    up=mid+k*sd; lo=mid-k*sd; width=(up-lo)/mid.replace(0,np.nan)*100
    return mid,up,lo,width


def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    sign=np.sign(close.diff()).fillna(0); return (sign*volume.fillna(0)).cumsum()


def cmf(df: pd.DataFrame, period=20) -> pd.Series:
    den=(df["High"]-df["Low"]).replace(0,np.nan)
    mfm=((df["Close"]-df["Low"])-(df["High"]-df["Close"]))/den
    mfv=mfm.fillna(0)*df["Volume"].fillna(0)
    return mfv.rolling(period).sum()/df["Volume"].rolling(period).sum().replace(0,np.nan)


def mfi(df: pd.DataFrame, period=14) -> pd.Series:
    tp=(df["High"]+df["Low"]+df["Close"])/3
    raw=tp*df["Volume"].fillna(0); direction=np.sign(tp.diff()).fillna(0)
    pos=raw.where(direction>0,0).rolling(period).sum(); neg=raw.where(direction<0,0).rolling(period).sum()
    ratio=pos/neg.replace(0,np.nan); return (100-100/(1+ratio)).fillna(100)


def ad_line(df: pd.DataFrame) -> pd.Series:
    den=(df["High"]-df["Low"]).replace(0,np.nan)
    mfm=((df["Close"]-df["Low"])-(df["High"]-df["Close"]))/den
    return (mfm.fillna(0)*df["Volume"].fillna(0)).cumsum()


def anchored_vwap(df: pd.DataFrame, anchor_index: int) -> Optional[float]:
    if df.empty or anchor_index < 0 or anchor_index >= len(df) or df["Volume"].isna().all(): return None
    x=df.iloc[anchor_index:]; tp=(x["High"]+x["Low"]+x["Close"])/3; v=x["Volume"].fillna(0)
    vv=v.sum(); return None if vv<=0 else float((tp*v).sum()/vv)


def compression_score(df: pd.DataFrame) -> Optional[float]:
    if len(df)<60: return None
    atr=atr_wilder(df,14); atrp=atr/df["Close"]*100
    _,_,_,bbw=bollinger(df["Close"],20,2)
    range20=(df["High"].rolling(20).max()-df["Low"].rolling(20).min())/df["Close"]*100
    def inv_pct(s):
        s=s.dropna().tail(252)
        if len(s)<20:return None
        p=(s<=s.iloc[-1]).mean()*100
        return 100-p
    vals=[inv_pct(atrp), inv_pct(bbw), inv_pct(range20)]
    vals=[v for v in vals if v is not None]
    return None if not vals else float(np.mean(vals))


def technical_metrics(df: pd.DataFrame, label="1D") -> Dict[str,Any]:
    x=canonical_ohlcv(df); out={"timeframe":label,"status":"INSUFFICIENT_HISTORY" if len(x)<20 else "COMPUTED_VALID","bars":len(x)}
    if x.empty: return out
    c=x["Close"]; h=x["High"]; l=x["Low"]; o=x["Open"]; v=x["Volume"]
    atr=atr_wilder(x,14); rsiv=rsi_wilder(c,14); ml,ms,mh=macd_series(c); adx=adx_wilder(x)
    mid,bu,bl,bbw=bollinger(c); ann=annualization_periods_per_year(label); rv20=realized_vol(c,20,ann); rv60=realized_vol(c,60,ann)
    ker10=kaufman_er(c,10); ker20=kaufman_er(c,20); ker40=kaufman_er(c,40)
    clv=((c-l)/(h-l).replace(0,np.nan))
    gaps=(o/c.shift(1)-1)*100
    ret={n:(pct_change(c.iloc[-1],c.iloc[-n-1]) if len(c)>n else None) for n in [1,5,20,60,120,252]}
    for n,val in ret.items(): out[f"return_{n}bar_pct"]=val
    out.update({
        "close":safe_float(c.iloc[-1]), "annualization_periods_per_year":ann, "atr14":safe_float(atr.iloc[-1]),
        "atr14_pct":safe_float(atr.iloc[-1]/c.iloc[-1]*100 if c.iloc[-1] else None),
        "atr_percentile_252":percentile_of_last((atr/c*100).tolist(),252),
        "rsi14":safe_float(rsiv.iloc[-1]), "macd":safe_float(ml.iloc[-1]), "macd_signal":safe_float(ms.iloc[-1]),
        "macd_histogram":safe_float(mh.iloc[-1]), "roc20_pct":ret[20], "roc60_pct":ret[60],
        "adx14":safe_float(adx["ADX"].iloc[-1]), "plus_di14":safe_float(adx["PlusDI"].iloc[-1]), "minus_di14":safe_float(adx["MinusDI"].iloc[-1]),
        "kaufman_er10":safe_float(ker10.iloc[-1]), "kaufman_er20":safe_float(ker20.iloc[-1]), "kaufman_er40":safe_float(ker40.iloc[-1]),
        "realized_vol20_ann_pct":safe_float(rv20.iloc[-1]), "realized_vol60_ann_pct":safe_float(rv60.iloc[-1]),
        "bollinger_mid20":safe_float(mid.iloc[-1]), "bollinger_upper20":safe_float(bu.iloc[-1]), "bollinger_lower20":safe_float(bl.iloc[-1]),
        "bollinger_bandwidth20_pct":safe_float(bbw.iloc[-1]), "bollinger_bandwidth_percentile_252":percentile_of_last(bbw.tolist(),252),
        "close_location_value":safe_float(clv.iloc[-1]), "latest_gap_pct":safe_float(gaps.iloc[-1]),
        "gap_frequency_abs_gt_2pct_60":safe_float((gaps.abs().tail(60)>2).mean()*100 if len(gaps.dropna()) else None),
        "avg_abs_gap_60_pct":safe_float(gaps.abs().tail(60).mean()), "max_abs_gap_60_pct":safe_float(gaps.abs().tail(60).max()),
        "compression_score":compression_score(x),
    })
    for n in [20,50,200]:
        sma=c.rolling(n).mean(); out[f"sma{n}"]=safe_float(sma.iloc[-1]); out[f"close_vs_sma{n}_pct"]=pct_change(c.iloc[-1],sma.iloc[-1]) if len(c)>=n else None
    for n in [20,50]:
        ema=c.ewm(span=n,adjust=False).mean(); out[f"ema{n}"]=safe_float(ema.iloc[-1]); out[f"close_vs_ema{n}_pct"]=pct_change(c.iloc[-1],ema.iloc[-1])
    for n in [20,55]:
        if len(x)>n:
            prior_high=h.shift(1).rolling(n).max().iloc[-1]; prior_low=l.shift(1).rolling(n).min().iloc[-1]
            out[f"prior_{n}bar_high"]=safe_float(prior_high); out[f"prior_{n}bar_low"]=safe_float(prior_low)
            out[f"distance_from_{n}bar_high_pct"]=pct_change(c.iloc[-1],prior_high)
            out[f"distance_from_{n}bar_low_pct"]=pct_change(c.iloc[-1],prior_low)
            a=safe_float(atr.iloc[-1]); out[f"atr_extension_from_{n}bar_high"]=None if not a else safe_float((c.iloc[-1]-prior_high)/a)
    if len(x)>=20 and v.notna().sum()>=20:
        out.update(volume_metrics(x))
    return out


def volume_metrics(df: pd.DataFrame) -> Dict[str,Any]:
    x=canonical_ohlcv(df); v=x["Volume"].fillna(np.nan); c=x["Close"]
    turnover=c*v; out={}
    out["latest_volume"]=safe_float(v.iloc[-1]);
    for n in [5,20,60]:
        out[f"volume_avg_{n}"]=safe_float(v.tail(n).mean()) if len(v)>=n else None
        out[f"turnover_avg_{n}"]=safe_float(turnover.tail(n).mean()) if len(turnover)>=n else None
    out["volume_breakout_ratio_20"]=None if not out.get("volume_avg_20") else safe_float(v.iloc[-1]/out["volume_avg_20"])
    out["turnover_latest"]=safe_float(turnover.iloc[-1]); out["turnover_breakout_ratio_20"]=None if not out.get("turnover_avg_20") else safe_float(turnover.iloc[-1]/out["turnover_avg_20"])
    out["volume_percentile_60"]=percentile_of_last(v.tolist(),60); out["volume_zscore_60"]=zscore_last(v.tolist(),60)
    o=obv(c,v.fillna(0)); cf=cmf(x,20); mf=mfi(x,14); ad=ad_line(x)
    out.update({"obv":safe_float(o.iloc[-1]),"obv_slope20":linear_slope(o.tail(20).tolist()),"cmf20":safe_float(cf.iloc[-1]),"mfi14":safe_float(mf.iloc[-1]),"ad_line":safe_float(ad.iloc[-1]),"ad_line_slope20":linear_slope(ad.tail(20).tolist())})
    if len(x)>=55:
        idx=int(x["Low"].tail(55).idxmin()); out["swing_low_avwap_55"]=anchored_vwap(x,idx)
        out["close_vs_swing_low_avwap_pct"]=pct_change(c.iloc[-1],out["swing_low_avwap_55"])
    up=x[c.diff()>0]["Volume"].tail(20); dn=x[c.diff()<0]["Volume"].tail(20)
    out["up_day_volume_avg20"]=safe_float(up.mean()) if len(up) else None; out["down_day_volume_avg20"]=safe_float(dn.mean()) if len(dn) else None
    out["up_down_volume_ratio20"]=None if not out.get("down_day_volume_avg20") else safe_float(out["up_day_volume_avg20"]/out["down_day_volume_avg20"])
    return out

# ---------------------------------------------------------------------------
# Participation / delivery
# ---------------------------------------------------------------------------

def normalize_delivery(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:return pd.DataFrame(columns=["Date","Close","TradedVolume","DeliveryVolume","DeliveryPct"])
    x=df.copy(); norm={}
    for c in x.columns:
        k=str(c).lower().replace(" ","").replace("_","").replace("%","pct")
        if "date" in k: norm[c]="Date"
        elif "delivery" in k and ("pct" in k or "percent" in k): norm[c]="DeliveryPct"
        elif "delivery" in k and ("qty" in k or "volume" in k): norm[c]="DeliveryVolume"
        elif ("traded" in k or "total" in k) and "volume" in k: norm[c]="TradedVolume"
        elif k in ("close","closeprice","closingprice"): norm[c]="Close"
    x=x.rename(columns=norm)
    for c in ["Close","TradedVolume","DeliveryVolume","DeliveryPct"]:
        if c not in x:x[c]=np.nan
        x[c]=pd.to_numeric(x[c],errors="coerce")
    if "Date" not in x:x["Date"]=pd.RangeIndex(len(x))
    x["Date"]=pd.to_datetime(x["Date"],errors="coerce")
    return x.sort_values("Date").dropna(subset=["DeliveryPct"]).reset_index(drop=True)


def attach_delivery_close(delivery_df: pd.DataFrame, stock_daily: pd.DataFrame) -> pd.DataFrame:
    x=normalize_delivery(delivery_df)
    if x.empty or stock_daily is None or stock_daily.empty: return x
    d=canonical_ohlcv(stock_daily)
    if d.empty: return x
    d=d[["Timestamp","Close"]].copy(); d["Date"]=pd.to_datetime(d["Timestamp"],errors="coerce").dt.normalize()
    d=d[["Date","Close"]].dropna().drop_duplicates("Date",keep="last")
    x["Date"]=pd.to_datetime(x["Date"],errors="coerce").dt.normalize()
    merged=x.merge(d,on="Date",how="left",suffixes=("","_stock"))
    if "Close_stock" in merged:
        merged["Close"]=merged["Close"].where(merged["Close"].notna(),merged["Close_stock"]); merged=merged.drop(columns=["Close_stock"])
    return merged


def participation_metrics(delivery_df: pd.DataFrame) -> Dict[str,Any]:
    x=normalize_delivery(delivery_df)
    status="SOURCE_NOT_AVAILABLE" if x.empty else ("INSUFFICIENT_HISTORY" if len(x)<20 else "COMPUTED_VALID")
    out={"status":status,"sessions":len(x),"minimum_sessions_for_score":20}
    if x.empty:return out
    d=x["DeliveryPct"]; tv=x["TradedVolume"]; dq=x["DeliveryVolume"]
    out.update({
        "latest_delivery_pct":safe_float(d.iloc[-1]),
        "delivery_5d_avg_pct":safe_float(d.tail(5).mean()) if len(d)>=5 else None,
        "delivery_20d_avg_pct":safe_float(d.tail(20).mean()) if len(d)>=20 else None,
        "delivery_60d_avg_pct":safe_float(d.tail(60).mean()) if len(d)>=60 else None,
        "delivery_percentile_60":percentile_of_last(d.tolist(),60), "delivery_zscore_60":zscore_last(d.tolist(),60),
    })
    if out.get("delivery_5d_avg_pct") is not None and out.get("delivery_20d_avg_pct") not in (None,0):
        out["delivery_expansion_5d_20d"]=safe_float(out["delivery_5d_avg_pct"]/out["delivery_20d_avg_pct"])
    for series,name in [(tv,"volume"),(dq,"delivery_qty")]:
        if series.notna().sum()>=20:
            avg=series.tail(20).mean(); out[f"latest_{name}"]=safe_float(series.iloc[-1]); out[f"{name}_20d_avg"]=safe_float(avg); out[f"{name}_breakout_ratio_20"]=None if avg==0 else safe_float(series.iloc[-1]/avg)
    if x["Close"].notna().sum()>=2:
        pr=pct_change(x["Close"].iloc[-1],x["Close"].iloc[-2]); out["latest_price_change_pct"]=pr
        de=out.get("delivery_expansion_5d_20d"); vr=out.get("volume_breakout_ratio_20")
        flags=[]
        if pr is not None and pr>0 and de is not None and de<1: flags.append("PRICE_UP_DELIVERY_WEAKENING")
        if pr is not None and pr<0 and de is not None and de>1.1: flags.append("PRICE_DOWN_DELIVERY_EXPANDING")
        if pr is not None and pr>0 and vr is not None and vr>1.2 and de is not None and de>1.05: flags.append("COHERENT_UP_EXPANSION")
        out["divergence_flags"]=flags
    comps=[]
    lp=out.get("latest_delivery_pct"); de=out.get("delivery_expansion_5d_20d"); vr=out.get("volume_breakout_ratio_20"); qr=out.get("delivery_qty_breakout_ratio_20")
    if lp is not None: comps.append(np.clip(lp,0,100))
    if de is not None: comps.append(np.clip((de-0.5)/1.0*100,0,100))
    if vr is not None: comps.append(np.clip((vr-0.5)/1.5*100,0,100))
    if qr is not None: comps.append(np.clip((qr-0.5)/1.5*100,0,100))
    score_ready=len(x)>=20 and len(comps)>=2
    out["participation_confirmation_score"]=safe_float(np.mean(comps)) if score_ready else None
    out["classification"]=("CONFIRMING" if out.get("participation_confirmation_score",0)>=70 else "MIXED" if out.get("participation_confirmation_score",0)>=45 else "WEAK") if score_ready else "INSUFFICIENT_DATA"
    return out

# ---------------------------------------------------------------------------
# Relative strength / benchmark
# ---------------------------------------------------------------------------

def align_closes(stock: pd.DataFrame, bench: pd.DataFrame) -> pd.DataFrame:
    # Daily providers encode timestamps differently (midnight, session-open, tz-aware).
    # Relative-strength alignment is by trading date, never by exact wall-clock stamp.
    s=canonical_ohlcv(stock)[["Timestamp","Close"]].rename(columns={"Close":"Stock"})
    b=canonical_ohlcv(bench)[["Timestamp","Close"]].rename(columns={"Close":"Bench"})
    if s.empty or b.empty: return pd.DataFrame(columns=["Date","Stock","Bench"])
    s["Date"]=pd.to_datetime(s["Timestamp"],errors="coerce").dt.date
    b["Date"]=pd.to_datetime(b["Timestamp"],errors="coerce").dt.date
    return pd.merge(s[["Date","Stock"]],b[["Date","Bench"]],on="Date",how="inner").dropna().drop_duplicates("Date",keep="last").sort_values("Date").reset_index(drop=True)


def rs_metrics(stock: pd.DataFrame, bench: pd.DataFrame, prefix="benchmark") -> Dict[str,Any]:
    x=align_closes(stock,bench); out={"status":"INSUFFICIENT_HISTORY" if len(x)<21 else "COMPUTED_VALID","aligned_bars":len(x)}
    if x.empty:return out
    for n in [20,60,120]:
        if len(x)>n:
            sr=pct_change(x["Stock"].iloc[-1],x["Stock"].iloc[-n-1]); br=pct_change(x["Bench"].iloc[-1],x["Bench"].iloc[-n-1]); out[f"rs_excess_return_{n}d_pct"]=None if sr is None or br is None else sr-br
            ratio=x["Stock"]/x["Bench"]; out[f"rs_ratio_slope_{n}"]=linear_slope(np.log(ratio.tail(n)).tolist())
    ratio=x["Stock"]/x["Bench"]
    if len(ratio)>=252:
        ma=ratio.rolling(252).mean(); mans=(ratio/ma-1)*100; out["mansfield_rs_252d"]=safe_float(mans.iloc[-1]); out["mansfield_rs_slope20"]=linear_slope(mans.tail(20).tolist())
    if len(ratio)>=60:
        hi=ratio.shift(1).rolling(60).max().iloc[-1]; out["rs_ratio_60d_breakout"]=bool(ratio.iloc[-1]>hi) if pd.notna(hi) else None
        out["rs_ratio_percentile_60"]=percentile_of_last(ratio.tolist(),60)
    return out

# ---------------------------------------------------------------------------
# Execution geometry / liquidity
# ---------------------------------------------------------------------------

def execution_metrics(df: pd.DataFrame, position_value_inr: Optional[float]=None) -> Dict[str,Any]:
    x=canonical_ohlcv(df); out={"status":"INSUFFICIENT_HISTORY" if len(x)<20 else "COMPUTED_VALID"}
    if x.empty:return out
    turnover=x["Close"]*x["Volume"].fillna(0); rets=x["Close"].pct_change().abs()
    out.update({
        "latest_turnover_inr":safe_float(turnover.iloc[-1]),
        "turnover_20d_avg_inr":safe_float(turnover.tail(20).mean()) if len(x)>=20 else None,
        "adtv_90d_inr":safe_float(turnover.tail(90).mean()) if len(x)>=20 else None,
        "turnover_percentile_60":percentile_of_last(turnover.tolist(),60),
        "gap_frequency_abs_gt_2pct_60":safe_float(((x["Open"]/x["Close"].shift(1)-1).abs().tail(60)>0.02).mean()*100),
        "avg_abs_gap_60_pct":safe_float((x["Open"]/x["Close"].shift(1)-1).abs().tail(60).mean()*100),
        "max_abs_gap_60_pct":safe_float((x["Open"]/x["Close"].shift(1)-1).abs().tail(60).max()*100),
    })
    rupees=turnover.replace(0,np.nan); amihud=(rets/rupees).tail(20).mean(); out["amihud_illiquidity_20d"]=safe_float(amihud)
    if position_value_inr and out.get("adtv_90d_inr"):
        p=float(position_value_inr); adtv=out["adtv_90d_inr"]; out["position_pct_adtv"]=p/adtv*100
        participation=0.15; out["days_to_exit_at_15pct_adtv"]=p/(participation*adtv)
        # explicit heuristic, not market-impact truth
        out["modelled_slippage_bps_heuristic"]=safe_float(min(250, 5 + 25*math.sqrt(max(p/adtv,0))))
        out["slippage_model_note"]="Heuristic policy only; replace with observed spread/order-book impact where available."
    comps=[]
    if out.get("turnover_percentile_60") is not None: comps.append(out["turnover_percentile_60"])
    if out.get("gap_frequency_abs_gt_2pct_60") is not None: comps.append(max(0,100-out["gap_frequency_abs_gt_2pct_60"]*5))
    if out.get("position_pct_adtv") is not None: comps.append(max(0,100-out["position_pct_adtv"]*3))
    out["execution_quality_score"]=safe_float(np.mean(comps)) if comps else None
    return out


def reward_risk(entry: Optional[float], invalidation: Optional[float], targets: Sequence[float], atr: Optional[float]=None) -> Dict[str,Any]:
    e=safe_float(entry); inv=safe_float(invalidation); out={}
    if e is None or inv is None:return {"status":"DEPENDENCY_MISSING"}
    risk=abs(e-inv); out={"status":"COMPUTED_VALID","risk_abs":risk,"risk_pct":risk/e*100 if e else None,"atr_normalized_risk":risk/atr if atr else None,"targets":[]}
    for i,t in enumerate(targets,1):
        tv=safe_float(t)
        if tv is not None: out["targets"].append({"id":f"T{i}","price":tv,"reward_abs":abs(tv-e),"r_multiple":abs(tv-e)/risk if risk else None})
    return out

# ---------------------------------------------------------------------------
# Financial quality calculations
# ---------------------------------------------------------------------------

FIN_ALIASES = {
    "revenue":["revenue","sales","total_revenue"], "ebitda":["ebitda"], "ebit":["ebit","operating_profit"],
    "pat":["pat","net_income","profit_after_tax"], "cfo":["cfo","cash_from_operations","operating_cash_flow"],
    "capex":["capex","capital_expenditure"], "total_assets":["total_assets","assets"], "equity":["equity","net_worth","shareholders_equity"],
    "debt":["debt","total_debt","borrowings"], "cash":["cash","cash_and_equivalents"], "current_assets":["current_assets"], "current_liabilities":["current_liabilities"],
    "inventory":["inventory","inventories"], "receivables":["receivables","trade_receivables"], "payables":["payables","trade_payables"],
    "interest":["interest","finance_cost","interest_expense"], "tax":["tax","tax_expense"], "depreciation":["depreciation","depreciation_amortization"],
    "shares":["shares","diluted_shares","weighted_avg_diluted_shares"], "market_cap":["market_cap"], "price":["price","close"],
    "dealer_credit":["dealer_credit"], "r_and_d_expense":["r_and_d_expense","rnd_expense"], "r_and_d_capitalized":["r_and_d_capitalized","rnd_capitalized"]
}


def normalize_financials(records: Any) -> pd.DataFrame:
    if records is None:return pd.DataFrame()
    if isinstance(records,dict):
        if "periods" in records: records=records["periods"]
        elif "records" in records: records=records["records"]
        else: records=[records]
    x=pd.DataFrame(records)
    if x.empty:return x
    lower={str(c).strip().lower().replace(" ","_"):c for c in x.columns}; ren={}
    for target, aliases in FIN_ALIASES.items():
        for a in aliases:
            if a in lower: ren[lower[a]]=target; break
    for c in x.columns:
        if str(c).lower() in ("period","year","fy","date"):ren[c]="period"
    x=x.rename(columns=ren)
    for c in set(FIN_ALIASES).intersection(x.columns):x[c]=pd.to_numeric(x[c],errors="coerce")
    if "period" not in x:x["period"]=[str(i) for i in range(len(x))]
    return x.reset_index(drop=True)


def cagr(first,last,years) -> Optional[float]:
    f=safe_float(first); l=safe_float(last)
    if f is None or l is None or f<=0 or l<=0 or years<=0:return None
    return ((l/f)**(1/years)-1)*100


def financial_metrics(records: Any) -> Dict[str,Any]:
    x=normalize_financials(records); out={"status":"SOURCE_NOT_AVAILABLE" if x.empty else "COMPUTED_VALID","periods":len(x)}
    if x.empty:return out
    latest=x.iloc[-1]
    for c in ["revenue","ebitda","ebit","pat","cfo","capex","debt","cash","equity","total_assets","receivables","inventory","payables","interest","current_assets","current_liabilities","shares","price","market_cap"]:
        if c in x: out[f"latest_{c}"]=safe_float(latest.get(c))
    rev=out.get("latest_revenue"); ebitda=out.get("latest_ebitda"); ebit=out.get("latest_ebit"); pat=out.get("latest_pat")
    if rev:
        if ebitda is not None:out["ebitda_margin_pct"]=ebitda/rev*100
        if ebit is not None:out["ebit_margin_pct"]=ebit/rev*100
        if pat is not None:out["pat_margin_pct"]=pat/rev*100
    cfo=out.get("latest_cfo"); capex=out.get("latest_capex"); debt=out.get("latest_debt"); cash=out.get("latest_cash"); eq=out.get("latest_equity")
    fcf=(cfo-capex) if cfo is not None and capex is not None else None; out["latest_fcf"]=fcf
    if cfo is not None and pat not in (None,0):out["cfo_pat_ratio"]=cfo/pat
    if cfo is not None and ebitda not in (None,0):out["cfo_ebitda_ratio"]=cfo/ebitda
    if fcf is not None and ebitda not in (None,0):out["fcf_ebitda_conversion_pct"]=fcf/ebitda*100
    if debt is not None and eq not in (None,0):out["debt_equity"]=debt/eq
    netdebt=(debt-(cash or 0)) if debt is not None else None; out["net_debt"]=netdebt
    if netdebt is not None and ebitda not in (None,0):out["net_debt_ebitda"]=netdebt/ebitda
    if out.get("latest_current_assets") is not None and out.get("latest_current_liabilities") not in (None,0):
        out["current_ratio"]=out["latest_current_assets"]/out["latest_current_liabilities"]
        inv=out.get("latest_inventory") or 0; out["quick_ratio"]=(out["latest_current_assets"]-inv)/out["latest_current_liabilities"]
    if ebit is not None and out.get("latest_interest") not in (None,0):out["interest_coverage"]=ebit/out["latest_interest"]
    assets=out.get("latest_total_assets")
    if pat is not None and eq not in (None,0):out["roe_pct"]=pat/eq*100
    if pat is not None and assets not in (None,0):out["roa_pct"]=pat/assets*100
    if rev and assets not in (None,0):out["asset_turnover"]=rev/assets
    if out.get("roe_pct") is not None and out.get("asset_turnover") is not None and out.get("pat_margin_pct") is not None:
        out["dupont_equity_multiplier"]=assets/eq if eq else None
        out["dupont_reconciled_roe_pct"]=out["pat_margin_pct"]/100*out["asset_turnover"]*(out["dupont_equity_multiplier"] or 0)*100
    # ROIC approximation: NOPAT / invested capital; uses EBIT and tax rate if available.
    tax=out.get("latest_tax"); tax_rate=None
    if tax is not None and pat is not None and tax+pat>0:tax_rate=tax/(tax+pat)
    nopat=ebit*(1-(tax_rate if tax_rate is not None else 0.25)) if ebit is not None else None
    invested=(eq+(debt or 0)-(cash or 0)) if eq is not None else None
    if nopat is not None and invested not in (None,0):out["roic_pct"]=nopat/invested*100
    if cfo is not None and invested not in (None,0):out["croic_pct"]=cfo/invested*100
    # Working capital days
    if rev:
        for src,name in [(out.get("latest_receivables"),"debtor_days"),(out.get("latest_inventory"),"inventory_days"),(out.get("latest_payables"),"payable_days")]:
            if src is not None:out[name]=src/rev*365
        if all(out.get(k) is not None for k in ["debtor_days","inventory_days","payable_days"]):out["cash_conversion_cycle_days"]=out["debtor_days"]+out["inventory_days"]-out["payable_days"]
    # Growth/CAGR semantics. Conventional CAGR is emitted only when both endpoints are positive.
    for col in ["revenue","ebitda","pat","cfo"]:
        if col in x and x[col].notna().sum()>=2:
            vals=x[col].dropna(); first=safe_float(vals.iloc[0]); last=safe_float(vals.iloc[-1]); prev=safe_float(vals.iloc[-2]) if len(vals)>=2 else None
            out[f"{col}_absolute_change"]=None if first is None or last is None else last-first
            out[f"{col}_latest_yoy_pct"]=pct_change(last,prev) if prev not in (None,0) else None
            out[f"{col}_trend_slope"]=linear_slope(vals.tolist())
            if first is None or last is None:
                growth_state="INSUFFICIENT_DATA"
            elif first>0 and last>0:
                growth_state="POSITIVE_BASE_CAGR_VALID"
            elif first<=0 and last>0:
                growth_state="TURNAROUND_TO_PROFIT"
            elif first>0 and last<=0:
                growth_state="DETERIORATION_TO_LOSS"
            elif first<0 and last<0:
                growth_state="LOSS_TO_LOSS"
            else:
                growth_state="ZERO_BASE_OR_ENDPOINT"
            out[f"{col}_growth_state"]=growth_state
            if len(vals)>=3:
                out[f"{col}_cagr_pct"]=cagr(first,last,len(vals)-1)
        elif col in x:
            out[f"{col}_growth_state"]="INSUFFICIENT_HISTORY"
            out[f"{col}_cagr_pct"]=None
    # Incremental ROIC using latest vs prior.
    if len(x)>=2 and all(c in x for c in ["ebit","equity"]):
        p=x.iloc[-2]
        def invested_row(r):return safe_float(r.get("equity")) + (safe_float(r.get("debt")) or 0) - (safe_float(r.get("cash")) or 0) if safe_float(r.get("equity")) is not None else None
        inv0=invested_row(p); inv1=invested_row(latest)
        eb0=safe_float(p.get("ebit")); eb1=safe_float(latest.get("ebit"))
        if None not in (inv0,inv1,eb0,eb1) and inv1!=inv0:
            tr0=0.25; tr1=tax_rate if tax_rate is not None else 0.25; out["incremental_roic_pct"]=((eb1*(1-tr1)-eb0*(1-tr0))/(inv1-inv0))*100
    # Sloan accrual ratio approx (PAT-CFO)/avg assets
    if pat is not None and cfo is not None and assets:
        avg_assets=assets
        if len(x)>=2 and safe_float(x.iloc[-2].get("total_assets")) is not None:avg_assets=(assets+float(x.iloc[-2]["total_assets"]))/2
        out["sloan_accrual_ratio_pct"]=(pat-cfo)/avg_assets*100 if avg_assets else None
    if "r_and_d_expense" in x and "r_and_d_capitalized" in x:
        exp=safe_float(latest.get("r_and_d_expense")); cap=safe_float(latest.get("r_and_d_capitalized")); total=(exp or 0)+(cap or 0)
        out["r_and_d_capitalized_pct"]=cap/total*100 if cap is not None and total else None
    # Forensic growth ratios / stuffing index where possible.
    if len(x)>=2 and "revenue" in x:
        prev=x.iloc[-2]; dr=(safe_float(latest.get("revenue")) or 0)-(safe_float(prev.get("revenue")) or 0)
        drec=(safe_float(latest.get("receivables")) or 0)-(safe_float(prev.get("receivables")) or 0) if "receivables" in x else None
        dinv=(safe_float(latest.get("inventory")) or 0)-(safe_float(prev.get("inventory")) or 0) if "inventory" in x else None
        ddc=(safe_float(latest.get("dealer_credit")) or 0)-(safe_float(prev.get("dealer_credit")) or 0) if "dealer_credit" in x else 0
        if dr:
            if drec is not None:out["delta_receivables_to_delta_sales"]=drec/dr
            if dinv is not None:out["delta_inventory_to_delta_sales"]=dinv/dr
            if drec is not None:out["raw_stuffing_index"]=(drec+ddc)/dr
    return out

# ---------------------------------------------------------------------------
# Scoring / consistency / capability
# ---------------------------------------------------------------------------

def quality_score_from_technical(m: Mapping[str,Any]) -> Optional[float]:
    vals=[]
    rsi=safe_float(m.get("rsi14")); adx=safe_float(m.get("adx14")); er=safe_float(m.get("kaufman_er20")); clv=safe_float(m.get("close_location_value")); comp=safe_float(m.get("compression_score"))
    if rsi is not None: vals.append(max(0,100-abs(rsi-60)*2.0))
    if adx is not None: vals.append(np.clip(adx/40*100,0,100))
    if er is not None: vals.append(np.clip(er*100,0,100))
    if clv is not None: vals.append(np.clip(clv*100,0,100))
    if comp is not None: vals.append(comp)
    return safe_float(np.mean(vals)) if vals else None


def score_with_coverage(components: Mapping[str,Optional[float]], weights: Mapping[str,float]) -> Dict[str,Any]:
    avail={k:safe_float(v) for k,v in components.items() if safe_float(v) is not None and k in weights}
    total_weight=sum(weights.values()); used=sum(weights[k] for k in avail)
    raw=sum(avail[k]*weights[k] for k in avail)/used if used else None
    return {"score":safe_float(raw),"coverage_pct":used/total_weight*100 if total_weight else None,"components":avail,"weights":dict(weights)}


def extract_structural_levels(structural: Mapping[str,Any]) -> Dict[str,Any]:
    if not structural: return {}
    levels=structural.get("finalized_structural_levels") or structural.get("finalized_levels") or structural.get("level_state_machine",{}).get("levels") or {}
    if isinstance(levels,dict) and isinstance(levels.get("levels"),dict):
        return dict(levels["levels"])
    return dict(levels) if isinstance(levels,dict) else {}


def cross_field_consistency(structural: Mapping[str,Any], current_price: Optional[float]=None) -> Dict[str,Any]:
    issues=[]; warnings=[]
    if not structural:return {"status":"UNTESTABLE","issues":["No structural_state supplied."],"warnings":[]}
    # Flexible extraction from common structural payloads.
    levels=extract_structural_levels(structural)
    activation=levels.get("activation_trigger") if isinstance(levels,dict) else None
    invalid=levels.get("structural_invalidation") if isinstance(levels,dict) else None
    activation_state=structural.get("structural_activation_status") or structural.get("activation_status")
    if current_price is not None and safe_float(activation) is not None and current_price < float(activation) and str(activation_state).upper() in {"PASS","CONFIRMED","ACTIVE"}:
        issues.append(f"Activation state={activation_state} conflicts with current_price {current_price} below activation {activation}.")
    if current_price is not None and safe_float(invalid) is not None and current_price < float(invalid) and str(structural.get("structural_invalidation_status","")).upper() in {"NOT_HIT","PASS","ACTIVE"}:
        issues.append("Structural invalidation state conflicts with price below invalidation.")
    return {"status":"FAIL" if issues else "PASS","issues":issues,"warnings":warnings}


@dataclass
class MetricState:
    metric_id: str
    family: str
    value: Any
    status: str
    render_eligible: bool
    reason: Optional[str]=None
    source: Optional[str]=None
    unit: Optional[str]=None
    importance: str="MEDIUM"


def flatten_metrics(obj: Any, prefix="") -> Dict[str,Any]:
    out={}
    if isinstance(obj,dict):
        for k,v in obj.items():
            p=f"{prefix}.{k}" if prefix else k
            if isinstance(v,(dict,list)):out.update(flatten_metrics(v,p))
            else:out[p]=v
    elif isinstance(obj,list):
        for i,v in enumerate(obj):out.update(flatten_metrics(v,f"{prefix}[{i}]"))
    return out


def _technical_required_bars(metric_name: str) -> Optional[int]:
    m=re.fullmatch(r"return_(\d+)bar_pct", metric_name)
    if m: return int(m.group(1))+1
    m=re.fullmatch(r"roc(\d+)_pct", metric_name)
    if m: return int(m.group(1))+1
    m=re.fullmatch(r"realized_vol(\d+)_ann_pct", metric_name)
    if m: return int(m.group(1))+1
    m=re.fullmatch(r"(?:sma|close_vs_sma)(\d+)(?:_pct)?", metric_name)
    if m: return int(m.group(1))
    m=re.fullmatch(r"(?:volume_avg_|turnover_avg_)(\d+)", metric_name)
    if m: return int(m.group(1))
    if metric_name=="compression_score": return 60
    return None


def _missing_state(metric_id: str, family: str, families: Mapping[str,Any]) -> Tuple[str,str]:
    if metric_id=="market.manifest_status":
        return "DEPENDENCY_MISSING","Acquisition manifest status was not supplied to the runtime."
    if metric_id=="delta.prior_lock_id":
        return "NOT_APPLICABLE","FIRST_LOCK_NO_PRIOR_ANALYSIS"
    if metric_id=="scores.participation_score":
        p=families.get("participation",{}) or {}; ps=str(p.get("status") or "").upper(); sessions=int(p.get("sessions") or 0)
        if ps=="SOURCE_NOT_AVAILABLE": return "SOURCE_NOT_AVAILABLE","Exchange delivery/participation source is unavailable."
        if ps=="INSUFFICIENT_HISTORY" or sessions<20: return "INSUFFICIENT_HISTORY",f"Participation score requires at least 20 delivery sessions; available={sessions}."
        return "DEPENDENCY_MISSING","Participation inputs were present but no validated participation score was produced."
    if metric_id.startswith("technical.timeframes."):
        parts=metric_id.split(".")
        if len(parts)>=4:
            tf,metric=parts[2],parts[3]
            payload=((families.get("technical") or {}).get("timeframes") or {}).get(tf,{}) or {}
            bars=int(payload.get("bars") or 0); req=_technical_required_bars(metric)
            if req is not None and bars<req:
                return "INSUFFICIENT_HISTORY",f"{metric} requires {req} {tf} bars; available={bars}."
    if metric_id.startswith("financial.") and metric_id.endswith("_cagr_pct"):
        base=metric_id.split(".",1)[1][:-len("_cagr_pct")]
        fin=families.get("financial",{}) or {}; state=str(fin.get(f"{base}_growth_state") or "")
        if state in {"TURNAROUND_TO_PROFIT","DETERIORATION_TO_LOSS","LOSS_TO_LOSS","ZERO_BASE_OR_ENDPOINT"}:
            return "NOT_APPLICABLE",f"Conventional CAGR is not meaningful for growth state {state}."
        if state in {"INSUFFICIENT_HISTORY","INSUFFICIENT_DATA",""}:
            return "INSUFFICIENT_HISTORY","CAGR requires at least three comparable periods with positive start/end values."
    payload=families.get(family,{})
    if isinstance(payload,Mapping):
        ps=str(payload.get("status") or "").upper()
        if ps=="INSUFFICIENT_HISTORY": return "INSUFFICIENT_HISTORY","Family dependency has insufficient history."
        if ps=="DEPENDENCY_MISSING": return "DEPENDENCY_MISSING","Required dependency is missing."
        if ps=="SOURCE_NOT_AVAILABLE": return "SOURCE_NOT_AVAILABLE","Required source is unavailable."
    return "NOT_EVALUATED","No validated value was produced and no more specific dependency state was available."


def build_runtime_states(families: Mapping[str,Any], unavailable: Mapping[str,str], not_applicable: Iterable[str]=()) -> Dict[str,Dict[str,Any]]:
    states={}; na=set(not_applicable)
    for family,payload in families.items():
        flat=flatten_metrics(payload, family)
        if family in na:
            for p in flat or {family:None}:states[p]=MetricState(p,family,None,"NOT_APPLICABLE",False,"Sector/instrument applicability rule").__dict__
            continue
        if family in unavailable:
            for p in flat or {family:None}:states[p]=MetricState(p,family,None,"SOURCE_NOT_AVAILABLE",False,unavailable[family]).__dict__
            continue
        for p,v in flat.items():
            missing=v is None or (isinstance(v,float) and not math.isfinite(v))
            if missing:
                status,reason=_missing_state(p,family,families)
                states[p]=MetricState(p,family,v,status,False,reason).__dict__
            else:
                states[p]=MetricState(p,family,v,"COMPUTED_VALID",True).__dict__
    return states

# ---------------------------------------------------------------------------
# Sector adapter
# ---------------------------------------------------------------------------

SECTOR_ADAPTERS={
    "MANUFACTURING":{"activate":["capacity","utilization","yield","realization","raw_material_spread","asset_turnover","incremental_roic","commissioning"],"suppress":["banking_kpis","saas_kpis","hotel_kpis","airline_kpis"]},
    "SOLAR_MANUFACTURING_EPC":{"activate":["module_capacity","cell_capacity","backward_integration","order_book","epc_execution","working_capital","raw_material_sensitivity","policy_alignment","capacity_ramp"],"suppress":["banking_kpis","saas_kpis","hotel_kpis","airline_kpis"]},
    "BANK":{"activate":["nim","casa","gnpa","nnpa","pcr","credit_cost","cet1","roa","roe","alm"],"suppress":["inventory_days","factory_utilization","saas_kpis"]},
    "NBFC":{"activate":["aum","yield","spread","borrowing_mix","alm","gnpa","nnpa","credit_cost","capital_adequacy"],"suppress":["inventory_days","factory_utilization"]},
    "SAAS":{"activate":["arr","nrr","churn","cac","ltv","sales_efficiency","gross_margin","fcf"],"suppress":["inventory_days","factory_utilization","banking_kpis"]},
    "PHARMA":{"activate":["product_mix","geography_mix","filings","approvals","r_and_d","usfda","price_erosion","pipeline"],"suppress":["banking_kpis"]},
    "EPC":{"activate":["order_book","book_to_bill","executable_book","margins","customer_mix","retention_money","working_capital","guarantees"],"suppress":["banking_kpis"]},
    "HOTELS":{"activate":["arr","occupancy","revpar","room_pipeline","ebitda_per_key","leverage"],"suppress":["inventory_days","banking_kpis"]},
    "AIRLINES":{"activate":["ask","rpk","plf","rask","cask","fuel","fleet","lease_liabilities","fx","liquidity"],"suppress":["inventory_days","banking_kpis"]}
}


def detect_sector_adapter(sector: Optional[str], business_tags: Sequence[str]=()) -> Dict[str,Any]:
    txt=((sector or "")+" "+" ".join(business_tags)).upper()
    if "SOLAR" in txt:return {"adapter":"SOLAR_MANUFACTURING_EPC",**SECTOR_ADAPTERS["SOLAR_MANUFACTURING_EPC"]}
    if "BANK" in txt:return {"adapter":"BANK",**SECTOR_ADAPTERS["BANK"]}
    if "NBFC" in txt or "FINANCE" in txt:return {"adapter":"NBFC",**SECTOR_ADAPTERS["NBFC"]}
    if "SAAS" in txt or "SOFTWARE" in txt:return {"adapter":"SAAS",**SECTOR_ADAPTERS["SAAS"]}
    if "PHARMA" in txt:return {"adapter":"PHARMA",**SECTOR_ADAPTERS["PHARMA"]}
    if "EPC" in txt or "CAPITAL GOODS" in txt:return {"adapter":"EPC",**SECTOR_ADAPTERS["EPC"]}
    if "HOTEL" in txt:return {"adapter":"HOTELS",**SECTOR_ADAPTERS["HOTELS"]}
    if "AIRLINE" in txt or "AVIATION" in txt:return {"adapter":"AIRLINES",**SECTOR_ADAPTERS["AIRLINES"]}
    if any(k in txt for k in ["MANUFACTUR","INDUSTRIAL","AUTO","CHEMICAL","CEMENT","METAL"]):return {"adapter":"MANUFACTURING",**SECTOR_ADAPTERS["MANUFACTURING"]}
    return {"adapter":"GENERAL_EQUITY","activate":[],"suppress":[]}

# ---------------------------------------------------------------------------
# Automatic infographic panel planning
# ---------------------------------------------------------------------------

PANEL_FAMILY_MAP={
    "P01_MASTER_DECISION_DASHBOARD":["market","structural","hard_gates","scores"],
    "P02_CANONICAL_NEOWAVE_STRUCTURE":["structural"],
    "P03_WAVE_QUALITY_RULE_INTEGRITY":["wave_quality","technical"],
    "P04_MTF_ALIGNMENT_LEVELS":["technical","structural"],
    "P05_PARTICIPATION_DELIVERY":["participation"],
    "P06_RS_BREAKOUT_AVWAP":["relative_strength","technical","volume"],
    "P07_VOLATILITY_MOMENTUM_FLOW":["technical","volume"],
    "P08_EXECUTION_RISK_GEOMETRY":["execution","risk_geometry"],
    "P09_BUSINESS_INDUSTRY_CAPACITY":["research_business","sector_facts"],
    "P10_FINANCIAL_QUALITY":["financial"],
    "P11_MANAGEMENT_FORENSIC_GOVERNANCE":["research_management","research_forensic"],
    "P12_MACRO_CATALYST_STRESS":["research_macro","research_catalyst","research_stress"],
    "P13_VALUATION_SCENARIOS":["research_valuation","forecast"],
    "P14_CONFLICTS_OUTCOMES_DELTA":["conflicts","outcome","delta"],
    "P15_DERIVATIVES_ORDERFLOW_SHORT":["derivatives","order_flow","slb"],
    "P16_DATA_COVERAGE_LIMITATIONS":["limitations"],
    "P17_SECTOR_INTELLIGENCE":["sector_intelligence"],
    "P18_LATE_STAGE_EXTENSION":["late_stage_extension","technical","volume","structural"]
}


def plan_infographics(families: Mapping[str,Any], unavailable: Mapping[str,str], not_applicable: Sequence[str], max_panels_per_page: int=5) -> Dict[str,Any]:
    eligible=[]; suppressed=[]
    na=set(not_applicable)
    def family_has_values(f):
        if f in unavailable or f in na:return False
        flat=flatten_metrics(families.get(f,{})); return any(v is not None and not (isinstance(v,float) and not math.isfinite(v)) for v in flat.values())
    for panel, reqs in PANEL_FAMILY_MAP.items():
        if panel=="P16_DATA_COVERAGE_LIMITATIONS":
            if unavailable or na: eligible.append({"panel_id":panel,"families":["limitations"]})
            else:suppressed.append({"panel_id":panel,"reason":"NO_LIMITATIONS"})
            continue
        good=[f for f in reqs if family_has_values(f)]
        # structural page allowed with one family; normal pages need one family with meaningful values.
        if good:eligible.append({"panel_id":panel,"families":good})
        else:suppressed.append({"panel_id":panel,"reason":"NO_VALIDATED_CONTENT"})
    pages=[]
    # These are full-density poster panels; each logical panel becomes a page by default.
    for i,p in enumerate(eligible,1):pages.append({"page_number":i,"panels":[p["panel_id"]],"families":p["families"]})
    return {"eligible_panels":eligible,"suppressed_panels":suppressed,"estimated_page_count":len(pages),"page_plan":pages}

# ---------------------------------------------------------------------------
# Acquisition integration
# ---------------------------------------------------------------------------

def load_v116_module():
    if not V116_PATH.exists():raise FileNotFoundError(V116_PATH)
    spec=importlib.util.spec_from_file_location("neowave_v1160",V116_PATH); mod=importlib.util.module_from_spec(spec); import sys; sys.modules["neowave_v1160"]=mod; spec.loader.exec_module(mod); return mod


def acquire_market_data(exchange: str, symbol: str, start: str, end: str, cache_root: str, output_dir: Optional[str], generate_charts: bool=True):
    mod=load_v116_module()
    validator=getattr(mod, "_validate_provider_window", None)
    if validator is not None:
        start, end = validator(start, end)
    eng=mod.NEOWAVEV116MAREInput(cache_root=cache_root)
    return eng.prepare(exchange,symbol,start,end,output_dir=output_dir,generate_charts=generate_charts)


def load_sie_module():
    if not SIE_PATH.exists(): raise FileNotFoundError(SIE_PATH)
    spec=importlib.util.spec_from_file_location("neowave_sie10",SIE_PATH); mod=importlib.util.module_from_spec(spec); import sys; sys.modules["neowave_sie10"]=mod; spec.loader.exec_module(mod); return mod


def compute_sector_intelligence(sector_input: Mapping[str,Any], symbol: str, sector_rs: Optional[Mapping[str,Any]]=None):
    mod=load_sie_module(); return mod.compute_sector_intelligence(sector_input,symbol=symbol,sector_rs=sector_rs or {})


def load_mqg_module():
    if not MQG_PATH.exists(): raise FileNotFoundError(MQG_PATH)
    spec=importlib.util.spec_from_file_location("neowave_mqg10",MQG_PATH); mod=importlib.util.module_from_spec(spec); import sys; sys.modules["neowave_mqg10"]=mod; spec.loader.exec_module(mod); return mod


def load_air2_module():
    if not AIR2_PATH.exists(): raise FileNotFoundError(AIR2_PATH)
    spec=importlib.util.spec_from_file_location("neowave_air21",AIR2_PATH); mod=importlib.util.module_from_spec(spec); import sys; sys.modules["neowave_air21"]=mod; spec.loader.exec_module(mod); return mod

def emergency_infographic_fallback(payload: Mapping[str,Any], output_dir: str, error: str) -> Dict[str,Any]:
    """Dependency-light last-resort SVG so a completed run never silently omits the infographic."""
    outdir=Path(output_dir); outdir.mkdir(parents=True,exist_ok=True)
    path=outdir/"NEOWAVE_MASTER_INFOGRAPHIC_FALLBACK.svg"
    inst=payload.get("instrument") or {}; mqg=payload.get("master_quality_gate") or {}
    import html, hashlib
    symbol=html.escape(f"{inst.get('exchange','')}:{inst.get('symbol','UNKNOWN')}")
    state=html.escape(str(mqg.get("overall_status","UNKNOWN")))
    err=html.escape(str(error)[:500])
    svg=(f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1536" viewBox="0 0 1024 1536">'
         f'<rect width="1024" height="1536" fill="#06111d"/><rect x="32" y="32" width="960" height="1472" rx="12" fill="#0b1b2a" stroke="#25c7ff"/>'
         f'<text x="70" y="120" fill="#25c7ff" font-size="48" font-family="Arial" font-weight="700">$NEOWAVE V4.4</text>'
         f'<text x="70" y="200" fill="white" font-size="40" font-family="Arial" font-weight="700">{symbol}</text>'
         f'<text x="70" y="285" fill="#ffd24a" font-size="28" font-family="Arial">{state}</text>'
         f'<text x="70" y="370" fill="white" font-size="24" font-family="Arial">Emergency infographic fallback active.</text>'
         f'<text x="70" y="420" fill="#9bb3c7" font-size="20" font-family="Arial">No analytical values were invented by this renderer.</text>'
         f'<text x="70" y="500" fill="#ff6b6b" font-size="18" font-family="Arial">{err}</text></svg>')
    path.write_text(svg,encoding="utf-8")
    return {"engine":"AIR-2.1","status":"EMERGENCY_FALLBACK_SVG","primary_artifact":str(path),"fallback_used":True,"error":str(error),"artifacts":[{"path":str(path),"kind":"svg","status":"EMERGENCY_FALLBACK_SVG","sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"bytes":path.stat().st_size}]}


def load_context_module():
    if not CONTEXT_PATH.exists(): raise FileNotFoundError(CONTEXT_PATH)
    spec=importlib.util.spec_from_file_location("neowave_context_autofetch",CONTEXT_PATH); mod=importlib.util.module_from_spec(spec); import sys; sys.modules["neowave_context_autofetch"]=mod; spec.loader.exec_module(mod); return mod


def load_support_module(name: str, path: Path):
    if not path.exists(): raise FileNotFoundError(path)
    spec=importlib.util.spec_from_file_location(name,path); mod=importlib.util.module_from_spec(spec); import sys; sys.modules[name]=mod; spec.loader.exec_module(mod); return mod



def attach_ch5_remaining_holds(base_ch5_audit: Mapping[str, Any], candidates: Any) -> dict:
    """Attach the read-only Chapter 5 source audit; never authorize canonical mutation or Level Lock."""
    mod = load_support_module("neowave_ch5_remaining_holds", CH5_REMAINING_HOLDS_PATH)
    return mod.attach_remaining_holds(base_ch5_audit, candidates)


def chapter5_remaining_holds_summary(ch5_audit: Mapping[str, Any]) -> dict:
    """Expose the Chapter 5 source audit separately from the legacy rule result."""
    candidates = ch5_audit.get("remaining_holds_candidates") or []
    return {
        "engine": ch5_audit.get("remaining_holds_engine", "CH5-REMAINING-HOLDS-1.0"),
        "status": ch5_audit.get("remaining_holds_status", "NO_CANDIDATES"),
        "candidate_count": len(candidates),
        "candidates": candidates,
        "source_parity": ch5_audit.get("chapter5_source_parity"),
        "structural_mutation_allowed": False,
        "canonical_selection_allowed": False,
        "progress_label_mutation_allowed": False,
        "certification_authority": "NONE",
        "final_lock_permitted": False,
    }


# ---------------------------------------------------------------------------
# Full-stack controller
# ---------------------------------------------------------------------------

def ch12_chapter_gate_assessment(ch12: Mapping[str, Any]) -> Dict[str, Any]:
    """Fail-closed CH12 completion contract consumed by full-stack finalization."""
    if not isinstance(ch12, Mapping):
        return {"passed": False, "status": "BLOCKED", "blockers": ["CH12_RESULT_NOT_OBJECT"]}
    status = str(ch12.get("status", "MISSING")).upper()
    if status == "PASS" and ch12.get("final_lock_permitted") is True and ch12.get("candidate_count", 0) == 1:
        return {"passed": True, "status": "PASS", "blockers": []}
    reasons = ch12.get("blocking_reasons")
    blockers = [str(x) for x in reasons] if isinstance(reasons, list) else []
    blockers = ["CH12_SOURCE_TIGHTENING_NOT_PASS", "CH12_STATUS_" + status] + blockers
    if ch12.get("final_lock_permitted") is not True:
        blockers.append("CH12_FINAL_LOCK_PERMISSION_NOT_EXPLICIT_TRUE")
    if ch12.get("candidate_count") != 1:
        blockers.append("CH12_REQUIRES_EXACTLY_ONE_FULLY_EVALUATED_CANDIDATE")
    return {"passed": False, "status": status, "blockers": sorted(set(blockers))}


def ch11_recursive_diagnostic_receipt(raw_result, source_candidate, identity_sha, module_name="CH11"):
    """Create a CH9-consumable CH11 diagnostic receipt with no certification semantics."""
    raw = deepcopy(dict(raw_result)) if isinstance(raw_result, Mapping) else {}
    diagnostic_status = str(raw.get("diagnostic_status", raw.get("status", "UNTESTABLE")) or "UNTESTABLE").upper()
    diagnostic_blockers = list(raw.get("diagnostic_hard_blockers", raw.get("hard_blockers", [])) or [])
    candidate = source_candidate if isinstance(source_candidate, Mapping) else {}
    return {
        "engine": raw.get("engine", module_name),
        "candidate_id": candidate.get("candidate_id"),
        "ch3_ch4_ch5_candidate_identity_sha256": identity_sha,
        "candidate_identity_sha256": identity_sha,
        "status": "DIAGNOSTIC_ONLY",
        "diagnostic_status": diagnostic_status,
        "hard_blockers": [],
        "diagnostic_hard_blockers": diagnostic_blockers,
        "major_failures": list(raw.get("major_failures", [])),
        "input_candidate_sha256": _chapter7_canonical_sha(candidate),
        "result_sha256": _chapter7_canonical_sha(raw),
        "raw_result": deepcopy(raw),
        "binding_authority": "EXACT_INTERNAL_CANDIDATE_INVOCATION_CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED",
        "authorization_mode": "DIAGNOSTIC_ONLY",
        "gate_effect": "DIAGNOSTIC_ONLY",
        "certification_evidence_eligible": False,
        "recursive_certification_evidence": False,
        "final_lock_permitted": False,
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }


def ch11_recursive_diagnostic_failure_receipt(module_name, source_candidate, identity_sha, error):
    """Represent a recursive CH11 engine failure as diagnostic-only, never as a gate failure."""
    candidate = source_candidate if isinstance(source_candidate, Mapping) else {}
    return {
        "engine": str(module_name),
        "candidate_id": candidate.get("candidate_id"),
        "ch3_ch4_ch5_candidate_identity_sha256": identity_sha,
        "candidate_identity_sha256": identity_sha,
        "status": "DIAGNOSTIC_ONLY",
        "diagnostic_status": "FAILED_VALIDATION",
        "hard_blockers": [],
        "diagnostic_hard_blockers": ["ADVANCED_CHAPTER_EXECUTION_EXCEPTION"],
        "error": f"{type(error).__name__}: {str(error)[:400]}",
        "authorization_mode": "DIAGNOSTIC_ONLY",
        "gate_effect": "DIAGNOSTIC_ONLY",
        "certification_evidence_eligible": False,
        "recursive_certification_evidence": False,
        "final_lock_permitted": False,
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }


def ch11_diagnostic_only_envelope(result):
    """Preserve CH11 observations while removing every authorization-bearing field."""
    raw = deepcopy(dict(result)) if isinstance(result, Mapping) else {}
    diagnostic_status = str(raw.get("diagnostic_status", raw.get("status", "UNTESTABLE")) or "UNTESTABLE").upper()
    diagnostic_blockers = list(raw.get("diagnostic_hard_blockers", raw.get("hard_blockers", [])) or [])
    raw.update({
        "status": "DIAGNOSTIC_ONLY",
        "diagnostic_status": diagnostic_status,
        "diagnostic_hard_blockers": diagnostic_blockers,
        "hard_blockers": [],
        "authorization_mode": "DIAGNOSTIC_ONLY",
        "gate_effect": "DIAGNOSTIC_ONLY",
        "certification_evidence_eligible": False,
        "recursive_certification_evidence": False,
        "final_lock_permitted": False,
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    })
    return raw


def ordered_chapter_gate_failures(chapter_gate_objects):
    """Evaluate active gates; CH11 always remains executable, non-authorizing diagnostics.

    CH4 is a required candidate-evidence gate: its explicit candidate_evidence_gate_pass
    must be true and it must have no unresolved blockers/holds. CH4's own
    final_lock_permitted is intentionally always false and is not consulted here.
    All other active certifying chapter gates require explicit final_lock_permitted=True.
    """
    failures=[]
    for gate_name, gate in chapter_gate_objects:
        if gate_name == "CH11_ADVANCED_PROGRESS_LABELS":
            continue
        if not isinstance(gate, Mapping):
            failures.append(str(gate_name))
            continue
        if gate_name == "CH4_INTERMEDIARY_OBSERVATIONS":
            if (gate.get("candidate_evidence_gate_pass") is not True
                    or bool(gate.get("hard_blockers"))
                    or bool(gate.get("certification_holds"))):
                failures.append(gate_name)
        elif gate_name == "CH9_BASIC_NEELY_EXTENSIONS":
            # CH9 is a mandatory evidence gate, not an optional report. An
            # absent/empty payload must fail explicitly even if an upstream
            # adapter accidentally returns a neutral/empty chapter object.
            if (gate.get("required_gate") is not True
                    or gate.get("required_gate_payload_present") is not True
                    or gate.get("required_gate_bypass_permitted") is not False
                    or gate.get("evidence_contract_status") != "EVIDENCE_VERIFIED"
                    or gate.get("final_lock_permitted") is not True):
                failures.append(gate_name)
        elif gate_name == "CH8_COMPLEX_CONSTRUCTION":
            if (gate.get("evidence_bridge_status") != "CONTENT_BOUND"
                    or gate.get("final_lock_permitted") is not True):
                failures.append(gate_name)
        elif gate.get("final_lock_permitted") is not True:
            failures.append(gate_name)
    return failures


def fullstack_run(
    *, exchange: str, symbol: str, output_dir: str,
    frames: Optional[Mapping[str,pd.DataFrame]]=None, manifest: Optional[Mapping[str,Any]]=None,
    range_ohlc_frames: Optional[Mapping[str,pd.DataFrame]]=None,
    range_ohlc_binding: Optional[Mapping[str,Any]]=None,
    range_ohlc_verification: Optional[Mapping[str,Any]]=None,
    structural_state: Optional[Mapping[str,Any]]=None,
    sde_evidence: Optional[Mapping[str,Any]]=None,
    delivery_df: Optional[pd.DataFrame]=None,
    benchmark_df: Optional[pd.DataFrame]=None,
    sector_benchmark_df: Optional[pd.DataFrame]=None,
    sector_intelligence_input: Optional[Mapping[str,Any]]=None,
    financials: Optional[Any]=None,
    research_facts: Optional[Mapping[str,Any]]=None,
    sector: Optional[str]=None,
    business_tags: Sequence[str]=(),
    position_value_inr: Optional[float]=None,
    derivatives: Optional[Mapping[str,Any]]=None,
    order_flow: Optional[Mapping[str,Any]]=None,
    slb: Optional[Mapping[str,Any]]=None,
    prior_lock_id: Optional[str]=None,
    auto_context: bool=False,
    context_cache_root: str=".neowave_context_cache",
    render_infographic: bool=True,
) -> Dict[str,Any]:
    # Runtime boundary owns defensive copies of caller-provided mutable mappings.
    # Structural state is particularly sensitive: no chapter/helper may mutate the
    # caller's canonical object in-place during streaming or certification.
    outdir=Path(output_dir); outdir.mkdir(parents=True,exist_ok=True)
    frames=dict(frames or {})
    research_facts=deepcopy(dict(research_facts or {}))
    manifest=deepcopy(dict(manifest or {}))
    structural_state=deepcopy(dict(structural_state or {}))
    sde_evidence=deepcopy(dict(sde_evidence or {}))

    # Native CH2 one-price SDE discovery and range-dependent market analysis are
    # separate input channels. For a successful native SDE result, all subsequent
    # engines that read `frames` must receive only the independently verified,
    # cutoff-admitted OHLC range channel. The original all-row source snapshot is
    # preserved separately inside the channel binding/artifact; no candle is ever
    # reconstructed from an analytical one-price point.
    native_ch2_sde = (isinstance(sde_evidence, Mapping) and sde_evidence.get("status") == "PASS" and
                      sde_evidence.get("price_input_contract") == "CH2_ONE_PRICE_PER_TIME_UNIT_1_0" and
                      sde_evidence.get("discovery_input_type") == "NATIVE_ONE_PRICE_POINT_VECTOR")
    if not native_ch2_sde:
        raise RuntimeError("V4_14_CH2_REQUIRED_INGRESS_GATE_NO_RAW_OHLC_FALLBACK")
    guard_mod = load_support_module("neowave_v414_sde_ch2_guard", HERE / "NEOWAVE_V4_17_GUARDRAILS.py")
    guard_mod.assert_sde_boundary(sde_evidence)
    if (range_ohlc_frames is None) != (range_ohlc_binding is None):
        raise RuntimeError("V4_14_RANGE_OHLC_CHANNEL_FRAMES_AND_BINDING_MUST_BE_SUPPLIED_TOGETHER")
    range_ohlc_runtime_receipt = None
    if native_ch2_sde:
        if not isinstance(range_ohlc_frames, Mapping) or not isinstance(range_ohlc_binding, Mapping):
            raise RuntimeError("V4_14_NATIVE_CH2_SDE_REQUIRES_SEPARATE_RAW_OHLC_RANGE_CHANNEL")
        if range_ohlc_verification is not None and range_ohlc_verification.get("status") != "PASS":
            raise RuntimeError("V4_14_CALLER_RANGE_OHLC_PREFLIGHT_NOT_PASS")
        range_mod = load_support_module("neowave_ch2_raw_ohlc_range_channel_runtime", CH2_RANGE_OHLC_CHANNEL_PATH)
        _range_cutoff = manifest.get("analysis_cutoff") or manifest.get("latest_completed_bar")
        if not _range_cutoff:
            raise RuntimeError("V4_14_RANGE_OHLC_CHANNEL_IMMUTABLE_CUTOFF_REQUIRED")
        range_verification = range_mod.verify_raw_ohlc_range_channel(
            range_ohlc_frames, range_ohlc_binding, exchange=exchange, symbol=symbol,
            analysis_cutoff=_range_cutoff,
            ch2_receipt_sha256=sde_evidence.get("ch2_receipt_sha256"),
        )
        if range_verification.get("status") != "PASS":
            raise RuntimeError("V4_14_RANGE_OHLC_CHANNEL_VERIFICATION_FAILED:" + ";".join(range_verification.get("errors") or []))
        _sde_provenance = _assert_range_channel_instrument_provenance_match(sde_evidence, range_ohlc_binding)
        # From here onward, every existing OHLC/range engine sees the separately
        # admitted OHLC frame copies. SDE's one-price vector is retained only in
        # sde_evidence and never substituted into this range-data argument.
        frames = {str(tf).upper(): frame.copy(deep=True).reset_index(drop=True)
                  for tf, frame in range_ohlc_frames.items() if isinstance(frame, pd.DataFrame)}
        range_ohlc_runtime_receipt = {
            "status": "PASS_CONTENT_BOUND_ONLY",
            "schema": range_ohlc_binding.get("schema"),
            "channel_sha256": range_ohlc_binding.get("channel_sha256"),
            "ch2_receipt_sha256": range_ohlc_binding.get("ch2_receipt_sha256"),
            "verification": range_verification,
            "source_row_count_by_timeframe": {tf: int(row.get("source_row_count", 0)) for tf, row in (range_ohlc_binding.get("source_frames") or {}).items()},
            "range_engine_row_count_by_timeframe": {tf: int(len(frame)) for tf, frame in frames.items()},
            "range_engine_frame_sha256_by_timeframe": {tf: range_mod.dataframe_sha256(frame) for tf, frame in frames.items()},
            "input_separation": "SDE_RECEIVES_CH2_ONE_PRICE_VECTOR; RANGE_ENGINES_RECEIVE_SEPARATE_ADMITTED_RAW_OHLC",
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False,
        }
        atomic_json(outdir / "RANGE_OHLC_ENGINE_INPUT_VERIFICATION.json", range_ohlc_runtime_receipt)
    elif range_ohlc_frames is not None:
        # A supplied channel is always verified even when the caller is running
        # a legacy or blocked SDE diagnostic. It must not silently replace frames
        # unless the SDE result identifies the governed native CH2 input contract.
        range_mod = load_support_module("neowave_ch2_raw_ohlc_range_channel_runtime", CH2_RANGE_OHLC_CHANNEL_PATH)
        _range_cutoff = (manifest or {}).get("analysis_cutoff") or (manifest or {}).get("latest_completed_bar")
        range_verification = range_mod.verify_raw_ohlc_range_channel(
            range_ohlc_frames, range_ohlc_binding, exchange=exchange, symbol=symbol,
            analysis_cutoff=_range_cutoff, ch2_receipt_sha256=sde_evidence.get("ch2_receipt_sha256"),
        )
        if range_verification.get("status") != "PASS":
            raise RuntimeError("V4_14_OPTIONAL_RANGE_OHLC_CHANNEL_VERIFICATION_FAILED:" + ";".join(range_verification.get("errors") or []))
        range_ohlc_runtime_receipt = {"status": "PASS_CONTENT_BOUND_ONLY", "schema": range_ohlc_binding.get("schema"),
                                      "channel_sha256": range_ohlc_binding.get("channel_sha256"),
                                      "verification": range_verification,
                                      "provider_authenticated": False, "canonical_selection": None,
                                      "certification_authority": "NONE", "final_lock_permitted": False,
                                      "structural_mutation_allowed": False}
        atomic_json(outdir / "RANGE_OHLC_ENGINE_INPUT_VERIFICATION.json", range_ohlc_runtime_receipt)

    sector_intelligence_input=deepcopy(dict(sector_intelligence_input or {}))
    derivatives=deepcopy(dict(derivatives or {}))
    order_flow=deepcopy(dict(order_flow or {}))
    slb=deepcopy(dict(slb or {}))
    daily=canonical_ohlcv(frames.get("1D",pd.DataFrame()))
    current_price=safe_float(daily["Close"].iloc[-1]) if not daily.empty else None

    # Forecast-first plane executes before chapter/certification gates. It consumes
    # OHLC plus one immutable cutoff only; CH3-CH12 / SCG / NRVE / MQG permissions
    # are attached later as telemetry and cannot gate forecast emission.
    forecast_first_mod=None
    try:
        forecast_first_mod=load_support_module("neowave_forecast_first_runtime",FORECAST_FIRST_PATH)
        _forecast_cutoff=(manifest or {}).get("analysis_cutoff") or (manifest or {}).get("latest_completed_bar")
        if not _forecast_cutoff and not daily.empty:
            _forecast_cutoff=str(daily["Timestamp"].iloc[-1])
        forecast_first_plane=forecast_first_mod.build_forecast_first_plane(
            frames=frames, analysis_cutoff=_forecast_cutoff, exchange=exchange)
        forecast_first_validation=forecast_first_mod.validate_forecast_first_plane(forecast_first_plane)
        forecast_first_plane["cutoff_provenance"] = {
            "source": "MANIFEST_ANALYSIS_CUTOFF" if (manifest or {}).get("analysis_cutoff") else ("MANIFEST_LATEST_COMPLETED_BAR" if (manifest or {}).get("latest_completed_bar") else ("LATEST_DAILY_FRAME_TIMESTAMP_DERIVED_UNVERIFIED" if not daily.empty else "MISSING")),
            "immutable": True,
            "future_rows_admitted": 0,
        }
        # Reseal after adding runtime-level cutoff and validation metadata.
        forecast_first_plane.pop("forecast_plane_sha256",None)
        forecast_first_plane["forecast_plane_sha256"] = forecast_first_mod._sha256_obj(forecast_first_plane)
    except Exception as exc:
        forecast_first_plane={
            "engine":"NEOWAVE-FORECAST-FIRST-PLANE-1.0-CERTIFICATION-INDEPENDENT",
            "status":"BLOCKED_FORECAST_PLANE_RUNTIME_ERROR",
            "authority":"PROVISIONAL_FORECAST_EVIDENCE_ONLY",
            "analysis_cutoff":(manifest or {}).get("analysis_cutoff"),
            "error":f"{type(exc).__name__}: {exc}",
            "timeframes":[],
            "certification_independence":{"independent_of_ch3_ch12_pass":True,"independent_of_scg_nrve_mqg_permission":True,"required_certification_gates":[],"certification_effect":"NONE","level_lock_effect":"NONE"},
            "structural_mutation_allowed":False,"final_lock_permitted":False,
        }
    atomic_json(outdir/"FORECAST_FIRST_PLANE.json",forecast_first_plane)
    context_manifest={}
    if auto_context and not daily.empty:
        try:
            cae=load_context_module()
            ctx=cae.autofetch_context(exchange,symbol,daily,sector=sector,sector_intelligence_input=sector_intelligence_input,delivery_df=delivery_df,benchmark_df=benchmark_df,sector_benchmark_df=sector_benchmark_df,order_flow=order_flow,cache_root=context_cache_root)
            delivery_df=ctx.get("delivery_df",delivery_df); benchmark_df=ctx.get("benchmark_df",benchmark_df); sector_benchmark_df=ctx.get("sector_benchmark_df",sector_benchmark_df); context_manifest=ctx.get("manifest",{})
            # Persist auto-acquired supporting evidence for provenance/audit.
            for _df,_fn in [
                (delivery_df,"DELIVERY_AUTOFETCH.csv"),
                (benchmark_df,"MARKET_BENCHMARK_AUTOFETCH.csv"),
                (sector_benchmark_df,"SECTOR_BENCHMARK_AUTOFETCH.csv"),
            ]:
                if isinstance(_df,pd.DataFrame) and not _df.empty:
                    _df.to_csv(outdir/_fn,index=False)
        except Exception as exc:
            context_manifest={"engine":"CAE-1.0","status":"FAILED","error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
    # V3.8 deterministic evidence layer. These modules are evidence/certification only and never assign wave labels.
    try:
        dsee_full=load_support_module("neowave_dsee10",DSEE_PATH).analyze(frames)
    except Exception as exc:
        dsee_full={"engine":"DSEE-1.0","status":"BLOCKED","error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
    try:
        nrve_v2=load_support_module("neowave_nrve20_runtime",NRVE_PATH).verify(structural_state or {})
    except Exception as exc:
        nrve_v2={"engine":"NRVE-2.0","status":"FAILED_VALIDATION","mismatches":[],"hard_major_unverified":[],"error":f"{type(exc).__name__}: {exc}","final_numeric_certification_permitted":False}
    try:
        tpp=load_support_module("neowave_tpp10",TPP_PATH).analyze(structural_state or {})
    except Exception as exc:
        tpp={"engine":"TPP-1.0","status":"FAILED_VALIDATION","binding_failures":[],"error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
    try:
        ppc=load_support_module("neowave_ppc10",PPC_PATH).evaluate(structural_state or {},frames)
    except Exception as exc:
        ppc={"engine":"PPC-1.0","status":"FAILED_VALIDATION","confirmed":False,"error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
    try:
        msa=load_support_module("neowave_msa10",MSA_PATH).evaluate(structural_state or {})
    except Exception as exc:
        msa={"engine":"MSA-1.0","status":"FAILED_VALIDATION","error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
    try:
        dg=load_support_module("neowave_dg10",DG_PATH).evaluate(structural_state or {},dsee_full,nrve_v2,tpp,ppc)
    except Exception as exc:
        dg={"engine":"DG-1.0","status":"BLOCKED","final_lock_permitted":False,"blockers":["DETERMINISM_GATE_RUNTIME_FAILURE"],"error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}

    # Chapter 3 Preliminary Analysis is the source-level structural foundation between
    # General Concepts and Chapter 4. DSEE/NRVE may precompute supporting evidence,
    # but the Chapter-3 gate is the authoritative source-logic certification layer.
    try:
        ch3_mod=load_support_module("neowave_ch3pa20",CH3_PATH)
        ch3_input=dict((structural_state or {}).get("chapter3_input") or {})
        if not ch3_input:
            ch3_input={
                "timeframes":list(frames.keys()),
                "monowaves":(structural_state or {}).get("monowaves",[]),
                "action_classification":(structural_state or {}).get("action_classification",{}),
                "neutrality":(structural_state or {}).get("neutrality",{}),
                "chronology":(structural_state or {}).get("chronology",{}),
                "observation":(structural_state or {}).get("observation",{}),
                "retracement":(structural_state or {}).get("retracement",{}),
                "rule_identifier_transformation":(structural_state or {}).get("rule_identifier_transformation",{}),
                "pre_constructive":(structural_state or {}).get("pre_constructive",{}),
                "position_indicators":(structural_state or {}).get("position_indicators",{}),
                "pattern_isolation":(structural_state or {}).get("pattern_isolation",{}),
                "special_compaction":(structural_state or {}).get("special_compaction",{}),
            }
        ch3=ch3_mod.evaluate_ch3(data=ch3_input,structural_state=structural_state or {},policy={"timeframes":list(frames.keys())})
        if not ch3.get("final_lock_permitted"):
            dg=dict(dg);dg["status"]="BLOCKED";dg["final_lock_permitted"]=False;dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH3_PRELIMINARY_ANALYSIS_GATE"]+list(ch3.get("hard_blockers",[]))+list(ch3.get("certification_holds",[]))))
    except Exception as exc:
        ch3={"engine":"CH3-PA-2.0","status":"FAILED_VALIDATION","hard_blockers":["CH3_ENGINE_RUNTIME_FAILURE"],"certification_holds":[],"final_lock_permitted":False,"structural_mutation_allowed":False,"error":f"{type(exc).__name__}: {exc}"}
        dg=dict(dg);dg["status"]="BLOCKED";dg["final_lock_permitted"]=False;dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH3_ENGINE_RUNTIME_FAILURE"]))

    # NEOWAVE structural-class skill: classify completed 3/5-segment groups
    # before CH4. This is evidence/classification only; it cannot mutate the
    # canonical structural state or certify a pattern subtype.
    try:
        classify_mod=load_support_module("neowave_skill_classify",CLASSIFY_PATH)
        _class_candidates=(structural_state or {}).get("pattern_candidates") or (structural_state or {}).get("candidates") or (structural_state or {}).get("scenarios") or []
        if isinstance(_class_candidates, Mapping):
            _class_candidates=[_class_candidates]
        _class_candidates=[c for c in _class_candidates if isinstance(c, Mapping) and len(c.get("legs") or c.get("waves") or []) in (3,5)]
        neely_classification=classify_mod.classify_candidates(_class_candidates) if _class_candidates else {
            "engine":classify_mod.ENGINE_VERSION,
            "certification_authority":classify_mod.CERTIFICATION_AUTHORITY,
            "candidate_count":0,"candidates":[],
            "structural_mutation_allowed":False,"certifying":False,
            "class_counts":{"IMPULSIVE":0,"CORRECTIVE":0,"INDETERMINATE":0},
            "status":"INSUFFICIENT_COMPLETED_GROUPS",
        }
    except Exception as exc:
        neely_classification={
            "engine":"NEOWAVE-SKILL-IMPULSE-CORRECTIVE-1.0",
            "status":"BLOCKED",
            "candidate_count":0,"candidates":[],
            "structural_mutation_allowed":False,"certifying":False,
            "error":f"{type(exc).__name__}: {exc}",
        }

    # Shared CH3→CH4→CH5 recursive handoff state. Initialize outside the try
    # block so CH5 can fail closed when CH4 preparation itself failed.
    _ch3_recursive_outputs = None
    _ch3_handoff_trace = {"engine":"CH4-CH3-HANDOFF-BRIDGE-1.0","status":"NOT_SUPPLIED",
                          "candidate_count":0,"candidates":[],"timeframes":{}}

    # V4.9 Chapter-4 Intermediary Observations. This gate validates polywave
    # grouping, Structure-Series matching, Similarity & Balance, round-based
    # compaction/reassessment, and the Zigzag DETOUR test.
    try:
        ch4_mod=load_support_module("neowave_ch4io10",CH4_PATH)
        _ss4=structural_state or {}
        _cands4=_ss4.get("pattern_candidates") or _ss4.get("candidates") or _ss4.get("scenarios") or []
        if not _cands4 and _ss4.get("pattern_family"): _cands4=[_ss4]
        if isinstance(_cands4, Mapping): _cands4=[_cands4]
        elif not isinstance(_cands4,(list,tuple)): _cands4=[_cands4]
        _ch4_external_rejections=[]
        _ch4_valid=[]
        for _ix,_raw_candidate in enumerate(_cands4):
            if isinstance(_raw_candidate,Mapping):
                _ch4_valid.append(deepcopy(_raw_candidate))
            else:
                _ch4_external_rejections.append({"code":"V414_CH4_EXTERNAL_CANDIDATE_NOT_OBJECT",
                    "input_index":_ix,"candidate_type":type(_raw_candidate).__name__,
                    "candidate_repr":repr(_raw_candidate)[:240],"status":"REJECTED_BRANCH_PRESERVED"})
        _cands4=_ch4_valid
        # CH3 recursive handoffs are consumed timeframe-by-timeframe. A single
        # flat monowave list is never copied to every timeframe.
        _ch3_recursive_outputs = _ss4.get("chapter3_recursive_outputs")
        _ch3_mw_by_tf = _ss4.get("chapter3_monowaves_by_timeframe")
        _ch3_handoff_trace = {"engine":"CH4-CH3-HANDOFF-BRIDGE-1.4-TIMEFRAME-SCOPED-IDENTITY","status":"NOT_SUPPLIED","candidate_count":0,"candidates":[],"timeframes":{},"rejected":[]}
        if not isinstance(_ch3_recursive_outputs, Mapping) and isinstance(_ch3_mw_by_tf, Mapping):
            _recursive_mod = load_support_module("neowave_ch3_recursive_for_ch4", HERE / "current_layer" / "neowave_ch3_recursive_pipeline.py")
            _ch3_recursive_outputs = {}
            for _tf, _tf_payload in sorted(_ch3_mw_by_tf.items(), key=lambda x:str(x[0])):
                if not isinstance(_tf_payload, Mapping) or not isinstance(_tf_payload.get("monowaves"), list):
                    _ch3_recursive_outputs[str(_tf)] = {"status":"INVALID_TIMEFRAME_MONOWAVE_PAYLOAD"}
                    continue
                _tf_waves = _tf_payload["monowaves"]
                _computed = _recursive_mod.run_ch3_recursive_pipeline(
                    monowaves=_tf_waves, timeframe=str(_tf),
                    as_of=_tf_payload.get("as_of", _ss4.get("as_of", (manifest or {}).get("analysis_cutoff") if isinstance(manifest, Mapping) else None)),
                    pattern_isolation_waves=_tf_waves,
                    compacted_pattern_special_cases=_tf_payload.get("compacted_pattern_special_cases"))
                _ch3_recursive_outputs[str(_tf)] = _computed
        if isinstance(_ch3_recursive_outputs, Mapping):
            _bridge_mod = load_support_module("neowave_ch4_ch3_handoff_bridge", HERE / "NEOWAVE_CH4_CH3_HANDOFF_BRIDGE_V1.py")
            _ch3_handoff_trace = _bridge_mod.build_evaluator_candidates(_ch3_recursive_outputs)
            _bridge_candidates = deepcopy(_ch3_handoff_trace.get("candidates") or [])
            if _bridge_candidates:
                try:
                    _bridge_classification = classify_mod.classify_candidates(_bridge_candidates)
                    _bridge_class_by_id = {str(x.get("candidate_id")):x for x in (_bridge_classification.get("candidates") or []) if isinstance(x,Mapping)}
                    for _bridge_candidate in _bridge_candidates:
                        _bcid = str(_bridge_candidate.get("candidate_id"))
                        if _bcid in _bridge_class_by_id:
                            _bridge_candidate["neely_impulse_corrective_classification"] = deepcopy(_bridge_class_by_id[_bcid])
                except Exception as _bridge_exc:
                    for _bridge_candidate in _bridge_candidates:
                        _bridge_candidate["neely_impulse_corrective_classification"] = {"wave_class":"INDETERMINATE","certification":"INSUFFICIENT","error":f"{type(_bridge_exc).__name__}: {_bridge_exc}"}
            _cands4.extend(_bridge_candidates)
        # Attach classifier output to CH4 input candidates only. The canonical
        # structural_state is not mutated.
        _class_by_id={str(x.get("candidate_id")):x for x in (neely_classification.get("candidates") or []) if isinstance(x, Mapping)}
        for _c in _cands4:
            _cid=str(_c.get("candidate_id"))
            if _cid in _class_by_id:
                _c["neely_impulse_corrective_classification"]=deepcopy(_class_by_id[_cid])
        ch4=ch4_mod.evaluate_candidates(_cands4) if _cands4 else {"engine":"CH4-IO-2.3-SOURCE-EXACT-NONSTANDARD-AND-DETOUR","status":"NO_STRUCTURED_CANDIDATES","candidate_count":0,"hard_blockers":[],"certification_holds":[],"final_lock_permitted":False,"structural_mutation_allowed":False}
        _ch4_all_rejections = list(_ch3_handoff_trace.get("rejected",[])) + _ch4_external_rejections
        ch4["rejected"] = list(ch4.get("rejected",[])) + _ch4_all_rejections
        # A valid subset never silently substitutes for malformed/missing CH3
        # grouping branches. Preserve the rows and mark the candidate-set gate partial.
        ch4['candidate_evidence_gate_pass'] = ch4.get('status') == 'PASS' and not _ch4_all_rejections
        if _ch4_all_rejections:
            ch4['status'] = 'PARTIAL_CANDIDATE_EVALUATION'
            ch4['certification_holds'] = list(ch4.get('certification_holds',[])) + [
                {'code':'CH4_CH3_HANDOFF_REJECTION_REQUIRES_RECONCILIATION','input_index':x.get('input_index'),
                 'timeframe':x.get('timeframe'),'origin':x.get('origin'),'status':x.get('status')}
                for x in _ch4_all_rejections]
        ch4['final_lock_permitted'] = False
        ch4['final_lock_grant_authority'] = False
        ch4['final_lock_veto_authority'] = False
        ch4['certification_authority'] = 'NONE' 
        ch4["certification_holds"] = list(ch4.get("certification_holds",[])) + [
            {"code":x["code"],"input_index":x["input_index"],"status":x["status"]} for x in _ch4_external_rejections]
        if _ch4_external_rejections:
            ch4["status"] = "PARTIAL_CANDIDATE_EVALUATION"
            ch4['candidate_evidence_gate_pass'] = False
        ch4["ch3_handoff_bridge"] = {k:v for k,v in _ch3_handoff_trace.items() if k != "candidates"}
        ch4["candidate_provenance"] = [c.get("ch3_handoff_provenance") for c in ch4.get("candidates",[]) if isinstance(c,Mapping) and c.get("ch3_handoff_provenance")]
        if ch4.get("hard_blockers") or ch4.get("certification_holds") or ch4.get('candidate_evidence_gate_pass') is not True:
            dg=dict(dg);dg["status"]="BLOCKED";dg["final_lock_permitted"]=False;dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH4_INTERMEDIARY_OBSERVATIONS_GATE"]))
    except Exception as exc:
        ch4={"engine":"CH4-IO-2.3-SOURCE-EXACT-NONSTANDARD-AND-DETOUR","status":"FAILED_VALIDATION","hard_blockers":["CH4_ENGINE_RUNTIME_FAILURE"],"certification_holds":[],"final_lock_permitted":False,"structural_mutation_allowed":False,"error":f"{type(exc).__name__}: {exc}"}
        dg=dict(dg);dg["status"]="BLOCKED";dg["final_lock_permitted"]=False;dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH4_ENGINE_RUNTIME_FAILURE"]))

    # V4.8 Chapter-5 Central Considerations. The V4.14 gate now consumes
    # CH3→CH4 candidate branches and replays all three specialist engines
    # against the same immutable timeframe wave and pivot ledgers.
    try:
        ch5_mod=load_support_module("neowave_ch5cc10",CH5_PATH)
        _ss5=structural_state or {}
        _external_ch5=_ss5.get("pattern_candidates") or _ss5.get("candidates") or _ss5.get("scenarios") or []
        if not _external_ch5 and _ss5.get("pattern_family"):
            _external_ch5=[_ss5]
        if isinstance(_external_ch5, Mapping):
            _external_ch5=[_external_ch5]
        elif not isinstance(_external_ch5,(list,tuple)):
            _external_ch5=[_external_ch5]
        _external_ch5_rejections=[]
        _external_ch5_valid=[]
        for _ix,_raw_candidate in enumerate(_external_ch5):
            if isinstance(_raw_candidate,Mapping):
                _external_ch5_valid.append(deepcopy(_raw_candidate))
            else:
                _external_ch5_rejections.append({"code":"V414_CH5_EXTERNAL_CANDIDATE_NOT_OBJECT",
                    "input_index":_ix,"candidate_type":type(_raw_candidate).__name__,
                    "candidate_repr":repr(_raw_candidate)[:240],"status":"REJECTED_BRANCH_PRESERVED"})
        _external_ch5=_external_ch5_valid

        if isinstance(_ch3_recursive_outputs, Mapping):
            _ch5_bridge_mod=load_support_module("neowave_ch5_fullstack_evidence_bridge",CH5_FULLSTACK_BRIDGE_PATH)
            _expected_ch5_cutoff=(manifest or {}).get("analysis_cutoff") if isinstance(manifest, Mapping) else None
            ch5_specialist_bridge=_ch5_bridge_mod.build_specialist_evidence(_ch3_recursive_outputs,_ch3_handoff_trace,
                                                                              expected_cutoff=_expected_ch5_cutoff,
                                                                              csea_state=structural_state if isinstance(structural_state, Mapping) and isinstance(structural_state.get("pattern_candidates"), list) else None)
        else:
            ch5_specialist_bridge={
                "engine":"CH5-FULLSTACK-EVIDENCE-BRIDGE-1.0-IMMUTABLE-CH3-CH4-LINEAGE",
                "status":"NOT_SUPPLIED","candidate_count":0,"candidates":[],
                "hard_blockers":[],"certification_holds":[{"code":"CH5_CH3_RECURSIVE_OUTPUTS_NOT_SUPPLIED"}],
                "canonical_selection":"NONE","structural_mutation_allowed":False,
                "final_lock_permitted":False,"certification_authority":"NONE"}

        # Convert every immutable CH3/CH4 branch into the central CH5 schema.
        # No branches are ranked, selected or removed here.
        _ch3_ch5_candidates=[]
        _specialist_by_identity={}
        for _row in (ch5_specialist_bridge.get("candidates") or []):
            if not isinstance(_row, Mapping):
                continue
            _cid=str(_row.get("candidate_id") or "")
            _identity=_row.get("immutable_identity") if isinstance(_row.get("immutable_identity"),Mapping) else {}
            _pivots=list(_identity.get("pivot_ledger") or [])
            _series=str(_row.get("structure_series_name") or "").upper()
            _family={"IMPULSION":"IMPULSE","TERMINAL":"TERMINAL","FLAT":"FLAT","ZIGZAG":"ZIGZAG","TRIANGLE":"TRIANGLE"}.get(_series,_series)
            _lengths=[]
            for _i in range(len(_pivots)-1):
                _p0=_pivots[_i].get("price"); _p1=_pivots[_i+1].get("price")
                if _p0 is None or _p1 is None:
                    _lengths=[]; break
                _lengths.append(abs(float(_p1)-float(_p0)))
            _candidate={
                "candidate_id":_cid,"pattern_family":_family,"pattern_complete":False,
                "candidate_origin":"CH3_CH4_CH5_SPECIALIST_BRANCH",
                "source_structure_series_name":_series,
                "alternative_set_id":_row.get("alternative_set_id",_identity.get("alternative_set_id")),
                "alternative_label":_row.get("alternative_label",_identity.get("alternative_label")),
                "endpoints":deepcopy(_pivots),"legs":deepcopy((_row.get("construction") or {}).get("source_ch4_candidate",{}).get("wave_segments") or []),
                "wave_lengths":_lengths,
                "chapter5_immutable_identity_sha256":_row.get("immutable_identity_sha256"),
                "chapter5_specialist_evidence":deepcopy(dict(_row)),
                "ch3_handoff_provenance":deepcopy(_row.get("ch3_handoff_provenance")),
                "ch3_ch4_ch5_candidate_identity":deepcopy(_row.get("ch3_ch4_ch5_candidate_identity")),
                "ch3_ch4_ch5_candidate_identity_sha256":_row.get("ch3_ch4_ch5_candidate_identity_sha256"),
                "structural_mutation_allowed":False,
            }
            if len(_lengths) != len(_pivots)-1:
                _candidate["wave_lengths"]={"evidence_status":"INCOMPLETE_ENDPOINT_PRICE_LEDGER"}
            _ch3_ch5_candidates.append(_candidate)

        # Expand every CSEA alternative into its own CH3-CH4-CH5-bound branch.
        # The complete CSEA alternative set remains embedded in every branch;
        # this adds a branch-specific exact envelope rather than selecting one.
        _csea_rows_by_sha={}
        _csea_state_rows=(structural_state.get("pattern_candidates") if isinstance(structural_state,Mapping) else None)
        if isinstance(_csea_state_rows,list):
            for _csea_row in _csea_state_rows:
                if not isinstance(_csea_row,Mapping):
                    continue
                _csea_env=_csea_row.get("csea_candidate_evidence_envelope")
                _csea_sha=_csea_row.get("csea_candidate_evidence_envelope_sha256")
                if isinstance(_csea_env,Mapping) and _chapter7_valid_sha(_csea_sha) and _chapter7_canonical_sha(_csea_env)==_csea_sha:
                    _csea_rows_by_sha.setdefault(str(_csea_sha),[]).append(deepcopy(dict(_csea_row)))
        _expanded_ch3_ch5=[]
        _consumed_csea_envelope_shas=set()
        for _base_candidate in _ch3_ch5_candidates:
            _base_identity=_base_candidate.get("ch3_ch4_ch5_candidate_identity")
            _base_ch3=_base_identity.get("ch3") if isinstance(_base_identity,Mapping) else None
            _csea_set=_base_ch3.get("csea_alternative_set_envelope") if isinstance(_base_ch3,Mapping) else None
            _alternatives=_csea_set.get("alternatives") if isinstance(_csea_set,Mapping) else None
            if not isinstance(_alternatives,list) or not _alternatives:
                _base_copy=deepcopy(_base_candidate)
                _expanded_ch3_ch5.append(_base_copy)
                _base_key=(str(_base_copy.get("chapter5_immutable_identity_sha256") or ""),
                           str(_base_copy.get("ch3_ch4_ch5_candidate_identity_sha256") or ""))
                _base_specialist=_base_copy.get("chapter5_specialist_evidence")
                if isinstance(_base_specialist,Mapping):
                    _specialist_by_identity[_base_key]=deepcopy(dict(_base_specialist))
                continue
            for _alt in _alternatives:
                if not isinstance(_alt,Mapping) or not isinstance(_alt.get("evidence_envelope"),Mapping):
                    # Keep malformed alternatives as explicit unbound branches.
                    _hold=deepcopy(_base_candidate)
                    _hold["candidate_origin"]="CSEA_ALTERNATIVE_MALFORMED_PRESERVED"
                    _hold["csea_alternative_binding_status"]="UNBOUND_MALFORMED_ALTERNATIVE"
                    _expanded_ch3_ch5.append(_hold)
                    continue
                _alt_env=deepcopy(dict(_alt["evidence_envelope"]))
                _alt_sha=str(_alt.get("evidence_envelope_sha256") or "")
                if not _chapter7_valid_sha(_alt_sha) or _chapter7_canonical_sha(_alt_env)!=_alt_sha:
                    _hold=deepcopy(_base_candidate)
                    _hold["candidate_origin"]="CSEA_ALTERNATIVE_HASH_INVALID_PRESERVED"
                    _hold["csea_alternative_binding_status"]="UNBOUND_HASH_INVALID"
                    _expanded_ch3_ch5.append(_hold)
                    continue
                _clone=deepcopy(_base_candidate)
                _new_id=str(_alt.get("candidate_id") or "")
                if not _new_id:
                    _clone["candidate_origin"]="CSEA_ALTERNATIVE_ID_MISSING_PRESERVED"
                    _clone["csea_alternative_binding_status"]="UNBOUND_CANDIDATE_ID_MISSING"
                    _expanded_ch3_ch5.append(_clone)
                    continue
                _new_identity=deepcopy(dict(_base_identity))
                _new_identity["candidate_id"]=_new_id
                _new_ch3=deepcopy(dict(_new_identity.get("ch3") or {}))
                _new_ch3["csea_candidate_evidence_envelope"]=_alt_env
                _new_ch3["csea_candidate_evidence_envelope_sha256"]=_alt_sha
                _new_ch3["csea_candidate_family_hypothesis"]=_alt.get("pattern_family")
                _new_identity["ch3"]=_new_ch3
                _new_identity_sha=_chapter7_canonical_sha(_new_identity)
                _clone.update({
                    "candidate_id":_new_id,
                    "pattern_family":_alt.get("pattern_family"),
                    "candidate_origin":"CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE",
                    "csea_candidate_evidence_envelope":deepcopy(_alt_env),
                    "csea_candidate_evidence_envelope_sha256":_alt_sha,
                    "csea_alternative_binding_status":"BOUND_EXACT_CSEA_ENVELOPE",
                    "ch3_ch4_ch5_candidate_identity":_new_identity,
                    "ch3_ch4_ch5_candidate_identity_sha256":_new_identity_sha,
                })
                _specialist_copy=deepcopy(dict(_clone.get("chapter5_specialist_evidence") or {}))
                _specialist_copy["candidate_id"]=_new_id
                _specialist_copy["csea_candidate_evidence_envelope"]=deepcopy(_alt_env)
                _specialist_copy["csea_candidate_evidence_envelope_sha256"]=_alt_sha
                _specialist_copy["ch3_ch4_ch5_candidate_identity"]=_new_identity
                _specialist_copy["ch3_ch4_ch5_candidate_identity_sha256"]=_new_identity_sha
                _clone["chapter5_specialist_evidence"]=_specialist_copy
                _expanded_ch3_ch5.append(_clone)
                _consumed_csea_envelope_shas.add(_alt_sha)
                _specialist_key=(str(_clone.get("chapter5_immutable_identity_sha256") or ""),str(_new_identity_sha))
                _specialist_by_identity[_specialist_key]=deepcopy(_specialist_copy)
        _ch3_ch5_candidates=_expanded_ch3_ch5

        # Preserve every unmatched CSEA/external candidate as a visible branch.
        # A matched CSEA source envelope is represented by its exact expanded
        # CH3-CH5 branch(es), not appended again as an unbound duplicate.
        _merged_ch5_candidates=list(_ch3_ch5_candidates)
        _external_candidate_id_collisions=[]
        for _external in _external_ch5:
            _item=deepcopy(dict(_external)); _eid=str(_item.get("candidate_id") or "")
            _external_env_sha=str(_item.get("csea_candidate_evidence_envelope_sha256") or "")
            if _external_env_sha and _external_env_sha in _consumed_csea_envelope_shas:
                continue
            _item["candidate_origin"]="EXTERNAL_STRUCTURAL_STATE_UNBOUND_PRESERVED"
            _item["csea_alternative_binding_status"]="UNBOUND_NO_EXACT_CH3_CH5_PARENT"
            _merged_ch5_candidates.append(_item)
            if _eid:
                _external_candidate_id_collisions.append({"candidate_id":_eid,"origin":"EXTERNAL_STRUCTURAL_STATE",
                    "status":"DISPLAY_ID_METADATA_ONLY_NO_EVIDENCE_JOIN"})

        ch5_base=ch5_mod.evaluate_candidates(_merged_ch5_candidates) if _merged_ch5_candidates else {
            "engine":"CH5-CC-1.0","status":"NO_STRUCTURED_CANDIDATES","candidate_count":0,
            "candidates":[],"hard_blockers":[],"certification_holds":[],
            "rule_count":75,"toc_branch_coverage_pct":100.0,"structural_mutation_allowed":False,
            "final_lock_permitted":False}

        # Bind the specialist evidence to the exact matching central-evaluator
        # row. If a CH3 candidate cannot be reconciled, it remains a visible hold.
        for _central_row in (ch5_base.get("candidates") or []):
            if not isinstance(_central_row,dict):
                continue
            _central_source=_central_row.get("source_candidate_evidence_envelope")
            _central_source_sha=_central_row.get("source_candidate_evidence_envelope_sha256")
            _central_key=None
            if (isinstance(_central_source,Mapping) and _chapter7_valid_sha(_central_source_sha)
                    and _chapter7_canonical_sha(_central_source)==_central_source_sha):
                _central_key=(str(_central_source.get("chapter5_immutable_identity_sha256") or ""),
                              str(_central_source.get("ch3_ch4_ch5_candidate_identity_sha256") or ""))
            _bound=_specialist_by_identity.get(_central_key) if _central_key is not None else None
            if _bound is not None:
                _central_row["specialist_evidence_binding"]={
                    "candidate_id":_central_row.get("candidate_id"),
                    "immutable_identity_sha256":_bound.get("immutable_identity_sha256"),
                    "construction":deepcopy(_bound.get("construction")),
                    "conditional_impulse":deepcopy(_bound.get("conditional_impulse")),
                    "breaking_point_channeling":deepcopy(_bound.get("breaking_point_channeling")),
                    "all_three_engines_invoked":(_bound.get("engine_replay") or {}).get("all_three_engines_invoked") is True,
                }

        ch5=attach_ch5_remaining_holds(ch5_base,[deepcopy(c) for c in _merged_ch5_candidates])
        ch5["specialist_evidence_bridge"]=ch5_specialist_bridge
        if _external_ch5_rejections:
            ch5["rejected_candidate_branches"] = deepcopy(_external_ch5_rejections)
        ch5["legacy_central_evaluator_status"]=ch5_base.get("status")
        ch5["specialist_candidate_count"]=len(_specialist_by_identity)
        ch5["structural_mutation_allowed"]=False
        ch5["canonical_selection_allowed"]=False
        ch5["final_lock_permitted"]=False
        _bridge_hard=list(ch5_specialist_bridge.get("hard_blockers") or [])
        _bridge_holds=list(ch5_specialist_bridge.get("certification_holds") or [])
        _bridge_holds.extend({"code":x["code"],"input_index":x["input_index"],"status":x["status"]} for x in _external_ch5_rejections)
        _ch5_blockers=list(ch5.get("hard_blockers",[]))+_bridge_hard
        if _bridge_hard:
            ch5["status"]="BLOCKED_SPECIALIST_EVIDENCE_LINEAGE"
        elif ch5_base.get("hard_blockers"):
            ch5["status"]="BLOCKED_SOURCE_RULE_FAILURE"
        elif _bridge_holds:
            ch5["status"]="SPECIALIST_EVIDENCE_INCOMPLETE"
        elif _specialist_by_identity:
            ch5["status"]="SPECIALIST_EVIDENCE_BOUND_NONCERTIFYING"
        else:
            ch5["status"]="SPECIALIST_EVIDENCE_NOT_SUPPLIED"
        ch5["hard_blockers"]=sorted(set(_ch5_blockers))
        ch5["certification_holds"] = list(ch5.get("certification_holds",[])) + _bridge_holds
        ch5_remaining_holds=chapter5_remaining_holds_summary(ch5)
        ch5["base_rule_screen_status"] = ch5_base.get("status", "NOT_EVALUATED")
        ch5["remaining_holds_status"] = ch5_remaining_holds.get("status", "NOT_EVALUATED")
        ch5["authority_state"] = "NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY"
        if ch5["remaining_holds_status"] != "EVIDENCE_SCREEN_COMPLETE_CANDIDATE_ONLY":
            _remaining_hold_code = ("CH5_REMAINING_HOLDS_INVALID_INPUT_BRANCHES" if ch5["remaining_holds_status"] == "INVALID_INPUT_BRANCHES_RETAINED"
                                    else "CH5_REMAINING_HOLDS_REVIEW_PENDING")
            _bridge_holds.append({"code":_remaining_hold_code,"status":ch5["remaining_holds_status"]})
            ch5["certification_holds"] = list(ch5.get("certification_holds",[])) + [_bridge_holds[-1]]
            ch5["status"] = "SPECIALIST_EVIDENCE_INCOMPLETE"
        if _ch5_blockers or _bridge_holds or not _specialist_by_identity:
            dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False
            dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH5_SPECIALIST_EVIDENCE_GATE"]+_ch5_blockers+
                                       [str(x.get("code",x.get("status","CH5_EVIDENCE_HOLD"))) for x in _bridge_holds if isinstance(x,Mapping)]))
        # Specialist modules provide evidence only. Even a complete replay can
        # never authorize CH5 final lock; Chapter 6+ remain downstream.
        ch5["specialist_authority"]="NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY"
        ch5["final_lock_permitted"]=False
        ch5["canonical_selection"]="NONE"
    except Exception as exc:
        ch5={"engine":"CH5-CC-1.0","status":"FAILED_VALIDATION","candidate_count":0,"candidates":[],
             "hard_blockers":["CH5_ENGINE_RUNTIME_FAILURE"],"certification_holds":[],
             "error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False,"final_lock_permitted":False,
             "specialist_evidence_bridge":{"status":"FAILED_VALIDATION","candidate_count":0,"candidates":[],
                                             "hard_blockers":["CH5_ENGINE_RUNTIME_FAILURE"],"final_lock_permitted":False}}
        ch5_remaining_holds={"engine":"CH5-REMAINING-HOLDS-1.0","status":"FAILED_VALIDATION","candidate_count":0,"candidates":[],
                             "structural_mutation_allowed":False,"certification_authority":"NONE","final_lock_permitted":False}
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False
        dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH5_ENGINE_RUNTIME_FAILURE"]))

    # V4.17 Chapter-6 PCL-1.8. Preserve exact CH3/CH4/CH5 branches and return schema-complete aggregates
    # candidate branches, never an unrelated raw structural_state fallback.
    # OHLC paths are content-bound for research only; MDA-2.1 remains the
    # independent authority gate and no local digest is called authenticated.
    try:
        ch6_mod=load_support_module("neowave_ch6pcl17",CH6_PATH)
        _ch6_inputs=[]
        _ch6_input_holds=[]
        _frame_cache={}
        _utc = __import__("datetime").timezone.utc
        _hash_obj = lambda obj: hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),default=_json_default,ensure_ascii=False).encode()).hexdigest()

        def _ch6_frame_rows(_tf):
            _tf=str(_tf or "").upper()
            if _tf in _frame_cache:
                return _frame_cache[_tf]
            _raw_df=frames.get(_tf)
            if not isinstance(_raw_df,pd.DataFrame) or _raw_df.empty:
                _frame_cache[_tf]=(None,None,None,"TIMEFRAME_FRAME_MISSING")
                return _frame_cache[_tf]
            _timestamp_col=next((x for x in _raw_df.columns if str(x).strip().lower().replace("_","").replace(" ","") in ("timestamp","datetime","date","tradedate")),None)
            if _timestamp_col is None:
                _frame_cache[_tf]=(None,None,None,"TIMESTAMP_COLUMN_MISSING")
                return _frame_cache[_tf]
            _raw_ts=pd.to_datetime(_raw_df[_timestamp_col],errors="coerce")
            if _raw_ts.isna().any() or getattr(_raw_ts.dt,"tz",None) is None:
                _frame_cache[_tf]=(None,None,None,"NAIVE_OR_INVALID_SOURCE_TIMESTAMPS")
                return _frame_cache[_tf]
            if _raw_ts.duplicated().any():
                _frame_cache[_tf]=(None,None,None,"DUPLICATE_SOURCE_TIMESTAMPS")
                return _frame_cache[_tf]
            _df=canonical_ohlcv(_raw_df)
            if _df.empty or _df["Timestamp"].isna().any() or getattr(_df["Timestamp"].dt,"tz",None) is None:
                _frame_cache[_tf]=(None,None,None,"NORMALIZED_SOURCE_TIMESTAMPS_INVALID")
                return _frame_cache[_tf]
            _cutoff_raw=(manifest or {}).get("analysis_cutoff") or (manifest or {}).get("latest_completed_bar")
            if not _cutoff_raw:
                _frame_cache[_tf]=(None,None,None,"IMMUTABLE_ANALYSIS_CUTOFF_MISSING")
                return _frame_cache[_tf]
            try:
                _cutoff=pd.Timestamp(_cutoff_raw)
                if _cutoff.tzinfo is None:
                    raise ValueError("naive cutoff")
                _cutoff=_cutoff.tz_convert("UTC")
            except Exception:
                _frame_cache[_tf]=(None,None,None,"IMMUTABLE_ANALYSIS_CUTOFF_INVALID")
                return _frame_cache[_tf]
            _df=_df[_df["Timestamp"].dt.tz_convert("UTC")<=_cutoff].reset_index(drop=True)
            if _df.empty:
                _frame_cache[_tf]=(None,None,None,"NO_COMPLETED_ROWS_AT_CUTOFF")
                return _frame_cache[_tf]
            _bars=[]
            for _ix,_r in _df.iterrows():
                _stamp=_r["Timestamp"].to_pydatetime().astimezone(_utc).isoformat(timespec="microseconds").replace("+00:00","Z")
                _bars.append({"bar_index":int(_ix),"timestamp_utc":_stamp,
                              "open":float(_r["Open"]),"high":float(_r["High"]),
                              "low":float(_r["Low"]),"close":float(_r["Close"])})
            _csv_bytes=_df.to_csv(index=False,date_format="%Y-%m-%dT%H:%M:%S%z").encode("utf-8")
            _source_hash=hashlib.sha256(_csv_bytes).hexdigest()
            # This is an explicitly unadmitted local research digest, not an MDA
            # authority receipt or exchange/provider ledger hash.
            _local_ledger_hash=_hash_obj({"authority":"UNADMITTED_LOCAL_RESEARCH_FRAME",
                                          "timeframe":_tf,"cutoff":str(_cutoff),"bars":_bars})
            _frame_cache[_tf]=(_df,_bars,_source_hash,None)
            _frame_cache[_tf]=(_df,_bars,_source_hash,None,_local_ledger_hash)
            return _frame_cache[_tf]

        def _ch6_bind_candidate(_candidate):
            _c=deepcopy(dict(_candidate))
            _cid=str(_c.get("candidate_id") or "")
            _identity_sha=str(_c.get("chapter5_immutable_identity_sha256") or "")
            _chain_sha=str(_c.get("ch3_ch4_ch5_candidate_identity_sha256") or "")
            _specialist=_specialist_by_identity.get((_identity_sha,_chain_sha)) if _c.get("candidate_origin") in {"CH3_CH4_CH5_SPECIALIST_BRANCH","CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE"} else None
            if _c.get("candidate_origin") in {"CH3_CH4_CH5_SPECIALIST_BRANCH","CH3_CH4_CH5_SPECIALIST_BRANCH_CSEA_ALTERNATIVE"} and not isinstance(_specialist,Mapping):
                _ch6_input_holds.append({"candidate_id":_cid,"status":"CH3_CH4_CH5_IDENTITY_ROW_NOT_FOUND",
                                         "reason":"EXACT_CH5_IMMUTABLE_AND_COMPOSITE_EVIDENCE_HASH_PAIR_REQUIRED"})
            if isinstance(_specialist,Mapping):
                if (_specialist.get("ch3_ch4_ch5_candidate_identity_sha256") != _chain_sha or
                    _specialist.get("ch3_handoff_provenance") != _c.get("ch3_handoff_provenance")):
                    _ch6_input_holds.append({"candidate_id":_cid,"status":"CH3_CH4_CH5_IDENTITY_CONTENT_MISMATCH",
                                             "reason":"SPECIALIST_ROW_DOES_NOT_MATCH_EXACT_COMPOSITE_IDENTITY"})
                _identity=_specialist.get("immutable_identity") if isinstance(_specialist.get("immutable_identity"),Mapping) else {}
                _c["chapter5_immutable_identity_sha256"]=_specialist.get("immutable_identity_sha256")
                _c["chapter5_specialist_evidence"]=deepcopy(dict(_specialist))
                _c["timeframe"]=_identity.get("timeframe")
                _c.setdefault("degree",_c.get("degree_label"))
                _construction=_specialist.get("construction") if isinstance(_specialist.get("construction"),Mapping) else {}
                _source_ch4=_construction.get("source_ch4_candidate")
                if isinstance(_source_ch4,Mapping):
                    _src=deepcopy(dict(_source_ch4))
                    _src.pop("source_record_sha256",None); _src.pop("record_sha256",None)
                    _src["source_record_sha256"]=_hash_obj(_src)
                    _c["source_ch4_candidate"]=_src
                    _c["source_ch4_candidate_sha256"]=_src["source_record_sha256"]
                    if isinstance(_src.get("child_candidate_ids"),list):
                        _c["child_candidate_ids"]=list(_src["child_candidate_ids"])
                    if _src.get("triangle_subtype") or _src.get("subtype"):
                        _c["source_ch4_triangle_subtype"]=_src.get("triangle_subtype",_src.get("subtype"))
            _tf=_c.get("timeframe")
            if not _tf:
                _prov=_c.get("ch3_handoff_provenance") if isinstance(_c.get("ch3_handoff_provenance"),Mapping) else {}
                _tf=_prov.get("timeframe")
                _c["timeframe"]=_tf
            _df,_bars,_source_hash,_err,*_rest=_ch6_frame_rows(_tf)
            if _err:
                _ch6_input_holds.append({"candidate_id":_cid,"timeframe":_tf,"status":"OHLC_PATH_NOT_BOUND","reason":_err})
                return _c
            _local_ledger_hash=_rest[0] if _rest else None
            _eps=_c.get("endpoints")
            if isinstance(_eps,Mapping):
                _ep_rows=list(_eps.items())
            elif isinstance(_eps,(list,tuple)):
                _ep_rows=[(None,x) for x in _eps]
            else:
                _ch6_input_holds.append({"candidate_id":_cid,"timeframe":_tf,"status":"OHLC_PATH_NOT_BOUND","reason":"ENDPOINT_LEDGER_MISSING"})
                return _c
            _ts_map={}
            for _ix,_r in _df.iterrows():
                _key=_r["Timestamp"].to_pydatetime().astimezone(_utc).isoformat(timespec="microseconds").replace("+00:00","Z")
                _ts_map.setdefault(_key,[]).append((_ix,_r))
            _rebound=[]
            for _role,_point in _ep_rows:
                if not isinstance(_point,Mapping):
                    _ch6_input_holds.append({"candidate_id":_cid,"status":"OHLC_PATH_NOT_BOUND","reason":"MALFORMED_PIVOT_ROW"})
                    return _c
                _raw_stamp=_point.get("timestamp")
                try:
                    _stamp=pd.Timestamp(_raw_stamp)
                    if _stamp.tzinfo is None: raise ValueError("naive pivot timestamp")
                    _key=_stamp.tz_convert("UTC").to_pydatetime().astimezone(_utc).isoformat(timespec="microseconds").replace("+00:00","Z")
                except Exception:
                    _ch6_input_holds.append({"candidate_id":_cid,"status":"OHLC_PATH_NOT_BOUND","reason":"PIVOT_TIMESTAMP_MISSING_OR_NAIVE"})
                    return _c
                _matches=_ts_map.get(_key,[])
                if len(_matches)!=1:
                    _ch6_input_holds.append({"candidate_id":_cid,"status":"OHLC_PATH_NOT_BOUND","reason":"PIVOT_TIMESTAMP_NOT_UNIQUE_IN_FRAME","timestamp_utc":_key})
                    return _c
                _ix,_barrow=_matches[0]
                _price=safe_float(_point.get("price"))
                if _price is None or not (float(_barrow["Low"])<=_price<=float(_barrow["High"])):
                    _ch6_input_holds.append({"candidate_id":_cid,"status":"OHLC_PATH_NOT_BOUND","reason":"PIVOT_PRICE_OUTSIDE_MATCHED_BAR"})
                    return _c
                _new=deepcopy(dict(_point)); _new["index"]=int(_ix); _new["bar_index"]=int(_ix); _new["timestamp"]=_key
                if _role is not None and not any(_new.get(k) is not None for k in ("endpoint_role","label","role","pivot_role","wave_label","wave_id")):
                    # Mapping keys are explicit role labels and are preserved as
                    # endpoint_role; sequence positions are never used to infer roles.
                    _new["endpoint_role"]=str(_role)
                _rebound.append((_role,_new))
            if isinstance(_eps,Mapping):
                _c["endpoints"]={str(k):v for k,v in _rebound}
            else:
                _c["endpoints"]=[v for _,v in _rebound]
            _post=deepcopy(dict(_c.get("post_pattern") or {}))
            try:
                _binding=ch6_mod.bind_observed_ohlc_path(_c,_bars,source_file_sha256=_source_hash,
                                                         mda_ledger_sha256=_local_ledger_hash,timeframe=str(_tf))
            except Exception as _bind_exc:
                _ch6_input_holds.append({"candidate_id":_cid,"timeframe":_tf,"status":"OHLC_PATH_NOT_BOUND",
                                         "reason":f"{type(_bind_exc).__name__}:{_bind_exc}"})
                _c["post_pattern"]=_post
                return _c
            _post["observed_ohlc_path"]=_bars
            _post["observed_path_binding"]=_binding
            _c["post_pattern"]=_post
            _c["mda_authority_status"]="NOT_VERIFIED_MDA_2_1_REQUIRED"
            return _c

        # Preserve every CH3/CH4/CH5 and externally supplied alternative as a
        # distinct branch. Source-bound CH3/CH5 evidence is attached by exact ID.
        for _candidate in (_merged_ch5_candidates or []):
            if isinstance(_candidate,Mapping):
                _ch6_inputs.append(_ch6_bind_candidate(_candidate))

        # Link nested Chapter-6 dependants only through exact IDs declared by the
        # parent and explicit child roles. Never infer a child from list order,
        # family similarity, or nearest endpoint geometry.
        _candidate_id_rows={}
        _duplicate_candidate_ids=set()
        for _row in _ch6_inputs:
            _row_id=str(_row.get("candidate_id") or "")
            if not _row_id:
                continue
            if _row_id in _candidate_id_rows:
                _duplicate_candidate_ids.add(_row_id)
            else:
                _candidate_id_rows[_row_id]=_row
        _role_to_slot={
            "TERMINAL_STANDARD_CORRECTION":("terminal_standard_child_candidates",None),
            "TERMINAL_WAVE5_SUBDIVISION":("terminal_wave5_subdivision_candidates",None),
            "POST_TRIANGLE_THRUST":("post_pattern","following_thrust_candidates"),
            "RUNNING_CORRECTION_FOLLOWING_IMPULSE":("post_pattern","following_impulse_candidates"),
        }
        for _parent in _ch6_inputs:
            _pid=str(_parent.get("candidate_id") or "")
            _declared_raw=_parent.get("child_candidate_ids") or []
            _declared=[str(x) for x in _declared_raw if x not in (None,"")]
            if not _pid or not _declared:
                continue
            _attached=[]
            _seen_declared=set()
            for _child_id in _declared:
                if _child_id in _seen_declared:
                    _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                                             "status":"NESTED_CHILD_ALTERNATIVE_DUPLICATE_DECLARATION",
                                             "reason":"DUPLICATE_CHILD_ID_PRESERVED_AS_HOLD"})
                    continue
                _seen_declared.add(_child_id)
                if _child_id in _duplicate_candidate_ids:
                    _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                                             "status":"NESTED_CHILD_NOT_LINKED","reason":"DUPLICATE_CANDIDATE_ID"})
                    continue
                _child=_candidate_id_rows.get(_child_id)
                if not isinstance(_child,Mapping) or str(_child.get("parent_candidate_id") or "") != _pid:
                    continue
                _parent_chain=ch6_mod.validate_ch3_ch4_ch5_identity(_parent)
                _child_chain=ch6_mod.validate_ch3_ch4_ch5_identity(_child)
                if not _parent_chain.get("valid") or not _child_chain.get("valid"):
                    _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                        "status":"NESTED_CHILD_EXACT_CH3_CH5_IDENTITY_INVALID",
                        "parent_errors":_parent_chain.get("errors"),"child_errors":_child_chain.get("errors")})
                    continue
                _child["parent_ch3_ch4_ch5_candidate_identity_sha256"]=_parent.get("ch3_ch4_ch5_candidate_identity_sha256")
                _child["declared_parent_ch3_ch4_ch5_candidate_identity_sha256"]=_parent.get("ch3_ch4_ch5_candidate_identity_sha256")
                _role=str(_child.get("candidate_role") or "")
                _slot=_role_to_slot.get(_role)
                if _slot is None:
                    continue
                _top,_nested=_slot
                if _nested is None:
                    _existing=_parent.setdefault(_top,[])
                    if not isinstance(_existing,list):
                        _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                                                 "status":"NESTED_CHILD_NOT_LINKED","reason":"PLURAL_CHILD_SLOT_SCHEMA_CONFLICT"})
                        continue
                    _existing.append(_child)
                else:
                    _parent_post=_parent.setdefault("post_pattern",{})
                    if not isinstance(_parent_post,dict):
                        _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                                                 "status":"NESTED_CHILD_NOT_LINKED","reason":"PARENT_POST_PATTERN_NOT_MUTABLE_MAPPING"})
                        continue
                    _existing=_parent_post.setdefault(_nested,[])
                    if not isinstance(_existing,list):
                        _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                                                 "status":"NESTED_CHILD_NOT_LINKED","reason":"PLURAL_CHILD_SLOT_SCHEMA_CONFLICT"})
                        continue
                    _existing.append(_child)
                _attached.append({"candidate_id":_child_id,"candidate_role":_role,
                                  "ch3_ch4_ch5_candidate_identity_sha256":_child.get("ch3_ch4_ch5_candidate_identity_sha256")})
                _child_post=_child.get("post_pattern") if isinstance(_child.get("post_pattern"),Mapping) else {}
                _child_binding=_child_post.get("observed_path_binding") if isinstance(_child_post,Mapping) else None
                _child_tf=str(_child.get("timeframe") or "").upper()
                _child_df,_child_bars,_child_source_hash,_child_err,*_child_rest=_ch6_frame_rows(_child_tf)
                if _child_err or not isinstance(_child_binding,Mapping):
                    _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                        "status":"NESTED_CHILD_CHAIN_LINK_NOT_RESEALED","reason":_child_err or "CHILD_BINDING_MISSING"})
                else:
                    try:
                        _child_post_mut=_child.setdefault("post_pattern",{})
                        _child_post_mut["observed_path_binding"]=ch6_mod.bind_observed_ohlc_path(
                            _child,_child_bars,source_file_sha256=_child_source_hash,
                            mda_ledger_sha256=str(_child_binding.get("declared_mda_ledger_sha256") or ""),timeframe=_child_tf)
                    except Exception as _child_rebind_exc:
                        _ch6_input_holds.append({"candidate_id":_pid,"child_candidate_id":_child_id,
                            "status":"NESTED_CHILD_CHAIN_LINK_NOT_RESEALED",
                            "reason":f"{type(_child_rebind_exc).__name__}:{_child_rebind_exc}"})
            if _attached:
                # The newly attached child identities are part of the parent
                # observed-path digest. Re-seal after attachment; no source hash
                # or local research digest is promoted to MDA authority.
                _tf=str(_parent.get("timeframe") or "").upper()
                _df,_bars,_source_hash,_err,*_rest=_ch6_frame_rows(_tf)
                _binding=(_parent.get("post_pattern") or {}).get("observed_path_binding") if isinstance(_parent.get("post_pattern"),Mapping) else None
                if _err or not isinstance(_binding,Mapping):
                    _ch6_input_holds.append({"candidate_id":_pid,"status":"PARENT_NESTED_LINEAGE_NOT_RESEALED",
                                             "reason":_err or "PARENT_BINDING_MISSING"})
                else:
                    try:
                        _parent_post=_parent.setdefault("post_pattern",{})
                        _parent_post["observed_path_binding"]=ch6_mod.bind_observed_ohlc_path(
                            _parent,_bars,source_file_sha256=_source_hash,
                            mda_ledger_sha256=str(_binding.get("declared_mda_ledger_sha256") or ""),timeframe=_tf)
                    except Exception as _rebind_exc:
                        _ch6_input_holds.append({"candidate_id":_pid,"status":"PARENT_NESTED_LINEAGE_NOT_RESEALED",
                                                 "reason":f"{type(_rebind_exc).__name__}:{_rebind_exc}"})
                _parent["ch6_exact_nested_children_attached"]=_attached

        ch6=ch6_mod.evaluate_candidates(_ch6_inputs) if _ch6_inputs else ch6_mod.empty_aggregate_result(
            "CH6_NO_CH3_CH5_MERGED_CANDIDATES")
        ch6["fullstack_candidate_source"]="EXACT_CH3_CH4_CH5_MERGED_BRANCHES"
        ch6["input_candidate_order"]=[str(x.get("candidate_id") or "") for x in _ch6_inputs]
        ch6["external_candidate_id_collisions"]=_external_candidate_id_collisions
        ch6["specialist_candidate_id_collisions"]=[]
        ch6["specialist_identity_key_count"]=len(_specialist_by_identity)
        ch6["ohlc_binding_holds"]=_ch6_input_holds
        ch6["market_data_authority"]="NOT_VERIFIED_MDA_2_1_REQUIRED"
        if _ch6_input_holds:
            ch6.setdefault("certification_holds",[]).extend(_ch6_input_holds)
        # Re-normalize after bridge-level holds are attached. This guarantees
        # the same aggregate schema and explicit final-lock denial on the
        # full-stack return path as on direct CH6.evaluate_candidates calls.
        ch6=ch6_mod.refresh_aggregate_result_contract(ch6)
        _ch6_blockers=list(ch6.get("hard_blockers",[]))
        if ch6.get("status") != "PASS" or ch6.get("final_lock_permitted") is not True:
            _ch6_blockers.append("CH6_FINAL_LOCK_NOT_PERMITTED")
        if _ch6_blockers:
            dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False
            dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH6_SOURCE_HARD_RULE_FAILURE"]+_ch6_blockers))
    except Exception as exc:
        _ch6_error={"type":type(exc).__name__,"message":str(exc)[:1000]}
        if 'ch6_mod' in locals() and hasattr(ch6_mod,'empty_aggregate_result'):
            ch6=ch6_mod.empty_aggregate_result("CH6_ENGINE_RUNTIME_FAILURE",error=_ch6_error)
        else:
            ch6={"schema":"NEOWAVE_CH6_AGGREGATE_RESULT_V2",
                 "engine":"CH6-PCL-1.8-SCHEMA-COMPLETE-AGGREGATE",
                 "source_authority":{},"status":"BLOCKED","candidate_count":0,
                 "input_candidate_count":0,"evaluated_candidate_count":0,
                 "rejected_candidate_count":0,"invalid_candidate_count":0,
                 "candidate_evaluation_error_count":0,"candidate_status_counts":{"PASS":0,"PENDING":0,"BLOCKED":0,"FAILED_VALIDATION":0,"OTHER":0},
                 "candidates":[],"rejected_candidates":[],"candidate_evaluation_errors":[],
                 "alternative_sets":[],"alternatives_preserved":[],
                 "alternative_preservation_policy":"NO_DEDUPE_NO_RANK_NO_CANONICAL_SELECTION",
                 "candidate_id_collisions":[],"hard_blockers":["CH6_ENGINE_RUNTIME_FAILURE"],
                 "pending_rules":["CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED"],"warnings":[],
                 "certification_holds":[{"code":"CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED","status":"NOT_AUTHORIZED","pending_rules":["CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED"]}],
                 "final_lock_permitted":False,
                 "final_lock_permission":{"permitted":False,"decision":"NOT_AUTHORIZED","authority":"NONE","reason_codes":["CH6_FINAL_LOCK_AUTHORITY_NOT_GRANTED"],"required_external_authority":"V4_17_FINAL_AUTHORITY_CONTROLLER"},
                 "canonical_selection":"NONE","structural_mutation_allowed":False,"certification_authority":"NONE",
                 "aggregate_error":_ch6_error,"determinism_sha256":""}
            ch6["determinism_sha256"]=hashlib.sha256(json.dumps(
                {k:v for k,v in ch6.items() if k!="determinism_sha256"},
                ensure_ascii=False,sort_keys=True,separators=(",",":"),default=str).encode("utf-8")).hexdigest()
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False
        dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH6_ENGINE_RUNTIME_FAILURE"]))

    # Chapter 7 still executes and emits structural evidence, but has no final-lock grant or veto authority.
    _cands7_bound_inputs = []
    try:
        ch7_mod=load_support_module("neowave_ch7con10",CH7_PATH)
        _ss=structural_state or {}
        _explicit_ch7=_ss.get("chapter7_candidates") if isinstance(_ss,Mapping) else None
        _cands7=list(locals().get("_ch6_inputs",[]) or [])
        if isinstance(_explicit_ch7,(list,tuple)):
            _cands7.extend(deepcopy(list(_explicit_ch7)))
        elif isinstance(_explicit_ch7,Mapping):
            _cands7.append(deepcopy(dict(_explicit_ch7)))
        elif not _cands7 and isinstance(_ss,Mapping) and _ss.get("pattern"):
            _cands7=[deepcopy(dict(_ss))]
        _cands7,_ch7_binding_summary=_chapter7_bind_candidates(
            _cands7, ch6, locals().get("_ch6_inputs", []))
        _cands7_bound_inputs = list(_cands7) if isinstance(_cands7, (list, tuple)) else []
        ch7=_evaluate_chapter7_non_gating(ch7_mod,_cands7)
        ch7["candidate_binding_summary"]=_ch7_binding_summary
        # Chapter-7 compaction is a candidate-only proposal. The dedicated
        # post-compaction adapter creates a derived working ledger, reruns the
        # real CH3 pipeline, then invokes a fresh CH3→CH4 bridge/evaluator.
        # It is intentionally a child diagnostic: it never replaces the
        # pre-compaction CH4 result or reuses the parent CH6 receipt for a child.
        try:
            _ch7_reassessment_mod = load_support_module(
                "neowave_ch7_post_compaction_reassessment",
                HERE / "current_layer" / "neowave_ch7_post_compaction_reassessment.py")
            if isinstance(_ch3_recursive_outputs, Mapping):
                ch7["post_compaction_reassessments"] = _ch7_reassessment_mod.evaluate_collection(
                    ch7, _ch3_recursive_outputs)
            else:
                ch7["post_compaction_reassessments"] = {
                    "engine": "CH7-POST-COMPACTION-REASSESSMENT-1.0-ACTUAL-CH3-RERUN-CONTROLLED-CH4-REENTRY",
                    "status": "DEPENDENCY_MISSING", "candidate_count": 0, "candidates": [],
                    "hard_blockers": ["ORIGINAL_CH3_TIMEFRAME_OUTPUTS_UNAVAILABLE"],
                    "canonical_selection": "NONE", "structural_mutation_allowed": False,
                    "certification_authority": "NONE", "final_lock_permitted": False}
        except Exception as _reassess_exc:
            ch7["post_compaction_reassessments"] = {
                "engine": "CH7-POST-COMPACTION-REASSESSMENT-1.0-ACTUAL-CH3-RERUN-CONTROLLED-CH4-REENTRY",
                "status": "FAILED_VALIDATION", "candidate_count": 0, "candidates": [],
                "hard_blockers": ["POST_COMPACTION_REASSESSMENT_ADAPTER_FAILURE"],
                "error": f"{type(_reassess_exc).__name__}: {_reassess_exc}",
                "canonical_selection": "NONE", "structural_mutation_allowed": False,
                "certification_authority": "NONE", "final_lock_permitted": False}
    except Exception as exc:
        # An unavailable CH7 diagnostic is reported, not promoted into a certification blocker.
        ch7=_chapter7_non_gating_envelope({
            "engine":"CH7-CONCLUSIONS-1.3-SOURCE-EXACT-COMPACTION-MAP-IDENTITY-BOUND-NON-GATING", "status":"FAILED_VALIDATION",
            "candidate_count":0, "hard_blockers":["CH7_ENGINE_LOAD_FAILURE"],
            "error":f"{type(exc).__name__}: {exc}",
        })

    # Chapter 8 receives one exact evidence-bound record per CH6 candidate.
    # Explicit CH8 inputs are retained; upstream alternatives absent from the
    # caller's CH8 collection are restored from the sealed CH6 envelopes.
    _ch8_explicit_inputs = _collect_ch8_candidate_inputs(structural_state)
    _analysis_cutoff = (manifest or {}).get("analysis_cutoff")
    _ch8_inputs, _ch8_bridge_summary = _chapter8_build_candidate_inputs(
        _ch8_explicit_inputs, locals().get("_ch6_inputs", []), ch6, ch7, _analysis_cutoff)
    try:
        ch8_mod=load_support_module("neowave_ch8cmpx10",CH8_PATH)
        ch8=ch8_mod.evaluate_candidates(
            _ch8_inputs["candidates"],
            source_fields=_ch8_inputs["source_fields"],
            source_item_indices=_ch8_inputs["source_item_indices"],
            collection_sources=_ch8_inputs["collection_sources"],
        )
        ch8=_chapter8_apply_validated_binding_to_results(ch8_mod, _ch8_inputs["candidates"], ch8)
        ch8=_chapter8_non_authorizing_envelope(ch8, _ch8_bridge_summary)
        dg=dict(dg)
        dg["status"]="BLOCKED"
        dg["final_lock_permitted"]=False
        dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH8_ACTIVE_EVIDENCE_GATE_AUTHORITY_WITHHELD"]))
    except Exception as exc:
        try:
            _ch8_failed_inputs = _ch8_inputs if isinstance(_ch8_inputs, Mapping) else _chapter8_build_candidate_inputs(
                _collect_ch8_candidate_inputs(structural_state), locals().get("_ch6_inputs", []), ch6, ch7, _analysis_cutoff)[0]
        except Exception:
            _ch8_failed_inputs = {"candidates": [structural_state], "source_fields": ["structural_state_fallback"],
                                  "source_item_indices": [0], "collection_sources": []}
        ch8=_chapter8_non_authorizing_envelope(
            _ch8_failure_preservation_aggregate(_ch8_failed_inputs, exc),
            {**(_ch8_bridge_summary if isinstance(_ch8_bridge_summary, Mapping) else {}),
             "bridge_execution_error": f"{type(exc).__name__}: {str(exc)[:500]}"})
        ch8["hard_blockers"] = sorted(set(list(ch8.get("hard_blockers", [])) + ["CH8_ENGINE_RUNTIME_FAILURE"]))
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False
        dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH8_ENGINE_RUNTIME_FAILURE","CH8_ACTIVE_EVIDENCE_GATE_AUTHORITY_WITHHELD"]))

    # V4.14 Chapter-9 Basic Neely Extensions. Chapter-9 diagnostics are
    # evaluated with an internally assembled CH9-EVIDENCE-INPUT-1.0 envelope.
    # Caller-supplied evidence contracts are discarded and never used as authority.
    _ch9_explicit_inputs = _collect_ch9_candidate_inputs(structural_state)
    _ch9_inputs = _chapter9_append_missing_upstream_inputs(_ch9_explicit_inputs, locals().get("_ch6_inputs", []))
    try:
        ch9_mod=load_support_module("neowave_ch9bne20",CH9_PATH)
        ch9_contract_mod=load_support_module("neowave_ch9_evidence_contract11",CH9_EVIDENCE_CONTRACT_PATH)
        _ch9_evidence_candidates=[]
        _ch9_workflow_contexts=[]
        # Fingerprint every original ingress record before copying, stripping
        # caller-supplied contract fields, or normalizing any candidate.
        _ch9_input_metadata = [
            ch9_mod.input_record_metadata(
                _raw_input, input_index=_index,
                input_source_field=_ch9_inputs["source_fields"][_index] if _index < len(_ch9_inputs.get("source_fields", [])) else None,
                source_item_index=_ch9_inputs["source_item_indices"][_index] if _index < len(_ch9_inputs.get("source_item_indices", [])) else _index,
            )
            for _index, _raw_input in enumerate(_ch9_inputs.get("candidates", []))
        ]
        _ch6_rows = locals().get("_ch6_inputs", [])
        if not isinstance(_ch6_rows, (list, tuple)):
            _ch6_rows=[]
        _ch6_receipt_index, _ch6_receipt_summary = _chapter7_build_ch6_receipts(ch6, _ch6_rows)
        _ch7_rows = ch7.get("candidates", []) if isinstance(ch7, Mapping) else []
        if not isinstance(_ch7_rows, list):
            _ch7_rows=[]
        _ch8_input_rows = _ch8_inputs.get("candidates", []) if isinstance(locals().get("_ch8_inputs"), Mapping) else []
        if not isinstance(_ch8_input_rows, list):
            _ch8_input_rows=[]
        try:
            _ch8_identity_index = _chapter8_build_output_identity_index(ch8_mod, _ch8_input_rows, ch8)
        except Exception:
            _ch8_identity_index = {}
        _mda_receipt = structural_state.get("mda_2_1_ledger_receipt") if isinstance(structural_state, Mapping) else None

        def _ch9_advanced_receipt(_module_path, _module_name, _source_candidate, _identity_sha):
            """Run an advanced chapter on one exact candidate; wrap result with input identity."""
            try:
                _mod = load_support_module(_module_name, _module_path)
                _raw = _mod.evaluate(_source_candidate)
                _hard = list(_raw.get("hard_blockers", [])) if isinstance(_raw, Mapping) else ["ADVANCED_ENGINE_NON_MAPPING_RESULT"]
                _raw_status = str((_raw or {}).get("diagnostic_status", (_raw or {}).get("status")) or "UNTESTABLE").upper() if isinstance(_raw, Mapping) else "UNTESTABLE"
                if "ch11" in str(_module_name).lower():
                    _diagnostic_raw = (_raw if isinstance(_raw, Mapping) else {
                        "status": "UNTESTABLE",
                        "diagnostic_hard_blockers": list(_hard),
                        "validation_error": "ADVANCED_ENGINE_NON_MAPPING_RESULT",
                    })
                    return ch11_recursive_diagnostic_receipt(_diagnostic_raw, _source_candidate, _identity_sha, _module_name)
                if _hard:
                    _state = "FAIL"
                elif _raw_status in {"PASS", "COMPLETED_VALID"}:
                    _state = "PASS"
                elif _raw_status in {"BLOCKED", "FAILED_VALIDATION", "ENGINE_LOAD_FAILED"}:
                    _state = "BLOCKED"
                elif "PENDING" in _raw_status or "AWAIT" in _raw_status:
                    _state = "PENDING"
                else:
                    _state = "UNTESTABLE"
                return {
                    "engine": _raw.get("engine") if isinstance(_raw, Mapping) else _module_name,
                    "candidate_id": _source_candidate.get("candidate_id"),
                    "ch3_ch4_ch5_candidate_identity_sha256": _identity_sha,
                    "candidate_identity_sha256": _identity_sha,
                    "status": _state, "hard_blockers": _hard,
                    "major_failures": list(_raw.get("major_failures", [])) if isinstance(_raw, Mapping) else [],
                    "input_candidate_sha256": _chapter7_canonical_sha(_source_candidate),
                    "result_sha256": _chapter7_canonical_sha(_raw),
                    "raw_result": deepcopy(_raw),
                    "binding_authority": "EXACT_INTERNAL_CANDIDATE_INVOCATION_CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED",
                    "final_lock_permitted": False, "structural_mutation_allowed": False,
                }
            except Exception as _advanced_exc:
                _is_ch11 = "ch11" in str(_module_name).lower()
                if _is_ch11:
                    return ch11_recursive_diagnostic_failure_receipt(_module_name, _source_candidate, _identity_sha, _advanced_exc)
                return {"engine": _module_name, "candidate_id": _source_candidate.get("candidate_id"),
                    "ch3_ch4_ch5_candidate_identity_sha256": _identity_sha,
                    "candidate_identity_sha256": _identity_sha, "status": "BLOCKED",
                    "hard_blockers": ["ADVANCED_CHAPTER_EXECUTION_EXCEPTION"],
                    "error": f"{type(_advanced_exc).__name__}: {str(_advanced_exc)[:400]}",
                    "final_lock_permitted": False, "structural_mutation_allowed": False}

        def _ch9_child_pipeline_builder(_child_identity, _parent_reassessment):
            """Fresh CH3→CH4→CH5→CH6→CH7 replay for one exact post-compaction child."""
            try:
                _derived = _parent_reassessment.get("derived_ch3") if isinstance(_parent_reassessment, Mapping) else None
                _child_ch3 = _derived.get("recursive_output") if isinstance(_derived, Mapping) else None
                if not isinstance(_child_ch3, Mapping):
                    return {"status": "PENDING", "reason": "FRESH_POST_COMPACTION_CH3_OUTPUT_NOT_RETAINED"}
                _tf = str(_child_identity.get("timeframe") or "")
                _asof = _child_identity.get("as_of")
                if (not _tf or str(_child_ch3.get("timeframe")) != _tf
                        or _child_ch3.get("as_of") != _asof
                        or _child_ch3.get("chapter5_source_wave_ledger_sha256") != _child_identity.get("post_ch3_wave_ledger_sha256")
                        or _child_ch3.get("chapter5_source_pivot_ledger_sha256") != _child_identity.get("post_ch3_pivot_ledger_sha256")):
                    return {"status": "BLOCKED", "reason": "CHILD_CH3_IDENTITY_OR_CUTOFF_MISMATCH"}
                _child_ch3_map = {_tf: deepcopy(dict(_child_ch3))}
                _derived_wave = _parent_reassessment.get("derived_wave") if isinstance(_parent_reassessment.get("derived_wave"), Mapping) else None
                if not isinstance(_derived_wave, Mapping) or not _derived_wave.get("id"):
                    return {"status": "BLOCKED", "reason": "DERIVED_COMPACTED_WAVE_IDENTITY_MISSING"}
                # Rebuild the exact source-defined subset used by the CH7 adapter,
                # including classifier ordering, rather than evaluating all bridge
                # candidates and accidentally shifting the adapter's child index.
                _fresh_bridge, _fresh_reentry_candidates, _fresh_preserved, _child_ch4_result = _ch7_reassessment_mod._reentry_candidates(
                    _child_ch3, _bridge_mod, classify_mod, ch4_mod, _derived_wave.get("id"))
                _stored_reentry = _parent_reassessment.get("ch4_reentry") if isinstance(_parent_reassessment.get("ch4_reentry"), Mapping) else {}
                _stored_reentry_candidates = _stored_reentry.get("bridge_candidates")
                if (not isinstance(_stored_reentry_candidates, list)
                        or _chapter7_canonical_sha(_fresh_reentry_candidates) != _chapter7_canonical_sha(_stored_reentry_candidates)):
                    return {"status": "BLOCKED", "reason": "CH4_REENTRY_CANDIDATE_LEDGER_RECOMPUTE_MISMATCH",
                            "fresh_candidate_count": len(_fresh_reentry_candidates),
                            "stored_candidate_count": len(_stored_reentry_candidates) if isinstance(_stored_reentry_candidates, list) else None}
                _target_id = _child_identity.get("post_ch4_candidate_id")
                _target_sha = _child_identity.get("post_ch4_candidate_sha256")
                _target_index = _child_identity.get("post_ch4_candidate_index")  # retained only for diagnostics
                _child_ch4_rows = _child_ch4_result.get("candidates") if isinstance(_child_ch4_result, Mapping) else None
                _target_sha = _child_identity.get("post_ch4_candidate_sha256")
                _exact_ch4_matches = [row for row in (_child_ch4_rows or []) if isinstance(row, Mapping)
                                      and _chapter7_canonical_sha(row) == _target_sha]
                if len(_exact_ch4_matches) != 1:
                    return {"status": "BLOCKED", "reason": "POST_COMPACTION_CH4_EVIDENCE_ENVELOPE_NOT_UNIQUE",
                            "candidate_index_diagnostic_only": _target_index,
                            "exact_envelope_match_count": len(_exact_ch4_matches)}
                _indexed_ch4_row = _exact_ch4_matches[0]
                if (not isinstance(_indexed_ch4_row, Mapping)
                        or _indexed_ch4_row.get("candidate_id") != _target_id
                        or _chapter7_canonical_sha(_indexed_ch4_row) != _target_sha):
                    return {"status": "BLOCKED", "reason": "POST_COMPACTION_CH4_INDEX_OR_HASH_MISMATCH",
                            "candidate_id": _target_id, "candidate_index": _target_index,
                            "declared_sha256": _target_sha,
                            "actual_sha256": _chapter7_canonical_sha(_indexed_ch4_row) if isinstance(_indexed_ch4_row, Mapping) else None}
                if _stored_reentry.get("candidate_evidence_gate_pass") is not True:
                    _state = str(_stored_reentry.get("status") or _child_ch4_result.get("status") or "PENDING").upper()
                    _state = _state if _state in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"} else "PENDING"
                    return {"status": _state, "reason": "POST_COMPACTION_CH4_CANDIDATE_EVIDENCE_GATE_NOT_PASS",
                            "candidate_id": _target_id, "candidate_index": _target_index,
                            "ch4_reentry_status": _stored_reentry.get("status"),
                            "ch4_candidate_evidence_gate_pass": False,
                            "ch4_result_status": _child_ch4_result.get("status")}
                if (_child_ch4_result.get("status") != "PASS" or _child_ch4_result.get("hard_blockers")
                        or _child_ch4_result.get("certification_holds")):
                    _state = str(_child_ch4_result.get("status") or "UNTESTABLE").upper()
                    _state = _state if _state in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"} else "UNTESTABLE"
                    return {"status": _state, "reason": "FRESH_CHILD_CH4_RESULT_NOT_PASS",
                            "candidate_id": _target_id, "candidate_index": _target_index,
                            "hard_blockers": deepcopy(_child_ch4_result.get("hard_blockers", [])),
                            "certification_holds": deepcopy(_child_ch4_result.get("certification_holds", []))}
                _child_ch5_bridge = _ch5_bridge_mod.build_specialist_evidence(
                    _child_ch3_map, _fresh_bridge, expected_cutoff=_asof)
                _child_ch5_rows = _child_ch5_bridge.get("candidates") or []
                _bridge_by_source_hash = [x for x in (_fresh_bridge.get("candidates") or [])
                    if isinstance(x, Mapping) and _chapter7_canonical_sha(x) == _target_sha]
                _child_ch5_matches = []
                for _sr in _child_ch5_rows:
                    if not isinstance(_sr, Mapping):
                        continue
                    _sr_identity = _sr.get("ch3_ch4_ch5_candidate_identity")
                    _sr_ch3 = _sr_identity.get("ch3") if isinstance(_sr_identity, Mapping) and isinstance(_sr_identity.get("ch3"), Mapping) else {}
                    _sr_ch4 = _sr_identity.get("ch4") if isinstance(_sr_identity, Mapping) and isinstance(_sr_identity.get("ch4"), Mapping) else {}
                    if (_sr_ch4.get("source_candidate_sha256") == _target_sha
                            and _sr_ch3.get("wave_ledger_sha256") == _child_identity.get("post_ch3_wave_ledger_sha256")
                            and _sr_ch3.get("pivot_ledger_sha256") == _child_identity.get("post_ch3_pivot_ledger_sha256")):
                        _child_ch5_matches.append(_sr)
                if len(_bridge_by_source_hash) != 1 or len(_child_ch5_matches) != 1:
                    return {"status": "PENDING" if not _child_ch5_matches else "BLOCKED",
                            "reason": "CHILD_CH5_SPECIALIST_REPLAY_NOT_UNIQUE_BY_SOURCE_ENVELOPE",
                            "child_ch4_candidate_count": len(_bridge_by_source_hash),
                            "child_ch5_specialist_match_count": len(_child_ch5_matches),
                            "child_ch4_result_status": _child_ch4_result.get("status")}
                _child_specialist = deepcopy(dict(_child_ch5_matches[0]))
                _ch5_source_ch4 = ((_child_specialist.get("construction") or {}).get("source_ch4_candidate")
                                   if isinstance(_child_specialist.get("construction"), Mapping) else None)
                _ch4_identity_component = ((_child_specialist.get("ch3_ch4_ch5_candidate_identity") or {}).get("ch4")
                                           if isinstance(_child_specialist.get("ch3_ch4_ch5_candidate_identity"), Mapping) else None)
                _raw_ch4_identity_matches = [x for x in (_fresh_bridge.get("candidates") or [])
                    if isinstance(x, Mapping) and isinstance(_ch4_identity_component, Mapping)
                    and _chapter7_canonical_sha(x) == _ch4_identity_component.get("source_candidate_sha256")]
                if (not isinstance(_ch5_source_ch4, Mapping) or not isinstance(_ch4_identity_component, Mapping)
                        or _ch5_source_ch4.get("candidate_id") != _indexed_ch4_row.get("candidate_id")
                        or _ch4_identity_component.get("source_candidate_id") != _indexed_ch4_row.get("candidate_id")
                        or _ch4_identity_component.get("ordered_wave_ids") != _ch5_source_ch4.get("wave_ids")
                        or _ch4_identity_component.get("structure_labels") != _ch5_source_ch4.get("observed_group_labels", _ch5_source_ch4.get("structure_labels"))
                        or len(_raw_ch4_identity_matches) != 1
                        or _chapter7_canonical_sha(_ch5_source_ch4) != _chapter7_canonical_sha(_raw_ch4_identity_matches[0])
                        or _chapter7_canonical_sha(_indexed_ch4_row) != _target_sha):
                    return {"status": "BLOCKED", "reason": "FRESH_CHILD_CH4_CH5_GROUPING_IDENTITY_MISMATCH",
                            "candidate_id": _target_id, "ch4_index": _target_index,
                            "ch4_identity_component": deepcopy(_ch4_identity_component),
                            "raw_ch4_identity_match_count": len(_raw_ch4_identity_matches),
                            "ch5_source_ch4_candidate": deepcopy(_ch5_source_ch4)}
                _child_immutable = _child_specialist.get("immutable_identity") if isinstance(_child_specialist.get("immutable_identity"), Mapping) else {}
                _child_pivots = list(_child_immutable.get("pivot_ledger") or [])
                _child_series = str(_child_specialist.get("structure_series_name") or "").upper()
                _child_family = {"IMPULSION": "IMPULSE", "TERMINAL": "TERMINAL", "FLAT": "FLAT", "ZIGZAG": "ZIGZAG", "TRIANGLE": "TRIANGLE"}.get(_child_series, _child_series)
                _child_lengths = []
                for _pi in range(len(_child_pivots) - 1):
                    _p0, _p1 = _child_pivots[_pi].get("price"), _child_pivots[_pi + 1].get("price")
                    if _p0 is None or _p1 is None:
                        _child_lengths = []; break
                    _child_lengths.append(abs(float(_p1) - float(_p0)))
                _child_candidate = {
                    "candidate_id": _child_specialist.get("candidate_id"),
                    "pattern_family": _child_family, "pattern_complete": False,
                    "candidate_origin": "CH3_CH4_CH5_SPECIALIST_BRANCH",
                    "source_structure_series_name": _child_series,
                    "alternative_set_id": _child_specialist.get("alternative_set_id", _child_immutable.get("alternative_set_id")),
                    "alternative_label": _child_specialist.get("alternative_label", _child_immutable.get("alternative_label")),
                    "endpoints": deepcopy(_child_pivots),
                    "legs": deepcopy((_child_specialist.get("construction") or {}).get("source_ch4_candidate", {}).get("wave_segments") or []),
                    "wave_lengths": _child_lengths if len(_child_lengths) == len(_child_pivots) - 1 else {"evidence_status": "INCOMPLETE_ENDPOINT_PRICE_LEDGER"},
                    "chapter5_immutable_identity_sha256": _child_specialist.get("immutable_identity_sha256"),
                    "chapter5_specialist_evidence": deepcopy(_child_specialist),
                    "ch3_handoff_provenance": deepcopy(_child_specialist.get("ch3_handoff_provenance")),
                    "ch3_ch4_ch5_candidate_identity": deepcopy(_child_specialist.get("ch3_ch4_ch5_candidate_identity")),
                    "ch3_ch4_ch5_candidate_identity_sha256": _child_specialist.get("ch3_ch4_ch5_candidate_identity_sha256"),
                    "timeframe": _tf, "structural_mutation_allowed": False,
                }
                _new_key = (_child_candidate["candidate_id"], str(_child_candidate["chapter5_immutable_identity_sha256"] or ""),
                            str(_child_candidate["ch3_ch4_ch5_candidate_identity_sha256"] or ""))
                if _new_key in _specialist_by_identity:
                    _existing = _specialist_by_identity[_new_key]
                    if _chapter7_canonical_sha(_existing) != _chapter7_canonical_sha(_child_specialist):
                        return {"status": "BLOCKED", "reason": "CHILD_CH5_SPECIALIST_IDENTITY_COLLISION"}
                _specialist_by_identity[_new_key] = deepcopy(_child_specialist)
                _bound_child = _ch6_bind_candidate(_child_candidate)
                _child_ch6_aggregate = ch6_mod.evaluate_candidates([_bound_child])
                _child_receipt_index, _child_receipt_summary = _chapter7_build_ch6_receipts(_child_ch6_aggregate, [_bound_child])
                _new_key_tuple, _new_key_errors = _chapter7_identity_tuple(_bound_child)
                _receipt_rows = _child_receipt_index.get(_new_key_tuple, []) if _new_key_tuple else []
                _child_ch6_rows = _child_ch6_aggregate.get("candidates") or []
                if len(_receipt_rows) != 1 or len(_child_ch6_rows) != 1:
                    return {"status": "PENDING", "reason": "FRESH_CHILD_CH6_RECEIPT_NOT_UNIQUE",
                            "ch6_receipt_summary": _child_receipt_summary, "identity_errors": _new_key_errors}
                _child_receipt = deepcopy(_receipt_rows[0])
                if _child_receipt.get("ch6_candidate_status") != "PASS":
                    return {"status": "PENDING" if _child_receipt.get("ch6_candidate_status") in {"PENDING", "UNTESTABLE"} else "BLOCKED",
                            "reason": "FRESH_CHILD_CH6_NOT_PASS", "ch6_receipt": _child_receipt}
                _bound_child["chapter6_evidence_receipt"] = deepcopy(_child_receipt)
                _child_ch7_inputs, _child_ch7_binding = _chapter7_bind_candidates([_bound_child], _child_ch6_aggregate, [_bound_child])
                _child_ch7_aggregate = _evaluate_chapter7_non_gating(ch7_mod, _child_ch7_inputs)
                _child_ch7_rows = _child_ch7_aggregate.get("candidates") or []
                if len(_child_ch7_rows) != 1:
                    return {"status": "UNTESTABLE", "reason": "FRESH_CHILD_CH7_EVALUATION_NOT_UNIQUE"}
                _child_ch7_row = _child_ch7_rows[0]
                _child_identity_sha = _bound_child.get("ch3_ch4_ch5_candidate_identity_sha256")
                _advanced10 = _ch9_advanced_receipt(CH10_PATH, "neowave_ch10_recursive_child", _bound_child, _child_identity_sha)
                _advanced11 = _ch9_advanced_receipt(CH11_PATH, "neowave_ch11_recursive_child", _bound_child, _child_identity_sha)
                _advanced12 = _ch9_advanced_receipt(CH12_PATH, "neowave_ch12_recursive_child", _bound_child, _child_identity_sha)
                _child_context = {
                    "candidate_identity": deepcopy(_bound_child.get("ch3_ch4_ch5_candidate_identity")),
                    "candidate_identity_sha256": _child_identity_sha,
                    "candidate_input_index": _child_identity.get("post_ch4_candidate_index"),
                    "ch3_output": deepcopy(_child_ch3), "ch5_specialist": deepcopy(_child_specialist),
                    "ch6_candidate": deepcopy(_child_ch6_rows[0]), "ch6_receipt": deepcopy(_child_receipt),
                    "ch7_candidate": deepcopy(_child_ch7_row), "parent_candidate": deepcopy(_bound_child),
                    "ch10_candidate": _advanced10, "ch11_candidate": _advanced11, "ch12_candidate": _advanced12,
                    "recursive_child_builder": _ch9_child_pipeline_builder,
                }
                return {"status": "PASS", "candidate": _bound_child, "ch3_output": _child_ch3,
                        "ch5_specialist": _child_specialist, "ch6_receipt": _child_receipt,
                        "ch7_candidate": _child_ch7_row, "workflow_context": _child_context,
                        "ch4_result": _child_ch4_result, "ch7_binding_summary": _child_ch7_binding}
            except Exception as _child_exc:
                return {"status": "UNTESTABLE", "reason": "FRESH_CHILD_PIPELINE_EXCEPTION",
                        "error": f"{type(_child_exc).__name__}: {str(_child_exc)[:500]}"}

        _trust_roots_path = HERE.parents[1] / "qualification" / "CH6_EXTERNAL_TRUST_ROOTS.json"
        try:
            _trust_roots = json.loads(_trust_roots_path.read_text(encoding="utf-8"))
        except Exception:
            _trust_roots = {"schema":"CH6_EXTERNAL_TRUST_ROOTS_V1", "authority_activation_status":"UNAVAILABLE", "trust_roots":[]}
        for _ch9_input in _ch9_inputs["candidates"]:
            if not isinstance(_ch9_input, Mapping):
                _ch9_evidence_candidates.append(_ch9_input)
                _ch9_workflow_contexts.append(None)
                continue
            _candidate = deepcopy(dict(_ch9_input))
            # Never accept a caller-provided evidence contract or validation result.
            _candidate.pop("ch9_evidence_input", None)
            _candidate.pop("ch9_evidence_contract_result", None)
            _requested_identity = _chapter7_identity_tuple(_candidate)[0]
            _upstream_matches = []
            if _requested_identity:
                _upstream_matches = [x.get("upstream_candidate_evidence_envelope") for x in (ch6.get("candidates") or [])
                    if isinstance(x, Mapping) and isinstance(x.get("upstream_candidate_evidence_envelope"), Mapping)
                    and _chapter7_identity_tuple(x.get("upstream_candidate_evidence_envelope"))[0] == _requested_identity
                    and _chapter7_valid_sha(x.get("upstream_candidate_evidence_envelope_sha256"))
                    and _chapter7_canonical_sha(x.get("upstream_candidate_evidence_envelope")) == x.get("upstream_candidate_evidence_envelope_sha256")]
            _upstream = _upstream_matches[0] if len(_upstream_matches) == 1 else None
            _receipt_matches = _ch6_receipt_index.get(_requested_identity, []) if _requested_identity else []
            _ch6_receipt = _receipt_matches[0] if len(_receipt_matches) == 1 else None
            _ch7_matches = []
            for _output_row in _ch7_rows:
                if not isinstance(_output_row, Mapping):
                    continue
                _input_row = _output_row.get("input_record")
                if not isinstance(_input_row, Mapping):
                    continue
                if (_chapter7_canonical_sha(_input_row) == _output_row.get("input_record_sha256")
                        and _chapter7_identity_tuple(_input_row)[0] == _requested_identity and _requested_identity):
                    _ch7_matches.append((_input_row, _output_row))
            _ch7_input, _ch7_result = _ch7_matches[0] if len(_ch7_matches) == 1 else (None, None)
            # CH8 evidence is resolved through the immutable identity tuple and
            # exact evaluator record digest. Candidate names, IDs and list
            # positions are never used to locate the CH8 input/output pair.
            _ch8_matches = _ch8_identity_index.get(_requested_identity, []) if _requested_identity else []
            _ch8_input_row, _ch8_output_row = _ch8_matches[0] if len(_ch8_matches) == 1 else (None, None)
            _bars = None; _binding = None; _source_hash = None
            if isinstance(_upstream, Mapping):
                _post = _upstream.get("post_pattern") if isinstance(_upstream.get("post_pattern"), Mapping) else {}
                _bars = _post.get("observed_ohlc_path")
                _binding = _post.get("observed_path_binding")
                _source_hash = _binding.get("declared_source_file_sha256") if isinstance(_binding, Mapping) else None
                if _candidate.get("timeframe") in (None, ""):
                    _candidate["timeframe"] = _upstream.get("timeframe")
            try:
                _contract = ch9_contract_mod.build_candidate_evidence_input(
                    ch9_candidate=_candidate, upstream_candidate=_upstream,
                    ch6_receipt=_ch6_receipt, ch7_candidate_result=_ch7_result,
                    ch7_candidate_input=_ch7_input,
                    ch8_candidate_result=_ch8_output_row, ch8_candidate_input=_ch8_input_row,
                    ch8_aggregate_result=ch8, timeframe_bars=_bars,
                    source_file_sha256=_source_hash, observed_path_binding=_binding,
                    analysis_cutoff=_analysis_cutoff, instrument=symbol, exchange=exchange,
                    mda_receipt=_mda_receipt, trust_roots=_trust_roots,
                )
            except Exception as _contract_exc:
                _contract = {"schema":"CH9_EVIDENCE_INPUT_1_2", "status":"FAILED_VALIDATION",
                    "evidence_status":"FAILED_VALIDATION", "errors":[f"CH9_EVIDENCE_CONTRACT_EXCEPTION:{type(_contract_exc).__name__}:{_contract_exc}"],
                    "missing":[], "eligible_for_ch9_rule_evaluation":False,
                    "final_lock_permitted":False, "certification_authority":"NONE"}
            _candidate["ch9_evidence_contract_result"] = _contract
            _ch9_evidence_candidates.append(_candidate)

            # Bind A-J inputs to one exact, internally derived CH3-CH4-CH5 identity.
            _wf_key, _wf_key_errors = _chapter7_identity_tuple(_candidate)
            _wf_context = None
            if _wf_key is not None:
                _wf_ch6_matches = []
                for _ch6_row in (ch6.get("candidates") or []):
                    if not isinstance(_ch6_row, Mapping):
                        continue
                    _input_candidate = _ch6_row.get("upstream_candidate_evidence_envelope")
                    if not isinstance(_input_candidate, Mapping):
                        continue
                    _input_key, _input_errors = _chapter7_identity_tuple(_input_candidate)
                    _input_sha = _ch6_row.get("upstream_candidate_evidence_envelope_sha256")
                    if (_input_key == _wf_key and _chapter7_valid_sha(_input_sha)
                            and _chapter7_canonical_sha(_input_candidate) == _input_sha):
                        _wf_ch6_matches.append((_ch6_row, _input_candidate))
                _wf_receipt_rows = _ch6_receipt_index.get(_wf_key, [])
                _wf_ch7_matches = []
                for _ch7_row in _ch7_rows:
                    if not isinstance(_ch7_row, Mapping):
                        continue
                    _ch7_input = _ch7_row.get("input_record")
                    if not isinstance(_ch7_input, Mapping):
                        continue
                    if (_chapter7_canonical_sha(_ch7_input) == _ch7_row.get("input_record_sha256")
                            and _chapter7_identity_tuple(_ch7_input)[0] == _wf_key):
                        _wf_ch7_matches.append((_ch7_input, _ch7_row))
                _wf_spec = _specialist_by_identity.get(_wf_key)
                _wf_tf = str(_candidate.get("timeframe") or (_candidate.get("ch3_ch4_ch5_candidate_identity") or {}).get("ch3", {}).get("timeframe") or "")
                _wf_ch3 = _ch3_recursive_outputs.get(_wf_tf) if isinstance(_ch3_recursive_outputs, Mapping) else None
                _wf_ch6_result_rows = []
                if len(_wf_ch6_matches) == 1:
                    _wf_ch6_row, _wf_upstream = _wf_ch6_matches[0]
                    _wf_ch6_result_rows = [_wf_ch6_row]
                else:
                    _wf_upstream = None
                if (len(_wf_ch6_matches) == 1 and len(_wf_receipt_rows) == 1 and len(_wf_ch7_matches) == 1
                        and len(_wf_ch6_result_rows) == 1 and isinstance(_wf_spec, Mapping) and isinstance(_wf_ch3, Mapping)):
                    _wf_ch7_input, _wf_ch7_row = _wf_ch7_matches[0]
                    _wf_parent = deepcopy(dict(_wf_upstream))
                    _wf_parent["chapter6_evidence_receipt"] = deepcopy(_wf_receipt_rows[0])
                    _wf_identity_sha = _wf_key[1]
                    _wf_advanced10 = _ch9_advanced_receipt(CH10_PATH, "neowave_ch10_aj_parent", _wf_upstream, _wf_identity_sha)
                    _wf_advanced11 = _ch9_advanced_receipt(CH11_PATH, "neowave_ch11_aj_parent", _wf_upstream, _wf_identity_sha)
                    _wf_advanced12 = _ch9_advanced_receipt(CH12_PATH, "neowave_ch12_aj_parent", _wf_upstream, _wf_identity_sha)
                    _wf_context = {
                        "candidate_identity": deepcopy(_candidate.get("ch3_ch4_ch5_candidate_identity")),
                        "candidate_identity_sha256": _wf_identity_sha,
                        "candidate_input_index": _wf_ch6_row.get("candidate_input_index"),  # audit metadata only
                        "ch3_output": deepcopy(_wf_ch3), "ch5_specialist": deepcopy(_wf_spec),
                        "ch6_candidate": deepcopy(_wf_ch6_result_rows[0]), "ch6_receipt": deepcopy(_wf_receipt_rows[0]),
                        "ch7_candidate": deepcopy(_wf_ch7_row), "parent_candidate": _wf_parent,
                        "ch10_candidate": _wf_advanced10, "ch11_candidate": _wf_advanced11, "ch12_candidate": _wf_advanced12,
                        "recursive_child_builder": _ch9_child_pipeline_builder,
                    }
            _ch9_workflow_contexts.append(_wf_context)
        ch9=ch9_mod.evaluate_candidates(
            _ch9_evidence_candidates,
            input_metadata=_ch9_input_metadata,
            collection_sources=_ch9_inputs.get("collection_sources", []),
            present_source_fields=_ch9_inputs.get("input_sources_present", []),
            workflow_contexts=_ch9_workflow_contexts,
            _pipeline_token=getattr(ch9_mod, "_PIPELINE_WORKFLOW_TOKEN", None),
        )
        ch9["candidate_collection_sources"] = list(_ch9_inputs.get("collection_sources", []))
        ch9["input_record_count"] = len(_ch9_evidence_candidates)
        ch9["ch6_receipt_index_summary"] = _ch6_receipt_summary
        ch9["immutable_analysis_cutoff"] = _analysis_cutoff
        ch9["mda_trust_root_status"] = _trust_roots.get("authority_activation_status")
        ch9=_chapter9_non_authorizing_envelope(ch9)
        _ch9_blockers=list(ch9.get("hard_blockers",[]))
        _ch9_holds=list(ch9.get("certification_holds",[]))
        _ch9_auth_blockers=list(ch9.get("authorization_blockers",[]))
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False
        dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH9_BASIC_NEELY_EXTENSIONS_GATE"]+_ch9_blockers+_ch9_holds+_ch9_auth_blockers))
    except Exception as exc:
        # The source collection was captured before module loading. Preserve
        # every original input even if import, evidence binding or evaluation
        # fails at aggregate scope.
        _ch9_failed_inputs = _ch9_inputs if isinstance(_ch9_inputs, Mapping) else _collect_ch9_candidate_inputs(structural_state)
        ch9=_chapter9_non_authorizing_envelope(_ch9_failure_preservation_aggregate(_ch9_failed_inputs, exc))
        ch9["hard_blockers"] = sorted(set(list(ch9.get("hard_blockers", [])) + ["CH9_ENGINE_RUNTIME_FAILURE"]))
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False; dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH9_ENGINE_RUNTIME_FAILURE","CH9_EVIDENCE_INPUT_NOT_VERIFIED"]))

    # V4.6 Chapter-10 Advanced Logic / Pattern Implication diagnostics.
    # The source-backed engine validates post-pattern implications, Power Ratings,
    # retracement contracts, Triangle thrust behaviour and Impulse/Terminal aftermath.
    # It never invents structural labels/endpoints. Observed HARD contradictions block
    # final structural lock; missing future evidence remains PENDING/UNTESTABLE.
    try:
        ch10_mod=load_support_module("neowave_ch10alr10",CH10_PATH)
        _ss10=structural_state or {}
        _cands10=_ss10.get("pattern_candidates") or _ss10.get("candidates") or _ss10.get("scenarios") or []
        if not _cands10 and _ss10.get("pattern_family"):
            _cands10=[_ss10]
        if isinstance(_cands10, Mapping):
            _cands10=[_cands10]
        _cands10=[c for c in _cands10 if isinstance(c, Mapping)]
        ch10=ch10_mod.evaluate_candidates(_cands10) if _cands10 else {
            "engine":"CH10-ALR-1.0","status":"NO_STRUCTURED_CANDIDATES","candidate_count":0,
            "candidates":[],"hard_blockers":[],"certification_holds":[],
            "coverage":{"registered_sections":38,"toc_branch_coverage_pct":100.0},
            "structural_mutation_allowed":False
        }
        _ch10_blockers=list(ch10.get("hard_blockers",[]))
        if _ch10_blockers:
            dg=dict(dg)
            dg["status"]="BLOCKED"
            dg["final_lock_permitted"]=False
            dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH10_SOURCE_HARD_RULE_FAILURE"]+_ch10_blockers))
    except Exception as exc:
        ch10={"engine":"CH10-ALR-1.0","status":"FAILED_VALIDATION","candidate_count":0,"candidates":[],"hard_blockers":["CH10_ENGINE_RUNTIME_FAILURE"],"certification_holds":[],"error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False; dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH10_ENGINE_RUNTIME_FAILURE"]))

    # Chapter 11 remains in execution order, but its results are strictly diagnostic.
    # No CH11 rule result or runtime exception may mutate the determinism gate.
    try:
        ch11_mod=load_support_module("neowave_ch11apl10",CH11_PATH)
        _ss=structural_state or {}
        _cands11=_ss.get("pattern_candidates") or _ss.get("candidates") or _ss.get("scenarios") or []
        if not _cands11 and _ss.get("pattern_family"):
            _cands11=[_ss]
        if isinstance(_cands11, Mapping):
            _cands11=[_cands11]
        _cands11=[c for c in _cands11 if isinstance(c, Mapping)]
        _ch11_raw=ch11_mod.evaluate_candidates(_cands11) if _cands11 else {
            "engine":"CH11-APL-1.1-DIAGNOSTIC-ONLY","status":"DIAGNOSTIC_ONLY",
            "diagnostic_status":"NO_STRUCTURED_CANDIDATES","candidate_count":0,
            "candidates":[],"hard_blockers":[],"diagnostic_hard_blockers":[],
            "coverage":{"registered_sections":56,"toc_branch_coverage_pct":100.0},
            "structural_mutation_allowed":False,
        }
        ch11=ch11_diagnostic_only_envelope(_ch11_raw)
    except Exception as exc:
        ch11=ch11_diagnostic_only_envelope({
            "engine":"CH11-APL-1.1-DIAGNOSTIC-ONLY","status":"FAILED_VALIDATION",
            "diagnostic_status":"FAILED_VALIDATION","candidate_count":0,"candidates":[],
            "hard_blockers":["CH11_ENGINE_RUNTIME_FAILURE"],
            "error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False,
        })

    # V4.4/V4.5 source-tightened Chapter-12 diagnostics. The module consumes only
    # structured candidates/endpoints supplied by the canonical structural layer;
    # it never invents endpoints or silently changes labels.
    try:
        ch12_mod=load_support_module("neowave_ch12st20",CH12_PATH)
        ch12_mw_contract_mod=load_support_module("neowave_ch12_mw_evidence_contract",CH12_MW_EVIDENCE_CONTRACT_PATH)
        # CH12 consumes the exact CH9 ingress ledger. Do not reconstruct the
        # candidate set with truthy aliases: every explicit source, empty source,
        # duplicate branch and malformed row must keep its original position.
        _cands=list(_ch9_inputs.get("candidates", [])) if isinstance(_ch9_inputs, Mapping) else []
        _ch12_input_metadata=[{
            "input_source_field": _ch9_inputs.get("source_fields", [])[i]
                if i < len(_ch9_inputs.get("source_fields", [])) else None,
            "source_item_index": _ch9_inputs.get("source_item_indices", [])[i]
                if i < len(_ch9_inputs.get("source_item_indices", [])) else i,
        } for i in range(len(_cands))]
        # Candidate evidence is bound only through the exact candidate ID plus
        # CH3-CH4-CH5 composite-identity digest. Ambiguous source matches remain
        # unbound; candidate-supplied CH9/CH12 evidence fields are never trusted.
        _ch9_by_mw_identity={}
        for _source_candidate in _ch9_evidence_candidates:
            if not isinstance(_source_candidate, Mapping):
                continue
            _source_id=_source_candidate.get("candidate_id")
            _source_identity=_source_candidate.get("ch3_ch4_ch5_candidate_identity_sha256")
            if not isinstance(_source_id, str) or not _source_id or not isinstance(_source_identity, str) or not _source_identity:
                continue
            _source_key=(_source_id, _source_identity)
            _ch9_by_mw_identity.setdefault(_source_key, []).append(_source_candidate)
        _mw_evidence_inputs={}
        _mw_binding_audit=[]
        for _candidate_index, _candidate_row in enumerate(_cands):
            if not isinstance(_candidate_row, Mapping):
                _mw_binding_audit.append({
                    "candidate_index":_candidate_index,
                    "input_source_field":_ch12_input_metadata[_candidate_index].get("input_source_field"),
                    "source_item_index":_ch12_input_metadata[_candidate_index].get("source_item_index"),
                    "status":"UNTESTABLE", "reason":"MALFORMED_CH12_CANDIDATE_ROW",
                    "raw_record_preservation":"DELEGATED_TO_CH12_INDEXED_REJECTION_ROW",
                })
                continue
            _mw_key=(_candidate_row.get("candidate_id"), _candidate_row.get("ch3_ch4_ch5_candidate_identity_sha256"))
            _matches=_ch9_by_mw_identity.get(_mw_key, []) if all(isinstance(x,str) and x for x in _mw_key) else []
            if len(_matches) != 1:
                _mw_binding_audit.append({"candidate_index":_candidate_index,"candidate_id":_candidate_row.get("candidate_id"),
                    "identity_sha256":_candidate_row.get("ch3_ch4_ch5_candidate_identity_sha256"),
                    "status":"UNTESTABLE","reason":"EXACT_CH9_CANDIDATE_IDENTITY_MATCH_NOT_UNIQUE","match_count":len(_matches)})
                continue
            _source_ch9=_matches[0].get("ch9_evidence_contract_result")
            _mw_contract=ch12_mw_contract_mod.build_missing_wave_evidence_input(
                ch9_evidence_input=_source_ch9, trust_roots=_trust_roots,
                expected_candidate_id=_mw_key[0], expected_identity_sha256=_mw_key[1])
            _mw_evidence_inputs[_mw_key]=_mw_contract
            _mw_binding_audit.append({"candidate_index":_candidate_index,"candidate_id":_mw_key[0],
                "identity_sha256":_mw_key[1],"status":_mw_contract.get("status"),
                "contract_sha256":_mw_contract.get("contract_sha256"),
                "errors":list(_mw_contract.get("errors") or []),
                "missing":list(_mw_contract.get("missing") or [])})
        ch12=ch12_mod.evaluate_candidates(
            _cands, missing_wave_evidence_inputs=_mw_evidence_inputs,
            trust_roots=_trust_roots, input_metadata=_ch12_input_metadata,
            collection_sources=_ch9_inputs.get("collection_sources", []),
            present_source_fields=_ch9_inputs.get("input_sources_present", [])) if _cands else {
            "engine":"CH12-ST-2.2","status":"INCOMPLETE","evidence_coverage_status":"INCOMPLETE",
            "candidate_count":0,"input_record_count":0,"preserved_record_count":0,
            "evaluated_candidate_count":0,"accepted_candidate_count":0,"rejected_candidate_count":0,
            "malformed_record_count":0,"candidate_accounting_invariant":True,
            "candidate_accounting_status":"PASS","unaccounted_input_indices":[],
            "candidate_input_indices":[],"input_order_preserved":True,"all_input_records_preserved":True,
            "candidate_input_ledger":[],"rejected_records":[],"malformed_records":[],"candidates":[],
            "hard_blockers":[],"blocking_reasons":["NO_STRUCTURED_CANDIDATES"],"final_lock_permitted":False,
            "structural_mutation_allowed":False
        }
        ch12["missing_wave_evidence_binding_audit"]=_mw_binding_audit
        ch12["missing_wave_evidence_binding_authority"]="INTERNAL_CH9_CONTRACT_PLUS_PINNED_CH6_MDA_TRUST_ROOTS"
        ch12["missing_wave_evidence_caller_assertions_accepted"]=False
        _ch12_blockers=[]
        for _row in ch12.get("candidates",[]):
            _ch12_blockers.extend(_row.get("hard_blockers",[]))
        ch12["hard_blockers"]=sorted(set(_ch12_blockers))
        ch12_gate = ch12_chapter_gate_assessment(ch12)
        ch12["chapter_gate_passed"] = ch12_gate["passed"]
        ch12["chapter_gate_blockers"] = list(ch12_gate["blockers"])
        if not ch12_gate["passed"] or _ch12_blockers:
            dg=dict(dg)
            dg["status"]="BLOCKED"
            dg["final_lock_permitted"]=False
            dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+
                ["CH12:" + str(x) for x in (list(ch12_gate["blockers"]) + _ch12_blockers)]))
    except Exception as exc:
        # Preserve the exact shared CH9 ingress source even if CH12 import,
        # evidence binding, or aggregate evaluation fails. One rejection row per
        # original input; no zero-count fallback and no silent loss.
        _ch12_failed_rows=[]
        _ch12_failed_inputs=list(_ch9_inputs.get("candidates", [])) if isinstance(_ch9_inputs, Mapping) else []
        for _ch12_i, _ch12_value in enumerate(_ch12_failed_inputs):
            _ch12_snapshot=_ch9_fullstack_snapshot(_ch12_value)
            _ch12_encoded=json.dumps(_ch12_snapshot, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True, allow_nan=False).encode("utf-8")
            _ch12_digest=hashlib.sha256(_ch12_encoded).hexdigest()
            _ch12_field=_ch9_inputs.get("source_fields", [])
            _ch12_local=_ch9_inputs.get("source_item_indices", [])
            _ch12_failed_rows.append({
                "engine":"CH12-ST-2.2", "input_index":_ch12_i,
                "input_source_field":_ch12_field[_ch12_i] if _ch12_i < len(_ch12_field) else None,
                "source_item_index":_ch12_local[_ch12_i] if _ch12_i < len(_ch12_local) else _ch12_i,
                "candidate_id":_ch12_value.get("candidate_id") if isinstance(_ch12_value, Mapping) and isinstance(_ch12_value.get("candidate_id"), str) else None,
                "status":"BLOCKED", "diagnostic_status":"BLOCKED", "admission_status":"REJECTED",
                "malformed_record":not isinstance(_ch12_value, Mapping),
                "malformed_reason":"CH12_FULLSTACK_EVALUATION_EXCEPTION",
                "rejection_reason":{"code":"CH12_FULLSTACK_EVALUATION_EXCEPTION","detail":f"{type(exc).__name__}: {exc}"},
                "validation_errors":[{"path":"$","code":"CH12_FULLSTACK_EVALUATION_EXCEPTION","actual_type":type(exc).__name__}],
                "record_hash":_ch12_digest, "input_record_sha256":_ch12_digest,
                "record_hash_algorithm":"SHA256", "record_hash_basis":"CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1",
                "raw_record_snapshot":_ch12_snapshot,
                "raw_record_snapshot_complete":_ch9_snapshot_complete(_ch12_snapshot),
                "raw_record_preserved":True, "hash_computed_before_normalization":True,
                "evidence_contract_status":"UNTESTABLE", "hard_blockers":["CH12_ENGINE_RUNTIME_FAILURE"],
                "final_lock_permitted":False,"certification_authority":"NONE","structural_mutation_allowed":False,
            })
        _ch12_count=len(_ch12_failed_rows)
        _ch12_indices=[x["input_index"] for x in _ch12_failed_rows]
        _ch12_accounting=(len(_ch12_failed_rows)==_ch12_count and _ch12_indices==list(range(_ch12_count)))
        ch12={"engine":"CH12-ST-2.2","status":"BLOCKED","evidence_coverage_status":"BLOCKED",
              "candidate_count":_ch12_count,"input_record_count":_ch12_count,"preserved_record_count":_ch12_count,
              "evaluated_candidate_count":0,"accepted_candidate_count":0,"rejected_candidate_count":_ch12_count,
              "malformed_record_count":sum(row.get("malformed_record") is True for row in _ch12_failed_rows),
              "candidate_accounting_invariant":_ch12_accounting,
              "candidate_accounting_status":"PASS" if _ch12_accounting else "FAIL",
              "candidate_input_indices":_ch12_indices,"unaccounted_input_indices":[],
              "all_input_records_preserved":_ch12_accounting,"input_order_preserved":_ch12_accounting,
              "candidate_input_ledger":[{
                  "input_index":row.get("input_index"),"input_source_field":row.get("input_source_field"),
                  "source_item_index":row.get("source_item_index"),"candidate_id":row.get("candidate_id"),
                  "record_hash":row.get("record_hash"),"record_hash_basis":row.get("record_hash_basis"),
                  "admission_status":row.get("admission_status"),"malformed_record":row.get("malformed_record"),
                  "rejection_reason":row.get("rejection_reason"),
              } for row in _ch12_failed_rows],
              "candidate_collection_sources":list(_ch9_inputs.get("collection_sources", [])) if isinstance(_ch9_inputs, Mapping) else [],
              "present_input_source_fields":list(_ch9_inputs.get("input_sources_present", [])) if isinstance(_ch9_inputs, Mapping) else [],
              "candidates":_ch12_failed_rows,"rejected_records":_ch12_failed_rows,
              "malformed_records":[row for row in _ch12_failed_rows if row.get("malformed_record") is True],
              "hard_blockers":["CH12_ENGINE_RUNTIME_FAILURE"],
              "blocking_reasons":["CH12_ENGINE_RUNTIME_FAILURE"],
              "chapter_gate_passed":False,
              "chapter_gate_blockers":["CH12_ENGINE_RUNTIME_FAILURE"],
              "final_lock_permitted":False,
              "error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
        dg=dict(dg); dg["status"]="BLOCKED"; dg["final_lock_permitted"]=False; dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+["CH12_ENGINE_RUNTIME_FAILURE"]))

    dsee_summary={
        "engine":dsee_full.get("engine"),"status":dsee_full.get("status"),"determinism_sha256":dsee_full.get("determinism_sha256"),
        "blocked_timeframes":dsee_full.get("blocked_timeframes",[]),
        "timeframes":{tf:{"status":row.get("status"),"bars":row.get("bars"),"ambiguity_count":row.get("ambiguity_count"),"determinism_sha256":row.get("determinism_sha256"),"pivot_candidates":len(row.get("pivot_candidates",[])),"swing_candidates":len(row.get("swing_candidates",[]))} for tf,row in (dsee_full.get("timeframes") or {}).items() if isinstance(row,Mapping)},
        "structural_mutation_allowed":False,
    }

    families: Dict[str,Any]={}
    unavailable: Dict[str,str]={}
    not_applicable=[]

    families["forecast_first"] = forecast_first_plane
    if not str(forecast_first_plane.get("status","")).startswith("PROVISIONAL"):
        # Forecast limitations are explicit and do not become structural chapter blockers.
        families["forecast_first_status"] = forecast_first_plane.get("status")
    families["market"]={"exchange":exchange,"symbol":symbol,"current_price":current_price,"manifest_status":(manifest or {}).get("status"),"manifest_engine":(manifest or {}).get("engine"),"data_as_of":str(daily["Timestamp"].iloc[-1]) if not daily.empty else None}
    if range_ohlc_runtime_receipt is not None:
        families["raw_ohlc_range_channel"] = range_ohlc_runtime_receipt
    families["structural"]=dict(structural_state or {})
    if not structural_state:unavailable["structural"]="Canonical NEOWAVE structural_state not supplied by structural engine."

    families["deterministic_structural_evidence"]=dsee_summary
    families["time_price_proportionality"]=tpp
    families["post_pattern_confirmation"]=ppc
    families["mtf_structural_alignment"]=msa
    families["determinism_gate"]=dg
    families["chapter3_preliminary_analysis"]=ch3
    families["neely_impulse_corrective_classification"]=neely_classification
    families["chapter5_central_considerations"]=ch5
    families["chapter5_specialist_evidence_bridge"]=ch5.get("specialist_evidence_bridge",{})
    families["chapter5_remaining_holds"]=ch5_remaining_holds
    families["chapter6_post_constructive_rules"]=ch6
    families["chapter7_conclusions"]=ch7
    families["non_gating_chapter_evidence"]={
        "policy":"CH7_STRUCTURAL_EVIDENCE_ONLY_NO_FINAL_LOCK_GRANT_OR_VETO",
        "CH7_CONCLUSIONS":{
            "status":ch7.get("status","NOT_EVALUATED"),
            "candidate_count":ch7.get("candidate_count",0),
            "hard_blockers":list(ch7.get("hard_blockers") or []),
            "gating_role":"NON_GATING_DIAGNOSTIC",
            "final_lock_permitted":False,
            "final_lock_grant_authority":False,
            "final_lock_veto_authority":False,
            "certification_authority":"NONE",
        },
    }
    families["chapter8_complex_construction"]=ch8
    families["chapter9_basic_neely_extensions"]=ch9
    families["chapter10_advanced_logic_rules"]=ch10
    families["chapter11_advanced_progress_labels"]=ch11
    families["chapter12_source_tightening"]=ch12

    # MFE-MTF is a supporting forecast layer. It may operate while parent
    # structural certification is blocked/provisional, but it cannot mutate or
    # promote the canonical structural state. 15M remains optional; 1H/3H/1D
    # remain canonical inputs but MFE interpretation is independently non-certifying.
    try:
        mfe_mod=load_support_module("neowave_mfe_15m",MFE15_PATH)
        _scenario_rows=(structural_state or {}).get("scenario_registry") or (structural_state or {}).get("scenarios") or (structural_state or {}).get("hypotheses") or []
        if isinstance(_scenario_rows, Mapping):
            _scenario_rows=[dict(v, id=k) for k,v in _scenario_rows.items() if isinstance(v, Mapping)]
        _scenario_rows=[x for x in _scenario_rows if isinstance(x, Mapping)]
        _mfe_frames={tf:frames.get(tf) for tf in ("15M","1H","3H","1D")}
        families["mfe_mtf"]=mfe_mod.forecast_mtf_all(
            _mfe_frames, _scenario_rows, exchange=exchange,
            analysis_cutoff=(manifest or {}).get("analysis_cutoff"),
            sde_evidence=sde_evidence, csea_state=structural_state,
            strict_cross_engine_reconciliation=True,
            enforce_forecast_integrity=True,
            expected_latest_completed_bar=(manifest or {}).get("latest_completed_bar"),
        )
        families["mfe_15m"]=(families["mfe_mtf"].get("timeframes") or {}).get("15M") or {
            "engine":"MFE-15M-1.4-PIVOT-BASED-CURRENT-LEG","status":"LIMITED_NO_15M","timeframe":"15M","forecast_count":0,"active_count":0,
            "scenarios":[],"by_scenario":{},"structural_mutation_allowed":False,
            "claim_boundary":"15M next-event scenario forecast only; no structural certification.",
            "calibration_status":"UN_CALIBRATED_HEURISTIC_V1"
        }
        atomic_json(outdir/"MFE_15M_FORECAST.json",families["mfe_15m"])
        atomic_json(outdir/"MFE_MTF_FORECAST.json",families["mfe_mtf"])
    except Exception as exc:
        _err={"engine":"MFE-MTF-1.5-CLOSE-LEG-SCOPE-RECONCILIATION","status":"FAILED_VALIDATION","timeframes":{},"active_timeframes":[],"error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
        families["mfe_mtf"]=_err
        families["mfe_15m"]={"engine":"MFE-15M-1.4-PIVOT-BASED-CURRENT-LEG","status":"FAILED_VALIDATION","timeframe":"15M","forecast_count":0,"active_count":0,"scenarios":[],"by_scenario":{},"error":_err["error"],"structural_mutation_allowed":False}

    # Calculate technical metrics for every available canonical timeframe.
    tf_metrics={}
    for tf in ["1M","1W","1D","3H","1H"]:
        f=frames.get(tf)
        if f is not None and not f.empty:tf_metrics[tf]=technical_metrics(f,tf)
    families["technical"]={"timeframes":tf_metrics}
    if not tf_metrics:unavailable["technical"]="No canonical OHLC frames."
    # Late-stage extension / exhaustion screen is supporting intelligence only.
    # It cannot mutate CSEA/SCG/MQG/LEVEL_LOCK structural state.
    try:
        lse_mod=load_support_module("neowave_late_stage_extension",LSE_PATH)
        families["late_stage_extension"]=lse_mod.run_late_stage_extension_screen(frames=frames, structural_state=structural_state)
        if families["late_stage_extension"].get("status")!="COMPUTED_VALID":
            unavailable["late_stage_extension"]=families["late_stage_extension"].get("status","SOURCE_NOT_AVAILABLE")
    except Exception as exc:
        families["late_stage_extension"]={"engine":"LSE-1.0-LATE-STAGE-EXTENSION-SCREEN","status":"FAILED_VALIDATION","error":f"{type(exc).__name__}: {exc}","structural_mutation_allowed":False}
        unavailable["late_stage_extension"]="Late-stage extension screen failed validation."
    families["volume"]={"daily":volume_metrics(daily) if len(daily)>=20 and daily["Volume"].notna().sum()>=20 else {}}
    if not families["volume"]["daily"]:unavailable["volume"]="Insufficient daily volume history."

    delivery_for_metrics=attach_delivery_close(delivery_df if delivery_df is not None else pd.DataFrame(),daily)
    families["participation"]=participation_metrics(delivery_for_metrics)
    if families["participation"].get("status")!="COMPUTED_VALID":unavailable["participation"]="Exchange delivery data unavailable/insufficient after DPA-1.0 autofetch."

    if benchmark_df is not None and not benchmark_df.empty and not daily.empty:families["relative_strength"]={"vs_market":rs_metrics(daily,benchmark_df,"market")}
    else:families["relative_strength"]={}; unavailable["relative_strength"]="Benchmark history unavailable after BRA-1.0 autofetch."
    if sector_benchmark_df is not None and not sector_benchmark_df.empty and not daily.empty:
        families.setdefault("relative_strength",{})["vs_sector"]=rs_metrics(daily,sector_benchmark_df,"sector")

    if sector_intelligence_input:
        families["sector_intelligence"]=compute_sector_intelligence(
            sector_intelligence_input, symbol, (families.get("relative_strength",{}) or {}).get("vs_sector",{})
        )
    else:
        families["sector_intelligence"]={}
        unavailable["sector_intelligence"]="Authorized sector-intelligence input not supplied."

    families["context_autofetch"]=context_manifest

    families["execution"]=execution_metrics(daily,position_value_inr) if not daily.empty else {}
    if not families["execution"]:unavailable["execution"]="Daily OHLCV unavailable."
    atr14=(families.get("technical",{}).get("timeframes",{}).get("1D",{}) or {}).get("atr14")
    # Structural levels flexible extraction.
    levels={}
    if structural_state:
        levels=extract_structural_levels(structural_state)
    entry=current_price; inv=levels.get("structural_invalidation") if isinstance(levels,dict) else None
    targets=[]
    if isinstance(levels,dict):
        for k in sorted(levels):
            if "target" in str(k).lower() and safe_float(levels[k]) is not None:targets.append(float(levels[k]))
    families["risk_geometry"]=reward_risk(entry,inv,targets,atr14)
    if families["risk_geometry"].get("status")!="COMPUTED_VALID":unavailable["risk_geometry"]="Structural invalidation/targets not available."

    families["financial"]=financial_metrics(financials)
    if families["financial"].get("status")!="COMPUTED_VALID":unavailable["financial"]="Financial statements not supplied/parsed."

    # Research facts are already sourced/assessed by the research layer.
    for name,key in [
        ("research_business","business_quality"),("research_management","management_wtt"),("research_forensic","forensic_state"),
        ("research_macro","macro_transmission"),("research_catalyst","catalysts"),("research_stress","correlated_stress"),
        ("research_valuation","valuation"),("sector_facts","sector_specific")
    ]:
        families[name]=research_facts.get(key,{})
        if not families[name]:unavailable[name]=f"{key} research facts unavailable."

    families["derivatives"]=dict(derivatives or {})
    if not derivatives: not_applicable.append("derivatives")
    families["order_flow"]=dict(order_flow or {})
    if not order_flow: unavailable["order_flow"]="Optional tick/aggressor-classified order-flow feed not connected; OHLCV inference prohibited."
    families["slb"]=dict(slb or {})
    if not slb:not_applicable.append("slb")

    consistency=cross_field_consistency(structural_state or {},current_price)
    families["hard_gates"]={
        "CH3_PRELIMINARY_ANALYSIS":"FAIL" if ch3.get("hard_blockers") or not ch3.get("final_lock_permitted") else ch3.get("status","NOT_EVALUATED"),
        "DATA_VALID":"PASS" if not daily.empty else "FAIL",
        "STRUCTURAL_STATE_AVAILABLE":"PASS" if structural_state else "FAIL",
        "CROSS_FIELD_STATE_CONSISTENCY":consistency["status"],
        "STRUCTURAL_INVALIDATION":"UNKNOWN" if not structural_state else structural_state.get("structural_invalidation_status","NOT_EVALUATED"),
        "DETERMINISM_GATE":dg.get("status","BLOCKED"),
        "CH4_INTERMEDIARY_OBSERVATIONS":"PASS" if ch4.get("candidate_evidence_gate_pass") is True else ("FAIL" if ch4.get("hard_blockers") else ch4.get("status","NOT_EVALUATED")),
        "CH5_CENTRAL_CONSIDERATIONS":"FAIL" if ch5.get("hard_blockers") else ch5.get("status","NOT_EVALUATED"),
        "CH6_POST_CONSTRUCTIVE_LOGIC":"FAIL" if ch6.get("hard_blockers") else ch6.get("status","NOT_EVALUATED"),
        "CH8_COMPLEX_CONSTRUCTION":"BLOCKED" if ch8.get("final_lock_permitted") is not True else ch8.get("status","NOT_EVALUATED"),
        "CH8_DIAGNOSTIC_STATUS":ch8.get("diagnostic_status", ch8.get("status","NOT_EVALUATED")),
        "CH8_AUTHORIZATION":"BLOCKED" if ch8.get("authorization_status") == "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE" else "NOT_EVALUATED",
        "CH9_BASIC_NEELY_EXTENSIONS":"BLOCKED" if not ch9.get("final_lock_permitted", False) else ("FAIL" if ch9.get("hard_blockers") else ch9.get("status","NOT_EVALUATED")),
        "CH9_DIAGNOSTIC_STATUS":ch9.get("diagnostic_status", ch9.get("status","NOT_EVALUATED")),
        "CH9_AUTHORIZATION":"BLOCKED" if not ch9.get("final_lock_permitted", False) else "NOT_EVALUATED",
        "CH10_ADVANCED_LOGIC_RULES":"FAIL" if ch10.get("hard_blockers") else ch10.get("status","NOT_EVALUATED"),
        "CH12_SOURCE_TIGHTENING": ch12.get("status", "NOT_EVALUATED") if ch12.get("final_lock_permitted") is True else ("BLOCKED" if ch12.get("status") == "BLOCKED" else ch12.get("status", "INCOMPLETE"))
    }
    # Mandatory ordered chapter gate. CH4 is required to pass its candidate-evidence
    # contract, but it never grants or vetoes final lock itself; every other active
    # certifying chapter must explicitly return final_lock_permitted=True.
    chapter_gate_objects=[
        ("CH3_PRELIMINARY_ANALYSIS", ch3),
        ("CH4_INTERMEDIARY_OBSERVATIONS", ch4),
        ("CH5_CENTRAL_CONSIDERATIONS", ch5),
        ("CH6_POST_CONSTRUCTIVE_LOGIC", ch6),
        ("CH8_COMPLEX_CONSTRUCTION", ch8),
        ("CH9_BASIC_NEELY_EXTENSIONS", ch9),
        ("CH10_ADVANCED_LOGIC_RULES", ch10),
        ("CH12_SOURCE_TIGHTENING", ch12),
    ]
    chapter_gate_failures=ordered_chapter_gate_failures(chapter_gate_objects)
    if chapter_gate_failures:
        dg=dict(dg)
        dg["status"]="BLOCKED"
        dg["final_lock_permitted"]=False
        dg["blockers"]=sorted(set(list(dg.get("blockers",[]))+[g+"_GATE_NOT_PASSED" for g in chapter_gate_failures]))

    # MQG-1.0 first evaluates structural assurance; research completeness is finalized after all families exist.
    mqg_mod=load_mqg_module()
    structural_assurance=mqg_mod.structural_assurance(structural_state or {}, manifest or {})
    families["structural_integrity"]=structural_assurance
    families["hard_gates"]["STRUCTURAL_READINESS"]=structural_assurance.get("status")
    families["chapter_execution"]={
        "order":list(CHAPTER_EXECUTION_ORDER),
        "gate_failures":list(chapter_gate_failures),
        "ch8_authorization_containment": {
            "diagnostics_preserved": True,
            "diagnostic_status": ch8.get("diagnostic_status", ch8.get("status", "NOT_EVALUATED")),
            "authorization_status": ch8.get("authorization_status", "NOT_EVALUATED"),
            "final_lock_permitted": False,
            "reason": "CH8_UPSTREAM_EVIDENCE_BRIDGE_NOT_IMPLEMENTED",
            "chapter8_remains_active_required_gate": True,
        },
        "ch9_authorization_containment": {
            "diagnostics_preserved": True,
            "diagnostic_status": ch9.get("diagnostic_status", ch9.get("status", "NOT_EVALUATED")),
            "authorization_status": ch9.get("authorization_status", "NOT_EVALUATED"),
            "evidence_contract_schema": ch9.get("evidence_contract_schema", "CH9_EVIDENCE_INPUT_1_2"),
            "evidence_contract_status": ch9.get("evidence_contract_status", "UNTESTABLE"),
            "evidence_contract_missing": sorted({str(reason) for row in ch9.get("candidates", []) if isinstance(row, Mapping) for reason in ((row.get("evidence_contract") or {}).get("missing") or [])}),
            "evidence_contract_errors": sorted({str(reason) for row in ch9.get("candidates", []) if isinstance(row, Mapping) for reason in ((row.get("evidence_contract") or {}).get("errors") or [])}),
            "locking_workflow": {
                "engine": "CH9-AJ-WORKFLOW-1.0-ACTUAL-ORDERED-CONTROLLED-COMPACTION-RECURSIVE-REASSESSMENT",
                "candidate_workflow_count": sum(1 for row in ch9.get("candidates", []) if isinstance(row, Mapping) and isinstance(row.get("locking_workflow_execution"), Mapping)),
                "status_counts": {state: sum(1 for row in ch9.get("candidates", []) if isinstance(row, Mapping)
                    and isinstance(row.get("locking_workflow_execution"), Mapping)
                    and str(row["locking_workflow_execution"].get("status") or "UNTESTABLE").upper() == state)
                    for state in ("PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED")},
                "candidates": [
                    {"input_index": row.get("input_index"), "candidate_id": row.get("candidate_id"),
                     "candidate_identity_sha256": (row.get("locking_workflow_execution") or {}).get("candidate_identity_sha256"),
                     "status": (row.get("locking_workflow_execution") or {}).get("status"),
                     "step_statuses": {step.get("step"): step.get("status") for step in ((row.get("locking_workflow_execution") or {}).get("steps") or []) if isinstance(step, Mapping)},
                     "step_reasons": {step.get("step"): step.get("reason_code") for step in ((row.get("locking_workflow_execution") or {}).get("steps") or []) if isinstance(step, Mapping)},
                     "recursive_reassessment": {
                         "status": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("status"),
                         "iterations_executed": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("iterations_executed"),
                         "child_identity_count": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("child_identity_count"),
                         "stable": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("stable"),
                         "stability_scope": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("stability_scope"),
                         "terminal_leaf_count": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("terminal_leaf_count"),
                         "trace_row_count": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("trace_row_count"),
                         "trace": deepcopy(((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("trace", [])),
                         "convergence_receipt": deepcopy(((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("convergence_receipt")),
                         "convergence_receipt_sha256": (((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("convergence_receipt") or {}).get("receipt_sha256"),
                         "caller_convergence_receipt_accepted": ((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("caller_convergence_receipt_accepted"),
                         "holds": deepcopy(((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("holds", [])),
                         "blockers": deepcopy(((row.get("locking_workflow_execution") or {}).get("recursive_reassessment") or {}).get("blockers", [])),
                     }}
                    for row in ch9.get("candidates", []) if isinstance(row, Mapping) and isinstance(row.get("locking_workflow_execution"), Mapping)
                ],
                "caller_assertions_accepted": False, "parent_ch6_receipt_reuse_permitted": False,
                "final_lock_permitted": False, "certification_authority": "NONE",
            },
            "candidate_evidence_summaries": [
                {"input_index": row.get("input_index"), "input_source_field": row.get("input_source_field"),
                 "source_item_index": row.get("source_item_index"), "candidate_id": row.get("candidate_id"),
                 "record_hash": row.get("record_hash"), "admission_status": row.get("admission_status", "ACCEPTED"),
                 "rejection_reason": row.get("rejection_reason"),
                 "evidence_status": row.get("evidence_contract_status", "UNTESTABLE"),
                 "contract_sha256": (row.get("evidence_contract") or {}).get("contract_sha256"),
                 "missing_count": len((row.get("evidence_contract") or {}).get("missing") or []),
                 "error_count": len((row.get("evidence_contract") or {}).get("errors") or [])}
                for row in ch9.get("candidates", []) if isinstance(row, Mapping)
            ],
            "input_preservation": {
                "input_record_count": ch9.get("input_record_count", ch9.get("candidate_count", 0)),
                "preserved_record_count": ch9.get("preserved_record_count", 0),
                "accepted_candidate_count": ch9.get("accepted_candidate_count", 0),
                "rejected_candidate_count": ch9.get("rejected_candidate_count", 0),
                "malformed_record_count": ch9.get("malformed_record_count", 0),
                "candidate_accounting_invariant": ch9.get("candidate_accounting_invariant", False),
                "candidate_accounting_status": ch9.get("candidate_accounting_status", "UNTESTABLE"),
                "input_order_preserved": ch9.get("input_order_preserved", False),
                "unaccounted_input_indices": list(ch9.get("unaccounted_input_indices", [])),
                "candidate_input_ledger": list(ch9.get("candidate_input_ledger", [])),
                "rejected_records": [
                    {"input_index": row.get("input_index"), "input_source_field": row.get("input_source_field"),
                     "source_item_index": row.get("source_item_index"), "record_hash": row.get("record_hash"),
                     "record_hash_basis": row.get("record_hash_basis"), "raw_record_snapshot": row.get("raw_record_snapshot"),
                     "raw_record_snapshot_complete": row.get("raw_record_snapshot_complete"),
                     "rejection_reason": row.get("rejection_reason"), "validation_errors": row.get("validation_errors", [])}
                    for row in ch9.get("rejected_records", []) if isinstance(row, Mapping)
                ],
            },
            "candidate_collection_sources": list(ch9.get("candidate_collection_sources", [])),
            "production_trust_root_status": ch9.get("mda_trust_root_status", "UNAVAILABLE"),
            "final_lock_permitted": False,
            "reason": "CH9_EVIDENCE_INPUT_NOT_VERIFIED_OR_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY",
            "chapter9_remains_active_required_gate": True,
        },
        "ch11_authorization_containment": {
            "diagnostics_preserved": True,
            "diagnostic_status": ch11.get("diagnostic_status", "NOT_EVALUATED"),
            "authorization_mode": "DIAGNOSTIC_ONLY",
            "gate_effect": "DIAGNOSTIC_ONLY",
            "certification_evidence_eligible": False,
            "recursive_certification_evidence": False,
            "final_lock_permitted": False,
            "final_lock_grant_authority": False,
            "final_lock_veto_authority": False,
            "certification_authority": "NONE",
            "chapter11_remains_in_execution_order": True,
            "chapter11_is_active_required_gate": False,
            "reason": "CH11_DIAGNOSTIC_PASS_IS_NOT_CERTIFICATION_EVIDENCE",
        },
        "chapter_statuses":{
            "CH7_CONCLUSIONS": ch7.get("status", "NOT_EVALUATED"),
            "CH11_ADVANCED_PROGRESS_LABELS_DIAGNOSTIC": ch11.get("diagnostic_status", "NOT_EVALUATED"),
            "CH11_ADVANCED_PROGRESS_LABELS_AUTHORIZATION": "DIAGNOSTIC_ONLY",
            "CH8_COMPLEX_CONSTRUCTION_DIAGNOSTIC": ch8.get("diagnostic_status", ch8.get("status", "NOT_EVALUATED")),
            "CH8_COMPLEX_CONSTRUCTION_AUTHORIZATION": ch8.get("authorization_status", "NOT_EVALUATED"),
            "CH9_BASIC_NEELY_EXTENSIONS_DIAGNOSTIC": ch9.get("diagnostic_status", ch9.get("status", "NOT_EVALUATED")),
            "CH9_BASIC_NEELY_EXTENSIONS_AUTHORIZATION": ch9.get("authorization_status", "NOT_EVALUATED"),
            "CH12_SOURCE_TIGHTENING": ch12.get("status", "NOT_EVALUATED"),
        },
        "chapter_evidence_coverage":{
            "CH4_INTERMEDIARY_OBSERVATIONS": "REQUIRED_CANDIDATE_EVIDENCE_GATE_NO_FINAL_LOCK_GRANT_OR_VETO_AUTHORITY",
            "CH7_CONCLUSIONS": "STRUCTURAL_EVIDENCE_ONLY_NON_GATING",
            "CH11_ADVANCED_PROGRESS_LABELS": "EXECUTION_AND_DIAGNOSTICS_PRESERVED; DIAGNOSTIC_ONLY; CH11_PASS_CANNOT_GRANT_VETO_SATISFY_OR_BLOCK_FINALIZATION; RECURSIVE_CH9_CONSUMPTION_EXCLUDED",
            "CH8_COMPLEX_CONSTRUCTION": "EXECUTION_AND_DIAGNOSTICS_PRESERVED; ACTIVE_GATE_BLOCKED_UNTIL_EXACT_UPSTREAM_EVIDENCE_BRIDGE; CH8_PASS_CANNOT_GRANT_FINAL_LOCK",
            "CH9_BASIC_NEELY_EXTENSIONS": "EXECUTION_AND_61_RULE_DIAGNOSTICS_PRESERVED; CH9_EVIDENCE_INPUT_1_2_BINDS_EXACT_CH3_CH5_CH6_CH7_CH8_OHLC_PIVOT_TIMEFRAME_CUTOFF; AUTHORITY_REMAINS_WITHHELD_UNTIL_EXTERNAL_MDA_TRUST_ROOTS_AND_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY",
            "CH12_SOURCE_TIGHTENING": ch12.get("evidence_coverage_status", "NOT_EVALUATED"),
        },
        "non_gating_chapters": list(NON_GATING_CHAPTERS),
        "active_finalization_gate_order": list(ACTIVE_FINALIZATION_GATE_ORDER),
        "all_gates_passed":not chapter_gate_failures,
        "finalization_prerequisite":("PASS" if not chapter_gate_failures else "BLOCKED"),
    }
    families["hard_gates"]["FINALIZATION_SEQUENCE"]="PENDING_AFTER_MQG"

    # Scores: keep structural separate; supporting evidence never rescues structural failure.
    technical_score=quality_score_from_technical((families.get("technical",{}).get("timeframes",{}).get("1D",{}) or {}))
    part_score=families.get("participation",{}).get("participation_confirmation_score")
    exec_score=families.get("execution",{}).get("execution_quality_score")
    fin=families.get("financial",{}); fin_comps=[]
    for key,transform in [
        ("roe_pct",lambda v:np.clip(v/25*100,0,100)),("roic_pct",lambda v:np.clip(v/20*100,0,100)),
        ("cfo_pat_ratio",lambda v:np.clip(v*70,0,100)),("net_debt_ebitda",lambda v:np.clip(100-v*25,0,100))
    ]:
        val=safe_float(fin.get(key));
        if val is not None:fin_comps.append(float(transform(val)))
    fundamental_score=safe_float(np.mean(fin_comps)) if fin_comps else None
    sector_alignment_score=((families.get("sector_intelligence") or {}).get("alignment") or {}).get("sector_alignment_score")
    lse_score=(families.get("late_stage_extension") or {}).get("screen_score")
    lse_coverage=(families.get("late_stage_extension") or {}).get("coverage_pct")
    families["scores"]={
        "technical_confirmation_score":technical_score,
        "participation_score":part_score,
        "execution_quality_score":exec_score,
        "fundamental_quality_proxy":fundamental_score,
        "sector_alignment_score":sector_alignment_score,
        "late_stage_extension_score":lse_score,
        "late_stage_extension_coverage_pct":lse_coverage,
        "score_note":"Availability-aware analytical scores; not probability of profit. Late-stage extension is supporting intelligence only; structural confidence remains separate and supporting evidence cannot rescue or rewrite a structural rule."
    }
    families["conflicts"]={"cross_field":consistency,"material_conflicts":research_facts.get("evidence_conflicts",[])}
    # Supporting/research forecast and delta records are retained as evidence only.
    # They are never allowed to define structural identity or governed targets.
    families["research_forecast_supporting"]=deepcopy(research_facts.get("forecast_record",{}))
    families["research_delta_supporting"]=deepcopy(research_facts.get("delta_log",[]))
    families["outcome"]=research_facts.get("outcome_evaluation",{})

    effective_sector=sector or (((families.get("sector_intelligence") or {}).get("sector_identity") or {}).get("sector"))
    adapter=detect_sector_adapter(effective_sector,business_tags)
    master_quality=mqg_mod.master_quality_gate(structural=structural_state or {},manifest=manifest or {},families=families,research_facts=research_facts,infographic_renderer_available=AIR2_PATH.exists())
    master_quality["determinism_gate"]=dg
    if not dg.get("final_lock_permitted",False):
        master_quality["final_structural_lock_permitted"]=False
        master_quality["investment_stance_permitted"]=False
        if master_quality.get("overall_status") not in {"BLOCKED_NO_MARKET_DATA","PROVISIONAL_OR_BLOCKED_STRUCTURE"}:
            master_quality["overall_status"]="PROVISIONAL_OR_BLOCKED_DETERMINISM"
    finalization={
        "engine":"FINALIZATION-1.0",
        "required_chapter_order":list(CHAPTER_EXECUTION_ORDER),
        "active_finalization_gate_order":list(ACTIVE_FINALIZATION_GATE_ORDER),
        "non_gating_chapters":list(NON_GATING_CHAPTERS),
        "chapter_gates_passed":not chapter_gate_failures,
        "determinism_gate_passed":bool(dg.get("final_lock_permitted",False)),
        "structural_readiness":structural_assurance.get("status"),
        "status":"PASS" if (not chapter_gate_failures and dg.get("final_lock_permitted",False) and structural_assurance.get("status") in ("PASS","READY")) else "BLOCKED",
        "actionable_decision_map_permitted":False,
        "finalized_levels_permitted":False,
    }
    if finalization["status"]=="PASS":
        finalization["actionable_decision_map_permitted"]=bool(master_quality.get("investment_stance_permitted",False))
        finalization["finalized_levels_permitted"]=True
    families["finalization"]=finalization
    families["hard_gates"]["FINALIZATION_SEQUENCE"]=finalization["status"]

    # Attach the final certification result as non-gating context. Forecast branch
    # values/eligibility are not recomputed, removed, relabelled or promoted here.
    if forecast_first_mod is not None:
        try:
            _cert_context={
                "status": finalization.get("status", "BLOCKED"),
                "final_lock_permitted": finalization.get("finalized_levels_permitted") is True,
                "blockers": list(chapter_gate_failures or []) + list(dg.get("blockers") or []),
            }
            forecast_first_plane=forecast_first_mod.attach_certification_context(forecast_first_plane,_cert_context)
            forecast_first_validation=forecast_first_mod.validate_forecast_first_plane(forecast_first_plane)
            families["forecast_first"] = forecast_first_plane
            families["forecast_first_validation"] = forecast_first_validation
            atomic_json(outdir/"FORECAST_FIRST_PLANE.json",forecast_first_plane)
            atomic_json(outdir/"FORECAST_FIRST_PLANE_VALIDATION.json",forecast_first_validation)
        except Exception as exc:
            # Certification-context attachment failure is visible but does not
            # overwrite the already persisted, independently generated forecast.
            families["forecast_first_certification_context_attachment"]={
                "status":"FAILED_VALIDATION","error":f"{type(exc).__name__}: {exc}",
                "gating_applied_to_forecast":False,"structural_mutation_allowed":False}

    structural_certification=master_quality.get("structural_certification", structural_assurance)
    structural_certification["determinism_gate"]=dg
    families["structural_certification"]=structural_certification
    families["master_quality_gate"]=master_quality

    # V4.17-M3 governed structural identity / developmental-target layer. This is
    # downstream of CH3-CH12 and SCG/MQG and cannot mutate the canonical state.
    gsi_mod=load_support_module("neowave_governed_structure_layer", GOVERNED_STRUCTURE_PATH)
    governed_structure=gsi_mod.build_governed_structure(structural=structural_state or {}, families=families)
    families["structural_identity"]=governed_structure.get("structural_identity",{})
    families["governed_targets"]=governed_structure.get("targets",{})
    families["forecast"]=gsi_mod.forecast_from_governed_state(governed_structure)
    families["delta"]=gsi_mod.delta_governed_states(research_facts.get("prior_governed_structure"), governed_structure)
    families["disclosure"]=gsi_mod.build_disclosure(governed_structure)
    completed_bar_lineage={tf:{"rows":int(len(df)) if isinstance(df,pd.DataFrame) else 0,"last_timestamp":str(df["Timestamp"].iloc[-1]) if isinstance(df,pd.DataFrame) and not df.empty and "Timestamp" in df.columns else None} for tf,df in frames.items()}
    families["audit_lineage"]=gsi_mod.build_lineage_audit(
        governed=governed_structure, structural=structural_state or {}, families=families,
        completed_bars=completed_bar_lineage, manifest=manifest,
        engine_versions={"csea":(structural_state or {}).get("engine"),"scg":structural_certification.get("engine"),"mqg":master_quality.get("engine"),"nrve":nrve_v2.get("engine"),"air":"AIR-2.1"},
    )
    atomic_json(outdir/"STRUCTURAL_IDENTITY.json",families["structural_identity"])
    atomic_json(outdir/"GOVERNED_TARGETS.json",families["governed_targets"])
    atomic_json(outdir/"STRUCTURAL_DISCLOSURE.json",families["disclosure"])
    atomic_json(outdir/"STRUCTURAL_LINEAGE_AUDIT.json",families["audit_lineage"])
    plan=plan_infographics(families,unavailable,not_applicable)
    runtime_states=build_runtime_states(families,unavailable,not_applicable)
    coverage={
        "total_runtime_metrics":len(runtime_states),
        "render_eligible_metrics":sum(1 for r in runtime_states.values() if r["render_eligible"]),
        "suppressed_metrics":sum(1 for r in runtime_states.values() if not r["render_eligible"]),
    }
    coverage["coverage_pct"]=coverage["render_eligible_metrics"]/coverage["total_runtime_metrics"]*100 if coverage["total_runtime_metrics"] else None
    limitations=[{"family":k,"reason":v} for k,v in unavailable.items()]+[{"family":k,"reason":"NOT_APPLICABLE"} for k in not_applicable]

    chart_data=[]
    if not daily.empty:
        for _,r in daily.tail(180).iterrows():
            chart_data.append({"Timestamp":str(r.get("Timestamp")),"Open":safe_float(r.get("Open")),"High":safe_float(r.get("High")),"Low":safe_float(r.get("Low")),"Close":safe_float(r.get("Close")),"Volume":safe_float(r.get("Volume"))})
    identity=research_facts.get("identity",{}) if isinstance(research_facts.get("identity",{}),dict) else {}
    company_name=identity.get("company_name") or identity.get("name") or research_facts.get("company_name") or symbol
    research_stance=research_facts.get("research_stance") or research_facts.get("investment_stance") or research_facts.get("final_verdict")
    render_payload={
        "payload_name":"INFOGRAPHIC_RENDER_PAYLOAD",
        "renderer_version":"AIR-2.1",
        "renderer_role":"COMPOSITION_ONLY",
        "mandatory_master_dashboard":True,
        "structural_mutation_allowed":False,
        "instrument":{"exchange":exchange,"symbol":symbol,"sector":effective_sector},
        "dashboard_data":{"company_name":company_name,"sector":effective_sector,"research_stance":research_stance,"master_quality_gate":master_quality,"families":families},
        "families":families,
        "master_quality_gate":master_quality,
        "chart_data":chart_data,
        "sector_adapter":adapter,
        "eligible_metric_values":{k:v["value"] for k,v in runtime_states.items() if v["render_eligible"]},
        "eligible_panels":plan["eligible_panels"],
        "page_plan":plan["page_plan"],
        "estimated_page_count":plan["estimated_page_count"],
        "data_coverage":coverage,
        "limitations_summary":limitations,
        "mandatory_footer":[
            "Only the canonical NEOWAVE structural engine determines or alters the wave count.",
            "Supporting evidence cannot rewrite the count.",
            "Untriggered targets remain inactive.",
            "Scores are analytical classifications, not probabilities of profit."
        ]
    }
    result={
        "structural_mutation_allowed":False,
        "runtime_version":"V4.14-CH3-CH4-CH5-CH6-CH7-CH8-CH9-CH10-CH11-CH12-SOURCE-HARDENED-FULLSTACK",
        "chapter_execution_order": list(CHAPTER_EXECUTION_ORDER),
        "preliminary_analysis_engine":"CH3-PA-2.0 / Directional + Non-Directional Action / Neutrality / Chronology / Observation / R1-R7 / Rule-Identifier Transformation / Pre-Constructive Logic / Position Indicators / Pattern Isolation",
        "market_data_engine":"V11.6.0-MARE-EXCHANGE-YFINANCE-RECOVERY-FUSION",
        "sector_intelligence_engine":"SIE-1.0",
        "deterministic_structural_evidence_engine":"DSEE-1.0",
        "numeric_rule_verification_engine":"NRVE-2.0",
        "time_price_proportionality_engine":"TPP-1.0",
        "post_pattern_confirmation_engine":"PPC-1.0",
        "mtf_structural_alignment_engine":"MSA-1.0",
        "determinism_gate_engine":"DG-1.0",
        "chapter5_central_considerations_engine":"CH5-CC-1.0 / Essential construction / Extensions / Alternation / Equality / Overlap / Channeling / Fibonacci / Corrections / Triangles",
        "chapter5_remaining_holds_engine":"CH5-REMAINING-HOLDS-1.0 / Polywave hierarchy / Flat and Zigzag terminal paths / Triangle geometry / Correction channeling / Fibonacci observation / Figure review; candidate-only",
        "chapter7_conclusions_engine":"CH7-CONCLUSIONS-1.3-SOURCE-EXACT-COMPACTION-MAP-IDENTITY-BOUND-NON-GATING / Source-defined A-F compaction map / Regrouping / Integration / Complexity / Degree",
        "chapter8_complex_construction_engine":"CH8-CMPX-1.0 / Complex Polywaves / Multiwaves / Macrowaves / Alternation / Extensions / Start Point",
        "chapter9_basic_neely_extensions_engine":"CH9-BNE-2.0 / Touchpoints / Time / Independent / Simultaneous / Exceptions / Integrity / A-J Lock / Progress Labels",
        "chapter10_advanced_logic_engine":"CH10-ALR-1.0 / Power Ratings / Correction implications / Triangle implications / Impulse aftermath",
        "chapter11_advanced_progress_label_engine":"CH11-APL-1.0 / Trending / Terminal / Flats / Zigzag / Contracting + Expanding Triangles",
        "chapter12_source_tightening_engine":"CH12-ST-2.2 / CHN-2.0 / AFR-2.0 / CCF-2.0 / MW-2.0 / EMU-2.0 / RLOG-2.0 / LPLC-2.0",
        "structural_certification_engine":"SCG-1.2",
        "master_quality_gate_engine":"MQG-1.2",
        "forecast_first_plane_engine":"NEOWAVE-FORECAST-FIRST-PLANE-1.0-CERTIFICATION-INDEPENDENT",
        "context_autofetch_engine":"CAE-1.0 / DPA-1.0 / BRA-1.0 / OFE-1.0",
        "infographic_renderer_engine":"AIR-2.1",
        "contract_version":"4.14-CH3-CH12-SOURCE-RECONCILED-FULLSTACK-EXECUTABLE+3.3.78-CH4-UNIFIED+FORECAST-FIRST",
        "instrument":{"exchange":exchange,"symbol":symbol,"sector":effective_sector,"business_tags":list(business_tags)},
        "chapter_execution":families.get("chapter_execution",{}),
        "finalization":families.get("finalization",{}),
        "manifest":manifest or {},"sector_adapter":adapter,"families":families,"unavailable_families":unavailable,
        "structural_identity":families.get("structural_identity",{}),"governed_targets":families.get("governed_targets",{}),
        "disclosure":families.get("disclosure",{}),"audit_lineage":families.get("audit_lineage",{}),
        "not_applicable_families":not_applicable,"metric_runtime":runtime_states,"coverage":coverage,
        "cross_field_validation":consistency,"infographic_plan":plan,"render_payload":render_payload
    }
    observed_order=["CH3_PRELIMINARY_ANALYSIS","CH4_INTERMEDIARY_OBSERVATIONS","CH5_CENTRAL_CONSIDERATIONS","CH6_POST_CONSTRUCTIVE_LOGIC","CH7_CONCLUSIONS","CH8_COMPLEX_CONSTRUCTION","CH9_BASIC_NEELY_EXTENSIONS","CH10_ADVANCED_LOGIC_RULES","CH11_ADVANCED_PROGRESS_LABELS","CH12_SOURCE_TIGHTENING"]
    if observed_order != CHAPTER_EXECUTION_ORDER:
        raise RuntimeError("Chapter execution order invariant violated")
    required_gate_keys=set(ACTIVE_FINALIZATION_GATE_ORDER)
    missing_gate_keys=sorted(required_gate_keys-set(families.get("hard_gates",{})))
    if missing_gate_keys:
        raise RuntimeError("Missing chapter hard gates: "+", ".join(missing_gate_keys))
    atomic_json(outdir/"CHAPTER_EXECUTION_ORDER.json", {"engine":"V4.14","order":list(CHAPTER_EXECUTION_ORDER),"active_finalization_gate_order":list(ACTIVE_FINALIZATION_GATE_ORDER),"non_gating_chapters":list(NON_GATING_CHAPTERS),"finalization_gate":"ALL_ACTIVE_FINALIZATION_GATES_PASS; CH7_AND_CH11_ARE_NON_GATING_EVIDENCE","source_of_truth":"runtime_constant"})
    atomic_json(outdir/"CH3_PRELIMINARY_ANALYSIS.json", ch3)
    if render_infographic:
        atomic_json(outdir/"NEOWAVE_V4_14_FULLSTACK_RUNTIME.json",result)
    if families.get("sector_intelligence"):
        atomic_json(outdir/"SECTOR_INTELLIGENCE_RUNTIME.json",families["sector_intelligence"])
    if render_infographic:
        atomic_json(outdir/"INFOGRAPHIC_RENDER_PAYLOAD.json",render_payload)
        atomic_json(outdir/"METRIC_RUNTIME_STATES.json",runtime_states)
    atomic_json(outdir/"LATE_STAGE_EXTENSION_SCREEN.json",families.get("late_stage_extension",{}))
    atomic_json(outdir/"INFOGRAPHIC_PAGE_PLAN.json",plan)
    atomic_json(outdir/"MASTER_QUALITY_GATE.json",master_quality)
    atomic_json(outdir/"STRUCTURAL_CERTIFICATION_GATE.json",structural_certification)
    atomic_json(outdir/"NUMERIC_RULE_VERIFICATION.json",nrve_v2)
    atomic_json(outdir/"DETERMINISTIC_STRUCTURAL_EVIDENCE.json",dsee_full)
    atomic_json(outdir/"TIME_PRICE_PROPORTIONALITY.json",tpp)
    atomic_json(outdir/"POST_PATTERN_CONFIRMATION.json",ppc)
    atomic_json(outdir/"MTF_STRUCTURAL_ALIGNMENT.json",msa)
    atomic_json(outdir/"DETERMINISM_GATE.json",dg)
    atomic_json(outdir/"CH4_INTERMEDIARY_OBSERVATIONS.json",ch4)
    atomic_json(outdir/"CH5_CENTRAL_CONSIDERATIONS.json",ch5)
    atomic_json(outdir/"CH5_SPECIALIST_EVIDENCE_BRIDGE.json",ch5.get("specialist_evidence_bridge",{}))
    atomic_json(outdir/"CH5_REMAINING_HOLDS.json",ch5_remaining_holds)
    atomic_json(outdir/"CH6_POST_CONSTRUCTIVE_RULES.json",ch6)
    atomic_json(outdir/"CH7_CONCLUSIONS.json",ch7)
    atomic_json(outdir/"CH8_COMPLEX_CONSTRUCTION.json",ch8)
    atomic_json(outdir/"CH9_BASIC_NEELY_EXTENSIONS.json",ch9)
    atomic_json(outdir/"CH10_ADVANCED_LOGIC_RULES.json",ch10)
    atomic_json(outdir/"CH11_ADVANCED_PROGRESS_LABELS.json",ch11)
    atomic_json(outdir/"CH12_SOURCE_TIGHTENING.json",ch12)
    atomic_json(outdir/"CONTEXT_AUTOFETCH_MANIFEST.json",context_manifest or {"engine":"CAE-1.0","status":"NOT_INVOKED","structural_mutation_allowed":False})
    # AIR-2.1 is mandatory for presentation requests. Batch certification
    # orchestration may explicitly suppress repeated infographic composition;
    # this does not alter any structural, chapter, SCG or MQG result.
    if render_infographic:
        try:
            air2=load_air2_module(); infographic_artifacts=air2.render_master_infographic(render_payload,str(outdir))
        except Exception as exc:
            infographic_artifacts=emergency_infographic_fallback(render_payload,str(outdir),f"{type(exc).__name__}: {exc}")
    else:
        infographic_artifacts={"engine":"AIR-2.1","status":"SKIPPED_BY_BATCH_CONTROLLER",
            "reason":"COMPOSITION_SUPPRESSED_FOR_PER_TIMEFRAME_CERTIFICATION_REPLAY",
            "render_payload_sha256":__import__("hashlib").sha256(json.dumps(render_payload,sort_keys=True,default=str,separators=(",",":")).encode()).hexdigest(),
            "structural_mutation_allowed":False}
    result["master_quality_gate"]=master_quality
    result["infographic_artifacts"]=infographic_artifacts
    if render_infographic:
        atomic_json(outdir/"NEOWAVE_V4_14_FULLSTACK_RUNTIME.json",result)
    atomic_json(outdir/"INFOGRAPHIC_RENDER_STATUS.json",infographic_artifacts)
    return result

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap=argparse.ArgumentParser(description="$NEOWAVE V4.14 CH4-CH9 + CH10-CH12 source-reconciled full-stack + DSEE + NRVE + TPP + PPC + MSA + DG + SCG + MQG + AIR")
    ap.add_argument("--exchange",default="NSE"); ap.add_argument("--symbol",required=True); ap.add_argument("--output-dir",required=True)
    ap.add_argument("--canonical-dir",help="Directory containing core OHLC CSVs plus optional *15M* CSV for MFE-15M forecasting")
    ap.add_argument("--structural-json"); ap.add_argument("--delivery-csv"); ap.add_argument("--benchmark-csv"); ap.add_argument("--sector-benchmark-csv")
    ap.add_argument("--sector-intelligence-json",help="Authorized/licensed/user-supplied sector intelligence JSON; direct website scraping is prohibited")
    ap.add_argument("--financials-json"); ap.add_argument("--research-facts-json"); ap.add_argument("--sector"); ap.add_argument("--business-tags",default="")
    ap.add_argument("--position-value-inr",type=float); ap.add_argument("--derivatives-json"); ap.add_argument("--order-flow-json"); ap.add_argument("--slb-json")
    ap.add_argument("--acquire",action="store_true"); ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--cache-root",default=".neowave_market_cache"); ap.add_argument("--context-cache-root",default=".neowave_context_cache"); ap.add_argument("--no-context-autofetch",action="store_true"); ap.add_argument("--no-charts",action="store_true")
    ap.add_argument("--self-test",action="store_true")
    a=ap.parse_args()
    if a.self_test:
        run_self_test(Path(a.output_dir)); return
    frames={}; manifest={}
    if a.acquire:
        if not (a.start and a.end):raise SystemExit("--acquire requires --start and --end")
        manifest,frames=acquire_market_data(a.exchange,a.symbol,a.start,a.end,a.cache_root,a.output_dir,not a.no_charts)
    elif a.canonical_dir:
        d=Path(a.canonical_dir)
        for tf in ["1D","1W","1M","3H","1H","15M"]:
            matches=list(d.glob(f"*{tf}*.csv"))
            if matches:frames[tf]=pd.read_csv(matches[0])
    structural=load_json(a.structural_json); delivery=load_csv(a.delivery_csv); bench=load_csv(a.benchmark_csv); sbench=load_csv(a.sector_benchmark_csv)
    sector_intel=load_json(a.sector_intelligence_json); financials=load_json(a.financials_json); research=load_json(a.research_facts_json); derivatives=load_json(a.derivatives_json); orderflow=load_json(a.order_flow_json); slb=load_json(a.slb_json)
    result=fullstack_run(exchange=a.exchange.upper(),symbol=a.symbol.upper(),output_dir=a.output_dir,frames=frames,manifest=manifest,structural_state=structural,
        delivery_df=delivery,benchmark_df=bench,sector_benchmark_df=sbench,sector_intelligence_input=sector_intel,financials=financials,research_facts=research,sector=a.sector,
        business_tags=[x.strip() for x in a.business_tags.split(",") if x.strip()],position_value_inr=a.position_value_inr,derivatives=derivatives,order_flow=orderflow,slb=slb,
        auto_context=not a.no_context_autofetch,context_cache_root=a.context_cache_root)
    print(json.dumps({"coverage":result["coverage"],"estimated_page_count":result["infographic_plan"]["estimated_page_count"],"eligible_panels":[p["panel_id"] for p in result["infographic_plan"]["eligible_panels"]]},indent=2))


def run_self_test(outdir: Path):
    outdir.mkdir(parents=True,exist_ok=True); n=320; dates=pd.bdate_range("2025-06-01",periods=n)
    rng=np.random.default_rng(7); r=rng.normal(0.0008,0.018,n); close=100*np.exp(np.cumsum(r)); op=close*(1+rng.normal(0,0.004,n)); hi=np.maximum(op,close)*(1+rng.uniform(0.001,0.02,n)); lo=np.minimum(op,close)*(1-rng.uniform(0.001,0.02,n)); vol=rng.integers(100000,800000,n)
    d=pd.DataFrame({"Timestamp":dates,"Open":op,"High":hi,"Low":lo,"Close":close,"Volume":vol})
    bench=d.copy(); bench["Close"]=100*np.exp(np.cumsum(rng.normal(0.0004,0.012,n))); bench["Open"]=bench["Close"]*.998; bench["High"]=bench["Close"]*1.01; bench["Low"]=bench["Close"]*.99
    sbench=d.copy(); sbench["Close"]=100*np.exp(np.cumsum(rng.normal(0.0005,0.013,n))); sbench["Open"]=sbench["Close"]*.998; sbench["High"]=sbench["Close"]*1.01; sbench["Low"]=sbench["Close"]*.99
    delivery=pd.DataFrame({"Date":dates[-70:],"Close":close[-70:],"Traded Volume":vol[-70:],"Delivery Volume":vol[-70:]*rng.uniform(.4,.75,70),"Delivery %":rng.uniform(42,72,70)})
    financials={"periods":[
        {"period":"FY23","revenue":900,"ebitda":120,"ebit":100,"pat":65,"cfo":80,"capex":50,"equity":400,"debt":180,"cash":40,"total_assets":800,"current_assets":350,"current_liabilities":200,"inventory":120,"receivables":160,"payables":90,"interest":20,"tax":22},
        {"period":"FY24","revenue":1200,"ebitda":170,"ebit":145,"pat":95,"cfo":110,"capex":75,"equity":470,"debt":210,"cash":45,"total_assets":950,"current_assets":420,"current_liabilities":230,"inventory":145,"receivables":190,"payables":110,"interest":22,"tax":32},
        {"period":"FY25","revenue":1600,"ebitda":250,"ebit":215,"pat":145,"cfo":190,"capex":100,"equity":570,"debt":220,"cash":70,"total_assets":1150,"current_assets":500,"current_liabilities":250,"inventory":160,"receivables":210,"payables":130,"interest":24,"tax":48}
    ]}
    structural={"finalized_structural_levels":{"activation_trigger":safe_float(close[-1]*0.98),"structural_invalidation":safe_float(close[-1]*0.88),"target_1":safe_float(close[-1]*1.15),"target_2":safe_float(close[-1]*1.30)},"structural_activation_status":"PASS","structural_invalidation_status":"NOT_HIT","pattern":"SELFTEST"}
    sector_intel={
        "meta":{"source_name":"SELFTEST_EXPORT","acquisition_mode":"USER_SUPPLIED_EXPORT","authorized_use":True,"as_of":"2026-09-11"},
        "sector":{"name":"SOLAR MANUFACTURING","benchmark_symbol":"NIFTY ENERGY","breadth_above_ema14_pct":68,"relative_volume":1.18,"return_20d_pct":4.2,"metrics":{"pe":28,"roe_pct":16,"roce_pct":18,"revenue_growth_pct":14,"ev_ebitda":15}},
        "stock":{"symbol":"SELFTEST","metrics":{"pe":24,"roe_pct":21,"roce_pct":23,"revenue_growth_pct":22,"ev_ebitda":12}},
        "peers":[
            {"symbol":"P1","metrics":{"pe":30,"roe_pct":18,"roce_pct":20,"revenue_growth_pct":16,"ev_ebitda":14}},
            {"symbol":"P2","metrics":{"pe":20,"roe_pct":15,"roce_pct":17,"revenue_growth_pct":12,"ev_ebitda":11}},
            {"symbol":"P3","metrics":{"pe":35,"roe_pct":25,"roce_pct":27,"revenue_growth_pct":28,"ev_ebitda":18}}
        ]
    }
    result=fullstack_run(exchange="NSE",symbol="SELFTEST",output_dir=str(outdir),frames={"1D":d},manifest={"status":"READY"},structural_state=structural,delivery_df=delivery,benchmark_df=bench,sector_benchmark_df=sbench,sector_intelligence_input=sector_intel,financials=financials,sector="SOLAR MANUFACTURING",business_tags=["EPC"],position_value_inr=5_000_000)
    assert result["coverage"]["render_eligible_metrics"]>20
    assert result["infographic_plan"]["estimated_page_count"]>=5
    assert "order_flow" in result["unavailable_families"]
    assert "derivatives" in result["not_applicable_families"]
    assert result["cross_field_validation"]["status"]=="PASS"
    assert result["sector_intelligence_engine"]=="SIE-1.0"
    assert result["families"]["sector_intelligence"]["alignment"]["sector_alignment_score"] is not None
    assert result["families"]["sector_intelligence"]["source_policy"]["website_scraping_allowed"] is False
    assert result["master_quality_gate"]["infographic_required"] is True
    assert result["infographic_artifacts"]["status"] in {"SUCCESS","FALLBACK_SVG"}
    assert result["infographic_artifacts"]["artifacts"]
    print("SELF-TEST PASS", json.dumps({"coverage":result["coverage"],"pages":result["infographic_plan"]["estimated_page_count"],"quality":result["master_quality_gate"]["overall_status"],"infographic":result["infographic_artifacts"]["status"]},indent=2))


if __name__=="__main__":main()
