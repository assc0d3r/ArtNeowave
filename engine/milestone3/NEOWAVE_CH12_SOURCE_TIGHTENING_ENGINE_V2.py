#!/usr/bin/env python3
"""NEOWAVE Chapter-12 Source Tightening Engine (CH12-ST-2.1).

This module encodes deterministic, auditable diagnostics derived from the user's
Master Bible Chapter 12 (Advanced Neely Extensions). It deliberately separates:

- geometry that can be recomputed from structured endpoints/bars,
- source-backed rule predicates,
- source-dependent pattern context that cannot be inferred safely,
- diagnostics that must remain UNTESTABLE when required evidence is absent.

It does not invent wave endpoints or silently relabel patterns. It consumes a
candidate pattern/state produced upstream and returns rule evidence that a
canonical structural engine may use for elimination/ranking.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

_M3_DIR = Path(__file__).resolve().parent
if str(_M3_DIR) not in sys.path:
    sys.path.insert(0, str(_M3_DIR))
from neowave_ch12_missing_wave_policy import (  # noqa: E402
    PATTERN_MINIMUMS as _CH12_MW_MINIMUMS,
    evaluate_missing_wave_count,
    likely_hidden_correction,
    normalize_pattern_key as _normalize_mw_pattern_key,
    normalize_point_count as _normalize_mw_point_count,
)
from neowave_ch12_missing_wave_evidence_input_contract_v1 import (  # noqa: E402
    validate_missing_wave_evidence_input,
)
from neowave_ch12_rule_registry import (  # noqa: E402
    REGISTRY_SHA256 as CH12_RULE_REGISTRY_SHA256,
    REGISTRY as CH12_RULE_REGISTRY,
    RULES as CH12_CLOSED_RULES,
    SECTIONS as CH12_REGISTRY_SECTIONS,
    section_source as _ch12_section_source,
    registry_attestation as _ch12_registry_attestation,
    rule_entry as _ch12_rule_entry,
    validate_rule_row as _validate_registry_rule_row,
    validate_section_source as _validate_registry_section_source,
    applicability_error as _ch12_applicability_error,
    not_applicable_predicate_valid as _ch12_na_predicate_valid,
    registry_summary as _ch12_registry_summary,
    expected_applicable_rule_ids as _expected_ch12_applicable_rules,
    _family as _ch12_candidate_family,
    _extension as _ch12_candidate_extension,
)

import pandas as pd

from neowave_ch12_emulation_reverse_logic import (  # noqa: E402
    evaluate_emulation as _evaluate_measured_emulation,
    evaluate_reverse_logic_batch as _evaluate_reverse_logic_batch,
)
from neowave_ch12_measured_predicates import (  # noqa: E402
    build_authenticated_context as _build_authenticated_market_context,
    point as _mpoint, segment_length as _msegment_length, ratio as _mratio,
    line as _mline, line_value as _mline_value, path as _mpath,
    line_events as _mline_events, first_line_break as _mfirst_line_break,
    first_touch_on_path as _mfirst_touch_on_path,
    first_level_reach as _mfirst_level_reach,
    observed_reversal_after_level as _mobserved_reversal_after_level,
    scan_level as _mscan_level,
    exact_ratio_match as _mexact_ratio_match,
    exact_segment_ratio as _mexact_segment_ratio,
    compare_segment_ratio as _mcompare_segment_ratio,
    segment_length_decimal as _msegment_length_decimal,
    projected_price_level as _mprojected_price_level,
    projected_price_from_length as _mprojected_price_from_length,
    exact_line_slopes_equal as _mexact_line_slopes_equal,
    decimal_price as _mdecimal_price,
    exact_decimal_ratio_match as _mexact_decimal_ratio_match,
    parallel_line_through as _mparallel_line_through,
    line_band_contains_bar as _mline_band_contains_bar,
)

ENGINE_VERSION = "CH12-ST-2.3-MEASURED"
FIB = {"382": 0.382, "618": 0.618, "100": 1.0, "1382": 1.382, "1618": 1.618, "2618": 2.618}
EPS = 1e-9

# Source locators are reconstructed from the digest-pinned 513-page Master Bible registry.
# Printed Chapter-12 pages and physical PDF page coordinates remain separate fields.
# The registry contains explicit unresolved locators; those never become PASS.
SOURCE_MAP = {section: _ch12_section_source(section) for section in CH12_REGISTRY_SECTIONS}

MISSING_WAVE_MINIMUM_DATA_POINTS = dict(_CH12_MW_MINIMUMS)


def _hash(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()



def _ch12_preserve_input_value(value: Any, _seen=None, _depth: int = 0) -> Any:
    """Create a bounded JSON-safe snapshot of the exact CH12 ingress value.

    JSON-native values are retained recursively. Cycles, non-finite floats,
    bytes, sets, non-string mapping keys and opaque Python objects are represented
    explicitly so malformed inputs remain auditable and hashable.
    """
    import base64
    if _seen is None:
        _seen = set()
    if _depth > 64:
        return {"__snapshot_marker__": "MAX_DEPTH_REACHED", "__python_type__": type(value).__name__}
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__nonfinite_float__": repr(value)}
    if isinstance(value, bytes):
        return {"__bytes_base64__": base64.b64encode(value).decode("ascii")}
    if isinstance(value, bytearray):
        return {"__bytearray_base64__": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, Mapping):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            if all(isinstance(key, str) for key in value.keys()):
                return {key: _ch12_preserve_input_value(item, _seen, _depth + 1) for key, item in value.items()}
            pairs = [[_ch12_preserve_input_value(key, _seen, _depth + 1),
                      _ch12_preserve_input_value(item, _seen, _depth + 1)] for key, item in value.items()]
            pairs.sort(key=lambda pair: json.dumps(pair[0], sort_keys=True, separators=(",", ":"), ensure_ascii=True))
            return {"__mapping_entries__": pairs, "__python_type__": type(value).__name__}
        finally:
            _seen.discard(ident)
    if isinstance(value, (list, tuple)):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            return [_ch12_preserve_input_value(item, _seen, _depth + 1) for item in value]
        finally:
            _seen.discard(ident)
    if isinstance(value, (set, frozenset)):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            items = [_ch12_preserve_input_value(item, _seen, _depth + 1) for item in value]
            items.sort(key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
            return {"__set_items__": items, "__python_type__": type(value).__name__}
        finally:
            _seen.discard(ident)
    try:
        rendered = repr(value)
    except Exception as exc:
        rendered = f"<repr-failed:{type(exc).__name__}>"
    return {"__python_type__": f"{type(value).__module__}.{type(value).__qualname__}",
            "__repr__": rendered[:8192], "__snapshot_marker__": "OPAQUE_OBJECT_REPR"}


def _ch12_snapshot_is_complete(snapshot: Any) -> bool:
    if isinstance(snapshot, Mapping):
        if snapshot.get("__snapshot_marker__") in {"MAX_DEPTH_REACHED", "CIRCULAR_REFERENCE", "OPAQUE_OBJECT_REPR"}:
            return False
        return all(_ch12_snapshot_is_complete(value) for value in snapshot.values())
    if isinstance(snapshot, list):
        return all(_ch12_snapshot_is_complete(value) for value in snapshot)
    return True


def input_record_metadata(value: Any, *, input_index: int = 0,
                          input_source_field: Optional[str] = None,
                          source_item_index: Optional[int] = None) -> Dict[str, Any]:
    """Fingerprint raw CH12 input before candidate parsing or evidence binding."""
    snapshot = _ch12_preserve_input_value(value)
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return {
        "input_index": int(input_index),
        "input_source_field": input_source_field,
        "source_item_index": int(input_index if source_item_index is None else source_item_index),
        "record_hash": digest,
        "input_record_sha256": digest,
        "record_hash_algorithm": "SHA256",
        "record_hash_basis": "CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1",
        "raw_record_snapshot": snapshot,
        "raw_record_snapshot_complete": _ch12_snapshot_is_complete(snapshot),
        "raw_record_preserved": True,
        "hash_computed_before_normalization": True,
    }


def _ch12_rejected_input_row(meta: Mapping[str, Any], value: Any, *,
                             reason_code: str, detail: str,
                             error_type: str = "SCHEMA_VALIDATION") -> Dict[str, Any]:
    """Return a complete CH12 row for one malformed or failed input record."""
    candidate_id = value.get("candidate_id") if isinstance(value, Mapping) else None
    return {
        "engine": ENGINE_VERSION,
        "input_index": meta.get("input_index"),
        "input_source_field": meta.get("input_source_field"),
        "source_item_index": meta.get("source_item_index"),
        "candidate_id": candidate_id if isinstance(candidate_id, str) else None,
        "status": "FAILED_VALIDATION", "diagnostic_status": "FAILED_VALIDATION",
        "admission_status": "REJECTED",
        "malformed_record": reason_code in {"CH12_CANDIDATE_NOT_A_MAPPING", "CH12_CANDIDATE_ID_INVALID"},
        "malformed_reason": reason_code,
        "rejection_reason": {"code": reason_code, "detail": str(detail)},
        "validation_errors": [{"path": "$", "code": reason_code,
            "actual_type": type(value).__name__, "detail": str(detail), "error_type": error_type}],
        "record_hash": meta.get("record_hash"),
        "input_record_sha256": meta.get("input_record_sha256"),
        "record_hash_algorithm": meta.get("record_hash_algorithm"),
        "record_hash_basis": meta.get("record_hash_basis"),
        "raw_record_snapshot": meta.get("raw_record_snapshot"),
        "raw_record_snapshot_complete": bool(meta.get("raw_record_snapshot_complete", False)),
        "raw_record_preserved": bool(meta.get("raw_record_preserved", False)),
        "hash_computed_before_normalization": bool(meta.get("hash_computed_before_normalization", False)),
        "evidence_contract_status": "UNTESTABLE",
        "hard_blockers": [reason_code],
        "blocking_rule_ids": [reason_code], "rules": [], "executed_rule_ids": [],
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }

def _f(v: Any) -> Optional[float]:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _ratio(a: Any, b: Any) -> Optional[float]:
    a = _f(a); b = _f(b)
    if a is None or b in (None, 0):
        return None
    return a / b


def _near(x: Optional[float], target: float, tol: float = 0.04) -> bool:
    return x is not None and abs(x - target) <= tol


def _point(p: Mapping[str, Any]) -> Optional[Tuple[float, float]]:
    """Return (x, y) from endpoint.

    x uses explicit index/bar_index where available, otherwise an integer-like
    timestamp position supplied by upstream. Time cannot be reconstructed from
    unordered endpoints, so absent x makes line geometry UNTESTABLE.
    """
    x = p.get("index", p.get("bar_index", p.get("x")))
    y = p.get("price", p.get("y"))
    x = _f(x); y = _f(y)
    return (x, y) if x is not None and y is not None else None


def _line(a: Mapping[str, Any], b: Mapping[str, Any]) -> Optional[Tuple[float, float]]:
    pa, pb = _point(a), _point(b)
    if not pa or not pb or abs(pb[0] - pa[0]) <= EPS:
        return None
    m = (pb[1] - pa[1]) / (pb[0] - pa[0])
    c = pa[1] - m * pa[0]
    return m, c


def _line_y(line: Optional[Tuple[float, float]], x: float) -> Optional[float]:
    return None if line is None else line[0] * x + line[1]


def _same_side_signed(line: Tuple[float,float], point: Tuple[float,float], reference: Tuple[float,float]) -> bool:
    yp = point[1] - _line_y(line, point[0])
    yr = reference[1] - _line_y(line, reference[0])
    return yp * yr >= -EPS


def _crossed(line: Optional[Tuple[float,float]], point: Tuple[float,float], reference: Tuple[float,float]) -> Optional[bool]:
    if line is None:
        return None
    return not _same_side_signed(line, point, reference)


def _endpoints(candidate: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    eps = candidate.get("endpoints") or {}
    if isinstance(eps, Mapping):
        return {str(k).lower(): v for k, v in eps.items() if isinstance(v, Mapping)}
    out: Dict[str, Mapping[str, Any]] = {}
    if isinstance(eps, Sequence):
        for p in eps:
            if not isinstance(p, Mapping):
                continue
            lab = str(p.get("label", "")).strip().lower().replace("wave-", "").replace("wave", "")
            if lab:
                out[lab] = p
    return out


def _seg_len(a: Mapping[str, Any], b: Mapping[str, Any]) -> Optional[float]:
    pa, pb = _point(a), _point(b)
    if not pa or not pb:
        return None
    return abs(pb[1] - pa[1])


def _net_distance(a: Mapping[str, Any], b: Mapping[str, Any]) -> Optional[float]:
    # Same as price-axis endpoint distance. Kept explicit to prevent the former
    # implementation bug of summing absolute internal legs for 0->3.
    return _seg_len(a, b)


def _duration(a: Mapping[str, Any], b: Mapping[str, Any]) -> Optional[float]:
    pa, pb = _point(a), _point(b)
    if not pa or not pb:
        return None
    return abs(pb[0] - pa[0])


def _status(value: Optional[bool], *, missing="UNTESTABLE") -> str:
    return missing if value is None else ("PASS" if value else "FAIL")


def _rule(rule_id: str, result: str, evidence: Mapping[str, Any], *, severity="MAJOR", source_key="channeling", note: Optional[str]=None) -> Dict[str, Any]:
    """Create a Chapter 12 rule only through the digest-pinned closed registry."""
    entry = _ch12_rule_entry(rule_id)
    if entry is None:
        raise ValueError(f"CH12_RULE_ID_NOT_REGISTERED:{rule_id}")
    locator_id = str(entry["source_locator_id"])
    # Rule rows bind the exact rule-level locator object; section wrappers are
    # intentionally reserved for engine-level `source` metadata.
    from neowave_ch12_rule_registry import source_object as _ch12_source_object
    source = _ch12_source_object(locator_id)
    row = {
        "rule_id": rule_id,
        "section": entry["section"],
        "applicability_id": entry["applicability_id"],
        "registry_attestation": _ch12_registry_attestation(rule_id),
        "result": result,
        "severity": severity,
        "evidence": dict(evidence),
        "source": source,
    }
    if note:
        row["note"] = note
    return row


def _bars(candidate: Mapping[str, Any]) -> pd.DataFrame:
    rows = candidate.get("bars")
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return pd.DataFrame()
    x = pd.DataFrame(list(rows))
    if x.empty:
        return x
    # Canonical minimal column aliases.
    ren = {}
    for c in x.columns:
        k = str(c).lower().replace("_", "")
        if k in {"index", "barindex", "x"}: ren[c] = "index"
        elif k == "high": ren[c] = "High"
        elif k == "low": ren[c] = "Low"
        elif k == "close": ren[c] = "Close"
    x = x.rename(columns=ren)
    if "index" not in x.columns:
        x["index"] = range(len(x))
    for c in ["index","High","Low","Close"]:
        if c in x.columns: x[c] = pd.to_numeric(x[c], errors="coerce")
    return x.sort_values("index").reset_index(drop=True)


def _line_break_after(candidate: Mapping[str,Any], a: Mapping[str,Any], b: Mapping[str,Any], start: Mapping[str,Any], direction_reference: Mapping[str,Any]) -> Dict[str,Any]:
    line = _line(a,b)
    ps = _point(start); pr = _point(direction_reference)
    bars = _bars(candidate)
    if line is None or ps is None or pr is None or bars.empty or "Close" not in bars.columns:
        return {"status":"UNTESTABLE","first_break_index":None,"bars_to_break":None}
    post = bars[bars["index"] > ps[0]]
    for _, r in post.iterrows():
        p = (float(r["index"]), float(r["Close"]))
        crossed = _crossed(line,p,pr)
        if crossed:
            return {"status":"PASS","first_break_index":int(r["index"]),"bars_to_break":float(r["index"]-ps[0])}
    return {"status":"NOT_OBSERVED","first_break_index":None,"bars_to_break":None}


# ---------------------------------------------------------------------------
# CHN-2.0: source-specific channeling diagnostics
# ---------------------------------------------------------------------------

def _mctx_point(ctx: Mapping[str, Any], label: str) -> Optional[Mapping[str, Any]]:
    return _mpoint(ctx, label)


def _mctx_complete(ctx: Mapping[str, Any]) -> bool:
    return isinstance(ctx, Mapping) and ctx.get("status") == "EVIDENCE_VERIFIED"


def _mctx_rule_evidence(ctx: Mapping[str, Any], **values: Any) -> Dict[str, Any]:
    verified = _mctx_complete(ctx)
    return {
        "measurement_authority": "REVALIDATED_CH9_CH6_MDA_NORMALIZED_OHLC_AND_CH4_LABELS" if verified else "NONE",
        "authenticated_market_evidence_sha256": ctx.get("evidence_sha256"),
        "source_contract_sha256": ctx.get("ch9_source_contract_sha256"),
        "normalized_bars_sha256": ctx.get("normalized_bars_sha256"),
        "pivot_ledger_sha256": ctx.get("pivot_ledger_sha256"),
        "timeframe": ctx.get("timeframe"),
        "immutable_cutoff": ctx.get("immutable_cutoff"),
        **values,
    }


def _line_break_evidence(ctx: Mapping[str, Any], start: Mapping[str, Any],
                         end: Mapping[str, Any], reference: Mapping[str, Any]) -> Dict[str, Any]:
    ln = _mline(start, end)
    events = _mline_events(ctx, ln, reference, _mpath(ctx, start, end))
    return {"line": {"slope_per_bar": ln[0], "intercept": ln[1]} if ln else None, **events}


def _channeling_measured(candidate: Mapping[str, Any], *, market_context: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Chapter-12 channeling predicates from sealed OHLC and pivots only.

    Legacy caller fields such as `bars`, `channel_morphology`, `false_break_count`,
    `bd_line_broken_after_e`, and `running_double_three` are deliberately ignored.
    """
    ctx = market_context if isinstance(market_context, Mapping) else {}
    authenticated = _mctx_complete(ctx)
    fam = str(ctx.get("pattern_family") if authenticated else _ch12_candidate_family(candidate))
    ext = str(ctx.get("extension") if authenticated else _ch12_candidate_extension(candidate))
    e = ctx.get("endpoints") if authenticated and isinstance(ctx.get("endpoints"), Mapping) else {}
    rules: List[Dict[str, Any]] = []

    def ep(name: str) -> Optional[Mapping[str, Any]]:
        value = e.get(name.lower()) if isinstance(e, Mapping) else None
        return value if isinstance(value, Mapping) else None

    p0,p1,p2,p3,p4,p5 = (ep("0"),ep("1"),ep("2"),ep("3"),ep("4"),ep("5"))
    pa,pb,pc,pd,pe = (ep("a"),ep("b"),ep("c"),ep("d"),ep("e"))
    auth_evidence = _mctx_rule_evidence(ctx) if authenticated else {
        "measurement_authority": "NONE", "evidence_contract_status": ctx.get("contract_status", "UNTESTABLE"),
        "reason": "AUTHENTICATED_CH12_MARKET_PATH_REQUIRED; ALL_CALLER_SUPPLIED_GEOMETRY_IGNORED"}

    if fam == "IMPULSE":
        if all((p0,p1,p2,p3)):
            ln02 = _mline(p0,p2)
            w3_path = _mpath(ctx,p2,p3)
            ev02 = _mline_events(ctx,ln02,p1,w3_path) if authenticated else {"status":"UNTESTABLE","events":[],"false_breaks":[]}
            w1 = _msegment_length(p0,p1); w3 = _msegment_length(p2,p3)
            ratio31 = _mratio(w3,w1)
            breached = bool(ev02.get("status") == "MEASURED" and any(x.get("range_breach") for x in ev02.get("events",[])))
            full_path = authenticated and bool(w3_path)
            state = "FAIL" if breached else "PASS" if full_path and ev02.get("status")=="MEASURED" else "UNTESTABLE"
            rules.append(_rule("CHN-W2-0_2-INTEGRITY",state,_mctx_rule_evidence(ctx,
                line_0_2={"slope_per_bar":ln02[0],"intercept":ln02[1]} if ln02 else None,
                wave3_path_bar_count=len(w3_path),wave3_break_events=ev02.get("events",[]),
                wave3_vs_wave1=ratio31,wave3_reached_61_8_percent=(ratio31 is not None and ratio31>=.618),
                interpretation="ANY_STRICT_WAVE3_RANGE_CROSSING_OF_TRUE_0_2_LINE_IS_A_BREAK; BELOW_61_8_PERCENT_MEANS_WAVE2_REMAINS_IN_PROGRESS_IF_BREAK_OCCURS"),
                severity="HARD"))
        else:
            rules.append(_rule("CHN-W2-0_2-INTEGRITY","UNTESTABLE",_mctx_rule_evidence(ctx,
                reason="SEALED_0_1_2_3_PIVOTS_REQUIRED"),severity="HARD"))

        if all((p2,p3,p4,p5)):
            ln24 = _mline(p2,p4)
            w3_events = _mline_events(ctx,ln24,p3,_mpath(ctx,p2,p3)) if authenticated else {"status":"UNTESTABLE","events":[]}
            w5_events = _mline_events(ctx,ln24,p3,_mpath(ctx,p4,p5)) if authenticated else {"status":"UNTESTABLE","events":[]}
            w3_break = any(x.get("range_breach") for x in w3_events.get("events",[]))
            w5_break = any(x.get("range_breach") for x in w5_events.get("events",[]))
            terminal_exception = bool(ctx.get("is_terminal"))
            state = "FAIL" if w3_break or (w5_break and not terminal_exception) else (
                "PASS" if authenticated and w3_events.get("status")=="MEASURED" and w5_events.get("status")=="MEASURED" else "UNTESTABLE")
            rules.append(_rule("CHN-W5-STAY-ON-IMPULSE-SIDE-2_4",state,_mctx_rule_evidence(ctx,
                line_2_4={"slope_per_bar":ln24[0],"intercept":ln24[1]} if ln24 else None,
                wave3_break_events=w3_events.get("events",[]),wave5_break_events=w5_events.get("events",[]),
                terminal_exception_from_sealed_ch4=terminal_exception,
                exception_applied_only_to_wave5=bool(w5_break and terminal_exception)),severity="HARD"))

            # The Real 2-4 rule is explicitly time-based, not candle-count based.
            break_after = _mfirst_line_break(ctx,ln24,p3,p5["bar_index"]) if authenticated and ln24 else {"status":"UNTESTABLE","first_break":None}
            duration_w5 = (datetime.fromisoformat(p5["timestamp_utc"].replace("Z","+00:00"))-
                           datetime.fromisoformat(p4["timestamp_utc"].replace("Z","+00:00"))).total_seconds()
            if break_after.get("status")=="OBSERVED":
                br_time = datetime.fromisoformat(break_after["first_break"]["timestamp_utc"].replace("Z","+00:00"))
                p5_time = datetime.fromisoformat(p5["timestamp_utc"].replace("Z","+00:00"))
                elapsed = (br_time-p5_time).total_seconds()
                timely = elapsed <= duration_w5
                result = "PASS" if timely else "FAIL"
            elif break_after.get("status")=="NOT_OBSERVED":
                elapsed=None; timely=None; result="PENDING"
            else:
                elapsed=None; timely=None; result="UNTESTABLE"
            post = [b for b in (ctx.get("bars") or []) if authenticated and b["bar_index"]>p5["bar_index"]]
            # Terminal impulse activity commonly breaks the larger 2-4 line while
            # forming; this is measured separately and does not waive completion.
            terminal_during_w5 = bool(terminal_exception and w5_break)
            return_to_w4 = None
            if post:
                if p3["price"] > p2["price"]:
                    return_to_w4 = min(b["low"] for b in post) <= p4["price"]
                elif p3["price"] < p2["price"]:
                    return_to_w4 = max(b["high"] for b in post) >= p4["price"]
            rules.append(_rule("CHN-REAL-2_4-BREAK-TIME",result,_mctx_rule_evidence(ctx,
                wave5_duration_seconds=duration_w5,elapsed_from_wave5_termination_to_first_break_seconds=elapsed,
                break_within_wave5_time=timely,first_break=break_after.get("first_break"),
                break_status=break_after.get("status"),terminal_activity_break_during_wave5=terminal_during_w5,
                post_wave5_return_to_wave4_terminus=return_to_w4,
                source_interpretation="BREAK_AFTER_WAVE5_WITHIN_OR_EQUAL_TO_WAVE5_ELAPSED_TIME"),severity="HARD"))
        else:
            for rid in ("CHN-W5-STAY-ON-IMPULSE-SIDE-2_4","CHN-REAL-2_4-BREAK-TIME"):
                rules.append(_rule(rid,"UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_2_3_4_5_PIVOTS_REQUIRED"),severity="HARD"))

        # Extension morphology uses line slopes, path separation and touches.
        if ext in {"1ST","3RD","5TH","DOUBLE"}:
            if ext=="1ST":
                ln13=_mline(p1,p3) if p1 and p3 else None
                ln24=_mline(p2,p4) if p2 and p4 else None
                if authenticated and ln13 and ln24 and p4 and p5:
                    gap4=abs(_mline_value(ln13,p4["bar_index"])-_mline_value(ln24,p4["bar_index"]))
                    gap5=abs(_mline_value(ln13,p5["bar_index"])-_mline_value(ln24,p5["bar_index"]))
                    touches=_mline_events(ctx,ln13,p2,_mpath(ctx,p4,p5))
                    touch=any(x.get("range_breach") or x.get("touch_only") for x in touches.get("events",[]))
                    morph="PASS" if gap5<gap4 and not touch else "WARNING"
                    rules.append(_rule("CHN-EXT1-CONTRACTION",morph,_mctx_rule_evidence(ctx,
                        line_1_3_slope=ln13[0],line_2_4_slope=ln24[0],channel_gap_at_wave4=gap4,
                        channel_gap_at_wave5=gap5,wave5_touches_or_breaks_upper_1_3_line=touch,
                        wave2_vs_wave1=_mratio(_msegment_length(p1,p2),_msegment_length(p0,p1))),severity="SUPPORTING"))
                else:
                    rules.append(_rule("CHN-EXT1-CONTRACTION","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_1_2_3_4_5_CHANNEL_ANCHORS_REQUIRED"),severity="SUPPORTING"))
            elif ext=="3RD":
                ln02=_mline(p0,p2) if p0 and p2 else None
                ln13=_mline(p1,p3) if p1 and p3 else None
                if authenticated and ln02 and ln13:
                    slope_delta=abs(ln02[0]-ln13[0])
                    exact_parallel=_mexact_line_slopes_equal(p0,p2,p1,p3)
                    # The source says "parallel or near parallel" but supplies no
                    # near-parallel tolerance. Only exact parallelism is decidable.
                    result="PASS" if exact_parallel is True else "UNTESTABLE"
                    rules.append(_rule("CHN-EXT3-PARALLEL",result,_mctx_rule_evidence(ctx,
                        line_0_2_slope=ln02[0],line_1_3_slope=ln13[0],absolute_slope_difference=slope_delta,
                        exact_parallel=exact_parallel,near_parallel_threshold="NOT_SOURCE_DEFINED"),severity="SUPPORTING"))
                else:
                    rules.append(_rule("CHN-EXT3-PARALLEL","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_0_1_2_3_CHANNEL_ANCHORS_REQUIRED"),severity="SUPPORTING"))
            elif ext=="5TH":
                ln13=_mline(p1,p3) if p1 and p3 else None
                ln24=_mline(p2,p4) if p2 and p4 else None
                if authenticated and ln13 and ln24 and p3 and p5:
                    gap3=abs(_mline_value(ln13,p3["bar_index"])-_mline_value(ln24,p3["bar_index"]))
                    gap5=abs(_mline_value(ln13,p5["bar_index"])-_mline_value(ln24,p5["bar_index"]))
                    result="PASS" if gap5>gap3 else "WARNING"
                    w5_events=_mline_events(ctx,ln13,p2,_mpath(ctx,p4,p5))
                    rules.append(_rule("CHN-EXT5-MEGAPHONE",result,_mctx_rule_evidence(ctx,
                        line_1_3_slope=ln13[0],line_2_4_slope=ln24[0],channel_gap_at_wave3=gap3,
                        channel_gap_at_wave5=gap5,channel_gap_expanded=gap5>gap3,
                        wave5_path_against_1_3_boundary=w5_events.get("events",[])),severity="SUPPORTING"))
                else:
                    rules.append(_rule("CHN-EXT5-MEGAPHONE","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_1_2_3_4_CHANNEL_ANCHORS_REQUIRED"),severity="SUPPORTING"))
            elif ext=="DOUBLE":
                w1=_msegment_length(p0,p1); w3=_msegment_length(p2,p3); w5=_msegment_length(p4,p5)
                r31=_mratio(w3,w1); r53=_mratio(w5,w3)
                ln13=_mline(p1,p3) if p1 and p3 else None
                w5_events=_mline_events(ctx,ln13,p2,_mpath(ctx,p4,p5)) if authenticated and ln13 else {"status":"UNTESTABLE","events":[]}
                breaks=any(x.get("range_breach") for x in w5_events.get("events",[]))
                cmp31=_mcompare_segment_ratio(p2,p3,p0,p1,"1.618")
                cmp53=_mcompare_segment_ratio(p4,p5,p2,p3,"1.618")
                valid=cmp31 is not None and cmp53 is not None
                state="PASS" if valid and cmp31>0 and cmp53>0 and breaks else "FAIL" if valid and (cmp31<=0 or cmp53<=0) else "UNTESTABLE"
                rules.append(_rule("CHN-DOUBLE-EXTENSION",state,_mctx_rule_evidence(ctx,
                    wave3_vs_wave1=r31,wave5_vs_wave3=r53,strictly_greater_than_161_8_percent=(cmp31 is not None and cmp53 is not None and cmp31>0 and cmp53>0),
                    exact_threshold_comparisons={"wave3_vs_wave1":cmp31,"wave5_vs_wave3":cmp53},
                    wave5_breaks_1_3_line=breaks,wave5_line_events=w5_events.get("events",[])),severity="MAJOR"))

    if fam == "TRIANGLE":
        if all((pb,pc,pd,pe)):
            ln_bd=_mline(pb,pd)
            before=_mline_events(ctx,ln_bd,pc,_mpath(ctx,pd,pe)) if authenticated and ln_bd else {"status":"UNTESTABLE","events":[]}
            post_break=_mfirst_line_break(ctx,ln_bd,pc,pe["bar_index"]) if authenticated and ln_bd else {"status":"UNTESTABLE","first_break":None}
            state="PASS" if post_break.get("status")=="OBSERVED" else "PENDING" if post_break.get("status")=="NOT_OBSERVED" else "UNTESTABLE"
            rules.append(_rule("CHN-TRIANGLE-BD-BASELINE",state,_mctx_rule_evidence(ctx,
                b_d_line={"slope_per_bar":ln_bd[0],"intercept":ln_bd[1]} if ln_bd else None,
                alternative_opposing_lines={
                    "a_c":({"slope_per_bar":_mline(pa,pc)[0],"intercept":_mline(pa,pc)[1]} if _mline(pa,pc) else None),
                    "c_e":({"slope_per_bar":_mline(pc,pe)[0],"intercept":_mline(pc,pe)[1]} if _mline(pc,pe) else None),
                    "a_e":({"slope_per_bar":_mline(pa,pe)[0],"intercept":_mline(pa,pe)[1]} if _mline(pa,pe) else None)},
                triangle_c_relative_side=before.get("reference_side"),
                post_e_break_status=post_break.get("status"),first_post_e_break=post_break.get("first_break")),severity="HARD"))
            direction=1 if pc["price"]>pb["price"] else -1 if pc["price"]<pb["price"] else 0
            pcd=_mdecimal_price(pc); ped=_mdecimal_price(pe)
            exceeded=(ped>pcd) if direction>0 else (ped<pcd) if direction<0 else None
            if pcd is None or ped is None: exceeded=None
            limit_state="UNTESTABLE" if exceeded is None else "FAIL" if exceeded else "PASS"
            rules.append(_rule("CHN-WAVEB-FALSE-BREAK-C-LIMIT",limit_state,_mctx_rule_evidence(ctx,
                wave_c_endpoint_price=pc["price"],wave_e_endpoint_price=pe["price"],
                e_exceeds_c_endpoint=exceeded,direction_from_b_to_c=direction),severity="HARD"))
        else:
            rules.append(_rule("CHN-TRIANGLE-BD-BASELINE","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_B_C_D_E_PIVOTS_REQUIRED"),severity="HARD"))
            rules.append(_rule("CHN-WAVEB-FALSE-BREAK-C-LIMIT","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_C_E_ENDPOINTS_REQUIRED"),severity="HARD"))
        # False breaks of the larger 0-B line are actual OHLC events, not counts.
        if all((p0,pb,pc)):
            ln0b=_mline(p0,pb)
            c_events=_mline_events(ctx,ln0b,pa,_mpath(ctx,pb,pc)) if authenticated and ln0b else {"status":"UNTESTABLE","events":[],"false_breaks":[]}
            e_events=_mline_events(ctx,ln0b,pa,_mpath(ctx,pd,pe)) if authenticated and ln0b and pd and pe else {"status":"UNTESTABLE","events":[],"false_breaks":[]}
            false_breaks=list(c_events.get("false_breaks",[]))+list(e_events.get("false_breaks",[]))
            count=len(false_breaks)
            measured_both=c_events.get("status")=="MEASURED" and e_events.get("status")=="MEASURED"
            result="STRONG_SUPPORT" if count>=2 else "SUPPORT" if count==1 else "WARNING" if measured_both else "UNTESTABLE"
            rules.append(_rule("CHN-TRIANGULAR-FALSE-BREAKS",result,_mctx_rule_evidence(ctx,
                measured_false_break_count=count,false_break_events=false_breaks,
                c_wave_line_events=c_events.get("events",[]),e_wave_line_events=e_events.get("events",[]),
                false_break_depths=[x.get("breach_depth") for x in false_breaks],
                line_0_b_source_definition="PLOTTED_ACROSS_C_WAVE;E_WAVE_TEMPORARY_BREAKS_MEASURED_SEPARATELY"),severity="MAJOR"))
        else:
            rules.append(_rule("CHN-TRIANGULAR-FALSE-BREAKS","UNTESTABLE",_mctx_rule_evidence(ctx,
                reason="SEALED_0_A_B_C_PIVOTS_AND_C/E_OHLC_PATHS_REQUIRED"),severity="MAJOR"))

    elif fam == "ZIGZAG":
        if all((p0,pa,pb,pc)):
            ln0b=_mline(p0,pb)
            # Channel's opposing boundary is parallel to 0-B and passes through A.
            if ln0b:
                upper=_mparallel_line_through(pa,p0,pb)
                c_path=_mpath(ctx,pb,pc)
                events=_mline_events(ctx,upper,pb,c_path) if authenticated and upper else {"status":"UNTESTABLE","events":[]}
                touch=any(x.get("range_breach") or x.get("touch_only") for x in events.get("events",[]))
                zigzag_length_d=abs(_mdecimal_price(pc)-_mdecimal_price(p0)) if _mdecimal_price(pc) is not None and _mdecimal_price(p0) is not None else None
                retracement=None; retracement_cmp=None
                post=[b for b in (ctx.get("bars") or []) if authenticated and b["bar_index"]>pc["bar_index"]]
                if post and zigzag_length_d is not None and zigzag_length_d>0:
                    from decimal import Decimal
                    direction=1 if _mdecimal_price(pc)>_mdecimal_price(pb) else -1
                    adverse_values=[(_mdecimal_price(pc)-Decimal(str(b["low_decimal"]))) if direction>0 else
                                    (Decimal(str(b["high_decimal"]))-_mdecimal_price(pc)) for b in post]
                    adverse=max(adverse_values)
                    retracement=float(max(Decimal(0),adverse)/zigzag_length_d)
                    retracement_cmp=-1 if max(Decimal(0),adverse)<Decimal("0.618")*zigzag_length_d else 1 if max(Decimal(0),adverse)>Decimal("0.618")*zigzag_length_d else 0
                state="SUPPORT_COMPLEX" if touch and retracement_cmp is not None and retracement_cmp<0 else "PASS" if authenticated and events.get("status")=="MEASURED" and (not touch or retracement is not None) else "UNTESTABLE"
                rules.append(_rule("CHN-ZIGZAG-C-CHANNEL",state,_mctx_rule_evidence(ctx,
                    line_0_b={"slope_per_bar":ln0b[0],"intercept":ln0b[1]},
                    parallel_opposing_line={"slope_per_bar":upper[0],"intercept":upper[1]} if upper else None,
                    c_wave_path_bar_count=len(c_path),c_touches_opposing_channel=touch,
                    opposing_line_events=events.get("events",[]),opposing_line_event_status=events.get("status"),
                    opposing_line_exact_geometry=events.get("exact_line_geometry",False),
                    post_c_retracement_of_entire_zigzag=retracement,
                    post_c_retracement_vs_0_618_exact_comparison=retracement_cmp,
                    x_wave_support_if_retracement_below_61_8_percent=(retracement_cmp is not None and retracement_cmp<0)),severity="SUPPORTING"))
                false_events=_mline_events(ctx,ln0b,pa,c_path) if authenticated else {"status":"UNTESTABLE","false_breaks":[]}
                count=len(false_events.get("false_breaks",[]))
                result="STRONG_SUPPORT" if count>=2 else "SUPPORT" if count==1 else "WARNING" if false_events.get("status")=="MEASURED" else "UNTESTABLE"
                # The same source phenomenon is a supporting triangular-activity clue.
                rules.append(_rule("CHN-TRIANGULAR-FALSE-BREAKS",result,_mctx_rule_evidence(ctx,
                    measured_false_break_count=count,false_break_events=false_events.get("false_breaks",[]),
                    total_line_breach_events=false_events.get("events",[]),c_wave_vs_a=_mratio(_msegment_length(pb,pc),_msegment_length(p0,pa))),severity="MAJOR"))
            else:
                rules.append(_rule("CHN-ZIGZAG-C-CHANNEL","UNTESTABLE",_mctx_rule_evidence(ctx,reason="0_B_CHANNEL_LINE_NOT_GEOMETRICALLY_AVAILABLE"),severity="SUPPORTING"))
                rules.append(_rule("CHN-TRIANGULAR-FALSE-BREAKS","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_0_A_B_C_PIVOTS_REQUIRED"),severity="MAJOR"))
        else:
            rules.append(_rule("CHN-ZIGZAG-C-CHANNEL","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_0_A_B_C_PIVOTS_REQUIRED"),severity="SUPPORTING"))
            rules.append(_rule("CHN-TRIANGULAR-FALSE-BREAKS","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_0_A_B_C_PIVOTS_REQUIRED"),severity="MAJOR"))

    elif fam == "FLAT":
        if all((p0,pa,pb,pc)) and authenticated:
            a_path=_mpath(ctx,p0,pa,include_start=True)
            b_path=_mpath(ctx,pa,pb)
            c_path=_mpath(ctx,pb,pc)
            if a_path:
                upper=max(x["high"] for x in a_path)
                lower=min(x["low"] for x in a_path)
                b_outside=[x for x in b_path if x["high"]>upper or x["low"]<lower]
                c_outside=[x for x in c_path if x["high"]>upper or x["low"]<lower]
                # The two primary channel boundaries are horizontal through the
                # authenticated initial Wave-A endpoints; OHLC paths are tested
                # against those fixed price levels. The support/resistance line
                # is independently drawn start-A to end-B, parallel through end-A.
                p0d=_mdecimal_price(p0); pad=_mdecimal_price(pa)
                endpoint_upper=max(p0d,pad); endpoint_lower=min(p0d,pad)
                from decimal import Decimal
                def outside_flat_channel(bar):
                    return Decimal(str(bar["high_decimal"]))>endpoint_upper or Decimal(str(bar["low_decimal"]))<endpoint_lower
                b_outside=[x for x in b_path if outside_flat_channel(x)]
                c_outside=[x for x in c_path if outside_flat_channel(x)]
                parallel_horizontal=True
                support_line=_mline(p0,pb)
                parallel_line=(support_line[0],pa["price"]-support_line[0]*pa["bar_index"]) if support_line else None
                rules.append(_rule("CHN-FLAT-PARALLEL-HORIZONTAL","PASS" if not (b_outside or c_outside) else "WARNING",
                    _mctx_rule_evidence(ctx,channel_upper=float(endpoint_upper),channel_lower=float(endpoint_lower),
                        channel_upper_decimal=format(endpoint_upper,"f"),channel_lower_decimal=format(endpoint_lower,"f"),
                        channel_slope_upper=0.0,channel_slope_lower=0.0,
                        wave_a_observation_count=len(a_path),wave_b_observation_count=len(b_path),wave_c_observation_count=len(c_path),
                        wave_b_outside_channel_bars=[x["bar_index"] for x in b_outside],
                        wave_c_outside_channel_bars=[x["bar_index"] for x in c_outside],
                        parallel_horizontal=parallel_horizontal,
                        support_resistance_trendline={"slope_per_bar":support_line[0],"intercept":support_line[1]} if support_line else None,
                        parallel_support_resistance_line={"slope_per_bar":parallel_line[0],"intercept":parallel_line[1]} if parallel_line else None),severity="SUPPORTING"))
            else:
                rules.append(_rule("CHN-FLAT-PARALLEL-HORIZONTAL","UNTESTABLE",_mctx_rule_evidence(ctx,reason="WAVE_A_OHLC_RANGE_MISSING"),severity="SUPPORTING"))
        else:
            rules.append(_rule("CHN-FLAT-PARALLEL-HORIZONTAL","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_0_A_B_C_AND_OHLC_PATH_REQUIRED"),severity="SUPPORTING"))

    elif fam in {"DOUBLE_ZIGZAG","TRIPLE_ZIGZAG","DOUBLE_COMBINATION","TRIPLE_COMBINATION",
                 "DOUBLE_COMBINATION_ZIGZAG_START","TRIPLE_COMBINATION_ZIGZAG_START"}:
        # The parallel containment test requires a source-labeled X pivot.  We
        # do not substitute candidate booleans or fit a post-hoc best-fit channel.
        px=ep("x"); plast=ep("e") or ep("c") or ep("y")
        if all((p0,px,plast)) and authenticated:
            baseline=_mline(p0,px)
            upper=_mparallel_line_through(plast,p0,px) if baseline else None
            all_path=[b for b in (ctx.get("bars") or []) if p0["bar_index"]<b["bar_index"]<=plast["bar_index"]]
            band_results=[_mline_band_contains_bar(baseline,upper,b) for b in all_path] if baseline and upper else []
            contained=bool(band_results) and all(v is True for v in band_results)
            state="PASS" if contained else "WARNING" if all(v is not None for v in band_results) and band_results else "UNTESTABLE"
            rules.append(_rule("CHN-COMPLEX-CORRECTION-CONTAINMENT",state,_mctx_rule_evidence(ctx,
                baseline_0_x={"slope_per_bar":baseline[0],"intercept":baseline[1]} if baseline else None,
                parallel_boundary={"slope_per_bar":upper[0],"intercept":upper[1]} if upper else None,
                entire_correction_path_bar_count=len(all_path),entire_path_contained=contained,
                exact_band_containment=band_results,
                terminal_false_breaks="MEASURED_IN_CHANNEL_EVENTS_NOT_CALLER_COUNT"),severity="SUPPORTING"))
        else:
            rules.append(_rule("CHN-COMPLEX-CORRECTION-CONTAINMENT","UNTESTABLE",_mctx_rule_evidence(ctx,reason="SEALED_0_X_FINAL_PIVOTS_REQUIRED"),severity="SUPPORTING"))

    # Running Double Three is derived from the measured 0-2 path.  A caller's
    # `running_double_three` mapping can never trigger or satisfy this rule.
    if fam == "IMPULSE" and all((p0,p1,p2,p3)):
        ln02=_mline(p0,p2)
        pre_w3=_mpath(ctx,p2,p3)
        ratio31=_mratio(_msegment_length(p2,p3),_msegment_length(p0,p1))
        ev=_mline_events(ctx,ln02,p1,pre_w3) if authenticated and ln02 else {"status":"UNTESTABLE","events":[]}
        break_events=[x for x in ev.get("events",[]) if x.get("range_breach")]
        early=bool(break_events and ratio31 is not None and ratio31<.618)
        rules.append(_rule("CHN-RUNNING-DOUBLE-THREE","UNTESTABLE",
            _mctx_rule_evidence(ctx,corrective_phase_0_2_line_breaks=break_events,
                measured_wave3_vs_wave1=ratio31,early_break_before_61_8_percent=early,
                caller_trigger_fields_ignored=True,
                reason="AN_EARLY_0_2_LINE_BREAK_IS_ONLY_EVIDENCE_THAT_WAVE2_MAY_REMAIN_IN_PROGRESS; IT DOES_NOT_ESTABLISH_A_RUNNING_DOUBLE_THREE"),severity="MAJOR"))
    elif fam == "IMPULSE":
        rules.append(_rule("CHN-RUNNING-DOUBLE-THREE","UNTESTABLE",_mctx_rule_evidence(ctx,
            reason="SEALED_0_1_2_3_PIVOTS_REQUIRED; CALLER_TRIGGER_FIELDS_IGNORED"),severity="MAJOR"))

    if not rules:
        rules.append(_rule("CHN-TRIANGULAR-FALSE-BREAKS","UNTESTABLE",_mctx_rule_evidence(ctx,reason="NO_CLOSED_CHANNELING_PATTERN_BRANCH_AVAILABLE"),severity="SUPPORTING"))
    return {"engine":"CHN-3.0-MEASURED","status":"PASS" if rules and all(r["result"] in {"PASS","WARNING","SUPPORT","STRONG_SUPPORT"} for r in rules) else "INCOMPLETE",
            "pattern_family":fam,"extension":ext,"market_evidence_status":ctx.get("status","UNTESTABLE"),
            "market_evidence_sha256":ctx.get("evidence_sha256"),"rules":rules,
            "hard_failures":[r["rule_id"] for r in rules if r["severity"] in {"HARD","MAJOR"} and r["result"]=="FAIL"],
            "source":SOURCE_MAP["channeling"],"structural_mutation_allowed":False,"final_lock_permitted":False}


