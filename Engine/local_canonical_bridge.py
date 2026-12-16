#!/usr/bin/env python3
"""NEOWAVE Local Canonical Bridge v2.1.0.

Local website bridge for the NEOWAVE Intelligence Terminal.

The bridge performs deterministic NEOWAVE V4.14 / Chapter-3 Source-Hardened market/context/full-stack processing locally.
Canonical structural analysis resolves through:
  1) --structural-json
  2) NEOWAVE_STRUCTURAL_STATE_FILE
  3) engine/structural_states/<EXCHANGE>_<SYMBOL>.json
  4) NEOWAVE_STRUCTURAL_ENGINE_COMMAND
  5) bundled CSEA-1.0 OHLC-indexed structural candidate provider (only when native
     CH2 point indexes are explicitly compatible with admitted OHLC rows)

SDE-1.1 discovery consumes the native CH2 one-price analytical vector. Raw OHLC is
retained for provenance and separately gated downstream consumers; it is not the
primary SDE discovery input. The bundled CSEA provider remains index-compatible-only
and never receives inferred row indexes.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import datetime as dt
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
try:
    from engine.milestone3.current_layer.research_ingestion import run_research_discovery
except Exception:
    import importlib.util as _research_importlib_util
    _research_name = "neowave_research_ingestion"
    _research_spec = _research_importlib_util.spec_from_file_location(_research_name, Path(__file__).resolve().parent / "milestone3" / "current_layer" / "research_ingestion.py")
    _research_mod = _research_importlib_util.module_from_spec(_research_spec)
    assert _research_spec and _research_spec.loader
    sys.modules[_research_name] = _research_mod
    _research_spec.loader.exec_module(_research_mod)
    run_research_discovery = _research_mod.run_research_discovery
from typing import Any, Dict, Mapping, Optional

import pandas as pd

HERE = Path(__file__).resolve().parent
SITE_ROOT = HERE.parent
V414_DIR = HERE / "milestone3"
V417_DIR = HERE / "milestone3"
V417_CONTROLLER_PATH = V417_DIR / "neowave_v417_controller.py"
V417_RELEASE_SHA256 = "EXTERNAL_FINAL_PACKAGE_SHA256"
V414_CORE_RELEASE_SHA256 = "d9980071b6d889fe0892bbe4b5fd239311d10d02b56d9a08aee26d0df24a5de6"
RUNTIME_PATH = HERE / "milestone3" / "NEOWAVE_V4_14_FULLSTACK_RUNTIME.py"
SCHEMA_PATH = HERE / "contracts" / "NEOWAVE_LOCKED_ANALYSIS_SCHEMA_V2_2.json"
SKILL_PATH = V417_DIR / "NEOWAVE_SKILL_V4_17_M3_CH3_CH12_SDE_DNA_GOSPEL.md"
RELEASE_CERT_PATH = V417_DIR / "NEOWAVE_V4_17_M3_CLEAN_RELEASE_MANIFEST.json"
DEFAULT_CACHE = SITE_ROOT / "data" / "engine_cache"
DEFAULT_CONTEXT_CACHE = SITE_ROOT / "data" / "context_cache"
STRUCTURAL_STATE_DIR = HERE / "structural_states"
LOCAL_INPUTS_DIR = HERE / "local_inputs"
BRIDGE_VERSION = "4.17-M3-MDA-2.2-SIGNED-SOURCE-INGRESS-GATE-1.0"
M3_LAYER_DIR = HERE / "milestone3" / "current_layer"
M3_CONNECTOR_PATH = M3_LAYER_DIR / "intelligence_connectors.py"
SDE_PATH = HERE / "milestone3" / "NEOWAVE_SDE_1_0.py"
CH2_PATH = HERE / "milestone3" / "current_layer" / "neowave_ch2_price_series_contract.py"
CH2_RANGE_OHLC_PATH = HERE / "milestone3" / "current_layer" / "neowave_ch2_raw_ohlc_range_channel.py"
CSEA_PATH = HERE / "milestone3" / "NEOWAVE_CANONICAL_STRUCTURAL_ADJUDICATOR_V1.py"
SDE_RUNTIME_SHA256 = "EXTERNAL_FINAL_PACKAGE_SHA256"
SDE_CONTRACT = "V4.17-M3-CH3-CH12-SDE-DNA/GOSPEL-GUARDED-1.0"
RUNTIME_ARCHIVE_SHA256 = "EXTERNAL_FINAL_PACKAGE_SHA256"
FULLSTACK_MEMBER_LIMIT_BYTES = 64 * 1024 * 1024
# JSON evidence artifacts are data-bearing runtime outputs and may legitimately
# exceed the historical 64 MiB ZIP-member ceiling. 1000 characters is a
# warning threshold only; it is never a rejection criterion. Non-JSON members
# retain the hard per-member limit for ZIP safety.
FULLSTACK_JSON_WARNING_CHARS = 1000

# MDA-2.2 is a mandatory source-ingress admission boundary. It authenticates
# the exact six source CSV byte streams before any normalization or canonical
# export. It does not grant canonical selection, certification, or final-lock
# authority; calendar/reconciliation checks remain separately reported.
MDA_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")
MDA_TRUST_ROOTS_SCHEMA = "MDA-2.2-TRUST-ROOTS-1.0"
MDA_INGRESS_REPORT_SCHEMA = "NEOWAVE-MDA-INGRESS-REPORT-1.0"


def _release_file_hashes() -> dict[str, str]:
    files = {
        "controller_sha256": V417_CONTROLLER_PATH,
        "sde_sha256": SDE_PATH,
        "master_dna_sha256": V417_DIR / "NEOWAVE_V4_17_M3_MASTER_DNA.py",
        "guardrails_sha256": V417_DIR / "NEOWAVE_V4_17_GUARDRAILS.py",
        "post_book_engine_sha256": M3_LAYER_DIR / "current_neowave_extensions_engine.py",
        "canonical_structural_provider_sha256": CSEA_PATH,
    }
    return {k: _sha256_file(v) for k,v in files.items() if v.exists()}


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


CONTROLLER_SHA256 = _sha256_file(V417_CONTROLLER_PATH) if V417_CONTROLLER_PATH.exists() else None
SDE_SHA256 = _sha256_file(SDE_PATH) if SDE_PATH.exists() else None
MASTER_DNA_SHA256 = _sha256_file(V417_DIR / "NEOWAVE_V4_17_M3_MASTER_DNA.py") if (V417_DIR / "NEOWAVE_V4_17_M3_MASTER_DNA.py").exists() else None
GUARDRAILS_SHA256 = _sha256_file(V417_DIR / "NEOWAVE_V4_17_GUARDRAILS.py") if (V417_DIR / "NEOWAVE_V4_17_GUARDRAILS.py").exists() else None
POST_BOOK_ENGINE_SHA256 = _sha256_file(M3_LAYER_DIR / "current_neowave_extensions_engine.py") if (M3_LAYER_DIR / "current_neowave_extensions_engine.py").exists() else None
CSEA_SHA256 = _sha256_file(CSEA_PATH) if CSEA_PATH.exists() else None

def _sha256_obj(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")).hexdigest()


def _atomic_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


# FULLSTACK import security intentionally keeps a hard per-member ceiling.
# The V4.17 controller returns an in-memory runtime object that can contain large
# chapter/runtime payloads. That object is not itself an audit artifact. Persisting
# it verbatim caused CURRENT_NEO_WAVE_EXTENSIONS_AUDIT.json to exceed the 64 MiB
# importer ceiling. The persisted audit therefore uses a bounded provenance
# projection while retaining hashes/references to omitted diagnostic payloads.
V417_AUDIT_PROJECTION_MAX_BYTES = 8 * 1024 * 1024
V417_AUDIT_FIELD_MAX_BYTES = 2 * 1024 * 1024


def _bounded_audit_field(value: Any, field_name: str, max_bytes: int = V417_AUDIT_FIELD_MAX_BYTES) -> Any:
    """Return a bounded JSON-safe audit field without silently changing authority."""
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    except Exception as exc:
        return {
            "status": "OMITTED_FROM_AUDIT_PROJECTION",
            "field": field_name,
            "reason": f"serialization_failed:{exc}",
        }
    if len(encoded) <= max_bytes:
        return value
    return {
        "status": "OMITTED_FROM_AUDIT_PROJECTION",
        "field": field_name,
        "reason": "FIELD_SIZE_LIMIT",
        "serialized_bytes": len(encoded),
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "max_inline_bytes": max_bytes,
    }


def _persistable_v417_audit(result: Mapping[str, Any]) -> dict[str, Any]:
    """Build the canonical, bounded V4.17 audit artifact.

    Structural identity, governed targets, disclosure and lineage remain visible.
    Bulky runtime/research/renderer payloads are represented by deterministic hashes
    rather than duplicated into the importable audit JSON. This keeps the artifact
    below the FULLSTACK per-member limit while preserving provenance.
    """
    result = dict(result or {})
    projection: dict[str, Any] = {
        "schema": "NEOWAVE_V4_17_CURRENT_NEO_WAVE_EXTENSIONS_AUDIT",
        "schema_version": "1.1",
        "projection_policy": "BOUNDED_PROVENANCE_PROJECTION",
        "max_inline_bytes": V417_AUDIT_PROJECTION_MAX_BYTES,
        "full_result_sha256": _sha256_obj(result),
        "runtime_diagnostic_policy": "BULKY_RUNTIME_RESULTS_HASHED_NOT_EMBEDDED",
        "structural_mutation_allowed": False,
    }

    essential = {
        "status", "engine_version", "version", "architecture_id", "policy",
        "master_execution_architecture", "order", "completed_bar_gate", "sde",
        "final_nrve", "scg_bridge", "level_lock", "decision_map_locked_levels_only",
        "delta", "structural_identity", "governed_targets", "disclosure",
        "audit_lineage", "finalization_status", "blocker", "core_runtime_reused",
        "post_book_extension_audit", "release_sha256",
        "release_controller", "master_bible_sha256", "source_release",
        "chart_evidence",
    }

    heavy = {
        "runtime_core_result", "institutional_equity_research_os", "audit",
        "decision_map",
    }

    omitted: dict[str, Any] = {}
    for key, value in result.items():
        if key in heavy:
            omitted[key] = {
                "status": "OMITTED_FROM_AUDIT_PROJECTION",
                "reason": "BULKY_RUNTIME_PAYLOAD",
                "serialized_bytes": len(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")),
                "sha256": _sha256_obj(value),
            }
            continue
        if key in essential:
            projection[key] = _bounded_audit_field(value, key)

    if omitted:
        projection["omitted_diagnostic_payloads"] = omitted

    encoded = json.dumps(projection, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    if len(encoded) > V417_AUDIT_PROJECTION_MAX_BYTES:
        # Deterministic last-resort compaction: preserve all identity/provenance
        # state and replace only oversized explanatory fields by hashes.
        for key in ("sde", "final_nrve", "delta", "disclosure", "chart_evidence"):
            value = projection.get(key)
            if value is None:
                continue
            projection[key] = {
                "status": "OMITTED_FROM_AUDIT_PROJECTION",
                "field": key,
                "reason": "TOTAL_AUDIT_SIZE_LIMIT",
                "serialized_bytes": len(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")),
                "sha256": _sha256_obj(value),
            }
            encoded = json.dumps(projection, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
            if len(encoded) <= V417_AUDIT_PROJECTION_MAX_BYTES:
                break

    projection["artifact_size_bytes"] = len(json.dumps(projection, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8"))
    projection["artifact_size_limit_bytes"] = V417_AUDIT_PROJECTION_MAX_BYTES
    if projection["artifact_size_bytes"] > V417_AUDIT_PROJECTION_MAX_BYTES:
        raise RuntimeError("V4.17 audit projection still exceeds bounded artifact limit")
    return projection


def _load_json(path: Optional[Path]) -> dict:
    if not path or not path.exists():
        return {}
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    return obj if isinstance(obj, dict) else {}


def _safe_symbol(v: str) -> str:
    import re
    return re.sub(r"[^A-Z0-9._-]", "", str(v or "").upper())[:32]


def _today_ist() -> dt.date:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    except Exception:
        return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).date()


def _default_start(end: dt.date) -> dt.date:
    years = int(os.getenv("NEOWAVE_LOCAL_LOOKBACK_YEARS", "5"))
    try:
        return end.replace(year=end.year - years)
    except ValueError:
        return end.replace(year=end.year - years, day=28)


def _frame_timestamp_col(df: pd.DataFrame) -> Optional[str]:
    for c in ("CandleEnd", "Timestamp", "CandleStart", "Date", "TradeDate"):
        if c in df.columns:
            return c
    return None


def _frame_close(df: pd.DataFrame) -> Optional[float]:
    if df is None or df.empty or "Close" not in df.columns:
        return None
    try:
        return float(pd.to_numeric(df["Close"], errors="coerce").dropna().iloc[-1])
    except Exception:
        return None


def _frame_series(df: pd.DataFrame, n: int = 180):
    if df is None or df.empty or "Close" not in df.columns:
        return []
    vals = pd.to_numeric(df["Close"], errors="coerce").dropna().tail(n)
    return [round(float(x), 6) for x in vals]


def _last_completed(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "UNAVAILABLE"
    c = _frame_timestamp_col(df)
    if not c:
        return "UNAVAILABLE"
    try:
        return str(df[c].iloc[-1])
    except Exception:
        return "UNAVAILABLE"


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NSE_MARKET_CLOSE = dt.time(15, 30)
TEMPORAL_CORE_TIMEFRAMES = ("1M", "1W", "1D", "3H", "1H")
# The cutoff is now resolved from the latest available completed canonical bar,
# not a release-date ceiling. Once resolved, that single candle-END cutoff remains
# immutable for SDE/CSEA/MFE. Explicit historical cutoffs remain supported, but a
# requested cutoff beyond available completed OHLC fails closed.
LOCKED_VALIDATION_CUTOFF = None

def _parse_ist_timestamp(value: Any) -> Optional[dt.datetime]:
    try:
        ts = pd.Timestamp(value)
        if pd.isna(ts):
            return None
        if ts.tzinfo is None:
            ts = ts.tz_localize("Asia/Kolkata")
        else:
            ts = ts.tz_convert("Asia/Kolkata")
        return ts.to_pydatetime()
    except Exception:
        return None


def _timestamp_series_ist(df: pd.DataFrame) -> tuple[Optional[str], list[Optional[dt.datetime]]]:
    col = _frame_timestamp_col(df)
    if not col:
        return None, []
    return col, [_parse_ist_timestamp(v) for v in df[col].tolist()]


def _period_is_completed_at_cutoff(tf: str, ts: dt.datetime, cutoff: dt.datetime) -> bool:
    local_ts = ts.astimezone(IST)
    local_cutoff = cutoff.astimezone(IST)
    if local_ts > local_cutoff:
        return False
    if tf == "1D":
        if local_ts.date() == local_cutoff.date():
            return local_cutoff.time() >= NSE_MARKET_CLOSE
        return local_ts.date() < local_cutoff.date()
    if tf == "1W":
        period_start = local_ts.date() - dt.timedelta(days=local_ts.weekday())
        cutoff_week_start = local_cutoff.date() - dt.timedelta(days=local_cutoff.weekday())
        if period_start == cutoff_week_start:
            week_end = period_start + dt.timedelta(days=4)
            return local_cutoff.date() > week_end or (local_cutoff.date() == week_end and local_cutoff.time() >= NSE_MARKET_CLOSE)
        return period_start < cutoff_week_start
    if tf == "1M":
        if local_ts.year == local_cutoff.year and local_ts.month == local_cutoff.month:
            next_month = (local_cutoff.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            month_end = next_month - dt.timedelta(days=1)
            return local_cutoff.date() >= month_end.date() and local_cutoff.time() >= NSE_MARKET_CLOSE
        return (local_ts.year, local_ts.month) < (local_cutoff.year, local_cutoff.month)
    return True


def _latest_completed_canonical_cutoff(frames: Mapping[str, pd.DataFrame], now: Optional[dt.datetime] = None) -> tuple[Optional[dt.datetime], str]:
    """Choose the latest actually available completed bar end from active data.

    Prefer timeframes that can establish a current-session cutoff. Weekly/monthly
    periods remain relevant for their own analysis, but their older period-end
    timestamps must not mask newer daily/intraday observations.
    """
    now_ist = (now or dt.datetime.now(IST)).astimezone(IST)
    candidates: list[tuple[dt.datetime, str]] = []
    for tf in ("15M", "1H", "3H", "1D"):
        df = frames.get(tf)
        if not isinstance(df, pd.DataFrame) or df.empty:
            continue
        _, values = _timestamp_series_ist(df)
        partial_values = df["IsPartialBar"].tolist() if "IsPartialBar" in df.columns else [False] * len(df)
        for idx, ts in enumerate(values):
            if ts is None or ts > now_ist:
                continue
            if idx < len(partial_values) and str(partial_values[idx]).strip().lower() in {"true", "1", "yes", "partial"}:
                continue
            if not _period_is_completed_at_cutoff(tf, ts, now_ist):
                continue
            candidates.append((ts.astimezone(IST), tf))
    if not candidates:
        return None, "UNAVAILABLE"
    # Latest completed candle-end wins. If timestamps tie, prefer the coarser
    # completed session close (1D) only as a deterministic tie-break.
    priority = {"15M": 0, "1H": 1, "3H": 2, "1D": 3}
    chosen = max(candidates, key=lambda x: (x[0], priority.get(x[1], -1)))
    return chosen[0], f"LATEST_COMPLETED_CANONICAL_BAR_{chosen[1]}"


def _derive_analysis_cutoff(frames: Mapping[str, pd.DataFrame], explicit: Optional[str] = None, manifest: Optional[Mapping[str, Any]] = None) -> tuple[Optional[dt.datetime], str]:
    manifest = manifest or {}
    env_requested = os.getenv("NEOWAVE_ANALYSIS_CUTOFF", "").strip()
    latest_available, latest_source = _latest_completed_canonical_cutoff(frames)

    # Explicit CLI/environment cutoffs are an intentional point-in-time request.
    # A manifest cutoff is respected only when pinned or when it matches the latest
    # available completed bar. Old release-locked cutoff metadata cannot freeze new data.
    requested = None
    requested_source = None
    if explicit:
        requested, requested_source = explicit, "EXPLICIT_ARGUMENT"
    elif env_requested:
        requested, requested_source = env_requested, "ENVIRONMENT_VARIABLE"
    elif manifest.get("analysis_cutoff"):
        manifest_raw = manifest.get("analysis_cutoff")
        manifest_cutoff = _parse_ist_timestamp(manifest_raw)
        pinned = bool(manifest.get("analysis_cutoff_pinned") or manifest.get("pin_analysis_cutoff"))
        if manifest_cutoff is None:
            raise SystemExit(f"INVALID_ANALYSIS_CUTOFF:{manifest_raw}")
        if pinned:
            requested, requested_source = str(manifest_raw), "PINNED_MANIFEST_CUTOFF"
        elif latest_available is not None and manifest_cutoff == latest_available:
            requested, requested_source = str(manifest_raw), "MANIFEST_CUTOFF"
        elif latest_available is not None and manifest_cutoff < latest_available:
            requested, requested_source = None, None
        elif latest_available is not None and manifest_cutoff > latest_available:
            # Unpinned stale manifest metadata may be ahead of the data actually
            # supplied. Never treat it as evidence of newer OHLC; fall back to data.
            requested, requested_source = None, None
        else:
            # With no usable timestamped frame, an unpinned manifest cannot establish
            # a trustworthy analysis horizon.
            requested, requested_source = None, None

    now_ist = dt.datetime.now(IST)
    if requested:
        parsed = _parse_ist_timestamp(requested)
        if parsed is None:
            raise SystemExit(f"INVALID_ANALYSIS_CUTOFF:{requested}")
        if parsed > now_ist + dt.timedelta(minutes=1):
            raise SystemExit(f"INVALID_ANALYSIS_CUTOFF_FUTURE:{parsed.isoformat()}")
        if latest_available is None:
            raise SystemExit("ANALYSIS_CUTOFF_WITHOUT_COMPLETED_CANONICAL_DATA")
        if parsed > latest_available + dt.timedelta(minutes=1):
            raise SystemExit(
                "ANALYSIS_CUTOFF_EXCEEDS_AVAILABLE_COMPLETED_DATA:"
                f"{parsed.isoformat()}>{latest_available.isoformat()}; refresh canonical OHLC or choose a historical cutoff"
            )
        return parsed, str(requested_source)

    if latest_available is not None:
        return latest_available, latest_source
    return None, "UNAVAILABLE"

def _parse_partial_bar_flag(value: Any) -> Optional[bool]:
    """Parse a source partial-bar flag without treating malformed values as completed."""
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value == 1:
            return True
        if value == 0:
            return False
        return None
    token = str(value).strip().lower()
    if token in {"true", "1", "yes", "partial", "incomplete", "developing"}:
        return True
    if token in {"false", "0", "no", "complete", "completed", "final"}:
        return False
    return None


def _filter_frames_as_of_cutoff(frames: Mapping[str, pd.DataFrame], cutoff: dt.datetime) -> tuple[Dict[str, pd.DataFrame], dict[str, Any]]:
    out: Dict[str, pd.DataFrame] = {}
    _now_ist = dt.datetime.now(IST)
    _source_latest: dict[str, str] = {}
    _source_candidates: list[tuple[dt.datetime, str]] = []
    for _tf in ("15M", "1H", "3H", "1D"):
        _df = (frames or {}).get(_tf)
        if not isinstance(_df, pd.DataFrame) or _df.empty:
            continue
        _, _vals = _timestamp_series_ist(_df)
        _partials = _df["IsPartialBar"].tolist() if "IsPartialBar" in _df.columns else [False] * len(_df)
        _valid = []
        for _idx, _ts in enumerate(_vals):
            if _ts is None or _ts > _now_ist:
                continue
            if _idx < len(_partials) and str(_partials[_idx]).strip().lower() in {"true", "1", "yes", "partial"}:
                continue
            if not _period_is_completed_at_cutoff(_tf, _ts, _now_ist):
                continue
            _valid.append(_ts)
        if _valid:
            _latest = max(_valid)
            _source_latest[_tf] = _latest.isoformat()
            _source_candidates.append((_latest, _tf))
    _freshest = max(_source_candidates, key=lambda x: x[0]) if _source_candidates else None
    _age_hours = max(0.0, (_now_ist - _freshest[0]).total_seconds() / 3600.0) if _freshest else None
    _data_freshness = "UNAVAILABLE" if _freshest is None else ("STALE" if _age_hours is not None and _age_hours > 72 else "RECENT")
    report: dict[str, Any] = {
        "status": "PASS", "policy": "SINGLE_IMMUTABLE_ANALYSIS_CUTOFF",
        "analysis_cutoff": cutoff.isoformat(), "cutoff_timezone": "Asia/Kolkata",
        "future_rows_excluded": {}, "rows_before": {}, "rows_after": {}, "excluded_rows": 0,
        "partial_bar_rows_excluded": {}, "invalid_partial_flag_rows": {},
        "violations": [], "timestamp_semantics": "CANONICAL_BAR_END_OR_EXPLICIT_PERIOD_END",
        "source_latest_bar_end_by_timeframe": _source_latest,
        "freshest_source_bar_end": _freshest[0].isoformat() if _freshest else None,
        "freshest_source_timeframe": _freshest[1] if _freshest else None,
        "freshest_source_bar_age_hours_at_cutoff_resolution": round(_age_hours, 2) if _age_hours is not None else None,
        "input_data_freshness_status": _data_freshness,
        "freshness_policy": "STALE_IF_FRESHEST_PRIMARY_SOURCE_BAR_OLDER_THAN_72_CALENDAR_HOURS; ACTUAL_SESSION_CALENDAR_REMAINS_AUTHORITATIVE",
        "analysis_cutoff_behind_available_data": bool(_freshest and _freshest[0] > cutoff),
        "analysis_cutoff_lag_hours_vs_latest_available_completed_bar": round(max(0.0, ( _freshest[0] - cutoff).total_seconds() / 3600.0), 2) if _freshest and _freshest[0] > cutoff else 0.0,
        "structural_mutation_allowed": False,
    }
    for tf, df in (frames or {}).items():
        if df is None or df.empty:
            out[tf] = df.copy() if isinstance(df, pd.DataFrame) else df
            report["rows_before"][tf] = 0; report["rows_after"][tf] = 0
            continue
        x = df.copy()
        col, values = _timestamp_series_ist(x)
        if not col:
            report["status"] = "BLOCKED"; report["violations"].append(f"{tf}:TIMESTAMP_MISSING")
            out[tf] = x.iloc[0:0].copy(); report["rows_before"][tf] = int(len(x)); report["rows_after"][tf] = 0
            continue
        keep=[]; future=0; incomplete=0; invalid=0; partial_excluded=0; invalid_partial=0
        partial_values = x["IsPartialBar"].tolist() if "IsPartialBar" in x.columns else [False] * len(x)
        for idx, ts in enumerate(values):
            if ts is None:
                keep.append(False); invalid += 1; continue
            if idx >= len(partial_values):
                keep.append(False); invalid_partial += 1; continue
            partial_flag = _parse_partial_bar_flag(partial_values[idx])
            if partial_flag is None:
                keep.append(False); invalid_partial += 1; continue
            if partial_flag:
                keep.append(False); partial_excluded += 1; continue
            if ts > cutoff:
                keep.append(False); future += 1; continue
            if not _period_is_completed_at_cutoff(tf, ts, cutoff):
                keep.append(False); incomplete += 1; continue
            keep.append(True)
        mask = pd.Series(keep, index=x.index, dtype=bool)
        x = x.loc[mask].copy().reset_index(drop=True)
        out[tf] = x
        report["rows_before"][tf] = int(len(df)); report["rows_after"][tf] = int(len(x))
        report["future_rows_excluded"][tf] = future; report["excluded_rows"] += future + incomplete + invalid + partial_excluded + invalid_partial
        if future: report.setdefault("future_row_details", {})[tf] = {"count": future, "policy": "EXCLUDED_BEFORE_STRUCTURAL_ANALYSIS"}
        if incomplete: report.setdefault("developing_period_rows_excluded", {})[tf] = incomplete
        if partial_excluded:
            report["partial_bar_rows_excluded"][tf] = partial_excluded
        if invalid_partial:
            report["invalid_partial_flag_rows"][tf] = invalid_partial
            report["status"] = "BLOCKED"; report["violations"].append(f"{tf}:INVALID_PARTIAL_BAR_FLAGS={invalid_partial}")
        if invalid:
            report["status"] = "BLOCKED"; report["violations"].append(f"{tf}:INVALID_TIMESTAMP_ROWS={invalid}")

    # Freshness is measured independently per timeframe at the immutable cutoff.
    # The 72-hour rule is the bridge's existing primary-source freshness policy;
    # weekly/monthly frames are explicitly cadence-based and are not compared to it.
    timeframe_freshness: dict[str, Any] = {}
    primary_stale: list[str] = []
    for tf in ("15M", "1H", "3H", "1D", "1W", "1M"):
        frame = out.get(tf)
        latest_ts = None
        if isinstance(frame, pd.DataFrame) and not frame.empty:
            _, stamps = _timestamp_series_ist(frame)
            usable = [stamp for stamp in stamps if stamp is not None and stamp <= cutoff]
            if usable:
                latest_ts = max(usable)
        if latest_ts is None:
            timeframe_freshness[tf] = {"status": "UNAVAILABLE", "latest_completed_bar_end": None, "age_hours_at_cutoff": None}
            if tf in {"15M", "1H", "3H", "1D"}:
                primary_stale.append(tf)
            continue
        age_hours = max(0.0, (cutoff - latest_ts).total_seconds() / 3600.0)
        if tf in {"15M", "1H", "3H", "1D"}:
            freshness_status = "STALE" if age_hours > 72.0 else "FRESH"
            if freshness_status == "STALE":
                primary_stale.append(tf)
        else:
            freshness_status = "CADENCE_BASED_NOT_COMPARED_TO_72H"
        timeframe_freshness[tf] = {
            "status": freshness_status, "latest_completed_bar_end": latest_ts.isoformat(),
            "age_hours_at_cutoff": round(age_hours, 2),
            "threshold_hours": 72.0 if tf in {"15M", "1H", "3H", "1D"} else None,
        }
    report["timeframe_freshness"] = timeframe_freshness
    report["stale_primary_timeframes"] = primary_stale
    report["input_data_freshness_status"] = "STALE_TIMEFRAMES_PRESENT" if primary_stale else ("RECENT" if timeframe_freshness else "UNAVAILABLE")
    report["freshness_policy"] = "PER_TIMEFRAME_AGE_AT_IMMUTABLE_CUTOFF; PRIMARY_15M_1H_3H_1D_STALE_IF_OLDER_THAN_EXISTING_72H_POLICY; 1W_1M_CADENCE_BASED_NO_72H_COMPARISON"
    return out, report


def _assert_temporal_integrity(frames: Mapping[str, pd.DataFrame], cutoff: dt.datetime) -> None:
    violations=[]
    for tf, df in (frames or {}).items():
        if df is None or df.empty: continue
        _, values = _timestamp_series_ist(df)
        for ts in values:
            if ts is not None and ts > cutoff: violations.append(f"{tf}:{ts.isoformat()}")
    if violations:
        raise RuntimeError("TEMPORAL_INTEGRITY_GATE_FAILED: admitted bar timestamp exceeds analysis_cutoff; " + ";".join(violations[:20]))


def _copy_or_save_frames(frames: Mapping[str, pd.DataFrame], canonical_dir: Path, exchange: str, symbol: str) -> Dict[str, Path]:
    canonical_dir.mkdir(parents=True, exist_ok=True)
    out: Dict[str, Path] = {}
    for tf in ("1M", "1W", "1D", "3H", "1H", "15M"):
        df = frames.get(tf)
        if df is None or df.empty:
            continue
        p = canonical_dir / f"{exchange}_{symbol}_{tf}_CANONICAL_COMPLETED.csv"
        clean = _normalize_uploaded_ohlc_frame(df)
        # Stable chart-renderable schema. This is a presentation-schema normalization only:
        # no OHLCV values are synthesized, adjusted, rounded, or inferred.
        timestamp_col = _frame_timestamp_col(clean)
        if timestamp_col is None or clean is None or clean.empty:
            continue
        cols = [timestamp_col, "Open", "High", "Low", "Close"]
        if "Volume" in clean.columns:
            cols.append("Volume")
        export = clean.loc[:, [c for c in cols if c in clean.columns]].copy()
        export = export.rename(columns={timestamp_col: "Timestamp"})
        export = export[[c for c in ["Timestamp", "Open", "High", "Low", "Close", "Volume"] if c in export.columns]]
        export.to_csv(p, index=False)
        out[tf] = p
    return out


def _normalize_uploaded_ohlc_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize common user OHLC column spellings to the bridge's canonical names.

    No price values are synthesized or transformed; only column labels and timestamp typing
    are normalized so the V4.14 runtime can consume user-supplied CSVs consistently.
    """
    if df is None or df.empty:
        return df
    # Resolve aliases defensively: multiple vendor timestamp fields (e.g.
    # Timestamp + CandleEnd) must never be renamed to duplicate CandleEnd
    # columns. Prefer an exact CandleEnd field, then Timestamp/Datetime/Date.
    timestamp_candidates = []
    aliases = {}
    for c in df.columns:
        key = str(c).strip().lower().replace("_", "").replace(" ", "")
        if key in ("timestamp", "datetime", "date", "time", "candleend", "candlestart", "tradedate", "index"):
            timestamp_candidates.append((c, key))
        elif key in ("open", "o"):
            aliases[c] = "Open"
        elif key in ("high", "h"):
            aliases[c] = "High"
        elif key in ("low", "l"):
            aliases[c] = "Low"
        elif key in ("close", "c", "adjclose", "adjustedclose"):
            aliases[c] = "Close"
        elif key in ("volume", "vol", "v"):
            aliases[c] = "Volume"
    if timestamp_candidates:
        preferred = next((c for c,k in timestamp_candidates if k == "candleend"), None)
        if preferred is None:
            preferred = next((c for c,k in timestamp_candidates if k == "timestamp"), None)
        if preferred is None:
            preferred = next((c for c,k in timestamp_candidates if k in {"datetime", "date", "tradedate", "candlestart", "time"}), timestamp_candidates[0][0])
        aliases[preferred] = "CandleEnd"
    out=df.rename(columns=aliases).copy()
    # If a malformed provider export still produced duplicate canonical names,
    # retain the first canonical column and discard subsequent collisions.
    if out.columns.duplicated().any():
        out = out.loc[:, ~out.columns.duplicated(keep="first")].copy()
    if "CandleEnd" in out.columns:
        out["CandleEnd"]=out["CandleEnd"].astype(str)
    for col in ("Open","High","Low","Close","Volume"):
        if col in out.columns:
            out[col]=pd.to_numeric(out[col], errors="coerce")
    required=["CandleEnd","Open","High","Low","Close"]
    out=out.dropna(subset=[c for c in required if c in out.columns])
    if all(c in out.columns for c in required):
        out=out[(out["High"]>=out[["Open","Close","Low"]].max(axis=1)) & (out["Low"]<=out[["Open","Close","High"]].min(axis=1))]
    if "CandleEnd" in out.columns:
        out=out.drop_duplicates(subset=["CandleEnd"], keep="last").sort_values("CandleEnd").reset_index(drop=True)
    return out

