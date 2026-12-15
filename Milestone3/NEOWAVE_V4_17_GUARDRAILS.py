#!/usr/bin/env python3
"""V4.17-M3-DNA-GOSPEL runtime enforcement layer.

This module is intentionally small and dependency-light. It is the fail-closed
control plane around the existing V4.14 CH3-CH12 runtime.
"""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence
import hashlib, json, sys
import pandas as pd

_THIS_DIR = str(Path(__file__).resolve().parent)
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from NEOWAVE_V4_17_M3_MASTER_DNA import (
    ARCHITECTURE_ID as DNA_ARCHITECTURE_ID, CANONICAL_IDENTITY, SDE_VERSION as DNA_SDE_VERSION,
    BRIDGE_VERSION as DNA_BRIDGE_VERSION, EXECUTION_POLICY, MASTER_EXECUTION_SEQUENCE,
    CHAPTER_SEQUENCE, STRUCTURAL_MUTATION_ALLOWED, DECISION_MAP_SOURCE, INFOGRAPHIC_ROLE,
    SDE_PROMOTION_STATE, NON_GATING_CHAPTER_GATE_NAMES, as_dict as dna_dict, validate_sequence,
)

ARCHITECTURE_ID=DNA_ARCHITECTURE_ID
CANONICAL_IDENTITY=CANONICAL_IDENTITY
SDE_VERSION=DNA_SDE_VERSION
BRIDGE_VERSION=DNA_BRIDGE_VERSION
POLICY=" / ".join(EXECUTION_POLICY)
PHASES=MASTER_EXECUTION_SEQUENCE
CHAPTERS=CHAPTER_SEQUENCE

class GuardFailure(RuntimeError): pass


def _json(x): return json.dumps(x,sort_keys=True,default=str,separators=(",",":"))
def sha256_obj(x): return hashlib.sha256(_json(x).encode()).hexdigest()


def assert_architecture(observed: Sequence[str]|None=None):
    if observed is not None:
        try:
            validate_sequence(list(observed))
        except ValueError as exc:
            raise GuardFailure(str(exc)) from exc
    return {**dna_dict(), "policy":" / ".join(EXECUTION_POLICY), "locked":True}


def completed_bar_gate(frames: Mapping[str,pd.DataFrame]):
    if not frames: raise GuardFailure("BLOCKED_NO_MARKET_DATA")
    checked={}; failures=[]
    for tf,df in frames.items():
        if df is None or getattr(df,"empty",True): failures.append(f"{tf}:EMPTY"); continue
        required={"Open","High","Low","Close"}
        if not required.issubset(set(df.columns)):
            # tolerate lowercase input only if the runtime's canonicalizer will handle it
            lower={str(c).lower() for c in df.columns}
            if not {x.lower() for x in required}.issubset(lower): failures.append(f"{tf}:OHLC_MISSING"); continue
        checked[tf]={"bars":len(df),"completed_bar_gate":"PASS"}
    if failures: raise GuardFailure("COMPLETED_BAR_GATE_FAILED:"+";".join(failures))
    return checked


