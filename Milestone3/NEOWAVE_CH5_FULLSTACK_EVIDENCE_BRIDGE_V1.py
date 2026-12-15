"""CH3 -> CH5 V4.14 specialist evidence bridge.

Replays Chapter 5 construction, conditional-impulse, and breaking-point/channeling
engines from immutable CH3 wave/pivot ledgers and CH4 candidate identities. The
bridge is candidate-only, preserves every branch, verifies input and pivot hashes,
and never mutates canonical labels or grants certification/Level Lock.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping
import hashlib
import importlib.util
import json
import math
from datetime import datetime, timezone

ENGINE = "CH5-FULLSTACK-EVIDENCE-BRIDGE-1.1-COMPOSITE-CH3-CH4-CH5-IDENTITY"
EXPECTED_SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
HERE = Path(__file__).resolve().parent
CURRENT = HERE / "current_layer"
MODULES = {
    "construction": CURRENT / "neowave_ch5_construction_handoff.py",
    "conditional_impulse": CURRENT / "neowave_ch5_conditional_impulse.py",
    "breaking_point_channeling": CURRENT / "neowave_ch5_breaking_point_channeling.py",
}


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str, allow_nan=False).encode("utf-8")


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _load(name: str, path: Path):
    if not path.is_file():
        raise FileNotFoundError(path)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _num(value: Any):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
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


def _point(row: Mapping[str, Any], side: str) -> dict[str, Any]:
    point = row.get(side) if isinstance(row.get(side), Mapping) else {}
    source_ref = point.get("source_ref") or row.get("source_ref")
    return {
        "pivot_id": point.get("pivot_id"),
        "timestamp": point.get("timestamp", point.get("time")),
        "price": _num(point.get("price", point.get("value"))),
        "source_ref": deepcopy(source_ref),
    }


def _candidate_rows(payload: Mapping[str, Any]):
    seen = set()
    for origin, key in (("DOTTED_BASE_HANDOFF", "chapter4_grouping_handoff"),
                        ("STANDARD_SERIES_SCAN", "chapter4_standard_series_scan")):
        source = payload.get(key)
        if not isinstance(source, Mapping):
            continue
        for row in source.get("candidates") or []:
            if not isinstance(row, Mapping):
                continue
            wave_ids = tuple(str(x) for x in (row.get("wave_ids") or []))
            series = str(row.get("structure_series_id") or row.get("structure_series_name") or "")
            identity = (wave_ids, series)
            if not wave_ids or not series:
                continue
            # Preserve all materially different identity branches. Only merge an
            # exact wave-ID + series duplicate from the two CH4 discovery paths.
            if identity in seen:
                continue
            seen.add(identity)
            yield origin, row, source


def _candidate_provenance_record(ch4_candidate: Mapping[str, Any], timeframe: str):
    provenance = ch4_candidate.get("ch3_handoff_provenance")
    if not isinstance(provenance, Mapping):
        return None
    if str(provenance.get("timeframe")) != timeframe:
        return None
    return provenance


def _validate_ledger(payload: Mapping[str, Any], timeframe: str):
    ledger = payload.get("chapter5_source_wave_ledger")
    ledger_hash = payload.get("chapter5_source_wave_ledger_sha256")
    if not isinstance(ledger, Mapping) or str(ledger.get("timeframe")) != timeframe or not isinstance(ledger.get("waves"), list):
        return None, [{"code": "CH5_IMMUTABLE_WAVE_LEDGER_MISSING_OR_TIMEFRAME_MISMATCH"}]
    try:
        actual = _sha(ledger)
    except (TypeError, ValueError) as exc:
        return None, [{"code": "CH5_IMMUTABLE_WAVE_LEDGER_NOT_CANONICAL_JSON", "detail": str(exc)}]
    if not isinstance(ledger_hash, str) or actual != ledger_hash:
        return None, [{"code": "CH5_IMMUTABLE_WAVE_LEDGER_HASH_MISMATCH", "expected": ledger_hash, "actual": actual}]
    pivots = payload.get("chapter5_source_pivot_ledger")
    pivot_hash = payload.get("chapter5_source_pivot_ledger_sha256")
    if not isinstance(pivots, list):
        return None, [{"code": "CH5_IMMUTABLE_PIVOT_LEDGER_MISSING"}]
    try:
        actual_pivot_hash = _sha(pivots)
    except (TypeError, ValueError) as exc:
        return None, [{"code": "CH5_IMMUTABLE_PIVOT_LEDGER_NOT_CANONICAL_JSON", "detail": str(exc)}]
    if not isinstance(pivot_hash, str) or actual_pivot_hash != pivot_hash:
        return None, [{"code": "CH5_IMMUTABLE_PIVOT_LEDGER_HASH_MISMATCH", "expected": pivot_hash, "actual": actual_pivot_hash}]
    snapshot_payload = {
        "contexts": payload.get("rule_contexts", []),
        "wave_admission_audit": payload.get("wave_admission_audit"),
        "label_rows": payload.get("monowave_structure_candidate_map", []),
        "patterns": payload.get("pattern_isolation_candidates", []),
        "m2_ohlc_boundary_discovery": payload.get("m2_ohlc_boundary_discovery"),
        "m0_ohlc_boundary_discovery": payload.get("m0_ohlc_boundary_discovery"),
        "pi_context_validation": payload.get("position_indicator_compound_context_validation"),
        "pattern_isolation_audit": payload.get("pattern_isolation_procedure_audit"),
        "compacted_pattern_special_audits": payload.get("compacted_pattern_special_circumstance_audit"),
        "source_monowave_segmentation": payload.get("source_defined_monowave_segmentation"),
        "source_sde_reconciliation": payload.get("source_defined_vs_sde_endpoint_reconciliation"),
        "chapter4_grouping_handoff": payload.get("chapter4_grouping_handoff"),
        "chapter4_standard_series_scan": payload.get("chapter4_standard_series_scan"),
        "chapter5_construction_handoff": payload.get("chapter5_construction_handoff"),
        "chapter5_conditional_impulse_audit": payload.get("chapter5_conditional_impulse_audit"),
        "chapter5_breaking_point_channeling_audit": payload.get("chapter5_breaking_point_channeling_audit"),
        "chapter5_source_wave_ledger_sha256": ledger_hash,
        "chapter5_source_pivot_ledger_sha256": pivot_hash,
    }
    if "window_audit" in payload:
        snapshot_payload["window_audit"] = payload.get("window_audit")
    try:
        actual_snapshot_hash = hashlib.sha256(json.dumps(
            snapshot_payload, sort_keys=True, default=str, separators=(",", ":")
        ).encode()).hexdigest()
    except Exception as exc:
        return None, [{"code": "CH5_CH3_SOURCE_SNAPSHOT_NOT_HASHABLE", "detail": str(exc)}]
    if not isinstance(payload.get("source_snapshot_sha256"), str) or actual_snapshot_hash != payload.get("source_snapshot_sha256"):
        return None, [{"code": "CH5_CH3_SOURCE_SNAPSHOT_HASH_MISMATCH",
                       "expected": payload.get("source_snapshot_sha256"), "actual": actual_snapshot_hash}]
    pivot_ids = [str(x.get("pivot_id")) for x in pivots if isinstance(x, Mapping) and x.get("pivot_id") is not None]
    if len(pivot_ids) != len(set(pivot_ids)):
        return None, [{"code": "CH5_IMMUTABLE_PIVOT_LEDGER_DUPLICATE_PIVOT_ID"}]
    return {"waves": ledger["waves"], "wave_ledger_sha256": actual,
            "pivots": pivots, "pivot_ledger_sha256": actual_pivot_hash}, []


def _find_raw_candidate(payload: Mapping[str, Any], bridge_candidate: Mapping[str, Any], timeframe: str):
    provenance = _candidate_provenance_record(bridge_candidate, timeframe)
    if provenance is None:
        return None, None, "CH4_BRIDGE_TIMEFRAME_PROVENANCE_MISMATCH"
    wave_ids = [str(x) for x in (provenance.get("source_wave_ids") or [])]
    source_envelopes = bridge_candidate.get("ch4_source_candidate_evidence_envelopes")
    if not isinstance(source_envelopes, list) or not source_envelopes:
        return None, provenance, "CH5_CH4_SOURCE_EVIDENCE_ENVELOPE_MISSING"
    for envelope in source_envelopes:
        if (not isinstance(envelope, Mapping) or envelope.get("schema") != "CH4_SOURCE_CANDIDATE_EVIDENCE_ENVELOPE_V1"
                or not isinstance(envelope.get("candidate"), Mapping)
                or _sha(envelope.get("candidate")) != envelope.get("candidate_sha256")):
            return None, provenance, "CH5_CH4_SOURCE_EVIDENCE_ENVELOPE_INVALID"
    source_hashes = sorted(set(str(x.get("candidate_sha256")) for x in source_envelopes))
    if len(source_hashes) != 1:
        return None, provenance, "CH5_CH4_SOURCE_EVIDENCE_ENVELOPES_DIVERGENT"
    primary_id = str(provenance.get("source_candidate_id") or "")  # assertion metadata only
    expected_source_sha = source_hashes[0]

    # Resolve by the exact content digest of the sealed source candidate.
    # Candidate IDs and array positions are never lookup keys.
    all_rows = []
    for origin, key in (("DOTTED_BASE_HANDOFF", "chapter4_grouping_handoff"),
                        ("STANDARD_SERIES_SCAN", "chapter4_standard_series_scan")):
        source = payload.get(key)
        if not isinstance(source, Mapping):
            continue
        for raw in (source.get("candidates") or []):
            if isinstance(raw, Mapping):
                all_rows.append((origin, raw))
    primary_matches = [(origin, raw) for origin, raw in all_rows if _sha(raw) == expected_source_sha]
    if not primary_matches:
        return None, provenance, "CH5_EXACT_CH4_SOURCE_ENVELOPE_MATCH_COUNT_0"
    primary_hashes = {_sha(raw) for _origin, raw in primary_matches}
    if len(primary_hashes) != 1:
        return None, provenance, f"CH5_EXACT_CH4_SOURCE_ENVELOPE_AMBIGUOUS_{len(primary_matches)}"
    origin, raw = primary_matches[0]
    if str(raw.get("candidate_id")) != primary_id:
        return None, provenance, "CH5_CH4_SOURCE_ID_METADATA_MISMATCH"
    raw_wave_ids = [str(x) for x in (raw.get("wave_ids") or [])]
    if raw_wave_ids != wave_ids:
        return None, provenance, "CH5_CH3_CH4_WAVE_IDENTITY_MISMATCH"
    raw_series = str(raw.get("structure_series_name") or "")
    normalized = {"IMPULSION": "IMPULSE"}.get(raw_series.upper(), raw_series.upper())
    bridge_series = str(bridge_candidate.get("pattern_family") or "").upper()
    if normalized != bridge_series:
        return None, provenance, "CH5_CH4_STRUCTURE_SERIES_IDENTITY_MISMATCH"
    declared_hashes = sorted(set(str(x) for x in (provenance.get("source_candidate_sha256s") or [expected_source_sha])))
    if declared_hashes != [expected_source_sha]:
        return None, provenance, "CH5_CH4_SOURCE_ENVELOPE_DIGEST_SET_MISMATCH"
    provenance = deepcopy(dict(provenance))
    provenance['exact_duplicate_source_record_count'] = len(primary_matches) - 1
    return deepcopy(dict(raw)), provenance, None


def _validate_candidate_pivots(raw: Mapping[str, Any], ledger: Mapping[str, Any], cutoff: Any = None):
    waves = ledger["waves"]
    start, end = raw.get("start_index"), raw.get("end_index")
    wave_ids = [str(x) for x in (raw.get("wave_ids") or [])]
    if (not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool)
            or start < 0 or end < start or end >= len(waves) or end - start + 1 != len(wave_ids)):
        return None, [{"code": "CH5_CANDIDATE_WAVE_WINDOW_INVALID"}]
    selected = waves[start:end + 1]
    if len(selected) != len(wave_ids):
        return None, [{"code": "CH5_CANDIDATE_WAVE_WINDOW_LENGTH_MISMATCH"}]
    actual_ids = [str(x.get("wave_id", x.get("id", ""))) if isinstance(x, Mapping) else "" for x in selected]
    if actual_ids != wave_ids or any(not x for x in actual_ids) or len(set(actual_ids)) != len(actual_ids):
        return None, [{"code": "CH5_CANDIDATE_WAVE_IDENTITY_MISMATCH_OR_DUPLICATED", "expected": wave_ids, "actual": actual_ids}]
    if len(selected) not in (3, 5):
        return None, [{"code": "CH5_CANDIDATE_SEGMENT_COUNT_NOT_STANDARD_3_OR_5", "actual": len(selected)}]
    boundary = raw.get("boundary_pivots")
    if not isinstance(boundary, list) or len(boundary) != len(selected) + 1:
        return None, [{"code": "CH5_CANDIDATE_BOUNDARY_PIVOT_COUNT_INVALID"}]
    if raw.get("required_segment_count") is not None and raw.get("required_segment_count") != len(selected):
        return None, [{"code": "CH5_CANDIDATE_REQUIRED_SEGMENT_COUNT_MISMATCH"}]
    boundary_ids = [str(x.get("pivot_id")) if isinstance(x, Mapping) else "" for x in boundary]
    if any(not x for x in boundary_ids) or len(boundary_ids) != len(set(boundary_ids)):
        return None, [{"code": "CH5_CANDIDATE_BOUNDARY_PIVOT_IDS_MISSING_OR_DUPLICATED", "pivot_ids": boundary_ids}]
    boundary_instants = [_instant(x.get("timestamp")) if isinstance(x, Mapping) else None for x in boundary]
    if any(x is None for x in boundary_instants) or any(boundary_instants[i] >= boundary_instants[i+1] for i in range(len(boundary_instants)-1)):
        return None, [{"code": "CH5_CANDIDATE_BOUNDARY_PIVOT_CHRONOLOGY_INVALID"}]
    cutoff_instant = _instant(cutoff) if cutoff is not None else None
    if cutoff is not None and (cutoff_instant is None or boundary_instants[-1] > cutoff_instant):
        return None, [{"code": "CH5_CANDIDATE_PIVOT_AFTER_IMMUTABLE_CUTOFF"}]
    errors = []
    pivot_ledger = {str(x.get("pivot_id")): x for x in ledger["pivots"] if isinstance(x, Mapping) and x.get("pivot_id") is not None}
    ordered_pivots = []
    for idx, wave in enumerate(selected):
        if not isinstance(wave, Mapping):
            errors.append({"code": "CH5_SOURCE_WAVE_NOT_OBJECT", "wave_index": start + idx}); continue
        sp, ep = _point(wave, "start"), _point(wave, "end")
        if not all((sp.get("pivot_id"), sp.get("timestamp"), sp.get("price") is not None, sp.get("source_ref") is not None,
                    ep.get("pivot_id"), ep.get("timestamp"), ep.get("price") is not None, ep.get("source_ref") is not None)):
            errors.append({"code": "CH5_SOURCE_WAVE_MISSING_CONFIRMED_ENDPOINT_FIELDS", "wave_id": actual_ids[idx]})
            continue
        expected_start = boundary[idx] if isinstance(boundary[idx], Mapping) else {}
        expected_end = boundary[idx + 1] if isinstance(boundary[idx + 1], Mapping) else {}
        for side, actual, expected in (("start", sp, expected_start), ("end", ep, expected_end)):
            pid = str(actual["pivot_id"])
            ledger_row = pivot_ledger.get(pid)
            if not ledger_row:
                errors.append({"code": "CH5_PIVOT_ABSENT_FROM_IMMUTABLE_LEDGER", "wave_id": actual_ids[idx], "side": side, "pivot_id": pid})
                continue
            if str(expected.get("pivot_id")) != pid:
                errors.append({"code": "CH5_CH4_BOUNDARY_PIVOT_ID_MISMATCH", "wave_id": actual_ids[idx], "side": side, "expected": expected.get("pivot_id"), "actual": pid})
            if _num(expected.get("price")) != actual.get("price") or str(expected.get("timestamp")) != str(actual.get("timestamp")):
                errors.append({"code": "CH5_CH4_BOUNDARY_PIVOT_VALUE_MISMATCH", "wave_id": actual_ids[idx], "side": side, "pivot_id": pid})
            # The canonical CH4 boundary is built from the preceding wave's end
            # observation. The next wave's start may carry a distinct source-row
            # alias for the same pivot. Require the boundary reference to match
            # the immutable ledger; retain the wave-side alias as corroboration.
            _allowed_refs = ledger_row.get("source_refs") if isinstance(ledger_row.get("source_refs"), list) else [ledger_row.get("source_ref")]
            _boundary_ref_known = any(_sha(expected.get("source_ref")) == _sha(ref) for ref in _allowed_refs)
            _wave_ref_known = any(_sha(actual.get("source_ref")) == _sha(ref) for ref in _allowed_refs)
            if not _boundary_ref_known:
                errors.append({"code": "CH5_CH4_BOUNDARY_SOURCE_REF_NOT_IN_IMMUTABLE_PIVOT_LEDGER", "wave_id": actual_ids[idx], "side": side, "pivot_id": pid})
            if not _wave_ref_known:
                errors.append({"code": "CH5_WAVE_SIDE_SOURCE_REF_NOT_IN_IMMUTABLE_PIVOT_LEDGER", "wave_id": actual_ids[idx], "side": side, "pivot_id": pid})
            if _num(ledger_row.get("price")) != actual.get("price") or str(ledger_row.get("timestamp")) != str(actual.get("timestamp")) or ledger_row.get("conflicting_observations"):
                errors.append({"code": "CH5_IMMUTABLE_PIVOT_VALUE_MISMATCH_OR_CONFLICTING_ALIAS", "pivot_id": pid,
                               "conflicts": deepcopy(ledger_row.get("conflicting_observations") or [])})
            ordered_pivots.append({"pivot_id": pid, "timestamp": actual["timestamp"], "price": actual["price"],
                                   "boundary_source_ref": deepcopy(expected.get("source_ref")),
                                   "wave_side_source_ref": deepcopy(actual["source_ref"]),
                                   "wave_id": actual_ids[idx], "side": side})
    if errors:
        return None, errors
    # Rebuild exact local window indexes so all three specialist engines consume
    # the identical ordered candidate and wave records without original-index drift.
    local_candidate = deepcopy(dict(raw))
    local_candidate["start_index"] = 0
    local_candidate["end_index"] = len(selected) - 1
    local_candidate["wave_ids"] = wave_ids
    pivot_payload = []
    for i, point in enumerate(boundary):
        pivot_payload.append({"pivot_id": str(point.get("pivot_id")), "timestamp": point.get("timestamp"),
                              "price": _num(point.get("price")), "source_ref": deepcopy(point.get("source_ref")),
                              "boundary_index": i})
    return {"candidate": local_candidate, "waves": deepcopy(selected), "pivot_ledger": pivot_payload}, []


def build_specialist_evidence(ch3_outputs: Mapping[str, Any], ch4_bridge: Mapping[str, Any], expected_cutoff: Any = None, csea_state: Mapping[str, Any] | None = None):
    base = {"engine": ENGINE, "source_pdf_sha256": EXPECTED_SOURCE_PDF_SHA256,
            "authority": "NONCERTIFYING_CH5_SPECIALIST_EVIDENCE_ONLY",
            "canonical_selection": "NONE", "structural_mutation_allowed": False,
            "progress_label_mutation_allowed": False, "compaction_allowed": False,
            "certification_authority": "NONE", "final_lock_permitted": False}
    if not isinstance(ch3_outputs, Mapping) or not isinstance(ch4_bridge, Mapping):
        return {**base, "status": "INVALID_INPUT", "candidate_count": 0, "candidates": [],
                "hard_blockers": ["CH5_BRIDGE_INPUT_NOT_OBJECT"], "certification_holds": []}
    try:
        construction_mod = _load("neowave_ch5_construction_fullstack_bridge", MODULES["construction"])
        conditional_mod = _load("neowave_ch5_conditional_fullstack_bridge", MODULES["conditional_impulse"])
        channeling_mod = _load("neowave_ch5_channeling_fullstack_bridge", MODULES["breaking_point_channeling"])
    except Exception as exc:
        return {**base, "status": "ENGINE_LOAD_FAILED", "candidate_count": 0, "candidates": [],
                "hard_blockers": ["CH5_SPECIALIST_ENGINE_LOAD_FAILED"], "certification_holds": [],
                "error": f"{type(exc).__name__}: {exc}"}
    for module in (construction_mod, conditional_mod, channeling_mod):
        if getattr(module, "SOURCE_PDF_SHA256", None) != EXPECTED_SOURCE_PDF_SHA256:
            return {**base, "status": "SOURCE_AUTHORITY_MISMATCH", "candidate_count": 0, "candidates": [],
                    "hard_blockers": ["CH5_SPECIALIST_SOURCE_PDF_HASH_MISMATCH"], "certification_holds": []}

    results, hard_blockers, holds, timeframe_meta = [], [], [], {}
    upstream_rejections = ch4_bridge.get("rejected") or []
    if not isinstance(upstream_rejections, (list, tuple)):
        upstream_rejections = [{"code":"CH5_CH4_REJECTION_LEDGER_NOT_SEQUENCE"}]
    for index, item in enumerate(upstream_rejections):
        holds.append({"code":"CH4_UPSTREAM_CANDIDATE_REJECTED","upstream_index":index,
                      "upstream_rejection":deepcopy(item),"status":"BRANCH_REJECTED_UPSTREAM"})
    raw_bridge_candidates = ch4_bridge.get("candidates")
    if raw_bridge_candidates is None:
        bridge_candidates = []
    elif isinstance(raw_bridge_candidates, Mapping):
        bridge_candidates = [raw_bridge_candidates]
    elif isinstance(raw_bridge_candidates, (list, tuple)):
        bridge_candidates = list(raw_bridge_candidates)
    else:
        bridge_candidates = [raw_bridge_candidates]
    malformed_bridge_count = 0
    for index, candidate in enumerate(bridge_candidates):
        if not isinstance(candidate, Mapping):
            malformed_bridge_count += 1
            holds.append({"code":"CH5_CH4_BRIDGE_CANDIDATE_NOT_OBJECT","input_index":index,
                          "candidate_type":type(candidate).__name__,"status":"BRANCH_REJECTED_AT_CH5_BRIDGE"})
    bridge_candidates = [x for x in bridge_candidates if isinstance(x, Mapping)]
    if not bridge_candidates and not holds:
        holds.append({"code": "CH5_NO_UPSTREAM_CH3_CH4_CANDIDATES"})
    for candidate in bridge_candidates:
        provenance = candidate.get("ch3_handoff_provenance")
        timeframe = str(provenance.get("timeframe")) if isinstance(provenance, Mapping) else ""
        payload = ch3_outputs.get(timeframe)
        if not timeframe or not isinstance(payload, Mapping):
            hard_blockers.append(f"CH5_CH3_TIMEFRAME_PAYLOAD_MISSING:{timeframe or 'UNKNOWN'}")
            continue
        if expected_cutoff is not None:
            actual_cutoff = _instant(payload.get("as_of"))
            expected_cutoff_instant = _instant(expected_cutoff)
            if actual_cutoff is None or expected_cutoff_instant is None or actual_cutoff != expected_cutoff_instant:
                hard_blockers.append(f"CH5_IMMUTABLE_CUTOFF_MISMATCH:{timeframe}")
                holds.append({"candidate_id": candidate.get("candidate_id"), "timeframe": timeframe,
                              "status": "BLOCKED_CUTOFF_MISMATCH", "expected_cutoff": str(expected_cutoff),
                              "actual_cutoff": payload.get("as_of")})
                continue
        ledger, ledger_errors = _validate_ledger(payload, timeframe)
        if ledger_errors:
            hard_blockers.extend(f"{x['code']}:{timeframe}" for x in ledger_errors)
            holds.append({"candidate_id": candidate.get("candidate_id"), "timeframe": timeframe,
                          "status": "BLOCKED_IMMUTABLE_LEDGER", "details": ledger_errors})
            continue
        raw, raw_provenance, raw_error = _find_raw_candidate(payload, candidate, timeframe)
        if raw_error:
            hard_blockers.append(f"{raw_error}:{candidate.get('candidate_id')}")
            continue
        provenance = raw_provenance
        prepared_hash = provenance.get("prepared_input_sha256") if isinstance(provenance, Mapping) else None
        if provenance.get("source_handoff_sha256") != _sha({
            "dotted": payload.get("chapter4_grouping_handoff") or {},
            "standard_scan": payload.get("chapter4_standard_series_scan") or {},
        }):
            hard_blockers.append(f"CH5_CH4_HANDOFF_HASH_MISMATCH:{candidate.get('candidate_id')}")
            continue
        if prepared_hash not in (None, "") and payload.get("prepared_input_sha256") != prepared_hash:
            hard_blockers.append(f"CH5_PREPARED_INPUT_HASH_MISMATCH:{candidate.get('candidate_id')}")
            continue
        selected, pivot_errors = _validate_candidate_pivots(raw, ledger, payload.get("as_of"))
        if pivot_errors:
            hard_blockers.extend(f"{x['code']}:{candidate.get('candidate_id')}" for x in pivot_errors)
            holds.append({"candidate_id": candidate.get("candidate_id"), "timeframe": timeframe,
                          "status": "BLOCKED_PIVOT_LINEAGE", "details": pivot_errors})
            continue

        local_candidate = selected["candidate"]
        local_waves = selected["waves"]
        source_candidate_hash = _sha(raw)
        csea_alternative_set = None
        if isinstance(csea_state, Mapping):
            csea_rows = csea_state.get("pattern_candidates")
            if not isinstance(csea_rows, list):
                hard_blockers.append(f"CH5_CSEA_CANDIDATE_LEDGER_MISSING:{candidate.get('candidate_id')}")
                continue
            expected_wave_ids = [str(x) for x in (raw.get("wave_ids") or [])]
            csea_matches = []
            for csea_row in csea_rows:
                if not isinstance(csea_row, Mapping):
                    continue
                csea_env = csea_row.get("csea_candidate_evidence_envelope")
                csea_env_sha = csea_row.get("csea_candidate_evidence_envelope_sha256")
                if (not isinstance(csea_env, Mapping) or _sha(csea_env) != csea_env_sha
                        or csea_env.get("timeframe") != timeframe
                        or csea_env.get("ordered_source_wave_ids") != expected_wave_ids):
                    continue
                csea_matches.append({"candidate_id": csea_row.get("candidate_id"),
                                     "pattern_family": csea_row.get("pattern_family"),
                                     "evidence_envelope": deepcopy(dict(csea_env)),
                                     "evidence_envelope_sha256": csea_env_sha})
            if not csea_matches:
                hard_blockers.append(f"CH5_CSEA_EXACT_SOURCE_WINDOW_NOT_FOUND:{candidate.get('candidate_id')}")
                continue
            csea_matches.sort(key=lambda x: (str(x.get("pattern_family") or ""), str(x.get("evidence_envelope_sha256") or "")))
            csea_alternative_set = {"schema": "CH5_CSEA_ALTERNATIVE_SET_ENVELOPE_V1",
                "timeframe": timeframe, "ordered_source_wave_ids": expected_wave_ids,
                "alternatives": csea_matches, "alternative_count": len(csea_matches),
                "selection": "NONE_ALL_ALTERNATIVES_RETAINED"}
            csea_alternative_set["envelope_sha256"] = _sha(csea_alternative_set)
        pivot_ledger_hash = _sha(selected["pivot_ledger"])
        immutable_identity = {
            "timeframe": timeframe,
            "as_of": payload.get("as_of"),
            "prepared_input_sha256": prepared_hash,
            "ch3_source_snapshot_sha256": payload.get("source_snapshot_sha256"),
            "ch3_wave_ledger_sha256": ledger["wave_ledger_sha256"],
            "ch3_pivot_ledger_sha256": ledger["pivot_ledger_sha256"],
            "ch4_source_candidate_id": raw.get("candidate_id"),
            "ch4_source_candidate_sha256": source_candidate_hash,
            "ordered_wave_ids": list(raw.get("wave_ids") or []),
            "pivot_ledger": selected["pivot_ledger"],
            "pivot_ledger_sha256": pivot_ledger_hash,
        }
        identity_sha256 = _sha(immutable_identity)
        ch4_single = {"candidates": [local_candidate]}
        construction = construction_mod.build_ch5_construction_handoff(local_waves, ch4_single)
        cond = conditional_mod.build_ch5_conditional_impulse_audit(local_waves, ch4_single, construction)
        channel = channeling_mod.build_ch5_breaking_point_channeling_audit(local_waves, ch4_single, construction)

        expected_local_candidate_hash = _sha(local_candidate)
        def _one(output: Mapping[str, Any], label: str):
            rows = [x for x in (output.get("candidates") or []) if isinstance(x, Mapping)
                    and isinstance(x.get("source_ch4_candidate"), Mapping)
                    and _sha(x.get("source_ch4_candidate")) == expected_local_candidate_hash]
            if len(rows) == 1:
                if str(rows[0].get("candidate_id")) != str(raw.get("candidate_id")):
                    return None, f"{label}_CANDIDATE_ID_ASSERTION_MISMATCH"
                return rows[0], None
            return None, f"{label}_SOURCE_ENVELOPE_BINDING_COUNT_{len(rows)}"

        c_row, c_err = _one(construction, "CONSTRUCTION")
        i_row, i_err = _one(cond, "CONDITIONAL_IMPULSE")
        b_row, b_err = _one(channel, "BREAKING_POINT_CHANNELING")
        impulse_class = str(raw.get("structure_series_name") or "").upper() in {"IMPULSION", "TERMINAL"}
        for error in (c_err, i_err if impulse_class else None, b_err if impulse_class else None):
            if error:
                hard_blockers.append(f"{error}:{candidate.get('candidate_id')}")
        if c_row is None:
            holds.append({"candidate_id": candidate.get("candidate_id"), "status": "CONSTRUCTION_BINDING_MISSING"})
            continue
        for label, specialist_row, specialist_output, applicable in (("CONSTRUCTION", c_row, construction, True),
                                                                       ("CONDITIONAL_IMPULSE", i_row, cond, impulse_class),
                                                                       ("BREAKING_POINT_CHANNELING", b_row, channel, impulse_class)):
            if not applicable:
                continue
            if not isinstance(specialist_row.get("source_ch4_candidate"), Mapping) or _sha(specialist_row.get("source_ch4_candidate")) != expected_local_candidate_hash:
                hard_blockers.append(f"{label}_SOURCE_CANDIDATE_HASH_MISMATCH:{candidate.get('candidate_id')}")
            if specialist_output.get("source_pdf_sha256") != EXPECTED_SOURCE_PDF_SHA256:
                hard_blockers.append(f"{label}_SOURCE_PDF_HASH_MISMATCH:{candidate.get('candidate_id')}")
        if impulse_class and (i_row is None or b_row is None):
            holds.append({"candidate_id": candidate.get("candidate_id"), "status": "IMPULSE_SPECIALIST_BINDING_MISSING"})
            continue
        if not impulse_class:
            # Both impulse-only specialist modules were invoked with this single
            # candidate; their empty result is expected and represented explicitly.
            i_row = {"candidate_id": raw.get("candidate_id"), "status": "NOT_APPLICABLE_BY_STRUCTURE_SERIES",
                     "engine_invoked": True, "input_candidate_sha256": expected_local_candidate_hash,
                     "engine_output_status": cond.get("status"),
                     "authority": getattr(conditional_mod, "AUTHORITY", "NONE")}
            b_row = {"candidate_id": raw.get("candidate_id"), "status": "NOT_APPLICABLE_BY_STRUCTURE_SERIES",
                     "engine_invoked": True, "input_candidate_sha256": expected_local_candidate_hash,
                     "engine_output_status": channel.get("status"),
                     "authority": getattr(channeling_mod, "AUTHORITY", "NONE")}

        engine_replay = {
            "construction_engine": construction.get("engine_version"),
            "conditional_engine": cond.get("engine_version"),
            "channeling_engine": channel.get("engine_version"),
            "source_pdf_sha256s": [construction.get("source_pdf_sha256"), cond.get("source_pdf_sha256"), channel.get("source_pdf_sha256")],
            "all_three_engines_invoked": True,
        }
        # Seal the complete source lineage, not just the CH5-local digest. The
        # CH3 snapshot is independently checked above; CH4 is resolved by exact
        # candidate ID and raw-record digest; CH5 binds its immutable pivot and
        # specialist replay bundle. This is content integrity, not a signature.
        ch3_handoff_provenance = deepcopy(dict(provenance))
        ch3_identity = {
            "timeframe": timeframe,
            "as_of": payload.get("as_of"),
            "prepared_input_sha256": prepared_hash,
            "source_snapshot_sha256": payload.get("source_snapshot_sha256"),
            "wave_ledger_sha256": ledger["wave_ledger_sha256"],
            "pivot_ledger_sha256": ledger["pivot_ledger_sha256"],
            "csea_alternative_set_envelope": deepcopy(csea_alternative_set),
            "csea_alternative_set_envelope_sha256": csea_alternative_set.get("envelope_sha256") if isinstance(csea_alternative_set, Mapping) else None,
            "handoff_provenance": ch3_handoff_provenance,
            "handoff_provenance_sha256": _sha(ch3_handoff_provenance),
        }
        ch4_identity = {
            "source_candidate_id": raw.get("candidate_id"),
            "source_candidate_sha256": source_candidate_hash,
            "source_handoff_sha256": provenance.get("source_handoff_sha256"),
            "ordered_wave_ids": list(raw.get("wave_ids") or []),
            "structure_series_name": raw.get("structure_series_name"),
            # The ordered source Structure labels are part of the CH3-CH5
            # composite hash so Chapter 7 compaction cannot map a caller-edited
            # sequence or an id-only alias.
            "structure_labels": list(raw.get("observed_group_labels") or raw.get("structure_labels") or []),
            "pivot_ledger_sha256": pivot_ledger_hash,
        }
        specialist_bundle = {
            "construction": deepcopy(dict(c_row)),
            "conditional_impulse": deepcopy(dict(i_row)),
            "breaking_point_channeling": deepcopy(dict(b_row)),
            "engine_replay": engine_replay,
        }
        ch5_identity = {
            "immutable_identity_sha256": identity_sha256,
            "specialist_bundle_sha256": _sha(specialist_bundle),
            "source_pdf_sha256": EXPECTED_SOURCE_PDF_SHA256,
        }
        ch3_ch4_ch5_identity = {
            "schema": "NEOWAVE_CH3_CH4_CH5_IMMUTABLE_CANDIDATE_IDENTITY_V1",
            "candidate_id": candidate.get("candidate_id"),
            "timeframe": timeframe,
            "ch3": ch3_identity,
            "ch4": ch4_identity,
            "ch5": ch5_identity,
            "authority": "CONTENT_BOUND_LINEAGE_NOT_PROVIDER_AUTHENTICATED",
        }
        ch3_ch4_ch5_identity_sha256 = _sha(ch3_ch4_ch5_identity)
        result = {
            "candidate_id": candidate.get("candidate_id"),
            "source_candidate_id": raw.get("candidate_id"),
            "timeframe": timeframe,
            "structure_series_name": raw.get("structure_series_name"),
            "ch3_handoff_provenance": ch3_handoff_provenance,
            "immutable_identity": immutable_identity,
            "immutable_identity_sha256": identity_sha256,
            "ch3_ch4_ch5_candidate_identity": ch3_ch4_ch5_identity,
            "ch3_ch4_ch5_candidate_identity_sha256": ch3_ch4_ch5_identity_sha256,
            "candidate_and_pivot_lineage_verified": True,
            "csea_alternative_set_envelope": deepcopy(csea_alternative_set),
            "csea_alternative_set_envelope_sha256": csea_alternative_set.get("envelope_sha256") if isinstance(csea_alternative_set, Mapping) else None,
            **specialist_bundle,
            "authority": "NONCERTIFYING_CH5_SPECIALIST_EVIDENCE_ONLY",
            "structural_mutation_allowed": False,
            "canonical_selection": "NONE",
        }
        results.append(result)
        timeframe_meta.setdefault(timeframe, {"candidate_ids": [], "wave_ledger_sha256": ledger["wave_ledger_sha256"],
                                                "pivot_ledger_sha256": ledger["pivot_ledger_sha256"]})
        timeframe_meta[timeframe]["candidate_ids"].append(candidate.get("candidate_id"))

    if hard_blockers:
        status = "BLOCKED_LINEAGE_OR_ENGINE_BINDING"
    elif holds:
        status = "PARTIAL_EVIDENCE_BINDING"
    elif results:
        status = "SPECIALIST_EVIDENCE_BOUND_NONCERTIFYING"
    else:
        status = "NO_VALID_SPECIALIST_EVIDENCE"
    return {**base, "status": status, "candidate_count": len(results), "candidates": results,
            "hard_blockers": sorted(set(hard_blockers)), "certification_holds": holds,
            "timeframes": timeframe_meta, "rejected": deepcopy(holds),
            "input_candidate_count": len(bridge_candidates) + len(upstream_rejections) + malformed_bridge_count,
            "bound_candidate_count": len(results),
            "unbound_candidate_count": max(0, len(bridge_candidates) - len(results)) + len(upstream_rejections) + malformed_bridge_count,
            "upstream_rejection_count": len(upstream_rejections),
            "malformed_bridge_candidate_count": malformed_bridge_count,
            "candidate_branch_policy": "ALL_CH3_CH4_BRANCHES_RETAINED; EXACT_DUPLICATES_ONLY_MERGED_UPSTREAM; NO_CANONICAL_SELECTION; UNBOUND_BRANCHES_RECORDED_AS_HOLDS",
            "lineage_policy": "ONE_CH3_TIMEFRAME_WAVE_LEDGER_AND_BOUNDARY_PIVOT_LEDGER_PER_CH4_CANDIDATE; CH3_TO_CH5_ENGINE_REPLAY_FROM_SAME_IMMUTABLE_ROWS",
            "engine_invocation_policy": "CONSTRUCTION_ALWAYS; CONDITIONAL_IMPULSE_AND_BREAKING_POINT_CHANNELING_INVOKED_FOR_EVERY_CANDIDATE; NON_IMPULSE_RESULTS_EXPLICITLY_NOT_APPLICABLE",
            "canonical_selection": "NONE", "structural_mutation_allowed": False,
            "final_lock_permitted": False, "certification_authority": "NONE"}
