#!/usr/bin/env python3
"""CH2 raw-OHLC preservation channel for range-dependent consumers.

The native CH2 analytical one-price series is the primary SDE discovery input.
This module preserves the original source OHLC rows as a separate, immutable,
content-bound channel and creates a cutoff-admitted OHLC view for engines that
need candle ranges (CSEA/CH3/CH5/CH6/forecast/technical diagnostics).

It does not synthesize OHLC from analytical points and does not grant provider,
canonical-selection, certification, final-lock or structural-mutation authority.
"""
from __future__ import annotations

from datetime import date, datetime
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping
import hashlib
import json
import math
import os
import importlib.util
import sys

import pandas as pd

SCHEMA = "CH2_RAW_OHLC_RANGE_CHANNEL_1_0"
ENGINE_VERSION = "CH2-RAW-OHLC-RANGE-CHANNEL-1.0"
REQUIRED_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")
AUTHORITY = "CONTENT_BOUND_ONLY_NOT_PROVIDER_AUTHENTICATED"


def _safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if hasattr(value, "item"):
        try:
            return _safe(value.item())
        except Exception:
            pass
    return str(value)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      default=str, allow_nan=False).encode("utf-8")


def sha256_obj(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()



def _provenance_module():
    path = Path(__file__).resolve().with_name("neowave_instrument_provenance.py")
    spec = importlib.util.spec_from_file_location("neowave_instrument_provenance", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("INSTRUMENT_PROVENANCE_MODULE_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _validate_provenance(provenance: Any, source_manifest: Mapping[str, Any]):
    if not isinstance(provenance, Mapping):
        raise ValueError("INSTRUMENT_PROVENANCE_REQUIRED_FOR_RANGE_CHANNEL")
    module = _provenance_module()
    record = module.validate_instrument_provenance(provenance)
    module.validate_provenance_matches_source_manifest(record, source_manifest)
    if record.get("source", {}).get("source_artifact_sha256") != source_manifest.get("source_artifact_sha256"):
        raise ValueError("RANGE_CHANNEL_PROVENANCE_SOURCE_ARTIFACT_MISMATCH")
    return record, module.instrument_provenance_sha256(record), module

def _pick(columns: list[Any], aliases: tuple[str, ...], field: str) -> Any:
    by_key: dict[str, list[Any]] = {}
    for col in columns:
        key = str(col).strip().lower().replace("_", "").replace(" ", "")
        by_key.setdefault(key, []).append(col)
    for alias in aliases:
        matches = by_key.get(alias, [])
        if matches:
            if len(matches) > 1:
                raise ValueError(f"RANGE_OHLC_AMBIGUOUS_COLUMN:{field}:{alias}")
            return matches[0]
    raise ValueError(f"RANGE_OHLC_REQUIRED_COLUMN_MISSING:{field}")


def _columns(frame: pd.DataFrame) -> dict[str, Any]:
    cols = list(frame.columns)
    # Prefer the semantic completed-bar endpoint over a secondary vendor timestamp.
    timestamp = _pick(cols, ("candleend", "timestamp", "datetime", "date", "tradedate", "time"), "TIMESTAMP")
    return {
        "timestamp": timestamp,
        "open": _pick(cols, ("open", "o"), "OPEN"),
        "high": _pick(cols, ("high", "h"), "HIGH"),
        "low": _pick(cols, ("low", "l"), "LOW"),
        "close": _pick(cols, ("close", "c"), "CLOSE"),
        "volume": _pick(cols, ("volume", "vol", "v"), "VOLUME") if any(
            str(c).strip().lower().replace("_", "").replace(" ", "") in {"volume", "vol", "v"} for c in cols) else None,
    }


def _stamp(value: Any, timezone: str, naive_timestamp_policy: str) -> pd.Timestamp | None:
    """Parse a source stamp under the exact CH2 source-manifest timezone policy."""
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            return None
        if stamp.tzinfo is None:
            if str(naive_timestamp_policy).upper() != "LOCALIZE_SOURCE_TIMEZONE":
                return None
            stamp = stamp.tz_localize(timezone, ambiguous="raise", nonexistent="raise")
        return stamp.tz_convert("UTC")
    except Exception:
        return None


def _partial_flag(row: pd.Series) -> tuple[str | None, bool | None]:
    """Return a declared source partial flag; malformed flags remain UNKNOWN."""
    aliases = {
        "ispartialbar": ("PARTIAL", False), "partialbar": ("PARTIAL", False),
        "ispartial": ("PARTIAL", False), "partial": ("PARTIAL", False),
        "isincomplete": ("PARTIAL", False), "incomplete": ("PARTIAL", False),
        "iscomplete": ("COMPLETE", True), "complete": ("COMPLETE", True),
    }
    matches: list[tuple[Any, str, bool]] = []
    for col in row.index:
        key = str(col).strip().lower().replace("_", "").replace(" ", "")
        if key in aliases:
            kind, invert = aliases[key]
            matches.append((col, kind, invert))
    if not matches:
        return None, False
    if len(matches) > 1:
        # Multiple independent completion flags are ambiguous even if values agree.
        return "|".join(str(x[0]) for x in matches), None
    col, _kind, invert = matches[0]
    value = row[col]
    try:
        if pd.isna(value):
            return str(col), None
    except Exception:
        pass
    if isinstance(value, bool):
        parsed: bool | None = value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        parsed = True if value == 1 else False if value == 0 else None
    else:
        token = str(value).strip().lower()
        if invert:
            # The column says COMPLETENESS; translate to the channel's partial bit.
            if token in {"true", "1", "yes", "complete", "completed", "final"}:
                parsed = False
            elif token in {"false", "0", "no", "partial", "incomplete", "developing"}:
                parsed = True
            else:
                parsed = None
        else:
            if token in {"true", "1", "yes", "partial", "incomplete", "developing"}:
                parsed = True
            elif token in {"false", "0", "no", "complete", "completed", "final"}:
                parsed = False
            else:
                parsed = None
    if parsed is not None and invert and isinstance(value, (bool, int, float)):
        parsed = not parsed
    return str(col), parsed


def _number(value: Any) -> float | None:
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except Exception:
        return None


def dataframe_sha256(frame: pd.DataFrame) -> str:
    """Hash every column and row in the order delivered to a range engine."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("RANGE_OHLC_FRAME_NOT_DATAFRAME")
    payload = {
        "columns": [str(c) for c in frame.columns],
        "index": [_safe(v) for v in frame.index.tolist()],
        "rows": [[_safe(v) for v in row] for row in frame.itertuples(index=False, name=None)],
    }
    return sha256_obj(payload)


def _source_frame_snapshot(tf: str, frame: pd.DataFrame, timezone: str, naive_timestamp_policy: str, source_id: str,
                           cutoff: pd.Timestamp) -> tuple[dict[str, Any], dict[str, list[int]], dict[str, list[int]]]:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError(f"{tf}:RANGE_OHLC_SOURCE_FRAME_EMPTY")
    cols = _columns(frame)
    rows: list[dict[str, Any]] = []
    lookup: dict[str, list[int]] = {}
    timestamps_seen: dict[str, list[int]] = {}
    for pos, (original_index, series) in enumerate(frame.iterrows()):
        original = {str(k): _safe(v) for k, v in series.to_dict().items()}
        ts = _stamp(series[cols["timestamp"]], timezone, naive_timestamp_policy)
        op = _number(series[cols["open"]]); hi = _number(series[cols["high"]])
        lo = _number(series[cols["low"]]); cl = _number(series[cols["close"]])
        volume = _safe(series[cols["volume"]]) if cols["volume"] is not None else None
        partial_column, partial_value = _partial_flag(series)
        def _find_original(names: tuple[str, ...]):
            matches = [k for k in original if str(k).strip().lower().replace("_", "").replace(" ", "") in names]
            if len(matches) > 1:
                raise ValueError(f"{tf}:RANGE_OHLC_AMBIGUOUS_INSTRUMENT_PROVENANCE_COLUMN:{names}")
            return original[matches[0]] if matches else None
        contract_id = _find_original(("contractid", "contract", "instrumentid"))
        contract_expiry = _find_original(("contractexpiry", "expiry", "expirydate", "lasttradedate"))
        row_body = {
            "source_timeframe": tf,
            "source_index": pos,
            "original_index": _safe(original_index),
            "original_row": original,
            "timestamp_utc": ts.isoformat() if ts is not None else None,
            "open": op, "high": hi, "low": lo, "close": cl, "volume": volume,
            "contract_id": contract_id, "contract_expiry": contract_expiry,
            "partial_flag_column": partial_column, "partial_flag_value": partial_value,
        }
        row_id = f"{source_id}:{tf}:{pos}"
        row_body["source_row_id"] = row_id
        row_body["row_sha256"] = sha256_obj(row_body)
        disposition = "PRESERVED_RAW_SOURCE_NOT_ADMITTED"
        if ts is None:
            disposition = "EXCLUDED_INVALID_OR_REJECTED_TIMESTAMP"
        elif ts > cutoff:
            disposition = "EXCLUDED_AFTER_IMMUTABLE_CUTOFF"
        elif partial_value is True:
            disposition = "EXCLUDED_PARTIAL_BAR"
        elif partial_value is None:
            disposition = "EXCLUDED_INVALID_PARTIAL_BAR_FLAG"
        elif (op is None or hi is None or lo is None or cl is None or
              min(op, hi, lo, cl) <= 0 or hi < max(op, cl) or lo > min(op, cl) or hi < lo):
            disposition = "EXCLUDED_INVALID_OR_INCOMPLETE_OHLC"
        row_body["disposition"] = disposition
        rows.append(row_body)
        if disposition == "PRESERVED_RAW_SOURCE_NOT_ADMITTED" and ts is not None and None not in (op, hi, lo, cl):
            key = _match_key(ts, op, hi, lo, cl)
            lookup.setdefault(key, []).append(pos)
            timestamps_seen.setdefault(ts.isoformat(), []).append(pos)
    snapshot = {
        "timeframe": tf,
        "source_columns": [str(c) for c in frame.columns],
        "semantic_columns": {k: str(v) if v is not None else None for k, v in cols.items()},
        "source_row_count": len(rows),
        "source_frame_sha256": sha256_obj({
            "timeframe": tf, "source_columns": [str(c) for c in frame.columns],
            "source_rows": [{k: v for k, v in row.items() if k not in {"disposition"}} for row in rows],
        }),
        "rows": rows,
    }
    return snapshot, lookup, timestamps_seen


def _match_key(ts: pd.Timestamp, op: float, hi: float, lo: float, cl: float) -> str:
    return "|".join((ts.isoformat(), *(format(float(x), ".17g") for x in (op, hi, lo, cl))))


def _frame_row(frame: pd.DataFrame, pos: int, timezone: str, naive_timestamp_policy: str = "REJECT") -> tuple[str, float, float, float, float]:
    cols = _columns(frame)
    row = frame.iloc[pos]
    ts = _stamp(row[cols["timestamp"]], timezone, naive_timestamp_policy)
    values = [_number(row[cols[k]]) for k in ("open", "high", "low", "close")]
    if ts is None or any(v is None for v in values):
        raise ValueError(f"RANGE_OHLC_ADMITTED_FRAME_ROW_INVALID:{pos}")
    op, hi, lo, cl = values
    if min(op, hi, lo, cl) <= 0 or hi < max(op, cl) or lo > min(op, cl) or hi < lo:
        raise ValueError(f"RANGE_OHLC_ADMITTED_FRAME_GEOMETRY_INVALID:{pos}")
    return _match_key(ts, op, hi, lo, cl), op, hi, lo, cl


def build_raw_ohlc_range_channel(
    source_frames: Mapping[str, pd.DataFrame],
    admitted_frames: Mapping[str, pd.DataFrame],
    analysis_cutoff: Any,
    exchange: str,
    symbol: str,
    ch2_receipt_sha256: str,
    source_manifest: Mapping[str, Any] | None = None,
    instrument_provenance: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    """Preserve all source rows and build separate cutoff-admitted OHLC frames.

    ``source_frames`` is the pre-normalization, pre-cutoff view. ``admitted_frames``
    is the completed, cutoff-filtered OHLC frame that the later range engines may
    consume. Every admitted frame row is mapped one-to-one to an original source
    row. Duplicate timestamps discarded by the existing normalizer remain present
    in the source snapshot with an explicit exclusion disposition.
    """
    if not isinstance(source_frames, Mapping) or not isinstance(admitted_frames, Mapping):
        raise ValueError("RANGE_OHLC_SOURCE_AND_ADMITTED_FRAME_MAPS_REQUIRED")
    missing_source = sorted(set(REQUIRED_TIMEFRAMES) - {str(k).upper() for k in source_frames})
    missing_admitted = sorted(set(REQUIRED_TIMEFRAMES) - {str(k).upper() for k in admitted_frames})
    if missing_source or missing_admitted:
        raise ValueError(f"RANGE_OHLC_SIX_TIMEFRAME_SOURCE_AND_ADMITTED_FRAMES_REQUIRED:source={missing_source};admitted={missing_admitted}")
    cutoff = pd.Timestamp(analysis_cutoff)
    if cutoff.tzinfo is None:
        raise ValueError("RANGE_OHLC_CUTOFF_MUST_BE_TIMEZONE_AWARE")
    cutoff = cutoff.tz_convert("UTC")
    timezone = str((source_manifest or {}).get("timezone") or "Asia/Kolkata")
    naive_timestamp_policy = str((source_manifest or {}).get("naive_timestamp_policy") or "REJECT").upper()
    if naive_timestamp_policy not in {"REJECT", "LOCALIZE_SOURCE_TIMEZONE"}:
        raise ValueError("RANGE_OHLC_NAIVE_TIMESTAMP_POLICY_INVALID")
    source_id = str((source_manifest or {}).get("source_id") or f"{exchange}:{symbol}")
    if not isinstance(source_manifest, Mapping):
        raise ValueError("RANGE_CHANNEL_SOURCE_MANIFEST_REQUIRED")
    provenance, provenance_sha256, provenance_mod = _validate_provenance(instrument_provenance, source_manifest)
    source_map = {str(k).upper(): v for k, v in source_frames.items()}
    admitted_map = {str(k).upper(): v for k, v in admitted_frames.items()}

    source_snapshots: dict[str, Any] = {}
    range_frames: dict[str, pd.DataFrame] = {}
    for tf in sorted(set(source_map) | set(admitted_map)):
        raw = source_map.get(tf)
        if raw is None:
            # A timeframe available only after processing cannot be represented as
            # original source evidence. Fail rather than backfill it from a derived frame.
            raise ValueError(f"{tf}:RANGE_OHLC_ORIGINAL_SOURCE_FRAME_MISSING")
        snapshot, lookup, timestamps_seen = _source_frame_snapshot(tf, raw, timezone, naive_timestamp_policy, source_id, cutoff)
        if provenance["instrument"]["cash_futures_status"] == "FUTURES":
            observations = [{"timestamp": row.get("timestamp_utc"), "contract_id": row.get("contract_id")}
                            for row in snapshot["rows"] if row.get("timestamp_utc") is not None]
            provenance_mod.validate_observed_contract_sequence(provenance, observations)
            declared = {c["contract_id"]: c for c in provenance["futures"]["contracts"]}
            for row in snapshot["rows"]:
                if row.get("timestamp_utc") is None:
                    continue
                contract = declared.get(row.get("contract_id"))
                if contract is None or str(contract["expiry_date"]) != str(row.get("contract_expiry")):
                    raise ValueError(f"{tf}:RANGE_CHANNEL_FUTURES_CONTRACT_EXPIRY_NOT_DECLARED:{row.get('source_row_id')}")
        elif any(row.get("contract_id") not in (None, "") or row.get("contract_expiry") not in (None, "") for row in snapshot["rows"]):
            raise ValueError(f"{tf}:CASH_RANGE_CHANNEL_MUST_NOT_CONTAIN_FUTURES_CONTRACT_IDS")
        admitted = admitted_map.get(tf)
        if admitted is None:
            # Preserve raw-only source timeframes (e.g. a 5M source used to derive a
            # daily analytical point) without pretending they are a native target bar.
            snapshot["range_engine_admitted_row_count"] = 0
            snapshot["range_engine_frame_sha256"] = None
            snapshot["range_engine_row_bindings"] = []
            source_snapshots[tf] = snapshot
            continue
        if not isinstance(admitted, pd.DataFrame) or admitted.empty:
            raise ValueError(f"{tf}:RANGE_OHLC_ADMITTED_FRAME_EMPTY")
        bindings = []
        used: set[int] = set()
        for frame_pos in range(len(admitted)):
            key, op, hi, lo, cl = _frame_row(admitted, frame_pos, timezone, naive_timestamp_policy)
            candidates = lookup.get(key, [])
            available = [idx for idx in candidates if idx not in used]
            if not available:
                raise ValueError(f"{tf}:RANGE_OHLC_ADMITTED_ROW_HAS_NO_EXACT_SOURCE_MATCH:{frame_pos}")
            # The legacy normalizer's duplicate policy is last-source-row-wins.
            # Record this exact choice; never silently fabricate an index.
            source_pos = max(available)
            used.add(source_pos)
            source_row = snapshot["rows"][source_pos]
            if source_row.get("timestamp_utc") is None or pd.Timestamp(source_row["timestamp_utc"]) > cutoff:
                raise ValueError(f"{tf}:RANGE_OHLC_FUTURE_OR_INVALID_ROW_ADMITTED:{frame_pos}")
            source_row["disposition"] = "ADMITTED_TO_RANGE_DEPENDENT_ENGINES"
            bindings.append({
                "frame_index": frame_pos,
                "source_index": source_pos,
                "source_row_id": source_row["source_row_id"],
                "source_row_sha256": source_row["row_sha256"],
                "timestamp_utc": source_row["timestamp_utc"],
                "open": op, "high": hi, "low": lo, "close": cl,
            })
        # Any same-timestamp rows that were not selected remain preserved but are
        # explicitly identified as discarded by the legacy timestamp dedup stage.
        admitted_ids = {x["source_index"] for x in bindings}
        for source_row in snapshot["rows"]:
            if source_row["source_index"] in admitted_ids:
                continue
            if source_row["disposition"] == "PRESERVED_RAW_SOURCE_NOT_ADMITTED":
                duplicate_positions = timestamps_seen.get(str(source_row.get("timestamp_utc")), [])
                if duplicate_positions and any(idx in admitted_ids for idx in duplicate_positions):
                    source_row["disposition"] = "EXCLUDED_BY_LAST_TIMESTAMP_ROW_NORMALIZATION"
                elif source_row["timestamp_utc"] and pd.Timestamp(source_row["timestamp_utc"]) <= cutoff:
                    source_row["disposition"] = "EXCLUDED_BY_COMPLETED_BAR_ADMISSION_FILTER"
        snapshot["range_engine_admitted_row_count"] = len(bindings)
        snapshot["range_engine_frame_sha256"] = dataframe_sha256(admitted.reset_index(drop=True))
        snapshot["range_engine_row_bindings"] = bindings
        snapshot["range_engine_frame_columns"] = [str(c) for c in admitted.columns]
        source_snapshots[tf] = snapshot
        range_frames[tf] = admitted.copy(deep=True).reset_index(drop=True)

    if not set(REQUIRED_TIMEFRAMES).issubset(range_frames):
        raise ValueError("RANGE_OHLC_REQUIRED_RANGE_ENGINE_TIMEFRAMES_MISSING")

    channel: dict[str, Any] = {
        "schema": SCHEMA,
        "engine": ENGINE_VERSION,
        "exchange": str(exchange).upper(), "symbol": str(symbol).upper(),
        "analysis_cutoff_utc": cutoff.isoformat(),
        "ch2_receipt_sha256": str(ch2_receipt_sha256),
        "instrument_provenance": deepcopy(provenance),
        "instrument_provenance_sha256": provenance_sha256,
        "source_artifact_sha256": provenance["source"]["source_artifact_sha256"],
        "source_manifest_sha256": sha256_obj(dict(source_manifest or {})),
        "timezone": timezone,
        "naive_timestamp_policy": naive_timestamp_policy,
        "source_frame_count": len(source_snapshots),
        "range_engine_timeframes": list(REQUIRED_TIMEFRAMES),
        "source_frames": source_snapshots,
        "provider_authenticated": False,
        "authority": AUTHORITY,
        "canonical_selection": None,
        "certification_authority": "NONE",
        "final_lock_permitted": False,
        "structural_mutation_allowed": False,
    }
    channel["channel_sha256"] = sha256_obj(channel)
    verification = verify_raw_ohlc_range_channel(
        range_frames, channel, exchange=exchange, symbol=symbol,
        analysis_cutoff=cutoff, ch2_receipt_sha256=ch2_receipt_sha256,
    )
    if verification["status"] != "PASS":
        raise ValueError("RANGE_OHLC_CHANNEL_POST_BUILD_VERIFICATION_FAILED:" + ";".join(verification["errors"]))
    channel["verification"] = verification
    return channel, range_frames


def verify_raw_ohlc_range_channel(
    range_frames: Mapping[str, pd.DataFrame],
    channel: Mapping[str, Any],
    *, exchange: str | None = None,
    symbol: str | None = None,
    analysis_cutoff: Any | None = None,
    ch2_receipt_sha256: str | None = None,
    legacy_frames: Mapping[str, pd.DataFrame] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(channel, Mapping) or channel.get("schema") != SCHEMA:
        return {"status": "FAIL", "errors": ["RANGE_OHLC_CHANNEL_SCHEMA_INVALID"]}
    try:
        provenance_mod = _provenance_module()
        provenance = provenance_mod.validate_instrument_provenance(channel.get("instrument_provenance"))
        provenance_digest = provenance_mod.instrument_provenance_sha256(provenance)
        if channel.get("instrument_provenance_sha256") != provenance_digest:
            errors.append("RANGE_CHANNEL_INSTRUMENT_PROVENANCE_DIGEST_MISMATCH")
        if channel.get("source_artifact_sha256") != provenance["source"]["source_artifact_sha256"]:
            errors.append("RANGE_CHANNEL_SOURCE_ARTIFACT_PROVENANCE_MISMATCH")
        if ch2_receipt_sha256 is not None and not isinstance(ch2_receipt_sha256, str):
            errors.append("RANGE_CHANNEL_CH2_RECEIPT_INVALID")
    except Exception as exc:
        provenance = {}; provenance_digest = None
        errors.append(f"RANGE_CHANNEL_INSTRUMENT_PROVENANCE_INVALID:{type(exc).__name__}:{exc}")
    snap = dict(channel)
    declared = snap.pop("channel_sha256", None)
    snap.pop("verification", None)
    if declared != sha256_obj(snap):
        errors.append("RANGE_OHLC_CHANNEL_HASH_MISMATCH")
    if channel.get("provider_authenticated") is not False or channel.get("authority") != AUTHORITY:
        errors.append("RANGE_OHLC_CHANNEL_AUTHORITY_INVALID")
    if channel.get("canonical_selection") is not None or channel.get("certification_authority") != "NONE" or channel.get("final_lock_permitted") is not False or channel.get("structural_mutation_allowed") is not False:
        errors.append("RANGE_OHLC_CHANNEL_AUTHORITY_BOUNDARY_VIOLATION")
    if exchange and str(channel.get("exchange")).upper() != str(exchange).upper():
        errors.append("RANGE_OHLC_CHANNEL_EXCHANGE_MISMATCH")
    if symbol and str(channel.get("symbol")).upper() != str(symbol).upper():
        errors.append("RANGE_OHLC_CHANNEL_SYMBOL_MISMATCH")
    if ch2_receipt_sha256 and channel.get("ch2_receipt_sha256") != ch2_receipt_sha256:
        errors.append("RANGE_OHLC_CHANNEL_CH2_RECEIPT_MISMATCH")
    try:
        cutoff = pd.Timestamp(analysis_cutoff if analysis_cutoff is not None else channel.get("analysis_cutoff_utc"))
        channel_cutoff = pd.Timestamp(channel.get("analysis_cutoff_utc"))
        if cutoff.tzinfo is None or channel_cutoff.tzinfo is None or cutoff.tz_convert("UTC") != channel_cutoff.tz_convert("UTC"):
            errors.append("RANGE_OHLC_CHANNEL_CUTOFF_MISMATCH")
        cutoff = cutoff.tz_convert("UTC")
    except Exception:
        cutoff = None
        errors.append("RANGE_OHLC_CHANNEL_CUTOFF_INVALID")
    source_maps = channel.get("source_frames")
    if not isinstance(source_maps, Mapping):
        return {"status": "FAIL", "errors": sorted(set(errors + ["RANGE_OHLC_SOURCE_FRAME_MAP_MISSING"]))}
    if not set(REQUIRED_TIMEFRAMES).issubset(source_maps):
        errors.append("RANGE_OHLC_SOURCE_TIMEFRAME_SET_INCOMPLETE")
    if channel.get("source_frame_count") != len(source_maps):
        errors.append("RANGE_OHLC_SOURCE_FRAME_COUNT_MISMATCH")
    if channel.get("range_engine_timeframes") != list(REQUIRED_TIMEFRAMES):
        errors.append("RANGE_OHLC_RANGE_ENGINE_TIMEFRAME_POLICY_MISMATCH")
    if not isinstance(range_frames, Mapping):
        errors.append("RANGE_OHLC_RANGE_FRAME_MAP_MISSING")
        range_frames = {}
    if not set(REQUIRED_TIMEFRAMES).issubset({str(k).upper() for k in range_frames}):
        errors.append("RANGE_OHLC_RANGE_ENGINE_TIMEFRAME_SET_INCOMPLETE")
    checked: dict[str, Any] = {}
    for tf in REQUIRED_TIMEFRAMES:
        source = source_maps.get(tf)
        frame = range_frames.get(tf)
        if not isinstance(source, Mapping) or not isinstance(frame, pd.DataFrame):
            errors.append(f"{tf}:RANGE_OHLC_SOURCE_OR_FRAME_MISSING")
            continue
        rows = source.get("rows")
        bindings = source.get("range_engine_row_bindings")
        if not isinstance(rows, list) or source.get("source_row_count") != len(rows):
            errors.append(f"{tf}:RANGE_OHLC_RAW_SOURCE_ROWS_INVALID")
            continue
        ids: dict[str, Mapping[str, Any]] = {}
        source_indexes: list[int] = []
        for row in rows:
            if not isinstance(row, Mapping):
                errors.append(f"{tf}:RANGE_OHLC_RAW_ROW_NOT_MAPPING")
                continue
            row_snap = dict(row)
            row_hash = row_snap.pop("row_sha256", None)
            row_snap.pop("disposition", None)
            # Disposition is an admission result appended after initial row hash;
            # it is covered by the enclosing immutable channel hash.
            if row_hash != sha256_obj(row_snap):
                errors.append(f"{tf}:RANGE_OHLC_RAW_ROW_HASH_MISMATCH:{row.get('source_index')}")
            try:
                source_indexes.append(int(row.get("source_index")))
            except Exception:
                errors.append(f"{tf}:RANGE_OHLC_SOURCE_INDEX_INVALID")
            row_id = str(row.get("source_row_id") or "")
            if not row_id or row_id in ids:
                errors.append(f"{tf}:RANGE_OHLC_RAW_ROW_ID_INVALID:{row.get('source_index')}")
            else:
                ids[row_id] = row
        if sorted(source_indexes) != list(range(len(rows))):
            errors.append(f"{tf}:RANGE_OHLC_SOURCE_INDEX_COVERAGE_INVALID")
        raw_fingerprint = sha256_obj({
            "timeframe": tf, "source_columns": source.get("source_columns"),
            "source_rows": [{k: v for k, v in row.items() if k not in {"disposition"}} for row in rows],
        })
        if raw_fingerprint != source.get("source_frame_sha256"):
            errors.append(f"{tf}:RANGE_OHLC_SOURCE_FRAME_HASH_MISMATCH")
        if source.get("range_engine_frame_sha256") != dataframe_sha256(frame.reset_index(drop=True)):
            errors.append(f"{tf}:RANGE_OHLC_ENGINE_FRAME_HASH_MISMATCH")
        if not isinstance(bindings, list) or len(bindings) != len(frame):
            errors.append(f"{tf}:RANGE_OHLC_FRAME_ROW_BINDINGS_MISMATCH")
            continue
        used: set[str] = set()
        for pos, binding in enumerate(bindings):
            if not isinstance(binding, Mapping) or binding.get("frame_index") != pos:
                errors.append(f"{tf}:RANGE_OHLC_FRAME_BINDING_INDEX_INVALID:{pos}")
                continue
            row_id = str(binding.get("source_row_id") or "")
            row = ids.get(row_id)
            if not isinstance(row, Mapping) or row_id in used:
                errors.append(f"{tf}:RANGE_OHLC_SOURCE_ROW_BINDING_INVALID:{pos}")
                continue
            used.add(row_id)
            if (binding.get("source_row_sha256") != row.get("row_sha256") or
                    binding.get("source_index") != row.get("source_index") or
                    row.get("disposition") != "ADMITTED_TO_RANGE_DEPENDENT_ENGINES" or
                    row.get("partial_flag_value") is not False):
                errors.append(f"{tf}:RANGE_OHLC_SOURCE_ROW_HASH_OR_DISPOSITION_INVALID:{pos}")
            if cutoff is not None:
                row_ts = pd.Timestamp(row.get("timestamp_utc"))
                if pd.isna(row_ts) or row_ts.tzinfo is None or row_ts.tz_convert("UTC") > cutoff:
                    errors.append(f"{tf}:RANGE_OHLC_FUTURE_OR_NAIVE_ROW:{pos}")
            try:
                frame_key, op, hi, lo, cl = _frame_row(frame, pos, str(channel.get("timezone") or "Asia/Kolkata"), str(channel.get("naive_timestamp_policy") or "REJECT"))
                source_ts = pd.Timestamp(row.get("timestamp_utc"))
                source_key = _match_key(source_ts, float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]))
                if frame_key != source_key:
                    errors.append(f"{tf}:RANGE_OHLC_SOURCE_VALUE_MISMATCH:{pos}")
                if binding.get("timestamp_utc") != row.get("timestamp_utc") or any(
                    float(binding.get(k)) != float(row.get(k)) for k in ("open", "high", "low", "close")
                ):
                    errors.append(f"{tf}:RANGE_OHLC_BINDING_VALUE_MISMATCH:{pos}")
            except Exception:
                errors.append(f"{tf}:RANGE_OHLC_ROW_RECONCILIATION_FAILED:{pos}")
        checked[tf] = {
            "source_row_count": len(rows),
            "range_engine_row_count": len(frame),
            "excluded_source_row_count": len(rows) - len(used),
            "range_engine_row_bindings": len(bindings),
            "raw_source_frame_sha256": source.get("source_frame_sha256"),
            "range_engine_frame_sha256": source.get("range_engine_frame_sha256"),
        }
        if legacy_frames is not None:
            legacy = legacy_frames.get(tf) if isinstance(legacy_frames, Mapping) else None
            if not isinstance(legacy, pd.DataFrame) or dataframe_sha256(legacy.reset_index(drop=True)) != source.get("range_engine_frame_sha256"):
                errors.append(f"{tf}:LEGACY_FRAME_VS_SEPARATE_RANGE_CHANNEL_MISMATCH")
    # Verify optional/source-only timeframes as fully as the six required ones.
    # If an optional timeframe has an admitted range frame it must have exact row
    # bindings; if it is source-only it must explicitly carry zero admitted rows.
    for tf, source in source_maps.items():
        if tf in REQUIRED_TIMEFRAMES:
            continue
        if not isinstance(source, Mapping) or not isinstance(source.get("rows"), list):
            errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_SOURCE_FRAME_INVALID")
            continue
        rows = source.get("rows") or []
        if source.get("source_row_count") != len(rows):
            errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_RAW_ROW_COUNT_INVALID")
        indexes = []
        for row in rows:
            if not isinstance(row, Mapping):
                errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_RAW_ROW_INVALID")
                continue
            row_body = dict(row)
            declared_row_hash = row_body.pop("row_sha256", None)
            row_body.pop("disposition", None)
            if declared_row_hash != sha256_obj(row_body):
                errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_RAW_ROW_HASH_MISMATCH:{row.get('source_index')}")
            try:
                indexes.append(int(row.get("source_index")))
            except Exception:
                errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_SOURCE_INDEX_INVALID")
        if sorted(indexes) != list(range(len(rows))):
            errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_SOURCE_INDEX_COVERAGE_INVALID")
        fingerprint = sha256_obj({
            "timeframe": tf, "source_columns": source.get("source_columns"),
            "source_rows": [{k: v for k, v in row.items() if k not in {"disposition"}} for row in rows],
        })
        if fingerprint != source.get("source_frame_sha256"):
            errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_SOURCE_FRAME_HASH_MISMATCH")
        optional_frame = range_frames.get(tf) if isinstance(range_frames, Mapping) else None
        optional_bindings = source.get("range_engine_row_bindings")
        if isinstance(optional_frame, pd.DataFrame):
            if source.get("range_engine_frame_sha256") != dataframe_sha256(optional_frame.reset_index(drop=True)):
                errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_ENGINE_FRAME_HASH_MISMATCH")
            if not isinstance(optional_bindings, list) or len(optional_bindings) != len(optional_frame):
                errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_BINDINGS_INVALID")
            else:
                by_id = {str(row.get("source_row_id")): row for row in rows if isinstance(row, Mapping)}
                used_optional: set[str] = set()
                for pos, binding in enumerate(optional_bindings):
                    row_id = str(binding.get("source_row_id") or "") if isinstance(binding, Mapping) else ""
                    row = by_id.get(row_id)
                    if not row or row_id in used_optional or row.get("disposition") != "ADMITTED_TO_RANGE_DEPENDENT_ENGINES" or row.get("partial_flag_value") is not False:
                        errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_SOURCE_BINDING_INVALID:{pos}")
                        continue
                    used_optional.add(row_id)
        elif source.get("range_engine_admitted_row_count") != 0 or source.get("range_engine_frame_sha256") is not None or optional_bindings != []:
            errors.append(f"{tf}:RANGE_OHLC_OPTIONAL_SOURCE_ONLY_DISPOSITION_INVALID")
    if set(str(k).upper() for k in range_frames) - set(source_maps):
        errors.append("RANGE_OHLC_FRAME_WITHOUT_ORIGINAL_SOURCE")
    return {"status": "PASS" if not errors and set(checked) == set(REQUIRED_TIMEFRAMES) else "FAIL",
            "errors": sorted(set(errors)), "timeframes": checked,
            "policy": "PRESERVE_ALL_ORIGINAL_OHLC_ROWS; RANGE_ENGINES_RECEIVE_CUTOFF_ADMITTED_RAW_OHLC; NO_ANALYTICAL_POINT_TO_OHLC_SYNTHESIS",
            "authority": {"provider_authenticated": False, "canonical_selection": None,
                          "certification_authority": "NONE", "final_lock_permitted": False,
                          "structural_mutation_allowed": False}}


def persist_raw_ohlc_range_channel(
    channel: Mapping[str, Any], range_frames: Mapping[str, pd.DataFrame], output_dir: str | Path
) -> dict[str, Any]:
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    channel_path = out / "RAW_OHLC_RANGE_CHANNEL.json"
    payload = json.dumps(channel, ensure_ascii=False, sort_keys=True, indent=2, default=str, allow_nan=False) + "\n"
    payload_bytes = payload.encode("utf-8")
    if channel_path.exists() and channel_path.read_bytes() != payload_bytes:
        raise ValueError("RANGE_OHLC_IMMUTABLE_ARTIFACT_COLLISION")
    if not channel_path.exists():
        tmp = channel_path.with_suffix(channel_path.suffix + ".tmp")
        tmp.write_bytes(payload_bytes); os.replace(tmp, channel_path)
    written = [{"path": str(channel_path), "sha256": hashlib.sha256(channel_path.read_bytes()).hexdigest(),
                "size_bytes": channel_path.stat().st_size}]
    frame_dir = out / "RANGE_ENGINE_OHLC"
    frame_dir.mkdir(parents=True, exist_ok=True)
    for tf, frame in sorted(range_frames.items()):
        path = frame_dir / f"RANGE_ENGINE_OHLC_{tf}.csv"
        # This is an explicit admitted OHLC copy; no analytical point is converted to a candle.
        text = frame.to_csv(index=False, lineterminator="\n")
        data = text.encode("utf-8")
        if path.exists() and path.read_bytes() != data:
            raise ValueError(f"RANGE_OHLC_IMMUTABLE_FRAME_COLLISION:{tf}")
        if not path.exists():
            tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_bytes(data); os.replace(tmp, path)
        written.append({"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "size_bytes": path.stat().st_size, "timeframe": tf,
                        "frame_sha256": dataframe_sha256(frame.reset_index(drop=True))})
    return {"status": "PASS", "channel_path": str(channel_path), "channel_sha256": channel.get("channel_sha256"),
            "written_artifacts": written,
            "range_engine_timeframes": list(REQUIRED_TIMEFRAMES),
            "source_frame_count": len(channel.get("source_frames") or {})}
