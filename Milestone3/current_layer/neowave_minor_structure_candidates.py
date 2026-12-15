"""Read-only minor-degree corrective-structure candidate generation/adjudication.

This engine proposes hypotheses from fresh, connected SDE L1 monowaves. It does
not certify NEoWave labels, infer absent nested structure, or mutate canonical
parent/child identity. Geometry screens are candidate filters only; Chapter 3–12
and CH8 remain the certification authority.
"""
from __future__ import annotations

from datetime import datetime, timezone
from itertools import combinations
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import sys
from typing import Any, Mapping, Sequence

try:
    from current_neowave_extensions_engine import symmetrical_screen as _governed_symmetrical_screen
except Exception:
    try:
        from .current_neowave_extensions_engine import symmetrical_screen as _governed_symmetrical_screen
    except Exception:
        _governed_symmetrical_screen = None

try:
    from exchange_sessions import forecast_window as _forecast_window
except Exception:
    _session_path = Path(__file__).with_name("exchange_sessions.py")
    _session_spec = importlib.util.spec_from_file_location("neowave_minor_exchange_sessions", _session_path)
    if _session_spec is None or _session_spec.loader is None:
        _forecast_window = None
    else:
        _session_module = importlib.util.module_from_spec(_session_spec)
        sys.modules["neowave_minor_exchange_sessions"] = _session_module
        _session_spec.loader.exec_module(_session_module)
        _forecast_window = _session_module.forecast_window

ENGINE_VERSION = "NEOWAVE-MINOR-STRUCTURE-CANDIDATES-2.0-CH3-TRACE-BOUNDED-RECURSIVE-AUDIT"
PATTERN_TEMPLATES = [
    ("ZIGZAG", "A-B-C", ["A", "B", "C"], 3),
    ("FLAT", "A-B-C", ["A", "B", "C"], 3),
    ("DOUBLE_CORRECTION", "W-X-Y", ["W", "X", "Y"], 3),
    ("TRIPLE_CORRECTION", "W-X-Y-X-Z", ["W", "X", "Y", "X", "Z"], 5),
    ("TRIANGLE", "A-B-C-D-E", ["A", "B", "C", "D", "E"], 5),
    ("DIAMETRIC", "A-B-C-D-E-F-G", ["A", "B", "C", "D", "E", "F", "G"], 7),
    ("SYMMETRICAL", "A-B-C-D-E-F-G-H-I", list("ABCDEFGHI"), 9),
]
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY"
STRUCTURAL_MUTATION_ALLOWED = False


def _parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        raw = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            # Naive exchange stamps in this runtime are IST.
            from zoneinfo import ZoneInfo
            parsed = parsed.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def _num(value: Any) -> float | None:
    try:
        out = float(value)
        return out if math.isfinite(out) else None
    except Exception:
        return None


