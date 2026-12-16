#!/usr/bin/env python3
"""$NEOWAVE V4.17 Current-NeoWave / Post-Bible Candidate Engine.

This module is a source-reconciled *candidate/screening* layer built only from
later official NEoWave Q&A, glossary and educational material. It is not a
replacement for the 1990 Master Bible Chapters 1-12 and it cannot mutate the
canonical structural count.

Design principle:
    MASTER-BIBLE HARD RULES
            |
            +--> CURRENT-NEOWAVE CANDIDATE / DIAGNOSTIC LAYER

The functions deliberately return PASS / HOLD / PENDING / UNTESTABLE /
REJECTED-CANDIDATE style outcomes where the official corpus is qualitative or
missing operands. No undocumented numeric tolerance is silently promoted to a
Glenn Neely source rule.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Mapping, Optional, Sequence
try:
    from .precedence_engine import deep_merge_precedence, apply_source_precedence
except ImportError:
    from precedence_engine import deep_merge_precedence, apply_source_precedence
import math
import statistics

ENGINE_VERSION = "CNM-3.3-RECURSIVE-SOURCE-RECON"
SOURCE_LAYER = "CURRENT_NEO_WAVE_OFFICIAL_SITE"

# Official corpus used by the implementation. URLs are retained in the package
# so every candidate output can be traced to a public source claim.
SOURCE_MANIFEST = {
    "top_down_5_step": "https://www.neowave.com/tradingblog/blog.asp?bid=197",
    "top_down_2016": "https://www.neowave.com/tradingblog/blog.asp?bid=14",
    "chapter3_update_2021": "https://www.neowave.com/qow/qow-archive-3510.asp",
    "neutral_triangle": "https://www.neowave.com/qow/qow-archive-8.asp",
    "triangle_classification": "https://www.neowave.com/qow/qow-archive-24.asp",
    "neutral_triangle_size": "https://www.neowave.com/qow/qow-archive-3849.asp",
    "neutral_triangle_time_rules": "https://www.neowave.com/qow/qow-archive-3803.asp",
    "triangle_embedded": "https://www.neowave.com/qow/qow-archive-852.asp",
    "triangle_early_diagnostic": "https://www.neowave.com/qow/qow-archive-509.asp",
    "triangle_not_triangle": "https://www.neowave.com/qow/qow-archive-98.asp",
    "diametric": "https://www.neowave.com/qow/qow-archive-3.asp",
    "diametric_overlap": "https://www.neowave.com/qow/qow-archive-2301.asp",
    "diametric_time_legacy_2009": "https://www.neowave.com/qow/qow-archive-875.asp",
    "diametric_time_current_2022": "https://www.neowave.com/qow/qow-archive-4029.asp",
    "diametric_post_g": "https://www.neowave.com/qow/qow-archive-474.asp",
    "diametric_role": "https://www.neowave.com/qow/qow-archive-81.asp",
    "symmetrical": "https://www.neowave.com/qow/qow-archive-5.asp",
    "symmetrical_limits": "https://www.neowave.com/qow/qow-archive-4029.asp",
    "symmetrical_fibonacci": "https://www.neowave.com/qow/qow-archive-3882.asp",
    "supplemental_price_time": "https://www.neowave.com/qow/qow-archive-3518.asp",
    "type2_confirmation": "https://www.neowave.com/qow/qow-archive-1109.asp",
    "archive": "https://www.neowave.com/qow-archive.asp",
    "glossary": "https://www.neowave.com/glossary/",
    "symmetrical_glossary_current": "https://www.neowave.com/glossary/symmetrical.asp",
    "x_wave_rules": "https://www.neowave.com/qow/qow-archive-7.asp",
    "x_wave_complexity": "https://www.neowave.com/qow/qow-archive-94.asp",
    "triangle_reverse_alternation": "https://www.neowave.com/qow/qow-archive-6.asp",
    "triangle_variations": "https://www.neowave.com/qow/qow-archive-16.asp",
    "triangle_time": "https://www.neowave.com/qow/qow-archive-411.asp",
    "triangle_thrust_time": "https://www.neowave.com/qow/qow-archive-5161.asp",
    "flat_b_time": "https://www.neowave.com/qow/qow-archive-2.asp",
    "running_c_minimum": "https://www.neowave.com/qow/qow-archive-21.asp",
    "triangle_not_triangle_2006": "https://www.neowave.com/qow/qow-archive-98.asp",
    "triangle_not_triangle_2006_b": "https://www.neowave.com/qow/qow-archive-454.asp",
    "triangle_c_time_2012": "https://www.neowave.com/qow/qow-archive-1334.asp",
    "terminal_5_failure": "https://www.neowave.com/qow/qow-archive-43.asp",
    "wave2_triangle": "https://www.neowave.com/qow/qow-archive-4.asp",
    "diametric_5th_wave": "https://www.neowave.com/qow/qow-archive-50.asp",
    "reverse_logic": "https://www.neowave.com/qow/qow-archive-3976.asp",
    "reverse_logic_education": "https://www.neowave.com/neowave-rules-of-reverse-logic.asp",
    "post_pattern_thrust": "https://www.neowave.com/qow/qow-archive-5161.asp",
    "x_wave_override_2020": "https://www.neowave.com/qow/qow-archive-2324.asp",
    "x_wave_price_special": "https://www.neowave.com/qow/qow-archive-2350.asp",
    "x_wave_adjacent_complexity": "https://www.neowave.com/qow/qow-archive-94.asp",
    "complex_after_x_time": "https://www.neowave.com/qow/qow-archive-3687.asp",
    "back_to_back_same_degree": "https://www.neowave.com/qow/qow-archive-39.asp",
    "double_three_running_x": "https://www.neowave.com/qow/qow-archive-34.asp",
    "wave_chart": "https://www.neowave.com/what-is-neowave.asp",
    "symmetrical_latest_limits": "https://www.neowave.com/qow/qow-archive-4029.asp",
    "symmetrical_2024_current": "https://www.neowave.com/tradingblog/blog.asp?bid=190",
    "triangle_2024_extreme_alternation": "https://www.neowave.com/tradingblog/blog.asp?bid=195",
    "unknown_new_pattern_2024": "https://www.neowave.com/tradingblog/blog.asp?bid=191",
    "triangle_extraction_retired": "https://www.neowave.com/qow/qow-archive-923.asp",
    "triangle_embedded_2026": "https://www.neowave.com/tradingblog/blog.asp?bid=203",
    "triangle_b_size_2022": "https://www.neowave.com/qow/qow-archive-3730.asp",
    "triangle_e_nested_2009": "https://www.neowave.com/qow/qow-archive-852.asp",
    "triangle_db_overlap": "https://www.neowave.com/qow/qow-archive-2008.asp",
    "triangle_e_time_limit": "https://www.neowave.com/qow/qow-archive-883.asp",
    "leading_diagonal_exclusion": "https://www.neowave.com/qow/qow-archive-1645.asp",
    "adjacent_patterns_without_x": "https://www.neowave.com/qow/qow-archive-887.asp",
    "wave2_retracement": "https://www.neowave.com/qow/qow-archive-1079.asp",
    "unfinished_segment_time_limit": "https://www.neowave.com/qow/qow-archive-883.asp",
    "triangle_db_overlap_required": "https://www.neowave.com/qow/qow-archive-2008.asp",
    "triangle_contracting_leg_order": "https://www.neowave.com/qow/qow-archive-1658.asp",
    "triangle_early_abc_velocity": "https://www.neowave.com/qow/qow-archive-454.asp",
    "extension_rule_hard_requirement": "https://www.neowave.com/qow/qow-archive-1006.asp",
    "wave_a_time_limit": "https://www.neowave.com/qow/qow-archive-1075.asp",
    "flat_a_vs_b_current": "https://www.neowave.com/qow/qow-archive-3942.asp",
    "impulse_time_relationships": "https://www.neowave.com/qow/qow-archive-3592.asp",
    "terminal_time_relationships": "https://www.neowave.com/qow/qow-archive-3782.asp",
    "wave2_triangle_current": "https://www.neowave.com/qow/qow-archive-5174.asp",
    "triangle_thrust_magnitude": "https://www.neowave.com/qow/qow-archive-76.asp",
    "similarity_balance": "https://www.neowave.com/qow/qow-archive-78.asp",
}

@dataclass(frozen=True)
class Check:
    id: str
    status: str
    severity: str
    source_layer: str
    message: str
    data: Dict[str, Any]
    source_refs: Sequence[str] = ()


class ScreenResult(dict):
    @property
    def status(self): return self.get("status")


def _screen_result(x):
    return x if isinstance(x, ScreenResult) else ScreenResult(x)


CURRENT_PRECEDENCE = {
    # Explicit revision: the 2022 Diametric/Symmetrical Q&A replaces the older
    # Fibonacci-style Diametric adjacent-time screen as the active rule.
    "diametric_adjacent_time": {
        "active_source": SOURCE_MANIFEST["diametric_time_current_2022"],
        "superseded_sources": [SOURCE_MANIFEST["diametric_time_legacy_2009"]],
        "supersedes": SOURCE_MANIFEST["diametric_time_legacy_2009"],
        "precedence_mode": "EXPLICIT_REVISION",
        "active_rule": "adjacent Diametric wave times differ by about 0-15%",
        "legacy_status": "CONTEXT_ONLY",
    },
    # Explicit revision: January 2024 says time is not a consideration in
    # Symmetricals; retain the older 2022 price-similarity screen because the
    # later statement does not repeal that price rule.
    "symmetrical_time": {
        "active_source": SOURCE_MANIFEST["symmetrical_2024_current"],
        "superseded_sources": [SOURCE_MANIFEST["symmetrical_limits"]],
        "supersedes": SOURCE_MANIFEST["symmetrical_limits"],
        "precedence_mode": "EXPLICIT_REVISION",
        "active_rule": "time is not a hard consideration",
        "retained_sibling_rule": "same-direction price similarity remains active",
        "legacy_status": "CONTEXT_ONLY_FOR_TIME",
    },
    # A 2024 forecasting article illustrates extreme alternation in one
    # Triangle. It is not a dedicated universal rule publication, so it may
    # inform a low-authority diagnostic but must not override formal Q&A rules.
    "triangle_extreme_alternation": {
        "active_source": SOURCE_MANIFEST["triangle_2024_extreme_alternation"],
        "superseded_sources": [],
        "supersedes": None,
        "precedence_mode": "ILLUSTRATIVE_CONTEXT_ONLY",
        "active_rule": "one forecast example shows extreme alternation in a Triangle; not a universal hard-rule source",
        "legacy_status": "NON_BINDING_DIAGNOSTIC_ONLY",
    },
    # 2026 is corroborative rather than a replacement: an official example
    # explicitly places a Contracting Triangle inside wave-e of a larger Neutral.
    "triangle_embedded_2026": {
        "active_source": SOURCE_MANIFEST["triangle_embedded_2026"],
        "superseded_sources": [],
        "supersedes": "historical misconception that nesting is limited to wave-e of larger Triangles",
        "precedence_mode": "LATER_OFFICIAL_CORROBORATION",
        "active_rule": "larger Neutral Triangle may contain a Contracting Triangle in wave-e",
        "legacy_status": "RETAINED_AND_CORROBORATED",
    },
    # 2020 is an explicit book override for X-waves. It is the active root for
    # X-wave time/complexity/price constraints used below.
    "x_wave_2020_override": {
        "active_source": SOURCE_MANIFEST["x_wave_override_2020"],
        "superseded_sources": ["Mastering Elliott Wave book-era conflicting X-wave guidance"],
        "supersedes": "Mastering Elliott Wave book-era conflicting X-wave guidance",
        "precedence_mode": "EXPLICIT_REVISION",
        "active_rule": "X never exceeds prior A-B-C time, monowave count, or 161.8% price",
        "legacy_status": "OVERRIDDEN_WHERE_CONTRADICTORY",
    },
    # The Running Double-Three special case cannot override the later 2020 cap.
    "double_three_running_x": {
        "active_source": SOURCE_MANIFEST["x_wave_override_2020"],
        "legacy_special_case_source": SOURCE_MANIFEST["double_three_running_x"],
        "superseded_sources": ["legacy use of the longest-leg ratio as a substitute for whole-pattern X-wave limits"],
        "supersedes": "legacy use of the longest-leg ratio as a substitute for whole-pattern X-wave limits",
        "precedence_mode": "EXPLICIT_REVISION_WITH_COMPATIBLE_LEGACY_SUBRULE",
        "active_rule": "X <= 161.8% of prior ABC pattern price coverage, no longer in time, and no more monowaves; 138.2%-261.8% X/longest-leg relation remains only a compatible special-case diagnostic when all active X limits pass",
        "legacy_status": "PARTIALLY_SUPERSEDED_WHERE_CONTRADICTORY",
    },
    "pattern_a_time_limit": {
        "active_source": SOURCE_MANIFEST["wave_a_time_limit"],
        "superseded_sources": [],
        "supersedes": None,
        "precedence_mode": "GENERAL_PATTERN_TIME_RULE_SCOPED_SEPARATELY_FROM_SYMMETRICAL_SHAPE",
        "active_rule": "for applicable corrective families, A-time must be strictly less than B-time plus C-time; Symmetrical phase similarity is still not evaluated by time",
        "legacy_status": "ACTIVE_SEPARATE_GENERAL_TIME_RULE",
    },
}

def current_rule_precedence(rule_key):
    return dict(CURRENT_PRECEDENCE[rule_key])




def merge_current_rule_contract(base_contract: Mapping[str, Any], extension_layer: Mapping[str, Any], rule_key: str) -> dict[str, Any]:
    precedence=current_rule_precedence(rule_key)
    return apply_source_precedence(base_contract, extension_layer, active_source=precedence["active_source"], supersedes=precedence["supersedes"])

def _num(x: Any) -> Optional[float]:
    try:
        if x is None or isinstance(x, bool): return None
        y=float(x)
        return y if math.isfinite(y) else None
    except Exception:
        return None


def _ratio(a: Any, b: Any) -> Optional[float]:
    x,y=_num(a),_num(b)
    if x is None or y is None or y == 0: return None
    return abs(x)/abs(y)


def _mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs)/len(xs) if xs else None


def _cv(xs: Sequence[float]) -> Optional[float]:
    if not xs: return None
    m=_mean(xs)
    if m is None or m == 0: return None
    return (sum((x-m)**2 for x in xs)/len(xs))**0.5/abs(m)


def _ratios(values: Sequence[float]) -> List[float]:
    out=[]
    for a,b in zip(values, values[1:]):
        if b == 0: continue
        out.append(abs(a/b))
    return out


def _check(id_:str,status:str,severity:str,msg:str,data=None,refs=()):
    return Check(id_,status,severity,SOURCE_LAYER,msg,data or {},refs)


def complexity_state(monowaves: Any) -> Check:
    n=_num(monowaves)
    if n is None:
        return _check("CCM-COUNT","UNTESTABLE","MAJOR","Monowave count unavailable.")
    n=int(n)
    st="TOO_LOW" if n<13 else "TOO_HIGH" if n>55 else "IDEAL" if 21<=n<=34 else "ACCEPTABLE"
    return _check("CCM-COUNT","PASS" if st in {"IDEAL","ACCEPTABLE"} else "HOLD","HARD",
                  f"Chart complexity state: {st}.",{"monowaves":n,"state":st,"min":13,"max":55,"ideal":[21,34]},
                  (SOURCE_MANIFEST["top_down_5_step"],))


def diametric_complexity_escalation(monowaves: Any) -> Check:
    n=_num(monowaves)
    if n is None: return _check("DIA-CX","UNTESTABLE","MAJOR","Diametric chart complexity unavailable.")
    if n<=55:
        return _check("DIA-CX","PASS","MAJOR","Diametric complexity is within the official <=55-monowave diagnostic window.",{"monowaves":int(n)},(SOURCE_MANIFEST["diametric_time_legacy_2009"],))
    return _check("DIA-CX","HOLD","HARD","Official guidance says a Diametric with >55 monowaves should be reassessed one higher timeframe (about 5x larger).",{"monowaves":int(n),"reassess_factor":5},(SOURCE_MANIFEST["diametric_time_legacy_2009"],))


def select_main_trend_anchor(moves: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    candidates=[]
    for m in moves:
        p,t,v=_num(m.get("price_abs")),_num(m.get("time_units")),_num(m.get("violence"))
        if p is None and v is None: continue
        # No hidden weighting is claimed as a source rule. The input should
        # preferably contain an explicit comparable violence/intensity measure.
        score=(v if v is not None else 0.0)+(p if p is not None else 0.0)/max(t or 1.0,1.0)
        candidates.append((score,m))
    if not candidates: return {"status":"UNTESTABLE","reason":"No comparable move metrics supplied."}
    score,m=max(candidates,key=lambda x:x[0])
    return {"status":"PASS","selected":dict(m),"selection_score":score,
            "selection_basis":"largest/most violent supplied move","source_layer":SOURCE_LAYER,
            "source_ref":SOURCE_MANIFEST["top_down_5_step"]}


def parent_directed_mtf(timeframes: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    ordered=sorted(timeframes,key=lambda x:_num(x.get("degree_rank")) if _num(x.get("degree_rank")) is not None else -1,reverse=True)
    if len(ordered)<2: return {"status":"UNTESTABLE","reason":"At least two degree-ranked timeframes required."}
    checks=[]
    for parent,child in zip(ordered,ordered[1:]):
        ps,declared=parent.get("structure_id"),child.get("inherited_parent_structure_id")
        checks.append({"parent":parent.get("timeframe"),"child":child.get("timeframe"),"parent_structure":ps,"child_structure":child.get("structure_id"),"inherited":declared,
                       "status":"PASS" if declared==ps else "FAIL"})
    return {"status":"PASS" if all(c["status"]=="PASS" for c in checks) else "FAIL","checks":checks,
            "rule":"higher-degree structure directs lower-degree migration","source_layer":SOURCE_LAYER,
            "source_ref":SOURCE_MANIFEST["chapter3_update_2021"]}


def structural_price_time_measurement(pattern: Mapping[str, Any]) -> Dict[str, Any]:
    p0,p1=pattern.get("structural_start_price"),pattern.get("structural_end_price")
    t0,t1=pattern.get("time_lowhigh_start"),pattern.get("time_lowhigh_end")
    return {"price":{"start":p0,"end":p1,"basis":"structural endpoints"},
            "time":{"start":t0,"end":t1,"basis":"nearest material high/low to structural endpoints"},
            "status":"PASS" if all(_num(x) is not None for x in (p0,p1,t0,t1)) else "UNTESTABLE",
            "source_layer":SOURCE_LAYER,"source_ref":"official Q&A corpus — structural price/time measurement"}


def reliability_matrix(evidence: Mapping[str, Any]) -> Dict[str, Any]:
    keys=["price_degree","time_degree","price_consumption","time_consumption","post_pattern_behavior"]
    out={k:str(evidence.get(k,"UNTESTABLE")).upper() for k in keys}
    hard_fail=any(v=="FAIL" for v in out.values())
    return {"status":"FAIL" if hard_fail else ("PASS" if all(v=="PASS" for v in out.values()) else "PENDING"),"checks":out,"source_layer":SOURCE_LAYER}


def final_leg_standard_limits(family: str, legs: Sequence[Mapping[str,Any]]) -> Check:
    family=family.lower()
    if len(legs)<3: return _check("SPT-STANDARD","UNTESTABLE","MAJOR","At least three legs required.")
    p=[_num(x.get("price_abs")) for x in legs]
    t=[_num(x.get("time_units")) for x in legs]
    if any(x is None for x in p+t): return _check("SPT-STANDARD","UNTESTABLE","MAJOR","Price/time operands incomplete.")
    if family in {"flat","zigzag"}:
        price_cap=1.618*max(p[0],p[1])
        time_cap=t[0]+t[1]
        ok=p[2] <= price_cap and t[2] <= time_cap
        return _check("SPT-FZ", "PASS" if ok else "FAIL","HARD","Flat/Zigzag final-leg standard price/time limits.",
                      {"c_price":p[2],"price_cap":price_cap,"c_time":t[2],"time_cap":time_cap},(SOURCE_MANIFEST["supplemental_price_time"],))
    if family=="triangle":
        start_price=_num(legs[0].get("pattern_start_price"))
        end_c_price=_num(legs[2].get("pattern_end_price"))
        time_cap=t[1]+t[2]+t[3] if len(t)>=4 else None
        if start_price is None or end_c_price is None or time_cap is None:
            return _check("SPT-TRI","UNTESTABLE","MAJOR","Triangle final-leg limit requires structural A-start/C-end price endpoints plus B+C+D time operands.", {"price_cap_rule":"161.8% of start-A to end-C distance","time_cap_rule":"B+C+D"}, (SOURCE_MANIFEST["supplemental_price_time"],))
        c_to_e_abs=abs(end_c_price - start_price)
        e_price=abs(p[4]) if len(p)>4 else None
        if e_price is None:
            return _check("SPT-TRI","UNTESTABLE","MAJOR","Triangle E price operand missing.", refs=(SOURCE_MANIFEST["supplemental_price_time"],))
        price_cap=1.618*c_to_e_abs
        e_time=t[4] if len(t)>4 else None
        if e_time is None:
            return _check("SPT-TRI","UNTESTABLE","MAJOR","Triangle E time operand missing.", refs=(SOURCE_MANIFEST["supplemental_price_time"],))
        ok=e_price <= price_cap and e_time <= time_cap
        return _check("SPT-TRI","PASS" if ok else "FAIL","HARD","Triangle E standard price/time limits using structural A-start to C-end price distance.", {"start_A_price":start_price,"end_C_price":end_c_price,"E_price":e_price,"price_cap":price_cap,"E_time":e_time,"time_cap":time_cap}, (SOURCE_MANIFEST["supplemental_price_time"],))
    if family=="diametric" and len(p)>=7:
        ok=p[6] <= 1.618*p[4] and t[6] <= t[3]+t[4]+t[5]
        return _check("SPT-DIA","PASS" if ok else "FAIL","HARD","Diametric G standard price/time limit.",{"g_price":p[6],"price_cap":1.618*p[4],"g_time":t[6],"time_cap":t[3]+t[4]+t[5]},(SOURCE_MANIFEST["supplemental_price_time"],))
    if family=="symmetrical" and len(p)>=9:
        ok=p[8] <= 1.618*p[6] and t[8] <= t[5]+t[6]+t[7]
        return _check("SPT-SYM","PASS" if ok else "FAIL","HARD","Symmetrical I standard price/time limit.",{"i_price":p[8],"price_cap":1.618*p[6],"i_time":t[8],"time_cap":t[5]+t[6]+t[7]},(SOURCE_MANIFEST["supplemental_price_time"],))
    return _check("SPT-STANDARD","NOT_APPLICABLE","CONTEXTUAL","No standard final-leg rule registered for this family.")


def supplemental_price_time(family: str, legs: Sequence[Mapping[str,Any]]|None=None, terminal=False) -> Check:
    if isinstance(family, Mapping) and legs is None:
        payload=family; family=str(payload.get("family", "")); legs=payload.get("legs") or payload.get("waves") or []
    family=family.lower()
    standard=final_leg_standard_limits(family,legs)
    if standard.status=="PASS" or standard.status=="UNTESTABLE" or family not in {"triangle","terminal"}:
        return _check("SPT-EXCEPTION","NOT_APPLICABLE" if family not in {"triangle","terminal"} else "PENDING","MAJOR",
                      "Supplemental Price & Time is reserved for Triangle/Terminal final-leg behavior and only after the standard analysis is exhausted.",{"standard_status":standard.status},(SOURCE_MANIFEST["supplemental_price_time"],))
    # The official term is intentionally a qualitative 'slight push'; no
    # percentage allowance is invented here.
    return _check("SPT-EXCEPTION","CANDIDATE","MAJOR","Triangle/Terminal final-leg extension beyond normal price/time limits can be treated as Supplemental Price & Time; magnitude remains source-qualitative and must be reviewed in context.",{"standard_status":standard.status},(SOURCE_MANIFEST["supplemental_price_time"],))



def x_wave_screen(context: Mapping[str, Any]) -> Check:
    """Current post-book X-wave rule set.

    The 2020 official Q&A explicitly overrides conflicting book-era X-wave
    guidance: X must not take more time, contain more monowaves, or exceed
    161.8% of the preceding A-B-C in price. Older minimum-balance diagnostics
    remain supporting evidence only. This function is candidate-only.
    """
    prior=context.get("before") or {}
    after=context.get("after") or {}
    x=context.get("x") or {}
    before_price=_num(prior.get("price_coverage"))
    before_time=_num(prior.get("time_units"))
    before_mono=_num(prior.get("monowaves"))
    xp,xt,xc=_num(x.get("price_coverage", x.get("price_abs"))),_num(x.get("time_units")),_num(x.get("complexity"))
    if before_price is None or before_time is None or before_mono is None or xp is None or xt is None:
        return _check("XW-2020-EVID","UNTESTABLE","MAJOR","Current X-wave rules require prior A-B-C price/time/monowave totals and comparable X-wave operands.",refs=(SOURCE_MANIFEST["x_wave_override_2020"],))
    hard=[]
    if xt > before_time: hard.append("X-wave must never consume more time than the prior A-B-C")
    xmono=_num(x.get("monowaves"))
    if xmono is not None and xmono > before_mono: hard.append("X-wave must never contain more monowaves than the prior A-B-C")
    if xp > 1.618*before_price: hard.append("X-wave must never exceed 161.8% of prior A-B-C price coverage")
    ratio=xp/before_price if before_price else None
    prior_family=str(prior.get("family","")).lower()
    similar_price = ratio is not None and .618 <= ratio <= 1.0
    if similar_price and prior_family != "expanding_triangle":
        hard.append("Only an expanding Triangle permits an X-wave price similar to the preceding standard pattern")
    # Historical/current supporting checks: X cannot exceed the complexity of the surrounding corrections.
    surrounding=[]
    for phase in (prior,after):
        c=_num(phase.get("complexity"))
        if c is not None: surrounding.append(c)
    if xc is not None and surrounding and xc > max(surrounding):
        hard.append("X-wave complexity cannot exceed the surrounding correction")
    return _check("XW-2020-RULESET","FAIL" if hard else "CANDIDATE","HARD" if hard else "MAJOR",
                  "Current post-book X-wave eligibility screen.",
                  {"hard_failures":hard,"prior_price":before_price,"x_price":xp,"price_ratio":ratio,
                   "prior_time":before_time,"x_time":xt,"prior_monowaves":before_mono,"x_monowaves":xmono,
                   "prior_family":prior_family,"similar_price_exception":"expanding_triangle_only"},
                  (SOURCE_MANIFEST["x_wave_override_2020"],SOURCE_MANIFEST["x_wave_price_special"],SOURCE_MANIFEST["x_wave_adjacent_complexity"]))


def complex_after_x_time_screen(context: Mapping[str,Any]) -> Check:
    before=_num(context.get("before_time")); after=_num(context.get("after_time")); first_family=str(context.get("before_family","")).lower(); second_family=str(context.get("after_family","")).lower()
    if before is None or after is None:
        return _check("CX-AFTER-X-TIME","UNTESTABLE","MAJOR","Pre/post-X correction times required.",refs=(SOURCE_MANIFEST["complex_after_x_time"],))
    if first_family == "triangle" and second_family in {"flat","zigzag"}:
        status="CANDIDATE" if after < before else "PENDING"
        return _check("CX-AFTER-X-TIME",status,"MAJOR","A Flat/Zigzag phase after a Triangle may take less time than the preceding Triangle phase.",{"before_time":before,"after_time":after},(SOURCE_MANIFEST["complex_after_x_time"],))
    return _check("CX-AFTER-X-TIME","PENDING","CONTEXTUAL","No specific post-book phase relationship asserted for this correction-family combination.",{"before_time":before,"after_time":after,"before_family":first_family,"after_family":second_family},(SOURCE_MANIFEST["complex_after_x_time"],))


def adjacent_patterns_without_x_screen(context: Mapping[str,Any]) -> Check:
    """Candidate-only adjudication for adjacent corrective patterns without an X-wave.

    Adjacency is not enough to force an X-wave. The caller must provide degree
    and containing-parent evidence. This helper deliberately refuses to infer
    parent degree or certify a composite correction from labels alone.
    """
    first_degree = context.get("first_degree")
    second_degree = context.get("second_degree")
    parent_ok = context.get("parent_sequence_consistent")
    parent_validated = context.get("parent_pattern_validated")
    if first_degree is None or second_degree is None:
        return _check("ADJACENT-NO-X", "UNTESTABLE", "MAJOR",
                      "Both pattern degrees and parent-sequence evidence are required; do not insert or suppress X-wave from adjacency alone.",
                      {"first_degree": first_degree, "second_degree": second_degree,
                       "parent_sequence_consistent": parent_ok, "parent_pattern_validated": parent_validated},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"],))
    different_degree = str(first_degree).strip().lower() != str(second_degree).strip().lower()
    # The answer does not say that different degrees alone permit adjacency.
    # Both formations must be accounted for as consecutive legs of the same
    # validated larger pattern (e.g. its A and B waves).
    if parent_ok is True and parent_validated is True:
        return _check("ADJACENT-NO-X", "CANDIDATE", "MAJOR",
                      "Adjacent corrective formations may omit a separate X only when both are explicitly compacted into consecutive legs of the same validated larger pattern; this is a candidate, not certification.",
                      {"first_degree": first_degree, "second_degree": second_degree,
                       "different_degree": different_degree, "parent_sequence_consistent": True,
                       "parent_pattern_validated": True, "parent_containment_required": True},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"],))
    if parent_ok is False or parent_validated is False:
        return _check("ADJACENT-NO-X", "PENDING", "MAJOR",
                      "The supplied parent evidence does not support compacting both formations into consecutive legs of one larger pattern; evaluate X-wave/degree alternatives instead of forcing either interpretation.",
                      {"first_degree": first_degree, "second_degree": second_degree,
                       "different_degree": different_degree, "parent_sequence_consistent": parent_ok,
                       "parent_pattern_validated": parent_validated},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"],))
    return _check("ADJACENT-NO-X", "UNTESTABLE", "MAJOR",
                  "Degrees alone do not establish adjacency without X-wave; validated parent containment and consecutive parent-leg evidence are required.",
                  {"first_degree": first_degree, "second_degree": second_degree,
                   "different_degree": different_degree, "parent_sequence_consistent": parent_ok,
                   "parent_pattern_validated": parent_validated},
                  (SOURCE_MANIFEST["adjacent_patterns_without_x"],))


def x_wave_after_flat_screen(context: Mapping[str, Any]) -> Check:
    """QOW 887 Flat/X timing-price branches; candidate-only under current X rules.

    Case 1 uses explicit retracement of the Flat and elapsed time. Case 2 is a
    Running Double-Three branch with X larger than the Flat and nominally near
    161.8%; the source calls that size 'around' 161.8%, so no false hard band is
    invented. The current post-book X-wave screen remains independently binding.
    """
    flat_time = _num(context.get("flat_time"))
    x_time = _num(context.get("x_time"))
    flat_price = _num(context.get("flat_price_coverage"))
    x_price = _num(context.get("x_price_coverage"))
    retracement = _num(context.get("retracement_of_flat_pct"))
    running_double_three = context.get("running_double_three") is True
    if any(v is None or v <= 0 for v in (flat_time, x_time, flat_price, x_price)):
        return _check("X-AFTER-FLAT", "UNTESTABLE", "MAJOR",
                      "Positive Flat/X price coverage and duration are required. Case 1 additionally requires explicit Flat retracement percentage.",
                      {"required_operands": ["flat_time", "x_time", "flat_price_coverage", "x_price_coverage", "retracement_of_flat_pct (case 1)"],
                       "running_double_three": running_double_three},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"], SOURCE_MANIFEST["x_wave_override_2020"]))
    time_ratio = x_time / flat_time
    time_ok = (1.0 / 3.0) <= time_ratio <= 0.99
    if not time_ok:
        return _check("X-AFTER-FLAT", "FAIL", "HARD",
                      "QOW 887 Flat/X cases require X duration from one-third through 99% of the Flat duration.",
                      {"x_to_flat_time": time_ratio, "required_time_ratio": [1.0/3.0, 0.99]},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"],))
    if retracement is not None and retracement < 61.8:
        return _check("X-AFTER-FLAT", "CANDIDATE", "MAJOR",
                      "The ordinary post-Flat X branch is plausible when X retraces less than 61.8% of the Flat and lasts 33%-99% of Flat time; current X-wave limits must also pass.",
                      {"case": "ORDINARY_X_AFTER_FLAT", "retracement_of_flat_pct": retracement,
                       "x_to_flat_time": time_ratio, "current_x_wave_gate_still_required": True},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"], SOURCE_MANIFEST["x_wave_override_2020"]))
    price_ratio = x_price / flat_price
    if running_double_three and price_ratio > 1.0 and price_ratio <= 1.618 + 1e-9:
        return _check("X-AFTER-FLAT", "CANDIDATE", "MAJOR",
                      "Possible Running Double-Three X branch: X is larger than the Flat and near the source's nominal 161.8% relationship, with X time 33%-99% of Flat time. This approximate guidance is diagnostic; the current X-wave gate remains required.",
                      {"case": "RUNNING_DOUBLE_THREE_X", "x_to_flat_price": price_ratio,
                       "nominal_source_price_ratio": 1.618, "x_to_flat_time": time_ratio,
                       "approximate_size_is_hard_band": False, "current_x_wave_gate_still_required": True},
                      (SOURCE_MANIFEST["adjacent_patterns_without_x"], SOURCE_MANIFEST["x_wave_override_2020"]))
    return _check("X-AFTER-FLAT", "PENDING", "MAJOR",
                  "The supplied Flat/X geometry does not establish either QOW 887 case; do not infer an X label without alternate-degree and current X-wave validation.",
                  {"retracement_of_flat_pct": retracement, "x_to_flat_price": price_ratio,
                   "x_to_flat_time": time_ratio, "running_double_three": running_double_three},
                  (SOURCE_MANIFEST["adjacent_patterns_without_x"], SOURCE_MANIFEST["x_wave_override_2020"]))


def similarity_balance_screen(first: Mapping[str,Any], second: Mapping[str,Any]) -> Check:
    """Check the official one-third price OR time Similarity & Balance test.

    This is a degree-candidacy diagnostic: when both ratios are below 1/3,
    the source says same-degree likelihood is very slim, not impossible.
    """
    p1,p2=_num(first.get("price_abs")),_num(second.get("price_abs"))
    t1,t2=_num(first.get("time_units")),_num(second.get("time_units"))
    if any(v is None or v <= 0 for v in (p1,p2,t1,t2)):
        return _check("SIM-BALANCE","UNTESTABLE","MAJOR","Positive price and time lengths are required for both adjacent waves.",
                      {"required_operands":["first.price_abs","second.price_abs","first.time_units","second.time_units"]},
                      (SOURCE_MANIFEST["similarity_balance"],))
    price_ratio=min(p1,p2)/max(p1,p2)
    time_ratio=min(t1,t2)/max(t1,t2)
    price_ok=price_ratio >= (1.0/3.0)
    time_ok=time_ratio >= (1.0/3.0)
    plausible=price_ok or time_ok
    return _check("SIM-BALANCE","CANDIDATE" if plausible else "PENDING","MAJOR",
                  "Adjacent same-degree candidates should satisfy at least one of price or time similarity (smaller/larger >= 1/3). If neither is satisfied, same-degree likelihood is very slim; reassess degree rather than automatically relabeling.",
                  {"first_price":p1,"second_price":p2,"first_time":t1,"second_time":t2,
                   "price_smaller_to_larger":price_ratio,"time_smaller_to_larger":time_ratio,
                   "price_similarity_pass":price_ok,"time_similarity_pass":time_ok,
                   "same_degree_candidate_plausible":plausible,"both_below_one_third_means_impossible":False,
                   "threshold_is_source_rule":True},(SOURCE_MANIFEST["similarity_balance"],))


def back_to_back_same_degree_screen(context: Mapping[str,Any]) -> Check:
    first=context.get("first") or {}; second=context.get("second") or {}
    same_degree=bool(context.get("same_degree",True))
    if not same_degree:
        return _check("B2B-SAME-DEGREE","NOT_APPLICABLE","CONTEXTUAL","Back-to-back rule is informative only for same-Degree adjacent patterns.",refs=(SOURCE_MANIFEST["back_to_back_same_degree"],))
    ftype=str(first.get("type","")).lower(); stype=str(second.get("type","")).lower()
    fp,ft,sp,st=map(lambda x:_num(x),[first.get("price_coverage"),first.get("time_units"),second.get("price_coverage"),second.get("time_units")])
    if None in {fp,ft,sp,st}:
        return _check("B2B-SAME-DEGREE","UNTESTABLE","MAJOR","Same-Degree adjacent pattern price/time operands required.",refs=(SOURCE_MANIFEST["back_to_back_same_degree"],))
    smaller_ratio=min(sp,fp)/max(sp,fp) if max(sp,fp) else None
    smaller_time=min(st,ft)/max(st,ft) if max(st,ft) else None
    return _check("B2B-SAME-DEGREE","CANDIDATE","MAJOR","Same-Degree back-to-back pattern diagnostic; markedly smaller second correction increases X-wave likelihood, while same-size patterns may be adjacent without X.",
                  {"first_type":ftype,"second_type":stype,"price_similarity":smaller_ratio,"time_similarity":smaller_time,"x_likelihood_hint":"higher when second >= 1/3 of larger only if materially smaller; no automatic X label"},(SOURCE_MANIFEST["back_to_back_same_degree"],))


def triangle_reverse_alternation_screen(waves: Sequence[Mapping[str,Any]]) -> Check:
    if len(waves)!=5:
        return _check("TRI-ALT","UNTESTABLE","MAJOR","Five A-B-C-D-E legs are required.",refs=(SOURCE_MANIFEST["triangle_reverse_alternation"],))
    p,t,c=_wave_arrays(waves)
    if any(v is None for v in p+t):
        return _check("TRI-ALT","UNTESTABLE","MAJOR","A-D price/time operands incomplete.",refs=(SOURCE_MANIFEST["triangle_reverse_alternation"],))
    # Structure is determined only by A/C/E; alternation is a separate diagnostic.
    a,cw,e=p[0],p[2],p[4]; b,d=p[1],p[3]
    family={0:"contracting",1:"neutral",2:"expanding"}[ [a,cw,e].index(max(a,cw,e)) ]
    bt,dt=t[1],t[3]
    # Source hierarchy: B/D alternation is a separate diagnostic and may occur
    # by price, time, complexity or structure. It does not define Triangle type.
    c_b = _num(waves[1].get("complexity")); c_d = _num(waves[3].get("complexity"))
    structure_b = str(waves[1].get("structure_signature", "")).strip().lower()
    structure_d = str(waves[3].get("structure_signature", "")).strip().lower()
    price_standard = (b >= d) if family=="contracting" else (b <= d)
    price_reverse = (b <= d) if family=="contracting" else (b >= d)
    if family=="neutral":
        price_standard = b <= d
        price_reverse = b >= d
    time_standard = bt >= dt
    time_reverse = bt <= dt
    complexity_standard = (c_b is not None and c_d is not None and c_b >= c_d)
    complexity_reverse = (c_b is not None and c_d is not None and c_b <= c_d)
    structure_standard = bool(structure_b and structure_d and structure_b == structure_d)
    structure_reverse = bool(structure_b and structure_d and structure_b != structure_d)
    standard_axes = [price_standard, time_standard, complexity_standard, structure_standard]
    reverse_axes = [price_reverse, time_reverse, complexity_reverse, structure_reverse]
    standard = any(standard_axes)
    reverse = any(reverse_axes)
    b_small_a = b/a < .618 if a else False
    status="CANDIDATE" if (standard or reverse) else "PENDING"
    return _check("TRI-ALT",status,"MAJOR","Triangle standard/reverse alternation diagnostic; alternation does not define the Triangle family.",
                  {"family":family,"b_price":b,"d_price":d,"b_time":bt,"d_time":dt,"standard":standard,"reverse":reverse,
                   "standard_axes":{"price":price_standard,"time":time_standard,"complexity":complexity_standard,"structure":structure_standard},
                   "reverse_axes":{"price":price_reverse,"time":time_reverse,"complexity":complexity_reverse,"structure":structure_reverse},
                   "category_basis":"largest price among A,C,E only","alternation_basis":"any supported axis; B/D do not determine family"},
                  (SOURCE_MANIFEST["triangle_reverse_alternation"],SOURCE_MANIFEST["triangle_variations"]))


def triangle_time_behavior_screen(waves: Sequence[Mapping[str,Any]]) -> Check:
    if len(waves)!=5:
        return _check("TRI-TIME","UNTESTABLE","MAJOR","Five Triangle legs required.",refs=(SOURCE_MANIFEST["triangle_time"],))
    p,t,c=_wave_arrays(waves)
    if any(v is None for v in p+t):
        return _check("TRI-TIME","UNTESTABLE","MAJOR","Triangle price/time operands incomplete.",refs=(SOURCE_MANIFEST["triangle_time"],))
    family={0:"contracting",1:"neutral",2:"expanding"}[ [p[0],p[2],p[4]].index(max(p[0],p[2],p[4])) ]
    violent_a=(p[0]/t[0]) >= max(p[i]/t[i] for i in range(5)) if all(ti>0 for ti in t) else None
    b_less_time_than_a=t[1] < t[0]
    b_less_price_than_a=p[1] < 0.618*p[0]
    rules={
        "contracting":{"a_most_violent":True,"c_time_gt_a":t[2]>t[0],"b_less_time_than_a_requires_small_b":False},
        "expanding":{"a_most_violent":True,"c_time_gt_a":t[2]>t[0],"b_less_time_than_a_requires_small_b":b_less_price_than_a},
        "neutral":{"a_most_violent":"leeway","c_time_gt_a":"allowed","b_less_time_than_a_requires_small_b":b_less_price_than_a},
    }[family]
    return _check("TRI-TIME","CANDIDATE","MAJOR","Triangle time/violence diagnostic by current NEoWave category; later official material explicitly permits extreme alternation in Triangles.",
                   {"family":family,"a_most_violent_observed":violent_a,"rules":rules,"a_time":t[0],"c_time":t[2],"current_precedence":current_rule_precedence("triangle_extreme_alternation")},
                   (SOURCE_MANIFEST["neutral_triangle_time_rules"],SOURCE_MANIFEST["triangle_c_time_2012"],SOURCE_MANIFEST["triangle_early_diagnostic"],SOURCE_MANIFEST["triangle_2024_extreme_alternation"]))


def pattern_a_time_limit_screen(context: Mapping[str,Any]) -> Check:
    """Check A-time < B-time + C-time separately from pattern-shape similarity.

    This does not restore the older Symmetrical same-direction time-similarity
    rule that the January 2024 official update expressly removed.
    """
    family=str(context.get("family", context.get("pattern_family", ""))).strip().lower()
    supported={"flat","zigzag","triangle","diametric","symmetrical"}
    if family not in supported:
        return _check("A-TIME-LIMIT","NOT_APPLICABLE","CONTEXTUAL","The A-versus-B+C time rule is scoped to the listed corrective families.",
                      {"family":family,"supported_families":sorted(supported)},(SOURCE_MANIFEST["wave_a_time_limit"],))
    a=_num(context.get("a_time")); b=_num(context.get("b_time")); c=_num(context.get("c_time"))
    if any(v is None or v < 0 for v in (a,b,c)) or (b is not None and c is not None and b+c <= 0):
        return _check("A-TIME-LIMIT","UNTESTABLE","MAJOR","Valid non-negative A/B/C time operands are required; B+C must be positive.",
                      {"family":family,"a_time":a,"b_time":b,"c_time":c},(SOURCE_MANIFEST["wave_a_time_limit"],))
    ok=a < b+c
    refs=(SOURCE_MANIFEST["wave_a_time_limit"],SOURCE_MANIFEST["symmetrical_2024_current"]) if family=="symmetrical" else (SOURCE_MANIFEST["wave_a_time_limit"],)
    return _check("A-TIME-LIMIT","CANDIDATE" if ok else "FAIL","HARD",
                  "General corrective-pattern rule: wave A cannot consume the combined time of B and C. This is separate from Symmetrical same-direction time similarity, which remains non-hard.",
                  {"family":family,"a_time":a,"b_time":b,"c_time":c,"b_plus_c_time":b+c,
                   "strict_inequality":"A_time < B_time + C_time",
                   "symmetrical_phase_similarity_time_is_hard":False},refs)


def flat_time_screen(waves: Sequence[Mapping[str,Any]]) -> Check:
    """Enforce current Flat A/B time ordering and retain non-hard diagnostics.

    The 2022 official clarification says wave-A must never take more time than
    wave-B in a Flat. The older time-limit Q&A remains a diagnostic for usual
    B/A ratios and the approximate C-time behavior when B is unusually long.
    """
    if len(waves)<3:
        return _check("FLAT-TIME","UNTESTABLE","MAJOR","A/B/C legs required.",refs=(SOURCE_MANIFEST["flat_b_time"],SOURCE_MANIFEST["flat_a_vs_b_current"]))
    p,t,c=_wave_arrays(waves[:3])
    if any(v is None or v < 0 for v in t) or t[0] <= 0:
        return _check("FLAT-TIME","UNTESTABLE","MAJOR","Valid positive A-time and non-negative B/C time operands required.",refs=(SOURCE_MANIFEST["flat_b_time"],SOURCE_MANIFEST["flat_a_vs_b_current"]))
    b_to_a=t[1]/t[0]
    c_vs_ab=t[2]/(t[0]+t[1]) if (t[0]+t[1]) else None
    # This is a hard Flat-family rule, not a rule about the usual B/A ratio.
    if t[0] >= t[1]:
        return _check("FLAT-TIME","FAIL","HARD","In a Flat, wave-A must take less time than wave-B. Reassess the wave-B endpoint/degree or reject the Flat count.",
                   {"a_time":t[0],"b_time":t[1],"c_time":t[2],"a_less_than_b_required":True,"b_to_a":b_to_a,
                    "normal_b_to_a":[2,4],"suspicious_b_to_a_above":5,"strong_suspicion_b_to_a_above":7,"c_half_ab_target":0.5},
                   (SOURCE_MANIFEST["flat_b_time"],SOURCE_MANIFEST["flat_a_vs_b_current"]))
    return _check("FLAT-TIME","CANDIDATE","MAJOR","Flat A/B order satisfies the hard A-time < B-time requirement. B normally takes 2–4x A; >5–7x is suspicious but has no absolute maximum, and a substantially long B suggests C-time around half of A+B.",
                   {"a_time":t[0],"b_time":t[1],"c_time":t[2],"a_less_than_b_required":True,"b_to_a":b_to_a,"c_to_ab":c_vs_ab,
                    "normal_b_to_a":[2,4],"suspicious_b_to_a_above":5,"strong_suspicion_b_to_a_above":7,"c_half_ab_target":0.5,
                    "diagnostic_thresholds_are_hard_rules":False},
                   (SOURCE_MANIFEST["flat_b_time"],SOURCE_MANIFEST["flat_a_vs_b_current"]))


def impulse_time_relationship_screen(waves: Sequence[Mapping[str,Any]], impulse_type: str = "trending_impulse") -> Check:
    """Apply the explicit standard-vs-Terminal impulse timing envelope.

    This is a candidate screen. Missing overlap/degree evidence cannot be
    converted into a pass, and a returned CANDIDATE is not structural
    certification.
    """
    kind=str(impulse_type or "trending_impulse").strip().lower().replace("-", "_").replace(" ", "_")
    terminal=kind in {"terminal", "terminal_impulse", "terminal_impulsion"}
    if kind not in {"impulse", "impulsion", "trending", "trending_impulse", "standard_impulse", "standard_impulsion", "terminal", "terminal_impulse", "terminal_impulsion"}:
        return _check("IMPULSE-TIME","NOT_APPLICABLE","CONTEXTUAL","Impulse time screen requires a recognized standard or Terminal impulse type.",{"impulse_type":kind},(SOURCE_MANIFEST["impulse_time_relationships"],SOURCE_MANIFEST["terminal_time_relationships"]))
    if len(waves)!=5:
        return _check("IMPULSE-TIME","UNTESTABLE","MAJOR","Five wave legs (1–5) are required.",{"wave_count":len(waves)},(SOURCE_MANIFEST["impulse_time_relationships"],SOURCE_MANIFEST["terminal_time_relationships"]))
    p,t,c=_wave_arrays(waves)
    if any(v is None or v <= 0 for v in t):
        return _check("IMPULSE-TIME","UNTESTABLE","MAJOR","All five positive wave-duration operands are required.",{"times":t},(SOURCE_MANIFEST["impulse_time_relationships"],SOURCE_MANIFEST["terminal_time_relationships"]))
    if any(v is None or v < 0 for v in p):
        return _check("IMPULSE-TIME","UNTESTABLE","MAJOR","All five non-negative wave-price operands are required.",{"prices":p},(SOURCE_MANIFEST["impulse_time_relationships"],SOURCE_MANIFEST["terminal_time_relationships"]))

    hard=[]; warnings=[]
    ratios={"w2_to_w1":t[1]/t[0],"w4_to_w3":t[3]/t[2]}
    if terminal:
        for key,ratio in ratios.items():
            if ratio > 5.0:
                warnings.append(f"Terminal {key} time ratio exceeds 500%; official guidance says it probably should not exceed 500%, which is a strong diagnostic rather than an absolute hard prohibition")
            elif ratio > 3.0:
                warnings.append(f"Terminal {key} time ratio is above 300%; official guidance says it probably should not exceed 500%")
    else:
        if t[1] < t[0]: hard.append("In a standard/trending impulse, wave-2 time must equal or exceed wave-1 time")
        if t[1] > 3.0*t[0]: hard.append("In a standard/trending impulse, wave-2 time must not exceed 300% of wave-1 time")
        if t[3] < t[2]: hard.append("In a standard/trending impulse, wave-4 time must equal or exceed wave-3 time")
        if t[3] > 3.0*t[2]: hard.append("In a standard/trending impulse, wave-4 time must not exceed 300% of wave-3 time")

    if p[2] <= min(p[0],p[4]):
        hard.append("Wave-3 cannot be the shortest of trending waves 1, 3 and 5")

    overlap=None
    # Preserve a caller's explicit calculation when provided.
    for src in (waves[1], waves[3]):
        if isinstance(src,Mapping) and isinstance(src.get("wave2_wave4_overlap"), bool):
            overlap=src.get("wave2_wave4_overlap"); break
    if overlap is None:
        a,b=waves[1],waves[3]
        def _price_range(w):
            if not isinstance(w,Mapping): return None
            low=_num(w.get("price_low",w.get("low_price",w.get("low"))))
            high=_num(w.get("price_high",w.get("high_price",w.get("high"))))
            if low is None or high is None: return None
            return (min(low,high),max(low,high))
        r2,r4=_price_range(a),_price_range(b)
        if r2 and r4:
            overlap=not (r2[1] < r4[0] or r4[1] < r2[0])

    if overlap is None:
        warnings.append("Wave-2/wave-4 price-overlap evidence was not supplied")
    elif terminal and not overlap:
        hard.append("A Terminal impulse requires wave-2 and wave-4 price-range overlap")
    elif not terminal and overlap:
        hard.append("A standard/trending impulse forbids wave-2/wave-4 price-range overlap")

    # Rule of alternation: wave-2 and wave-4 differ in at least one of price,
    # time or complexity. Exact numeric equality is tested only where provided.
    compared=[]
    for name,idx in (("price",1),("time",1),("complexity",1)):
        if name=="price": v2,v4=p[1],p[3]
        elif name=="time": v2,v4=t[1],t[3]
        else: v2,v4=c[1],c[3]
        if v2 is not None and v4 is not None: compared.append((name,v2,v4))
    alternation_diff=any(v2 != v4 for _,v2,v4 in compared)
    if not alternation_diff:
        if len(compared)==3:
            hard.append("Wave-2 and wave-4 must differ in at least one of price, time or complexity")
        else:
            warnings.append("Insufficient wave-2/wave-4 measurements to verify alternation")

    if hard:
        status="FAIL"
    elif warnings:
        status="UNTESTABLE"
    else:
        status="CANDIDATE"
    return _check("IMPULSE-TIME",status,"HARD" if hard else "MAJOR",
                  "Standard and Terminal impulse timing/overlap rules screened under separate rule branches.",
                  {"impulse_type":"terminal" if terminal else "standard_trending","time_ratios":ratios,
                   "wave3_not_shortest":p[2] > min(p[0],p[4]),"wave2_wave4_overlap":overlap,
                   "w2_w4_compared_axes":[x[0] for x in compared],"w2_w4_differ_in_price_time_or_complexity":alternation_diff,
                   "warnings":warnings,"hard_failures":hard,"rule_source_is_hard_for_standard_and_terminal_limits":True},
                  (SOURCE_MANIFEST["impulse_time_relationships"],SOURCE_MANIFEST["terminal_time_relationships"]))


def wave2_retracement_screen(context: Mapping[str,Any]) -> Check:
    """Screen the sourced Wave-2 retracement envelopes by parent type and subdivision.

    Ratio inputs are fractions (0.618 means 61.8%), never percentages. This is
    candidate evidence only; parent type and the wave-2/4 overlap definition
    must be supplied explicitly.
    """
    parent=str(context.get("parent_type","")).strip().lower().replace("-","_").replace(" ","_")
    form=str(context.get("subdivision","monowave")).strip().lower()
    overlap=context.get("wave2_wave4_overlap")
    standard={"standard","trending","trending_impulse","trending_impulsion","standard_impulse","standard_impulsion","impulse","impulsion"}
    terminal={"terminal","terminal_impulse","terminal_impulsion"}
    if parent not in standard|terminal:
        return _check("W2-RETRACE","UNTESTABLE","MAJOR","Recognized standard/trending versus Terminal parent type is required.",{"parent_type":parent},(SOURCE_MANIFEST["wave2_retracement"],))
    if overlap is not True and overlap is not False:
        return _check("W2-RETRACE","UNTESTABLE","MAJOR","Explicit wave-2/wave-4 price-range overlap evidence is required.",{"wave2_wave4_overlap":None},(SOURCE_MANIFEST["wave2_retracement"],))
    is_terminal=parent in terminal
    if is_terminal and not overlap:
        return _check("W2-RETRACE","FAIL","HARD","Terminal parent identity conflicts with the source requirement that waves 2 and 4 overlap in price.",{"parent_type":parent,"wave2_wave4_overlap":False},(SOURCE_MANIFEST["wave2_retracement"],))
    if not is_terminal and overlap:
        return _check("W2-RETRACE","FAIL","HARD","Standard/trending parent identity conflicts with the source requirement that waves 2 and 4 do not overlap in price.",{"parent_type":parent,"wave2_wave4_overlap":True},(SOURCE_MANIFEST["wave2_retracement"],))
    if form not in {"monowave","abc","subdivided_abc"}:
        return _check("W2-RETRACE","UNTESTABLE","MAJOR","Subdivision must be declared as monowave or abc.",{"subdivision":form},(SOURCE_MANIFEST["wave2_retracement"],))
    if form=="subdivided_abc": form="abc"
    ra=_num(context.get("wave2_a_retracement_ratio"))
    rc=_num(context.get("wave2_c_retracement_ratio"))
    total=_num(context.get("wave2_retracement_ratio"))
    if form=="monowave" and total is None:
        total=_num(context.get("retracement_ratio"))
    if form=="abc" and (ra is None or rc is None):
        return _check("W2-RETRACE","UNTESTABLE","MAJOR","ABC Wave-2 requires both A and C retracement ratios measured against Wave-1.",{"required_operands":["wave2_a_retracement_ratio","wave2_c_retracement_ratio"]},(SOURCE_MANIFEST["wave2_retracement"],))
    if form=="monowave" and total is None:
        return _check("W2-RETRACE","UNTESTABLE","MAJOR","Monowave Wave-2 retracement ratio measured against Wave-1 is required.",{"required_operands":["wave2_retracement_ratio"]},(SOURCE_MANIFEST["wave2_retracement"],))
    ratios=[total] if form=="monowave" else [ra,rc]
    if any(v < 0 for v in ratios):
        return _check("W2-RETRACE","UNTESTABLE","MAJOR","Retracement ratios cannot be negative.",{"ratios":ratios},(SOURCE_MANIFEST["wave2_retracement"],))
    hard=[]; warnings=[]
    if not is_terminal:
        if form=="monowave" and total>0.618+1e-9:
            hard.append("Trending/standard monowave Wave-2 must not retrace more than 61.8% of Wave-1")
        if form=="abc":
            if rc>0.618+1e-9:
                hard.append("Trending/standard ABC Wave-2 requires Wave-C to finish at or below 61.8% of Wave-1")
            if ra>0.618+1e-9:
                warnings.append("Trending/standard ABC Wave-2 Wave-A above 61.8% is permitted only as a rare exception; confirm Wave-C finishes at or below 61.8%")
    else:
        for label,ratio in zip(("Wave-2","Wave-2 A","Wave-2 C"),ratios):
            if ratio>=1.0-1e-9:
                hard.append(f"Terminal {label} cannot retrace 100% or more of Wave-1")
            elif ratio>=0.99:
                warnings.append(f"Terminal {label} retracement approaches 99%; source allows up to 99%, never 100% or more")
    status="FAIL" if hard else ("UNTESTABLE" if warnings else "CANDIDATE")
    return _check("W2-RETRACE",status,"HARD" if hard else "MAJOR",
                  "Wave-2 price retracement envelope screened by parent type and subdivision; candidate evidence only.",
                  {"parent_type":"terminal" if is_terminal else "standard_trending","subdivision":form,
                   "wave2_retracement_ratio":total,"wave2_a_retracement_ratio":ra,"wave2_c_retracement_ratio":rc,
                   "wave2_wave4_overlap":overlap,"standard_limit":0.618,"terminal_absolute_ceiling_exclusive":1.0,
                   "terminal_99pct_is_strong_diagnostic":True,"warnings":warnings,"hard_failures":hard},
                  (SOURCE_MANIFEST["wave2_retracement"],))


def unfinished_segment_time_cap_screen(context: Mapping[str,Any]) -> Check:
    """The unfinished segment in a pattern with >3 legs may not outlast the preceding three combined."""
    times=context.get("segment_times")
    if not isinstance(times,(list,tuple)) or len(times)<4:
        return _check("UNFINISHED-SEG-TIME","UNTESTABLE","MAJOR","At least four segment-duration values are required.",{"segment_times":times},(SOURCE_MANIFEST["unfinished_segment_time_limit"],))
    current_idx=context.get("current_index",len(times)-1)
    if not isinstance(current_idx,int) or current_idx<3 or current_idx>=len(times):
        return _check("UNFINISHED-SEG-TIME","UNTESTABLE","MAJOR","Current segment index must have at least three prior segments and be within the supplied sequence.",{"current_index":current_idx,"segment_count":len(times)},(SOURCE_MANIFEST["unfinished_segment_time_limit"],))
    if context.get("is_unfinished",True) is not True:
        return _check("UNFINISHED-SEG-TIME","NOT_APPLICABLE","CONTEXTUAL","Source timing cap applies to the current unfinished segment, not a completed segment retrospectively.",{"is_unfinished":False},(SOURCE_MANIFEST["unfinished_segment_time_limit"],))
    parsed=[_num(x) for x in times]
    if any(x is None or x<0 for x in parsed):
        return _check("UNFINISHED-SEG-TIME","UNTESTABLE","MAJOR","All segment durations must be present and non-negative.",{"segment_times":parsed},(SOURCE_MANIFEST["unfinished_segment_time_limit"],))
    current=parsed[current_idx]; prior=parsed[current_idx-3:current_idx]; cap=sum(prior)
    ok=current<=cap
    return _check("UNFINISHED-SEG-TIME","CANDIDATE" if ok else "FAIL","HARD",
                  "An unfinished segment in a pattern of more than three segments must not exceed the combined duration of the three preceding segments; exceedance suggests a higher-degree segment.",
                  {"current_index":current_idx,"current_time":current,"preceding_three_times":prior,"preceding_three_sum":cap,"within_time_cap":ok},
                  (SOURCE_MANIFEST["unfinished_segment_time_limit"],))


def triangle_family_geometry_screen(waves: Sequence[Mapping[str,Any]], declared_family: str | None = None) -> Check:
    """Enforce Triangle family A/C/E price ordering; B and D never define the family."""
    if len(waves) != 5:
        return _check("TRI-FAMILY-GEOMETRY", "UNTESTABLE", "MAJOR", "Exactly five A-E legs are required for Triangle family geometry.", refs=(SOURCE_MANIFEST["triangle_contracting_leg_order"], SOURCE_MANIFEST["triangle_classification"]))
    p, t, c = _wave_arrays(waves)
    a, cc, e = p[0], p[2], p[4]
    if any(v is None for v in (a, cc, e)) or min(a, cc, e) < 0:
        return _check("TRI-FAMILY-GEOMETRY", "UNTESTABLE", "MAJOR", "Valid non-negative A, C and E price lengths are required; B/D are excluded from family assignment.", {"A": a, "C": cc, "E": e}, (SOURCE_MANIFEST["triangle_contracting_leg_order"], SOURCE_MANIFEST["triangle_classification"]))
    if math.isclose(a, cc, rel_tol=1e-9, abs_tol=1e-9) or math.isclose(a, e, rel_tol=1e-9, abs_tol=1e-9) or math.isclose(cc, e, rel_tol=1e-9, abs_tol=1e-9):
        return _check("TRI-FAMILY-GEOMETRY", "UNTESTABLE", "MAJOR", "A/C/E largest-leg tie makes Triangle family assignment ambiguous; do not silently choose a family.", {"A":a,"C":cc,"E":e}, (SOURCE_MANIFEST["triangle_contracting_leg_order"], SOURCE_MANIFEST["triangle_classification"]))
    inferred = "contracting_triangle" if a >= cc and a >= e else ("neutral_triangle" if cc >= a and cc >= e else "expanding_triangle")
    declared = str(declared_family or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {"contracting": "contracting_triangle", "neutral": "neutral_triangle", "expanding": "expanding_triangle", "triangle": ""}
    declared = aliases.get(declared, declared)
    if declared and declared not in {"contracting_triangle", "neutral_triangle", "expanding_triangle"}:
        return _check("TRI-FAMILY-GEOMETRY", "UNTESTABLE", "MAJOR", "Declared family is not a recognized Triangle subtype.", {"declared_family": declared}, (SOURCE_MANIFEST["triangle_contracting_leg_order"],))
    hard = []
    if declared and declared != inferred:
        hard.append(f"Declared family {declared} conflicts with A/C/E-derived family {inferred}")
    if inferred == "contracting_triangle":
        if not (a >= cc and a >= e):
            hard.append("Contracting Triangle requires A to be largest among A/C/E")
        if not (e < a and e < cc):
            hard.append("Contracting Triangle requires E to be the shortest among A/C/E; E may still exceed D")
    elif inferred == "expanding_triangle":
        if not (e >= a and e >= cc):
            hard.append("Expanding Triangle requires E to be largest among A/C/E")
        if not (a < cc and a < e):
            hard.append("Expanding Triangle requires A to be shortest among A/C/E")
    else:
        if not (cc >= a and cc >= e):
            hard.append("Neutral Triangle requires C to be largest among A/C/E")
    status = "FAIL" if hard else "CANDIDATE"
    return _check("TRI-FAMILY-GEOMETRY", status, "HARD" if hard else "MAJOR",
                  "Triangle family derives from the largest A/C/E leg, then applies the family's required trend-leg ordering; B/D size does not determine family, and E exceeding D alone is not disqualifying.",
                  {"A": a, "C": cc, "E": e, "inferred_family": inferred, "declared_family": declared or None,
                   "b_d_determine_family": False, "contracting_e_may_exceed_d": True,
                   "hard_failures": hard}, (SOURCE_MANIFEST["triangle_contracting_leg_order"], SOURCE_MANIFEST["triangle_classification"]))


def triangle_db_overlap_screen(waves: Sequence[Mapping[str,Any]]) -> Check:
    """All Triangle families require some price-range overlap between B and D."""
    if len(waves)!=5:
        return _check("TRI-DB-OVERLAP","UNTESTABLE","MAJOR","Five A-E Triangle legs required.",refs=(SOURCE_MANIFEST["triangle_db_overlap_required"],))
    explicit=None
    for item in (waves[1],waves[3]):
        if isinstance(item,Mapping) and isinstance(item.get("overlap_with_b"),bool):
            explicit=item["overlap_with_b"]
        if isinstance(item,Mapping) and isinstance(item.get("wave_b_wave_d_overlap"),bool):
            explicit=item["wave_b_wave_d_overlap"]
    if explicit is None:
        def bounds(w):
            if not isinstance(w,Mapping): return None
            lo=_num(w.get("price_low",w.get("low_price",w.get("low"))))
            hi=_num(w.get("price_high",w.get("high_price",w.get("high"))))
            if lo is None or hi is None: return None
            return min(lo,hi),max(lo,hi)
        br,dr=bounds(waves[1]),bounds(waves[3])
        if br is not None and dr is not None:
            explicit=not (br[1] < dr[0] or dr[1] < br[0])
        else:
            return _check("TRI-DB-OVERLAP","UNTESTABLE","MAJOR","B and D price ranges or explicit overlap evidence are required; no assumption from pivot order alone.",{"b_range":br if 'br' in locals() else None,"d_range":dr if 'dr' in locals() else None},(SOURCE_MANIFEST["triangle_db_overlap_required"],))
    return _check("TRI-DB-OVERLAP","CANDIDATE" if explicit else "FAIL","HARD" if not explicit else "MAJOR",
                  "A portion of wave-D price range must overlap a portion of wave-B price range in Contracting, Expanding and Neutral Triangles; full engulfment is not mandatory.",
                  {"wave_b_wave_d_overlap":explicit,"full_b_range_engulfment_required":False},(SOURCE_MANIFEST["triangle_db_overlap_required"],))


def leading_diagonal_exclusion_screen(context: Mapping[str,Any]) -> Check:
    """NEoWave rejects leading diagonals in Wave-1 or Wave-A; require post-pattern confirmation."""
    label=str(context.get("pattern_label",context.get("child_family",""))).strip().lower().replace("-","_").replace(" ","_")
    position=str(context.get("position",context.get("wave_position",""))).strip().lower().replace("wave_","")
    is_leading=label in {"leading_diagonal","leading_diagonals","diagonal_leading"} or context.get("leading_diagonal") is True
    leading_position=position in {"1","a"}
    if not is_leading:
        return _check("LEADING-DIAGONAL-SCOPE","NOT_APPLICABLE","CONTEXTUAL","The exclusion applies only to a proposed leading-diagonal/Terminal label.",{"pattern_label":label,"position":position},(SOURCE_MANIFEST["leading_diagonal_exclusion"],))
    if not leading_position:
        return _check("LEADING-DIAGONAL-SCOPE","PENDING","MAJOR","The supplied context is not Wave-1 or Wave-A; do not generalize this specific leading-position exclusion to all Terminals.",{"pattern_label":label,"position":position},(SOURCE_MANIFEST["leading_diagonal_exclusion"],))
    return _check("LEADING-DIAGONAL-EXCLUSION","FAIL","HARD","Official NEoWave Q&A explicitly rejects leading diagonals (Terminal in Wave-1/Wave-A); all pattern labels also require defined post-pattern confirmation.",{"pattern_label":label,"position":position,"post_pattern_confirmation_required":True},(SOURCE_MANIFEST["leading_diagonal_exclusion"],))


def running_c_minimum_screen(context: Mapping[str,Any]) -> Check:
    """Enforce QOW 21's running-correction minimum; keep A-relative size typical only.

    C must be at least 161.8% of subwave b of running wave-B. For Flat/Zigzag
    contexts C is usually about 161.8% of A, but that is not a hard rule and
    the relationship need not carry through Triangles. A is optional context.
    """
    a=_num(context.get("wave_A_price"))
    b=_num(context.get("running_wave_B_subwave_b_price", context.get("running_B_subwave_price")))
    c=_num(context.get("wave_C_price"))
    if b is None or b <= 0 or c is None or c <= 0:
        return _check("RUN-C-MIN","UNTESTABLE","MAJOR","Positive price lengths for subwave b inside running wave-B and for C are required; A is optional supporting context.",
                      {"required_operands":["running_wave_B_subwave_b_price (legacy alias: running_B_subwave_price)","wave_C_price"],"optional_operands":["wave_A_price"]},
                      (SOURCE_MANIFEST["running_c_minimum"],))
    ratio=c/b
    ok=ratio >= 1.618 - 1e-9
    c_vs_a=(c/a) if a is not None and a > 0 else None
    return _check("RUN-C-MIN","CANDIDATE" if ok else "FAIL","HARD",
                   "In a running B-wave correction, C must be at least 161.8% of the price of subwave b of running wave-B. C is usually about 161.8% of A in Flat/Zigzag contexts, but that A-relative relationship is not a hard rule and need not carry through Triangles.",
                   {"c_vs_running_b_subwave_b":ratio,"c_vs_A":c_vs_a,"minimum_c_vs_running_b":1.618,
                    "running_b_minimum_satisfied":ok,"usual_c_vs_A":1.618,"c_vs_A_is_hard_rule":False,
                    "running_b_operand_semantics":"subwave b within running wave-B, not the total B-wave range"},
                   (SOURCE_MANIFEST["running_c_minimum"],))


def triangle_embedded_leg_screen(context: Mapping[str,Any]) -> Check:
    parent=str(context.get("parent_family","")).lower()
    child=str(context.get("child_family","")).lower()
    leg=str(context.get("leg","")).lower()
    allowed={
        "expanding":{"e":{"neutral_triangle","expanding_triangle"}},
        "contracting":{"e":{"contracting_triangle","neutral_triangle"}},
        "neutral":{"c":{"contracting_triangle","neutral_triangle","expanding_triangle"},
                   "e":{"contracting_triangle","neutral_triangle","expanding_triangle"}},
    }
    if parent not in allowed or leg not in allowed[parent]:
        return _check("TRI-EMBED","NOT_APPLICABLE","CONTEXTUAL","No current embedded-Triangle exception applies to the supplied context.",refs=(SOURCE_MANIFEST["triangle_embedded"],))
    ok=child in allowed[parent][leg]
    return _check("TRI-EMBED","CANDIDATE" if ok else "FAIL","MAJOR" if ok else "HARD",
                   "Post-book Triangle embedded-leg rule.",
                   {"parent_family":parent,"leg":leg,"child_family":child,"allowed":sorted(allowed[parent][leg])},
                   (SOURCE_MANIFEST["triangle_embedded"],))


def wave2_triangle_screen(context: Mapping[str,Any]) -> Check:
    raw_parent=str(context.get("parent_type","" )).strip().lower().replace("-","_").replace(" ","_")
    position=str(context.get("position",""))
    if position != "2":
        return _check("W2-TRI-SCOPE","NOT_APPLICABLE","CONTEXTUAL","Wave-2 Triangle screen only applies to position 2.",refs=(SOURCE_MANIFEST["wave2_triangle_current"],))
    standard_aliases={"impulse","impulsion","trending","trending_impulse","trending_impulsion","standard_impulse","standard_impulsion"}
    terminal_aliases={"terminal","terminal_impulse","terminal_impulsion","concluding_impulse","concluding_impulsion"}
    if raw_parent in standard_aliases:
        return _check("W2-TRI","FAIL","HARD","A Triangle is not allowed as Wave-2 of a standard/trending Impulsion.",refs=(SOURCE_MANIFEST["wave2_triangle_current"],))
    if raw_parent in terminal_aliases:
        return _check("W2-TRI","CANDIDATE","MAJOR","A Wave-2 Triangle may be considered in a Terminal only; this is candidate evidence and still requires all Terminal gates.",refs=(SOURCE_MANIFEST["wave2_triangle_current"],))
    return _check("W2-TRI","PENDING","MAJOR","Parent context is insufficient for the standard-versus-Terminal Wave-2 Triangle rule.",{"parent_type":raw_parent},(SOURCE_MANIFEST["wave2_triangle_current"],))


def double_three_running_x_screen(context: Mapping[str,Any]) -> Check:
    """Candidate-only Running Double-Three X screen under current precedence.

    The legacy Q&A ratio uses the longest prior ABC leg; the current X-wave
    override uses the whole prior ABC pattern price coverage. They are different
    denominators and both are checked. Legacy bounds cannot waive current
    price, time, or monowave limits. Unknown operands fail closed.
    """
    x=_num(context.get("x_price"))
    longest=_num(context.get("prior_abc_longest_price"))
    prior_abc_price=_num(context.get("prior_abc_price"))
    xt=_num(context.get("x_time"))
    total_t=_num(context.get("prior_abc_time"))
    xmono=_num(context.get("x_monowaves"))
    prior_mono=_num(context.get("prior_abc_monowaves"))
    prior_family=str(context.get("prior_abc_family", "")).lower()
    values=(x,longest,prior_abc_price,xt,total_t,xmono,prior_mono)
    if any(v is None or v <= 0 for v in values):
        return _check("D3R-X","UNTESTABLE","MAJOR",
                      "Running Double-Three X needs positive X/ABC price and time plus X/ABC monowave operands; whole-ABC and longest-leg price denominators are both required.",
                      {"required_operands":["x_price","prior_abc_longest_price","prior_abc_price","x_time","prior_abc_time","x_monowaves","prior_abc_monowaves"]},
                      (SOURCE_MANIFEST["x_wave_override_2020"],SOURCE_MANIFEST["double_three_running_x"]))
    legacy_ratio=x/longest
    time_ratio=xt/total_t
    whole_abc_ratio=x/prior_abc_price
    hard=[]
    if legacy_ratio < 1.382 or legacy_ratio > 2.618:
        hard.append("Legacy Running Double-Three X/longest-prior-leg ratio must be within 138.2%-261.8% as a special-case diagnostic")
    if xt > total_t:
        hard.append("Current X-wave rule: X cannot take more time than the complete prior ABC")
    if xmono > prior_mono:
        hard.append("Current X-wave rule: X cannot contain more monowaves than the complete prior ABC")
    if x > 1.618 * prior_abc_price:
        hard.append("Current 2020 override: X price coverage cannot exceed 161.8% of prior ABC pattern price coverage")
    if 0.618 <= whole_abc_ratio <= 1.0 and prior_family != "expanding_triangle":
        hard.append("X price similar to the prior whole pattern is only permitted after an Expanding Triangle")
    return _check("D3R-X","FAIL" if hard else "CANDIDATE","HARD" if hard else "MAJOR",
                  "Running Double-Three X candidate screen under the active 2020 X-wave precedence rule.",
                  {"hard_failures":hard,"x_to_longest_price":legacy_ratio,"legacy_longest_leg_band":[1.382,2.618],
                   "x_to_prior_abc_pattern_price":whole_abc_ratio,"active_whole_pattern_price_cap":1.618,
                   "x_to_prior_abc_time":time_ratio,"active_time_cap":1.0,
                   "x_monowaves":int(xmono),"prior_abc_monowaves":int(prior_mono),
                   "current_precedence":"x_wave_2020_override"},
                  (SOURCE_MANIFEST["x_wave_override_2020"],SOURCE_MANIFEST["double_three_running_x"],
                   SOURCE_MANIFEST["x_wave_price_special"],SOURCE_MANIFEST["x_wave_adjacent_complexity"]))


def terminal_third_extension_screen(waves: Sequence[Mapping[str,Any]]) -> Check:
    if len(waves)!=5:
        return _check("TERM-3EXT","UNTESTABLE","MAJOR","Five Terminal legs required.",refs=(SOURCE_MANIFEST["terminal_5_failure"],))
    p,t,c=_wave_arrays(waves)
    if any(v is None for v in p):
        return _check("TERM-3EXT","UNTESTABLE","MAJOR","Wave price operands required.",refs=(SOURCE_MANIFEST["terminal_5_failure"],))
    cond=(p[2] >= max(p[0],p[4]))
    w4_retrace=_num(waves[3].get("w4_retracement_of_w3_pct"))
    w4_vs_w2=p[3]>p[1]
    failure=bool(waves[4].get("fifth_wave_failure"))
    hard=[]
    if failure and not (cond and w4_retrace is not None and w4_retrace>=61.8 and w4_vs_w2):
        hard.append("Terminal fifth-wave failure requires Wave-3 longest, Wave-4 >=61.8% of Wave-3 retracement and Wave-4 larger than Wave-2")
    return _check("TERM-3EXT","FAIL" if hard else "CANDIDATE","HARD" if hard else "MAJOR",
                   "3rd-Extension Terminal / fifth-wave-failure candidate screen.",
                   {"wave3_longest":cond,"w4_retrace_pct_of_w3":w4_retrace,"w4_larger_than_w2":w4_vs_w2,"fifth_wave_failure":failure},
                   (SOURCE_MANIFEST["terminal_5_failure"],))


def terminal_diametric_role_screen(context: Mapping[str,Any]) -> Check:
    parent=str(context.get("parent_type","")).lower(); position=str(context.get("position","")); family=str(context.get("child_family","")).lower()
    if family!="diametric" or position!="5": return _check("DIA-W5-SCOPE","NOT_APPLICABLE","CONTEXTUAL","Diametric-in-Wave-5 rule only applies to a 5th-wave child candidate.",refs=(SOURCE_MANIFEST["diametric_5th_wave"],))
    return _check("DIA-W5-ROLE","CANDIDATE" if parent=="terminal_impulse" else "FAIL","HARD" if parent!="terminal_impulse" else "MAJOR",
                   "A Diametric can be Wave-5 only when the parent Impulse is Terminal because Diametric compacts to :3.",
                   {"parent_type":parent,"position":position,"child_family":family},(SOURCE_MANIFEST["diametric_5th_wave"],))


def triangle_thrust_magnitude_screen(waves: Sequence[Mapping[str,Any]], family: str | None = None) -> Check:
    """Estimate a Triangle post-pattern thrust magnitude from an official Q&A.

    The 2006 source describes approximate expectations, not exact hard targets:
    Contracting ≈ 100%, Neutral ≈ 75%, Expanding ≈ 50% of the widest Triangle
    leg. This function is diagnostic only and never authorizes a trade target.
    """
    if len(waves)!=5:
        return _check("TRI-THRUST-MAGNITUDE","UNTESTABLE","MAJOR","Five Triangle legs A-E are required.",{"wave_count":len(waves)},(SOURCE_MANIFEST["triangle_thrust_magnitude"],SOURCE_MANIFEST["triangle_classification"]))
    p, t, c = _wave_arrays(waves)
    if any(v is None or v < 0 for v in p):
        return _check("TRI-THRUST-MAGNITUDE","UNTESTABLE","MAJOR","All five non-negative Triangle leg price lengths are required.",{"prices":p},(SOURCE_MANIFEST["triangle_thrust_magnitude"],))
    trend=[p[0],p[2],p[4]]
    inferred={0:"contracting_triangle",1:"neutral_triangle",2:"expanding_triangle"}[trend.index(max(trend))]
    normalized=str(family or inferred).strip().lower().replace(" ","_")
    if normalized in {"", "triangle", "tri"}:
        normalized=inferred
    aliases={"contracting":"contracting_triangle","neutral":"neutral_triangle","expanding":"expanding_triangle"}
    normalized=aliases.get(normalized,normalized)
    if normalized not in {"contracting_triangle","neutral_triangle","expanding_triangle"}:
        return _check("TRI-THRUST-MAGNITUDE","UNTESTABLE","MAJOR","A recognized Triangle family is required.",{"family":normalized},(SOURCE_MANIFEST["triangle_thrust_magnitude"],))
    widest_idx=max(range(5),key=lambda i:p[i])
    widest_label="abcde"[widest_idx].upper(); widest_price=p[widest_idx]
    expected={"contracting_triangle":1.0,"neutral_triangle":0.75,"expanding_triangle":0.50}[normalized]
    typical_widest={"contracting_triangle":{"A","B"},"neutral_triangle":{"B","C","D"},"expanding_triangle":{"D","E"}}[normalized]
    contextual_note=None
    if widest_label not in typical_widest:
        contextual_note=f"Widest leg {widest_label} is unusual for the supplied {normalized} classification; reconcile the family/measurements before use."
    result_status="PENDING" if contextual_note else "CANDIDATE"
    return _check("TRI-THRUST-MAGNITUDE",result_status,"NONBINDING_DIAGNOSTIC",
                  "Source-based approximate post-Triangle thrust magnitude; the source describes typical behavior, not a guaranteed target or hard-rule limit.",
                  {"family":normalized,"inferred_family":inferred,"widest_leg":widest_label,"widest_leg_price":widest_price,
                   "approximate_thrust_fraction_of_widest_leg":expected,"approximate_thrust_distance":widest_price*expected,
                   "typical_widest_legs":sorted(typical_widest),"contextual_note":contextual_note,
                   "target_price_authorized":False,"hard_rule":False},
                  (SOURCE_MANIFEST["triangle_thrust_magnitude"],SOURCE_MANIFEST["triangle_classification"]))


def triangle_post_thrust_time(context: Mapping[str,Any]) -> Check:
    pattern_time=_num(context.get("triangle_time")); thrust_time=_num(context.get("thrust_time")); family=str(context.get("family","")).lower()
    limiting=context.get("limiting")
    if limiting is False:
        return _check("TRI-THRUST-TIME","NOT_APPLICABLE","CONTEXTUAL","The 20–40% post-pattern thrust-time rule is scoped to limiting Triangles; non-limiting Triangles retain contextual post-pattern evaluation.",refs=(SOURCE_MANIFEST["post_pattern_thrust"],))
    if family not in {"contracting","neutral","expanding"}:
        return _check("TRI-THRUST-TIME","NOT_APPLICABLE","CONTEXTUAL","Post-Triangle thrust-time rule only applies to Triangle families.",refs=(SOURCE_MANIFEST["post_pattern_thrust"],))
    if pattern_time is None or thrust_time is None:
        return _check("TRI-THRUST-TIME","UNTESTABLE","MAJOR","Triangle and thrust time operands required.",refs=(SOURCE_MANIFEST["post_pattern_thrust"],))
    ratio=thrust_time/pattern_time if pattern_time else None
    in_band=0.20<=ratio<=0.40
    return _check("TRI-THRUST-TIME","CANDIDATE" if in_band else "PENDING","MAJOR","Limiting Triangle post-pattern thrust is expected to consume roughly 20–40% of Triangle time; treat this as approximate guidance, not a hard rejection rule.",
                  {"family":family,"thrust_to_triangle_time":ratio,"source_band":[0.20,0.40],
                   "within_approximate_band":in_band,"hard_rule":False,"target_price_authorized":False},
                  (SOURCE_MANIFEST["post_pattern_thrust"],))


def _wave_arrays(waves):
    price=[_num(w.get("price_abs")) for w in waves]
    time=[_num(w.get("time_units")) for w in waves]
    comp=[_num(w.get("complexity")) for w in waves]
    return price,time,comp


def neutral_triangle_screen(waves: Sequence[Mapping[str,Any]], post_move: Mapping[str,Any]|None=None) -> Dict[str,Any]:
    if len(waves)!=5: return {"status":"REJECTED_CANDIDATE","family":"neutral_triangle","reason":"Exactly five legs are required."}
    p,t,c=_wave_arrays(waves)
    if any(v is None for v in p): return {"status":"UNTESTABLE","reason":"All five price legs required."}
    cmax=max(p); idx=p.index(cmax)
    checks={"five_leg":True,"c_longest":idx==2,"a_to_c":p[0]/p[2],"e_to_c":p[4]/p[2]}
    hard=[]
    if idx!=2: hard.append("C must be the longest trending leg")
    c_to_a=p[2]/p[0] if p[0] else None
    extreme261= c_to_a is not None and c_to_a >= 2.618
    above_normal= c_to_a is not None and c_to_a > 1.618 + 1e-9
    checks.update({"extreme_c":bool(extreme261),"c_to_a_ratio":c_to_a,"normal_c_to_a_ceiling":1.618,"extreme_c_to_a_ceiling":2.618})
    pending=[]
    # Current source: about 161.8% is the normal ceiling; 261.8% is allowed
    # only for extreme volatility with extra B/D and A/E conditions.
    if c_to_a is not None and c_to_a > 2.618 + 1e-9:
        hard.append("Neutral Triangle C exceeds the explicit extreme-volatility ceiling of 261.8% of A")
    elif above_normal:
        volatility_evidence=waves[2].get("extreme_volatility") if isinstance(waves[2],Mapping) else None
        if volatility_evidence is not True:
            pending.append("C exceeds the normal 161.8% of A guideline; the source's up-to-261.8% exception requires explicit extreme-volatility evidence")
        bd_overlap=waves[1].get("overlap_with_d") if isinstance(waves[1],Mapping) and isinstance(waves[1].get("overlap_with_d"),bool) else None
        alt=waves[1].get("alternation_with_d") if isinstance(waves[1],Mapping) and isinstance(waves[1].get("alternation_with_d"),bool) else None
        ae_ratio=(p[0]/p[4]) if p[4] else None
        ae_close=abs(ae_ratio-1)<=0.10 if ae_ratio is not None else False
        ae_fib=(abs(ae_ratio-.618)<=.05 or abs(ae_ratio-1.618)<=.05) if ae_ratio is not None else False
        checks.update({"extreme_volatility_evidence":volatility_evidence,"bd_overlap":bd_overlap,"bd_alternation":alt,"a_e_similarity_or_61_8":ae_close or ae_fib})
        if volatility_evidence is True and not (bd_overlap is True and alt is True and (ae_close or ae_fib)):
            pending.append("Extreme-volatility C exception requires affirmative B/D overlap, B/D alternation, and A/E similarity or 61.8% relationship evidence")
    if not extreme261 and (p[0]/p[2] < .382 or p[4]/p[2] < .382):
        hard.append("A and E should be at least 38.2% of C")
    time_note="Neutral Triangle allows A to consume more, equal, or less time than C; this distinguishes it from Contracting/Expanding Triangle time behavior."
    return {"status":"FAIL" if hard else ("PENDING" if pending else "CANDIDATE"),"family":"neutral_triangle","hard_failures":hard,"pending_conditions":pending,"checks":checks,
            "contextual":{"a_e_usual_range_pct_of_c":(61.8,72.0),"c_upper_normal_pct_of_a":161.8,"c_upper_extreme_pct_of_a":261.8,"time_note":time_note,
                          "channeling":"parallel b-d family is typical; reverse alternation can produce converging/expanding variants; B/D do not determine category"},
            "embedded_leg_rule_update":"Expanding Triangle e can be Neutral/Expanding; Contracting e can Contracting/Neutral; Neutral c/e can Contracting/Neutral/Expanding.",
            "source_refs":[SOURCE_MANIFEST["neutral_triangle"],SOURCE_MANIFEST["triangle_classification"],SOURCE_MANIFEST["neutral_triangle_size"],SOURCE_MANIFEST["triangle_embedded"],SOURCE_MANIFEST["triangle_embedded_2026"]]}


def triangle_classifier_screen(waves: Sequence[Mapping[str,Any]]) -> Dict[str,Any]:
    if len(waves)!=5: return {"status":"UNTESTABLE","reason":"Five legs A-E required."}
    p,t,c=_wave_arrays(waves)
    if any(v is None for v in p): return {"status":"UNTESTABLE","reason":"Price lengths required."}
    trend=[p[0],p[2],p[4]]
    idx=trend.index(max(trend))
    family={0:"contracting_triangle",1:"neutral_triangle",2:"expanding_triangle"}[idx]
    res={"candidate_family":family,"trend_leg_lengths":trend,"b_d_not_category_determining":True,
         "source_ref":SOURCE_MANIFEST["triangle_classification"]}
    if family=="contracting_triangle": res["price_rules"]={"C_of_A_usual":.618,"E_of_C_min":.382,"E_of_C_max":.99}
    elif family=="neutral_triangle": res["price_rules"]={"A_of_C_min":.382,"E_of_C_min":.382,"A_E_usual":[.618,.72]}
    else: res["price_rules"]={"C_of_A":[1.01,1.618],"E_of_C":[1.01,1.618],"rare_extreme":2.618}
    return {"status":"CANDIDATE","result":res}


def diametric_screen(waves: Sequence[Mapping[str,Any]], parent_context: Mapping[str,Any]|None=None, post_g: Mapping[str,Any]|None=None) -> Dict[str,Any]:
    if len(waves)!=7: return {"status":"REJECTED_CANDIDATE","family":"diametric","reason":"Exactly seven legs required."}
    p,t,c=_wave_arrays(waves)
    if any(v is None for v in p+t+c): return {"status":"UNTESTABLE","reason":"Seven legs require price, time and complexity operands."}
    ratios=_ratios(t)
    historical_within=[.618<=r<=1.618 for r in ratios]
    historical_deviation_count=sum(not x for x in historical_within)
    adjacent_deviation_pct=[abs(t[i]-t[i-1])/t[i-1] for i in range(1,len(t)) if t[i-1] != 0]
    current_15pct_ok=all(d<=0.15 for d in adjacent_deviation_pct) if adjacent_deviation_pct else None
    precedence=current_rule_precedence("diametric_adjacent_time")
    phase1=_cv(p[:4]) if p[:4] else None
    phase2=_cv(p[4:]) if p[4:] else None
    # Phase pattern is candidate-level; expansion means increasing price range,
    # contraction means decreasing. We test the direction of the four->three split.
    phase1_trend=p[3]>p[0]
    phase2_trend=p[6]<p[4]
    phase1_contr=p[3]<p[0]
    phase2_exp=p[6]>p[4]
    phase="EXPANSION_THEN_CONTRACTION" if phase1_trend and phase2_trend else "CONTRACTION_THEN_EXPANSION" if phase1_contr and phase2_exp else "MIXED_OR_UNCLEAR"
    forbidden=False
    pc=(parent_context or {})
    if pc.get("parent_type")=="trending_impulse" and pc.get("position") in {"1","3","5"}: forbidden=True
    if pc.get("parent_type") in {"flat","zigzag"} and pc.get("position")=="c": forbidden=True
    checks={"seven_legs":True,"x_wave_absent":not any(bool(w.get("is_x_wave")) for w in waves),
            "time_similarity_majority":sum(historical_within)>=5,
            "time_similarity_majority_legacy":sum(historical_within)>=5,"historical_time_outlier_count":historical_deviation_count,
            "time_complexity_similarity_cv":_cv(c),"price_variation_cv":_cv(p),"phase":phase,
            "current_precedence":precedence,
            "historical_2009_time_ratio":"CONTEXT_ONLY",
            "overlap_b_d_not_required":True,"overlap_d_f_not_required":True,"role_allowed":not forbidden,
            "no_fibonacci_time_or_price":"candidate requirement","legacy_time_rule_status":"CONTEXT_ONLY"}
    hard=[]
    if forbidden: hard.append("Diametric role is prohibited in this parent context")
    if not checks["x_wave_absent"]: hard.append("Diametric cannot contain an X-wave")
    if current_15pct_ok is False: hard.append("Current 2022 rule: adjacent Diametric wave times should differ by no more than about 15%")
    return {"status":"FAIL" if hard else "CANDIDATE","family":"diametric","hard_failures":hard,
            "checks":checks,"contextual":{"max_monowaves":55,"higher_timeframe_factor":5,
             "post_g_expected":"post-G move should be larger AND faster than same-direction legs; if not larger/faster than B,D,F, X-wave becomes likely",
             "corrective":True},"source_refs":[SOURCE_MANIFEST["diametric"],SOURCE_MANIFEST["diametric_time_current_2022"],SOURCE_MANIFEST["diametric_time_legacy_2009"],SOURCE_MANIFEST["diametric_overlap"],SOURCE_MANIFEST["diametric_role"],SOURCE_MANIFEST["diametric_post_g"]]}


def diametric_post_g_screen(waves: Sequence[Mapping[str,Any]], post_move: Mapping[str,Any]) -> Dict[str,Any]:
    if len(waves)!=7 or not post_move: return {"status":"UNTESTABLE","reason":"Seven legs and post-G move required."}
    same=[waves[i] for i in [1,3,5]]
    post_p,post_t=_num(post_move.get("price_abs")),_num(post_move.get("time_units"))
    maxp=max((_num(w.get("price_abs")) or 0) for w in same); mint=min((_num(w.get("time_units")) or float("inf")) for w in same)
    if post_p is None or post_t is None: return {"status":"UNTESTABLE"}
    larger_faster=post_p>maxp and post_t<mint
    bdf_larger_faster=post_p>max((_num(w.get("price_abs")) or 0) for w in same) and post_t<min((_num(w.get("time_units")) or float("inf")) for w in same)
    return {"status":"PASS" if larger_faster else "PENDING","post_g_larger_and_faster":larger_faster,
            "larger_and_faster_than_bdf":bdf_larger_faster,
            "implication":"larger/faster -> ends a single larger-degree leg; otherwise X-wave becomes likely or larger ongoing pattern/Terminal role remains candidate",
            "source_ref":SOURCE_MANIFEST["diametric_post_g"]}


def symmetrical_screen(waves: Sequence[Mapping[str,Any]], trend_direction: str|None=None) -> Dict[str,Any]:
    """Source-reconciled screen for nine-leg Symmetrical candidates; never certifies.

    Precedence: 2005 Q&A establishes nine legs/no X-wave; 2022 Q&A supplies a
    0-10% same-direction price similarity scale; the 2024 official update
    supersedes older time-similarity constraints. The 2024 guidance is majority
    based and requires trend and countertrend price coverage not to be similar.

    The same-phase 10% band below operationalizes older Q&A price guidance.
    Using a 10% median separation between trend/countertrend groups is an
    engineering screen proxy (not a source-authored universal cross-group
    threshold). Results remain candidate-only pending structural adjudication.
    """
    refs=[SOURCE_MANIFEST["symmetrical"],SOURCE_MANIFEST["symmetrical_limits"],
          SOURCE_MANIFEST["symmetrical_fibonacci"],SOURCE_MANIFEST["symmetrical_2024_current"],
          SOURCE_MANIFEST["symmetrical_glossary_current"]]
    if len(waves) != 9:
        return {"status":"FAIL", "family":"symmetrical",
                "reason":"Exactly nine legs are required.",
                "hard_failures":["SYMMETRICAL_REQUIRES_NINE_LEGS"],"source_refs":refs}
    p,t,c=_wave_arrays(waves)
    x_wave_indices=[i for i,w in enumerate(waves) if bool(w.get("is_x_wave"))]
    hard_fail=[]
    if x_wave_indices:
        hard_fail.append("SYMMETRICAL_CANNOT_CONTAIN_X_WAVE")
    if any(v is None or v <= 0 for v in p):
        return {"status":"UNTESTABLE", "family":"symmetrical",
                "reason":"All nine legs require positive, finite price-coverage operands.",
                "hard_failures":hard_fail,"missing_operands":["price_abs"],"source_refs":refs}
    td=str(trend_direction or "").strip().lower()
    if td not in {"up","down"}:
        return {"status":"UNTESTABLE", "family":"symmetrical",
                "reason":"An explicit parent/trend direction is required to compare trend and countertrend phases.",
                "hard_failures":hard_fail,
                "checks":{"nine_legs":True,"x_wave_absent":not bool(x_wave_indices),
                          "time_is_hard_consideration":False,
                          "time_rule_status":"NOT_APPLICABLE_OVERRIDDEN_BY_2024_CURRENT_SOURCE"},
                "source_refs":refs}
    normalized=[]
    for i,w in enumerate(waves):
        raw=w.get("direction")
        if isinstance(raw,str):
            val=1 if raw.strip().lower() in {"up","bull","bullish","positive"} else -1 if raw.strip().lower() in {"down","bear","bearish","negative"} else 0
        else:
            num=_num(raw)
            val=1 if num is not None and num>0 else -1 if num is not None and num<0 else 0
        if not val:
            return {"status":"UNTESTABLE", "family":"symmetrical",
                    "reason":f"Direction is missing/invalid for leg {i+1}.","hard_failures":hard_fail,
                    "missing_operands":[f"waves[{i}].direction"],"source_refs":refs}
        normalized.append(val)
    nonalternating=[i for i in range(1,len(normalized)) if normalized[i] == normalized[i-1]]
    if nonalternating:
        hard_fail.append("SYMMETRICAL_DIRECTIONS_MUST_ALTERNATE")
    if hard_fail:
        return {"status":"FAIL","family":"symmetrical","hard_failures":hard_fail,
                "reason":"A nine-leg Symmetrical candidate must alternate swing direction and contain no X-wave.",
                "checks":{"nine_legs":True,"x_wave_absent":not bool(x_wave_indices),
                          "directions_alternate":not bool(nonalternating),
                          "time_is_hard_consideration":False},"source_refs":refs}
    sign=1 if td=="up" else -1
    trend_indices=[i for i,d in enumerate(normalized) if d*sign>0]
    counter_indices=[i for i,d in enumerate(normalized) if d*sign<0]
    def relative_deviation(a: float,b: float) -> float:
        lo=min(a,b); hi=max(a,b)
        return (hi-lo)/lo if lo>0 else float("inf")
    def group_summary(indices: Sequence[int]) -> dict:
        vals=[p[i] for i in indices]
        med=float(statistics.median(vals))
        in_band=[i for i in indices if relative_deviation(p[i],med)<=0.10+1e-12]
        return {"indices":list(indices),"values":vals,"median":med,
                "within_10pct_of_median_indices":in_band,"within_10pct_count":len(in_band),
                "leg_count":len(indices),"majority_similarity_demonstrated":len(in_band)>len(indices)/2}
    trend_group=group_summary(trend_indices)
    counter_group=group_summary(counter_indices)
    majority_ok=bool(trend_group["majority_similarity_demonstrated"] and counter_group["majority_similarity_demonstrated"])
    cross_dev=relative_deviation(trend_group["median"],counter_group["median"])
    # Source says phase price coverage should not be similar but gives no
    # universal cross-group cutoff; 10% is a conservative engineering proxy.
    phases_distinct=cross_dev>0.10+1e-12
    valid_times=[x for x in t if x is not None and x>0]
    time_ratios=[round(x/statistics.median(valid_times),6) if valid_times else None for x in t]
    valid_complexities=[x for x in c if x is not None and x>0]
    complexity_ratios=[round(x/statistics.median(valid_complexities),6) if valid_complexities else None for x in c]
    unresolved=[]
    reason=None
    if not majority_ok:
        status="UNTESTABLE"
        reason="The 2024 source requires a majority of trend legs and a majority of countertrend legs to be price-similar; both majorities are not demonstrated under the conservative 10% screen."
        unresolved.append("SYMMETRICAL_WITHIN_PHASE_PRICE_MAJORITY_NOT_DEMONSTRATED")
    elif not phases_distinct:
        status="UNTESTABLE"
        reason="The source requires trend and countertrend phase price coverage not to be similar; the conservative 10% median-separation screen does not demonstrate that distinction."
        unresolved.append("SYMMETRICAL_TREND_COUNTERTREND_PRICE_COVERAGE_NOT_DISTINCT")
    else:
        status="CANDIDATE"
    comparisons=[{"group":"trend_phase","leg_index":i,"price":p[i],"relative_deviation_from_median":relative_deviation(p[i],trend_group["median"])} for i in trend_indices]
    comparisons += [{"group":"countertrend_phase","leg_index":i,"price":p[i],"relative_deviation_from_median":relative_deviation(p[i],counter_group["median"])} for i in counter_indices]
    return {"status":status,"family":"symmetrical","reason":reason,"hard_failures":[],
            "unresolved_screen_conditions":unresolved,
            "checks":{"nine_legs":True,"x_wave_absent":True,"directions_alternate":True,
                      "trend_phase_majority_price_similarity":trend_group["majority_similarity_demonstrated"],
                      "countertrend_phase_majority_price_similarity":counter_group["majority_similarity_demonstrated"],
                      "same_direction_band_source":"2022 Q&A 0-10% price-similarity guidance; median-deviation implementation is a screen proxy",
                      "same_direction_screen_band_pct":10.0,
                      "trend_countertrend_medians_relative_deviation":cross_dev,
                      "phase_price_groups_distinct_under_conservative_screen":phases_distinct,
                      "cross_phase_screen_band_pct":10.0,
                      "cross_phase_screen_band_is_engineering_proxy_not_source_rule":True,
                      "time_is_hard_consideration":False,
                      "time_rule_status":"NOT_APPLICABLE_OVERRIDDEN_BY_2024_CURRENT_SOURCE",
                      "time_ratios_to_median_diagnostic_only":time_ratios,
                      "complexity_ratios_to_median_diagnostic_only":complexity_ratios,
                      "complexity_operand_coverage":len(valid_complexities),
                      "trend_direction_grouping":{"trend_phase":trend_group,"countertrend_phase":counter_group}},
            "price_similarity_comparisons":comparisons,
            "contextual":{"no_fibonacci_relationships":True,
                          "same_direction_phase_price_similarity_is_screened":True,
                          "trend_countertrend_price_coverage_distinction_is_screened":True,
                          "time_similarity_is_not_a_hard_requirement":True,
                          "complexity_similarity_requires_validated_internal_subdivisions":True,
                          "corrective":True,"compacts_to":":3"},
            "required_followup":["VALIDATE_INTERNAL_SUBDIVISIONS_AND_COMPLEXITY_FOR_ALL_NINE_LEGS",
                                  "CHECK_PARENT_DEGREE_AND_SURROUNDING_STRUCTURE",
                                  "RUN_CH3_CH12_AND_CH8_ADJUDICATION"],"source_refs":refs}


def triangle_early_abc_screen(a: Mapping[str,Any], b: Mapping[str,Any], *, price_tolerance: float = 0.05) -> Check:
    """Apply QOW 454's early A/B price-time clues without certifying a family.

    Around 38.2% B/A price, B should take less time than A; if it instead takes
    longer, a Triangle hypothesis is contradicted. At/above 61.8% B/A price, A
    should be the most violent leg (larger price-per-time), and if B is still
    shorter in time a Flat hypothesis is excluded. These are early diagnostics,
    not a complete post-book structural adjudication.
    """
    ap, at = _num(a.get("price_abs")), _num(a.get("time_units"))
    bp, bt = _num(b.get("price_abs")), _num(b.get("time_units"))
    if None in {ap, at, bp, bt} or ap <= 0 or at <= 0 or bp < 0 or bt < 0:
        return _check("TRI-EARLY-ABC", "UNTESTABLE", "MAJOR", "Positive A price/time and non-negative B price/time operands are required.",
                      {"A_price":ap,"A_time":at,"B_price":bp,"B_time":bt}, (SOURCE_MANIFEST["triangle_early_abc_velocity"],))
    price_ratio = bp / ap
    time_ratio = bt / at
    a_velocity = ap / at
    b_velocity = bp / bt if bt > 0 else None
    screened_out = []
    diagnostics = []
    if abs(price_ratio - 0.382) <= price_tolerance and time_ratio >= 1.0:
        screened_out.append("triangle")
        diagnostics.append("B is near 38.2% of A in price but takes at least as much time; this source says that configuration is not a Triangle.")
    if price_ratio >= 0.618:
        if time_ratio < 1.0:
            screened_out.append("flat")
            diagnostics.append("B is at least 61.8% of A in price but shorter in time; this source says a Flat is not forming.")
        if b_velocity is None:
            diagnostics.append("B time is zero; A/B violence comparison cannot be computed safely.")
        elif a_velocity <= b_velocity:
            diagnostics.append("When B/A price is at least 61.8%, A is expected to be the most violent (greater price-per-time) leg; supplied geometry does not establish that.")
        if price_ratio > 0.618 and time_ratio < 1.0:
            diagnostics.append("Above 61.8% B/A price, B would normally begin to consume more time; this is a source-based warning, not an absolute time threshold.")
    near_618 = 0.618 - price_tolerance <= price_ratio <= 0.618 + price_tolerance
    status = "PENDING" if screened_out or diagnostics else "CANDIDATE"
    return _check("TRI-EARLY-ABC", status, "MAJOR",
                  "Early A/B price-time diagnostic only; it screens hypotheses but cannot certify a Triangle/Flat or mutate the canonical count.",
                  {"A_price":ap,"A_time":at,"B_price":bp,"B_time":bt,"B_to_A_price_ratio":price_ratio,
                   "B_to_A_time_ratio":time_ratio,"A_price_per_time":a_velocity,"B_price_per_time":b_velocity,
                   "near_61_8_price_ratio_band":near_618,"screened_out_families":sorted(set(screened_out)),
                   "diagnostics":diagnostics,"hard_rule":False,"certification_authorized":False},
                  (SOURCE_MANIFEST["triangle_early_abc_velocity"], SOURCE_MANIFEST["triangle_early_diagnostic"], SOURCE_MANIFEST["triangle_not_triangle_2006_b"]))


def early_abc_diagnostic(a: Mapping[str,Any], b: Mapping[str,Any]) -> Dict[str,Any]:
    ap,at,ac=_num(a.get("price_abs")),_num(a.get("time_units")),_num(a.get("complexity"))
    bp,bt,bc=_num(b.get("price_abs")),_num(b.get("time_units")),_num(b.get("complexity"))
    if None in {ap,at,ac,bp,bt,bc}: return {"status":"UNTESTABLE"}
    pr=bp/ap if ap else None; tr=bt/at if at else None; cr=bc/ac if ac else None
    candidates=[]
    if tr is not None and tr<1: candidates+=['triangle','diametric','symmetrical']
    else: candidates+=['flat/zigzag']
    if pr is not None and abs(pr-.382)<=.05 and tr>1: candidates.append('zigzag-more-likely-than-neutral-triangle')
    if pr is not None and pr>=.618 and tr<1: candidates=['diametric/symmetrical-or-wave-B-resegmentation']
    return {"status":"CANDIDATE","price_ratio_B_to_A":pr,"time_ratio_B_to_A":tr,"complexity_ratio_B_to_A":cr,
            "candidate_families":candidates,"source_refs":[SOURCE_MANIFEST["triangle_early_diagnostic"],SOURCE_MANIFEST["triangle_not_triangle"]]}


def type2_confirmation(context: Mapping[str,Any]) -> Check:
    if not context.get("structure_unclear",False):
        return _check("CONF-T2-SCOPE","NOT_APPLICABLE","CONTEXTUAL","Type-2 confirmation applies only when structure is unclear.",{},(SOURCE_MANIFEST["type2_confirmation"],))
    if not context.get("minimum_time_met",False):
        return _check("CONF-T2-TIME","HOLD","HARD","Minimum pattern time must be met before Type-2 confirmation.",{},(SOURCE_MANIFEST["type2_confirmation"],))
    largest_p=_num(context.get("largest_countertrend_price")); largest_t=_num(context.get("largest_countertrend_time")); cur_p=_num(context.get("candidate_new_trend_price")); cur_t=_num(context.get("candidate_new_trend_time"))
    if None in {largest_p,largest_t,cur_p,cur_t}:
        return _check("CONF-T2-EVID","UNTESTABLE","MAJOR","Type-2 requires a comparable largest counter-trend move and new trend move in both price and time.",{},(SOURCE_MANIFEST["type2_confirmation"],))
    passed=cur_p>largest_p and cur_t<largest_t
    expanding=bool(context.get("expanding_bias"))
    return _check("CONF-T2-V2","PASS" if passed and not expanding else "PENDING","MAJOR",
                  "Type-2 requires the new move to be larger and faster than the largest counter-trend move after minimum time; expanding structures can generate false signals.",
                  {"larger":cur_p>largest_p,"faster":cur_t<largest_t,"expanding_bias":expanding,"candidate_price":cur_p,"countertrend_price":largest_p,"candidate_time":cur_t,"countertrend_time":largest_t},(SOURCE_MANIFEST["type2_confirmation"],))


def terminal_extreme_alternation(waves: Sequence[Mapping[str,Any]]) -> Check:
    if len(waves)!=5: return _check("TERM-EXT-ALT","UNTESTABLE","MAJOR","Five Terminal legs are required.",refs=(SOURCE_MANIFEST["terminal_time_relationships"],))
    overlap=None
    for src in (waves[1], waves[3]):
        if isinstance(src,Mapping) and isinstance(src.get("wave2_wave4_overlap"),bool):
            overlap=src.get("wave2_wave4_overlap"); break
    if overlap is None:
        return _check("TERM-EXT-ALT","UNTESTABLE","MAJOR","Terminal wave-2/wave-4 overlap must be explicitly supplied or derivable from their price ranges.",{"w2_w4_overlap":None},(SOURCE_MANIFEST["terminal_time_relationships"],))
    if not overlap:
        return _check("TERM-EXT-ALT","FAIL","HARD","A Terminal requires wave-2 and wave-4 price-range overlap.",{"w2_w4_overlap":False},(SOURCE_MANIFEST["terminal_time_relationships"],))
    return _check("TERM-EXT-ALT","CANDIDATE","MAJOR","Terminal wave-2/wave-4 overlap is present; Terminal internal time relationships can differ from a standard impulse and may exhibit extreme alternation.",{"w2_w4_overlap":True},(SOURCE_MANIFEST["terminal_time_relationships"],))


def reverse_logic_rank(candidates):
    """Rank only rule-eligible counts using the official Reverse Logic order.

    After structural elimination, prefer a count nearest the middle of its
    development (smallest middle-marking distance), then the longer remaining
    duration, then the least eventful short-term outcome. Do not allow this
    preference to rescue a hard-rule failure.
    """
    rows=[]
    for raw in (candidates or []):
        if not isinstance(raw,Mapping):
            continue
        c=dict(raw)
        structural=str(c.get("structural_status", "UNTESTABLE")).strip().upper()
        if structural not in {"PASS","CANDIDATE","ELIGIBLE"}:
            continue
        d=_num(c.get("middle_marking_distance", c.get("marking_distance")))
        finish=_num(c.get("finish_time", c.get("estimated_finish_time")))
        event=_num(c.get("eventfulness", c.get("eventfulness_score")))
        # Missing components are kept but rank behind candidates with complete
        # Reverse Logic evidence; no imputed values count as positive evidence.
        c["_reverse_logic_rank_values"]={"middle_marking_distance":d,"finish_time":finish,"eventfulness":event}
        rows.append(c)
    def key(c):
        r=c["_reverse_logic_rank_values"]
        return (0 if all(r[k] is not None for k in r) else 1,
                r["middle_marking_distance"] if r["middle_marking_distance"] is not None else math.inf,
                -r["finish_time"] if r["finish_time"] is not None else math.inf,
                r["eventfulness"] if r["eventfulness"] is not None else math.inf,
                str(c.get("candidate_id", c.get("id", ""))))
    ranked=sorted(rows,key=key)
    winner = dict(ranked[0]) if ranked else None
    winner_complete = bool(winner and all(v is not None for v in winner.get("_reverse_logic_rank_values", {}).values()))
    for c in ranked:
        c.pop("_reverse_logic_rank_values",None)
    if winner is not None:
        winner.pop("_reverse_logic_rank_values",None)
    return {"status":"PASS" if winner_complete else ("CANDIDATE" if ranked else "UNTESTABLE"),
            "ranked":ranked,"winner":winner,
            "ranking_policy":"STRUCTURALLY_ELIGIBLE_FIRST; SMALLEST_MIDDLE_MARKING_DISTANCE; LONGEST_REMAINING_FINISH_TIME; LOWEST_EVENTFULNESS; STABLE_ID_TIEBREAK",
            "source_refs":[SOURCE_MANIFEST["reverse_logic"],SOURCE_MANIFEST["reverse_logic_education"]],"structural_mutation_allowed":False}


def retired_triangle_term_guard(label):
    legacy=str(label or '').strip().lower().replace('-', ' ')
    if legacy in {'extracting triangle','extracting'}:
        return _check('TRI-LEGACY-EXTRACTING','FAIL','HARD','Retired Triangle terminology; current classification must use Contracting, Neutral or Expanding.',{},(SOURCE_MANIFEST['triangle_extraction_retired'],))
    return _check('TRI-LEGACY-EXTRACTING','PASS','CONTEXTUAL','No retired Triangle terminology detected.',{},(SOURCE_MANIFEST['triangle_extraction_retired'],))


def unresolved_post_book_pattern_guard(context):
    if context and context.get('observed_rule_break'):
        return _check('NEW-PATTERN-HOLD','HOLD','MAJOR','Unresolved post-book phenomenon remains research-only until a source-defined rule set exists.',{'classification':'UNRESOLVED_POST_BOOK_RESEARCH','structural_mutation_allowed':False},(SOURCE_MANIFEST['unknown_new_pattern_2024'],))
    return _check('NEW-PATTERN-HOLD','NOT_APPLICABLE','CONTEXTUAL','No unresolved post-book phenomenon supplied.',{},(SOURCE_MANIFEST['unknown_new_pattern_2024'],))


def cash_wave_chart_screen(context: Mapping[str,Any]) -> Check:
    market=str(context.get("market_data_type","")).lower()
    ordered=bool(context.get("high_low_chronology_ordered"))
    no_expiry=bool(context.get("cash_data_non_expiring"))
    two_points=bool(context.get("two_points_per_period"))
    if not context:
        return _check("WAVE-CHART","UNTESTABLE","MAJOR","Cash Wave-chart construction evidence unavailable.")
    ok=market=="cash" and no_expiry and ordered and two_points
    return _check("WAVE-CHART","PASS" if ok else "PENDING","HARD" if market and market!="cash" else "MAJOR",
                   "Current NEoWave Wave-chart construction protocol.",
                   {"market_data_type":market,"cash_data_non_expiring":no_expiry,"high_low_chronology_ordered":ordered,"two_points_per_period":two_points},
                   (SOURCE_MANIFEST["wave_chart"],SOURCE_MANIFEST["top_down_5_step"]))



def recursive_source_reconciliation() -> Dict[str, Any]:
    """Return the machine-readable recursive post-book source/exception tree.

    This registry distinguishes explicit revisions from later-added exception
    branches. It never mutates canonical structural state and is therefore safe
    for use as an audit/intelligence payload.
    """
    return {
        "version": "POST-BOOK-RECON-1.0",
        "policy": "LATEST_EXPLICIT_OFFICIAL_REVISION_WINS; LATER_EXCEPTION_ADDS_BRANCH_WITHOUT_DELETING_BASE_RULE",
        "families": {
            "diametric": {
                "baseline": {
                    "source": SOURCE_MANIFEST["diametric_time_legacy_2009"],
                    "status": "CONTEXT_ONLY",
                    "rule": "legacy adjacent-wave Fibonacci time ratio 61.8%-161.8% with usually one exception",
                },
                "revision": {
                    "source": SOURCE_MANIFEST["diametric_time_current_2022"],
                    "status": "ACTIVE",
                    "rule": "adjacent wave time differences about 0%-15%",
                    "type": "EXPLICIT_REVISION",
                },
                "siblings": {
                    "overlap": {"source": SOURCE_MANIFEST["diametric_overlap"], "rule": "b-d and d-f overlap not required"},
                    "post_g": {"source": SOURCE_MANIFEST["diametric_post_g"], "rule": "post-G behavior is interpreted in context of the containing pattern; larger-and-faster behavior is the confirmation branch"},
                    "terminal_role": {"source": SOURCE_MANIFEST["diametric_5th_wave"], "rule": "Diametric as Wave-5 requires Terminal parent"},
                },
                "exception_tree": [
                    "legacy_time_rule -> replaced_by -> 2022_adjacent_time_rule",
                    "2020_overlap_update -> allows_no_bd_or_df_overlap",
                    "post_G -> larger_and_faster => completed_single_larger_degree_leg",
                    "post_G -> not_larger_and_faster_than_BDF => X_wave_or_larger_ongoing_pattern_candidate",
                    "Diametric_with_expanding_bias -> Type2_false_signal_risk",
                ],
            },
            "symmetrical": {
                "baseline": {"source": SOURCE_MANIFEST["symmetrical_limits"], "status": "CONTEXT_ONLY_FOR_TIME", "rule": "2022 numeric same-direction time/price similarity screen"},
                "revision": {"source": SOURCE_MANIFEST["symmetrical_2024_current"], "status": "ACTIVE", "rule": "time is not a consideration; same-direction phases can have different time", "type": "EXPLICIT_REVISION"},
                "retained": {"rule": "price similarity remains a structural characteristic; absence of Fibonacci price/time relationships remains diagnostic", "source": SOURCE_MANIFEST["symmetrical_fibonacci"]},
                "exception_tree": [
                    "2022_time_similarity -> superseded_by -> 2024_no_hard_time_requirement",
                    "2022_price_similarity -> retained_until_explicitly_revised",
                    "no_fibonacci_relationship -> distinguishing_characteristic",
                ],
            },
            "triangle": {
                "classification": {"source": SOURCE_MANIFEST["triangle_classification"], "rule": "family determined by largest of A,C,E; B/D do not determine family"},
                "reverse_alternation": {"source": SOURCE_MANIFEST["triangle_reverse_alternation"], "rule": "B/D may alternate on price/time/complexity/structure; reverse alternation changes channeling"},
                "extreme_alternation": {"source": SOURCE_MANIFEST["triangle_2024_extreme_alternation"], "status": "ACTIVE_EXCEPTION_BRANCH", "rule": "Tri­angles can exhibit extreme alternation similar to Terminals"},
                "neutral": {
                    "base": SOURCE_MANIFEST["neutral_triangle"],
                    "size": SOURCE_MANIFEST["neutral_triangle_size"],
                    "time": SOURCE_MANIFEST["neutral_triangle_time_rules"],
                    "rules": [
                        "C is longest among A,C,E",
                        "A and E >=38.2% of C; usually 61.8%-72%",
                        "neutral permits A to take more time than C",
                        "C may reach 261.8% of A only with additional B/D overlap+alternation and A/E similarity/61.8 relation",
                    ],
                },
                "post_pattern": {"source": SOURCE_MANIFEST["post_pattern_thrust"], "rule": "20%-40% of Triangle time applies to thrust after limiting Triangle"},
                "embedded": {"source": SOURCE_MANIFEST["triangle_embedded"], "later_corroboration": SOURCE_MANIFEST["triangle_embedded_2026"], "rule": "nested Triangle rules are revised from the 1990 book; 2026 official example confirms Neutral wave-e containing Contracting Triangle"},
                "retired": {"source": SOURCE_MANIFEST["triangle_extraction_retired"], "rule": "extracting Triangle terminology retired; classify as Contracting/Neutral/Expanding plus alternation branch"},
                "exception_tree": [
                    "family <- largest(A,C,E)",
                    "B/D size != family_selector",
                    "standard_alternation | reverse_alternation | extreme_alternation",
                    "neutral_C_261_8x -> requires_extra_overlap_alternation_and_AE_evidence",
                    "limiting_triangle -> 20%-40% thrust_time",
                    "non_limiting_triangle -> no automatic 20%-40% hard gate",
                    "nested_triangle -> source-reconciled child-placement matrix",
                    "historical_extracting -> retired_name_only",
                ],
            },
            "terminal": {
                "construction": {"source": SOURCE_MANIFEST["terminal_5_failure"], "rule": "5th-wave failure in Terminal requires Wave-3 longest, Wave-4 >=61.8% retracement of Wave-3, and Wave-4 larger than Wave-2"},
                "extreme_alternation": {"source": SOURCE_MANIFEST["triangle_2024_extreme_alternation"], "status": "RETAINED_CONTEXT", "rule": "Terminal behavior is the analog used by the later Triangle extreme-alternation branch"},
                "supplemental_price_time": {"source": SOURCE_MANIFEST["supplemental_price_time"], "status": "ACTIVE_EXCEPTION", "rule": "Terminal final leg can slightly exceed normal price/time targets"},
                "exception_tree": [
                    "standard_terminal_rules",
                    "fifth_wave_failure_conditions",
                    "supplemental_price_time_exception",
                    "extreme_alternation_context",
                ],
            },
            "x_wave_complex_corrections": {
                "revision": {"source": SOURCE_MANIFEST["x_wave_override_2020"], "status": "ACTIVE", "rule": "X never takes more time, more monowaves, or >161.8% price of preceding A-B-C"},
                "price_exception": {"source": SOURCE_MANIFEST["x_wave_price_special"], "rule": "X price may be 61.8%-100% of prior pattern only after Expanding Triangle"},
                "adjacent_complexity": {"source": SOURCE_MANIFEST["x_wave_adjacent_complexity"], "rule": "X complexity must remain within surrounding correction limits"},
                "post_x_time_exception": {"source": SOURCE_MANIFEST["complex_after_x_time"], "rule": "post-X phase may be shorter when prior phase is Triangle and later phase Flat/Zigzag"},
                "running_x": {"source": SOURCE_MANIFEST["double_three_running_x"], "legacy_status": "PARTIALLY_SUPERSEDED", "active_source": SOURCE_MANIFEST["x_wave_override_2020"], "rule": "Legacy X/longest-leg ratio 138.2%-261.8% is only a compatible special-case diagnostic; X must also be <=161.8% of whole prior ABC price coverage, no longer in time, and no more monowaves"},
                "exception_tree": [
                    "book_x_rule -> explicitly_overridden_by_2020_statement",
                    "X_price_61_8_to_100 -> expanding_triangle_only",
                    "Triangle_then_Flat_or_Zigzag -> post_X_time_can_decrease",
                    "Double_Three_Running -> specialized_X_branch",
                ],
            },
            "confirmation": {
                "type1": {"source": SOURCE_MANIFEST["post_pattern_thrust"], "status": "BASE_POST_PATTERN_CONFIRMATION"},
                "type2": {"source": SOURCE_MANIFEST["type2_confirmation"], "status": "ACTIVE_SCOPED", "rule": "only when structure unclear and minimum time requirement met; larger-and-faster new trend move is required"},
                "type2_exception": {"rule": "false-signal risk in expanding-bias structures including Expanding Triangle and Diametric"},
                "exception_tree": [
                    "structure_clear -> Type2_not_applicable",
                    "structure_unclear + minimum_time_not_met -> hold",
                    "structure_unclear + minimum_time_met + missing_time_or_price -> untestable",
                    "expanding_bias -> do_not_promote_on_Type2_alone",
                    "otherwise larger_and_faster -> Type2_pass",
                ],
            },
        },
        "implementation_policy": {
            "explicit_revision": "new_source_replaces_conflicting_old_rule",
            "exception_added": "new_source adds branch; old compatible rule remains",
            "corroboration": "new_source confirms but does not alter the prior contract",
            "missing_operand": "UNTESTABLE",
            "supporting_evidence": "cannot mutate canonical structure",
            "candidate_only": True,
            "structural_mutation_allowed": False,
        },
    }


def validate_recursive_source_reconciliation() -> Dict[str, Any]:
    tree = recursive_source_reconciliation()
    required_families = {"diametric","symmetrical","triangle","terminal","x_wave_complex_corrections","confirmation"}
    missing = sorted(required_families - set(tree["families"]))
    if missing:
        raise ValueError(f"Missing reconciliation families: {missing}")
    if CURRENT_PRECEDENCE["diametric_adjacent_time"]["active_source"] != SOURCE_MANIFEST["diametric_time_current_2022"]:
        raise ValueError("Diametric precedence is not pointing to the 2022 source.")
    if CURRENT_PRECEDENCE["symmetrical_time"]["active_source"] != SOURCE_MANIFEST["symmetrical_2024_current"]:
        raise ValueError("Symmetrical precedence is not pointing to the 2024 source.")
    if CURRENT_PRECEDENCE["double_three_running_x"]["active_source"] != SOURCE_MANIFEST["x_wave_override_2020"]:
        raise ValueError("Running Double-Three X-wave precedence is not pointing to the 2020 override.")
    if CURRENT_PRECEDENCE["pattern_a_time_limit"]["active_source"] != SOURCE_MANIFEST["wave_a_time_limit"]:
        raise ValueError("A-time precedence is not pointing to its official Q&A source.")
    if CURRENT_PRECEDENCE["triangle_extreme_alternation"]["active_source"] != SOURCE_MANIFEST["triangle_2024_extreme_alternation"]:
        raise ValueError("Triangle extreme-alternation precedence is not pointing to the 2024 source.")
    return {"status":"PASS","version":tree["version"],"families":sorted(tree["families"]),"policy":tree["policy"]}

def run_extension_audit(payload: Mapping[str, Any]) -> Dict[str, Any]:
    checks: List[Check]=[]
    if payload.get('legacy_pattern_label') is not None: checks.append(retired_triangle_term_guard(payload.get('legacy_pattern_label')))
    if payload.get('emerging_unknown_pattern') is not None: checks.append(unresolved_post_book_pattern_guard(payload.get('emerging_unknown_pattern')))
    if payload.get("pattern_a_time_context") is not None: checks.append(pattern_a_time_limit_screen(payload["pattern_a_time_context"]))
    checks.append(complexity_state(payload.get("monowaves")))
    checks.append(cash_wave_chart_screen(payload.get("wave_chart",{})))
    checks.append(_check("MTA-PARENT", "PASS" if parent_directed_mtf(payload.get("timeframes",[])).get("status")=="PASS" else "PENDING", "HARD", "Parent-directed MTF migration audit.", parent_directed_mtf(payload.get("timeframes",[])), (SOURCE_MANIFEST["top_down_5_step"],SOURCE_MANIFEST["chapter3_update_2021"])))
    checks.append(_check("MEAS-PT", "PASS" if structural_price_time_measurement(payload.get("pattern",{})).get("status")=="PASS" else "UNTESTABLE", "MAJOR", "Structural price/time measurement protocol.", structural_price_time_measurement(payload.get("pattern",{}))))
    checks.append(_check("NMR-5", "PASS" if reliability_matrix(payload.get("reliability",{})).get("status")=="PASS" else "PENDING", "MAJOR", "Neely reliability matrix.", reliability_matrix(payload.get("reliability",{}))))
    p=payload.get("pattern",{}) or {}
    fam=str(p.get("family","")).lower()
    if fam in {"neutral_triangle","triangle"}:
        tri=triangle_classifier_screen(p.get("waves",[]))
        if fam=="neutral_triangle" or (fam=="triangle" and tri.get("result",{}).get("candidate_family")=="neutral_triangle"):
            nt=neutral_triangle_screen(p.get("waves",[])); checks.append(_check("NT-CANDIDATE",nt.get("status","UNTESTABLE"),"HARD","Neutral Triangle candidate screen, including when the generic Triangle family is inferred as Neutral.",nt,nt.get("source_refs",())))
        checks.append(_check("TRI-CLASS",tri.get("status","UNTESTABLE"),"MAJOR","Post-book Triangle family classification.",tri,(SOURCE_MANIFEST["triangle_classification"],)))
        checks.append(triangle_family_geometry_screen(p.get("waves",[]), p.get("declared_family", fam if fam != "triangle" else None)))
        checks.append(triangle_reverse_alternation_screen(p.get("waves",[])))
        checks.append(triangle_db_overlap_screen(p.get("waves",[])))
        checks.append(triangle_time_behavior_screen(p.get("waves",[])))
        if payload.get("triangle_embedded_context"): checks.append(triangle_embedded_leg_screen(payload["triangle_embedded_context"]))
    elif fam=="diametric":
        dia=diametric_screen(p.get("waves",[]),p.get("parent_context",{})); checks.append(_check("DIA-CANDIDATE",dia.get("status","UNTESTABLE"),"HARD","Diametric candidate screen.",dia,dia.get("source_refs",())))
        checks.append(diametric_complexity_escalation(p.get("monowaves")))
        if payload.get("post_pattern_move"):
            pg=diametric_post_g_screen(p.get("waves",[]),payload.get("post_pattern_move")); checks.append(_check("DIA-POST-G",pg.get("status","UNTESTABLE"),"MAJOR","Diametric post-G behavior screen.",pg,(SOURCE_MANIFEST["diametric_post_g"],)))
    elif fam=="symmetrical":
        sm=symmetrical_screen(p.get("waves",[]),p.get("trend_direction")); checks.append(_check("SYM-CANDIDATE",sm.get("status","UNTESTABLE"),"HARD","Symmetrical candidate screen.",sm,sm.get("source_refs",())))
    if fam in {"flat","zigzag","triangle","diametric","symmetrical"}:
        checks.append(final_leg_standard_limits(fam,p.get("waves",[])))
    if fam in {"triangle","terminal"}:
        checks.append(supplemental_price_time(fam,p.get("waves",[]), fam=="terminal"))
        if payload.get("post_triangle_thrust"): checks.append(triangle_post_thrust_time(payload["post_triangle_thrust"]))
    if fam=="flat": checks.append(flat_time_screen(p.get("waves",[])))
    if fam in {"impulse","impulsion","trending_impulse","trending_impulsion","standard_impulse","standard_impulsion","terminal","terminal_impulse","terminal_impulsion"}:
        impulse_kind="terminal" if fam in {"terminal","terminal_impulse","terminal_impulsion"} else "trending_impulse"
        checks.append(impulse_time_relationship_screen(p.get("waves",[]),impulse_kind))
    if fam in {"triangle","contracting_triangle","neutral_triangle","expanding_triangle"}:
        thrust_family=p.get("triangle_family",fam)
        checks.append(triangle_thrust_magnitude_screen(p.get("waves",[]),thrust_family))
    if payload.get("running_c_context"): checks.append(running_c_minimum_screen(payload["running_c_context"]))
    if payload.get("wave2_context"): checks.append(wave2_triangle_screen(payload["wave2_context"]))
    if payload.get("wave2_retracement_context"): checks.append(wave2_retracement_screen(payload["wave2_retracement_context"]))
    if payload.get("unfinished_segment_time_context"): checks.append(unfinished_segment_time_cap_screen(payload["unfinished_segment_time_context"]))
    if payload.get("pattern_position_context"): checks.append(leading_diagonal_exclusion_screen(payload["pattern_position_context"]))
    if fam=="terminal":
        checks.append(terminal_extreme_alternation(p.get("waves",[])))
        checks.append(terminal_third_extension_screen(p.get("waves",[])))
    if payload.get("diametric_role_context"): checks.append(terminal_diametric_role_screen(payload["diametric_role_context"]))
    if payload.get("double_three_running_x_context"): checks.append(double_three_running_x_screen(payload["double_three_running_x_context"]))
    if payload.get("x_wave_context"): checks.append(x_wave_screen(payload["x_wave_context"]))
    if payload.get("adjacent_correction_context"): checks.append(adjacent_patterns_without_x_screen(payload["adjacent_correction_context"]))
    if payload.get("x_after_flat_context"): checks.append(x_wave_after_flat_screen(payload["x_after_flat_context"]))
    if payload.get("complex_after_x_context"): checks.append(complex_after_x_time_screen(payload["complex_after_x_context"]))
    if payload.get("back_to_back_context"): checks.append(back_to_back_same_degree_screen(payload["back_to_back_context"]))
    if payload.get("adjacent_degree_context"):
        adc=payload["adjacent_degree_context"]
        checks.append(similarity_balance_screen(adc.get("first",{}),adc.get("second",{})))
    checks.append(type2_confirmation(payload.get("confirmation",{})))
    if payload.get("abc_a") and payload.get("abc_b"):
        checks.append(_check("ABC-EARLY", "CANDIDATE", "MAJOR", "Early A/B diagnostic for Flat/Zigzag/Triangle/Diametric/Symmetrical screening.", early_abc_diagnostic(payload["abc_a"],payload["abc_b"]), (SOURCE_MANIFEST["triangle_early_diagnostic"],)))
        checks.append(triangle_early_abc_screen(payload["abc_a"], payload["abc_b"]))
    rl=payload.get("scenarios") or []
    if rl:
        # Reverse Logic is a preference among explicitly eligible counts, not an
        # implicit PASS for scenarios whose structural gate state is missing.
        ranked=reverse_logic_rank(rl)
        checks.append(_check(
            "RLOG-CURRENT",
            ranked["status"],
            "MAJOR",
            "Current Reverse Logic ranking is applied only after explicit structural eligibility; it cannot rescue a hard-rule failure.",
            {"winner":ranked["winner"],"ranked_candidate_ids":[str(c.get("candidate_id",c.get("id",""))) for c in ranked["ranked"]],
             "ranking_policy":ranked["ranking_policy"],"structural_mutation_allowed":False},
            tuple(ranked["source_refs"])))
    return {"engine_version":ENGINE_VERSION,"source_layer":SOURCE_LAYER,"checks":[asdict(c) for c in checks],"structural_mutation_allowed":False,
            "candidate_only":True,"source_manifest":SOURCE_MANIFEST}

# Mapping-returning screens expose a consistent .status compatibility property.
for _name in ("neutral_triangle_screen","diametric_screen","symmetrical_screen"):
    _fn=globals()[_name]
    def _make(fn):
        def _wrapped(*args,**kwargs): return _screen_result(fn(*args,**kwargs))
        _wrapped.__name__=fn.__name__; _wrapped.__doc__=fn.__doc__
        return _wrapped
    globals()[_name]=_make(_fn)
