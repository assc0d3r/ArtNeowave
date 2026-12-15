#!/usr/bin/env python3
"""NEOWAVE SDE-1.1 capability layer under the governed SDE-1.0 ABI.

Discovery only. Adds adaptive multi-degree monowave inventory, pivot confidence,
confirmation state, nested degree relationships, conflict screening, and an
integrity-sealed immutable ledger snapshot without changing certification
authority. Pattern-family interpretation remains downstream in CSEA/CH3-CH12.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Sequence
import hashlib, importlib.util, json, math
import numpy as np
import pandas as pd

ABI_ENGINE_VERSION = "SDE-1.0"
CAPABILITY_VERSION = "SDE-1.1-ADAPTIVE-MULTI-DEGREE"
PROMOTION_STATE = "DISCOVERED_NOT_PROMOTED"
STRUCTURAL_MUTATION_ALLOWED = False

MONOWAVE_ENGINE_PATH = Path(__file__).resolve().parent / "neowave_monowave_engine_2_0.py"
_spec = importlib.util.spec_from_file_location("neowave_monowave_engine_2_0_adaptive", MONOWAVE_ENGINE_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"Unable to load {MONOWAVE_ENGINE_PATH}")
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)
InstitutionalNEoWaveEngine = _m.InstitutionalNEoWaveEngine

SCALE_SPECS = (
    {"level": "L1", "label": "MICRO", "order": 2, "role": "MICRO_MONOWAVES"},
    {"level": "L2", "label": "INTERMEDIATE", "order": 3, "role": "PRIMARY_STRUCTURAL_CONTEXT"},
    {"level": "L3", "label": "MAJOR", "order": 5, "role": "MAJOR_SWINGS"},
    {"level": "L4", "label": "HIGHER_DEGREE", "order": 8, "role": "HIGHER_DEGREE_CONTEXT"},
)


def _canonical(df: Any) -> pd.DataFrame:
    return InstitutionalNEoWaveEngine.canonicalize(df)


def _finite(v: Any) -> float | None:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _atr_series(x: pd.DataFrame, period: int = 14) -> pd.Series:
    if x.empty:
        return pd.Series(dtype=float)
    prev = x["Close"].shift(1)
    tr = pd.concat([
        (x["High"] - x["Low"]).abs(),
        (x["High"] - prev).abs(),
        (x["Low"] - prev).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / max(2, int(period)), adjust=False, min_periods=1).mean()


def _canonical_price_points(points: Sequence[Mapping[str, Any]], *, timeframe: str) -> pd.DataFrame:
    """Validate and materialize CH2 one-price points without manufacturing OHLC columns."""
    if not isinstance(points, (list, tuple)) or not points:
        raise ValueError(f"CH2_NATIVE_PRICE_VECTOR_EMPTY:{timeframe}")
    rows: list[dict[str, Any]] = []
    prior: pd.Timestamp | None = None
    for index, point in enumerate(points):
        if not isinstance(point, Mapping):
            raise ValueError(f"CH2_NATIVE_PRICE_POINT_NOT_MAPPING:{timeframe}:{index}")
        stamp = pd.Timestamp(point.get("timestamp"))
        if pd.isna(stamp) or stamp.tzinfo is None:
            raise ValueError(f"CH2_NATIVE_PRICE_TIMESTAMP_INVALID:{timeframe}:{index}")
        stamp = stamp.tz_convert("UTC")
        if prior is not None and stamp <= prior:
            raise ValueError(f"CH2_NATIVE_PRICE_CHRONOLOGY_INVALID:{timeframe}:{index}")
        prior = stamp
        price = _finite(point.get("price"))
        if price is None or price <= 0:
            raise ValueError(f"CH2_NATIVE_PRICE_VALUE_INVALID:{timeframe}:{index}")
        if not str(point.get("point_sha256") or ""):
            raise ValueError(f"CH2_NATIVE_PRICE_POINT_HASH_MISSING:{timeframe}:{index}")
        if not isinstance(point.get("source_contributors"), list) or not point.get("source_contributors"):
            raise ValueError(f"CH2_NATIVE_PRICE_SOURCE_CONTRIBUTORS_MISSING:{timeframe}:{index}")
        rows.append({"Timestamp": stamp, "Price": price})
    return pd.DataFrame(rows, columns=["Timestamp", "Price"])


def _atr_price_series(x: pd.DataFrame, period: int = 14) -> pd.Series:
    """Volatility scale for a one-price series: EWMA absolute step change.

    This is deliberately not candle True Range. No High/Low/Close fields are
    created or inferred for an analytical price point.
    """
    if x.empty:
        return pd.Series(dtype=float)
    step = pd.to_numeric(x["Price"], errors="raise").diff().abs().fillna(0.0)
    return step.ewm(alpha=1.0 / max(2, int(period)), adjust=False, min_periods=1).mean()


def _price_vector_pivots(x: pd.DataFrame, order: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Find scalar local extrema directly from one observed price per time unit."""
    out: list[dict[str, Any]] = []
    prices = x["Price"].to_numpy(dtype=float)
    timestamps = x["Timestamp"].to_numpy(copy=False)
    if len(prices) < 2 * int(order) + 1:
        return out, []
    width = int(order)
    for index in range(width, len(prices) - width):
        price = float(prices[index])
        left = prices[index - width:index]
        right = prices[index + 1:index + width + 1]
        is_high = bool(price >= left.max() and price >= right.max() and (price > left.max() or price > right.max()))
        is_low = bool(price <= left.min() and price <= right.min() and (price < left.min() or price < right.min()))
        if not (is_high or is_low):
            continue
        stamp = str(timestamps[index])
        pivot_type = "HIGH" if is_high else "LOW"
        out.append({
            "index": index, "type": pivot_type, "price": price,
            "timestamp": stamp, "timestamp_raw": stamp, "order": width,
            "pivot_confidence": "CONFIRMED_CANDIDATE",
            "intrabar_order": "NOT_APPLICABLE_SINGLE_PRICE_PER_TIME_UNIT",
            "neutrality": None,
            "neutrality_status": "NOT_APPLICABLE_NO_CANDLE_RANGE",
            "quality": "NOT_APPLICABLE_SINGLE_PRICE_NEUTRALITY",
        })
    return out, []


