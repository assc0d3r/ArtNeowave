#!/usr/bin/env python3
from __future__ import annotations
from copy import deepcopy
from typing import Any, Dict, Mapping, Sequence
from pathlib import Path
import hashlib, json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / 'current_layer'))
import current_neowave_extensions_engine as current_engine
from structural_firewall import run_current_layer_isolated
from core_engine_manifest import assert_complete
from structured_logging import get_structured_logger, log_event
from institutional_equity_research_os_v2 import run_ier_v2

VERSION='4.17-M3-SDE-DNA-GOSPEL-GUARDED'
CH2_PATH=Path(__file__).resolve().parent/'current_layer'/'neowave_ch2_price_series_contract.py'
from NEOWAVE_V4_17_GUARDRAILS import (ARCHITECTURE_ID, PHASES, POLICY, CHAPTERS, GuardFailure, assert_architecture, completed_bar_gate, assert_sde_boundary, mutation_guard, chapter_gate, finalization_guard, level_lock, decision_map_guard, infographic_guard, delta_guard, build_audit, sha256_obj)
from NEOWAVE_SDE_1_1_ADAPTIVE_MONOWAVE import discover_analytical_series as sde_discover_analytical
MASTER_EXECUTION_ARCHITECTURE_ID=ARCHITECTURE_ID
MASTER_EXECUTION_ARCHITECTURE=list(PHASES)
CHAPTER_SEQUENCE=list(CHAPTERS)
MASTER_ORDER=list(CHAPTERS)
EXECUTION_ORDER=list(PHASES)

LOGGER=get_structured_logger('neowave.controller')
MASTER_ORDER=[f'CH{i}' for i in range(3,13)]


