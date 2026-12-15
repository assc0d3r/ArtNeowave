#!/usr/bin/env python3
"""NEOWAVE Integrated Deterministic Analysis & Certification Runtime 1.0.

This is the governed execution spine for the V4.17-M3 analytical modules.
It deliberately separates (a) software/source integrity, (b) deterministic
candidate analysis, (c) structural certification, and (d) prospective forecast
validation.  SDE and forecast outputs are always non-canonical.  The final
CERTIFIED state is possible only when all six timeframes pass explicit L1-L20,
SCG, NRVE, determinism, source-provenance and approved walk-forward gates.

No network acquisition occurs here.  The caller must provide native OHLC
frames with explicit candle-end and completed-bar semantics.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence
import hashlib
import importlib.util
import json
import math
import sys

import numpy as np
import pandas as pd

VERSION = "NEOWAVE-INTEGRATED-CERTIFICATION-RUNTIME-1.0"
REQUIRED_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")
TREE_TIMEFRAME_ORDER = ("1M", "1W", "1D", "3H", "1H", "15M")
STRUCTURAL_MUTATION_ALLOWED = False
SDE_PROMOTION_ALLOWED = False
CERTIFICATION_AUTHORITY = "INTEGRATED_FINAL_GATE_ONLY"

HERE = Path(__file__).resolve().parent
MILESTONE = HERE.parent
RUNTIME_ROOT = MILESTONE.parent.parent
for _path in (HERE, MILESTONE, RUNTIME_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from NEOWAVE_SDE_1_1_ADAPTIVE_MONOWAVE import discover_analytical_series  # noqa: E402
from neowave_ch2_price_series_contract import build_ch2_contract, verify_ch2_contract  # noqa: E402
from neowave_ch3_recursive_pipeline import run_ch3_recursive_pipeline  # noqa: E402
from recursive_mtf_monowave_forecast import build_recursive_mtf_forecast, forecast_payload_sha256  # noqa: E402
from neowave_recursive_degree_tree import build_recursive_degree_tree  # noqa: E402
from neowave_full_certifier import NeowaveFullCertifier  # noqa: E402
from neowave_walkforward_evaluation import run_walk_forward  # noqa: E402
from neowave_source_corpus import verify_corpus_integrity  # noqa: E402
from neowave_ch3_source_parity_audit import build_ch3_source_parity_audit  # noqa: E402
from NEOWAVE_STRUCTURAL_CERTIFICATION_GATE_V1_2 import certify as scg_certify  # noqa: E402
from NEOWAVE_NUMERIC_RULE_VERIFICATION_ENGINE_V2 import verify as nrve_verify  # noqa: E402
from NEOWAVE_DETERMINISM_GATE_V1 import evaluate as determinism_evaluate  # noqa: E402
from NEOWAVE_V4_17_GUARDRAILS import assert_architecture, assert_sde_boundary  # noqa: E402
from dna_lock import verify_lock  # noqa: E402

CSEA_PATH = MILESTONE / "NEOWAVE_CANONICAL_STRUCTURAL_ADJUDICATOR_V1.py"


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str, allow_nan=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _parse_aware(value: Any, field: str) -> pd.Timestamp:
    try:
        stamp = pd.Timestamp(value)
    except Exception as exc:
        raise ValueError(f"{field}:INVALID_TIMESTAMP") from exc
    if stamp.tzinfo is None:
        raise ValueError(f"{field}:TIMEZONE_OFFSET_REQUIRED")
    return stamp.tz_convert("UTC")


def _float(value: Any) -> Optional[float]:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except Exception:
        return None


def _series_hash(prices: Sequence[float], times: Sequence[Any]) -> str:
    if len(prices) != len(times):
        return ""
    rows = []
    for idx, (price, raw_time) in enumerate(zip(prices, times)):
        p = _float(price)
        if p is None:
            return ""
        ts = _parse_aware(raw_time, f"series_time[{idx}]")
        rows.append([idx, float(p), ts.isoformat()])
    return _sha256(rows)


def _normalise_input_frames(
    frames: Mapping[str, pd.DataFrame],
    timeframe_metadata: Mapping[str, Mapping[str, Any]],
    cutoff: pd.Timestamp,
    minimum_bars: int,
) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], dict[str, Any], dict[str, str]]:
    """Validate without sorting, deduplicating, repairing or silently resampling."""
    failures: list[str] = []
    audits: dict[str, Any] = {}
    admitted: dict[str, pd.DataFrame] = {}
    full: dict[str, pd.DataFrame] = {}
    hashes: dict[str, str] = {}
    missing = [tf for tf in REQUIRED_TIMEFRAMES if tf not in frames]
    extra = sorted(set(str(k).upper() for k in frames) - set(REQUIRED_TIMEFRAMES))
    if missing:
        failures.extend(f"TIMEFRAME_MISSING:{tf}" for tf in missing)
    if extra:
        failures.extend(f"UNEXPECTED_TIMEFRAME:{tf}" for tf in extra)

    for tf in REQUIRED_TIMEFRAMES:
        if tf not in frames:
            continue
        raw = frames[tf]
        meta = timeframe_metadata.get(tf) if isinstance(timeframe_metadata.get(tf), Mapping) else {}
        if not isinstance(raw, pd.DataFrame) or raw.empty:
            failures.append(f"{tf}:EMPTY_OR_NON_DATAFRAME")
            continue
        semantics = str(meta.get("timestamp_semantics") or "").upper()
        bar_status = str(meta.get("bar_status") or "").upper()
        source_ref = str(meta.get("source_reference") or "").strip()
        source_authority = str(meta.get("data_source_authority") or "").strip().upper()
        if semantics != "CANDLE_END":
            failures.append(f"{tf}:CANDLE_END_SEMANTICS_NOT_EXPLICIT")
        if bar_status != "COMPLETED":
            failures.append(f"{tf}:COMPLETED_BAR_ATTESTATION_MISSING")
        if not source_ref:
            failures.append(f"{tf}:SOURCE_REFERENCE_MISSING")
        if source_authority not in {"NSE_OFFICIAL", "BSE_OFFICIAL", "APPROVED_LICENSED_PROVIDER", "USER_CANONICAL_DATASET"}:
            failures.append(f"{tf}:DATA_SOURCE_AUTHORITY_NOT_DECLARED_OR_UNSUPPORTED")

        x = raw.copy(deep=True)
        lookup = {str(c).strip().lower().replace("_", "").replace(" ", ""): c for c in x.columns}
        ts_col = lookup.get("candleend") or lookup.get("timestamp")
        if ts_col is None:
            failures.append(f"{tf}:CANDLE_END_COLUMN_MISSING")
            continue
        parsed: list[pd.Timestamp] = []
        ts_error = None
        for i, value in enumerate(x[ts_col].tolist()):
            try:
                parsed.append(_parse_aware(value, f"{tf}:CandleEnd[{i}]"))
            except Exception as exc:
                ts_error = str(exc)
                break
        if ts_error:
            failures.append(f"{tf}:{ts_error}")
            continue
        idx = pd.DatetimeIndex(parsed)
        if not idx.is_monotonic_increasing:
            failures.append(f"{tf}:INPUT_CHRONOLOGY_NOT_MONOTONIC_NO_AUTO_SORT")
        if idx.has_duplicates:
            failures.append(f"{tf}:DUPLICATE_CANDLE_END_NO_DEDUPLICATION")

        colmap = {}
        for name in ("Open", "High", "Low", "Close"):
            source = lookup.get(name.lower())
            if source is None:
                failures.append(f"{tf}:OHLC_COLUMN_MISSING:{name}")
            else:
                colmap[name] = source
        if len(colmap) != 4:
            continue
        for name, source in colmap.items():
            x[name] = pd.to_numeric(x[source], errors="coerce")
        bad_finite = x[["Open", "High", "Low", "Close"]].isna().any(axis=1)
        numeric = x[["Open", "High", "Low", "Close"]].to_numpy(dtype=float)
        bad_finite |= ~np.isfinite(numeric).all(axis=1)
        bad_range = (x["High"] < x[["Open", "Close"]].max(axis=1)) | (x["Low"] > x[["Open", "Close"]].min(axis=1)) | (x["High"] < x["Low"])
        if bool(bad_finite.any()):
            failures.append(f"{tf}:NONFINITE_OR_MISSING_OHLC_ROWS:{int(bad_finite.sum())}")
        if bool(bad_range.any()):
            failures.append(f"{tf}:OHLC_RANGE_INCONSISTENCY:{int(bad_range.sum())}")
        if bool((x[["Open", "High", "Low", "Close"]] <= 0).any(axis=None)):
            failures.append(f"{tf}:NONPOSITIVE_PRICE")

        partial_col = lookup.get("ispartialbar")
        if partial_col is not None:
            def _strict_bool(value):
                if isinstance(value, (bool, np.bool_)):
                    return bool(value)
                token = str(value).strip().lower()
                if token in {"true", "1", "yes", "partial"}: return True
                if token in {"false", "0", "no", "complete", "completed"}: return False
                return None
            parsed_partial = [_strict_bool(v) for v in x[partial_col].tolist()]
            if any(v is None for v in parsed_partial):
                failures.append(f"{tf}:PARTIAL_BAR_FLAG_UNPARSEABLE")
            elif any(parsed_partial):
                failures.append(f"{tf}:PARTIAL_BAR_PRESENT")
        bar_status_col = lookup.get("barstatus")
        if bar_status_col is not None:
            values = {str(v).strip().upper() for v in x[bar_status_col].dropna().tolist()}
            if values - {"COMPLETED", "COMPLETE", "CLOSED"}:
                failures.append(f"{tf}:NONCOMPLETED_BAR_STATUS_PRESENT")

        x["CandleEnd"] = idx
        x["Timestamp"] = idx.tz_convert("Asia/Kolkata").astype(str)
        x["IsPartialBar"] = False
        vol_col = lookup.get("volume")
        if vol_col is not None:
            x["Volume"] = pd.to_numeric(x[vol_col], errors="coerce")
        elif "Volume" not in x:
            x["Volume"] = np.nan
        canonical = x[["CandleEnd", "Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"]].copy()
        full[tf] = canonical.reset_index(drop=True)
        cutoff_mask = canonical["CandleEnd"] <= cutoff
        before = canonical.loc[cutoff_mask].copy().reset_index(drop=True)
        future_count = int((~cutoff_mask).sum())
        if len(before) < int(minimum_bars):
            failures.append(f"{tf}:INSUFFICIENT_COMPLETED_BARS:{len(before)}<{minimum_bars}")
        admitted[tf] = before
        admitted_hash_rows = [[pd.Timestamp(ts).isoformat(), float(o), float(h), float(l), float(c)] for ts, o, h, l, c in zip(
            before["CandleEnd"], before["Open"], before["High"], before["Low"], before["Close"])]
        full_hash_rows = [[pd.Timestamp(ts).isoformat(), float(o), float(h), float(l), float(c)] for ts, o, h, l, c in zip(
            canonical["CandleEnd"], canonical["Open"], canonical["High"], canonical["Low"], canonical["Close"])]
        hashes[tf] = _sha256(admitted_hash_rows)
        full_hash = _sha256(full_hash_rows)
        declared_hash = str(meta.get("source_frame_sha256") or "").strip().lower()
        source_attestation = "PASS" if declared_hash and declared_hash == full_hash else "UNVERIFIED"
        audits[tf] = {
            "status": "PASS" if len(before) >= int(minimum_bars) and not bad_finite.any() and not bad_range.any() else "BLOCKED",
            "source_reference": source_ref,
            "data_source_authority": source_authority,
            "timestamp_semantics": semantics,
            "bar_status_attestation": bar_status,
            "source_rows": int(len(canonical)),
            "admitted_as_of_rows": int(len(before)),
            "future_rows_excluded": future_count,
            "last_source_candle_end": idx[-1].isoformat() if len(idx) else None,
            "last_admitted_candle_end": before["CandleEnd"].iloc[-1].isoformat() if len(before) else None,
            "source_frame_sha256": hashes[tf],
            "full_source_frame_sha256": full_hash,
            "declared_source_frame_sha256": declared_hash or None,
            "source_hash_attestation": source_attestation,
            "caller_data_mutated": False,
            "auto_sort": False,
            "deduplication": False,
            "synthetic_bars": False,
        }

    if failures:
        raise ValueError("INGRESS_BLOCKED:" + ";".join(sorted(set(failures))))
    return admitted, full, audits, hashes


def _validate_structural_source_binding(
    state: Mapping[str, Any], *, expected: Mapping[str, Any]
) -> dict[str, Any]:
    """Require externally canonical structural evidence bound to exact admitted bytes."""
    binding = state.get("source_binding") if isinstance(state.get("source_binding"), Mapping) else {}
    mismatches = [key for key, value in expected.items() if binding.get(key) != value]
    authority = str(state.get("canonical_structure_authority") or "").upper()
    source_ref = str(state.get("canonical_structure_source_reference") or "").strip()
    allowed = {"CSEA-1.0", "APPROVED_EXTERNAL_CANONICAL_PROVIDER"}
    blockers = []
    if mismatches:
        blockers.append("STRUCTURAL_SOURCE_BINDING_MISMATCH")
    if authority not in allowed:
        blockers.append("STRUCTURAL_CANONICAL_AUTHORITY_NOT_APPROVED")
    if not source_ref:
        blockers.append("STRUCTURAL_CANONICAL_SOURCE_REFERENCE_MISSING")
    return {"status": "PASS" if not blockers else "BLOCKED", "blockers": blockers,
            "binding_mismatches": mismatches, "authority": authority or None,
            "source_reference": source_ref or None}


def _load_path_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"MODULE_LOAD_FAILED:{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _validate_walkforward_policy(
    frames: Mapping[str, pd.DataFrame],
    cutoffs: Sequence[Any],
    policy: Mapping[str, Any],
    exchange: str,
    source_root: Optional[Path] = None,
    ch2_build_input: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    required = {"schema", "policy_reference", "minimum_folds", "minimum_scored_branches",
                "minimum_priced_branches", "max_median_abs_target_point_error_pct",
                "max_p90_abs_target_point_error_pct", "minimum_target_zone_accuracy_rate",
                "target_zone_tolerance_pct"}
    missing = sorted(required - set(policy))
    if missing:
        return {"status": "BLOCKED", "reason": "VALIDATION_POLICY_INCOMPLETE", "missing": missing}
    if policy.get("schema") != "NEOWAVE_MARKET_VALIDATION_POLICY_V1" or not str(policy.get("policy_reference") or "").strip():
        return {"status": "BLOCKED", "reason": "VALIDATION_POLICY_SCHEMA_OR_REFERENCE_INVALID"}
    integer_fields = ["minimum_folds", "minimum_scored_branches", "minimum_priced_branches"]
    for field in integer_fields:
        value = policy.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            return {"status": "BLOCKED", "reason": f"VALIDATION_POLICY_INVALID_INTEGER:{field}"}
    if not isinstance(cutoffs, Sequence) or isinstance(cutoffs, (str, bytes)) or len(cutoffs) < policy["minimum_folds"]:
        return {"status": "BLOCKED", "reason": "INSUFFICIENT_WALK_FORWARD_FOLDS"}
    try:
        parsed = [_parse_aware(x, "validation_cutoff") for x in cutoffs]
    except Exception as exc:
        return {"status": "BLOCKED", "reason": str(exc)}
    if parsed != sorted(parsed) or len(set(parsed)) != len(parsed):
        return {"status": "BLOCKED", "reason": "VALIDATION_CUTOFFS_NOT_STRICTLY_INCREASING_UNIQUE"}
    last_by_tf = [pd.Timestamp(df["CandleEnd"].iloc[-1]).tz_convert("UTC") for df in frames.values() if not df.empty]
    if not last_by_tf or any(c >= max(last_by_tf) for c in parsed):
        return {"status": "BLOCKED", "reason": "VALIDATION_CUTOFF_HAS_NO_LATER_OUTCOME_DATA"}
    numeric_fields = ["max_median_abs_target_point_error_pct", "max_p90_abs_target_point_error_pct",
                      "minimum_target_zone_accuracy_rate", "target_zone_tolerance_pct"]
    for field in numeric_fields:
        value = _float(policy.get(field))
        if value is None or value < 0:
            return {"status": "BLOCKED", "reason": f"VALIDATION_POLICY_INVALID:{field}"}
    if float(policy["minimum_target_zone_accuracy_rate"]) > 1:
        return {"status": "BLOCKED", "reason": "TARGET_ZONE_RATE_MUST_BE_FRACTION_0_TO_1"}

    def forecast_builder(*, frames, analysis_cutoff):
        if not isinstance(ch2_build_input, Mapping):
            return {"status": "BLOCKED_CH2_REQUIRED_INGRESS", "blockers": ["CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED"], "timeframes": []}
        fold_bundle = build_ch2_contract(frames, ch2_build_input, analysis_cutoff)
        fold_check = verify_ch2_contract(fold_bundle)
        if fold_check.get("status") != "PASS":
            return {"status": "BLOCKED_CH2_REQUIRED_INGRESS", "blockers": ["CH2_FOLD_REPLAY_VERIFICATION_FAILED"], "timeframes": []}
        fold_sde = discover_analytical_series(fold_bundle)
        return build_recursive_mtf_forecast(frames=frames, analysis_cutoff=analysis_cutoff, exchange=exchange,
            precomputed_sde=fold_sde, ch2_bundle=fold_bundle)
    walk = run_walk_forward(frames=frames, cutoffs=cutoffs, forecast_builder=forecast_builder)
    walk_replay = run_walk_forward(frames=frames, cutoffs=cutoffs, forecast_builder=forecast_builder)
    walk_repeat_hash = _sha256(walk_replay)
    walk_hash = _sha256(walk)
    walk_deterministic = walk_hash == walk_repeat_hash
    diagnostics = walk.get("target_accuracy_diagnostics") or {}
    blockers = []
    if not walk_deterministic:
        blockers.append("WALK_FORWARD_REPLAY_DIGEST_MISMATCH")
    if walk.get("fold_count", 0) < int(policy["minimum_folds"]):
        blockers.append("WALK_FORWARD_FOLD_COUNT_BELOW_POLICY")
    # Sum scored branches only from completed folds.
    scored = sum(int((fold.get("scored") or {}).get("scored_branch_count") or 0) for fold in walk.get("folds") or [])
    priced = int(diagnostics.get("priced_branch_count") or 0)
    median = diagnostics.get("median_abs_target_point_error_pct")
    p90 = diagnostics.get("p90_abs_target_point_error_pct")
    zone_rate = diagnostics.get("branches_within_zone_tolerance_rate")
    if scored < int(policy["minimum_scored_branches"]): blockers.append("SCORED_BRANCH_COUNT_BELOW_POLICY")
    if priced < int(policy["minimum_priced_branches"]): blockers.append("PRICED_BRANCH_COUNT_BELOW_POLICY")
    if not isinstance(median, (int, float)) or median > float(policy["max_median_abs_target_point_error_pct"]): blockers.append("MEDIAN_TARGET_ERROR_POLICY_FAILED_OR_UNAVAILABLE")
    if not isinstance(p90, (int, float)) or p90 > float(policy["max_p90_abs_target_point_error_pct"]): blockers.append("P90_TARGET_ERROR_POLICY_FAILED_OR_UNAVAILABLE")
    if not isinstance(zone_rate, (int, float)) or zone_rate < float(policy["minimum_target_zone_accuracy_rate"]): blockers.append("TARGET_ZONE_ACCURACY_POLICY_FAILED_OR_UNAVAILABLE")
    # A caller-provided threshold dictionary is not, by itself, an approved
    # certification policy. It must match the locally pinned approval registry.
    registry_root = Path(source_root).resolve() if source_root else RUNTIME_ROOT.resolve()
    registry_path = registry_root / "qualification" / "NEOWAVE_CERTIFICATION_POLICY_REGISTRY.json"
    registry = {}
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except Exception:
        blockers.append("CERTIFICATION_POLICY_REGISTRY_UNAVAILABLE")
    policy_digest = _sha256(policy)
    if registry.get("schema") != "NEOWAVE_CERTIFICATION_POLICY_REGISTRY_V1" or registry.get("status") != "APPROVED":
        blockers.append("MARKET_VALIDATION_POLICY_NOT_APPROVED_IN_REGISTRY")
    elif registry.get("market_validation_policy_sha256") != policy_digest:
        blockers.append("MARKET_VALIDATION_POLICY_HASH_NOT_REGISTERED")
    if not str(registry.get("approval_reference") or "").strip():
        blockers.append("MARKET_VALIDATION_POLICY_APPROVAL_REFERENCE_MISSING")
    return {"status": "PASS" if not blockers else "BLOCKED", "blockers": sorted(set(blockers)),
            "policy_reference": policy["policy_reference"], "policy_sha256": policy_digest,
            "policy_registry": {"path": str(registry_path), "status": registry.get("status"),
                "approval_reference": registry.get("approval_reference")},
            "walk_forward": walk, "determinism": {"repeat_identical": walk_deterministic,
                "first_sha256": walk_hash, "repeat_sha256": walk_repeat_hash},
            "measured": {"fold_count": walk.get("fold_count"),
                "scored_branch_count": scored, "priced_branch_count": priced,
                "median_abs_target_point_error_pct": median,
                "p90_abs_target_point_error_pct": p90,
                "branches_within_zone_tolerance_rate": zone_rate,
                "target_zone_tolerance_pct": float(policy["target_zone_tolerance_pct"])},
            "statistical_limitation": "Rolling folds and timeframes may overlap; these metrics are deterministic diagnostics, not independent Bernoulli trials, calibrated probabilities, tick fills or trading returns."}


def _verify_ch2_to_admitted_ohlc_alignment(
    ch2_bundle: Mapping[str, Any], sde_result: Mapping[str, Any], admitted_frames: Mapping[str, pd.DataFrame]
) -> dict[str, Any]:
    """Check the exact point-index correspondence used by downstream CSEA/CH3.

    Chapter 2 is allowed to construct a different aggregation cadence.  The
    present CSEA/CH3 runtime is still indexed against one admitted OHLC row per
    SDE point, so mismatched counts/timestamps/ranges block that handoff rather
    than borrowing source-row indices as target-bar indices.
    """
    issues: list[str] = []
    results: dict[str, Any] = {}
    ledgers = sde_result.get("timeframes") if isinstance(sde_result.get("timeframes"), Mapping) else {}
    for tf in REQUIRED_TIMEFRAMES:
        frame = admitted_frames.get(tf)
        ledger = ledgers.get(tf) if isinstance(ledgers, Mapping) else None
        points = ledger.get("ch2_analytical_points") if isinstance(ledger, Mapping) else None
        if not isinstance(frame, pd.DataFrame) or not isinstance(points, list):
            issues.append(f"{tf}:ANALYTICAL_POINT_OR_ADMITTED_FRAME_MISSING")
            continue
        if len(points) != len(frame) or ledger.get("ch2_point_count") != len(frame):
            issues.append(f"{tf}:POINT_BAR_COUNT_MISMATCH:points={len(points)}:bars={len(frame)}")
            continue
        if "CandleEnd" not in frame.columns:
            issues.append(f"{tf}:CANDLE_END_MISSING")
            continue
        times = pd.to_datetime(frame["CandleEnd"], errors="coerce", utc=True)
        hi = pd.to_numeric(frame["High"], errors="coerce")
        lo = pd.to_numeric(frame["Low"], errors="coerce")
        aligned = True
        for i, point in enumerate(points):
            ptime = pd.to_datetime(point.get("timestamp"), errors="coerce", utc=True)
            try:
                price = float(point.get("price")); high = float(hi.iloc[i]); low = float(lo.iloc[i])
            except (TypeError, ValueError):
                issues.append(f"{tf}:INVALID_POINT_OR_BAR_PRICE:{i}")
                aligned = False
                break
            if pd.isna(ptime) or pd.isna(times.iloc[i]) or ptime != times.iloc[i]:
                issues.append(f"{tf}:POINT_TIMESTAMP_INDEX_MISMATCH:{i}")
                aligned = False
                break
            tolerance = max(1e-9, abs(price) * 1e-12)
            if not (low - tolerance <= price <= high + tolerance):
                issues.append(f"{tf}:ANALYTICAL_PRICE_OUTSIDE_ADMITTED_BAR_RANGE:{i}")
                aligned = False
                break
        results[tf] = {"point_count": len(points), "admitted_bar_count": len(frame),
                       "timestamp_index_aligned": aligned, "raw_bar_range_check": aligned}
    return {"status": "PASS" if not issues and set(results) == set(REQUIRED_TIMEFRAMES) else "BLOCKED",
            "issues": issues, "timeframes": results,
            "policy": "EXACT_ONE_TO_ONE_POINT_TO_ADMITTED_OHLC_INDEX_BINDING_REQUIRED_FOR_CSEA_CH3"}


def _validate_ch2_instrument_binding(build_input: Mapping[str, Any], instrument: Mapping[str, Any]) -> None:
    source = build_input.get("source_manifest") if isinstance(build_input, Mapping) else None
    if not isinstance(source, Mapping):
        raise ValueError("CH2_SOURCE_MANIFEST_REQUIRED")
    if str(source.get("exchange") or "").upper() != str(instrument.get("exchange") or "").upper():
        raise ValueError("CH2_SOURCE_EXCHANGE_MISMATCH")
    def token(value: Any) -> str:
        return "".join(c for c in str(value or "").upper() if c.isalnum())
    if token(source.get("instrument_symbol")) != token(instrument.get("symbol")):
        raise ValueError("CH2_SOURCE_INSTRUMENT_SYMBOL_MISMATCH")


def run_integrated_analysis(
    *,
    frames: Mapping[str, pd.DataFrame],
    instrument: Mapping[str, Any],
    analysis_cutoff: Any,
    timeframe_metadata: Mapping[str, Mapping[str, Any]],
    source_root: Optional[str | Path] = None,
    minimum_bars_per_timeframe: int = 32,
    certification_requests: Optional[Mapping[str, Mapping[str, Any]]] = None,
    structural_states: Optional[Mapping[str, Mapping[str, Any]]] = None,
    validation_cutoffs: Optional[Sequence[Any]] = None,
    validation_policy: Optional[Mapping[str, Any]] = None,
    ch2_build_input: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Run the integrated analysis. It never manufactures absent certification evidence."""
    caller_hashes_before = {tf: _sha256(df.to_dict(orient="split")) for tf, df in frames.items() if isinstance(df, pd.DataFrame)}
    safe_instrument = deepcopy(dict(instrument)) if isinstance(instrument, Mapping) else {}
    report: dict[str, Any] = {"engine": VERSION, "status": "BLOCKED", "certification_status": "BLOCKED",
        "authority": CERTIFICATION_AUTHORITY, "structural_mutation_allowed": False,
        "sde_promotion_allowed": False, "instrument": safe_instrument,
        "blockers": [], "warnings": [], "timeframes": {}, "software_integrity": {},
        "market_performance_validation": {"status": "BLOCKED", "reason": "NOT_RUN"}}
    try:
        cutoff = _parse_aware(analysis_cutoff, "analysis_cutoff")
        if not isinstance(instrument, Mapping) or not str(instrument.get("symbol") or "").strip() or not str(instrument.get("exchange") or "").strip():
            raise ValueError("INSTRUMENT_SYMBOL_AND_EXCHANGE_REQUIRED")
        exchange = str(instrument.get("exchange")).upper()
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("UNSUPPORTED_EXCHANGE")
        assert_architecture()
        admitted_frames, full_frames, ingress_audit, frame_hashes = _normalise_input_frames(
            frames, timeframe_metadata, cutoff, minimum_bars_per_timeframe)
    except Exception as exc:
        report["blockers"].append(str(exc))
        report["data_ingress"] = {"status": "BLOCKED"}
        report["payload_sha256"] = _sha256({k: v for k, v in report.items() if k != "payload_sha256"})
        return report

    # Source/DNA integrity is a prerequisite, not an outcome-dependent claim.
    root = Path(source_root).resolve() if source_root else RUNTIME_ROOT.resolve()
    lock = verify_lock(root, root / "DNA_LOCK.json")
    corpus = verify_corpus_integrity(root)
    try:
        ch3_audit = build_ch3_source_parity_audit(root)
    except Exception as exc:
        ch3_audit = {"status": "FAIL", "error": type(exc).__name__, "detail": str(exc)[:300]}
    report["software_integrity"] = {"dna_lock": lock, "source_corpus": corpus,
                                    "chapter3_source_parity": {k: ch3_audit.get(k) for k in (
                                        "status", "full_source_parity_complete", "page_count", "figure_count",
                                        "r1_r5_executable_predicate_count", "r6_r7_executable_predicate_count",
                                        "position_indicator_template_count")}}
    if lock.get("status") != "PASS": report["blockers"].append("DNA_LOCK_NOT_PASS")
    if corpus.get("status") != "PASS": report["blockers"].append("SOURCE_CORPUS_INTEGRITY_NOT_PASS")
    if not ch3_audit.get("full_source_parity_complete"):
        report["blockers"].append("CHAPTER3_SOURCE_PARITY_NOT_COMPLETE")
    if any(a.get("source_hash_attestation") != "PASS" for a in ingress_audit.values()):
        report["blockers"].append("SOURCE_DATA_HASH_ATTESTATION_NOT_PASS")
    source_registry_path = root / "qualification" / "NEOWAVE_DATA_SOURCE_REGISTRY.json"
    try:
        source_registry = json.loads(source_registry_path.read_text(encoding="utf-8"))
    except Exception:
        source_registry = {}
    source_registry_approved = (source_registry.get("schema") == "NEOWAVE_DATA_SOURCE_REGISTRY_V1"
        and source_registry.get("status") == "APPROVED"
        and bool(str(source_registry.get("approval_reference") or "").strip()))
    for tf, audit in ingress_audit.items():
        authority = audit.get("data_source_authority")
        approved_authorities = source_registry.get("approved_authorities") if isinstance(source_registry.get("approved_authorities"), Mapping) else {}
        authority_record = approved_authorities.get(authority) if isinstance(approved_authorities, Mapping) else None
        prefixes = authority_record.get("source_reference_prefixes") if isinstance(authority_record, Mapping) else None
        ref = str(audit.get("source_reference") or "")
        prefix_match = isinstance(prefixes, list) and bool(prefixes) and any(
            isinstance(prefix, str) and prefix and ref.startswith(prefix) for prefix in prefixes)
        authority_pass = bool(source_registry_approved and isinstance(authority_record, Mapping)
                              and authority_record.get("status") == "APPROVED"
                              and str(authority_record.get("approval_reference") or "").strip()
                              and prefix_match)
        audit["data_source_registry_status"] = "PASS" if authority_pass else "BLOCKED"
        audit["data_source_registry_reference"] = (authority_record or {}).get("approval_reference") if isinstance(authority_record, Mapping) else None
    if any(a.get("data_source_registry_status") != "PASS" for a in ingress_audit.values()):
        report["blockers"].append("DATA_SOURCE_AUTHORITY_NOT_APPROVED_IN_REGISTRY")

    report["software_integrity"]["data_source_registry"] = {"status": source_registry.get("status"),
        "schema": source_registry.get("schema"), "approval_reference": source_registry.get("approval_reference")}
    policy_registry_path = root / "qualification" / "NEOWAVE_CERTIFICATION_POLICY_REGISTRY.json"
    try:
        policy_registry = json.loads(policy_registry_path.read_text(encoding="utf-8"))
    except Exception:
        policy_registry = {}
    report["software_integrity"]["market_validation_policy_registry"] = {"status": policy_registry.get("status"),
        "schema": policy_registry.get("schema"), "approval_reference": policy_registry.get("approval_reference")}
    if policy_registry.get("schema") != "NEOWAVE_CERTIFICATION_POLICY_REGISTRY_V1" or policy_registry.get("status") != "APPROVED":
        report["blockers"].append("CERTIFICATION_POLICY_REGISTRY_NOT_APPROVED")

    report["data_ingress"] = {"status": "PASS", "analysis_cutoff": cutoff.isoformat(),
                              "timeframes": ingress_audit, "source_frame_sha256": frame_hashes,
                              "immutable_cutoff_applied_once": True, "future_rows_used_for_analysis": 0}
    report["source_data_manifest"] = {"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1",
        "instrument": deepcopy(dict(instrument)), "analysis_cutoff": cutoff.isoformat(),
        "timeframe_hashes": frame_hashes,
        "timeframe_full_source_hashes": {tf: ingress_audit[tf].get("full_source_frame_sha256") for tf in REQUIRED_TIMEFRAMES},
        "timeframe_sources": {tf: (timeframe_metadata.get(tf) or {}).get("source_reference") for tf in REQUIRED_TIMEFRAMES},
        "timeframe_source_authorities": {tf: (timeframe_metadata.get(tf) or {}).get("data_source_authority") for tf in REQUIRED_TIMEFRAMES},
        "status": "READY" if all(a.get("source_hash_attestation") == "PASS" for a in ingress_audit.values()) else "PROVISIONAL"}
    report["source_data_manifest"]["manifest_sha256"] = _sha256(report["source_data_manifest"])

    # Chapter 2 is a mandatory governed analytical-price ingress. Build from the
    # untouched caller frames (including future/partial rows) before handing any
    # analytical point to SDE. There is no raw-OHLC discovery fallback here.
    if not isinstance(ch2_build_input, Mapping):
        report["blockers"].append("CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED")
        report["ch2_price_series_ingress"] = {"status": "BLOCKED", "reason": "CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED",
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False}
        report["payload_sha256"] = _sha256({k: v for k, v in report.items() if k != "payload_sha256"})
        return report
    try:
        _validate_ch2_instrument_binding(ch2_build_input, instrument)
        ch2_bundle = build_ch2_contract(frames, ch2_build_input, cutoff)
        ch2_verification = verify_ch2_contract(ch2_bundle)
        if ch2_verification.get("status") != "PASS":
            raise ValueError("CH2_REPLAY_VERIFICATION_FAILED:" + ";".join(ch2_verification.get("errors") or []))
        report["ch2_price_series_ingress"] = {
            "status": "PASS_CONTENT_BINDING_ONLY", "engine": ch2_bundle["receipt"].get("engine"),
            "receipt_sha256": ch2_bundle["receipt"].get("receipt_sha256"),
            "raw_dataset_sha256_by_timeframe": deepcopy(ch2_bundle["receipt"].get("raw_dataset_sha256_by_timeframe")),
            "series_sha256_by_timeframe": deepcopy(ch2_bundle["receipt"].get("series_sha256_by_timeframe")),
            "point_count_by_timeframe": deepcopy(ch2_bundle["receipt"].get("point_count_by_timeframe")),
            "verification": ch2_verification, "provider_authenticated": False,
            "canonical_selection": None, "certification_authority": "NONE",
            "final_lock_permitted": False, "structural_mutation_allowed": False}
    except Exception as exc:
        report["blockers"].append(f"CH2_INGRESS_FAILURE:{type(exc).__name__}:{str(exc)[:300]}")
        report["ch2_price_series_ingress"] = {"status": "BLOCKED", "reason": str(exc)[:300],
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False}
        report["payload_sha256"] = _sha256({k: v for k, v in report.items() if k != "payload_sha256"})
        return report

    # Deterministic native CH2→SDE discovery is replayed in-process and must
    # produce exactly the same digest.  Only the one-price vector is analyzed.
    try:
        sde_first = discover_analytical_series(ch2_bundle)
        sde_second = discover_analytical_series(ch2_bundle)
    except Exception as exc:
        report["blockers"].append(f"SDE_DISCOVERY_RUNTIME_FAILURE:{type(exc).__name__}:{str(exc)[:240]}")
        report["status"] = "BLOCKED"
        report["certification_status"] = "BLOCKED"
        report["payload_sha256"] = _sha256({k: v for k, v in report.items() if k != "payload_sha256"})
        return report
    sde_deterministic = (sde_first.get("determinism_sha256") == sde_second.get("determinism_sha256"))
    try:
        assert_sde_boundary(sde_first)
    except Exception as exc:
        report["blockers"].append(f"SDE_BOUNDARY:{type(exc).__name__}:{str(exc)}")
    if not sde_deterministic:
        report["blockers"].append("SDE_REPEAT_DIGEST_MISMATCH")
    ch2_alignment = _verify_ch2_to_admitted_ohlc_alignment(ch2_bundle, sde_first, admitted_frames)
    report["ch2_sde_ohlc_alignment"] = ch2_alignment
    if ch2_alignment.get("status") != "PASS":
        report["blockers"].append("CH2_SDE_OHLC_INDEX_ALIGNMENT_MISMATCH")
        report["status"] = "BLOCKED"
        report["certification_status"] = "BLOCKED"
        report["payload_sha256"] = _sha256({k: v for k, v in report.items() if k != "payload_sha256"})
        return report
    report["sde_discovery"] = {"engine": sde_first.get("engine"), "capability_version": sde_first.get("capability_version"),
        "status": sde_first.get("status"), "determinism_sha256": sde_first.get("determinism_sha256"),
        "repeat_determinism_sha256": sde_second.get("determinism_sha256"),
        "repeat_identical": sde_deterministic, "promotion_policy": sde_first.get("promotion_policy"),
        "price_input_contract": sde_first.get("price_input_contract"),
        "ch2_receipt_sha256": sde_first.get("ch2_receipt_sha256"),
        "structural_mutation_allowed": sde_first.get("structural_mutation_allowed"),
        "timeframe_ledger_sha256": {tf: ledger.get("ledger_sha256") for tf, ledger in (sde_first.get("timeframes") or {}).items()}}

    # CSEA-1.0 is the designated OHLC+SDE structural-candidate provider. Execute
    # it independently per timeframe, replay it, and bind the returned candidate
    # state to the exact admitted bars. It never turns a family hypothesis into a
    # certified structure and it does not authorize Level Lock.
    csea_states: dict[str, Any] = {}
    csea_summaries: dict[str, Any] = {}
    try:
        csea_mod = _load_path_module("neowave_integrated_csea_1_0", CSEA_PATH)
    except Exception as exc:
        csea_mod = None
        report["blockers"].append(f"CSEA_RUNTIME_UNAVAILABLE:{type(exc).__name__}:{str(exc)[:200]}")
    if csea_mod is not None:
        for tf in REQUIRED_TIMEFRAMES:
            tf_ledger = (sde_first.get("timeframes") or {}).get(tf)
            if not isinstance(tf_ledger, Mapping):
                csea_summaries[tf] = {"status": "BLOCKED_NO_SDE_LEDGER"}
                continue
            tf_sde = deepcopy(sde_first)
            tf_sde["candidates"] = [c for c in (sde_first.get("candidates") or [])
                                    if isinstance(c, Mapping) and str(c.get("timeframe")) == tf]
            tf_sde["timeframes"] = {tf: deepcopy(tf_ledger)}
            try:
                csea_state = csea_mod.construct(frames={tf: admitted_frames[tf]}, sde=tf_sde,
                    exchange=exchange, symbol=str(instrument.get("symbol")),
                    manifest={"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1", "status": "READY",
                        "instrument": deepcopy(dict(instrument)), "timeframe": tf,
                        "analysis_cutoff": cutoff.isoformat(), "source_data_sha256": frame_hashes[tf]})
                csea_replay = csea_mod.construct(frames={tf: admitted_frames[tf]}, sde=tf_sde,
                    exchange=exchange, symbol=str(instrument.get("symbol")),
                    manifest={"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1", "status": "READY",
                        "instrument": deepcopy(dict(instrument)), "timeframe": tf,
                        "analysis_cutoff": cutoff.isoformat(), "source_data_sha256": frame_hashes[tf]})
                provider_digest = str(csea_state.get("canonical_state_sha256") or "")
                replay_provider_digest = str(csea_replay.get("canonical_state_sha256") or "")
                csea_repeat = bool(provider_digest and provider_digest == replay_provider_digest)
                close_prices = admitted_frames[tf]["Close"].astype(float).tolist()
                close_times = [pd.Timestamp(x).isoformat() for x in admitted_frames[tf]["CandleEnd"].tolist()]
                source_binding = {
                    "schema": "NEOWAVE_STRUCTURAL_SOURCE_BINDING_V1",
                    "symbol": str(instrument.get("symbol")).upper(),
                    "exchange": exchange,
                    "timeframe": tf,
                    "analysis_cutoff": cutoff.isoformat(),
                    "admitted_frame_sha256": frame_hashes[tf],
                    "close_series_sha256": _series_hash(close_prices, close_times),
                }
                if csea_state.get("status") == "CANONICAL_CANDIDATE_STATE_READY" and csea_repeat:
                    # Retain the provider's own pre-binding digest separately and
                    # create an integrated digest that covers our exact source binding.
                    csea_state["csea_provider_state_sha256"] = provider_digest
                    csea_state["source_binding"] = source_binding
                    csea_state["canonical_structure_authority"] = "CSEA-1.0"
                    csea_state["canonical_structure_source_reference"] = (
                        f"csea://{exchange}/{str(instrument.get('symbol')).replace(' ', '%20')}/{tf}/{frame_hashes[tf]}")
                    csea_state.pop("canonical_state_sha256", None)
                    csea_state["integrated_state_sha256"] = csea_mod._sha(csea_state)
                    csea_states[tf] = csea_state
                else:
                    report["blockers"].append(f"{tf}:CSEA_CANDIDATE_STATE_OR_REPLAY_NOT_READY")
                csea_summaries[tf] = {
                    "engine": csea_state.get("engine"), "role": csea_state.get("role"),
                    "status": csea_state.get("status"), "repeat_identical": csea_repeat,
                    "provider_state_sha256": provider_digest or None,
                    "repeat_provider_state_sha256": replay_provider_digest or None,
                    "integrated_state_sha256": csea_state.get("integrated_state_sha256"),
                    "canonical_structure_authority": csea_state.get("canonical_structure_authority"),
                    "canonical_structure_source_reference": csea_state.get("canonical_structure_source_reference"),
                    "canonical_candidate_count": len(csea_state.get("pattern_candidates") or []),
                    "monowave_count": len(csea_state.get("monowaves") or []),
                    "primary_timeframe": csea_state.get("primary_timeframe"),
                    "source_binding": source_binding,
                    "promotion_policy": "CANDIDATE_STATE_ONLY_PENDING_CH3_CH12_SCG_MQG",
                    "structural_mutation_allowed": False,
                    "level_lock_authority": "NONE",
                }
                if not csea_repeat:
                    report["blockers"].append(f"{tf}:CSEA_REPLAY_DIGEST_MISMATCH")
            except Exception as exc:
                csea_summaries[tf] = {"status": "FAILED_RUNTIME", "error_type": type(exc).__name__,
                                      "detail": str(exc)[:240]}
                report["blockers"].append(f"{tf}:CSEA_RUNTIME_FAILURE")
    report["csea_structural_construction"] = {
        "engine": "CSEA-1.0", "status": "PASS" if set(csea_states) == set(REQUIRED_TIMEFRAMES) else "PARTIAL",
        "timeframes": csea_summaries,
        "canonical_candidate_states_ready": len(csea_states),
        "required_timeframes": list(REQUIRED_TIMEFRAMES),
        "source_binding_required": True, "repeat_execution_required": True,
        "sde_promotion_allowed": False, "structural_mutation_allowed": False,
        "certification_authority": "CH3_CH12_THEN_SCG_MQG",
        "level_lock_authority": "NONE",
    }
    if set(csea_states) != set(REQUIRED_TIMEFRAMES):
        report["blockers"].append("SIX_TIMEFRAME_CSEA_CANDIDATE_CONSTRUCTION_NOT_COMPLETE")

    # Chapter 3 runs independently for every timeframe. It returns candidate evidence only.
    for tf in REQUIRED_TIMEFRAMES:
        ledger = (sde_first.get("timeframes") or {}).get(tf)
        if not isinstance(ledger, Mapping):
            report["timeframes"][tf] = {"ch3": {"status": "BLOCKED_NO_SDE_LEDGER"}}
            report["blockers"].append(f"{tf}:SDE_LEDGER_MISSING")
            continue
        # Chapter 3 recommends keeping any live rule-identification window to no more
        # than twenty monowaves. Preserve full SDE ledgers separately; pass only the
        # latest twenty chronological L2 waves into this CH3 rule window.
        all_monowaves = ((ledger.get("levels") or {}).get("L2") or {}).get("monowaves") or []
        monowaves = all_monowaves[-20:]
        bar_records = admitted_frames[tf].to_dict(orient="records")
        try:
            ch3 = run_ch3_recursive_pipeline(monowaves=monowaves, timeframe=tf, as_of=cutoff.isoformat(),
                ohlc_bars=bar_records, ohlc_bars_complete=True,
                sde_discovery=sde_first, sde_ohlc_bars=admitted_frames[tf])
            ch3_replay = run_ch3_recursive_pipeline(monowaves=monowaves, timeframe=tf, as_of=cutoff.isoformat(),
                ohlc_bars=bar_records, ohlc_bars_complete=True,
                sde_discovery=sde_first, sde_ohlc_bars=admitted_frames[tf])
            stable_keys = ("engine", "status", "context_count", "untestable_window_count", "rule_contexts",
                           "observation_audit", "wave_admission_audit", "source_snapshot_sha256", "authority", "structural_mutation_allowed")
            ch3_hash = _sha256({k: ch3.get(k) for k in stable_keys})
            ch3_replay_hash = _sha256({k: ch3_replay.get(k) for k in stable_keys})
            ch3_repeat_identical = ch3_hash == ch3_replay_hash
            if not ch3_repeat_identical:
                report["blockers"].append(f"{tf}:CH3_REPLAY_DIGEST_MISMATCH")
            ch3_summary = {"engine": ch3.get("engine"), "status": ch3.get("status"),
                "context_count": ch3.get("context_count"), "untestable_window_count": ch3.get("untestable_window_count"),
                "rule_context_count": len(ch3.get("rule_contexts") or []),
                "source_snapshot_sha256": ch3.get("source_snapshot_sha256"),
                "wave_admission_audit": ch3.get("wave_admission_audit"),
                "repeat_identical": ch3_repeat_identical, "first_stable_sha256": ch3_hash,
                "repeat_stable_sha256": ch3_replay_hash,
                "authority": ch3.get("authority"), "structural_mutation_allowed": ch3.get("structural_mutation_allowed")}
        except Exception as exc:
            ch3_summary = {"status": "FAILED_RUNTIME", "error_type": type(exc).__name__, "detail": str(exc)[:300]}
            report["blockers"].append(f"{tf}:CH3_PIPELINE_RUNTIME_FAILURE")
        report["timeframes"][tf] = {"sde_ledger_sha256": ledger.get("ledger_sha256"),
                                    "sde_l2_monowaves": len(monowaves),
                                    "csea_candidate_state": csea_summaries.get(tf),
                                    "csea_handoff_policy": "SAME_TIMEFRAME_SOURCE_BOUND_CANDIDATE_CONTEXT; NO_FAMILY_OR_DEGREE_PROMOTION",
                                    "ch3": ch3_summary}

    # MTF forecasts remain provisional and carry their own payload digest.
    try:
        forecast = build_recursive_mtf_forecast(frames=full_frames, analysis_cutoff=cutoff.isoformat(), exchange=exchange,
            precomputed_sde=sde_first, ch2_bundle=ch2_bundle)
        forecast_replay = build_recursive_mtf_forecast(frames=full_frames, analysis_cutoff=cutoff.isoformat(), exchange=exchange,
            precomputed_sde=sde_first, ch2_bundle=ch2_bundle)
    except Exception as exc:
        forecast = {"status": "BLOCKED", "timeframes": [], "error_type": type(exc).__name__, "detail": str(exc)[:240]}
        forecast_replay = forecast
        report["blockers"].append("MTF_FORECAST_RUNTIME_FAILURE")
    forecast_digest_ok = forecast.get("payload_sha256") == forecast_payload_sha256(forecast) if forecast.get("payload_sha256") else False
    forecast_repeat_identical = forecast.get("payload_sha256") == forecast_replay.get("payload_sha256")
    if not forecast_repeat_identical:
        report["blockers"].append("MTF_FORECAST_REPLAY_DIGEST_MISMATCH")
    report["mtf_forecast"] = {"engine": forecast.get("engine"), "status": forecast.get("status"),
        "forecast_coverage_status": forecast.get("forecast_coverage_status"),
        "payload_sha256": forecast.get("payload_sha256"), "payload_digest_valid": forecast_digest_ok,
        "repeat_identical": forecast_repeat_identical, "repeat_payload_sha256": forecast_replay.get("payload_sha256"),
        "timeframes": [{"timeframe": x.get("timeframe"), "status": x.get("status"),
            "has_current_leg": isinstance(x.get("current_leg"), Mapping),
            "current_forecast_eligible": x.get("current_forecast_eligible"),
            "primary": x.get("primary"), "alternate": x.get("alternate")}
            for x in forecast.get("timeframes") or []],
        "authority": forecast.get("authority"), "structural_mutation_allowed": forecast.get("structural_mutation_allowed"),
        "calibration_status": (forecast.get("forecast_policy") or {}).get("calibration_status")}
    if not forecast_digest_ok:
        report["blockers"].append("MTF_FORECAST_PAYLOAD_DIGEST_INVALID")

    forecast_map = {str(x.get("timeframe")): x for x in forecast.get("timeframes") or [] if isinstance(x, Mapping)}
    try:
        degree_tree = build_recursive_degree_tree(records=forecast_map, ledgers=sde_first.get("timeframes") or {},
            timeframe_order=TREE_TIMEFRAME_ORDER, analysis_cutoff=cutoff.isoformat())
        degree_tree_replay = build_recursive_degree_tree(records=forecast_map, ledgers=sde_first.get("timeframes") or {},
            timeframe_order=TREE_TIMEFRAME_ORDER, analysis_cutoff=cutoff.isoformat())
    except Exception as exc:
        degree_tree = {"engine": None, "status": "BLOCKED", "nodes": [], "links": [], "payload_sha256": None,
                       "error_type": type(exc).__name__}
        degree_tree_replay = degree_tree
        report["blockers"].append("RECURSIVE_DEGREE_TREE_RUNTIME_FAILURE")
    degree_tree_repeat_identical = bool(degree_tree.get("payload_sha256") and
        degree_tree.get("payload_sha256") == degree_tree_replay.get("payload_sha256"))
    if not degree_tree_repeat_identical:
        report["blockers"].append("DEGREE_TREE_REPLAY_DIGEST_MISMATCH")
    report["recursive_degree_tree"] = {"engine": degree_tree.get("engine"), "status": degree_tree.get("status"),
        "repeat_identical": degree_tree_repeat_identical, "repeat_payload_sha256": degree_tree_replay.get("payload_sha256"),
        "nodes": len(degree_tree.get("nodes") or []), "links": len(degree_tree.get("links") or []),
        "noncanonical": True, "structural_mutation_allowed": False,
        "payload_sha256": degree_tree.get("payload_sha256")}

    # Per-timeframe certifier, SCG, NRVE and DG. Every structural window/evidence object is explicit.
    requests = certification_requests or {}
    # Caller-supplied canonical states override the integrated CSEA candidate
    # states only when they carry the required exact source binding and provider
    # authority. Otherwise CSEA supplies the per-timeframe candidate state.
    states = dict(csea_states)
    if isinstance(structural_states, Mapping):
        states.update({str(tf).upper(): state for tf, state in structural_states.items() if isinstance(state, Mapping)})
    cert_results: dict[str, Any] = {}
    for tf in REQUIRED_TIMEFRAMES:
        req = requests.get(tf) if isinstance(requests.get(tf), Mapping) else None
        state = states.get(tf) if isinstance(states.get(tf), Mapping) else None
        if not req or not state:
            reason = "EXPLICIT_L1_L20_CERTIFICATION_REQUEST_MISSING" if state and not req else (
                "CANONICAL_STRUCTURAL_STATE_MISSING" if req and not state else
                "EXPLICIT_L1_L20_REQUEST_AND_STRUCTURAL_STATE_MISSING")
            cert_results[tf] = {"status": "BLOCKED", "reason": reason}
            continue
        series = admitted_frames[tf]
        if ingress_audit[tf].get("source_hash_attestation") != "PASS":
            cert_results[tf] = {"status": "BLOCKED", "reason": "SOURCE_DATA_HASH_ATTESTATION_NOT_PASS"}
            continue
        if ingress_audit[tf].get("data_source_registry_status") != "PASS":
            cert_results[tf] = {"status": "BLOCKED", "reason": "DATA_SOURCE_AUTHORITY_NOT_APPROVED_IN_REGISTRY"}
            continue
        if ingress_audit[tf].get("data_source_authority") not in {"NSE_OFFICIAL", "BSE_OFFICIAL", "APPROVED_LICENSED_PROVIDER", "USER_CANONICAL_DATASET"}:
            cert_results[tf] = {"status": "BLOCKED", "reason": "DATA_SOURCE_AUTHORITY_NOT_APPROVED"}
            continue
        prices = series["Close"].astype(float).tolist()
        times = [pd.Timestamp(x).isoformat() for x in series["CandleEnd"].tolist()]
        series_hash = _series_hash(prices, times)
        # Canonical structure must be bound to this exact instrument, timeframe,
        # immutable cutoff and admitted source series. SDE is not an authority.
        expected_binding = {
            "schema": "NEOWAVE_STRUCTURAL_SOURCE_BINDING_V1",
            "symbol": str(instrument.get("symbol")).upper(),
            "exchange": exchange,
            "timeframe": tf,
            "analysis_cutoff": cutoff.isoformat(),
            "admitted_frame_sha256": frame_hashes[tf],
            "close_series_sha256": series_hash,
        }
        binding_audit = _validate_structural_source_binding(state, expected=expected_binding)
        authority = binding_audit.get("authority")
        source_ref = binding_audit.get("source_reference")
        if binding_audit.get("status") != "PASS":
            cert_results[tf] = {"status": "BLOCKED", "reason": "CANONICAL_STRUCTURE_SOURCE_BINDING_OR_AUTHORITY_INVALID",
                "binding_audit": binding_audit, "source_series_sha256": series_hash}
            continue
        calibration = req.get("calibration_evidence") if isinstance(req.get("calibration_evidence"), Mapping) else {}
        # L17's contract module loads and digest-checks its own release-pinned
        # trust-root file. No trust store is propagated through this runtime.
        _mw_candidate_id = state.get("candidate_id") if isinstance(state.get("candidate_id"), str) else None
        _mw_identity_sha = state.get("ch3_ch4_ch5_candidate_identity_sha256") if isinstance(state.get("ch3_ch4_ch5_candidate_identity_sha256"), str) else None
        _mw_evidence_input = req.get("missing_wave_evidence_input") if isinstance(req.get("missing_wave_evidence_input"), Mapping) else None
        channel = req.get("channel_geometry") if isinstance(req.get("channel_geometry"), Mapping) else {}
        next_evidence = req.get("next_segment_evidence") if isinstance(req.get("next_segment_evidence"), Mapping) else {}
        _neutrality_measurements = req.get("neutrality_measurement_inputs") if isinstance(req.get("neutrality_measurement_inputs"), Mapping) else {}
        _aspect2_engine_inputs = req.get("aspect2_source_engine_inputs") if isinstance(req.get("aspect2_source_engine_inputs"), Mapping) else {}
        # The full six-timeframe CH2/SDE envelope is large. Only attach it when
        # a caller supplies actual measured neutrality work; absence stays
        # UNTESTABLE in the certifier, never a bypass or inferred pass.
        _neutrality_ch2_bundle = ch2_bundle if (_neutrality_measurements or _aspect2_engine_inputs) else None
        _neutrality_sde_evidence = sde_result if (_neutrality_measurements or _aspect2_engine_inputs) else None
        try:
            cert = NeowaveFullCertifier(prices=prices, times=times, proportion_mode="calibrated",
                segment_start=req.get("segment_start"), segment_count=req.get("segment_count"),
                degree=req.get("degree"), previous_impulse_range=req.get("previous_impulse_range"),
                price_per_bar=req.get("price_per_bar"), calibration_evidence=calibration,
                channel_geometry=channel, next_segments=req.get("next_segments") or [],
                next_segment_evidence=next_evidence,
                aspect2_context_evidence=req.get("aspect2_context_evidence") or {},
                aspect2_source_engine_inputs=_aspect2_engine_inputs,
                aspect2_segment_boundaries=req.get("aspect2_segment_boundaries") or {},
                neutrality_ch2_bundle=_neutrality_ch2_bundle,
                neutrality_sde_evidence=_neutrality_sde_evidence,
                neutrality_measurement_inputs=_neutrality_measurements,
                missing_wave_evidence_input=_mw_evidence_input,
                missing_wave_candidate_id=_mw_candidate_id,
                missing_wave_identity_sha256=_mw_identity_sha).run().report()
            cert_replay = NeowaveFullCertifier(prices=prices, times=times, proportion_mode="calibrated",
                segment_start=req.get("segment_start"), segment_count=req.get("segment_count"),
                degree=req.get("degree"), previous_impulse_range=req.get("previous_impulse_range"),
                price_per_bar=req.get("price_per_bar"), calibration_evidence=calibration,
                channel_geometry=channel, next_segments=req.get("next_segments") or [],
                next_segment_evidence=next_evidence,
                aspect2_context_evidence=req.get("aspect2_context_evidence") or {},
                aspect2_source_engine_inputs=_aspect2_engine_inputs,
                aspect2_segment_boundaries=req.get("aspect2_segment_boundaries") or {},
                neutrality_ch2_bundle=_neutrality_ch2_bundle,
                neutrality_sde_evidence=_neutrality_sde_evidence,
                neutrality_measurement_inputs=_neutrality_measurements,
                missing_wave_evidence_input=_mw_evidence_input,
                missing_wave_candidate_id=_mw_candidate_id,
                missing_wave_identity_sha256=_mw_identity_sha).run().report()
        except Exception as exc:
            cert_results[tf] = {"status": "BLOCKED", "reason": "L1_L20_CERTIFIER_RUNTIME_FAILURE",
                "error_type": type(exc).__name__, "detail": str(exc)[:240], "source_series_sha256": series_hash}
            report["blockers"].append(f"{tf}:L1_L20_CERTIFIER_RUNTIME_FAILURE")
            continue
        cert_repeat_identical = _sha256(cert) == _sha256(cert_replay)
        if not cert_repeat_identical:
            report["blockers"].append(f"{tf}:L1_L20_REPLAY_DIGEST_MISMATCH")
        cert_ok = cert.get("final_status") == "CERTIFIED" and bool(cert.get("certified")) and cert["certified"][0].get("certifying") is True
        manifest = {"schema": "NEOWAVE_SOURCE_DATA_MANIFEST_V1", "status": "READY", "instrument": instrument, "timeframe": tf,
                    "analysis_cutoff": cutoff.isoformat(), "source_data_sha256": frame_hashes[tf],
                    "source_series_sha256": series_hash, "canonical_structure_authority": authority,
                    "canonical_structure_source_reference": source_ref}
        try:
            scg = scg_certify(state, manifest)
            nrve = nrve_verify(state)
            dg_inputs = state.get("determinism_inputs") if isinstance(state.get("determinism_inputs"), Mapping) else {}
            dg = determinism_evaluate(state, dsee=dg_inputs.get("dsee"), nrve=nrve,
                tpp=dg_inputs.get("tpp"), ppc=dg_inputs.get("ppc"))
            scg_replay = scg_certify(state, manifest)
            nrve_replay = nrve_verify(state)
            dg_replay = determinism_evaluate(state, dsee=dg_inputs.get("dsee"), nrve=nrve_replay,
                tpp=dg_inputs.get("tpp"), ppc=dg_inputs.get("ppc"))
        except Exception as exc:
            cert_results[tf] = {"status": "BLOCKED", "reason": "STRUCTURAL_GATE_RUNTIME_FAILURE",
                "error_type": type(exc).__name__, "detail": str(exc)[:240], "source_series_sha256": series_hash}
            report["blockers"].append(f"{tf}:STRUCTURAL_GATE_RUNTIME_FAILURE")
            continue
        gate_replays_identical = (_sha256(scg) == _sha256(scg_replay) and _sha256(nrve) == _sha256(nrve_replay)
                                  and _sha256(dg) == _sha256(dg_replay))
        if not gate_replays_identical:
            report["blockers"].append(f"{tf}:SCG_NRVE_DG_REPLAY_DIGEST_MISMATCH")
        cert_results[tf] = {"status": "CERTIFIED" if cert_ok and cert_repeat_identical and gate_replays_identical and scg.get("status") == "CERTIFIED" and dg.get("status") == "PASS" and not nrve.get("mismatches") else "BLOCKED",
            "repeat_identical": cert_repeat_identical and gate_replays_identical,
            "source_series_sha256": series_hash, "canonical_structure_authority": authority,
            "canonical_structure_source_reference": source_ref, "source_binding": expected_binding,
            "source_binding_audit": binding_audit,
            "l1_l20": cert,
            "structural_gate": scg, "numeric_gate": nrve, "determinism_gate": dg,
            "all_gates_pass": bool(cert_ok and scg.get("status") == "CERTIFIED" and dg.get("status") == "PASS" and not nrve.get("mismatches"))}
    report["structural_certification"] = cert_results
    if set(cert_results) != set(REQUIRED_TIMEFRAMES) or any(x.get("status") != "CERTIFIED" for x in cert_results.values()):
        report["blockers"].append("SIX_TIMEFRAME_STRUCTURAL_CERTIFICATION_NOT_COMPLETE")

    # Walk-forward performance is a separate gate. Without an explicit policy, it is never called certified.
    if validation_policy and validation_cutoffs:
        try:
            perf = _validate_walkforward_policy(full_frames, validation_cutoffs, validation_policy, exchange, root, ch2_build_input)
        except Exception as exc:
            perf = {"status": "BLOCKED", "reason": "WALK_FORWARD_RUNTIME_ERROR", "error_type": type(exc).__name__, "detail": str(exc)[:300]}
    else:
        perf = {"status": "BLOCKED", "reason": "APPROVED_WALK_FORWARD_CUTOFFS_AND_POLICY_REQUIRED"}
    report["market_performance_validation"] = perf
    if perf.get("status") != "PASS": report["blockers"].append("MARKET_PERFORMANCE_VALIDATION_NOT_PASS")

    # Replay integrity is reported separately from source authenticity and market accuracy.
    ch3_repeat_ok = all((report["timeframes"].get(tf, {}).get("ch3", {}).get("repeat_identical") is True)
                        for tf in REQUIRED_TIMEFRAMES)
    analysis_repeat_ok = bool(sde_deterministic and ch3_repeat_ok and forecast_digest_ok
                              and forecast_repeat_identical and degree_tree_repeat_identical)
    report["deterministic_replay"] = {
        "analysis_status": "PASS" if analysis_repeat_ok else "BLOCKED",
        "sde_repeat_identical": sde_deterministic,
        "chapter3_all_timeframes_repeat_identical": ch3_repeat_ok,
        "mtf_forecast_repeat_identical": forecast_repeat_identical,
        "degree_tree_repeat_identical": degree_tree_repeat_identical,
        "structural_certifier_repeat_identical_timeframes": sorted(
            tf for tf, row in cert_results.items() if row.get("repeat_identical") is True),
        "structural_certification_repeat_complete": bool(cert_results) and
            set(cert_results) == set(REQUIRED_TIMEFRAMES) and
            all(row.get("repeat_identical") is True for row in cert_results.values()),
        "authority": "REPRODUCIBILITY_ONLY_NOT_MARKET_CORRECTNESS",
    }
    if not analysis_repeat_ok:
        report["blockers"].append("INTEGRATED_ANALYSIS_REPLAY_NOT_DETERMINISTIC")

    # Confirm no caller DataFrame has been mutated by any stage.
    caller_hashes_after = {tf: _sha256(df.to_dict(orient="split")) for tf, df in frames.items() if isinstance(df, pd.DataFrame)}
    if caller_hashes_before != caller_hashes_after:
        report["blockers"].append("CALLER_INPUT_MUTATION_DETECTED")

    # The only aggregate certification grant is this final gate.
    hard_blockers = sorted(set(report["blockers"]))
    final_certifiable = not hard_blockers and all(x.get("status") == "CERTIFIED" for x in cert_results.values()) and perf.get("status") == "PASS"
    report["certification_status"] = "CERTIFIED" if final_certifiable else "BLOCKED"
    report["status"] = "CERTIFIED" if final_certifiable else ("PROVISIONAL" if forecast.get("status") == "FORECAST_MATRIX_AVAILABLE" else "BLOCKED")
    report["blockers"] = hard_blockers
    report["certification_claim_boundary"] = {
        "certified_means": "All required explicit evidence gates passed for this instrument, immutable cutoff and six timeframes.",
        "does_not_mean": ["guaranteed forecast correctness", "guaranteed profitability", "probability calibration", "tick-level execution validation"],
        "forecast_targets": "Provisional empirical envelopes; never canonical structural levels by themselves.",
        "structural_mutation_allowed": False,
        "level_lock_authority": "NONE_IN_THIS_RUNTIME",
        "external_market_validation_policy_required": True,
        "source_authority_registry_approval_required": True,
    }
    report["payload_sha256"] = _sha256({k: v for k, v in report.items() if k != "payload_sha256"})
    return report


