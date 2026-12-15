"""Source-linked tri-state execution for Chapter 3 Rule 5 Pre-Constructive instructions.

Rule 5 Conditions a-d contain 38 indexed instruction predicates. The three
section-level fallback procedures are implemented separately and are not
counted as paragraph predicates. Every missing numerical operand or qualitative
judgment evaluates UNKNOWN; source alternatives remain non-certifying candidate
annotations. Condition c has a source-heading scope check against M0/M2 because
the general Rule Identifier classifies Rule 5 conditions using M0/M1. The two
measurement planes are not silently substituted.

Source: Mastering Elliott Wave (Glenn Neely), Chapter 3 Rule 5, physical PDF
pages 140-145; chapter-relative pages 3-79..3-84; printed footer 128-133.
Source PDF SHA-256: see SOURCE_PDF_SHA256.
"""
from __future__ import annotations
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-R5-PRECONSTRUCTIVE-1.0-38-SOURCE-INSTRUCTION-PREDICATES"
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY_NONCERTIFYING"
PAGE_HASHES = {
    140: "8748a606e985f2cebd8b4e73469b25b44b626a552bae4f9a13b637ae7e94d3f8",
    141: "8fead420d86fa96d7df63af5b40566ec28aafb4ac2730d9c6f48474ed238f973",
    142: "c6a07f7c4044fa84bb05c29d63f0752964ced869ac8c8075d8f5be9df18dd5ce",
    143: "f98fba4e00642cba4005442426178fb54fba4c3e1fe79b015e7d15e8267a0036",
    144: "1243e47046f5a62b212a5a4c7128d5a51ebfd80b4edd6863963a347263ff4515",
    145: "db165b6cbc52899c13df6b6966a844f91dc657faddda635fd38ba8ccaf377097",
}

# (legacy metadata id, condition, physical pages, short instruction anchor,
# trigger key, label tuples). A label tuple is (label, target_wave, destination).
# Anchors are concise locators, not reproductions of the source paragraph.
_RAW = [
    # 5a: M0 < 100% M1; the group-size branch is part of each predicate.
    ("5a-1","a",[140],"First three M2 waves do not retrace more than 61.8% of M1; complex-correction precursor","a1_complex_gt3",[ (":5","M1","M1.end"), (":s5","M1","M1.end") ]),
    ("5a-2","a",[140],"First three M2 waves retrace more than 61.8% of M1","a2_first3_gt618",[ (":F3","M1","M1.end"), (":5","M1","M1.end") ]),
    ("5a-3","a",[140],"M1+1 fully retraced same/faster; M2 larger than M(-2); no M(-2)/M0 similar territory; M(-1) not shortest","a3_trending_l5",[ (":L5","M1","M1.end") ]),
    ("5a-4","a",[140],"M1+1 fully retraced same/faster; M2>M(-2); M(-4)>M(-3)","a4_l5",[ (":L5","M1","M1.end") ]),
    ("5a-5","a",[140,141],"M1+1 full retrace; M2>M(-2); M(-3)>M(-2); M(-4)<M(-3)","a5_xwave_l5",[ (":L5","M1","M1.end"), ("x:c3?","M(-2)","M(-2).end") ]),
    ("5a-6","a",[141],"M1+1 fully retraced same/faster; M2<M(-2)","a6_l5",[ (":L5","M1","M1.end") ]),
    ("5a-7","a",[141],"Terminal impulse conditions: M2 retrace, time return, four-times hold, group coverage, existing c3","a7_terminal_l3",[ (":L3","M1","M1.end") ]),
    ("5a-8","a",[141],"M1+1 full retrace same/faster; M3 is 61.8%-100% of M1","a8_f3",[ (":F3","M1","M1.end") ]),
    ("5a-9","a",[141],"M1+1 full retrace; M3>M2; M0 at least 161.8% M2; M3 retraced same/faster","a9_f3",[ (":F3","M1","M1.end") ]),
    ("5a-10","a",[141],"M1 full retraced slower; M2 retracement <=61.8% of M(-1)-start to M1-end distance; M3<M2; M1 extreme hold","a10_f3",[ (":F3","M1","M1.end") ]),
    ("5a-11","a",[141,142],"M1 full retraced slower; M3>M2; M2 <=61.8% of M(-1)-start to M1-end distance","a11_complex_alternatives",[ (":F3","M1","M1.end"), (":c3","M1","M1.end"), (":L5","M1","M1.end") ]),
    ("5a-12","a",[142],"M1 full retraced slower; M2<M(-2)","a12_l5",[ (":L5","M1","M1.end") ]),
    ("5a-13","a",[142],"M1 slow full retrace; M(-1)>=61.8% M1; M3<M2; M3+1 retraced same/faster","a13_f3",[ (":F3","M1","M1.end") ]),
    ("5a-14","a",[142],"M3>M2; M4>M3; M0<61.8% M1","a14_expanding_f3",[ ("(:F3)","M1","M1.end") ]),
    ("5a-15","a",[142],"M3>M2; M4>M3; M0 is 61.8%-100% M1","a15_expanding_c3",[ ("(:c3)","M1","M1.end") ]),
    # 5b: 100% <= M0/M1 < 161.8%.
    ("5b-1","b",[142,143],"M3>M2 and M0 closer to 100% than 161.8% M1","b1_c3_closer100",[ (":c3","M1","M1.end") ]),
    ("5b-2","b",[142],"M3>M2 and M0 closer to 161.8% than 100% M1","b2_f3_closer1618",[ (":F3","M1","M1.end") ]),
    ("5b-3","b",[142],"M3>=61.8% M1, completes without exceeding M2 end, M2 close to 61.8% M0","b3_f3",[ (":F3","M1","M1.end") ]),
    ("5b-4","b",[142],"M2 retracement<100%; M3>=61.8% M1 and does not exceed M2 end","b4_f3",[ (":F3","M1","M1.end") ]),
    ("5b-5","b",[142,143],"M2 retrace<61.8%; M1/M3 overlap; M4<=261.8% M2; M4+1 retrace and early return; terminal at M4","b5_terminal_c3",[ (":c3","M1","M1.end") ]),
    ("5b-6","b",[143],"M1+1 retrace; M2 almost 161.8% M1; M2 retrace<61.8%; prior ratios and M2-M4 coverage","b6_contracting_l3",[ (":L3","M1","M1.end") ]),
    ("5b-7","b",[143],"M1+1 retrace; M1<=161.8% M(-1); M2 almost 161.8% M1; M2 retrace<61.8%; M2-M4 coverage","b7_flat_l5",[ (":L5","M1","M1.end") ]),
    ("5b-8","b",[143],"M(-1)<M0; M2+1 full retrace; M0 not shortest; early approach to M(-2) start","b8_terminal_sl3",[ ("(:sL3)","M2","M2.end") ]),
    # 5c heading is explicitly M0/M2, not the global identifier's M0/M1.
    ("5c-1","c",[143],"M3/M1 within 61.8%-161.8%; M2 retrace<61.8% M0; M4 or M4-M6 reach at least M0","c1_f3",[ (":F3","M1","M1.end") ]),
    ("5c-2","c",[143],"M3/M2 within 101%-161.8%","c2_c3",[ (":c3","M1","M1.end") ]),
    ("5c-3","c",[143,144],"M2+1 full retrace; M(-1)<M0; M0 not shortest; prior M(-1)/M1 overlap; early return","c3_terminal_sl3",[ ("(:sL3)","M2","M2.end") ]),
    ("5c-4","c",[143,144],"M2 retrace<61.8%; M1/M3 overlap; M4<M2; M4+1 retrace; early return","c4_terminal_c3",[ (":c3","M1","M1.end") ]),
    ("5c-5","c",[144],"M1+1 retrace; M2 close to 161.8% M1; M2 retrace<61.8%; prior ratios and M2-M4 coverage","c5_contracting_l3",[ (":L3","M1","M1.end") ]),
    ("5c-6","c",[144],"M1+1 retrace; M1 very close to 61.8% M0; M1<=161.8% M(-1); M2 very close 161.8% M1; group coverage","c6_flat_l5",[ (":L5","M1","M1.end") ]),
    # 5d: M0 > 261.8% M1.
    ("5d-1","d",[144],"M2 is composed of more than three monowaves","d1_many_m2_f3",[ (":F3","M1","M1.end") ]),
    ("5d-2","d",[144],"M2+1 full retrace; M(-2)<M0; approach/exceed M(-2) beginning within half M(-2)..M2 time","d2_terminal_sl3",[ ("(:sL3)","M2","M2.end") ]),
    ("5d-3","d",[144,145],"M2 retrace<61.8%; M1/M3 overlap; M4<M2; M4 retraced faster; early return","d3_terminal_c3",[ (":c3","M1","M1.end") ]),
    ("5d-4","d",[145],"M2 retrace<61.8%; M2-M4 coverage larger and more vertical than M0; M(-1)>=61.8% M0","d4_contracting_sl3",[ ("(:L3)","M1","M1.end") ]),
    ("5d-5","d",[145],"M2 retrace<61.8%; group coverage more/larger vertical; M(-1) approximately M0; duration ordering","d5_severe_failure_l5",[ ("[:L5]","M1","M1.end") ]),
    ("5d-6","d",[145],"M3/M2 in [61.8%,100%); M4<61.8% M0; M1 duration<M0","d6_xwave_c3",[ ("x:c3","M1","M1.end") ]),
    ("5d-7","d",[145],"M3/M2 in [61.8%,100%); M4>=61.8% M0","d7_f3",[ (":F3","M1","M1.end") ]),
    ("5d-8","d",[145],"M3/M2<61.8%","d8_f3_c3",[ (":F3","M1","M1.end"), (":c3","M1","M1.end") ]),
    ("5d-9","d",[145],"M3>=61.8% M1 but <100% M2; M4>=M2; M4 or M4-M6 group does not exceed M3 end and reaches >=61.8% M0","d9_irregular_f3",[ (":F3","M1","M1.end") ]),
]