def _runtime_reuse_freeze(value: Any) -> Any:
    """Canonicalize the exact core inputs, including pandas frames, for reuse binding."""
    if isinstance(value, Mapping):
        return {str(k): _runtime_reuse_freeze(v) for k, v in sorted(value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, (list, tuple)):
        return [_runtime_reuse_freeze(v) for v in value]
    # Avoid importing pandas during controller bootstrap unless a dataframe arrives.
    if value is not None and value.__class__.__name__ == "DataFrame" and hasattr(value, "to_dict"):
        return {
            "__type__": "pandas.DataFrame",
            "columns": [str(c) for c in value.columns],
            "records": value.astype(object).where(value.notna(), None).to_dict(orient="records"),
        }
    if hasattr(value, "item") and callable(getattr(value, "item", None)):
        try:
            return value.item()
        except Exception:
            pass
    return value


def runtime_inputs_sha256(runtime_inputs: Mapping[str, Any]) -> str:
    frozen = _runtime_reuse_freeze(runtime_inputs)
    raw = json.dumps(frozen, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify_persisted_ch2_ingress(runtime_inputs: Mapping[str, Any], sde_discovery: Mapping[str, Any]) -> dict:
    """Reload and replay the six persisted CH2 raw/series artifacts at V4.17 reuse."""
    artifact_directory = runtime_inputs.get("ch2_artifact_directory")
    expected_receipt_sha256 = runtime_inputs.get("ch2_build_receipt_sha256")
    if not isinstance(artifact_directory, str) or not artifact_directory.strip():
        raise GuardFailure("CH2_REQUIRED_INGRESS_ARTIFACT_DIRECTORY_MISSING")
    if not isinstance(expected_receipt_sha256, str) or len(expected_receipt_sha256) != 64:
        raise GuardFailure("CH2_REQUIRED_INGRESS_RECEIPT_IDENTITY_MISSING")
    base = Path(artifact_directory).resolve()
    if not base.is_dir():
        raise GuardFailure("CH2_REQUIRED_INGRESS_ARTIFACT_DIRECTORY_NOT_FOUND")
    required_timeframes = ("15M", "1H", "3H", "1D", "1W", "1M")
    try:
        raw = {tf: json.loads((base / f"RAW_OHLC_DATASET_{tf}.json").read_text(encoding="utf-8"))
               for tf in required_timeframes}
        series = {tf: json.loads((base / f"ANALYTICAL_PRICE_SERIES_{tf}.json").read_text(encoding="utf-8"))
                  for tf in required_timeframes}
        receipt = json.loads((base / "BUILD_RECEIPT.json").read_text(encoding="utf-8"))
        ch2_path = CH2_PATH
        spec = __import__("importlib.util", fromlist=["spec_from_file_location"]).spec_from_file_location(
            "neowave_controller_persisted_ch2", ch2_path)
        if spec is None or spec.loader is None:
            raise GuardFailure("CH2_CONTRACT_MODULE_UNAVAILABLE")
        ch2_mod = __import__("importlib.util", fromlist=["module_from_spec"]).module_from_spec(spec)
        sys.modules[spec.name] = ch2_mod
        spec.loader.exec_module(ch2_mod)
        bundle = {"raw_datasets": raw, "analytical_series": series, "receipt": receipt}
        verification = ch2_mod.verify_ch2_contract(bundle)
    except GuardFailure:
        raise
    except Exception as exc:
        raise GuardFailure(f"CH2_REQUIRED_INGRESS_ARTIFACT_RELOAD_FAILED:{type(exc).__name__}:{exc}") from exc
    if verification.get("status") != "PASS":
        raise GuardFailure("CH2_REQUIRED_INGRESS_REPLAY_FAILED:" + ";".join(verification.get("errors") or []))
    if receipt.get("receipt_sha256") != expected_receipt_sha256:
        raise GuardFailure("CH2_REQUIRED_INGRESS_RECEIPT_IDENTITY_MISMATCH")
    handoff = sde_discovery.get("ch2_handoff") if isinstance(sde_discovery.get("ch2_handoff"), Mapping) else {}
    receipt_hash = receipt.get("receipt_sha256")
    if (sde_discovery.get("ch2_receipt_sha256") != receipt_hash
            or handoff.get("receipt_sha256") != receipt_hash
            or handoff.get("source_series_sha256_by_timeframe") != receipt.get("series_sha256_by_timeframe")
            or handoff.get("source_raw_dataset_sha256_by_timeframe") != receipt.get("raw_dataset_sha256_by_timeframe")):
        raise GuardFailure("CH2_REQUIRED_INGRESS_SDE_RECEIPT_OR_DATASET_BINDING_MISMATCH")
    provenance_digest = receipt.get("instrument_provenance_sha256")
    if (not isinstance(provenance_digest, str) or len(provenance_digest) != 64
            or handoff.get("instrument_provenance_sha256") != provenance_digest
            or sde_discovery.get("instrument_provenance_sha256") != provenance_digest):
        raise GuardFailure("CH2_REQUIRED_INGRESS_PERSISTED_PROVENANCE_BINDING_MISMATCH")
    return {"status": "PASS", "receipt_sha256": receipt_hash,
            "instrument_provenance_sha256": provenance_digest,
            "series_sha256_by_timeframe": receipt.get("series_sha256_by_timeframe"),
            "raw_dataset_sha256_by_timeframe": receipt.get("raw_dataset_sha256_by_timeframe"),
            "verification": verification, "artifact_directory": str(base),
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False}


def build_precomputed_core_reuse(runtime_inputs: Mapping[str, Any], runtime_result: Mapping[str, Any],
                                 sde_discovery: Mapping[str, Any], runtime_path: Path) -> Dict[str, Any]:
    """Create an in-process, content-bound receipt for an already completed V4.14 call."""
    outdir = Path(str(runtime_inputs.get("output_dir") or "./neowave_output")).resolve()
    artifact = outdir / "NEOWAVE_V4_14_FULLSTACK_RUNTIME.json"
    if not artifact.is_file():
        raise GuardFailure("PRECOMPUTED_CORE_ARTIFACT_MISSING")
    if not isinstance(runtime_result, Mapping) or not str(runtime_result.get("runtime_version", "")).startswith("V4.14"):
        raise GuardFailure("PRECOMPUTED_CORE_RESULT_IDENTITY_INVALID")
    if runtime_result.get("structural_mutation_allowed") is not False:
        raise GuardFailure("PRECOMPUTED_CORE_MUTATION_PERMISSION_INVALID")
    if not isinstance(sde_discovery, Mapping):
        raise GuardFailure("PRECOMPUTED_SDE_DISCOVERY_MISSING")
    assert_sde_boundary(sde_discovery)
    ch2_ingress = _verify_persisted_ch2_ingress(runtime_inputs, sde_discovery)
    expected_sde = runtime_inputs.get("sde_evidence")
    if not isinstance(expected_sde, Mapping) or sha256_obj(expected_sde) != sha256_obj(sde_discovery):
        raise GuardFailure("PRECOMPUTED_SDE_BINDING_MISMATCH")
    return {
        "schema": "V4_17_PRECOMPUTED_CORE_REUSE_V1",
        "runtime_inputs_sha256": runtime_inputs_sha256(runtime_inputs),
        "runtime_source_sha256": _sha256_file(Path(runtime_path)),
        "sde_discovery_sha256": sha256_obj(sde_discovery),
        "artifact_path": str(artifact),
        "artifact_size_bytes": artifact.stat().st_size,
        "artifact_sha256": _sha256_file(artifact),
        "runtime_result": runtime_result,
        "sde_discovery": sde_discovery,
        "ch2_ingress_replay": ch2_ingress,
        "reuse_authority": "SAME_PROCESS_EXACT_CORE_RESULT; CH2_PERSISTED_ARTIFACTS_REPLAYED; NO_SECOND_FULLSTACK_INVOCATION",
        "structural_mutation_allowed": False,
        "canonical_selection": "NONE",
        "certification_authority": "NONE",
    }


def validate_precomputed_core_reuse(envelope: Mapping[str, Any], runtime_inputs: Mapping[str, Any],
                                   runtime_path: Path) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    if not isinstance(envelope, Mapping) or envelope.get("schema") != "V4_17_PRECOMPUTED_CORE_REUSE_V1":
        raise GuardFailure("PRECOMPUTED_CORE_REUSE_SCHEMA_INVALID")
    if envelope.get("runtime_inputs_sha256") != runtime_inputs_sha256(runtime_inputs):
        raise GuardFailure("PRECOMPUTED_CORE_RUNTIME_INPUT_HASH_MISMATCH")
    if envelope.get("runtime_source_sha256") != _sha256_file(Path(runtime_path)):
        raise GuardFailure("PRECOMPUTED_CORE_RUNTIME_SOURCE_HASH_MISMATCH")
    sde = envelope.get("sde_discovery")
    if not isinstance(sde, Mapping) or envelope.get("sde_discovery_sha256") != sha256_obj(sde):
        raise GuardFailure("PRECOMPUTED_CORE_SDE_HASH_MISMATCH")
    assert_sde_boundary(sde)
    ch2_ingress = _verify_persisted_ch2_ingress(runtime_inputs, sde)
    if envelope.get("ch2_ingress_replay", {}).get("receipt_sha256") != ch2_ingress.get("receipt_sha256"):
        raise GuardFailure("PRECOMPUTED_CORE_CH2_INGRESS_REPLAY_BINDING_MISMATCH")
    if not isinstance(runtime_inputs.get("sde_evidence"), Mapping) or sha256_obj(runtime_inputs.get("sde_evidence")) != sha256_obj(sde):
        raise GuardFailure("PRECOMPUTED_CORE_SDE_INPUT_MISMATCH")
    result = envelope.get("runtime_result")
    if not isinstance(result, Mapping) or not str(result.get("runtime_version", "")).startswith("V4.14"):
        raise GuardFailure("PRECOMPUTED_CORE_RESULT_IDENTITY_INVALID")
    if result.get("structural_mutation_allowed") is not False or envelope.get("structural_mutation_allowed") is not False:
        raise GuardFailure("PRECOMPUTED_CORE_MUTATION_PERMISSION_INVALID")
    if envelope.get("canonical_selection") != "NONE" or envelope.get("certification_authority") != "NONE":
        raise GuardFailure("PRECOMPUTED_CORE_AUTHORITY_BOUNDARY_INVALID")
    artifact = Path(str(envelope.get("artifact_path") or "")).resolve()
    outdir = Path(str(runtime_inputs.get("output_dir") or "./neowave_output")).resolve()
    expected = (outdir / "NEOWAVE_V4_14_FULLSTACK_RUNTIME.json").resolve()
    if artifact != expected or not artifact.is_file():
        raise GuardFailure("PRECOMPUTED_CORE_ARTIFACT_PATH_INVALID")
    if artifact.stat().st_size != envelope.get("artifact_size_bytes") or _sha256_file(artifact) != envelope.get("artifact_sha256"):
        raise GuardFailure("PRECOMPUTED_CORE_ARTIFACT_HASH_MISMATCH")
    return sde, result


def _emit_progress(payload: Mapping[str, Any], stage: str, status: str, detail: str = "") -> None:
    callback = payload.get("_progress_callback") if isinstance(payload, Mapping) else None
    if callable(callback):
        try:
            callback(stage, status, detail)
        except Exception:
            # Progress reporting must never change engine semantics.
            pass

def validate_master_execution_architecture(observed=None):
    try:
        return {**assert_architecture(observed), 'status':'PASS'}
    except GuardFailure:
        return {'architecture_id':MASTER_EXECUTION_ARCHITECTURE_ID,'status':'FAIL','expected':list(MASTER_EXECUTION_ARCHITECTURE),'observed':list(observed or []),'sequence_locked':True}

def validate_order(observed=None):
    return validate_master_execution_architecture(observed)


def assert_nrve_numeric_certification(nrve_result: Mapping[str, Any], finalization_status: Any) -> None:
    """Require explicit NRVE permission whenever runtime finalization says PASS."""
    status=str(finalization_status or "").strip().upper()
    permitted=nrve_result.get("final_numeric_certification_permitted") if isinstance(nrve_result,Mapping) else None
    if status == "PASS" and permitted is not True:
        raise GuardFailure("NRVE_FINAL_CERTIFICATION_BLOCKED")

def run(payload: Mapping[str,Any]) -> Dict[str,Any]:
    """Fail-closed V4.17 M3 controller.

    The payload may describe the request, but it cannot redefine the execution
    law. The controller owns the sequence and all promotion boundaries.
    """
    try:
        assert_architecture(payload.get('master_execution_architecture') if 'master_execution_architecture' in payload else None)
        if 'execution_order' in payload:
            assert_architecture(payload.get('execution_order'))

        runtime_inputs=payload.get('runtime_inputs')
        if runtime_inputs is None:
            raise GuardFailure('runtime_inputs are required: V4.17 finalization cannot bypass canonical structural runtime')
        frames=runtime_inputs.get('frames') or {}
        completed=completed_bar_gate(frames)
        outdir=Path(str(runtime_inputs.get('output_dir') or './neowave_output'))
        outdir.mkdir(parents=True, exist_ok=True)
        runtime_path=Path(__file__).resolve().parent/'NEOWAVE_V4_14_FULLSTACK_RUNTIME.py'
        reuse_envelope=payload.get('precomputed_core_reuse')
        if reuse_envelope is not None:
            # The normal bridge already completed V4.14. Bind and reuse that exact result;
            # never silently fall back to a second full-stack invocation on a bad receipt.
            sde,runtime_result=validate_precomputed_core_reuse(reuse_envelope,runtime_inputs,runtime_path)
            _emit_progress(payload,'CORE_REUSE','PASS',f'reused=true; duplicate_fullstack=false; artifact_bytes={reuse_envelope.get("artifact_size_bytes")}')
        else:
            # Direct-controller path is permitted only with an explicit CH2 build
            # policy or a supplied complete bundle. Raw OHLC is never an SDE fallback.
            import importlib.util
            ch2_bundle = runtime_inputs.get("ch2_contract_bundle")
            ch2_build_input = runtime_inputs.get("ch2_build_input")
            if not isinstance(ch2_bundle, Mapping):
                if not isinstance(ch2_build_input, Mapping):
                    raise GuardFailure("CH2_REQUIRED_INGRESS_GATE_NO_RAW_OHLC_FALLBACK")
                ch2_spec = importlib.util.spec_from_file_location("neowave_controller_ch2", CH2_PATH)
                if ch2_spec is None or ch2_spec.loader is None:
                    raise GuardFailure("CH2_CONTRACT_MODULE_UNAVAILABLE")
                ch2_mod = importlib.util.module_from_spec(ch2_spec); sys.modules[ch2_spec.name] = ch2_mod; ch2_spec.loader.exec_module(ch2_mod)
                manifest_for_cutoff = runtime_inputs.get("manifest") if isinstance(runtime_inputs.get("manifest"), Mapping) else {}
                cutoff_value = runtime_inputs.get("analysis_cutoff") or manifest_for_cutoff.get("analysis_cutoff")
                if not cutoff_value:
                    raise GuardFailure("CH2_IMMUTABLE_ANALYSIS_CUTOFF_REQUIRED")
                ch2_bundle = ch2_mod.build_ch2_contract(frames, ch2_build_input, cutoff_value)
            else:
                ch2_spec = importlib.util.spec_from_file_location("neowave_controller_ch2", CH2_PATH)
                if ch2_spec is None or ch2_spec.loader is None:
                    raise GuardFailure("CH2_CONTRACT_MODULE_UNAVAILABLE")
                ch2_mod = importlib.util.module_from_spec(ch2_spec); sys.modules[ch2_spec.name] = ch2_mod; ch2_spec.loader.exec_module(ch2_mod)
            ch2_check = ch2_mod.verify_ch2_contract(ch2_bundle)
            if ch2_check.get("status") != "PASS":
                raise GuardFailure("CH2_REQUIRED_INGRESS_REPLAY_FAILED:" + ";".join(ch2_check.get("errors") or []))
            sde = sde_discover_analytical(ch2_bundle)
            assert_sde_boundary(sde)
            if runtime_inputs.get("range_ohlc_frames") is None or runtime_inputs.get("range_ohlc_binding") is None:
                raise GuardFailure("CH2_SEPARATE_RAW_OHLC_RANGE_CHANNEL_REQUIRED_FOR_V414")
        assert_sde_boundary(sde)
        (outdir/'STRUCTURAL_DISCOVERY.json').write_text(json.dumps(sde,indent=2,default=str),encoding='utf-8')

        # Inject discovery candidates only as candidate evidence. Never promote to
        # PRIMARY and never mutate caller-owned canonical structural state.
        ri=deepcopy(dict(runtime_inputs))
        ri["sde_evidence"] = deepcopy(dict(sde))
        # IER V2.0 is a controller-layer supporting engine. Keep its inputs out
        # of the legacy V4.14 function signature and out of structural runtime.
        ri.pop('institutional_research', None)
        ri.pop('prior_institutional_research', None)
        caller_structural=deepcopy(dict(ri.get('structural_state') or {}))
        injected=deepcopy(caller_structural)
        injected.setdefault('sde_discovery', deepcopy(sde))
        if not injected.get('pattern_candidates'):
            injected['pattern_candidates']=deepcopy(sde.get('candidates',[]))
        injected['sde_promotion_boundary']='DISCOVERED_NOT_PROMOTED'
        injected['sde_structural_mutation_allowed']=False
        ri['structural_state']=injected

        if reuse_envelope is None:
            import importlib.util
            spec=importlib.util.spec_from_file_location('neowave_v414_fullstack_runtime_guarded',runtime_path)
            runtime=importlib.util.module_from_spec(spec); sys.modules[spec.name]=runtime; spec.loader.exec_module(runtime)
            runtime_result=runtime.fullstack_run(**ri)
        else:
            # Reused object was emitted by this same bridge process and its exact inputs,
            # SDE evidence, runtime module and on-disk result artifact are hash-bound above.
            runtime_result=reuse_envelope['runtime_result']
        governed_identity=runtime_result.get("structural_identity") or (runtime_result.get("families",{}).get("structural_identity") or {})
        governed_targets=runtime_result.get("governed_targets") or (runtime_result.get("families",{}).get("governed_targets") or {})
        governed_disclosure=runtime_result.get("disclosure") or (runtime_result.get("families",{}).get("disclosure") or {})
        governed_lineage=runtime_result.get("audit_lineage") or (runtime_result.get("families",{}).get("audit_lineage") or {})
        # Existing runtime promises defensive copies. Enforce the promise at the
        # outer boundary as well.
        mutation_guard(injected, ri.get('structural_state') or {})
        if runtime_result.get('structural_mutation_allowed') is not False:
            raise GuardFailure('CANONICAL_RUNTIME_STRUCTURAL_MUTATION_NOT_FALSE')

        # V4.17 POST-BOOK is a read-only extension audit, not a second V4.14 run.
        _emit_progress(payload,'POST_BOOK_ENGINE','RUNNING','Executing firewalled read-only Current-NeoWave extension audit')
        caller_extensions=payload.get('current_extensions') or {}
        post_book_audit=run_current_layer_isolated(current_engine,caller_extensions,caller_structural)
        post_book_audit['structural_mutation_allowed']=False
        post_book_audit['candidate_only']=True
        post_book_audit['canonical_selection']='NONE'
        post_book_audit['certification_authority']='NONE'
        post_book_audit['core_runtime_reused']=reuse_envelope is not None
        (outdir/'V4_17_POST_BOOK_ENGINE_AUDIT.json').write_text(json.dumps(post_book_audit,indent=2,default=str),encoding='utf-8')
        _emit_progress(payload,'POST_BOOK_ENGINE','PASS',f'checks={len(post_book_audit.get("checks") or [])}; candidate_only=true; structural_mutation=false')

        # Institutional Equity Research OS V2.0 is supporting intelligence only.
        # Controller-only research inputs are deliberately stripped before the
        # legacy V4.14 call above; they cannot alter canonical structure.
        ier_payload=payload.get('institutional_research') or {}
        prior_ier=payload.get('prior_institutional_research')
        _emit_progress(payload,'IER','RUNNING','Executing supporting IER V2.0 without structural authority')
        ier_result=run_ier_v2(ier_payload, prior=prior_ier)
        _emit_progress(payload,'IER','PASS' if ier_result.get('structural_mutation_allowed') is False else 'BLOCKED','supporting_only=true')
        if ier_result.get('structural_mutation_allowed') is not False:
            raise GuardFailure('IER_STRUCTURAL_MUTATION_NOT_FALSE')
        (outdir/'IER_OS_V2_0_RUNTIME.json').write_text(json.dumps(ier_result,indent=2,default=str),encoding='utf-8')
        chapter_gate(runtime_result)

        # Certification-time NRVE is deliberately executed here, after the complete
        # supporting-intelligence phase has returned. Any preflight arithmetic inside
        # the legacy runtime is not treated as the final certification event.
        nrve_path=Path(__file__).resolve().parent/'NEOWAVE_NUMERIC_RULE_VERIFICATION_ENGINE_V2.py'
        nrve_spec=importlib.util.spec_from_file_location('neowave_nrve_final_guarded',nrve_path)
        nrve_mod=importlib.util.module_from_spec(nrve_spec); sys.modules[nrve_spec.name]=nrve_mod; nrve_spec.loader.exec_module(nrve_mod)
        _emit_progress(payload,'NRVE','RUNNING','Executing final numeric rule verification')
        final_nrve=nrve_mod.verify(ri.get('structural_state') or {})
        _emit_progress(payload,'NRVE',str(final_nrve.get('status') or 'RECORDED'),'numeric_permission=' + str(final_nrve.get('final_numeric_certification_permitted')))
        # Missing/omitted permission is not equivalent to approval.  Require an
        # explicit True from the final NRVE-2.0 event before a PASS can survive.
        assert_nrve_numeric_certification(final_nrve, (runtime_result.get('finalization') or {}).get('status'))
        _emit_progress(payload,'FINAL_GUARDS','RUNNING','Applying finalization and level-lock guards')
        finalization=finalization_guard(runtime_result)
        lock=level_lock(runtime_result)
        _emit_progress(payload,'FINAL_GUARDS','PASS','guard evaluation complete; authority remains independently gated')

        # Read-only SCG projection bridge: never allow bridge evidence to mutate structure.
        families=runtime_result.get('families',{}) or {}
        scg=families.get('structural_certification') or families.get('structural_integrity') or {}
        bridge={'engine':BRIDGE_VERSION,'structural_mutation_allowed':False,'source':'CH3_LIVE_RESULTS_READ_ONLY','scg_projection_sha256':sha256_obj(scg)}
        (outdir/'CH3_SCG_BRIDGE.json').write_text(json.dumps(bridge,indent=2,default=str),encoding='utf-8')

        decision_map=payload.get('decision_map')
        decision_map_guard(lock, decision_map)
        infographic_payload=runtime_result.get('render_payload') or {}
        infographic_guard(infographic_payload)
        prior_lock_id=payload.get('prior_lock_id') or runtime_inputs.get('prior_lock_id')
        delta=runtime_result.get('families',{}).get('delta') or {}
        new_lock_id=sha256_obj(lock)
        delta_record=delta_guard(prior_lock_id,new_lock_id,delta)
        audit=build_audit(completed_bars=completed,sde_sha256=sde.get('determinism_sha256'),final_nrve=final_nrve,finalization=finalization,level_lock=lock,bridge=bridge,delta=delta_record,infographic_status=runtime_result.get('infographic_artifacts'),structural_identity=governed_identity,governed_targets=governed_targets,disclosure=governed_disclosure,lineage=governed_lineage)
        audit['post_book_engine_audit_sha256']=sha256_obj(post_book_audit)
        audit['core_runtime_reused']=reuse_envelope is not None
        (outdir/'V4_17_GUARD_AUDIT.json').write_text(json.dumps(audit,indent=2,default=str),encoding='utf-8')
        (outdir/'V4_17_LEVEL_LOCK.json').write_text(json.dumps(lock,indent=2,default=str),encoding='utf-8')

        return {
            'version':VERSION,'architecture_id':ARCHITECTURE_ID,'policy':POLICY,'status':'PASS',
            'master_execution_architecture':validate_master_execution_architecture(MASTER_EXECUTION_ARCHITECTURE),
            'order':validate_order(EXECUTION_ORDER),'completed_bar_gate':completed,'sde':sde,
            'runtime_core_result':runtime_result,'post_book_extension_audit':post_book_audit,'core_runtime_reused':reuse_envelope is not None,'institutional_equity_research_os':ier_result,
            'final_nrve':final_nrve,'scg_bridge':bridge,'level_lock':lock,
            'decision_map_locked_levels_only':True,'decision_map':decision_map,
            'delta':delta_record,'audit':audit,'finalization_status':'LOCKED',
            'structural_identity':governed_identity,'governed_targets':governed_targets,'disclosure':governed_disclosure,'audit_lineage':governed_lineage
        }
    except GuardFailure as exc:
        blocked={
            'version':VERSION,'architecture_id':ARCHITECTURE_ID,'policy':POLICY,'status':'BLOCKED',
            'finalization_status':'BLOCKED','blocker':str(exc),'decision_map_locked_levels_only':True,
            'core_runtime_reused': ('reuse_envelope' in locals() and reuse_envelope is not None),
            'no_fabricated_levels':True
        }
        if 'post_book_audit' in locals():
            blocked['post_book_extension_audit']=post_book_audit
        _emit_progress(payload,'FINAL_GUARDS','BLOCKED',str(exc))
        try:
            if 'ier_result' in locals():
                blocked['institutional_equity_research_os']=ier_result
            if 'runtime_result' in locals():
                blocked['runtime_core_result']=runtime_result
                blocked['structural_identity']=runtime_result.get('structural_identity') or (runtime_result.get('families',{}).get('structural_identity') or {})
                blocked['governed_targets']=runtime_result.get('governed_targets') or (runtime_result.get('families',{}).get('governed_targets') or {})
                blocked['disclosure']=runtime_result.get('disclosure') or (runtime_result.get('families',{}).get('disclosure') or {})
                blocked['audit_lineage']=runtime_result.get('audit_lineage') or (runtime_result.get('families',{}).get('audit_lineage') or {})
                blocked['presentation_identity_available'] = bool(blocked['structural_identity'])
                blocked['certification_state'] = ((blocked.get('structural_identity') or {}).get('certification') or {}).get('status') or 'BLOCKED'
        except Exception:
            pass
        return blocked

