#!/usr/bin/env python3
"""NEOWAVE MFE-MTF — 15M-first Multi-Timeframe Micro Forecast & Scenario Resolution Engine.

Purpose
-------
Provide bounded, non-certifying micro forecasts from an already emitted
primary/alternate structural candidate across 15M, 1H, 3H, and 1D, with 15M as the
primary tactical layer. The engine determines the most likely
currently developing micro-leg, proposes next-event branches, price/time zones,
and normalized scenario probabilities.

Hard boundary
-------------
This engine NEVER certifies, rejects, or mutates the parent structural scenario.
It is supporting forecast evidence only. A blocked parent certification may
still have an ACTIVE MFE forecast when a canonical 15M frame exists.

Probability model
-----------------
MFE-MTF-1.2 adds cutoff/freshness and semantic forecast-consistency gates; the 15M specialization is MFE-15M-1.3. It is explicitly
NOT empirically calibrated until outcome history is sufficient. Forecast
probabilities are scenario probabilities, not probabilities that the entire
higher-degree wave count is correct and not probabilities of profit.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import math

try:
    from neowave_forecast_integrity import canonical_anchor_sha256, gate_before_emit
except Exception:
    try:
        from .neowave_forecast_integrity import canonical_anchor_sha256, gate_before_emit
    except Exception:
        # The Windows clean runtime also loads this module by exact file path.
        import importlib.util as _integrity_import_util
        from pathlib import Path as _IntegrityPath
        import sys as _integrity_sys
        _integrity_path = _IntegrityPath(__file__).with_name("neowave_forecast_integrity.py")
        _integrity_spec = _integrity_import_util.spec_from_file_location("neowave_forecast_integrity", _integrity_path)
        if _integrity_spec is None or _integrity_spec.loader is None:
            raise ImportError("Final forecast-integrity gate source is required by runtime-grade MFE.")
        _integrity_module = _integrity_import_util.module_from_spec(_integrity_spec)
        _integrity_sys.modules["neowave_forecast_integrity"] = _integrity_module
        _integrity_spec.loader.exec_module(_integrity_module)
        canonical_anchor_sha256 = _integrity_module.canonical_anchor_sha256
        gate_before_emit = _integrity_module.gate_before_emit
import re
from typing import Any, Mapping, Sequence
import importlib.util
import sys
from pathlib import Path

try:
    from exchange_sessions import forecast_window as _forecast_window, latest_expected_bar_close as _latest_expected_bar_close, _localize as _localize_session_time
except Exception:
    _session_path = Path(__file__).with_name("exchange_sessions.py")
    _session_spec = importlib.util.spec_from_file_location("neowave_exchange_sessions", _session_path)
    if _session_spec is None or _session_spec.loader is None:
        raise ImportError("exchange-session calendar utility is required for forecast timestamps")
    _session_mod = importlib.util.module_from_spec(_session_spec)
    sys.modules["neowave_exchange_sessions"] = _session_mod
    _session_spec.loader.exec_module(_session_mod)
    _forecast_window = _session_mod.forecast_window
    _latest_expected_bar_close = _session_mod.latest_expected_bar_close
    _localize_session_time = _session_mod._localize

import numpy as np
import pandas as pd

ENGINE_VERSION = "MFE-15M-1.4-PIVOT-BASED-CURRENT-LEG"
MTF_ENGINE_VERSION = "MFE-MTF-1.5-CLOSE-LEG-SCOPE-RECONCILIATION"
STRUCTURAL_MUTATION_ALLOWED = False
TIMEFRAME = "15M"
BAR_MINUTES = 15
# Nominal *trading* minutes per candle. An NSE daily bar represents one 375-minute
# regular session, not 1,440 elapsed wall-clock minutes.
MTF_BAR_MINUTES = {"15M": 15, "1H": 60, "3H": 180, "1D": 375}
SUPPORTED_MTF_TIMEFRAMES = ("15M", "1H", "3H", "1D")
CALIBRATION_STATUS = "UN_CALIBRATED_HEURISTIC_V1"
ROLES = ("PRIMARY", "ALTERNATE", "INVALIDATION_THIRD_BRANCH")


def _finite(v: Any) -> float | None:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _norm_df(df: pd.DataFrame | None) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
    x = df.copy()
    aliases = {str(c).strip().lower().replace("_", "").replace(" ", ""): c for c in x.columns}
    def pick(*names: str):
        for name in names:
            if name in aliases:
                return aliases[name]
        return None
    # Use explicit candle end over Timestamp/CandleStart so the forecast freshness
    # gate and all MFE pivot timestamps share the same period-end convention.
    ts_source = pick("candleend", "timestamputc", "timestampist", "timestamp", "datetime", "date", "time", "candlestart")
    if ts_source is not None:
        x["Timestamp"] = x[ts_source]
        time_aliases = {"timestamp", "timestamputc", "timestampist", "candleend", "candlestart", "datetime", "date", "time"}
        drop = [c for c in x.columns if c != "Timestamp" and str(c).strip().lower().replace("_", "").replace(" ", "") in time_aliases]
        if drop:
            x = x.drop(columns=drop)
    rename = {}
    for target, names in {
        "Open": ("open", "o"), "High": ("high", "h"),
        "Low": ("low", "l"), "Close": ("close", "c"), "Volume": ("volume", "vol", "v"),
    }.items():
        c = pick(*names)
        if c is not None and c in x.columns:
            rename[c] = target
    x = x.rename(columns=rename)
    for c in ("Open", "High", "Low", "Close"):
        if c not in x.columns:
            return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
        x[c] = pd.to_numeric(x[c], errors="coerce")
    if "Volume" not in x.columns:
        x["Volume"] = np.nan
    if "Timestamp" not in x.columns:
        x["Timestamp"] = np.arange(len(x))
    x = x.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    x = x[(x["High"] >= x[["Open", "Close", "Low"]].max(axis=1)) &
          (x["Low"] <= x[["Open", "Close", "High"]].min(axis=1)) &
          (x["High"] >= x["Low"])]
    parsed = pd.to_datetime(x["Timestamp"], errors="coerce")
    if parsed.notna().all():
        x["Timestamp"] = parsed
        if parsed.dt.tz is None:
            x["Timestamp"] = parsed.dt.tz_localize("Asia/Kolkata")
        x = x.sort_values("Timestamp").drop_duplicates("Timestamp", keep="last")
    return x.reset_index(drop=True)


def _atr(df: pd.DataFrame, period: int = 14) -> float | None:
    if len(df) < 2:
        return None
    prev = df["Close"].shift(1)
    tr = pd.concat([
        (df["High"] - df["Low"]).abs(),
        (df["High"] - prev).abs(),
        (df["Low"] - prev).abs(),
    ], axis=1).max(axis=1)
    value = tr.ewm(alpha=1.0 / period, adjust=False, min_periods=1).mean().iloc[-1]
    return _finite(value)


def _pivots(df: pd.DataFrame, order: int = 2) -> list[dict[str, Any]]:
    if len(df) < 2 * order + 1:
        return []
    hi = df["High"].to_numpy(float)
    lo = df["Low"].to_numpy(float)
    out: list[dict[str, Any]] = []
    for i in range(order, len(df) - order):
        is_hi = hi[i] >= max(hi[i-order:i].max(), hi[i+1:i+order+1].max()) and (hi[i] > hi[i-order:i].max() or hi[i] > hi[i+1:i+order+1].max())
        is_lo = lo[i] <= min(lo[i-order:i].min(), lo[i+1:i+order+1].min()) and (lo[i] < lo[i-order:i].min() or lo[i] < lo[i+1:i+order+1].min())
        if is_hi:
            out.append({"index": i, "type": "HIGH", "price": float(hi[i]), "timestamp": str(df.iloc[i]["Timestamp"])})
        elif is_lo:
            out.append({"index": i, "type": "LOW", "price": float(lo[i]), "timestamp": str(df.iloc[i]["Timestamp"])})
    return out


def _compress(pivots: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in pivots:
        q = dict(p)
        if not out:
            out.append(q)
            continue
        if out[-1]["type"] == q["type"]:
            replace = q["price"] > out[-1]["price"] if q["type"] == "HIGH" else q["price"] < out[-1]["price"]
            if replace:
                out[-1] = q
        else:
            out.append(q)
    return out


def _scenario_structural_status(s: Mapping[str, Any]) -> str:
    lc = str(s.get("lifecycle") or s.get("status") or "").upper()
    cert = str(s.get("certification_status") or "").upper()
    if cert in {"CERTIFIED", "CONFIRMED", "LOCKED", "APPROVED"} or lc.startswith(("CERTIFIED", "CONFIRMED", "LOCKED", "APPROVED")):
        return "CONFIRMED"
    if lc.startswith(("PROVISIONAL", "PENDING", "WATCH", "DEVELOPING", "CURRENT")) or cert not in {"", "REJECTED", "FAILED"}:
        return "PROVISIONAL"
    if str(s.get("classification") or "").upper() == "REJECTED":
        return "PROVISIONAL"
    return "PROVISIONAL"


def _labels(s: Mapping[str, Any]) -> list[str]:
    wm = s.get("wave_map") if isinstance(s.get("wave_map"), Mapping) else {}
    for key in ("labels", "wave_sequence"):
        values = wm.get(key) if isinstance(wm, Mapping) and key == "labels" else s.get(key)
        if isinstance(values, list) and values:
            return [str(x) for x in values]
    fam = str(s.get("pattern_family") or "").upper()
    n = int(s.get("leg_count") or max(0, len(s.get("endpoints") or []) - 1))
    if fam == "IMPULSE": return [f"W{i}" for i in range(1, min(5, n) + 1)]
    if fam in {"ZIGZAG", "FLAT"}: return list("ABC")[:n]
    if fam == "TRIANGLE": return list("ABCDE")[:n]
    return []


def _infer_current_leg(s: Mapping[str, Any]) -> str:
    direct = s.get("current_leg") or s.get("current_wave_label") or s.get("current_wave")
    if isinstance(direct, Mapping):
        direct = direct.get("label") or direct.get("wave") or direct.get("id")
    if direct:
        return str(direct)
    # Do not infer that an explicitly mapped, timestamped C endpoint is still
    # developing merely because the last label is C. Only upstream explicit
    # developmental state may authorize that claim.
    wm = s.get("wave_map") if isinstance(s.get("wave_map"), Mapping) else {}
    legs = wm.get("legs") if isinstance(wm, Mapping) and isinstance(wm.get("legs"), list) else []
    if legs:
        last_leg = next((x for x in reversed(legs) if isinstance(x, Mapping)), None)
        if last_leg:
            last_label = str(last_leg.get("label") or "").strip().upper()
            if last_label in {"C", "WAVE C"} and isinstance(last_leg.get("end"), Mapping):
                state = str(last_leg.get("state") or last_leg.get("status") or last_leg.get("lifecycle") or "").upper()
                if "DEVELOP" in state or last_leg.get("is_developing") is True:
                    return "C (DEVELOPING)"
                return "C (ENDPOINT CANDIDATE)"
    labels = _labels(s)
    fam = str(s.get("pattern_family") or "").upper()
    if labels:
        last = labels[-1].upper()
        seq = labels
        if fam == "IMPULSE":
            nxt = {"W1": "W2", "W2": "W3", "W3": "W4", "W4": "W5"}.get(last)
        elif fam in {"ZIGZAG", "FLAT"}:
            nxt = {"A": "B", "B": "C"}.get(last)
        elif fam == "TRIANGLE":
            nxt = {x: y for x, y in zip("ABCD", "BCDE")}.get(last)
        else:
            nxt = None
        if nxt:
            return f"{nxt} (DEVELOPING)"
        return f"{seq[-1]} (DEVELOPING)"
    return "MICRO-LEG-IN-PROGRESS"


def _time_text(lo: int, hi: int, bar_minutes: int = BAR_MINUTES, timeframe: str = "15M") -> str:
    tf = str(timeframe or "15M").upper()
    unit = "1 session" if tf == "1D" else ("15M" if bar_minutes == 15 else f"{bar_minutes}m")
    unit_name = "nominal session minutes" if tf == "1D" else "nominal trading minutes"
    return f"{lo * bar_minutes}–{hi * bar_minutes} {unit_name} ({lo}–{hi} × {unit} bars; closures excluded)"


def _pct_normalize(scores: Mapping[str, float]) -> dict[str, int]:
    vals = {k: max(0.001, float(v)) for k, v in scores.items()}
    total = sum(vals.values())
    raw = {k: int(round(v / total * 100)) for k, v in vals.items()}
    diff = 100 - sum(raw.values())
    if diff:
        key = max(raw, key=raw.get)
        raw[key] += diff
    return raw


def _hash_id(parent_id: str, latest_timestamp: str, direction: str, *, timeframe: str = TIMEFRAME, engine_version: str = ENGINE_VERSION) -> str:
    blob = f"{parent_id}|{latest_timestamp}|{direction}|{timeframe}|{engine_version}".encode("utf-8")
    prefix = "MFE15-" if timeframe == "15M" and engine_version == ENGINE_VERSION else "MFEMTF-"
    return prefix + sha256(blob).hexdigest()[:16].upper()


def _timestamp_ist(value: Any) -> pd.Timestamp | None:
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            return None
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize("Asia/Kolkata")
        return stamp.tz_convert("Asia/Kolkata")
    except Exception:
        return None


def assess_timeframe_freshness(df: pd.DataFrame | None, timeframe: str, analysis_cutoff: Any, exchange: str = "NSE") -> dict[str, Any]:
    """Fail-closed comparison of the latest admitted TF bar to the immutable cutoff.

    At most one nominal interval of close-stamp tolerance is allowed for
    provider conventions/partial final-session bars. Larger gaps block MFE.
    Unknown calendar coverage is NOT interpreted as fresh.
    """
    frame = _norm_df(df)
    if frame.empty or "Timestamp" not in frame.columns:
        return {"status": "NOT_APPLICABLE_NO_BARS", "latest_bar": None, "analysis_cutoff": str(analysis_cutoff) if analysis_cutoff not in (None, "") else None, "reason": "No admitted OHLC bars exist for this timeframe."}
    if analysis_cutoff in (None, ""):
        return {"status": "BLOCKED_CUTOFF_UNAVAILABLE", "latest_bar": str(frame["Timestamp"].iloc[-1]), "analysis_cutoff": None, "reason": "An immutable analysis cutoff is required before a current forward forecast can be emitted."}
    cutoff = _timestamp_ist(analysis_cutoff)
    if cutoff is None:
        return {"status": "BLOCKED_INVALID_CUTOFF", "latest_bar": None, "analysis_cutoff": str(analysis_cutoff), "reason": "Immutable cutoff is not a parseable timestamp."}
    latest = _timestamp_ist(frame["Timestamp"].iloc[-1])
    if latest is None:
        return {"status": "BLOCKED_INVALID_LATEST_BAR", "latest_bar": str(frame["Timestamp"].iloc[-1]), "analysis_cutoff": cutoff.isoformat(), "reason": "Latest bar timestamp cannot be parsed."}
    if latest > cutoff:
        return {"status": "BLOCKED_FUTURE_DATA", "latest_bar": latest.isoformat(), "analysis_cutoff": cutoff.isoformat(), "reason": "Latest timeframe bar exceeds the immutable cutoff."}
    expected = _latest_expected_bar_close(cutoff.isoformat(), timeframe, exchange=exchange)
    if expected.get("status") != "PASS" or not expected.get("expected_latest_close"):
        return {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": latest.isoformat(), "analysis_cutoff": cutoff.isoformat(), "expected_close_status": expected.get("status"), "expected_latest_close": None, "reason": "Exchange calendar coverage cannot establish the latest expected completed bar."}
    expected_latest = _timestamp_ist(expected["expected_latest_close"])
    if expected_latest is None:
        return {"status": "BLOCKED_FRESHNESS_UNVERIFIED", "latest_bar": latest.isoformat(), "analysis_cutoff": cutoff.isoformat(), "expected_close_status": "INVALID_EXPECTED_CLOSE", "reason": "Calendar returned an invalid expected close."}
    bar_minutes = MTF_BAR_MINUTES.get(str(timeframe).upper())
    if bar_minutes is None:
        return {"status": "BLOCKED_UNSUPPORTED_TIMEFRAME", "latest_bar": latest.isoformat(), "analysis_cutoff": cutoff.isoformat()}
    ahead_minutes = (latest - expected_latest).total_seconds() / 60.0
    if ahead_minutes > 1e-6:
        return {"status": "BLOCKED_TIMESTAMP_AFTER_EXPECTED_SESSION_CLOSE", "latest_bar": latest.isoformat(),
                "analysis_cutoff": cutoff.isoformat(), "expected_latest_close": expected_latest.isoformat(),
                "minutes_after_expected_close": round(ahead_minutes, 3),
                "reason": "Latest admitted bar timestamp is later than the calendar's latest completed candle close at the cutoff; it may be an off-session or developing-bar timestamp."}
    gap_minutes = max(0.0, (expected_latest - latest).total_seconds() / 60.0)
    status = "FRESH" if gap_minutes <= bar_minutes + 1e-6 else "BLOCKED_STALE_DATA"
    return {
        "status": status, "latest_bar": latest.isoformat(), "analysis_cutoff": cutoff.isoformat(),
        "expected_latest_close": expected_latest.isoformat(), "staleness_minutes": round(gap_minutes, 3),
        "allowed_close_stamp_lag_minutes": bar_minutes, "exchange": str(exchange or "NSE").upper(),
        "calendar_status": expected.get("status"),
        "reason": ("Latest bar is within the configured close-stamp tolerance." if status == "FRESH" else "Latest bar is more than one timeframe interval behind the expected latest session close; current forward forecast withheld."),
    }


def _validate_branch_consistency(direction: str, close: float, start_price: float,
                                 current_extreme: float, branches: Sequence[Mapping[str, Any]],
                                 current_leg: str | None = None,
                                 scenario: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Validate numerical geometry *and* event/leg semantics for every forecast branch.

    Numeric checks alone are insufficient: target and invalidation zones may be
    on plausible sides while their labels, trigger language, or scenario meaning
    contradict the observed micro direction. Any semantic conflict fails closed.
    """
    errors: list[str] = []
    if direction not in {"UP", "DOWN"}:
        errors.append("CURRENT_MICRO_DIRECTION_UNRESOLVED")
    roles = {str(b.get("role")): b for b in branches if isinstance(b, Mapping)}
    primary = roles.get("PRIMARY") or {}
    alternate = roles.get("ALTERNATE") or {}
    aggregate = roles.get("INVALIDATION_THIRD_BRANCH") or {}
    ptarget = primary.get("target") if isinstance(primary.get("target"), Mapping) else {}
    atarget = alternate.get("target") if isinstance(alternate.get("target"), Mapping) else {}
    pinv = primary.get("invalidation_zone") if isinstance(primary.get("invalidation_zone"), Mapping) else {}
    ainv = alternate.get("invalidation_zone") if isinstance(alternate.get("invalidation_zone"), Mapping) else {}
    pl, ph = _finite(ptarget.get("low")), _finite(ptarget.get("high"))
    al, ah = _finite(atarget.get("low")), _finite(atarget.get("high"))
    pil, pih = _finite(pinv.get("low")), _finite(pinv.get("high"))
    ail, aih = _finite(ainv.get("low")), _finite(ainv.get("high"))
    if None in (pl, ph, al, ah, pil, pih, ail, aih):
        errors.append("MISSING_TARGET_OR_INVALIDATION_GEOMETRY")
    elif direction == "UP":
        if not (pl > close and ph >= pl): errors.append("PRIMARY_TARGET_NOT_ABOVE_ANCHOR_FOR_UP_CONTINUATION")
        if not (ah < close and al <= ah): errors.append("ALTERNATE_TARGET_NOT_BELOW_ANCHOR_FOR_UP_RETRACEMENT")
        if not (pih <= start_price and pil <= pih): errors.append("PRIMARY_INVALIDATION_NOT_BELOW_ORIGIN_FOR_UP_CONTINUATION")
        if not (ail >= current_extreme and aih >= ail): errors.append("ALTERNATE_INVALIDATION_NOT_ABOVE_EXTREME_FOR_UP_RETRACEMENT")
    elif direction == "DOWN":
        if not (ph < close and ph >= pl): errors.append("PRIMARY_TARGET_NOT_BELOW_ANCHOR_FOR_DOWN_CONTINUATION")
        if not (al > close and ah >= al): errors.append("ALTERNATE_TARGET_NOT_ABOVE_ANCHOR_FOR_DOWN_RETRACEMENT")
        if not (pil >= start_price and pih >= pil): errors.append("PRIMARY_INVALIDATION_NOT_ABOVE_ORIGIN_FOR_DOWN_CONTINUATION")
        if not (aih <= current_extreme and ail <= aih): errors.append("ALTERNATE_INVALIDATION_NOT_BELOW_EXTREME_FOR_DOWN_RETRACEMENT")
    if aggregate.get("target") is not None:
        errors.append("AGGREGATE_INVALIDATION_BRANCH_MUST_NOT_INHERIT_A_UNIVERSAL_TARGET")
    aggregate_inv = aggregate.get("invalidation_zone") if isinstance(aggregate.get("invalidation_zone"), Mapping) else {}
    if aggregate_inv and (aggregate_inv.get("low") != pinv.get("low") or aggregate_inv.get("high") != pinv.get("high")):
        errors.append("AGGREGATE_BRANCH_INVALIDATION_DOES_NOT_MATCH_DECLARED_PRIMARY_INVALIDATION")

    semantic_checks: dict[str, Any] = {"enabled": current_leg is not None or scenario is not None}
    if semantic_checks["enabled"]:
        leg_text = str(current_leg or "").strip()
        if not leg_text or leg_text.upper() in {"UNKNOWN", "UNRESOLVED", "NONE", "NULL"}:
            errors.append("SCENARIO_CURRENT_LEG_IDENTITY_UNRESOLVED")
        family = str((scenario or {}).get("pattern_family") or (scenario or {}).get("formation") or "").strip().upper()
        if not family:
            seq = (scenario or {}).get("wave_sequence")
            if isinstance(seq, list) and seq:
                family = "IMPULSE" if any(re.search(r"\bW(?:AVE)?\s*[1-5]\b", str(x).upper()) for x in seq) else "CORRECTION"
        if not family:
            errors.append("SCENARIO_PATTERN_FAMILY_UNRESOLVED")
        # If the leg identity is explicit, verify it is admissible for the
        # canonical scenario family. Do not equate macro-leg slope to micro slope;
        # they are different degrees and may legitimately oppose each other.
        label_match = re.search(r"\b(W[1-5]|[A-E])\b", leg_text.upper().replace("WAVE ", "W"))
        label = label_match.group(1) if label_match else None
        if family in {"ZIGZAG", "FLAT"} and label and label not in {"A", "B", "C"}:
            errors.append("SCENARIO_LEG_LABEL_CONFLICTS_WITH_CORRECTIVE_PATTERN_FAMILY")
        elif family == "TRIANGLE" and label and label not in {"A", "B", "C", "D", "E"}:
            errors.append("SCENARIO_LEG_LABEL_CONFLICTS_WITH_TRIANGLE_PATTERN_FAMILY")
        elif family == "IMPULSE" and label and not label.startswith("W"):
            errors.append("SCENARIO_LEG_LABEL_CONFLICTS_WITH_IMPULSE_PATTERN_FAMILY")

        expected_events = {
            "PRIMARY": "CONTINUATION_OF_CURRENT_MICRO_LEG" if direction in {"UP", "DOWN"} else "BREAKOUT_FROM_MICRO_RANGE",
            "ALTERNATE": "CORRECTIVE_RETRACEMENT_OF_CURRENT_MICRO_LEG" if direction in {"UP", "DOWN"} else "RANGE_REJECTION",
            "INVALIDATION_THIRD_BRANCH": "PARENT_SCENARIO_MICRO_INVALIDATION_TRIGGERED",
        }
        for role, branch in (("PRIMARY", primary), ("ALTERNATE", alternate), ("INVALIDATION_THIRD_BRANCH", aggregate)):
            if not branch:
                errors.append(f"MISSING_{role}_BRANCH_FOR_SEMANTIC_AUDIT")
                continue
            branch_leg = str(branch.get("current_leg") or "").strip()
            if not branch_leg:
                errors.append(f"{role}_SCENARIO_LEG_IDENTITY_MISSING")
            elif leg_text and branch_leg.casefold() != leg_text.casefold():
                errors.append(f"{role}_SCENARIO_LEG_IDENTITY_MISMATCH")
            event = str(branch.get("next_event") or "").strip().upper()
            expected_event = expected_events[role]
            if event != expected_event:
                errors.append(f"{role}_EVENT_SEMANTICS_CONFLICT_WITH_MICRO_DIRECTION_OR_ROLE")

        primary_confirmation = str(primary.get("confirmation_trigger") or "").upper()
        primary_invalidation_trigger = str(primary.get("invalidation_trigger") or "").upper()
        alternate_invalidation_trigger = str(alternate.get("invalidation_trigger") or "").upper()
        aggregate_trigger = str(aggregate.get("trigger") or "").upper()
        if direction in {"UP", "DOWN"}:
            if direction not in primary_confirmation:
                errors.append("PRIMARY_CONFIRMATION_TRIGGER_DIRECTION_CONFLICT")
            expected_primary_invalidation_word = "BELOW" if direction == "UP" else "ABOVE"
            expected_alternate_invalidation_word = "ABOVE" if direction == "UP" else "BELOW"
            if expected_primary_invalidation_word not in primary_invalidation_trigger:
                errors.append("PRIMARY_INVALIDATION_TRIGGER_DIRECTION_CONFLICT")
            if expected_alternate_invalidation_word not in alternate_invalidation_trigger:
                errors.append("ALTERNATE_INVALIDATION_TRIGGER_DIRECTION_CONFLICT")
            if "INVALIDAT" not in aggregate_trigger and "TRIGGER" not in aggregate_trigger:
                errors.append("INVALIDATION_BRANCH_TRIGGER_SEMANTICS_MISSING")
        semantic_checks.update({
            "current_leg_identity": leg_text or None,
            "scenario_pattern_family": family or None,
            "parsed_leg_label": label,
            "micro_direction": direction,
            "branch_event_roles_checked": True,
            "branch_leg_identity_checked": True,
            "target_and_invalidation_trigger_direction_checked": True,
            "macro_leg_slope_equated_to_micro_direction": False,
        })

    return {
        "status": "PASS" if not errors else "BLOCKED",
        "micro_direction": direction,
        "anchor_close": round(float(close), 8),
        "micro_origin": round(float(start_price), 8),
        "current_extreme": round(float(current_extreme), 8),
        "errors": errors,
        "semantic_checks": semantic_checks,
        "policy": "BLOCK_IF_NUMERIC_GEOMETRY_OR_CURRENT_LEG_TARGET_INVALIDATION_OR_EVENT_INTERPRETATION_CONFLICTS",
    }