def load_manifest(path: str | Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    manifest_path = Path(path).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, Mapping) or manifest.get("schema") != "NEOWAVE_INTEGRATED_RUNTIME_MANIFEST_V1":
        raise ValueError("MANIFEST_SCHEMA_INVALID")
    instrument = manifest.get("instrument")
    if not isinstance(instrument, Mapping) or not str(instrument.get("symbol") or "").strip() or str(instrument.get("exchange") or "").upper() not in {"NSE", "BSE"}:
        raise ValueError("MANIFEST_INSTRUMENT_INVALID")
    _parse_aware(manifest.get("analysis_cutoff"), "manifest.analysis_cutoff")
    timeframe_items = manifest.get("timeframes")
    if not isinstance(timeframe_items, Mapping) or set(str(k).upper() for k in timeframe_items) != set(REQUIRED_TIMEFRAMES):
        raise ValueError("MANIFEST_MUST_CONTAIN_EXACT_SIX_TIMEFRAMES")
    base = manifest_path.parent
    frames = {}
    for tf, item in timeframe_items.items():
        tf = str(tf).upper()
        if not isinstance(item, Mapping) or not item.get("csv"):
            raise ValueError(f"MANIFEST_TIMEFRAME_ENTRY_INVALID:{tf}")
        if str(item.get("timestamp_semantics") or "").upper() != "CANDLE_END":
            raise ValueError(f"MANIFEST_CANDLE_END_SEMANTICS_REQUIRED:{tf}")
        if str(item.get("bar_status") or "").upper() != "COMPLETED":
            raise ValueError(f"MANIFEST_COMPLETED_BAR_ATTESTATION_REQUIRED:{tf}")
        if not str(item.get("source_reference") or "").strip() or not str(item.get("data_source_authority") or "").strip():
            raise ValueError(f"MANIFEST_SOURCE_PROVENANCE_REQUIRED:{tf}")
        declared_hash = str(item.get("source_frame_sha256") or "").strip().lower()
        if len(declared_hash) != 64 or any(ch not in "0123456789abcdef" for ch in declared_hash):
            raise ValueError(f"MANIFEST_SOURCE_SHA256_INVALID:{tf}")
        raw_csv_path = Path(str(item["csv"])).expanduser()
        # Absolute paths are explicit operator declarations (the manifest builder
        # emits them because source datasets commonly live outside the manifest
        # directory). Relative paths are confined to the manifest directory.
        csv_path = raw_csv_path.resolve() if raw_csv_path.is_absolute() else (base / raw_csv_path).resolve()
        if not raw_csv_path.is_absolute() and not csv_path.is_relative_to(base):
            raise ValueError(f"MANIFEST_CSV_PATH_ESCAPES_MANIFEST_DIRECTORY:{tf}")
        if not csv_path.is_file():
            raise FileNotFoundError(f"MANIFEST_CSV_NOT_FOUND:{tf}:{csv_path}")
        frames[tf] = pd.read_csv(csv_path)
    return frames, dict(manifest)


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="NEOWAVE integrated fail-closed analysis/certification runtime")
    parser.add_argument("manifest", help="JSON manifest with six native timeframe CSV paths")
    parser.add_argument("--output", help="Optional JSON output path")
    args = parser.parse_args(argv)
    try:
        frames, manifest = load_manifest(args.manifest)
        report = run_integrated_analysis(frames=frames, instrument=manifest.get("instrument") or {},
            analysis_cutoff=manifest.get("analysis_cutoff"),
            timeframe_metadata=manifest.get("timeframes") or {},
            certification_requests=manifest.get("certification_requests"),
            structural_states=manifest.get("structural_states"),
            validation_cutoffs=manifest.get("validation_cutoffs"),
            validation_policy=manifest.get("validation_policy"))
        payload = json.dumps(report, ensure_ascii=False, indent=2, default=str)
        if args.output:
            Path(args.output).write_text(payload + "\n", encoding="utf-8")
        else:
            print(payload)
        return 0 if report.get("status") == "CERTIFIED" else 2
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "error_type": type(exc).__name__, "detail": str(exc)}, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
