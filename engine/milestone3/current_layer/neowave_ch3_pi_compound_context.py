"""Source-pinned Position Indicator qualitative/compound context audit.

Implements explicit Chapter 3 relationship and context checks while preserving all
candidate labels. This module is deliberately non-certifying and never mutates a
Structure label, selects a canonical template, or grants structural authority.
"""
from __future__ import annotations

import math
import re
from copy import deepcopy
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-PI-COMPOUND-CONTEXT-1.1-SOURCE-PAGE-157-162-RECONCILED"
AUTHORITY = "NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY"
SOURCE_LOCATOR = {
    "chapter_relative_scan_pages": ["3-96", "3-101"],
    "physical_pdf_pages": [157, 162],
    "printed_footer_counters": [145, 150],
    "source_pdf_sha256": SOURCE_PDF_SHA256,
    "source_sections": ["Position Indicator Definitions and Sequences"],
    "locator_correction": "Prior physical pages 121-126 were incorrect and contained earlier Pre-Constructive Rules material.",
    "implementation_context_physical_pdf_pages": [154, 156],
    "implementation_context_footer_counters": [142, 144],
}

_TOKEN_RE = re.compile(r"(?P<label>x:c3|:sL3|:F3|:c3|:L3|:s5|:L5|:5|:3|(?<![A-Za-z])sL3|(?<![A-Za-z])F3|(?<![A-Za-z])c3|(?<![A-Za-z])L3|(?<![A-Za-z])s5|(?<![A-Za-z])L5|(?<![A-Za-z])5|\?)(?P<compacted>\*)?", re.IGNORECASE)


def _label(value: Any) -> str:
    s = str(value or "").strip()
    if s == "?":
        return "?"
    if s.lower() == "x:c3":
        return "x:c3"
    return s if s.startswith(":") else (":" + s if s else "")


def _read_indexed(mapping: Any, index: int) -> Any:
    if isinstance(mapping, Mapping):
        return mapping.get(str(index), mapping.get(index))
    if isinstance(mapping, (list, tuple)) and index < len(mapping):
        return mapping[index]
    return None


def _positive_number(value: Any) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) and x > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _rows_and_connectors(sequence: Sequence[Any] | str, evidence: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str], dict[str, Any] | None]:
    rows: list[dict[str, Any]] = []
    connectors = list(evidence.get("connectors") or [])
    parse_audit = None
    if isinstance(sequence, str):
        text = sequence.strip()
        matches = list(_TOKEN_RE.finditer(text))
        labels = []
        compacted_positions = []
        for index, m in enumerate(matches):
            raw = m.group("label")
            label = _label(raw)
            canonical = {":f3":":F3", ":c3":":c3", ":sl3":":sL3", ":l3":":L3",
                         ":s5":":s5", ":l5":":L5", ":5":":5", ":3":":3"}
            label = "x:c3" if label.lower() == "x:c3" else canonical.get(label.lower(), label)
            labels.append(label)
            if m.group("compacted"):
                compacted_positions.append(index)
        raw_ops = [text[a.end():b.start()].strip() for a, b in zip(matches, matches[1:])]
        bad = [op for op in raw_ops if op not in {"-", "++"}]
        if bad:
            parse_audit = {
                "status": "UNRESOLVED_SOURCE_SINGLE_PLUS_NOT_DEFINED" if "+" in bad else "UNRESOLVED_CONNECTOR",
                "unparsed_connectors": bad,
                "source": "Chapter 3 Position Indicator Directions; only '-' and '++' are defined",
            }
        else:
            connectors = raw_ops
        compacted_set = set(compacted_positions)
        rows = [{"label": x, "wave_id": None,
                 "compacted_pattern": i in compacted_set,
                 "base_structure_label": ":3" if i in compacted_set else None}
                for i, x in enumerate(labels)]
    else:
        for i, item in enumerate(sequence or []):
            if isinstance(item, Mapping):
                row = deepcopy(dict(item))
                candidate = row.get("positioned_label", row.get("label", row.get("structure_label", row.get("candidate_label"))))
                row["label"] = _label(candidate)
                row["base_structure_label"] = _label(row.get("base_structure_label")) if row.get("base_structure_label") else None
                rows.append(row)
            else:
                rows.append({"label": _label(item), "wave_id": None})
    return rows, connectors, parse_audit