def assert_sde_boundary(sde: Mapping[str,Any]):
    if not isinstance(sde, Mapping):
        raise GuardFailure("SDE_EVIDENCE_MAPPING_REQUIRED")
    if str(sde.get("engine")) != SDE_VERSION:
        raise GuardFailure("SDE_ENGINE_MISMATCH")
    if sde.get("status") != "PASS":
        raise GuardFailure("SDE_DISCOVERY_STATUS_NOT_PASS")
    if sde.get("promotion_policy") != "DISCOVERY_ONLY":
        raise GuardFailure("SDE_PROMOTION_POLICY_MISMATCH")
    if sde.get("structural_mutation_allowed") is not False:
        raise GuardFailure("SDE_STRUCTURAL_MUTATION_NOT_FALSE")
    if sde.get("price_input_contract") != "CH2_ONE_PRICE_PER_TIME_UNIT_1_0":
        raise GuardFailure("CH2_REQUIRED_INGRESS_GATE_NO_RAW_OHLC_FALLBACK")
    if sde.get("discovery_input_type") != "NATIVE_ONE_PRICE_POINT_VECTOR":
        raise GuardFailure("SDE_CH2_NATIVE_ONE_PRICE_VECTOR_REQUIRED")
    handoff = sde.get("ch2_handoff")
    if not isinstance(handoff, Mapping):
        raise GuardFailure("SDE_CH2_HANDOFF_REQUIRED")
    if handoff.get("sde_input_type") != "NATIVE_ANALYTICAL_PRICE_POINTS_NOT_SYNTHETIC_OHLC":
        raise GuardFailure("SDE_CH2_NATIVE_HANDOFF_TYPE_INVALID")
    if not isinstance(handoff.get("receipt_sha256"), str) or len(handoff.get("receipt_sha256")) != 64:
        raise GuardFailure("SDE_CH2_RECEIPT_HASH_REQUIRED")
    verification = handoff.get("verification")
    if not isinstance(verification, Mapping) or verification.get("status") != "PASS":
        raise GuardFailure("SDE_CH2_REPLAY_VERIFICATION_REQUIRED")
    if handoff.get("provider_authenticated") is not False or handoff.get("canonical_selection") is not None:
        raise GuardFailure("SDE_CH2_AUTHORITY_BOUNDARY_INVALID")
    if handoff.get("certification_authority") != "NONE" or handoff.get("final_lock_permitted") is not False:
        raise GuardFailure("SDE_CH2_CERTIFICATION_BOUNDARY_INVALID")
    if handoff.get("structural_mutation_allowed") is not False:
        raise GuardFailure("SDE_CH2_MUTATION_BOUNDARY_INVALID")
    expected = {"15M", "1H", "3H", "1D", "1W", "1M"}
    provenance_digest = handoff.get("instrument_provenance_sha256")
    provenance_record = handoff.get("instrument_provenance")
    if not isinstance(provenance_record, Mapping) or not isinstance(provenance_digest, str) or len(provenance_digest) != 64:
        raise GuardFailure("SDE_CH2_INSTRUMENT_PROVENANCE_REQUIRED")
    try:
        provenance_module_path = __import__("pathlib").Path(__file__).resolve().parent / "current_layer" / "neowave_instrument_provenance.py"
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location("neowave_instrument_provenance", provenance_module_path)
        if spec is None or spec.loader is None: raise ValueError("module_missing")
        module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
        validated = module.validate_instrument_provenance(provenance_record)
        if module.instrument_provenance_sha256(validated) != provenance_digest:
            raise ValueError("digest_mismatch")
    except Exception as exc:
        raise GuardFailure(f"SDE_CH2_INSTRUMENT_PROVENANCE_INVALID:{type(exc).__name__}:{exc}") from exc
    ledgers = sde.get("timeframes") if isinstance(sde.get("timeframes"), Mapping) else {}
    if set(ledgers) != expected:
        raise GuardFailure("SDE_CH2_EXACT_SIX_TIMEFRAME_SET_REQUIRED")
    series_hashes = handoff.get("source_series_sha256_by_timeframe")
    raw_hashes = handoff.get("source_raw_dataset_sha256_by_timeframe")
    if not isinstance(series_hashes, Mapping) or set(series_hashes) != expected:
        raise GuardFailure("SDE_CH2_SERIES_HASH_MAP_REQUIRED")
    if not isinstance(raw_hashes, Mapping) or set(raw_hashes) != expected:
        raise GuardFailure("SDE_CH2_RAW_HASH_MAP_REQUIRED")
    for timeframe, ledger in ledgers.items():
        if not isinstance(ledger, Mapping):
            raise GuardFailure(f"SDE_CH2_NATIVE_VECTOR_LEDGER_REQUIRED:{timeframe}")
        if ledger.get("discovery_input_type") != "NATIVE_ONE_PRICE_POINT_VECTOR":
            raise GuardFailure(f"SDE_CH2_NATIVE_VECTOR_LEDGER_REQUIRED:{timeframe}")
        if ledger.get("price_input_contract") != "CH2_ONE_PRICE_PER_TIME_UNIT_1_0":
            raise GuardFailure(f"SDE_CH2_LEDGER_PRICE_CONTRACT_REQUIRED:{timeframe}")
        if ledger.get("volatility_measurement_basis") != "EWMA_ABSOLUTE_ONE_PRICE_STEP_CHANGE":
            raise GuardFailure(f"SDE_CH2_ONE_PRICE_VOLATILITY_BASIS_REQUIRED:{timeframe}")
        if ledger.get("source_frame_hash_schema") != "CH2_ANALYTICAL_PRICE_SERIES_SHA256_V1":
            raise GuardFailure(f"SDE_CH2_LEDGER_SERIES_HASH_SCHEMA_REQUIRED:{timeframe}")
        if ledger.get("source_frame_sha256") != series_hashes.get(timeframe):
            raise GuardFailure(f"SDE_CH2_LEDGER_SERIES_HASH_MISMATCH:{timeframe}")
        if ledger.get("ch2_raw_dataset_sha256") != raw_hashes.get(timeframe):
            raise GuardFailure(f"SDE_CH2_LEDGER_RAW_HASH_MISMATCH:{timeframe}")
        if ledger.get("ch2_receipt_sha256") != handoff.get("receipt_sha256"):
            raise GuardFailure(f"SDE_CH2_LEDGER_RECEIPT_MISMATCH:{timeframe}")
        if ledger.get("instrument_provenance_sha256") != provenance_digest:
            raise GuardFailure(f"SDE_CH2_LEDGER_INSTRUMENT_PROVENANCE_MISMATCH:{timeframe}")
    for c in sde.get("candidates", []):
        if c.get("promotion_state") != "DISCOVERED_NOT_PROMOTED":
            raise GuardFailure("SDE_PREMATURE_PROMOTION")
        if c.get("canonical_promotion_allowed") is not False:
            raise GuardFailure("SDE_CANONICAL_PROMOTION_ENABLED")
    return True


