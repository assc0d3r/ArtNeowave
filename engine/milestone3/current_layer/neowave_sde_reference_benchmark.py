"""Independent SDE-1.1 pivot/monowave boundary benchmark.

Reference boundaries must be adjudicated independently of SDE output and bound
cryptographically to the exact six-timeframe OHLC research dataset. The module
never generates labels from SDE predictions and never grants structural or
market-certification authority.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence
import hashlib
import json
import math
import re

import pandas as pd

ENGINE_VERSION = "NEOWAVE-SDE-REFERENCE-BOUNDARY-BENCHMARK-2.0"
REFERENCE_SCHEMA = "NEOWAVE_SDE_REFERENCE_MANIFEST_V2"
REQUIRED_TIMEFRAMES = ("15M", "1H", "3H", "1D", "1W", "1M")
REQUIRED_DEGREE_LEVELS = ("L1", "L2", "L3", "L4")
REQUIRED_REFERENCE_FIELDS = (
    "timeframe", "degree_level", "timestamp", "pivot_type", "price",
    "reference_id", "reference_basis", "source_locator", "reviewer_id", "adjudicated_at",
)
APPROVED_REFERENCE_BASES = {"HUMAN_REVIEWED", "SOURCE_RULE_DERIVED"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _json_default(value: Any) -> str:
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return str(value)


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=_json_default).encode()).hexdigest()


def _timestamp(value: Any) -> pd.Timestamp | None:
    try:
        out = pd.Timestamp(value)
        if out.tzinfo is None:
            return None
        return out.tz_convert("UTC")
    except Exception:
        return None


def _finite(value: Any) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _column_map(frame: pd.DataFrame) -> dict[str, Any]:
    return {str(c).strip().lower().replace("_", "").replace(" ", ""): c for c in frame.columns}


def _frame_columns(frame: pd.DataFrame) -> tuple[Any | None, Any | None, Any | None]:
    columns = _column_map(frame)
    ts = next((columns[k] for k in ("candleend", "timestamp", "datetime", "date") if k in columns), None)
    high = columns.get("high")
    low = columns.get("low")
    return ts, high, low


def frame_binding_sha256(frame: pd.DataFrame) -> str:
    """Canonical SHA-256 used to bind annotations to completed OHLC rows."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("SOURCE_FRAME_EMPTY_OR_INVALID")
    ts_col, high_col, low_col = _frame_columns(frame)
    columns = _column_map(frame)
    required = {"open", "high", "low", "close"}
    if ts_col is None or high_col is None or low_col is None or not required.issubset(columns):
        raise ValueError("SOURCE_FRAME_REQUIRED_COLUMNS_MISSING")
    rows = []
    for ts, op, hi, lo, cl in zip(frame[ts_col], frame[columns["open"]], frame[high_col], frame[low_col], frame[columns["close"]]):
        stamp = _timestamp(ts)
        values = [_finite(op), _finite(hi), _finite(lo), _finite(cl)]
        if stamp is None or any(v is None for v in values):
            raise ValueError("SOURCE_FRAME_TIMESTAMP_OR_OHLC_INVALID")
        rows.append([stamp.isoformat(), *[float(v) for v in values]])
    if len({r[0] for r in rows}) != len(rows):
        raise ValueError("SOURCE_FRAME_DUPLICATE_TIMESTAMP")
    if [r[0] for r in rows] != sorted(r[0] for r in rows):
        raise ValueError("SOURCE_FRAME_CHRONOLOGY_NOT_MONOTONIC")
    return _sha(rows)


def source_dataset_binding(frames: Mapping[str, pd.DataFrame]) -> dict[str, Any]:
    missing = [tf for tf in REQUIRED_TIMEFRAMES if not isinstance(frames.get(tf), pd.DataFrame)]
    if missing:
        raise ValueError("SOURCE_FRAME_TIMEFRAMES_MISSING:" + ",".join(missing))
    frame_hashes = {tf: frame_binding_sha256(frames[tf]) for tf in REQUIRED_TIMEFRAMES}
    return {"source_frame_sha256_by_timeframe": frame_hashes,
            "source_dataset_sha256": _sha({tf: frame_hashes[tf] for tf in REQUIRED_TIMEFRAMES})}


