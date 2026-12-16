"""Source-pinned Chapter 3 Pattern Isolation forward/backward scan.

Candidate isolation only: it never certifies a pattern, changes labels, or compacts data.
The engine preserves competing dotted-boundary interpretations and every backward
anchor examined; it does not promote any candidate to canonical structure.
"""
from __future__ import annotations
from copy import deepcopy
from typing import Any, Mapping, Sequence
from numbers import Integral
import math

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-PATTERN-ISOLATION-1.3-CHAPTER7-COMPLEXITY-HANDOFF-AUDIT"
AUTHORITY = "NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY"
SOURCE_LOCATOR = {"chapter_relative_pages": ["3-102", "3-104"], "physical_pdf_pages": [163,165], "printed_footer_counters": [151,153], "source_pdf_sha256": SOURCE_PDF_SHA256}
START_LABELS = {":F3", "x:c3", ":L3", ":s5", ":L5"}
TERMINAL_LABELS = {":L3", ":L5"}


def _norm(x: Any) -> str:
    s = str(x or "").strip()
    if s.lower() == "x:c3":
        return "x:c3"
    return s if not s or s.startswith(":") or s == "?" else ":" + s


def _labels(w: Mapping[str, Any]) -> list[str]:
    raw = w.get("candidate_labels", w.get("structure_labels", w.get("labels")))
    if raw is None:
        raw = [w.get("positioned_label", w.get("structure_label", w.get("label")))]
    if isinstance(raw, str):
        raw = [raw]
    return [_norm(x) for x in raw if x not in (None, "")]


def _candidate(rows: list[dict[str, Any]], start: int, terminal: int, label: str,
               *, scan_rank: int, scan_reason: str) -> dict[str, Any]:
    start_boundary = "BEGINNING_OF_F3" if label == ":F3" else "END_OF_ANCHOR_WAVE"
    # The circled endpoints are the beginning of F3 and the end of the terminal
    # wave, or the end of both non-F3 anchor and terminal waves. The source counts
    # the waves enclosed by those endpoints; F3 therefore includes its own wave.
    count = terminal - start + 1 if label == ":F3" else terminal - start
    interior_start = start + 1
    interior = rows[interior_start:terminal]
    multi = [x["index"] for x in interior if len(x["labels"]) != 1]
    if count % 2 == 0:
        status = "EVEN_SPAN_CONTINUE_BACKWARD"
    elif multi:
        status = "UNRESOLVED_MULTI_LABEL_INTERIOR"
    else:
        status = "ODD_SPAN_CANDIDATE"
    return {
        "start_index": start, "end_index": terminal,
        "start_wave_id": rows[start]["wave_id"], "end_wave_id": rows[terminal]["wave_id"],
        "anchor_label": label, "wave_count": count,
        "start_boundary": start_boundary, "end_boundary": "END_OF_TERMINAL_WAVE",
        "interior_multi_label_indices": multi, "backward_scan_rank": scan_rank,
        "backward_scan_reason": scan_reason, "status": status,
    }


def _dotted_boundary_candidates(rows: list[dict[str, Any]], dotted: int,
                                terminal: int) -> list[dict[str, Any]]:
    """Keep both source-stated interpretations of a prior darkened boundary."""
    span = terminal - dotted
    interior = rows[dotted + 1:terminal]
    multi = [x["index"] for x in interior if len(x["labels"]) != 1]
    base = rows[dotted]["base_structure_label"]
    compacted = rows[dotted]["compacted_pattern"]
    if span >= 3:
        common = "CANDIDATE" if not multi else "UNRESOLVED_MULTI_LABEL_INTERIOR"
        return [
            {
                "interpretation": "DOTTED_POINT_IS_CURRENT_PATTERN_START",
                "start_index": dotted, "end_index": terminal, "wave_count": span,
                "start_boundary": "PREVIOUSLY_DOTTED_POINT", "end_boundary": "END_OF_TERMINAL_WAVE",
                "interior_multi_label_indices": multi,
                "degree_relation": "NOT_ESTABLISHED_BY_CH3_ISOLATION_PROCEDURE",
                "status": common,
            },
            {
                "interpretation": "DOTTED_POINT_IS_END_OF_COMPACTED_GROUP",
                "start_index": dotted, "end_index": terminal, "wave_count": span,
                "start_boundary": "END_OF_COMPACTED_GROUP", "end_boundary": "END_OF_TERMINAL_WAVE",
                "compacted_group_same_degree_as_terminal": "UNKNOWN",
                "one_complexity_level_difference_permitted": True,
                "interior_multi_label_indices": multi,
                "degree_relation": "REQUIRES_CHAPTER_7_COMPACTION_EVIDENCE",
                "status": common if compacted else "UNRESOLVED_COMPACTION_EVIDENCE_MISSING",
            },
        ]
    return [{
        "interpretation": "INSUFFICIENT_INTERVENING_WAVES_INTEGRATE_BASE_STRUCTURE",
        "start_index": dotted, "end_index": terminal, "wave_count": span,
        "base_structure_label": base,
        "terminal_label": rows[terminal]["labels"][0],
        "required_action": "INTEGRATE_DOTTED_POINT_BASE_STRUCTURE_WITH_TERMINAL_L3_L5_IN_CHAPTER_4_GROUPING",
        "grouping_sequence": "UNKNOWN_PENDING_CHAPTER_4",
        "status": "BASE_STRUCTURE_INTEGRATION_CANDIDATE" if base else "UNRESOLVED_BASE_STRUCTURE_MISSING",
    }]