def mutation_guard(before: Mapping[str,Any], after: Mapping[str,Any]):
    if dict(before)!=dict(after): raise GuardFailure("SUPPORTING_OR_RUNTIME_CALLER_STRUCTURAL_MUTATION")


def chapter_gate(result: Mapping[str,Any]):
    order=result.get("chapter_execution_order") or result.get("chapter_execution",{}).get("order")
    if list(order or []) != [f"CH{i}" for i in range(3,13)] and list(order or []) != [
        "CH3_PRELIMINARY_ANALYSIS","CH4_INTERMEDIARY_OBSERVATIONS","CH5_CENTRAL_CONSIDERATIONS","CH6_POST_CONSTRUCTIVE_LOGIC","CH7_CONCLUSIONS","CH8_COMPLEX_CONSTRUCTION","CH9_BASIC_NEELY_EXTENSIONS","CH10_ADVANCED_LOGIC_RULES","CH11_ADVANCED_PROGRESS_LABELS","CH12_SOURCE_TIGHTENING"]:
        raise GuardFailure("CH3_CH12_ORDER_MISMATCH")
    fam=result.get("families",{})
    hard=fam.get("hard_gates",{}) or {}
    non_gating=set(NON_GATING_CHAPTER_GATE_NAMES)
    # Ignore CH7 and CH11 status in new and legacy hard-gate maps. CH7 structural
    # evidence and CH11 progress-label diagnostics cannot grant or veto final lock.
    failures=[k for k,v in hard.items()
              if k.startswith("CH") and k not in non_gating and str(v).upper() != "PASS"]
    chapter_execution = fam.get("chapter_execution") or {}
    reported_failures = chapter_execution.get("gate_failures")
    if isinstance(reported_failures, list):
        active_reported_failures = [x for x in reported_failures if x not in non_gating]
        if active_reported_failures:
            failures.extend(str(x) for x in active_reported_failures)
        elif chapter_execution.get("all_gates_passed") is not True:
            # A legacy execution summary may have counted non-gating chapters as gates.
            # Their failures are discarded; an empty/missing failure ledger is not.
            if not reported_failures:
                failures.append("CHAPTER_EXECUTION_NOT_EXPLICITLY_COMPLETE")
        if (chapter_execution.get("finalization_prerequisite") != "PASS"
                and (not reported_failures or active_reported_failures)):
            failures.append("CHAPTER_EXECUTION_NOT_EXPLICITLY_COMPLETE")
    elif (chapter_execution.get("all_gates_passed") is not True
          or chapter_execution.get("finalization_prerequisite") != "PASS"):
        failures.append("CHAPTER_EXECUTION_NOT_EXPLICITLY_COMPLETE")
    ch12 = fam.get("chapter12_source_tightening") or {}
    if ch12.get("status") != "PASS" or ch12.get("final_lock_permitted") is not True:
        failures.append("CH12_SOURCE_TIGHTENING_NOT_PASS")
    if failures: raise GuardFailure("CHAPTER_GATE_FAILURE:"+",".join(sorted(set(failures))))
    return True


def finalization_guard(result: Mapping[str,Any]):
    f=result.get("finalization") or result.get("families",{}).get("finalization") or {}
    if f.get("status")!="PASS": raise GuardFailure("FINALIZATION_BLOCKED")
    required = f.get("required_gate_sequence") or []
    if required and list(required) != list(PHASES[3:22]):
        raise GuardFailure("FINALIZATION_GATE_SEQUENCE_MISMATCH")
    if not f.get("finalized_levels_permitted",False): raise GuardFailure("FINALIZED_LEVELS_NOT_PERMITTED")
    return f


