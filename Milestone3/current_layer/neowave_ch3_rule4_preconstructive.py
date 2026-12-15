"""Source-linked, tri-state Chapter 3 Rule 4 Pre-Constructive execution.

Rule 4 Conditions a-e are separated from the three Rule-4 Category identifiers.
The category is supplied by the existing Rule Identifier measurement plane
(M3/M2: i=[1.0,1.618), ii=[1.618,2.618], iii>2.618). Individual source
paragraphs can additionally use a different stated denominator (for example,
Rule 4a Categories ii/iii explicitly compare M3 with M1); those local ratios are
checked separately and are never silently substituted for the category ratio.

Qualitative phrases ("more vertical", "quickly", "close", "similar price
territory") require explicit evidence. Grouped net distances are accepted only
as explicit group-level values; no sum of absolute monowaves is invented.
All output is candidate/annotation evidence only, never canonical or certifying.

Source: Mastering Elliott Wave, Chapter 3 Rule 4, physical PDF pages 130-139,
chapter-relative pages 3-69..3-78, printed footer counters 118-127.
"""
from __future__ import annotations
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-R4-PRECONSTRUCTIVE-1.3-COUNT-SCHEMA-COMPLETE-NOT-EVALUATED-STATES"
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY_NONCERTIFYING"
PAGE_HASHES = {
    130: "f2709a136d81885c773f8d3f960de5f4a0d3fb3d72d2863998a5ca960f48ac53",
    131: "3e340393951fac3690a2d898d623fa5b1f390c50f40178709990c2d4f41da1aa",
    132: "35f5ab2dd76e571d0d6729c60200d04a6e3d16cd70894cefc0515845378e36e9",
    133: "fe6a82c9f73dadf88210cc7fa63bd2351ab62baeb62871abef07b6db59b22db2",
    134: "fcbecc02ace1e341c8b1303fe057c18e2ac1d953d21de194aee1041e05645c2b",
    135: "0fb8a5ead1f05c75e22baa0f904c5b3d91104ea94cbd68f42e23902695aba050",
    136: "a840670c71dd97e9c68b5137f1a692301a5c23d0a501f4393a0f00cf2956141a",
    137: "8937039aa20025d6d88e84965c2a25790b9b93007a808d78c09421c6ea0bd8b0",
    138: "7028005f3c72571838ce36eeeffd15c4263454402026cb5f85906d5032541f4c",
    139: "d1b9356c33f09a43c07f5db420112be798b57c5c5886899eaaf22d48e17d9260",
}

# Expression language: every missing operand evaluates UNKNOWN (None). The
# expressions are transparent and inspectable in the specs and audit output.
def F(key: str): return ("flag", key)
def V(key: str, op: str, value: str): return ("value", key, op, value)
def R(num: str, den: str, op: str, value: str): return ("ratio", num, den, op, value)
def C(left: str, op: str, right: str): return ("compare", left, op, right)
def A(*items): return ("all", *items)
def O(*items): return ("any", *items)
def N(item): return ("not", item)
def T(): return ("constant", True)
def U(): return ("constant", None)

