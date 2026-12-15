#!/usr/bin/env python3
"""NEOWAVE Chapter 5 source-bounded completion layer.

This module is an additive, read-only audit. It closes several implementation
holds left by the legacy Chapter 5 Central Considerations engine without
inventing quantitative tolerances for qualitative source language.

It does not choose a canonical count, mutate wave labels, compact structures,
assign Progress Labels, certify a pattern, or permit final Level Lock.

Source: Glenn Neely & Eric Hall, Mastering Elliott Wave (1990), Chapter 5,
printed pages 5-1..5-67, source PDF SHA-256 recorded below.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

ENGINE_VERSION = "CH5-REMAINING-HOLDS-1.0"
SOURCE = {
    "title": "Mastering Elliott Wave",
    "authors": "Glenn Neely; Eric Hall",
    "year": 1990,
    "source_pdf_sha256": "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585",
    "public_source_url": "https://djvu.online/file/XJkXvTT1bIJyE",
    "chapter": "5",
    "printed_pages": "5-1..5-67",
    "physical_pdf_pages": "184..250",
    "page_mapping_note": "Printed chapter labels and physical PDF pages are distinct source coordinates.",
    "authority_boundary": "CHAPTER_5_SOURCE_EVIDENCE_ONLY; CHAPTER_6+ CONFIRMATION REMAINS DOWNSTREAM",
}

# The patterns here are source Structure-Series requirements. They are not
# inferred from a display name or from the number of visible pivots.
STRUCTURE_SERIES = {
    "IMPULSE": ("5", "3", "5", "3", "5"),
    "IMPULSION": ("5", "3", "5", "3", "5"),
    "TRENDING_IMPULSE": ("5", "3", "5", "3", "5"),
    "TERMINAL_IMPULSE": ("3", "3", "3", "3", "3"),
    "TERMINAL": ("3", "3", "3", "3", "3"),
    "FLAT": ("3", "3", "5"),
    "ZIGZAG": ("5", "3", "5"),
    "NORMAL_ZIGZAG": ("5", "3", "5"),
    "TRUNCATED_ZIGZAG": ("5", "3", "5"),
    "ELONGATED_ZIGZAG": ("5", "3", "5"),
    "TRIANGLE": ("3", "3", "3", "3", "3"),
    "CONTRACTING_TRIANGLE": ("3", "3", "3", "3", "3"),
    "EXPANDING_TRIANGLE": ("3", "3", "3", "3", "3"),
}

RULE_SOURCE = {
    "CH5-POLYWAVE-STRUCTURE-SERIES": ("5-1..5-2", "4941..4966"),
    "CH5-POLYWAVE-ADJACENCY": ("5-1..5-2", "4941..4966"),
    "CH5-INTRAWAVE-DEGREE": ("5-37", "6263..6273"),
    "CH5-INTRAWAVE-PARENT-DEGREE": ("5-37", "6263..6273"),
    "CH5-INTRAWAVE-NESTED-DEGREE": ("5-37", "6263..6273"),
    "CH5-INTRAWAVE-NESTED-STRUCTURE": ("5-1..5-2; 5-37", "4941..4966; 6263..6273"),
    "CH5-FLAT-VARIATION-BANDS": ("5-17..5-19", "5517..5604"),
    "CH5-FLAT-C-MINIMUM": ("5-17..5-19", "5517..5604"),
    "CH5-FLAT-STRONG-B-PATH": ("5-17..5-19", "5517..5604"),
    "CH5-ZIGZAG-CONSTRUCTION": ("5-19..5-22", "5605..5729"),
    "CH5-TRIANGLE-GENERAL-GEOMETRY": ("5-23..5-26", "5747..5898"),
    "CH5-TRIANGLE-PRICE-OVERLAP": ("5-23..5-24", "5759..5763"),
    "CH5-TRIANGLE-GENERAL-B-A-RANGE": ("5-23..5-24", "5764..5765"),
    "CH5-TRIANGLE-THREE-OF-FOUR-RETRACEMENTS": ("5-24", "5814..5822"),
    "CH5-TRIANGLE-FOUR-OF-SIX-TOUCHPOINTS": ("5-25", "5832..5847"),
    "CH5-TRIANGLE-FOUR-OF-SIX-TOUCHPOINTS-CALCULATED": ("5-25", "5832..5847"),
    "CH5-TRIANGLE-BD-BASELINE": ("5-26", "5874..5897"),
    "CH5-TRIANGLE-CONTRACTING-GEOMETRY": ("5-27..5-30", "5900..6052"),
    "CH5-TRIANGLE-EXPANDING-GEOMETRY": ("5-31..5-33", "6059..6147"),
    "CH5-CORRECTION-TIME-ALTERNATION": ("5-34", "6154..6174"),
    "CH5-CORRECTION-INTRICACY-CONSTRUCTION-ALTERNATION": ("5-34", "6158..6164"),
    "CH5-CORRECTION-CHANNELING": ("5-35", "6190..6199"),
    "CH5-CORRECTION-0B-LINE": ("5-35", "6190..6199"),
    "CH5-CORRECTION-ZIGZAG-PARALLEL-NO-TOUCH": ("5-35", "6190..6199"),
    "CH5-TRIANGLE-APEX-GEOMETRY": ("5-28..5-33", "5971..6147"),
    "CH5-EXPANDING-HORIZONTAL-TERMINATION-SEQUENCE": ("5-32", "6114..6118"),
    "CH5-EXPANDING-IRREGULAR-SEQUENCE": ("5-32", "6120..6126"),
    "CH5-EXPANDING-RUNNING-SEQUENCE": ("5-32..5-33", "6127..6132"),
    "CH5-EXPANDING-LIMITING-POSITION": ("5-32", "6097..6105"),
    "CH5-EXPANDING-LIMITING-THRUST": ("5-32", "6101..6105"),
    "CH5-EXPANDING-NONLIMITING-BACKWARD-APEX": ("5-33", "6143..6147"),
    "CH5-REALISTIC-PLOT-BASIS": ("5-13..5-15; 5-37..5-41", "5364..5377; 6274..6283"),
    "CH5-REALISTIC-PLOT-METHOD-REVIEW": ("5-13..5-15; 5-37..5-41", "5364..5377; 6274..6283"),
    "CH5-REALISTIC-FIGURE-REVIEW": ("5-13..5-15; 5-37..5-41", "5364..5377; 6274..6283"),
    "CH5-FIBONACCI-OBSERVATIONS": ("5-35..5-36", "6200..6260"),
    "CH5-REALISTIC-REPRESENTATIONS": ("5-13..5-15; 5-37..5-41", "5364..5377; 6274..6283"),
}


def _sha(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _num(value: Any) -> float | None:
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _family(value: Any) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", str(value or "").upper()).strip("_")


def _ratio(numerator: Any, denominator: Any) -> float | None:
    # Decimal-from-string avoids binary floating representation nudging an
    # exact source boundary (e.g. 81%) into the undefined interval. This is
    # exact decimal arithmetic, not an empirical tolerance.
    try:
        n, d = Decimal(str(numerator)), Decimal(str(denominator))
        if not n.is_finite() or not d.is_finite() or d == 0:
            return None
        return float(abs(n / d))
    except (InvalidOperation, TypeError, ValueError, ZeroDivisionError):
        return None


def _row(rule_id: str, status: str, evidence: Mapping[str, Any] | None = None,
         note: str | None = None, *, severity: str = "SOURCE_EVIDENCE") -> dict:
    printed, source_lines = RULE_SOURCE.get(rule_id, ("5-1..5-67", "SOURCE_SECTION_REVIEW"))
    out = {
        "rule_id": rule_id,
        "status": status,
        "severity": severity,
        "evidence": dict(evidence or {}),
        "source": {"printed_pages": printed, "source_text_lines": source_lines,
                   "source_pdf_sha256": SOURCE["source_pdf_sha256"]},
    }
    if note:
        out["note"] = note
    return out


def _status_from_rows(rows: Sequence[Mapping[str, Any]]) -> str:
    states = {str(r.get("status")) for r in rows}
    if "FAIL" in states:
        return "SOURCE_CONSTRAINT_CONFLICT"
    if states.intersection({"UNTESTABLE", "PENDING", "CONTEXTUAL", "INDETERMINATE"}):
        return "REVIEW_PENDING"
    return "EVIDENCE_SCREEN_COMPLETE_CANDIDATE_ONLY"


def _range(segment: Mapping[str, Any]) -> tuple[float, float] | None:
    lo = _num(segment.get("price_low"))
    hi = _num(segment.get("price_high"))
    if lo is not None and hi is not None:
        return (min(lo, hi), max(lo, hi))
    a = _num(segment.get("start_price"))
    b = _num(segment.get("end_price"))
    if a is not None and b is not None:
        return (min(a, b), max(a, b))
    return None


def _complete_path_range(segment: Mapping[str, Any]) -> tuple[float, float] | None:
    bars = segment.get("path_bars")
    ok, _ = _valid_path(bars)
    if not ok or segment.get("path_complete") is not True:
        return None
    lows = [_num(x.get("low")) for x in bars]
    highs = [_num(x.get("high")) for x in bars]
    if any(x is None for x in lows + highs):
        return None
    return min(lows), max(highs)


def _segment_length(segment: Mapping[str, Any]) -> float | None:
    """Net terminal-to-terminal price length; not accumulated intrawave path length."""
    explicit = _num(segment.get("price_length"))
    if explicit is not None:
        return abs(explicit)
    a, b = _num(segment.get("start_price")), _num(segment.get("end_price"))
    return abs(b - a) if a is not None and b is not None else None


def _duration(segment: Mapping[str, Any]) -> float | None:
    explicit = _num(segment.get("duration"))
    if explicit is not None:
        return abs(explicit)
    a = _num(segment.get("start_time"))
    b = _num(segment.get("end_time"))
    return abs(b - a) if a is not None and b is not None else None


def _net_distance(start: Any, end: Any) -> float | None:
    try:
        a, b = Decimal(str(start)), Decimal(str(end))
        if not a.is_finite() or not b.is_finite():
            return None
        return float(abs(b - a))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _family_template(family: str, subtype: str | None = None) -> tuple[str, ...] | None:
    f = _family(family)
    if f in STRUCTURE_SERIES:
        return STRUCTURE_SERIES[f]
    if f in {"TRENDING", "TRENDING_IMPULSE_CANDIDATE"}:
        return STRUCTURE_SERIES["TRENDING_IMPULSE"]
    if f in {"FLAT_CORRECTION", "IRREGULAR_FLAT", "COMMON_FLAT", "ELONGATED_FLAT", "RUNNING_CORRECTION"}:
        return STRUCTURE_SERIES["FLAT"]
    if "TRIANGLE" in f:
        return STRUCTURE_SERIES["EXPANDING_TRIANGLE"] if "EXPAND" in f else STRUCTURE_SERIES["TRIANGLE"]
    if f in {"CORRECTION", "CORRECTIVE"}:
        return None
    return None


def audit_polywave_hierarchy(candidate: Mapping[str, Any], *, max_depth: int = 8) -> list[dict]:
    """Validate explicit Structure-Series, constituent degree and nested polywaves.

    Missing evidence remains UNKNOWN/UNTESTABLE. It never infers a :3 or :5
    from a pattern name or from a count of turns.
    """
    rows: list[dict] = []

    def walk(node: Mapping[str, Any], path: str, depth: int, parent_degree: Any = None) -> None:
        fam = _family(node.get("pattern_family", node.get("family")))
        node_degree = _num(node.get("degree_rank"))
        if parent_degree is not None:
            if node_degree is None:
                nested_degree_status = "UNTESTABLE"
            else:
                nested_degree_status = "PASS" if node_degree == parent_degree else "FAIL"
            rows.append(_row("CH5-INTRAWAVE-NESTED-DEGREE", nested_degree_status,
                             {"path": path, "enclosing_segment_degree_rank": parent_degree,
                              "nested_pattern_degree_rank": node_degree},
                             "A nested polywave must be assigned the same Degree as the segment it represents."))
        segments = node.get("segments")
        expected = _family_template(fam)
        if depth > max_depth:
            rows.append(_row("CH5-POLYWAVE-STRUCTURE-SERIES", "INDETERMINATE",
                              {"path": path, "depth": depth, "max_depth": max_depth},
                              "Depth budget reached; descendants are deferred, not pruned."))
            return
        if not isinstance(segments, list):
            rows.append(_row("CH5-POLYWAVE-STRUCTURE-SERIES", "UNTESTABLE",
                              {"path": path, "family": fam, "segments_present": False},
                              "Provide ordered segments with explicit structure labels."))
            return
        if expected is None:
            rows.append(_row("CH5-POLYWAVE-STRUCTURE-SERIES", "UNTESTABLE",
                              {"path": path, "family": fam, "segment_count": len(segments)},
                              "The generic corrective bucket has no single Chapter 5 Structure-Series template."))
        else:
            labels = [_family(s.get("structure")) if isinstance(s, Mapping) else "" for s in segments]
            normalized = [x.replace("STRUCTURE_", "").replace("WAVE_", "") for x in labels]
            # Accept only explicit 3/:3/CORRECTIVE and 5/:5/IMPULSIVE evidence.
            norm = []
            for raw, seg in zip(normalized, segments):
                if raw in {"3", "3_0", "CORRECTIVE", "C"}:
                    norm.append("3")
                elif raw in {"5", "5_0", "IMPULSIVE", "IMPULSE"}:
                    norm.append("5")
                else:
                    norm.append("?")
            if len(segments) != len(expected):
                st = "FAIL" if node.get("segments_complete") is True else "UNTESTABLE"
            elif "?" in norm:
                st = "UNTESTABLE"
            else:
                st = "PASS" if tuple(norm) == expected else "FAIL"
            rows.append(_row("CH5-POLYWAVE-STRUCTURE-SERIES", st,
                              {"path": path, "family": fam, "observed_structure_series": norm,
                               "required_structure_series": list(expected), "ordered_segment_count": len(segments)},
                              "The Structure-Series is checked in order; segments are never reordered."))

        degrees = [_num(s.get("degree_rank")) if isinstance(s, Mapping) else None for s in segments]
        if not degrees or any(x is None for x in degrees):
            deg_status = "UNTESTABLE"
        else:
            deg_status = "PASS" if len(set(degrees)) <= 1 else "FAIL"
        rows.append(_row("CH5-INTRAWAVE-DEGREE", deg_status,
                          {"path": path, "constituent_degree_ranks": degrees,
                           "declared_parent_degree_rank": _num(node.get("degree_rank"))},
                          "Constituent waves in an assembled pattern must be at a common Degree."))

        parent_rank = _num(node.get("degree_rank"))
        child_rank_values = [x for x in degrees if x is not None]
        if parent_rank is None or not child_rank_values or any(x is None for x in degrees):
            rank_status = "UNTESTABLE"
        else:
            rank_status = "PASS" if all(parent_rank == x + 1 for x in child_rank_values) else "FAIL"
        rows.append(_row("CH5-INTRAWAVE-PARENT-DEGREE", rank_status,
                          {"path": path, "parent_degree_rank": parent_rank,
                           "child_degree_ranks": degrees, "required_rank_step": 1},
                          "When numeric relative Degree ranks are provided, the assembled parent is one level above its constituents."))

        # Explicit continuity evidence is required for each adjoining boundary.
        for i in range(1, len(segments)):
            prev, curr = segments[i - 1], segments[i]
            if not isinstance(prev, Mapping) or not isinstance(curr, Mapping):
                st, ev = "UNTESTABLE", {"path": path, "boundary_index": i}
            else:
                pe, cs = prev.get("end_pivot_id"), curr.get("start_pivot_id")
                if pe is not None and cs is not None:
                    st = "PASS" if str(pe) == str(cs) else "FAIL"
                    ev = {"path": path, "boundary_index": i, "previous_end_pivot_id": pe, "next_start_pivot_id": cs}
                else:
                    ptime, ctime = _num(prev.get("end_time")), _num(curr.get("start_time"))
                    pprice, cprice = _num(prev.get("end_price")), _num(curr.get("start_price"))
                    if None not in (ptime, ctime, pprice, cprice):
                        st = "PASS" if ptime == ctime and pprice == cprice else "FAIL"
                        ev = {"path": path, "boundary_index": i, "previous_end": [ptime, pprice], "next_start": [ctime, cprice]}
                    else:
                        st, ev = "UNTESTABLE", {"path": path, "boundary_index": i,
                                                 "required": "shared pivot id or exact shared price-time endpoint"}
            rows.append(_row("CH5-POLYWAVE-ADJACENCY", st, ev,
                              "Exact shared-pivot continuity only; no tolerance or gap-bridging is invented."))

        for i, seg in enumerate(segments):
            if not isinstance(seg, Mapping):
                continue
            child = seg.get("subpattern")
            if isinstance(child, Mapping):
                declared_structure = _family(seg.get("structure"))
                child_family = _family(child.get("pattern_family", child.get("family")))
                if declared_structure in {"3", "CORRECTIVE", "C"}:
                    child_matches = any(x in child_family for x in ("FLAT", "ZIG", "TRIANGLE", "CORRECT"))
                elif declared_structure in {"5", "IMPULSIVE", "IMPULSE"}:
                    child_matches = any(x in child_family for x in ("IMPULSE", "TERMINAL"))
                else:
                    child_matches = None
                if child_matches is None:
                    st = "UNTESTABLE"
                else:
                    st = "PASS" if child_matches else "FAIL"
                rows.append(_row("CH5-INTRAWAVE-NESTED-STRUCTURE", st,
                                 {"path": path, "segment_label": seg.get("label"),
                                  "declared_structure": declared_structure, "nested_pattern_family": child_family},
                                 "Nested subpatterns must agree with the explicit :3/:5 structure declared for the enclosing segment."))
                walk(child, f"{path}/{seg.get('label', i)}", depth + 1,
                     _num(seg.get("degree_rank")))

    walk(candidate, str(candidate.get("candidate_id", "ROOT")), 0)
    return rows


def audit_flat_variation(candidate: Mapping[str, Any]) -> list[dict]:
    """Source-exact Flat B-wave intervals, retaining the printed 80-81% gap."""
    legs = candidate.get("legs") if isinstance(candidate.get("legs"), Mapping) else {}
    a, b, c = (legs.get(k) if isinstance(legs.get(k), Mapping) else {} for k in ("a", "b", "c"))
    al, _bl_declared, cl = _segment_length(a), _segment_length(b), _segment_length(c)
    bl = _net_distance(a.get("end_price"), b.get("end_price"))
    br, crb, cra = _ratio(bl, al), _ratio(cl, bl), _ratio(cl, al)
    if br is None:
        return [_row("CH5-FLAT-VARIATION-BANDS", "UNTESTABLE",
                     {"a_length": al, "b_length": bl, "c_length": cl},
                     "Price lengths for A, B and C are required.")]

    a0, a1 = _num(a.get("start_price")), _num(a.get("end_price"))
    b1 = _num(b.get("end_price"))
    direction = 1 if a0 is not None and a1 is not None and a1 > a0 else (-1 if a0 is not None and a1 is not None and a1 < a0 else None)
    b_path = b.get("path_bars")
    b_path_ok, _ = _valid_path(b_path)
    b_path_complete = b.get("path_complete") is True and b_path_ok
    if direction is None or a0 is None or not b_path_complete:
        crossed_origin = None
    else:
        crossed_origin = any((_num(bar.get("low")) < a0 if direction > 0 else _num(bar.get("high")) > a0)
                             for bar in b_path)

    classification = "UNCLASSIFIED_SOURCE_INTERVAL"
    details = "The source does not define this exact interval; no nearest bucket is substituted."
    if br < 0.618:
        classification, details = "NOT_FLAT_MINIMUM", "B retracement is below the Flat minimum of 61.8% of A."
    elif 0.618 <= br <= 0.80:
        classification, details = "WEAK_B", "Weak B-wave interval is 61.8-80% inclusive."
        if crb is not None:
            if crb < 1.0:
                classification = "DOUBLE_FAILURE"
            elif crb <= 1.382:
                classification = "B_FAILURE"
            else:
                classification = "ELONGATED_FLAT"
    elif 0.81 <= br <= 1.0:
        classification, details = "NORMAL_B", "Normal B-wave interval is 81-100% inclusive."
        if crb is not None:
            if crb < 1.0:
                classification = "C_FAILURE"
            elif crb <= 1.382:
                classification = "COMMON_FLAT"
            else:
                classification = "ELONGATED_FLAT"
    elif 1.01 <= br <= 1.236:
        classification, details = "STRONG_B", "Strong B-wave 101-123.6% branch."
        if crb is not None and cra is not None:
            if cra > 1.618:
                classification = "ELONGATED_FLAT"
            elif crb >= 1.0 and cra <= 1.618:
                classification = "IRREGULAR_CORRECTION"
            else:
                classification = "STRONG_B_VARIATION_UNRESOLVED"
    elif 1.236 < br <= 1.382:
        classification, details = "STRONG_B_MIDRANGE_HOLD", "Source describes this region qualitatively; no deterministic subtype is specified."
    elif br > 1.382:
        if crb is None:
            classification = "STRONG_B_C_RETRACE_UNTESTABLE"
        elif crb >= 1.0:
            classification = "SOURCE_CONSTRAINT_CONFLICT"
        else:
            cr = _complete_path_range(c)
            ar = _complete_path_range(a)
            if ar is None and a.get("range_complete") is True:
                alow, ahigh = _num(a.get("price_low")), _num(a.get("price_high"))
                ar = (min(alow, ahigh), max(alow, ahigh)) if None not in (alow, ahigh) else None
            if cr is None or ar is None:
                classification = "IRREGULAR_FAILURE_OR_RUNNING_UNTESTABLE"
            elif max(cr[0], ar[0]) <= min(cr[1], ar[1]):
                classification = "IRREGULAR_FAILURE"
            else:
                classification = "RUNNING_CORRECTION"
        details = "For B above 138.2%, C cannot fully retrace B; C's path relative to the A horizontal band distinguishes the source's two descriptions."

    c_min_status = "UNTESTABLE" if cra is None else ("PASS" if cra >= 0.382 else "FAIL")
    rows = [_row("CH5-FLAT-C-MINIMUM", c_min_status,
                 {"c_over_a": cra, "minimum": 0.382},
                 "Wave C must be at least 38.2% of wave A before considering a completed Flat.")]
    if classification in {"NOT_FLAT_MINIMUM", "SOURCE_CONSTRAINT_CONFLICT"}:
        flat_status = "FAIL"
    elif classification in {"COMMON_FLAT", "C_FAILURE", "DOUBLE_FAILURE", "B_FAILURE", "ELONGATED_FLAT", "IRREGULAR_CORRECTION", "IRREGULAR_FAILURE", "RUNNING_CORRECTION", "WEAK_B", "NORMAL_B"}:
        flat_status = "PASS"
    elif classification == "UNCLASSIFIED_SOURCE_INTERVAL":
        flat_status = "UNTESTABLE"
    else:
        flat_status = "PENDING"
    rows.append(_row("CH5-FLAT-VARIATION-BANDS", flat_status,
                 {"a_length": al, "b_length": bl, "c_length": cl, "b_over_a": br,
                  "c_over_b": crb, "c_over_a": cra, "b_crossed_a_origin": crossed_origin,
                  "classification": classification}, details))
    if br > 1.0:
        if crossed_origin is None:
            b_path_status = "UNTESTABLE"
        else:
            b_path_status = "PASS" if crossed_origin else "CONTEXTUAL"
        rows.append(_row("CH5-FLAT-STRONG-B-PATH", b_path_status,
                         {"b_crossed_a_origin": crossed_origin, "b_end_price": b1, "a_start_price": a0,
                          "b_path_complete": b_path_complete},
                         "Strong B-wave identification uses the horizontal band across wave A; a complete B path is required."))
    return rows


def audit_zigzag_construction(candidate: Mapping[str, Any]) -> list[dict]:
    legs = candidate.get("legs") if isinstance(candidate.get("legs"), Mapping) else {}
    a, b, c = (legs.get(k) if isinstance(legs.get(k), Mapping) else {} for k in ("a", "b", "c"))
    al, _bl_declared, cl = _segment_length(a), _segment_length(b), _segment_length(c)
    bl = _net_distance(a.get("end_price"), b.get("end_price"))
    br, cr = _ratio(bl, al), _ratio(cl, al)
    rows: list[dict] = []
    prev = _num(candidate.get("previous_larger_degree_impulse_length"))
    if prev is None:
        parent_state = candidate.get("previous_larger_degree_impulse_context_status")
        if parent_state == "CONFIRMED_ABSENT":
            parent_status = "NOT_APPLICABLE"
        else:
            parent_status = "UNTESTABLE"
        rows.append(_row("CH5-ZIG-A-LARGER-DEGREE-LIMIT", parent_status,
                         {"previous_larger_degree_impulse_length": None,
                          "parent_context_status": parent_state},
                         "Missing parent-impulse context is not assumed absent; NOT_APPLICABLE requires an explicit CONFIRMED_ABSENT state."))
    else:
        ar = _ratio(al, prev)
        rows.append(_row("CH5-ZIG-A-LARGER-DEGREE-LIMIT", "UNTESTABLE" if ar is None else ("PASS" if ar <= 0.618 else "FAIL"),
                         {"a_over_previous_impulse": ar, "maximum": 0.618}))

    if br is None:
        rows.append(_row("CH5-ZIG-B-MINIMUM", "UNTESTABLE", {"b_over_a": br}))
        rows.append(_row("CH5-ZIG-B-TERMINAL-CAP", "UNTESTABLE", {"b_terminal_retrace": None}))
    else:
        rows.append(_row("CH5-ZIG-B-MINIMUM", "PASS" if br >= 0.01 else "FAIL",
                         {"b_over_a": br, "minimum": 0.01}))
        b_internal_max = _num(candidate.get("b_path_max_retracement_of_a"))
        b_path = b.get("path_bars")
        b_path_ok, _ = _valid_path(b_path)
        b_path_complete = b.get("path_complete") is True and b_path_ok
        if b_internal_max is None and b_path_complete and al not in (None, 0):
            a0, a1 = _num(a.get("start_price")), _num(a.get("end_price"))
            if None not in (a0, a1):
                direction = 1 if a1 > a0 else (-1 if a1 < a0 else 0)
                if direction > 0:
                    b_internal_max = max((a1 - _num(bar.get("low"))) / al for bar in b_path)
                elif direction < 0:
                    b_internal_max = max((_num(bar.get("high")) - a1) / al for bar in b_path)
        terminal = _num(candidate.get("b_terminal_retracement_of_a", br))
        if terminal is None or not b_path_complete:
            st = "UNTESTABLE"
        elif terminal > 0.618:
            st = "FAIL"
        elif b_internal_max is not None and b_internal_max > 0.618:
            st = "CONTEXTUAL"
        elif b_internal_max is None:
            st = "UNTESTABLE"
        else:
            st = "PASS"
        rows.append(_row("CH5-ZIG-B-TERMINAL-CAP", st,
                         {"b_internal_max_retracement": b_internal_max, "b_terminal_retracement": terminal,
                          "b_path_complete": b_path_complete, "maximum_terminal_retracement": 0.618,
                          "preserve_alternative_b_terminals": b_internal_max is not None and b_internal_max > 0.618,
                          "alternative_terminal_note": "An internal retracement over 61.8% is not accepted as the B-wave endpoint; later terminal alternatives must remain available." if b_internal_max is not None and b_internal_max > 0.618 else None},
                         "If an internal part exceeds 61.8%, that part is not the B terminal; preserve the later terminal alternative."))

    a_end, c_end = _num(a.get("end_price")), _num(c.get("end_price"))
    a_start = _num(a.get("start_price"))
    if None in (a_start, a_end, c_end):
        rows.append(_row("CH5-ZIG-C-BEYOND-A", "UNTESTABLE", {"a_start": a_start, "a_end": a_end, "c_end": c_end}))
    else:
        a_dir = 1 if a_end > a_start else (-1 if a_end < a_start else 0)
        beyond = c_end > a_end if a_dir > 0 else (c_end < a_end if a_dir < 0 else False)
        rows.append(_row("CH5-ZIG-C-BEYOND-A", "PASS" if beyond else "FAIL",
                         {"a_start": a_start, "a_end": a_end, "c_end": c_end, "c_beyond_a_termination": beyond},
                         "C must move beyond the end of A, even if only slightly."))

    subtype = _family(candidate.get("zigzag_variation", candidate.get("pattern_family")))
    if cr is None:
        rows.append(_row("CH5-ZIG-C-VARIATION", "UNTESTABLE", {"c_over_a": cr, "variation": subtype}))
    elif subtype in {"TRUNCATED_ZIGZAG", "TRUNCATED"}:
        post = _num(candidate.get("post_pattern_retracement_of_entire_zigzag"))
        triangle_leg = candidate.get("is_triangle_leg_or_segment") is True
        st = "UNTESTABLE" if post is None else ("PASS" if 0.382 <= cr < 0.618 and post >= 0.81 and triangle_leg else "FAIL")
        rows.append(_row("CH5-ZIG-C-VARIATION", st,
                         {"variation": "TRUNCATED", "c_over_a": cr, "post_pattern_retracement": post,
                          "is_triangle_leg_or_segment": triangle_leg,
                          "c_range": [0.382, 0.618], "post_retracement_minimum": 0.81},
                         "The source requires at least 81% retracement after a truncated Zigzag and says the pattern is most likely a Triangle leg."))
    elif subtype in {"ELONGATED_ZIGZAG", "ELONGATED"} or cr > 1.618:
        post = _num(candidate.get("post_c_retracement_of_c"))
        c_violated = candidate.get("c_termination_violated")
        st = "UNTESTABLE" if post is None or c_violated is None else ("PASS" if cr > 1.618 and post > 0.618 and c_violated is False else "FAIL")
        rows.append(_row("CH5-ZIG-C-VARIATION", st,
                         {"variation": "ELONGATED", "c_over_a": cr, "post_c_retracement": post,
                          "c_termination_violated": c_violated, "required_post_retrace_gt": 0.618},
                         "Elongated Zigzag is confirmed only after a greater-than-61.8% retracement of C before C's termination is violated."))
    else:
        st = "PASS" if 0.618 <= cr <= 1.618 else "FAIL"
        rows.append(_row("CH5-ZIG-C-VARIATION", st,
                         {"variation": "NORMAL", "c_over_a": cr, "normal_range": [0.618, 1.618]}))
    return rows


def audit_correction_time_alternation(candidate: Mapping[str, Any]) -> list[dict]:
    """Use Chapter 5's relationships exactly; never apply a synthetic tolerance."""
    fam = _family(candidate.get("pattern_family", candidate.get("family")))
    if not any(x in fam for x in ("FLAT", "ZIG", "TRIANGLE", "CORRECT")):
        return [_row("CH5-CORRECTION-TIME-ALTERNATION", "NOT_APPLICABLE", {"pattern_family": fam})]
    segs = candidate.get("corrective_phases")
    if not isinstance(segs, list) or len(segs) != 3 or not all(isinstance(x, Mapping) for x in segs):
        return [_row("CH5-CORRECTION-TIME-ALTERNATION", "UNTESTABLE",
                     {"corrective_phase_count": len(segs) if isinstance(segs, list) else None},
                     "Three adjacent corrective phases A, B and C are required.")]
    durations = [_duration(x) for x in segs]
    if any(x is None for x in durations):
        return [_row("CH5-CORRECTION-TIME-ALTERNATION", "UNTESTABLE", {"durations": durations})]
    a, b, c = durations
    units = candidate.get("polywave_time_units_per_phase")
    three_unit_polywaves = units == 3 or (isinstance(units, list) and len(units) == 3 and all(x == 3 for x in units))
    if three_unit_polywaves:
        return [_row("CH5-CORRECTION-TIME-ALTERNATION", "NOT_APPLICABLE",
                     {"durations": durations, "polywave_time_units_per_phase": units},
                     "The source explicitly says time alternation is impossible when these polywaves consume only three time units.")]
    ab = _ratio(a, b)
    first_two_different = ab is not None and (ab >= 1.618 or ab <= 0.618)
    c_candidates = {
        "equals_A": c == a,
        "equals_B": c == b,
        "equals_61_8pct_A": c == 0.618 * a,
        "equals_61_8pct_B": c == 0.618 * b,
        "equals_161_8pct_A": c == 1.618 * a,
        "equals_161_8pct_B": c == 1.618 * b,
        "equals_A_plus_B": c == a + b,
    }
    rows = [_row("CH5-CORRECTION-TIME-ALTERNATION", "PASS" if first_two_different and any(c_candidates.values()) else "CONTEXTUAL",
                 {"durations": durations, "a_over_b": ab,
                  "first_two_time_alternation_observed": first_two_different,
                  "third_phase_source_relationships": c_candidates,
                  "synthetic_tolerance": None},
                 "Exact duration equalities and source ratios are reported. No 5% or other closeness tolerance is imposed.")]
    return rows


