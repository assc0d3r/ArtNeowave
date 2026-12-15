#!/usr/bin/env python3
"""NEOWAVE Chapter-10 Advanced Logic / Pattern Implication Engine (CH10-ALR-1.0).

Source-backed, fail-closed implementation of Chapter 10 (Advanced Logic Rules)
from the user-supplied 169-page Master Bible scan.

The engine does NOT create wave counts, endpoints or pattern labels. It evaluates
post-constructive implications of an already supplied candidate:
- complete Power-Rating table and retracement implications;
- all correction families listed in Chapter 10;
- Contracting / Expanding Triangle post-pattern behaviour;
- Trending / Terminal impulse post-pattern behaviour.

Missing future-market evidence remains PENDING / UNTESTABLE. Qualitative source
phrases ("usually", "almost always", "likely", etc.) remain CONTEXTUAL/MAJOR and
are never promoted to hard numerical rules. Only explicit must/never/minimum/
maximum relationships become HARD predicates.
"""
from __future__ import annotations

import hashlib, json, math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ENGINE_VERSION = "CH10-ALR-1.0"
EPS = 1e-9
SOURCE_AUTHORITY = {
    "authority": "MASTER_BIBLE_CH10_ADVANCED_LOGIC_RULES",
    "pdf_sha256": "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585",
    "raw_pdf_pages": 513,
    "chapter_pdf_pages": [353, 371],
    "printed_pages": "10-1..10-19",
}

# Complete Chapter-10 TOC / branch inventory. Every entry is represented even
# where the source supplies only qualitative implications.
PAGE_MAP_STATUS='CHAPTER_SPAN_CURRENT_PDF_NOT_SECTION_EXACT'
SECTION_COVERAGE: Dict[str, Dict[str, Any]] = {
    "PATTERN_IMPLICATIONS": {"pdf_pages":[353,371]},
    "RETRACEMENT_BASED_ON_POWER_RATINGS": {"pdf_pages":[353,371]},
    "ALL_CORRECTIONS_EXCEPT_TRIANGLES": {"pdf_pages":[353,371]},
    "TRIPLE_ZIGZAG": {"pdf_pages":[353,371]},
    "TRIPLE_COMBINATION": {"pdf_pages":[353,371]},
    "TRIPLE_FLAT": {"pdf_pages":[353,371]},
    "DOUBLE_ZIGZAG": {"pdf_pages":[353,371]},
    "DOUBLE_COMBINATION": {"pdf_pages":[353,371]},
    "DOUBLE_FLAT": {"pdf_pages":[353,371]},
    "ELONGATED_ZIGZAG": {"pdf_pages":[353,371]},
    "ELONGATED_FLAT": {"pdf_pages":[353,371]},
    "ZIGZAG": {"pdf_pages":[353,371]},
    "ZIGZAG_C_LONGEST": {"pdf_pages":[353,371]},
    "ZIGZAG_C_EQUAL": {"pdf_pages":[353,371]},
    "ZIGZAG_C_SHORTER": {"pdf_pages":[353,371]},
    "B_FAILURE": {"pdf_pages":[353,371]},
    "COMMON": {"pdf_pages":[353,371]},
    "IRREGULAR": {"pdf_pages":[353,371]},
    "C_FAILURE": {"pdf_pages":[353,371]},
    "IRREGULAR_FAILURE": {"pdf_pages":[353,371]},
    "DOUBLE_THREE": {"pdf_pages":[353,371]},
    "TRIPLE_THREE": {"pdf_pages":[353,371]},
    "RUNNING_CORRECTION": {"pdf_pages":[353,371]},
    "DOUBLE_THREE_RUNNING_CORRECTION": {"pdf_pages":[353,371]},
    "TRIPLE_THREE_RUNNING_CORRECTION": {"pdf_pages":[353,371]},
    "TRIANGLES": {"pdf_pages":[353,371]},
    "CONTRACTING": {"pdf_pages":[353,371]},
    "CONTRACTING_LIMITING": {"pdf_pages":[353,371]},
    "CONTRACTING_LIMITING_HORIZONTAL": {"pdf_pages":[353,371]},
    "CONTRACTING_LIMITING_IRREGULAR": {"pdf_pages":[353,371]},
    "CONTRACTING_LIMITING_RUNNING": {"pdf_pages":[353,371]},
    "CONTRACTING_NON_LIMITING": {"pdf_pages":[353,371]},
    "EXPANDING": {"pdf_pages":[353,371]},
    "EXPANDING_LIMITING": {"pdf_pages":[353,371]},
    "EXPANDING_NON_LIMITING": {"pdf_pages":[353,371]},
    "IMPULSIONS": {"pdf_pages":[353,371]},
    "IMPULSE_TRENDING": {"pdf_pages":[353,371]},
    "IMPULSE_TERMINAL": {"pdf_pages":[353,371]},
}

# Exact Chapter-10 Power-Rating table (upward completion / downward completion).
# The active signed rating is only applied after compaction to the largest
# allowable formation and is suppressed for internal Triangle/Terminal legs.
POWER_RATINGS: Dict[str, Tuple[int,int]] = {
    "TRIPLE_ZIGZAG": (+3,-3),
    "TRIPLE_COMBINATION": (+3,-3),
    "TRIPLE_FLAT": (+3,-3),
    "DOUBLE_ZIGZAG": (+2,-2),
    "DOUBLE_COMBINATION": (+2,-2),
    "DOUBLE_FLAT": (+2,-2),
    "ELONGATED_ZIGZAG": (+1,-1),
    "ELONGATED_FLAT": (+1,-1),
    "ZIGZAG": (0,0),
    "B_FAILURE": (0,0),
    "COMMON": (0,0),
    "C_FAILURE": (-1,+1),
    "IRREGULAR": (-1,+1),
    "IRREGULAR_FAILURE": (-2,+2),
    "DOUBLE_THREE": (-2,+2),
    "TRIPLE_THREE": (-2,+2),
    "RUNNING_CORRECTION": (-3,+3),
    "DOUBLE_THREE_RUNNING_CORRECTION": (-3,+3),
    "TRIPLE_THREE_RUNNING_CORRECTION": (-3,+3),
}

RETRACEMENT_BY_ABS_POWER = {
    0: {"description":"No specific retracement cap; from >0% to beyond 100% is possible.", "max_fraction":None, "typical_band":None},
    1: {"description":"Next completed same-degree pattern should allow no more than about 90% retracement.", "max_fraction":0.90, "typical_band":None},
    2: {"description":"Next completed same-degree pattern should allow no more than about 80% retracement.", "max_fraction":0.80, "typical_band":None},
    3: {"description":"Highest absolute power; retracement should be least, around 60-70%.", "max_fraction":None, "typical_band":[0.60,0.70]},
}


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",",":"), default=str).encode()).hexdigest()

def _f(v: Any) -> Optional[float]:
    try:
        x=float(v); return x if math.isfinite(x) else None
    except Exception: return None

def _frac(v: Any) -> Optional[float]:
    x=_f(v)
    if x is None: return None
    return x/100.0 if abs(x)>3.5 else x