def channeling(candidate: Mapping[str, Any]) -> Dict[str, Any]:
    """Public compatibility API: unverified caller data can never supply market context."""
    return _channeling_measured(candidate, market_context=None)


# ---------------------------------------------------------------------------
# AFR-3.0: measured, pattern-specific internal and external Fibonacci evidence
# ---------------------------------------------------------------------------

def _fib_touch(ctx: Mapping[str, Any], start: Mapping[str, Any], end: Mapping[str, Any], level: float) -> Optional[Dict[str, Any]]:
    return _mfirst_touch_on_path(ctx,start,end,level)


def _advanced_fibonacci_measured(candidate: Mapping[str,Any], *, market_context: Optional[Mapping[str,Any]]=None) -> Dict[str,Any]:
    ctx=market_context if isinstance(market_context,Mapping) else {}
    authenticated=_mctx_complete(ctx)
    fam=str(ctx.get("pattern_family") if authenticated else _ch12_candidate_family(candidate))
    ext=str(ctx.get("extension") if authenticated else _ch12_candidate_extension(candidate))
    rules:List[Dict[str,Any]]=[]
    p0,p1,p2,p3,p4,p5=( _mctx_point(ctx,k) for k in ("0","1","2","3","4","5") )
    pa,pb,pc,pd,pe=( _mctx_point(ctx,k) for k in ("a","b","c","d","e") )
    bound=lambda **v:_mctx_rule_evidence(ctx,**v)

    if fam=="IMPULSE":
        ext_valid=ext in {"1ST","3RD","5TH","DOUBLE"}
        rules.append(_rule("AFR-I-EXTENSION-CLASSIFICATION","PASS" if authenticated and ext_valid else "UNTESTABLE",
            bound(sealed_extension=ext or None,allowed_extensions=["1ST","3RD","5TH","DOUBLE"],
                  extension_origin="SEALED_CH4_IDENTITY" if authenticated else "NOT_AUTHENTICATED"),severity="MAJOR",source_key="advanced_fibonacci"))
        if all((p0,p1,p2,p3,p4,p5)):
            w1,w2,w3,w4,w5=(_msegment_length(p0,p1),_msegment_length(p1,p2),_msegment_length(p2,p3),
                             _msegment_length(p3,p4),_msegment_length(p4,p5))
            ratio24=_mratio(w4,w2) if w2>=w4 else _mratio(w2,w4)
            # The source calls .618 the normal and .382 the less-likely W2/W4 relation.
            rel=(_mexact_segment_ratio(p1,p2,p3,p4,("0.618","0.382")) if w2<=w4
                 else _mexact_segment_ratio(p3,p4,p1,p2,("0.618","0.382")))
            rules.append(_rule("AFR-I-W2-W4","PASS" if rel else "WARNING",bound(
                wave2_length=w2,wave4_length=w4,larger_correction="W2" if w2>=w4 else "W4",
                smaller_over_larger=ratio24,exact_source_relationship=rel,
                source_expectations=[.618,.382],relationship_tolerance="NONE_SOURCE_DOES_NOT_SPECIFY_A_NUMERIC_NEARNESS_BAND"),
                severity="SUPPORTING",source_key="advanced_fibonacci"))

            if ext=="1ST":
                r31=_mratio(w3,w1); r53=_mratio(w5,w3)
                cmp31=_mcompare_segment_ratio(p2,p3,p0,p1,"0.618")
                r1="UNTESTABLE" if cmp31 is None else "PASS" if cmp31<=0 else "FAIL"
                rules.append(_rule("AFR-I-EXT1-W3",r1,bound(wave3_vs_wave1=r31,maximum_permitted=.618,
                    exact_decimal_threshold_comparison=cmp31,strictly_measured=True),severity="MAJOR",source_key="advanced_fibonacci"))
                w3_is_618 = _mexact_segment_ratio(p2,p3,p0,p1,("0.618",)) is not None
                w3_is_382 = _mexact_segment_ratio(p2,p3,p0,p1,("0.382",)) is not None
                expected="0.382" if w3_is_618 else "0.618" if w3_is_382 else None
                w5_exact = _mexact_segment_ratio(p4,p5,p2,p3,(expected,)) if expected else None
                res="PASS" if expected is not None and w5_exact else "UNTESTABLE" if expected is None or r53 is None else "WARNING"
                rules.append(_rule("AFR-I-EXT1-W5",res,bound(wave3_vs_wave1=r31,wave5_vs_wave3=r53,
                    expected_exact_ratio=expected,measured_exact_wave5_vs_wave3=w5_exact,
                    relationship_tolerance="NONE_SOURCE_DOES_NOT_SPECIFY_A_NUMERIC_NEARNESS_BAND"),severity="SUPPORTING",source_key="advanced_fibonacci"))
                if all((p0,p1,p2,p3)):
                    direction=1 if p1["price"]>p0["price"] else -1
                    projection=_mprojected_price_level(p1,p0,p1,"0.618",direction)
                    level=projection["value_decimal"] if projection else None
                    touch=_fib_touch(ctx,p2,p3,level) if level is not None else None
                    reach=_mfirst_level_reach(ctx,p2,p3,level,direction) if level is not None else None
                    p1d=_mdecimal_price(p1); p2d=_mdecimal_price(p2)
                    w2_retraced= (p2d<p1d if direction>0 else p2d>p1d) if p1d is not None and p2d is not None else None
                    ext1_path=_mpath(ctx,p2,p3,include_start=True)
                    ext1_expected_count=(p3["bar_index"]-p2["bar_index"]+1) if p2["bar_index"]<=p3["bar_index"] else -1
                    ext1_path_complete=bool(ext1_path) and len(ext1_path)==ext1_expected_count
                    result="FAIL" if reach and w2_retraced is True else "PASS" if authenticated and w2_retraced is not None and level is not None and ext1_path_complete else "UNTESTABLE"
                    rules.append(_rule("AFR-E-EXT1-LEVELS",result,bound(wave1_external_61_8_level=level,
                        exact_decimal_projection=projection,measured_wave3_path_bar_count=len(ext1_path),
                        expected_wave3_path_bar_count=ext1_expected_count,complete_wave3_path_coverage=ext1_path_complete,
                        wave3_touched_external_61_8=touch,wave3_reached_or_exceeded_external_61_8=reach,
                        wave2_retraced_any_wave1=w2_retraced,external_level_touch=touch,
                        interpretation="WAVE3_REACHING_OR_EXCEEDING_61_8_PERCENT_EXTERNAL_WAVE1_LEVEL_AFTER_WAVE2_RETRACEMENT_IS_TOO_LONG"),
                        severity="MAJOR",source_key="advanced_fibonacci"))
            elif ext=="3RD":
                r13=_mratio(w1,w3); r51=_mratio(w5,w1)
                r="FAIL" if _mexact_segment_ratio(p0,p1,p2,p3,("0.618",)) else "PASS" if r13 is not None else "UNTESTABLE"
                rules.append(_rule("AFR-I-EXT3-W1-NOT-618-W3",r,bound(wave1_vs_wave3=r13,forbidden_exact_relationship=.618,
                    tolerance="NONE_SOURCE_SPECIFIES_NOT_A_61_8_PERCENT_RELATION"),severity="MAJOR",source_key="advanced_fibonacci"))
                exact=_mexact_segment_ratio(p4,p5,p0,p1,("1.0","0.618","0.382"))
                cmp_w3_w1=_mcompare_segment_ratio(p2,p3,p0,p1,"1.0")
                cmp_w3_w5=_mcompare_segment_ratio(p2,p3,p4,p5,"1.0")
                wave3_longest = cmp_w3_w1 is not None and cmp_w3_w5 is not None and cmp_w3_w1>0 and cmp_w3_w5>0
                wave4_complexity = str(ctx.get("wave4_complexity") or "UNSPECIFIED").upper() if authenticated else "UNSPECIFIED"
                if wave4_complexity == "COMPLEX":
                    cmp_w5_w1=_mcompare_segment_ratio(p4,p5,p0,p1,"1.0")
                    state = "PASS" if cmp_w5_w1 is not None and cmp_w5_w1 <= 0 else "FAIL" if cmp_w5_w1 is not None else "UNTESTABLE"
                    branch = "COMPLEX_W4_W5_EQUAL_OR_SHORTER_THAN_W1"
                elif wave3_longest:
                    state = "PASS" if exact else "WARNING"
                    branch = "W3_LONGEST_COMPARE_W5_TO_W1"
                else:
                    state = "UNTESTABLE"
                    branch = "W3_NOT_PROVEN_LONGEST_OR_W4_COMPLEXITY_UNCLASSIFIED"
                rules.append(_rule("AFR-I-EXT3-W5-W1",state,bound(wave5_vs_wave1=r51,exact_source_relationship=exact,
                    wave5_vs_wave1_vs_1_0_comparison=locals().get("cmp_w5_w1") if ext=="3RD" else None,
                    wave3_is_strictly_longest=wave3_longest,
                    exact_longest_comparisons={"w3_vs_w1":cmp_w3_w1,"w3_vs_w5":cmp_w3_w5},
                    wave4_complexity_from_sealed_ch4=wave4_complexity,
                    source_branch=branch,near_equal_threshold="NOT_SOURCE_DEFINED",
                    wave5_vs_618_percent_wave3=_mratio(w5,.618*w3) if w3 else None,
                    conditional_small_wave1_case="UNTESTABLE_WITHOUT_SOURCE_DEFINED_EXTREMELY_SMALL_THRESHOLD"),severity="SUPPORTING",source_key="advanced_fibonacci"))
                # Existing external-3 rule row is intentionally N/A below; internal
                # Wave-5 cap is included in the W5/W1 evidence above and the new
                # mandatory extension-classification row.
            elif ext=="5TH":
                r31=_mratio(w3,w1)
                relationship=_mexact_segment_ratio(p2,p3,p0,p1,("1.618",))
                w1d=_msegment_length_decimal(p0,p1); w3d=_msegment_length_decimal(p2,p3); w5d=_msegment_length_decimal(p4,p5)
                w13_sum=w1+w3
                if w1d is None or w3d is None or w5d is None:
                    minimum_d=maximum_d=None; within_min=within_max=None
                else:
                    from decimal import Decimal
                    minimum_d=min(w1d+w3d,Decimal("1.618")*w3d)
                    maximum_d=Decimal("2.618")*(w1d+w3d)
                    within_min=w5d>=minimum_d; within_max=w5d<=maximum_d
                minimum=float(minimum_d) if minimum_d is not None else None
                maximum=float(maximum_d) if maximum_d is not None else None
                cmp31_100=_mcompare_segment_ratio(p2,p3,p0,p1,"1.0")
                cmp31_2618=_mcompare_segment_ratio(p2,p3,p0,p1,"2.618")
                alternative_interval=(cmp31_100 is not None and cmp31_2618 is not None and cmp31_100>0 and cmp31_2618<0)
                relation_state="PASS" if relationship or alternative_interval else "FAIL" if r31 is not None else "UNTESTABLE"
                rules.append(_rule("AFR-I-EXT5-W3-W1",relation_state,bound(
                    wave3_vs_wave1=r31,exact_161_8_relationship=(relationship is not None),
                    source_alternative_interval=alternative_interval,source_interval=(1.0,2.618),
                    exact_interval_comparisons={"against_1_0":cmp31_100,"against_2_618":cmp31_2618},
                    interval_boundaries="STRICT_SOURCE_WORDING_W3_GREATER_THAN_100_PERCENT_AND_LESS_THAN_261_8_PERCENT"),severity="SUPPORTING",source_key="advanced_fibonacci"))
                rules.append(_rule("AFR-I-EXT5-NET-0_3","PASS" if within_min and within_max else "FAIL",bound(
                    wave1_length=w1,wave3_length=w3,wave5_length=w5,one_plus_three_length=w13_sum,
                    minimum_required=minimum,maximum_allowed=maximum,
                    exact_minimum_decimal=format(minimum_d,"f") if minimum_d is not None else None,
                    exact_maximum_decimal=format(maximum_d,"f") if maximum_d is not None else None,
                    minimum_condition=within_min,maximum_condition=within_max,
                    operand_policy="W1_PLUS_W3_PRICE_LENGTHS;NOT_0_TO_3_NET_ENDPOINT_DISTANCE"),severity="MAJOR",source_key="advanced_fibonacci"))
                direction=1 if p1["price"]>p0["price"] else -1
                w3_proj={r:_mprojected_price_level(p1,p0,p1,r,direction) for r in ("1.0","1.618")}
                w5_proj={r:_mprojected_price_level(p3,p0,p1,r,direction) for r in ("1.0","1.618","2.618")}
                w3_levels={r:(x["value_decimal"] if x else None) for r,x in w3_proj.items()}
                w3_touches={k:(_fib_touch(ctx,p2,p3,v) if v is not None else None) for k,v in w3_levels.items()}
                w3_reaches={k:(_mfirst_level_reach(ctx,p2,p3,v,direction) if v is not None else None) for k,v in w3_levels.items()}
                w5_levels={r:(x["value_decimal"] if x else None) for r,x in w5_proj.items()}
                w5_touches={k:(_fib_touch(ctx,p4,p5,v) if v is not None else None) for k,v in w5_levels.items()}
                w5_reaches={k:(_mfirst_level_reach(ctx,p4,p5,v,direction) if v is not None else None) for k,v in w5_levels.items()}
                rules.append(_rule("AFR-E-EXT5-LEVELS","PASS",bound(wave3_external_levels=w3_levels,
                    wave3_external_projection_details=w3_proj,wave5_external_projection_details=w5_proj,
                    wave3_level_touches=w3_touches,wave3_level_reaches=w3_reaches,
                    wave5_external_levels=w5_levels,wave5_level_touches=w5_touches,wave5_level_reaches=w5_reaches,
                    wave3_exceeded_161_8=bool(w3_touches.get("1618")),wave5_shorter_than_wave3=(w5<w3),
                    note="EXTERNAL_LEVELS_ARE_PRICE_PROJECTIONS_AND_OHLC_RANGE_TOUCHES_NOT_CERTAIN_TERMINATION_TARGETS"),
                    severity="SUPPORTING",source_key="advanced_fibonacci"))
            elif ext=="DOUBLE":
                r31=_mratio(w3,w1); r53=_mratio(w5,w3)
                result="PASS" if r31 is not None and r53 is not None and r31>1.618 and r53>1.618 else "FAIL"
                rules.append(_rule("AFR-I-EXT3-W1-NOT-618-W3","UNTESTABLE",bound(reason="DOUBLE_EXTENSION_HAS_SEPARATE_SOURCE_PREDICATE"),severity="MAJOR",source_key="advanced_fibonacci"))
        else:
            rules.append(_rule("AFR-I-W2-W4","UNTESTABLE",bound(reason="SEALED_0_TO_5_PIVOTS_REQUIRED"),severity="SUPPORTING",source_key="advanced_fibonacci"))
            if ext=="1ST":
                for rid in ("AFR-I-EXT1-W3","AFR-I-EXT1-W5","AFR-E-EXT1-LEVELS"):
                    rules.append(_rule(rid,"UNTESTABLE",bound(reason="SEALED_0_TO_5_PIVOTS_REQUIRED"),severity="MAJOR" if rid!="AFR-I-EXT1-W5" else "SUPPORTING",source_key="advanced_fibonacci"))
            elif ext=="3RD":
                for rid in ("AFR-I-EXT3-W1-NOT-618-W3","AFR-I-EXT3-W5-W1"):
                    rules.append(_rule(rid,"UNTESTABLE",bound(reason="SEALED_0_TO_5_PIVOTS_REQUIRED"),severity="MAJOR" if rid.endswith("W3") else "SUPPORTING",source_key="advanced_fibonacci"))
            elif ext=="5TH":
                for rid in ("AFR-I-EXT5-W3-W1","AFR-I-EXT5-NET-0_3","AFR-E-EXT5-LEVELS"):
                    rules.append(_rule(rid,"UNTESTABLE",bound(reason="SEALED_0_TO_5_PIVOTS_REQUIRED"),severity="MAJOR" if rid.endswith("0_3") else "SUPPORTING",source_key="advanced_fibonacci"))

        if ext=="3RD":
            rules.append(_rule("AFR-E-EXT3-NO-RELIABLE-RELATION","NOT_APPLICABLE" if authenticated else "UNTESTABLE",bound(
                external_target_generation_permitted=False,
                reason="MASTER_BIBLE_CH12_DOES_NOT_DEFINE_A_RELIABLE_EXTERNAL_RELATION_FOR_THIRD_WAVE_EXTENSION"),
                severity="HARD",source_key="advanced_fibonacci"))
    elif fam in {"ZIGZAG","FLAT"}:
        if all((p0,pa,pb,pc)):
            a=_msegment_length(p0,pa); b=_msegment_length(pa,pb); c=_msegment_length(pb,pc)
            rc=_mratio(c,a); rb=_mratio(b,a)
            if fam=="ZIGZAG":
                cmp_c_618=_mcompare_segment_ratio(pb,pc,p0,pa,"0.618")
                cmp_c_1618=_mcompare_segment_ratio(pb,pc,p0,pa,"1.618")
                # Source maximum is 161.8%; below 61.8% indicates likely complex/triangle.
                state="UNTESTABLE" if cmp_c_618 is None or cmp_c_1618 is None else "FAIL" if cmp_c_1618>0 else "WARNING" if cmp_c_618<0 else "PASS"
                rules.append(_rule("AFR-I-ZIGZAG-C-A",state,bound(wave_a_length=a,wave_b_length=b,wave_c_length=c,
                    wave_c_vs_a=rc,minimum_expected=.618,maximum_permitted=1.618,
                    exact_boundary_comparisons={"against_0_618":cmp_c_618,"against_1_618":cmp_c_1618},exact_equal=_mexact_segment_ratio(pb,pc,p0,pa,("1.0",)) is not None),severity="MAJOR",source_key="advanced_fibonacci"))
                direction=1 if pc["price"]>pb["price"] else -1
                projections={r:_mprojected_price_level(pa,p0,pa,r,direction) for r in ("0.618","1.0","1.618")}
                levels={k:(v["value_decimal"] if v else None) for k,v in projections.items()}
                touches={k:(_fib_touch(ctx,pb,pc,v) if v is not None else None) for k,v in levels.items()}
                reaches={k:(_mfirst_level_reach(ctx,pb,pc,v,direction) if v is not None else None) for k,v in levels.items()}
                rules.append(_rule("AFR-E-CORRECTION-LEVELS","PASS",bound(wave_a_external_levels_from_a_end=levels,
                    exact_decimal_projection_details=projections,
                    wave_c_ohlc_touches=touches,wave_c_level_reaches=reaches,wave_c_exceeded_161_8=bool(touches.get("1.618")),
                    interpretation="ALL_PROJECTIONS_SUBTRACTED_OR_ADDED_FROM_END_OF_WAVE_A;LEVEL_TOUCH_IS_NOT_A_REVERSAL_ASSERTION"),severity="SUPPORTING",source_key="advanced_fibonacci"))
            else:
                cmp_c_382=_mcompare_segment_ratio(pb,pc,p0,pa,"0.382")
                cmp_c_618=_mcompare_segment_ratio(pb,pc,p0,pa,"0.618")
                cmp_c_1382=_mcompare_segment_ratio(pb,pc,p0,pa,"1.382")
                cmp_b_618=_mcompare_segment_ratio(pa,pb,p0,pa,"0.618")
                cmp_b_100=_mcompare_segment_ratio(pa,pb,p0,pa,"1.0")
                comparisons=(cmp_c_382,cmp_c_618,cmp_c_1382,cmp_b_618,cmp_b_100)
                state="UNTESTABLE" if any(x is None for x in comparisons) else "FAIL" if cmp_c_382<0 or cmp_b_618<0 or cmp_b_100>0 else "ELONGATED_FLAT" if cmp_c_1382>0 else "WARNING" if cmp_c_618<0 else "PASS"
                rules.append(_rule("AFR-I-FLAT-C-A",state,bound(wave_a_length=a,wave_b_length=b,wave_c_length=c,
                    wave_c_vs_a=rc,wave_b_vs_a=rb,c_minimum=.382,c_maximum=1.382,b_minimum=.618,b_maximum=1.0,
                    severe_c_failure=(cmp_c_382 is not None and cmp_c_382<0),
                    exact_boundary_comparisons={"c_vs_a_0_382":cmp_c_382,"c_vs_a_0_618":cmp_c_618,"c_vs_a_1_382":cmp_c_1382,"b_vs_a_0_618":cmp_b_618,"b_vs_a_1_0":cmp_b_100}),severity="MAJOR",source_key="advanced_fibonacci"))
                direction=1 if pc["price"]>pb["price"] else -1
                projections={r:_mprojected_price_level(pa,p0,pa,r,direction) for r in ("0.618","1.0","1.382")}
                levels={k:(v["value_decimal"] if v else None) for k,v in projections.items()}
                touches={k:(_fib_touch(ctx,pb,pc,v) if v is not None else None) for k,v in levels.items()}
                reaches={k:(_mfirst_level_reach(ctx,pb,pc,v,direction) if v is not None else None) for k,v in levels.items()}
                rules.append(_rule("AFR-E-CORRECTION-LEVELS","PASS",bound(wave_a_external_levels_from_a_end=levels,
                    exact_decimal_projection_details=projections,
                    wave_c_ohlc_touches=touches,wave_c_level_reaches=reaches,measurement_type="NON_OVERLAPPING_EXTERNAL_PRICE_PROJECTIONS"),severity="SUPPORTING",source_key="advanced_fibonacci"))
        else:
            rid="AFR-I-ZIGZAG-C-A" if fam=="ZIGZAG" else "AFR-I-FLAT-C-A"
            rules.append(_rule(rid,"UNTESTABLE",bound(reason="SEALED_0_A_B_C_PIVOTS_REQUIRED"),severity="MAJOR",source_key="advanced_fibonacci"))
            rules.append(_rule("AFR-E-CORRECTION-LEVELS","UNTESTABLE",bound(reason="SEALED_A_B_C_PIVOTS_REQUIRED"),severity="SUPPORTING",source_key="advanced_fibonacci"))
    elif fam=="TRIANGLE":
        if all((pa,pb,pc,pd,pe)):
            pts=[p0,pa,pb,pc,pd,pe]
            names=["0A","AB","BC","CD","DE"]
            legs={name:_msegment_length(pts[i],pts[i+1]) for i,name in enumerate(names)}
            comparisons=[]
            for i in range(len(names)):
                for j in range(i+1,len(names)):
                    a,b=names[i],names[j]; r=_mratio(legs[a],legs[b])
                    if r is None: continue
                    reverse=_mratio(legs[b],legs[a])
                    relation=_mexact_segment_ratio(pts[names.index(a)],pts[names.index(a)+1],
                        pts[names.index(b)],pts[names.index(b)+1],("0.618","0.382")) or _mexact_segment_ratio(
                        pts[names.index(b)],pts[names.index(b)+1],pts[names.index(a)],pts[names.index(a)+1],("0.618","0.382"))
                    comparisons.append({"numerator":a,"denominator":b,"ratio":r,"reverse_ratio":reverse,"exact_fibonacci_relation":relation})
            count=sum(1 for x in comparisons if x["exact_fibonacci_relation"] is not None)
            rules.append(_rule("AFR-I-TRI-MIN-RELATIONSHIPS","PASS" if count>=2 else "WARNING",bound(
                leg_lengths=legs,pairwise_relationships=comparisons,exact_relationship_count=count,
                minimum_expected_relationships=2,relationship_tolerance="NONE_SOURCE DOES NOT SPECIFY_NEARNESS"),severity="SUPPORTING",source_key="advanced_fibonacci"))
            # Retain traditional preferred comparisons; absence is supporting only.
            cb=_mratio(legs["BC"],legs["AB"]); db=_mratio(legs["CD"],legs["AB"]); ed=_mratio(legs["DE"],legs["CD"])
            for rid,val,targets,num,den in (("AFR-I-TRI-C-B",cb,("0.618",),"BC","AB"),("AFR-I-TRI-D-B",db,("0.618","0.382"),"CD","AB"),("AFR-I-TRI-E-D",ed,("0.618","0.382"),"DE","CD")):
                exact=_mexact_segment_ratio(pts[names.index(num)],pts[names.index(num)+1],
                    pts[names.index(den)],pts[names.index(den)+1],targets)
                rules.append(_rule(rid,"PASS" if exact else "WARNING" if val is not None else "UNTESTABLE",bound(measured_ratio=val,exact_source_relationship=exact,expected_ratios=list(targets),tolerance="NONE"),severity="SUPPORTING",source_key="advanced_fibonacci"))
        else:
            for rid in ("AFR-I-TRI-C-B","AFR-I-TRI-D-B","AFR-I-TRI-E-D","AFR-I-TRI-MIN-RELATIONSHIPS"):
                rules.append(_rule(rid,"UNTESTABLE",bound(reason="SEALED_A_THROUGH_E_TRIANGLE_PIVOTS_REQUIRED"),severity="SUPPORTING",source_key="advanced_fibonacci"))

    return {"engine":"AFR-3.0-MEASURED","status":"PASS" if rules and all(x["result"] in {"PASS","WARNING","NOT_APPLICABLE"} for x in rules) else "INCOMPLETE",
            "market_evidence_status":ctx.get("status","UNTESTABLE"),"market_evidence_sha256":ctx.get("evidence_sha256"),
            "rules":rules,"source":SOURCE_MAP["advanced_fibonacci"],"structural_mutation_allowed":False,"final_lock_permitted":False}


