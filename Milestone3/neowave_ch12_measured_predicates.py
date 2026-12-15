#!/usr/bin/env python3
"""Authenticated Chapter 12 market-path reconstruction and measured geometry.

This module deliberately has no API that accepts caller-authored bars, ratios,
channel flags, Waterfall steps, or source locators.  Its only market-data input
is the CH12 Missing Waves contract after independent cryptographic revalidation.
All geometric events are recomputed from the contract's signed normalized OHLC
sequence and pivot lineage.  It is evidence-only: it cannot certify or lock.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import math
from typing import Any, Callable, Mapping, Sequence, NamedTuple

SCHEMA = "CH12_AUTHENTICATED_MEASURED_MARKET_PATH_1_0"


def _json_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return sha256(raw).hexdigest()


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _instant(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _clean_label(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().upper().replace("WAVE", "").replace(":", "").replace("-", "_").strip(" _")
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    return text.lower() if text else None


def build_authenticated_context(
    candidate: Mapping[str, Any], evidence_input: Any,
    validator: Callable[..., Mapping[str, Any]],
    family_normalizer: Callable[[Mapping[str, Any]], str],
    extension_normalizer: Callable[[Mapping[str, Any]], str],
) -> dict[str, Any]:
    """Authenticate the CH9/MDA evidence and reconstruct only source-bound bars/pivots.

    The caller's endpoints/bars are never read.  Labels are assigned from the
    immutable CH4 structure labels and the ordered, authenticated CH9 pivot
    lineage.  A mismatch or incomplete labelled pivot sequence is UNTESTABLE.
    """
    result: dict[str, Any] = {
        "schema": SCHEMA, "status": "UNTESTABLE", "errors": [], "missing": [],
        "authority": "EVIDENCE_ONLY_NO_CERTIFICATION_OR_FINAL_LOCK",
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }
    if not isinstance(candidate, Mapping):
        result["errors"] = ["CH12_MARKET_CONTEXT_CANDIDATE_NOT_OBJECT"]
        return result
    candidate_id = candidate.get("candidate_id")
    identity_sha = candidate.get("ch3_ch4_ch5_candidate_identity_sha256")
    raw_family = candidate.get("pattern_family", candidate.get("family"))
    auth = validator(
        evidence_input,
        expected_candidate_id=candidate_id,
        expected_identity_sha256=identity_sha,
        expected_pattern=raw_family if raw_family else None,
    )
    result.update({
        "contract_status": auth.get("status"),
        "contract_sha256": auth.get("contract_sha256"),
        "contract_errors": list(auth.get("errors") or []),
        "contract_missing": list(auth.get("missing") or []),
    })
    if auth.get("status") != "EVIDENCE_VERIFIED":
        result["errors"] = list(auth.get("errors") or [])
        result["missing"] = list(auth.get("missing") or [])
        if not result["errors"] and not result["missing"]:
            result["missing"] = ["CH12_MARKET_PATH_AUTHENTICATION_NOT_VERIFIED"]
        return result

    source_contract = evidence_input.get("source_contract") if isinstance(evidence_input, Mapping) else None
    if not isinstance(source_contract, Mapping):
        result["missing"] = ["CH12_MARKET_PATH_SOURCE_CH9_CONTRACT_MISSING"]
        return result

    identity = source_contract.get("ch3_ch4_ch5_candidate_identity")
    ch4 = identity.get("ch4") if isinstance(identity, Mapping) and isinstance(identity.get("ch4"), Mapping) else {}
    raw_source_family = ch4.get("structure_series_name")
    family = family_normalizer({"pattern_family": raw_source_family}) if raw_source_family else ""
    extension_raw = next((ch4.get(key) for key in ("extension", "extension_type", "impulse_extension")
                          if isinstance(ch4.get(key), str) and ch4.get(key).strip()), None)
    extension = extension_normalizer({"extension": extension_raw}) if extension_raw else ""
    structure_labels = ch4.get("structure_labels")
    if not isinstance(structure_labels, list) or not structure_labels:
        result["missing"] = ["CH12_SEALED_CH4_STRUCTURE_LABELS_MISSING"]
        return result
    labels = [_clean_label(label) for label in structure_labels]
    if any(label is None for label in labels) or len(set(labels)) != len(labels):
        result["errors"] = ["CH12_SEALED_CH4_STRUCTURE_LABELS_INVALID_OR_DUPLICATE"]
        return result

    measured = auth.get("measured_evidence") if isinstance(auth.get("measured_evidence"), Mapping) else {}
    points = measured.get("aligned_candidate_pivots")
    if not isinstance(points, list) or len(points) < 2:
        result["missing"] = ["CH12_AUTHENTICATED_ALIGNED_PIVOT_SEQUENCE_MISSING"]
        return result

    # Structure labels name the terminal point of each wave; the first pivot is
    # the common origin.  This is derived from the sealed CH4 identity, never the
    # candidate's public `endpoints` mapping.
    if len(points) == len(labels) + 1:
        point_labels = ["0", *labels]
    elif len(points) == len(labels) and labels[0] in {"0", "o", "origin", "start"}:
        point_labels = labels
    else:
        result["missing"] = ["CH12_SEALED_LABEL_TO_PIVOT_CARDINALITY_MISMATCH"]
        result["evidence"] = {"structure_labels": labels, "aligned_pivot_count": len(points)}
        return result

    endpoints: dict[str, dict[str, Any]] = {}
    for label, raw_point in zip(point_labels, points):
        if not isinstance(raw_point, Mapping):
            result["errors"].append("CH12_AUTHENTICATED_PIVOT_ROW_NOT_OBJECT")
            continue
        index = raw_point.get("bar_index")
        price = _number(raw_point.get("price"))
        stamp = _instant(raw_point.get("timestamp_utc"))
        pivot_id = raw_point.get("pivot_id")
        if isinstance(index, bool) or not isinstance(index, int) or price is None or stamp is None or not isinstance(pivot_id, str):
            result["errors"].append(f"CH12_AUTHENTICATED_PIVOT_COORDINATE_INVALID:{label}")
            continue
        endpoints[label] = {"label": label, "pivot_id": pivot_id, "bar_index": index,
                            "price": price, "price_decimal": str(raw_point.get("price")),
                            "timestamp_utc": stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")}

    ohlc = source_contract.get("ohlc_evidence") if isinstance(source_contract.get("ohlc_evidence"), Mapping) else {}
    raw_bars = ohlc.get("normalized_bars")
    if not isinstance(raw_bars, list) or not raw_bars:
        result["missing"].append("CH12_AUTHENTICATED_NORMALIZED_OHLC_MISSING")
        return result
    bars: list[dict[str, Any]] = []
    last_index = None
    last_stamp = None
    cutoff = _instant(source_contract.get("immutable_cutoff"))
    for pos, raw_bar in enumerate(raw_bars):
        if not isinstance(raw_bar, Mapping):
            result["errors"].append(f"CH12_AUTHENTICATED_OHLC_ROW_NOT_OBJECT:{pos}")
            continue
        index = raw_bar.get("bar_index")
        stamp = _instant(raw_bar.get("timestamp_utc"))
        values = [_number(raw_bar.get(name)) for name in ("open", "high", "low", "close")]
        if isinstance(index, bool) or not isinstance(index, int) or stamp is None or any(v is None for v in values):
            result["errors"].append(f"CH12_AUTHENTICATED_OHLC_ROW_INVALID:{pos}")
            continue
        op, hi, lo, close = values
        if hi < lo or hi < max(op, close) or lo > min(op, close):
            result["errors"].append(f"CH12_AUTHENTICATED_OHLC_RELATION_INVALID:{index}")
        if last_index is not None and index != last_index + 1:
            result["errors"].append("CH12_AUTHENTICATED_OHLC_INDEX_GAP")
        if last_stamp is not None and stamp <= last_stamp:
            result["errors"].append("CH12_AUTHENTICATED_OHLC_TIME_NOT_STRICT")
        if cutoff is None or stamp > cutoff:
            result["errors"].append("CH12_AUTHENTICATED_OHLC_AFTER_OR_WITHOUT_CUTOFF")
        bars.append({"bar_index": index, "timestamp_utc": stamp.isoformat(timespec="microseconds").replace("+00:00", "Z"),
                     "timestamp_epoch": stamp.timestamp(), "open": op, "high": hi, "low": lo, "close": close,
                     "open_decimal": str(raw_bar.get("open")), "high_decimal": str(raw_bar.get("high")),
                     "low_decimal": str(raw_bar.get("low")), "close_decimal": str(raw_bar.get("close"))})
        last_index, last_stamp = index, stamp
    if result["errors"] or result["missing"]:
        return result

    bar_by_index = {bar["bar_index"]: bar for bar in bars}
    for label, point in endpoints.items():
        bar = bar_by_index.get(point["bar_index"])
        if bar is None or bar["timestamp_utc"] != point["timestamp_utc"]:
            result["errors"].append(f"CH12_PIVOT_BAR_BINDING_MISMATCH:{label}")
        elif not (bar["low"] <= point["price"] <= bar["high"]):
            result["errors"].append(f"CH12_PIVOT_PRICE_OUTSIDE_AUTHENTICATED_OHLC:{label}")
    ordered = list(endpoints.values())
    if any(ordered[i]["bar_index"] >= ordered[i + 1]["bar_index"] for i in range(len(ordered) - 1)):
        result["errors"].append("CH12_AUTHENTICATED_PIVOTS_NOT_STRICTLY_ORDERED")

    # A Waterfall Effect is measured from the *first constituent Zigzag* of a
    # complex correction.  Parent W-X-Y labels are not interchangeable with
    # child A-B-C labels.  Accept only an explicit CH4-sealed pivot-ID binding.
    first_zigzag = None
    component = ch4.get("waterfall_first_zigzag_pivots")
    pivot_lineage = source_contract.get("pivot_lineage") if isinstance(source_contract.get("pivot_lineage"), Mapping) else {}
    if isinstance(component, Mapping):
        expected_keys = {"schema", "component_type", "origin_pivot_id", "wave_a_end_pivot_id",
                         "wave_b_end_pivot_id", "wave_c_end_pivot_id"}
        if set(component) != expected_keys or component.get("schema") != "CH4_FIRST_ZIGZAG_SUBSTRUCTURE_1_0" or component.get("component_type") != "ZIGZAG":
            result["errors"].append("CH12_WATERFALL_FIRST_ZIGZAG_BINDING_SCHEMA_INVALID")
        else:
            raw_ledger = pivot_lineage.get("pivot_ledger") if isinstance(pivot_lineage, Mapping) else None
            by_id = {str(row.get("pivot_id")): row for row in raw_ledger or [] if isinstance(row, Mapping)}
            ts_to_index = {bar["timestamp_utc"]: bar["bar_index"] for bar in bars}
            resolved = {}
            names = {"0": "origin_pivot_id", "a": "wave_a_end_pivot_id",
                     "b": "wave_b_end_pivot_id", "c": "wave_c_end_pivot_id"}
            for label, field in names.items():
                pivot_id = component.get(field)
                source_pivot = by_id.get(str(pivot_id)) if isinstance(pivot_id, str) else None
                stamp = _instant(source_pivot.get("timestamp")) if isinstance(source_pivot, Mapping) else None
                price = _number(source_pivot.get("price")) if isinstance(source_pivot, Mapping) else None
                stamp_text = stamp.isoformat(timespec="microseconds").replace("+00:00", "Z") if stamp else None
                bar_index = ts_to_index.get(stamp_text)
                if (not isinstance(pivot_id, str) or not isinstance(source_pivot, Mapping)
                        or stamp is None or price is None or bar_index is None):
                    result["errors"].append(f"CH12_WATERFALL_FIRST_ZIGZAG_PIVOT_UNRESOLVED:{label}")
                    continue
                bar = bar_by_index.get(bar_index) if "bar_by_index" in locals() else next((x for x in bars if x["bar_index"]==bar_index),None)
                if bar is None or not (bar["low"] <= price <= bar["high"]):
                    result["errors"].append(f"CH12_WATERFALL_FIRST_ZIGZAG_PIVOT_OUTSIDE_OHLC:{label}")
                    continue
                resolved[label] = {"label":label,"pivot_id":pivot_id,"bar_index":bar_index,
                    "price":price,"price_decimal":str(source_pivot.get("price")),"timestamp_utc":stamp_text}
            if len(resolved)==4 and not any(x.startswith("CH12_WATERFALL_FIRST_ZIGZAG") for x in result["errors"]):
                first_order = [resolved[k]["bar_index"] for k in ("0","a","b","c")]
                if all(first_order[i] < first_order[i+1] for i in range(3)):
                    first_zigzag = resolved
                else:
                    result["errors"].append("CH12_WATERFALL_FIRST_ZIGZAG_PIVOTS_NOT_STRICTLY_ORDERED")
    # The two impulse-extension Emulation cases need a *visible Zigzag* whose
    # 0/A/B/C pivot identity is explicitly sealed in CH4. It is not safe to
    # relabel arbitrary impulse endpoints or reuse the complex-correction
    # Waterfall first-Zigzag binding.
    emulation_visible_zigzag = None
    emulation_component = ch4.get("emulation_visible_zigzag_pivots")
    if isinstance(emulation_component, Mapping):
        required_keys = {"schema", "component_type", "origin_pivot_id", "wave_a_end_pivot_id",
                         "wave_b_end_pivot_id", "wave_c_end_pivot_id"}
        if (set(emulation_component) != required_keys or
                emulation_component.get("schema") != "CH4_EMULATION_VISIBLE_ZIGZAG_1_0" or
                emulation_component.get("component_type") != "ZIGZAG"):
            result["errors"].append("CH12_EMULATION_VISIBLE_ZIGZAG_BINDING_SCHEMA_INVALID")
        else:
            raw_ledger = pivot_lineage.get("pivot_ledger") if isinstance(pivot_lineage, Mapping) else None
            by_id = {str(row.get("pivot_id")): row for row in raw_ledger or [] if isinstance(row, Mapping)}
            ts_to_index = {bar["timestamp_utc"]: bar["bar_index"] for bar in bars}
            resolved = {}
            names = {"0": "origin_pivot_id", "a": "wave_a_end_pivot_id",
                     "b": "wave_b_end_pivot_id", "c": "wave_c_end_pivot_id"}
            for label, field in names.items():
                pivot_id = emulation_component.get(field)
                source_pivot = by_id.get(str(pivot_id)) if isinstance(pivot_id, str) else None
                stamp = _instant(source_pivot.get("timestamp")) if isinstance(source_pivot, Mapping) else None
                price = _number(source_pivot.get("price")) if isinstance(source_pivot, Mapping) else None
                stamp_text = stamp.isoformat(timespec="microseconds").replace("+00:00", "Z") if stamp else None
                bar_index = ts_to_index.get(stamp_text)
                if (not isinstance(pivot_id, str) or not isinstance(source_pivot, Mapping)
                        or stamp is None or price is None or bar_index is None):
                    result["errors"].append(f"CH12_EMULATION_VISIBLE_ZIGZAG_PIVOT_UNRESOLVED:{label}")
                    continue
                bar = bar_by_index.get(bar_index)
                if bar is None or not (bar["low"] <= price <= bar["high"]):
                    result["errors"].append(f"CH12_EMULATION_VISIBLE_ZIGZAG_PIVOT_OUTSIDE_OHLC:{label}")
                    continue
                resolved[label] = {"label": label, "pivot_id": pivot_id, "bar_index": bar_index,
                    "price": price, "price_decimal": str(source_pivot.get("price")), "timestamp_utc": stamp_text}
            if len(resolved) == 4 and not any(x.startswith("CH12_EMULATION_VISIBLE_ZIGZAG") for x in result["errors"]):
                indexes = [resolved[k]["bar_index"] for k in ("0", "a", "b", "c")]
                if all(indexes[i] < indexes[i + 1] for i in range(3)):
                    emulation_visible_zigzag = resolved
                else:
                    result["errors"].append("CH12_EMULATION_VISIBLE_ZIGZAG_PIVOTS_NOT_STRICTLY_ORDERED")
    if result["errors"]:
        return result

    result.update({
        "status": "EVIDENCE_VERIFIED", "pattern_family": family,
        "raw_pattern_family": raw_source_family, "extension": extension,
        "raw_extension": extension_raw, "is_terminal": "TERMINAL" in str(raw_source_family).upper(),
        "wave4_complexity": str(ch4.get("wave4_complexity") or ch4.get("wave4_complexity_classification") or "UNSPECIFIED").upper(),
        "first_zigzag_component": first_zigzag,
        "first_zigzag_component_sha256": _json_sha(first_zigzag) if first_zigzag else None,
        "emulation_visible_zigzag_component": emulation_visible_zigzag,
        "emulation_visible_zigzag_component_sha256": _json_sha(emulation_visible_zigzag) if emulation_visible_zigzag else None,
        "structure_labels": labels, "endpoints": endpoints, "bars": bars,
        "candidate_id": candidate_id,
        "candidate_identity_sha256": identity_sha,
        "ch4_ordered_wave_ids": list(ch4.get("ordered_wave_ids") or []),
        "ch4_structure_labels": list(structure_labels),
        "ch7_proof_tree": deepcopy(source_contract.get("ch7_proof_tree")) if isinstance(source_contract.get("ch7_proof_tree"), Mapping) else None,
        "ch7_proof_tree_sha256": (source_contract.get("ch7_evidence", {}).get("proof_tree_sha256")
                                  if isinstance(source_contract.get("ch7_evidence"), Mapping) else None),
        "ch7_evidence_sha256": source_contract.get("ch7_evidence_sha256"),
        "ch8_identity_sha256": source_contract.get("ch8_identity_sha256"),
        "instrument": ohlc.get("instrument"), "exchange": ohlc.get("exchange"),
        "ohlc_source_file_sha256": ohlc.get("source_file_sha256"),
        "normalized_bars_sha256": ohlc.get("normalized_bars_sha256"),
        "pivot_ledger_sha256": measured.get("pivot_ledger_sha256"),
        "point_ledger_sha256": measured.get("point_ledger_sha256"),
        "timeframe": source_contract.get("timeframe"),
        "immutable_cutoff": source_contract.get("immutable_cutoff"),
        "ch9_source_contract_sha256": source_contract.get("contract_sha256"),
        "evidence_sha256": _json_sha({
            "contract_sha256": auth.get("contract_sha256"),
            "source_contract_sha256": source_contract.get("contract_sha256"),
            "normalized_bars_sha256": ohlc.get("normalized_bars_sha256"),
            "pivot_ledger_sha256": measured.get("pivot_ledger_sha256"),
            "endpoints": endpoints,
        }),
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    })
    return result


def point(ctx: Mapping[str, Any], label: str) -> dict[str, Any] | None:
    endpoints = ctx.get("endpoints") if isinstance(ctx.get("endpoints"), Mapping) else {}
    value = endpoints.get(label.lower()) or endpoints.get(label.upper())
    return dict(value) if isinstance(value, Mapping) else None


def segment_length(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> float | None:
    if not isinstance(a, Mapping) or not isinstance(b, Mapping):
        return None
    x, y = _number(a.get("price")), _number(b.get("price"))
    return abs(y - x) if x is not None and y is not None else None


def ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator



def exact_ratio_match(numerator: float | None, denominator: float | None, targets: Sequence[str]) -> str | None:
    """Exact decimal ratio matching; deliberately has no tolerance parameter."""
    if numerator is None or denominator in (None, 0):
        return None
    try:
        value = Decimal(str(numerator)) / Decimal(str(denominator))
        for target in targets:
            if value == Decimal(str(target)):
                return str(target)
    except (InvalidOperation, ValueError, TypeError):
        return None
    return None

def decimal_price(point: Mapping[str, Any] | None) -> Decimal | None:
    if not isinstance(point, Mapping):
        return None
    try:
        value = Decimal(str(point.get("price_decimal", point.get("price"))))
        return value if value.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def segment_length_decimal(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> Decimal | None:
    pa, pb = decimal_price(a), decimal_price(b)
    return abs(pb - pa) if pa is not None and pb is not None else None


def projected_price_level(base_point: Mapping[str, Any] | None,
                          segment_start: Mapping[str, Any] | None,
                          segment_end: Mapping[str, Any] | None,
                          ratio_value: str, direction: int) -> dict[str, Any] | None:
    """Project a source ratio using exact authenticated decimal pivot prices."""
    base = decimal_price(base_point)
    length = segment_length_decimal(segment_start, segment_end)
    if base is None or length is None or direction not in {-1, 1}:
        return None
    try:
        level = base + Decimal(direction) * Decimal(str(ratio_value)) * length
    except (InvalidOperation, ValueError, ArithmeticError):
        return None
    return {"value": float(level), "value_decimal": format(level, "f"),
            "ratio": str(ratio_value), "direction": direction,
            "base_price_decimal": format(base, "f"),
            "segment_length_decimal": format(length, "f")}


def projected_price_from_length(base_value: Any, segment_length: Any,
                                ratio_value: str, direction: int) -> dict[str, Any] | None:
    """Project an exact Fib level from a measured OHLC extreme and pivot length."""
    try:
        base = Decimal(str(base_value))
        length = Decimal(str(segment_length))
        if not base.is_finite() or not length.is_finite() or length < 0 or direction not in {-1, 1}:
            return None
        level = base + Decimal(direction) * Decimal(str(ratio_value)) * length
    except (InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None
    return {"value": float(level), "value_decimal": format(level, "f"),
            "ratio": str(ratio_value), "direction": direction}


def compare_segment_ratio(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None,
                          c: Mapping[str, Any] | None, d: Mapping[str, Any] | None,
                          target: str) -> int | None:
    """Compare |a-b| / |c-d| with a source-defined decimal threshold.

    Returns -1, 0, or 1. The comparison is performed on original authenticated
    decimal pivot values, never on float-subtracted segment lengths.
    """
    if not all(isinstance(x, Mapping) for x in (a, b, c, d)):
        return None
    try:
        numerator = abs(Decimal(str(b.get("price_decimal", b.get("price")))) -
                        Decimal(str(a.get("price_decimal", a.get("price")))))
        denominator = abs(Decimal(str(d.get("price_decimal", d.get("price")))) -
                          Decimal(str(c.get("price_decimal", c.get("price")))))
        if denominator == 0:
            return None
        lhs = numerator
        rhs = Decimal(str(target)) * denominator
        return -1 if lhs < rhs else 1 if lhs > rhs else 0
    except (InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None


def exact_decimal_ratio_match(numerator: Any, denominator: Any, targets: Sequence[str]) -> str | None:
    """Match a measured length ratio against source constants without float conversion."""
    try:
        n, d = Decimal(str(numerator)), Decimal(str(denominator))
        if not n.is_finite() or not d.is_finite() or d == 0:
            return None
        value = n / d
        for target in targets:
            if value == Decimal(str(target)):
                return str(target)
    except (InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None
    return None


def exact_segment_ratio(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None,
                        c: Mapping[str, Any] | None, d: Mapping[str, Any] | None,
                        targets: Sequence[str]) -> str | None:
    """Compare exact source ratios using original decimal price strings.

    Geometry may use floats, but Fibonacci equality checks must not subtract
    binary floats first.  `price_decimal` is carried from the authenticated
    pivot ledger so 6.18 / 10 remains exactly 0.618.
    """
    if not all(isinstance(x, Mapping) for x in (a, b, c, d)):
        return None
    try:
        ab = abs(Decimal(str(b.get("price_decimal", b.get("price")))) -
                 Decimal(str(a.get("price_decimal", a.get("price")))))
        cd = abs(Decimal(str(d.get("price_decimal", d.get("price")))) -
                 Decimal(str(c.get("price_decimal", c.get("price")))))
        if cd == 0:
            return None
        ratio_value = ab / cd
        for target in targets:
            if ratio_value == Decimal(str(target)):
                return str(target)
    except (InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None
    return None


class MeasuredLine(NamedTuple):
    slope: float
    intercept: float
    start: Mapping[str, Any]
    end: Mapping[str, Any]


def parallel_line_through(anchor: Mapping[str, Any] | None,
                           source_start: Mapping[str, Any] | None,
                           source_end: Mapping[str, Any] | None) -> MeasuredLine | None:
    """Construct an exact parallel through an authenticated pivot anchor."""
    if not all(isinstance(x, Mapping) for x in (anchor, source_start, source_end)):
        return None
    try:
        x0, x1, xa = (x.get("bar_index") for x in (source_start, source_end, anchor))
        if not all(isinstance(x, int) for x in (x0, x1, xa)) or x0 == x1:
            return None
        y0, y1, ya = (decimal_price(x) for x in (source_start, source_end, anchor))
        if any(x is None for x in (y0, y1, ya)):
            return None
        x2 = xa + (x1 - x0)
        y2 = ya + (y1 - y0)
        endpoint = {"bar_index": x2, "price": float(y2), "price_decimal": format(y2, "f")}
        return line(anchor, endpoint)
    except (InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None


def line_band_contains_bar(baseline: tuple[float, float] | None,
                           parallel: tuple[float, float] | None,
                           bar: Mapping[str, Any]) -> bool | None:
    """Whether a full OHLC range is inside two authenticated parallel boundaries."""
    if not isinstance(baseline, MeasuredLine) or not isinstance(parallel, MeasuredLine):
        return None
    index = bar.get("bar_index")
    if not isinstance(index, int):
        return None
    upper_side = _line_delta_sign(baseline, parallel.start["bar_index"],
                                  parallel.start.get("price_decimal", parallel.start.get("price")))
    if upper_side in (None, 0):
        # Parallel lines with identical anchors collapse to a zero-width band.
        return None
    low = bar.get("low_decimal", bar.get("low"))
    high = bar.get("high_decimal", bar.get("high"))
    if upper_side > 0:
        low_vs_base = _line_delta_sign(baseline, index, low)
        high_vs_parallel = _line_delta_sign(parallel, index, high)
        return low_vs_base is not None and high_vs_parallel is not None and low_vs_base >= 0 and high_vs_parallel <= 0
    low_vs_parallel = _line_delta_sign(parallel, index, low)
    high_vs_base = _line_delta_sign(baseline, index, high)
    return low_vs_parallel is not None and high_vs_base is not None and low_vs_parallel >= 0 and high_vs_base <= 0


def _line_delta_sign(ln: tuple[float, float] | None, point_index: int, price: Any) -> int | None:
    """Return the exact sign of price minus the line at bar_index."""
    if ln is None or not isinstance(ln, MeasuredLine):
        return None
    try:
        start, end = ln.start, ln.end
        x0, x1 = int(start["bar_index"]), int(end["bar_index"])
        y0, y1 = decimal_price(start), decimal_price(end)
        y = Decimal(str(price))
        if x0 == x1 or y0 is None or y1 is None or not y.is_finite():
            return None
        den = x1 - x0
        numerator = (y - y0) * Decimal(den) - (y1 - y0) * Decimal(point_index - x0)
        if den < 0:
            numerator = -numerator
        return 1 if numerator > 0 else -1 if numerator < 0 else 0
    except (KeyError, InvalidOperation, ValueError, TypeError, ArithmeticError):
        return None


def line(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> tuple[float, float] | None:
    if not isinstance(a, Mapping) or not isinstance(b, Mapping):
        return None
    ax, bx = a.get("bar_index"), b.get("bar_index")
    ay, by = _number(a.get("price")), _number(b.get("price"))
    if not isinstance(ax, int) or not isinstance(bx, int) or ax == bx or ay is None or by is None:
        return None
    slope = (by - ay) / (bx - ax)
    return MeasuredLine(slope, ay - slope * ax, dict(a), dict(b))


def exact_line_slopes_equal(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None,
                            c: Mapping[str, Any] | None, d: Mapping[str, Any] | None) -> bool | None:
    """Compare two line slopes by cross multiplication, without float division."""
    if not all(isinstance(x, Mapping) for x in (a, b, c, d)):
        return None
    try:
        ax, bx, cx, dx = (x.get("bar_index") for x in (a, b, c, d))
        if not all(isinstance(x, int) for x in (ax, bx, cx, dx)) or ax == bx or cx == dx:
            return None
        ay, by, cy, dy = (decimal_price(x) for x in (a, b, c, d))
        if any(x is None for x in (ay, by, cy, dy)):
            return None
        return (by - ay) * Decimal(dx - cx) == (dy - cy) * Decimal(bx - ax)
    except (InvalidOperation, TypeError, ValueError, ArithmeticError):
        return None


def line_value(ln: tuple[float, float], bar_index: int) -> float:
    return ln[0] * bar_index + ln[1]


def path(ctx: Mapping[str, Any], start: Mapping[str, Any] | None,
         end: Mapping[str, Any] | None, *, include_start: bool = False) -> list[dict[str, Any]]:
    if not isinstance(start, Mapping) or not isinstance(end, Mapping):
        return []
    first, last = start.get("bar_index"), end.get("bar_index")
    bars = ctx.get("bars") if isinstance(ctx.get("bars"), list) else []
    if not isinstance(first, int) or not isinstance(last, int) or last < first:
        return []
    return [dict(bar) for bar in bars if first <= bar["bar_index"] <= last
            and (include_start or bar["bar_index"] > first)]


def reference_side(ln: tuple[float, float] | None, ref: Mapping[str, Any] | None) -> int:
    if ln is None or not isinstance(ref, Mapping):
        return 0
    index = ref.get("bar_index")
    value = ref.get("price_decimal", ref.get("price"))
    if not isinstance(index, int):
        return 0
    sign = _line_delta_sign(ln, index, value)
    return sign if sign is not None else 0


def line_events(ctx: Mapping[str, Any], ln: tuple[float, float] | None,
                ref: Mapping[str, Any] | None, bars: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Measure line touches, strict breaches and false-break recovery with exact line geometry."""
    side = reference_side(ln, ref)
    if ln is None or side == 0 or not isinstance(ln, MeasuredLine):
        return {"status": "UNTESTABLE", "events": [], "false_breaks": [], "reference_side": side}
    events: list[dict[str, Any]] = []
    false_breaks: list[dict[str, Any]] = []
    pending_episode: dict[str, Any] | None = None
    for bar in bars:
        index = bar.get("bar_index")
        if not isinstance(index, int):
            continue
        low_value = bar.get("low_decimal", bar.get("low"))
        high_value = bar.get("high_decimal", bar.get("high"))
        close_value = bar.get("close_decimal", bar.get("close"))
        low_sign = _line_delta_sign(ln, index, low_value)
        high_sign = _line_delta_sign(ln, index, high_value)
        close_sign = _line_delta_sign(ln, index, close_value)
        if None in (low_sign, high_sign, close_sign):
            continue
        y = line_value(ln, index)
        touched = low_sign <= 0 <= high_sign
        if side > 0:
            breached = low_sign < 0
            recovered_close = close_sign >= 0
            close_beyond = close_sign < 0
            depth = max(0.0, y - float(bar.get("low", low_value))) if breached else 0.0
        else:
            breached = high_sign > 0
            recovered_close = close_sign <= 0
            close_beyond = close_sign > 0
            depth = max(0.0, float(bar.get("high", high_value)) - y) if breached else 0.0
        if breached:
            event = {"bar_index": index, "timestamp_utc": bar.get("timestamp_utc"),
                     "line_value": y, "bar_low": bar.get("low"), "bar_high": bar.get("high"),
                     "bar_close": bar.get("close"), "range_breach": True,
                     "close_beyond_line": bool(close_beyond), "breach_depth": depth,
                     "exact_line_comparison": True}
            events.append(event)
            if pending_episode is None:
                pending_episode = dict(event)
            if recovered_close:
                false_breaks.append(dict(pending_episode,
                    recovery_bar_index=index, recovery_timestamp_utc=bar.get("timestamp_utc"),
                    recovery_close=bar.get("close"), false_break_basis="BREACH_FOLLOWED_BY_CLOSE_RECOVERY"))
                pending_episode = None
        else:
            if touched:
                events.append({"bar_index": index, "timestamp_utc": bar.get("timestamp_utc"),
                               "line_value": y, "touch_only": True, "range_breach": False,
                               "exact_line_comparison": True})
            if pending_episode is not None and recovered_close:
                false_breaks.append(dict(pending_episode,
                    recovery_bar_index=index, recovery_timestamp_utc=bar.get("timestamp_utc"),
                    recovery_close=bar.get("close"), false_break_basis="BREACH_FOLLOWED_BY_LATER_CLOSE_RECOVERY"))
                pending_episode = None
    return {"status": "MEASURED", "events": events, "false_breaks": false_breaks,
            "unrecovered_breach": pending_episode, "reference_side": side,
            "slope": ln[0], "intercept": ln[1], "exact_line_geometry": True}


