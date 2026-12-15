#!/usr/bin/env python3
"""Read-only C-wave subdivision and conditional next-monowave forecast.

This is an evidence/presentation layer. It preserves SDE-1.1 pivots and
monowaves, proposes ordinal subwave candidates, and optionally measures a
historical same-degree next-monowave projection. It does NOT assign certified
Neely labels, mutate canonical structure, or create GSI-TGT locked levels.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Any, Mapping, Sequence, Callable
import hashlib
import json
import math
import importlib.util
import sys
from pathlib import Path

try:
    from exchange_sessions import forecast_window as _forecast_window, latest_expected_bar_close as _latest_expected_bar_close
except Exception:
    _session_path = Path(__file__).with_name("exchange_sessions.py")
    _session_spec = importlib.util.spec_from_file_location("neowave_exchange_sessions", _session_path)
    if _session_spec is None or _session_spec.loader is None:
        raise ImportError("exchange-session calendar utility is required for forecast timestamps")
    _session_mod = importlib.util.module_from_spec(_session_spec)
    sys.modules["neowave_exchange_sessions"] = _session_mod
    _session_spec.loader.exec_module(_session_mod)
    _forecast_window = _session_mod.forecast_window
    _latest_expected_bar_close = _session_mod.latest_expected_bar_close

ENGINE_VERSION = "SDE-SUBWAVE-FORECAST-2.0-SYMMETRICAL-NINE-LEG-CANDIDATES"
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY"
STRUCTURAL_MUTATION_ALLOWED = False
MINOR_CANDIDATE_SOURCE_TIMEFRAME = "15M"
MINOR_CANDIDATE_SOURCE_POLICY = "FIXED_15M_CURRENT_TRACE_NO_HIGHER_TF_FALLBACK"
MINOR_CORRECTIVE_FAMILIES = (
    ("ZIGZAG", "A-B-C", 3),
    ("FLAT", "A-B-C", 3),
    ("DOUBLE_CORRECTION", "W-X-Y", 3),
    ("TRIPLE_CORRECTION", "W-X-Y-X-Z", 5),
    ("TRIANGLE", "A-B-C-D-E", 5),
    ("DIAMETRIC", "A-B-C-D-E-F-G", 7),
    ("SYMMETRICAL", "A-B-C-D-E-F-G-H-I", 9),
)
NOMINAL_BAR_MINUTES = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440, "1W": 10080, "1M": 43200}
TF_FALLBACK = {
    "1M": ["1M", "1W", "1D", "3H", "1H", "15M"],
    "1W": ["1W", "1D", "3H", "1H", "15M"],
    "1D": ["1D", "3H", "1H", "15M"],
    "3H": ["3H", "1H", "15M"],
    "1H": ["1H", "15M"],
    "15M": ["15M"],
}


_MINOR_CANDIDATE_PATH = Path(__file__).with_name("neowave_minor_structure_candidates.py")
_minor_spec = importlib.util.spec_from_file_location("neowave_minor_structure_candidates", _MINOR_CANDIDATE_PATH)
if _minor_spec is None or _minor_spec.loader is None:
    raise ImportError("Minor structural candidate generator is required for current-leg adjudication")
_minor_module = importlib.util.module_from_spec(_minor_spec)
sys.modules["neowave_minor_structure_candidates"] = _minor_module
_minor_spec.loader.exec_module(_minor_module)
_generate_current_corrective_candidates = _minor_module.generate_current_corrective_candidates


def _parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        text = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            # Exchange-local timestamps in this runtime are interpreted as IST.
            from zoneinfo import ZoneInfo
            dt = dt.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _ts_text(value: Any) -> str | None:
    dt = _parse_ts(value)
    return dt.astimezone(ZoneInfo("Asia/Kolkata")).isoformat() if dt else None


def _num(value: Any) -> float | None:
    try:
        out = float(value)
        return out if math.isfinite(out) else None
    except Exception:
        return None


def _endpoint(ep: Any) -> dict[str, Any] | None:
    if not isinstance(ep, Mapping):
        return None
    price = _num(ep.get("price", ep.get("value")))
    raw_stamp = ep.get("timestamp") or ep.get("date") or ep.get("time")
    if price is None or _parse_ts(raw_stamp) is None:
        return None
    # Preserve the source display string exactly; comparisons use parsed UTC.
    return {**dict(ep), "price": price, "timestamp": str(raw_stamp)}


def _scenario_rows(structural: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = structural.get("scenario_registry") or structural.get("scenarios") or structural.get("hypotheses") or []
    if isinstance(rows, Mapping):
        rows = [dict(v, id=k) for k, v in rows.items() if isinstance(v, Mapping)]
    return [dict(x) for x in rows if isinstance(x, Mapping)] if isinstance(rows, list) else []


def _wave_legs(scenario: Mapping[str, Any]) -> list[dict[str, Any]]:
    wm = scenario.get("wave_map") if isinstance(scenario.get("wave_map"), Mapping) else {}
    rows = wm.get("legs") if isinstance(wm, Mapping) else None
    out: list[dict[str, Any]] = []
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            a, b = _endpoint(row.get("start")), _endpoint(row.get("end"))
            if a and b:
                out.append({**dict(row), "start": a, "end": b})
    if out:
        return out
    points = scenario.get("endpoints") if isinstance(scenario.get("endpoints"), list) else []
    labels = scenario.get("wave_sequence") if isinstance(scenario.get("wave_sequence"), list) else []
    norm = [_endpoint(p) for p in points]
    norm = [p for p in norm if p]
    for i in range(max(0, len(norm) - 1)):
        out.append({"label": labels[i] if i < len(labels) else f"L{i+1}", "start": norm[i], "end": norm[i+1]})
    return out


def _find_c_leg(scenario: Mapping[str, Any]) -> dict[str, Any] | None:
    family = str(scenario.get("pattern_family") or scenario.get("formation") or "").upper()
    if family not in {"ZIGZAG", "FLAT"}:
        return None
    legs = _wave_legs(scenario)
    for leg in legs:
        if str(leg.get("label") or "").strip().upper() in {"C", "WAVE C"}:
            return leg
    # Do not relabel arbitrary legs as C if canonical scenario geometry did not
    # preserve the correction's A/B/C label scheme.
    return None


def _explicit_c_developing(scenario: Mapping[str, Any], c_leg: Mapping[str, Any]) -> bool:
    """Only upstream explicit state can declare a parent C leg developing."""
    for key in ("current_leg", "current_wave_label", "current_wave"):
        value = scenario.get(key)
        if isinstance(value, Mapping):
            value = value.get("label") or value.get("wave") or value.get("state") or value.get("id")
        text = str(value or "").upper()
        if "C" in text and "DEVELOP" in text:
            return True
    state = str(c_leg.get("state") or c_leg.get("status") or c_leg.get("lifecycle") or "").upper()
    return "DEVELOP" in state or c_leg.get("is_developing") is True


def _endpoint_geometry_match(a: Mapping[str, Any], b: Mapping[str, Any], price_tolerance: float = 0.01) -> tuple[bool, dict[str, Any]]:
    """Require timestamp and price agreement for a shared structural pivot."""
    ta, tb = _parse_ts(a.get("timestamp")), _parse_ts(b.get("timestamp"))
    pa, pb = _num(a.get("price")), _num(b.get("price"))
    time_match = bool(ta and tb and ta == tb)
    price_delta = abs(pa - pb) if pa is not None and pb is not None else None
    price_match = bool(price_delta is not None and price_delta <= price_tolerance)
    return time_match and price_match, {
        "timestamp_match": time_match,
        "price_match": price_match,
        "left_timestamp": a.get("timestamp"),
        "right_timestamp": b.get("timestamp"),
        "left_price": pa,
        "right_price": pb,
        "absolute_price_delta": price_delta,
        "price_tolerance": price_tolerance,
    }


def _sequence_coverage_audit(completed: Sequence[Mapping[str, Any]], c_start: Mapping[str, Any],
                             c_end: Mapping[str, Any], developing: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Audit child linkage to exact parent pivots without discarding partial evidence.

    A completed sequence is FULL only when both boundary pivots and every
    neighboring pivot match in timestamp and price. A developing child may
    support a *current partial* sequence only when it connects to the final
    completed child and its latest observed extreme matches the effective parent
    endpoint. It is never called a completed/full subdivision.
    """
    if not completed and not developing:
        return {"status": "NO_CHILD_MONOWAVES", "sequence_complete": False,
                "starts_at_parent_endpoint": False, "ends_at_parent_endpoint": False,
                "contiguous_neighbors": False, "current_forecast_geometry_allowed": False,
                "gaps": [], "boundary_errors": ["NO_CHILD_SEQUENCE"]}

    first_child = completed[0] if completed else developing
    last_child = completed[-1] if completed else None
    starts, start_detail = _endpoint_geometry_match(first_child.get("start") or {}, c_start)
    gaps = []
    for i, (left, right) in enumerate(zip(completed, completed[1:]), 1):
        matched, detail = _endpoint_geometry_match(left.get("end") or {}, right.get("start") or {})
        if not matched:
            gaps.append({"between": [left.get("label"), right.get("label")], **detail})

    developing_linked = False
    developing_end_matches = False
    developing_link_detail = None
    developing_end_detail = None
    if developing:
        if last_child:
            developing_linked, developing_link_detail = _endpoint_geometry_match(
                last_child.get("end") or {}, developing.get("start") or {})
        else:
            developing_linked, developing_link_detail = _endpoint_geometry_match(
                c_start, developing.get("start") or {})
        developing_end_matches, developing_end_detail = _endpoint_geometry_match(
            developing.get("current_extreme") or developing.get("end") or {}, c_end)
        end_matches = developing_end_matches
        boundary_errors = []
        if not starts: boundary_errors.append("CHILD_SEQUENCE_START_DOES_NOT_MATCH_PARENT_START")
        if not developing_linked: boundary_errors.append("DEVELOPING_CHILD_DOES_NOT_JOIN_COMPLETED_SEQUENCE")
        if not developing_end_matches: boundary_errors.append("DEVELOPING_CHILD_EXTREME_DOES_NOT_MATCH_PARENT_ENDPOINT")
        if gaps: boundary_errors.append("NONCONTIGUOUS_COMPLETED_CHILD_PIVOTS")
        current_allowed = starts and developing_linked and developing_end_matches and not gaps
        status = "CURRENT_DEVELOPING_PARTIAL_SEQUENCE_BOUNDARIES_MATCH" if current_allowed else "PARTIAL_COVERAGE"
        full = False
    else:
        end_matches, end_detail = _endpoint_geometry_match(last_child.get("end") or {}, c_end)
        boundary_errors = []
        if not starts: boundary_errors.append("CHILD_SEQUENCE_START_DOES_NOT_MATCH_PARENT_START")
        if not end_matches: boundary_errors.append("CHILD_SEQUENCE_END_DOES_NOT_MATCH_PARENT_END")
        if gaps: boundary_errors.append("NONCONTIGUOUS_COMPLETED_CHILD_PIVOTS")
        full = starts and end_matches and not gaps
        current_allowed = full
        status = "FULL_PARENT_COVERAGE" if full else "PARTIAL_COVERAGE"
        developing_end_detail = end_detail

    return {
        "status": status,
        "sequence_complete": bool(full),
        "starts_at_parent_endpoint": starts,
        "ends_at_parent_endpoint": bool(end_matches),
        "completed_sequence_ends_at_parent_endpoint": bool(end_matches) if not developing else False,
        "contiguous_neighbors": not gaps,
        "developing_child_starts_at_completed_sequence_end": developing_linked if developing else None,
        "developing_child_ends_at_parent_endpoint": developing_end_matches if developing else None,
        "current_forecast_geometry_allowed": bool(current_allowed),
        "boundary_errors": boundary_errors,
        "start_boundary_detail": start_detail,
        "end_boundary_detail": developing_end_detail,
        "developing_link_detail": developing_link_detail,
        "developing_end_detail": developing_end_detail,
        "gaps": gaps,
        "first_child_start": (first_child.get("start") or {}).get("timestamp"),
        "last_completed_child_end": (last_child.get("end") or {}).get("timestamp") if last_child else None,
        "developing_child_end": ((developing.get("current_extreme") or developing.get("end") or {}).get("timestamp") if developing else None),
        "child_count": len(completed),
        "developing_child_included": bool(developing),
        "policy": "EXACT_TIMESTAMP_AND_PRICE_BOUNDARIES; PARTIAL_SEQUENCE_RETAINED_BUT_NOT_PROMOTED_TO_COMPLETE",
    }


