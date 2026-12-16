"""Source-linked, non-certifying Chapter 3 predicate/PI/Observation engine.

Every quantitative predicate uses explicit normalized evidence. Missing evidence is
UNKNOWN; qualitative words without a source-defined numerical test are external flags
and remain UNKNOWN until supplied by a documented observation procedure.
No predicate selects a canonical label or mutates L1-L7 structure.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Sequence
import math, numbers, re

SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-SOURCE-PREDICATES-1.9-PI-SOURCE-RECONCILIATION-R1-R6-R7-DUAL-BRANCH"
AUTHORITY = "NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY"

# Source location = PDF physical page plus the printed footer counter visible in the scan.
# Internal 3-xx cross-references and scan/footer numbering are not conflated.
RULE_SOURCE = {
    "R6a": {"pdf_pages": [146, 147], "footer_pages": [134, 135]},
    "R6b": {"pdf_pages": [147, 148], "footer_pages": [135, 136]},
    "R6c": {"pdf_pages": [148, 149], "footer_pages": [136, 137]},
    "R6d": {"pdf_pages": [149], "footer_pages": [137]},
    "R7a": {"pdf_pages": [150], "footer_pages": [138]},
    "R7b": {"pdf_pages": [150, 151], "footer_pages": [138, 139]},
    "R7c": {"pdf_pages": [152, 153], "footer_pages": [140, 141]},
    "R7d": {"pdf_pages": [152, 153, 154], "footer_pages": [140, 141, 142]},
}

@dataclass(frozen=True)
class Spec:
    id: str
    rule: int
    condition: str
    source: str
    expression: Any
    labels: tuple[tuple[str, str, str], ...] = ()  # (label, tier, target wave)
    note: str = ""
    hold: str | None = None
    exclude_labels: tuple[tuple[str, str], ...] = ()
    exclude_scenarios: tuple[str, ...] = ()
    annotation: str | None = None
    exclude_predicates: tuple[str, ...] = ()

# Expression language: all/any/not/flag/cmp/range. Numerical operands are fractions,
# e.g. .618, 1.618, 2.618. No implicit tolerances are used.
def _spec(id, r, c, page, expr, labels=(), note="", hold=None, exclude_labels=(), exclude_scenarios=(), annotation=None, exclude_predicates=()):
    return Spec(id, r, c, page, expr, tuple(labels), note, hold, tuple(exclude_labels), tuple(exclude_scenarios), annotation, tuple(exclude_predicates))

SPECS: tuple[Spec, ...] = (
    # Rule 6a: large m2 group (>3) branches.
    _spec("R6A-01",6,"a","PDF146/footer134",("and",("flag","m2_group_gt_3"),("cmp","first_three_m2_retrace_of_m1","le",.618)),
          ((":5","P","M1"),(":s5","P","M1")),"Complex-correction / fifth-failure candidate; first-three retracement does not exceed 61.8%."),
    _spec("R6A-02",6,"a","PDF146/footer134",("and",("flag","m2_group_gt_3"),("cmp","first_three_m2_retrace_of_m1","le",.618),("flag","missing_xwave_in_m1_center")),
          ((":5?","P","M1_CENTER_LEFT"),(":F3?","P","M1_CENTER_RIGHT")),"Missing x-wave is a separate optional layout; it is not inferred from the prior branch."),
    _spec("R6A-03",6,"a","PDF146/footer134",("and",("flag","m2_group_gt_3"),("cmp","first_three_m2_retrace_of_m1","gt",.618)),
          ((":F3","P","M1"),(":5","P","M1")),"Flat-a with complex b / fifth-failure third-wave alternatives."),
    # Rule 6a: small m2 group branches.
    _spec("R6A-04",6,"a","PDF146/footer134",("and",("flag","m2_group_le_3"),("cmp","m3_retracement_of_m2","lt",.618)),
          ((":L5","P","M1"),),"M2 retraced by M3 by less than 61.8%."),
    _spec("R6A-05",6,"a","PDF146/footer134",("and",("flag","m2_group_le_3"),("cmp","m3_retracement_of_m2","lt",.618),("flag","m0_m_minus2_share_price_territory")),
          ((":L3","P","M1"),),"Adds L3 when M0 and M(-2) share price territory."),
    _spec("R6A-06",6,"a","PDF147/footer135",("and",("flag","m2_group_le_3"),("cmp","m3_retracement_of_m2","ge",.618)),
          ((":L5","P","M1"),),"M2 retraced by M3 by at least 61.8%."),
    _spec("R6A-07",6,"a","PDF147/footer135",("and",("flag","m2_group_le_3"),("flag","m1_plus_one_fully_retraced_same_or_less_time")),
          ((":L5","P","M1"),),"Trending impulse may have completed with M1."),
    _spec("R6A-08",6,"a","PDF147/footer135",("and",("flag","m2_group_le_3"),("flag","m1_plus_one_fully_retraced_same_or_less_time"),("flag","m3_shorter_than_m2"),("flag","m2_or_m2_to_m4_approaches_start_m_minus3_within_50pct_time"),("flag","m0_m_minus2_share_price_territory")),
          (("(:L3)","L","M1"),),"Terminal impulse candidate; all four source conditions are conjunctive."),
    _spec("R6A-09",6,"a","PDF147/footer135",("and",("flag","m2_group_le_3"),("flag","r6a_terminal_impulse_case_true"),("range","m3_retracement_of_m2",.618,1.0,False,False)),
          (("x:c3?","L","M2"),),"Additional uncertainty label if M3 is between 61.8% and 100% of M2 and L3 is preferred."),
    _spec("R6A-10",6,"a","PDF147/footer135",("and",("flag","m2_group_le_3"),("flag","m1_fully_retraced_slower_than_formed"),("flag","m2_does_not_exceed_end_m_minus2"),("cmp","m_minus1_over_m1","ge",.618),("flag","m_minus2_shorter_than_m_minus1")),
          ((":F3","P","M1"),("x:c3?","L","M0")),"Flat-a terminating complex correction; M0 is candidate x-wave."),

    # Rule 6b: large m3 group and small-group branches.
    _spec("R6B-01",6,"b","PDF147/footer135",("and",("flag","m3_group_gt_3"),("cmp","first_three_m3_retrace_of_m2","le",.618)),
          ((":5","P","M1"),(":s5","P","M1")),"Complex-correction / fifth-failure alternatives after M2."),
    _spec("R6B-02",6,"b","PDF147/footer135",("and",("flag","m3_group_gt_3"),("cmp","first_three_m3_retrace_of_m2","le",.618),("flag","missing_xwave_in_m2_center")),
          ((":5?","P","M2_CENTER_LEFT"),(":F3?/x:c3?","P","M2_CENTER_RIGHT"),("x:c3?","L","POST_M2_FIRST_TWO_SAME_DIRECTION_AS_M1")),"Missing x-wave: annotate the M2 center, and place x:c3? on the first two post-M2 monowaves moving opposite M2 (same direction as M1)."),
    _spec("R6B-03",6,"b","PDF147/footer135",("and",("flag","m3_group_gt_3"),("cmp","first_three_m3_retrace_of_m2","gt",.618)),
          ((":F3","P","M1"),(":5","P","M1")),"Flat-a with complex b / fifth-failure third-wave alternatives."),
    _spec("R6B-04",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("or",("cmp","m1_time_units","le_field","m0_time_units"),("cmp","m1_time_units","le_field","m2_time_units")),("flag","m_minus2_shorter_than_m_minus1")),
          (("x:c3","P","M1"),),"M1 may be x-wave of a complex correction."),
    _spec("R6B-05",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("cmp","m1_time_units","ge_field","m0_time_units"),("cmp","m1_time_units","ge_field","m2_time_units"),("flag","m0_close_to_1_618_m1")),
          ((":F3","P","M1"),),"Source requires BOTH M1>=M0 and M1>=M2 in time, plus M0 close to 161.8% of M1."),
    _spec("R6B-06",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("flag","m1_plus_one_fully_retraced_by_m2_same_or_less_time"),("or",("cmp","m2_retracement_by_following_wave","lt",.618),("cmp","m2_retracement_by_following_wave","gt",1.0)),("flag","retracement_period_le_m2_time"),("cmp","m_minus1_over_m1","ge",.618),("flag","m_minus1_retrace_price_and_time_ge_618"),("flag","m1_is_compacted_implies_no_part_exceeds_beginning")),
          ((":L5","P","M1"),),"C-wave of a Flat possibility."),
    _spec("R6B-07",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("flag","m1_plus_one_fully_retraced_by_m2_same_or_less_time"),("cmp","m2_retracement_by_following_wave","lt",.618),("flag","m_minus1_retrace_m0_price_and_time_ge_618")),
          ((":L3","P","M1"),(":L5","P","M1")),"Contracting Triangle / Flat variants; if compacted M1 exceeds its beginning, exclude L5."),
    _spec("R6B-07X",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("flag","m1_plus_one_fully_retraced_by_m2_same_or_less_time"),("cmp","m2_retracement_by_following_wave","lt",.618),("flag","m_minus1_retrace_m0_price_and_time_ge_618"),("flag","m1_is_polywave"),("flag","m1_part_exceeds_its_beginning")),
          (),"Source explicitly drops L5 when compacted/polywave M1 has a part extending beyond its beginning.",None,exclude_labels=((":L5","M1"),),exclude_predicates=("R6B-07",)),
    _spec("R6B-08",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("flag","m1_fully_retraced_slower_than_formed"),("flag","m2_group_at_least_3"),("flag","m2_longer_than_m_minus1_and_m0")),
          ((":c3","P","M1"),),"M1 may be a middle leg of a Triangle."),
    _spec("R6B-09",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("flag","m2_plus_one_fully_retraced_same_or_less_time"),("flag","m0_not_shortest_of_m_minus2_m0_m2"),("flag","market_reaches_start_m_minus2_within_50pct_time_m_minus2_to_m2")),
          ((":sL3","P","M1"),),"Terminal pattern may have concluded with M2."),
    _spec("R6B-10",6,"b","PDF148/footer136",("and",("flag","m3_group_le_3"),("range","m3_over_m2",1.01,1.618,True,True),("flag","F3_in_m1_structure_list")),
          (),"Bracket F3 to show C3 is preferred; do not create a synthetic label.",None,annotation="BRACKET_EXISTING_F3_PREFER_C3"),

    # Rule 6c / 6d: heading denominator conflict is retained as an activation hold.
    _spec("R6C-01",6,"c","PDF148-149/footer136-137",("or",("cmp","m1_time_units","ge_field","m0_time_units"),("cmp","m1_time_units","ge_field","m2_time_units")),
          ((":F3","P","M1"),),"Unconditional-in-circumstances F3 branch; diagnostic predicate only.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R6C-02",6,"c","PDF148/footer136",("and",("flag","m1_plus_one_fully_retraced_same_or_less_time"),("cmp","m2_retracement_by_following_wave","lt",.618),("flag","m2_exceeds_m0_length_within_m0_time"),("range","m_minus1_over_m0",.618,1.618,True,True),("flag","m2_price_coverage_larger_and_more_vertical_than_m0")),
          ((":L3","P","M1"),("(:L5)","L","M1")),"Contracting Triangle / severe C-Failure Flat candidates.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R6C-03",6,"c","PDF149/footer137",("and",("flag","m2_plus_one_fully_retraced_same_or_less_time"),("flag","m_minus1_m1_share_price_territory"),("flag","m0_not_shortest_of_m_minus2_m0_m2"),("flag","market_reaches_start_m_minus2_within_50pct_time_m_minus2_to_m2")),
          ((":sL3","P","M1"),),"Terminal pattern candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R6C-04",6,"c","PDF149/footer137",("range","m3_over_m2",1.01,1.618,True,True),
          (("(:c3)","L","M1"),),"Unlikely Expanding Triangle candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R6D-01",6,"d","PDF149/footer137",("and",("or",("cmp","m0_minus_one_time_units","le_field","m1_time_units"),("cmp","m2_minus_one_time_units","le_field","m1_time_units")),("not",("and",("cmp","m1_time_units","lt_field","m0_time_units"),("cmp","m1_time_units","lt_field","m2_time_units")))),
          ((":F3","P","M1"),),"M1 may be part of Zigzag or Impulse.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R6D-02",6,"d","PDF149/footer137",("and",("cmp","m2_retracement_by_following_wave","lt",.618),("flag","combined_m2_to_m4_time_le_m0"),("flag","m2_to_m4_price_coverage_larger_and_more_vertical_than_m0")),
          (("(:L3)","L","M1"),("[:L5]","R","M1")),"Small chance of Contracting Triangle / severe C-Failure Flat.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R6D-03",6,"d","PDF149/footer137",("and",("flag","m2_plus_one_fully_retraced_same_or_less_time"),("flag","m_minus1_m1_share_price_territory"),("flag","m0_not_shortest_of_m_minus2_m0_m2"),("flag","market_reaches_start_m_minus2_within_50pct_time_m_minus2_to_m2")),
          ((":sL3","P","M1"),),"Terminal pattern may have concluded with M2.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),

    # Rule 7a: rendered source scan (printed page 3-57; alternate scan image 050.jpg)
    # confirms the qualifier is "do not". Large M2 groups whose first three members
    # retrace no more than 61.8% preserve all source-listed candidate annotations.
    _spec("R7A-01",7,"a","PDF150/footer138",("and",("flag","m2_group_gt_3"),("cmp","first_three_m2_retrace_of_m1","le",.618)),
          ((":5","P","M1"),(":s5","P","M1"),("x:c3?","P","M2")),
          "If the first three M2 monowaves do not retrace more than 61.8% of M1, retain the :5/:s5 possibilities at M1 and x:c3? at M2; candidate annotations only."),
    _spec("R7A-02",7,"a","PDF150/footer138",("and",("flag","m2_group_gt_3"),("cmp","first_three_m2_retrace_of_m1","gt",.618)),
          ((":F3","P","M1"),(":5","P","M1")),"Flat-a with complex b / fifth-failure third-wave alternatives; separately executable sentence."),
    _spec("R7A-03",7,"a","PDF150/footer138",("flag","m2_group_le_3"),
          ((":L5","P","M1"),),"Source says L5 is very likely regardless of surrounding evidence."),
    _spec("R7A-04",7,"a","PDF150/footer138",("and",("flag","m2_group_le_3"),("cmp","m2_retracement_by_following_wave","lt",.618),("flag","m_minus2_shorter_than_m_minus1"),("flag","m_minus2_m0_share_price_territory")),
          (("(:L3)","L","M1"),),"Terminal Impulse may have completed with M1."),

    # Rule 7b, large and small m3-group paths.
    _spec("R7B-01",7,"b","PDF150-151/footer138-139",("and",("flag","m3_group_gt_3"),("cmp","first_three_m3_retrace_of_m2","le",.618)),
          ((":F3","P","M1"),(":c3","P","M1"),(":L3","P","M1"),(":L5","P","M1")),"Complex correction / missing b-wave / fifth-failure possibilities."),
    _spec("R7B-01X",7,"b","PDF151/footer139",("and",("flag","m3_group_gt_3"),("cmp","first_three_m3_retrace_of_m2","le",.618),("flag","missing_bwave_in_m2_center")),
          ((":5?","P","M2_CENTER_LEFT"),("b:F3/x:c3?","P","M2_CENTER_RIGHT"),("x:c3?","L","POST_M2_FIRST_TWO_SAME_DIRECTION_AS_M1")),
          "Missing b-wave in M2 center: annotate left/right of center and place x:c3? on the first and second post-M2 monowaves moving in M1 direction."),
    _spec("R7B-02",7,"b","PDF151/footer139",("and",("flag","m3_group_gt_3"),("cmp","monowaves_required_to_retrace_618_of_m2","gt",5)),
          (),"Drop F3 and the third-wave/failure scenario when >5 monowaves are required.",None,
          exclude_labels=((":F3","M1"),),exclude_scenarios=("THIRD_WAVE_5TH_FAILURE_IMPULSE",),exclude_predicates=("R7B-01",)),
    _spec("R7B-03",7,"b","PDF151/footer139",("and",("flag","m3_group_gt_3"),("cmp","first_three_m3_retrace_of_m2","gt",.618)),
          ((":F3","P","M1"),(":5","P","M1")),"Flat-a with complex b / fifth-failure third-wave alternatives."),
    _spec("R7B-04",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("cmp","m0_over_m1","ge",.618),("range","m3_over_m2",1.0,2.618,True,True)),
          ((":c3","P","M1"),),"Expanding Triangle possibility."),
    _spec("R7B-05",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("flag","r7b_expanding_triangle_case_true"),("cmp","m4_retracement_of_m3","gt",.618)),
          ((":F3","P","M1"),),"Add F3 to M1 list when M4 retraces >61.8% M3."),
    _spec("R7B-06",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("flag","m1_not_much_more_than_618_of_m0"),("or",("cmp","m2_retracement_by_following_wave","lt",.618),("cmp","m2_retracement_by_following_wave","gt",1.0)),("flag","m2_retracement_period_le_m2_time"),("flag","time_for_m2_to_equal_m0_length_le_m0_time"),("flag","m2_more_vertical_than_m0")),
          ((":L3","P","M1"),(":L5","P","M1")),"Contracting Triangle / C-Failure Flat; qualitative comparison is externally adjudicated."),
    _spec("R7B-07",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("range","m2_retracement_by_following_wave",.618,1.0,True,False)),
          ((":c3","P","M1"),),"Elongated Flat candidate."),
    _spec("R7B-08",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("flag","m2_plus_one_fully_retraced_same_or_less_time")),
          ((":L5","P","M1"),),"Trending impulse may have completed with M2."),
    _spec("R7B-09",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("flag","m2_plus_one_fully_retraced_same_or_less_time"),("flag","m_minus1_shorter_than_m0"),("flag","m0_not_shortest_of_m_minus2_m0_m2"),("flag","market_reaches_start_m_minus2_within_50pct_time_m_minus2_to_m2")),
          ((":sL3","P","M1"),),"Add sL3 for fifth-extension terminal candidate."),
    _spec("R7B-10",7,"b","PDF151/footer139",("and",("flag","m3_group_le_3"),("range","m3_over_m2",1.01,1.618,True,True),("flag","F3_in_m1_structure_list")),
          (),"Bracket F3 to indicate c3 is the better choice; do not create a synthetic label.",None,annotation="BRACKET_EXISTING_F3_PREFER_C3"),

    # R7c/R7d paragraph predicates are diagnostic only due m0/m2 vs m0/m1 header mismatch.
    _spec("R7C-01",7,"c","PDF152/footer140",("or",("cmp","m1_time_units","ge_field","m0_time_units"),("cmp","m1_time_units","ge_field","m2_time_units")),
          ((":F3","P","M1"),),"F3 despite any other circumstances.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7C-02",7,"c","PDF152/footer140",("and",("flag","time_for_m2_to_equal_m0_length_le_m0_time"),("flag","m2_price_coverage_larger_and_more_vertical_than_m0"),("flag","m_minus4_longer_than_m_minus2")),
          ((":L3","P","M1"),),"Contracting Triangle candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7C-03",7,"c","PDF152/footer140",("and",("flag","r7c_contracting_triangle_case_true"),("cmp","m_minus2_over_m0","ge",1.618),("cmp","m_minus2_over_m2","ge",.618),("flag","F3_in_m_minus1_structure_list")),
          ((":L5","P","M1"),),"Irregular Failure Flat candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7C-04",7,"c","PDF153/footer141",("and",("flag","m2_plus_one_fully_retraced_same_or_less_time"),("flag","market_reaches_start_m_minus2_within_50pct_time_m_minus2_to_m2"),("flag","m0_longer_than_m_minus2")),
          ((":sL3","P","M1"),),"Expanding Terminal Impulse candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7C-05",7,"c","PDF153/footer141",("and",("flag","m1_plus_one_fully_retraced_same_or_less_time"),("cmp","m2_over_m0","ge",1.618),("flag","m1_breaks_trendline_across_m_minus3_m_minus1")),
          ((":L5","P","M1"),),"Running Correction candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-01",7,"d","PDF152-153/footer140-141",("and",("or",("cmp","m0_minus_one_time_units","le_field","m1_time_units"),("cmp","m2_minus_one_time_units","le_field","m1_time_units")),("not",("and",("cmp","m1_time_units","lt_field","m0_time_units"),("cmp","m1_time_units","lt_field","m2_time_units")))),
          ((":F3","P","M1"),),"M1 may be first phase of larger correction / completion within Zigzag or Impulse.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-02",7,"d","PDF153/footer141",("and",("or",("cmp","m1_time_units","le_field","m0_time_units"),("cmp","m1_time_units","le_field","m2_time_units")),("cmp","m_minus2_over_m_minus1","ge",1.618),("flag","m_minus1_shorter_than_m0"),("flag","m1_lt_618_distance_m_minus2_start_to_m0_end"),("flag","m3_gt_m2_implies_m4_lt_m3"),("flag","m_minus2_to_m2_618_retraced_before_m2_end_exceeded")),
          (("x:c3","P","M1"),),"Complex double Zigzag / correction starting with Zigzag.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-03",7,"d","PDF153/footer141",("and",("or",("cmp","m1_time_units","le_field","m0_time_units"),("cmp","m1_time_units","le_field","m2_time_units")),("range","m0_over_m_minus1",1.0,1.618,True,True),("cmp","m2_over_m0","le",1.618),("cmp","m4_over_m2","ge",.382),("flag","m3_gt_m2_implies_m4_lt_m3")),
          (("x:c3","P","M1"),),"Complex correction beginning with Flat and ending Flat/Triangle.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-04",7,"d","PDF153-154/footer141-142",("and",("or",("cmp","m1_time_units","le_field","m0_time_units"),("cmp","m1_time_units","le_field","m2_time_units")),("flag","m_minus1_m1_almost_equal_or_618_related_price_or_time"),("flag","m_minus1_shorter_than_m0"),("flag","m0_not_shortest_of_m_minus2_m0_m2"),("flag","none_of_m_minus2_m0_m2_exceeds_1618_of_next_smaller")),
          ((":c3","P","M1"),("x:c3","L","M1")),"Complex Double Zigzag with one/two x-waves; missing x-wave placement remains context-dependent.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-05",7,"d","PDF154/footer142",("and",("flag","m1_plus_one_fully_retraced_same_or_less_time"),("flag","m_minus1_m1_equal_or_618_related_price_and_time"),("cmp","m2_over_m0","ge",1.618),("flag","m1_m_minus1_do_not_share_price_range"),("flag","m2_not_retraced_faster_than_formed")),
          ((":L5","P","M1"),),"Running Correction candidate.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-06",7,"d","PDF154/footer142",("and",("cmp","m2_retracement_by_following_wave","lt",.618),("flag","m2_price_coverage_larger_and_more_vertical_than_m0"),("cmp","m_minus1_over_m0","le",1.618),("flag","m_minus1_m1_share_price_territory"),("flag","m0_structure_contains_base_3")),
          (("(:L3)","L","M1"),),"Contracting Triangle; if M(-1)/M1 are similar and share territory, add L5 as a separate branch.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-07",7,"d","PDF154/footer142",("and",("cmp","m2_retracement_by_following_wave","lt",.618),("range","m2_over_m0",.618,1.618,True,True),("flag","m_minus1_shorter_than_m0"),("cmp","m_minus1_over_m0","le",1.618)),
          (("x:c3","P","M1"),),"M1 may be x-wave of a Complex Corrective pattern.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
    _spec("R7D-08",7,"d","PDF154/footer142",("and",("flag","m2_plus_one_fully_retraced_same_or_less_time"),("flag","m3_retracement_of_m2_le_618"),("flag","m_minus1_shorter_than_m0"),("flag","m_minus1_m1_share_price_territory"),("flag","m0_not_shortest_of_m_minus2_m0_m2"),("flag","m3_reaches_start_m_minus2_within_50pct_time_m_minus2_to_m2")),
          ((":sL3","P","M1"),),"Terminal pattern may have concluded with M2.","CONDITION_HEADER_DENOMINATOR_AGREEMENT_GATE_M0_M2_VS_GLOBAL_M0_M1"),
)

SPEC_BY_ID = {s.id:s for s in SPECS}


def _tri_all(vals):
    if any(v is False for v in vals): return False
    if any(v is None for v in vals): return None
    return True

def _tri_any(vals):
    if any(v is True for v in vals): return True
    if any(v is None for v in vals): return None
    return False

def _lookup(ctx: Mapping[str, Any], key: str):
    if key in ctx: return ctx[key]
    # Nested measurements are accepted to keep feature provenance explicit.
    for container in (ctx.get("measurements"), ctx.get("observation"), ctx.get("source_features")):
        if isinstance(container, Mapping) and key in container:
            return container[key]
    return None

def _strict_numeric_operand(value: Any) -> float | None:
    """Return finite numeric scalars only; bool/string coercion is forbidden."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _eval(expr, ctx):
    """Evaluate the closed predicate language with fail-closed tri-state semantics."""
    try:
        if expr is None or not isinstance(expr, (tuple, list)) or not expr:
            return None, ["malformed_predicate_expression"]
        op = expr[0]
        if op in ("and", "or"):
            if len(expr) < 2:
                return None, [f"malformed_{op}_expression"]
            results = [_eval(x, ctx) for x in expr[1:]]
            vals = [x[0] for x in results]
            missing = sorted({d for _, deps in results for d in deps})
            tri = _tri_all(vals) if op == "and" else _tri_any(vals)
            unresolved = ((op == "and" and None in vals and False not in vals) or
                          (op == "or" and None in vals and True not in vals))
            return tri, missing if unresolved else []
        if op == "not":
            if len(expr) != 2:
                return None, ["malformed_not_expression"]
            value, deps = _eval(expr[1], ctx)
            return (None if value is None else not value), (deps if value is None else [])
        if op == "flag":
            if len(expr) != 2 or not isinstance(expr[1], str):
                return None, ["malformed_flag_expression"]
            key = expr[1]
            value = _lookup(ctx, key)
            if type(value) is bool:
                return value, []
            if value is None:
                return None, [key]
            return None, [f"invalid_boolean_flag:{key}"]
        if op == "cmp":
            if len(expr) != 4 or not isinstance(expr[1], str) or not isinstance(expr[2], str):
                return None, ["malformed_comparison_expression"]
            left_key, comparator, right_spec = expr[1], expr[2], expr[3]
            right_key = None
            if comparator.endswith("_field"):
                right_key = right_spec if isinstance(right_spec, str) else None
                comparator = comparator[:-6]
                right_raw = _lookup(ctx, right_key) if right_key else None
            else:
                right_raw = right_spec
            left_raw = _lookup(ctx, left_key)
            if left_raw is None or right_raw is None:
                missing = [key for key, raw in ((left_key, left_raw), (right_key, right_raw)) if key and raw is None]
                return None, missing or [f"missing_comparison_operand:{left_key}"]
            left = _strict_numeric_operand(left_raw)
            right = _strict_numeric_operand(right_raw)
            if left is None or right is None:
                invalid = []
                if left is None: invalid.append(f"invalid_numeric_operand:{left_key}")
                if right is None: invalid.append(f"invalid_numeric_operand:{right_key or 'literal'}")
                return None, invalid
            fn = {"lt": lambda a,b: a < b, "le": lambda a,b: a <= b,
                  "gt": lambda a,b: a > b, "ge": lambda a,b: a >= b,
                  "eq": lambda a,b: a == b, "ne": lambda a,b: a != b}.get(comparator)
            if fn is None:
                return None, [f"unsupported_comparison_operator:{comparator}"]
            return bool(fn(left, right)), []
        if op == "range":
            if len(expr) != 6 or not isinstance(expr[1], str) or type(expr[4]) is not bool or type(expr[5]) is not bool:
                return None, ["malformed_range_expression"]
            key = expr[1]
            raw = _lookup(ctx, key)
            if raw is None:
                return None, [key]
            value = _strict_numeric_operand(raw)
            lo = _strict_numeric_operand(expr[2])
            hi = _strict_numeric_operand(expr[3])
            if value is None:
                return None, [f"invalid_numeric_operand:{key}"]
            if lo is None or hi is None or lo > hi:
                return None, [f"invalid_range_bounds:{key}"]
            return bool((value >= lo if expr[4] else value > lo) and
                        (value <= hi if expr[5] else value < hi)), []
        return None, [f"unsupported_predicate_operator:{op}"]
    except Exception as exc:
        # Predicate data is untrusted evidence; no malformed node may crash CH3.
        return None, [f"predicate_evaluation_error:{type(exc).__name__}"]