def first_line_break(ctx: Mapping[str, Any], ln: tuple[float, float] | None,
                     ref: Mapping[str, Any] | None, after_index: int) -> dict[str, Any]:
    side = reference_side(ln, ref)
    if ln is None or side == 0 or not isinstance(ln, MeasuredLine):
        return {"status": "UNTESTABLE", "first_break": None}
    bars = [bar for bar in ctx.get("bars", []) if bar.get("bar_index", -1) > after_index]
    if not bars:
        return {"status": "UNTESTABLE", "first_break": None, "reason": "NO_POST_ENDPOINT_OHLC_OBSERVATIONS"}
    for bar in bars:
        index = bar["bar_index"]
        low_sign = _line_delta_sign(ln, index, bar.get("low_decimal", bar.get("low")))
        high_sign = _line_delta_sign(ln, index, bar.get("high_decimal", bar.get("high")))
        if (side > 0 and low_sign is not None and low_sign < 0) or (side < 0 and high_sign is not None and high_sign > 0):
            y = line_value(ln, index)
            close_sign = _line_delta_sign(ln, index, bar.get("close_decimal", bar.get("close")))
            return {"status": "OBSERVED", "first_break": {
                "bar_index": index, "timestamp_utc": bar["timestamp_utc"],
                "line_value": y, "bar_low": bar["low"], "bar_high": bar["high"],
                "bar_close": bar["close"], "close_beyond_line": bool(close_sign is not None and (close_sign < 0 if side > 0 else close_sign > 0)),
                "exact_line_comparison": True}}
    return {"status": "NOT_OBSERVED", "first_break": None, "post_endpoint_bar_count": len(bars),
            "exact_line_geometry": True}


