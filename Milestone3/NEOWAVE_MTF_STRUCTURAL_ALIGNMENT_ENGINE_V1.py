#!/usr/bin/env python3
"""NEOWAVE Multi-Timeframe Structural Alignment Engine (MSA-1.0).
Parent-degree authority matrix; never majority-votes a wave count.
"""
from __future__ import annotations
import hashlib,json
from typing import Any,Mapping,Optional
MSA_VERSION='MSA-1.0'

def _h(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def _norm(v):
    s=str(v or '').upper()
    if any(x in s for x in ('UP','BULL','LONG')):return 'UP'
    if any(x in s for x in ('DOWN','BEAR','SHORT')):return 'DOWN'
    return 'UNKNOWN'

def evaluate(structural:Optional[Mapping[str,Any]])->dict:
    s=dict(structural or {}); raw=s.get('mtf_structure') or {}
    if not isinstance(raw,Mapping):raw={}
    dirs={}
    for tf in ('1D','3H','1H'):
        v=raw.get(tf) or raw.get(tf.lower()) or {}
        if isinstance(v,Mapping): v=v.get('direction') or v.get('structural_direction') or v.get('bias')
        dirs[tf]=_norm(v)
    d,h3,h1=dirs['1D'],dirs['3H'],dirs['1H']
    if 'UNKNOWN' in dirs.values():state='PARTIAL'
    elif d==h3==h1:state='ALIGNED'
    elif d==h3 and h1!=d:state='PULLBACK_WAIT'
    elif h3==h1 and d!=h3:state='COUNTERTREND_ONLY'
    elif h3==d and h1!=d:state='LOWER_DEGREE_DIVERGENCE'
    else:state='MIXED'
    policy=s.get('mtf_alignment_policy') or {}; require=bool(policy.get('require_parent_alignment_for_execution',False)) if isinstance(policy,Mapping) else False
    permit=(state=='ALIGNED') if require else None
    out={'engine':MSA_VERSION,'status':state,'directions':dirs,'authority_order':['1D','3H','1H'],'policy':policy,'execution_alignment_permitted':permit,'structural_mutation_allowed':False,'claim_boundary':'Parent-degree alignment evidence only; no wave count is created or changed.'}
    out['determinism_sha256']=_h({k:out[k] for k in ('directions','authority_order','policy','status')})
    return out