def forecast_scenario_mtf(df15: pd.DataFrame | None, scenario: Mapping[str, Any], timeframe: str = TIMEFRAME, exchange: str = "NSE", analysis_cutoff: Any = None, *, observed_sde_close_leg: Mapping[str, Any] | None = None, enforce_forecast_integrity: bool = False, expected_latest_completed_bar: Any = None) -> dict[str, Any]:
    parent = deepcopy(dict(scenario or {}))
    parent_id = str(parent.get("id") or parent.get("scenario_id") or "UNNAMED")
    timeframe = str(timeframe or TIMEFRAME).upper()
    if timeframe not in SUPPORTED_MTF_TIMEFRAMES:
        raise ValueError(f"Unsupported MFE timeframe: {timeframe}")
    bar_minutes = MTF_BAR_MINUTES[timeframe]
    engine_version = ENGINE_VERSION if timeframe == TIMEFRAME else MTF_ENGINE_VERSION
    structural_status = _scenario_structural_status(parent)
    empty_base = {
        "engine": engine_version,
        "status": f"LIMITED_NO_{timeframe}",
        "timeframe": timeframe,
        "parent_scenario_id": parent_id,
        "structural_status": structural_status,
        "current_leg": _infer_current_leg(parent),
        "forecast_status": "LIMITED",
        "calibration_status": CALIBRATION_STATUS,
        "data_freshness": None,
        "analysis_cutoff": str(analysis_cutoff) if analysis_cutoff not in (None, "") else None,
        "structural_mutation_allowed": False,
        "branches": [],
        "probability_sum": 0,
        "efficacy_tracking": {"prediction_id": None, "outcome_status": f"PENDING_{timeframe}_DATA", "calibration_ready": False},
    }
    df = _norm_df(df15)
    freshness = assess_timeframe_freshness(df, timeframe, analysis_cutoff, exchange=exchange)
    empty_base["data_freshness"] = freshness
    if freshness.get("status", "").startswith("BLOCKED_"):
        empty_base.update({"status": freshness["status"], "forecast_status": "BLOCKED", "reason": freshness.get("reason"), "branches": [], "probability_sum": 0})
        empty_base["efficacy_tracking"] = {"prediction_id": None, "outcome_status": "WITHHELD_FRESHNESS_GATE", "calibration_ready": False}
        return empty_base
    if df.empty or len(df) < 12:
        empty_base["reason"] = "At least 12 valid bars are required for the micro-forecast."
        return empty_base

    piv = _compress(_pivots(df, 2))
    close = float(df["Close"].iloc[-1])
    atr = _atr(df)
    direction_basis = "LATEST_CONFIRMED_PIVOT_TO_CUTOFF_CLOSE"
    # MFE used to equate the colour of the last candle (close vs prior close) with
    # the direction of the current micro-leg. That is not the same thing: a small
    # up-close candle can occur inside a larger downswing. Prefer a same-timeframe
    # SDE leg only when its endpoint is this bar's CLOSE and its origin reconciles
    # to an OHLC pivot; otherwise derive the close-side leg from the latest pivot.
    if isinstance(observed_sde_close_leg, Mapping):
        start_row = observed_sde_close_leg.get("start_pivot")
        sde_direction = str(observed_sde_close_leg.get("direction") or "").upper()
        if isinstance(start_row, Mapping) and sde_direction in {"UP", "DOWN"}:
            start_pivot = dict(start_row)
            prior_pivot = piv[-2] if len(piv) >= 2 else dict(start_row)
            direction = sde_direction
            direction_basis = "SDE_L1_LEG_RECONCILED_TO_CURRENT_CLOSE_AND_OHLC_ORIGIN"
        else:
            observed_sde_close_leg = None
    if not isinstance(observed_sde_close_leg, Mapping):
        if piv:
            origin = piv[-1]
            start_pivot = dict(origin)
            prior_pivot = dict(piv[-2]) if len(piv) >= 2 else dict(origin)
            delta = close - float(origin["price"])
            direction = "UP" if delta > 1e-9 else "DOWN" if delta < -1e-9 else "FLAT"
        else:
            # With no confirmed pivot, use a multi-bar displacement, not the last
            # single candle body. The result remains a provisional micro-leg.
            context_index = max(0, len(df) - min(6, len(df)))
            start_price = float(df["Close"].iloc[context_index])
            delta = close - start_price
            direction = "UP" if delta > 1e-9 else "DOWN" if delta < -1e-9 else "FLAT"
            start_pivot = {"index": context_index, "price": start_price,
                           "timestamp": str(df.iloc[context_index]["Timestamp"]), "type": "SYNTHETIC_CONTEXT"}
            prior_pivot = dict(start_pivot)
    if direction == "FLAT":
        empty_base.update({"status": "BLOCKED_DIRECTION_UNRESOLVED", "forecast_status": "BLOCKED",
                           "reason": "No directional displacement from the latest confirmed pivot to the cutoff close; target and invalidation geometry withheld."})
        return empty_base
    start_price = float(start_pivot["price"])
    leg_len = abs(close - start_price)
    if leg_len <= 0:
        leg_len = float(atr or max(abs(close - float(df["Close"].iloc[-5])), 0.0))
    baseline_lengths = []
    baseline_times = []
    if len(piv) >= 2:
        for a, b in zip(piv[-7:-1], piv[-6:]):
            d = abs(float(b["price"]) - float(a["price"]))
            t = abs(int(b["index"]) - int(a["index"]))
            if d > 0 and t > 0:
                baseline_lengths.append(d)
                baseline_times.append(t)
    median_len = float(np.median(baseline_lengths)) if baseline_lengths else float(leg_len or 1.0)
    median_time = max(2, int(round(float(np.median(baseline_times))))) if baseline_times else 4
    extension_ratio = leg_len / median_len if median_len else 1.0

    aligned = 0
    look = min(5, len(df) - 1)
    for i in range(1, look + 1):
        d = float(df["Close"].iloc[-i] - df["Close"].iloc[-i-1])
        if direction == "UP" and d > 0: aligned += 1
        if direction == "DOWN" and d < 0: aligned += 1
    momentum = aligned / look if look else 0.0

    if direction == "UP":
        continuation_lo = close + 0.618 * leg_len
        continuation_hi = close + 1.000 * leg_len
        pull_lo = close - 0.618 * leg_len
        pull_hi = close - 0.382 * leg_len
        invalid_trigger = start_price - (0.25 * (atr or leg_len))
    elif direction == "DOWN":
        continuation_lo = close - 1.000 * leg_len
        continuation_hi = close - 0.618 * leg_len
        pull_lo = close + 0.382 * leg_len
        pull_hi = close + 0.618 * leg_len
        invalid_trigger = start_price + (0.25 * (atr or leg_len))
    else:
        continuation_lo = continuation_hi = close
        pull_lo = pull_hi = close
        invalid_trigger = close

    base = {"primary": 0.56, "alternate": 0.30, "invalidation": 0.14}
    if momentum >= 0.60:
        base["primary"] += 0.05; base["alternate"] -= 0.03; base["invalidation"] -= 0.02
    elif momentum <= 0.40:
        base["primary"] -= 0.04; base["alternate"] += 0.03; base["invalidation"] += 0.01
    if extension_ratio >= 1.50:
        base["primary"] -= 0.06; base["alternate"] += 0.05; base["invalidation"] += 0.01
    if atr is not None and atr > 0 and leg_len <= 0.50 * atr:
        base["primary"] -= 0.03; base["invalidation"] += 0.03
    probs = _pct_normalize(base)

    supporting_mw = [dict(x) for x in (parent.get("supporting_monowaves") or []) if isinstance(x, Mapping)]
    latest_support = supporting_mw[-1] if supporting_mw else None
    support_conf = float(np.mean([float(x.get("confidence") or 0.0) for x in supporting_mw])) if supporting_mw else 0.0
    support_direction = str((latest_support or {}).get("direction") or "").upper()
    support_state = "UNAVAILABLE"
    support_reason = "No preserved SDE monowave context was attached to the scenario."
    if latest_support:
        latest_support_end = int(((latest_support.get("end") or {}).get("index", -1)))
        newest_micro = int((piv[-1].get("index", -1))) if piv else -1
        micro_direction = direction
        if newest_micro > latest_support_end and micro_direction in {"UP", "DOWN"} and support_direction in {"UP", "DOWN"} and micro_direction != support_direction:
            support_state = "WEAKENING"
            support_reason = "A newer micro pivot sequence is directionally opposed to the latest preserved structural monowave."
        elif newest_micro >= latest_support_end and micro_direction == support_direction:
            support_state = "REINFORCED"
            support_reason = "Current micro direction remains aligned with the latest preserved structural monowave."
        else:
            support_state = "STABLE"
            support_reason = "No new conflicting pivot has been established against the preserved structural monowave context."
    current_leg = _infer_current_leg(parent)
    latest_ts = str(df["Timestamp"].iloc[-1])
    pred_id = _hash_id(parent_id, latest_ts, direction, timeframe=timeframe, engine_version=engine_version)
    primary_time_lo, primary_time_hi = max(2, median_time // 2), max(3, int(round(median_time * 1.5)))
    alternate_time_lo, alternate_time_hi = 1, max(2, median_time)
    invalid_time_lo, invalid_time_hi = 1, 4
    # MFE micro geometry is read-only swing evidence, not a certified NEOWAVE label sequence.
    micro_points = []
    for i, pv in enumerate(piv[-8:], start=1):
        micro_points.append({
            "label": f"M{i}",
            "type": str(pv.get("type") or "PIVOT"),
            "price": float(pv.get("price")),
            "timestamp": str(pv.get("timestamp")),
            "index": int(pv.get("index", -1)),
            "role": "MICRO_PIVOT",
        })
    micro_points.append({
        "label": "CURRENT",
        "type": "CURRENT",
        "price": close,
        "timestamp": latest_ts,
        "index": int(len(df) - 1),
        "role": "MICRO_CURRENT",
    })
    origin_index = int(start_pivot.get("index", max(0, len(df) - 8)))
    origin_index = max(0, min(origin_index, len(df) - 1))
    leg_window = df.iloc[origin_index:]
    current_extreme = float(leg_window["High"].max()) if direction == "UP" else float(leg_window["Low"].min()) if direction == "DOWN" else close
    invalidation_buffer = float(0.25 * (atr or leg_len or max(abs(close) * 0.001, 0.01)))
    if direction == "UP":
        primary_inv_low, primary_inv_high = start_price - invalidation_buffer, start_price
        alternate_inv_low, alternate_inv_high = current_extreme, current_extreme + invalidation_buffer
        primary_trigger = f"{timeframe} close below primary invalidation zone {primary_inv_low:.2f}–{primary_inv_high:.2f}"
        alternate_trigger = f"{timeframe} close above alternate invalidation zone {alternate_inv_low:.2f}–{alternate_inv_high:.2f}"
    elif direction == "DOWN":
        primary_inv_low, primary_inv_high = start_price, start_price + invalidation_buffer
        alternate_inv_low, alternate_inv_high = current_extreme - invalidation_buffer, current_extreme
        primary_trigger = f"{timeframe} close above primary invalidation zone {primary_inv_low:.2f}–{primary_inv_high:.2f}"
        alternate_trigger = f"{timeframe} close below alternate invalidation zone {alternate_inv_low:.2f}–{alternate_inv_high:.2f}"
    else:
        primary_inv_low = alternate_inv_low = close - invalidation_buffer
        primary_inv_high = alternate_inv_high = close + invalidation_buffer
        primary_trigger = f"{timeframe} close outside neutral invalidation band {primary_inv_low:.2f}–{primary_inv_high:.2f}"
        alternate_trigger = primary_trigger
    # Forecast ETA is counted on the exchange's regular session calendar, not by
    # adding wall-clock minutes across market close, weekends or known holidays.
    forecast_anchor = latest_ts
    if analysis_cutoff not in (None, ""):
        cutoff_stamp = _timestamp_ist(analysis_cutoff)
        latest_stamp = _timestamp_ist(latest_ts)
        if cutoff_stamp is not None and latest_stamp is not None:
            forecast_anchor = max(cutoff_stamp, latest_stamp).isoformat()
    primary_window = _forecast_window(forecast_anchor, timeframe, primary_time_lo, primary_time_hi,
                                      median_bars=max(primary_time_lo, min(primary_time_hi, median_time)), exchange=exchange)
    alternate_window = _forecast_window(forecast_anchor, timeframe, alternate_time_lo, alternate_time_hi,
                                        median_bars=max(alternate_time_lo, min(alternate_time_hi, median_time)), exchange=exchange)
    invalid_window = _forecast_window(forecast_anchor, timeframe, invalid_time_lo, invalid_time_hi,
                                      median_bars=2, exchange=exchange)
    target_time_start, target_time_end = primary_window.get("start"), primary_window.get("end")
    alternate_time_start, alternate_time_end = alternate_window.get("start"), alternate_window.get("end")
    invalid_time_start, invalid_time_end = invalid_window.get("start"), invalid_window.get("end")
    # Final fail-closed assertion: every emitted forecast event must be strictly
    # later than the immutable cutoff (or the latest admitted bar if it is newer).
    cutoff_guard_anchor = _timestamp_ist(forecast_anchor)
    cutoff_guard_errors = []
    for _window_name, _window in (("PRIMARY", primary_window), ("ALTERNATE", alternate_window), ("INVALIDATION", invalid_window)):
        if _window.get("status") != "PASS":
            continue  # Unsupported calendar: renderer must display ETA WITHHELD.
        _window_start = _timestamp_ist(_window.get("start"))
        _window_end = _timestamp_ist(_window.get("end"))
        if cutoff_guard_anchor is None or _window_start is None or _window_end is None or _window_start <= cutoff_guard_anchor or _window_end <= cutoff_guard_anchor:
            cutoff_guard_errors.append(f"{_window_name}_EVENT_NOT_STRICTLY_AFTER_IMMUTABLE_ANCHOR")
    if cutoff_guard_errors:
        empty_base.update({"status": "BLOCKED_CUTOFF_RELATIVE_FORECAST", "forecast_status": "BLOCKED",
                           "reason": ";".join(cutoff_guard_errors), "forecast_cutoff_guard": {"status": "BLOCKED", "errors": cutoff_guard_errors, "anchor": forecast_anchor},
                           "branches": [], "probability_sum": 0,
                           "efficacy_tracking": {"prediction_id": None, "outcome_status": "WITHHELD_CUTOFF_GUARD", "calibration_ready": False}})
        return empty_base
    forecast_calendar = {
        "policy": "EXCHANGE_SESSION_AWARE_BAR_COUNT",
        "exchange": str(exchange or "NSE").upper(),
        "primary": primary_window,
        "alternate": alternate_window,
        "invalidation": invalid_window,
        "time_eta_authority": "CANDIDATE_EVIDENCE_ONLY",
    }

    evidence = {
        "bar_count": int(len(df)),
        "last_timestamp": latest_ts,
        "close": close,
        "atr14": atr,
        "direction": direction,
        "direction_basis": direction_basis,
        "current_leg_length": leg_len,
        "median_recent_leg_length": median_len,
        "extension_ratio_vs_recent_median": extension_ratio,
        "aligned_recent_bar_fraction": momentum,
        "pivot_count": int(len(piv)),
        "sde_monowave_context": {
            "status": support_state,
            "latest_monowave_id": latest_support.get("id") if latest_support else None,
            "latest_monowave_direction": support_direction or None,
            "supporting_monowave_count": len(supporting_mw),
            "supporting_monowave_confidence": round(support_conf, 8),
            "support_reason": support_reason,
            "structural_re_evaluation_triggered": support_state == "WEAKENING",
            "source": parent.get("sde_capability_version") or "SDE-1.0",
        },
        "micro_origin_price": start_price,
        "micro_origin_timestamp": str(start_pivot.get("timestamp")),
        "previous_pivot_price": float(prior_pivot.get("price")),
        "model": CALIBRATION_STATUS,
    }

    branches = [
        {
            "role": "PRIMARY",
            "direction": direction,
            "forecast_intent": "CONTINUATION",
            "structural_status": structural_status,
            "current_leg": current_leg,
            "next_event": "CONTINUATION_OF_CURRENT_MICRO_LEG" if direction != "FLAT" else "BREAKOUT_FROM_MICRO_RANGE",
            "target": {"low": float(min(continuation_lo, continuation_hi)), "high": float(max(continuation_lo, continuation_hi)), "basis": f"0.618–1.000 × current {timeframe} developing leg"},
            "time_window": {"bars": [primary_time_lo, primary_time_hi], "minutes": [primary_time_lo * bar_minutes, primary_time_hi * bar_minutes], "start": target_time_start, "end": target_time_end, "text": _time_text(primary_time_lo, primary_time_hi, bar_minutes, timeframe), "calendar_status": primary_window.get("status"), "calendar_metadata": primary_window.get("calendar_metadata"), "anchor": primary_window.get("anchor"), "nominal_trading_minutes": primary_window.get("nominal_trading_minutes", [primary_time_lo * bar_minutes, primary_time_hi * bar_minutes]), "elapsed_wall_clock_minutes_from_anchor": primary_window.get("elapsed_wall_clock_minutes_from_anchor"), "horizon_semantics": primary_window.get("horizon_semantics")},
            "probability": int(probs["primary"]),
            "confirmation_trigger": f"{timeframe} close beyond current micro-leg extreme in {direction} direction",
            "invalidation_trigger": primary_trigger,
            "invalidation_zone": {"low": float(primary_inv_low), "high": float(primary_inv_high), "basis": f"Micro-origin breach buffer on {timeframe}"},
            "evidence_status": "PROVISIONAL_FORECAST",
            "sde_support_state": support_state,
        },
        {
            "role": "ALTERNATE",
            "direction": ("DOWN" if direction == "UP" else "UP" if direction == "DOWN" else "UNRESOLVED"),
            "forecast_intent": "RETRACEMENT",
            "structural_status": structural_status,
            "current_leg": current_leg,
            "next_event": "CORRECTIVE_RETRACEMENT_OF_CURRENT_MICRO_LEG" if direction != "FLAT" else "RANGE_REJECTION",
            "target": {"low": float(min(pull_lo, pull_hi)), "high": float(max(pull_lo, pull_hi)), "basis": f"38.2–61.8% retracement of current {timeframe} developing leg"},
            "time_window": {"bars": [alternate_time_lo, alternate_time_hi], "minutes": [alternate_time_lo * bar_minutes, alternate_time_hi * bar_minutes], "start": alternate_time_start, "end": alternate_time_end, "text": _time_text(alternate_time_lo, alternate_time_hi, bar_minutes, timeframe), "calendar_status": alternate_window.get("status"), "calendar_metadata": alternate_window.get("calendar_metadata"), "anchor": alternate_window.get("anchor"), "nominal_trading_minutes": alternate_window.get("nominal_trading_minutes", [alternate_time_lo * bar_minutes, alternate_time_hi * bar_minutes]), "elapsed_wall_clock_minutes_from_anchor": alternate_window.get("elapsed_wall_clock_minutes_from_anchor"), "horizon_semantics": alternate_window.get("horizon_semantics")},
            "probability": int(probs["alternate"]),
            "confirmation_trigger": f"{timeframe} close reverses through the latest micro-swing after failing continuation",
            "invalidation_trigger": alternate_trigger,
            "invalidation_zone": {"low": float(alternate_inv_low), "high": float(alternate_inv_high), "basis": f"Continuation-break zone on {timeframe}"},
            "evidence_status": "PROVISIONAL_FORECAST",
            "sde_support_state": support_state,
        },
        {
            "role": "INVALIDATION_THIRD_BRANCH",
            "direction": ("DOWN" if direction == "UP" else "UP" if direction == "DOWN" else "UNRESOLVED"),
            "forecast_intent": "INVALIDATION_EVENT",
            "structural_status": structural_status,
            "current_leg": current_leg,
            "next_event": "PARENT_SCENARIO_MICRO_INVALIDATION_TRIGGERED",
            "target": None,
            "time_window": {"bars": [invalid_time_lo, invalid_time_hi], "minutes": [invalid_time_lo * bar_minutes, invalid_time_hi * bar_minutes], "start": invalid_time_start, "end": invalid_time_end, "text": _time_text(invalid_time_lo, invalid_time_hi, bar_minutes, timeframe), "calendar_status": invalid_window.get("status"), "calendar_metadata": invalid_window.get("calendar_metadata"), "anchor": invalid_window.get("anchor"), "nominal_trading_minutes": invalid_window.get("nominal_trading_minutes", [invalid_time_lo * bar_minutes, invalid_time_hi * bar_minutes]), "elapsed_wall_clock_minutes_from_anchor": invalid_window.get("elapsed_wall_clock_minutes_from_anchor"), "horizon_semantics": invalid_window.get("horizon_semantics")},
            "trigger": primary_trigger,
            "invalidation_zone": {"low": float(primary_inv_low), "high": float(primary_inv_high), "basis": f"Parent-scenario invalidation zone on {timeframe}"},
            "probability": int(probs["invalidation"]),
            "evidence_status": "PROVISIONAL_FORECAST",
            "sde_support_state": support_state,
        },
    ]

    consistency = _validate_branch_consistency(direction, close, start_price, current_extreme, branches, current_leg=current_leg, scenario=parent)
    if consistency.get("status") != "PASS":
        empty_base.update({"status": "BLOCKED_FORECAST_CONSISTENCY", "forecast_status": "BLOCKED",
                           "reason": ";".join(consistency.get("errors") or []),
                           "consistency_audit": consistency, "branches": [], "probability_sum": 0})
        return empty_base
    for branch in branches:
        branch["consistency_audit"] = {"status": "PASS", "direction": direction,
                                        "scenario_interpretation_checked": True,
                                        "event_role_semantics_checked": True,
                                        "invalidation_trigger_direction_checked": True,
                                        "target_geometry_checked": branch.get("role") in {"PRIMARY", "ALTERNATE"},
                                        "invalidation_geometry_checked": True}

    # Final fail-closed forecast integrity gate. In runtime-grade mode the expected
    # latest completed bar must be passed from the canonical ingestion manifest; the
    # system clock and the producer's legacy PASS flag are never substitutes.
    if enforce_forecast_integrity:
        anchor_time = str(latest_ts)
        anchor_record_id = f"{timeframe}:{anchor_time}"
        anchor_hash = canonical_anchor_sha256(
            anchor_price=close, anchor_time=anchor_time,
            anchor_source_timeframe=timeframe, anchor_source_record_id=anchor_record_id,
        )
        for branch in branches:
            old_window = branch.get("time_window") if isinstance(branch.get("time_window"), Mapping) else {}
            old_target = branch.get("target") if isinstance(branch.get("target"), Mapping) else None
            old_invalidation = branch.get("invalidation_zone") if isinstance(branch.get("invalidation_zone"), Mapping) else {}
            branch["forecast_integrity_original_target"] = dict(old_target) if old_target else None
            branch["forecast_integrity_original_time_window"] = dict(old_window)
            if not old_target:
                gate = {
                    "forecast_id": f"{parent_id}:{timeframe}:{branch.get('role')}",
                    "gate": "BLOCKED",
                    "target_gate": "BLOCKED",
                    "eta_gate": "BLOCKED",
                    "target": None,
                    "target_status": "WITHHELD_NO_TARGET_GEOMETRY",
                    "eta": None,
                    "eta_status": "WITHHELD_NO_TARGET_GEOMETRY",
                    "withheld_annotation": "TARGET_WITHHELD_NO_TARGET_GEOMETRY",
                    "direction_anchor_gate": "BLOCKED",
                    "freshness_gate": "BLOCKED",
                    "issues": [{"code": "TARGET_ABSENT_FOR_EVENT_ETA_GATE"},
                               {"code": "NON_TARGET_INVALIDATION_EVENT_REQUIRES_SEPARATE_GOVERNED_ETA_CONTRACT"}],
                }
            else:
                lo, hi = old_target.get("low"), old_target.get("high")
                inv_lo, inv_hi = old_invalidation.get("low"), old_invalidation.get("high")
                start_eta, end_eta = old_window.get("start"), old_window.get("end")
                intent = str(branch.get("forecast_intent") or "").upper()
                branch_direction = str(branch.get("direction") or "").upper()
                record = {
                    "forecast_id": f"{parent_id}:{timeframe}:{branch.get('role')}",
                    "source_timeframe": timeframe,
                    "scenario_intent": intent,
                    "current_leg_direction": direction,
                    "forecast_direction": branch_direction,
                    "anchor_price": close,
                    "anchor_time": anchor_time,
                    "anchor_source_timeframe": timeframe,
                    "anchor_source_record_id": anchor_record_id,
                    "anchor_payload_sha256": anchor_hash,
                    "analysis_cutoff": str(analysis_cutoff) if analysis_cutoff not in (None, "") else "",
                    "forecast_start": str(start_eta or ""),
                    "forecast_end": str(end_eta or ""),
                    "target_low": lo, "target_high": hi,
                    "invalidation_low": inv_lo, "invalidation_high": inv_hi,
                    "source_consistency_label": (branch.get("consistency_audit") or {}).get("status"),
                }
                gate = gate_before_emit(
                    record,
                    expected_latest_completed_bar=str(expected_latest_completed_bar) if expected_latest_completed_bar not in (None, "") else None,
                    historical_run=False,
                )
            branch["forecast_integrity_gate"] = gate
            branch["forecast_integrity_expected_latest_completed_bar"] = str(expected_latest_completed_bar) if expected_latest_completed_bar not in (None, "") else None
            # Target geometry/provenance and ETA freshness are independent outputs.
            # A valid target survives an unavailable ETA as a provisional, cutoff-bound
            # forecast; only target-specific integrity failure suppresses the target.
            target_gate_pass = (gate.get("target_gate", gate.get("direction_anchor_gate", gate.get("gate"))) == "PASS"
                                and isinstance(gate.get("target"), Mapping)
                                and gate["target"].get("low") is not None
                                and gate["target"].get("high") is not None)
            eta_gate_pass = gate.get("eta_gate", gate.get("gate")) == "PASS" and isinstance(gate.get("eta"), Mapping)
            if target_gate_pass:
                branch["target"] = dict(gate["target"])
                branch["target_status"] = gate.get("target_status") or "PROVISIONAL_NONCERTIFYING"
                branch.pop("target_withheld_reason", None)
            else:
                branch["target"] = None
                branch["target_status"] = gate.get("target_status") or "WITHHELD_TARGET_GEOMETRY_OR_PROVENANCE_FAILED"
                branch["target_withheld_reason"] = gate.get("withheld_annotation") or "TARGET_WITHHELD_GEOMETRY_OR_PROVENANCE_GATE"
            if eta_gate_pass:
                eta = gate.get("eta") or {}
                branch["time_window"] = {**dict(old_window), "start": eta.get("start"), "end": eta.get("end"),
                                          "calendar_status": "PASS", "integrity_gate_status": "PASS",
                                          "eta_status": "PASS"}
                branch["eta_status"] = "PASS"
                branch.pop("eta_withheld_reason", None)
            else:
                branch["time_window"] = {**dict(old_window), "start": None, "end": None,
                                          "calendar_status": gate.get("eta_status") or "ETA_WITHHELD_INTEGRITY_OR_FRESHNESS_GATE",
                                          "integrity_gate_status": "TARGET_PASS_ETA_BLOCKED" if target_gate_pass else "BLOCKED",
                                          "eta_status": gate.get("eta_status") or "WITHHELD"}
                branch["eta_status"] = gate.get("eta_status") or "WITHHELD"
                branch["eta_withheld_reason"] = gate.get("withheld_annotation") or "ETA_WITHHELD_FRESHNESS_OR_TIME_GATE"

    return {
        "engine": engine_version,
        "status": "ACTIVE",
        "timeframe": timeframe,
        "forecast_status": "ACTIVE",
        "consistency_gate_version": "SEMANTIC-CONSISTENCY-1.0",
        "parent_scenario_id": parent_id,
        "parent_classification": str(parent.get("classification") or "PRIMARY"),
        "structural_status": structural_status,
        "current_leg": current_leg,
        "current_leg_direction": direction,
        "current_leg_scope": "CURRENT_MICRO_LEG_NOT_PARENT_WAVE_ASSIGNMENT",
        "current_leg_direction_basis": direction_basis,
        "next_event": branches[0]["next_event"],
        "micro_wave_points": micro_points,
        "branches": branches,
        "sde_support_state": support_state,
        "sde_supporting_monowave_count": len(supporting_mw),
        "probability_sum": int(sum(x["probability"] for x in branches)),
        "probability_model": CALIBRATION_STATUS,
        "calibration_status": CALIBRATION_STATUS,
        "evidence": evidence,
        "data_freshness": freshness,
        "analysis_cutoff": str(analysis_cutoff) if analysis_cutoff not in (None, "") else None,
        "consistency_audit": consistency,
        "consistency_gate_version": "SEMANTIC-CONSISTENCY-1.0",
        "forecast_cutoff_guard": {"status": "PASS" if not cutoff_guard_errors else "BLOCKED", "errors": cutoff_guard_errors, "anchor": forecast_anchor, "strictly_after_anchor": True},
        "forecast_calendar": forecast_calendar,
        "efficacy_tracking": {
            "prediction_id": pred_id,
            "outcome_status": "OPEN",
            "calibration_ready": False,
            "evaluation_fields": ["top_branch_hit", "target_hit", "time_window_hit", "invalidation_hit", "brier_score", "log_loss"],
        },
        "structural_mutation_allowed": False,
        "certification_effect": "CANDIDATE_EVIDENCE_ONLY",
    }


def forecast_scenario(df15: pd.DataFrame | None, scenario: Mapping[str, Any], analysis_cutoff: Any = None, exchange: str = "NSE") -> dict[str, Any]:
    """Backward-compatible 15M MFE entry point; current forecasts require a cutoff."""
    return forecast_scenario_mtf(df15, scenario, TIMEFRAME, exchange=exchange, analysis_cutoff=analysis_cutoff)


def _latest_sde_current_leg(sde_evidence: Mapping[str, Any] | None, timeframe: str, analysis_cutoff: Any) -> dict[str, Any]:
    """Extract the latest same-timeframe L1 SDE leg, preferring an eligible developing leg."""
    ledgers = (sde_evidence or {}).get("timeframes") if isinstance(sde_evidence, Mapping) else None
    ledger = ledgers.get(str(timeframe).upper()) if isinstance(ledgers, Mapping) else None
    if not isinstance(ledger, Mapping):
        return {"status": "BLOCKED_SDE_TIMEFRAME_MISSING", "reason": "No SDE ledger exists for this MFE timeframe."}
    cutoff = _timestamp_ist(analysis_cutoff) if analysis_cutoff not in (None, "") else None
    last_raw = ledger.get("last_observed_bar_timestamp")
    last_stamp = _timestamp_ist(last_raw) if last_raw else None
    if cutoff is None or last_stamp is None or last_stamp > cutoff:
        return {"status": "BLOCKED_SDE_CUTOFF_OR_PROVENANCE", "last_observed_bar_timestamp": str(last_raw) if last_raw else None,
                "analysis_cutoff": cutoff.isoformat() if cutoff is not None else str(analysis_cutoff),
                "reason": "SDE current-leg provenance is missing, unparseable or later than the immutable cutoff."}
    allowed = MTF_BAR_MINUTES.get(str(timeframe).upper())
    if allowed is None or (cutoff - last_stamp).total_seconds() / 60.0 > allowed + 1e-6:
        return {"status": "BLOCKED_SDE_STALE", "last_observed_bar_timestamp": last_stamp.isoformat(),
                "analysis_cutoff": cutoff.isoformat(), "reason": "SDE timeframe ledger is stale relative to the immutable cutoff."}
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    l1 = levels.get("L1") if isinstance(levels.get("L1"), Mapping) else {}
    candidates: list[dict[str, Any]] = []
    for raw in l1.get("monowaves") or []:
        if not isinstance(raw, Mapping):
            continue
        a, b = raw.get("start"), raw.get("end")
        if not isinstance(a, Mapping) or not isinstance(b, Mapping):
            continue
        ta, tb = _timestamp_ist(a.get("timestamp") or a.get("date")), _timestamp_ist(b.get("timestamp") or b.get("date"))
        ap, bp = _finite(a.get("price", a.get("value"))), _finite(b.get("price", b.get("value")))
        if not ta or not tb or ap is None or bp is None or tb < ta or tb > cutoff:
            continue
        derived = "UP" if bp > ap else "DOWN" if bp < ap else "FLAT"
        declared = str(raw.get("direction") or derived).upper()
        candidates.append({"kind": "COMPLETED", "source_id": str(raw.get("id") or ""), "direction": derived,
                           "declared_direction": declared, "start": {"timestamp": ta.isoformat(), "price": ap},
                           "end": {"timestamp": tb.isoformat(), "price": bp}, "start_ts": ta, "end_ts": tb,
                           "source_timeframe": str(timeframe).upper(), "endpoint_geometry_status": "PASS" if declared == derived else "CONFLICT"})
    dev = ledger.get("developing_waves") if isinstance(ledger.get("developing_waves"), Mapping) else {}
    dev_rows = dev.get("L1") if isinstance(dev.get("L1"), list) else []
    for raw in dev_rows:
        if not isinstance(raw, Mapping):
            continue
        a = raw.get("start"); b = raw.get("current_extreme") or raw.get("end")
        if not isinstance(a, Mapping) or not isinstance(b, Mapping):
            continue
        ta, tb = _timestamp_ist(a.get("timestamp") or a.get("date")), _timestamp_ist(b.get("timestamp") or b.get("date"))
        ap, bp = _finite(a.get("price", a.get("value"))), _finite(b.get("price", b.get("value")))
        if not ta or not tb or ap is None or bp is None or tb < ta or tb > cutoff:
            continue
        derived = "UP" if bp > ap else "DOWN" if bp < ap else "FLAT"
        declared = str(raw.get("direction") or derived).upper()
        candidates.append({"kind": "DEVELOPING", "source_id": str(raw.get("id") or (a.get("pivot_id") or "")),
                           "direction": derived, "declared_direction": declared,
                           "start": {"timestamp": ta.isoformat(), "price": ap},
                           "end": {"timestamp": tb.isoformat(), "price": bp}, "start_ts": ta, "end_ts": tb,
                           "source_timeframe": str(timeframe).upper(), "endpoint_geometry_status": "PASS" if declared == derived else "CONFLICT"})
    if not candidates:
        return {"status": "BLOCKED_SDE_CURRENT_LEG_MISSING", "last_observed_bar_timestamp": last_stamp.isoformat(),
                "reason": "No valid same-timeframe L1 completed or developing monowave exists before cutoff."}
    candidates.sort(key=lambda x: (x["end_ts"], x["kind"] == "DEVELOPING"))
    selected = candidates[-1]
    return {"status": "PASS", "timeframe": str(timeframe).upper(), "ledger_last_observed_bar_timestamp": last_stamp.isoformat(),
            "last_observed_bar_age_minutes": round((cutoff - last_stamp).total_seconds() / 60.0, 3),
            "current_leg": {k: v for k, v in selected.items() if k not in {"start_ts", "end_ts"}},
            "candidate_count": len(candidates), "cutoff": cutoff.isoformat(),
            "structural_mutation_allowed": False}


def _validated_sde_close_leg(sde_evidence: Mapping[str, Any] | None, timeframe: str,
                              analysis_cutoff: Any, frame: pd.DataFrame | None) -> dict[str, Any] | None:
    """Return an SDE leg anchor only if both pivots map to OHLC and its end is the current CLOSE.

    An L1 leg ending at a bar HIGH/LOW is an intrabar extreme, not necessarily the
    close-side leg that MFE is forecasting from. Such a leg remains reconciliation
    evidence but must not overwrite the MFE close-side micro-leg direction.
    """
    sde = _latest_sde_current_leg(sde_evidence, timeframe, analysis_cutoff)
    if sde.get("status") != "PASS":
        return None
    leg = sde.get("current_leg") if isinstance(sde.get("current_leg"), Mapping) else {}
    normalized = _norm_df(frame)
    if normalized.empty:
        return None
    end = leg.get("end") if isinstance(leg.get("end"), Mapping) else {}
    start = leg.get("start") if isinstance(leg.get("start"), Mapping) else {}
    end_ts = _timestamp_ist(end.get("timestamp"))
    start_ts = _timestamp_ist(start.get("timestamp"))
    end_price = _finite(end.get("price"))
    start_price = _finite(start.get("price"))
    last_ts = _timestamp_ist(normalized["Timestamp"].iloc[-1])
    if not end_ts or not start_ts or end_price is None or start_price is None or end_ts != last_ts:
        return None
    if str(leg.get("endpoint_geometry_status")) == "CONFLICT":
        return None
    end_matches = None
    start_matches = None
    start_index = None
    for i, (_, row) in enumerate(normalized.iterrows()):
        row_ts = _timestamp_ist(row.get("Timestamp"))
        if row_ts == end_ts:
            close_price = _finite(row.get("Close"))
            if close_price is not None and abs(end_price - close_price) <= 1e-6:
                end_matches = "CLOSE"
        if row_ts == start_ts:
            vals = (("OPEN", _finite(row.get("Open"))), ("HIGH", _finite(row.get("High"))),
                    ("LOW", _finite(row.get("Low"))), ("CLOSE", _finite(row.get("Close"))))
            hits = [label for label, value in vals if value is not None and abs(start_price - value) <= 1e-6]
            if hits:
                start_matches = hits[0]
                start_index = i
    if end_matches != "CLOSE" or start_matches is None or start_index is None or start_index >= len(normalized) - 1:
        return None
    derived = "UP" if end_price > start_price else "DOWN" if end_price < start_price else "FLAT"
    if derived not in {"UP", "DOWN"} or str(leg.get("direction") or "").upper() != derived:
        return None
    return {"status": "PASS", "direction": derived,
            "start_pivot": {"index": start_index, "price": start_price,
                            "timestamp": start_ts.isoformat(), "type": start_matches},
            "end_timestamp": end_ts.isoformat(), "end_price": end_price,
            "source_id": leg.get("source_id"), "source_timeframe": str(timeframe).upper(),
            "basis": "SDE_L1_ENDPOINT_EQUALS_CURRENT_BAR_CLOSE_AND_ORIGIN_MATCHES_SAME_TIMEFRAME_OHLC"}


def _csea_scenario_row(csea_state: Mapping[str, Any] | None, scenario_id: str) -> dict[str, Any] | None:
    if not isinstance(csea_state, Mapping):
        return None
    rows = csea_state.get("scenario_registry") or csea_state.get("scenarios") or csea_state.get("hypotheses") or []
    if isinstance(rows, Mapping):
        rows = [dict(v, id=k) for k, v in rows.items() if isinstance(v, Mapping)]
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, Mapping) and str(row.get("id") or row.get("scenario_id") or "") == str(scenario_id):
            return dict(row)
    return None