def advanced_fibonacci(candidate: Mapping[str, Any]) -> Dict[str, Any]:
    """Public compatibility API; only evaluate() has the authenticated measured context."""
    return _advanced_fibonacci_measured(candidate, market_context=None)


# ---------------------------------------------------------------------------
# CCF-3.0: measured external-Fibonacci Waterfall Effect
# ---------------------------------------------------------------------------

def _complex_correction_measured(candidate: Mapping[str,Any], *, market_context: Optional[Mapping[str,Any]]=None) -> Dict[str,Any]:
    ctx=market_context if isinstance(market_context,Mapping) else {}
    authenticated=_mctx_complete(ctx)
    fam=str(ctx.get("pattern_family") if authenticated else _ch12_candidate_family(candidate))
    raw_family=str(ctx.get("raw_pattern_family") if authenticated else candidate.get("pattern_family",candidate.get("family",""))).upper()
    rules=[]
    eligible={"DOUBLE_ZIGZAG","TRIPLE_ZIGZAG","DOUBLE_COMBINATION_ZIGZAG_START","TRIPLE_COMBINATION_ZIGZAG_START"}
    double_flat={"DOUBLE_FLAT","TRIPLE_FLAT","DOUBLE_COMBINATION_FLAT_START","TRIPLE_COMBINATION_FLAT_START","DOUBLE_COMBINATION"}
    e=ctx.get("endpoints") if authenticated and isinstance(ctx.get("endpoints"),Mapping) else {}
    ep=lambda k:e.get(k) if isinstance(e.get(k),Mapping) else None
    if fam in eligible:
        component=ctx.get("first_zigzag_component") if isinstance(ctx.get("first_zigzag_component"),Mapping) else {}
        p0,pa,pb,pc=(component.get(k) for k in ("0","a","b","c"))
        if authenticated and all((p0,pa,pb,pc)):
            a_len=_msegment_length(p0,pa); full_first_correction=_msegment_length(p0,pc)
            full_first_correction_decimal=_msegment_length_decimal(p0,pc)
            direction=1 if pc["price"]>pb["price"] else -1 if pc["price"]<pb["price"] else 0
            if a_len is None or full_first_correction is None or full_first_correction_decimal is None or direction==0:
                state="UNTESTABLE"; evidence={"reason":"FIRST_CORRECTION_PRICE_DIRECTION_OR_LENGTH_INVALID"}
            else:
                external_ratios=("0.618","1.0","1.618")
                initial_projection={r:_mprojected_price_level(pa,p0,pa,r,direction) for r in external_ratios}
                initial_levels={r:(x["value_decimal"] if x else None) for r,x in initial_projection.items()}
                touches=[]
                for r in external_ratios:
                    level=initial_levels[r]
                    touch=_mfirst_level_reach(ctx,pb,pc,level,direction) if level is not None else None
                    if touch:
                        touches.append((touch["bar_index"],r,touch))
                first_ratio=float(touches[0][1]) if touches else None
                first_touch=touches[0][2] if touches else None
                ambiguous_initial_level_order=False
                if touches:
                    first_bar_index=min(x[0] for x in touches)
                    same_bar=[x for x in touches if x[0]==first_bar_index]
                    if len(same_bar)>1:
                        ambiguous_initial_level_order=True
                        first_ratio=None; first_touch=None
                    else:
                        _,first_ratio_text,first_touch=same_bar[0]
                        first_ratio=float(first_ratio_text)
                if ambiguous_initial_level_order:
                    state="UNTESTABLE"
                    evidence={"reason":"MULTIPLE_EXTERNAL_LEVELS_REACHED_IN_ONE_OHLC_BAR; INTRABAR_ORDER_UNAVAILABLE",
                              "initial_external_levels":initial_levels,"initial_external_projection_details":initial_projection,
                              "same_bar_level_candidates":[{"ratio":r,"touch":t} for _,r,t in touches if _==first_bar_index],
                              "first_correction_price_length":full_first_correction,
                              "pairwise_grouping_status":"UNTESTABLE" if "COMBINATION" in raw_family else "NOT_REQUIRED"}
                elif first_touch is None:
                    state="UNTESTABLE"
                    evidence={"reason":"NO_INITIAL_EXTERNAL_WAVE_A_DERIVED_SUPPORT_OR_RESISTANCE_TOUCH_OBSERVED",
                              "initial_external_levels":initial_levels,"initial_external_projection_details":initial_projection,
                              "first_correction_price_length":full_first_correction}
                else:
                    reversal=_mobserved_reversal_after_level(ctx,first_touch,direction)
                    if reversal is None:
                        state="UNTESTABLE"
                        evidence={"reason":"INITIAL_EXTERNAL_LEVEL_TOUCHED_BUT_SUBSEQUENT_REVERSAL_NOT_OBSERVED",
                                  "initial_external_levels":initial_levels,"initial_external_projection_details":initial_projection,
                                  "initial_level_ratio":first_ratio,
                                  "initial_level_touch":first_touch}
                    else:
                        # First push through support/resistance is followed by the
                        # source's .618 of the first correction length, then .382.
                        first_break=None
                        touch_index=first_touch["bar_index"]; reversal_index=reversal["bar_index"]
                        for bar in ctx.get("bars",[]):
                            if bar["bar_index"]<=reversal_index: continue
                            from decimal import Decimal
                            level_d=Decimal(str(first_touch.get("level_decimal",first_touch["level"])))
                            low_d=Decimal(str(bar.get("low_decimal",bar["low"])))
                            high_d=Decimal(str(bar.get("high_decimal",bar["high"])))
                            if (direction<0 and low_d<level_d) or (direction>0 and high_d>level_d):
                                first_break=bar; break
                        if first_break is None:
                            state="UNTESTABLE"
                            evidence={"reason":"INITIAL_EXTERNAL_LEVEL_REVERSED_BUT_NOT_LATER_BROKEN",
                                      "initial_external_levels":initial_levels,"initial_external_projection_details":initial_projection,
                                  "initial_level_ratio":first_ratio,
                                      "initial_level_touch":first_touch,"reversal":reversal}
                        else:
                            breakout_extreme=first_break["low_decimal"] if direction<0 else first_break["high_decimal"]
                            level2_projection=_mprojected_price_from_length(breakout_extreme,full_first_correction_decimal,"0.618",direction)
                            level2=level2_projection["value_decimal"] if level2_projection else None
                            touch2=_mscan_level(ctx,level2,first_break["bar_index"],direction) if level2 is not None else None
                            level3=None; level3_projection=None; touch3=None
                            if touch2:
                                second_leg=[b for b in ctx.get("bars",[]) if first_break["bar_index"]<=b["bar_index"]<=touch2["bar_index"]]
                                extreme2=(min((b["low_decimal"] for b in second_leg), key=lambda x:Decimal(str(x))) if direction<0
                                          else max((b["high_decimal"] for b in second_leg), key=lambda x:Decimal(str(x))))
                                level3_projection=_mprojected_price_from_length(extreme2,full_first_correction_decimal,"0.382",direction)
                                level3=level3_projection["value_decimal"] if level3_projection else None
                                # A third break requires a later market observation
                                # through the .382 projection, not merely a caller step.
                                touch3=_mscan_level(ctx,level3,touch2["bar_index"],direction) if level3 is not None else None
                            triple="TRIPLE" in raw_family
                            sequence_complete=bool(touch2 and (touch3 if triple else True))
                            combination_unresolved = "COMBINATION" in raw_family
                            state="UNTESTABLE" if combination_unresolved else "PASS" if sequence_complete else "UNTESTABLE"
                            from decimal import Decimal
                            reversal_close=Decimal(str(reversal.get("close_decimal",reversal.get("close",breakout_extreme))))
                            second_push_decimal=abs(Decimal(str(breakout_extreme))-reversal_close)
                            second_push_length=float(second_push_decimal)
                            second_ratio=_mratio(second_push_length,full_first_correction)
                            second_push_exact_ratio=_mexact_decimal_ratio_match(second_push_decimal,full_first_correction_decimal,("0.618",))
                            evidence={"initial_external_levels_from_wave_a_end":initial_levels,
                                "initial_level_ratio_reached":first_ratio,"initial_level_touch":first_touch,
                                "initial_external_projection_details":initial_projection,
                                "reversal_after_initial_support_or_resistance":reversal,
                                "first_later_break":{ "bar_index":first_break["bar_index"],"timestamp_utc":first_break["timestamp_utc"],
                                    "low":first_break["low"],"high":first_break["high"]},
                                "first_zigzag_full_price_length_yardstick":full_first_correction,
                                "first_zigzag_full_price_length_decimal":format(full_first_correction_decimal,"f"),
                                "second_step_projection_ratio":0.618,"second_step_projected_level":level2,
                                "second_step_projection_details":level2_projection,"second_step_touch":touch2,
                                "third_step_projection_ratio":0.382 if touch2 else None,
                                "third_step_projected_level":level3,"third_step_projection_details":level3_projection,
                                "third_step_touch":touch3,
                                "measured_second_push_vs_first_zigzag":second_ratio,
                                "second_push_exact_61_8_percent":second_push_exact_ratio is not None,
                                "second_push_exact_decimal_ratio":second_push_exact_ratio,
                                "requires_third_step_for_triple_pattern":triple,
                                "first_zigzag_component_sha256":ctx.get("first_zigzag_component_sha256"),
                                "first_zigzag_component_pivot_ids":[p0["pivot_id"],pa["pivot_id"],pb["pivot_id"],pc["pivot_id"]],
                                "sequence_complete":sequence_complete,
                                "combination_window":"UNTESTABLE_UNTIL_AUTHENTICATED_PAIRWISE_GROUP_LINEAGE_EXISTS" if combination_unresolved else "NOT_APPLICABLE",
                                "pairwise_grouping_status":"UNTESTABLE" if combination_unresolved else "NOT_REQUIRED_FOR_DOUBLE_OR_TRIPLE_ZIGZAG",
                                "reason":"MEASURED_FIRST_ZIGZAG_WATERFALL_ONLY; COMBINATION_PAIRWISE_GROUPING_NOT_YET_AUTHENTICATED" if combination_unresolved else None}
            rules.append(_rule("CCF-WATERFALL-FAMILY",state,_mctx_rule_evidence(ctx,
                family=fam,waterfall_allowed=True,**evidence),severity="MAJOR",source_key="advanced_fibonacci"))
        else:
            rules.append(_rule("CCF-WATERFALL-FAMILY","UNTESTABLE",_mctx_rule_evidence(ctx,
                family=fam,waterfall_allowed=True,reason="AUTHENTICATED_FIRST_CORRECTION_0_A_B_C_PIVOTS_AND_POST_C_OHLC_REQUIRED"),severity="MAJOR",source_key="advanced_fibonacci"))
    elif fam in double_flat:
        rules.append(_rule("CCF-WATERFALL-FAMILY","UNTESTABLE",_mctx_rule_evidence(ctx,
            family=fam,waterfall_allowed=False,reason="SOURCE_SAYS_DOUBLE_FLAT_OR_COMBINATION_USUALLY_STOPS_AT_ONE_EXTERNAL_LEVEL;THIS_IS_PROBABILISTIC_NOT_A_DETERMINISTIC_NA"),severity="MAJOR",source_key="advanced_fibonacci"))
    else:
        outside = authenticated and fam not in eligible and fam not in double_flat
        rules.append(_rule("CCF-WATERFALL-FAMILY","NOT_APPLICABLE" if outside else "UNTESTABLE",_mctx_rule_evidence(ctx,
            family=fam,waterfall_allowed=False,reason="PATTERN_FAMILY_OUTSIDE_CH12_WATERFALL_FAMILY_SET" if outside else "AUTHENTICATED_PATTERN_CLASSIFICATION_REQUIRED"),severity="SUPPORTING",source_key="advanced_fibonacci"))
    return {"engine":"CCF-3.0-MEASURED","status":"PASS" if rules and rules[0]["result"] in {"PASS","NOT_APPLICABLE"} else "INCOMPLETE",
            "market_evidence_status":ctx.get("status","UNTESTABLE"),"market_evidence_sha256":ctx.get("evidence_sha256"),
            "rules":rules,"source":SOURCE_MAP["complex_correction"],"structural_mutation_allowed":False,"final_lock_permitted":False}


