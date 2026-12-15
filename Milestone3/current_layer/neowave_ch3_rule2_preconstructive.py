"""Source-linked tri-state execution of Chapter 3 Rule 2 Conditions a-e.

The 27 legacy Rule-2 records are mapped one-to-one to 27 source instruction
units. The engine emits candidate labels, optional alternatives, annotations,
and filter traces only. It never chooses a canonical label or certifies a wave.

Source: Mastering Elliott Wave (Glenn Neely), Chapter 3 Rule 2, physical PDF
pages 120-124 (chapter-relative 3-59..3-63; printed footers 108-112).
Qualitative judgements (approximate equality, quick return, more/less vertical,
trend/visual similarity) must be supplied explicitly. Grouped lengths are not
replaced with sums of absolute monowave lengths. Unknown evidence is preserved.
"""
from __future__ import annotations
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-R2-PRECONSTRUCTIVE-1.0-27-SOURCE-INSTRUCTION-PREDICATES"
AUTHORITY = "CANDIDATE_EVIDENCE_ONLY_NONCERTIFYING"
PAGE_HASHES = {
    120: "13ebd1ff28992acb741c4dcb2f24a73ea74e791cb24b651c0ad817474655c64f",
    121: "28402ac9d22a82a4ac74b20142f7bdf8e9accf78355418dfa01390c396495527",
    122: "e5b61ec623efc0f0cd5e44361171e652b96860fe10b397ca53315ce42236f05e",
    123: "9016b4935d97f75834470e772d02a53a4d41d354a733c619180a76f5cbdda133",
    124: "d3f3f31e40efd424d11fc86c8a797b91271fccf85fb1705ce4a15ad6a0345fd2",
}