def _reconcile_forecast_with_sde_csea(forecast: Mapping[str, Any], scenario: Mapping[str, Any],
                                      sde_evidence: Mapping[str, Any] | None, csea_state: Mapping[str, Any] | None,
                                      timeframe: str, frame: pd.DataFrame | None, analysis_cutoff: Any,
                                      *, strict: bool = True) -> dict[str, Any]:
    """Enforce same-timeframe SDE/MFE and CSEA-parent reconciliation before resolution emits branches."""
    out = deepcopy(dict(forecast))
    if not strict:
        out["cross_engine_reconciliation_audit"] = {"status": "NOT_RUN", "reason": "Strict cross-engine reconciliation disabled for diagnostic API use."}
        return out
    sid = str(scenario.get("id") or scenario.get("scenario_id") or out.get("parent_scenario_id") or "")
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    sde = _latest_sde_current_leg(sde_evidence, timeframe, analysis_cutoff)
    csea = _csea_scenario_row(csea_state, sid)
    if sde.get("status") != "PASS":
        errors.append({"code": sde.get("status", "BLOCKED_SDE_EVIDENCE"), "detail": sde.get("reason"), "evidence": sde})
    if csea is None:
        errors.append({"code": "CSEA_SCENARIO_ID_NOT_FOUND", "scenario_id": sid,
                       "detail": "MFE candidate cannot be reconciled to the canonical CSEA scenario registry."})
    else:
        source_family = str(scenario.get("pattern_family") or scenario.get("formation") or "").upper()
        csea_family = str(csea.get("pattern_family") or csea.get("formation") or "").upper()
        if source_family and csea_family and source_family != csea_family:
            errors.append({"code": "CSEA_PATTERN_FAMILY_MISMATCH", "scenario_family": source_family,
                           "csea_family": csea_family, "scenario_id": sid})
    direction_disagreement = None
    matched_bar = None
    end_price = None
    end_ts = None
    end_matches: list[str] = []
    if sde.get("status") == "PASS":
        leg = sde["current_leg"]
        mfe_direction = str(out.get("current_leg_direction") or "").upper()
        sde_direction = str(leg.get("direction") or "").upper()
        if str(leg.get("endpoint_geometry_status")) == "CONFLICT":
            errors.append({"code": "SDE_DECLARED_DIRECTION_DIFFERS_FROM_ENDPOINT_GEOMETRY",
                           "declared_direction": leg.get("declared_direction"), "derived_direction": sde_direction,
                           "sde_start": leg.get("start"), "sde_end": leg.get("end")})
        if mfe_direction not in {"UP", "DOWN"} or sde_direction not in {"UP", "DOWN"}:
            errors.append({"code": "MFE_OR_SDE_CURRENT_LEG_DIRECTION_UNRESOLVED", "mfe_direction": mfe_direction,
                           "sde_direction": sde_direction, "sde_current_leg": leg})
        elif mfe_direction != sde_direction:
            # Only a same-CLOSE disagreement is necessarily the same observed leg.
            # SDE endpoints can represent an intra-bar HIGH/LOW whose period-end
            # timestamp is shared with the later close-side movement.
            direction_disagreement = {"code": "SDE_MFE_CURRENT_LEG_DIRECTION_DISAGREEMENT",
                                      "mfe_direction": mfe_direction, "sde_direction": sde_direction,
                                      "sde_current_leg": leg,
                                      "mfe_last_timestamp": ((out.get("evidence") or {}).get("last_timestamp")),
                                      "mfe_close": ((out.get("evidence") or {}).get("close")),
                                      "mfe_micro_origin": ((out.get("evidence") or {}).get("micro_origin_price"))}
        # Both engines must use the same cutoff-bounded current bar. Allow only
        # one nominal timeframe interval for known provider close-stamp variance.
        mfe_ts = _timestamp_ist((out.get("evidence") or {}).get("last_timestamp"))
        sde_last_ts = _timestamp_ist(sde.get("ledger_last_observed_bar_timestamp"))
        tol = MTF_BAR_MINUTES.get(str(timeframe).upper(), 0)
        if not mfe_ts or not sde_last_ts or abs((mfe_ts - sde_last_ts).total_seconds()) > tol * 60 + 1e-6:
            errors.append({"code": "SDE_MFE_LAST_BAR_TIMESTAMP_MISMATCH", "mfe_last_timestamp": str((out.get("evidence") or {}).get("last_timestamp")),
                           "sde_last_observed_bar_timestamp": sde.get("ledger_last_observed_bar_timestamp"),
                           "allowed_difference_minutes": tol})
        normalized = _norm_df(frame)
        end_ts = _timestamp_ist((leg.get("end") or {}).get("timestamp"))
        end_price = _finite((leg.get("end") or {}).get("price"))
        if end_ts is None or end_price is None:
            errors.append({"code": "SDE_ENDPOINT_PRICE_OR_TIMESTAMP_MISSING", "sde_endpoint": leg.get("end")})
        elif mfe_ts is None or end_ts != mfe_ts:
            errors.append({"code": "SDE_MFE_CURRENT_ENDPOINT_TIMESTAMP_MISMATCH",
                           "sde_current_leg_kind": leg.get("kind"), "sde_endpoint": leg.get("end"),
                           "mfe_last_timestamp": mfe_ts.isoformat() if mfe_ts else None,
                           "difference_minutes": round(abs((end_ts - mfe_ts).total_seconds()) / 60.0, 6) if mfe_ts else None,
                           "reason": "Current SDE endpoint must map to the same admitted current bar before runtime-grade forecasts can be emitted."})
        if not normalized.empty and end_ts is not None:
            for _, row in normalized.iterrows():
                row_ts = _timestamp_ist(row.get("Timestamp"))
                if row_ts is not None and row_ts == end_ts:
                    matched_bar = row
                    break
        if matched_bar is None and end_ts is not None:
            errors.append({"code": "SDE_ENDPOINT_TIMESTAMP_NOT_PRESENT_IN_MFE_FRAME", "timeframe": timeframe,
                           "sde_endpoint": leg.get("end"), "mfe_last_timestamp": mfe_ts.isoformat() if mfe_ts else None})
        elif matched_bar is not None and end_price is not None:
            low, high = _finite(matched_bar.get("Low")), _finite(matched_bar.get("High"))
            close_price = _finite(matched_bar.get("Close"))
            open_price = _finite(matched_bar.get("Open"))
            if low is None or high is None or not (low - 1e-6 <= end_price <= high + 1e-6):
                errors.append({"code": "SDE_ENDPOINT_PRICE_OUTSIDE_MFE_BAR_RANGE", "timeframe": timeframe,
                               "sde_endpoint": leg.get("end"), "bar_low": low, "bar_high": high,
                               "bar_timestamp": str(matched_bar.get("Timestamp"))})
            else:
                end_matches = [name for name, value in (("OPEN", open_price), ("HIGH", high), ("LOW", low), ("CLOSE", close_price))
                               if value is not None and abs(end_price - value) <= 1e-6]
                if not end_matches:
                    errors.append({"code": "SDE_ENDPOINT_PRICE_NOT_RECONCILED_TO_MFE_OHLC",
                                   "timeframe": timeframe, "sde_endpoint": leg.get("end"),
                                   "bar": {"timestamp": str(matched_bar.get("Timestamp")), "open": open_price,
                                           "high": high, "low": low, "close": close_price}})
    # Validate the start pivot too. Current direction/leg shape cannot be reconciled
    # if the alleged SDE origin has no matching same-timeframe OHLC bar.
    if sde.get("status") == "PASS":
        leg = sde["current_leg"]
        start_obj = leg.get("start") if isinstance(leg.get("start"), Mapping) else {}
        start_ts = _timestamp_ist(start_obj.get("timestamp"))
        start_price = _finite(start_obj.get("price"))
        normalized_for_start = _norm_df(frame)
        start_row = None
        if start_ts is not None:
            for _, row in normalized_for_start.iterrows():
                if _timestamp_ist(row.get("Timestamp")) == start_ts:
                    start_row = row
                    break
        if start_ts is None or start_price is None or start_row is None:
            errors.append({"code": "SDE_CURRENT_LEG_START_TIMESTAMP_NOT_PRESENT_IN_MFE_FRAME",
                           "timeframe": timeframe, "sde_start": start_obj})
        else:
            start_values = (("OPEN", _finite(start_row.get("Open"))), ("HIGH", _finite(start_row.get("High"))),
                            ("LOW", _finite(start_row.get("Low"))), ("CLOSE", _finite(start_row.get("Close"))))
            start_hits = [name for name, value in start_values if value is not None and abs(start_price - value) <= 1e-6]
            if not start_hits:
                errors.append({"code": "SDE_CURRENT_LEG_START_PRICE_NOT_RECONCILED_TO_MFE_OHLC",
                               "timeframe": timeframe, "sde_start": start_obj,
                               "bar": {"timestamp": str(start_row.get("Timestamp")),
                                       "open": _finite(start_row.get("Open")), "high": _finite(start_row.get("High")),
                                       "low": _finite(start_row.get("Low")), "close": _finite(start_row.get("Close"))}})
        if direction_disagreement is not None:
            end_matches_close = "CLOSE" in end_matches
            if end_matches_close:
                errors.append({**direction_disagreement, "code": "SDE_MFE_CURRENT_LEG_DIRECTION_CONFLICT",
                               "reason": "Both legs terminate at the same current CLOSE but disagree in direction; direction must be reconciled before publication."})
            else:
                warnings.append({**direction_disagreement, "code": "SDE_MFE_DIRECTION_SCOPE_DIVERGENCE_INTRABAR_EXTREME",
                                 "reason": "SDE endpoint is an OHLC extreme other than the close; preserve the discrepancy as intra-bar/context evidence and forecast from the close-side MFE leg."})

    # Reconcile CEA/CSEA parent assignment separately from micro-leg slope. A
    # lower-degree leg may oppose a parent in general, but an MFE C-leg forecast
    # may not treat post-endpoint swings as the parent's C without extension proof.
    claimed_leg = str(out.get("current_leg") or "").upper()
    family = str((csea or scenario).get("pattern_family") or (csea or scenario).get("formation") or "").upper()
    if csea and family in {"ZIGZAG", "FLAT"} and re.search(r"\bC\b", claimed_leg):
        wm = csea.get("wave_map") if isinstance(csea.get("wave_map"), Mapping) else {}
        legs = wm.get("legs") if isinstance(wm.get("legs"), list) else []
        c_leg = next((x for x in reversed(legs) if isinstance(x, Mapping) and str(x.get("label") or "").strip().upper() in {"C", "WAVE C"}), None)
        if c_leg and isinstance(c_leg.get("start"), Mapping) and isinstance(c_leg.get("end"), Mapping) and sde.get("status") == "PASS":
            cp0 = _finite(c_leg["start"].get("price", c_leg["start"].get("value")))
            cp1 = _finite(c_leg["end"].get("price", c_leg["end"].get("value")))
            cts = _timestamp_ist(c_leg["end"].get("timestamp") or c_leg["end"].get("date"))
            sde_start_ts = _timestamp_ist((sde["current_leg"].get("start") or {}).get("timestamp"))
            sde_end_price = _finite((sde["current_leg"].get("end") or {}).get("price"))
            cutoff_ts = _timestamp_ist(analysis_cutoff)
            parent_tf = str(csea.get("timeframe") or "1D").upper()
            parent_tol = MTF_BAR_MINUTES.get(parent_tf, 1440)
            parent_age = ((cutoff_ts - cts).total_seconds() / 60.0) if cutoff_ts is not None and cts is not None else None
            c_dir = "UP" if cp0 is not None and cp1 is not None and cp1 > cp0 else "DOWN" if cp0 is not None and cp1 is not None and cp1 < cp0 else "UNKNOWN"
            extends = bool(cp1 is not None and sde_end_price is not None and ((c_dir == "UP" and sde_end_price > cp1) or (c_dir == "DOWN" and sde_end_price < cp1)))
            post_parent = bool(cts is not None and sde_start_ts is not None and sde_start_ts > cts)
            explicitly_developing = bool(c_leg.get("is_developing") is True or "DEVELOP" in str(c_leg.get("state") or c_leg.get("status") or c_leg.get("lifecycle") or "").upper())
            parent_unassigned = (post_parent and not extends and not explicitly_developing) or (parent_age is not None and parent_age > parent_tol + 1e-6 and not explicitly_developing and not extends)
            if parent_unassigned:
                warnings.append({"code": "SDE_CURRENT_LEG_UNASSIGNED_TO_CSEA_PARENT_C" if post_parent else "CSEA_PARENT_C_STALE_FOR_CURRENT_MICRO_FORECAST",
                                "scenario_id": sid, "historical_parent_wave_claim": out.get("current_leg"),
                                "parent_c_start": c_leg.get("start"), "parent_c_end": c_leg.get("end"),
                                "sde_current_leg": sde.get("current_leg"),
                                "parent_age_minutes": round(parent_age, 3) if parent_age is not None else None,
                                "parent_timeframe_tolerance_minutes": parent_tol,
                                "reason": "The historical C parent does not establish that the newest micro-leg belongs to C. The parent-linked C-wave/subwave projection remains blocked; this separately anchored MFE current-micro-leg forecast may proceed as non-certifying conditional evidence."})
                out["parent_wave_claim_before_reconciliation"] = out.get("current_leg")
                out["parent_assignment_status"] = "UNASSIGNED_TO_HISTORICAL_PARENT_C"
                out["current_leg"] = "UNASSIGNED_CURRENT_MICRO_LEG"
                out["current_leg_scope"] = "CURRENT_MICRO_LEG_INDEPENDENT_OF_UNRESOLVED_PARENT_ASSIGNMENT"
                for branch in out.get("branches") or []:
                    if isinstance(branch, dict):
                        branch["parent_wave_claim"] = out["parent_wave_claim_before_reconciliation"]
                        branch["current_leg"] = "UNASSIGNED_CURRENT_MICRO_LEG"
                        branch["current_leg_scope"] = "CURRENT_MICRO_LEG_INDEPENDENT_OF_UNRESOLVED_PARENT_ASSIGNMENT"
    audit = {"status": ("BLOCKED" if errors else "PASS_WITH_WARNINGS" if warnings else "PASS"), "engine": "SDE-CSEA-MFE-RECONCILIATION-1.2",
             "timeframe": str(timeframe).upper(), "scenario_id": sid, "errors": errors, "warnings": warnings,
             "sde_current_leg_evidence": sde, "csea_scenario_found": csea is not None,
             "endpoint_reconciliation_policy": "START_AND_END_TIMESTAMPS_MUST_MAP_TO_SAME_TIMEFRAME_OHLC; ENDPOINT_PRICE_MUST_MATCH_OHLC; CLOSE-ENDING_SDE_LEG_CAN_ANCHOR_MFE_DIRECTION; NON-CLOSE_EXTREME_IS_CONTEXT_NOT_CLOSE-LEG_DIRECTION",
             "mfe_current_leg": {"label": out.get("current_leg"), "direction": out.get("current_leg_direction"),
                                 "last_bar_timestamp": ((out.get("evidence") or {}).get("last_timestamp")),
                                 "close": ((out.get("evidence") or {}).get("close")),
                                 "micro_origin_timestamp": ((out.get("evidence") or {}).get("micro_origin_timestamp")),
                                 "micro_origin_price": ((out.get("evidence") or {}).get("micro_origin_price"))},
             "cutoff": str(analysis_cutoff) if analysis_cutoff is not None else None,
             "policy": "REQUIRE_ENDPOINT_AND_SCENARIO_IDENTITY_RECONCILIATION; DIRECTION_COMPARISON_REQUIRES_SAME_CLOSE-SIDE_LEG; HISTORICAL_PARENT_NONASSIGNMENT_BLOCKS_ONLY_PARENT-LINKED_C_PROJECTION; INDEPENDENT_MICRO_FORECAST_MAY_REMAIN_CONDITIONAL",
             "structural_mutation_allowed": False}
    out["cross_engine_reconciliation_audit"] = audit
    out["cross_engine_reconciliation_status"] = audit["status"]
    if errors:
        out.update({"status": "BLOCKED_CROSS_ENGINE_RECONCILIATION", "forecast_status": "BLOCKED",
                    "reason": ";".join(str(x.get("code")) for x in errors),
                    "branches": [], "probability_sum": 0, "target": None, "time_window": None,
                    "certification_effect": "NONE", "level_lock_effect": "NONE"})
    return out