def complex_correction(candidate: Mapping[str, Any]) -> Dict[str, Any]:
    """Public compatibility API; caller-supplied contexts are not accepted."""
    return _complex_correction_measured(candidate, market_context=None)


# ---------------------------------------------------------------------------
# MW-3.0: source-backed Missing Waves policy shared with L17
# ---------------------------------------------------------------------------

def missing_waves(candidate: Mapping[str,Any], *, evidence_input: Any = None,
                  trust_roots: Any = None) -> Dict[str,Any]:
    """Evaluate Missing Waves only from an authenticated, recomputable input.

    Candidate ``data_points``, ``scale``, ``standard_correction`` and
    ``extension`` values are deliberately ignored. The exact CH9 source contract
    must be revalidated against the pinned CH6/MDA roots before any policy value
    is read. A local digest without signature verification is not authentication.
    """
    fam = str(candidate.get("pattern_family", candidate.get("family", ""))).strip().upper()
    candidate_id = candidate.get("candidate_id")
    identity_sha = candidate.get("ch3_ch4_ch5_candidate_identity_sha256")
    auth = validate_missing_wave_evidence_input(
        evidence_input, trust_roots=trust_roots,
        expected_candidate_id=candidate_id,
        expected_identity_sha256=identity_sha,
        expected_pattern=fam if fam else None,
    )
    rules: list[dict[str, Any]] = []
    auth_status = str(auth.get("status") or "UNTESTABLE").upper()
    auth_result = "PASS" if auth_status == "EVIDENCE_VERIFIED" else (
        "FAIL" if auth_status == "FAILED_VALIDATION" else "UNTESTABLE")
    auth_evidence = {
        "schema": "CH12_MISSING_WAVE_EVIDENCE_INPUT_1_1",
        "status": auth_status,
        "contract_sha256": auth.get("contract_sha256"),
        "errors": list(auth.get("errors") or []),
        "missing": list(auth.get("missing") or []),
        "authority": auth.get("authority"),
        "final_lock_permitted": False,
        "certification_authority": "NONE",
    }
    rules.append(_rule("MW-EVIDENCE-CONTRACT", auth_result, auth_evidence,
                       severity="HARD", source_key="missing_waves"))

    if auth_status != "EVIDENCE_VERIFIED":
        measured = None
        decision = evaluate_missing_wave_count(fam, None)
        rules.append(_rule("MW-MINIMUM-POINTS", "UNTESTABLE", {
            "policy_version": decision.policy_version,
            "pattern_key": _normalize_mw_pattern_key(fam),
            "data_points": None,
            "minimum_points": decision.minimum_data_points,
            "state": "UNTESTABLE",
            "possibility_open": None,
            "reason": "AUTHENTICATED_MEASURED_EVIDENCE_REQUIRED; CALLER_ASSERTIONS_IGNORED",
        }, severity="MAJOR", source_key="missing_waves"))
        for rule_id, reason in (
            ("MW-SCALE", "AUTHENTICATED_CH7_COMPLEXITY_DERIVATION_REQUIRED"),
            ("MW-STANDARD-CORRECTION", "AUTHENTICATED_PATTERN_CLASSIFICATION_REQUIRED"),
            ("MW-SUSCEPTIBILITY", "AUTHENTICATED_PATTERN_IDENTITY_REQUIRED"),
        ):
            rules.append(_rule(rule_id, "UNTESTABLE", {
                "reason": reason, "evidence_contract_status": auth_status,
            }, severity="HARD" if rule_id != "MW-SUSCEPTIBILITY" else "SUPPORTING",
               source_key="missing_waves"))
        return {
            "engine": "MW-4.0-AUTHENTICATED", "policy_version": decision.policy_version,
            "status": "UNTESTABLE", "possibility_open": None,
            "minimum_data_points": decision.minimum_data_points,
            "observed_data_points": None, "strength": "UNKNOWN", "rules": rules,
            "evidence_contract_status": auth_status,
            "evidence_contract_sha256": auth.get("contract_sha256"),
            "measured_pattern_key": None,
            "measured_extension": None,
            "measured_scale": None,
            "measured_standard_correction": None,
            "source": SOURCE_MAP["missing_waves"],
            "structural_mutation_allowed": False, "invent_hidden_endpoint_allowed": False,
            "missing_wave_hypothesis_eliminated": False,
            "final_lock_permitted_by_this_section": False,
        }

    measured = auth.get("measured_evidence") or {}
    raw_key = measured.get("pattern_key")
    points = measured.get("observed_data_points")
    decision = evaluate_missing_wave_count(raw_key, points)
    if decision.state == "UNTESTABLE":
        minimum_result = "UNTESTABLE"
    elif decision.state == "MISSING_WAVE_STRONGLY_INDICATED_IF_LABELS_VALID":
        minimum_result = "FAIL"
    elif decision.state == "MISSING_WAVE_POSSIBLE_DECREASING_WITH_ADDITIONAL_POINTS":
        minimum_result = "WARNING"
    else:
        minimum_result = "REJECT"

    rules.append(_rule("MW-MINIMUM-POINTS", minimum_result, {
        "policy_version": decision.policy_version, "pattern_key": raw_key,
        "raw_pattern_key": measured.get("pattern_family_source"),
        "data_points": points, "minimum_points": decision.minimum_data_points,
        "half_minimum": decision.half_minimum, "twice_minimum": decision.twice_minimum,
        "state": decision.state, "possibility_open": decision.possibility_open,
        "strength": decision.strength, "reason": decision.reason,
        "point_count_basis": measured.get("point_count_basis"),
        "point_ledger_sha256": measured.get("point_ledger_sha256"),
        "source_span": measured.get("source_span"),
        "pivot_ledger_sha256": measured.get("pivot_ledger_sha256"),
        "normalized_bars_sha256": measured.get("normalized_bars_sha256"),
    }, severity="MAJOR", source_key="missing_waves"))

    scale_assessment = measured.get("scale_assessment") if isinstance(measured.get("scale_assessment"), Mapping) else {}
    scale = measured.get("scale")
    if scale_assessment.get("status") == "FAIL":
        rules.append(_rule("MW-SCALE", "FAIL", {
            "scale": scale, "assessment": dict(scale_assessment), "missing_waves_allowed": False,
        }, severity="HARD", source_key="missing_waves"))
    elif scale_assessment.get("status") != "PASS" or scale not in {"POLYWAVE", "POLYWAVE_OR_LOWER"}:
        rules.append(_rule("MW-SCALE", "UNTESTABLE", {
            "scale": scale, "assessment": dict(scale_assessment),
            "reason": "SEALED_CH7_SCALE_DERIVATION_NOT_AVAILABLE_OR_NOT_RECOGNIZED",
        }, severity="HARD", source_key="missing_waves"))
    else:
        rules.append(_rule("MW-SCALE", "PASS", {
            "scale": scale, "assessment": dict(scale_assessment),
        }, severity="HARD", source_key="missing_waves"))

    standard_assessment = measured.get("standard_correction_assessment") if isinstance(measured.get("standard_correction_assessment"), Mapping) else {}
    standard_raw = measured.get("standard_correction")
    if standard_assessment.get("status") == "NOT_APPLICABLE":
        rules.append(_rule("MW-STANDARD-CORRECTION", "NOT_APPLICABLE", {
            "standard_correction": standard_raw, "assessment": dict(standard_assessment),
            "reason": str(standard_assessment.get("reason") or "SOURCE_FAMILY_NOT_A_STANDARD_CORRECTION"),
        }, severity="HARD", source_key="missing_waves"))
    elif standard_assessment.get("status") == "PASS" and standard_raw is False:
        rules.append(_rule("MW-STANDARD-CORRECTION", "PASS", {
            "family": raw_key, "standard_correction": False,
            "assessment": dict(standard_assessment),
        }, severity="HARD", source_key="missing_waves"))
    elif standard_assessment.get("status") == "FAIL" or standard_raw is True:
        rules.append(_rule("MW-STANDARD-CORRECTION", "FAIL", {
            "family": raw_key, "standard_correction": standard_raw,
            "assessment": dict(standard_assessment), "missing_waves_allowed": False,
        }, severity="HARD", source_key="missing_waves"))
    else:
        rules.append(_rule("MW-STANDARD-CORRECTION", "UNTESTABLE", {
            "standard_correction": standard_raw, "assessment": dict(standard_assessment),
            "reason": "NO_AUTHENTICATED_STANDARD_CORRECTION_CLASSIFICATION",
        }, severity="HARD", source_key="missing_waves"))

    rules.append(_rule("MW-SUSCEPTIBILITY", "PASS", {
        "family": raw_key, "susceptible": True,
        "derived_from": "AUTHENTICATED_CH4_PATTERN_IDENTITY",
    }, severity="SUPPORTING", source_key="missing_waves"))

    ext = measured.get("extension")
    likely_hidden = likely_hidden_correction(raw_key, ext)
    if likely_hidden:
        rules.append(_rule("MW-IMPULSE-EXTENSION-LOCATION", "SUPPORT", {
            "extension": ext, "most_susceptible_hidden_correction": likely_hidden,
            "extension_source": measured.get("extension_source"),
            "location_is_source_conditioned": True,
        }, severity="SUPPORTING", source_key="missing_waves"))

    return {
        "engine": "MW-4.0-AUTHENTICATED", "policy_version": decision.policy_version,
        "status": decision.state, "possibility_open": decision.possibility_open,
        "minimum_data_points": decision.minimum_data_points,
        "observed_data_points": decision.observed_data_points,
        "strength": decision.strength, "rules": rules,
        "evidence_contract_status": auth_status,
        "evidence_contract_sha256": auth.get("contract_sha256"),
        "measured_pattern_key": raw_key,
        "measured_extension": ext,
        "measured_scale": scale,
        "measured_standard_correction": standard_raw,
        "measured_evidence_sha256": _hash(measured),
        "source": SOURCE_MAP["missing_waves"],
        "structural_mutation_allowed": False, "invent_hidden_endpoint_allowed": False,
        "missing_wave_hypothesis_eliminated": decision.possibility_open is False,
        "final_lock_permitted_by_this_section": (
            decision.possibility_open is False
            and all(row.get("result") in {"PASS", "REJECT", "SUPPORT", "STRONG_SUPPORT", "NOT_APPLICABLE"}
                    for row in rules)
        ),
    }