def audit_correction_intricacy_construction(candidate: Mapping[str, Any]) -> list[dict]:
    fam = _family(candidate.get("pattern_family", candidate.get("family")))
    if not any(x in fam for x in ("FLAT", "ZIG", "TRIANGLE", "CORRECT")):
        return [_row("CH5-CORRECTION-INTRICACY-CONSTRUCTION-ALTERNATION", "NOT_APPLICABLE", {"pattern_family": fam})]
    phases = candidate.get("corrective_phases")
    if not isinstance(phases, list) or len(phases) < 2 or not all(isinstance(x, Mapping) for x in phases):
        return [_row("CH5-CORRECTION-INTRICACY-CONSTRUCTION-ALTERNATION", "UNTESTABLE",
                     {"corrective_phase_count": len(phases) if isinstance(phases, list) else None},
                     "Explicit phases with subdivision and construction descriptors are required." )]
    rows = []
    phase_evidence = []
    for index, phase in enumerate(phases):
        count = _num(phase.get("subdivision_count"))
        construction = _family(phase.get("construction_descriptor"))
        phase_evidence.append({"phase": phase.get("label", index), "subdivision_count": count,
                               "construction_descriptor": construction,
                               "subdivision_evidence_ref": phase.get("subdivision_evidence_ref")})
    complete = all(x["subdivision_count"] is not None and x["construction_descriptor"] in {"MONOWAVE", "POLYWAVE", "COMPLEX_POLYWAVE"}
                   and bool(x["subdivision_evidence_ref"]) for x in phase_evidence)
    if not complete:
        status = "UNTESTABLE"
    else:
        counts = [x["subdivision_count"] for x in phase_evidence]
        constructions = [x["construction_descriptor"] for x in phase_evidence]
        contrast = len(set(counts)) > 1 or len(set(constructions)) > 1
        reviewer = candidate.get("correction_alternation_review")
        if isinstance(reviewer, Mapping) and reviewer.get("decision") in {"ALTERNATES", "DOES_NOT_ALTERNATE", "INCONCLUSIVE"}:
            status = "CONTEXTUAL" if reviewer.get("decision") != "DOES_NOT_ALTERNATE" else "CONTEXTUAL"
        else:
            status = "CONTEXTUAL"
        phase_evidence.append({"intricacy_or_construction_contrast_observed": contrast,
                               "review": reviewer if isinstance(reviewer, Mapping) else None})
    rows.append(_row("CH5-CORRECTION-INTRICACY-CONSTRUCTION-ALTERNATION", status,
                     {"phases": phase_evidence},
                     "The source directs analysts to consider intricacy and construction when corrections combine monowaves and polywaves; no numeric alternation threshold is defined."))
    return rows


