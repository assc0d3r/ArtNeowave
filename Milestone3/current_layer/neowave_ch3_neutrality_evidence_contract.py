#!/usr/bin/env python3
"""Measured, source-bound Rule-of-Neutrality evidence contract.

This module never authenticates market providers or grants structural authority.
It replays CH2 and SDE identities, binds chart calibration to the exact source
point path, and records source-measured geometry. Caller assertions such as
``tested=True`` or ATR significance are not evidence inputs.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping
import hashlib
import importlib.util
import json
import math

SCHEMA = "CH3_NEUTRALITY_MEASURED_EVIDENCE_1_0"
SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
SOURCE_LOCATOR = "Mastering Elliott Wave, Chapter 3 Rule of Neutrality; physical PDF pp.77-82; chapter-relative pp.3-16..3-21; printed footer counters 65-70; Figures 3-14a through 3-16"
REQUIRED_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      default=str, allow_nan=False)


def sha256_obj(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _load_ch2_module():
    path = Path(__file__).resolve().with_name("neowave_ch2_price_series_contract.py")
    spec = importlib.util.spec_from_file_location("neowave_ch2_price_series_contract_neutrality", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("CH2_PRICE_SERIES_CONTRACT_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _candidate_identity(candidate: Mapping[str, Any]) -> str:
    payload = deepcopy(dict(candidate))
    payload.pop("candidate_identity_sha256", None)
    return sha256_obj(payload)


def _ledger_identity(ledger: Mapping[str, Any]) -> str:
    payload = deepcopy(dict(ledger))
    declared = payload.pop("ledger_sha256", None)
    return sha256_obj(payload)


def _authority_check(obj: Mapping[str, Any], name: str) -> None:
    if obj.get("provider_authenticated") is not False:
        raise ValueError(f"{name}_PROVIDER_AUTHORITY_NOT_PERMITTED")
    if obj.get("canonical_selection") is not None:
        raise ValueError(f"{name}_CANONICAL_SELECTION_NOT_PERMITTED")
    if obj.get("certification_authority") != "NONE":
        raise ValueError(f"{name}_CERTIFICATION_AUTHORITY_NOT_PERMITTED")
    if obj.get("final_lock_permitted") is not False:
        raise ValueError(f"{name}_FINAL_LOCK_NOT_PERMITTED")
    if obj.get("structural_mutation_allowed") is not False:
        raise ValueError(f"{name}_STRUCTURAL_MUTATION_NOT_PERMITTED")


def _verify_binding(ch2_bundle: Mapping[str, Any], sde_evidence: Mapping[str, Any],
                    timeframe: str, candidate_id: str):
    ch2 = _load_ch2_module()
    verification = ch2.verify_ch2_contract(ch2_bundle)
    if verification.get("status") != "PASS":
        raise ValueError("CH2_NEUTRALITY_REPLAY_FAILED:" + ";".join(verification.get("errors") or []))
    receipt = ch2_bundle["receipt"]
    _authority_check(receipt, "CH2")
    if sde_evidence.get("status") != "PASS":
        raise ValueError("SDE_NEUTRALITY_INPUT_NOT_PASS")
    if sde_evidence.get("price_input_contract") != "CH2_ONE_PRICE_PER_TIME_UNIT_1_0":
        raise ValueError("SDE_NEUTRALITY_NATIVE_ONE_PRICE_CONTRACT_REQUIRED")
    if sde_evidence.get("ch2_receipt_sha256") != receipt.get("receipt_sha256"):
        raise ValueError("SDE_NEUTRALITY_CH2_RECEIPT_MISMATCH")
    if sde_evidence.get("instrument_provenance_sha256") != receipt.get("instrument_provenance_sha256"):
        raise ValueError("SDE_NEUTRALITY_INSTRUMENT_PROVENANCE_MISMATCH")
    _authority_check(sde_evidence, "SDE")
    tf = str(timeframe).upper()
    if tf not in REQUIRED_TIMEFRAMES:
        raise ValueError("NEUTRALITY_TIMEFRAME_NOT_IN_CH2_SIX_TIMEFRAME_SET")
    ledger = (sde_evidence.get("timeframes") or {}).get(tf)
    if not isinstance(ledger, Mapping):
        raise ValueError("SDE_NEUTRALITY_TIMEFRAME_LEDGER_MISSING")
    if ledger.get("ledger_sha256") != _ledger_identity(ledger):
        raise ValueError("SDE_NEUTRALITY_SDE_LEDGER_HASH_MISMATCH")
    if ledger.get("ch2_receipt_sha256") != receipt.get("receipt_sha256"):
        raise ValueError("SDE_NEUTRALITY_LEDGER_CH2_RECEIPT_MISMATCH")
    if ledger.get("instrument_provenance_sha256") != receipt.get("instrument_provenance_sha256"):
        raise ValueError("SDE_NEUTRALITY_LEDGER_PROVENANCE_MISMATCH")
    series = (ch2_bundle.get("analytical_series") or {}).get(tf)
    if not isinstance(series, Mapping):
        raise ValueError("CH2_NEUTRALITY_SERIES_MISSING")
    if ledger.get("source_frame_sha256") != series.get("series_sha256"):
        raise ValueError("SDE_NEUTRALITY_SERIES_LEDGER_MISMATCH")
    # SDE candidate_id is only unique within a timeframe namespace. Resolve by
    # the compound key; name-only selection across six ledgers is prohibited.
    candidates = [c for c in (sde_evidence.get("candidates") or [])
                  if isinstance(c, Mapping) and c.get("candidate_id") == candidate_id
                  and str(c.get("timeframe") or "").upper() == tf]
    if len(candidates) != 1:
        raise ValueError("SDE_NEUTRALITY_CANDIDATE_COMPOUND_IDENTITY_NOT_UNIQUE")
    candidate = candidates[0]
    identity = _candidate_identity(candidate)
    if candidate.get("candidate_identity_sha256") != identity:
        raise ValueError("SDE_NEUTRALITY_CANDIDATE_IDENTITY_HASH_MISMATCH")
    if candidate.get("ch2_series_sha256") != series.get("series_sha256"):
        raise ValueError("SDE_NEUTRALITY_CANDIDATE_SERIES_MISMATCH")
    if candidate.get("ch2_receipt_sha256") != receipt.get("receipt_sha256"):
        raise ValueError("SDE_NEUTRALITY_CANDIDATE_RECEIPT_MISMATCH")
    if candidate.get("instrument_provenance_sha256") != receipt.get("instrument_provenance_sha256"):
        raise ValueError("SDE_NEUTRALITY_CANDIDATE_PROVENANCE_MISMATCH")
    return receipt, series, ledger, candidate, identity


def _validate_chart_calibration(calibration: Mapping[str, Any], *, timeframe: str,
                                candidate_id: str, candidate_identity_sha256: str,
                                series: Mapping[str, Any], points: list[Mapping[str, Any]],
                                start_index: int, end_index: int) -> dict[str, Any]:
    if not isinstance(calibration, Mapping):
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_REQUIRED")
    item = deepcopy(dict(calibration))
    declared_hash = item.pop("calibration_sha256", None)
    if declared_hash != sha256_obj(item):
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_HASH_MISMATCH")
    required = ("schema", "chart_id", "chart_artifact_sha256", "render_receipt_sha256",
                "timeframe", "time_unit", "candidate_id", "candidate_identity_sha256",
                "measurement_start_index", "measurement_end_index", "series_sha256", "point_sha256_by_index", "price_scale_px_per_unit",
                "time_scale_px_per_time_unit")
    missing = [k for k in required if k not in item]
    if missing:
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_FIELDS_MISSING:" + ",".join(missing))
    if item.get("schema") != "CH3_NEUTRALITY_CHART_CALIBRATION_1_0":
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_SCHEMA_INVALID")
    if str(item.get("timeframe")).upper() != timeframe or item.get("time_unit") != timeframe:
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_TIMEFRAME_MISMATCH")
    if item.get("candidate_id") != candidate_id or item.get("candidate_identity_sha256") != candidate_identity_sha256:
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_CANDIDATE_MISMATCH")
    if item.get("measurement_start_index") != start_index or item.get("measurement_end_index") != end_index:
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_WINDOW_MISMATCH")
    if item.get("series_sha256") != series.get("series_sha256"):
        raise ValueError("NEUTRALITY_CHART_CALIBRATION_SERIES_MISMATCH")
    for field in ("chart_artifact_sha256", "render_receipt_sha256"):
        val = item.get(field)
        if not isinstance(val, str) or len(val) != 64 or any(c not in "0123456789abcdef" for c in val):
            raise ValueError(f"NEUTRALITY_{field.upper()}_INVALID")
    for field in ("price_scale_px_per_unit", "time_scale_px_per_time_unit"):
        try:
            val = float(item[field])
        except Exception as exc:
            raise ValueError(f"NEUTRALITY_{field.upper()}_INVALID") from exc
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"NEUTRALITY_{field.upper()}_INVALID")
        item[field] = val
    declared_points = item.get("point_sha256_by_index")
    if not isinstance(declared_points, Mapping):
        raise ValueError("NEUTRALITY_CHART_POINT_HASH_MAP_REQUIRED")
    expected = {str(i): points[i].get("point_sha256") for i in range(len(points))}
    # The map is restricted to the candidate path later, but each declared entry
    # must be an actual CH2 point hash, not a caller-generated label.
    if not declared_points or any(k not in expected or v != expected[k] for k, v in declared_points.items()):
        raise ValueError("NEUTRALITY_CHART_POINT_HASH_MAP_MISMATCH")
    return {**item, "calibration_sha256": declared_hash}


def build_measured_neutrality_geometry_receipt(
    ch2_bundle: Mapping[str, Any], sde_evidence: Mapping[str, Any], *,
    timeframe: str, candidate_id: str, chart_calibration: Mapping[str, Any],
    start_index: int | None = None, end_index: int | None = None,
) -> dict[str, Any]:
    """Replay CH2+SDE and measure the exact candidate path against calibrated chart geometry."""
    tf = str(timeframe).upper()
    receipt, series, ledger, candidate, identity = _verify_binding(ch2_bundle, sde_evidence, tf, candidate_id)
    points = list(series.get("points") or [])
    candidate_start = (candidate.get("start_endpoint") or {}).get("index")
    candidate_end = (candidate.get("end_endpoint") or {}).get("index")
    if not isinstance(candidate_start, int) or isinstance(candidate_start, bool) or not isinstance(candidate_end, int) or isinstance(candidate_end, bool):
        raise ValueError("NEUTRALITY_CANDIDATE_ENDPOINT_INDICES_INVALID")
    start = candidate_start if start_index is None else start_index
    end = candidate_end if end_index is None else end_index
    if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool):
        raise ValueError("NEUTRALITY_MEASUREMENT_WINDOW_INDICES_INVALID")
    if start < candidate_start or end > candidate_end or start < 0 or end <= start or end >= len(points):
        raise ValueError("NEUTRALITY_MEASUREMENT_WINDOW_OUTSIDE_CANDIDATE")
    expected_series = series.get("series_sha256")
    for endpoint_name in ("start_endpoint", "end_endpoint"):
        endpoint = candidate.get(endpoint_name) or {}
        binding = endpoint.get("ch2_source_binding")
        idx = endpoint.get("index")
        if not isinstance(binding, Mapping) or not isinstance(idx, int) or idx < 0 or idx >= len(points):
            raise ValueError(f"NEUTRALITY_CANDIDATE_{endpoint_name.upper()}_CH2_BINDING_MISSING")
        point = points[idx]
        if (binding.get("point_sha256") != point.get("point_sha256") or
            binding.get("series_sha256") != expected_series or
            binding.get("instrument_provenance_sha256") != receipt.get("instrument_provenance_sha256") or
            binding.get("source_contributors") != point.get("source_contributors")):
            raise ValueError(f"NEUTRALITY_CANDIDATE_{endpoint_name.upper()}_CH2_BINDING_MISMATCH")
    calibration = _validate_chart_calibration(chart_calibration, timeframe=tf,
        candidate_id=candidate_id, candidate_identity_sha256=identity, series=series, points=points,
        start_index=start, end_index=end)
    path_hashes = calibration["point_sha256_by_index"]
    path = []
    for idx in range(start, end + 1):
        point = points[idx]
        if path_hashes.get(str(idx)) != point.get("point_sha256"):
            raise ValueError(f"NEUTRALITY_CHART_CALIBRATION_MISSING_PATH_POINT:{idx}")
        path.append(point)
    origin = float(path[0]["price"])
    terminal = float(path[-1]["price"])
    delta = terminal - origin
    if delta == 0:
        status = "UNKNOWN"
        reason = "ZERO_NET_DIRECTION_FOR_SOURCE_QUADRANT"
        direction = "FLAT"
        measured = []
    else:
        direction = "UP" if delta > 0 else "DOWN"
        px = calibration["price_scale_px_per_unit"]
        tx = calibration["time_scale_px_per_time_unit"]
        measured = []
        for idx in range(1, len(path)):
            price = float(path[idx]["price"])
            signed = (price - origin) if direction == "UP" else (origin - price)
            horizontal = float(idx) * tx
            if signed < 0:
                relation = "OUTSIDE_DIRECTIONAL_QUADRANT"
                angle = None
            else:
                angle_from_time = math.degrees(math.atan2(signed * px, horizontal))
                source_angle = angle_from_time if direction == "UP" else 90.0 - angle_from_time
                eligible = source_angle < 45.0 if direction == "UP" else source_angle > 45.0
                relation = "CONSIDER" if eligible else "DO_NOT_CONSIDER"
                angle = source_angle
            measured.append({
                "point_index": start + idx,
                "point_sha256": path[idx].get("point_sha256"),
                "source_contributors": deepcopy(path[idx].get("source_contributors") or []),
                "timestamp": path[idx].get("timestamp"), "price": price,
                "horizontal_displacement_px": horizontal,
                "source_angle_degrees": angle,
                "source_reference_axis": "TIME_AXIS" if direction == "UP" else "PRICE_AXIS",
                "relation": relation,
            })
        relations = {x["relation"] for x in measured}
        status = "CONSIDER_NEUTRALITY" if relations == {"CONSIDER"} else (
            "DO_NOT_CONSIDER_NEUTRALITY" if relations == {"DO_NOT_CONSIDER"} else "UNKNOWN")
        reason = ("ALL_POINTS_STRICTLY_SATISFY_SOURCE_DIRECTIONAL_45_DEGREE_TEST" if status == "CONSIDER_NEUTRALITY" else
                  "ALL_POINTS_FAIL_SOURCE_DIRECTIONAL_45_DEGREE_TEST" if status == "DO_NOT_CONSIDER_NEUTRALITY" else
                  "MIXED_OR_OUT_OF_QUADRANT_PATH_REMAINS_UNKNOWN")
    result = {
        "schema": SCHEMA, "evidence_kind": "MEASURED_RULE_OF_NEUTRALITY_CHART_GEOMETRY",
        "status": status, "reason": reason, "source_locator": SOURCE_LOCATOR,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "measurement_method": "REPLAYED_CH2_POINT_PATH_WITH_EXPLICIT_CHART_CALIBRATION",
        "timeframe": tf, "candidate_id": candidate_id, "candidate_identity_sha256": identity,
        "start_index": start, "end_index": end, "direction": direction,
        "origin_price": origin, "terminal_price": terminal,
        "price_scale_px_per_unit": calibration.get("price_scale_px_per_unit"),
        "time_scale_px_per_time_unit": calibration.get("time_scale_px_per_time_unit"),
        "chart_id": calibration.get("chart_id"),
        "chart_artifact_sha256": calibration.get("chart_artifact_sha256"),
        "render_receipt_sha256": calibration.get("render_receipt_sha256"),
        "chart_calibration_sha256": calibration.get("calibration_sha256"),
        "ch2_receipt_sha256": receipt.get("receipt_sha256"),
        "ch2_series_sha256": series.get("series_sha256"),
        "ch2_raw_dataset_sha256": series.get("raw_dataset_sha256"),
        "instrument_provenance_sha256": receipt.get("instrument_provenance_sha256"),
        "sde_ledger_sha256": ledger.get("ledger_sha256"),
        "measured_points": measured,
        "provider_authenticated": False, "canonical_selection": None,
        "certification_authority": "NONE", "final_lock_permitted": False,
        "structural_mutation_allowed": False,
    }
    result["measurement_sha256"] = sha256_obj(result)
    return result


def verify_measured_neutrality_geometry_receipt(
    receipt: Mapping[str, Any], ch2_bundle: Mapping[str, Any], sde_evidence: Mapping[str, Any],
    *, chart_calibration: Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(receipt, Mapping):
        return {"status": "BLOCKED", "errors": ["NEUTRALITY_MEASURED_RECEIPT_REQUIRED"]}
    try:
        rebuilt = build_measured_neutrality_geometry_receipt(
            ch2_bundle, sde_evidence, timeframe=str(receipt.get("timeframe") or ""),
            candidate_id=str(receipt.get("candidate_id") or ""), chart_calibration=chart_calibration,
            start_index=receipt.get("start_index"), end_index=receipt.get("end_index"))
        if dict(receipt) != rebuilt:
            raise ValueError("NEUTRALITY_MEASURED_RECEIPT_REPLAY_MISMATCH")
        return {"status": "PASS_MEASURED_CONTENT_BOUND_ONLY", "measurement_sha256": rebuilt["measurement_sha256"],
                "provider_authenticated": False, "canonical_selection": None,
                "certification_authority": "NONE", "final_lock_permitted": False,
                "structural_mutation_allowed": False}
    except Exception as exc:
        return {"status": "BLOCKED", "errors": [f"{type(exc).__name__}:{exc}"],
                "provider_authenticated": False, "canonical_selection": None,
                "certification_authority": "NONE", "final_lock_permitted": False,
                "structural_mutation_allowed": False}


def _load_source_module(root: Path, relative_path: str, module_name: str):
    path = root / relative_path
    if not path.is_file():
        raise FileNotFoundError(f"SOURCE_ENGINE_FILE_MISSING:{relative_path}")
    import sys
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"SOURCE_ENGINE_IMPORT_FAILED:{relative_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module, path


def _source_rule_row(result: Mapping[str, Any], rule_id: str) -> Mapping[str, Any] | None:
    rows = result.get("rows") if isinstance(result.get("rows"), list) else result.get("rules")
    matches = [x for x in (rows or []) if isinstance(x, Mapping) and x.get("rule_id") == rule_id]
    return matches[0] if len(matches) == 1 else None


def _measure_aspect2_branch(branch: Mapping[str, Any], expected_binding: Mapping[str, Any], root: Path) -> dict[str, Any]:
    """Replay the actual CH8/CH5/CH7/CH12 source engines for one branch.

    A branch is only accepted when the complete CH8 full-stack identity bridge is
    CONTENT_BOUND. No caller boolean or pre-built pass receipt is an input.
    """
    required = ("candidate", "upstream_candidate", "ch6_receipt", "ch7_input_record",
                "ch7_candidate_result", "analysis_cutoff", "ch5_candidate",
                "ch12_candidate", "ch12_evidence_input")
    missing = [k for k in required if k not in branch]
    if missing:
        return {"status": "UNKNOWN", "missing": missing, "reason": "ASPECT2_SOURCE_BRANCH_INPUTS_MISSING"}
    candidate = branch.get("candidate")
    upstream = branch.get("upstream_candidate")
    ch7_input = branch.get("ch7_input_record")
    ch7_result = branch.get("ch7_candidate_result")
    ch5_candidate = branch.get("ch5_candidate")
    ch12_candidate = branch.get("ch12_candidate")
    if not all(isinstance(x, Mapping) for x in (candidate, upstream, ch7_input, ch7_result, ch5_candidate, ch12_candidate)):
        return {"status": "BLOCKED", "reason": "ASPECT2_SOURCE_BRANCH_RECORD_TYPE_INVALID"}
    if branch.get("candidate_binding") != dict(expected_binding):
        return {"status": "BLOCKED", "reason": "ASPECT2_SOURCE_BRANCH_CH2_SDE_BINDING_MISMATCH"}
    if candidate.get("candidate_id") != expected_binding.get("candidate_id"):
        return {"status": "BLOCKED", "reason": "ASPECT2_CH8_CANDIDATE_ID_MISMATCH"}
    if upstream.get("candidate_id") != candidate.get("candidate_id") or ch5_candidate.get("candidate_id") != candidate.get("candidate_id"):
        return {"status": "BLOCKED", "reason": "ASPECT2_CH3_CH5_CANDIDATE_ID_MISMATCH"}
    if str(candidate.get("timeframe") or "").upper() != str(expected_binding.get("timeframe") or "").upper():
        return {"status": "BLOCKED", "reason": "ASPECT2_TIMEFRAME_MISMATCH"}

    # Rebuild the Chapter 8 binding from the actual CH6 receipt, CH7 record and
    # source-bound OHLC/pivot tree. The helper checks exact composite identity,
    # receipt hashes, proof-tree identity and every OHLC/pivot correspondence.
    fullstack, _ = _load_source_module(root, "NEOWAVE_V4_14_FULLSTACK_RUNTIME.py",
                                      f"neowave_v414_aspect2_{sha256_obj(expected_binding)[:12]}")
    binding = fullstack._chapter8_exact_evidence_binding(
        candidate, upstream, branch.get("ch6_receipt"), ch7_input, ch7_result,
        branch.get("analysis_cutoff"))
    if binding.get("status") != "CONTENT_BOUND":
        return {"status": "UNKNOWN" if binding.get("status") == "UNTESTABLE" else "BLOCKED",
                "reason": "CH8_UPSTREAM_EVIDENCE_NOT_CONTENT_BOUND",
                "binding": binding}
    identity_key, identity_errors = fullstack._chapter7_identity_tuple(upstream)
    if identity_key is None:
        return {"status": "BLOCKED", "reason": "CH3_CH4_CH5_IMMUTABLE_IDENTITY_INVALID",
                "identity_errors": identity_errors}

    ch8_module, ch8_path = _load_source_module(
        root, "current_layer/neowave_ch8_source_rules.py",
        f"neowave_ch8_source_rules_aspect2_{sha256_obj(expected_binding)[:12]}")
    ch8_result = ch8_module.evaluate(candidate)
    if ch8_result.get("diagnostic_status") == "FAILED_VALIDATION":
        return {"status": "BLOCKED", "reason": "CH8_SOURCE_TREE_FAILED_VALIDATION",
                "ch8_result_sha256": sha256_obj(ch8_result)}
    alternation_row = _source_rule_row(ch8_result, "CH8-ALT-INTRICACY")
    if not isinstance(alternation_row, Mapping):
        alternation = {"status": "UNKNOWN", "reason": "CH8_INTRICACY_RULE_ROW_NOT_UNIQUE"}
    else:
        status = alternation_row.get("status")
        ev = alternation_row.get("evidence") if isinstance(alternation_row.get("evidence"), Mapping) else {}
        if status not in ("PREFERENCE_OBSERVED", "PREFERENCE_NOT_OBSERVED") or not isinstance(ev.get("subdivision_counts"), list):
            alternation = {"status": "UNKNOWN", "engine_status": status, "evidence": dict(ev)}
        else:
            alternation = {"status": "MEASURED", "preference_observed": status == "PREFERENCE_OBSERVED",
                           "subdivision_counts": list(ev["subdivision_counts"]),
                           "intricacy_measure": ev.get("intricacy_measure"), "evidence": dict(ev)}

    # CH5 Central Considerations is replayed against the exact CH4 raw candidate
    # whose digest is sealed into the CH3-CH4-CH5 immutable identity.
    ch4_identity = upstream.get("ch3_ch4_ch5_candidate_identity", {}).get("ch4", {})
    ch5_source_hash = ch4_identity.get("source_candidate_sha256") if isinstance(ch4_identity, Mapping) else None
    if not isinstance(ch5_source_hash, str) or sha256_obj(ch5_candidate) != ch5_source_hash:
        return {"status": "BLOCKED", "reason": "CH5_INPUT_NOT_EXACT_CH4_SOURCE_CANDIDATE"}
    ch5_module, ch5_path = _load_source_module(root, "NEOWAVE_CH5_CENTRAL_CONSIDERATIONS_ENGINE_V1.py",
                                              f"neowave_ch5_aspect2_{sha256_obj(expected_binding)[:12]}")
    ch5_result = ch5_module.evaluate_candidate(ch5_candidate)
    if ch5_result.get("candidate_id") != candidate.get("candidate_id"):
        return {"status": "BLOCKED", "reason": "CH5_REPLAY_CANDIDATE_ID_MISMATCH"}
    ch5_measurement = {"status": ch5_result.get("status"),
                       "hard_blockers": list(ch5_result.get("hard_blockers") or []),
                       "pending_rules": list(ch5_result.get("pending_rules") or []),
                       "audit_sha256": ch5_result.get("audit_sha256")}

    # CH7 complexity is recalculated from its verified recursive tree. The source
    # supplies measured levels but not a deterministic direction/tolerance for
    # an "improvement" judgement, so this condition remains UNKNOWN by design.
    proof = ch7_input.get("verified_structure_tree")
    if proof is None and isinstance(ch7_input.get("pattern"), Mapping):
        proof = ch7_input["pattern"].get("verified_structure_tree")
    if not isinstance(proof, Mapping):
        complexity = {"status": "UNKNOWN", "reason": "CH7_VERIFIED_STRUCTURE_TREE_MISSING"}
    else:
        ch7_module, ch7_path = _load_source_module(root, "NEOWAVE_CH7_CONCLUSIONS_ENGINE_V1.py",
                                                  f"neowave_ch7_aspect2_{sha256_obj(expected_binding)[:12]}")
        ch7_identity = {"candidate_id": candidate.get("candidate_id"),
                        "identity_sha256": identity_key[1], "valid": True}
        ch6_binding = {"valid": True, "ch6_candidate_status": "PASS"}
        complexity_output = ch7_module.derive_recursive_complexity(
            {"verified_structure_tree": proof}, {"verified_structure_tree": proof},
            ch7_identity, ch6_binding)
        complexity = {"status": complexity_output.get("status"),
                      "complexity_level": complexity_output.get("complexity_level"),
                      "complexity_category": complexity_output.get("complexity_category"),
                      "proof_tree_sha256": complexity_output.get("proof_tree_sha256"),
                      "improvement_status": "UNKNOWN_SOURCE_DOES_NOT_DEFINE_DETERMINISTIC_DIRECTION",
                      "reason": "SOURCE_SPECIFIES_RELATIVE_LEVELS_BUT_NO_NUMERIC_IMPROVEMENT_PREDICATE"}

    # CH12 accepts only its signed/recomputable CH9 evidence input. Caller data
    # points, scale flags and missing-wave result assertions are ignored by CH12.
    ch12_identity = ch12_candidate.get("ch3_ch4_ch5_candidate_identity_sha256")
    if (ch12_candidate.get("candidate_id") != candidate.get("candidate_id") or
            ch12_identity != identity_key[1]):
        return {"status": "BLOCKED", "reason": "CH12_CANDIDATE_COMPOSITE_IDENTITY_MISMATCH"}
    ch12_module, ch12_path = _load_source_module(root, "NEOWAVE_CH12_SOURCE_TIGHTENING_ENGINE_V2.py",
                                                f"neowave_ch12_aspect2_{sha256_obj(expected_binding)[:12]}")
    ch12_result = ch12_module.missing_waves(ch12_candidate, evidence_input=branch.get("ch12_evidence_input"))
    if ch12_result.get("evidence_contract_status") != "EVIDENCE_VERIFIED" or not isinstance(ch12_result.get("possibility_open"), bool):
        missing_waves = {"status": "UNKNOWN", "evidence_contract_status": ch12_result.get("evidence_contract_status"),
                         "possibility_open": ch12_result.get("possibility_open"),
                         "result_sha256": sha256_obj(ch12_result)}
    else:
        missing_waves = {"status": "MEASURED", "possibility_open": ch12_result.get("possibility_open"),
                         "missing_wave_hypothesis_eliminated": ch12_result.get("missing_wave_hypothesis_eliminated"),
                         "evidence_contract_sha256": ch12_result.get("evidence_contract_sha256"),
                         "result_sha256": sha256_obj(ch12_result)}

    source_files = {"ch8": hashlib.sha256(ch8_path.read_bytes()).hexdigest(),
                    "ch5": hashlib.sha256(ch5_path.read_bytes()).hexdigest(),
                    "ch12": hashlib.sha256(ch12_path.read_bytes()).hexdigest()}
    if "ch7_path" in locals():
        source_files["ch7"] = hashlib.sha256(ch7_path.read_bytes()).hexdigest()
    return {"status": "MEASURED_SOURCE_ENGINES_REPLAYED",
            "branch_candidate_id": candidate.get("candidate_id"),
            "branch_identity_sha256": identity_key[1],
            "ch8_binding": binding, "ch8_result_sha256": sha256_obj(ch8_result),
            "intricacy_alternation": alternation, "ch5_standard_pattern": ch5_measurement,
            "ch7_complexity": complexity, "ch12_missing_waves": missing_waves,
            "source_file_sha256": source_files,
            "input_sha256": sha256_obj({k: branch[k] for k in required}),
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False}


def measure_aspect2_source_context(engine_inputs: Any, expected_binding: Mapping[str, Any]) -> dict[str, Any]:
    """Independently replay baseline and Aspect-2 source engines; never trust flags.

    Required branch source inputs are the exact CH8 full-stack candidate/upstream
    envelope, CH6 receipt, CH7 input/result, CH4 raw candidate, and signed CH12
    missing-wave evidence. Each engine is executed locally and its outputs are
    content-hashed. The caller cannot supply a `tested` Boolean or completed
    source-engine receipt in place of these inputs.
    """
    if not isinstance(engine_inputs, Mapping) or set(engine_inputs) != {"baseline", "aspect2"}:
        return {"status": "UNKNOWN", "reason": "BASELINE_AND_ASPECT2_SOURCE_ENGINE_INPUTS_REQUIRED",
                "selected_transform": None, "certifying": False}
    required_binding = ("candidate_id", "candidate_identity_sha256", "timeframe", "ch2_receipt_sha256",
                        "series_sha256", "instrument_provenance_sha256", "sde_ledger_sha256")
    missing = [k for k in required_binding if not expected_binding.get(k)]
    if missing:
        return {"status": "UNKNOWN", "reason": "VERIFIED_NEUTRALITY_CANDIDATE_BINDING_FIELDS_MISSING:" + ",".join(missing),
                "selected_transform": None, "certifying": False}
    root = Path(__file__).resolve().parents[1]
    results = {}
    for branch_name in ("baseline", "aspect2"):
        branch = engine_inputs.get(branch_name)
        if not isinstance(branch, Mapping):
            return {"status": "UNKNOWN", "reason": f"{branch_name.upper()}_SOURCE_ENGINE_BRANCH_MISSING",
                    "selected_transform": None, "certifying": False}
        try:
            results[branch_name] = _measure_aspect2_branch(branch, expected_binding, root)
        except Exception as exc:
            return {"status": "BLOCKED", "reason": f"{branch_name.upper()}_SOURCE_ENGINE_REPLAY_ERROR:{type(exc).__name__}:{exc}",
                    "selected_transform": None, "certifying": False}
        if results[branch_name].get("status") != "MEASURED_SOURCE_ENGINES_REPLAYED":
            return {"status": results[branch_name].get("status", "UNKNOWN"),
                    "reason": results[branch_name].get("reason", "SOURCE_ENGINE_EVIDENCE_NOT_MEASURED"),
                    "branch": branch_name, "branch_result": results[branch_name],
                    "selected_transform": None, "certifying": False}

    before = results["baseline"]
    after = results["aspect2"]
    a0 = before["intricacy_alternation"]
    a1 = after["intricacy_alternation"]
    if a0.get("status") == "MEASURED" and a1.get("status") == "MEASURED":
        intricacy_improved = (a1.get("preference_observed") is True and a0.get("preference_observed") is False)
        intricacy = {"status": "MEASURED", "improved": intricacy_improved,
                     "baseline_subdivision_counts": a0.get("subdivision_counts"),
                     "aspect2_subdivision_counts": a1.get("subdivision_counts"),
                     "source_rule": "CH8-ALT-INTRICACY"}
    else:
        intricacy = {"status": "UNKNOWN", "reason": "CH8_INTRICACY_PAIR_NOT_MEASURABLE_IN_BOTH_BRANCHES"}

    b0 = before["ch5_standard_pattern"]
    b1 = after["ch5_standard_pattern"]
    if b0.get("status") == "PASS" and b1.get("status") == "PASS":
        standard_problem = {"status": "MEASURED", "creates_problem": False,
                            "baseline_hard_blockers": [], "aspect2_hard_blockers": b1.get("hard_blockers", [])}
    elif b0.get("status") == "PASS" and b1.get("status") == "BLOCKED" and b1.get("hard_blockers"):
        standard_problem = {"status": "MEASURED", "creates_problem": True,
                            "baseline_hard_blockers": [], "aspect2_hard_blockers": b1.get("hard_blockers", [])}
    else:
        standard_problem = {"status": "UNKNOWN", "reason": "CH5_BASELINE_OR_ASPECT2_STANDARD_PATTERN_STATUS_NOT_COMPARABLE",
                            "baseline_status": b0.get("status"), "aspect2_status": b1.get("status")}

    m0 = before["ch12_missing_waves"]
    m1 = after["ch12_missing_waves"]
    if m0.get("status") == "MEASURED" and m1.get("status") == "MEASURED":
        missing_wave_eliminated = (m0.get("possibility_open") is True and m1.get("possibility_open") is False)
        missing_waves = {"status": "MEASURED", "eliminated": missing_wave_eliminated,
                         "baseline_possibility_open": m0.get("possibility_open"),
                         "aspect2_possibility_open": m1.get("possibility_open")}
    else:
        missing_waves = {"status": "UNKNOWN", "reason": "SIGNED_CH12_MISSING_WAVE_EVIDENCE_NOT_VERIFIED_IN_BOTH_BRANCHES",
                         "baseline_status": m0.get("status"), "aspect2_status": m1.get("status")}

    c0 = before["ch7_complexity"]
    c1 = after["ch7_complexity"]
    complexity = {"status": "UNKNOWN", "reason": "SOURCE_DOES_NOT_DEFINE_DETERMINISTIC_COMPLEXITY_IMPROVEMENT_DIRECTION",
                  "baseline_status": c0.get("status"), "baseline_level": c0.get("complexity_level"),
                  "aspect2_status": c1.get("status"), "aspect2_level": c1.get("complexity_level"),
                  "measured_level_delta": (c1.get("complexity_level") - c0.get("complexity_level")
                                            if isinstance(c0.get("complexity_level"), int) and isinstance(c1.get("complexity_level"), int) else None)}

    if standard_problem.get("status") == "MEASURED" and standard_problem.get("creates_problem") is True:
        status, reason = "DO_NOT_APPLY_ASPECT2", "MEASURED_CH5_STANDARD_PATTERN_PROBLEM"
    elif all(x.get("status") == "MEASURED" for x in (intricacy, complexity, missing_waves, standard_problem)):
        benefits = [intricacy.get("improved"), complexity.get("improved"), missing_waves.get("eliminated")]
        if any(x is True for x in benefits):
            status, reason = "CONTEXT_SUPPORTS_ASPECT2_CANDIDATE", "SOURCE_ENGINE_MEASURED_BENEFIT_WITHOUT_PATTERN_PROBLEM"
        else:
            status, reason = "UNRESOLVED_NO_POSITIVE_SOURCE_ENGINE_BENEFIT", "MEASURED_SOURCE_ENGINES_REPORT_NO_BENEFIT"
    else:
        status, reason = "UNKNOWN", "ONE_OR_MORE_SOURCE_SPECIFIC_ASPECT2_CRITERIA_REMAIN_UNMEASURABLE"
    out = {"status": status, "reason": reason,
           "measured_context": {"alternation_of_intricacy": intricacy,
                                "relative_complexity_levels": complexity,
                                "missing_waves": missing_waves,
                                "standard_pattern_problems": standard_problem},
           "branch_execution_sha256": {k: sha256_obj(v) for k, v in results.items()},
           "source_engine_results": results,
           "source_locator": "Chapter 3 Rule of Neutrality Aspect 2; Chapter 8 alternation 8-19..8-20; CH5 pattern construction; CH7 recursive complexity; CH12 Missing Waves",
           "source_pdf_sha256": SOURCE_PDF_SHA256,
           "selected_transform": None, "certifying": False,
           "provider_authenticated": False, "canonical_selection": None,
           "certification_authority": "NONE", "final_lock_permitted": False,
           "structural_mutation_allowed": False}
    out["measurement_sha256"] = sha256_obj(out)
    return out


def verify_receipt_integrity(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Integrity-only check for renderers without CH2/SDE data; never authenticity."""
    if not isinstance(receipt, Mapping) or receipt.get("schema") != SCHEMA:
        return {"status": "BLOCKED", "errors": ["NEUTRALITY_MEASURED_RECEIPT_SCHEMA_REQUIRED"]}
    body = deepcopy(dict(receipt)); declared = body.pop("measurement_sha256", None)
    if declared != sha256_obj(body):
        return {"status": "BLOCKED", "errors": ["NEUTRALITY_MEASUREMENT_HASH_MISMATCH"]}
    required = ("candidate_id", "candidate_identity_sha256", "timeframe", "ch2_receipt_sha256",
                "ch2_series_sha256", "instrument_provenance_sha256", "sde_ledger_sha256",
                "chart_artifact_sha256", "render_receipt_sha256", "measured_points")
    missing = [k for k in required if receipt.get(k) in (None, "", [])]
    if missing:
        return {"status": "BLOCKED", "errors": ["NEUTRALITY_MEASURED_RECEIPT_BINDINGS_MISSING:" + ",".join(missing)]}
    if receipt.get("provider_authenticated") is not False or receipt.get("canonical_selection") is not None or receipt.get("certification_authority") != "NONE" or receipt.get("final_lock_permitted") is not False or receipt.get("structural_mutation_allowed") is not False:
        return {"status": "BLOCKED", "errors": ["NEUTRALITY_RECEIPT_AUTHORITY_BOUNDARY_VIOLATION"]}
    return {"status": "PASS_CONTENT_INTEGRITY_ONLY", "measurement_sha256": declared,
            "provider_authenticated": False, "canonical_selection": None, "certification_authority": "NONE",
            "final_lock_permitted": False, "structural_mutation_allowed": False}