def _ep(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    price = _num(raw.get("price", raw.get("value")))
    stamp = raw.get("timestamp") or raw.get("date") or raw.get("time")
    if price is None or _parse_ts(stamp) is None:
        return None
    return {**dict(raw), "price": price, "timestamp": str(stamp)}


def _derived_direction(start: Mapping[str, Any], end: Mapping[str, Any]) -> str:
    delta = float(end["price"]) - float(start["price"])
    return "UP" if delta > 0 else "DOWN" if delta < 0 else "FLAT"


def _connected(a: Mapping[str, Any], b: Mapping[str, Any], tolerance: float = 0.01) -> bool:
    ta, tb = _parse_ts(a.get("timestamp")), _parse_ts(b.get("timestamp"))
    pa, pb = _num(a.get("price")), _num(b.get("price"))
    return bool(ta and tb and ta == tb and pa is not None and pb is not None and abs(pa - pb) <= tolerance)


def _normalize_trace(trace: Mapping[str, Any], cutoff: datetime | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return most-recent connected completed/developing monowave chain and trace errors."""
    errors: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    for raw in trace.get("completed_monowaves") or []:
        if not isinstance(raw, Mapping):
            continue
        a, b = _ep(raw.get("start")), _ep(raw.get("end"))
        if not a or not b:
            errors.append({"code": "INVALID_COMPLETED_SWING_ENDPOINT", "source_id": raw.get("source_id")})
            continue
        ta, tb = _parse_ts(a["timestamp"]), _parse_ts(b["timestamp"])
        if not ta or not tb or tb < ta or (cutoff and tb > cutoff):
            errors.append({"code": "COMPLETED_SWING_OUTSIDE_IMMUTABLE_CUTOFF", "source_id": raw.get("source_id"), "start": a, "end": b})
            continue
        derived = _derived_direction(a, b)
        declared = str(raw.get("direction") or derived).upper()
        records.append({"source_id": str(raw.get("source_id") or ""), "start": a, "end": b,
                        "direction": derived, "declared_direction": declared,
                        "state": "COMPLETED_MONOWAVE_CANDIDATE", "developing": False,
                        "confirmation_state": str(raw.get("confirmation_state") or "UNKNOWN").upper(),
                        "source_degree": raw.get("degree_candidate") or raw.get("source_degree"),
                        "source_timeframe": trace.get("source_timeframe"),
                        "source_sde_level": trace.get("source_sde_level"),
                        "is_x_wave": bool(raw.get("is_x_wave"))})
        if declared != derived:
            errors.append({"code": "DECLARED_DIRECTION_DIFFERS_FROM_ENDPOINT_GEOMETRY", "source_id": raw.get("source_id"),
                           "declared_direction": declared, "derived_direction": derived})
    for raw in trace.get("developing_monowave_candidates") or []:
        if not isinstance(raw, Mapping):
            continue
        a, b = _ep(raw.get("start")), _ep(raw.get("current_extreme") or raw.get("end"))
        if not a or not b:
            errors.append({"code": "INVALID_DEVELOPING_SWING_ENDPOINT", "source_id": raw.get("source_id")})
            continue
        ta, tb = _parse_ts(a["timestamp"]), _parse_ts(b["timestamp"])
        if not ta or not tb or tb < ta or (cutoff and tb > cutoff):
            errors.append({"code": "DEVELOPING_SWING_OUTSIDE_IMMUTABLE_CUTOFF", "source_id": raw.get("source_id"), "start": a, "end": b})
            continue
        derived = _derived_direction(a, b)
        declared = str(raw.get("direction") or derived).upper()
        records.append({"source_id": str(raw.get("source_id") or ""), "start": a, "end": b,
                        "direction": derived, "declared_direction": declared,
                        "state": "DEVELOPING_MONOWAVE_CANDIDATE", "developing": True,
                        "confirmation_state": str(raw.get("confirmation_state") or "UNCONFIRMED").upper(),
                        "source_degree": raw.get("degree_candidate") or raw.get("source_degree"),
                        "source_timeframe": trace.get("source_timeframe"),
                        "source_sde_level": trace.get("source_sde_level"),
                        "is_x_wave": bool(raw.get("is_x_wave"))})
        if declared != derived:
            errors.append({"code": "DEVELOPING_DIRECTION_DIFFERS_FROM_ENDPOINT_GEOMETRY", "source_id": raw.get("source_id"),
                           "declared_direction": declared, "derived_direction": derived})
    records.sort(key=lambda x: (_parse_ts(x["start"]["timestamp"]) or datetime.min.replace(tzinfo=timezone.utc),
                                _parse_ts(x["end"]["timestamp"]) or datetime.min.replace(tzinfo=timezone.utc)))
    # Cut to the latest fully connected suffix. Earlier unrelated movements are
    # not spliced into a single pattern just because they share timeframe tags.
    if not records:
        return [], errors
    chain = [records[-1]]
    for record in reversed(records[:-1]):
        if _connected(record["end"], chain[0]["start"]):
            chain.insert(0, record)
        elif _parse_ts(record["end"]["timestamp"]) <= _parse_ts(chain[0]["start"]["timestamp"]):
            break
        else:
            errors.append({"code": "NONCONTIGUOUS_CURRENT_SWING_CHAIN", "left_source_id": record.get("source_id"),
                           "right_source_id": chain[0].get("source_id"), "left_end": record["end"], "right_start": chain[0]["start"]})
            break
    return chain[-12:], errors


def _aggregate_group(group: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Collapse a contiguous raw-swing group to observed boundary geometry only."""
    first, last = group[0], group[-1]
    start, end = dict(first["start"]), dict(last["end"])
    direction = _derived_direction(start, end)
    return {
        "direction": direction, "start": start, "end": end,
        "source_ids": [str(x.get("source_id") or "UNASSIGNED") for x in group],
        "constituent_swings": [{"source_id": str(x.get("source_id") or "UNASSIGNED"),
                                "direction": x.get("direction"), "state": x.get("state"),
                                "start": dict(x["start"]), "end": dict(x["end"])} for x in group],
        "swing_count": len(group),
        "internal_direction_sequence": [str(x.get("direction") or "UNKNOWN") for x in group],
        "developing": any(bool(x.get("developing")) for x in group),
        "contains_x_wave": any(bool(x.get("is_x_wave")) for x in group),
        "state": "GROUPED_RAW_SDE_SWING_CANDIDATE",
    }


def _partition_groups(seq: Sequence[Mapping[str, Any]], group_count: int) -> list[list[dict[str, Any]]]:
    """Return all contiguous non-empty partitions of seq into group_count legs."""
    if group_count < 1 or len(seq) < group_count:
        return []
    out = []
    for cuts in combinations(range(1, len(seq)), group_count - 1):
        points = (0, *cuts, len(seq))
        out.append([_aggregate_group(seq[points[i]:points[i + 1]]) for i in range(group_count)])
    return out


def _wave_row(label: str, group: Mapping[str, Any]) -> dict[str, Any]:
    ids = list(group.get("source_ids") or [])
    return {"label": label,
            "source_monowave_id": ids[0] if len(ids) == 1 else None,
            "constituent_monowave_ids": ids,
            "constituent_swing_count": int(group.get("swing_count") or len(ids)),
            "internal_direction_sequence": list(group.get("internal_direction_sequence") or []),
            "direction": group.get("direction"),
            "state": group.get("state"), "start": dict(group["start"]), "end": dict(group["end"]),
            "nested_subdivision_evidence": "GROUPED_L1_MONOWAVES_ONLY; LOWER-DEGREE_POLYWAVE_VALIDATION_NOT_SUPPLIED",
            "constituent_swings": list(group.get("constituent_swings") or []),
            "contains_x_wave": bool(group.get("contains_x_wave"))}


_NESTED_TEMPLATE_CATALOGUE = [
    {"family": "ZIGZAG", "display_form": "A-B-C"},
    {"family": "FLAT", "display_form": "A-B-C"},
    {"family": "DOUBLE_CORRECTION", "display_form": "W-X-Y"},
    {"family": "TRIPLE_CORRECTION", "display_form": "W-X-Y-X-Z"},
    {"family": "TRIANGLE", "display_form": "A-B-C-D-E"},
    {"family": "DIAMETRIC", "display_form": "A-B-C-D-E-F-G"},
    {"family": "SYMMETRICAL", "display_form": "A-B-C-D-E-F-G-H-I"},
]


def _nested_hypothesis_audit(candidate_id: str, family: str, waves: Sequence[Mapping[str, Any]], *,
                             _depth: int = 1, _max_depth: int = 2,
                             _budget: dict[str, Any] | None = None) -> dict[str, Any]:
    """Enumerate subordinate templates when constituent swings actually support it.

    A parent wave with fewer raw constituent swings than the child template needs
    receives an explicit NOT_GENERATED record. Geometry-compatible nested rows
    remain underdetermined until lower-level CH3-CH12/CH8 adjudication is supplied.
    """
    templates = [
        ("ZIGZAG", "A-B-C", ["A", "B", "C"], 3),
        ("FLAT", "A-B-C", ["A", "B", "C"], 3),
        ("DOUBLE_CORRECTION", "W-X-Y", ["W", "X", "Y"], 3),
        ("TRIPLE_CORRECTION", "W-X-Y-X-Z", ["W", "X", "Y", "X", "Z"], 5),
        ("TRIANGLE", "A-B-C-D-E", ["A", "B", "C", "D", "E"], 5),
        ("DIAMETRIC", "A-B-C-D-E-F-G", ["A", "B", "C", "D", "E", "F", "G"], 7),
        ("SYMMETRICAL", "A-B-C-D-E-F-G-H-I", list("ABCDEFGHI"), 9),
    ]
    # Recursive search is deliberately bounded. The usual audit remains one
    # level deep for the full candidate registry; only a small leading shortlist
    # is expanded deeper after relative ranking. This preserves an auditable
    # candidate graph without an exponential/unbounded expansion.
    if _budget is None:
        _budget = {"limit": 48, "used": 0, "skipped": 0}
    slots = []
    for wave in waves:
        label = str(wave.get("label") or "?")
        raw_children = [x for x in (wave.get("constituent_swings") or []) if isinstance(x, Mapping)]
        generated_nested: list[dict[str, Any]] = []
        pending: list[dict[str, Any]] = []
        excluded_nested_by_cap = 0
        for child_family, child_form, labels, group_count in templates:
            if len(raw_children) < group_count:
                pending.append({
                    "parent_candidate_id": candidate_id,
                    "parent_wave_label": label,
                    "family": child_family,
                    "display_form": child_form,
                    "status": "NOT_GENERATED_INSUFFICIENT_CONNECTED_SWINGS",
                    "available_connected_child_swings": len(raw_children),
                    "required_group_count": group_count,
                    "certifying": False,
                })
                continue
            partitions = _partition_groups(raw_children, group_count)
            # Candidate cap applies independently inside each parent-wave template.
            excluded_nested_by_cap += max(0, len(partitions) - 12)
            eligible_partitions = partitions[:12]
            if _depth > 1:
                available_budget = max(0, int(_budget.get("limit", 48)) - int(_budget.get("used", 0)))
                if len(eligible_partitions) > available_budget:
                    _budget["skipped"] = int(_budget.get("skipped", 0)) + len(eligible_partitions) - available_budget
                    eligible_partitions = eligible_partitions[:available_budget]
            for partition_index, groups in enumerate(eligible_partitions, start=1):
                if child_family in {"ZIGZAG", "FLAT"}:
                    geometry = _screen_abc(groups, child_family)
                elif child_family in {"DOUBLE_CORRECTION", "TRIPLE_CORRECTION"}:
                    geometry = _screen_complex(groups, "WXY" if child_family == "DOUBLE_CORRECTION" else "WXYXZ")
                elif child_family == "TRIANGLE":
                    geometry = _screen_triangle(groups)
                elif child_family == "DIAMETRIC":
                    geometry = _screen_diametric(groups)
                else:
                    geometry = _screen_symmetrical(groups, trend_direction=None)
                stable = json.dumps({
                    "parent_candidate_id": candidate_id, "parent_wave_label": label,
                    "family": child_family,
                    "partition": [int(x.get("swing_count") or 1) for x in groups],
                    "wave_endpoints": [(x.get("start"), x.get("end")) for x in groups],
                }, sort_keys=True, default=str, separators=(",", ":"))
                nested_id = "NESTED-" + hashlib.sha256(stable.encode()).hexdigest()[:12].upper()
                geometry_status = str(geometry.get("status") or "UNKNOWN")
                if geometry_status.startswith("FAIL"):
                    adjudication = "REJECTED_GEOMETRY"
                elif child_family == "TRIANGLE":
                    adjudication = "UNDERDETERMINED_CH8_TRIANGLE_VALIDATION_REQUIRED"
                elif child_family == "DIAMETRIC":
                    adjudication = "UNDERDETERMINED_DIAMETRIC_RULE_ADJUDICATION_REQUIRED"
                elif child_family == "SYMMETRICAL":
                    adjudication = "UNDERDETERMINED_SYMMETRICAL_RULE_ADJUDICATION_REQUIRED"
                elif child_family in {"DOUBLE_CORRECTION", "TRIPLE_CORRECTION"}:
                    adjudication = "UNDERDETERMINED_MISSING_NESTED_POLYWAVES"
                else:
                    adjudication = "UNDERDETERMINED_NESTED_SUBDIVISION_REQUIRED"
                nested_row = {
                    "candidate_id": nested_id,
                    "parent_candidate_id": candidate_id,
                    "parent_wave_label": label,
                    "depth": 2,
                    "pattern_family": child_family,
                    "display_form": child_form,
                    "partition_swing_counts": [int(x.get("swing_count") or 1) for x in groups],
                    "waves": [_wave_row(wave_label, group) for wave_label, group in zip(labels, groups)],
                    "geometry_audit": geometry,
                    "adjudication": {
                        "status": adjudication,
                        "certifying": False,
                        "missing_evidence": ["LOWER_DEGREE_SUBDIVISIONS", "CH3_CH12_RULE_ADJUDICATION", "PARENT_DEGREE_ASSIGNMENT"] +
                            (["CH8_COMPLEX_CONSTRUCTION_VALIDATION"] if child_family in {"DOUBLE_CORRECTION", "TRIPLE_CORRECTION", "TRIANGLE", "DIAMETRIC", "SYMMETRICAL"} else []),
                    },
                    "state": "NESTED_CANDIDATE_ONLY_NOT_CERTIFIED",
                    "authority": AUTHORITY,
                    "structural_mutation_allowed": False,
                }
                if _depth > 1:
                    _budget["used"] = int(_budget.get("used", 0)) + 1
                # Re-aggregate the actual constituents of each nested leg at the
                # next level. Never manufacture child swings; if a parent leg
                # has fewer than the required connected operands, the nested
                # audit reports NOT_GENERATED explicitly.
                has_deeper_evidence = any(
                    len([x for x in (w.get("constituent_swings") or []) if isinstance(x, Mapping)]) >= 3
                    for w in nested_row["waves"]
                )
                if (_depth + 1 < _max_depth and adjudication != "REJECTED_GEOMETRY"
                        and has_deeper_evidence
                        and int(_budget.get("used", 0)) < int(_budget.get("limit", 48))):
                    nested_row["nested_hypothesis_audit"] = _nested_hypothesis_audit(
                        nested_id, child_family, nested_row["waves"],
                        _depth=_depth + 1, _max_depth=_max_depth, _budget=_budget)
                elif _depth + 1 < _max_depth and has_deeper_evidence:
                    nested_row["recursive_expansion_status"] = "NOT_EXPANDED_RECURSIVE_NODE_BUDGET_REACHED"
                else:
                    nested_row["recursive_expansion_status"] = (
                        "MAX_DEPTH_REACHED" if _depth + 1 >= _max_depth else
                        "NOT_GENERATED_INSUFFICIENT_CONNECTED_CHILD_SWINGS")
                generated_nested.append(nested_row)
        statuses = [str(x.get("adjudication", {}).get("status") or "") for x in generated_nested]
        slots.append({
            "parent_wave_label": label,
            "parent_wave_direction": wave.get("direction"),
            "parent_wave_source_ids": list(wave.get("constituent_monowave_ids") or []),
            "available_connected_child_swings": len(raw_children),
            "status": "NESTED_CANDIDATES_GENERATED" if generated_nested else "LOWER_DEGREE_TRACE_TOO_SHORT",
            "generated_candidate_count": len(generated_nested),
            "underdetermined_count": sum(x.startswith("UNDERDETERMINED") for x in statuses),
            "rejected_geometry_count": sum(x == "REJECTED_GEOMETRY" for x in statuses),
            "candidate_alternatives": generated_nested,
            "not_generated_templates": pending,
            "candidate_cap_per_nested_family": 12,
            "nested_candidate_excluded_by_cap_count": excluded_nested_by_cap,
        })
    total = sum(int(x.get("generated_candidate_count") or 0) for x in slots)
    under = sum(int(x.get("underdetermined_count") or 0) for x in slots)
    rejected = sum(int(x.get("rejected_geometry_count") or 0) for x in slots)
    _observed_depths = [_depth + 1]
    for _slot in slots:
        for _child in (_slot.get("candidate_alternatives") or []):
            _child_audit = _child.get("nested_hypothesis_audit") if isinstance(_child, Mapping) else None
            if isinstance(_child_audit, Mapping):
                _observed_depths.append(int(_child_audit.get("maximum_candidate_depth_reached") or _depth + 1))
    _max_depth_reached = max(_observed_depths)
    return {
        "status": "NESTED_CANDIDATES_GENERATED" if total else "NESTED_ALTERNATIVES_PENDING_CHILD_TRACE",
        "recursion_depth": _max_depth_reached,
        "maximum_candidate_depth_reached": _max_depth_reached,
        "maximum_recursion_depth": _max_depth,
        "recursive_node_budget": int(_budget.get("limit", 48)),
        "recursive_nodes_used": int(_budget.get("used", 0)),
        "recursive_nodes_skipped_by_budget": int(_budget.get("skipped", 0)),
        "recursion_scope": "BOUNDED_CANDIDATE_GRAPH; NESTED RESULTS ARE NON-CERTIFYING; NO CHILD WAVE IS FABRICATED",
        "parent_candidate_family": family,
        "slot_count": len(slots),
        "generated_candidate_count": total,
        "underdetermined_count": under,
        "rejected_geometry_count": rejected,
        "candidate_template_catalogue": [{"family": x[0], "display_form": x[1]} for x in templates],
        "catalogue_semantics": "Only templates with enough connected constituent swings are instantiated; each generated row remains non-certifying and needs lower-level rule adjudication.",
        "slots": slots,
        "certifying": False,
        "structural_mutation_allowed": False,
    }


def _freshness_for_window(window: Mapping[str, Any] | None, generated_at: datetime) -> dict[str, Any]:
    window = window if isinstance(window, Mapping) else {}
    start, end = _parse_ts(window.get("start")), _parse_ts(window.get("end"))
    if end is None:
        state = "ETA_UNAVAILABLE"
    elif end < generated_at:
        state = "EXPIRED"
    elif start is not None and start <= generated_at:
        state = "WINDOW_OPEN"
    else:
        state = "CURRENT"
    return {
        "status": state,
        "evaluated_at": generated_at.isoformat(),
        "window_start": window.get("start"),
        "window_end": window.get("end"),
        "use_policy": "RERUN_WITH_FRESH_OHLC_BEFORE_USING_EXPIRED_FORECASTS" if state == "EXPIRED" else
                      "PRICE_ENVELOPE_MAY_REMAIN_DIAGNOSTIC_BUT_ETA_NOT_USABLE" if state == "ETA_UNAVAILABLE" else
                      "MONITOR_WINDOW; NOT A CERTIFICATION",
    }


def _annotate_forecast_freshness(candidate: dict[str, Any], generated_at: datetime) -> list[str]:
    """Mark terminal and shared micro ETA windows against actual generation time."""
    expired: list[str] = []
    forecasts = candidate.get("micro_leg_forecast")
    if not isinstance(forecasts, dict):
        candidate["forecast_freshness"] = {"status": "NO_FORECAST", "evaluated_at": generated_at.isoformat()}
        return expired
    projection = forecasts.get("candidate_completion_projection")
    if isinstance(projection, dict):
        freshness = _freshness_for_window(projection.get("time_window"), generated_at)
        projection["forecast_freshness"] = freshness
        projection["eta_status"] = freshness["status"]
        if freshness["status"] == "EXPIRED":
            expired.append("TERMINAL_COMPLETION")
    branch_states = []
    for branch in forecasts.get("branches") or []:
        if not isinstance(branch, dict):
            continue
        freshness = _freshness_for_window(branch.get("time_window"), generated_at)
        branch["forecast_freshness"] = freshness
        branch["eta_status"] = freshness["status"]
        branch_states.append(freshness["status"])
        if freshness["status"] == "EXPIRED":
            expired.append("SHARED_MICRO_" + str(branch.get("role") or "BRANCH"))
    all_states = branch_states[:]
    if isinstance(projection, Mapping):
        all_states.append(str((projection.get("forecast_freshness") or {}).get("status") or "ETA_UNAVAILABLE"))
    if "EXPIRED" in all_states and any(x in {"CURRENT", "WINDOW_OPEN"} for x in all_states):
        state = "PARTIALLY_STALE"
    elif all_states and all(x == "EXPIRED" for x in all_states):
        state = "STALE"
    elif any(x in {"CURRENT", "WINDOW_OPEN"} for x in all_states):
        state = "CURRENT"
    else:
        state = "ETA_UNAVAILABLE"
    forecasts["forecast_freshness"] = {
        "status": state,
        "evaluated_at": generated_at.isoformat(),
        "expired_projection_count": len(expired),
        "expired_items": expired,
        "action": "RERUN_WITH_FRESH_OHLC_BEFORE_USING_EXPIRED_FORECASTS" if expired else "NO_EXPIRED_ETA_DETECTED",
    }
    candidate["forecast_freshness"] = dict(forecasts["forecast_freshness"])
    return expired

def _screen_abc(seq: Sequence[Mapping[str, Any]], family: str) -> dict[str, Any]:
    a, b, c = seq
    da, db, dc = (str(x.get("direction")) for x in seq)
    issues: list[str] = []
    if da not in {"UP", "DOWN"} or db != ("DOWN" if da == "UP" else "UP") or dc != da:
        issues.append("ABC_DIRECTIONS_DO_NOT_ALTERNATE_WITH_A_AND_C_AGREEING")
    a0, a1, b1, c1 = (float(a["start"]["price"]), float(a["end"]["price"]), float(b["end"]["price"]), float(c["end"]["price"]))
    size_a = abs(a1 - a0)
    retracement = abs(b1 - a1) / size_a if size_a > 1e-12 else None
    if family == "ZIGZAG":
        if da == "DOWN" and not (b1 < a0 and b1 > a1 and c1 < a1):
            issues.append("ZIGZAG_B_OR_C_ENDPOINT_GEOMETRY_NOT_SATISFIED")
        elif da == "UP" and not (b1 > a0 and b1 < a1 and c1 > a1):
            issues.append("ZIGZAG_B_OR_C_ENDPOINT_GEOMETRY_NOT_SATISFIED")
    elif family == "FLAT":
        if retracement is None or retracement < 0.90:
            issues.append("FLAT_B_RETRACEMENT_BELOW_PRELIMINARY_90_PERCENT_SCREEN")
        if da == "DOWN" and c1 > a1:
            issues.append("FLAT_C_ENDPOINT_DID_NOT_REACH_A_ENDPOINT_REGION")
        elif da == "UP" and c1 < a1:
            issues.append("FLAT_C_ENDPOINT_DID_NOT_REACH_A_ENDPOINT_REGION")
    return {"status": "PASS" if not issues else "FAIL", "issues": issues,
            "direction_sequence": [da, db, dc], "B_retracement_fraction_of_A": round(retracement, 6) if retracement is not None else None,
            "screen_scope": "PRELIMINARY_GEOMETRY_ONLY_NOT_CH3_CH12_OR_CH8_CERTIFICATION"}


def _screen_complex(seq: Sequence[Mapping[str, Any]], form: str) -> dict[str, Any]:
    dirs = [str(x.get("direction")) for x in seq]
    issues = []
    if any(d not in {"UP", "DOWN"} for d in dirs):
        issues.append("NON_DIRECTIONAL_SEGMENT")
    if any(dirs[i] == dirs[i - 1] for i in range(1, len(dirs))):
        issues.append("CONNECTOR_DIRECTION_SEQUENCE_DOES_NOT_ALTERNATE")
    if form == "WXY" and len(set([dirs[0], dirs[2]])) > 1:
        issues.append("W_AND_Y_NET_DIRECTIONS_DIFFER")
    if form == "WXYXZ" and not (dirs[0] == dirs[2] == dirs[4] and dirs[1] == dirs[3] and dirs[0] != dirs[1]):
        issues.append("W_X_Y_X_Z_DIRECTION_SKELETON_NOT_SATISFIED")
    # A single L1 monowave cannot by itself demonstrate that W/Y/Z are complete
    # corrective polywaves. Do not promote a direction skeleton to WXY/WXYXZ.
    return {"status": "FAIL" if issues else "PASS_SKELETON_ONLY", "issues": issues,
            "direction_sequence": dirs,
            "nested_wave_requirements": {"W": "MISSING_INTERNAL_SUBDIVISION", "Y": "MISSING_INTERNAL_SUBDIVISION",
                **({"Z": "MISSING_INTERNAL_SUBDIVISION"} if form == "WXYXZ" else {})},
            "screen_scope": "DIRECTION_SKELETON_ONLY_COMPLEX_CORRECTION_REQUIRES_VALIDATED_NESTED_WAVES_AND_CONNECTORS"}


def _screen_triangle(seq: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    dirs = [str(x.get("direction")) for x in seq]
    issues = []
    if len(dirs) != 5 or any(d not in {"UP", "DOWN"} for d in dirs) or any(dirs[i] == dirs[i - 1] for i in range(1, len(dirs))):
        issues.append("ABCDE_DIRECTIONS_DO_NOT_ALTERNATE")
    # A coarse envelope contraction check is diagnostic only, never enough to
    # certify a triangle (trendlines, internal 3s and surrounding structure needed).
    sizes = [abs(float(x["end"]["price"]) - float(x["start"]["price"])) for x in seq]
    if len(sizes) == 5 and not (sizes[2] < sizes[0] and sizes[4] < sizes[2]):
        issues.append("TRIANGLE_SWING_MAGNITUDES_NOT_CONTRACTING")
    return {"status": "FAIL" if issues else "PASS_PRELIMINARY_ENVELOPE_ONLY", "issues": issues,
            "swing_magnitudes": [round(x, 6) for x in sizes],
            "screen_scope": "PRELIMINARY_TRIANGLE_ENVELOPE_ONLY_CH8_REQUIRED"}


def _screen_diametric(seq: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Preliminary seven-leg diametric candidate screen, never certification.

    Seven net legs and alternating directions are necessary shape checks, not
    sufficient NEoWave proof. The candidate remains underdetermined until each
    leg's internal corrective construction, time/price relationships, degree,
    surrounding structure and applicable CH3-CH12/CH8 rules are adjudicated.
    """
    dirs = [str(x.get("direction")) for x in seq]
    issues: list[str] = []
    if len(seq) != 7:
        issues.append("DIAMETRIC_REQUIRES_SEVEN_LEGS")
    if any(d not in {"UP", "DOWN"} for d in dirs) or any(dirs[i] == dirs[i - 1] for i in range(1, len(dirs))):
        issues.append("DIAMETRIC_LEGS_MUST_ALTERNATE_DIRECTION")
    durations: list[float] = []
    magnitudes: list[float] = []
    for leg in seq:
        ta, tb = _parse_ts(leg.get("start", {}).get("timestamp")), _parse_ts(leg.get("end", {}).get("timestamp"))
        durations.append((tb - ta).total_seconds() if ta and tb else 0.0)
        magnitudes.append(abs(float(leg["end"]["price"]) - float(leg["start"]["price"])))
    valid_durations = [x for x in durations if x > 0]
    # Descriptive symmetry diagnostics only. No universal fixed tolerance is
    # used as a hard Neely rule; source-specific time rules need full adjudication.
    med_t = statistics.median(valid_durations) if valid_durations else None
    med_p = statistics.median(magnitudes) if magnitudes else None
    time_ratios = [round(x / med_t, 6) if med_t else None for x in durations]
    price_ratios = [round(x / med_p, 6) if med_p and med_p > 0 else None for x in magnitudes]
    return {"status": "FAIL" if issues else "PASS_SEVEN_LEG_SKELETON_ONLY", "issues": issues,
            "direction_sequence": dirs, "leg_durations_seconds": durations,
            "duration_ratios_to_median": time_ratios, "leg_magnitudes": [round(x, 6) for x in magnitudes],
            "magnitude_ratios_to_median": price_ratios,
            "required_followup": ["VALIDATE_INTERNAL_CORRECTIVE_SUBDIVISIONS_FOR_ALL_SEVEN_LEGS",
                                  "APPLY_GOVERNED_DIAMETRIC_TIME_AND_PRICE_RULES",
                                  "CHECK_PARENT_DEGREE_AND_SURROUNDING_STRUCTURE",
                                  "RUN_CH3_CH12_AND_CH8_ADJUDICATION"],
            "screen_scope": "SEVEN_LEG_DIAGNOSTIC_ONLY_NOT_A_CERTIFIED_DIAMETRIC"}


def _screen_symmetrical(seq: Sequence[Mapping[str, Any]], trend_direction: str | None) -> dict[str, Any]:
    """Run the post-1990 nine-leg Symmetrical screen, candidate-only.

    The source-specific screen checks the exact nine-leg/no-X conditions and
    same-direction price similarity. Time is diagnostic-only under the explicit
    2024 update; internal complexity and degree remain unvalidated evidence.
    """
    if len(seq) != 9:
        return {"status": "FAIL", "issues": ["SYMMETRICAL_REQUIRES_NINE_LEGS"],
                "screen_scope": "NINE_LEG_CANDIDATE_ONLY_NOT_CERTIFICATION"}
    if _governed_symmetrical_screen is None:
        return {"status": "UNTESTABLE_SYMMETRICAL_ENGINE_UNAVAILABLE",
                "issues": ["GOVERNED_SYMMETRICAL_SCREEN_IMPORT_FAILED"],
                "screen_scope": "CANDIDATE_WITHHELD_FROM_POSITIVE_SCREEN"}
    waves = []
    for i, leg in enumerate(seq):
        start = leg.get("start") if isinstance(leg.get("start"), Mapping) else {}
        end = leg.get("end") if isinstance(leg.get("end"), Mapping) else {}
        p0, p1 = _num(start.get("price")), _num(end.get("price"))
        t0, t1 = _parse_ts(start.get("timestamp")), _parse_ts(end.get("timestamp"))
        duration = (t1 - t0).total_seconds() if t0 and t1 and t1 > t0 else None
        waves.append({**dict(leg), "price_abs": abs(p1 - p0) if p0 is not None and p1 is not None else None,
                      "time_units": duration, "complexity": None,
                      "is_x_wave": bool(leg.get("contains_x_wave") or leg.get("is_x_wave"))})
    raw = _governed_symmetrical_screen(waves, trend_direction=trend_direction)
    inner_status = str(raw.get("status") or "UNTESTABLE").upper()
    if inner_status == "FAIL":
        status = "FAIL"
        issues = list(raw.get("hard_failures") or ["SYMMETRICAL_SCREEN_REJECTED"])
    elif inner_status == "CANDIDATE":
        status = "PASS_NINE_LEG_CANDIDATE_SCREEN"
        issues = []
    elif raw.get("unresolved_screen_conditions"):
        status = "UNTESTABLE_SYMMETRICAL_RULE_CONDITION"
        issues = list(raw.get("unresolved_screen_conditions") or [])
    else:
        status = "UNTESTABLE_SYMMETRICAL_CONTEXT_REQUIRED"
        issues = [str(raw.get("reason") or "SYMMETRICAL_PRICE_SCREEN_REQUIRES_EXPLICIT_TREND_CONTEXT")]
    return {"status": status, "issues": issues, "source_screen": raw,
            "trend_direction": trend_direction,
            "time_rule_policy": "TIME_IS_DIAGNOSTIC_ONLY_UNDER_EXPLICIT_2024_SOURCE_REVISION",
            "complexity_rule_policy": "INTERNAL_COMPLEXITY_NOT_INFERRED_FROM_RAW_SWING_COUNT",
            "required_followup": list(raw.get("required_followup") or [
                "VALIDATE_INTERNAL_SUBDIVISIONS_AND_COMPLEXITY_FOR_ALL_NINE_LEGS",
                "CHECK_PARENT_DEGREE_AND_SURROUNDING_STRUCTURE", "RUN_CH3_CH12_AND_CH8_ADJUDICATION"]),
            "source_refs": list(raw.get("source_refs") or []),
            "screen_scope": "NINE_LEG_SYMMETRICAL_CANDIDATE_SCREEN_NOT_STRUCTURAL_CERTIFICATION"}


def _empty_family_audit(reason_code: str, reason_text: str) -> list[dict[str, Any]]:
    return [{"pattern_family": family, "display_form": form, "required_group_count": group_count,
             "generated_candidate_count": 0, "returned_candidate_count": 0,
             "underdetermined_count": 0, "rejected_geometry_count": 0,
             "family_status": reason_code, "reason": reason_text,
             "structural_mutation_allowed": False}
            for family, form, _labels, group_count in PATTERN_TEMPLATES]



# Candidate forecast ratios are configurable diagnostic envelopes, not Glenn
# Neely rules, not canonical target levels, and not empirically calibrated odds.
# They are deliberately kept on the supporting-evidence plane so the user can
# compare competing hypotheses without the runtime pretending to certify them.
_PROJECTION_REFERENCE = {
    "ZIGZAG": ("A", 0.80, 1.618, "C/A relative-size envelope"),
    "FLAT": ("A", 0.80, 1.20, "C/A relative-size envelope"),
    "DOUBLE_CORRECTION": ("W", 0.80, 1.50, "Y/W relative-size envelope"),
    "TRIPLE_CORRECTION": ("Y", 0.50, 1.20, "Z/Y relative-size envelope"),
    "TRIANGLE": ("C", 0.40, 1.00, "E/C relative-size envelope"),
    # No generic Symmetrical terminal target envelope is governed. Keep candidate
    # geometry visible, but do not fabricate a price target for wave-i.
    "SYMMETRICAL": ("", 0.0, 0.0, "NO_GOVERNED_SYMMETRICAL_TARGET_ENVELOPE"),
}
_PROBABILITY_MODEL = "MINOR-CANDIDATE-HIERARCHICAL-HEURISTIC-1.1-CALIBRATION-SEMANTICS"
_TARGET_MODEL = "MINOR-ROLE-RELATIVE-ENVELOPE-AND-SHARED-MICRO-SWING-1.1"


def _softmax_scores(scores: Mapping[str, float], temperature: float = 0.35) -> dict[str, float]:
    if not scores:
        return {}
    safe = {k: max(0.000001, float(v)) for k, v in scores.items()}
    top = max(safe.values())
    vals = {k: math.exp((v - top) / max(0.05, temperature)) for k, v in safe.items()}
    total = sum(vals.values()) or 1.0
    return {k: v / total for k, v in vals.items()}


def _candidate_evidence_score(candidate: Mapping[str, Any]) -> float:
    """Relative evidence weight only; never a calibrated likelihood."""
    geometry = candidate.get("geometry_audit") if isinstance(candidate.get("geometry_audit"), Mapping) else {}
    status = str(geometry.get("status") or "UNKNOWN").upper()
    issues = list(geometry.get("issues") or [])
    if status == "FAIL" or status.startswith("FAIL"):
        base = 0.26
    elif status == "PASS_SKELETON_ONLY":
        base = 0.92
    elif status == "PASS_PRELIMINARY_ENVELOPE_ONLY":
        base = 0.95
    elif status == "PASS_NINE_LEG_CANDIDATE_SCREEN":
        base = 0.90
    elif status == "PASS":
        base = 1.00
    else:
        base = 0.40
    # Grouping that exposes some multi-swing internal structure is slightly more
    # supported than a one-raw-swing-per-named-wave skeleton, but remains unproved.
    waves = [w for w in (candidate.get("waves") or []) if isinstance(w, Mapping)]
    if waves:
        grouped_fraction = sum(1 for w in waves if int(w.get("constituent_swing_count") or 1) >= 2) / len(waves)
    else:
        grouped_fraction = 0.0
    partition = [int(x) for x in (candidate.get("partition_swing_counts") or []) if int(x) > 0]
    balance = (min(partition) / max(partition)) if partition else 0.0
    score = base * math.exp(-0.30 * len(issues)) * (1.0 + 0.16 * grouped_fraction) * (0.90 + 0.10 * balance)
    return round(max(0.0001, score), 8)


def _target_band(origin: float, direction: str, reference_size: float, low_factor: float, high_factor: float) -> dict[str, float] | None:
    if reference_size <= 1e-9 or direction not in {"UP", "DOWN"}:
        return None
    a = origin + (reference_size * low_factor * (1.0 if direction == "UP" else -1.0))
    b = origin + (reference_size * high_factor * (1.0 if direction == "UP" else -1.0))
    return {"low": round(min(a, b), 4), "high": round(max(a, b), 4)}


def _projection_for_candidate(candidate: Mapping[str, Any], current_price: float) -> dict[str, Any]:
    family = str(candidate.get("pattern_family") or "")
    ref_label, low_factor, high_factor, envelope_name = _PROJECTION_REFERENCE.get(family, ("", 0.5, 1.0, "UNAVAILABLE"))
    waves = [w for w in (candidate.get("waves") or []) if isinstance(w, Mapping)]
    by_label = {str(w.get("label") or ""): w for w in waves}
    reference = by_label.get(ref_label)
    terminal = waves[-1] if waves else None
    if not isinstance(reference, Mapping) or not isinstance(terminal, Mapping):
        return {"status": "LIMITED_REFERENCE_WAVE_MISSING", "model": _TARGET_MODEL,
                "target": None, "invalidation": None, "reference_wave": ref_label,
                "certifying": False, "canonical_target_record": False}
    ra, rb = reference.get("start") or {}, reference.get("end") or {}
    ta, tb = terminal.get("start") or {}, terminal.get("end") or {}
    r0, r1 = _num(ra.get("price")), _num(rb.get("price"))
    origin = _num(ta.get("price"))
    terminal_direction = str(terminal.get("direction") or "")
    if None in (r0, r1, origin) or terminal_direction not in {"UP", "DOWN"}:
        return {"status": "LIMITED_INVALID_REFERENCE_GEOMETRY", "model": _TARGET_MODEL,
                "target": None, "invalidation": None, "reference_wave": ref_label,
                "certifying": False, "canonical_target_record": False}
    size = abs(float(r1) - float(r0))
    target = _target_band(float(origin), terminal_direction, size, low_factor, high_factor)
    if target is None:
        return {"status": "LIMITED_ZERO_REFERENCE_AMPLITUDE", "model": _TARGET_MODEL,
                "target": None, "invalidation": None, "reference_wave": ref_label,
                "certifying": False, "canonical_target_record": False}
    adjudication = candidate.get("adjudication") if isinstance(candidate.get("adjudication"), Mapping) else {}
    geometry_rejected = str(adjudication.get("status") or "").upper() == "REJECTED_GEOMETRY"
    actionability = "AUDIT_ONLY_NON_ACTIONABLE" if geometry_rejected else "CONDITIONAL_NON_CERTIFYING"
    current_progress = abs(float(current_price) - float(origin))
    progressed = (terminal_direction == "DOWN" and float(current_price) < float(origin)) or (terminal_direction == "UP" and float(current_price) > float(origin))
    crossed = bool(progressed and current_progress >= size * high_factor)
    target_a = _num(target.get("low")); target_b = _num(target.get("high"))
    ahead = bool(target_a is not None and target_b is not None and (
        (terminal_direction == "DOWN" and float(current_price) > target_b) or
        (terminal_direction == "UP" and float(current_price) < target_a)))
    state = "TARGET_ENVELOPE_AHEAD_OF_CUTOFF" if ahead else "TARGET_ENVELOPE_CROSSED_BY_CUTOFF" if crossed else "TARGET_ENVELOPE_INTERSECTS_CURRENT_PROGRESS"
    return {
        "status": state, "model": _TARGET_MODEL, "target": target,
        "target_wave": str(terminal.get("label") or "UNKNOWN"), "target_direction": terminal_direction,
        "target_start": dict(ta), "target_reference": {"wave": ref_label, "size": round(size, 4), "envelope": envelope_name,
            "minimum_factor": low_factor, "maximum_factor": high_factor},
        "current_price_at_cutoff": round(float(current_price), 4),
        "target_envelope_is_ahead_of_cutoff": ahead, "target_envelope_crossed_by_cutoff": crossed,
        "invalidation": {"price": round(float(origin), 4), "trigger": "BREAK_BACK_THROUGH_TERMINAL_WAVE_ORIGIN",
                         "semantics": "candidate-local diagnostic; not a canonical NEOWAVE invalidation"},
        "time_window": None,
        "time_window_basis": ("ETA_WITHHELD_GEOMETRY_REJECTED_AUDIT_ONLY" if geometry_rejected else "ETA_WITHHELD_UNLESS_TARGET_ENVELOPE_IS_AHEAD_OF_CUTOFF"),
        "forecast_actionability": actionability,
        "forecast_gate_reason": "GEOMETRY_REJECTED_CANDIDATE_IS_AUDIT_ONLY" if geometry_rejected else None,
        "certifying": False, "canonical_target_record": False,
    }


def _micro_branches(trace_chain: Sequence[Mapping[str, Any]], current_price: float, cutoff: datetime | None,
                    source_timeframe: str, exchange: str, candidate: Mapping[str, Any]) -> dict[str, Any]:
    latest = trace_chain[-1] if trace_chain else {}
    start_ep = latest.get("start") if isinstance(latest.get("start"), Mapping) else {}
    end_ep = latest.get("end") if isinstance(latest.get("end"), Mapping) else {}
    direction = str(latest.get("direction") or "")
    if direction not in {"UP", "DOWN"}:
        return {"status": "LIMITED_CURRENT_DIRECTION_UNRESOLVED", "model": _TARGET_MODEL,
                "branches": [], "certifying": False}
    moves = [abs(float(x["end"]["price"]) - float(x["start"]["price"]))
             for x in trace_chain[:-1] if isinstance(x, Mapping) and isinstance(x.get("start"), Mapping)
             and isinstance(x.get("end"), Mapping)]
    moves = [x for x in moves if math.isfinite(x) and x > 1e-9][-8:]
    typical = statistics.median(moves) if moves else abs(float(end_ep.get("price", current_price)) - float(start_ep.get("price", current_price)))
    if typical <= 1e-9:
        return {"status": "LIMITED_NO_REFERENCE_SWING_AMPLITUDE", "model": _TARGET_MODEL,
                "branches": [], "certifying": False}
    window = {"status": "LIMITED_FORECAST_WINDOW_UNAVAILABLE", "start": None, "midpoint": None, "end": None,
              "bars": [1, 4], "timeframe": source_timeframe, "anchor": cutoff.isoformat() if cutoff else None,
              "horizon_semantics": "ETA_NOT_AVAILABLE"}
    if _forecast_window is not None and cutoff is not None:
        try:
            w = _forecast_window(cutoff.isoformat(), source_timeframe, 1, 4, median_bars=2, exchange=exchange)
            window = {**w, "timeframe": source_timeframe, "bars": [1, 4]}
        except Exception as exc:
            window["reason"] = f"SESSION_CALENDAR_ERROR:{type(exc).__name__}"
    cont_dir = direction
    retrace_dir = "DOWN" if direction == "UP" else "UP"
    branches = []
    for role, branch_dir, low_factor, high_factor in (
        ("CONTINUATION", cont_dir, 0.50, 1.00),
        ("RETRACEMENT", retrace_dir, 0.50, 1.00),
    ):
        band = _target_band(float(current_price), branch_dir, typical, low_factor, high_factor)
        if role == "CONTINUATION":
            origin = _num(start_ep.get("price"))
            invalidation = ({"price": origin, "trigger": "BREAK_BACK_THROUGH_CURRENT_MICRO_LEG_ORIGIN"} if origin is not None else None)
        else:
            invalidation = {"price": round(float(current_price), 4), "trigger": "BREAK_BEYOND_CURRENT_ENDPOINT_IN_ORIGINAL_DIRECTION"}
        branches.append({"role": role, "direction": branch_dir, "target": band,
                         "target_basis": "0.5x–1.0x median absolute displacement of up to eight latest completed SDE swings; diagnostic envelope",
                         "invalidation": invalidation, "time_window": dict(window),
                         "conditional_probability_pct": None,
                         "authority": AUTHORITY, "certifying": False, "canonical_target_record": False})
    # The branch target geometry is shared across candidate templates because it is
    # anchored only to the current trace. Candidate completion envelopes remain a
    # separate, pattern-conditioned projection below.
    projection = _projection_for_candidate(candidate, current_price)
    _candidate_adj = candidate.get("adjudication") if isinstance(candidate.get("adjudication"), Mapping) else {}
    _candidate_geometry_rejected = str(_candidate_adj.get("status") or "").upper() == "REJECTED_GEOMETRY"
    if (not _candidate_geometry_rejected and projection.get("target_envelope_is_ahead_of_cutoff") is True
            and isinstance(projection.get("target"), Mapping) and cutoff is not None):
        band = projection.get("target") or {}
        low_price, high_price = _num(band.get("low")), _num(band.get("high"))
        if low_price is not None and high_price is not None:
            if str(projection.get("target_direction")) == "DOWN":
                near_distance, far_distance = max(0.0, current_price - high_price), max(0.0, current_price - low_price)
            else:
                near_distance, far_distance = max(0.0, low_price - current_price), max(0.0, high_price - current_price)
            lo_bars = max(1, min(24, int(math.ceil(near_distance / max(typical, 1e-9)))))
            hi_bars = max(lo_bars, min(32, int(math.ceil(far_distance / max(typical, 1e-9) * 1.5))))
            if _forecast_window is not None:
                try:
                    projection["time_window"] = _forecast_window(cutoff.isoformat(), source_timeframe, lo_bars, hi_bars,
                                                                   median_bars=max(lo_bars, min(hi_bars, int(round((lo_bars + hi_bars) / 2)))),
                                                                   exchange=exchange)
                except Exception as exc:
                    projection["time_window"] = {"status": "LIMITED_FORECAST_WINDOW_ERROR", "reason": type(exc).__name__, "start": None, "end": None}
                projection["time_window_basis"] = "CANDIDATE_TARGET_DISTANCE_DIVIDED_BY_MEDIAN_RECENT_SWING_DISPLACEMENT; SESSION_AWARE_BAR_CLOSES"
    # No calibrated next-leg outcome set is available at this point. Use a neutral
    # 50/50 display prior, not a fabricated pattern-conditioned probability.
    continuation_pct = 50.0
    branches[0]["conditional_probability_pct"] = continuation_pct
    branches[1]["conditional_probability_pct"] = 100.0 - continuation_pct
    for branch in branches:
        branch["probability_semantics"] = "NEUTRAL_UNCALIBRATED_50_50_BASELINE_NO_OUTCOME_BACKTEST"
        branch["probability_calibration_status"] = "NOT_CALIBRATED"
        branch["pattern_conditioned"] = False
        branch["geometry_scope"] = "SHARED_TRACE_ANCHORED_CURRENT_MICRO_LEG"
    for b in branches:
        b["joint_probability_pct"] = None  # populated after candidate probabilities are allocated
    _shared_identity = {
        "timeframe": source_timeframe,
        "current_micro_direction": direction,
        "current_start": start_ep,
        "current_end": end_ep,
        "reference_swing_median_abs_displacement": round(float(typical), 4),
        "branches": [{"role": b["role"], "direction": b["direction"], "target": b["target"],
                      "time_window": b["time_window"]} for b in branches],
    }
    _shared_forecast_id = "SHARED-MICRO-" + hashlib.sha256(
        json.dumps(_shared_identity, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()[:12].upper()
    for branch in branches:
        branch["shared_forecast_id"] = _shared_forecast_id
    return {"status": "CONDITIONAL_BRANCHES_GENERATED", "model": _TARGET_MODEL,
            "shared_forecast_id": _shared_forecast_id,
            "projection_scope": "SHARED_CURRENT_MICRO_LEG_GEOMETRY; NOT_PATTERN_CONDITIONED",
            "probability_model": "NEUTRAL_UNCALIBRATED_50_50_BASELINE",
            "current_micro_direction": direction, "current_price_at_cutoff": round(float(current_price), 4),
            "reference_swing_median_abs_displacement": round(float(typical), 4),
            "forecast_timeframe": source_timeframe, "branches": branches,
            "candidate_completion_projection": projection,
            "candidate_completion_projection_note": "Parametric role-relative envelope only; it is not GSI-TGT, a canonical locked level, or a substitute for NEoWave rule adjudication.",
            "certifying": False, "canonical_target_record": False,
            "parent_assignment": candidate.get("adjudication", {}).get("parent_assignment", "UNRESOLVED") if isinstance(candidate.get("adjudication"), Mapping) else "UNRESOLVED"}


def _attach_probabilities_and_forecasts(candidates: list[dict[str, Any]], family_audit: list[dict[str, Any]],
                                        trace_chain: Sequence[Mapping[str, Any]], cutoff: datetime | None,
                                        source_timeframe: str, exchange: str, *, include_forecasts: bool = True) -> None:
    """Attach relative candidate weights; attach price/time forecasts only for fresh sources."""
    if not candidates:
        return
    candidate_scores = {str(c.get("candidate_id")): _candidate_evidence_score(c) for c in candidates}
    by_family: dict[str, list[dict[str, Any]]] = {}
    for row in candidates:
        by_family.setdefault(str(row.get("pattern_family") or "UNKNOWN"), []).append(row)
    _family_complexity_prior = {"ZIGZAG": 1.00, "FLAT": 0.96, "DOUBLE_CORRECTION": 0.78,
                                "TRIPLE_CORRECTION": 0.60, "TRIANGLE": 0.72, "DIAMETRIC": 0.70,
                                "SYMMETRICAL": 0.66}
    family_scores = {family: max(candidate_scores[str(row.get("candidate_id"))] for row in rows)
                     * _family_complexity_prior.get(family, 0.70)
                     for family, rows in by_family.items()}
    family_mass = _softmax_scores(family_scores)
    family_pct_map = {family: round(family_mass.get(family, 0.0) * 100.0, 4) for family in by_family}
    if family_pct_map:
        _family_delta = round(100.0 - sum(family_pct_map.values()), 4)
        _largest_family = max(family_pct_map, key=family_pct_map.get)
        family_pct_map[_largest_family] = round(family_pct_map[_largest_family] + _family_delta, 4)
    # Set the family weights before the stale-data return path below. Previously
    # the first family-audit pass copied a missing field (defaulting to 0.0),
    # and stale historical runs returned before the real weight was assigned.
    # That rendered valid relative weights as 0.00% when forecasts were withheld.
    for audit in family_audit:
        family = str(audit.get("pattern_family") or "")
        audit["family_probability_pct"] = family_pct_map.get(family, 0.0)
        audit["family_relative_weight_pct"] = audit["family_probability_pct"]
        audit["probability_model"] = _PROBABILITY_MODEL
        audit["probability_scope"] = (
            "UNCALIBRATED_RELATIVE_FAMILY_WEIGHT_WITHIN_CURRENT_RETURNED_HYPOTHESIS_SET; NOT_EMPIRICAL"
        )
    for family, rows in by_family.items():
        local = _softmax_scores({str(row.get("candidate_id")): candidate_scores[str(row.get("candidate_id"))] for row in rows})
        local_pct_map = {str(row.get("candidate_id")): round(local.get(str(row.get("candidate_id")), 0.0) * 100.0, 4) for row in rows}
        if local_pct_map:
            _local_delta = round(100.0 - sum(local_pct_map.values()), 4)
            _largest_local = max(local_pct_map, key=local_pct_map.get)
            local_pct_map[_largest_local] = round(local_pct_map[_largest_local] + _local_delta, 4)
        fam_pct = family_pct_map.get(family, 0.0)
        for row in rows:
            cid = str(row.get("candidate_id"))
            row["heuristic_evidence_score"] = round(candidate_scores[cid] * 100.0, 4)
            row["family_probability_pct"] = fam_pct
            row["within_family_probability_pct"] = local_pct_map.get(cid, 0.0)
            row["candidate_probability_pct"] = round(fam_pct * local.get(cid, 0.0), 4)
            row["candidate_relative_weight_pct"] = row["candidate_probability_pct"]
            row["empirical_probability_pct"] = None
            row["calibration_status"] = "NOT_CALIBRATED_NO_OUTCOME_BACKTEST"
            row["probability_model"] = _PROBABILITY_MODEL
            row["probability_metric"] = "UNCALIBRATED_RELATIVE_WEIGHT_NOT_EMPIRICAL_PROBABILITY"
            row["probability_scope"] = "RELATIVE_WEIGHT_WITHIN_CURRENT_RETURNED_HYPOTHESIS_SET; NOT_EMPIRICALLY_CALIBRATED; NOT_PROBABILITY_OF_PROFIT"
            row["probability_components"] = {
                "geometry_screen_status": str((row.get("geometry_audit") or {}).get("status") or "UNKNOWN"),
                "geometry_issue_count": len((row.get("geometry_audit") or {}).get("issues") or []),
                "multi_swing_group_fraction": round(sum(1 for w in row.get("waves") or [] if int(w.get("constituent_swing_count") or 1) >= 2) / max(1, len(row.get("waves") or [])), 4),
                "partition_swing_counts": list(row.get("partition_swing_counts") or []),
                "family_complexity_prior": _family_complexity_prior.get(family, 0.70),
            }
    if candidates:
        _candidate_delta = round(100.0 - sum(float(row.get("candidate_probability_pct") or 0.0) for row in candidates), 4)
        _largest_candidate = max(candidates, key=lambda row: float(row.get("candidate_probability_pct") or 0.0))
        _largest_candidate["candidate_probability_pct"] = round(float(_largest_candidate.get("candidate_probability_pct") or 0.0) + _candidate_delta, 4)
        _largest_candidate["candidate_relative_weight_pct"] = _largest_candidate["candidate_probability_pct"]
    # Expose two explicitly conditioned comparisons separately from the all-record
    # retained-set weight: (a) after removing geometry-rejected rows and (b) within
    # the subset whose preliminary geometry screen reports a PASS* state.
    def _geometry_status(row: Mapping[str, Any]) -> str:
        geom = row.get("geometry_audit") if isinstance(row.get("geometry_audit"), Mapping) else {}
        return str(geom.get("status") or "UNKNOWN").upper()

    nonrejected = [r for r in candidates if str((r.get("adjudication") or {}).get("status") or "") != "REJECTED_GEOMETRY"]
    geometry_pass = [r for r in candidates if _geometry_status(r).startswith("PASS")]
    nonrejected_total = sum(float(r.get("candidate_probability_pct") or 0.0) for r in nonrejected)
    geometry_pass_total = sum(float(r.get("candidate_probability_pct") or 0.0) for r in geometry_pass)
    for row in candidates:
        _retained = float(row.get("candidate_probability_pct") or 0.0)
        _gs = _geometry_status(row)
        row["supported_set_relative_weight_pct"] = round(_retained / nonrejected_total * 100.0, 4) if row in nonrejected and nonrejected_total else None
        row["preliminary_geometry_pass_conditional_weight_pct"] = round(_retained / geometry_pass_total * 100.0, 4) if row in geometry_pass and geometry_pass_total else None
        row["geometry_screen_class"] = "PRELIMINARY_PASS" if _gs.startswith("PASS") else "REJECTED" if _gs.startswith("FAIL") else "UNRESOLVED"
        row["empirical_probability_pct"] = None
        row["probability_calibration"] = {
            "status": "NOT_CALIBRATED_NO_OUTCOME_BACKTEST",
            "empirical_probability_pct": None,
            "requires": ["timestamped_outcome_labels", "walk_forward_backtest", "calibration_curve", "sample_size_and_confidence_intervals"],
        }
    for audit in family_audit:
        fam = str(audit.get("pattern_family") or "")
        family_rows = [r for r in candidates if str(r.get("pattern_family") or "") == fam]
        all_mass = sum(float(r.get("candidate_probability_pct") or 0.0) for r in family_rows)
        nonreject_mass = sum(float(r.get("candidate_probability_pct") or 0.0) for r in family_rows if r in nonrejected)
        pass_mass = sum(float(r.get("candidate_probability_pct") or 0.0) for r in family_rows if r in geometry_pass)
        audit["family_relative_weight_pct"] = audit.get("family_probability_pct", 0.0)
        audit["geometry_compatible_conditional_weight_pct"] = round(nonreject_mass / nonrejected_total * 100.0, 4) if nonrejected_total else None
        audit["preliminary_geometry_pass_conditional_weight_pct"] = round(pass_mass / geometry_pass_total * 100.0, 4) if geometry_pass_total else None
        audit["empirical_probability_pct"] = None
        audit["calibration_status"] = "NOT_CALIBRATED_NO_OUTCOME_BACKTEST"
    if not include_forecasts:
        for candidate in candidates:
            candidate["forecast_eligibility"] = "BLOCKED_STALE_SOURCE_OHLC"
            candidate["forecast_reason"] = "Historical geometry may be inspected, but current target, invalidation, and ETA projections are withheld until fresh 15M OHLC is available."
            candidate["forecast_freshness"] = {
                "status": "BLOCKED_STALE_SOURCE_OHLC",
                "reason": candidate["forecast_reason"],
                "target_status": "WITHHELD",
                "invalidation_status": "WITHHELD",
                "eta_status": "WITHHELD",
                "structural_mutation_allowed": False,
            }
        return
    current_price = None
    if trace_chain and isinstance(trace_chain[-1].get("end"), Mapping):
        current_price = _num(trace_chain[-1]["end"].get("price"))
    if current_price is None:
        return
    for row in candidates:
        forecasts = _micro_branches(trace_chain, current_price, cutoff, source_timeframe, exchange, row)
        for branch in forecasts.get("branches") or []:
            branch["joint_probability_pct"] = round(float(row.get("candidate_probability_pct") or 0.0) * float(branch.get("conditional_probability_pct") or 0.0) / 100.0, 6)
        forecasts["candidate_probability_pct"] = row.get("candidate_probability_pct")
        forecasts["family_probability_pct"] = row.get("family_probability_pct")
        row["micro_leg_forecast"] = forecasts
    for audit in family_audit:
        family = str(audit.get("pattern_family") or "")
        audit["family_probability_pct"] = family_pct_map.get(family, 0.0)
        audit["family_relative_weight_pct"] = audit["family_probability_pct"]
        audit["probability_model"] = _PROBABILITY_MODEL
        audit["probability_scope"] = "UNCALIBRATED_RELATIVE_FAMILY_WEIGHT_WITHIN_CURRENT_RETURNED_HYPOTHESIS_SET; NOT_EMPIRICAL"


def _chapter3_context_audit(chain: Sequence[Mapping[str, Any]], cutoff: datetime | None,
                            timeframe: str, *, sde_discovery: Mapping[str, Any] | None = None,
                            source_sde_level: str = "L2") -> dict[str, Any]:
    """Attach source-backed Chapter 3 context to observed monowaves, without certification.

    The input is the already cutoff-filtered connected SDE chain. Developing
    extremes are excluded from the Chapter 3 completed-monowave context. The
    result is evidence only: a Rule/Condition measurement does not by itself
    certify a wave label or a grouped A-B-C candidate.
    """
    completed = [x for x in chain if not bool(x.get("developing"))
                 and str(x.get("state") or "").upper().startswith("COMPLETED")]
    if len(completed) < 4:
        return {"status": "UNTESTABLE_INSUFFICIENT_COMPLETED_MONOWAVE_CONTEXT",
                "completed_monowave_count": len(completed), "minimum_required": 4,
                "rule_contexts": [], "monowave_structure_candidate_map": [],
                "certifying": False, "structural_mutation_allowed": False}
    module_path = Path(__file__).with_name("neowave_ch3_recursive_pipeline.py")
    try:
        module = sys.modules.get("neowave_ch3_recursive_pipeline")
        if module is None or not callable(getattr(module, "run_ch3_recursive_pipeline", None)):
            spec = importlib.util.spec_from_file_location("neowave_ch3_recursive_pipeline", module_path)
            if spec is None or spec.loader is None:
                raise ImportError("Chapter 3 recursive pipeline cannot be loaded")
            module = importlib.util.module_from_spec(spec)
            sys.modules["neowave_ch3_recursive_pipeline"] = module
            spec.loader.exec_module(module)
        rows = []
        for item in completed[-12:]:
            start, end = item.get("start"), item.get("end")
            if not isinstance(start, Mapping) or not isinstance(end, Mapping):
                continue
            try:
                magnitude = abs(float(end.get("price")) - float(start.get("price")))
            except (TypeError, ValueError):
                continue
            if magnitude <= 0:
                continue
            rows.append({"id": str(item.get("source_id") or "UNASSIGNED"),
                         "direction": item.get("direction"), "start": dict(start), "end": dict(end),
                         "abs_change": magnitude, "bars": 0,
                         "confirmation_state": item.get("confirmation_state"),
                         "degree_candidate": item.get("source_degree"),
                         "source_degree": item.get("source_degree") or "SDE_LOCAL_MONOWAVE_CANDIDATE_NOT_NEELY_DEGREE"})
        payload = module.run_ch3_recursive_pipeline(
            monowaves=rows, timeframe=str(timeframe), as_of=cutoff.isoformat() if cutoff else None,
            sde_discovery=sde_discovery, source_sde_level=source_sde_level)
        payload["completed_monowave_count"] = len(rows)
        payload["certifying"] = False
        payload["structural_mutation_allowed"] = False
        payload["integration_boundary"] = (
            "SOURCE_RULE_CONTEXT_IS_LOWER_DEGREE_EVIDENCE_ONLY; NOT A PATTERN CERTIFICATE OR FORECAST TARGET"
        )
        return payload
    except Exception as exc:
        # A failed auxiliary source trace must be explicit and non-blocking; do
        # not silently promote heuristic geometry as a replacement for Chapter 3.
        return {"status": "CH3_CONTEXT_TRACE_FAILED_NON_CERTIFYING",
                "error_type": type(exc).__name__, "error": str(exc)[:300],
                "completed_monowave_count": len(completed), "rule_contexts": [],
                "monowave_structure_candidate_map": [], "certifying": False,
                "structural_mutation_allowed": False}


def _attach_ch3_evidence_to_candidate(candidate: dict[str, Any], ch3_audit: Mapping[str, Any]) -> None:
    """Link a grouped hypothesis to exactly the Chapter 3 contexts of its source swings."""
    ids = sorted({str(src) for wave in (candidate.get("waves") or []) if isinstance(wave, Mapping)
                  for src in (wave.get("constituent_monowave_ids") or []) if src is not None})
    contexts_by_id: dict[str, list[Mapping[str, Any]]] = {}
    for context in ch3_audit.get("rule_contexts") or []:
        if isinstance(context, Mapping) and context.get("wave_id") is not None:
            contexts_by_id.setdefault(str(context["wave_id"]), []).append(context)
    linked = []
    for source_id in ids:
        for context in contexts_by_id.get(source_id, []):
            transform = context.get("rule_identifier_transformation") if isinstance(context.get("rule_identifier_transformation"), Mapping) else {}
            linked.append({"source_monowave_id": source_id,
                           "context_wave_ids": list(context.get("context_wave_ids") or []),
                           "rule_identifier": context.get("rule_identifier"),
                           "condition_identifier": context.get("condition_identifier"),
                           "rule4_category_identifier": context.get("rule4_category_identifier"),
                           "ratios": dict(context.get("ratios") or {}),
                           "transformation_status": transform.get("status"),
                           "candidate_structure_labels": [dict(x) for x in (transform.get("candidate_labels") or []) if isinstance(x, Mapping)],
                           "selected_label": transform.get("selected_label"),
                           "position_indicator_status": context.get("position_indicator_status"),
                           "pattern_isolation_count": len(context.get("pattern_isolation_support") or []),
                           "authority": "LOWER_DEGREE_SOURCE_EVIDENCE_ONLY"})
    covered = {str(x.get("source_monowave_id")) for x in linked}
    candidate["chapter3_lower_degree_evidence"] = {
        "status": ("SOURCE_RULE_CONTEXT_LINKED_BUT_NOT_PATTERN_CERTIFYING" if linked else
                   "NO_CH3_CONTEXT_LINKED_FOR_CANDIDATE_SOURCE_SWINGS"),
        "candidate_source_monowave_ids": ids,
        "source_monowaves_with_ch3_context": len(covered),
        "source_monowaves_without_ch3_context": [x for x in ids if x not in covered],
        "linked_rule_context_count": len(linked),
        "rule_contexts": linked,
        "used_for_heuristic_weight": False,
        "missing_evidence": ["FULL_CH3_PARAGRAPH_PREDICATE_EXECUTION", "LOWER_DEGREE_POLYWAVE_ADJUDICATION",
                             "PARENT_DEGREE_ASSIGNMENT", "CH3_CH12_RULE_SEQUENCE_RECONCILIATION"],
        "authority": "CANDIDATE_EVIDENCE_ONLY",
        "certifying": False,
        "structural_mutation_allowed": False,
    }

def generate_current_corrective_candidates(trace: Mapping[str, Any] | None, *, analysis_cutoff: Any = None,
                                           parent_assignment: str = "UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED",
                                           evaluated_at: Any = None,
                                           sde_discovery: Mapping[str, Any] | None = None,
                                           source_sde_level: str | None = None,
                                           recursive_graph_mode: bool = False,
                                           include_full_search_summaries: bool = False) -> dict[str, Any]:
    """Enumerate terminal suffix hypotheses as grouped structural legs.

    Unlike the first pass, each named A/B/C or W/X/Y/... leg may aggregate one
    or more contiguous raw swings. The output is still only preliminary evidence:
    grouped L1 swings do not constitute certified lower-degree polywave counts.
    """
    cutoff = _parse_ts(analysis_cutoff)
    generated_at = _parse_ts(evaluated_at) or datetime.now(timezone.utc)
    if not isinstance(trace, Mapping) or not trace:
        return {"engine": ENGINE_VERSION, "status": "BLOCKED_NO_CURRENT_SDE_TRACE", "authority": AUTHORITY,
                "parent_assignment": parent_assignment, "candidates": [], "candidate_count": 0,
                "family_generation_audit": _empty_family_audit("BLOCKED_NO_CURRENT_SDE_TRACE", "No current SDE trace was supplied; family generation was not attempted."),
                "structural_mutation_allowed": False}
    # A cutoff applied only to individual swings is not sufficient when the SDE trace
    # itself was built from later bars: future pivots may have changed the earlier swing
    # topology. Fail closed and require SDE to be rebuilt from the already-filtered OHLC.
    last_observed = _parse_ts(trace.get("last_observed_bar_timestamp") or trace.get("latest_observed_timestamp"))
    if cutoff is not None and last_observed is not None and last_observed > cutoff:
        return {
            "engine": ENGINE_VERSION,
            "status": "BLOCKED_TRACE_BUILT_BEYOND_IMMUTABLE_CUTOFF_REBUILD_REQUIRED",
            "authority": AUTHORITY,
            "source_timeframe": trace.get("source_timeframe"),
            "analysis_cutoff": cutoff.isoformat(),
            "trace_last_observed_bar_timestamp": trace.get("last_observed_bar_timestamp") or trace.get("latest_observed_timestamp"),
            "trace_cutoff_guard": {
                "status": "FAIL",
                "reason": "SDE_TRACE_CONTAINS_OBSERVATIONS_AFTER_IMMUTABLE_ANALYSIS_CUTOFF",
                "required_action": "FILTER_OHLC_TO_CUTOFF_THEN_REBUILD_COMPLETED_BARS_AND_SDE_TRACE",
                "later_swings_may_change_earlier_pivot_topology": True,
            },
            "parent_assignment": parent_assignment,
            "candidates": [],
            "candidate_count": 0,
            "connected_swing_count": 0,
            "trace_errors": [{"code": "TRACE_LAST_OBSERVATION_AFTER_IMMUTABLE_CUTOFF", "trace_last_observed_bar_timestamp": trace.get("last_observed_bar_timestamp") or trace.get("latest_observed_timestamp"), "analysis_cutoff": cutoff.isoformat()}],
            "family_generation_audit": _empty_family_audit("BLOCKED_TRACE_BUILT_BEYOND_IMMUTABLE_CUTOFF_REBUILD_REQUIRED", "The SDE trace contains a bar after the immutable cutoff. Filtering only its resulting swings could preserve look-ahead pivots, so all family generation was withheld."),
            "structural_mutation_allowed": False,
        }
    freshness = trace.get("freshness")
    freshness_status = freshness.get("status") if isinstance(freshness, Mapping) else freshness
    stale_historical = (bool(trace.get("historical_only"))
                        and str(trace.get("status") or "").upper() == "HISTORICAL_ONLY_STALE_DATA"
                        and str(freshness_status or "").upper() == "BLOCKED_STALE_SUBDIVISION_DATA")
    if str(freshness_status or "").upper() not in {"FRESH", "CURRENT_CANDIDATE_EVIDENCE"} and str(trace.get("status") or "").upper() not in {"CURRENT_CANDIDATE_EVIDENCE", "FRESH"} and not stale_historical:
        return {"engine": ENGINE_VERSION, "status": "BLOCKED_STALE_CURRENT_SDE_TRACE", "authority": AUTHORITY,
                "source_timeframe": trace.get("source_timeframe"), "parent_assignment": parent_assignment,
                "candidates": [], "candidate_count": 0,
                "family_generation_audit": _empty_family_audit("BLOCKED_STALE_CURRENT_SDE_TRACE", "Trace freshness is not eligible for either current forecasts or historical-only maps; family generation was withheld."),
                "structural_mutation_allowed": False}
    chain, trace_errors = _normalize_trace(trace, cutoff)
    if len(chain) < 3:
        return {"engine": ENGINE_VERSION, "status": "LIMITED_INSUFFICIENT_CONNECTED_SWINGS", "authority": AUTHORITY,
                "source_timeframe": trace.get("source_timeframe"), "parent_assignment": parent_assignment,
                "connected_swing_count": len(chain), "trace_errors": trace_errors, "candidates": [],
                "candidate_count": 0, "supported_candidate_count": 0,
                "family_generation_audit": [{
                    "pattern_family": family, "display_form": form, "required_group_count": group_count,
                    "generated_candidate_count": 0, "returned_candidate_count": 0,
                    "underdetermined_count": 0, "rejected_geometry_count": 0,
                    "family_status": "NOT_GENERATED_INSUFFICIENT_CONNECTED_SWINGS",
                    "reason": f"At least {group_count} connected swings are required for this structural template; {len(chain)} were available.",
                    "structural_mutation_allowed": False,
                } for family, form, _labels, group_count in PATTERN_TEMPLATES],
                "structural_mutation_allowed": False}

    # Use at most the latest ten connected swings. This keeps the search bounded
    # and anchored to the current endpoint, while allowing a nine-leg Symmetrical
    # to be hypothesized from nine or ten connected input swings.
    terminal_chain = chain[-10:]
    latest = terminal_chain[-1]
    templates = PATTERN_TEMPLATES
    # The 3.3.8 cap of eight hid two hypotheses for each three-leg family in
    # the supplied five-swing report. Retain up to twelve per family so that
    # the full candidate set from that practical trace is shown; any further
    # truncation on longer traces is explicitly counted and disclosed.
    max_per_family = 12
    family_candidates: dict[str, list[dict[str, Any]]] = {x[0]: [] for x in templates}
    for family, form, labels, leg_count in templates:
        for n in range(leg_count, len(terminal_chain) + 1):
            suffix = terminal_chain[-n:]
            for seq in _partition_groups(suffix, leg_count):
                if family in {"ZIGZAG", "FLAT"}:
                    geom = _screen_abc(seq, family)
                    if geom["status"] == "FAIL":
                        adjud_status = "REJECTED_GEOMETRY"
                    else:
                        adjud_status = "UNDERDETERMINED_NESTED_SUBDIVISION_REQUIRED"
                        geom["nested_rule_requirement"] = (
                            "Each named A/B/C leg is a grouped L1 swing window only; establish the lower-degree subdivisions, "
                            "degree hierarchy and complete CH3-CH12 rule ledger before naming this structural pattern."
                        )
                elif family in {"DOUBLE_CORRECTION", "TRIPLE_CORRECTION"}:
                    complex_form = "WXY" if family == "DOUBLE_CORRECTION" else "WXYXZ"
                    geom = _screen_complex(seq, complex_form)
                    adjud_status = ("UNDERDETERMINED_MISSING_NESTED_POLYWAVES" if geom["status"] == "PASS_SKELETON_ONLY"
                                    else "REJECTED_GEOMETRY")
                elif family == "TRIANGLE":
                    geom = _screen_triangle(seq)
                    adjud_status = ("UNDERDETERMINED_CH8_TRIANGLE_VALIDATION_REQUIRED" if geom["status"] == "PASS_PRELIMINARY_ENVELOPE_ONLY"
                                    else "REJECTED_GEOMETRY")
                elif family == "DIAMETRIC":
                    geom = _screen_diametric(seq)
                    adjud_status = ("UNDERDETERMINED_DIAMETRIC_RULE_ADJUDICATION_REQUIRED" if geom["status"] == "PASS_SEVEN_LEG_SKELETON_ONLY"
                                    else "REJECTED_GEOMETRY")
                else:
                    trend_direction = (trace.get("trend_direction") or trace.get("parent_trend_direction")
                                       or ((trace.get("parent_context") or {}).get("trend_direction")
                                           if isinstance(trace.get("parent_context"), Mapping) else None))
                    geom = _screen_symmetrical(seq, trend_direction=trend_direction)
                    if geom["status"] == "PASS_NINE_LEG_CANDIDATE_SCREEN":
                        adjud_status = "UNDERDETERMINED_SYMMETRICAL_RULE_ADJUDICATION_REQUIRED"
                    elif geom["status"] == "FAIL":
                        adjud_status = "REJECTED_GEOMETRY"
                    else:
                        adjud_status = "UNDERDETERMINED_SYMMETRICAL_CONTEXT_REQUIRED"

                wave_rows = [_wave_row(label, group) for label, group in zip(labels, seq)]
                partition = [int(x["swing_count"]) for x in seq]
                stable_obj = {"family": family, "partition": partition,
                              "waves": [(x["constituent_monowave_ids"], x["start"], x["end"]) for x in wave_rows]}
                stable = json.dumps(stable_obj, sort_keys=True, default=str, separators=(",", ":"))
                candidate = {
                    "candidate_id": f"MINOR-{family}-{hashlib.sha256(stable.encode()).hexdigest()[:12].upper()}",
                    "pattern_family": family, "display_form": form,
                    "partition_swing_counts": partition,
                    "source_timeframe": trace.get("source_timeframe"),
                    "source_degree": "PROVISIONAL_PATTERN_FROM_CONNECTED_L1_SWING_GROUPS",
                    "window_start": dict(seq[0]["start"]), "window_end": dict(latest["end"]),
                    "includes_developing_swing": any(x.get("developing") for x in suffix),
                    "waves": wave_rows, "geometry_audit": geom,
                    "adjudication": {
                        "status": adjud_status, "certifying": False,
                        "reason": ("Geometry screen rejects this partition." if adjud_status == "REJECTED_GEOMETRY" else
                                   "Grouped endpoints pass a preliminary shape screen; nested lower-degree structure and full rule adjudication are absent." if adjud_status == "UNDERDETERMINED_NESTED_SUBDIVISION_REQUIRED" else
                                   "The grouped direction skeleton is compatible, but the required internal corrective polywaves/connector validation is missing." if adjud_status == "UNDERDETERMINED_MISSING_NESTED_POLYWAVES" else
                                   "Preliminary contracting envelope is compatible; CH8 internal construction and surrounding-rule checks remain required." if family == "TRIANGLE" else
                                   "Seven alternating legs form a candidate skeleton only; internal subdivisions and governed diametric time/price/parent rules remain unverified." if family == "DIAMETRIC" else
                                   "Nine named legs pass only the governed preliminary Symmetrical screen; internal complexity, parent degree and full CH3–CH12/CH8 adjudication remain required." if adjud_status == "UNDERDETERMINED_SYMMETRICAL_RULE_ADJUDICATION_REQUIRED" else
                                   "A nine-leg Symmetrical candidate is retained, but explicit trend direction or sufficient screen operands are unavailable."),
                        "missing_evidence": ([] if adjud_status == "REJECTED_GEOMETRY" else
                                            ["LOWER_DEGREE_SUBDIVISIONS", "CH3_CH12_RULE_ADJUDICATION", "PARENT_DEGREE_ASSIGNMENT"] + (["CH8_COMPLEX_CONSTRUCTION_VALIDATION"] if family in {"TRIANGLE", "DOUBLE_CORRECTION", "TRIPLE_CORRECTION", "DIAMETRIC"} else [])
                                            + (["GOVERNED_DIAMETRIC_TIME_PRICE_AND_PARENT_RULES"] if family == "DIAMETRIC" else [])
                                            + (["GOVERNED_SYMMETRICAL_PRICE_SIMILARITY_AND_PARENT_RULES", "NINE_LEG_INTERNAL_COMPLEXITY_VALIDATION"] if family == "SYMMETRICAL" else [])),
                        "parent_assignment": parent_assignment,
                        "source_swing_ids": [str(x.get("source_id") or "UNASSIGNED") for x in suffix],
                        "partition_swing_counts": partition,
                        "ranking_is_probability": False,
                    },
                    "authority": AUTHORITY, "structural_mutation_allowed": False,
                }
                if recursive_graph_mode:
                    candidate["nested_hypothesis_audit"] = {
                        "status": "DEFERRED_TO_CROSS_SCALE_RECURSIVE_PARTITION_GRAPH",
                        "reason": "Recursive candidate links are constructed across all timeframes and SDE resolution scales by the degree-tree engine.",
                        "maximum_depth": 0, "structural_mutation_allowed": False, "certifying": False,
                    }
                else:
                    candidate["nested_hypothesis_audit"] = _nested_hypothesis_audit(
                        candidate["candidate_id"], family, candidate["waves"])
                family_candidates[family].append(candidate)
    status_priority = {"UNDERDETERMINED_NESTED_SUBDIVISION_REQUIRED": 0,
                       "UNDERDETERMINED_MISSING_NESTED_POLYWAVES": 0,
                       "UNDERDETERMINED_CH8_TRIANGLE_VALIDATION_REQUIRED": 0,
                       "UNDERDETERMINED_DIAMETRIC_RULE_ADJUDICATION_REQUIRED": 0,
                       "UNDERDETERMINED_SYMMETRICAL_RULE_ADJUDICATION_REQUIRED": 0,
                       "UNDERDETERMINED_SYMMETRICAL_CONTEXT_REQUIRED": 0,
                       "REJECTED_GEOMETRY": 1}
    family_generation_audit: list[dict[str, Any]] = []
    selected_by_family: dict[str, list[dict[str, Any]]] = {}
    for family, form, _labels, group_count in templates:
        family_rows = family_candidates[family]
        family_rows.sort(key=lambda c: (
            status_priority.get(c["adjudication"]["status"], 9),
            -sum(c["partition_swing_counts"]),
            -min(c["partition_swing_counts"]),
            len((c["geometry_audit"] or {}).get("issues") or []),
            c["candidate_id"],
        ))
        selected = family_rows[:max_per_family]
        selected_by_family[family] = selected
        raw_status_counts: dict[str, int] = {}
        for row in family_rows:
            code = str(row.get("adjudication", {}).get("status") or "UNKNOWN")
            raw_status_counts[code] = raw_status_counts.get(code, 0) + 1
        raw_under = sum(v for k, v in raw_status_counts.items() if k.startswith("UNDERDETERMINED"))
        raw_rejected = raw_status_counts.get("REJECTED_GEOMETRY", 0)
        returned_status_counts = {
            code: sum(1 for row in selected if str(row.get("adjudication", {}).get("status") or "UNKNOWN") == code)
            for code in sorted({str(row.get("adjudication", {}).get("status") or "UNKNOWN") for row in selected})
        }
        excluded_status_counts = {
            code: max(0, count - returned_status_counts.get(code, 0))
            for code, count in raw_status_counts.items()
            if count - returned_status_counts.get(code, 0) > 0
        }
        returned_under = sum(v for k, v in returned_status_counts.items() if k.startswith("UNDERDETERMINED"))
        returned_rejected = returned_status_counts.get("REJECTED_GEOMETRY", 0)
        excluded_under = sum(v for k, v in excluded_status_counts.items() if k.startswith("UNDERDETERMINED"))
        excluded_rejected = excluded_status_counts.get("REJECTED_GEOMETRY", 0)
        family_status = ("NOT_GENERATED_INSUFFICIENT_CONNECTED_SWINGS" if not family_rows and len(terminal_chain) < group_count else
                         "NO_HYPOTHESIS_GENERATED" if not family_rows else
                         "HAS_UNDERDETERMINED_CANDIDATE" if raw_under else
                         "ALL_CANDIDATES_REJECTED_GEOMETRY")
        _search_lengths = list(range(group_count, len(terminal_chain) + 1))
        _theoretical_groupings = sum(math.comb(n - 1, group_count - 1) for n in _search_lengths)
        _geometry_reason_counts: dict[str, int] = {}
        for _candidate_row in family_rows:
            _geom_row = _candidate_row.get("geometry_audit") if isinstance(_candidate_row.get("geometry_audit"), Mapping) else {}
            for _reason_code in (_geom_row.get("issues") or []):
                _reason_code = str(_reason_code)
                _geometry_reason_counts[_reason_code] = _geometry_reason_counts.get(_reason_code, 0) + 1
        family_generation_audit.append({
            "pattern_family": family, "display_form": form, "required_group_count": group_count,
            "search_coverage": {
                "connected_swings_available": len(terminal_chain),
                "maximum_suffix_swings": len(terminal_chain),
                "eligible_suffix_lengths": _search_lengths,
                "theoretical_contiguous_groupings": _theoretical_groupings,
                "enumerated_groupings": len(family_rows),
                "coverage_complete_for_bounded_suffix_space": len(family_rows) == _theoretical_groupings,
                "search_policy": "EXHAUSTIVE_CONTIGUOUS_SUFFIX_PARTITIONS_WITHIN_MAX_TEN_SWINGS",
            },
            "geometry_rejection_reason_counts": _geometry_reason_counts,
            "generated_candidate_count": len(family_rows), "returned_candidate_count": len(selected),
            "underdetermined_count": raw_under, "rejected_geometry_count": raw_rejected,
            "full_search_status_counts": dict(sorted(raw_status_counts.items())),
            "returned_status_counts": returned_status_counts,
            "excluded_by_cap_status_counts": dict(sorted(excluded_status_counts.items())),
            "returned_underdetermined_count": returned_under,
            "returned_rejected_geometry_count": returned_rejected,
            "excluded_underdetermined_count": excluded_under,
            "excluded_rejected_geometry_count": excluded_rejected,
            "count_semantics": {
                "generated_candidate_count": "ALL_ENUMERATED_HYPOTHESES_IN_BOUNDED_SUFFIX_SEARCH",
                "underdetermined_count": "FULL_SEARCH_HYPOTHESES_RETAINED_AS_UNDERDETERMINED_BEFORE_PER_FAMILY_RETURN_CAP",
                "rejected_geometry_count": "FULL_SEARCH_HYPOTHESES_REJECTED_BY_PRELIMINARY_GEOMETRY_SCREEN",
                "returned_candidate_count": "ROWS_MATERIALIZED_FOR_DOWNSTREAM_REVIEW_AFTER_CAP",
                "excluded_by_candidate_cap_count": "GENERATED_MINUS_RETURNED; STATUS_COUNTS_SHOW_WHICH_ROWS_WERE_OMITTED",
                "geometry_rejection_reason_counts": "NON_EXCLUSIVE_ISSUE_OCCURRENCES; A_SINGLE_HYPOTHESIS_MAY_HAVE_MULTIPLE_REASONS",
            },
            "family_status": family_status,
            "output_truncated": len(family_rows) > len(selected),
            "excluded_by_candidate_cap_count": max(0, len(family_rows) - len(selected)),
            "candidate_cap_per_family": max_per_family,
            "returned_status_counts": returned_status_counts,
            "reason": (f"Enumerated {len(family_rows)} contiguous grouped-swing hypotheses; retained {len(selected)} for downstream review."
                       if family_rows else f"No candidate partition could be constructed from {len(terminal_chain)} connected swings; this family requires {group_count} named legs."),
            "structural_mutation_allowed": False,
        })

    # Complete compact inventory of all non-geometry-rejected hypotheses inside
    # the explicitly bounded (latest ten connected swings) search space. This is
    # consumed by the recursive degree-tree builder; the normal runtime response
    # stays capped and keeps detailed recursive audits only on the usual shortlist.
    full_search_candidate_summaries: list[dict[str, Any]] = []
    if include_full_search_summaries:
        for family, _form, _labels, _group_count in templates:
            for row in family_candidates.get(family, []):
                adjud = row.get("adjudication") if isinstance(row.get("adjudication"), Mapping) else {}
                if str(adjud.get("status") or "").startswith("REJECTED"):
                    continue
                geom = row.get("geometry_audit") if isinstance(row.get("geometry_audit"), Mapping) else {}
                full_search_candidate_summaries.append({
                    "candidate_id": str(row.get("candidate_id") or "UNASSIGNED"),
                    "pattern_family": row.get("pattern_family"), "display_form": row.get("display_form"),
                    "source_timeframe": row.get("source_timeframe"),
                    "window_start": dict(row.get("window_start") or {}),
                    "window_end": dict(row.get("window_end") or {}),
                    "partition_swing_counts": list(row.get("partition_swing_counts") or []),
                    "includes_developing_swing": bool(row.get("includes_developing_swing")),
                    "source_swing_ids": list(adjud.get("source_swing_ids") or []),
                    "geometry_status": geom.get("status"),
                    "geometry_issue_codes": list(geom.get("issues") or []),
                    "adjudication_status": adjud.get("status"),
                    "waves": [{
                        "label": w.get("label"), "direction": w.get("direction"),
                        "start": dict(w.get("start") or {}), "end": dict(w.get("end") or {}),
                        "constituent_monowave_ids": list(w.get("constituent_monowave_ids") or []),
                        "constituent_swing_count": int(w.get("constituent_swing_count") or 0),
                        "internal_direction_sequence": list(w.get("internal_direction_sequence") or []),
                    } for w in (row.get("waves") or []) if isinstance(w, Mapping)],
                    "recursive_expansion_deferred": bool(recursive_graph_mode),
                    "authority": "NONCERTIFYING_PRELIMINARY_GEOMETRY_CANDIDATE",
                })

    # Interleave families before rank assignment. Any downstream consumer that
    # applies a bounded preview must not silently show only Zigzag partitions.
    candidates: list[dict[str, Any]] = []
    for offset in range(max((len(rows) for rows in selected_by_family.values()), default=0)):
        for family, _form, _labels, _group_count in templates:
            rows = selected_by_family[family]
            if offset < len(rows):
                candidates.append(rows[offset])
    for i, candidate in enumerate(candidates, start=1):
        # Keep construction order as a separate audit field. It must never be
        # confused with probability rank shown to the analyst.
        candidate["generation_order"] = i
        candidate["rank"] = None

    # Probabilities are explicitly relative heuristic allocations over the
    # returned candidate registry. Generate both candidate completion envelopes
    # and independent conditional next-micro-leg branches before rendering.
    source_timeframe = str(trace.get("source_timeframe") or "15M").upper()
    if source_timeframe not in {"15M", "1H", "3H", "1D"}:
        source_timeframe = "15M"
    resolved_sde_level = str(source_sde_level or (trace.get("source_sde_level") if isinstance(trace, Mapping) else None) or "L2").upper()
    ch3_context_audit = _chapter3_context_audit(
        chain, cutoff, source_timeframe, sde_discovery=sde_discovery,
        source_sde_level=resolved_sde_level)
    for candidate in candidates:
        _attach_ch3_evidence_to_candidate(candidate, ch3_context_audit)
    if not recursive_graph_mode:
        _attach_probabilities_and_forecasts(candidates, family_generation_audit, chain, cutoff,
                                            source_timeframe, str(trace.get("exchange") or "NSE").upper(),
                                            include_forecasts=not stale_historical)
    expired_items: list[dict[str, Any]] = []
    if not stale_historical:
        for candidate in candidates:
            for item in _annotate_forecast_freshness(candidate, generated_at):
                expired_items.append({"candidate_id": candidate.get("candidate_id"), "item": item})

    # Rank semantics are relative-weight semantics, not empirical event odds.
    # candidate over the returned registry. Reports may still interleave the
    # families for visual comparison; generation_order preserves that audit trail.
    _probability_order = sorted(candidates, key=lambda row: (
        -float(row.get("candidate_probability_pct") or 0.0),
        -float(row.get("family_probability_pct") or 0.0),
        str(row.get("pattern_family") or ""), str(row.get("candidate_id") or "")))
    for rank, candidate in enumerate(_probability_order, start=1):
        candidate["rank"] = rank
        candidate["probability_rank"] = rank

    # Recursively combine constituents into larger named-leg hypotheses, then
    # repeat inside those grouped legs. Run the deeper (third level) audit only
    # for the leading three non-rejected *heuristic* candidates; all remaining
    # rows retain the complete first-level child audit. No level becomes a
    # canonical Neely degree, and recursion never changes the candidate weight.
    _deepened_candidates = ([] if recursive_graph_mode else [x for x in _probability_order
                            if str((x.get("adjudication") or {}).get("status") or "") != "REJECTED_GEOMETRY"][:3])
    _recursive_budget_total = 0
    _recursive_budget_skipped_total = 0
    for _candidate in _deepened_candidates:
        _audit_budget = {"limit": 48, "used": 0, "skipped": 0}
        _candidate["nested_hypothesis_audit"] = _nested_hypothesis_audit(
            str(_candidate.get("candidate_id") or "UNASSIGNED"),
            str(_candidate.get("pattern_family") or "UNKNOWN"),
            _candidate.get("waves") or [], _max_depth=3, _budget=_audit_budget)
        _candidate["nested_hypothesis_audit"]["deep_expansion_selection"] = {
            "selected_by": "TOP_THREE_NON_REJECTED_UNCALIBRATED_RETAINED_SET_RELATIVE_WEIGHT",
            "relative_weight_is_empirical_probability": False,
            "maximum_depth": 3,
            "recursive_node_budget": _audit_budget["limit"],
            "recursive_nodes_used": _audit_budget["used"],
            "recursive_nodes_skipped_by_budget": _audit_budget["skipped"],
        }
        _recursive_budget_total += int(_audit_budget["used"])
        _recursive_budget_skipped_total += int(_audit_budget["skipped"])

    supported = [c for c in candidates if c["adjudication"]["status"] != "REJECTED_GEOMETRY"]
    status = ("HISTORICAL_ONLY_CANDIDATES_GENERATED" if supported else "HISTORICAL_ONLY_NO_SUPPORTED_CANDIDATES") if stale_historical else ("CURRENT_CORRECTIVE_CANDIDATES_GENERATED" if supported else "CURRENT_CORRECTIVE_CANDIDATES_UNDERDETERMINED")
    _shared_forecast = None
    if candidates and not stale_historical:
        _first_forecast = candidates[0].get("micro_leg_forecast") if isinstance(candidates[0].get("micro_leg_forecast"), Mapping) else {}
        _first_branches = _first_forecast.get("branches") if isinstance(_first_forecast.get("branches"), list) else []
        _shared_forecast = {
            "id": _first_forecast.get("shared_forecast_id"),
            "status": _first_forecast.get("status"),
            "scope": "SHARED_CURRENT_MICRO_LEG_GEOMETRY; SEPARATE_FROM_PATTERN_CONDITIONED_TERMINAL_COMPLETION_ENVELOPES",
            "source_timeframe": source_timeframe,
            "current_micro_direction": _first_forecast.get("current_micro_direction"),
            "current_price_at_cutoff": _first_forecast.get("current_price_at_cutoff"),
            "reference_swing_median_abs_displacement": _first_forecast.get("reference_swing_median_abs_displacement"),
            "branches": [dict(b) for b in _first_branches if isinstance(b, Mapping)],
            "geometry_shared_across_candidates": True,
            "branch_weight_semantics": "NEUTRAL_UNCALIBRATED_50_50_BASELINE_NO_OUTCOME_BACKTEST",
            "candidate_terminal_projection_is_separate": True,
            "authority": AUTHORITY, "certifying": False, "canonical_target_record": False,
        }
    _freshness_states = [str((c.get("forecast_freshness") or {}).get("status") or "ETA_UNAVAILABLE") for c in candidates]
    if stale_historical:
        _freshness_status = "BLOCKED_STALE_SOURCE_OHLC"
    elif any(x == "STALE" for x in _freshness_states) or (expired_items and not any(x in {"CURRENT", "PARTIALLY_STALE"} for x in _freshness_states)):
        _freshness_status = "STALE"
    elif expired_items or any(x == "PARTIALLY_STALE" for x in _freshness_states):
        _freshness_status = "PARTIALLY_STALE"
    elif any(x == "CURRENT" for x in _freshness_states):
        _freshness_status = "CURRENT"
    else:
        _freshness_status = "ETA_UNAVAILABLE"
    result = {"engine": ENGINE_VERSION, "status": status, "authority": AUTHORITY,
              "source_timeframe": trace.get("source_timeframe"), "trace_status": trace.get("status"),
              "developing_endpoint_semantics": trace.get("developing_endpoint_semantics", "OBSERVED_INTRABAR_CURRENT_EXTREME_CANDIDATE; NOT_EQUIVALENT_TO_BAR_CLOSE"),
              "close_side_endpoint_reconciliation": trace.get("close_side_endpoint_reconciliation", "SEPARATE_MFE_CLOSE_SIDE_GATE; NOT_COMPARED_HERE"),
              "analysis_cutoff": cutoff.isoformat() if cutoff else None,
              "generated_at": generated_at.isoformat(),
              "historical_only": stale_historical,
              "historical_only_reason": str((freshness.get("reason") if isinstance(freshness, Mapping) else None) or "") if stale_historical else None,
              "forecast_freshness": {"status": _freshness_status, "evaluated_at": generated_at.isoformat(),
                                     "expired_forecast_item_count": len(expired_items), "expired_items": expired_items,
                                     "action": ("REFRESH_15M_OHLC_AND_RERUN_FOR_CURRENT_TARGETS_OR_ETA" if stale_historical else "RERUN_WITH_FRESH_OHLC_BEFORE_USING_EXPIRED_FORECASTS" if expired_items else "NO_EXPIRED_ETA_DETECTED"),
                                     "reason": "Historical geometry only; price targets, invalidation levels and ETA withheld because 15M OHLC is stale." if stale_historical else None,
                                     "immutable_analysis_cutoff_preserved": True},
              "shared_micro_forecast": _shared_forecast,
              "probability_semantics": {
                  "retained_set_metric": "UNCALIBRATED_RELATIVE_WEIGHT; candidate_probability_pct IS A LEGACY FIELD NAME",
                  "geometry_compatible_metric": "RENORMALIZED_RELATIVE_WEIGHT_AFTER_EXCLUDING_GEOMETRY_REJECTED_CANDIDATES",
                  "preliminary_geometry_pass_metric": "RENORMALIZED_RELATIVE_WEIGHT_WITHIN_PRELIMINARY_PASS_SCREEN_ONLY",
                  "empirical_probability_pct": None,
                  "calibration_status": "NOT_CALIBRATED_NO_OUTCOME_BACKTEST",
                  "required_for_empirical_calibration": ["timestamped_outcome_labels", "walk_forward_backtest", "calibration_curve", "sample_size_and_confidence_intervals"],
              },
              "parent_assignment": parent_assignment, "connected_swing_count": len(chain),
              "latest_current_leg": {"direction": latest["direction"], "start": dict(latest["start"]), "end": dict(latest["end"]),
                                     "state": latest["state"], "source_monowave_id": latest.get("source_id")},
              "trace_errors": trace_errors, "candidate_count": len(candidates), "supported_candidate_count": len(supported),
              "family_generation_audit": family_generation_audit,
              "full_search_candidate_summaries": full_search_candidate_summaries if include_full_search_summaries else None,
              "full_search_candidate_summary_count": len(full_search_candidate_summaries) if include_full_search_summaries else None,
              "recursive_graph_mode": bool(recursive_graph_mode),
              "chapter3_mono_context_audit": ch3_context_audit,
              "recursive_expansion_audit": {
                  "status": "BOUNDED_MULTI_LEVEL_CANDIDATE_GRAPH_GENERATED",
                  "method": "AGGREGATE_CONNECTED_MONOWAVES_TO_NAMED_LEGS; REPEAT_WITHIN_GROUPED_LEGS_WHERE_CHILD_SWINGS_EXIST",
                  "deepened_root_candidate_count": len(_deepened_candidates),
                  "maximum_depth": 3,
                  "recursive_nodes_used": _recursive_budget_total,
                  "recursive_nodes_skipped_by_budget": _recursive_budget_skipped_total,
                  "candidate_ordering_basis": "UNCALIBRATED_RETAINED_SET_RELATIVE_WEIGHT; NOT EMPIRICAL PROBABILITY",
                  "lower_degree_rule_context_linked": True,
                  "chapter3_evidence_usage": "SOURCE_CONTEXT_ATTACHED_TO_CANDIDATE; DOES_NOT_MUTATE_SCORES_OR_CERTIFY_STRUCTURE",
                  "structural_mutation_allowed": False,
                  "certifying": False,
              },
              "candidate_generation": {"input_swings": len(terminal_chain), "maximum_suffix_swings": 10,
                                       "strategy": "EXHAUSTIVE_CONTIGUOUS_SUFFIX_PARTITIONS_BY_PATTERN_FAMILY_WITH_EXPLICIT_COVERAGE_COUNTS",
                                       "coverage_bound": "ALL_CONTIGUOUS_PARTITIONS_WITHIN_LATEST_TEN_CONNECTED_SWINGS; NOT AN UNBOUNDED HISTORICAL SEARCH",
                                       "family_candidate_cap": max_per_family,
                                       "cap_policy": "RETURN_UP_TO_12_PER_FAMILY; ANY_EXCLUDED_BY_CAP_COUNTED_IN_FAMILY_AUDIT; NO_SILENT_OMISSION",
                                       "diametric_diagnostic_policy": "REPORT_ALL_SEVEN_LEG_DIRECTION_PRICE_TIME_DIAGNOSTICS_AND_EXHAUSTIVE_BOUNDED_SEARCH_COVERAGE; SKELETON_PASS_IS_NOT_FULL_ADJUDICATION",
                                       "symmetrical_diagnostic_policy": "GENERATE_NINE_LEG_A_THROUGH_I_CANDIDATES; APPLY_CURRENT_PRICE_SIMILARITY_SCREEN; TIME_NOT_A_HARD_RULE_PER_2024_SOURCE; INTERNAL_COMPLEXITY_PARENT_CH3_CH12_CH8_REMAIN_REQUIRED",
                                       "one_raw_swing_is_not_automatically_one_structural_wave": True,
                                       "all_required_families_audited_even_when_zero_candidates": True,
                                       "pattern_hypotheses_end_at_latest_admitted_swing": True},
              "candidates": candidates,
              "probability_model": _PROBABILITY_MODEL,
              "probability_scope": ("NOT_COMPUTED_RECURSIVE_GRAPH_MODE" if recursive_graph_mode else "UNCALIBRATED_RELATIVE_HYPOTHESIS_WEIGHTS; geometry-conditioned weights are reported separately; empirical probability remains null"),
              "target_model": _TARGET_MODEL,
              "forecast_horizon_policy": ("HISTORICAL_GEOMETRY_ONLY; CURRENT_TARGET_INVALIDATION_AND_ETA_WITHHELD_UNTIL_FRESH_15M_SOURCE" if stale_historical else "SHARED_CURRENT_MICRO_BRANCH_TARGETS_AND_TIME_WINDOWS_ARE_TRACE_ANCHORED; CANDIDATE_TERMINAL_COMPLETION_ENVELOPES_ARE_SEPARATE; EXPIRED_ETA_FLAGGED_AGAINST_GENERATION_TIME"),
              "nested_hypothesis_policy": "ALL_RETURNED_ROOT_CANDIDATES_GET_LEVEL-2_AUDIT; TOP_THREE_NONREJECTED_RELATIVE-WEIGHT_CANDIDATES_GET_BOUNDED_LEVEL-3_AUDIT; ONLY_CONNECTED_CONSTITUENT_SWINGS; NO_CANONICAL_PROMOTION",
              "ranking_policy": "HIERARCHICAL_FAMILY_AND_WITHIN_FAMILY_HEURISTIC_RELATIVE_WEIGHT; GEOMETRY_REJECTS_RETAINED_WITH_FLAG; EMPIRICAL_PROBABILITY_UNAVAILABLE; RELATIVE_WEIGHT_IS_NOT_CERTIFICATION",
              "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE"}
    result["payload_sha256"] = hashlib.sha256(json.dumps(result, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return result