def _valid_path(bars: Any) -> tuple[bool, str | None]:
    if not isinstance(bars, list) or not bars:
        return False, "No path bars supplied."
    last = None
    for i, bar in enumerate(bars):
        if not isinstance(bar, Mapping):
            return False, f"Path row {i} is not an object."
        t, hi, lo = _num(bar.get("time")), _num(bar.get("high")), _num(bar.get("low"))
        if None in (t, hi, lo) or hi < lo:
            return False, f"Path row {i} lacks complete ordered OHLC range evidence."
        if last is not None and t <= last:
            return False, f"Path times are not strictly increasing at row {i}."
        last = t
    return True, None


def _line_value(p1: Mapping[str, Any], p2: Mapping[str, Any], t: float) -> float | None:
    t1, y1 = _num(p1.get("time")), _num(p1.get("price"))
    t2, y2 = _num(p2.get("time")), _num(p2.get("price"))
    if None in (t1, y1, t2, y2) or t2 == t1:
        return None
    return y1 + (y2 - y1) * ((t - t1) / (t2 - t1))


def _path_line_events(bars: Sequence[Mapping[str, Any]], p1: Mapping[str, Any], p2: Mapping[str, Any], expected_side: str) -> list[dict]:
    out = []
    side = _family(expected_side)
    for bar in bars:
        t = _num(bar.get("time"))
        line = _line_value(p1, p2, t) if t is not None else None
        hi, lo = _num(bar.get("high")), _num(bar.get("low"))
        if line is None or hi is None or lo is None:
            continue
        touched = lo <= line <= hi
        broken = (lo < line) if side == "ABOVE" else ((hi > line) if side == "BELOW" else False)
        if touched or broken:
            out.append({"time": t, "line_price": line, "bar_low": lo, "bar_high": hi,
                        "touch": touched, "break": broken})
    return out