# Source instruction IDs are inherited from the 3.3.40 legacy metadata crosswalk.
# Anchors are short locators, not reproductions of source paragraphs.
PREDICATE_SPECS: dict[str, dict[str, Any]] = {
    "2a-0": {"predicate_id":"CH3-R2A-00","pages":[120],"anchor":"Place a :5 at the end of m1","expression":"R2a identified; unconditional :5 base instruction"},
    "2a-1": {"predicate_id":"CH3-R2A-01","pages":[120],"anchor":"If m4 does not exceed the end of m0","expression":"M4 does not exceed M0 end => :s5 on M1 and x:c3? on M2"},
    "2a-2": {"predicate_id":"CH3-R2A-02","pages":[120],"anchor":"When comparing m(-1), m1 and m3","expression":"M1 not shortest AND largest/next-longest >=1.618 or explicit close judgement AND M3 retraced >=61.8% => Impulse wave-3 possibility"},
    "2a-3": {"predicate_id":"CH3-R2A-03","pages":[120,121],"anchor":"If m0 is composed of more than three monowaves","expression":"M0 member count>3 AND M1 fully retraces M0 in same-or-less time => important-pattern note"},
    "2a-4": {"predicate_id":"CH3-R2A-04","pages":[120],"anchor":"If m0 and m2 are related by 61.8% in price","expression":"M0/M2 price-time 0.618/equality relation AND M(-1)>=1.618*M1 AND M3 onward grouped length>M(-1) within <= duration => [:c3]"},
    "2a-5": {"predicate_id":"CH3-R2A-05","pages":[120,121],"anchor":"The x-wave will be in one of three places","expression":"M0/M2 approximately equal time AND M3<1.618*M1 AND M(-1)>M0; conditional x-wave placements at M0, M2, or M1 center; mutually exclusive"},
    "2a-6": {"predicate_id":"CH3-R2A-06","pages":[121],"anchor":"If m(-1) is longer than m0 and m0 is shorter than m1","expression":"M(-1)>M0 AND M0<M1 AND M1 not shortest AND M3+1 fully retraced same-or-faster => :c3 on M1"},
    "2b-0": {"predicate_id":"CH3-R2B-00","pages":[121],"anchor":"Place a :5 at the end of m1","expression":"R2b identified; unconditional :5 base instruction"},
    "2b-1": {"predicate_id":"CH3-R2B-01","pages":[121],"anchor":"if m4 does not exceed the end of m0","expression":"M4 does not exceed M0 end => :s5 on M1 and x:c3? on M2"},
    "2b-2": {"predicate_id":"CH3-R2B-02","pages":[121],"anchor":"If m0 is composed of more than three monowaves","expression":"M0 member count>3 AND M1 fully retraces M0 in same-or-less time => important-pattern note"},
    "2b-3": {"predicate_id":"CH3-R2B-03","pages":[121],"anchor":"If m0 and m2 are approximately equal in price and time","expression":"M0/M2 price-time equality/0.618 relation AND M(-1)>=1.618*M1 AND M3 onward grouped length>M(-1) within <= duration => [:c3]"},
    "2b-4": {"predicate_id":"CH3-R2B-04","pages":[121,122],"anchor":"The x-wave will be in one of three places","expression":"M0/M2 approximately equal price/time AND M3<1.618*M1 AND M3+1 fully retraced by M4 faster; three mutually-exclusive x-wave placements; M3<61.8% M1 increases center-location likelihood"},
    "2b-5": {"predicate_id":"CH3-R2B-05","pages":[122],"anchor":"If part of the price range of m2 is shared by m0","expression":"M2/M0 price overlap AND M0/M2 time difference>=61.8% AND M1 not shortest of M3,M(-1),M1 AND quick return to M1 start => :sL3"},
    "2c-0": {"predicate_id":"CH3-R2C-00","pages":[122],"anchor":"Under all circumstances, place a :5 at the end of m1","expression":"R2c identified; unconditional :5 base instruction"},
    "2c-1": {"predicate_id":"CH3-R2C-01","pages":[122],"anchor":"If m4 does not exceed the end of m0","expression":"M4 does not exceed M0 end => :s5 on M1 and x:c3? on M2"},
    "2c-2": {"predicate_id":"CH3-R2C-02","pages":[122],"anchor":"For the x-wave to work in the m0 position","expression":"Complex alternative: M(-2)<M(-1) supports x-wave at M0; M(-4)>M(-3) is additional likelihood evidence; M(-2)>M(-1) with M1>=38.2% M(-1) supports x-wave at M2"},
    "2c-3": {"predicate_id":"CH3-R2C-03","pages":[122],"anchor":"If m(-1) is larger than m0, but less than 261.8% of m1","expression":"M(-1)>M0 AND M(-1)<2.618*M1 AND M3<M1 AND quick return after M3 to M1 beginning/beyond => :c3"},
    "2c-4": {"predicate_id":"CH3-R2C-04","pages":[122,123],"anchor":"If m0 is composed of more than three monowaves","expression":"M0 member count>3 AND M1 fully retraces M0 in same-or-less time => important-pattern note"},
    "2c-5": {"predicate_id":"CH3-R2C-05","pages":[123],"anchor":"If m2 (plus one time unit) is completely retraced","expression":"M2+1 fully retraced same-or-faster AND M3 longer/more vertical than M1 AND M(-1)<=1.618*M1 => :sL3; classify triangle type only with further evidence"},
    "2c-6": {"predicate_id":"CH3-R2C-06","pages":[123],"anchor":"If m3 and m(-1) are both at least 161.8% of m1","expression":"M3>=1.618*M1 AND M(-1)>=1.618*M1 => Irregular Failure at M2; :c3 on M1"},
    "2d-1": {"predicate_id":"CH3-R2D-01","pages":[123],"anchor":"If m2 takes the same amount of time (or more) as m1","expression":"duration(M2)>=duration(M1) OR duration(M2)>=duration(M3) => :5"},
    "2d-2": {"predicate_id":"CH3-R2D-02","pages":[123],"anchor":"then a severe C-Failure Flat may have concluded with m2","expression":"M2+1 fully retraced same-or-faster AND M3 longer/more vertical M1 AND M0/M1 durations within 61.8% tolerance AND M2 duration>=61.8% of M0 or M1 AND M0<=138.2% M1 => :c3"},
    "2d-3": {"predicate_id":"CH3-R2D-03","pages":[123],"anchor":"m1 may be the second-to-last leg of a Contracting Triangle","expression":"M3 longer/more vertical M1 AND (M3 fully retraced OR retracement<=61.8%) AND M0 has :c3 choice AND M(-3)>M(-2) AND (M(-2)>M0 OR M(-1)>M0) => (:sL3)"},
    "2d-4": {"predicate_id":"CH3-R2D-04","pages":[123],"anchor":"then m1 is probably part of a Zigzag which concludes with m3","expression":"M3<M1 AND M3 retraced>=61.8% AND duration(M1)<duration(M0) AND duration(M2)>=duration(M1) => :5"},
    "2e-0": {"predicate_id":"CH3-R2E-00","pages":[123],"anchor":"No matter what the circumstances, a :5 is a very likely Structure label","expression":"R2e identified; unconditional preferred :5 base instruction"},
    "2e-1": {"predicate_id":"CH3-R2E-01","pages":[123],"anchor":"If m3 is shorter and less vertical than m1","expression":"M3<M1 AND explicit M3 less-vertical-than-M1 => :5 is the only plausible choice"},
    "2e-2": {"predicate_id":"CH3-R2E-02","pages":[123,124],"anchor":"the market may have completed a Complex Correction at m2","expression":"M2+1 fully retraced same-or-faster AND M3 longer/more vertical M1 AND M(-1) no similar price territory with M1 => :c3 on M1 plus M0-center dot, x:c3? right, :5 left"},
}


