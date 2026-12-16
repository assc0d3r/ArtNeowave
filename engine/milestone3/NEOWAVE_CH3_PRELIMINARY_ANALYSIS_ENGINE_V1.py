#!/usr/bin/env python3
"""$NEOWAVE Chapter 3 — Preliminary Analysis / source-hardened gate.

Implements source-derived controls for Chart Preparation, Monowaves, Directional /
Non-Directional Action, Chronology, Observation, R1-R7 Retracement Rule
Identification, Rule-Identifier transformation, Pre-Constructive Logic and
Position Indicators / Pattern Isolation. It never creates the canonical count.
"""
from __future__ import annotations
import hashlib, json, math
from pathlib import Path
from typing import Any, Mapping
ENGINE_VERSION='CH3-PA-2.2-EXHAUSTIVE-PAGE-INVENTORY-R1-CONFLICT-HOLD'
SOURCE_AUTHORITY={
 'authority':'MASTER_BIBLE_CH3_PRELIMINARY_ANALYSIS',
 'pdf_sha256':'2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585',
 'raw_pdf_pages':513,'chapter_pdf_pages':[62,169],'chapter_relative_page_labels':'3-1..3-108',
 'page_mapping':'chapter-relative scan index = physical PDF page - 61; physical PDF pp.62-63 are contents/introduction pages; printed footer counters are separately recorded.',
}
SOURCE_COVERAGE={
 'CHAPTER_INTRODUCTION_AND_SYNOPSIS':[1,2,108],
 'CHART_PREPARATION_AND_DATA_MANAGEMENT':[3],
 'IDENTIFICATION_OF_MONOWAVES':[4,5],
 'RULE_OF_PROPORTION':[5,6,7,8,9,10],
 'DIRECTIONAL_ACTION':[6,7,8,9,10],
 'NON_DIRECTIONAL_ACTION':[11,12,13,14],
 'RULE_OF_NEUTRALITY':[15,16,17,18,19,20,21],
 'RULE_OF_NEUTRALITY_ASPECT_1_EXCEPTIONS':[18,19,21],
 'RULE_OF_NEUTRALITY_ASPECT_2_DRIFT_AND_SPLIT':[19,20,21],
 'CHRONOLOGY_AND_STRUCTURE_LABELS':[22,23,24],
 'RULES_OF_OBSERVATION':[25,26,27,28,29,30,31,32],
 'M0_M2_MONOWAVE_GROUPS':[28,29,30,31,32],
 'RETRACEMENT_RULES_OVERVIEW':[33,34],
 'RULE_IDENTIFIER_MEASUREMENT':[33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49],
 'R1':[35,36], 'R2':[37,38], 'R3':[39,40], 'R4':[41,42,43], 'R5':[44,45], 'R6':[46,47], 'R7':[48,49],
 'R4_CATEGORIES':[42,43],
 'PRE_CONSTRUCTIVE_RULES_OF_LOGIC':[50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71,72,73,74,75,76,77,78,79,80,81,82,83,84,85,86,87,88,89,90,91,92,93,94],
 'R1_R5_PRECONSTRUCTIVE_PARAGRAPH_INVENTORY':[55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71,72,73,74,75,76,77,78,79,80,81,82,83,84],
 'R6_R7_PRECONSTRUCTIVE_SECTIONS':[85,86,87,88,89,90,91,92,93,94],
 'POSITION_INDICATORS_AND_SEQUENCES':[95,96,97,98,99,100,101],
 'PATTERN_ISOLATION':[102,103,104,105,106,107],
 'SPECIAL_COMPACTION_AND_COMPLEXITY_REVIEW':[105,106,107],
}
RANGES=[(1,0,0.382,'R1'),(2,0.382,0.618,'R2'),(3,0.618,0.618,'R3'),(4,0.618,1.0,'R4'),(5,1.0,1.618,'R5'),(6,1.618,2.618,'R6'),(7,2.618,float('inf'),'R7')]
RULE_BOUNDARY_CONTRACT={
 'R1': {'lower':0.0,'upper':0.382,'upper_inclusive':False},
 'R2': {'lower':0.382,'upper':0.618,'lower_inclusive':True,'upper_inclusive':False},
 'R3': {'point':0.618,'exact_text_boundary':True},
 'R4': {'lower':0.618,'upper':1.0,'lower_inclusive':False,'upper_inclusive':False},
 'R5': {'lower':1.0,'upper':1.618,'lower_inclusive':True,'upper_inclusive':False},
 'R6': {'lower':1.618,'upper':2.618,'lower_inclusive':True,'upper_inclusive':True},
 'R7': {'lower':2.618,'lower_inclusive':False,'upper':'infinity'},
}
PI_RULES={
 'F3':'first three(3); starts or occurs after x:c3 or between two 5s',
 'C3':'center three(3); cannot begin/end a sequence; contextual correction connector',
 'X:C3':'center three in x-wave position; cannot begin/end; Standard correction connector',
 'sL3':'second-to-last three; conditional with following L3',
 'L3':'last three; termination of larger corrective pattern',
 '5':'impulsive five; cannot terminate Elliott Pattern in the source use cases',
 's5':'special five; usually in complex formations / 5th-wave-failure or 5th-extension contexts',
 'L5':'last five; requires terminal trendline / time confirmation and precedes larger-pattern integration',
}

