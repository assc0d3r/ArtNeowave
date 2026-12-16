"""Source-defined Chapter 3 quantitative conventions and chronology helpers.

The helper functions deliberately separate exact Rule Identifier bands from the
later paragraph-level approximation language. They emit evidence only; they do
not select a structure, compact waves, or certify a pattern.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import math
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-SOURCE-QUANTITATIVE-CONVENTIONS-1.1-FOUR-PERCENT-AND-TIME-RELATIONS"
FIBONACCI_RELATIVE_LEEWAY = 0.04
ALMOST_CLOSE_RELATIVE_LEEWAY = 0.10
SOURCE_LOCATORS = {
    "chart_preparation": {"physical_pdf_pages": [64, 65], "chapter_pages": ["3-3", "3-4"], "footer_counters": [52, 53]},
    "tolerance_and_timing": {"physical_pdf_pages": [113, 114], "chapter_pages": ["3-52", "3-53"], "footer_counters": [101, 102]},
    "chronology_and_relative_perspective": {"physical_pdf_pages": [83, 85], "chapter_pages": ["3-22", "3-24"], "footer_counters": [71, 73]},
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _truth(status: str, rule: str, **extra: Any) -> dict[str, Any]:
    return {"status": status, "rule": rule, "source_pdf_sha256": SOURCE_PDF_SHA256,
            "authority": "CHAPTER3_SOURCE_EVIDENCE_NONCERTIFYING", "selection_authority": "NONE",
            "structural_mutation_allowed": False, **extra}


def source_related_by_61_8_percent(left: Any, right: Any) -> dict[str, Any]:
    """Evaluate the book's approximate 61.8% relation (58–66% of larger)."""
    a, b = _number(left), _number(right)
    if a is None or b is None or a <= 0 or b <= 0:
        return _truth("UNKNOWN", "RELATED_BY_61_8_PERCENT", measured_values=[a, b],
                      note="Both positive price/time magnitudes are required.")
    smaller, larger = sorted((a, b))
    ratio = smaller / larger
    return _truth("PASS" if 0.58 <= ratio <= 0.66 else "FAIL",
                  "RELATED_BY_61_8_PERCENT", smaller=smaller, larger=larger,
                  ratio=ratio, accepted_interval=[0.58, 0.66],
                  note="Source approximation tolerance is applied only when the prose calls for a 61.8%-related relationship; never to exact Rule Identifier bands.")


def source_close_to_ratio(value: Any, target: Any) -> dict[str, Any]:
    """Evaluate source phrase 'almost'/'close to' as within 10% of target."""
    v, t = _number(value), _number(target)
    if v is None or t is None or t <= 0:
        return _truth("UNKNOWN", "ALMOST_OR_CLOSE_TO_RATIO", value=v, target=t)
    low, high = t * 0.90, t * 1.10
    return _truth("PASS" if low <= v <= high else "FAIL",
                  "ALMOST_OR_CLOSE_TO_RATIO", value=v, target=t,
                  accepted_interval=[low, high], relative_tolerance=0.10,
                  note="Inclusive 10% band around the named target. This helper must not be used for R1–R7 identifier classification.")



def source_ratio_with_four_percent_leeway(value: Any, target: Any) -> dict[str, Any]:
    """Evaluate a source-described approximate Fibonacci ratio with 4% relative leeway.

    This is a relative tolerance around the named target (target * 0.96..1.04),
    not a widening of any exact Rule Identifier boundary. Callers must invoke it
    only for a source instruction that actually uses approximate/related language.
    """
    measured, expected = _number(value), _number(target)
    if measured is None or expected is None or expected <= 0:
        return _truth("UNKNOWN", "FIBONACCI_RATIO_WITH_4_PERCENT_LEEWAY",
                      value=measured, target=expected, leeway_fraction=FIBONACCI_RELATIVE_LEEWAY)
    low = expected * (1.0 - FIBONACCI_RELATIVE_LEEWAY)
    high = expected * (1.0 + FIBONACCI_RELATIVE_LEEWAY)
    return _truth("PASS" if low <= measured <= high else "FAIL",
                  "FIBONACCI_RATIO_WITH_4_PERCENT_LEEWAY", value=measured, target=expected,
                  accepted_interval=[low, high], leeway_fraction=FIBONACCI_RELATIVE_LEEWAY,
                  tolerance_semantics="RELATIVE_TO_NAMED_TARGET",
                  note="Only for source clauses explicitly permitting approximate Fibonacci relationships; exact Rule Identifier and Pre-Constructive threshold comparisons remain exact.")


