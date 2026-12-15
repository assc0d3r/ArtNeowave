#!/usr/bin/env python3
"""Chapter 2 governed one-price-per-time-unit analytical price-series contract.

Raw OHLC is retained as a separate, content-addressed input ledger.  Analytical
points are constructed only under an explicit market/source policy and every
point binds to the exact source rows that contributed to it.  This module does
not authenticate a provider, classify a NEoWave structure, certify a market,
or authorize canonical selection or structural mutation.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import time
from pathlib import Path
from typing import Any, Mapping, Sequence
import importlib.util
import hashlib
import json
import math
import re

import pandas as pd

SCHEMA_INPUT = "CH2_ANALYTICAL_PRICE_SERIES_BUILD_INPUT_1_0"
SCHEMA_RAW = "CH2_RAW_OHLC_DATASET_1_0"
SCHEMA_SERIES = "CH2_ANALYTICAL_PRICE_SERIES_1_0"
SCHEMA_RECEIPT = "CH2_PRICE_SERIES_BUILD_RECEIPT_1_0"
SCHEMA_MTF_RECEIPT = "CH2_MULTI_TIMEFRAME_BUILD_RECEIPT_1_0"
ENGINE_VERSION = "CH2-PRICE-SERIES-1.0-GOVERNED-INPUT-CONTRACT"
REQUIRED_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")
METHODS = {
    "UNIT_RANGE_MIDPOINT",
    "TWO_POINT_EQUAL_SUBPERIOD_MEAN",
    "TWO_POINT_OBSERVED_HIGH_LOW",
    "INDEX_OPENING_ADJUSTED_RANGE_MIDPOINT",
    "OBSERVED_PRICE_PER_UNIT",
}
INSTRUMENT_TYPES = {"CASH_EQUITY", "CASH_INDEX", "FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN", "CONTINUOUS_24H_MARKET"}
SESSION_MODELS = {"EXCHANGE_SESSION", "CONTINUOUS_24H_SINGLE_COUNTRY"}
AUTHORITY = "CONTENT_BOUND_ONLY_NOT_PROVIDER_AUTHENTICATED"
SOURCE_MANIFEST_FIELDS = {
    "schema", "source_id", "instrument_symbol", "instrument_type", "exchange", "venue", "country",
    "timezone", "currency", "session_model", "timestamp_encoding", "naive_timestamp_policy",
    "ingestion_mode", "source_reference", "price_basis", "session_calendar_id", "session_calendar_sha256",
    "country_partition_policy_id", "country_partition_policy_sha256", "contract_id", "contract_expiry",
    "cash_availability_check", "continuous_contract", "back_adjusted", "source_artifact_sha256", "venue_mic",
}
POLICY_FIELDS = {
    "time_unit", "source_timeframe", "method", "timestamp_semantics", "timestamp_column",
    "open_column", "high_column", "low_column", "close_column", "volume_column", "partial_bar_column",
    "bar_start_column", "bar_end_column", "unit_id_column", "session_id_column", "country_column",
    "subperiod_index_column", "subperiod_start_column", "subperiod_end_column",
    "sample_cadence_seconds", "unit_duration_seconds", "high_observed_at_column", "low_observed_at_column",
    "observed_price_column", "observed_at_column", "opening_window_minutes", "source_bar_minutes",
    "session_open_local", "session_close_local", "derived_timestamp_policy",
    "contract_id_column", "contract_expiry_column",
}


def _provenance_module():
    path = Path(__file__).resolve().with_name("neowave_instrument_provenance.py")
    spec = importlib.util.spec_from_file_location("neowave_instrument_provenance", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("INSTRUMENT_PROVENANCE_MODULE_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def source_frames_sha256(frames: Mapping[str, pd.DataFrame]) -> str:
    if not isinstance(frames, Mapping) or not frames:
        raise ValueError("CH2_SOURCE_FRAMES_REQUIRED_FOR_PROVENANCE_HASH")
    payload = {}
    normalized = {str(k).upper(): v for k, v in frames.items()}
    for tf in sorted(normalized):
        frame = normalized[tf]
        if not isinstance(frame, pd.DataFrame) or frame.empty:
            raise ValueError(f"CH2_SOURCE_FRAME_INVALID_FOR_PROVENANCE_HASH:{tf}")
        payload[tf] = {
            "columns": [str(c) for c in frame.columns],
            "index": [_safe(x) for x in frame.index.tolist()],
            "rows": [{str(k): _safe(v) for k, v in row.items()} for row in frame.to_dict(orient="records")],
        }
    return sha256_obj(payload)


def _validate_instrument_provenance(provenance: Any, source: Mapping[str, Any]):
    prov = _provenance_module()
    data = prov.validate_instrument_provenance(provenance)
    prov.validate_provenance_matches_source_manifest(data, source)
    instrument = data["instrument"]
    venue = data["venue"]
    session = data["session"]
    adjustment = data["price_adjustment"]
    if data["source"].get("source_id") != source.get("source_id"):
        raise ValueError("PROVENANCE_SOURCE_ID_SOURCE_MANIFEST_MISMATCH")
    if data["source"].get("source_artifact_sha256") != source.get("source_artifact_sha256"):
        raise ValueError("PROVENANCE_SOURCE_ARTIFACT_HASH_SOURCE_MANIFEST_MISMATCH")
    if instrument.get("currency") != source.get("currency"):
        raise ValueError("PROVENANCE_CURRENCY_SOURCE_MANIFEST_MISMATCH")
    if venue.get("venue_name") != source.get("venue") and source.get("venue_name") is not None:
        raise ValueError("PROVENANCE_VENUE_NAME_SOURCE_MANIFEST_MISMATCH")
    if source.get("venue_mic") is not None and venue.get("mic") != source.get("venue_mic"):
        raise ValueError("PROVENANCE_VENUE_MIC_SOURCE_MANIFEST_MISMATCH")
    if session.get("timezone") != source.get("timezone"):
        raise ValueError("PROVENANCE_TIMEZONE_SOURCE_MANIFEST_MISMATCH")
    if source.get("session_calendar_id") is not None and session.get("calendar_id") != source.get("session_calendar_id"):
        raise ValueError("PROVENANCE_SESSION_CALENDAR_SOURCE_MANIFEST_MISMATCH")
    if adjustment.get("basis") != source.get("price_basis"):
        raise ValueError("PROVENANCE_PRICE_BASIS_SOURCE_MANIFEST_MISMATCH")
    status = instrument.get("cash_futures_status")
    futures = data.get("futures") or {}
    expected_type = ("FUTURES_SINGLE_CONTRACT" if futures.get("series_mode") == "SINGLE_CONTRACT" else
                     "FUTURES_CONTINUOUS_CHAIN" if status == "FUTURES" else
                     "CONTINUOUS_24H_MARKET" if source.get("instrument_type") == "CONTINUOUS_24H_MARKET" else
                     "CASH_INDEX" if instrument.get("instrument_kind") == "INDEX" else "CASH_EQUITY")
    if source.get("instrument_type") != expected_type:
        raise ValueError("PROVENANCE_CASH_FUTURES_INSTRUMENT_TYPE_MISMATCH")
    digest = prov.instrument_provenance_sha256(data)
    return data, digest, prov


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str, allow_nan=False)


def sha256_obj(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            return str(value)
        return value
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if hasattr(value, "item"):
        try:
            return _safe(value.item())
        except Exception:
            pass
    return str(value)


def _aware(value: Any, *, timezone: str, naive_policy: str, field: str) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if pd.isna(stamp):
        raise ValueError(f"{field}:INVALID_TIMESTAMP")
    if stamp.tzinfo is None:
        if naive_policy != "LOCALIZE_SOURCE_TIMEZONE":
            raise ValueError(f"{field}:NAIVE_TIMESTAMP_NOT_PERMITTED")
        stamp = stamp.tz_localize(timezone, ambiguous="raise", nonexistent="raise")
    return stamp.tz_convert("UTC")


def _iso(value: pd.Timestamp | Any) -> str:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        raise ValueError("TIMEZONE_OFFSET_REQUIRED")
    return stamp.isoformat()


def _finite(value: Any, field: str) -> float:
    try:
        number = float(value)
    except Exception as exc:
        raise ValueError(f"{field}:NON_NUMERIC") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field}:NONFINITE")
    return number


def _column(df: pd.DataFrame, name: Any, field: str, required: bool = True) -> Any:
    # Omission is optional; an explicitly named but absent source column is a
    # contract violation. Never silently drop a caller-declared provenance field.
    if name is None or str(name).strip() == "":
        if required:
            raise ValueError(f"{field}:COLUMN_NAME_REQUIRED")
        return None
    if name not in df.columns:
        raise ValueError(f"{field}:COLUMN_MISSING:{name}")
    return name


def _strict_bool(value: Any, field: str) -> bool:
    if isinstance(value, bool):
        return value
    token = str(value).strip().lower()
    if token in {"true", "1", "yes", "partial"}:
        return True
    if token in {"false", "0", "no", "complete", "completed", "closed"}:
        return False
    raise ValueError(f"{field}:UNPARSEABLE_BOOLEAN:{value!r}")


def _policy_hash(policy: Mapping[str, Any]) -> str:
    return sha256_obj(dict(policy))


def _validate_source_manifest(source: Any) -> dict[str, Any]:
    if not isinstance(source, Mapping):
        raise ValueError("SOURCE_MANIFEST_REQUIRED")
    unknown = sorted(set(source) - SOURCE_MANIFEST_FIELDS)
    if unknown:
        raise ValueError("SOURCE_MANIFEST_UNKNOWN_FIELDS:" + ",".join(unknown))
    required = (
        "schema", "source_id", "instrument_symbol", "instrument_type", "exchange", "venue", "country",
        "timezone", "currency", "session_model", "timestamp_encoding",
        "naive_timestamp_policy", "ingestion_mode", "source_reference", "price_basis", "source_artifact_sha256",
    )
    missing = [key for key in required if source.get(key) in (None, "")]
    if missing:
        raise ValueError("SOURCE_MANIFEST_FIELDS_MISSING:" + ",".join(missing))
    if source.get("schema") != "CH2_SOURCE_MANIFEST_1_0":
        raise ValueError("SOURCE_MANIFEST_SCHEMA_INVALID")
    normalized = deepcopy(dict(source))
    for field in ("instrument_type", "session_model", "naive_timestamp_policy", "timestamp_encoding", "exchange"):
        normalized[field] = str(normalized[field]).upper()
    if normalized["instrument_type"] not in INSTRUMENT_TYPES:
        raise ValueError("INSTRUMENT_TYPE_UNSUPPORTED")
    normalized["price_basis"] = str(normalized["price_basis"]).upper()
    if normalized["price_basis"] not in {"ADJUSTED", "UNADJUSTED"}:
        raise ValueError("SOURCE_PRICE_BASIS_MUST_BE_ADJUSTED_OR_UNADJUSTED")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(normalized["source_artifact_sha256"])):
        raise ValueError("SOURCE_ARTIFACT_SHA256_INVALID")
    if normalized["session_model"] not in SESSION_MODELS:
        raise ValueError("SESSION_MODEL_UNSUPPORTED")
    if normalized["naive_timestamp_policy"] not in {"REJECT", "LOCALIZE_SOURCE_TIMEZONE"}:
        raise ValueError("NAIVE_TIMESTAMP_POLICY_INVALID")
    if normalized["timestamp_encoding"] not in {"RFC3339_WITH_OFFSET", "SOURCE_LOCAL_WITH_DECLARED_ZONE"}:
        raise ValueError("TIMESTAMP_ENCODING_UNSUPPORTED")
    if normalized["timestamp_encoding"] == "RFC3339_WITH_OFFSET" and normalized["naive_timestamp_policy"] != "REJECT":
        raise ValueError("RFC3339_OFFSET_SOURCE_MUST_REJECT_NAIVE_TIMESTAMPS")
    if normalized["session_model"] == "EXCHANGE_SESSION":
        for field in ("session_calendar_id", "session_calendar_sha256"):
            if not str(normalized.get(field) or "").strip():
                raise ValueError(f"EXCHANGE_SESSION_{field.upper()}_REQUIRED")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", str(normalized["session_calendar_sha256"])):
            raise ValueError("SESSION_CALENDAR_SHA256_INVALID")
    if normalized["session_model"] == "CONTINUOUS_24H_SINGLE_COUNTRY":
        if normalized["instrument_type"] != "CONTINUOUS_24H_MARKET":
            raise ValueError("CONTINUOUS_24H_SESSION_REQUIRES_CONTINUOUS_MARKET_INSTRUMENT")
        for field in ("country_partition_policy_id", "country_partition_policy_sha256"):
            if not str(normalized.get(field) or "").strip():
                raise ValueError(f"CONTINUOUS_24H_{field.upper()}_REQUIRED")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", str(normalized["country_partition_policy_sha256"])):
            raise ValueError("COUNTRY_PARTITION_POLICY_SHA256_INVALID")
    if normalized["instrument_type"] in {"CASH_EQUITY", "CASH_INDEX", "FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN"} and normalized["session_model"] != "EXCHANGE_SESSION":
        raise ValueError("CASH_AND_EXCHANGE_TRADED_FUTURES_REQUIRE_EXCHANGE_SESSION_MODEL")
    if normalized["instrument_type"] == "FUTURES_SINGLE_CONTRACT":
        for field in ("contract_id", "contract_expiry", "cash_availability_check"):
            if normalized.get(field) in (None, ""):
                raise ValueError(f"FUTURES_{field.upper()}_REQUIRED")
        if normalized.get("continuous_contract") is True or normalized.get("back_adjusted") is True:
            raise ValueError("CONTINUOUS_OR_BACK_ADJUSTED_FUTURES_NOT_ADMISSIBLE")
    if normalized["instrument_type"] == "FUTURES_CONTINUOUS_CHAIN":
        if normalized.get("continuous_contract") is not True:
            raise ValueError("CONTINUOUS_FUTURES_CONTINUOUS_CONTRACT_FLAG_REQUIRED")
        if normalized.get("contract_id") or normalized.get("contract_expiry"):
            raise ValueError("CONTINUOUS_FUTURES_MUST_USE_PROVENANCE_CONTRACT_CHAIN_NOT_SINGLE_CONTRACT_FIELDS")
    return normalized


def _validate_policy(tf: str, policy: Any, source: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(policy, Mapping):
        raise ValueError(f"{tf}:TIMEFRAME_POLICY_REQUIRED")
    unknown = sorted(set(policy) - POLICY_FIELDS)
    if unknown:
        raise ValueError(f"{tf}:POLICY_UNKNOWN_FIELDS:" + ",".join(unknown))
    required = {"time_unit", "source_timeframe", "method", "timestamp_semantics", "timestamp_column",
                "open_column", "high_column", "low_column", "close_column"}
    missing = sorted(required - set(policy))
    if missing:
        raise ValueError(f"{tf}:POLICY_FIELDS_MISSING:{','.join(missing)}")
    if str(policy["time_unit"]).upper() != tf:
        raise ValueError(f"{tf}:TIME_UNIT_MUST_MATCH_TIMEFRAME")
    normalized = deepcopy(dict(policy))
    normalized["time_unit"] = str(normalized["time_unit"]).upper()
    normalized["source_timeframe"] = str(normalized["source_timeframe"]).strip().upper()
    normalized["method"] = str(normalized["method"]).upper()
    normalized["timestamp_semantics"] = str(normalized["timestamp_semantics"]).upper()
    policy = normalized
    source_tf = str(policy["source_timeframe"]).strip().upper()
    if not source_tf or len(source_tf) > 24:
        raise ValueError(f"{tf}:SOURCE_TIMEFRAME_UNSUPPORTED:{source_tf}")
    method = str(policy["method"]).upper()
    if method not in METHODS:
        raise ValueError(f"{tf}:METHOD_UNSUPPORTED:{method}")
    semantics = str(policy["timestamp_semantics"]).upper()
    if semantics not in {"BAR_END", "OBSERVATION_TIME"}:
        raise ValueError(f"{tf}:TIMESTAMP_SEMANTICS_UNSUPPORTED")
    kind = str(source["instrument_type"]).upper()
    if method == "INDEX_OPENING_ADJUSTED_RANGE_MIDPOINT" and kind != "CASH_INDEX":
        raise ValueError(f"{tf}:INDEX_OPENING_ADJUSTMENT_CASH_INDEX_ONLY")
    if kind in {"FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN"} and method not in {"UNIT_RANGE_MIDPOINT", "TWO_POINT_EQUAL_SUBPERIOD_MEAN", "TWO_POINT_OBSERVED_HIGH_LOW", "OBSERVED_PRICE_PER_UNIT"}:
        raise ValueError(f"{tf}:METHOD_NOT_VALID_FOR_FUTURES")
    if source_tf != tf and not policy.get("unit_id_column"):
        raise ValueError(f"{tf}:SOURCE_TIMEFRAME_DIFFERS_TARGET_UNIT_ID_COLUMN_REQUIRED")
    if method == "UNIT_RANGE_MIDPOINT":
        if policy.get("derived_timestamp_policy") not in {"UNIT_END", "UNIT_MIDPOINT"}:
            raise ValueError(f"{tf}:DERIVED_TIMESTAMP_POLICY_REQUIRED_FOR_UNIT_METHOD")
    elif method == "TWO_POINT_EQUAL_SUBPERIOD_MEAN":
        if policy.get("derived_timestamp_policy") != "UNIT_MIDPOINT":
            raise ValueError(f"{tf}:TWO_POINT_SUBPERIODS_REQUIRE_MIDPOINT_TIMESTAMPS")
    elif method == "TWO_POINT_OBSERVED_HIGH_LOW":
        if policy.get("derived_timestamp_policy") != "SOURCE_OBSERVED_EXTREME_TIMES":
            raise ValueError(f"{tf}:OBSERVED_HIGH_LOW_REQUIRES_SOURCE_OBSERVATION_TIMESTAMPS")
    elif method == "INDEX_OPENING_ADJUSTED_RANGE_MIDPOINT":
        if policy.get("derived_timestamp_policy") not in {"SESSION_END", "RETAINED_INTERVAL_MIDPOINT"}:
            raise ValueError(f"{tf}:DERIVED_TIMESTAMP_POLICY_REQUIRED_FOR_OPENING_ADJUSTMENT")
    elif method == "OBSERVED_PRICE_PER_UNIT":
        if policy.get("derived_timestamp_policy") not in (None, "SOURCE_OBSERVATION"):
            raise ValueError(f"{tf}:OBSERVED_PRICE_TIMESTAMP_MUST_BE_SOURCE_OBSERVATION")
    if kind in {"FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN"} and (not policy.get("contract_id_column") or not policy.get("contract_expiry_column")):
        raise ValueError(f"{tf}:FUTURES_ROW_LEVEL_CONTRACT_COLUMNS_REQUIRED")
    return deepcopy(dict(policy))


def _normalize_source_rows(
    tf: str,
    frame: pd.DataFrame,
    policy: Mapping[str, Any],
    source: Mapping[str, Any],
    cutoff: pd.Timestamp,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError(f"{tf}:SOURCE_FRAME_EMPTY_OR_INVALID")
    tcol = _column(frame, policy["timestamp_column"], f"{tf}:TIMESTAMP")
    ocol = _column(frame, policy["open_column"], f"{tf}:OPEN")
    hcol = _column(frame, policy["high_column"], f"{tf}:HIGH")
    lcol = _column(frame, policy["low_column"], f"{tf}:LOW")
    ccol = _column(frame, policy["close_column"], f"{tf}:CLOSE")
    vcol = _column(frame, policy.get("volume_column"), f"{tf}:VOLUME", required=False)
    partial_col = _column(frame, policy.get("partial_bar_column"), f"{tf}:PARTIAL_BAR", required=False)
    start_col = _column(frame, policy.get("bar_start_column"), f"{tf}:BAR_START", required=False)
    end_col = _column(frame, policy.get("bar_end_column"), f"{tf}:BAR_END", required=False)
    unit_col = _column(frame, policy.get("unit_id_column"), f"{tf}:UNIT_ID", required=False)
    session_col = _column(frame, policy.get("session_id_column"), f"{tf}:SESSION_ID", required=False)
    country_col = _column(frame, policy.get("country_column"), f"{tf}:COUNTRY", required=False)
    subperiod_col = _column(frame, policy.get("subperiod_index_column"), f"{tf}:SUBPERIOD_INDEX", required=False)
    substart_col = _column(frame, policy.get("subperiod_start_column"), f"{tf}:SUBPERIOD_START", required=False)
    subend_col = _column(frame, policy.get("subperiod_end_column"), f"{tf}:SUBPERIOD_END", required=False)
    high_at_col = _column(frame, policy.get("high_observed_at_column"), f"{tf}:HIGH_OBSERVED_AT", required=False)
    low_at_col = _column(frame, policy.get("low_observed_at_column"), f"{tf}:LOW_OBSERVED_AT", required=False)
    observed_price_col = _column(frame, policy.get("observed_price_column"), f"{tf}:OBSERVED_PRICE", required=False)
    observed_at_col = _column(frame, policy.get("observed_at_column"), f"{tf}:OBSERVED_AT", required=False)
    contract_id_col = _column(frame, policy.get("contract_id_column"), f"{tf}:CONTRACT_ID", required=source["instrument_type"] in {"FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN"})
    contract_expiry_col = _column(frame, policy.get("contract_expiry_column"), f"{tf}:CONTRACT_EXPIRY", required=source["instrument_type"] in {"FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN"})
    tz = str(source["timezone"])
    naive_policy = str(source["naive_timestamp_policy"]).upper()
    out: list[dict[str, Any]] = []
    prior_ts: pd.Timestamp | None = None
    seen_ts: set[int] = set()
    for pos, (_, raw) in enumerate(frame.iterrows()):
        timestamp = _aware(raw[tcol], timezone=tz, naive_policy=naive_policy, field=f"{tf}:timestamp[{pos}]")
        if prior_ts is not None and timestamp <= prior_ts:
            if timestamp == prior_ts:
                raise ValueError(f"{tf}:DUPLICATE_SOURCE_TIMESTAMP_NO_DEDUPLICATION:{pos}")
            raise ValueError(f"{tf}:SOURCE_CHRONOLOGY_NOT_STRICTLY_INCREASING_NO_SORT:{pos}")
        prior_ts = timestamp
        if timestamp.value in seen_ts:
            raise ValueError(f"{tf}:DUPLICATE_SOURCE_TIMESTAMP_NO_DEDUPLICATION:{pos}")
        seen_ts.add(timestamp.value)
        op = _finite(raw[ocol], f"{tf}:open[{pos}]")
        hi = _finite(raw[hcol], f"{tf}:high[{pos}]")
        lo = _finite(raw[lcol], f"{tf}:low[{pos}]")
        cl = _finite(raw[ccol], f"{tf}:close[{pos}]")
        if min(op, hi, lo, cl) <= 0:
            raise ValueError(f"{tf}:NONPOSITIVE_OHLC:{pos}")
        if hi < max(op, cl) or lo > min(op, cl) or hi < lo:
            raise ValueError(f"{tf}:OHLC_GEOMETRY_INVALID:{pos}")
        country = str(raw[country_col]).strip() if country_col else str(source["country"])
        if country != str(source["country"]):
            raise ValueError(f"{tf}:MIXED_COUNTRY_PARTITION:{pos}:{country}")
        row_contract = None
        row_expiry = None
        if source["instrument_type"] in {"FUTURES_SINGLE_CONTRACT", "FUTURES_CONTINUOUS_CHAIN"}:
            row_contract = str(raw[contract_id_col]).strip()
            row_expiry = str(raw[contract_expiry_col]).strip()
            if not row_contract or not row_expiry:
                raise ValueError(f"{tf}:FUTURES_ROW_CONTRACT_OR_EXPIRY_EMPTY:{pos}")
            if source["instrument_type"] == "FUTURES_SINGLE_CONTRACT" and (row_contract != str(source["contract_id"]) or row_expiry != str(source["contract_expiry"])):
                raise ValueError(f"{tf}:FUTURES_CONTRACT_OR_EXPIRY_MISMATCH:{pos}")
        partial = _strict_bool(raw[partial_col], f"{tf}:partial[{pos}]") if partial_col else False
        start = _aware(raw[start_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:bar_start[{pos}]") if start_col else None
        end = _aware(raw[end_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:bar_end[{pos}]") if end_col else timestamp
        if start is not None and end <= start:
            raise ValueError(f"{tf}:BAR_INTERVAL_NONPOSITIVE:{pos}")
        if policy["timestamp_semantics"] == "BAR_END" and timestamp != end:
            raise ValueError(f"{tf}:BAR_END_TIMESTAMP_MISMATCH:{pos}")
        if policy["timestamp_semantics"] == "OBSERVATION_TIME" and (start is not None or end_col is not None):
            # Observation timestamps are point events; OHLC interval assertions would
            # incorrectly treat the event as a candle.  This branch is intentionally strict.
            if start is not None and timestamp < start or timestamp > end:
                raise ValueError(f"{tf}:OBSERVATION_OUTSIDE_BAR_INTERVAL:{pos}")
        unit_id = str(raw[unit_col]).strip() if unit_col else _iso(timestamp)
        if not unit_id:
            raise ValueError(f"{tf}:UNIT_ID_EMPTY:{pos}")
        session_id = str(raw[session_col]).strip() if session_col else None
        row_original = {str(k): _safe(v) for k, v in raw.to_dict().items()}
        row = {
            "source_timeframe": tf,
            "source_index": int(pos),
            "source_frame_index": _safe(frame.index[pos]),
            "source_row_id": f"{source['source_id']}:{tf}:{pos}",
            "timestamp_utc": timestamp.isoformat(),
            "bar_start_utc": start.isoformat() if start is not None else None,
            "bar_end_utc": end.isoformat(),
            "open": op, "high": hi, "low": lo, "close": cl,
            "volume": _safe(raw[vcol]) if vcol else None,
            "country": country,
            "session_id": session_id,
            "unit_id": unit_id,
            "contract_id": row_contract,
            "contract_expiry": row_expiry,
            "is_partial": partial,
            "original_row": row_original,
        }
        if subperiod_col:
            row["subperiod_index"] = int(raw[subperiod_col])
        if substart_col:
            row["subperiod_start_utc"] = _aware(raw[substart_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:subperiod_start[{pos}]").isoformat()
        if subend_col:
            row["subperiod_end_utc"] = _aware(raw[subend_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:subperiod_end[{pos}]").isoformat()
        if high_at_col:
            row["high_observed_at_utc"] = _aware(raw[high_at_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:high_observed_at[{pos}]").isoformat()
        if low_at_col:
            row["low_observed_at_utc"] = _aware(raw[low_at_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:low_observed_at[{pos}]").isoformat()
        if observed_price_col:
            row["observed_price"] = _finite(raw[observed_price_col], f"{tf}:observed_price[{pos}]")
        if observed_at_col:
            row["observed_at_utc"] = _aware(raw[observed_at_col], timezone=tz, naive_policy=naive_policy, field=f"{tf}:observed_at[{pos}]").isoformat()
        row["disposition"] = "EXCLUDED_AFTER_CUTOFF" if timestamp > cutoff else ("EXCLUDED_PARTIAL_BAR" if partial else "ELIGIBLE")
        row["row_sha256"] = sha256_obj({k: v for k, v in row.items() if k != "row_sha256"})
        out.append(row)
    raw_payload = {
        "schema": SCHEMA_RAW, "source_id": source["source_id"], "source_timeframe": tf,
        "instrument": {k: source.get(k) for k in ("instrument_type", "exchange", "venue", "country", "timezone", "currency", "price_basis", "session_model")},
        "source_reference": source["source_reference"], "source_manifest": deepcopy(dict(source)),
        "input_row_count": len(out), "rows": out, "provider_authenticated": False, "authority": AUTHORITY,
    }
    raw_payload["raw_dataset_sha256"] = sha256_obj(raw_payload)
    return raw_payload, out


def _time_parse(value: str, field: str) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        raise ValueError(f"{field}:TIMEZONE_OFFSET_REQUIRED")
    return stamp.tz_convert("UTC")


def _groups(rows: Sequence[Mapping[str, Any]], tf: str) -> list[tuple[str, list[Mapping[str, Any]]]]:
    groups: list[tuple[str, list[Mapping[str, Any]]]] = []
    seen_closed: set[str] = set()
    current_id: str | None = None
    current: list[Mapping[str, Any]] = []
    for row in rows:
        if row["disposition"] != "ELIGIBLE":
            continue
        unit_id = str(row["unit_id"])
        if current_id is None:
            current_id, current = unit_id, [row]
        elif unit_id == current_id:
            current.append(row)
        else:
            seen_closed.add(current_id)
            groups.append((current_id, current))
            if unit_id in seen_closed:
                raise ValueError(f"{tf}:NONCONTIGUOUS_UNIT_GROUP:{unit_id}")
            current_id, current = unit_id, [row]
    if current_id is not None:
        groups.append((current_id, current))
    return groups


def _contributor(row: Mapping[str, Any], role: str) -> dict[str, Any]:
    item = {"source_timeframe": row["source_timeframe"], "source_index": row["source_index"],
            "source_row_id": row["source_row_id"], "row_sha256": row["row_sha256"], "role": role}
    if row.get("contract_id") is not None:
        item["contract_id"] = row.get("contract_id")
        item["contract_expiry"] = row.get("contract_expiry")
    return item


def _make_point(tf: str, unit_id: str, policy: Mapping[str, Any], contributors: Sequence[Mapping[str, Any]],
                price: float, timestamp: str, method_evidence: Mapping[str, Any]) -> dict[str, Any]:
    point = {
        "timeframe": tf, "time_unit": tf, "time_unit_id": unit_id,
        "price": float(price), "timestamp": timestamp,
        "method": policy["method"], "policy_sha256": _policy_hash(policy),
        "source_contributors": [dict(x) for x in contributors],
        "method_evidence": dict(method_evidence),
        "provider_authenticated": False, "authority": AUTHORITY,
    }
    point["point_sha256"] = sha256_obj(point)
    return point


def _build_points(tf: str, policy: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], source: Mapping[str, Any], cutoff: pd.Timestamp) -> list[dict[str, Any]]:
    eligible = [r for r in rows if r["disposition"] == "ELIGIBLE"]
    method = policy["method"]
    points: list[dict[str, Any]] = []
    if method == "INDEX_OPENING_ADJUSTED_RANGE_MIDPOINT":
        if source["instrument_type"] != "CASH_INDEX":
            raise ValueError(f"{tf}:INDEX_OPENING_ADJUSTMENT_CASH_INDEX_ONLY")
        window = policy.get("opening_window_minutes")
        bar_minutes = policy.get("source_bar_minutes")
        session_open = policy.get("session_open_local")
        session_close = policy.get("session_close_local")
        if window not in (10, 15) or not isinstance(bar_minutes, int) or bar_minutes <= 0 or window % bar_minutes:
            raise ValueError(f"{tf}:OPENING_WINDOW_AND_SOURCE_BAR_CADENCE_INVALID")
        if not session_open or not session_close or not policy.get("unit_id_column") or not policy.get("bar_start_column") or not policy.get("bar_end_column"):
            raise ValueError(f"{tf}:OPENING_ADJUSTMENT_SESSION_FIELDS_REQUIRED")
        by_session: dict[str, list[Mapping[str, Any]]] = {}
        for row in eligible:
            sid = row.get("session_id") or row["unit_id"]
            by_session.setdefault(str(sid), []).append(row)
        timezone = str(source["timezone"])
        for sid, session_rows in by_session.items():
            first_stamp = _time_parse(session_rows[0]["bar_start_utc"], f"{tf}:{sid}:first_start")
            local_first = first_stamp.tz_convert(timezone)
            expected_open = pd.Timestamp(f"{local_first.date()} {session_open}", tz=timezone).tz_convert("UTC")
            expected_close = pd.Timestamp(f"{local_first.date()} {session_close}", tz=timezone).tz_convert("UTC")
            if first_stamp != expected_open:
                raise ValueError(f"{tf}:{sid}:SESSION_OPEN_COVERAGE_MISSING")
            opening_end = expected_open + pd.Timedelta(minutes=window)
            opening_rows = []
            retained = []
            cursor = expected_open
            for row in session_rows:
                start = _time_parse(row["bar_start_utc"], f"{tf}:{sid}:bar_start")
                end = _time_parse(row["bar_end_utc"], f"{tf}:{sid}:bar_end")
                if start != cursor:
                    raise ValueError(f"{tf}:{sid}:SESSION_GAP_OR_OVERLAP:{cursor.isoformat()}:{start.isoformat()}")
                if end - start != pd.Timedelta(minutes=bar_minutes):
                    raise ValueError(f"{tf}:{sid}:SOURCE_BAR_DURATION_MISMATCH")
                cursor = end
                if end <= opening_end:
                    opening_rows.append(row)
                elif start >= opening_end:
                    retained.append(row)
                else:
                    raise ValueError(f"{tf}:{sid}:BAR_CROSSES_OPENING_ADJUSTMENT_CUTOFF")
            if len(opening_rows) != window // bar_minutes or not retained:
                raise ValueError(f"{tf}:{sid}:OPENING_WINDOW_EXACT_COVERAGE_OR_RETAINED_ROWS_MISSING")
            if cursor != expected_close:
                raise ValueError(f"{tf}:{sid}:SESSION_CLOSE_COVERAGE_MISSING")
            hi = max(float(r["high"]) for r in retained)
            lo = min(float(r["low"]) for r in retained)
            contributors = [_contributor(r, "RETAINED_RANGE_CONTRIBUTOR") for r in retained]
            if policy["derived_timestamp_policy"] == "SESSION_END":
                timestamp = expected_close.isoformat()
            else:
                timestamp = (opening_end + (expected_close - opening_end) / 2).isoformat()
            points.append(_make_point(tf, sid, policy, contributors, (hi + lo) / 2.0, timestamp,
                {"opening_window_minutes": window, "source_bar_minutes": bar_minutes,
                 "opening_exclusion_row_ids": [r["source_row_id"] for r in opening_rows],
                 "opening_exclusion_rows_sha256": sha256_obj([r["row_sha256"] for r in opening_rows]),
                 "retained_high": hi, "retained_low": lo, "session_start_utc": expected_open.isoformat(),
                 "session_end_utc": expected_close.isoformat(), "derived_timestamp_policy": policy["derived_timestamp_policy"]}))
        return points

    for unit_id, group in _groups(rows, tf):
        if not group:
            continue
        if method == "UNIT_RANGE_MIDPOINT":
            hi = max(float(r["high"]) for r in group)
            lo = min(float(r["low"]) for r in group)
            if len(group) > 1:
                # Multiple source bars are permitted only as an explicit unit
                # aggregation. Their intervals must be present, chronological,
                # non-overlapping, and cannot contain an unexplained gap inside
                # one declared exchange session.
                if not all(r.get("bar_start_utc") and r.get("bar_end_utc") for r in group):
                    raise ValueError(f"{tf}:{unit_id}:MULTIBAR_UNIT_REQUIRES_SOURCE_INTERVALS")
                if source.get("session_model") == "EXCHANGE_SESSION" and not all(r.get("session_id") for r in group):
                    raise ValueError(f"{tf}:{unit_id}:MULTIBAR_EXCHANGE_UNIT_REQUIRES_SESSION_IDS")
                for prior_row, next_row in zip(group, group[1:]):
                    prior_end = _time_parse(prior_row["bar_end_utc"], f"{tf}:{unit_id}:prior_end")
                    next_start = _time_parse(next_row["bar_start_utc"], f"{tf}:{unit_id}:next_start")
                    if next_start < prior_end:
                        raise ValueError(f"{tf}:{unit_id}:MULTIBAR_SOURCE_INTERVAL_OVERLAP")
                    if next_start > prior_end and prior_row.get("session_id") == next_row.get("session_id"):
                        raise ValueError(f"{tf}:{unit_id}:MULTIBAR_SOURCE_GAP_WITHIN_SESSION")
            if policy["derived_timestamp_policy"] == "UNIT_END":
                timestamp = group[-1]["bar_end_utc"]
            else:
                if not group[0].get("bar_start_utc") or not group[-1].get("bar_end_utc"):
                    raise ValueError(f"{tf}:{unit_id}:UNIT_MIDPOINT_REQUIRES_SOURCE_BAR_START_AND_END")
                unit_start = _time_parse(group[0]["bar_start_utc"], f"{tf}:{unit_id}:unit_start")
                unit_end = _time_parse(group[-1]["bar_end_utc"], f"{tf}:{unit_id}:unit_end")
                timestamp = (unit_start + (unit_end - unit_start) / 2).isoformat()
            contributors = []
            for row in group:
                is_high = float(row["high"]) == hi
                is_low = float(row["low"]) == lo
                role = ("UNIT_HIGH_AND_LOW_EXTREME" if is_high and is_low else
                        "UNIT_HIGH_EXTREME" if is_high else
                        "UNIT_LOW_EXTREME" if is_low else "UNIT_RANGE_MEMBER")
                contributors.append(_contributor(row, role))
            points.append(_make_point(tf, unit_id, policy, contributors, (hi + lo) / 2.0, timestamp,
                                      {"unit_high": hi, "unit_low": lo, "source_row_count": len(group),
                                       "derived_timestamp_policy": policy["derived_timestamp_policy"]}))
        elif method == "TWO_POINT_EQUAL_SUBPERIOD_MEAN":
            if not all(k in policy for k in ("subperiod_index_column", "subperiod_start_column", "subperiod_end_column", "sample_cadence_seconds", "unit_duration_seconds")):
                raise ValueError(f"{tf}:TWO_POINT_POLICY_FIELDS_REQUIRED")
            if len(group) != 2:
                raise ValueError(f"{tf}:{unit_id}:EXACTLY_TWO_SUBPERIOD_ROWS_REQUIRED:{len(group)}")
            if sorted(int(r.get("subperiod_index", -1)) for r in group) != [0, 1]:
                raise ValueError(f"{tf}:{unit_id}:SUBPERIOD_INDEXES_MUST_BE_0_AND_1")
            g = sorted(group, key=lambda r: int(r["subperiod_index"]))
            starts = [_time_parse(r["subperiod_start_utc"], f"{tf}:{unit_id}:subperiod_start") for r in g]
            ends = [_time_parse(r["subperiod_end_utc"], f"{tf}:{unit_id}:subperiod_end") for r in g]
            durations = [ends[i] - starts[i] for i in range(2)]
            if durations[0] != durations[1] or ends[0] != starts[1]:
                raise ValueError(f"{tf}:{unit_id}:SUBPERIODS_NOT_EQUAL_CONTIGUOUS")
            if int((ends[-1] - starts[0]).total_seconds()) != int(policy["unit_duration_seconds"]):
                raise ValueError(f"{tf}:{unit_id}:SUBPERIODS_DO_NOT_COVER_DECLARED_TIME_UNIT")
            cadence = int(policy["sample_cadence_seconds"])
            if cadence <= 0 or int(durations[0].total_seconds()) != cadence:
                raise ValueError(f"{tf}:{unit_id}:SUBPERIOD_CADENCE_MISMATCH")
            # Chapter 2's two-figure alternative is the high/low midpoint
            # for EACH equal half-session, emitted as two separate points.
            # Caller sample-price columns are not accepted as substitutes.
            for index, row in enumerate(g):
                timestamp = (starts[index] + durations[index] / 2).isoformat()
                high = float(row["high"]); low = float(row["low"])
                points.append(_make_point(tf, unit_id, policy,
                    [_contributor(row, "EQUAL_SUBPERIOD_HIGH_LOW_RANGE")], (high + low) / 2.0, timestamp,
                    {"subperiod_index": index, "subperiod_start_utc": starts[index].isoformat(),
                     "subperiod_end_utc": ends[index].isoformat(), "subperiod_duration_seconds": cadence,
                     "subperiod_high": high, "subperiod_low": low,
                     "price_construction": "(SUBPERIOD_HIGH_PLUS_SUBPERIOD_LOW)/2",
                     "derived_timestamp_policy": "UNIT_MIDPOINT"}))
        elif method == "TWO_POINT_OBSERVED_HIGH_LOW":
            if len(group) != 1:
                raise ValueError(f"{tf}:{unit_id}:OBSERVED_HIGH_LOW_REQUIRES_ONE_SOURCE_ROW_PER_UNIT")
            row = group[0]
            if not row.get("high_observed_at_utc") or not row.get("low_observed_at_utc"):
                raise ValueError(f"{tf}:{unit_id}:ACTUAL_HIGH_LOW_OBSERVATION_TIMESTAMPS_REQUIRED")
            high_at = _time_parse(row["high_observed_at_utc"], f"{tf}:{unit_id}:high_observed_at")
            low_at = _time_parse(row["low_observed_at_utc"], f"{tf}:{unit_id}:low_observed_at")
            if high_at == low_at:
                raise ValueError(f"{tf}:{unit_id}:HIGH_LOW_OBSERVATION_ORDER_TIED")
            if row.get("bar_start_utc") and row.get("bar_end_utc"):
                start = _time_parse(row["bar_start_utc"], "bar_start")
                end = _time_parse(row["bar_end_utc"], "bar_end")
                if not (start <= high_at <= end and start <= low_at <= end):
                    raise ValueError(f"{tf}:{unit_id}:OBSERVED_EXTREME_TIME_OUTSIDE_BAR")
            observed = sorted([("HIGH", float(row["high"]), high_at), ("LOW", float(row["low"]), low_at)], key=lambda x: x[2])
            order = [item[0] for item in observed]
            for extreme, price, observed_at in observed:
                points.append(_make_point(tf, unit_id, policy, [_contributor(row, f"OBSERVED_{extreme}_EXTREME")],
                    price, observed_at.isoformat(),
                    {"observed_extreme": extreme, "high_observed_at_utc": high_at.isoformat(),
                     "low_observed_at_utc": low_at.isoformat(), "chronological_extreme_order": order,
                     "price_construction": f"ACTUAL_OBSERVED_{extreme}_PRICE",
                     "derived_timestamp_policy": "SOURCE_OBSERVED_EXTREME_TIMES"}))
        elif method == "OBSERVED_PRICE_PER_UNIT":
            if len(group) != 1:
                raise ValueError(f"{tf}:{unit_id}:OBSERVED_PRICE_REQUIRES_ONE_ROW_PER_UNIT")
            row = group[0]
            if "observed_price" not in row or not row.get("observed_at_utc"):
                raise ValueError(f"{tf}:{unit_id}:OBSERVED_PRICE_AND_TIMESTAMP_REQUIRED")
            observed_at = _time_parse(row["observed_at_utc"], f"{tf}:{unit_id}:observed_at")
            points.append(_make_point(tf, unit_id, policy, [_contributor(row, "DIRECT_OBSERVATION")],
                                      float(row["observed_price"]), observed_at.isoformat(),
                                      {"observation_type": "DIRECT_SOURCE_PRICE_NOT_OHLC_DERIVED"}))
        else:
            raise ValueError(f"{tf}:METHOD_NOT_IMPLEMENTED:{method}")
    return points


def build_ch2_contract(
    frames: Mapping[str, pd.DataFrame],
    build_input: Mapping[str, Any],
    analysis_cutoff: Any,
) -> dict[str, Any]:
    """Build raw OHLC datasets and policy-governed one-price series for all six TFs."""
    if not isinstance(build_input, Mapping) or build_input.get("schema") != SCHEMA_INPUT:
        raise ValueError("CH2_BUILD_INPUT_SCHEMA_INVALID")
    cutoff = _aware(analysis_cutoff, timezone="UTC", naive_policy="REJECT", field="analysis_cutoff")
    source = _validate_source_manifest(build_input.get("source_manifest"))
    provenance, provenance_sha256, provenance_mod = _validate_instrument_provenance(
        build_input.get("instrument_provenance"), source)
    observed_source_hash = source_frames_sha256(frames)
    if observed_source_hash != provenance["source"]["source_artifact_sha256"]:
        raise ValueError("INSTRUMENT_PROVENANCE_SOURCE_ARTIFACT_HASH_DOES_NOT_MATCH_CH2_SOURCE_FRAMES")
    policies = build_input.get("timeframe_policies")
    if not isinstance(policies, Mapping):
        raise ValueError("TIMEFRAME_POLICIES_REQUIRED")
    policy_keys = {str(k) for k in policies}
    missing = sorted(set(REQUIRED_TIMEFRAMES) - policy_keys)
    extra = sorted(policy_keys - set(REQUIRED_TIMEFRAMES))
    if missing or extra:
        raise ValueError(f"TIMEFRAME_POLICY_SET_MISMATCH:missing={missing};extra={extra}")
    normalized_policies = {tf: _validate_policy(tf, policies[tf], source) for tf in REQUIRED_TIMEFRAMES}
    raw_datasets: dict[str, Any] = {}
    normalized_rows: dict[str, list[dict[str, Any]]] = {}
    # The same native source frame may support different target units (e.g. 5M
    # rows can construct a daily opening-adjusted index point and a separate
    # intraday series). Keep a policy-specific immutable raw snapshot per target
    # series so no method-specific columns are silently lost or cross-reused.
    for tf in REQUIRED_TIMEFRAMES:
        policy = normalized_policies[tf]
        src_tf = str(policy["source_timeframe"]).upper()
        if src_tf not in frames:
            raise ValueError(f"{tf}:SOURCE_TIMEFRAME_FRAME_MISSING:{src_tf}")
        raw_dataset, rows = _normalize_source_rows(src_tf, frames[src_tf], policy, source, cutoff)
        if provenance["instrument"]["cash_futures_status"] == "FUTURES":
            observations = [{"timestamp": r["timestamp_utc"], "contract_id": r.get("contract_id")} for r in rows]
            provenance_mod.validate_observed_contract_sequence(provenance, observations)
            declared_contracts = {c["contract_id"]: c for c in provenance["futures"]["contracts"]}
            for row in rows:
                contract = declared_contracts.get(row.get("contract_id"))
                if contract is None or str(contract["expiry_date"]) != str(row.get("contract_expiry")):
                    raise ValueError(f"{tf}:FUTURES_ROW_CONTRACT_EXPIRY_NOT_IN_PROVENANCE_CHAIN:{row.get('source_row_id')}")
        raw_dataset["target_timeframe"] = tf
        raw_dataset["instrument_provenance"] = deepcopy(provenance)
        raw_dataset["instrument_provenance_sha256"] = provenance_sha256
        raw_dataset.pop("raw_dataset_sha256", None)
        raw_dataset["raw_dataset_sha256"] = sha256_obj(raw_dataset)
        raw_datasets[tf] = raw_dataset
        normalized_rows[tf] = rows
    series_by_tf: dict[str, Any] = {}
    for tf in REQUIRED_TIMEFRAMES:
        policy = normalized_policies[tf]
        src_tf = str(policy["source_timeframe"]).upper()
        points = _build_points(tf, policy, normalized_rows[tf], source, cutoff)
        if not points:
            raise ValueError(f"{tf}:NO_ANALYTICAL_POINTS_AFTER_POLICY_AND_CUTOFF")
        for point in points:
            point["instrument_provenance_sha256"] = provenance_sha256
            point.pop("point_sha256", None)
            point["point_sha256"] = sha256_obj(point)
        series = {
            "schema": SCHEMA_SERIES, "timeframe": tf, "time_unit": tf,
            "source_timeframe": src_tf, "method": policy["method"],
            "policy": deepcopy(policy), "policy_sha256": _policy_hash(policy),
            "instrument_provenance": deepcopy(provenance),
            "instrument_provenance_sha256": provenance_sha256,
            "raw_dataset_key": tf,
            "raw_dataset_sha256": raw_datasets[tf]["raw_dataset_sha256"],
            "analysis_cutoff_utc": cutoff.isoformat(), "point_count": len(points),
            "points": points, "provider_authenticated": False, "authority": AUTHORITY,
            "canonical_selection": None, "final_lock_permitted": False,
            "certification_authority": "NONE", "structural_mutation_allowed": False,
        }
        series["series_sha256"] = sha256_obj(series)
        series_by_tf[tf] = series
    receipt = {
        "schema": SCHEMA_MTF_RECEIPT, "engine": ENGINE_VERSION,
        "status": "PASS_CONTENT_BINDING_ONLY", "analysis_cutoff_utc": cutoff.isoformat(),
        "source_manifest": source, "source_manifest_sha256": sha256_obj(source),
        "build_input_sha256": sha256_obj(dict(build_input)),
        "instrument_provenance": deepcopy(provenance),
        "instrument_provenance_sha256": provenance_sha256,
        "raw_dataset_sha256_by_timeframe": {tf: raw_datasets[tf]["raw_dataset_sha256"] for tf in REQUIRED_TIMEFRAMES},
        "series_sha256_by_timeframe": {tf: series_by_tf[tf]["series_sha256"] for tf in REQUIRED_TIMEFRAMES},
        "policy_sha256_by_timeframe": {tf: series_by_tf[tf]["policy_sha256"] for tf in REQUIRED_TIMEFRAMES},
        "point_count_by_timeframe": {tf: series_by_tf[tf]["point_count"] for tf in REQUIRED_TIMEFRAMES},
        "provider_authenticated": False, "authority": AUTHORITY,
        "canonical_selection": None, "certification_authority": "NONE",
        "final_lock_permitted": False, "structural_mutation_allowed": False,
    }
    receipt["receipt_sha256"] = sha256_obj(receipt)
    receipt["instrument_bound_receipt_sha256"] = sha256_obj({
        "base_receipt_sha256": receipt["receipt_sha256"],
        "instrument_provenance_sha256": provenance_sha256,
        "contract": provenance_mod.SCHEMA_ID,
    })
    # The bound receipt is itself covered by a second-level digest, while the
    # original base receipt hash remains stable and independently reproducible.
    result = {"raw_datasets": raw_datasets, "analytical_series": series_by_tf, "receipt": receipt}
    verification = verify_ch2_contract(result)
    if verification["status"] != "PASS":
        raise ValueError("CH2_POST_BUILD_VERIFICATION_FAILED:" + ";".join(verification["errors"]))
    result["verification"] = verification
    return result


def verify_ch2_contract(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """Verify every hash, source-row link, and derived point by policy replay."""
    errors: list[str] = []
    if not isinstance(bundle, Mapping):
        return {"status": "FAIL", "errors": ["BUNDLE_NOT_MAPPING"]}
    raws = bundle.get("raw_datasets")
    series_map = bundle.get("analytical_series")
    receipt = bundle.get("receipt")
    if not isinstance(raws, Mapping) or not isinstance(series_map, Mapping) or not isinstance(receipt, Mapping):
        return {"status": "FAIL", "errors": ["RAW_SERIES_RECEIPT_REQUIRED"]}
    expected_tfs = set(REQUIRED_TIMEFRAMES)
    if set(raws) != expected_tfs or set(series_map) != expected_tfs:
        errors.append("CH2_COMPLETE_SIX_TIMEFRAME_SET_REQUIRED")
    if set((receipt.get("series_sha256_by_timeframe") or {})) != expected_tfs:
        errors.append("RECEIPT_SERIES_TIMEFRAME_SET_MISMATCH")
    if set((receipt.get("raw_dataset_sha256_by_timeframe") or {})) != expected_tfs:
        errors.append("RECEIPT_RAW_TIMEFRAME_SET_MISMATCH")
    try:
        provenance, provenance_sha256, provenance_mod = _validate_instrument_provenance(
            receipt.get("instrument_provenance"), receipt.get("source_manifest") or {})
        if receipt.get("instrument_provenance_sha256") != provenance_sha256:
            errors.append("RECEIPT_INSTRUMENT_PROVENANCE_DIGEST_MISMATCH")
        records_by_tf = {tf: (raws.get(tf) or {}).get("instrument_provenance") for tf in REQUIRED_TIMEFRAMES}
        tf_check = provenance_mod.validate_timeframe_provenance_set(records_by_tf)
        if tf_check.get("instrument_provenance_sha256") != provenance_sha256:
            errors.append("TIMEFRAME_PROVENANCE_DIGEST_MISMATCH")
        base_receipt = dict(receipt); bound = base_receipt.pop("instrument_bound_receipt_sha256", None)
        declared_base = base_receipt.pop("receipt_sha256", None)
        expected_base = sha256_obj(base_receipt)
        if declared_base != expected_base:
            errors.append("BUILD_RECEIPT_HASH_MISMATCH")
        expected_bound = sha256_obj({"base_receipt_sha256": declared_base,
            "instrument_provenance_sha256": provenance_sha256, "contract": provenance_mod.SCHEMA_ID})
        if bound != expected_bound:
            errors.append("INSTRUMENT_BOUND_RECEIPT_SHA256_MISMATCH")
    except Exception as exc:
        provenance = {}; provenance_sha256 = None; provenance_mod = None
        errors.append(f"INSTRUMENT_PROVENANCE_INVALID:{type(exc).__name__}:{exc}")
    raw_rows_by_tf: dict[str, dict[str, Mapping[str, Any]]] = {}
    source_by_tf: dict[str, Mapping[str, Any]] = {}
    for tf, raw in raws.items():
        if not isinstance(raw, Mapping):
            errors.append(f"RAW_DATASET_NOT_MAPPING:{tf}")
            continue
        snapshot = dict(raw)
        declared = snapshot.pop("raw_dataset_sha256", None)
        if declared != sha256_obj(snapshot):
            errors.append(f"RAW_DATASET_HASH_MISMATCH:{tf}")
        if raw.get("input_row_count") != len(raw.get("rows") or []):
            errors.append(f"RAW_ROW_COUNT_MISMATCH:{tf}")
        if raw.get("instrument_provenance_sha256") != provenance_sha256 or raw.get("instrument_provenance") != provenance:
            errors.append(f"RAW_INSTRUMENT_PROVENANCE_BINDING_MISMATCH:{tf}")
        if (receipt.get("raw_dataset_sha256_by_timeframe") or {}).get(tf) != declared:
            errors.append(f"RECEIPT_RAW_DATASET_HASH_MISMATCH:{tf}")
        try:
            source = _validate_source_manifest(raw.get("source_manifest"))
            source_by_tf[tf] = source
        except Exception as exc:
            errors.append(f"RAW_SOURCE_MANIFEST_INVALID:{tf}:{type(exc).__name__}:{exc}")
            source = {}
        ids: dict[str, Mapping[str, Any]] = {}
        for row in raw.get("rows") or []:
            row_snapshot = dict(row)
            row_hash = row_snapshot.pop("row_sha256", None)
            if row_hash != sha256_obj(row_snapshot):
                errors.append(f"RAW_ROW_HASH_MISMATCH:{row.get('source_row_id')}")
            row_id = row.get("source_row_id")
            if row_id in ids:
                errors.append(f"DUPLICATE_RAW_ROW_ID:{row_id}")
            else:
                ids[row_id] = row
        raw_rows_by_tf[tf] = ids
    try:
        cutoff = _aware(receipt.get("analysis_cutoff_utc"), timezone="UTC", naive_policy="REJECT", field="receipt.analysis_cutoff")
    except Exception as exc:
        cutoff = None
        errors.append(f"RECEIPT_ANALYSIS_CUTOFF_INVALID:{type(exc).__name__}:{exc}")
    for tf, series in series_map.items():
        if not isinstance(series, Mapping):
            errors.append(f"SERIES_NOT_MAPPING:{tf}")
            continue
        snap = dict(series)
        declared = snap.pop("series_sha256", None)
        if declared != sha256_obj(snap):
            errors.append(f"SERIES_HASH_MISMATCH:{tf}")
        if (receipt.get("series_sha256_by_timeframe") or {}).get(tf) != declared:
            errors.append(f"RECEIPT_SERIES_HASH_MISMATCH:{tf}")
        raw_key = series.get("raw_dataset_key")
        raw = raws.get(raw_key)
        if not isinstance(raw, Mapping) or series.get("raw_dataset_sha256") != raw.get("raw_dataset_sha256"):
            errors.append(f"SERIES_RAW_DATASET_BINDING_MISMATCH:{tf}")
            continue
        if series.get("timeframe") != tf or series.get("time_unit") != tf:
            errors.append(f"SERIES_TIMEFRAME_IDENTITY_MISMATCH:{tf}")
        if series.get("instrument_provenance_sha256") != provenance_sha256 or series.get("instrument_provenance") != provenance:
            errors.append(f"SERIES_INSTRUMENT_PROVENANCE_BINDING_MISMATCH:{tf}")
        if series.get("policy_sha256") != _policy_hash(series.get("policy") or {}):
            errors.append(f"SERIES_POLICY_HASH_MISMATCH:{tf}")
        if series.get("point_count") != len(series.get("points") or []):
            errors.append(f"POINT_COUNT_MISMATCH:{tf}")
        source = source_by_tf.get(tf)
        if source is not None and cutoff is not None:
            try:
                policy = _validate_policy(tf, series.get("policy"), source)
                if policy.get("source_timeframe") != series.get("source_timeframe"):
                    raise ValueError("SERIES_SOURCE_TIMEFRAME_POLICY_MISMATCH")
                expected_points = _build_points(tf, policy, list(raw.get("rows") or []), source, cutoff)
                # Provenance is added after deterministic policy construction. Rebuild
                # its per-point binding during independent replay before comparison.
                for expected_point in expected_points:
                    expected_point["instrument_provenance_sha256"] = provenance_sha256
                    expected_point.pop("point_sha256", None)
                    expected_point["point_sha256"] = sha256_obj(expected_point)
                if expected_points != list(series.get("points") or []):
                    errors.append(f"POINT_POLICY_REPLAY_MISMATCH:{tf}")
            except Exception as exc:
                errors.append(f"POINT_POLICY_REPLAY_FAILED:{tf}:{type(exc).__name__}:{exc}")
        else:
            errors.append(f"POINT_POLICY_REPLAY_UNAVAILABLE:{tf}")
        raw_rows = raw_rows_by_tf.get(tf) or {}
        for point in series.get("points") or []:
            if point.get("instrument_provenance_sha256") != provenance_sha256:
                errors.append(f"POINT_INSTRUMENT_PROVENANCE_BINDING_MISMATCH:{tf}:{point.get('time_unit_id')}")
            psnap = dict(point)
            ph = psnap.pop("point_sha256", None)
            if ph != sha256_obj(psnap):
                errors.append(f"POINT_HASH_MISMATCH:{tf}:{point.get('time_unit_id')}")
            refs = point.get("source_contributors") or []
            if not refs:
                errors.append(f"POINT_HAS_NO_SOURCE_ROWS:{tf}:{point.get('time_unit_id')}")
            for ref in refs:
                row = raw_rows.get(ref.get("source_row_id"))
                if not isinstance(row, Mapping):
                    errors.append(f"POINT_SOURCE_ROW_MISSING:{tf}:{ref.get('source_row_id')}")
                    continue
                if ref.get("row_sha256") != row.get("row_sha256") or ref.get("source_index") != row.get("source_index") or ref.get("source_timeframe") != row.get("source_timeframe"):
                    errors.append(f"POINT_SOURCE_ROW_BINDING_MISMATCH:{tf}:{ref.get('source_row_id')}")
    if receipt.get("schema") != SCHEMA_MTF_RECEIPT or receipt.get("provider_authenticated") is not False:
        errors.append("BUILD_RECEIPT_SCHEMA_OR_AUTHORITY_INVALID")
    if receipt.get("canonical_selection") is not None or receipt.get("final_lock_permitted") is not False or receipt.get("structural_mutation_allowed") is not False:
        errors.append("AUTHORITY_BOUNDARY_VIOLATION")
    return {"status": "PASS" if not errors else "FAIL", "errors": sorted(set(errors)),
            "verified_raw_datasets": len(raws), "verified_series": len(series_map),
            "verified_points": sum(len(s.get("points") or []) for s in series_map.values() if isinstance(s, Mapping)),
            "authority": AUTHORITY, "provider_authenticated": False}


def persist_ch2_contract(bundle: Mapping[str, Any], output_dir: str | Path) -> dict[str, Any]:
    """Persist immutable raw, analytical and receipt artifacts in a hash namespace."""
    verification = verify_ch2_contract(bundle)
    if verification.get("status") != "PASS":
        raise ValueError("CH2_PERSIST_REJECTED_UNVERIFIED_BUNDLE")
    receipt = bundle["receipt"]
    base = Path(output_dir).resolve() / str(receipt["receipt_sha256"])
    base.mkdir(parents=True, exist_ok=True)
    written = []
    def write(name: str, value: Any) -> None:
        path = base / name
        payload = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, default=str) + "\n").encode("utf-8")
        if path.exists():
            existing = path.read_bytes()
            if existing != payload:
                raise ValueError(f"CH2_IMMUTABLE_ARTIFACT_COLLISION:{path.name}")
        else:
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(payload)
            tmp.replace(path)
        written.append({"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size_bytes": path.stat().st_size})
    for tf, raw in sorted(bundle["raw_datasets"].items()):
        write(f"RAW_OHLC_DATASET_{tf}.json", raw)
    for tf, series in sorted(bundle["analytical_series"].items()):
        write(f"ANALYTICAL_PRICE_SERIES_{tf}.json", series)
    write("BUILD_RECEIPT.json", receipt)
    manifest = {"schema": "CH2_PERSISTED_ARTIFACT_MANIFEST_1_0", "receipt_sha256": receipt["receipt_sha256"],
                "verification": verification, "artifacts": written,
                "provider_authenticated": False, "structural_mutation_allowed": False}
    write("ARTIFACT_MANIFEST.json", manifest)
    return {"directory": str(base), "receipt_sha256": receipt["receipt_sha256"], "artifacts": written,
            "artifact_manifest_sha256": written[-1]["sha256"], "verification": verification}


def build_sde_points(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """Return verified native price vectors for SDE; does not synthesize market OHLC."""
    verification = verify_ch2_contract(bundle)
    if verification.get("status") != "PASS":
        raise ValueError("CH2_SDE_HANDOFF_REJECTED:" + ";".join(verification.get("errors") or []))
    vectors = {}
    for tf in REQUIRED_TIMEFRAMES:
        series = bundle["analytical_series"].get(tf)
        if not isinstance(series, Mapping):
            raise ValueError(f"CH2_SDE_TIMEFRAME_MISSING:{tf}")
        vectors[tf] = {
            "timeframe": tf, "raw_dataset_key": series["raw_dataset_key"], "series_sha256": series["series_sha256"],
            "raw_dataset_sha256": series["raw_dataset_sha256"], "policy_sha256": series["policy_sha256"],
            "method": series["method"], "points": deepcopy(series["points"]),
            "instrument_provenance_sha256": series.get("instrument_provenance_sha256"),
        }
    return {"schema": "CH2_SDE_PRICE_VECTOR_HANDOFF_1_0", "receipt_sha256": bundle["receipt"]["receipt_sha256"],
            "instrument_provenance": deepcopy(bundle["receipt"].get("instrument_provenance")),
            "instrument_provenance_sha256": bundle["receipt"].get("instrument_provenance_sha256"),
            "vectors": vectors, "provider_authenticated": False, "authority": AUTHORITY,
            "canonical_selection": None, "final_lock_permitted": False, "structural_mutation_allowed": False}