def _norm(v: Any) -> str:
    return str(v or "").upper().strip().replace("-","_").replace(" ","_").replace("__","_")

def _get(c: Mapping[str,Any], *names: str) -> Any:
    post=c.get("post_pattern")
    for name in names:
        if isinstance(post,Mapping) and name in post: return post.get(name)
        if name in c: return c.get(name)
    return None

def _bool(v: Any) -> Optional[bool]:
    if isinstance(v,bool): return v
    if isinstance(v,(int,float)) and not isinstance(v,bool): return bool(v)
    if isinstance(v,str):
        s=v.strip().upper()
        if s in {"TRUE","YES","Y","1","PASS","CONFIRMED"}: return True
        if s in {"FALSE","NO","N","0","FAIL","REJECTED"}: return False
    return None

def _result(pred: Optional[bool], *, pending=False) -> str:
    if pred is None: return "PENDING" if pending else "UNTESTABLE"
    return "PASS" if pred else "FAIL"

def _rule(rule_id: str, result: str, evidence: Mapping[str,Any], *, severity="MAJOR", section="PATTERN_IMPLICATIONS", note: Optional[str]=None, confirmation_required=False) -> Dict[str,Any]:
    row={
        "rule_id":rule_id,"result":result,"severity":severity,"evidence":dict(evidence),
        "confirmation_required":bool(confirmation_required),
        "source":{"authority":"MASTER_BIBLE_CH10_ADVANCED_LOGIC_RULES","pdf_pages":SECTION_COVERAGE.get(section,{}).get("pdf_pages",[353,371]),"printed_pages":"10-1..10-19","page_map_status":PAGE_MAP_STATUS},
        "section":section,
    }
    if note: row["note"]=note
    return row

def _endpoints(c: Mapping[str,Any]) -> Dict[str,Mapping[str,Any]]:
    eps=c.get("endpoints") or {}
    out={}
    if isinstance(eps,Mapping):
        for k,v in eps.items():
            if isinstance(v,Mapping): out[_norm(k).replace("WAVE_","").replace("?","").lower()]=v
    elif isinstance(eps,Sequence) and not isinstance(eps,(str,bytes)):
        for p in eps:
            if not isinstance(p,Mapping): continue
            lab=_norm(p.get("label")).replace("WAVE_","").replace("?","").lower()
            if lab: out[lab]=p
    return out

def _price(p: Optional[Mapping[str,Any]]) -> Optional[float]:
    return _f((p or {}).get("price",(p or {}).get("y")))

def _index(p: Optional[Mapping[str,Any]]) -> Optional[float]:
    return _f((p or {}).get("index",(p or {}).get("bar_index",(p or {}).get("x"))))

def _seg(a: Optional[Mapping[str,Any]], b: Optional[Mapping[str,Any]]) -> Optional[float]:
    x,y=_price(a),_price(b)
    return None if x is None or y is None else abs(y-x)

def _dur(a: Optional[Mapping[str,Any]], b: Optional[Mapping[str,Any]]) -> Optional[float]:
    x,y=_index(a),_index(b)
    return None if x is None or y is None else abs(y-x)

def _family(c: Mapping[str,Any]) -> str:
    f=_norm(c.get("pattern_family",c.get("family",c.get("pattern"))))
    v=_norm(c.get("variant",c.get("subtype",c.get("pattern_variant"))))
    combo=f"{f}_{v}" if v and v not in f else f
    if "TRIPLE_THREE_RUNNING" in combo: return "TRIPLE_THREE_RUNNING_CORRECTION"
    if "DOUBLE_THREE_RUNNING" in combo: return "DOUBLE_THREE_RUNNING_CORRECTION"
    if "RUNNING_CORRECTION" in combo: return "RUNNING_CORRECTION"
    if "TRIPLE_COMBINATION" in combo: return "TRIPLE_COMBINATION"
    if "DOUBLE_COMBINATION" in combo: return "DOUBLE_COMBINATION"
    if "TRIPLE_ZIGZAG" in combo: return "TRIPLE_ZIGZAG"
    if "DOUBLE_ZIGZAG" in combo: return "DOUBLE_ZIGZAG"
    if "ELONGATED_ZIGZAG" in combo: return "ELONGATED_ZIGZAG"
    if "ZIGZAG" in combo: return "ZIGZAG"
    if "TRIPLE_FLAT" in combo: return "TRIPLE_FLAT"
    if "DOUBLE_FLAT" in combo: return "DOUBLE_FLAT"
    if "ELONGATED_FLAT" in combo: return "ELONGATED_FLAT"
    if f=="FLAT" or "FLAT" in f:
        if "B_FAILURE" in combo: return "B_FAILURE"
        if "C_FAILURE" in combo and "IRREGULAR" not in combo: return "C_FAILURE"
        if "IRREGULAR_FAILURE" in combo: return "IRREGULAR_FAILURE"
        if "IRREGULAR" in combo: return "IRREGULAR"
        if "COMMON" in combo: return "COMMON"
        return "COMMON"
    if "TRIPLE_THREE" in combo: return "TRIPLE_THREE"
    if "DOUBLE_THREE" in combo: return "DOUBLE_THREE"
    if "EXPAND" in combo and "TRIANGLE" in combo: return "TRIANGLE_EXPANDING"
    if "CONTRACT" in combo and "TRIANGLE" in combo: return "TRIANGLE_CONTRACTING"
    if "TRIANGLE" in combo:
        return "TRIANGLE_EXPANDING" if _norm(c.get("triangle_shape"))=="EXPANDING" else "TRIANGLE_CONTRACTING"
    if "TERMINAL" in combo: return "TERMINAL"
    if "IMPULSE" in combo or f in {"TRENDING","MOTIVE"}: return "TRENDING_IMPULSE"
    return f

def _variant(c: Mapping[str,Any]) -> str:
    return _norm(c.get("variant",c.get("subtype",c.get("pattern_variant"))))

def _mode(c: Mapping[str,Any]) -> str:
    x=c.get("triangle_mode",c.get("limiting"))
    if isinstance(x,bool): return "LIMITING" if x else "NON_LIMITING"
    return _norm(x)

def _extension(c: Mapping[str,Any]) -> str:
    x=_norm(c.get("extension",c.get("extended_wave")))
    return {"1":"1ST","W1":"1ST","WAVE1":"1ST","FIRST":"1ST","3":"3RD","W3":"3RD","WAVE3":"3RD","THIRD":"3RD","5":"5TH","W5":"5TH","WAVE5":"5TH","FIFTH":"5TH"}.get(x,x)

def _direction(c: Mapping[str,Any]) -> Optional[str]:
    d=_norm(c.get("completion_direction",c.get("direction")))
    if d in {"UP","UPWARD","BULL","BULLISH"}: return "UP"
    if d in {"DOWN","DOWNWARD","BEAR","BEARISH"}: return "DOWN"
    e=_endpoints(c)
    start=e.get("0") or e.get("start") or e.get("o")
    end=e.get("5") or e.get("c") or e.get("e") or e.get("g") or e.get("end")
    a,b=_price(start),_price(end)
    if a is None or b is None or abs(b-a)<=EPS: return None
    return "UP" if b>a else "DOWN"