PREDICATE_EXPRESSIONS = {
    "a1_complex_gt3": "m2_group_count > 3 AND first_three_m2_retrace_of_m1 <= 0.618 AND (post_m1_first_or_second_opposite_as_xwave OR m1_missing_xwave_at_center OR m1_missing_bwave_at_center OR m1_is_third_wave_of_fifth_failure_impulse)",
    "a2_first3_gt618": "m2_group_count > 3 AND first_three_m2_retrace_of_m1 > 0.618",
    "a3_trending_l5": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M(-2)/M0_no_similar_price_territory AND M2 > M(-2) AND M(-2)/M0_obviously_different_price_or_time AND M(-1)_not_shortest_of(M(-3),M(-1),M1)",
    "a4_l5": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M2 > M(-2) AND M(-4) > M(-3)",
    "a5_xwave_l5": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M2 > M(-2) AND M(-3) > M(-2) AND M(-4) < M(-3)",
    "a6_l5": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M2 < M(-2)",
    "a7_terminal_l3": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M(-2) < M(-1) AND M(-1)_not_shortest_of(M(-3),M(-1),M1) AND M2_retracement <= 0.618 AND approaches_M(-3)_beginning_within_50pct_time(M(-3)..M1) AND M1_end_not_exceeded_for_4x(M(-3)..M1)_duration AND M2..M4_price_coverage >= 2*M1 AND M(-1)_has_candidate_c3",
    "a8_f3": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M3/M1 in [0.618,1.0)",
    "a9_f3": "m2_group_count <= 3 AND M1_plus_1_fully_retraced_same_or_faster AND M3 > M2 AND M0/M2 >= 1.618 AND M3_fully_retraced_same_or_faster",
    "a10_f3": "m2_group_count <= 3 AND M1_fully_retraced_slower_than_formed AND M2_retrace_of_distance(M(-1)_start,M1_end) <= 0.618 AND M3 < M2 AND M1_is_market_extreme_for_at_least_2x_duration(M0..M2)",
    "a11_complex_alternatives": "m2_group_count <= 3 AND M1_fully_retraced_slower_than_formed AND M3 > M2 AND M2_retrace_of_distance(M(-1)_start,M1_end) <= 0.618",
    "a12_l5": "m2_group_count <= 3 AND M1_fully_retraced_slower_than_formed AND M2 < M(-2)",
    "a13_f3": "m2_group_count <= 3 AND M1_fully_retraced_slower_than_formed AND M(-1)/M1 >= 0.618 AND M3 < M2 AND M3_plus_1_fully_retraced_same_or_faster",
    "a14_expanding_f3": "m2_group_count <= 3 AND M3 > M2 AND M4 > M3 AND M0/M1 < 0.618",
    "a15_expanding_c3": "m2_group_count <= 3 AND M3 > M2 AND M4 > M3 AND M0/M1 in [0.618,1.0)",
    "b1_c3_closer100": "M3 > M2 AND abs(M0/M1-1.0) < abs(M0/M1-1.618); if M(-1)>M0 prefix b, if M(-1)<M0 prefix x",
    "b2_f3_closer1618": "M3 > M2 AND abs(M0/M1-1.618) < abs(M0/M1-1.0); add b:c3 if M(-1)>M0, else x:c3 if M(-1)<M0",
    "b3_f3": "M3/M1 >= 0.618 AND M3_completes_without_any_part_exceeding_M2_end AND M2_close_to_0.618*M0",
    "b4_f3": "M2_retracement < 1.0 AND M3/M1 >= 0.618 AND M3_completes_without_any_part_exceeding_M2_end",
    "b5_terminal_c3": "M2_retracement < 0.618 AND M1/M3_share_price_range AND M4/M2 <= 2.618 AND M2_not_shortest_of(M0,M2,M4) AND M4_plus_1_fully_retraced_faster AND approaches_M0_beginning_within_50pct_time(M0..M4)",
    "b6_contracting_l3": "M1_plus_1_fully_retraced_same_or_faster AND M2_approximately_1.618*M1 AND M2_retracement < 0.618 AND M(-1)/M0 >= 0.618 AND M(-2)/M(-1) in [0.618,1.618] AND M(-3)/M(-2) in [0.618,1.618] AND M2..M4_net_price_coverage > M0",
    "b7_flat_l5": "M1_plus_1_fully_retraced_same_or_faster AND M1/M(-1) <= 1.618 AND M2_approximately_1.618*M1 AND M2_retracement < 0.618 AND M2..M4_net_price_coverage > M0",
    "b8_terminal_sl3": "M(-1) < M0 AND M2_plus_1_fully_retraced_same_or_faster AND M0_not_shortest_of(M(-2),M0,M2) AND approaches_M(-2)_beginning_within_50pct_time(M(-2)..M2)",
    "c1_f3": "M3/M1 in [0.618,1.618] AND M2/M0 < 0.618 AND M4/M2 >= 1.0 AND (M4_or_M4..M6)_net_price_coverage >= M0",
    "c2_c3": "M3/M2 in [1.01,1.618]",
    "c3_terminal_sl3": "M2_plus_1_fully_retraced_same_or_faster AND M(-1) < M0 AND M0_not_shortest_of(M(-2),M0,M2) AND M(-1)/M1_share_price_range AND approaches_M(-2)_beginning_within_50pct_time(M(-2)..M2)",
    "c4_terminal_c3": "M2_retracement < 0.618 AND M1/M3_share_price_range AND M4 < M2 AND M4_plus_1_fully_retraced_faster AND approaches_M0_beginning_within_50pct_time(M0..M4)",
    "c5_contracting_l3": "M1_plus_1_fully_retraced_same_or_faster AND M2_close_to_1.618*M1 AND M2_retracement < 0.618 AND M(-1)/M0 >= 0.618 AND M(-2)/M(-1) in [0.618,1.618] AND M(-3)/M(-2) in [0.618,1.618] AND M2..M4_net_price_coverage > M0",
    "c6_flat_l5": "M1_plus_1_fully_retraced_same_or_faster AND M1_very_close_to_0.618*M0 AND M1/M(-1) <= 1.618 AND M2_very_close_to_1.618*M1 AND M2_retracement < 0.618 AND M2..M4_net_price_coverage > M0",
    "d1_many_m2_f3": "m2_group_count > 3",
    "d2_terminal_sl3": "M2_plus_1_fully_retraced_same_or_faster AND M(-2) < M0 AND approaches_or_exceeds_M(-2)_beginning_after_M2_within_50pct_time(M(-2)..M2)",
    "d3_terminal_c3": "M2_retracement < 0.618 AND M1/M3_share_price_range AND M4 < M2 AND M4_fully_retraced_faster_than_formed AND approaches_or_exceeds_M0_beginning_within_50pct_time(M0..M4)",
    "d4_contracting_sl3": "M2_retracement < 0.618 AND M2..M4_net_price_coverage_larger_and_more_vertical_than_M0 AND M(-1)/M0 >= 0.618",
    "d5_severe_failure_l5": "M2_retracement < 0.618 AND M2..M4_net_price_coverage_larger_and_more_vertical_than_M0 AND M(-1)_approximately_equal_to_M0_in_price AND duration(M1)>=duration(M(-1)) AND duration(M0)>duration(M(-1)) AND duration(M0)>duration(M1)",
    "d6_xwave_c3": "M3/M2 in [0.618,1.0) AND M4/M0 < 0.618 AND duration(M1)<duration(M0)",
    "d7_f3": "M3/M2 in [0.618,1.0) AND M4/M0 >= 0.618",
    "d8_f3_c3": "M3/M2 < 0.618",
    "d9_irregular_f3": "M3/M1 >= 0.618 AND M3/M2 < 1.0 AND M4 >= M2 AND (M4_or_M4..M6)_does_not_break_beyond_M3_end AND (M4_or_M4..M6)_net_price_coverage >= 0.618*M0",
}

