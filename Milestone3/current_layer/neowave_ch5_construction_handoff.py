"""Chapter 5 source-grounded construction screens for Chapter 4 hypotheses.

Candidate evidence only. This module never relabels waves, selects a canonical
pattern, compacts structures, or certifies a pattern. Missing observations are
UNKNOWN, not FALSE. Rule screens are kept separate from Chapter 6 confirmation.
"""
from __future__ import annotations
from copy import deepcopy
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH5-CONSTRUCTION-HANDOFF-1.0-ESSENTIAL-IMPULSE-FLAT-ZIGZAG-TRIANGLE"
AUTHORITY = "NONCERTIFYING_CH5_CONSTRUCTION_CANDIDATE_EVIDENCE"
SOURCE_LOCATORS = {
    "impulse_essential_rules": {"physical_pdf_pages": [188, 189], "printed_footer_pages": [176, 177], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [4947, 4987]},
    "impulse_extension_rule": {"physical_pdf_pages": [191, 192], "printed_footer_pages": [179, 180], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5001, 5027]},
    "flat_minimum_rules": {"physical_pdf_pages": [212, 213], "printed_footer_pages": [200, 201], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5492, 5551]},
    "zigzag_minimum_rules": {"physical_pdf_pages": [214, 220], "printed_footer_pages": [202, 208], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5605, 5701]},
    "triangle_minimum_rules": {"physical_pdf_pages": [220, 225], "printed_footer_pages": [208, 213], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5747, 5842]},
    "source_pdf_sha256": SOURCE_PDF_SHA256,
}


def _num(obj: Mapping[str, Any], *keys: str) -> float | None:
    for k in keys:
        try:
            v = obj.get(k)
            if v is not None and v != "":
                f = float(v)
                if f == f and abs(f) != float("inf"):
                    return f
        except (TypeError, ValueError):
            pass
    return None


def _endpoint(w: Mapping[str, Any], side: str) -> float | None:
    p = w.get(side) if isinstance(w.get(side), Mapping) else {}
    return _num(p, "price", "value") if p else _num(w, f"{side}_price", f"{side}_value")


def _magnitude(w: Mapping[str, Any]) -> float | None:
    v = _num(w, "abs_change", "price_magnitude")
    if v is not None:
        return abs(v)
    a, b = _endpoint(w, "start"), _endpoint(w, "end")
    return abs(b-a) if a is not None and b is not None else None


def _direction(w: Mapping[str, Any]) -> int | None:
    a, b = _endpoint(w, "start"), _endpoint(w, "end")
    if a is None or b is None or a == b:
        return None
    return 1 if b > a else -1


def _check(rule_id: str, status: str, observed: Any = None, requirement: Any = None, note: str | None = None) -> dict[str, Any]:
    return {"rule_id": rule_id, "status": status, "observed": observed, "requirement": requirement, "note": note}