def first_touch_on_path(ctx: Mapping[str, Any], start: Mapping[str, Any] | None,
                        end: Mapping[str, Any] | None, level: float) -> dict[str, Any] | None:
    """Return first observation reaching a projected level, including gaps.

    A candle need not straddle the exact price to demonstrate that a directional
    move reached/exceeded the level. Exact range intersection is retained as a
    separate field.
    """
    if not isinstance(start, Mapping) or not isinstance(end, Mapping):
        return None
    start_price = decimal_price(start); end_price = decimal_price(end)
    if start_price is None or end_price is None or start_price == end_price:
        return None
    direction = 1 if end_price > start_price else -1
    try:
        level_d = Decimal(str(level))
    except (InvalidOperation, ValueError, TypeError):
        return None
    for bar in path(ctx, start, end, include_start=True):
        try:
            high_d = Decimal(str(bar.get("high_decimal", bar["high"])))
            low_d = Decimal(str(bar.get("low_decimal", bar["low"])))
        except (InvalidOperation, ValueError, TypeError):
            continue
        reached = high_d >= level_d if direction > 0 else low_d <= level_d
        if reached:
            exact_touch = low_d <= level_d <= high_d
            return {"bar_index": bar["bar_index"], "timestamp_utc": bar["timestamp_utc"],
                    "level": float(level_d), "level_decimal": format(level_d, "f"),
                    "bar_low": bar["low"], "bar_high": bar["high"],
                    "bar_close": bar["close"], "reached_or_exceeded": True,
                    "exact_range_touch": exact_touch, "gap_through_level": not exact_touch}
    return None