def _condition_gate(spec: Spec, ctx: Mapping[str, Any], scope_diagnostic: dict[str, Any] | None = None):
    """Gate source-conflicted R6/R7 C/D paragraphs without choosing precedence.

    A C/D paragraph may execute only when the global M0/M1 reading and the
    local PCL M0/M2 reading independently resolve to the *same* C or D condition.
    Divergent, missing, or invalid scope evidence remains UNKNOWN. Agreement is
    not precedence: both printed interpretations yield the same condition.
    """
    if spec.hold and "CONDITION_HEADER_DENOMINATOR" in spec.hold:
        if not scope_diagnostic:
            return "UNRESOLVED_SOURCE_CONFLICT", True, "SCOPE_DIAGNOSTIC_UNAVAILABLE"
        resolution = scope_diagnostic.get("scope_resolution")
        global_condition = scope_diagnostic.get("global_rule_identifier_interpretation", {}).get("condition_identifier")
        local_condition = scope_diagnostic.get("local_preconstructive_heading_interpretation", {}).get("condition_identifier")
        if resolution == "BOTH_READINGS_AGREE_ON_SAME_CONDITION":
            if global_condition in ("c", "d") and global_condition == local_condition == spec.condition:
                return None, False, "BOTH_SOURCE_READINGS_AGREE_ON_SPEC_CONDITION"
            return "NOT_APPLICABLE_SOURCE_SCOPE", False, "BOTH_SOURCE_READINGS_AGREE_ON_OTHER_CONDITION"
        return "UNRESOLVED_SOURCE_CONFLICT", True, resolution or "INCOMPLETE_OR_DIVERGENT_SCOPE_EVIDENCE"
    if spec.hold:
        return "UNRESOLVED_SOURCE_TEXT", True, "SOURCE_TEXT_HOLD"
    return None, False, "NO_SOURCE_SCOPE_HOLD"