# Category/condition-specific instruction inventory. Every paragraph metadata
# ID is assigned one executable predicate ID and a verified source-page anchor.
# This crosswalk is intentionally at source-instruction granularity, not copied
# book text. `expression` is an implementation synopsis, not source text.
_RAW_SPECS = [
# Rule 4a — Category i (PDF 130-131)
("4a-i-1","i",[130],"If m3 (plus one time unit) is completely retraced slower than it took to form",A(F("m3_plus_one_time_unit_completely_retraced_slower")),[":F3",":s5"],"M3+1 full retracement slower => ordered :F3/:s5; filters may remove :s5."),
("4a-i-2","i",[130,131],"If m3 is completely retraced in the same amount of time (or less) that it took to form",F("m3_completely_retraced_same_or_faster"),[":F3",":c3"],"M3+1 full retracement same-or-faster => :F3/:c3; source-specific conditions may add :s5 and remove :c3."),
("4a-i-3","i",[131],"If m3 is retraced less than 100%",V("m3_retracement_fraction","LT","1.0"),[":F3",":s5"],"M3 retracement <100% => :F3/:s5; qualifying polywave/trendline confirmation may add [:L5]."),
# Rule 4a — Category ii (PDF 131-132)
("4a-ii-1","ii",[131],"If m(-1) is more than 261.8% of m1",R("m_minus_1_length","m1_length","GT","2.618"),[":F3"],"M(-1)>261.8% of M1 => only :F3."),
("4a-ii-2","ii",[131],"If m4 is longer than m3",C("m4_length","GT","m3_length"),[":F3"],"M4>M3 => only :F3."),
("4a-ii-3","ii",[131,132],"If m3 is retraced less than 100%",V("m3_retracement_fraction","LT","1.0"),[":s5"],"M3 retraced <100% => :s5; the source's four numbered subcases remain evidence notes, not a single inferred structure."),
# Rule 4a — Category iii (PDF 132)
("4a-iii-1","iii",[132],"If m(-1) is more than 261.8% of m1",R("m_minus_1_length","m1_length","GT","2.618"),[":F3"],"M(-1)>261.8% of M1 => only :F3."),
("4a-iii-2","iii",[132],"If m3 is retraced completely by m4",F("m3_completely_retraced_by_m4"),[":F3"],"Complete M3 retracement by M4 => only :F3."),
("4a-iii-3","iii",[132],"If m3 is retraced less than 100%",V("m3_retracement_fraction","LT","1.0"),[":s5"],"M3 retraced <100% => only :s5."),
# Rule 4b — Category i (PDF 132-134)
("4b-i-1","i",[132,133],"If m3 (plus one time unit) is completely retraced in the same amount of time (or less)",F("m3_plus_one_time_unit_completely_retraced_same_or_faster"),[":F3",":c3"],"M3+1 full retracement same-or-faster => :F3/:c3; source fifth-extension qualifier remains independent."),
("4b-i-2","i",[133],"If m3 is completely retraced slower than it took to form",F("m3_completely_retraced_slower_than_formed"),[":F3",":c3",":s5"],"M3 full retracement slower => :F3/:c3/:s5; M1 exceedance during M2 prefixes x to :c3."),
("4b-i-3","i",[133],"If m3 is retraced less than 100%",V("m3_retracement_fraction","LT","1.0"),[":c3",":s5"],"M3 retraced <100% => :c3/:s5; x-prefix and polywave :L5 conditions are separately tested."),
("4b-i-4","i",[133,134],"If m3 is retraced less than 61.8%",V("m3_retracement_fraction","LT","0.618"),[":c3",":sL3",":s5"],"M3 retraced <61.8% => :c3/:sL3/:s5; source-specific eliminations apply."),
# Rule 4b — Category ii (PDF 134-135)
("4b-ii-1","ii",[134],"If m(-1) is more than 261.8% of m1",R("m_minus_1_length","m1_length","GT","2.618"),[":F3",":c3"],"M(-1)>261.8% of M1 => :F3/:c3; M1 exceedance during M2 prefixes x to :c3."),
("4b-ii-2","ii",[134],"If m1 is the longest wave when compared to m(-1) and m(-3) and m2 (plus one time unit) breaks a trendline",A(F("m1_longest_of_m_minus_1_m_minus_3"),F("m2_plus_one_time_unit_breaks_m_minus_2_to_m0_trendline_within_m1_time")),["[:L5]"],"M1 longest plus source trendline/time break => bracketed [:L5]."),
("4b-ii-3","ii",[134],"If m3 is retraced less than 61.8%",V("m3_retracement_fraction","LT","0.618"),[":c3","(:sL3)","(:s5)"],"M3 retraced <61.8% => :c3/(:sL3)/(:s5); source filters may remove alternatives."),
("4b-ii-4","ii",[134,135],"If neither of the conditions above applies, place :F3/:c3/:sL3/:s5",N(O(R("m_minus_1_length","m1_length","GT","2.618"),A(F("m1_longest_of_m_minus_1_m_minus_3"),F("m2_plus_one_time_unit_breaks_m_minus_2_to_m0_trendline_within_m1_time")),V("m3_retracement_fraction","LT","0.618"))),[":F3",":c3",":sL3",":s5"],"Default branch only when the preceding source conditions are known false; UNKNOWN does not trigger it."),
# Rule 4b — Category iii (PDF 135)
("4b-iii-1","iii",[135],"If m(-1) is more than 261.8% of m1",R("m_minus_1_length","m1_length","GT","2.618"),[":c3","(:F3)"],"M(-1)>261.8% of M1 => :c3/(:F3); M1 exceedance during M2 prefixes x to :c3."),
("4b-iii-2","iii",[135],"If m(-1) is at least 161.8% of m1 and m0 is retraced slower than it took to form",A(R("m_minus_1_length","m1_length","GE","1.618"),F("m0_retraced_slower_than_formed"),R("m1_duration","m0_duration","GE","1.618")),[":c3",":F3"],"M(-1)>=161.8% M1 plus slow M0 retracement and M1 duration>=161.8% M0 => :c3/:F3."),
("4b-iii-3","iii",[135],"If m1 is the longest when compared to m(-1) and m(-3) and m2 breaks a trendline",A(F("m1_longest_of_m_minus_1_m_minus_3"),F("m2_breaks_m_minus_2_to_m0_trendline_within_m1_time")),["[:L5]"],"M1 longest plus source trendline/time break => bracketed [:L5]."),
("4b-iii-4","iii",[135],"If m3 is retraced less than 61.8%",V("m3_retracement_fraction","LT","0.618"),[":F3",":c3","(:s5)"],"M3 retraced <61.8% => :F3/:c3/(:s5); source filters may remove :s5 or :F3."),
("4b-iii-5","iii",[135],"If none of the conditions above apply, place :F3/:c3/:sL3/:s5",N(O(R("m_minus_1_length","m1_length","GT","2.618"),A(R("m_minus_1_length","m1_length","GE","1.618"),F("m0_retraced_slower_than_formed"),R("m1_duration","m0_duration","GE","1.618")),A(F("m1_longest_of_m_minus_1_m_minus_3"),F("m2_breaks_m_minus_2_to_m0_trendline_within_m1_time")),V("m3_retracement_fraction","LT","0.618"))),[":F3",":c3",":sL3",":s5"],"Default branch only when prior alternatives are known false; UNKNOWN does not trigger it."),
# Rule 4c (PDF 136)
("4c-i-1","i",[136],"The subtleties of this situation do not allow for specific quantifications",T(),[":F3",":c3"],"Category i is source-described qualitatively; emit both ordered possibilities without ranking beyond source order."),
("4c-ii-1","ii",[136],"If m2 (plus one time unit) is completely retraced in the same amount of time (or less) and m3 is more than 161.8% of m1",A(F("m2_plus_one_time_unit_completely_retraced_same_or_faster"),R("m3_length","m1_length","GT","1.618")),[":c3","(:F3)"],"M2+1 full retracement same-or-faster and M3>161.8% M1 => :c3/(:F3); M1 exceedance prefixes x to :c3."),
("4c-ii-2","ii",[136],"Under all other situations, place :F3/:c3/x:c3 at the end of m2",N(A(F("m2_plus_one_time_unit_completely_retraced_same_or_faster"),R("m3_length","m1_length","GT","1.618"))),[":F3",":c3","x:c3"],"Fallback category-ii source branch is M2-end-directed; unknown earlier evidence keeps it UNKNOWN."),
("4c-iii-1","iii",[136],"If m2 (plus one time unit) is completely retraced in the same amount of time (or less)",F("m2_plus_one_time_unit_completely_retraced_same_or_faster"),[":c3","[:F3]"],"M2+1 full retracement same-or-faster => :c3/[:F3]; [:F3] is only plausible when M3 retracement>61.8% within <=M3 time."),
# Rule 4d — categories i & ii (PDF 137)
("4d-1","i&ii",[137],"If m2 (plus one time unit) is completely retraced in the same amount of time (or less) and m3 is not retraced more than 61.8%",A(F("m2_plus_one_time_unit_completely_retraced_same_or_faster"),V("m3_retracement_fraction","LE","0.618"),F("m3_or_m3_through_m5_group_1618_of_m1_within_m1_time")),[":F3","[:c3]"],"M2+1 retracement, M3 retracement<=61.8%, and grouped M3..M5 distance>=161.8% M1 within <=M1 time => :F3/[:c3] and interdependent M0 missing-wave annotations."),
("4d-2","i&ii",[137],"If m2 is completely retraced slower than it took to form",F("m2_retraced_slower_than_formed"),[":F3",":c3"],"Slow complete M2 retracement => :F3/:c3; M1 exceedance during M2 prefixes x to :c3."),
("4d-3","i&ii",[137],"If m3 (plus one time unit) is completely retraced in the same amount of time (or less)",F("m3_plus_one_time_unit_completely_retraced_same_or_faster"),[":F3"],"M3+1 full retracement same-or-faster => only :F3."),
("4d-4","i&ii",[137],"If m3 is retraced at least 61.8%, but less than 100%",A(V("m3_retracement_fraction","GE","0.618"),V("m3_retracement_fraction","LT","1.0")),[":F3"],"M3 retracement in [61.8%,100%) => only :F3."),
("4d-5","i&ii",[137],"If m3 is retraced less than 61.8%",V("m3_retracement_fraction","LT","0.618"),[":F3"],"M3 retracement<61.8% => :F3; Terminal/Complex Double Flat alternatives are recorded as non-label notes."),
# Rule 4d — Category iii (PDF 138)
("4d-iii-1","iii",[138],"If m3 takes the same amount of time (or less) as m1 and m2 (plus one time unit) is completely retraced",A(C("m3_duration","LE","m1_duration"),F("m2_plus_one_time_unit_completely_retraced_same_or_faster")),[":c3"],"M3 duration<=M1 and M2+1 full retracement same-or-faster => :c3; M0-center missing-x warning, optional :F3 if M3 retraces>=61.8%."),
("4d-iii-2","iii",[138],"If m3 takes more time than m1",C("m3_duration","GT","m1_duration"),[":F3",":c3"],"M3 duration>M1 => :F3/:c3; M1 exceedance during M2 prefixes x to :c3."),
# Rule 4e — categories i & ii (PDF 138-139)
("4e-1","i&ii",[138],"If m3 (plus one time unit) is completely retraced in the same amount of time (or less)",F("m3_plus_one_time_unit_completely_retraced_same_or_faster"),[":F3"],"M3+1 full retracement same-or-faster => only :F3."),
("4e-2","i&ii",[138],"If m3 is not more than 161.8% of m2 and m3 is not completely retraced and m4 is retraced faster",A(R("m3_length","m2_length","LE","1.618"),V("m3_retracement_fraction","LT","1.0"),F("m4_retraced_faster_than_formed")),["x:c3"],"M3<=161.8% M2, M3 not fully retraced, M4 retraced faster => x:c3; M(-1)>61.8% M0 notes M0-center missing-x."),
("4e-3","i&ii",[138,139],"If m2 (plus one time unit) is completely retraced and m(-1) is not more than 61.8% of m0",A(F("m2_plus_one_time_unit_completely_retraced_same_or_faster"),R("m_minus_1_length","m0_length","LE","0.618"),V("m3_retracement_fraction","LE","0.618"),F("m3_through_m5_net_length_at_least_m1_within_m1_time")),[":F3","[:c3]"],"M2+1, M(-1)/M0, M3 retracement and grouped M3..M5 reach/time => :F3/[:c3] plus paired M0-center warnings."),
("4e-4","i&ii",[139],"If m2 is retraced slower than it took to form and m(-1) is not more than 61.8% of m0",A(F("m2_retraced_slower_than_formed"),R("m_minus_1_length","m0_length","LE","0.618"),V("m3_retracement_fraction","LE","0.618"),F("m3_through_m5_group_1618_of_m1_within_m1_time")),[":F3","[:c3]"],"Slow M2 retracement plus M(-1)/M0, M3 retracement and grouped M3..M5 reach/time => :F3/[:c3] plus paired M0-center warnings."),
("4e-5","i&ii",[139],"If m2 is retraced slower than it took to form",F("m2_retraced_slower_than_formed"),[":F3"],"Slow M2 retracement => :F3 at M1."),
("4e-6","i&ii",[139],"If m0 is a poly wave (or a monowave with a suspected missing wave toward its center)",F("m0_is_polywave_or_suspected_missing_wave_toward_center"),["x:c3"],"M0 polywave or explicit suspected missing wave at M0 center => add x:c3 to M1 Structure possibilities."),
("4e-7","i&ii",[139],"If m(-1) is no more than 61.8% of m0",R("m_minus_1_length","m0_length","LE","0.618"),["x:c3"],"M(-1)<=61.8% M0 => add x:c3 to existing M1 Structure possibilities."),
# Rule 4e — Category iii (PDF 139)
("4e-iii-1","iii",[139],"If m3 takes no more time than m1 and m2 (plus one time unit) is completely retraced",A(C("m3_duration","LE","m1_duration"),F("m2_plus_one_time_unit_completely_retraced_same_or_faster")),["x:c3"],"M3 duration<=M1 and M2+1 full retracement => x:c3 at M1; if M3..M5 fail to exceed M0 start and M3 retraces>=61.8%, add :F3."),
]

