#!/usr/bin/env python3
"""NEOWAVE Time/Price Proportionality Engine (TPP-1.0).

Computes reproducible price/time geometry from structured legs. It never imposes a
universal NeoWave threshold. Binding thresholds are evaluated only when supplied in
``structural_state.time_price_policy.rules`` with an explicit policy version.
"""
from __future__ import annotations
import hashlib, json, math
from typing import Any, Dict, List, Mapping, Optional
import pandas as pd

TPP_VERSION="TPP-1.0"

def _f(v):
    try:
        x=float(v); return x if math.isfinite(x) else None
    except Exception:return None

def _h(o): return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()

def _scenario_list(s):
    rows=s.get("scenario_registry") or s.get("scenarios") or s.get("hypotheses") or []
    if isinstance(rows,Mapping): return [dict(v,id=k) if isinstance(v,Mapping) else {"id":k} for k,v in rows.items()]
    return [dict(x) for x in rows if isinstance(x,Mapping)] if isinstance(rows,list) else []

def _primary(rows):
    return next((x for x in rows if str(x.get("classification","")).upper()=="PRIMARY"), rows[0] if rows else {})

def _leg_records(primary:Mapping[str,Any])->Dict[str,dict]:
    out={}
    obj=primary.get("legs") or primary.get("waves") or {}
    if isinstance(obj,Mapping):
        items=obj.items()
    elif isinstance(obj,list):
        items=[(str(r.get("id") or r.get("wave") or r.get("label") or i),r) for i,r in enumerate(obj) if isinstance(r,Mapping)]
    else: items=[]
    for name,r in items:
        if not isinstance(r,Mapping):continue
        sp=_f(r.get("start_price") if "start_price" in r else r.get("start")); ep=_f(r.get("end_price") if "end_price" in r else r.get("end"))
        st=r.get("start_timestamp") or r.get("start_time") or r.get("from_timestamp"); et=r.get("end_timestamp") or r.get("end_time") or r.get("to_timestamp")
        dur_bars=_f(r.get("duration_bars")); dur_seconds=None
        if st is not None and et is not None:
            try: dur_seconds=max(0.0,(pd.Timestamp(et)-pd.Timestamp(st)).total_seconds())
            except Exception: pass
        if sp is not None and ep is not None:
            out[str(name).upper()]={"start_price":sp,"end_price":ep,"price_length_abs":abs(ep-sp),"start_timestamp":st,"end_timestamp":et,"duration_bars":dur_bars,"duration_seconds":dur_seconds}
    return out

def analyze(structural:Optional[Mapping[str,Any]])->Dict[str,Any]:
    s=dict(structural or {}); scenarios=_scenario_list(s); p=_primary(scenarios); legs=_leg_records(p)
    names=list(legs.keys()); ratios=[]
    for a,b in zip(names,names[1:]):
        A,B=legs[a],legs[b]
        pr=(B["price_length_abs"]/A["price_length_abs"]) if A["price_length_abs"] else None
        da=A.get("duration_bars") or A.get("duration_seconds"); db=B.get("duration_bars") or B.get("duration_seconds")
        tr=(db/da) if da not in (None,0) and db is not None else None
        ratios.append({"numerator_leg":b,"denominator_leg":a,"price_ratio":pr,"time_ratio":tr})
    policy=s.get("time_price_policy") or {}; rules=policy.get("rules") or [] if isinstance(policy,Mapping) else []
    checks=[]
    for i,r in enumerate(rules if isinstance(rules,list) else []):
        if not isinstance(r,Mapping):continue
        num=str(r.get("numerator_leg") or "").upper(); den=str(r.get("denominator_leg") or "").upper(); metric=str(r.get("metric") or "time_ratio")
        A,B=legs.get(den),legs.get(num); value=None
        if A and B:
            if metric=="price_ratio" and A["price_length_abs"]: value=B["price_length_abs"]/A["price_length_abs"]
            elif metric=="time_ratio":
                da=A.get("duration_bars") or A.get("duration_seconds"); db=B.get("duration_bars") or B.get("duration_seconds")
                if da not in (None,0) and db is not None:value=db/da
        lo=_f(r.get("min")); hi=_f(r.get("max")); binding=bool(r.get("binding",False)); sev=str(r.get("severity") or "DIAGNOSTIC").upper()
        if value is None: state="UNTESTABLE"
        else:
            ok=(lo is None or value>=lo) and (hi is None or value<=hi); state="PASS" if ok else "FAIL"
        checks.append({"rule_id":str(r.get("rule_id") or f"TPP_{i+1}"),"metric":metric,"numerator_leg":num,"denominator_leg":den,"computed":value,"min":lo,"max":hi,"binding":binding,"severity":sev,"status":state})
    binding_fail=[x for x in checks if x["binding"] and x["status"]=="FAIL"]
    status="FAIL_BINDING_POLICY" if binding_fail else "PASS" if legs else "NOT_EVALUATED_NO_STRUCTURED_LEGS"
    out={"engine":TPP_VERSION,"status":status,"primary_scenario_id":p.get("id") if p else None,"legs":legs,"adjacent_ratios":ratios,"policy_version":policy.get("version") if isinstance(policy,Mapping) else None,"policy_checks":checks,"binding_failures":binding_fail,"structural_mutation_allowed":False,"claim_boundary":"Computes geometry; only explicit versioned policy thresholds can bind."}
    out["determinism_sha256"]=_h({"legs":legs,"ratios":ratios,"policy":policy,"checks":checks})
    return out

if __name__=='__main__':
    import sys
    print(json.dumps(analyze(json.load(sys.stdin)),indent=2))