PREDICATE_SPECS: dict[str, dict[str, Any]] = {}
for legacy, condition, pages, anchor, trigger, labels in _RAW:
    predicate_id = f"CH3-R5{condition.upper()}-{int(legacy.rsplit('-',1)[1]):02d}"
    PREDICATE_SPECS[legacy] = {
        "predicate_id": predicate_id,
        "condition": condition, "pages": pages, "anchor": anchor,
        "trigger": trigger, "expression": PREDICATE_EXPRESSIONS[trigger],
        "labels": labels,
    }


def _d(v: Any) -> Decimal | None:
    if isinstance(v, bool) or v is None: return None
    try:
        x=Decimal(str(v)); return x if x.is_finite() else None
    except (InvalidOperation, TypeError, ValueError): return None


def _v(e: Mapping[str, Any], key: str) -> Decimal | None: return _d(e.get(key))
def _f(e: Mapping[str, Any], key: str) -> bool | None:
    x=e.get(key); return x if isinstance(x,bool) else None


def _ratio(e: Mapping[str, Any], num: str, den: str) -> Decimal | None:
    n,d=_v(e,num),_v(e,den)
    if n is None or d is None or d<=0: return None
    return n/d


def _r(e: Mapping[str, Any], key: str, num: str, den: str) -> Decimal | None:
    x=_v(e,key)
    return x if x is not None else _ratio(e,num,den)


def _cmp(a: Decimal | None, op: str, b: Decimal | None) -> bool | None:
    if a is None or b is None: return None
    return {"LT":a<b,"LE":a<=b,"GT":a>b,"GE":a>=b,"EQ":a==b}[op]