def source_duration_relation(retracement_duration: Any, formation_duration: Any,
                              relation: str = "SAME_OR_FASTER") -> dict[str, Any]:
    """Measure source time relations without converting equality into strict speed.

    SAME_OR_FASTER is inclusive (retracement <= formation); FASTER is strict
    (retracement < formation). Missing/invalid evidence is UNKNOWN.
    """
    retrace, formed = _number(retracement_duration), _number(formation_duration)
    mode = str(relation or "").strip().upper()
    if mode not in {"SAME_OR_FASTER", "FASTER", "SAME"}:
        return _truth("UNKNOWN", "SOURCE_DURATION_RELATION",
                      retracement_duration=retrace, formation_duration=formed,
                      relation=mode or None, reason="UNSUPPORTED_RELATION")
    if retrace is None or formed is None or retrace < 0 or formed < 0:
        return _truth("UNKNOWN", "SOURCE_DURATION_RELATION",
                      retracement_duration=retrace, formation_duration=formed, relation=mode)
    passed = {
        "SAME_OR_FASTER": retrace <= formed,
        "FASTER": retrace < formed,
        "SAME": retrace == formed,
    }[mode]
    return _truth("PASS" if passed else "FAIL", "SOURCE_DURATION_RELATION",
                  retracement_duration=retrace, formation_duration=formed, relation=mode,
                  comparison={"SAME_OR_FASTER": "<=" , "FASTER": "<", "SAME": "=="}[mode],
                  note="No percentage or bar-count tolerance is introduced; plus-one-unit conditions use source_time_with_plus_one_unit separately.")

def source_time_with_plus_one_unit(base_duration: Any, retracement_duration: Any,
                                   standard_time_unit: Any) -> dict[str, Any]:
    """Evaluate retracement within base duration plus one standard time unit."""
    base, retrace, unit = (_number(base_duration), _number(retracement_duration), _number(standard_time_unit))
    if any(v is None for v in (base, retrace, unit)) or base < 0 or retrace < 0 or unit <= 0:
        return _truth("UNKNOWN", "PLUS_ONE_STANDARD_TIME_UNIT", base_duration=base,
                      retracement_duration=retrace, standard_time_unit=unit)
    limit = base + unit
    return _truth("PASS" if retrace <= limit else "FAIL", "PLUS_ONE_STANDARD_TIME_UNIT",
                  base_duration=base, retracement_duration=retrace,
                  standard_time_unit=unit, maximum_allowed_duration=limit,
                  note="The source describes an exact time comparison after adding one standard unit; no percentage leeway is applied.")