def _normalize_references(rows: Sequence[Mapping[str, Any]]) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], list[str]]:
    by_scope: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    blockers: list[str] = []
    seen_ids: set[str] = set()
    seen_boundaries: set[tuple[str, str, str, str]] = set()
    normalized_rows: list[dict[str, Any]] = []
    for idx, raw in enumerate(rows):
        if not isinstance(raw, Mapping):
            blockers.append(f"REFERENCE_ROW_NOT_OBJECT:{idx}")
            continue
        missing = [k for k in REQUIRED_REFERENCE_FIELDS if raw.get(k) is None or str(raw.get(k)).strip() == ""]
        if missing:
            blockers.append(f"REFERENCE_ROW_FIELDS_MISSING:{idx}:{','.join(missing)}")
            continue
        tf = str(raw.get("timeframe") or "").upper().strip()
        level = str(raw.get("degree_level") or "").upper().strip()
        if tf not in REQUIRED_TIMEFRAMES:
            blockers.append(f"REFERENCE_TIMEFRAME_INVALID:{idx}:{tf}")
            continue
        if level not in REQUIRED_DEGREE_LEVELS:
            blockers.append(f"REFERENCE_DEGREE_LEVEL_INVALID:{idx}:{level}")
            continue
        stamp = _timestamp(raw.get("timestamp"))
        if stamp is None:
            blockers.append(f"REFERENCE_TIMESTAMP_INVALID_OR_NAIVE:{idx}")
            continue
        pivot_type = str(raw.get("pivot_type") or "").upper().strip()
        if pivot_type not in {"HIGH", "LOW"}:
            blockers.append(f"REFERENCE_PIVOT_TYPE_INVALID:{idx}")
            continue
        price = _finite(raw.get("price"))
        if price is None or price <= 0:
            blockers.append(f"REFERENCE_PRICE_INVALID:{idx}")
            continue
        ref_id = str(raw.get("reference_id") or "").strip()
        if ref_id in seen_ids:
            blockers.append(f"REFERENCE_ID_DUPLICATE:{ref_id}")
            continue
        seen_ids.add(ref_id)
        boundary_key = (tf, level, stamp.isoformat(), pivot_type)
        if boundary_key in seen_boundaries:
            blockers.append(f"REFERENCE_BOUNDARY_DUPLICATE:{tf}:{level}:{stamp.isoformat()}:{pivot_type}")
            continue
        seen_boundaries.add(boundary_key)
        basis = str(raw.get("reference_basis") or "").upper().strip()
        if basis not in APPROVED_REFERENCE_BASES:
            blockers.append(f"REFERENCE_BASIS_NOT_INDEPENDENT:{idx}:{basis}")
            continue
        source_rule_id = str(raw.get("source_rule_id") or "").strip()
        if basis == "SOURCE_RULE_DERIVED" and not source_rule_id:
            blockers.append(f"REFERENCE_SOURCE_RULE_ID_MISSING:{idx}")
            continue
        locator = str(raw.get("source_locator") or "").strip()
        if re.search(r"(^|[/ :])sde([-_/ ]|$)|sde[-_/ ]?output", locator, flags=re.IGNORECASE):
            blockers.append(f"REFERENCE_SOURCE_LOCATOR_SDE_DERIVED:{idx}")
            continue
        reviewer = str(raw.get("reviewer_id") or "").strip()
        adjudicated = _timestamp(raw.get("adjudicated_at"))
        if adjudicated is None:
            blockers.append(f"REFERENCE_ADJUDICATED_AT_INVALID_OR_NAIVE:{idx}")
            continue
        item = {"timeframe": tf, "degree_level": level, "timestamp": stamp,
                "pivot_type": pivot_type, "price": price, "reference_id": ref_id,
                "reference_basis": basis, "source_locator": locator,
                "source_rule_id": source_rule_id,
                "reviewer_id": reviewer, "adjudicated_at": adjudicated}
        by_scope[tf][level].append(item)
        normalized_rows.append(item)
    for tf in by_scope:
        for level in by_scope[tf]:
            by_scope[tf][level].sort(key=lambda x: (x["timestamp"], x["pivot_type"], x["reference_id"]))
    normalized_rows.sort(key=lambda x: (x["timeframe"], x["degree_level"], x["timestamp"], x["pivot_type"], x["reference_id"]))
    return by_scope, blockers


