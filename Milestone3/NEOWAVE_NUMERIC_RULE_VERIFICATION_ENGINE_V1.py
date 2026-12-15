#!/usr/bin/env python3
"""NEOWAVE Numeric Rule Verification Engine (NRVE-1.0).

Independent arithmetic cross-check for quantitative structural assertions.
It never creates a wave count or decides a pattern family. It recomputes claims
when the structural record exposes sufficient numeric operands and reports
COMPUTED_MATCH / COMPUTED_MISMATCH / UNVERIFIED_NUMERIC_CLAIM.

Supported deterministic checks:
- retracement percentages between named legs (e.g. B retraced 44.57% of A)
- leg-length ratios (e.g. C/A = 79.98%)
- endpoint above/below comparisons
- explicit structured ``numeric_check`` records
- simple Fibonacci retracement target-zone formulas of the form
  "61.8% retracement cluster of X/Y to Z"

This module intentionally does not encode proprietary/unstated NEOWAVE pattern
rules. It verifies arithmetic supplied to the certification layer.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

NRVE_VERSION = "NRVE-1.0"
DEFAULT_PCT_TOLERANCE = 0.15  # percentage points
DEFAULT_PRICE_REL_TOLERANCE = 5e-4  # 5 bps
DEFAULT_PRICE_ABS_TOLERANCE = 0.05


def _f(v) -> Optional[float]:
    try:
        x = float(str(v).replace(",", "").replace("₹", "").strip())
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _scenario_list(s: Mapping[str, Any]) -> List[dict]:
    rows = s.get("scenarios") or s.get("scenario_registry") or s.get("hypotheses") or []
    if isinstance(rows, Mapping):
        out=[]
        for sid,row in rows.items():
            if isinstance(row, Mapping):
                x=dict(row); x.setdefault("id", sid); out.append(x)
        return out
    return [dict(x) for x in rows if isinstance(x, Mapping)] if isinstance(rows, list) else []


def _primary(scenarios: List[dict]) -> dict:
    for x in scenarios:
        if str(x.get("classification", "")).upper() == "PRIMARY": return x
    for x in scenarios:
        if str(x.get("rank", "")) == "1": return x
    return scenarios[0] if scenarios else {}


def _rules(s: Mapping[str, Any], scenarios: List[dict]) -> List[dict]:
    out=[]
    top=s.get("rule_ledger") or s.get("rules") or []
    if isinstance(top, list):
        out.extend(dict(r) for r in top if isinstance(r, Mapping))
    for sc in scenarios:
        sid=str(sc.get("id") or sc.get("scenario_id") or "")
        rows=sc.get("rule_checks") or sc.get("rules") or []
        if isinstance(rows, list):
            for r in rows:
                if isinstance(r, Mapping):
                    x=dict(r); x.setdefault("scenario_id", sid); out.append(x)
    return out


def _severity(row: Mapping[str, Any]) -> str:
    raw=" ".join(str(row.get(k, "")) for k in ("severity", "rule_status", "status")).lower()
    if "hard" in raw: return "HARD"
    if "major" in raw: return "MAJOR"
    if "support" in raw or "soft" in raw: return "SUPPORTING"
    return "UNSPECIFIED"


def _leg_map(primary: Mapping[str, Any], rules: Iterable[Mapping[str, Any]]) -> Dict[str, Tuple[float,float]]:
    legs: Dict[str, Tuple[float,float]] = {}
    # Preferred structured representations.
    for container_key in ("legs", "waves", "endpoints"):
        obj=primary.get(container_key)
        if isinstance(obj, Mapping):
            for name,val in obj.items():
                if isinstance(val, Mapping):
                    a=_f(val.get("start") or val.get("from") or val.get("start_price"))
                    b=_f(val.get("end") or val.get("to") or val.get("end_price") or val.get("price"))
                    if a is not None and b is not None: legs[str(name).upper()] = (a,b)
                elif isinstance(val, (list,tuple)) and len(val)>=2:
                    a,b=_f(val[0]),_f(val[1])
                    if a is not None and b is not None: legs[str(name).upper()] = (a,b)
    # Existing fixtures often encode leg boundaries in evidence text.
    pat=re.compile(r"\b([A-Z](?:\d+)?)\s*:\s*₹?([\d,]+(?:\.\d+)?)\s*(?:to|→|->)\s*₹?([\d,]+(?:\.\d+)?)", re.I)
    for r in rules:
        text=str(r.get("evidence") or r.get("reason") or "")
        for m in pat.finditer(text):
            a,b=_f(m.group(2)),_f(m.group(3))
            if a is not None and b is not None: legs[m.group(1).upper()] = (a,b)
    return legs


def _leg_len(legs: Mapping[str, Tuple[float,float]], name: str) -> Optional[float]:
    x=legs.get(str(name).upper())
    return abs(x[1]-x[0]) if x else None


def _tol_price(*vals: float) -> float:
    scale=max([abs(v) for v in vals if v is not None] or [0.0])
    return max(DEFAULT_PRICE_ABS_TOLERANCE, scale*DEFAULT_PRICE_REL_TOLERANCE)


def _result(rule_id: str, severity: str, check_type: str, status: str, **kw) -> dict:
    return {"rule_id":rule_id,"severity":severity,"check_type":check_type,"status":status,**kw}


def _structured_check(row: Mapping[str, Any], legs: Mapping[str, Tuple[float,float]]) -> Optional[dict]:
    nc=row.get("numeric_check")
    if not isinstance(nc, Mapping): return None
    typ=str(nc.get("type") or "").lower()
    rid=str(row.get("rule_id") or row.get("id") or "UNKNOWN")
    sev=_severity(row)
    asserted=_f(nc.get("asserted") if "asserted" in nc else nc.get("asserted_pct"))
    if typ in {"retracement_pct","leg_ratio_pct"}:
        num=_leg_len(legs, str(nc.get("numerator_leg") or nc.get("child_leg") or ""))
        den=_leg_len(legs, str(nc.get("denominator_leg") or nc.get("parent_leg") or ""))
        if num is None or den in (None,0):
            return _result(rid,sev,typ,"UNVERIFIED_NUMERIC_CLAIM",reason="missing_leg_operands")
        computed=num/den*100.0
        tol=_f(nc.get("tolerance_pct_points")) or DEFAULT_PCT_TOLERANCE
        mismatch=asserted is not None and abs(computed-asserted)>tol
        lo=_f(nc.get("min_pct")); hi=_f(nc.get("max_pct"))
        bounds_ok=(lo is None or computed>=lo-tol) and (hi is None or computed<=hi+tol)
        status="COMPUTED_MISMATCH" if mismatch or not bounds_ok else "COMPUTED_MATCH"
        return _result(rid,sev,typ,status,asserted=asserted,computed=round(computed,6),tolerance=tol,min_pct=lo,max_pct=hi)
    if typ in {"above","below","endpoint_compare"}:
        lhs=_f(nc.get("lhs")); rhs=_f(nc.get("rhs")); op=str(nc.get("operator") or typ).lower()
        if lhs is None or rhs is None: return _result(rid,sev,typ,"UNVERIFIED_NUMERIC_CLAIM",reason="missing_operands")
        ok=lhs>rhs if op in {"above",">","gt"} else lhs<rhs
        return _result(rid,sev,typ,"COMPUTED_MATCH" if ok else "COMPUTED_MISMATCH",lhs=lhs,rhs=rhs,operator=op)
    return _result(rid,sev,typ or "unknown_structured_check","UNVERIFIED_NUMERIC_CLAIM",reason="unsupported_numeric_check_type")


def _heuristic_rule_check(row: Mapping[str, Any], legs: Mapping[str, Tuple[float,float]]) -> List[dict]:
    rid=str(row.get("rule_id") or row.get("id") or "UNKNOWN")
    sev=_severity(row); text=str(row.get("evidence") or row.get("reason") or "")
    out=[]
    # "B retraced 44.57% of A"
    for m in re.finditer(r"\b([A-Z](?:\d+)?)\s+retraced\s+([0-9]+(?:\.[0-9]+)?)%\s+of\s+([A-Z](?:\d+)?)", text, re.I):
        child,parent,asserted=m.group(1).upper(),m.group(3).upper(),float(m.group(2))
        num,den=_leg_len(legs,child),_leg_len(legs,parent)
        if num is None or den in (None,0):
            out.append(_result(rid,sev,"retracement_pct","UNVERIFIED_NUMERIC_CLAIM",asserted=asserted,child_leg=child,parent_leg=parent,reason="missing_leg_operands")); continue
        computed=num/den*100.0; tol=DEFAULT_PCT_TOLERANCE
        # Optional ceiling/floor in same sentence.
        hi=None; lo=None
        mm=re.search(r"below\s+(?:the\s+)?([0-9]+(?:\.[0-9]+)?)%",text,re.I)
        if mm: hi=float(mm.group(1))
        mm=re.search(r"above\s+(?:the\s+)?([0-9]+(?:\.[0-9]+)?)%",text,re.I)
        if mm: lo=float(mm.group(1))
        mismatch=abs(computed-asserted)>tol or (hi is not None and computed>hi+tol) or (lo is not None and computed<lo-tol)
        out.append(_result(rid,sev,"retracement_pct","COMPUTED_MISMATCH" if mismatch else "COMPUTED_MATCH",asserted=asserted,computed=round(computed,6),tolerance=tol,child_leg=child,parent_leg=parent,min_pct=lo,max_pct=hi))
    # "C/A = 79.98%"
    for m in re.finditer(r"\b([A-Z](?:\d+)?)\s*/\s*([A-Z](?:\d+)?)\s*=\s*([0-9]+(?:\.[0-9]+)?)%",text,re.I):
        numleg,denleg,asserted=m.group(1).upper(),m.group(2).upper(),float(m.group(3))
        num,den=_leg_len(legs,numleg),_leg_len(legs,denleg)
        if num is None or den in (None,0):
            out.append(_result(rid,sev,"leg_ratio_pct","UNVERIFIED_NUMERIC_CLAIM",asserted=asserted,numerator_leg=numleg,denominator_leg=denleg,reason="missing_leg_operands")); continue
        computed=num/den*100.0; tol=DEFAULT_PCT_TOLERANCE
        lo=hi=None
        mm=re.search(r"(?:inside|within).*?([0-9]+(?:\.[0-9]+)?)%\s*[-–]\s*([0-9]+(?:\.[0-9]+)?)%",text,re.I)
        if mm: lo,hi=float(mm.group(1)),float(mm.group(2))
        mismatch=abs(computed-asserted)>tol or (lo is not None and computed<lo-tol) or (hi is not None and computed>hi+tol)
        out.append(_result(rid,sev,"leg_ratio_pct","COMPUTED_MISMATCH" if mismatch else "COMPUTED_MATCH",asserted=asserted,computed=round(computed,6),tolerance=tol,numerator_leg=numleg,denominator_leg=denleg,min_pct=lo,max_pct=hi))
    # "C ended at 4117.9, above A at 3859.8"
    m=re.search(r"\b([A-Z](?:\d+)?)\s+ended\s+at\s+₹?([\d,]+(?:\.\d+)?)\s*,?\s*(above|below)\s+([A-Z](?:\d+)?)\s+at\s+₹?([\d,]+(?:\.\d+)?)",text,re.I)
    if m:
        l1,v1,op,l2,v2=m.group(1).upper(),_f(m.group(2)),m.group(3).lower(),m.group(4).upper(),_f(m.group(5))
        ctx1=legs.get(l1,(None,None))[1]; ctx2=legs.get(l2,(None,None))[1]
        tol=_tol_price(*(v for v in [v1,v2,ctx1,ctx2] if v is not None))
        evidence_ok=(v1>v2 if op=="above" else v1<v2) if v1 is not None and v2 is not None else False
        context_ok=True
        if ctx1 is not None and v1 is not None: context_ok &= abs(ctx1-v1)<=tol
        if ctx2 is not None and v2 is not None: context_ok &= abs(ctx2-v2)<=tol
        out.append(_result(rid,sev,"endpoint_compare","COMPUTED_MATCH" if evidence_ok and context_ok else "COMPUTED_MISMATCH",lhs=v1,rhs=v2,operator=op,context_lhs=ctx1,context_rhs=ctx2,tolerance=tol))
    return out


def _target_checks(primary: Mapping[str, Any]) -> List[dict]:
    out=[]
    for t in primary.get("targets") or []:
        if not isinstance(t, Mapping): continue
        formula=str(t.get("formula") or "")
        zone=t.get("zone")
        m=re.search(r"([0-9]+(?:\.[0-9]+)?)%\s+retracement\s+cluster\s+of\s+₹?([\d,]+(?:\.\d+)?)/₹?([\d,]+(?:\.\d+)?)\s+to\s+₹?([\d,]+(?:\.\d+)?)",formula,re.I)
        if not m or not isinstance(zone,(list,tuple)) or len(zone)<2: continue
        p=float(m.group(1))/100.0; a,b,z=_f(m.group(2)),_f(m.group(3)),_f(m.group(4)); q1,q2=_f(zone[0]),_f(zone[1])
        rid=str(t.get("id") or "TARGET")
        if None in (a,b,z,q1,q2):
            out.append(_result(rid,"SUPPORTING","target_retracement_zone","UNVERIFIED_NUMERIC_CLAIM",reason="missing_target_operands")); continue
        c1=z-p*(z-a); c2=z-p*(z-b); expected=sorted([c1,c2]); asserted=sorted([q1,q2]); tol=_tol_price(*expected,*asserted)
        mismatch=any(abs(x-y)>tol for x,y in zip(expected,asserted))
        out.append(_result(rid,"SUPPORTING","target_retracement_zone","COMPUTED_MISMATCH" if mismatch else "COMPUTED_MATCH",computed_zone=[round(x,6) for x in expected],asserted_zone=asserted,tolerance=tol))
    return out


def verify(structural: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    s=dict(structural or {})
    if not s:
        return {
            "engine": NRVE_VERSION,
            "status": "NOT_APPLICABLE_NO_STRUCTURE",
            "checks": [],
            "computed_checks": 0,
            "mismatches": [],
            "unverified": [],
            "hard_major_unverified": [],
            "numeric_certification_state": "NOT_APPLICABLE_NO_STRUCTURE",
            "numeric_certification_blockers": ["NO_STRUCTURAL_STATE", "NO_COMPUTED_NUMERIC_CHECKS"],
            "minimum_computed_checks_required": 1,
            "final_numeric_certification_permitted": False,
        }
    scenarios=_scenario_list(s); primary=_primary(scenarios); primary_id=str(primary.get("id") or primary.get("scenario_id") or "P1") if primary else None
    rules=_rules(s,scenarios)
    applicable=[]
    for r in rules:
        sid=str(r.get("scenario_id", ""))
        if sid in {"", "ALL", "PRIMARY", str(primary_id)}: applicable.append(r)
    legs=_leg_map(primary, applicable)
    checks=[]
    for r in applicable:
        structured=_structured_check(r,legs)
        if structured: checks.append(structured)
        checks.extend(_heuristic_rule_check(r,legs))
    checks.extend(_target_checks(primary))
    mismatches=[x for x in checks if x["status"]=="COMPUTED_MISMATCH"]
    unverified=[x for x in checks if x["status"]=="UNVERIFIED_NUMERIC_CLAIM"]
    hard_major_unverified=[x for x in unverified if x.get("severity") in {"HARD","MAJOR"}]
    computed=sum(1 for x in checks if x["status"] in {"COMPUTED_MATCH","COMPUTED_MISMATCH"})
    if mismatches:
        status="FAIL_COMPUTED_MISMATCH"
    elif hard_major_unverified:
        status="PROVISIONAL_HARD_MAJOR_NUMERIC_UNVERIFIED"
    elif computed:
        status="PASS"
    else:
        status="NO_COMPUTABLE_NUMERIC_CLAIMS"
    # A clean empty result is not a successful arithmetic verification.  At
    # least one numeric assertion must actually be recomputed before NRVE can
    # grant numeric-certification permission.  Preserve the distinction
    # between zero computed checks and a computed mismatch/unverified claim.
    numeric_blockers=[]
    if computed <= 0:
        numeric_blockers.append("NO_COMPUTED_NUMERIC_CHECKS")
    if mismatches:
        numeric_blockers.append("COMPUTED_NUMERIC_MISMATCH")
    if hard_major_unverified:
        numeric_blockers.append("HARD_OR_MAJOR_NUMERIC_CLAIM_UNVERIFIED")
    numeric_permitted = computed > 0 and not mismatches and not hard_major_unverified
    numeric_state=(
        "ELIGIBLE_COMPUTED_CHECKS_PASS" if numeric_permitted else
        "BLOCKED_COMPUTED_MISMATCH" if mismatches else
        "BLOCKED_HARD_MAJOR_UNVERIFIED" if hard_major_unverified else
        "BLOCKED_ZERO_COMPUTED_CHECKS"
    )
    return {
        "engine":NRVE_VERSION,"status":status,"primary_scenario_id":primary_id,"leg_endpoints":{k:list(v) for k,v in legs.items()},
        "checks":checks,"computed_checks":computed,"mismatches":mismatches,"unverified":unverified,"hard_major_unverified":hard_major_unverified,
        "numeric_certification_state":numeric_state,
        "numeric_certification_blockers":numeric_blockers,
        "minimum_computed_checks_required":1,
        "final_numeric_certification_permitted":numeric_permitted,
        "claim_boundary":"Arithmetic verifier only; does not create wave labels, pattern family, degree, or structural scenarios.",
    }


if __name__=="__main__":
    import json,sys
    print(json.dumps(verify(json.load(sys.stdin)),indent=2))
