"""Chapter 5 conditional impulse rules: alternation, equality and overlap.

Source-grounded, non-certifying evidence screens. These rules are only reached
when the Chapter 5 essential impulse checks and extension gate have passed.
No Progress Labels, canonical pattern, compaction or structure are mutated.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH5-CONDITIONAL-IMPULSE-1.0-ALTERNATION-EQUALITY-OVERLAP"
AUTHORITY = "NONCERTIFYING_CH5_CONDITIONAL_IMPULSE_EVIDENCE"
SOURCE_LOCATORS = {
    "alternation": {"physical_pdf_pages": [193, 197], "printed_footer_pages": [181, 185], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5048, 5164]},
    "equality": {"physical_pdf_pages": [198, 198], "printed_footer_pages": [186, 186], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5171, 5188]},
    "overlap": {"physical_pdf_pages": [199, 200], "printed_footer_pages": [187, 188], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5189, 5211]},
    "source_pdf_sha256": SOURCE_PDF_SHA256,
}


def _num(obj: Mapping[str, Any], *keys: str) -> float | None:
    for key in keys:
        try:
            value = obj.get(key)
            if value is not None and value != "":
                x = float(value)
                if x == x and abs(x) != float("inf"):
                    return x
        except (TypeError, ValueError):
            pass
    return None


def _point(row: Mapping[str, Any], side: str) -> tuple[float | None, Any]:
    point = row.get(side) if isinstance(row.get(side), Mapping) else {}
    price = _num(point, "price", "value")
    stamp = point.get("timestamp", point.get("time")) if point else None
    if price is None:
        price = _num(row, f"{side}_price", f"{side}_value")
    if stamp is None:
        stamp = row.get(f"{side}_timestamp", row.get(f"{side}_time"))
    return price, stamp


def _magnitude(row: Mapping[str, Any]) -> float | None:
    value = _num(row, "abs_change", "price_magnitude")
    if value is not None:
        return abs(value)
    a, _ = _point(row, "start")
    b, _ = _point(row, "end")
    return abs(b-a) if a is not None and b is not None else None


def _timestamp_seconds(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _duration(row: Mapping[str, Any]) -> float | None:
    direct = _num(row, "duration_seconds", "elapsed_seconds")
    if direct is not None and direct > 0:
        return direct
    if str(row.get("duration_unit", "")).lower() == "seconds":
        direct = _num(row, "duration")
        if direct is not None and direct > 0:
            return direct
    _, start = _point(row, "start")
    _, end = _point(row, "end")
    a, b = _timestamp_seconds(start), _timestamp_seconds(end)
    return b-a if a is not None and b is not None and b > a else None


def _first_text(row: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return str(value).strip().upper()
    return None


def _subdivision_count(row: Mapping[str, Any]) -> int | None:
    value = _num(row, "subdivision_count", "subwave_count", "internal_wave_count", "subdivisions")
    if value is not None and value >= 0 and int(value) == value:
        return int(value)
    children = row.get("subwaves")
    if isinstance(children, list):
        return len(children)
    return None


def _ratio_pair(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or max(a, b) <= 0:
        return None
    return min(a, b) / max(a, b)


def _alternation(rows: list[Mapping[str, Any]], degree_status: str) -> dict[str, Any]:
    w2, w4 = rows[1], rows[3]
    m2, m4 = _magnitude(w2), _magnitude(w4)
    t2, t4 = _duration(w2), _duration(w4)
    m1, m3 = _magnitude(rows[0]), _magnitude(rows[2])
    s2 = m2/m1 if m2 is not None and m1 not in (None, 0) else None
    s4 = m4/m3 if m4 is not None and m3 not in (None, 0) else None
    n2, n4 = _subdivision_count(w2), _subdivision_count(w4)
    c2 = _first_text(w2, "construction_type", "pattern_type", "construction", "pattern_name")
    c4 = _first_text(w4, "construction_type", "pattern_type", "construction", "pattern_name")
    metrics = {
        "price": {"wave2": m2, "wave4": m4, "smaller_over_larger": _ratio_pair(m2, m4), "different_exactly": (m2 != m4) if None not in (m2, m4) else None},
        "time": {"wave2_seconds": t2, "wave4_seconds": t4, "smaller_over_larger": _ratio_pair(t2, t4), "different_exactly": (t2 != t4) if None not in (t2, t4) else None},
        "severity": {"wave2_retracement_of_wave1": s2, "wave4_retracement_of_wave3": s4, "different_exactly": (s2 != s4) if None not in (s2, s4) else None},
        "intricacy": {"wave2_subdivisions": n2, "wave4_subdivisions": n4, "different_exactly": (n2 != n4) if None not in (n2, n4) else None},
        "construction": {"wave2": c2, "wave4": c4, "different_exactly": (c2 != c4) if c2 is not None and c4 is not None else None},
    }
    observed = [key for key, item in metrics.items() if item["different_exactly"] is True]
    missing = [key for key, item in metrics.items() if item["different_exactly"] is None]
    if degree_status == "DIRECT_COMBINATION_NOT_SUPPORTED_COMPACTION_REQUIRED":
        status = "HELD_DEGREE_SCREEN_DOES_NOT_SUPPORT_DIRECT_COMPARISON"
    elif degree_status != "POSSIBLE_SAME_DEGREE_NOT_PROVEN":
        status = "UNKNOWN_DEGREE_SCREEN_INCOMPLETE"
    elif observed:
        status = "ALTERNATION_DIFFERENCE_OBSERVED_CANDIDATE_EVIDENCE"
    elif missing:
        status = "ALTERNATION_UNTESTABLE_MISSING_DIMENSIONS"
    else:
        status = "ALTERNATION_NOT_OBSERVED_CANDIDATE_WARNING"
    return {
        "status": status, "compared_waves": [2, 4], "dimensions": metrics,
        "dimensions_with_observed_exact_difference": observed,
        "dimensions_missing_comparable_evidence": missing,
        "same_degree_status": degree_status,
        "numeric_difference_policy": "EXACT_MEASURED_DIFFERENCE_ONLY; SOURCE DEFINES NO NUMERIC TOLERANCE; DO NOT TREAT TINY DIFFERENCE AS MATERIAL WITHOUT CHART REVIEW",
        "source_requirement": "AT_LEAST_ONE_OF_PRICE_TIME_SEVERITY_INTRICACY_CONSTRUCTION; TIME_IMPORTANCE_INCREASES_WITH_FORMATION_SCALE",
        "interpretation_limit": "PATTERN TYPE LABEL ALONE DOES NOT MEASURE RELATIVE SIMPLICITY OR COMPLEXITY; COMPOUND PATTERN COMPARISON REMAINS CH8/ANALYST REVIEW",
    }


def _equality(rows: list[Mapping[str, Any]], extension: Mapping[str, Any], series_name: str) -> dict[str, Any]:
    if extension.get("status") != "EXTENSION_CANDIDATE_PASSED":
        return {"status": "NOT_RUN_EXTENSION_GATE_NOT_PASSED_OR_UNTESTABLE", "extension": deepcopy(dict(extension)), "source_tolerance": "NONE_SPECIFIED"}
    extended = extension.get("candidate_wave")
    if extended not in (1, 3, 5):
        return {"status": "UNKNOWN_EXTENSION_NOT_IDENTIFIED_IN_WAVES_1_3_5", "extended_wave": extended}
    compared = [x for x in (1, 3, 5) if x != extended]
    left, right = rows[compared[0]-1], rows[compared[1]-1]
    p1, p2 = _magnitude(left), _magnitude(right)
    t1, t2 = _duration(left), _duration(right)
    pr, tr = _ratio_pair(p1, p2), _ratio_pair(t1, t2)
    def metric(a: float | None, b: float | None, ratio: float | None) -> dict[str, Any]:
        return {"wave_a": a, "wave_b": b, "smaller_over_larger": ratio,
                "distance_to_equality_1_0": abs(ratio-1.0) if ratio is not None else None,
                "distance_to_fibonacci_0_618": abs(ratio-0.618) if ratio is not None else None,
                "exact_1_0_or_0_618_match": bool(ratio is not None and (abs(ratio-1.0) <= 1e-9 or abs(ratio-0.618) <= 1e-9)) if ratio is not None else None}
    if series_name == "TERMINAL":
        relevance = "LOWEST_SOURCE_STATED_USEFULNESS_TERMINAL_IMPULSE"
    elif extended == 1:
        relevance = "LOWER_SOURCE_STATED_USEFULNESS_FIRST_WAVE_EXTENSION"
    elif extended == 3:
        relevance = "HIGHEST_SOURCE_STATED_USEFULNESS_THIRD_WAVE_EXTENSION"
    else:
        relevance = "APPLICABLE_FIFTH_WAVE_EXTENSION"
    return {
        "status": "EQUALITY_RELATIONSHIP_METRICS_EMITTED" if pr is not None or tr is not None else "EQUALITY_UNTESTABLE_MISSING_PRICE_AND_TIME",
        "extended_wave": extended, "unextended_waves_compared": compared,
        "price_relationship": metric(p1, p2, pr), "time_relationship": metric(t1, t2, tr),
        "source_priority": "PRICE_MORE_IMPORTANT_THAN_TIME",
        "source_guideline": "UNEXTENDED_WAVES_TEND_TOWARD_EQUALITY_OR_A_FIBONACCI_RATIO_USUALLY_61_8_PERCENT_IN_PRICE_AND_OR_TIME",
        "relative_usefulness": relevance,
        "source_tolerance": "NO_NUMERIC_TOLERANCE_FOR_APPROXIMATE_EQUALITY_SPECIFIED; RATIOS_AND_DISTANCE_TO_1_0_OR_0_618_ARE_REPORTED_WITHOUT_PASS_FAIL",
    }


def _range(row: Mapping[str, Any]) -> tuple[float | None, float | None, str]:
    # Prefer a complete explicit envelope over endpoints. OHLC arrays are accepted
    # only when every bar supplies both high and low.
    for key in ("price_range", "range"):
        obj = row.get(key)
        if isinstance(obj, Mapping):
            lo = _num(obj, "low", "min", "price_low")
            hi = _num(obj, "high", "max", "price_high")
            if lo is not None and hi is not None and hi >= lo:
                return lo, hi, "EXPLICIT_RANGE_OBJECT"
    lo = _num(row, "price_low", "range_low", "low", "min_price")
    hi = _num(row, "price_high", "range_high", "high", "max_price")
    if lo is not None and hi is not None and hi >= lo:
        return lo, hi, "EXPLICIT_FULL_PRICE_RANGE"
    bars = row.get("ohlc", row.get("bars"))
    if isinstance(bars, list) and bars:
        lows, highs = [], []
        for bar in bars:
            if not isinstance(bar, Mapping):
                return None, None, "INCOMPLETE_OHLC_RANGE"
            low, high = _num(bar, "low", "l"), _num(bar, "high", "h")
            if low is None or high is None or high < low:
                return None, None, "INCOMPLETE_OHLC_RANGE"
            lows.append(low); highs.append(high)
        return min(lows), max(highs), "OHLC_FULL_PRICE_RANGE"
    children = row.get("subwaves")
    if isinstance(children, list) and children:
        ranges = [_range(child) for child in children if isinstance(child, Mapping)]
        if len(ranges) == len(children) and all(x[0] is not None and x[1] is not None and x[2] != "ENDPOINT_ONLY_PROXY" for x in ranges):
            return min(x[0] for x in ranges), max(x[1] for x in ranges), "AGGREGATED_SUBWAVE_FULL_PRICE_RANGE"
    a, _ = _point(row, "start"); b, _ = _point(row, "end")
    if a is not None and b is not None:
        return min(a, b), max(a, b), "ENDPOINT_ONLY_PROXY"
    return None, None, "MISSING_FULL_PRICE_RANGE"


def _overlap(rows: list[Mapping[str, Any]], series_name: str) -> dict[str, Any]:
    lo2, hi2, src2 = _range(rows[1])
    lo4, hi4, src4 = _range(rows[3])
    endpoint_proxy = src2 == "ENDPOINT_ONLY_PROXY" or src4 == "ENDPOINT_ONLY_PROXY"
    if None in (lo2, hi2, lo4, hi4):
        return {"status": "OVERLAP_UNTESTABLE_MISSING_WAVE2_OR_WAVE4_PRICE_RANGE", "wave2_range": [lo2, hi2], "wave4_range": [lo4, hi4], "range_sources": [src2, src4]}
    intersection_low = max(lo2, lo4)
    intersection_high = min(hi2, hi4)
    overlap_width = max(0.0, intersection_high-intersection_low)
    wave2_width = hi2-lo2
    intersects_closed = intersection_low <= intersection_high
    if endpoint_proxy:
        status = "OVERLAP_UNKNOWN_ENDPOINT_PROXY_CANNOT_PROVE_ANY_PART_OF_PRICE_ACTION_ZONE"
    elif series_name == "IMPULSION":
        status = "FALSE_TRENDING_WAVE4_OVERLAPS_WAVE2_ZONE" if intersects_closed else "TRUE_TRENDING_WAVE2_WAVE4_ZONES_SEPARATE"
    elif series_name == "TERMINAL":
        partial = overlap_width > 0 and wave2_width > 0 and overlap_width < wave2_width
        status = "TRUE_TERMINAL_PARTIAL_WAVE2_ZONE_VIOLATION" if partial else "FALSE_TERMINAL_REQUIRED_PARTIAL_OVERLAP_NOT_OBSERVED"
    else:
        status = "NOT_APPLICABLE_UNSUPPORTED_IMPULSE_CLASS"
    return {
        "status": status, "wave2_range": [lo2, hi2], "wave4_range": [lo4, hi4],
        "range_sources": [src2, src4], "intersection_range": [intersection_low, intersection_high] if intersects_closed else None,
        "overlap_width": overlap_width, "wave2_range_width": wave2_width,
        "wave2_zone_fraction_violated": overlap_width/wave2_width if wave2_width > 0 else None,
        "rule_scope": "WAVE2_VS_WAVE4_PRICE_ACTION_ZONES_NOT_WAVE4_VS_WAVE1",
        "interpretation_limit": "FULL_PRICE_ACTION_ZONE_REQUIRED; ENDPOINT_PROXY_IS_DIAGNOSTIC_ONLY_AND_NEVER_CERTIFIES_OVERLAP",
    }


def build_ch5_conditional_impulse_audit(waves: Sequence[Mapping[str, Any]], ch4_handoff: Mapping[str, Any], ch5_handoff: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(waves, Sequence) or isinstance(waves, (str, bytes)) or not isinstance(ch4_handoff, Mapping) or not isinstance(ch5_handoff, Mapping):
        return {"status": "INVALID_INPUT", "candidates": [], "authority": AUTHORITY, "canonical_selection": "NONE", "structural_mutation_allowed": False}
    ch4_by_id = {x.get("candidate_id"): x for x in ch4_handoff.get("candidates", []) if isinstance(x, Mapping)}
    out = []
    trace = []
    for base in ch5_handoff.get("candidates", []):
        if not isinstance(base, Mapping):
            continue
        name = base.get("structure_series_name")
        if name not in {"IMPULSION", "TERMINAL"}:
            continue
        candidate = ch4_by_id.get(base.get("candidate_id"), base.get("source_ch4_candidate", {}))
        start, end = candidate.get("start_index"), candidate.get("end_index")
        if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end >= len(waves) or end-start+1 != 5:
            trace.append({"candidate_id": base.get("candidate_id"), "status": "INVALID_FIVE_WAVE_WINDOW"})
            continue
        rows = list(waves[start:end+1])
        construction = base.get("construction_audit", {})
        essential_status = construction.get("status")
        extension = construction.get("extension", {})
        if essential_status != "ESSENTIAL_IMPULSE_RULES_PASSED_CANDIDATE_ONLY":
            audit = {"status": "CONDITIONAL_RULES_NOT_RUN_ESSENTIAL_GATE_NOT_PASSED_OR_UNTESTABLE"}
        elif extension.get("status") != "EXTENSION_CANDIDATE_PASSED":
            audit = {"status": "CONDITIONAL_RULES_NOT_RUN_EXTENSION_GATE_NOT_PASSED_OR_UNTESTABLE",
                     "extension": deepcopy(dict(extension))}
        else:
            degree_status = candidate.get("degree_screen_status", "UNKNOWN")
            audit = {
                "status": "CONDITIONAL_IMPULSE_EVIDENCE_EMITTED",
                "alternation": _alternation(rows, degree_status),
                "equality": _equality(rows, extension, name),
                "overlap": _overlap(rows, name),
                "progress_labels": "NOT_ASSIGNED; THIS MODULE DOES NOT AUTHORIZE PROGRESS LABEL MUTATION",
            }
        out.append({"candidate_id": base.get("candidate_id"), "structure_series_name": name,
                    "source_ch4_candidate": deepcopy(dict(candidate)), "conditional_audit": audit,
                    "authority": AUTHORITY, "candidate_labels_preserved": True})
    return {
        "status": "CONDITIONAL_AUDITS_EMITTED" if out else "NO_ELIGIBLE_IMPULSE_CANDIDATES",
        "engine_version": ENGINE_VERSION, "source_locators": deepcopy(SOURCE_LOCATORS),
        "source_pdf_sha256": SOURCE_PDF_SHA256, "authority": AUTHORITY,
        "candidate_count": len(out), "candidates": out, "trace": trace,
        "unimplemented_scope": ["ALTERNATION_RELATIVE_COMPLEXITY_AND_FULL_INTRICACY_SEMANTICS", "EQUALITY_APPROXIMATION_TOLERANCE_NOT_SOURCE_SPECIFIED", "INTRAWAVE_RANGE_RECONSTRUCTION_WHEN_NO_COMPLETE_OHLC_OR_SUBWAVES", "RARE_EXTENSION_EXCEPTIONS", "CHAPTER6_POST_CONSTRUCTIVE_CONFIRMATION", "CHAPTER7_COMPLEXITY_AND_CHAPTER8_MISSING_X_WAVE_ADJUDICATION"],
        "canonical_selection": "NONE", "structural_mutation_allowed": False,
        "compaction_allowed": False, "progress_label_mutation_allowed": False,
        "certification_authority": "NONE",
    }