def _condition_for_r6_r7_ratio(value: Any) -> str | None:
    """Map an R6/R7 condition-header ratio using the source's c/d boundaries.

    Conditions a/b are returned as context only; this helper does not change the
    global Rule Identifier classifier or select a source interpretation.
    C is inclusive at 161.8% and 261.8%; D is strictly greater than 261.8%.
    """
    try:
        ratio = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not __import__("math").isfinite(ratio) or ratio < 0:
        return None
    if ratio < 1.0:
        return "a"
    if ratio < 1.618:
        return "b"
    if ratio <= 2.618:
        return "c"
    return "d"


def _scope_ratio_reading(context: Mapping[str, Any], ratio_key: str, validity_key: str) -> dict[str, Any]:
    """Read one denominator interpretation without accepting a withheld proxy."""
    raw = _lookup(context, ratio_key)
    validity = _lookup(context, validity_key)
    if validity is False:
        return {"ratio_value": raw, "condition_identifier": None, "valid": False,
                "measurement_status": "SOURCE_SCOPE_MEASUREMENT_EXPLICITLY_WITHHELD"}
    condition = _condition_for_r6_r7_ratio(raw)
    if condition is None:
        return {"ratio_value": raw, "condition_identifier": None, "valid": False,
                "measurement_status": "MISSING_OR_INVALID_RATIO"}
    return {"ratio_value": raw, "condition_identifier": condition, "valid": True,
            "measurement_status": "VALID_SOURCE_SCOPE_RATIO"}


def _scope_conflict_diagnostic(rule: int, condition: str, context: Mapping[str, Any]) -> dict[str, Any] | None:
    if int(rule) not in (6, 7):
        return None
    global_reading = _scope_ratio_reading(context, "m0_over_m1", "m0_over_m1_source_scope_valid")
    local_reading = _scope_ratio_reading(context, "m0_over_m2", "m0_over_m2_source_scope_valid")
    global_condition = global_reading["condition_identifier"]
    local_condition = local_reading["condition_identifier"]
    # A C/D source-scope question exists when either denominator reading enters
    # C/D, or when the caller is evaluating a C/D paragraph. The two readings are
    # never substituted for one another.
    if str(condition).lower() not in ("c", "d") and global_condition not in ("c", "d") and local_condition not in ("c", "d"):
        return None
    global_valid = global_reading["valid"]
    local_valid = local_reading["valid"]
    both_valid = global_valid and local_valid
    agreement = both_valid and global_condition == local_condition
    if agreement:
        resolution = "BOTH_READINGS_AGREE_ON_SAME_CONDITION"
        predicate_gate = "AGREEMENT_GATED_NONCERTIFYING_TRI_STATE_EXECUTION" if global_condition in ("c", "d") else "NO_C_D_CONDITION_APPLIES"
    elif not both_valid:
        resolution = "INCOMPLETE_OR_INVALID_SCOPE_EVIDENCE"
        predicate_gate = "UNRESOLVED_SOURCE_CONFLICT"
    else:
        resolution = "DIVERGENT_GLOBAL_AND_LOCAL_CONDITION_CLASSIFICATIONS"
        predicate_gate = "UNRESOLVED_SOURCE_CONFLICT"

    requested_condition = str(condition).lower()
    def applicability(mapping_condition, valid):
        if not valid or mapping_condition is None:
            return "UNKNOWN"
        return "APPLIES" if mapping_condition == requested_condition else "NOT_APPLICABLE"

    global_app = applicability(global_condition, global_valid)
    local_app = applicability(local_condition, local_valid)

    def branch_evidence(branch_condition, branch_valid):
        if not branch_valid or branch_condition is None:
            return {"condition_identifier": None, "status": "UNKNOWN_MISSING_OR_INVALID_RATIO",
                    "predicate_count": 0, "predicates": [], "conditional_candidate_labels": [],
                    "active_candidate_labels": [], "activation_authority": "NONE"}
        if branch_condition not in ("c", "d"):
            return {"condition_identifier": branch_condition, "status": "NOT_APPLICABLE_TO_C_D_SCOPE",
                    "predicate_count": 0, "predicates": [], "conditional_candidate_labels": [],
                    "active_candidate_labels": [], "activation_authority": "NONE"}
        branch_rows=[]
        for branch_spec in (x for x in SPECS if x.rule == int(rule) and x.condition == branch_condition):
            branch_value, branch_missing = _eval(branch_spec.expression, context)
            branch_status = {True:"TRUE", False:"FALSE", None:"UNKNOWN"}[branch_value]
            branch_labels=[{"label":l,"tier":t,"target_wave":w} for l,t,w in branch_spec.labels]
            branch_rows.append({"predicate_id":branch_spec.id, "diagnostic_status":branch_status,
                "source_hold": "UNRESOLVED_SOURCE_CONFLICT" if not agreement else None,
                "missing_dependencies":branch_missing,
                "conditional_labels":branch_labels if branch_value is not False else [],
                "active_candidate_labels":[], "selection_authority":"NONE",
                "structural_mutation_allowed":False})
        conditional=[lab for row in branch_rows for lab in row["conditional_labels"]]
        seen=set(); dedup=[]
        for lab in conditional:
            key=(lab.get("label"),lab.get("tier"),lab.get("target_wave"))
            if key not in seen: seen.add(key); dedup.append(lab)
        return {"condition_identifier":branch_condition,
            "status":"AGREEMENT_GATED_DIAGNOSTIC" if agreement else "DIAGNOSTIC_ONLY_SOURCE_CONFLICT_HELD",
            "predicate_count":len(branch_rows),
            "diagnostic_counts":{k:sum(1 for x in branch_rows if x["diagnostic_status"]==k) for k in ("TRUE","FALSE","UNKNOWN")},
            "predicates":branch_rows,"conditional_candidate_labels":dedup,
            "active_candidate_labels":[],"activation_authority":"NONE"}

    global_branch=branch_evidence(global_condition, global_valid)
    local_branch=branch_evidence(local_condition, local_valid)
    return {
        "status": "DUAL_SOURCE_SCOPE_AGREEMENT_GATED_DIAGNOSTIC" if agreement else "DUAL_SOURCE_SCOPE_DIAGNOSTIC_ONLY",
        "scope_resolution": resolution,
        "predicate_gate": predicate_gate,
        "agreement_gated_execution_allowed": bool(agreement and global_condition in ("c", "d")),
        "global_rule_identifier_interpretation": {
            "condition_basis": "M0_OVER_M1", "ratio_key": "m0_over_m1", **global_reading,
            "current_predicate_condition_applicability": global_app,
            "branch_evidence": global_branch,
            "source_locator": "Chapter 3 Rule Identification / global Rule 6 and Rule 7 condition table"
        },
        "local_preconstructive_heading_interpretation": {
            "condition_basis": "M0_OVER_M2", "ratio_key": "m0_over_m2", **local_reading,
            "measurement_provenance": _lookup(context, "m0_over_m2_provenance"),
            "current_predicate_condition_applicability": local_app,
            "branch_evidence": local_branch,
            "source_locator": "Chapter 3 Pre-Constructive Rules: R6c PDF scan 148/footer 136; R6d scan 149/footer 137; R7c scan 152/footer 140; R7d condition heading begins scan 152/footer 140 and continues scans 153-154/footer 141-142"
        },
        "interpretations_agree": agreement if both_valid else None,
        "conflict_summary": "Global Rule Identification uses M0/M1; local R6/R7 C/D paragraph headings explicitly use M0/M2. Predicate execution is permitted only when both valid readings resolve to the same C/D condition.",
        "candidate_branch_policy": "Both source readings must independently resolve to the same C/D condition before its paragraph predicates execute. Divergent or invalid readings remain UNKNOWN. No source precedence is inferred.",
        "conditional_candidate_labels_by_interpretation": {"global_M0_over_M1": global_branch["conditional_candidate_labels"],
            "local_M0_over_M2": local_branch["conditional_candidate_labels"]},
        "source_condition_hypotheses": [
            {"interpretation":"GLOBAL_RULE_IDENTIFIER_M0_OVER_M1", "ratio_key":"m0_over_m1",
             "condition_identifier":global_condition, "condition_applicability":global_app,
             "status":global_branch["status"], "conditional_candidate_labels":global_branch["conditional_candidate_labels"],
             "active_candidate_labels":[], "selection_authority":"NONE", "canonical_selection":None,
             "structural_mutation_allowed":False, "source_locator":"Rule Identification global conditions; source global denominator is M0/M1"},
            {"interpretation":"LOCAL_PRECONSTRUCTIVE_HEADING_M0_OVER_M2", "ratio_key":"m0_over_m2",
             "condition_identifier":local_condition, "condition_applicability":local_app,
             "status":local_branch["status"], "conditional_candidate_labels":local_branch["conditional_candidate_labels"],
             "active_candidate_labels":[], "selection_authority":"NONE", "canonical_selection":None,
             "structural_mutation_allowed":False, "source_locator":"R6C/R6D PDF148-149; R7C/R7D PDF152-154; local heading denominator is M0/M2"}
        ],
        "active_candidate_labels_from_either_interpretation": [],
        "no_implicit_precedence": True, "no_denominator_substitution": True,
        "selection_authority": "NONE", "structural_mutation_allowed": False, "certifying": False
    }

def evaluate_predicates(rule: int, condition: str, context: Mapping[str, Any]) -> dict[str, Any]:
    out = []
    scope_diagnostic = _scope_conflict_diagnostic(rule, condition, context)
    for spec in (x for x in SPECS if x.rule == int(rule) and x.condition == str(condition).lower()):
        status, blocked, scope_resolution = _condition_gate(spec, context, scope_diagnostic)
        value, missing = _eval(spec.expression, context)
        diagnostic = {True:"TRUE",False:"FALSE",None:"UNKNOWN"}[value]
        if scope_resolution == "BOTH_SOURCE_READINGS_AGREE_ON_OTHER_CONDITION":
            active = "FALSE"
        else:
            active = "UNKNOWN" if blocked or value is None else diagnostic
        labels = [{"label":l,"tier":t,"target_wave":w} for l,t,w in spec.labels]
        source_scope_branches = None
        if scope_diagnostic and spec.hold and "CONDITION_HEADER_DENOMINATOR" in spec.hold:
            global_map = scope_diagnostic["global_rule_identifier_interpretation"]
            local_map = scope_diagnostic["local_preconstructive_heading_interpretation"]
            source_scope_branches = {
                "global_rule_identifier": {
                    "condition_applicability": global_map["current_predicate_condition_applicability"],
                    "predicate_diagnostic_status": diagnostic,
                    "conditional_labels_if_this_reading_is_followed": labels if diagnostic != "FALSE" and global_map["current_predicate_condition_applicability"] == "APPLIES" else [],
                },
                "local_preconstructive_heading": {
                    "condition_applicability": local_map["current_predicate_condition_applicability"],
                    "predicate_diagnostic_status": diagnostic,
                    "conditional_labels_if_this_reading_is_followed": labels if diagnostic != "FALSE" and local_map["current_predicate_condition_applicability"] == "APPLIES" else [],
                },
                "branches_are_selected": False, "active_labels_from_either_branch": [],
                "agreement_gate": scope_diagnostic.get("scope_resolution") if scope_diagnostic else None,
            }
        out.append({"predicate_id":spec.id,"status":active,"diagnostic_status":diagnostic,
                    "source_hold":status,"source_scope_resolution":scope_resolution,"missing_dependencies":missing,
                    "conditional_labels":labels if value is not False else [],
                    "active_candidate_labels":labels if active == "TRUE" else [],
                    "conditional_exclusions":[{"label":l,"target_wave":w} for l,w in spec.exclude_labels] if value is not False else [],
                    "active_candidate_exclusions":[{"label":l,"target_wave":w} for l,w in spec.exclude_labels] if active == "TRUE" else [],
                    "conditional_scenario_exclusions":list(spec.exclude_scenarios) if value is not False else [],
                    "active_scenario_exclusions":list(spec.exclude_scenarios) if active == "TRUE" else [],
                    "conditional_annotation":spec.annotation if value is not False else None,
                    "active_annotation":spec.annotation if active == "TRUE" else None,
                    "source":spec.source,"source_pdf_sha256":SOURCE_SHA256,
                    "source_scope_branches":source_scope_branches,
                    "authority":AUTHORITY,"notes":spec.note,
                    "selection_authority":"NONE","structural_mutation_allowed":False})
    # Source-prescribed exclusion clauses remove labels only from their named
    # originating paragraph branch. They do not globally erase the same label from
    # other independent predicates or mutate the structural tree.
    by_id = {p["predicate_id"]: p for p in out}
    for spec, row in zip((x for x in SPECS if x.rule == int(rule) and x.condition == str(condition).lower()), out):
        row["excluded_by_predicates"] = []
        if row["status"] != "TRUE":
            continue
        for excluded_id in spec.exclude_predicates:
            source_row = by_id.get(excluded_id)
            if source_row is None:
                continue
            exclusions = {(x["label"], x["target_wave"]) for x in row["active_candidate_exclusions"]}
            before = list(source_row["active_candidate_labels"])
            source_row["active_candidate_labels"] = [x for x in before if (x["label"], x["target_wave"]) not in exclusions]
            removed = [x for x in before if (x["label"], x["target_wave"]) in exclusions]
            if removed:
                source_row["excluded_by_predicates"].append(spec.id)
    counts = {s:sum(1 for x in out if x["status"] == s) for s in ("TRUE","FALSE","UNKNOWN")}
    active_flat = [{**label, "predicate_id": row["predicate_id"]}
                   for row in out for label in row["active_candidate_labels"]]
    conditional_flat = [{**label, "predicate_id": row["predicate_id"]}
                        for row in out for label in row["conditional_labels"]]
    return {"rule":int(rule),"condition":str(condition).lower(),"status":"EXECUTED_WITH_EXPLICIT_UNRESOLVED_STATES",
            "predicate_count":len(out),"counts":counts,"predicates":out,
            "source_scope_conflict_diagnostic":scope_diagnostic,
            "candidate_labels":_dedupe(active_flat),
            "conditional_labels":_dedupe(conditional_flat),
            "candidate_exclusions":[x for p in out for x in p["active_candidate_exclusions"]],
            "conditional_exclusions":[x for p in out for x in p["conditional_exclusions"]],
            "scenario_exclusions":sorted({x for p in out for x in p["active_scenario_exclusions"]}),
            "annotations":[p["active_annotation"] for p in out if p["active_annotation"]],
            "source_sha256":SOURCE_SHA256,"authority":AUTHORITY,"selection_authority":"NONE",
            "structural_mutation_allowed":False,"certification_authority":"NONE"}