def audit_correction_channeling(candidate: Mapping[str, Any]) -> list[dict]:
    """OHLC-path channel tests for correction 0-B and triangle B-D lines."""
    fam = _family(candidate.get("pattern_family", candidate.get("family")))
    if not any(x in fam for x in ("FLAT", "ZIG", "TRIANGLE", "CORRECT")):
        return [_row("CH5-CORRECTION-CHANNELING", "NOT_APPLICABLE", {"pattern_family": fam})]
    data = candidate.get("correction_channeling")
    if not isinstance(data, Mapping):
        return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"channeling_evidence_present": False})]
    rows: list[dict] = []
    kind = _family(data.get("line_kind"))
    anchors = data.get("anchors")
    bars = data.get("path_bars")
    side = data.get("expected_side")
    valid, why = _valid_path(bars)
    complete = data.get("path_complete") is True
    tested_segments = data.get("tested_segments")
    if (not isinstance(anchors, list) or len(anchors) != 2 or not all(isinstance(x, Mapping) for x in anchors)
            or side not in {"ABOVE", "BELOW"} or not valid or not complete or not isinstance(tested_segments, list)):
        return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE",
                     {"line_kind": kind, "anchors": anchors, "path_valid": valid, "path_complete": complete,
                      "tested_segments": tested_segments, "expected_side": side, "path_error": why},
                     "Two explicit pivot anchors, expected side, complete ordered high/low path, and named tested segments are mandatory.")]
    if any(not isinstance(x, Mapping) or not x.get("segment") for x in bars):
        return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"path_has_segment_labels": False},
                     "Every OHLC path bar must identify its wave segment; unlabelled bars are not assumed to belong to C or E.")]
    is_triangle = "TRIANGLE" in fam
    zero_b_kind = kind in {"ZERO_B", "0_B", "OB"}
    bd_kind = kind in {"BD", "B_D", "B_D_BASELINE"}
    if is_triangle and not bd_kind:
        return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"line_kind": kind, "pattern_family": fam},
                     "Triangle correction channeling requires the B-D baseline; 0-B is not substituted.")]
    if not is_triangle and not zero_b_kind:
        return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"line_kind": kind, "pattern_family": fam},
                     "Flat/Zigzag correction channeling requires the 0-B trendline; B-D is not substituted.")]
    if zero_b_kind:
        if not any(_family(x) in {"C", "WAVE_C"} for x in tested_segments):
            return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"tested_segments": tested_segments},
                         "0-B correction channeling must evaluate the C-wave path.")]
        relevant_bars = [x for x in bars if _family(x.get("segment")) in {"C", "WAVE_C"}]
    else:
        if not {"C", "E"}.issubset({_family(x) for x in tested_segments}):
            return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"tested_segments": tested_segments},
                         "Triangle B-D channeling must evaluate both C and E before E completion.")]
        relevant_bars = [x for x in bars if _family(x.get("segment", "")) in {"C", "WAVE_C", "E", "WAVE_E"}]
    if not relevant_bars:
        return [_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE", {"tested_segments": tested_segments},
                     "No path bars were present for the named wave segment(s).")]
    events = _path_line_events(relevant_bars, anchors[0], anchors[1], side)
    breaks = [x for x in events if x["break"]]
    touches = [x for x in events if x["touch"]]
    if kind in {"ZERO_B", "0_B", "OB"}:
        # The 0-B line break helps indicate the c-wave/larger pattern is probably
        # over. A parallel line through A is a separate Zigzag no-touch screen.
        rows.append(_row("CH5-CORRECTION-0B-LINE", "PASS" if breaks else "CONTEXTUAL",
                         {"break_events": breaks, "touch_events": touches,
                          "first_break_time": breaks[0]["time"] if breaks else None},
                         "A break is a probabilistic completion signal, not an independent certification."))
        parallel = data.get("parallel_line_anchors")
        if "ZIG" in fam:
            if not isinstance(parallel, list) or len(parallel) != 2 or not all(isinstance(x, Mapping) for x in parallel):
                rows.append(_row("CH5-CORRECTION-ZIGZAG-PARALLEL-NO-TOUCH", "UNTESTABLE",
                                 {"parallel_line_anchors": parallel},
                                 "A parallel line through the end of A is required for the Zigzag no-touch test."))
            else:
                p_events = _path_line_events(relevant_bars, parallel[0], parallel[1], side)
                rows.append(_row("CH5-CORRECTION-ZIGZAG-PARALLEL-NO-TOUCH", "PASS" if not p_events else "CONTEXTUAL",
                                 {"events": p_events, "evaluated_segments": sorted({_family(x.get("segment")) for x in relevant_bars})},
                                 "Only the C-wave path is tested against the parallel line through A; A/B events remain separate diagnostics."))
    elif kind in {"BD", "B_D", "B_D_BASELINE"} or "TRIANGLE" in fam:
        post_e_bars = [x for x in bars if _family(x.get("segment")) in {"POST_E", "AFTER_E", "POST_TRIANGLE"}]
        post_e_events = _path_line_events(post_e_bars, anchors[0], anchors[1], side) if post_e_bars else []
        post_e_breaks = [x for x in post_e_events if x["break"]]
        rows.append(_row("CH5-TRIANGLE-BD-BASELINE", "PASS" if not breaks else "FAIL",
                         {"break_events_before_e_completion": breaks, "touch_events_before_e_completion": touches,
                          "post_e_break_events_completion_signal": post_e_breaks, "path_complete": valid},
                         "No part of waves C or E may break the B-D base line before E completes; a break after E is a completion signal, not a triangle violation."))
    else:
        rows.append(_row("CH5-CORRECTION-CHANNELING", "UNTESTABLE",
                         {"line_kind": kind}, "Unknown channel type; no substitute channel is inferred."))
    return rows


def _boundary_slope_directions(upper: Any, lower: Any) -> list[str] | None:
    if not isinstance(upper, list) or not isinstance(lower, list) or len(upper) != 2 or len(lower) != 2:
        return None
    directions = []
    for points in (upper, lower):
        t1, y1 = _num(points[0].get("time")), _num(points[0].get("price"))
        t2, y2 = _num(points[1].get("time")), _num(points[1].get("price"))
        if None in (t1, y1, t2, y2) or t2 == t1:
            return None
        directions.append("UP" if y2 > y1 else ("DOWN" if y2 < y1 else "FLAT"))
    return directions


def _intersection_of_lines(line_a: Sequence[Mapping[str, Any]], line_b: Sequence[Mapping[str, Any]]) -> tuple[float, float] | None:
    if len(line_a) != 2 or len(line_b) != 2:
        return None
    def coeff(p, q):
        x1, y1 = _num(p.get("time")), _num(p.get("price"))
        x2, y2 = _num(q.get("time")), _num(q.get("price"))
        if None in (x1, y1, x2, y2) or x2 == x1:
            return None
        m = (y2 - y1) / (x2 - x1)
        return m, y1 - m * x1
    c1, c2 = coeff(line_a[0], line_a[1]), coeff(line_b[0], line_b[1])
    if c1 is None or c2 is None or c1[0] == c2[0]:
        return None
    t = (c2[1] - c1[1]) / (c1[0] - c2[0])
    return t, c1[0] * t + c1[1]