def _add(checks: list[dict[str, Any]], rule: str, status: str, indices: Sequence[int] = (),
         note: str = "", *, details: Mapping[str, Any] | None = None) -> None:
    row = {
        "rule": rule,
        "status": status,
        "indices": list(indices),
        "note": note,
        "source_locator": dict(SOURCE_LOCATOR),
        "selection_authority": "NONE",
        "structural_mutation_allowed": False,
    }
    if details:
        row.update(deepcopy(dict(details)))
    checks.append(row)



def audit_xwave_three_position_exclusivity(candidates: Any) -> dict[str, Any]:
    """Audit the source rule that an x-wave occupies at most one of three sites.

    Chapter 3 names the only three candidate positions as the end of M0, the
    end of M2, or the center of M1. Once one location is explicitly confirmed,
    the other two possibilities are source-incompatible. This function records
    those exclusions but never deletes candidate annotations or selects a
    structural interpretation.
    """
    positions = ("END_M0", "CENTER_M1", "END_M2")
    source = "Rule 1 Pre-Constructive x-wave exclusivity paragraph; physical PDF pp.121-122; printed footer counters109-110"
    base = {"source_locator": source, "allowed_positions": list(positions),
            "candidate_only": True, "selected_position": None,
            "structural_mutation_allowed": False, "certifying": False}
    if candidates is None:
        return {**base, "status": "NOT_SUPPLIED", "candidates": [], "source_exclusions": []}
    if not isinstance(candidates, Sequence) or isinstance(candidates, (str, bytes)):
        return {**base, "status": "UNKNOWN_INVALID_CANDIDATE_SEQUENCE", "candidates": [], "source_exclusions": []}
    by_position: dict[str, dict[str, Any]] = {}
    for i, raw in enumerate(candidates):
        if not isinstance(raw, Mapping):
            return {**base, "status": "UNKNOWN_INVALID_CANDIDATE_ROW", "diagnostics": [f"index={i}"],
                    "candidates": [], "source_exclusions": []}
        position = str(raw.get("position") or "").strip().upper()
        status = str(raw.get("status") or "").strip().upper()
        ref = str(raw.get("evidence_ref") or raw.get("source_ref") or "").strip()
        if position not in positions or position in by_position:
            return {**base, "status": "UNKNOWN_INVALID_OR_DUPLICATE_POSITION", "diagnostics": [f"position={position}"],
                    "candidates": [], "source_exclusions": []}
        if status not in {"SUPPORTED", "CONFIRMED_PRESENT", "REJECTED", "CONFIRMED_ABSENT", "POSSIBLE", "UNKNOWN"}:
            return {**base, "status": "UNKNOWN_INVALID_CANDIDATE_STATUS", "diagnostics": [f"position={position}", f"status={status}"],
                    "candidates": [], "source_exclusions": []}
        if not ref:
            return {**base, "status": "UNKNOWN_CANDIDATE_EVIDENCE_REFERENCE_MISSING", "diagnostics": [f"position={position}"],
                    "candidates": [], "source_exclusions": []}
        by_position[position] = {"position": position, "status": status, "evidence_ref": ref}
    if set(by_position) != set(positions):
        return {**base, "status": "UNKNOWN_THREE_POSITION_SCOPE_INCOMPLETE",
                "missing_positions": [p for p in positions if p not in by_position],
                "candidates": list(by_position.values()), "source_exclusions": []}
    supported = [p for p in positions if by_position[p]["status"] in {"SUPPORTED", "CONFIRMED_PRESENT"}]
    rejected = [p for p in positions if by_position[p]["status"] in {"REJECTED", "CONFIRMED_ABSENT"}]
    possible = [p for p in positions if by_position[p]["status"] in {"POSSIBLE", "UNKNOWN"}]
    if len(supported) > 1:
        status = "SOURCE_EXPLICIT_CONFLICT_MULTIPLE_XWAVE_LOCATIONS_CONFIRMED"
        exclusions = []
    elif len(supported) == 1:
        chosen = supported[0]
        exclusions = [{"position": p, "status": "SOURCE_EXPLICITLY_EXCLUDED_ONCE_OTHER_POSITION_CONFIRMED",
                       "evidence_ref": by_position[p]["evidence_ref"], "selected": False}
                      for p in positions if p != chosen]
        status = "ONE_XWAVE_LOCATION_SUPPORTED_OTHER_TWO_SOURCE_EXCLUDED"
    elif len(rejected) == 3:
        exclusions = []
        status = "NO_XWAVE_LOCATION_SUPPORTED"
    else:
        exclusions = []
        status = "POSSIBLE_XWAVE_LOCATIONS_RETAINED_NO_CONFIRMED_LOCATION"
    return {**base, "status": status,
            "supported_positions": supported, "rejected_positions": rejected,
            "possible_or_unknown_positions": possible,
            "candidates": [by_position[p] for p in positions],
            "source_exclusions": exclusions,
            "rule": "XWAVE_CAN_OCCUR_AT_ONLY_ONE_OF_END_M0_END_M2_OR_CENTER_M1",
            "selection_policy": "NO_SELECTED_POSITION; SOURCE_EXCLUSIONS_ARE_DIAGNOSTIC_AND_DO_NOT_MUTATE_LABELS"}

