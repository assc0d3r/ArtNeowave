"""Chapter 9 A-J locking workflow, bound to pipeline-produced evidence.

This orchestrator is diagnostic/non-authorizing. It consumes exact CH3-CH7
pipeline artifacts, verifies their content linkage, and records each actual step.
Compaction is delegated to the source-defined CH7 reassessment adapter; parent
ledgers and receipts are never mutated or reused for child identities.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from typing import Any, Mapping

ENGINE = "CH9-AJ-WORKFLOW-1.0-ACTUAL-ORDERED-CONTROLLED-COMPACTION-RECURSIVE-REASSESSMENT"
SCHEMA = "NEOWAVE_CH9_AJ_WORKFLOW_V1"
HERE = Path(__file__).resolve().parents[1]
MAX_ITERATIONS = 8
MAX_CHILDREN = 128

STEP_RULES = {
    "A": ("CH9-LOCK-01", "Mark every Monowave termination."),
    "B": ("CH9-LOCK-02", "Apply retracement and pre-constructive logic."),
    "C": ("CH9-LOCK-03", "Group and label Structure from source-bound evidence."),
    "D": ("CH9-LOCK-04", "Classify each candidate as Impulsive or Corrective."),
    "E": ("CH9-LOCK-05", "Apply all applicable essential rules."),
    "F": ("CH9-LOCK-06", "Apply Progress Labels and conditional rules after prerequisites."),
    "G": ("CH9-LOCK-07", "Apply active CH10/CH12 advanced rules; retain CH11 diagnostics without gate effect."),
    "H": ("CH9-LOCK-08", "Compact to the source-defined :3 or :5 base Structure."),
    "I": ("CH9-LOCK-09", "Assign Complexity from the verified recursive tree."),
    "J": ("CH9-LOCK-10", "Recursively reassess the resulting Structure."),
    "J_REPEAT": ("CH9-LOCK-11", "Repeat B-J until surrounding Structure is stable."),
}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str,
                      allow_nan=False).encode("utf-8")


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _num(value: Any):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def _instant(value: Any):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _status(status: str, reason: str, detail: str, evidence: Any = None) -> dict:
    if status not in {"PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED"}:
        status = "BLOCKED"
    return {"status": status, "reason_code": reason, "detail": detail,
            "evidence": deepcopy(evidence) if evidence is not None else []}


def _validate_ch3(ch3: Any) -> dict:
    if not isinstance(ch3, Mapping):
        return _status("UNTESTABLE", "CH3_OUTPUT_MISSING", "No timeframe-scoped recursive CH3 output was bound.")
    ledger = ch3.get("chapter5_source_wave_ledger")
    pivots = ch3.get("chapter5_source_pivot_ledger")
    if ch3.get("chapter5_source_wave_ledger_status") != "SEALED" or ch3.get("chapter5_source_pivot_ledger_status") != "SEALED":
        return _status("UNTESTABLE", "CH3_LEDGER_NOT_SEALED", "The wave and pivot ledgers are not both sealed.", {
            "wave_status": ch3.get("chapter5_source_wave_ledger_status"),
            "pivot_status": ch3.get("chapter5_source_pivot_ledger_status")})
    if not isinstance(ledger, Mapping) or not isinstance(ledger.get("waves"), list) or not isinstance(pivots, list):
        return _status("UNTESTABLE", "CH3_LEDGER_MISSING", "The sealed wave/pivot ledger payload is incomplete.")
    try:
        wave_hash, pivot_hash = _sha(ledger), _sha(pivots)
    except (TypeError, ValueError):
        return _status("BLOCKED", "CH3_LEDGER_NONCANONICAL", "The sealed ledgers cannot be canonically hashed.")
    if wave_hash != ch3.get("chapter5_source_wave_ledger_sha256") or pivot_hash != ch3.get("chapter5_source_pivot_ledger_sha256"):
        return _status("BLOCKED", "CH3_LEDGER_HASH_MISMATCH", "A sealed ledger hash does not recompute.", {
            "actual_wave_hash": wave_hash, "declared_wave_hash": ch3.get("chapter5_source_wave_ledger_sha256"),
            "actual_pivot_hash": pivot_hash, "declared_pivot_hash": ch3.get("chapter5_source_pivot_ledger_sha256")})
    pivot_by_id = {str(row.get("pivot_id")): row for row in pivots if isinstance(row, Mapping) and row.get("pivot_id")}
    errors, wave_ids, terminal_count = [], [], 0
    previous_end = None
    for index, wave in enumerate(ledger["waves"]):
        if not isinstance(wave, Mapping):
            errors.append(f"WAVE_ROW_NOT_MAPPING:{index}")
            continue
        wave_id = str(wave.get("wave_id", wave.get("id", "")))
        if not wave_id or wave_id in wave_ids:
            errors.append(f"WAVE_ID_MISSING_OR_DUPLICATED:{index}:{wave_id}")
        wave_ids.append(wave_id)
        endpoints = []
        for side in ("start", "end"):
            point = wave.get(side)
            if not isinstance(point, Mapping):
                errors.append(f"ENDPOINT_MISSING:{wave_id}:{side}")
                continue
            pivot_id = str(point.get("pivot_id") or "")
            pivot = pivot_by_id.get(pivot_id)
            ts = _instant(point.get("timestamp", point.get("time")))
            price = _num(point.get("price", point.get("value")))
            refs = pivot.get("source_refs") if isinstance(pivot, Mapping) and isinstance(pivot.get("source_refs"), list) else ([pivot.get("source_ref")] if isinstance(pivot, Mapping) else [])
            source_ref = point.get("source_ref", wave.get("source_ref"))
            if not pivot_id or pivot is None or ts is None or price is None or source_ref in (None, "", {}, []):
                errors.append(f"ENDPOINT_NOT_SOURCE_BOUND:{wave_id}:{side}")
                continue
            pivot_ts = _instant(pivot.get("timestamp", pivot.get("time")))
            pivot_price = _num(pivot.get("price", pivot.get("value")))
            if pivot_ts != ts or pivot_price != price:
                errors.append(f"ENDPOINT_PIVOT_CONFLICT:{wave_id}:{side}")
            if not any(_sha(x) == _sha(source_ref) for x in refs if x not in (None, "", {}, [])):
                errors.append(f"ENDPOINT_SOURCE_REF_CONFLICT:{wave_id}:{side}")
            endpoints.append(ts)
        if len(endpoints) == 2:
            if endpoints[1] <= endpoints[0]:
                errors.append(f"WAVE_TIME_NOT_INCREASING:{wave_id}")
            if previous_end is not None and endpoints[0] < previous_end:
                errors.append(f"WAVE_CHRONOLOGY_OVERLAP:{wave_id}")
            previous_end = endpoints[1]
            terminal_count += 1
    if errors:
        return _status("BLOCKED", "CH3_TERMINATION_LEDGER_INVALID", "Monowave terminations could not be completely reconciled to the sealed pivot ledger.", {
            "errors": errors[:100], "error_count": len(errors), "wave_count": len(ledger["waves"]),
            "valid_terminal_count": terminal_count, "wave_ledger_sha256": wave_hash,
            "pivot_ledger_sha256": pivot_hash})
    return _status("PASS", "CH3_MONOWAVE_TERMINATIONS_VERIFIED", "Every monowave start/end is source-bound to a matching sealed pivot; chronological endpoints are verified.", {
        "wave_count": len(ledger["waves"]), "terminal_count": terminal_count,
        "pivot_count": len(pivots), "wave_ledger_sha256": wave_hash,
        "pivot_ledger_sha256": pivot_hash, "timeframe": ch3.get("timeframe"), "as_of": ch3.get("as_of")})


def _step_b(ch3: Mapping[str, Any], step_a: Mapping[str, Any]) -> dict:
    if step_a.get("status") != "PASS":
        return _status("BLOCKED", "STEP_A_TERMINATION_PREREQUISITE", "Retracement/pre-constructive reassessment cannot proceed without complete Monowave termination marks.")
    contexts = ch3.get("rule_contexts")
    isolation = ch3.get("pattern_isolation_procedure_audit")
    if not isinstance(contexts, list) or not contexts or not isinstance(isolation, Mapping):
        return _status("UNTESTABLE", "CH3_RETRACEMENT_PRECONSTRUCTIVE_EVIDENCE_MISSING", "CH3 did not emit rule contexts and the pattern-isolation audit.")
    predicate_count, unknown_count, failed_count, context_errors = 0, 0, 0, []
    for idx, context in enumerate(contexts):
        if not isinstance(context, Mapping):
            context_errors.append(f"CONTEXT_NOT_MAPPING:{idx}")
            continue
        execution = context.get("source_predicate_execution")
        if not isinstance(execution, Mapping):
            unknown_count += 1
            continue
        predicates = execution.get("predicates")
        if not isinstance(predicates, list) or not predicates:
            unknown_count += 1
            continue
        for pred in predicates:
            if not isinstance(pred, Mapping):
                unknown_count += 1
                continue
            predicate_count += 1
            state = str(pred.get("status") or "UNKNOWN").upper()
            if state in {"FAIL", "FAILED", "CONTRADICTED"}:
                failed_count += 1
            elif state in {"UNKNOWN", "UNTESTABLE", "PENDING", "SOURCE_CONFLICT_OPEN"}:
                unknown_count += 1
    if context_errors:
        return _status("BLOCKED", "CH3_PRECONSTRUCTIVE_CONTEXT_MALFORMED", "CH3 pre-constructive contexts contain malformed rows.", context_errors)
    evidence = {"context_count": len(contexts), "predicate_count": predicate_count,
                "unknown_predicate_count": unknown_count, "failed_predicate_count": failed_count,
                "pattern_isolation_status": isolation.get("status"),
                "pattern_isolation_candidate_count": isolation.get("candidate_count"),
                "untestable_window_count": ch3.get("untestable_window_count")}
    if failed_count:
        return _status("FAIL", "CH3_PRECONSTRUCTIVE_PREDICATE_CONTRADICTION", "A source-executed pre-constructive predicate explicitly contradicts the candidate.", evidence)
    if unknown_count or int(ch3.get("untestable_window_count") or 0) > 0:
        return _status("UNTESTABLE", "CH3_PRECONSTRUCTIVE_EVIDENCE_HAS_UNRESOLVED_PREDICATES", "The retracement/pre-constructive pipeline ran, but at least one applicable predicate or window remains unresolved.", evidence)
    return _status("PASS", "CH3_RETRACEMENT_PRECONSTRUCTIVE_EXECUTED", "Retracement identifiers, paragraph predicates, pre-constructive logic and pattern isolation were evaluated without unresolved predicate states.", evidence)


def _candidate_identity_ok(candidate: Mapping[str, Any], ctx: Mapping[str, Any]) -> tuple[bool, list[str]]:
    errors = []
    identity = candidate.get("ch3_ch4_ch5_candidate_identity")
    identity_sha = candidate.get("ch3_ch4_ch5_candidate_identity_sha256")
    if not isinstance(identity, Mapping) or not isinstance(identity_sha, str):
        return False, ["CANDIDATE_COMPOSITE_IDENTITY_MISSING"]
    try:
        if _sha(identity) != identity_sha:
            errors.append("CANDIDATE_COMPOSITE_IDENTITY_HASH_MISMATCH")
    except (TypeError, ValueError):
        errors.append("CANDIDATE_COMPOSITE_IDENTITY_NONCANONICAL")
    if ctx.get("candidate_identity_sha256") != identity_sha:
        errors.append("PIPELINE_CONTEXT_IDENTITY_MISMATCH")
    ch3_identity = identity.get("ch3") if isinstance(identity.get("ch3"), Mapping) else None
    ch3 = ctx.get("ch3_output")
    if not isinstance(ch3_identity, Mapping) or not isinstance(ch3, Mapping):
        errors.append("CH3_OUTPUT_OR_IDENTITY_COMPONENT_MISSING")
    else:
        for identity_field, output_field in (
            ("source_snapshot_sha256", "source_snapshot_sha256"),
            ("wave_ledger_sha256", "chapter5_source_wave_ledger_sha256"),
            ("pivot_ledger_sha256", "chapter5_source_pivot_ledger_sha256"),
        ):
            if ch3_identity.get(identity_field) != ch3.get(output_field):
                errors.append("CH3_" + identity_field.upper() + "_IDENTITY_MISMATCH")
        if str(ch3_identity.get("timeframe")) != str(ch3.get("timeframe")):
            errors.append("CH3_TIMEFRAME_IDENTITY_MISMATCH")
        if _instant(ch3_identity.get("as_of")) != _instant(ch3.get("as_of")):
            errors.append("CH3_IMMUTABLE_CUTOFF_IDENTITY_MISMATCH")
    ch5 = ctx.get("ch5_specialist")
    if not isinstance(ch5, Mapping) or ch5.get("ch3_ch4_ch5_candidate_identity_sha256") != identity_sha:
        errors.append("CH5_SPECIALIST_IDENTITY_MISMATCH")
    ch7 = ctx.get("ch7_candidate")
    binding = ch7.get("candidate_identity_binding") if isinstance(ch7, Mapping) else None
    if not isinstance(binding, Mapping) or binding.get("identity_sha256") != identity_sha:
        errors.append("CH7_CANDIDATE_IDENTITY_MISMATCH")
    return not errors, errors


def _step_c(ctx: Mapping[str, Any], identity_ok: bool, identity_errors: list[str], step_b: Mapping[str, Any]) -> dict:
    if step_b.get("status") != "PASS":
        return _status("BLOCKED", "STEP_B_PRECONSTRUCTIVE_PREREQUISITE", "Grouping is not evaluated until retracement/pre-constructive reassessment passes.", {"step_b_status": step_b.get("status")})
    if not identity_ok:
        return _status("BLOCKED", "STEP_C_IDENTITY_BINDING_INVALID", "Grouping cannot be accepted without exact CH3-CH4-CH5 identity binding.", identity_errors)
    specialist = ctx.get("ch5_specialist")
    construction = specialist.get("construction") if isinstance(specialist, Mapping) else None
    source_ch4 = construction.get("source_ch4_candidate") if isinstance(construction, Mapping) else None
    envelope = ctx.get("candidate_identity")
    ch4id = envelope.get("ch4") if isinstance(envelope, Mapping) else None
    if not isinstance(source_ch4, Mapping) or not isinstance(ch4id, Mapping):
        return _status("UNTESTABLE", "CH4_GROUPING_RECEIPT_MISSING", "No exact source CH4 candidate is bound to this CH5 specialist branch.")
    expected_waves = ch4id.get("ordered_wave_ids")
    expected_labels = ch4id.get("structure_labels")
    actual_waves = source_ch4.get("wave_ids")
    actual_labels = source_ch4.get("observed_group_labels", source_ch4.get("structure_labels"))
    if (source_ch4.get("candidate_id") != ch4id.get("source_candidate_id")
            or expected_waves != actual_waves or expected_labels != actual_labels):
        return _status("BLOCKED", "CH4_GROUPING_IDENTITY_CONFLICT", "The grouped wave IDs/labels differ from the composite identity.", {
            "expected_wave_ids": expected_waves, "actual_wave_ids": actual_waves,
            "expected_labels": expected_labels, "actual_labels": actual_labels})
    if source_ch4.get("status") != "STRUCTURE_SERIES_MATCH_CANDIDATE":
        return _status("UNTESTABLE", "CH4_GROUPING_NOT_COMPLETED", "CH4 supplied a candidate row but has not completed its source-defined grouping workflow.", source_ch4)
    chronology = source_ch4.get("chronology_and_pivot_integrity")
    if not isinstance(chronology, Mapping) or chronology.get("status") != "PASS":
        return _status("UNTESTABLE", "CH4_CHRONOLOGY_PIVOT_INTEGRITY_NOT_PASS", "The exact CH4 grouping is not reconciled to its pivot chronology.", chronology)
    if source_ch4.get("evidence_completeness") != "COMPLETE":
        return _status("UNTESTABLE", "CH4_GROUP_EVIDENCE_INCOMPLETE", "The exact CH4 grouping has unresolved required evidence.", source_ch4)
    return _status("PASS", "CH4_GROUP_AND_LABEL_LEDGER_BOUND", "Ordered group, Series identity and Structure Labels match the exact CH3-CH4-CH5 composite identity.", {
        "source_ch4_candidate_id": source_ch4.get("candidate_id"), "wave_ids": actual_waves,
        "structure_labels": actual_labels, "source_candidate_sha256": ch4id.get("source_candidate_sha256")})


def _step_d(ctx: Mapping[str, Any], step_c: Mapping[str, Any]) -> dict:
    if step_c.get("status") != "PASS":
        return _status("BLOCKED", "STEP_C_GROUPING_PREREQUISITE", "Classification is withheld until the exact grouped series is validated.")
    specialist = ctx.get("ch5_specialist") or {}
    construction = specialist.get("construction") if isinstance(specialist.get("construction"), Mapping) else {}
    source_ch4 = construction.get("source_ch4_candidate") if isinstance(construction.get("source_ch4_candidate"), Mapping) else {}
    classification = str(source_ch4.get("pattern_class_candidate") or "").upper()
    if classification not in {"IMPULSIVE", "CORRECTIVE"}:
        classification = str((source_ch4.get("neely_impulse_corrective_classification") or {}).get("wave_class") or "").upper() if isinstance(source_ch4.get("neely_impulse_corrective_classification"), Mapping) else classification
    if classification in {"IMPULSIVE", "CORRECTIVE"}:
        return _status("PASS", "CH4_PATTERN_CLASSIFICATION_BOUND", "The CH4 classification is bound to the exact source group.", {
            "classification": classification, "candidate_id": source_ch4.get("candidate_id"),
            "series_name": source_ch4.get("structure_series_name")})
    return _status("UNTESTABLE", "CH4_PATTERN_CLASSIFICATION_UNRESOLVED", "CH4 has not established an Impulsive or Corrective class for this exact series.", source_ch4)


def _row_status(row: Any) -> str:
    if not isinstance(row, Mapping):
        return "UNTESTABLE"
    return str(row.get("status") or "UNTESTABLE").upper()


def _step_e(ctx: Mapping[str, Any], step_d: Mapping[str, Any]) -> dict:
    if step_d.get("status") != "PASS":
        return _status("BLOCKED", "STEP_D_CLASSIFICATION_PREREQUISITE", "Essential rules are not evaluated until Impulsive/Corrective class is known.")
    ch5 = ctx.get("ch5_specialist")
    ch6 = ctx.get("ch6_candidate")
    receipt = ctx.get("ch6_receipt")
    replay = ch5.get("engine_replay") if isinstance(ch5, Mapping) else None
    ch6_state = _row_status(ch6)
    identity_sha = ctx.get("candidate_identity_sha256")
    receipt_core = {k: v for k, v in receipt.items() if k != "receipt_sha256"} if isinstance(receipt, Mapping) else {}
    receipt_hash_ok = isinstance(receipt, Mapping) and isinstance(receipt.get("receipt_sha256"), str) and _sha(receipt_core) == receipt.get("receipt_sha256")
    receipt_identity_ok = bool(isinstance(receipt, Mapping)
        and receipt.get("candidate_id") == (ch6.get("candidate_id") if isinstance(ch6, Mapping) else None)
        and receipt.get("ch3_ch4_ch5_candidate_identity_sha256") == identity_sha
        and receipt.get("chapter5_immutable_identity_sha256") == (ch5.get("immutable_identity_sha256") if isinstance(ch5, Mapping) else None)
        and receipt.get("ch6_candidate_status") == "PASS"
        and receipt.get("receipt_authority") == "CONTENT_BOUND_CH6_EVIDENCE_NOT_SIGNATURE")
    evidence = {"ch5_engine_replay": deepcopy(replay), "ch6_status": ch6_state,
                "ch6_hard_blockers": deepcopy(ch6.get("hard_blockers", [])) if isinstance(ch6, Mapping) else [],
                "ch6_candidate_id": ch6.get("candidate_id") if isinstance(ch6, Mapping) else None,
                "ch6_receipt": deepcopy(receipt), "receipt_hash_valid": bool(receipt_hash_ok),
                "receipt_identity_valid": bool(receipt_identity_ok),
                "provider_authentication": receipt.get("provider_authentication") if isinstance(receipt, Mapping) else "NOT_AVAILABLE"}
    if not isinstance(replay, Mapping) or replay.get("all_three_engines_invoked") is not True:
        return _status("UNTESTABLE", "CH5_ESSENTIAL_RULE_REPLAY_INCOMPLETE", "The three Chapter 5 specialist engines have not all produced candidate-bound evidence.", evidence)
    if ch6_state == "FAIL":
        return _status("FAIL", "CH6_ESSENTIAL_RULE_CONTRADICTION", "The exact CH6 candidate reports a rule failure.", evidence)
    if ch6_state == "BLOCKED":
        return _status("BLOCKED", "CH6_ESSENTIAL_RULE_PREREQUISITE_FAILED", "The exact CH6 candidate cannot be evaluated because a prerequisite failed.", evidence)
    if ch6_state != "PASS":
        return _status("PENDING" if ch6_state == "PENDING" else "UNTESTABLE", "CH6_ESSENTIAL_RULES_NOT_COMPLETE", "The exact CH6 candidate has not completed all applicable essential-rule checks.", evidence)
    if ch6.get("hard_blockers"):
        return _status("FAIL", "CH6_ESSENTIAL_RULE_BLOCKERS", "CH6 emitted blockers for the exact candidate despite its PASS status.", evidence)
    if not receipt_hash_ok or not receipt_identity_ok:
        return _status("BLOCKED", "CH6_CONTENT_BOUND_RECEIPT_INVALID", "CH6 PASS cannot be consumed without a recomputable receipt bound to this exact candidate and CH5 identity.", evidence)
    return _status("PASS", "CH5_CH6_ESSENTIAL_RULES_COMPLETE", "All three CH5 specialist engines ran and the exact CH6 candidate completed its applicable essential rules with a recomputable identity-bound CH6 receipt.", evidence)


def _step_f(ctx: Mapping[str, Any], step_e: Mapping[str, Any]) -> dict:
    if step_e.get("status") != "PASS":
        return _status("BLOCKED", "STEP_E_ESSENTIAL_RULE_PREREQUISITE", "Progress Labels and conditional rules follow essential-rule evaluation.")
    ch5 = ctx.get("ch5_specialist") or {}
    ch7 = ctx.get("ch7_candidate") or {}
    degree = ch7.get("same_degree_assessment") if isinstance(ch7, Mapping) else None
    conditional = ch5.get("conditional_impulse") if isinstance(ch5, Mapping) else None
    conditional_state = str((conditional or {}).get("status") or (conditional or {}).get("conditional_audit", {}).get("status") or "UNTESTABLE").upper() if isinstance(conditional, Mapping) else "UNTESTABLE"
    degree_state = _row_status(degree)
    evidence = {"degree_status": degree_state, "degree_evidence": deepcopy(degree),
                "conditional_rule_status": conditional_state, "conditional_rule_evidence": deepcopy(conditional)}
    if degree_state == "FAIL":
        return _status("FAIL", "CH7_DEGREE_EVIDENCE_CONTRADICTION", "The candidate-bound recursive Degree evidence contradicts the supplied assignments.", evidence)
    if degree_state != "PASS":
        return _status("UNTESTABLE", "CH7_DEGREE_EVIDENCE_INCOMPLETE", "Progress Labels cannot be fully established without verified recursive Degree evidence.", evidence)
    if conditional_state in {"FAIL", "FAILED_VALIDATION"}:
        return _status("FAIL", "CH5_CONDITIONAL_RULE_CONTRADICTION", "The candidate-bound conditional-rule audit failed.", evidence)
    if conditional_state not in {"PASS", "NOT_APPLICABLE", "NOT_APPLICABLE_BY_STRUCTURE_SERIES"}:
        return _status("PENDING" if conditional_state == "PENDING" else "UNTESTABLE", "CH5_CONDITIONAL_RULES_UNRESOLVED", "Applicable conditional-rule evidence is not complete.", evidence)
    return _status("PASS", "PROGRESS_LABEL_AND_CONDITIONAL_EVIDENCE_BOUND", "The Degree/Progress Label evidence and applicable conditional-rule audit are candidate-bound.", evidence)


def _step_g(ctx: Mapping[str, Any], step_f: Mapping[str, Any]) -> dict:
    if step_f.get("status") != "PASS":
        return _status("BLOCKED", "STEP_F_LABEL_PREREQUISITE", "Advanced rules/guidelines cannot be concluded before the Progress Label and conditional-rule step.")
    expected = ctx.get("candidate_identity_sha256")
    chapters = {}
    missing = []
    # CH11 is retained only as a diagnostic side channel. Its PASS, FAIL,
    # BLOCKED, blockers, receipt hash, or identity state is never consumed by
    # this certifying Step G aggregate, including for recursive children.
    ch11_row = ctx.get("ch11_candidate")
    ch11_identity = (ch11_row.get("ch3_ch4_ch5_candidate_identity_sha256", ch11_row.get("candidate_identity_sha256"))
                     if isinstance(ch11_row, Mapping) else None)
    ch11_diagnostic_status = (ch11_row.get("diagnostic_status", ch11_row.get("status", "UNTESTABLE"))
                              if isinstance(ch11_row, Mapping) else "UNTESTABLE")
    ch11_diagnostic = {
        "status": "DIAGNOSTIC_ONLY",
        "diagnostic_status": str(ch11_diagnostic_status or "UNTESTABLE").upper(),
        "identity_sha256": ch11_identity,
        "identity_bound_for_diagnostic_display": bool(expected and ch11_identity == expected),
        "authorization_mode": "DIAGNOSTIC_ONLY",
        "gate_effect": "DIAGNOSTIC_ONLY",
        "certification_evidence_eligible": False,
        "certification_evidence_consumed": False,
        "final_lock_permitted": False,
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "certification_authority": "NONE",
    }
    for name in ("ch10_candidate", "ch12_candidate"):
        row = ctx.get(name)
        identity_sha = row.get("ch3_ch4_ch5_candidate_identity_sha256", row.get("candidate_identity_sha256")) if isinstance(row, Mapping) else None
        chapters[name] = {"status": _row_status(row), "identity_sha256": identity_sha,
                          "hard_blockers": deepcopy(row.get("hard_blockers", [])) if isinstance(row, Mapping) else []}
        if not isinstance(row, Mapping) or identity_sha != expected:
            missing.append(name)
    evidence = {"chapters": chapters, "non_gating_diagnostics": {"ch11_candidate": ch11_diagnostic},
                "consumed_certification_chapters": ["CH10", "CH12"],
                "excluded_diagnostic_chapters": ["CH11"]}
    if missing:
        return _status("UNTESTABLE", "ADVANCED_CHAPTER_EVIDENCE_NOT_EXACT_IDENTITY_BOUND", "CH10/CH12 results are not present as exact composite-identity-bound candidate receipts; CH11 is diagnostic-only and is not a prerequisite.", {**evidence, "missing_or_unbound": missing})
    states = [x["status"] for x in chapters.values()]
    if "FAIL" in states:
        return _status("FAIL", "ADVANCED_RULE_CONTRADICTION", "An exact-identity-bound active advanced rule failed.", evidence)
    if "BLOCKED" in states:
        return _status("BLOCKED", "ADVANCED_RULE_PREREQUISITE_BLOCKED", "An active advanced-rules prerequisite failed.", evidence)
    if any(x != "PASS" for x in states):
        return _status("PENDING" if "PENDING" in states else "UNTESTABLE", "ADVANCED_RULES_INCOMPLETE", "One or more active advanced rule/guideline assessments remain incomplete.", evidence)
    return _status("PASS", "ADVANCED_RULES_AND_GUIDELINES_COMPLETE", "CH10/CH12 independently evaluated this exact candidate identity; CH11 diagnostics were retained but excluded from certification evidence.", evidence)


def _step_h(ctx: Mapping[str, Any], prerequisites: list[Mapping[str, Any]]) -> dict:
    if any(x.get("status") != "PASS" for x in prerequisites):
        return _status("BLOCKED", "STEP_A_TO_G_PREREQUISITES_INCOMPLETE", "Controlled compaction is not entered while any prerequisite A-G step remains incomplete.", {x.get("step"): x.get("status") for x in prerequisites})
    ch7 = ctx.get("ch7_candidate")
    mapping = ch7.get("source_compaction_mapping") if isinstance(ch7, Mapping) else None
    if not isinstance(mapping, Mapping):
        return _status("UNTESTABLE", "CH7_SOURCE_COMPACTION_MAP_MISSING", "No candidate-bound source compaction map was supplied.")
    if mapping.get("status") != "PASS":
        return _status("BLOCKED" if mapping.get("status") in {"FAIL", "FAILED_VALIDATION"} else "UNTESTABLE",
                       "CH7_SOURCE_COMPACTION_MAP_NOT_PASS", "The Chapter 7 source-defined compaction map did not validate.", mapping)
    parent = ctx.get("parent_candidate")
    ch3_output = ctx.get("ch3_output")
    receipt = ctx.get("ch6_receipt")
    if not isinstance(parent, Mapping) or not isinstance(ch3_output, Mapping) or not isinstance(receipt, Mapping):
        return _status("UNTESTABLE", "CONTROLLED_COMPACTION_PARENT_EVIDENCE_MISSING", "The exact parent candidate, sealed CH3 output or applicable CH6 receipt is missing.")
    parent_with_receipt = deepcopy(dict(parent))
    parent_with_receipt["chapter6_evidence_receipt"] = deepcopy(dict(receipt))
    try:
        adapter = _load_adapter()
        reassess = adapter.reassess_candidate(parent_with_receipt, ch3_output,
            expected_cutoff=(ctx.get("candidate_identity", {}).get("ch3", {}) or {}).get("as_of"),
            parent_input_index=ctx.get("candidate_input_index"))
    except Exception as exc:
        return _status("BLOCKED", "CONTROLLED_COMPACTION_EXECUTION_EXCEPTION", f"{type(exc).__name__}: {str(exc)[:500]}")
    ctx["actual_step_h_compaction"] = reassess
    if reassess.get("status") == "BLOCKED":
        return _status("BLOCKED", "CONTROLLED_COMPACTION_ADAPTER_BLOCKED", "The source-defined CH7 compaction/CH3 reassessment adapter rejected the parent evidence.", reassess)
    if not isinstance(reassess, Mapping) or not isinstance(reassess.get("compaction_receipt"), Mapping) or not isinstance(reassess.get("derived_ch3"), Mapping):
        return _status("PENDING", "CONTROLLED_COMPACTION_EXECUTION_AWAITED", "The source map is valid, but the actual derived compaction receipt and fresh CH3 rerun are not yet available.", reassess)
    receipt = reassess["compaction_receipt"]
    receipt_sha = receipt.get("compaction_receipt_sha256")
    core = {k: v for k, v in receipt.items() if k not in {"compaction_receipt_sha256", "derived_wave_id", "constituent_count", "operation"}}
    # The adapter's receipt body is a canonical SHA over its declared core fields.
    if not isinstance(receipt_sha, str) or _sha(core) != receipt_sha:
        # Permit the adapter's exact core when it includes the fixed receipt schema.
        # A mismatch is an integrity block, never a reason to accept the compaction.
        return _status("BLOCKED", "COMPACTION_RECEIPT_HASH_MISMATCH", "The CH7 compacted ledger receipt did not recompute.", {"declared": receipt_sha, "recomputed": _sha(core)})
    derived = reassess.get("derived_ch3")
    if reassess.get("parent_ledger_mutated") is not False or reassess.get("parent_ch4_result_replaced") is not False or reassess.get("parent_ch6_receipt_reused") is not False:
        return _status("BLOCKED", "COMPACTION_PARENT_IMMUTABILITY_VIOLATION", "The compaction adapter did not preserve the parent ledger/CH4 result or reported reuse of the parent CH6 receipt.", {
            "parent_ledger_mutated": reassess.get("parent_ledger_mutated"),
            "parent_ch4_result_replaced": reassess.get("parent_ch4_result_replaced"),
            "parent_ch6_receipt_reused": reassess.get("parent_ch6_receipt_reused")})
    if not all(isinstance(derived.get(k), str) and len(derived[k]) == 64 for k in ("wave_ledger_sha256", "pivot_ledger_sha256", "source_snapshot_sha256")):
        return _status("BLOCKED", "POST_COMPACTION_CH3_IDENTITY_INCOMPLETE", "The post-compaction CH3 child ledger hashes are incomplete.", derived)
    return _status("PASS", "CONTROLLED_SOURCE_COMPACTION_AND_CH3_RERUN_COMPLETE", "The CH7 source map generated a hash-bound derived base Structure, preserved the parent ledger, and ran fresh CH3 on the derived ledger.", {
        "map_rule_id": mapping.get("rule_id"), "base_structure": mapping.get("computed_base_structure"),
        "compaction_receipt_sha256": receipt_sha, "derived_wave_id": receipt.get("derived_wave_id"),
        "derived_wave_ledger_sha256": derived.get("wave_ledger_sha256"),
        "derived_pivot_ledger_sha256": derived.get("pivot_ledger_sha256"),
        "parent_ledger_mutated": reassess.get("parent_ledger_mutated"),
        "parent_ch4_result_replaced": reassess.get("parent_ch4_result_replaced"),
        "parent_ch6_receipt_reused": reassess.get("parent_ch6_receipt_reused")})


def _step_i(ctx: Mapping[str, Any], step_h: Mapping[str, Any]) -> dict:
    if step_h.get("status") != "PASS":
        return _status("BLOCKED", "STEP_H_COMPACTION_PREREQUISITE", "Complexity is not assigned before a validated source compaction.")
    ch7 = ctx.get("ch7_candidate")
    complexity = ch7.get("complexity_derivation") if isinstance(ch7, Mapping) else None
    candidate = ctx.get("parent_candidate") if isinstance(ctx.get("parent_candidate"), Mapping) else {}
    envelope = candidate.get("ch3_ch4_ch5_candidate_identity") if isinstance(candidate.get("ch3_ch4_ch5_candidate_identity"), Mapping) else {}
    expected_identity = ctx.get("candidate_identity_sha256")
    expected_candidate_id = candidate.get("candidate_id")
    binding = ch7.get("candidate_identity_binding") if isinstance(ch7, Mapping) else None
    compaction = (ctx.get("actual_step_h_compaction") or {}).get("compaction_receipt") if isinstance(ctx.get("actual_step_h_compaction"), Mapping) else None
    if not isinstance(complexity, Mapping):
        return _status("UNTESTABLE", "CH7_RECURSIVE_COMPLEXITY_PROOF_MISSING", "No verified recursive complexity proof tree is available.")
    if complexity.get("status") == "FAIL":
        return _status("FAIL", "CH7_RECURSIVE_COMPLEXITY_CONTRADICTION", "The candidate-bound recursive complexity proof failed.", complexity)
    if complexity.get("status") != "PASS":
        return _status("UNTESTABLE", "CH7_RECURSIVE_COMPLEXITY_UNRESOLVED", "The CH7 recursive child tree, exact CH6 receipts or Degree support remain incomplete.", complexity)
    if not isinstance(binding, Mapping) or binding.get("valid") is not True or binding.get("identity_sha256") != expected_identity:
        return _status("BLOCKED", "CH7_COMPLEXITY_ROOT_IDENTITY_NOT_EXACT", "Complexity evidence is not bound to the exact composite candidate identity.", binding)
    if complexity.get("root_identity_sha256") != expected_identity or complexity.get("root_candidate_id") != expected_candidate_id:
        return _status("BLOCKED", "CH7_COMPLEXITY_PROOF_ROOT_MISMATCH", "The recursive complexity proof tree root differs from the parent candidate identity.", {
            "expected_candidate_id": expected_candidate_id, "actual_candidate_id": complexity.get("root_candidate_id"),
            "expected_identity_sha256": expected_identity, "actual_identity_sha256": complexity.get("root_identity_sha256")})
    if not isinstance(compaction, Mapping):
        return _status("BLOCKED", "STEP_I_COMPACTION_RECEIPT_MISSING", "Complexity designation cannot follow an absent actual compaction receipt.")
    ch3_identity = envelope.get("ch3") if isinstance(envelope.get("ch3"), Mapping) else {}
    ch4_identity = envelope.get("ch4") if isinstance(envelope.get("ch4"), Mapping) else {}
    compaction_bindings = {
        "parent_candidate_id": expected_candidate_id,
        "parent_identity_sha256": expected_identity,
        "source_wave_ledger_sha256": ch3_identity.get("wave_ledger_sha256"),
        "source_pivot_ledger_sha256": ch3_identity.get("pivot_ledger_sha256"),
        "source_candidate_sha256": ch4_identity.get("source_candidate_sha256"),
        "timeframe": ch3_identity.get("timeframe"),
    }
    compaction_mismatches = [key for key, expected in compaction_bindings.items() if compaction.get(key) != expected]
    if compaction_mismatches:
        return _status("BLOCKED", "STEP_I_COMPACTION_ROOT_BINDING_MISMATCH", "The compaction receipt is not bound to the exact candidate, CH3 ledger, CH4 grouping and timeframe.", {
            "mismatches": compaction_mismatches, "compaction_receipt": compaction})
    # Recompute the exact CH7 proof-tree hash from the source tree retained in
    # the original candidate input. A CH7 PASS scalar/hash without its tree is
    # not enough to execute Step I.
    tree = candidate.get("verified_structure_tree")
    if not isinstance(tree, Mapping):
        pattern = candidate.get("pattern") if isinstance(candidate.get("pattern"), Mapping) else {}
        tree = pattern.get("verified_structure_tree")
    if not isinstance(tree, Mapping):
        input_record = ch7.get("input_record") if isinstance(ch7.get("input_record"), Mapping) else {}
        tree = input_record.get("verified_structure_tree")
        if not isinstance(tree, Mapping) and isinstance(input_record.get("pattern"), Mapping):
            tree = input_record["pattern"].get("verified_structure_tree")
    declared_tree_sha = complexity.get("proof_tree_sha256")
    if not isinstance(tree, Mapping):
        return _status("UNTESTABLE", "CH7_COMPLEXITY_PROOF_TREE_PAYLOAD_NOT_RETAINED", "The complexity proof reports a hash but the exact source tree payload is not retained for independent recomputation.", {
            "declared_proof_tree_sha256": declared_tree_sha, "node_count": complexity.get("node_count")})
    try:
        actual_tree_sha = _sha(tree)
    except (TypeError, ValueError):
        return _status("BLOCKED", "CH7_COMPLEXITY_PROOF_TREE_NOT_CANONICAL", "The recursive complexity proof tree cannot be canonically hashed.")
    nodes = complexity.get("nodes")
    if not isinstance(declared_tree_sha, str) or actual_tree_sha != declared_tree_sha:
        return _status("BLOCKED", "CH7_COMPLEXITY_PROOF_TREE_HASH_MISMATCH", "The retained recursive proof tree does not match the CH7 complexity receipt.", {
            "declared_proof_tree_sha256": declared_tree_sha, "recomputed_proof_tree_sha256": actual_tree_sha})
    if not isinstance(nodes, list) or not nodes or complexity.get("node_count") != len(nodes):
        return _status("UNTESTABLE", "CH7_COMPLEXITY_VERIFIED_NODE_LEDGER_INCOMPLETE", "CH7 did not retain a complete node ledger matching its recursive complexity proof.", {
            "node_count": complexity.get("node_count"), "retained_node_count": len(nodes) if isinstance(nodes, list) else None})
    if complexity.get("legacy_caller_values_used") is not False:
        return _status("BLOCKED", "CH7_COMPLEXITY_CALLER_SCALAR_USED", "Caller-supplied complexity scalars cannot contribute to Step I.", {
            "legacy_caller_values_used": complexity.get("legacy_caller_values_used")})
    return _status("PASS", "CH7_RECURSIVE_COMPLEXITY_TREE_RECOMPUTED", "The exact retained CH7 proof tree hash, verified node ledger, root composite identity and actual compaction receipt were independently reconciled.", {
        "complexity_level": complexity.get("complexity_level"),
        "complexity_category": complexity.get("complexity_category"),
        "underline_count": complexity.get("underline_count"),
        "proof_tree_sha256": declared_tree_sha,
        "verified_node_count": len(nodes),
        "compaction_receipt_sha256": compaction.get("compaction_receipt_sha256"),
        "parent_identity_sha256": expected_identity,
        "authority": "NON_GATING_STRUCTURAL_DIAGNOSTIC_ONLY"})


def _post_compaction_checks(record: Mapping[str, Any]) -> dict:
    """Run fresh A/B on the derived CH3 output and verify complete source scan."""
    derived = record.get("derived_ch3") if isinstance(record.get("derived_ch3"), Mapping) else {}
    ch3_output = derived.get("recursive_output")
    step_a = _validate_ch3(ch3_output)
    step_b = _step_b(ch3_output if isinstance(ch3_output, Mapping) else {}, step_a)
    scan = record.get("source_scan")
    if not isinstance(scan, Mapping):
        scan = derived.get("source_scan") if isinstance(derived.get("source_scan"), Mapping) else None
    scan_valid = False
    scan_errors = []
    if not isinstance(scan, Mapping):
        scan_errors.append("POST_COMPACTION_SOURCE_SCAN_MISSING")
    else:
        nested_scan = derived.get("source_scan")
        if not isinstance(nested_scan, Mapping) or _sha(nested_scan) != _sha(scan):
            scan_errors.append("POST_COMPACTION_SOURCE_SCAN_DUPLICATE_BINDING_MISMATCH")
        reentry = record.get("ch4_reentry") if isinstance(record.get("ch4_reentry"), Mapping) else {}
        if reentry.get("source_scan_sha256") != scan.get("source_scan_sha256"):
            scan_errors.append("POST_COMPACTION_CH4_REENTRY_SCAN_RECEIPT_MISMATCH")
        core = {k: v for k, v in scan.items() if k != "source_scan_sha256"}
        declared = scan.get("source_scan_sha256")
        if not isinstance(declared, str) or _sha(core) != declared:
            scan_errors.append("POST_COMPACTION_SOURCE_SCAN_HASH_MISMATCH")
        if scan.get("scan_complete") is not True:
            scan_errors.append("POST_COMPACTION_SOURCE_SCAN_INCOMPLETE")
        if scan.get("derived_wave_ledger_sha256") != derived.get("wave_ledger_sha256"):
            scan_errors.append("POST_COMPACTION_SCAN_WAVE_LEDGER_MISMATCH")
        if scan.get("derived_pivot_ledger_sha256") != derived.get("pivot_ledger_sha256"):
            scan_errors.append("POST_COMPACTION_SCAN_PIVOT_LEDGER_MISMATCH")
        ch3_execution = derived.get("recursive_output") if isinstance(derived.get("recursive_output"), Mapping) else {}
        ch3_execution_core = {key: deepcopy(ch3_execution.get(key)) for key in (
            "engine", "status", "timeframe", "as_of", "source_snapshot_sha256",
            "chapter5_source_wave_ledger_sha256", "chapter5_source_pivot_ledger_sha256",
            "rule_contexts", "source_predicate_execution_summary", "pattern_isolation_procedure_audit",
            "untestable_window_count", "untestable_windows", "source_predicate_inventory",
        )}
        if scan.get("derived_ch3_execution_sha256") != _sha(ch3_execution_core):
            scan_errors.append("POST_COMPACTION_CH3_EXECUTION_EVIDENCE_HASH_MISMATCH")
        if str(scan.get("timeframe")) != str(derived.get("timeframe")) or _instant(scan.get("as_of")) != _instant(derived.get("as_of")):
            scan_errors.append("POST_COMPACTION_SCAN_CUTOFF_OR_TIMEFRAME_MISMATCH")
        count = scan.get("eligible_new_l3_l5_candidate_count")
        if not isinstance(count, int) or count < 0:
            scan_errors.append("POST_COMPACTION_SCAN_ELIGIBLE_COUNT_INVALID")
        else:
            hashes = scan.get("eligible_new_l3_l5_candidate_hashes")
            if not isinstance(hashes, list) or len(hashes) != count or any(not isinstance(x, str) or len(x) != 64 for x in hashes):
                scan_errors.append("POST_COMPACTION_SCAN_ELIGIBLE_HASH_LEDGER_INVALID")
        for count_key, hashes_key in (("raw_bridge_candidate_count", "raw_bridge_candidate_hashes"),
                                      ("preserved_noneligible_count", "preserved_noneligible_hashes")):
            count_value, hash_values = scan.get(count_key), scan.get(hashes_key)
            if not isinstance(count_value, int) or count_value < 0 or not isinstance(hash_values, list) or len(hash_values) != count_value:
                scan_errors.append("POST_COMPACTION_SCAN_ACCOUNTING_MISMATCH:" + count_key)
        reentry = record.get("ch4_reentry") if isinstance(record.get("ch4_reentry"), Mapping) else {}
        children = record.get("child_identities") if isinstance(record.get("child_identities"), list) else []
        if reentry.get("fresh_ch4_evaluation_performed") is True:
            if reentry.get("candidate_count") != len(children):
                scan_errors.append("POST_COMPACTION_CH4_CHILD_ACCOUNTING_MISMATCH")
            indices = [x.get("post_ch4_candidate_index") for x in children if isinstance(x, Mapping)]
            if len(indices) != len(children) or len(indices) != len(set(indices)):
                scan_errors.append("POST_COMPACTION_CHILD_INDEX_LEDGER_INVALID")
            for child in children:
                if not isinstance(child, Mapping):
                    scan_errors.append("POST_COMPACTION_CHILD_IDENTITY_MALFORMED")
                    continue
                child_core = {k: v for k, v in child.items() if k != "identity_sha256"}
                if child.get("identity_sha256") != _sha(child_core):
                    scan_errors.append("POST_COMPACTION_CHILD_IDENTITY_HASH_MISMATCH")
        elif children:
            scan_errors.append("POST_COMPACTION_CHILD_IDENTITIES_WITHOUT_CH4_EVALUATION")
        scan_valid = not scan_errors
    if step_a.get("status") != "PASS" or step_b.get("status") != "PASS":
        states = [step_a.get("status"), step_b.get("status")]
        state = "FAIL" if "FAIL" in states else "BLOCKED" if "BLOCKED" in states else "UNTESTABLE" if "UNTESTABLE" in states else "PENDING"
    elif scan_errors:
        state = "BLOCKED" if any("HASH_MISMATCH" in x or "MISMATCH" in x for x in scan_errors) else "UNTESTABLE"
    else:
        state = "PASS"
    return {"status": state, "step_a": step_a, "step_b": step_b,
            "source_scan_valid": scan_valid, "source_scan": deepcopy(scan) if isinstance(scan, Mapping) else None,
            "source_scan_errors": scan_errors,
            "eligible_new_l3_l5_candidate_count": scan.get("eligible_new_l3_l5_candidate_count") if isinstance(scan, Mapping) else None,
            "derived_ch3_wave_ledger_sha256": derived.get("wave_ledger_sha256"),
            "derived_ch3_pivot_ledger_sha256": derived.get("pivot_ledger_sha256"),
            "as_of": derived.get("as_of"), "timeframe": derived.get("timeframe")}


def _terminal_leaf(record: Mapping[str, Any], checks: Mapping[str, Any]) -> bool:
    return bool(checks.get("status") == "PASS" and checks.get("source_scan_valid") is True
        and checks.get("eligible_new_l3_l5_candidate_count") == 0
        and not (record.get("child_identities") or []))


def _recursive_loop(ctx: Mapping[str, Any], initial: Mapping[str, Any], *, max_iterations: int = MAX_ITERATIONS) -> dict:
    """Bounded reassessment queue. Each further iteration needs fresh child CH5 and CH6.

    The initial iteration is the real CH7 adapter result, not an assertion. A
    child is enqueued only from the adapter's identity-hashed child ledger. A
    parent CH5 or CH6 receipt is never copied into a child.
    """
    trace, queue, visited, blockers, holds = [], [], set(), [], []
    try:
        max_iterations = max(1, min(MAX_ITERATIONS, int(max_iterations)))
    except (TypeError, ValueError):
        max_iterations = MAX_ITERATIONS
    if isinstance(initial, Mapping):
        queue.append({"depth": 0, "record": initial, "parent_identity": ctx.get("candidate_identity_sha256")})
    child_total = 0
    processed_states = 0
    while queue and processed_states < max_iterations:
        item = queue.pop(0)
        processed_states += 1
        record = item["record"]
        identity = str(item.get("parent_identity") or "")
        fingerprint = _sha({"identity": identity, "compaction": (record.get("compaction_receipt") or {}).get("compaction_receipt_sha256"),
                            "derived_ch3": record.get("derived_ch3"), "child_ids": [x.get("identity_sha256") for x in (record.get("child_identities") or []) if isinstance(x, Mapping)]})
        if fingerprint in visited:
            blockers.append({"code": "REASSESSMENT_CYCLE_DETECTED", "depth": item["depth"], "fingerprint": fingerprint})
            break
        visited.add(fingerprint)
        derived = record.get("derived_ch3") if isinstance(record.get("derived_ch3"), Mapping) else {}
        reentry = record.get("ch4_reentry") if isinstance(record.get("ch4_reentry"), Mapping) else {}
        children = record.get("child_identities") if isinstance(record.get("child_identities"), list) else []
        post_checks = _post_compaction_checks(record)
        trace.append({"iteration": len(trace) + 1, "depth": item["depth"],
                      "parent_identity_sha256": identity,
                      "compaction_receipt_sha256": (record.get("compaction_receipt") or {}).get("compaction_receipt_sha256"),
                      "derived_ch3_wave_ledger_sha256": derived.get("wave_ledger_sha256"),
                      "derived_ch3_pivot_ledger_sha256": derived.get("pivot_ledger_sha256"),
                      "fresh_ch4_evaluation_performed": reentry.get("fresh_ch4_evaluation_performed") is True,
                      "ch4_reentry_status": reentry.get("status"),
                      "post_compaction_A_status": post_checks["step_a"].get("status"),
                      "post_compaction_B_status": post_checks["step_b"].get("status"),
                      "post_compaction_source_scan_valid": post_checks.get("source_scan_valid"),
                      "post_compaction_source_scan_sha256": (post_checks.get("source_scan") or {}).get("source_scan_sha256"),
                      "eligible_new_l3_l5_candidate_count": post_checks.get("eligible_new_l3_l5_candidate_count"),
                      "child_identity_count": len(children)})
        child_total += len(children)
        if child_total > MAX_CHILDREN:
            blockers.append({"code": "REASSESSMENT_CHILD_BUDGET_EXCEEDED", "limit": MAX_CHILDREN})
            break
        if post_checks.get("status") != "PASS":
            holds.append({"code": "POST_COMPACTION_STEP_A_B_OR_SOURCE_SCAN_NOT_VALID",
                          "status": post_checks.get("status") or "UNTESTABLE",
                          "depth": item["depth"], "evidence": post_checks})
            continue
        if not children:
            if _terminal_leaf(record, post_checks):
                trace[-1]["terminal_leaf"] = True
                trace[-1]["terminal_leaf_status"] = "PASS"
                trace[-1]["terminal_scan_sha256"] = (post_checks.get("source_scan") or {}).get("source_scan_sha256")
                continue
            holds.append({"code": "NO_CHILD_STRUCTURE_IDENTITY_TO_REASSESS",
                          "status": "UNTESTABLE", "depth": item["depth"],
                          "evidence": post_checks})
            continue
        if reentry.get("candidate_evidence_gate_pass") is not True:
            state = str(reentry.get("status") or record.get("status") or "PENDING").upper()
            state = state if state in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"} else "PENDING"
            holds.append({"code": "FRESH_CH4_REENTRY_GATE_NOT_PASS", "status": state,
                          "child_identity_count": len(children),
                          "ch4_reentry_status": reentry.get("status"),
                          "parent_identity_sha256": identity,
                          "children_not_advanced": True})
            continue
        for child in children:
            if not isinstance(child, Mapping):
                blockers.append({"code": "MALFORMED_CHILD_IDENTITY_RETAINED", "record_sha256": _sha(child)})
                continue
            child_sha = child.get("identity_sha256")
            core = {k: v for k, v in child.items() if k != "identity_sha256"}
            if not isinstance(child_sha, str) or _sha(core) != child_sha:
                blockers.append({"code": "CHILD_IDENTITY_HASH_MISMATCH", "declared": child_sha, "actual": _sha(core)})
                continue
            builder = ctx.get("recursive_child_builder")
            if not callable(builder):
                holds.append({"code": "FRESH_CHILD_PIPELINE_BUILDER_UNAVAILABLE", "status": "PENDING",
                              "child_identity_sha256": child_sha, "parent_ch6_receipt_reusable": False})
                continue
            try:
                artifacts = builder(deepcopy(dict(child)), deepcopy(dict(record)))
                if not isinstance(artifacts, Mapping) or artifacts.get("status") != "PASS":
                    state = str((artifacts or {}).get("status") or "PENDING").upper()
                    if state not in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"}:
                        state = "UNTESTABLE"
                    holds.append({"code": "FRESH_CHILD_PIPELINE_NOT_READY", "status": state,
                                  "child_identity_sha256": child_sha,
                                  "detail": deepcopy(artifacts)})
                    continue
                fresh_candidate = artifacts.get("candidate")
                fresh_ch3 = artifacts.get("ch3_output")
                fresh_ch5 = artifacts.get("ch5_specialist")
                fresh_ch6 = artifacts.get("ch6_receipt")
                fresh_ch7 = artifacts.get("ch7_candidate")
                child_ctx = artifacts.get("workflow_context")
                if not all(isinstance(x, Mapping) for x in (fresh_candidate, fresh_ch3, fresh_ch5, fresh_ch6, fresh_ch7, child_ctx)):
                    blockers.append({"code": "FRESH_CHILD_ARTIFACT_SCHEMA_INCOMPLETE", "child_identity_sha256": child_sha})
                    continue
                if fresh_ch5.get("ch3_ch4_ch5_candidate_identity_sha256") != fresh_candidate.get("ch3_ch4_ch5_candidate_identity_sha256"):
                    blockers.append({"code": "FRESH_CHILD_CH5_IDENTITY_MISMATCH", "child_identity_sha256": child_sha})
                    continue
                if fresh_ch6.get("receipt_sha256") == ctx.get("ch6_receipt", {}).get("receipt_sha256"):
                    blockers.append({"code": "PARENT_CH6_RECEIPT_REUSED_FOR_CHILD", "child_identity_sha256": child_sha})
                    continue
                # Run B-G again on the new child. This is a fresh assessment;
                # no parent chapter result may satisfy a child prerequisite.
                child_ok, child_errors = _candidate_identity_ok(fresh_candidate, child_ctx)
                ca = _validate_ch3(fresh_ch3)
                cb = _step_b(fresh_ch3, ca)
                cc = _step_c(child_ctx, child_ok, child_errors, cb)
                cd = _step_d(child_ctx, cc)
                ce = _step_e(child_ctx, cd)
                cf = _step_f(child_ctx, ce)
                cg = _step_g(child_ctx, cf)
                child_step_states = {"A": ca, "B": cb, "C": cc, "D": cd, "E": ce, "F": cf, "G": cg}
                trace.append({"iteration": len(trace) + 1, "depth": item["depth"] + 1,
                              "child_identity_sha256": child_sha,
                              "child_step_statuses": {k: v.get("status") for k, v in child_step_states.items()},
                              "fresh_child_ch5_identity_sha256": fresh_ch5.get("ch3_ch4_ch5_candidate_identity_sha256"),
                              "fresh_child_ch6_receipt_sha256": fresh_ch6.get("receipt_sha256"),
                              "fresh_child_ch7_identity_sha256": (fresh_ch7.get("candidate_identity_binding") or {}).get("identity_sha256")})
                if any(v.get("status") != "PASS" for v in child_step_states.values()):
                    _child_states = [str(v.get("status") or "UNTESTABLE").upper() for v in child_step_states.values()]
                    _child_hold_state = ("FAIL" if "FAIL" in _child_states else "BLOCKED" if "BLOCKED" in _child_states
                                         else "UNTESTABLE" if "UNTESTABLE" in _child_states
                                         else "PENDING")
                    holds.append({"code": "CHILD_A_TO_G_REASSESSMENT_NOT_COMPLETE", "status": _child_hold_state,
                                  "child_identity_sha256": child_sha,
                                  "step_statuses": {k: v.get("status") for k, v in child_step_states.items()},
                                  "parent_evidence_reused": False})
                    continue
                child_h = _step_h(child_ctx, [{"step": k, "status": v.get("status")} for k, v in child_step_states.items()])
                child_i = _step_i(child_ctx, child_h)
                child_outcome = child_ctx.get("actual_step_h_compaction")
                if child_h.get("status") != "PASS" or child_i.get("status") != "PASS" or not isinstance(child_outcome, Mapping):
                    _hi_states = [str(x.get("status") or "UNTESTABLE").upper() for x in (child_h, child_i)]
                    _hi_state = ("FAIL" if "FAIL" in _hi_states else "BLOCKED" if "BLOCKED" in _hi_states
                                 else "UNTESTABLE" if "UNTESTABLE" in _hi_states else "PENDING")
                    holds.append({"code": "CHILD_H_I_COMPACTION_OR_COMPLEXITY_NOT_COMPLETE", "status": _hi_state,
                                  "child_identity_sha256": child_sha,
                                  "step_h_status": child_h.get("status"), "step_i_status": child_i.get("status"),
                                  "step_h_reason": child_h.get("reason_code"), "step_i_reason": child_i.get("reason_code"),
                                  "parent_evidence_reused": False})
                    continue
                child_reentry = child_outcome.get("ch4_reentry") if isinstance(child_outcome.get("ch4_reentry"), Mapping) else {}
                _child_post_checks = _post_compaction_checks(child_outcome) if isinstance(child_outcome, Mapping) else {"status": "UNTESTABLE"}
                if isinstance(child_outcome.get("derived_ch3"), Mapping) and _child_post_checks.get("status") == "PASS" and _child_post_checks.get("source_scan_valid") is True and _child_post_checks.get("eligible_new_l3_l5_candidate_count") == 0 and not (child_outcome.get("child_identities") or []):
                    child_j = _status("PASS", "CHILD_POST_COMPACTION_STEP_B_AND_SOURCE_SCAN_COMPLETE",
                        "The compacted child passed fresh Step A/B and a complete source scan found no further eligible new :L3/:L5 branch at the immutable cutoff.",
                        _child_post_checks)
                elif isinstance(child_outcome.get("derived_ch3"), Mapping) and child_reentry.get("fresh_ch4_evaluation_performed") is True:
                    if child_reentry.get("candidate_evidence_gate_pass") is True and _child_post_checks.get("status") == "PASS":
                        child_j = _status("PASS", "ACTUAL_CHILD_CH3_CH4_REASSESSMENT_EXECUTED",
                            "The child compaction created a distinct CH3 ledger and the fresh CH4 candidate-evidence gate passed.",
                            {"derived_wave_ledger_sha256": (child_outcome.get("derived_ch3") or {}).get("wave_ledger_sha256"),
                             "fresh_ch4_evaluation_performed": True,
                             "candidate_evidence_gate_pass": True,
                             "ch4_reentry_status": child_reentry.get("status")})
                    else:
                        _child_j_state = str(child_reentry.get("status") or "PENDING").upper()
                        if _child_post_checks.get("status") != "PASS":
                            _child_j_state = str(_child_post_checks.get("status") or "UNTESTABLE").upper()
                        _child_j_state = _child_j_state if _child_j_state in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"} else "PENDING"
                        child_j = _status(_child_j_state, "CHILD_CH4_REENTRY_GATE_NOT_PASS",
                            "Fresh CH4 executed, but the candidate-evidence gate did not pass; recursion stops on this branch.",
                            {"candidate_evidence_gate_pass": False, "ch4_reentry_status": child_reentry.get("status")})
                else:
                    child_j = _status("PENDING", "CHILD_CH4_REENTRY_AWAITED", "The child CH3 rerun has not produced a fresh source-bound CH4 re-entry.", child_reentry)
                trace.append({"iteration": len(trace) + 1, "depth": item["depth"] + 1,
                              "child_identity_sha256": child_sha,
                              "child_step_statuses": {**{k: v.get("status") for k, v in child_step_states.items()},
                                                       "H": child_h.get("status"), "I": child_i.get("status"), "J": child_j.get("status")},
                              "child_post_compaction_A_status": (_child_post_checks.get("step_a") or {}).get("status"),
                              "child_post_compaction_B_status": (_child_post_checks.get("step_b") or {}).get("status"),
                              "post_compaction_source_scan_valid": _child_post_checks.get("source_scan_valid"),
                              "child_source_scan_sha256": ((_child_post_checks.get("source_scan") or {}).get("source_scan_sha256")),
                              "child_terminal_leaf": child_j.get("reason_code") == "CHILD_POST_COMPACTION_STEP_B_AND_SOURCE_SCAN_COMPLETE",
                              "child_compaction_receipt_sha256": (child_outcome.get("compaction_receipt") or {}).get("compaction_receipt_sha256")})
                if child_j.get("status") == "PASS":
                    queue.append({"depth": item["depth"] + 1, "record": child_outcome,
                                  "parent_identity": fresh_candidate.get("ch3_ch4_ch5_candidate_identity_sha256")})
                else:
                    holds.append({"code": "CHILD_J_REASSESSMENT_NOT_PASSED", "status": child_j.get("status"),
                                  "child_identity_sha256": child_sha,
                                  "reason_code": child_j.get("reason_code"),
                                  "parent_evidence_reused": False})
            except Exception as exc:
                blockers.append({"code": "RECURSIVE_REASSESSMENT_EXECUTION_FAILED",
                                 "child_identity_sha256": child_sha,
                                 "error": f"{type(exc).__name__}: {str(exc)[:500]}"})
    if queue and processed_states >= max_iterations:
        blockers.append({"code": "REASSESSMENT_ITERATION_BUDGET_EXCEEDED", "limit": max_iterations,
                         "processed_compaction_states": processed_states, "remaining_queue": len(queue)})
    # Convergence is computed internally from the completed recursive trace.
    # Caller-provided convergence flags/receipts are deliberately ignored.
    terminal_rows = [x for x in trace if x.get("terminal_leaf") is True or x.get("child_terminal_leaf") is True]
    all_trace_scans_valid = bool(trace) and all(
        x.get("post_compaction_source_scan_valid") is True
        for x in trace if "post_compaction_source_scan_valid" in x
    )
    no_open_child_work = not queue and not blockers and not holds
    all_branches_reassessed = no_open_child_work and bool(terminal_rows)
    compaction_receipts = [x.get("compaction_receipt_sha256") or x.get("child_compaction_receipt_sha256")
                           for x in trace if x.get("compaction_receipt_sha256") or x.get("child_compaction_receipt_sha256")]
    source_scan_receipts = [x.get("post_compaction_source_scan_sha256") or x.get("child_source_scan_sha256")
                            for x in trace if x.get("post_compaction_source_scan_sha256") or x.get("child_source_scan_sha256")]
    convergence_core = {
        "schema": "NEOWAVE_CH9_INTERNAL_CUTOFF_CONVERGENCE_RECEIPT_V1",
        "candidate_identity_sha256": ctx.get("candidate_identity_sha256"),
        "timeframe": (ctx.get("candidate_identity") or {}).get("ch3", {}).get("timeframe") if isinstance(ctx.get("candidate_identity"), Mapping) else None,
        "as_of": (ctx.get("candidate_identity") or {}).get("ch3", {}).get("as_of") if isinstance(ctx.get("candidate_identity"), Mapping) else None,
        "compaction_receipt_sha256s": compaction_receipts,
        "source_scan_sha256s": source_scan_receipts,
        "terminal_leaf_count": len(terminal_rows),
        "all_child_branches_reassessed": all_branches_reassessed,
        "no_further_source_defined_compaction": all_branches_reassessed and all_trace_scans_valid,
        "stability_scope": "IMMUTABLE_CUTOFF_ONLY_NOT_FINAL_PATTERN_CERTIFICATION",
    }
    convergence = {**convergence_core, "receipt_sha256": _sha(convergence_core)} if all_branches_reassessed and all_trace_scans_valid else None
    convergence_valid = bool(isinstance(convergence, Mapping)
        and convergence.get("all_child_branches_reassessed") is True
        and convergence.get("no_further_source_defined_compaction") is True
        and isinstance(convergence.get("receipt_sha256"), str)
        and _sha({k: v for k, v in convergence.items() if k != "receipt_sha256"}) == convergence.get("receipt_sha256"))
    stable = bool(convergence_valid and not queue and not blockers and not holds)
    hold_states = [str(x.get("status") or "UNTESTABLE").upper() for x in holds if isinstance(x, Mapping)]
    status = ("FAIL" if "FAIL" in hold_states else "BLOCKED" if blockers or "BLOCKED" in hold_states
              else "PASS" if stable else "UNTESTABLE" if "UNTESTABLE" in hold_states
              else "PENDING" if holds or queue else "UNTESTABLE")
    return {"engine": ENGINE, "status": status, "iterations_executed": processed_states,
            "trace_row_count": len(trace), "max_iterations": max_iterations, "max_children": MAX_CHILDREN,
            "trace": trace, "holds": holds, "blockers": blockers,
            "visited_state_count": len(visited), "child_identity_count": child_total,
            "stable": stable, "stable_condition": "INTERNALLY_DERIVED_LOCAL_FIXED_POINT_AT_IMMUTABLE_CUTOFF",
            "stability_scope": "IMMUTABLE_CUTOFF_ONLY_NOT_FINAL_PATTERN_CERTIFICATION",
            "convergence_receipt_valid": convergence_valid,
            "convergence_receipt": deepcopy(convergence) if isinstance(convergence, Mapping) else None,
            "caller_convergence_receipt_accepted": False,
            "terminal_leaf_count": len(terminal_rows),
            "parent_receipt_reuse_permitted": False}


def _load_adapter():
    path = HERE / "current_layer" / "neowave_ch7_post_compaction_reassessment.py"
    name = "neowave_ch9_recursive_ch7_reassessment_adapter"
    module = sys.modules.get(name)
    if module is None:
        if not path.is_file():
            raise FileNotFoundError(str(path))
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError("CH7_REASSESSMENT_ADAPTER_UNAVAILABLE")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module


def evaluate_workflow(candidate: Mapping[str, Any], context: Any, *, max_iterations: int = MAX_ITERATIONS) -> dict:
    """Execute/verify A-J using pipeline-bound artifacts; caller flags are ignored."""
    out = {"schema": SCHEMA, "engine": ENGINE, "status": "UNTESTABLE",
           "steps": [], "recursive_reassessment": None,
           "candidate_id": candidate.get("candidate_id") if isinstance(candidate, Mapping) else None,
           "candidate_identity_sha256": candidate.get("ch3_ch4_ch5_candidate_identity_sha256") if isinstance(candidate, Mapping) else None,
           "workflow_input_source": "INTERNAL_FULLSTACK_PIPELINE_ARTIFACTS_ONLY",
           "caller_locking_workflow_fields_accepted": False,
           "canonical_selection": "NONE", "structural_mutation_allowed": False,
           "certification_authority": "NONE", "final_lock_permitted": False,
           "final_lock_grant_authority": False, "final_lock_veto_authority": False}
    if not isinstance(candidate, Mapping) or not isinstance(context, Mapping):
        for step, (rule_id, label) in STEP_RULES.items():
            out["steps"].append({"step": step, "rule_id": rule_id, "label": label,
                                 **_status("UNTESTABLE", "PIPELINE_WORKFLOW_CONTEXT_MISSING", "No internal pipeline evidence bundle was provided.")})
        out["status"] = "UNTESTABLE"
        return out
    context = dict(context)
    identity_ok, identity_errors = _candidate_identity_ok(candidate, context)
    ch3 = context.get("ch3_output")
    a = _validate_ch3(ch3)
    b = _step_b(ch3 if isinstance(ch3, Mapping) else {}, a)
    c = _step_c(context, identity_ok, identity_errors, b)
    d = _step_d(context, c)
    e = _step_e(context, d)
    f = _step_f(context, e)
    g = _step_g(context, f)
    h = _step_h(context, [
        {"step": "A", "status": a["status"]}, {"step": "B", "status": b["status"]},
        {"step": "C", "status": c["status"]}, {"step": "D", "status": d["status"]},
        {"step": "E", "status": e["status"]}, {"step": "F", "status": f["status"]},
        {"step": "G", "status": g["status"]},
    ])
    i = _step_i(context, h)
    post = context.get("actual_step_h_compaction")
    if h.get("status") != "PASS":
        j = _status("BLOCKED", "STEP_H_COMPACTION_PREREQUISITE", "Recursive reassessment is withheld until controlled compaction and a fresh CH3 rerun complete.")
        repeat = _status("BLOCKED", "STEP_J_REASSESSMENT_PREREQUISITE", "The B-J loop cannot repeat while the first compaction/reassessment has not completed.")
        loop = {"engine": ENGINE, "status": "BLOCKED", "iterations_executed": 0, "trace": [],
                "holds": [], "blockers": [{"code": "STEP_H_COMPACTION_PREREQUISITE"}], "stable": False}
    elif not isinstance(post, Mapping):
        j = _status("PENDING", "POST_COMPACTION_REASSESSMENT_AWAITED", "The first derived CH3/CH4 reassessment result has not arrived.")
        repeat = _status("PENDING", "RECURSIVE_REASSESSMENT_AWAITED", "The B-J loop is awaiting its first post-compaction reassessment receipt.")
        loop = {"engine": ENGINE, "status": "PENDING", "iterations_executed": 0, "trace": [],
                "holds": [{"code": "POST_COMPACTION_REASSESSMENT_AWAITED", "status": "PENDING"}], "blockers": [], "stable": False}
    else:
        derived = post.get("derived_ch3")
        reentry = post.get("ch4_reentry") if isinstance(post.get("ch4_reentry"), Mapping) else {}
        if isinstance(derived, Mapping):
            _post_checks = _post_compaction_checks(post)
            _j_evidence = {
                "compaction_receipt_sha256": (post.get("compaction_receipt") or {}).get("compaction_receipt_sha256"),
                "derived_ch3_wave_ledger_sha256": derived.get("wave_ledger_sha256"),
                "derived_ch3_pivot_ledger_sha256": derived.get("pivot_ledger_sha256"),
                "post_compaction_step_a_status": _post_checks["step_a"].get("status"),
                "post_compaction_step_b_status": _post_checks["step_b"].get("status"),
                "source_scan_valid": _post_checks.get("source_scan_valid"),
                "source_scan_sha256": (_post_checks.get("source_scan") or {}).get("source_scan_sha256"),
                "eligible_new_l3_l5_candidate_count": _post_checks.get("eligible_new_l3_l5_candidate_count"),
                "ch4_reentry_status": reentry.get("status"),
                "fresh_ch4_evaluation_performed": reentry.get("fresh_ch4_evaluation_performed") is True,
                "candidate_evidence_gate_pass": reentry.get("candidate_evidence_gate_pass") is True,
                "parent_ledger_mutated": post.get("parent_ledger_mutated"),
                "parent_ch4_result_replaced": post.get("parent_ch4_result_replaced"),
                "parent_ch6_receipt_reused": post.get("parent_ch6_receipt_reused")}
            if _post_checks.get("status") != "PASS":
                j = _status(_post_checks.get("status") or "UNTESTABLE", "POST_COMPACTION_STEP_A_B_OR_SCAN_NOT_VALID", "The derived CH3 ledger must pass fresh Step A/B and its source scan must be hash/cutoff-bound before the J reassessment can pass.", _j_evidence)
            elif _post_checks.get("eligible_new_l3_l5_candidate_count") == 0 and not (post.get("child_identities") or []):
                j = _status("PASS", "POST_COMPACTION_BJ_LOCAL_FIXED_POINT", "Fresh derived Step A/B passed and the complete source scan found no further eligible source-bound :L3/:L5 branch at this immutable cutoff.", _j_evidence)
            elif reentry.get("candidate_evidence_gate_pass") is True:
                j = _status("PASS", "ACTUAL_POST_COMPACTION_CH3_CH4_REASSESSMENT_EXECUTED", "CH7 derived a new working ledger, fresh Step A/B passed, and the fresh CH4 candidate-evidence gate passed without replacing the parent result.", _j_evidence)
            elif reentry.get("fresh_ch4_evaluation_performed") is True:
                _reentry_state = str(reentry.get("status") or "PENDING").upper()
                _reentry_state = _reentry_state if _reentry_state in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"} else "PENDING"
                j = _status(_reentry_state, "FRESH_CH4_REENTRY_EVIDENCE_NOT_PASSED", "A fresh CH4 evaluation ran, but its candidate-evidence gate did not pass; child A-J reassessment is held.", _j_evidence)
            else:
                j = _status("UNTESTABLE", "POST_COMPACTION_SOURCE_SCAN_NOT_CONCLUSIVE", "The derived CH3 result does not prove either a completed eligible child branch or a complete scan with no further source-defined compaction.", _j_evidence)
        else:
            j = _status("BLOCKED" if post.get("status") == "BLOCKED" else "UNTESTABLE", "POST_COMPACTION_REASSESSMENT_NOT_COMPLETE", "No verified derived CH3 child ledger is available.", post)
        if i.get("status") != "PASS":
            _i_state = str(i.get("status") or "UNTESTABLE").upper()
            _i_state = _i_state if _i_state in {"PENDING", "UNTESTABLE", "BLOCKED", "FAIL"} else "UNTESTABLE"
            loop = {"engine": ENGINE, "status": _i_state, "iterations_executed": 0, "trace": [],
                    "holds": [{"code": "STEP_I_COMPLEXITY_PREREQUISITE_NOT_PASS", "status": _i_state}],
                    "blockers": [], "stable": False, "parent_receipt_reuse_permitted": False}
            repeat = _status(_i_state, "STEP_I_COMPLEXITY_PREREQUISITE_NOT_PASS", "Recursive reassessment does not start until complexity is assigned from a verified CH7 proof tree.", loop)
        else:
            loop = _recursive_loop(context, post, max_iterations=max_iterations)
            if loop.get("stable") is True:
                repeat = _status("PASS", "SURROUNDING_STRUCTURE_FIXED_POINT_AT_CUTOFF", "The bounded B-J recursion reached an internally derived local fixed point at the immutable cutoff. This is not final pattern certification or lock authority.", loop)
            elif loop.get("status") == "BLOCKED":
                repeat = _status("BLOCKED", "RECURSIVE_REASSESSMENT_BLOCKED", "A recursive identity, integrity, cycle or budget check blocked continuation.", loop)
            elif loop.get("status") == "FAIL":
                repeat = _status("FAIL", "RECURSIVE_REASSESSMENT_RULE_CONTRADICTION", "A recursive child workflow produced a measured rule contradiction.", loop)
            elif loop.get("status") == "UNTESTABLE":
                repeat = _status("UNTESTABLE", "RECURSIVE_REASSESSMENT_EVIDENCE_UNTESTABLE", "The next reassessment cannot be evaluated from the currently available sealed child evidence.", loop)
            else:
                repeat = _status("PENDING", "FRESH_CHILD_CH5_CH6_AND_RECURSIVE_TREE_REQUIRED", "The first compaction/reassessment ran, but the next loop requires a fresh child CH5 replay, exact child CH6 receipt and reassessed recursive tree; parent evidence cannot be reused.", loop)
    out["steps"] = [
        {"step": key, "rule_id": rule_id, "label": label, **state}
        for (key, (rule_id, label)), state in zip(
            [(k, v) for k, v in STEP_RULES.items()],
            [a, b, c, d, e, f, g, h, i, j, repeat])
    ]
    gating = [x["status"] for x in (a, b, c, d, e, f, g, h, i, j, repeat)]
    if "FAIL" in gating:
        overall = "FAIL"
    elif "BLOCKED" in gating:
        overall = "BLOCKED"
    elif "UNTESTABLE" in gating:
        overall = "UNTESTABLE"
    elif "PENDING" in gating:
        overall = "PENDING"
    elif all(x == "NOT_APPLICABLE" for x in gating):
        overall = "NOT_APPLICABLE"
    else:
        overall = "PASS"
    out.update({"status": overall, "recursive_reassessment": loop,
                "step_status_counts": {s: sum(1 for x in out["steps"] if x["status"] == s)
                                        for s in ("PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED")},
                "parent_child_policy": {
                    "parent_ch3_ledger_mutated": False,
                    "parent_ch4_result_replaced": False,
                    "parent_ch6_receipt_reused_for_child": False,
                    "child_requires_fresh_ch3_ch4_ch5_ch6": True,
                    "compaction_map_source": "CH7_SOURCE_DEFINED_A_TO_F_MAP",
                }})
    out["workflow_result_sha256"] = _sha({k: v for k, v in out.items() if k != "workflow_result_sha256"})
    return out