def observed_reversal_after_level(ctx: Mapping[str, Any], touch: Mapping[str, Any],
                                  direction: int) -> dict[str, Any] | None:
    """Return the first post-touch close back across the touched level."""
    try:
        level = Decimal(str(touch.get("level_decimal", touch.get("level"))))
    except (InvalidOperation, ValueError, TypeError):
        return None
    index = touch.get("bar_index")
    if not isinstance(index, int):
        return None
    for bar in ctx.get("bars", []):
        if bar.get("bar_index", -1) <= index:
            continue
        try:
            close = Decimal(str(bar.get("close_decimal", bar["close"])))
        except (InvalidOperation, ValueError, TypeError):
            continue
        if (direction < 0 and close > level) or (direction > 0 and close < level):
            return {"bar_index": bar["bar_index"], "timestamp_utc": bar["timestamp_utc"],
                    "close": float(close), "close_decimal": format(close, "f"),
                    "reversal_relative_to_level": float(close - level)}
    return None



def first_level_reach(ctx: Mapping[str, Any], start: Mapping[str, Any] | None,
                      end: Mapping[str, Any] | None, level: float, direction: int) -> dict[str, Any] | None:
    """First OHLC observation that reaches/exceeds a projected level in direction."""
    if direction not in {-1, 1} or not isinstance(start, Mapping) or not isinstance(end, Mapping):
        return None
    try:
        level_d = Decimal(str(level))
    except (InvalidOperation, ValueError, TypeError):
        return None
    for bar in path(ctx, start, end, include_start=True):
        try:
            high_d = Decimal(str(bar.get("high_decimal", bar["high"])))
            low_d = Decimal(str(bar.get("low_decimal", bar["low"])))
        except (InvalidOperation, ValueError, TypeError):
            continue
        reached = high_d >= level_d if direction > 0 else low_d <= level_d
        if reached:
            exact_touch = low_d <= level_d <= high_d
            return {"bar_index": bar["bar_index"], "timestamp_utc": bar["timestamp_utc"],
                    "level": float(level_d), "level_decimal": format(level_d, "f"),
                    "bar_low": bar["low"], "bar_high": bar["high"],
                    "bar_close": bar["close"], "reached_or_exceeded": True,
                    "exact_range_touch": exact_touch, "gap_through_level": not exact_touch}
    return None