def _dedupe(items):
    """Deduplicate labels without collapsing evidence from distinct predicates."""
    seen=set(); out=[]
    for item in items:
        key=(item.get("label"),item.get("tier"),item.get("target_wave"),item.get("predicate_id"))
        if key not in seen:
            seen.add(key); out.append(dict(item))
    return out


# Position Indicator source examples and connector definitions are physically on
# PDF pp.157-162 (printed footer counters 145-150). The prior pp.121-126 locator
# was incorrect: those pages are still Rule 1-3 Pre-Constructive material.
# `-` joins labels in one Standard pattern; `++` separates Standard patterns and
# brackets an intervening x-wave. A trailing `*` on :3 is an editorial marker for
# a compacted polywave-or-higher base correction, not part of the Structure label.
_TOKEN_RE = re.compile(r"(?P<label>x:c3|:sL3|:F3|:c3|:L3|:s5|:L5|:5|:3|(?<![A-Za-z])sL3|(?<![A-Za-z])F3|(?<![A-Za-z])c3|(?<![A-Za-z])L3|(?<![A-Za-z])s5|(?<![A-Za-z])L5|(?<![A-Za-z])5|\?)(?P<compacted>\*)?", re.IGNORECASE)


def parse_pi_template(template: str) -> dict[str, Any]:
    text = str(template).strip(); tokens=[]; connectors=[]; compacted_positions=[]
    spans=list(_TOKEN_RE.finditer(text))
    if not spans:
        return {"template":text,"status":"UNRESOLVED_NO_POSITION_INDICATOR_TOKENS","labels":[],"connectors":[],"source":"Chapter 3 PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150"}
    prefix=text[:spans[0].start()].strip()
    if prefix:
        return {"template":text,"status":"UNRESOLVED_UNTOKENIZED_SOURCE_TEXT","labels":[],"connectors":[],"unparsed":prefix,"source":"Chapter 3 PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150"}
    for i, match in enumerate(spans):
        raw=match.group("label")
        norm=raw if raw == "?" or raw.lower().startswith(":") or raw.lower().startswith("x:") else ":"+raw
        canonical = {":f3":":F3", ":c3":":c3", ":sl3":":sL3", ":l3":":L3",
                     ":s5":":s5", ":l5":":L5", ":5":":5", ":3":":3"}
        if norm.lower() == "x:c3": norm="x:c3"
        elif norm != "?": norm=canonical.get(norm.lower(), norm)
        tokens.append(norm)
        if match.group("compacted"):
            compacted_positions.append(i)
        if i < len(spans)-1:
            op=text[match.end():spans[i+1].start()].strip()
            if op not in {"-","++"}:
                reason="UNRESOLVED_SOURCE_SINGLE_PLUS_NOT_DEFINED" if op == "+" else "UNRESOLVED_CONNECTOR"
                return {"template":text,"status":reason,"labels":tokens,"connectors":connectors,"unparsed":op,
                        "source":"Chapter 3 PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150"}
            connectors.append(op)
    tail=text[spans[-1].end():].strip()
    if tail:
        return {"template":text,"status":"UNRESOLVED_UNTOKENIZED_SOURCE_TEXT","labels":tokens,"connectors":connectors,"unparsed":tail,
                "source":"Chapter 3 PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150"}
    semantics={"-":"SAME_STANDARD_PATTERN","++":"STANDARD_PATTERN_BOUNDARY_WITH_INTERVENING_X_WAVE"}
    return {"template":text,"status":"PARSED_SOURCE_TEMPLATE","labels":tokens,"connectors":connectors,
            "compacted_base3_positions":compacted_positions,
            "connector_semantics":[semantics[x] for x in connectors],
            "source":"Chapter 3 PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150; '-' joins a Standard pattern and '++' separates Standard patterns with an intervening x-wave"}

def _norm_label(value):
    s=str(value or "").strip()
    if s.lower()=="x:c3": return "x:c3"
    if s == "?": return "?"
    return s if s.startswith(":") else ":"+s


def _finite_positive_length(values: Any, index: int) -> float | None:
    if not isinstance(values, (list, tuple)) or index >= len(values):
        return None
    try:
        import math
        value = float(values[index])
        return value if math.isfinite(value) and value > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _relative_size_check(checks: list[dict[str, Any]], evidence: Mapping[str, Any],
                         rule: str, indices: Sequence[int], predicate, note: str,
                         pattern_index: int | None = None) -> None:
    lengths = evidence.get("wave_price_lengths")
    vals = [_finite_positive_length(lengths, i) for i in indices]
    if any(v is None for v in vals):
        checks.append({"rule": rule, "status": "UNRESOLVED_RELATIVE_SIZE_EVIDENCE", "indices": list(indices),
                       "note": note + " Price-length measurement is missing/invalid; no size relationship is inferred.",
                       "standard_pattern_index": pattern_index, "source": "PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150", "relative_size_check": True, "selection_authority": "NONE"})
        return
    passed = bool(predicate(vals))
    source_locator = "PI Definitions and Sequences; physical PDF pp.158-159; printed footer counters146-147" if rule == "PI_XC3_GENERIC_BASE3_OUTSIDE_61_8_TO_161_8_PERCENT" else "PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150"
    checks.append({"rule": rule, "status": "PASS" if passed else "SOURCE_EXPLICIT_VIOLATION", "indices": list(indices),
                   "measured_price_lengths": vals, "note": note, "standard_pattern_index": pattern_index,
                   "source": source_locator, "relative_size_check": True, "selection_authority": "NONE"})


def _run_pi_relative_size_tests(labels: list[str], spans: Sequence[tuple[int, int]], evidence: Mapping[str, Any], checks: list[dict[str, Any]]) -> None:
    lengths = evidence.get("wave_price_lengths")
    # Rule: when two F3 labels occur in the same sequence, the second F3 begins a
    # smaller-magnitude pattern. Compare successive F3 anchors within each ++ span.
    for pattern_index, (lo, hi) in enumerate(spans):
        f3s = [i for i in range(lo, hi) if labels[i] == ":F3"]
        for left, right in zip(f3s, f3s[1:]):
            _relative_size_check(checks, evidence, "PI_ADJACENT_F3_STARTS_SMALLER_PATTERN", [left, right],
                                 lambda v: v[1] < v[0],
                                 "The second F3 starts a new pattern of smaller price magnitude than the preceding F3.", pattern_index)

    # Exact source-listed or source-example sequences and their stated price relations.
    # Indices are relative to the standard-pattern span; all checks are tri-state.
    for pattern_index, (lo, hi) in enumerate(spans):
        part = labels[lo:hi]
        def idx(label, occurrence=0):
            found = [i for i, x in enumerate(part) if x == label]
            return (lo + found[occurrence]) if occurrence < len(found) else None
        def apply(rule, idxs, predicate, note):
            if any(i is None for i in idxs):
                return
            _relative_size_check(checks, evidence, rule, idxs, predicate, note, pattern_index)

        # F3 definition examples (physical PDF p.157 / footer 145).
        if part == [":5", ":F3", ":5", ":F3", ":L5"]:
            apply("PI_F3_SECOND_5_AT_LEAST_38_2_PERCENT_FIRST_5", [lo, lo+2], lambda v: v[1] >= .382*v[0],
                  "The second :5 must be at least 38.2% of the first :5.")
        if part == [":5", ":F3", ":L5"]:
            apply("PI_F3_L5_AT_LEAST_38_2_PERCENT_5", [lo, lo+2], lambda v: v[1] >= .382*v[0],
                  "The L5 must be at least 38.2% of the preceding :5.")
        if part == [":s5", ":F3", ":L5"]:
            apply("PI_F3_L5_GREATER_THAN_S5", [lo, lo+2], lambda v: v[1] > v[0],
                  "The L5 must be greater than 100% of the preceding :s5.")

        # c3 definition examples and relative-size alternatives (physical PDF p.157-158).
        if part == [":F3", ":c3", ":5"]:
            apply("PI_C3_5_GREATER_THAN_C3", [lo+1, lo+2], lambda v: v[1] > v[0],
                  "In F3-c3-5, the :5 must be larger than the c3.")
        if part == [":F3", ":c3", ":s5"]:
            apply("PI_C3_S5_GREATER_THAN_C3_BY_SEQUENCE_2_CROSS_REFERENCE", [lo+1, lo+2], lambda v: v[1] > v[0],
                  "In F3-c3-s5, sequence 3 directs the analyst to apply sequence 2's conditions: s5 must exceed c3.")
            f3 = _finite_positive_length(lengths, lo) if isinstance(lengths, (list, tuple)) else None
            s5_len = _finite_positive_length(lengths, lo+2) if isinstance(lengths, (list, tuple)) else None
            if f3 is None or s5_len is None:
                checks.append({"rule":"PI_C3_S5_AT_LEAST_161_8_OF_F3_REQUIRES_61_8_RETRACE", "status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE",
                    "indices":[lo,lo+2],"note":"Sequence 3 refers to sequence 2: when s5 is at least 161.8% of F3, s5 must be retraced at least 61.8%; sizes are missing.",
                    "standard_pattern_index":pattern_index,"source":"PI Definitions and Sequences; physical PDF p.158; printed footer counter146; c3 sequence 3 cross-references sequence 2","selection_authority":"NONE"})
            elif s5_len >= 1.618*f3:
                retraces=evidence.get("following_wave_retracement_fraction_by_index")
                retrace=_read_evidence_index(retraces,lo+2)
                try: retrace=float(retrace) if retrace is not None else None
                except (TypeError,ValueError,OverflowError): retrace=None
                checks.append({"rule":"PI_C3_S5_AT_LEAST_161_8_OF_F3_REQUIRES_61_8_RETRACE",
                    "status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE" if retrace is None else ("PASS" if retrace>=.618 else "SOURCE_EXPLICIT_VIOLATION"),
                    "indices":[lo,lo+2],"measured_following_retracement":retrace,
                    "note":"If s5 is at least 161.8% of F3, its subsequent retracement must be at least 61.8%.",
                    "standard_pattern_index":pattern_index,"source":"PI Definitions and Sequences; physical PDF p.158; printed footer counter146; c3 sequence 3 cross-references sequence 2","selection_authority":"NONE"})
            f3 = _finite_positive_length(lengths, lo) if isinstance(lengths, (list, tuple)) else None
            five = _finite_positive_length(lengths, lo+2) if isinstance(lengths, (list, tuple)) else None
            if f3 is not None and five is not None and five >= 1.618*f3:
                retraces = evidence.get("following_wave_retracement_fraction_by_index")
                retrace = None
                if isinstance(retraces, Mapping): retrace = retraces.get(str(lo+2), retraces.get(lo+2))
                try: retrace = float(retrace) if retrace is not None else None
                except (TypeError, ValueError): retrace = None
                if retrace is None:
                    checks.append({"rule":"PI_F3_5_EXTENDED_REQUIRES_61_8_RETRACE","status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE",
                        "indices":[lo,lo+2],"note":"When :5 is >=161.8% of F3, its following retracement must be >=61.8%; following-wave retracement is missing.",
                        "standard_pattern_index":pattern_index,"source":"PI Definitions and Sequences; physical PDF pp.158-159; printed footer counters146-147","relative_size_check":True,"selection_authority":"NONE"})
                else:
                    checks.append({"rule":"PI_F3_5_EXTENDED_REQUIRES_61_8_RETRACE","status":"PASS" if retrace>=.618 else "SOURCE_EXPLICIT_VIOLATION",
                        "indices":[lo,lo+2],"measured_following_retracement":retrace,"note":"Extended :5 needs at least 61.8% following retracement.",
                        "standard_pattern_index":pattern_index,"source":"PI Definitions and Sequences; physical PDF pp.158-159; printed footer counters146-147","relative_size_check":True,"selection_authority":"NONE"})
        if part == [":F3", ":c3", ":c3", ":c3"]:
            apply("PI_C3_SECOND_OR_THIRD_IS_EXTREME_OF_FOUR", [lo+2,lo+3,lo,lo+1],
                  lambda v: v[0] in (min(v),max(v)) or v[1] in (min(v),max(v)),
                  "The second or third c3 must be the smallest or largest of all four Structure labels.")
        if part == [":F3", ":c3", ":c3", ":c3", ":L3"]:
            apply("PI_L3_OR_LAST_C3_IS_EXTREME_OF_FIVE", [lo,lo+1,lo+2,lo+3,lo+4],
                  lambda v: v[3] in (min(v),max(v)) or v[4] in (min(v),max(v)),
                  "The last c3 or L3 must be the smallest or largest of all five Structure labels.")
        if part == [":F3", ":c3", ":c3", ":sL3", ":L3"]:
            # The source contains competing instructions for this exact label series:
            # p.158 c3 example 6 says sL3 is the smallest; p.160 L3 definition
            # example 2 says L3 is the smallest. Keep both noncanonical tests.
            apply("PI_C3_EXAMPLE_6_SL3_SMALLEST_OF_FIVE_SOURCE_READING", [lo,lo+1,lo+2,lo+3,lo+4], lambda v: v[3] == min(v),
                  "Physical p.158: the sL3 must be the smallest of all five Structure labels; p.160 gives a competing L3-smallest reading.")
            apply("PI_L3_SMALLEST_OF_FIVE", [lo,lo+1,lo+2,lo+3,lo+4], lambda v: v[4] == min(v),
                  "Physical p.160: the L3 must be the smallest of all five Structure labels; p.158 gives a competing sL3-smallest reading.")
            lengths_local = [_finite_positive_length(lengths, i) for i in range(lo, lo+5)] if isinstance(lengths, (list, tuple)) else [None]*5
            if any(v is None for v in lengths_local):
                checks.append({"rule":"PI_L3_SMALLEST_REQUIRES_VIOLENT_RETRACE", "status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE",
                    "indices":[lo,lo+1,lo+2,lo+3,lo+4],
                    "note":"The source's violent-retracement requirement applies when L3 is the smallest of the five; price lengths are incomplete.",
                    "source":"PI Definitions and Sequences; physical PDF p.160; printed footer counter148", "selection_authority":"NONE"})
            elif lengths_local[4] == min(lengths_local):
                violent = evidence.get("l3_violently_retraced")
                checks.append({"rule":"PI_L3_SMALLEST_REQUIRES_VIOLENT_RETRACE",
                    "status":"UNRESOLVED_QUALITATIVE_EVIDENCE" if violent is None else ("PASS" if violent is True else "SOURCE_EXPLICIT_VIOLATION"),
                    "indices":[lo+4], "observed":violent,
                    "note":"When L3 is the smallest of the five, the source requires a violent retracement; no numeric threshold is supplied.",
                    "source":"PI Definitions and Sequences; physical PDF p.160; printed footer counter148", "selection_authority":"NONE"})
        if part == [":c3", ":c3", ":c3", ":L3"]:
            apply("PI_L3_OR_LAST_C3_EXTREME_OF_FOUR", [lo,lo+1,lo+2,lo+3],
                  lambda v: ((v[3] == min(v) and v[2] == sorted(v)[1]) or
                             v[3] == max(v) or v[2] == max(v)),
                  "L3 must be the smallest with the last c3 next-smallest, OR L3/last c3 must be the longest.")
        if part == [":c3", ":sL3", ":L3"]:
            apply("PI_SL3_L3_RATIO_OUTSIDE_61_8_TO_100", [lo+1,lo+2],
                  lambda v: v[1] <= .618*v[0] or v[1] > 1.0*v[0],
                  "L3 must be <=61.8% of sL3 OR >100% of sL3.")
        if part == [":F3", ":c3", ":c3", ":sL3", ":L3"]:
            evidence_flag = evidence.get("l3_is_smallest_wave")
            if evidence_flag is True:
                violent = evidence.get("l3_violently_retraced")
                if violent is None:
                    checks.append({"rule":"PI_SL3_L3_SMALLEST_REQUIRES_VIOLENT_RETRACE","status":"UNRESOLVED_CONFIRMATION","indices":[lo+4],
                        "note":"When L3 is the smallest wave, the source requires it to be violently retraced.",
                        "standard_pattern_index":pattern_index,"source":"PI Definitions and Sequences; physical PDF pp.159-162; printed footer counters147-150","relative_size_check":True,"selection_authority":"NONE"})
                else:
                    checks.append({"rule":"PI_SL3_L3_SMALLEST_REQUIRES_VIOLENT_RETRACE","status":"PASS" if violent is True else "SOURCE_EXPLICIT_VIOLATION",
                        "indices":[lo+4],"note":"Smallest L3 is violently retraced.","standard_pattern_index":pattern_index,
                        "source":"PI Definitions and Sequences; physical PDF pp.159-162; printed footer counters147-150","selection_authority":"NONE"})

        # Generic compacted :3 -- x:c3 -- :3 example (physical PDF p.158 / footer 146).
        # The x:c3 must be <61.8% or >161.8% of the first :3; the source does not
        # authorize replacing this disjoint condition with a nearest-band guess.
        if part == [":3", "x:c3", ":3"]:
            apply("PI_XC3_GENERIC_BASE3_OUTSIDE_61_8_TO_161_8_PERCENT",
                  [lo,lo+1], lambda v: v[1] < .618*v[0] or v[1] > 1.618*v[0],
                  "In :3-x:c3-:3, the x:c3 must be below 61.8% or above 161.8% of the first :3.")

        # x:c3 exact examples (physical PDF p.159 / footer 147).
        if part == [":L3", "x:c3", ":F3", ":c3"]:
            apply("PI_XC3_C3_LARGER_THAN_L3_AND_F3", [lo,lo+2,lo+3], lambda v: v[2]>v[0] and v[2]>v[1],
                  "In L3 ++ x:c3 ++ F3-c3, c3 must be larger than L3 and F3.")
        if part == [":L3", "x:c3", ":5", ":c3"]:
            apply("PI_XC3_C3_LARGER_THAN_L3_AND_5", [lo,lo+2,lo+3], lambda v: v[2]>v[0] and v[2]>v[1],
                  "In L3 ++ x:c3 ++ 5-c3, c3 must be larger than L3 and 5.")
        if part == [":5", "x:c3", ":5", ":F3"]:
            apply("PI_XC3_SMALLER_THAN_BOTH_5S", [lo,lo+1,lo+2], lambda v: v[1]<v[0] and v[1]<v[2],
                  "In 5 ++ x:c3 ++ 5-F3, x:c3 must be smaller than both 5s.")
        if part == [":5", "x:c3", ":F3", ":c3"]:
            apply("PI_XC3_SMALLER_THAN_5_AND_F3", [lo,lo+1,lo+2], lambda v: v[1]<v[0] and v[1]<v[2],
                  "In 5 ++ x:c3 ++ F3-c3, x:c3 must be smaller than 5 and F3.")
        if part == [":s5", "x:c3", ":5", ":F3"]:
            apply("PI_XC3_SMALLER_THAN_S5_AND_5", [lo,lo+1,lo+2], lambda v: v[1]<v[0] and v[1]<v[2],
                  "In s5 ++ x:c3 ++ 5-F3, x:c3 must be smaller than s5 and 5.")
        if part == [":s5", "x:c3", ":F3", ":c3"]:
            apply("PI_XC3_SMALLER_THAN_S5_AND_F3", [lo,lo+1,lo+2], lambda v: v[1]<v[0] and v[1]<v[2],
                  "In s5 ++ x:c3 ++ F3-c3, x:c3 must be smaller than s5 and F3.")
        if part == [":L5", "x:c3", ":F3", ":c3"]:
            apply("PI_XC3_LARGER_THAN_L5_AND_F3", [lo,lo+1,lo+2], lambda v: v[1]>v[0] and v[1]>v[2],
                  "In L5 ++ x:c3 ++ F3-c3, x:c3 must be larger than L5 and F3.")