def _load_canonical_dir(runtime, directory: Path, raw_frames_out: Optional[Dict[str, pd.DataFrame]] = None) -> Dict[str, pd.DataFrame]:
    """Load deterministic timeframe inputs while optionally preserving the untouched parsed rows.

    ``raw_frames_out`` is a separate Chapter 2 source view.  The normal bridge view
    remains normalized for its legacy CSEA/renderer consumers, but Chapter 2 must
    see duplicate, malformed, future and extra-column rows before that normalizer
    can drop, sort, coerce or collapse them.
    """
    directory = Path(directory).expanduser().resolve()
    if not directory.is_dir():
        raise RuntimeError(f"USER_CANONICAL_DIRECTORY_NOT_FOUND:{directory}")
    all_csv = sorted(directory.glob("*.csv"))
    frames: Dict[str, pd.DataFrame] = {}
    for tf in ("1M", "1W", "1D", "3H", "1H", "15M"):
        # Token-boundary matching avoids selecting a partial/overlapping timeframe
        # name, and canonical workspace filenames win over generic candidates.
        preferred = [p for p in all_csv if p.name.upper().endswith(f"_{tf}_USER_UPLOADED.CSV")]
        if not preferred:
            preferred = [p for p in all_csv if p.name.upper().endswith(f"_{tf}_CANONICAL_COMPLETED.CSV")]
        matches = preferred or [p for p in all_csv if re.search(rf"(?:^|_){re.escape(tf)}(?:_|\.|$)", p.name.upper())]
        if len(matches) > 1:
            raise RuntimeError(f"USER_CANONICAL_TIMEFRAME_AMBIGUOUS:{tf}:" + ",".join(p.name for p in matches))
        if matches:
            parsed_raw = pd.read_csv(matches[0])
            if raw_frames_out is not None:
                raw_frames_out[tf] = parsed_raw.copy(deep=True)
            frame = _normalize_uploaded_ohlc_frame(parsed_raw)
            if frame is None or frame.empty or len(frame) < 3:
                raise RuntimeError(f"USER_CANONICAL_TIMEFRAME_EMPTY_OR_TOO_SHORT:{tf}:{matches[0].name}:rows={0 if frame is None else len(frame)}")
            frames[tf] = frame
    missing = [tf for tf in ("1H", "3H", "1D", "1W", "1M") if tf not in frames]
    if missing:
        raise RuntimeError("USER_CANONICAL_REQUIRED_TIMEFRAMES_MISSING:" + ",".join(missing))
    return frames


def _resolve_mda_source_paths(
    directory: Path,
    exchange: str,
    symbol: str,
    manifest_files: Optional[Mapping[str, Any]] = None,
    require_manifest_paths: bool = False,
) -> tuple[dict[str, Path], dict[str, str]]:
    """Resolve exactly one immutable source CSV for each required MDA timeframe.

    Acquisition manifests bind exact paths. User-canonical directories must
    contain exactly one file matching each timeframe token; competing suffixes
    are ambiguity, not precedence. Resolved symlinks may not escape the source
    directory. This resolver never normalizes or reads price values.
    """
    root = Path(directory).expanduser().resolve()
    resolved: dict[str, Path] = {}
    errors: dict[str, str] = {}
    manifest_files = manifest_files if isinstance(manifest_files, Mapping) else {}
    all_csv = sorted(root.glob("*.csv")) if root.is_dir() else []
    for tf in MDA_TIMEFRAMES:
        entry = manifest_files.get(tf)
        manifest_path = entry.get("path") if isinstance(entry, Mapping) else None
        if manifest_path:
            candidate = Path(str(manifest_path)).expanduser()
            if not candidate.is_absolute():
                candidate = (root / candidate).resolve()
            else:
                candidate = candidate.resolve()
            if not candidate.is_file():
                errors[tf] = f"SOURCE_FILE_MISSING:{candidate}"
            elif require_manifest_paths and not candidate.is_relative_to(root):
                errors[tf] = f"SOURCE_PATH_OUTSIDE_INGRESS_DIRECTORY:{candidate}"
            else:
                resolved[tf] = candidate
            continue
        if require_manifest_paths:
            errors[tf] = "ACQUISITION_MANIFEST_SOURCE_PATH_MISSING_NO_DIRECTORY_FALLBACK"
            continue
        if not root.is_dir():
            errors[tf] = f"SOURCE_DIRECTORY_MISSING:{root}"
            continue
        upper = tf.upper()
        matches = [p for p in all_csv if re.search(rf"(?:^|_){re.escape(upper)}(?:_|\.|$)", p.name.upper())]
        if len(matches) != 1:
            errors[tf] = ("SOURCE_FILE_MISSING" if not matches else
                          "SOURCE_FILE_AMBIGUOUS:" + ",".join(p.name for p in matches))
        else:
            candidate = matches[0].resolve()
            if not candidate.is_relative_to(root):
                errors[tf] = f"SOURCE_PATH_OUTSIDE_SOURCE_DIRECTORY:{candidate}"
            else:
                resolved[tf] = candidate
    return resolved, errors


def _load_mda_trust_roots(path: Optional[Path]) -> tuple[dict[str, Any], list[str]]:
    if path is None:
        return {}, ["TRUST_ROOTS_FILE_NOT_SPECIFIED"]
    path = Path(path).expanduser()
    if not path.is_file():
        return {}, [f"TRUST_ROOTS_FILE_NOT_FOUND:{path}"]
    try:
        payload = _load_json(path)
    except Exception as exc:
        return {}, [f"TRUST_ROOTS_FILE_INVALID:{type(exc).__name__}:{exc}"]
    if payload.get("schema") != MDA_TRUST_ROOTS_SCHEMA:
        return {}, ["TRUST_ROOTS_SCHEMA_MISMATCH"]
    roots = payload.get("trust_roots")
    if not isinstance(roots, Mapping) or not roots:
        return {}, ["TRUST_ROOTS_EMPTY_OR_INVALID"]
    invalid = []
    for root_id, root in roots.items():
        if not isinstance(root_id, str) or not root_id or not isinstance(root, Mapping):
            invalid.append(f"TRUST_ROOT_ENTRY_INVALID:{root_id}")
            continue
        key_hex = root.get("public_key_hex")
        try:
            key_bytes = bytes.fromhex(str(key_hex))
        except (TypeError, ValueError):
            key_bytes = b""
        if len(key_bytes) != 32:
            invalid.append(f"TRUST_ROOT_PUBLIC_KEY_INVALID:{root_id}")
        if root.get("active") is not True:
            invalid.append(f"TRUST_ROOT_NOT_ACTIVE:{root_id}")
    return dict(roots), invalid


def _load_mda_receipt(receipts_dir: Path, tf: str) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """Read the single canonical receipt filename for a timeframe; no fuzzy fallback."""
    path = Path(receipts_dir).expanduser() / f"{tf}.json"
    if not path.is_file():
        return None, f"RECEIPT_FILE_MISSING:{path}"
    try:
        receipt = _load_json(path)
    except Exception as exc:
        return None, f"RECEIPT_FILE_INVALID:{type(exc).__name__}:{exc}"
    if not receipt:
        return None, "RECEIPT_FILE_EMPTY_OR_NOT_OBJECT"
    return receipt, None


def _mda_ingress_admit(
    source_paths: Mapping[str, Path],
    receipts_dir: Path,
    trust_roots_path: Optional[Path],
    report_path: Path,
) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], dict[str, Any]]:
    """Authenticate all six source byte streams before parsing/normalizing any frame.

    Returns (normalized_frames, untouched_parsed_source_frames, report). If any
    source is missing, unauthenticated, changed, ambiguously mapped, or mismatched
    to its timeframe, both frame maps are empty: partial admission is forbidden.
    """
    adm = _load_module("neowave_mda_admission_bridge", HERE / "mda_admission.py")
    trust_roots, trust_root_errors = _load_mda_trust_roots(trust_roots_path)
    checks: dict[str, Any] = {}
    blockers: list[str] = list(trust_root_errors)
    captured: dict[str, bytes] = {}
    receipt_map: dict[str, dict[str, Any]] = {}

    if tuple(sorted(source_paths.keys())) != tuple(sorted(MDA_TIMEFRAMES)):
        missing = sorted(set(MDA_TIMEFRAMES) - set(source_paths))
        extra = sorted(set(source_paths) - set(MDA_TIMEFRAMES))
        blockers.append(f"SOURCE_TIMEFRAME_SET_MISMATCH:missing={missing}:extra={extra}")

    # Run all per-timeframe checks for a complete audit even when another frame
    # is blocked. No CSV values are parsed until all six receipts verify.
    for tf in MDA_TIMEFRAMES:
        path = source_paths.get(tf)
        if path is None:
            checks[tf] = {"status": "BLOCKED", "reasons": ["SOURCE_FILE_MISSING"]}
            blockers.append(f"{tf}:SOURCE_FILE_MISSING")
            continue
        path = Path(path)
        receipt, receipt_error = _load_mda_receipt(receipts_dir, tf)
        if receipt_error:
            checks[tf] = {"status": "BLOCKED", "file": str(path), "reasons": [receipt_error]}
            blockers.append(f"{tf}:{receipt_error}")
            continue
        if str(receipt.get("timeframe", "")).upper() != tf:
            checks[tf] = {"status": "BLOCKED", "file": str(path),
                          "reasons": [f"RECEIPT_TIMEFRAME_MISMATCH:expected={tf}:actual={receipt.get('timeframe')}"]}
            blockers.append(f"{tf}:RECEIPT_TIMEFRAME_MISMATCH")
            continue
        try:
            evidence = adm.admit_frame(path, receipt, trust_roots)
        except Exception as exc:
            evidence = {"status": "BLOCKED", "file": str(path),
                        "reasons": [f"ADMISSION_EXCEPTION:{type(exc).__name__}:{exc}"]}
        try:
            raw = path.read_bytes()
            raw_sha = hashlib.sha256(raw).hexdigest()
            if raw_sha != evidence.get("file_sha256") or raw_sha != receipt.get("file_sha256"):
                evidence.setdefault("reasons", []).append("SOURCE_CHANGED_DURING_ADMISSION")
                evidence["status"] = "BLOCKED"
            if evidence.get("status") == "ADMITTED":
                captured[tf] = raw
                receipt_map[tf] = receipt
            else:
                blockers.extend(f"{tf}:{reason}" for reason in evidence.get("reasons", []))
        except Exception as exc:
            evidence = {"status": "BLOCKED", "file": str(path),
                        "reasons": [f"SOURCE_READ_FAILED:{type(exc).__name__}:{exc}"]}
            blockers.extend(f"{tf}:{reason}" for reason in evidence["reasons"])
        evidence["source_path"] = str(path.resolve())
        checks[tf] = evidence

    if len(captured) != len(MDA_TIMEFRAMES) or blockers:
        status = "BLOCKED"
        normalized_frames: dict[str, pd.DataFrame] = {}
        raw_frames: dict[str, pd.DataFrame] = {}
    else:
        normalized_frames, raw_frames = {}, {}
        for tf in MDA_TIMEFRAMES:
            raw_bytes = captured[tf]
            try:
                parsed = pd.read_csv(io.BytesIO(raw_bytes))
                if parsed.empty:
                    raise ValueError("SOURCE_FRAME_EMPTY")
                normalized = _normalize_uploaded_ohlc_frame(parsed)
                if normalized is None or normalized.empty or len(normalized) < 3:
                    raise ValueError(f"NORMALIZED_FRAME_EMPTY_OR_TOO_SHORT:rows={0 if normalized is None else len(normalized)}")
                raw_frames[tf] = parsed.copy(deep=True)
                normalized_frames[tf] = normalized
                checks[tf]["parsed_rows"] = int(len(parsed))
                checks[tf]["normalized_rows"] = int(len(normalized))
                checks[tf]["status"] = "ADMITTED"
            except Exception as exc:
                checks[tf]["status"] = "BLOCKED"
                checks[tf].setdefault("reasons", []).append(f"POST_ADMISSION_PARSE_FAILED:{type(exc).__name__}:{exc}")
                blockers.append(f"{tf}:POST_ADMISSION_PARSE_FAILED:{type(exc).__name__}:{exc}")
        if blockers:
            normalized_frames, raw_frames = {}, {}
            status = "BLOCKED"
        else:
            status = "ADMITTED"

    report = {
        "schema": MDA_INGRESS_REPORT_SCHEMA,
        "status": status,
        "policy": "MDA-2.2_SIGNED_SOURCE_BYTE_ADMISSION_FAIL_CLOSED",
        "required_timeframes": list(MDA_TIMEFRAMES),
        "source_checks": checks,
        "trust_roots_file": str(trust_roots_path) if trust_roots_path else None,
        "receipts_directory": str(receipts_dir),
        "blockers": sorted(set(blockers)),
        "authority": {
            "provider_receipts_verified": status == "ADMITTED",
            "canonical_selection": None,
            "certification_authority": "NONE",
            "final_lock_permitted": False,
            "structural_mutation_allowed": False,
        },
        "raw_source_bytes_modified": False,
    }
    report["report_sha256"] = _sha256_obj(report)
    _atomic_json(report_path, report)
    return normalized_frames, raw_frames, report