# ---------------------------------------------------------------------------
# EMU-3.0: six source-defined cases, measured only from authenticated CH9/CH6.
# RLOG-3.0 is completed over the preserved, exact same-series candidate pool.
# ---------------------------------------------------------------------------

def _emulation_rule_rows(market_context: Mapping[str, Any], mw_result: Mapping[str, Any],
                         *, peer_contexts: Sequence[Mapping[str, Any]] = (),
                         channeling_by_candidate: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    measured = _evaluate_measured_emulation(market_context, missing_waves=mw_result,
        peer_contexts=peer_contexts, channeling_by_candidate=channeling_by_candidate)
    rows = []
    for raw in measured.get("rules", []):
        if not isinstance(raw, Mapping):
            continue
        rid = str(raw.get("rule_id", ""))
        rows.append(_rule(rid, str(raw.get("result", "UNTESTABLE")),
                          dict(raw.get("evidence") or {}), severity=str(raw.get("severity", "MAJOR")),
                          source_key="emulation"))
    measured["rules"] = rows
    measured["source"] = SOURCE_MAP["emulation"]
    measured["structural_mutation_allowed"] = False
    measured["final_lock_permitted"] = False
    return measured


def emulation(candidate: Mapping[str, Any], *, market_context: Mapping[str, Any] | None = None,
              missing_waves_result: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Per-candidate EMU evaluation; paired-pattern cases await batch grouping."""
    return _emulation_rule_rows(market_context or {}, missing_waves_result or {})


def reverse_logic(candidate: Mapping[str, Any], *, market_context: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Standalone reverse-logic result is UNTESTABLE until same-series pool exists."""
    ctx = market_context if isinstance(market_context, Mapping) else {}
    measured = _evaluate_reverse_logic_batch([{"candidate_id": candidate.get("candidate_id"),
        "market_context": ctx, "result": {}}])
    value = measured.get(str(candidate.get("candidate_id")), {})
    rows = []
    for raw in value.get("rules", []):
        if isinstance(raw, Mapping):
            rows.append(_rule(str(raw.get("rule_id")), str(raw.get("result", "UNTESTABLE")),
                              dict(raw.get("evidence") or {}), severity="MAJOR", source_key="reverse_logic"))
    value["rules"] = rows
    value["engine"] = "RLOG-3.0-EVIDENCE-POOL"
    value["source"] = SOURCE_MAP["reverse_logic"]
    value["final_lock_permitted"] = False
    value["structural_mutation_allowed"] = False
    return value


def localized_progress_labels(candidate: Mapping[str,Any]) -> Dict[str,Any]:
    old=candidate.get("prior_labels") or []
    new=candidate.get("new_evidence") or {}
    candidate_ref = str(candidate.get("candidate_source_reference", "")).strip()
    labels_evidence = candidate.get("prior_labels_evidence")
    labels_ref = str(labels_evidence.get("source_reference", "")).strip() if isinstance(labels_evidence, Mapping) else ""
    labels_valid = isinstance(old, list) and bool(old) and all(isinstance(x, str) and x.strip() for x in old)
    if not labels_valid or not candidate_ref or labels_ref != candidate_ref:
        return {"engine":"LPLC-2.0","status":"UNTESTABLE",
                "source":SOURCE_MAP["localized_progress_labels"],
                "structural_mutation_allowed":False}
    action="PRESERVE_EXISTING_LABELS"
    if new.get("larger_pattern_expansion") is True:
        action="LOCAL_DEGREE_DEMOTION_AND_WRAP_IN_LARGER_PATTERN"
    return {"engine":"LPLC-2.0","status":"PASS","action":action,"prior_labels":old,"silent_global_recount_allowed":False,
            "source":SOURCE_MAP["localized_progress_labels"],
            "structural_mutation_allowed":False}


CH12_RULE_RESULTS = {
    "PASS", "FAIL", "UNTESTABLE", "PENDING", "NOT_OBSERVED", "WARNING",
    "SUPPORT_COMPLEX", "SUPPORT", "STRONG_SUPPORT", "NOT_APPLICABLE",
    "ELONGATED_FLAT", "REJECT", "DOUBLE_FAILURE_SUPPORTED", "UNRESOLVED",
    "CORRECTIVE_EMULATION_SUPPORTED", "POSSIBLE", "WEAK", "SUPPORTED",
    "OBSERVED_MULTIPLE", "OBSERVED_SINGLE", "CENTER_POSITION_SUPPORTED",
    "CENTER_POSITION_NOT_OBSERVED", "ALTERNATES_ELIMINATED", "NO_ALTERNATE_ELIMINATION",
}
CH12_BRANCH_RESULTS = {
    "DOUBLE_FAILURE_SUPPORTED", "UNRESOLVED", "CORRECTIVE_EMULATION_SUPPORTED",
    "POSSIBLE", "WEAK", "SUPPORTED", "UNTESTABLE",
}
CH12_SECTIONS = (
    "channeling", "completion", "advanced_fibonacci", "complex_correction", "missing_waves",
    "emulation", "reverse_logic", "localized_progress_labels",
)


def _declared_not_applicable(candidate: Mapping[str, Any], section: str) -> tuple[bool, Optional[str]]:
    """Caller-supplied section-level N/A declarations have no authority."""
    return False, None


def _validate_rule_row(row: Any, expected_section: Optional[str] = None,
                       candidate: Optional[Mapping[str, Any]] = None,
                       missing_waves_result: Any = None) -> tuple[bool, str]:
    section = expected_section or (row.get("section") if isinstance(row, Mapping) else None)
    if not isinstance(section, str):
        return False, "RULE_SECTION_MISSING"
    result = str(row.get("result", "")).strip().upper()
    ok, error, entry = _validate_registry_rule_row(
        row, section, candidate=candidate, missing_waves_result=missing_waves_result
    )
    if not ok:
        return False, error
    rid = str(row["rule_id"])
    ev = row["evidence"]
    mw = missing_waves_result if isinstance(missing_waves_result, Mapping) else {}
    if rid == "MW-EVIDENCE-CONTRACT":
        status = str(mw.get("evidence_contract_status", "UNTESTABLE")).upper()
        expected_result = "PASS" if status == "EVIDENCE_VERIFIED" else "FAIL" if status == "FAILED_VALIDATION" else "UNTESTABLE"
        if ev.get("status") != status or result != expected_result or ev.get("contract_sha256") != mw.get("evidence_contract_sha256"):
            return False, "MISSING_WAVES_CONTRACT_ROW_NOT_BOUND_TO_VALIDATED_INPUT"
    elif rid == "MW-MINIMUM-POINTS":
        if ev.get("data_points") != mw.get("observed_data_points") or ev.get("minimum_points") != mw.get("minimum_data_points"):
            return False, "MISSING_WAVES_POINT_COUNT_ROW_NOT_BOUND_TO_POLICY_RESULT"
        if result == "REJECT" and (mw.get("possibility_open") is not False or ev.get("state") != mw.get("status")):
            return False, "MISSING_WAVES_REJECT_STATE_NOT_BOUND_TO_POLICY_RESULT"
    elif rid == "MW-SCALE" and mw.get("evidence_contract_status") == "EVIDENCE_VERIFIED":
        if ev.get("scale") != mw.get("measured_scale"):
            return False, "MISSING_WAVES_SCALE_NOT_BOUND_TO_SEALED_CH7_EVIDENCE"
    elif rid == "MW-STANDARD-CORRECTION" and mw.get("evidence_contract_status") == "EVIDENCE_VERIFIED":
        if ev.get("standard_correction") != mw.get("measured_standard_correction"):
            return False, "MISSING_WAVES_STANDARD_CLASS_NOT_BOUND_TO_SEALED_CH4_EVIDENCE"
    elif rid == "MW-SUSCEPTIBILITY" and mw.get("evidence_contract_status") == "EVIDENCE_VERIFIED":
        if ev.get("family") != mw.get("measured_pattern_key"):
            return False, "MISSING_WAVES_PATTERN_IDENTITY_NOT_BOUND_TO_SEALED_CH4_EVIDENCE"
    if result == "NOT_APPLICABLE":
        if not str(row["evidence"].get("reason", "")).strip():
            return False, "NOT_APPLICABLE_REASON_MISSING"
        if not isinstance(candidate, Mapping) or not _ch12_na_predicate_valid(
            str(row["rule_id"]), candidate, row["evidence"], missing_waves_result
        ):
            return False, f"NOT_APPLICABLE_PREDICATE_NOT_DERIVED:{row['rule_id']}"
    if result == "REJECT":
        if row.get("rule_id") != "MW-MINIMUM-POINTS" or not str(row["evidence"].get("state", "")).startswith("REJECTED_"):
            return False, "REJECT_RESULT_SCOPE_INVALID"
    return True, ""


def _completion_of_waves(candidate: Mapping[str, Any]) -> Dict[str, Any]:
    """Expose the mandatory source section as UNTESTABLE until its evaluator exists."""
    row = _rule("CH12-WAVE-COMPLETION-IDENTIFICATION", "UNTESTABLE", {
        "reason": "SOURCE_SECTION_PRESENT_BUT_DEDICATED_COMPLETION_EVALUATOR_NOT_IMPLEMENTED",
        "required_source_section": "IDENTIFYING_COMPLETION_OF_WAVES",
        "printed_page": "12-40",
        "final_lock_permitted": False,
    }, severity="MAJOR", source_key="completion")
    return {
        "engine": "CH12-COMPLETION-IDENTIFICATION-0.0-UNIMPLEMENTED",
        "status": "UNTESTABLE",
        "rules": [row],
        "source": SOURCE_MAP["completion"],
        "structural_mutation_allowed": False,
        "final_lock_permitted": False,
    }


def _registry_candidate_for_measured_rules(candidate: Mapping[str, Any], result: Mapping[str, Any]) -> Mapping[str, Any]:
    """Build the applicability view from sealed CH4 pivots, never public candidate geometry."""
    market = result.get("market_path_evidence") if isinstance(result.get("market_path_evidence"), Mapping) else {}
    if market.get("status") != "EVIDENCE_VERIFIED":
        return candidate
    derived = dict(candidate)
    derived["pattern_family"] = market.get("pattern_family")
    derived["extension"] = market.get("extension")
    endpoints = market.get("endpoints")
    if isinstance(endpoints, Mapping):
        derived["endpoints"] = endpoints
    private_context = candidate.get("__ch12_market_context")
    if not isinstance(private_context, Mapping):
        # The public result projection is a read-only, digest-bound subset of
        # the private context. It is sufficient to recompute family/extension
        # applicability; it is never used to measure OHLC or prove a rule.
        private_context = market
    if isinstance(private_context, Mapping):
        derived["__ch12_market_context"] = private_context
        derived["__ch12_market_evidence_sha256"] = private_context.get("evidence_sha256")
    reverse = result.get("reverse_logic")
    if isinstance(reverse, Mapping):
        derived["__ch12_reverse_logic"] = reverse
    return derived


def _evaluate_ch12_completeness(result: Dict[str, Any], candidate: Mapping[str, Any]) -> Dict[str, Any]:
    """Classify CH12 evidence without allowing sub-engine PASS strings to bypass gaps."""
    blockers: list[str] = []
    incomplete: list[str] = []
    underdetermined: list[str] = []
    advisory: list[str] = []
    rejected_hypotheses: list[str] = []
    supporting: list[str] = []
    section_coverage: dict[str, dict[str, Any]] = {}
    malformed: list[str] = []
    global_seen_rule_ids: set[str] = set()

    for section in CH12_SECTIONS:
        engine_result = result.get(section)
        if section == "completion":
            rules = engine_result.get("rules") if isinstance(engine_result, Mapping) else None
            if not isinstance(rules, list) or len(rules) != 1:
                blockers.append("COMPLETION_RULE_LEDGER_MISSING_OR_INVALID")
                section_coverage[section] = {"status": "BLOCKED_INVALID_RULE_SCHEMA", "rule_count": 0}
            else:
                ok, error = _validate_rule_row(rules[0], section, candidate, result.get("missing_waves"))
                if not ok:
                    blockers.append(f"COMPLETION_{error}")
                    section_coverage[section] = {"status": "BLOCKED_INVALID_RULE_SCHEMA", "rule_count": 1}
                else:
                    incomplete.append("CH12_COMPLETION_EVALUATOR_NOT_IMPLEMENTED")
                    section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 1,
                                                 "implementation_status": "NOT_IMPLEMENTED"}
            continue
        if section == "localized_progress_labels":
            if not isinstance(engine_result, Mapping):
                incomplete.append("LOCALIZED_PROGRESS_LABELS_RESULT_MISSING")
                section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 0}
            elif not _validate_registry_section_source(engine_result.get("source"), section):
                blockers.append("LOCALIZED_PROGRESS_LABELS_SOURCE_LOCATOR_NOT_AUTHENTICATED")
                section_coverage[section] = {"status": "BLOCKED_INVALID_SOURCE_LOCATOR", "rule_count": 0}
            elif engine_result.get("status") == "PASS" and isinstance(engine_result.get("prior_labels"), list) and engine_result.get("prior_labels"):
                incomplete.append("LOCALIZED_PROGRESS_LABELS_TRIGGER_AND_ESSENTIAL_RULE_REEVALUATION_PARTIAL")
                section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 0,
                                             "implementation_status": "PARTIAL_TRIGGER_REEVALUATION"}
            else:
                incomplete.append("LOCALIZED_PROGRESS_LABELS_NOT_EVALUATED_WITH_PRIOR_LABELS")
                section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 0}
            continue
        if not isinstance(engine_result, Mapping):
            incomplete.append(f"{section.upper()}_RESULT_MISSING")
            section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 0}
            continue
        rules = engine_result.get("rules")
        if not isinstance(rules, list):
            incomplete.append(f"{section.upper()}_RULE_LEDGER_MISSING")
            section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 0}
            continue
        if not rules:
            # Applicability is an engine/registry decision, never a candidate-supplied declaration.
            incomplete.append(f"{section.upper()}_NO_RULES_OR_ENGINE_DERIVED_NOT_APPLICABLE_RESULT")
            section_coverage[section] = {"status": "INCOMPLETE", "rule_count": 0}
            continue

        section_invalid: list[str] = []
        section_incomplete: list[str] = []
        section_blocked: list[str] = []
        section_open: list[str] = []
        seen_rule_ids: set[str] = set()
        for row in rules:
            rid_pre = str(row.get("rule_id", "")) if isinstance(row, Mapping) else ""
            if rid_pre and (rid_pre in seen_rule_ids or rid_pre in global_seen_rule_ids):
                error = f"DUPLICATE_RULE_ID:{rid_pre}"
                malformed.append(f"{section}:{error}")
                section_invalid.append(error)
                continue
            if rid_pre:
                seen_rule_ids.add(rid_pre)
                global_seen_rule_ids.add(rid_pre)
            measured_rids = rid_pre.startswith(("CHN-", "AFR-", "EMU-", "RLOG-")) or rid_pre == "CCF-WATERFALL-FAMILY"
            applicability_candidate = (_registry_candidate_for_measured_rules(candidate, result)
                                       if measured_rids else candidate)
            ok, error = _validate_rule_row(row, section, applicability_candidate, result.get("missing_waves"))
            if not ok:
                malformed.append(f"{section}:{error}")
                section_invalid.append(error)
                continue
            rid = str(row["rule_id"])
            state = str(row["result"]).strip().upper()
            severity = str(row["severity"]).strip().upper()
            entry = _ch12_rule_entry(rid)
            if entry and entry.get("implementation_status") not in {
                "IMPLEMENTED_DIAGNOSTIC", "IMPLEMENTED_NON_APPLICABLE_SOURCE_RESTRICTION",
                "IMPLEMENTED_MEASURED_DIAGNOSTIC", "IMPLEMENTED_EVIDENCE_GATED_DIAGNOSTIC"
            }:
                section_incomplete.append(f"{rid}:IMPLEMENTATION_STATUS:{entry.get('implementation_status')}")
            if entry and CH12_RULE_REGISTRY["source_locators"][entry["source_locator_id"]].get("status") != "VERIFIED_SECTION_SPAN":
                section_incomplete.append(f"{rid}:SOURCE_LOCATOR_UNRESOLVED")
            if state == "UNTESTABLE" or state == "PENDING" or state == "NOT_OBSERVED":
                section_incomplete.append(rid)
                continue
            if state == "FAIL":
                if severity in {"HARD", "MAJOR"}:
                    section_blocked.append(rid)
                else:
                    section_open.append(rid)
                continue
            if state == "WARNING":
                if severity in {"HARD", "MAJOR"}:
                    section_open.append(rid)
                else:
                    advisory.append(rid)
                continue
            if state in {"SUPPORT_COMPLEX", "ELONGATED_FLAT"}:
                section_open.append(rid)
                continue
            if state == "REJECT":
                rejected_hypotheses.append(rid)
                continue
            if state in {"SUPPORT", "STRONG_SUPPORT"}:
                supporting.append(rid)

        if section_invalid:
            blockers.extend(f"{section.upper()}_{x}" for x in section_invalid)
            coverage_state = "BLOCKED_INVALID_RULE_SCHEMA"
        elif section_blocked:
            blockers.extend(f"{section.upper()}_RULE_FAIL:{x}" for x in section_blocked)
            coverage_state = "BLOCKED_RULE_FAILURE"
        elif section_incomplete:
            incomplete.extend(f"{section.upper()}_RULE_INCOMPLETE:{x}" for x in section_incomplete)
            coverage_state = "INCOMPLETE"
        elif section_open:
            underdetermined.extend(f"{section.upper()}_RULE_UNRESOLVED:{x}" for x in section_open)
            coverage_state = "UNDERDETERMINED"
        else:
            coverage_state = "COMPLETE"
        section_coverage[section] = {
            "status": coverage_state, "rule_count": len(rules),
            "pass_count": sum(1 for r in rules if isinstance(r, Mapping) and r.get("result") == "PASS"),
            "not_applicable_count": sum(1 for r in rules if isinstance(r, Mapping) and r.get("result") == "NOT_APPLICABLE"),
            "negative_hypothesis_count": sum(1 for r in rules if isinstance(r, Mapping) and r.get("result") == "REJECT"),
        }

    # The registry, not the evaluator's current output, determines the complete
    # set of rule rows required for this candidate. Missing applicable rows are a
    # schema failure: they cannot disappear and leave an apparently clean section.
    try:
        expected_by_section = _expected_ch12_applicable_rules(candidate, result.get("missing_waves"))
        measured_candidate = _registry_candidate_for_measured_rules(candidate, result)
        expected_measured_by_section = _expected_ch12_applicable_rules(measured_candidate, result.get("missing_waves"))
    except Exception as exc:
        expected_by_section = {}
        expected_measured_by_section = {}
        blockers.append(f"CH12_REGISTRY_APPLICABILITY_COMPUTATION_FAILED:{type(exc).__name__}:{exc}")
    for expected_section, original_expected_ids in expected_by_section.items():
        expected_ids = (expected_measured_by_section.get(expected_section, original_expected_ids)
                        if expected_section in {"channeling", "advanced_fibonacci", "complex_correction", "emulation", "reverse_logic"}
                        else original_expected_ids)
        actual = set()
        section_result = result.get(expected_section)
        section_rules = section_result.get("rules") if isinstance(section_result, Mapping) else None
        if isinstance(section_rules, list):
            actual = {str(row.get("rule_id")) for row in section_rules if isinstance(row, Mapping) and row.get("rule_id")}
        for expected_id in expected_ids:
            if expected_id not in actual:
                blockers.append(f"{expected_section.upper()}_MANDATORY_APPLICABLE_RULE_ROW_MISSING:{expected_id}")

    # A registered rule must belong to exactly one engine section. This catches
    # cross-section substitution as well as omission from a supposedly empty list.
    registry_sections_by_rule = {rid: entry.get("section") for rid, entry in CH12_CLOSED_RULES.items()}
    for emitted_id in global_seen_rule_ids:
        expected_section = registry_sections_by_rule.get(emitted_id)
        if expected_section is None:
            blockers.append(f"CH12_EMITTED_UNKNOWN_RULE_ID:{emitted_id}")

    # Branch outcomes are a separate source-defined interpretation plane. A branch
    # that supports an alternative or remains possible prevents CH12 from claiming
    # an unambiguous PASS, but the branch and its evidence are preserved unchanged.
    emu = result.get("emulation") if isinstance(result.get("emulation"), Mapping) else {}
    branches = emu.get("branches")
    if not isinstance(branches, list):
        incomplete.append("EMULATION_BRANCH_LEDGER_MISSING")
    else:
        for branch in branches:
            if not isinstance(branch, Mapping):
                blockers.append("EMULATION_BRANCH_ROW_NOT_OBJECT")
                continue
            bid = str(branch.get("branch", "")).strip() or "UNNAMED_BRANCH"
            state = str(branch.get("result", "")).strip().upper()
            if state not in CH12_BRANCH_RESULTS:
                blockers.append(f"EMULATION_UNKNOWN_BRANCH_RESULT:{bid}:{state or 'MISSING'}")
            elif state in CH12_BRANCH_RESULTS:
                underdetermined.append(f"EMULATION_BRANCH_REMAINS:{bid}:{state}")

    # Reverse Logic is evaluated from the preserved same-series candidate pool.
    # A single submitted candidate cannot prove the absence of alternatives or a turn.
    reverse = result.get("reverse_logic") if isinstance(result.get("reverse_logic"), Mapping) else {}
    if not _validate_registry_section_source(reverse.get("source"), "reverse_logic"):
        blockers.append("REVERSE_LOGIC_SOURCE_LOCATOR_NOT_AUTHENTICATED")
    reverse_status = str(reverse.get("status", "")).upper()
    if reverse_status in {"UNTESTABLE", "OBSERVED_SINGLE_NOT_PROOF_OF_UNIQUENESS"}:
        incomplete.append(f"REVERSE_LOGIC_{reverse_status}")
    elif reverse_status in {"MIDDLE_OF_PATTERN_RISK", "CENTER_FILTERED_SINGLE_REMAINS_NO_TURN_CLAIM",
                            "NO_CENTER_POSITION_IN_SUBMITTED_POOL",
                            "SINGLE_ACCEPTABLE_INTERPRETATION_REVERSE_LOGIC_NOT_TRIGGERED"}:
        underdetermined.append(f"REVERSE_LOGIC_{reverse_status}")
    else:
        blockers.append(f"REVERSE_LOGIC_STATUS_INVALID:{reverse_status or 'MISSING'}")

    # Registry-level implementation coverage is independently mandatory. A section
    # cannot be treated as source-complete merely because its current emitted rows PASS.
    for section, spec in CH12_REGISTRY_SECTIONS.items():
        coverage_effect = str(spec.get("completeness_effect", ""))
        if coverage_effect.startswith("INCOMPLETE") or coverage_effect.startswith("MANDATORY_INCOMPLETE"):
            token = f"{section.upper()}_REGISTRY_IMPLEMENTATION_HOLD:{spec.get('implementation_status')}"
            if token not in incomplete:
                incomplete.append(token)

    if malformed:
        status = "BLOCKED"
    elif blockers:
        status = "BLOCKED"
    elif incomplete:
        status = "INCOMPLETE"
    elif underdetermined:
        status = "UNDERDETERMINED"
    else:
        status = "PASS"

    return {
        "status": status,
        "evidence_coverage_status": "COMPLETE" if status == "PASS" else status,
        "section_coverage": section_coverage,
        "blocking_rule_ids": blockers,
        "incomplete_rule_ids": incomplete,
        "unresolved_rule_ids": underdetermined,
        "supporting_rule_ids": supporting,
        "advisory_rule_ids": advisory,
        "rejected_hypothesis_rule_ids": rejected_hypotheses,
        "malformed_rule_rows": malformed,
        "final_lock_permitted": status == "PASS",
        "structural_mutation_allowed": False,
    }


