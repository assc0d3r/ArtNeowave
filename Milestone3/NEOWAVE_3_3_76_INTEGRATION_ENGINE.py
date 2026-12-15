#!/usr/bin/env python3
"""NEOWAVE 3.3.76 five-workstream integration controller.

Runs the existing deterministic six-timeframe spine, executes V4.14 CH3-CH12
for each CSEA-bound timeframe state, then performs a separate ordered
SCG -> NRVE -> MQG reconciliation.  SDE remains discovery-only.  Human/source
reference labels are never generated from SDE output.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Sequence
import hashlib
import importlib.util
import json
import sys

import pandas as pd

VERSION = "NEOWAVE-3.3.76-FIVE-WORKSTREAM-INTEGRATION-1.0"
REQUIRED_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")
CHAPTER_ORDER = [
    "CH3_PRELIMINARY_ANALYSIS", "CH4_INTERMEDIARY_OBSERVATIONS",
    "CH5_CENTRAL_CONSIDERATIONS", "CH6_POST_CONSTRUCTIVE_LOGIC",
    "CH7_CONCLUSIONS", "CH8_COMPLEX_CONSTRUCTION",
    "CH9_BASIC_NEELY_EXTENSIONS", "CH10_ADVANCED_LOGIC_RULES",
    "CH11_ADVANCED_PROGRESS_LABELS", "CH12_SOURCE_TIGHTENING",
]
STRUCTURAL_MUTATION_ALLOWED = False

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MILESTONE = HERE
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(MILESTONE) not in sys.path:
    sys.path.insert(0, str(MILESTONE))
if str(MILESTONE / "current_layer") not in sys.path:
    sys.path.insert(0, str(MILESTONE / "current_layer"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"MODULE_LOAD_FAILED:{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _frame_hash(frame: pd.DataFrame) -> str:
    x = frame.copy()
    ts_col = "CandleEnd" if "CandleEnd" in x.columns else "Timestamp"
    rows = []
    for ts, o, h, l, c in zip(x[ts_col], x["Open"], x["High"], x["Low"], x["Close"]):
        stamp = pd.Timestamp(ts)
        if stamp.tzinfo is None:
            raise ValueError("FRAME_TIMESTAMP_TZ_REQUIRED")
        rows.append([stamp.tz_convert("UTC").isoformat(), float(o), float(h), float(l), float(c)])
    return _sha(rows)


def _load_runtime_modules(root: Path) -> dict[str, Any]:
    m3 = root / "engine" / "milestone3"
    current = m3 / "current_layer"
    return {
        "integrated": _load("neowave_3376_integrated_base", current / "neowave_integrated_certification_runtime.py"),
        "sde": _load("neowave_3376_sde11", current / "NEOWAVE_SDE_1_1_ADAPTIVE_MONOWAVE.py"),
        "ch2": _load("neowave_3376_ch2_contract", current / "neowave_ch2_price_series_contract.py"),
        "csea": _load("neowave_3376_csea", m3 / "NEOWAVE_CANONICAL_STRUCTURAL_ADJUDICATOR_V1.py"),
        "fullstack": _load("neowave_3376_v414_fullstack", m3 / "NEOWAVE_V4_14_FULLSTACK_RUNTIME.py"),
        "scg": _load("neowave_3376_scg", m3 / "NEOWAVE_STRUCTURAL_CERTIFICATION_GATE_V1_2.py"),
        "nrve": _load("neowave_3376_nrve", m3 / "NEOWAVE_NUMERIC_RULE_VERIFICATION_ENGINE_V2.py"),
        "mqg": _load("neowave_3376_mqg", m3 / "NEOWAVE_MASTER_QUALITY_GATE_V1_2.py"),
        "benchmark": _load("neowave_3376_sde_benchmark", current / "neowave_sde_reference_benchmark.py"),
        "forecast": _load("neowave_3376_recursive_forecast", current / "recursive_mtf_monowave_forecast.py"),
        "walkforward": _load("neowave_3376_walkforward", current / "neowave_walkforward_evaluation.py"),
    }


def _build_bound_state(csea_mod: Any, sde_payload: Mapping[str, Any], admitted: Mapping[str, pd.DataFrame],
                       tf: str, instrument: Mapping[str, Any], cutoff: str,
                       frame_sha: str) -> tuple[dict[str, Any], dict[str, Any]]:
    ledger = (sde_payload.get("timeframes") or {}).get(tf)
    if not isinstance(ledger, Mapping):
        raise ValueError(f"SDE_LEDGER_MISSING:{tf}")
    tf_sde = deepcopy(dict(sde_payload))
    tf_sde["candidates"] = [deepcopy(dict(c)) for c in (sde_payload.get("candidates") or [])
                            if isinstance(c, Mapping) and str(c.get("timeframe")) == tf]
    tf_sde["timeframes"] = {tf: deepcopy(dict(ledger))}
    state = csea_mod.construct(frames={tf: admitted[tf]}, sde=tf_sde,
        exchange=str(instrument.get("exchange") or "NSE").upper(),
        symbol=str(instrument.get("symbol") or "NIFTY 50"),
        manifest={"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1", "status": "READY",
                  "instrument": dict(instrument), "timeframe": tf, "analysis_cutoff": cutoff,
                  "source_data_sha256": frame_sha})
    replay = csea_mod.construct(frames={tf: admitted[tf]}, sde=tf_sde,
        exchange=str(instrument.get("exchange") or "NSE").upper(),
        symbol=str(instrument.get("symbol") or "NIFTY 50"),
        manifest={"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1", "status": "READY",
                  "instrument": dict(instrument), "timeframe": tf, "analysis_cutoff": cutoff,
                  "source_data_sha256": frame_sha})
    provider_hash = str(state.get("canonical_state_sha256") or "")
    replay_hash = str(replay.get("canonical_state_sha256") or "")
    if not provider_hash or provider_hash != replay_hash:
        raise ValueError(f"CSEA_REPLAY_NOT_IDENTICAL:{tf}:{state.get('status')}")
    state["csea_provider_state_sha256"] = provider_hash
    state["source_binding"] = {
        "schema": "NEOWAVE_STRUCTURAL_SOURCE_BINDING_V1",
        "symbol": str(instrument.get("symbol") or "NIFTY 50").upper(),
        "exchange": str(instrument.get("exchange") or "NSE").upper(),
        "timeframe": tf, "analysis_cutoff": cutoff,
        "admitted_frame_sha256": frame_sha,
        "close_series_sha256": _series_hash(admitted[tf]),
    }
    state["candidate_state_authority"] = "CSEA-1.0"
    if state.get("status") == "CANONICAL_CANDIDATE_STATE_READY":
        state["canonical_structure_authority"] = "CSEA-1.0"
        state["canonical_structure_source_reference"] = f"csea://{state['source_binding']['exchange']}/{str(instrument.get('symbol') or 'NIFTY 50').replace(' ', '%20')}/{tf}/{frame_sha}"
    else:
        # A valid negative CSEA result is preserved as a blocked candidate-state
        # record. It is not relabeled as a canonical structure.
        state.pop("canonical_structure_authority", None)
        state.pop("canonical_structure_source_reference", None)
        state["candidate_state_source_reference"] = f"csea-audit://{state['source_binding']['exchange']}/{tf}/{frame_sha}"
    state.pop("canonical_state_sha256", None)
    state["integrated_state_sha256"] = csea_mod._sha(state)
    return state, {"provider_sha256": provider_hash, "replay_sha256": replay_hash,
                   "repeat_identical": provider_hash == replay_hash,
                   "status": state.get("status"),
                   "candidate_count": len(state.get("pattern_candidates") or []),
                   "monowave_count": len(state.get("monowaves") or []),
                   "integrated_state_sha256": state["integrated_state_sha256"]}


def _series_hash(frame: pd.DataFrame) -> str:
    x = frame.copy()
    times = x["CandleEnd"] if "CandleEnd" in x.columns else x["Timestamp"]
    rows = []
    for index, (price, stamp) in enumerate(zip(x["Close"], times)):
        ts = pd.Timestamp(stamp)
        if ts.tzinfo is None:
            raise ValueError("FRAME_TIMESTAMP_TZ_REQUIRED")
        rows.append([index, float(price), ts.tz_convert("UTC").isoformat()])
    return _sha(rows)


def _ordered_post_chapter_gates(*, modules: Mapping[str, Any], structural: Mapping[str, Any],
                                manifest: Mapping[str, Any], fullstack: Mapping[str, Any]) -> dict[str, Any]:
    before = _sha(structural)
    events = []
    scg = modules["scg"].certify(structural, manifest)
    events.append({"sequence": 1, "gate": "SCG", "status": scg.get("status"),
                   "final_structural_lock_permitted": scg.get("final_structural_lock_permitted") is True})
    nrve = modules["nrve"].verify(structural)
    events.append({"sequence": 2, "gate": "NRVE", "status": nrve.get("status"),
                   "computed_checks": nrve.get("computed_checks"),
                   "final_numeric_certification_permitted": nrve.get("final_numeric_certification_permitted") is True})
    families = deepcopy(dict(fullstack.get("families") or {}))
    families["post_chapter_scg"] = deepcopy(scg)
    families["post_chapter_nrve"] = deepcopy(nrve)
    families.setdefault("hard_gates", {})["POST_CHAPTER_SCG"] = "PASS" if scg.get("final_structural_lock_permitted") is True else "BLOCKED"
    families["hard_gates"]["POST_CHAPTER_NRVE"] = "PASS" if nrve.get("final_numeric_certification_permitted") is True else "BLOCKED"
    mqg = modules["mqg"].master_quality_gate(structural=structural, manifest=manifest, families=families,
                                               research_facts={}, infographic_renderer_available=True)
    events.append({"sequence": 3, "gate": "MQG", "status": mqg.get("overall_status"),
                   "final_structural_lock_permitted": mqg.get("final_structural_lock_permitted") is True})
    mqg_scg = mqg.get("structural_certification") or {}
    parity_fields = ("engine", "status", "primary_scenario_id", "primary_pattern_family",
        "final_structural_lock_permitted", "named_pattern_lock_permitted", "family_states",
        "hard_failures", "major_failures", "bounded_untestable", "unbounded_untestable",
        "missing_families", "missing", "block_reasons", "manifest_status")
    scg_projection = {k: scg.get(k) for k in parity_fields}
    mqg_scg_projection = {k: mqg_scg.get(k) for k in parity_fields}
    scg_mqg_parity = _sha(scg_projection) == _sha(mqg_scg_projection)
    after = _sha(structural)
    no_mutation = before == after and fullstack.get("structural_mutation_allowed") is False
    chapter_order = (fullstack.get("chapter_execution") or {}).get("order")
    chapter_pass = (chapter_order == CHAPTER_ORDER and
                    (fullstack.get("chapter_execution") or {}).get("all_gates_passed") is True and
                    not (fullstack.get("chapter_execution") or {}).get("gate_failures"))
    passed = bool(chapter_pass and scg.get("final_structural_lock_permitted") is True and
                  nrve.get("final_numeric_certification_permitted") is True and
                  mqg.get("final_structural_lock_permitted") is True and scg_mqg_parity and no_mutation)
    blockers = []
    if not chapter_pass: blockers.append("CH3_CH12_CHAPTER_SEQUENCE_NOT_FULLY_PASSED")
    if scg.get("final_structural_lock_permitted") is not True: blockers.append("SCG_FINAL_STRUCTURAL_LOCK_NOT_EXPLICIT_TRUE")
    if nrve.get("final_numeric_certification_permitted") is not True: blockers.append("NRVE_FINAL_NUMERIC_CERTIFICATION_NOT_EXPLICIT_TRUE")
    if mqg.get("final_structural_lock_permitted") is not True: blockers.append("MQG_FINAL_STRUCTURAL_LOCK_NOT_EXPLICIT_TRUE")
    if not scg_mqg_parity: blockers.append("SCG_MQG_STRUCTURAL_CERTIFICATION_RECONCILIATION_MISMATCH")
    if not no_mutation: blockers.append("STRUCTURAL_MUTATION_OR_FIREWALL_VIOLATION")
    return {"engine": "POST-CHAPTER-SCG-NRVE-MQG-1.0", "sequence": ["SCG", "NRVE", "MQG"],
            "events": events, "chapter_sequence_passed": chapter_pass,
            "scg": scg, "nrve": nrve, "mqg": mqg,
            "scg_mqg_exact_projection_match": scg_mqg_parity,
            "structural_sha256_before": before, "structural_sha256_after": after,
            "structural_unchanged": before == after, "structural_mutation_allowed": False,
            "status": "PASS" if passed else "BLOCKED", "final_lock_permitted": passed,
            "blockers": sorted(set(blockers))}


def _chapter_fullstack_runs(*, modules: Mapping[str, Any], frames: Mapping[str, pd.DataFrame],
                            admitted: Mapping[str, pd.DataFrame], sde: Mapping[str, Any],
                            states: Mapping[str, Mapping[str, Any]], instrument: Mapping[str, Any],
                            cutoff: str, output_root: Path, source_status: str) -> dict[str, Any]:
    outputs: dict[str, Any] = {}
    fullstack = modules["fullstack"]
    exchange = str(instrument.get("exchange") or "NSE").upper()
    symbol = str(instrument.get("symbol") or "NIFTY 50")
    import gc
    for tf in REQUIRED_TIMEFRAMES:
        _write_progress(output_root, f"CHAPTER_{tf}", "RUNNING")
        state = states.get(tf)
        if not isinstance(state, Mapping):
            outputs[tf] = {"status": "BLOCKED_CSEA_STATE_MISSING", "blockers": ["CSEA_STATE_MISSING"]}
            continue
        frame_hash = _frame_hash(admitted[tf])
        manifest = {"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1", "status": source_status,
                    "engine": "3.3.76_DATA_QUALIFICATION_WRAPPER", "instrument": dict(instrument),
                    "timeframe": tf, "analysis_cutoff": cutoff,
                    "source_data_sha256": frame_hash,
                    "source_authority": "USER_SUPPLIED_DATA_NOT_APPROVED_IN_SOURCE_REGISTRY",
                    "source_qualification": "BLOCKED_DATA_SOURCE_AUTHORITY_AND_INTRADAY_VOLUME_OR_SESSION_PARITY"}
        tf_sde = deepcopy(dict(sde))
        tf_sde["candidates"] = [deepcopy(dict(c)) for c in (sde.get("candidates") or [])
                                if isinstance(c, Mapping) and str(c.get("timeframe")) == tf]
        tf_sde["timeframes"] = {tf: deepcopy(dict((sde.get("timeframes") or {}).get(tf) or {}))}
        run_dir = output_root / "chapter_fullstack" / tf
        try:
            result = fullstack.fullstack_run(exchange=exchange, symbol=symbol, output_dir=str(run_dir),
                frames=frames, manifest=manifest, structural_state=deepcopy(dict(state)),
                sde_evidence=tf_sde, auto_context=False, render_infographic=False)
            order = (result.get("chapter_execution") or {}).get("order")
            if order != CHAPTER_ORDER:
                status = "BLOCKED_CHAPTER_ORDER_MISMATCH"
                chapter_blockers = ["CHAPTER_ORDER_MISMATCH"]
            else:
                status = str((result.get("finalization") or {}).get("status") or "NOT_EVALUATED")
                chapter_blockers = list((result.get("chapter_execution") or {}).get("gate_failures") or [])
            _write_progress(output_root, f"CHAPTER_{tf}_CH3_CH12", "COMPLETED", {"chapter_order": order})
            post = _ordered_post_chapter_gates(modules=modules, structural=state,
                                               manifest=manifest, fullstack=result)
            chapter_artifacts = {
                "CH3": "CH3_PRELIMINARY_ANALYSIS.json", "CH4": "CH4_INTERMEDIARY_OBSERVATIONS.json",
                "CH5": "CH5_CENTRAL_CONSIDERATIONS.json", "CH6": "CH6_POST_CONSTRUCTIVE_RULES.json",
                "CH7": "CH7_CONCLUSIONS.json", "CH8": "CH8_COMPLEX_CONSTRUCTION.json",
                "CH9": "CH9_BASIC_NEELY_EXTENSIONS.json", "CH10": "CH10_ADVANCED_LOGIC_RULES.json",
                "CH11": "CH11_ADVANCED_PROGRESS_LABELS.json", "CH12": "CH12_SOURCE_TIGHTENING.json"}
            chapter_summaries = {}
            for chapter, filename in chapter_artifacts.items():
                artifact_path = run_dir / filename
                if not artifact_path.is_file():
                    chapter_summaries[chapter] = {"status": "BLOCKED_ARTIFACT_MISSING"}
                    continue
                try:
                    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
                    chapter_summaries[chapter] = {"status": artifact.get("status") or artifact.get("result") or "STATUS_NOT_EXPOSED",
                        "candidate_count": artifact.get("candidate_count"),
                        "blocker_count": len(artifact.get("blockers") or artifact.get("issues") or []),
                        "payload_sha256": _sha(artifact)}
                except Exception as exc:
                    chapter_summaries[chapter] = {"status": "BLOCKED_ARTIFACT_PARSE_FAILURE", "detail": str(exc)[:160]}
            outputs[tf] = {
                "timeframe": tf, "status": "PASS" if post.get("status") == "PASS" else "BLOCKED",
                "csea_status": state.get("status"), "csea_candidate_count": len(state.get("pattern_candidates") or []),
                "fullstack_finalization_status": status,
                "chapter_execution": result.get("chapter_execution"), "chapter_results": chapter_summaries,
                "chapter_gate_statuses": result.get("families", {}).get("hard_gates", {}),
                "post_chapter_gate_chain": post,
                "output_directory": str(run_dir), "csea_state_sha256": state.get("integrated_state_sha256"),
                "chapter_order": order, "chapter_blockers": chapter_blockers,
                "structural_mutation_allowed": result.get("structural_mutation_allowed") is False,
            }
            (run_dir / "3_3_76_POST_CHAPTER_GATE_CHAIN.json").write_text(json.dumps(post, indent=2, default=str) + "\n", encoding="utf-8")
            _write_progress(output_root, f"CHAPTER_{tf}_GATES", post.get("status", "UNKNOWN"))
            # The fullstack's own 30-50 MB combined JSON, metric state and
            # infographic input are reproducible bulky projections. Keep the
            # per-chapter ledgers, gate results and concise digests; omit redundant
            # copies from the run evidence to avoid multiplying them by six TFs.
            for bulky in ("NEOWAVE_V4_14_FULLSTACK_RUNTIME.json", "METRIC_RUNTIME_STATES.json", "INFOGRAPHIC_RENDER_PAYLOAD.json"):
                try: (run_dir / bulky).unlink()
                except FileNotFoundError: pass
            del result
            gc.collect()
        except Exception as exc:
            outputs[tf] = {"timeframe": tf, "status": "BLOCKED_RUNTIME_FAILURE",
                           "error_type": type(exc).__name__, "detail": str(exc)[:600],
                           "structural_mutation_allowed": False}
    return outputs


def _write_progress(output_root: Path, stage: str, status: str, detail: Mapping[str, Any] | None = None) -> None:
    output_root.mkdir(parents=True, exist_ok=True)
    payload = {"engine": VERSION, "stage": stage, "status": status, "detail": dict(detail or {})}
    payload["payload_sha256"] = _sha(payload)
    (output_root / "3_3_76_EXECUTION_PROGRESS.json").write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def _run_isolated_chapter_workers(*, root: Path, output_root: Path, data_dir: Path,
                                  cutoff: str, csea_audit: Mapping[str, Mapping[str, Any]],
                                  payload_dir: Path) -> dict[str, Any]:
    import subprocess
    results = {}
    worker = root / "run_neowave_3_3_76_chapter_worker.py"
    for tf in REQUIRED_TIMEFRAMES:
        _write_progress(output_root, f"ISOLATED_CHAPTER_WORKER_{tf}", "RUNNING")
        tf_out = output_root / "chapter_fullstack" / tf
        tf_out.mkdir(parents=True, exist_ok=True)
        expected = str((csea_audit.get(tf) or {}).get("provider_sha256") or "")
        payload_path = payload_dir / f"{tf}.pkl"
        if not payload_path.is_file():
            results[tf] = {"timeframe": tf, "status": "BLOCKED_WORKER_PAYLOAD_MISSING",
                "blockers": ["CSEA_SDE_WORKER_PAYLOAD_MISSING"], "structural_mutation_allowed": False}
            continue
        cmd = [sys.executable, str(worker), "--timeframe", tf, "--data-dir", str(data_dir),
               "--output-dir", str(output_root), "--cutoff", cutoff,
               "--expected-provider-sha256", expected, "--payload-pickle", str(payload_path)]
        try:
            completed = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=120)
            (tf_out / "CHAPTER_WORKER_STDOUT.log").write_text(completed.stdout or "", encoding="utf-8")
            (tf_out / "CHAPTER_WORKER_STDERR.log").write_text(completed.stderr or "", encoding="utf-8")
            result_path = tf_out / "CHAPTER_WORKER_RESULT.json"
            if completed.returncode != 0 or not result_path.is_file():
                results[tf] = {"timeframe": tf, "status": "BLOCKED_WORKER_PROCESS_FAILURE",
                    "returncode": completed.returncode, "stdout_tail": (completed.stdout or "")[-500:],
                    "stderr_tail": (completed.stderr or "")[-800:], "structural_mutation_allowed": False}
                _write_progress(output_root, f"ISOLATED_CHAPTER_WORKER_{tf}", "BLOCKED", {"returncode": completed.returncode})
                continue
            result = json.loads(result_path.read_text(encoding="utf-8"))
            if result.get("csea_provider_sha256") != expected:
                result["status"] = "BLOCKED_CSEA_PARENT_WORKER_HASH_MISMATCH"
                result["provider_hash_parent"] = expected
                result["blockers"] = ["CSEA_PARENT_WORKER_HASH_MISMATCH"]
            results[tf] = result
            _write_progress(output_root, f"ISOLATED_CHAPTER_WORKER_{tf}", "COMPLETED",
                {"worker_status": result.get("status"), "csea_status": result.get("csea_status"),
                 "post_gate_status": (result.get("post_chapter_gate_chain") or {}).get("status")})
        except subprocess.TimeoutExpired as exc:
            results[tf] = {"timeframe": tf, "status": "BLOCKED_WORKER_TIMEOUT",
                "timeout_seconds": 120, "stdout_tail": (exc.stdout or "")[-500:] if isinstance(exc.stdout, str) else "",
                "stderr_tail": (exc.stderr or "")[-800:] if isinstance(exc.stderr, str) else "",
                "structural_mutation_allowed": False}
            _write_progress(output_root, f"ISOLATED_CHAPTER_WORKER_{tf}", "BLOCKED_TIMEOUT")
        except Exception as exc:
            results[tf] = {"timeframe": tf, "status": "BLOCKED_WORKER_ORCHESTRATION_FAILURE",
                "error_type": type(exc).__name__, "detail": str(exc)[:500], "structural_mutation_allowed": False}
            _write_progress(output_root, f"ISOLATED_CHAPTER_WORKER_{tf}", "BLOCKED_ERROR")
    return results


def _forecast_summary(payload: Mapping[str, Any]) -> dict[str, Any]:
    rows = []
    for rec in payload.get("timeframes") or []:
        if not isinstance(rec, Mapping): continue
        row = {"timeframe": rec.get("timeframe"), "status": rec.get("status"),
               "timeframe_as_of": rec.get("timeframe_as_of"), "source_cutoff_status": rec.get("source_cutoff_status"),
               "forecast_withheld_reason": rec.get("forecast_withheld_reason")}
        for role in ("primary", "alternate"):
            branch = rec.get(role)
            if isinstance(branch, Mapping):
                row[role] = {"direction": branch.get("direction"), "target_zone": branch.get("target_zone"),
                    "target_point": branch.get("target_point"), "invalidation_zone": branch.get("invalidation_zone"),
                    "eta": branch.get("eta"), "forecast_eligibility": branch.get("forecast_eligibility")}
            else: row[role] = None
        rows.append(row)
    return {"engine": payload.get("engine"), "status": payload.get("status"),
            "forecast_coverage_status": payload.get("forecast_coverage_status"),
            "analysis_cutoff": payload.get("analysis_cutoff"), "payload_sha256": payload.get("payload_sha256"),
            "timeframes": rows, "structural_mutation_allowed": False,
            "source_artifact": "CURRENT_FROZEN_FORECAST.json"}


def run_3_3_76_analysis(*, frames: Mapping[str, pd.DataFrame], instrument: Mapping[str, Any],
                        analysis_cutoff: Any, timeframe_metadata: Mapping[str, Mapping[str, Any]],
                        output_root: str | Path, source_root: str | Path | None = None,
                        reference_rows: Sequence[Mapping[str, Any]] | None = None,
                        reference_manifest: Mapping[str, Any] | None = None,
                        walkforward_cutoffs: Sequence[Any] | None = None,
                        research_data_dir: str | Path | None = None,
                        ch2_build_input: Mapping[str, Any] | None = None) -> dict[str, Any]:
    root = Path(source_root).resolve() if source_root else ROOT.resolve()
    out = Path(output_root).resolve(); out.mkdir(parents=True, exist_ok=True)
    cutoff = pd.Timestamp(analysis_cutoff)
    if cutoff.tzinfo is None:
        raise ValueError("ANALYSIS_CUTOFF_TIMEZONE_REQUIRED")
    cutoff_text = cutoff.isoformat()
    input_hashes_before = {tf: _sha(df.to_dict(orient="split")) for tf, df in frames.items() if isinstance(df, pd.DataFrame)}
    modules = _load_runtime_modules(root)
    _write_progress(out, "START", "RUNNING", {"timeframes": list(frames), "cutoff": cutoff_text})
    report: dict[str, Any] = {
        "engine": VERSION, "status": "BLOCKED", "analysis_cutoff": cutoff_text,
        "instrument": deepcopy(dict(instrument)), "structural_mutation_allowed": False,
        "blockers": [],
        "workstreams": {"sequential_ch3_ch12": {"status": "NOT_RUN"},
                        "sde_reference_benchmark": {"status": "NOT_RUN"},
                        "scg_nrve_mqg_propagation": {"status": "NOT_RUN"},
                        "immutable_cutoff_walkforward": {"status": "NOT_RUN"},
                        "windows_and_tradingview_validation": {"status": "NOT_RUN"}},
    }
    # Reuse the strict ingress validator without running the legacy integrated
    # replay a second time. It validates exact six-TF membership, candle-end
    # timestamps, completed bars, chronology, OHLC ranges and immutable cutoff.
    try:
        admitted, full_frames, ingress_audit, frame_hashes = modules["integrated"]._normalise_input_frames(
            frames, timeframe_metadata, modules["integrated"]._parse_aware(cutoff_text, "analysis_cutoff"), 32)
    except Exception as exc:
        report["blockers"].append(f"DATA_INGRESS_BLOCKED:{type(exc).__name__}:{str(exc)[:800]}")
        report["status"] = "BLOCKED"
        report["payload_sha256"] = _sha(report)
        return report
    # Explicit source authority check. A caller-declared user data label is not
    # equivalent to the approval registry granting certification authority.
    registry_path = root / "qualification" / "NEOWAVE_DATA_SOURCE_REGISTRY.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except Exception:
        registry = {}
    registry_approved = (registry.get("schema") == "NEOWAVE_DATA_SOURCE_REGISTRY_V1"
                         and registry.get("status") == "APPROVED"
                         and bool(str(registry.get("approval_reference") or "").strip()))
    approved = registry.get("approved_authorities") if isinstance(registry.get("approved_authorities"), Mapping) else {}
    for tf, audit in ingress_audit.items():
        authority = str(audit.get("data_source_authority") or "").upper()
        source_ref = str(audit.get("source_reference") or "")
        record = approved.get(authority) if isinstance(approved, Mapping) else None
        prefixes = record.get("source_reference_prefixes") if isinstance(record, Mapping) else []
        match = isinstance(prefixes, list) and any(isinstance(x, str) and x and source_ref.startswith(x) for x in prefixes)
        audit["data_source_registry_status"] = "PASS" if registry_approved and isinstance(record, Mapping) and record.get("status") == "APPROVED" and bool(record.get("approval_reference")) and match else "BLOCKED"
    if not registry_approved or any(x.get("data_source_registry_status") != "PASS" for x in ingress_audit.values()):
        report["blockers"].append("DATA_SOURCE_AUTHORITY_NOT_APPROVED_IN_REGISTRY")
    report["data_ingress"] = {"status": "PASS", "analysis_cutoff": cutoff_text,
        "timeframes": ingress_audit, "admitted_frame_sha256": frame_hashes,
        "immutable_cutoff_applied_once": True, "future_rows_used_for_analysis": 0,
        "auto_sort": False, "deduplication": False, "synthetic_bars": False}
    report["data_source_registry"] = {"path": str(registry_path), "status": registry.get("status"),
        "approval_reference": registry.get("approval_reference"), "certification_authority_granted": registry_approved}
    _write_progress(out, "DATA_INGRESS", "PASS", {"rows": {tf: int(len(admitted[tf])) for tf in REQUIRED_TIMEFRAMES},
        "source_registry_status": registry.get("status")})

    # Required Chapter 2 ingress: policy, complete six-timeframe receipt and
    # replay-verified one-price points must exist before SDE-1.1 can be called.
    if not isinstance(ch2_build_input, Mapping):
        report["blockers"].append("CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED")
        report["ch2_price_series_ingress"] = {"status": "BLOCKED", "reason": "CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED",
            "raw_ohlc_fallback_permitted": False, "canonical_selection": None, "structural_mutation_allowed": False}
        report["status"] = "BLOCKED"
        report["payload_sha256"] = _sha(report)
        _write_progress(out, "CH2_INGRESS", "BLOCKED", {"reason": "CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED"})
        return report
    try:
        source_manifest = ch2_build_input.get("source_manifest") if isinstance(ch2_build_input.get("source_manifest"), Mapping) else {}
        norm_token = lambda v: "".join(ch for ch in str(v or "").upper() if ch.isalnum())
        if norm_token(source_manifest.get("exchange")) != norm_token(instrument.get("exchange")):
            raise ValueError("CH2_SOURCE_EXCHANGE_MISMATCH")
        if norm_token(source_manifest.get("instrument_symbol")) != norm_token(instrument.get("symbol")):
            raise ValueError("CH2_SOURCE_INSTRUMENT_SYMBOL_MISMATCH")
        ch2_bundle = modules["ch2"].build_ch2_contract(frames, ch2_build_input, cutoff)
        ch2_verification = modules["ch2"].verify_ch2_contract(ch2_bundle)
        if ch2_verification.get("status") != "PASS":
            raise ValueError("CH2_REPLAY_VERIFICATION_FAILED:" + ";".join(ch2_verification.get("errors") or []))
        report["ch2_price_series_ingress"] = {"status": "PASS_CONTENT_BINDING_ONLY",
            "receipt_sha256": ch2_bundle["receipt"].get("receipt_sha256"),
            "series_sha256_by_timeframe": deepcopy(ch2_bundle["receipt"].get("series_sha256_by_timeframe")),
            "raw_dataset_sha256_by_timeframe": deepcopy(ch2_bundle["receipt"].get("raw_dataset_sha256_by_timeframe")),
            "point_count_by_timeframe": deepcopy(ch2_bundle["receipt"].get("point_count_by_timeframe")),
            "verification": ch2_verification, "raw_ohlc_fallback_permitted": False,
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False, "structural_mutation_allowed": False}
        _write_progress(out, "CH2_INGRESS", "PASS_CONTENT_BINDING_ONLY", {"receipt_sha256": ch2_bundle["receipt"].get("receipt_sha256")})
    except Exception as exc:
        report["blockers"].append(f"CH2_INGRESS_FAILURE:{type(exc).__name__}:{str(exc)[:500]}")
        report["ch2_price_series_ingress"] = {"status": "BLOCKED", "reason": str(exc)[:500],
            "raw_ohlc_fallback_permitted": False, "canonical_selection": None, "structural_mutation_allowed": False}
        report["status"] = "BLOCKED"
        report["payload_sha256"] = _sha(report)
        _write_progress(out, "CH2_INGRESS", "BLOCKED", {"reason": str(exc)[:300]})
        return report

    # SDE-1.1 is replayed exactly once for a deterministic digest check and remains
    # strictly discovery-only. Its candidate branches are passed to CSEA, not to
    # structural certification as self-authorizing labels.
    try:
        sde_first = modules["sde"].discover_analytical_series(ch2_bundle)
        sde_replay = modules["sde"].discover_analytical_series(ch2_bundle)
        sde_repeat = sde_first.get("determinism_sha256") == sde_replay.get("determinism_sha256")
        from NEOWAVE_V4_17_GUARDRAILS import assert_sde_boundary
        assert_sde_boundary(sde_first)
    except Exception as exc:
        report["blockers"].append(f"SDE_DISCOVERY_FAILURE:{type(exc).__name__}:{str(exc)[:400]}")
        report["payload_sha256"] = _sha(report)
        return report
    if not sde_repeat:
        report["blockers"].append("SDE_DETERMINISTIC_REPLAY_MISMATCH")
    _write_progress(out, "SDE_DISCOVERY", "PASS" if sde_repeat else "BLOCKED", {"digest": sde_first.get("determinism_sha256")})
    report["sde_discovery"] = {"engine": sde_first.get("engine"),
        "capability_version": sde_first.get("capability_version"), "status": sde_first.get("status"),
        "determinism_sha256": sde_first.get("determinism_sha256"), "replay_sha256": sde_replay.get("determinism_sha256"),
        "repeat_identical": sde_repeat, "promotion_policy": sde_first.get("promotion_policy"),
        "structural_mutation_allowed": sde_first.get("structural_mutation_allowed") is False,
        "timeframes": {tf: {"ledger_sha256": (sde_first.get("timeframes", {}).get(tf) or {}).get("ledger_sha256"),
            "bars": (sde_first.get("timeframes", {}).get(tf) or {}).get("bars"),
            "monowave_counts": {level: len((((sde_first.get("timeframes", {}).get(tf) or {}).get("levels") or {}).get(level) or {}).get("monowaves") or []) for level in ("L1", "L2", "L3", "L4")}}
            for tf in REQUIRED_TIMEFRAMES}}

    # Reconstruct CSEA's exact per-timeframe states and replay each provider call.
    csea_states: dict[str, dict[str, Any]] = {}
    csea_audit: dict[str, Any] = {}
    for tf in REQUIRED_TIMEFRAMES:
        try:
            csea_states[tf], csea_audit[tf] = _build_bound_state(modules["csea"], sde_first, admitted,
                tf, instrument, cutoff_text, frame_hashes[tf])
        except Exception as exc:
            csea_audit[tf] = {"status": "BLOCKED", "error_type": type(exc).__name__, "detail": str(exc)[:400]}
            report["blockers"].append(f"{tf}:CSEA_CONSTRUCTION_FAILURE")
    report["csea_state_audit"] = csea_audit
    if set(csea_states) != set(REQUIRED_TIMEFRAMES):
        report["blockers"].append("SIX_TIMEFRAME_CSEA_CANDIDATE_STATES_NOT_READY")
    _write_progress(out, "CSEA_CONSTRUCTION", "PASS" if len(csea_states) == len(REQUIRED_TIMEFRAMES) else "PARTIAL_BLOCKED",
        {"candidate_state_timeframes": sorted(csea_states), "per_timeframe": csea_audit})
    worker_payload_dir = out / "_worker_payloads"
    if research_data_dir is not None:
        import pickle
        worker_payload_dir.mkdir(parents=True, exist_ok=True)
        for tf in REQUIRED_TIMEFRAMES:
            if tf not in csea_states or tf not in (sde_first.get("timeframes") or {}):
                continue
            tf_sde = deepcopy(dict(sde_first))
            tf_sde["candidates"] = [deepcopy(dict(c)) for c in (sde_first.get("candidates") or [])
                                    if isinstance(c, Mapping) and str(c.get("timeframe")) == tf]
            tf_sde["timeframes"] = {tf: deepcopy(dict(sde_first["timeframes"][tf]))}
            payload_path = worker_payload_dir / f"{tf}.pkl"
            with payload_path.open("wb") as fh:
                pickle.dump({"state": csea_states[tf], "sde_evidence": tf_sde,
                    "frame_sha256": frame_hashes[tf], "provider_sha256": csea_audit[tf].get("provider_sha256")},
                    fh, protocol=pickle.HIGHEST_PROTOCOL)

    # The non-worker API path can execute chapters in-process. The CLI path defers
    # chapter execution until after SDE/CSEA audit objects are released, then runs
    # one isolated worker per timeframe to prevent cumulative memory pressure.
    source_status = "PROVISIONAL_USER_DATA_UNVERIFIED"
    if research_data_dir is None:
        chapter_runs = _chapter_fullstack_runs(modules=modules, frames=admitted, admitted=admitted,
            sde=sde_first, states=csea_states, instrument=instrument, cutoff=cutoff_text,
            output_root=out, source_status=source_status)
    else:
        chapter_runs = None

    # Independent benchmark. The absence of a reviewed/source-derived reference
    # set is a named blocked state, not a zero-score or agreement-by-construction.
    report["workstreams"]["sde_reference_benchmark"] = modules["benchmark"].benchmark_sde_boundaries(
        sde=sde_first, frames=admitted, reference_rows=reference_rows,
        reference_manifest=reference_manifest, tolerance_bars=1,
        instrument=f"{str(instrument.get('exchange') or 'NSE').upper()}:{str(instrument.get('symbol') or 'NIFTY 50').upper()}")
    benchmark_payload = report["workstreams"]["sde_reference_benchmark"]
    benchmark_payload["sde_discovery_binding"] = {
        "determinism_sha256": sde_first.get("determinism_sha256"),
        "capability_version": sde_first.get("capability_version"),
        "repeat_identical": sde_repeat,
        "ledger_hashes": {tf: (sde_first.get("timeframes", {}).get(tf) or {}).get("ledger_sha256")
                           for tf in REQUIRED_TIMEFRAMES}}
    benchmark_payload["structural_mutation_allowed"] = False
    benchmark_payload["payload_sha256"] = _sha(benchmark_payload)
    (out / "SDE_REFERENCE_BENCHMARK.json").write_text(
        json.dumps(benchmark_payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    benchmark_lines = ["# NEOWAVE SDE-1.1 independent reference benchmark", "",
        f"**Status:** `{benchmark_payload.get('status')}`", "",
        "No SDE reference labels are synthesized. A missing reference set is a blocked benchmark, never a zero score.", "",
        "## Blockers", ""]
    benchmark_lines += [f"- {x}" for x in benchmark_payload.get("blockers", [])]
    benchmark_lines += ["", "The benchmark is non-certifying and structural mutation remains disabled."]
    (out / "SDE_REFERENCE_BENCHMARK.md").write_text("\n".join(benchmark_lines) + "\n", encoding="utf-8")
    if benchmark_payload.get("status", "").startswith("BLOCKED"):
        report["blockers"].append("INDEPENDENT_SDE_REFERENCE_BENCHMARK_NOT_AVAILABLE")
    _write_progress(out, "SDE_REFERENCE_BENCHMARK", benchmark_payload.get("status", "UNKNOWN"),
        {"benchmark_artifact": "SDE_REFERENCE_BENCHMARK.json", "payload_sha256": benchmark_payload.get("payload_sha256")})
    import gc
    if research_data_dir is not None:
        # Release discovery/construction memory before launching child processes.
        del csea_states, sde_first, sde_replay, admitted, full_frames
        for module_key in ("sde", "csea", "integrated", "fullstack", "benchmark"):
            modules.pop(module_key, None)
        gc.collect()
        chapter_runs = _run_isolated_chapter_workers(root=root, output_root=out,
            data_dir=Path(research_data_dir).resolve(), cutoff=cutoff_text, csea_audit=csea_audit,
            payload_dir=worker_payload_dir)
        import shutil
        shutil.rmtree(worker_payload_dir, ignore_errors=True)
    else:
        del sde_first, sde_replay, admitted, full_frames
        if "csea_states" in locals(): del csea_states
        for module_key in ("sde", "csea", "integrated", "benchmark"):
            modules.pop(module_key, None)
        gc.collect()
    ordered_count = sum(1 for x in chapter_runs.values() if x.get("chapter_order") == CHAPTER_ORDER)
    certified_count = sum(1 for x in chapter_runs.values() if x.get("status") == "PASS")
    report["workstreams"]["sequential_ch3_ch12"] = {
        "status": "PASS_ORDER_EXECUTED" if ordered_count == len(REQUIRED_TIMEFRAMES) else "PARTIAL_BLOCKED",
        "required_order": CHAPTER_ORDER, "per_timeframe": chapter_runs,
        "ordered_timeframes_count": ordered_count, "required_timeframes_count": len(REQUIRED_TIMEFRAMES),
        "fully_certified_timeframes_count": certified_count,
        "note": "PASS_ORDER_EXECUTED proves the ordered CH3-CH12 execution path ran for each timeframe; it does not claim each chapter gate passed."}
    if ordered_count != len(REQUIRED_TIMEFRAMES):
        report["blockers"].append("SIX_TIMEFRAME_CH3_CH12_ORDERED_EXECUTION_INCOMPLETE")
    _write_progress(out, "CH3_CH12_FULLSTACK", "PASS_ORDER_EXECUTED" if ordered_count == len(REQUIRED_TIMEFRAMES) else "PARTIAL_BLOCKED",
        {"ordered_timeframes": ordered_count, "fully_certified_timeframes": certified_count})
    report["workstreams"]["scg_nrve_mqg_propagation"] = {
        "status": "PASS" if len(chapter_runs) == len(REQUIRED_TIMEFRAMES) and all(x.get("post_chapter_gate_chain", {}).get("status") == "PASS" for x in chapter_runs.values()) else "BLOCKED",
        "ordered_chain": ["SCG", "NRVE", "MQG"],
        "per_timeframe": {tf: row.get("post_chapter_gate_chain") for tf, row in chapter_runs.items()},
        "structural_mutation_allowed": False,
        "note": "MQG receives the explicit post-chapter SCG and NRVE records; its independently recomputed SCG projection must match the explicit SCG result."}
    _write_progress(out, "SCG_NRVE_MQG", report["workstreams"]["scg_nrve_mqg_propagation"]["status"],
        {"timeframes": len(chapter_runs)})

    # Freeze forecast at current cutoff and score a bounded historical cutoff
    # strictly against later bars. These are diagnostic folds, not certified model
    # validation; the separate policy registry must approve before certification.
    try:
        import gc
        modules.pop("fullstack", None)
        gc.collect()
        _write_progress(out, "CURRENT_FROZEN_FORECAST", "RUNNING")
        current_forecast = modules["forecast"].build_recursive_mtf_forecast(
            frames=frames, analysis_cutoff=cutoff_text,
            exchange=str(instrument.get("exchange") or "NSE").upper(),
            precomputed_sde=sde_first, ch2_bundle=ch2_bundle)
        current_forecast = modules["forecast"].seal_forecast_payload(current_forecast)
        forecast_sha = modules["forecast"].forecast_payload_sha256(current_forecast)
        if current_forecast.get("payload_sha256") != forecast_sha:
            raise ValueError("CURRENT_FORECAST_DIGEST_INVALID")
        (out / "CURRENT_FROZEN_FORECAST.json").write_text(json.dumps(current_forecast, indent=2, default=str) + "\n", encoding="utf-8")
        _write_progress(out, "CURRENT_FROZEN_FORECAST", "COMPLETED", {"forecast_sha256": forecast_sha})
        gc.collect()
        if walkforward_cutoffs is None:
            defaults = ["2026-10-28T15:30:00+05:30"]
            walkforward_cutoffs = [x for x in defaults if pd.Timestamp(x) < cutoff]
        def builder(*, frames, analysis_cutoff):
            fold_bundle = modules["ch2"].build_ch2_contract(frames, ch2_build_input, analysis_cutoff)
            fold_check = modules["ch2"].verify_ch2_contract(fold_bundle)
            if fold_check.get("status") != "PASS":
                return {"status": "BLOCKED_CH2_REQUIRED_INGRESS", "blockers": ["CH2_WALKFORWARD_FOLD_REPLAY_FAILED"], "timeframes": []}
            fold_sde = modules["sde"].discover_analytical_series(fold_bundle)
            return modules["forecast"].build_recursive_mtf_forecast(frames=frames,
                analysis_cutoff=analysis_cutoff, exchange=str(instrument.get("exchange") or "NSE").upper(),
                precomputed_sde=fold_sde, ch2_bundle=fold_bundle)
        _write_progress(out, "WALKFORWARD", "RUNNING", {"cutoffs": list(walkforward_cutoffs)})
        walk = modules["walkforward"].run_walk_forward(frames=frames,
            cutoffs=list(walkforward_cutoffs), forecast_builder=builder)
        (out / "WALKFORWARD_DIAGNOSTIC.json").write_text(json.dumps(walk, indent=2, default=str) + "\n", encoding="utf-8")
        walk_summary = {"engine": walk.get("engine"), "status": walk.get("status"),
            "fold_count": walk.get("fold_count"), "aggregate_outcome_counts": walk.get("aggregate_outcome_counts"),
            "target_accuracy_diagnostics": walk.get("target_accuracy_diagnostics"),
            "folds": [{"analysis_cutoff": f.get("analysis_cutoff"), "forecast_status": f.get("forecast_status"),
                       "scored_branch_count": f.get("scored_branch_count"), "outcome_counts": f.get("outcome_counts"),
                       "forecast_payload_sha256": f.get("forecast_payload_sha256"),
                       "as_issued_snapshot_sha256": f.get("as_issued_snapshot_sha256"),
                       "target_accuracy_diagnostics": ((f.get("scored") or {}).get("target_accuracy_diagnostics"))}
                      for f in (walk.get("folds") or [])],
            "payload_sha256": walk.get("payload_sha256"), "source_artifact": "WALKFORWARD_DIAGNOSTIC.json"}
        report["current_frozen_forecast"] = _forecast_summary(current_forecast)
        report["workstreams"]["immutable_cutoff_walkforward"] = {
            "status": "COMPLETED_DIAGNOSTIC" if walk.get("status") == "COMPLETED" else "BLOCKED_OR_INCOMPLETE",
            "current_forecast_payload_sha256": forecast_sha,
            "current_forecast_status": current_forecast.get("status"),
            "walkforward": walk_summary, "repeat_identical": "NOT_RUN_TO_BOUND_RUNTIME_COST",
            "calibration_status": "NOT_CALIBRATED",
            "market_performance_certification": "BLOCKED_NO_APPROVED_VALIDATION_POLICY_OR_SOURCE_REGISTRY",
            "no_lookahead_policy": "FORECAST_AT_CUTOFF_ONLY; SCORE_STRICTLY_LATER_COMPLETED_OHLC; FROZEN_AS_ISSUED_SNAPSHOT",
            "walkforward_frame_representation": "RESEARCH_ONLY_INPUT_FRAMES_WITH_PARTIAL_BARS_EXCLUDED; INPUT_FRAME_HASHES_RECONCILED_WITH_INGRESS",
            "target_eta_invalidation_are_noncertifying": True}
        _write_progress(out, "WALKFORWARD", report["workstreams"]["immutable_cutoff_walkforward"]["status"],
            {"fold_count": walk.get("fold_count"), "walkforward_sha256": walk.get("payload_sha256")})
    except Exception as exc:
        report["workstreams"]["immutable_cutoff_walkforward"] = {
            "status": "BLOCKED_RUNTIME_FAILURE", "error_type": type(exc).__name__, "detail": str(exc)[:500],
            "market_performance_certification": "BLOCKED"}
        report["blockers"].append("IMMUTABLE_CUTOFF_FORECAST_OR_WALKFORWARD_FAILURE")

    # Environment constraints: static Pine sanity can run on this host; native
    # Windows and TradingView compilation require their actual host applications.
    pine_report_path = out / "PINE_STATIC_VALIDATION.json"
    try:
        import subprocess
        pine_script = root / "scripts" / "validate_pine_static_3_3_76.py"
        subprocess.run([sys.executable, str(pine_script), "--root", str(root), "--output", str(pine_report_path)],
                       check=True, capture_output=True, text=True, timeout=45)
        pine_report = json.loads(pine_report_path.read_text(encoding="utf-8"))
        pine_status = pine_report.get("status")
    except Exception as exc:
        pine_report = {"status": "BLOCKED", "error": f"{type(exc).__name__}:{str(exc)[:200]}"}
        pine_status = "BLOCKED"
    report["workstreams"]["windows_and_tradingview_validation"] = {
        "status": "STATIC_CHECKS_PASS_NATIVE_AND_PLATFORM_COMPILE_PENDING" if pine_status == "PASS" else "STATIC_PINE_CHECK_BLOCKED",
        "python_compile": "TO_BE_RUN_IN_NATIVE_WINDOWS_VALIDATION_SCRIPT",
        "windows_native_runtime": "NOT_EXECUTED_LINUX_BUILD_HOST",
        "windows_validation_script": "scripts/NEOWAVE_WINDOWS_NATIVE_QUALIFIER_3_3_76.ps1",
        "pine_static_validation": pine_report,
        "tradingview_compilation": "NOT_EXECUTED_EXTERNAL_TRADINGVIEW_COMPILER_REQUIRED",
        "structural_mutation_allowed": False}

    _write_progress(out, "WINDOWS_PINE_STATIC", pine_status or "UNKNOWN", {"windows_native": "NOT_EXECUTED", "tradingview_compile": "NOT_EXECUTED"})
    report["data_qualification_context"] = {
        "source_status": "PROVISIONAL_USER_DATA_UNVERIFIED",
        "six_timeframes_present": set(frames) == set(REQUIRED_TIMEFRAMES),
        "timeframe_rows": {tf: int(len(frames[tf])) for tf in REQUIRED_TIMEFRAMES if tf in frames},
        "source_registry_status": registry.get("status"),
        "source_registry_approval": registry.get("approval_reference"),
        "data_source_certification_granted": False,
        "certification_status": "BLOCKED", "structural_mutation_allowed": False}
    input_hashes_after = {tf: _sha(df.to_dict(orient="split")) for tf, df in frames.items() if isinstance(df, pd.DataFrame)}
    if input_hashes_before != input_hashes_after:
        report["blockers"].append("CALLER_INPUT_MUTATION_DETECTED")
    report["caller_input_unchanged"] = input_hashes_before == input_hashes_after
    report["structural_mutation_allowed"] = False
    seq = report["workstreams"].get("sequential_ch3_ch12") or {}
    report["status"] = "PROVISIONAL" if seq.get("status") == "PASS_ORDER_EXECUTED" and not any(x.startswith("INTEGRATION_RUNTIME_FAILURE") for x in report["blockers"]) else "BLOCKED"
    report["certification_status"] = "BLOCKED"
    report["certification_blockers"] = [
        "DATA_SOURCE_AUTHORITY_NOT_APPROVED_IN_REGISTRY",
        "INDEPENDENT_SDE_REFERENCE_BOUNDARIES_MISSING_OR_UNAPPROVED",
        "CHAPTER_RULE_EVIDENCE_NOT_COMPLETE_FOR_ALL_SIX_TIMEFRAMES",
        "NRVE_NUMERIC_CERTIFICATION_NOT_GRANTED_UNLESS_COMPUTED_CHECKS_PASS",
        "MQG_AND_FINAL_MARKET_POLICY_APPROVAL_REQUIRED",
        "NATIVE_WINDOWS_RUNTIME_AND_TRADINGVIEW_COMPILATION_NOT_EXECUTED_HERE",
    ]
    report["payload_sha256"] = _sha(report)
    (out / "NEOWAVE_3.3.76_INTEGRATION_REPORT.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    _write_progress(out, "COMPLETE", report["status"], {"certification_status": report["certification_status"], "payload_sha256": report["payload_sha256"]})
    return report
