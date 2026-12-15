#!/usr/bin/env python3
"""Forecast-first plane, independent of structural certification and Level Lock.

This adapter deliberately consumes only OHLC frames, one immutable cutoff and the
existing recursive MTF forecast engine. Chapter/SCG/NRVE/MQG permission is attached
as downstream context only; it can never suppress or rewrite a defensible forecast.

The adapter does not create a NEoWave wave label, infer a canonical degree, mutate
CSEA candidates, or authorize a trade/Level Lock. Target and ETA provenance remain
those emitted by RECURSIVE-MTF-MONOWAVE-FORECAST.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping
import hashlib
import importlib.util
import json
import math
import sys

ENGINE_VERSION = "NEOWAVE-FORECAST-FIRST-PLANE-1.0-CERTIFICATION-INDEPENDENT"
AUTHORITY = "PROVISIONAL_FORECAST_EVIDENCE_ONLY"
TIMEFRAME_ORDER = ("1M", "1W", "1D", "3H", "1H", "15M")
_HERE = Path(__file__).resolve().parent
_RECURSIVE_PATH = _HERE / "recursive_mtf_monowave_forecast.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _sha256_obj(value: Any) -> str:
    # Match recursive_mtf_monowave_forecast.forecast_payload_sha256 exactly.
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _valid_zone(value: Any) -> bool:
    if not isinstance(value, Mapping):
        return False
    low, high = _finite_number(value.get("low")), _finite_number(value.get("high"))
    return low is not None and high is not None and low <= high


def _branch_projection(branch: Any, *, timeframe: str, branch_name: str,
                       current_leg: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    if not isinstance(branch, Mapping):
        return None
    target = deepcopy(branch.get("target_zone")) if isinstance(branch.get("target_zone"), Mapping) else None
    point = deepcopy(branch.get("target_point")) if isinstance(branch.get("target_point"), Mapping) else None
    invalidation = deepcopy(branch.get("invalidation_zone")) if isinstance(branch.get("invalidation_zone"), Mapping) else None
    eta = deepcopy(branch.get("eta")) if isinstance(branch.get("eta"), Mapping) else None
    freshness = deepcopy(branch.get("global_cutoff_freshness")) if isinstance(branch.get("global_cutoff_freshness"), Mapping) else {}
    reachability = deepcopy(branch.get("forward_reachability_audit")) if isinstance(branch.get("forward_reachability_audit"), Mapping) else {}

    valid_target = _valid_zone(target)
    valid_point = _finite_number((point or {}).get("price")) is not None
    eta_start = (eta or {}).get("start")
    eta_mid = (eta or {}).get("midpoint")
    eta_end = (eta or {}).get("end")
    eta_available = bool(eta_start and eta_end)
    source_stale = bool(freshness.get("source_is_stale"))
    reachability_ok = bool(reachability.get("forecast_eligible"))
    base_eligible = str(branch.get("forecast_eligibility") or "").upper() == "ELIGIBLE_PROVISIONAL"

    if not valid_target or not valid_point:
        status = "BLOCKED_NO_VALID_TARGET_GEOMETRY"
        reason = "The recursive engine did not emit both a valid target zone and a numeric point target."
    elif source_stale:
        status = "AUDIT_ONLY_STALE_SOURCE"
        reason = "Target geometry is retained for audit; this timeframe source is stale against the immutable global cutoff."
    elif not reachability_ok:
        status = "AUDIT_ONLY_TARGET_NOT_FORWARD_REACHABLE"
        reason = str(reachability.get("reason") or "Target is not forward-reachable from the cutoff state.")
    elif not eta_available:
        status = "PROVISIONAL_TARGET_ETA_WITHHELD"
        reason = "A provisional target exists, but the ETA window is incomplete or unavailable."
    elif base_eligible:
        status = "PROVISIONAL_FORECAST_AVAILABLE"
        reason = "Target, point estimate, forward reachability and ETA are available; forecast remains non-certifying."
    else:
        status = "PROVISIONAL_FORECAST_AUDIT_ONLY"
        reason = str(branch.get("forecast_withheld_reason") or "The branch did not pass all current-use eligibility checks.")

    anchor = deepcopy(branch.get("forecast_anchor")) if isinstance(branch.get("forecast_anchor"), Mapping) else None
    derivation = deepcopy(branch.get("target_derivation_trace")) if isinstance(branch.get("target_derivation_trace"), Mapping) else {}
    point_method = (point or {}).get("method")
    target_model = branch.get("model") or (point or {}).get("source_model") or "UNSPECIFIED"
    current_leg = current_leg if isinstance(current_leg, Mapping) else {}
    pivot_confidence = _finite_number(branch.get("pivot_confidence"))
    if pivot_confidence is None:
        pivot_confidence = _finite_number(current_leg.get("pivot_confidence", current_leg.get("confidence")))
    return {
        "timeframe": timeframe,
        "branch_name": branch_name,
        "branch_role": branch.get("role"),
        "branch_semantics": branch.get("branch_semantics"),
        "direction": str(branch.get("direction") or "UNKNOWN").upper(),
        "status": status,
        "forecast_eligible": bool(status == "PROVISIONAL_FORECAST_AVAILABLE"),
        "reason": reason,
        "point_target": deepcopy(point),
        "target_zone": target,
        "invalidation_zone": invalidation,
        "eta_window": {
            "earliest": eta_start,
            "expected": eta_mid,
            "latest": eta_end,
            "calendar_status": (eta or {}).get("calendar_status"),
            "calendar_metadata": deepcopy((eta or {}).get("calendar_metadata")),
            "bars": deepcopy((eta or {}).get("bars")),
            "median_bars": (eta or {}).get("median_bars"),
            "available": eta_available,
        },
        "anchor": anchor,
        "forecast_degree_candidate": branch.get("forecast_degree"),
        "target_model": target_model,
        "target_method": point_method or derivation.get("selection") or "NOT_RECORDED",
        "target_derivation_trace": derivation,
        "sample_count": int(branch.get("sample_count") or 0),
        "calibration_status": branch.get("calibration_status") or (point or {}).get("calibration_status") or "NOT_RECORDED",
        "generic_fallback_used": bool(branch.get("generic_fallback_used")),
        "source_freshness": freshness,
        "forward_reachability": reachability,
        "invalidation_semantics": branch.get("invalidation_semantics"),
        "invalidation_policy": branch.get("invalidation_policy"),
        "confirmation_policy": {
            "status": "CANDIDATE_ONLY_CONFIRMATION_REQUIRED",
            "condition": "A completed timeframe bar must establish a new pivot in the projected direction after the current active extreme.",
            "authority": "GENERIC_PRICE_CONFIRMATION_POLICY_NOT_A_NEOWAVE_SOURCE_RULE",
        },
        "confidence_dimensions": {
            "pivot_confidence": {
                "value": _finite_number(branch.get("pivot_confidence")),
                "status": "SOURCE_PROVIDED" if _finite_number(branch.get("pivot_confidence")) is not None else "NOT_QUANTIFIED_BY_SDE_PAYLOAD",
            },
            "structural_confidence": {
                "value": None,
                "status": "CANDIDATE_ONLY_CANONICAL_WAVE_AND_NEELY_DEGREE_UNRESOLVED",
            },
            "outcome_calibration": {
                "value": None,
                "status": str(branch.get("calibration_status") or (point or {}).get("calibration_status") or "NOT_RECORDED"),
                "sample_count": int(branch.get("sample_count") or 0),
            },
        },
        "source_authority": AUTHORITY,
        "structural_mutation_allowed": False,
    }


def _project_timeframe(row: Any, *, timeframe: str) -> dict[str, Any]:
    if not isinstance(row, Mapping):
        row = {}
    current = deepcopy(row.get("current_leg")) if isinstance(row.get("current_leg"), Mapping) else None
    branch_map = row.get("branches") if isinstance(row.get("branches"), Mapping) else {}
    continuation = _branch_projection(branch_map.get("CONTINUATION"), timeframe=timeframe, branch_name="CURRENT_LEG_CONTINUATION", current_leg=current)
    next_mono = _branch_projection(branch_map.get("NEXT_MONOWAVE"), timeframe=timeframe, branch_name="NEXT_MONOWAVE", current_leg=current)
    primary = _branch_projection(row.get("primary"), timeframe=timeframe, branch_name="PRIMARY", current_leg=current)
    alternate = _branch_projection(row.get("alternate"), timeframe=timeframe, branch_name="ALTERNATE", current_leg=current)

    if current is None:
        status = "BLOCKED_NO_VALID_FORECAST_ANCHOR"
        reason = str(row.get("forecast_withheld_reason") or "No valid current monowave candidate with source-bounded pivot geometry.")
    elif next_mono is None or next_mono.get("status") == "BLOCKED_NO_VALID_TARGET_GEOMETRY":
        status = "BLOCKED_NO_VALID_NEXT_MONOWAVE_PROJECTION"
        reason = (next_mono or {}).get("reason") or "The next-monowave branch could not produce defensible target geometry."
    elif next_mono.get("status") == "AUDIT_ONLY_STALE_SOURCE":
        status = "AUDIT_ONLY_STALE_SOURCE"
        reason = next_mono.get("reason")
    elif next_mono.get("status") == "AUDIT_ONLY_TARGET_NOT_FORWARD_REACHABLE":
        status = "AUDIT_ONLY_TARGET_NOT_FORWARD_REACHABLE"
        reason = next_mono.get("reason")
    elif next_mono.get("status") == "PROVISIONAL_TARGET_ETA_WITHHELD":
        status = "PROVISIONAL_TARGET_ETA_WITHHELD"
        reason = next_mono.get("reason")
    elif next_mono.get("forecast_eligible"):
        status = "PROVISIONAL_NEXT_MONOWAVE_FORECAST_AVAILABLE"
        reason = "Next-monowave direction, point target, target zone, invalidation and ETA are emitted independently of certification."
    else:
        status = "PROVISIONAL_NEXT_MONOWAVE_AUDIT_ONLY"
        reason = next_mono.get("reason")

    return {
        "timeframe": timeframe,
        "timeframe_status": row.get("status", "MISSING_TIMEFRAME_RECORD"),
        "forecast_status": status,
        "forecast_reason": reason,
        "timeframe_as_of": row.get("timeframe_as_of"),
        "global_analysis_cutoff": row.get("global_analysis_cutoff"),
        "timeframe_source_mode": row.get("timeframe_source_mode"),
        "source_cutoff_status": row.get("source_cutoff_status"),
        "source_staleness_minutes_vs_global_cutoff": row.get("source_staleness_minutes_vs_global_cutoff"),
        "current_monowave": current,
        "current_leg_continuation": continuation,
        "next_monowave": next_mono,
        "primary": primary,
        "alternate": alternate,
        "branch_rank_basis": row.get("branch_rank_basis"),
        "chapter3_context": deepcopy(row.get("chapter3_identifier")) if isinstance(row.get("chapter3_identifier"), Mapping) else None,
        "candidate_geometry_audit": deepcopy(row.get("candidate_geometry_audit")) if isinstance(row.get("candidate_geometry_audit"), Mapping) else None,
        "forecast_sample_degrees": deepcopy(row.get("forecast_sample_degrees")) if isinstance(row.get("forecast_sample_degrees"), Mapping) else None,
        "structural_mutation_allowed": False,
    }


def build_forecast_first_plane(*, frames: Mapping[str, Any], analysis_cutoff: Any,
                               exchange: str = "NSE", recursive_payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build next-monowave projections without requiring certification permission.

    `recursive_payload` is a test/replay seam for an already hash-sealed base
    forecast. Production callers omit it and supply only OHLC + immutable cutoff.
    """
    if recursive_payload is None:
        recursive_mod = _load_module("neowave_recursive_forecast_first_source", _RECURSIVE_PATH)
        recursive_payload = recursive_mod.build_recursive_mtf_forecast(
            frames=frames, analysis_cutoff=analysis_cutoff, exchange=exchange)
    source = dict(recursive_payload) if isinstance(recursive_payload, Mapping) else {}
    source_cutoff = source.get("analysis_cutoff")
    source_hash = source.get("payload_sha256")
    source_stable = dict(source)
    source_stable.pop("payload_sha256", None)
    source_hash_computed = _sha256_obj(source_stable)
    source_hash_status = "NOT_PROVIDED" if not source_hash else ("PASS" if str(source_hash) == source_hash_computed else "FAIL")
    rows_by_tf = {str(x.get("timeframe")): x for x in (source.get("timeframes") or []) if isinstance(x, Mapping)}
    rows = [_project_timeframe(rows_by_tf.get(tf), timeframe=tf) for tf in TIMEFRAME_ORDER]
    eligible = sum(1 for x in rows if (x.get("next_monowave") or {}).get("forecast_eligible"))
    targets = sum(1 for x in rows if isinstance((x.get("next_monowave") or {}).get("point_target"), Mapping)
                  and (x.get("next_monowave") or {}).get("point_target", {}).get("price") is not None)
    blocked = sum(1 for x in rows if str(x.get("forecast_status", "")).startswith("BLOCKED"))
    missing_anchor = sum(1 for x in rows if not isinstance(x.get("current_monowave"), Mapping))
    blocked_next = sum(1 for x in rows if x.get("forecast_status") == "BLOCKED_NO_VALID_NEXT_MONOWAVE_PROJECTION")
    stale = sum(1 for x in rows if x.get("forecast_status") == "AUDIT_ONLY_STALE_SOURCE")
    if eligible:
        overall = "PROVISIONAL_FORECASTS_AVAILABLE"
    elif targets:
        overall = "AUDIT_ONLY_FORECASTS_AVAILABLE"
    else:
        overall = "BLOCKED_NO_VALID_FORECAST_ANCHORS"
    coverage = {
        "expected_timeframes": list(TIMEFRAME_ORDER),
        "timeframes_with_valid_current_anchors": sum(1 for x in rows if isinstance(x.get("current_monowave"), Mapping)),
        "timeframes_with_next_monowave_targets": targets,
        "timeframes_with_current_forward_eligible_next_monowave": eligible,
        "stale_timeframes_audit_only": stale,
        "timeframes_without_valid_anchors": missing_anchor,
        "timeframes_with_blocked_next_monowave_geometry": blocked_next,
        "timeframes_with_other_blocked_states": blocked - blocked_next - missing_anchor,
        "forecast_coverage_status": "COMPLETE_SIX_TIMEFRAME_FORWARD_COVERAGE" if eligible == len(TIMEFRAME_ORDER) else ("PARTIAL_FORWARD_COVERAGE" if eligible else "NO_FORWARD_ELIGIBLE_NEXT_MONOWAVE"),
    }
    body = {
        "engine": ENGINE_VERSION,
        "status": overall,
        "authority": AUTHORITY,
        "analysis_cutoff": source_cutoff or analysis_cutoff,
        "exchange": exchange,
        "source_forecast_engine": source.get("engine"),
        "source_forecast_payload_sha256": source_hash,
        "source_forecast_payload_integrity": {"status": source_hash_status, "computed_sha256": source_hash_computed,
            "provided_sha256": source_hash, "hash_method": "RECURSIVE_MTF_FORECAST_PAYLOAD_SHA256_SORTED_JSON_DEFAULT_STR"},
        "source_snapshot": deepcopy(source.get("source_snapshot")) if isinstance(source.get("source_snapshot"), Mapping) else {},
        "forecast_coverage": coverage,
        "timeframes": rows,
        "certification_independence": {
            "independent_of_ch3_ch12_pass": True,
            "independent_of_scg_nrve_mqg_permission": True,
            "required_certification_gates": [],
            "certification_effect": "NONE",
            "level_lock_effect": "NONE",
            "canonical_wave_identity_mutation_allowed": False,
        },
        "forecast_policy": {
            "next_monowave_is_explicit_mandatory_branch": True,
            "current_leg_continuation_is_preserved_as_competing_branch": True,
            "primary_alternate_roles_do_not_delete_named_branch_semantics": True,
            "target_point_zone_invalidation_eta_and_provenance_are_separate_fields": True,
            "rule_conditioned_target_requires_existing_source_matched_sample_threshold": True,
            "fallback_is_explicit_generic_atr_active_leg_size_planning_estimate": True,
            "fallback_is_not_a_neowave_source_rule_or_calibrated_probability": True,
            "stale_timeframe_is_audit_only_and_does_not_suppress_other_timeframes": True,
            "no_valid_anchor_policy": "BLOCK_ONLY_THE_AFFECTED_TIMEFRAME; NEVER_SUBSTITUTE_ANOTHER_TIMEFRAME",
            "confidence_semantics": "PIVOT_STRUCTURAL_AND_OUTCOME_CALIBRATION_ARE_SEPARATE; MISSING_NUMERIC_CONFIDENCE_REMAINS_NULL",
        },
        "structural_mutation_allowed": False,
        "certification_authority": "NONE",
        "final_lock_permitted": False,
    }
    body["forecast_plane_sha256"] = _sha256_obj(body)
    return body


