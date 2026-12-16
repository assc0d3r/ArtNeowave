"""Source-linked, tri-state execution of Chapter 3 Rule 1 Conditions a-d.

This module evaluates the 17 Rule 1 source instructions indexed as 1a-1..1d-0.
It returns candidate annotations only. It does not edit wave labels, choose a
canonical interpretation, or grant certification authority.

Source: Mastering Elliott Wave (Glenn Neely), Chapter 3, Rule 1 Pre-Constructive
text, physical PDF pp.116-118, chapter-relative pp.3-55..3-57, printed footers
104-106. Page text hashes are pinned to ch03_source_page_text_hash_index.json.
Qualitative judgments in the source (e.g. "very close", "more vertical",
"obviously different") must be supplied as explicit evidence booleans; the
engine does not invent numeric tolerances for them.
"""
from __future__ import annotations

from math import isfinite
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-R1-PRECONSTRUCTIVE-1.0-17-SOURCE-INSTRUCTION-PREDICATES"
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY_NONCERTIFYING"

PAGE_HASHES = {
    116: "92adfa1de536c0688cce46d6d733963a7a3cb046e2f03976859df0e8ecd84b38",
    117: "a7e8121e4afd8427fd30807d998372ff4adf440de3b581d20e72cf478542248f",
    118: "fb66da01a28699425ce538e06a9330845c6e1abef179219054d9c834a049ccb0",
}

