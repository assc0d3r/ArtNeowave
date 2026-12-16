#!/usr/bin/env python3
"""NEOWAVE Post-Pattern Confirmation Engine (PPC-1.0).

Deterministically evaluates an explicit post-pattern confirmation contract against
completed OHLC bars. It does not assume that every pattern uses the same rule; the
structural provider must state the trigger basis and timing requirement.
"""
from __future__ import annotations
import hashlib,json,math
from typing import Any,Mapping,Optional
import pandas as pd

PPC_VERSION='PPC-1.0'

def _h(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def _f(v):
    try:
        x=float(v);return x if math.isfinite(x) else None
    except Exception:return None

def _time_col(df):return next((c for c in ('CandleEnd','Timestamp','CandleStart','Date','TradeDate') if c in df.columns),None)

def evaluate(structural:Optional[Mapping[str,Any]],frames:Mapping[str,pd.DataFrame])->dict:
    s=dict(structural or {}); c=s.get('post_pattern_confirmation_contract') or {}
    if not isinstance(c,Mapping) or not c:
        return {'engine':PPC_VERSION,'status':'NOT_CONFIGURED','confirmed':False,'structural_mutation_allowed':False,'claim_boundary':'No universal confirmation rule inferred.'}
    tf=str(c.get('timeframe') or '1D'); df=frames.get(tf)
    if not isinstance(df,pd.DataFrame) or df.empty:
        return {'engine':PPC_VERSION,'status':'UNTESTABLE','reason':f'{tf}_BARS_MISSING','confirmed':False,'structural_mutation_allowed':False}
    tc=_time_col(df)
    if not tc:return {'engine':PPC_VERSION,'status':'UNTESTABLE','reason':'TIMESTAMP_COLUMN_MISSING','confirmed':False,'structural_mutation_allowed':False}
    x=df.copy(); x[tc]=pd.to_datetime(x[tc],errors='coerce'); x=x[x[tc].notna()].sort_values(tc)
    sp=_f(c.get('final_leg_start_price')); ep=_f(c.get('final_leg_end_price')); st=c.get('final_leg_start_timestamp'); et=c.get('final_leg_end_timestamp') or c.get('completion_timestamp')
    direction=str(c.get('final_leg_direction') or ('DOWN' if sp is not None and ep is not None and ep<sp else 'UP' if sp is not None and ep is not None and ep>sp else 'UNKNOWN')).upper()
    if None in (sp,ep) or st is None or et is None or direction not in {'UP','DOWN'}:
        return {'engine':PPC_VERSION,'status':'UNTESTABLE','reason':'FINAL_LEG_OPERANDS_INCOMPLETE','confirmed':False,'structural_mutation_allowed':False}
    st=pd.Timestamp(st); et=pd.Timestamp(et); after=x[x[tc]>et]
    basis=str(c.get('trigger_basis') or 'CLOSE').upper()
    col='Close' if basis=='CLOSE' else ('High' if direction=='DOWN' else 'Low')
    target=sp
    hit=None
    for _,r in after.iterrows():
        val=_f(r.get(col))
        if val is None:continue
        ok=(val>=target) if direction=='DOWN' else (val<=target)
        if ok: hit=r; break
    final_leg_seconds=max(0.0,(et-st).total_seconds())
    require_full=bool(c.get('requires_full_last_leg_retrace',True)); max_mult=_f(c.get('max_retrace_duration_multiple'))
    result={'engine':PPC_VERSION,'timeframe':tf,'trigger_basis':basis,'final_leg_direction':direction,'final_leg_start_price':sp,'final_leg_end_price':ep,'target_price':target,'requires_full_last_leg_retrace':require_full,'max_retrace_duration_multiple':max_mult,'structural_mutation_allowed':False}
    if hit is None:
        result.update({'status':'PENDING','confirmed':False,'price_condition_met':False,'time_condition_met':None,'first_confirmation_timestamp':None})
    else:
        ht=pd.Timestamp(hit[tc]); elapsed=max(0.0,(ht-et).total_seconds()); ratio=(elapsed/final_leg_seconds) if final_leg_seconds>0 else None
        time_ok=True if max_mult is None else (ratio is not None and ratio<=max_mult)
        result.update({'price_condition_met':True,'first_confirmation_timestamp':str(ht),'confirmation_value':_f(hit.get(col)),'retrace_elapsed_seconds':elapsed,'final_leg_duration_seconds':final_leg_seconds,'retrace_time_ratio':ratio,'time_condition_met':time_ok,'confirmed':bool(time_ok),'status':'CONFIRMED' if time_ok else 'PRICE_CONFIRMED_TIME_FAILED'})
    result['determinism_sha256']=_h({k:v for k,v in result.items() if k!='determinism_sha256'})
    result['claim_boundary']='Evaluates only the explicit supplied confirmation contract; does not infer pattern family or completion.'
    return result

if __name__=='__main__':
    raise SystemExit('Use as a module; frames are required.')