def level_lock(result: Mapping[str,Any]):
    """Lock only explicitly finalized canonical levels after all gates pass.

    Never scrape generic structural keys for target/entry/invalidation values:
    supporting metrics and provisional operands are not lockable levels.
    """
    f=finalization_guard(result)
    if not f.get("finalized_levels_permitted", False):
        raise GuardFailure("FINALIZED_LEVELS_NOT_PERMITTED")
    struct=result.get("families",{}).get("structural") or result.get("structural") or {}
    candidates=[]
    for key in ("finalized_structural_levels", "finalized_levels"):
        value=struct.get(key) if isinstance(struct, Mapping) else None
        if isinstance(value, Mapping): candidates.append(value)
    lsm=struct.get("level_state_machine") if isinstance(struct, Mapping) else None
    if isinstance(lsm, Mapping) and isinstance(lsm.get("levels"), Mapping):
        state=str(lsm.get("current_state") or lsm.get("state") or "").upper()
        if state in {"FINALIZED", "CERTIFIED", "LOCK_READY", "LOCKED"}: candidates.append(lsm.get("levels"))
    levels={}
    for source in candidates:
        for k,v in source.items():
            if isinstance(v,(int,float)) and v==v:
                levels[k]=v
    if not levels:
        raise GuardFailure("LEVEL_LOCK_MISSING_CANONICAL_FINALIZED_LEVELS")
    lock={"lock_status":"LOCKED","source":"CANONICAL_FINALIZED_LEVELS_ONLY","levels":deepcopy(levels),"sha256":sha256_obj(levels)}
    return lock

def decision_map_guard(lock: Mapping[str,Any], decision_map: Mapping[str,Any]|None=None):
    if lock.get("lock_status")!="LOCKED": raise GuardFailure("DECISION_MAP_WITHOUT_LEVEL_LOCK")
    if decision_map:
        source=decision_map.get("source_levels") or decision_map.get("levels") or {}
        if source and source!=lock.get("levels"): raise GuardFailure("DECISION_MAP_LEVEL_SUBSTITUTION")
    return True


def infographic_guard(payload: Mapping[str,Any], rendered_payload: Mapping[str,Any]|None=None):
    if payload.get("renderer_role") not in {None,"COMPOSITION_ONLY"}: raise GuardFailure("INFOGRAPHIC_RENDERER_NOT_COMPOSITION_ONLY")
    if payload.get("structural_mutation_allowed") is not False: raise GuardFailure("INFOGRAPHIC_STRUCTURAL_MUTATION_ENABLED")
    governed=(payload.get("families") or {}).get("governed_targets") if isinstance(payload.get("families"),Mapping) else payload.get("governed_targets")
    if isinstance(governed,Mapping):
        for target in governed.get("targets") or []:
            if target.get("target_state") in {"TARGET_CALCULATED","TARGET_ACTIVE","TARGET_CONFIRMED","TARGET_LOCKED"} and target.get("provenance_complete") is not True:
                raise GuardFailure("INFOGRAPHIC_UNPROVEN_GOVERNED_TARGET")
    if rendered_payload is not None and sha256_obj(payload)!=sha256_obj(rendered_payload): raise GuardFailure("INFOGRAPHIC_PAYLOAD_MUTATED")
    return True


def delta_guard(prior_lock_id: str|None, new_lock_id: str|None, delta: Any):
    if prior_lock_id and not delta: raise GuardFailure("PRIOR_LOCK_PRESENT_BUT_DELTA_MISSING")
    if isinstance(delta,Mapping):
        if delta.get("history_immutable") is False: raise GuardFailure("DELTA_HISTORY_MUTATION_FORBIDDEN")
        for change in delta.get("changes") or []:
            if isinstance(change,Mapping) and change.get("field") in {"governed.formation","governed.current_wave","governed.wave_state"} and change.get("before")==change.get("after"):
                raise GuardFailure("DELTA_IDENTITY_CHANGE_NOT_EFFECTIVE")
    return {"prior_lock_id":prior_lock_id,"new_lock_id":new_lock_id,"delta_present":bool(delta),"history_immutable":True}


def build_audit(**kwargs):
    structural_identity=kwargs.get("structural_identity") or {}
    if structural_identity and str(structural_identity.get("identity") or "") not in {"IMPULSE","CORRECTION","AMBIGUOUS"}:
        raise GuardFailure("AUDIT_INVALID_STRUCTURAL_IDENTITY")
    lineage=kwargs.get("lineage") or {}
    required=("user_visible_formation","chapter_evidence","canonical_monowaves","canonical_endpoints","completed_bars","data_manifest")
    if lineage and any(k not in lineage for k in required): raise GuardFailure("AUDIT_LINEAGE_INCOMPLETE")
    body={"architecture_id":ARCHITECTURE_ID,"sde_version":SDE_VERSION,"bridge_version":BRIDGE_VERSION,"policy":POLICY,"phase_sequence":list(PHASES),"guards":kwargs,"audit_contract":"FULL_STRUCTURAL_LINEAGE_V1"}
    body["audit_sha256"]=sha256_obj(body)
    return body