def scan_level(ctx: Mapping[str, Any], level: float, start_index: int,
               direction: int) -> dict[str, Any] | None:
    """First post-index OHLC observation reaching a projected continuation level."""
    if direction not in {-1, 1}:
        return None
    try:
        level_d = Decimal(str(level))
    except (InvalidOperation, ValueError, TypeError):
        return None
    for bar in ctx.get("bars", []):
        if bar.get("bar_index", -1) <= start_index:
            continue
        try:
            high_d = Decimal(str(bar.get("high_decimal", bar["high"])))
            low_d = Decimal(str(bar.get("low_decimal", bar["low"])))
        except (InvalidOperation, ValueError, TypeError):
            continue
        reached = high_d >= level_d if direction > 0 else low_d <= level_d
        if reached:
            exact_touch = low_d <= level_d <= high_d
            return {"bar_index": bar["bar_index"], "timestamp_utc": bar["timestamp_utc"],
                    "level": float(level_d), "level_decimal": format(level_d, "f"),
                    "bar_low": bar["low"], "bar_high": bar["high"],
                    "bar_close": bar["close"], "reached_or_exceeded": True,
                    "exact_range_touch": exact_touch, "gap_through_level": not exact_touch}
    return None


__all__ = ["SCHEMA", "build_authenticated_context", "point", "segment_length", "ratio", "exact_ratio_match", "line",
           "line_value", "path", "reference_side", "line_events", "first_line_break",
           "first_touch_on_path", "first_level_reach", "observed_reversal_after_level", "scan_level",
           "exact_segment_ratio", "exact_decimal_ratio_match", "compare_segment_ratio", "decimal_price", "segment_length_decimal",
           "projected_price_level", "projected_price_from_length", "exact_line_slopes_equal",
           "parallel_line_through", "line_band_contains_bar"]