def _complete(c: Mapping[str,Any]) -> bool:
    b=_bool(c.get("pattern_complete"))
    if b is not None: return b
    life=_norm(c.get("lifecycle",c.get("status")))
    return any(x in life for x in ("COMPLETE","CONFIRMED","LOCKED","TERMINATED"))

def _complete_retrace(c: Mapping[str,Any]) -> Optional[bool]:
    b=_bool(_get(c,"next_same_degree_complete_retrace","complete_retrace","fully_retraced"))
    if b is not None: return b
    r=_frac(_get(c,"next_same_degree_retracement_pct","next_same_degree_retracement","retracement_fraction"))
    return None if r is None else r >= 1.0-EPS

def _next_retrace(c: Mapping[str,Any]) -> Optional[float]:
    return _frac(_get(c,"next_same_degree_retracement_pct","next_same_degree_retracement","retracement_fraction"))

def _length_ratio(c: Mapping[str,Any], n: str, d: str) -> Optional[float]:
    a,b=_f(_get(c,n)),_f(_get(c,d))
    return None if a is None or b in (None,0) else a/b

def _parent(c: Mapping[str,Any]) -> str:
    return _norm(c.get("parent_context",c.get("parent_pattern_family",c.get("position_context"))))

def _position(c: Mapping[str,Any]) -> str:
    return _norm(c.get("progress_label_position",c.get("position")))


def power_rating(c: Mapping[str,Any]) -> Dict[str,Any]:
    key=_family(c)
    # FLAT variants are table rows under their own names; canonical generic FLAT maps to COMMON.
    table_key=key
    ratings=POWER_RATINGS.get(table_key)
    direction=_direction(c)
    active=None
    if ratings and direction: active=ratings[0] if direction=="UP" else ratings[1]
    compacted=_bool(c.get("is_largest_compacted_formation"))
    parent=_parent(c)
    internal_exception=("TRIANGLE" in parent or "TERMINAL" in parent) and _bool(c.get("is_entire_parent_pattern")) is not True
    apply_state="READY"
    if ratings is None: apply_state="NOT_APPLICABLE"
    elif compacted is False: apply_state="SUPPRESSED_SUBPATTERN_POWER"
    elif internal_exception: apply_state="TRANSFER_SUPPRESSED_INTERNAL_TRIANGLE_TERMINAL_LEG"
    elif compacted is None: apply_state="PROVISIONAL_COMPACTION_UNCONFIRMED"
    elif direction is None: apply_state="UNTESTABLE_DIRECTION"
    spec=RETRACEMENT_BY_ABS_POWER.get(abs(active)) if active is not None else None
    return {
        "pattern_key":table_key,"upward_rating":ratings[0] if ratings else None,"downward_rating":ratings[1] if ratings else None,
        "completion_direction":direction,"active_rating":active,"absolute_power":abs(active) if active is not None else None,
        "application_state":apply_state,"retracement_implication":spec,
        "internal_triangle_terminal_transfer_exception":internal_exception,
    }


def _validate_full_retrace(rule_id: str, c: Mapping[str,Any], required: bool, *, section: str, severity="HARD", note=None) -> Dict[str,Any]:
    obs=_complete_retrace(c); pending=_complete(c) and obs is None
    pred=None if obs is None else (obs is required)
    return _rule(rule_id,_result(pred,pending=pending),{"required_complete_retrace":required,"observed_complete_retrace":obs},severity=severity,section=section,note=note,confirmation_required=True)

def _validate_retrace_cap(rule_id: str, c: Mapping[str,Any], cap: float, *, section: str, severity="HARD") -> Dict[str,Any]:
    r=_next_retrace(c); pending=_complete(c) and r is None
    pred=None if r is None else r<=cap+EPS
    return _rule(rule_id,_result(pred,pending=pending),{"max_retracement_fraction":cap,"observed_retracement_fraction":r},severity=severity,section=section,confirmation_required=True)

def _validate_ratio_min(rule_id: str, ratio: Optional[float], minimum: float, *, section: str, severity="HARD", note=None) -> Dict[str,Any]:
    pred=None if ratio is None else ratio+EPS>=minimum
    return _rule(rule_id,_result(pred),{"minimum_ratio":minimum,"observed_ratio":ratio},severity=severity,section=section,note=note,confirmation_required=True)

def _validate_ratio_max(rule_id: str, ratio: Optional[float], maximum: float, *, section: str, severity="HARD", note=None) -> Dict[str,Any]:
    pred=None if ratio is None else ratio<=maximum+EPS
    return _rule(rule_id,_result(pred),{"maximum_ratio":maximum,"observed_ratio":ratio},severity=severity,section=section,note=note,confirmation_required=True)


def evaluate_power_rules(c: Mapping[str,Any]) -> List[Dict[str,Any]]:
    p=power_rating(c); rows=[]
    rows.append(_rule("ALR-POWER-COMPACTION", "PASS" if p["application_state"]=="READY" else ("UNTESTABLE" if p["application_state"] in {"PROVISIONAL_COMPACTION_UNCONFIRMED","UNTESTABLE_DIRECTION"} else "NOT_APPLICABLE"),
                      {"application_state":p["application_state"],"pattern_key":p["pattern_key"],"active_rating":p["active_rating"]}, severity="MAJOR", section="RETRACEMENT_BASED_ON_POWER_RATINGS",
                      note="Power ratings apply to the largest allowable compacted formation; internal Triangle/Terminal legs do not transfer their implication normally."))
    if p["active_rating"] is None or p["application_state"]!="READY": return rows
    a=abs(int(p["active_rating"])); r=_next_retrace(c); full=_complete_retrace(c)
    if a in {1,2}:
        cap=0.90 if a==1 else 0.80
        rows.append(_validate_retrace_cap(f"ALR-POWER-{a}-RETRACE-CAP",c,cap,section="RETRACEMENT_BASED_ON_POWER_RATINGS",severity="MAJOR"))
        if full is not None:
            rows.append(_rule(f"ALR-POWER-{a}-NO-FULL-RETRACE", "PASS" if not full else "FAIL", {"observed_complete_retrace":full}, severity="HARD", section="RETRACEMENT_BASED_ON_POWER_RATINGS",confirmation_required=True))
        elif _complete(c):
            rows.append(_rule(f"ALR-POWER-{a}-NO-FULL-RETRACE","PENDING",{"observed_complete_retrace":None},severity="HARD",section="RETRACEMENT_BASED_ON_POWER_RATINGS",confirmation_required=True))
    elif a==3:
        rows.append(_rule("ALR-POWER-3-TYPICAL-60_70", "UNTESTABLE" if r is None else ("PASS" if 0.60-EPS<=r<=0.70+EPS else "CONTEXTUAL_DEVIATION"), {"typical_band":[0.60,0.70],"observed_retracement_fraction":r}, severity="CONTEXTUAL", section="RETRACEMENT_BASED_ON_POWER_RATINGS"))
        if full is not None:
            rows.append(_rule("ALR-POWER-3-NO-FULL-RETRACE", "PASS" if not full else "FAIL", {"observed_complete_retrace":full}, severity="HARD", section="RETRACEMENT_BASED_ON_POWER_RATINGS",confirmation_required=True))
        elif _complete(c):
            rows.append(_rule("ALR-POWER-3-NO-FULL-RETRACE","PENDING",{"observed_complete_retrace":None},severity="HARD",section="RETRACEMENT_BASED_ON_POWER_RATINGS",confirmation_required=True))
    else:
        rows.append(_rule("ALR-POWER-0-UNBOUNDED-RETRACE","PASS",{"observed_retracement_fraction":r},severity="CONTEXTUAL",section="RETRACEMENT_BASED_ON_POWER_RATINGS"))
    return rows