def evaluate(candidate: Mapping[str,Any], *, missing_wave_evidence_input: Any = None,
             trust_roots: Any = None) -> Dict[str,Any]:
    """Run CH12 diagnostics; Missing Waves consumes only sealed evidence."""
    if not isinstance(candidate, Mapping):
        raise TypeError("CH12 candidate must be a mapping")
    market_context = _build_authenticated_market_context(
        candidate, missing_wave_evidence_input, validate_missing_wave_evidence_input,
        _ch12_candidate_family, _ch12_candidate_extension)
    # Registry applicability is computed against the sealed identity and labels
    # whenever authentication succeeds. Caller-supplied family/extension/points
    # are not allowed to select a different measured predicate branch.
    # Keep the original candidate identity for non-measured diagnostic branches.
    # The signed CH9 validator binds its family to CH4; measured consumers read
    # family/extension/endpoints only from market_context. The private digest is
    # used by the registry to prohibit PASS/FAIL/N/A without authenticated bars.
    registry_candidate = dict(candidate)
    registry_candidate["__ch12_market_evidence_sha256"] = market_context.get("evidence_sha256")
    registry_candidate["__ch12_market_context"] = market_context
    mw_result = missing_waves(candidate, evidence_input=missing_wave_evidence_input,
                               trust_roots=trust_roots)
    result={
        "engine":ENGINE_VERSION,
        "market_path_evidence": {k:v for k,v in market_context.items() if k != "bars"},
        "channeling":_channeling_measured(candidate, market_context=market_context),
        "completion":_completion_of_waves(candidate),
        "advanced_fibonacci":_advanced_fibonacci_measured(candidate, market_context=market_context),
        "complex_correction":_complex_correction_measured(candidate, market_context=market_context),
        "missing_waves":mw_result,
        "emulation":_emulation_rule_rows(market_context, mw_result, channeling_by_candidate={}),
        "reverse_logic":reverse_logic(candidate, market_context=market_context),
        "localized_progress_labels":localized_progress_labels(candidate),
        "source_map":SOURCE_MAP,
        "rule_registry":_ch12_registry_summary(),
        "structural_mutation_allowed":False,
    }
    registry_candidate["__ch12_reverse_logic"] = result.get("reverse_logic")
    completion = _evaluate_ch12_completeness(result, registry_candidate)
    hard_blockers=[]
    for family in ("channeling", "advanced_fibonacci", "complex_correction", "missing_waves", "emulation"):
        engine_result=result.get(family) or {}
        for row in engine_result.get("rules", []) if isinstance(engine_result, Mapping) else []:
            if isinstance(row, Mapping) and row.get("severity") in {"HARD", "MAJOR"} and row.get("result") == "FAIL":
                hard_blockers.append(row.get("rule_id"))
    result.update(completion)
    result["hard_blockers"] = sorted(set(hard_blockers))
    result["blockers"] = sorted(set(completion["blocking_rule_ids"] + completion["incomplete_rule_ids"] + completion["unresolved_rule_ids"]))
    result["candidate_id"] = candidate.get("candidate_id")
    result["status"] = completion["status"]
    result["determinism_sha256"]=_hash({k:v for k,v in result.items() if k not in {"determinism_sha256"}})
    return result