def _developing_price_candidates(x: pd.DataFrame, pivots: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if x.empty or not pivots:
        return []
    last = dict(pivots[-1])
    current = float(x["Price"].iloc[-1])
    timestamp = str(x["Timestamp"].iloc[-1])
    if last.get("type") == "LOW":
        direction, candidate_type = "UP", "HIGH_CANDIDATE"
    elif last.get("type") == "HIGH":
        direction, candidate_type = "DOWN", "LOW_CANDIDATE"
    else:
        return []
    return [{
        "state": "DEVELOPING", "direction": direction, "start": deepcopy(last),
        "current_extreme": {"price": current, "timestamp": timestamp,
                             "index": int(len(x) - 1), "type": candidate_type},
        "extreme_input_basis": "LATEST_SINGLE_PRICE_POINT", "certified": False,
    }]


def _sigmoid(value: float, midpoint: float = 1.0, steepness: float = 1.2) -> float:
    z = max(-40.0, min(40.0, steepness * (value - midpoint)))
    return 1.0 / (1.0 + math.exp(-z))


def _pivot_id(p: Mapping[str, Any], level: str) -> str:
    return f"P-{level}-{int(p.get('index', -1))}-{str(p.get('type') or 'X')}"


def _enrich_pivots(x: pd.DataFrame, raw: Sequence[Mapping[str, Any]], *, level: str, order: int, atr: pd.Series) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    n = len(x)
    for p in raw:
        q = deepcopy(dict(p))
        idx = int(q.get("index", -1))
        local_atr = _finite(atr.iloc[idx]) if 0 <= idx < len(atr) else None
        q["pivot_id"] = _pivot_id(q, level)
        q["degree_candidate"] = level
        q["local_atr14"] = local_atr
        q["confirmation_state"] = "CONFIRMED" if idx + int(order) < n else "EMERGING"
        q["persistence_bars"] = int(order) if q["confirmation_state"] == "CONFIRMED" else max(0, n - idx - 1)
        q["persistence_score"] = min(1.0, q["persistence_bars"] / max(1.0, float(order)))
        quality = str(q.get("quality") or "NORMAL")
        if quality == "LOW_SIGNIFICANCE":
            q["quality_score"] = 0.65
            q["quality_score_basis"] = "CANDLE_NEUTRALITY_LOW_SIGNIFICANCE"
        elif quality == "NOT_APPLICABLE_SINGLE_PRICE_NEUTRALITY":
            q["quality_score"] = 0.65
            q["quality_score_basis"] = "CONSERVATIVE_DEFAULT_CANDLE_NEUTRALITY_NOT_APPLICABLE"
        else:
            q["quality_score"] = 1.0
            q["quality_score_basis"] = "CANDLE_NEUTRALITY_NORMAL"
        q["candidate_status"] = "OBSERVED_EXTREME" if q["confirmation_state"] == "CONFIRMED" else "EMERGING_EXTREME"
        out.append(q)
    return out


def _compress(pivots: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return InstitutionalNEoWaveEngine.compress_pivots(pivots)


def _wave_measurements(waves: Sequence[Mapping[str, Any]], atr: pd.Series, *, level: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    durations = [max(1, int(w.get("bars") or 0)) for w in waves]
    median_duration = float(np.median(durations)) if durations else 1.0
    median_duration = max(1.0, median_duration)
    for i, w in enumerate(waves):
        q = deepcopy(dict(w))
        a = q.get("start") or {}
        b = q.get("end") or {}
        ai, bi = int(a.get("index", 0)), int(b.get("index", 0))
        lo, hi = sorted((ai, bi))
        atr_slice = atr.iloc[lo:hi + 1] if len(atr) and hi >= lo else pd.Series(dtype=float)
        atr_med = _finite(atr_slice.median()) if not atr_slice.empty else None
        if not atr_med or atr_med <= 0:
            atr_med = _finite((a.get("local_atr14") or b.get("local_atr14")))
        abs_change = float(q.get("abs_change") or 0.0)
        normalized = abs_change / atr_med if atr_med and atr_med > 0 else None
        bars = max(1, int(q.get("bars") or 0))
        duration_score = min(1.0, math.log1p(bars) / math.log1p(max(2, int(round(median_duration * 2.0)))))
        magnitude_score = _sigmoid(normalized if normalized is not None else 0.0, midpoint=0.9, steepness=1.35)
        persistence = min(
            1.0,
            0.5 * float((a.get("persistence_score") or 0.0)) +
            0.5 * float((b.get("persistence_score") or 0.0)),
        )
        quality = min(float(a.get("quality_score") or 0.65), float(b.get("quality_score") or 0.65))
        quality_basis = ("CONSERVATIVE_DEFAULT_CANDLE_NEUTRALITY_NOT_APPLICABLE"
                         if "NOT_APPLICABLE_SINGLE_PRICE_NEUTRALITY" in {str(a.get("quality") or ""), str(b.get("quality") or "")}
                         else "CANDLE_NEUTRALITY_MEASURED")
        quality_basis = ("CONSERVATIVE_DEFAULT_CANDLE_NEUTRALITY_NOT_APPLICABLE"
                         if "NOT_APPLICABLE_SINGLE_PRICE_NEUTRALITY" in {str(a.get("quality") or ""), str(b.get("quality") or "")}
                         else "CANDLE_NEUTRALITY_MEASURED")
        volatility_stability = 1.0 if normalized is None else min(1.0, max(0.0, normalized / 1.5))
        confidence = max(0.0, min(1.0, 0.40*magnitude_score + 0.20*duration_score + 0.20*persistence + 0.10*quality + 0.10*volatility_stability))
        previous = waves[i - 1] if i > 0 else None
        same_direction_previous = float(previous.get("abs_change") or 0.0) if previous and previous.get("direction") == q.get("direction") else None
        prior_same_direction = waves[i - 2] if i >= 2 and waves[i - 2].get("direction") == q.get("direction") else None
        retracement = (abs_change / float(previous.get("abs_change"))) if previous and previous.get("direction") != q.get("direction") and float(previous.get("abs_change") or 0.0) > 0 else None
        extension = (abs_change / float(prior_same_direction.get("abs_change"))) if prior_same_direction and float(prior_same_direction.get("abs_change") or 0.0) > 0 else None
        min_threshold = 0.35
        usable = normalized is None or normalized >= min_threshold
        conflict_flags: list[str] = []
        if normalized is not None and normalized < min_threshold:
            conflict_flags.append("LOW_VOLATILITY_NORMALIZED_MAGNITUDE")
        if bars <= 1 and normalized is not None and normalized < 0.6:
            conflict_flags.append("INSUFFICIENT_DURATION_FOR_DEGREE")
        q.update({
            "degree_candidate": level,
            "volatility_normalized_magnitude": round(normalized, 8) if normalized is not None else None,
            "duration_score": round(duration_score, 8),
            "magnitude_score": round(magnitude_score, 8),
            "retracement_ratio": round(retracement, 8) if retracement is not None else None,
            "extension_ratio": round(extension, 8) if extension is not None else None,
            "degree_score": round(confidence, 8),
            "confidence": round(confidence, 8),
            "quality_score": round(quality, 8),
            "quality_score_basis": quality_basis,
            "confirmation_state": "CONFIRMED" if str((a.get("confirmation_state") or "")).upper() == "CONFIRMED" and str((b.get("confirmation_state") or "")).upper() == "CONFIRMED" else "EMERGING",
            "eligibility": "STRUCTURALLY_USABLE" if usable else "ATTENTION_ONLY",
            "structural_conflict_flags": conflict_flags,
            "parent_pivot": a.get("pivot_id"),
            "child_pivots": [b.get("pivot_id")] if b.get("pivot_id") else [],
            "ledger_version": CAPABILITY_VERSION,
        })
        out.append(q)
    return out


def _relationship_matrix(waves: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows=[]
    for i,w in enumerate(waves):
        prev = waves[i-1] if i else None
        rows.append({
            "from": w.get("id"),
            "to_previous": prev.get("id") if prev else None,
            "direction_relation": "REVERSAL" if prev and prev.get("direction") != w.get("direction") else "SAME_OR_FIRST",
            "price_ratio_to_previous": w.get("retracement_ratio"),
            "extension_ratio_vs_prior_same_direction": w.get("extension_ratio"),
            "duration_ratio_to_previous": (float(w.get("bars") or 0) / float(prev.get("bars") or 1)) if prev else None,
            "confidence": w.get("confidence"),
            "interpretation_status": "MEASUREMENT_ONLY",
        })
    return rows


def _build_nested_hierarchy(level_waves: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    hierarchy={"levels": {}, "parent_child_relationships": []}
    order_levels=["L1","L2","L3","L4"]
    for level in order_levels:
        hierarchy["levels"][level] = {"monowave_count": len(level_waves.get(level, []))}
    for finer, coarser in zip(order_levels, order_levels[1:]):
        coarse=list(level_waves.get(coarser, []))
        for fw in level_waves.get(finer, []):
            fs=int((fw.get("start") or {}).get("index", -1)); fe=int((fw.get("end") or {}).get("index", -1)); fmid=(fs+fe)/2
            parents=[]
            for cw in coarse:
                cs=int((cw.get("start") or {}).get("index", -1)); ce=int((cw.get("end") or {}).get("index", -1));
                lo,hi=sorted((cs,ce))
                if lo <= fmid <= hi:
                    parents.append(cw.get("id"))
            hierarchy["parent_child_relationships"].append({"child_level":finer,"child_id":fw.get("id"),"parent_level":coarser,"parent_ids":parents,"relation_status":"NESTED_BY_TIME_INTERVAL" if parents else "UNMAPPED"})
    return hierarchy


def _source_frame_sha256(df: Any, timeframe: str) -> str:
    """Hash the exact canonical OHLCV rows used for an SDE timeframe ledger.

    Non-semantic metadata columns are excluded. Timestamps are encoded as UTC
    nanoseconds so equivalent timezone representations hash identically.
    """
    x = _canonical(df)
    rows = []
    for row in x.itertuples(index=False):
        raw_ts = getattr(row, "Timestamp", None)
        try:
            stamp = pd.Timestamp(raw_ts)
            if stamp.tzinfo is None:
                stamp = stamp.tz_localize("Asia/Kolkata")
            ts_value = int(stamp.tz_convert("UTC").value)
        except Exception:
            ts_value = str(raw_ts)
        rows.append([
            ts_value,
            _finite(getattr(row, "Open", None)),
            _finite(getattr(row, "High", None)),
            _finite(getattr(row, "Low", None)),
            _finite(getattr(row, "Close", None)),
            _finite(getattr(row, "Volume", None)),
        ])
    body = {"schema": "SDE_OHLC_FRAME_SHA256_V1", "timeframe": str(timeframe).upper(), "rows": rows}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _ledger_hash(ledger: Mapping[str, Any]) -> str:
    body = deepcopy(dict(ledger))
    body.pop("ledger_sha256", None)
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


def _adaptive_candidates(monowaves: Sequence[Mapping[str, Any]], *, source_order: int, timeframe: str, max_legs: int = 9) -> list[dict[str, Any]]:
    usable=[deepcopy(dict(x)) for x in monowaves if str(x.get("direction")) in {"UP","DOWN"}]
    cands=[]
    for width in (3,5,7):
        if width > min(max_legs, len(usable)):
            continue
        for start in range(0, len(usable)-width+1):
            legs=deepcopy(usable[start:start+width])
            dirs=[str(x.get("direction")) for x in legs]
            if any(a==b for a,b in zip(dirs,dirs[1:])):
                continue
            conflicts=[flag for leg in legs for flag in (leg.get("structural_conflict_flags") or [])]
            usable_ratio=sum(1 for leg in legs if leg.get("eligibility")=="STRUCTURALLY_USABLE")/float(width)
            first=deepcopy(legs[0]["start"]); last=deepcopy(legs[-1]["end"])
            moves=[float(x.get("abs_change") or 0.0) for x in legs]
            times=[int(x.get("bars") or 0) for x in legs]
            total=sum(moves); total_time=sum(times)
            quality=sum(float(x.get("confidence") or 0.0) for x in legs)/float(width)
            ordering_score=(quality*0.70)+(usable_ratio*0.20)+(total/(1.0+max(0,total_time)))*0.10
            cid=f"SDE-{source_order}-{width}-{len(cands)+1:04d}"
            cands.append({
                "candidate_id":cid,"promotion_state":PROMOTION_STATE,"pattern_family":None,"degree":None,
                "pivot_order":source_order,"candidate_width":width,"timeframe":timeframe,
                "start_endpoint":first,"end_endpoint":last,"legs":legs,"supporting_monowaves":deepcopy(legs),
                "supporting_degree":"L2","leg_count":len(legs),"relative_length_ratios":[None if b==0 else a/b for a,b in zip(moves,moves[1:])],
                "ordering_score":round(ordering_score,10),"total_price_travel":total,"total_bars":total_time,
                "supporting_monowave_confidence":round(quality,8),"eligible_leg_ratio":round(usable_ratio,8),
                "structural_conflict_flags":sorted(set(conflicts)),"monowave_context_status":"PRESERVED",
                "structural_mutation_allowed":False,"canonical_promotion_allowed":False,
                "source":ABI_ENGINE_VERSION,"capability_version":CAPABILITY_VERSION,"monowave_engine":"MONOWAVE-2.0",
            })
    # Current structural discovery must not be starved by high-scoring historical
    # windows. Keep candidate windows chronologically recent before quality ties;
    # quality remains the secondary ordering, never the only ordering criterion.
    def _end_time_ns(candidate: Mapping[str, Any]) -> int:
        raw = ((candidate.get("end_endpoint") or {}).get("timestamp"))
        try:
            stamp = pd.to_datetime(raw, errors="coerce", utc=True)
            return int(stamp.value) if not pd.isna(stamp) else -1
        except Exception:
            return -1
    cands.sort(key=lambda x:(-_end_time_ns(x),-float(x["ordering_score"]),-int(x["candidate_width"]),x["candidate_id"]))
    for rank,c in enumerate(cands,1): c["discovery_rank"]=rank
    return cands[:128]


def _discover_internal(
    frames: Mapping[str, Any],
    *,
    _analytical_mode: bool = False,
    _ch2_vectors: Mapping[str, Mapping[str, Any]] | None = None,
    _ch2_receipt_sha256: str | None = None,
) -> dict[str, Any]:
    """Discover monowaves from legacy OHLC or native one-price analytical points.

    The analytical path accepts sequences of CH2 point mappings, constructs only
    ``Timestamp``/``Price`` columns, and performs scalar extrema detection. It
    does not synthesize or pass OHLC-shaped rows to the pivot engine.
    """
    ledgers={}; all_candidates=[]
    engine=InstitutionalNEoWaveEngine(apply_neutrality_rule=not _analytical_mode)
    for tf in ["1M","1W","1D","3H","1H","15M"]:
        if _analytical_mode:
            source_vector = frames.get(tf)
            point_rows = source_vector.get("points") if isinstance(source_vector, Mapping) else source_vector
            df = _canonical_price_points(point_rows if point_rows is not None else [], timeframe=tf)
            atr = _atr_price_series(df, engine.atr_period)
        else:
            df = _canonical(frames.get(tf))
            atr = _atr_series(df, engine.atr_period) if not df.empty else pd.Series(dtype=float)
        if df.empty:
            continue
        levels={}; ambiguous={}; developing={}
        for spec in SCALE_SPECS:
            order=spec["order"]
            p,a = _price_vector_pivots(df, order) if _analytical_mode else engine._deterministic_pivots(df, order)
            ep=_enrich_pivots(df,p,level=spec["level"],order=order,atr=atr)
            comp=_compress(ep)
            # Rebuild wave endpoints from the enriched/compressed pivot ledger.
            raw_mono=engine.monowaves_from_pivots(comp)
            mono=_wave_measurements(raw_mono, atr, level=spec["level"])
            for w in mono:
                w["start"]["pivot_id"]=w["parent_pivot"]; w["end"]["pivot_id"]=(w["child_pivots"] or [None])[0]
                if _analytical_mode:
                    w["intrabar_order_basis"] = "NOT_APPLICABLE_SINGLE_PRICE_PER_TIME_UNIT"
                    w["volatility_measurement_basis"] = "EWMA_ABSOLUTE_ONE_PRICE_STEP_CHANGE"
            levels[spec["level"]]={
                "label":spec["label"],"role":spec["role"],"order":order,
                "pivots":comp,"monowaves":mono,
                "eligible_monowaves":[deepcopy(x) for x in mono if x.get("eligibility")=="STRUCTURALLY_USABLE"],
                "ambiguous_bar_count":len(a),"ambiguities":a,
                "pivot_count":len(comp),"monowave_count":len(mono),
                "confirmation_state":"CONFIRMED_HISTORY_PLUS_EMERGING_TERMINAL" if mono else "NONE",
            }
            ambiguous[spec["level"]]=a
            developing[spec["level"]]=(_developing_price_candidates(df, comp) if _analytical_mode
                                          else engine.developing_wave_candidates(df,comp))
        hierarchy=_build_nested_hierarchy({k:v["monowaves"] for k,v in levels.items()})
        canonical=levels["L2"]
        candidates=_adaptive_candidates(canonical["monowaves"],source_order=3,timeframe=tf)
        if _analytical_mode:
            vector = (_ch2_vectors or {}).get(tf)
            if not isinstance(vector, Mapping):
                raise ValueError(f"CH2_SDE_VECTOR_NOT_BOUND:{tf}")
            source_points = list(vector.get("points") or [])
            def _source_binding(index: Any) -> dict[str, Any] | None:
                try:
                    point = source_points[int(index)]
                except Exception:
                    return None
                return {
                    "contract": "CH2_POINT_SOURCE_BINDING_1_0",
                    "timeframe": tf,
                    "source_point_index": int(index),
                    "point_sha256": point.get("point_sha256"),
                    "series_sha256": vector.get("series_sha256"),
                    "raw_dataset_sha256": vector.get("raw_dataset_sha256"),
                    "policy_sha256": vector.get("policy_sha256"),
                    "instrument_provenance_sha256": vector.get("instrument_provenance_sha256"),
                    "source_contributors": deepcopy(point.get("source_contributors") or []),
                    "method": point.get("method"),
                    "timestamp": point.get("timestamp"),
                    "price": point.get("price"),
                }
            for level_data in levels.values():
                for pivot in level_data.get("pivots", []):
                    pivot["ch2_source_binding"] = _source_binding(pivot.get("index"))
                for wave in level_data.get("monowaves", []):
                    for endpoint_name in ("start", "end"):
                        endpoint = wave.get(endpoint_name) or {}
                        binding = _source_binding(endpoint.get("index"))
                        endpoint["ch2_source_binding"] = binding
                    wave["ch2_source_series_sha256"] = vector.get("series_sha256")
                    wave["ch2_raw_dataset_sha256"] = vector.get("raw_dataset_sha256")
                    wave["instrument_provenance_sha256"] = vector.get("instrument_provenance_sha256")
            for candidate in candidates:
                # The outer candidate endpoints are the exact measurement window
                # identity and must carry their own point/row lineage, not rely on
                # a later name-based match to nested legs.
                for endpoint_name in ("start_endpoint", "end_endpoint"):
                    endpoint = candidate.get(endpoint_name) or {}
                    endpoint["ch2_source_binding"] = _source_binding(endpoint.get("index"))
                for leg in candidate.get("legs", []):
                    for endpoint_name in ("start", "end"):
                        endpoint = leg.get(endpoint_name) or {}
                        endpoint["ch2_source_binding"] = _source_binding(endpoint.get("index"))
                candidate["price_input_contract"] = "CH2_ONE_PRICE_PER_TIME_UNIT_1_0"
                candidate["ch2_series_sha256"] = vector.get("series_sha256")
                candidate["ch2_raw_dataset_sha256"] = vector.get("raw_dataset_sha256")
                candidate["ch2_policy_sha256"] = vector.get("policy_sha256")
                candidate["ch2_receipt_sha256"] = _ch2_receipt_sha256
                candidate["instrument_provenance_sha256"] = vector.get("instrument_provenance_sha256")
                # Candidate identity hashes the entire immutable candidate envelope
                # after exact endpoint/source bindings are attached.
                candidate["candidate_identity_sha256"] = hashlib.sha256(json.dumps(
                    {k:v for k,v in candidate.items() if k != "candidate_identity_sha256"},
                    sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
            last_observed_bar = str(source_points[-1].get("timestamp")) if source_points else None
        else:
            vector = None
            last_observed_bar = str(df["Timestamp"].iloc[-1]) if "Timestamp" in df.columns and len(df) else None
        all_candidates.extend(candidates)
        ledger={
            "engine":ABI_ENGINE_VERSION,"capability_version":CAPABILITY_VERSION,
            "timeframe":tf,"bars":len(df),"price_unit_count":len(df) if _analytical_mode else None,
            "discovery_input_type": "NATIVE_ONE_PRICE_POINT_VECTOR" if _analytical_mode else "OHLC_FRAME",
            "last_observed_bar_timestamp":last_observed_bar,
            "source_frame_sha256": (vector.get("series_sha256") if _analytical_mode else _source_frame_sha256(df, tf)),
            "source_frame_hash_schema": ("CH2_ANALYTICAL_PRICE_SERIES_SHA256_V1" if _analytical_mode else "SDE_OHLC_FRAME_SHA256_V1"),
            "last_observed_bar_provenance": ("CH2_ANALYTICAL_PRICE_POINT_LAST_ROW" if _analytical_mode else ("CANONICAL_OHLC_FRAME_LAST_ROW" if last_observed_bar else "UNAVAILABLE")),
            "price_input_contract": "CH2_ONE_PRICE_PER_TIME_UNIT_1_0" if _analytical_mode else "RAW_OHLC_LEGACY_ABI",
            "ch2_receipt_sha256": _ch2_receipt_sha256 if _analytical_mode else None,
            "instrument_provenance_sha256": vector.get("instrument_provenance_sha256") if _analytical_mode and vector else None,
            "ch2_raw_dataset_sha256": vector.get("raw_dataset_sha256") if _analytical_mode and vector else None,
            "ch2_policy_sha256": vector.get("policy_sha256") if _analytical_mode and vector else None,
            "ch2_method": vector.get("method") if _analytical_mode and vector else None,
            "ch2_analytical_points": ([{
                "point_index": i, "point_sha256": point.get("point_sha256"),
                "timestamp": point.get("timestamp"), "price": point.get("price"),
                "source_contributors": deepcopy(point.get("source_contributors") or []),
            } for i, point in enumerate(source_points)] if _analytical_mode else None),
            "ch2_point_count": len(source_points) if _analytical_mode else None,
            "atr_period":engine.atr_period,
            "scale_definitions":list(SCALE_SPECS),"levels":levels,
            "canonical_structural_level":"L2","canonical_order":3,
            "monowave_graph":{
                "nodes":deepcopy(canonical["pivots"]),
                "edges":deepcopy(canonical["monowaves"]),
                "hierarchy":hierarchy,
            },
            "relationship_matrix":_relationship_matrix(canonical["monowaves"]),
            "nested_degree_hierarchy":hierarchy,
            "immutable_snapshot":True,
            "ledger_schema":"SDE_MONOWAVE_LEDGER_V1",
            "ambiguity_ledgers":ambiguous,"developing_waves":developing,
            "candidate_count":len(candidates),
            "intrabar_order_policy": ("NOT_APPLICABLE_SINGLE_PRICE_PER_TIME_UNIT" if _analytical_mode else "AMBIGUOUS_DUAL_EXTREMA_PRESERVED"),
            "volatility_measurement_basis": ("EWMA_ABSOLUTE_ONE_PRICE_STEP_CHANGE" if _analytical_mode else "OHLC_TRUE_RANGE_EWMA"),
            "structural_family_assignment":"DEFERRED_TO_CSEA_CH3_CH12",
        }
        ledger["ledger_sha256"]=_ledger_hash(ledger)
        ledgers[tf]=ledger

    payload={
        "engine":ABI_ENGINE_VERSION,
        "status":"PASS" if ledgers else ("BLOCKED_NO_COMPLETED_PRICE_UNITS" if _analytical_mode else "BLOCKED_NO_COMPLETED_OHLC"),
        "price_input_contract": "CH2_ONE_PRICE_PER_TIME_UNIT_1_0" if _analytical_mode else "RAW_OHLC_LEGACY_ABI",
        "ch2_receipt_sha256": _ch2_receipt_sha256 if _analytical_mode else None,
        "instrument_provenance_sha256": (next(iter(_ch2_vectors.values())).get("instrument_provenance_sha256") if _analytical_mode and _ch2_vectors else None),
        "capability_version":CAPABILITY_VERSION,
        "promotion_policy":"DISCOVERY_ONLY",
        "structural_mutation_allowed":False,
        "provider_authenticated":False,
        "canonical_selection":None,
        "certification_authority":"NONE",
        "final_lock_permitted":False,
        "promotion_boundary":"CH3_CH12_ADJUDICATION",
        "monowave_engine":"MONOWAVE-2.0",
        "monowave_ledger_schema":"SDE_MONOWAVE_LEDGER_V1",
        "multi_degree_scales":[dict(x) for x in SCALE_SPECS],
        "candidates":all_candidates,"timeframes":ledgers,
        "policy":{
            "no_ohlc_only_intrabar_order_inference":True,
            "native_one_price_vector_discovery":bool(_analytical_mode),
            "atr_range_attention": "NOT_APPLICABLE_NO_CANDLE_RANGE" if _analytical_mode else "OHLC_RANGE_SIGNIFICANCE_ATTENTION_ONLY",
            "chapter3_rule_of_neutrality": "NOT_EVALUATED_BY_SDE_REQUIRES_CH2_SDE_CHART_MEASURED_EVIDENCE",
            "pivot_detection_basis": "SCALAR_PRICE_LOCAL_MAX_MIN" if _analytical_mode else "OHLC_HIGH_LOW_EXTREMA",
            "developing_wave_supported":True,
            "relative_length_is_not_retracement":True,
            "candidate_branches_preserved":True,
            "adaptive_thresholds_enabled":True,
            "pivot_persistence_enabled":True,
            "nested_degree_hierarchy_enabled":True,
            "structural_conflict_screen_enabled":True,
            "immutable_monowave_ledger":True,
            "family_classification_deferred":True,
        },
    }
    payload["determinism_sha256"]=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str,separators=(",", ":")).encode()).hexdigest()
    return payload


def discover_analytical_series(ch2_bundle: Mapping[str, Any]) -> dict[str, Any]:
    """SDE-1.1 native consumer for CH2 one-price vectors.

    The primary discovery input is a mapping of timeframe to price-point
    records. No synthetic OHLC DataFrame is created or passed into the
    monowave engine. Raw OHLC remains available only through the immutable CH2
    source-contributor bindings and separate downstream provenance inputs.
    """
    from neowave_ch2_price_series_contract import build_sde_points, verify_ch2_contract

    verification = verify_ch2_contract(ch2_bundle)
    if verification.get("status") != "PASS":
        raise ValueError("CH2_NATIVE_SDE_INPUT_NOT_VERIFIED:" + ";".join(verification.get("errors") or []))
    handoff = build_sde_points(ch2_bundle)
    vectors = handoff.get("vectors") or {}
    point_vectors: dict[str, list[Mapping[str, Any]]] = {}
    for tf in ("1M", "1W", "1D", "3H", "1H", "15M"):
        vector = vectors.get(tf)
        if not isinstance(vector, Mapping):
            raise ValueError(f"CH2_NATIVE_SDE_TIMEFRAME_MISSING:{tf}")
        points = vector.get("points")
        if not isinstance(points, list) or not points:
            raise ValueError(f"CH2_NATIVE_SDE_TIMEFRAME_EMPTY:{tf}")
        point_vectors[tf] = points
    result = _discover_internal(point_vectors, _analytical_mode=True, _ch2_vectors=vectors,
                                 _ch2_receipt_sha256=handoff.get("receipt_sha256"))
    result["discovery_input_type"] = "NATIVE_ONE_PRICE_POINT_VECTOR"
    result["ch2_handoff"] = {
        "schema": handoff.get("schema"),
        "sde_input_type": "NATIVE_ANALYTICAL_PRICE_POINTS_NOT_SYNTHETIC_OHLC",
        "receipt_sha256": handoff.get("receipt_sha256"),
        "source_series_sha256_by_timeframe": {tf: v.get("series_sha256") for tf, v in vectors.items()},
        "source_raw_dataset_sha256_by_timeframe": {tf: v.get("raw_dataset_sha256") for tf, v in vectors.items()},
        "instrument_provenance": deepcopy(handoff.get("instrument_provenance")),
        "instrument_provenance_sha256": handoff.get("instrument_provenance_sha256"),
        "verification": verification,
        "provider_authenticated": False,
        "certification_authority": "NONE",
        "canonical_selection": None,
        "final_lock_permitted": False,
        "structural_mutation_allowed": False,
    }
    result["determinism_sha256"] = hashlib.sha256(json.dumps(result, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return result



def discover(ch2_bundle: Mapping[str, Any]) -> dict[str, Any]:
    """Required SDE ingress API. Raw OHLC frames are not a valid discovery input.

    Callers must provide the complete Chapter 2 bundle so its six analytical
    series can be replay-verified before native one-price discovery.
    """
    if not isinstance(ch2_bundle, Mapping) or not isinstance(ch2_bundle.get("receipt"), Mapping):
        raise ValueError("CH2_REQUIRED_INGRESS_GATE_NO_RAW_OHLC_FALLBACK")
    return discover_analytical_series(ch2_bundle)


def discover_legacy_ohlc_diagnostic(frames: Mapping[str, Any]) -> dict[str, Any]:
    """Explicit legacy diagnostic only; never a canonical SDE ingress path.

    This API is retained for isolated research/regression comparisons. The result
    is marked DIAGNOSTIC_ONLY and is rejected by V4.17 SDE boundary guardrails.
    """
    result = _discover_internal(frames, _analytical_mode=False)
    # Keep computational status separate from authority: PASS means the
    # diagnostic calculation completed, while these explicit markers ensure it
    # cannot pass the production SDE boundary or be mistaken for CH2 ingress.
    result["diagnostic_only"] = True
    result["diagnostic_authority"] = "EXPLICIT_LEGACY_OHLC_DIAGNOSTIC_ONLY"
    result["discovery_input_type"] = "EXPLICIT_LEGACY_OHLC_DIAGNOSTIC"
    result["price_input_contract"] = "LEGACY_OHLC_DIAGNOSTIC_NOT_ADMISSIBLE"
    result["promotion_policy"] = "DIAGNOSTIC_ONLY"
    result["canonical_selection"] = None
    result["certification_authority"] = "NONE"
    result["final_lock_permitted"] = False
    result["structural_mutation_allowed"] = False
    result["determinism_sha256"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    return result