def _wave_time_bounds(wave: Mapping[str, Any]) -> tuple[datetime | None, datetime | None]:
    a, b = _parse_ts((wave.get("start") or {}).get("timestamp")), _parse_ts((wave.get("end") or {}).get("timestamp"))
    if not a or not b:
        return a, b
    return (min(a, b), max(a, b))


def _contained_waves(sde_ledger: Mapping[str, Any], start: datetime, end: datetime) -> list[dict[str, Any]]:
    levels = sde_ledger.get("levels") if isinstance(sde_ledger.get("levels"), Mapping) else {}
    l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else {}
    rows = l1.get("monowaves") if isinstance(l1.get("monowaves"), list) else []
    out = []
    for raw in rows:
        if not isinstance(raw, Mapping):
            continue
        a, b = _endpoint(raw.get("start")), _endpoint(raw.get("end"))
        if not a or not b:
            continue
        ta, tb = _parse_ts(a["timestamp"]), _parse_ts(b["timestamp"])
        if ta and tb and ta >= start and tb <= end and tb >= ta:
            delta = _num(raw.get("price_change"))
            if delta is None:
                delta = b["price"] - a["price"]
            out.append({
                "source_id": str(raw.get("id") or ""),
                "start": a,
                "end": b,
                "direction": str(raw.get("direction") or ("UP" if delta > 0 else "DOWN" if delta < 0 else "FLAT")).upper(),
                "price_change": delta,
                "abs_change": abs(delta),
                "bars": max(0, int(raw.get("bars") or abs(int(b.get("index", 0)) - int(a.get("index", 0))))),
                "confidence": _num(raw.get("confidence")),
                "confirmation_state": str(raw.get("confirmation_state") or "UNRESOLVED"),
                "eligibility": str(raw.get("eligibility") or "UNASSESSED"),
                "degree_candidate": str(raw.get("degree_candidate") or "L1"),
                "source_timeframe": str(sde_ledger.get("timeframe") or "UNKNOWN"),
                "source_engine": "SDE-1.1-ADAPTIVE-MULTI-DEGREE",
            })
    out.sort(key=lambda w: (_parse_ts(w["start"]["timestamp"]) or datetime.min.replace(tzinfo=timezone.utc), _parse_ts(w["end"]["timestamp"]) or datetime.min.replace(tzinfo=timezone.utc)))
    # Overlap is preserved only if chronological neighbors really share a pivot.
    return out


def _developing_wave(sde_ledger: Mapping[str, Any], c_start: datetime, cutoff: datetime) -> dict[str, Any] | None:
    levels = sde_ledger.get("levels") if isinstance(sde_ledger.get("levels"), Mapping) else {}
    l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else {}
    rows = (sde_ledger.get("developing_waves") or {}).get("L1") if isinstance(sde_ledger.get("developing_waves"), Mapping) else []
    for raw in reversed(rows if isinstance(rows, list) else []):
        if not isinstance(raw, Mapping):
            continue
        start = _endpoint(raw.get("start"))
        current = _endpoint(raw.get("current_extreme"))
        ts = _parse_ts(start.get("timestamp")) if start else None
        te = _parse_ts(current.get("timestamp")) if current else None
        direction = str(raw.get("direction") or "").upper()
        if start and current and ts and te and ts >= c_start and te <= cutoff and te >= ts and direction in {"UP", "DOWN"}:
            return {
                "start": start,
                "current_extreme": current,
                "direction": direction,
                "state": "DEVELOPING",
                "certified": False,
                "source_timeframe": str(sde_ledger.get("timeframe") or "UNKNOWN"),
                "source_degree": "L1",
                "source_engine": "SDE-1.1-ADAPTIVE-MULTI-DEGREE",
            }
    return None


def _quantile(values: Sequence[float], q: float) -> float | None:
    arr = sorted(float(v) for v in values if math.isfinite(float(v)))
    if not arr:
        return None
    if len(arr) == 1:
        return arr[0]
    pos = (len(arr) - 1) * max(0.0, min(1.0, q))
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return arr[lo] + (arr[hi] - arr[lo]) * (pos - lo)


def _next_projection(sde_ledger: Mapping[str, Any], developing: Mapping[str, Any] | None, forecast_anchor: datetime | None = None, exchange: str = "NSE") -> dict[str, Any]:
    if not developing:
        return {"status": "LIMITED_NO_DEVELOPING_SUBWAVE", "target": None, "time_window": None, "authority": AUTHORITY}
    levels = sde_ledger.get("levels") if isinstance(sde_ledger.get("levels"), Mapping) else {}
    l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else {}
    waves = l1.get("monowaves") if isinstance(l1.get("monowaves"), list) else []
    current_start = _parse_ts((developing.get("start") or {}).get("timestamp"))
    current_end = _parse_ts((developing.get("current_extreme") or {}).get("timestamp"))
    current_price = _num((developing.get("current_extreme") or {}).get("price"))
    if not current_start or not current_end or current_price is None:
        return {"status": "LIMITED_MISSING_CURRENT_ENDPOINT", "target": None, "time_window": None, "authority": AUTHORITY}
    next_direction = "DOWN" if developing.get("direction") == "UP" else "UP"
    comparable = []
    for raw in waves:
        if not isinstance(raw, Mapping) or str(raw.get("direction") or "").upper() != next_direction:
            continue
        end = _parse_ts((raw.get("end") or {}).get("timestamp"))
        mag = _num(raw.get("abs_change"))
        bars = _num(raw.get("bars"))
        if end and end <= current_start and mag is not None and mag > 0 and bars is not None and bars > 0:
            comparable.append({"magnitude": mag, "bars": bars})
    comparable = comparable[-16:]
    if len(comparable) < 3:
        return {
            "status": "LIMITED_INSUFFICIENT_COMPARABLE_MONOWAVES",
            "expected_direction": next_direction,
            "sample_count": len(comparable),
            "minimum_sample_count": 3,
            "target": None,
            "time_window": None,
            "authority": AUTHORITY,
            "reason": "At least three prior same-degree, same-direction completed monowaves are required for the descriptive projection.",
        }
    mags = [x["magnitude"] for x in comparable]
    bars = [x["bars"] for x in comparable]
    q25, q50, q75 = _quantile(mags, .25), _quantile(mags, .50), _quantile(mags, .75)
    b25, b50, b75 = _quantile(bars, .25), _quantile(bars, .50), _quantile(bars, .75)
    if None in (q25, q50, q75, b25, b50, b75):
        return {"status": "LIMITED_BAD_COMPARABLE_SERIES", "target": None, "time_window": None, "authority": AUTHORITY}
    if next_direction == "UP":
        low, high = current_price + float(q25), current_price + float(q75)
    else:
        low, high = current_price - float(q75), current_price - float(q25)
    tf = str(sde_ledger.get("timeframe") or "UNKNOWN").upper()
    bar_minutes = NOMINAL_BAR_MINUTES.get(tf)
    if not bar_minutes:
        return {"status": "LIMITED_UNKNOWN_TIMEFRAME_DURATION", "target": {"low": round(min(low, high), 4), "high": round(max(low, high), 4)}, "time_window": None, "authority": AUTHORITY}
    # Forecast bar counts begin strictly after the immutable analysis cutoff,
    # never after the latest developing pivot if that pivot predates the cutoff.
    anchor = max(current_end, forecast_anchor) if forecast_anchor is not None else current_end
    low_bars = max(1, int(math.floor(float(b25))))
    high_bars = max(low_bars, int(math.ceil(float(b75))))
    median_bars = max(low_bars, min(high_bars, int(round(float(b50)))))
    session_window = _forecast_window(anchor, tf, low_bars, high_bars, median_bars=median_bars, exchange=exchange)
    eta_available = session_window.get("status") == "PASS"
    return {
        "status": "AVAILABLE_NON_CERTIFYING_STATISTICAL_PROJECTION",
        "expected_direction": next_direction,
        "sample_count": len(comparable),
        "sample_magnitude_quantiles": {"q25": round(float(q25), 6), "median": round(float(q50), 6), "q75": round(float(q75), 6)},
        "sample_duration_bars_quantiles": {"q25": round(float(b25), 4), "median": round(float(b50), 4), "q75": round(float(b75), 4)},
        "target": {"low": round(min(low, high), 4), "high": round(max(low, high), 4), "anchor_price": round(current_price, 4), "basis": "SDE-1.1 historical same-degree same-direction monowave Q25–Q75 magnitude range"},
        "time_window": ({
            "start": session_window.get("start"), "midpoint": session_window.get("midpoint"), "end": session_window.get("end"),
            "bars": [low_bars, high_bars], "median_bars": median_bars,
            "nominal_bar_minutes": bar_minutes,
            "text": f"estimated {low_bars}–{high_bars} {tf} bars; exchange-session-aware ETA {session_window.get('start')} to {session_window.get('end')}",
            "calendar_status": session_window.get("status"),
            "calendar_metadata": session_window.get("calendar_metadata"),
        } if eta_available else None),
        "time_eta_status": session_window.get("status"),
        "time_eta_reason": None if eta_available else "No verified exchange holiday calendar for the forecast horizon; price projection retained, ETA withheld.",
        "calculation_basis": "EMPIRICAL_MONOWAVE_DISTRIBUTION_NOT_A_NEELY_RULE_TARGET",
        "source_timeframe": tf,
        "source_degree": "L1",
        "authority": AUTHORITY,
        "structural_mutation_allowed": False,
        "certification_effect": "NONE",
        "level_lock_effect": "NONE",
    }