def attach_certification_context(plane: Mapping[str, Any], certification_context: Mapping[str, Any] | None) -> dict[str, Any]:
    """Attach certification telemetry without changing forecast eligibility or values."""
    result = dict(plane)
    result.pop("forecast_plane_sha256", None)
    ctx = dict(certification_context or {})
    result["certification_context"] = {
        "status": ctx.get("status", "NOT_SUPPLIED"),
        "final_lock_permitted": ctx.get("final_lock_permitted") is True,
        "blockers": deepcopy(ctx.get("blockers") or []),
        "gating_applied_to_forecast": False,
        "forecast_values_rewritten": False,
        "structural_mutation_allowed": False,
    }
    result["forecast_plane_sha256"] = _sha256_obj(result)
    return result


def validate_forecast_first_plane(plane: Mapping[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    if not isinstance(plane, Mapping):
        return {"status": "FAIL", "issues": ["PLANE_NOT_OBJECT"]}
    if plane.get("authority") != AUTHORITY:
        issues.append("AUTHORITY_MISMATCH")
    source_integrity = plane.get("source_forecast_payload_integrity") if isinstance(plane.get("source_forecast_payload_integrity"), Mapping) else {}
    if source_integrity.get("status") == "FAIL":
        issues.append("SOURCE_FORECAST_PAYLOAD_HASH_MISMATCH")
    if plane.get("structural_mutation_allowed") is not False:
        issues.append("STRUCTURAL_MUTATION_NOT_FALSE")
    if plane.get("final_lock_permitted") is not False:
        issues.append("FORECAST_PLANE_MUST_NOT_AUTHORIZE_LEVEL_LOCK")
    if (plane.get("certification_independence") or {}).get("required_certification_gates") != []:
        issues.append("FORECAST_HAS_CERTIFICATION_PREREQUISITES")
    cert_context = plane.get("certification_context") if isinstance(plane.get("certification_context"), Mapping) else {}
    if cert_context and (cert_context.get("gating_applied_to_forecast") is not False or cert_context.get("forecast_values_rewritten") is not False):
        issues.append("CERTIFICATION_CONTEXT_MUTATED_OR_GATED_FORECAST")
    rows = plane.get("timeframes") if isinstance(plane.get("timeframes"), list) else []
    seen = [x.get("timeframe") for x in rows if isinstance(x, Mapping)]
    if seen != list(TIMEFRAME_ORDER):
        issues.append("TIMEFRAME_ORDER_OR_COVERAGE_MISMATCH")
    for row in rows:
        if not isinstance(row, Mapping):
            issues.append("TIMEFRAME_ROW_NOT_OBJECT")
            continue
        nxt = row.get("next_monowave")
        if isinstance(nxt, Mapping):
            if nxt.get("direction") not in {"UP", "DOWN", "UNKNOWN"}:
                issues.append(f"{row.get('timeframe')}:INVALID_NEXT_DIRECTION")
            if nxt.get("forecast_eligible") and not (_valid_zone(nxt.get("target_zone")) and _finite_number((nxt.get("point_target") or {}).get("price")) is not None):
                issues.append(f"{row.get('timeframe')}:ELIGIBLE_WITHOUT_TARGET_GEOMETRY")
            if nxt.get("forecast_eligible") and not (nxt.get("eta_window") or {}).get("available"):
                issues.append(f"{row.get('timeframe')}:ELIGIBLE_WITHOUT_ETA")
    claimed_hash = plane.get("forecast_plane_sha256")
    if claimed_hash:
        check = dict(plane); check.pop("forecast_plane_sha256", None)
        if _sha256_obj(check) != claimed_hash:
            issues.append("FORECAST_PLANE_HASH_MISMATCH")
    return {"status": "PASS" if not issues else "FAIL", "issues": issues,
            "timeframe_count": len(rows), "forecast_eligible_timeframes": (plane.get("forecast_coverage") or {}).get("timeframes_with_current_forward_eligible_next_monowave", 0),
            "forecast_plane_sha256": claimed_hash}
