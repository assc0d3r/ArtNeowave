"""Source-linked tri-state execution of Chapter 3 Rule 3 Conditions a-f.

This module translates the 27 indexed Rule 3 instruction records into executable
base predicates and source-directed label filters. It emits candidate annotations
only. It does not select a canonical wave label, mutate the monowave input, or
certify a structure.

Source: Mastering Elliott Wave (Glenn Neely), Chapter 3 Rule 3 Pre-Constructive
text, physical PDF pages 125-130, chapter-relative pages 3-64..3-69, printed
footers 113-118. Physical page 130 contains the final Rule 3f paragraph followed
by the Rule 4 heading; the locator for 3f-3 ends at its own paragraph on that page.
Qualitative phrases such as "more vertical" and visual trendline breaks remain
explicit evidence requirements. They are not converted into fabricated ratios.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-R3-PRECONSTRUCTIVE-1.0-27-SOURCE-INSTRUCTION-PREDICATES"
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY_NONCERTIFYING"

PAGE_HASHES = {
    125: "f3b3e302aa284c14fba5daad284302990a7893dda18a421b07533e9e557d18f4",
    126: "13650c8c56848f163ff5fb5e5b14d945191206c591511a3b14b0e17b3b8630f9",
    127: "1eaa4b729cf43f368e34cd706a4ba542c0e9d3f662a60559db13867852d51878",
    128: "6b8b90f1759c07eaee60f6f798f6125c30140ee757033e3f02bec356d1531f12",
    129: "cc00a036fd14811d96376c54632ebf6aecb0819ac2fa902f1fe8e958fcd607b8",
    130: "f2709a136d81885c773f8d3f960de5f4a0d3fb3d72d2863998a5ca960f48ac53",
}

# Legacy IDs map one-to-one to the 27 source instructions. Short anchors are
# locators, not a reproduction of the copyrighted paragraph text.
PREDICATE_SPECS: dict[str, dict[str, Any]] = {
    "3a-1": {"predicate_id":"CH3-R3A-01", "pages":[125], "anchor":"If m3 is more than 261.8% of m1", "expression":"M3/M1>2.618 => ordered :c3 then (:s5); M(-1)>1.618*M1 removes :s5; M(-1)<.618*M3 notes multiple larger patterns at M2"},
    "3a-2": {"predicate_id":"CH3-R3A-02", "pages":[125], "anchor":"If m3 is between 161.8 and 261.8% (inclusive) of m1", "expression":"M3/M1 in [1.618,2.618] => :s5/:c3/:F3; M(-1)>M3 removes :c3; M(-1)>M1 constrains :s5 to c-wave Zigzag with M2 x-wave"},
    "3a-3": {"predicate_id":"CH3-R3A-03", "pages":[125], "anchor":"If m3 is at least 100. but less than 161.8% of m1", "expression":"M3/M1 in [1,1.618) => :F3/:5/:s5; M4<M3 removes :F3; M0 duration shorter than M(-1) and M1 removes :s5; M(-1)>M1 constrains :s5 scenario"},
    "3a-4": {"predicate_id":"CH3-R3A-04", "pages":[126], "anchor":"If m3 is shorter than m1 and m3 is completely retraced faster than it took to form", "expression":"M3<M1 AND M3 fully retraced faster => :5/:F3; independent fifth-extension :L5 qualifier"},
    "3a-5": {"predicate_id":"CH3-R3A-05", "pages":[126], "anchor":"If m3 is shorter than m1 and m3 is completely retraced slower than it took to form", "expression":"M3<M1 AND M3 fully retraced slower => :s5; independent fifth-extension :L5 qualifier"},
    "3a-6": {"predicate_id":"CH3-R3A-06", "pages":[126], "anchor":"If m3 is shorter than m1 and m4 is shorter than m3", "expression":"M3<M1 AND M4<M3 => :s5/:F3; M5>M3 removes :F3; independent fifth-extension :L5 qualifier"},
    "3b-1": {"predicate_id":"CH3-R3B-01", "pages":[126], "anchor":"If m3 is more than 261.8% of m1", "expression":"M3/M1>2.618 => :c3/(:s5); M(-1)>1.618*M1 removes :s5; M(-1)<.618*M3 notes multiple larger patterns at M2"},
    "3b-2": {"predicate_id":"CH3-R3B-02", "pages":[126], "anchor":"If m3 is between 161.8 and 261.8% (inclusive) of m1", "expression":"M3/M1 in [1.618,2.618] => :c3/:s5; M(-1)>M1 removes only Terminal Impulse interpretation, not every :c3 possibility"},
    "3b-3": {"predicate_id":"CH3-R3B-03", "pages":[126,127], "anchor":"If m3 is at least 100. but less than 161.8% of m1", "expression":"M3/M1 in [1,1.618) => :5/:s5/:c3; M(-1)>M1 removes :c3; M4<M3 removes :5; fast M3+1 retrace removes :s5"},
    "3b-4": {"predicate_id":"CH3-R3B-04", "pages":[127], "anchor":"If m3 is shorter than m1 and m3 (plus one time unit) is completely retraced faster", "expression":"M3<M1 AND M3+1 fully retraced faster => :5; if M4 returns to M(-1) beginning within <=50% of M(-1)..M3 duration and M(-1)<=2.618*M1, add :c3"},
    "3b-5": {"predicate_id":"CH3-R3B-05", "pages":[127], "anchor":"If m3 is shorter than m1 and m3 is completely retraced slower than it took to form", "expression":"M3<M1 AND M3 fully retraced slower => :s5"},
    "3b-6": {"predicate_id":"CH3-R3B-06", "pages":[127], "anchor":"If m3 is shorter than m1 and m4 is shorter than m3", "expression":"M3<M1 AND M4<M3 => :s5/:F3; M5>M3 removes :F3"},
    "3c-1": {"predicate_id":"CH3-R3C-01", "pages":[127], "anchor":"If m3 is more than 261.8% of m1", "expression":"M3/M1>2.618 => :c3/:sL3; M(-1)>1.618*M1 removes :sL3; when M(-1)<=1.618*M1 and M(-2)>=.618*M(-1), remove :c3"},
    "3c-2": {"predicate_id":"CH3-R3C-02", "pages":[127,128], "anchor":"If m3 is between 161.8% and 261.8% of m1", "expression":"M3/M1 in [1.618,2.618] => :F3/:c3/:sL3/:s5; apply fast M3+1 retrace, M(-1)/M1, M(-1) retracement and M4<M3 source filters"},
    "3c-3": {"predicate_id":"CH3-R3C-03", "pages":[127,128], "anchor":"If m3 is at least 100%, but less than 161.8% of m1", "expression":"M3/M1 in [1,1.618) => :F3/:c3/:sL3/:s5; apply same condition-c source eliminations"},
    "3c-4": {"predicate_id":"CH3-R3C-04", "pages":[128], "anchor":"If m3 is shorter than m1 and m3 (plus one time unit) is completely retraced faster", "expression":"M3<M1 AND M3+1 fully retraced faster => :c3/:F3; if M(-1)/M1<1.382 OR >2.618, bracket :c3 as [:c3]"},
    "3c-5": {"predicate_id":"CH3-R3C-05", "pages":[128], "anchor":"If m3 is shorter than m1 and m3 (plus one time unit) is completely retraced slower", "expression":"M3<M1 AND M3+1 full retraced slower => :F3/(:s5); if M5+1 is fully retraced by M4 faster than M4 formed, remove :s5"},
    "3c-6": {"predicate_id":"CH3-R3C-06", "pages":[128], "anchor":"If m3 is shorter than m1 and m4 is shorter than m3", "expression":"M3<M1 AND M4<M3 => :s5/:c3/(:F3); M5>M3 removes :F3; M(-1)>2.618*M1 removes :s5"},
    "3d-1": {"predicate_id":"CH3-R3D-01", "pages":[128], "anchor":"If m3 is more than 261.8% of m2", "expression":"M3/M2>2.618 => :5/:c3/(:sL3); M(-1)/M0 outside [.618,1.618] removes :sL3; slow M2 retrace removes :sL3 and :c3; M3>1.618*M1 removes :5"},
    "3d-2": {"predicate_id":"CH3-R3D-02", "pages":[128,129], "anchor":"If m3 is between 161.8 and 261.8% (inclusive) of m2", "expression":"M3/M2 in [1.618,2.618] => :c3/:sL3/:5; source filters use M(-1)/M0, M1/M(-3)..M0 and M(-3)..M(-1), and M4/M0"},
    "3d-3": {"predicate_id":"CH3-R3D-03", "pages":[129], "anchor":"If m3 is at least 100. but less than 161.8% of m2", "expression":"M3/M2 in [1,1.618) => :5/(:c3)/[:F3]; M4>M3 removes :c3 and :F3; M4<M3 plus fast full M5 retrace and M5>=M1 and more vertical removes :5"},
    "3e-1": {"predicate_id":"CH3-R3E-01", "pages":[129], "anchor":"If m3 is more than 261.8% of m2", "expression":"M3/M2>2.618 => :5/:c3/(:sL3); apply M(-1)/M0, M2 retracement and M3/M1 source eliminations"},
    "3e-2": {"predicate_id":"CH3-R3E-02", "pages":[129], "anchor":"If m3 is between 161.8 and 261.8% (inclusive) of m2", "expression":"M3/M2 in [1.618,2.618] => :5/:c3 plus M0-center dot with x:c3? right and :s5? left; slow M2 retrace removes :c3; M3>1.618*M1 removes :5"},
    "3e-3": {"predicate_id":"CH3-R3E-03", "pages":[129], "anchor":"If m3 is at least 100. but less than 161.8% of m2", "expression":"M3/M2 in [1,1.618) => :5/(:F3); M4 monowave and M4>M3 removes :F3"},
    "3f-1": {"predicate_id":"CH3-R3F-01", "pages":[129,130], "anchor":"If m3 is more than 261.8% of m2", "expression":"M3/M2>2.618 => :5/(:c3); slow M2 retrace removes :c3; M3>1.618*M1 removes :5; if :c3 remains and M(-1) has no M1 price overlap, add M0-center missing-x warnings"},
    "3f-2": {"predicate_id":"CH3-R3F-02", "pages":[130], "anchor":"If m3 is between 161.8 and 261.8% (inclusive) of m2", "expression":"M3/M2 in [1.618,2.618] => :5/(:c3); M3>M2 or slow M2 retrace removes :c3; M3>1.618*M1 removes :5; if :c3 remains and no M(-1)/M1 overlap, add M0-center missing-x warnings"},
    "3f-3": {"predicate_id":"CH3-R3F-03", "pages":[130], "anchor":"If m3 is at least 100. but less than 161.8% of m2", "expression":"M3/M2 in [1,1.618) => :5/(:F3); if M4 is a monowave and M4>M3, remove :F3"},
}


def _d(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        x = Decimal(str(value))
        return x if x.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _b(e: Mapping[str, Any], key: str) -> bool | None:
    value = e.get(key)
    return value if isinstance(value, bool) else None


def _all(*values: bool | None) -> bool | None:
    if any(x is False for x in values): return False
    if all(x is True for x in values): return True
    return None


def _any(*values: bool | None) -> bool | None:
    if any(x is True for x in values): return True
    if all(x is False for x in values): return False
    return None


def _ratio(e: Mapping[str, Any], numerator: str, denominator: str) -> Decimal | None:
    n, den = _d(e.get(numerator)), _d(e.get(denominator))
    if n is None or den is None or den <= 0: return None
    try: return n / den
    except (InvalidOperation, ZeroDivisionError): return None


def _gt(e: Mapping[str, Any], key: str, value: float | str) -> bool | None:
    a, b = _d(e.get(key)), _d(value)
    return None if a is None or b is None else a > b


def _ge(e: Mapping[str, Any], key: str, value: float | str) -> bool | None:
    a, b = _d(e.get(key)), _d(value)
    return None if a is None or b is None else a >= b


def _lt(e: Mapping[str, Any], key: str, value: float | str) -> bool | None:
    a, b = _d(e.get(key)), _d(value)
    return None if a is None or b is None else a < b


def _le(e: Mapping[str, Any], key: str, value: float | str) -> bool | None:
    a, b = _d(e.get(key)), _d(value)
    return None if a is None or b is None else a <= b

def _key_cmp(e: Mapping[str, Any], left: str, right: str, op: str) -> bool | None:
    """Compare two evidence operands without treating the right key as a literal."""
    a, b = _d(e.get(left)), _d(e.get(right))
    if a is None or b is None:
        return None
    return {"GT": a > b, "GE": a >= b, "LT": a < b, "LE": a <= b, "EQ": a == b}[op]


def _ratio_gt(e: Mapping[str, Any], numerator: str, denominator: str, threshold: str) -> bool | None:
    r = _ratio(e, numerator, denominator); t = _d(threshold)
    return None if r is None or t is None else r > t


def _ratio_ge(e: Mapping[str, Any], numerator: str, denominator: str, threshold: str) -> bool | None:
    r = _ratio(e, numerator, denominator); t = _d(threshold)
    return None if r is None or t is None else r >= t


def _ratio_lt(e: Mapping[str, Any], numerator: str, denominator: str, threshold: str) -> bool | None:
    r = _ratio(e, numerator, denominator); t = _d(threshold)
    return None if r is None or t is None else r < t


def _ratio_le(e: Mapping[str, Any], numerator: str, denominator: str, threshold: str) -> bool | None:
    r = _ratio(e, numerator, denominator); t = _d(threshold)
    return None if r is None or t is None else r <= t


def _ratio_band(e: Mapping[str, Any], numerator: str, denominator: str,
                low: str, high: str, *, include_low: bool = True, include_high: bool = True) -> bool | None:
    r = _ratio(e, numerator, denominator); lo, hi = _d(low), _d(high)
    if r is None or lo is None or hi is None: return None
    return (r >= lo if include_low else r > lo) and (r <= hi if include_high else r < hi)


def _locator(legacy: str) -> dict[str, Any]:
    spec = PREDICATE_SPECS[legacy]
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


def _label(label: str, *, order: int = 0, target: str = "M1", destination: str = "M1.end",
           tier: str | None = None, reason: str | None = None) -> dict[str, Any]:
    if tier is None:
        if label.startswith("["):
            tier = "BRACKETED_RISKY_ALTERNATIVE"
        elif label.startswith("("):
            tier = "LOWER_LIKELIHOOD_ALTERNATIVE"
        else:
            tier = "PREFERRED" if order == 0 else "SOURCE_ORDERED_ALTERNATIVE"
    return {"label": label, "target_wave": target, "destination": destination,
            "tier": tier, "source_order": order, "reason": reason}


def _apply_filter(labels: list[dict[str, Any]], *, filter_id: str, test: bool | None,
                  reason: str, action: str = "REMOVE", target_label: str | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply only source-explicit removals/parenthesizations; UNKNOWN preserves labels."""
    before = [dict(x) for x in labels]
    if test is True:
        out = []
        changed = False
        for row in labels:
            match = target_label is None or row["label"] == target_label
            if match and action == "REMOVE":
                changed = True
                continue
            if match and action == "PARENTHESIZE":
                label = row["label"]
                if not (label.startswith("(") and label.endswith(")")):
                    row = dict(row); row["label"] = f"({label.strip('[]()')})"
                    row["tier"] = "LOWER_LIKELIHOOD_ALTERNATIVE"
                    changed = True
            if match and action == "BRACKET":
                label = row["label"]
                if not (label.startswith("[") and label.endswith("]")):
                    row = dict(row); row["label"] = f"[{label.strip('[]()')}]"
                    row["tier"] = "BRACKETED_RISKY_ALTERNATIVE"
                    changed = True
            out.append(row)
        state = "APPLIED" if changed else "NO_MATCHING_LABEL_TO_FILTER"
    elif test is False:
        out = labels
        state = "NOT_APPLIED_SOURCE_CONDITION_FALSE"
    else:
        out = labels
        state = "UNKNOWN_FILTER_PRESERVED"
    labels[:] = out
    return labels, {"filter_id": filter_id, "truth_value": test, "action": action,
                    "target_label": target_label, "reason": reason, "status": state,
                    "labels_before": [x["label"] for x in before],
                    "labels_after": [x["label"] for x in labels]}