def forecast_mtf_all(frames: Mapping[str, pd.DataFrame | None], scenarios: Sequence[Mapping[str, Any]],
                    timeframes: Sequence[str] = SUPPORTED_MTF_TIMEFRAMES, exchange: str = "NSE", analysis_cutoff: Any = None,
                    sde_evidence: Mapping[str, Any] | None = None, csea_state: Mapping[str, Any] | None = None,
                    strict_cross_engine_reconciliation: bool = False,
                    enforce_forecast_integrity: bool = False,
                    expected_latest_completed_bar: Any = None) -> dict[str, Any]:
    """Run the same non-certifying MFE scenario-resolution model across 15M/1H/3H/1D.

    Each timeframe is independently resolved. No timeframe may mutate canonical structure.
    Missing/insufficient frames remain explicitly limited.
    """
    rows = [dict(x) for x in scenarios if isinstance(x, Mapping)]
    tf_out: dict[str, Any] = {}
    for tf in timeframes:
        tfu = str(tf).upper()
        if tfu not in SUPPORTED_MTF_TIMEFRAMES:
            continue
        df = frames.get(tfu) if isinstance(frames, Mapping) else None
        if rows:
            # Reuse the exact candidate-set resolver while parameterizing the timeframe.
            close_leg_anchor = _validated_sde_close_leg(sde_evidence, tfu, analysis_cutoff, df) if strict_cross_engine_reconciliation else None
            forecasts = [forecast_scenario_mtf(df, s, tfu, exchange=exchange, analysis_cutoff=analysis_cutoff,
                                               observed_sde_close_leg=close_leg_anchor,
                                               enforce_forecast_integrity=enforce_forecast_integrity,
                                               expected_latest_completed_bar=(expected_latest_completed_bar.get(tfu) if isinstance(expected_latest_completed_bar, Mapping) else expected_latest_completed_bar))
                         for s in rows]
            if strict_cross_engine_reconciliation:
                forecasts = [_reconcile_forecast_with_sde_csea(fc, scenario, sde_evidence, csea_state, tfu, df,
                             analysis_cutoff, strict=True) for fc, scenario in zip(forecasts, rows)]
            else:
                for fc in forecasts:
                    fc.setdefault("cross_engine_reconciliation_audit", {"status": "NOT_RUN", "reason": "Call forecast_mtf_all with strict_cross_engine_reconciliation=True and SDE/CSEA evidence for runtime-grade forecasts."})
                    fc.setdefault("cross_engine_reconciliation_status", "NOT_RUN")
            active = [f for f in forecasts if f.get("status") == "ACTIVE"]
            by_id = {f["parent_scenario_id"]: f for f in forecasts}
            cross_engine_errors = [{"scenario_id": f.get("parent_scenario_id"), "audit": f.get("cross_engine_reconciliation_audit")}
                                   for f in forecasts if str(f.get("cross_engine_reconciliation_status") or "") == "BLOCKED"]
            all_cross_blocked = bool(forecasts) and not active and all(str(f.get("status", "")).startswith("BLOCKED_CROSS_ENGINE_RECONCILIATION") for f in forecasts)
            has_cross_warnings = any(str((f.get("cross_engine_reconciliation_audit") or {}).get("status") or "") == "PASS_WITH_WARNINGS" for f in forecasts)
            cross_audit_status = ("BLOCKED" if cross_engine_errors and not active else
                                  "PARTIAL_BLOCKED" if cross_engine_errors else
                                  "PASS_WITH_WARNINGS" if strict_cross_engine_reconciliation and has_cross_warnings else
                                  "PASS" if strict_cross_engine_reconciliation else "NOT_RUN")
            result = {
                "engine": ENGINE_VERSION if tfu == "15M" else MTF_ENGINE_VERSION,
                "status": "ACTIVE" if active else ("BLOCKED_CROSS_ENGINE_RECONCILIATION" if all_cross_blocked else (forecasts[0].get("status") if forecasts and all(str(f.get("status", "")).startswith("BLOCKED_") for f in forecasts) else f"LIMITED_NO_{tfu}")),
                "cross_engine_reconciliation_status": cross_audit_status,
                "cross_engine_reconciliation_audit": {"status": cross_audit_status,
                    "blocked_scenarios": cross_engine_errors, "blocked_scenario_count": len(cross_engine_errors),
                    "warning_scenarios": [{"scenario_id": f.get("parent_scenario_id"), "audit": f.get("cross_engine_reconciliation_audit")}
                                          for f in forecasts if str((f.get("cross_engine_reconciliation_audit") or {}).get("status") or "") == "PASS_WITH_WARNINGS"],
                    "policy": "ONLY_MATERIAL_ENDPOINT_OR_SEMANTIC_CONFLICTS_BLOCK; INTRABAR_DIRECTION_SCOPE_AND_UNASSIGNED_PARENT_WARNINGS_DO_NOT_BLOCK_INDEPENDENT_MICRO_FORECASTS"},
                "timeframe": tfu,
                "analysis_cutoff": str(analysis_cutoff) if analysis_cutoff not in (None, "") else None,
                "data_freshness": (forecasts[0].get("data_freshness") if forecasts else None),
                "forecast_count": len(forecasts),
                "active_count": len(active),
                "scenarios": forecasts,
                "by_scenario": by_id,
                "structural_mutation_allowed": False,
                "claim_boundary": f"{tfu} next-event scenario forecast only; not certification and not probability of parent count correctness/profit.",
                "calibration_status": CALIBRATION_STATUS,
            }
            if active:
                scored = []
                for idx, (row, fc) in enumerate(zip(rows, forecasts), start=1):
                    if fc.get("status") != "ACTIVE":
                        continue
                    score = _scenario_rank_score(row, fc)
                    scored.append((score, idx, row, fc))
                scored.sort(key=lambda x: (-x[0], int(_finite(x[2].get("rank")) or 999), str(x[3].get("parent_scenario_id"))))
                score_map = {x[3]["parent_scenario_id"]: x[0] for x in scored}
                scenario_probs = _pct_normalize(score_map)
                for rank_no, x in enumerate(scored, start=1):
                    x[3]["scenario_rank"] = rank_no
                    x[3]["scenario_score"] = round(x[0], 8)
                    x[3]["scenario_probability"] = int(scenario_probs.get(x[3]["parent_scenario_id"], 0))
                    x[3]["scenario_probability_model"] = f"STRUCTURAL_RANK_PLUS_{tfu}_COMPATIBILITY"
                top1 = scored[0]
                top2 = scored[1] if len(scored) > 1 else None
                remainder = scored[2:]
                if len(scored) >= 3:
                    rep = remainder[0]
                    primary_p = int(scenario_probs[top1[3]["parent_scenario_id"]])
                    alternate_p = int(scenario_probs[top2[3]["parent_scenario_id"]]) if top2 else 0
                    third_p = max(0, 100 - primary_p - alternate_p)
                    roles = {
                        "PRIMARY": _resolution_branch("PRIMARY", top1[2], top1[3], primary_p, [top1[3]["parent_scenario_id"]]),
                        "ALTERNATE": _resolution_branch("ALTERNATE", top2[2], top2[3], alternate_p, [top2[3]["parent_scenario_id"]]) if top2 else None,
                        "INVALIDATION_THIRD_BRANCH": _resolution_branch("INVALIDATION_THIRD_BRANCH", rep[2], rep[3], third_p, [x[3]["parent_scenario_id"] for x in remainder], aggregate=True),
                    }
                elif scored:
                    primary_p = int(scenario_probs[top1[3]["parent_scenario_id"]])
                    roles = {
                        "PRIMARY": _resolution_branch("PRIMARY", top1[2], top1[3], primary_p, [top1[3]["parent_scenario_id"]]),
                        "ALTERNATE": _resolution_branch("ALTERNATE", top2[2], top2[3], 100-primary_p, [top2[3]["parent_scenario_id"]]) if top2 else None,
                        "INVALIDATION_THIRD_BRANCH": None,
                    }
                else:
                    roles = {}
                # Attach the complete render geometry required by Pine to each selected role.
                role_items = []
                for role, branch in roles.items():
                    if not isinstance(branch, Mapping):
                        continue
                    sid = str(branch.get("scenario_id"))
                    fc = by_id.get(sid) or {}
                    item = dict(branch)
                    item["micro_wave_points"] = deepcopy(fc.get("micro_wave_points") or [])
                    primary_fc = fc.get("branches") or []
                    item["scenario_wave_geometry_status"] = "MICRO_PIVOT_PLUS_CURRENT_PRICE_TIME" if item["micro_wave_points"] else "NO_MICRO_GEOMETRY"
                    role_items.append((role, item))
                for role, item in role_items:
                    roles[role] = item
                result["scenario_resolution"] = {
                    "status": "ACTIVE",
                    "method": f"STRUCTURAL_RANK_PLUS_{tfu}_COMPATIBILITY",
                    "candidate_count": len(rows),
                    "scored_count": len(scored),
                    "selected_display_count": min(3, len(scored)),
                    "probability_sum": int(sum(int(v["probability"]) for v in roles.values() if isinstance(v, Mapping))),
                    "roles": roles,
                    "ranked_scenarios": [
                        {"scenario_id": x[3]["parent_scenario_id"], "rank": i + 1, "score": round(x[0], 8), "probability": int(scenario_probs.get(x[3]["parent_scenario_id"], 0)),
                         "pattern_family": str(x[2].get("pattern_family") or "UNRESOLVED"), "structural_status": str(x[3].get("structural_status") or "PROVISIONAL"),
                         "rank_trace": _scenario_rank_trace(x[2], x[3]),
                         "structural_fingerprint": _scenario_fingerprint(x[2])}
                        for i, x in enumerate(scored)
                    ],
                    "fingerprint_audit": _scenario_fingerprint_audit(scored),
                    "calibration_status": CALIBRATION_STATUS,
                    "claim_boundary": f"Top-level {tfu} PRIMARY/ALTERNATE/INVALIDATION_THIRD_BRANCH are ranked candidate-set probabilities; they are not parent-count correctness or profit probabilities.",
                }
            else:
                result["scenario_resolution"] = {"status": f"LIMITED_NO_{tfu}", "roles": {}, "probability_sum": 0, "method": f"NO_{tfu}_INPUT", "candidate_count": len(rows)}
        else:
            result = {
                "engine": ENGINE_VERSION if tfu == "15M" else MTF_ENGINE_VERSION,
                "status": "LIMITED_NO_SCENARIOS", "timeframe": tfu, "forecast_count": 0, "active_count": 0,
                "scenarios": [], "by_scenario": {}, "structural_mutation_allowed": False,
                "claim_boundary": f"{tfu} micro scenario forecast only; no structural certification.",
                "calibration_status": CALIBRATION_STATUS,
                "scenario_resolution": {"status": "LIMITED_NO_SCENARIOS", "roles": {}, "probability_sum": 0, "method": "NO_SCENARIOS", "candidate_count": 0},
            }
        tf_out[tfu] = result
    active_tfs = [tf for tf, r in tf_out.items() if r.get("status") == "ACTIVE"]
    has_cross_block = any(str(r.get("status") or "").startswith("BLOCKED_CROSS_ENGINE_RECONCILIATION") for r in tf_out.values())
    return {
        "engine": MTF_ENGINE_VERSION,
        "status": "ACTIVE" if active_tfs else ("BLOCKED_CROSS_ENGINE_RECONCILIATION" if strict_cross_engine_reconciliation and has_cross_block else "LIMITED"),
        "strict_cross_engine_reconciliation": bool(strict_cross_engine_reconciliation),
        "timeframes": tf_out,
        "active_timeframes": active_tfs,
        "supported_timeframes": list(SUPPORTED_MTF_TIMEFRAMES),
        "analysis_cutoff": str(analysis_cutoff) if analysis_cutoff not in (None, "") else None,
        "freshness_policy": "FAIL_CLOSED_IF_LATEST_COMPLETED_BAR_IS_MORE_THAN_ONE_TIMEFRAME_INTERVAL_BEHIND_EXPECTED_SESSION_CLOSE",
        "structural_mutation_allowed": False,
        "authority": "CANDIDATE_EVIDENCE_ONLY",
        "claim_boundary": "MTF micro-analysis ranks candidate scenarios independently at 15M/1H/3H/1D; it does not certify or mutate canonical NEOWAVE structure.",
    }


