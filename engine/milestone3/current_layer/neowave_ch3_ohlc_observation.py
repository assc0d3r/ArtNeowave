"""CH3 source-bounded OHLC observation discovery.

Implements candidate-only M2 and M0 boundary confirmation (Figures 3-20a/b),
plus the Figure 3-22a/b terminal-break audit over caller-supplied monowave
windows from m(-2) through m4. OHLC cannot reveal intrabar event order. This
module does not infer raw pivots, monowave windows, labels, canonical group
membership, structural mutation, or certification.
"""
from __future__ import annotations

from datetime import datetime
from math import isfinite
import hashlib
import json
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
SOURCE_LOCATOR = "Chapter-relative 3-25; PDF physical p.86; printed footer counter 74; Figure 3-20a"
ENGINE_VERSION = "CH3-OHLC-OBSERVATION-1.0-M2-BOUNDARY"
AUTHORITY = "NON_CERTIFYING_OBSERVATION_CANDIDATE_ONLY"


def _time(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed
    except (TypeError, ValueError, OverflowError):
        return None


def _number(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return out if isfinite(out) else None


def _unknown(reason: str, *, diagnostics: list[str] | None = None) -> dict[str, Any]:
    return {
        "status": "UNKNOWN", "reason": reason,
        "diagnostics": diagnostics or [], "engine_version": ENGINE_VERSION,
        "source_locator": SOURCE_LOCATOR, "source_pdf_sha256": SOURCE_PDF_SHA256,
        "authority": AUTHORITY, "candidate_only": True,
        "structural_mutation_allowed": False, "canonical_precedence_selected": False,
        "certifying": False,
    }


def discover_m2_boundary_from_ohlc(
    bars: Sequence[Mapping[str, Any]],
    m1: Mapping[str, Any],
    *,
    compacted_m2: bool = False,
) -> dict[str, Any]:
    """Discover a source-confirmed M2 terminal extreme from bars after M1.

    Required M1 fields: start_time, end_time, start_price, end_price,
    high_price, low_price. Bars require timestamp/open/high/low/close.

    Figure 3-20a has two confirmation branches:
      * continuation through M1's trend-side extreme: M2 ends at the opposite
        extreme between M1's end and the new trend-side extreme;
      * break through M1's opposite extreme: for non-compacted M2, the first
        subsequent turn back in M1's direction completes M2.

    Same-bar dual threshold touches and missing/inconsistent evidence are
    UNKNOWN because OHLC does not expose intrabar order.
    """
    if not isinstance(m1, Mapping) or not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)):
        return _unknown("M1_OR_OHLC_INPUT_INVALID")
    m1_start, m1_end = _time(m1.get("start_time")), _time(m1.get("end_time"))
    start_price, end_price = _number(m1.get("start_price")), _number(m1.get("end_price"))
    m1_high, m1_low = _number(m1.get("high_price")), _number(m1.get("low_price"))
    if None in (m1_start, m1_end, start_price, end_price, m1_high, m1_low):
        return _unknown("M1_ENDPOINT_TIME_OR_EXTREME_MISSING")
    if (m1_start.tzinfo is None) != (m1_end.tzinfo is None):
        return _unknown("M1_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH")
    try:
        m1_invalid = m1_end <= m1_start
    except TypeError:
        return _unknown("M1_TIMESTAMP_TIMEZONE_COMPARISON_INVALID")
    if m1_invalid or m1_high < max(start_price, end_price) or m1_low > min(start_price, end_price) or m1_high < m1_low:
        return _unknown("M1_ENDPOINTS_OR_EXTREMES_INCONSISTENT")
    if start_price == end_price:
        return _unknown("M1_DIRECTION_UNDEFINED")
    direction = "UP" if end_price > start_price else "DOWN"

    normalized: list[dict[str, Any]] = []
    all_timestamps: list[datetime] = []
    for idx, row in enumerate(bars):
        if not isinstance(row, Mapping):
            return _unknown("OHLC_ROW_NOT_MAPPING", diagnostics=[f"row={idx}"])
        ts = _time(row.get("timestamp"))
        o, h, l, c = (_number(row.get(k)) for k in ("open", "high", "low", "close"))
        if ts is None or None in (o, h, l, c):
            return _unknown("OHLC_TIMESTAMP_OR_PRICE_MISSING", diagnostics=[f"row={idx}"])
        if h < max(o, c, l) or l > min(o, c, h):
            return _unknown("OHLC_BAR_RANGE_INVALID", diagnostics=[f"row={idx}"])
        if (ts.tzinfo is None) != (m1_end.tzinfo is None):
            return _unknown("OHLC_M1_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH", diagnostics=[f"row={idx}"])
        if all_timestamps and ts <= all_timestamps[-1]:
            return _unknown("OHLC_ROWS_NOT_STRICTLY_CHRONOLOGICAL_OR_DUPLICATE; INPUT_NOT_REORDERED", diagnostics=[f"row={idx}"])
        all_timestamps.append(ts)
        try:
            is_post_m1 = ts > m1_end
        except TypeError:
            return _unknown("OHLC_M1_TIMESTAMP_COMPARISON_INVALID", diagnostics=[f"row={idx}"])
        if is_post_m1:
            normalized.append({"timestamp": ts, "open": o, "high": h, "low": l, "close": c, "source_index": idx})
    if not normalized:
        return _unknown("NO_POST_M1_COMPLETED_OHLC_BARS")
    if direction == "UP":
        trend_break = lambda b: b["high"] > m1_high
        opposite_break = lambda b: b["low"] < m1_low
        trend_side, opposite_side = "HIGH", "LOW"
        terminal_key = "low"
        turn_confirm = lambda current, previous: current["high"] > previous["high"]
    else:
        trend_break = lambda b: b["low"] < m1_low
        opposite_break = lambda b: b["high"] > m1_high
        trend_side, opposite_side = "LOW", "HIGH"
        terminal_key = "high"
        turn_confirm = lambda current, previous: current["low"] < previous["low"]

    trigger = None
    for i, bar in enumerate(normalized):
        tb, ob = trend_break(bar), opposite_break(bar)
        if tb and ob:
            return _unknown("SAME_BAR_BREAKS_BOTH_M1_EXTREMES_INTRABAR_ORDER_UNKNOWN", diagnostics=[f"timestamp={bar['timestamp'].isoformat()}"])
        if tb or ob:
            trigger = (i, "TREND_CONTINUATION" if tb else "OPPOSITE_EXTREME_BREAK")
            break
    if trigger is None:
        return _unknown("M2_NOT_YET_CONFIRMED_BY_M1_EXTREME_BREAK")

    trigger_i, branch = trigger
    if branch == "TREND_CONTINUATION":
        prior_window = normalized[:trigger_i]
        trigger_bar = normalized[trigger_i]
        if prior_window:
            prior_extreme = (min if direction == "UP" else max)(x[terminal_key] for x in prior_window)
            if (direction == "UP" and trigger_bar[terminal_key] < prior_extreme) or (direction == "DOWN" and trigger_bar[terminal_key] > prior_extreme):
                return _unknown("TREND_BREAK_BAR_ALSO_EXTENDS_COUNTERTREND_EXTREME_INTRABAR_ORDER_UNKNOWN")
        else:
            return _unknown("FIRST_POST_M1_BAR_BREAKS_TREND_EXTREME_WITHOUT_PRIOR_M2_PIVOT_ORDER_UNKNOWN")
        window = prior_window
        extreme = (min if direction == "UP" else max)(x[terminal_key] for x in window)
        hits = [x for x in window if x[terminal_key] == extreme]
        if len(hits) != 1:
            return _unknown("M2_TERMINAL_EXTREME_TIED_ACROSS_BARS", diagnostics=[f"hit_count={len(hits)}"])
        pivot = hits[0]
        confirmation = normalized[trigger_i]
        confirmation_type = f"M1_{trend_side}_BROKEN"
    else:
        if compacted_m2:
            return _unknown("COMPACTED_M2_INTERNAL_TERMINATION_REQUIRES_PATTERN_ADJUDICATION")
        if trigger_i + 1 >= len(normalized):
            return _unknown("OPPOSITE_EXTREME_BROKEN_BUT_FIRST_TURN_NOT_YET_OBSERVED")
        turn_i = None
        for i in range(trigger_i + 1, len(normalized)):
            if turn_confirm(normalized[i], normalized[i - 1]):
                turn_i = i
                break
        if turn_i is None:
            return _unknown("OPPOSITE_EXTREME_BROKEN_BUT_FIRST_TURN_NOT_YET_OBSERVED")
        # Exclude the confirmation bar's opposite extreme: its intrabar order
        # relative to the turn trigger cannot be reconstructed from OHLC.
        window = normalized[trigger_i:turn_i]
        turn_bar = normalized[turn_i]
        prior_extreme = (min if direction == "UP" else max)(x[terminal_key] for x in window)
        if (direction == "UP" and turn_bar[terminal_key] < prior_extreme) or (direction == "DOWN" and turn_bar[terminal_key] > prior_extreme):
            return _unknown("FIRST_TURN_BAR_ALSO_EXTENDS_COUNTERTREND_EXTREME_INTRABAR_ORDER_UNKNOWN")
        extreme = prior_extreme
        hits = [x for x in window if x[terminal_key] == extreme]
        if len(hits) != 1:
            return _unknown("M2_TERMINAL_EXTREME_TIED_ACROSS_BARS", diagnostics=[f"hit_count={len(hits)}"])
        pivot = hits[0]
        confirmation = normalized[turn_i]
        confirmation_type = f"FIRST_TURN_BACK_TOWARD_M1_{direction}"

    return {
        "status": "PASS", "role": "M2", "m1_direction": direction,
        "confirmation_branch": branch, "confirmation_type": confirmation_type,
        "terminal_point": {"timestamp": pivot["timestamp"].isoformat(), "price": extreme,
                            "bar_source_index": pivot["source_index"], "price_field": terminal_key.upper()},
        "confirmation_event": {"timestamp": confirmation["timestamp"].isoformat(),
                                "bar_source_index": confirmation["source_index"],
                                "reference_extreme": trend_side if branch == "TREND_CONTINUATION" else opposite_side},
        "m2_group_subdivision": "NOT_INFERRED_FROM_OHLC; SOURCE_ALLOWS_ONE_OR_ODD_NUMBER_OF_MONOWAVES",
        "warnings": ["OHLC_BAR_DOES_NOT_REVEAL_INTRABAR_PATH", "BOUNDARY_ONLY_NOT_FULL_M2_GROUP_DISCOVERY"],
        "engine_version": ENGINE_VERSION, "source_locator": SOURCE_LOCATOR,
        "source_pdf_sha256": SOURCE_PDF_SHA256, "authority": AUTHORITY,
        "candidate_only": True, "structural_mutation_allowed": False,
        "canonical_precedence_selected": False, "certifying": False,
    }


M0_SOURCE_LOCATOR = "Chapter-relative 3-26; PDF physical p.87; printed footer counter 75; Figure 3-20b"
M0_ENGINE_VERSION = "CH3-OHLC-OBSERVATION-1.3-M0-REVERSE-TURN-BRANCHES"