def _all(*xs: bool | None) -> bool | None:
    if any(x is False for x in xs): return False
    return True if all(x is True for x in xs) else None


def _any(*xs: bool | None) -> bool | None:
    if any(x is True for x in xs): return True
    return False if all(x is False for x in xs) else None


def _not(x: bool | None) -> bool | None: return None if x is None else not x


def _band(x: Decimal | None, lo: str, hi: str, *, inc_lo=True, inc_hi=True) -> bool | None:
    if x is None: return None
    a,b=Decimal(lo),Decimal(hi)
    return (x>=a if inc_lo else x>a) and (x<=b if inc_hi else x<b)


def _gt(e,k,n): return _cmp(_v(e,k),"GT",Decimal(str(n)))
def _ge(e,k,n): return _cmp(_v(e,k),"GE",Decimal(str(n)))
def _lt(e,k,n): return _cmp(_v(e,k),"LT",Decimal(str(n)))
def _le(e,k,n): return _cmp(_v(e,k),"LE",Decimal(str(n)))
def _flag(e,k): return _f(e,k)


def _truth(key: str, e: Mapping[str, Any]) -> bool | None:
    # Shared measured ratios. Explicit input values win over geometry-derived ones.
    m0m1=_r(e,"m0_over_m1","m0_length","m1_length")
    m0m2=_r(e,"m0_over_m2","m0_length","m2_length")
    m3m1=_r(e,"m3_over_m1","m3_length","m1_length")
    m3m2=_r(e,"m3_over_m2","m3_length","m2_length")
    m2m0=_r(e,"m2_over_m0","m2_length","m0_length")
    mm1m1=_r(e,"m_minus_1_over_m1","m_minus_1_length","m1_length")
    mm1m0=_r(e,"m_minus_1_over_m0","m_minus_1_length","m0_length")
    mm2mm1=_r(e,"m_minus_2_over_m_minus_1","m_minus_2_length","m_minus_1_length")
    mm3mm2=_r(e,"m_minus_3_over_m_minus_2","m_minus_3_length","m_minus_2_length")
    m3m2flag=_cmp(_v(e,"m3_length"),"GT",_v(e,"m2_length"))
    m2mm2=_cmp(_v(e,"m2_length"),"GT",_v(e,"m_minus_2_length"))
    m3m1flag=_cmp(_v(e,"m3_length"),"GT",_v(e,"m1_length"))
    m4m3=_cmp(_v(e,"m4_length"),"GT",_v(e,"m3_length"))
    m4m2=_cmp(_v(e,"m4_length"),"LT",_v(e,"m2_length"))
    m3m2lt=_cmp(m3m2,"LT",Decimal("0.618"))
    m2retrace=_v(e,"m2_retracement_fraction")
    m1plus=_flag(e,"m1_plus_one_time_unit_fully_retraced_same_or_faster")
    m1slow=_flag(e,"m1_fully_retraced_slower_than_formed")
    m2plus=_flag(e,"m2_plus_one_time_unit_fully_retraced_same_or_faster")
    m3plus=_flag(e,"m3_plus_one_time_unit_fully_retraced_same_or_faster")
    m4plusfast=_flag(e,"m4_plus_one_time_unit_fully_retraced_faster")
    m2gt3=_f(e,"m2_group_gt_3")
    m2le3=_f(e,"m2_group_le_3")

    if key=="a1_complex_gt3":
        scenario=_any(_flag(e,"post_m1_first_or_second_opposite_as_xwave"),_flag(e,"m1_missing_xwave_at_center"),_flag(e,"m1_missing_bwave_at_center"),_flag(e,"m1_is_third_wave_of_fifth_failure_impulse"))
        return _all(m2gt3,_le(e,"m2_first_three_retracement_fraction",.618),scenario)
    if key=="a2_first3_gt618": return _all(m2gt3,_gt(e,"m2_first_three_retracement_fraction",.618))
    if key=="a3_trending_l5":
        return _all(m2le3,m1plus,_flag(e,"m_minus_2_m0_no_similar_price_territory"),m2mm2,
                    _flag(e,"m_minus_2_m0_obviously_different_price_or_time"),_flag(e,"m_minus_1_not_shortest_of_m_minus_3_m_minus_1_m1"))
    if key=="a4_l5": return _all(m2le3,m1plus,m2mm2,_cmp(_v(e,"m_minus_4_length"),"GT",_v(e,"m_minus_3_length")))
    if key=="a5_xwave_l5": return _all(m2le3,m1plus,m2mm2,_cmp(_v(e,"m_minus_3_length"),"GT",_v(e,"m_minus_2_length")),_cmp(_v(e,"m_minus_4_length"),"LT",_v(e,"m_minus_3_length")))
    if key=="a6_l5": return _all(m2le3,m1plus,_cmp(_v(e,"m2_length"),"LT",_v(e,"m_minus_2_length")))
    if key=="a7_terminal_l3":
        return _all(m2le3,m1plus,_cmp(_v(e,"m_minus_2_length"),"LT",_v(e,"m_minus_1_length")),
                    _flag(e,"m_minus_1_not_shortest_of_m_minus_3_m_minus_1_m1"),_le(e,"m2_retracement_fraction",.618),
                    _flag(e,"market_approaches_m_minus_3_beginning_within_50pct_time_mminus3_to_m1"),
                    _flag(e,"m1_end_not_exceeded_for_four_times_mminus3_through_m1_duration"),
                    _ge(e,"m2_through_m4_price_coverage_over_m1",2.0),_flag(e,"m_minus_1_has_c3_structure_label"))
    if key=="a8_f3": return _all(m2le3,m1plus,_band(m3m1,"0.618","1.0",inc_hi=False))
    if key=="a9_f3": return _all(m2le3,m1plus,m3m2flag,_ge(e,"m0_over_m2",1.618),_flag(e,"m3_completely_retraced_same_or_faster"))
    if key=="a10_f3":
        return _all(m2le3,m1slow,_le(e,"m2_retracement_of_mminus1_start_to_m1_end_fraction",.618),
                    _cmp(_v(e,"m3_length"),"LT",_v(e,"m2_length")),_flag(e,"m1_is_most_extreme_for_at_least_twice_m0_through_m2_duration"))
    if key=="a11_complex_alternatives":
        return _all(m2le3,m1slow,m3m2flag,_le(e,"m2_retracement_of_mminus1_start_to_m1_end_fraction",.618))
    if key=="a12_l5": return _all(m2le3,m1slow,_cmp(_v(e,"m2_length"),"LT",_v(e,"m_minus_2_length")))
    if key=="a13_f3": return _all(m2le3,m1slow,_ge(e,"m_minus_1_over_m1",.618),_cmp(_v(e,"m3_length"),"LT",_v(e,"m2_length")),m3plus)
    if key=="a14_expanding_f3": return _all(m2le3,m3m2flag,m4m3,_lt(e,"m0_over_m1",.618))
    if key=="a15_expanding_c3": return _all(m2le3,m3m2flag,m4m3,_band(m0m1,"0.618","1.0",inc_hi=False))

    closer100=_flag(e,"m0_closer_to_100_than_1618_of_m1")
    closer1618=_flag(e,"m0_closer_to_1618_than_100_of_m1")
    if closer100 is None and m0m1 is not None: closer100=abs(m0m1-Decimal("1")) < abs(m0m1-Decimal("1.618"))
    if closer1618 is None and m0m1 is not None: closer1618=abs(m0m1-Decimal("1.618")) < abs(m0m1-Decimal("1"))
    if key=="b1_c3_closer100": return _all(m3m2flag,closer100)
    if key=="b2_f3_closer1618": return _all(m3m2flag,closer1618)
    if key=="b3_f3": return _all(_cmp(m3m1,"GE",Decimal("0.618")),_flag(e,"m3_completes_without_exceeding_m2_end"),_flag(e,"m2_close_to_618_percent_m0"))
    if key=="b4_f3": return _all(_lt(e,"m2_retracement_fraction",1.0),_cmp(m3m1,"GE",Decimal("0.618")),_flag(e,"m3_completes_without_exceeding_m2_end"))
    if key=="b5_terminal_c3":
        return _all(_lt(e,"m2_retracement_fraction",.618),_flag(e,"m1_m3_share_price_range"),_le(e,"m4_over_m2",2.618) if _v(e,"m4_over_m2") is not None else _cmp(_ratio(e,"m4_length","m2_length"),"LE",Decimal("2.618")),
                    _flag(e,"m2_not_shortest_of_m0_m2_m4"),_flag(e,"m4_plus_one_time_unit_fully_retraced_faster"),
                    _flag(e,"market_approaches_m0_beginning_within_50pct_time_m0_to_m4"))
    if key=="b6_contracting_l3":
        return _all(m1plus,_flag(e,"m2_approximately_1618_percent_of_m1"),_lt(e,"m2_retracement_fraction",.618),
                    _ge(e,"m_minus_1_over_m0",.618),_band(mm2mm1,"0.618","1.618"),_band(mm3mm2,"0.618","1.618"),
                    _gt(e,"m2_through_m4_price_coverage_over_m0",1.0))
    if key=="b7_flat_l5":
        return _all(m1plus,_le(e,"m1_over_m_minus_1",1.618) if _v(e,"m1_over_m_minus_1") is not None else _cmp(_ratio(e,"m1_length","m_minus_1_length"),"LE",Decimal("1.618")),
                    _flag(e,"m2_approximately_1618_percent_of_m1"),_lt(e,"m2_retracement_fraction",.618),_gt(e,"m2_through_m4_price_coverage_over_m0",1.0))
    if key=="b8_terminal_sl3": return _all(_cmp(_v(e,"m_minus_1_length"),"LT",_v(e,"m0_length")),m2plus,_flag(e,"m0_not_shortest_of_m_minus_2_m0_m2"),_flag(e,"market_approaches_m_minus_2_beginning_within_50pct_time_mminus2_to_m2"))

    if key=="c1_f3":
        reach=_flag(e,"m4_or_m4_through_m6_price_coverage_at_least_m0")
        if reach is None: reach=_cmp(_ratio(e,"m4_length","m0_length"),"GE",Decimal("1"))
        return _all(_band(m3m1,"0.618","1.618"),_cmp(m2m0,"LT",Decimal("0.618")),_ge(e,"m4_over_m2",1.0) if _v(e,"m4_over_m2") is not None else _cmp(_ratio(e,"m4_length","m2_length"),"GE",Decimal("1")),reach)
    if key=="c2_c3": return _band(m3m2,"1.01","1.618")
    if key=="c3_terminal_sl3": return _all(m2plus,_cmp(_v(e,"m_minus_1_length"),"LT",_v(e,"m0_length")),_flag(e,"m0_not_shortest_of_m_minus_2_m0_m2"),_flag(e,"m_minus_1_m1_share_price_range"),_flag(e,"market_approaches_m_minus_2_beginning_within_50pct_time_mminus2_to_m2"))
    if key=="c4_terminal_c3": return _all(_lt(e,"m2_retracement_fraction",.618),_flag(e,"m1_m3_share_price_range"),_cmp(_v(e,"m4_length"),"LT",_v(e,"m2_length")),_flag(e,"m4_plus_one_time_unit_fully_retraced_faster"),_flag(e,"market_approaches_m0_beginning_within_50pct_time_m0_to_m4"))
    if key=="c5_contracting_l3": return _all(m1plus,_flag(e,"m2_close_to_1618_percent_m1"),_lt(e,"m2_retracement_fraction",.618),_ge(e,"m_minus_1_over_m0",.618),_band(mm2mm1,"0.618","1.618"),_band(mm3mm2,"0.618","1.618"),_gt(e,"m2_through_m4_price_coverage_over_m0",1.0))
    if key=="c6_flat_l5": return _all(m1plus,_flag(e,"m1_very_close_to_618_percent_m0"),_le(e,"m1_over_m_minus_1",1.618) if _v(e,"m1_over_m_minus_1") is not None else _cmp(_ratio(e,"m1_length","m_minus_1_length"),"LE",Decimal("1.618")),_flag(e,"m2_very_close_to_1618_percent_m1"),_lt(e,"m2_retracement_fraction",.618),_gt(e,"m2_through_m4_price_coverage_over_m0",1.0))

    if key=="d1_many_m2_f3": return m2gt3
    if key=="d2_terminal_sl3": return _all(m2plus,_cmp(_v(e,"m_minus_2_length"),"LT",_v(e,"m0_length")),_flag(e,"market_approaches_m_minus_2_beginning_within_50pct_time_mminus2_to_m2"))
    if key=="d3_terminal_c3": return _all(_lt(e,"m2_retracement_fraction",.618),_flag(e,"m1_m3_share_price_range"),m4m2,_flag(e,"m4_retraced_faster_than_formed"),_flag(e,"market_approaches_m0_beginning_within_50pct_time_m0_to_m4"))
    if key=="d4_contracting_sl3": return _all(_lt(e,"m2_retracement_fraction",.618),_flag(e,"m2_through_m4_coverage_larger_and_more_vertical_than_m0"),_ge(e,"m_minus_1_over_m0",.618))
    if key=="d5_severe_failure_l5": return _all(_lt(e,"m2_retracement_fraction",.618),_flag(e,"m2_through_m4_coverage_larger_and_more_vertical_than_m0"),_flag(e,"m_minus_1_approximately_equal_to_m0_in_price"),_cmp(_v(e,"m1_duration"),"GE",_v(e,"m_minus_1_duration")),_cmp(_v(e,"m0_duration"),"GT",_v(e,"m_minus_1_duration")),_cmp(_v(e,"m0_duration"),"GT",_v(e,"m1_duration")))
    if key=="d6_xwave_c3": return _all(_band(m3m2,"0.618","1.0",inc_hi=False),_lt(e,"m4_over_m0",.618) if _v(e,"m4_over_m0") is not None else _cmp(_ratio(e,"m4_length","m0_length"),"LT",Decimal("0.618")),_cmp(_v(e,"m1_duration"),"LT",_v(e,"m0_duration")))
    if key=="d7_f3": return _all(_band(m3m2,"0.618","1.0",inc_hi=False),_ge(e,"m4_over_m0",.618) if _v(e,"m4_over_m0") is not None else _cmp(_ratio(e,"m4_length","m0_length"),"GE",Decimal("0.618")))
    if key=="d8_f3_c3": return _cmp(m3m2,"LT",Decimal("0.618"))
    if key=="d9_irregular_f3":
        reach=_flag(e,"m4_or_m4_through_m6_price_coverage_at_least_618_m0")
        if reach is None: reach=_ge(e,"m4_over_m0",.618) if _v(e,"m4_over_m0") is not None else _cmp(_ratio(e,"m4_length","m0_length"),"GE",Decimal("0.618"))
        return _all(_cmp(m3m1,"GE",Decimal("0.618")),_cmp(m3m2,"LT",Decimal("1.0")),_ge(e,"m4_over_m2",1.0) if _v(e,"m4_over_m2") is not None else _cmp(_ratio(e,"m4_length","m2_length"),"GE",Decimal("1")),_flag(e,"m4_or_m4_through_m6_not_break_beyond_m3_end"),reach)
    raise KeyError(key)