def _scenario_direction(parent: Mapping[str, Any]) -> str | None:
    value = str(parent.get("direction") or parent.get("trend_direction") or "").upper()
    if value in {"UP", "BULLISH", "LONG", "POSITIVE"}:
        return "UP"
    if value in {"DOWN", "BEARISH", "SHORT", "NEGATIVE"}:
        return "DOWN"
    return None


def _scenario_fingerprint(parent: Mapping[str, Any]) -> str:
    """Stable structural identity hint; absent geometry is explicitly not fingerprintable."""
    family = str(parent.get("pattern_family") or parent.get("formation") or "UNRESOLVED").upper()
    tf = str(parent.get("timeframe") or "UNKNOWN").upper()
    wm = parent.get("wave_map") if isinstance(parent.get("wave_map"), Mapping) else {}
    legs = wm.get("legs") if isinstance(wm.get("legs"), list) else []
    points = []
    for leg in legs:
        if not isinstance(leg, Mapping):
            continue
        endpoints = []
        for side in ("start", "end"):
            ep = leg.get(side) if isinstance(leg.get(side), Mapping) else {}
            try:
                price = round(float(ep.get("price", ep.get("value"))), 4)
            except Exception:
                price = None
            stamp = str(ep.get("timestamp") or ep.get("date") or "")
            endpoints.append((price, stamp))
        points.append((str(leg.get("label") or ""), tuple(endpoints)))
    if not points:
        eps = parent.get("endpoints") if isinstance(parent.get("endpoints"), list) else []
        for ep in eps:
            if not isinstance(ep, Mapping):
                continue
            try: price = round(float(ep.get("price", ep.get("value"))), 4)
            except Exception: price = None
            points.append(("", ((price, str(ep.get("timestamp") or ep.get("date") or "")),)))
    if not points:
        return "UNFINGERPRINTABLE"
    payload = json.dumps([family, tf, points], sort_keys=True, separators=(",", ":"))
    return "SF-" + sha256(payload.encode("utf-8")).hexdigest()[:16].upper()