def discover_m0_boundary_from_ohlc(
    bars: Sequence[Mapping[str, Any]],
    m1: Mapping[str, Any],
    *,
    compacted_m0: bool = False,
) -> dict[str, Any]:
    """Discover an M0 terminal boundary by inspecting pre-M1 bars.

    Input bars are chronological and must end strictly before M1 starts.
    The nearest prior excursion beyond either established M1 extreme is the
    reverse-time trigger. Figure 3-20b then selects either the intervening
    extreme or the first fully bracketed turn preceding that older excursion.

    This is boundary evidence only. It cannot determine whether M0 is a
    multi-monowave group, nor can OHLC establish intrabar event order.
    """
    def unknown(reason: str, diagnostics: list[str] | None = None) -> dict[str, Any]:
        return {
            "status": "UNKNOWN", "role": "M0", "reason": reason,
            "diagnostics": diagnostics or [], "engine_version": M0_ENGINE_VERSION,
            "source_locator": M0_SOURCE_LOCATOR, "source_pdf_sha256": SOURCE_PDF_SHA256,
            "authority": AUTHORITY, "candidate_only": True,
            "structural_mutation_allowed": False, "canonical_precedence_selected": False,
            "certifying": False,
        }

    if not isinstance(m1, Mapping) or not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)):
        return unknown("M1_OR_OHLC_INPUT_INVALID")
    m1_start, m1_end = _time(m1.get("start_time")), _time(m1.get("end_time"))
    start_price, end_price = _number(m1.get("start_price")), _number(m1.get("end_price"))
    m1_high, m1_low = _number(m1.get("high_price")), _number(m1.get("low_price"))
    if None in (m1_start, m1_end, start_price, end_price, m1_high, m1_low):
        return unknown("M1_ENDPOINT_TIME_OR_EXTREME_MISSING")
    if (m1_start.tzinfo is None) != (m1_end.tzinfo is None):
        return unknown("M1_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH")
    try:
        if m1_end <= m1_start:
            return unknown("M1_TIME_RANGE_INVALID")
    except TypeError:
        return unknown("M1_TIMESTAMP_TIMEZONE_COMPARISON_INVALID")
    if start_price == end_price or m1_high < max(start_price, end_price) or m1_low > min(start_price, end_price) or m1_high < m1_low:
        return unknown("M1_DIRECTION_OR_EXTREMES_INVALID")
    direction = "UP" if end_price > start_price else "DOWN"

    rows: list[dict[str, Any]] = []
    previous_ts = None
    for idx, row in enumerate(bars):
        if not isinstance(row, Mapping):
            return unknown("OHLC_ROW_NOT_MAPPING", [f"row={idx}"])
        ts = _time(row.get("timestamp"))
        o, h, l, c = (_number(row.get(k)) for k in ("open", "high", "low", "close"))
        if ts is None or None in (o, h, l, c):
            return unknown("OHLC_TIMESTAMP_OR_PRICE_MISSING", [f"row={idx}"])
        if h < max(o, c, l) or l > min(o, c, h):
            return unknown("OHLC_BAR_RANGE_INVALID", [f"row={idx}"])
        if (ts.tzinfo is None) != (m1_start.tzinfo is None):
            return unknown("OHLC_M1_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH", [f"row={idx}"])
        if previous_ts is not None:
            try:
                if ts <= previous_ts:
                    return unknown("OHLC_ROWS_NOT_STRICTLY_CHRONOLOGICAL_OR_DUPLICATE; INPUT_NOT_REORDERED", [f"row={idx}"])
            except TypeError:
                return unknown("OHLC_TIMESTAMP_COMPARISON_INVALID", [f"row={idx}"])
        previous_ts = ts
        try:
            if ts >= m1_start:
                return unknown("M0_INPUT_CONTAINS_BAR_AT_OR_AFTER_M1_START", [f"row={idx}"])
        except TypeError:
            return unknown("OHLC_M1_TIMESTAMP_COMPARISON_INVALID", [f"row={idx}"])
        rows.append({"timestamp": ts, "open": o, "high": h, "low": l, "close": c, "source_index": idx})
    if len(rows) < 2:
        return unknown("INSUFFICIENT_PRE_M1_BARS_FOR_REVERSE_OBSERVATION")
    if compacted_m0:
        return unknown("COMPACTED_M0_INTERNAL_TERMINATION_REQUIRES_PATTERN_ADJUDICATION")

    # Search from the M1 boundary backwards: the nearest prior threshold
    # excursion is the first source-defined reverse-time observation.
    trigger_i = None
    branch = None
    for i in range(len(rows) - 1, -1, -1):
        above, below = rows[i]["high"] > m1_high, rows[i]["low"] < m1_low
        if above and below:
            return unknown("SAME_BAR_BREAKS_BOTH_M1_EXTREMES_INTRABAR_ORDER_UNKNOWN", [f"row={i}"])
        if above or below:
            trigger_i = i
            branch = "OLDER_HIGH_EXCURSION" if above else "OLDER_LOW_EXCURSION"
            break
    if trigger_i is None:
        return unknown("NO_PRE_M1_BREAK_OF_EITHER_ESTABLISHED_M1_EXTREME")

    trigger = rows[trigger_i]
    confirmation = None
    if branch == "OLDER_HIGH_EXCURSION" and direction == "UP":
        # M1 rises; in reverse time the older high is a continuation break.
        # M0 completes at the lowest point between M1 high and that older high.
        window = rows[trigger_i + 1:]
        key, field, selection = "low", "LOW", "INTERVENING_LOWEST_POINT"
    elif branch == "OLDER_LOW_EXCURSION" and direction == "DOWN":
        # M1 falls; in reverse time the older low is a continuation break.
        # M0 completes at the highest point between M1 low and that older low.
        window = rows[trigger_i + 1:]
        key, field, selection = "high", "HIGH", "INTERVENING_HIGHEST_POINT"
    elif branch == "OLDER_LOW_EXCURSION" and direction == "UP":
        # Opposite-extreme branch: after M1's low is broken in reverse time,
        # the first earlier bar making a higher high confirms the first reverse
        # turn-up. The M0 terminal is the lowest point before that confirmation.
        turn_i = next((i for i in range(trigger_i - 1, -1, -1)
                       if rows[i]["high"] > rows[i + 1]["high"]), None)
        if turn_i is None:
            return unknown("OLDER_LOW_BROKEN_BUT_FIRST_REVERSE_TURN_UP_NOT_OBSERVED")
        window = rows[turn_i + 1:trigger_i + 1]
        if not window:
            return unknown("M0_REVERSE_TURN_UP_HAS_NO_PRE_TURN_TERMINAL_WINDOW")
        prior_extreme = min(r["low"] for r in window)
        if rows[turn_i]["low"] < prior_extreme:
            return unknown("M0_REVERSE_TURN_UP_CONFIRMATION_BAR_ALSO_EXTENDS_LOW_INTRABAR_ORDER_UNKNOWN")
        key, field, selection = "low", "LOW", "FIRST_REVERSE_TURN_UP_AFTER_M1_LOW_BREAK"
        confirmation = rows[turn_i]
    else:  # OLDER_HIGH_EXCURSION with a declining M1
        # Opposite-extreme branch: after M1's high is broken in reverse time,
        # the first earlier bar making a lower low confirms the first reverse
        # turn-down. The M0 terminal is the highest point before confirmation.
        turn_i = next((i for i in range(trigger_i - 1, -1, -1)
                       if rows[i]["low"] < rows[i + 1]["low"]), None)
        if turn_i is None:
            return unknown("OLDER_HIGH_BROKEN_BUT_FIRST_REVERSE_TURN_DOWN_NOT_OBSERVED")
        window = rows[turn_i + 1:trigger_i + 1]
        if not window:
            return unknown("M0_REVERSE_TURN_DOWN_HAS_NO_PRE_TURN_TERMINAL_WINDOW")
        prior_extreme = max(r["high"] for r in window)
        if rows[turn_i]["high"] > prior_extreme:
            return unknown("M0_REVERSE_TURN_DOWN_CONFIRMATION_BAR_ALSO_EXTENDS_HIGH_INTRABAR_ORDER_UNKNOWN")
        key, field, selection = "high", "HIGH", "FIRST_REVERSE_TURN_DOWN_AFTER_M1_HIGH_BREAK"
        confirmation = rows[turn_i]

    if not window:
        return unknown("OLDER_EXTREME_BREAK_WITHOUT_INTERVENING_COMPLETED_BAR_BEFORE_M1")
    extreme = (min if key == "low" else max)(r[key] for r in window)
    hits = [r for r in window if r[key] == extreme]
    if len(hits) != 1:
        return unknown("M0_TERMINAL_EXTREME_TIED_ACROSS_BARS", [f"hit_count={len(hits)}"])
    pivot = hits[0]
    return _m0_pass(pivot, branch, direction, selection, field, trigger, M0_SOURCE_LOCATOR, extreme, confirmation)


def _m0_pass(pivot: Mapping[str, Any], branch: str, direction: str, selection: str,
             field: str, trigger: Mapping[str, Any], locator: str,
             price: float | None = None, confirmation: Mapping[str, Any] | None = None) -> dict[str, Any]:
    value = _number(price if price is not None else pivot.get(field.lower()))
    return {
        "status": "PASS", "role": "M0", "m1_direction": direction,
        "confirmation_branch": branch, "selection_rule": selection,
        "terminal_point": {"timestamp": pivot["timestamp"].isoformat(), "price": value,
                            "bar_source_index": pivot["source_index"], "price_field": field},
        "older_excursion": {"timestamp": trigger["timestamp"].isoformat(),
                             "bar_source_index": trigger["source_index"],
                             "reference_extreme": "M1_HIGH" if branch == "OLDER_HIGH_EXCURSION" else "M1_LOW"},
        "turn_confirmation_event": ({"timestamp": confirmation["timestamp"].isoformat(),
                                      "bar_source_index": confirmation["source_index"],
                                      "confirmation": "FIRST_REVERSE_TIME_TURN"} if confirmation else None),
        "m0_group_subdivision": "NOT_INFERRED_FROM_OHLC; SOURCE_ALLOWS_ONE_OR_ODD_NUMBER_OF_MONOWAVES",
        "warnings": ["OHLC_BAR_DOES_NOT_REVEAL_INTRABAR_PATH", "BOUNDARY_ONLY_NOT_FULL_M0_GROUP_DISCOVERY"],
        "engine_version": M0_ENGINE_VERSION, "source_locator": locator,
        "source_pdf_sha256": SOURCE_PDF_SHA256, "authority": AUTHORITY,
        "candidate_only": True, "structural_mutation_allowed": False,
        "canonical_precedence_selected": False, "certifying": False,
    }