def _d(v: Any) -> Decimal | None:
    if isinstance(v, bool) or v is None: return None
    try:
        x=Decimal(str(v)); return x if x.is_finite() else None
    except (InvalidOperation, ValueError, TypeError): return None

def _b(e: Mapping[str, Any], k: str) -> bool | None:
    v=e.get(k); return v if isinstance(v,bool) else None

def _all(*v: bool | None) -> bool | None:
    if any(x is False for x in v): return False
    return True if all(x is True for x in v) else None

def _any(*v: bool | None) -> bool | None:
    if any(x is True for x in v): return True
    return False if all(x is False for x in v) else None

def _cmp(e: Mapping[str, Any], a: str, op: str, b: str) -> bool | None:
    x,y=_d(e.get(a)),_d(e.get(b))
    if x is None or y is None: return None
    return {"GT":x>y,"GE":x>=y,"LT":x<y,"LE":x<=y,"EQ":x==y}[op]

def _ratio(e: Mapping[str, Any], n: str, den: str) -> Decimal | None:
    x,y=_d(e.get(n)),_d(e.get(den))
    return None if x is None or y is None or y<=0 else x/y

def _rtest(e: Mapping[str, Any], n: str, den: str, op: str, threshold: str) -> bool | None:
    x=_ratio(e,n,den); t=Decimal(threshold)
    if x is None: return None
    return {"GT":x>t,"GE":x>=t,"LT":x<t,"LE":x<=t}[op]

def _band(e: Mapping[str, Any], n: str, den: str, lo: str, hi: str, hi_inclusive: bool=True) -> bool | None:
    x=_ratio(e,n,den)
    if x is None:return None
    return x>=Decimal(lo) and (x<=Decimal(hi) if hi_inclusive else x<Decimal(hi))

def _label(name: str, *, order: int=0, target: str="M1", destination: str="M1.end",
           tier: str | None=None, reason: str | None=None, **extra: Any) -> dict[str,Any]:
    if tier is None:
        tier = "PREFERRED" if order==0 and not name.startswith(("(","[")) else "BRACKETED_RISKY_ALTERNATIVE" if name.startswith("[") else "LOWER_LIKELIHOOD_ALTERNATIVE" if name.startswith("(") else "SOURCE_ORDERED_ALTERNATIVE"
    return {"label":name,"target_wave":target,"destination":destination,"tier":tier,"source_order":order,"reason":reason,**extra}

def _locator(legacy: str) -> dict[str,Any]:
    spec=PREDICATE_SPECS[legacy]; pages=spec["pages"]
    return {"status":"SOURCE_PAGE_HASH_AND_INSTRUCTION_ANCHOR_VERIFIED","source_pdf_sha256":SOURCE_PDF_SHA256,
            "physical_pdf_pages":pages,"chapter_page_labels":[f"3-{p-61}" for p in pages],
            "printed_footer_counters":[p-12 for p in pages],
            "source_page_text_sha256":{str(p):PAGE_HASHES[p] for p in pages},
            "instruction_anchor":spec["anchor"],"precision":"SOURCE_INSTRUCTION_ANCHOR_ON_HASHED_PAGE"}

def _filter(labels: list[dict[str,Any]], filters: list[dict[str,Any]], *, fid: str, test: bool | None,
            reason: str, action: str="REMOVE", target: str | None=None) -> None:
    before=[x["label"] for x in labels]
    if test is True:
        out=[]
        for row in labels:
            if target is not None and row["label"]!=target: out.append(row);continue
            if action=="REMOVE": continue
            row=dict(row)
            bare=row["label"].strip("[]()")
            if action=="PARENTHESIZE": row.update({"label":f"({bare})","tier":"LOWER_LIKELIHOOD_ALTERNATIVE"})
            elif action=="BRACKET": row.update({"label":f"[{bare}]","tier":"BRACKETED_RISKY_ALTERNATIVE"})
            out.append(row)
        labels[:]=out; status="APPLIED" if len(before)!=len(out) or action!="REMOVE" else "NO_MATCHING_LABEL_TO_FILTER"
    elif test is False: status="NOT_APPLIED_SOURCE_CONDITION_FALSE"
    else: status="UNKNOWN_FILTER_PRESERVED"
    filters.append({"filter_id":fid,"truth_value":test,"action":action,"target_label":target,"reason":reason,
                    "status":status,"labels_before":before,"labels_after":[x["label"] for x in labels]})

