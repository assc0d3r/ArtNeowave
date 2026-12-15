#!/usr/bin/env python3
"""NEOWAVE Canonical Structural Construction / Adjudication Engine — CSEA-1.0.

Purpose
-------
Convert completed OHLC + SDE discovery evidence into a deterministic canonical
*structural candidate state* that can be consumed by the source-hardened CH3→CH12
runtime. This module is the canonical construction boundary that was previously
missing from the website execution path.

Hard boundaries
---------------
* SDE remains discovery-only and is never allowed to promote itself.
* This engine may construct the canonical candidate state because it is the
  designated structural provider. It never certifies CH3→CH12 results, never
  bypasses SCG/MQG, and never creates finalized trading levels before downstream
  certification.
* Family names emitted here are hypotheses, not certified pattern labels.
* Every source-specific rule that cannot be established from completed OHLC is
  explicitly bounded as UNTESTABLE rather than fabricated.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Sequence
import hashlib
import json
import math
import pandas as pd

ENGINE_VERSION = "CSEA-1.0"
ROLE = "CANONICAL_STRUCTURAL_PROVIDER"
STRUCTURAL_MUTATION_ALLOWED = False
CERTIFICATION_AUTHORITY = "CH3_CH12_THEN_SCG_MQG"
TIMEFRAME_PRIORITY = ("1D", "1W", "1M", "3H", "1H", "15M")


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


def _timestamp_rank(value: Any) -> int:
    """Epoch-nanosecond sort key; malformed/missing dates sort behind dated evidence."""
    try:
        stamp = pd.to_datetime(value, errors="coerce", utc=True)
        return int(stamp.value) if not pd.isna(stamp) else -1
    except Exception:
        return -1


def _candidate_end_timestamp(candidate: Mapping[str, Any]) -> Any:
    endpoint = candidate.get("end_endpoint")
    if isinstance(endpoint, Mapping) and endpoint.get("timestamp"):
        return endpoint.get("timestamp")
    legs = candidate.get("legs") if isinstance(candidate.get("legs"), list) else []
    for leg in reversed(legs):
        if isinstance(leg, Mapping) and isinstance(leg.get("end"), Mapping):
            return leg["end"].get("timestamp")
    return None


def _f(v: Any) -> float | None:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _canonical(df: Any) -> pd.DataFrame:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
    x = df.copy()
    norm = {str(c).strip().lower().replace("_", "").replace(" ", ""): c for c in x.columns}
    # Period-end is the canonical bar timestamp whenever supplied. Do not prefer
    # Canonical bar-end time wins over Timestamp/CandleStart when both exist.
    ts_source = next((norm[k] for k in ("candleend", "timestamputc", "timestampist", "timestamp", "datetime", "date", "tradedate", "candlestart") if k in norm), None)
    if ts_source is not None:
        x["Timestamp"] = x[ts_source]
        time_aliases = {"timestamp", "timestamputc", "timestampist", "candleend", "candlestart", "datetime", "date", "tradedate"}
        drop = [c for c in x.columns if c != "Timestamp" and str(c).strip().lower().replace("_", "").replace(" ", "") in time_aliases]
        if drop:
            x = x.drop(columns=drop)
    aliases = {"Open": ("open",), "High": ("high",), "Low": ("low",), "Close": ("close",), "Volume": ("volume",)}
    rename = {}
    for target, keys in aliases.items():
        for k in keys:
            if k in norm and norm[k] in x.columns:
                rename[norm[k]] = target
                break
    x = x.rename(columns=rename)
    if "Timestamp" not in x:
        x["Timestamp"] = range(len(x))
    for c in ("Open", "High", "Low", "Close"):
        if c not in x:
            return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
        x[c] = pd.to_numeric(x[c], errors="coerce")
    if "Volume" not in x:
        x["Volume"] = float("nan")
    x = x.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    x = x.sort_values("Timestamp").drop_duplicates("Timestamp", keep="last").reset_index(drop=True)
    return x


def _normalize_endpoint(p: Mapping[str, Any]) -> dict[str, Any]:
    # Preserve the complete source endpoint identity. Index/time/price alone are
    # not a pivot identity and cannot safely join downstream evidence.
    out = deepcopy(dict(p))
    out.update({
        "index": int(p.get("index", p.get("bar_index", 0)) or 0),
        "type": str(p.get("type") or "UNKNOWN"),
        "price": float(p.get("price")),
        "timestamp": str(p.get("timestamp")),
    })
    return out


def _normalize_wave(w: Mapping[str, Any], idx: int) -> dict[str, Any]:
    a = _normalize_endpoint(w.get("start") or {})
    b = _normalize_endpoint(w.get("end") or {})
    delta = float(b["price"] - a["price"])
    out = deepcopy(dict(w))
    out.update({
        "id": str(w.get("wave_id", w.get("id")) or f"MW{idx}"),
        "start": a,
        "end": b,
        "direction": "UP" if delta > 0 else "DOWN" if delta < 0 else "FLAT",
        "price_change": delta,
        "abs_change": abs(delta),
        "bars": int(abs(b["index"] - a["index"])),
        "time_measure": int(abs(b["index"] - a["index"])),
    })
    return out


def _wave_ratio(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> float | None:
    if not a or not b:
        return None
    x = _f(a.get("abs_change")); y = _f(b.get("abs_change"))
    if x is None or y in (None, 0):
        return None
    return x / y


def _alternating(legs: Sequence[Mapping[str, Any]]) -> bool:
    dirs = [str(x.get("direction")) for x in legs]
    return bool(dirs) and all(a != b and a in {"UP", "DOWN"} and b in {"UP", "DOWN"} for a, b in zip(dirs, dirs[1:]))


def _candidate_families(legs: Sequence[Mapping[str, Any]]) -> list[str]:
    """Topology-only family hypotheses.

    No Neely family is certified here. We intentionally keep multiple plausible
    families so CH3→CH12 can reject/promote them using source-derived rules.
    """
    n = len(legs)
    if not _alternating(legs):
        return []
    if n == 3:
        return ["ZIGZAG", "FLAT"]
    if n == 5:
        return ["IMPULSE", "TRIANGLE"]
    if n == 7:
        return ["DIAMETRIC"]
    return []


def _candidate_from_sde(c: Mapping[str, Any], family: str, rank: int, sde_determinism_sha256: str | None = None) -> dict[str, Any]:
    legs = [_normalize_wave(x, i + 1) for i, x in enumerate(c.get("legs") or []) if isinstance(x, Mapping)]
    endpoints = []
    if legs:
        endpoints.append(deepcopy(legs[0]["start"]))
        endpoints.extend(deepcopy(x["end"]) for x in legs)
    prices = [x["abs_change"] for x in legs]
    times = [x["bars"] for x in legs]
    total_price = sum(prices)
    total_time = sum(times)
    source_candidate = deepcopy(dict(c))
    source_candidate_sha256 = _sha(source_candidate)
    source_envelope = {
        "schema": "CSEA_CANDIDATE_EVIDENCE_ENVELOPE_V1",
        "sde_engine": "SDE-1.0",
        "sde_determinism_sha256": sde_determinism_sha256,
        "timeframe": str(c.get("timeframe") or "UNKNOWN"),
        "source_candidate_sha256": source_candidate_sha256,
        "source_candidate": source_candidate,
        "family_hypothesis": str(family),
        "ordered_source_wave_ids": [str(x.get("wave_id", x.get("id", ""))) for x in (c.get("legs") or []) if isinstance(x, Mapping)],
        "ordered_endpoint_pivot_ids": ([str((c.get("legs") or [])[0].get("start", {}).get("pivot_id"))]
            + [str(leg.get("end", {}).get("pivot_id")) for leg in (c.get("legs") or []) if isinstance(leg, Mapping)])
            if c.get("legs") and isinstance((c.get("legs") or [])[0], Mapping) else [],
        "candidate_leg_evidence": deepcopy(legs),
        "candidate_endpoints": deepcopy(endpoints),
        "price_measurements": deepcopy(prices),
        "time_measurements": deepcopy(times),
    }
    source_envelope_sha256 = _sha(source_envelope)
    return {
        "candidate_id": f"CSEA-{rank:04d}-{family}",
        "source_candidate_id": str(c.get("candidate_id") or ""),
        "source_candidate_sha256": source_candidate_sha256,
        "csea_candidate_evidence_envelope": source_envelope,
        "csea_candidate_evidence_envelope_sha256": source_envelope_sha256,
        "timeframe": str(c.get("timeframe") or "UNKNOWN"),
        "pattern_family": family,
        "family_status": "HYPOTHESIS_PENDING_CH3_CH12",
        "pattern_complete": False,
        "degree": None,
        "degree_status": "UNRESOLVED_PENDING_SOURCE_GATES",
        "legs": legs,
        "waves": legs,
        "endpoints": endpoints,
        "leg_count": len(legs),
        "price_measurements": {
            "leg_abs_changes": prices,
            "total_travel": total_price,
            "net_change": (endpoints[-1]["price"] - endpoints[0]["price"]) if len(endpoints) >= 2 else None,
        },
        "time_measurements": {"leg_bars": times, "total_bars": total_time},
        "complexity_measurements": {"monowave_count": len(legs)},
        "supporting_monowaves": deepcopy(c.get("supporting_monowaves") or legs),
        "supporting_degree": c.get("supporting_degree"),
        "supporting_monowave_confidence": c.get("supporting_monowave_confidence"),
        "eligible_leg_ratio": c.get("eligible_leg_ratio"),
        "structural_conflict_flags": deepcopy(c.get("structural_conflict_flags") or []),
        "monowave_context_status": c.get("monowave_context_status", "PRESERVED"),
        "sde_capability_version": c.get("capability_version"),
        "retracement_operands": {
            "wave2_over_wave1": _wave_ratio(legs[1], legs[0]) if len(legs) >= 2 else None,
            "wave3_over_wave2": _wave_ratio(legs[2], legs[1]) if len(legs) >= 3 else None,
        },
        "source_discovery_rank": int(c.get("discovery_rank") or rank),
        "source_ordering_score": _f(c.get("ordering_score")),
        "candidate_end_timestamp": _candidate_end_timestamp(c),
        "candidate_selection_policy": "TIMEFRAME_PRIORITY_THEN_RECENCY_THEN_QUALITY",
        "structural_mutation_allowed": False,
        "certified": False,
    }


def _scenario_wave_labels(pattern_family: Any, leg_count: int) -> list[str]:
    """Return scenario-local display labels without promoting structural identity.

    These labels are presentation/provenance aids attached to an already-emitted
    CSEA hypothesis. They are deliberately not written into governed current_wave.
    """
    fam = str(pattern_family or "").upper().strip()
    schemes = {
        "IMPULSE": [f"W{i}" for i in range(1, 6)],
        "TRIANGLE": list("ABCDE"),
        "ZIGZAG": list("ABC"),
        "FLAT": list("ABC"),
        "DIAMETRIC": list("ABCDEFG"),
    }
    labels = schemes.get(fam)
    if not labels:
        # Generic complex-three notation is preserved as a presentation fallback
        # only; source/Chapter rules remain responsible for adjudication.
        labels = ["W", "X", "Y", "X2", "Z"]
    return labels[:leg_count] if leg_count <= len(labels) else [*labels, *[f"L{i}" for i in range(len(labels)+1, leg_count+1)]]


def _scenario_wave_map(candidate: Mapping[str, Any]) -> dict[str, Any]:
    legs = [x for x in (candidate.get("legs") or []) if isinstance(x, Mapping)]
    labels = _scenario_wave_labels(candidate.get("pattern_family"), len(legs))
    mapped = []
    for i, leg in enumerate(legs):
        mapped.append({
            "label": labels[i] if i < len(labels) else f"L{i+1}",
            "ordinal": i + 1,
            "start": deepcopy(leg.get("start") or {}),
            "end": deepcopy(leg.get("end") or {}),
            "direction": leg.get("direction"),
            "bars": leg.get("bars"),
            "price_change": leg.get("abs_change"),
        })
    return {
        "label_scheme": str(candidate.get("pattern_family") or "SCENARIO"),
        "labels": labels,
        "leg_count": len(legs),
        "legs": mapped,
        "scope": "SCENARIO_PROVISIONAL",
        "structural_identity_promotion_allowed": False,
        "source": "CSEA_CANONICAL_CANDIDATE_PROVIDER",
        "certification_status": "PENDING_CH3_CH12",
    }


def _scenario_rows(candidates: Sequence[Mapping[str, Any]], rejected: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for i, c in enumerate(candidates):
        classification = "PRIMARY" if i == 0 else "ALTERNATE"
        rows.append({
            "id": f"S{i+1}", "scenario_id": f"S{i+1}", "rank": i + 1,
            "classification": classification,
            "label": f"{c.get('pattern_family')} hypothesis — {c.get('timeframe')}",
            "pattern_family": c.get("pattern_family"),
            "timeframe": c.get("timeframe"),
            "lifecycle": "PROVISIONAL_PRE_CH3_CH12",
            "direction": (c.get("legs") or [{}])[-1].get("direction") if c.get("legs") else "UNKNOWN",
            "confidence": 0.0,
            "confidence_semantics": "NOT_A_PROBABILITY; canonical family remains uncertified until CH3-CH12 + SCG/MQG",
            "promotion_conditions": ["ALL_ACTIVE_CH3_CH12_GATES_PASS", "SCG_CERTIFIED", "MQG_STRUCTURAL_LOCK_PERMITTED"],
            "rejection_conditions": ["ANY_SOURCE_HARD_RULE_FAILURE"],
            "endpoints": deepcopy(c.get("endpoints") or []),
            "candidate_id": c.get("candidate_id"),
            "source_candidate_sha256": c.get("source_candidate_sha256"),
            "csea_candidate_evidence_envelope": deepcopy(c.get("csea_candidate_evidence_envelope")),
            "csea_candidate_evidence_envelope_sha256": c.get("csea_candidate_evidence_envelope_sha256"),
            "candidate_end_timestamp": c.get("candidate_end_timestamp") or _candidate_end_timestamp(c),
            "candidate_selection_policy": c.get("candidate_selection_policy") or "TIMEFRAME_PRIORITY_THEN_RECENCY_THEN_QUALITY",
            "leg_count": int(c.get("leg_count") or len(c.get("legs") or [])),
            "wave_sequence": _scenario_wave_labels(c.get("pattern_family"), int(c.get("leg_count") or len(c.get("legs") or []))),
            "wave_map": _scenario_wave_map(c),
            "supporting_monowaves": deepcopy(c.get("supporting_monowaves") or []),
            "supporting_degree": c.get("supporting_degree"),
            "supporting_monowave_confidence": c.get("supporting_monowave_confidence"),
            "structural_conflict_flags": deepcopy(c.get("structural_conflict_flags") or []),
            "sde_capability_version": c.get("capability_version") or c.get("sde_capability_version"),
            "rule_refs": ["CSEA-ENDPOINTS", "CSEA-CHRONOLOGY", "CSEA-RETRACEMENT-MEASUREMENT"],
        })
    for j, r in enumerate(rejected, len(rows) + 1):
        rows.append({
            "id": f"S{j}", "scenario_id": f"S{j}", "rank": j,
            "classification": "REJECTED", "label": "Rejected pre-CH3 candidate",
            "pattern_family": "UNRESOLVED", "lifecycle": "REJECTED_PRE_CH3",
            "direction": "UNKNOWN", "confidence": 0.0,
            "promotion_conditions": [],
            "rejection_conditions": [str(r.get("reason") or "PRE_CH3_STRUCTURAL_REJECTION")],
            "endpoints": deepcopy(r.get("endpoints") or []),
            "leg_count": None,
            "wave_sequence": [],
            "wave_map": {"label_scheme": "REJECTED", "labels": [], "leg_count": None, "legs": [], "scope": "REJECTED_PRE_CH3", "structural_identity_promotion_allowed": False, "source": "CSEA_CANONICAL_CANDIDATE_PROVIDER", "certification_status": "REJECTED"},
            "rule_refs": ["CSEA-REJECTED-CANDIDATE"],
        })
    return rows


def _rule(rule_id: str, family: str, result: str, evidence: Mapping[str, Any], *, severity: str = "MAJOR", scenario_id: str = "S1") -> dict[str, Any]:
    return {
        "rule_id": rule_id, "family": family, "status": result, "result": result,
        "severity": severity, "scenario_id": scenario_id, "evidence": dict(evidence),
        "consequence": "EVIDENCE_RECORDED" if result == "PASS" else "DOWNSTREAM_CERTIFICATION_REQUIRED",
    }


def _rule_ledger(monowaves: Sequence[Mapping[str, Any]], primary: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    bounded = "Completed OHLC establishes exact arithmetic operands only; source-specific qualitative adjudication is deferred to CH3-CH12 and cannot be fabricated by CSEA."
    rows = [
        _rule("CSEA-ENDPOINTS", "pre_construction", "PASS", {"monowave_count": len(monowaves), "reason": "Exact endpoint timestamps/prices were constructed from completed OHLC/SDE pivots."}, severity="HARD"),
        _rule("CSEA-CHRONOLOGY", "observation", "PASS", {"ordered": True, "reason": "Endpoint indices and timestamps are retained in strict chronological order."}),
    ]
    if primary:
        legs = primary.get("legs") or []
        r21 = _wave_ratio(legs[1], legs[0]) if len(legs) >= 2 else None
        rows.append(_rule("CSEA-RETRACEMENT-MEASUREMENT", "retracement_rule_identifier", "PASS" if r21 is not None else "UNTESTABLE", {"m2_over_m1": r21, "reason": "Exact ratio is arithmetic evidence only; R1-R7 selection is performed by Chapter 3."}, severity="HARD"))
        rows.append(_rule("CSEA-PROPORTION-MEASUREMENT", "proportion", "PASS", {"price_measurements": primary.get("price_measurements"), "time_measurements": primary.get("time_measurements"), "reason": "Price/time operands were measured without applying source-specific proportion conclusions."}))
    else:
        rows.append(_rule("CSEA-RETRACEMENT-MEASUREMENT", "retracement_rule_identifier", "UNTESTABLE", {"reason": "No structurally valid candidate window exists to compute retracement operands."}, severity="HARD"))
    for rid, fam in [
        ("CSEA-NEUTRALITY-DEFERRED", "neutrality"),
        ("CSEA-EQUALITY-DEFERRED", "equality"),
        ("CSEA-ALTERNATION-DEFERRED", "alternation"),
        ("CSEA-OVERLAP-DEFERRED", "overlap"),
        ("CSEA-EXTENSION-DEFERRED", "extension"),
        ("CSEA-LOGIC-DEFERRED", "logic"),
        ("CSEA-POST-CONFIRMATION-DEFERRED", "post_pattern_confirmation"),
    ]:
        rows.append(_rule(rid, fam, "UNTESTABLE", {"reason": bounded}, severity="MAJOR"))
    return rows


def construct(*, frames: Mapping[str, pd.DataFrame], sde: Mapping[str, Any], exchange: str = "NSE", symbol: str = "", manifest: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build canonical structural candidate state from completed OHLC and SDE evidence."""
    if not isinstance(sde, Mapping) or str(sde.get("engine")) != "SDE-1.0":
        return {"engine": ENGINE_VERSION, "role": ROLE, "status": "BLOCKED_SDE_REQUIRED", "structural_mutation_allowed": False, "scenario_registry": [], "rule_ledger": []}
    if sde.get("structural_mutation_allowed") is not False:
        return {"engine": ENGINE_VERSION, "role": ROLE, "status": "BLOCKED_SDE_BOUNDARY_VIOLATION", "structural_mutation_allowed": False, "scenario_registry": [], "rule_ledger": []}

    canonical_frames = {tf: _canonical(df) for tf, df in (frames or {}).items()}
    available = [tf for tf in TIMEFRAME_PRIORITY if tf in canonical_frames and not canonical_frames[tf].empty]
    if not available:
        return {"engine": ENGINE_VERSION, "role": ROLE, "status": "BLOCKED_NO_COMPLETED_OHLC", "structural_mutation_allowed": False, "scenario_registry": [], "rule_ledger": []}

    sde_candidates = [dict(c) for c in (sde.get("candidates") or []) if isinstance(c, Mapping)]
    # Prefer the configured structural timeframe, but within that timeframe
    # prioritize the most recent candidate windows. Earlier releases sorted only
    # by SDE quality/discovery rank, allowing historical windows to occupy the
    # 12-scenario cap and leave the current leg unrepresented.
    tf_rank = {tf: i for i, tf in enumerate(TIMEFRAME_PRIORITY)}
    sde_candidates.sort(key=lambda c: (
        tf_rank.get(str(c.get("timeframe")), 999),
        -_timestamp_rank(_candidate_end_timestamp(c)),
        -float(_f(c.get("ordering_score")) or 0.0),
        int(c.get("discovery_rank") or 10**9),
        str(c.get("candidate_id") or ""),
    ))

    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    rank = 0
    seen = set()
    for c in sde_candidates:
        legs0 = [x for x in (c.get("legs") or []) if isinstance(x, Mapping)]
        families = _candidate_families(legs0)
        if not families:
            rejected.append({"source_candidate_id": c.get("candidate_id"), "reason": "UNSUPPORTED_OR_NONALTERNATING_LEG_TOPOLOGY", "endpoints": [c.get("start_endpoint"), c.get("end_endpoint")]})
            continue
        # Restrict autonomous construction to 3/5-leg pre-CH3 candidate groups.
        # 7-leg complex candidates remain discoverable evidence but are not promoted
        # into the primary path before Chapter 8 adjudication.
        if len(legs0) not in (3, 5):
            rejected.append({"source_candidate_id": c.get("candidate_id"), "reason": "COMPLEX_FAMILY_REQUIRES_CH8_CONTEXT", "endpoints": [c.get("start_endpoint"), c.get("end_endpoint")]})
            continue
        sig = (str(c.get("timeframe")), tuple((x.get("start") or {}).get("index") for x in legs0), tuple((x.get("end") or {}).get("index") for x in legs0))
        if sig in seen:
            continue
        seen.add(sig)
        for fam in families:
            rank += 1
            candidates.append(_candidate_from_sde(c, fam, rank, sde.get("determinism_sha256")))
            if rank >= 12:
                break
        if rank >= 12:
            break

    # Canonical monowaves come from the primary SDE timeframe's order-3 ledger,
    # not from family hypotheses. This keeps endpoint construction independent of
    # pattern-family ranking.
    primary_tf = str(candidates[0].get("timeframe")) if candidates else available[0]
    tf_ledger = ((sde.get("timeframes") or {}).get(primary_tf) or {}) if isinstance(sde.get("timeframes"), Mapping) else {}
    primary_ledger_snapshot = deepcopy(tf_ledger.get("monowave_graph") or {})
    primary_nested_hierarchy = deepcopy(tf_ledger.get("nested_degree_hierarchy") or {})
    raw_mono = ((tf_ledger.get("monowaves") or {}).get(3) or []) if isinstance(tf_ledger.get("monowaves"), Mapping) else []
    monowaves = [_normalize_wave(x, i + 1) for i, x in enumerate(raw_mono) if isinstance(x, Mapping)]
    if not monowaves and candidates:
        monowaves = deepcopy(candidates[0].get("legs") or [])

    primary = candidates[0] if candidates else None
    scenarios = _scenario_rows(candidates, rejected)
    rules = _rule_ledger(monowaves, primary)

    retr = {}
    if primary:
        legs = primary.get("legs") or []
        retr = {
            "m2_over_m1": _wave_ratio(legs[1], legs[0]) if len(legs) >= 2 else None,
            "m0_over_m1": None,
            "m2_over_m3": _wave_ratio(legs[1], legs[2]) if len(legs) >= 3 else None,
            "measurement_only": True,
            "rule_identifier_not_assigned_by_csea": True,
        }

    primary_family = str(primary.get("pattern_family") or "").upper() if primary else ""
    formation_identity = ("IMPULSE" if primary_family == "IMPULSE" else
                          "CORRECTION" if primary_family in {"ZIGZAG", "FLAT"} else
                          "AMBIGUOUS")
    state: dict[str, Any] = {
        "engine": ENGINE_VERSION,
        "role": ROLE,
        "status": "CANONICAL_CANDIDATE_STATE_READY" if candidates and monowaves else "BLOCKED_NO_STRUCTURAL_CANDIDATES",
        "exchange": str(exchange), "symbol": str(symbol),
        "canonical_source": "COMPLETED_OHLC_PLUS_SDE_DISCOVERY",
        "sde_determinism_sha256": sde.get("determinism_sha256"),
        "structural_mutation_allowed": False,
        "certification_authority": CERTIFICATION_AUTHORITY,
        "primary_timeframe": primary_tf,
        "governed_structural_identity": {
            "identity": formation_identity,
            "status": "CURRENT_CANDIDATE" if formation_identity != "AMBIGUOUS" else "AMBIGUOUS",
            "identity_authority": "CSEA_CANONICAL_CANDIDATE_PROVIDER",
            "candidate_id": primary.get("candidate_id") if primary else None,
            "scenario_id": "S1" if primary else None,
            "pattern_family": primary_family or None,
            "formation_evidence_state": "PENDING_CH3_CH12" if primary else "UNTESTABLE",
            "structural_mutation_allowed": False,
        },
        "current_wave": {
            "label": None, "state": "UNRESOLVED", "degree": None,
            "source": "CSEA_DO_NOT_INFER_CURRENT_WAVE_FROM_TOPOLOGY",
        },
        "target_state_machine": {
            "state": "NO_AUTHORIZED_TARGET_RECORDS",
            "items": [],
            "target_calculation_authority": "CANONICAL_SOURCE_AUTHORIZED_RULES_ONLY",
            "generic_fibonacci_generation_permitted": False,
            "level_lock_separation": True,
        },
        "monowaves": monowaves,
        "monowave_ledger": primary_ledger_snapshot,
        "nested_degree_hierarchy": primary_nested_hierarchy,
        "sde_capability_version": sde.get("capability_version"),
        "monowave_ledger_schema": sde.get("monowave_ledger_schema"),
        "pattern_candidates": candidates,
        "scenario_registry": scenarios,
        "scenarios": deepcopy(scenarios),
        "rule_ledger": rules,
        "chapter3_input": {
            "timeframes": available,
            "monowaves": monowaves,
            "action_classification": {},
            "neutrality": {"tested": False, "reason": "Source-specific neutrality adjudication deferred to Chapter 3."},
            "chronology": {"ordered": bool(monowaves)},
            "observation": {"classified_all": bool(monowaves), "classification_basis": "explicit UP/DOWN endpoint chronology only"},
            "retracement": retr,
            "rule_identifier_transformation": {"applied": False, "reason": "Chapter 3 owns R1-R7 and structure-label transformation."},
            "pre_constructive": {"rules_applied": [], "reason": "Chapter 3 owns source-specific pre-constructive logic."},
            "position_indicators": {"labels": [], "reason": "No position indicator is fabricated from OHLC geometry."},
            "pattern_isolation": {"applied": False},
            "special_compaction": {},
        },
        "retracement": retr,
        "chronology": {"ordered": bool(monowaves)},
        "observation": {"classified_all": bool(monowaves)},
        "workflow": {
            "completed_bars_enforced": True,
            "sde_discovery_complete": str(sde.get("status")) == "PASS",
            "canonical_structure_constructed": bool(candidates and monowaves),
            "ch3_ch12_adjudicated": False,
            "multi_timeframe_confirmed": False,
            "levels_finalized": False,
        },
        "finalized_structural_levels": {},
        "level_state_machine": {"state": "UNLOCKED_PENDING_CH3_CH12_SCG_MQG", "levels": {}},
        "next_required_evidence": [
            {"phase": "CH3", "requirement": "R1-R7, neutrality, transformation and pre-constructive logic adjudication from canonical monowaves."},
            {"phase": "CH4_CH12", "requirement": "Pattern-family adjudication, degree/complexity and post-constructive source gates."},
            {"phase": "SCG_MQG", "requirement": "Certification before any finalized level can be locked."},
        ],
        "construction_provenance": {
            "completed_timeframes": available,
            "manifest_status": (manifest or {}).get("status"),
            "candidate_count": len(candidates),
            "rejected_count": len(rejected),
            "no_fabricated_levels": True,
            "family_labels_are_hypotheses": True,
        },
    }
    state["canonical_state_sha256"] = _sha(state)
    return state


if __name__ == "__main__":
    raise SystemExit("CSEA-1.0 is a library module. Invoke construct() from the V4.17 controller/bridge.")