def audit_triangle_geometry(candidate: Mapping[str, Any]) -> list[dict]:
    """Remaining Figure 5-30..5-41 geometry using explicit points/series."""
    fam = _family(candidate.get("pattern_family", candidate.get("family")))
    is_triangle = "TRIANGLE" in fam or _family(candidate.get("pattern_class")) == "TRIANGLE"
    if not is_triangle:
        return [_row("CH5-TRIANGLE-GEOMETRY", "NOT_APPLICABLE", {"pattern_family": fam})]
    legs = candidate.get("legs") if isinstance(candidate.get("legs"), Mapping) else {}
    lengths = {k: _segment_length(v) for k, v in legs.items() if isinstance(v, Mapping)}
    required = [lengths.get(x) for x in "abcde"]
    if len(required) != 5 or any(x is None for x in required):
        return [_row("CH5-TRIANGLE-GENERAL-GEOMETRY", "UNTESTABLE", {"leg_lengths": lengths},
                     "All five explicit price lengths A-E are required.")]
    a, b, c, d, e = required
    rows: list[dict] = []
    full_ranges = {}
    for key in "abcde":
        seg = legs.get(key) if isinstance(legs.get(key), Mapping) else {}
        if seg.get("range_complete") is True:
            lo, hi = _num(seg.get("price_low")), _num(seg.get("price_high"))
            full_ranges[key] = (min(lo, hi), max(lo, hi)) if None not in (lo, hi) else None
        else:
            full_ranges[key] = _complete_path_range(seg)
    if any(full_ranges[k] is None for k in "abcde"):
        rows.append(_row("CH5-TRIANGLE-PRICE-OVERLAP", "UNTESTABLE",
                         {"complete_leg_ranges": {k: full_ranges[k] for k in "abcde"}},
                         "The source requires repeated overlap in the same price territory; complete A-E ranges or complete OHLC paths are required."))
    else:
        overlaps = {}
        for left, right in zip("abcd", "bcde"):
            l, r = full_ranges[left], full_ranges[right]
            overlaps[f"{left}-{right}"] = max(l[0], r[0]) <= min(l[1], r[1])
        rows.append(_row("CH5-TRIANGLE-PRICE-OVERLAP", "PASS" if all(overlaps.values()) else "FAIL",
                         {"complete_leg_ranges": {k: list(full_ranges[k]) for k in "abcde"},
                          "adjacent_range_overlap": overlaps},
                         "Each adjacent corrective phase must overlap in observed price territory."))
    br = _ratio(b, a)
    rows.append(_row("CH5-TRIANGLE-GENERAL-B-A-RANGE", "PASS" if br is not None and 0.382 <= br <= 2.618 else "FAIL",
                     {"b_over_a": br, "allowed_range": [0.382, 2.618]},
                     "A 61.8% B/A relationship is separately reported as a triangle-suspicion observation."))
    if br == 0.618:
        rows.append(_row("CH5-TRIANGLE-B-A-61_8-SUSPICION", "CONTEXTUAL", {"b_over_a": br},
                         "The book says that if B is 61.8% of A, the analyst is probably not in a Triangle."))
    if br == 1.0:
        rows.append(_row("CH5-TRIANGLE-B-A-100-PREFERENCE", "CONTEXTUAL", {"b_over_a": br},
                         "The source states a strong tendency for B to avoid a 100% price relationship with A."))

    retracements = []
    for key, current, previous in (("b", b, a), ("c", c, b), ("d", d, c), ("e", e, d)):
        retracements.append({"wave": key, "ratio": _ratio(current, previous), "at_least_50pct": _ratio(current, previous) is not None and _ratio(current, previous) >= 0.5})
    enough = sum(1 for x in retracements if x["at_least_50pct"]) >= 3
    running_exception = _family(candidate.get("triangle_variation")) == "RUNNING"
    retrace_status = "PASS" if enough else ("CONTEXTUAL" if running_exception else "FAIL")
    rows.append(_row("CH5-TRIANGLE-THREE-OF-FOUR-RETRACEMENTS", retrace_status,
                     {"retracements": retracements, "required_count": 3, "minimum_ratio": 0.5,
                      "running_triangle_exception": running_exception},
                     "Rare Running Triangle variation may be an exception; preserve it as a named competing alternative."))

    mode = _family(candidate.get("triangle_mode", ""))
    if not mode:
        mode = "EXPANDING" if "EXPAND" in fam else "CONTRACTING"
    variation = _family(candidate.get("triangle_variation", ""))
    geom = candidate.get("triangle_geometry") if isinstance(candidate.get("triangle_geometry"), Mapping) else {}
    actual_slope_directions = _boundary_slope_directions(geom.get("upper_boundary_anchors"), geom.get("lower_boundary_anchors"))
    non_limiting = candidate.get("triangle_non_limiting") is True or geom.get("limiting") is False
    touch_count = candidate.get("triangle_same_degree_touchpoint_count")
    if touch_count is None:
        st = "UNTESTABLE"
    else:
        st = "CONTEXTUAL"
    rows.append(_row("CH5-TRIANGLE-FOUR-OF-SIX-TOUCHPOINTS", st,
                     {"same_degree_touchpoint_count": touch_count, "non_limiting": non_limiting,
                      "normal_count": 4, "rare_non_limiting_exception": 5},
                     "The source allows a fifth touchpoint only as an occasional non-limiting exception."))

    apex = None
    apex_intersection = None
    upper, lower = geom.get("upper_boundary_anchors"), geom.get("lower_boundary_anchors")
    if isinstance(upper, list) and isinstance(lower, list):
        apex_intersection = _intersection_of_lines(upper, lower)
    if apex_intersection is not None:
        apex = apex_intersection[0]
    elif _num(geom.get("apex_time")) is not None:
        apex = _num(geom.get("apex_time"))
    if apex is None:
        rows.append(_row("CH5-TRIANGLE-APEX-GEOMETRY", "UNTESTABLE",
                         {"upper_boundary_anchors": upper, "lower_boundary_anchors": lower},
                         "Provide two explicit pivot anchors for each boundary or an already adjudicated apex-time alternative."))
    else:
        rows.append(_row("CH5-TRIANGLE-APEX-GEOMETRY", "PASS" if apex_intersection is not None else "CONTEXTUAL",
                         {"apex_time": apex, "apex_price": apex_intersection[1] if apex_intersection else None,
                          "apex_calculated_from_two_boundaries": apex_intersection is not None},
                         "A supplied apex time is contextual; a calculated line intersection carries explicit geometry."))
    # Evaluate convergence/divergence from the actual boundary lines; no visual
    # slope guesses or pixel tolerances are substituted.
    if isinstance(upper, list) and isinstance(lower, list) and len(upper) == 2 and len(lower) == 2:
        t_start = _num(geom.get("triangle_start_time"))
        t_end = _num(geom.get("wave_e_end_time"))
        t_candidates = [_num(upper[0].get("time")), _num(upper[1].get("time")),
                        _num(lower[0].get("time")), _num(lower[1].get("time"))]
        if t_start is not None and t_end is not None and t_end > t_start:
            t0, t1 = t_start, t_end
        elif all(x is not None for x in t_candidates):
            t0, t1 = min(t_candidates), max(t_candidates)
        else:
            t0 = t1 = None
        if t0 is not None and t1 is not None:
            u0, l0 = _line_value(upper[0], upper[1], t0), _line_value(lower[0], lower[1], t0)
            u1, l1 = _line_value(upper[0], upper[1], t1), _line_value(lower[0], lower[1], t1)
            if None not in (u0, l0, u1, l1):
                gap0, gap1 = abs(u0 - l0), abs(u1 - l1)
                ordered = (u0 > l0 and u1 > l1)
                trend_status = "PASS" if (ordered and (("CONTRACT" in mode and gap1 < gap0) or ("EXPAND" in mode and gap1 > gap0))) else "FAIL"
                rows.append(_row("CH5-TRIANGLE-BOUNDARY-GEOMETRY", trend_status,
                                 {"boundary_gap_at_start": gap0, "boundary_gap_at_end": gap1,
                                  "upper_above_lower_through_e": ordered,
                                  "mode": mode, "time_window": [t0, t1]},
                                 "Contracting boundaries must converge; expanding boundaries must diverge."))
            else:
                rows.append(_row("CH5-TRIANGLE-BOUNDARY-GEOMETRY", "UNTESTABLE", {"line_values_complete": False}))
        else:
            rows.append(_row("CH5-TRIANGLE-BOUNDARY-GEOMETRY", "UNTESTABLE", {"boundary_anchors": [upper, lower]}))
    else:
        rows.append(_row("CH5-TRIANGLE-BOUNDARY-GEOMETRY", "UNTESTABLE",
                         {"boundary_anchors": [upper, lower]},
                         "Two explicit pivots on each boundary are required to calculate convergence/divergence."))

    # Validate the six degree-matched terminal points against the explicit
    # channel boundaries. Exact line membership is used; no epsilon is added.
    terminal_points = geom.get("terminal_points")
    if "EXPAND" in mode:
        rows.append(_row("CH5-TRIANGLE-FOUR-OF-SIX-TOUCHPOINTS-CALCULATED", "NOT_APPLICABLE",
                         {"mode": mode},
                         "The four-of-six converging-line geometry is only applied to contracting triangles."))
    elif (isinstance(upper, list) and len(upper) == 2 and isinstance(lower, list)
          and len(lower) == 2 and isinstance(terminal_points, list)):
        touch_ids = []
        valid_point_ids = []
        roles = []
        degrees = []
        for point in terminal_points:
            if not isinstance(point, Mapping):
                continue
            t, price, pid = _num(point.get("time")), _num(point.get("price")), point.get("point_id")
            role, degree = _family(point.get("role")), _num(point.get("degree_rank"))
            if t is None or price is None or pid is None or not role or degree is None:
                continue
            valid_point_ids.append(str(pid))
            roles.append(role)
            degrees.append(degree)
            uv, lv = _line_value(upper[0], upper[1], t), _line_value(lower[0], lower[1], t)
            if price == uv or price == lv:
                touch_ids.append(str(pid))
        count = len(set(touch_ids))
        roles_complete = set(roles) == {"0", "A", "B", "C", "D", "E"}
        same_degree = len(set(degrees)) == 1
        if (len(terminal_points) != 6 or len(valid_point_ids) != 6 or len(set(valid_point_ids)) != 6
                or not roles_complete or not degrees):
            touch_status = "UNTESTABLE"
        elif not same_degree:
            touch_status = "FAIL"
        elif count == 4 or (count == 5 and non_limiting):
            touch_status = "PASS"
        else:
            touch_status = "FAIL"
        rows.append(_row("CH5-TRIANGLE-FOUR-OF-SIX-TOUCHPOINTS-CALCULATED", touch_status,
                         {"terminal_point_count": len(terminal_points), "valid_terminal_point_ids": valid_point_ids,
                          "terminal_roles": roles, "degree_ranks": degrees, "all_same_degree": same_degree,
                          "touching_point_ids": touch_ids, "unique_touchpoint_count": count, "non_limiting": non_limiting},
                         "Touchpoints are computed from exact pivot-to-line membership; fifth contact is reserved for the stated non-limiting exception."))
    else:
        rows.append(_row("CH5-TRIANGLE-FOUR-OF-SIX-TOUCHPOINTS-CALCULATED", "UNTESTABLE",
                         {"terminal_points_present": isinstance(terminal_points, list)},
                         "Provide all six same-degree turning points and both boundary lines."))

    start_a = _num(geom.get("triangle_start_time"))
    end_e = _num(geom.get("wave_e_end_time"))
    if apex is not None and start_a is not None and end_e is not None and end_e > start_a:
        duration = end_e - start_a
        before_apex_fraction = (apex - end_e) / duration
        if "CONTRACT" in mode and geom.get("limiting") is True:
            rows.append(_row("CH5-CONTRACTING-LIMITING-E-APEX-TIMING",
                             "PASS" if 0.20 <= before_apex_fraction <= 0.40 else "FAIL",
                             {"apex_time": apex, "start_a_time": start_a, "end_e_time": end_e,
                              "fraction_from_e_to_apex_over_triangle_duration": before_apex_fraction,
                              "required_range": [0.20, 0.40]},
                             "Wave E should terminate 20-40% before the converging-trendline apex."))
        elif "CONTRACT" in mode and non_limiting:
            post_20 = apex <= end_e + 0.20 * duration
            after_40 = (apex - start_a) / duration > 0.40
            post_correction = candidate.get("post_thrust_correction_entered_apex_time_zone") is True
            st = "PASS" if post_20 or after_40 or post_correction else "CONTEXTUAL"
            rows.append(_row("CH5-CONTRACTING-NONLIMITING-APEX", st,
                             {"apex_within_20pct_after_e": post_20, "apex_after_40pct_elapsed": after_40,
                              "post_thrust_correction_into_apex_time_zone": post_correction,
                              "apex_time": apex, "start_a_time": start_a, "end_e_time": end_e},
                             "Any of the three source-described channeling behaviours supports non-limiting status."))
    elif mode == "CONTRACTING" and not non_limiting:
        rows.append(_row("CH5-CONTRACTING-LIMITING-E-APEX-TIMING", "UNTESTABLE",
                         {"apex_time": apex, "start_a_time": start_a, "end_e_time": end_e,
                          "limiting_state": geom.get("limiting")},
                         "Declare a limiting/non-limiting alternative before applying the category-specific apex procedure."))

    # Contracting versus expanding general rules.
    if "CONTRACT" in mode:
        if e != min(required):
            rows.append(_row("CH5-CONTRACTING-E-SHORTEST", "FAIL", {"lengths": dict(zip("abcde", required)), "e_is_shortest": False}))
        else:
            rows.append(_row("CH5-CONTRACTING-E-SHORTEST", "PASS", {"lengths": dict(zip("abcde", required)), "e_is_shortest": True}))
        thrust = _num(candidate.get("post_triangle_thrust_length"))
        widest = max(required)
        tr = _ratio(thrust, widest)
        rows.append(_row("CH5-CONTRACTING-THRUST-MINIMUM", "UNTESTABLE" if tr is None else ("PASS" if tr >= 0.75 else "FAIL"),
                         {"thrust_over_widest_leg": tr, "minimum": 0.75, "normal_upper_reference": 1.25},
                         "75% is the minimum; 125% is a normal-circumstances reference, not an absolute rejection threshold."))
        if tr is not None and tr > 1.25:
            rows.append(_row("CH5-CONTRACTING-THRUST-ABOVE-NORMAL", "CONTEXTUAL",
                             {"thrust_over_widest_leg": tr, "normal_upper_reference": 1.25},
                             "An over-125% thrust is outside normal circumstances; retain it for source/variation review."))
        highest = _num(candidate.get("triangle_highest_price"))
        lowest = _num(candidate.get("triangle_lowest_price"))
        thrust_end = _num(candidate.get("post_triangle_thrust_end_price"))
        direction = _family(candidate.get("thrust_direction"))
        if None in (highest, lowest, thrust_end) or direction not in {"UP", "DOWN"}:
            rows.append(_row("CH5-CONTRACTING-THRUST-EXTREME", "UNTESTABLE",
                             {"triangle_highest_price": highest, "triangle_lowest_price": lowest,
                              "thrust_end_price": thrust_end, "thrust_direction": direction}))
        else:
            passed = thrust_end > highest if direction == "UP" else thrust_end < lowest
            opposite_drift = candidate.get("triangle_drift_opposite_to_thrust") is True
            rows.append(_row("CH5-CONTRACTING-THRUST-EXTREME", "PASS" if passed or opposite_drift else "FAIL",
                             {"breaks_triangle_extreme": passed, "opposite_drift_exception": opposite_drift},
                             "The thrust must exceed the appropriate triangle extreme, except for the stated opposite-drift exception."))
        if variation == "HORIZONTAL":
            slopes = actual_slope_directions
            slope_status = "UNTESTABLE" if slopes is None else ("PASS" if set(slopes) == {"UP", "DOWN"} else "FAIL")
            rows.append(_row("CH5-CONTRACTING-HORIZONTAL-SLOPES", slope_status,
                             {"boundary_slope_directions": slopes},
                             "Slope direction is calculated from the two explicit boundary anchor pairs."))
            longest_key = candidate.get("longest_triangle_leg")
            maximum_length = max(required)
            longest_keys = [k for k in "abcde" if _segment_length(legs.get(k, {})) == maximum_length]
            if longest_key is not None:
                selected = str(longest_key).lower()
                longest_keys = [selected] if selected in longest_keys else []
            apex_price = apex_intersection[1] if apex_intersection is not None else _num(geom.get("apex_price"))
            apex_range_evidence = []
            for key in longest_keys:
                price_range = full_ranges.get(key)
                if price_range is None or apex_price is None:
                    continue
                centre = (price_range[0] + price_range[1]) / 2.0
                half = 0.618 * (price_range[1] - price_range[0]) / 2.0
                low_allowed, high_allowed = centre - half, centre + half
                apex_range_evidence.append({"longest_leg": key, "segment_price_range": list(price_range),
                                            "allowed_apex_price_range": [low_allowed, high_allowed],
                                            "apex_price": apex_price, "inside": low_allowed <= apex_price <= high_allowed})
            if not apex_range_evidence:
                apex_status = "UNTESTABLE"
            elif all(x["inside"] for x in apex_range_evidence):
                apex_status = "PASS"
            elif not any(x["inside"] for x in apex_range_evidence):
                apex_status = "FAIL"
            else:
                apex_status = "UNTESTABLE"
            rows.append(_row("CH5-CONTRACTING-HORIZONTAL-APEX-RANGE", apex_status,
                             {"longest_leg_alternatives": longest_keys, "apex_price": apex_price,
                              "alternatives": apex_range_evidence, "width_fraction": 0.618,
                              "range_axis": "PRICE"},
                             "Figure 5-39 places the 61.8% window in the longest segment's price range; no time-width proxy is used."))
            rows.append(_row("CH5-CONTRACTING-HORIZONTAL-D_LT_C", "PASS" if d < c else "FAIL", {"d": d, "c": c}))
            rows.append(_row("CH5-CONTRACTING-HORIZONTAL-E_LT_D", "PASS" if e < d else "FAIL", {"e": e, "d": d}))
        elif variation == "IRREGULAR":
            max_b = b <= 2.618 * a
            descending = c < b and d < c and e < d
            slopes = actual_slope_directions
            opposite = slopes is not None and set(slopes) == {"UP", "DOWN"}
            st = "UNTESTABLE" if slopes is None else ("PASS" if b > a and max_b and descending and opposite else "FAIL")
            rows.append(_row("CH5-CONTRACTING-IRREGULAR", st,
                             {"b_over_a": br, "b_maximum": 2.618, "c_lt_b_lt?": c < b,
                              "d_lt_c": d < c, "e_lt_d": e < d, "opposite_slopes": opposite},
                             "The less-than-161.8% B/A value is usual guidance; the source's maximum is 261.8%."))
        elif variation == "RUNNING":
            slopes = actual_slope_directions
            same = slopes is not None and len(slopes) == 2 and slopes[0] == slopes[1] and slopes[0] in {"UP", "DOWN"}
            tr = _ratio(_num(candidate.get("post_triangle_thrust_length")), max(required))
            core = b > a and b == max(required) and c < b and d > c and e < d and same
            st = ("UNTESTABLE" if tr is None or slopes is None else
                  ("CONTEXTUAL" if core and tr <= 2.618 else "FAIL"))
            rows.append(_row("CH5-CONTRACTING-RUNNING", st,
                             {"b_over_a": br, "b_is_longest": b == max(required), "c_lt_b": c < b,
                              "d_gt_c": d > c, "e_lt_d": e < d, "same_direction_slopes": same,
                              "thrust_over_widest": tr, "thrust_maximum": 2.618},
                             "The source uses qualitative 'much larger' language for the lower thrust bound; no numeric minimum is fabricated."))
    elif "EXPAND" in mode:
        a_or_b_smallest = min(required) in (a, b)
        rows.append(_row("CH5-EXPANDING-A_OR_B-SMALLEST", "PASS" if a_or_b_smallest else "FAIL",
                         {"lengths": dict(zip("abcde", required)), "a_or_b_is_smallest": a_or_b_smallest}))
        rows.append(_row("CH5-EXPANDING-E-LARGEST", "PASS" if e == max(required) else "CONTEXTUAL",
                         {"lengths": dict(zip("abcde", required)), "e_is_largest": e == max(required)},
                         "'Almost always' is preserved as a tendency, not an absolute construction law."))
        role = _family(candidate.get("larger_pattern_position", ""))
        forbidden = role in {"B_OF_ZIGZAG", "B_WAVE_OF_ZIGZAG", "C_OF_LARGER_TRIANGLE", "D_OF_LARGER_TRIANGLE"}
        rows.append(_row("CH5-EXPANDING-FORBIDDEN-POSITION", "FAIL" if forbidden else ("PASS" if role else "UNTESTABLE"),
                         {"larger_pattern_position": role,
                          "forbidden_roles": ["B_OF_ZIGZAG", "C_OF_LARGER_TRIANGLE", "D_OF_LARGER_TRIANGLE"]}))
        complexity = candidate.get("wave_e_complexity_relation")
        rows.append(_row("CH5-EXPANDING-E-COMPLEXITY", "CONTEXTUAL" if complexity in {"MOST_COMPLEX", "NOT_MOST_COMPLEX"} else "UNTESTABLE",
                         {"wave_e_complexity_relation": complexity},
                         "The source says E is usually most time-consuming and complex; complexity remains an explicit reviewer judgment."))
        durations = {k: _duration(legs.get(k, {})) for k in "abcde"}
        if any(v is None for v in durations.values()):
            rows.append(_row("CH5-EXPANDING-E-TIME-DURATION", "UNTESTABLE", {"durations": durations}))
        else:
            rows.append(_row("CH5-EXPANDING-E-TIME-DURATION", "CONTEXTUAL",
                             {"durations": durations, "e_is_most_time_consuming": durations["e"] == max(durations.values())},
                             "E is usually the most time-consuming segment; this is a tendency, not a hard requirement."))
        ac_anchors = geom.get("ac_trendline_anchors")
        e_path = candidate.get("wave_e_path_bars")
        e_path_ok, e_path_error = _valid_path(e_path)
        e_path_complete = candidate.get("wave_e_path_complete") is True
        e_side = geom.get("ac_expected_side")
        if (isinstance(ac_anchors, list) and len(ac_anchors) == 2 and all(isinstance(x, Mapping) for x in ac_anchors)
                and e_path_ok and e_path_complete and e_side in {"ABOVE", "BELOW"}
                and all(_family(x.get("segment")) == "E" for x in e_path)):
            e_events = _path_line_events(e_path, ac_anchors[0], ac_anchors[1], e_side)
            e_break = any(x["break"] for x in e_events)
            e_status = "PASS" if e_break else "CONTEXTUAL"
            e_evidence = {"computed_break": e_break, "events": e_events, "path_complete": e_path_complete}
        else:
            e_break = candidate.get("wave_e_breaks_a_c_trendline")
            e_status = "CONTEXTUAL" if e_break is not None else "UNTESTABLE"
            e_evidence = {"manual_break_assertion": e_break, "path_valid": e_path_ok,
                          "path_complete": e_path_complete, "path_error": e_path_error,
                          "ac_trendline_anchors": ac_anchors}
        rows.append(_row("CH5-EXPANDING-E-BREAKS-AC", e_status, e_evidence,
                         "The source says E will almost always break beyond the A-C trendline; a complete E path and explicit A-C anchors are required for a computed result."))
        thrust = _num(candidate.get("post_triangle_thrust_length"))
        wider = e
        powerful = candidate.get("powerful_larger_correction") is True
        rows.append(_row("CH5-EXPANDING-THRUST-LIMIT", "UNTESTABLE" if thrust is None else ("PASS" if thrust < wider or powerful else "FAIL"),
                         {"post_triangle_thrust_length": thrust, "widest_leg_e": wider,
                          "powerful_larger_correction": powerful, "maximum_rule": "thrust < E unless powerful larger correction"}))
        backward = [_ratio(x, y) for x, y in zip((a, b, c, d), (b, c, d, e))]
        count = sum(1 for x in backward if x is not None and x >= 0.5)
        rows.append(_row("CH5-EXPANDING-BACKWARD-RETRACEMENTS", "PASS" if count >= 3 else "FAIL",
                         {"previous_to_right_wave_ratios": backward, "at_least_50pct_count": count, "required_count": 3},
                         "Three of the previous waves, measured backward from E, must be at least 50% of the wave to their right."))
        if variation == "HORIZONTAL":
            exceeded = candidate.get("each_segment_exceeds_previous_termination")
            if not isinstance(exceeded, list) or len(exceeded) != 4:
                terminal_prices = [_num(legs.get(k, {}).get("end_price")) for k in "abcde"]
                a_start = _num(legs.get("a", {}).get("start_price"))
                if a_start is not None and all(x is not None for x in terminal_prices):
                    a_direction = 1 if terminal_prices[0] > a_start else (-1 if terminal_prices[0] < a_start else 0)
                    exceeded = [terminal_prices[i] < terminal_prices[i-1] if (i % 2 == 1 and a_direction > 0) else
                                terminal_prices[i] > terminal_prices[i-1] if (i % 2 == 0 and a_direction > 0) else
                                terminal_prices[i] > terminal_prices[i-1] if (i % 2 == 1 and a_direction < 0) else
                                terminal_prices[i] < terminal_prices[i-1] if (i % 2 == 0 and a_direction < 0) else False
                                for i in range(1, 5)]
            st = "UNTESTABLE" if not isinstance(exceeded, list) or len(exceeded) != 4 else ("PASS" if all(x is True for x in exceeded) else "FAIL")
            rows.append(_row("CH5-EXPANDING-HORIZONTAL-TERMINATION-SEQUENCE", st,
                             {"b_c_d_e_exceed_previous_termination": exceeded},
                             "The horizontal variation requires B, C, D and E each to exceed the prior segment's terminal point, alternating outward extremes."))
        elif variation == "IRREGULAR":
            branch_one = b < a and c > b and d > c and e > d
            branch_two = d < c and b > a and c > b and e > d
            rows.append(_row("CH5-EXPANDING-IRREGULAR-SEQUENCE", "PASS" if branch_one or branch_two else "FAIL",
                             {"branch_b_smaller_then_all_later_larger": branch_one,
                              "branch_d_smaller_then_other_segments_larger": branch_two,
                              "lengths": dict(zip("abcde", required))},
                             "Either B is smaller than A and C/D/E each exceed the prior wave, or D is smaller than C and the other transitions exceed the prior wave."))
        elif variation == "RUNNING":
            slopes = actual_slope_directions
            same = slopes is not None and len(slopes) == 2 and slopes[0] == slopes[1] and slopes[0] in {"UP", "DOWN"}
            divergent = None
            if isinstance(upper, list) and isinstance(lower, list) and len(upper) == 2 and len(lower) == 2:
                u0t, l0t = _num(upper[0].get("time")), _num(lower[0].get("time"))
                u1t, l1t = _num(upper[1].get("time")), _num(lower[1].get("time"))
                t0 = max(u0t, l0t) if u0t is not None and l0t is not None else None
                t1 = min(u1t, l1t) if u1t is not None and l1t is not None else None
                if t0 is not None and t1 is not None and t1 > t0:
                    gu = abs((_line_value(upper[0], upper[1], t1) or 0) - (_line_value(lower[0], lower[1], t1) or 0))
                    gl = abs((_line_value(upper[0], upper[1], t0) or 0) - (_line_value(lower[0], lower[1], t0) or 0))
                    divergent = gu > gl
            variant_one = b > a and d < c and same and divergent is True
            variant_two = b > a and c < b and d > c and e > d
            rows.append(_row("CH5-EXPANDING-RUNNING-SEQUENCE", "PASS" if variant_one or variant_two else "FAIL",
                             {"variant_one_b_gt_a_d_lt_c_same_slope_divergence": variant_one,
                              "variant_two_all_larger_except_c": variant_two,
                              "same_direction_slopes": same, "trendlines_diverge": divergent},
                             "The source describes two running variations; 'slightly' remains qualitative and receives no invented threshold."))
        if geom.get("limiting") is True:
            role = _family(candidate.get("larger_pattern_position", ""))
            permitted = role in {"IRREGULAR_FAILURE", "C_FAILURE_HAT", "IRREGULAR_FAILURE_HAT"}
            st = "PASS" if permitted else ("UNTESTABLE" if not role else ("CONTEXTUAL" if role in {"WAVE_4", "FOURTH_WAVE"} else "FAIL"))
            rows.append(_row("CH5-EXPANDING-LIMITING-POSITION", st,
                             {"larger_pattern_position": role,
                              "permitted_positions": ["IRREGULAR_FAILURE", "C_FAILURE_HAT"]},
                             "The source says a limiting B-wave Expanding Triangle appears possible only in these positions."))
            widest_to_narrowest = _num(candidate.get("triangle_highest_price"))
            lowest_to_narrowest = _num(candidate.get("triangle_lowest_price"))
            thrust_ratio = _ratio(candidate.get("post_triangle_thrust_length"),
                                  (widest_to_narrowest - lowest_to_narrowest) if widest_to_narrowest is not None and lowest_to_narrowest is not None else None)
            thrust_review = candidate.get("expanding_limiting_thrust_review")
            if isinstance(thrust_review, Mapping) and thrust_review.get("decision") in {"SUPPORTS_61_8", "DOES_NOT_SUPPORT_61_8", "INCONCLUSIVE"}:
                thrust_status = "CONTEXTUAL" if thrust_review.get("decision") != "DOES_NOT_SUPPORT_61_8" else "FAIL"
            else:
                thrust_status = "UNTESTABLE"
            rows.append(_row("CH5-EXPANDING-LIMITING-THRUST", thrust_status,
                             {"thrust_over_triangle_total_range": thrust_ratio,
                              "source_reference_ratio": 0.618, "review": thrust_review},
                             "The rare limiting expanding B-wave triangle is described as having a minimal thrust of approximately 61.8% of the complete triangle range; no tolerance is specified."))
        if non_limiting:
            large = _num(geom.get("larger_timeframe_duration"))
            if apex is None or start_a is None or end_e is None or end_e <= start_a:
                rows.append(_row("CH5-EXPANDING-NONLIMITING-BACKWARD-APEX", "UNTESTABLE",
                                 {"apex_time": apex, "triangle_start_time": start_a, "wave_e_end_time": end_e}))
            else:
                triangle_duration = end_e - start_a
                threshold_time = start_a - 0.40 * triangle_duration
                required = apex < threshold_time
                usual_fraction = (start_a - apex) / large if large is not None and large > 0 else None
                rows.append(_row("CH5-EXPANDING-NONLIMITING-BACKWARD-APEX", "PASS" if required else "FAIL",
                                 {"apex_time": apex, "triangle_start_time": start_a, "wave_e_end_time": end_e,
                                  "triangle_duration": triangle_duration, "latest_apex_time_under_40pct_rule": threshold_time,
                                  "apex_is_earlier_than_threshold": required,
                                  "usual_backward_fraction_of_larger_timeframe": usual_fraction,
                                  "usual_reference": 0.20},
                                 "The source subtracts 40% of the Triangle's duration from A's start; an apex earlier than that threshold is required. Within 20% of the larger time frame is usual, not mandatory."))
        elif geom.get("limiting") is None and candidate.get("triangle_non_limiting") is not True:
            rows.append(_row("CH5-EXPANDING-APEX-CATEGORY", "UNTESTABLE",
                             {"limiting_state": None, "apex_time": apex},
                             "Limiting/non-limiting category must be explicit before applying the Expanding Triangle apex procedure."))
    return rows