def _scenario_rank_trace(parent: Mapping[str, Any], forecast: Mapping[str, Any]) -> dict[str, Any]:
    """Expose deterministic score inputs so similar probabilities are auditable."""
    rank_value = _finite(parent.get("rank"))
    rank = max(1.0, rank_value if rank_value is not None else 999.0)
    rank_prior = math.exp(-0.90 * (rank - 1.0)) if rank < 1000 else 0.01
    conf = _finite(parent.get("confidence"))
    conf_prior = max(0.0, min(1.0, conf / 100.0)) if conf is not None and conf > 0 else rank_prior
    micro_dir = str(forecast.get("current_leg_direction") or "").upper()
    scenario_dir = _scenario_direction(parent)
    direction_known = micro_dir in {"UP", "DOWN"} and scenario_dir in {"UP", "DOWN"}
    direction_multiplier = (1.15 if micro_dir == scenario_dir else 0.90) if direction_known else 0.85
    direction_status = ("ALIGNED" if micro_dir == scenario_dir else "MISALIGNED") if direction_known else "NOT_EVALUATED_MISSING_DIRECTION_EVIDENCE"
    leg = str(forecast.get("current_leg") or "").upper()
    developing_multiplier = 1.05 if micro_dir in {"UP", "DOWN"} and scenario_dir == micro_dir and (leg.endswith("W5 (DEVELOPING)") or leg.endswith("C (DEVELOPING)")) else 1.0
    family_multiplier = 0.96 if str(parent.get("pattern_family") or "").upper() == "TRIANGLE" and leg.startswith("E") else 1.0
    base_score = 0.70 * rank_prior + 0.20 * conf_prior + 0.10 * rank_prior
    traced_score = max(0.0001, float(base_score * direction_multiplier * developing_multiplier * family_multiplier))
    return {
        "structural_rank": rank_value, "rank_prior": round(rank_prior, 8),
        "micro_direction": micro_dir or "UNKNOWN", "scenario_direction": scenario_dir or "UNKNOWN",
        "direction_evidence_status": direction_status,
        "reported_confidence": conf, "confidence_prior": round(conf_prior, 8),
        "base_score": round(base_score, 8), "direction_compatibility_multiplier": direction_multiplier,
        "developing_C_or_W5_multiplier": developing_multiplier,
        "triangle_E_multiplier": family_multiplier,
        "reconstructed_score": round(traced_score, 8),
        "score_formula": "(0.80*rank_prior + 0.20*confidence_prior) * direction_multiplier * developing_C_or_W5_multiplier * triangle_E_multiplier; direction_multiplier=0.85 when either direction is unknown; floor 0.0001",
        "micro_evidence": {
            "timeframe": forecast.get("timeframe"),
            "data_freshness": forecast.get("data_freshness"),
            "last_timestamp": ((forecast.get("evidence") or {}).get("last_timestamp")),
            "momentum_aligned_fraction": ((forecast.get("evidence") or {}).get("aligned_recent_bar_fraction")),
            "extension_ratio": ((forecast.get("evidence") or {}).get("extension_ratio_vs_recent_median")),
            "atr14": ((forecast.get("evidence") or {}).get("atr14")),
            "pivot_count": ((forecast.get("evidence") or {}).get("pivot_count")),
        },
        "model_status": CALIBRATION_STATUS,
        "claim_boundary": "heuristic rank evidence; not a calibrated outcome/profit probability",
    }