def audit_chart_preparation(evidence: Mapping[str, Any] | None) -> dict[str, Any]:
    """Measure source chart-preparation inputs and report advisory checks.

    The source's 'approximately' descriptions are reported as measurements, not
    arbitrary numeric acceptance bands. Cash-data provenance and time ordering
    are hard prerequisites; point-count and layout recommendations are advisory.
    """
    e = dict(evidence or {})
    monthly = e.get("monthly_high_low_points")
    daily = e.get("daily_cash_points")
    detail = e.get("detail_cash_points")
    out = []
    out.append(_truth("PASS" if isinstance(monthly, Sequence) and not isinstance(monthly, (str, bytes)) and len(monthly) > 0 else "UNKNOWN",
                      "MONTHLY_HIGH_LOW_HISTORY", observed_monthly_points=len(monthly) if isinstance(monthly, Sequence) and not isinstance(monthly, (str, bytes)) else None,
                      required_description="About one year of monthly high/low points in occurrence order; source does not state an exact month-count tolerance."))
    out.append(_truth("PASS" if e.get("monthly_price_center_wave_id") and e.get("selected_date_near_price_center") else "UNKNOWN",
                      "CENTERED_STARTING_POINT", monthly_price_center_wave_id=e.get("monthly_price_center_wave_id"),
                      selected_date_near_price_center=e.get("selected_date_near_price_center"),
                      required_description="Select the monthly monowave nearest the full-range price center, then a date near that wave's price center."))
    out.append(_truth("PASS" if e.get("daily_data_type") == "CASH" and isinstance(daily, Sequence) and not isinstance(daily, (str, bytes)) else "UNKNOWN",
                      "INITIAL_DAILY_CASH_CHART", daily_data_type=e.get("daily_data_type"),
                      daily_cash_point_count=len(daily) if isinstance(daily, Sequence) and not isinstance(daily, (str, bytes)) else None,
                      source_reference_point_count=60, recommended_horizontal_inches=8,
                      note="Approximately 60 cash points over about 8 inches is recorded as a recommendation, not an invented hard range."))
    out.append(_truth("PASS" if e.get("detail_anchor_ref") and isinstance(detail, Sequence) and not isinstance(detail, (str, bytes)) else "UNKNOWN",
                      "DOUBLED_DETAIL_CHART", detail_anchor_ref=e.get("detail_anchor_ref"),
                      detail_cash_point_count=len(detail) if isinstance(detail, Sequence) and not isinstance(detail, (str, bytes)) else None,
                      source_reference_point_count=30, source_reference_time_fraction=0.5,
                      note="Second chart begins at the earliest important high/low; same 8-inch horizontal extent covers half the time / about 30 data points."))
    # The book gives approximate display counts and an approximately 8-inch
    # horizontal extent. Report measured differences, but do not invent tolerance
    # bands for the words "about" or "approximately".
    initial_width = _number(e.get("initial_daily_horizontal_inches"))
    detail_width = _number(e.get("detail_daily_horizontal_inches"))
    initial_span = _number(e.get("initial_daily_time_span_units"))
    detail_span = _number(e.get("detail_daily_time_span_units"))
    layout_measurements = {
        "initial_daily_chart": {
            "observed_cash_points": len(daily) if isinstance(daily, Sequence) and not isinstance(daily, (str, bytes)) else None,
            "source_reference_cash_points": 60,
            "observed_horizontal_inches": initial_width,
            "source_reference_horizontal_inches": 8.0,
            "point_count_delta_from_reference": (len(daily) - 60) if isinstance(daily, Sequence) and not isinstance(daily, (str, bytes)) else None,
            "width_delta_from_reference_inches": (initial_width - 8.0) if initial_width is not None else None,
            "acceptance_tolerance": None,
        },
        "detail_daily_chart": {
            "observed_cash_points": len(detail) if isinstance(detail, Sequence) and not isinstance(detail, (str, bytes)) else None,
            "source_reference_cash_points": 30,
            "observed_horizontal_inches": detail_width,
            "source_reference_horizontal_inches": 8.0,
            "point_count_delta_from_reference": (len(detail) - 30) if isinstance(detail, Sequence) and not isinstance(detail, (str, bytes)) else None,
            "width_delta_from_reference_inches": (detail_width - 8.0) if detail_width is not None else None,
            "observed_detail_to_initial_time_span_fraction": (detail_span / initial_span) if detail_span is not None and initial_span is not None and initial_span > 0 else None,
            "source_reference_time_span_fraction": 0.5,
            "acceptance_tolerance": None,
        },
        "interpretation": "MEASUREMENT_ONLY_NO_SYNTHETIC_APPROXIMATION_TOLERANCE",
    }
    return {"engine_version": ENGINE_VERSION, "source_pdf_sha256": SOURCE_PDF_SHA256,
            "source_locator": SOURCE_LOCATORS["chart_preparation"], "checks": out,
            "layout_measurements": layout_measurements,
            "status": "PASS" if all(x["status"] == "PASS" for x in out) else "PARTIAL_OR_UNKNOWN",
            "authority": "CHAPTER3_SOURCE_EVIDENCE_NONCERTIFYING", "certifying": False,
            "structural_mutation_allowed": False}


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def audit_chronology_relative_perspective(waves: Sequence[Mapping[str, Any]], *,
                                          current_m1_index: int | None = None,
                                          market_trend_direction: str | None = None) -> dict[str, Any]:
    """Assign source chronological numbers and relative m-index perspectives.

    No Progress label is inferred. Only caller-verified Progress labels are
    carried; all other waves retain Chrono-N. A neutral interval is numbered
    before any Aspect-2 interpretation, as Figure 3-18 illustrates.
    """
    rows = [dict(w) for w in (waves or [])]
    if not rows:
        return {"engine_version": ENGINE_VERSION, "status": "UNKNOWN_NO_WAVES", "waves": [],
                "authority": "CHAPTER3_SOURCE_EVIDENCE_NONCERTIFYING", "selection_authority": "NONE"}
    times = []
    for w in rows:
        start = _parse_time(w.get("start_time", w.get("start_timestamp")))
        end = _parse_time(w.get("end_time", w.get("end_timestamp")))
        times.append((start, end))
    known_pairs = [(s, e) for s, e in times if s is not None and e is not None]
    ordered = len(known_pairs) == len(rows) and all(s < e for s, e in known_pairs) and all(known_pairs[i][1] <= known_pairs[i+1][0] for i in range(len(known_pairs)-1))
    if current_m1_index is not None and not (0 <= current_m1_index < len(rows)):
        return {"engine_version": ENGINE_VERSION, "status": "FAIL_INVALID_M1_INDEX", "waves": [],
                "authority": "CHAPTER3_SOURCE_EVIDENCE_NONCERTIFYING", "selection_authority": "NONE"}
    result = []
    valid_trend = market_trend_direction in ("UP", "DOWN")
    for i, w in enumerate(rows):
        progress = w.get("verified_progress_label")
        label = progress if progress and w.get("progress_label_verified") is True else f"Chrono-{i+1}"
        rel = None
        if current_m1_index is not None:
            rel_index = i - current_m1_index
            rel = "m1" if rel_index == 0 else f"m{rel_index + 1}"
        direction = w.get("direction")
        structure = None
        if valid_trend and direction in ("UP", "DOWN"):
            structure = ":5" if direction == market_trend_direction else ":3"
        result.append({"source_order_index": i, "chronological_label": label,
                       "relative_perspective_label": rel, "direction": direction,
                       "directional_structure_candidate": structure,
                       "structure_status": "CANDIDATE_ONLY" if structure else "UNKNOWN_TREND_OR_DIRECTION",
                       "neutral_period": bool(w.get("neutral_period", False)),
                       "numbered_before_neutrality_decision": bool(w.get("neutral_period", False)),
                       "verified_progress_label_used": bool(progress and w.get("progress_label_verified") is True)})
    return {"engine_version": ENGINE_VERSION, "source_pdf_sha256": SOURCE_PDF_SHA256,
            "source_locator": SOURCE_LOCATORS["chronology_and_relative_perspective"],
            "status": "PASS" if ordered else "UNKNOWN_OR_INVALID_CHRONOLOGY",
            "chronological_order_valid": ordered, "current_m1_index": current_m1_index,
            "market_trend_direction": market_trend_direction, "waves": result,
            "relative_perspective_contract": "PREVIOUS_WAVE_M0; CHOSEN_CURRENT_WAVE_M1; FOLLOWING_WAVES_M2_ONWARD",
            "authority": "CHAPTER3_SOURCE_EVIDENCE_NONCERTIFYING", "selection_authority": "NONE",
            "structural_mutation_allowed": False, "certifying": False}