def audit_fibonacci_observations(candidate: Mapping[str, Any]) -> list[dict]:
    """Report actual ratios against source-listed relationships, without tolerances."""
    fam = _family(candidate.get("pattern_family", candidate.get("family")))
    legs = candidate.get("legs") if isinstance(candidate.get("legs"), Mapping) else {}
    lengths = {k: _segment_length(v) for k, v in legs.items() if isinstance(v, Mapping)}
    ratio_pairs: list[tuple[str, str, float]] = []
    if "TRIANGLE" in fam:
        candidates = [("a", "c", 0.618), ("c", "a", 0.618), ("a", "c", 0.382), ("c", "a", 0.382),
                      ("a", "e", 0.618), ("e", "a", 0.618), ("a", "e", 0.382), ("e", "a", 0.382),
                      ("b", "d", 0.618), ("d", "b", 0.618), ("d", "e", 0.618), ("e", "d", 0.618)]
        for x, y, target in candidates:
            actual = _ratio(lengths.get(x), lengths.get(y))
            if actual is not None:
                ratio_pairs.append((f"{x}/{y}", f"{target:.3f}", actual))
        required_note = "The book says a contracting triangle without Fibonacci relationships should be considered impossible; the printed relationships are tendencies, and no matching tolerance is given here."
    elif "FLAT" in fam:
        b_ratio, c_a, c_b = _ratio(lengths.get("b"), lengths.get("a")), _ratio(lengths.get("c"), lengths.get("a")), _ratio(lengths.get("c"), lengths.get("b"))
        for name, value, target in (("b/a", b_ratio, 0.618), ("c/a", c_a, 0.618), ("c/a", c_a, 0.382),
                                    ("c/a", c_a, 1.618), ("c/a", c_a, 2.618), ("c/b", c_b, 0.618)):
            if value is not None:
                ratio_pairs.append((name, f"{target:.3f}", value))
        required_note = "Flat Fibonacci relationships are less reliable overall and vary by strong/normal/weak B-wave subtype."
    elif "ZIG" in fam:
        for name, x, y, targets in (("b/a", "b", "a", (0.382, 0.618)),
                                    ("a/c", "a", "c", (0.618, 1.0, 1.618)),
                                    ("c/a", "c", "a", (0.382, 0.618, 1.0, 1.618, 2.618))):
            actual = _ratio(lengths.get(x), lengths.get(y))
            if actual is not None:
                for target in targets:
                    ratio_pairs.append((name, f"{target:.3f}", actual))
        required_note = "Adjacent A/B relationships are not dependable; A/C relationships are the more reliable observation."
    else:
        return [_row("CH5-FIBONACCI-OBSERVATIONS", "NOT_APPLICABLE", {"family": fam})]
    observations = [{"pair": p, "source_reference_ratio": t, "actual_ratio": v,
                     "absolute_distance": abs(v - float(t))} for p, t, v in ratio_pairs]
    manual = candidate.get("fibonacci_review")
    if isinstance(manual, Mapping) and manual.get("decision") in {"SUPPORTS", "DOES_NOT_SUPPORT", "INCONCLUSIVE"}:
        review = dict(manual)
        if "CONTRACT" in fam and manual.get("decision") == "DOES_NOT_SUPPORT":
            st = "FAIL"
        elif not observations:
            st = "UNTESTABLE"
        else:
            st = "CONTEXTUAL"
    else:
        st = "UNTESTABLE"
        review = None
    return [_row("CH5-FIBONACCI-OBSERVATIONS", st,
                 {"family": fam, "relationships": observations, "review": review,
                  "comparison_tolerance": None}, required_note + " Ratios are published as measurements; the engine does not invent an equality band." )]