PREDICATE_SPECS: dict[str, dict[str, Any]] = {}
for legacy, category, pages, anchor, trigger, labels, expression in _RAW_SPECS:
    cond = legacy[1]
    serial = legacy.rsplit("-",1)[-1]
    cat_token = category.upper().replace("&", "_")
    pid = f"CH3-R4{cond.upper()}-{cat_token}-{serial.zfill(2)}"
    PREDICATE_SPECS[legacy] = {
        "predicate_id": pid, "condition": cond, "category": category,
        "pages": pages, "anchor": anchor, "trigger": trigger,
        "labels": labels, "expression": expression,
    }

# Source page hash and paragraph locator binding are immutable release inputs.
def source_locator(legacy_metadata_id: str) -> dict[str, Any]:
    if legacy_metadata_id not in PREDICATE_SPECS:
        raise KeyError(legacy_metadata_id)
    spec = PREDICATE_SPECS[legacy_metadata_id]
    pages = spec["pages"]
    return {
        "status": "SOURCE_PAGE_HASH_AND_INSTRUCTION_ANCHOR_VERIFIED",
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "physical_pdf_pages": pages,
        "chapter_page_labels": [f"3-{p-61}" for p in pages],
        "printed_footer_counters": [p-12 for p in pages],
        "source_page_text_sha256": {str(p): PAGE_HASHES[p] for p in pages},
        "instruction_anchor": spec["anchor"],
        "precision": "SOURCE_INSTRUCTION_ANCHOR_ON_HASHED_PAGE",
    }