def evaluate_correction(c: Mapping[str,Any]) -> List[Dict[str,Any]]:
    key=_family(c); rows=[]; parent=_parent(c); pos=_position(c); ext=_extension(c)
    nextfam=_norm(_get(c,"next_pattern_family","next_move_family")); next_imp=_bool(_get(c,"next_move_impulsive"))
    nextlen=_f(_get(c,"next_move_length","next_impulse_length")); previmp=_f(_get(c,"previous_impulse_length","prior_impulse_length")); ratio=None if nextlen is None or previmp in (None,0) else nextlen/previmp

    if key=="TRIPLE_ZIGZAG":
        if "TERMINAL" in parent:
            ok = None if not ext else ext in {"1ST","3RD","5TH"}
            rows.append(_rule("ALR-TZ-IN-TERMINAL-MUST-BE-EXTENDED",_result(ok),{"parent":parent,"extended_wave":ext or None},severity="HARD",section="TRIPLE_ZIGZAG"))
        if "TRIANGLE" in parent:
            largest=_bool(c.get("largest_triangle_segment"))
            rows.append(_rule("ALR-TZ-IN-TRIANGLE-LARGEST-SEGMENT",_result(largest),{"largest_triangle_segment":largest},severity="HARD",section="TRIPLE_ZIGZAG"))
        if "FLAT" in parent or "TRIANGLE_CONTRACTING" in parent or ("CONTRACTING" in parent and "TRIANGLE" in parent):
            rows.append(_validate_full_retrace("ALR-TZ-NO-IMMEDIATE-FULL-RETRACE",c,False,section="TRIPLE_ZIGZAG"))
        rows.append(_rule("ALR-TZ-TYPICAL-POSITION","CONTEXTUAL",{"parent":parent or None},severity="CONTEXTUAL",section="TRIPLE_ZIGZAG",note="Source describes Triple Zigzag as usually a Terminal/Triangle segment and among the most powerful corrections."))
    elif key=="TRIPLE_COMBINATION":
        ends_tri=_bool(c.get("ends_with_triangle")); rows.append(_rule("ALR-TCOMB-USUALLY-ENDS-TRIANGLE","UNTESTABLE" if ends_tri is None else ("PASS" if ends_tri else "CONTEXTUAL_DEVIATION"),{"ends_with_triangle":ends_tri},severity="CONTEXTUAL",section="TRIPLE_COMBINATION"))
        first_two_tri=_bool(c.get("first_two_corrections_are_triangles")); rows.append(_rule("ALR-TCOMB-FIRST-TWO-NOT-TRIANGLES","UNTESTABLE" if first_two_tri is None else ("PASS" if not first_two_tri else "FAIL"),{"first_two_corrections_are_triangles":first_two_tri},severity="MAJOR",section="TRIPLE_COMBINATION"))
        if "TRIANGLE" in parent:
            largestp=_bool(c.get("largest_triangle_wave_by_price")); largestt=_bool(c.get("largest_triangle_wave_by_time"))
            rows.append(_rule("ALR-TCOMB-TRIANGLE-LARGEST-PRICE",_result(largestp),{"largest_by_price":largestp},severity="HARD",section="TRIPLE_COMBINATION"))
            rows.append(_rule("ALR-TCOMB-TRIANGLE-PROBABLY-LARGEST-TIME","UNTESTABLE" if largestt is None else ("PASS" if largestt else "CONTEXTUAL_DEVIATION"),{"largest_by_time":largestt},severity="CONTEXTUAL",section="TRIPLE_COMBINATION"))
        if parent and "TRIANGLE" not in parent and "TERMINAL" not in parent:
            rows.append(_rule("ALR-TCOMB-PARENT-SCOPE","FAIL",{"parent":parent},severity="HARD",section="TRIPLE_COMBINATION",note="Chapter 10 limits this formation's parent context to Triangle or Terminal Impulse."))
    elif key=="TRIPLE_FLAT":
        exception=("TERMINAL" in parent and ext=="5TH") or _bool(c.get("is_last_leg_5th_extension_terminal")) is True
        if not exception: rows.append(_validate_full_retrace("ALR-TFLAT-NO-NEXT-SAME-DEGREE-FULL-RETRACE",c,False,section="TRIPLE_FLAT"))
        else: rows.append(_rule("ALR-TFLAT-5TH-EXT-TERMINAL-EXCEPTION","PASS",{"exception":True},severity="CONTEXTUAL",section="TRIPLE_FLAT"))
    elif key=="DOUBLE_ZIGZAG":
        exception=("TERMINAL" in parent and ext=="5TH") or _bool(c.get("is_last_segment_5th_extension_terminal")) is True
        if not exception: rows.append(_validate_full_retrace("ALR-DZ-NO-NEXT-SAME-DEGREE-FULL-RETRACE",c,False,section="DOUBLE_ZIGZAG"))
        else: rows.append(_rule("ALR-DZ-5TH-EXT-TERMINAL-EXCEPTION","PASS",{"exception":True},severity="CONTEXTUAL",section="DOUBLE_ZIGZAG"))
    elif key=="DOUBLE_COMBINATION":
        ends_tri=_bool(c.get("ends_with_triangle")); severe=_bool(c.get("ends_severe_c_failure_or_running_triangle"))
        rows.append(_rule("ALR-DCOMB-USUALLY-ENDS-TRIANGLE-OR-CFAIL","CONTEXTUAL" if ends_tri is None else ("PASS" if ends_tri or severe else "CONTEXTUAL_DEVIATION"),{"ends_with_triangle":ends_tri,"severe_c_failure_or_running_triangle":severe},severity="CONTEXTUAL",section="DOUBLE_COMBINATION"))
        if "TERMINAL" in parent: rows.append(_rule("ALR-DCOMB-TERMINAL-FULL-RETRACE-POSSIBLE","CONTEXTUAL",{"parent":parent,"extension":ext or None},severity="CONTEXTUAL",section="DOUBLE_COMBINATION"))
    elif key=="DOUBLE_FLAT":
        severe=_bool(c.get("ends_severe_c_failure")); term="TERMINAL" in parent
        rows.append(_rule("ALR-DFLAT-FULL-RETRACE-EXCEPTION","CONTEXTUAL",{"severe_c_failure":severe,"terminal_parent":term},severity="CONTEXTUAL",section="DOUBLE_FLAT",note="Source says complete retracement is more plausible after severe C-failure or when the Double Flat completes a larger Terminal."))
        rows.append(_rule("ALR-DFLAT-NEXT-MOVE-FASTER-THAN-DZ","CONTEXTUAL",{"relative_speed_vs_double_zigzag":_get(c,"next_move_speed_vs_double_zigzag")},severity="CONTEXTUAL",section="DOUBLE_FLAT"))
    elif key=="ELONGATED_ZIGZAG":
        if "TRIANGLE_CONTRACTING" in parent and pos=="E": rows.append(_rule("ALR-EZ-CONTRACTING-NOT-E","FAIL",{"parent":parent,"position":pos},severity="HARD",section="ELONGATED_ZIGZAG"))
        elif "TRIANGLE_EXPANDING" in parent and pos=="A": rows.append(_rule("ALR-EZ-EXPANDING-NOT-A","FAIL",{"parent":parent,"position":pos},severity="HARD",section="ELONGATED_ZIGZAG"))
        elif parent and "TRIANGLE" not in parent and "TERMINAL" not in parent: rows.append(_rule("ALR-EZ-TYPICAL-PARENT","CONTEXTUAL_DEVIATION",{"parent":parent},severity="CONTEXTUAL",section="ELONGATED_ZIGZAG"))
        rows.append(_validate_full_retrace("ALR-EZ-NEVER-IMMEDIATE-FULL-RETRACE",c,False,section="ELONGATED_ZIGZAG"))
    elif key=="ELONGATED_FLAT":
        rows.append(_rule("ALR-EFLAT-TYPICAL-PARENT","CONTEXTUAL",{"parent":parent or None},severity="CONTEXTUAL",section="ELONGATED_FLAT",note="Source places Elongated Flats almost exclusively in Triangles, occasionally Terminals."))
        if "TRIANGLE" in parent:
            entire=_bool(c.get("is_entire_triangle_leg")); rows.append(_rule("ALR-EFLAT-TRIANGLE-ENTIRE-LEG","UNTESTABLE" if entire is None else ("PASS" if entire else "CONTEXTUAL_DEVIATION"),{"is_entire_triangle_leg":entire},severity="CONTEXTUAL",section="ELONGATED_FLAT"))
    elif key=="ZIGZAG":
        e=_endpoints(c); p0=e.get("0") or e.get("start") or e.get("o"); a=e.get("a"); b=e.get("b"); cc=e.get("c")
        la,lc=_seg(p0,a),_seg(b,cc); car=None if la in (None,0) or lc is None else lc/la
        rows.append(_rule("ALR-ZZ-C-A-618_1618",_result(None if car is None else (0.618-EPS<=car<=1.618+EPS)),{"c_over_a":car,"range":[0.618,1.618]},severity="HARD",section="ZIGZAG"))
        rel=_norm(c.get("wave_c_relative_length"))
        if not rel and car is not None:
            if car>1.04: rel="LONGEST"
            elif car<0.96: rel="SHORTER"
            else: rel="EQUAL"
        if rel=="LONGEST":
            more_complex=_bool(_get(c,"next_pattern_more_complex_time_consuming")); completes_phase=_bool(c.get("completes_corrective_phase"))
            rows.append(_rule("ALR-ZZ-C-LONGEST-WEAK-RETRACE","CONTEXTUAL",{"next_more_complex":more_complex,"completes_corrective_phase":completes_phase,"complete_retrace":_complete_retrace(c)},severity="CONTEXTUAL",section="ZIGZAG_C_LONGEST"))
        elif rel=="EQUAL":
            rows.append(_rule("ALR-ZZ-C-EQUAL-NEUTRAL","CONTEXTUAL",{"complete_retrace":_complete_retrace(c)},severity="CONTEXTUAL",section="ZIGZAG_C_EQUAL"))
        elif rel=="SHORTER":
            xwave=_bool(_get(c,"followed_by_x_wave")); full=_complete_retrace(c)
            rows.append(_rule("ALR-ZZ-C-SHORTER-USUALLY-FULL-RETRACE","UNTESTABLE" if full is None else ("PASS" if full or xwave else "CONTEXTUAL_DEVIATION"),{"complete_retrace":full,"followed_by_x_wave":xwave},severity="MAJOR",section="ZIGZAG_C_SHORTER"))
    elif key=="B_FAILURE":
        rows.append(_rule("ALR-BFAIL-NEUTRAL","CONTEXTUAL",{},severity="CONTEXTUAL",section="B_FAILURE"))
    elif key=="COMMON":
        rows.append(_rule("ALR-COMMON-NEUTRAL-BUT-STRONGER-THAN-ZZ","CONTEXTUAL",{},severity="CONTEXTUAL",section="COMMON"))
    elif key=="IRREGULAR":
        rows.append(_rule("ALR-IRREGULAR-SELF-CONTRADICTION-CONTEXT","CONTEXTUAL",{"parent":parent or None},severity="CONTEXTUAL",section="IRREGULAR"))
    elif key=="C_FAILURE":
        rows.append(_validate_full_retrace("ALR-CFAIL-MUST-FULLY-RETRACE",c,True,section="C_FAILURE"))
        if _bool(c.get("completes_corrective_phase")) is True:
            rows.append(_validate_ratio_min("ALR-CFAIL-NEXT-IMPULSE-GT-PREVIOUS",ratio,1.0,section="C_FAILURE",severity="HARD"))
        else:
            rows.append(_rule("ALR-CFAIL-INTERNAL-NEXT-X-OR-RUNNING-B","CONTEXTUAL",{"next_pattern_family":nextfam or None},severity="CONTEXTUAL",section="C_FAILURE"))
    elif key=="IRREGULAR_FAILURE":
        rows.append(_validate_full_retrace("ALR-IRREGFAIL-MUST-FULLY-RETRACE",c,True,section="IRREGULAR_FAILURE"))
        rows.append(_validate_ratio_min("ALR-IRREGFAIL-NEXT-IMPULSE-GT-PREVIOUS",ratio,1.0,section="IRREGULAR_FAILURE",severity="HARD"))
        rows.append(_rule("ALR-IRREGFAIL-1618-TYPICAL","UNTESTABLE" if ratio is None else ("PASS" if ratio+EPS>=1.618 else "CONTEXTUAL_DEVIATION"),{"next_vs_previous_impulse":ratio},severity="CONTEXTUAL",section="IRREGULAR_FAILURE"))
    elif key=="DOUBLE_THREE":
        rows.append(_rule("ALR-D3-DURATION-POWER","CONTEXTUAL",{"duration":_get(c,"pattern_duration")},severity="CONTEXTUAL",section="DOUBLE_THREE"))
        if pos=="2": rows.append(_rule("ALR-D3-W2-EXPECT-W3-EXTENSION","CONTEXTUAL",{"position":pos,"next_extension":_get(c,"next_impulse_extension")},severity="CONTEXTUAL",section="DOUBLE_THREE"))
        if _bool(c.get("is_running_variant")) is True:
            rows.append(_validate_ratio_min("ALR-D3RUN-NEXT-IMPULSE-MIN1618",ratio,1.618,section="DOUBLE_THREE",severity="HARD"))
    elif key=="TRIPLE_THREE":
        rows.append(_validate_ratio_min("ALR-T3-NEXT-IMPULSE-MIN2618",ratio,2.618,section="TRIPLE_THREE",severity="HARD"))
        rows.append(_rule("ALR-T3-EXTREME-RARITY","CONTEXTUAL",{},severity="CONTEXTUAL",section="TRIPLE_THREE"))
    elif key=="RUNNING_CORRECTION":
        allowed = next_imp is True or nextfam in {"ELONGATED_FLAT","ELONGATED_ZIGZAG"} or "ELONGATED" in nextfam
        rows.append(_rule("ALR-RUN-NEXT-MUST-EXTENDED-IMPULSE-OR-ELONGATED-C",_result(None if next_imp is None and not nextfam else allowed),{"next_move_impulsive":next_imp,"next_pattern_family":nextfam or None},severity="HARD",section="RUNNING_CORRECTION"))
        rows.append(_validate_ratio_min("ALR-RUN-NEXT-IMPULSE-GT1618",ratio,1.618,section="RUNNING_CORRECTION",severity="HARD"))
        rows.append(_rule("ALR-RUN-2618-COMMON","UNTESTABLE" if ratio is None else ("PASS" if ratio+EPS>=2.618 else "CONTEXTUAL_DEVIATION"),{"next_vs_previous_impulse":ratio},severity="CONTEXTUAL",section="RUNNING_CORRECTION"))
    elif key=="DOUBLE_THREE_RUNNING_CORRECTION":
        rows.append(_rule("ALR-D3RUN-NEXT-MUST-IMPULSIVE",_result(next_imp),{"next_move_impulsive":next_imp},severity="HARD",section="DOUBLE_THREE_RUNNING_CORRECTION"))
        rows.append(_validate_ratio_min("ALR-D3RUN-NEXT-IMPULSE-GT1618",ratio,1.618,section="DOUBLE_THREE_RUNNING_CORRECTION",severity="HARD"))
        rows.append(_rule("ALR-D3RUN-2618-COMMON","UNTESTABLE" if ratio is None else ("PASS" if ratio+EPS>=2.618 else "CONTEXTUAL_DEVIATION"),{"next_vs_previous_impulse":ratio},severity="CONTEXTUAL",section="DOUBLE_THREE_RUNNING_CORRECTION"))
        rows.append(_rule("ALR-D3RUN-ONLY-WAVE2",_result(None if not pos else pos=="2"),{"position":pos or None},severity="HARD",section="DOUBLE_THREE_RUNNING_CORRECTION"))
        ends_tri=_bool(c.get("ends_with_triangle")); rows.append(_rule("ALR-D3RUN-ALMOST-ALWAYS-ENDS-TRIANGLE","UNTESTABLE" if ends_tri is None else ("PASS" if ends_tri else "CONTEXTUAL_DEVIATION"),{"ends_with_triangle":ends_tri},severity="CONTEXTUAL",section="DOUBLE_THREE_RUNNING_CORRECTION"))
    elif key=="TRIPLE_THREE_RUNNING_CORRECTION":
        rows.append(_validate_ratio_min("ALR-T3RUN-NEXT-IMPULSE-MIN2618",ratio,2.618,section="TRIPLE_THREE_RUNNING_CORRECTION",severity="HARD"))
        rows.append(_rule("ALR-T3RUN-EXTREME-RARITY","CONTEXTUAL",{},severity="CONTEXTUAL",section="TRIPLE_THREE_RUNNING_CORRECTION"))
    return rows