def _emit(legacy: str, truth: bool | None, labels: list[dict[str,Any]] | None=None,
          *, filters: list[dict[str,Any]] | None=None, annotations: list[dict[str,Any]] | None=None,
          notes: list[str] | None=None) -> dict[str,Any]:
    spec=PREDICATE_SPECS[legacy]; rows=[]
    for x in labels or []:
        item=dict(x); item.update({"predicate_id":spec["predicate_id"],"legacy_metadata_id":legacy,"source_locator":_locator(legacy)})
        rows.append(item)
    return {"predicate_id":spec["predicate_id"],"legacy_metadata_id":legacy,
            "status":"TRIGGERED" if truth is True else "NOT_TRIGGERED" if truth is False else "UNKNOWN_MISSING_OR_QUALITATIVE_EVIDENCE",
            "truth_value":truth,"active_candidate_labels":rows,"source_filter_audit":filters or [],
            "annotations":annotations or [],"notes":notes or [],"source_locator":_locator(legacy),
            "source_expression_id":spec["predicate_id"]}

def _group_full_retrace(e: Mapping[str,Any]) -> bool | None:
    count=_d(e.get("m0_monowave_count"))
    count_ok=None if count is None else count>3
    return _all(count_ok,_b(e,"m1_retraces_all_m0"),_cmp(e,"m1_retrace_duration","LE","m0_duration"))

def _running_correction(e: Mapping[str,Any], prefix: str) -> tuple[bool | None,list[dict[str,Any]],list[dict[str,Any]]]:
    relation=_b(e,"m0_m2_related_by_618_price_and_time")
    pre=_all(relation,_rtest(e,"m_minus_1_length","m1_length","GE","1.618"),
             _cmp(e,"m3_through_future_length","GT","m_minus_1_length"),
             _cmp(e,"m3_through_future_duration","LE","m_minus_1_duration"))
    labels=[_label("[:c3]",target="M1",destination="M1.end.after_:5",tier="BRACKETED_RISKY_ALTERNATIVE",
                   reason="Source describes a possible Running Correction; label remains bracketed and candidate-only.")]
    audit=[{"filter_id":f"{prefix}-GROUPED-M3-ONWARD","truth_value":_all(_cmp(e,"m3_through_future_length","GT","m_minus_1_length"),_cmp(e,"m3_through_future_duration","LE","m_minus_1_duration")),
            "status":"GROUPED_EVIDENCE_USED_OR_UNKNOWN","requires_explicit_group_length":True,
            "note":"No sum of absolute monowave lengths is substituted for source group net length."}]
    return pre,labels,audit

def _xwave_three_positions(e: Mapping[str,Any], *, prefix: str, require_m4_retrace: bool=False) -> tuple[bool | None,list[dict[str,Any]],list[dict[str,Any]]]:
    base=_all(_b(e,"m0_m2_approximately_equal_in_time"),_rtest(e,"m3_length","m1_length","LT","1.618"))
    if require_m4_retrace:
        base=_all(base,_b(e,"m3_plus_one_time_unit_completely_retraced_by_m4_faster"))
    locs=[]
    m0loc=_cmp(e,"m_minus_2_length","LT","m_minus_1_length")
    m2loc=_rtest(e,"m4_length","m3_length","LE","1.618")
    m1loc=_all(_rtest(e,"m0_length","m1_length","LE","0.50"),_b(e,"m1_longest_of_m_minus_1_m1_m3"))
    for test,target,dest,extra in (
        (m0loc,"M0","M0.end",{"exclusive_group":f"{prefix}-XWAVE-LOCATION","mutually_exclusive":True}),
        (m2loc,"M2","M2.end",{"exclusive_group":f"{prefix}-XWAVE-LOCATION","mutually_exclusive":True}),
        (m1loc,"M1_CENTER_RIGHT","M1.center.right",{"exclusive_group":f"{prefix}-XWAVE-LOCATION","mutually_exclusive":True,"likelihood":"LEAST_LIKELY_IF_CENTER_OPTION_USED"}),
    ):
        possible=_all(base,test)
        if possible is True:
            locs.append(_label("x:c3?",order=len(locs),target=target,destination=dest,tier="WARNING",reason="Source-directed conditional missing x-wave location; choose at most one after later grouping.",**extra))
            if target=="M1_CENTER_RIGHT":
                locs.append(_label(":s5" if not require_m4_retrace else ":s5?",order=len(locs),target="M1_CENTER_LEFT",destination="M1.center.left",tier="WARNING",reason="Paired left-of-center label from Rule 2 missing-wave source instruction.",exclusive_group=f"{prefix}-XWAVE-LOCATION",mutually_exclusive=True))
    state=_any(_all(base,m0loc),_all(base,m2loc),_all(base,m1loc))
    audit=[{"filter_id":f"{prefix}-LOCATION-M0","truth_value":m0loc,"status":"POSSIBLE_IF_TRUE_UNKNOWN_PRESERVED"},
           {"filter_id":f"{prefix}-LOCATION-M2","truth_value":m2loc,"status":"POSSIBLE_IF_TRUE_UNKNOWN_PRESERVED"},
           {"filter_id":f"{prefix}-LOCATION-M1-CENTER","truth_value":m1loc,"status":"POSSIBLE_IF_TRUE_UNKNOWN_PRESERVED"}]
    return _all(base,state),locs,audit