def _f(x):
    try:
        y=float(x); return y if math.isfinite(y) else None
    except Exception:return None

def _status(rows):
    hard=[r for r in rows if r['severity']=='HARD' and r['status']=='FAIL']
    pending=[r for r in rows if r['status'] in ('PENDING','UNTESTABLE')]
    return ('FAIL' if hard else 'PENDING' if pending else 'PASS'),hard,pending

def _row(i, status, rule, severity='HARD', **e):
    return {'id':i,'status':status,'rule':rule,'severity':severity,'evidence':e}

def classify_rule(m2_over_m1):
    """Classify source-defined Chapter 3 R1-R7 bands.

    The source makes 61.8% its own Rule 3 point boundary and explicitly places
    261.8% inside Rule 6, with Rule 7 strictly greater than 261.8%. The latter
    inclusive edge was previously coded as exclusive and is now regression-tested.
    This identifier classifier deliberately does not apply the later paragraph
    tolerance to the threshold bands; paragraph predicate tolerance is a separate
    source rule and must not blur the named Rule Identifier boundary.
    """
    r=_f(m2_over_m1)
    if r is None or r < 0:
        return None,None
    if abs(r-0.618) <= 1e-9:
        return 3,'R3'
    if r < 0.382:
        return 1,'R1'
    if r < 0.618:
        return 2,'R2'
    if r < 1.0:
        return 4,'R4'
    if r < 1.618:
        return 5,'R5'
    if r <= 2.618:
        return 6,'R6'
    return 7,'R7'