def _scenario_fingerprint_audit(scored: Sequence[tuple[float, int, Mapping[str, Any], Mapping[str, Any]]]) -> dict[str, Any]:
    groups: dict[str, list[str]] = {}
    un = []
    for _, _, row, forecast in scored:
        fp = _scenario_fingerprint(row)
        sid = str(forecast.get("parent_scenario_id") or row.get("id") or "UNKNOWN")
        if fp == "UNFINGERPRINTABLE":
            un.append(sid)
        else:
            groups.setdefault(fp, []).append(sid)
    duplicates = [{"fingerprint": fp, "scenario_ids": ids} for fp, ids in sorted(groups.items()) if len(ids) > 1]
    return {
        "status": "AUDITABLE" if not un else "PARTIAL_GEOMETRY_UNAVAILABLE",
        "ranked_scenario_count": len(scored),
        "fingerprintable_scenario_count": len(scored) - len(un),
        "unique_structural_fingerprint_count": len(groups),
        "duplicate_geometry_groups": duplicates,
        "unfingerprintable_scenario_ids": un,
        "fingerprint_fields": ["pattern_family", "timeframe", "wave labels", "endpoint prices", "endpoint timestamps"],
        "policy": "AUDIT_DUPLICATES_WITHOUT_DELETING_CANONICAL_SCENARIO_REGISTRY_ENTRIES",
    }