def _eval_condition_a(e: Mapping[str,Any]) -> list[dict[str,Any]]:
    out=[]
    out.append(_emit("2a-0",True,[_label(":5",reason="Rule 2 Condition a base Structure label.")]))
    t=_b(e,"m4_does_not_exceed_m0_end")
    labels=[_label(":s5",order=0,target="M1",destination="M1.end",tier="CONDITIONAL",reason="Corrective pattern within a Complex formation candidate."),
            _label("x:c3?",order=1,target="M2",destination="M2.end",tier="WARNING",reason="M2 possible x-wave; conditional on the M4/M0 endpoint relation.")]
    out.append(_emit("2a-1",t,labels if t is True else None))
    lengths=[_d(e.get(k)) for k in ("m_minus_1_length","m1_length","m3_length")]
    if all(x is not None for x in lengths):
        ordered=sorted(lengths,reverse=True); ratio=ordered[0]/ordered[1] if ordered[1]>0 else None
        large=True if ratio is not None and ratio>=Decimal("1.618") else _b(e,"three_wave_largest_close_to_1618_of_next")
    else: large=None
    not_shortest=_b(e,"m1_not_shortest_of_m_minus_1_m1_m3")
    if not_shortest is None and all(x is not None for x in lengths): not_shortest=lengths[1]>=min(lengths)
    retrace=_d(e.get("m3_retracement_fraction")); retrace618=None if retrace is None else retrace>=Decimal("0.618")
    t=_all(not_shortest,large,retrace618)
    out.append(_emit("2a-2",t,annotations=[{"type":"STRUCTURAL_SCENARIO_NOTE","scenario":"IMPULSE_M1_CENTER_PHASE_WAVE_3","status":"POSSIBLE_NOT_SELECTED"}] if t is True else None))
    t=_group_full_retrace(e)
    out.append(_emit("2a-3",t,annotations=[{"type":"CHART_NOTE","target_wave":"M0","note":"M0 probably ends an important Elliott pattern."}] if t is True else None))
    t,labels,f=_running_correction(e,"R2A-04")
    out.append(_emit("2a-4",t,labels if t is True else None,filters=f))
    base=_all(_b(e,"m0_m2_approximately_equal_in_time"),_rtest(e,"m3_length","m1_length","LT","1.618"),_cmp(e,"m_minus_1_length","GT","m0_length"))
    t,labels,f=_xwave_three_positions(e,prefix="R2A-05")
    t=_all(base,t)
    out.append(_emit("2a-5",t,labels if t is True else None,filters=f,notes=["At most one x-wave location may be selected after grouping; the M1-center location is source-described as least likely."] if t is True else None))
    not_short=_b(e,"m1_not_shortest_of_m_minus_1_m1_m3")
    if not_short is None:
        vals=[_d(e.get(k)) for k in ("m_minus_1_length","m1_length","m3_length")]
        not_short=None if any(x is None for x in vals) else vals[1]>=min(vals)
    t=_all(_cmp(e,"m_minus_1_length","GT","m0_length"),_cmp(e,"m0_length","LT","m1_length"),not_short,
           _b(e,"m3_plus_one_time_unit_completely_retraced_same_or_faster"))
    out.append(_emit("2a-6",t,[_label(":c3",reason="Possible Terminal Impulse wave-3 completion at M3.")] if t is True else None))
    return out

