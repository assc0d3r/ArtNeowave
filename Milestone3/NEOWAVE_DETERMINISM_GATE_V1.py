#!/usr/bin/env python3
"""NEOWAVE Determinism Gate (DG-1.0).

Fail-closed reproducibility gate. It does not judge whether a NeoWave interpretation
is correct; it verifies whether a proposed final lock is represented with enough
structured, reproducible evidence to be independently re-evaluated.
"""
from __future__ import annotations
import hashlib,json,re
from typing import Any,Mapping,Optional
DG_VERSION='DG-1.0'
NUMERIC_WORDS=('retrac','ratio','percent','%','extension','shortest','overlap','equal','time','duration','fibonacci','1.618','0.618','2.618')

def _h(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def _scenarios(s):
    r=s.get('scenario_registry') or s.get('scenarios') or []
    return list(r.values()) if isinstance(r,Mapping) else r if isinstance(r,list) else []
def _rules(s):
    r=s.get('rule_ledger') or s.get('rules') or []
    return r if isinstance(r,list) else []
def _sev(r):
    x=' '.join(str(r.get(k,'')) for k in ('severity','status','rule_status')).lower()
    return 'HARD' if 'hard' in x else 'MAJOR' if 'major' in x else 'SUPPORTING'
def _res(r):return str(r.get('result',r.get('state',r.get('status','')))).upper()

def evaluate(structural:Optional[Mapping[str,Any]],dsee:Optional[Mapping[str,Any]]=None,nrve:Optional[Mapping[str,Any]]=None,tpp:Optional[Mapping[str,Any]]=None,ppc:Optional[Mapping[str,Any]]=None)->dict:
    s=dict(structural or {}); dsee=dict(dsee or {}); nrve=dict(nrve or {}); tpp=dict(tpp or {}); ppc=dict(ppc or {})
    blockers=[]; warnings=[]
    if not s:blockers.append('CANONICAL_STRUCTURE_MISSING')
    scenarios=_scenarios(s); rules=_rules(s)
    primary=next((x for x in scenarios if isinstance(x,Mapping) and str(x.get('classification','')).upper()=='PRIMARY'),scenarios[0] if scenarios else {})
    # Final/canonical endpoints must be exact enough to replay.
    eps=(primary.get('endpoints') if isinstance(primary,Mapping) else None) or s.get('wave_endpoints') or []
    if isinstance(eps,Mapping):eps=list(eps.values())
    endpoint_issues=[]
    for i,e in enumerate(eps if isinstance(eps,list) else []):
        if not isinstance(e,Mapping):continue
        price=e.get('price') if 'price' in e else e.get('end_price')
        ts=e.get('timestamp') or e.get('date') or e.get('end_timestamp')
        if price is None or ts is None:endpoint_issues.append(i)
    if scenarios and not eps:warnings.append('PRIMARY_ENDPOINT_LEDGER_ABSENT')
    if endpoint_issues:blockers.append('ENDPOINTS_NOT_REPLAYABLE')
    # Numeric hard/major PASS rows should have independent computation or structured operands.
    computed_ids={str(x.get('rule_id')) for x in nrve.get('checks',[]) if x.get('status') in {'COMPUTED_MATCH','COMPUTED_MISMATCH'}}
    prose_numeric=[]
    for r in rules:
        if not isinstance(r,Mapping):continue
        if _sev(r) not in {'HARD','MAJOR'} or _res(r) not in {'PASS','PASSED','VALID','SATISFIED','PASS_SUPPORTING'}:continue
        blob=' '.join(str(r.get(k,'')) for k in ('family','rule_id','evidence','reason')).lower()
        likely=any(w in blob for w in NUMERIC_WORDS)
        rid=str(r.get('rule_id') or r.get('id') or '')
        if likely and not isinstance(r.get('numeric_check'),Mapping) and rid not in computed_ids:
            prose_numeric.append(rid or 'UNKNOWN')
    if prose_numeric:blockers.append('HARD_MAJOR_NUMERIC_PASS_NOT_STRUCTURED')
    # If DSEE itself is blocked, reproducibility is blocked. Ambiguities warn unless a structural endpoint explicitly claims resolution.
    if dsee and dsee.get('status')=='BLOCKED':blockers.append('DETERMINISTIC_OHLC_EVIDENCE_BLOCKED')
    ambiguity=sum(v.get('ambiguity_count',0) for v in (dsee.get('timeframes') or {}).values() if isinstance(v,Mapping)) if dsee else 0
    if ambiguity:warnings.append('OHLC_INTRABAR_ORDER_AMBIGUITIES_PRESENT')
    if nrve.get('mismatches'):blockers.append('NUMERIC_COMPUTED_MISMATCH')
    if tpp.get('binding_failures'):blockers.append('BINDING_TIME_PRICE_POLICY_FAILURE')
    if ppc.get('status')=='PRICE_CONFIRMED_TIME_FAILED':blockers.append('POST_PATTERN_TIME_CONFIRMATION_FAILED')
    status='PASS' if not blockers else 'BLOCKED'
    out={'engine':DG_VERSION,'status':status,'final_lock_permitted':not blockers,'blockers':sorted(set(blockers)),'warnings':sorted(set(warnings)),'prose_only_numeric_hard_major_pass_rules':prose_numeric,'endpoint_issue_indices':endpoint_issues,'dsee_hash':dsee.get('determinism_sha256'),'nrve_status':nrve.get('status'),'tpp_status':tpp.get('status'),'ppc_status':ppc.get('status'),'structural_mutation_allowed':False,'claim_boundary':'Reproducibility/evidence gate only; not a probability of correct count or profit.'}
    out['determinism_sha256']=_h({k:out[k] for k in ('status','blockers','warnings','prose_only_numeric_hard_major_pass_rules','endpoint_issue_indices','dsee_hash','nrve_status','tpp_status','ppc_status')})
    return out