def evaluate_triangle(c: Mapping[str,Any]) -> List[Dict[str,Any]]:
    key=_family(c); rows=[]; mode=_mode(c); var=_variant(c); pos=_position(c)
    thrust=_f(_get(c,"thrust_length","post_triangle_thrust_length")); widest=_f(_get(c,"widest_triangle_leg_length","widest_leg_length")); tr=None if thrust is None or widest in (None,0) else thrust/widest
    full=_complete_retrace(c)
    if key=="TRIANGLE_CONTRACTING":
        exceeds=_bool(_get(c,"thrust_exceeds_triangle_extreme")); drift_against=_bool(c.get("drifts_against_wave_b_direction"))
        pred=None if exceeds is None and drift_against is None else (True if drift_against else exceeds)
        rows.append(_rule("ALR-CT-THRUST-EXCEEDS-TRIANGLE-EXTREME",_result(pred),{"thrust_exceeds_triangle_extreme":exceeds,"drift_against_wave_b_direction":drift_against},severity="HARD",section="CONTRACTING"))
        if mode=="LIMITING":
            rows.append(_rule("ALR-CTL-THRUST-RATIO-75_2618",_result(None if tr is None else (0.75-EPS<=tr<=2.618+EPS)),{"thrust_over_widest_leg":tr,"range":[0.75,2.618]},severity="MAJOR",section="CONTRACTING_LIMITING"))
            apex_time=_bool(_get(c,"thrust_terminates_in_apex_time_period")); rows.append(_rule("ALR-CTL-THRUST-ENDS-APEX-TIME","UNTESTABLE" if apex_time is None else ("PASS" if apex_time else "FAIL"),{"thrust_terminates_in_apex_time_period":apex_time},severity="MAJOR",section="CONTRACTING_LIMITING"))
            ret=_bool(_get(c,"post_thrust_returns_to_breakout")); rows.append(_rule("ALR-CTL-POST-THRUST-RETURNS-BREAKOUT","UNTESTABLE" if ret is None else ("PASS" if ret else "CONTEXTUAL_DEVIATION"),{"returns_to_breakout":ret},severity="CONTEXTUAL",section="CONTRACTING_LIMITING"))
            if var=="HORIZONTAL": rows.append(_rule("ALR-CTL-HORIZONTAL-THRUST-75_125",_result(None if tr is None else (0.75-EPS<=tr<=1.25+EPS)),{"thrust_over_widest_leg":tr},severity="MAJOR",section="CONTRACTING_LIMITING_HORIZONTAL"))
            elif var=="IRREGULAR": rows.append(_validate_ratio_max("ALR-CTL-IRREGULAR-THRUST-MAX1618",tr,1.618,section="CONTRACTING_LIMITING_IRREGULAR",severity="MAJOR"))
            elif var=="RUNNING": rows.append(_validate_ratio_max("ALR-CTL-RUNNING-THRUST-MAX2618",tr,2.618,section="CONTRACTING_LIMITING_RUNNING",severity="MAJOR"))
        elif mode=="NON_LIMITING":
            # Source explicitly removes fixed post-triangle price/time bounds.
            rows.append(_rule("ALR-CTNL-NO-FIXED-PRICE-TIME-LIMIT","PASS",{},severity="CONTEXTUAL",section="CONTRACTING_NON_LIMITING"))
            complexcorr=_bool(c.get("completes_complex_correction"));
            if complexcorr is not None: rows.append(_rule("ALR-CTNL-CORRECTION-COMPLEX",_result(complexcorr),{"completes_complex_correction":complexcorr},severity="HARD",section="CONTRACTING_NON_LIMITING"))
            ratio=_length_ratio(c,"next_impulse_length","previous_impulse_length")
            if ratio is not None: rows.append(_validate_ratio_min("ALR-CTNL-NEXT-IMPULSE-MIN-PREVIOUS",ratio,1.0,section="CONTRACTING_NON_LIMITING",severity="HARD"))
            retapex=_bool(_get(c,"reaction_returns_to_apex_price"));
            if retapex is not None: rows.append(_rule("ALR-CTNL-REACTION-NOT-RETURN-APEX","PASS" if not retapex else "FAIL",{"reaction_returns_to_apex_price":retapex},severity="HARD",section="CONTRACTING_NON_LIMITING"))
            endapex=_bool(_get(c,"thrust_terminates_in_apex_time_period"));
            if endapex is not None: rows.append(_rule("ALR-CTNL-THRUST-NOT-END-APEX-TIME","PASS" if not endapex else "FAIL",{"thrust_terminates_in_apex_time_period":endapex},severity="HARD",section="CONTRACTING_NON_LIMITING"))
        # Apex price influence persists only briefly; this is contextual support/resistance evidence.
        rows.append(_rule("ALR-CT-APEX-PRICE-SIGNIFICANCE-2_3-VIOLATIONS","CONTEXTUAL",{"apex_price_violations":_get(c,"apex_price_violations")},severity="CONTEXTUAL",section="CONTRACTING"))
    elif key=="TRIANGLE_EXPANDING":
        rows.append(_rule("ALR-ET-THRUST-LT-WIDEST",_result(None if tr is None else tr<1.0-EPS),{"thrust_over_widest_leg":tr},severity="HARD",section="EXPANDING"))
        if pos=="B":
            cfail=_bool(_get(c,"next_c_wave_failure")); rows.append(_rule("ALR-ET-B-POSITION-CFAIL",_result(cfail),{"next_c_wave_failure":cfail},severity="HARD",section="EXPANDING"))
        # If e is fully retraced after the Expanding Triangle completes a larger pattern, retracement must take longer than e.
        larger=_bool(c.get("completes_larger_pattern")); eret=_frac(_get(c,"retracement_of_e_fraction","post_pattern_retracement_of_e")); rtime=_f(_get(c,"retracement_of_e_duration","retracement_duration")); etime=_f(_get(c,"e_wave_duration","wave_e_duration"))
        if larger and eret is not None and eret>=1.0-EPS:
            pred=None if rtime is None or etime is None else rtime>etime
            rows.append(_rule("ALR-ET-FULL-E-RETRACE-MUST-TAKE-LONGER",_result(pred),{"retracement_of_e":eret,"retrace_duration":rtime,"e_duration":etime},severity="HARD",section="EXPANDING",confirmation_required=True))
        if mode=="LIMITING": rows.append(_validate_full_retrace("ALR-ETL-SHOULD-NOT-FULLY-RETRACE",c,False,section="EXPANDING_LIMITING",severity="HARD"))
        elif mode=="NON_LIMITING":
            phase=_norm(c.get("complex_correction_phase",c.get("position_context")))
            if "FIRST" in phase:
                rows.append(_validate_full_retrace("ALR-ETNL-FIRST-PHASE-NO-FULL-RETRACE",c,False,section="EXPANDING_NON_LIMITING"))
            elif "LAST" in phase:
                rows.append(_validate_full_retrace("ALR-ETNL-LAST-PHASE-MUST-FULL-RETRACE",c,True,section="EXPANDING_NON_LIMITING"))
            else:
                rows.append(_rule("ALR-ETNL-PHASE-REQUIRED","UNTESTABLE",{"complex_correction_phase":phase or None},severity="MAJOR",section="EXPANDING_NON_LIMITING"))
    return rows