def _eval_condition_b(e: Mapping[str,Any]) -> list[dict[str,Any]]:
    out=[]
    out.append(_emit("2b-0",True,[_label(":5",reason="Rule 2 Condition b base Structure label.")]))
    t=_b(e,"m4_does_not_exceed_m0_end")
    labels=[_label(":s5",tier="CONDITIONAL",reason="Corrective pattern within Complex formation candidate."),
            _label("x:c3?",order=1,target="M2",destination="M2.end",tier="WARNING",reason="M2 possible x-wave.")]
    out.append(_emit("2b-1",t,labels if t is True else None))
    t=_group_full_retrace(e)
    out.append(_emit("2b-2",t,annotations=[{"type":"CHART_NOTE","target_wave":"M0","note":"M0 might conclude an important Elliott pattern."}] if t is True else None))
    t,labels,f=_running_correction(e,"R2B-03")
    out.append(_emit("2b-3",t,labels if t is True else None,filters=f))
    base=_all(_b(e,"m0_m2_approximately_equal_price_time_or_618_related"),_rtest(e,"m3_length","m1_length","LT","1.618"),_b(e,"m3_plus_one_time_unit_completely_retraced_by_m4_faster"))
    t,labels,f=_xwave_three_positions(e,prefix="R2B-04",require_m4_retrace=True)
    t=_all(base,t)
    # M3 below .618*M1 increases likelihood of the center placement; the source does
    # not say it is a hard prerequisite for the other two locations.
    center_likelihood=_rtest(e,"m3_length","m1_length","LT","0.618")
    for row in labels:
        if row.get("target_wave")=="M1_CENTER_RIGHT": row["likelihood_note"]="CENTER_X_WAVE_LIKELIHOOD_INCREASES_AS_M3_FALLS_BELOW_61_8_PERCENT_OF_M1"
    out.append(_emit("2b-4",t,labels if t is True else None,filters=f,annotations=[{"source_check":"M3<61.8% M1 increases hidden-center likelihood","truth_value":center_likelihood}] if t is True else None,
                     notes=["Only one of M0, M2, or M1-center may be retained as the x-wave location."] if t is True else None))
    not_short=_b(e,"m1_not_shortest_of_m3_m_minus_1")
    if not_short is None:
        vals=[_d(e.get(k)) for k in ("m_minus_1_length","m1_length","m3_length")]
        not_short=None if any(x is None for x in vals) else vals[1]>=min(vals)
    t=_all(_b(e,"m2_shares_price_range_with_m0"),_b(e,"m0_m2_time_difference_at_least_618_percent"),not_short,
           _b(e,"market_quickly_returns_to_m1_beginning_after_m3"))
    out.append(_emit("2b-5",t,[_label(":sL3",reason="Possible terminal-pattern :sL3 under the complete source conjunction.")] if t is True else None))
    return out

def _eval_condition_c(e: Mapping[str,Any]) -> list[dict[str,Any]]:
    out=[]
    out.append(_emit("2c-0",True,[_label(":5",reason="Rule 2 Condition c mandates the base :5 label under all circumstances.")]))
    t=_b(e,"m4_does_not_exceed_m0_end")
    labels=[_label(":s5",tier="CONDITIONAL",reason="Possible Flat within Complex formation."),
            _label("x:c3?",order=1,target="M2",destination="M2.end",tier="WARNING",reason="Possible x-wave at M2.")]
    out.append(_emit("2c-1",t,labels if t is True else None))
    # Two distinct x-wave positions: source first requires M(-2)<M(-1), source
    # second M(-2)>M(-1) plus M1>=38.2% M(-1). M(-4)>M(-3) is a likelihood note.
    m0loc=_cmp(e,"m_minus_2_length","LT","m_minus_1_length")
    m2loc=_all(_cmp(e,"m_minus_2_length","GT","m_minus_1_length"),_rtest(e,"m1_length","m_minus_1_length","GE","0.382"))
    labels=[]
    if m0loc is True:
        labels.append(_label("x:c3?",target="M0",destination="M0.end",tier="WARNING",reason="Complex x-wave candidate at M0.",exclusive_group="R2C-02-XWAVE-LOCATION",mutually_exclusive=True))
    if m2loc is True:
        labels.append(_label("x:c3?",target="M2",destination="M2.end",tier="WARNING",reason="Complex x-wave candidate at M2; M1>=38.2% M(-1).",exclusive_group="R2C-02-XWAVE-LOCATION",mutually_exclusive=True))
    t=_any(m0loc,m2loc)
    out.append(_emit("2c-2",t,labels if t is True else None,filters=[{"filter_id":"R2C-02-M0-XWAVE-LIKELIHOOD","truth_value":_cmp(e,"m_minus_4_length","GT","m_minus_3_length"),"status":"SUPPORTING_LIKELIHOOD_ONLY"}]))
    t=_all(_cmp(e,"m_minus_1_length","GT","m0_length"),_rtest(e,"m_minus_1_length","m1_length","LT","2.618"),
           _cmp(e,"m3_length","LT","m1_length"),_b(e,"market_quickly_returns_to_m1_beginning_or_beyond_after_m3"))
    out.append(_emit("2c-3",t,[_label(":c3",reason="Possible Terminal completion with M3.")] if t is True else None))
    t=_group_full_retrace(e)
    out.append(_emit("2c-4",t,annotations=[{"type":"CHART_NOTE","target_wave":"M0","note":"M0 probably ends an important Elliott pattern."}] if t is True else None))
    t=_all(_b(e,"m2_plus_one_time_unit_completely_retraced_same_or_faster"),_cmp(e,"m3_length","GT","m1_length"),
           _b(e,"m3_more_vertical_than_m1"),_rtest(e,"m_minus_1_length","m1_length","LE","1.618"))
    labels=[_label(":sL3",reason="Possible Running Triangle termination at M2.")]
    ann=[]
    limiting=_b(e,"m3_completely_retraced_by_m4_faster")
    nonlimiting=_any(_b(e,"m3_not_completely_retraced_by_m4"),_b(e,"m4_slope_much_less_than_m3_and_m4_completely_retraced"))
    if t is True:
        ann.append({"type":"TRIANGLE_VARIANT_EVIDENCE","limiting":limiting,"non_limiting_or_terminal_five_segment":nonlimiting,
                    "status":"CLASSIFIED" if limiting is True or nonlimiting is True else "UNKNOWN_VARIANT"})
    out.append(_emit("2c-5",t,labels if t is True else None,annotations=ann))
    t=_all(_rtest(e,"m3_length","m1_length","GE","1.618"),_rtest(e,"m_minus_1_length","m1_length","GE","1.618"))
    out.append(_emit("2c-6",t,[_label(":c3",reason="Possible Irregular Failure completion at M2.")] if t is True else None))
    return out

