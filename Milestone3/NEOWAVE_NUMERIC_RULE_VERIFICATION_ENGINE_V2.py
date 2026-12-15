#!/usr/bin/env python3
"""NEOWAVE Numeric Rule Verification Engine (NRVE-2.0).

Extends NRVE-1.0 with structured deterministic checks for shortest-wave constraints,
overlap/non-overlap, time ratios, duration comparisons, equality tolerances and
extension ratios. It remains an arithmetic verifier only; it never creates a wave
count or pattern family.
"""
from __future__ import annotations
import hashlib,importlib.util,json,math,sys
from pathlib import Path
from typing import Any,Dict,List,Mapping,Optional
import pandas as pd

NRVE_VERSION='NRVE-2.0'
HERE=Path(__file__).resolve().parent
V1_PATH=HERE/'NEOWAVE_NUMERIC_RULE_VERIFICATION_ENGINE_V1.py'

def _load_v1():
    spec=importlib.util.spec_from_file_location('nrve_v1_base',V1_PATH); m=importlib.util.module_from_spec(spec); sys.modules['nrve_v1_base']=m; spec.loader.exec_module(m); return m

def _f(v):
    try:
        x=float(v);return x if math.isfinite(x) else None
    except Exception:return None

def _h(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def _scenarios(s):
    r=s.get('scenario_registry') or s.get('scenarios') or s.get('hypotheses') or []
    if isinstance(r,Mapping):return [dict(v,id=k) if isinstance(v,Mapping) else {'id':k} for k,v in r.items()]
    return [dict(x) for x in r if isinstance(x,Mapping)] if isinstance(r,list) else []
def _primary(rows):return next((x for x in rows if str(x.get('classification','')).upper()=='PRIMARY'),rows[0] if rows else {})
def _rules(s,p):
    out=[]; r=s.get('rule_ledger') or s.get('rules') or []
    if isinstance(r,list):out += [dict(x) for x in r if isinstance(x,Mapping)]
    rr=p.get('rule_checks') or p.get('rules') or [] if isinstance(p,Mapping) else []
    if isinstance(rr,list):out += [dict(x) for x in rr if isinstance(x,Mapping)]
    return out

def _leg_map(p):
    out={}; obj=p.get('legs') or p.get('waves') or {}
    if isinstance(obj,Mapping):items=obj.items()
    elif isinstance(obj,list):items=[(str(r.get('id') or r.get('wave') or r.get('label') or i),r) for i,r in enumerate(obj) if isinstance(r,Mapping)]
    else:items=[]
    for name,r in items:
        if not isinstance(r,Mapping):continue
        sp=_f(r.get('start_price') if 'start_price' in r else r.get('start')); ep=_f(r.get('end_price') if 'end_price' in r else r.get('end'))
        st=r.get('start_timestamp') or r.get('start_time'); et=r.get('end_timestamp') or r.get('end_time')
        dur=_f(r.get('duration_bars')); secs=None
        if st is not None and et is not None:
            try:secs=max(0.0,(pd.Timestamp(et)-pd.Timestamp(st)).total_seconds())
            except Exception:pass
        if sp is not None and ep is not None:
            out[str(name).upper()]={'start':sp,'end':ep,'length':abs(ep-sp),'low':min(sp,ep),'high':max(sp,ep),'duration_bars':dur,'duration_seconds':secs}
    return out

def _sev(r):
    x=' '.join(str(r.get(k,'')) for k in ('severity','status','rule_status')).lower()
    return 'HARD' if 'hard' in x else 'MAJOR' if 'major' in x else 'SUPPORTING'
def _rr(r,typ,status,**kw):return {'rule_id':str(r.get('rule_id') or r.get('id') or 'UNKNOWN'),'severity':_sev(r),'check_type':typ,'status':status,**kw}

def _extra_check(r,legs):
    nc=r.get('numeric_check')
    if not isinstance(nc,Mapping):return None
    typ=str(nc.get('type') or '').lower()
    if typ in {'retracement_pct','leg_ratio_pct','above','below','endpoint_compare'}:return None
    if typ in {'extension_ratio','extension_ratio_pct'}:
        a=legs.get(str(nc.get('numerator_leg') or '').upper()); b=legs.get(str(nc.get('denominator_leg') or '').upper())
        if not a or not b or not b['length']:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_leg_operands')
        val=a['length']/b['length']; asserted=_f(nc.get('asserted')); tol=_f(nc.get('tolerance')) or 0.002
        lo=_f(nc.get('min')); hi=_f(nc.get('max')); mismatch=(asserted is not None and abs(val-asserted)>tol) or (lo is not None and val<lo-tol) or (hi is not None and val>hi+tol)
        return _rr(r,typ,'COMPUTED_MISMATCH' if mismatch else 'COMPUTED_MATCH',computed=val,asserted=asserted,min=lo,max=hi,tolerance=tol)
    if typ=='shortest_wave_not':
        subject=str(nc.get('subject_leg') or '').upper(); compare=[str(x).upper() for x in (nc.get('compare_legs') or [])]
        if subject not in legs or any(x not in legs for x in compare) or not compare:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_leg_operands')
        sl=legs[subject]['length']; vals={x:legs[x]['length'] for x in compare}; shortest=min([sl]+list(vals.values())); ok=sl>shortest or any(abs(sl-v)<=1e-12 for v in vals.values() if v==shortest and sl==shortest)
        # "not shortest" means at least one comparison leg is strictly shorter. Ties at minimum fail closed unless allow_tie=true.
        if sl==shortest and not bool(nc.get('allow_tie',False)):ok=False
        return _rr(r,typ,'COMPUTED_MATCH' if ok else 'COMPUTED_MISMATCH',subject_leg=subject,subject_length=sl,comparison_lengths=vals,allow_tie=bool(nc.get('allow_tie',False)))
    if typ in {'overlap','non_overlap'}:
        a=legs.get(str(nc.get('leg_a') or '').upper()); b=legs.get(str(nc.get('leg_b') or '').upper())
        if not a or not b:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_leg_operands')
        overlap=max(a['low'],b['low']) <= min(a['high'],b['high'])
        expected=bool(nc.get('expect_overlap',typ=='overlap'))
        return _rr(r,typ,'COMPUTED_MATCH' if overlap==expected else 'COMPUTED_MISMATCH',computed_overlap=overlap,expected_overlap=expected,leg_a_interval=[a['low'],a['high']],leg_b_interval=[b['low'],b['high']])
    if typ in {'time_ratio','duration_ratio'}:
        a=legs.get(str(nc.get('numerator_leg') or '').upper()); b=legs.get(str(nc.get('denominator_leg') or '').upper())
        if not a or not b:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_leg_operands')
        da=a.get('duration_bars') or a.get('duration_seconds'); db=b.get('duration_bars') or b.get('duration_seconds')
        if da is None or db in (None,0):return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_duration_operands')
        val=da/db; lo=_f(nc.get('min')); hi=_f(nc.get('max')); asserted=_f(nc.get('asserted')); tol=_f(nc.get('tolerance')) or 1e-6
        mismatch=(asserted is not None and abs(val-asserted)>tol) or (lo is not None and val<lo-tol) or (hi is not None and val>hi+tol)
        return _rr(r,typ,'COMPUTED_MISMATCH' if mismatch else 'COMPUTED_MATCH',computed=val,asserted=asserted,min=lo,max=hi,tolerance=tol)
    if typ in {'equality_ratio','length_equality'}:
        a=legs.get(str(nc.get('leg_a') or '').upper()); b=legs.get(str(nc.get('leg_b') or '').upper())
        if not a or not b or not b['length']:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_leg_operands')
        ratio=a['length']/b['length']; tol_pct=_f(nc.get('tolerance_pct')) or 5.0; ok=abs(ratio-1.0)*100.0<=tol_pct
        return _rr(r,typ,'COMPUTED_MATCH' if ok else 'COMPUTED_MISMATCH',computed_ratio=ratio,tolerance_pct=tol_pct)
    if typ in {'duration_lte','duration_gte'}:
        a=legs.get(str(nc.get('lhs_leg') or '').upper()); b=legs.get(str(nc.get('rhs_leg') or '').upper())
        if not a or not b:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_leg_operands')
        da=a.get('duration_bars') or a.get('duration_seconds'); db=b.get('duration_bars') or b.get('duration_seconds')
        if da is None or db is None:return _rr(r,typ,'UNVERIFIED_NUMERIC_CLAIM',reason='missing_duration_operands')
        ok=da<=db if typ=='duration_lte' else da>=db
        return _rr(r,typ,'COMPUTED_MATCH' if ok else 'COMPUTED_MISMATCH',lhs=da,rhs=db)
    return None

def verify(structural:Optional[Mapping[str,Any]])->Dict[str,Any]:
    base=_load_v1().verify(structural)
    s=dict(structural or {}); sc=_scenarios(s); p=_primary(sc); legs=_leg_map(p); extra=[]
    for r in _rules(s,p):
        x=_extra_check(r,legs)
        if x:extra.append(x)
    checks=list(base.get('checks') or [])+extra
    mism=[x for x in checks if x.get('status')=='COMPUTED_MISMATCH']; unv=[x for x in checks if x.get('status')=='UNVERIFIED_NUMERIC_CLAIM']; hm=[x for x in unv if x.get('severity') in {'HARD','MAJOR'}]
    computed=sum(x.get('status') in {'COMPUTED_MATCH','COMPUTED_MISMATCH'} for x in checks)
    if base.get('status') == 'NOT_APPLICABLE_NO_STRUCTURE' and not checks:
        status='NOT_APPLICABLE_NO_STRUCTURE'
    else:
        status='FAIL_COMPUTED_MISMATCH' if mism else 'PROVISIONAL_HARD_MAJOR_NUMERIC_UNVERIFIED' if hm else 'PASS' if computed else 'NO_COMPUTABLE_NUMERIC_CLAIMS'
    # NRVE-2.0 must enforce this independently of NRVE-1.0 because its own
    # extension checks can turn a zero-computation base result into a valid
    # computed result.  Conversely, an empty/no-computation result is never
    # sufficient authority for numeric certification.
    blockers=[]
    if computed <= 0:
        blockers.append('NO_COMPUTED_NUMERIC_CHECKS')
    if mism:
        blockers.append('COMPUTED_NUMERIC_MISMATCH')
    if hm:
        blockers.append('HARD_OR_MAJOR_NUMERIC_CLAIM_UNVERIFIED')
    permitted = computed > 0 and not mism and not hm
    numeric_state=(
        'NOT_APPLICABLE_NO_STRUCTURE' if status == 'NOT_APPLICABLE_NO_STRUCTURE' else
        'ELIGIBLE_COMPUTED_CHECKS_PASS' if permitted else
        'BLOCKED_COMPUTED_MISMATCH' if mism else
        'BLOCKED_HARD_MAJOR_UNVERIFIED' if hm else
        'BLOCKED_ZERO_COMPUTED_CHECKS'
    )
    out={**base,'engine':NRVE_VERSION,'status':status,'checks':checks,'computed_checks':computed,'mismatches':mism,'unverified':unv,'hard_major_unverified':hm,
         'numeric_certification_state':numeric_state,'numeric_certification_blockers':blockers,
         'minimum_computed_checks_required':1,'final_numeric_certification_permitted':permitted,
         'structured_leg_operands':legs,'claim_boundary':'Arithmetic verifier only; no wave labels, degree, scenarios, or pattern family are created.'}
    out['determinism_sha256']=_h({'checks':checks,'legs':legs,'status':status})
    return out

if __name__=='__main__':
    print(json.dumps(verify(json.load(sys.stdin)),indent=2))