def classify_rule_context(m2_over_m1, m0_over_m1, m3_over_m2=None):
    """Return a transparent Rule/Condition/Category measurement record.

    This produces Chapter 3 *measurement context* only. It cannot certify the
    parent pattern or choose a canonical structure label without the paragraph
    predicates and parent/child checks required downstream.
    """
    rule, name = classify_rule(m2_over_m1)
    condition = condition_for(rule, m0_over_m1) if rule is not None else None
    r0 = _f(m0_over_m1)
    r1_condition_conflict = bool(rule == 1 and r0 is not None and abs(r0-1.618) <= 1e-9)
    category_id = None
    category_status = 'NOT_APPLICABLE'
    if rule == 4:
        ratio = _f(m3_over_m2)
        if ratio is None:
            category_status = 'UNTESTABLE_MISSING_M3_OVER_M2'
        elif ratio < 1.0:
            category_status = 'UNTESTABLE_BELOW_CATEGORY_I_MINIMUM'
        elif ratio < 1.618:
            category_id, category_status = 'i', 'MEASURED_SOURCE_CATEGORY'
        elif ratio <= 2.618:
            category_id, category_status = 'ii', 'MEASURED_SOURCE_CATEGORY'
        else:
            category_id, category_status = 'iii', 'MEASURED_SOURCE_CATEGORY'
    return {
        'rule_identifier': name,
        'rule_number': rule,
        'condition_identifier': condition,
        'condition_candidates': ['c','d'] if r1_condition_conflict else ([condition] if condition else []),
        'rule4_category_identifier': category_id,
        'rule4_category_status': category_status,
        'ratios': {'m2_over_m1': _f(m2_over_m1), 'm0_over_m1': _f(m0_over_m1), 'm3_over_m2': _f(m3_over_m2)},
        'boundary_contract': RULE_BOUNDARY_CONTRACT.get(name) if name else None,
        'measurement_status': 'SOURCE_BOUNDARY_CONFLICT_UNTESTABLE' if r1_condition_conflict else ('IDENTIFIED_MEASUREMENT_ONLY' if rule is not None and condition is not None and (rule != 4 or category_status == 'MEASURED_SOURCE_CATEGORY') else 'PARTIAL_OR_UNTESTABLE_MEASUREMENT_CONTEXT'),
        'source_boundary_conflict': {'status':'OPEN_CONFLICT' if r1_condition_conflict else 'NONE', 'rule':'R1', 'condition_candidates':['c','d'], 'ratio':'m0/m1', 'value':1.618, 'detail':'Condition c range and Condition d “more than 161.8% (inclusive)” wording conflict; both preconstructive branches remain parallel noncanonical hypotheses.'} if r1_condition_conflict else None,
        'source_pages': {'rule_identification':'3-33..3-34', 'rule_conditions': {'R1':'3-35..3-36','R2':'3-37..3-38','R3':'3-39..3-40','R4':'3-41..3-43','R5':'3-44..3-45','R6':'3-46..3-47','R7':'3-48..3-49'}, 'rule4_categories':'3-42..3-43'},
        'authority': 'CHAPTER3_MEASUREMENT_CONTEXT_NONCERTIFYING',
        'certifying': False,
        'structural_mutation_allowed': False,
    }

def condition_for(rule, m0_over_m1):
    r=_f(m0_over_m1)
    if r is None:return None
    if rule in (1,):
        if abs(r-1.618) <= 1e-9:
            return None  # Source text conflicts on exact 161.8% inclusion for R1 Condition d.
        return 'a' if r<0.618 else 'b' if r<1.0 else 'c' if r<1.618 else 'd'
    if rule==2:
        return 'a' if r<0.382 else 'b' if r<0.618 else 'c' if r<1.0 else 'd' if r<=1.618 else 'e'
    if rule==3:
        return 'a' if r<0.382 else 'b' if r<0.618 else 'c' if r<1.0 else 'd' if r<=1.618 else 'e' if r<=2.618 else 'f'
    if rule==4:
        return 'a' if r<0.382 else 'b' if r<1.0 else 'c' if r<1.618 else 'd' if r<=2.618 else 'e'
    if rule in (5,):
        return 'a' if r<1.0 else 'b' if r<1.618 else 'c' if r<=2.618 else 'd'
    if rule==6:
        return 'a' if r<1.0 else 'b' if r<1.618 else 'c' if r<=2.618 else 'd'
    if rule==7:
        return 'a' if r<1.0 else 'b' if r<1.618 else 'c' if r<=2.618 else 'd'
    return None

def source_parity_inventory_audit():
    """Return an honest inventory summary for 108 chapter-relative scan indices."""
    registry_path = Path(__file__).resolve().parents[2] / 'neowave-corpus' / 'ch03_source_parity_registry.json'
    try:
        registry = json.loads(registry_path.read_text(encoding='utf-8'))
        counts = registry.get('counts') or {}
        return {'status':registry.get('status'), 'schema':registry.get('schema'),
                'source_sha256':(registry.get('source') or {}).get('sha256'),
                'inventory_sha256':registry.get('content_sha256'),
                'chapter_relative_scan_page_count':counts.get('chapter_pages'),
                'chapter_page_count':counts.get('chapter_pages'),
                'obligation_record_count':counts.get('obligation_records'),
                'preconstructive_metadata_id_count':counts.get('r1_r5_preconstructive_metadata_ids'),
                'executable_preconstructive_paragraph_predicate_count':counts.get('executable_preconstructive_paragraph_predicates'),
                'r6_r7_individual_predicates_indexed':counts.get('r6_r7_preconstructive_individual_predicates_indexed'),
                'active_source_predicate_count':counts.get('active_r6_r7_predicates'),
                'held_source_predicate_count':counts.get('held_r6_r7_predicates'),
                'implementation_parity_complete':False,
                'open_items':[x.get('id') for x in (registry.get('known_conflicts_and_open_items') or [])],
                'authority':'SOURCE_INVENTORY_AUDIT_ONLY'}
    except Exception as exc:
        return {'status':'SOURCE_PARITY_REGISTRY_UNAVAILABLE','implementation_parity_complete':False,
                'error':f'{type(exc).__name__}: {exc}', 'authority':'NONE'}