def _scenario_rank_score(parent: Mapping[str, Any], forecast: Mapping[str, Any]) -> float:
    rank = _finite(parent.get("rank"))
    rank = max(1.0, rank if rank is not None else 999.0)
    # Structural rank is the primary prior. A reported confidence, when present,
    # provides a bounded secondary prior without becoming certification evidence.
    rank_prior = math.exp(-0.90 * (rank - 1.0)) if rank < 1000 else 0.01
    conf = _finite(parent.get("confidence"))
    conf_prior = max(0.0, min(1.0, conf / 100.0)) if conf is not None and conf > 0 else rank_prior
    score = 0.70 * rank_prior + 0.20 * conf_prior + 0.10 * rank_prior

    micro_dir = str(forecast.get("current_leg_direction") or "").upper()
    scenario_dir = _scenario_direction(parent)
    if micro_dir in {"UP", "DOWN"} and scenario_dir in {"UP", "DOWN"}:
        score *= 1.15 if micro_dir == scenario_dir else 0.90
    else:
        # Missing directional evidence must not be scored as confirmed alignment.
        score *= 0.85

    family = str(parent.get("pattern_family") or "").upper()
    leg = str(forecast.get("current_leg") or "").upper()
    if micro_dir in {"UP", "DOWN"} and scenario_dir == micro_dir and (leg.endswith("W5 (DEVELOPING)".upper()) or leg.endswith("C (DEVELOPING)".upper())):
        score *= 1.05
    if family == "TRIANGLE" and leg.startswith("E"):
        score *= 0.96
    return max(0.0001, float(score))


def _resolution_branch(role: str, scenario: Mapping[str, Any], forecast: Mapping[str, Any],
                       probability: int, covered_ids: Sequence[str], *, aggregate: bool = False) -> dict[str, Any]:
    primary = next((b for b in forecast.get("branches") or [] if isinstance(b, Mapping) and b.get("role") == "PRIMARY"), None) or {}
    alternate = next((b for b in forecast.get("branches") or [] if isinstance(b, Mapping) and b.get("role") == "ALTERNATE"), None) or {}
    invalid = next((b for b in forecast.get("branches") or [] if isinstance(b, Mapping) and b.get("role") == "INVALIDATION_THIRD_BRANCH"), None) or {}
    selected_geometry = alternate if role == "ALTERNATE" else invalid if role == "INVALIDATION_THIRD_BRANCH" else primary
    sid = str(forecast.get("parent_scenario_id") or scenario.get("id") or "?")
    branch = {
        "role": role,
        "scenario_id": sid,
        "covered_scenarios": list(covered_ids),
        "prediction_id": (forecast.get("efficacy_tracking") or {}).get("prediction_id"),
        "structural_status": str(forecast.get("structural_status") or "PROVISIONAL"),
        "current_leg": str(forecast.get("current_leg") or "UNRESOLVED"),
        "next_event": (
            "OTHER_REMAINING_PROVISIONAL_SCENARIOS" if aggregate else str(selected_geometry.get("next_event") or "NEXT_MICRO_EVENT")
        ),
        # Aggregate residual branches cover heterogeneous scenarios; borrowing
        # one representative scenario's target would imply false universality.
        "target": None if aggregate else (deepcopy(selected_geometry.get("target")) if selected_geometry.get("target") is not None else None),
        "time_window": deepcopy(selected_geometry.get("time_window") or (primary.get("time_window") or {})),
        "invalidation_zone": None if aggregate else deepcopy(selected_geometry.get("invalidation_zone") or invalid.get("invalidation_zone") or primary.get("invalidation_zone") or {}),
        "micro_wave_points": deepcopy(forecast.get("micro_wave_points") or []),
        "probability": int(probability),
        "evidence_status": "PROVISIONAL_SCENARIO_RESOLUTION",
        # Preserve forecast validation evidence through role resolution; omission
        # here previously caused the report to render consistency=NOT_RECORDED.
        "consistency_audit": deepcopy(forecast.get("consistency_audit") or {}),
        "forecast_cutoff_guard": deepcopy(forecast.get("forecast_cutoff_guard") or {}),
        "data_freshness": deepcopy(forecast.get("data_freshness") or {}),
        "probability_model": forecast.get("probability_model") or forecast.get("calibration_status") or CALIBRATION_STATUS,
        "forecast_integrity_gate": deepcopy(selected_geometry.get("forecast_integrity_gate") or {}),
        "forecast_integrity_expected_latest_completed_bar": selected_geometry.get("forecast_integrity_expected_latest_completed_bar"),
        "target_withheld_reason": selected_geometry.get("target_withheld_reason"),
    }
    if aggregate:
        branch["trigger"] = "NO_UNIVERSAL_INVALIDATION_ZONE; residual provisional scenarios require individual resolution"
        branch["invalidation_basis"] = "NO_UNIVERSAL_INVALIDATION_ZONE"
        branch["target_basis"] = "REPRESENTATIVE_REMAINING_SCENARIO_NOT_A_UNIVERSAL_TARGET"
        branch["time_window_basis"] = "REPRESENTATIVE_REMAINING_SCENARIO_NOT_A_UNIVERSAL_TIME_WINDOW"
    else:
        branch["confirmation_trigger"] = selected_geometry.get("confirmation_trigger")
        branch["invalidation_trigger"] = selected_geometry.get("invalidation_trigger")
        branch["target_basis"] = (selected_geometry.get("target") or {}).get("basis") if isinstance(selected_geometry.get("target"), Mapping) else None
    return branch


def forecast_all(df15: pd.DataFrame | None, scenarios: Sequence[Mapping[str, Any]], exchange: str = "NSE", analysis_cutoff: Any = None) -> dict[str, Any]:
    rows = [dict(x) for x in scenarios if isinstance(x, Mapping)]
    forecasts = [forecast_scenario_mtf(df15, s, TIMEFRAME, exchange=exchange, analysis_cutoff=analysis_cutoff) for s in rows]
    by_id = {f["parent_scenario_id"]: f for f in forecasts}
    active = [f for f in forecasts if f.get("status") == "ACTIVE"]
    result = {
        "engine": ENGINE_VERSION,
        "status": "ACTIVE" if active else "LIMITED_NO_15M",
        "timeframe": TIMEFRAME,
        "forecast_count": len(forecasts),
        "active_count": len(active),
        "scenarios": forecasts,
        "by_scenario": by_id,
        "structural_mutation_allowed": False,
        "claim_boundary": "15M next-event scenario forecast only; not certification and not probability of parent count correctness/profit.",
        "calibration_status": CALIBRATION_STATUS,
    }
    if not active:
        result["scenario_resolution"] = {
            "status": "LIMITED_NO_15M", "roles": {}, "probability_sum": 0,
            "method": "NO_15M_INPUT", "candidate_count": len(rows),
        }
        return result

    scored = []
    for idx, (row, fc) in enumerate(zip(rows, forecasts), start=1):
        if fc.get("status") != "ACTIVE":
            continue
        score = _scenario_rank_score(row, fc)
        scored.append((score, idx, row, fc))
    scored.sort(key=lambda x: (-x[0], int(_finite(x[2].get("rank")) or 999), str(x[3].get("parent_scenario_id"))))

    score_map = {item[3]["parent_scenario_id"]: item[0] for item in scored}
    total_score = sum(score_map.values()) or 1.0
    scenario_probs = _pct_normalize(score_map)
    for score, idx, row, fc in scored:
        sid = fc["parent_scenario_id"]
        fc["scenario_rank"] = int(idx)
        fc["scenario_score"] = round(score, 8)
        fc["scenario_probability"] = int(scenario_probs.get(sid, 0))
        fc["scenario_probability_model"] = "STRUCTURAL_RANK_PLUS_15M_COMPATIBILITY"

    ranked = scored
    top1 = ranked[0]
    top2 = ranked[1] if len(ranked) > 1 else None
    remainder = ranked[2:]
    remainder_prob = int(sum(scenario_probs.get(x[3]["parent_scenario_id"], 0) for x in remainder))
    # Integer normalization can leave a one-point residue if the top-two consume all
    # probability. The third branch is still retained as the explicit residual bucket.
    if len(ranked) >= 3:
        rep = remainder[0]
        covered = [x[3]["parent_scenario_id"] for x in remainder]
        primary_p = int(scenario_probs[top1[3]["parent_scenario_id"]])
        alternate_p = int(scenario_probs[top2[3]["parent_scenario_id"]]) if top2 else 0
        third_p = max(0, 100 - primary_p - alternate_p)
        roles = {
            "PRIMARY": _resolution_branch("PRIMARY", top1[2], top1[3], primary_p, [top1[3]["parent_scenario_id"]]),
            "ALTERNATE": _resolution_branch("ALTERNATE", top2[2], top2[3], alternate_p, [top2[3]["parent_scenario_id"]]) if top2 else None,
            "INVALIDATION_THIRD_BRANCH": _resolution_branch("INVALIDATION_THIRD_BRANCH", rep[2], rep[3], third_p, covered, aggregate=True),
        }
    else:
        primary_p = int(scenario_probs[top1[3]["parent_scenario_id"]]) if ranked else 0
        third_p = max(0, 100 - primary_p)
        roles = {
            "PRIMARY": _resolution_branch("PRIMARY", top1[2], top1[3], primary_p, [top1[3]["parent_scenario_id"]]),
            "ALTERNATE": _resolution_branch("ALTERNATE", top2[2], top2[3], third_p, [top2[3]["parent_scenario_id"]]) if top2 else None,
            "INVALIDATION_THIRD_BRANCH": None,
        }

    result["scenario_resolution"] = {
        "status": "ACTIVE",
        "method": "STRUCTURAL_RANK_PLUS_15M_COMPATIBILITY",
        "candidate_count": len(rows),
        "scored_count": len(ranked),
        "selected_display_count": min(3, len(ranked)),
        "probability_sum": int(sum(int(v["probability"]) for v in roles.values() if isinstance(v, Mapping))),
        "roles": roles,
        "ranked_scenarios": [
            {"scenario_id": x[3]["parent_scenario_id"], "rank": i + 1, "score": round(x[0], 8), "probability": int(scenario_probs.get(x[3]["parent_scenario_id"], 0)),
             "pattern_family": str(x[2].get("pattern_family") or "UNRESOLVED"), "structural_status": str(x[3].get("structural_status") or "PROVISIONAL"),
             "rank_trace": _scenario_rank_trace(x[2], x[3]), "structural_fingerprint": _scenario_fingerprint(x[2])}
            for i, x in enumerate(ranked)
        ],
        "fingerprint_audit": _scenario_fingerprint_audit(ranked),
        "calibration_status": CALIBRATION_STATUS,
        "claim_boundary": "Top-level PRIMARY/ALTERNATE/INVALIDATION_THIRD_BRANCH are ranked scenario probabilities across the emitted structural candidate set; they are not parent-count correctness or profit probabilities.",
    }
    return result