def _run_pi_template_relative_size_tests(labels: list[str], connectors: Sequence[str],
                                         evidence: Mapping[str, Any], checks: list[dict[str, Any]]) -> None:
    """Execute source-listed size relations spanning ++ x-wave connectors.

    Whole-template evaluation is required: splitting at ++ first makes the
    book's cross-pattern x:c3 size examples unreachable.
    """
    part = tuple(labels)
    ops = tuple(connectors)

    def numeric(rule: str, indices: Sequence[int], predicate, note: str) -> None:
        _relative_size_check(checks, evidence, rule, indices, predicate, note)

    def qualitative(rule: str, index: int, key: str, note: str) -> None:
        value = _read_evidence_index(evidence.get(key), index)
        checks.append({"rule": rule,
            "status": "UNRESOLVED_QUALITATIVE_EVIDENCE" if value is None else "ANNOTATION_ONLY",
            "indices": [index], "observed": value, "note": note,
            "source": "PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150",
            "selection_authority": "NONE", "relative_size_check": False})

    # :5 examples (physical PDF p.161 / footer 149).
    if part == ("?", ":5", ":F3", ":s5", ":F3") and ops == ("-", "-", "-", "-"):
        numeric("PI_S5_GREATER_THAN_FIRST_5", [1, 3], lambda v: v[1] > v[0],
                "The s5 is larger than the preceding first :5.")
        numeric("PI_FIRST_F3_SHORTER_THAN_PRECEDING_5", [1, 2], lambda v: v[1] < v[0],
                "The first F3 is shorter than its preceding :5.")
        numeric("PI_SECOND_F3_SHORTER_THAN_PRECEDING_S5", [3, 4], lambda v: v[1] < v[0],
                "The second F3 is shorter than its preceding s5.")
    if part == ("?", ":5", ":F3", ":s5", "x:c3") and ops == ("-", "-", "-", "++"):
        numeric("PI_XC3_SHORTER_THAN_S5_IN_F3_S5_XC3", [3, 4], lambda v: v[1] < v[0],
                "The x:c3 must be smaller than s5.")
        numeric("PI_F3_SHORTER_THAN_BOTH_5_AND_S5", [2, 1, 3], lambda v: v[0] < v[1] and v[0] < v[2],
                "The F3 between the first :5 and s5 must be shorter than both.")
    if part == (":5", ":F3", ":5", "x:c3") and ops == ("-", "-", "++"):
        numeric("PI_F3_EXAMPLE_6_SECOND_5_AT_LEAST_38_2_PERCENT_OF_FIRST_5", [0, 2],
                lambda v: v[1] >= 0.382 * v[0],
                "F3 example 6: the second :5 must be at least 38.2% of the first :5.")
    if part == (":5", ":F3", ":s5", "x:c3") and ops == ("-", "-", "++"):
        numeric("PI_F3_EXAMPLE_7_S5_AT_LEAST_38_2_PERCENT_OF_5", [0, 2],
                lambda v: v[1] >= 0.382 * v[0],
                "F3 example 7: the s5 price length must be at least 38.2% of the preceding :5.")
    if part == (":F3", ":5", ":F3", ":L5") and ops == ("-", "-", "-"):
        numeric("PI_L5_GREATER_THAN_PRECEDING_5", [1, 3], lambda v: v[1] > v[0],
                "In F3-5-F3-L5, L5 must be longer than the first :5.")
        shared_map = evidence.get("f3_price_territory_overlap_by_pair")
        shared = shared_map.get("0:2", shared_map.get("0,2")) if isinstance(shared_map, Mapping) else None
        checks.append({"rule": "PI_F3_LABELS_DO_NOT_SHARE_SIMILAR_PRICE_TERRITORY",
            "status": "UNRESOLVED_QUALITATIVE_EVIDENCE" if shared is None else ("SOURCE_EXPLICIT_VIOLATION" if shared is True else "PASS"),
            "indices": [0, 2], "observed_share": shared,
            "note": "The two F3 labels cannot share similar price territory; the source provides no numeric overlap threshold.",
            "source": "PI Definitions and Sequences; physical PDF p.161; printed footer counter149",
            "selection_authority": "NONE"})
    if part == (":5", "x:c3", ":5", ":F3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_SMALLER_THAN_BOTH_5S", [0, 1, 2], lambda v: v[1] < v[0] and v[1] < v[2],
                "The x:c3 must be smaller than both :5 labels.")
    if part == (":F3", ":5", "x:c3", ":F3") and ops == ("-", "++", "++"):
        numeric("PI_XC3_AND_FIRST_F3_SMALLER_THAN_5", [1, 2, 0],
                lambda v: v[1] < v[0] and v[2] < v[0],
                "The x:c3 and first F3 must be smaller than the :5.")
        qualitative("PI_FINAL_F3_USUALLY_LARGER_THAN_XC3", 3, "final_f3_larger_than_xc3_by_index",
                    "The final F3 is described as almost always larger than x:c3; this is a preference, not a hard exclusion.")
    if part == (":F3", ":5", "x:c3", ":5") and ops == ("-", "++", "++"):
        numeric("PI_XC3_SMALLER_THAN_BOTH_5S", [1, 2, 3], lambda v: v[1] < v[0] and v[1] < v[2],
                "The x:c3 must be smaller than both :5 labels.")
        numeric("PI_FIRST_F3_SMALLER_THAN_FIRST_5", [1, 0], lambda v: v[1] < v[0],
                "The first F3 must be smaller than the first :5.")
    if part == (":c3", ":5", "x:c3", ":F3") and ops == ("-", "++", "++"):
        numeric("PI_XC3_EITHER_BELOW_61_8_OR_AT_LEAST_161_8_OF_5", [1, 2],
                lambda v: v[1] < .618 * v[0] or v[1] >= 1.618 * v[0],
                "The x:c3 is <61.8% or >=161.8% of :5.")
        qualitative("PI_F3_USUALLY_BELOW_XC3_WHEN_XC3_EXTENDED", 3, "f3_smaller_than_xc3_by_index",
                    "When x:c3 is >=161.8% of :5, F3 is described as almost always smaller than x:c3.")
        qualitative("PI_F3_USUALLY_ABOVE_XC3_WHEN_XC3_SMALL", 3, "f3_larger_than_xc3_by_index",
                    "When x:c3 is <61.8% of :5, F3 is described as almost always larger than x:c3.")

    # x:c3 sequences (physical PDF pp.158-159 / footer146-147); relations span ++.
    if part == (":L3", "x:c3", ":F3", ":c3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_L3_F3_C3_LAST_C3_EXCEEDS_L3_AND_F3", [0, 2, 3],
                lambda v: v[2] > v[0] and v[2] > v[1],
                "In L3 ++ x:c3 ++ F3-c3, the final c3 must be larger than L3 and F3.")
    if part == (":L3", "x:c3", ":5", ":c3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_L3_5_C3_LAST_C3_EXCEEDS_L3_AND_5", [0, 2, 3],
                lambda v: v[2] > v[0] and v[2] > v[1],
                "In L3 ++ x:c3 ++ 5-c3, the final c3 must be larger than L3 and :5.")
    if part == (":5", "x:c3", ":5", ":F3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_SMALLER_THAN_BOTH_5S", [0, 1, 2], lambda v: v[1] < v[0] and v[1] < v[2],
                "In 5 ++ x:c3 ++ 5-F3, x:c3 must be smaller than both :5 labels.")
    if part == (":5", "x:c3", ":F3", ":c3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_SMALLER_THAN_5_AND_F3", [0, 1, 2], lambda v: v[1] < v[0] and v[1] < v[2],
                "In 5 ++ x:c3 ++ F3-c3, x:c3 must be smaller than :5 and F3.")
    if part == (":s5", "x:c3", ":5", ":F3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_SMALLER_THAN_S5_AND_5", [0, 1, 2], lambda v: v[1] < v[0] and v[1] < v[2],
                "In s5 ++ x:c3 ++ 5-F3, x:c3 must be smaller than s5 and :5.")
    if part == (":s5", "x:c3", ":F3", ":c3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_SMALLER_THAN_S5_AND_F3", [0, 1, 2], lambda v: v[1] < v[0] and v[1] < v[2],
                "In s5 ++ x:c3 ++ F3-c3, x:c3 must be smaller than s5 and F3.")
    if part == (":L5", "x:c3", ":F3", ":c3") and ops == ("++", "++", "-"):
        numeric("PI_XC3_LARGER_THAN_L5_AND_F3", [0, 1, 2], lambda v: v[1] > v[0] and v[1] > v[2],
                "In L5 ++ x:c3 ++ F3-c3, x:c3 must be larger than L5 and F3.")

    # L3 / sL3 definition examples (physical PDF p.160 / footer148).
    # Source sequences may carry a trailing question-mark for omitted future action;
    # the placeholder is not a price-bearing wave and must not suppress the checks.
    if part == (":c3", ":sL3", ":L3", "?") and ops == ("-", "-", "-"):
        numeric("PI_SL3_L3_RATIO_OUTSIDE_61_8_TO_100", [1, 2],
                lambda v: v[1] <= .618 * v[0] or v[1] > 1.0 * v[0],
                "In c3-sL3-L3-?, L3 must be <=61.8% of sL3 OR >100% of sL3.")
    if part == (":F3", ":c3", ":c3", ":c3", ":L3", "?") and ops == ("-", "-", "-", "-", "-"):
        numeric("PI_L3_GREATER_THAN_SECOND_OR_THIRD_C3", [2, 3, 4],
                lambda v: v[2] > v[0] or v[2] > v[1],
                "In F3-c3-c3-c3-L3-?, L3 must be larger than the second OR third c3.")
    if part == (":F3", ":c3", ":c3", ":sL3", ":L3", "?") and ops == ("-", "-", "-", "-", "-"):
        # p.158 c3 sequence 6 identifies sL3 as the smallest; p.160 L3 sequence 2
        # identifies L3 as the smallest. Preserve both source readings explicitly.
        numeric("PI_C3_EXAMPLE_6_SL3_SMALLEST_OF_FIVE_SOURCE_READING", [0, 1, 2, 3, 4],
                lambda v: v[3] == min(v),
                "Chapter 3 c3 sequence 6 (physical p.158): sL3 must be the smallest of all five Structure labels. This source reading conflicts with the L3 definition example on p.160; both checks remain parallel.")
        numeric("PI_L3_SMALLEST_OF_FIVE", [0, 1, 2, 3, 4],
                lambda v: v[4] == min(v),
                "Chapter 3 L3 definition sequence 2 (physical p.160): L3 must be the smallest of the five Structure labels. The c3 definition on p.158 gives a competing sL3-smallest instruction; neither is preferred.")
        values = [_finite_positive_length(evidence.get("wave_price_lengths"), i) for i in range(5)]
        if all(v is not None for v in values) and values[4] == min(values):
            violent = evidence.get("l3_violently_retraced")
            checks.append({"rule":"PI_L3_SMALLEST_REQUIRES_VIOLENT_RETRACE",
                "status":"UNRESOLVED_QUALITATIVE_EVIDENCE" if violent is None else ("PASS" if violent is True else "SOURCE_EXPLICIT_VIOLATION"),
                "indices":[4], "observed":violent,
                "note":"When L3 is the smallest of the five, the source requires a violent retracement; no numeric threshold is supplied.",
                "source":"PI Definitions and Sequences; physical PDF p.160; printed footer counter148", "selection_authority":"NONE"})
    if part == (":sL3", ":L3", "x:c3", ":F3") and ops == ("-", "++", "++"):
        numeric("PI_SL3_AND_XC3_SAME_SIDE_OF_L3", [0, 1, 2],
                lambda v: (v[0] > v[1] and v[2] > v[1]) or (v[0] < v[1] and v[2] < v[1]),
                "In sL3-L3 ++ x:c3 ++ F3, sL3 and x:c3 must both be larger than L3 or both be smaller than L3.")

    # c3 definition's L5 conditional applies even where a trailing '?' marks
    # omitted future context (physical PDF p.158 / footer146).
    if part == (":F3", ":c3", ":L5", "?") and ops == ("-", "-", "-"):
        vals = [_finite_positive_length(evidence.get("wave_price_lengths"), i) for i in range(3)]
        if any(v is None for v in vals):
            checks.append({"rule":"PI_L5_SHORTER_THAN_C3_REQUIRES_SWIFT_EXCEEDANCE", "status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE",
                "indices":[0,1,2], "note":"Missing price lengths prevent evaluation of the conditional L5-shorter-than-c3 branch.",
                "source":"PI Definitions and Sequences; physical PDF p.158; printed footer counter146", "selection_authority":"NONE"})
        elif vals[2] < vals[1]:
            swift = evidence.get("f3_start_or_c3_end_exceeded_swiftly")
            checks.append({"rule":"PI_L5_SHORTER_THAN_C3_REQUIRES_SWIFT_EXCEEDANCE", "status":"UNRESOLVED_QUALITATIVE_EVIDENCE" if swift is None else ("PASS" if swift is True else "SOURCE_EXPLICIT_VIOLATION"),
                "indices":[0,1,2], "observed_swift_exceedance":swift,
                "note":"When L5 is shorter than c3, the start of F3 or end of c3 must be exceeded swiftly; 'swiftly' is not converted to a numeric cutoff.",
                "source":"PI Definitions and Sequences; physical PDF p.158; printed footer counter146", "selection_authority":"NONE"})

    # s5 examples (physical PDF p.162 / footer 150).
    if part == (":5", ":F3", ":s5", "x:c3", ":F3") and ops == ("-", "-", "++", "++"):
        numeric("PI_XC3_AND_FIRST_F3_SMALLER_THAN_S5", [2, 3, 1],
                lambda v: v[1] < v[0] and v[2] < v[0],
                "The x:c3 and first F3 must be smaller than s5.")
    if part == (":5", ":F3", ":s5", ":F3", ":L5") and ops == ("-", "-", "-", "-"):
        numeric("PI_S5_EXCEEDS_FIRST_5", [0, 2], lambda v: v[1] > v[0],
                "The s5 is larger than the first :5.")
        numeric("PI_BOTH_F3S_SHORTER_THAN_S5", [2, 1, 3], lambda v: v[1] < v[0] and v[2] < v[0],
                "Both F3 labels must be smaller than s5.")
        numeric("PI_L5_GREATER_THAN_S5", [2, 4], lambda v: v[1] > v[0],
                "L5 must be longer than s5.")
    if part == (":F3", ":c3", ":s5", "x:c3", ":F3") and ops == ("-", "-", "++", "++"):
        numeric("PI_C3_AND_XC3_SMALLER_THAN_S5", [2, 1, 3], lambda v: v[1] < v[0] and v[2] < v[0],
                "The c3 and x:c3 must be smaller than s5.")
        qualitative("PI_FINAL_F3_USUALLY_LARGER_THAN_XC3_AFTER_S5", 4, "final_f3_larger_than_xc3_by_index",
                    "The final F3 is usually larger than x:c3; this is not a hard size rejection.")

    # L5 examples (physical PDF p.162 / footer 150).
    if part == (":5", ":F3", ":L5", "?"):
        numeric("PI_F3_SHORTER_THAN_FIRST_5_AND_L5", [0, 1, 2], lambda v: v[1] < v[0] and v[1] < v[2],
                "F3 must be shorter than both :5 and L5.")
    if part == (":s5", ":F3", ":L5", "?"):
        numeric("PI_L5_GREATER_THAN_S5", [0, 2], lambda v: v[1] > v[0],
                "L5 must be longer than s5.")
        l5_pref = _finite_positive_length(evidence.get("wave_price_lengths"), 2)
        s5_pref = _finite_positive_length(evidence.get("wave_price_lengths"), 0)
        checks.append({"rule":"PI_L5_PREFERRED_AT_LEAST_161_8_OF_S5","status":"ANNOTATION_ONLY" if l5_pref is not None and s5_pref is not None and l5_pref >= 1.618*s5_pref else "UNRESOLVED_QUALITATIVE_PREFERENCE",
            "indices":[0,2],"measured_price_lengths":[s5_pref,l5_pref],
            "note":"Source says L5 is preferably >=161.8% of s5; below that preference is not a source-explicit violation.",
            "source":"PI Definitions and Sequences; physical PDF p.162; printed footer counter150","relative_size_check":False,"selection_authority":"NONE"})
    if part == (":F3", ":c3", ":L5"):
        lengths = evidence.get("wave_price_lengths")
        c3_len = _finite_positive_length(lengths, 1)
        l5_len = _finite_positive_length(lengths, 2)
        if c3_len is None or l5_len is None:
            checks.append({"rule":"PI_L5_SHORTER_THAN_C3_REQUIRES_SWIFT_EXCEEDANCE","status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE",
                "indices":[1,2],"note":"The source condition applies only if L5 is shorter than c3; missing size evidence remains unresolved.",
                "source":"PI Definitions and Sequences; physical PDF p.158; printed footer counter146","relative_size_check":True,"selection_authority":"NONE"})
        elif l5_len < c3_len:
            swift = evidence.get("f3_start_or_c3_end_exceeded_swiftly")
            checks.append({"rule":"PI_L5_SHORTER_THAN_C3_REQUIRES_SWIFT_EXCEEDANCE",
                "status":"UNRESOLVED_QUALITATIVE_EVIDENCE" if swift is None else ("PASS" if swift is True else "SOURCE_EXPLICIT_VIOLATION"),
                "indices":[0,1,2],"observed_swift_exceedance":swift,
                "note":"When L5 is shorter than c3, the start of F3 or end of c3 must be exceeded swiftly; 'swiftly' is not converted to a numeric cutoff.",
                "source":"PI Definitions and Sequences; physical PDF p.158; printed footer counter146","relative_size_check":False,"selection_authority":"NONE"})
    if part == (":F3", ":c3", ":L5", "?"):
        # The source says L5 is almost certainly shorter than c3 when c3 is >=138.2% of F3.
        # This is emitted as a preference annotation only, never a hard fail.
        f3 = _finite_positive_length(evidence.get("wave_price_lengths"), 0)
        c3 = _finite_positive_length(evidence.get("wave_price_lengths"), 1)
        l5 = _finite_positive_length(evidence.get("wave_price_lengths"), 2)
        if f3 is None or c3 is None or l5 is None:
            checks.append({"rule":"PI_L5_PREFERRED_SHORTER_THAN_C3_WHEN_C3_GE_138_2_OF_F3","status":"UNRESOLVED_RELATIVE_SIZE_EVIDENCE",
                "indices":[0,1,2],"note":"Conditional qualitative preference; source says L5 is almost certainly shorter than c3 if c3 is >=138.2% of F3.",
                "source":"PI Definitions and Sequences; physical PDF p.162; printed footer counter150","relative_size_check":False,"selection_authority":"NONE"})
        elif c3 >= 1.382*f3:
            checks.append({"rule":"PI_L5_PREFERRED_SHORTER_THAN_C3_WHEN_C3_GE_138_2_OF_F3","status":"ANNOTATION_ONLY",
                "indices":[0,1,2],"observed_l5_shorter_than_c3":bool(l5<c3),
                "note":"Conditional preference is recorded but never treated as a hard rejection.",
                "source":"PI Definitions and Sequences; physical PDF p.162; printed footer counter150","relative_size_check":False,"selection_authority":"NONE"})
    if part == (":F3", ":c3", ":L5", "x:c3", ":F3") and ops == ("-", "-", "++", "++"):
        numeric("PI_C3_AND_XC3_LARGER_THAN_L5", [1, 2, 3], lambda v: v[0] > v[1] and v[2] > v[1],
                "Both c3 and x:c3 must be larger than L5.")
        numeric("PI_FINAL_F3_SMALLER_THAN_XC3", [3, 4], lambda v: v[1] < v[0],
                "The final F3 must be smaller than x:c3.")