def audit_realistic_representation(candidate: Mapping[str, Any]) -> list[dict]:
    """Bind realistic-shape review to plotted-data method and visual evidence."""
    fam = _family(candidate.get("pattern_family", candidate.get("family")))
    plot = candidate.get("plot_provenance") if isinstance(candidate.get("plot_provenance"), Mapping) else {}
    review = candidate.get("realistic_representation_review")
    rows: list[dict] = []
    basis = _family(plot.get("basis"))
    points = plot.get("price_time_points")
    if basis in {"PRICE_TIME", "TICK_PRICE_TIME"} and isinstance(points, list) and len(points) >= 2:
        times = [_num(x.get("time")) if isinstance(x, Mapping) else None for x in points]
        prices = [_num(x.get("price")) if isinstance(x, Mapping) else None for x in points]
        clean = all(x is not None for x in times + prices) and all(times[i] < times[i + 1] for i in range(len(times) - 1))
        rows.append(_row("CH5-REALISTIC-PLOT-BASIS", "PASS" if clean else "FAIL",
                         {"basis": basis, "point_count": len(points), "strict_time_order": clean},
                         "Price-time plotting source evidence must be complete and monotonic."))
        method_review = _family(plot.get("method_review_decision"))
        rows.append(_row("CH5-REALISTIC-PLOT-METHOD-REVIEW", "PASS" if method_review == "CONFIRMED" else ("FAIL" if method_review == "CONTRADICTED" else "UNTESTABLE"),
                         {"method_review_decision": method_review},
                         "The actual chart scaling and source plotting method must be explicitly reviewed; point order alone does not prove a realistic diagram."))
    elif basis in {"BAR_CHART", "HOURLY_CLOSE", "FUTURES_SETTLEMENT", "CALCULATED_OR_OTHER"}:
        rows.append(_row("CH5-REALISTIC-PLOT-BASIS", "CONTEXTUAL",
                         {"basis": basis, "price_time_points_present": isinstance(points, list)},
                         "The source warns these plotting/calculation methods may or may not resemble its realistic diagrams; keep visual comparisons qualified."))
        rows.append(_row("CH5-REALISTIC-PLOT-METHOD-REVIEW", "CONTEXTUAL",
                         {"method_review_decision": plot.get("method_review_decision")},
                         "A non-price-time plotting basis prevents strict diagram equivalence."))
    else:
        rows.append(_row("CH5-REALISTIC-PLOT-BASIS", "UNTESTABLE", {"basis": basis, "plot_provenance": dict(plot)}))

    if not isinstance(review, Mapping):
        rows.append(_row("CH5-REALISTIC-FIGURE-REVIEW", "UNTESTABLE", {"review_present": False},
                         "A visual comparison cannot be inferred from numeric endpoints. Supply a reviewer decision, figure/page, image hash and observed features."))
    else:
        decision = _family(review.get("decision"))
        digest = str(review.get("chart_image_sha256", ""))
        fig = str(review.get("source_figure_or_page", ""))
        features = review.get("observed_features")
        digest_ok = bool(re.fullmatch(r"[0-9a-fA-F]{64}", digest))
        page_match = re.search(r"5-(\d{1,2})", fig)
        page_number = int(page_match.group(1)) if page_match else None
        if "IMPUL" in fam or fam in {"TERMINAL", "TRENDING_IMPULSE"}:
            page_allowed = page_number is not None and 13 <= page_number <= 15
        else:
            page_allowed = page_number is not None and 37 <= page_number <= 41
        good = decision in {"MATCH", "NO_MATCH", "INCONCLUSIVE"} and page_allowed and digest_ok and isinstance(features, list) and len(features) > 0 and bool(str(review.get("reviewer_note", "")).strip())
        if not good:
            st = "UNTESTABLE"
        elif decision == "MATCH":
            st = "CONTEXTUAL"
        elif decision == "NO_MATCH":
            st = "FAIL"
        else:
            st = "PENDING"
        rows.append(_row("CH5-REALISTIC-FIGURE-REVIEW", st,
                         {"decision": decision, "source_figure_or_page": fig,
                          "chart_image_sha256": digest if digest_ok else None,
                          "observed_features": features, "reviewer_note": review.get("reviewer_note"),
                          "family": fam, "source_page_allowed": page_allowed},
                         "The source diagrams illustrate common arrangements, not exact deterministic templates. A match remains supporting evidence only."))
    return rows


