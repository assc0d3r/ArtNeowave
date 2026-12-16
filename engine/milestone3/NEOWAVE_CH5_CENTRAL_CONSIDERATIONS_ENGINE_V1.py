#!/usr/bin/env python3
"""NEOWAVE Chapter-5 Central Considerations / Construction of Polywaves engine.

Source authority: Mastering Elliott Wave, Master Bible, printed 5-1..5-67,
current 513-page PDF physical pages 184-250. This engine is evidence/construction validation only;
it never mutates canonical endpoints or labels.
"""
from __future__ import annotations
import hashlib, json, math
from typing import Any, Mapping

ENGINE_VERSION='CH5-CC-1.0'
SOURCE_AUTHORITY={
  'authority':'MASTER_BIBLE_CHAPTER_5_CENTRAL_CONSIDERATIONS',
  'source_sha256':'2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585',
  'raw_pdf_page_count':513,'physical_pdf_pages':[184,250],'printed_pages':'5-1..5-67','page_map_status':'PHYSICAL_184_250_VERIFIED; CHAPTER_PAGE_INDEX_5_1_TO_5_67_FROM_MASTER_BIBLE_INDEX; INDIVIDUAL_CHAPTER_PAGE_LOCATORS_UNVERIFIED_FROM_SCAN',
  'sections_physical_pdf_pages':{
    'chapter_toc':[184,185],
    'polywave_construction_and_impulsions':[186,209],
    'impulse_essential_construction_rules':[188,190],
    'impulse_breaking_point_and_channeling':[201,204],
    'impulse_fibonacci':[204,205],
    'impulse_degree_and_realistic_representations':[206,209],
    'correction_construction':[210,250],
    'flat_rules':[212,214],
    'zigzag_rules':[214,220],
    'triangle_rules_all_variations':[220,236],
    'correction_alternation_and_breaking_point':[237,238],
    'correction_channeling':[238,238],
    'correction_fibonacci_and_degree':[239,242],
    'correction_realistic_representations':[243,248],
    'chapter_transition':[249,250]
  }
}

def _hash(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False,default=str).encode()).hexdigest()