def _impulse(rows: list[Mapping[str, Any]], series_name: str) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    if len(rows) != 5:
        checks.append(_check("CH5-IMP-R1", "FALSE", len(rows), "exactly five adjacent segments"))
        return {"status": "ESSENTIAL_IMPULSE_RULES_FAILED", "checks": checks, "extension": {"status": "NOT_RUN"}}
    mags = [_magnitude(w) for w in rows]
    dirs = [_direction(w) for w in rows]
    if any(x is None for x in mags) or any(x is None for x in dirs):
        checks.append(_check("CH5-IMP-R1", "UNKNOWN", {"magnitudes": mags, "directions": dirs}, "five measured adjacent segments"))
    else:
        checks.append(_check("CH5-IMP-R1", "TRUE", 5, "five adjacent segments"))
    thrust = max((sum(1 for d in dirs if d == direction) for direction in (-1, 1)), default=0) if all(d is not None for d in dirs) else None
    checks.append(_check("CH5-IMP-R2", "UNKNOWN" if thrust is None else ("TRUE" if thrust >= 3 else "FALSE"), thrust, "at least three segments thrust in the same direction"))
    # R3/R5 are endpoint retracement tests; intrasegment excursions require finer data.
    def retrace(previous: Mapping[str, Any], correction: Mapping[str, Any]) -> float | None:
        p0, p1, p2 = _endpoint(previous, "start"), _endpoint(previous, "end"), _endpoint(correction, "end")
        return abs(p2-p1)/abs(p1-p0) if None not in (p0,p1,p2) and p1 != p0 else None
    r3 = retrace(rows[0], rows[1])
    checks.append(_check("CH5-IMP-R3", "UNKNOWN" if r3 is None else ("TRUE" if r3 < 1.0 else "FALSE"), r3, "wave 2 retraces less than 100% of wave 1", "Endpoint proxy; intrawave extrema not inferred"))
    checks.append(_check("CH5-IMP-R4", "UNKNOWN" if None in mags[1:3] else ("TRUE" if mags[2] > mags[1] else "FALSE"), None if None in mags[1:3] else mags[2]/mags[1] if mags[1] else None, "wave 3 longer than wave 2"))
    r5 = retrace(rows[2], rows[3])
    checks.append(_check("CH5-IMP-R5", "UNKNOWN" if r5 is None else ("TRUE" if r5 < 1.0 else "FALSE"), r5, "wave 4 retraces less than 100% of wave 3", "Endpoint proxy; intrawave extrema not inferred"))
    r6 = None if None in (mags[3], mags[4]) or mags[3] == 0 else mags[4]/mags[3]
    checks.append(_check("CH5-IMP-R6", "UNKNOWN" if r6 is None else ("TRUE" if r6 >= 0.382 else "FALSE"), r6, "wave 5 at least 38.2% of wave 4 by price"))
    r7 = None if None in (mags[0], mags[2], mags[4]) else (mags[2] > min(mags[0], mags[4]))
    checks.append(_check("CH5-IMP-R7", "UNKNOWN" if r7 is None else ("TRUE" if r7 else "FALSE"), {"wave1": mags[0], "wave3": mags[2], "wave5": mags[4]}, "wave 3 cannot be the shortest of waves 1, 3, 5"))
    false = [x for x in checks if x["status"] == "FALSE"]
    unknown = [x for x in checks if x["status"] == "UNKNOWN"]
    essential = "ESSENTIAL_IMPULSE_RULES_FAILED" if false else ("ESSENTIAL_IMPULSE_RULES_UNTESTABLE" if unknown else "ESSENTIAL_IMPULSE_RULES_PASSED_CANDIDATE_ONLY")
    extension: dict[str, Any] = {"status": "NOT_RUN", "candidate_wave": None, "ratio_to_next_longest": None, "exceptions": []}
    if not false and not unknown:
        ordered = sorted(enumerate(mags), key=lambda x: x[1], reverse=True)
        ratio = ordered[0][1]/ordered[1][1] if ordered[1][1] else None
        extension = {"status": "EXTENSION_CANDIDATE_PASSED" if ratio is not None and ratio >= 1.618 else "EXTENSION_RULE_NOT_MET_OR_UNTESTABLE",
                     "candidate_wave": ordered[0][0]+1, "ratio_to_next_longest": ratio,
                     "threshold": 1.618,
                     "exceptions": "SOURCE_DESCRIBES_TWO_RARE_EXCEPTIONS; NOT_AUTOMATICALLY_GRANTED; requires terminal point/degree context"}
    return {"status": essential, "checks": checks, "extension": extension,
            "progress_labels": "NOT_ASSIGNED; CH5 SAYS APPLY ONLY AFTER ESSENTIAL AND EXTENSION GATES"}