def enumerate_observation_group_candidates(
    monowaves: Sequence[Mapping[str, Any]],
    role: str,
    *,
    reference_end_time: Any,
    boundary_result: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Enumerate odd-cardinality M0/M2 group candidates without selecting one.

    This operates on already completed, explicitly ordered monowaves. It does
    not infer pivots from OHLC or invent member boundaries. Every contiguous
    odd-length window ending no later than the supplied source-confirmed
    terminal boundary is retained as a candidate. The source permits one or
    any odd number of members; it does not provide a deterministic preference
    among competing internal partitions.
    """
    role = str(role or "").upper()
    base = {
        "role": role, "source_locator": "PDF physical pp.86-93; printed footer counters 74-81; Chapter 3 Rules of Observation",
        "source_pdf_sha256": SOURCE_PDF_SHA256, "authority": AUTHORITY,
        "candidate_only": True, "structural_mutation_allowed": False,
        "canonical_precedence_selected": False, "certifying": False,
        "group_cardinality_rule": "ONE_OR_ANY_ODD_NUMBER_OF_MONOWAVES",
    }
    if role not in {"M0", "M2"}:
        return {**base, "status": "UNKNOWN", "reason": "ROLE_MUST_BE_M0_OR_M2", "candidates": []}
    if not isinstance(boundary_result, Mapping) or boundary_result.get("status") != "PASS":
        return {**base, "status": "UNKNOWN", "reason": "SOURCE_BOUNDARY_CONFIRMATION_REQUIRED", "candidates": []}
    terminal = _time(reference_end_time)
    terminal_point = boundary_result.get("terminal_point")
    terminal_price = _number(terminal_point.get("price")) if isinstance(terminal_point, Mapping) else None
    terminal_ts = _time(terminal_point.get("timestamp")) if isinstance(terminal_point, Mapping) else None
    if terminal is None or terminal_ts is None or terminal_price is None:
        return {**base, "status": "UNKNOWN", "reason": "TERMINAL_BOUNDARY_TIME_OR_PRICE_MISSING", "candidates": []}
    if not isinstance(monowaves, Sequence) or isinstance(monowaves, (str, bytes)):
        return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_SEQUENCE_INVALID", "candidates": []}
    parsed = []
    for i, wave in enumerate(monowaves):
        if not isinstance(wave, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_NOT_MAPPING", "diagnostics": [f"index={i}"], "candidates": []}
        start_obj = wave.get("start") if isinstance(wave.get("start"), Mapping) else {}
        end_obj = wave.get("end") if isinstance(wave.get("end"), Mapping) else {}
        st = _time(wave.get("start_time", wave.get("start_timestamp", start_obj.get("timestamp", start_obj.get("time")))))
        et = _time(wave.get("end_time", wave.get("end_timestamp", end_obj.get("timestamp", end_obj.get("time")))))
        sp = _number(wave.get("start_price", start_obj.get("price")))
        ep = _number(wave.get("end_price", end_obj.get("price")))
        if None in (st, et, sp, ep) or et <= st or ep == sp:
            return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_ENDPOINT_EVIDENCE_MISSING_OR_INVALID", "diagnostics": [f"index={i}"], "candidates": []}
        parsed.append({"wave_id": wave.get("wave_id", wave.get("id", str(i))), "start_time": st,
                       "end_time": et, "start_price": sp, "end_price": ep,
                       "direction": "UP" if ep > sp else "DOWN"})
    # Bound first, validate only members inside the confirmed terminal window.
    # This prevents later post-boundary waves (M2) or earlier pre-boundary waves
    # (M0) from contaminating the candidate window's continuity/direction audit.
    eligible = [w for w in parsed if (w["end_time"] <= terminal_ts if role == "M2" else w["start_time"] >= terminal_ts)]
    if not eligible:
        return {**base, "status": "UNKNOWN", "reason": "NO_COMPLETED_MONOWAVES_WITHIN_CONFIRMED_BOUNDARY_WINDOW", "candidates": []}
    for i, wave in enumerate(eligible):
        if i and (wave["start_time"] != eligible[i-1]["end_time"] or
                  abs(wave["start_price"]-eligible[i-1]["end_price"]) > max(.05, abs(wave["start_price"])*1e-5)):
            return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_SEQUENCE_HAS_GAP_OR_PIVOT_DISCONTINUITY", "diagnostics": [f"eligible_index={i}"], "candidates": []}
        if i and wave["direction"] == eligible[i-1]["direction"]:
            return {**base, "status": "FAIL", "reason": "CONSECUTIVE_MONOWAVES_DO_NOT_ALTERNATE", "diagnostics": [f"eligible_index={i}"], "candidates": []}
    candidates = []
    n = len(eligible)
    for start in range(n):
        for end in range(start, n):
            count = end - start + 1
            if count % 2 == 0:
                continue
            subset = eligible[start:end+1]
            candidates.append({"candidate_id": f"{role}-ODD-{start}-{end}",
                               "member_wave_ids": [w["wave_id"] for w in subset],
                               "member_count": count,
                               "start_time": subset[0]["start_time"].isoformat(),
                               "end_time": subset[-1]["end_time"].isoformat(),
                               "start_price": subset[0]["start_price"],
                               "end_price": subset[-1]["end_price"],
                               "terminal_boundary_match": abs((subset[-1]["end_price"] if role == "M2" else subset[0]["start_price"])-terminal_price) <= max(.05, abs(terminal_price)*1e-5)})
    return {**base, "status": "PASS" if candidates else "UNKNOWN",
            "reason": None if candidates else "NO_ODD_CARDINALITY_GROUP_CANDIDATES",
            "candidate_count": len(candidates), "candidates": candidates,
            "selection": "NONE; ALL_CONTIGUOUS_ODD_WINDOWS_RETAINED",
            "boundary_terminal_point": dict(terminal_point),
            "limitations": ["INPUT_MONOWAVES_MUST_ALREADY_BE_COMPLETED_AND_ORDERED",
                            "M0_MATCHES_LEFT_BOUNDARY_AT_FIRST_MEMBER_START; M2_MATCHES_RIGHT_BOUNDARY_AT_LAST_MEMBER_END",
                            "OHLC_INTRABAR_ORDER_NOT_INFERRED", "ODD_CARDINALITY_DOES_NOT_PROVE_INTERNAL_PATTERN_STRUCTURE",
                            "NO_CANDIDATE_IS_PROMOTED_TO_CANONICAL_M0_OR_M2"]}


OBSERVATION_EXTENSION_LOCATOR = "Chapter-relative 3-22a..3-22b; PDF physical pp.90-93; printed footer counters 78-81"
OBSERVATION_EXTENSION_ENGINE = "CH3-OBSERVATION-EXTENSIONS-1.1-EXPLICIT-M0-M2-GROUP-SCOPE"


def audit_observation_extension_waves(
    monowaves: Sequence[Mapping[str, Any]],
    m1_wave_id: Any,
    *,
    m2_group_end_time: Any = None,
    m0_group_start_time: Any = None,
) -> dict[str, Any]:
    """Audit source-defined M3+ and m(-1)/m(-2) termination breaks.

    Source rule: every monowave right of M1 terminates by breaking a previous
    high or low; every monowave left of M1 is resolved in reverse time by the
    point at which it breaks a later high or low. This routine requires explicit
    per-wave high/low and endpoint evidence. It never substitutes endpoint-only
    data for a missing intrawave extreme and never selects a canonical grouping.
    """
    base = {
        "engine_version": OBSERVATION_EXTENSION_ENGINE,
        "source_locator": OBSERVATION_EXTENSION_LOCATOR,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "authority": AUTHORITY,
        "candidate_only": True,
        "structural_mutation_allowed": False,
        "canonical_precedence_selected": False,
        "certifying": False,
    }
    if not isinstance(monowaves, Sequence) or isinstance(monowaves, (str, bytes)):
        return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_SEQUENCE_INVALID", "right_of_m1": [], "left_of_m1": []}
    rows = []
    m1_index = None
    for i, raw in enumerate(monowaves):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_NOT_MAPPING", "diagnostics": [f"index={i}"], "right_of_m1": [], "left_of_m1": []}
        wid = raw.get("id", raw.get("wave_id"))
        if str(wid) == str(m1_wave_id):
            m1_index = i
        start = raw.get("start") if isinstance(raw.get("start"), Mapping) else {}
        end = raw.get("end") if isinstance(raw.get("end"), Mapping) else {}
        features = raw.get("source_features") if isinstance(raw.get("source_features"), Mapping) else (raw.get("measurements") if isinstance(raw.get("measurements"), Mapping) else {})
        st = _time(raw.get("start_time", start.get("timestamp", start.get("time"))))
        et = _time(raw.get("end_time", end.get("timestamp", end.get("time"))))
        sp = _number(raw.get("start_price", start.get("price")))
        ep = _number(raw.get("end_price", end.get("price")))
        hi = _number(raw.get("high_price", features.get("high_price", features.get("high"))))
        lo = _number(raw.get("low_price", features.get("low_price", features.get("low"))))
        if None in (st, et, sp, ep, hi, lo):
            return {**base, "status": "UNKNOWN", "reason": "EXPLICIT_WAVE_HIGH_LOW_AND_ENDPOINT_EVIDENCE_REQUIRED", "diagnostics": [f"wave={wid}"], "right_of_m1": [], "left_of_m1": []}
        if et <= st or hi < max(sp, ep) or lo > min(sp, ep) or hi < lo:
            return {**base, "status": "UNKNOWN", "reason": "WAVE_TIME_OR_OHLC_EXTREMES_INVALID", "diagnostics": [f"wave={wid}"], "right_of_m1": [], "left_of_m1": []}
        rows.append({"wave_id": wid, "start_time": st, "end_time": et, "start_price": sp,
                     "end_price": ep, "high_price": hi, "low_price": lo,
                     "direction": "UP" if ep > sp else ("DOWN" if ep < sp else "FLAT")})
    if m1_index is None:
        return {**base, "status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED_OR_NOT_FOUND", "right_of_m1": [], "left_of_m1": []}
    if any(rows[i]["end_time"] > rows[i+1]["start_time"] for i in range(len(rows)-1)):
        return {**base, "status": "UNKNOWN", "reason": "WAVE_CHRONOLOGY_OVERLAP_OR_REORDERING", "right_of_m1": [], "left_of_m1": []}

    # M2 and M0 can each contain one or any odd number of monowaves. Do not
    # misclassify those members as M3+ or m(-1)/m(-2). Their group boundaries
    # must be supplied explicitly; an M0 candidate list is not a canonical
    # group selection and therefore cannot silently define m(-1).
    m2_end = _time(m2_group_end_time)
    m0_start = _time(m0_group_start_time)
    right_scope = "PASS" if m2_end is not None else "UNKNOWN"
    left_scope = "PASS" if m0_start is not None else "UNKNOWN"
    if m2_end is not None and (m2_end.tzinfo is None) != (rows[m1_index]["end_time"].tzinfo is None):
        right_scope = "UNKNOWN"
    if m0_start is not None and (m0_start.tzinfo is None) != (rows[m1_index]["start_time"].tzinfo is None):
        left_scope = "UNKNOWN"
    right = []
    prior_high = rows[m1_index]["high_price"]
    prior_low = rows[m1_index]["low_price"]
    right_status = "PASS" if right_scope == "PASS" else "UNKNOWN"
    right_rows = []
    if right_scope == "PASS":
        try:
            right_rows = [w for w in rows[m1_index+1:] if w["start_time"] >= m2_end]
        except TypeError:
            right_scope = right_status = "UNKNOWN"
    for w in right_rows:
        if w["direction"] == "UP":
            ok = w["end_price"] > prior_high and abs(w["end_price"]-w["high_price"]) <= max(.05, abs(w["high_price"])*1e-5)
            reason = "TERMINAL_HIGH_BREAKS_ALL_PRIOR_HIGHS" if ok else "UP_WAVE_TERMINATION_DOES_NOT_BREAK_PRIOR_HIGH"
        elif w["direction"] == "DOWN":
            ok = w["end_price"] < prior_low and abs(w["end_price"]-w["low_price"]) <= max(.05, abs(w["low_price"])*1e-5)
            reason = "TERMINAL_LOW_BREAKS_ALL_PRIOR_LOWS" if ok else "DOWN_WAVE_TERMINATION_DOES_NOT_BREAK_PRIOR_LOW"
        else:
            ok, reason = False, "FLAT_MONOWAVE_DIRECTION_UNDEFINED"
        right.append({"wave_id": w["wave_id"], "status": "PASS" if ok else "FAIL", "predicate": reason,
                      "prior_high_before_wave": prior_high, "prior_low_before_wave": prior_low,
                      "terminal_price": w["end_price"]})
        if not ok:
            right_status = "FAIL"
        prior_high = max(prior_high, w["high_price"])
        prior_low = min(prior_low, w["low_price"])

    # Reverse-time traversal: the earlier (chronological start) endpoint must
    # break the later high/low established by waves to its right. If it does
    # not, retain a failed predicate rather than inferring a turn from bars.
    left = []
    later_high = rows[m1_index]["high_price"]
    later_low = rows[m1_index]["low_price"]
    left_status = "PASS" if left_scope == "PASS" else "UNKNOWN"
    left_rows = []
    if left_scope == "PASS":
        try:
            left_rows = [w for w in rows[:m1_index] if w["start_time"] < m0_start]
        except TypeError:
            left_scope = left_status = "UNKNOWN"
    for w in reversed(left_rows):
        if w["direction"] == "UP":
            ok = w["start_price"] < later_low and abs(w["start_price"]-w["low_price"]) <= max(.05, abs(w["low_price"])*1e-5)
            reason = "REVERSE_TERMINAL_LOW_BREAKS_LATER_LOW" if ok else "REVERSE_TERMINAL_LOW_DOES_NOT_BREAK_LATER_LOW"
        elif w["direction"] == "DOWN":
            ok = w["start_price"] > later_high and abs(w["start_price"]-w["high_price"]) <= max(.05, abs(w["high_price"])*1e-5)
            reason = "REVERSE_TERMINAL_HIGH_BREAKS_LATER_HIGH" if ok else "REVERSE_TERMINAL_HIGH_DOES_NOT_BREAK_LATER_HIGH"
        else:
            ok, reason = False, "FLAT_MONOWAVE_DIRECTION_UNDEFINED"
        left.append({"wave_id": w["wave_id"], "status": "PASS" if ok else "FAIL", "predicate": reason,
                     "later_high_before_reverse_wave": later_high, "later_low_before_reverse_wave": later_low,
                     "reverse_terminal_price": w["start_price"]})
        if not ok:
            left_status = "FAIL"
        later_high = max(later_high, w["high_price"])
        later_low = min(later_low, w["low_price"])
    side_statuses = (right_status, left_status)
    overall = "FAIL" if "FAIL" in side_statuses else ("PASS" if all(x == "PASS" for x in side_statuses) else "UNKNOWN")
    return {**base, "status": overall,
            "right_of_m1": right, "left_of_m1": left,
            "right_status": right_status, "left_status": left_status,
            "scope": {"m2_group_end_time": m2_end.isoformat() if m2_end else None,
                      "m0_group_start_time": m0_start.isoformat() if m0_start else None,
                      "right_scope_status": right_scope, "left_scope_status": left_scope},
            "scope_reasons": [x for x, ok in (("EXPLICIT_M2_GROUP_END_REQUIRED_TO_START_M3_AUDIT", m2_end is not None),
                                                ("EXPLICIT_M0_GROUP_START_REQUIRED_TO_START_REVERSE_AUDIT", m0_start is not None)) if not ok],
            "interpretation": "M3_PLUS_AND_REVERSE_TIME_PRE_M0_GROUP_BREAK_TESTS_ONLY; M0_TURN_BRANCHES_AND_CANONICAL_GROUPING_REMAIN_UNRESOLVED",
            "limitations": ["REQUIRES_EXPLICIT_PER_WAVE_HIGH_LOW", "REQUIRES_EXPLICIT_M2_END_AND_M0_GROUP_START_SCOPE",
                            "NO_INTRABAR_EVENT_ORDER_INFERENCE", "DOES_NOT_RESOLVE_FIGURE_3_20B_M0_TURN_BRANCHES",
                            "NO_CANONICAL_STRUCTURE_SELECTION"]}


OBSERVATION_SEQUENCE_LOCATOR = "Chapter-relative 3-22a..3-22b; PDF physical pp.90-93; printed footer counters 78-81"
OBSERVATION_SEQUENCE_ENGINE = "CH3-OHLC-OBSERVATION-SEQUENCE-1.0-MINUS2-THROUGH-M4"


def discover_observation_sequence_from_ohlc(
    bars: Sequence[Mapping[str, Any]],
    monowaves: Sequence[Mapping[str, Any]],
    m1_wave_id: Any,
    *,
    m0_group_start_time: Any = None,
    m2_group_end_time: Any = None,
) -> dict[str, Any]:
    """Audit OHLC-derived terminal candidates for m(-2)..m4 without selecting labels.

    The supplied monowave windows and their direction are explicit inputs; this
    routine does not invent swing segmentation. OHLC bars provide the observed
    extrema inside each window. Right-of-M1 waves are tested in chronological
    order against all prior highs/lows. Left-of-M1 waves are tested in reverse
    chronological order against all later highs/lows. M0/M2 partitions are
    emitted independently as every contiguous odd-cardinality candidate.

    Bar timestamps are treated as bar timestamps (not assumed to be open or
    close timestamps). Every wave window must contain at least one bar. Tied
    terminal extrema are preserved as alternatives and are not canonicalized.
    """
    base = {
        "engine_version": OBSERVATION_SEQUENCE_ENGINE,
        "source_locator": OBSERVATION_SEQUENCE_LOCATOR,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "authority": AUTHORITY,
        "candidate_only": True,
        "structural_mutation_allowed": False,
        "canonical_precedence_selected": False,
        "certifying": False,
    }
    if not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)) or not isinstance(monowaves, Sequence) or isinstance(monowaves, (str, bytes)):
        return {**base, "status": "UNKNOWN", "reason": "OHLC_OR_MONOWAVE_SEQUENCE_INVALID", "right_of_m1": [], "left_of_m1": [], "group_partitions": {}}
    if m1_wave_id is None:
        return {**base, "status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED", "right_of_m1": [], "left_of_m1": [], "group_partitions": {}}

    parsed_bars = []
    previous_ts = None
    timezone_awareness = None
    for i, raw in enumerate(bars):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_ROW_NOT_MAPPING", "diagnostics": [f"bar_index={i}"]}
        ts = _time(raw.get("timestamp"))
        o, h, l, c = (_number(raw.get(k)) for k in ("open", "high", "low", "close"))
        if ts is None or None in (o, h, l, c):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_TIMESTAMP_OR_PRICE_MISSING", "diagnostics": [f"bar_index={i}"]}
        if h < max(o, c, l) or l > min(o, c, h):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_BAR_RANGE_INVALID", "diagnostics": [f"bar_index={i}"]}
        if timezone_awareness is None:
            timezone_awareness = ts.tzinfo is not None
        elif timezone_awareness != (ts.tzinfo is not None):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_TIMESTAMP_TIMEZONE_AWARENESS_MISMATCH"}
        if previous_ts is not None:
            try:
                if ts <= previous_ts:
                    return {**base, "status": "UNKNOWN", "reason": "OHLC_ROWS_NOT_STRICTLY_CHRONOLOGICAL_OR_DUPLICATE; INPUT_NOT_REORDERED", "diagnostics": [f"bar_index={i}"]}
            except TypeError:
                return {**base, "status": "UNKNOWN", "reason": "OHLC_TIMESTAMP_COMPARISON_INVALID"}
        previous_ts = ts
        parsed_bars.append({"timestamp": ts, "open": o, "high": h, "low": l, "close": c, "source_index": i})

    parsed_waves = []
    m1_index = None
    for i, raw in enumerate(monowaves):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_NOT_MAPPING", "diagnostics": [f"wave_index={i}"]}
        wid = raw.get("id", raw.get("wave_id"))
        if str(wid) == str(m1_wave_id):
            m1_index = i
        start = raw.get("start") if isinstance(raw.get("start"), Mapping) else {}
        end = raw.get("end") if isinstance(raw.get("end"), Mapping) else {}
        st = _time(raw.get("start_time", start.get("timestamp", start.get("time"))))
        et = _time(raw.get("end_time", end.get("timestamp", end.get("time"))))
        sp = _number(raw.get("start_price", start.get("price")))
        ep = _number(raw.get("end_price", end.get("price")))
        if None in (st, et, sp, ep) or et <= st or ep == sp:
            return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_ENDPOINT_OR_DIRECTION_EVIDENCE_INVALID", "diagnostics": [f"wave={wid}"]}
        parsed_waves.append({"wave_id": wid, "start_time": st, "end_time": et, "start_price": sp, "end_price": ep,
                             "direction": "UP" if ep > sp else "DOWN", "source_index": i})
    if m1_index is None:
        return {**base, "status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED_OR_NOT_FOUND", "right_of_m1": [], "left_of_m1": [], "group_partitions": {}}
    if any(parsed_waves[i]["end_time"] > parsed_waves[i+1]["start_time"] for i in range(len(parsed_waves)-1)):
        return {**base, "status": "UNKNOWN", "reason": "MONOWAVE_WINDOWS_OVERLAP_OR_REORDERED", "right_of_m1": [], "left_of_m1": [], "group_partitions": {}}

    def bars_for(w):
        try:
            return [b for b in parsed_bars if w["start_time"] <= b["timestamp"] <= w["end_time"]]
        except TypeError:
            return []

    wave_evidence = []
    for w in parsed_waves:
        wb = bars_for(w)
        if not wb:
            wave_evidence.append({**w, "status": "UNKNOWN", "reason": "NO_OHLC_BARS_INSIDE_MONOWAVE_WINDOW", "bars": []})
            continue
        hi = max(b["high"] for b in wb)
        lo = min(b["low"] for b in wb)
        if hi < max(w["start_price"], w["end_price"]) or lo > min(w["start_price"], w["end_price"]):
            wave_evidence.append({**w, "status": "UNKNOWN", "reason": "MONOWAVE_ENDPOINT_OUTSIDE_OHLC_WINDOW", "bars": []})
            continue
        # Directional terminal is the trend-side extreme: high for UP, low for DOWN.
        terminal_value = hi if w["direction"] == "UP" else lo
        terminal_hits = [b for b in wb if (b["high"] if w["direction"] == "UP" else b["low"]) == terminal_value]
        wave_evidence.append({**w, "status": "PASS", "high_price": hi, "low_price": lo,
                              "terminal_candidates": [{"timestamp": b["timestamp"].isoformat(),
                                                       "price": terminal_value,
                                                       "bar_source_index": b["source_index"],
                                                       "price_field": "HIGH" if w["direction"] == "UP" else "LOW"}
                                                      for b in terminal_hits],
                              "bar_count": len(wb)})

    m1 = wave_evidence[m1_index]
    if m1.get("status") != "PASS":
        return {**base, "status": "UNKNOWN", "reason": "M1_OHLC_WINDOW_EVIDENCE_MISSING", "m1": m1,
                "right_of_m1": [], "left_of_m1": [], "group_partitions": {}}

    def right_audit():
        boundary = _time(m2_group_end_time)
        if boundary is None:
            return {"status": "UNKNOWN", "reason": "EXPLICIT_M2_GROUP_END_TIME_REQUIRED", "waves": []}
        post_m1 = wave_evidence[m1_index+1:]
        if any(w["start_time"] < boundary < w["end_time"] for w in post_m1):
            return {"status": "UNKNOWN", "reason": "M2_GROUP_BOUNDARY_CROSSES_MONOWAVE_WINDOW", "waves": []}
        m2_members = [w for w in post_m1 if w["end_time"] <= boundary]
        if any(w.get("status") != "PASS" for w in m2_members):
            return {"status": "UNKNOWN", "reason": "M2_GROUP_MEMBER_OHLC_EVIDENCE_INCOMPLETE", "waves": []}
        prior_high = max([m1["high_price"]] + [w["high_price"] for w in m2_members])
        prior_low = min([m1["low_price"]] + [w["low_price"] for w in m2_members])
        out = []
        for w in wave_evidence[m1_index+1:]:
            if w["end_time"] <= boundary:
                continue
            if w.get("status") != "PASS":
                out.append({"wave_id": w["wave_id"], "status": "UNKNOWN", "reason": w.get("reason")})
                continue
            up = w["direction"] == "UP"
            extreme = w["high_price"] if up else w["low_price"]
            reference = prior_high if up else prior_low
            broke = extreme > reference if up else extreme < reference
            ties = w["terminal_candidates"]
            status = "PASS" if broke and len(ties) == 1 else ("UNKNOWN" if broke else "FAIL")
            out.append({"wave_id": w["wave_id"], "status": status,
                        "reason": "TERMINAL_EXTREME_BREAKS_ALL_PRIOR_RELEVANT_EXTREMES" if broke else "TERMINAL_EXTREME_DOES_NOT_BREAK_PRIOR_RELEVANT_EXTREME",
                        "reference_extreme": "PRIOR_HIGH" if up else "PRIOR_LOW", "reference_price": reference,
                        "terminal_candidates": ties, "alternative_count": len(ties),
                        "prior_high_before_wave": prior_high, "prior_low_before_wave": prior_low})
            prior_high, prior_low = max(prior_high, w["high_price"]), min(prior_low, w["low_price"])
        status = "FAIL" if any(x["status"] == "FAIL" for x in out) else ("UNKNOWN" if not out or any(x["status"] == "UNKNOWN" for x in out) else "PASS")
        return {"status": status, "waves": out, "scope_start": boundary.isoformat()}

    def left_audit():
        boundary = _time(m0_group_start_time)
        if boundary is None:
            return {"status": "UNKNOWN", "reason": "EXPLICIT_M0_GROUP_START_TIME_REQUIRED", "waves": []}
        pre_m1 = wave_evidence[:m1_index]
        if any(w["start_time"] < boundary < w["end_time"] for w in pre_m1):
            return {"status": "UNKNOWN", "reason": "M0_GROUP_BOUNDARY_CROSSES_MONOWAVE_WINDOW", "waves": []}
        m0_members = [w for w in pre_m1 if w["start_time"] >= boundary]
        if any(w.get("status") != "PASS" for w in m0_members):
            return {"status": "UNKNOWN", "reason": "M0_GROUP_MEMBER_OHLC_EVIDENCE_INCOMPLETE", "waves": []}
        later_high = max([m1["high_price"]] + [w["high_price"] for w in m0_members])
        later_low = min([m1["low_price"]] + [w["low_price"] for w in m0_members])
        out = []
        for w in reversed(wave_evidence[:m1_index]):
            if w["start_time"] >= boundary:
                continue
            if w.get("status") != "PASS":
                out.append({"wave_id": w["wave_id"], "status": "UNKNOWN", "reason": w.get("reason")})
                continue
            up = w["direction"] == "UP"
            extreme = w["low_price"] if up else w["high_price"]
            reference = later_low if up else later_high
            broke = extreme < reference if up else extreme > reference
            hits = [b for b in bars_for(w) if (b["low"] if up else b["high"]) == extreme]
            candidates = [{"timestamp": b["timestamp"].isoformat(), "price": extreme,
                           "bar_source_index": b["source_index"], "price_field": "LOW" if up else "HIGH"}
                          for b in hits]
            status = "PASS" if broke and len(candidates) == 1 else ("UNKNOWN" if broke else "FAIL")
            out.append({"wave_id": w["wave_id"], "status": status,
                        "reason": "REVERSE_TERMINAL_EXTREME_BREAKS_ALL_LATER_RELEVANT_EXTREMES" if broke else "REVERSE_TERMINAL_EXTREME_DOES_NOT_BREAK_LATER_RELEVANT_EXTREME",
                        "reference_extreme": "LATER_LOW" if up else "LATER_HIGH", "reference_price": reference,
                        "terminal_candidates": candidates, "alternative_count": len(candidates),
                        "later_high_before_reverse_wave": later_high, "later_low_before_reverse_wave": later_low})
            later_high, later_low = max(later_high, w["high_price"]), min(later_low, w["low_price"])
        status = "FAIL" if any(x["status"] == "FAIL" for x in out) else ("UNKNOWN" if not out or any(x["status"] == "UNKNOWN" for x in out) else "PASS")
        return {"status": status, "waves": out, "scope_end": boundary.isoformat()}

    def partitions(role: str, start_time: Any, end_time: Any):
        st, et = _time(start_time), _time(end_time)
        if st is None or et is None:
            return {"status": "UNKNOWN", "reason": f"EXPLICIT_{role}_GROUP_BOUNDS_REQUIRED", "candidates": []}
        members = [w for w in wave_evidence if w["start_time"] >= st and w["end_time"] <= et]
        if not members:
            return {"status": "UNKNOWN", "reason": "NO_EXPLICIT_MONOWAVE_WINDOWS_INSIDE_GROUP_BOUNDS", "candidates": []}
        if any(member.get("status") != "PASS" for member in members):
            return {"status": "UNKNOWN", "reason": "GROUP_MEMBER_OHLC_EVIDENCE_INCOMPLETE", "candidates": [],
                    "member_wave_ids": [x["wave_id"] for x in members]}
        for i, member in enumerate(members):
            if i and (members[i-1]["end_time"] != member["start_time"] or members[i-1]["end_price"] != member["start_price"]):
                return {"status": "UNKNOWN", "reason": "GROUP_MEMBER_PIVOT_CONTINUITY_NOT_ESTABLISHED", "candidates": [],
                        "member_wave_ids": [x["wave_id"] for x in members]}
            if i and members[i-1]["direction"] == member["direction"]:
                return {"status": "UNKNOWN", "reason": "GROUP_MEMBER_DIRECTIONS_DO_NOT_ALTERNATE", "candidates": [],
                        "member_wave_ids": [x["wave_id"] for x in members]}
        candidates = []
        for i in range(len(members)):
            for j in range(i+1, len(members)+1):
                subset = members[i:j]
                if len(subset) % 2:
                    candidates.append({"member_wave_ids": [x["wave_id"] for x in subset],
                                       "cardinality": len(subset),
                                       "start_time": subset[0]["start_time"].isoformat(),
                                       "end_time": subset[-1]["end_time"].isoformat(),
                                       "candidate_only": True, "selected": False})
        whole_is_odd = len(members) % 2 == 1
        whole_candidate = next((x for x in candidates if x["member_wave_ids"] == [w["wave_id"] for w in members]), None)
        return {"status": "PASS" if whole_is_odd else "FAIL", "role": role,
                "group_member_count": len(members), "whole_group_cardinality_status": "PASS" if whole_is_odd else "FAIL",
                "reason": None if whole_is_odd else "SOURCE_GROUP_CARDINALITY_MUST_BE_ONE_OR_ODD",
                "candidate_count": len(candidates), "whole_group_candidate": whole_candidate,
                "candidates": candidates, "rule": "ONE_OR_ANY_ODD_NUMBER_OF_MONOWAVES",
                "candidate_semantics": "ALL_CONTIGUOUS_ODD_WINDOWS; WHOLE_GROUP_CANDIDATE_IS_THE_COMPLETE_EXPLICIT_BOUNDARY_WINDOW"}

    right = right_audit()
    left = left_audit()
    m1_start, m1_end = m1["start_time"], m1["end_time"]
    group_partitions = {
        "M0": partitions("M0", m0_group_start_time, m1_start),
        "M2": partitions("M2", m1_end, m2_group_end_time),
    }
    statuses = [right["status"], left["status"], group_partitions["M0"]["status"], group_partitions["M2"]["status"]]
    overall = "FAIL" if "FAIL" in statuses else ("PASS" if all(x == "PASS" for x in statuses) else "UNKNOWN")
    return {**base, "status": overall, "m1_wave_id": m1_wave_id,
            "right_of_m2_group": right, "left_of_m0_group": left,
            "group_partitions": group_partitions,
            "m1_ohlc_extremes": {"high": m1["high_price"], "low": m1["low_price"], "bar_count": m1["bar_count"]},
            "limitations": ["MONOWAVE_WINDOWS_AND_DIRECTIONS_ARE_EXPLICIT_INPUTS_NOT_DISCOVERED",
                            "OHLC_DOES_NOT_REVEAL_INTRABAR_ORDER", "TIED_TERMINAL_EXTREMES_REMAIN_ALTERNATIVES",
                            "M0_M2_GROUP_PARTITIONS_ARE_NOT_CANONICALLY_SELECTED",
                            "SOURCE_RULES_APPLY_TO_WAVES_OUTSIDE_M0_M2_GROUPS"],
            "interpretation": "OHLC_TERMINAL_BREAK_CANDIDATES_FOR_M_MINUS_2_THROUGH_M4; M0_M2_PARTITIONS_RETAINED_AS_ODD_CARDINALITY_ALTERNATIVES"}


SDE_HANDOFF_ENGINE = "CH3-SDE11-PIVOT-MONOWAVE-HANDOFF-1.0"
SDE_HANDOFF_LOCATOR = "SDE-1.1 immutable multi-degree pivot/monowave ledger; Chapter 3 Observation pp.86-93 (group cardinality and break observations)"


SDE_INTERNAL_TURN_ENGINE = "CH3-SDE11-INTERNAL-TURNING-POINT-PATHS-1.0"
SDE_INTERNAL_TURN_LOCATOR = (
    "Chapter 3 Rules of Observation; Figures 3-22a/3-22b; chapter-relative pp.3-30..3-31; "
    "PDF physical pp.91..92; printed footer counters 79..80"
)


def enumerate_sde_internal_turning_point_paths(
    windows: Sequence[Mapping[str, Any]],
    bars: Sequence[Mapping[str, Any]],
    ambiguous_bars: Sequence[Mapping[str, Any]],
    m1_index: int,
    m0_group_length: int,
    m2_group_length: int,
    *,
    max_group_members: int | None = None,
    max_paths_per_side: int = 512,
) -> dict[str, Any]:
    """Enumerate source-defined m(-2)..m4 terminal-point alternatives.

    The SDE windows are atomic evidence only; this routine does not redetect
    pivots. M0/M2 lengths are one-or-odd candidates generated by the caller.
    By default every available extension-group length is enumerated; an
    explicit max_group_members is only a caller-imposed resource bound and
    never represented as a source rule. Extension groups may contain one or
    more windows (no unstated parity constraint is introduced).

    Forward groups terminate at an endpoint that strictly breaks a prior
    high or low. Reverse-time groups terminate at their older starting pivot
    when that point strictly breaks a later high or low. Every possible
    contiguous group length is retained; failed and unresolved alternatives
    remain visible and no path is selected.
    """
    base = {
        "engine_version": SDE_INTERNAL_TURN_ENGINE,
        "source_locator": SDE_INTERNAL_TURN_LOCATOR,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "candidate_only": True,
        "selected": False,
        "canonical": False,
        "structural_mutation_allowed": False,
        "certifying": False,
    }
    n = len(windows) if isinstance(windows, Sequence) else 0
    if (max_group_members is not None and (isinstance(max_group_members, bool) or not isinstance(max_group_members, int) or max_group_members < 1)):
        return {**base, "status": "UNKNOWN_INVALID_GROUP_MEMBER_LIMIT", "left_paths": [], "right_paths": []}
    if isinstance(max_paths_per_side, bool) or not isinstance(max_paths_per_side, int) or max_paths_per_side < 1:
        return {**base, "status": "UNKNOWN_INVALID_PATH_LIMIT", "left_paths": [], "right_paths": []}
    if (not isinstance(windows, Sequence) or isinstance(windows, (str, bytes))
            or not isinstance(bars, Sequence) or isinstance(bars, (str, bytes))
            or not isinstance(ambiguous_bars, Sequence) or isinstance(ambiguous_bars, (str, bytes))
            or not isinstance(m1_index, int) or m1_index < 0 or m1_index >= n
            or not isinstance(m0_group_length, int) or m0_group_length < 1 or m0_group_length % 2 != 1
            or not isinstance(m2_group_length, int) or m2_group_length < 1 or m2_group_length % 2 != 1):
        return {**base, "status": "UNKNOWN", "reason": "INTERNAL_TURNING_POINT_SCOPE_INVALID",
                "left_paths": [], "right_paths": []}
    m0_start = m1_index - m0_group_length
    m2_start = m1_index + 1
    m2_end = m2_start + m2_group_length
    if m0_start < 2 or m2_end + 2 > n:
        return {**base, "status": "UNKNOWN", "reason": "M_MINUS2_THROUGH_M4_SCOPE_NOT_AVAILABLE",
                "left_paths": [], "right_paths": [],
                "scope": {"m0_start_index": m0_start, "m1_index": m1_index,
                          "m2_end_index_exclusive": m2_end}}

    normalized_bars = []
    for i, raw in enumerate(bars):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_ROW_NOT_MAPPING",
                    "diagnostics": [f"bar={i}"], "left_paths": [], "right_paths": []}
        high = _number(raw.get("high", raw.get("High")))
        low = _number(raw.get("low", raw.get("Low")))
        timestamp = _time(raw.get("timestamp", raw.get("Timestamp")))
        try:
            source_index = int(raw.get("source_index", i))
        except (TypeError, ValueError):
            source_index = i
        if high is None or low is None or high < low:
            return {**base, "status": "UNKNOWN", "reason": "OHLC_HIGH_LOW_INVALID",
                    "diagnostics": [f"bar={i}"], "left_paths": [], "right_paths": []}
        normalized_bars.append({"source_index": source_index, "timestamp": timestamp,
                                "high": high, "low": low})

    def bar_span(group: Sequence[Mapping[str, Any]]) -> tuple[int, int] | None:
        if not group:
            return None
        try:
            return int(group[0]["start_pivot"]["index"]), int(group[-1]["end_pivot"]["index"])
        except (KeyError, TypeError, ValueError):
            return None

    def context_extremes(context: Sequence[Mapping[str, Any]]) -> tuple[float, float] | None:
        span = bar_span(context)
        if span is None:
            return None
        lo_idx, hi_idx = span
        selected = [b for b in normalized_bars if lo_idx <= b.get("source_index", -1) <= hi_idx]
        if not selected:
            return None
        try:
            return max(float(b["high"]) for b in selected), min(float(b["low"]) for b in selected)
        except (KeyError, TypeError, ValueError):
            return None

    def score_group(role: str, start: int, end: int,
                    context: Sequence[Mapping[str, Any]], *, reverse: bool) -> dict[str, Any]:
        group = list(windows[start:end])
        ids = [str(w.get("wave_id")) for w in group]
        out = {"role": role, "member_wave_ids": ids, "member_count": len(group),
               "start_window_index": start, "end_window_index_exclusive": end,
               "candidate_only": True, "selected": False, "canonical": False}
        if not group:
            return {**out, "status": "UNKNOWN", "reason": "EMPTY_INTERNAL_GROUP"}
        if any(w.get("status") != "PASS" for w in group):
            return {**out, "status": "UNKNOWN", "reason": "SDE_MEMBER_WINDOW_NOT_CONFIRMED"}
        group_span = bar_span(group)
        context_span = bar_span(context)
        if group_span is None or context_span is None:
            return {**out, "status": "UNKNOWN", "reason": "GROUP_OR_REFERENCE_BAR_SPAN_MISSING"}
        g0, g1 = group_span
        ref_extremes = context_extremes(context)
        if ref_extremes is None:
            return {**out, "status": "UNKNOWN", "reason": "REFERENCE_HIGH_LOW_EVIDENCE_MISSING"}
        ref_high, ref_low = ref_extremes
        terminal = group[0]["start_pivot"] if reverse else group[-1]["end_pivot"]
        price = _number(terminal.get("price"))
        kind = str(terminal.get("type") or "").upper()
        confirmation = str(terminal.get("confirmation_state") or "UNKNOWN").upper()
        if price is None or kind not in {"HIGH", "LOW"}:
            return {**out, "status": "UNKNOWN", "reason": "TERMINAL_PIVOT_KIND_OR_PRICE_MISSING"}
        reference = ref_high if kind == "HIGH" else ref_low
        broke = price > reference if kind == "HIGH" else price < reference
        ambiguities = []
        for amb in ambiguous_bars:
            try:
                idx = int(amb.get("index"))
            except (TypeError, ValueError, AttributeError):
                continue
            if g0 <= idx <= g1 or context_span[0] <= idx <= context_span[1]:
                ambiguities.append({"index": idx, "type": amb.get("type", "DUAL_EXTREMA_AMBIGUOUS"),
                                    "intrabar_order": "UNKNOWN_FROM_OHLC"})
        price_field = "high" if kind == "HIGH" else "low"
        try:
            terminal_index = int(terminal.get("index"))
        except (TypeError, ValueError):
            terminal_index = None
        hits = [b for b in normalized_bars if g0 <= b.get("source_index", -1) <= g1
                and _number(b.get(price_field)) == price]
        alternatives = [{"source_bar_index": b.get("source_index"),
                         "timestamp": b.get("timestamp").isoformat() if hasattr(b.get("timestamp"), "isoformat") else str(b.get("timestamp")),
                         "price": price, "price_field": kind}
                        for b in hits]
        exact_terminal_bar = [b for b in normalized_bars
                              if b.get("source_index") == terminal_index
                              and _number(b.get(price_field)) == price]
        if ambiguities:
            status, reason = "UNKNOWN", "DUAL_EXTREMA_INTRABAR_PATH_OR_REFERENCE_AMBIGUOUS"
        elif confirmation not in {"CONFIRMED", "COMPLETED", "CONFIRMED_HISTORY"}:
            status, reason = "UNKNOWN", "TERMINAL_PIVOT_NOT_CONFIRMED"
        elif terminal_index is None or len(exact_terminal_bar) != 1:
            status, reason = "UNKNOWN", "TERMINAL_PIVOT_SOURCE_BAR_MISMATCH"
        elif len(alternatives) != 1:
            status, reason = "UNKNOWN", "TERMINAL_EXTREME_NOT_UNIQUE_WITHIN_CANDIDATE_GROUP"
        elif broke:
            status, reason = "PASS", "REVERSE_TERMINAL_BREAKS_LATER_HIGH_OR_LOW" if reverse else "TERMINAL_BREAKS_PREVIOUS_HIGH_OR_LOW"
        else:
            status, reason = "FAIL", "REVERSE_TERMINAL_DOES_NOT_BREAK_LATER_HIGH_OR_LOW" if reverse else "TERMINAL_DOES_NOT_BREAK_PREVIOUS_HIGH_OR_LOW"
        return {**out, "status": status, "reason": reason,
                "terminal_point": {"pivot_id": terminal.get("pivot_id"), "index": terminal.get("index"),
                                   "timestamp": terminal.get("timestamp"), "type": kind, "price": price,
                                   "confirmation_state": confirmation},
                "reference_extreme": "LATER_HIGH" if reverse and kind == "HIGH" else
                                     "LATER_LOW" if reverse else "PREVIOUS_HIGH" if kind == "HIGH" else "PREVIOUS_LOW",
                "reference_price": reference, "strict_break_observed": broke,
                "terminal_point_alternatives": alternatives,
                "terminal_source_bar_match": len(exact_terminal_bar) == 1,
                "alternative_count": len(alternatives), "ambiguous_bars": ambiguities,
                "reference_window_ids": [str(w.get("wave_id")) for w in context]}

    left_paths = []
    left_truncated = False
    left_limit = (m0_start if max_group_members is None else min(max_group_members, m0_start))
    # m(-1) touches the left edge of M0; m(-2) touches the left edge of m(-1).
    for m_minus1_len in range(1, left_limit + 1):
        m_minus1_start = m0_start - m_minus1_len
        m_minus1 = score_group("M_MINUS_1", m_minus1_start, m0_start,
                               windows[m0_start:m1_index + 1], reverse=True)
        m_minus2_limit = (m_minus1_start if max_group_members is None else min(max_group_members, m_minus1_start))
        for m_minus2_len in range(1, m_minus2_limit + 1):
            m_minus2_start = m_minus1_start - m_minus2_len
            m_minus2 = score_group("M_MINUS_2", m_minus2_start, m_minus1_start,
                                   windows[m_minus2_start + m_minus2_len:m1_index + 1], reverse=True)
            states = (m_minus1["status"], m_minus2["status"])
            path_status = "FAIL" if "FAIL" in states else ("PASS" if all(x == "PASS" for x in states) else "UNKNOWN")
            if len(left_paths) >= max_paths_per_side:
                left_truncated = True
                break
            left_paths.append({"path_id": f"LEFT:{m_minus2_len}:{m_minus1_len}",
                               "status": path_status, "m_minus2": m_minus2, "m_minus1": m_minus1,
                               "selected": False, "canonical": False})
        if left_truncated:
            break

    right_paths = []
    right_truncated = False
    # m3 touches the right edge of M2; m4 touches the right edge of m3.
    available_right = n - m2_end
    right_limit = (available_right if max_group_members is None else min(max_group_members, available_right))
    for m3_len in range(1, right_limit + 1):
        m3_end = m2_end + m3_len
        m3 = score_group("M3", m2_end, m3_end, windows[m1_index:m2_end], reverse=False)
        m4_limit = (n - m3_end if max_group_members is None else min(max_group_members, n - m3_end))
        for m4_len in range(1, m4_limit + 1):
            m4_end = m3_end + m4_len
            m4 = score_group("M4", m3_end, m4_end, windows[m1_index:m3_end], reverse=False)
            states = (m3["status"], m4["status"])
            path_status = "FAIL" if "FAIL" in states else ("PASS" if all(x == "PASS" for x in states) else "UNKNOWN")
            if len(right_paths) >= max_paths_per_side:
                right_truncated = True
                break
            right_paths.append({"path_id": f"RIGHT:{m3_len}:{m4_len}",
                                "status": path_status, "m3": m3, "m4": m4,
                                "selected": False, "canonical": False})
        if right_truncated:
            break

    left_pass = sum(x["status"] == "PASS" for x in left_paths)
    right_pass = sum(x["status"] == "PASS" for x in right_paths)
    central_windows = list(windows[m0_start:m1_index]) + [windows[m1_index]] + list(windows[m2_start:m2_end])
    central_states = [x.get("status") for x in central_windows]
    central_status = "PASS" if central_states and all(x == "PASS" for x in central_states) else "UNKNOWN"
    group_scope_complete = max_group_members is None or (
        left_limit >= m0_start and right_limit >= available_right
    )
    if left_truncated or right_truncated or not group_scope_complete:
        status = "UNKNOWN"
    elif left_pass and right_pass and central_status == "PASS":
        status = "PASS"
    elif any(x["status"] == "UNKNOWN" for x in left_paths + right_paths) or central_status == "UNKNOWN":
        status = "UNKNOWN"
    else:
        status = "FAIL"
    return {**base, "status": status, "central_m0_m1_m2_evidence_status": central_status,
            "m1_index": m1_index, "m0_group_length": m0_group_length,
            "m2_group_length": m2_group_length,
            "left_paths": left_paths, "right_paths": right_paths,
            "left_path_count": len(left_paths), "right_path_count": len(right_paths),
            "left_passing_path_count": left_pass, "right_passing_path_count": right_pass,
            "full_left_right_passing_combinations": left_pass * right_pass,
            "left_path_enumeration_truncated": left_truncated,
            "right_path_enumeration_truncated": right_truncated,
            "path_enumeration_complete": not (left_truncated or right_truncated),
            "group_scope_complete": group_scope_complete,
            "max_group_members_limit": max_group_members,
            "group_cardinality_policy": {
                "M0": "ONE_OR_ANY_ODD_NUMBER_OF_MONOWAVES",
                "M2": "ONE_OR_ANY_ODD_NUMBER_OF_MONOWAVES",
                "M_MINUS_2_M_MINUS_1_M3_M4": "ONE_OR_MORE_MONOWAVES; NO_UNSTATED_PARITY_FILTER"},
            "break_policy": {
                "forward": "GROUP_TERMINAL_HIGH_MUST_STRICTLY_EXCEED_ALL_PREVIOUS_HIGHS_OR_TERMINAL_LOW_MUST_STRICTLY_BREAK_ALL_PREVIOUS_LOWS",
                "reverse": "OLDER_GROUP_START_HIGH_MUST_STRICTLY_EXCEED_ALL_LATER_HIGHS_OR_START_LOW_MUST_STRICTLY_BREAK_ALL_LATER_LOWS",
                "strict_inequality": True,
                "terminal_point_alternatives_preserved": True},
            "selected_path_id": None,
            "interpretation": "ALL_CONTIGUOUS_SOURCE_BREAK_PATHS_RETAINED; NO_INTERNAL_TURN_OR_GROUP_SELECTED"}

def summarize_sde_observation_partition_candidates(
    candidates: Sequence[Mapping[str, Any]],
    *,
    enumeration_complete: bool,
    group_domain_complete: bool,
) -> dict[str, Any]:
    """Classify all candidate partitions without selecting a canonical one.

    A unique result means exactly one source-consistent candidate remains within
    the complete supplied SDE window universe. It does not confer Neely degree,
    canonical identity, certification, or mutation authority.
    """
    base = {
        "engine_version": "CH3-OBSERVATION-PARTITION-ADJUDICATION-1.0",
        "source_locator": "Chapter 3 Observation; PDF physical pp.86-93; footer counters 74-81; Figures 3-20a/b, 3-21a/b, 3-22a/b",
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "candidate_only": True,
        "selected_candidate_id": None,
        "canonical": False,
        "structural_mutation_allowed": False,
        "certifying": False,
    }
    if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
        return {**base, "status": "UNKNOWN_CANDIDATE_SEQUENCE_INVALID", "counts": {}, "candidate_results": []}
    rows = []
    for i, candidate in enumerate(candidates):
        if not isinstance(candidate, Mapping):
            return {**base, "status": "UNKNOWN_CANDIDATE_ROW_INVALID", "diagnostics": [f"index={i}"],
                    "counts": {}, "candidate_results": []}
        window_state = str(candidate.get("window_status") or "UNKNOWN").upper()
        internal = candidate.get("internal_turning_point_audit")
        internal_state = str(internal.get("status") or "UNKNOWN").upper() if isinstance(internal, Mapping) else "UNKNOWN"
        if window_state == "FAIL" or internal_state == "FAIL":
            state = "FAIL"
        elif window_state == "PASS" and internal_state == "PASS":
            state = "PASS"
        else:
            state = "UNKNOWN"
        rows.append({
            "candidate_id": candidate.get("candidate_id"),
            "m1_wave_id": candidate.get("m1_wave_id"),
            "m0_group_wave_ids": list(candidate.get("m0_group_wave_ids") or []),
            "m2_group_wave_ids": list(candidate.get("m2_group_wave_ids") or []),
            "window_status": window_state,
            "internal_turning_point_status": internal_state,
            "source_consistency_status": state,
            "selected": False,
            "canonical": False,
        })
    counts = {state: sum(1 for row in rows if row["source_consistency_status"] == state)
              for state in ("PASS", "FAIL", "UNKNOWN")}
    complete = bool(enumeration_complete and group_domain_complete)
    if not complete:
        status = "UNKNOWN_CANDIDATE_DOMAIN_NOT_EXHAUSTIVE"
    elif not rows:
        status = "UNKNOWN_NO_CANDIDATE_PARTITIONS_IN_SUPPLIED_WINDOW_UNIVERSE"
    elif counts["UNKNOWN"]:
        status = "UNKNOWN_COMPETING_PARTITIONS_REMAIN_UNRESOLVED"
    elif counts["PASS"] == 1:
        status = "UNIQUE_SOURCE_CONSISTENT_PARTITION_NONCANONICAL"
    elif counts["PASS"] > 1:
        status = "MULTIPLE_SOURCE_CONSISTENT_PARTITIONS_REMAIN"
    else:
        status = "NO_SOURCE_CONSISTENT_PARTITION_IN_SUPPLIED_WINDOW_UNIVERSE"
    return {**base, "status": status, "candidate_domain_exhaustive_within_supplied_sde_windows": complete,
            "enumeration_complete": bool(enumeration_complete), "group_domain_complete": bool(group_domain_complete),
            "counts": counts, "candidate_results": rows,
            "decision_policy": "UNIQUE_IS_EVIDENCE_UNIQUENESS_ONLY; NEVER_CANONICAL; ANY_UNKNOWN_OR_TRUNCATION_WITHHOLDS_UNIQUENESS"}


def audit_sde_pivot_monowave_handoff(
    sde_ledger: Mapping[str, Any],
    bars: Sequence[Mapping[str, Any]],
    *,
    timeframe: str | None = None,
    max_group_members: int | None = None,
    max_candidates_per_level: int = 512,
) -> dict[str, Any]:
    """Validate SDE-1.1 pivots/windows against OHLC and enumerate M1-role candidates.

    This is a discovery handoff, not a second pivot detector. It consumes the
    SDE ledger's degree-specific pivots and adjacent-pivot monowaves, verifies
    every referenced pivot against its source OHLC row, preserves ambiguity
    and confirmation state, and enumerates M1-centered candidate windows.

    For each possible M1 monowave, M0/M2 candidate groups are contiguous odd
    suffix/prefix partitions. Two earlier and two later extension waves are
    reserved. No M1 label, group partition, degree or structure is selected.
    """
    base = {
        "engine_version": SDE_HANDOFF_ENGINE,
        "source_locator": SDE_HANDOFF_LOCATOR,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "timeframe": timeframe or sde_ledger.get("timeframe"),
        "authority": AUTHORITY, "candidate_only": True,
        "structural_mutation_allowed": False,
        "canonical_precedence_selected": False, "certifying": False,
    }
    if max_group_members is not None and (isinstance(max_group_members, bool) or not isinstance(max_group_members, int) or max_group_members < 1):
        return {**base, "status": "UNKNOWN_INVALID_GROUP_MEMBER_LIMIT", "levels": {}}
    if isinstance(max_candidates_per_level, bool) or not isinstance(max_candidates_per_level, int) or max_candidates_per_level < 1:
        return {**base, "status": "UNKNOWN_INVALID_CANDIDATE_LIMIT", "levels": {}}
    if not isinstance(sde_ledger, Mapping) or not isinstance(sde_ledger.get("levels"), Mapping):
        return {**base, "status": "UNKNOWN", "reason": "SDE_LEDGER_LEVELS_MISSING", "levels": {}}
    expected_ledger_hash = str(sde_ledger.get("ledger_sha256") or "")
    hash_body = dict(sde_ledger)
    hash_body.pop("ledger_sha256", None)
    actual_ledger_hash = hashlib.sha256(json.dumps(hash_body, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    if not expected_ledger_hash or expected_ledger_hash != actual_ledger_hash:
        return {**base, "status": "UNKNOWN", "reason": "SDE_LEDGER_SHA256_MISSING_OR_MISMATCH", "expected_ledger_sha256": expected_ledger_hash or None, "actual_ledger_sha256": actual_ledger_hash, "levels": {}}
    if not isinstance(bars, Sequence) or isinstance(bars, (str, bytes)) or not bars:
        return {**base, "status": "UNKNOWN", "reason": "SOURCE_OHLC_BARS_MISSING", "levels": {}}
    parsed=[]; prev=None; tz=None
    for i, raw in enumerate(bars):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_ROW_NOT_MAPPING", "diagnostics": [f"bar={i}"], "levels": {}}
        ts=_time(raw.get("timestamp", raw.get("Timestamp")))
        o=_number(raw.get("open", raw.get("Open"))); h=_number(raw.get("high", raw.get("High")))
        l=_number(raw.get("low", raw.get("Low"))); c=_number(raw.get("close", raw.get("Close")))
        if ts is None or None in (o,h,l,c) or h < max(o,c,l) or l > min(o,c,h):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_TIMESTAMP_OR_RANGE_INVALID", "diagnostics": [f"bar={i}"], "levels": {}}
        if tz is None: tz=ts.tzinfo is not None
        elif tz != (ts.tzinfo is not None):
            return {**base, "status": "UNKNOWN", "reason": "OHLC_TIMEZONE_AWARENESS_MISMATCH", "levels": {}}
        if prev is not None:
            try:
                if ts <= prev: return {**base, "status": "UNKNOWN", "reason": "OHLC_NOT_STRICTLY_CHRONOLOGICAL;_INPUT_NOT_REORDERED", "diagnostics": [f"bar={i}"], "levels": {}}
            except TypeError:
                return {**base, "status": "UNKNOWN", "reason": "OHLC_TIMESTAMP_COMPARISON_INVALID", "levels": {}}
        prev=ts; parsed.append({"timestamp":ts,"open":o,"high":h,"low":l,"close":c,"source_index":i})

    level_results={}
    for level, payload in sde_ledger["levels"].items():
        if not isinstance(payload, Mapping):
            level_results[str(level)]={"status":"UNKNOWN","reason":"SDE_LEVEL_PAYLOAD_INVALID"}; continue
        pivots=payload.get("pivots")
        waves=payload.get("monowaves")
        ambiguities=payload.get("ambiguities", [])
        if not isinstance(pivots, Sequence) or not isinstance(waves, Sequence):
            level_results[str(level)]={"status":"UNKNOWN","reason":"SDE_PIVOTS_OR_MONOWAVES_MISSING"}; continue
        pivot_by_id={}; pivot_rows=[]; errors=[]
        for pi, pivot in enumerate(pivots):
            if not isinstance(pivot, Mapping): errors.append(f"PIVOT_NOT_MAPPING:{pi}"); continue
            idx=pivot.get("index"); typ=str(pivot.get("type") or "").upper()
            try: idx=int(idx)
            except (TypeError,ValueError): errors.append(f"PIVOT_INDEX_INVALID:{pi}"); continue
            if idx < 0 or idx >= len(parsed): errors.append(f"PIVOT_INDEX_OUT_OF_RANGE:{pi}"); continue
            bar=parsed[idx]; pts=_time(pivot.get("timestamp")); price=_number(pivot.get("price"))
            if pts is None or pts != bar["timestamp"]:
                errors.append(f"PIVOT_TIMESTAMP_BAR_MISMATCH:{pi}"); continue
            expected=bar["high"] if typ=="HIGH" else bar["low"] if typ=="LOW" else None
            if expected is None or price is None or price != expected:
                errors.append(f"PIVOT_PRICE_BAR_MISMATCH:{pi}"); continue
            pid=str(pivot.get("pivot_id") or pivot.get("id") or f"{level}:{idx}:{typ}")
            if pid in pivot_by_id: errors.append(f"DUPLICATE_PIVOT_ID:{pid}"); continue
            row={"pivot_id":pid,"index":idx,"timestamp":pts.isoformat(),"price":price,"type":typ,
                 "confirmation_state":str(pivot.get("confirmation_state") or "UNKNOWN").upper(),
                 "candidate_status":pivot.get("candidate_status"),"degree_candidate":pivot.get("degree_candidate",level),
                 "source_bar_index":idx}
            pivot_by_id[pid]=row; pivot_rows.append(row)
        ambiguous_rows=[]
        for ai, amb in enumerate(ambiguities if isinstance(ambiguities, Sequence) else []):
            if isinstance(amb, Mapping):
                ambiguous_rows.append({"index":amb.get("index"),"timestamp":amb.get("timestamp"),
                                       "type":amb.get("type","DUAL_EXTREMA_AMBIGUOUS"),
                                       "intrabar_order":"UNKNOWN_FROM_OHLC"})
        pivot_rows.sort(key=lambda x:x["index"])
        windows=[]; wave_errors=[]
        for wi,w in enumerate(waves):
            if not isinstance(w, Mapping): wave_errors.append(f"WAVE_NOT_MAPPING:{wi}"); continue
            a=w.get("start") if isinstance(w.get("start"),Mapping) else {}
            b=w.get("end") if isinstance(w.get("end"),Mapping) else {}
            aid=str(a.get("pivot_id") or w.get("parent_pivot") or "")
            bids=w.get("child_pivots") if isinstance(w.get("child_pivots"),list) else []
            bid=str(b.get("pivot_id") or (bids[0] if bids else ""))
            pa,pb=pivot_by_id.get(aid),pivot_by_id.get(bid)
            if pa is None or pb is None:
                wave_errors.append(f"WAVE_ENDPOINT_PIVOT_NOT_IN_VALIDATED_LEDGER:{wi}"); continue
            if pb["index"] <= pa["index"]:
                wave_errors.append(f"WAVE_PIVOT_TIME_ORDER_INVALID:{wi}"); continue
            interior_ambiguities=[x for x in ambiguous_rows if isinstance(x.get("index"),int) and pa["index"] < x["index"] < pb["index"]]
            same_type_endpoints = pa["type"] == pb["type"]
            confirmation=str(w.get("confirmation_state") or "UNKNOWN").upper()
            state="UNKNOWN" if interior_ambiguities or same_type_endpoints or confirmation not in {"CONFIRMED","COMPLETED"} else "PASS"
            windows.append({"wave_id":str(w.get("id") or w.get("wave_id") or f"{level}-MW{wi+1}"),
                "degree":str(level),"start_pivot":pa,"end_pivot":pb,
                "direction":"UP" if pb["price"]>pa["price"] else "DOWN",
                "abs_change":abs(pb["price"]-pa["price"]),"bar_count":pb["index"]-pa["index"],
                "confirmation_state":confirmation,"status":state,
                "reason":"AMBIGUOUS_INTRABAR_PATH" if interior_ambiguities else "SAME_TYPE_ENDPOINTS_UNRESOLVED_INTERMEDIATE_PIVOT" if same_type_endpoints else None,
                "interior_ambiguous_bars":interior_ambiguities,
                "source_wave_index":wi,"source_sde_wave":dict(w)})
        windows.sort(key=lambda x:x["start_pivot"]["index"])
        for wi in range(1, len(windows)):
            previous, current = windows[wi-1], windows[wi]
            if previous["end_pivot"]["pivot_id"] != current["start_pivot"]["pivot_id"]:
                wave_errors.append(f"NONCONTIGUOUS_SDE_MONOWAVE_PIVOT_CHAIN:{wi}")
            if previous["end_pivot"]["index"] != current["start_pivot"]["index"]:
                wave_errors.append(f"SDE_MONOWAVE_TIME_GAP_OR_OVERLAP:{wi}")
        if errors or wave_errors:
            level_results[str(level)]={"status":"UNKNOWN","reason":"SDE_LEDGER_OHLC_RECONCILIATION_INCOMPLETE",
                "pivot_errors":errors,"wave_errors":wave_errors,"validated_pivots":pivot_rows,
                "ambiguous_bars":ambiguous_rows,"monowave_windows":windows,"candidate_m1_windows":[]}
            continue
        # Every candidate M1 is retained. Odd group partitions are enumerated
        # on both sides, reserving two external waves on either side.
        m1_candidates=[]; truncated=False; group_domain_bounded=False
        for mi,m1 in enumerate(windows):
            max_m0=(mi-2 if max_group_members is None else min(max_group_members,mi-2))
            max_m2=(len(windows)-mi-3 if max_group_members is None else min(max_group_members,len(windows)-mi-3))
            if max_group_members is not None and (max_m0 < mi-2 or max_m2 < len(windows)-mi-3):
                group_domain_bounded = True
            if max_m0 < 1 or max_m2 < 1: continue
            m0_groups=[windows[mi-k:mi] for k in range(1,max_m0+1,2)]
            m2_groups=[windows[mi+1:mi+1+k] for k in range(1,max_m2+1,2)]
            for m0g in m0_groups:
                for m2g in m2_groups:
                    left_extension = windows[mi-len(m0g)-2:mi-len(m0g)]
                    right_extension = windows[mi+1+len(m2g):mi+3+len(m2g)]
                    # The source reserves m(-2), m(-1), m3 and m4 around
                    # potentially multi-member M0/M2 groups. Total window size
                    # is therefore not fixed at seven; only the two external
                    # waves on each side are fixed.
                    if len(left_extension) != 2 or len(right_extension) != 2:
                        continue
                    ids=[x["wave_id"] for x in left_extension] + [x["wave_id"] for x in m0g] + [m1["wave_id"]] + [x["wave_id"] for x in m2g] + [x["wave_id"] for x in right_extension]
                    if len(m1_candidates) >= max_candidates_per_level:
                        truncated = True
                        break
                    m1_candidates.append({"candidate_id":f"{level}:M1:{m1['wave_id']}:M0{len(m0g)}:M2{len(m2g)}",
                        "m1_anchor_wave_id":m1["wave_id"],"m_minus2_m_minus1_wave_ids":ids[:2],
                        "m0_group_wave_ids":[x["wave_id"] for x in m0g],"m1_wave_id":m1["wave_id"],
                        "m2_group_wave_ids":[x["wave_id"] for x in m2g],"m3_m4_wave_ids":ids[-2:],
                        "m0_cardinality":len(m0g),"m2_cardinality":len(m2g),
                        "window_wave_ids":ids,"window_status":"PASS" if all(x["status"]=="PASS" for x in windows[mi-len(m0g)-2:mi+len(m2g)+3]) else "UNKNOWN",
                        "selected":False,"canonical":False,"candidate_only":True})
                if truncated: break
            if truncated: break
        # Apply Figure 3-22a/b source-defined internal turning-point logic to
        # every M1 x M0-group x M2-group alternative. The extension groups may
        # contain one or more SDE windows; only M0/M2 retain the explicit odd
        # cardinality constraint from the source. No path is selected.
        window_index_by_id = {x["wave_id"]: i for i, x in enumerate(windows)}
        for candidate in m1_candidates:
            m1_idx = window_index_by_id.get(candidate["m1_wave_id"])
            m0_len = len(candidate["m0_group_wave_ids"])
            m2_len = len(candidate["m2_group_wave_ids"])
            if m1_idx is None:
                candidate["internal_turning_point_audit"] = {
                    "status": "UNKNOWN", "reason": "M1_ANCHOR_NOT_IN_VALIDATED_WINDOW_LEDGER",
                    "candidate_only": True, "selected": False, "canonical": False}
            else:
                candidate["internal_turning_point_audit"] = enumerate_sde_internal_turning_point_paths(
                    windows, parsed, ambiguous_rows, m1_idx, m0_len, m2_len,
                    max_group_members=max_group_members,
                    max_paths_per_side=max_candidates_per_level)
            candidate["internal_turning_point_audit"]["m1_candidate_id"] = candidate["candidate_id"]
        internal_status_counts = {state: sum(
            1 for c in m1_candidates
            if c.get("internal_turning_point_audit", {}).get("status") == state
        ) for state in ("PASS", "FAIL", "UNKNOWN")}
        internal_path_counts = {
            "left": sum(len(c.get("internal_turning_point_audit", {}).get("left_paths", [])) for c in m1_candidates),
            "right": sum(len(c.get("internal_turning_point_audit", {}).get("right_paths", [])) for c in m1_candidates),
            "left_passing": sum(c.get("internal_turning_point_audit", {}).get("left_passing_path_count", 0) for c in m1_candidates),
            "right_passing": sum(c.get("internal_turning_point_audit", {}).get("right_passing_path_count", 0) for c in m1_candidates),
        }
        partition_adjudication = summarize_sde_observation_partition_candidates(
            m1_candidates,
            enumeration_complete=not truncated,
            group_domain_complete=not group_domain_bounded,
        )
        level_status="UNKNOWN" if truncated or group_domain_bounded or any(x["status"]!="PASS" for x in windows) else "PASS"
        level_results[str(level)]={"status":level_status,"validated_pivot_count":len(pivot_rows),
            "monowave_window_count":len(windows),"monowave_windows":windows,
            "ambiguous_bars":ambiguous_rows,"candidate_m1_window_count":len(m1_candidates),
            "candidate_m1_windows":m1_candidates,"candidate_enumeration_truncated":truncated,
            "candidate_enumeration_complete":not truncated and not group_domain_bounded,
            "candidate_domain_status":"CALLER_BOUNDED_NOT_SOURCE_EXHAUSTIVE" if group_domain_bounded else "ALL_AVAILABLE_SOURCE_CARDINALITIES_ENUMERATED",
            "max_group_members_limit":max_group_members,
            "internal_turning_point_path_status_counts":internal_status_counts,
            "internal_turning_point_path_counts":internal_path_counts,
            "partition_adjudication": partition_adjudication,
            "candidate_policy":"ALL_M1_ANCHORS_X_ALL_AVAILABLE_ODD_M0_SUFFIXES_X_ALL_AVAILABLE_ODD_M2_PREFIXES; TWO_EXTENSION_WAVES_RESERVED_ON_EACH_SIDE; NO_DEFAULT_MEMBER_CAP",
            "sde_level_role":payload.get("role"),"sde_confirmation_state":payload.get("confirmation_state")}
    statuses=[x.get("status") for x in level_results.values()]
    overall="UNKNOWN" if not statuses or any(x!="PASS" for x in statuses) else "PASS"
    return {**base,"status":overall,"levels":level_results,
        "level_count":len(level_results),"candidate_window_count":sum(x.get("candidate_m1_window_count",0) for x in level_results.values()),
        "sde_ledger_sha256": expected_ledger_hash,
        "policy":{"sde_ledger_sha256_verified":True,"sde_pivot_detector_reused":True,"second_pivot_detector_created":False,
                  "all_degree_levels_preserved":True,"ambiguous_intrabar_order_preserved":True,
                  "m0_m2_odd_group_partitions_enumerated":True,"default_group_member_cap":None,"m1_role_not_selected":True,
                  "canonical_structure_not_selected":True,
                  "figure_3_22_internal_turning_point_paths_enumerated":True,
                  "extension_group_lengths_not_parity_filtered":True,
                  "failed_and_unknown_internal_paths_preserved":True,
                  "partition_adjudication_is_candidate_only":True,
                  "unique_source_consistent_partition_never_promoted_to_canonical":True}}
