#!/usr/bin/env python3
"""$NEOWAVE Chapter 8 — Construction of Complex Polywaves, Multiwaves, etc.
Source authority: Master Bible, current 513-page PDF physical pages 287-334 / printed 8-1..8-48.
Evidence engine only; never creates/mutates canonical wave endpoints or labels.
"""
from __future__ import annotations
import hashlib,json,math,re,importlib.util,sys
from pathlib import Path
from typing import Any,Mapping
ENGINE='CH8-CMPX-1.1-SOURCE-TOPOLOGY-MEASURED'
SOURCE={
 'authority':'MASTER_BIBLE_CHAPTER_8_CONSTRUCTION_OF_COMPLEX_POLYWAVES_MULTIWAVES',
 'source_sha256':'2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585',
 'physical_pdf_pages':[287,334],'printed_pages':'8-1..8-48',
 'source_specific_reviewed_pages':[293,302,303,308,309,310,311,313,314,315,316,317,318,331,332],
 'sections':{
  'complex_polywaves':'8-1..8-15','multiwaves':'8-16..8-17','complex_multiwaves':'8-18',
  'macrowaves':'8-18','alternation':'8-19..8-20','extensions':'8-21..8-26','start_count':'8-27..8-30'
 }
}
TOPICS=(
 'COMPLEX_POLYWAVE_STANDARD','COMPLEX_POLYWAVE_NONSTANDARD','ADDITIONAL_RETRACEMENT_RULES',
 'NONSTANDARD_CONDITION_1','NONSTANDARD_CONDITION_2','SMALL_X_WAVE_SERIES','LARGE_X_WAVE_SERIES',
 'COMPLEX_CORRECTION_REVIEW','MULTIWAVE_IMPULSIVE','MULTIWAVE_CORRECTIVE','COMPLEX_MULTIWAVE',
 'MACROWAVE_IMPULSIVE','MACROWAVE_CORRECTIVE','ALTERNATION_INTRICACY','ALTERNATION_CONSTRUCTION',
 'EXTENSION_VS_SUBDIVISION','EXTENDED_WAVE_IDENTIFICATION','WAVE_1_EXTENSION','WAVE_3_EXTENSION',
 'WAVE_5_EXTENSION','WAVE1_VARIANT','WAVE3_VARIANT','WAVE5_VARIANT','WAVE5_FALSE_BREAK','WAVE5_EXTERNAL_RELATION','WAVE13_RELATION','WAVE4_RETRACE_38_2','LOSS_OF_MOMENTUM','START_POINT_VALIDATION','FIFTH_WAVE_FAILURE_START',
 'TERMINATION_NOT_EXTREME','HIGHER_DEGREE_RELATIONSHIP','SOURCE_DIAGRAM_REVIEW'
)

# Source-specific small/large X-wave series. The exact visual component classes are preserved rather than inferred.
SMALL_X_SERIES=(
 'DOUBLE_ZIGZAG','DOUBLE_COMBINATION_TRIANGLE','DOUBLE_COMBINATION_ZIGZAG',
 'DOUBLE_FLAT','DOUBLE_COMBINATION_TRIANGLE_ALT','TRIPLE_ZIGZAG','TRIPLE_COMBINATION_A','TRIPLE_COMBINATION_B'
)
LARGE_X_SERIES=('DOUBLE_THREE_COMBINATION','DOUBLE_THREE','TRIPLE_THREE_COMBINATION','TRIPLE_THREE')


def _hash(x):
 # ASCII-escaped JSON is still UTF-8 and remains hashable even for lone surrogates.
 payload=json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False,default=str).encode('utf-8')
 return hashlib.sha256(payload).hexdigest()

def _json_safe(x):
 if x is None or isinstance(x,(str,bool,int)):
  return x
 if isinstance(x,float):
  return x if math.isfinite(x) else {"__nonfinite_float__":repr(x)}
 if isinstance(x,Mapping):
  return {str(k):_json_safe(v) for k,v in x.items()}
 if isinstance(x,(list,tuple)):
  return [_json_safe(v) for v in x]
 return {"__type__":type(x).__name__,"__repr__":repr(x)[:4096]}

def _snapshot_value(value, active=None, state=None):
 # JSON-compatible records retain their complete semantic content. Unsupported
 # Python objects are represented by explicit type/repr envelopes; cycles and
 # unreadable objects are marked incomplete instead of being silently omitted.
 if active is None: active=set()
 if state is None: state={'complete':True}
 if value is None or isinstance(value,(str,bool)):
  return value
 if isinstance(value,int):
  try: str(value)
  except ValueError:
   # Preserve exact large-integer magnitude without relying on Python's decimal
   # string digit limit. The snapshot remains semantically complete.
   width=max(1,((~value).bit_length()+8)//8) if value < 0 else max(1,(value.bit_length()+8)//8)
   return {'__python_int_signed_big_endian_hex__':value.to_bytes(width,'big',signed=True).hex()}
  return value
 if isinstance(value,float):
  return value if math.isfinite(value) else {'__nonfinite_float__':repr(value)}
 oid=id(value)
 if oid in active:
  state['complete']=False
  return {'__cycle__':type(value).__name__}
 if isinstance(value,Mapping):
  active.add(oid)
  try:
   items=list(value.items())
   if all(isinstance(k,str) for k,_ in items):
    out={k:_snapshot_value(v,active,state) for k,v in items}
   else:
    out={'__mapping_items__':[[ _snapshot_value(k,active,state), _snapshot_value(v,active,state)] for k,v in items]}
   return out
  except Exception as exc:
   state['complete']=False
   return {'__python_type__':f'{type(value).__module__}.{type(value).__qualname__}',
           '__snapshot_error__':f'{type(exc).__name__}: {exc}'}
  finally:
   active.remove(oid)
 if isinstance(value,(list,tuple)):
  active.add(oid)
  try: return [_snapshot_value(v,active,state) for v in value]
  except Exception as exc:
   state['complete']=False
   return {'__python_type__':f'{type(value).__module__}.{type(value).__qualname__}',
           '__snapshot_error__':f'{type(exc).__name__}: {exc}'}
  finally: active.remove(oid)
 if isinstance(value,(bytes,bytearray,memoryview)):
  try: return {'__bytes_hex__':bytes(value).hex()}
  except Exception as exc:
   state['complete']=False
   return {'__python_type__':type(value).__name__,'__snapshot_error__':str(exc)}
 if isinstance(value,(set,frozenset)):
  active.add(oid)
  try:
   values=[_snapshot_value(v,active,state) for v in value]
   values.sort(key=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False))
   return {'__set__':values}
  except Exception as exc:
   state['complete']=False
   return {'__python_type__':type(value).__name__,'__snapshot_error__':f'{type(exc).__name__}: {exc}'}
  finally: active.remove(oid)
 try:
  rendered=repr(value)
 except Exception as exc:
  rendered=f'<repr-failed:{type(exc).__name__}>'
 state['complete']=False
 return {'__python_type__':f'{type(value).__module__}.{type(value).__qualname__}',
         '__repr__':rendered}