def _read_evidence_index(mapping: Any, index: int) -> Any:
    if isinstance(mapping, Mapping):
        return mapping.get(str(index), mapping.get(index))
    if isinstance(mapping, (list, tuple)) and index < len(mapping):
        return mapping[index]
    return None

def validate_positioned_sequence(sequence: Sequence[Any] | str, evidence: Mapping[str, Any] | None = None) -> dict[str, Any]:
    evidence = dict(evidence or {})
    parsed_compacted_positions = set()
    if isinstance(sequence, str):
        parsed = parse_pi_template(sequence)
        if parsed["status"] != "PARSED_SOURCE_TEMPLATE":
            return {"labels":parsed.get("labels",[]),"checks":[],"status":"UNRESOLVED_TEMPLATE_PARSE",
                    "parse_audit":parsed,"candidate_labels_preserved":True,"authority":AUTHORITY,
                    "structural_mutation_allowed":False}
        sequence = parsed["labels"]
        parsed_compacted_positions = set(parsed.get("compacted_base3_positions", []))
        evidence.setdefault("connectors", parsed.get("connectors", []))
    rows=[]
    for index, item in enumerate(sequence):
        if isinstance(item, Mapping): rows.append({**item,"label":_norm_label(item.get("label"))})
        else:
            compacted = index in parsed_compacted_positions
            rows.append({"label":_norm_label(item), "compacted_pattern":compacted,
                         "base_structure_label":":3" if compacted else None})
    labels=[x["label"] for x in rows]; n=len(labels); checks=[]
    for index, row in enumerate(rows):
        if row.get("compacted_pattern") is True:
            checks.append({"rule":"PI_COMPACTED_POLYWAVE_RETAIN_BASE_3",
                "status":"PASS" if row.get("base_structure_label")==":3" and row.get("label")==":3" else "SOURCE_EXPLICIT_VIOLATION",
                "indices":[index],
                "note":"Starred :3 denotes a compacted polywave/higher correction represented by its base Structure :3; no alphabetic Position Indicator is substituted.",
                "source":"PI Definitions and Sequences; physical PDF pp.158-159; printed footer counters146-147; compacted :3 footnotes",
                "selection_authority":"NONE", "structural_mutation_allowed":False})
    connectors=list(evidence.get("connectors") or [])
    # `++` separates standard patterns; `+` and `-` remain intra-template connectors.
    spans=[]; begin=0
    for i,connector in enumerate(connectors):
        if connector == "++":
            spans.append((begin,i+1)); begin=i+1
    spans.append((begin,n))
    if len(connectors) not in {0,max(0,n-1)}:
        checks.append({"rule":"PI_CONNECTOR_ARITY","status":"UNRESOLVED_CONNECTOR_ARITY","indices":[],
                       "note":"Connector count must equal label count minus one.","source":"PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150","selection_authority":"NONE"})
    def add(rule,status,indices=(),note="",pattern_index=None):
        checks.append({"rule":rule,"status":status,"indices":list(indices),"note":note,
                       "standard_pattern_index":pattern_index,"source":"PI Definitions and Sequences; physical PDF pp.157-162; printed footer counters145-150","selection_authority":"NONE"})
    # x:c3 is an x-wave connecting two Standard patterns. A template excerpt may
    # omit one neighbouring pattern; in that case placement is UNKNOWN, not a fail.
    for x_index, label in enumerate(labels):
        if label != "x:c3":
            continue
        left_op = connectors[x_index-1] if x_index > 0 and len(connectors) >= x_index else None
        right_op = connectors[x_index] if x_index < len(connectors) else None
        if x_index == 0 or x_index == n-1:
            adjacent_placeholder = (x_index == 0 and n > 1 and labels[1] == "?") or (x_index == n-1 and n > 1 and labels[-2] == "?")
            if adjacent_placeholder:
                add_status = "UNRESOLVED_NEIGHBORHOOD"
                note = "A question-mark placeholder marks omitted neighboring action; x:c3 boundary cannot be finalized."
            elif evidence.get("sequence_context_complete") is True:
                add_status = "SOURCE_EXPLICIT_VIOLATION"
                note = "x:c3 cannot start or end a complete sequence."
            else:
                add_status = "UNRESOLVED_NEIGHBORHOOD"
                note = "The template excerpt omits a neighbouring Standard pattern; x:c3 boundary placement cannot be decided."
            checks.append({"rule":"PI_XC3_BETWEEN_STANDARD_PATTERNS","status":add_status,"indices":[x_index],
                           "note":note,"source":"PI Definitions and Sequences; physical PDF pp.157-159; printed footer counters145-147","selection_authority":"NONE"})
        elif labels == [":3", "x:c3", ":3"] and left_op == "-" and right_op == "-":
            checks.append({"rule":"PI_XC3_BETWEEN_STANDARD_PATTERNS","status":"PASS","indices":[x_index],
                           "note":"Source-listed compacted :3-x:c3-:3 special case; the footnote explicitly permits x:c3 in this position.",
                           "source":"PI Definitions and Sequences; physical PDF pp.158-159; printed footer counters146-147; footnote and sequence 8","selection_authority":"NONE"})
        elif left_op == "++" and right_op == "++":
            checks.append({"rule":"PI_XC3_BETWEEN_STANDARD_PATTERNS","status":"PASS","indices":[x_index],
                           "note":"x:c3 is bracketed by the source-defined ++ Standard-pattern boundaries.",
                           "source":"PI Definitions and Sequences; physical PDF pp.157-159; printed footer counters145-147","selection_authority":"NONE"})
        elif left_op is None or right_op is None:
            checks.append({"rule":"PI_XC3_BETWEEN_STANDARD_PATTERNS","status":"UNRESOLVED_CONNECTOR_ARITY","indices":[x_index],
                           "note":"Connectors are missing; cannot verify that x:c3 lies between Standard patterns.",
                           "source":"PI Definitions and Sequences; physical PDF pp.157-159; printed footer counters145-147","selection_authority":"NONE"})
        else:
            checks.append({"rule":"PI_XC3_BETWEEN_STANDARD_PATTERNS","status":"SOURCE_EXPLICIT_VIOLATION","indices":[x_index],
                           "note":"x:c3 must connect Standard patterns and therefore requires ++ on both sides.",
                           "source":"PI Definitions and Sequences; physical PDF pp.157-159; printed footer counters145-147","selection_authority":"NONE"})
    for pattern_index,(lo,hi) in enumerate(spans):
        part=labels[lo:hi]; m=len(part)
        for local,l in enumerate(part):
            global_i=lo+local
            if l == ":c3" and local in {0,m-1}:
                if (local == 0 and m > 1 and part[1] == "?") or (local == m-1 and m > 1 and part[-2] == "?") or evidence.get("sequence_context_complete") is not True:
                    add("PI_C3_NOT_AT_STANDARD_PATTERN_BOUNDARY","UNRESOLVED_NEIGHBORHOOD",[global_i],"c3 cannot start or end a sequence, but complete neighboring context is not established.",pattern_index)
                else:
                    add("PI_C3_NOT_AT_STANDARD_PATTERN_BOUNDARY","SOURCE_EXPLICIT_VIOLATION",[global_i],"A c3 cannot start or end a complete Standard pattern.",pattern_index)
            if l == ":F3":
                allowed = local==0 or (local>0 and part[local-1] in {"x:c3", "?"}) or (0<local<m-1 and part[local-1]==":5" and part[local+1]==":5")
                if not allowed: add("PI_F3_POSITION","SOURCE_EXPLICIT_VIOLATION",[global_i],"F3 starts a series, follows x:c3, or lies between two :5 labels.",pattern_index)
            if l == ":sL3":
                if local==0 or local==m-1 or local+1>=m or part[local+1] != ":L3":
                    add("PI_SL3_PENULTIMATE_AND_L3_PARTNER","SOURCE_EXPLICIT_VIOLATION",[global_i],"sL3 must be penultimate and immediately precede L3.",pattern_index)
                five_leg = evidence.get("five_consecutive_corrective_base3")
                if five_leg is False:
                    add("PI_SL3_REQUIRES_FIVE_LEG_PATTERN","SOURCE_EXPLICIT_VIOLATION",[global_i],"Source five-leg corrective context is contradicted.",pattern_index)
                elif five_leg is not True:
                    add("PI_SL3_REQUIRES_FIVE_LEG_PATTERN","UNRESOLVED_NEIGHBORHOOD",[global_i],"Requires a five-consecutive-corrective-:3 context; explicit source adjudication not supplied.",pattern_index)
            if l == ":L3":
                if local == m-2 and part[-1] == "?":
                    add("PI_L3_TERMINAL","UNRESOLVED_NEIGHBORHOOD",[global_i],"L3 is the last confirmed label before a source '?' placeholder; later termination context is not supplied.",pattern_index)
                elif local != m-1:
                    add("PI_L3_TERMINAL","SOURCE_EXPLICIT_VIOLATION",[global_i],"L3 must be the last of five consecutive :3 labels in its Standard pattern.",pattern_index)
                five = part[max(0,local-4):local+1]
                if local<4 or any(not (x.endswith("3") and x!="x:c3") for x in five):
                    add("PI_L3_FIVE_CORRECTIVE_LABELS","UNRESOLVED_NEIGHBORHOOD",range(max(lo,global_i-4),global_i+1),"Five adjacent corrective :3 labels have not been demonstrated.",pattern_index)
                if evidence.get("is_smallest_wave") is True:
                    price_ok = evidence.get("l3_price_length_retraced")
                    if price_ok is None:
                        retrace_coverage = _read_evidence_index(evidence.get("l3_retracement_price_coverage_by_index"), global_i)
                        l3_length = _finite_positive_length(evidence.get("wave_price_lengths"), global_i)
                        if retrace_coverage is not None and l3_length is not None:
                            try: price_ok = float(retrace_coverage) >= l3_length
                            except (TypeError, ValueError, OverflowError): price_ok = None
                    time_ok = evidence.get("l3_plus_one_time_unit_retraced_same_or_less_time")
                    if time_ok is None:
                        base_duration = _read_evidence_index(evidence.get("l3_formation_duration_by_index"), global_i)
                        retracement_duration = _read_evidence_index(evidence.get("l3_full_retracement_duration_by_index"), global_i)
                        standard_unit = _read_evidence_index(evidence.get("standard_time_unit_by_index"), global_i)
                        if standard_unit is None: standard_unit = evidence.get("standard_time_unit")
                        if base_duration is not None and retracement_duration is not None and standard_unit is not None:
                            try:
                                base_duration=float(base_duration); retracement_duration=float(retracement_duration); standard_unit=float(standard_unit)
                                time_ok = retracement_duration <= base_duration + standard_unit
                            except (TypeError, ValueError, OverflowError):
                                time_ok = None
                    if price_ok is False or time_ok is False:
                        add("PI_L3_SMALLEST_WAVE_CONFIRMATION","SOURCE_EXPLICIT_VIOLATION",[global_i],"Smallest L3 retracement confirmation fails: its complete price distance plus the source time allowance was not retraced in the permitted time.",pattern_index)
                    elif price_ok is not True or time_ok is not True:
                        add("PI_L3_SMALLEST_WAVE_CONFIRMATION","UNRESOLVED_CONFIRMATION",[global_i],"Smallest L3 requires full price-distance retracement within its formation duration plus one standard time unit; provide retracement coverage and durations or explicit source-audited booleans.",pattern_index)
                    else:
                        add("PI_L3_SMALLEST_WAVE_CONFIRMATION","PASS",[global_i],"Smallest L3 price distance was fully retraced within its formation duration plus one standard time unit.",pattern_index)
            if l == ":L5":
                if local==0 or part[local-1] not in {":F3",":c3"}:
                    add("PI_L5_PREDECESSOR","SOURCE_EXPLICIT_VIOLATION",[global_i],"The label immediately before L5 must be F3 or c3.",pattern_index)
                l5_confirmation = evidence.get("l5_trendline_broken_same_or_less_time_plus_one")
                if l5_confirmation is None:
                    formation = _read_evidence_index(evidence.get("l5_formation_duration_by_index"), global_i)
                    break_duration = _read_evidence_index(evidence.get("l5_m0_m2_trendline_break_duration_by_index"), global_i)
                    unit = _read_evidence_index(evidence.get("standard_time_unit_by_index"), global_i)
                    if unit is None: unit=evidence.get("standard_time_unit")
                    if formation is not None and break_duration is not None and unit is not None:
                        try: l5_confirmation=float(break_duration) <= float(formation)+float(unit)
                        except (TypeError, ValueError, OverflowError): l5_confirmation=None
                if l5_confirmation is False:
                    add("PI_L5_MINIMUM_CONFIRMATION","SOURCE_EXPLICIT_VIOLATION",[global_i],"Minimum trendline confirmation failed.",pattern_index)
                elif l5_confirmation is not True:
                    add("PI_L5_MINIMUM_CONFIRMATION","UNRESOLVED_CONFIRMATION",[global_i],"Requires the trendline across end of m0 and m(-2) to be broken within L5 formation duration plus one standard time unit; explicit durations or source-audited boolean required.",pattern_index)
                else:
                    add("PI_L5_MINIMUM_CONFIRMATION","PASS",[global_i],"Required m0/m(-2) trendline break occurred within L5 formation duration plus one standard time unit.",pattern_index)
            if l == ":s5":
                allowed = local>=2 and part[local-2:local] in ([":5",":F3"],[":F3",":c3"])
                if not allowed: add("PI_S5_TWO_PREVIOUS_LABELS","SOURCE_EXPLICIT_VIOLATION",[max(lo,global_i-2),global_i],"Two preceding labels must be :5/:F3 or :F3/:c3.",pattern_index)
            if l == ":5" and (local==0 or (local==1 and part[0]=="?")):
                retrace=evidence.get("first_5_retracement_fraction"); exceeded=evidence.get("market_exceeded_first_5_end")
                if retrace is None or exceeded is None:
                    add("PI_FIRST_5_CONFIRMATION","UNRESOLVED_CONFIRMATION",[global_i],"First :5 must not be retraced more than 61.8%, and price must exceed its end.",pattern_index)
                elif float(retrace)>.618 or exceeded is not True:
                    add("PI_FIRST_5_CONFIRMATION","SOURCE_EXPLICIT_VIOLATION",[global_i],"First :5 confirmation condition fails.",pattern_index)
                else:
                    add("PI_FIRST_5_CONFIRMATION","PASS",[global_i],"First :5 is retraced no more than 61.8% and its end was subsequently exceeded.",pattern_index)
    _run_pi_relative_size_tests(labels, spans, evidence, checks)
    _run_pi_template_relative_size_tests(labels, connectors, evidence, checks)
    violations=[x for x in checks if x["status"]=="SOURCE_EXPLICIT_VIOLATION"]
    unresolved=[x for x in checks if x["status"].startswith("UNRESOLVED")]
    return {"labels":labels,"standard_pattern_spans":[list(x) for x in spans],"checks":checks,
            "violation_count":len(violations),"unresolved_count":len(unresolved),
            "relative_size_checks":sum(1 for x in checks if x.get("relative_size_check") is True),
            "status":"SOURCE_EXPLICIT_VIOLATION" if violations else "UNRESOLVED" if unresolved else "NO_SOURCE_EXPLICIT_VIOLATION_FOUND",
            "candidate_labels_preserved":True,"authority":AUTHORITY,"structural_mutation_allowed":False}


