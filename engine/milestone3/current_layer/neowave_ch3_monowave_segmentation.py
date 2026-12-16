"""Chapter 3 source-sequential monowave segmentation from ordered price points.

This is a source-defined point-by-point reversal procedure, not a fractal,
ATR, ZigZag, or adaptive pivot detector. It accepts one already ordered scalar
price per chart data point. OHLC bars are deliberately not accepted as a proxy
because their intrabar high/low order is unknown.
"""
from __future__ import annotations

from datetime import datetime
import math
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-ORDERED-POINT-MONOWAVE-SEGMENTER-1.0"
SOURCE_LOCATOR = {
    "chapter_relative_pages": ["3-4"],
    "physical_pdf_pages": [65],
    "printed_footer_counters": [53],
    "figure": "3-2a / 3-2b",
    "source_pdf_sha256": SOURCE_PDF_SHA256,
}
AUTHORITY = "NONCERTIFYING_SOURCE_OBSERVATION_EVIDENCE_ONLY"


def _timestamp(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if value is None:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return None


def _point(raw: Mapping[str, Any], position: int) -> dict[str, Any] | None:
    value = raw.get("price")
    if isinstance(value, bool):
        return None
    try:
        price = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    ts = _timestamp(raw.get("timestamp", raw.get("time")))
    source_index = raw.get("source_index")
    if isinstance(source_index, bool) or not isinstance(source_index, int):
        return None
    source_ref = raw.get("source_ref", raw.get("point_id", raw.get("id")))
    if not isinstance(source_ref, str) or not source_ref.strip():
        return None
    if ts is None or not math.isfinite(price):
        return None
    return {
        "position": position,
        "source_index": source_index,
        "timestamp": ts.isoformat(),
        "timestamp_object": ts,
        "price": price,
        "source_ref": source_ref.strip(),
    }


def segment_ordered_chart_points(
    data_points: Sequence[Mapping[str, Any]],
    *,
    anchor_index: int,
    initial_direction: str,
    source_dataset_ref: str | None = None,
) -> dict[str, Any]:
    """Segment monowaves using the first strict one-point reversal rule.

    `anchor_index` is the zero-based position in `data_points`, not a source
    index. `initial_direction` is explicit because the important starting
    high/low is selected as part of chart preparation. A terminal dot is
    confirmed only on the first subsequent data point moving against the
    preceding point. The terminal is the last directional extreme before that
    reversal. Equal extreme prices are preserved as ambiguous alternatives and
    stop the path instead of choosing the first or last occurrence.
    """
    base = {
        "engine": ENGINE_VERSION,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "source_locator": dict(SOURCE_LOCATOR),
        "authority": AUTHORITY,
        "candidate_only": True,
        "canonical": False,
        "selected": False,
        "structural_mutation_allowed": False,
        "certifying": False,
    }
    if not isinstance(data_points, Sequence) or isinstance(data_points, (str, bytes)):
        return {**base, "status": "UNKNOWN_INVALID_DATA_POINT_SEQUENCE", "completed_monowaves": []}
    if isinstance(anchor_index, bool) or not isinstance(anchor_index, int) or not (0 <= anchor_index < len(data_points)-1):
        return {**base, "status": "UNKNOWN_INVALID_ANCHOR_INDEX", "completed_monowaves": []}
    if source_dataset_ref is not None and (not isinstance(source_dataset_ref, str) or not source_dataset_ref.strip()):
        return {**base, "status": "UNKNOWN_INVALID_SOURCE_DATASET_REFERENCE", "completed_monowaves": []}
    direction = str(initial_direction or "").upper()
    if direction not in {"UP", "DOWN"}:
        return {**base, "status": "UNKNOWN_INITIAL_DIRECTION_REQUIRED", "completed_monowaves": []}
    points = []
    seen_source_refs = set()
    timezone_awareness = None
    for i, raw in enumerate(data_points):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN_POINT_NOT_MAPPING", "diagnostics": [f"position={i}"], "completed_monowaves": []}
        parsed = _point(raw, i)
        if parsed is None:
            return {**base, "status": "UNKNOWN_POINT_REQUIRES_TIMESTAMP_PRICE_INTEGER_SOURCE_INDEX_AND_SOURCE_REF",
                    "diagnostics": [f"position={i}"], "completed_monowaves": []}
        if parsed["source_ref"] in seen_source_refs:
            return {**base, "status": "UNKNOWN_SOURCE_POINT_REFERENCE_NOT_UNIQUE",
                    "diagnostics": [f"position={i}", f"source_ref={parsed['source_ref']}"], "completed_monowaves": []}
        seen_source_refs.add(parsed["source_ref"])
        current_tz_awareness = parsed["timestamp_object"].tzinfo is not None
        if timezone_awareness is None:
            timezone_awareness = current_tz_awareness
        elif current_tz_awareness != timezone_awareness:
            return {**base, "status": "UNKNOWN_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH",
                    "diagnostics": [f"position={i}"], "completed_monowaves": []}
        if points:
            prev = points[-1]
            if parsed["source_index"] <= prev["source_index"]:
                return {**base, "status": "UNKNOWN_SOURCE_INDEX_NOT_STRICTLY_INCREASING",
                        "diagnostics": [f"position={i}"], "completed_monowaves": []}
            if parsed["timestamp_object"] <= prev["timestamp_object"]:
                return {**base, "status": "UNKNOWN_TIMESTAMP_NOT_STRICTLY_INCREASING",
                        "diagnostics": [f"position={i}"], "completed_monowaves": []}
        points.append(parsed)

    anchor = points[anchor_index]
    completed: list[dict[str, Any]] = []
    active_start = anchor
    extreme = anchor
    tied_extremes = [anchor]
    moved_in_direction = False
    unresolved_terminal = None
    for i in range(anchor_index + 1, len(points)):
        prev, current = points[i-1], points[i]
        if direction == "UP":
            if current["price"] > prev["price"]:
                if current["price"] > extreme["price"]:
                    extreme = current; tied_extremes = [current]
                elif current["price"] == extreme["price"]:
                    tied_extremes.append(current)
                if current["price"] > active_start["price"]:
                    moved_in_direction = True
                continue
            if current["price"] < prev["price"]:
                if not moved_in_direction:
                    return {**base, "status": "UNKNOWN_INITIAL_DIRECTION_CONTRADICTED_BEFORE_ANY_ADVANCE",
                            "completed_monowaves": completed,
                            "first_counter_move": {"source_index": current["source_index"], "source_ref": current["source_ref"]}}
                if len(tied_extremes) != 1:
                    unresolved_terminal = {"direction": direction, "terminal_price": extreme["price"],
                        "terminal_point_alternatives": [{k: p[k] for k in ("source_index", "timestamp", "price", "source_ref")} for p in tied_extremes],
                        "confirmation_point": {k: current[k] for k in ("source_index", "timestamp", "price", "source_ref")},
                        "reason": "TIED_DIRECTIONAL_EXTREME_HAS_NO_SOURCE_DEFINED_TIE_BREAK"}
                    break
                terminal = extreme
                completed.append(_make_wave(len(completed)+1, active_start, terminal, direction, current))
                active_start = terminal
                direction = "DOWN"
                extreme = current; tied_extremes = [current]
                moved_in_direction = current["price"] < active_start["price"]
                continue
        else:  # DOWN
            if current["price"] < prev["price"]:
                if current["price"] < extreme["price"]:
                    extreme = current; tied_extremes = [current]
                elif current["price"] == extreme["price"]:
                    tied_extremes.append(current)
                if current["price"] < active_start["price"]:
                    moved_in_direction = True
                continue
            if current["price"] > prev["price"]:
                if not moved_in_direction:
                    return {**base, "status": "UNKNOWN_INITIAL_DIRECTION_CONTRADICTED_BEFORE_ANY_DECLINE",
                            "completed_monowaves": completed,
                            "first_counter_move": {"source_index": current["source_index"], "source_ref": current["source_ref"]}}
                if len(tied_extremes) != 1:
                    unresolved_terminal = {"direction": direction, "terminal_price": extreme["price"],
                        "terminal_point_alternatives": [{k: p[k] for k in ("source_index", "timestamp", "price", "source_ref")} for p in tied_extremes],
                        "confirmation_point": {k: current[k] for k in ("source_index", "timestamp", "price", "source_ref")},
                        "reason": "TIED_DIRECTIONAL_EXTREME_HAS_NO_SOURCE_DEFINED_TIE_BREAK"}
                    break
                terminal = extreme
                completed.append(_make_wave(len(completed)+1, active_start, terminal, direction, current))
                active_start = terminal
                direction = "UP"
                extreme = current; tied_extremes = [current]
                moved_in_direction = current["price"] > active_start["price"]
                continue
        # Flat/equal points do not establish a direction change. They are not
        # discarded from provenance, but cannot trigger a dot by themselves.
        if current["price"] == prev["price"] and current["price"] == extreme["price"]:
            tied_extremes.append(current)

    tail = None
    if unresolved_terminal is None and active_start["position"] < points[-1]["position"]:
        tail = {
            "direction": direction,
            "start": _public_point(active_start),
            "observed_extreme": _public_point(extreme),
            "last_data_point": _public_point(points[-1]),
            "terminal_confirmation": "NOT_OBSERVED; LAST_MONOWAVE_DOT_NOT_CONFIRMED",
            "candidate_only": True,
        }
    if unresolved_terminal is not None:
        status = "UNKNOWN_TIED_TERMINAL_EXTREME"
    elif completed and tail is not None:
        status = "PARTIAL_UNCONFIRMED_TERMINAL_TAIL"
    elif completed:
        status = "PASS"
    else:
        status = "UNKNOWN_NO_COMPLETED_MONOWAVE"
    return {**base, "status": status, "anchor": _public_point(anchor),
            "initial_direction": str(initial_direction).upper(),
            "source_dataset_ref": source_dataset_ref,
            "completed_monowaves": completed, "completed_count": len(completed),
            "unconfirmed_terminal_tail": tail, "unresolved_terminal": unresolved_terminal,
            "data_point_count": len(points), "evaluated_point_count": len(points)-anchor_index,
            "terminal_rule": "FIRST_STRICT_DATA_POINT_LOWER_THAN_PREVIOUS_DURING_UP_OR_HIGHER_THAN_PREVIOUS_DURING_DOWN_DOTS_PRIOR_EXTREME",
            "equality_policy": "EQUAL_POINTS_DO_NOT_TRIGGER_REVERSAL; TIED_TERMINAL_EXTREME_REMAINS_UNKNOWN",
            "ohlc_policy": "SCALAR_ORDERED_PRICE_POINTS_ONLY; OHLC_INTRABAR_ORDER_IS_NOT_INFERRED",
            "limits": ["START_ANCHOR_AND_INITIAL_DIRECTION_ARE_CALLER_SUPPLIED",
                       "CURRENT_LAST_WAVE_REMAINS_UNCONFIRMED_UNTIL_A_STRICT_REVERSAL",
                       "NO_DEGREE_ASSIGNMENT_OR_PATTERN_CLASSIFICATION"]}


def _public_point(p: Mapping[str, Any]) -> dict[str, Any]:
    return {k: p[k] for k in ("source_index", "timestamp", "price", "source_ref")}


def _make_wave(number: int, start: Mapping[str, Any], end: Mapping[str, Any],
               direction: str, confirmation: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "wave_id": f"CH3-MW-{number:04d}",
        "start": _public_point(start),
        "end": _public_point(end),
        "direction": direction,
        "abs_change": abs(float(end["price"])-float(start["price"])),
        "source_index_span": [start["source_index"], end["source_index"]],
        "confirmation_point": _public_point(confirmation),
        "terminal_confirmed": True,
        "source_locator": dict(SOURCE_LOCATOR),
        "candidate_only": True,
        "canonical": False,
        "structural_mutation_allowed": False,
        "certifying": False,
    }


def reconcile_sde_monowaves(source_segments: Sequence[Mapping[str, Any]],
                            sde_monowaves: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compare source-point segmentation with SDE endpoints without choosing one.

    Timestamps are compared as instants (not raw ISO string representations),
    while naive/aware mismatches and malformed prices remain UNKNOWN.
    """
    if (not isinstance(source_segments, Sequence) or isinstance(source_segments, (str, bytes))
            or not isinstance(sde_monowaves, Sequence) or isinstance(sde_monowaves, (str, bytes))):
        status = "UNKNOWN_COMPARISON_SEQUENCE_MISSING"; comparisons = []
    elif not source_segments or not sde_monowaves:
        status = "UNKNOWN_NO_COMPLETED_SEGMENTS_OR_SDE_WAVES"; comparisons = []
    else:
        comparisons = []
        for i in range(max(len(source_segments), len(sde_monowaves))):
            if i >= len(source_segments):
                comparisons.append({"index": i, "status": "SDE_EXTRA_SEGMENT"}); continue
            if i >= len(sde_monowaves):
                comparisons.append({"index": i, "status": "SOURCE_SEGMENT_EXTRA"}); continue
            src, sde = source_segments[i], sde_monowaves[i]
            if not isinstance(src, Mapping) or not isinstance(sde, Mapping):
                comparisons.append({"index": i, "status": "UNKNOWN_ENDPOINT_ROW_NOT_MAPPING"}); continue
            s0, s1 = src.get("start") or {}, src.get("end") or {}
            d0, d1 = sde.get("start") or {}, sde.get("end") or {}
            if not all(isinstance(x, Mapping) for x in (s0, s1, d0, d1)):
                comparisons.append({"index": i, "status": "UNKNOWN_ENDPOINT_EVIDENCE_MISSING"}); continue
            ts = [_timestamp(s0.get("timestamp")), _timestamp(d0.get("timestamp", d0.get("time"))),
                  _timestamp(s1.get("timestamp")), _timestamp(d1.get("timestamp", d1.get("time")))]
            prices = [s0.get("price"), d0.get("price", d0.get("value")),
                      s1.get("price"), d1.get("price", d1.get("value"))]
            parsed_prices = []
            malformed = False
            for raw_price in prices:
                if isinstance(raw_price, bool):
                    malformed = True; break
                try:
                    value = float(raw_price)
                except (TypeError, ValueError, OverflowError):
                    malformed = True; break
                if not math.isfinite(value):
                    malformed = True; break
                parsed_prices.append(value)
            if any(x is None for x in ts) or malformed:
                comparisons.append({"index": i, "status": "UNKNOWN_ENDPOINT_EVIDENCE_MISSING_OR_INVALID"}); continue
            awareness = [x.tzinfo is not None for x in ts]
            if len(set(awareness)) != 1:
                comparisons.append({"index": i, "status": "UNKNOWN_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH"}); continue
            try:
                same = (ts[0] == ts[1] and math.isclose(parsed_prices[0], parsed_prices[1], rel_tol=0, abs_tol=1e-12)
                        and ts[2] == ts[3] and math.isclose(parsed_prices[2], parsed_prices[3], rel_tol=0, abs_tol=1e-12))
            except TypeError:
                comparisons.append({"index": i, "status": "UNKNOWN_TIMESTAMP_COMPARISON_INVALID"}); continue
            comparisons.append({"index": i, "source_wave_id": src.get("wave_id"),
                                "sde_wave_id": sde.get("id", sde.get("wave_id")),
                                "status": "MATCH" if same else "DIVERGENT_ENDPOINTS"})
        states = [x["status"] for x in comparisons]
        status = "MATCH" if len(source_segments)==len(sde_monowaves) and states and all(x=="MATCH" for x in states) else \
                 "DIVERGENT" if any(x in {"DIVERGENT_ENDPOINTS", "SDE_EXTRA_SEGMENT", "SOURCE_SEGMENT_EXTRA"} for x in states) else "UNKNOWN"
    return {"status": status, "comparisons": comparisons, "comparison_count": len(comparisons),
            "selection": "NONE; SOURCE_SEGMENTATION_AND_SDE_OUTPUT_BOTH_PRESERVED",
            "structural_mutation_allowed": False, "certifying": False}