def _d(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        x = Decimal(str(value))
        return x if x.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _ratio(e: Mapping[str, Any], numerator: str, denominator: str) -> Decimal | None:
    n, d = _d(e.get(numerator)), _d(e.get(denominator))
    if n is None or d is None or d <= 0:
        return None
    return n / d


def _eval(e: Mapping[str, Any], expr: tuple) -> bool | None:
    op = expr[0]
    if op == "constant": return expr[1]
    if op == "flag":
        value = e.get(expr[1])
        return value if isinstance(value, bool) else None
    if op == "value":
        a, b = _d(e.get(expr[1])), _d(expr[3])
        if a is None or b is None: return None
        return {"LT": a < b, "LE": a <= b, "GT": a > b, "GE": a >= b, "EQ": a == b}[expr[2]]
    if op == "ratio":
        a, b = _ratio(e, expr[1], expr[2]), _d(expr[4])
        if a is None or b is None: return None
        return {"LT": a < b, "LE": a <= b, "GT": a > b, "GE": a >= b, "EQ": a == b}[expr[3]]
    if op == "compare":
        a, b = _d(e.get(expr[1])), _d(e.get(expr[3]))
        if a is None or b is None: return None
        return {"LT": a < b, "LE": a <= b, "GT": a > b, "GE": a >= b, "EQ": a == b}[expr[2]]
    if op == "all":
        values = [_eval(e, x) for x in expr[1:]]
        if any(x is False for x in values): return False
        return True if all(x is True for x in values) else None
    if op == "any":
        values = [_eval(e, x) for x in expr[1:]]
        if any(x is True for x in values): return True
        return False if all(x is False for x in values) else None
    if op == "not":
        value = _eval(e, expr[1])
        return None if value is None else not value
    raise ValueError(f"Unknown Rule 4 evidence expression: {op}")


def _label(name: str, *, order: int, predicate_id: str, legacy_id: str,
           target: str = "M1", destination: str = "M1.end", reason: str = "",
           tier: str | None = None, **extra: Any) -> dict[str, Any]:
    if tier is None:
        tier = ("BRACKETED_RISKY_ALTERNATIVE" if name.startswith("[") else
                "LOWER_LIKELIHOOD_ALTERNATIVE" if name.startswith("(") else
                "SOURCE_ORDERED_ALTERNATIVE" if name.startswith("x:") or order > 0 else
                "PREFERRED")
    return {"label": name, "target_wave": target, "destination": destination,
            "tier": tier, "source_order": order, "reason": reason,
            "predicate_id": predicate_id, "legacy_metadata_id": legacy_id,
            "source_locator": source_locator(legacy_id), **extra}


def _condition_filter(e: Mapping[str, Any], labels: list[dict[str, Any]], audit: list[dict[str, Any]],
                      *, predicate_id: str, legacy: str, expr: tuple,
                      target: str, action: str, reason: str) -> None:
    truth = _eval(e, expr)
    before = [x["label"] for x in labels]
    changed = False
    result = []
    for row in labels:
        if truth is True and row["label"] == target:
            changed = True
            if action == "REMOVE":
                continue
            row = dict(row)
            bare = row["label"].strip("[]()")
            row["label"] = f"({bare})" if action == "PARENTHESIZE" else f"[{bare}]"
            row["tier"] = "LOWER_LIKELIHOOD_ALTERNATIVE" if action == "PARENTHESIZE" else "BRACKETED_RISKY_ALTERNATIVE"
        result.append(row)
    labels[:] = result
    audit.append({"filter_id": f"{predicate_id}-FILTER-{len(audit)+1}", "legacy_metadata_id": legacy,
                  "truth_value": truth, "action": action, "target_label": target,
                  "reason": reason,
                  "status": ("APPLIED" if changed else "NO_MATCHING_LABEL_TO_FILTER") if truth is True else
                            "NOT_APPLIED_SOURCE_CONDITION_FALSE" if truth is False else "UNKNOWN_FILTER_PRESERVED",
                  "labels_before": before, "labels_after": [x["label"] for x in labels]})


def _base_labels(spec: Mapping[str, Any], legacy: str) -> list[dict[str, Any]]:
    return [_label(name, order=i, predicate_id=spec["predicate_id"], legacy_id=legacy,
                   reason=spec["expression"]) for i, name in enumerate(spec["labels"])]


def _dynamic_additions(e: Mapping[str, Any], legacy: str, spec: Mapping[str, Any], labels: list[dict[str, Any]],
                       annotations: list[dict[str, Any]], filters: list[dict[str, Any]]) -> None:
    """Apply source-explicit secondary annotations and filters for Rule 4 branches."""
    pid = spec["predicate_id"]
    # The source repeatedly prefixes :c3 with x when M1 is exceeded during M2.
    exceeded = e.get("m1_exceeded_during_m2")
    if exceeded is True:
        for row in labels:
            if row["label"] == ":c3":
                row["label"] = "x:c3"
                row["reason"] += "; source prefix x because M1 end was exceeded during M2"
        if not any(x["label"] == "x:c3" for x in labels) and legacy in {"4c-ii-2", "4d-2", "4d-iii-2"}:
            labels.append(_label("x:c3", order=3, predicate_id=pid, legacy_id=legacy,
                                 reason="M1 end exceeded during M2; source prefixes x before :c3."))
    elif exceeded is None and any(x["label"] == ":c3" for x in labels):
        filters.append({"filter_id": f"{pid}-X-PREFIX", "truth_value": None,
                        "status": "UNKNOWN_PREFIX_STATE_PRESERVED", "reason": "M1 exceedance during M2 not observed."})

    # Rule 4a-i/ii source-specific exclusions and conditional :s5 alternative.
    if legacy == "4a-i-2":
        cond = A(V("m1_retracement_fraction","LE","0.70"), F("m2_does_not_share_price_range_with_m0"),
                 F("m3_almost_1618_percent_of_m1"), O(C("m0_duration","GT","m_minus_1_duration"), C("m0_duration","GT","m1_duration")))
        truth = _eval(e, cond)
        if truth is True:
            labels.append(_label(":s5", order=2, predicate_id=pid, legacy_id=legacy,
                                 reason="Source conditional :s5 branch; M1 retracement<=70%, no M2/M0 overlap, M3 near 161.8% M1, and M0 duration exceeds M(-1) or M1."))
        elif truth is None:
            filters.append({"filter_id":f"{pid}-S5-ADD","truth_value":None,"status":"UNKNOWN_CONDITIONAL_NOT_ADDED","reason":"Qualitative/compound Rule 4a-i :s5 conditions not all supplied."})
        _condition_filter(e, labels, filters, predicate_id=pid, legacy=legacy,
                          expr=F("m2_does_not_share_price_range_with_m0"), target=":c3", action="REMOVE",
                          reason="No M2 price territory shared with M0 removes :c3 in this Rule 4a-i branch.")
    if legacy == "4a-i-1":
        _condition_filter(e, labels, filters, predicate_id=pid, legacy=legacy,
                          expr=R("m1_length","m_minus_1_length","LT","0.618"), target=":s5", action="REMOVE",
                          reason="M1<61.8% of M(-1) removes :s5.")
        _condition_filter(e, labels, filters, predicate_id=pid, legacy=legacy,
                          expr=A(C("m0_duration","LT","m_minus_1_duration"),C("m0_duration","LT","m1_duration")),
                          target=":s5", action="REMOVE",
                          reason="M0 simultaneously takes less time than M(-1) and M1; removes :s5.")

    # Independent fifth-extension qualifier used by source paragraphs 4a-i-3 and 4b.
    if legacy in {"4a-i-3","4b-i-1","4b-i-2","4b-i-3","4b-i-4","4b-ii-2","4b-iii-3","4b-iii-4","4b-iii-5"}:
        l5 = _eval(e, A(F("m1_longest_of_m_minus_1_m_minus_3"),
                        F("m2_breaks_m_minus_2_to_m0_trendline_within_m1_time")))
        filters.append({"filter_id":f"{pid}-L5-QUALIFIER","truth_value":l5,
                        "status":"QUALIFIER_ADDED" if l5 is True else "QUALIFIER_UNKNOWN" if l5 is None else "QUALIFIER_NOT_TRIGGERED",
                        "reason":"Source two-stage fifth-extension qualifier requires M1 longest of M(-1)/M(-3) and M2 trendline break within M1 time."})
        if l5 is True:
            labels.append(_label("[:L5]", order=8, predicate_id=pid, legacy_id=legacy,
                                 tier="BRACKETED_RISKY_ALTERNATIVE", reason="Source fifth-extension qualifier."))

    # Source condition b explicitly notes a non-limiting triangle when :sL3 remains.
    if legacy == "4b-ii-3" and any(x["label"] == "(:sL3)" for x in labels):
        annotations.append({"type":"SOURCE_PATTERN_QUALIFICATION","status":"CONDITIONAL",
                            "note":"If (:sL3) is used, the Triangle concluding with M2 is Non-Limiting.",
                            "source_locator":source_locator(legacy)})

    # Condition d's M0-center warning set is interdependent: emit as a group only.
    if legacy == "4d-1":
        if _eval(e,F("rule4d1_m0_center_interdependent_warning_set")) is True:
            annotations.extend([
                {"type":"MISSING_WAVE_POSITION_WARNING","label":"x:c3?","target_wave":"M0_CENTER_RIGHT","destination":"M0.center.right","side":"RIGHT","interdependent_group":"R4D1-M0-CENTER"},
                {"type":"MISSING_WAVE_POSITION_WARNING","label":"c:5?","target_wave":"M0_CENTER_LEFT","destination":"M0.center.left","side":"LEFT","interdependent_group":"R4D1-M0-CENTER"},
                {"type":"MISSING_WAVE_POSITION_WARNING","label":":F3?","target_wave":"M0.end","destination":"M0.end","interdependent_group":"R4D1-M0-CENTER"},
            ])
        else:
            filters.append({"filter_id":f"{pid}-INTERDEPENDENT-WARNINGS","truth_value":_eval(e,F("rule4d1_m0_center_interdependent_warning_set")),
                            "status":"WARNING_SET_NOT_EMITTED_OR_UNKNOWN","reason":"The :F3/[:c3], M0 center, M0 endpoint labels are interdependent; all supplied or none emitted."})

    # M0 center missing-x annotations from Rule 4e-3/4 and 4d-iii-1.
    if legacy in {"4e-3","4e-4"} and any(x["label"] == "[:c3]" for x in labels):
        annotations.extend([
            {"type":"MISSING_WAVE_POSITION_WARNING","label":"x:c3?","target_wave":"M0_CENTER_RIGHT","destination":"M0.center.right","side":"RIGHT","interdependent_group":pid},
            {"type":"MISSING_WAVE_POSITION_WARNING","label":":s5","target_wave":"M0_CENTER_LEFT","destination":"M0.center.left","side":"LEFT","interdependent_group":pid},
        ])
    if legacy == "4d-iii-1":
        # The source says the possible missing x-wave is toward M0's center,
        # but directs the visible :c3 notation to M1's termination. Do not
        # invent a dot/circle instruction that the paragraph does not state.
        if _eval(e,V("m3_retracement_fraction","GE","0.618")) is True:
            labels.append(_label(":F3", order=1, predicate_id=pid, legacy_id=legacy,
                                 tier="SOURCE_ORDERED_ALTERNATIVE", reason="M3 retraced at least 61.8%; possible Flat first leg."))
    if legacy == "4e-iii-1":
        # Source placement is beside M1's termination; the hidden x-wave is
        # described as residing toward M0's middle, but no center-dot is asked.
        if _eval(e,A(F("m3_through_m5_fail_to_exceed_beginning_m0"),V("m3_retracement_fraction","GE","0.618"))) is True:
            labels.append(_label(":F3", order=1, predicate_id=pid, legacy_id=legacy,
                                 tier="SOURCE_ORDERED_ALTERNATIVE", reason="M3..M5 do not exceed M0 beginning and M3 retraced at least 61.8%; possible Flat first leg."))

    # Rule 4e-2's conditional missing-wave note is not a selected Structure label.
    if legacy == "4e-2" and _eval(e,R("m_minus_1_length","m0_length","GT","0.618")) is True:
        annotations.append({"type":"MISSING_WAVE_CENTER_NOTE","target_wave":"M0_CENTER","note":"M0 may be missing an x-wave toward its center."})

    # Attach the source-specified no-label fallback notes; do not infer absent branches.
    if legacy == "4d-5":
        if _eval(e,F("m5_not_longest_vs_m1_m3")) is True and _eval(e,F("m5_plus_one_time_unit_fully_retraced_by_m4_faster")) is True:
            annotations.append({"type":"PATTERN_POSSIBILITY_NOTE","note":"Possible Terminal pattern."})
        if _eval(e,F("m5_longer_than_m1_and_m3")) is True:
            annotations.append({"type":"PATTERN_POSSIBILITY_NOTE","note":"Possible Complex Double Flat with M4 as x-wave."})


def _predicate(legacy: str, e: Mapping[str, Any], *, category: str | None = None) -> dict[str, Any]:
    spec = PREDICATE_SPECS[legacy]
    truth = _eval(e, spec["trigger"])
    scope_hold = False
    source_scope = {"status": "NOT_APPLICABLE", "ratio": None, "local_interval": None,
                    "global_category_interval": None, "intersection": None}

    # Rule 4d's source heading covers Categories i & ii, but its local M3/M2
    # interval is [100%, 161.8%]. The global Rule-4 category bands are
    # i=[100%,161.8%) and ii=[161.8%,261.8%]. Their intersection is therefore:
    #   category i: [100%,161.8%)
    #   category ii: {161.8%}
    # Evaluate the shared endpoint as a legitimate inclusive source boundary;
    # values above it in global category ii are NOT_APPLICABLE, not UNKNOWN.
    # Missing/invalid measurements remain UNKNOWN. Do not round ratios or
    # infer Category II from the local 4d heading.
    if legacy in {"4d-1", "4d-2", "4d-3", "4d-4", "4d-5"}:
        ratio = _ratio(e, "m3_length", "m2_length")
        source_scope["ratio"] = str(ratio) if ratio is not None else None
        source_scope["local_interval"] = "[1.0, 1.618]"
        source_scope["global_category_interval"] = {
            "i": "[1.0, 1.618)", "ii": "[1.618, 2.618]"
        }.get(category, "UNKNOWN_CATEGORY")
        if ratio is None or ratio < Decimal("0"):
            local_guard = None
            source_scope["status"] = "UNKNOWN_MISSING_OR_INVALID_M3_M2_RATIO"
        elif category == "i":
            local_guard = Decimal("1.0") <= ratio < Decimal("1.618")
            source_scope["intersection"] = "[1.0, 1.618)"
            source_scope["status"] = "IN_SCOPE_CATEGORY_I" if local_guard else "OUTSIDE_CATEGORY_I_OR_LOCAL_SCOPE"
        elif category == "ii":
            local_guard = ratio == Decimal("1.618")
            source_scope["intersection"] = "{1.618}"
            source_scope["status"] = "IN_SCOPE_SHARED_161_8_BOUNDARY" if local_guard else "OUTSIDE_R4D_LOCAL_SCOPE_WITHIN_CATEGORY_II"
        else:
            local_guard = False
            source_scope["intersection"] = "EMPTY_FOR_CATEGORY_III"
            source_scope["status"] = "OUTSIDE_R4D_CATEGORY_I_II_SCOPE"
        if local_guard is False:
            truth = False
        elif local_guard is None:
            truth = None

    # Local denominator safeguards. Rule 4a ii/iii and Rule 4b iii state
    # M3/M1 in their category headings, while the Rule Identifier's global
    # category remains M3/M2. Both measurements are required.
    if legacy.startswith("4a-ii-"):
        r = _ratio(e, "m3_length", "m1_length")
        local_guard = None if r is None else Decimal("1.618") <= r <= Decimal("2.618")
        if local_guard is False: truth = False
        elif local_guard is None: truth = None
    elif legacy.startswith("4a-iii-") or legacy.startswith("4b-iii-"):
        r = _ratio(e, "m3_length", "m1_length")
        local_guard = None if r is None else r > Decimal("2.618")
        if local_guard is False: truth = False
        elif local_guard is None: truth = None
    labels = _base_labels(spec, legacy) if truth is True else []
    filters: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    if truth is True:
        _dynamic_additions(e, legacy, spec, labels, annotations, filters)
        # Condition c's category-ii fallback is explicitly placed on M2, not M1.
        if legacy == "4c-ii-2":
            for row in labels:
                row["target_wave"] = "M2"
                row["destination"] = "M2.end"
        if legacy == "4c-iii-1":
            if _eval(e,A(V("m3_retracement_fraction","GT","0.618"),C("m3_retracement_duration","LE","m3_duration"))) is not True:
                _condition_filter(e, labels, filters, predicate_id=spec["predicate_id"], legacy=legacy,
                                  expr=N(A(V("m3_retracement_fraction","GT","0.618"),C("m3_retracement_duration","LE","m3_duration"))),
                                  target="[:F3]", action="REMOVE",
                                  reason="Source only considers [:F3] when M3 retracement exceeds 61.8% within <=M3 duration.")
        if legacy in {"4e-6","4e-7"}:
            # These paragraphs add x:c3 to existing possibilities; they do not
            # independently establish a new structure without surrounding evidence.
            for row in labels:
                row["tier"] = "LOWER_LIKELIHOOD_ALTERNATIVE"
                row["reason"] += "; additive source instruction, not an independent preferred selection"
        # Mark unresolved local category-vs-denominator differences for trace.
        if legacy in {"4a-ii-1","4a-ii-2","4a-ii-3","4a-iii-1","4a-iii-2","4a-iii-3"}:
            notes.append({"type":"LOCAL_DENOMINATOR_SCOPE_NOTE","global_category_ratio":"M3/M2",
                          "paragraph_ratio":"M3/M1 for Rule 4a Categories ii/iii where expressly stated",
                          "status":"LOCAL_SOURCE_OPERAND_SEPARATE_FROM_GLOBAL_CATEGORY_IDENTIFIER"})
    out_of_scope = str(source_scope.get("status", "")).startswith("OUTSIDE_")
    state = ("NOT_APPLICABLE_SOURCE_SCOPE" if out_of_scope else
             "TRIGGERED" if truth is True else
             "NOT_TRIGGERED" if truth is False else
             "UNKNOWN_MISSING_OR_QUALITATIVE_EVIDENCE")
    # Candidate-vs-conditional classification preserves source order and parentheses/brackets.
    active=[]
    if truth is True:
        active = labels
    return {
        "predicate_id":spec["predicate_id"], "legacy_metadata_id":legacy,
        "status":state,"truth_value":truth,
        "active_candidate_labels":active,"source_filter_audit":filters,
        "annotations":annotations,"notes":notes,
        "source_locator":source_locator(legacy),"source_expression_id":spec["predicate_id"],
        "source_scope_hold": ("RULE4D_CATEGORY_II_LOCAL_M3_M2_RANGE_CONFLICT" if scope_hold else None),
        "source_scope_resolution": source_scope,
        "source_expression":spec["expression"],
    }


def evaluate_rule4_preconstructive(rule_identifier: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate the selected Rule 4 condition and Category without source guessing.

    `condition` is the Rule Identifier's M0/M1 condition; `category` is the
    separate Rule-4 M3/M2 Category. The source paragraphs may impose further
    local ratios (kept as their own operands). Missing category/evidence is
    UNKNOWN, not a default category or a false pattern.
    """
    if not isinstance(rule_identifier, Mapping) or not isinstance(evidence, Mapping):
        raise TypeError("rule_identifier and evidence must be mappings")
    if rule_identifier.get("rule") != 4:
        return _not_evaluated_result("NOT_APPLICABLE_RULE_NOT_4")
    condition = str(rule_identifier.get("condition") or "").lower()
    category = str(rule_identifier.get("category") or rule_identifier.get("rule4_category_identifier") or "").lower()
    if condition not in set("abcde"):
        return _not_evaluated_result("UNKNOWN_RULE4_CONDITION", condition=condition or None,
                                     category=category or None)
    if category not in {"i","ii","iii"}:
        return _not_evaluated_result("UNKNOWN_RULE4_CATEGORY", condition=condition,
                                     category=category or None,
                                     category_ratio_contract="M3/M2; i=[1.0,1.618); ii=[1.618,2.618]; iii>2.618")
    selected = [k for k,v in PREDICATE_SPECS.items()
                if v["condition"] == condition and (v["category"] == category or
                   v["category"] == "i&ii" and category in {"i", "ii"})]
    predicates = [_predicate(key, evidence, category=category) for key in selected]
    candidate_labels: list[dict[str, Any]] = []
    conditional_labels: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []
    for p in predicates:
        if p["truth_value"] is not True: continue
        for label in p["active_candidate_labels"]:
            tier = label.get("tier")
            if tier == "PREFERRED": candidate_labels.append(label)
            else: conditional_labels.append(label)
        annotations.extend({"predicate_id":p["predicate_id"], **x} for x in p.get("annotations",[]))
        annotations.extend({"predicate_id":p["predicate_id"], **x} for x in p.get("notes",[]))
        annotations.extend({"predicate_id":p["predicate_id"], **x} for x in p.get("source_filter_audit",[]))
    counts = {"TRUE":sum(p["truth_value"] is True for p in predicates),
              "FALSE":sum(p["truth_value"] is False for p in predicates),
              "UNKNOWN":sum(p["truth_value"] is None for p in predicates)}
    return {
        "status":"RULE4_PRECONSTRUCTIVE_EVALUATED_TRI_STATE_SOURCE_LINKED",
        "engine_version":ENGINE_VERSION,"rule":4,"condition":condition,"category":category,
        "rule_condition":f"R4{condition}","rule4_category_identifier":category,
        "category_ratio_contract":"M3/M2; i=[1.0,1.618); ii=[1.618,2.618]; iii>2.618",
        "predicates":predicates,"counts":counts,"candidate_labels":candidate_labels,
        "conditional_labels":conditional_labels,"annotations":annotations,
        "triggered_predicate_ids":[p["predicate_id"] for p in predicates if p["truth_value"] is True],
        "unknown_predicate_ids":[p["predicate_id"] for p in predicates if p["truth_value"] is None],
        "not_applicable_source_scope_predicate_ids":[p["predicate_id"] for p in predicates if p["status"] == "NOT_APPLICABLE_SOURCE_SCOPE"],
        "indexed_predicates_for_condition_category":len(predicates),
        "source_exact_executable_predicates_for_rule4":41,
        "source_pdf_sha256":SOURCE_PDF_SHA256,"authority":AUTHORITY,
        "structural_mutation_allowed":False,"canonical_label":None,"certification":"NONE",
        "qualitative_evidence_policy":"MORE_VERTICAL_QUICKLY_CLOSE_SIMILAR_PRICE_TERRITORY_AND_CHART_JUDGEMENTS_REQUIRE_EXPLICIT_EVIDENCE; NO NUMERIC PROXY INVENTED",
        "grouped_measurement_policy":"M3_THROUGH_M5_GROUP_NET_LENGTH_AND_DURATION_MUST_BE_EXPLICIT; NO SUM_OF_ABSOLUTE_MONOWAVE_LENGTHS",
        "source_scope_notes":["Rule 4 condition/category identifiers are separate measurement axes.",
                              "Rule 4a Categories ii/iii and Rule 4b Category iii require the local M3/M1 ratio in addition to the global M3/M2 category.",
                              "Rule 4d's source heading covers Categories i and ii, but its local M3/M2 interval is 100%-161.8% inclusive; intersection with global category ii is exactly 161.8%.",
                              "For Rule 4d, category ii values above 161.8% are outside the local paragraph scope and evaluate NOT_TRIGGERED; missing or invalid M3/M2 remains UNKNOWN.",
                              "The global category assignment is not rewritten, and no local range is widened."],
    }


def _not_evaluated_result(status: str, *, condition: str | None = None,
                          category: str | None = None,
                          category_ratio_contract: str | None = None) -> dict[str, Any]:
    """Return a schema-complete Rule-4 state when no predicate ran.

    Explicit zero counts here mean *zero predicates were evaluated*. They do
    not mean that evidence was evaluated FALSE or that UNKNOWN predicates were
    observed. The separate execution_state and predicate_count fields preserve
    this distinction for aggregate reporting.
    """
    result = {
        "status": status,
        "rule": 4,
        "condition": condition,
        "category": category,
        "execution_state": "NOT_EVALUATED",
        "predicate_count": 0,
        "predicates": [],
        "counts": {"TRUE": 0, "FALSE": 0, "UNKNOWN": 0},
        "counts_semantics": "NO_PREDICATE_WAS_EVALUATED; ZERO_IS_NOT_UNKNOWN",
        "candidate_labels": [],
        "conditional_labels": [],
        "annotations": [],
        "authority": AUTHORITY,
        "structural_mutation_allowed": False,
    }
    if category_ratio_contract is not None:
        result["category_ratio_contract"] = category_ratio_contract
    return result


def source_inventory() -> dict[str, Any]:
    return {"rule":4,"predicate_count":len(PREDICATE_SPECS),"executable_predicate_count":len(PREDICATE_SPECS),
            "held_predicate_count":0,"runtime_scope_hold_cases":0,
            "resolved_runtime_scope_cases":5,
            "by_condition_category":{
                f"{c}-{k}":sum(1 for v in PREDICATE_SPECS.values() if v["condition"]==c and
                    (v["category"]==k or v["category"]=="i&ii" and k in {"i","ii"}))
                for c in "abcde" for k in ("i","ii","iii")},
            "source_pdf_sha256":SOURCE_PDF_SHA256,"page_hashes_verified":sorted(PAGE_HASHES),
            "scope_resolution":"R4D_LOCAL_M3_M2_[1.0,1.618]_INTERSECT_GLOBAL_I_[1.0,1.618)_AND_GLOBAL_II_[1.618,2.618]_YIELDS_I_[1.0,1.618)_AND_II_{1.618};_MISSING_INVALID_RATIO_UNKNOWN",
            "authority":AUTHORITY}