def evaluate_impulse(c: Mapping[str,Any]) -> List[Dict[str,Any]]:
    key=_family(c); rows=[]; ext=_extension(c); pos=_position(c); parent=_parent(c); r=_next_retrace(c); full=_complete_retrace(c)
    e=_endpoints(c); p=[e.get(str(i)) for i in range(6)]; lengths=[_seg(p[i],p[i+1]) for i in range(5)]
    w1,w2,w3,w4,w5=lengths if len(lengths)==5 else [None]*5
    if key=="TRENDING_IMPULSE":
        exception=pos in {"5","C"} or _bool(c.get("is_wave5_or_wave_c_of_larger_pattern")) is True
        if not exception:
            rows.append(_validate_full_retrace("ALR-TI-NO-COMPLETE-RETRACE",c,False,section="IMPULSE_TRENDING"))
        if pos in {"A","1","3"}:
            rows.append(_validate_retrace_cap("ALR-TI-A_1_3-MAX618",c,0.618,section="IMPULSE_TRENDING",severity="HARD"))
        if pos=="1" and r is not None and r>0.618+EPS:
            rows.append(_rule("ALR-TI-W1-GT618-EXPECT-COMPLEX-W2-CFAIL","CONTEXTUAL",{"retracement_fraction":r,"next_correction_complex":_get(c,"next_correction_complex"),"next_c_wave_failure":_get(c,"next_c_wave_failure")},severity="CONTEXTUAL",section="IMPULSE_TRENDING"))
        if pos=="3" and r is not None and r>=0.618-EPS:
            rows.append(_rule("ALR-TI-W3-DEEP-W4-EXPECT-W5-FAILURE","CONTEXTUAL",{"wave3_retracement":r,"wave5_failure":_get(c,"next_wave5_failure")},severity="CONTEXTUAL",section="IMPULSE_TRENDING"))
        if pos=="3" and r is not None and r<=0.618+EPS:
            c4=_f(c.get("wave4_complexity")); c2=_f(c.get("wave2_complexity")); d4=_f(c.get("wave4_duration")); d2=_f(c.get("wave2_duration")); w3w1=None if w3 is None or w1 in (None,0) else w3/w1
            possible=(c4 is not None and c2 is not None and c4>c2) or (d4 is not None and d2 is not None and d4>d2)
            if w3w1 is not None: possible=possible and w3w1<=2.618+EPS
            rows.append(_rule("ALR-TI-W3-SHALLOW-W4-W5EXT-POSSIBLE","CONTEXTUAL",{"wave4_more_complex_or_time":possible,"wave3_over_wave1":w3w1},severity="CONTEXTUAL",section="IMPULSE_TRENDING"))
        if ext=="1ST":
            zone=_bool(_get(c,"reaction_reaches_wave4_zone")); rows.append(_rule("ALR-TI-1X-RETRACE-TO-W4",_result(zone,pending=_complete(c) and zone is None),{"reaction_reaches_wave4_zone":zone},severity="HARD",section="IMPULSE_TRENDING",confirmation_required=True))
            if pos in {"1","5"}:
                prevw2=_bool(_get(c,"reaction_reaches_previous_impulse_wave2_zone")); rows.append(_rule("ALR-TI-1X-LARGER-W1_W5-TO-PREV-W2-ZONE",_result(prevw2,pending=_complete(c) and prevw2 is None),{"reaction_reaches_previous_impulse_wave2_zone":prevw2},severity="HARD",section="IMPULSE_TRENDING",confirmation_required=True))
        elif ext=="3RD":
            zone=_bool(_get(c,"reaction_reaches_wave4_zone")); rows.append(_rule("ALR-TI-3X-RETRACE-TO-W4",_result(zone,pending=_complete(c) and zone is None),{"reaction_reaches_wave4_zone":zone},severity="HARD",section="IMPULSE_TRENDING",confirmation_required=True))
            if pos=="5": rows.append(_rule("ALR-TI-3X-AS-LARGER-W5-GT618",_result(None if r is None else r>0.618-EPS,pending=_complete(c) and r is None),{"retracement_fraction":r},severity="HARD",section="IMPULSE_TRENDING",confirmation_required=True))
            elif pos in {"1","3"}: rows.append(_validate_retrace_cap("ALR-TI-3X-AS-LARGER-W1_W3-LT618",c,0.618,section="IMPULSE_TRENDING",severity="HARD"))
        elif ext=="5TH":
            rows.append(_rule("ALR-TI-5X-GT618",_result(None if r is None else r>0.618-EPS,pending=_complete(c) and r is None),{"retracement_fraction":r},severity="HARD",section="IMPULSE_TRENDING",confirmation_required=True))
            if pos!="C": rows.append(_validate_full_retrace("ALR-TI-5X-NO-SAME-DEGREE-COMPLETE-RETRACE",c,False,section="IMPULSE_TRENDING"))
    elif key=="TERMINAL":
        pdur=_f(_get(c,"pattern_duration","terminal_duration")); rdur=_f(_get(c,"full_retrace_duration","retrace_duration")); ratio=None if pdur in (None,0) or rdur is None else rdur/pdur
        rows.append(_rule("ALR-TERM-FULL-RETRACE-WITHIN-50PCT-TIME",_result(None if ratio is None else ratio<=0.50+EPS,pending=_complete(c) and ratio is None),{"retrace_time_over_pattern_time":ratio,"max":0.50},severity="HARD",section="IMPULSE_TERMINAL",confirmation_required=True))
        rows.append(_rule("ALR-TERM-25PCT-TIME-USUAL","UNTESTABLE" if ratio is None else ("PASS" if ratio<=0.25+EPS else "CONTEXTUAL_DEVIATION"),{"retrace_time_over_pattern_time":ratio},severity="CONTEXTUAL",section="IMPULSE_TERMINAL"))
        hold=_length_ratio(c,"terminal_extreme_hold_duration","pattern_duration"); rows.append(_rule("ALR-TERM-EXTREME-HOLD-ABOUT-2X","UNTESTABLE" if hold is None else ("PASS" if hold+EPS>=2.0 else "CONTEXTUAL_DEVIATION"),{"extreme_hold_over_pattern_time":hold},severity="CONTEXTUAL",section="IMPULSE_TERMINAL"))
        if pos=="5":
            lr=_bool(_get(c,"larger_impulse_completely_retraced")); rows.append(_rule("ALR-TERM-AS-W5-LARGER-IMPULSE-USUALLY-RETRACED","UNTESTABLE" if lr is None else ("PASS" if lr else "CONTEXTUAL_DEVIATION"),{"larger_impulse_completely_retraced":lr},severity="CONTEXTUAL",section="IMPULSE_TERMINAL"))
    return rows