def audit_pi_compound_context(sequence: Sequence[Any] | str,
                              evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Audit qualitative, compound and compaction-specific PI context.

    Accepted `sequence` entries may be strings or mappings with `label`, optional
    `wave_id`, `candidate_labels`, `base_structure_label`, `compacted_pattern`,
    and `compacted_group_summary`. `evidence` uses explicit per-index mappings;
    absent qualitative evidence remains unresolved rather than being inferred.
    """
    ev = dict(evidence or {})
    rows, connectors, parse_audit = _rows_and_connectors(sequence, ev)
    labels = [r.get("label", "") for r in rows]
    checks: list[dict[str, Any]] = []
    n = len(labels)

    if parse_audit:
        _add(checks, "PI_CONNECTOR_SOURCE_GRAMMAR", parse_audit["status"], (),
             "The source connector transcription cannot be normalized; source evidence is retained without substituting syntax.",
             details=parse_audit)
    elif connectors and len(connectors) != max(0, n - 1):
        _add(checks, "PI_CONNECTOR_ARITY", "UNRESOLVED_CONNECTOR_ARITY", (),
             "Connector count does not match the supplied label sequence; adjacency cannot be fully tested.")

    # The source explicitly requires both positioned and base labels to survive
    # compaction. A compacted group-level label, however, is a base Structure label.
    preserved_candidates = []
    for i, row in enumerate(rows):
        candidate_set = row.get("candidate_labels")
        preserved_candidates.append(deepcopy(candidate_set) if isinstance(candidate_set, (list, tuple)) else None)
        if row.get("compacted_pattern") is True:
            if not row.get("base_structure_label"):
                _add(checks, "PI_COMPACTION_BASE_LABEL_RETAINED", "UNRESOLVED_BASE_STRUCTURE_LABEL", [i],
                     "Compacted wave requires its base Structure label to remain separately represented; positioned label is not substituted.")
            else:
                _add(checks, "PI_COMPACTION_BASE_LABEL_RETAINED", "PASS", [i],
                     "Base Structure label and positioned label are retained as distinct evidence fields.",
                     details={"base_structure_label": row["base_structure_label"], "positioned_label": row["label"]})
        if row.get("compacted_group_summary") is True and row.get("label") not in {":3", ":5"}:
            _add(checks, "PI_COMPACTED_GROUP_USES_BASE_STRUCTURE", "SOURCE_EXPLICIT_VIOLATION", [i],
                 "A compacted polywave/higher correction is represented by its base Structure, not an alphabetic Position Indicator.")
        if row.get("compacted_group_summary") is True and row.get("label") in {":3", ":5"}:
            _add(checks, "PI_COMPACTED_GROUP_USES_BASE_STRUCTURE", "PASS", [i],
                 "Compacted group summary uses an unpositioned base Structure label.")

    # Preserve every question-mark placeholder. It is not a structure label and
    # represents omitted/unknown adjacent market action, not a zero-length wave.
    for i, label in enumerate(labels):
        if label == "?":
            _add(checks, "PI_UNKNOWN_NEIGHBOR_PLACEHOLDER_RETAINED", "PASS", [i],
                 "Question-mark context is retained as an unknown neighbor; no adjacent label is inferred.")

    # Connector spans define Standard-pattern context. A lone '+' is held above.
    spans: list[tuple[int, int]] = []
    start = 0
    if len(connectors) == max(0, n - 1):
        for i, op in enumerate(connectors):
            if op == "++":
                spans.append((start, i + 1))
                start = i + 1
        spans.append((start, n))
    else:
        spans = [(0, n)] if n else []

    sequence_complete = ev.get("sequence_context_complete") is True
    for pi, (lo, hi) in enumerate(spans):
        part = labels[lo:hi]
        for local, label in enumerate(part):
            idx = lo + local
            before_unknown = local > 0 and part[local - 1] == "?"
            after_unknown = local + 1 < len(part) and part[local + 1] == "?"
            at_start = local == 0
            at_end = local == len(part) - 1
            if label == ":c3" and (at_start or at_end):
                if before_unknown or after_unknown or not sequence_complete:
                    _add(checks, "PI_C3_SEQUENCE_BOUNDARY", "UNRESOLVED_NEIGHBORHOOD", [idx],
                         "c3 cannot start/end a sequence, but the supplied excerpt does not establish the full sequence boundary.",
                         details={"standard_pattern_index": pi})
                else:
                    _add(checks, "PI_C3_SEQUENCE_BOUNDARY", "SOURCE_EXPLICIT_VIOLATION", [idx],
                         "c3 cannot start or end a complete Standard pattern.", details={"standard_pattern_index": pi})
            if label == "x:c3" and (at_start or at_end):
                if before_unknown or after_unknown or not sequence_complete:
                    _add(checks, "PI_XC3_SEQUENCE_BOUNDARY", "UNRESOLVED_NEIGHBORHOOD", [idx],
                         "x:c3 cannot start/end a sequence; omitted neighboring Standard-pattern context remains unresolved.",
                         details={"standard_pattern_index": pi})
                else:
                    _add(checks, "PI_XC3_SEQUENCE_BOUNDARY", "SOURCE_EXPLICIT_VIOLATION", [idx],
                         "x:c3 cannot start or end a complete sequence.", details={"standard_pattern_index": pi})
            if label == ":F3":
                prev = part[local - 1] if local > 0 else None
                nxt = part[local + 1] if local + 1 < len(part) else None
                allowed = at_start or prev in {"?", "x:c3"} or (prev in {":5", ":s5", ":L5"} and nxt in {":5", ":s5", ":L5"})
                if not allowed:
                    _add(checks, "PI_F3_QUALIFIED_POSITION", "SOURCE_EXPLICIT_VIOLATION", [idx],
                         "F3 must start a series, follow x:c3, or lie between two five-type Structure labels.",
                         details={"standard_pattern_index": pi})
            if label == ":sL3":
                if nxt_if_any(part, local) != ":L3":
                    _add(checks, "PI_SL3_REQUIRES_IMMEDIATE_L3_PARTNER", "SOURCE_EXPLICIT_VIOLATION", [idx],
                         "sL3 must be immediately followed by L3.", details={"standard_pattern_index": pi})
                if at_start or at_end:
                    boundary_status = "UNRESOLVED_NEIGHBORHOOD" if not sequence_complete or before_unknown or after_unknown else "SOURCE_EXPLICIT_VIOLATION"
                    _add(checks, "PI_SL3_PATTERN_BOUNDARY", boundary_status, [idx],
                         "sL3 cannot begin/end an Elliott pattern; incomplete surrounding context remains unresolved.", details={"standard_pattern_index": pi})
                five = part[max(0, local - 3):min(len(part), local + 2)]
                if len(five) != 5 or any(not x.endswith("3") or x == "x:c3" for x in five):
                    _add(checks, "PI_SL3_FIVE_CORRECTIVE_LABEL_CONTEXT", "UNRESOLVED_NEIGHBORHOOD", [idx],
                         "sL3/L3 must occupy the final two positions of five consecutive corrective three labels.",
                         details={"standard_pattern_index": pi, "observed_window": five})
                else:
                    _add(checks, "PI_SL3_FIVE_CORRECTIVE_LABEL_CONTEXT", "PASS", [idx],
                         "Five consecutive corrective three labels are present with sL3 penultimate and L3 terminal.",
                         details={"standard_pattern_index": pi})
            if label == ":L3":
                ch5 = _read_indexed(ev.get("chapter5_essential_impulse_construction_passed_by_index"), idx)
                if ch5 is None:
                    ch5 = ev.get("chapter5_essential_impulse_construction_passed")
                if ch5 is True:
                    _add(checks, "PI_L3_TERMINAL_VS_TRIANGLE_DEPENDENCY", "ANNOTATION_ONLY", [idx],
                         "Chapter 5 essential impulse construction passes: Terminal is the source-directed candidate; no certification follows.",
                         details={"pattern_type_candidate": "TERMINAL"})
                elif ch5 is False:
                    _add(checks, "PI_L3_TERMINAL_VS_TRIANGLE_DEPENDENCY", "ANNOTATION_ONLY", [idx],
                         "Chapter 5 essential impulse construction does not pass: Triangle is the source-directed candidate; no certification follows.",
                         details={"pattern_type_candidate": "TRIANGLE"})
                else:
                    _add(checks, "PI_L3_TERMINAL_VS_TRIANGLE_DEPENDENCY", "UNRESOLVED_CHAPTER5_DEPENDENCY", [idx],
                         "L3 pattern type requires Chapter 5 Essential Impulse Construction Rules; that result was not supplied.")

    # One-way transformation rule: c3 may be promoted to x:c3 when the surrounding
    # sequence agrees; an x:c3 may never be demoted back to c3.
    transforms = ev.get("label_transformations") or []
    if isinstance(transforms, Sequence) and not isinstance(transforms, (str, bytes)):
        for j, item in enumerate(transforms):
            if not isinstance(item, Mapping):
                _add(checks, "PI_C3_XC3_TRANSFORMATION_DIRECTION", "UNRESOLVED_TRANSFORMATION_EVIDENCE", (),
                     "Transformation entry is not a mapping.", details={"transformation_index": j})
                continue
            before = _label(item.get("from_label")); after = _label(item.get("to_label"))
            if before == "x:c3" and after == ":c3":
                _add(checks, "PI_C3_XC3_TRANSFORMATION_DIRECTION", "SOURCE_EXPLICIT_VIOLATION", (),
                     "Source explicitly permits c3 to become x:c3; reverse promotion is not allowed.",
                     details={"transformation_index": j, "from_label": before, "to_label": after})
            elif before == ":c3" and after == "x:c3":
                support = item.get("surrounding_xwave_sequence_supported")
                status = "PASS" if support is True else "SOURCE_EXPLICIT_VIOLATION" if support is False else "UNRESOLVED_XWAVE_CONTEXT"
                _add(checks, "PI_C3_XC3_TRANSFORMATION_DIRECTION", status, (),
                     "c3-to-x:c3 is permitted only where surrounding Structure labels agree with an x-wave sequence.",
                     details={"transformation_index": j, "from_label": before, "to_label": after})

    # x:c3 complexity may not exceed either complete adjoining pattern. The source
    # says it is usually one level lower; that frequency statement is not a hard rule.
    x_before = ev.get("pattern_complexity_before_by_index")
    x_level = ev.get("xwave_complexity_by_index")
    x_after = ev.get("pattern_complexity_after_by_index")
    for i, label in enumerate(labels):
        if label != "x:c3":
            continue
        before = _positive_number(_read_indexed(x_before, i))
        xlev = _positive_number(_read_indexed(x_level, i))
        after = _positive_number(_read_indexed(x_after, i))
        if before is None or xlev is None or after is None:
            _add(checks, "PI_XC3_COMPLEXITY_NOT_HIGHER_THAN_ADJOINING_PATTERNS", "UNRESOLVED_COMPLEXITY_EVIDENCE", [i],
                 "Requires explicit complexity levels for the full patterns before/after x:c3 and the x-wave itself.")
        elif xlev > before or xlev > after:
            _add(checks, "PI_XC3_COMPLEXITY_NOT_HIGHER_THAN_ADJOINING_PATTERNS", "SOURCE_EXPLICIT_VIOLATION", [i],
                 "x:c3 complexity is higher than at least one complete adjoining pattern.",
                 details={"complexity_before": before, "xwave_complexity": xlev, "complexity_after": after})
        else:
            _add(checks, "PI_XC3_COMPLEXITY_NOT_HIGHER_THAN_ADJOINING_PATTERNS", "PASS", [i],
                 "x:c3 complexity does not exceed either adjoining complete pattern; usually-one-level-lower remains descriptive only.",
                 details={"complexity_before": before, "xwave_complexity": xlev, "complexity_after": after,
                          "typical_one_level_lower": (xlev == before - 1 and xlev == after - 1)})

    # Qualitative observations are explicit annotations, never numeric heuristics.
    large_move = ev.get("large_violent_move_after_by_index")
    group_first_multi = ev.get("group_first_wave_multiple_labels_by_index")
    last_leg = ev.get("last_leg_of_three_or_five_segment_pattern_by_index")
    question_connected: set[int] = set()
    for lo, hi in spans:
        for j in range(lo, hi):
            if labels[j] in {":c3", "x:c3"} and ((j > lo and labels[j - 1] == "?") or (j + 1 < hi and labels[j + 1] == "?")):
                question_connected.add(j)
                _add(checks, "PI_QUESTION_MARK_CONNECTED_LABEL_RETENTION", "PASS", [j],
                     "Do not eliminate a positioned Structure label connected to a question-mark placeholder; the neighboring market action is intentionally unresolved.")
    for i, label in enumerate(labels):
        if label not in {":c3", "x:c3"}:
            continue
        violent = _read_indexed(large_move, i)
        if violent is True and label == ":c3":
            _add(checks, "PI_C3_QUALITATIVE_FOLLOWING_MOVE", "QUALITATIVE_REVIEW_REQUIRED", [i],
                 "A large/violent move after c3 conflicts with the source's 'virtually never' qualitative expectation; review context, but do not automatically reject.")
        elif violent is True and label == "x:c3":
            _add(checks, "PI_XC3_NONLIMITING_TRIANGLE_NOTE", "ANNOTATION_ONLY", [i],
                 "Large/violent action after x:c3 is described as almost always wave-a of a Non-Limiting Triangle; this is a candidate note, not a classification.",
                 details={"candidate_note": "POSSIBLE_NON_LIMITING_TRIANGLE_WAVE_A"})
        elif violent is None:
            _add(checks, "PI_QUALITATIVE_FOLLOWING_MOVE_EVIDENCE", "UNRESOLVED_QUALITATIVE_EVIDENCE", [i],
                 "No explicit large/violent following-move assessment was supplied; no ATR or volatility proxy is substituted.")
        for key, mapping in (("FIRST_WAVE_OF_GROUP_MULTIPLE_LABELS", group_first_multi),
                             ("LAST_LEG_OF_3_OR_5_PATTERN", last_leg)):
            flag = _read_indexed(mapping, i)
            if flag is True and i in question_connected:
                _add(checks, "PI_C3_XC3_CANDIDATE_EXCLUSION_EVIDENCE", "SUPPRESSED_BY_QUESTION_MARK_RETENTION_RULE", [i],
                     f"Potential {key.lower().replace('_', ' ')} exclusion is held because the positioned label is connected to '?', which the source says not to eliminate.",
                     details={"context": key, "candidate_label": label})
            elif flag is True:
                _add(checks, "PI_C3_XC3_CANDIDATE_EXCLUSION_EVIDENCE", "CANDIDATE_ELIMINATION_EVIDENCE_ONLY", [i],
                     f"Source identifies {label} as eliminable in this {key.lower().replace('_', ' ')} context; this audit records the evidence but does not prune labels.",
                     details={"context": key, "candidate_label": label})
            elif flag is None:
                _add(checks, "PI_C3_XC3_CANDIDATE_EXCLUSION_CONTEXT", "UNRESOLVED_NEIGHBORHOOD", [i],
                     f"Whether {label} is a first group wave with multiple labels or the final leg of a three/five-wave pattern was not supplied.",
                     details={"context": key})

    # Adjacent F3s: the second begins a smaller pattern, but connection is deferred
    # until at least three preceding monowaves form its polywave evidence.
    f3_indices = [i for i, label in enumerate(labels) if label == ":F3"]
    for first, second in zip(f3_indices, f3_indices[1:]):
        if connectors and len(connectors) == max(0, n - 1):
            if any(op == "++" for op in connectors[first:second]):
                continue
        _add(checks, "PI_ADJACENT_F3_STARTS_DISTINCT_SMALLER_PATTERN", "ANNOTATION_ONLY", [first, second],
             "Second adjacent F3 begins a smaller-magnitude pattern; circle both starts and defer connecting them until the second F3 has a three-or-more-monowave polywave.")
        count = _read_indexed(ev.get("polywave_member_count_after_f3_by_index"), second)
        try:
            count = int(count) if count is not None else None
        except (TypeError, ValueError, OverflowError):
            count = None
        if count is not None and count >= 3:
            _add(checks, "PI_SECOND_F3_POLYWAVE_DEVELOPMENT", "PASS", [second],
                 "At least three monowaves are explicitly assigned to the second F3's developing polywave.",
                 details={"polywave_member_count": count})
        elif count is not None:
            _add(checks, "PI_SECOND_F3_POLYWAVE_DEVELOPMENT", "WAIT_FOR_POLYWAVE_DEVELOPMENT", [second],
                 "Second F3 cannot yet be connected to the preceding F3; polywave has fewer than three monowaves.",
                 details={"polywave_member_count": count})
        else:
            _add(checks, "PI_SECOND_F3_POLYWAVE_DEVELOPMENT", "UNRESOLVED_POLYWAVE_CONTEXT", [second],
                 "The second F3's polywave member count is not supplied; connection remains deferred.")

    # :s5 operates like :L5 without the ordinary L5 reversal confirmation.
    for i, label in enumerate(labels):
        if label == ":s5":
            _add(checks, "PI_S5_NO_L5_REVERSAL_CONFIRMATION_REQUIREMENT", "ANNOTATION_ONLY", [i],
                 "s5 may function like L5 without the reversal action normally required to confirm L5.")
        if label == ":L5":
            degree_marks = _read_indexed(ev.get("simultaneous_degree_terminations_by_index"), i)
            if isinstance(degree_marks, (list, tuple)):
                _add(checks, "PI_L5_SIMULTANEOUS_HIGHER_DEGREE_TERMINATIONS", "ANNOTATION_ONLY", [i],
                     "Retain all explicitly supplied degree terminations: one L5 may terminate multiple successively larger-degree patterns.",
                     details={"degree_terminations": list(degree_marks)})
            else:
                _add(checks, "PI_L5_SIMULTANEOUS_HIGHER_DEGREE_TERMINATIONS", "UNRESOLVED_DEGREE_CONTEXT", [i],
                     "No degree-termination annotations were supplied; simultaneous termination across degrees is not inferred.")

    # A potential x-wave may occupy only one of the three source-stated positions.
    # Keep every branch in the trace; confirmed evidence at one site makes the
    # other two source-incompatible but does not mutate the downstream label list.
    xwave_exclusivity = audit_xwave_three_position_exclusivity(ev.get("xwave_placement_candidates"))
    if xwave_exclusivity["status"] == "ONE_XWAVE_LOCATION_SUPPORTED_OTHER_TWO_SOURCE_EXCLUDED":
        _add(checks, "PI_XWAVE_ONLY_ONE_OF_THREE_SOURCE_POSITIONS", "SOURCE_EXPLICIT_EXCLUSION_EVIDENCE", (),
             "One x-wave position is explicitly supported; the other two source-defined locations are incompatible. Candidate annotations are retained for audit and are not deleted.",
             details={"supported_positions": xwave_exclusivity.get("supported_positions"),
                      "source_exclusions": xwave_exclusivity.get("source_exclusions")})
    elif xwave_exclusivity["status"] == "SOURCE_EXPLICIT_CONFLICT_MULTIPLE_XWAVE_LOCATIONS_CONFIRMED":
        _add(checks, "PI_XWAVE_ONLY_ONE_OF_THREE_SOURCE_POSITIONS", "SOURCE_EXPLICIT_VIOLATION", (),
             "More than one of the three mutually exclusive x-wave locations is marked confirmed.",
             details={"supported_positions": xwave_exclusivity.get("supported_positions")})
    elif xwave_exclusivity["status"].startswith("UNKNOWN"):
        _add(checks, "PI_XWAVE_ONLY_ONE_OF_THREE_SOURCE_POSITIONS", xwave_exclusivity["status"], (),
             "Three-position x-wave adjudication is incomplete or its provenance is insufficient.",
             details={"missing_positions": xwave_exclusivity.get("missing_positions"),
                      "diagnostics": xwave_exclusivity.get("diagnostics")})
    elif xwave_exclusivity["status"] == "POSSIBLE_XWAVE_LOCATIONS_RETAINED_NO_CONFIRMED_LOCATION":
        _add(checks, "PI_XWAVE_ONLY_ONE_OF_THREE_SOURCE_POSITIONS", "CANDIDATE_BRANCHES_RETAINED", (),
             "No x-wave location is confirmed; competing positions remain open.")

    # Source pages 157-162 use only '-' and '++' in the enumerated sequence examples.
    # The two formerly cited single-plus examples were not present on those pages;
    # they were bad inherited transcriptions and must not be treated as source conflicts.

    violations = [x for x in checks if x["status"] == "SOURCE_EXPLICIT_VIOLATION"]
    unresolved = [x for x in checks if x["status"].startswith("UNRESOLVED") or x["status"] == "WAIT_FOR_POLYWAVE_DEVELOPMENT"]
    return {
        "engine": ENGINE_VERSION,
        "source_sha256": SOURCE_PDF_SHA256,
        "source_locator": dict(SOURCE_LOCATOR),
        "status": "SOURCE_EXPLICIT_VIOLATION" if violations else "UNRESOLVED" if unresolved else "CONTEXT_AUDIT_EXECUTED_NO_EXPLICIT_VIOLATION",
        "labels": labels,
        "standard_pattern_spans": [list(x) for x in spans],
        "checks": checks,
        "xwave_three_position_exclusivity": xwave_exclusivity,
        "check_count": len(checks),
        "violation_count": len(violations),
        "unresolved_count": len(unresolved),
        "candidate_labels_preserved": True,
        "candidate_label_sets_preserved": preserved_candidates,
        "base_and_positioned_label_planes_separate": True,
        "source_single_plus_conflict_held": False,
        "source_connector_grammar": {"accepted": ["-", "++"], "single_plus_source_conflict": False, "source_locator": dict(SOURCE_LOCATOR)},
        "structural_mutation_allowed": False,
        "certification_authority": "NONE",
        "authority": AUTHORITY,
    }


def nxt_if_any(values: Sequence[str], index: int) -> str | None:
    return values[index + 1] if index + 1 < len(values) else None
