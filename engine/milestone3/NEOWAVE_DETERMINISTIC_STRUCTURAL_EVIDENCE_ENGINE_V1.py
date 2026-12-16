#!/usr/bin/env python3
"""NEOWAVE Deterministic Structural Evidence Engine (DSEE-1.0).

Purpose
-------
Build a reproducible, non-interpretive structural evidence ledger from canonical
completed OHLC bars. DSEE does NOT assign NeoWave labels, degree, pattern family,
R1-R7 identifiers, scenarios, targets, or invalidation levels. It exists to make
all upstream structural reasoning auditable and reproducible.

Deterministic outputs
---------------------
- canonical bar validation and stable sorting
- gap/open-gap / inside / outside / higher-range / lower-range classification
- same-bar high/low-order ambiguity flags for outside bars
- strict three-bar pivot candidates (no tie-breaking by invention)
- alternating swing-candidate ledger from confirmed pivots
- price/time/log geometry for each candidate swing
- stable SHA-256 hashes for bars, events and swing ledger

Any ambiguous condition remains explicit; DSEE never chooses an intrabar high/low
order that OHLC data cannot prove.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional

import numpy as np
import pandas as pd

DSEE_VERSION = "DSEE-1.0"
REQ = ["Open", "High", "Low", "Close"]
TIME_CANDIDATES = ["CandleEnd", "Timestamp", "Datetime", "CandleStart", "Date", "TradeDate"]


def _json_hash(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _time_col(df: pd.DataFrame) -> Optional[str]:
    return next((c for c in TIME_CANDIDATES if c in df.columns), None)


def _f(v) -> Optional[float]:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _canonical(df: pd.DataFrame) -> tuple[pd.DataFrame, List[str]]:
    issues: List[str] = []
    if df is None or df.empty:
        return pd.DataFrame(), ["NO_BARS"]
    x = df.copy()
    tc = _time_col(x)
    if not tc:
        return pd.DataFrame(), ["TIMESTAMP_COLUMN_MISSING"]
    x[tc] = pd.to_datetime(x[tc], errors="coerce")
    if x[tc].isna().any():
        issues.append("INVALID_TIMESTAMP_ROWS_DROPPED")
        x = x[x[tc].notna()].copy()
    for c in REQ:
        if c not in x.columns:
            return pd.DataFrame(), [f"COLUMN_MISSING:{c}"]
        x[c] = pd.to_numeric(x[c], errors="coerce")
    bad_num = x[REQ].isna().any(axis=1)
    if bad_num.any():
        issues.append("NON_NUMERIC_OHLC_ROWS_DROPPED")
        x = x[~bad_num].copy()
    x = x.sort_values(tc, kind="mergesort")
    dup = x[tc].duplicated(keep=False)
    if dup.any():
        issues.append("DUPLICATE_TIMESTAMPS_BLOCKED")
        return pd.DataFrame(), issues
    invalid = (x["High"] < x[["Open", "Close", "Low"]].max(axis=1)) | (x["Low"] > x[["Open", "Close", "High"]].min(axis=1))
    if invalid.any():
        issues.append("INVALID_OHLC_ENVELOPE_BLOCKED")
        return pd.DataFrame(), issues
    x = x.reset_index(drop=True)
    x.attrs["time_col"] = tc
    return x, issues


def _bar_relation(prev: Mapping[str, Any], cur: Mapping[str, Any]) -> Dict[str, Any]:
    ph, pl, pc = _f(prev["High"]), _f(prev["Low"]), _f(prev["Close"])
    o, h, l, c = (_f(cur[k]) for k in ("Open", "High", "Low", "Close"))
    full_gap_up = l is not None and ph is not None and l > ph
    full_gap_down = h is not None and pl is not None and h < pl
    open_gap_up = o is not None and ph is not None and o > ph
    open_gap_down = o is not None and pl is not None and o < pl
    outside = h > ph and l < pl
    inside = h <= ph and l >= pl
    if full_gap_up:
        rel = "FULL_GAP_UP"
    elif full_gap_down:
        rel = "FULL_GAP_DOWN"
    elif outside:
        rel = "OUTSIDE"
    elif inside:
        rel = "INSIDE"
    elif h > ph and l >= pl:
        rel = "HIGHER_RANGE"
    elif l < pl and h <= ph:
        rel = "LOWER_RANGE"
    else:
        rel = "OVERLAP"
    return {
        "relation": rel,
        "open_gap_up": bool(open_gap_up),
        "open_gap_down": bool(open_gap_down),
        "full_gap_up": bool(full_gap_up),
        "full_gap_down": bool(full_gap_down),
        "outside_bar": bool(outside),
        "inside_bar": bool(inside),
        "intrabar_high_low_order_ambiguous": bool(outside),
        "close_direction_vs_prior": "UP" if c > pc else "DOWN" if c < pc else "FLAT",
    }


def _strict_pivots(x: pd.DataFrame, tc: str) -> List[Dict[str, Any]]:
    pivots: List[Dict[str, Any]] = []
    if len(x) < 3:
        return pivots
    for i in range(1, len(x)-1):
        prev, cur, nxt = x.iloc[i-1], x.iloc[i], x.iloc[i+1]
        hi = cur.High > prev.High and cur.High > nxt.High
        lo = cur.Low < prev.Low and cur.Low < nxt.Low
        if hi and lo:
            # This can occur on an extreme outside bar. OHLC cannot establish order.
            pivots.append({"index": i, "timestamp": str(cur[tc]), "type": "DUAL_EXTREMA_AMBIGUOUS", "high": float(cur.High), "low": float(cur.Low), "resolved": False})
        elif hi:
            pivots.append({"index": i, "timestamp": str(cur[tc]), "type": "HIGH", "price": float(cur.High), "resolved": True})
        elif lo:
            pivots.append({"index": i, "timestamp": str(cur[tc]), "type": "LOW", "price": float(cur.Low), "resolved": True})
    return pivots


def _alternate_pivots(pivots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deterministically compress consecutive same-type pivots by retaining the more extreme one.

    Ambiguous dual-extrema rows are never forced into the alternating ledger.
    """
    rows = [dict(p) for p in pivots if p.get("type") in {"HIGH", "LOW"} and p.get("resolved")]
    out: List[Dict[str, Any]] = []
    for p in rows:
        if not out or out[-1]["type"] != p["type"]:
            out.append(p)
            continue
        if p["type"] == "HIGH" and p["price"] > out[-1]["price"]:
            out[-1] = p
        elif p["type"] == "LOW" and p["price"] < out[-1]["price"]:
            out[-1] = p
    return out


