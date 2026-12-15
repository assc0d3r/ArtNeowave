#!/usr/bin/env python3
"""CH4-IO-2.3 - source-exact Chapter 4 Intermediary Observations engine.

Implements Chapter 4 procedures from Mastering Elliott Wave pp.4-1..4-12.
Qualitative/diagram-only observations are evidence-bound review inputs, never guessed.
This module only audits/reclassifies candidates; it cannot mutate canonical structure.
"""
from __future__ import annotations
import hashlib, json, math, re, importlib.util
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

ENGINE='CH4-IO-2.3-SOURCE-EXACT-NONSTANDARD-AND-DETOUR'
SOURCE_SHA256='2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585'
PRINTED_PAGES='4-1..4-12'
PHYSICAL_PAGES=[172,183]
_REG_PATH = Path(__file__).resolve().parent / 'current_layer' / 'neowave_ch4_series_registry.py'
_spec = importlib.util.spec_from_file_location('neowave_ch4_series_registry', _REG_PATH)
_registry = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_registry)

STANDARD_PATTERNS={row["name"]:row["slots"] for row in _registry.SERIES}
EVIDENCE_REF_SCHEMA='NEOWAVE_CH4_EVIDENCE_REF_V1'
EVIDENCE_ASSURANCE='CONTENT_BOUND_SHA256_ONLY_NOT_PROVIDER_AUTHENTICATED'
_HEX64=re.compile(r'^[0-9a-f]{64}$')

STANDARD_CORRECTIVE={'ZIGZAG','FLAT','TRIANGLE'}
NONSTANDARD={'DOUBLE','DOUBLE_THREE_RUNNING','TRIPLE'}
TOPICS=(
    'NEELY_IMPULSE_CORRECTIVE_CLASSIFICATION','NEELY_IMPULSE_CORRECTIVE_CERTIFICATION_BOUNDARY',
    'MONOWAVE_GROUP_SELECTION','STRUCTURE_SERIES_MATCH','NONSTANDARD_FOOTNOTE_CONTEXT',
    'STANDARD_NONSTANDARD_CLASS','POSITION_INDICATOR_LEGALITY','CORRECTIVE_FOOTNOTE_1_COMPACTION',
    'SIMILARITY_BALANCE_PRICE','SIMILARITY_BALANCE_TIME','SIMILARITY_OR_COMBINATION_RULE',
    'DEGREE_COMPATIBILITY','ROUND_1_ISOLATION','ROUND_2_COMPACTION_REASSESSMENT',
    'ROUND_3_PROGRESS_LIMIT','COMPACTED_PATTERN_SPECIAL_CIRCUMSTANCE',
    'ZIGZAG_DETOUR_TEST','NEXT_STAGE_ROUTING'
)