def _flat(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 3:
        return {"status": "FLAT_SERIES_INVALID_SEGMENT_COUNT", "checks": [_check("CH5-FLAT-R0", "FALSE", len(rows), "three adjacent segments") ]}
    a, b, c = [_magnitude(w) for w in rows]
    p0, p1, p2, p3 = [_endpoint(rows[i], side) for i, side in [(0,"start"),(0,"end"),(1,"end"),(2,"end")]]
    br = abs(p2-p1)/a if None not in (p1,p2,a) and a else None
    cr = c/a if None not in (a,c) and a else None
    checks = [_check("CH5-FLAT-R1", "UNKNOWN" if br is None else ("TRUE" if br >= .618 else "FALSE"), br, "B retraces at least 61.8% of A"),
              _check("CH5-FLAT-R2", "UNKNOWN" if cr is None else ("TRUE" if cr >= .382 else "FALSE"), cr, "C is at least 38.2% of A")]
    state = "FLAT_MINIMUMS_FAILED" if any(x["status"]=="FALSE" for x in checks) else ("FLAT_MINIMUMS_UNTESTABLE" if any(x["status"]=="UNKNOWN" for x in checks) else "FLAT_MINIMUMS_PASSED_CANDIDATE_ONLY")
    return {"status": state, "checks": checks, "b_retracement_ratio": br, "c_to_a_price_ratio": cr,
            "variation_classification": "NOT_RUN_CONDITIONAL_FLAT_VARIATION_RULES_REMAIN"}


def _zigzag(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 3:
        return {"status": "ZIGZAG_SERIES_INVALID_SEGMENT_COUNT", "checks": [_check("CH5-ZZ-R0", "FALSE", len(rows), "three adjacent segments")]}
    a, b, c = [_magnitude(w) for w in rows]
    a0, a1, b1, c1 = _endpoint(rows[0],"start"), _endpoint(rows[0],"end"), _endpoint(rows[1],"end"), _endpoint(rows[2],"end")
    br = abs(b1-a1)/a if None not in (b1,a1,a) and a else None
    beyond = None if None in (a1,c1,_direction(rows[0])) else ((_direction(rows[0])*(c1-a1)) > 0)
    ca = c/a if None not in (a,c) and a else None
    checks = [_check("CH5-ZZ-R1", "UNKNOWN", None, "A retraces no more than 61.8% of preceding one-degree-higher impulse", "Parent impulse context not supplied"),
              _check("CH5-ZZ-R2", "UNKNOWN" if br is None else ("TRUE" if br >= .01 else "FALSE"), br, "B retraces at least 1% of A"),
              _check("CH5-ZZ-R3", "UNKNOWN" if beyond is None else ("TRUE" if beyond else "FALSE"), beyond, "C moves beyond termination of A"),
              _check("CH5-ZZ-R4", "UNKNOWN" if br is None else ("TRUE" if br <= .618 else "FALSE"), br, "B termination normally no more than 61.8% of A", "Endpoint-only; intrawave B structure not evaluated"),
              _check("CH5-ZZ-R5", "UNKNOWN" if ca is None else ("TRUE" if ca >= .382 else "FALSE"), ca, "C at least 38.2% of A")]
    false = any(x["status"]=="FALSE" for x in checks)
    unknown = any(x["status"]=="UNKNOWN" for x in checks)
    state = "ZIGZAG_MINIMUMS_FAILED" if false else ("ZIGZAG_MINIMUMS_PARTIALLY_UNTESTABLE" if unknown else "ZIGZAG_MINIMUMS_PASSED_CANDIDATE_ONLY")
    return {"status": state, "checks": checks, "b_retracement_ratio": br, "c_to_a_price_ratio": ca,
            "variation_classification": "TRUNCATED_NORMAL_ELONGATED_AND_DETOUR_DISAMBIGUATION_NOT_FINALIZED"}


def _triangle(rows: list[Mapping[str, Any]]) -> dict[str, Any]:
    if len(rows) != 5:
        return {"status": "TRIANGLE_INVALID_SEGMENT_COUNT", "checks": [_check("CH5-TRI-R1", "FALSE", len(rows), "exactly five segments a-b-c-d-e")]}
    mags = [_magnitude(w) for w in rows]
    dirs = [_direction(w) for w in rows]
    checks = [_check("CH5-TRI-R1", "TRUE", 5, "exactly five segments a-b-c-d-e"),
              _check("CH5-TRI-R2", "UNKNOWN", {"segment_magnitudes": mags, "structure_series_labels": [w.get("structure_label", w.get("label")) for w in rows]}, "each segment represents a complete corrective :3 phase", "Internal subdivision/completion evidence is not supplied by the Structure Series labels or endpoint magnitudes"),
              _check("CH5-TRI-R3", "UNKNOWN" if any(x is None for x in dirs) else ("TRUE" if all(dirs[i] != dirs[i+1] for i in range(4)) else "FALSE"), dirs, "adjacent segments alternate direction", "Direction alternation is only a proxy; oscillation within common price territory and geometric overlap remain held")]
    p0 = _endpoint(rows[0],"start")
    a_end = _endpoint(rows[0],"end")
    b_end = _endpoint(rows[1],"end")
    br = abs(b_end-a_end)/mags[0] if None not in (b_end,a_end,mags[0]) and mags[0] else None
    checks.append(_check("CH5-TRI-R4", "UNKNOWN" if br is None else ("TRUE" if .382 <= br <= 2.618 else "FALSE"), br, "B between 38.2% and 261.8% of A"))
    ratios=[]
    for i in range(1,5):
        ratios.append(None if None in (mags[i],mags[i-1]) or mags[i-1]==0 else mags[i]/mags[i-1])
    count = sum(1 for x in ratios if x is not None and x >= .5)
    checks.append(_check("CH5-TRI-R5", "UNKNOWN" if any(x is None for x in ratios) else ("TRUE" if count>=3 else "FALSE"), {"retracement_ratios_b_to_a_through_e_to_d":ratios,"count_at_least_50pct":count}, "at least three of b,c,d,e retrace at least 50% of preceding segment"))
    false=any(x["status"]=="FALSE" for x in checks); unknown=any(x["status"]=="UNKNOWN" for x in checks)
    state="TRIANGLE_MINIMUMS_FAILED" if false else ("TRIANGLE_MINIMUMS_UNTESTABLE" if unknown else "TRIANGLE_MINIMUMS_PASSED_CANDIDATE_ONLY")
    return {"status":("TRIANGLE_MINIMUMS_FAILED" if false else ("TRIANGLE_MINIMUMS_PARTIALLY_UNTESTABLE" if unknown else state)),"checks":checks,"adjacent_retracement_ratios":ratios,
            "channel_touchpoint_and_bd_trendline_tests":"HELD_REQUIRES_SIX_SAME_DEGREE_PIVOTS_AND_INTRAWAVE_PATH",
            "shared_price_territory_geometry":"HELD_NOT_INFERRED_FROM_DIRECTION_ONLY"}


def build_ch5_construction_handoff(waves: Sequence[Mapping[str, Any]], ch4_handoff: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(waves, Sequence) or isinstance(waves,(str,bytes)) or not isinstance(ch4_handoff,Mapping):
        return {"status":"INVALID_INPUT","candidates":[],"authority":AUTHORITY,"canonical_selection":"NONE","structural_mutation_allowed":False}
    results=[]; trace=[]
    for candidate in ch4_handoff.get("candidates") or []:
        if not isinstance(candidate,Mapping):
            trace.append({"status":"INVALID_CH4_CANDIDATE_ROW"}); continue
        start,end=candidate.get("start_index"),candidate.get("end_index")
        if not isinstance(start,int) or not isinstance(end,int) or start<0 or end>=len(waves) or start>end:
            trace.append({"status":"INVALID_CH4_CANDIDATE_INDICES","candidate_id":candidate.get("candidate_id")}); continue
        rows=waves[start:end+1]
        name=candidate.get("structure_series_name")
        if len(rows)!=candidate.get("required_segment_count"):
            trace.append({"status":"CANDIDATE_WINDOW_LENGTH_MISMATCH","candidate_id":candidate.get("candidate_id")}); continue
        if name in {"IMPULSION","TERMINAL"}:
            audit=_impulse(rows,name)
        elif name=="FLAT": audit=_flat(rows)
        elif name=="ZIGZAG": audit=_zigzag(rows)
        elif name=="TRIANGLE": audit=_triangle(rows)
        else:
            audit={"status":"UNSUPPORTED_SERIES_HELD","checks":[]}
        results.append({"candidate_id":candidate.get("candidate_id"),"source_ch4_candidate":deepcopy(dict(candidate)),
                        "structure_series_name":name,"construction_audit":audit,
                        "next_gate":"CHAPTER_5_CONDITIONAL_RULES_AUDIT_EMITTED; CHAPTER_6_POST_CONSTRUCTIVE_CONFIRMATION; CHAPTER_7_COMPLEXITY_WHERE_APPLICABLE",
                        "authority":AUTHORITY,"candidate_labels_preserved":True})
    status="CONSTRUCTION_AUDITS_EMITTED" if results else ("NO_CH4_CANDIDATES" if not ch4_handoff.get("candidates") else "UNRESOLVED")
    return {"status":status,"engine_version":ENGINE_VERSION,"source_locators":deepcopy(SOURCE_LOCATORS),"source_pdf_sha256":SOURCE_PDF_SHA256,
            "authority":AUTHORITY,"candidate_count":len(results),"candidates":results,"trace":trace,
            "unimplemented_scope":["impulse_channeling_breaking_point_fibonacci_degree_variants","impulse_breaking_point_channeling_fibonacci_extension_variants_degree","flat_variation_subtypes_and_channeling","zigzag_normal_truncated_elongated_full_disambiguation","triangle_geometry_channel_touchpoints_bd_trendline_contracting_expanding_variants","chapter6_post_constructive_confirmation"],
            "canonical_selection":"NONE","structural_mutation_allowed":False,"compaction_allowed":False,"progress_label_mutation_allowed":False,"certification_authority":"NONE"}
