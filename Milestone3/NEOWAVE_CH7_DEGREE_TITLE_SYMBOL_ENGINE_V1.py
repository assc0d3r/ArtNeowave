#!/usr/bin/env python3
"""Source-defined Chapter 7 Degree-title/symbol registry and same-Degree checks.

The registry is transcribed from Figure 7-8 (chapter-relative 7-22, physical PDF 282)
and the title hierarchy from the preceding Degree Titles figure (chapter-relative 7-20,
physical PDF 280).  This module is evidence-only: it does not select a canonical
count, mutate labels, or grant/veto final lock.

Degree title assignment is a chart/frame-of-reference annotation chosen by the
analyst (the source explicitly says the title is basically up to the user).
This module validates the annotation's content binding and checks it against
the source registry; it does not invent titles from elapsed time, timeframe, or
complexity alone.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from copy import deepcopy
from datetime import datetime
from typing import Any, Mapping, Optional, Sequence

ENGINE = "CH7-DEGREE-TITLE-SYMBOL-1.1-SOURCE-EXACT-FIGURE-7-8-SAME-DEGREE-CHECKS"
SCHEMA = "NEOWAVE_CH7_DEGREE_ASSESSMENT_V2"
SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
SOURCE = {
    "source_pdf_sha256": SOURCE_SHA256,
    "coordinate_system": {"chapter_relative_formula": "7-{physical_pdf_page-260}",
                          "document_footer_formula": "000{physical_pdf_page-12}",
                          "physical_pdf_page": "ONE_BASED_INDEX_IN_PINNED_513_PAGE_PDF"},
    "more_on_degree": {"chapter_relative_pages": "7-18..7-19", "physical_pdf_pages": [278, 279],
                       "document_footer_folios": ["000266", "000267"]},
    "title_hierarchy": {"chapter_relative_page": "7-20", "physical_pdf_page": 280, "document_footer_folio": "000268"},
    "degree_symbolizing_explanation": {"chapter_relative_page": "7-21", "physical_pdf_page": 281, "document_footer_folio": "000269"},
    "symbol_registry": {"figure": "7-8", "chapter_relative_page": "7-22", "physical_pdf_page": 282,
                        "document_footer_folio": "000270", "visual_review": "FULL_PAGE_IMAGE_READ_FROM_PINNED_SOURCE_FIGURE"},
    "same_degree_rules": {"chapter_relative_pages": "7-22..7-23", "physical_pdf_pages": [282, 283],
                          "document_footer_folios": ["000270", "000271"]},
    "compaction_degree_increment": {"chapter_relative_page": "7-23", "physical_pdf_page": 283, "document_footer_folio": "000271"},
    "related_similarity_balance_source": {"chapter": 4, "chapter_relative_pages": "4-3..4-4",
                                           "physical_pdf_pages": [174, 175], "document_footer_folios": ["000162", "000163"],
                                           "mapping_status": "CONFIRMED_CORRECT"},
}

# The source title ladder is printed from smallest at the top to largest at the
# bottom. Rank 0 is therefore Sub-Micro; rank 10 is Grand Supercycle.
# Each row describes the exact symbol *family* used for Progress Labels.
DEGREE_REGISTRY = (
    {"degree_rank": 0, "degree_title": "Sub-Micro", "abbreviation": "SMc", "author_addition": True,
     "impulsive": {"tokens": [".i", ".ii", ".iii", ".iv", ".v"], "wrapper": "NONE", "prefix": "", "suffix": ""},
     "corrective": {"tokens": [".a", ".b", ".c"], "wrapper": "NONE", "prefix": "", "suffix": ""}},
    {"degree_rank": 1, "degree_title": "Micro", "abbreviation": "Mc", "author_addition": True,
     "impulsive": {"tokens": [".1", ".2", ".3", ".4", ".5"], "wrapper": "NONE", "prefix": "", "suffix": ""},
     "corrective": {"tokens": [".A", ".B", ".C"], "wrapper": "NONE", "prefix": "", "suffix": ""}},
    {"degree_rank": 2, "degree_title": "Sub-Minuette", "abbreviation": "SM", "author_addition": False,
     "impulsive": {"tokens": ["i", "ii", "iii", "iv", "v"], "wrapper": "NONE", "prefix": "", "suffix": ""},
     "corrective": {"tokens": ["a", "b", "c"], "wrapper": "NONE", "prefix": "", "suffix": ""}},
    {"degree_rank": 3, "degree_title": "Minuette", "abbreviation": "Mnut", "author_addition": False,
     "impulsive": {"tokens": ["1", "2", "3", "4", "5"], "wrapper": "NONE", "prefix": "", "suffix": ""},
     "corrective": {"tokens": ["A", "B", "C"], "wrapper": "NONE", "prefix": "", "suffix": ""}},
    {"degree_rank": 4, "degree_title": "Minute", "abbreviation": "Mnt.", "author_addition": False,
     "impulsive": {"tokens": ["(i)", "(ii)", "(iii)", "(iv)", "(v)"], "wrapper": "PARENTHESES", "prefix": "(", "suffix": ")"},
     "corrective": {"tokens": ["(a)", "(b)", "(c)"], "wrapper": "PARENTHESES", "prefix": "(", "suffix": ")"}},
    {"degree_rank": 5, "degree_title": "Minor", "abbreviation": "Mnr.", "author_addition": False,
     "impulsive": {"tokens": ["(1)", "(2)", "(3)", "(4)", "(5)"], "wrapper": "PARENTHESES", "prefix": "(", "suffix": ")"},
     "corrective": {"tokens": ["(A)", "(B)", "(C)"], "wrapper": "PARENTHESES", "prefix": "(", "suffix": ")"}},
    {"degree_rank": 6, "degree_title": "Intermediate", "abbreviation": "In", "author_addition": False,
     "impulsive": {"tokens": ["CIRCLE(i)", "CIRCLE(ii)", "CIRCLE(iii)", "CIRCLE(iv)", "CIRCLE(v)"], "wrapper": "CIRCLE", "prefix": "CIRCLE(", "suffix": ")"},
     "corrective": {"tokens": ["CIRCLE(a)", "CIRCLE(b)", "CIRCLE(c)"], "wrapper": "CIRCLE", "prefix": "CIRCLE(", "suffix": ")"}},
    {"degree_rank": 7, "degree_title": "Primary", "abbreviation": "P", "author_addition": False,
     "impulsive": {"tokens": ["CIRCLE(1)", "CIRCLE(2)", "CIRCLE(3)", "CIRCLE(4)", "CIRCLE(5)"], "wrapper": "CIRCLE", "prefix": "CIRCLE(", "suffix": ")"},
     "corrective": {"tokens": ["CIRCLE(A)", "CIRCLE(B)", "CIRCLE(C)"], "wrapper": "CIRCLE", "prefix": "CIRCLE(", "suffix": ")"}},
    {"degree_rank": 8, "degree_title": "Cycle", "abbreviation": "C", "author_addition": False,
     "impulsive": {"tokens": ["[I]", "[II]", "[III]", "[IV]", "[V]"], "wrapper": "SQUARE_BRACKETS", "prefix": "[", "suffix": "]"},
     "corrective": {"tokens": ["[a]", "[b]", "[c]"], "wrapper": "SQUARE_BRACKETS", "prefix": "[", "suffix": "]"}},
    {"degree_rank": 9, "degree_title": "Supercycle", "abbreviation": "SC", "author_addition": False,
     "impulsive": {"tokens": ["[1]", "[2]", "[3]", "[4]", "[5]"], "wrapper": "SQUARE_BRACKETS", "prefix": "[", "suffix": "]"},
     "corrective": {"tokens": ["[A]", "[B]", "[C]"], "wrapper": "SQUARE_BRACKETS", "prefix": "[", "suffix": "]"}},
    {"degree_rank": 10, "degree_title": "Grand Supercycle", "abbreviation": "GSC", "author_addition": False,
     "impulsive": {"tokens": ["BOX(i)", "BOX(ii)", "BOX(iii)", "BOX(iv)", "BOX(v)"], "wrapper": "BOX", "prefix": "BOX(", "suffix": ")"},
     "corrective": {"tokens": ["BOX(a)", "BOX(b)", "BOX(c)"], "wrapper": "BOX", "prefix": "BOX(", "suffix": ")"}},
)

_REGISTRY_BY_TITLE = {row["degree_title"].casefold(): row for row in DEGREE_REGISTRY}
_REGISTRY_BY_ABBR = {row["abbreviation"].casefold(): row for row in DEGREE_REGISTRY}
_TITLE_ALIASES = {"sub micro": "Sub-Micro", "submicro": "Sub-Micro", "sub minuette": "Sub-Minuette",
                  "subminuette": "Sub-Minuette", "grand-supercycle": "Grand Supercycle"}

EVIDENCE_REF_SCHEMA = "NEOWAVE_CH4_EVIDENCE_REF_V1"
EVIDENCE_ASSURANCE = "CONTENT_BOUND_SHA256_ONLY_NOT_PROVIDER_AUTHENTICATED"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=str).encode("utf-8")


def _sha(value: Any) -> str:
    return hashlib.sha256(_canon(value)).hexdigest()


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _aware_seconds(value: Any) -> Optional[float]:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.timestamp()


def _ratio(a: float, b: float) -> float:
    return min(a, b) / max(a, b)


def _title_row(title: Any) -> Optional[dict[str, Any]]:
    if not isinstance(title, str) or not title.strip():
        return None
    key = title.strip().casefold()
    canonical = _TITLE_ALIASES.get(key, title.strip())
    return _REGISTRY_BY_TITLE.get(canonical.casefold()) or _REGISTRY_BY_ABBR.get(key)


def registry_payload() -> dict[str, Any]:
    # Figure 7-20's title pyramid is smallest-to-largest from apex to base.
    # Figure 7-8's symbol table is separately printed largest-to-smallest.
    # Keep both display orders explicit; do not use one to infer the other.
    smallest_to_largest = deepcopy(list(DEGREE_REGISTRY))
    largest_to_smallest = deepcopy(list(reversed(DEGREE_REGISTRY)))
    return {"engine": ENGINE, "schema": "NEOWAVE_CH7_DEGREE_TITLE_SYMBOL_REGISTRY_V3",
            "source": deepcopy(SOURCE),
            "titles_smallest_to_largest": smallest_to_largest,
            "title_hierarchy_figure_source_order_smallest_to_largest": [x["degree_title"] for x in smallest_to_largest],
            "symbol_figure_source_order_largest_to_smallest": largest_to_smallest,
            "title_count": len(DEGREE_REGISTRY),
            "symbol_sequence_count": 2 * len(DEGREE_REGISTRY),
            "author_additions": [r["degree_title"] for r in DEGREE_REGISTRY if r["author_addition"]],
            "title_assignment_policy": "ANALYST_SELECTED_FRAME_OF_REFERENCE; NOT_INFERRED_FROM_TIMEFRAME_OR_COMPLEXITY; SOURCE_SUGGESTS_SUB_MINUETTE_FOR_MONOWAVES_ON_SMALLEST_CHART_AS_INITIAL_FRAME",
            "degree_symbol_definition": "PROGRESS_LABEL_POSITION_AND_DEGREE_TITLE_SIMULTANEOUSLY_REPRESENTED",
            "complexity_scope": "TITLE_RELATIVELY_DESCRIBES_PRICE_TIME_PARAMETERS_AND_INTRICACY_RELATIVE_TO_ONE_LARGER_AND_ONE_SMALLER_DEGREE",
            "figure_7_8_abbreviation_aliases": {"Mnr": "Minor", "Mnr.": "Minor", "Mnt": "Minute", "Mnt.": "Minute"}}


def symbol_for(degree_title: str, progress_type: str, position: Any) -> dict[str, Any]:
    row = _title_row(degree_title)
    kind = str(progress_type or "").strip().upper()
    if row is None:
        return {"status": "UNTESTABLE", "reason": "DEGREE_TITLE_NOT_IN_SOURCE_REGISTRY"}
    if kind not in {"IMPULSIVE", "CORRECTIVE"}:
        return {"status": "UNTESTABLE", "reason": "PROGRESS_TYPE_MUST_BE_IMPULSIVE_OR_CORRECTIVE"}
    seq = row["impulsive" if kind == "IMPULSIVE" else "corrective"]["tokens"]
    raw = str(position).strip()
    # Position is a semantic sequence index or canonical source token. It must
    # resolve without guessing between Arabic/Roman/letter progress labels.
    aliases = {str(i + 1): i for i in range(5)} if kind == "IMPULSIVE" else {x: i for i, x in enumerate(("A", "B", "C"))}
    if kind == "CORRECTIVE":
        aliases.update({x.lower(): i for i, x in enumerate(("A", "B", "C"))})
    index = aliases.get(raw)
    if index is None:
        # Accept exact source token only when the title's notation sequence
        # makes the mapping unambiguous.
        normalized = raw.replace(" ", "")
        exact = [i for i, token in enumerate(seq) if token == normalized]
        if len(exact) == 1:
            index = exact[0]
    if index is None or index >= len(seq):
        return {"status": "UNTESTABLE", "reason": "PROGRESS_POSITION_OUTSIDE_FIGURE_7_8_SEQUENCE",
                "degree_title": row["degree_title"], "progress_type": kind, "position": raw}
    return {"status": "PASS", "degree_title": row["degree_title"], "degree_rank": row["degree_rank"],
            "progress_type": kind, "position_index": index + 1, "source_symbol": seq[index],
            "wrapper": row[kind.lower()]["wrapper"], "registry_abbreviation": row["abbreviation"],
            "source": deepcopy(SOURCE["symbol_registry"])}


def _valid_evidence_ref(ref: Any, *, candidate_id: str, wave_id: str, source_sha256: str,
                        expected_schema: str, expected_fields: Mapping[str, Any]) -> tuple[bool, str]:
    if not isinstance(ref, Mapping) or ref.get("schema") != EVIDENCE_REF_SCHEMA:
        return False, "CONTENT_BOUND_EVIDENCE_REF_SCHEMA_MISSING"
    if ref.get("assurance") != EVIDENCE_ASSURANCE:
        return False, "CONTENT_BOUND_EVIDENCE_ASSURANCE_MISMATCH"
    if str(ref.get("candidate_id")) != str(candidate_id) or str(ref.get("record_id")) != str(wave_id):
        return False, "CONTENT_BOUND_EVIDENCE_IDENTITY_MISMATCH"
    if ref.get("source_sha256") != source_sha256 or not isinstance(source_sha256, str) or not _HEX64.fullmatch(source_sha256):
        return False, "CONTENT_BOUND_EVIDENCE_SOURCE_LEDGER_HASH_MISMATCH"
    upstream = ref.get("upstream_reference")
    if not isinstance(upstream, Mapping) or upstream.get("schema") != expected_schema:
        return False, "CONTENT_BOUND_EVIDENCE_UPSTREAM_SCHEMA_MISMATCH"
    if any(upstream.get(k) != v for k, v in expected_fields.items()):
        return False, "CONTENT_BOUND_EVIDENCE_UPSTREAM_FIELDS_MISMATCH"
    if ref.get("evidence_sha256") != _sha(upstream):
        return False, "CONTENT_BOUND_EVIDENCE_HASH_MISMATCH"
    locator = ref.get("locator")
    if not isinstance(locator, Mapping) or not locator.get("kind") or not (locator.get("id") or locator.get("path") or locator.get("page")):
        return False, "CONTENT_BOUND_EVIDENCE_LOCATOR_MISSING"
    return True, "CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED"


def build_title_assignment_ref(candidate_id: str, wave_id: str, wave_ledger_sha256: str,
                               degree_title: str, progress_type: str, position: str,
                               segment_role: Optional[str] = None) -> dict[str, Any]:
    """Test/ingress helper; output is content-bound, not a signature."""
    symbol = symbol_for(degree_title, progress_type, position)
    upstream = {"schema": "NEOWAVE_DEGREE_TITLE_ASSIGNMENT_V1", "candidate_id": candidate_id,
                "wave_id": wave_id, "degree_title": degree_title, "progress_type": progress_type.upper(),
                "position": str(position), "degree_symbol": symbol.get("source_symbol"),
                "segment_role": segment_role}
    return {"schema": EVIDENCE_REF_SCHEMA, "assurance": EVIDENCE_ASSURANCE,
            "candidate_id": candidate_id, "record_id": wave_id,
            "source_sha256": wave_ledger_sha256, "evidence_sha256": _sha(upstream),
            "upstream_reference": upstream,
            "locator": {"kind": "CH3_SEALED_WAVE_LEDGER_CHART_ANNOTATION", "id": wave_id}}


def _verified_wave_metrics(wave: Mapping[str, Any]) -> tuple[Optional[dict[str, float]], Optional[str]]:
    start, end = wave.get("start"), wave.get("end")
    if not isinstance(start, Mapping) or not isinstance(end, Mapping):
        return None, "SOURCE_WAVE_ENDPOINTS_MISSING"
    if any(not _is_num(x.get("price")) for x in (start, end)):
        return None, "SOURCE_WAVE_ENDPOINT_PRICE_MISSING_OR_INVALID"
    st, et = _aware_seconds(start.get("timestamp")), _aware_seconds(end.get("timestamp"))
    if st is None or et is None:
        return None, "SOURCE_WAVE_ENDPOINT_TIME_MISSING_OR_NAIVE"
    if et <= st:
        return None, "SOURCE_WAVE_NOT_CHRONOLOGICAL"
    if not start.get("pivot_id") or not end.get("pivot_id") or not start.get("source_ref") or not end.get("source_ref"):
        return None, "SOURCE_WAVE_ENDPOINT_PIVOT_OR_REFERENCE_MISSING"
    span = abs(float(end["price"]) - float(start["price"]))
    duration = et - st
    if span <= 0 or duration <= 0:
        return None, "SOURCE_WAVE_PRICE_OR_TIME_SPAN_NOT_POSITIVE"
    return {"price_span": span, "duration_seconds": duration}, None


def _triple_x_exception(left: Mapping[str, Any], right: Mapping[str, Any], family: str,
                        labels_by_id: Mapping[str, str]) -> bool:
    if str(family).strip().upper().replace(" ", "_") not in {"TRIPLE", "TRIPLE_COMBINATION", "TRIPLE_THREE", "TRIPLE_COMBINATION_CORRECTION"}:
        return False
    roles = {str(left.get("segment_role", "")).upper(), str(right.get("segment_role", "")).upper()}
    if "TRIPLE_CENTER_COMPONENT" not in roles:
        return False
    x_roles = {"X_WAVE_BEFORE", "X_WAVE_AFTER"}
    if not roles.intersection(x_roles):
        return False
    for row in (left, right):
        role = str(row.get("segment_role", "")).upper()
        if role in x_roles:
            label = labels_by_id.get(str(row.get("wave_id")), "")
            if label.strip().upper() not in {"X", ":X", "X-WAVE", "X_WAVE"}:
                return False
    return True


def assess_same_degree(degree_evidence: Any, *, candidate_id: str,
                       expected_wave_ids: Sequence[str], structure_labels: Sequence[str],
                       verified_source_waves: Sequence[Mapping[str, Any]],
                       complexity_segment_audit: Sequence[Mapping[str, Any]],
                       wave_ledger_sha256: str, structure_series_name: str) -> dict[str, Any]:
    """Assess exact title agreement, adjacent price/time similarity and complexity.

    `verified_source_waves` and `complexity_segment_audit` must come from the
    already independently validated CH3/CH4/CH5/CH6 recursive-complexity result.
    Caller-provided prices, durations, ratios, complexity scalars and PASS flags
    are ignored; measurements are recomputed from the sealed wave endpoints.
    """
    out: dict[str, Any] = {
        "engine": ENGINE, "schema": SCHEMA, "status": "UNTESTABLE",
        "source": deepcopy(SOURCE), "candidate_id": candidate_id,
        "same_degree_supported": False, "same_degree_proven": False,
        "title_registry": registry_payload(), "segments": [], "adjacent_pairs": [],
        "errors": [], "holds": [], "caller_assertions_ignored": {},
        "conclusion": "UNTESTABLE", "authority": "NON_GATING_DIAGNOSTIC_ONLY",
        "assurance": "CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED",
    }
    if not isinstance(degree_evidence, Mapping) or not isinstance(degree_evidence.get("segments"), list):
        out["holds"].append("DEGREE_TITLE_ASSIGNMENT_LEDGER_MISSING")
        return out
    rows = degree_evidence["segments"]
    expected = [str(x) for x in expected_wave_ids]
    labels = [str(x) for x in structure_labels]
    if len(expected) not in (3, 5) or len(labels) != len(expected):
        out["holds"].append("EXACT_COMPLETED_CH4_3_OR_5_SEGMENT_IDENTITY_REQUIRED")
        return out
    if len(rows) != len(expected):
        out["errors"].append("DEGREE_ASSIGNMENT_ROW_COUNT_MISMATCH")
        out["status"] = "FAIL"
        return out
    if len({str(r.get("wave_id")) for r in rows if isinstance(r, Mapping)}) != len(rows):
        out["errors"].append("DUPLICATE_OR_MALFORMED_DEGREE_ASSIGNMENT_WAVE_IDS")
    if any(not isinstance(r, Mapping) for r in rows):
        out["errors"].append("MALFORMED_DEGREE_ASSIGNMENT_ROW")
    if out["errors"]:
        out["status"] = "FAIL"
        return out
    got = [str(r.get("wave_id")) for r in rows]
    if got != expected:
        out["errors"].append("DEGREE_ASSIGNMENTS_DO_NOT_MATCH_EXACT_ORDERED_CH4_WAVE_IDS")
        out["status"] = "FAIL"
        return out

    wave_map = {str(w.get("wave_id", w.get("id"))): w for w in verified_source_waves if isinstance(w, Mapping)}
    audit_map = {str(x.get("wave_id")): x for x in complexity_segment_audit if isinstance(x, Mapping)}
    title_ranks: list[int] = []
    title_names: list[str] = []
    derived_levels: list[Optional[int]] = []
    measured: list[Optional[dict[str, float]]] = []
    progress_types: list[str] = []
    position_indexes: list[int] = []
    labels_by_id = dict(zip(expected, labels))

    for index, row in enumerate(rows):
        wave_id = expected[index]
        title_row = _title_row(row.get("degree_title"))
        if title_row is None:
            out["holds"].append(f"DEGREE_TITLE_NOT_IN_SOURCE_REGISTRY:{wave_id}")
            continue
        progress_type = str(row.get("progress_type", "")).upper()
        position = row.get("position")
        if progress_type not in {"IMPULSIVE", "CORRECTIVE"}:
            out["holds"].append(f"PROGRESS_TYPE_MISSING_OR_INVALID:{wave_id}")
            continue
        sym = symbol_for(title_row["degree_title"], progress_type, position)
        if sym.get("status") != "PASS":
            if progress_type == "CORRECTIVE" and str(position).strip().upper() in {"D", "E"}:
                out["holds"].append(f"FIGURE_7_8_DOES_NOT_DEFINE_CORRECTIVE_POSITION_{str(position).strip().upper()}:{wave_id}")
            else:
                out["holds"].append(f"PROGRESS_POSITION_NOT_IN_REGISTRY:{wave_id}")
            continue
        ref = row.get("assignment_source_ref")
        upstream_expected = {"candidate_id": candidate_id, "wave_id": wave_id,
                             "degree_title": title_row["degree_title"], "progress_type": progress_type,
                             "position": str(position), "degree_symbol": sym.get("source_symbol"),
                             "segment_role": row.get("segment_role")}
        ref_ok, ref_reason = _valid_evidence_ref(ref, candidate_id=candidate_id, wave_id=wave_id,
            source_sha256=wave_ledger_sha256, expected_schema="NEOWAVE_DEGREE_TITLE_ASSIGNMENT_V1",
            expected_fields=upstream_expected)
        if not ref_ok:
            out["holds"].append(f"DEGREE_TITLE_ASSIGNMENT_SOURCE_REF_{ref_reason}:{wave_id}")
            continue
        wave = wave_map.get(wave_id)
        if wave is None:
            out["holds"].append(f"VERIFIED_CH3_SOURCE_WAVE_MISSING:{wave_id}")
            continue
        metrics, metric_error = _verified_wave_metrics(wave)
        if metric_error:
            out["holds"].append(f"DEGREE_MEASUREMENT_{metric_error}:{wave_id}")
        audit = audit_map.get(wave_id)
        level = None
        if not isinstance(audit, Mapping) or audit.get("status") != "PASS":
            out["holds"].append(f"VERIFIED_RECURSIVE_COMPLEXITY_FOR_SEGMENT_MISSING:{wave_id}")
        else:
            raw_level = audit.get("child_complexity_level")
            if isinstance(raw_level, int) and not isinstance(raw_level, bool) and raw_level >= 0:
                level = raw_level
            elif audit.get("child_structure_disposition") == "RETAINED_AS_NON_IMPULSIVE_AUDIT_NOT_RECURSIVE_COMPLEXITY_INPUT":
                out["holds"].append(f"CORRECTIVE_CHILD_COMPLEXITY_NOT_RECURSIVELY_VERIFIED_FOR_DEGREE_COMPARISON:{wave_id}")
            else:
                out["holds"].append(f"SEGMENT_COMPLEXITY_LEVEL_NOT_DERIVED:{wave_id}")
        out["segments"].append({"index": index, "wave_id": wave_id, "degree_title": title_row["degree_title"],
                                "degree_rank": title_row["degree_rank"], "progress_type": progress_type,
                                "position": str(position), "degree_symbol": sym["source_symbol"],
                                "degree_symbol_wrapper": sym["wrapper"], "complexity_level": level,
                                "price_span": metrics.get("price_span") if metrics else None,
                                "duration_seconds": metrics.get("duration_seconds") if metrics else None,
                                "assignment_source_ref_sha256": ref.get("evidence_sha256")})
        title_ranks.append(title_row["degree_rank"])
        title_names.append(title_row["degree_title"])
        progress_types.append(progress_type)
        position_indexes.append(int(sym["position_index"]))
        derived_levels.append(level)
        measured.append(metrics)

    # Figure 7-8 defines five Progress Label positions for Impulsive series
    # and three for Corrective series. Do not invent D/E or three-position
    # Impulsive symbols from another chapter's pattern vocabulary.
    if len(position_indexes) == len(expected) and len(progress_types) == len(expected):
        if len(set(progress_types)) != 1:
            out["errors"].append("MIXED_IMPULSIVE_AND_CORRECTIVE_PROGRESS_TYPES_WITHIN_ASSEMBLED_PATTERN")
        elif len(expected) == 5 and progress_types[0] == "IMPULSIVE":
            expected_positions = [1, 2, 3, 4, 5]
            if position_indexes != expected_positions:
                out["errors"].append("FIGURE_7_8_IMPULSIVE_PROGRESS_POSITIONS_NOT_IN_EXACT_1_TO_5_ORDER")
        elif len(expected) == 3 and progress_types[0] == "CORRECTIVE":
            expected_positions = [1, 2, 3]
            if position_indexes != expected_positions:
                out["errors"].append("FIGURE_7_8_CORRECTIVE_PROGRESS_POSITIONS_NOT_IN_EXACT_A_TO_C_ORDER")
        else:
            out["holds"].append("FIGURE_7_8_DOES_NOT_DEFINE_THIS_SEGMENT_ARITY_AND_PROGRESS_TYPE_COMBINATION")

    if len(title_names) == len(expected) and len(set(title_names)) > 1:
        out["errors"].append("SEGMENT_DEGREE_TITLES_CONFLICT_WITHIN_ASSEMBLED_PATTERN")
    if len(measured) == len(expected) and all(m is not None for m in measured):
        for i in range(len(expected) - 1):
            left, right = measured[i], measured[i + 1]
            pr = _ratio(left["price_span"], right["price_span"])
            tr = _ratio(left["duration_seconds"], right["duration_seconds"])
            price_pass, time_pass = pr >= 1.0 / 3.0, tr >= 1.0 / 3.0
            out["adjacent_pairs"].append({"index": i, "left_wave_id": expected[i], "right_wave_id": expected[i + 1],
                "status": "PASS" if price_pass or time_pass else "FAIL",
                "price_ratio": pr, "time_ratio": tr, "price_pass": price_pass, "time_pass": time_pass,
                "threshold": 1.0 / 3.0,
                "failure_semantics": None if price_pass or time_pass else "SAME_DEGREE_LIKELIHOOD_VERY_SLIM_NOT_ABSOLUTE_IMPOSSIBILITY"})
    else:
        out["holds"].append("SOURCE_BOUND_PRICE_TIME_MEASUREMENTS_INCOMPLETE")

    if len(derived_levels) == len(expected) and all(x is not None for x in derived_levels):
        for i, (left, right) in enumerate(zip(rows, rows[1:])):
            delta = abs(int(derived_levels[i]) - int(derived_levels[i + 1]))
            exception = _triple_x_exception(left, right, structure_series_name, labels_by_id)
            allowed = delta <= 1 or exception
            out.setdefault("complexity_pairs", []).append({"index": i, "left_wave_id": expected[i],
                "right_wave_id": expected[i + 1], "left_complexity_level": derived_levels[i],
                "right_complexity_level": derived_levels[i + 1], "absolute_level_difference": delta,
                "triple_combination_x_wave_exception_applied": exception,
                "status": "PASS" if allowed else "FAIL"})
    else:
        out["holds"].append("SAME_OR_ADJACENT_COMPLEXITY_LEVEL_EVIDENCE_INCOMPLETE")

    if out["errors"]:
        out["status"] = "FAIL"
        out["conclusion"] = "DEGREE_EVIDENCE_CONFLICT"
    elif out["holds"]:
        out["status"] = "UNTESTABLE"
        out["conclusion"] = "INSUFFICIENT_SOURCE_BOUND_DEGREE_EVIDENCE"
    elif any(x["status"] == "FAIL" for x in out["adjacent_pairs"]):
        out["status"] = "FAIL"
        out["conclusion"] = "PRICE_AND_TIME_SIMILARITY_BOTH_BELOW_ONE_THIRD; SAME_DEGREE_LIKELIHOOD_VERY_SLIM_NOT_ABSOLUTE_IMPOSSIBILITY"
    elif any(x["status"] == "FAIL" for x in out.get("complexity_pairs", [])):
        out["status"] = "FAIL"
        out["conclusion"] = "COMPLEXITY_LEVELS_NOT_SAME_OR_ADJACENT_AND_NO_SOURCE_EXCEPTION_APPLIES"
    else:
        out["status"] = "PASS"
        out["same_degree_supported"] = True
        out["conclusion"] = "SAME_DEGREE_SUPPORTED_BY_EXACT_TITLE_ASSIGNMENTS_PRICE_TIME_AND_COMPLEXITY; NOT_ABSOLUTE_PROOF"
    out["rules"] = {
        "title": "ASSEMBLED_PATTERN_SEGMENTS_SHARE_ONE_EXPLICIT_ANALYST_SELECTED_SOURCE_BOUND_DEGREE_TITLE",
        "assembled_pattern_implies_segment_degree": "ONCE_AN_ELLIOTT_PATTERN_IS_ASSEMBLED_EACH_SEGMENT_IS_IMPLIED_TO_BE_THE_SAME_DEGREE_BUT_NOT_NECESSARILY_SAME_COMPLEXITY",
        "similarity_balance": "EVERY_ADJACENT_PAIR_PRICE_RATIO_GE_1_3_OR_TIME_RATIO_GE_1_3; IDEAL_MIX_OF_PRICE_AND_TIME; BOTH_FAIL_MEANS_ALMOST_SURELY_NOT_SAME_DEGREE_NOT_ABSOLUTE_IMPOSSIBILITY",
        "complexity": "SAME_OR_ADJACENT_COMPLEXITY_LEVEL; EXCEPT_TRIPLE_COMBINATION_CENTER_VS_SURROUNDING_X_WAVE(S)",
        "complexity_not_title_assignment": True,
        "degree_title_is_analyst_selected": True,
        "initial_monowave_frame_suggestion": "SUB_MINUETTE_ON_MONOWAVES_OF_SMALLEST_CHART; SUGGESTION_NOT_MANDATE",
        "price_time_failure_semantics": "ALMOST_SURELY_NOT_SAME_DEGREE; VERY_SLIM_NOT_ABSOLUTE_IMPOSSIBILITY",
    }
    return out


def derive_compacted_degree_title(degree_assessment: Mapping[str, Any], *, compacted: bool,
                                  compaction_map_status: str, computed_base_structure: Optional[str],
                                  claimed_compacted_degree_title: Any = None) -> dict[str, Any]:
    """Derive compacted pattern title one rung above highest verified pre-compaction title."""
    if not compacted:
        return {"status": "NOT_APPLICABLE", "degree_title": None,
                "reason": "NO_COMPACTED_ARTIFACT_CLAIMED"}
    if compaction_map_status != "PASS" or computed_base_structure not in {":3", ":5"}:
        return {"status": "UNTESTABLE", "degree_title": None,
                "reason": "SOURCE_COMPACTION_MAP_MUST_PASS_BEFORE_DEGREE_INCREMENT"}
    if not isinstance(degree_assessment, Mapping) or degree_assessment.get("status") != "PASS":
        return {"status": "UNTESTABLE", "degree_title": None,
                "reason": "SAME_DEGREE_ASSIGNMENTS_AND_COMPATIBILITY_MUST_PASS_BEFORE_DEGREE_INCREMENT"}
    segments = degree_assessment.get("segments")
    if not isinstance(segments, list) or not segments:
        return {"status": "UNTESTABLE", "degree_title": None, "reason": "PRE_COMPACTION_DEGREE_SEGMENTS_MISSING"}
    rows = [_title_row(x.get("degree_title")) for x in segments if isinstance(x, Mapping)]
    if len(rows) != len(segments) or any(x is None for x in rows):
        return {"status": "UNTESTABLE", "degree_title": None, "reason": "PRE_COMPACTION_DEGREE_TITLE_REGISTRY_INCOMPLETE"}
    highest = max(rows, key=lambda x: x["degree_rank"])
    next_rank = highest["degree_rank"] + 1
    if next_rank >= len(DEGREE_REGISTRY):
        return {"status": "UNTESTABLE", "degree_title": None, "reason": "NO_HIGHER_TITLE_IN_SOURCE_REGISTRY"}
    derived = DEGREE_REGISTRY[next_rank]
    if claimed_compacted_degree_title not in (None, "") and str(claimed_compacted_degree_title).casefold() != derived["degree_title"].casefold():
        return {"status": "FAIL", "degree_title": None, "reason": "CALLER_COMPACTED_DEGREE_TITLE_CONFLICTS_WITH_SOURCE_INCREMENT",
                "claimed_compacted_degree_title": claimed_compacted_degree_title,
                "derived_compacted_degree_title": derived["degree_title"]}
    return {"status": "PASS", "degree_title": derived["degree_title"], "degree_rank": derived["degree_rank"],
            "degree_abbreviation": derived["abbreviation"], "pre_compaction_highest_degree_title": highest["degree_title"],
            "pre_compaction_highest_degree_rank": highest["degree_rank"],
            "compacted_base_structure": computed_base_structure,
            "increment": 1, "rule": "COMPACTED_PATTERN_DEGREE_ONE_RUNG_ABOVE_HIGHEST_CONSTITUENT_DEGREE_TITLE",
            "title_registry_sha256": _sha(DEGREE_REGISTRY),
            "symbol_family_template": {"impulsive": deepcopy(derived["impulsive"]),
                                        "corrective": deepcopy(derived["corrective"])},
            "source": deepcopy(SOURCE["compaction_degree_increment"]),
            "authority": "DERIVED_STRUCTURAL_EVIDENCE_ONLY_NON_GATING"}
