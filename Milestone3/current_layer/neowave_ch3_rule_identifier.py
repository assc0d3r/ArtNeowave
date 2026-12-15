"""Executable Chapter 3 Rule/Condition identifier resolver (non-certifying).

Source: Mastering Elliott Wave, Chapter 3, Rule Identification tables,
physical PDF scans 96-110 (printed footer 84-98). This layer classifies the
numeric Rule/Condition identifiers only. It does NOT execute the later
Pre-Constructive paragraphs or select/mutate a canonical wave label.

All boundaries below are source-derived. Overlapping printed boundary wording
is resolved only where an adjacent interval explicitly says "less than" versus
"at least"/"inclusive"; the boundary owner is documented in BOUNDARY_POLICY.
"""
from __future__ import annotations
from math import isfinite
from typing import Any

SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-RULE-IDENTIFIER-1.1-R1-1618-SOURCE-CONFLICT-HELD"
AUTHORITY = "IDENTIFIER_EVIDENCE_ONLY_NONCERTIFYING"
SOURCE = {
    "rule_definitions": {"physical_pdf_pages": [96, 108], "printed_footer_counters": [84, 96]},
    "condition_definitions": {"physical_pdf_pages": [96, 110], "printed_footer_counters": [84, 98]},
    "rule4_categories": {"physical_pdf_pages": [104, 105], "printed_footer_counters": [92, 93]},
}
BOUNDARY_POLICY = {
    "rule1_condition_c_d": "SOURCE CONFLICT: Condition c says 100%-161.8% inclusive; Condition d says more than 161.8% (inclusive). Exact 1.618 is held with parallel c/d hypotheses.",
    "rule2_condition_d_e": "1.618 belongs to d because d is inclusive and e is strictly greater.",
    "rule3_condition_d_e": "1.618 belongs to e because e is inclusive and d is strictly less.",
    "rule4_condition_d_e": "2.618 belongs to d because d is inclusive and e is strictly greater.",
    "rule5_condition_c_d": "2.618 belongs to c because c is inclusive and d is strictly greater.",
    "rule6_condition_c_d": "2.618 belongs to c because c is inclusive and d is strictly greater.",
    "rule7_condition_c_d": "2.618 belongs to c because c is inclusive and d is strictly greater.",
    "rule4_category_i_ii": "1.618 belongs to ii; category i is strictly less than 1.618.",
    "rule4_category_ii_iii": "2.618 belongs to ii; category iii is strictly greater than 2.618.",
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if isfinite(result) and result >= 0 else None


def _rule(m2_over_m1: float) -> int:
    if m2_over_m1 < .382: return 1
    if m2_over_m1 < .618: return 2
    if m2_over_m1 == .618: return 3
    if m2_over_m1 < 1.0: return 4
    if m2_over_m1 < 1.618: return 5
    if m2_over_m1 <= 2.618: return 6
    return 7


def _condition(rule: int, m0_over_m1: float) -> str:
    if rule == 1:
        if abs(m0_over_m1 - 1.618) <= 1e-12:
            raise ValueError("SOURCE_BOUNDARY_CONFLICT_R1_C_D_AT_EXACT_1_618")
        return "a" if m0_over_m1 < .618 else "b" if m0_over_m1 < 1.0 else "c" if m0_over_m1 < 1.618 else "d"
    if rule == 2:
        return "a" if m0_over_m1 < .382 else "b" if m0_over_m1 < .618 else "c" if m0_over_m1 < 1.0 else "d" if m0_over_m1 <= 1.618 else "e"
    if rule == 3:
        return "a" if m0_over_m1 < .382 else "b" if m0_over_m1 < .618 else "c" if m0_over_m1 < 1.0 else "d" if m0_over_m1 < 1.618 else "e" if m0_over_m1 <= 2.618 else "f"
    if rule == 4:
        return "a" if m0_over_m1 < .382 else "b" if m0_over_m1 < 1.0 else "c" if m0_over_m1 < 1.618 else "d" if m0_over_m1 <= 2.618 else "e"
    if rule == 5:
        return "a" if m0_over_m1 < 1.0 else "b" if m0_over_m1 < 1.618 else "c" if m0_over_m1 <= 2.618 else "d"
    if rule == 6:
        return "a" if m0_over_m1 < 1.0 else "b" if m0_over_m1 < 1.618 else "c" if m0_over_m1 <= 2.618 else "d"
    return "a" if m0_over_m1 < 1.0 else "b" if m0_over_m1 < 1.618 else "c" if m0_over_m1 <= 2.618 else "d"


def _rule4_category(m3_over_m2: float | None) -> tuple[str | None, str]:
    if m3_over_m2 is None:
        return None, "UNKNOWN_MISSING_M3_OVER_M2"
    if m3_over_m2 < 1.0:
        return None, "OUTSIDE_DEFINED_RULE4_CATEGORY_RANGES"
    if m3_over_m2 < 1.618:
        return "i", "CLASSIFIED"
    if m3_over_m2 <= 2.618:
        return "ii", "CLASSIFIED"
    return "iii", "CLASSIFIED"


def identify_rule(m2_over_m1: Any, m0_over_m1: Any, m3_over_m2: Any = None) -> dict[str, Any]:
    """Resolve Rule 1-7 and its Condition; Rule 4 also resolves Category i-iii.

    Inputs are non-negative dimensionless ratios. A missing/invalid ratio is
    UNKNOWN, never coerced to zero. A Rule may be known while its Condition is
    unknown. No Pre-Constructive label is emitted.
    """
    m2 = _number(m2_over_m1)
    m0 = _number(m0_over_m1)
    m3 = _number(m3_over_m2)
    if m2 is None:
        return {"status":"UNKNOWN_M2_OVER_M1", "rule":None, "condition":None,
                "category":None, "missing_dependencies":["m2_over_m1"],
                "source":SOURCE, "authority":AUTHORITY, "structural_mutation_allowed":False}
    rule = _rule(m2)
    if m0 is None:
        condition = None
        missing = ["m0_over_m1"]
        status = "RULE_IDENTIFIED_CONDITION_UNKNOWN"
    else:
        try:
            condition = _condition(rule, m0)
            boundary_conflict = None
        except ValueError as exc:
            if str(exc) != "SOURCE_BOUNDARY_CONFLICT_R1_C_D_AT_EXACT_1_618":
                raise
            condition = None
            boundary_conflict = {
                "status":"OPEN_SOURCE_BOUNDARY_CONFLICT",
                "rule":1,"ratio":"m0_over_m1","value":1.618,
                "condition_candidates":["c","d"],
                "source_wording":{
                    "c":"100%-161.8% inclusive",
                    "d":"more than 161.8% (inclusive)"
                },
                "resolution":"NONE; preserve both condition branches and withhold condition identifier"
            }
        missing = []
        status = "SOURCE_BOUNDARY_CONFLICT_R1_C_D" if boundary_conflict else "RULE_AND_CONDITION_IDENTIFIED"
    category = None
    category_status = "NOT_APPLICABLE"
    if rule == 4:
        category, category_status = _rule4_category(m3)
        if category_status == "UNKNOWN_MISSING_M3_OVER_M2":
            missing.append("m3_over_m2")
    return {
        "status": status, "rule": rule, "condition": condition,
        "condition_candidates": (boundary_conflict["condition_candidates"] if m0 is not None and rule == 1 and abs(m0-1.618)<=1e-12 and 'boundary_conflict' in locals() and boundary_conflict else ([condition] if condition else [])),
        "source_boundary_conflict": (boundary_conflict if 'boundary_conflict' in locals() else None),
        "rule_condition": f"R{rule}{condition}" if condition else None,
        "category": category, "category_status": category_status,
        "measured_ratios": {"m2_over_m1":m2, "m0_over_m1":m0, "m3_over_m2":m3},
        "missing_dependencies": missing,
        "source": SOURCE, "source_pdf_sha256": SOURCE_SHA256,
        "boundary_policy": BOUNDARY_POLICY,
        "authority": AUTHORITY, "structural_mutation_allowed":False,
        "preconstructive_execution": "NOT_PERFORMED_BY_IDENTIFIER_RESOLVER",
        "canonical_label": None, "certification": "NONE",
    }