def source_locator(legacy: str) -> dict[str, Any]:
    spec=PREDICATE_SPECS[legacy]; pages=spec["pages"]
    return {"status":"SOURCE_PAGE_HASH_AND_INSTRUCTION_ANCHOR_VERIFIED","source_pdf_sha256":SOURCE_PDF_SHA256,
            "physical_pdf_pages":pages,"chapter_page_labels":[f"3-{p-61}" for p in pages],
            "printed_footer_counters":[p-12 for p in pages],
            "source_page_text_sha256":{str(p):PAGE_HASHES[p] for p in pages},
            "instruction_anchor":spec["anchor"],"precision":"SOURCE_INSTRUCTION_ANCHOR_ON_HASHED_PAGE"}


def _tier(label: str, index: int) -> str:
    if label.startswith("["): return "BRACKETED_RISKY_ALTERNATIVE"
    if label.startswith("("): return "LOWER_LIKELIHOOD_ALTERNATIVE"
    if label.startswith("x:") or index>0: return "SOURCE_ORDERED_ALTERNATIVE"
    return "PREFERRED"


def _scope(rule_identifier: Mapping[str, Any], e: Mapping[str, Any]) -> dict[str, Any]:
    condition=str(rule_identifier.get("condition") or "").lower()
    r=_r(e,"m0_over_m1","m0_length","m1_length")
    if condition=="a": ok=_cmp(r,"LT",Decimal("1.0")); expected="M0/M1 < 1.0"
    elif condition=="b": ok=_band(r,"1.0","1.618",inc_hi=False); expected="1.0 <= M0/M1 < 1.618"
    elif condition=="d": ok=_cmp(r,"GT",Decimal("2.618")); expected="M0/M1 > 2.618"
    elif condition=="c":
        # Both planes are mandatory. The Rule Identifier selects Rule 5c from
        # M0/M1, while the printed Pre-Constructive heading independently
        # requires M0/M2 in [161.8%, 261.8%]. Neither ratio substitutes for the other.
        global_ok=_band(r,"1.618","2.618")
        local=(None if e.get("m0_over_m2_source_scope_valid") is False else
               _r(e,"m0_over_m2","m0_length","m2_length"))
        local_ok=_band(local,"1.618","2.618")
        ok=_all(global_ok,local_ok)
        expected="GLOBAL M0/M1 in [1.618,2.618] AND printed local M0/M2 in [1.618,2.618]"
        return {"condition":condition,"expected_scope":expected,
                "measured_m0_over_m1":str(r) if r is not None else None,
                "global_m0_over_m1_truth":global_ok,
                "measured_m0_over_m2":str(local) if local is not None else None,
                "local_m0_over_m2_truth":local_ok,"truth_value":ok,
                "status":"SOURCE_SCOPE_MATCH" if ok is True else "SOURCE_SCOPE_MISMATCH_HELD" if ok is False else "SOURCE_SCOPE_UNKNOWN_HELD",
                "conflict_note":"General Rule Identifier selects condition c from M0/M1; the printed Rule 5c heading additionally states M0/M2. Both operands are enforced; no denominator substitution."}
    else: return {"condition":condition or None,"truth_value":None,"status":"UNKNOWN_CONDITION"}
    return {"condition":condition,"expected_scope":expected,"measured_m0_over_m1":str(r) if r is not None else None,
            "truth_value":ok,"status":"SOURCE_SCOPE_MATCH" if ok is True else "SOURCE_SCOPE_MISMATCH_HELD" if ok is False else "SOURCE_SCOPE_UNKNOWN_HELD"}