# Observation/grouping rules: require explicit boundary-break evidence; never guess
# where an M0/M2 group begins or terminates.
def _observation_time_value(value: Any) -> float | None:
    if value is None: return None
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        from datetime import datetime
        text = str(value).replace("Z", "+00:00")
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def audit_observation_group(group: Mapping[str, Any], role: str) -> dict[str, Any]:
    members=group.get("members") if isinstance(group.get("members"),list) else None
    count=len(members) if members is not None else None
    reasons=[]; warnings=[]; status="PASS"; member_audits=[]
    if count is None:
        status="UNKNOWN"; reasons.append("group_members_missing")
    elif role.upper() in {"M0","M2"} and (count < 1 or count % 2 == 0):
        status="FAIL"; reasons.append("M0_M2_GROUP_MUST_CONTAIN_ONE_OR_ODD_NUMBER_OF_MONOWAVES")
    elif role.upper() in {"M0","M2"} and count > 5:
        warnings.append("MORE_THAN_FIVE_MONOWAVES_IS_UNUSUAL_BUT_SOURCE_ALLOWS_EXCEPTIONS")
    if role.upper()=="M1":
        compact=group.get("compacted_pattern")
        if count == 0:
            status="UNKNOWN"; reasons.append("M1_MEMBER_EVIDENCE_EMPTY")
        elif count is not None and count != 1 and compact is not True:
            status="FAIL"; reasons.append("M1_MUST_BE_ONE_MONOWAVE_OR_COMPACTED_PATTERN")
        if compact is True and group.get("compacted_pattern_structure_valid") is False:
            status="FAIL"; reasons.append("COMPACTED_M1_PATTERN_STRUCTURE_EXPLICITLY_INVALID")
        elif compact is True and group.get("compacted_pattern_structure_valid") is None:
            if status != "FAIL": status="UNKNOWN"
            warnings.append("COMPACTED_M1_PATTERN_INTERNAL_STRUCTURE_NOT_READJUDICATED; SOURCE REQUIRES A COMPACTED ELLIOTT PATTERN")
            reasons.append("COMPACTED_M1_INTERNAL_PATTERN_VALIDITY_UNRESOLVED")
    elif role.upper() in {"M0","M2"}:
        confirmation_key="left_boundary_backtracked_from_later_high_low_break" if role.upper()=="M0" else "right_boundary_confirmed_by_break_of_m1_high_low"
        confirmation=group.get(confirmation_key)
        if confirmation is not True:
            if confirmation is False: status="FAIL"; reasons.append(confirmation_key+"_FALSE")
            elif status!="FAIL": status="UNKNOWN"; reasons.append(confirmation_key+"_MISSING")
        # Preserve the actual source event link when available; a bare boolean is
        # sufficient for a coarse audit but not enough to certify a pivot location.
        event = group.get("boundary_break_event")
        if confirmation is True and not isinstance(event, Mapping):
            if status != "FAIL": status="UNKNOWN"
            warnings.append("BOUNDARY_BREAK_BOOLEAN_SUPPLIED_WITHOUT_EVENT_PRICE_TIME_AND_REFERENCE_WAVE_ID")
            reasons.append("BOUNDARY_BREAK_EVENT_EVIDENCE_REQUIRED_FOR_SOURCE_PIVOT_VERIFICATION")
        elif isinstance(event, Mapping):
            required=(event.get("timestamp"),event.get("reference_wave_id"),event.get("broken_extreme"),
                      event.get("reference_extreme_price"),event.get("break_price"))
            if any(x is None for x in required) or event.get("broken_extreme") not in {"HIGH","LOW"}:
                if status != "FAIL": status="UNKNOWN"
                reasons.append("BOUNDARY_BREAK_EVENT_INCOMPLETE_NEEDS_TIMESTAMP_REFERENCE_WAVE_HIGH_LOW_AND_BOTH_PRICES")
            else:
                try:
                    ref_price=float(event.get("reference_extreme_price")); break_price=float(event.get("break_price"))
                except (TypeError,ValueError,OverflowError):
                    ref_price=break_price=None
                if ref_price is None or break_price is None:
                    if status != "FAIL": status="UNKNOWN"
                    reasons.append("BOUNDARY_BREAK_EVENT_PRICE_VALUES_UNPARSEABLE")
                elif event.get("broken_extreme")=="HIGH" and not break_price>ref_price:
                    status="FAIL"; reasons.append("HIGH_BREAK_EVENT_PRICE_MUST_EXCEED_REFERENCE_HIGH")
                elif event.get("broken_extreme")=="LOW" and not break_price<ref_price:
                    status="FAIL"; reasons.append("LOW_BREAK_EVENT_PRICE_MUST_BE_BELOW_REFERENCE_LOW")
                expected_reference=group.get("m1_wave_id") if role.upper()=="M2" else group.get("later_reference_wave_id")
                if expected_reference is None:
                    if status != "FAIL": status="UNKNOWN"
                    reasons.append("BOUNDARY_BREAK_EXPECTED_REFERENCE_WAVE_ID_MISSING")
                elif str(event.get("reference_wave_id"))!=str(expected_reference):
                    status="FAIL"; reasons.append("BOUNDARY_BREAK_EVENT_REFERENCES_WRONG_WAVE")
                reference_key=("m1_" if role.upper()=="M2" else "later_reference_")+event.get("broken_extreme", "").lower()+"_price"
                reference_extreme=group.get(reference_key)
                if reference_extreme is None:
                    if status != "FAIL": status="UNKNOWN"
                    reasons.append(("M1" if role.upper()=="M2" else "LATER_REFERENCE_WAVE")+"_EXTREME_PRICE_MISSING_FOR_BREAK_EVENT")
                else:
                    try: reference_extreme=float(reference_extreme)
                    except (TypeError,ValueError,OverflowError): reference_extreme=None
                    if reference_extreme is None:
                        if status != "FAIL": status="UNKNOWN"
                        reasons.append("BOUNDARY_BREAK_REFERENCE_EXTREME_UNPARSEABLE")
                    elif abs(ref_price-reference_extreme)>max(.05,abs(reference_extreme)*1e-5):
                        status="FAIL"; reasons.append("BOUNDARY_BREAK_EVENT_REFERENCE_PRICE_DOES_NOT_MATCH_NAMED_WAVE_EXTREME")
                reference_end=group.get("m1_end_time") if role.upper()=="M2" else group.get("group_end_time")
                if reference_end is None:
                    if status!="FAIL": status="UNKNOWN"
                    reasons.append("BOUNDARY_BREAK_REFERENCE_END_TIME_MISSING")
                else:
                    event_time=_observation_time_value(event.get("timestamp")); reference_time=_observation_time_value(reference_end)
                    if event_time is None or reference_time is None:
                        if status!="FAIL": status="UNKNOWN"
                        reasons.append("BOUNDARY_BREAK_EVENT_OR_REFERENCE_TIME_UNPARSEABLE")
                    elif event_time<=reference_time:
                        status="FAIL"; reasons.append("BOUNDARY_BREAK_MUST_OCCUR_AFTER_REFERENCE_WAVE_END")
    directions=[]
    if members:
        for idx, member in enumerate(members):
            if not isinstance(member,Mapping):
                if status!="FAIL": status="UNKNOWN"
                reasons.append(f"member_{idx}_not_mapping")
                member_audits.append({"index":idx,"status":"UNKNOWN"})
                continue
            st = member.get("start_time", member.get("start_timestamp"))
            et = member.get("end_time", member.get("end_timestamp"))
            sp = member.get("start_price")
            ep = member.get("end_price")
            if sp is None and isinstance(member.get("start"), Mapping): sp=member["start"].get("price")
            if ep is None and isinstance(member.get("end"), Mapping): ep=member["end"].get("price")
            ts0,ts1 = _observation_time_value(st),_observation_time_value(et)
            try: spf,epf=float(sp),float(ep)
            except (TypeError,ValueError,OverflowError): spf=epf=None
            local_status="PASS"; local_reasons=[]
            if ts0 is None or ts1 is None:
                local_status="UNKNOWN"; local_reasons.append("time_bounds_missing_or_unparseable")
            elif ts1 <= ts0:
                local_status="FAIL"; local_reasons.append("end_time_must_be_strictly_after_start_time")
            if spf is None or epf is None:
                local_status="UNKNOWN" if local_status!="FAIL" else local_status; local_reasons.append("price_endpoints_missing_or_unparseable")
                direction=None
            elif abs(epf-spf) <= max(1e-12,abs(spf)*1e-12):
                local_status="FAIL"; local_reasons.append("zero_price_range_not_a_monowave")
                direction=None
            else:
                direction="UP" if epf>spf else "DOWN"
            supplied_direction=str(member.get("direction") or "").upper()
            if supplied_direction in {"UP","DOWN"} and direction and supplied_direction != direction:
                local_status="FAIL"; local_reasons.append("supplied_direction_disagrees_with_price_endpoints")
            directions.append(direction)
            if idx and isinstance(members[idx-1],Mapping):
                prev=members[idx-1]
                prev_st=prev.get("start_time",prev.get("start_timestamp"));prev_et=prev.get("end_time",prev.get("end_timestamp"))
                prev_ep=prev.get("end_price")
                if prev_ep is None and isinstance(prev.get("end"),Mapping):prev_ep=prev["end"].get("price")
                prev_t1=_observation_time_value(prev_et)
                if prev_t1 is not None and ts0 is not None and prev_t1 != ts0:
                    local_status="FAIL";local_reasons.append("member_time_gap_or_overlap")
                try: prev_epf=float(prev_ep)
                except (TypeError,ValueError,OverflowError):prev_epf=None
                if prev_epf is not None and spf is not None and abs(prev_epf-spf)>max(.05,abs(prev_epf)*1e-5):
                    local_status="FAIL";local_reasons.append("member_price_pivot_discontinuity")
                prev_dir=directions[idx-1] if len(directions)>idx-1 else None
                if prev_dir and direction and prev_dir==direction:
                    local_status="FAIL";local_reasons.append("consecutive_monowaves_must_alternate_direction")
            if local_status=="FAIL":
                status="FAIL"
            elif local_status=="UNKNOWN" and status!="FAIL":
                status="UNKNOWN"
            member_audits.append({"index":idx,"status":local_status,"direction":direction,"start_time":st,"end_time":et,
                                  "start_price":spf,"end_price":epf,"reasons":local_reasons})
            reasons.extend([f"member_{idx}:{x}" for x in local_reasons])
    return {"role":role.upper(),"member_count":count,"status":status,"reasons":reasons,"warnings":warnings,
            "member_audits":member_audits,"group_directions":directions,
            "grouping_basis":"EXPLICIT_SOURCE_OBSERVATION_INPUT_ONLY",
            "source":"PDF86-93/footer74-81","source_printed_section":"Chapter 3 Rules of Observation, chapter-relative pp. 3-25..3-32 (physical PDF pp.86..93; footer counters 74..81)",
            "candidate_only":True,"structural_mutation_allowed":False,
            "automatic_ohlc_backtracking":"NOT_IMPLEMENTED; this audit validates supplied completed monowave/group boundaries only",
            "event_evidence_policy":"BOOLEAN_ONLY_BREAK_CONFIRMATION_IS_UNKNOWN; event must link to the source reference wave and pass high/low price-direction checks"}