SPECIAL_CIRCUMSTANCE_LOCATOR = {
    "chapter_relative_pages": ["3-105", "3-106"],
    "physical_pdf_pages": [166, 167],
    "printed_footer_counters": [154, 155],
    "figure": "3-36",
    "source_pdf_sha256": SOURCE_PDF_SHA256,
}


def audit_compacted_pattern_special_circumstance(
    *,
    compacted_pattern_confirmed: bool | None,
    pattern_start_price: float | None,
    price_path: Sequence[float] | None,
    start_index: int | None,
    terminal_index: int | None,
    terminal_confirmed: bool | None,
    exceedance_direction: str | None,
    evidence_refs: Sequence[str] | None,
    exceedance_direction_source_ref: str | None = None,
    base_structure_label_before_override: str | None = None,
) -> dict[str, Any]:
    """Audit Chapter 3's special corrective-base rule for a compacted pattern.

    The source says a compacted pattern that exceeds its own beginning before
    termination has an unequivocally corrective base Structure (:3), regardless
    of Pre-Constructive suggestions; reassessment must retain that base instead.
    The precise side/operator of the beginning-boundary comparison is an explicit
    input from the upstream compaction/structure evidence and must have its own
    source reference. This function never guesses that operator, creates
    compaction identity, or mutates a label. References are recorded but not
    independently resolved by this audit.
    """
    base = {
        "source_locator": dict(SPECIAL_CIRCUMSTANCE_LOCATOR),
        "authority": "NONCERTIFYING_SPECIAL_CIRCUMSTANCE_EVIDENCE_ONLY",
        "certifying": False,
        "structural_mutation_allowed": False,
        "canonical_override_applied": False,
        "provenance_status": "CALLER_REFERENCES_RECORDED_NOT_INDEPENDENTLY_VERIFIED",
    }
    if compacted_pattern_confirmed is False:
        return {**base, "status": "NOT_APPLICABLE_NOT_A_CONFIRMED_COMPACTED_PATTERN",
                "required_base_structure_label": None, "preconstructive_reassessment": "NOT_EVALUATED"}
    if compacted_pattern_confirmed is not True:
        return {**base, "status": "UNKNOWN_COMPACTION_IDENTITY_NOT_CONFIRMED",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD"}
    if (not isinstance(evidence_refs, Sequence) or isinstance(evidence_refs, (str, bytes))):
        refs = []
    else:
        refs = list(evidence_refs)
    if not refs or not all(isinstance(x, str) and x.strip() for x in refs):
        return {**base, "status": "UNKNOWN_COMPACTION_OR_STRUCTURE_EVIDENCE_REFERENCES_MISSING",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD"}
    side_ref = str(exceedance_direction_source_ref or "").strip()
    if not side_ref:
        return {**base, "status": "UNKNOWN_BEGINNING_BOUNDARY_DIRECTION_SOURCE_REFERENCE_MISSING",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "evidence_refs": refs}
    if pattern_start_price is None or start_index is None or terminal_index is None or price_path is None:
        return {**base, "status": "UNKNOWN_PATTERN_BOUNDARY_OR_PRICE_PATH_MISSING",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "evidence_refs": refs}
    try:
        if isinstance(pattern_start_price, bool):
            raise TypeError("boolean is not a price")
        if (not isinstance(start_index, Integral) or isinstance(start_index, bool) or
                not isinstance(terminal_index, Integral) or isinstance(terminal_index, bool)):
            raise TypeError("indices must be integer bar indices")
        if not isinstance(price_path, Sequence) or isinstance(price_path, (str, bytes)):
            raise TypeError("price_path must be an ordered numeric sequence")
        if any(isinstance(x, bool) for x in price_path):
            raise TypeError("boolean is not a price")
        start_price = float(pattern_start_price)
        values = [float(x) for x in price_path]
        a, b = int(start_index), int(terminal_index)
    except (TypeError, ValueError, OverflowError):
        return {**base, "status": "UNKNOWN_INVALID_BOUNDARY_OR_PRICE_INPUT",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "evidence_refs": refs}
    if (not math.isfinite(start_price) or not values or not all(math.isfinite(x) for x in values)
            or a < 0 or b <= a or b >= len(values)):
        return {**base, "status": "UNKNOWN_INVALID_BOUNDARY_OR_PRICE_WINDOW",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "evidence_refs": refs, "exceedance_direction_source_ref": side_ref}
    if not math.isclose(values[a], start_price, rel_tol=1e-12, abs_tol=1e-12):
        return {**base, "status": "UNKNOWN_START_PRICE_DOES_NOT_MATCH_SOURCE_PATH_AT_START_INDEX",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "pattern_start_price": start_price, "source_path_start_price": float(values[a]),
                "start_index": a, "evidence_refs": refs,
                "exceedance_direction_source_ref": side_ref}
    side = str(exceedance_direction or "").strip().upper()
    if side not in {"ABOVE", "BELOW"}:
        return {**base, "status": "UNKNOWN_BEGINNING_BOUNDARY_EXCEEDANCE_DIRECTION_NOT_SUPPLIED",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "evidence_refs": refs, "exceedance_direction_source_ref": side_ref}
    if terminal_confirmed is not True:
        return {**base, "status": "UNKNOWN_TERMINAL_NOT_CONFIRMED",
                "required_base_structure_label": None, "preconstructive_reassessment": "HELD",
                "pattern_start_price": start_price, "start_index": a, "terminal_index": b,
                "exceedance_direction": side, "exceedance_direction_source_ref": side_ref,
                "evidence_refs": refs}
    path_before_terminal = values[a:b]
    if side == "ABOVE":
        local = next((i for i, price in enumerate(path_before_terminal) if price > start_price), None)
    else:
        local = next((i for i, price in enumerate(path_before_terminal) if price < start_price), None)
    if local is None:
        return {**base, "status": "NO_SPECIAL_OVERRIDE_OBSERVED",
                "required_base_structure_label": None,
                "preconstructive_reassessment": "MAY_PROCEED_SUBJECT_TO_OTHER_GATES",
                "pattern_start_price": start_price, "start_index": a, "terminal_index": b,
                "exceedance_direction": side, "exceedance_direction_source_ref": side_ref,
                "evidence_refs": refs}
    exceedance_index = a + local
    return {**base, "status": "SOURCE_SPECIAL_CIRCUMSTANCE_TRIGGERED",
            "required_base_structure_label": ":3",
            "base_structure_label_before_override": _norm(base_structure_label_before_override)
                if base_structure_label_before_override else None,
            "preconstructive_reassessment": "SUPPRESS_REASSESSMENT_RETAIN_CORRECTIVE_BASE",
            "pattern_start_price": start_price, "start_index": a, "terminal_index": b,
            "exceedance_direction": side, "exceedance_direction_source_ref": side_ref,
            "first_exceedance_index": exceedance_index,
            "first_exceedance_price": float(values[exceedance_index]),
            "exceeded_before_terminal": True, "evidence_refs": refs,
            "reason": "COMPACTED_PATTERN_EXCEEDED_OWN_BEGINNING_BEFORE_TERMINATION; SOURCE_REQUIRES_BASE_STRUCTURE_3"}


def audit_adjacent_pattern_complexity(patterns: Sequence[Mapping[str, Any]] | None) -> dict[str, Any]:
    """Check the Chapter 3 adjacent-pattern complexity constraint without inferring levels.

    Chapter 3 Special Circumstances (physical PDF p.167, footer155) says adjacent
    patterns must never be more than one Complexity Level removed. Actual level
    assignment depends on Chapter 7 and is accepted only as explicit upstream
    evidence with a source reference. No missing level is imputed.
    """
    locator = {"physical_pdf_page":167, "printed_footer_counter":155,
               "source_pdf_sha256":SOURCE_PDF_SHA256,
               "section":"Chapter 3 Special Circumstances; adjacent pattern complexity"}
    base = {"source_locator":locator,"authority":"NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY",
            "canonical_selection":"NONE","structural_mutation_allowed":False,"certifying":False}
    if patterns is None:
        return {**base,"status":"NOT_SUPPLIED","pairs":[],"missing_dependency":"CHAPTER7_COMPLEXITY_LEVEL_EVIDENCE"}
    if not isinstance(patterns, Sequence) or isinstance(patterns,(str,bytes)) or len(patterns)<2:
        return {**base,"status":"UNKNOWN_INSUFFICIENT_ADJACENT_PATTERN_SET","pairs":[]}
    rows=[]
    for i, raw in enumerate(patterns):
        if not isinstance(raw,Mapping):
            return {**base,"status":"UNKNOWN_INVALID_PATTERN_ROW","pairs":[],"invalid_index":i}
        level=raw.get("complexity_level")
        ref=str(raw.get("complexity_source_ref") or raw.get("source_ref") or "").strip()
        if isinstance(level,bool) or not isinstance(level,int) or level<1 or not ref:
            rows.append({"index":i,"pattern_id":raw.get("pattern_id"),"complexity_level":None,
                         "source_ref":ref or None,"status":"UNKNOWN_COMPLEXITY_LEVEL_OR_PROVENANCE_MISSING"})
        else:
            rows.append({"index":i,"pattern_id":raw.get("pattern_id"),"complexity_level":level,
                         "source_ref":ref,"status":"READY"})
    pairs=[]
    for left,right in zip(rows,rows[1:]):
        if left["status"]!="READY" or right["status"]!="READY":
            pair_status="UNKNOWN"
            difference=None
        else:
            difference=abs(left["complexity_level"]-right["complexity_level"])
            pair_status="PASS" if difference<=1 else "SOURCE_EXPLICIT_VIOLATION"
        pairs.append({"left_pattern_id":left["pattern_id"],"right_pattern_id":right["pattern_id"],
                      "left_complexity_level":left["complexity_level"],"right_complexity_level":right["complexity_level"],
                      "absolute_level_difference":difference,"status":pair_status,
                      "evidence_refs":[left["source_ref"],right["source_ref"]]})
    statuses=[x["status"] for x in pairs]
    status="SOURCE_EXPLICIT_VIOLATION" if "SOURCE_EXPLICIT_VIOLATION" in statuses else "UNKNOWN" if "UNKNOWN" in statuses else "PASS"
    return {**base,"status":status,"patterns":rows,"pairs":pairs,
            "rule":"ABSOLUTE_ADJACENT_COMPLEXITY_LEVEL_DIFFERENCE_MUST_BE_LE_1",
            "chapter7_dependency":"COMPLEXITY_LEVELS_MUST_BE_ASSIGNED_UPSTREAM; THIS_AUDIT_DOES_NOT_ASSIGN_LEVELS"}

def isolate_patterns(waves: Sequence[Mapping[str, Any]], *, sequence_complete: bool = True, adjacent_pattern_complexity_evidence: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Return all source-consistent isolation candidates without choosing one.

    For each single-label L3/L5 terminal, begin three waves back and scan backward
    until an eligible single-label anchor is encountered. If its enclosed wave count
    is even, continue farther backward to the next eligible anchor and repeat until
    an odd candidate is found or the available sequence is exhausted. Multi-label
    waves are retained in trace and cannot serve as anchors/interior isolated members.
    """
    trace: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    if not isinstance(waves, Sequence) or isinstance(waves, (str, bytes)):
        return {"status": "INVALID_INPUT", "candidates": [], "trace": [], "authority": AUTHORITY}
    rows: list[dict[str, Any]] = []
    for i, raw in enumerate(waves):
        if not isinstance(raw, Mapping):
            return {"status": "INVALID_INPUT", "reason": f"wave[{i}] is not a mapping", "candidates": [], "trace": [], "authority": AUTHORITY}
        rows.append({
            "index": i, "wave_id": raw.get("wave_id", raw.get("id")), "labels": _labels(raw),
            "previously_circled": raw.get("previously_circled") is True,
            "compacted_pattern": raw.get("compacted_pattern") is True,
            "base_structure_label": _norm(raw.get("base_structure_label")) if raw.get("base_structure_label") else None,
        })
    for i in range(1, len(rows)):
        a = waves[i - 1].get("end_timestamp")
        b = waves[i].get("start_timestamp")
        if a is not None and b is not None and b < a:
            return {"status": "INVALID_CHRONOLOGY", "reason": f"wave[{i}] precedes wave[{i-1}]", "candidates": [], "trace": [], "authority": AUTHORITY}

    terminal_indices: list[int] = []
    for i, row in enumerate(rows):
        labs = row["labels"]
        if len(labs) == 1 and labs[0] in TERMINAL_LABELS:
            terminal_indices.append(i)
            trace.append({"phase": "FORWARD_TERMINAL_SCAN", "wave_index": i, "wave_id": row["wave_id"], "label": labs[0], "action": "CIRCLE_END"})
        elif len(labs) > 1 and set(labs).intersection(TERMINAL_LABELS):
            trace.append({"phase": "FORWARD_TERMINAL_SCAN", "wave_index": i, "action": "DEFER_MULTI_LABEL_TERMINAL", "labels": labs})

    for terminal in terminal_indices:
        # Dotted/compacted point interpretation is independent evidence and must
        # retain both branches; use the nearest such point encountered backwards.
        dotted = next((j for j in range(terminal - 1, -1, -1) if rows[j]["previously_circled"]), None)
        if dotted is not None:
            dotted_candidates = _dotted_boundary_candidates(rows, dotted, terminal)
            candidates.extend(dotted_candidates)
            trace.append({"phase": "DOTTED_BOUNDARY_ADJUDICATION", "terminal_index": terminal,
                          "dotted_index": dotted, "alternatives": deepcopy(dotted_candidates)})

        # Repeated backscan: initial third wave back, then continue beyond each
        # eligible anchor whenever the enclosed count is even. Every examined wave
        # and every qualifying anchor is retained for auditability.
        cursor = terminal - 3
        scan_rank = 0
        found_odd = False
        while cursor >= 0:
            labs = rows[cursor]["labels"]
            trace.append({"phase": "BACKWARD_ANCHOR_SCAN", "terminal_index": terminal,
                          "wave_index": cursor, "labels": labs, "scan_rank": scan_rank + 1})
            if len(labs) == 1 and labs[0] in START_LABELS:
                scan_rank += 1
                label = labs[0]
                candidate = _candidate(rows, cursor, terminal, label, scan_rank=scan_rank,
                                       scan_reason="INITIAL_THREE_BACKSTEP" if scan_rank == 1 else "CONTINUED_AFTER_EVEN_SPAN")
                candidates.append(candidate)
                trace.append({"phase": "BOUNDARY_EVALUATION", "terminal_index": terminal,
                              "candidate": deepcopy(candidate)})
                if candidate["status"] == "ODD_SPAN_CANDIDATE":
                    found_odd = True
                    trace.append({"phase": "BACKWARD_ANCHOR_SCAN", "terminal_index": terminal,
                                  "action": "ODD_SPAN_FOUND_STOP_BACKSCAN", "anchor_index": cursor})
                    break
                # Even span explicitly requires another backward search. A
                # multi-label interior is not an odd candidate and is retained;
                # continue searching farther back rather than promoting it.
            cursor -= 1
        if not found_odd:
            trace.append({"phase": "BACKWARD_ANCHOR_SCAN", "terminal_index": terminal,
                          "action": "NO_ODD_SPAN_FOUND_IN_AVAILABLE_HISTORY",
                          "eligible_anchors_examined": scan_rank,
                          "sequence_complete": sequence_complete})
            if scan_rank == 0:
                trace.append({"phase": "BACKWARD_ANCHOR_SCAN", "terminal_index": terminal,
                              "action": "NO_ELIGIBLE_ANCHOR_FOUND"})

    if not sequence_complete:
        for c in candidates:
            if c.get("status") in {"ODD_SPAN_CANDIDATE", "CANDIDATE", "BASE_STRUCTURE_INTEGRATION_CANDIDATE"}:
                c["status"] = "UNRESOLVED_INCOMPLETE_SEQUENCE"
    valid = [c for c in candidates if c.get("status") in {"ODD_SPAN_CANDIDATE", "CANDIDATE", "BASE_STRUCTURE_INTEGRATION_CANDIDATE"}]
    unresolved = [c for c in candidates if str(c.get("status", "")).startswith("UNRESOLVED")]
    status = "CANDIDATES_FOUND" if valid else ("UNRESOLVED" if candidates or unresolved else "NO_TERMINAL_LABEL_FOUND")
    return {
        "status": status, "engine_version": ENGINE_VERSION, "source_locator": dict(SOURCE_LOCATOR),
        "authority": AUTHORITY, "candidates": candidates, "trace": trace,
        "candidate_count": len(candidates), "canonical_selection": "NONE",
        "adjacent_pattern_complexity_audit": audit_adjacent_pattern_complexity(adjacent_pattern_complexity_evidence),
        "structural_mutation_allowed": False, "certification_authority": "NONE",
    }