def _sha(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def _num(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def _ratio(a,b):
    if not _num(a) or not _num(b) or float(a) <= 0 or float(b) <= 0:
        return None
    a=float(a); b=float(b)
    return min(a,b)/max(a,b)

def _base_label(token:str)->str:
    """Normalize optional positional prefix while preserving source label token."""
    t=str(token).strip().upper().replace(' ','')
    # Position Indicator may be legally present or absent; base is the trailing structural label.
    m=re.search(r'(L5|L3|F3|C3|[53])$',t)
    return m.group(1) if m else t

def _position(token:str):
    t=str(token).strip().upper().replace(' ','')
    base=_base_label(t)
    prefix=t[:-len(base)] if base and t.endswith(base) else ''
    digits=re.findall(r'\d+',prefix)
    return int(digits[-1]) if digits else None

def _status(passed, missing=False, hold=False):
    if missing: return 'UNTESTABLE'
    if hold: return 'PENDING'
    return 'PASS' if passed else 'FAIL'

def _check(topic, passed, detail='', missing=False, hold=False):
    return {'topic':topic,'status':_status(passed,missing,hold),'detail':detail}

def _add(result,check):
    result['checks'].append(check)
    if check['status']=='FAIL': result['hard_blockers'].append('CH4_'+check['topic'])
    if check['status'] in ('UNTESTABLE','PENDING'): result['certification_holds'].append('CH4_'+check['topic'])

def _labels_match(actual, expected):
    if not isinstance(actual,list) or len(actual)!=len(expected): return False
    return _registry.match_series(actual) and _registry.match_series(actual) is not None and any(
        row["slots"] == expected and row["name"] in _registry.match_series(actual) for row in _registry.SERIES)

def _standard_match(obs):
    labels=obs.get('structure_labels')
    if not isinstance(labels,list): return None
    token_audit=_registry.validate_tokens(labels)
    if token_audit['status'] != 'PASS': return []
    return _registry.match_series(labels, obs.get('compacted_label_indices', []))

def _nonstandard_match(obs):
    sig=str(obs.get('nonstandard_series','')).upper()
    raw=obs.get('structure_labels')
    if sig not in NONSTANDARD or not isinstance(raw,list): return None
    tokens=[_registry.normalize_token(x) for x in raw]
    if any(x is None for x in tokens): return None
    classes=[_registry.base_class(x) for x in tokens]
    if sig in ('DOUBLE','DOUBLE_THREE_RUNNING'):
        return sig if len(tokens)==3 and tokens[1]=='x:c3' and classes[0]=='3' and classes[2]=='3' else None
    if sig=='TRIPLE':
        return sig if len(tokens)==5 and tokens[1]=='x:c3' and tokens[3]=='x:c3' and classes[0]=='3' and classes[2]=='3' and classes[4]=='3' else None
    return None

def _validate_nonstandard(obs, name, candidate_id=None, expected_wave_ids=None):
    """Execute Figure 4-3 F/G/H connector and component footnotes.

    The table uses compacted :3 constituents around one (Double) or two
    (Triple) x:c3 connectors. Their prior component identities and Chapter-7
    compaction receipts are mandatory source evidence, not caller assertions.
    """
    if name not in NONSTANDARD: return True, ''
    meta=obs.get('nonstandard')
    if not isinstance(meta,Mapping) or str(meta.get('candidate_id') or '')!=str(candidate_id or ''):
        return False,'Non-Standard context must be bound to the exact candidate ID.'
    evidence=meta.get('connector_evidence')
    expected_count=2 if name=='TRIPLE' else 1
    if not isinstance(evidence,list) or len(evidence)!=expected_count:
        return False,f'{name} requires {expected_count} individually evidenced X:C3 connector record(s).'
    expected_wave_ids=list(map(str,expected_wave_ids or []))
    if expected_wave_ids and len(expected_wave_ids)!=(5 if name=='TRIPLE' else 3):
        return False,'Non-Standard candidate must preserve its exact 3/5 ordered member wave IDs.'
    measured_relations=[]
    for connector_index,row in enumerate(evidence):
        if not isinstance(row,Mapping) or row.get('connector_kind')!='X_C3':
            return False,'Every connector record must identify an X:C3 connector.'
        if not all(row.get(k) not in (None,'') for k in ('before_wave_id','connector_wave_id','after_wave_id')) or not _source_ref_ok(row.get('source_ref'), candidate_id=candidate_id, subject_id=row.get('connector_wave_id')):
            return False,'Each X:C3 connector needs before/connector/after wave IDs and candidate-bound source evidence.'
        if expected_wave_ids:
            offset=2*connector_index
            triplet=expected_wave_ids[offset:offset+3]
            actual=[str(row.get('before_wave_id')),str(row.get('connector_wave_id')),str(row.get('after_wave_id'))]
            if len(triplet)!=3 or actual!=triplet:
                return False,'X:C3 connector wave IDs do not match the exact adjacent candidate sequence.'
        before=row.get('preceding_base_price_span'); connector=row.get('connector_price_span')
        if not _num(before) or not _num(connector) or float(before)<=0 or float(connector)<=0:
            return False,'X:C3 size relation requires positive finite measured spans.'
        ratio=float(connector)/float(before)
        relation='SMALLER' if ratio<1 else 'LARGER' if ratio>1 else 'EQUAL'
        if relation=='EQUAL': return False,'Figure 4-3 requires a connector that is strictly smaller or larger than the previous :3; equal spans satisfy neither stated relation.'
        measured_relations.append(relation)
        if name=='DOUBLE' and relation!='SMALLER':
            return False,'Figure 4-3 F / footnote 6 requires x:c3 to be smaller than the preceding :3.'
        if name=='DOUBLE_THREE_RUNNING' and relation!='LARGER':
            return False,'Figure 4-3 G / footnote 7 requires x:c3 to be larger than the preceding :3.'
        if name=='TRIPLE' and row.get('size_rule') not in ('SMALLER','LARGER','EITHER'):
            return False,'Figure 4-3 H / footnote 5 permits either size relation but requires the measured rule to be stated.'
        if name=='TRIPLE' and row.get('size_rule')!='EITHER' and row.get('size_rule')!=relation:
            return False,'Figure 4-3 H size-rule declaration conflicts with the measured connector ratio.'

    components=meta.get('component_evidence')
    expected_component_positions=[0,2,4] if name=='TRIPLE' else [0,2]
    if not isinstance(components,list) or len(components)!=len(expected_component_positions):
        return False,'Every compacted :3 component requires an individual source-bound Figure 4-3 component and Chapter-7 compaction receipt.'
    if expected_wave_ids:
        for row,pos in zip(components,expected_component_positions):
            if not isinstance(row,Mapping) or str(row.get('wave_id') or '')!=expected_wave_ids[pos]:
                return False,'Compacted :3 component evidence does not match the ordered candidate wave IDs.'
    for row in components:
        if not isinstance(row,Mapping) or str(row.get('candidate_id') or '')!=str(candidate_id or ''):
            return False,'Each compacted :3 component must be bound to the exact candidate.'
        if row.get('base_structure') not in (':3','3') or row.get('status')!='VALIDATED' or row.get('chapter7_compaction_status')!='VALIDATED':
            return False,'Each :3 constituent must be a validated compacted corrective pattern, not a bare base-label assertion.'
        if not _source_ref_ok(row.get('component_source_ref'),candidate_id=candidate_id,subject_id=row.get('wave_id')) or not _source_ref_ok(row.get('chapter7_source_ref'),candidate_id=candidate_id,subject_id=row.get('wave_id')):
            return False,'Each :3 constituent needs separate candidate-bound component and Chapter-7 compaction references.'
        if row.get('component_series') not in ('FLAT','ZIGZAG','TRIANGLE','EXPANDING_TRIANGLE'):
            return False,'Each compacted constituent must identify a legal Standard Corrective component series.'

    # Figure 4-3 superscript footnotes constrain the constituent patterns.
    series=[str(x.get('component_series')) for x in components]
    if name=='DOUBLE':
        if series[0] not in ('FLAT','ZIGZAG','EXPANDING_TRIANGLE'):
            return False,'Figure 4-3 footnote 2 restricts the first Double component to Flat, Zigzag or Expanding Triangle.'
        if series[1] not in ('FLAT','ZIGZAG','TRIANGLE','EXPANDING_TRIANGLE'):
            return False,'Figure 4-3 footnote 4 requires the final Double component to be a Standard Corrective pattern.'
    elif name=='DOUBLE_THREE_RUNNING':
        if series[0] not in ('FLAT','EXPANDING_TRIANGLE'):
            return False,'Figure 4-3 footnote 3 requires the first Double Three Running component to be a Standard Flat or an Expanding Triangle.'
        if series[1] not in ('FLAT','ZIGZAG','TRIANGLE','EXPANDING_TRIANGLE'):
            return False,'Figure 4-3 footnote 4 requires the final Double Three Running component to be a Standard Corrective pattern.'
    else:
        if any(x not in ('FLAT','ZIGZAG','EXPANDING_TRIANGLE') for x in series[:2]):
            return False,'Figure 4-3 footnote 2 requires each of the first two Triple components to be Flat, Zigzag or Expanding Triangle.'
        if series[2] not in ('FLAT','ZIGZAG','TRIANGLE','EXPANDING_TRIANGLE'):
            return False,'Figure 4-3 footnote 4 requires the final Triple component to be a Standard Corrective pattern.'

    # Footnote 2 is relational: whenever an x:c3 is larger than the :3
    # immediately before it, a Zigzag may not occur on either side. Apply
    # this to F/G/H rather than only the Triple family.
    for idx,relation in enumerate(measured_relations):
        if relation=='LARGER' and (series[idx]=='ZIGZAG' or series[idx+1]=='ZIGZAG'):
            return False,'Figure 4-3 footnote 2 disallows a Zigzag immediately before or after a larger-than-prior x:c3 connector.'
    return True,'Figure 4-3 F/G/H connector count, measured size relation, compacted constituent identities, source receipts and superscript footnote constraints validated.'


def _add_diagnostic(result, check):
    """Append a diagnostic measurement without treating a one-axis miss as a blocker."""
    check["non_blocking_diagnostic"] = True
    result["checks"].append(check)


def _timestamp_epoch(value):
    try:
        dt=value if isinstance(value,datetime) else datetime.fromisoformat(str(value).replace("Z","+00:00"))
        if dt.tzinfo is None: return None
        return dt.timestamp()
    except Exception:
        return None


def _source_ref_ok(ref, candidate_id=None, subject_id=None):
    """Accept only content-bound, identity-scoped evidence references.

    This is an integrity envelope, not a digital signature or provider attestation.
    Bare strings, placeholder mappings and caller assertions are deliberately rejected.
    """
    if not isinstance(ref, Mapping) or ref.get('schema') != EVIDENCE_REF_SCHEMA:
        return False
    if ref.get('assurance') != EVIDENCE_ASSURANCE:
        return False
    if not isinstance(ref.get('candidate_id'), str) or not ref['candidate_id'].strip():
        return False
    if candidate_id is not None and str(ref.get('candidate_id')) != str(candidate_id):
        return False
    if not isinstance(ref.get('record_id'), str) or not ref['record_id'].strip():
        return False
    if subject_id is not None and str(ref.get('record_id')) != str(subject_id):
        return False
    if not isinstance(ref.get('source_sha256'), str) or not _HEX64.fullmatch(ref['source_sha256']):
        return False
    if not isinstance(ref.get('evidence_sha256'), str) or not _HEX64.fullmatch(ref['evidence_sha256']):
        return False
    try:
        if 'upstream_reference' not in ref or _sha(ref.get('upstream_reference')) != ref.get('evidence_sha256'):
            return False
    except (TypeError, ValueError):
        return False
    locator=ref.get('locator')
    return isinstance(locator, Mapping) and bool(locator.get('kind')) and bool(locator.get('path') or locator.get('id') or locator.get('page'))


def candidate_identity_sha256(candidate_id, group):
    """Stable identity for a CH4 group, its ordered waves, labels and boundaries."""
    if not isinstance(group, Mapping):
        return None
    pivots=[]
    for p in group.get('boundary_pivots') or []:
        if not isinstance(p, Mapping): return None
        pivots.append({'pivot_id':p.get('pivot_id'),'timestamp':p.get('timestamp'),'price':p.get('price')})
    body={'candidate_id':str(candidate_id),'group_id':str(group.get('group_id') or ''),
          'source_timeframe':group.get('source_timeframe'),
          'source_handoff_sha256':group.get('source_handoff_sha256'),
          'source_candidate_id':group.get('source_candidate_id'),
          'wave_ids':[str(x) for x in (group.get('wave_ids') or [])],
          'structure_labels':list(group.get('structure_labels') or []),'boundary_pivots':pivots}
    return _sha(body)


def _round1_executable(round1, candidate_id=None):
    if not isinstance(round1, Mapping):
        return False, "Round 1 requires the full analysis-window monowave label ledger and isolated group candidates."
    analysis_ids=round1.get("analysis_window_wave_ids")
    ledger=round1.get("labelled_monowaves")
    if not isinstance(analysis_ids,list) or not analysis_ids or len(set(map(str,analysis_ids)))!=len(analysis_ids):
        return False, "Round 1 is missing a unique ordered analysis-window wave-ID list."
    if not isinstance(ledger,list) or len(ledger)!=len(analysis_ids):
        return False, "Round 1 is missing source-bound Structure labels for every monowave in the analysis window."
    ledger_by_id={}
    for row in ledger:
        if not isinstance(row,Mapping) or row.get("wave_id") in (None,""):
            return False, "Round-1 monowave label ledger contains a malformed or missing wave ID."
        wid=str(row["wave_id"])
        if wid in ledger_by_id: return False, "Round-1 monowave label ledger contains duplicate wave IDs."
        labels=row.get("labels")
        if not isinstance(labels,list) or len(labels)!=1:
            return False, f"Round-1 monowave {wid} does not have exactly one resolved Structure label."
        if _registry.validate_tokens(labels)["status"]!="PASS":
            return False, f"Round-1 monowave {wid} contains an illegal Structure/Position Indicator token."
        if row.get("status")!="SOURCE_BOUND" or not _source_ref_ok(row.get("label_source_ref"), candidate_id=candidate_id, subject_id=wid) or not _source_ref_ok(row.get("position_indicator_source_ref"), candidate_id=candidate_id, subject_id=wid):
            return False, f"Round-1 monowave {wid} lacks source-bound Structure-label or Position-Indicator evidence."
        ledger_by_id[wid]=row
    if [str(x) for x in analysis_ids] != [str(x.get("wave_id")) for x in ledger]:
        return False, "Round-1 monowave label ledger does not preserve the full analysis-window chronology."
    groups=round1.get("groups")
    if not isinstance(groups,list) or not groups:
        return False, "Round 1 is missing isolated 3/5-wave Structure-Series groups."
    seen_group_ids=set()
    for g in groups:
        if not isinstance(g,Mapping): return False, "Malformed Round-1 isolated group."
        gid=str(g.get("group_id") or "")
        if not gid or gid in seen_group_ids: return False, "Round-1 group IDs must be non-empty and unique."
        seen_group_ids.add(gid)
        waves=g.get("wave_ids"); labels=g.get("structure_labels"); compacted=g.get("compacted_label_indices",[])
        if not isinstance(waves,list) or len(waves) not in (3,5) or len(set(map(str,waves)))!=len(waves): return False, "Each Round-1 group needs 3 or 5 unique adjacent wave IDs."
        if any(str(w) not in ledger_by_id for w in waves): return False, "Round-1 group references a wave outside the fully labelled analysis window."
        positions=[str(x) for x in analysis_ids]
        indexes=[positions.index(str(w)) for w in waves]
        if indexes != list(range(min(indexes),min(indexes)+len(indexes))): return False, "Round-1 group wave IDs are not an adjacent chronological subsequence."
        if not isinstance(labels,list) or len(labels)!=len(waves) or _registry.validate_tokens(labels)["status"]!="PASS": return False, "Round-1 labels are missing, invalid, or incomplete."
        if not _registry.match_series(labels,compacted): return False, "Round-1 group does not match Figure 4-3."
        for i,wid in enumerate(waves):
            ledger_label=ledger_by_id[str(wid)]["labels"][0]
            if str(ledger_label)!=str(labels[i]) and i not in compacted:
                return False, "Round-1 group labels do not match the source-bound per-monowave Structure-label ledger."
            if i in compacted and _registry.base_class(ledger_label)!=_registry.base_class(labels[i]):
                return False, "Round-1 compacted base Structure changed the original Structure class."
        boundaries=g.get("boundary_pivots")
        if not isinstance(boundaries,list) or len(boundaries)!=len(waves)+1: return False, "Round-1 is missing n+1 connected boundary pivot records."
        if any(not isinstance(p,Mapping) or p.get("pivot_id") in (None,"") or p.get("timestamp") in (None,"") or not _num(p.get("price")) or not _source_ref_ok(p.get("source_ref"), candidate_id=str(g.get('group_id')), subject_id=p.get("pivot_id")) for p in boundaries): return False, "Round-1 boundary pivots are missing IDs, price, timestamp or source references."
        pivot_ids=[str(p["pivot_id"]) for p in boundaries]
        if len(set(pivot_ids)) != len(pivot_ids): return False, "Round-1 boundary pivots contain duplicate pivot IDs."
        boundary_map=g.get("wave_boundary_map")
        if not isinstance(boundary_map,list) or len(boundary_map)!=len(waves): return False, "Round-1 requires one wave-to-boundary pivot mapping per isolated wave."
        for i,entry in enumerate(boundary_map):
            if not isinstance(entry,Mapping) or str(entry.get("wave_id"))!=str(waves[i]) or str(entry.get("start_pivot_id"))!=pivot_ids[i] or str(entry.get("end_pivot_id"))!=pivot_ids[i+1]: return False, "Round-1 wave boundary map does not join to the ordered shared pivots."
        boundary_times=[_timestamp_epoch(x["timestamp"]) for x in boundaries]
        if any(x is None for x in boundary_times): return False, "Round-1 requires valid timezone-aware boundary timestamps."
        if any(b<=a for a,b in zip(boundary_times,boundary_times[1:])): return False, "Round-1 chronology is reversed or non-increasing."
    return True, "Round-1 verifies every analysis-window monowave is source-labelled, and every isolated 3/5-wave group is adjacent, Figure-4-3 matched and pivot-bound."


def _round2_record_executable(record, group, analysis_window=None):
    group_id=str(group.get("group_id") or "")
    if not isinstance(record,Mapping) or str(record.get("candidate_id") or "")!=group_id:
        return False,"Candidate-bound Round-2 record missing or mismatched."
    before=record.get("before_labels"); base=record.get("output_base_structure")
    if not isinstance(before,list) or before!=group.get("structure_labels"):
        return False,"Compaction source labels do not match this Round-1 group."
    matched=_registry.match_series(before,group.get("compacted_label_indices",[]))
    if not matched: return False,"Round-2 source labels no longer match Figure 4-3."
    expected_bases={row["compacted_base_structure"] for row in _registry.SERIES if row["name"] in matched}
    if len(expected_bases)!=1 or base not in expected_bases:
        return False,"Round-2 output base Structure is ambiguous or conflicts with the Figure-4-3 match."
    identity=candidate_identity_sha256(group_id, group)
    if not identity or record.get('candidate_identity_sha256') != identity:
        return False,"Round-2 record is not bound to the exact recomputed candidate/group/pivot identity."
    pattern_validation=record.get("pattern_validation")
    if (not isinstance(pattern_validation,Mapping) or str(pattern_validation.get("candidate_id"))!=group_id
            or pattern_validation.get('candidate_identity_sha256') != identity
            or not _source_ref_ok(pattern_validation.get("source_ref"), candidate_id=group_id)):
        return False,"Pattern validation evidence is missing or bound to another candidate identity."
    if pattern_validation.get("status")=="FAIL":
        return False,"Pattern construction explicitly failed its source-bound validation gates."
    if pattern_validation.get("status")!="VALIDATED":
        return False,"Pattern construction remains unresolved; source-bound CH5-CH12 validation is required."
    gates=pattern_validation.get("chapter_gate_results")
    expected_chapters=[f"CH{i}" for i in range(5,13)]
    if not isinstance(gates,list) or len(gates)!=8 or [x.get("chapter") for x in gates if isinstance(x,Mapping)]!=expected_chapters:
        return False,"CH5-CH12 evidence is incomplete; every chapter gate is required in order."
    if any(isinstance(x,Mapping) and x.get("status")=="FAIL" for x in gates):
        return False,"At least one explicit CH5-CH12 construction gate failed."
    for x in gates:
        if not isinstance(x,Mapping) or x.get('candidate_id') != group_id or x.get('candidate_identity_sha256') != identity or list(map(str,x.get('wave_ids') or [])) != list(map(str,group.get('wave_ids') or [])):
            return False,"Each CH5-CH12 result must bind the exact candidate identity and ordered wave IDs."
        if not _source_ref_ok(x.get('source_ref'), candidate_id=group_id, subject_id=x.get('chapter')):
            return False,"Each CH5-CH12 result requires a content-bound chapter-specific evidence reference."
        if x.get('status') == 'NOT_APPLICABLE':
            if not isinstance(x.get('reason'),str) or not x['reason'].strip() or not _source_ref_ok(x.get('applicability_source_ref'), candidate_id=group_id):
                return False,"NOT_APPLICABLE requires a reason and candidate-bound applicability evidence."
        elif x.get('status') != 'PASS':
            return False,"CH5-CH12 gates must be explicit PASS or source-justified NOT_APPLICABLE; FAIL/UNKNOWN does not validate compaction."
    chapter7=record.get("chapter7_compaction")
    if (not isinstance(chapter7,Mapping) or str(chapter7.get("candidate_id"))!=group_id
            or list(map(str,chapter7.get('wave_ids') or [])) != list(map(str,group.get('wave_ids') or []))
            or chapter7.get('candidate_identity_sha256') != identity
            or not _source_ref_ok(chapter7.get("source_ref"), candidate_id=group_id)):
        return False,"Chapter-7 compaction receipt is missing or bound to another exact candidate identity."
    if chapter7.get("status")=="FAIL": return False,"Chapter-7 explicitly rejected the proposed compaction."
    if chapter7.get("status")!="VALIDATED": return False,"Chapter-7 compaction remains unresolved and must be validated."
    if chapter7.get("base_structure")!=base:
        return False,"Chapter-7 compaction base conflicts with the Figure-4-3 base Structure."
    reassess=record.get("reassessment")
    if not isinstance(reassess,Mapping) or reassess.get('candidate_id') != group_id or reassess.get('candidate_identity_sha256') != identity:
        return False,"Round-2 reassessment ledger is absent or not bound to the exact candidate identity."
    retracement=reassess.get("retracement_reassessment")
    if retracement=="FAIL": return False,"Retracement Rules explicitly failed after compaction."
    if retracement!="PASS" or not _source_ref_ok(reassess.get("retracement_source_ref"), candidate_id=group_id):
        return False,"Retracement reassessment is missing or untestable; a source-bound result is required."
    missing_state=reassess.get("missing_wave_assessment")
    if missing_state=="PRESENT": return False,"A missing-wave finding leaves a revision or unresolved alternative; preserve it and reassess before progression."
    if missing_state!="ABSENT" or not _source_ref_ok(reassess.get("missing_wave_source_ref"), candidate_id=group_id):
        return False,"Missing-wave reassessment is missing or untestable; a source-bound ABSENT result is required."
    adjacent=reassess.get("adjacent_label_reassessments")
    if not isinstance(adjacent,list) or len(adjacent)!=2 or len({str(x.get("wave_id")) for x in adjacent if isinstance(x,Mapping)})!=2:
        return False,"Both adjacent Structure labels require separate reassessment records."
    if any(not isinstance(x,Mapping) or not x.get("wave_id") or not _source_ref_ok(x.get("source_ref"), candidate_id=group_id, subject_id=x.get('wave_id')) for x in adjacent):
        return False,"Adjacent Structure-label reassessment evidence is missing a candidate/wave-bound source reference."
    if isinstance(analysis_window,list) and analysis_window:
        ordered=list(map(str,analysis_window)); waves=list(map(str,group.get('wave_ids') or []))
        if not all(w in ordered for w in waves): return False,"Round-2 group is absent from the full Round-1 analysis window."
        i=ordered.index(waves[0]); j=ordered.index(waves[-1])
        expected_adjacent=[]
        if i>0: expected_adjacent.append(ordered[i-1])
        if j+1<len(ordered): expected_adjacent.append(ordered[j+1])
        if len(expected_adjacent)!=2 or [str(x.get('wave_id')) for x in adjacent] != expected_adjacent:
            return False,"Round-2 reassessment must bind the two actual immediately adjacent wave IDs outside the compacted group."
    if any(x.get("result") in ("REVISE_CANDIDATE","UNTESTABLE") for x in adjacent):
        return False,"Adjacent-label revision or unresolved evidence requires preserving the alternative candidate before progression."
    if any(x.get("result")!="RETAIN" for x in adjacent):
        return False,"Adjacent Structure-label reassessment has an invalid or unrecognized result."
    removed=reassess.get("removed_internal_markings"); expected_removed=reassess.get("expected_internal_marking_ids")
    if (not isinstance(removed,list) or not isinstance(expected_removed,list) or
        set(str(x) for x in expected_removed)!=set(str(x.get("marking_id")) for x in removed if isinstance(x,Mapping)) or
        any(not isinstance(x,Mapping) or not x.get("marking_id") or not _source_ref_ok(x.get("source_ref"), candidate_id=group_id, subject_id=x.get('marking_id')) for x in removed) or len({str(x.get('marking_id')) for x in removed if isinstance(x,Mapping)}) != len(removed)):
        return False,"Every internal Structure label/marking within compacted boundaries requires a source-bound removal record."
    return True,"CH5-CH12 validation, Chapter-7 compaction, retracement/missing-wave review, adjacent-label review and internal-marking removal verified."


def _round2_executable(round2, round1, selected_group_id):
    if not isinstance(round1,Mapping) or not isinstance(round1.get("groups"),list) or not round1["groups"]:
        return False,"Round 2 requires the complete Round-1 isolated group set."
    groups=round1["groups"]
    group_ids=[str(g.get("group_id") or "") for g in groups if isinstance(g,Mapping)]
    if len(group_ids)!=len(groups) or not all(group_ids) or len(set(group_ids))!=len(group_ids):
        return False,"Round-1 group set is malformed or has duplicate candidate IDs."
    if str(selected_group_id or "") not in group_ids:
        return False,"Selected candidate is not present in the Round-1 group set."
    if not isinstance(round2,Mapping):
        return False,"Round 2 requires complete per-group pattern-validation and compaction evidence."
    records=round2.get("group_compaction_records",round2.get("compaction_records"))
    if not isinstance(records,list):
        # A single record is only exhaustive when Round 1 contains exactly one group.
        if len(groups)==1 and round2.get("candidate_id"):
            records=[round2]
        else:
            return False,"Round 2 requires one compaction/reassessment record for every Round-1 group."
    by_id={}
    for record in records:
        if not isinstance(record,Mapping) or record.get("candidate_id") in (None,""):
            return False,"Round-2 compaction record is malformed or missing its candidate ID."
        gid=str(record["candidate_id"])
        if gid in by_id: return False,"Round-2 contains duplicate compaction records for one group."
        by_id[gid]=record
    if set(by_id)!=set(group_ids):
        missing=sorted(set(group_ids)-set(by_id)); extra=sorted(set(by_id)-set(group_ids))
        return False,f"Round 2 must cover every Round-1 group exactly once; missing={missing}, extra={extra}."
    analysis_window=round1.get('analysis_window_wave_ids')
    for group in groups:
        ok,detail=_round2_record_executable(by_id[str(group["group_id"])],group,analysis_window)
        if not ok: return False,f"Round-2 group {group['group_id']}: {detail}"
    return True,"Every Round-1 group was proven valid through source-bound CH5-CH12 gates, compacted under Chapter 7, and reassessed; structural mutation remains disabled."


def _round3_executable(round3, round1=None, selected_group_id=None, round2=None):
    if not isinstance(round3,Mapping):
        return False,"Round 3 requires post-compaction state and new source-bound L-position pivot evidence."
    rows=round3.get("new_L_labels")
    if not isinstance(rows,list) or not rows:
        return False,"WAITING_FOR_NEW_SOURCE_BOUND_L_LABEL: no further construction progress until a new :L5 or :L3 appears."
    if str(round3.get("candidate_id") or "")!=str(selected_group_id or ""):
        return False,"Round-3 evidence must be bound to the selected Chapter-4 candidate."
    group=next((x for x in ((round1 or {}).get('groups') or []) if isinstance(x,Mapping) and str(x.get('group_id'))==str(selected_group_id)),None)
    identity=candidate_identity_sha256(selected_group_id,group) if group else None
    if not identity or round3.get('candidate_identity_sha256') != identity:
        return False,"Round-3 evidence is not bound to the recomputed candidate/group/pivot identity."
    # Reject invalid claimed labels before checking predecessor state, so a fabricated token cannot be softened into a missing-evidence hold.
    for row in rows:
        if (not isinstance(row,Mapping) or _registry.normalize_token(row.get("label")) not in ("L5","L3") or
            row.get("pivot_id") in (None,"") or not _num(row.get("price")) or
            row.get("timestamp") in (None,"") or row.get('candidate_identity_sha256') != identity or row.get('wave_id') in (None,'') or not _source_ref_ok(row.get("source_ref"), candidate_id=selected_group_id, subject_id=row.get('pivot_id'))):
            return False,"Round-3 label token, pivot, price, timestamp and source reference must all be valid :L5/:L3 evidence."
    r2_ok,r2_detail=_round2_executable(round2,round1,selected_group_id)
    if not r2_ok: return False,"Round 3 cannot proceed before Round 2 completes: "+r2_detail
    post=round3.get("post_round2_structure_labels")
    if not isinstance(post,list) or not post:
        return False,"Round 3 requires the complete post-compaction Structure-label ledger."
    for item in post:
        if (not isinstance(item,Mapping) or _registry.validate_tokens([item.get("label")])["status"]!="PASS" or
            _registry.has_L_position(item.get("label")) or item.get("wave_id") in (None,"") or
            item.get("timestamp") in (None,"") or not _source_ref_ok(item.get("source_ref"), candidate_id=selected_group_id, subject_id=item.get('wave_id'))):
            return False,"Round 3 post-compaction ledger must be source-bound and contain no remaining L Position Indicator labels."
    post_times=[_timestamp_epoch(x["timestamp"]) for x in post]
    if any(x is None for x in post_times) or any(b<=a for a,b in zip(post_times,post_times[1:])):
        return False,"Round-3 post-compaction labels must be in strictly increasing timezone-aware chronology."
    post_ids=[str(x.get('wave_id')) for x in post]
    if len(set(post_ids)) != len(post_ids): return False,"Round-3 post-compaction ledger contains duplicate wave IDs."
    latest=max(post_times)
    new_ids=[str(x.get('wave_id')) for x in rows]
    if len(set(new_ids)) != len(new_ids) or set(new_ids).intersection(post_ids): return False,"Round-3 new L-label wave IDs must be unique and absent from the post-compaction ledger."
    new_times=[_timestamp_epoch(x["timestamp"]) for x in rows]
    if any(x is None for x in new_times) or any(x<=latest for x in new_times):
        return False,"New L pivot labels must occur after the latest post-compaction Structure label."
    if any(b<=a for a,b in zip(new_times,new_times[1:])):
        return False,"New L pivot labels must preserve strictly increasing chronology."
    if len({str(x["pivot_id"]) for x in rows})!=len(rows) or len({str(x.get('wave_id')) for x in rows})!=len(rows):
        return False,"Round-3 new L pivot records must have unique pivot IDs."
    return True,"Round 2 is complete, no L indicators remain in the post-compaction ledger, and a new source-bound :L5/:L3 pivot has appeared."

def _corrective_footnote_executable(record, labels, candidate_id):
    if not isinstance(record, Mapping):
        return "UNTESTABLE", "Figure 4-3 corrective footnote requires Chapter-7 validated compaction evidence; caller flags are not proof."
    required = (record.get("candidate_id") == candidate_id and record.get("source_labels") == labels
                and record.get("chapter7_status") == "VALIDATED"
                and record.get("output_base_structure") == ":3"
                and _source_ref_ok(record.get("source_ref"), candidate_id=candidate_id))
    handoff = record.get("nonstandard_handoff")
    if not required or not isinstance(handoff, Mapping):
        return "UNTESTABLE", "Footnote-1 requires source-bound Chapter-7 :3 compaction and an exact Non-Standard handoff record."
    if handoff.get("candidate_id") != candidate_id or handoff.get("status") != "READY" or not _source_ref_ok(handoff.get("source_ref"), candidate_id=candidate_id):
        return "PENDING", "The compacted :3 is not yet source-bound into a valid Non-Standard grouping."
    return "PASS", "Corrective series was source-bound compacted to :3 and handed to the Non-Standard pathway."


def _special_retention_record_ok(record, candidate_id):
    return (isinstance(record, Mapping) and record.get("candidate_id") == candidate_id
            and record.get("disposition") == "RETAIN_BASE_STRUCTURE"
            and record.get("base_structure_label") in (":3", ":5", "3", "5")
            and _source_ref_ok(record.get("source_ref"), candidate_id=candidate_id))


def _special_case_executable(special, candidate_id=None):
    if not isinstance(special, Mapping): return False, "Special-circumstance path evidence is required; caller assertions alone cannot pass."
    path=special.get("price_path"); idx=special.get("termination_index"); start=special.get("beginning_price"); direction=str(special.get("direction") or "").upper()
    if not isinstance(path,list) or len(path)<2 or not isinstance(idx,int) or idx<1 or idx>=len(path) or not _num(start) or direction not in ("UP","DOWN"):
        return False, "Special-circumstance test needs beginning price, direction, ordered price path and termination index."
    if any(not isinstance(p,Mapping) or not _num(p.get("price")) or p.get("timestamp") in (None,"") or not _source_ref_ok(p.get("source_ref"), candidate_id=candidate_id) for p in path):
        return False, "Every path point needs price, timestamp and source reference."
    times=[_timestamp_epoch(x["timestamp"]) for x in path]
    if any(x is None for x in times): return False, "Special-circumstance path timestamps must be timezone-aware."
    if any(b<=a for a,b in zip(times,times[1:])): return False, "Special-circumstance path chronology must be strictly increasing."
    if abs(float(path[0]["price"])-float(start))>max(1e-8,abs(float(start))*1e-8): return False, "Special-circumstance price path does not begin at the specified pattern origin."
    prior=[float(p["price"]) for p in path[:idx]]
    crossed=any((p < float(start)) if direction=="UP" else (p > float(start)) for p in prior)
    return True, "COMPACTED_PATTERN_CROSSED_OWN_BEGINNING_BEFORE_TERMINATION" if crossed else "NO_PRE_TERMINATION_CROSSING_OF_BEGINNING_LEVEL"


def _chapter_5_12_result_valid(result, candidate_id, wave_ids):
    if not isinstance(result,Mapping) or str(result.get("candidate_id") or "")!=str(candidate_id or "") or list(map(str,result.get("wave_ids") or []))!=list(map(str,wave_ids)):
        return False,"Construction result is not bound to the correct candidate and ordered wave IDs."
    status=result.get("status")
    identity=_sha({'candidate_id':str(candidate_id),'wave_ids':list(map(str,wave_ids)),'construction_scope':'CH5-CH12'})
    if result.get('construction_identity_sha256') != identity:
        return False,"Construction result is not bound to the exact candidate/wave identity."
    gates=result.get("chapter_gate_results")
    chapters=[f"CH{i}" for i in range(5,13)]
    if not isinstance(gates,list) or len(gates)!=8 or [x.get("chapter") for x in gates if isinstance(x,Mapping)]!=chapters:
        return False,"Construction result must include ordered CH5-CH12 gate evidence."
    for x in gates:
        if not isinstance(x,Mapping) or x.get('candidate_id') != candidate_id or x.get('chapter') not in chapters or x.get('construction_identity_sha256') != identity or list(map(str,x.get('wave_ids') or [])) != list(map(str,wave_ids)) or not _source_ref_ok(x.get('source_ref'), candidate_id=candidate_id, subject_id=x.get('chapter')):
            return False,"Every CH5-CH12 gate requires candidate-bound ordered identity and chapter-specific evidence."
        if x.get('status') == 'NOT_APPLICABLE':
            if not isinstance(x.get('reason'),str) or not x['reason'].strip() or not _source_ref_ok(x.get('applicability_source_ref'),candidate_id=candidate_id):
                return False,"NOT_APPLICABLE CH5-CH12 gate requires reason and evidence."
        elif x.get('status') not in ('PASS','FAIL'):
            return False,"CH5-CH12 gate has unknown/unrecognized status."
    all_pass=all(x.get("status") in ("PASS","NOT_APPLICABLE") for x in gates)
    any_fail=any(x.get("status")=="FAIL" for x in gates)
    if status=="VALID" and all_pass: return True,"VALID"
    if status=="INVALID" and any_fail: return True,"INVALID"
    return False,"Construction result status conflicts with its CH5-CH12 gate ledger or remains unresolved."


def _zigzag_detour(labels, det, candidate_id=None, candidate_wave_ids=None):
    if not isinstance(det,Mapping): return "UNTESTABLE","The two preceding labels and source-bound Zigzag/extended-Impulse construction evidence are required."
    if str(det.get("candidate_id") or "")!=str(candidate_id or ""):
        return "UNTESTABLE","Zigzag DETOUR evidence must be bound to the current candidate ID."
    prior=det.get("preceding_two_labels"); prior_ids=det.get("preceding_two_wave_ids"); refs=det.get("preceding_two_source_refs")
    if not isinstance(prior,list) or len(prior)!=2 or _registry.validate_tokens(prior)["status"]!="PASS":
        return "FAIL","The two preceding Structure labels are missing or contain illegal tokens."
    if not isinstance(prior_ids,list) or len(prior_ids)!=2 or len(set(map(str,prior_ids)))!=2 or not isinstance(refs,list) or len(refs)!=2 or not all(_source_ref_ok(x,candidate_id=candidate_id,subject_id=wid) for x,wid in zip(refs,prior_ids)):
        return "UNTESTABLE","The two immediately preceding Structure labels require unique wave IDs and individual source references."
    expected=[str(x) for x in prior_ids]+list(map(str,candidate_wave_ids or []))
    if not candidate_wave_ids or list(map(str,det.get("analysis_window_wave_ids") or []))!=expected:
        return "UNTESTABLE","Prior labels must be the two immediately preceding waves in one source-bound ordered analysis window."
    extended=list(prior)+list(labels or [])
    impulse_match="IMPULSION" in _registry.match_series(extended)
    impulse_state=None
    if impulse_match:
        impulse=det.get("impulse_ch5_ch12_result")
        ok,detail=_chapter_5_12_result_valid(impulse,candidate_id,expected)
        if not ok: return "UNTESTABLE","The extended Impulse is assemblable and must be tested first: "+detail
        impulse_state=detail
        if impulse_state=="VALID":
            return "PENDING","The extended Impulse passed its ordered CH5-CH12 construction gates; preserve it as the leading candidate and do not advance the Zigzag yet."
        if impulse_state!="INVALID":
            return "UNTESTABLE","The extended Impulse result is not an explicit source-bound failure; Zigzag fallback is not yet permitted."
    # No extended Impulse series can be assembled, or that Impulse has explicitly failed.
    zigzag=det.get("zigzag_ch5_ch12_result")
    ok,zstate=_chapter_5_12_result_valid(zigzag,candidate_id,candidate_wave_ids)
    if not ok:
        prefix="The extended Impulse was not assemblable; " if not impulse_match else "The extended Impulse failed; "
        return "UNTESTABLE",prefix+"the Zigzag must then receive its own ordered CH5-CH12 test: "+zstate
    if zstate=="VALID":
        prefix="No extended Impulse series was assemblable; " if not impulse_match else "The extended Impulse was tested and failed; "
        return "PASS",prefix+"the Zigzag passed its own ordered CH5-CH12 construction gates."
    return "FAIL","The extended Impulse did not validate and the fallback Zigzag also failed its CH5-CH12 construction gates."


def _similarity_evidence(obs, expected_wave_ids=None, candidate_id=None):
    pairs=obs.get("similarity_pairs")
    if not isinstance(pairs,list) or not pairs:
        return {"status":"UNTESTABLE","pairs":[],"reason":"EXPLICIT_ADJACENT_PRICE_TIME_PAIRS_REQUIRED"}
    results=[]
    expected_pairs=max(0,len(expected_wave_ids)-1) if isinstance(expected_wave_ids,list) else None
    if expected_pairs is not None and len(pairs)!=expected_pairs:
        return {"status":"UNTESTABLE","pairs":[],"reason":"ADJACENT_PAIR_COUNT_MISMATCH","expected_pair_count":expected_pairs,"observed_pair_count":len(pairs)}
    for i,item in enumerate(pairs):
        if not isinstance(item,Mapping):
            results.append({"index":i,"status":"UNTESTABLE","reason":"MALFORMED_PAIR"}); continue
        if isinstance(expected_wave_ids,list):
            if str(item.get("left_wave_id"))!=str(expected_wave_ids[i]) or str(item.get("right_wave_id"))!=str(expected_wave_ids[i+1]):
                results.append({"index":i,"status":"FAIL","reason":"ADJACENT_PAIR_WAVE_ID_MISMATCH"}); continue
        left_refs=item.get("left_measurement_source_refs"); right_refs=item.get("right_measurement_source_refs")
        if (not isinstance(left_refs,list) or len(left_refs)!=2 or not all(_source_ref_ok(x, candidate_id=candidate_id) for x in left_refs)
                or not isinstance(right_refs,list) or len(right_refs)!=2 or not all(_source_ref_ok(x, candidate_id=candidate_id) for x in right_refs)):
            results.append({"index":i,"status":"UNTESTABLE","reason":"SOURCE_BOUND_MEASUREMENT_REFS_MISSING"}); continue
        lp=item.get("left_price_span"); rp=item.get("right_price_span")
        lt=item.get("left_duration_seconds"); rt=item.get("right_duration_seconds")
        if any(v is not None and (not _num(v) or float(v)<=0) for v in (lp,rp,lt,rt)):
            results.append({"index":i,"status":"FAIL","reason":"NON_POSITIVE_OR_NONFINITE_MEASUREMENT"}); continue
        pr=_ratio(lp,rp) if lp is not None and rp is not None else None
        tr=_ratio(lt,rt) if lt is not None and rt is not None else None
        mismatch=False
        for declared,computed in ((item.get("price_ratio"),pr),(item.get("time_ratio"),tr)):
            if declared is not None and (not _num(declared) or computed is None or abs(float(declared)-float(computed))>1e-9):
                mismatch=True
        if mismatch:
            results.append({"index":i,"status":"FAIL","reason":"DECLARED_RATIO_DOES_NOT_MATCH_SOURCE_MEASUREMENTS",
                            "price_ratio":pr,"time_ratio":tr,"price_pass":bool(pr is not None and pr>=1/3),
                            "time_pass":bool(tr is not None and tr>=1/3)}); continue
        p_ok=pr is not None and pr>=1/3; t_ok=tr is not None and tr>=1/3
        p_known=pr is not None; t_known=tr is not None
        status="PASS" if p_ok or t_ok else "FAIL" if p_known and t_known else "UNTESTABLE"
        results.append({"index":i,"status":status,"price_ratio":pr,"time_ratio":tr,
                        "price_pass":bool(p_ok),"time_pass":bool(t_ok),
                        "price_measurements":[lp,rp],"time_measurements":[lt,rt],
                        "measurement_source_refs":{"left":left_refs,"right":right_refs}})
    overall="FAIL" if any(x["status"]=="FAIL" for x in results) else "UNTESTABLE" if any(x["status"]=="UNTESTABLE" for x in results) else "PASS"
    return {"status":overall,"pairs":results,"threshold":1/3,
            "rule":"EVERY_ADJACENT_PAIR_MUST_PASS_SOURCE_MEASURED_PRICE_OR_TIME","same_degree_proven":False}

def _degree_evidence_status(value, expected_wave_ids, candidate_id=None):
    if not isinstance(value,Mapping) or not isinstance(value.get("segments"),list) or not value["segments"]:
        return "UNTESTABLE", "Degree assessment requires one evidence row per segment; a Boolean assertion is not sufficient."
    rows=value["segments"]
    got={str(x.get("wave_id")) for x in rows if isinstance(x,Mapping) and x.get("wave_id") is not None}
    if any(not isinstance(x,Mapping) for x in rows) or len(got)!=len(rows):
        return "FAIL", "Degree evidence contains duplicate or malformed segment rows."
    if isinstance(expected_wave_ids,list) and (got != set(expected_wave_ids) or len(rows) != len(expected_wave_ids)):
        return "FAIL", "Degree evidence wave IDs do not exactly cover the candidate segments."
    if any(not isinstance(x,Mapping) or not x.get("degree_id") or not _source_ref_ok(x.get("source_ref"), candidate_id=candidate_id, subject_id=x.get('wave_id')) for x in rows):
        return "UNTESTABLE", "Each segment needs an explicit degree_id and source reference."
    degrees={str(x["degree_id"]) for x in rows}
    return ("PASS", "Every candidate segment has source-bound Degree evidence with the same degree_id.") if len(degrees)==1 else ("FAIL", "Candidate segments have conflicting source-bound degree IDs.")


def _group_selection_status(groups, selected, expected_wave_ids=None):
    if not isinstance(groups,list) or not groups or selected in (None,""):
        return "UNTESTABLE", "An isolated group candidate and complete candidate-set evidence are required."
    by_id={}
    for g in groups:
        if not isinstance(g,Mapping) or not g.get('group_id') or str(g.get('group_id')) in by_id:
            return "FAIL", "Group set contains malformed or duplicate group IDs."
        by_id[str(g['group_id'])]=g
    if str(selected) not in by_id: return "FAIL", "Selected isolated group ID is absent."
    measured=[]
    for gid,g in by_id.items():
        waves=g.get('wave_ids'); bounds=g.get('boundary_pivots')
        if not isinstance(waves,list) or len(waves) not in (3,5) or len(set(map(str,waves)))!=len(waves):
            return "FAIL", f"Group {gid} must contain three or five unique wave IDs."
        if not isinstance(bounds,list) or len(bounds)!=len(waves)+1:
            return "UNTESTABLE", f"Group {gid} has incomplete n+1 boundary pivots."
        if any(not isinstance(p,Mapping) or not p.get('pivot_id') or p.get('timestamp') in (None,'') or not _num(p.get('price')) or not _source_ref_ok(p.get('source_ref'), candidate_id=gid, subject_id=p.get('pivot_id')) for p in bounds):
            return "UNTESTABLE", f"Group {gid} boundary pivots require candidate-bound IDs, times, prices and evidence refs."
        times=[_timestamp_epoch(p['timestamp']) for p in bounds]
        if any(t is None for t in times): return "UNTESTABLE", f"Group {gid} has a naive or invalid timezone timestamp."
        if any(b<=a for a,b in zip(times,times[1:])): return "FAIL", f"Group {gid} boundary pivots are not strictly chronological."
        prices=[float(p['price']) for p in bounds]
        span=max(prices)-min(prices); duration=times[-1]-times[0]
        if span<=0 or duration<=0: return "FAIL", f"Group {gid} has zero/non-positive overall price span or elapsed time."
        if not _num(g.get('group_price_span')) or abs(float(g['group_price_span'])-span)>max(1e-8,span*1e-8):
            return "FAIL", f"Group {gid} caller price span conflicts with boundary-pivot-derived span."
        if not _num(g.get('group_duration_seconds')) or abs(float(g['group_duration_seconds'])-duration)>max(1e-6,duration*1e-8):
            return "FAIL", f"Group {gid} caller duration conflicts with boundary-pivot-derived elapsed time."
        measured.append({'group_id':gid,'span':span,'duration':duration})
    frontier=set()
    for x in measured:
        dominated=any(y['group_id']!=x['group_id'] and y['span']<=x['span'] and y['duration']<=x['duration'] and (y['span']<x['span'] or y['duration']<x['duration']) for y in measured)
        if not dominated: frontier.add(x['group_id'])
    g=by_id[str(selected)]; waves=g['wave_ids']
    if isinstance(expected_wave_ids,list) and expected_wave_ids and [str(x) for x in waves] != [str(x) for x in expected_wave_ids]:
        return "FAIL", "Selected group wave IDs do not exactly match the candidate's ordered legs."
    if str(selected) not in frontier:
        return "PENDING", "Selected group is Pareto-dominated; examine a least-consuming frontier group first."
    return "PASS", "Selected group is on the independently recomputed price/time Pareto frontier; no candidate is canonically selected."


def evaluate_candidate(c:Mapping[str,Any])->dict:
    obs=dict(c.get('chapter4_observations') or c.get('intermediary_observations') or {})
    out={'engine':ENGINE,'source_sha256':SOURCE_SHA256,'printed_pages':PRINTED_PAGES,'physical_pages':PHYSICAL_PAGES,
         'candidate_id':c.get('candidate_id'),'pattern_family':c.get('pattern_family') or obs.get('pattern_family'),
         'checks':[],'hard_blockers':[],'certification_holds':[],'routing':{},'structural_mutation_allowed':False,
         'certification_authority':'NONE','final_lock_grant_authority':False,'final_lock_veto_authority':False,'final_lock_permitted':False}
    labels=obs.get('structure_labels')
    family=(out['pattern_family'] or '').upper()

    # Downstream consumption of the bounded Impulse-vs-Corrective classifier.
    # The class result is structural evidence only; pattern naming remains this
    # module's responsibility and final certification remains later in the stack.
    _candidate_legs=c.get('legs') or c.get('waves') or []
    _candidate_leg_count=len(_candidate_legs) if isinstance(_candidate_legs,list) else 0
    _candidate_wave_ids=[str(x.get('wave_id')) for x in _candidate_legs
                         if isinstance(x,Mapping) and x.get('wave_id') is not None]
    neely_class=c.get('neely_impulse_corrective_classification')
    if _candidate_leg_count not in (3,5):
        _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CLASSIFICATION',True,
                        'Bounded 3/5-segment Impulse-vs-Corrective classifier is not applicable to complex candidate widths.',
                        missing=False))
    elif not isinstance(neely_class, Mapping):
        _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CLASSIFICATION',False,
                        'CH4 requires the upstream bounded structural class result for each completed 3/5-segment candidate.',
                        missing=True))
    else:
        wc=str(neely_class.get('wave_class') or '').upper()
        cert=str(neely_class.get('certification') or '').upper()
        if wc=='INDETERMINATE':
            _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CLASSIFICATION',False,
                            'Structural class is indeterminate; CH4 cannot safely route the candidate.',hold=True))
        else:
            family_class_ok=(
                (wc=='IMPULSIVE' and family=='IMPULSE') or
                (wc=='CORRECTIVE' and family in STANDARD_CORRECTIVE) or (wc=='CONCLUSIVE' and family=='TERMINAL')
            )
            _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CLASSIFICATION',family_class_ok,
                            'Candidate pattern family must agree with the upstream structural class without allowing subtype inference inside the classifier.'))
            if wc=='IMPULSIVE' and cert!='CERTIFIED':
                _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CERTIFICATION_BOUNDARY',False,
                                'Impulse class is not certification-eligible unless the upstream classifier explicitly reports CERTIFIED; missing, unknown, provisional or blocked states hold.',hold=True))
            elif wc=='CONCLUSIVE' and family=='TERMINAL' and cert not in ('SOURCE_VALIDATED','CERTIFIED'):
                _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CERTIFICATION_BOUNDARY',False,
                                'Terminal series is conclusive in Figure 4-3 and requires explicit source-validated CONCLUSIVE class evidence.',hold=True))
            elif wc=='CORRECTIVE' and cert not in ('DEFAULT_CORRECTIVE','CERTIFIED'):
                _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CERTIFICATION_BOUNDARY',False,
                                'Corrective class certification state is missing or unknown; an explicit DEFAULT_CORRECTIVE/CERTIFIED state is required.',hold=True))
            else:
                _add(out,_check('NEELY_IMPULSE_CORRECTIVE_CERTIFICATION_BOUNDARY',True,
                                'Upstream classifier certification vocabulary is explicit; this does not independently certify the pattern.'))

    groups=obs.get('isolated_groups')
    selected=obs.get('selected_group_id')
    _candidate_legs_for_group=c.get('legs') or c.get('waves') or []
    _expected_group_wave_ids=[str(x.get('wave_id')) for x in _candidate_legs_for_group if isinstance(x,Mapping) and x.get('wave_id') is not None]
    group_state,group_detail=_group_selection_status(groups,selected,_expected_group_wave_ids if len(_expected_group_wave_ids) in (3,5) else None)
    _add(out,_check('MONOWAVE_GROUP_SELECTION',group_state=='PASS',group_detail,missing=group_state=='UNTESTABLE',hold=group_state=='PENDING'))

    std=_standard_match(obs)
    non=_nonstandard_match(obs)
    matched=std or ([non] if non else [])
    declared_family=(out['pattern_family'] or '').upper()
    family_alias={"IMPULSE":"IMPULSION"}.get(declared_family,declared_family)
    family_match=(not declared_family) or (family_alias in (std or []) or family_alias in (non or []))
    _add(out,_check('STRUCTURE_SERIES_MATCH',bool(matched) and family_match,
                     'Series must match one of the Figure 4-3 Standard or Non-Standard forms exactly; arbitrary pattern families are not accepted.',
                     missing=not isinstance(labels,list) and non is None))
    if non:
        ns_ok,ns_detail=_validate_nonstandard(obs,non,obs.get('selected_group_id') or c.get('candidate_id'),_candidate_wave_ids if _candidate_wave_ids else None)
        _add(out,_check('NONSTANDARD_FOOTNOTE_CONTEXT',ns_ok,ns_detail,missing=not isinstance(obs.get('nonstandard'),Mapping) or not isinstance(obs.get('nonstandard',{}).get('connector_evidence'),list)))
    else:
        _add(out,_check('NONSTANDARD_FOOTNOTE_CONTEXT',True,'Not applicable to Standard Series.'))
    classification=obs.get('standard_or_nonstandard')
    corrective_footnote_required=bool(family in STANDARD_CORRECTIVE and isinstance(labels,list) and labels and not _registry.has_L_position(labels[-1]))
    class_ok=classification in ('STANDARD','NON-STANDARD','NONSTANDARD') and ((classification=='STANDARD' and bool(std)) or (classification in ('NON-STANDARD','NONSTANDARD') and bool(non)))
    _add(out,_check('STANDARD_NONSTANDARD_CLASS',class_ok,
                     'Explicit Standard/Non-Standard classification must agree with the matched Figure 4-3 form.',
                     missing=classification is None,hold=corrective_footnote_required and classification in ('STANDARD','FIG43_CORRECTIVE_FOOTNOTE_COMPACTION_REQUIRED')))

    position_evidence=obs.get('position_indicator_evidence')
    token_audit=_registry.validate_tokens(labels if isinstance(labels,list) else [])
    if token_audit['status']=='FAIL':
        _add(out,_check('POSITION_INDICATOR_LEGALITY',False,
                         f"Invalid source Position Indicator tokens: {token_audit['invalid_tokens']}"))
    elif matched and isinstance(position_evidence,Mapping) and position_evidence.get('labels')==labels and position_evidence.get('validation_status')=='SOURCE_BOUND' and isinstance(position_evidence.get('source_ref'),Mapping) and position_evidence['source_ref'].get('source_pdf_sha256')==_registry.SOURCE_PDF_SHA256 and position_evidence['source_ref'].get('figure')=='4-3' and position_evidence['source_ref'].get('candidate_id')==(obs.get('selected_group_id') or c.get('candidate_id')) and isinstance(position_evidence['source_ref'].get('label_source_refs'),list) and len(position_evidence['source_ref']['label_source_refs'])>=len(labels) and all(_source_ref_ok(x, candidate_id=obs.get('selected_group_id') or c.get('candidate_id')) for x in position_evidence['source_ref']['label_source_refs']) and isinstance(position_evidence['source_ref'].get('position_indicator_source_refs'),list) and len(position_evidence['source_ref']['position_indicator_source_refs'])>=len(labels) and all(_source_ref_ok(x, candidate_id=obs.get('selected_group_id') or c.get('candidate_id')) for x in position_evidence['source_ref']['position_indicator_source_refs']):
        _add(out,_check('POSITION_INDICATOR_LEGALITY',True,'All Figure 4-3 Position Indicator tokens are legal and source-bound to the pinned Bible and label/pivot sources.'))
    elif matched:
        _add(out,_check('POSITION_INDICATOR_LEGALITY',False,'A Boolean position_indicator_review flag is not evidence; exact labels and a source-bound validation record are required.',missing=True))
    else:
        _add(out,_check('POSITION_INDICATOR_LEGALITY',False,'No matched series to validate.',missing=True))

    # If Standard corrective has no final L indicator, source requires compaction to :3 and a Non-Standard grouping.
    corrective_footnote_required=bool(family in STANDARD_CORRECTIVE and isinstance(labels,list) and labels and not _registry.has_L_position(labels[-1]))
    if corrective_footnote_required:
        foot_state,foot_detail=_corrective_footnote_executable(obs.get('corrective_last_label_compaction'),labels,obs.get('selected_group_id') or c.get('candidate_id'))
        _add(out,_check('CORRECTIVE_FOOTNOTE_1_COMPACTION',foot_state=='PASS',foot_detail,
                        missing=foot_state=='UNTESTABLE',hold=foot_state=='PENDING'))
        out['routing']['corrective_footnote_1']='WAIT_CH7_COMPACTION_AND_NONSTANDARD_HANDOFF' if foot_state!='PASS' else 'NONSTANDARD_HANDOFF_READY'

    ordered_wave_ids=[str(x.get("wave_id")) for x in (_candidate_legs if isinstance(_candidate_legs,list) else []) if isinstance(x,Mapping) and x.get("wave_id") is not None]
    if not ordered_wave_ids:
        _selected_group=next((g for g in (groups or []) if isinstance(g,Mapping) and str(g.get("group_id"))==str(selected)),None)
        if isinstance(_selected_group,Mapping): ordered_wave_ids=[str(x) for x in (_selected_group.get("wave_ids") or [])]
    similarity=_similarity_evidence(obs, ordered_wave_ids if len(ordered_wave_ids) in (3,5) else None, obs.get('selected_group_id') or c.get('candidate_id'))
    out['similarity_evidence']=similarity
    price_diag=[]; time_diag=[]
    for pair in similarity.get('pairs',[]):
        if pair.get('price_ratio') is not None: price_diag.append(pair['price_pass'])
        if pair.get('time_ratio') is not None: time_diag.append(pair['time_pass'])
    _add_diagnostic(out,_check('SIMILARITY_BALANCE_PRICE',bool(price_diag) and all(price_diag),
        'Diagnostic only: price similarity is smaller/larger >= 1/3; a price failure is not a gate failure when time passes.',missing=not price_diag))
    _add_diagnostic(out,_check('SIMILARITY_BALANCE_TIME',bool(time_diag) and all(time_diag),
        'Diagnostic only: time similarity is shorter/longer >= 1/3; a time failure is not a gate failure when price passes.',missing=not time_diag))
    _add(out,_check('SIMILARITY_OR_COMBINATION_RULE',similarity['status']=='PASS',
        'Every adjacent pair must pass either the price or time one-third threshold; both dimensions failing blocks direct grouping.',
        missing=similarity['status']=='UNTESTABLE'))

    deg=obs.get('degree_assessment')
    degree_state,degree_detail=_degree_evidence_status(deg, ordered_wave_ids if ordered_wave_ids else None, obs.get('selected_group_id') or c.get('candidate_id'))
    _add(out,_check('DEGREE_COMPATIBILITY',degree_state=='PASS',degree_detail,missing=degree_state=='UNTESTABLE',hold=degree_state=='PENDING'))

    r1=obs.get('round1')
    r1_ok,r1_detail=_round1_executable(r1,selected)
    _add(out,_check('ROUND_1_ISOLATION',r1_ok,r1_detail,missing=not isinstance(r1,Mapping) or not isinstance(r1.get('groups'),list) or any(x in r1_detail.lower() for x in ('missing','requires','lacks','does not have exactly one resolved'))))

    r2=obs.get('round2')
    # Round 2 occurs only after the relevant pattern has been tested and proven.
    pattern_validation=obs.get('pattern_validation')
    round2_applicable=isinstance(pattern_validation,Mapping) and pattern_validation.get('status')=='VALIDATED'
    if isinstance(r2,Mapping) or round2_applicable:
        r2_ok,r2_detail=_round2_executable(r2,r1,selected)
        _add(out,_check('ROUND_2_COMPACTION_REASSESSMENT',r2_ok,r2_detail,missing=not isinstance(r2,Mapping) or any(x in r2_detail.lower() for x in ('requires','missing','untestable')),hold='revision or unresolved' in r2_detail.lower()))
    else:
        r2_ok=True; r2_detail='NOT_APPLICABLE_YET: Chapter 4 Round 2 follows completed Chapter 5-12 pattern validation.'
        _add_diagnostic(out,_check('ROUND_2_COMPACTION_REASSESSMENT',True,r2_detail))

    r3=obs.get('round3')
    if isinstance(r3,Mapping) and isinstance(r3.get('new_L_labels'),list) and r3.get('new_L_labels'):
        r3_ok,r3_detail=_round3_executable(r3,r1,selected,r2)
        _add(out,_check('ROUND_3_PROGRESS_LIMIT',r3_ok,r3_detail,missing='requires' in r3_detail.lower() or 'missing' in r3_detail.lower(),hold=not r3_ok and 'cannot proceed' in r3_detail.lower()))
        if not r3_ok: out['routing']['progress_limit']='WAIT_FOR_NEW_SOURCE_BOUND_L_LABEL'
    elif isinstance(r2,Mapping) and r2_ok:
        r3_ok,r3_detail=_round3_executable(r3,r1,selected,r2)
        _add(out,_check('ROUND_3_PROGRESS_LIMIT',r3_ok,r3_detail,missing=True))
        out['routing']['progress_limit']='WAIT_FOR_NEW_SOURCE_BOUND_L_LABEL'
    else:
        r3_ok=True; r3_detail='NOT_APPLICABLE_YET: Chapter 4 Round 3 follows validated Round-2 compaction.'
        _add_diagnostic(out,_check('ROUND_3_PROGRESS_LIMIT',True,r3_detail))

    # This additional compaction-origin crossing review is not a universal Chapter-4 prerequisite.
    special=obs.get('compaction_special_case')
    if not isinstance(special,Mapping):
        _add_diagnostic(out,_check('COMPACTED_PATTERN_SPECIAL_CIRCUMSTANCE',True,'NOT_APPLICABLE: optional special-circumstance diagnostic was not triggered by source-bound context.'))
    else:
        special_ok,special_detail=_special_case_executable(special,obs.get('selected_group_id') or c.get('candidate_id'))
        if special_ok and special_detail.startswith('COMPACTED_PATTERN_CROSSED'):
            special_ok=_special_retention_record_ok(special.get('retention_record'),obs.get('selected_group_id') or c.get('candidate_id'))
            if not special_ok: special_detail += '; SOURCE-BOUND BASE-STRUCTURE RETENTION RECORD REQUIRED'
        _add_diagnostic(out,_check('COMPACTED_PATTERN_SPECIAL_CIRCUMSTANCE',special_ok,special_detail,missing=not special_ok))

    det=obs.get('zigzag_detour')
    if family=='ZIGZAG' and isinstance(labels,list) and _registry.base_class(labels[-1])=='5' and _registry.has_L_position(labels[-1]):
        det_state,det_detail=_zigzag_detour(labels,det,obs.get('selected_group_id') or c.get('candidate_id'),ordered_wave_ids)
        _add(out,_check('ZIGZAG_DETOUR_TEST',det_state=='PASS',det_detail,missing=det_state=='UNTESTABLE',hold=det_state=='PENDING'))
        if det_state=='PENDING' and isinstance(det,Mapping):
            if isinstance(det.get('impulse_ch5_ch12_result'),Mapping) and det['impulse_ch5_ch12_result'].get('status')=='VALID' and det['impulse_ch5_ch12_result'].get('candidate_id')==str(obs.get('selected_group_id') or c.get('candidate_id')):
                out['routing']['reclassification']='EXTENDED_IMPULSE_CANDIDATE_TESTED_VALID; NO_CANONICAL_MUTATION'
        elif det_state=='PASS': out['routing']['retain_zigzag']='EXTENDED_IMPULSE_REJECTED_OR_NOT_ASSEMBLABLE; ZIGZAG_MAY_PROCEED_TO_CH5'
    else:
        _add(out,_check('ZIGZAG_DETOUR_TEST',True,'Not applicable unless a possible Zigzag ending in a source-legal :L5 is present.'))

    nxt=obs.get('next_stage')
    if classification=='STANDARD':
        _add(out,_check('NEXT_STAGE_ROUTING',nxt=='CH5','Standard Series routes to Chapter 5 for the pattern battery.',missing=nxt is None))
        out['routing']['next_stage']='CH5'
    elif classification in ('NON-STANDARD','NONSTANDARD'):
        advanced=obs.get('advanced_student_context') is True
        _add(out,_check('NEXT_STAGE_ROUTING',nxt=='CH8' and advanced,'Non-Standard Series routes to Chapter 8 only with the source-described advanced-user context.',hold=not advanced))
        out['routing']['next_stage']='CH8' if advanced else 'WAIT_ADVANCED_CONTEXT'
    else:
        _add(out,_check('NEXT_STAGE_ROUTING',False,'Standard/Non-Standard class required before Chapter routing.',missing=True))

    out['hard_blockers']=sorted(set(out['hard_blockers']))
    out['certification_holds']=sorted(set(out['certification_holds']))
    if out['hard_blockers']: out['status']='FAIL'
    elif out['certification_holds']: out['status']='PENDING'
    else: out['status']='PASS'
    out['final_lock_permitted']=False
    out['audit_sha256']=_sha(out)
    return out

def evaluate_candidates(candidates):
    vals=[evaluate_candidate(c) for c in candidates]
    status='FAIL' if any(x['status']=='FAIL' for x in vals) else ('PENDING' if any(x['status']=='PENDING' for x in vals) else ('PASS' if vals else 'NO_STRUCTURED_CANDIDATES'))
    return {'engine':ENGINE,'source_sha256':SOURCE_SHA256,'candidate_count':len(vals),'candidates':vals,
            'hard_blockers':sorted({b for x in vals for b in x['hard_blockers']}),
            'certification_holds':sorted({h for x in vals for h in x['certification_holds']}),
            'status':status,'final_lock_permitted':False,'certification_authority':'NONE',
            'final_lock_grant_authority':False,'final_lock_veto_authority':False,'structural_mutation_allowed':False,'topic_count':len(set(x['topic'] for c in vals for x in c['checks'])),'topic_names':sorted(set(x['topic'] for c in vals for x in c['checks'])),'emitted_check_count':sum(len(c['checks']) for c in vals)}