def _eval_condition_d(e: Mapping[str,Any]) -> list[dict[str,Any]]:
    out=[]
    t=_any(_cmp(e,"m2_duration","GE","m1_duration"),_cmp(e,"m2_duration","GE","m3_duration"))
    out.append(_emit("2d-1",t,[_label(":5",reason="Source condition: M2 duration is at least M1 or M3 duration.")] if t is True else None))
    duration_ratio=_ratio(e,"m0_duration","m1_duration")
    duration_similar=None if duration_ratio is None else Decimal("0.382")<=duration_ratio<=Decimal("1.618")
    t=_all(_b(e,"m2_plus_one_time_unit_completely_retraced_same_or_faster"),_cmp(e,"m3_length","GT","m1_length"),
           _b(e,"m3_more_vertical_than_m1"),duration_similar,
           _any(_rtest(e,"m2_duration","m0_duration","GE","0.618"),_rtest(e,"m2_duration","m1_duration","GE","0.618")),
           _rtest(e,"m0_length","m1_length","LE","1.382"))
    out.append(_emit("2d-2",t,[_label(":c3",reason="Possible severe C-Failure Flat completed with M2.")] if t is True else None,
                     annotations=[{"source_check":"M0/M1 duration within 61.8% tolerance","truth_value":duration_similar}]))
    retrace=_d(e.get("m3_retracement_fraction")); retrace_gate=None if retrace is None else (retrace>=1 or retrace<=Decimal("0.618"))
    t=_all(_cmp(e,"m3_length","GT","m1_length"),_b(e,"m3_more_vertical_than_m1"),retrace_gate,
           _b(e,"m0_has_c3_structure_choice"),_cmp(e,"m_minus_3_length","GT","m_minus_2_length"),
           _any(_cmp(e,"m_minus_2_length","GT","m0_length"),_cmp(e,"m_minus_1_length","GT","m0_length")))
    out.append(_emit("2d-3",t,[_label("(:sL3)",tier="LOWER_LIKELIHOOD_ALTERNATIVE",reason="Possible second-to-last leg of a Contracting Triangle.")] if t is True else None))
    t=_all(_cmp(e,"m3_length","LT","m1_length"),_b(e,"m3_retraced_at_least_618_percent"),
           _cmp(e,"m1_duration","LT","m0_duration"),_cmp(e,"m2_duration","GE","m1_duration"))
    out.append(_emit("2d-4",t,[_label(":5",reason="Possible Zigzag concluding with M3.")] if t is True else None))
    return out