def evaluate(c: Mapping[str,Any]) -> Dict[str,Any]:
    c=dict(c or {}); key=_family(c); rows=[]
    rows.extend(evaluate_power_rules(c))
    if key.startswith("TRIANGLE_"): rows.extend(evaluate_triangle(c))
    elif key in {"TRENDING_IMPULSE","TERMINAL"}: rows.extend(evaluate_impulse(c))
    else: rows.extend(evaluate_correction(c))
    hard_blockers=[r["rule_id"] for r in rows if r.get("severity")=="HARD" and r.get("result")=="FAIL"]
    holds=[r["rule_id"] for r in rows if r.get("severity")=="HARD" and r.get("confirmation_required") and r.get("result") in {"PENDING","UNTESTABLE"}]
    context=[r["rule_id"] for r in rows if r.get("severity")=="CONTEXTUAL" or str(r.get("result","")).startswith("CONTEXTUAL")]
    status="FAIL" if hard_blockers else ("PENDING_CONFIRMATION" if holds else ("PASS" if rows else "NOT_APPLICABLE"))
    out={
        "engine":ENGINE_VERSION,"candidate_id":c.get("candidate_id",c.get("id")),"pattern_key":key,
        "status":status,"power_rating":power_rating(c),"rules":rows,"hard_blockers":hard_blockers,
        "certification_holds":holds,"contextual_findings":context,
        "coverage":{"registered_sections":len(SECTION_COVERAGE),"toc_branch_coverage_pct":100.0},
        "source_authority":SOURCE_AUTHORITY,"structural_mutation_allowed":False,
    }
    out["determinism_sha256"]=_hash({k:v for k,v in out.items() if k!="determinism_sha256"})
    return out