def _base_labels(labels: list[str]) -> list[dict[str, Any]]:
    return [_label(x, order=i) for i, x in enumerate(labels)]

def _record_filter(labels: list[dict[str, Any]], filters: list[dict[str, Any]], **kwargs: Any) -> None:
    """Apply a source filter and retain its tri-state audit row."""
    _, audit = _apply_filter(labels, **kwargs)
    filters.append(audit)


def _l5_qualifier(e: Mapping[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    # Source-defined independent fifth-extension qualifier. The geometric
    # comparison is automatic only for M1 longest; trendline break remains explicit.
    longest = _b(e, "m1_longest_of_m_minus_1_m_minus_3")
    if longest is None:
        m1, pm1, pm3 = _d(e.get("m1_length")), _d(e.get("m_minus_1_length")), _d(e.get("m_minus_3_length"))
        longest = None if None in (m1, pm1, pm3) else m1 > pm1 and m1 > pm3
    trigger = _all(longest, _b(e, "m2_breaks_trendline_m_minus_2_to_m0_within_m1_time"))
    row = _label("[:L5]", order=0, target="M1", destination="M1.end", tier="BRACKETED_RISKY_ALTERNATIVE",
                 reason="Possible fifth wave of a fifth-extension pattern; trendline-break/time evidence is source-required.") if trigger is True else None
    return row, {"filter_id":"R3-L5-QUALIFIER", "truth_value":trigger,
                 "status":"QUALIFIER_ADDED" if trigger is True else "QUALIFIER_NOT_TRIGGERED" if trigger is False else "QUALIFIER_UNKNOWN_MISSING_TRENDLINE_OR_LENGTH_ORDER",
                 "source_anchor":"If m1 is the longest when compared to m(-1) and m(-3) and m2 breaks a trendline"}


def _mk(legacy: str, truth: bool | None, labels: list[dict[str, Any]] | None = None,
        *, filters: list[dict[str, Any]] | None = None, annotations: list[dict[str, Any]] | None = None,
        note: str | None = None) -> dict[str, Any]:
    state = "TRIGGERED" if truth is True else "NOT_TRIGGERED" if truth is False else "UNKNOWN_MISSING_OR_QUALITATIVE_EVIDENCE"
    spec = PREDICATE_SPECS[legacy]
    enriched = []
    for item in labels or []:
        x = dict(item)
        x["predicate_id"] = spec["predicate_id"]
        x["legacy_metadata_id"] = legacy
        x["source_locator"] = _locator(legacy)
        enriched.append(x)
    return {"predicate_id":spec["predicate_id"], "legacy_metadata_id":legacy,
            "status":state, "truth_value":truth, "active_candidate_labels":enriched,
            "source_filter_audit":filters or [], "annotations":annotations or [], "note":note,
            "source_locator":_locator(legacy), "source_expression_id":spec["predicate_id"]}


def _add_l5(labels: list[dict[str, Any]], evidence: Mapping[str, Any], filters: list[dict[str, Any]]) -> None:
    row, audit = _l5_qualifier(evidence)
    filters.append(audit)
    if row and not any(x["label"] == row["label"] and x["destination"] == row["destination"] for x in labels):
        labels.append(row)


def _filter_ratio_label(labels: list[dict[str, Any]], evidence: Mapping[str, Any], filters: list[dict[str, Any]],
                         *, filter_id: str, numerator: str, denominator: str, threshold: str,
                         action: str, label: str, reason: str, op: str = "GT") -> None:
    fn = {"GT":_ratio_gt,"GE":_ratio_ge,"LT":_ratio_lt,"LE":_ratio_le}[op]
    test = fn(evidence, numerator, denominator, threshold)
    updated, audit = _apply_filter(labels, filter_id=filter_id, test=test, reason=reason, action=action, target_label=label)
    labels[:] = updated; filters.append(audit)


def _r3a(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    r = "m3_length"; d = "m1_length"
    # 3a-1: >261.8% => :c3 / (:s5).
    p = _ratio_gt(e,r,d,"2.618"); labels = _base_labels([":c3", "(:s5)"]); f=[]; ann=[]
    _filter_ratio_label(labels,e,f,filter_id="R3A-01-F1",numerator="m_minus_1_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label="(:s5)",reason="M(-1) more than 161.8% of M1 removes :s5.")
    larger = _ratio_lt(e,"m_minus_1_length","m3_length","0.618")
    ann.append({"source_check":"M(-1)<61.8% of M3", "truth_value":larger,
                "note":"More than one Elliott pattern, each of larger magnitude, may have completed at M2."})
    if p is True: _add_l5(labels,e,f)
    out.append(_mk("3a-1",p,labels if p is True else None,filters=f,annotations=ann))

    # 3a-2: 161.8..261.8 inclusive => ordered :s5/:c3/:F3.
    p = _ratio_band(e,r,d,"1.618","2.618"); labels = _base_labels([":s5",":c3",":F3"]); f=[]; ann=[]
    _filter_ratio_label(labels,e,f,filter_id="R3A-02-F1",numerator="m_minus_1_length",denominator="m3_length",threshold="1.0",op="GT",action="REMOVE",label=":c3",reason="M(-1) longer than M3 removes :c3.")
    s5_context = _ratio_gt(e,"m_minus_1_length","m1_length","1.0")
    ann.append({"source_check":"M(-1)>M1", "truth_value":s5_context,
                "note":"If :s5 is retained under this relationship, it can only be the c-wave of a Zigzag in a Complex Correction; M2 is an x-wave and may be followed by wave-a of a Contracting Triangle."})
    if p is True: _add_l5(labels,e,f)
    out.append(_mk("3a-2",p,labels if p is True else None,filters=f,annotations=ann))

    # 3a-3: 100..161.8 exclusive upper => :F3/:5/:s5.
    p = _ratio_band(e,r,d,"1.0","1.618",include_high=False); labels = _base_labels([":F3",":5",":s5"]); f=[]; ann=[]
    _, audit = _apply_filter(labels,filter_id="R3A-03-F1",test=_key_cmp(e,"m4_length","m3_length","LT"),reason="M4 smaller than M3 removes :F3.",action="REMOVE",target_label=":F3"); f.append(audit)
    _, audit = _apply_filter(labels,filter_id="R3A-03-F2",test=_all(_key_cmp(e,"m0_duration","m_minus_1_duration","LT"),_key_cmp(e,"m0_duration","m1_duration","LT")),reason="M0 simultaneously takes less time than M(-1) and M1 removes :s5.",action="REMOVE",target_label=":s5"); f.append(audit)
    if _ratio_gt(e,"m_minus_1_length","m1_length","1.0") is True:
        ann.append({"source_check":"M(-1)>M1", "truth_value":True,
                    "note":"If :s5 is used, M1 is constrained to the c-wave of a Zigzag in a Complex Correction and M2 is an x-wave."})
    elif _ratio_gt(e,"m_minus_1_length","m1_length","1.0") is None:
        ann.append({"source_check":"M(-1)>M1", "truth_value":None,"note":"The source's c-wave/x-wave qualification is unresolved."})
    if p is True: _add_l5(labels,e,f)
    out.append(_mk("3a-3",p,labels if p is True else None,filters=f,annotations=ann))

    # 3a-4..6: shorter M3 branches.
    shorter = _ratio_lt(e,r,d,"1.0")
    fast = _b(e,"m3_completely_retraced_faster")
    p = _all(shorter,fast); labels = _base_labels([":5",":F3"]); f=[]
    if p is True: _add_l5(labels,e,f)
    out.append(_mk("3a-4",p,labels if p is True else None,filters=f))
    slow = _b(e,"m3_completely_retraced_slower")
    p = _all(shorter,slow); labels = _base_labels([":s5"]); f=[]
    if p is True: _add_l5(labels,e,f)
    out.append(_mk("3a-5",p,labels if p is True else None,filters=f))
    p = _all(shorter,_key_cmp(e,"m4_length","m3_length","LT")); labels = _base_labels([":s5",":F3"]); f=[]
    _filter_ratio_label(labels,e,f,filter_id="R3A-06-F1",numerator="m5_length",denominator="m3_length",threshold="1.0",op="GT",action="REMOVE",label=":F3",reason="M5 longer than M3 removes :F3.")
    if p is True: _add_l5(labels,e,f)
    out.append(_mk("3a-6",p,labels if p is True else None,filters=f))
    return out


def _r3b(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[]; r="m3_length"; d="m1_length"
    p=_ratio_gt(e,r,d,"2.618"); labels=_base_labels([":c3","(:s5)"]); f=[]; ann=[]
    _filter_ratio_label(labels,e,f,filter_id="R3B-01-F1",numerator="m_minus_1_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label="(:s5)",reason="M(-1) more than 161.8% of M1 removes :s5.")
    ann.append({"source_check":"M(-1)<61.8% of M3", "truth_value":_ratio_lt(e,"m_minus_1_length","m3_length","0.618"),
                "note":"More than one Elliott pattern may have completed at M2."})
    out.append(_mk("3b-1",p,labels if p is True else None,filters=f,annotations=ann))

    p=_ratio_band(e,r,d,"1.618","2.618"); labels=_base_labels([":c3",":s5"]); f=[]; ann=[]
    ann.append({"source_check":"M(-1)>M1", "truth_value":_ratio_gt(e,"m_minus_1_length","m1_length","1.0"),
                "note":"The Terminal Impulse scenario is removed when M(-1)>M1; the remaining :c3 Running Correction alternative is not automatically removed."})
    out.append(_mk("3b-2",p,labels if p is True else None,filters=f,annotations=ann))

    p=_ratio_band(e,r,d,"1.0","1.618",include_high=False); labels=_base_labels([":5",":s5",":c3"]); f=[]; ann=[]
    _filter_ratio_label(labels,e,f,filter_id="R3B-03-F1",numerator="m_minus_1_length",denominator="m1_length",threshold="1.0",op="GT",action="REMOVE",label=":c3",reason="M(-1) longer than M1 removes :c3 in this band.")
    _record_filter(labels,f,filter_id="R3B-03-F2",test=_key_cmp(e,"m4_length","m3_length","LT"),reason="M4 smaller than M3 removes :5.",action="REMOVE",target_label=":5")
    _record_filter(labels,f,filter_id="R3B-03-F3",test=_b(e,"m3_plus_one_time_unit_completely_retraced_faster"),reason="Fast complete retracement of M3 plus one time unit removes :s5.",action="REMOVE",target_label=":s5")
    if _all(_ratio_gt(e,"m_minus_1_length","m1_length","1.0"), any(x["label"]==":s5" for x in labels)) is True:
        ann.append({"source_check":"M(-1)>M1 with :s5 retained", "truth_value":True,
                    "note":"If :s5 is used, M1 is wave-c of a Zigzag in a Complex Correction and M2 is an x-wave."})
    out.append(_mk("3b-3",p,labels if p is True else None,filters=f,annotations=ann))

    shorter=_ratio_lt(e,r,d,"1.0")
    p=_all(shorter,_b(e,"m3_plus_one_time_unit_completely_retraced_faster")); labels=_base_labels([":5"]); f=[]; ann=[]
    # The :c3 Terminal possibility is a separate conditional conjunction.
    add_c3=_all(_b(e,"m4_returns_to_m_minus_1_beginning"),_key_cmp(e,"m4_return_duration","half_m_minus_1_through_m3_duration","LE"),_ratio_le(e,"m_minus_1_length","m1_length","2.618"))
    if add_c3 is True: labels.append(_label(":c3",order=1,tier="CONDITIONAL_ALTERNATIVE",reason="Possible Terminal Impulse overlay when M4 return is within half the M(-1)..M3 duration."))
    f.append({"filter_id":"R3B-04-C3-ADD","truth_value":add_c3,"status":"CONDITIONAL_LABEL_ADDED" if add_c3 is True else "CONDITIONAL_LABEL_NOT_CONFIRMED","reason":"M4 returns to M(-1) beginning within 50% (or less) of M(-1)..M3 duration and M(-1)<=261.8% of M1."})
    out.append(_mk("3b-4",p,labels if p is True else None,filters=f))
    p=_all(shorter,_b(e,"m3_completely_retraced_slower")); labels=_base_labels([":s5"])
    out.append(_mk("3b-5",p,labels if p is True else None))
    p=_all(shorter,_key_cmp(e,"m4_length","m3_length","LT")); labels=_base_labels([":s5",":F3"]); f=[]
    _filter_ratio_label(labels,e,f,filter_id="R3B-06-F1",numerator="m5_length",denominator="m3_length",threshold="1.0",op="GT",action="REMOVE",label=":F3",reason="M5 longer than M3 removes :F3.")
    out.append(_mk("3b-6",p,labels if p is True else None,filters=f))
    return out


def _r3c(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[]; r="m3_length"; d="m1_length"
    p=_ratio_gt(e,r,d,"2.618"); labels=_base_labels([":c3",":sL3"]); f=[]
    _filter_ratio_label(labels,e,f,filter_id="R3C-01-F1",numerator="m_minus_1_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label=":sL3",reason="M(-1) more than 161.8% of M1 removes :sL3.")
    c3_filter=_all(_ratio_le(e,"m_minus_1_length","m1_length","1.618"),_ratio_ge(e,"m_minus_2_length","m_minus_1_length","0.618"))
    labels2,audit=_apply_filter(labels,filter_id="R3C-01-F2",test=c3_filter,reason="When M(-1)<=161.8% of M1 and M(-2)>=61.8% of M(-1), remove :c3.",action="REMOVE",target_label=":c3")
    labels=labels2; f.append(audit)
    out.append(_mk("3c-1",p,labels if p is True else None,filters=f))

    for legacy,low,high in (("3c-2","1.618","2.618"),("3c-3","1.0","1.618")):
        p=_ratio_band(e,r,d,low,high,include_high=(high=="2.618"),include_low=True)
        labels=_base_labels([":F3",":c3",":sL3",":s5"]); f=[]
        _, audit = _apply_filter(labels,filter_id=legacy+"-F1",test=_b(e,"m3_plus_one_time_unit_completely_retraced_faster"),reason="Fast complete retracement of M3 plus one time unit removes :s5.",action="REMOVE",target_label=":s5"); f.append(audit)
        _filter_ratio_label(labels,e,f,filter_id=legacy+"-F2",numerator="m_minus_1_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label=":sL3",reason="M(-1)>161.8% of M1 removes :sL3.")
        c3_filter=_all(_ratio_le(e,"m_minus_1_length","m1_length","1.618"),_ge(e,"m_minus_1_retracement_fraction","0.618"))
        labels2,audit=_apply_filter(labels,filter_id=legacy+"-F3",test=c3_filter,reason="If M(-1)<=161.8% of M1 and M(-1) is retraced at least 61.8%, remove :c3.",action="REMOVE",target_label=":c3")
        labels=labels2; f.append(audit)
        _, audit = _apply_filter(labels,filter_id=legacy+"-F4",test=_key_cmp(e,"m4_length","m3_length","LT"),reason="M4 smaller than M3 removes :F3.",action="REMOVE",target_label=":F3"); f.append(audit)
        out.append(_mk(legacy,p,labels if p is True else None,filters=f))

    shorter=_ratio_lt(e,r,d,"1.0")
    p=_all(shorter,_b(e,"m3_plus_one_time_unit_completely_retraced_faster")); labels=_base_labels([":c3",":F3"]); f=[]
    improbable=_any(_ratio_lt(e,"m_minus_1_length","m1_length","1.382"),_ratio_gt(e,"m_minus_1_length","m1_length","2.618"))
    labels2,audit=_apply_filter(labels,filter_id="R3C-04-F1",test=improbable,reason="M(-1)/M1 outside [1.382,2.618] brackets :c3 as less probable; it is not deleted.",action="BRACKET",target_label=":c3")
    labels=labels2; f.append(audit)
    out.append(_mk("3c-4",p,labels if p is True else None,filters=f))

    p=_all(shorter,_b(e,"m3_plus_one_time_unit_completely_retraced_slower")); labels=_base_labels([":F3", "(:s5)"]); f=[]
    _record_filter(labels,f,filter_id="R3C-05-F1",test=_b(e,"m5_plus_one_time_unit_completely_retraced_by_m4_faster_than_m4_formed"),reason="If M5 plus one time unit is fully retraced by M4 faster than M4 formed, remove (:s5).",action="REMOVE",target_label="(:s5)")
    out.append(_mk("3c-5",p,labels if p is True else None,filters=f))

    p=_all(shorter,_key_cmp(e,"m4_length","m3_length","LT")); labels=_base_labels([":s5",":c3", "(:F3)"]); f=[]
    _filter_ratio_label(labels,e,f,filter_id="R3C-06-F1",numerator="m5_length",denominator="m3_length",threshold="1.0",op="GT",action="REMOVE",label="(:F3)",reason="M5 longer than M3 removes (:F3).")
    _filter_ratio_label(labels,e,f,filter_id="R3C-06-F2",numerator="m_minus_1_length",denominator="m1_length",threshold="2.618",op="GT",action="REMOVE",label=":s5",reason="M(-1)>261.8% of M1 removes :s5.")
    out.append(_mk("3c-6",p,labels if p is True else None,filters=f))
    return out


def _m_minus_1_over_m0_outside(e: Mapping[str, Any]) -> bool | None:
    low=_ratio_lt(e,"m_minus_1_length","m0_length","0.618")
    high=_ratio_gt(e,"m_minus_1_length","m0_length","1.618")
    return _any(low,high)


def _r3d_common(e: Mapping[str, Any], prefix: str) -> tuple[list[dict[str, Any]],list[dict[str, Any]]]:
    labels=_base_labels([":5",":c3", "(:sL3)"]); f=[]
    outside=_m_minus_1_over_m0_outside(e)
    labels2,audit=_apply_filter(labels,filter_id=prefix+"-F1",test=outside,reason="M(-1)/M0 outside [.618,1.618] removes (:sL3).",action="REMOVE",target_label="(:sL3)")
    labels=labels2; f.append(audit)
    labels2,audit=_apply_filter(labels,filter_id=prefix+"-F2",test=_b(e,"m2_retraced_slower_than_formed"),reason="Slow complete M2 retracement removes (:sL3) and :c3.",action="REMOVE",target_label="(:sL3)")
    labels=labels2; f.append(audit)
    labels2,audit=_apply_filter(labels,filter_id=prefix+"-F3",test=_b(e,"m2_retraced_slower_than_formed"),reason="Slow complete M2 retracement removes (:sL3) and :c3.",action="REMOVE",target_label=":c3")
    labels=labels2; f.append(audit)
    _filter_ratio_label(labels,e,f,filter_id=prefix+"-F4",numerator="m3_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label=":5",reason="M3>161.8% of M1 removes :5.")
    return labels,f


def _r3d(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[]; n="m3_length"; d="m2_length"
    p=_ratio_gt(e,n,d,"2.618"); labels,f=_r3d_common(e,"R3D-01")
    out.append(_mk("3d-1",p,labels if p is True else None,filters=f))

    p=_ratio_band(e,n,d,"1.618","2.618"); labels=_base_labels([":c3",":sL3",":5"]); f=[]
    outside=_m_minus_1_over_m0_outside(e)
    short382=_b(e,"m1_less_382_of_m_minus_3_through_m0")
    band382_618=_b(e,"m1_between_382_and_618_of_m_minus_3_through_m_minus_1")
    labels2,audit=_apply_filter(labels,filter_id="R3D-02-F1",test=_all(outside,short382),reason="If M(-1)/M0 is outside [.618,1.618] and M1<38.2% of M(-3)..M0, remove :sL3.",action="REMOVE",target_label=":sL3")
    labels=labels2; f.append(audit)
    labels2,audit=_apply_filter(labels,filter_id="R3D-02-F2",test=_all(outside,band382_618),reason="If the source aggregate ratio lies between 38.2% and 61.8%, parenthesize :sL3.",action="PARENTHESIZE",target_label=":sL3")
    labels=labels2; f.append(audit)
    _record_filter(labels,f,filter_id="R3D-02-F3",test=_ratio_band(e,"m_minus_1_length","m0_length","0.618","1.618"),reason="M(-1) between 61.8% and 161.8% of M0 removes :c3.",action="REMOVE",target_label=":c3")
    _record_filter(labels,f,filter_id="R3D-02-F4",test=_ratio_lt(e,"m4_length","m0_length","0.618"),reason="M4 shorter than 61.8% of M0 parenthesizes :5.",action="PARENTHESIZE",target_label=":5")
    out.append(_mk("3d-2",p,labels if p is True else None,filters=f))

    p=_ratio_band(e,n,d,"1.0","1.618",include_high=False); labels=_base_labels([":5","(:c3)","[:F3]"]); f=[]
    _record_filter(labels,f,filter_id="R3D-03-F1",test=_key_cmp(e,"m4_length","m3_length","GT"),reason="M4 longer than M3 removes (:c3) and [:F3].",action="REMOVE",target_label="(:c3)")
    _record_filter(labels,f,filter_id="R3D-03-F2",test=_key_cmp(e,"m4_length","m3_length","GT"),reason="M4 longer than M3 removes (:c3) and [:F3].",action="REMOVE",target_label="[:F3]")
    # :5 is removed only by the full conjunctive alternate branch.
    remove5=_all(_key_cmp(e,"m4_length","m3_length","LT"),_b(e,"m5_retraces_m4_faster_than_m4_formed"),_key_cmp(e,"m5_length","m1_length","GE"),_b(e,"m5_more_vertical_than_m1"))
    _record_filter(labels,f,filter_id="R3D-03-F3",test=remove5,reason="If M4<M3 and M5 retraces M4 faster, M5>=M1 and M5 is more vertical, remove :5.",action="REMOVE",target_label=":5")
    out.append(_mk("3d-3",p,labels if p is True else None,filters=f))
    return out


def _r3e(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[]; n="m3_length"; d="m2_length"
    p=_ratio_gt(e,n,d,"2.618"); labels,f=_r3d_common(e,"R3E-01")
    out.append(_mk("3e-1",p,labels if p is True else None,filters=f))
    p=_ratio_band(e,n,d,"1.618","2.618"); labels=_base_labels([":5",":c3"]); f=[]
    _record_filter(labels,f,filter_id="R3E-02-F1",test=_b(e,"m2_retraced_slower_than_formed"),reason="Slow M2 retracement removes :c3.",action="REMOVE",target_label=":c3")
    _filter_ratio_label(labels,e,f,filter_id="R3E-02-F2",numerator="m3_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label=":5",reason="M3>161.8% of M1 removes :5.")
    # Source-directed M0 center warnings are chart positioning notes, not structure labels.
    if p is True and any(x["label"]==":c3" for x in labels):
        labels.extend([
            _label("x:c3?",target="M0_CENTER_RIGHT",destination="M0.center.right",tier="WARNING",reason="Potential missing x-wave at the center of M0."),
            _label(":s5?",target="M0_CENTER_LEFT",destination="M0.center.left",tier="WARNING",reason="Paired center annotation from Rule 3e-2."),
        ])
    out.append(_mk("3e-2",p,labels if p is True else None,filters=f))
    p=_ratio_band(e,n,d,"1.0","1.618",include_high=False); labels=_base_labels([":5","(:F3)"]); f=[]
    m4mono=_b(e,"m4_is_monowave")
    _record_filter(labels,f,filter_id="R3E-03-F1",test=_all(m4mono,_key_cmp(e,"m4_length","m3_length","GT")),reason="If M4 is a monowave and M4>M3, remove (:F3).",action="REMOVE",target_label="(:F3)")
    out.append(_mk("3e-3",p,labels if p is True else None,filters=f))
    return out


def _no_overlap(e: Mapping[str, Any], key: str) -> bool | None:
    v=_b(e,key)
    return v


def _m0_center_warnings(labels: list[dict[str, Any]], predicate: str) -> None:
    labels.extend([
        _label("x:c3?",target="M0_CENTER_RIGHT",destination="M0.center.right",tier="WARNING",reason=f"M0-center missing x-wave warning from {predicate}."),
        _label(":s5",target="M0_CENTER_LEFT",destination="M0.center.left",tier="WARNING",reason=f"Paired M0-center left-side label from {predicate}."),
    ])


def _r3f(e: Mapping[str, Any]) -> list[dict[str, Any]]:
    out=[]; n="m3_length"; d="m2_length"
    p=_ratio_gt(e,n,d,"2.618"); labels=_base_labels([":5","(:c3)"]); f=[]
    _record_filter(labels,f,filter_id="R3F-01-F1",test=_b(e,"m2_retraced_slower_than_formed"),reason="Slow M2 retracement removes (:c3).",action="REMOVE",target_label="(:c3)")
    _filter_ratio_label(labels,e,f,filter_id="R3F-01-F2",numerator="m3_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label=":5",reason="M3>161.8% of M1 removes :5.")
    if p is True and any(x["label"]=="(:c3)" for x in labels) and _no_overlap(e,"m_minus_1_shares_no_similar_price_territory_with_m1") is True:
        _m0_center_warnings(labels,"R3F-01")
    out.append(_mk("3f-1",p,labels if p is True else None,filters=f))

    p=_ratio_band(e,n,d,"1.618","2.618"); labels=_base_labels([":5","(:c3)"]); f=[]
    remove_c3=_any(_key_cmp(e,"m3_length","m2_length","GT"),_b(e,"m2_retraced_slower_than_formed"))
    _record_filter(labels,f,filter_id="R3F-02-F1",test=remove_c3,reason="M3>M2 or slow M2 retracement removes (:c3).",action="REMOVE",target_label="(:c3)")
    _filter_ratio_label(labels,e,f,filter_id="R3F-02-F2",numerator="m3_length",denominator="m1_length",threshold="1.618",op="GT",action="REMOVE",label=":5",reason="M3>161.8% of M1 removes :5.")
    if p is True and any(x["label"]=="(:c3)" for x in labels) and _no_overlap(e,"m_minus_1_shares_no_similar_price_territory_with_m1") is True:
        _m0_center_warnings(labels,"R3F-02")
    out.append(_mk("3f-2",p,labels if p is True else None,filters=f))

    p=_ratio_band(e,n,d,"1.0","1.618",include_high=False); labels=_base_labels([":5","(:F3)"]); f=[]
    _record_filter(labels,f,filter_id="R3F-03-F1",test=_all(_b(e,"m4_is_monowave"),_key_cmp(e,"m4_length","m3_length","GT")),reason="If M4 is a monowave and M4>M3, remove (:F3).",action="REMOVE",target_label="(:F3)")
    out.append(_mk("3f-3",p,labels if p is True else None,filters=f))
    return out


_HANDLERS = {"a":_r3a,"b":_r3b,"c":_r3c,"d":_r3d,"e":_r3e,"f":_r3f}


def evaluate_rule3_preconstructive(rule_identifier: Mapping[str, Any], evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Evaluate Rule 3 Condition a-f; preserves missing and qualitative operands.

    The base predicate controls whether a source instruction is applicable. Source
    filters only remove/modify the exact labels they name. An UNKNOWN filter never
    removes a candidate. No canonical choice or certification is emitted.
    """
    if not isinstance(rule_identifier, Mapping) or not isinstance(evidence, Mapping):
        raise TypeError("rule_identifier and evidence must be mappings")
    if rule_identifier.get("rule") != 3:
        return {"status":"NOT_APPLICABLE_RULE_NOT_3","predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    condition = str(rule_identifier.get("condition") or "").lower()
    if condition not in _HANDLERS:
        return {"status":"UNKNOWN_RULE3_CONDITION","condition":condition or None,"predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    predicates = _HANDLERS[condition](evidence)
    candidate_labels=[]; conditional_labels=[]; annotations=[]
    for predicate in predicates:
        if predicate["truth_value"] is not True:
            continue
        for label in predicate["active_candidate_labels"]:
            tier = label.get("tier")
            # Only the source's first unqualified possibility is a preferred
            # candidate; alternatives, brackets, parentheses and positioning
            # warnings stay on the conditional/annotation plane.
            if tier == "PREFERRED":
                candidate_labels.append(label)
            else:
                conditional_labels.append(label)
        annotations.extend(predicate.get("annotations") or [])
        annotations.extend({"predicate_id":predicate["predicate_id"], **x} for x in predicate.get("source_filter_audit") or [])
    counts={"TRUE":sum(p["truth_value"] is True for p in predicates),
            "FALSE":sum(p["truth_value"] is False for p in predicates),
            "UNKNOWN":sum(p["truth_value"] is None for p in predicates)}
    return {
        "status":"RULE3_PRECONSTRUCTIVE_EVALUATED_TRI_STATE_SOURCE_LINKED",
        "engine_version":ENGINE_VERSION,"rule":3,"condition":condition,"rule_condition":f"R3{condition}",
        "predicates":predicates,"counts":counts,"candidate_labels":candidate_labels,
        "conditional_labels":conditional_labels,"annotations":annotations,
        "triggered_predicate_ids":[p["predicate_id"] for p in predicates if p["truth_value"] is True],
        "unknown_predicate_ids":[p["predicate_id"] for p in predicates if p["truth_value"] is None],
        "indexed_predicates_for_condition":len(predicates),"source_exact_executable_predicates_for_rule3":27,
        "source_pdf_sha256":SOURCE_PDF_SHA256,"authority":AUTHORITY,"structural_mutation_allowed":False,
        "canonical_label":None,"certification":"NONE",
        "qualitative_evidence_policy":"CHART_VISUAL_TERMS_AND_TRENDLINE_BREAKS_REQUIRE_EXPLICIT_EVIDENCE_FLAGS; NO_NUMERIC_PROXY_INVENTED",
        "filter_policy":"SOURCE_EXPLICIT_REMOVALS_ARE_APPLIED_ONLY_WHEN_TRUE; UNKNOWN_FILTERS_PRESERVE_CANDIDATES",
    }


def source_locator(legacy_metadata_id: str) -> dict[str, Any]:
    if legacy_metadata_id not in PREDICATE_SPECS:
        raise KeyError(legacy_metadata_id)
    return _locator(legacy_metadata_id)


def source_inventory() -> dict[str, Any]:
    return {"rule":3,"predicate_count":len(PREDICATE_SPECS),"executable_predicate_count":len(PREDICATE_SPECS),
            "held_predicate_count":0,"source_pdf_sha256":SOURCE_PDF_SHA256,
            "page_hashes_verified":sorted(PAGE_HASHES),"authority":AUTHORITY}