def _candidate_evidence_sha256(value):
    payload=json.dumps(value,sort_keys=True,separators=(",",":"),default=str,allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def _f(x):
    try:
        y=float(x); return y if math.isfinite(y) else None
    except Exception:return None
def _norm(x):return str(x or '').upper().strip().replace('-','_').replace(' ','_')
def _ratio(a,b):
    a,b=_f(a),_f(b)
    if a is None or b is None or b==0:return None
    return abs(a/b)
def _dist(c,key):
    e=c.get('endpoints') or {};p=e.get(str(key)) or e.get(_norm(key)) or e.get(f'wave_{key}')
    if isinstance(p,Mapping):
        v=p.get('price',p.get('y'));return _f(v)
    return _f(p)
def _price_len(c,a,b):
    pa,pb=_dist(c,a),_dist(c,b)
    return None if pa is None or pb is None else abs(pb-pa)
def _bar(c,key):
    e=c.get('endpoints') or {};p=e.get(str(key)) or e.get(_norm(key)) or e.get(f'wave_{key}')
    if isinstance(p,Mapping):return _f(p.get('index',p.get('bar_index',p.get('x'))))
    return None
def _time_len(c,a,b):
    x,y=_bar(c,a),_bar(c,b);return None if x is None or y is None else abs(y-x)
def _pred(v, pending=False):
    # Do not coerce strings, numbers or arbitrary objects into a source-rule PASS.
    if type(v) is not bool:
        return 'PENDING' if pending else 'UNTESTABLE'
    return 'PASS' if v else 'FAIL'

def _endpoint_sequence(c):
    values = [_dist(c, i) for i in range(6)]
    return values if all(v is not None for v in values) else None

def _measured_impulse_geometry(c):
    points = _endpoint_sequence(c)
    if points is None:
        return {"directions": None, "three_of_five_same_direction": None,
                "wave2_retraces_all_wave1": None, "wave4_retraces_all_wave3": None,
                "wave4_into_wave2_overlap": None}
    directions = []
    for i in range(5):
        delta = points[i + 1] - points[i]
        directions.append(1 if delta > 0 else -1 if delta < 0 else 0)
    up = sum(1 for d in directions if d > 0)
    down = sum(1 for d in directions if d < 0)
    three_of_five = max(up, down) >= 3
    w1_up = points[1] > points[0]
    w2_full = (points[2] <= points[0]) if w1_up else (points[2] >= points[0])
    w3_up = points[3] > points[2]
    w4_full = (points[4] <= points[2]) if w3_up else (points[4] >= points[2])
    w2_lo, w2_hi = sorted((points[1], points[2]))
    w4_lo, w4_hi = sorted((points[3], points[4]))
    overlap = max(w2_lo, w4_lo) <= min(w2_hi, w4_hi)
    return {"directions": directions,
            "three_of_five_same_direction": three_of_five,
            "wave2_retraces_all_wave1": w2_full,
            "wave4_retraces_all_wave3": w4_full,
            "wave4_into_wave2_overlap": overlap}

def _source_bound_value(record, field):
    if not isinstance(record, Mapping):
        return None
    refs = record.get('source_refs')
    value = record.get(field)
    if not isinstance(refs, (list, tuple)) or not refs or any(x in (None, '') for x in refs):
        return None
    return value if type(value) is bool else None
def _row(rule_id, result, evidence, severity='HARD', note=None, source_page=None):
    r={'rule_id':rule_id,'result':result,'severity':severity,'evidence':evidence,
       'source':{'authority':SOURCE_AUTHORITY['authority'],'printed_page':source_page or SOURCE_AUTHORITY['printed_pages'],'page_map_status':SOURCE_AUTHORITY.get('page_map_status')}}
    if note:r['note']=note
    return r

RULES={}
def _register(*ids):
    for x in ids:RULES[x]=x
_register(
'CH5-I-E1-FIVE-SEGMENTS','CH5-I-E2-THRUST-3OF5','CH5-I-E3-W2-NOT-FULL-RETRACE-W1',
'CH5-I-E4-W3-LONGER-W2','CH5-I-E5-W4-NOT-FULL-RETRACE-W3','CH5-I-E6-W5-MIN-38_2-W4',
'CH5-I-E7-W3-NOT-SHORTEST-1_3_5','CH5-I-EXT-LONGEST-WAVE','CH5-I-EXT-161_8',
'CH5-I-EXT-EXCEPTION-1ST','CH5-I-EXT-EXCEPTION-3RD-TERMINAL','CH5-I-ALT-PRICE-TIME-SEVERITY-INTRICACY-CONSTRUCTION',
'CH5-I-EQUALITY-NONEXT','CH5-I-OVERLAP-TRENDING','CH5-I-OVERLAP-TERMINAL',
'CH5-I-02-CHANNEL-REAL','CH5-I-24-CHANNEL-REAL','CH5-I-FIB-1ST-EXT','CH5-I-FIB-3RD-EXT','CH5-I-FIB-5TH-EXT',
'CH5-I-DEGREE','CH5-I-REALISTIC',
'CH5-C-DEFAULT-CORRECTIVE','CH5-C-FLAT-B-61_8','CH5-C-FLAT-C-38_2','CH5-C-FLAT-STRONG-B','CH5-C-FLAT-NORMAL-B',
'CH5-C-FLAT-WEAK-B','CH5-C-ZIG-A-MAX-61_8','CH5-C-ZIG-B-MIN-1','CH5-C-ZIG-C-BEYOND-A','CH5-C-ZIG-B-MAX-61_8',
'CH5-C-ZIG-C-NORMAL-61_8_161_8','CH5-C-ZIG-TRUNCATED','CH5-C-ZIG-ELONGATED','CH5-C-ALT-PRICE','CH5-C-ALT-TIME','CH5-C-CHANNELING','CH5-C-FIB-FLATS','CH5-C-FIB-ZIGZAGS','CH5-C-FIB-TRIANGLES','CH5-C-DEGREE','CH5-C-REALISTIC',
'CH5-T-GENERAL-FIVE-SEGMENTS','CH5-T-GENERAL-3_3','CH5-T-GENERAL-OVERLAP','CH5-T-B-38_2_261_8','CH5-T-THREE-RETRACE-50','CH5-T-TOUCHPOINT-4OF6','CH5-T-BD-BASELINE',
'CH5-T-CONTRACTING-THRUST-75_125','CH5-T-CONTRACTING-THRUST-EXTREME','CH5-T-CONTRACTING-E-SHORTEST','CH5-T-CONTRACTING-APEX-61_8','CH5-T-CONTRACTING-D_LT_C','CH5-T-CONTRACTING-E_LT_D',
'CH5-T-LIMITING-TIMING','CH5-T-HORIZONTAL','CH5-T-IRREGULAR','CH5-T-RUNNING',
'CH5-T-NONLIMITING-CONVERGENCE-EARLY-LATE','CH5-T-NONLIMITING-POST-THRUST',
'CH5-T-EXPANDING-A_OR_B-SMALLEST','CH5-T-EXPANDING-E-LARGEST','CH5-T-EXPANDING-NOT-B-ZIG','CH5-T-EXPANDING-E-COMPLEX','CH5-T-EXPANDING-E-BREAK','CH5-T-EXPANDING-BD','CH5-T-EXPANDING-THRUST-LIMIT','CH5-T-EXPANDING-BACKWARD-E',
'CH5-T-EXP-LIMITING','CH5-T-EXP-HORIZONTAL','CH5-T-EXP-IRREGULAR','CH5-T-EXP-RUNNING','CH5-T-EXP-NONLIMITING-APEX',
)

def _lengths_impulse(c):
    return {str(i):_price_len(c,i-1,i) for i in range(1,6)}

def _times_impulse(c):
    return {str(i):_time_len(c,i-1,i) for i in range(1,6)}

def _evaluate_impulse(c, rows, reassess):
    complete=c.get('pattern_complete') is True; L=_lengths_impulse(c);T=_times_impulse(c)
    segs=[L[str(i)] for i in range(1,6)]
    geometry = _measured_impulse_geometry(c)
    rows += [
      _row('CH5-I-E1-FIVE-SEGMENTS',_pred(all(x is not None for x in segs),complete),{'segment_lengths':L},source_page='5-2'),
      _row('CH5-I-E2-THRUST-3OF5',_pred(geometry.get('three_of_five_same_direction'),complete),{'measured_directions':geometry.get('directions'),'three_of_five_same_direction_assertion_ignored':c.get('three_of_five_same_direction')},source_page='5-2'),
      _row('CH5-I-E3-W2-NOT-FULL-RETRACE-W1',_pred(geometry.get('wave2_retraces_all_wave1') is False if geometry.get('wave2_retraces_all_wave1') is not None else None,complete),{'measured_wave2_retraces_all_wave1':geometry.get('wave2_retraces_all_wave1'),'caller_assertion_ignored':c.get('wave2_retraces_all_wave1')},source_page='5-2'),
      _row('CH5-I-E4-W3-LONGER-W2',_pred(L.get('3') is not None and L.get('2') is not None and L['3']>L['2'],complete),{'wave2':L.get('2'),'wave3':L.get('3')},source_page='5-2'),
      _row('CH5-I-E5-W4-NOT-FULL-RETRACE-W3',_pred(geometry.get('wave4_retraces_all_wave3') is False if geometry.get('wave4_retraces_all_wave3') is not None else None,complete),{'measured_wave4_retraces_all_wave3':geometry.get('wave4_retraces_all_wave3'),'caller_assertion_ignored':c.get('wave4_retraces_all_wave3')},source_page='5-2'),
      _row('CH5-I-E6-W5-MIN-38_2-W4',_pred(L.get('5') is not None and L.get('4') is not None and L['5']>=0.382*L['4'],complete),{'wave4':L.get('4'),'wave5':L.get('5'),'minimum_ratio':0.382},source_page='5-2'),
      _row('CH5-I-E7-W3-NOT-SHORTEST-1_3_5',_pred(L.get('1') is not None and L.get('3') is not None and L.get('5') is not None and L['3']>=min(L['1'],L['5']),complete),{'w1':L.get('1'),'w3':L.get('3'),'w5':L.get('5')},source_page='5-2'),
    ]
    ext=str(c.get('extension_wave','')).upper().replace('WAVE_','')
    if not ext:
        longest=max((v for v in segs if v is not None),default=None)
        if longest is not None: ext=str(1+segs.index(longest))
    ratios=[_ratio(segs[i],segs[j]) for i in range(5) for j in range(i+1,5) if segs[i] is not None and segs[j] is not None]
    maxr=max(ratios) if ratios else None
    rows.append(_row('CH5-I-EXT-LONGEST-WAVE',_pred(ext in ('1','3','5'),complete),{'declared_extension_wave':ext,'segment_lengths':segs},source_page='5-4'))
    extlen=segs[int(ext)-1] if ext in ('1','3','5') and segs[int(ext)-1] is not None else None
    others=sorted([segs[i] for i in range(5) if str(i+1)!=ext and segs[i] is not None],reverse=True)
    extpass = bool(extlen is not None and others and extlen >= 1.618 * others[0])
    first_exception = False
    first_exception_detail = None
    terminal_exception = False
    terminal_exception_detail = None
    if ext == '1':
        # Source wording compares the longest first wave against wave 3:
        # W1 may be less than 161.8% of W3, while W3 may extend no more
        # than 61.8% beyond W1's termination. Measure both from endpoints.
        r13 = _ratio(segs[0], segs[2]) if segs[0] is not None and segs[2] is not None else None
        points = _endpoint_sequence(c)
        extension_beyond = None
        if points is not None and points[1] != points[0]:
            direction = 1 if points[1] > points[0] else -1
            extension_beyond = max(0.0, direction * (points[3] - points[1]) / abs(points[1] - points[0]))
        first_exception = (r13 is not None and 1.0 <= r13 < 1.618 and
                           extension_beyond is not None and extension_beyond <= 0.618)
        first_exception_detail = {'wave1_over_wave3_ratio':r13,
                                  'wave3_extension_beyond_wave1_termination_over_wave1':extension_beyond,
                                  'required_maximum_extension':0.618,
                                  'exception_source':'CHAPTER_5_5_4_FIRST_WAVE_LONGEST'}
        rows.append(_row('CH5-I-EXT-EXCEPTION-1ST','PASS' if first_exception else 'UNTESTABLE' if r13 is None or extension_beyond is None else 'CONTEXTUAL',first_exception_detail,severity='CONTEXTUAL',source_page='5-4',note='No numeric lower tolerance is invented for “slightly shorter”; the observed ratio and terminal extension are exposed.'))
    if ext == '3':
        w5_lt_w3 = segs[4] is not None and segs[2] is not None and segs[4] < segs[2]
        r31 = _ratio(segs[2], segs[0]) if segs[2] is not None and segs[0] is not None else None
        terminal_ev = c.get('terminal_impulse_evidence') if isinstance(c.get('terminal_impulse_evidence'),Mapping) else {}
        terminal_ok = _source_bound_value(terminal_ev,'terminal_impulse_candidate')
        terminal_series = _norm(c.get('pattern_family')) in ('TERMINAL','TERMINAL_IMPULSE')
        terminal_exception = (terminal_series and r31 is not None and r31 < 1.618 and
                              w5_lt_w3 and terminal_ok is True)
        terminal_exception_detail = {'wave3_over_wave1_ratio':r31,'wave5_less_than_wave3':w5_lt_w3,
                                     'terminal_structure_series':terminal_series,
                                     'terminal_impulse_evidence':terminal_ev,
                                     'legacy_assertion_ignored':c.get('terminal_impulse_candidate')}
        rows.append(_row('CH5-I-EXT-EXCEPTION-3RD-TERMINAL','PASS' if terminal_exception else 'UNTESTABLE' if r31 is None or terminal_ok is None else 'CONTEXTUAL',terminal_exception_detail,severity='CONTEXTUAL',source_page='5-4',note='Remote exception requires a Terminal Structure-Series identity and candidate-bound source reference.'))
    extension_pass = bool(extpass or first_exception or terminal_exception)
    rows.append(_row('CH5-I-EXT-161_8','PASS' if extension_pass else ('FAIL' if extpass is False and complete and (ext in ('1','3','5')) else 'UNTESTABLE'),
                     {'extension_wave':ext,'extension_length':extlen,'next_longest':others[0] if others else None,
                      'required_ratio':1.618,'base_extension_pass':bool(extpass),
                      'first_wave_exception_applied':first_exception,'terminal_impulse_exception_applied':terminal_exception},
                     source_page='5-4',note='The 161.8% base test is source-defined; only a fully evidenced source exception can resolve it.'))
    extidx=int(ext) if ext in ('1','3','5') else None
    if extidx:
        pairs={1:(3,5),3:(1,5),5:(1,3)}[extidx]; vals=[]
        for a,b in (pairs,):
            ra=_ratio(segs[a-1],segs[b-1]) if segs[a-1] is not None and segs[b-1] is not None else None
            vals.append(ra)
        ratio_value = vals[0] if vals else None
        rows.append(_row('CH5-I-EQUALITY-NONEXT','CONTEXTUAL' if ratio_value is not None else 'UNTESTABLE',
                         {'extension_wave':ext,'nonextended_ratio':ratio_value,
                          'distance_to_equality':abs(ratio_value-1.0) if ratio_value is not None else None,
                          'distance_to_0_618':abs(ratio_value-0.618) if ratio_value is not None else None,
                          'distance_to_1_618':abs(ratio_value-1.618) if ratio_value is not None else None,
                          'source_tolerance':'NOT_SPECIFIED'},severity='CONTEXTUAL',source_page='5-8',
                         note='Source says tend toward equality and/or a Fibonacci relationship; no numeric pass tolerance is specified.'))
    overlap=geometry.get('wave4_into_wave2_overlap')
    fam=_norm(c.get('pattern_family'))
    expected_overlap = 'TERMINAL' in fam
    rows.append(_row('CH5-I-OVERLAP-TERMINAL' if expected_overlap else 'CH5-I-OVERLAP-TRENDING','UNTESTABLE',
                     {'endpoint_range_overlap_diagnostic_only':overlap,
                      'caller_assertion_ignored':c.get('overlap_wave4_into_wave2'),
                      'terminal_impulse_series':expected_overlap,
                      'caller_terminal_impulse_assertion_ignored':c.get('terminal_impulse'),
                      'required_evidence':'COMPLETE_WAVE2_AND_WAVE4_OHLC_OR_SUBWAVE_PATHS'},
                     severity='CONTEXTUAL',source_page='5-8',
                     note='Endpoint envelopes cannot certify whether any part of a wave entered another wave price zone; CH5 conditional-impulse specialist requires complete path coverage.'))
    # Alternation: require >=1 documented distinction among price/time/severity/intricacy/construction; time is preferential.
    alts=c.get('alternation_evidence') if isinstance(c.get('alternation_evidence'),Mapping) else {}
    alt_keys=[k for k in ('price','time','severity','intricacy','construction') if alts.get(k) is True]
    alt_ok = bool(alt_keys) if isinstance(alts.get('source_refs'),(list,tuple)) and alts.get('source_refs') else None
    rows.append(_row('CH5-I-ALT-PRICE-TIME-SEVERITY-INTRICACY-CONSTRUCTION',_pred(alt_ok,complete),{'documented_differences':alt_keys,'caller_assertion_ignored':c.get('alternation')},severity='HARD',source_page='5-5',note='Requires candidate-bound observations and source references; legacy Boolean assertions are not evidence.'))
    # Channeling hard/diagnostic inputs are explicit because line-fitting is not safely inferable from endpoints alone.
    ch=c.get('channeling_evidence',{}) if isinstance(c.get('channeling_evidence'),Mapping) else {}
    ch_refs=ch.get('source_refs') if isinstance(ch.get('source_refs'),(list,tuple)) else []
    ch02=ch.get('02_trendline_real') if ch_refs else None
    ch24=ch.get('24_trendline_real') if ch_refs else None
    rows.append(_row('CH5-I-02-CHANNEL-REAL',_pred(ch02,complete),{'02_trendline_real':ch02,'source_refs':list(ch_refs),'unverified_legacy_assertion':(c.get('channeling') or {}).get('02_trendline_real') if isinstance(c.get('channeling'),Mapping) else None,'revisions':ch.get('02_revisions',0)},severity='CONTEXTUAL',source_page='5-9'))
    rows.append(_row('CH5-I-24-CHANNEL-REAL',_pred(ch24,complete),{'24_trendline_real':ch24,'source_refs':list(ch_refs),'unverified_legacy_assertion':(c.get('channeling') or {}).get('24_trendline_real') if isinstance(c.get('channeling'),Mapping) else None,'revisions':ch.get('24_revisions',0),'bump_handling':ch.get('bump_handling')},severity='CONTEXTUAL',source_page='5-10'))
    # Fibonacci primary configurations.
    if ext=='1':
        r31=_ratio(segs[2],segs[0]);r53=_ratio(segs[4],segs[2]);
        ok=(r31 is not None and r53 is not None and abs(r31-0.618)<=0.05 and abs(r53-0.382)<=0.05) or (r31 is not None and r53 is not None and abs(r31-0.382)<=0.05 and abs(r53-0.618)<=0.05)
        rows.append(_row('CH5-I-FIB-1ST-EXT',_pred(ok,complete),{'wave3_to_wave1':r31,'wave5_to_wave3':r53,'allowed_pairs':[[0.618,0.382],[0.382,0.618]]},severity='CONTEXTUAL',source_page='5-11'))
    elif ext=='3':
        r31=_ratio(segs[2],segs[0]);r53=_ratio(segs[4],segs[2]);ok=r31 is not None and r31>1.618 and r53 is not None and min(abs(r53-0.618),abs(r53-1.618))<=0.05
        rows.append(_row('CH5-I-FIB-3RD-EXT',_pred(ok,complete),{'wave3_to_wave1':r31,'wave5_to_wave3':r53,'required_wave3_min':1.618,'wave5_relations':[0.618,1.618]},severity='CONTEXTUAL',source_page='5-12'))
    elif ext=='5':
        r31=_ratio(segs[2],segs[0]); total13=(segs[0]+segs[1]+segs[2]) if all(x is not None for x in segs[:3]) else None
        r5t=segs[4]/total13 if segs[4] is not None and total13 else None
        ok=r31 is not None and abs(r31-1.618)<=0.08 and r5t is not None and abs(r5t-1.618)<=0.08
        rows.append(_row('CH5-I-FIB-5TH-EXT',_pred(ok,complete),{'wave3_to_wave1':r31,'wave5_to_wave1_to_wave3':r5t,'required_relation':1.618},severity='CONTEXTUAL',source_page='5-12'))
    degree_ev=c.get('degree_evidence') if isinstance(c.get('degree_evidence'),Mapping) else {}
    degree_ok=bool(c.get('degree')) if degree_ev.get('source_refs') and c.get('degree') else None
    rows.append(_row('CH5-I-DEGREE',_pred(degree_ok,complete),{'degree':c.get('degree'),'symbol':c.get('degree_symbol'),'source_refs':degree_ev.get('source_refs')},severity='CONTEXTUAL',source_page='5-12',note='Degree requires candidate-bound source evidence; a nonempty caller string alone is not validation.'))
    realistic_ev=c.get('realistic_representation_evidence') if isinstance(c.get('realistic_representation_evidence'),Mapping) else {}
    realistic_ok=_source_bound_value(realistic_ev,'reviewed')
    rows.append(_row('CH5-I-REALISTIC',_pred(realistic_ok,complete),{'reviewed':realistic_ok,'source_refs':realistic_ev.get('source_refs'),'legacy_assertion_ignored':c.get('realistic_representation_reviewed'),'chart_geometry_ref':c.get('realistic_chart_ref')},severity='CONTEXTUAL',source_page='5-13'))

def _evaluate_correction(c,rows,reassess):
    complete=c.get('pattern_complete') is True; fam=_norm(c.get('pattern_family'));var=_norm(c.get('correction_variant'))
    correction_gate=c.get('correction_classification_evidence') if isinstance(c.get('correction_classification_evidence'),Mapping) else {}
    correction_refs=correction_gate.get('source_refs') if isinstance(correction_gate.get('source_refs'),(list,tuple)) else []
    impulse_failed=correction_gate.get('essential_impulse_rules_failed') if correction_refs else None
    bp_passed=correction_gate.get('breaking_point_passed') if correction_refs else None
    correction_gate_result=(impulse_failed is True and bp_passed is True) if type(impulse_failed) is bool and type(bp_passed) is bool else None
    rows.append(_row('CH5-C-DEFAULT-CORRECTIVE',_pred(correction_gate_result,complete), {'essential_impulse_rules_failed':impulse_failed,'breaking_point_passed':bp_passed,'source_refs':list(correction_refs),'legacy_assertions_ignored':{'fails_essential_impulse_rules':c.get('fails_essential_impulse_rules'),'breaking_point_passed':c.get('breaking_point_passed')}},severity='HARD',source_page='5-16',note='Default correction requires candidate-bound source-linked impulse-screen and Breaking Point evidence; legacy caller booleans are not authority.'))
    if 'FLAT' in fam or var in ('STRONG_B','NORMAL_B','WEAK_B','IRREGULAR_FAILURE','B_FAILURE','C_FAILURE','COMMON','ELONGATED_FLAT','RUNNING'):
        a,b,cx=[_price_len(c,x,y) for x,y in [('a_start','a_end'),('a_end','b_end'),('b_end','c_end')]] if c.get('named_endpoints') else (_price_len(c,'a0','a'),_price_len(c,'a','b'),_price_len(c,'b','c'))
        if a is None or b is None or cx is None:
            a=_f(c.get('a_length'));b=_f(c.get('b_length'));cx=_f(c.get('c_length'))
        br=_ratio(b,a);cr_a=_ratio(cx,a);cr_b=_ratio(cx,b)
        rows += [
          _row('CH5-C-FLAT-B-61_8','PASS' if br is not None and br>=0.618 else 'FAIL' if br is not None else 'PENDING' if complete else 'UNTESTABLE',{'b_a_ratio':br,'min':0.618},source_page='5-17'),
          _row('CH5-C-FLAT-C-38_2','PASS' if cr_a is not None and cr_a>=0.382 else 'FAIL' if cr_a is not None else 'PENDING' if complete else 'UNTESTABLE',{'c_a_ratio':cr_a,'min':0.382},source_page='5-17'),
        ]
        if br is not None:
            if br>1.0 and br<=1.236:
                label='STRONG_B'; pass_stage=(cr_a is not None and cr_a>=1.0)
            elif br>=0.81 and br<=1.0:
                label='NORMAL_B';pass_stage=(cr_b is not None and cr_b>=1.0)
            elif br>1.236:
                label='STRONG_B_EXTREME_UNRESOLVED'; pass_stage=None
            elif br>=0.618:
                label='WEAK_B';pass_stage=(cr_b is not None and cr_b<1.0)
            else:label='INVALID_B';pass_stage=False
            if label=='STRONG_B':
                if cr_a is not None and cr_a>1.618: label='ELONGATED_FLAT'
                elif cr_a is not None and cr_a<1.0: label='UNCONFIRMED_STRONG_B'
            if label=='NORMAL_B':
                if cr_b is not None and cr_b>1.382: label='ELONGATED_FLAT'
                elif cr_b is not None and cr_b<1.0: label='C_FAILURE'
            rows.append(_row('CH5-C-FLAT-STRONG-B','PASS' if label=='STRONG_B' else 'CONTEXTUAL',{'b_a_ratio':br,'c_a_ratio':cr_a,'classification':label},severity='CONTEXTUAL',source_page='5-18'))
            rows.append(_row('CH5-C-FLAT-NORMAL-B','PASS' if label in ('NORMAL_B','ELONGATED_FLAT','C_FAILURE') else 'CONTEXTUAL',{'b_a_ratio':br,'c_b_ratio':cr_b,'classification':label},severity='CONTEXTUAL',source_page='5-18'))
            rows.append(_row('CH5-C-FLAT-WEAK-B','PASS' if label=='WEAK_B' else 'CONTEXTUAL',{'b_a_ratio':br,'classification':label},severity='CONTEXTUAL',source_page='5-19'))
    if 'ZIG' in fam or var in ('NORMAL_ZIGZAG','TRUNCATED_ZIGZAG','ELONGATED_ZIGZAG'):
        a=_f(c.get('a_length'));b=_f(c.get('b_length'));cx=_f(c.get('c_length'));prev_imp=_f(c.get('previous_impulse_length_one_degree_up'))
        bra=_ratio(b,a);cra=_ratio(cx,a);c_total=_ratio(cx,a)
        rows += [
          _row('CH5-C-ZIG-A-MAX-61_8',_pred(_ratio(a,prev_imp)<=0.618 if a is not None and prev_imp is not None and _ratio(a,prev_imp) is not None else None,complete),{'a_vs_previous_impulse':_ratio(a,prev_imp),'previous_impulse_length':prev_imp},source_page='5-19',note='Missing parent-impulse context is untestable, not a PASS.'),
          _row('CH5-C-ZIG-B-MIN-1','PASS' if bra is not None and bra>=0.01 else 'FAIL' if bra is not None else 'PENDING' if complete else 'UNTESTABLE',{'b_a_ratio':bra,'min':0.01},source_page='5-19'),
          _row('CH5-C-ZIG-C-BEYOND-A','UNTESTABLE',{'caller_assertion_ignored':c.get('c_beyond_a'),'required_evidence':'SOURCE_BOUND_A_AND_C_TERMINAL_PIVOTS'},source_page='5-20',note='The legacy scalar assertion is not measurement evidence; the remaining-holds engine computes this from named leg endpoints.'),
          _row('CH5-C-ZIG-B-MAX-61_8','PASS' if bra is not None and bra<=0.618 else 'CONTEXTUAL' if c.get('b_is_not_termination') else 'FAIL' if bra is not None else 'UNTESTABLE',{'b_a_ratio':bra,'b_is_not_termination':c.get('b_is_not_termination')},source_page='5-20')
        ]
        if var=='TRUNCATED_ZIGZAG':
            valid=cra is not None and 0.382<=cra<0.618
            retrace=c.get('post_pattern_total_retrace_pct'); leg=c.get('triangle_leg_or_segment') is True
            rows.append(_row('CH5-C-ZIG-TRUNCATED','PASS' if valid and retrace is not None and retrace>=0.81 and leg else 'FAIL' if valid and retrace is not None and retrace<0.81 else 'PENDING' if complete else 'UNTESTABLE',{'c_a_ratio':cra,'post_total_retrace':retrace,'triangle_leg_or_segment':leg},source_page='5-21'))
        elif var=='ELONGATED_ZIGZAG':
            valid=cra is not None and cra>1.618;post=_f(c.get('post_pattern_retrace_of_c_pct'))
            rows.append(_row('CH5-C-ZIG-ELONGATED','PASS' if valid and post is not None and post>0.618 else 'PENDING' if complete else 'UNTESTABLE',{'c_a_ratio':cra,'post_retrace_c':post},source_page='5-22'))
        else:
            normal=cra is not None and 0.618<=cra<=1.618
            rows.append(_row('CH5-C-ZIG-C-NORMAL-61_8_161_8',_pred(normal,complete),{'c_a_ratio':cra,'range':[0.618,1.618]},severity='CONTEXTUAL',source_page='5-21'))
    # Chapter-wide correction alternation/time/channeling/fibonacci.
    alt=c.get('correction_alternation',{}) if isinstance(c.get('correction_alternation'),Mapping) else {}
    rows.append(_row('CH5-C-ALT-PRICE','PASS' if alt.get('price') is True else 'CONTEXTUAL' if alt.get('price') is False else 'UNTESTABLE',{'price_alternation':alt.get('price')},severity='CONTEXTUAL',source_page='5-34'))
    ta=_f(alt.get('time_a')); tb=_f(alt.get('time_b')); tc=_f(alt.get('time_c'))
    ratios = {'c_over_a':_ratio(tc,ta) if ta not in (None,0) and tc is not None else None,
              'c_over_b':_ratio(tc,tb) if tb not in (None,0) and tc is not None else None}
    exact = (ta is not None and tb is not None and tc is not None and
             (tc == ta or tc == tb or tc == 0.618*ta or tc == 1.618*ta or
              tc == 0.618*tb or tc == 1.618*tb or tc == ta+tb))
    rows.append(_row('CH5-C-ALT-TIME','CONTEXTUAL' if None not in (ta,tb,tc) else 'UNTESTABLE',
                     {'time_a':ta,'time_b':tb,'time_c':tc,'ratios':ratios,
                      'exact_source_relationship_observed':exact,'source_tolerance':'NOT_SPECIFIED'},
                     severity='CONTEXTUAL',source_page='5-34',
                     note='Source relationships are equality, 61.8%, 161.8%, or A+B; no tolerance is specified, so no approximate pass band is invented.'))
    ch=c.get('correction_channeling',{}) if isinstance(c.get('correction_channeling'),Mapping) else {}
    rows.append(_row('CH5-C-CHANNELING','PASS' if ch.get('status')=='CONFIRMED' else 'CONTEXTUAL' if ch.get('status') else 'UNTESTABLE',{'status':ch.get('status'),'zero_b_trendline':ch.get('zero_b_trendline'),'break_status':ch.get('break_status')},severity='CONTEXTUAL',source_page='5-35'))
    rows.append(_row('CH5-C-FIB-FLATS','PASS' if isinstance(c.get('fib_relationships'),Mapping) and c.get('fib_relationships',{}).get('category')=='FLAT' else 'CONTEXTUAL',{'fib_relationships':c.get('fib_relationships')},severity='CONTEXTUAL',source_page='5-35'))
    rows.append(_row('CH5-C-FIB-ZIGZAGS','PASS' if isinstance(c.get('fib_relationships'),Mapping) and c.get('fib_relationships',{}).get('category')=='ZIGZAG' else 'CONTEXTUAL',{'fib_relationships':c.get('fib_relationships')},severity='CONTEXTUAL',source_page='5-36'))
    rows.append(_row('CH5-C-FIB-TRIANGLES','PASS' if isinstance(c.get('fib_relationships'),Mapping) and c.get('fib_relationships',{}).get('category')=='TRIANGLE' else 'CONTEXTUAL',{'fib_relationships':c.get('fib_relationships')},severity='CONTEXTUAL',source_page='5-36'))
    rows.append(_row('CH5-C-DEGREE','PASS' if c.get('degree') else 'PENDING' if complete else 'UNTESTABLE',{'degree':c.get('degree'),'degree_symbol':c.get('degree_symbol')},severity='CONTEXTUAL',source_page='5-37'))
    rows.append(_row('CH5-C-REALISTIC','PASS' if c.get('realistic_representation_reviewed') is True else 'PENDING' if complete else 'UNTESTABLE',{'reviewed':c.get('realistic_representation_reviewed')},severity='CONTEXTUAL',source_page='5-37..5-41'))

def _evaluate_triangle(c,rows,reassess):
    complete=c.get('pattern_complete') is True; mode=_norm(c.get('triangle_mode','')); lengths={k:_f(v) for k,v in (c.get('wave_lengths') or {}).items()}
    a,b,cc,d,e=[lengths.get(x) for x in ('a','b','c','d','e')]
    rows += [
      _row('CH5-T-GENERAL-FIVE-SEGMENTS',_pred(all(v is not None for v in (a,b,cc,d,e)),complete),{'segments':lengths},source_page='5-23'),
      _row('CH5-T-GENERAL-3_3','UNTESTABLE',{'caller_assertion_ignored':c.get('each_segment_is_3'),'required_evidence':'FIVE_SOURCE_BOUND_CORRECTIVE_SUBDIVISIONS'},source_page='5-23'),
      _row('CH5-T-GENERAL-OVERLAP','UNTESTABLE',{'caller_assertion_ignored':c.get('segments_overlap_price_territory'),'required_evidence':'COMPLETE_A_TO_E_PRICE_PATH_RANGES'},source_page='5-23'),
      _row('CH5-T-B-38_2_261_8',_pred(_ratio(b,a) is not None and 0.382<=_ratio(b,a)<=2.618,complete),{'b_a_ratio':_ratio(b,a)},source_page='5-23'),
      _row('CH5-T-THREE-RETRACE-50','UNTESTABLE',{'caller_assertion_ignored':c.get('three_of_b_c_d_e_retrace_at_least_50'),'required_evidence':'MEASURED_B_C_D_E_RETRACEMENTS'},source_page='5-24'),
      _row('CH5-T-TOUCHPOINT-4OF6','UNTESTABLE',{'caller_touchpoint_count_ignored':c.get('same_degree_touchpoints'),'caller_non_limiting_flag_ignored':c.get('non_limiting_triangle'),'required_evidence':'EXPLICIT_SAME_DEGREE_0_A_B_C_D_E_PIVOT_MAP_AND_CHANNEL_INTERSECTIONS'},source_page='5-25'),
      _row('CH5-T-BD-BASELINE','UNTESTABLE',{'caller_assertion_ignored':c.get('bd_baseline_unbroken_until_e'),'required_evidence':'SOURCE_BOUND_B_D_LINE_AND_COMPLETE_C_E_PATHS'},source_page='5-26')
    ]
    if 'CONTRACT' in mode or mode=='':
        widest=_f(c.get('widest_wave_length')) or max([x for x in (a,b,cc,d,e) if x is not None],default=None)
        thrust=_f(c.get('thrust_distance'))
        rows += [
          _row('CH5-T-CONTRACTING-THRUST-75_125',_pred(thrust is not None and widest is not None and 0.75<=thrust/widest<=1.25,complete),{'thrust':thrust,'widest':widest},source_page='5-27'),
          _row('CH5-T-CONTRACTING-THRUST-EXTREME',_pred(c.get('thrust_exceeds_triangle_extreme') is True,complete),{'thrust_exceeds_triangle_extreme':c.get('thrust_exceeds_triangle_extreme')},source_page='5-28'),
          _row('CH5-T-CONTRACTING-E-SHORTEST',_pred(e is not None and e==min([x for x in (a,b,cc,d,e) if x is not None]),complete),{'e':e,'lengths':lengths},source_page='5-28'),
          _row('CH5-T-CONTRACTING-APEX-61_8',_pred(c.get('apex_within_61_8pct_longest_segment') is True,complete),{'apex_within_61_8pct_longest_segment':c.get('apex_within_61_8pct_longest_segment')},source_page='5-29'),
          _row('CH5-T-CONTRACTING-D_LT_C',_pred(d is not None and cc is not None and d<cc,complete),{'d':d,'c':cc},source_page='5-29'),
          _row('CH5-T-CONTRACTING-E_LT_D',_pred(e is not None and d is not None and e<d,complete),{'e':e,'d':d},source_page='5-29')
        ]
        if c.get('limiting_triangle') is True:
            apex_t=_f(c.get('apex_termination_fraction_of_triangle_time'))
            rows.append(_row('CH5-T-LIMITING-TIMING',_pred(apex_t is not None and 0.20<=apex_t<=0.40,complete),{'apex_termination_fraction_of_triangle_time':apex_t},source_page='5-28'))
        if c.get('horizontal_variation') is True:
            rows.append(_row('CH5-T-HORIZONTAL',_pred(c.get('trendlines_opposite_directions') is True and c.get('e_breaks_a_c_trendline') is not False,complete),{'trendlines_opposite_directions':c.get('trendlines_opposite_directions'),'e_breaks_a_c_trendline':c.get('e_breaks_a_c_trendline')},severity='CONTEXTUAL',source_page='5-28'))
        if c.get('irregular_variation') is True:
            rows.append(_row('CH5-T-IRREGULAR',_pred(b is not None and a is not None and b>a and c.get('trendlines_opposite_directions') is True and all((lengths.get(w) is None or lengths.get(w)<lengths.get(prev)) for w,prev in [('c','b'),('d','c'),('e','d')]),complete),{'lengths':lengths,'trendlines_opposite_directions':c.get('trendlines_opposite_directions')},source_page='5-30'))
        if c.get('running_variation') is True:
            ok=(b is not None and a is not None and b>a and b==max(x for x in (a,b,cc,d,e) if x is not None) and cc is not None and d is not None and e is not None and cc<b and d>cc and e<d and c.get('trendlines_same_direction_diverging') is True and (_ratio(thrust,widest) if thrust is not None and widest else None) is not None and _ratio(thrust,widest)<=2.618)
            rows.append(_row('CH5-T-RUNNING',_pred(ok,complete),{'lengths':lengths,'trendlines_same_direction_diverging':c.get('trendlines_same_direction_diverging'),'thrust_to_widest':_ratio(thrust,widest) if thrust and widest else None},severity='CONTEXTUAL',source_page='5-30'))
        if c.get('non_limiting_triangle') is True:
            apex_frac=_f(c.get('apex_convergence_fraction_of_triangle_time'));post=c.get('post_thrust_correction_into_apex_time_zone');rows.append(_row('CH5-T-NONLIMITING-CONVERGENCE-EARLY-LATE',_pred((apex_frac is not None and (apex_frac<0.20 or apex_frac>0.40)),complete),{'apex_convergence_fraction_of_triangle_time':apex_frac},severity='CONTEXTUAL',source_page='5-30'));rows.append(_row('CH5-T-NONLIMITING-POST-THRUST','PASS' if post is True else 'CONTEXTUAL' if post is False else 'UNTESTABLE',{'post_thrust_correction_into_apex_time_zone':post},severity='CONTEXTUAL',source_page='5-31'))
    elif 'EXPAND' in mode:
        widest=_f(c.get('widest_wave_length')) or max([x for x in (a,b,cc,d,e) if x is not None],default=None);thrust=_f(c.get('thrust_distance'))
        rows += [
          _row('CH5-T-EXPANDING-A_OR_B-SMALLEST',_pred(c.get('a_or_b_smallest') is True,complete),{'a_or_b_smallest':c.get('a_or_b_smallest')},source_page='5-31'),
          _row('CH5-T-EXPANDING-E-LARGEST',_pred(c.get('e_largest_almost_always') is True,complete),{'e_largest_almost_always':c.get('e_largest_almost_always')},severity='CONTEXTUAL',source_page='5-31'),
          _row('CH5-T-EXPANDING-NOT-B-ZIG',_pred(c.get('forbidden_larger_triangle_role') is False,complete),{'forbidden_larger_triangle_role':c.get('forbidden_larger_triangle_role')},source_page='5-31'),
          _row('CH5-T-EXPANDING-E-COMPLEX',_pred(c.get('e_is_most_complex') is True,complete),{'e_is_most_complex':c.get('e_is_most_complex')},severity='CONTEXTUAL',source_page='5-31'),
          _row('CH5-T-EXPANDING-E-BREAK',_pred(c.get('e_breaks_a_c_trendline') is True,complete),{'e_breaks_a_c_trendline':c.get('e_breaks_a_c_trendline')},severity='CONTEXTUAL',source_page='5-31'),
          _row('CH5-T-EXPANDING-BD',_pred(c.get('bd_baseline_same_as_contracting') is True,complete),{'bd_baseline_same_as_contracting':c.get('bd_baseline_same_as_contracting')},severity='CONTEXTUAL',source_page='5-31'),
          _row('CH5-T-EXPANDING-THRUST-LIMIT',_pred(thrust is not None and widest is not None and thrust<widest or c.get('powerful_larger_correction') is True,complete),{'thrust':thrust,'widest':widest,'powerful_larger_correction':c.get('powerful_larger_correction')},source_page='5-31'),
          _row('CH5-T-EXPANDING-BACKWARD-E',_pred(c.get('three_previous_waves_50pct_backward_e') is True,complete),{'three_previous_waves_50pct_backward_e':c.get('three_previous_waves_50pct_backward_e')},source_page='5-31')
        ]
        if c.get('limiting_triangle') is True: rows.append(_row('CH5-T-EXP-LIMITING',_pred(c.get('thrust_minimal_61_8_total_range') is True and c.get('b_wave_expanding_role_valid') is True,complete),{'thrust_minimal_61_8_total_range':c.get('thrust_minimal_61_8_total_range'),'b_wave_expanding_role_valid':c.get('b_wave_expanding_role_valid')},severity='CONTEXTUAL',source_page='5-32'))
        if c.get('horizontal_variation') is True: rows.append(_row('CH5-T-EXP-HORIZONTAL',_pred(c.get('horizontal_expanding_parameters_valid') is True,complete),{'horizontal_expanding_parameters_valid':c.get('horizontal_expanding_parameters_valid')},severity='CONTEXTUAL',source_page='5-32'))
        if c.get('irregular_variation') is True: rows.append(_row('CH5-T-EXP-IRREGULAR',_pred(c.get('irregular_expanding_parameters_valid') is True,complete),{'irregular_expanding_parameters_valid':c.get('irregular_expanding_parameters_valid')},severity='CONTEXTUAL',source_page='5-33'))
        if c.get('running_variation') is True: rows.append(_row('CH5-T-EXP-RUNNING',_pred(c.get('running_expanding_parameters_valid') is True,complete),{'running_expanding_parameters_valid':c.get('running_expanding_parameters_valid')},severity='CONTEXTUAL',source_page='5-33'))
        if c.get('non_limiting_triangle') is True: rows.append(_row('CH5-T-EXP-NONLIMITING-APEX',_pred(c.get('non_limiting_apex_backwards_40pct') is True,complete),{'non_limiting_apex_backwards_40pct':c.get('non_limiting_apex_backwards_40pct')},severity='CONTEXTUAL',source_page='5-33'))

def _endpoint_price_value(point: Any):
    """Read a price from either a scalar endpoint or an endpoint record."""
    if isinstance(point, Mapping):
        return _f(point.get('price', point.get('y')))
    return _f(point)


def _normalise_candidate_schema(candidate: Mapping[str, Any]) -> dict:
    """Adapt supported upstream candidate shapes to CH5's named-endpoint schema.

    The structural provider emits ``endpoints`` as an ordered list of pivot records.
    CH5 historically expected an endpoint mapping, so corrective candidates with a
    list raised ``AttributeError: 'list' object has no attribute 'get'``. Preserve
    numeric positions for impulse logic and add source-family aliases for corrective
    and triangle logic. This adapter only copies/normalises evidence; it never edits
    the caller's candidate or changes canonical structural labels.
    """
    c = dict(candidate)
    family = _norm(c.get('pattern_family', c.get('family')))
    raw_endpoints = c.get('endpoints')

    if isinstance(raw_endpoints, (list, tuple)):
        points = list(raw_endpoints)
        endpoints = {str(i): point for i, point in enumerate(points) if point is not None}

        # Impulse uses endpoint indices 0..5. Corrective patterns use A-start,
        # A-end/B-start, B-end/C-start, C-end (four sequential pivots).
        corrective_families = {
            'FLAT', 'ZIGZAG', 'NORMAL_ZIGZAG', 'TRUNCATED_ZIGZAG',
            'ELONGATED_ZIGZAG', 'CORRECTION', 'IRREGULAR_FAILURE',
            'RUNNING_CORRECTION', 'DOUBLE_ZIGZAG', 'TRIPLE_ZIGZAG',
            'DOUBLE_COMBINATION', 'TRIPLE_COMBINATION',
        }
        if len(points) == 4 and family in corrective_families:
            for alias, pos in (('a0', 0), ('a', 1), ('b', 2), ('c', 3)):
                if points[pos] is not None:
                    endpoints.setdefault(alias, points[pos])
            prices = [_endpoint_price_value(p) for p in points]
            derived = {
                'a_length': abs(prices[1] - prices[0]) if prices[0] is not None and prices[1] is not None else None,
                'b_length': abs(prices[2] - prices[1]) if prices[1] is not None and prices[2] is not None else None,
                'c_length': abs(prices[3] - prices[2]) if prices[2] is not None and prices[3] is not None else None,
            }
            for key, value in derived.items():
                if c.get(key) is None and value is not None:
                    c[key] = value

        c['endpoints'] = endpoints

        # A triangle has six endpoint pivots and five measured segments. The
        # triangle evaluator consumes a/e-labelled lengths, not endpoint records.
        if 'TRIANGLE' in family and len(points) == 6:
            existing_lengths = c.get('wave_lengths')
            if isinstance(existing_lengths, (list, tuple)):
                c['wave_lengths'] = {k: _f(v) for k, v in zip(('a', 'b', 'c', 'd', 'e'), existing_lengths)}
            elif not isinstance(existing_lengths, Mapping) or not existing_lengths:
                prices = [_endpoint_price_value(p) for p in points]
                c['wave_lengths'] = {
                    label: abs(prices[i + 1] - prices[i])
                    for i, label in enumerate(('a', 'b', 'c', 'd', 'e'))
                    if prices[i] is not None and prices[i + 1] is not None
                }
    elif raw_endpoints is not None and not isinstance(raw_endpoints, Mapping):
        # Unexpected endpoint types are treated as absent evidence, not allowed to
        # crash a full analysis or be misinterpreted as a valid mapping.
        c['endpoints'] = {}

    # Downstream code calls .items() on this field; constrain it to its declared
    # mapping-or-sequence schema while retaining absent measurements as unknown.
    wave_lengths = c.get('wave_lengths')
    if isinstance(wave_lengths, (list, tuple)):
        c['wave_lengths'] = {k: _f(v) for k, v in zip(('a', 'b', 'c', 'd', 'e'), wave_lengths)}
    elif wave_lengths is not None and not isinstance(wave_lengths, Mapping):
        c['wave_lengths'] = {}
    return c


def evaluate_candidate(candidate:Mapping[str,Any])->dict:
    c=_normalise_candidate_schema(candidate); fam=_norm(c.get('pattern_family',c.get('family'))); complete=c.get('pattern_complete') is True; rows=[];reassess=[]
    if fam in ('IMPULSE','IMPULSION','TRENDING_IMPULSE','TERMINAL','MOTIVE','TRENDING','TERMINAL_IMPULSE'):
        _evaluate_impulse(c,rows,reassess)
    elif fam in ('FLAT','ZIGZAG','NORMAL_ZIGZAG','TRUNCATED_ZIGZAG','ELONGATED_ZIGZAG','CORRECTION','IRREGULAR_FAILURE','RUNNING_CORRECTION','DOUBLE_ZIGZAG','TRIPLE_ZIGZAG','DOUBLE_COMBINATION','TRIPLE_COMBINATION'):
        _evaluate_correction(c,rows,reassess)
    elif 'TRIANGLE' in fam:
        _evaluate_triangle(c,rows,reassess)
    else:
        rows.append(_row('CH5-FAMILY-UNSUPPORTED','UNTESTABLE',{'pattern_family':fam},severity='HARD',source_page='5-1',note='Chapter 5 recognizes Impulsions and Corrections; unknown family cannot be silently classified.'))
    hard=[r['rule_id'] for r in rows if r['result']=='FAIL' and r['severity']=='HARD'];pending=[r['rule_id'] for r in rows if r['result'] in ('PENDING','UNTESTABLE')]
    # Contextual failures are never promoted to hard blocks. Source-defined hard failures are.
    status='BLOCKED' if hard else 'PENDING' if pending else 'PASS'
    return {'engine':ENGINE_VERSION,'source_authority':SOURCE_AUTHORITY,'candidate_id':c.get('candidate_id'),'pattern_family':fam,'status':status,'screen_status':status,'authority':'NONCERTIFYING_SCREEN_ONLY','certification_authority':'NONE','rules':rows,'hard_blockers':hard,'pending_rules':pending,'reassessment_triggers':sorted(set(reassess)),'structural_mutation_allowed':False,'canonical_selection':'NONE','final_lock_permitted':False,'audit_sha256':_hash({'candidate':c,'rules':rows,'reassessment':reassess})}

def _rejection_record(index, raw):
    try:
        digest = _hash(raw)
    except Exception:
        digest = hashlib.sha256(repr(raw).encode('utf-8', errors='replace')).hexdigest()
    return {'input_index':index,'status':'REJECTED_INVALID_CANDIDATE_SCHEMA',
            'code':'CH5_CANDIDATE_NOT_MAPPING','candidate_type':type(raw).__name__,
            'candidate_sha256':digest,'candidate_repr':repr(raw)[:240]}

def evaluate_candidates(candidates):
    if isinstance(candidates,Mapping):
        candidates=[candidates]
    elif candidates is None:
        candidates=[]
    elif not isinstance(candidates,(list,tuple)):
        candidates=[candidates]
    results=[]; rejected=[]
    for index, candidate in enumerate(candidates):
        if isinstance(candidate,Mapping):
            _result=evaluate_candidate(candidate)
            # Preserve the exact input record and its digest on the output row.
            # Downstream specialist binding resolves by this content envelope,
            # never by candidate_id or output/input array position.
            try:
                _source_envelope=json.loads(json.dumps(candidate,sort_keys=True,separators=(",",":"),default=str,allow_nan=False))
                _result["source_candidate_evidence_envelope"]=_source_envelope
                _result["source_candidate_evidence_envelope_sha256"]=_candidate_evidence_sha256(_source_envelope)
            except (TypeError,ValueError):
                _result["source_candidate_evidence_envelope"]=None
                _result["source_candidate_evidence_envelope_sha256"]=None
                _result.setdefault("hard_blockers",[]).append("CH5_SOURCE_CANDIDATE_EVIDENCE_ENVELOPE_NOT_CANONICAL")
                _result["status"]="BLOCKED"
            results.append(_result)
        else:
            rejected.append(_rejection_record(index,candidate))
    holds=[{'candidate_id':r['candidate_id'],'status':r['status'],'pending_rules':r['pending_rules']} for r in results if r['status']!='PASS']
    holds.extend({'code':x['code'],'input_index':x['input_index'],'status':x['status']} for x in rejected)
    return {'engine':ENGINE_VERSION,'source_authority':SOURCE_AUTHORITY,
            'status':'PARTIAL_EVALUATION' if rejected else 'CANDIDATES_EVALUATED',
            'input_candidate_count':len(candidates),'candidate_count':len(results),
            'rejected_candidate_count':len(rejected),'rejected':rejected,'candidates':results,
            'hard_blockers':[x for r in results for x in r['hard_blockers']],
            'certification_holds':holds,'rule_count':len(RULES),
            'registered_rule_ids':sorted(RULES),'toc_branch_coverage_pct':None,
            'structural_mutation_allowed':False,'canonical_selection':'NONE',
            'certification_authority':'NONE','final_lock_permitted':False,
            'determinism_sha256':_hash({'candidates':results,'rejected':rejected})}
