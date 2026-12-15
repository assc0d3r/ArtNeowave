"""CH7 source-map-driven compaction with immutable CH3 rerun and controlled CH4 re-entry.

This module creates a derived working ledger. It never mutates the parent CH3
ledger or parent CH4/CH5/CH6 evidence. The child branch must receive fresh CH3,
CH4, CH5 and CH6 evidence before any later certification workflow.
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

ENGINE = "CH7-POST-COMPACTION-REASSESSMENT-1.0-ACTUAL-CH3-RERUN-CONTROLLED-CH4-REENTRY"
SCHEMA = "NEOWAVE_CH7_POST_COMPACTION_REASSESSMENT_V1"
HERE = Path(__file__).resolve().parents[1]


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
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _load(name: str, path: Path):
    if not path.is_file():
        raise FileNotFoundError(str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _base(status: str, *, parent_index=None, parent_candidate_id=None):
    return {
        "schema": SCHEMA, "engine": ENGINE, "status": status,
        "parent_input_index": parent_index, "parent_candidate_id": parent_candidate_id,
        "stages": [], "hard_blockers": [], "holds": [], "rejected_branches": [],
        "compaction_receipt": None, "derived_wave": None, "derived_ch3": None,
        "ch4_reentry": None, "child_identities": [],
        "parent_ledger_mutated": False, "parent_ch4_result_replaced": False,
        "parent_ch6_receipt_reused": False, "fresh_ch5_replay_required": True,
        "fresh_ch6_receipt_required": True,
        "parent_ch3_identity_disposition": "PARENT_ONLY_NOT_CHILD_IDENTITY",
        "parent_ch4_result_disposition": "UNCHANGED_PRE_COMPACTION_RESULT_RETAINED",
        "parent_ch6_receipt_disposition": "STALE_FOR_CHILD_BRANCH_NOT_REUSED",
        "canonical_selection": "NONE",
        "structural_mutation_allowed": False, "certification_authority": "NONE",
        "final_lock_permitted": False, "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
    }


def _fail(out, code, detail=None):
    out["hard_blockers"].append({"code": code, **({"detail": detail} if detail is not None else {})})
    out["status"] = "BLOCKED"
    return out


def _source_ref_present(value: Any) -> bool:
    return value not in (None, "", {}, [])


def _validate_parent_ledger(candidate: Mapping[str, Any], identity: Mapping[str, Any],
                             ch3_output: Mapping[str, Any], expected_cutoff: Any = None):
    errors = []
    envelope = candidate.get("ch3_ch4_ch5_candidate_identity")
    ch3_identity = envelope.get("ch3") if isinstance(envelope, Mapping) else None
    ch4_identity = envelope.get("ch4") if isinstance(envelope, Mapping) else None
    if not isinstance(ch3_identity, Mapping) or not isinstance(ch4_identity, Mapping):
        return None, ["PARENT_COMPOSITE_CH3_CH4_COMPONENTS_MISSING"]

    ledger = ch3_output.get("chapter5_source_wave_ledger")
    pivots = ch3_output.get("chapter5_source_pivot_ledger")
    if ch3_output.get("chapter5_source_wave_ledger_status") != "SEALED":
        errors.append("PARENT_CH3_WAVE_LEDGER_NOT_SEALED")
    if ch3_output.get("chapter5_source_pivot_ledger_status") != "SEALED":
        errors.append("PARENT_CH3_PIVOT_LEDGER_NOT_SEALED")
    if not isinstance(ledger, Mapping) or not isinstance(ledger.get("waves"), list):
        errors.append("PARENT_CH3_WAVE_LEDGER_MISSING")
    if not isinstance(pivots, list):
        errors.append("PARENT_CH3_PIVOT_LEDGER_MISSING")
    if errors:
        return None, errors

    timeframe = str(candidate.get("timeframe") or ch3_identity.get("timeframe") or "")
    as_of = ch3_output.get("as_of")
    if str(ch3_output.get("timeframe")) != timeframe or str(ledger.get("timeframe")) != timeframe:
        errors.append("PARENT_CH3_TIMEFRAME_MISMATCH")
    if str(ch3_identity.get("timeframe")) != timeframe:
        errors.append("PARENT_IDENTITY_TIMEFRAME_MISMATCH")
    if ch3_identity.get("as_of") != as_of:
        errors.append("PARENT_CH3_CUTOFF_DIFFERS_FROM_COMPOSITE_IDENTITY")
    cutoff = expected_cutoff if expected_cutoff is not None else as_of
    if cutoff is not None:
        c = _instant(cutoff)
        a = _instant(as_of)
        if c is None or a is None or c != a:
            errors.append("PARENT_IMMUTABLE_CUTOFF_MISMATCH_OR_INVALID")
    if ch3_output.get("source_snapshot_sha256") != ch3_identity.get("source_snapshot_sha256"):
        errors.append("PARENT_CH3_SOURCE_SNAPSHOT_IDENTITY_MISMATCH")
    if ch3_output.get("chapter5_source_wave_ledger_sha256") != ch3_identity.get("wave_ledger_sha256"):
        errors.append("PARENT_CH3_WAVE_LEDGER_IDENTITY_MISMATCH")
    if ch3_output.get("chapter5_source_pivot_ledger_sha256") != ch3_identity.get("pivot_ledger_sha256"):
        errors.append("PARENT_CH3_PIVOT_LEDGER_IDENTITY_MISMATCH")
    try:
        if _sha(ledger) != ch3_output.get("chapter5_source_wave_ledger_sha256"):
            errors.append("PARENT_CH3_WAVE_LEDGER_HASH_RECOMPUTATION_FAILED")
        if _sha(pivots) != ch3_output.get("chapter5_source_pivot_ledger_sha256"):
            errors.append("PARENT_CH3_PIVOT_LEDGER_HASH_RECOMPUTATION_FAILED")
    except (TypeError, ValueError):
        errors.append("PARENT_CH3_LEDGER_CANONICALIZATION_FAILED")

    pivot_by_id = {}
    for pidx, pivot in enumerate(pivots):
        if not isinstance(pivot, Mapping) or not pivot.get("pivot_id"):
            errors.append(f"PARENT_PIVOT_ROW_MALFORMED:{pidx}")
            continue
        pid = str(pivot["pivot_id"])
        if pid in pivot_by_id:
            errors.append(f"PARENT_PIVOT_ID_DUPLICATED:{pid}")
        pivot_by_id[pid] = pivot

    waves = ledger.get("waves")
    wave_by_id = {}
    ids = []
    for widx, wave in enumerate(waves):
        if not isinstance(wave, Mapping):
            errors.append(f"PARENT_WAVE_ROW_MALFORMED:{widx}")
            continue
        wid = str(wave.get("wave_id", wave.get("id", "")))
        if not wid:
            errors.append(f"PARENT_WAVE_ID_MISSING:{widx}")
            continue
        if wid in wave_by_id:
            errors.append(f"PARENT_WAVE_ID_DUPLICATED:{wid}")
        wave_by_id[wid] = wave
        ids.append(wid)
        for side in ("start", "end"):
            point = wave.get(side)
            if not isinstance(point, Mapping):
                errors.append(f"PARENT_WAVE_ENDPOINT_MISSING:{wid}:{side}")
                continue
            pid = str(point.get("pivot_id") or "")
            instant = _instant(point.get("timestamp", point.get("time")))
            price = _num(point.get("price", point.get("value")))
            source_ref = point.get("source_ref", wave.get("source_ref"))
            if not pid or instant is None or price is None or not _source_ref_present(source_ref):
                errors.append(f"PARENT_WAVE_ENDPOINT_INCOMPLETE:{wid}:{side}")
                continue
            prow = pivot_by_id.get(pid)
            if not isinstance(prow, Mapping):
                errors.append(f"PARENT_ENDPOINT_NOT_IN_PIVOT_LEDGER:{wid}:{side}:{pid}")
                continue
            if str(prow.get("timestamp")) != str(point.get("timestamp", point.get("time"))) or _num(prow.get("price")) != price:
                errors.append(f"PARENT_ENDPOINT_PIVOT_VALUE_CONFLICT:{wid}:{side}:{pid}")
            allowed = prow.get("source_refs") if isinstance(prow.get("source_refs"), list) else [prow.get("source_ref")]
            if not any(_sha(ref) == _sha(source_ref) for ref in allowed if _source_ref_present(ref)):
                errors.append(f"PARENT_ENDPOINT_SOURCE_REF_NOT_IN_PIVOT_LEDGER:{wid}:{side}:{pid}")
            if cutoff is not None:
                ci = _instant(cutoff)
                if ci is None or instant > ci:
                    errors.append(f"PARENT_ENDPOINT_AFTER_IMMUTABLE_CUTOFF:{wid}:{side}:{pid}")

    if len(ids) != len(waves):
        errors.append("PARENT_WAVE_LEDGER_HAS_UNRESOLVED_ROWS")
    if errors:
        return None, errors

    wave_ids = ch4_identity.get("ordered_wave_ids")
    labels = ch4_identity.get("structure_labels")
    candidate_id = ch4_identity.get("source_candidate_id")
    declared_source_hash = ch4_identity.get("source_candidate_sha256")
    if not isinstance(wave_ids, list) or not wave_ids or not isinstance(labels, list) or len(labels) != len(wave_ids):
        errors.append("PARENT_CH4_ORDERED_WAVE_IDS_OR_LABELS_INVALID")
        return None, errors
    rows_found = []
    raw_matches = []
    handoff = ch3_output.get("chapter4_grouping_handoff")
    scan = ch3_output.get("chapter4_standard_series_scan")
    for branch_name, branch in (("dotted", handoff), ("standard_scan", scan)):
        if not isinstance(branch, Mapping):
            continue
        branch_candidates = branch.get("candidates")
        if not isinstance(branch_candidates, list):
            continue
        for raw in branch_candidates:
            if isinstance(raw, Mapping) and str(raw.get("candidate_id")) == str(candidate_id):
                raw_matches.append((branch_name, raw))
    distinct_hashes = {_sha(raw) for _, raw in raw_matches}
    if not raw_matches:
        errors.append("PARENT_CH4_EXACT_SOURCE_CANDIDATE_NOT_FOUND")
    elif len(distinct_hashes) != 1:
        errors.append("PARENT_CH4_SAME_ID_DIVERGENT_SOURCE_ROWS")
    else:
        raw = raw_matches[0][1]
        if _sha(raw) != declared_source_hash:
            errors.append("PARENT_CH4_SOURCE_CANDIDATE_HASH_MISMATCH")
        if [str(x) for x in (raw.get("wave_ids") or [])] != [str(x) for x in wave_ids]:
            errors.append("PARENT_CH4_SOURCE_WAVE_ID_SEQUENCE_MISMATCH")
        actual_labels = raw.get("observed_group_labels", raw.get("structure_labels"))
        if actual_labels != labels:
            errors.append("PARENT_CH4_SOURCE_LABEL_SEQUENCE_MISMATCH")
        if str(raw.get("structure_series_name") or "") != str(ch4_identity.get("structure_series_name") or ""):
            errors.append("PARENT_CH4_SOURCE_SERIES_MISMATCH")
        if not isinstance(raw.get("start_index"), int) or not isinstance(raw.get("end_index"), int):
            errors.append("PARENT_CH4_SOURCE_WINDOW_INDEX_MISSING")
        else:
            start, end = raw["start_index"], raw["end_index"]
            if start < 0 or end < start or end >= len(waves) or end - start + 1 != len(wave_ids):
                errors.append("PARENT_CH4_SOURCE_WINDOW_INDEX_INVALID")
            elif [str(w.get("wave_id", w.get("id", ""))) for w in waves[start:end + 1]] != [str(x) for x in wave_ids]:
                errors.append("PARENT_CH4_SOURCE_WINDOW_NOT_CONTIGUOUS_IN_LEDGER")
            else:
                bounds = raw.get("boundary_pivots")
                if not isinstance(bounds, list) or len(bounds) != len(wave_ids) + 1:
                    errors.append("PARENT_CH4_SOURCE_N_PLUS_ONE_BOUNDARIES_MISSING")
                else:
                    for bi, point in enumerate(bounds):
                        if not isinstance(point, Mapping):
                            errors.append(f"PARENT_CH4_BOUNDARY_ROW_MALFORMED:{bi}")
                            continue
                        expected_point = waves[start + bi].get("start") if bi < len(wave_ids) else waves[end].get("end")
                        if bi > 0:
                            expected_point = waves[start + bi - 1].get("end")
                        if not isinstance(expected_point, Mapping):
                            errors.append(f"PARENT_CH4_BOUNDARY_EXPECTED_ENDPOINT_MISSING:{bi}")
                            continue
                        if (str(point.get("pivot_id")) != str(expected_point.get("pivot_id"))
                                or str(point.get("timestamp")) != str(expected_point.get("timestamp", expected_point.get("time")))
                                or _num(point.get("price")) != _num(expected_point.get("price", expected_point.get("value")))):
                            errors.append(f"PARENT_CH4_BOUNDARY_DOES_NOT_MATCH_WAVE_LEDGER:{bi}")
                    rows_found.append((start, end, raw, waves[start:end + 1]))
    if errors:
        return None, errors

    # Confirm the identity's handoff digest is the exact immutable CH3 output bridge.
    actual_handoff_hash = _sha({"dotted": handoff or {}, "standard_scan": scan or {}})
    if actual_handoff_hash != ch4_identity.get("source_handoff_sha256"):
        return None, ["PARENT_CH4_HANDOFF_HASH_MISMATCH"]

    start, end, raw, selected = rows_found[0]
    return {"ledger": ledger, "waves": waves, "pivot_ledger": pivots,
            "wave_by_id": wave_by_id, "pivot_by_id": pivot_by_id,
            "raw_candidate": raw, "selected_waves": selected,
            "start_index": start, "end_index": end,
            "timeframe": timeframe, "as_of": as_of}, []


def _make_compacted_wave(parent: Mapping[str, Any], source: Mapping[str, Any], map_result: Mapping[str, Any]):
    selected = source["selected_waves"]
    first, last = selected[0], selected[-1]
    start, end = deepcopy(first["start"]), deepcopy(last["end"])
    start_price = _num(start.get("price", start.get("value")))
    end_price = _num(end.get("price", end.get("value")))
    if start_price is None or end_price is None or start_price == end_price:
        raise ValueError("COMPACTED_GROUP_NET_ENDPOINT_MOVE_MISSING_OR_ZERO")
    base = map_result.get("computed_base_structure")
    if base not in (":3", ":5"):
        raise ValueError("SOURCE_COMPACTION_MAP_DID_NOT_RESOLVE_BASE_STRUCTURE")
    parent_identity_sha = parent["ch3_ch4_ch5_candidate_identity_sha256"]
    member_ids = [str(w.get("wave_id", w.get("id"))) for w in selected]
    record_core = {
        "parent_candidate_id": parent.get("candidate_id"),
        "parent_identity_sha256": parent_identity_sha,
        "source_wave_ids": member_ids,
        "source_wave_ledger_sha256": source["ledger"].get("waves") and _sha(source["ledger"]),
        "source_candidate_sha256": _sha(source["raw_candidate"]),
        "source_snapshot_sha256": parent["ch3_ch4_ch5_candidate_identity"]["ch3"].get("source_snapshot_sha256"),
        "source_wave_ledger_sha256": _sha(source["ledger"]),
        "source_pivot_ledger_sha256": _sha(source["pivot_ledger"]),
        "timeframe": source["timeframe"], "as_of": source["as_of"],
        "map_rule_id": map_result.get("rule_id"),
        "map_result_sha256": _sha(map_result),
        "mapped_base_structure": base,
        "start_pivot_id": start.get("pivot_id"), "end_pivot_id": end.get("pivot_id"),
    }
    receipt_sha = _sha(record_core)
    child_id = "CH7-COMPACTED-" + receipt_sha[:20].upper()
    bars_values = [w.get("bars") for w in selected]
    bars = sum(int(x) for x in bars_values) if bars_values and all(type(x) is int and x >= 0 for x in bars_values) else None
    labels = [base]
    compacted = {
        "id": child_id, "wave_id": child_id, "timeframe": source["timeframe"],
        "start": start, "end": end,
        "direction": "UP" if end_price > start_price else "DOWN",
        "abs_change": abs(end_price - start_price),
        "labels": labels, "candidate_labels": labels, "structure_labels": labels,
        "structure_label": base, "base_structure_label": base,
        "previously_circled": True, "compacted_pattern": True,
        "group_members": deepcopy(selected), "group_member_count": len(selected),
        "bars": bars,
        "structure_label_source_ref": {
            "kind": "CH7_SOURCE_DEFINED_COMPACTION_MAP", "map_rule_id": map_result.get("rule_id"),
            "map_result_sha256": _sha(map_result), "compaction_receipt_sha256": receipt_sha,
            "source_wave_ids": member_ids,
        },
        "position_indicator_source_ref": {
            "kind": "NO_POSITION_INDICATOR_BASE_STRUCTURE_CLASS",
            "reason": "CH7_MAP_RETURNS_BASE_STRUCTURE_CLASS_WITHOUT_A_POSITION_INDICATOR_TOKEN",
            "mapped_base_structure": base, "map_result_sha256": _sha(map_result),
            "compaction_receipt_sha256": receipt_sha,
        },
        "compaction_record": {**record_core, "compaction_receipt_sha256": receipt_sha,
                              "constituent_count": len(selected),
                              "operation": "DERIVED_LEDGER_REPLACEMENT_ONLY_PARENT_LEDGER_UNCHANGED"},
        "compaction_receipt_sha256": receipt_sha,
        "canonical_selection": "NONE", "structural_mutation_allowed": False,
    }
    if bars is None:
        compacted.pop("bars")
    return compacted, {**record_core, "compaction_receipt_sha256": receipt_sha,
                       "derived_wave_id": child_id, "constituent_count": len(selected),
                       "operation": "DERIVED_WORKING_LEDGER_ONLY"}


def _terminal_label_source_bound(wave: Mapping[str, Any], label: str, pivot_ledger: Any) -> bool:
    """Check that the final label and both endpoint observations resolve in the sealed child CH3 ledger."""
    wave_id = str(wave.get("wave_id", wave.get("id", "")))
    ref = wave.get("structure_label_source_ref")
    if not wave_id or not _source_ref_present(ref):
        return False
    if isinstance(ref, Mapping):
        ref_wave = ref.get("wave_id", ref.get("record_id"))
        if ref_wave is not None and str(ref_wave) != wave_id:
            return False
    labels = wave.get("labels", wave.get("candidate_labels", wave.get("structure_labels", [])))
    if not isinstance(labels, list) or label not in [str(x) for x in labels]:
        return False
    if not isinstance(pivot_ledger, list):
        return False
    pivot_by_id = {str(p.get("pivot_id")): p for p in pivot_ledger if isinstance(p, Mapping) and p.get("pivot_id")}
    for side in ("start", "end"):
        point = wave.get(side)
        if not isinstance(point, Mapping):
            return False
        pid = str(point.get("pivot_id") or "")
        pivot = pivot_by_id.get(pid)
        if not isinstance(pivot, Mapping):
            return False
        point_time = _instant(point.get("timestamp", point.get("time")))
        pivot_time = _instant(pivot.get("timestamp", pivot.get("time")))
        point_price = _num(point.get("price", point.get("value")))
        pivot_price = _num(pivot.get("price", pivot.get("value")))
        if point_time is None or pivot_time is None or point_time != pivot_time or point_price is None or pivot_price is None or point_price != pivot_price:
            return False
        point_ref = point.get("source_ref")
        allowed = pivot.get("source_refs") if isinstance(pivot.get("source_refs"), list) else [pivot.get("source_ref")]
        if not _source_ref_present(point_ref) or not any(
            _source_ref_present(x) and _sha(x) == _sha(point_ref) for x in allowed
        ):
            return False
    return True


def _reentry_candidates(ch3_output, bridge_mod, classifier_mod, ch4_mod, derived_wave_id):
    bridge = bridge_mod.build_evaluator_candidates({str(ch3_output.get("timeframe")): ch3_output})
    raw_candidates = bridge.get("candidates") if isinstance(bridge, Mapping) else None
    raw_candidates = raw_candidates if isinstance(raw_candidates, list) else []
    related, unrelated = [], []
    for index, row in enumerate(raw_candidates):
        if not isinstance(row, Mapping):
            unrelated.append({"input_index": index, "status": "MALFORMED_BRIDGE_CANDIDATE_RETAINED", "record": deepcopy(row)})
            continue
        provenance = row.get("ch3_handoff_provenance") if isinstance(row.get("ch3_handoff_provenance"), Mapping) else {}
        ids = [str(x) for x in provenance.get("source_wave_ids", [])]
        observations = row.get("chapter4_observations") if isinstance(row.get("chapter4_observations"), Mapping) else {}
        labels = observations.get("structure_labels", [])
        wave_ledger = ch3_output.get("chapter5_source_wave_ledger")
        wave_rows = wave_ledger.get("waves", []) if isinstance(wave_ledger, Mapping) else []
        pivot_rows = ch3_output.get("chapter5_source_pivot_ledger")
        wave_by_id = {str(w.get("wave_id", w.get("id", ""))): w for w in wave_rows if isinstance(w, Mapping)}
        terminal_row = wave_by_id.get(ids[-1]) if ids else None
        terminal_ref = terminal_row.get("structure_label_source_ref") if isinstance(terminal_row, Mapping) else None
        terminal_end = terminal_row.get("end") if isinstance(terminal_row, Mapping) else None
        base_row = wave_by_id.get(derived_wave_id)
        base_end = base_row.get("end") if isinstance(base_row, Mapping) else None
        base_time = _instant(base_end.get("timestamp", base_end.get("time"))) if isinstance(base_end, Mapping) else None
        terminal_time = _instant(terminal_end.get("timestamp", terminal_end.get("time"))) if isinstance(terminal_end, Mapping) else None
        terminal_label = str(labels[-1]) if isinstance(labels, list) and labels else ""
        terminal_is_new = bool(
            ids and ids[0] == derived_wave_id and len(labels) == len(ids)
            and terminal_label in (":L3", ":L5") and ids[-1] != derived_wave_id
            and isinstance(terminal_row, Mapping) and _source_ref_present(terminal_ref)
            and _terminal_label_source_bound(terminal_row, terminal_label, pivot_rows)
            and base_time is not None and terminal_time is not None and terminal_time > base_time
            and all(wid in wave_by_id for wid in ids)
        )
        if terminal_is_new:
            related.append(deepcopy(dict(row)))
        else:
            unrelated.append({"input_index": index, "candidate_id": row.get("candidate_id"),
                              "status": "PRESERVED_NOT_REENTERED_NOT_BASE_PLUS_NEW_L3_L5",
                              "record_sha256": _sha(row), "record": deepcopy(dict(row))})
    if not related:
        return bridge, [], unrelated, None

    # Classification is applied in-order. Do not key by candidate ID: duplicate IDs
    # and alternatives are retained by index and the classifier's own result rows.
    classified = classifier_mod.classify_candidates(related)
    classified_rows = classified.get("candidates") if isinstance(classified, Mapping) else None
    classified_rows = classified_rows if isinstance(classified_rows, list) else []
    enriched = []
    classification_rejections = []
    for index, candidate in enumerate(related):
        item = deepcopy(candidate)
        cls = classified_rows[index] if index < len(classified_rows) and isinstance(classified_rows[index], Mapping) else None
        if cls is not None:
            item["neely_impulse_corrective_classification"] = deepcopy(dict(cls))
        else:
            item["neely_impulse_corrective_classification"] = {
                "wave_class": "INDETERMINATE", "certification": "INSUFFICIENT",
                "status": "CLASSIFIER_ROW_MISSING", "input_index": index,
            }
            classification_rejections.append({"input_index": index, "candidate_id": item.get("candidate_id"),
                                              "status": "CLASSIFIER_ROW_MISSING", "record_sha256": _sha(candidate)})
        enriched.append(item)
    ch4_result = ch4_mod.evaluate_candidates(enriched)
    return bridge, enriched, unrelated + classification_rejections, ch4_result


def reassess_candidate(candidate: Mapping[str, Any], original_ch3: Mapping[str, Any], *,
                       ch7_mod=None, ch3_mod=None, bridge_mod=None, classifier_mod=None,
                       ch4_mod=None, expected_cutoff: Any = None,
                       parent_input_index: int | None = None) -> dict[str, Any]:
    out = _base("BLOCKED", parent_index=parent_input_index, parent_candidate_id=candidate.get("candidate_id") if isinstance(candidate, Mapping) else None)
    if not isinstance(candidate, Mapping) or not isinstance(original_ch3, Mapping):
        return _fail(out, "POST_COMPACTION_REASSESSMENT_INPUT_NOT_MAPPINGS")
    try:
        ch7_mod = ch7_mod or _load("neowave_ch7_reassessment_ch7", HERE / "NEOWAVE_CH7_CONCLUSIONS_ENGINE_V1.py")
        ch3_mod = ch3_mod or _load("neowave_ch7_reassessment_ch3", HERE / "current_layer" / "neowave_ch3_recursive_pipeline.py")
        bridge_mod = bridge_mod or _load("neowave_ch7_reassessment_ch4_bridge", HERE / "NEOWAVE_CH4_CH3_HANDOFF_BRIDGE_V1.py")
        classifier_mod = classifier_mod or _load("neowave_ch7_reassessment_classifier", HERE / "current_layer" / "neowave_skill_classify.py")
        ch4_mod = ch4_mod or _load("neowave_ch7_reassessment_ch4", HERE / "NEOWAVE_CH4_INTERMEDIARY_OBSERVATIONS_ENGINE_V1.py")
    except Exception as exc:
        return _fail(out, "REASSESSMENT_ENGINE_LOAD_FAILED", f"{type(exc).__name__}: {exc}")

    identity = ch7_mod.validate_candidate_identity(candidate)
    ch6_receipt = candidate.get("chapter6_evidence_receipt")
    ch6 = ch7_mod.validate_ch6_receipt(ch6_receipt, identity)
    out["stages"].append({"stage": "PARENT_IDENTITY_VALIDATION", "identity": identity,
                          "ch6_receipt": ch6, "status": "PASS" if identity.get("valid") and ch6.get("valid") and ch6.get("ch6_candidate_status") == "PASS" else "BLOCKED"})
    if identity.get("valid") is not True:
        return _fail(out, "PARENT_CH3_CH4_CH5_IDENTITY_INVALID", {"errors": identity.get("errors"), "missing": identity.get("missing")})
    if ch6.get("valid") is not True or ch6.get("ch6_candidate_status") != "PASS":
        return _fail(out, "PARENT_APPLICABLE_CH6_RECEIPT_NOT_VALID_PASS", ch6)

    source, ledger_errors = _validate_parent_ledger(candidate, identity, original_ch3, expected_cutoff)
    out["stages"].append({"stage": "PARENT_IMMUTABLE_LEDGER_RECONCILIATION", "status": "PASS" if source else "BLOCKED", "errors": ledger_errors})
    if source is None:
        return _fail(out, "PARENT_CH3_CH4_SOURCE_RECONCILIATION_FAILED", ledger_errors)

    envelope = candidate.get("ch3_ch4_ch5_candidate_identity")
    ch4_identity = envelope["ch4"]
    pattern = candidate.get("pattern") if isinstance(candidate.get("pattern"), Mapping) else {}
    map_input = dict(pattern)
    map_input.setdefault("structure_series", ch4_identity.get("structure_series_name"))
    map_input.setdefault("structure_series_name", ch4_identity.get("structure_series_name"))
    map_input.setdefault("structure_labels", deepcopy(ch4_identity.get("structure_labels")))
    # The map resolver independently reads ordered labels from the exact
    # composite envelope; attach that already-validated envelope rather than
    # copying any caller-asserted identity fields into it.
    map_input["ch3_ch4_ch5_candidate_identity"] = deepcopy(envelope)
    map_result = ch7_mod.resolve_compaction_map(map_input, identity, ch6)
    out["stages"].append({"stage": "SOURCE_DEFINED_COMPACTION_MAP", "status": map_result.get("status"), "result": map_result})
    if map_result.get("status") != "PASS":
        return _fail(out, "SOURCE_DEFINED_COMPACTION_MAP_NOT_PASS", map_result)

    try:
        compacted_wave, compaction_receipt = _make_compacted_wave(candidate, source, map_result)
    except Exception as exc:
        return _fail(out, "DERIVED_COMPACTION_LEDGER_BUILD_FAILED", f"{type(exc).__name__}: {exc}")
    all_waves = deepcopy(source["waves"])
    start, end = source["start_index"], source["end_index"]
    derived_waves = all_waves[:start] + [compacted_wave] + all_waves[end + 1:]
    derived_ids = [str(x.get("wave_id", x.get("id", ""))) for x in derived_waves]
    if len(derived_ids) != len(set(derived_ids)):
        return _fail(out, "DERIVED_LEDGER_WAVE_ID_COLLISION", derived_ids)
    if source["waves"] == derived_waves:
        return _fail(out, "DERIVED_LEDGER_NOT_DISTINCT_FROM_PARENT")
    out["compaction_receipt"] = compaction_receipt
    out["derived_wave"] = deepcopy(compacted_wave)
    out["parent_wave_ledger_sha256"] = _sha(source["ledger"])
    out["parent_wave_ids"] = [str(x.get("wave_id", x.get("id", ""))) for x in source["waves"]]
    out["derived_wave_ids"] = derived_ids
    out["derived_wave_ledger_sha256_preexecution"] = _sha({"timeframe": source["timeframe"], "as_of": source["as_of"], "waves": derived_waves})
    out["stages"].append({"stage": "DERIVED_WORKING_LEDGER_CREATED", "status": "PASS",
                          "parent_wave_ledger_unchanged": True, "replaced_source_window": [start, end],
                          "source_wave_ids": compaction_receipt["source_wave_ids"], "derived_wave_id": compacted_wave["id"],
                          "derived_wave_ledger_sha256": out["derived_wave_ledger_sha256_preexecution"]})

    # Run the actual Chapter 3 source-rule, Pattern Isolation, Figure-4-3 and
    # CH3→CH4 handoff pipeline over the derived ledger. No synthetic PASS inputs.
    try:
        post_ch3 = ch3_mod.run_ch3_recursive_pipeline(
            monowaves=derived_waves, timeframe=source["timeframe"], as_of=source["as_of"],
            pattern_isolation_waves=derived_waves)
    except Exception as exc:
        return _fail(out, "POST_COMPACTION_CH3_EXECUTION_EXCEPTION", f"{type(exc).__name__}: {exc}")
    if (str(post_ch3.get("timeframe")) != source["timeframe"]
            or _instant(post_ch3.get("as_of")) != _instant(source["as_of"])):
        return _fail(out, "POST_COMPACTION_CH3_CUTOFF_OR_TIMEFRAME_DRIFT", {
            "expected_timeframe": source["timeframe"], "actual_timeframe": post_ch3.get("timeframe"),
            "expected_as_of": source["as_of"], "actual_as_of": post_ch3.get("as_of")})
    if (post_ch3.get("chapter5_source_wave_ledger_status") != "SEALED"
            or post_ch3.get("chapter5_source_pivot_ledger_status") != "SEALED"):
        return _fail(out, "POST_COMPACTION_CH3_LEDGER_NOT_SEALED", {
            "wave_status": post_ch3.get("chapter5_source_wave_ledger_status"),
            "pivot_status": post_ch3.get("chapter5_source_pivot_ledger_status")})
    if _sha(post_ch3.get("chapter5_source_wave_ledger")) != post_ch3.get("chapter5_source_wave_ledger_sha256"):
        return _fail(out, "POST_COMPACTION_CH3_WAVE_LEDGER_REHASH_FAILED")
    if _sha(post_ch3.get("chapter5_source_pivot_ledger")) != post_ch3.get("chapter5_source_pivot_ledger_sha256"):
        return _fail(out, "POST_COMPACTION_CH3_PIVOT_LEDGER_REHASH_FAILED")
    out["derived_ch3"] = {
        "engine": post_ch3.get("engine"), "status": post_ch3.get("status"),
        "timeframe": post_ch3.get("timeframe"), "as_of": post_ch3.get("as_of"),
        "source_snapshot_sha256": post_ch3.get("source_snapshot_sha256"),
        "wave_ledger_sha256": post_ch3.get("chapter5_source_wave_ledger_sha256"),
        "pivot_ledger_sha256": post_ch3.get("chapter5_source_pivot_ledger_sha256"),
        "pattern_isolation_procedure_audit": deepcopy(post_ch3.get("pattern_isolation_procedure_audit")),
        "pattern_isolation_candidates": deepcopy(post_ch3.get("pattern_isolation_candidates")),
        "chapter4_grouping_handoff": deepcopy(post_ch3.get("chapter4_grouping_handoff")),
        "chapter4_standard_series_scan": deepcopy(post_ch3.get("chapter4_standard_series_scan")),
        "ledger": deepcopy(post_ch3.get("chapter5_source_wave_ledger")),
        "pivot_ledger": deepcopy(post_ch3.get("chapter5_source_pivot_ledger")),
        # The full, immutable CH3 result is retained for the next recursive
        # CH4/CH5/CH6 replay. The compact summary above remains the stable
        # reporting surface; the full object is execution evidence only.
        "recursive_output": deepcopy(post_ch3),
    }
    out["stages"].append({"stage": "ACTUAL_POST_COMPACTION_CH3_RERUN", "status": "PASS",
                          "source_snapshot_sha256": post_ch3.get("source_snapshot_sha256"),
                          "wave_ledger_sha256": post_ch3.get("chapter5_source_wave_ledger_sha256"),
                          "pivot_ledger_sha256": post_ch3.get("chapter5_source_pivot_ledger_sha256")})

    # Fresh CH4 re-entry is deliberately conditional on a new :L3/:L5 terminal
    # following the compacted base. All other CH3 branches stay in the ledger.
    bridge, reentry_candidates, preserved_other, ch4_result = _reentry_candidates(
        post_ch3, bridge_mod, classifier_mod, ch4_mod, compacted_wave["id"])
    # The bridge builder enumerates the complete sealed post-compaction CH3
    # ledger. Preserve that scan independently of whether it produced an
    # eligible new :L3/:L5 terminal or a fresh CH4 evaluation.
    _bridge_rows = bridge.get("candidates") if isinstance(bridge, Mapping) and isinstance(bridge.get("candidates"), list) else []
    _ch3_execution_core = {
        key: deepcopy(post_ch3.get(key)) for key in (
            "engine", "status", "timeframe", "as_of", "source_snapshot_sha256",
            "chapter5_source_wave_ledger_sha256", "chapter5_source_pivot_ledger_sha256",
            "rule_contexts", "source_predicate_execution_summary", "pattern_isolation_procedure_audit",
            "untestable_window_count", "untestable_windows", "source_predicate_inventory",
        )
    }
    _ch3_execution_sha = _sha(_ch3_execution_core)
    _bridge_scan_complete = isinstance(bridge, Mapping) and bridge.get("status") in {"CANDIDATES_BUILT", "NO_CH3_HANDOFF_CANDIDATES", "NO_CANDIDATES", "EMPTY_CANDIDATE_SET"}
    _scan_core = {
        "schema": "NEOWAVE_CH7_POST_COMPACTION_SOURCE_SCAN_V1",
        "scan_complete": _bridge_scan_complete,
        "scan_engine": "NEOWAVE_CH4_CH3_HANDOFF_BRIDGE_V1",
        "derived_wave_id": compacted_wave.get("id"),
        "timeframe": source["timeframe"], "as_of": source["as_of"],
        "derived_wave_ledger_sha256": post_ch3.get("chapter5_source_wave_ledger_sha256"),
        "derived_pivot_ledger_sha256": post_ch3.get("chapter5_source_pivot_ledger_sha256"),
        "derived_ch3_execution_sha256": _ch3_execution_sha,
        "bridge_status": bridge.get("status") if isinstance(bridge, Mapping) else "MALFORMED",
        "raw_bridge_candidate_count": len(_bridge_rows),
        "raw_bridge_candidate_hashes": [_sha(x) for x in _bridge_rows],
        "eligible_new_l3_l5_candidate_count": len(reentry_candidates),
        "eligible_new_l3_l5_candidate_hashes": [_sha(x) for x in reentry_candidates],
        "preserved_noneligible_count": len(preserved_other),
        "preserved_noneligible_hashes": [str(x.get("record_sha256") or _sha(x)) if isinstance(x, Mapping) else _sha(x) for x in preserved_other],
        "fresh_ch4_evaluation_performed": ch4_result is not None,
    }
    out["source_scan"] = {**_scan_core, "source_scan_sha256": _sha(_scan_core)}
    out["derived_ch3"]["source_scan"] = deepcopy(out["source_scan"])
    out["derived_ch3"]["ch4_bridge_rejections"] = deepcopy(bridge.get("rejected", []))
    out["derived_ch3"]["ch4_bridge_candidate_count"] = bridge.get("candidate_count", 0)
    out["rejected_branches"].extend(preserved_other)
    if ch4_result is None:
        out["ch4_reentry"] = {
            "status": "WAITING_FOR_NEW_SOURCE_BOUND_L3_L5",
            "bridge_status": bridge.get("status"), "bridge_candidates": deepcopy(bridge.get("candidates", [])),
            "rejected": deepcopy(bridge.get("rejected", [])),
            "reason": "No post-compaction CH3 grouping candidate begins with the derived base and terminates in a new source-bound :L3 or :L5.",
            "fresh_ch4_evaluation_performed": False,
            "source_scan_complete": out["source_scan"]["scan_complete"],
            "source_scan_sha256": out["source_scan"]["source_scan_sha256"],
            "eligible_new_l3_l5_candidate_count": out["source_scan"]["eligible_new_l3_l5_candidate_count"],
        }
        out["status"] = "WAITING_FOR_NEW_SOURCE_BOUND_L3_L5"
        out["holds"].append({"code": "CH4_REENTRY_REQUIRES_NEW_SOURCE_BOUND_L3_OR_L5", "status": "WAITING"})
    else:
        out["ch4_reentry"] = {
            "status": ch4_result.get("status"), "engine": ch4_result.get("engine"),
            "candidate_count": ch4_result.get("candidate_count"),
            "candidates": deepcopy(ch4_result.get("candidates", [])),
            "hard_blockers": deepcopy(ch4_result.get("hard_blockers", [])),
            "certification_holds": deepcopy(ch4_result.get("certification_holds", [])),
            "bridge_candidate_count": len(reentry_candidates),
            "bridge_candidates": deepcopy(reentry_candidates),
            "preserved_not_reentered": deepcopy(preserved_other),
            "fresh_ch4_evaluation_performed": True,
            "source_scan_complete": out["source_scan"]["scan_complete"],
            "source_scan_sha256": out["source_scan"]["source_scan_sha256"],
            "eligible_new_l3_l5_candidate_count": out["source_scan"]["eligible_new_l3_l5_candidate_count"],
            "candidate_evidence_gate_pass": ch4_result.get("status") == "PASS"
                and not ch4_result.get("hard_blockers") and not ch4_result.get("certification_holds"),
            "final_lock_permitted": False,
        }
        out["stages"].append({"stage": "CONTROLLED_FRESH_CH4_REENTRY", "status": ch4_result.get("status"),
                              "candidate_count": ch4_result.get("candidate_count"),
                              "hard_blocker_count": len(ch4_result.get("hard_blockers", [])),
                              "hold_count": len(ch4_result.get("certification_holds", []))})
        if out["ch4_reentry"]["candidate_evidence_gate_pass"]:
            out["status"] = "REENTRY_READY_FOR_FRESH_CH5_REPLAY"
        else:
            out["status"] = "REENTRY_HELD_PENDING_CH4_EVIDENCE"

    # New child evidence identity: intentionally not a replacement CH3-CH4-CH5
    # certified identity. A fresh CH5 replay and CH6 receipt must create it.
    child_ch4_rows = (ch4_result or {}).get("candidates", []) if isinstance(ch4_result, Mapping) else []
    for index, row in enumerate(child_ch4_rows):
        source_candidate_id = row.get("candidate_id") if isinstance(row, Mapping) else None
        child_payload = {
            "schema": "NEOWAVE_CH7_POST_COMPACTION_CHILD_IDENTITY_V1",
            "parent_candidate_id": candidate.get("candidate_id"),
            "parent_composite_identity_sha256": identity.get("identity_sha256"),
            "parent_ch5_immutable_identity_sha256": identity.get("chapter5_immutable_identity_sha256"),
            "parent_ch6_receipt_sha256": ch6_receipt.get("receipt_sha256") if isinstance(ch6_receipt, Mapping) else None,
            "compaction_receipt_sha256": compaction_receipt["compaction_receipt_sha256"],
            "post_ch3_source_snapshot_sha256": post_ch3.get("source_snapshot_sha256"),
            "post_ch3_wave_ledger_sha256": post_ch3.get("chapter5_source_wave_ledger_sha256"),
            "post_ch3_pivot_ledger_sha256": post_ch3.get("chapter5_source_pivot_ledger_sha256"),
            "post_ch4_candidate_index": index,
            "post_ch4_candidate_id": source_candidate_id,
            "post_ch4_candidate_sha256": _sha(row),
            "timeframe": source["timeframe"], "as_of": source["as_of"],
            "old_ch6_receipt_disposition": "STALE_PARENT_RECEIPT_CANNOT_BE_REUSED",
            "child_ch5_replay_status": "REQUIRED_NOT_YET_RUN",
            "child_ch6_receipt_status": "REQUIRED_NOT_YET_ISSUED",
            "complexity_assessment": {
                "schema": "NEOWAVE_CH7_VERIFIED_STRUCTURE_TREE_V1",
                "status": "WAITING_FOR_FRESH_CHILD_CH5_CH6_AND_RECURSIVE_TREE",
                "complexity_level": None,
                "complexity_category": None,
                "underline_count": None,
                "required_inputs": [
                    "FRESH_CHILD_CH5_SPECIALIST_REPLAY",
                    "FRESH_EXACT_CHILD_CH6_PASS_RECEIPT",
                    "VERIFIED_RECURSIVE_STRUCTURE_TREE",
                ],
                "parent_complexity_reusable": False,
                "parent_ch6_receipt_reusable": False,
                "caller_complexity_scalars_accepted": False,
                "non_impulsive_corrective_subdivisions_counted": False,
                "authority": "NON_GATING_DIAGNOSTIC_ONLY",
            },
            "authority": "CHILD_EVIDENCE_LINEAGE_ONLY_NONCERTIFYING",
        }
        out["child_identities"].append({**child_payload, "identity_sha256": _sha(child_payload)})
    if out["status"] == "BLOCKED":
        pass
    out["parent_ch3_identity_disposition"] = "PARENT_ONLY_NOT_CHILD_IDENTITY"
    out["parent_ch4_result_disposition"] = "UNCHANGED_PRE_COMPACTION_RESULT_RETAINED"
    out["parent_ch6_receipt_disposition"] = "STALE_FOR_CHILD_BRANCH_NOT_REUSED"
    out["derived_ch3"]["source_evidence_authority"] = "FRESH_CH3_DIAGNOSTIC_OUTPUT_NONCERTIFYING"
    return out


def evaluate_collection(ch7_collection: Mapping[str, Any], ch3_outputs: Mapping[str, Any], *,
                        expected_cutoff: Any = None, ch7_mod=None, ch3_mod=None,
                        bridge_mod=None, classifier_mod=None, ch4_mod=None) -> dict[str, Any]:
    """Run post-compaction reassessment for every CH7 input branch, preserving all rows."""
    if not isinstance(ch7_collection, Mapping):
        return {"engine": ENGINE, "status": "INVALID_COLLECTION", "candidates": [],
                "malformed_records": [{"record": deepcopy(ch7_collection), "record_sha256": _sha(ch7_collection)}],
                "canonical_selection": "NONE", "structural_mutation_allowed": False, "final_lock_permitted": False}
    raw = ch7_collection.get("candidates")
    raw = raw if isinstance(raw, list) else []
    results, malformed = [], []
    for index, row in enumerate(raw):
        if not isinstance(row, Mapping):
            malformed.append({"input_index": index, "record": deepcopy(row), "record_sha256": _sha(row),
                              "status": "MALFORMED_CH7_RESULT_ROW_RETAINED"})
            results.append(_base("BLOCKED_INPUT_RECORD", parent_index=index))
            continue
        candidate = row.get("input_record")
        if not isinstance(candidate, Mapping):
            malformed.append({"input_index": index, "candidate_result": deepcopy(dict(row)),
                              "status": "CH7_INPUT_RECORD_MISSING_OR_MALFORMED"})
            item = _base("BLOCKED_INPUT_RECORD", parent_index=index, parent_candidate_id=row.get("candidate_id"))
            _fail(item, "CH7_INPUT_RECORD_MISSING_OR_MALFORMED")
            results.append(item)
            continue
        actual_input_sha = _sha(candidate)
        declared_input_sha = row.get("input_record_sha256")
        if declared_input_sha and declared_input_sha != actual_input_sha:
            item = _base("BLOCKED", parent_index=index, parent_candidate_id=candidate.get("candidate_id"))
            _fail(item, "CH7_PRESERVED_INPUT_RECORD_HASH_MISMATCH", {
                "declared": declared_input_sha, "actual": actual_input_sha})
            item["input_record"] = deepcopy(dict(candidate))
            item["input_record_sha256"] = actual_input_sha
            results.append(item)
            continue
        mapping = row.get("source_compaction_mapping")
        mapping_status = mapping.get("status") if isinstance(mapping, Mapping) else None
        if mapping_status != "PASS":
            item = _base("BLOCKED", parent_index=index, parent_candidate_id=candidate.get("candidate_id"))
            _fail(item, "PARENT_CH7_SOURCE_COMPACTION_MAP_NOT_PASS", {
                "parent_candidate_status": row.get("status"), "source_compaction_mapping_status": mapping_status})
            item["input_record"] = deepcopy(dict(candidate))
            item["input_record_sha256"] = actual_input_sha
            item["parent_ch7_compaction_mapping_status"] = mapping_status
            results.append(item)
            continue
        timeframe = str(candidate.get("timeframe") or "")
        original = ch3_outputs.get(timeframe) if isinstance(ch3_outputs, Mapping) else None
        if not isinstance(original, Mapping):
            item = _base("BLOCKED", parent_index=index, parent_candidate_id=candidate.get("candidate_id"))
            _fail(item, "PARENT_CH3_TIMEFRAME_OUTPUT_MISSING", timeframe)
            item["input_record"] = deepcopy(dict(candidate))
            item["input_record_sha256"] = _sha(candidate)
            results.append(item)
            continue
        try:
            item = reassess_candidate(candidate, original, expected_cutoff=expected_cutoff,
                                      ch7_mod=ch7_mod, ch3_mod=ch3_mod, bridge_mod=bridge_mod,
                                      classifier_mod=classifier_mod, ch4_mod=ch4_mod,
                                      parent_input_index=index)
        except Exception as exc:
            item = _base("FAILED_VALIDATION", parent_index=index, parent_candidate_id=candidate.get("candidate_id"))
            _fail(item, "POST_COMPACTION_UNHANDLED_EXCEPTION", f"{type(exc).__name__}: {exc}")
        item["input_record"] = deepcopy(dict(candidate))
        item["input_record_sha256"] = _sha(candidate)
        item["parent_ch7_result_status"] = row.get("status")
        item["parent_ch7_compaction_mapping_status"] = (row.get("source_compaction_mapping") or {}).get("status") if isinstance(row.get("source_compaction_mapping"), Mapping) else None
        results.append(item)
    status = "BLOCKED" if any(x.get("status") in ("BLOCKED", "FAILED_VALIDATION", "BLOCKED_INPUT_RECORD") for x in results) else \
             "PENDING" if any(x.get("status") in ("WAITING_FOR_NEW_SOURCE_BOUND_L3_L5", "REENTRY_HELD_PENDING_CH4_EVIDENCE") for x in results) else \
             "REENTRY_READY_FOR_FRESH_CH5_REPLAY" if results else "NO_STRUCTURED_CANDIDATES"
    return {
        "schema": SCHEMA, "engine": ENGINE, "status": status,
        "candidate_count": len(results), "candidates": results, "malformed_records": malformed,
        "input_candidate_count": len(raw), "parent_ch3_output_timeframes": sorted(str(x) for x in ch3_outputs) if isinstance(ch3_outputs, Mapping) else [],
        "fresh_ch3_reassessment_count": sum(1 for x in results if isinstance(x.get("derived_ch3"), Mapping)),
        "controlled_ch4_reentry_count": sum(1 for x in results if isinstance(x.get("ch4_reentry"), Mapping) and x["ch4_reentry"].get("fresh_ch4_evaluation_performed")),
        "canonical_selection": "NONE", "structural_mutation_allowed": False,
        "certification_authority": "NONE", "final_lock_permitted": False,
        "final_lock_grant_authority": False, "final_lock_veto_authority": False,
    }