def audit_ch5_remaining_holds(candidate: Mapping[str, Any]) -> dict:
    if not isinstance(candidate, Mapping):
        raise TypeError("candidate must be a mapping")
    rows: list[dict] = []
    rows.extend(audit_polywave_hierarchy(candidate))
    rows.extend(audit_flat_variation(candidate) if "FLAT" in _family(candidate.get("pattern_family", candidate.get("family"))) else [])
    rows.extend(audit_zigzag_construction(candidate) if "ZIG" in _family(candidate.get("pattern_family", candidate.get("family"))) else [])
    rows.extend(audit_correction_time_alternation(candidate))
    rows.extend(audit_correction_intricacy_construction(candidate))
    rows.extend(audit_correction_channeling(candidate))
    rows.extend(audit_triangle_geometry(candidate))
    rows.extend(audit_fibonacci_observations(candidate))
    rows.extend(audit_realistic_representation(candidate))
    open_rows = [r for r in rows if r["status"] in {"UNTESTABLE", "PENDING", "INDETERMINATE", "CONTEXTUAL"}]
    failures = [r for r in rows if r["status"] == "FAIL"]
    result = {
        "engine": ENGINE_VERSION,
        "source": SOURCE,
        "candidate_id": candidate.get("candidate_id"),
        "pattern_family": _family(candidate.get("pattern_family", candidate.get("family"))),
        "status": _status_from_rows(rows),
        "rule_count": len(rows),
        "rules": rows,
        "source_constraint_failures": [r["rule_id"] for r in failures],
        "open_holds": [{"rule_id": r["rule_id"], "status": r["status"], "note": r.get("note")} for r in open_rows],
        "structural_mutation_allowed": False,
        "canonical_selection_allowed": False,
        "progress_label_mutation_allowed": False,
        "certification_authority": "NONE",
        "final_lock_permitted": False,
    }
    result["audit_sha256"] = _sha(result)
    return result


def attach_remaining_holds(base_ch5_audit: Mapping[str, Any], candidates: Any) -> dict:
    """Merge per-candidate completion evidence into a legacy Chapter 5 result.

    The prior Chapter 5 evaluator remains a diagnostic sub-result only. Its
    legacy ``final_lock_permitted`` flag is forcibly suppressed because this
    add-on is not a replacement for Chapter 6 post-constructive confirmation.
    """
    if isinstance(candidates, Mapping):
        raw_candidates = [candidates]
    elif isinstance(candidates, (list, tuple)):
        raw_candidates = list(candidates)
    elif candidates is None:
        raw_candidates = []
    else:
        raw_candidates = [candidates]
    candidate_list = [x for x in raw_candidates if isinstance(x, Mapping)]
    rejected = []
    for index, raw in enumerate(raw_candidates):
        if isinstance(raw, Mapping):
            continue
        try:
            digest = _sha(raw)
        except Exception:
            digest = hashlib.sha256(repr(raw).encode('utf-8', errors='replace')).hexdigest()
        rejected.append({'input_index':index,'status':'REJECTED_INVALID_CANDIDATE_SCHEMA',
                         'code':'CH5_CANDIDATE_NOT_MAPPING','candidate_type':type(raw).__name__,
                         'candidate_sha256':digest,'candidate_repr':repr(raw)[:240]})
    enriched = dict(base_ch5_audit or {})
    completion = [audit_ch5_remaining_holds(c) for c in candidate_list]
    enriched['input_candidate_count'] = len(raw_candidates)
    enriched['rejected_candidate_branches'] = rejected
    enriched['rejected_candidate_count'] = len(rejected)
    enriched["remaining_holds_engine"] = ENGINE_VERSION
    enriched["remaining_holds_candidates"] = completion
    enriched["remaining_holds_status"] = ("INVALID_INPUT_BRANCHES_RETAINED" if rejected else ("NO_CANDIDATES" if not completion else
                                           ("REVIEW_PENDING" if any(x["status"] != "EVIDENCE_SCREEN_COMPLETE_CANDIDATE_ONLY" for x in completion)
                                            else "EVIDENCE_SCREEN_COMPLETE_CANDIDATE_ONLY")))
    enriched["legacy_ch5_result_retained_as_diagnostic"] = True
    enriched["final_lock_permitted"] = False
    enriched["structural_mutation_allowed"] = False
    enriched["canonical_selection_allowed"] = False
    enriched["certification_authority"] = "NONE"
    enriched["chapter5_source_parity"] = "IMPLEMENTED_PARTIAL; FIGURE REVIEW AND QUALITATIVE SOURCE HOLDS RETAINED"
    holds = list(enriched.get("certification_holds", []) or [])
    if not completion:
        holds.append("CH5_REMAINING_HOLDS_NO_CANDIDATES")
    else:
        holds.append("CH5_POST_CONSTRUCTIVE_AUTHORITY_REMAINS_DOWNSTREAM")
        if enriched["remaining_holds_status"] != "EVIDENCE_SCREEN_COMPLETE_CANDIDATE_ONLY":
            holds.append("CH5_REMAINING_HOLDS_REVIEW_PENDING")
    enriched["certification_holds"] = sorted(set(str(x) for x in holds))
    enriched["completion_audit_sha256"] = _sha(completion)
    return enriched


__all__ = [
    "ENGINE_VERSION", "SOURCE", "STRUCTURE_SERIES", "audit_polywave_hierarchy",
    "audit_flat_variation", "audit_zigzag_construction", "audit_correction_time_alternation",
    "audit_correction_channeling", "audit_triangle_geometry", "audit_fibonacci_observations",
    "audit_realistic_representation", "audit_ch5_remaining_holds", "attach_remaining_holds",
]