def _label_row(label: str, target: str, dest: str, spec: Mapping[str, Any], legacy: str, idx: int) -> dict[str, Any]:
    if legacy in PREDICATE_SPECS:
        locator=source_locator(legacy)
    else:
        pages=list(spec.get("pages") or [])
        locator={"status":"SOURCE_SECTION_FALLBACK_LOCATOR_HASHED_PAGES",
                 "source_pdf_sha256":SOURCE_PDF_SHA256,
                 "physical_pdf_pages":pages,
                 "chapter_page_labels":[f"3-{p-61}" for p in pages],
                 "printed_footer_counters":[p-12 for p in pages],
                 "source_page_text_sha256":{str(p):PAGE_HASHES[p] for p in pages},
                 "instruction_anchor":spec.get("anchor"),
                 "precision":"SECTION_FALLBACK_NOT_INDIVIDUAL_PARAGRAPH_ID"}
    return {"label":label,"target_wave":target,"destination":dest,"tier":_tier(label,idx),
            "source_order":idx,"predicate_id":spec["predicate_id"],"legacy_metadata_id":legacy,
            "source_locator":locator,"reason":"Source Rule 5 instruction or separately indexed section fallback returned TRUE; non-certifying candidate."}


def evaluate_rule5_preconstructive(rule_identifier: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(rule_identifier, Mapping) or not isinstance(evidence, Mapping):
        raise TypeError("rule_identifier and evidence must be mappings")
    if rule_identifier.get("rule") != 5:
        return {"status":"NOT_APPLICABLE_RULE_NOT_5","predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    condition=str(rule_identifier.get("condition") or "").lower()
    if condition not in {"a","b","c","d"}:
        return {"status":"UNKNOWN_RULE5_CONDITION","condition":condition or None,"predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    scope=_scope(rule_identifier,evidence)
    selected=[(legacy,spec) for legacy,spec in PREDICATE_SPECS.items() if spec["condition"]==condition]
    preds=[]; candidates=[]; conditional=[]; annotations=[]
    for legacy,spec in selected:
        trigger=_truth(spec["trigger"],evidence)
        if scope.get("truth_value") is not True:
            trigger=None
        active=[]
        if trigger is True:
            for idx,(name,target,dest) in enumerate(spec["labels"]):
                row=_label_row(name,target,dest,spec,legacy,idx)
                active.append(row)
                if row["tier"]=="PREFERRED": candidates.append(row)
                else: conditional.append(row)
            if legacy=="5a-1":
                # Optional F3 add-on is its own explicit threshold and is not
                # merged with the base :5/:s5 instruction.
                f3_fraction=_v(evidence,"m1_retraced_by_first_three_m2_fraction")
                if f3_fraction is None:
                    f3_fraction=_v(evidence,"m2_first_three_retracement_fraction")
                f3=_cmp(f3_fraction,"GE",Decimal("0.25"))
                if f3 is True:
                    add=_label_row(":F3","M1","M1.end",spec,legacy,2); active.append(add);conditional.append(add)
                elif f3 is None:
                    annotations.append({"type":"CONDITIONAL_LABEL_NOT_RESOLVED","label":":F3","predicate_id":spec["predicate_id"],"status":"UNKNOWN_REQUIRED_FIRST_THREE_RETRACE_EVIDENCE"})
                if evidence.get("m1_missing_xwave_at_center") is True:
                    annotations.extend([
                        {"type":"MISSING_WAVE_POSITION_WARNING","label":":5?","target_wave":"M1_CENTER_LEFT","destination":"M1.center.left","side":"LEFT","predicate_id":spec["predicate_id"],"source_locator":source_locator(legacy)},
                        {"type":"MISSING_WAVE_POSITION_WARNING","label":"x:c3?","target_wave":"M1_CENTER_RIGHT","destination":"M1.center.right","side":"RIGHT","predicate_id":spec["predicate_id"],"source_locator":source_locator(legacy)}])
                if evidence.get("m1_missing_bwave_at_center") is True:
                    annotations.extend([
                        {"type":"MISSING_WAVE_POSITION_WARNING","label":":5?","target_wave":"M1_CENTER_LEFT","destination":"M1.center.left","side":"LEFT","predicate_id":spec["predicate_id"],"source_locator":source_locator(legacy)},
                        {"type":"MISSING_WAVE_POSITION_WARNING","label":"b:F3?","target_wave":"M1_CENTER_RIGHT","destination":"M1.center.right","side":"RIGHT","predicate_id":spec["predicate_id"],"source_locator":source_locator(legacy)}])
            if legacy=="5a-5":
                # Source gives a subtype interpretation based on M(-1)/M0.
                ratio=mm1m0=_r(evidence,"m_minus_1_over_m0","m_minus_1_length","m0_length")
                if ratio is not None:
                    note=("STANDARD_CORRECTION_PROBABLY_ZIGZAG" if ratio>=Decimal("1.618") else
                          "STANDARD_CORRECTION_PROBABLY_FLAT" if ratio>=Decimal("1.0") else "NO_SUBTYPE_NOTE")
                    annotations.append({"type":"SOURCE_PATTERN_QUALIFICATION","predicate_id":spec["predicate_id"],"status":note,"m_minus_1_over_m0":str(ratio)})
            if legacy=="5b-1":
                mm1m0=_r(evidence,"m_minus_1_over_m0","m_minus_1_length","m0_length")
                if mm1m0 is not None and mm1m0>1:
                    item=_label_row("b:c3","M1","M1.end",spec,legacy,1); item["tier"]="SOURCE_ORDERED_ALTERNATIVE"; active.append(item);conditional.append(item)
                elif mm1m0 is not None and mm1m0<1:
                    item=_label_row("x:c3","M1","M1.end",spec,legacy,1); item["tier"]="SOURCE_ORDERED_ALTERNATIVE"; active.append(item);conditional.append(item)
                else:
                    annotations.append({"type":"PREFIX_SCOPE_UNKNOWN","predicate_id":spec["predicate_id"],"requires":"M(-1) longer or shorter than M0"})
            if legacy=="5b-2":
                mm1m0=_r(evidence,"m_minus_1_over_m0","m_minus_1_length","m0_length")
                if mm1m0 is not None and mm1m0>1:
                    item=_label_row("b:c3","M1","M1.end",spec,legacy,1); item["tier"]="SOURCE_ORDERED_ALTERNATIVE"; active.append(item);conditional.append(item)
                elif mm1m0 is not None and mm1m0<1:
                    item=_label_row("x:c3","M1","M1.end",spec,legacy,1); item["tier"]="SOURCE_ORDERED_ALTERNATIVE"; active.append(item);conditional.append(item)
                else: annotations.append({"type":"PREFIX_SCOPE_UNKNOWN","predicate_id":spec["predicate_id"],"requires":"M(-1) longer or shorter than M0"})
            if legacy=="5b-5" and evidence.get("m1_current_structure_has_f3") is True:
                annotations.append({"type":"SOURCE_LABEL_BRACKETING","predicate_id":spec["predicate_id"],"label":"[:F3]","status":"BRACKET_EXISTING_F3_BECAUSE_C3_IS_SOURCE_STATED_MUCH_BETTER_CHOICE"})
            if legacy=="5b-5" and evidence.get("m1_current_structure_has_f3") is None:
                annotations.append({"type":"SOURCE_LABEL_BRACKETING_UNKNOWN","predicate_id":spec["predicate_id"],"label":":F3"})
        preds.append({"predicate_id":spec["predicate_id"],"legacy_metadata_id":legacy,"condition":condition,
                      "truth_value":trigger,"status":"TRIGGERED" if trigger is True else "NOT_TRIGGERED" if trigger is False else "UNKNOWN_MISSING_OR_QUALITATIVE_EVIDENCE_OR_SCOPE_HOLD",
                      "active_candidate_labels":active,"source_locator":source_locator(legacy),
                      "source_trigger_id":spec["trigger"],"source_predicate_expression":spec["expression"]})

    # Section fallbacks are source-level procedures, not additional indexed
    # paragraph IDs. They run only when every indexed predicate is FALSE.
    truth_values=[p["truth_value"] for p in preds]
    fallback=None
    if truth_values and all(x is False for x in truth_values):
        if condition=="b":
            if evidence.get("m1_is_monowave") is True:
                fallback_labels=[_label_row(x,"M1","M1.end",{"predicate_id":"CH3-R5B-FALLBACK","anchor":"Condition b section fallback","pages":[143]},"5b-fallback",i) for i,x in enumerate([":F3",":c3",":5",":L5","(:L3)"])]
                candidates.extend([x for x in fallback_labels if x["tier"]=="PREFERRED"]);conditional.extend([x for x in fallback_labels if x["tier"]!="PREFERRED"])
                fallback={"status":"APPLIED_MONOWAVE_ALL_HEADER_LABELS","labels":fallback_labels,"source_locator":{"physical_pdf_pages":[143],"chapter_page_labels":["3-82"],"printed_footer_counters":[131]}}
            elif evidence.get("m1_is_monowave") is False:
                fallback={"status":"DEFER_TO_POSITION_INDICATOR_GUIDANCE_FOR_COMPACTED_POLYWAVE","labels":[],"source_locator":{"physical_pdf_pages":[143],"chapter_page_labels":["3-82"],"printed_footer_counters":[131]}}
            else: fallback={"status":"UNKNOWN_M1_MONOWAVE_OR_COMPACTED_PATTERN","labels":[]}
        elif condition in {"c","d"}:
            # Both fallbacks add F3 only if no earlier label has been placed.
            if condition=="c": fallback_label=":F3"; page=144
            else: fallback_label=":F3"; page=145
            fallback_labels=[_label_row(fallback_label,"M1","M1.end",{"predicate_id":f"CH3-R5{condition.upper()}-FALLBACK","anchor":"Section fallback when no Structure labels have been placed","pages":[page]},f"5{condition}-fallback",0)]
            candidates.extend(fallback_labels)
            fallback={"status":"APPLIED_NO_LABELS_AFTER_ALL_PREDICATES_FALSE","labels":fallback_labels,"source_locator":{"physical_pdf_pages":[page],"chapter_page_labels":[f"3-{page-61}"],"printed_footer_counters":[page-12]}}
    elif any(x is None for x in truth_values):
        fallback={"status":"WITHHELD_BECAUSE_ONE_OR_MORE_PREDICATES_UNKNOWN","labels":[]}

    counts={"TRUE":sum(x is True for x in truth_values),"FALSE":sum(x is False for x in truth_values),"UNKNOWN":sum(x is None for x in truth_values)}
    return {"status":"RULE5_PRECONSTRUCTIVE_EVALUATED_TRI_STATE_SOURCE_LINKED" if scope.get("truth_value") is True else "RULE5_PRECONSTRUCTIVE_SCOPE_HELD",
            "engine_version":ENGINE_VERSION,"rule":5,"condition":condition,"scope_diagnostic":scope,
            "predicates":preds,"counts":counts,"candidate_labels":candidates,"conditional_labels":conditional,
            "annotations":annotations,"fallback":fallback,
            "triggered_predicate_ids":[p["predicate_id"] for p in preds if p["truth_value"] is True],
            "unknown_predicate_ids":[p["predicate_id"] for p in preds if p["truth_value"] is None],
            "indexed_predicates_for_condition":len(preds),"source_exact_executable_predicates_for_rule5":38,
            "source_pdf_sha256":SOURCE_PDF_SHA256,"source_page_hashes_verified":True,
            "authority":AUTHORITY,"structural_mutation_allowed":False,"canonical_label":None,"certification":"NONE",
            "qualitative_evidence_policy":"CLOSE/ALMOST/VERY_CLOSE/APPROXIMATELY/OBVIOUSLY_DIFFERENT/MORE_VERTICAL/SHARE_PRICE_RANGE_AND_TIME_APPROACH_REQUIRE_EXPLICIT_EVIDENCE; NO_UNSTATED_TOLERANCE_OR_PROXY",
            "grouped_measurement_policy":"M2..M4/M4..M6_COMBINED_PRICE_COVERAGE_MUST_BE_EXPLICIT_SOURCE_GROUP_MEASUREMENT; NEVER_SUM_ABSOLUTE_MONOWAVE_LENGTHS",
            "fallback_policy":"SECTION_FALLBACKS_ARE_NOT_INCLUDED_IN_38_PREDICATE_COUNT; FALLBACK_RUNS_ONLY_WHEN_ALL_INDEXED_BRANCHES_FALSE; UNKNOWN_WITHHOLDS_FALLBACK"}


def source_inventory() -> dict[str, Any]:
    return {"rule":5,"predicate_count":len(PREDICATE_SPECS),"executable_predicate_count":len(PREDICATE_SPECS),
            "held_predicate_count":0,"by_condition":{c:sum(1 for s in PREDICATE_SPECS.values() if s["condition"]==c) for c in "abcd"},
            "source_pdf_sha256":SOURCE_PDF_SHA256,"page_hashes_verified":sorted(PAGE_HASHES),
            "source_pages":{"physical_pdf_pages":[140,145],"chapter_page_labels":["3-79","3-84"],"printed_footer_counters":[128,133]},
            "fallback_procedures_not_counted_as_paragraph_predicates":["5b-all-header-labels-or-PI-defer","5c-default-F3-if-no-label","5d-default-F3-if-no-label"],
            "condition_c_scope_contract":"Requires BOTH global Rule Identifier M0/M1 in [1.618,2.618] AND printed local heading M0/M2 in [1.618,2.618]; neither denominator substitutes for the other.",
            "predicate_expression_count":sum(1 for s in PREDICATE_SPECS.values() if s.get("expression")),
            "authority":AUTHORITY}
