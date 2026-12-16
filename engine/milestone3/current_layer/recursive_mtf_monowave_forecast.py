#!/usr/bin/env python3
"""Recursive multi-timeframe monowave forecast evidence layer.

This layer repairs a structural gap in the older C-wave-only forecast path:
current monowave forecasts are generated independently of a historical parent C
endpoint, and a cross-timeframe parent/child *candidate* map is emitted. It does
not certify Glenn Neely wave labels, alter canonical structure, or create locked
GSI targets. Forecast envelopes are historical-distribution estimates, not
claims of certainty or source-rule price targets.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence, Callable
import hashlib
import importlib.util
import json
import math
import sys

import numpy as np
import pandas as pd

ENGINE_VERSION = "RECURSIVE-MTF-MONOWAVE-FORECAST-1.4-Q50-POINT-TARGET-CAUSAL-CALIBRATION"
AUTHORITY = "PROVISIONAL_FORECAST_EVIDENCE_ONLY"
TF_ORDER = ("1M", "1W", "1D", "3H", "1H", "15M")
DEGREE_ORDER = ("L2", "L1", "L3", "L4")
NOMINAL_MINUTES = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440, "1W": 10080, "1M": 43200}

_HERE = Path(__file__).resolve().parent
_SDE_PATH = _HERE / "NEOWAVE_SDE_1_1_ADAPTIVE_MONOWAVE.py"
_CH3_PATH = _HERE.parent / "NEOWAVE_CH3_PRELIMINARY_ANALYSIS_ENGINE_V1.py"
_SESSIONS_PATH = _HERE / "exchange_sessions.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        stamp = pd.Timestamp(value)
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize("Asia/Kolkata")
        return stamp.tz_convert("UTC").to_pydatetime()
    except Exception:
        return None


def _local_iso(value: Any) -> str | None:
    stamp = _parse_ts(value)
    if stamp is None:
        return None
    return pd.Timestamp(stamp).tz_convert("Asia/Kolkata").isoformat()


def _num(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except Exception:
        return None


def _q(values: Sequence[float], quantile: float) -> float | None:
    usable = sorted(float(v) for v in values if math.isfinite(float(v)) and float(v) > 0)
    if not usable:
        return None
    return float(np.quantile(np.asarray(usable, dtype=float), quantile, method="linear"))


def _normalise_frame(frame: Any, cutoff: datetime, timeframe: str | None = None) -> pd.DataFrame:
    """Normalize OHLC to valid period-end timestamps and retain ingress diagnostics.

    Explicit CandleEnd/UTC-end columns always win. If only a start timestamp is
    supplied, intraday/daily period ends are derived from the declared timeframe;
    native weekly/monthly start-only data are not guessed because the period end
    depends on exchange holidays and the source's bar-construction convention.
    """
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"])
    x = frame.copy()
    alias = {str(c).strip().lower().replace("_", "").replace(" ", ""): c for c in x.columns}
    def pick(*names: str):
        for name in names:
            if name in alias:
                return alias[name]
        return None
    # Prefer explicit period-end fields. A bare Timestamp defaults to candle-start
    # semantics as documented by the canonical OHLC ingress contract.
    explicit_end = pick("candleend", "timestamputc", "timestampend", "barend", "periodend")
    start_col = pick("candlestart", "timestampist", "timestamp", "datetime", "date", "time")
    source_rows = int(len(x))
    timestamp_semantics_col = pick("timestampsemantics", "timestampmeaning", "timestampscope")
    if explicit_end is not None:
        ts = pd.to_datetime(x[explicit_end], errors="coerce", utc=True)
        semantics = "EXPLICIT_PERIOD_END"
    elif start_col is not None:
        ts = pd.to_datetime(x[start_col], errors="coerce", utc=True)
        declared = str(x[timestamp_semantics_col].dropna().iloc[0]).strip().upper() if timestamp_semantics_col is not None and x[timestamp_semantics_col].notna().any() else ""
        semantics = "EXPLICIT_START_WITH_DECLARED_END_SEMANTICS" if declared in {"END", "CLOSE", "PERIOD_END"} else "INFERRED_START_TIMESTAMP"
        if declared not in {"END", "CLOSE", "PERIOD_END"}:
            tf = str(timeframe or "").upper()
            if tf in {"15M", "1H", "3H"}:
                ts = ts + pd.to_timedelta(NOMINAL_MINUTES[tf], unit="m")
            elif tf == "1D":
                ts = ts + pd.Timedelta(hours=6, minutes=15)
            elif tf in {"1W", "1M"}:
                empty = pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"])
                empty.attrs["normalization_audit"] = {"status": "REJECTED_NATIVE_PERIOD_START_WITHOUT_END", "source_rows": source_rows,
                    "timeframe": tf, "timestamp_semantics": semantics,
                    "reason": "Weekly/monthly period-end cannot be derived safely from a start-only timestamp without source interval/calendar semantics."}
                return empty
            else:
                empty = pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"])
                empty.attrs["normalization_audit"] = {"status": "REJECTED_UNKNOWN_TIMEFRAME_TIMESTAMP_SEMANTICS", "source_rows": source_rows,
                    "timeframe": tf, "timestamp_semantics": semantics}
                return empty
    else:
        empty = pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"])
        empty.attrs["normalization_audit"] = {"status": "REJECTED_NO_TIMESTAMP_COLUMN", "source_rows": source_rows, "timeframe": timeframe}
        return empty
    cut = pd.Timestamp(cutoff).tz_convert("UTC")
    x["Timestamp"] = ts
    invalid_ts_count = int(x["Timestamp"].isna().sum())
    future_row_count = int((x["Timestamp"].notna() & (x["Timestamp"] > cut)).sum())
    x = x.loc[x["Timestamp"].notna() & (x["Timestamp"] <= cut)].copy()
    for col in ("Open", "High", "Low", "Close"):
        src = pick(col.lower())
        if src is None:
            return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"])
        x[col] = pd.to_numeric(x[src], errors="coerce")
    vol = pick("volume")
    x["Volume"] = pd.to_numeric(x[vol], errors="coerce") if vol is not None else np.nan
    partial = pick("ispartialbar")
    x["IsPartialBar"] = x[partial].fillna(False).astype(bool) if partial is not None else False
    missing_ohlc_count = int(x[["Open", "High", "Low", "Close"]].isna().any(axis=1).sum())
    x = x.dropna(subset=["Open", "High", "Low", "Close"])
    bad = (x["High"] < x[["Open", "Close"]].max(axis=1)) | (x["Low"] > x[["Open", "Close"]].min(axis=1)) | (x["Low"] > x["High"])
    invalid_ohlc_count = int(bad.sum())
    x = x.loc[~bad].sort_values("Timestamp")
    duplicate_timestamp_count = int(x["Timestamp"].duplicated(keep="last").sum())
    x = x.drop_duplicates("Timestamp", keep="last")
    cols = ["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"]
    for c in cols:
        if c not in x:
            x[c] = np.nan if c == "Volume" else False
    x = x[cols].reset_index(drop=True)
    x["Timestamp"] = x["Timestamp"].dt.tz_convert("Asia/Kolkata").astype(str)
    parsed = pd.to_datetime(x["Timestamp"], errors="coerce", utc=True, format="mixed")
    x.attrs["normalization_audit"] = {
        "status": "PASS" if not x.empty and parsed.is_monotonic_increasing and not parsed.duplicated().any() else "EMPTY_OR_INVALID_NORMALIZED_FRAME",
        "timeframe": str(timeframe or "UNKNOWN").upper(), "timestamp_semantics": semantics,
        "source_rows": source_rows, "admitted_rows": int(len(x)), "invalid_timestamp_rows": invalid_ts_count,
        "future_rows_excluded": future_row_count, "rows_missing_ohlc": missing_ohlc_count,
        "invalid_ohlc_rows": invalid_ohlc_count, "duplicate_timestamp_rows_collapsed": duplicate_timestamp_count,
        "timestamps_strictly_increasing": bool(parsed.is_monotonic_increasing),
        "timestamps_unique": bool(not parsed.duplicated().any()), "immutable_cutoff": _local_iso(cutoff),
    }
    return x


def _as_dt(value: Any) -> datetime | None:
    return _parse_ts(value)


def _daily_aggregate(daily: pd.DataFrame, cutoff: datetime, period: str) -> pd.DataFrame:
    """Build only the developing current week/month from already-admitted daily bars."""
    if daily.empty:
        return pd.DataFrame()
    cut_local = pd.Timestamp(cutoff).tz_convert("Asia/Kolkata")
    rows = daily.copy()
    rows["_ts"] = pd.to_datetime(rows["Timestamp"], utc=True).dt.tz_convert("Asia/Kolkata")
    if period == "1W":
        start_date = cut_local.date() - timedelta(days=cut_local.weekday())
        rows = rows.loc[rows["_ts"].dt.date >= start_date]
    else:
        rows = rows.loc[(rows["_ts"].dt.year == cut_local.year) & (rows["_ts"].dt.month == cut_local.month)]
    rows = rows.loc[rows["_ts"] <= cut_local].sort_values("_ts")
    if rows.empty:
        return pd.DataFrame()
    first, last = rows.iloc[0], rows.iloc[-1]
    # Use a uniform timestamp shape with native normalized rows. Mixed `T`/space
    # formats cause pandas format inference to coerce the derived row to NaT,
    # silently dropping the very current W/M context we intended to add.
    stamp = pd.Timestamp(last["_ts"]).isoformat(sep=" ")
    result = pd.DataFrame([{
        "Timestamp": stamp,
        "Open": float(first["Open"]),
        "High": float(rows["High"].max()),
        "Low": float(rows["Low"].min()),
        "Close": float(last["Close"]),
        "Volume": float(rows["Volume"].fillna(0).sum()) if rows["Volume"].notna().any() else np.nan,
        "IsPartialBar": True,
        "ForecastOnlyDerivedBar": True,
        "ForecastSource": f"PARTIAL_{period}_AGGREGATED_FROM_COMPLETED_1D_OHLC_AS_OF_IMMUTABLE_CUTOFF",
        "UnderlyingDailyBarCount": int(len(rows)),
    }])
    return result


def _intraday_aggregate(source15: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Aggregate 15M rows into NSE-session-aligned 1H/3H forecast evidence.

    The final incomplete slot is retained as developing evidence and marked
    partial. This output is never passed into canonical structural certification.
    """
    if source15.empty:
        return pd.DataFrame()
    minutes = 60 if timeframe == "1H" else 180
    x = source15.copy()
    x["_end"] = pd.to_datetime(x["Timestamp"], utc=True).dt.tz_convert("Asia/Kolkata")
    # Start times are inferred from the canonical 15M candle end, whose end-time
    # labels are preserved by source ingestion. Slot assignment is exchange-session
    # aligned (09:15 origin), not midnight/hour-clock aligned.
    x["_start"] = x["_end"] - pd.Timedelta(minutes=15)
    x["_date"] = x["_start"].dt.date
    out: list[dict[str, Any]] = []
    for day, group in x.groupby("_date", sort=True):
        group = group.sort_values("_start").copy()
        session_open = pd.Timestamp(str(day) + " 09:15:00", tz="Asia/Kolkata")
        offsets = (group["_start"] - session_open).dt.total_seconds() / 60.0
        group["_slot"] = (offsets // minutes).astype(int)
        for slot, subset in group.groupby("_slot", sort=True):
            subset = subset.sort_values("_start")
            # Do not merge across gaps. A sparse bucket remains explicitly partial.
            starts = list(subset["_start"])
            continuous = all(starts[i] == starts[i - 1] + pd.Timedelta(minutes=15) for i in range(1, len(starts)))
            expected = minutes // 15
            complete = len(subset) == expected and continuous
            first, last = subset.iloc[0], subset.iloc[-1]
            out.append({
                "Timestamp": pd.Timestamp(last["_end"]).isoformat(),
                "Open": float(first["Open"]), "High": float(subset["High"].max()),
                "Low": float(subset["Low"].min()), "Close": float(last["Close"]),
                "Volume": float(subset["Volume"].fillna(0).sum()) if subset["Volume"].notna().any() else np.nan,
                "IsPartialBar": not complete,
                "ForecastOnlyDerivedBar": True,
                "ForecastSource": f"{timeframe}_AGGREGATED_FROM_15M_OHLC",
                "Underlying15MBarCount": int(len(subset)),
                "Expected15MBarCount": int(expected),
                "AggregationContinuity": bool(continuous),
            })
    if not out:
        return pd.DataFrame()
    result = pd.DataFrame(out).sort_values("Timestamp")
    return result.reset_index(drop=True)


def _build_forecast_frames(frames: Mapping[str, Any], cutoff: datetime) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    normalized_all = {str(tf).upper(): _normalise_frame(df, cutoff, str(tf).upper()) for tf, df in (frames or {}).items()}
    ingress_audit = {tf: dict(df.attrs.get("normalization_audit") or {"status": "UNAVAILABLE", "timeframe": tf}) for tf, df in normalized_all.items()}
    native = {tf: df for tf, df in normalized_all.items() if not df.empty}
    derived_audit: dict[str, Any] = {"source_ingress_audit": ingress_audit}
    forecast = {tf: df.copy() for tf, df in native.items()}
    source15 = native.get("15M", pd.DataFrame())
    source1d = native.get("1D", pd.DataFrame())

    # Intraday evidence: aggregate from 15M only when it is at least as current as
    # the native timeframe. Earlier versions always overwrote native 1H/3H files,
    # which silently moved their as-of time backwards when the 15M upload was stale.
    for tf in ("1H", "3H"):
        if source15.empty:
            continue
        aggregated = _intraday_aggregate(source15, tf)
        if aggregated.empty:
            continue
        native_tf = native.get(tf, pd.DataFrame())
        native_latest = _parse_ts(native_tf["Timestamp"].iloc[-1]) if not native_tf.empty else None
        aggregate_latest = _parse_ts(aggregated["Timestamp"].iloc[-1])
        use_aggregate = native_tf.empty or (aggregate_latest is not None and (native_latest is None or aggregate_latest > native_latest))
        if use_aggregate:
            forecast[tf] = aggregated[["Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar"]].copy()
            derived_audit[tf] = {
                "mode": "FORECAST_ONLY_RESAMPLED_FROM_15M",
                "source_timeframe": "15M",
                "bars": int(len(aggregated)),
                "partial_or_gap_bars": int(aggregated["IsPartialBar"].sum()),
                "source_rows_used": int(len(source15)),
                "native_source_last_timestamp": _local_iso(native_latest),
                "derived_source_last_timestamp": _local_iso(aggregate_latest),
                "selection_reason": "DERIVED_FRAME_IS_FRESHER_THAN_NATIVE_OR_NATIVE_MISSING",
                "canonical_structure_mutated": False,
            }
        else:
            # Preserve native source and still expose that a finer-source alternative
            # was considered but rejected as older/equal-time evidence.
            derived_audit[tf] = {
                "mode": "NATIVE_INTRADAY_FRAME_PREFERRED",
                "source_timeframe": tf,
                "bars": int(len(native_tf)),
                "native_source_last_timestamp": _local_iso(native_latest),
                "derived_source_last_timestamp": _local_iso(aggregate_latest),
                "selection_reason": "NATIVE_FRAME_IS_FRESHER_OR_EQUIVALENT; DO_NOT_OVERWRITE_WITH_STALE_15M_DERIVATION",
                "canonical_structure_mutated": False,
            }

    # Period-to-date W/M contexts are explicitly derived from completed daily OHLC
    # when uploaded native W/M files end at the previous completed period.
    if not source1d.empty:
        for tf in ("1W", "1M"):
            agg = _daily_aggregate(source1d, cutoff, tf)
            if agg.empty:
                continue
            historical = native.get(tf, pd.DataFrame())
            latest_native = _as_dt(historical["Timestamp"].iloc[-1]) if not historical.empty else None
            latest_aggregate = _as_dt(agg["Timestamp"].iloc[-1])
            if latest_aggregate and (latest_native is None or latest_aggregate > latest_native):
                keep = [c for c in ("Timestamp", "Open", "High", "Low", "Close", "Volume", "IsPartialBar") if c in agg.columns]
                # Avoid dtype-inference warnings when there is no native W/M
                # history to concatenate; the partial period row is still kept.
                if historical.empty:
                    forecast[tf] = agg[keep].copy().reset_index(drop=True)
                else:
                    forecast[tf] = pd.concat([historical.copy(), agg[keep]], ignore_index=True).sort_values("Timestamp").drop_duplicates("Timestamp", keep="last").reset_index(drop=True)
                derived_audit[tf] = {
                    "mode": f"FORECAST_ONLY_PARTIAL_{tf}_AGGREGATED_FROM_1D",
                    "source_timeframe": "1D",
                    "current_period_bar_count": int(agg.iloc[0].get("UnderlyingDailyBarCount") or 0),
                    "partial_bar_timestamp": str(agg.iloc[0]["Timestamp"]),
                    "canonical_structure_mutated": False,
                }

    # A separate forecast cutoff gate, defensively applied after every transform.
    cutoff_ts = pd.Timestamp(cutoff).tz_convert("UTC")
    for tf, df in list(forecast.items()):
        z = df.copy()
        z["_ts"] = pd.to_datetime(z["Timestamp"], errors="coerce", utc=True, format="mixed")
        z = z.loc[z["_ts"].notna() & (z["_ts"] <= cutoff_ts)].drop(columns=["_ts"])
        forecast[tf] = z.sort_values("Timestamp").drop_duplicates("Timestamp", keep="last").reset_index(drop=True)
    derived_audit["global_cutoff_policy"] = {
        "analysis_cutoff": _local_iso(cutoff),
        "future_rows_admitted": 0,
        "forecast_only_transforms_are_separate_from_canonical_frames": True,
    }
    return forecast, derived_audit


def _atr_proxy(frame: pd.DataFrame) -> float | None:
    if frame.empty:
        return None
    x = frame.copy()
    for c in ("High", "Low", "Close"):
        x[c] = pd.to_numeric(x[c], errors="coerce")
    prev = x["Close"].shift(1)
    tr = pd.concat([(x["High"] - x["Low"]).abs(), (x["High"] - prev).abs(), (x["Low"] - prev).abs()], axis=1).max(axis=1)
    # Robust scale from completed bars; omit trailing rows marked partial.
    partial = x.get("IsPartialBar", pd.Series(False, index=x.index)).fillna(False).astype(bool)
    vals = tr.loc[~partial].dropna().tail(14)
    if vals.empty:
        vals = tr.dropna().tail(14)
    if vals.empty:
        return None
    return float(vals.median())


def _refine_current_extreme(timeframe: str, direction: str, start: Mapping[str, Any],
                            forecast_frames: Mapping[str, pd.DataFrame], cutoff: datetime,
                            fallback: Mapping[str, Any],
                            source_frame_hashes: Mapping[str, str] | None = None) -> dict[str, Any]:
    start_ts = _parse_ts(start.get("timestamp"))
    start_price = _num(start.get("price"))
    if start_ts is None or start_price is None:
        return dict(fallback)
    # Use the finest admissible child frame that reaches the timeframe's own as-of
    # boundary. Never refine a later native 1H/3H current leg using an older 15M file.
    source_candidates = {
        "1M": ("1D",), "1W": ("1D",), "1D": ("1D",),
        "3H": ("1H", "15M", "3H"), "1H": ("15M", "1H"), "15M": ("15M",),
    }.get(timeframe, (timeframe,))
    frame = None
    source_tf = None
    cutoff_utc = pd.Timestamp(cutoff).tz_convert("UTC")
    for candidate_tf in source_candidates:
        candidate_frame = forecast_frames.get(candidate_tf)
        if not isinstance(candidate_frame, pd.DataFrame) or candidate_frame.empty:
            continue
        candidate_latest = _parse_ts(candidate_frame.iloc[-1]["Timestamp"])
        # If this child series ends earlier than the parent timeframe's latest
        # admitted observation, try another source that may be better aligned.
        if candidate_latest is not None and pd.Timestamp(candidate_latest).tz_convert("UTC") >= cutoff_utc:
            frame = candidate_frame
            source_tf = candidate_tf
            break
    if frame is None:
        # Retain the closest available frame only as an explicit fallback; caller's
        # source-staleness audit will prevent it being described as current evidence.
        for candidate_tf in source_candidates:
            candidate_frame = forecast_frames.get(candidate_tf)
            if isinstance(candidate_frame, pd.DataFrame) and not candidate_frame.empty:
                if frame is None or _parse_ts(candidate_frame.iloc[-1]["Timestamp"]) > _parse_ts(frame.iloc[-1]["Timestamp"]):
                    frame = candidate_frame
                    source_tf = candidate_tf
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return dict(fallback)
    x = frame.copy()
    x["_ts"] = pd.to_datetime(x["Timestamp"], errors="coerce", utc=True)
    lo = pd.Timestamp(start_ts).tz_convert("UTC")
    hi = pd.Timestamp(cutoff).tz_convert("UTC")
    # OHLC cannot establish the order of HIGH and LOW inside the pivot's own bar.
    # The start pivot's bar must therefore be excluded from endpoint refinement;
    # only strictly later source bars may contribute the developing extreme.
    x = x.loc[x["_ts"].notna() & (x["_ts"] > lo) & (x["_ts"] <= hi)].copy()
    if x.empty:
        return dict(fallback)
    if direction == "UP":
        price_field = "High"
        i = x[price_field].astype(float).idxmax()
        price = float(x.loc[i, price_field])
        if price < start_price:
            return dict(fallback)
    elif direction == "DOWN":
        price_field = "Low"
        i = x[price_field].astype(float).idxmin()
        price = float(x.loc[i, price_field])
        if price > start_price:
            return dict(fallback)
    else:
        return dict(fallback)
    # The endpoint is an observed OHLC extreme, not a confirmed SDE pivot.
    # Bind it to the exact normalized source-frame row and frame digest; do not
    # fabricate a pivot_id or silently promote this observation into the SDE pivot ledger.
    try:
        source_bar_index = int(frame.index.get_loc(i))
    except (TypeError, ValueError):
        return dict(fallback)
    source_frame_sha256 = (source_frame_hashes or {}).get(source_tf)
    source_observation_id = None
    if isinstance(source_frame_sha256, str) and len(source_frame_sha256) == 64:
        source_observation_id = (
            f"OHLC-EXTREME-{source_tf}-{source_bar_index}-{price_field.upper()}-"
            f"{source_frame_sha256[:16]}"
        )
    result = {
        "price": price,
        "timestamp": str(x.loc[i, "Timestamp"]),
        "type": "HIGH_CANDIDATE" if direction == "UP" else "LOW_CANDIDATE",
        "source_timeframe": source_tf,
        "source_semantics": "OBSERVED_OHLC_EXTREME_ON_BAR_STRICTLY_AFTER_START_PIVOT_BAR",
        "source_bar_index": source_bar_index,
        "source_price_field": price_field,
        "source_frame_sha256": source_frame_sha256,
        "source_observation_id": source_observation_id,
        "endpoint_identity_type": "OHLC_EXTREME_OBSERVATION_NOT_CONFIRMED_SDE_PIVOT",
        "pivot_id": None,
        "certified": False,
    }
    # On a native same-timeframe frame, expose the row index in the same index
    # namespace used by the SDE ledger. For a child-frame refinement, retain only
    # source_bar_index so it cannot be mistaken for a parent-frame pivot index.
    if source_tf == timeframe:
        result["index"] = source_bar_index
    return result


def _current_candidate(tf: str, ledger: Mapping[str, Any], forecast_frames: Mapping[str, pd.DataFrame], cutoff: datetime,
                       source_frame_hashes: Mapping[str, str] | None = None) -> dict[str, Any] | None:
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    devs = ledger.get("developing_waves") if isinstance(ledger.get("developing_waves"), Mapping) else {}
    frame = forecast_frames.get(tf, pd.DataFrame())
    last_close = _num(frame.iloc[-1].get("Close")) if isinstance(frame, pd.DataFrame) and not frame.empty else None
    latest_stamp = str(frame.iloc[-1].get("Timestamp")) if isinstance(frame, pd.DataFrame) and not frame.empty else None

    # Do not always prefer L2: it can leave the displayed current leg anchored to
    # a much older pivot while a fresher L1 swing is already visible.
    # This is only a candidate-selection policy, not a structural degree assignment.
    degree_preference = {"L2": 4, "L3": 3, "L4": 2, "L1": 1}
    # A live leg is identified by its most recent observed endpoint, not merely
    # its start time. Sorting on start time made an old, long-running leg win over
    # later completed/developing swings at the immutable cutoff.
    options: list[tuple[datetime, datetime, int, str, dict[str, Any]]] = []
    malformed_options: list[tuple[datetime, datetime, int, str, dict[str, Any]]] = []
    for degree in ("L1", "L2", "L3", "L4"):
        rows = devs.get(degree) if isinstance(devs.get(degree), list) else []
        for dev in rows:
            start = dev.get("start") if isinstance(dev.get("start"), Mapping) else {}
            extreme = dev.get("current_extreme") if isinstance(dev.get("current_extreme"), Mapping) else dev.get("end") if isinstance(dev.get("end"), Mapping) else {}
            start_ts = _parse_ts(start.get("timestamp"))
            extreme_ts = _parse_ts(extreme.get("timestamp"))
            if start_ts is not None and extreme_ts is not None and extreme_ts <= cutoff:
                candidate_row = (extreme_ts, start_ts, degree_preference.get(degree, 0), degree, dict(dev))
                if start_ts < extreme_ts:
                    options.append(candidate_row)
                else:
                    # Do not silently discard a malformed latest/developing
                    # candidate. If no valid developing sequence can be selected,
                    # surface its geometry error rather than falling back to an
                    # older completed swing as if the ledger were clean.
                    malformed_options.append(candidate_row)
    if options:
        _extreme_ts, _start_ts, _preference, preferred_level, development = max(options, key=lambda row: (row[0], row[1], row[2]))
    elif malformed_options:
        _extreme_ts, _start_ts, _preference, preferred_level, development = max(malformed_options, key=lambda row: (row[0], row[1], row[2]))
    else:
        # If the SDE ledger has no developing leg, select the newest completed
        # wave across every SDE-local level rather than taking the first nonempty
        # level. SDE levels are candidate scales, not certified Neely degrees.
        completed_options = []
        for degree in ("L1", "L2", "L3", "L4"):
            level = levels.get(degree) if isinstance(levels.get(degree), Mapping) else {}
            mono = level.get("monowaves") if isinstance(level.get("monowaves"), list) else []
            for wave in mono:
                if not isinstance(wave, Mapping) or str(wave.get("direction") or "").upper() not in {"UP", "DOWN"}:
                    continue
                a = wave.get("start") if isinstance(wave.get("start"), Mapping) else {}
                b = wave.get("end") if isinstance(wave.get("end"), Mapping) else {}
                start_ts, end_ts = _parse_ts(a.get("timestamp")), _parse_ts(b.get("timestamp"))
                if start_ts is not None and end_ts is not None and start_ts < end_ts <= cutoff:
                    completed_options.append((end_ts, start_ts, degree_preference.get(degree, 0), degree, dict(wave)))
        if completed_options:
            _end_ts, _start_ts, _pref, preferred_level, wave = max(completed_options, key=lambda row: (row[0], row[1], row[2]))
            development = {
                "state": "NO_DEVELOPING_PIVOT__LATEST_COMPLETED_MONOWAVE_ONLY",
                "direction": wave.get("direction"), "start": deepcopy(wave.get("start") or {}),
                "current_extreme": deepcopy(wave.get("end") or {}), "certified": False,
            }
        else:
            preferred_level, development = None, None
    if not development or preferred_level is None:
        return None
    direction = str(development.get("direction") or "").upper()
    if direction not in {"UP", "DOWN"}:
        return None
    start = dict(development.get("start") or {})
    fallback_extreme = dict(development.get("current_extreme") or development.get("end") or {})
    extreme = _refine_current_extreme(tf, direction, start, forecast_frames, cutoff, fallback_extreme,
                                      source_frame_hashes=source_frame_hashes)
    price = _num(extreme.get("price"))
    start_price = _num(start.get("price"))
    start_ts_checked = _parse_ts(start.get("timestamp"))
    extreme_ts_checked = _parse_ts(extreme.get("timestamp"))
    frame_asof = _parse_ts(frame.iloc[-1].get("Timestamp")) if isinstance(frame, pd.DataFrame) and not frame.empty else None
    if price is None or start_price is None:
        return {"timeframe": tf, "_candidate_geometry_error": "MISSING_OR_NONNUMERIC_PIVOT_PRICE",
                "candidate_start": start, "candidate_extreme": extreme, "degree_candidate": preferred_level}
    if start_ts_checked is None or extreme_ts_checked is None:
        return {"timeframe": tf, "_candidate_geometry_error": "MISSING_OR_INVALID_PIVOT_TIMESTAMP",
                "candidate_start": start, "candidate_extreme": extreme, "degree_candidate": preferred_level}
    if extreme_ts_checked <= start_ts_checked:
        return {"timeframe": tf, "_candidate_geometry_error": "NONINCREASING_PIVOT_TIMESTAMPS",
                "candidate_start": start, "candidate_extreme": extreme, "degree_candidate": preferred_level,
                "start_timestamp": start.get("timestamp"), "extreme_timestamp": extreme.get("timestamp")}
    if frame_asof is None or extreme_ts_checked > frame_asof:
        return {"timeframe": tf, "_candidate_geometry_error": "PIVOT_AFTER_TIMEFRAME_LAST_ADMITTED_BAR",
                "candidate_start": start, "candidate_extreme": extreme, "degree_candidate": preferred_level,
                "timeframe_last_admitted_bar": _local_iso(frame_asof), "extreme_timestamp": extreme.get("timestamp")}
    if extreme_ts_checked > cutoff:
        return {"timeframe": tf, "_candidate_geometry_error": "PIVOT_AFTER_IMMUTABLE_TIMEFRAME_CUTOFF",
                "candidate_start": start, "candidate_extreme": extreme, "degree_candidate": preferred_level}
    if direction == "UP" and price < start_price or direction == "DOWN" and price > start_price:
        return {"timeframe": tf, "_candidate_geometry_error": "PIVOT_DIRECTION_PRICE_CONFLICT",
                "candidate_start": start, "candidate_extreme": extreme, "degree_candidate": preferred_level,
                "direction": direction, "start_price": start_price, "extreme_price": price}
    active_levels = levels.get(preferred_level) if isinstance(levels.get(preferred_level), Mapping) else {}
    leg_size = abs(price - start_price)
    pullback = None
    if leg_size > 0 and last_close is not None:
        pullback = max(0.0, (price - last_close) / leg_size) if direction == "UP" else max(0.0, (last_close - price) / leg_size)
    extreme_ts = _parse_ts(extreme.get("timestamp"))
    cutoff_age_minutes = (cutoff - extreme_ts).total_seconds() / 60.0 if extreme_ts else None
    return {
        "timeframe": tf,
        "degree_candidate": preferred_level,
        "degree_selection_policy": "LATEST_ADMITTED_ENDPOINT_THEN_START_TIMESTAMP_ACROSS_L1_L4; COARSER_SDE_SCALE_ONLY_BREAKS_EXACT_TIMESTAMP_TIES; NEELY_DEGREE_UNASSIGNED",
        "state": str(development.get("state") or "DEVELOPING_MONOWAVE_CANDIDATE"),
        "direction": direction,
        "start": {**start, "price": start_price},
        "current_extreme": {**extreme, "price": price},
        "last_close": last_close,
        "latest_observed_bar": latest_stamp,
        "historical_level_monowave_count": int(len((active_levels.get("monowaves") or []))),
        "leg_size": round(leg_size, 4),
        "close_retracement_since_extreme_ratio": round(pullback, 6) if pullback is not None else None,
        "extreme_age_minutes_at_timeframe_cutoff": round(cutoff_age_minutes, 2) if cutoff_age_minutes is not None else None,
        "extreme_recency_status": "LATEST_OBSERVED_EXTREME" if extreme_ts and extreme_ts >= cutoff - timedelta(minutes=NOMINAL_MINUTES.get(tf, 1440) * 2) else "EXTREME_PRECEDES_CURRENT_TIMEFRAME_WINDOW",
        "source_freshness": "CUTOFF_BOUNDED_FORECAST_SNAPSHOT",
        "source_frame_sha256": ledger.get("source_frame_sha256"),
        "source_sde_ledger_sha256": ledger.get("ledger_sha256"),
        "start_pivot_id": start.get("pivot_id"),
        "start_pivot_bar_index": start.get("index"),
        "current_extreme_source_observation_id": extreme.get("source_observation_id"),
        "certified_wave_label": None,
    }


def _historical_distribution(ledger: Mapping[str, Any], timeframe: str, degree: str,
                             direction: str, before: datetime) -> dict[str, Any]:
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    l = levels.get(degree) if isinstance(levels.get(degree), Mapping) else {}
    rows = l.get("monowaves") if isinstance(l.get("monowaves"), list) else []
    usable = []
    for raw in rows:
        if not isinstance(raw, Mapping) or str(raw.get("direction") or "").upper() != direction:
            continue
        end_ts = _parse_ts((raw.get("end") or {}).get("timestamp"))
        mag, bars = _num(raw.get("abs_change")), _num(raw.get("bars"))
        if not end_ts or end_ts >= before or mag is None or mag <= 0 or bars is None or bars < 1:
            continue
        if str(raw.get("confirmation_state") or "").upper() not in {"CONFIRMED", "EMERGING"}:
            continue
        usable.append({"magnitude": float(mag), "bars": float(bars), "end_timestamp": _local_iso(end_ts),
                       "wave_id": raw.get("id"), "confidence": _num(raw.get("confidence"))})
    # Keep the recent empirical sample in chronological order to reduce regime-mix.
    usable = usable[-32:]
    mags = [x["magnitude"] for x in usable]
    durations = [x["bars"] for x in usable]
    return {
        "timeframe": timeframe, "degree": degree, "direction": direction,
        "sample_count": len(usable), "sample_source": "SDE_COMPLETED_MONOWAVES_BEFORE_CURRENT_LEG_START",
        "magnitude_quantiles": {"q25": _q(mags, .25), "median": _q(mags, .50), "q75": _q(mags, .75)},
        "duration_bar_quantiles": {"q25": _q(durations, .25), "median": _q(durations, .50), "q75": _q(durations, .75)},
        "sample_wave_ids": [x["wave_id"] for x in usable],
        "calibration_status": "DESCRIPTIVE_HISTORICAL_DISTRIBUTION_NOT_OUTCOME_CALIBRATED",
    }


def _same_wave_endpoint(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    le, rs = left.get("end") or {}, right.get("start") or {}
    lt, rt = _parse_ts(le.get("timestamp")), _parse_ts(rs.get("timestamp"))
    lp, rp = _num(le.get("price")), _num(rs.get("price"))
    return bool(lt and rt and lp is not None and rp is not None and lt == rt and abs(lp-rp) <= max(0.05, abs(lp)*1e-5))


def _ch3_rule_signature(waves: Sequence[Mapping[str, Any]], ch3: Any) -> dict[str, Any] | None:
    if len(waves) < 4:
        return None
    mags = [_num(w.get("abs_change")) for w in waves[:4]]
    dirs = [str(w.get("direction") or "").upper() for w in waves[:4]]
    if any(m is None or m <= 0 for m in mags) or any(d not in {"UP", "DOWN"} for d in dirs):
        return None
    if any(dirs[i] == dirs[i+1] for i in range(3)):
        return None
    r21 = float(mags[2]) / float(mags[1])
    r01 = float(mags[0]) / float(mags[1])
    r32 = float(mags[3]) / float(mags[2])
    rule_id, rule_name = ch3.classify_rule(r21)
    cond = ch3.condition_for(rule_id, r01) if rule_id else None
    cat = None
    if rule_id == 4:
        cat = "i" if 1.0 <= r32 < 1.618 else "ii" if 1.618 <= r32 <= 2.618 else "iii" if r32 > 2.618 else None
    return {"rule_identifier": f"R{rule_id}" if rule_id else None, "rule_name": rule_name,
            "condition_identifier": cond, "rule4_category_identifier": cat,
            "ratios": {"M2_over_M1": r21, "M0_over_M1": r01, "M3_over_M2": r32}}


def _chapter3_conditional_distribution(ledger: Mapping[str, Any], timeframe: str, degree: str,
                                      direction: str, branch_semantics: str, before: datetime,
                                      current_rule: Mapping[str, Any]) -> dict[str, Any]:
    """Build a Chapter-3-conditioned empirical follow-on distribution with explicit backoff.

    Backoff order:
      1. Exact R/condition/(R4 category), same timeframe and SDE-local degree.
      2. If fewer than three independent matches, same-timeframe exact rule context
         pooled across SDE-local levels after normalizing magnitudes to the live level's
         median monowave size. Duplicate physical episodes are de-duplicated.
      3. The caller may use a separately tagged generic same-degree direction model.

    This is a source-context-conditioned empirical model, not a deterministic
    Chapter 3 target equation. SDE L1-L4 are local segmentation scales, not Neely degrees.
    """
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    ch3 = _load_module("neowave_ch3_conditional_matching_engine", _CH3_PATH)
    target_idx = 4 if branch_semantics == "CURRENT_LEG_CONTINUATION" else 5
    current_level = levels.get(degree) if isinstance(levels.get(degree), Mapping) else {}
    current_rows = current_level.get("monowaves") if isinstance(current_level.get("monowaves"), list) else []
    current_scale_values = [
        _num(w.get("abs_change")) for w in current_rows
        if isinstance(w, Mapping) and _num(w.get("abs_change")) is not None and _num(w.get("abs_change")) > 0
        and (_parse_ts((w.get("end") or {}).get("timestamp")) or datetime.max.replace(tzinfo=timezone.utc)) < before
        and str(w.get("confirmation_state") or "").upper() in {"CONFIRMED", "EMERGING"}
    ]
    current_scale = float(np.median(current_scale_values[-32:])) if current_scale_values else None

    # Collect only strictly pre-forecast monowaves. Do not use the currently active
    # leg or any future monowave as an analogue, even if its timestamps meet at a pivot.
    rows_by_degree: dict[str, list[dict[str, Any]]] = {}
    for sample_degree, level in levels.items():
        if not isinstance(level, Mapping):
            continue
        raw_rows = level.get("monowaves") if isinstance(level.get("monowaves"), list) else []
        rows = []
        for raw in raw_rows:
            if not isinstance(raw, Mapping):
                continue
            st = _parse_ts((raw.get("start") or {}).get("timestamp"))
            en = _parse_ts((raw.get("end") or {}).get("timestamp"))
            mag, bars = _num(raw.get("abs_change")), _num(raw.get("bars"))
            d = str(raw.get("direction") or "").upper()
            if not st or not en or en <= st or en >= before or mag is None or mag <= 0 or bars is None or bars < 1 or d not in {"UP", "DOWN"}:
                continue
            if str(raw.get("confirmation_state") or "").upper() not in {"CONFIRMED", "EMERGING"}:
                continue
            row = dict(raw)
            row["_source_degree"] = str(sample_degree)
            rows.append(row)
        rows.sort(key=lambda w: _parse_ts((w.get("start") or {}).get("timestamp")) or datetime.min.replace(tzinfo=timezone.utc))
        rows_by_degree[str(sample_degree)] = rows

    def collect(sample_degrees: Sequence[str], *, normalize_cross_degree: bool) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        seen_episode_keys: set[tuple[Any, ...]] = set()
        for sample_degree in sample_degrees:
            rows = rows_by_degree.get(str(sample_degree), [])
            source_scale_values = [
                _num(w.get("abs_change")) for w in rows
                if _num(w.get("abs_change")) is not None and _num(w.get("abs_change")) > 0
            ]
            source_scale = float(np.median(source_scale_values[-32:])) if source_scale_values else None
            scale_factor = 1.0
            if normalize_cross_degree and str(sample_degree) != str(degree):
                if current_scale is None or source_scale is None or source_scale <= 0:
                    continue
                scale_factor = current_scale / source_scale
            for i in range(0, len(rows)-5):
                win = rows[i:i+6]
                if not all(_same_wave_endpoint(win[j], win[j+1]) for j in range(5)):
                    continue
                dirs = [str(w.get("direction") or "").upper() for w in win]
                if any(dirs[j] == dirs[j+1] for j in range(5)):
                    continue
                signature = _ch3_rule_signature(win[:4], ch3)
                if not signature:
                    continue
                if signature.get("rule_identifier") != current_rule.get("rule_identifier") or signature.get("condition_identifier") != current_rule.get("condition_identifier"):
                    continue
                if signature.get("rule_identifier") == "R4" and signature.get("rule4_category_identifier") != current_rule.get("rule4_category_identifier"):
                    continue
                target_wave = win[target_idx]
                if str(target_wave.get("direction") or "").upper() != direction:
                    continue
                target_end = _parse_ts((target_wave.get("end") or {}).get("timestamp"))
                target_start = _parse_ts((target_wave.get("start") or {}).get("timestamp"))
                mag, bars = _num(target_wave.get("abs_change")), _num(target_wave.get("bars"))
                if not target_end or target_end >= before or not target_start or target_start >= before or mag is None or mag <= 0 or bars is None or bars < 1:
                    continue
                episode_key = tuple(
                    (str(_parse_ts((w.get("start") or {}).get("timestamp"))),
                     str(_parse_ts((w.get("end") or {}).get("timestamp"))),
                     round(_num((w.get("start") or {}).get("price")) or 0, 2),
                     round(_num((w.get("end") or {}).get("price")) or 0, 2))
                    for w in win
                )
                if episode_key in seen_episode_keys:
                    continue
                seen_episode_keys.add(episode_key)
                scaled_mag = float(mag) * scale_factor
                matches.append({"context_wave_ids": [w.get("id") for w in win[:4]],
                    "continuation_analogue_id": win[4].get("id"), "next_monowave_analogue_id": win[5].get("id"),
                    "selected_target_wave_id": target_wave.get("id"), "source_sde_degree": sample_degree,
                    "target_direction": direction, "observed_target_magnitude": float(mag),
                    "target_magnitude": scaled_mag, "magnitude_scale_factor": scale_factor,
                    "target_bars": float(bars), "matched_rule_identifier": signature.get("rule_identifier"),
                    "matched_condition_identifier": signature.get("condition_identifier"),
                    "matched_rule4_category_identifier": signature.get("rule4_category_identifier"),
                    "episode_start_timestamp": _local_iso(_parse_ts((win[0].get("start") or {}).get("timestamp"))),
                    "episode_end_timestamp": _local_iso(_parse_ts((win[-1].get("end") or {}).get("timestamp")))})
        matches.sort(key=lambda m: (m.get("episode_end_timestamp") or "", m.get("selected_target_wave_id") or ""))
        return matches[-64:]

    same_degree_matches = collect([str(degree)], normalize_cross_degree=False)
    if len(same_degree_matches) >= 3:
        chosen_matches = same_degree_matches
        selected_method = "SAME_TIMEFRAME_SAME_SDE_LEVEL_EXACT_CH3_CONDITION"
        selection_status = "RULE_CONDITION_MATCHED_SAME_DEGREE"
    else:
        all_degrees = [str(k) for k in levels.keys() if isinstance(levels.get(k), Mapping)]
        pooled = collect(all_degrees, normalize_cross_degree=True)
        if len(pooled) >= 3:
            chosen_matches = pooled
            selected_method = "SAME_TIMEFRAME_CROSS_SDE_LEVEL_EXACT_CH3_CONDITION_SCALE_NORMALIZED"
            selection_status = "RULE_CONDITION_MATCHED_CROSS_DEGREE_BACKOFF"
        else:
            chosen_matches = same_degree_matches
            selected_method = "INSUFFICIENT_RULE_CONDITION_MATCHES"
            selection_status = "BELOW_MINIMUM_MATCH_COUNT_GENERIC_FALLBACK_REQUIRED"

    target_mags = [float(x["target_magnitude"]) for x in chosen_matches]
    target_bars = [float(x["target_bars"]) for x in chosen_matches]
    count = len(chosen_matches)
    return {"timeframe": timeframe, "degree": degree, "direction": direction, "branch_semantics": branch_semantics,
        "sample_count": count, "same_degree_exact_sample_count": len(same_degree_matches),
        "sample_source": selected_method,
        "selection_status": selection_status,
        "matched_context": {k: current_rule.get(k) for k in ("rule_identifier", "condition_identifier", "rule4_category_identifier")},
        "magnitude_quantiles": {"q25": _q(target_mags, .25), "median": _q(target_mags, .5), "q75": _q(target_mags, .75)},
        "duration_bar_quantiles": {"q25": _q(target_bars, .25), "median": _q(target_bars, .5), "q75": _q(target_bars, .75)},
        "matched_sample_ids": chosen_matches, "calibration_status": "SHORT_RULE_CONDITIONED_HISTORICAL_SAMPLE_NOT_CALIBRATED",
        "selection_policy": "SAME_DEGREE_EXACT_CH3_MATCH_THEN_CROSS_SDE_LEVEL_SCALE_NORMALIZED_EXACT_CH3_MATCH_IF_N_GE_3; ELSE_GENERIC_FALLBACK",
        "target_scale_policy": {"current_degree_median_monowave_magnitude": current_scale,
            "cross_degree_scaling": "OBSERVED_TARGET_MAGNITUDE / SOURCE_LEVEL_MEDIAN_MAGNITUDE * CURRENT_LEVEL_MEDIAN_MAGNITUDE",
            "sde_degree_semantics": "LOCAL_SEGMENTATION_SCALE_NOT_NEOWAVE_DEGREE"},
        "deterministic_source_target_equation": "NOT_ENCODED_IN_CHAPTER_3_CORPUS; EMPIRICAL_CONDITIONAL_OUTCOME_MODEL"}


def _chapter3_identifier(ledger: Mapping[str, Any], degree: str, before: datetime) -> dict[str, Any]:
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    l = levels.get(degree) if isinstance(levels.get(degree), Mapping) else {}
    rows = l.get("monowaves") if isinstance(l.get("monowaves"), list) else []
    completed = []
    for raw in rows:
        if not isinstance(raw, Mapping):
            continue
        end_ts = _parse_ts((raw.get("end") or {}).get("timestamp"))
        start_ts = _parse_ts((raw.get("start") or {}).get("timestamp"))
        mag = _num(raw.get("abs_change"))
        if end_ts and start_ts and start_ts < end_ts <= before and mag is not None and mag > 0 and str(raw.get("direction") or "").upper() in {"UP", "DOWN"}:
            completed.append(dict(raw))
    completed.sort(key=lambda w: _parse_ts((w.get("end") or {}).get("timestamp")) or datetime.min.replace(tzinfo=timezone.utc))
    if len(completed) < 4:
        return {"status": "UNTESTABLE_INSUFFICIENT_FOUR_MONOWAVE_OPERANDS", "required_monowaves": 4,
                "available_monowaves": len(completed), "source_chapter": "CHAPTER_3_R1_R7_RULE_IDENTIFICATION",
                "forecast_blocked": False}
    # SDE candidate ledgers may contain a broken suffix while an older connected
    # sequence is still valid. Search backward for the latest complete connected,
    # alternating M0-M3 context; disclose how far back it lies.
    chosen = None
    invalid_suffix_windows = []
    for idx in range(len(completed)-4, -1, -1):
        win = completed[idx:idx+4]
        ids = [w.get("id") for w in win]
        connected = all(_same_wave_endpoint(win[j], win[j+1]) for j in range(3))
        directions = [str(w.get("direction") or "").upper() for w in win]
        alternating = all(directions[j] in {"UP", "DOWN"} and directions[j] != directions[j+1] for j in range(3))
        if connected and alternating:
            chosen = (idx, win)
            break
        invalid_suffix_windows.append({"wave_ids": ids, "connected": connected, "alternating": alternating, "directions": directions})
    if chosen is None:
        return {"status": "UNTESTABLE_NO_CONNECTED_ALTERNATING_CH3_CONTEXT", "required_monowaves": 4,
                "available_monowaves": len(completed), "latest_windows_rejected": invalid_suffix_windows[-8:],
                "forecast_blocked": False}
    idx, context_waves = chosen
    m0, m1, m2, m3 = context_waves
    a0, a1, a2, a3 = [_num(w.get("abs_change")) for w in (m0, m1, m2, m3)]
    if not all(v is not None and v > 0 for v in (a0, a1, a2, a3)):
        return {"status": "UNTESTABLE_ZERO_OR_MISSING_OPERAND", "forecast_blocked": False}
    # The book-derived CH3 engine is the authority for R1-R7 and Condition IDs.
    ch3 = _load_module("neowave_ch3_pa20_recursive", _CH3_PATH)
    r21 = float(a2) / float(a1)
    r01 = float(a0) / float(a1)
    r32 = float(a3) / float(a2)
    rule_id, rule_name = ch3.classify_rule(r21)
    condition = ch3.condition_for(rule_id, r01) if rule_id else None
    category = None
    if rule_id == 4:
        category = "i" if 1.0 <= r32 < 1.618 else "ii" if 1.618 <= r32 <= 2.618 else "iii" if r32 > 2.618 else None
    return {
        "status": "IDENTIFIED_MEASUREMENT_ONLY" if rule_id else "UNTESTABLE_RULE_IDENTIFIER",
        "operands": {
            "M0": {"id": m0.get("id"), "direction": m0.get("direction"), "abs_change": a0},
            "M1": {"id": m1.get("id"), "direction": m1.get("direction"), "abs_change": a1},
            "M2": {"id": m2.get("id"), "direction": m2.get("direction"), "abs_change": a2},
            "M3": {"id": m3.get("id"), "direction": m3.get("direction"), "abs_change": a3},
        },
        "context_window_index": idx, "completed_waves_available": len(completed),
        "skipped_invalid_latest_windows": invalid_suffix_windows[-8:],
        "context_window_end": (m3.get("end") or {}).get("timestamp"),
        "ratios": {"M2_over_M1": round(r21, 8), "M0_over_M1": round(r01, 8), "M3_over_M2": round(r32, 8)},
        "rule_identifier": f"R{rule_id}" if rule_id else None,
        "rule_name": rule_name,
        "condition_identifier": condition,
        "rule4_category_identifier": category,
        "source_chapter": "CHAPTER_3_R1_R7_RULE_IDENTIFICATION",
        "source_rule_engine": getattr(ch3, "ENGINE_VERSION", "CH3-PA-2.0"),
        "source_rule_pdf_sha256": ((getattr(ch3, "SOURCE_AUTHORITY", {}) or {}).get("pdf_sha256")),
        "semantic_boundary": "MEASURED_RULE_CONDITION_AND_R4_CATEGORY_ONLY; STRUCTURE_LABEL_TRANSFORM_AND_PATTERN_CONTEXT_ARE_SEPARATE_CANDIDATE_STAGES; NOT_A_CANONICAL_LABEL_OR_DETERMINISTIC_PRICE_TARGET",
        "forecast_blocked": False,
    }


def _period_close_fallback(cutoff: datetime, timeframe: str, low_bars: int, high_bars: int,
                           median_bars: int) -> dict[str, Any] | None:
    """Lower-fidelity W/M period-close estimate when future official holidays are unknown.

    This never pretends to be an exchange-session-certified ETA. Weekly estimates use
    Fridays; monthly estimates use each month's last weekday. If the official holiday
    calendar is not available for a projected year, the result remains useful as a
    rough period window but is explicitly marked holiday-unverified.
    """
    from datetime import date
    import calendar as _calendar
    local = pd.Timestamp(cutoff).tz_convert("Asia/Kolkata")
    tf = timeframe.upper()
    if tf not in {"1W", "1M"}:
        return None
    low_n, high_n = max(1, int(low_bars)), max(1, int(high_bars))
    med_n = max(low_n, min(high_n, int(median_bars)))
    def closes(n: int) -> list[pd.Timestamp]:
        out: list[pd.Timestamp] = []
        cursor = local.date() + timedelta(days=1)
        for _ in range(0, 366 * 15):
            if tf == "1W":
                # Friday is the calendar close proxy; do not skip unverified holidays.
                if cursor.weekday() == 4:
                    out.append(pd.Timestamp(datetime.combine(cursor, datetime.strptime("15:30", "%H:%M").time()), tz="Asia/Kolkata"))
            else:
                last_day = _calendar.monthrange(cursor.year, cursor.month)[1]
                if cursor.day == last_day:
                    day = cursor
                    while day.weekday() >= 5:
                        day -= timedelta(days=1)
                    out.append(pd.Timestamp(datetime.combine(day, datetime.strptime("15:30", "%H:%M").time()), tz="Asia/Kolkata"))
            if len(out) >= n:
                return out
            cursor += timedelta(days=1)
        return out
    lo, mid, hi = closes(high_n), closes(med_n), closes(high_n)
    if len(lo) < high_n or len(mid) < med_n:
        return None
    low_rows = closes(low_n)
    high_rows = closes(high_n)
    mid_rows = closes(med_n)
    if len(low_rows) < low_n or len(high_rows) < high_n or len(mid_rows) < med_n:
        return None
    return {
        "status": "PERIOD_CLOSE_ESTIMATE_HOLIDAY_UNVERIFIED",
        "start": low_rows[low_n - 1].isoformat(),
        "midpoint": mid_rows[med_n - 1].isoformat(),
        "end": high_rows[high_n - 1].isoformat(),
        "calendar_metadata": {
            "calendar": "WEEKDAY_PERIOD_CLOSE_APPROXIMATION",
            "holiday_verification": "NOT_AVAILABLE_FOR_ALL_FORECAST_YEARS",
            "timeframe": tf,
            "semantics": "WEEKLY_FRIDAY_CLOSE_OR_MONTH_END_LAST_WEEKDAY; WEEKEND_ONLY_ADJUSTMENT; NOT_AN_OFFICIAL_EXCHANGE_SESSION_DATE",
        },
    }


def _approximate_eta_window(cutoff: datetime, tf: str, low_bars: int, high_bars: int,
                           median_bars: int) -> dict[str, Any]:
    """Return a clearly labelled elapsed-time ETA when exchange calendar fails.

    This is a planning estimate, not a verified exchange-session forecast. Intraday
    units use nominal bar minutes; daily/weekly/monthly units use weekday/period
    approximations and explicitly disclose the missing holiday verification.
    """
    local = pd.Timestamp(cutoff).tz_convert("Asia/Kolkata")
    if tf in {"15M", "1H", "3H"}:
        minutes = NOMINAL_MINUTES[tf]
        def add_bars(n: int) -> pd.Timestamp:
            t = local
            remaining = max(1, int(n))
            while remaining:
                t = t + pd.Timedelta(minutes=minutes)
                if t.weekday() >= 5:
                    t = (t + pd.offsets.BDay(1)).normalize() + pd.Timedelta(hours=9, minutes=15+minutes)
                    continue
                open_t = t.normalize() + pd.Timedelta(hours=9, minutes=15)
                close_t = t.normalize() + pd.Timedelta(hours=15, minutes=30)
                if t < open_t:
                    t = open_t + pd.Timedelta(minutes=minutes)
                if t > close_t:
                    t = (t.normalize() + pd.offsets.BDay(1)).normalize() + pd.Timedelta(hours=9, minutes=15+minutes)
                    continue
                remaining -= 1
            return t
        start = add_bars(low_bars); midpoint = add_bars(median_bars); end = add_bars(high_bars)
    elif tf == "1D":
        def session_close(n: int) -> pd.Timestamp:
            t = local.normalize(); remaining = max(1, int(n))
            while remaining:
                t += pd.Timedelta(days=1)
                if t.weekday() < 5:
                    remaining -= 1
            return t + pd.Timedelta(hours=15, minutes=30)
        start, midpoint, end = session_close(low_bars), session_close(median_bars), session_close(high_bars)
    elif tf == "1W":
        def week_close(n: int) -> pd.Timestamp:
            t = local.normalize()
            # Move to the end of the next reporting weeks; holidays are not checked.
            t += pd.Timedelta(days=(7-t.weekday()) % 7 or 7)
            t += pd.Timedelta(days=7 * (max(1, int(n))-1))
            while t.weekday() >= 5: t -= pd.Timedelta(days=1)
            return t + pd.Timedelta(hours=15, minutes=30)
        start, midpoint, end = week_close(low_bars), week_close(median_bars), week_close(high_bars)
    else:  # 1M
        def month_close(n: int) -> pd.Timestamp:
            t = (local + pd.offsets.MonthEnd(max(1, int(n)))).normalize()
            while t.weekday() >= 5: t -= pd.Timedelta(days=1)
            return t + pd.Timedelta(hours=15, minutes=30)
        start, midpoint, end = month_close(low_bars), month_close(median_bars), month_close(high_bars)
    return {"status": "APPROXIMATE_ELAPSED_TIME_NOT_VERIFIED_EXCHANGE_CALENDAR",
            "start": start.isoformat(), "midpoint": midpoint.isoformat(), "end": end.isoformat(),
            "calendar_metadata": {"calendar": "NOMINAL_TIMEFRAME_AND_WEEKDAY_FALLBACK",
                                  "holiday_verification": "NOT_VERIFIED",
                                  "semantics": "ETA_PLANNING_RANGE_ONLY_NOT_AN_OFFICIAL_EXCHANGE_SESSION_FORECAST"}}


def _generic_planning_distribution(*, timeframe: str, degree: str, direction: str,
                                   branch_semantics: str, atr: float | None,
                                   start_price: float, current_extreme: float,
                                   current_rule: Mapping[str, Any], conditional_diagnostic: Mapping[str, Any]) -> dict[str, Any]:
    """Construct a transparent low-sample planning envelope from ATR and live-leg size.

    Not a rule-derived price equation and not calibrated. This replaces the former
    behavior where a fallback label could still use a generic historical distribution
    while presenting its diagnostics as Chapter-3-conditioned matches.
    """
    leg = abs(float(current_extreme) - float(start_price))
    atr_value = max(0.0, float(atr or 0.0))
    floor = max(0.05, abs(float(current_extreme)) * 0.00005)
    if branch_semantics == "CURRENT_LEG_CONTINUATION":
        q25 = max(0.25 * leg, 0.50 * atr_value, floor)
        q50 = max(0.50 * leg, 1.00 * atr_value, q25)
        q75 = max(0.75 * leg, 1.50 * atr_value, q50)
    else:
        q25 = max(0.382 * leg, 0.75 * atr_value, floor)
        q50 = max(0.618 * leg, 1.00 * atr_value, q25)
        q75 = max(1.000 * leg, 1.618 * atr_value, q50)
    ctx = {k: current_rule.get(k) for k in ("rule_identifier", "condition_identifier", "rule4_category_identifier")}
    matched = int(conditional_diagnostic.get("sample_count") or 0)
    return {"timeframe": timeframe, "degree": degree, "direction": direction,
        "branch_semantics": branch_semantics, "sample_count": 0,
        "magnitude_quantiles": {"q25": round(q25, 6), "median": round(q50, 6), "q75": round(q75, 6)},
        "duration_bar_quantiles": {"q25": 1.0, "median": 2.0, "q75": 3.0},
        "generic_fallback": True,
        "selected_model": "GENERIC_ATR_AND_ACTIVE_LEG_SIZE_PLANNING_ENVELOPE_UNCALIBRATED",
        "sample_source": "NO_MATCHING_CH3_OUTCOMES; LIVE_ATR_AND_ACTIVE_LEG_SIZE_FALLBACK",
        "matched_sample_ids": [], "calibration_status": "NOT_CALIBRATED_PLANNING_ESTIMATE",
        "rule_conditioned_diagnostic": dict(conditional_diagnostic),
        "target_derivation_trace": {"selection": "GENERIC_ATR_AND_ACTIVE_LEG_SIZE_FALLBACK",
            "rule_condition_context": ctx, "matched_rule_condition_samples": matched,
            "same_degree_exact_sample_count": int(conditional_diagnostic.get("same_degree_exact_sample_count") or 0),
            "matched_sample_ids": [], "fallback_reason": "FEWER_THAN_THREE_ELIGIBLE_RULE_CONDITION_MATCHED_OUTCOMES",
            "operands": {"median_true_range_proxy": atr_value, "active_leg_size": round(leg, 6)},
            "magnitude_factors": {"q25": q25, "median": q50, "q75": q75},
            "deterministic_source_target_equation": "NOT_ENCODED_IN_CHAPTER_3_CORPUS",
            "claim_boundary": "GENERIC_PLANNING_RANGE_NOT_A_CH3_RULE_TARGET_OR_CALIBRATED_PROBABILITY"}}


def _forward_reachability_gate(*, branch: Mapping[str, Any], frame: Any, anchor: float,
                                current_extreme_timestamp: Any, cutoff: datetime) -> dict[str, Any]:
    """Audit whether a branch target remains forward-reachable at the frozen cutoff.

    Existing price zones are retained for audit, but must not be scored as fresh
    forward targets if they are behind the cutoff close or were touched after the
    active pivot that supposedly anchors the forecast.
    """
    target = branch.get("target_zone") if isinstance(branch.get("target_zone"), Mapping) else None
    direction = str(branch.get("direction") or "").upper()
    if not target or direction not in {"UP", "DOWN"}:
        return {"status": "UNTESTABLE_MISSING_TARGET_OR_DIRECTION", "forecast_eligible": False,
                "reason": "Target zone or direction is absent."}
    low, high = _num(target.get("low")), _num(target.get("high"))
    if low is None or high is None or low > high:
        return {"status": "BLOCKED_INVALID_TARGET_ZONE", "forecast_eligible": False,
                "reason": "Target bounds are missing or invalid."}
    latest_close = None
    latest_timestamp = None
    x = frame.copy() if isinstance(frame, pd.DataFrame) else pd.DataFrame()
    if not x.empty and "Timestamp" in x:
        ts = pd.to_datetime(x["Timestamp"], errors="coerce", utc=True, format="mixed")
        cut = pd.Timestamp(cutoff).tz_convert("UTC")
        x = x.loc[ts.notna() & (ts <= cut)].copy()
        if not x.empty:
            x["_ts_gate"] = pd.to_datetime(x["Timestamp"], errors="coerce", utc=True, format="mixed")
            x = x.sort_values("_ts_gate")
            latest_close = _num(x.iloc[-1].get("Close"))
            latest_timestamp = _local_iso(x.iloc[-1].get("Timestamp"))
    if direction == "UP":
        price_direction_ok = low > float(anchor) and (latest_close is None or low > latest_close)
    else:
        price_direction_ok = high < float(anchor) and (latest_close is None or high < latest_close)
    pivot_ts = _parse_ts(current_extreme_timestamp)
    touched_after_pivot = False
    first_touch = None
    if pivot_ts is not None and not x.empty and all(c in x.columns for c in ("High", "Low")):
        later = x.loc[x["_ts_gate"] > pd.Timestamp(pivot_ts).tz_convert("UTC")]
        for _, row in later.iterrows():
            bar_high, bar_low = _num(row.get("High")), _num(row.get("Low"))
            if bar_high is not None and bar_low is not None and bar_high >= low and bar_low <= high:
                touched_after_pivot = True
                first_touch = _local_iso(row.get("Timestamp"))
                break
    if touched_after_pivot:
        return {"status": "TARGET_ALREADY_TOUCHED_AFTER_ACTIVE_PIVOT_BEFORE_CUTOFF",
                "forecast_eligible": False, "target_was_touched_before_cutoff": True,
                "first_pre_cutoff_target_touch": first_touch, "latest_close": latest_close,
                "latest_timestamp": latest_timestamp,
                "reason": "The target zone was already touched after the selected active pivot and before the immutable cutoff; do not count it as a new forward target."}
    if not price_direction_ok:
        return {"status": "TARGET_NOT_FORWARD_REACHABLE_FROM_CUTOFF_STATE", "forecast_eligible": False,
                "target_was_touched_before_cutoff": False, "latest_close": latest_close,
                "latest_timestamp": latest_timestamp,
                "reason": "Target is not strictly beyond both the forecast anchor and latest admitted close in its declared direction."}
    return {"status": "PASS_FORWARD_REACHABLE", "forecast_eligible": True,
            "target_was_touched_before_cutoff": False, "latest_close": latest_close,
            "latest_timestamp": latest_timestamp,
            "reason": "Target is strictly forward of the active pivot and latest admitted close, with no target touch after the active pivot before cutoff."}


def _finalize_branch_eligibility(branch: dict[str, Any]) -> bool:
    """Apply one terminal eligibility decision used by counts, evaluator and renderers."""
    reachability = branch.get("forward_reachability_audit") if isinstance(branch.get("forward_reachability_audit"), Mapping) else {}
    freshness = branch.get("global_cutoff_freshness") if isinstance(branch.get("global_cutoff_freshness"), Mapping) else {}
    reachable = bool(reachability.get("forecast_eligible"))
    fresh_and_future = bool(freshness.get("current_forecast_eligible"))
    eligible = reachable and fresh_and_future
    branch["forecast_eligibility"] = "ELIGIBLE_PROVISIONAL" if eligible else "INELIGIBLE_AUDIT_ONLY"
    branch["forecast_actionability"] = "PROVISIONAL_FORWARD_CANDIDATE" if eligible else "AUDIT_ONLY_NON_ACTIONABLE"
    if eligible:
        branch.pop("forecast_withheld_reason", None)
    elif not reachable:
        branch["forecast_withheld_reason"] = reachability.get("reason") or "Forward-reachability gate failed."
    elif freshness.get("source_is_stale"):
        branch["forecast_withheld_reason"] = "Source bars for this timeframe are stale relative to the immutable global cutoff; target geometry is retained for audit only."
    elif not freshness.get("eta_ends_after_global_cutoff"):
        branch["forecast_withheld_reason"] = "ETA does not end strictly after the immutable global cutoff; target geometry is not a forward forecast."
    else:
        branch["forecast_withheld_reason"] = "Branch lacks a usable target or forecast-freshness evidence."
    return eligible


def _make_branch(*, role: str, direction: str, anchor: float, start_price: float, current_extreme: float,
                 distribution: Mapping[str, Any], atr: float | None, tf: str, cutoff: datetime,
                 branch_semantics: str, source_level: str) -> dict[str, Any]:
    mags = distribution.get("magnitude_quantiles") if isinstance(distribution.get("magnitude_quantiles"), Mapping) else {}
    durs = distribution.get("duration_bar_quantiles") if isinstance(distribution.get("duration_bar_quantiles"), Mapping) else {}
    n = int(distribution.get("sample_count") or 0)
    q25, q50, q75 = _num(mags.get("q25")), _num(mags.get("median")), _num(mags.get("q75"))
    b25, b50, b75 = _num(durs.get("q25")), _num(durs.get("median")), _num(durs.get("q75"))
    if None in (q25, q50, q75, b25, b50, b75):
        return {"role": role, "branch_semantics": branch_semantics, "direction": direction,
                "status": "LIMITED_INVALID_TARGET_DISTRIBUTION", "target_zone": None,
                "invalidation_zone": None, "eta": None, "sample_count": n,
                "reason": "Target distribution operands are missing or invalid; no numerical zone can be defensibly calculated.",
                "target_derivation_trace": distribution.get("target_derivation_trace"),
                "authority": AUTHORITY}
    used_fallback = bool(distribution.get("generic_fallback"))
    # Keep the empirical Q25–Q75 target zone, but expose Q50 separately as the
    # point target. The zone midpoint is not generally equal to the sample median
    # when follow-on magnitudes are skewed; conflating them can inject avoidable
    # point-target bias. This does not assert a deterministic Chapter 3 formula.
    target_point_price = round(anchor + q50, 2) if direction == "UP" else round(anchor - q50, 2)
    if direction == "UP":
        target = {"low": round(anchor + q25, 2), "high": round(anchor + q75, 2)}
        # Continuation assumes the start-pivot support holds; reversal assumes the
        # observed high remains intact. This is a transparent volatility buffer,
        # not a hard Chapter-3 invalidation rule.
        base = start_price if branch_semantics == "CURRENT_LEG_CONTINUATION" else current_extreme
        if branch_semantics == "CURRENT_LEG_CONTINUATION":
            invalidation = {"low": round(base - max(.25 * (atr or 0), .05), 2), "high": round(base, 2), "trigger": f"{tf} close below active-leg start/support"}
        else:
            invalidation = {"low": round(base - max(.25 * (atr or 0), .05), 2), "high": round(base, 2), "trigger": f"{tf} close below observed active-leg low; anticipated UP reversal loses support"}
    else:
        target = {"low": round(anchor - q75, 2), "high": round(anchor - q25, 2)}
        base = start_price if branch_semantics == "CURRENT_LEG_CONTINUATION" else current_extreme
        if branch_semantics == "CURRENT_LEG_CONTINUATION":
            invalidation = {"low": round(base, 2), "high": round(base + max(.25 * (atr or 0), .05), 2), "trigger": f"{tf} close above active-leg start/resistance"}
        else:
            invalidation = {"low": round(base, 2), "high": round(base + max(.25 * (atr or 0), .05), 2), "trigger": f"{tf} close above observed active-leg high; anticipated DOWN reversal loses support"}
    low_bars = max(1, int(math.floor(b25)))
    high_bars = max(low_bars, int(math.ceil(b75)))
    median_bars = max(low_bars, min(high_bars, int(round(b50))))
    sessions = _load_module("neowave_exchange_sessions_recursive", _SESSIONS_PATH)
    window = sessions.forecast_window(_local_iso(cutoff), tf, low_bars, high_bars, median_bars=median_bars, exchange="NSE")
    if window.get("status") != "PASS" and tf in {"1W", "1M"}:
        period_window = _period_close_fallback(cutoff, tf, low_bars, high_bars, median_bars)
        if period_window is not None:
            window = {**window, **period_window}
    if window.get("status") != "PASS":
        window = _approximate_eta_window(cutoff, tf, low_bars, high_bars, median_bars)
    eta = {
        "start": window.get("start"), "midpoint": window.get("midpoint"), "end": window.get("end"),
        "calendar_status": window.get("status"), "bars": [low_bars, high_bars], "median_bars": median_bars,
        "calendar_metadata": window.get("calendar_metadata"),
    }
    status = "PROVISIONAL_GENERIC_PLANNING_RANGE_AND_ETA" if used_fallback else ("PROVISIONAL_RANGE_AND_ETA_AVAILABLE" if window.get("status") == "PASS" else "PROVISIONAL_RANGE_ETA_ESTIMATED_CALENDAR_UNVERIFIED")
    return {
        "role": role, "branch_semantics": branch_semantics, "direction": direction,
        "status": status, "target_zone": target,
        "target_point": {"price": target_point_price, "method": "ANCHOR_PLUS_OR_MINUS_EMPIRICAL_Q50_MAGNITUDE",
            "source_model": str(distribution.get("selected_model") or "UNKNOWN"),
            "sample_count": n, "calibration_status": str(distribution.get("calibration_status") or "NOT_CALIBRATED"),
            "is_rule_conditioned": bool(not used_fallback and ("CH3" in str(distribution.get("selected_model") or "").upper() or "RULE_CONDITIONED" in str((distribution.get("target_derivation_trace") or {}).get("selection") or "").upper()))},
        "invalidation_zone": invalidation,
        "eta": eta, "sample_count": n,
        "selected_distribution_sample_count": n,
        "rule_conditioned_sample_count": int((distribution.get("rule_conditioned_diagnostic") or {}).get("sample_count") or 0) if used_fallback else n,
        "generic_fallback_used": used_fallback,
        "sample_magnitude_quantiles": {"q25": round(q25, 4), "median": round(q50, 4), "q75": round(q75, 4)},
        "sample_duration_bars_quantiles": {"q25": round(b25, 4), "median": round(b50, 4), "q75": round(b75, 4)},
        "forecast_anchor": {"price": round(anchor, 2), "analysis_cutoff": _local_iso(cutoff)},
        "forecast_degree": source_level,
        "model": str(distribution.get("selected_model") or "RECENT_SAME_DIRECTION_MONOWAVE_MAGNITUDE_AND_DURATION_Q25_Q75"),
        "sample_source": str(distribution.get("sample_source") or "NOT_RECORDED"),
        "rule_conditioned_diagnostic": distribution.get("rule_conditioned_diagnostic"),
        "target_derivation_trace": distribution.get("target_derivation_trace") or {
            "selection": "GENERIC_DIRECTIONAL_FALLBACK",
            "reason": "No >=3 source-context-matched historical follow-on outcomes.",
            "rule_condition_context": None,
            "deterministic_source_target_equation": "NOT_ENCODED_IN_CHAPTER_3_CORPUS"},
        "calibration_status": str(distribution.get("calibration_status") or "DESCRIPTIVE_HISTORICAL_DISTRIBUTION_NOT_OUTCOME_CALIBRATED"),
        "invalidation_semantics": "VOLATILITY_BUFFERED_SCENARIO_INVALIDATION_NOT_CH3_HARD_RULE",
        "invalidation_policy": "CLOSE_CONFIRMED",
        "invalidation_event_definitions": {
            "INVALIDATION_EXCURSION": "Intrabar High/Low crosses beyond the far edge of the invalidation zone; warning only unless policy says otherwise.",
            "INVALIDATION_CONFIRMED": "A completed timeframe candle closes beyond the far edge of the invalidation zone in the declared adverse direction.",
        },
        "authority": AUTHORITY,
    }


def _range_pair(start: Mapping[str, Any], extreme: Mapping[str, Any]) -> tuple[float, float]:
    a, b = _num(start.get("price")), _num(extreme.get("price"))
    if a is None or b is None:
        return (0.0, 0.0)
    return (min(a, b), max(a, b))


def _link_parent_child(parent: Mapping[str, Any], child: Mapping[str, Any]) -> dict[str, Any]:
    """Create a cross-timeframe containment hypothesis without inventing wave numbers.

    The old test used only parent_start <= child_start and overlapping price ranges.
    That incorrectly called a child that began *after the parent's observed extreme*
    a nested child wave. Such a child may instead be a retracement or the first leg
    after the parent wave ended; this function keeps that ambiguity explicit.
    """
    p_tf, c_tf = str(parent.get("timeframe")), str(child.get("timeframe"))
    pa, pe = parent.get("start") or {}, parent.get("current_extreme") or {}
    ca, ce = child.get("start") or {}, child.get("current_extreme") or {}
    pts, pets, plast = _parse_ts(pa.get("timestamp")), _parse_ts(pe.get("timestamp")), _parse_ts(parent.get("latest_observed_bar"))
    cts, cets = _parse_ts(ca.get("timestamp")), _parse_ts(ce.get("timestamp"))
    active_time_window = bool(pts and cts and plast and pts <= cts <= plast)
    inside_observed_leg = bool(pts and pets and cts and pts <= cts <= pets)
    starts_after_parent_extreme = bool(pets and cts and cts > pets)
    p_lo, p_hi = _range_pair(pa, pe)
    c_lo, c_hi = _range_pair(ca, ce)
    intersection = max(0.0, min(p_hi, c_hi) - max(p_lo, c_lo))
    crange = max(0.0, c_hi - c_lo)
    overlap = 1.0 if crange <= 1e-9 and p_lo <= c_lo <= p_hi else min(1.0, intersection / crange) if crange > 0 else 0.0
    parent_dir, child_dir = str(parent.get("direction")), str(child.get("direction"))
    relation = "SAME_DIRECTION_TREND_ALIGNMENT_CANDIDATE" if parent_dir == child_dir else "COUNTERTREND_CHILD_WAVE_CANDIDATE"
    if inside_observed_leg and overlap >= .5:
        status = "NESTING_CANDIDATE_INSIDE_PARENT_OBSERVED_SWING"
        scope = "CHILD_START_AND_EXTREME_FALL_INSIDE_PARENT_OBSERVED_SWING"
    elif starts_after_parent_extreme and active_time_window:
        status = "PARENT_TERMINATION_OR_NEXT_DEGREE_WAVE_UNRESOLVED"
        scope = "CHILD_STARTS_AFTER_PARENT_OBSERVED_EXTREME; COULD_BE_RETRACEMENT_OR_NEXT_WAVE"
    elif active_time_window and overlap > 0:
        status = "TIME_AND_PRICE_OVERLAP_CANDIDATE_ONLY"
        scope = "PARENT_CHILD_ORDER_OVERLAPS_BUT_EXACT_CONTAINMENT_NOT_ESTABLISHED"
    elif not active_time_window:
        status = "UNMAPPED_TEMPORAL_NESTING"
        scope = "CHILD_START_OUTSIDE_PARENT_OBSERVED_TIME_WINDOW"
    else:
        status = "TEMPORALLY_ORDERED_BUT_PRICE_ENVELOPE_UNMATCHED"
        scope = "PRICE_ENVELOPE_DOES_NOT_SUPPORT_NESTING"
    return {
        "parent_timeframe": p_tf, "child_timeframe": c_tf,
        "parent_degree_candidate": parent.get("degree_candidate"), "child_degree_candidate": child.get("degree_candidate"),
        "degree_bridge_status": "TIMEFRAME_LOCAL_SDE_DEGREES_ARE_NOT_CROSS_TIMEFRAME_NEOWAVE_DEGREE_LABELS",
        "parent_direction": parent_dir, "child_direction": child_dir,
        "directional_relation": relation, "parent_start_timestamp": pa.get("timestamp"),
        "parent_observed_extreme_timestamp": pe.get("timestamp"),
        "parent_latest_observed_bar": parent.get("latest_observed_bar"),
        "child_start_timestamp": ca.get("timestamp"), "child_observed_extreme_timestamp": ce.get("timestamp"),
        "temporal_containment_candidate": active_time_window,
        "inside_parent_observed_swing": inside_observed_leg,
        "child_starts_after_parent_observed_extreme": starts_after_parent_extreme,
        "parent_price_envelope": {"low": round(p_lo, 2), "high": round(p_hi, 2)},
        "child_price_envelope": {"low": round(c_lo, 2), "high": round(c_hi, 2)},
        "child_price_envelope_overlap_fraction": round(overlap, 4),
        "status": status,
        "containment_basis": scope,
        "wave_labels": None,
        "authority": AUTHORITY,
        "certification_note": "This is a time/price nesting hypothesis, not a certified degree or wave-number assignment; CH3-CH12 and cross-degree adjudication remain required.",
    }


def _verified_precomputed_sde_ledger(*, timeframe: str, frame: pd.DataFrame,
                                     precomputed_sde: Mapping[str, Any] | None,
                                     ch2_bundle: Mapping[str, Any] | None,
                                     sde_module: Any) -> tuple[Mapping[str, Any] | None, dict[str, Any]]:
    """Reuse only the ledger replay-bound to this exact CH2 series and receipt."""
    if not isinstance(ch2_bundle, Mapping):
        return None, {"status": "BLOCKED", "reason": "CH2_CONTRACT_BUNDLE_REQUIRED"}
    receipt = ch2_bundle.get("receipt") if isinstance(ch2_bundle.get("receipt"), Mapping) else {}
    series = (ch2_bundle.get("analytical_series") or {}).get(timeframe) if isinstance(ch2_bundle.get("analytical_series"), Mapping) else None
    tfs = precomputed_sde.get("timeframes") if isinstance(precomputed_sde, Mapping) else None
    ledger = tfs.get(timeframe) if isinstance(tfs, Mapping) else None
    if not isinstance(ledger, Mapping) or not isinstance(series, Mapping):
        return None, {"status": "BLOCKED", "reason": "CH2_SDE_TIMEFRAME_SERIES_OR_LEDGER_MISSING"}
    receipt_hash = str(receipt.get("receipt_sha256") or "")
    handoff = precomputed_sde.get("ch2_handoff") if isinstance(precomputed_sde.get("ch2_handoff"), Mapping) else {}
    if precomputed_sde.get("status") != "PASS" or precomputed_sde.get("price_input_contract") != "CH2_ONE_PRICE_PER_TIME_UNIT_1_0":
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_SDE_NOT_CH2_NATIVE"}
    if precomputed_sde.get("discovery_input_type") != "NATIVE_ONE_PRICE_POINT_VECTOR":
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_SDE_NATIVE_VECTOR_REQUIRED"}
    if precomputed_sde.get("ch2_receipt_sha256") != receipt_hash or handoff.get("receipt_sha256") != receipt_hash:
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_SDE_CH2_RECEIPT_MISMATCH"}
    if handoff.get("verification", {}).get("status") != "PASS":
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_SDE_CH2_REPLAY_NOT_PASS"}
    if ledger.get("timeframe") != timeframe or ledger.get("immutable_snapshot") is not True:
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_LEDGER_IDENTITY_OR_IMMUTABILITY_INVALID"}
    expected_ledger_hash = str(ledger.get("ledger_sha256") or "")
    if len(expected_ledger_hash) != 64 or sde_module._ledger_hash(ledger) != expected_ledger_hash:
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_LEDGER_HASH_INVALID"}
    series_hash = str(series.get("series_sha256") or "")
    raw_hash = str(series.get("raw_dataset_sha256") or "")
    if ledger.get("source_frame_hash_schema") != "CH2_ANALYTICAL_PRICE_SERIES_SHA256_V1" or ledger.get("source_frame_sha256") != series_hash:
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_LEDGER_NOT_BOUND_TO_CH2_SERIES"}
    if ledger.get("ch2_receipt_sha256") != receipt_hash or ledger.get("ch2_raw_dataset_sha256") != raw_hash:
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_LEDGER_CH2_RAW_OR_RECEIPT_HASH_MISMATCH"}
    expected_points = series.get("points") if isinstance(series.get("points"), list) else []
    ledger_points = ledger.get("ch2_analytical_points") if isinstance(ledger.get("ch2_analytical_points"), list) else []
    if not expected_points or len(ledger_points) != len(expected_points) or int(ledger.get("bars") or -1) != len(expected_points):
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_LEDGER_POINT_COUNT_MISMATCH"}
    for index, (expected, actual) in enumerate(zip(expected_points, ledger_points)):
        if (actual.get("point_index") != index or actual.get("point_sha256") != expected.get("point_sha256")
                or actual.get("timestamp") != expected.get("timestamp") or actual.get("price") != expected.get("price")
                or actual.get("source_contributors") != expected.get("source_contributors")):
            return None, {"status": "BLOCKED", "reason": f"PRECOMPUTED_LEDGER_POINT_BINDING_MISMATCH:{timeframe}:{index}"}
    last_timestamp = str(expected_points[-1].get("timestamp"))
    if str(ledger.get("last_observed_bar_timestamp")) != last_timestamp:
        return None, {"status": "BLOCKED", "reason": "PRECOMPUTED_LEDGER_LAST_POINT_TIMESTAMP_MISMATCH"}
    return ledger, {"status": "REUSED_CH2_REPLAY_VERIFIED_SDE_LEDGER", "timeframe": timeframe,
        "series_sha256": series_hash, "raw_dataset_sha256": raw_hash, "receipt_sha256": receipt_hash,
        "ledger_sha256": expected_ledger_hash, "point_count": len(expected_points),
        "last_point_timestamp": last_timestamp, "range_frame_rows": int(len(frame)) if isinstance(frame, pd.DataFrame) else 0}


def _emit_progress(callback: Callable[[Mapping[str, Any]], Any] | None, event: Mapping[str, Any]) -> None:
    if callback is None:
        return
    try:
        callback(dict(event))
    except Exception:
        # Observability callbacks must never alter forecast semantics.
        return


def build_recursive_mtf_forecast(*, frames: Mapping[str, Any], analysis_cutoff: Any,
                                 exchange: str = "NSE",
                                 precomputed_sde: Mapping[str, Any] | None = None,
                                 ch2_bundle: Mapping[str, Any] | None = None,
                                 progress_callback: Callable[[Mapping[str, Any]], Any] | None = None) -> dict[str, Any]:
    _forecast_started = __import__("time").perf_counter()
    cutoff = _parse_ts(analysis_cutoff)
    if cutoff is None:
        return {"engine": ENGINE_VERSION, "status": "BLOCKED_NO_IMMUTABLE_CUTOFF", "authority": AUTHORITY,
                "timeframes": [], "raw_ohlc_rediscovery_permitted": False, "structural_mutation_allowed": False}
    forecast_frames, derived_audit = _build_forecast_frames(frames, cutoff)
    if not forecast_frames:
        return {"engine": ENGINE_VERSION, "status": "BLOCKED_NO_OHLC", "authority": AUTHORITY,
                "timeframes": [], "raw_ohlc_rediscovery_permitted": False, "structural_mutation_allowed": False}
    # The recursive forecast is a downstream consumer of the already-admitted
    # one-price SDE ledgers. It is not permitted to rediscover from its OHLC range
    # frames when the CH2 bundle or an exact SDE ledger is absent/mismatched.
    blocked_reasons: list[str] = []
    if not isinstance(precomputed_sde, Mapping):
        blocked_reasons.append("CH2_NATIVE_SDE_EVIDENCE_REQUIRED_NO_RAW_OHLC_FALLBACK")
    if not isinstance(ch2_bundle, Mapping):
        blocked_reasons.append("CH2_REPLAY_VERIFIED_CONTRACT_BUNDLE_REQUIRED")
    ch2_verification = {"status": "NOT_RUN", "errors": []}
    if not blocked_reasons:
        try:
            from neowave_ch2_price_series_contract import verify_ch2_contract
            ch2_verification = verify_ch2_contract(ch2_bundle)
            if ch2_verification.get("status") != "PASS":
                blocked_reasons.append("CH2_REPLAY_VERIFICATION_FAILED")
            receipt = ch2_bundle.get("receipt") or {}
            handoff = precomputed_sde.get("ch2_handoff") if isinstance(precomputed_sde.get("ch2_handoff"), Mapping) else {}
            if precomputed_sde.get("status") != "PASS" or precomputed_sde.get("price_input_contract") != "CH2_ONE_PRICE_PER_TIME_UNIT_1_0":
                blocked_reasons.append("PRECOMPUTED_SDE_NOT_CH2_NATIVE")
            if precomputed_sde.get("discovery_input_type") != "NATIVE_ONE_PRICE_POINT_VECTOR":
                blocked_reasons.append("PRECOMPUTED_SDE_NATIVE_VECTOR_REQUIRED")
            if precomputed_sde.get("ch2_receipt_sha256") != receipt.get("receipt_sha256") or handoff.get("receipt_sha256") != receipt.get("receipt_sha256"):
                blocked_reasons.append("PRECOMPUTED_SDE_CH2_RECEIPT_MISMATCH")
            if not isinstance(handoff.get("verification"), Mapping) or handoff.get("verification", {}).get("status") != "PASS":
                blocked_reasons.append("PRECOMPUTED_SDE_CH2_REPLAY_NOT_PASS")
            if str(receipt.get("analysis_cutoff_utc")) != cutoff.isoformat():
                blocked_reasons.append("CH2_IMMUTABLE_CUTOFF_MISMATCH")
            if set((ch2_bundle.get("analytical_series") or {}).keys()) != set(TF_ORDER):
                blocked_reasons.append("CH2_EXACT_SIX_TIMEFRAME_SERIES_REQUIRED")
            from NEOWAVE_V4_17_GUARDRAILS import assert_sde_boundary
            assert_sde_boundary(precomputed_sde)
        except Exception as exc:
            blocked_reasons.append(f"CH2_SDE_PREFLIGHT_FAILED:{type(exc).__name__}:{str(exc)[:240]}")
    if blocked_reasons:
        body = {"engine": ENGINE_VERSION, "status": "BLOCKED_CH2_REQUIRED_INGRESS",
            "authority": AUTHORITY, "analysis_cutoff": _local_iso(cutoff),
            "blockers": sorted(set(blocked_reasons)), "timeframes": [],
            "ch2_verification": ch2_verification, "raw_ohlc_rediscovery_permitted": False,
            "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE"}
        body["payload_sha256"] = forecast_payload_sha256(body)
        return body

    sde_mod = _load_module("neowave_sde_recursive_forecast", _SDE_PATH)
    ledgers: dict[str, Mapping[str, Any]] = {}
    discovery_audit: dict[str, Any] = {}
    for discovery_tf in TF_ORDER:
        discovery_frame = forecast_frames.get(discovery_tf, pd.DataFrame())
        _reuse_ledger, _reuse_audit = _verified_precomputed_sde_ledger(
            timeframe=discovery_tf, frame=discovery_frame, precomputed_sde=precomputed_sde,
            ch2_bundle=ch2_bundle, sde_module=sde_mod)
        if not isinstance(_reuse_ledger, Mapping):
            blocked_reasons.append(f"{discovery_tf}:{_reuse_audit.get('reason', 'CH2_SDE_LEDGER_INVALID')}")
            continue
        ledgers[discovery_tf] = _reuse_ledger
        discovery_audit[discovery_tf] = {
            "engine": _reuse_ledger.get("engine"), "status": "REUSED_CH2_REPLAY_VERIFIED_SDE_LEDGER",
            "monowave_count_L2": int((((_reuse_ledger or {}).get("levels") or {}).get("L2") or {}).get("monowave_count") or 0),
            "candidate_count": int((_reuse_ledger or {}).get("candidate_count") or 0),
            "read_only": True, "raw_ohlc_rediscovery_permitted": False, "reuse_audit": _reuse_audit,
        }
        _emit_progress(progress_callback, {"phase": "TIMEFRAME_LEDGER", "timeframe": discovery_tf,
            "status": "REUSED", "detail": _reuse_audit})
    if blocked_reasons or set(ledgers) != set(TF_ORDER):
        body = {"engine": ENGINE_VERSION, "status": "BLOCKED_CH2_REQUIRED_INGRESS",
            "authority": AUTHORITY, "analysis_cutoff": _local_iso(cutoff),
            "blockers": sorted(set(blocked_reasons or ["CH2_SDE_SIX_TIMEFRAME_LEDGER_SET_INCOMPLETE"])),
            "timeframes": [], "ch2_verification": ch2_verification,
            "discovery_audit": discovery_audit, "raw_ohlc_rediscovery_permitted": False,
            "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE"}
        body["payload_sha256"] = forecast_payload_sha256(body)
        return body
    source_frame_hashes = {
        str(tf): str(item.get("source_frame_sha256"))
        for tf, item in ledgers.items()
        if isinstance(item, Mapping) and isinstance(item.get("source_frame_sha256"), str)
    }
    records: dict[str, dict[str, Any]] = {}
    for tf in TF_ORDER:
        ledger = ledgers.get(tf)
        tf_frame = forecast_frames.get(tf, pd.DataFrame())
        if not isinstance(ledger, Mapping):
            records[tf] = {"timeframe": tf, "status": "SOURCE_FRAME_MISSING_OR_UNSUPPORTED", "current_leg": None,
                "candidate_geometry_audit": {"status": "NO_LEDGER_FOR_TIMEFRAME"},
                "primary": None, "alternate": None, "chapter3_identifier": None,
                "timeframe_as_of": _local_iso(_parse_ts(tf_frame.iloc[-1]["Timestamp"])) if isinstance(tf_frame, pd.DataFrame) and not tf_frame.empty else None,
                "global_analysis_cutoff": _local_iso(cutoff), "source_cutoff_status": "MISSING_OR_UNSUPPORTED",
                "forecast_withheld_reason": "No admitted timeframe frame/ledger; do not substitute a different timeframe."}
            continue
        timeframe_cutoff = _parse_ts(tf_frame.iloc[-1]["Timestamp"]) if isinstance(tf_frame, pd.DataFrame) and not tf_frame.empty else cutoff
        timeframe_cutoff = min(timeframe_cutoff, cutoff) if timeframe_cutoff is not None else cutoff
        current = _current_candidate(tf, ledger, forecast_frames, timeframe_cutoff,
                                     source_frame_hashes=source_frame_hashes)
        if isinstance(current, Mapping) and current.get("_candidate_geometry_error"):
            records[tf] = {"timeframe": tf, "status": "INVALID_CURRENT_LEG_GEOMETRY",
                "current_leg": None, "candidate_geometry_audit": {k: v for k, v in current.items() if k != "timeframe"},
                "primary": None, "alternate": None, "chapter3_identifier": None,
                "timeframe_as_of": _local_iso(timeframe_cutoff), "global_analysis_cutoff": _local_iso(cutoff),
                "forecast_withheld_reason": current.get("_candidate_geometry_error")}
            continue
        if not current:
            records[tf] = {"timeframe": tf, "status": "LIMITED_NO_CURRENT_MONOWAVE_CANDIDATE", "current_leg": None,
                           "candidate_geometry_audit": {"status": "NO_ADMISSIBLE_MONOWAVE_CANDIDATE"},
                           "primary": None, "alternate": None, "chapter3_identifier": None,
                           "timeframe_as_of": _local_iso(timeframe_cutoff), "global_analysis_cutoff": _local_iso(cutoff),
                           "forecast_withheld_reason": "No valid current leg with strictly increasing pivot timestamps and source-bounded endpoint."}
            continue
        deg = str(current.get("degree_candidate") or "L2")
        start_ts = _parse_ts((current.get("start") or {}).get("timestamp")) or cutoff
        active_dir = str(current.get("direction"))
        next_dir = "DOWN" if active_dir == "UP" else "UP"
        current_extreme = _num((current.get("current_extreme") or {}).get("price"))
        start_price = _num((current.get("start") or {}).get("price"))
        anchor = current_extreme if current_extreme is not None else start_price
        if anchor is None or start_price is None:
            records[tf] = {"timeframe": tf, "status": "LIMITED_MISSING_CURRENT_PRICE", "current_leg": current,
                           "primary": None, "alternate": None, "chapter3_identifier": None}
            continue
        # Always condition against the live leg's own SDE-local scale. The CH3
        # matcher handles exact same-degree matching first, then same-timeframe
        # cross-SDE matching with explicit magnitude normalization. Selecting a
        # different degree from generic same-direction samples before CH3 matching
        # used to bypass that stronger conditional search entirely.
        continuation_degree = deg
        next_degree = deg
        cont_dist = _historical_distribution(ledger, tf, continuation_degree, active_dir, start_ts)
        next_dist = _historical_distribution(ledger, tf, next_degree, next_dir, start_ts)
        # Chapter 3 context is frozen at the active monowave START, not at the
        # global report cutoff, preventing later completed waves leaking into the rule ID.
        chapter3 = _chapter3_identifier(ledger, deg, start_ts)
        conditional_dists = {}
        for semantics, branch_dir, branch_degree in (("CURRENT_LEG_CONTINUATION", active_dir, continuation_degree),
                                                       ("NEXT_MONOWAVE_AFTER_ACTIVE_LEG", next_dir, next_degree)):
            if branch_degree == deg:
                cond_dist = _chapter3_conditional_distribution(ledger, tf, branch_degree, branch_dir,
                                                               semantics, start_ts, chapter3)
            else:
                cond_dist = {"timeframe": tf, "degree": branch_degree, "direction": branch_dir,
                    "branch_semantics": semantics, "sample_count": 0, "sample_source": "NOT_EVALUATED_CROSS_DEGREE_CONTEXT_MISMATCH",
                    "matched_context": {k: chapter3.get(k) for k in ("rule_identifier", "condition_identifier", "rule4_category_identifier")},
                    "matched_sample_ids": [], "calibration_status": "NOT_APPLICABLE_DEGREE_CONTEXT_MISMATCH",
                    "selection_policy": "CANNOT_APPLY_RULE_ID_FROM_DIFFERENT_SDE_DEGREE"}
            if int(cond_dist.get("sample_count") or 0) >= 3:
                if cond_dist.get("selection_status") == "RULE_CONDITION_MATCHED_CROSS_DEGREE_BACKOFF":
                    cond_dist["selected_model"] = "CH3_RULE_CONDITIONED_CROSS_SDE_SCALE_NORMALIZED_FOLLOW_ON_Q25_Q75"
                    selection_name = "RULE_CONDITIONED_CROSS_SDE_SCALE_NORMALIZED_BACKOFF"
                else:
                    cond_dist["selected_model"] = "CH3_RULE_CONDITIONED_SAME_SDE_FOLLOW_ON_WAVE_Q25_Q75"
                    selection_name = "RULE_CONDITIONED_SAME_SDE_DISTRIBUTION"
                cond_dist["target_derivation_trace"] = {"selection": selection_name,
                    "rule_condition_context": cond_dist.get("matched_context"),
                    "matched_rule_condition_samples": int(cond_dist.get("sample_count") or 0),
                    "same_degree_exact_sample_count": cond_dist.get("same_degree_exact_sample_count"),
                    "selected_sample_source": cond_dist.get("sample_source"),
                    "target_scale_policy": cond_dist.get("target_scale_policy"),
                    "matched_sample_ids": cond_dist.get("matched_sample_ids"),
                    "deterministic_source_target_equation": "NOT_ENCODED_IN_CHAPTER_3_CORPUS",
                    "claim_boundary": "TARGETS_ARE_EMPIRICAL_CONDITIONAL_RANGES_NOT_TEXTBOOK_DETERMINISTIC_EQUATIONS"}
                cond_dist["calibration_status"] = "UNCALIBRATED_RULE_CONDITIONED_SAMPLE"
                conditional_dists[semantics] = cond_dist
            else:
                # Do not claim a rule-conditioned historical target if the CH3 match
                # count is below threshold. Construct a separately-labelled planning
                # envelope from the live leg size and robust ATR proxy below.
                conditional_dists[semantics] = {"_needs_generic_planning_fallback": True,
                    "rule_conditioned_diagnostic": cond_dist,
                    "selected_model": "GENERIC_ATR_AND_ACTIVE_LEG_SIZE_PLANNING_ENVELOPE_UNCALIBRATED",
                    "sample_count": 0, "selection_status": "GENERIC_PLANNING_FALLBACK",
                    "matched_sample_ids": [], "calibration_status": "NOT_CALIBRATED_PLANNING_ESTIMATE"}
        frame = forecast_frames.get(tf, pd.DataFrame())
        atr = _atr_proxy(frame) if isinstance(frame, pd.DataFrame) else None
        for semantics, branch_dir, branch_degree in (("CURRENT_LEG_CONTINUATION", active_dir, continuation_degree),
                                                        ("NEXT_MONOWAVE_AFTER_ACTIVE_LEG", next_dir, next_degree)):
            dist = conditional_dists[semantics]
            if dist.get("_needs_generic_planning_fallback"):
                conditional_dists[semantics] = _generic_planning_distribution(timeframe=tf, degree=branch_degree,
                    direction=branch_dir, branch_semantics=semantics, atr=atr, start_price=float(start_price),
                    current_extreme=float(current_extreme if current_extreme is not None else anchor),
                    current_rule=chapter3, conditional_diagnostic=dist.get("rule_conditioned_diagnostic") or {})
        cont_dist = conditional_dists["CURRENT_LEG_CONTINUATION"]
        next_dist = conditional_dists["NEXT_MONOWAVE_AFTER_ACTIVE_LEG"]
        continuation = _make_branch(role="CANDIDATE_BRANCH_A", direction=active_dir, anchor=float(anchor),
            start_price=float(start_price), current_extreme=float(current_extreme if current_extreme is not None else anchor),
            distribution=cont_dist, atr=atr, tf=tf, cutoff=timeframe_cutoff,
            branch_semantics="CURRENT_LEG_CONTINUATION", source_level=continuation_degree)
        following = _make_branch(role="CANDIDATE_BRANCH_B", direction=next_dir, anchor=float(anchor),
            start_price=float(start_price), current_extreme=float(current_extreme if current_extreme is not None else anchor),
            distribution=next_dist, atr=atr, tf=tf, cutoff=timeframe_cutoff,
            branch_semantics="NEXT_MONOWAVE_AFTER_ACTIVE_LEG", source_level=next_degree)
        pivot_timestamp = (current.get("current_extreme") or {}).get("timestamp")
        for _branch in (continuation, following):
            reachability = _forward_reachability_gate(branch=_branch, frame=frame, anchor=float(anchor),
                current_extreme_timestamp=pivot_timestamp, cutoff=timeframe_cutoff)
            _branch["forward_reachability_audit"] = reachability
            _branch["forecast_eligibility"] = "ELIGIBLE_PROVISIONAL" if reachability.get("forecast_eligible") else "INELIGIBLE_AUDIT_ONLY"
            if not reachability.get("forecast_eligible"):
                _branch["forecast_actionability"] = "AUDIT_ONLY_NON_ACTIONABLE"
                _branch["forecast_withheld_reason"] = reachability.get("reason")
        # Attach full traceable CH3 candidate pipeline as of the live leg start.
        pipeline_path = _HERE / "neowave_ch3_recursive_pipeline.py"
        chapter3_pipeline_summary = None
        if pipeline_path.exists():
            try:
                ch3_pipeline_mod = _load_module("neowave_ch3_recursive_pipeline_live", pipeline_path)
                degree_rows = ((ledger.get("levels") or {}).get(deg) or {}).get("monowaves") or []
                completed_rows = [w for w in degree_rows if _parse_ts((w.get("end") or {}).get("timestamp")) and _parse_ts((w.get("end") or {}).get("timestamp")) < start_ts]
                ch3_pipe = ch3_pipeline_mod.run_ch3_recursive_pipeline(monowaves=completed_rows[-128:], timeframe=tf, as_of=start_ts)
                chapter3_pipeline_summary = {k: ch3_pipe.get(k) for k in ("engine", "status", "context_count", "untestable_window_count", "latest_rule_context", "monowave_structure_candidate_map", "position_indicator_template_match_count", "position_indicator_matches", "pattern_isolation_candidate_count", "pattern_isolation_candidates", "source_inventory", "source_snapshot_sha256")}
                chapter3["preconstructive_pipeline"] = chapter3_pipeline_summary
            except Exception as exc:
                chapter3["preconstructive_pipeline"] = {"status": "PIPELINE_RUNTIME_ERROR", "error_type": type(exc).__name__, "error": str(exc)[:300], "structural_mutation_allowed": False}
        frame_stale_minutes = max(0.0, (cutoff - timeframe_cutoff).total_seconds() / 60.0)
        # A source is stale when it is more than one native bar interval behind the
        # immutable global cutoff. The target geometry is retained for audit, but
        # its ETA must not be presented as a current forecast when its source is stale.
        freshness_limit = float(NOMINAL_MINUTES.get(tf, 1440))
        source_is_stale = frame_stale_minutes > freshness_limit
        for _branch in (continuation, following):
            _eta = _branch.get("eta") if isinstance(_branch.get("eta"), Mapping) else {}
            _eta_end = _parse_ts(_eta.get("end"))
            _eta_start = _parse_ts(_eta.get("start"))
            if _eta_end is not None and _eta_end <= cutoff:
                _eta_state = "EXPIRED_BEFORE_GLOBAL_CUTOFF"
            elif source_is_stale:
                _eta_state = "FUTURE_WINDOW_BUT_SOURCE_STALE_AT_GLOBAL_CUTOFF" if _eta_end is not None and _eta_end > cutoff else "SOURCE_STALE_AT_GLOBAL_CUTOFF"
            elif _eta_end is not None and _eta_end > cutoff:
                _eta_state = "FUTURE_WINDOW_CURRENT_SOURCE"
            else:
                _eta_state = "ETA_UNAVAILABLE_OR_UNVERIFIED"
            _branch["global_cutoff_freshness"] = {
                "state": _eta_state,
                "source_is_stale": source_is_stale,
                "source_staleness_minutes": round(frame_stale_minutes, 2),
                "freshness_limit_minutes": freshness_limit,
                "timeframe_as_of": _local_iso(timeframe_cutoff),
                "global_analysis_cutoff": _local_iso(cutoff),
                "eta_starts_after_global_cutoff": bool(_eta_start and _eta_start > cutoff),
                "eta_ends_after_global_cutoff": bool(_eta_end and _eta_end > cutoff),
                "target_geometry_retained_for_audit": bool(_branch.get("target_zone")),
                "current_forecast_eligible": bool(not source_is_stale and _eta_end and _eta_end > cutoff and _branch.get("target_zone") and (_branch.get("forward_reachability_audit") or {}).get("forecast_eligible", True)),
            }
            # One final eligibility helper governs branch labels and aggregate counts.
            _finalize_branch_eligibility(_branch)
        _eligible_branches = sum(1 for b in (continuation, following) if _finalize_branch_eligibility(b))
        _forward_coverage_status = "FORWARD_FORECAST_AVAILABLE" if _eligible_branches else "AUDIT_ONLY_NO_FORWARD_ELIGIBLE_BRANCH"
        records[tf] = {
            "timeframe": tf, "status": "FORECAST_EVIDENCE_AVAILABLE" if continuation.get("target_zone") or following.get("target_zone") else "LIMITED_HISTORY",
            "forward_forecast_coverage_status": _forward_coverage_status,
            "eligible_forward_branch_count": _eligible_branches,
            "timeframe_source_mode": str((derived_audit.get(tf) or {}).get("mode") or "NATIVE_CANONICAL_FRAME"),
            "timeframe_as_of": _local_iso(timeframe_cutoff),
            "global_analysis_cutoff": _local_iso(cutoff),
            "source_staleness_minutes_vs_global_cutoff": round(frame_stale_minutes, 2),
            "freshness_limit_minutes": freshness_limit,
            "source_cutoff_status": "MATCHES_GLOBAL_CUTOFF" if frame_stale_minutes == 0 else "TIMEFRAME_SOURCE_STALE_VS_GLOBAL_CUTOFF",
            "current_forecast_eligible": bool(_eligible_branches > 0),
            "current_leg": current,
            "forecast_sample_degrees": {"continuation": continuation_degree, "next_monowave": next_degree},
            "chapter3_identifier": chapter3,
            "branches": {"CONTINUATION": continuation, "NEXT_MONOWAVE": following},
            "parent_timeframe": None,
            "primary": None, "alternate": None,
            "disclaimer": "Primary/alternate are branch-rank labels only, not measured probabilities. All target/ETA ranges are conditional historical-distribution envelopes; source freshness is evaluated separately.",
        }

    # Build a true cross-timeframe candidate chain using the immediate available
    # coarser timeframe. A countertrend child is retained rather than rejected.
    available = [tf for tf in TF_ORDER if isinstance(records.get(tf), Mapping) and isinstance(records[tf].get("current_leg"), Mapping)]
    hierarchy_links = []
    for parent_tf, child_tf in zip(TF_ORDER, TF_ORDER[1:]):
        parent_record, child_record = records.get(parent_tf) or {}, records.get(child_tf) or {}
        parent, child = parent_record.get("current_leg"), child_record.get("current_leg")
        if not isinstance(parent, Mapping) or not isinstance(child, Mapping):
            hierarchy_links.append({"parent_timeframe": parent_tf, "child_timeframe": child_tf,
                "status": "UNTESTABLE_MISSING_PARENT_OR_CHILD_CURRENT_LEG",
                "parent_record_status": parent_record.get("status", "MISSING_RECORD"),
                "child_record_status": child_record.get("status", "MISSING_RECORD"),
                "parent_current_leg_present": isinstance(parent, Mapping),
                "child_current_leg_present": isinstance(child, Mapping),
                "wave_role_candidates": [], "candidate_paths": [],
                "structural_mutation_allowed": False,
                "reason": "Adjacent timeframe link retained in canonical order; no timeframes are skipped or substituted."})
            continue
        link = _link_parent_child(parent, child)
        hierarchy_links.append(link)
        child_record = records[child_tf]
        child_record["parent_timeframe"] = parent_tf
        child_dir = str(child.get("direction"))
        parent_dir = str(parent.get("direction"))
        branches = child_record.get("branches") if isinstance(child_record.get("branches"), Mapping) else {}
        cont = branches.get("CONTINUATION") if isinstance(branches.get("CONTINUATION"), Mapping) else None
        nxt = branches.get("NEXT_MONOWAVE") if isinstance(branches.get("NEXT_MONOWAVE"), Mapping) else None
        # A child currently countertrend to its parent is ranked for the next
        # alternating monowave that would re-align it; otherwise continuation ranks first.
        if parent_dir in {"UP", "DOWN"} and child_dir != parent_dir and nxt and cont:
            primary, alternate = nxt, cont
            ranking_reason = "NEXT_ALTERNATING_MONOWAVE_WOULD_ALIGN_WITH_PARENT_DIRECTION"
        elif parent_dir in {"UP", "DOWN"} and child_dir == parent_dir and cont and nxt:
            primary, alternate = cont, nxt
            ranking_reason = "CURRENT_CHILD_LEG_ALIGNS_WITH_PARENT_DIRECTION"
        else:
            primary, alternate = cont, nxt
            ranking_reason = "NO_VALID_PARENT_DIRECTION; DEFAULT_TO_CURRENT_LEG_CONTINUATION"
        if primary:
            primary["role"] = "PRIMARY"
        if alternate:
            alternate["role"] = "ALTERNATE"
        child_record["primary"], child_record["alternate"] = deepcopy(primary), deepcopy(alternate)
        child_record["branch_rank_basis"] = ranking_reason
    if available:
        first = records[available[0]]
        branches = first.get("branches") if isinstance(first.get("branches"), Mapping) else {}
        p = deepcopy(branches.get("CONTINUATION")); a = deepcopy(branches.get("NEXT_MONOWAVE"))
        if p: p["role"] = "PRIMARY"
        if a: a["role"] = "ALTERNATE"
        first["primary"], first["alternate"] = p, a
        first["branch_rank_basis"] = "NO_COARSER_TIMEFRAME_AVAILABLE; CURRENT_LEG_CONTINUATION_RANKED_FIRST_BY_DEFAULT"

    rows = [records[tf] for tf in TF_ORDER if tf in records]
    recursive_degree_tree = None
    degree_tree_path = _HERE / "neowave_recursive_degree_tree.py"
    if degree_tree_path.exists():
        try:
            degree_tree_mod = _load_module("neowave_recursive_degree_tree_live", degree_tree_path)
            def _degree_tree_progress(event: Mapping[str, Any]) -> None:
                _emit_progress(progress_callback, {"phase":"RECURSIVE_DEGREE_TREE", **dict(event)})
            recursive_degree_tree = degree_tree_mod.build_recursive_degree_tree(records=records, ledgers=ledgers,
                timeframe_order=TF_ORDER, analysis_cutoff=_local_iso(cutoff), progress_callback=_degree_tree_progress)
        except Exception as exc:
            recursive_degree_tree = {"engine": "RECURSIVE-NEOWAVE-DEGREE-TREE-1.2-ALL-LINKS-CHILD-EVIDENCE", "status": "RUNTIME_ERROR",
                                     "error_type": type(exc).__name__, "error": str(exc)[:300],
                                     "structural_mutation_allowed": False}
    _coverage_by_tf = {}
    for _row in rows:
        _branch_map = _row.get("branches") if isinstance(_row.get("branches"), Mapping) else {}
        _coverage_by_tf[str(_row.get("timeframe"))] = {
            "record_status": _row.get("status"),
            "has_valid_current_leg": isinstance(_row.get("current_leg"), Mapping),
            "forward_eligible_branches": int(_row.get("eligible_forward_branch_count") or 0),
            "source_cutoff_status": _row.get("source_cutoff_status"),
        }
    _usable_tfs = sum(1 for _x in _coverage_by_tf.values() if _x["forward_eligible_branches"] > 0)
    _coverage_status = "COMPLETE_SIX_TIMEFRAME_FORWARD_COVERAGE" if _usable_tfs == len(TF_ORDER) else ("PARTIAL_TIMEFRAME_FORWARD_COVERAGE" if _usable_tfs else "NO_FORWARD_ELIGIBLE_TIMEFRAMES")
    body = {
        "engine": ENGINE_VERSION, "status": "FORECAST_MATRIX_AVAILABLE" if rows else "LIMITED_NO_TIMEFRAMES",
        "forecast_coverage_status": _coverage_status,
        "coverage_audit": {"expected_timeframes": list(TF_ORDER), "expected_timeframe_count": len(TF_ORDER),
            "records_emitted": len(rows), "timeframes_with_any_forward_eligible_branch": _usable_tfs,
            "coverage_by_timeframe": _coverage_by_tf,
            "interpretation": "Matrix emission does not imply full forecast coverage. Each timeframe is scored as covered only when at least one branch passes source freshness and forward-target reachability."},
        "authority": AUTHORITY, "analysis_cutoff": _local_iso(cutoff),
        "timeframe_order": list(TF_ORDER), "timeframes": rows,
        "integration_contract": {"single_forecast_payload_is_source_of_truth": True,
            "report_renderer_must_not_recompute_targets": True, "payload_cutoff_must_match_parent_analysis_cutoff": True,
            "one_record_per_timeframe_including_missing": True,
            "one_link_per_adjacent_timeframe_pair_in_fixed_order": True,
            "timestamp_policy": "START_STRICTLY_BEFORE_EXTREME; EXTREME_NOT_AFTER_LAST_ADMITTED_FRAME_BAR_OR_IMMUTABLE_CUTOFF",
            "targets_when_ch3_matches_lt_3": "EXPLICIT_GENERIC_ATR_AND_ACTIVE_LEG_SIZE_PLANNING_ENVELOPE; NOT_RULE_CONDITIONED; UNCALIBRATED",
            "target_forward_reachability": "STRICTLY_BEYOND_ANCHOR_AND_LAST_CLOSE; PAST_TOUCH_AFTER_SELECTED_PIVOT_WITHHOLDS_FRESH_FORWARD_ELIGIBILITY",
            "current_leg_selection": "LATEST_ADMITTED_ENDPOINT_THEN_START_TIMESTAMP_ACROSS_L1_L4; SDE_LOCAL_ONLY",
            "coverage_semantics": "MATRIX_AVAILABLE_DOES_NOT_IMPLY_COMPLETE_TIMEFRAME_FORECAST_COVERAGE"},
        "hierarchy_links": hierarchy_links,
        "sde_ledger_reuse_audit": {
            "precomputed_sde_supplied": isinstance(precomputed_sde, Mapping),
            "reused_timeframes": [tf for tf, row in discovery_audit.items() if row.get("status") == "REUSED_PRECOMPUTED_SDE_LEDGER"],
            "rediscovered_timeframes": [tf for tf, row in discovery_audit.items() if row.get("status") != "REUSED_PRECOMPUTED_SDE_LEDGER"],
            "per_timeframe": discovery_audit,
            "structural_mutation_allowed": False,
        },
        "recursive_degree_tree": recursive_degree_tree,
        "execution_audit": {"sde_ledger_count":len(ledgers), "timeframe_record_count":len(rows),
            "reused_sde_timeframes":[tf for tf,row in discovery_audit.items() if row.get("status") == "REUSED_PRECOMPUTED_SDE_LEDGER"],
            "rediscovered_sde_timeframes":[tf for tf,row in discovery_audit.items() if row.get("status") != "REUSED_PRECOMPUTED_SDE_LEDGER"],
            "recursive_degree_tree_status":(recursive_degree_tree.get("status") if isinstance(recursive_degree_tree, Mapping) else None)},
        "forecast_frame_derivation_audit": derived_audit,
        "ch2_ingress": {"status": "PASS_CONTENT_BINDING_ONLY",
            "receipt_sha256": (ch2_bundle.get("receipt") or {}).get("receipt_sha256"),
            "raw_dataset_sha256_by_timeframe": deepcopy((ch2_bundle.get("receipt") or {}).get("raw_dataset_sha256_by_timeframe") or {}),
            "series_sha256_by_timeframe": deepcopy((ch2_bundle.get("receipt") or {}).get("series_sha256_by_timeframe") or {}),
            "verification": ch2_verification, "raw_ohlc_rediscovery_permitted": False},
        "source_snapshot": {"sde_engine": getattr(sde_mod, "ABI_ENGINE_VERSION", "UNKNOWN"), "sde_capability_version": getattr(sde_mod, "CAPABILITY_VERSION", "UNKNOWN"),
                            "timeframe_discovery_audit": discovery_audit,
                            "timeframes": {tf: {"bars": int(len(df)), "last_timestamp": str(df.iloc[-1]["Timestamp"]),
                                "source_cutoff_status": records.get(tf, {}).get("source_cutoff_status", "UNKNOWN"),
                                "stale_minutes_vs_global_cutoff": records.get(tf, {}).get("source_staleness_minutes_vs_global_cutoff"),
                                "forecast_only_derived": bool((derived_audit.get(tf) or {}).get("mode", "").startswith("FORECAST_ONLY_")),
                                "source_mode": str((derived_audit.get(tf) or {}).get("mode") or "NATIVE_CANONICAL_FRAME"),
                                "normalized_frame_sha256": hashlib.sha256(df[[c for c in ("Timestamp","Open","High","Low","Close","Volume","IsPartialBar") if c in df.columns]].to_csv(index=False).encode()).hexdigest(),
                                "timestamps_strictly_increasing": bool(pd.to_datetime(df["Timestamp"], utc=True, format="mixed").is_monotonic_increasing),
                                "timestamps_unique": bool(not pd.to_datetime(df["Timestamp"], utc=True, format="mixed").duplicated().any()),
                                "invalid_current_leg_geometry": records.get(tf, {}).get("candidate_geometry_audit")}
                                for tf, df in forecast_frames.items() if not df.empty}},
        "rule_application_policy": {
            "chapter3_R1_R7_rule_identifier": "computed from the latest four completed candidate monowaves when operands exist",
            "rule_identifier_does_not_alone_determine_next_direction_or_target": True,
            "forecast_continues_when_CH3_operands_are_unavailable": True,
            "preconstructive_logic_and_rule_identifier_transformation": "SEPARATE_REQUIRED_ADJUDICATION_NOT_FABRICATED",
        },
        "forecast_policy": {
            "both_continuation_and_next_monowave_branches_emitted": True,
            "next_monowave_direction_assumption": "ALTERNATES_AFTER_CURRENT_MONOWAVE_COMPLETES; current leg completion itself remains a candidate",
            "current_phase_model": "SDE_DIRECTIONAL_MONOWAVE_CANDIDATE_PLUS_CH3_R1_R7_IDENTIFIER_PLUS_CROSS_TIMEFRAME_CONTAINMENT_HYPOTHESIS; NO_UNSUPPORTED_IMPULSE_WAVE_NUMBER",
            "target_model": "CH3_RULE_CONDITIONED_FOLLOW_ON_WAVE_Q25_Q75_WHEN_MATCH_COUNT_GE_3; OTHERWISE_EXPLICIT_GENERIC_DIRECTIONAL_FALLBACK; EMPIRICAL_NOT_DETERMINISTIC_CHAPTER_3_PRICE_EQUATION",
            "eta_model": "RECENT_SAME_DIRECTION_MONOWAVE_DURATION_Q25_Q75_PLUS_EXCHANGE_SESSION_CALENDAR",
            "invalidation_model": "OBSERVED_PIVOT_PLUS_0_25_MEDIAN_TRUE_RANGE_BUFFER",
            "calibration_status": "RULE_CONDITIONED_SAMPLE_UNCALIBRATED; WALK_FORWARD_OUTCOME_EVALUATOR_AVAILABLE_SEPARATELY",
            "primary_alternate_weights": None,
            "no_fake_probability_claim": True,
            "target_eta_and_canonical_lock_are_separate": True,
        },
        "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE",
    }
    body["payload_sha256"] = forecast_payload_sha256(body)
    return body


def forecast_payload_sha256(payload: Mapping[str, Any]) -> str:
    stable = {k: v for k, v in payload.items() if k != "payload_sha256"}
    return hashlib.sha256(json.dumps(stable, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


def seal_forecast_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    sealed = dict(payload)
    sealed["payload_sha256"] = forecast_payload_sha256(sealed)
    return sealed