def canonical_reference_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return the exact canonical row list whose digest belongs in the manifest."""
    scopes, blockers = _normalize_references(rows)
    if blockers:
        raise ValueError("REFERENCE_ROWS_INVALID:" + ";".join(blockers))
    return [{k: (v.isoformat() if isinstance(v, pd.Timestamp) else v)
             for k, v in row.items()}
            for tf in REQUIRED_TIMEFRAMES for level in REQUIRED_DEGREE_LEVELS
            for row in scopes.get(tf, {}).get(level, [])]


def reference_annotation_sha256(rows: Sequence[Mapping[str, Any]]) -> str:
    return _sha(canonical_reference_rows(rows))


def _frame_index(frame: pd.DataFrame) -> tuple[dict[pd.Timestamp, int], list[pd.Timestamp], Any, Any]:
    ts_col, high_col, low_col = _frame_columns(frame)
    if ts_col is None or high_col is None or low_col is None:
        raise ValueError("SOURCE_FRAME_TIMESTAMP_HIGH_LOW_MISSING")
    stamps = [_timestamp(v) for v in frame[ts_col].tolist()]
    if any(x is None for x in stamps):
        raise ValueError("SOURCE_FRAME_HAS_INVALID_TIMESTAMP")
    positions = {stamp: ix for ix, stamp in enumerate(stamps)}
    if len(positions) != len(stamps):
        raise ValueError("SOURCE_FRAME_DUPLICATE_TIMESTAMP")
    return positions, stamps, high_col, low_col


def _validate_manifest(*, manifest: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                        normalized: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]],
                        frames: Mapping[str, pd.DataFrame], instrument: str,
                        binding: Mapping[str, Any], price_tolerance_abs: float) -> list[str]:
    blockers: list[str] = []
    if manifest.get("schema") != REFERENCE_SCHEMA:
        blockers.append("REFERENCE_MANIFEST_SCHEMA_INVALID")
    if str(manifest.get("status") or "").upper() != "APPROVED":
        blockers.append("REFERENCE_MANIFEST_NOT_APPROVED")
    if manifest.get("independent_of_sde") is not True:
        blockers.append("REFERENCE_NOT_ATTESTED_INDEPENDENT_OF_SDE")
    if manifest.get("reviewers_blinded_to_sde_output") is not True:
        blockers.append("REVIEWERS_NOT_ATTESTED_BLINDED_TO_SDE")
    approval_reference = str(manifest.get("approval_reference") or "").strip()
    if not approval_reference:
        blockers.append("REFERENCE_APPROVAL_REFERENCE_MISSING")
    elif any(token in approval_reference.lower() for token in ("pending", "todo", "tbd", "placeholder", "change me")):
        blockers.append("REFERENCE_APPROVAL_REFERENCE_PLACEHOLDER")
    annotation_hash = str(manifest.get("annotation_sha256") or "").lower()
    if not HEX64.fullmatch(annotation_hash):
        blockers.append("REFERENCE_ANNOTATION_SHA256_INVALID_OR_MISSING")
    elif annotation_hash != reference_annotation_sha256(rows):
        blockers.append("REFERENCE_ANNOTATION_HASH_MISMATCH")
    if str(manifest.get("instrument") or "").strip().upper() != instrument.strip().upper():
        blockers.append("REFERENCE_INSTRUMENT_MISMATCH")
    if str(manifest.get("source_dataset_sha256") or "").lower() != binding["source_dataset_sha256"]:
        blockers.append("REFERENCE_SOURCE_DATASET_HASH_MISMATCH")
    supplied_frame_hashes = manifest.get("source_frame_sha256_by_timeframe")
    if not isinstance(supplied_frame_hashes, Mapping):
        blockers.append("REFERENCE_SOURCE_FRAME_HASH_MAP_MISSING")
    elif {tf: str(supplied_frame_hashes.get(tf) or "").lower() for tf in REQUIRED_TIMEFRAMES} != binding["source_frame_sha256_by_timeframe"]:
        blockers.append("REFERENCE_SOURCE_FRAME_HASH_MISMATCH")
    if set(manifest.get("coverage_timeframes") or []) != set(REQUIRED_TIMEFRAMES):
        blockers.append("REFERENCE_TIMEFRAME_COVERAGE_INCOMPLETE")
    if set(manifest.get("coverage_degree_levels") or []) != set(REQUIRED_DEGREE_LEVELS):
        blockers.append("REFERENCE_DEGREE_COVERAGE_INCOMPLETE")
    expected_reviewers = {str(x).strip() for x in (manifest.get("reviewer_ids") or []) if str(x).strip()}
    actual_reviewers = {str(row.get("reviewer_id") or "").strip()
                        for tf in REQUIRED_TIMEFRAMES for level in REQUIRED_DEGREE_LEVELS
                        for row in normalized.get(tf, {}).get(level, [])}
    if not expected_reviewers or not actual_reviewers.issubset(expected_reviewers):
        blockers.append("REFERENCE_REVIEWER_REGISTRY_MISMATCH")
    protocol = str(manifest.get("reference_protocol") or "").strip()
    if len(protocol) < 40:
        blockers.append("REFERENCE_PROTOCOL_MISSING_OR_TOO_SHORT")
    elif any(token in protocol.lower() for token in ("pending", "todo", "tbd", "placeholder", "document the", "describe the")):
        blockers.append("REFERENCE_PROTOCOL_PLACEHOLDER")
    adjudication_date = pd.to_datetime(manifest.get("adjudication_date"), errors="coerce", utc=True)
    if pd.isna(adjudication_date):
        blockers.append("REFERENCE_ADJUDICATION_DATE_INVALID")
    else:
        row_dates = [row.get("adjudicated_at") for tf in REQUIRED_TIMEFRAMES for level in REQUIRED_DEGREE_LEVELS
                     for row in normalized.get(tf, {}).get(level, [])]
        if any(pd.Timestamp(value) > adjudication_date + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
               for value in row_dates if value is not None):
            blockers.append("REFERENCE_ADJUDICATION_DATE_PRECEDES_ROW_ADJUDICATION")
    if manifest.get("reference_row_count") != len(rows):
        blockers.append("REFERENCE_ROW_COUNT_MISMATCH")
    declared_tolerance = _finite(manifest.get("price_tolerance_abs"))
    if declared_tolerance is None or declared_tolerance < 0 or abs(declared_tolerance - price_tolerance_abs) > 1e-12:
        blockers.append("REFERENCE_PRICE_TOLERANCE_MISMATCH")
    # Full benchmark means every timeframe × degree pair contains reviewed pivots.
    missing_scopes = [f"{tf}:{level}" for tf in REQUIRED_TIMEFRAMES for level in REQUIRED_DEGREE_LEVELS
                      if not normalized.get(tf, {}).get(level)]
    if missing_scopes:
        blockers.append("REFERENCE_SCOPE_COVERAGE_INCOMPLETE:" + ",".join(missing_scopes))
    # The exact frame-binding contract must cover every timeframe, not merely the
    # scopes where a reviewer elected to create labels.
    for tf in REQUIRED_TIMEFRAMES:
        if tf not in frames:
            blockers.append(f"SOURCE_FRAME_MISSING:{tf}")
    return sorted(set(blockers))


def _predictions_for_scope(ledger: Mapping[str, Any], frame: pd.DataFrame,
                           degree_level: str) -> tuple[list[dict[str, Any]], list[str]]:
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    degree = levels.get(degree_level) if isinstance(levels.get(degree_level), Mapping) else {}
    pivots = degree.get("pivots") if isinstance(degree.get("pivots"), list) else None
    if pivots is None:
        return [], [f"SDE_PIVOT_LEDGER_MISSING:{degree_level}"]
    try:
        _, frame_times, _, _ = _frame_index(frame)
    except Exception as exc:
        return [], [f"SDE_FRAME_BINDING_INVALID:{type(exc).__name__}:{str(exc)}"]
    out, blockers = [], []
    seen = set()
    for idx, pivot in enumerate(pivots):
        if not isinstance(pivot, Mapping):
            blockers.append(f"SDE_PIVOT_NOT_OBJECT:{degree_level}:{idx}")
            continue
        raw_index = pivot.get("index")
        if isinstance(raw_index, bool):
            blockers.append(f"SDE_PIVOT_INDEX_INVALID:{degree_level}:{idx}")
            continue
        try:
            bar_index = int(raw_index)
        except Exception:
            blockers.append(f"SDE_PIVOT_INDEX_INVALID:{degree_level}:{idx}")
            continue
        if bar_index < 0 or bar_index >= len(frame_times):
            blockers.append(f"SDE_PIVOT_INDEX_OUT_OF_RANGE:{degree_level}:{idx}")
            continue
        kind = str(pivot.get("type") or "").upper()
        price = _finite(pivot.get("price"))
        if kind not in {"HIGH", "LOW"} or price is None:
            blockers.append(f"SDE_PIVOT_FIELDS_INVALID:{degree_level}:{idx}")
            continue
        pivot_id = str(pivot.get("pivot_id") or f"P-{degree_level}-{bar_index}-{kind}")
        if pivot_id in seen:
            blockers.append(f"SDE_PIVOT_ID_DUPLICATE:{degree_level}:{pivot_id}")
            continue
        seen.add(pivot_id)
        out.append({"pivot_id": pivot_id, "index": bar_index, "timestamp": frame_times[bar_index],
                    "pivot_type": kind, "price": price, "degree_level": degree_level})
    out.sort(key=lambda x: (x["index"], x["pivot_type"], x["pivot_id"]))
    return out, blockers


def _bind_references_to_frame(references: Sequence[Mapping[str, Any]], frame: pd.DataFrame,
                              price_tolerance_abs: float = 0.01) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        positions, _, high_col, low_col = _frame_index(frame)
    except Exception as exc:
        return [], [f"REFERENCE_FRAME_BINDING_INVALID:{type(exc).__name__}:{str(exc)}"]
    bound, blockers = [], []
    for ref in references:
        ix = positions.get(ref["timestamp"])
        if ix is None:
            blockers.append(f"REFERENCE_TIMESTAMP_NOT_EXACT_FRAME_BAR:{ref['reference_id']}")
            continue
        expected_col = high_col if ref["pivot_type"] == "HIGH" else low_col
        expected_price = _finite(frame.iloc[ix][expected_col])
        if expected_price is None or abs(expected_price - float(ref["price"])) > price_tolerance_abs:
            blockers.append(f"REFERENCE_PRICE_NOT_BOUND_TO_BAR_EXTREME:{ref['reference_id']}")
            continue
        bound.append({**dict(ref), "index": ix, "bar_extreme_price": expected_price})
    return bound, blockers


def _ordered_max_cardinality_match(predicted: list[dict[str, Any]], references: list[dict[str, Any]],
                                   tolerance_bars: int) -> list[tuple[int, int, int]]:
    """Order-preserving max-cardinality, min-total-distance one-to-one match.

    Dynamic programming avoids a nearest-first greedy failure where an early
    prediction consumes a reference needed by a later prediction.
    """
    n, m = len(predicted), len(references)
    # Each cell stores (matched_count, total_bar_distance, action).
    dp_count = [[0] * (m + 1) for _ in range(n + 1)]
    dp_cost = [[0] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]  # 1=skip prediction, 2=skip reference, 3=match
    for i in range(1, n + 1):
        back[i][0] = 1
    for j in range(1, m + 1):
        back[0][j] = 2
    for i in range(1, n + 1):
        p = predicted[i - 1]
        for j in range(1, m + 1):
            r = references[j - 1]
            choices = [
                (dp_count[i - 1][j], dp_cost[i - 1][j], 1),
                (dp_count[i][j - 1], dp_cost[i][j - 1], 2),
            ]
            distance = abs(int(p["index"]) - int(r["index"]))
            if p["pivot_type"] == r["pivot_type"] and distance <= tolerance_bars:
                choices.append((dp_count[i - 1][j - 1] + 1, dp_cost[i - 1][j - 1] + distance, 3))
            # Prefer more matches, then smaller total timing error; on exact ties
            # prefer match, then skipping a reference, then skipping a prediction.
            best = min(choices, key=lambda x: (-x[0], x[1], -x[2]))
            dp_count[i][j], dp_cost[i][j], back[i][j] = best
    pairs = []
    i, j = n, m
    while i > 0 or j > 0:
        action = back[i][j]
        if action == 3:
            pi, ri = i - 1, j - 1
            distance = abs(int(predicted[pi]["index"]) - int(references[ri]["index"]))
            pairs.append((pi, ri, distance)); i -= 1; j -= 1
        elif action == 1:
            i -= 1
        elif action == 2:
            j -= 1
        else:
            break
    pairs.reverse()
    return pairs


def _scope_metrics(predicted: list[dict[str, Any]], references: list[dict[str, Any]],
                   tolerance_bars: int) -> dict[str, Any]:
    pairs = _ordered_max_cardinality_match(predicted, references, tolerance_bars)
    matched_prediction = {p for p, _, _ in pairs}
    matched_reference = {r for _, r, _ in pairs}
    matches = []
    for pi, ri, distance in pairs:
        p, r = predicted[pi], references[ri]
        pprice, rprice = p.get("price"), r.get("price")
        price_error = abs(float(pprice) - float(rprice)) / abs(float(rprice)) * 100.0 if pprice is not None and rprice not in (None, 0) else None
        matches.append({"pivot_id": p["pivot_id"], "reference_id": r["reference_id"],
            "degree_level": r["degree_level"], "pivot_type": p["pivot_type"],
            "predicted_index": p["index"], "reference_index": r["index"],
            "predicted_timestamp": p["timestamp"].isoformat(), "reference_timestamp": r["timestamp"].isoformat(),
            "timing_error_bars": distance, "predicted_price": pprice, "reference_price": rprice,
            "price_error_pct": price_error})
    tp = len(matches)
    precision = tp / len(predicted) if predicted else None
    recall = tp / len(references) if references else None
    if precision is not None and recall is not None:
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    else:
        f1 = None
    timing = [x["timing_error_bars"] for x in matches]
    price_errors = [x["price_error_pct"] for x in matches if x["price_error_pct"] is not None]
    return {"status": "SCORED", "predicted_count": len(predicted), "reference_count": len(references),
        "matched_count": tp, "unmatched_prediction_count": len(predicted) - len(matched_prediction),
        "unmatched_reference_count": len(references) - len(matched_reference),
        "precision": precision, "recall": recall, "f1": f1,
        "mean_absolute_timing_error_bars": sum(timing) / len(timing) if timing else None,
        "exact_timestamp_match_count": sum(1 for x in timing if x == 0),
        "price_error_pct_mean": sum(price_errors) / len(price_errors) if price_errors else None,
        "matches": matches,
        "matching_policy": "ORDER_PRESERVING_MAX_CARDINALITY; MIN_TOTAL_BAR_DISTANCE; SAME_PIVOT_TYPE; ONE_TO_ONE"}


def benchmark_sde_boundaries(*, sde: Mapping[str, Any], frames: Mapping[str, pd.DataFrame],
                             reference_rows: Sequence[Mapping[str, Any]] | None,
                             reference_manifest: Mapping[str, Any] | None,
                             tolerance_bars: int = 1,
                             instrument: str = "NSE:NIFTY 50",
                             price_tolerance_abs: float = 0.01) -> dict[str, Any]:
    """Score SDE pivots against approved independent L1-L4 references.

    Missing or invalid references are explicit BLOCKED states. Zero-reference
    scores are never returned as zero precision/recall.
    """
    base = {"engine": ENGINE_VERSION, "schema": "NEOWAVE_SDE_REFERENCE_BENCHMARK_RESULT_V2",
            "authority": "INDEPENDENT_REFERENCE_BENCHMARK_ONLY_NOT_CERTIFICATION",
            "structural_mutation_allowed": False,
            "required_timeframes": list(REQUIRED_TIMEFRAMES),
            "required_degree_levels": list(REQUIRED_DEGREE_LEVELS),
            "required_scope_count": len(REQUIRED_TIMEFRAMES) * len(REQUIRED_DEGREE_LEVELS),
            "reference_requirements": {"independent_review": True, "reviewers_blinded_to_sde_output": True,
                "approved_manifest_schema": REFERENCE_SCHEMA, "exact_source_bar_binding": True,
                "coverage": "ALL_SIX_TIMEFRAMES_X_L1_L4", "missing_labels_are_not_zero_scores": True},
            "tolerance_bars": tolerance_bars}
    if isinstance(tolerance_bars, bool) or not isinstance(tolerance_bars, int) or tolerance_bars < 0:
        return {**base, "status": "BLOCKED", "blockers": ["TOLERANCE_BARS_INVALID"], "scopes": {}, "metrics": None}
    if _finite(price_tolerance_abs) is None or float(price_tolerance_abs) < 0:
        return {**base, "status": "BLOCKED", "blockers": ["PRICE_TOLERANCE_INVALID"], "scopes": {}, "metrics": None}
    try:
        binding = source_dataset_binding(frames)
    except Exception as exc:
        return {**base, "status": "BLOCKED_SOURCE_DATASET_BINDING", "blockers": [f"SOURCE_DATASET_BINDING_INVALID:{type(exc).__name__}:{str(exc)}"], "scopes": {}, "metrics": None}
    base["source_dataset_binding"] = binding
    if not isinstance(sde, Mapping) or sde.get("capability_version") != "SDE-1.1-ADAPTIVE-MULTI-DEGREE":
        return {**base, "status": "BLOCKED_SDE_VERSION", "blockers": ["SDE_1_1_CAPABILITY_VERSION_REQUIRED"], "scopes": {}, "metrics": None}
    ledgers = sde.get("timeframes") if isinstance(sde.get("timeframes"), Mapping) else {}
    prediction_inventory: dict[str, Any] = {}
    prediction_cache: dict[tuple[str, str], list[dict[str, Any]]] = {}
    prediction_blockers: list[str] = []
    for tf in REQUIRED_TIMEFRAMES:
        ledger = ledgers.get(tf)
        if not isinstance(ledger, Mapping):
            prediction_blockers.append(f"SDE_LEDGER_MISSING:{tf}")
            continue
        ledger_hash = str(ledger.get("ledger_sha256") or "").lower()
        if not HEX64.fullmatch(ledger_hash):
            prediction_blockers.append(f"SDE_LEDGER_HASH_MISSING_OR_INVALID:{tf}")
        if str(ledger.get("timeframe") or "").upper() != tf:
            prediction_blockers.append(f"SDE_LEDGER_TIMEFRAME_MISMATCH:{tf}")
        for level in REQUIRED_DEGREE_LEVELS:
            preds, errors = _predictions_for_scope(ledger, frames[tf], level)
            prediction_cache[(tf, level)] = preds
            prediction_blockers.extend(f"{tf}:{level}:{x}" for x in errors)
            prediction_inventory.setdefault(tf, {})[level] = {
                "prediction_count": len(preds), "sde_ledger_sha256": ledger.get("ledger_sha256"),
                "pivot_ids_sha256": _sha([x["pivot_id"] for x in preds])}
    base["prediction_inventory"] = prediction_inventory
    if prediction_blockers:
        return {**base, "status": "BLOCKED_SDE_PREDICTION_INVENTORY", "blockers": sorted(set(prediction_blockers)),
                "scopes": {}, "metrics": None}
    if not isinstance(reference_rows, Sequence) or isinstance(reference_rows, (str, bytes)) or not reference_rows:
        return {**base, "status": "BLOCKED_REFERENCE_BOUNDARIES_MISSING",
                "blockers": ["REFERENCE_BOUNDARIES_MISSING"], "reference_rows_received": 0,
                "reference_manifest_status": (reference_manifest or {}).get("status") if isinstance(reference_manifest, Mapping) else None,
                "scopes": {}, "metrics": None, "benchmark_score": None}
    if not isinstance(reference_manifest, Mapping):
        return {**base, "status": "BLOCKED_REFERENCE_MANIFEST_MISSING",
                "blockers": ["REFERENCE_MANIFEST_MISSING"], "reference_rows_received": len(reference_rows),
                "scopes": {}, "metrics": None}
    refs, row_blockers = _normalize_references(reference_rows)
    if row_blockers:
        return {**base, "status": "BLOCKED_REFERENCE_ROWS_INVALID", "blockers": sorted(set(row_blockers)),
                "reference_rows_received": len(reference_rows), "scopes": {}, "metrics": None}
    manifest_blockers = _validate_manifest(manifest=reference_manifest, rows=reference_rows,
        normalized=refs, frames=frames, instrument=instrument, binding=binding,
        price_tolerance_abs=float(price_tolerance_abs))
    if manifest_blockers:
        status = "BLOCKED_REFERENCE_PROVENANCE" if any(not x.startswith("REFERENCE_SCOPE_COVERAGE_INCOMPLETE") for x in manifest_blockers) else "BLOCKED_REFERENCE_COVERAGE"
        return {**base, "status": status, "blockers": manifest_blockers,
                "reference_rows_received": len(reference_rows), "scopes": {}, "metrics": None}
    # Bind every independently adjudicated pivot to an exact candle-end OHLC bar.
    bound: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    binding_errors = []
    for tf in REQUIRED_TIMEFRAMES:
        for level in REQUIRED_DEGREE_LEVELS:
            bound_rows, errors = _bind_references_to_frame(refs.get(tf, {}).get(level, []), frames[tf], float(price_tolerance_abs))
            bound[tf][level] = bound_rows
            binding_errors.extend(f"{tf}:{level}:{x}" for x in errors)
    if binding_errors:
        return {**base, "status": "BLOCKED_REFERENCE_SOURCE_BINDING", "blockers": sorted(set(binding_errors)),
                "reference_rows_received": len(reference_rows), "scopes": {}, "metrics": None}
    scopes: dict[str, Any] = {}
    total_predictions = total_references = total_matches = 0
    all_timing, all_price_errors = [], []
    for tf in REQUIRED_TIMEFRAMES:
        for level in REQUIRED_DEGREE_LEVELS:
            pred = prediction_cache[(tf, level)]
            ref = bound[tf][level]
            result = _scope_metrics(pred, ref, tolerance_bars)
            scopes[f"{tf}:{level}"] = result
            total_predictions += result["predicted_count"]
            total_references += result["reference_count"]
            total_matches += result["matched_count"]
            all_timing.extend(x["timing_error_bars"] for x in result["matches"])
            all_price_errors.extend(x["price_error_pct"] for x in result["matches"] if x["price_error_pct"] is not None)
    precision = total_matches / total_predictions if total_predictions else None
    recall = total_matches / total_references if total_references else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else (0.0 if precision == 0 or recall == 0 else None)
    return {**base, "status": "SCORED", "blockers": [], "reference_rows_received": len(reference_rows),
        "reference_manifest_sha256": _sha(dict(reference_manifest)),
        "reference_annotation_sha256": reference_manifest.get("annotation_sha256"),
        "scopes": scopes,
        "metrics": {"predicted_count": total_predictions, "reference_count": total_references,
            "matched_count": total_matches, "unmatched_prediction_count": total_predictions - total_matches,
            "unmatched_reference_count": total_references - total_matches,
            "precision": precision, "recall": recall, "f1": f1,
            "mean_absolute_timing_error_bars": sum(all_timing) / len(all_timing) if all_timing else None,
            "price_error_pct_mean": sum(all_price_errors) / len(all_price_errors) if all_price_errors else None},
        "scored_scope_count": len(scopes), "benchmark_score": "DIAGNOSTIC_ONLY_NOT_SDE_CERTIFICATION"}


def build_reference_manifest_draft(*, rows: Sequence[Mapping[str, Any]], frames: Mapping[str, pd.DataFrame],
                                   instrument: str = "NSE:NIFTY 50") -> dict[str, Any]:
    """Build a pending manifest draft; deliberately cannot approve independence."""
    normalized, blockers = _normalize_references(rows)
    binding = source_dataset_binding(frames)
    row_count = len(rows)
    try:
        annotation_hash = reference_annotation_sha256(rows)
    except Exception:
        annotation_hash = None
    reviewer_ids = sorted({str(r.get("reviewer_id") or "").strip() for r in rows if isinstance(r, Mapping) and str(r.get("reviewer_id") or "").strip()})
    adjudicated = [_timestamp(r.get("adjudicated_at")) for r in rows if isinstance(r, Mapping)]
    valid_dates = [x for x in adjudicated if x is not None]
    missing_scopes = [f"{tf}:{level}" for tf in REQUIRED_TIMEFRAMES for level in REQUIRED_DEGREE_LEVELS
                      if not normalized.get(tf, {}).get(level)]
    draft_blockers = sorted(set(blockers + (["REFERENCE_SCOPE_COVERAGE_INCOMPLETE:" + ",".join(missing_scopes)] if missing_scopes else [])))
    return {"schema": REFERENCE_SCHEMA, "status": "PENDING_APPROVAL",
        "independent_of_sde": False, "reviewers_blinded_to_sde_output": False,
        "approval_reference": None, "annotation_sha256": annotation_hash,
        "reference_protocol": "PENDING: document independent pivot adjudication protocol and explain how reviewers were blinded to all SDE outputs.",
        "instrument": instrument,
        "source_dataset_sha256": binding["source_dataset_sha256"],
        "source_frame_sha256_by_timeframe": binding["source_frame_sha256_by_timeframe"],
        "coverage_timeframes": list(REQUIRED_TIMEFRAMES),
        "coverage_degree_levels": list(REQUIRED_DEGREE_LEVELS),
        "reviewer_ids": reviewer_ids,
        "adjudication_date": max(valid_dates).date().isoformat() if valid_dates else None,
        "reference_row_count": row_count,
        "price_tolerance_abs": 0.01,
        "draft_validation_blockers": draft_blockers,
        "notes": "DRAFT ONLY. A person with authority must verify annotation provenance, reviewer blinding, source binding, complete 6x4 scope, and approval reference. This script never approves references."}
