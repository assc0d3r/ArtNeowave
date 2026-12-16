"""CH3 -> CH4 source-bound timeframe bridge; candidate-only and non-mutating."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any, Mapping

ENGINE = "CH4-CH3-HANDOFF-BRIDGE-1.5-GROUP-IDENTITY-BOUND-ROUND1-AND-ISOLATED-GROUPS"


def _sha(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()



def _evidence_ref(raw: Any, candidate_id: str, source_sha256: str, path: str, record_id: str):
    if raw in (None, '', {}, []):
        return None
    if isinstance(raw, Mapping) and raw.get('schema') == 'NEOWAVE_CH4_EVIDENCE_REF_V1':
        return dict(raw)
    return {
        'schema':'NEOWAVE_CH4_EVIDENCE_REF_V1', 'candidate_id':str(candidate_id),
        'record_id':str(record_id or path), 'source_sha256':str(source_sha256),
        'evidence_sha256':_sha(raw), 'upstream_reference':raw,
        'locator':{'kind':'CH3_RECURSIVE_OUTPUT','path':str(path)},
        'assurance':'CONTENT_BOUND_SHA256_ONLY_NOT_PROVIDER_AUTHENTICATED'
    }


def _bind_refs(value: Any, candidate_id: str, source_sha256: str, path: str='root', record_id: str=''):
    if isinstance(value, list):
        return [_bind_refs(v,candidate_id,source_sha256,f'{path}[{i}]',str(i)) for i,v in enumerate(value)]
    if not isinstance(value, Mapping): return value
    out={}
    for key, val in value.items():
        next_path=f'{path}.{key}'
        if key == 'isolated_groups' and isinstance(val, list):
            # CH4 validates each isolated group's boundary refs against that
            # group's own group_id. Binding every group to the selected parent
            # candidate made all competing groups except one untestable.
            out[key] = [
                _bind_refs(group, str(group.get('group_id') or candidate_id), source_sha256,
                           f'{next_path}[{i}]', str(group.get('group_id') or i))
                if isinstance(group, Mapping) else _bind_refs(group, candidate_id, source_sha256,
                           f'{next_path}[{i}]', str(i))
                for i, group in enumerate(val)
            ]
        elif key == 'round1' and isinstance(val, Mapping):
            round1 = {}
            for rkey, rval in val.items():
                rpath = f'{next_path}.{rkey}'
                if rkey == 'groups' and isinstance(rval, list):
                    # The Round-1 contract requires each group's n+1 boundary
                    # evidence to be group-identity-bound, while the complete
                    # monowave label ledger remains bound to the selected CH4
                    # candidate below.
                    round1[rkey] = [
                        _bind_refs(group, str(group.get('group_id') or candidate_id), source_sha256,
                                   f'{rpath}[{i}]', str(group.get('group_id') or i))
                        if isinstance(group, Mapping) else _bind_refs(group, candidate_id, source_sha256,
                                   f'{rpath}[{i}]', str(i))
                        for i, group in enumerate(rval)
                    ]
                else:
                    round1[rkey] = _bind_refs(rval, candidate_id, source_sha256, rpath, record_id)
            out[key] = round1
        elif key in ('source_ref','label_source_ref','position_indicator_source_ref','retracement_source_ref','missing_wave_source_ref','applicability_source_ref'):
            # Composite Figure-4-3 citation carries its own Bible locator; bind its child per-label refs.
            if key=='source_ref' and isinstance(val,Mapping) and 'source_pdf_sha256' in val and 'figure' in val:
                composite = {}
                for k, v in val.items():
                    if k in ('label_source_refs', 'position_indicator_source_refs') and isinstance(v, list):
                        composite[k] = [
                            _evidence_ref(item, candidate_id, source_sha256,
                                          f'{next_path}.{k}[{i}]',
                                          str(item.get('wave_id') or item.get('record_id') or f'{k}:{i}') if isinstance(item, Mapping) else f'{k}:{i}')
                            for i, item in enumerate(v)
                        ]
                    else:
                        composite[k] = _bind_refs(v,candidate_id,source_sha256,f'{next_path}.{k}',str(k))
                out[key] = composite
            else:
                subject=(value.get('pivot_id') or value.get('wave_id') or value.get('marking_id') or value.get('chapter') or value.get('connector_wave_id') or record_id or key)
                out[key]=_evidence_ref(val,candidate_id,source_sha256,next_path,str(subject))
        elif key.endswith('_source_refs') and isinstance(val,list):
            out[key]=[_evidence_ref(v,candidate_id,source_sha256,f'{next_path}[{i}]',str(value.get('wave_id') or f'{key}:{i}')) for i,v in enumerate(val)]
        else:
            out[key]=_bind_refs(val,candidate_id,source_sha256,next_path,record_id)
    return out

def _candidate_records(payload: Mapping[str, Any]):
    # Yield every supplied branch, including malformed values, so callers can
    # record rejections instead of silently erasing them.
    for origin, key in (("DOTTED_BASE_HANDOFF", "chapter4_grouping_handoff"),
                        ("STANDARD_SERIES_SCAN", "chapter4_standard_series_scan")):
        source = payload.get(key)
        if not isinstance(source, Mapping):
            yield origin, {"_bridge_invalid_branch": True,
                           "_bridge_status": "CH3_CH4_HANDOFF_BRANCH_MISSING_OR_MALFORMED",
                           "_bridge_key": key}, source
            continue
        candidates = source.get("candidates")
        if candidates is None:
            yield origin, {"_bridge_invalid_branch":True,"_bridge_status":"CH3_CH4_HANDOFF_CANDIDATE_LIST_MISSING"}, source
            continue
        if isinstance(candidates, Mapping):
            rows = [candidates]
        elif isinstance(candidates, (list, tuple)):
            rows = list(candidates)
        else:
            rows = [candidates]
        for raw in rows:
            yield origin, raw, source


def _select_candidate_evidence(value: Any, candidate_id: str):
    """Select exactly the evidence record bound to this candidate; no global flag reuse."""
    if isinstance(value, Mapping) and value.get("candidate_id") == candidate_id:
        return value
    if isinstance(value, Mapping) and isinstance(value.get("records"), list):
        matches = [x for x in value["records"] if isinstance(x, Mapping) and x.get("candidate_id") == candidate_id]
        return matches[0] if len(matches) == 1 else None
    return None


def _select_round2_evidence(value: Any, candidate_id: str):
    """Retain the complete Round-1 group record set while binding this candidate."""
    if not isinstance(value, Mapping): return None
    records=value.get("group_compaction_records", value.get("compaction_records", value.get("records")))
    if isinstance(records,list):
        matches=[x for x in records if isinstance(x,Mapping) and str(x.get("candidate_id"))==str(candidate_id)]
        if len(matches)!=1: return None
        selected=dict(matches[0]); selected["group_compaction_records"]=records
        return selected
    if str(value.get("candidate_id") or "")==str(candidate_id): return dict(value)
    return None


def build_evaluator_candidates(chapter3_outputs: Mapping[str, Any]):
    if not isinstance(chapter3_outputs, Mapping):
        return {"engine": ENGINE, "status": "INVALID_INPUT", "candidate_count": 0,
                "candidates": [], "timeframes": {}, "rejected": [],
                "canonical_selection": "NONE", "structural_mutation_allowed": False}
    out, by_tf, rejected = [], {}, []
    for timeframe, payload in sorted(chapter3_outputs.items(), key=lambda x: str(x[0])):
        if not isinstance(payload, Mapping):
            rejected.append({"timeframe": str(timeframe), "status": "INVALID_TIMEFRAME_PAYLOAD"})
            continue
        handoff = payload.get("chapter4_grouping_handoff")
        scan = payload.get("chapter4_standard_series_scan")
        if not isinstance(handoff, Mapping):
            rejected.append({'timeframe':str(timeframe),'branch':'chapter4_grouping_handoff','status':'CH3_CH4_HANDOFF_BRANCH_MISSING_OR_MALFORMED','value_sha256':_sha(handoff)})
        if not isinstance(scan, Mapping):
            rejected.append({'timeframe':str(timeframe),'branch':'chapter4_standard_series_scan','status':'CH3_CH4_HANDOFF_BRANCH_MISSING_OR_MALFORMED','value_sha256':_sha(scan)})
        if not isinstance(handoff, Mapping) and not isinstance(scan, Mapping):
            rejected.append({"timeframe": str(timeframe), "status": "CH3_CH4_HANDOFF_MISSING"})
            continue
        rows, seen = [], {}
        sources = {"dotted": handoff, "standard_scan": scan}
        source_hash = _sha(sources)
        raw_candidates=list(_candidate_records(payload))
        round1_groups=[]
        group_seen={}
        invalid_raw_indices=set()
        for raw_index,(group_origin,group_raw,group_source) in enumerate(raw_candidates):
            if not isinstance(group_raw, Mapping):
                rejected.append({"timeframe":str(timeframe),"origin":group_origin,"input_index":raw_index,
                                 "status":"INVALID_HANDOFF_CANDIDATE_NOT_OBJECT","candidate_type":type(group_raw).__name__,
                                 "candidate_sha256":_sha(group_raw)})
                continue
            if group_raw.get("_bridge_invalid_branch") is True:
                rejected.append({"timeframe":str(timeframe),"origin":group_origin,"input_index":raw_index,
                                 "status":group_raw.get("_bridge_status","CH3_CH4_HANDOFF_BRANCH_INVALID"),
                                 "branch_key":group_raw.get("_bridge_key")})
                continue
            group_id=str(group_raw.get("candidate_id") or "")
            group_waves=list(group_raw.get("wave_ids") or [])
            group_labels=list(group_raw.get("observed_group_labels") or [])
            if not group_id or len(group_waves)!=len(group_labels) or len(group_labels) not in (3,5):
                rejected.append({'timeframe':str(timeframe),'origin':group_origin,'input_index':raw_index,'candidate_id':group_id,'status':'INVALID_ROUND1_GROUP_SCHEMA_RETAINED'})
                continue
            group_identity=(group_id,tuple(map(str,group_waves)),tuple(map(str,group_labels)),str(group_raw.get("structure_series_id") or group_raw.get("structure_series_name") or ""))
            group_boundaries=list(group_raw.get("boundary_pivots") or [])
            group_subs=list(group_raw.get("base_structure_substitutions") or [])
            group_compacted=[x.get("index") for x in group_subs if isinstance(x,Mapping) and ("DOTTED" in str(x.get("interpretation")) or "COMPACTED" in str(x.get("interpretation")))]
            boundary_map=[]
            for i,wid in enumerate(group_waves):
                left=group_boundaries[i] if i<len(group_boundaries) else {}
                right=group_boundaries[i+1] if i+1<len(group_boundaries) else {}
                boundary_map.append({"wave_id":wid,"start_pivot_id":left.get("pivot_id") if isinstance(left,Mapping) else None,
                                     "end_pivot_id":right.get("pivot_id") if isinstance(right,Mapping) else None})
            group_row={"group_id":group_id,"source_candidate_id":group_id,"source_timeframe":str(timeframe),"source_handoff_sha256":source_hash,
                "wave_ids":group_waves,"structure_labels":group_labels,
                "compacted_label_indices":group_compacted,"boundary_pivots":group_boundaries,"wave_boundary_map":boundary_map,
                "pareto_priority":group_raw.get("test_priority"),"group_price_span":group_raw.get("group_price_span"),
                "group_duration_seconds":group_raw.get("group_duration_seconds"),"series_name":group_raw.get("structure_series_name"),
                "source_origins":[group_origin]}
            if group_identity in group_seen:
                existing=group_seen[group_identity]
                existing["source_origins"].append(group_origin)
                # Use whichever duplicate has more complete boundary/priority evidence; this is same wave IDs + same series identity.
                score=lambda x:(sum(1 for q in x.get("boundary_pivots",[]) if isinstance(q,Mapping) and q.get("pivot_id") and q.get("source_ref")),
                                1 if x.get("group_price_span") is not None and x.get("group_duration_seconds") is not None else 0)
                if score(group_row)>score(existing):
                    group_row["group_id"]=existing["group_id"]
                    group_row["source_origins"]=existing["source_origins"]
                    existing.update(group_row)
            else:
                group_seen[group_identity]=group_row
                round1_groups.append(group_row)
        label_ledger = (scan.get("monowave_label_ledger") if isinstance(scan,Mapping) else None) or payload.get("chapter4_round1_monowave_ledger")
        analysis_window_ids = (scan.get("analysis_window_wave_ids") if isinstance(scan,Mapping) else None) or payload.get("chapter4_round1_analysis_window_wave_ids")
        label_ledger = list(label_ledger or [])
        analysis_window_ids = list(analysis_window_ids or [])
        ledger_by_id={str(x.get("wave_id")):x for x in label_ledger if isinstance(x,Mapping) and x.get("wave_id") is not None}
        for raw_index,(origin, raw, source_payload) in enumerate(raw_candidates):
            if not isinstance(raw, Mapping) or raw_index in invalid_raw_indices:
                continue  # already retained in the rejection ledger during Round-1 scan
            labels = list(raw.get("observed_group_labels") or [])
            wave_ids = list(raw.get("wave_ids") or [])
            source_candidate_id = str(raw.get("candidate_id") or "")
            if not source_candidate_id or len(labels) not in (3, 5) or len(wave_ids) != len(labels):
                rejected.append({"timeframe": str(timeframe), "candidate_id": source_candidate_id,
                                 "origin": origin, "status": "INVALID_HANDOFF_CANDIDATE_SCHEMA"})
                continue
            series_id = str(raw.get("structure_series_id") or raw.get("structure_series_name") or "")
            identity = (source_candidate_id, tuple(map(str, wave_ids)), tuple(map(str, labels)), series_id)
            if identity in seen:
                existing = seen[identity]
                existing["ch3_handoff_provenance"].setdefault("evidence_origins", []).append(origin)
                existing["ch3_handoff_provenance"].setdefault("source_candidate_ids", []).append(source_candidate_id)
                existing["ch3_handoff_provenance"].setdefault("source_candidate_sha256s", []).append(_sha(raw))
                existing.setdefault("ch4_source_candidate_evidence_envelopes", []).append({
                    "schema": "CH4_SOURCE_CANDIDATE_EVIDENCE_ENVELOPE_V1", "timeframe": str(timeframe),
                    "origin": origin, "candidate": deepcopy(dict(raw)), "candidate_sha256": _sha(raw)})
                richer_segments = list(raw.get("wave_segments") or [])
                if not existing.get("legs") and len(richer_segments) == len(wave_ids):
                    existing["legs"] = [dict(seg, structure_label=labels[i]) for i,seg in enumerate(richer_segments) if isinstance(seg,Mapping)]
                continue
            similarity = []
            for row in raw.get("adjacent_similarity_audit") or []:
                if not isinstance(row, Mapping):
                    continue
                similarity.append({
                    "left_wave_id": row.get("left_wave_id"),
                    "right_wave_id": row.get("right_wave_id"),
                    "price_ratio": row.get("price_ratio_smaller_over_larger"),
                    "time_ratio": row.get("time_ratio_smaller_over_larger"),
                    "left_price_span": row.get("left_price_span"),
                    "right_price_span": row.get("right_price_span"),
                    "left_duration_seconds": row.get("left_duration_seconds"),
                    "right_duration_seconds": row.get("right_duration_seconds"),
                    "left_measurement_source_refs": row.get("left_measurement_source_refs"),
                    "right_measurement_source_refs": row.get("right_measurement_source_refs"),
                    "direct_combination_requested": True,
                })
            boundary_pivots = list(raw.get("boundary_pivots") or [])
            substitutions = list(raw.get("base_structure_substitutions") or [])
            compacted_indices = [x.get("index") for x in substitutions if isinstance(x, Mapping)
                                 and ("DOTTED" in str(x.get("interpretation")) or "COMPACTED" in str(x.get("interpretation")))]
            label_source_refs=[ledger_by_id.get(str(wid),{}).get("label_source_ref") for wid in wave_ids]
            position_source_refs=[ledger_by_id.get(str(wid),{}).get("position_indicator_source_ref") for wid in wave_ids]
            label_ledger_complete=(len(label_source_refs)==len(labels) and all(x not in (None,"") for x in label_source_refs)
                                   and len(position_source_refs)==len(labels) and all(x not in (None,"") for x in position_source_refs))
            position_evidence = {
                "labels": labels,
                "validation_status": "SOURCE_BOUND" if raw.get("evidence_completeness") == "COMPLETE" and label_ledger_complete else "UNVERIFIED",
                "source_ref": {
                    "source_pdf_sha256": (source_payload.get("source_locators") or {}).get("source_pdf_sha256"),
                    "figure": "4-3", "candidate_id": source_candidate_id,
                    "label_source_refs": label_source_refs,
                    "position_indicator_source_refs": position_source_refs,
                },
            }
            group = next((x for x in round1_groups if str(x.get("group_id"))==source_candidate_id), {
                "group_id":source_candidate_id,"wave_ids":wave_ids,"boundary_pivots":boundary_pivots,
                "pareto_priority":raw.get("test_priority"),"group_price_span":raw.get("group_price_span"),"group_duration_seconds":raw.get("group_duration_seconds")})
            round1 = {"analysis_window_wave_ids":analysis_window_ids,"labelled_monowaves":label_ledger,
                      "groups":round1_groups}
            round2 = _select_round2_evidence(payload.get("chapter4_round2_evidence"), source_candidate_id)
            round3 = _select_candidate_evidence(payload.get("chapter4_round3_evidence"), source_candidate_id)
            special = _select_candidate_evidence(payload.get("compaction_special_case_evidence"), source_candidate_id)
            detour = _select_candidate_evidence(payload.get("zigzag_detour_evidence"), source_candidate_id)
            classification = str(raw.get("structure_series_name") or "")
            final_label = str(labels[-1]).replace(":", "") if labels else ""
            corrective_family = classification.upper() in {"ZIGZAG", "FLAT", "TRIANGLE"}
            standard_class = "FIG43_CORRECTIVE_FOOTNOTE_COMPACTION_REQUIRED" if corrective_family and not (final_label.startswith("L") or final_label.startswith("sL")) else "STANDARD"
            observations = {
                "structure_labels": labels,
                "compacted_label_indices": compacted_indices,
                "isolated_groups": round1_groups,
                "selected_group_id": source_candidate_id,
                "position_indicator_evidence": position_evidence,
                "similarity_pairs": similarity,
                "degree_assessment": _select_candidate_evidence(payload.get("chapter4_degree_evidence"), source_candidate_id),
                "round1": round1,
                "round2": round2,
                "round3": round3,
                "compaction_special_case": special,
                "corrective_last_label_compaction": _select_candidate_evidence(payload.get("corrective_last_label_compaction_evidence"), source_candidate_id),
                "nonstandard": _select_candidate_evidence(payload.get("nonstandard_footnote_evidence"), source_candidate_id),
                "zigzag_detour": detour,
                "standard_or_nonstandard": standard_class,
                "next_stage": "CH5",
                "advanced_student_context": payload.get("advanced_student_context") is True,
            }
            segments = list(raw.get("wave_segments") or [])
            legs = [dict(segment, structure_label=labels[i]) for i, segment in enumerate(segments)
                    if isinstance(segment, Mapping)] if len(segments) == len(wave_ids) else []
            family = {"IMPULSION": "IMPULSE"}.get(classification, classification)
            record = {
                "candidate_id": f"{timeframe}::{source_candidate_id}",
                "pattern_family": family,
                "legs": legs,
                "chapter4_observations": observations,
                "ch4_source_candidate_evidence_envelopes": [{
                    "schema": "CH4_SOURCE_CANDIDATE_EVIDENCE_ENVELOPE_V1", "timeframe": str(timeframe),
                    "origin": origin, "candidate": deepcopy(dict(raw)), "candidate_sha256": _sha(raw)}],
                "ch3_handoff_provenance": {
                    "timeframe": str(timeframe), "origin": origin,
                    "source_case_interpretation": raw.get("source_case_interpretation"),
                    "source_wave_ids": wave_ids, "source_candidate_id": source_candidate_id,
                    "source_candidate_sha256s": [_sha(raw)],
                    "source_handoff_sha256": source_hash,
                    "prepared_input_sha256": payload.get("prepared_input_sha256"),
                    "chronology_and_pivot_integrity": raw.get("chronology_and_pivot_integrity"),
                    "evidence_completeness": raw.get("evidence_completeness"),
                    "authority": source_payload.get("authority"),
                    "evidence_origins": [origin],
                },
            }
            seen[identity] = record
            record['chapter4_observations'] = _bind_refs(record['chapter4_observations'], source_candidate_id, source_hash, 'chapter4_observations')
            # isolated_groups and Round-1 group boundaries were bound per group_id above.
            record['ch3_handoff_provenance']['evidence_assurance'] = 'CONTENT_BOUND_SHA256_ONLY_NOT_PROVIDER_AUTHENTICATED'
            rows.append(record)
            out.append(record)
        by_tf[str(timeframe)] = {
            "status": "HANDOFFS_RECONCILED", "candidate_count": len(rows),
            "candidate_ids": [x["candidate_id"] for x in rows], "source_handoff_sha256": source_hash,
        }
    return {
        "engine": ENGINE, "status": "CANDIDATES_BUILT" if out else "NO_CH3_HANDOFF_CANDIDATES",
        "candidate_count": len(out), "candidates": out, "timeframes": by_tf, "rejected": rejected,
        "canonical_selection": "NONE", "structural_mutation_allowed": False,
        "certification_authority": "NONE",
    }