def _swing_ledger(x: pd.DataFrame, tc: str, pivots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    p = _alternate_pivots(pivots)
    out: List[Dict[str, Any]] = []
    for n, (a, b) in enumerate(zip(p, p[1:]), 1):
        pa, pb = float(a["price"]), float(b["price"])
        ta, tb = pd.Timestamp(a["timestamp"]), pd.Timestamp(b["timestamp"])
        bars = int(b["index"] - a["index"])
        direction = "UP" if pb > pa else "DOWN" if pb < pa else "FLAT"
        out.append({
            "candidate_id": f"S{n}",
            "start_pivot_type": a["type"], "end_pivot_type": b["type"],
            "start_index": int(a["index"]), "end_index": int(b["index"]),
            "start_timestamp": str(ta), "end_timestamp": str(tb),
            "start_price": pa, "end_price": pb, "direction": direction,
            "price_length_abs": abs(pb-pa),
            "price_change_pct": ((pb/pa)-1.0)*100.0 if pa else None,
            "log_price_length_abs": abs(math.log(pb/pa)) if pa > 0 and pb > 0 else None,
            "duration_bars": bars,
            "duration_seconds": max(0.0, (tb-ta).total_seconds()),
            "structural_authority": "CANDIDATE_EVIDENCE_ONLY",
        })
    return out


def analyze_frame(df: pd.DataFrame, timeframe: str) -> Dict[str, Any]:
    x, issues = _canonical(df)
    if x.empty:
        return {"engine": DSEE_VERSION, "timeframe": timeframe, "status": "BLOCKED", "issues": issues,
                "structural_mutation_allowed": False, "canonical_wave_labels_created": False}
    tc = x.attrs["time_col"]
    events = []
    for i in range(len(x)):
        row = x.iloc[i]
        base = {"index": i, "timestamp": str(row[tc]), "open": float(row.Open), "high": float(row.High), "low": float(row.Low), "close": float(row.Close)}
        if i == 0:
            base.update({"relation": "FIRST_BAR", "intrabar_high_low_order_ambiguous": False})
        else:
            base.update(_bar_relation(x.iloc[i-1], row))
        events.append(base)
    pivots = _strict_pivots(x, tc)
    swings = _swing_ledger(x, tc, pivots)
    ambiguity_count = sum(1 for e in events if e.get("intrabar_high_low_order_ambiguous")) + sum(1 for p in pivots if p.get("type") == "DUAL_EXTREMA_AMBIGUOUS")
    bar_min = [{"t": e["timestamp"], "o": e["open"], "h": e["high"], "l": e["low"], "c": e["close"]} for e in events]
    result = {
        "engine": DSEE_VERSION, "timeframe": timeframe, "status": "PASS_WITH_AMBIGUITIES" if ambiguity_count else "PASS",
        "bars": len(x), "issues": issues, "ambiguity_count": ambiguity_count,
        "bar_relation_ledger": events, "pivot_candidates": pivots, "swing_candidates": swings,
        "hashes": {"canonical_bars_sha256": _json_hash(bar_min), "events_sha256": _json_hash(events), "swings_sha256": _json_hash(swings)},
        "policy": {
            "pivot_policy": "STRICT_3_BAR_EXTREMUM_NO_TIE_INFERENCE",
            "same_bar_policy": "OUTSIDE_OR_DUAL_EXTREMA_REMAINS_AMBIGUOUS",
            "same_type_pivot_policy": "KEEP_MORE_EXTREME",
            "input_order_policy": "STABLE_SORT_BY_TIMESTAMP;_DUPLICATES_BLOCK",
        },
        "structural_mutation_allowed": False,
        "canonical_wave_labels_created": False,
        "claim_boundary": "Deterministic OHLC evidence only; not canonical NeoWave monowave/R1-R7/pattern recognition.",
    }
    result["determinism_sha256"] = _json_hash({k: result[k] for k in ("timeframe", "bar_relation_ledger", "pivot_candidates", "swing_candidates", "policy")})
    return result


def analyze(frames: Mapping[str, pd.DataFrame]) -> Dict[str, Any]:
    tf = {}
    for name in ["1M", "1W", "1D", "3H", "1H"]:
        df = frames.get(name)
        if isinstance(df, pd.DataFrame) and not df.empty:
            tf[name] = analyze_frame(df, name)
    blocked = [k for k,v in tf.items() if v.get("status") == "BLOCKED"]
    payload = {
        "engine": DSEE_VERSION,
        "status": "BLOCKED" if blocked else "PASS_WITH_AMBIGUITIES" if any(v.get("ambiguity_count",0) for v in tf.values()) else "PASS",
        "timeframes": tf,
        "blocked_timeframes": blocked,
        "structural_mutation_allowed": False,
        "canonical_wave_labels_created": False,
        "claim_boundary": "Preconstruction evidence only; canonical structural interpretation remains upstream.",
    }
    payload["determinism_sha256"] = _json_hash({k: payload[k] for k in ("timeframes", "blocked_timeframes")})
    return payload


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("csv"); ap.add_argument("--timeframe", default="1D")
    a = ap.parse_args()
    print(json.dumps(analyze_frame(pd.read_csv(a.csv), a.timeframe), indent=2))