def _classify_recent_internal_sequences(completed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run the existing impulse-vs-corrective screen on recent 3/5-mono groups.

    The SDE monowaves are explicitly tagged as candidate evidence so the existing
    class engine can measure rules but cannot mark the result certification-eligible.
    This is a structural-class screen only; CH8 and later gates remain mandatory.
    """
    if len(completed) < 3:
        return []
    classifier_path = Path(__file__).with_name("neowave_skill_classify.py")
    if not classifier_path.exists():
        return [{"status": "DEPENDENCY_MISSING", "reason": "neowave_skill_classify.py is unavailable", "certifying": False}]
    module_name = "_neowave_subwave_classify_skill"
    try:
        if module_name in sys.modules:
            skill = sys.modules[module_name]
        else:
            spec = importlib.util.spec_from_file_location(module_name, classifier_path)
            if spec is None or spec.loader is None:
                raise RuntimeError("cannot load structural-class skill")
            skill = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = skill
            spec.loader.exec_module(skill)
    except Exception as exc:
        return [{"status": "FAILED_VALIDATION", "reason": f"{type(exc).__name__}: {exc}", "certifying": False}]

    output = []
    for size in (3, 5):
        if len(completed) < size:
            continue
        group = completed[-size:]
        segments = []
        valid = True
        for wave in group:
            a, b = wave.get("start") or {}, wave.get("end") or {}
            sa, sb = _num(a.get("price")), _num(b.get("price"))
            ia, ib = _num(a.get("index")), _num(b.get("index"))
            direction = str(wave.get("direction") or "").upper()
            if sa is None or sb is None or ia is None or ib is None or direction not in {"UP", "DOWN"}:
                valid = False
                break
            segments.append({
                "start_idx": int(ia), "end_idx": int(ib),
                "start_price": sa, "end_price": sb,
                "direction": 1 if direction == "UP" else -1,
                "source": "SDE_CANDIDATE_EVIDENCE",
                "status": "CANDIDATE",
                "confidence": "CANDIDATE_EVIDENCE",
                "certifying": False,
            })
        base = {
            "group_size": size,
            "candidate_labels": [str(w.get("label") or "C.?") for w in group],
            "engine": "NEOWAVE-SKILL-IMPULSE-CORRECTIVE-1.0",
            "authority": "STRUCTURAL_CLASS_SCREEN_ONLY",
            "evidence_state": "SDE_CANDIDATE_EVIDENCE",
            "certifying": False,
            "structural_mutation_allowed": False,
            "next_required_gate": "CH3-CH12_FULL_ADJUDICATION_AND_CH8_COMPLEX_VALIDATION",
        }
        if not valid:
            output.append({**base, "status": "LIMITED_MISSING_ENDPOINT_OR_INDEX"})
            continue
        try:
            result = skill.classify_wave_group(segments).to_dict()
            input_errors = [str(x) for x in (result.get("rejection_reasons") or []) if str(x).startswith("INPUT_")]
            if input_errors:
                output.append({
                    **base,
                    "status": "LIMITED_INPUT_GEOMETRY",
                    "wave_class": "INDETERMINATE",
                    "rejection_reasons": input_errors,
                    "reason": "Input continuity/index validation failed; a class label is withheld even if the underlying skill applies a fail-safe default.",
                })
                continue
            output.append({
                **base,
                "status": "CANDIDATE_CLASSIFICATION_AVAILABLE",
                "wave_class": result.get("wave_class", "INDETERMINATE"),
                "skill_result_certification": result.get("certification", "INSUFFICIENT"),
                "essential_rules_passed": result.get("essential_rules_passed") or [],
                "essential_rules_failed": result.get("essential_rules_failed") or [],
                "rejection_reasons": result.get("rejection_reasons") or [],
                "extension_rule_passed": result.get("extension_rule_passed"),
                "overlap_rule": result.get("overlap_rule"),
                "alternation_present": result.get("alternation_present"),
                "equality_relationship": result.get("equality_relationship"),
                "metrics": result.get("metrics") or {},
                "notes": result.get("notes") or [],
                "source_eligible": False,
            })
        except Exception as exc:
            output.append({**base, "status": "FAILED_VALIDATION", "reason": f"{type(exc).__name__}: {exc}"})
    return output


def _mfe_forecasts(mfe_mtf: Mapping[str, Any], scenario_id: str) -> list[dict[str, Any]]:
    timeframes = mfe_mtf.get("timeframes") if isinstance(mfe_mtf.get("timeframes"), Mapping) else {}
    rows = []
    for tf in ("15M", "1H", "3H", "1D"):
        tf_out = timeframes.get(tf)
        if not isinstance(tf_out, Mapping):
            continue
        roles = ((tf_out.get("scenario_resolution") or {}).get("roles") or {})
        for role in ("PRIMARY", "ALTERNATE", "INVALIDATION_THIRD_BRANCH"):
            branch = roles.get(role) if isinstance(roles, Mapping) else None
            if not isinstance(branch, Mapping) or str(branch.get("scenario_id") or "") != scenario_id:
                continue
            target, tw = branch.get("target"), branch.get("time_window")
            if not isinstance(target, Mapping) or not isinstance(tw, Mapping):
                continue
            low, high = _num(target.get("low")), _num(target.get("high"))
            start, end = _ts_text(tw.get("start")), _ts_text(tw.get("end"))
            if low is None or high is None or not start or not end:
                continue
            rows.append({
                "scenario_id": scenario_id, "timeframe": tf, "role": role,
                "current_leg": branch.get("current_leg"), "next_event": branch.get("next_event"),
                "target": {"low": min(low, high), "high": max(low, high), "basis": target.get("basis")},
                "time_window": {**dict(tw), "start": start, "end": end},
                "invalidation_zone": deepcopy(branch.get("invalidation_zone")),
                "probability": branch.get("probability"),
                "authority": "MFE-MTF-1.5-CLOSE-LEG-SCOPE-RECONCILIATION_CANDIDATE_EVIDENCE_ONLY",
                "structural_mutation_allowed": False,
            })
    return rows


def _ledger_freshness(ledger: Mapping[str, Any], timeframe: str, cutoff: datetime, exchange: str) -> dict[str, Any]:
    """Determine whether the SDE ledger represents the latest completed session bar."""
    latest_raw = ledger.get("last_observed_bar_timestamp")
    if not latest_raw:
        return {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": None,
                "reason": "SDE ledger does not attest the last admitted OHLC row."}
    latest = _parse_ts(latest_raw)
    if latest is None:
        return {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": str(latest_raw),
                "reason": "SDE last-bar provenance is not a parseable timestamp."}
    expected = _latest_expected_bar_close(cutoff.isoformat(), timeframe, exchange=exchange)
    expected_raw = expected.get("expected_latest_close") if isinstance(expected, Mapping) else None
    expected_ts = _parse_ts(expected_raw)
    if not expected_ts:
        return {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": latest.isoformat(),
                "expected_close_status": expected.get("status") if isinstance(expected, Mapping) else None,
                "reason": "Exchange calendar cannot establish the latest expected completed bar."}
    if latest > expected_ts:
        return {"status": "BLOCKED_FUTURE_BAR", "latest_bar": latest.isoformat(),
                "expected_latest_close": expected_ts.isoformat(),
                "reason": "SDE last observed bar is later than the expected session close."}
    max_lag = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440}.get(str(timeframe).upper())
    if max_lag is None:
        return {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": latest.isoformat(),
                "expected_latest_close": expected_ts.isoformat(),
                "reason": "No approved freshness interval is configured for this subdivision timeframe."}
    lag = max(0.0, (expected_ts - latest).total_seconds() / 60.0)
    fresh = lag <= max_lag + 1e-6
    return {"status": "FRESH" if fresh else "BLOCKED_STALE_SUBDIVISION_DATA",
            "latest_bar": latest.isoformat(), "expected_latest_close": expected_ts.isoformat(),
            "staleness_minutes": round(lag, 3), "allowed_lag_minutes": max_lag,
            "reason": "SDE ledger reaches the latest expected completed bar." if fresh else
                      "The subdivision ledger ends before the latest expected completed bar; it may be shown historically but cannot support a current child wave or projection."}


def _directional_c_endpoint_extension(sde: Mapping[str, Any], c_start_point: Mapping[str, Any],
                                      c_end_point: Mapping[str, Any], cutoff: datetime,
                                      parent_tf: str, exchange: str) -> dict[str, Any] | None:
    """Find a non-certifying later C-endpoint candidate that breaches the prior endpoint.

    The helper only uses the parent's own timeframe ledger and only when that
    ledger passes its cutoff-relative freshness gate. A later observed extreme
    must break the old C endpoint in the same direction as the C leg. This does
    not promote the count; it prevents an already-breached old endpoint from
    being presented as the only endpoint candidate.
    """
    start_price, old_end_price = _num(c_start_point.get("price")), _num(c_end_point.get("price"))
    old_end_ts = _parse_ts(c_end_point.get("timestamp"))
    if start_price is None or old_end_price is None or old_end_ts is None or start_price == old_end_price:
        return None
    direction = "UP" if old_end_price > start_price else "DOWN"
    ledgers = sde.get("timeframes") if isinstance(sde.get("timeframes"), Mapping) else {}
    ledger = ledgers.get(parent_tf)
    if not isinstance(ledger, Mapping):
        return None
    freshness = _ledger_freshness(ledger, parent_tf, cutoff, exchange)
    if freshness.get("status") != "FRESH":
        return None
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else {}
    points: list[dict[str, Any]] = []

    def maybe_add(raw_point: Any, *, evidence_state: str, source_id: str | None = None) -> None:
        p = _endpoint(raw_point)
        if not p:
            return
        ts = _parse_ts(p.get("timestamp")); price = _num(p.get("price"))
        if not ts or not price or ts <= old_end_ts or ts > cutoff:
            return
        breaks = price > old_end_price if direction == "UP" else price < old_end_price
        if not breaks:
            return
        points.append({**p, "direction": direction, "evidence_state": evidence_state,
                       "source_id": source_id, "source_timeframe": parent_tf,
                       "source_freshness": dict(freshness), "canonical_mutation": False})

    for wave in (l1.get("monowaves") or []) if isinstance(l1.get("monowaves"), list) else []:
        if isinstance(wave, Mapping):
            maybe_add(wave.get("end"), evidence_state="OBSERVED_MONOWAVE_ENDPOINT_CANDIDATE",
                      source_id=str(wave.get("id") or "") or None)
    dev_levels = ledger.get("developing_waves") if isinstance(ledger.get("developing_waves"), Mapping) else {}
    for dev in (dev_levels.get("L1") or []) if isinstance(dev_levels.get("L1"), list) else []:
        if not isinstance(dev, Mapping) or str(dev.get("direction") or "").upper() != direction:
            continue
        maybe_add(dev.get("current_extreme"), evidence_state="DEVELOPING_OBSERVED_EXTREME_CANDIDATE",
                  source_id=str((dev.get("start") or {}).get("pivot_id") or "") or None)

    if not points:
        return None
    # Select the most extreme later point in the parent C direction. For ties,
    # retain the latest observed timestamp, not the first discovery occurrence.
    def _development_tiebreak(point: Mapping[str, Any]) -> int:
        return 0 if str(point.get("evidence_state") or "").startswith("DEVELOPING_") else 1
    if direction == "UP":
        chosen = max(points, key=lambda p: (_num(p.get("price")) if _num(p.get("price")) is not None else float("-inf"), _parse_ts(p.get("timestamp")), -_development_tiebreak(p)))
    else:
        chosen = min(points, key=lambda p: (_num(p.get("price")) if _num(p.get("price")) is not None else float("inf"), -_parse_ts(p.get("timestamp")).timestamp(), _development_tiebreak(p)))
    chosen_ts = _parse_ts(chosen.get("timestamp"))
    expected_age = max(0.0, (cutoff - chosen_ts).total_seconds() / 60.0) if chosen_ts else float("inf")
    tolerance = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440, "1W": 10080, "1M": 43200}.get(parent_tf, 1440)
    chosen["is_current_endpoint_candidate"] = expected_age <= tolerance + 1e-6
    chosen["endpoint_age_minutes"] = round(expected_age, 3)
    chosen["allowed_endpoint_age_minutes"] = tolerance
    chosen["prior_c_endpoint"] = dict(c_end_point)
    chosen["policy"] = "FRESH_PARENT_TIMEFRAME_DIRECTIONAL_BREAK_ONLY; CANDIDATE_EVIDENCE; NO_CANONICAL_MUTATION"
    return chosen


def _current_post_parent_trace(sde: Mapping[str, Any], cutoff: datetime, parent_endpoint: Mapping[str, Any] | None,
                               exchange: str = "NSE") -> dict[str, Any] | None:
    """Expose current SDE tail independently when it cannot be assigned to historical C.n labels."""
    end_ts = _parse_ts((parent_endpoint or {}).get("timestamp")) if isinstance(parent_endpoint, Mapping) else None
    if end_ts is None:
        return None
    ledgers = sde.get("timeframes") if isinstance(sde.get("timeframes"), Mapping) else {}
    priority = ("15M", "1H", "3H", "1D")
    records = []
    for pos, tf in enumerate(priority):
        ledger = ledgers.get(tf)
        if not isinstance(ledger, Mapping):
            continue
        latest = _parse_ts(ledger.get("last_observed_bar_timestamp"))
        if not latest or latest > cutoff:
            continue
        freshness = _ledger_freshness(ledger, tf, cutoff, exchange)
        levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
        l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else {}
        waves = l1.get("monowaves") if isinstance(l1.get("monowaves"), list) else []
        post = []
        for w in waves:
            if not isinstance(w, Mapping):
                continue
            a, b = _endpoint(w.get("start")), _endpoint(w.get("end"))
            ta, tb = _parse_ts((a or {}).get("timestamp")), _parse_ts((b or {}).get("timestamp"))
            if not a or not b or not ta or not tb or ta < end_ts or tb > cutoff or tb < ta:
                continue
            post.append({"direction": str(w.get("direction") or "UNKNOWN").upper(),
                         "start": a, "end": b, "confidence": _num(w.get("confidence")),
                         "confirmation_state": str(w.get("confirmation_state") or "UNRESOLVED"),
                         "source_id": str(w.get("id") or "")})
        devs = ledger.get("developing_waves") if isinstance(ledger.get("developing_waves"), Mapping) else {}
        active = []
        for d in devs.get("L1", []) if isinstance(devs.get("L1"), list) else []:
            if not isinstance(d, Mapping):
                continue
            a, b = _endpoint(d.get("start")), _endpoint(d.get("current_extreme"))
            ta, tb = _parse_ts((a or {}).get("timestamp")), _parse_ts((b or {}).get("timestamp"))
            if a and b and ta and tb and ta >= end_ts and tb <= cutoff and tb >= ta:
                active.append({"direction": str(d.get("direction") or "UNKNOWN").upper(),
                               "start": a, "current_extreme": b,
                               "state": "DEVELOPING_MONOWAVE_CANDIDATE", "certifying": False,
                               "source_id": str((d.get("start") or {}).get("pivot_id") or "")})
        records.append({"tf": tf, "position": pos, "latest": latest, "freshness": freshness,
                        "completed": post, "developing": active})
    if not records:
        return None
    # Prefer the most granular fresh trace; if none is fresh, return the most
    # granular available trace explicitly as historical-only evidence.
    fresh_records = [r for r in records if r["freshness"].get("status") == "FRESH"]
    pool = fresh_records if fresh_records else records
    chosen = min(pool, key=lambda r: r["position"])
    return {
        "status": "CURRENT_CANDIDATE_EVIDENCE" if chosen["freshness"].get("status") == "FRESH" else "HISTORICAL_ONLY_STALE_DATA",
        "assignment": "UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED",
        "source_timeframe": chosen["tf"],
        "last_observed_bar_timestamp": chosen["latest"].isoformat(),
        "freshness": chosen["freshness"],
        "completed_monowaves": chosen["completed"][-12:],
        "developing_monowave_candidates": chosen["developing"][-3:],
        "developing_endpoint_semantics": "OBSERVED_INTRABAR_CURRENT_EXTREME_CANDIDATE; NOT_EQUIVALENT_TO_BAR_CLOSE",
        "close_side_endpoint_reconciliation": "SEPARATE_MFE_CLOSE_SIDE_GATE; THIS_TRACE_DOES_NOT_PROMOTE_INTRABAR_EXTREME_TO_CLOSE",
        "reason": "These later SDE L1 swings fall after the selected parent C endpoint and are not relabelled C.n without evidence that the C leg remains active. Developing endpoints are intrabar extremes, not bar closes.",
        "structural_mutation_allowed": False,
    }


def _minor_candidate_payload_hash(payload: Mapping[str, Any]) -> str:
    """Hash the complete payload deterministically, excluding its self-hash field."""
    body = {k: v for k, v in payload.items() if k != "payload_sha256"}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _blocked_minor_candidate_payload(*, status: str, reason: str, cutoff: datetime | None,
                                     parent_timeframe: str = "UNRESOLVED",
                                     source_data_freshness: Mapping[str, Any] | None = None,
                                     sde_status: str = "UNKNOWN") -> dict[str, Any]:
    """Return an auditable zero-hypothesis registry without implying swing scarcity."""
    family_audit = [{
        "pattern_family": family, "display_form": form, "required_group_count": required,
        "generated_candidate_count": 0, "returned_candidate_count": 0,
        "underdetermined_count": 0, "rejected_geometry_count": 0,
        "family_status": "NOT_GENERATED_SOURCE_NOT_ELIGIBLE", "reason": reason,
        "structural_mutation_allowed": False,
    } for family, form, required in MINOR_CORRECTIVE_FAMILIES]
    payload: dict[str, Any] = {
        "engine": _minor_module.ENGINE_VERSION,
        "status": status, "authority": AUTHORITY,
        "source_timeframe": MINOR_CANDIDATE_SOURCE_TIMEFRAME,
        "candidate_source_timeframe": MINOR_CANDIDATE_SOURCE_TIMEFRAME,
        "parent_timeframe": parent_timeframe or "UNRESOLVED",
        "candidate_source_policy": MINOR_CANDIDATE_SOURCE_POLICY,
        "source_data_freshness": dict(source_data_freshness or {"status": status, "reason": reason}),
        "source_trace_audit": {"status": status, "reason": reason, "sde_status": sde_status,
                                "generation_attempted": False, "connected_swing_count_evaluated": False},
        "analysis_cutoff": cutoff.isoformat() if cutoff else None,
        "parent_assignment": "UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED",
        "connected_swing_count": None, "connected_swing_count_evaluated": False,
        "candidate_count": 0, "supported_candidate_count": 0, "candidates": [],
        "family_generation_audit": family_audit,
        "candidate_generation": {"generation_attempted": False,
                                 "reason_code": status,
                                 "one_raw_swing_is_not_automatically_one_structural_wave": True,
                                 "all_required_families_audited_even_when_zero_candidates": True},
        "probability_semantics": {"calibration_status": "NOT_CALIBRATED_NO_OUTCOME_BACKTEST",
                                  "empirical_probability_pct": None,
                                  "note": "No hypothesis weights exist because source eligibility failed; zero is not a family probability."},
        "forecast_freshness": {"status": "BLOCKED_INPUT", "evaluated_at": None,
                                "expired_forecast_item_count": 0,
                                "action": "REFRESH_OR_REPAIR_15M_SOURCE_THEN_RERUN",
                                "immutable_analysis_cutoff_preserved": True},
        "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE",
    }
    payload["payload_sha256"] = _minor_candidate_payload_hash(payload)
    return payload


def _current_15m_minor_candidate_trace(sde: Mapping[str, Any] | None, cutoff: datetime,
                                       exchange: str = "NSE") -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Build minor hypotheses from the 15M L1 ledger only; never substitute 1H/3H/1D."""
    if not isinstance(sde, Mapping) or str(sde.get("status") or "").upper() != "PASS":
        return None, {"status": "BLOCKED_SDE_DISCOVERY_UNAVAILABLE",
                      "reason": "SDE discovery is missing or did not pass; no substitute timeframe was consulted.",
                      "sde_status": str((sde or {}).get("status") or "UNAVAILABLE") if isinstance(sde, Mapping) else "UNAVAILABLE"}
    ledgers = sde.get("timeframes") if isinstance(sde.get("timeframes"), Mapping) else {}
    ledger = ledgers.get(MINOR_CANDIDATE_SOURCE_TIMEFRAME)
    if not isinstance(ledger, Mapping):
        return None, {"status": "BLOCKED_SOURCE_TIMEFRAME_UNAVAILABLE",
                      "reason": "The required 15M SDE ledger is absent; higher-timeframe ledgers are not substituted.",
                      "sde_status": "PASS"}
    latest_raw = ledger.get("last_observed_bar_timestamp")
    latest = _parse_ts(latest_raw)
    if latest is None:
        freshness = {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": latest_raw,
                     "reason": "15M ledger does not attest a valid last-observed-bar timestamp."}
        return None, {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "reason": freshness["reason"],
                      "sde_status": "PASS", "freshness": freshness}
    if latest > cutoff:
        freshness = {"status": "BLOCKED_FUTURE_BAR", "latest_bar": latest.isoformat(),
                     "reason": "The 15M SDE ledger was built using observations later than the immutable cutoff; rebuild SDE from cutoff-filtered OHLC."}
        return None, {"status": "BLOCKED_FUTURE_SOURCE_BAR", "reason": freshness["reason"],
                      "sde_status": "PASS", "freshness": freshness}
    freshness = _ledger_freshness(ledger, MINOR_CANDIDATE_SOURCE_TIMEFRAME, cutoff, exchange)
    freshness_status = str(freshness.get("status") or "").upper()
    # A known-stale but cutoff-safe ledger may still describe historical structure.
    # Only freshness-dependent projections are withheld. Unknown freshness, future
    # bars, or unparseable cutoff evidence remain hard blocks; no timeframe fallback.
    historical_only = freshness_status == "BLOCKED_STALE_SUBDIVISION_DATA"
    if freshness_status != "FRESH" and not historical_only:
        mapped = "BLOCKED_STALE_SOURCE_OHLC" if freshness_status == "BLOCKED_STALE_SUBDIVISION_DATA" else str(freshness.get("status") or "BLOCKED_FRESHNESS_UNVERIFIED")
        return None, {"status": mapped, "reason": str(freshness.get("reason") or "The 15M source did not pass source eligibility; higher timeframe fallback is forbidden."),
                      "sde_status": "PASS", "freshness": freshness}
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else None
    if not isinstance(l1, Mapping) or not isinstance(l1.get("monowaves"), list):
        return None, {"status": "BLOCKED_NO_L1_SWING_LEDGER",
                      "reason": "The 15M SDE ledger is fresh but contains no L1 monowave ledger; connected swings were not evaluated.",
                      "sde_status": "PASS", "freshness": freshness}
    completed: list[dict[str, Any]] = []
    for wave in l1.get("monowaves") or []:
        if not isinstance(wave, Mapping):
            continue
        a, b = _endpoint(wave.get("start")), _endpoint(wave.get("end"))
        ta, tb = _parse_ts((a or {}).get("timestamp")), _parse_ts((b or {}).get("timestamp"))
        if not a or not b or not ta or not tb:
            continue
        if tb > cutoff or ta > cutoff:
            freshness = {**freshness, "status": "BLOCKED_FUTURE_BAR",
                         "reason": "A 15M L1 swing endpoint exceeds the immutable cutoff; rebuilding SDE after cutoff filtering is required."}
            return None, {"status": "BLOCKED_FUTURE_SOURCE_BAR", "reason": freshness["reason"],
                          "sde_status": "PASS", "freshness": freshness}
        if tb > latest or ta > latest:
            freshness = {**freshness, "status": "BLOCKED_SOURCE_TRACE_INCONSISTENT",
                         "reason": "A 15M swing endpoint occurs after the SDE ledger's attested last-observed bar; the trace is internally inconsistent and cannot be used even for historical geometry."}
            return None, {"status": "BLOCKED_SOURCE_TRACE_INCONSISTENT", "reason": freshness["reason"],
                          "sde_status": "PASS", "freshness": freshness}
        if tb < ta:
            continue
        completed.append({"source_id": str(wave.get("id") or ""),
                          "direction": str(wave.get("direction") or "UNKNOWN").upper(),
                          "start": a, "end": b,
                          "confidence": _num(wave.get("confidence")),
                          "confirmation_state": str(wave.get("confirmation_state") or "UNRESOLVED")})
    devs = ledger.get("developing_waves") if isinstance(ledger.get("developing_waves"), Mapping) else {}
    developing: list[dict[str, Any]] = []
    for row in devs.get("L1", []) if isinstance(devs.get("L1"), list) else []:
        if not isinstance(row, Mapping):
            continue
        a, b = _endpoint(row.get("start")), _endpoint(row.get("current_extreme"))
        ta, tb = _parse_ts((a or {}).get("timestamp")), _parse_ts((b or {}).get("timestamp"))
        if not a or not b or not ta or not tb:
            continue
        if tb > cutoff or ta > cutoff:
            freshness = {**freshness, "status": "BLOCKED_FUTURE_BAR",
                         "reason": "A developing 15M endpoint exceeds the immutable cutoff; no candidates were generated."}
            return None, {"status": "BLOCKED_FUTURE_SOURCE_BAR", "reason": freshness["reason"],
                          "sde_status": "PASS", "freshness": freshness}
        if tb > latest or ta > latest:
            freshness = {**freshness, "status": "BLOCKED_SOURCE_TRACE_INCONSISTENT",
                         "reason": "A developing 15M endpoint occurs after the SDE ledger's attested last-observed bar; the trace is internally inconsistent and cannot be used even for historical geometry."}
            return None, {"status": "BLOCKED_SOURCE_TRACE_INCONSISTENT", "reason": freshness["reason"],
                          "sde_status": "PASS", "freshness": freshness}
        if tb < ta:
            continue
        developing.append({"source_id": str(row.get("id") or (row.get("start") or {}).get("pivot_id") or ""),
                           "direction": str(row.get("direction") or "UNKNOWN").upper(),
                           "start": a, "current_extreme": b,
                           "state": "DEVELOPING_MONOWAVE_CANDIDATE"})
    if not completed and not developing:
        return None, {"status": "BLOCKED_NO_L1_SWINGS", "reason": "The 15M L1 ledger has no valid completed or developing swing records after timestamp/cutoff validation; connected swings could not be evaluated.",
                      "sde_status": "PASS", "freshness": freshness,
                      "historical_only": historical_only,
                      "eligible_completed_swing_records": 0,
                      "eligible_developing_swing_records": 0}
    trace = {
        "status": "HISTORICAL_ONLY_STALE_DATA" if historical_only else "CURRENT_CANDIDATE_EVIDENCE",
        "historical_only": historical_only,
        "freshness": freshness,
        "source_timeframe": MINOR_CANDIDATE_SOURCE_TIMEFRAME,
        "source_sde_level": "L1",
        "source_ledger_sha256": ledger.get("ledger_sha256"),
        "assignment": "UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED",
        "last_observed_bar_timestamp": latest.isoformat(),
        "completed_monowaves": completed[-120:],
        "developing_monowave_candidates": developing[-12:],
        "developing_endpoint_semantics": "OBSERVED_INTRABAR_CURRENT_EXTREME_CANDIDATE; NOT_EQUIVALENT_TO_BAR_CLOSE",
        "close_side_endpoint_reconciliation": "SEPARATE_MFE_CLOSE_SIDE_GATE; THIS_TRACE_DOES_NOT_PROMOTE_INTRABAR_EXTREME_TO_CLOSE",
        "reason": ("Historical-only 15M L1 swings retained for scenario-local geometry; current targets, invalidations, and ETA are forbidden until fresh OHLC is loaded."
                   if historical_only else "Current 15M L1 swings; independent of parent-C endpoint selection and MFE role reconciliation."),
        "structural_mutation_allowed": False,
    }
    return trace, {"status": "HISTORICAL_ONLY_STALE_SOURCE_OHLC" if historical_only else "FRESH",
                   "reason": str(freshness.get("reason") if historical_only else "15M source ledger passed freshness, timestamp, and cutoff gates."),
                   "historical_only": historical_only,
                   "sde_status": "PASS", "freshness": freshness,
                   "latest_bar": latest.isoformat(), "eligible_completed_swing_records": len(completed),
                   "eligible_developing_swing_records": len(developing)}


def _infer_parent_timeframe(structural: Mapping[str, Any] | None, selected_subwave: Mapping[str, Any] | None = None) -> str:
    """Resolve parent timeframe without borrowing the minor-candidate source timeframe."""
    rows = _scenario_rows(structural) if isinstance(structural, Mapping) else []
    rows.sort(key=lambda x: (0 if str(x.get("classification") or "").upper() == "PRIMARY" else 1,
                             int(x.get("rank") or 999), str(x.get("id") or "")))
    for row in rows:
        tf = str(row.get("timeframe") or row.get("parent_timeframe") or "").upper()
        if tf:
            return tf
    if isinstance(selected_subwave, Mapping):
        tf = str(selected_subwave.get("parent_timeframe") or "").upper()
        if tf:
            return tf
    return "UNRESOLVED"


def _candidate_for_scenario(scenario: Mapping[str, Any], sde: Mapping[str, Any], cutoff: datetime, mfe_mtf: Mapping[str, Any], exchange: str = "NSE") -> dict[str, Any] | None:
    c_leg = _find_c_leg(scenario)
    if not c_leg:
        return None
    c_start_point = _endpoint(c_leg.get("start"))
    original_c_end_point = _endpoint(c_leg.get("end"))
    if not c_start_point or not original_c_end_point:
        return None
    c_start = _parse_ts(c_start_point.get("timestamp"))
    original_c_end = _parse_ts(original_c_end_point.get("timestamp"))
    if not c_start or not original_c_end or original_c_end > cutoff or c_start > cutoff:
        return None
    sid = str(scenario.get("id") or scenario.get("scenario_id") or "")
    mfe_forecasts = _mfe_forecasts(mfe_mtf, sid)
    mfe_claims_c_developing = any(
        "C" in str(row.get("current_leg") or "").upper()
        and "DEVELOPING" in str(row.get("current_leg") or "").upper()
        for row in mfe_forecasts
    )
    explicitly_developing = _explicit_c_developing(scenario, c_leg)
    parent_tf = str(scenario.get("timeframe") or "1D").upper()
    current_endpoint_tolerance = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440, "1W": 10080, "1M": 43200}.get(parent_tf, 1440)

    # If later fresh parent-timeframe evidence makes a more-extreme point in the
    # same direction as C, the old endpoint is no longer the only viable endpoint
    # candidate. Retain the old canonical point and expose the extension separately;
    # this is candidate evidence, never a canonical structural mutation.
    endpoint_extension = _directional_c_endpoint_extension(
        sde, c_start_point, original_c_end_point, cutoff, parent_tf, exchange
    )
    c_end_point = dict(endpoint_extension) if endpoint_extension else dict(original_c_end_point)
    c_end = _parse_ts(c_end_point.get("timestamp"))
    if not c_end or c_end > cutoff:
        return None
    endpoint_age_minutes = max(0.0, (cutoff - c_end).total_seconds() / 60.0)
    original_endpoint_age_minutes = max(0.0, (cutoff - original_c_end).total_seconds() / 60.0)
    parent_c_endpoint_stale = endpoint_age_minutes > current_endpoint_tolerance
    extension_is_current = bool(endpoint_extension and endpoint_extension.get("is_current_endpoint_candidate"))
    extension_is_developing = bool(extension_is_current and str(endpoint_extension.get("evidence_state") or "").startswith("DEVELOPING_"))
    # MFE can corroborate, but cannot alone create, a new parent endpoint. Fresh
    # directional-break evidence can extend the candidate parent window without
    # altering the canonical scenario geometry.
    developing_signal = bool(explicitly_developing or mfe_claims_c_developing)
    developing_endpoint_mismatch = bool(developing_signal and parent_c_endpoint_stale and not extension_is_current)
    c_is_developing = bool(extension_is_developing or (developing_signal and not parent_c_endpoint_stale and not endpoint_extension))
    # For an endpoint extension, the child window ends at the actual observed
    # extreme, not at an imagined future cutoff. Otherwise the existing explicit
    # developing-state semantics remain in force.
    window_end = c_end if endpoint_extension else (cutoff if c_is_developing else c_end)
    ledgers = sde.get("timeframes") if isinstance(sde.get("timeframes"), Mapping) else {}
    search_tfs = TF_FALLBACK.get(parent_tf, [parent_tf, "1H", "15M"])
    timeframes: list[tuple[int, int, bool, bool, str, dict[str, Any], dict[str, Any]]] = []
    for position, tf in enumerate(search_tfs):
        ledger = ledgers.get(tf)
        if not isinstance(ledger, Mapping):
            continue
        freshness = _ledger_freshness(ledger, tf, cutoff, exchange)
        fresh = freshness.get("status") == "FRESH"
        completed = _contained_waves(ledger, c_start, window_end)
        # Developing pivots are current evidence only if the source OHLC reaches
        # the latest expected completed bar. Stale frames may still contribute a
        # clearly historical partial sequence, never a current target/ETA.
        developing = _developing_wave(ledger, c_start, cutoff) if c_is_developing and fresh else None
        has_dev = bool(developing)
        timeframes.append((len(completed), -position, has_dev, fresh, tf, dict(ledger), freshness))
    if not timeframes:
        return {
            "scenario_id": sid, "pattern_family": scenario.get("pattern_family"), "parent_timeframe": parent_tf,
            "status": "LIMITED_NO_SDE_TIMEFRAME_LEDGER", "current_subwave_candidate": None,
            "completed_subwaves": [], "next_monowave_projection": None,
            "next_monowave_forecasts": mfe_forecasts,
            "structural_mutation_allowed": False,
        }
    # Parent subdivision needs the richest available *contained* child sequence.
    # Freshness gates current labels/projections separately; it must not suppress
    # otherwise-valid historical child enumeration from a higher-resolution frame.
    timeframes.sort(key=lambda x: (x[0], x[3], x[1]), reverse=True)
    _, _, has_fresh_developing, source_fresh, source_tf, ledger, source_freshness = timeframes[0]
    completed_raw = _contained_waves(ledger, c_start, window_end)
    completed = []
    for i, w in enumerate(completed_raw, 1):
        completed.append({
            "label": f"C.{i}",
            "state": "COMPLETED_MONOWAVE_CANDIDATE" if w.get("confirmation_state") == "CONFIRMED" else "EMERGING_MONOWAVE_CANDIDATE",
            **w,
        })
    developing = _developing_wave(ledger, c_start, cutoff) if c_is_developing and source_fresh else None
    coverage_audit = _sequence_coverage_audit(completed, c_start_point, c_end_point, developing=developing)
    active = None
    if developing:
        active = {
            "label": f"C.{len(completed) + 1}",
            "display_label": f"C.{len(completed) + 1} (DEVELOPING CANDIDATE)",
            **developing,
            "position_semantics": "ORDINAL_SUBDIVISION_CANDIDATE_NOT_ADJUDICATED_NEELY_LABEL",
        }
    projection = _next_projection(ledger, developing, forecast_anchor=cutoff, exchange=exchange)
    if developing_endpoint_mismatch:
        projection = {"status": "BLOCKED_PARENT_CHILD_WINDOW_MISMATCH", "target": None, "time_window": None,
                      "reason": "A parent/MFE developing-C claim conflicts with an endpoint older than the parent-timeframe freshness tolerance.",
                      "authority": AUTHORITY}
    elif parent_c_endpoint_stale:
        projection = {"status": "BLOCKED_PARENT_C_WAVE_NOT_CURRENT", "target": None, "time_window": None,
                      "reason": "The parent C endpoint predates the immutable cutoff beyond its timeframe tolerance. Historical child segmentation may be inspected, but no current next-monowave target/ETA is emitted.",
                      "geometry_errors": list(coverage_audit.get("boundary_errors") or []), "authority": AUTHORITY}
    elif not source_fresh:
        projection = {"status": "BLOCKED_STALE_SUBDIVISION_DATA", "target": None, "time_window": None,
                      "reason": str(source_freshness.get("reason") or "Subdivision source data is stale or freshness cannot be verified."),
                      "source_timeframe": source_tf, "source_freshness": source_freshness,
                      "geometry_errors": list(coverage_audit.get("boundary_errors") or []), "authority": AUTHORITY}
    elif not coverage_audit.get("current_forecast_geometry_allowed"):
        projection = {"status": "BLOCKED_PARENT_CHILD_GEOMETRY", "target": None, "time_window": None,
                      "reason": "Child pivots do not match the effective parent C start/end boundaries and/or are not contiguous. The enumerated sequence is retained as partial candidate evidence; no projection is emitted.",
                      "geometry_errors": list(coverage_audit.get("boundary_errors") or []),
                      "authority": AUTHORITY}
    internal_assessments = _classify_recent_internal_sequences(completed)
    if developing_endpoint_mismatch:
        status = "BLOCKED_PARENT_CHILD_WINDOW_MISMATCH"
    elif parent_c_endpoint_stale:
        status = "HISTORICAL_SUBDIVISION_ONLY"
    elif not source_fresh:
        status = "LIMITED_STALE_SUBDIVISION_DATA"
    elif not coverage_audit.get("current_forecast_geometry_allowed"):
        status = "LIMITED_PARTIAL_PARENT_CHILD_COVERAGE"
    elif len(completed) < 3:
        status = "LIMITED_INSUFFICIENT_CHILD_MONOWAVES"
    else:
        status = "ACTIVE"
    return {
        "scenario_id": sid,
        "candidate_id": scenario.get("candidate_id"),
        "scenario_rank": scenario.get("rank"),
        "pattern_family": scenario.get("pattern_family"),
        "scenario_classification": scenario.get("classification"),
        "parent_timeframe": parent_tf,
        "c_wave_window": {
            "start": c_start_point,
            "canonical_parent_c_endpoint": original_c_end_point,
            "observed_c_endpoint": c_end_point,
            "analysis_window_end": window_end.isoformat(),
            "developing_assumption": bool(c_is_developing),
            "endpoint_extension_status": "DIRECTIONAL_BREAK_CANDIDATE" if endpoint_extension else "NO_LATER_DIRECTIONAL_BREAK_EVIDENCE",
        },
        "parent_child_geometry_audit": {
            "status": "BLOCKED_PARENT_CHILD_WINDOW_MISMATCH" if developing_endpoint_mismatch else "PARENT_C_ENDPOINT_PRECEDES_CUTOFF" if parent_c_endpoint_stale else "BLOCKED_PARENT_CHILD_GEOMETRY" if not coverage_audit.get("current_forecast_geometry_allowed") else "C_ENDPOINT_EXTENDED_BY_DIRECTIONAL_BREAK_CANDIDATE" if endpoint_extension else "PARENT_WINDOW_ENFORCED",
            "parent_c_start": c_start_point, "parent_c_end": c_end_point,
            "canonical_parent_c_endpoint": original_c_end_point,
            "parent_c_endpoint_extension_evidence": endpoint_extension,
            "analysis_cutoff": cutoff.isoformat(), "endpoint_age_minutes": round(endpoint_age_minutes, 3),
            "original_endpoint_age_minutes": round(original_endpoint_age_minutes, 3),
            "explicit_parent_developing_state": explicitly_developing,
            "mfe_developing_claim_is_non_authoritative": mfe_claims_c_developing,
            "parent_c_endpoint_stale": parent_c_endpoint_stale,
            "current_forecast_allowed": bool(coverage_audit.get("current_forecast_geometry_allowed") and not parent_c_endpoint_stale and source_fresh),
            "child_window_end": window_end.isoformat(),
            "parent_child_geometry_pass": bool(coverage_audit.get("current_forecast_geometry_allowed")),
            "partial_sequence_retained": not bool(coverage_audit.get("current_forecast_geometry_allowed")),
            "policy": "CHILD_BOUNDARY_PIVOTS_MUST_MATCH_PARENT_PRICE_AND_TIMESTAMP; NONMATCHING_SEQUENCE_RETAINED_AS_PARTIAL_CANDIDATE; NO_FORECAST_UNLESS_GEOMETRY_PASS; DIRECTIONAL_EXTENSION_IS_CANDIDATE_ONLY",
        },
        "child_sequence_coverage_audit": coverage_audit,
        "source_timeframe": source_tf,
        "source_degree": "L1",
        "source_timeframe_freshness": source_freshness,
        "minimum_completed_subwaves_for_active_subdivision": 3,
        "status": status,
        "completed_subwave_count": len(completed),
        "completed_subwaves": completed,
        "current_subwave_candidate": active,
        "internal_structure_assessments": internal_assessments,
        "next_monowave_projection": projection,
        "next_monowave_forecasts": mfe_forecasts,
        "interpretation": "C.n labels are chronological ordinal subdivisions mapped from SDE-1.1 monowaves. They are candidate subdivisions, not certified Glenn Neely :3/:5 labels or canonical current_wave identity.",
        "mapping_policy": "SAME-TIMEFRAME L1 FIRST; LOWER TIMEFRAME FALLBACK; WHOLE-ENDPOINT CONTAINMENT; IMMUTABLE-CUTOFF-BOUNDED; CANONICAL-PARENT-ENDPOINT-PRESERVED; FRESH_DIRECTIONAL_BREAK_MAY_CREATE_NONCANONICAL_ENDPOINT_CANDIDATE; STALE-SUBDIVISION-SOURCE-BLOCKS-CURRENT-FORECAST",
        "structural_mutation_allowed": False,
    }