def _resolve_optional_input(exchange: str, symbol: str, suffix: str) -> Optional[Path]:
    data_root = Path(os.getenv("NEOWAVE_DATA_DIR", str(SITE_ROOT / "data"))).expanduser()
    candidates = [
        data_root / "institutional_research" / _safe_symbol(exchange) / _safe_symbol(symbol) / "CURRENT.json" if suffix == "INSTITUTIONAL_RESEARCH" else None,
        data_root / "institutional_research" / _safe_symbol(exchange) / _safe_symbol(symbol) / "PRIOR.json" if suffix == "PRIOR_INSTITUTIONAL_RESEARCH" else None,
        LOCAL_INPUTS_DIR / f"{exchange}_{symbol}_{suffix}.json",
        LOCAL_INPUTS_DIR / f"{symbol}_{suffix}.json",
    ]
    return next((p for p in candidates if p is not None and p.exists()), None)


def _verify_ch2_bundle_pre_sde(
    ch2_mod: Any,
    ch2_bundle: Mapping[str, Any],
    ch2_build_input: Mapping[str, Any],
    analysis_cutoff: Any,
    exchange: str,
    symbol: str,
    admitted_frames: Optional[Mapping[str, pd.DataFrame]] = None,
) -> dict:
    """Independently replay CH2 and validate native point-to-source provenance.

    This gate deliberately does NOT require a one-point/one-OHLC-row mapping.
    SDE-1.1 discovers structure from the governed one-price point vector.
    Legacy OHLC-index compatibility is assessed separately after discovery and
    gates only consumers (CSEA/CH3) that still require bar-index geometry.
    """
    required = ("15M", "1H", "3H", "1D", "1W", "1M")
    if not isinstance(ch2_bundle, Mapping):
        raise ValueError("CH2_PRE_SDE_BUNDLE_NOT_MAPPING")
    verifier = getattr(ch2_mod, "verify_ch2_contract", None)
    if not callable(verifier):
        raise ValueError("CH2_INDEPENDENT_REPLAY_VERIFIER_MISSING")
    replay = verifier(ch2_bundle)
    if not isinstance(replay, Mapping) or replay.get("status") != "PASS":
        errors = (replay.get("errors") if isinstance(replay, Mapping) else None) or ["NO_VERIFICATION_RESULT"]
        raise ValueError("CH2_PRE_SDE_REPLAY_FAILED:" + ";".join(str(x) for x in errors))

    cached = ch2_bundle.get("verification")
    if not isinstance(cached, Mapping) or cached.get("status") != "PASS":
        raise ValueError("CH2_BUILDER_VERIFICATION_RECEIPT_MISSING_OR_FAILED")
    for field in ("verified_raw_datasets", "verified_series", "verified_points"):
        if cached.get(field) != replay.get(field):
            raise ValueError(f"CH2_CACHED_VS_INDEPENDENT_VERIFICATION_MISMATCH:{field}")

    receipt = ch2_bundle.get("receipt")
    raws = ch2_bundle.get("raw_datasets")
    series_map = ch2_bundle.get("analytical_series")
    if not isinstance(receipt, Mapping) or not isinstance(raws, Mapping) or not isinstance(series_map, Mapping):
        raise ValueError("CH2_RECEIPT_RAW_AND_SERIES_REQUIRED_BEFORE_SDE")
    if receipt.get("schema") != "CH2_MULTI_TIMEFRAME_BUILD_RECEIPT_1_0":
        raise ValueError("CH2_PRE_SDE_RECEIPT_SCHEMA_INVALID")
    provenance = receipt.get("instrument_provenance")
    provenance_digest = receipt.get("instrument_provenance_sha256")
    input_provenance = ch2_build_input.get("instrument_provenance") if isinstance(ch2_build_input, Mapping) else None
    if not isinstance(provenance, Mapping) or not isinstance(input_provenance, Mapping):
        raise ValueError("CH2_PRE_SDE_INSTRUMENT_PROVENANCE_REQUIRED")
    if dict(provenance) != dict(input_provenance):
        raise ValueError("CH2_PRE_SDE_INSTRUMENT_PROVENANCE_CHANGED_AFTER_BUILD")
    validate_provenance = getattr(ch2_mod, "_validate_instrument_provenance", None)
    if not callable(validate_provenance):
        raise ValueError("CH2_PRE_SDE_INSTRUMENT_PROVENANCE_VALIDATOR_MISSING")
    _normalized_provenance, expected_provenance_digest, _provenance_module = validate_provenance(provenance, receipt.get("source_manifest") or {})
    if provenance_digest != expected_provenance_digest:
        raise ValueError("CH2_PRE_SDE_INSTRUMENT_PROVENANCE_DIGEST_MISMATCH")
    if set(raws) != set(required) or set(series_map) != set(required):
        raise ValueError("CH2_PRE_SDE_EXACT_SIX_TIMEFRAME_SET_REQUIRED")
    for field in ("raw_dataset_sha256_by_timeframe", "series_sha256_by_timeframe", "policy_sha256_by_timeframe", "point_count_by_timeframe"):
        values = receipt.get(field)
        if not isinstance(values, Mapping) or set(values) != set(required):
            raise ValueError(f"CH2_PRE_SDE_RECEIPT_TIMEFRAME_MAP_INVALID:{field}")

    source = receipt.get("source_manifest")
    expected_source = ch2_build_input.get("source_manifest") if isinstance(ch2_build_input, Mapping) else None
    if not isinstance(source, Mapping) or not isinstance(expected_source, Mapping):
        raise ValueError("CH2_PRE_SDE_SOURCE_MANIFEST_MISSING")
    source_normalizer = getattr(ch2_mod, "_validate_source_manifest", None)
    normalized_expected = source_normalizer(expected_source) if callable(source_normalizer) else dict(expected_source)
    if dict(source) != dict(normalized_expected):
        raise ValueError("CH2_PRE_SDE_SOURCE_MANIFEST_CHANGED_AFTER_BUILD")
    if str(source.get("exchange") or "").upper() != str(exchange).upper():
        raise ValueError("CH2_PRE_SDE_EXCHANGE_BINDING_MISMATCH")
    token = lambda value: re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
    if token(source.get("instrument_symbol")) != token(symbol):
        raise ValueError("CH2_PRE_SDE_SYMBOL_BINDING_MISMATCH")

    expected_build_hash = ch2_mod.sha256_obj(dict(ch2_build_input))
    if receipt.get("build_input_sha256") != expected_build_hash:
        raise ValueError("CH2_PRE_SDE_BUILD_INPUT_HASH_MISMATCH")
    cutoff_stamp = pd.Timestamp(analysis_cutoff)
    receipt_cutoff = pd.Timestamp(receipt.get("analysis_cutoff_utc"))
    if cutoff_stamp.tzinfo is None or receipt_cutoff.tzinfo is None:
        raise ValueError("CH2_PRE_SDE_CUTOFF_MUST_BE_TIMEZONE_AWARE")
    if cutoff_stamp.tz_convert("UTC") != receipt_cutoff.tz_convert("UTC"):
        raise ValueError("CH2_PRE_SDE_IMMUTABLE_CUTOFF_MISMATCH")

    # CH2 and SDE discovery are content-binding only. Neither can select,
    # certify, authorize a final lock, or mutate the canonical structure.
    for owner_name, owner in [("receipt", receipt)] + [(f"series:{tf}", series_map[tf]) for tf in required]:
        if owner.get("provider_authenticated") is not False:
            raise ValueError(f"CH2_PRE_SDE_PROVIDER_AUTHORITY_INVALID:{owner_name}")
        if owner.get("canonical_selection") is not None:
            raise ValueError(f"CH2_PRE_SDE_CANONICAL_SELECTION_FORBIDDEN:{owner_name}")
        if owner.get("certification_authority") != "NONE":
            raise ValueError(f"CH2_PRE_SDE_CERTIFICATION_AUTHORITY_FORBIDDEN:{owner_name}")
        if owner.get("final_lock_permitted") is not False:
            raise ValueError(f"CH2_PRE_SDE_FINAL_LOCK_FORBIDDEN:{owner_name}")
        if owner.get("structural_mutation_allowed") is not False:
            raise ValueError(f"CH2_PRE_SDE_STRUCTURAL_MUTATION_FORBIDDEN:{owner_name}")

    frame_checks: dict[str, Any] = {}
    for tf in required:
        raw = raws[tf]
        series = series_map[tf]
        if raw.get("provider_authenticated") is not False or raw.get("authority") != getattr(ch2_mod, "AUTHORITY", None):
            raise ValueError(f"CH2_PRE_SDE_RAW_DATASET_AUTHORITY_INVALID:{tf}")
        if str(series.get("source_timeframe") or "").upper() != tf:
            raise ValueError(f"CH2_PRE_SDE_CROSS_TIMEFRAME_SERIES_INVALID:{tf}")
        if series.get("raw_dataset_sha256") != raw.get("raw_dataset_sha256"):
            raise ValueError(f"CH2_PRE_SDE_SERIES_RAW_HASH_MISMATCH:{tf}")
        raw_rows = raw.get("rows")
        points = series.get("points")
        if not isinstance(raw_rows, list) or not isinstance(points, list) or not points:
            raise ValueError(f"CH2_PRE_SDE_POINTS_OR_RAW_ROWS_MISSING:{tf}")
        row_by_id = {str(row.get("source_row_id")): row for row in raw_rows if isinstance(row, Mapping)}
        if len(row_by_id) != len(raw_rows):
            raise ValueError(f"CH2_PRE_SDE_RAW_SOURCE_ROW_ID_COLLISION:{tf}")
        contributor_count = 0
        for index, point in enumerate(points):
            if not isinstance(point, Mapping):
                raise ValueError(f"CH2_PRE_SDE_POINT_NOT_MAPPING:{tf}:{index}")
            if point.get("provider_authenticated") is not False or point.get("authority") != getattr(ch2_mod, "AUTHORITY", None):
                raise ValueError(f"CH2_PRE_SDE_POINT_AUTHORITY_INVALID:{tf}:{index}")
            if str(point.get("timeframe") or "").upper() != tf or str(point.get("time_unit") or "").upper() != tf:
                raise ValueError(f"CH2_PRE_SDE_POINT_TIMEFRAME_INVALID:{tf}:{index}")
            if not re.fullmatch(r"[0-9a-f]{64}", str(point.get("point_sha256") or "")):
                raise ValueError(f"CH2_PRE_SDE_POINT_HASH_MISSING_OR_INVALID:{tf}:{index}")
            point_time = pd.Timestamp(point.get("timestamp"))
            if point_time.tzinfo is None:
                raise ValueError(f"CH2_PRE_SDE_POINT_TIMESTAMP_NOT_TIMEZONE_AWARE:{tf}:{index}")
            price = float(point.get("price"))
            if not math.isfinite(price) or price <= 0:
                raise ValueError(f"CH2_PRE_SDE_POINT_PRICE_INVALID:{tf}:{index}")
            contributors = point.get("source_contributors")
            if not isinstance(contributors, list) or not contributors:
                raise ValueError(f"CH2_PRE_SDE_POINT_SOURCE_CONTRIBUTORS_MISSING:{tf}:{index}")
            seen_contributors: set[str] = set()
            for contributor in contributors:
                if not isinstance(contributor, Mapping):
                    raise ValueError(f"CH2_PRE_SDE_CONTRIBUTOR_NOT_MAPPING:{tf}:{index}")
                row_id = str(contributor.get("source_row_id") or "")
                if not row_id or row_id in seen_contributors:
                    raise ValueError(f"CH2_PRE_SDE_CONTRIBUTOR_ID_MISSING_OR_DUPLICATE:{tf}:{index}")
                seen_contributors.add(row_id)
                row = row_by_id.get(row_id)
                if not isinstance(row, Mapping):
                    raise ValueError(f"CH2_PRE_SDE_CONTRIBUTOR_ROW_NOT_IN_RAW_LEDGER:{tf}:{index}:{row_id}")
                if contributor.get("source_timeframe") != tf or row.get("source_timeframe") != tf:
                    raise ValueError(f"CH2_PRE_SDE_CONTRIBUTOR_TIMEFRAME_MISMATCH:{tf}:{index}:{row_id}")
                if contributor.get("row_sha256") != row.get("row_sha256") or contributor.get("source_index") != row.get("source_index"):
                    raise ValueError(f"CH2_PRE_SDE_CONTRIBUTOR_HASH_OR_INDEX_MISMATCH:{tf}:{index}:{row_id}")
                contributor_count += 1
        if int(receipt.get("point_count_by_timeframe", {}).get(tf, -1)) != len(points):
            raise ValueError(f"CH2_PRE_SDE_POINT_COUNT_RECEIPT_MISMATCH:{tf}")
        frame_checks[tf] = {
            "point_count": len(points), "raw_source_row_count": len(raw_rows),
            "contributor_binding_count": contributor_count,
            "series_sha256": series.get("series_sha256"),
            "raw_dataset_sha256": raw.get("raw_dataset_sha256"),
            "policy_sha256": series.get("policy_sha256"),
            "ohlc_index_alignment_required_for_sde": False,
        }

    return {
        "status": "PASS", "phase": "LOCAL_CANONICAL_BRIDGE_PRE_SDE_1_1",
        "verification": dict(replay), "receipt_sha256": receipt.get("receipt_sha256"),
        "build_input_sha256": receipt.get("build_input_sha256"),
        "analysis_cutoff_utc": receipt.get("analysis_cutoff_utc"), "timeframes": frame_checks,
        "authority": {"provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False},
        "policy": "INDEPENDENT_CH2_FULL_POLICY_REPLAY_PLUS_EXACT_MULTIROW_SOURCE_CONTRIBUTOR_BINDING; NO_OHLC_INDEX_MAPPING_REQUIRED_FOR_SDE_DISCOVERY",
    }


def _verify_ch2_sde_ohlc_alignment(
    sde_result: Mapping[str, Any], frames: Mapping[str, pd.DataFrame], ch2_bundle: Mapping[str, Any]
) -> dict:
    """Verify SDE's native one-price input and exact point/receipt bindings.

    The historical function name is retained as an artifact/API compatibility
    alias.  Its semantics are now native point-vector binding, not OHLC-index
    alignment.  The latter is independently checked for CSEA/CH3 below.
    """
    problems: list[str] = []
    checked: dict[str, Any] = {}
    required = ("15M", "1H", "3H", "1D", "1W", "1M")
    ledgers = sde_result.get("timeframes") if isinstance(sde_result.get("timeframes"), Mapping) else {}
    receipt = ch2_bundle.get("receipt") if isinstance(ch2_bundle, Mapping) else {}
    handoff = sde_result.get("ch2_handoff") if isinstance(sde_result.get("ch2_handoff"), Mapping) else {}
    vectors = handoff.get("source_series_sha256_by_timeframe") if isinstance(handoff.get("source_series_sha256_by_timeframe"), Mapping) else {}
    raw_vectors = handoff.get("source_raw_dataset_sha256_by_timeframe") if isinstance(handoff.get("source_raw_dataset_sha256_by_timeframe"), Mapping) else {}
    if sde_result.get("status") != "PASS":
        problems.append("SDE_DISCOVERY_STATUS_NOT_PASS")
    if sde_result.get("discovery_input_type") != "NATIVE_ONE_PRICE_POINT_VECTOR":
        problems.append("SDE_NATIVE_ONE_PRICE_INPUT_NOT_PRIMARY")
    if sde_result.get("price_input_contract") != "CH2_ONE_PRICE_PER_TIME_UNIT_1_0":
        problems.append("SDE_PRICE_INPUT_CONTRACT_MISMATCH")
    if sde_result.get("promotion_policy") != "DISCOVERY_ONLY" or sde_result.get("structural_mutation_allowed") is not False:
        problems.append("SDE_DISCOVERY_AUTHORITY_BOUNDARY_INVALID")
    if handoff.get("schema") != "CH2_SDE_PRICE_VECTOR_HANDOFF_1_0":
        problems.append("SDE_CH2_HANDOFF_SCHEMA_INVALID")
    if handoff.get("sde_input_type") != "NATIVE_ANALYTICAL_PRICE_POINTS_NOT_SYNTHETIC_OHLC":
        problems.append("SDE_NATIVE_ANALYTICAL_POINT_HANDOFF_MISSING")
    if handoff.get("receipt_sha256") != receipt.get("receipt_sha256"):
        problems.append("SDE_CH2_HANDOFF_RECEIPT_MISMATCH")
    if handoff.get("verification", {}).get("status") != "PASS":
        problems.append("SDE_CH2_HANDOFF_VERIFICATION_NOT_PASS")
    if handoff.get("provider_authenticated") is not False or handoff.get("canonical_selection") is not None:
        problems.append("SDE_CH2_HANDOFF_AUTHORITY_INVALID")
    if handoff.get("certification_authority") != "NONE" or handoff.get("final_lock_permitted") is not False or handoff.get("structural_mutation_allowed") is not False:
        problems.append("SDE_CH2_HANDOFF_NONCERTIFYING_BOUNDARY_INVALID")
    for tf in required:
        ledger = ledgers.get(tf) if isinstance(ledgers, Mapping) else None
        series = (ch2_bundle.get("analytical_series") or {}).get(tf) if isinstance(ch2_bundle, Mapping) else None
        raw = (ch2_bundle.get("raw_datasets") or {}).get(tf) if isinstance(ch2_bundle, Mapping) else None
        expected_points = series.get("points") if isinstance(series, Mapping) else None
        points = ledger.get("ch2_analytical_points") if isinstance(ledger, Mapping) else None
        if not isinstance(ledger, Mapping) or not isinstance(points, list) or not isinstance(expected_points, list):
            problems.append(f"{tf}:SDE_LEDGER_OR_CH2_POINTS_MISSING")
            continue
        if ledger.get("discovery_input_type") != "NATIVE_ONE_PRICE_POINT_VECTOR":
            problems.append(f"{tf}:SDE_NATIVE_INPUT_TYPE_MISMATCH")
        if len(points) != len(expected_points) or ledger.get("ch2_point_count") != len(expected_points) or ledger.get("price_unit_count") != len(expected_points):
            problems.append(f"{tf}:NATIVE_POINT_COUNT_MISMATCH:sde={len(points)}:expected={len(expected_points)}")
            continue
        if ledger.get("ch2_receipt_sha256") != receipt.get("receipt_sha256"):
            problems.append(f"{tf}:SDE_CH2_RECEIPT_HASH_MISMATCH")
        if ledger.get("ch2_raw_dataset_sha256") != (raw or {}).get("raw_dataset_sha256"):
            problems.append(f"{tf}:SDE_CH2_RAW_DATASET_HASH_MISMATCH")
        if ledger.get("ch2_policy_sha256") != (series or {}).get("policy_sha256"):
            problems.append(f"{tf}:SDE_CH2_POLICY_HASH_MISMATCH")
        if vectors.get(tf) != (series or {}).get("series_sha256"):
            problems.append(f"{tf}:SDE_HANDOFF_SERIES_HASH_MISMATCH")
        if raw_vectors.get(tf) != (raw or {}).get("raw_dataset_sha256"):
            problems.append(f"{tf}:SDE_HANDOFF_RAW_HASH_MISMATCH")
        if ledger.get("source_frame_sha256") != (series or {}).get("series_sha256"):
            problems.append(f"{tf}:SDE_CH2_SERIES_HASH_MISMATCH")
        if ledger.get("ch2_method") != (series or {}).get("method"):
            problems.append(f"{tf}:SDE_CH2_METHOD_MISMATCH")
        aligned = True
        for index, (actual, expected) in enumerate(zip(points, expected_points)):
            if (actual.get("point_index") != index or actual.get("point_sha256") != expected.get("point_sha256")
                or actual.get("timestamp") != expected.get("timestamp")
                or actual.get("source_contributors") != expected.get("source_contributors")):
                problems.append(f"{tf}:SDE_POINT_IDENTITY_OR_SOURCE_BINDING_MISMATCH:{index}")
                aligned = False
                break
            try:
                same_price = float(actual.get("price")) == float(expected.get("price"))
            except (TypeError, ValueError):
                same_price = False
            if not same_price:
                problems.append(f"{tf}:SDE_POINT_PRICE_MISMATCH:{index}")
                aligned = False
                break
        checked[tf] = {"point_count": len(points), "source_row_count": len((raw or {}).get("rows") or []),
                       "native_point_binding_matches_ch2": aligned,
                       "receipt_sha256": ledger.get("ch2_receipt_sha256"),
                       "series_sha256": ledger.get("source_frame_sha256")}
    return {"status": "PASS" if not problems and set(checked) == set(required) else "BLOCKED",
            "problems": problems, "timeframes": checked,
            "policy": "NATIVE_ONE_PRICE_POINT_VECTOR; EXACT_CH2_RECEIPT_SERIES_POINT_AND_CONTRIBUTOR_HASHES; NO_SYNTHETIC_OHLC"}


def _verify_ch2_downstream_ohlc_index_compatibility(
    frames: Mapping[str, pd.DataFrame], ch2_bundle: Mapping[str, Any]
) -> dict:
    """Check legacy OHLC row indexing only for downstream CSEA/CH3 consumers."""
    problems: list[str] = []
    checked: dict[str, Any] = {}
    required = ("15M", "1H", "3H", "1D", "1W", "1M")
    raw_map = ch2_bundle.get("raw_datasets") if isinstance(ch2_bundle, Mapping) else {}
    series_map = ch2_bundle.get("analytical_series") if isinstance(ch2_bundle, Mapping) else {}
    for tf in required:
        frame = frames.get(tf) if isinstance(frames, Mapping) else None
        raw = raw_map.get(tf) if isinstance(raw_map, Mapping) else None
        series = series_map.get(tf) if isinstance(series_map, Mapping) else None
        points = series.get("points") if isinstance(series, Mapping) else None
        raw_rows = raw.get("rows") if isinstance(raw, Mapping) else None
        if not isinstance(frame, pd.DataFrame) or not isinstance(points, list) or not isinstance(raw_rows, list):
            problems.append(f"{tf}:DOWNSTREAM_FRAME_OR_CH2_DATA_MISSING")
            continue
        if len(points) != len(frame):
            problems.append(f"{tf}:DOWNSTREAM_POINT_BAR_COUNT_MISMATCH:{len(points)}:{len(frame)}")
            continue
        time_col = next((c for c in ("CandleEnd", "candleend", "Timestamp", "timestamp", "TradeDate", "Date", "datetime", "Datetime") if c in frame.columns), None)
        cols = {}
        for semantic, aliases in {"open": ("Open", "open", "O"), "high": ("High", "high", "H"),
                                  "low": ("Low", "low", "L"), "close": ("Close", "close", "C")}.items():
            cols[semantic] = next((c for c in aliases if c in frame.columns), None)
        if not time_col or not all(cols.values()):
            problems.append(f"{tf}:DOWNSTREAM_OHLC_COLUMNS_MISSING")
            continue
        row_by_id = {str(row.get("source_row_id")): row for row in raw_rows if isinstance(row, Mapping)}
        if len(row_by_id) != len(raw_rows):
            problems.append(f"{tf}:DOWNSTREAM_RAW_SOURCE_ID_COLLISION")
            continue
        used: set[str] = set()
        frame_times = pd.to_datetime(frame[time_col], errors="coerce", utc=True)
        aligned = True
        for i, point in enumerate(points):
            contributors = point.get("source_contributors") if isinstance(point, Mapping) else None
            if not isinstance(contributors, list) or len(contributors) != 1:
                problems.append(f"{tf}:DOWNSTREAM_POINT_NOT_SINGLE_SOURCE_ROW:{i}")
                aligned = False
                break
            contributor = contributors[0]
            row_id = str(contributor.get("source_row_id") or "") if isinstance(contributor, Mapping) else ""
            if not row_id or row_id in used:
                problems.append(f"{tf}:DOWNSTREAM_SOURCE_ROW_MISSING_OR_REUSED:{i}")
                aligned = False
                break
            used.add(row_id)
            row = row_by_id.get(row_id)
            if not isinstance(row, Mapping) or contributor.get("row_sha256") != row.get("row_sha256") or contributor.get("source_index") != row.get("source_index"):
                problems.append(f"{tf}:DOWNSTREAM_SOURCE_ROW_BINDING_MISMATCH:{i}")
                aligned = False
                break
            if contributor.get("source_timeframe") != tf or row.get("source_timeframe") != tf:
                problems.append(f"{tf}:DOWNSTREAM_SOURCE_TIMEFRAME_MISMATCH:{i}")
                aligned = False
                break
            try:
                point_time = pd.to_datetime(point.get("timestamp"), errors="coerce", utc=True)
                raw_time = pd.to_datetime(row.get("timestamp_utc"), errors="coerce", utc=True)
                price = float(point.get("price"))
            except (TypeError, ValueError):
                problems.append(f"{tf}:DOWNSTREAM_POINT_VALUE_INVALID:{i}")
                aligned = False
                break
            if pd.isna(point_time) or pd.isna(raw_time) or pd.isna(frame_times.iloc[i]) or not (point_time == raw_time == frame_times.iloc[i]):
                problems.append(f"{tf}:DOWNSTREAM_TIMESTAMP_INDEX_MISMATCH:{i}")
                aligned = False
                break
            for semantic, col in cols.items():
                try:
                    raw_v = float(row[semantic]); frame_v = float(frame[col].iloc[i])
                except (TypeError, ValueError, KeyError):
                    problems.append(f"{tf}:DOWNSTREAM_OHLC_VALUE_INVALID:{i}:{semantic}")
                    aligned = False
                    break
                tolerance = max(1e-10, abs(raw_v) * 1e-12)
                if abs(raw_v - frame_v) > tolerance:
                    problems.append(f"{tf}:DOWNSTREAM_OHLC_VALUE_MISMATCH:{i}:{semantic}")
                    aligned = False
                    break
            if not aligned:
                break
            tolerance = max(1e-9, abs(price) * 1e-12)
            if not (float(row["low"]) - tolerance <= price <= float(row["high"]) + tolerance):
                problems.append(f"{tf}:DOWNSTREAM_PRICE_OUTSIDE_SOURCE_ROW_RANGE:{i}")
                aligned = False
                break
        checked[tf] = {"point_count": len(points), "admitted_bar_count": len(frame),
                       "one_to_one_source_row_mapping": aligned, "source_timeframe": tf,
                       "series_sha256": series.get("series_sha256")}
    return {"status": "PASS" if not problems and set(checked) == set(required) else "BLOCKED",
            "problems": problems,
            "timeframes": checked,
            "policy": "LEGACY_CSEA_CH3_OHLC_INDEX_COMPATIBILITY_ONLY; NEVER_GATES_NATIVE_SDE_DISCOVERY"}

def _range_engine_frames_from_original_source(
    source_frames: Mapping[str, pd.DataFrame], cutoff: Any,
) -> tuple[Dict[str, pd.DataFrame], dict[str, Any]]:
    """Rebuild the range-engine OHLC view from original parsed source rows.

    This deliberately does not trust the caller's normalized `frames` argument.
    It applies the bridge's existing column/value normalization and immutable
    completed-bar filter to a private copy of original source rows. The raw source
    frame itself remains unchanged and is separately content-bound by CH2.
    """
    if not isinstance(source_frames, Mapping):
        raise ValueError("RANGE_OHLC_ORIGINAL_SOURCE_FRAME_MAP_REQUIRED")
    cutoff_ist = _parse_ist_timestamp(cutoff)
    if cutoff_ist is None:
        raise ValueError("RANGE_OHLC_IMMUTABLE_CUTOFF_INVALID")
    normalized: Dict[str, pd.DataFrame] = {}
    partial_aliases = {
        "ispartialbar", "partialbar", "ispartial", "partial", "isincomplete", "incomplete",
        "iscomplete", "complete",
    }
    for timeframe, source_frame in source_frames.items():
        tf = str(timeframe).upper()
        if not isinstance(source_frame, pd.DataFrame):
            raise ValueError(f"{tf}:RANGE_OHLC_ORIGINAL_SOURCE_FRAME_NOT_DATAFRAME")
        private = source_frame.copy(deep=True)
        if "IsPartialBar" not in private.columns:
            flag_columns = [c for c in private.columns
                            if str(c).strip().lower().replace("_", "").replace(" ", "") in partial_aliases]
            if len(flag_columns) == 1:
                flag_col = flag_columns[0]
                is_complete = str(flag_col).strip().lower().replace("_", "").replace(" ", "") in {"iscomplete", "complete"}
                def _source_partial_value(value: Any) -> Optional[bool]:
                    if not is_complete:
                        return _parse_partial_bar_flag(value)
                    try:
                        if pd.isna(value):
                            return None
                    except Exception:
                        pass
                    if isinstance(value, bool):
                        return not value
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        return False if value == 1 else True if value == 0 else None
                    token = str(value).strip().lower()
                    if token in {"true", "1", "yes", "complete", "completed", "final"}:
                        return False
                    if token in {"false", "0", "no", "partial", "incomplete", "developing"}:
                        return True
                    return None
                private["IsPartialBar"] = [_source_partial_value(value) for value in private[flag_col].tolist()]
            elif len(flag_columns) > 1:
                # Multiple completion authorities are ambiguous; the established
                # cutoff filter must see an invalid sentinel and fail closed.
                private["IsPartialBar"] = ["UNKNOWN_PARTIAL_FLAG"] * len(private)
        normalized[tf] = _normalize_uploaded_ohlc_frame(private)
    admitted, admission_report = _filter_frames_as_of_cutoff(normalized, cutoff_ist)
    if admission_report.get("status") != "PASS":
        raise ValueError("RANGE_OHLC_SOURCE_ADMISSION_FAILED:" + ";".join(admission_report.get("violations") or []))
    _assert_temporal_integrity(admitted, cutoff_ist)
    return admitted, admission_report


def _run_sde_discovery(
    exchange: str,
    symbol: str,
    frames: Mapping[str, pd.DataFrame],
    output_dir: Path,
    manifest: Mapping[str, Any],
    ch2_build_input: Optional[Mapping[str, Any]],
    ch2_source_frames: Optional[Mapping[str, pd.DataFrame]] = None,
    range_ohlc_out: Optional[dict[str, Any]] = None,
) -> dict:
    """Run CH2 admission first, then the SDE-1.1 native one-price consumer.

    Missing or invalid Chapter 2 policy is a hard SDE input blocker.  There is
    deliberately no fallback to raw OHLC discovery in this canonical bridge.
    """
    blocked = {"engine":"SDE-1.0", "capability_version":"SDE-1.1-ADAPTIVE-MULTI-DEGREE",
        "status":"BLOCKED_CH2_POLICY_MISSING", "candidate_count":0,
        "price_input_contract":"CH2_ONE_PRICE_PER_TIME_UNIT_1_0",
        "canonical_structural_state_mutated":False, "structural_mutation_allowed":False,
        "certification_authority":"NONE", "final_lock_permitted":False,
        "contract":SDE_CONTRACT, "release_sha256":SDE_RUNTIME_SHA256}
    if not isinstance(ch2_build_input, Mapping):
        blocked["blockers"] = ["CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED"]
        _atomic_json(output_dir / "STRUCTURAL_DISCOVERY.json", blocked)
        _atomic_json(output_dir / "CH2_PRICE_SERIES_STATUS.json", {
            "status":"BLOCKED", "reason":"CH2_EXPLICIT_MARKET_PRICE_POLICY_REQUIRED",
            "policy_source":"NOT_PROVIDED", "canonical_selection":None,
            "final_lock_permitted":False, "structural_mutation_allowed":False})
        return blocked
    if not SDE_PATH.exists() or not CH2_PATH.exists() or not CH2_RANGE_OHLC_PATH.exists():
        blocked["status"]="DEPENDENCY_MISSING"
        blocked["blockers"]=["CH2_OR_SDE_DEPENDENCY_MISSING"]
        return blocked
    try:
        ch2_mod = _load_module("neowave_ch2_price_series_contract", CH2_PATH)
        cutoff = (manifest or {}).get("analysis_cutoff") or (manifest or {}).get("latest_completed_bar")
        if not cutoff:
            raise ValueError("CH2_IMMUTABLE_ANALYSIS_CUTOFF_REQUIRED")
        source = ch2_build_input.get("source_manifest") if isinstance(ch2_build_input, Mapping) else None
        if not isinstance(source, Mapping):
            raise ValueError("CH2_SOURCE_MANIFEST_REQUIRED")
        if str(source.get("exchange") or "").upper() != str(exchange).upper():
            raise ValueError("CH2_SOURCE_EXCHANGE_MISMATCH")
        token = lambda value: re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        if token(source.get("instrument_symbol")) != token(symbol):
            raise ValueError("CH2_SOURCE_INSTRUMENT_SYMBOL_MISMATCH")
        raw_view = ch2_source_frames if isinstance(ch2_source_frames, Mapping) else frames
        ch2_bundle = ch2_mod.build_ch2_contract(raw_view, ch2_build_input, cutoff)
        # The local bridge independently replays CH2 and proves the exact
        # multi-row source-contributor bindings BEFORE SDE-1.1 is imported or
        # invoked. OHLC-index compatibility is assessed separately after native
        # SDE discovery, for legacy CSEA/CH3 only.
        pre_sde_verification = _verify_ch2_bundle_pre_sde(
            ch2_mod, ch2_bundle, ch2_build_input, cutoff, exchange, symbol, frames)
        _atomic_json(output_dir / "CH2_PRE_SDE_VERIFICATION.json", pre_sde_verification)
        persisted = ch2_mod.persist_ch2_contract(ch2_bundle, output_dir / "CH2_ANALYTICAL_PRICE_SERIES")

        # Preserve the unmodified parsed OHLC rows in a separate content-bound
        # range channel before SDE is loaded. The SDE price vector and these OHLC
        # rows are independent input planes: no candle is reconstructed from a
        # CH2 analytical point. Downstream range engines receive only this
        # cutoff-admitted OHLC copy after its source-row bindings verify.
        if not CH2_RANGE_OHLC_PATH.exists():
            raise FileNotFoundError(f"CH2_RAW_OHLC_RANGE_CHANNEL_DEPENDENCY_MISSING:{CH2_RANGE_OHLC_PATH}")
        range_mod = _load_module("neowave_ch2_raw_ohlc_range_channel", CH2_RANGE_OHLC_PATH)
        range_source_view = ch2_source_frames if isinstance(ch2_source_frames, Mapping) else frames
        range_engine_admission, range_engine_admission_report = _range_engine_frames_from_original_source(
            range_source_view, cutoff,
        )
        range_channel, range_engine_frames = range_mod.build_raw_ohlc_range_channel(
            range_source_view, range_engine_admission, cutoff, exchange, symbol,
            ch2_bundle["receipt"]["receipt_sha256"], source,
            instrument_provenance=ch2_bundle["receipt"]["instrument_provenance"],
        )
        range_verification = range_mod.verify_raw_ohlc_range_channel(
            range_engine_frames, range_channel, exchange=exchange, symbol=symbol,
            analysis_cutoff=cutoff, ch2_receipt_sha256=ch2_bundle["receipt"]["receipt_sha256"],
        )
        if range_verification.get("status") != "PASS":
            raise ValueError("CH2_RAW_OHLC_RANGE_CHANNEL_VERIFICATION_FAILED:" + ";".join(range_verification.get("errors") or []))
        range_persisted = range_mod.persist_raw_ohlc_range_channel(
            range_channel, range_engine_frames, output_dir / "RAW_OHLC_RANGE_CHANNEL",
        )
        range_summary = {
            "status": "PASS_CONTENT_BOUND_ONLY",
            "schema": range_channel.get("schema"),
            "channel_sha256": range_channel.get("channel_sha256"),
            "ch2_receipt_sha256": range_channel.get("ch2_receipt_sha256"),
            "instrument_provenance_sha256": range_channel.get("instrument_provenance_sha256"),
            "source_frame_count": range_channel.get("source_frame_count"),
            "source_row_count_by_timeframe": {tf: int(v.get("source_row_count", 0)) for tf, v in (range_channel.get("source_frames") or {}).items()},
            "range_engine_row_count_by_timeframe": {tf: int(len(df)) for tf, df in range_engine_frames.items()},
            "range_engine_frame_sha256_by_timeframe": {tf: range_mod.dataframe_sha256(df.reset_index(drop=True)) for tf, df in range_engine_frames.items()},
            "verification": range_verification,
            "admission_report": range_engine_admission_report,
            "persistence": range_persisted,
            "policy": "ORIGINAL_RAW_OHLC_ROWS_PRESERVED_SEPARATELY; RANGE_ENGINES_GET_CUTOFF_ADMITTED_OHLC; NO_ANALYTICAL_POINT_TO_OHLC_SYNTHESIS",
            "authority": {"provider_authenticated": False, "canonical_selection": None, "certification_authority": "NONE", "final_lock_permitted": False, "structural_mutation_allowed": False},
        }
        _atomic_json(output_dir / "RAW_OHLC_RANGE_CHANNEL_STATUS.json", range_summary)
        if isinstance(range_ohlc_out, dict):
            range_ohlc_out.clear()
            range_ohlc_out.update({"status": "PASS", "frames": range_engine_frames, "binding": range_channel,
                                   "verification": range_verification, "persistence": range_persisted,
                                   "summary": range_summary})

        sde_mod = _load_module("neowave_sde10", SDE_PATH)
        runner = getattr(sde_mod, "discover_analytical_series", None)
        if runner is None:
            raise AttributeError("SDE-1.1 native discover_analytical_series() interface missing")
        result = runner(ch2_bundle)
        native_binding = _verify_ch2_sde_ohlc_alignment(result, frames, ch2_bundle)
        if native_binding.get("status") != "PASS":
            raise ValueError("CH2_SDE_NATIVE_POINT_BINDING_MISMATCH:" + ";".join(native_binding.get("problems") or []))
        # Legacy CSEA/CH3 still interpret SDE indices as admitted OHLC row indices.
        # That compatibility check is downstream-only and can no longer block the
        # native analytical-price discovery result itself.
        downstream_ohlc = _verify_ch2_downstream_ohlc_index_compatibility(frames, ch2_bundle)
        result["ch2_sde_native_point_binding"] = native_binding
        result["raw_ohlc_range_channel"] = range_summary
        result["range_ohlc_input_contract"] = "CH2_RAW_OHLC_RANGE_CHANNEL_1_0"
        result["ch2_sde_ohlc_alignment"] = downstream_ohlc  # compatibility alias; status is downstream-only
        result["downstream_ohlc_index_compatibility"] = downstream_ohlc
        _atomic_json(output_dir / "CH2_SDE_NATIVE_POINT_BINDING.json", native_binding)
        _atomic_json(output_dir / "CH2_DOWNSTREAM_OHLC_INDEX_COMPATIBILITY.json", downstream_ohlc)
        result["candidate_count"] = int(len(result.get("candidates") or []))
        result["release_sha256"] = SDE_RUNTIME_SHA256
        result["contract"] = SDE_CONTRACT
        result["exchange"] = exchange; result["symbol"] = symbol
        result["ch2_artifact_directory"] = persisted["directory"]
        result["ch2_artifact_manifest_sha256"] = persisted["artifact_manifest_sha256"]
        result["ch2_receipt_sha256"] = ch2_bundle["receipt"]["receipt_sha256"]
        result["ch2_verification"] = ch2_bundle.get("verification")
        result["ch2_pre_sde_verification"] = pre_sde_verification
        result["structural_mutation_allowed"] = False
        result["canonical_structural_state_mutated"] = False
        result["certification_authority"] = "NONE"
        result["final_lock_permitted"] = False
        _atomic_json(output_dir / "CH2_PRICE_SERIES_BUILD_RECEIPT.json", ch2_bundle["receipt"])
        _atomic_json(output_dir / "CH2_PRICE_SERIES_STATUS.json", {
            "status":"PASS_CONTENT_BINDING_ONLY", "receipt_sha256":ch2_bundle["receipt"]["receipt_sha256"],
            "artifact_directory":persisted["directory"], "artifact_manifest_sha256":persisted["artifact_manifest_sha256"],
            "point_count_by_timeframe":ch2_bundle["receipt"]["point_count_by_timeframe"],
            "raw_dataset_sha256_by_timeframe":ch2_bundle["receipt"]["raw_dataset_sha256_by_timeframe"],
            "series_sha256_by_timeframe":ch2_bundle["receipt"]["series_sha256_by_timeframe"],
            "pre_sde_verification":pre_sde_verification,
            "raw_ohlc_range_channel": range_summary,
            "provider_authenticated":False, "canonical_selection":None,
            "certification_authority":"NONE", "final_lock_permitted":False,
            "structural_mutation_allowed":False})
        _atomic_json(output_dir / "STRUCTURAL_DISCOVERY.json", result)
        return result
    except Exception as exc:
        result = {"engine":"SDE-1.0", "capability_version":"SDE-1.1-ADAPTIVE-MULTI-DEGREE",
            "status":"BLOCKED_CH2_OR_SDE_VALIDATION", "candidate_count":0,
            "price_input_contract":"CH2_ONE_PRICE_PER_TIME_UNIT_1_0",
            "blockers":[f"{type(exc).__name__}:{exc}"], "contract":SDE_CONTRACT,
            "release_sha256":SDE_RUNTIME_SHA256, "canonical_structural_state_mutated":False,
            "structural_mutation_allowed":False, "certification_authority":"NONE", "final_lock_permitted":False}
        _atomic_json(output_dir / "STRUCTURAL_DISCOVERY.json", result)
        _atomic_json(output_dir / "CH2_PRICE_SERIES_STATUS.json", {
            "status":"BLOCKED", "reason":result["blockers"][0],
            "canonical_selection":None, "certification_authority":"NONE",
            "final_lock_permitted":False, "structural_mutation_allowed":False})
        return result

def _resolve_structural_state(args, exchange: str, symbol: str, canonical_dir: Path, manifest_path: Path, provider_outdir: Path,
                              frames: Mapping[str, pd.DataFrame], structural_discovery: Mapping[str, Any], manifest: Mapping[str, Any]) -> tuple[dict, dict]:
    provenance = {"provider": None, "status": "NOT_CONFIGURED", "structural_mutation_source": "NONE"}
    candidates = []
    if args.structural_json:
        candidates.append(("CLI_STRUCTURAL_JSON", Path(args.structural_json)))
    envfile = os.getenv("NEOWAVE_STRUCTURAL_STATE_FILE", "").strip()
    if envfile:
        candidates.append(("ENV_STRUCTURAL_STATE_FILE", Path(envfile)))
    candidates.extend([
        ("LOCAL_STRUCTURAL_STATE_FILE", STRUCTURAL_STATE_DIR / f"{exchange}_{symbol}.json"),
        ("LOCAL_STRUCTURAL_STATE_FILE", STRUCTURAL_STATE_DIR / f"{symbol}.json"),
    ])
    for label, path in candidates:
        if path.exists():
            obj = _load_json(path)
            if obj:
                return obj, {"provider": label, "status": "SUCCESS", "path": str(path.resolve()), "structural_mutation_source": "CANONICAL_PROVIDER"}

    command_template = os.getenv("NEOWAVE_STRUCTURAL_ENGINE_COMMAND", "").strip()
    if command_template:
        provider_outdir.mkdir(parents=True, exist_ok=True)
        structural_json = provider_outdir / "STRUCTURAL_STATE.json"
        command = command_template.format(
            exchange=exchange,
            symbol=symbol,
            canonical_dir=str(canonical_dir.resolve()),
            manifest_json=str(manifest_path.resolve()),
            output_dir=str(provider_outdir.resolve()),
            structural_json=str(structural_json.resolve()),
        )
        proc = subprocess.run(
            shlex.split(command), cwd=SITE_ROOT, capture_output=True, text=True,
            timeout=int(os.getenv("NEOWAVE_STRUCTURAL_ENGINE_TIMEOUT_SECONDS", "900")),
        )
        (provider_outdir / "structural_provider_stdout.log").write_text(proc.stdout or "", encoding="utf-8")
        (provider_outdir / "structural_provider_stderr.log").write_text(proc.stderr or "", encoding="utf-8")
        if proc.returncode != 0:
            return {}, {"provider": "NEOWAVE_STRUCTURAL_ENGINE_COMMAND", "status": "FAILED", "returncode": proc.returncode,
                        "detail": (proc.stderr or proc.stdout or "")[-1200:], "structural_mutation_source": "NONE"}
        candidates = [structural_json] + sorted(provider_outdir.glob("*STRUCTURAL*.json"))
        for path in candidates:
            if path.exists():
                obj = _load_json(path)
                if obj:
                    return obj, {"provider": "NEOWAVE_STRUCTURAL_ENGINE_COMMAND", "status": "SUCCESS", "path": str(path.resolve()), "structural_mutation_source": "CANONICAL_PROVIDER"}
        return {}, {"provider": "NEOWAVE_STRUCTURAL_ENGINE_COMMAND", "status": "FAILED", "detail": "Provider exited successfully but emitted no structural JSON.", "structural_mutation_source": "NONE"}

    # The native one-price SDE result remains valid even when a CH2 analytical
    # point aggregates multiple source rows. Do not pass such indices to the
    # legacy OHLC-indexed CSEA/CH3 provider until that consumer supports explicit
    # contributor-aware index maps.
    downstream_map = structural_discovery.get("downstream_ohlc_index_compatibility") if isinstance(structural_discovery, Mapping) else None
    if not isinstance(downstream_map, Mapping) or downstream_map.get("status") != "PASS":
        return {}, {"provider": "BUNDLED_CSEA_1_0", "status": "BLOCKED_NATIVE_POINT_TO_OHLC_INDEX_MAP_UNSUPPORTED",
            "detail": "SDE native one-price discovery completed, but one or more analytical points do not have an exact one-to-one admitted OHLC row mapping. CSEA/CH3 remains blocked; no inferred index mapping is permitted.",
            "downstream_ohlc_index_compatibility": downstream_map,
            "structural_mutation_source": "NONE"}

    # Autonomous bundled canonical structural provider. SDE remains discovery-only:
    # CSEA consumes its evidence and becomes the explicit structural construction
    # boundary before CH3. No finalized levels are created here.
    if CSEA_PATH.exists():
        try:
            csea = _load_module("neowave_csea10_bridge", CSEA_PATH)
            state = csea.construct(frames=frames, sde=structural_discovery, exchange=exchange, symbol=symbol, manifest=manifest)
            provider_outdir.mkdir(parents=True, exist_ok=True)
            csea_path = provider_outdir / "CSEA_CANONICAL_STRUCTURAL_STATE.json"
            _atomic_json(csea_path, state)
            if state.get("status") == "CANONICAL_CANDIDATE_STATE_READY":
                return state, {
                    "provider": "BUNDLED_CSEA_1_0", "status": "SUCCESS", "path": str(csea_path.resolve()), "artifact_hashes": _release_file_hashes(), "runtime_archive_sha256": RUNTIME_ARCHIVE_SHA256,
                    "engine": state.get("engine"), "canonical_state_sha256": state.get("canonical_state_sha256"),
                    "structural_mutation_source": "CANONICAL_PROVIDER", "sde_promotion": "PROHIBITED",
                    "finalized_levels_created": False,
                }
            return {}, {
                "provider": "BUNDLED_CSEA_1_0", "status": str(state.get("status") or "BLOCKED"),
                "path": str(csea_path.resolve()), "detail": "Bundled provider could not construct a canonical candidate state from completed OHLC/SDE evidence.",
                "structural_mutation_source": "NONE",
            }
        except Exception as exc:
            return {}, {"provider": "BUNDLED_CSEA_1_0", "status": "FAILED", "detail": f"{type(exc).__name__}: {exc}", "structural_mutation_source": "NONE"}

    return {}, {**provenance, "status": "DEPENDENCY_MISSING", "detail": "Bundled CSEA-1.0 provider is missing."}


def _normalize_scenarios(structural: Mapping[str, Any]) -> list[dict]:
    rows = structural.get("scenario_registry") or structural.get("scenarios") or structural.get("hypotheses") or []
    if isinstance(rows, dict):
        rows = [dict(v, id=k) if isinstance(v, dict) else {"id": k} for k, v in rows.items()]
    out = []
    for i, row in enumerate(rows if isinstance(rows, list) else []):
        if not isinstance(row, Mapping):
            continue
        sid = str(row.get("id") or row.get("scenario_id") or f"S{i+1}")
        out.append({
            "id": sid,
            "rank": int(row.get("rank") or i + 1),
            "classification": str(row.get("classification") or ("PRIMARY" if i == 0 else "ALTERNATE")),
            "label": str(row.get("label") or row.get("name") or row.get("pattern_family") or "UNNAMED STRUCTURAL SCENARIO"),
            "pattern_family": str(row.get("pattern_family") or row.get("pattern") or "UNRESOLVED"),
            "timeframe": str(row.get("timeframe") or "UNKNOWN"),
            "lifecycle": str(row.get("lifecycle") or row.get("status") or "WATCH"),
            "direction": str(row.get("direction") or "UNKNOWN"),
            "confidence": float(row.get("confidence") or 0),
            "certification_status": str(row.get("certification_status") or "PENDING"),
            "promotion_conditions": list(row.get("promotion_conditions") or []),
            "rejection_conditions": list(row.get("rejection_conditions") or []),
            "endpoints": list(row.get("endpoints") or []),
            "leg_count": int(row.get("leg_count") or max(0, len(row.get("endpoints") or []) - 1)),
            "wave_sequence": list(row.get("wave_sequence") or []),
            "wave_map": dict(row.get("wave_map") or {}) if isinstance(row.get("wave_map"), Mapping) else {},
            "rule_refs": list(row.get("rule_refs") or []),
        })
    if out:
        return out
    return [{
        "id": "P1", "rank": 1, "classification": "PRIMARY",
        "label": "CANONICAL STRUCTURE UNAVAILABLE — SAFE BLOCK",
        "pattern_family": "UNRESOLVED", "lifecycle": "BLOCKED", "direction": "UNKNOWN", "confidence": 0.0,
        "promotion_conditions": ["Bundled CSEA-1.0 or approved external canonical provider must construct canonical structural_state before CH3–CH12."],
        "rejection_conditions": [], "endpoints": [], "rule_refs": ["STRUCTURAL_ENGINE_REQUIRED"],
    }]


def _normalize_rules(structural: Mapping[str, Any], scenarios: list[dict]) -> list[dict]:
    rows = structural.get("rule_ledger") or structural.get("rules") or []
    if not isinstance(rows, list):
        rows = []
    for sc in structural.get("scenario_registry") or [] if isinstance(structural.get("scenario_registry"), list) else []:
        if isinstance(sc, Mapping) and isinstance(sc.get("rule_checks"), list):
            for r in sc["rule_checks"]:
                if isinstance(r, Mapping):
                    x = dict(r); x.setdefault("scenario_id", sc.get("id")); rows.append(x)
    out = []
    for i, row in enumerate(rows):
        if not isinstance(row, Mapping):
            continue
        raw_result = row.get("result", row.get("state", row.get("status", "NOT_EVALUATED")))
        out.append({
            "rule_id": str(row.get("rule_id") or row.get("id") or f"RULE_{i+1}"),
            "family": str(row.get("family") or row.get("category") or "Other"),
            "status": str(row.get("status") or raw_result),
            "result": raw_result,
            "scenario_id": str(row.get("scenario_id") or scenarios[0]["id"]),
            "evidence": row.get("evidence") if row.get("evidence") is not None else {"notes": row.get("reason") or row.get("notes") or ""},
            "consequence": str(row.get("consequence") or "EVIDENCE_RECORDED"),
            **({"severity": row.get("severity")} if row.get("severity") is not None else {}),
        })
    if out:
        return out
    return [{
        "rule_id": "STRUCTURAL_ENGINE_REQUIRED", "family": "Pre-Construction", "status": "UNTESTABLE", "result": "UNTESTABLE",
        "scenario_id": scenarios[0]["id"],
        "evidence": {"reason": "No canonical structural engine/provider emitted wave endpoints or rule evidence; final structural lock is intentionally blocked."},
        "consequence": "FINAL_LOCK_BLOCKED", "severity": "HARD",
    }]


def _levels(structural: Mapping[str, Any], *, finalized_only: bool = True) -> dict:
    lsm = structural.get("level_state_machine")
    if isinstance(lsm, Mapping) and isinstance(lsm.get("levels"), Mapping):
        state = str(lsm.get("current_state") or lsm.get("state") or "").upper()
        if not finalized_only or state in {"FINALIZED", "CERTIFIED", "LOCK_READY", "LOCKED"}:
            return dict(lsm["levels"])
    for k in ("finalized_structural_levels", "finalized_levels"):
        val = structural.get(k)
        if isinstance(val, Mapping):
            inner = val.get("levels")
            if isinstance(inner, Mapping):
                return dict(inner)
            if isinstance(inner, list):
                out = {}
                for i, row in enumerate(inner):
                    if not isinstance(row, Mapping):
                        continue
                    key = str(row.get("id") or row.get("name") or row.get("role") or f"level_{i+1}")
                    out[key] = dict(row)
                return out
            return dict(val)
    return {}


def _normalize_next_evidence(structural: Mapping[str, Any], blocked: bool) -> list[dict]:
    rows = structural.get("next_evidence") or structural.get("next_required_evidence") or structural.get("next_required_evidence_engine") or []
    if isinstance(rows, Mapping):
        rows = list(rows.values())
    out = []
    for i, row in enumerate(rows if isinstance(rows, list) else []):
        if isinstance(row, str):
            row = {"event": row}
        if not isinstance(row, Mapping):
            continue
        out.append({
            "id": str(row.get("id") or f"E{i+1}"), "priority": str(row.get("priority") or "MEDIUM"),
            "event": str(row.get("event") or row.get("description") or "Additional structural evidence"),
            "timeframe": str(row.get("timeframe") or "ALL"), "operator": str(row.get("operator") or "OBSERVE"),
            "threshold": row.get("threshold") if row.get("threshold") is not None else "N/A",
            "effect": str(row.get("effect") or "UPDATE_SCENARIO_STATE"),
        })
    if out:
        return out
    if blocked:
        return [{"id": "E-STRUCT", "priority": "CRITICAL", "event": "Canonical structural engine/provider output",
                 "timeframe": "ALL", "operator": "AVAILABLE", "threshold": "STRUCTURAL_STATE.json", "effect": "ENABLE_STRUCTURAL_CERTIFICATION"}]
    return []


def _data_quality_from_manifest(manifest: Mapping[str, Any], frames: Mapping[str, pd.DataFrame]) -> float:
    present = sum(1 for tf in ("1M", "1W", "1D", "3H", "1H") if isinstance(frames.get(tf), pd.DataFrame) and not frames[tf].empty)
    base = present / 5 * 100
    status = str(manifest.get("status") or "").upper()
    if "PROVISIONAL" in status:
        base = min(base, 75)
    if status.startswith("BLOCKED") or status.startswith("FAILED"):
        base = min(base, 25)
    return round(base, 1)


def _attach_chapter7_report_evidence(lock: dict, fullstack: Mapping[str, Any], output_dir: Path) -> dict:
    """Attach the actual non-gating CH7 result to the user-facing report lock.

    Full candidate output remains in CH7_CONCLUSIONS.json.  The locked report gets
    only a read-only presentation projection plus the artifact path/hash; a summary
    fallback is explicit and never creates per-candidate rows.
    """
    families = fullstack.get("families") if isinstance(fullstack.get("families"), Mapping) else {}
    chapter7 = families.get("chapter7_conclusions") if isinstance(families, Mapping) else None
    if not isinstance(chapter7, Mapping):
        chapter7 = fullstack.get("chapter7_conclusions") or fullstack.get("CH7_CONCLUSIONS")
    try:
        from runtime_output_layer import project_chapter7_evidence
    except ImportError:
        from engine.runtime_output_layer import project_chapter7_evidence
    if isinstance(chapter7, Mapping):
        artifact = output_dir / "CH7_CONCLUSIONS.json"
        artifact_sha = _sha256_file(artifact) if artifact.exists() else None
        lock["chapter7_evidence"] = project_chapter7_evidence(
            chapter7,
            full_evidence_artifact="CH7_CONCLUSIONS.json",
            full_evidence_sha256=artifact_sha,
        )
        return lock
    non_gating = fullstack.get("non_gating_chapter_evidence")
    summary = non_gating.get("CH7_CONCLUSIONS") if isinstance(non_gating, Mapping) else None
    if isinstance(summary, Mapping):
        lock["chapter7_evidence"] = project_chapter7_evidence(summary, full_evidence_artifact=None)
    return lock


def _build_lock(*, exchange: str, symbol: str, company: str, sector: str, frames: Mapping[str, pd.DataFrame],
                manifest: Mapping[str, Any], structural: Mapping[str, Any], fullstack: Mapping[str, Any],
                canonical_files: Mapping[str, Path], output_dir: Path, provider_meta: Mapping[str, Any],
                analysis_cutoff: Optional[dt.datetime] = None, temporal_integrity: Optional[Mapping[str, Any]] = None) -> dict:
    scenarios = _normalize_scenarios(structural)
    rules = _normalize_rules(structural, scenarios)
    mfe_mtf = deepcopy((fullstack.get("families") or {}).get("mfe_mtf") or {})
    mfe15 = deepcopy((fullstack.get("families") or {}).get("mfe_15m") or {})
    if not mfe15 and isinstance(mfe_mtf, Mapping):
        mfe15 = deepcopy((mfe_mtf.get("timeframes") or {}).get("15M") or {})
    mfe_by_scenario = mfe15.get("by_scenario") if isinstance(mfe15, Mapping) else {}
    if not isinstance(mfe_by_scenario, Mapping):
        mfe_by_scenario = {}
    for _sc in scenarios:
        _sid = str(_sc.get("id") or _sc.get("scenario_id") or "")
        if _sid in mfe_by_scenario:
            _sc["mfe_15m"] = deepcopy(mfe_by_scenario[_sid])
    _scenario_rows = structural.get("scenario_registry") or []
    if not isinstance(_scenario_rows, list):
        _scenario_rows = []
    canonical_rule_ledger_available = bool(structural and (structural.get("rule_ledger") or structural.get("rules") or any(isinstance(sc, Mapping) and sc.get("rule_checks") for sc in _scenario_rows)))
    lvls = _levels(structural, finalized_only=True)
    provisional_lvls = _levels(structural, finalized_only=False)
    structural_present = bool(structural)
    scg = fullstack.get("families", {}).get("structural_integrity") or fullstack.get("master_quality_gate", {}).get("structural_assurance") or {}
    scg_status = str(scg.get("status") or (fullstack.get("master_quality_gate") or {}).get("structural_state") or "BLOCKED_NO_CANONICAL_STRUCTURE")
    lock_permitted = bool(scg.get("final_structural_lock_permitted")) if isinstance(scg, Mapping) else False
    blocked = not structural_present or not lock_permitted

    canonical_sources = []
    for tf, path in canonical_files.items():
        canonical_sources.append({"source_name": path.name, "sha256": _sha256_file(path), "timeframe": tf, "rows": int(len(frames.get(tf, [])))})
    source_bundle_hash = hashlib.sha256("".join(sorted(x["sha256"] for x in canonical_sources)).encode()).hexdigest() if canonical_sources else _sha256_obj(manifest)

    completed = []
    for tf in ("1M", "1W", "1D", "3H", "1H", "15M"):
        if isinstance(frames.get(tf), pd.DataFrame) and not frames[tf].empty:
            completed.append({"timeframe_id": tf, "last_completed_bar": _last_completed(frames[tf]), "developing_bar_excluded": True})
    if not completed:
        completed = [{"timeframe_id": "1D", "last_completed_bar": "UNAVAILABLE", "developing_bar_excluded": True}]

    daily = frames.get("1D", pd.DataFrame()); weekly = frames.get("1W", pd.DataFrame())
    daily_close = _frame_close(daily); weekly_close = _frame_close(weekly)
    current_state = "BLOCKED_NO_CANONICAL_STRUCTURE" if not structural_present else str(
        (structural.get("level_state_machine") or {}).get("current_state") if isinstance(structural.get("level_state_machine"), Mapping) else structural.get("structural_state") or structural.get("current_state") or scg_status
    )
    governed_identity = (fullstack.get("structural_identity") or (fullstack.get("families") or {}).get("structural_identity") or {})
    governed_targets = (fullstack.get("governed_targets") or (fullstack.get("families") or {}).get("governed_targets") or {})
    governed_forecast = (fullstack.get("families") or {}).get("forecast") or {}
    governed_disclosure = fullstack.get("disclosure") or (fullstack.get("families") or {}).get("disclosure") or {}
    governed_audit = fullstack.get("audit_lineage") or (fullstack.get("families") or {}).get("audit_lineage") or {}
    participation = (fullstack.get("families") or {}).get("participation") or {}
    part_ok = str(participation.get("status") or "").upper() == "COMPUTED_VALID"
    part_score = participation.get("participation_score") or participation.get("score")
    coverage = fullstack.get("coverage") or {}
    data_quality = _data_quality_from_manifest(manifest, frames)
    structural_conf = float(scenarios[0].get("confidence") or 0) if scenarios and not blocked else (None if not scenarios else 0.0)

    runtime_path = output_dir / "NEOWAVE_V4_14_FULLSTACK_RUNTIME.json"
    runtime_hash = _sha256_file(runtime_path) if runtime_path.exists() else None
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    cutoff_dt = analysis_cutoff or _derive_analysis_cutoff(frames, manifest=manifest)[0]
    cutoff = cutoff_dt.isoformat() if cutoff_dt is not None else now_iso

    validation_state = "PASS" if lock_permitted else ("PROVISIONAL" if structural_present else "BLOCKED_NO_CANONICAL_STRUCTURE")
    warnings = list(manifest.get("warnings") or [])
    if not structural_present:
        warnings.append("Canonical structural engine/provider is not configured. This record is intentionally blocked and contains no fabricated wave count.")
    if provider_meta.get("status") == "FAILED":
        warnings.append("Structural provider failed: " + str(provider_meta.get("detail") or "unknown error")[:500])

    payload = {
        "schema_version": "2.2",
        "engine": {
            "name": "$NEOWAVE", "version": "4.14-CH3-SOURCE-HARDENED-FULLSTACK", "rule_profile": "NEOWAVE_CANONICAL",
            "schema_version": "2.2", "rule_engine_hash": _sha256_file(SKILL_PATH) if SKILL_PATH.exists() else _sha256_obj({"version": "4.14"}),
            "operational_policies": {"structural_firewall": True, "completed_bars_only": True, "no_fabricated_structure": True,
                                     "bridge_version": BRIDGE_VERSION, "v4_14_release_sha256": V414_CORE_RELEASE_SHA256, "structural_provider": dict(provider_meta)},
        },
        "instrument": {"symbol": symbol, "company": company or symbol, "exchange": exchange, "currency": "INR", "sector": sector or "UNCLASSIFIED"},
        "analysis_cutoff": str(cutoff),
        "cutoff_provenance": deepcopy((temporal_integrity or {}).get("cutoff_provenance") or {"source": (temporal_integrity or {}).get("cutoff_source") or manifest.get("analysis_cutoff_source") or "UNKNOWN", "status": "PROVENANCE_LIMITED"}),
        "temporal_integrity": deepcopy(dict(temporal_integrity or {
            "status": "PASS" if cutoff_dt is not None else "BLOCKED",
            "policy": "SINGLE_IMMUTABLE_ANALYSIS_CUTOFF",
            "analysis_cutoff": cutoff,
            "cutoff_source": manifest.get("analysis_cutoff_source"),
            "cutoff_timezone": "Asia/Kolkata",
            "structural_mutation_allowed": False,
        })),
        "source_manifest": {"canonical_sources": canonical_sources, "derived_sources": [], "visual_sources": [], "source_bundle_hash": source_bundle_hash,
                            "acquisition_manifest_status": manifest.get("status"), "structural_provider": dict(provider_meta)},
        "completed_bar_manifest": completed,
        "market_snapshot": {
            "canonical_daily": {"close": daily_close, "series": _frame_series(daily)},
            "canonical_weekly": {"close": weekly_close},
            "intraday_reconciliation": {"status": str(manifest.get("status") or "UNKNOWN")},
            "mtf_alignment_score": structural.get("mtf_alignment_score") if structural_present else None,
        },
        "scenario_registry": scenarios,
        "mfe_mtf": deepcopy(mfe_mtf),
        "mfe_15m": deepcopy(mfe15),
        "rule_ledger": rules,
        "rule_ledger_meta": {"canonical_rule_ledger_available": bool(canonical_rule_ledger_available), "fallback_guard_only": not bool(canonical_rule_ledger_available), "structural_engine_required": not bool(structural), "structural_provider_status": provider_meta.get("status") if isinstance(provider_meta, Mapping) else "UNKNOWN"},
        "level_state_machine": {"current_state": current_state, "levels": lvls, "transitions": list((structural.get("level_state_machine") or {}).get("transitions") or []) if isinstance(structural.get("level_state_machine"), Mapping) else []},
        "provisional_level_operands": {} if lvls == provisional_lvls else provisional_lvls,
        "structural_identity": deepcopy(governed_identity),
        "governed_targets": deepcopy(governed_targets),
        "structural_disclosure": deepcopy(governed_disclosure),
        "structural_lineage_audit": deepcopy(governed_audit),
        "next_evidence": _normalize_next_evidence(structural, blocked),
        "participation_evidence": {
            "status": "AVAILABLE" if part_ok else ("INSUFFICIENT_DATA" if participation else "NOT_AVAILABLE"),
            "role": "SUPPORTING_EVIDENCE_ONLY", "structural_mutation_allowed": False,
            "metrics": participation, "participation_confirmation_score": float(part_score) if isinstance(part_score, (int, float)) else None,
            "divergence_flags": [], "data_quality": {"score": data_quality},
        },
        "confidence_card": {
            "structural_interpretation": structural_conf,
            "evidence_completeness": float(coverage.get("coverage_pct") or 0),
            "data_confidence": data_quality,
            "forecast_confidence": (float(scenarios[0].get("confidence") or 0) if governed_forecast.get("targets") else None),
            "empirical_accuracy": None,
            "execution_confidence": (fullstack.get("families") or {}).get("execution", {}).get("execution_score"),
            "mtf_alignment": structural.get("mtf_alignment_score") if structural_present else None,
        },
        "forecast_record": (
            {**deepcopy(governed_forecast), "mfe_15m": deepcopy(mfe15)} if governed_forecast else {
                "frozen_at": now_iso,
                "forecast_id": f"{exchange}-{symbol}-{dt.datetime.now().strftime('%Y%m%d%H%M%S')}",
                "scenario_id": scenarios[0]["id"] if scenarios else None,
                "projections": [],
                "forecast_status": "UNAVAILABLE",
                "outcome_status": "BLOCKED",
                "mfe_mtf": deepcopy(mfe_mtf),
                "mfe_15m": deepcopy(mfe15),
            }
        ),
        "versioning": {"previous_lock_id": None, "change_log": [f"Generated by local bridge {BRIDGE_VERSION} using NEOWAVE V4.14 Chapter-3 Source-Hardened FULLSTACK."], "supersedes": None},
        "validation": {"analysis_validation": validation_state, "decision_map_validation": validation_state, "schema_validation": "PASS", "warnings": warnings,
                       "structural_certification": scg_status, "final_structural_lock_permitted": lock_permitted},
        "lock": {"hash_algorithm": "SHA256", "schema_hash": _sha256_file(SCHEMA_PATH) if SCHEMA_PATH.exists() else _sha256_obj({"schema": "2.2"}),
                 "source_bundle_hash": source_bundle_hash, "rule_engine_hash": _sha256_file(SKILL_PATH) if SKILL_PATH.exists() else _sha256_obj({"version": "4.14"}),
                 "payload_hash": "PENDING", "current_lock_id": f"NW-{exchange}-{symbol}-{dt.datetime.now().strftime('%Y%m%d%H%M%S')}"},
        "data_acquisition": {
            "engine": "$NEOWAVE_AUTONOMOUS_INPUT_V10",  # V2.2 schema compatibility constant
            "engine_version": str(manifest.get("engine_version") or "V11.6.0-MARE-EXCHANGE-YFINANCE-RECOVERY-FUSION"),
            "actual_engine": str(manifest.get("engine") or "$NEOWAVE_AUTONOMOUS_INPUT_V11_6_0_MARE_EXCHANGE_YF_FUSION"),
            "lineage": str(manifest.get("lineage") or ("USER_SUPPLIED_CANONICAL_OHLC" if str(manifest.get("status") or "").upper() == "READY_USER_CANONICAL" else "V11.6-CUMULATIVE-V11.5.1-LINEAGE")),
            "source_mode": str(manifest.get("status") or "UNKNOWN"),
            "manual_ohlc_upload_required": False, "manual_chart_upload_required": False,
            "cache": {"manifest_path": manifest.get("manifest_path")},
            "timeframe_coverage": {tf: ("PASS" if isinstance(frames.get(tf), pd.DataFrame) and not frames[tf].empty else "MISSING") for tf in ("1M", "1W", "1D", "3H", "1H")},
            "optional_timeframe_coverage": {"15M": ("PASS" if isinstance(frames.get("15M"), pd.DataFrame) and not frames["15M"].empty else "MISSING")},
            "retention_limited": bool("PROVISIONAL" in str(manifest.get("status") or "").upper()),
            "source_events": list(manifest.get("source_events") or []), "warnings": list(manifest.get("warnings") or []),
        },
        "chart_generation": {"source": "CANONICAL_OHLC", "manual_chart_required": False,
                             "generated_charts": list((manifest.get("generated_charts") or {}).values()) if isinstance(manifest.get("generated_charts"), Mapping) else []},
        "fullstack_runtime": {"runtime_version": fullstack.get("runtime_version"), "runtime_artifact_sha256": runtime_hash,
                              "coverage": coverage, "master_quality_gate": fullstack.get("master_quality_gate")},
        "governed_structural": {
            "structural_identity": deepcopy(governed_identity),
            "targets": deepcopy(governed_targets),
            "forecast": deepcopy(governed_forecast),
            "disclosure": deepcopy(governed_disclosure),
            "lineage_audit": deepcopy(governed_audit),
            "level_lock_state": "LOCKED" if lock_permitted else "BLOCKED",
        },
        "local_bridge": {"version": BRIDGE_VERSION, "structural_provider": dict(provider_meta), "safe_blocked_mode": blocked},
    }
    payload["lock"]["payload_hash"] = _sha256_obj({**payload, "lock": {**payload["lock"], "payload_hash": ""}})
    return payload



def _build_ier_payload(exchange: str, symbol: str, intelligence_bundle: Mapping[str, Any], direct_research: Mapping[str, Any],
                      financials: Mapping[str, Any], sector_intel: Mapping[str, Any]) -> dict:
    """Build the controller-facing IER-OS 2.0 payload from website source-gated inputs."""
    bundle = dict(intelligence_bundle or {})
    direct = dict(direct_research or {})
    payload: dict[str, Any] = dict(direct)
    payload.setdefault("symbol", symbol.upper())
    payload.setdefault("exchange", exchange.upper())
    module_map = {
        "research_business": "business",
        "research_management": "management",
        "research_forensic": "forensic",
        "research_macro": "macro",
        "research_catalyst": "catalyst",
        "research_stress": "stress",
        "research_valuation": "valuation",
    }
    connector_modules = {}
    for module_name, ier_name in module_map.items():
        raw = bundle.get(module_name)
        if raw is None:
            continue
        connector_modules[module_name] = raw
        if ier_name not in payload and raw:
            payload[ier_name] = raw
    if financials and "financial" not in payload:
        payload["financial"] = financials
    if sector_intel and "sector" not in payload:
        payload["sector"] = sector_intel
    if bundle.get("research_manifest") and "research_manifest" not in payload:
        payload["research_manifest"] = bundle["research_manifest"]
    explicit_keys = (
        "research_manifest", "sources", "claims", "peers", "scenarios", "forecast", "valuation_methods", "data_cutoff",
        "business", "fundamental", "financial", "management", "forensic", "catalyst", "variant_perception",
        "quality_gate", "locked_research_record", "delta", "order_flow", "ownership_changes", "institutional_holdings",
        "block_bulk_transactions", "bulk_block_deals", "macro", "stress", "industry", "moat", "driver_tree", "pipeline",
        "capacity", "order_book", "concentration", "earnings_quality", "roic", "returns_on_capital", "analyst_qa",
        "management_commentary", "promoter", "walk_the_talk", "capital_allocation", "governance", "audit", "shareholding",
        "holdings", "institutional_activity", "guidance", "outlook", "management_guidance", "consensus", "growth_triggers",
        "triggers", "forecast_model", "reverse_dcf", "risks", "thesis_breakers", "monitorables", "next_four_quarters",
        "pm_dashboard", "dashboard", "price_event_attribution", "historical_share_price", "valuation", "memo_sections",
    )
    for key in explicit_keys:
        if key in bundle and key not in payload:
            payload[key] = bundle[key]
    if connector_modules:
        payload["connector_modules"] = connector_modules
    payload["connector_dataset_status"] = {
        "modules_present": sorted(connector_modules),
        "module_count": len(connector_modules),
        "source": "WEBSITE_M3_INTELLIGENCE_BUNDLE",
        "structural_mutation_allowed": False,
    }
    return payload


def _run_v417_current_neowave(exchange: str, symbol: str, structural: Mapping[str, Any], frames: Mapping[str, pd.DataFrame], output_dir: Path, manifest: Mapping[str, Any],
                              institutional_research: Optional[Mapping[str, Any]] = None, prior_institutional_research: Optional[Mapping[str, Any]] = None,
                              runtime_core_inputs: Optional[Mapping[str, Any]] = None, precomputed_core_result: Optional[Mapping[str, Any]] = None,
                              sde_discovery: Optional[Mapping[str, Any]] = None) -> dict:
    """Run the V4.17 repaired Current-NeoWave/Post-Book candidate layer.

    V4.17 remains strictly subordinate to the Master-Bible Chapter 1-12 core and
    is structurally firewalled. It cannot mutate the canonical structural state.
    """
    if not V417_CONTROLLER_PATH.exists():
        return {"status":"NOT_CONFIGURED","engine_version":"4.17","reason":"V4.17 controller missing"}
    try:
        v417_path = str(V417_DIR)
        inserted = False
        if v417_path not in sys.path:
            sys.path.insert(0, v417_path); inserted = True
        try:
            ctrl=_load_module("neowave_v417_controller",V417_CONTROLLER_PATH)
        finally:
            if inserted and v417_path in sys.path:
                sys.path.remove(v417_path)
        tf=[]
        raw_tf=(structural.get("timeframes") or structural.get("mtf_structures") or [])
        if isinstance(raw_tf,Mapping): raw_tf=list(raw_tf.values())
        if isinstance(raw_tf,list): tf=[x for x in raw_tf if isinstance(x,Mapping)]
        monowaves=structural.get("monowaves") or structural.get("monowave_sequence") or []
        pattern=structural.get("pattern") or structural.get("current_pattern") or {}
        if not pattern:
            pattern={"family":structural.get("pattern_family"),"waves":structural.get("waves") or []}
        canonical = dict(structural or {})
        payload={
            "execution_order":["DATA","COMPLETED_BARS","SDE_DISCOVERY","CH3","CH4","CH5","CH6","CH7","CH8","CH9","CH10","CH11","CH12","SCENARIOS","POST_BOOK","MTF","SUPPORTING_INTELLIGENCE","NRVE","SCG","CONSISTENCY","MQG","LEVEL_LOCK","STANCE","DECISION_MAP","FORECAST","DELTA","INFOGRAPHIC","DISCLOSURE","AUDIT"],
            "canonical_structure":canonical,
            "master_bible_gates":structural.get("master_bible_gates") or {},
            "current_extension_required_gate":bool(structural.get("current_extension_required_gate",False)),
            "runtime_inputs": dict(runtime_core_inputs) if runtime_core_inputs is not None else {
                "exchange": exchange, "symbol": symbol, "output_dir": str(output_dir),
                "frames": frames, "manifest": dict(manifest or {}), "structural_state": canonical,
            },
            "current_extensions":{
                "timeframes":tf,
                "monowaves":monowaves,
                "pattern":pattern,
                "reliability":structural.get("reliability") or structural.get("neely_reliability") or {},
                "confirmation":structural.get("confirmation") or structural.get("type2_confirmation") or {},
                "scenarios":structural.get("scenario_registry") or structural.get("scenarios") or [],
            },
            "institutional_research": deepcopy(dict(institutional_research or {})),
            "prior_institutional_research": deepcopy(dict(prior_institutional_research or {})) if prior_institutional_research else None,
        }
        if runtime_core_inputs is not None or precomputed_core_result is not None or sde_discovery is not None:
            if not isinstance(runtime_core_inputs, Mapping) or not isinstance(precomputed_core_result, Mapping) or not isinstance(sde_discovery, Mapping):
                raise RuntimeError("PRECOMPUTED_CORE_REUSE_INCOMPLETE_BRIDGE_ARGUMENTS")
            payload["precomputed_core_reuse"] = ctrl.build_precomputed_core_reuse(
                runtime_core_inputs, precomputed_core_result, sde_discovery, RUNTIME_PATH
            )
        payload["_progress_callback"] = lambda stage, status, detail="": _v(f"V4.17_{stage}", status, detail)
        _atomic_json(output_dir / "IER_OS_V2_0_INPUT.json", payload.get("institutional_research") or {})
        out=ctrl.run(payload)
        out["release_sha256"]=V417_RELEASE_SHA256
        out["release_controller"]=str(V417_CONTROLLER_PATH)
        out["master_bible_sha256"]="2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
        out["source_release"]="NEOWAVE V4.17 MILESTONE 2 CURRENT NEO WAVE POST-BOOK SOURCE RECONCILED LIVE TRADING RELEASE"
        return out
    except Exception as exc:
        return {"status":"FAILED","engine_version":"4.17","error":str(exc),"release_sha256":V417_RELEASE_SHA256}

def _resolve_intelligence_bundle(exchange: str, symbol: str) -> Optional[Path]:
    candidates=[]
    data_root=os.getenv("NEOWAVE_DATA_DIR", "").strip()
    if data_root:
        candidates.append(Path(data_root).expanduser()/"intelligence_connectors"/_safe_symbol(exchange)/_safe_symbol(symbol)/"INTELLIGENCE_BUNDLE.json")
    candidates.extend([
        HERE / "local_inputs" / f"{exchange}_{symbol}_INTELLIGENCE_BUNDLE.json",
        HERE / "local_inputs" / f"{symbol}_INTELLIGENCE_BUNDLE.json",
    ])
    return next((p for p in candidates if p.exists()), None)


def _run_m3_connectors(exchange: str, symbol: str, bundle: Mapping[str, Any], output_dir: Path) -> dict:
    if not M3_CONNECTOR_PATH.exists():
        return {"status":"NOT_CONFIGURED","structural_mutation_allowed":False,"reason":"Milestone 3 connector layer missing"}
    try:
        mod=_load_module("neowave_intelligence_connectors_m3_bridge", M3_CONNECTOR_PATH)
        sector=mod.validate_sector_payload(symbol,bundle.get("sector_intelligence"))
        financial=mod.validate_financial_payload(symbol,bundle.get("financial"))
        research={m:mod.validate_research_payload(m,bundle.get(m)) for m in mod.RESEARCH_MODULES}
        outputs={"sector_intelligence":mod.suppress_if_unsupported(sector),"financial":mod.suppress_if_unsupported(financial),"financial_periods":mod.suppress_if_unsupported(financial)}
        outputs.update({m:mod.suppress_if_unsupported(v) for m,v in research.items()})
        runtime={"schema_version":"M3-1.0","exchange":exchange,"symbol":symbol,"outputs":outputs,
                 "valid_modules":[k for k,v in outputs.items() if v.get("display_status")=="COMPUTED_VALID"],
                 "suppressed_modules":[k for k,v in outputs.items() if v.get("display_status")!="COMPUTED_VALID"],
                 "status":"COMPUTED_VALID" if any(v.get("display_status")=="COMPUTED_VALID" for v in outputs.values()) else "SOURCE_NOT_AVAILABLE",
                 "structural_mutation_allowed":False,
                 "provenance_policy":"SOURCE-GATED; supporting evidence only; never mutates canonical NEOWAVE structure."}
        _atomic_json(output_dir/"INTELLIGENCE_CONNECTOR_RUNTIME.json", runtime)
        return runtime
    except Exception as exc:
        runtime={"schema_version":"M3-1.0","exchange":exchange,"symbol":symbol,"status":"VALIDATION_FAILED","outputs":{},"structural_mutation_allowed":False,"error":str(exc)}
        _atomic_json(output_dir/"INTELLIGENCE_CONNECTOR_RUNTIME.json",runtime)
        return runtime


def _project_legacy_fullstack_runtime(output_dir: Path) -> dict[str, Any] | None:
    """Bound the legacy V4.14 runtime artifact for FULLSTACK transport.

    The legacy runtime duplicates `metric_runtime` and `render_payload`, which are
    already emitted as separate subordinate artifacts. When their combined JSON
    serialization crosses the importer per-member limit, retain the canonical
    runtime projection and deterministic hashes of the omitted source fields.
    The original full runtime is retained locally under a non-bundled filename.
    """
    path = output_dir / "NEOWAVE_V4_14_FULLSTACK_RUNTIME.json"
    if not path.exists():
        return None
    raw = path.read_bytes()
    size = len(raw)
    sha = hashlib.sha256(raw).hexdigest()
    if size <= FULLSTACK_MEMBER_LIMIT_BYTES:
        return {"projected": False, "runtime_artifact_sha256": sha, "runtime_artifact_bytes": size}
    try:
        full = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"FULLSTACK_RUNTIME_PARSE_FAILED:{exc}") from exc
    if not isinstance(full, dict):
        raise RuntimeError("FULLSTACK_RUNTIME_NOT_OBJECT")

    heavy_fields = {}
    projection = dict(full)
    for key in ("metric_runtime", "render_payload"):
        if key in full:
            encoded = json.dumps(full[key], ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
            heavy_fields[key] = {
                "sha256": hashlib.sha256(encoded).hexdigest(),
                "serialized_bytes": len(encoded),
                "transport_source": "SEPARATE_SUBORDINATE_ARTIFACT",
            }
            projection.pop(key, None)

    projection["artifact_projection"] = {
        "schema": "NEOWAVE_V4_14_FULLSTACK_RUNTIME_PROJECTION",
        "version": "1.0",
        "reason": "FULLSTACK_MEMBER_LIMIT",
        "source_full_runtime_sha256": sha,
        "source_full_runtime_bytes": size,
        "omitted_fields": heavy_fields,
    }
    if "metric_runtime" in heavy_fields:
        metric_artifact = output_dir / "METRIC_RUNTIME_STATES.json"
        projection["metric_runtime_sha256"] = _sha256_file(metric_artifact) if metric_artifact.exists() else heavy_fields["metric_runtime"]["sha256"]
    if "render_payload" in heavy_fields:
        render_artifact = output_dir / "INFOGRAPHIC_RENDER_PAYLOAD.json"
        projection["render_payload_sha256"] = _sha256_file(render_artifact) if render_artifact.exists() else heavy_fields["render_payload"]["sha256"]

    projected_bytes = json.dumps(projection, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    if len(projected_bytes) > FULLSTACK_MEMBER_LIMIT_BYTES:
        _v(
            "FULLSTACK",
            "WARN",
            "FULLSTACK_RUNTIME_PROJECTION_EXCEEDS_MEMBER_LIMIT_BUT_JSON_ALLOWED:"
            f"{len(projected_bytes)}>{FULLSTACK_MEMBER_LIMIT_BYTES}",
        )

    archive_raw = output_dir / "NEOWAVE_V4_14_FULLSTACK_RUNTIME_FULL_SOURCE.json"
    if not archive_raw.exists():
        archive_raw.write_bytes(raw)
    _atomic_json(path, projection)
    projected_sha = _sha256_file(path)
    return {
        "projected": True,
        "runtime_artifact_sha256": projected_sha,
        "runtime_artifact_bytes": len(projected_bytes),
        "source_full_runtime_sha256": sha,
        "source_full_runtime_bytes": size,
        "projection_schema": projection["artifact_projection"]["schema"],
    }


def _bundle_member_priority(path: Path) -> tuple:
    """Prioritize canonical authority and reconciliation evidence over presentation artifacts."""
    name = path.name.upper()
    suffix = path.suffix.lower()
    size = path.stat().st_size
    if name == "LOCKED_ANALYSIS.JSON":
        return (0, 0, size, name)
    if "LOCKED_ANALYSIS" in name:
        return (0, 1, size, name)
    if suffix == ".json" and "FULLSTACK_RUNTIME" in name and "FULL_SOURCE" not in name:
        return (1, 0, size, name)
    if name == "METRIC_RUNTIME_STATES.JSON":
        return (1, 1, size, name)
    if name == "INFOGRAPHIC_RENDER_PAYLOAD.JSON":
        return (1, 2, size, name)
    if name == "INFOGRAPHIC_PAGE_PLAN.JSON":
        return (1, 3, size, name)
    if suffix == ".csv" and any(token in name for token in ("OHLC", "CANONICAL", "15M", "1H", "3H", "1D", "1W", "1M")):
        # Keep primary analysis timeframes before the optional micro chart if budget is tight.
        tf_rank = next((rank for token, rank in (("1D", 0), ("1H", 1), ("3H", 2), ("1W", 3), ("1M", 4), ("15M", 5)) if token in name), 6)
        return (2, tf_rank, size, name)
    if suffix == ".json":
        return (3, 0, size, name)
    if suffix in (".md", ".txt", ".log", ".pine"):
        return (4, 0, size, name)
    if suffix == ".svg":
        return (5, 0, size, name)
    if suffix in (".png", ".jpg", ".jpeg", ".webp"):
        return (6, 0, size, name)
    return (7, 0, size, name)


def _bundle_archive_name(path: Path, output_dir: Path) -> str:
    rel = path.relative_to(output_dir)
    return path.name if len(rel.parts) == 1 else "/".join(rel.parts)


def _bundle(output_dir: Path) -> Path:
    """Write a bounded evidence ZIP; keep the locked analysis and disclose omitted extras.

    The importer enforces NEOWAVE_MAX_BUNDLE_UNCOMPRESSED_BYTES on the *sum of
    uncompressed member sizes*. Historically this producer archived every JSON/CSV/chart
    without checking that aggregate, so a successful engine run could create an archive
    that its own importer rejected. We use the same environment limit, reserve headroom,
    and drop optional evidence in a deterministic priority order rather than emitting an
    invalid ZIP. Canonical locked analysis is mandatory and is never silently dropped.
    """
    bundle = output_dir / "FULLSTACK_EVIDENCE_BUNDLE.zip"
    include_ext = {".json", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".txt", ".log", ".md", ".pine"}
    excluded_names = {bundle.name, "stdout.log", "stderr.log", "NEOWAVE_V4_14_FULLSTACK_RUNTIME_FULL_SOURCE.json"}

    try:
        hard_limit = int(os.environ.get("NEOWAVE_MAX_BUNDLE_UNCOMPRESSED_BYTES", str(256 * 1024 * 1024)))
    except (TypeError, ValueError):
        hard_limit = 256 * 1024 * 1024
    if hard_limit <= 0:
        raise RuntimeError(f"FULLSTACK_BUNDLE_INVALID_UNCOMPRESSED_LIMIT:{hard_limit}")
    try:
        max_files = int(os.environ.get("NEOWAVE_MAX_BUNDLE_FILES", "250"))
    except (TypeError, ValueError):
        max_files = 250
    if max_files < 2:
        raise RuntimeError(f"FULLSTACK_BUNDLE_FILE_LIMIT_TOO_SMALL:{max_files}; need room for locked analysis and bundle manifest")

    # Keep the normal 10% headroom policy for ordinary runs. A large mandatory
    # LOCKED_ANALYSIS.json may legitimately exceed that conservative target while
    # still fitting below the importer's hard cap. In that case, expand the target
    # only for the mandatory lock, preserve at least max(1 MiB, 2%) hard headroom,
    # and use a bounded manifest reserve. Optional evidence remains first-to-omit.
    target_bytes = max(1, int(hard_limit * 0.90))
    manifest_reserve = min(64 * 1024, max(2 * 1024, int(target_bytes * 0.05)))
    payload_budget = max(1, target_bytes - manifest_reserve)
    budget_mode = "STANDARD_90_PERCENT_HEADROOM"
    reserved_headroom_bytes = hard_limit - target_bytes

    candidates = []
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file() or path.name in excluded_names or path.suffix.lower() not in include_ext:
            continue
        if path.resolve() == bundle.resolve():
            continue
        size = path.stat().st_size
        is_json = path.suffix.lower() == ".json"
        if size > FULLSTACK_MEMBER_LIMIT_BYTES and not is_json:
            raise RuntimeError(f"FULLSTACK_BUNDLE_MEMBER_LIMIT_EXCEEDED:{path.name}:{size}>{FULLSTACK_MEMBER_LIMIT_BYTES}")
        candidates.append(path)

    locked_candidates = [p for p in candidates if "LOCKED_ANALYSIS" in p.name.upper()]
    if not locked_candidates:
        raise RuntimeError("FULLSTACK_BUNDLE_REQUIRED_LOCK_MISSING: no LOCKED_ANALYSIS JSON found in output directory")
    primary_lock = next((p for p in locked_candidates if p.name.upper() == "LOCKED_ANALYSIS.JSON"), None)
    if primary_lock is None:
        primary_lock = locked_candidates[0]
    primary_lock_size = primary_lock.stat().st_size
    if primary_lock_size > payload_budget:
        reserved_headroom_bytes = max(1024 * 1024, int(hard_limit * 0.02))
        adaptive_target = hard_limit - reserved_headroom_bytes
        adaptive_manifest_reserve = min(256 * 1024, max(16 * 1024, int(adaptive_target * 0.001)))
        adaptive_payload_budget = adaptive_target - adaptive_manifest_reserve
        if adaptive_target <= 0 or primary_lock_size > adaptive_payload_budget:
            raise RuntimeError(
                f"FULLSTACK_BUNDLE_REQUIRED_LOCK_EXCEEDS_SAFE_BUDGET:{primary_lock_size} bytes; "
                f"safe_payload_budget={max(0, adaptive_payload_budget)} bytes; "
                f"reserved_headroom={reserved_headroom_bytes} bytes; importer_limit={hard_limit} bytes"
            )
        target_bytes = adaptive_target
        manifest_reserve = adaptive_manifest_reserve
        payload_budget = adaptive_payload_budget
        budget_mode = "ADAPTIVE_MANDATORY_LOCK_WITH_2_PERCENT_OR_1MIB_HEADROOM"
        reserved_headroom_bytes = hard_limit - target_bytes
    candidates.sort(key=_bundle_member_priority)

    # Always select the canonical lock first; any additional lock copies remain high
    # priority but may be omitted if the budget cannot carry all of them.
    selected = []
    omitted = []
    total_payload = 0
    candidate_limit = max_files - 1  # one slot reserved for FULLSTACK_BUNDLE_MANIFEST.json
    for path in candidates:
        size = path.stat().st_size
        is_lock = "LOCKED_ANALYSIS" in path.name.upper()
        if len(selected) >= candidate_limit:
            omitted.append((path, "FILE_COUNT_LIMIT"))
            continue
        if total_payload + size <= payload_budget:
            selected.append(path)
            total_payload += size
        elif is_lock and path.name.upper() == "LOCKED_ANALYSIS.JSON":
            raise RuntimeError(
                f"FULLSTACK_BUNDLE_REQUIRED_LOCK_EXCEEDS_BUDGET:{size} bytes; "
                f"target={target_bytes} bytes; importer_limit={hard_limit} bytes"
            )
        else:
            omitted.append((path, "AGGREGATE_SIZE_LIMIT"))

    # Do not allow the package to silently omit the canonical authority record.
    if not any(p.name.upper() == "LOCKED_ANALYSIS.JSON" for p in selected):
        primary_lock = next((p for p in locked_candidates if p.name.upper() == "LOCKED_ANALYSIS.JSON"), None)
        if primary_lock is None:
            primary_lock = locked_candidates[0]
        raise RuntimeError(
            f"FULLSTACK_BUNDLE_REQUIRED_LOCK_NOT_SELECTED:{primary_lock.name}; "
            f"target={target_bytes} bytes; importer_limit={hard_limit} bytes"
        )

    selected_set = {p.resolve() for p in selected}
    omitted = [(p, reason) for p, reason in omitted if p.resolve() not in selected_set]

    def make_manifest() -> bytes:
        included_records = [
            {"path": _bundle_archive_name(p, output_dir), "size_bytes": p.stat().st_size, "sha256": _sha256_file(p)}
            for p in selected
        ]
        omitted_records = [
            {"path": _bundle_archive_name(p, output_dir), "size_bytes": p.stat().st_size, "reason": reason}
            for p, reason in omitted[:100]
        ]
        obj = {
            "schema": "NEOWAVE_FULLSTACK_EVIDENCE_BUNDLE_MANIFEST_V1",
            "policy": "LOCK_FIRST_DETERMINISTIC_SIZE_BOUNDED_ADAPTIVE_MANDATORY_LOCK",
            "budget_mode": budget_mode,
            "importer_limit_bytes": hard_limit,
            "target_bytes": target_bytes,
            "reserved_headroom_bytes": reserved_headroom_bytes,
            "manifest_reserve_bytes": manifest_reserve,
            "mandatory_lock_path": _bundle_archive_name(primary_lock, output_dir),
            "mandatory_lock_bytes": primary_lock_size,
            "member_payload_bytes": sum(p.stat().st_size for p in selected),
            "included_member_count_excluding_manifest": len(selected),
            "omitted_member_count": len(omitted),
            "omitted_member_list_truncated": len(omitted) > len(omitted_records),
            "included_files": included_records,
            "omitted_files_sample": omitted_records,
            "structural_mutation_allowed": False,
        }
        return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    # In the unlikely event that the manifest itself exceeds the reservation, drop the
    # lowest-priority optional artifact and rebuild the manifest until the total fits.
    manifest_bytes = make_manifest()
    while total_payload + len(manifest_bytes) > target_bytes:
        removable = next((p for p in reversed(selected) if "LOCKED_ANALYSIS" not in p.name.upper()), None)
        if removable is None:
            raise RuntimeError(
                f"FULLSTACK_BUNDLE_LOCK_AND_MANIFEST_EXCEED_BUDGET:{total_payload + len(manifest_bytes)} "
                f"> {target_bytes} bytes (importer limit {hard_limit} bytes)"
            )
        selected.remove(removable)
        total_payload -= removable.stat().st_size
        omitted.append((removable, "MANIFEST_HEADROOM_LIMIT"))
        manifest_bytes = make_manifest()

    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in selected:
            zf.write(path, arcname=_bundle_archive_name(path, output_dir))
        zf.writestr("FULLSTACK_BUNDLE_MANIFEST.json", manifest_bytes)

    with zipfile.ZipFile(bundle, "r") as zf:
        final_total = sum(info.file_size for info in zf.infolist() if not info.is_dir() and not info.filename.startswith("__MACOSX/"))
        final_count = sum(1 for info in zf.infolist() if not info.is_dir() and not info.filename.startswith("__MACOSX/"))
    if final_total > hard_limit or final_count > max_files:
        raise RuntimeError(
            f"FULLSTACK_BUNDLE_POSTBUILD_LIMIT_ASSERTION_FAILED:total={final_total}/{hard_limit}; "
            f"files={final_count}/{max_files}"
        )

    _v(
        "FULLSTACK_BUNDLE", "PASS" if not omitted else "WARN",
        f"UNCOMPRESSED_BUDGET:total={final_total}:target={target_bytes}:limit={hard_limit}:"
        f"included={final_count}:omitted={len(omitted)}:manifest=FULLSTACK_BUNDLE_MANIFEST.json",
    )
    return bundle


def _v(stage: str, status: str, detail: str = "") -> None:
    line = f"NEOWAVE_EVENT|{stage}|{status}|{detail}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        # Windows CP1252 console: preserve the UTF-8 audit artifacts but keep the
        # live process alive by emitting an escaped console representation.
        stream = getattr(sys, "stdout", None)
        if stream is not None:
            try:
                stream.write(line.encode(getattr(stream, "encoding", None) or "ascii", errors="backslashreplace").decode(getattr(stream, "encoding", None) or "ascii") + "\n")
                stream.flush()
            except Exception:
                pass

def main() -> int:
    ap = argparse.ArgumentParser(description="NEOWAVE local canonical bridge for the v2.1 local Terminal")
    ap.add_argument("--exchange", default="NSE"); ap.add_argument("--symbol", required=True); ap.add_argument("--output-dir", required=True)
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--canonical-dir"); ap.add_argument("--structural-json"); ap.add_argument("--analysis-cutoff", help="Immutable point-in-time cutoff (ISO-8601; naive timestamps interpreted as Asia/Kolkata)")
    ap.add_argument("--company"); ap.add_argument("--sector"); ap.add_argument("--no-charts", action="store_true"); ap.add_argument("--no-context-autofetch", action="store_true")
    ap.add_argument("--ch2-policy", help="Explicit CH2_ANALYTICAL_PRICE_SERIES_BUILD_INPUT_1_0 JSON policy file")
    ap.add_argument("--mda-receipts-dir", help="Directory containing one signed MDA receipt per timeframe (15M.json, 1H.json, 3H.json, 1D.json, 1W.json, 1M.json); defaults to <source-dir>/mda_receipts")
    ap.add_argument("--mda-trust-roots", help="Active Ed25519 trust-root JSON file with schema MDA-2.2-TRUST-ROOTS-1.0")
    args = ap.parse_args()

    exchange = _safe_symbol(args.exchange or "NSE")
    symbol = _safe_symbol(args.symbol)
    if exchange not in {"NSE", "BSE"} or not symbol:
        raise SystemExit("exchange must be NSE/BSE and symbol must be non-empty")
    output_dir = Path(args.output_dir).resolve(); output_dir.mkdir(parents=True, exist_ok=True)
    canonical_out = output_dir / "canonical"
    provider_out = output_dir / "structural_provider"
    if canonical_out.exists() and any(canonical_out.iterdir()):
        stale_report = {
            "schema": MDA_INGRESS_REPORT_SCHEMA,
            "status": "BLOCKED",
            "policy": "MDA-2.2_SIGNED_SOURCE_BYTE_ADMISSION_FAIL_CLOSED",
            "blockers": ["OUTPUT_DIRECTORY_CONTAINS_PREEXISTING_CANONICAL_ARTIFACTS_USE_A_FRESH_RUN_DIRECTORY"],
            "authority": {"canonical_selection": None, "certification_authority": "NONE",
                          "final_lock_permitted": False, "structural_mutation_allowed": False},
            "raw_source_bytes_modified": False,
        }
        _atomic_json(output_dir / "MDA_ADMISSION_REPORT.json", stale_report)
        _v("MDA_INGRESS", "BLOCKED", stale_report["blockers"][0])
        return 2
    _v("BOOT","RUNNING",f"Loading V4.14 core runtime for {exchange}:{symbol}")
    runtime = _load_module("neowave_v414_local_runtime", RUNTIME_PATH)
    _v("BOOT","PASS","V4.14 core runtime loaded")

    end_d = dt.date.fromisoformat(args.end) if args.end else _today_ist()
    start_d = dt.date.fromisoformat(args.start) if args.start else _default_start(end_d)
    min_allowed = dt.date.fromisoformat(os.environ.get("NEOWAVE_MIN_DATA_DATE", "1980-01-01"))
    max_allowed = _today_ist() + dt.timedelta(days=2)
    if start_d < min_allowed or end_d < min_allowed or end_d > max_allowed or start_d > end_d:
        raise SystemExit(f"INVALID_DATA_DATE_WINDOW:start={start_d}:end={end_d}:allowed={min_allowed}..{max_allowed}")

    local_canonical = Path(args.canonical_dir).expanduser() if args.canonical_dir else None
    if local_canonical is None:
        env_canonical = os.getenv("NEOWAVE_CANONICAL_DIR", "").strip()
        if env_canonical:
            local_canonical = Path(env_canonical).expanduser()
    if local_canonical is None:
        auto_local = HERE / "canonical_inputs" / exchange / symbol
        if auto_local.exists():
            local_canonical = auto_local

    if local_canonical is not None:
        if not local_canonical.exists():
            raise SystemExit(f"USER_CANONICAL_DIRECTORY_NOT_FOUND_NO_AUTO_FALLBACK:{local_canonical}")
        source_dir = local_canonical.resolve()
        source_paths, source_path_errors = _resolve_mda_source_paths(source_dir, exchange, symbol)
        if source_path_errors:
            _atomic_json(output_dir / "MDA_ADMISSION_REPORT.json", {
                "schema": MDA_INGRESS_REPORT_SCHEMA, "status": "BLOCKED",
                "policy": "MDA-2.2_SIGNED_SOURCE_BYTE_ADMISSION_FAIL_CLOSED",
                "required_timeframes": list(MDA_TIMEFRAMES), "source_checks": {},
                "blockers": [f"{tf}:{reason}" for tf, reason in sorted(source_path_errors.items())],
                "authority": {"canonical_selection": None, "certification_authority": "NONE",
                              "final_lock_permitted": False, "structural_mutation_allowed": False},
                "raw_source_bytes_modified": False,
            })
            _v("MDA_INGRESS", "BLOCKED", json.dumps(source_path_errors, sort_keys=True))
            return 2
        _v("MDA_INGRESS", "RUNNING", f"Verifying signed six-timeframe source receipts in {source_dir}")
    else:
        # Provider output is isolated from canonical exports. A stale file in the
        # canonical output directory can never be selected as an acquisition fallback.
        source_dir = output_dir / "mda_source_ingress"
        source_dir.mkdir(parents=True, exist_ok=True)
        _v("DATA_ACQUISITION", "RUNNING", f"Acquiring market data {start_d} → {end_d} into isolated MDA ingress")
        manifest, _untrusted_acquired_frames = runtime.acquire_market_data(
            exchange, symbol, str(start_d), str(end_d), str(DEFAULT_CACHE), str(source_dir), not args.no_charts)
        manifest_files = manifest.get("canonical_files") if isinstance(manifest, Mapping) else None
        source_paths, source_path_errors = _resolve_mda_source_paths(
            source_dir, exchange, symbol, manifest_files, require_manifest_paths=True)
        if source_path_errors:
            _atomic_json(output_dir / "MDA_ADMISSION_REPORT.json", {
                "schema": MDA_INGRESS_REPORT_SCHEMA, "status": "BLOCKED",
                "policy": "MDA-2.2_SIGNED_SOURCE_BYTE_ADMISSION_FAIL_CLOSED",
                "required_timeframes": list(MDA_TIMEFRAMES), "source_checks": {},
                "blockers": [f"{tf}:{reason}" for tf, reason in sorted(source_path_errors.items())],
                "acquisition_manifest_sha256": _sha256_obj(manifest),
                "authority": {"canonical_selection": None, "certification_authority": "NONE",
                              "final_lock_permitted": False, "structural_mutation_allowed": False},
                "raw_source_bytes_modified": False,
            })
            _v("MDA_INGRESS", "BLOCKED", json.dumps(source_path_errors, sort_keys=True))
            return 2

    receipts_dir = Path(args.mda_receipts_dir).expanduser() if args.mda_receipts_dir else (source_dir / "mda_receipts")
    trust_roots_value = args.mda_trust_roots or os.getenv("NEOWAVE_MDA_TRUST_ROOTS_FILE", "").strip()
    trust_roots_path = Path(trust_roots_value).expanduser() if trust_roots_value else None
    frames, ch2_source_frames, mda_report = _mda_ingress_admit(
        source_paths, receipts_dir, trust_roots_path, output_dir / "MDA_ADMISSION_REPORT.json")
    if mda_report.get("status") != "ADMITTED":
        _v("MDA_INGRESS", "BLOCKED", ";".join(mda_report.get("blockers", [])[:12]) or "MDA admission did not return ADMITTED")
        return 2
    _v("MDA_INGRESS", "PASS", "All six exact source CSV byte streams verified against active Ed25519 trust roots and timeframe-bound receipts")

    # No source value enters the canonical path until the complete six-timeframe
    # MDA gate has passed. Acquired in-memory frames are deliberately discarded.
    canonical_out.mkdir(parents=True, exist_ok=True)
    _v("OHLC_CANONICALIZATION", "PASS", "Loaded only MDA-admitted source frames: " +
       ", ".join(f"{tf}={len(frame)} rows" for tf, frame in sorted(frames.items())))
    if local_canonical is not None:
        manifest = {"status": "READY_MDA_ADMITTED_USER_CANONICAL", "engine": "LOCAL_CANONICAL_DIR",
                    "engine_version": "LOCAL-CANONICAL-1.0", "actual_engine": "LOCAL_CANONICAL_DIR",
                    "lineage": "USER_SUPPLIED_CANONICAL_OHLC_MDA_ADMITTED",
                    "instrument": {"exchange": exchange, "symbol": symbol}, "warnings": [], "source_events": [],
                    "local_canonical_dir": str(local_canonical.resolve()),
                    "mda_admission_report_sha256": mda_report["report_sha256"]}
    else:
        manifest.setdefault("mda_admission_report_sha256", mda_report["report_sha256"])
        manifest["lineage"] = str(manifest.get("lineage") or "PROVIDER_ACQUISITION") + "+MDA_SIGNED_SOURCE_ADMISSION"
    canonical_files = _copy_or_save_frames(frames, canonical_out, exchange, symbol)
    ch2_build_input = None
    ch2_policy_source = None
    ch2_candidate_paths = []
    if getattr(args, "ch2_policy", None):
        _explicit_ch2_path = Path(args.ch2_policy).expanduser()
        if not _explicit_ch2_path.is_file():
            raise SystemExit(f"CH2_EXPLICIT_POLICY_FILE_NOT_FOUND:{_explicit_ch2_path}")
        ch2_candidate_paths.append(_explicit_ch2_path)
    if local_canonical is not None:
        ch2_candidate_paths.append(local_canonical / "CH2_PRICE_SERIES_POLICY.json")
    env_ch2_policy = os.getenv("NEOWAVE_CH2_POLICY_FILE", "").strip()
    if env_ch2_policy:
        ch2_candidate_paths.append(Path(env_ch2_policy).expanduser())
    inline_policy = manifest.get("ch2_analytical_price_series_build_input") if isinstance(manifest, Mapping) else None
    for _candidate in ch2_candidate_paths:
        if _candidate.is_file():
            ch2_build_input = _load_json(_candidate)
            ch2_policy_source = str(_candidate.resolve())
            break
    if ch2_build_input is None and isinstance(inline_policy, Mapping):
        ch2_build_input = deepcopy(dict(inline_policy))
        ch2_policy_source = "ACQUISITION_MANIFEST_INLINE"
    if isinstance(manifest, dict):
        manifest["ch2_price_series_policy_source"] = ch2_policy_source or "NOT_PROVIDED"
        manifest["ch2_price_series_policy_sha256"] = _sha256_obj(ch2_build_input) if isinstance(ch2_build_input, Mapping) else None
    manifest_path = output_dir / "ACQUISITION_MANIFEST.json"; _atomic_json(manifest_path, manifest)

    # Reject impossible epoch/date artifacts before SDE or structural adjudication.
    # This catches malformed 1969/1970 provider/cache timestamps fail-closed.
    min_year = int(os.environ.get("NEOWAVE_MIN_DATA_YEAR", "1980"))
    max_year = _today_ist().year + 1
    for _tf, _df in (frames or {}).items():
        if _df is None or getattr(_df, "empty", True):
            continue
        _tc = next((c for c in ("CandleEnd","candleend","Timestamp","timestamp","TradeDate","Date","datetime","Datetime","CandleStart") if c in _df.columns), None)
        if _tc is None:
            continue
        _ts = pd.to_datetime(_df[_tc], errors="coerce").dropna()
        if _ts.empty:
            continue
        if int(_ts.min().year) < min_year or int(_ts.max().year) > max_year:
            raise SystemExit(f"INVALID_OHLC_TIMESTAMP_RANGE:{_tf}:{_ts.min()}->{_ts.max()}")

    # Establish one immutable point-in-time snapshot from the latest actually available
    # completed canonical candle before any structural engine is invoked. Explicit or
    # pinned historical cutoffs remain reproducible; a cutoff beyond loaded data fails closed.
    analysis_cutoff, cutoff_source = _derive_analysis_cutoff(frames, explicit=args.analysis_cutoff, manifest=manifest)
    if analysis_cutoff is None:
        manifest["analysis_cutoff"] = None
        manifest["analysis_cutoff_source"] = cutoff_source
        manifest["temporal_integrity"] = {
            "status": "BLOCKED",
            "policy": "SINGLE_IMMUTABLE_ANALYSIS_CUTOFF",
            "reason": "NO_COMPLETED_ANALYSIS_CUTOFF_AVAILABLE",
            "cutoff_source": cutoff_source,
            "cutoff_provenance": {"source": cutoff_source, "immutability": "RESOLVED_ONCE_BEFORE_SDE_CSEA_MFE"},
            "structural_mutation_allowed": False,
        }
        temporal_integrity = manifest["temporal_integrity"]
    else:
        frames, temporal_integrity = _filter_frames_as_of_cutoff(frames, analysis_cutoff)
        _assert_temporal_integrity(frames, analysis_cutoff)
        # _filter_frames_as_of_cutoff validates bar timing but cannot know which
        # upstream input selected the immutable cutoff. Preserve that provenance
        # before replacing the acquisition manifest's temporal-integrity object.
        temporal_integrity["cutoff_source"] = cutoff_source
        temporal_integrity["cutoff_provenance"] = {
            "source": cutoff_source,
            "explicit_argument_present": bool(args.analysis_cutoff),
            "manifest_cutoff_present": bool(manifest.get("analysis_cutoff")),
            "environment_cutoff_present": bool(os.getenv("NEOWAVE_ANALYSIS_CUTOFF", "").strip()),
            "fallback_source": cutoff_source if cutoff_source.startswith("LATEST_COMPLETED_CANONICAL_BAR_") else None,
            "immutability": "RESOLVED_ONCE_BEFORE_SDE_CSEA_MFE",
        }
        manifest["analysis_cutoff"] = analysis_cutoff.isoformat()
        manifest["analysis_cutoff_source"] = cutoff_source
        manifest["temporal_integrity"] = temporal_integrity
        manifest.setdefault("warnings", [])
        future_counts = {tf:int(v) for tf,v in temporal_integrity.get("future_rows_excluded", {}).items() if int(v)}
        if future_counts:
            manifest["warnings"].append("TEMPORAL_SNAPSHOT_PROJECTED: future rows were excluded before structural analysis: " + json.dumps(future_counts, sort_keys=True))
        _v("TEMPORAL_INTEGRITY", "PASS", f"Immutable cutoff={analysis_cutoff.isoformat()}; source={cutoff_source}; excluded={temporal_integrity.get('excluded_rows',0)}")
        _stale_tf = temporal_integrity.get("stale_primary_timeframes") or []
        _partial_excluded = temporal_integrity.get("partial_bar_rows_excluded") or {}
        _v("TIMEFRAME_FRESHNESS", "WARN" if _stale_tf else "PASS", f"stale={','.join(_stale_tf) if _stale_tf else 'none'}; partial_rows_excluded={sum(_partial_excluded.values())}; per_timeframe=ANALYSIS_CUTOFF_MANIFEST.json")
    canonical_files = _copy_or_save_frames(frames, canonical_out, exchange, symbol)
    # This is evidence from the admitted, cutoff-filtered canonical data itself—not
    # wall-clock time or an exchange-calendar guess. The MFE final-emission gate
    # requires this manifest field and blocks target/ETA if it is absent.
    _latest_by_timeframe: dict[str, str] = {}
    for _tf, _frame in (frames or {}).items():
        if _frame is None or getattr(_frame, "empty", True):
            continue
        _time_col = next((c for c in ("Timestamp", "CandleEnd", "candleend", "timestamp", "TradeDate", "Date", "datetime", "Datetime") if c in _frame.columns), None)
        if _time_col is None:
            continue
        _stamp_series = pd.to_datetime(_frame[_time_col], errors="coerce").dropna()
        if not _stamp_series.empty:
            _latest_by_timeframe[str(_tf).upper()] = _stamp_series.max().isoformat()
    manifest["latest_completed_bars"] = dict(sorted(_latest_by_timeframe.items()))
    manifest["latest_completed_bar"] = max(_latest_by_timeframe.values(), key=lambda v: pd.Timestamp(v).value) if _latest_by_timeframe else None
    manifest["latest_completed_bar_source"] = "LATEST_TIMESTAMP_FROM_CUTOFF_FILTERED_CANONICAL_FRAMES"
    manifest["latest_completed_bar_status"] = "PASS" if manifest["latest_completed_bar"] else "BLOCKED_NO_CANONICAL_COMPLETED_BAR"
    _atomic_json(output_dir / "ANALYSIS_CUTOFF_MANIFEST.json", manifest.get("temporal_integrity") or {"status":"BLOCKED"})
    _atomic_json(output_dir / "ACQUISITION_MANIFEST.json", manifest)

    # Preserve user-uploaded chart evidence as a read-only source manifest. The current V4.17
    # extension engine does not fabricate wave structure from pixels; it receives chart evidence
    # metadata and can use it for provenance/audit without mutating canonical structure.
    chart_manifest = {"exchange": exchange, "symbol": symbol, "status": "NOT_AVAILABLE", "charts": []}
    if local_canonical is not None and local_canonical.exists():
        candidates = []
        for root_name in ("charts", "uploaded_charts", "chart_evidence", "visual_evidence"):
            root = local_canonical / root_name
            if root.exists(): candidates.extend([x for x in root.rglob("*") if x.is_file()])
        # Also accept a manifest emitted by the website workspace importer.
        cm = local_canonical / "CHART_EVIDENCE_MANIFEST.json"
        if cm.exists():
            try: chart_manifest = json.loads(cm.read_text(encoding="utf-8"))
            except Exception: pass
        if candidates:
            chart_manifest["status"] = "AVAILABLE"
            chart_manifest["charts"] = [{"path": str(x), "filename": x.name, "sha256": _sha256_file(x), "size_bytes": x.stat().st_size} for x in sorted(set(candidates))]
    _atomic_json(output_dir / "CHART_EVIDENCE_MANIFEST.json", chart_manifest)
    _v("SDE_DISCOVERY","RUNNING", "Generating deterministic structural candidates before canonical provider resolution")
    range_ohlc_context: dict[str, Any] = {}
    structural_discovery = _run_sde_discovery(
        exchange, symbol, frames, output_dir, manifest, ch2_build_input, ch2_source_frames,
        range_ohlc_out=range_ohlc_context,
    )
    _v("SDE_DISCOVERY", "PASS" if structural_discovery.get("status") == "PASS" else structural_discovery.get("status","BLOCKED"), f"candidates={structural_discovery.get('candidate_count',0)}; mutation={structural_discovery.get('structural_mutation_allowed',False)}")
    if structural_discovery.get("status") != "PASS":
        # No explicit structural JSON, bundled CSEA or external command may
        # bypass the required Chapter 2 → SDE evidence input gate.
        structural, provider_meta = {}, {"provider":"CH2_SDE_REQUIRED_GATE", "status":"BLOCKED",
            "detail":"CH2/SDE content binding or SDE-to-OHLC index alignment did not pass"}
    else:
        _v("CANONICAL_STRUCTURAL_ENGINE","RUNNING","Resolving explicit provider or bundled CSEA-1.0 OHLC→canonical structural construction")
        _structural_range_frames = range_ohlc_context.get("frames") if range_ohlc_context.get("status") == "PASS" else frames
        structural, provider_meta = _resolve_structural_state(args, exchange, symbol, canonical_out, manifest_path, provider_out, _structural_range_frames, structural_discovery, manifest)
    _v("CANONICAL_STRUCTURAL_ENGINE","PASS" if structural else "BLOCKED",provider_meta.get("status","") if isinstance(provider_meta,dict) else "provider resolved")
    gate = {
        "stage": "STRUCTURAL_PROVIDER_GATE",
        "status": "PASS" if structural else "BLOCKED",
        "provider_configured": bool(structural),
        "provider": provider_meta.get("provider") if isinstance(provider_meta, Mapping) else None,
        "canonical_structural_state": "PRESENT" if structural else "ABSENT",
        "sde_candidates": int(structural_discovery.get("candidate_count") or 0),
        "sde_promotion": "PROHIBITED",
        "ch3_ch12_adjudication": "READY" if structural else "NOT_STARTED",
        "scg": "ELIGIBLE_FOR_DOWNSTREAM_ADJUDICATION" if structural else "NOT_ELIGIBLE",
        "mqg": "DOWNSTREAM" if structural else "NOT_ELIGIBLE",
        "level_lock": "DOWNSTREAM_ONLY" if structural else "BLOCKED",
        "decision_map": "LOCKED_LEVELS_ONLY" if structural else "LOCKED_LEVELS_UNAVAILABLE",
        "structural_mutation_allowed": False,
        "detail": (provider_meta.get("detail") if isinstance(provider_meta, Mapping) else None),
    }
    _atomic_json(output_dir / "STRUCTURAL_PROVIDER_GATE.json", gate)

    # Research Discovery is a supporting-intelligence phase. It is explicitly
    # bounded for Windows and never receives structural mutation authority.
    _v("RESEARCH_DISCOVERY", "RUNNING", "Acquiring permitted public evidence without bypassing access controls")
    try:
        research_discovery = run_research_discovery(exchange, symbol, output_dir)
    except Exception as exc:
        research_discovery = {
            "engine": "RESEARCH-INGRESS-1.0",
            "status": "SOURCE_NOT_AVAILABLE",
            "exchange": exchange,
            "symbol": symbol,
            "records": [],
            "verified_document_count": 0,
            "attempted_document_count": 0,
            "runtime_guard": {
                "windows_safe": True,
                "terminal_reason": f"RESEARCH_DISCOVERY_RUNTIME_ERROR:{type(exc).__name__}",
                "budget_exhausted": False,
                "bounded_network_requests": True,
                "unbounded_socket_waits_allowed": False,
                "unix_signal_dependency": False,
            },
            "source_policy": {"public_evidence_only": True, "robots_respected": True, "structural_mutation_allowed": False},
            "error": str(exc),
        }
        _atomic_json(output_dir / "RESEARCH_DISCOVERY.json", research_discovery)
    _v("RESEARCH_DISCOVERY", research_discovery.get("status", "SOURCE_NOT_AVAILABLE"), f"verified={research_discovery.get('verified_document_count',0)}; attempted={research_discovery.get('attempted_document_count',0)}; terminal={((research_discovery.get('runtime_guard') or {}).get('terminal_reason') or 'NONE')}")

    if structural:
        _atomic_json(output_dir / "STRUCTURAL_STATE.json", structural)
    _atomic_json(output_dir / "STRUCTURAL_PROVIDER_STATUS.json", provider_meta)

    intelligence_bundle = {}
    bundle_path = _resolve_intelligence_bundle(exchange, symbol)
    if bundle_path:
        intelligence_bundle = _load_json(bundle_path)
        _v("INTELLIGENCE_CONNECTORS","RUNNING",f"Validating Milestone 3 connector bundle from {bundle_path}")
    else:
        _v("INTELLIGENCE_CONNECTORS","SOURCE_NOT_AVAILABLE","No local connector bundle configured; supporting modules remain suppressed")
    connector_runtime = _run_m3_connectors(exchange, symbol, intelligence_bundle, output_dir)
    _v("INTELLIGENCE_CONNECTORS", "PASS" if connector_runtime.get("valid_modules") else "SUPPRESSED", f"valid={len(connector_runtime.get("valid_modules",[]))}; suppressed={len(connector_runtime.get("suppressed_modules",[]))}")
    financials = _load_json(_resolve_optional_input(exchange, symbol, "FINANCIALS"))
    research = _load_json(_resolve_optional_input(exchange, symbol, "RESEARCH"))
    sector_intel = _load_json(_resolve_optional_input(exchange, symbol, "SECTOR_INTELLIGENCE"))
    # Promote only source-gated M3 payloads into supporting-layer inputs. Never touch canonical structure.
    if connector_runtime.get("outputs",{}).get("financial",{}).get("status") == "COMPUTED_VALID":
        financials = intelligence_bundle.get("financial") or financials
    if connector_runtime.get("outputs",{}).get("sector_intelligence",{}).get("status") == "COMPUTED_VALID":
        sector_intel = intelligence_bundle.get("sector_intelligence") or sector_intel
    valid_research={m:v for m,v in connector_runtime.get("outputs",{}).items() if m.startswith("research_") and isinstance(v,dict) and v.get("status")=="COMPUTED_VALID"}
    if valid_research:
        research = {m:intelligence_bundle.get(m) for m in valid_research}
    sector = args.sector or structural.get("sector") or ((sector_intel.get("sector") or {}).get("name") if sector_intel else None)
    prior_ier_path = _resolve_optional_input(exchange, symbol, "PRIOR_INSTITUTIONAL_RESEARCH")
    direct_ier_path = _resolve_optional_input(exchange, symbol, "INSTITUTIONAL_RESEARCH")
    direct_ier = _load_json(direct_ier_path) if direct_ier_path else research
    # Stock-bound canonical IER ingress stores the full wrapper. The controller
    # receives only its immutable institutional_research payload; identity/lock
    # metadata remains persisted by the ingress layer and cannot alter structure.
    if isinstance(direct_ier, Mapping) and direct_ier.get("schema") == "NEOWAVE_IER_CANONICAL_RESEARCH_INPUT" and isinstance(direct_ier.get("institutional_research"), Mapping):
        wrapper = dict(direct_ier)
        inner = deepcopy(dict(direct_ier.get("institutional_research") or {}))
        # Promote only research metadata that belongs to IER itself; structural
        # fields remain outside this payload and are never accepted here.
        for key in ("research_manifest", "sources", "claims", "peers", "scenarios", "forecast", "valuation_methods", "data_cutoff"):
            if key in wrapper and key not in inner:
                inner[key] = deepcopy(wrapper[key])
        direct_ier = inner
    ier_payload = _build_ier_payload(exchange, symbol, intelligence_bundle, direct_ier, financials, sector_intel)
    _atomic_json(output_dir / "IER_OS_V2_0_SOURCE_WIRING.json", {
        "status": "READY" if ier_payload.get("connector_dataset_status", {}).get("module_count") or direct_ier else "DEPENDENCY_MISSING",
        "source": "WEBSITE_M3_INTELLIGENCE_BUNDLE",
        "module_count": int((ier_payload.get("connector_dataset_status") or {}).get("module_count") or 0),
        "modules": list((ier_payload.get("connector_dataset_status") or {}).get("modules_present") or []),
        "direct_research_input": str(direct_ier_path) if direct_ier_path else None,
        "prior_research_input": str(prior_ier_path) if prior_ier_path else None,
        "structural_mutation_allowed": False,
    })

    _v("CH3_CH12_RUNTIME","RUNNING","Executing mandatory CH3–CH12 full-stack adjudication runtime")
    # Build the exact immutable core invocation once. V4.17 consumes this same
    # result; it must not rediscover SDE or invoke V4.14 a second time.
    runtime_core_inputs = {
        "exchange":exchange, "symbol":symbol, "output_dir":str(output_dir), "frames":frames, "manifest":manifest,
        "structural_state":structural, "sde_evidence":structural_discovery,
        "ch2_artifact_directory": structural_discovery.get("ch2_artifact_directory"),
        "ch2_build_receipt_sha256": structural_discovery.get("ch2_receipt_sha256"),
        "sector_intelligence_input":sector_intel, "financials":financials, "research_facts":research,
        "sector":sector, "auto_context":not args.no_context_autofetch, "context_cache_root":str(DEFAULT_CONTEXT_CACHE),
    }
    if structural_discovery.get("status") == "PASS":
        if range_ohlc_context.get("status") != "PASS" or not isinstance(range_ohlc_context.get("binding"), Mapping):
            raise RuntimeError("CH2_NATIVE_SDE_DISCOVERY_WITHOUT_VERIFIED_RAW_OHLC_RANGE_CHANNEL")
        runtime_core_inputs["range_ohlc_frames"] = range_ohlc_context["frames"]
        runtime_core_inputs["range_ohlc_binding"] = range_ohlc_context["binding"]
        runtime_core_inputs["range_ohlc_verification"] = range_ohlc_context["verification"]
    fullstack = runtime.fullstack_run(**runtime_core_inputs)
    _v("CH3_CH12_RUNTIME","PASS","V4.14 core runtime returned; result retained for V4.17 reuse")
    _v("V4.17_POST_BOOK","RUNNING","Executing read-only V4.17 post-book audit against precomputed V4.14 result")
    if not structural:
        # In no-provider safe-blocked mode, the guarded runtime has no canonical
        # structure to promote. Avoid invoking downstream structural finalization;
        # preserve fail-closed semantics while still recording the guarded state.
        v417_audit = {
            "status": "BLOCKED_NO_CANONICAL_STRUCTURE",
            "engine_version": "4.17-M3-SDE-DNA-GOSPEL-GUARDED",
            "release_sha256": V417_RELEASE_SHA256,
            "sde_runtime_sha256": SDE_RUNTIME_SHA256,
            "sde_contract": SDE_CONTRACT,
            "structural_mutation_allowed": False,
            "finalization_status": "BLOCKED",
            "promotion_policy": "DISCOVERY_ONLY; DOWNSTREAM CH3-CH12 → SCG → MQG",
        }
        _v("V4.17_POST_BOOK","BLOCKED", "No canonical structural provider; downstream promotion remains fail-closed")
    else:
        prior_ier_payload = _load_json(prior_ier_path) if prior_ier_path else None
        if isinstance(prior_ier_payload, Mapping) and prior_ier_payload.get("schema") == "NEOWAVE_IER_CANONICAL_RESEARCH_INPUT" and isinstance(prior_ier_payload.get("institutional_research"), Mapping):
            prior_inner = deepcopy(dict(prior_ier_payload.get("institutional_research") or {}))
            for key in ("research_manifest", "sources", "claims", "peers", "scenarios", "forecast", "valuation_methods", "data_cutoff"):
                if key in prior_ier_payload and key not in prior_inner:
                    prior_inner[key] = deepcopy(prior_ier_payload[key])
            prior_ier_payload = prior_inner
        v417_audit = _run_v417_current_neowave(
            exchange, symbol, structural, frames, output_dir, manifest,
            institutional_research=ier_payload,
            prior_institutional_research=prior_ier_payload,
            runtime_core_inputs=runtime_core_inputs,
            precomputed_core_result=fullstack,
            sde_discovery=structural_discovery,
        )
    _v("V4.17_POST_BOOK",v417_audit.get("status","RECORDED"),str(v417_audit.get("finalization_status") or v417_audit.get("status") or "completed") + f"; core_reused={bool(v417_audit.get('core_runtime_reused'))}")
    v417_audit["chart_evidence"] = {"status": chart_manifest.get("status"), "count": len(chart_manifest.get("charts") or []), "manifest": str(output_dir / "CHART_EVIDENCE_MANIFEST.json")}
    # Persist only a bounded provenance projection. The full controller result can
    # contain large runtime/research structures that must never become a single ZIP
    # member larger than the FULLSTACK import ceiling.
    v417_audit_persisted = _persistable_v417_audit(v417_audit)
    _atomic_json(output_dir / "CURRENT_NEO_WAVE_EXTENSIONS_AUDIT.json", v417_audit_persisted)

    _v("FULLSTACK_PROJECTION", "RUNNING", "Projecting the already-computed V4.14 artifact for bounded transport")
    runtime_transport = _project_legacy_fullstack_runtime(output_dir)
    _v("FULLSTACK_PROJECTION", "PASS", f"projected={bool(runtime_transport and runtime_transport.get('projected'))}; bytes={runtime_transport.get('runtime_artifact_bytes') if runtime_transport else 0}")
    _v("LOCK_ASSEMBLY", "RUNNING", "Assembling read-only provisional structural lock from V4.14 result")
    company = args.company or str((manifest.get("instrument") or {}).get("company") or (manifest.get("instrument") or {}).get("name") or symbol)
    lock = _build_lock(exchange=exchange, symbol=symbol, company=company, sector=sector or "UNCLASSIFIED", frames=frames,
                       manifest=manifest, structural=structural, fullstack=fullstack, canonical_files=canonical_files,
                       output_dir=output_dir, provider_meta=provider_meta, analysis_cutoff=analysis_cutoff,
                       temporal_integrity=manifest.get("temporal_integrity"))
    _v("LOCK_ASSEMBLY", "PASS", f"final_lock_permitted={bool((lock.get('validation') or {}).get('final_structural_lock_permitted'))}")
    # Keep the full candidate result in CH7_CONCLUSIONS.json; attach only the
    # read-only, status-preserving Chapter 7 projection to the report lock.
    _attach_chapter7_report_evidence(lock, fullstack, output_dir)
    _forecast_first_families=(fullstack.get("families") or {}) if isinstance(fullstack, Mapping) else {}
    _forecast_first_plane=_forecast_first_families.get("forecast_first") if isinstance(_forecast_first_families, Mapping) else None
    if isinstance(_forecast_first_plane, Mapping):
        # Reuse the exact pre-certification forecast plane generated by V4.14.
        # No second SDE/forecast run and no certification-dependent rewrite.
        lock["forecast_first_plane"] = deepcopy(dict(_forecast_first_plane))
        _atomic_json(output_dir / "FORECAST_FIRST_PLANE_LOCK_PROJECTION.json", lock["forecast_first_plane"])
    # LOCKED_ANALYSIS carries the same bounded projection; it is the auditable
    # structural summary, not a dump of the complete in-memory controller result.
    lock["v4_17_current_neowave_post_book"] = v417_audit_persisted
    # Read-only candidate subdivision layer. It must run before presentation so
    # the Markdown report and Pine renderer consume the exact same payload.
    # Its output is deliberately separate from canonical current_wave/GSI targets.
    _v("SUBWAVE_ANALYSIS", "RUNNING", "Generating non-certifying subwave candidate projection; existing SDE ledgers will be reused only on exact source-frame hash match")
    def _subwave_progress(event: Mapping[str, Any]) -> None:
        phase = str(event.get("phase") or "SUBWAVE")
        status = str(event.get("status") or "RUNNING")
        details = {k: v for k, v in event.items() if k not in {"phase", "status"}}
        _v("SUBWAVE_ANALYSIS_PROGRESS", status, f"phase={phase}; detail={json.dumps(details, ensure_ascii=False, sort_keys=True, default=str)[:1200]}")
    try:
        _subwave_mod = _load_module(
            "neowave_subwave_forecast",
            M3_LAYER_DIR / "neowave_subwave_forecast.py",
        )
        _subwave_payload = _subwave_mod.build_subwave_analysis(
            structural=structural,
            sde=structural_discovery,
            mfe_mtf=lock.get("mfe_mtf") if isinstance(lock.get("mfe_mtf"), Mapping) else {},
            analysis_cutoff=lock.get("analysis_cutoff"),
            exchange=exchange,
            frames=frames,
            progress_callback=_subwave_progress,
        )
        lock["subwave_analysis"] = _subwave_payload
    except Exception as exc:
        # Preserve the runtime, record the failed optional candidate layer, and
        # never synthesize a subwave or allow this layer to affect certification.
        lock["subwave_analysis"] = {
            "engine": "SDE-SUBWAVE-FORECAST-1.0",
            "status": "FAILED_VALIDATION",
            "authority": "CANDIDATE_EVIDENCE_ONLY",
            "candidates": [],
            "error": f"{type(exc).__name__}: {exc}",
            "structural_mutation_allowed": False,
            "certification_effect": "NONE",
            "level_lock_effect": "NONE",
        }
        _v("SUBWAVE_ANALYSIS", "FAILED_VALIDATION", f"{type(exc).__name__}: {exc}")
    _atomic_json(output_dir / "SUBWAVE_ANALYSIS.json", lock["subwave_analysis"])
    if lock["subwave_analysis"].get("status") == "FAILED_VALIDATION":
        _v("SUBWAVE_ANALYSIS", "FAILED_VALIDATION", f"execution=FAILED; error={lock['subwave_analysis'].get('error')}; certification_effect=NONE")
    else:
        _sw_exec = lock["subwave_analysis"].get("execution_audit") if isinstance(lock["subwave_analysis"].get("execution_audit"), Mapping) else {}
        _sw_reuse = _sw_exec.get("sde_ledger_reuse_audit") if isinstance(_sw_exec.get("sde_ledger_reuse_audit"), Mapping) else {}
        _v("SUBWAVE_ANALYSIS", "PASS", f"execution=COMPLETE; result_status={lock['subwave_analysis'].get('status')}; candidates={len(lock['subwave_analysis'].get('candidates') or [])}; reused_sde_timeframes={','.join(_sw_reuse.get('reused_timeframes') or [])}; rediscovered_sde_timeframes={','.join(_sw_reuse.get('rediscovered_timeframes') or [])}; elapsed_seconds={_sw_exec.get('elapsed_seconds')}; certification_effect=NONE")
    # Read-only local presentation/export layer. It never mutates canonical structural fields.
    from runtime_output_layer import emit_runtime_outputs
    _v("REPORT_RENDER", "RUNNING", "Rendering the detailed report and presentation projections")
    runtime_outputs = emit_runtime_outputs(lock, output_dir)
    lock["runtime_outputs"] = runtime_outputs
    _v("REPORT_RENDER", "PASS", f"outputs={len(runtime_outputs) if isinstance(runtime_outputs, Mapping) else 0}")
    if runtime_transport:
        lock.setdefault("fullstack_runtime", {}).update({
            "transport_projection": bool(runtime_transport.get("projected")),
            "source_full_runtime_sha256": runtime_transport.get("source_full_runtime_sha256"),
            "source_full_runtime_bytes": runtime_transport.get("source_full_runtime_bytes"),
            "projection_schema": runtime_transport.get("projection_schema"),
        })
    lock["intelligence_connectors"] = connector_runtime
    lock["structural_discovery"] = structural_discovery
    lock["research_discovery"] = research_discovery
    lock["versioning"]["change_log"].append("V4.17 Current-NeoWave/Post-Book repaired source layer applied after the V4.14 Master-Bible core; structural mutation remains prohibited.")
    # Recompute the canonical payload hash after adding V4.17 audit metadata.
    lock["lock"]["payload_hash"] = _sha256_obj({**lock, "lock": {**lock["lock"], "payload_hash": ""}})
    _v("FINALIZATION","RUNNING","Writing immutable locked-analysis record")
    _atomic_json(output_dir / "LOCKED_ANALYSIS.json", lock)
    _v("FINALIZATION","PASS","Locked-analysis record written")
    bundle = _bundle(output_dir)
    summary = {
        "bridge_version": BRIDGE_VERSION, "status": "COMPLETE_BLOCKED_NO_CANONICAL_STRUCTURE" if not structural else "COMPLETE",
        "exchange": exchange, "symbol": symbol, "structural_provider": provider_meta,
        "locked_analysis": str(output_dir / "LOCKED_ANALYSIS.json"), "fullstack_bundle": str(bundle),
        "infographic": (fullstack.get("infographic_artifacts") or {}).get("primary_artifact"),
        "final_structural_lock_permitted": bool((lock.get("validation") or {}).get("final_structural_lock_permitted")),
        "engine_release": "NEOWAVE V4.17 M3 CH3-CH12 + SDE DNA/GOSPEL GUARDED RUNTIME",
        "sde_contract": SDE_CONTRACT,
        "sde_runtime_sha256": SDE_RUNTIME_SHA256,
        "sde_candidate_count": int(structural_discovery.get("candidate_count") or 0),
        "release_sha256": V417_RELEASE_SHA256,
        "v4_17_controller": str(V417_CONTROLLER_PATH),
        "v4_17_extension_status": v417_audit.get("finalization_status") or v417_audit.get("status"),
        "ier_live_input": {
            "status": "READY" if ier_payload else "DEPENDENCY_MISSING",
            "module_count": int((ier_payload.get("connector_dataset_status") or {}).get("module_count") or 0),
            "modules": list((ier_payload.get("connector_dataset_status") or {}).get("modules_present") or []),
            "source": "WEBSITE_M3_INTELLIGENCE_BUNDLE",
        },
        "release_certification_file": str(RELEASE_CERT_PATH),
    }
    _atomic_json(output_dir / "LOCAL_BRIDGE_STATUS.json", summary)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