def evaluate_candidates(candidates: Sequence[Any], *,
                        missing_wave_evidence_inputs: Optional[Mapping[Any, Any]] = None,
                        trust_roots: Any = None,
                        input_metadata: Optional[Sequence[Mapping[str, Any]]] = None,
                        collection_sources: Optional[Sequence[Mapping[str, Any]]] = None,
                        present_source_fields: Optional[Sequence[str]] = None) -> Dict[str,Any]:
    """Evaluate every CH12 ingress record in order; never filter or deduplicate.

    Each input has exactly one output row. Non-mapping rows and candidate-local
    exceptions become indexed FAILED_VALIDATION/REJECTED rows with a canonical
    raw-input snapshot and digest. Input metadata is forensic only: its hashes
    are always recomputed here and can never provide Missing Waves authority.
    """
    if isinstance(candidates, Mapping):
        inputs = [candidates]
    elif isinstance(candidates, (list, tuple)):
        inputs = list(candidates)
    else:
        raise TypeError("CH12 candidates must be a sequence or one candidate mapping")

    supplied_meta = list(input_metadata) if isinstance(input_metadata, (list, tuple)) else []
    rows: List[Dict[str, Any]] = []
    evidence_contract_by_index: Dict[int, Any] = {}
    for index, item in enumerate(inputs):
        supplied = supplied_meta[index] if index < len(supplied_meta) and isinstance(supplied_meta[index], Mapping) else {}
        source_field = supplied.get("input_source_field") if isinstance(supplied.get("input_source_field"), str) else None
        source_item_index = supplied.get("source_item_index", index)
        if isinstance(source_item_index, bool) or not isinstance(source_item_index, int) or source_item_index < 0:
            source_item_index = index
        meta = input_record_metadata(item, input_index=index,
            input_source_field=source_field, source_item_index=source_item_index)

        if not isinstance(item, Mapping):
            row = _ch12_rejected_input_row(meta, item,
                reason_code="CH12_CANDIDATE_NOT_A_MAPPING",
                detail=f"Expected a candidate mapping; received {type(item).__name__}.")
            rows.append(row)
            continue
        if not isinstance(item.get("candidate_id"), str) or not item.get("candidate_id", "").strip():
            row = _ch12_rejected_input_row(meta, item,
                reason_code="CH12_CANDIDATE_ID_INVALID",
                detail="candidate_id must be a non-empty string for exact candidate/evidence binding.")
            rows.append(row)
            continue

        _identity_sha = item.get("ch3_ch4_ch5_candidate_identity_sha256")
        _key = (item.get("candidate_id"), _identity_sha)
        _mw_contract = missing_wave_evidence_inputs.get(_key) if isinstance(missing_wave_evidence_inputs, Mapping) else None
        evidence_contract_by_index[index] = _mw_contract
        try:
            evaluated = evaluate(item, missing_wave_evidence_input=_mw_contract, trust_roots=trust_roots)
            evaluated = dict(evaluated)
            evaluated.update({
                "input_index": index,
                "input_source_field": source_field,
                "source_item_index": source_item_index,
                "record_hash": meta["record_hash"],
                "input_record_sha256": meta["input_record_sha256"],
                "record_hash_algorithm": meta["record_hash_algorithm"],
                "record_hash_basis": meta["record_hash_basis"],
                "raw_record_snapshot": meta["raw_record_snapshot"],
                "raw_record_snapshot_complete": meta["raw_record_snapshot_complete"],
                "raw_record_preserved": True,
                "hash_computed_before_normalization": True,
                "admission_status": "ACCEPTED_FOR_DIAGNOSTIC_EVALUATION",
                "malformed_record": False,
            })
            evaluated["determinism_sha256"] = _hash({
                key: value for key, value in evaluated.items() if key != "determinism_sha256"
            })
            rows.append(evaluated)
        except Exception as exc:
            rows.append(_ch12_rejected_input_row(meta, item,
                reason_code="CH12_CANDIDATE_EVALUATION_EXCEPTION",
                detail=f"{type(exc).__name__}: {exc}", error_type="CANDIDATE_EVALUATION"))

    # Rebuild private authenticated contexts for the exact accepted candidate
    # rows, then evaluate peer-dependent Emulation and Reverse Logic over the
    # whole preserved ingress set. The original public candidate object is never
    # mutated and candidate order/index remain the stable join key.
    accepted_contexts: Dict[int, Dict[str, Any]] = {}
    for row in rows:
        idx = row.get("input_index")
        if row.get("admission_status") != "ACCEPTED_FOR_DIAGNOSTIC_EVALUATION" or not isinstance(idx, int):
            continue
        source_candidate = inputs[idx]
        try:
            ctx = _build_authenticated_market_context(
                source_candidate, evidence_contract_by_index.get(idx),
                validate_missing_wave_evidence_input, _ch12_candidate_family, _ch12_candidate_extension)
        except Exception as exc:
            ctx = {"status": "UNTESTABLE", "errors": [f"BATCH_CONTEXT_REBUILD:{type(exc).__name__}:{exc}"],
                   "final_lock_permitted": False, "certification_authority": "NONE",
                   "structural_mutation_allowed": False}
        accepted_contexts[idx] = ctx

    verified_contexts = [ctx for ctx in accepted_contexts.values()
                         if isinstance(ctx, Mapping) and ctx.get("status") == "EVIDENCE_VERIFIED"]
    channeling_by_candidate = {
        str(ctx.get("candidate_id")): next((r.get("channeling") for r in rows
             if r.get("candidate_id") == ctx.get("candidate_id") and isinstance(r.get("channeling"), Mapping)), {})
        for ctx in verified_contexts
    }

    reverse_entries = []
    for row in rows:
        idx = row.get("input_index")
        ctx = accepted_contexts.get(idx) if isinstance(idx, int) else None
        if row.get("admission_status") != "ACCEPTED_FOR_DIAGNOSTIC_EVALUATION":
            continue
        emu = _emulation_rule_rows(ctx or {}, row.get("missing_waves") or {},
                                  peer_contexts=verified_contexts,
                                  channeling_by_candidate=channeling_by_candidate)
        row["emulation"] = emu
        reverse_entries.append({"pool_key": str(idx), "candidate_id": row.get("candidate_id"),
                                "market_context": ctx or {}, "result": row})

    reverse_by_index = _evaluate_reverse_logic_batch(reverse_entries)
    for row in rows:
        idx = row.get("input_index")
        if row.get("admission_status") != "ACCEPTED_FOR_DIAGNOSTIC_EVALUATION" or not isinstance(idx, int):
            continue
        ctx = accepted_contexts.get(idx) or {}
        reverse = reverse_by_index.get(str(idx), {})
        reverse = dict(reverse)
        reverse["engine"] = "RLOG-3.0-EVIDENCE-POOL"
        reverse["source"] = SOURCE_MAP["reverse_logic"]
        reverse["final_lock_permitted"] = False
        reverse["certification_authority"] = "NONE"
        reverse["structural_mutation_allowed"] = False
        converted = []
        for raw in reverse.get("rules", []):
            if isinstance(raw, Mapping):
                converted.append(_rule(str(raw.get("rule_id")), str(raw.get("result", "UNTESTABLE")),
                                       dict(raw.get("evidence") or {}), severity="MAJOR", source_key="reverse_logic"))
        reverse["rules"] = converted
        row["reverse_logic"] = reverse
        registry_candidate = dict(inputs[idx])
        registry_candidate["__ch12_market_context"] = ctx
        registry_candidate["__ch12_market_evidence_sha256"] = ctx.get("evidence_sha256") if isinstance(ctx, Mapping) else None
        registry_candidate["__ch12_reverse_logic"] = reverse
        completion = _evaluate_ch12_completeness(row, registry_candidate)
        row.update(completion)
        row["status"] = completion["status"]
        row["blockers"] = sorted(set(completion["blocking_rule_ids"] + completion["incomplete_rule_ids"] + completion["unresolved_rule_ids"]))
        row["determinism_sha256"] = _hash({k: v for k, v in row.items() if k != "determinism_sha256"})

    input_count = len(inputs)
    indices = [row.get("input_index") for row in rows]
    accounting_ok = len(rows) == input_count and indices == list(range(input_count))
    accepted_rows = [row for row in rows if row.get("admission_status") == "ACCEPTED_FOR_DIAGNOSTIC_EVALUATION"]
    rejected_rows = [row for row in rows if row.get("admission_status") == "REJECTED"]

    if not accounting_ok:
        status = "BLOCKED"
        blockers = ["CH12_CANDIDATE_ACCOUNTING_INVARIANT_FAILED"]
    elif rejected_rows:
        status = "BLOCKED"
        blockers = [f"INVALID_CANDIDATE_ROW:{row.get('input_index')}" for row in rejected_rows]
    elif not accepted_rows:
        status = "INCOMPLETE"
        blockers = ["NO_STRUCTURED_CANDIDATES"]
    elif any(row.get("status") == "BLOCKED" for row in accepted_rows):
        status = "BLOCKED"
        blockers = [f"{row.get('candidate_id')}:CH12_BLOCKED" for row in accepted_rows if row.get("status") == "BLOCKED"]
    elif any(row.get("status") == "INCOMPLETE" for row in accepted_rows):
        status = "INCOMPLETE"
        blockers = [f"{row.get('candidate_id')}:CH12_INCOMPLETE" for row in accepted_rows if row.get("status") == "INCOMPLETE"]
    elif any(row.get("status") == "UNDERDETERMINED" for row in accepted_rows):
        status = "UNDERDETERMINED"
        blockers = [f"{row.get('candidate_id')}:CH12_UNDERDETERMINED" for row in accepted_rows if row.get("status") == "UNDERDETERMINED"]
    elif len(accepted_rows) > 1:
        status = "UNDERDETERMINED"
        blockers = ["COMPETING_CANDIDATES_PRESERVED_NO_CH12_SELECTION"]
    else:
        status = "PASS"
        blockers = []

    hard_blockers = sorted({str(blocker) for row in rows for blocker in (row.get("hard_blockers") or [])})
    ledger = [{
        "input_index": row.get("input_index"),
        "input_source_field": row.get("input_source_field"),
        "source_item_index": row.get("source_item_index"),
        "candidate_id": row.get("candidate_id"),
        "record_hash": row.get("record_hash"),
        "record_hash_basis": row.get("record_hash_basis"),
        "admission_status": row.get("admission_status"),
        "malformed_record": row.get("malformed_record"),
        "rejection_reason": row.get("rejection_reason"),
    } for row in rows]
    out = {
        "engine": ENGINE_VERSION,
        "status": status,
        "evidence_coverage_status": "COMPLETE" if status == "PASS" else status,
        "candidate_count": input_count,
        "input_record_count": input_count,
        "preserved_record_count": len(rows),
        "evaluated_candidate_count": len(accepted_rows),
        "accepted_candidate_count": len(accepted_rows),
        "rejected_candidate_count": len(rejected_rows),
        "malformed_record_count": sum(row.get("malformed_record") is True for row in rows),
        "candidate_accounting_invariant": accounting_ok,
        "candidate_accounting_status": "PASS" if accounting_ok else "FAIL",
        "unaccounted_input_indices": [] if accounting_ok else [i for i in range(input_count) if i not in indices],
        "all_input_records_preserved": accounting_ok and all(row.get("raw_record_preserved") is True for row in rows),
        "candidate_input_indices": indices,
        "input_order_preserved": indices == list(range(input_count)),
        "candidate_input_ledger": ledger,
        "rejected_records": [dict(row) for row in rejected_rows],
        "malformed_records": [dict(row) for row in rows if row.get("malformed_record") is True],
        "candidate_collection_sources": [dict(x) for x in (collection_sources or []) if isinstance(x, Mapping)],
        "present_input_source_fields": list(present_source_fields or []),
        "input_metadata_authority": "FORENSIC_ORIGIN_ONLY_HASHES_RECOMPUTED_NO_EVIDENCE_AUTHORITY",
        "candidates": rows,
        "blocking_reasons": blockers,
        "hard_blockers": hard_blockers,
        "final_lock_permitted": status == "PASS" and input_count == 1 and len(accepted_rows) == 1 and accepted_rows[0].get("final_lock_permitted") is True,
        "structural_mutation_allowed": False,
        "source_map": SOURCE_MAP,
    }
    out["determinism_sha256"] = _hash({
        "candidate_ledger": ledger,
        "candidate_digests": [row.get("determinism_sha256", row.get("record_hash")) for row in rows],
        "status": status, "blocking_reasons": blockers,
        "candidate_accounting_invariant": accounting_ok,
    })
    return out


if __name__ == "__main__":
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("json_file")
    args=ap.parse_args()
    payload=json.load(open(args.json_file,"r",encoding="utf-8"))
    if isinstance(payload,list): out=evaluate_candidates(payload)
    else: out=evaluate(payload)
    print(json.dumps(out,indent=2,ensure_ascii=False))