# One-to-one mapping of existing legacy metadata IDs to executable source
# instructions. 1a-1/1a-2 and 1b-0/1b-1 intentionally split two separate
# conditional instructions that share a printed paragraph.
PREDICATE_SPECS: dict[str, dict[str, Any]] = {
    "1a-1": {"predicate_id":"CH3-R1A-01", "pages":[116], "anchor":"If m2 takes the same amount of time (or more) as m1", "expression":"duration(M2)>=duration(M1) OR duration(M2)>=duration(M3)", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1a-2": {"predicate_id":"CH3-R1A-02", "pages":[116], "anchor":"If the length of m(-1) is between 100-161.8% (inclusive) of m0", "expression":"M(-1)/M0 in [1.0,1.618] AND supplied qualitative M0~0.618*M1 AND M4 does not exceed M0 endpoint", "locator_precision":"SENTENCE_ANCHOR_WITHIN_HASHED_SOURCE_PARAGRAPH"},
    "1a-3": {"predicate_id":"CH3-R1A-03", "pages":[116], "anchor":"If m0 is composed of more than three monowaves", "expression":"M0 member count>3 AND M1 fully retraces M0 AND retracement time<=M0 formation time", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1a-4": {"predicate_id":"CH3-R1A-04", "pages":[116,117], "anchor":"If m0 and m2 are approximately equal in price and time", "expression":"supplied M0/M2 equal-or-0.618 relation AND M(-1)>=0.618*M1 AND M3 or M3-M5 reaches M(-1) length within M(-1) time", "locator_precision":"PARAGRAPH_START_ANCHOR_ACROSS_HASHED_SOURCE_PAGES"},
    "1a-5": {"predicate_id":"CH3-R1A-05", "pages":[116,117], "anchor":"If m0 and m2 are approximately equal in price and time (or related by 61.8% in either case) and m(-1) is less than 161.8% of m1", "expression":"M0/M2 relation AND M(-1)/M1<1.618 AND M(-1)>M0 AND (M3/M1>=1.618 OR M5/M1>=1.618)", "locator_precision":"PARAGRAPH_START_ANCHOR_ACROSS_HASHED_SOURCE_PAGES"},
    "1a-6": {"predicate_id":"CH3-R1A-06", "pages":[117], "anchor":"If m0 and m2 are approximately equal in price and time (or related by 61.8% in either case) and m3 is less than 161.8% of m1", "expression":"M0/M2 relation AND M3/M1<1.618 AND M3+one-time-unit completely retraced in same-or-less time", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1a-7": {"predicate_id":"CH3-R1A-07", "pages":[117], "anchor":"If m0 and m2 are obviously different from each other in price or time", "expression":"M0/M2 obviously different AND no similar price-range overlap AND M1 is not shortest of M(-1),M1,M3", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1b-0": {"predicate_id":"CH3-R1B-01", "pages":[117], "anchor":"Place a :5 at the end of m1", "expression":"Condition R1b identified; unconditional :5 instruction", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1b-1": {"predicate_id":"CH3-R1B-02", "pages":[117], "anchor":"If the length of m(-1) is between 100-161.8% (inclusive) of m0", "expression":"M(-1)/M0 in [1.0,1.618] AND M4 does not exceed M0 endpoint", "locator_precision":"SENTENCE_ANCHOR_WITHIN_HASHED_SOURCE_PARAGRAPH"},
    "1b-2": {"predicate_id":"CH3-R1B-03", "pages":[117], "anchor":"If m0 is composed of more than three monowaves", "expression":"M0 member count>3 AND M1 minus one time unit retraces all M0 in same-or-less time", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1b-3": {"predicate_id":"CH3-R1B-04", "pages":[117], "anchor":"If part of m2's price range is shared by m0 and m3 is longer and more vertical than m1", "expression":"M2/M0 price ranges overlap AND M3>M1 length AND M3 more vertical AND duration(M3)<=duration(M1) AND M(-1)>M1", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1b-4": {"predicate_id":"CH3-R1B-05", "pages":[118], "anchor":"If part of m2's price range is shared by m0 and m3 is longer and more vertical than m1", "expression":"M2/M0 overlap AND M3>M1 length AND more vertical AND duration(M3)<=duration(M1) AND M(-1)<M1 AND M0/M2 obviously different AND M4 or M4-M6 return to M1 start in exactly 50% of M1-M3 time", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1b-5": {"predicate_id":"CH3-R1B-06", "pages":[118], "anchor":"If m3 is shorter than m1 and part of m2's price range is shared by m0", "expression":"M3<M1 AND M2/M0 overlap AND M(-1)>M0 AND M1 not shortest of M(-1),M1,M3 AND return from M3 end to M1 start-or-beyond takes<=50% of M(-1)-M3 time", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1c-0": {"predicate_id":"CH3-R1C-01", "pages":[118], "anchor":"Place a :5 at the end of m1", "expression":"Condition R1c identified; unconditional :5 instruction", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1c-1": {"predicate_id":"CH3-R1C-02", "pages":[118], "anchor":"If m0 and m1 are approximately equal (allow for 10% leeway) in price", "expression":"M0/M1 price equality within source 10% AND supplied M0/M1 time equality-or-0.618 relation AND M3>M1 and more vertical AND (duration(M2)>=duration(M0) OR duration(M2)>=duration(M1)) AND M2 very close to 0.382*M1 AND M0 has :F3 choice", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1c-2": {"predicate_id":"CH3-R1C-03", "pages":[118], "anchor":"If m3 is longer and more vertical than m1 and either m3 is completely retraced", "expression":"M3>M1 and more vertical AND (M3 fully retraced OR retracement fraction<=0.618) AND M2 close to 0.382*M1 AND M0 has :c3 choice AND M(-3)>M(-2) AND (M(-2)>M0 OR M(-1)>M0)", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
    "1d-0": {"predicate_id":"CH3-R1D-01", "pages":[118], "anchor":"There is only one possibility under these circumstances, place a :5 at the end of m1", "expression":"Condition R1d identified; unconditional :5 instruction", "locator_precision":"PARAGRAPH_ANCHOR_ON_HASHED_SOURCE_PAGE"},
}


def _num(e: Mapping[str, Any], key: str) -> float | None:
    value = e.get(key)
    if isinstance(value, bool) or value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return out if isfinite(out) and out >= 0 else None


def _bool(e: Mapping[str, Any], key: str) -> bool | None:
    value = e.get(key)
    return value if isinstance(value, bool) else None


def _all(*values: bool | None) -> bool | None:
    if any(v is False for v in values):
        return False
    if all(v is True for v in values):
        return True
    return None


def _any(*values: bool | None) -> bool | None:
    if any(v is True for v in values):
        return True
    if all(v is False for v in values):
        return False
    return None


def _gt(e: Mapping[str, Any], left: str, right: str) -> bool | None:
    a, b = _num(e,left), _num(e,right)
    return None if a is None or b is None else a > b


def _ge(e: Mapping[str, Any], left: str, right: str) -> bool | None:
    a, b = _num(e,left), _num(e,right)
    return None if a is None or b is None else a >= b


def _lt(e: Mapping[str, Any], left: str, right: str) -> bool | None:
    a, b = _num(e,left), _num(e,right)
    return None if a is None or b is None else a < b


def _le(e: Mapping[str, Any], left: str, right: str) -> bool | None:
    a, b = _num(e,left), _num(e,right)
    return None if a is None or b is None else a <= b


def _between(e: Mapping[str, Any], key: str, low: float, high: float) -> bool | None:
    v = _num(e,key)
    return None if v is None else low <= v <= high


def _ratio(numerator: str, denominator: str, lo: float, hi: float, e: Mapping[str, Any]) -> bool | None:
    n, d = _num(e,numerator), _num(e,denominator)
    if n is None or d is None or d <= 0:
        return None
    try:
        ratio = Decimal(str(n)) / Decimal(str(d))
        return Decimal(str(lo)) <= ratio <= Decimal(str(hi))
    except (InvalidOperation, ZeroDivisionError):
        return None


def _ratio_lt(numerator: str, denominator: str, limit: float, e: Mapping[str, Any]) -> bool | None:
    n, d = _num(e,numerator), _num(e,denominator)
    if n is None or d is None or d <= 0: return None
    try: return Decimal(str(n)) / Decimal(str(d)) < Decimal(str(limit))
    except (InvalidOperation, ZeroDivisionError): return None


def _ratio_le(numerator: str, denominator: str, limit: float, e: Mapping[str, Any]) -> bool | None:
    n, d = _num(e,numerator), _num(e,denominator)
    if n is None or d is None or d <= 0: return None
    try: return Decimal(str(n)) / Decimal(str(d)) <= Decimal(str(limit))
    except (InvalidOperation, ZeroDivisionError): return None


def _ratio_ge(numerator: str, denominator: str, limit: float, e: Mapping[str, Any]) -> bool | None:
    n, d = _num(e,numerator), _num(e,denominator)
    if n is None or d is None or d <= 0: return None
    try: return Decimal(str(n)) / Decimal(str(d)) >= Decimal(str(limit))
    except (InvalidOperation, ZeroDivisionError): return None


def _eq_ratio(numerator: str, denominator: str, target: float, e: Mapping[str, Any]) -> bool | None:
    n, d = _num(e,numerator), _num(e,denominator)
    if n is None or d is None or d <= 0: return None
    try:
        ratio = Decimal(str(n)) / Decimal(str(d))
        return abs(ratio - Decimal(str(target))) <= Decimal("1e-9")
    except (InvalidOperation, ZeroDivisionError):
        return None


def _predicate(pid: str, legacy: str, status: bool | None, labels: list[dict[str, Any]] | None = None,
               *, note: str | None = None, variant_status: str | None = None) -> dict[str, Any]:
    if status is True: state = "TRIGGERED"
    elif status is False: state = "NOT_TRIGGERED"
    else: state = "UNKNOWN_MISSING_OR_QUALITATIVE_EVIDENCE"
    enriched_labels = []
    for item in (labels or []):
        row = dict(item)
        row.setdefault("source_locator", source_locator(legacy))
        row.setdefault("predicate_id", PREDICATE_SPECS[legacy]["predicate_id"])
        enriched_labels.append(row)
    return {
        "predicate_id": PREDICATE_SPECS[legacy]["predicate_id"],
        "legacy_metadata_id": legacy,
        "status": state,
        "truth_value": status,
        "active_candidate_labels": enriched_labels,
        "note": note,
        "variant_status": variant_status,
        "source_locator": source_locator(legacy),
        "source_expression_id": pid,
    }


def source_locator(legacy_metadata_id: str) -> dict[str, Any]:
    spec = PREDICATE_SPECS[legacy_metadata_id]
    pages = spec["pages"]
    return {
        "status":"SOURCE_PAGE_HASH_AND_PARAGRAPH_ANCHOR_VERIFIED",
        "source_pdf_sha256":SOURCE_PDF_SHA256,
        "physical_pdf_pages":pages,
        "chapter_page_labels":[f"3-{p-61}" for p in pages],
        "printed_footer_counters":[p-12 for p in pages],
        "source_page_text_sha256":{str(p):PAGE_HASHES[p] for p in pages},
        "paragraph_start_anchor":spec["anchor"],
        "precision":spec["locator_precision"],
    }


def _r1a(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[]
    # 1a-1: explicit OR of two time comparisons; source says same or more.
    p1 = _any(_ge(e,"m2_duration","m1_duration"), _ge(e,"m2_duration","m3_duration"))
    out.append(_predicate("CH3-R1A-01","1a-1",p1,[{"label":":5","target_wave":"M1","destination":"M1.end","tier":"PREFERRED"}] if p1 else None))

    # 1a-2: a second, conjunctive alternative in the same printed paragraph.
    p2 = _all(_ratio("m_minus_1_length","m0_length",1.0,1.618,e),
              _bool(e,"m0_very_close_to_618_of_m1"),
              None if _bool(e,"m4_exceeds_m0_end") is None else not _bool(e,"m4_exceeds_m0_end"))
    out.append(_predicate("CH3-R1A-02","1a-2",p2,[{"label":":s5","target_wave":"M1","destination":"M1.end","tier":"ALTERNATE","formation_note":"Flat within complex formation; M2 interpreted as x-wave candidate"}] if p2 else None))

    # 1a-3: source requires a fully retraced M0 and a same-or-less duration.
    p3 = _all((_num(e,"m0_monowave_count") is not None and _num(e,"m0_monowave_count") > 3) if _num(e,"m0_monowave_count") is not None else None,
              _bool(e,"m1_retraces_all_m0"), _le(e,"m1_retrace_duration","m0_duration"))
    out.append(_predicate("CH3-R1A-03","1a-3",p3,note="M0 is probably the end of an important Elliott pattern; chart note only." if p3 else None))

    # 1a-4: Running Correction candidate. Price/time similarity remains an explicit
    # qualitative source input; length/time achievements are computed when supplied.
    m3_direct = _all(_ge(e,"m3_length","m_minus_1_length"), _le(e,"m3_duration","m_minus_1_duration"))
    m3_m5 = _all(_ge(e,"m3_through_m5_length","m_minus_1_length"), _le(e,"m3_through_m5_duration","m_minus_1_duration"))
    p4 = _all(_bool(e,"m0_m2_approximately_equal_price_time_or_618_related"),
              _ratio_ge("m_minus_1_length","m1_length",.618,e), _any(m3_direct,m3_m5))
    labels4 = [{"label":"[:c3]","target_wave":"M1","destination":"M1.end.after_:5","tier":"CONDITIONAL","formation_note":"Running Correction candidate"}] if p4 else None
    variant4 = None
    if p4:
        short = _lt(e,"m_minus_2_length","m_minus_1_length")
        variant4 = "DOUBLE_THREE_X_WAVE_VARIANT_POSSIBLE" if short is True else "DOUBLE_THREE_VARIANT_UNKNOWN" if short is None else "SIMPLE_RUNNING_CORRECTION_OR_OTHER_VARIANT"
    out.append(_predicate("CH3-R1A-04","1a-4",p4,labels4,note="M1 may be b-wave in simple variation; if M(-2)<M(-1), inspect M(-2)..M4 Double Three x-wave alternative." if p4 else None,variant_status=variant4))

    # 1a-5: multi-pattern Running Correction; additional local Structure-list branch.
    p5 = _all(_bool(e,"m0_m2_approximately_equal_price_time_or_618_related"),
              _ratio_lt("m_minus_1_length","m1_length",1.618,e), _gt(e,"m_minus_1_length","m0_length"),
              _any(_ratio_ge("m3_length","m1_length",1.618,e),_ratio_ge("m5_length","m1_length",1.618,e)))
    labels5 = [{"label":":c3","target_wave":"M1","destination":"M1.end.after_:5","tier":"CONDITIONAL","formation_note":"Running Correction may conclude more than one pattern"}] if p5 else None
    variant5 = None
    if p5:
        m2long = _gt(e,"m_minus_2_length","m_minus_1_length")
        m2short = _lt(e,"m_minus_2_length","m_minus_1_length")
        m3lim = _ratio_le("m3_length","m1_length",1.618,e)
        variant5 = {"M(-2)_longer":m2long,"M(-2)_shorter_and_M3_le_1.618":_all(m2short,m3lim)}
        if m2long is True:
            labels5.append({"label":":sL3","target_wave":"M(-1)","destination":"M(-1).structure_list","tier":"CONDITIONAL","reason":"M(-2) longer than M(-1)"})
        elif m2long is None:
            variant5["M(-1)_sL3_branch"]="UNKNOWN_MISSING_M(-2)_OR_M(-1)_LENGTH"
    out.append(_predicate("CH3-R1A-05","1a-5",p5,labels5,variant_status=variant5))

    # 1a-6: warn on both x-wave locations; suppress M0-end alternative only when
    # the source's explicit M(-2)>M(-1) exclusion is proven.
    p6 = _all(_bool(e,"m0_m2_approximately_equal_price_time_or_618_related"),
              _ratio_lt("m3_length","m1_length",1.618,e),
              _bool(e,"m3_plus_one_time_unit_completely_retraced"),
              _bool(e,"m3_plus_one_unit_retraced_same_or_less_time"))
    labels6=[]
    variant6=None
    if p6:
        m2long = _gt(e,"m_minus_2_length","m_minus_1_length")
        if m2long is not True:
            labels6.append({"label":"x:c3?","target_wave":"M0","destination":"M0.end","tier":"WARNING","reason":"Potential x-wave at M0 end"})
        else:
            variant6="M0_END_X_WAVE_EXCLUDED_BY_M(-2)>M(-1)"
        center_tier="INCREASED_LIKELIHOOD" if _ratio_lt("m3_length","m1_length",.618,e) is True else "POSSIBLE"
        labels6.extend([
            {"label":"x:c3?","target_wave":"M1_CENTER_RIGHT","destination":"M1.center.right","tier":"WARNING","likelihood":center_tier,"reason":"Potential missing x-wave at M1 center"},
            {"label":":s5","target_wave":"M1_CENTER_LEFT","destination":"M1.center.left","tier":"WARNING","reason":"Paired with center x-wave warning per source"},
        ])
    out.append(_predicate("CH3-R1A-06","1a-6",p6,labels6 or None,note="Do not select among x-wave locations here; these are grouping warnings only." if p6 else None,variant_status=variant6))

    # 1a-7: qualitative pattern distinction and price-range separation are explicit.
    p7 = _all(_bool(e,"m0_m2_obviously_different_price_or_time"), _bool(e,"m0_m2_do_not_share_similar_price_range"),
              _bool(e,"m1_not_shortest_of_m_minus_1_m1_m3"))
    out.append(_predicate("CH3-R1A-07","1a-7",p7,note="Larger Trending Impulse possibility; retain previously placed :5." if p7 else None))
    return out


def _r1b(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[_predicate("CH3-R1B-01","1b-0",True,[{"label":":5","target_wave":"M1","destination":"M1.end","tier":"PREFERRED"}])]
    p1 = _all(_ratio("m_minus_1_length","m0_length",1.0,1.618,e),
              None if _bool(e,"m4_exceeds_m0_end") is None else not _bool(e,"m4_exceeds_m0_end"))
    out.append(_predicate("CH3-R1B-02","1b-1",p1,[
        {"label":":s5","target_wave":"M1","destination":"M1.end","tier":"ALTERNATE"},
        {"label":"x:c3?","target_wave":"M2","destination":"M2.end","tier":"WARNING","reason":"M2 is candidate x-wave"},
    ] if p1 else None))
    p2 = _all((_num(e,"m0_monowave_count") is not None and _num(e,"m0_monowave_count") > 3) if _num(e,"m0_monowave_count") is not None else None,
              _bool(e,"m1_minus_one_time_unit_retraces_all_m0"),
              _bool(e,"m1_minus_one_time_unit_retrace_same_or_less_time"))
    out.append(_predicate("CH3-R1B-03","1b-2",p2,note="M0 might conclude an important Elliott pattern; chart note only." if p2 else None))
    p3 = _all(_bool(e,"m2_shares_price_range_with_m0"),_gt(e,"m3_length","m1_length"),
              _bool(e,"m3_more_vertical_than_m1"),_le(e,"m3_duration","m1_duration"),_gt(e,"m_minus_1_length","m1_length"))
    out.append(_predicate("CH3-R1B-04","1b-3",p3,[{"label":":sL3","target_wave":"M1","destination":"M1.structure_list","tier":"CONDITIONAL"}] if p3 else None))
    p4 = _all(_bool(e,"m2_shares_price_range_with_m0"),_gt(e,"m3_length","m1_length"),
              _bool(e,"m3_more_vertical_than_m1"),_le(e,"m3_duration","m1_duration"),
              _lt(e,"m_minus_1_length","m1_length"),_bool(e,"m0_m2_obviously_different_price_or_time"),
              _bool(e,"m4_or_m4_through_m6_returns_to_m1_beginning"),
              _eq_ratio("m4_return_duration","m1_through_m3_duration",.5,e))
    out.append(_predicate("CH3-R1B-05","1b-4",p4,[{"label":":c3","target_wave":"M3","destination":"M3.structure_list","tier":"CONDITIONAL","formation_note":"Possible 5th Extension Terminal completion with M3"}] if p4 else None))
    p5 = _all(_lt(e,"m3_length","m1_length"),_bool(e,"m2_shares_price_range_with_m0"),
              _gt(e,"m_minus_1_length","m0_length"),_bool(e,"m1_not_shortest_of_m_minus_1_m1_m3"),
              _bool(e,"return_from_m3_end_to_m1_start_or_beyond"),
              _le(e,"return_duration","half_m_minus_1_through_m3_duration"))
    out.append(_predicate("CH3-R1B-06","1b-5",p5,[{"label":":c3","target_wave":"M1","destination":"M1.end","tier":"CONDITIONAL"}] if p5 else None))
    return out


def _r1c(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[_predicate("CH3-R1C-01","1c-0",True,[{"label":":5","target_wave":"M1","destination":"M1.end","tier":"PREFERRED"}])]
    m0,m1=_num(e,"m0_length"),_num(e,"m1_length")
    approx_price = None if m0 is None or m1 is None or m1<=0 else abs(Decimal(str(m0))-Decimal(str(m1))) / Decimal(str(m1)) <= Decimal("0.10")
    p1 = _all(approx_price,_bool(e,"m0_m1_time_equal_or_618_related"),_gt(e,"m3_length","m1_length"),
              _bool(e,"m3_more_vertical_than_m1"),
              _any(_ge(e,"m2_duration","m0_duration"),_ge(e,"m2_duration","m1_duration")),
              _bool(e,"m2_very_close_to_382_of_m1"),_bool(e,"m0_has_F3_structure_choice"))
    out.append(_predicate("CH3-R1C-02","1c-1",p1,[{"label":"[:c3]","target_wave":"M1","destination":"M1.structure_list","tier":"RISKY_ALTERNATE","reason":"Source explicitly describes this choice as risky; Fibonacci termination is a preference, not a required predicate."}] if p1 else None))
    retrace=_num(e,"m3_retracement_fraction")
    retrace_ok = None if retrace is None else (retrace >= 1.0 or retrace <= .618)
    p2 = _all(_gt(e,"m3_length","m1_length"),_bool(e,"m3_more_vertical_than_m1"),retrace_ok,
              _bool(e,"m2_very_close_to_382_of_m1"),_bool(e,"m0_has_c3_structure_choice"),
              _gt(e,"m_minus_3_length","m_minus_2_length"),
              _any(_gt(e,"m_minus_2_length","m0_length"),_gt(e,"m_minus_1_length","m0_length")))
    out.append(_predicate("CH3-R1C-03","1c-2",p2,[{"label":"(:sL3)","target_wave":"M1","destination":"M1.structure_list","tier":"LOWER_LIKELIHOOD_ALTERNATE","reason":"Source states this is less likely than the :5 already placed."}] if p2 else None))
    return out


def _r1d(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [_predicate("CH3-R1D-01","1d-0",True,[{"label":":5","target_wave":"M1","destination":"M1.end","tier":"ONLY_STATED_POSSIBILITY"}])]


def evaluate_rule1_preconstructive(rule_identifier: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate Rule 1 Condition a-d; unknown evidence is never coerced false.

    `rule_identifier` must be the output of `identify_rule`. Candidate annotations
    include destination role and exact relative placement. The caller retains all
    alternatives. No canonical label is selected or written into the input.
    """
    if not isinstance(rule_identifier, Mapping) or not isinstance(evidence, Mapping):
        raise TypeError("rule_identifier and evidence must be mappings")
    if rule_identifier.get("rule") != 1:
        return {"status":"NOT_APPLICABLE_RULE_NOT_1","predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    condition = rule_identifier.get("condition")
    handlers={"a":_r1a,"b":_r1b,"c":_r1c,"d":_r1d}
    if condition not in handlers:
        return {"status":"UNKNOWN_RULE1_CONDITION","condition":condition,"predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    predicates=handlers[condition](evidence)
    all_labels=[]
    for p in predicates:
        if p["truth_value"] is True:
            all_labels.extend(p["active_candidate_labels"])
    candidate_labels=[x for x in all_labels if x.get("tier") in {"PREFERRED","ONLY_STATED_POSSIBILITY"}]
    conditional_labels=[x for x in all_labels if x not in candidate_labels]
    unknown=[p["predicate_id"] for p in predicates if p["truth_value"] is None]
    triggered=[p["predicate_id"] for p in predicates if p["truth_value"] is True]
    return {
        "status":"RULE1_PRECONSTRUCTIVE_EVALUATED_WITH_UNKNOWN_PRESERVED",
        "engine_version":ENGINE_VERSION,
        "rule":1,"condition":condition,"rule_condition":f"R1{condition}",
        "predicates":predicates,
        "counts":{
            "TRUE":sum(1 for p in predicates if p["truth_value"] is True),
            "FALSE":sum(1 for p in predicates if p["truth_value"] is False),
            "UNKNOWN":sum(1 for p in predicates if p["truth_value"] is None),
        },
        "candidate_labels":candidate_labels,
        "conditional_labels":conditional_labels,
        "annotations":[{"predicate_id":p["predicate_id"],"note":p["note"],"variant_status":p["variant_status"]} for p in predicates if p.get("note") or p.get("variant_status")],
        "triggered_predicate_ids":triggered,
        "unknown_predicate_ids":unknown,
        "indexed_predicates_for_condition":len(predicates),
        "source_exact_executable_predicates_for_rule1":17,
        "source_pdf_sha256":SOURCE_PDF_SHA256,
        "authority":AUTHORITY,
        "structural_mutation_allowed":False,
        "canonical_label":None,
        "certification":"NONE",
        "qualitative_evidence_policy":"QUALITATIVE_SOURCE_TERMS_REQUIRE_EXPLICIT_INPUT_FLAGS; NO_NUMERIC_PROXY_INVENTED",
    }