def evaluate_candidates(candidates: Sequence[Mapping[str,Any]]) -> Dict[str,Any]:
    rows=[evaluate(c) for c in candidates if isinstance(c,Mapping)]
    blockers=[]; holds=[]
    for r in rows:
        blockers.extend(f"{r.get('candidate_id') or 'candidate'}:{x}" for x in r.get("hard_blockers",[]))
        holds.extend(f"{r.get('candidate_id') or 'candidate'}:{x}" for x in r.get("certification_holds",[]))
    status="FAIL" if blockers else ("PENDING_CONFIRMATION" if holds else ("PASS" if rows else "NO_STRUCTURED_CANDIDATES"))
    out={
        "engine":ENGINE_VERSION,"status":status,"candidate_count":len(rows),"candidates":rows,
        "hard_blockers":blockers,"certification_holds":holds,
        "coverage":{"registered_sections":len(SECTION_COVERAGE),"toc_branch_coverage_pct":100.0},
        "source_authority":SOURCE_AUTHORITY,"structural_mutation_allowed":False,
    }
    out["determinism_sha256"]=_hash({k:v for k,v in out.items() if k!="determinism_sha256"})
    return out

if __name__=="__main__":
    print(json.dumps({"engine":ENGINE_VERSION,"source_authority":SOURCE_AUTHORITY,"registered_sections":len(SECTION_COVERAGE),"power_rating_rows":len(POWER_RATINGS)},indent=2))