def build_subwave_analysis(*, structural: Mapping[str, Any] | None, sde: Mapping[str, Any] | None,
                           mfe_mtf: Mapping[str, Any] | None = None, analysis_cutoff: Any = None,
                           exchange: str = "NSE", frames: Mapping[str, Any] | None = None,
                           progress_callback: Callable[[Mapping[str, Any]], Any] | None = None) -> dict[str, Any]:
    """Build parent-linked subwaves and an independent, fixed-15M corrective registry.

    Parent C-wave resolution and MFE cross-engine reconciliation can block their own
    outputs, but neither is allowed to suppress the separately audited 15M minor
    corrective candidate set. No higher timeframe substitutes for a missing/stale 15M
    source. An independent recursive MTF monowave forecast is built from a separate,
    cutoff-bounded forecast-only snapshot and never mutates canonical structural state.
    """
    import time as _time
    _execution_started = _time.perf_counter()
    def _progress(phase: str, status: str, **detail: Any) -> None:
        if progress_callback is None:
            return
        try:
            progress_callback({"phase": phase, "status": status, **detail})
        except Exception:
            return
    cutoff = _parse_ts(analysis_cutoff)
    if cutoff is None:
        # Derive from actual SDE observations only. Never use wall-clock time.
        observed: list[datetime] = []
        if isinstance(sde, Mapping):
            for ledger in (sde.get("timeframes") or {}).values() if isinstance(sde.get("timeframes"), Mapping) else []:
                levels = ledger.get("levels") if isinstance(ledger, Mapping) and isinstance(ledger.get("levels"), Mapping) else {}
                devs = (ledger.get("developing_waves") or {}) if isinstance(ledger, Mapping) else {}
                for wave_rows in devs.values() if isinstance(devs, Mapping) else []:
                    for row in wave_rows if isinstance(wave_rows, list) else []:
                        stamp = _parse_ts(((row or {}).get("current_extreme") or {}).get("timestamp")) if isinstance(row, Mapping) else None
                        if stamp:
                            observed.append(stamp)
                for level in levels.values() if isinstance(levels, Mapping) else []:
                    for wave in (level.get("monowaves") or []) if isinstance(level, Mapping) else []:
                        stamp = _parse_ts(((wave or {}).get("end") or {}).get("timestamp")) if isinstance(wave, Mapping) else None
                        if stamp:
                            observed.append(stamp)
        cutoff = max(observed) if observed else None

    parent_timeframe = _infer_parent_timeframe(structural)
    if cutoff is None:
        blocked_minor = _blocked_minor_candidate_payload(
            status="BLOCKED_NO_VALID_CUTOFF",
            reason="No immutable analysis cutoff could be resolved from an explicit argument or actual SDE observations.",
            cutoff=None, parent_timeframe=parent_timeframe,
            sde_status=str((sde or {}).get("status") or "UNKNOWN") if isinstance(sde, Mapping) else "UNAVAILABLE")
        return {"engine": ENGINE_VERSION, "status": "LIMITED_NO_VALID_CUTOFF", "authority": AUTHORITY,
                "analysis_cutoff": None, "candidate_count": 0, "candidates": [],
                "current_unassigned_monowave_trace": None,
                "current_leg_structural_candidates": blocked_minor,
                "recursive_mtf_forecast": {"engine": "RECURSIVE-MTF-MONOWAVE-FORECAST-1.0", "status": "BLOCKED_NO_IMMUTABLE_CUTOFF", "authority": "PROVISIONAL_FORECAST_EVIDENCE_ONLY", "timeframes": [], "structural_mutation_allowed": False},
                "policy": {"minor_candidate_source_policy": MINOR_CANDIDATE_SOURCE_POLICY,
                           "mfe_reconciliation_may_suppress_minor_candidates": False},
                "structural_mutation_allowed": False}

    sde_valid = isinstance(sde, Mapping) and str(sde.get("status") or "").upper() == "PASS"
    rows = _scenario_rows(structural) if isinstance(structural, Mapping) else []
    rows.sort(key=lambda scenario: (0 if str(scenario.get("classification") or "").upper() == "PRIMARY" else 1,
                                    int(scenario.get("rank") or 999), str(scenario.get("id") or "")))
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    _progress("PARENT_SCENARIO_SCAN", "RUNNING", total_scenarios=len(rows))
    mfe = mfe_mtf if isinstance(mfe_mtf, Mapping) else {}
    if sde_valid:
        for scenario in rows:
            cand = _candidate_for_scenario(scenario, sde, cutoff, mfe, exchange=exchange)
            if not cand:
                continue
            geom = cand.get("c_wave_window") or {}
            start = ((geom.get("start") or {}).get("timestamp")) if isinstance(geom, Mapping) else None
            key = (str(cand.get("pattern_family")), str(start), str(cand.get("source_timeframe")),
                   tuple((x.get("start") or {}).get("timestamp") for x in cand.get("completed_subwaves", [])))
            if key in seen:
                continue
            seen.add(key)
            out.append(cand)

    def _candidate_selection_key(candidate: Mapping[str, Any]) -> tuple[Any, ...]:
        geom = candidate.get("c_wave_window") if isinstance(candidate.get("c_wave_window"), Mapping) else {}
        endpoint = geom.get("observed_c_endpoint") if isinstance(geom.get("observed_c_endpoint"), Mapping) else {}
        start = geom.get("start") if isinstance(geom.get("start"), Mapping) else {}
        endpoint_ts = _parse_ts(endpoint.get("timestamp"))
        start_ts = _parse_ts(start.get("timestamp"))
        audit = candidate.get("parent_child_geometry_audit") if isinstance(candidate.get("parent_child_geometry_audit"), Mapping) else {}
        ext = audit.get("parent_c_endpoint_extension_evidence") if isinstance(audit.get("parent_c_endpoint_extension_evidence"), Mapping) else {}
        current_extension = bool(ext and ext.get("is_current_endpoint_candidate"))
        current_eligible = bool(audit.get("current_forecast_allowed"))
        primary = str(candidate.get("scenario_classification") or "").upper() == "PRIMARY"
        return (0 if current_extension else 1, 0 if current_eligible else 1,
                -(endpoint_ts.timestamp() if endpoint_ts else -1.0),
                -(start_ts.timestamp() if start_ts else -1.0), 0 if primary else 1,
                int(candidate.get("scenario_rank") or 999),
                -int(candidate.get("completed_subwave_count") or 0), str(candidate.get("scenario_id") or ""))

    out.sort(key=_candidate_selection_key)
    _progress("PARENT_SCENARIO_SCAN", "COMPLETE", total_scenarios=len(rows), candidate_count=len(out))
    out = out[:6]
    selected = out[0] if out else None
    selected_c_endpoint = None
    if isinstance(selected, Mapping):
        window = selected.get("c_wave_window") if isinstance(selected.get("c_wave_window"), Mapping) else {}
        selected_c_endpoint = window.get("observed_c_endpoint") if isinstance(window.get("observed_c_endpoint"), Mapping) else None
    # This trace remains parent-C-relative for C.n bookkeeping only. It is no longer
    # the source of the independent minor candidate registry.
    current_unassigned_trace = _current_post_parent_trace(sde, cutoff, selected_c_endpoint, exchange=exchange) if sde_valid else None
    _progress("FIXED_15M_TRACE", "RUNNING", source_timeframe=MINOR_CANDIDATE_SOURCE_TIMEFRAME)
    if sde_valid:
        candidate_trace, source_audit = _current_15m_minor_candidate_trace(sde, cutoff, exchange=exchange)
    else:
        candidate_trace, source_audit = None, {
            "status": "BLOCKED_SDE_DISCOVERY_UNAVAILABLE",
            "reason": "SDE discovery is missing or did not pass; 15M candidate generation is independently blocked without timeframe substitution.",
            "sde_status": str((sde or {}).get("status") or "UNAVAILABLE") if isinstance(sde, Mapping) else "UNAVAILABLE"}
    _progress("FIXED_15M_TRACE", "COMPLETE", source_status=source_audit.get("status"),
              completed_swings=source_audit.get("eligible_completed_swing_records", 0),
              developing_swings=source_audit.get("eligible_developing_swing_records", 0))
    parent_timeframe = _infer_parent_timeframe(structural, selected)
    if candidate_trace is not None:
        current_leg_structural_candidates = _generate_current_corrective_candidates(
            candidate_trace, analysis_cutoff=cutoff.isoformat(),
            parent_assignment="UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED",
            sde_discovery=sde, source_sde_level=str(candidate_trace.get("source_sde_level") or "L1"))
        historical_only = bool(candidate_trace.get("historical_only"))
        # A stale but cutoff-safe 15M trace can support historical candidate maps,
        # but may not support a present-tense child-wave claim or forecast.
        if historical_only:
            count = int(current_leg_structural_candidates.get("candidate_count") or 0)
            current_leg_structural_candidates["status"] = (
                "HISTORICAL_ONLY_CANDIDATES_GENERATED" if count else
                "HISTORICAL_ONLY_INSUFFICIENT_CONNECTED_SWINGS" if current_leg_structural_candidates.get("status") == "LIMITED_INSUFFICIENT_CONNECTED_SWINGS" else
                "HISTORICAL_ONLY_NO_SUPPORTED_CANDIDATES")
            current_leg_structural_candidates["historical_only"] = True
            current_leg_structural_candidates["historical_only_reason"] = str(source_audit.get("reason") or "Source OHLC is stale.")
            current_leg_structural_candidates["forecast_freshness"] = {
                "status": "BLOCKED_STALE_SOURCE_OHLC", "evaluated_at": cutoff.isoformat(),
                "expired_forecast_item_count": 0,
                "action": "REFRESH_15M_OHLC_AND_RERUN_BEFORE_USING_CURRENT_TARGETS_OR_ETA",
                "reason": "Historical wave geometry is displayed; current target, invalidation, and ETA projections are withheld because the 15M source does not reach the latest expected completed bar.",
                "immutable_analysis_cutoff_preserved": True,
            }
            current_leg_structural_candidates["candidate_generation"] = {
                **(current_leg_structural_candidates.get("candidate_generation") or {}),
                "generation_attempted": True,
                "historical_geometry_only": True,
                "forecast_generation_attempted": False,
                "forecast_reason": "BLOCKED_STALE_SOURCE_OHLC",
            }
            current_leg_structural_candidates["forecast_policy"] = "HISTORICAL_GEOMETRY_ONLY; CURRENT_TARGETS_INVALIDATIONS_AND_ETA_WITHHELD_UNTIL_FRESH_15M_OHLC"
        current_leg_structural_candidates["candidate_source_timeframe"] = MINOR_CANDIDATE_SOURCE_TIMEFRAME
        current_leg_structural_candidates["parent_timeframe"] = parent_timeframe
        current_leg_structural_candidates["connected_swing_count_evaluated"] = True
        current_leg_structural_candidates["candidate_source_policy"] = MINOR_CANDIDATE_SOURCE_POLICY
        current_leg_structural_candidates["source_data_freshness"] = dict(source_audit.get("freshness") or {"status": "FRESH", "reason": source_audit.get("reason")})
        current_leg_structural_candidates["source_trace_audit"] = {
            **source_audit,
            "generation_attempted": True,
            "connected_swing_count_evaluated": True,
            "candidate_source_timeframe": MINOR_CANDIDATE_SOURCE_TIMEFRAME,
            "parent_timeframe": parent_timeframe,
            "candidate_count": int(current_leg_structural_candidates.get("candidate_count") or 0),
        }
        current_leg_structural_candidates["payload_sha256"] = _minor_candidate_payload_hash(current_leg_structural_candidates)
    else:
        current_leg_structural_candidates = _blocked_minor_candidate_payload(
            status=str(source_audit.get("status") or "BLOCKED_SOURCE_NOT_ELIGIBLE"),
            reason=str(source_audit.get("reason") or "The fixed 15M candidate source did not pass its eligibility gate."),
            cutoff=cutoff, parent_timeframe=parent_timeframe,
            source_data_freshness=source_audit.get("freshness") if isinstance(source_audit.get("freshness"), Mapping) else source_audit,
            sde_status=str(source_audit.get("sde_status") or "UNKNOWN"))
        current_leg_structural_candidates["source_trace_audit"].update({
            "candidate_source_timeframe": MINOR_CANDIDATE_SOURCE_TIMEFRAME,
            "parent_timeframe": parent_timeframe,
        })
        current_leg_structural_candidates["payload_sha256"] = _minor_candidate_payload_hash(current_leg_structural_candidates)

    # Independent recursive multi-timeframe forecast: this layer does not depend
    # on the selected historical parent C endpoint and is forecast-only by contract.
    try:
        _recursive_mod = importlib.util.spec_from_file_location(
            "neowave_recursive_mtf_monowave_forecast",
            Path(__file__).with_name("recursive_mtf_monowave_forecast.py"),
        )
        if _recursive_mod is None or _recursive_mod.loader is None:
            raise ImportError("Recursive MTF monowave forecast module could not be loaded")
        _recursive_module = importlib.util.module_from_spec(_recursive_mod)
        sys.modules["neowave_recursive_mtf_monowave_forecast"] = _recursive_module
        _recursive_mod.loader.exec_module(_recursive_module)
        _progress("RECURSIVE_MTF_FORECAST", "RUNNING", expected_timeframes=["1M", "1W", "1D", "3H", "1H", "15M"],
                  precomputed_sde_available=bool(sde_valid))
        _recursive_mtf_forecast = _recursive_module.build_recursive_mtf_forecast(
            frames=frames or {}, analysis_cutoff=cutoff.isoformat(), exchange=exchange,
            precomputed_sde=sde if sde_valid else None,
            progress_callback=lambda event: _progress("RECURSIVE_MTF_" + str(event.get("phase") or "PROGRESS"),
                str(event.get("status") or "RUNNING"), **{k:v for k,v in event.items() if k not in {"phase", "status"}}))
        _progress("RECURSIVE_MTF_FORECAST", "COMPLETE",
                  recursive_forecast_status=_recursive_mtf_forecast.get("status"),
                  reused_timeframes=((_recursive_mtf_forecast.get("sde_ledger_reuse_audit") or {}).get("reused_timeframes") or []),
                  rediscovered_timeframes=((_recursive_mtf_forecast.get("sde_ledger_reuse_audit") or {}).get("rediscovered_timeframes") or []))
    except Exception as _recursive_exc:
        _recursive_mtf_forecast = {
            "engine": "RECURSIVE-MTF-MONOWAVE-FORECAST-1.0",
            "status": "FAILED_VALIDATION", "authority": "PROVISIONAL_FORECAST_EVIDENCE_ONLY",
            "timeframes": [], "error": f"{type(_recursive_exc).__name__}: {_recursive_exc}",
            "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE",
        }

    selected_status = str((selected or {}).get("status") or "")
    if selected_status == "ACTIVE":
        top_status = "ACTIVE"
    elif selected_status in {"BLOCKED_PARENT_CHILD_WINDOW_MISMATCH", "LIMITED_PARTIAL_PARENT_CHILD_COVERAGE", "HISTORICAL_SUBDIVISION_ONLY", "LIMITED_STALE_SUBDIVISION_DATA", "LIMITED_INSUFFICIENT_CHILD_MONOWAVES", "LIMITED_SDE_DISCOVERY_UNAVAILABLE"}:
        top_status = selected_status
    else:
        top_status = "LIMITED_NO_RESOLVED_C_WAVE_SUBDIVISION"
    body = {
        "engine": ENGINE_VERSION,
        "status": top_status,
        "authority": AUTHORITY,
        "analysis_cutoff": cutoff.isoformat(),
        "candidate_count": len(out),
        "selected_candidate_scenario_id": selected.get("scenario_id") if selected else None,
        "selected_candidate": selected,
        "candidates": out,
        "current_unassigned_monowave_trace": current_unassigned_trace,
        "current_leg_structural_candidates": current_leg_structural_candidates,
        "recursive_mtf_forecast": _recursive_mtf_forecast,
        "policy": {
            "subwave_labels_are_ordinal_candidates": True,
            "no_certified_neely_count_emitted": True,
            "next_monowave_projection_is_historical_quantile_not_source_rule_target": True,
            "recursive_mtf_forecast_is_independent_of_parent_c_endpoint": True,
            "recursive_mtf_forecast_uses_forecast_only_derived_partial_bars_with_provenance": True,
            "forecast_timing": "EXCHANGE_SESSION_AWARE; ETAS_WITHHELD_IF_HOLIDAY_CALENDAR_COVERAGE_UNAVAILABLE",
            "parent_child_geometry": "EXACT_PRICE_AND_TIMESTAMP_BOUNDARIES_PLUS_CONTIGUITY; PARTIAL_SEQUENCE_RETAINED; CURRENT_FORECAST_REQUIRES_PARENT_START_AND_END_LINKAGE",
            "current_post_parent_trace": "CURRENT_SDE_SWINGS_AFTER_SELECTED_C_ENDPOINT_ARE_EXPOSED_SEPARATELY_AND_NEVER_MISLABELED_C_N_WITHOUT_EXTENSION_EVIDENCE",
            "minor_structure_candidates": "INDEPENDENT_FIXED_15M_TRACE; ENUMERATE_ZIGZAG_FLAT_DOUBLE_TRIPLE_TRIANGLE_DIAMETRIC_SYMMETRICAL; AUDIT_SOURCE_BLOCKS_EXPLICITLY; NEVER_FALL_BACK_TO_HIGHER_TIMEFRAME; NONCERTIFYING",
            "minor_candidate_source_policy": MINOR_CANDIDATE_SOURCE_POLICY,
            "candidate_source_timeframe": MINOR_CANDIDATE_SOURCE_TIMEFRAME,
            "parent_timeframe": parent_timeframe,
            "mfe_reconciliation_may_suppress_minor_candidates": False,
            "sequence_coverage": "REPORT_FULL_VS_PARTIAL_ENDPOINT_AND_CONTIGUITY_COVERAGE",
            "mfe_forecasts_remain_separately_tagged": True,
            "canonical_current_wave_mutated": False,
            "certification_effect": "NONE",
            "level_lock_effect": "NONE",
        },
        "structural_mutation_allowed": False,
        "execution_audit": {
            "parent_scenarios_evaluated": len(rows),
            "parent_candidates_emitted": len(out),
            "recursive_mtf_status": _recursive_mtf_forecast.get("status"),
            "sde_ledger_reuse_audit": _recursive_mtf_forecast.get("sde_ledger_reuse_audit"),
        },
    }
    body["payload_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return body


if __name__ == "__main__":
    raise SystemExit("SDE-SUBWAVE-FORECAST-1.7 is a library module; call build_subwave_analysis().")