def evaluate_ch3(*, data: Mapping[str,Any], structural_state: Mapping[str,Any]|None=None, policy: Mapping[str,Any]|None=None)->dict:
    data=dict(data or {}); s=dict(structural_state or {}); policy=dict(policy or {}); rows=[]; routing={}
    # Chart preparation / monowaves
    frames=data.get('timeframes') or policy.get('timeframes') or []
    rows.append(_row('CH3-CHART-01','PASS' if frames else 'UNTESTABLE','Chart preparation must begin from actual market data and declared timeframes.',timeframes=frames))
    monos=data.get('monowaves') or s.get('monowaves') or []
    if not monos:
        rows.append(_row('CH3-MONO-BASE','UNTESTABLE','Monowave endpoints must be explicitly established before Rule-of-Observation / Retracement processing.'))
    else:
        for i,m in enumerate(monos):
            ok=all(k in m for k in ('start','end')) and m.get('start')!=m.get('end')
            rows.append(_row(f'CH3-MONO-{i+1:03d}','PASS' if ok else 'FAIL','Each monowave has explicit start/end termination evidence.',monowave_index=i,start=m.get('start'),end=m.get('end')))
    # Directional / non-directional action and neutrality evidence
    act=data.get('action_classification') or s.get('action_classification') or {}
    if act.get('kind') in ('DIRECTIONAL','NON_DIRECTIONAL','HORIZONTAL'):
        rows.append(_row('CH3-ACTION-01','PASS','Current action is explicitly classified using source Directional / Non-Directional framework.',kind=act.get('kind')))
    else: rows.append(_row('CH3-ACTION-01','UNTESTABLE','Directional / Non-Directional Action classification requires explicit market-action evidence.'))
    neutral=data.get('neutrality') or s.get('neutrality') or {}
    measured_receipt=neutral.get('measured_evidence_receipt') if isinstance(neutral, Mapping) else None
    ch2_bundle=neutral.get('ch2_bundle') if isinstance(neutral, Mapping) else None
    sde_evidence=neutral.get('sde_evidence') if isinstance(neutral, Mapping) else None
    chart_calibration=neutral.get('chart_calibration') if isinstance(neutral, Mapping) else None
    neutrality_replay={"status":"UNKNOWN","reason":"CH2_SDE_CHART_REPLAY_INPUT_NOT_SUPPLIED"}
    if isinstance(measured_receipt, Mapping) and isinstance(ch2_bundle, Mapping) and isinstance(sde_evidence, Mapping) and isinstance(chart_calibration, Mapping):
        try:
            contract_path=Path(__file__).resolve().parent/'current_layer'/'neowave_ch3_neutrality_evidence_contract.py'
            import importlib.util, sys
            spec=importlib.util.spec_from_file_location('neowave_ch3_neutrality_evidence_contract',contract_path)
            if spec is None or spec.loader is None: raise RuntimeError('CH3_NEUTRALITY_CONTRACT_UNAVAILABLE')
            contract=importlib.util.module_from_spec(spec); sys.modules[spec.name]=contract; spec.loader.exec_module(contract)
            neutrality_replay=contract.verify_measured_neutrality_geometry_receipt(
                measured_receipt,ch2_bundle,sde_evidence,chart_calibration=chart_calibration)
        except Exception as exc:
            neutrality_replay={"status":"BLOCKED","errors":[f"{type(exc).__name__}:{exc}"]}
    if neutrality_replay.get('status')=='PASS_MEASURED_CONTENT_BOUND_ONLY':
        rows.append(_row('CH3-NEUTRALITY-01','PASS','Rule of Neutrality was replay-measured against the exact CH2/SDE point path and explicit chart calibration.',
                         result=measured_receipt.get('status'),measurement_sha256=measured_receipt.get('measurement_sha256'),
                         evidence_status=neutrality_replay.get('status'),severity='HARD'))
    elif neutrality_replay.get('status')=='BLOCKED':
        rows.append(_row('CH3-NEUTRALITY-01','BLOCKED','Measured Rule-of-Neutrality evidence failed source-bound replay; caller assertions and ATR are not substitutes.',
                         blockers=neutrality_replay.get('errors'),severity='HARD'))
    else:
        rows.append(_row('CH3-NEUTRALITY-01','UNTESTABLE','Measured Rule-of-Neutrality evidence requires independently replayed CH2/SDE points and source-specific chart calibration. tested=true and ATR significance are ignored.',
                         reason=neutrality_replay.get('reason'),severity='HARD'))
    # Chronology / observation
    chrono=data.get('chronology') or s.get('chronology') or {}
    rows.append(_row('CH3-CHRON-01','PASS' if chrono.get('ordered') is True else 'UNTESTABLE','Chronology numbers / monowave order must be retained for later observation and structure reconstruction.'))
    obs=data.get('observation') or s.get('observation') or {}
    rows.append(_row('CH3-OBS-01','PASS' if obs.get('classified_all') is True else 'UNTESTABLE','Every analyzed monowave must be classified by its observed market action before rule transformation.'))
    # R1-R7
    retr=data.get('retracement') or s.get('retracement') or {}
    m2m1=_f(retr.get('m2_over_m1')); m0m1=_f(retr.get('m0_over_m1'))
    # The bundled Chapter 3 doctrine specifies Rule-4 category on M3/M2.
    # Legacy inputs may still provide M2/M3; invert only that explicitly named field.
    m3m2=_f(retr.get('m3_over_m2'))
    if m3m2 is None:
        legacy_m2m3=_f(retr.get('m2_over_m3'))
        m3m2=(1.0 / legacy_m2m3) if legacy_m2m3 and legacy_m2m3 > 0 else None
    rule,rule_name=classify_rule(m2m1)
    if rule is None:
        rows.append(_row('CH3-RID-BASE','UNTESTABLE','R1-R7 Rule Identifier cannot be fabricated without the m2:m1 retracement measurement.'))
    else:
        rows.append(_row('CH3-RID-SELECT','PASS','R1-R7 selected from exact m2:m1 retracement band.',m2_over_m1=m2m1,active_rule=rule_name))
        cond=condition_for(rule,m0m1)
        rows.append(_row(f'CH3-{rule_name}-COND','PASS' if cond else 'UNTESTABLE',f'Condition Identifier for {rule_name} derives from m0:m1 environment.',condition=cond,m0_over_m1=m0m1))
        if rule==4:
            if m3m2 is None: rows.append(_row('CH3-R4-CAT','UNTESTABLE','Rule 4 category requires the source-specified M3/M2 ratio; no ratio was supplied.'))
            else:
                cat='i' if 1.0<=m3m2<1.618 else 'ii' if 1.618<=m3m2<=2.618 else 'iii' if m3m2>2.618 else 'UNTESTABLE'
                rows.append(_row('CH3-R4-CAT','PASS' if cat!='UNTESTABLE' else 'UNTESTABLE','Rule 4 Category Identifier selected from source-specified M3/M2 ratio; a value below 100% has no source-defined category and is not silently treated as a structural failure.',category=cat,m3_over_m2=m3m2,legacy_inverse_used=bool(_f(retr.get('m3_over_m2')) is None and _f(retr.get('m2_over_m3')) is not None)))
    # Transformation of Rule Identifiers
    transform=data.get('rule_identifier_transformation') or s.get('rule_identifier_transformation') or {}
    if transform.get('applied') is True and transform.get('active_rules_replaced_by_structure') is True:
        rows.append(_row('CH3-TRANSFORM-01','PASS','Rule/Condition/Category identifiers are transformed into Structure Labels rather than retained as final labels.'))
    else: rows.append(_row('CH3-TRANSFORM-01','UNTESTABLE','Transformation from retracement identifiers to Structure Labels requires explicit transformed-label evidence.'))
    # Pre-constructive logic branch evidence
    pre=data.get('pre_constructive') or s.get('pre_constructive') or {}
    rules_applied=pre.get('rules_applied')
    if isinstance(rules_applied, list) and rules_applied:
        rows.append(_row('CH3-PRE-01','PASS','Pre-Constructive Rules of Logic applied to each analyzed monowave.',count=len(rules_applied)))
        if pre.get('conditions_considered') is True: rows.append(_row('CH3-PRE-02','PASS','Pre-Constructive Rule condition branches were considered.'))
        else: rows.append(_row('CH3-PRE-02','UNTESTABLE','Pre-Constructive condition branches require explicit evidence.'))
    else: rows.append(_row('CH3-PRE-01','UNTESTABLE','Pre-Constructive Rules of Logic must replace raw Rule Identifiers with Structure Labels.'))
    # Position indicators / pattern isolation
    pi=data.get('position_indicators') or s.get('position_indicators') or {}
    seq=pi.get('labels') or []
    if seq:
        unknown=[x for x in seq if not any(str(k).lower()==str(x).lstrip(':').lower() for k in PI_RULES)]
        rows.append(_row('CH3-PI-01','FAIL' if unknown else 'PASS','Only source-defined Position Indicator families may be used.',unknown=unknown))
        rows.append(_row('CH3-PI-02','PASS' if pi.get('rules_applied') is True else 'UNTESTABLE','Position Indicators are used to reduce multiple Structure-label choices without deleting a valid base-structure alternative.'))
    else: rows.append(_row('CH3-PI-01','UNTESTABLE','Position Indicator evidence is required where multiple Structure Label choices remain.'))
    isolation=data.get('pattern_isolation') or s.get('pattern_isolation') or {}
    rows.append(_row('CH3-PI-ISO','PASS' if isolation.get('applied') is True else 'UNTESTABLE','Pattern Isolation is applied after identifying L5/L3 boundaries and recursively searches to the next valid pattern.'))
    special=data.get('special_compaction') or s.get('special_compaction') or {}
    if special.get('compacted_corrective_base_preserved') is True:
        rows.append(_row('CH3-SPECIAL-01','PASS','Special compaction circumstance retains the compacted corrective base instead of reapplying inappropriate pre-constructive rules.'))
    elif special: rows.append(_row('CH3-SPECIAL-01','FAIL','Special compaction circumstance must preserve an unambiguously corrective compacted base.'))
    else: rows.append(_row('CH3-SPECIAL-01','UNTESTABLE','Special compaction circumstances require evidence when encountered.'))
    # Source-doctrine boundaries
    rows.append(_row('CH3-SRC-BOUNDARY','PASS','Qualitative language, diagrams and Position-Indicator judgment are evidence-bound; the engine does not invent thresholds.',severity='CONTEXTUAL'))
    status,hard,pending=_status(rows)
    routing['next_stage']='CH4_INTERMEDIARY_OBSERVATIONS' if status=='PASS' else 'HOLD_CH3'
    result={'engine':ENGINE_VERSION,'source_authority':SOURCE_AUTHORITY,'source_coverage':{'registered_obligations':len(SOURCE_COVERAGE),'coverage_map':SOURCE_COVERAGE,'page_mapping':'CHAPTER_PAGE_LABEL_3_N = PHYSICAL_PDF_PAGE_N_PLUS_61','parity_inventory':source_parity_inventory_audit()},'status':status,'checks':rows,'hard_blockers':[x['id'] for x in hard],'certification_holds':[x['id'] for x in pending],'final_lock_permitted':status=='PASS','structural_mutation_allowed':False,'routing':routing,'active_rule_identifier':rule_name,'active_condition_identifier':condition_for(rule,m0m1) if rule else None,'position_indicator_catalog':PI_RULES,'rule_boundary_contract':RULE_BOUNDARY_CONTRACT,'rule_measurement_context':classify_rule_context(m2m1,m0m1,m3m2),'r1_r7_coverage_pct':round(sum(1 for x in rows if x['id'].startswith('CH3-R') and x['status']=='PASS')/8*100,2) if rule else 0.0,'input_sha256':hashlib.sha256(json.dumps({'data':data,'policy':policy},sort_keys=True,default=str).encode()).hexdigest()}
    return result

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);a=p.parse_args(); out=evaluate_ch3(data=json.loads(open(a.input).read()));open(a.output,'w').write(json.dumps(out,indent=2))