def audit_observation_context(waves: Sequence[Mapping[str, Any]], groups: Mapping[str, Any] | None = None) -> dict[str, Any]:
    groups=groups or {}; checks=[]
    for role in ("M0","M1","M2"):
        value=groups.get(role) or groups.get(role.lower())
        if isinstance(value,Mapping): checks.append(audit_observation_group(value,role))
        else: checks.append({"role":role,"status":"UNKNOWN","member_count":None,
            "reasons":["explicit_group_definition_not_supplied"],"grouping_basis":"NO_SYNTHETIC_GROUP_INFERENCE",
            "source":"PDF86-93/footer74-81","candidate_only":True,"structural_mutation_allowed":False})
    monotonic=[]
    for i,w in enumerate(waves or []):
        if not isinstance(w,Mapping): continue
        d=str(w.get("direction") or "").upper()
        if d not in {"UP","DOWN"}: monotonic.append({"index":i,"status":"UNKNOWN","reason":"direction_missing"})
    return {"status":"PASS" if all(x["status"]=="PASS" for x in checks) and not monotonic else "SOURCE_OBSERVATION_PARTIAL_OR_UNRESOLVED",
            "group_checks":checks,"wave_checks":monotonic,
            "source_rules":{"m1_must_be_one_or_compacted":True,"m0_m2_one_or_odd_group":True,
             "m2_termination_requires_break_of_m1_extreme":True,"m0_boundary_is_backtracked_from_later_break":True,
             "group_sizes_usually_le_5_but_exceptions_allowed":True},
            "authority":AUTHORITY,"no_inferred_group_boundaries":True,"structural_mutation_allowed":False,
            "procedure_scope":"M0_M1_M2_GROUP_FORM_AND_BOUNDARY_EVIDENCE_AUDITED; AUTOMATIC_FULL_OHLC_BACKTRACKING_AND_M3_PLUS_GROUP_DISCOVERY_NOT_IMPLEMENTED",
            "source_derived_rules_not_automatically_inferred":["M0_BACKTRACK_BOUNDARY_FROM_LATER_HIGH_LOW_BREAK","M2_FORWARD_BOUNDARY_AFTER_BREAK_OF_M1_HIGH_LOW"],
            "source_scan_pages":[86,87,88,89,90,91,92,93]}


def source_inventory() -> dict[str, Any]:
    held = sum(1 for s in SPECS if s.hold)
    return {"engine":ENGINE_VERSION,"source_sha256":SOURCE_SHA256,"predicate_count":len(SPECS),
            "predicate_ids":[s.id for s in SPECS],"rules_conditions":sorted({f"R{s.rule}{s.condition}" for s in SPECS}),
            "unresolved_source_holds":{h:sum(1 for s in SPECS if s.hold==h) for h in sorted({s.hold for s in SPECS if s.hold})},
            "executable_predicate_count":len(SPECS)-held,"held_predicate_count":held,
            "agreement_gated_predicate_count":sum(1 for s in SPECS if s.hold and "CONDITION_HEADER_DENOMINATOR" in s.hold),
            "scope_conflict_hold_policy":"REMAINS_UNKNOWN_ON_DIVERGENCE_OR_MISSING_INVALID_EVIDENCE; SAME_C_D_READING_ALLOWS_NONCERTIFYING_TRI_STATE",
            "source_locations":RULE_SOURCE,"source_exclusion_predicates":sum(1 for s in SPECS if s.exclude_labels or s.exclude_scenarios),
            "source_exclusion_branch_links":sum(len(s.exclude_predicates) for s in SPECS),
            "preference_annotation_predicates":sum(1 for s in SPECS if s.annotation),
            "authority":AUTHORITY,"implementation_parity_complete":False}


def evaluate_r6_r7_scope_conflict_matrix(context: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate every R6/R7 C/D branch under both denominator interpretations.

    The matrix remains diagnostic-only and never emits active labels. A separate
    evaluate_predicates call may execute a C/D paragraph non-certifying only when
    both valid readings agree on that exact condition; this matrix does not select
    precedence or certify structure.
    """
    reports = {}
    for rule in (6, 7):
        for condition in ("c", "d"):
            key = f"R{rule}{condition.upper()}"
            reports[key] = _scope_conflict_diagnostic(rule, condition, context)
    predicates = []
    for report in reports.values():
        if not report:
            continue
        for interpretation in ("global_rule_identifier_interpretation",
                               "local_preconstructive_heading_interpretation"):
            branch = report[interpretation]["branch_evidence"]
            predicates.extend(branch.get("predicates", []))
    return {
        "status": "DUAL_DENOMINATOR_DIAGNOSTIC_MATRIX",
        "reports": reports,
        "source_condition_hypotheses": [
            {"key":key, **hypothesis}
            for key, report in reports.items() if report
            for hypothesis in report.get("source_condition_hypotheses", [])
        ],
        "diagnostic_predicate_count": len(predicates),
        "diagnostic_status_counts": {
            status: sum(1 for p in predicates if p["diagnostic_status"] == status)
            for status in ("TRUE", "FALSE", "UNKNOWN")
        },
        "active_candidate_labels": [],
        "source_holds_cleared": False,
        "canonical_precedence_selected": False,
        "selection_authority": "NONE",
        "structural_mutation_allowed": False,
        "certifying": False,
    }