def _is_json_compatible(value, active=None):
 if value is None or isinstance(value,(str,bool)): return True
 if isinstance(value,int):
  try: str(value); return True
  except ValueError: return False
 if isinstance(value,float): return math.isfinite(value)
 if active is None: active=set()
 oid=id(value)
 if oid in active: return False
 if isinstance(value,dict):
  if not all(isinstance(k,str) for k in value): return False
  active.add(oid)
  try: return all(_is_json_compatible(v,active) for v in value.values())
  finally: active.remove(oid)
 if isinstance(value,(list,tuple)):
  active.add(oid)
  try: return all(_is_json_compatible(v,active) for v in value)
  finally: active.remove(oid)
 return False


def _record_context(value):
 state={'complete':True}
 snapshot=_snapshot_value(value,state=state)
 basis='CANONICAL_JSON_UTF8' if _is_json_compatible(value) else 'TYPED_SNAPSHOT_JSON_UTF8'
 payload=json.dumps(snapshot,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('utf-8')
 digest=hashlib.sha256(payload).hexdigest()
 return {'record_hash':digest,'input_record_sha256':digest,'record_hash_algorithm':'SHA256',
         'record_hash_basis':basis,'raw_record_snapshot':snapshot,
         'raw_record_preserved':True,'raw_record_snapshot_complete':bool(state['complete'])}


def _safe_hash(x):
 return _record_context(x)['record_hash']


_OBSERVATION_MAPPING_FIELDS=(
 'standard_type','nonstandard_type','additional_retracement','condition1','condition2',
 'x_wave','review','multiwave_impulsive','multiwave_corrective','complex_multiwave',
 'macrowave_impulsive','macrowave_corrective','alternation','extension_subdivision',
 'extended_wave_analysis','loss_of_momentum','start_count','fifth_wave_failure_start',
 'termination_point','higher_degree_relationship','diagram_review',
)
_NUMERIC_FIELDS={
 'additional_retracement':('next_retrace_ratio',),
 'condition1':('first_correction_retrace_ratio',),
 'condition2':('second_retrace_of_first',),
 'x_wave':('price_ratio_to_previous_correction',),
 'complex_multiwave':('next_correction_retrace_ratio',),
 'extended_wave_analysis':('wave4_retrace_of_wave3_pct',),
}
_INTEGER_FIELDS={
 'nonstandard_type':('corrective_polywaves_compacted_to_3_count',),
 'multiwave_impulsive':('thrust_wave_polywave_count','corrective_polywave_count'),
 'multiwave_corrective':('subdivided_five_count',),
 'macrowave_impulsive':('multiwave_components','polywave_components'),
 'macrowave_corrective':('multiwave_components','polywave_components'),
}
_BOOLEAN_FIELDS={
 'standard_type':('contains_impulsive_polywave',),
 'nonstandard_type':('separated_by_mono_or_corrective_polywave',),
 'additional_retracement':('another_corrective_immediately_after',),
 'condition1':('two_compacted_corrections_separated','x_wave_one_level_lower'),
 'condition2':('three_compacted_corrections','same_complexity','higher_complexity_present'),
 'x_wave':('series_table_valid',),
 'review':('logic_rules_checked','diagram_realism_reviewed'),
 'multiwave_impulsive':('longest_correction_adjacent_to_extended','alternation_maintained'),
 'multiwave_corrective':('b_wave_is_corrective',),
 'complex_multiwave':('source_rules_reapplied',),
 'macrowave_impulsive':('triplexity',),
 'macrowave_corrective':('only_one_multiwave',),
 'extension_subdivision':('evaluated_independently',),
 'extended_wave_analysis':('wave2_more_complex_than_wave4','wave4_more_complex_than_wave2','wave4_more_time_than_wave2'),
 'start_count':('start_point_is_known_termination','started_from_major_high_or_low','high_low_is_actual_pattern_termination'),
 'fifth_wave_failure_start':('upside_count_starts_above_failure_level',),
 'termination_point':('not_highest_or_lowest_possible',),
 'higher_degree_relationship':('relationship_reviewed',),
 'diagram_review':('source_figure_reviewed','figure_matches_structure'),
}
_STRING_FIELDS={
 'standard_type':('pattern_class','most_subdivided_kind'),
 'x_wave':(),
 'complex_multiwave':('component_type',),
 'macrowave_impulsive':('triplexity_context',),
 'macrowave_corrective':('multiwave_location',),
 'extended_wave_analysis':('extended_wave',),
}


def _schema_error(path,code,expected,actual,detail):
 return {'path':path,'code':code,'expected_type':expected,'actual_type':actual,'detail':detail}


def _validate_candidate_shape(candidate):
 errors=[]
 if not isinstance(candidate,Mapping):
  return [_schema_error('$','EXPECTED_OBJECT','mapping',type(candidate).__name__,'Candidate record must be a mapping.')]
 for field in ('candidate_id','pattern_family'):
  if field in candidate and candidate[field] is not None and not isinstance(candidate[field],str):
   errors.append(_schema_error(f'$.{field}','INVALID_FIELD_TYPE','string|null',type(candidate[field]).__name__,f'{field} must be a string or null.'))
 if 'chapter8_structure' in candidate and not isinstance(candidate['chapter8_structure'],Mapping):
  errors.append(_schema_error('$.chapter8_structure','INVALID_STRUCTURE_ENVELOPE','mapping',type(candidate['chapter8_structure']).__name__,
                              'chapter8_structure must be a mapping when supplied.'))
 if 'chapter8_observations' in candidate and 'complex_wave_observations' in candidate:
  errors.append(_schema_error('$','AMBIGUOUS_OBSERVATION_CONTAINERS','exactly_one_container','both_present',
                               'Supply chapter8_observations or complex_wave_observations, not both; neither source is silently preferred.'))
 if 'chapter8_observations' in candidate:
  obs=candidate['chapter8_observations']; obs_path='$.chapter8_observations'
 elif 'complex_wave_observations' in candidate:
  obs=candidate['complex_wave_observations']; obs_path='$.complex_wave_observations'
 else:
  obs={}; obs_path='$.chapter8_observations'
 if not isinstance(obs,Mapping):
  errors.append(_schema_error(obs_path,'INVALID_OBSERVATION_CONTAINER','mapping',type(obs).__name__,
                              'Chapter 8 observations must be a mapping when supplied.'))
  return errors
 if 'pattern_family' in obs and obs['pattern_family'] is not None and not isinstance(obs['pattern_family'],str):
  errors.append(_schema_error(obs_path+'.pattern_family','INVALID_FIELD_TYPE','string|null',type(obs['pattern_family']).__name__,
                              'Observation pattern_family must be a string or null.'))
 for name in _OBSERVATION_MAPPING_FIELDS:
  if name not in obs: continue
  obj=obs[name]; base=f'{obs_path}.{name}'
  if not isinstance(obj,Mapping):
   errors.append(_schema_error(base,'INVALID_NESTED_CONTAINER','mapping',type(obj).__name__,
                               f'{name} must be a mapping when supplied.'))
   continue
  for field in _NUMERIC_FIELDS.get(name,()):
   if field not in obj or obj[field] is None: continue
   value=obj[field]
   if isinstance(value,bool) or not isinstance(value,(int,float)) or (isinstance(value,float) and not math.isfinite(value)):
    errors.append(_schema_error(base+'.'+field,'INVALID_NUMERIC_VALUE','finite_number',type(value).__name__,
                                f'{field} must be a finite number or null.'))
  for field in _INTEGER_FIELDS.get(name,()):
   if field not in obj or obj[field] is None: continue
   value=obj[field]
   if isinstance(value,bool) or not isinstance(value,int) or value < 0:
    errors.append(_schema_error(base+'.'+field,'INVALID_INTEGER_VALUE','nonnegative_integer',type(value).__name__,
                                f'{field} must be a nonnegative integer or null.'))
  for field in _BOOLEAN_FIELDS.get(name,()):
   if field not in obj or obj[field] is None: continue
   value=obj[field]
   if not isinstance(value,bool):
    errors.append(_schema_error(base+'.'+field,'INVALID_BOOLEAN_VALUE','boolean',type(value).__name__,
                                f'{field} must be a boolean; truthy strings/numbers are not accepted.'))
  for field in _STRING_FIELDS.get(name,()):
   if field not in obj or obj[field] is None: continue
   value=obj[field]
   if not isinstance(value,(str,int)) or isinstance(value,bool):
    errors.append(_schema_error(base+'.'+field,'INVALID_STRING_VALUE','string_or_integer_label',type(value).__name__,
                                f'{field} must be a string or integer label.'))
  if name=='loss_of_momentum' and 'situations' in obj:
   vals=obj['situations']
   if not isinstance(vals,(list,tuple)) or any(not isinstance(x,str) for x in vals):
    errors.append(_schema_error(base+'.situations','INVALID_STRING_LIST','list_of_strings',type(vals).__name__,
                                'situations must be an ordered list or tuple of strings.'))
  if name=='alternation':
   for child in ('intricacy','construction'):
    if child in obj and obj[child] is not None and not isinstance(obj[child],Mapping):
     errors.append(_schema_error(base+'.'+child,'INVALID_NESTED_CONTAINER','mapping',type(obj[child]).__name__,
                                 f'alternation.{child} must be a mapping or null.'))
   intricacy=obj.get('intricacy')
   if isinstance(intricacy,Mapping) and 'adjacent_subdivision_diff' in intricacy and intricacy['adjacent_subdivision_diff'] is not None and not isinstance(intricacy['adjacent_subdivision_diff'],bool):
    value=intricacy['adjacent_subdivision_diff']
    errors.append(_schema_error(base+'.intricacy.adjacent_subdivision_diff','INVALID_BOOLEAN_VALUE','boolean',type(value).__name__,
                                'adjacent_subdivision_diff must be a boolean or null.'))
   construction=obj.get('construction')
   if isinstance(construction,Mapping):
    for field in ('first_pattern','next_pattern'):
     if field in construction and construction[field] is not None and not isinstance(construction[field],str):
      value=construction[field]
      errors.append(_schema_error(base+'.construction.'+field,'INVALID_STRING_VALUE','string|null',type(value).__name__,
                                  f'{field} must be a string or null.'))
    if 'reviewed' in construction and construction['reviewed'] is not None and not isinstance(construction['reviewed'],bool):
     value=construction['reviewed']
     errors.append(_schema_error(base+'.construction.reviewed','INVALID_BOOLEAN_VALUE','boolean',type(value).__name__,
                                 'reviewed must be a boolean or null.'))
 return errors

def _f(x):
 try:
  y=float(x);return y if math.isfinite(y) else None
 except Exception:return None

def _r(a,b):
 a,b=_f(a),_f(b)
 return None if a is None or b in (None,0) else abs(a/b)

def _row(rule,status,evidence=None,severity='HARD',page=None,note=None):
 x={'rule_id':rule,'status':status,'severity':severity,'evidence':evidence or [],'source':{'authority':SOURCE['authority'],'printed_page':page or SOURCE['printed_pages'],'page_map_status':'CHAPTER_SPAN_CURRENT_PDF_NOT_SECTION_EXACT'}}
 if note:x['note']=note
 return x

def _status(rows):
 if any(r['status']=='FAIL' and r['severity']=='HARD' for r in rows):return 'FAIL'
 if any(r['status'] in ('UNTESTABLE','PENDING') and r['severity']=='HARD' for r in rows):return 'PENDING'
 return 'PASS'

def _series_name(c): return str(c.get('complex_series') or c.get('series') or '').upper().replace(' ','_')

def _authorization_containment_fields():
 # CH8 diagnostic results are not authorization until a source-bound upstream
 # evidence bridge is implemented. Caller assertions cannot override this.
 return {
  'authorization_status':'BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE',
  'authorization_blockers':['CH8_UPSTREAM_EVIDENCE_BRIDGE_NOT_IMPLEMENTED'],
  'evidence_bridge_status':'NOT_IMPLEMENTED',
  'authority_scope':'DIAGNOSTIC_ONLY_PENDING_EVIDENCE_BRIDGE',
  'gating_role':'ACTIVE_FINALIZATION_GATE_AUTHORIZATION_WITHHELD',
  'certification_authority':'NONE',
  'final_lock_authority':'NONE',
  'final_lock_grant_authority':False,
  'final_lock_veto_authority':False,
  'final_lock_permitted':False,
  'canonical_selection':'NONE',
  'structural_mutation_allowed':False,
 }


def _malformed_candidate_result(candidate, input_index:int, reason:str='INVALID_CANDIDATE_SHAPE',
                                validation_errors=None, record_context=None, status='FAILED_VALIDATION',
                                source_field=None, source_item_index=None)->dict:
 context=record_context or _record_context(candidate)
 details=list(validation_errors or [])
 detail=(details[0].get('detail') if details and isinstance(details[0],Mapping)
         else 'Candidate record failed the Chapter 8 input contract.')
 candidate_id=None; candidate_family=None
 if isinstance(candidate,Mapping):
  try: candidate_id=candidate.get('candidate_id')
  except Exception: pass
  try: candidate_family=candidate.get('pattern_family')
  except Exception: pass
 if candidate_id is not None and not isinstance(candidate_id,str): candidate_id=None
 if candidate_family is not None and not isinstance(candidate_family,str): candidate_family=None
 out={'engine':ENGINE,'status':status,'diagnostic_status':status,
      'candidate_id':candidate_id,
      'pattern_family':candidate_family,
      'input_index':input_index,'input_source_field':source_field,'source_item_index':source_item_index,
      'admission_status':'REJECTED','rejection_reason':{'code':reason,'detail':str(detail)},
      'validation_errors':details,'malformed_record':True,'malformed_reason':reason,
      'record_hash':context['record_hash'],'record_hash_algorithm':context['record_hash_algorithm'],
      'record_hash_basis':context['record_hash_basis'],'input_record_sha256':context['input_record_sha256'],
      'raw_record_snapshot':context['raw_record_snapshot'],'raw_record_preserved':context['raw_record_preserved'],
      'raw_record_snapshot_complete':context['raw_record_snapshot_complete'],
      'rules':[],'hard_blockers':[f'CH8_MALFORMED_CANDIDATE_{input_index}_{reason}'],
      'audit_hash':_hash({'record_hash':context['record_hash'],'reason':reason,'validation_errors':details})}
 out.update(_authorization_containment_fields())
 return out


_CH8_SOURCE_RULE_MODULE = None

def _source_rule_module():
 global _CH8_SOURCE_RULE_MODULE
 if _CH8_SOURCE_RULE_MODULE is not None:
  return _CH8_SOURCE_RULE_MODULE
 path=Path(__file__).resolve().parent / 'current_layer' / 'neowave_ch8_source_rules.py'
 if not path.is_file():
  raise FileNotFoundError(f'CH8_SOURCE_RULE_MODULE_MISSING:{path}')
 name='neowave_ch8_source_rules_' + hashlib.sha256(str(path).encode('utf-8')).hexdigest()[:12]
 spec=importlib.util.spec_from_file_location(name,path)
 if spec is None or spec.loader is None:
  raise ImportError('CH8_SOURCE_RULE_MODULE_LOAD_FAILED')
 module=importlib.util.module_from_spec(spec)
 sys.modules[name]=module
 spec.loader.exec_module(module)
 _CH8_SOURCE_RULE_MODULE=module
 return module


def _integrate_source_specific_rows(c, legacy_rows):
 """Replace caller-assertion diagnostics with source-measured Chapter 8 rows.

 The legacy evaluator is retained for unaffected Chapter 8 diagnostic families.
 Every row covered by the source-specific engine is removed before the measured
 row is inserted; the two sources cannot contradict one another or both PASS.
 """
 try:
  module=_source_rule_module()
  evaluated=module.evaluate(c)
  replacement_rows=[row for row in evaluated.get('rows',[]) if isinstance(row,Mapping)]
  # The caller-asserted legacy review row is also suppressed: the source engine
  # emits CH8-DIAGRAM-REVIEW with a typed, non-blocking procedural class.
  covered=set(module.RULE_IDS) | {'CH8-REVIEW-01'}
  retained=[row for row in legacy_rows if row.get('rule_id') not in covered]
  retained.extend(replacement_rows)
  return retained, evaluated
 except Exception as exc:
  # Never fall back to the old caller-assertion PASS path if source engine loading
  # or measurement fails. Preserve all covered obligations as UNTESTABLE rows.
  error={'code':'SOURCE_RULE_ENGINE_EXCEPTION','detail':f'{type(exc).__name__}: {exc}'}
  rows=[_row(rid,'UNTESTABLE',{'source_rule_engine_error':error},page='8-1..8-48')
        for rid in ('CH8-CW-STD-01','CH8-CW-NS-01','CH8-CW-RETRACE-01','CH8-NS-COND1','CH8-NS-COND2',
                    'CH8-TABLE-A-STRUCTURE','CH8-TABLE-B-X-CONSTRUCTION','CH8-TABLE-LARGE-X',
                    'CH8-SMALL-X','CH8-LARGE-X','CH8-X-TIME-PREFERENCE','CH8-MW-IMP-01',
                    'CH8-MW-COR-01','CH8-MW-COR-B-PROBABILITY','CH8-CMW-01','CH8-MACRO-IMP-01',
                    'CH8-MACRO-COR-01','CH8-MACRO-COR-SINGLE-MW-C-PREFERENCE','CH8-MACRO-TRIPLEXITY-CONTEXT','CH8-ALT-INTRICACY','CH8-ALT-CONSTRUCTION','CH8-ALT-ANY-DIMENSION','CH8-MOMENTUM-LOSS',
                    'CH8-TERMINATION-CONDITION','CH8-TERMINATION-NOT-EXTREME','CH8-START-POINT','CH8-5TH-FAILURE-START','CH8-EXT-SUB-INDEPENDENT','CH8-EXT-WAVE-ID','CH8-EXT-W1','CH8-EXT-W3','CH8-EXT-W5','CH8-HIGHER-DEGREE','CH8-DIAGRAM-REVIEW')]
  covered={r['rule_id'] for r in rows} | {'CH8-REVIEW-01'}
  return [r for r in legacy_rows if r.get('rule_id') not in covered]+rows, {'engine':'UNAVAILABLE','evidence':error}


def _evaluate_candidate_impl(c:Mapping[str,Any])->dict:
 _raw_observations=c.get('chapter8_observations') or c.get('complex_wave_observations') or {}
 o=dict(_raw_observations) if isinstance(_raw_observations,Mapping) else {}
 rows=[]
 family=str(c.get('pattern_family') or o.get('pattern_family') or '').upper()
 # 1. Standard/Non-Standard complex polywave gate.
 std=o.get('standard_type') or {}
 if std:
  pattern_class=str(std.get('pattern_class','')).upper()
  most_subdivided=str(std.get('most_subdivided_kind','')).upper()
  has_imp_poly=bool(std.get('contains_impulsive_polywave'))
  ok=pattern_class in ('IMPULSIVE','CORRECTIVE') and most_subdivided=='CORRECTIVE_POLYWAVE' and not has_imp_poly
  rows.append(_row('CH8-CW-STD-01','PASS' if ok else 'FAIL',std,page='8-1',note='An impulsive polywave converts the construction to Multiwave-or-higher scope.'))
 else: rows.append(_row('CH8-CW-STD-01','UNTESTABLE',page='8-1'))
 # 2. Non-standard requirement.
 ns=o.get('nonstandard_type') or {}
 if ns:
  count=int(ns.get('corrective_polywaves_compacted_to_3_count',0) or 0)
  separated=bool(ns.get('separated_by_mono_or_corrective_polywave'))
  ok=count>=2 and separated
  rows.append(_row('CH8-CW-NS-01','PASS' if ok else 'FAIL',ns,page='8-2'))
 else: rows.append(_row('CH8-CW-NS-01','UNTESTABLE',page='8-2'))
 # 3. Additional retracement specification trigger.
 ar=o.get('additional_retracement') or {}
 if ar:
  ratio=_f(ar.get('next_retrace_ratio'))
  trigger=(ratio is not None and (ratio<0.618 or ratio>1.618))
  another=bool(ar.get('another_corrective_immediately_after'))
  if trigger and another:
   rows.append(_row('CH8-CW-RETRACE-01','PASS','if_retracement_outside_band_then_nonstandard_specification_is_required',page='8-2'))
  elif not trigger: rows.append(_row('CH8-CW-RETRACE-01','PASS','No source trigger for Non-Standard specification is present.',page='8-2'))
  else: rows.append(_row('CH8-CW-RETRACE-01','PENDING',ar,page='8-2'))
 else: rows.append(_row('CH8-CW-RETRACE-01','UNTESTABLE',page='8-2'))
 # 4/5. Condition 1/2.
 cond1=o.get('condition1') or {}
 if cond1:
  retr=_f(cond1.get('first_correction_retrace_ratio')); complexity_ok=bool(cond1.get('x_wave_one_level_lower'))
  good=(retr is not None and retr<0.618 and cond1.get('two_compacted_corrections_separated') is True and complexity_ok)
  rows.append(_row('CH8-NS-COND1','PASS' if good else 'FAIL',cond1,page='8-2'))
 else: rows.append(_row('CH8-NS-COND1','UNTESTABLE',page='8-2'))
 cond2=o.get('condition2') or {}
 if cond2:
  r=_f(cond2.get('second_retrace_of_first'))
  three=bool(cond2.get('three_compacted_corrections'))
  same=bool(cond2.get('same_complexity'))
  xwave=(r is not None and r>=1.618 and three and same)
  last_full=bool(cond2.get('higher_complexity_present'))
  good=xwave
  rows.append(_row('CH8-NS-COND2','PASS' if good else 'FAIL',{'second_retrace_ratio':r,'three_compacted_corrections':three,'same_complexity':same,'last_correction_of_entire_formation':last_full},page='8-3'))
 else: rows.append(_row('CH8-NS-COND2','UNTESTABLE',page='8-3'))
 # 6/7. X-wave size and series identity.
 x=o.get('x_wave') or {}
 xr=_f(x.get('price_ratio_to_previous_correction'))
 series=_series_name(o)
 if xr is None:
  rows.append(_row('CH8-X-SIZE','UNTESTABLE',x,page='8-3'))
 else:
  small=xr<0.618; large=xr>1.0
  if small:
   ok=series in SMALL_X_SERIES and x.get('series_table_valid') is True
   rows.append(_row('CH8-SMALL-X','PASS' if ok else 'FAIL',{'ratio':xr,'series':series},page='8-3..8-11'))
  elif large:
   ok=series in LARGE_X_SERIES and x.get('series_table_valid') is True
   rows.append(_row('CH8-LARGE-X','PASS' if ok else 'FAIL',{'ratio':xr,'series':series},page='8-11'))
  else:
   rows.append(_row('CH8-X-SIZE','PASS',{'ratio':xr,'band':'not_small_not_large_requires_contextual_review'},severity='CONTEXTUAL',page='8-3'))
 # 8. Review routing into logic rules.
 rev=o.get('review') or {}
 if rev:
  ok=rev.get('logic_rules_checked') is True and rev.get('diagram_realism_reviewed') is True
  rows.append(_row('CH8-REVIEW-01','PASS' if ok else 'UNTESTABLE',rev,page='8-11'))
 else: rows.append(_row('CH8-REVIEW-01','UNTESTABLE',page='8-11'))
 # 9. Impulsive Multiwave.
 mw=o.get('multiwave_impulsive') or {}
 if mw:
  thrusts=mw.get('thrust_wave_polywave_count');cor=mw.get('corrective_polywave_count')
  one_thrust=thrusts==1
  corr_ok=isinstance(cor,int) and cor>=1
  ext=mw.get('extended_wave'); longest_before_after=bool(mw.get('longest_correction_adjacent_to_extended'))
  alt=bool(mw.get('alternation_maintained'))
  good=one_thrust and corr_ok and longest_before_after and alt
  rows.append(_row('CH8-MW-IMP-01','PASS' if good else 'FAIL',mw,page='8-16'))
 else: rows.append(_row('CH8-MW-IMP-01','UNTESTABLE',page='8-16'))
 # 10. Corrective Multiwave.
 mwc=o.get('multiwave_corrective') or {}
 if mwc:
  subdiv=mwc.get('subdivided_five_count'); one=subdiv==1; location=mwc.get('single_subdivided_wave_location')
  good=isinstance(subdiv,int) and subdiv in (1,2) and (not one or location in ('C_OF_FLAT','C_OF_ZIGZAG')) and mwc.get('b_wave_is_corrective') is True
  rows.append(_row('CH8-MW-COR-01','PASS' if good else 'FAIL',mwc,page='8-17'))
 else: rows.append(_row('CH8-MW-COR-01','UNTESTABLE',page='8-17'))
 # 11. Complex Multiwave.
 cmw=o.get('complex_multiwave') or {}
 if cmw:
  comps=cmw.get('component_type')=='MULTIWAVE_COLLECTION'; r=_f(cmw.get('next_correction_retrace_ratio')); trig=(r is not None and (r<0.618 or r>1.618))
  good=comps and trig and cmw.get('source_rules_reapplied') is True
  rows.append(_row('CH8-CMW-01','PASS' if good else 'FAIL',cmw,page='8-18'))
 else: rows.append(_row('CH8-CMW-01','UNTESTABLE',page='8-18'))
 # 12/13. Macrowave impulse/corrective.
 mi=o.get('macrowave_impulsive') or {}
 if mi:
  mwc=int(mi.get('multiwave_components',0) or 0); pwc=int(mi.get('polywave_components',0) or 0)
  good=mwc>=1 and pwc>=1
  if mi.get('triplexity') is True:
   good=good and mi.get('triplexity_context') in ('WAVE5_EXTENSION_SUBDIVIDED','C_WAVE_MOST_COMPLEX_FLAT_ZIGZAG')
  rows.append(_row('CH8-MACRO-IMP-01','PASS' if good else 'FAIL',mi,page='8-18'))
 else: rows.append(_row('CH8-MACRO-IMP-01','UNTESTABLE',page='8-18'))
 mc=o.get('macrowave_corrective') or {}
 if mc:
  good=int(mc.get('multiwave_components',0) or 0)>=1 and int(mc.get('polywave_components',0) or 0)>=1
  if mc.get('only_one_multiwave') is True: good=good and mc.get('multiwave_location') in ('C_OF_ZIGZAG','C_OF_FLAT')
  rows.append(_row('CH8-MACRO-COR-01','PASS' if good else 'FAIL',mc,page='8-18'))
 else: rows.append(_row('CH8-MACRO-COR-01','UNTESTABLE',page='8-18'))
 # 14/15 Alternation.
 alt=o.get('alternation') or {}
 if alt:
  intr=alt.get('intricacy'); cons=alt.get('construction')
  intr_ok=intr is None or intr.get('adjacent_subdivision_diff') is True
  if isinstance(cons,Mapping):
   if cons.get('first_pattern')=='ZIGZAG' and cons.get('next_pattern')=='ZIGZAG': intr_ok=False
   if cons.get('first_pattern')=='IMPULSE' and cons.get('next_pattern') not in ('CORRECTION','TERMINAL') : intr_ok=False
  rows.append(_row('CH8-ALT-INTRICACY','PASS' if intr_ok else 'FAIL',alt,page='8-19'))
  rows.append(_row('CH8-ALT-CONSTRUCTION','PASS' if bool(cons and cons.get('reviewed')) else 'UNTESTABLE',cons or {},page='8-20'))
 else:
  rows.append(_row('CH8-ALT-INTRICACY','UNTESTABLE',page='8-19'));rows.append(_row('CH8-ALT-CONSTRUCTION','UNTESTABLE',page='8-20'))
 # 16. extension vs subdivision independent.
 es=o.get('extension_subdivision') or {}
 if es:
  ext=es.get('extended_wave'); sub=es.get('subdivided_wave'); independent=es.get('evaluated_independently') is True
  impossible=ext is None or sub is None or ext in ('1','3','5')
  rows.append(_row('CH8-EXT-SUB-INDEPENDENT','PASS' if independent and impossible else 'FAIL',es,page='8-21'))
 else: rows.append(_row('CH8-EXT-SUB-INDEPENDENT','UNTESTABLE',page='8-21'))
 # 17-19 extended wave importance.
 ext=o.get('extended_wave_analysis') or {}
 if ext:
  wave=str(ext.get('extended_wave'))
  if wave=='1':
   good=ext.get('wave2_more_complex_than_wave4') is True
   rows.append(_row('CH8-EXT-W1','PASS' if good else 'FAIL',ext,page='8-24'))
  elif wave=='3':
   r=_f(ext.get('wave4_retrace_of_wave3_pct'))
   good=r is not None and r<=38.2
   rows.append(_row('CH8-EXT-W3','PASS' if good else 'FAIL',ext,page='8-24..8-26'))
  elif wave=='5':
   good=ext.get('wave4_more_complex_than_wave2') is True and ext.get('wave4_more_time_than_wave2') is True
   rows.append(_row('CH8-EXT-W5','PASS' if good else 'FAIL',ext,page='8-24..8-26'))
  else: rows.append(_row('CH8-EXT-WAVE-ID','FAIL',ext,page='8-24'))
 else: rows.append(_row('CH8-EXT-WAVE-ID','UNTESTABLE',page='8-24'))
 # 20. loss of momentum endings.
 lm=o.get('loss_of_momentum') or {}
 if lm:
  kinds=set(lm.get('situations',[])); allowed={'IMPULSE_5_FAILURE','FLAT_C_FAILURE','COMPLEX_CONTRACTING_NONLIMITING_TRIANGLE','TERMINAL_CONCLUSION'}
  rows.append(_row('CH8-MOMENTUM-LOSS','PASS' if kinds and kinds.issubset(allowed) else 'FAIL',lm,page='8-28..8-29'))
 else: rows.append(_row('CH8-MOMENTUM-LOSS','UNTESTABLE',page='8-28..8-29'))
 # 21. start point validation.
 sp=o.get('start_count') or {}
 if sp:
  termination=sp.get('start_point_is_known_termination') is True
  highlow=sp.get('started_from_major_high_or_low') is True
  correct=(termination and (not highlow or sp.get('high_low_is_actual_pattern_termination') is True))
  rows.append(_row('CH8-START-POINT','PASS' if correct else 'FAIL',sp,page='8-27'))
 else: rows.append(_row('CH8-START-POINT','UNTESTABLE',page='8-27'))
 # 22. fifth wave failure start correction.
 ff=o.get('fifth_wave_failure_start') or {}
 if ff:
  rows.append(_row('CH8-5TH-FAILURE-START','PASS' if ff.get('upside_count_starts_above_failure_level') is True else 'FAIL',ff,page='8-27'))
 else: rows.append(_row('CH8-5TH-FAILURE-START','UNTESTABLE',page='8-27'))
 # 23. termination extremum and loss-of-momentum caveat.
 term=o.get('termination_point') or {}
 if term:
  not_extreme=term.get('not_highest_or_lowest_possible') is True
  rows.append(_row('CH8-TERMINATION-NOT-EXTREME','PASS' if not_extreme else 'FAIL',term,page='8-28..8-30'))
 else: rows.append(_row('CH8-TERMINATION-NOT-EXTREME','UNTESTABLE',page='8-28..8-30'))
 # 24. higher-degree relationship.
 hd=o.get('higher_degree_relationship') or {}
 if hd:
  rows.append(_row('CH8-HIGHER-DEGREE','PASS' if hd.get('relationship_reviewed') is True else 'UNTESTABLE',hd,page='8-23'))
 else: rows.append(_row('CH8-HIGHER-DEGREE','UNTESTABLE',page='8-23'))
 # 25. diagram review mandatory for non-standard solutions.
 dr=o.get('diagram_review') or {}
 if dr: rows.append(_row('CH8-DIAGRAM-REVIEW','PASS' if dr.get('source_figure_reviewed') is True and dr.get('figure_matches_structure') is True else 'FAIL',dr,severity='CONTEXTUAL',page='8-11'))
 else: rows.append(_row('CH8-DIAGRAM-REVIEW','UNTESTABLE',page='8-11'))
 rows, source_evaluation = _integrate_source_specific_rows(c, rows)
 status=_status(rows)
 result={'engine':ENGINE,'status':status,'diagnostic_status':status,'final_lock_permitted':False,'structural_mutation_allowed':False,
         'candidate_id':c.get('candidate_id'),'pattern_family':family,'rules':rows,'topic_count':len(TOPICS),
         'source':SOURCE,'small_x_series':list(SMALL_X_SERIES),'large_x_series':list(LARGE_X_SERIES),
         'source_specific_structure_evaluation':source_evaluation,
         'coverage':{'registered_topics':len(TOPICS),'evaluated_rule_records':len(rows),
                     'source_pages':SOURCE['source_specific_reviewed_pages'],
                     'source_rule_engine':source_evaluation.get('engine','UNAVAILABLE')},
         'audit_hash':_safe_hash({'candidate':c,'rules':rows,'source':SOURCE,'source_evaluation':source_evaluation})}
 result.update(_authorization_containment_fields())
 return result

def evaluate_candidate(c:Mapping[str,Any], *, input_index:int=0, input_source_field=None,
                       source_item_index=None, _record_context_data=None)->dict:
 context=_record_context_data or _record_context(c)
 try:
  errors=_validate_candidate_shape(c)
 except Exception as exc:
  errors=[{'path':'$','code':'CANDIDATE_SCHEMA_VALIDATOR_EXCEPTION','expected_type':'validatable_mapping',
           'actual_type':type(exc).__name__,'detail':f'{type(exc).__name__}: {exc}'}]
 if errors:
  code=errors[0].get('code','INVALID_CANDIDATE_SHAPE')
  status='UNTESTABLE' if not isinstance(c,Mapping) else 'FAILED_VALIDATION'
  return _malformed_candidate_result(c,input_index,code,errors,context,status,
                                     input_source_field,source_item_index)
 try:
  result=_evaluate_candidate_impl(c)
 except Exception as exc:
  err={'path':'$','code':'CANDIDATE_EVALUATION_EXCEPTION','expected_type':'evaluable_candidate',
       'actual_type':type(exc).__name__,'detail':f'{type(exc).__name__}: {exc}'}
  return _malformed_candidate_result(c,input_index,'CANDIDATE_EVALUATION_EXCEPTION',[err],context,
                                     'FAILED_VALIDATION',input_source_field,source_item_index)
 result.update({
  'input_index':input_index,'input_source_field':input_source_field,'source_item_index':source_item_index,
  'admission_status':'ACCEPTED','rejection_reason':None,'validation_errors':[],
  'malformed_record':False,'malformed_reason':None,
  'record_hash':context['record_hash'],'record_hash_algorithm':context['record_hash_algorithm'],
  'record_hash_basis':context['record_hash_basis'],'input_record_sha256':context['input_record_sha256'],
  'raw_record_snapshot':context['raw_record_snapshot'],'raw_record_preserved':context['raw_record_preserved'],
  'raw_record_snapshot_complete':context['raw_record_snapshot_complete'],
 })
 return result

def evaluate_candidates(candidates, *, source_fields=None, source_item_indices=None,
                        collection_sources=None):
 # Root collection contract: mapping is one candidate; list/tuple is an ordered
 # collection; every other value (including None) is retained as one malformed row.
 if isinstance(candidates,Mapping): inputs=[candidates]
 elif isinstance(candidates,(list,tuple)): inputs=list(candidates)
 else: inputs=[candidates]
 source_fields=list(source_fields or [])
 source_item_indices=list(source_item_indices or [])
 rows=[]
 for index,candidate in enumerate(inputs):
  context=_record_context(candidate)  # capture before validation/evaluation
  source_field=source_fields[index] if index < len(source_fields) else None
  source_item_index=source_item_indices[index] if index < len(source_item_indices) else index
  row=evaluate_candidate(candidate,input_index=index,input_source_field=source_field,
                         source_item_index=source_item_index,_record_context_data=context)
  rows.append(row)
 if not rows:
  diagnostic_status='NO_STRUCTURED_CANDIDATES'
 else:
  statuses=[r.get('diagnostic_status',r.get('status')) for r in rows]
  if 'FAILED_VALIDATION' in statuses: diagnostic_status='FAILED_VALIDATION'
  elif 'FAIL' in statuses: diagnostic_status='FAIL'
  elif any(x in ('PENDING','UNTESTABLE') for x in statuses): diagnostic_status='PENDING'
  elif all(x=='PASS' for x in statuses): diagnostic_status='PASS'
  else: diagnostic_status='PENDING'
 accepted_count=sum(r.get('admission_status')=='ACCEPTED' for r in rows)
 rejected_count=sum(r.get('admission_status')=='REJECTED' for r in rows)
 accounted_indices=[r.get('input_index') for r in rows if r.get('admission_status') in ('ACCEPTED','REJECTED')]
 accounting_ok=(len(rows)==len(inputs)==accepted_count+rejected_count
                and accounted_indices==list(range(len(inputs))))
 unaccounted_indices=[i for i in range(len(inputs)) if i not in set(accounted_indices)]
 blockers=[str(r.get('candidate_id') or f"INPUT_INDEX_{r.get('input_index',i)}")
           for i,r in enumerate(rows) if r.get('diagnostic_status',r.get('status'))!='PASS']
 rejected=[{'input_index':r.get('input_index'),'input_source_field':r.get('input_source_field'),
            'source_item_index':r.get('source_item_index'),'candidate_id':r.get('candidate_id'),
            'rejection_reason':r.get('rejection_reason'),'validation_errors':r.get('validation_errors',[]),
            'record_hash':r.get('record_hash'),'record_hash_algorithm':r.get('record_hash_algorithm'),
            'record_hash_basis':r.get('record_hash_basis'),
            'raw_record_preserved':r.get('raw_record_preserved')}
           for r in rows if r.get('admission_status')=='REJECTED']
 malformed=[{'input_index':r.get('input_index'),'input_source_field':r.get('input_source_field'),
             'source_item_index':r.get('source_item_index'),'reason':r.get('malformed_reason'),
             'rejection_reason':r.get('rejection_reason'),'validation_errors':r.get('validation_errors',[]),
             'record_hash':r.get('record_hash'),'input_record_sha256':r.get('input_record_sha256'),
             'record_hash_basis':r.get('record_hash_basis'),
             'raw_record_preserved':r.get('raw_record_preserved'),
             'raw_record_snapshot_complete':r.get('raw_record_snapshot_complete')}
            for r in rows if r.get('malformed_record')]
 status_counts={}
 for row in rows:
  status=str(row.get('diagnostic_status',row.get('status','UNKNOWN')))
  status_counts[status]=status_counts.get(status,0)+1
 input_indices=[r.get('input_index') for r in rows]
 preservation_complete=(len(rows)==len(inputs) and input_indices==list(range(len(inputs)))
                        and all(r.get('raw_record_preserved') is True and r.get('raw_record_snapshot_complete') is True for r in rows))
 result={'engine':ENGINE,'status':diagnostic_status,'diagnostic_status':diagnostic_status,
         'candidate_count':len(inputs),'input_record_count':len(inputs),'preserved_record_count':len(rows),
         'accepted_candidate_count':accepted_count,
         'evaluated_candidate_count':accepted_count,
         'rejected_candidate_count':len(rejected),'failed_candidate_count':sum(r.get('status')=='FAILED_VALIDATION' for r in rows),
         'candidates':rows,'hard_blockers':blockers,'malformed_record_count':len(malformed),
         'malformed_records':malformed,'rejected_records':rejected,
         'candidate_status_counts':status_counts,'candidate_input_indices':input_indices,
         'input_order_preserved':input_indices==list(range(len(inputs))),
         'candidate_accounting_invariant':accounting_ok,
         'candidate_accounting_status':'PASS' if accounting_ok else 'FAIL',
         'unaccounted_input_indices':unaccounted_indices,
         'all_input_records_preserved':preservation_complete,
         'candidate_collection_sources':list(collection_sources or []),
         'structural_mutation_allowed':False,'source':SOURCE,
         'audit_hash':_hash({'candidate_record_hashes':[r.get('record_hash') for r in rows],
                             'candidate_audit_hashes':[r.get('audit_hash') for r in rows],
                             'collection_sources':list(collection_sources or []),'source':SOURCE})}
 result.update(_authorization_containment_fields())
 return result