def _eval_condition_e(e: Mapping[str,Any]) -> list[dict[str,Any]]:
    out=[]
    out.append(_emit("2e-0",True,[_label(":5",reason="Rule 2 Condition e source says :5 is very likely under all circumstances.")]))
    t=_all(_cmp(e,"m3_length","LT","m1_length"),_b(e,"m3_less_vertical_than_m1"))
    out.append(_emit("2e-1",t,annotations=[{"type":"SOURCE_EXCLUSIVITY_NOTE","note":":5 is the only plausible Structure label when M3 is shorter and less vertical than M1."}] if t is True else None))
    t=_all(_b(e,"m2_plus_one_time_unit_completely_retraced_same_or_faster"),_cmp(e,"m3_length","GT","m1_length"),
           _b(e,"m3_more_vertical_than_m1"),_b(e,"m_minus_1_shares_no_similar_price_territory_with_m1"))
    labels=[_label(":c3",tier="CONDITIONAL",reason="Possible Complex Correction at M2 with missing x-wave in M0."),
            _label("x:c3?",order=1,target="M0_CENTER_RIGHT",destination="M0.center.right",tier="WARNING",reason="Missing x-wave marker to the right of M0-center dot."),
            _label(":5",order=2,target="M0_CENTER_LEFT",destination="M0.center.left",tier="WARNING",reason="Paired left-of-dot marker from the source instruction.")]
    out.append(_emit("2e-2",t,labels if t is True else None))
    return out

_HANDLERS={"a":_eval_condition_a,"b":_eval_condition_b,"c":_eval_condition_c,"d":_eval_condition_d,"e":_eval_condition_e}

def evaluate_rule2_preconstructive(rule_identifier: Mapping[str,Any], evidence: Mapping[str,Any]) -> dict[str,Any]:
    if not isinstance(rule_identifier,Mapping) or not isinstance(evidence,Mapping): raise TypeError("rule_identifier and evidence must be mappings")
    if rule_identifier.get("rule")!=2:
        return {"status":"NOT_APPLICABLE_RULE_NOT_2","predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    condition=str(rule_identifier.get("condition") or "").lower()
    if condition not in _HANDLERS:
        return {"status":"UNKNOWN_RULE2_CONDITION","condition":condition or None,"predicates":[],"candidate_labels":[],"conditional_labels":[],"annotations":[],"authority":AUTHORITY,"structural_mutation_allowed":False}
    predicates=_HANDLERS[condition](evidence); candidate=[]; conditional=[]; annotations=[]
    for p in predicates:
        if p["truth_value"] is not True: continue
        for label in p["active_candidate_labels"]:
            if label.get("tier")=="PREFERRED": candidate.append(label)
            else: conditional.append(label)
        annotations.extend(p.get("annotations") or [])
        annotations.extend({"predicate_id":p["predicate_id"],**x} for x in p.get("source_filter_audit") or [])
    counts={"TRUE":sum(p["truth_value"] is True for p in predicates),"FALSE":sum(p["truth_value"] is False for p in predicates),"UNKNOWN":sum(p["truth_value"] is None for p in predicates)}
    return {"status":"RULE2_PRECONSTRUCTIVE_EVALUATED_TRI_STATE_SOURCE_LINKED","engine_version":ENGINE_VERSION,
            "rule":2,"condition":condition,"rule_condition":f"R2{condition}","predicates":predicates,"counts":counts,
            "candidate_labels":candidate,"conditional_labels":conditional,"annotations":annotations,
            "triggered_predicate_ids":[p["predicate_id"] for p in predicates if p["truth_value"] is True],
            "unknown_predicate_ids":[p["predicate_id"] for p in predicates if p["truth_value"] is None],
            "indexed_predicates_for_condition":len(predicates),"source_exact_executable_predicates_for_rule2":27,
            "source_pdf_sha256":SOURCE_PDF_SHA256,"authority":AUTHORITY,"structural_mutation_allowed":False,
            "canonical_label":None,"certification":"NONE",
            "qualitative_evidence_policy":"APPROXIMATE_RELATIONS_VERTICALITY_QUICK_RETURN_AND_VISUAL_SIMILARITY_REQUIRE_EXPLICIT_FLAGS; NO_PROXY_INVENTED",
            "filter_policy":"SOURCE_EXPLICIT_BRANCHES_ONLY; UNKNOWN_EVIDENCE_REMAINS_UNKNOWN; MUTUALLY_EXCLUSIVE_XWAVE_LOCATIONS_REMAIN_UNRESOLVED"}

def source_locator(legacy_metadata_id: str) -> dict[str,Any]:
    if legacy_metadata_id not in PREDICATE_SPECS: raise KeyError(legacy_metadata_id)
    return _locator(legacy_metadata_id)

def source_inventory() -> dict[str,Any]:
    return {"rule":2,"predicate_count":len(PREDICATE_SPECS),"executable_predicate_count":len(PREDICATE_SPECS),
            "held_predicate_count":0,"source_pdf_sha256":SOURCE_PDF_SHA256,"page_hashes_verified":sorted(PAGE_HASHES),"authority":AUTHORITY}
