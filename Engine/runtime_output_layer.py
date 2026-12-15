#!/usr/bin/env python3
"""NEOWAVE local runtime presentation/export layer.

Read-only outputs built from the canonical LOCKED_ANALYSIS payload:
- compact ChatGPT handoff JSON (target <1000 UTF-8 characters; overflow is WARN-ONLY)
- detailed human-readable Markdown report
- TradingView Pine Script v6 scenario overlay with manual scenario switches

This module never changes canonical structural state and never certifies a scenario.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
from datetime import datetime, timezone
import json
import math
import hashlib
import re
import warnings

OUTPUT_VERSION = "RUNTIME-OUTPUT-5.0-CH9-RULE-LEVEL-REPORT"
MAX_CHATGPT_CHARS = 999


def _timestamp_equal(left: Any, right: Any) -> bool:
    """Compare two ISO-like timestamps by instant, tolerating equivalent timezones."""
    if not left or not right:
        return False
    try:
        a = datetime.fromisoformat(str(left).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(right).replace("Z", "+00:00"))
        if a.tzinfo is None:
            a = a.replace(tzinfo=timezone.utc)
        if b.tzinfo is None:
            b = b.replace(tzinfo=timezone.utc)
        return a.astimezone(timezone.utc) == b.astimezone(timezone.utc)
    except Exception:
        return str(left) == str(right)


def _timestamp_is_strictly_before(start: Any, end: Any) -> bool:
    if not start or not end:
        return False
    try:
        a = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(end).replace("Z", "+00:00"))
        if a.tzinfo is None: a = a.replace(tzinfo=timezone.utc)
        if b.tzinfo is None: b = b.replace(tzinfo=timezone.utc)
        return a.astimezone(timezone.utc) < b.astimezone(timezone.utc)
    except Exception:
        return False


def _compute_recursive_payload_hash_status(payload: Mapping[str, Any]) -> str:
    supplied = str(payload.get("payload_sha256") or "")
    if not supplied:
        return "MISSING_PAYLOAD_HASH"
    try:
        body = {k: v for k, v in payload.items() if k != "payload_sha256"}
        actual = hashlib.sha256(json.dumps(body, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
        return "PASS" if actual == supplied else "FAIL"
    except Exception:
        return "UNVERIFIABLE"


def _num(v: Any) -> float | None:
    try:
        x = float(v)
        return x if x == x and abs(x) != float("inf") else None
    except Exception:
        return None


def _scenarios(lock: Mapping[str, Any]) -> list[dict]:
    rows = lock.get("scenario_registry") or lock.get("scenarios") or []
    return [dict(x) for x in rows if isinstance(x, Mapping)] if isinstance(rows, list) else []


MINOR_CANDIDATE_WEIGHT_THRESHOLD_PCT = 7.0


def _minor_candidate_weight(row: Mapping[str, Any]) -> float | None:
    """Return retained-set candidate weight; never substitute a conditional weight."""
    value = _num(row.get("candidate_probability_pct"))
    if value is None:
        value = _num(row.get("retained_set_relative_weight_pct"))
    return value


def _minor_candidate_is_geometry_rejected(row: Mapping[str, Any]) -> bool:
    adjudication = row.get("adjudication") if isinstance(row.get("adjudication"), Mapping) else {}
    geometry = row.get("geometry_audit") if isinstance(row.get("geometry_audit"), Mapping) else {}
    adj_status = str(adjudication.get("status") or "").upper()
    geometry_status = str(geometry.get("status") or "").upper()
    return ("REJECTED" in adj_status or adj_status.startswith("FAIL") or
            geometry_status.startswith(("FAIL", "REJECT")))


def _minor_candidate_sort_key(row: Mapping[str, Any]) -> tuple[Any, ...]:
    weight = _minor_candidate_weight(row)
    rank = _num(row.get("rank"))
    return (-(weight if weight is not None else -1.0),
            int(rank) if rank is not None else 999999,
            str(row.get("candidate_id") or ""))


def _flatten_nested_hypothesis_tree(candidate: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return all descendant candidate rows with root/parent/degree-depth provenance."""
    result: list[dict[str, Any]] = []
    root_id = str(candidate.get("candidate_id") or "UNASSIGNED")

    def walk(audit: Mapping[str, Any], parent_id: str, depth: int) -> None:
        for slot in audit.get("slots") or []:
            if not isinstance(slot, Mapping):
                continue
            parent_wave_label = str(slot.get("parent_wave_label") or "?")
            for child in slot.get("candidate_alternatives") or []:
                if not isinstance(child, Mapping):
                    continue
                child_id = str(child.get("candidate_id") or "UNASSIGNED")
                result.append({"candidate": child, "root_candidate_id": root_id,
                               "parent_candidate_id": parent_id,
                               "parent_wave_label": parent_wave_label,
                               "candidate_depth": depth})
                child_audit = child.get("nested_hypothesis_audit")
                if isinstance(child_audit, Mapping):
                    walk(child_audit, child_id, depth + 1)

    root_audit = candidate.get("nested_hypothesis_audit")
    if isinstance(root_audit, Mapping):
        walk(root_audit, root_id, 2)
    return result


def _minor_candidate_display_policy(rows: list[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Choose readable candidates while keeping all records available for audit.

    Preferred set: non-geometry-rejected candidates with retained-set relative
    weight strictly greater than 7%. If none qualify, show the top three
    non-rejected candidates. If the entire set is geometry-rejected, show its
    top three only as an explicitly audit-only fallback. The function never
    rewrites or discards the underlying payload.
    """
    ranked = [dict(row) for row in rows if isinstance(row, Mapping)]
    ranked.sort(key=_minor_candidate_sort_key)
    non_rejected = [row for row in ranked if not _minor_candidate_is_geometry_rejected(row)]
    pool = non_rejected if non_rejected else ranked
    # Geometry-rejected rows are audit-only even when the entire input set is
    # rejected; their numeric weights never qualify them for the visible shortlist.
    above_threshold = ([row for row in pool
                        if _minor_candidate_weight(row) is not None and
                        _minor_candidate_weight(row) > MINOR_CANDIDATE_WEIGHT_THRESHOLD_PCT]
                       if non_rejected else [])
    fallback = not above_threshold
    surfaced = above_threshold if above_threshold else pool[:3]
    chosen = {str(row.get("candidate_id") or f"__index_{i}") for i, row in enumerate(surfaced)}
    remainder = [row for i, row in enumerate(ranked)
                 if str(row.get("candidate_id") or f"__index_{i}") not in chosen]
    return surfaced, remainder, fallback


def _wave_labels(s: Mapping[str, Any]) -> list[str]:
    wm = s.get("wave_map") if isinstance(s.get("wave_map"), Mapping) else {}
    labels = wm.get("labels") if isinstance(wm, Mapping) else None
    if isinstance(labels, list) and labels:
        return [str(x) for x in labels]
    seq = s.get("wave_sequence")
    if isinstance(seq, list) and seq:
        return [str(x) for x in seq]
    fam = str(s.get("pattern_family") or "").upper()
    n = int(s.get("leg_count") or max(0, len(s.get("endpoints") or []) - 1))
    if fam == "IMPULSE": return [f"W{i}" for i in range(1, min(5, n) + 1)]
    if fam in {"ZIGZAG", "FLAT"}: return list("ABC")[:n]
    if fam == "TRIANGLE": return list("ABCDE")[:n]
    if fam == "DIAMETRIC": return list("ABCDEFG")[:n]
    return [f"L{i}" for i in range(1, n + 1)]


def _wave_map(s: Mapping[str, Any]) -> list[dict]:
    """Return ordered scenario legs with canonical start/end price + time.

    Canonical CSEA data already carries exact endpoint timestamps/prices.  The
    presentation layer may use a pre-built wave_map, but it must fall back to
    the canonical endpoint list when a renderer receives an older/partial lock.
    No timestamps or prices are synthesized.
    """
    wm = s.get("wave_map") if isinstance(s.get("wave_map"), Mapping) else {}
    legs = wm.get("legs") if isinstance(wm, Mapping) else None
    if isinstance(legs, list) and legs:
        return [dict(x) for x in legs if isinstance(x, Mapping)]
    eps = s.get("endpoints") if isinstance(s.get("endpoints"), list) else []
    labels = _wave_labels(s)
    out = []
    for i in range(max(0, len(eps) - 1)):
        out.append({"label": labels[i] if i < len(labels) else f"L{i+1}", "ordinal": i + 1,
                    "start": eps[i], "end": eps[i+1]})
    return out


def _scenario_endpoint_points(s: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return unique chronological endpoints with their scenario-local labels.

    The first point is the start of the first wave, followed by every leg end.
    Each point retains its canonical ``price`` and ``timestamp``.
    """
    legs = _wave_map(s)
    if not legs:
        eps = s.get("endpoints") if isinstance(s.get("endpoints"), list) else []
        labels = _wave_labels(s)
        return [dict(ep, label=(labels[i] if i < len(labels) else f"P{i+1}"), ordinal=i + 1)
                for i, ep in enumerate(eps) if isinstance(ep, Mapping)]
    points: list[dict[str, Any]] = []
    first = legs[0].get("start") if isinstance(legs[0].get("start"), Mapping) else None
    if first:
        points.append({**dict(first), "label": "START", "ordinal": 0})
    for i, leg in enumerate(legs, 1):
        end = leg.get("end") if isinstance(leg.get("end"), Mapping) else None
        if end:
            points.append({**dict(end), "label": str(leg.get("label") or f"L{i}"), "ordinal": i})
    return points


def _endpoint_time_text(point: Mapping[str, Any]) -> str:
    return str(point.get("timestamp") or point.get("date") or point.get("time") or "TIME_UNAVAILABLE")


def _endpoint_price_text(point: Mapping[str, Any]) -> str:
    p = _num(point.get("price") if point.get("price") is not None else point.get("value"))
    return f"{p:,.2f}" if p is not None else "PRICE_UNAVAILABLE"


_FAMILY_CODE = {"IMPULSE":"I","ZIGZAG":"Z","FLAT":"F","TRIANGLE":"T","DIAMETRIC":"D","COMBINATION":"C","DOUBLE_COMBINATION":"C","TRIPLE_COMBINATION":"C","UNRESOLVED":"U"}
_TF_CODE = {"1M":"M","1W":"W","1D":"D","3H":"3","1H":"H"}

def _status_code(s: Mapping[str, Any]) -> str:
    cls = str(s.get("classification") or "").upper()
    lc = str(s.get("lifecycle") or "").upper()
    cert = str(s.get("certification_status") or "").upper()
    if "REJECT" in cls or lc.startswith(("REJECT", "FAILED")) or cert.startswith(("REJECT", "FAILED")):
        return "R"
    if "BLOCK" in cls or lc.startswith("BLOCK") or cert.startswith("BLOCK"):
        return "B"
    if lc.startswith(("APPROVED", "CONFIRMED", "CERTIFIED", "LOCKED")) or cert.startswith(("APPROVED", "CONFIRMED", "CERTIFIED", "LOCKED")):
        return "A"
    return "P"


def _compact_wave_code(s: Mapping[str, Any]) -> str:
    fam = str(s.get("pattern_family") or "UNRESOLVED").upper()
    labels = _wave_labels(s)
    n = max(1, len(labels))
    if fam == "IMPULSE": return "12345"[:min(5, n)]
    if fam in {"ZIGZAG", "FLAT"}: return "ABC"[:min(3, n)]
    if fam == "TRIANGLE": return "ABCDE"[:min(5, n)]
    if fam == "DIAMETRIC": return "ABCDEFG"[:min(7, n)]
    if fam in {"COMBINATION", "DOUBLE_COMBINATION", "TRIPLE_COMBINATION"}:
        return ("WXYXZ" if n >= 5 else "WXY")[:n]
    raw = "".join(re.sub(r"[^A-Za-z0-9]", "", str(x)) for x in labels).upper()
    return (raw or "L")[:8]


def _compact_scenario_token(s: Mapping[str, Any], index: int) -> str:
    return f"{format(index,'x')}{_status_code(s)}{_FAMILY_CODE.get(str(s.get('pattern_family') or '').upper(),'U')}{_TF_CODE.get(str(s.get('timeframe') or '').upper(),'?')}{_compact_wave_code(s)}"


def _base36(n: int) -> str:
    chars="0123456789abcdefghijklmnopqrstuvwxyz"
    if n<0: return "-"+_base36(-n)
    if n==0: return "0"
    out=[]
    while n:
        n,r=divmod(n,36); out.append(chars[r])
    return "".join(reversed(out))


def _index_ranges(indices: list[int]) -> str:
    if not indices: return ""
    vals=sorted(set(indices)); runs=[]; a=b=vals[0]
    for x in vals[1:]:
        if x==b+1: b=x
        else: runs.append(f"{_base36(a)}-{_base36(b)}" if a!=b else _base36(a)); a=b=x
    runs.append(f"{_base36(a)}-{_base36(b)}" if a!=b else _base36(a))
    return ",".join(runs)


def _scenario_registry_hash(scenarios: list[Mapping[str,Any]]) -> str:
    raw=json.dumps(scenarios,ensure_ascii=False,sort_keys=True,default=str,separators=(",",":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _scenario_groups(scenarios: list[Mapping[str,Any]]) -> list[dict[str,Any]]:
    groups={}
    for i,s in enumerate(scenarios,1):
        sig=(
            _status_code(s),
            _FAMILY_CODE.get(str(s.get("pattern_family") or "").upper(),"U"),
            _TF_CODE.get(str(s.get("timeframe") or "").upper(),"?"),
            _compact_wave_code(s),
        )
        groups.setdefault(sig,[]).append(i)
    out=[]
    for sig,ids in sorted(groups.items(),key=lambda kv:(kv[0],kv[1][0])):
        st,fam,tf,wave=sig
        out.append({"sig":st+fam+tf+wave,"ids":_index_ranges(ids),"n":len(ids)})
    return out


def _scenario_endpoint_prices(s: Mapping[str, Any]) -> list[float]:
    """Return canonical scenario endpoint prices in chronological wave order."""
    legs = _wave_map(s)
    values: list[float] = []
    if legs:
        first = legs[0].get("start") if isinstance(legs[0].get("start"), Mapping) else {}
        p = _num(first.get("price"))
        if p is not None:
            values.append(round(p, 4))
        for leg in legs:
            end = leg.get("end") if isinstance(leg.get("end"), Mapping) else {}
            p = _num(end.get("price"))
            if p is not None:
                values.append(round(p, 4))
        if values:
            return values
    eps = s.get("endpoints") if isinstance(s.get("endpoints"), list) else []
    for ep in eps:
        if isinstance(ep, Mapping):
            p = _num(ep.get("price") if ep.get("price") is not None else ep.get("value"))
            if p is not None:
                values.append(round(p, 4))
    return values


def _top_scenarios(scenarios: list[Mapping[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """Select only the highest-ranked scenarios for compact ChatGPT transfer."""
    indexed = list(enumerate(scenarios, 1))
    indexed.sort(key=lambda pair: (_num(pair[1].get("rank")) if _num(pair[1].get("rank")) is not None else 10**9, pair[0]))
    return [dict(s) for _, s in indexed[:limit]]


def _compact_scenario_record(s: Mapping[str, Any], index: int) -> dict[str, Any]:
    family = str(s.get("pattern_family") or "U").upper()
    tf = str(s.get("timeframe") or "?")
    labels = _wave_labels(s)
    prices = _scenario_endpoint_prices(s)
    return {
        "i": str(s.get("id") or s.get("scenario_id") or f"S{index}")[:12],
        "r": int(_num(s.get("rank")) or index),
        "c": _status_code(s),
        "f": _FAMILY_CODE.get(family, "U"),
        "t": _TF_CODE.get(tf, "?"),
        "w": labels[:8],
        "p": prices[:9],
    }


def build_chatgpt_compact(lock: Mapping[str, Any]) -> str:
    """Produce a deterministic <=999-character ChatGPT handoff containing top 3 scenarios."""
    inst = lock.get("instrument") or {}
    validation = lock.get("validation") or {}
    identity = lock.get("structural_identity") or {}
    current = lock.get("current_wave") or {}
    scenarios = _scenarios(lock)
    selected = _top_scenarios(scenarios, 3)

    cert = "A" if validation.get("final_structural_lock_permitted") else ("B" if "BLOCK" in str(validation.get("structural_certification") or "").upper() else "P")
    registry_hash = _scenario_registry_hash(scenarios)[:8]
    base = {
        "v": 4,
        "s": str(inst.get("symbol") or "")[:20],
        "c": cert,
        "i": str(identity.get("identity") or identity.get("pattern_family") or "U")[:16],
        "w": str(current.get("label") or "U")[:8],
        "n": len(selected),
        "a": len(scenarios),
        "h": registry_hash,
        "x": [_compact_scenario_record(sc, i) for i, sc in enumerate(selected, 1)],
    }

    projections = [
        base,
        {**base, "h": None},
        {**base, "h": None, "w": None},
        {**base, "h": None, "w": None, "i": None},
        {"v": 4, "s": base["s"], "c": cert, "n": len(selected), "a": len(scenarios),
         "x": [{k: r[k] for k in ("i", "r", "c", "f", "t", "p")} for r in base["x"]]},
        {"v": 4, "s": base["s"], "c": cert,
         "x": [{"i": r["i"], "r": r["r"], "c": r["c"], "f": r["f"], "t": r["t"], "p": r["p"]} for r in base["x"]]},
    ]
    for candidate in projections:
        candidate = {k: v for k, v in candidate.items() if v is not None}
        text = json.dumps(candidate, ensure_ascii=False, separators=(",", ":"))
        if len(text) <= MAX_CHATGPT_CHARS:
            return text

    # Absolute final bounded form: the canonical top-3 IDs are retained only in a
    # compact 12-character representation; endpoint prices remain the payload's key
    # quantitative evidence. This branch is deliberately impossible to exceed 999
    # under normal JSON number/string limits enforced above.
    minimal = {
        "v": 4,
        "x": [
            {"i": r["i"], "r": r["r"], "f": r["f"], "t": r["t"], "p": r["p"][:9]}
            for r in base["x"]
        ],
    }
    text = json.dumps(minimal, ensure_ascii=False, separators=(",", ":"))
    if len(text) > MAX_CHATGPT_CHARS:
        # Keep top-3 identity/rank/family/timeframe and a bounded first six endpoints.
        minimal["x"] = [
            {"i": r["i"][:8], "r": r["r"], "f": r["f"], "t": r["t"], "p": r["p"][:6]}
            for r in base["x"]
        ]
        text = json.dumps(minimal, ensure_ascii=False, separators=(",", ":"))
    if len(text) > MAX_CHATGPT_CHARS:
        # This is a defensive assertion, not a normal runtime path.
        raise RuntimeError(f"CHATGPT_COMPACT_INTERNAL_BOUND_FAILURE:{len(text)}>{MAX_CHATGPT_CHARS}")
    return text


def _display_price(value: Any, decimals: int = 2) -> str:
    """Presentation-only numeric normalization; preserve internal precision."""
    try:
        n = float(value)
        if not math.isfinite(n):
            return "UNAVAILABLE"
        return f"{n:,.{max(0, min(8, int(decimals)))}f}"
    except Exception:
        return "UNAVAILABLE" if value is None else str(value)


def _display_range(value: Any) -> str:
    if not isinstance(value, Mapping):
        return "UNAVAILABLE"
    return f"{_display_price(value.get('low'))}–{_display_price(value.get('high'))}"


def _target_direction_gate(anchor: Any, direction: Any, target: Any) -> dict[str, Any]:
    """Validate that a target range lies in the declared direction from its stated anchor."""
    a = _num(anchor)
    lo = _num(target.get("low")) if isinstance(target, Mapping) else None
    hi = _num(target.get("high")) if isinstance(target, Mapping) else None
    d = str(direction or "").upper()
    if a is None or lo is None or hi is None or d not in {"UP", "DOWN"}:
        return {"status": "UNTESTABLE", "reason": "ANCHOR_DIRECTION_OR_TARGET_MISSING", "anchor": a, "direction": d}
    if lo > hi:
        return {"status": "FAIL", "reason": "TARGET_RANGE_LOW_EXCEEDS_HIGH", "anchor": a, "direction": d}
    valid = hi < a if d == "DOWN" else lo > a
    return {"status": "PASS" if valid else "FAIL",
            "reason": "TARGET_DIRECTION_CONSISTENT_WITH_ANCHOR" if valid else "BLOCKED_TARGET_DIRECTION_CONFLICT",
            "anchor": a, "direction": d, "target_low": lo, "target_high": hi}


def _report_section(title: str, body: str) -> str:
    return f"\n## {title}\n\n{body.strip()}\n"


def _ch7_mapping_summary(value: Any) -> dict[str, Any]:
    """Return a bounded, presentation-only Chapter 7 candidate summary."""
    if not isinstance(value, Mapping):
        return {}
    return {
        "candidate_id": value.get("candidate_id"),
        "input_index": value.get("input_index"),
        "status": value.get("status", "UNKNOWN"),
        "candidate_binding_status": value.get("candidate_binding_status", "UNKNOWN"),
        "candidate_identity_binding": value.get("candidate_identity_binding") if isinstance(value.get("candidate_identity_binding"), Mapping) else {},
        "chapter6_evidence_binding": value.get("chapter6_evidence_binding") if isinstance(value.get("chapter6_evidence_binding"), Mapping) else {},
        "source_compaction_mapping": value.get("source_compaction_mapping") if isinstance(value.get("source_compaction_mapping"), Mapping) else {},
        "complexity_derivation": value.get("complexity_derivation") if isinstance(value.get("complexity_derivation"), Mapping) else {},
        "same_degree_assessment": value.get("same_degree_assessment") if isinstance(value.get("same_degree_assessment"), Mapping) else {},
        "compacted_degree_derivation": value.get("compacted_degree_derivation") if isinstance(value.get("compacted_degree_derivation"), Mapping) else {},
        "rules": [dict(row) for row in (value.get("rules") or []) if isinstance(row, Mapping)],
        "hard_blockers": list(value.get("hard_blockers") or []),
        "schema_errors": list(value.get("schema_errors") or []),
        "input_type": value.get("input_type"),
        "input_record_sha256": value.get("input_record_sha256"),
        "record_disposition": value.get("record_disposition"),
        "duplicate_candidate_id": bool(value.get("duplicate_candidate_id", False)),
    }


def _project_ch7_post_compaction(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    rows = value.get("candidates") if isinstance(value.get("candidates"), list) else []
    projected = []
    for row in rows:
        if not isinstance(row, Mapping):
            projected.append({"status": "FAILED_VALIDATION", "record_disposition": "MALFORMED_REASSESSMENT_ROW"})
            continue
        stages = [
            {"stage": stage.get("stage", "UNKNOWN"), "status": stage.get("status", "UNKNOWN"),
             "candidate_count": stage.get("candidate_count"), "hard_blocker_count": stage.get("hard_blocker_count"),
             "hold_count": stage.get("hold_count")}
            for stage in (row.get("stages") or []) if isinstance(stage, Mapping)
        ]
        ch4 = row.get("ch4_reentry") if isinstance(row.get("ch4_reentry"), Mapping) else {}
        derived_ch3 = row.get("derived_ch3") if isinstance(row.get("derived_ch3"), Mapping) else {}
        projected.append({
            "parent_input_index": row.get("parent_input_index"),
            "parent_candidate_id": row.get("parent_candidate_id"),
            "status": row.get("status", "UNKNOWN"),
            "stages": stages,
            "hard_blockers": list(row.get("hard_blockers") or []),
            "holds": list(row.get("holds") or []),
            "derived_wave_ids": list(row.get("derived_wave_ids") or []),
            "derived_wave_ledger_sha256_preexecution": row.get("derived_wave_ledger_sha256_preexecution"),
            "actual_ch3_status": derived_ch3.get("status", "NOT_RECORDED"),
            "actual_ch3_wave_ledger_sha256": derived_ch3.get("chapter5_source_wave_ledger_sha256"),
            "ch4_reentry_status": ch4.get("status", "NOT_RECORDED"),
            "ch4_reentry_candidate_count": ch4.get("candidate_count", 0),
            "parent_wave_ledger_unchanged": row.get("parent_ledger_mutated") is False,
            "parent_ch4_result_replaced": row.get("parent_ch4_result_replaced"),
            "parent_ch6_receipt_reused": row.get("parent_ch6_receipt_reused"),
            "fresh_ch5_replay_required": row.get("fresh_ch5_replay_required"),
            "fresh_ch6_receipt_required": row.get("fresh_ch6_receipt_required"),
            "canonical_selection": row.get("canonical_selection", "NONE"),
            "structural_mutation_allowed": row.get("structural_mutation_allowed", False),
        })
    return {
        "engine": value.get("engine", "UNKNOWN"),
        "status": value.get("status", "UNKNOWN"),
        "candidate_count": value.get("candidate_count", len(projected)),
        "candidates": projected,
        "hard_blockers": list(value.get("hard_blockers") or []),
        "holds": list(value.get("holds") or []),
        "canonical_selection": value.get("canonical_selection", "NONE"),
        "structural_mutation_allowed": value.get("structural_mutation_allowed", False),
        "final_lock_permitted": value.get("final_lock_permitted", False),
    }


def project_chapter7_evidence(ch7: Any, *, full_evidence_artifact: str = "CH7_CONCLUSIONS.json",
                              full_evidence_sha256: str | None = None) -> dict[str, Any]:
    """Build a bounded report projection while preserving every candidate branch.

    The original CH7 result remains separately persisted as CH7_CONCLUSIONS.json.
    This projection removes large input snapshots but retains branch order, hashes,
    rule statuses, identity bindings, complexity/Degree evidence and reassessment.
    It is a renderer input only and carries no gating or mutation authority.
    """
    if not isinstance(ch7, Mapping):
        return {
            "schema": "CH7_USER_REPORT_EVIDENCE_V1", "status": "NOT_AVAILABLE",
            "candidate_count": 0, "candidates": [], "hard_blockers": ["CH7_RESULT_NOT_A_MAPPING"],
            "authority": {"gating_role": "NON_GATING_DIAGNOSTIC", "final_lock_permitted": False,
                          "final_lock_grant_authority": False, "final_lock_veto_authority": False,
                          "canonical_selection": "NONE", "structural_mutation_allowed": False},
            "full_evidence_artifact": full_evidence_artifact,
            "full_evidence_sha256": full_evidence_sha256,
        }
    raw_candidates = ch7.get("candidates") if isinstance(ch7.get("candidates"), list) else None
    if raw_candidates is None and ch7.get("candidate_id") is not None:
        raw_candidates = [ch7]
    raw_candidates = raw_candidates or []
    projected_candidates = [_ch7_mapping_summary(row) for row in raw_candidates]
    if not projected_candidates and ch7.get("candidate_count"):
        # Count-only legacy summaries remain summaries; do not invent per-candidate rows.
        projected_candidates = []
    counts = ch7.get("candidate_status_counts") if isinstance(ch7.get("candidate_status_counts"), Mapping) else {}
    authority = {
        "gating_role": "NON_GATING_DIAGNOSTIC",
        "certification_authority": "NONE",
        "final_lock_permitted": False,
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "canonical_selection": "NONE",
        "structural_mutation_allowed": False,
    }
    return {
        "schema": "CH7_USER_REPORT_EVIDENCE_V1",
        "engine": ch7.get("engine", "UNKNOWN"),
        "status": ch7.get("status", "UNKNOWN"),
        "candidate_count": ch7.get("candidate_count", len(raw_candidates)),
        "summary_only": bool(ch7.get("summary_only", (not raw_candidates and int(ch7.get("candidate_count", 0) or 0) > 0))),
        "input_record_count": ch7.get("input_record_count", ch7.get("candidate_count", len(raw_candidates))),
        "preserved_record_count": ch7.get("preserved_record_count", len(projected_candidates)),
        "evaluated_candidate_count": ch7.get("evaluated_candidate_count", len(projected_candidates)),
        "rejected_candidate_count": ch7.get("rejected_candidate_count", len(ch7.get("rejected_candidates") or [])),
        "malformed_record_count": ch7.get("malformed_record_count", len(ch7.get("malformed_records") or [])),
        "failed_candidate_count": ch7.get("failed_candidate_count", len(ch7.get("failed_candidates") or [])),
        "candidate_status_counts": dict(counts),
        "candidate_branch_order": [dict(row) for row in (ch7.get("candidate_branch_order") or []) if isinstance(row, Mapping)],
        "candidate_id_collisions": ch7.get("candidate_id_collisions") if isinstance(ch7.get("candidate_id_collisions"), Mapping) else {},
        "candidates": projected_candidates,
        "failed_candidates": [_ch7_mapping_summary(row) for row in (ch7.get("failed_candidates") or []) if isinstance(row, Mapping)],
        "rejected_candidates": [dict(row) for row in (ch7.get("rejected_candidates") or []) if isinstance(row, Mapping)],
        "malformed_records": [dict(row) for row in (ch7.get("malformed_records") or []) if isinstance(row, Mapping)],
        "candidate_binding_summary": dict(ch7.get("candidate_binding_summary") or {}) if isinstance(ch7.get("candidate_binding_summary"), Mapping) else {},
        "post_compaction_reassessments": _project_ch7_post_compaction(ch7.get("post_compaction_reassessments")),
        "hard_blockers": list(ch7.get("hard_blockers") or []),
        "holds": list(ch7.get("holds") or []),
        "input_order_preserved": ch7.get("input_order_preserved", True),
        "all_input_records_preserved": ch7.get("all_input_records_preserved", len(projected_candidates) == len(raw_candidates)),
        "authority": authority,
        "provider_authentication": ch7.get("provider_authentication", "NOT_PERFORMED"),
        "full_evidence_artifact": full_evidence_artifact,
        "full_evidence_sha256": full_evidence_sha256,
    }


def _report_deep(value: Any, path: str) -> Any:
    current = value
    for key in path.split("."):
        if not isinstance(current, Mapping) or key not in current:
            return None
        current = current[key]
    return current


def _chapter7_evidence_from_lock(lock: Mapping[str, Any]) -> dict[str, Any] | None:
    """Resolve Chapter 7 evidence from supported locked/full-stack payload locations."""
    paths = (
        "chapter7_evidence", "chapter7_conclusions", "CH7_CONCLUSIONS",
        "families.chapter7_conclusions", "families.CH7_CONCLUSIONS",
        "fullstack_runtime.families.chapter7_conclusions",
        "runtime.families.chapter7_conclusions",
        "chapters.CH7_CONCLUSIONS", "chapter_evidence.CH7_CONCLUSIONS",
    )
    for path in paths:
        value = _report_deep(lock, path)
        if isinstance(value, Mapping):
            if value.get("schema") == "CH7_USER_REPORT_EVIDENCE_V1":
                return dict(value)
            if value.get("status") is not None or value.get("candidates") is not None or value.get("candidate_id") is not None:
                return project_chapter7_evidence(value)
    # A minimal non-gating summary is still useful, but explicitly lacks detail.
    summary = _report_deep(lock, "non_gating_chapter_evidence.CH7_CONCLUSIONS")
    if isinstance(summary, Mapping):
        return {
            "schema": "CH7_USER_REPORT_EVIDENCE_V1", "engine": "SUMMARY_ONLY",
            "status": summary.get("status", "UNKNOWN"),
            "candidate_count": summary.get("candidate_count", 0),
            "input_record_count": summary.get("candidate_count", 0),
            "preserved_record_count": 0, "evaluated_candidate_count": 0,
            "rejected_candidate_count": 0, "malformed_record_count": 0,
            "failed_candidate_count": 0, "candidate_status_counts": {}, "candidates": [],
            "failed_candidates": [], "rejected_candidates": [], "malformed_records": [],
            "candidate_binding_summary": {}, "post_compaction_reassessments": {},
            "hard_blockers": list(summary.get("hard_blockers") or []), "holds": [],
            "input_order_preserved": None, "all_input_records_preserved": None,
            "authority": {"gating_role": "NON_GATING_DIAGNOSTIC", "certification_authority": "NONE",
                          "final_lock_permitted": False, "final_lock_grant_authority": False,
                          "final_lock_veto_authority": False, "canonical_selection": "NONE",
                          "structural_mutation_allowed": False},
            "provider_authentication": "NOT_PERFORMED", "full_evidence_artifact": None,
            "summary_only": True,
        }
    return None


def _chapter8_evidence_from_lock(lock: Mapping[str, Any]) -> dict[str, Any] | None:
    """Resolve the complete Chapter 8 diagnostic aggregate without reconstruction."""
    paths = (
        "chapter8_evidence", "chapter8_complex_construction", "CH8_COMPLEX_CONSTRUCTION",
        "families.chapter8_complex_construction", "families.CH8_COMPLEX_CONSTRUCTION",
        "fullstack_runtime.families.chapter8_complex_construction",
        "runtime.families.chapter8_complex_construction",
        "chapters.CH8_COMPLEX_CONSTRUCTION", "chapter_evidence.CH8_COMPLEX_CONSTRUCTION",
    )
    for path in paths:
        value = _report_deep(lock, path)
        if isinstance(value, Mapping):
            return dict(value)
    return None


def _chapter9_evidence_from_lock(lock: Mapping[str, Any]) -> dict[str, Any] | None:
    """Resolve the complete Chapter 9 candidate/rule ledger without reconstruction."""
    paths = (
        "chapter9_evidence", "chapter9_basic_neely_extensions", "CH9_BASIC_NEELY_EXTENSIONS",
        "families.chapter9_basic_neely_extensions", "families.CH9_BASIC_NEELY_EXTENSIONS",
        "fullstack_runtime.families.chapter9_basic_neely_extensions",
        "runtime.families.chapter9_basic_neely_extensions",
        "chapters.CH9_BASIC_NEELY_EXTENSIONS", "chapter_evidence.CH9_BASIC_NEELY_EXTENSIONS",
    )
    for path in paths:
        value = _report_deep(lock, path)
        if isinstance(value, Mapping):
            return dict(value)
    return None


def _ch9_report_safe_value(value: Any, *, depth: int = 0, max_items: int = 32, max_string: int = 1800) -> Any:
    """Bound and normalize arbitrary rule evidence for a deterministic report artifact.

    This is a presentation snapshot only. It never authenticates or repairs the
    underlying evidence and marks every truncation explicitly.
    """
    if depth > 7:
        return {"__report_limit__": "MAX_DEPTH", "python_type": type(value).__name__}
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__nonfinite_float__": repr(value)}
    if isinstance(value, str):
        if len(value) <= max_string:
            return value
        return value[:max_string] + f"…[TRUNCATED; original_chars={len(value)}]"
    if isinstance(value, Mapping):
        output = {}
        items = list(value.items())
        for key, child in items[:max_items]:
            safe_key = str(key)
            output[safe_key] = _ch9_report_safe_value(child, depth=depth + 1, max_items=max_items, max_string=max_string)
        if len(items) > max_items:
            output["__report_truncated_items__"] = len(items) - max_items
        return output
    if isinstance(value, (list, tuple, set, frozenset)):
        # Preserve sequence order; canonicalize unordered containers before
        # serialization so repeated exports of the same evidence are stable.
        items = list(value) if isinstance(value, (list, tuple)) else sorted(value, key=lambda item: (type(item).__qualname__, repr(item)))
        output = [_ch9_report_safe_value(child, depth=depth + 1, max_items=max_items, max_string=max_string) for child in items[:max_items]]
        if len(items) > max_items:
            output.append({"__report_truncated_items__": len(items) - max_items})
        return output
    return {"__opaque_report_value__": type(value).__name__, "repr": str(value)[:max_string]}


def _chapter9_rule_level_report_payload(evidence: Mapping[str, Any] | None) -> dict[str, Any]:
    """Create a row-complete, source-linked CH9 rule report without inventing rows."""
    if not isinstance(evidence, Mapping):
        return {
            "schema": "CH9_RULE_LEVEL_REPORT_1_0",
            "report_status": "NOT_ATTACHED",
            "evidence_attached": False,
            "expected_rule_count": None,
            "reported_rule_row_count": 0,
            "missing_rule_row_count": None,
            "candidates": [],
            "authority": {
                "final_lock_permitted": False,
                "final_lock_grant_authority": False,
                "final_lock_veto_authority": False,
                "certification_authority": "NONE",
                "structural_mutation_allowed": False,
            },
            "no_synthetic_rule_rows": True,
        }

    candidates = evidence.get("candidates") if isinstance(evidence.get("candidates"), list) else []
    registered = evidence.get("registered_rule_ids") if isinstance(evidence.get("registered_rule_ids"), list) else []
    if not registered:
        for candidate in candidates:
            if isinstance(candidate, Mapping) and isinstance(candidate.get("registered_rule_ids"), list):
                registered = candidate.get("registered_rule_ids")
                break
    expected_ids = [str(x) for x in registered if isinstance(x, (str, int))]
    expected_set = set(expected_ids)
    candidate_reports = []
    total_rows = 0
    total_missing = 0
    total_duplicates = 0
    total_unexpected = 0
    total_malformed = 0
    total_malformed_candidates = 0
    status_counts = {state: 0 for state in ("PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED")}
    class_counts = {name: 0 for name in ("HARD_RULE", "CONDITIONAL_RULE", "GUIDANCE", "OBSERVATION")}

    for candidate_index, candidate in enumerate(candidates):
        if not isinstance(candidate, Mapping):
            total_malformed_candidates += 1
            if expected_ids:
                total_missing += len(expected_ids)
            candidate_reports.append({
                "input_index": candidate_index,
                "malformed_candidate": _ch9_report_safe_value(candidate),
                "rules": [],
                "reported_rule_row_count": 0,
                "expected_rule_ids": expected_ids,
                "expected_rule_count": len(expected_ids) if expected_ids else None,
                "missing_rule_ids": list(expected_ids),
                "duplicate_rule_ids": [],
                "unexpected_rule_ids": [],
                "malformed_rule_rows": [],
                "rule_row_completeness": "INCOMPLETE_OR_NOT_ASSESSABLE",
                "rule_row_status": "MALFORMED_CANDIDATE",
            })
            continue
        rows = candidate.get("rules") if isinstance(candidate.get("rules"), list) else []
        safe_rows = []
        observed_ids = []
        malformed_rows = []
        for row_index, row in enumerate(rows):
            if not isinstance(row, Mapping):
                malformed_rows.append({"row_index": row_index, "raw_row": _ch9_report_safe_value(row)})
                continue
            safe = _ch9_report_safe_value(row)
            if not isinstance(safe, Mapping):
                malformed_rows.append({"row_index": row_index, "raw_row": safe})
                continue
            safe = dict(safe)
            rid = str(safe.get("rule_id") or "")
            if rid:
                observed_ids.append(rid)
            source = safe.get("source") if isinstance(safe.get("source"), Mapping) else {}
            locator = safe.get("source_locator") if isinstance(safe.get("source_locator"), Mapping) else {}
            # A legacy source object is shown as reported, but is not promoted to
            # a full locator if source-specific attestation fields are absent.
            safe["report_source_locator"] = dict(locator) if locator else dict(source)
            safe["source_locator_completeness"] = (
                "FULL_RULE_LOCATOR" if locator and locator.get("section_id") and locator.get("chapter_relative_pages")
                and locator.get("physical_pdf_pages") and locator.get("footer_folios")
                and locator.get("source_pdf_sha256") and locator.get("primary_source_status")
                and locator.get("figure_evidence_status")
                else "PARTIAL_OR_LEGACY_SOURCE_FIELDS"
            )
            safe_rows.append(safe)
            state = str(safe.get("status") or "UNKNOWN")
            if state in status_counts:
                status_counts[state] += 1
            cls = str(safe.get("rule_class") or safe.get("normative_class") or "")
            if cls in class_counts:
                class_counts[cls] += 1
        row_count = len(safe_rows)
        total_rows += row_count
        duplicates = sorted({rid for rid in observed_ids if observed_ids.count(rid) > 1})
        missing = sorted(expected_set - set(observed_ids)) if expected_set else []
        unexpected = sorted(set(observed_ids) - expected_set) if expected_set else []
        total_missing += len(missing)
        total_duplicates += sum(observed_ids.count(rid) - 1 for rid in duplicates)
        total_unexpected += sum(1 for rid in observed_ids if expected_set and rid not in expected_set)
        total_malformed += len(malformed_rows)
        contract = candidate.get("evidence_contract") if isinstance(candidate.get("evidence_contract"), Mapping) else {}
        identity = candidate.get("candidate_identity") if isinstance(candidate.get("candidate_identity"), Mapping) else {}
        candidate_reports.append({
            "candidate_id": candidate.get("candidate_id"),
            "input_index": candidate.get("input_index", candidate_index),
            "input_record_sha256": candidate.get("record_hash", candidate.get("input_record_sha256")),
            "composite_candidate_identity_sha256": candidate.get("composite_candidate_identity_sha256", identity.get("sha256")),
            "diagnostic_status": candidate.get("diagnostic_status", candidate.get("status", "UNKNOWN")),
            "evidence_contract_status": candidate.get("evidence_contract_status", contract.get("status", "UNRECORDED")),
            "evidence_contract_sha256": contract.get("contract_sha256", contract.get("evidence_input_sha256", contract.get("sha256"))),
            "timeframe": candidate.get("timeframe", contract.get("timeframe")),
            "immutable_cutoff": candidate.get("immutable_cutoff", candidate.get("cutoff", contract.get("immutable_cutoff", contract.get("cutoff")))),
            "expected_rule_ids": expected_ids,
            "expected_rule_count": len(expected_ids) if expected_ids else None,
            "reported_rule_row_count": row_count,
            "missing_rule_ids": missing,
            "duplicate_rule_ids": duplicates,
            "unexpected_rule_ids": unexpected,
            "malformed_rule_rows": malformed_rows,
            "rules": safe_rows,
            "rule_row_completeness": "COMPLETE" if expected_ids and not missing and not duplicates and not malformed_rows and len(observed_ids) == len(expected_ids) else "INCOMPLETE_OR_NOT_ASSESSABLE",
        })

    expected_count = len(expected_ids) if expected_ids else (evidence.get("rule_count") if isinstance(evidence.get("rule_count"), int) else None)
    missing_count = total_missing if expected_ids and candidates else None
    return {
        "schema": "CH9_RULE_LEVEL_REPORT_1_0",
        "report_status": "ATTACHED",
        "evidence_attached": True,
        "engine": evidence.get("engine", "UNKNOWN"),
        "diagnostic_status": evidence.get("diagnostic_status", evidence.get("status", "UNKNOWN")),
        "evidence_contract_status": evidence.get("evidence_contract_status", "UNRECORDED"),
        "authorization_status": evidence.get("authorization_status", "UNRECORDED"),
        "source_pdf_sha256": (evidence.get("source") or {}).get("source_sha256") if isinstance(evidence.get("source"), Mapping) else None,
        "source_crosswalk_sha256": (evidence.get("source") or {}).get("source_crosswalk_sha256") if isinstance(evidence.get("source"), Mapping) else None,
        "expected_rule_count": expected_count,
        "reported_rule_row_count": total_rows,
        "missing_rule_row_count": missing_count,
        "duplicate_rule_row_count": total_duplicates,
        "unexpected_rule_row_count": total_unexpected,
        "malformed_rule_row_count": total_malformed,
        "malformed_candidate_count": total_malformed_candidates,
        "rule_status_counts": {k: v for k, v in status_counts.items() if v or k in (evidence.get("rule_status_counts") or {})},
        "rule_class_counts": class_counts,
        "rule_class_summary": _ch9_report_safe_value(evidence.get("rule_class_summary", {})) if isinstance(evidence.get("rule_class_summary"), Mapping) else {},
        "candidates": candidate_reports,
        "authority": {
            "final_lock_permitted": False,
            "final_lock_grant_authority": False,
            "final_lock_veto_authority": False,
            "certification_authority": "NONE",
            "structural_mutation_allowed": False,
        },
        "no_synthetic_rule_rows": True,
        "report_snapshot_policy": "BOUNDED_JSON_SAFE_PRESENTATION_SNAPSHOT; TRUNCATION_MARKED; DOES_NOT_AUTHENTICATE_OR_REPAIR_EVIDENCE",
    }


def _ch9_report_inline(value: Any, *, limit: int = 3200) -> str:
    safe = _ch9_report_safe_value(value)
    try:
        rendered = json.dumps(safe, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    except Exception as exc:
        rendered = json.dumps({"report_serialization_error": type(exc).__name__}, sort_keys=True)
    rendered = rendered.replace("`", "\\u0060").replace("\r", " ").replace("\n", " ")
    if len(rendered) > limit:
        rendered = rendered[:limit] + f"…[REPORT_TRUNCATED; chars={len(rendered)}]"
    return rendered


def _format_chapter9_report(evidence: Mapping[str, Any] | None) -> str:
    if not isinstance(evidence, Mapping):
        return (
            "Chapter 9 rule evidence was not attached to this locked report payload. "
            "The renderer does not infer applicability, rule outcomes or evidence provenance.\n\n"
            "**Authority:** active required finalization gate · no final-lock grant/veto authority · certification `NONE`."
        )

    payload = _chapter9_rule_level_report_payload(evidence)
    candidates = payload.get("candidates") if isinstance(payload.get("candidates"), list) else []
    status_counts = payload.get("rule_status_counts") if isinstance(payload.get("rule_status_counts"), Mapping) else {}
    class_counts = payload.get("rule_class_counts") if isinstance(payload.get("rule_class_counts"), Mapping) else {}
    class_summary = payload.get("rule_class_summary") if isinstance(payload.get("rule_class_summary"), Mapping) else {}
    lines = [
        f"**Report schema:** `{payload.get('schema')}` · engine `{payload.get('engine', 'UNKNOWN')}` · report `{payload.get('report_status')}`.",
        f"**CH9 state:** diagnostic `{payload.get('diagnostic_status', 'UNKNOWN')}` · evidence contract `{payload.get('evidence_contract_status', 'UNRECORDED')}` · authorization `{payload.get('authorization_status', 'UNRECORDED')}`.",
        f"**Rule coverage:** expected `{payload.get('expected_rule_count', 'NOT_RECORDED')}` · reported rows `{payload.get('reported_rule_row_count', 0)}` · missing `{payload.get('missing_rule_row_count', 'NOT_ASSESSABLE')}` · duplicate rows `{payload.get('duplicate_rule_row_count', 0)}` · unregistered rows `{payload.get('unexpected_rule_row_count', 0)}` · malformed rows `{payload.get('malformed_rule_row_count', 0)}` · malformed candidates `{payload.get('malformed_candidate_count', 0)}` · no synthetic outcomes `{payload.get('no_synthetic_rule_rows', True)}`.",
        f"**Source identity:** PDF SHA-256 `{payload.get('source_pdf_sha256') or 'NOT_RECORDED'}` · crosswalk SHA-256 `{payload.get('source_crosswalk_sha256') or 'NOT_RECORDED'}`.",
        "**Rule status counts:** " + (" · ".join(f"`{state}` {count}" for state, count in status_counts.items()) or "no rule status counts attached") + ".",
        "**Rule class counts:** " + (" · ".join(f"`{rule_class}` {count}" for rule_class, count in class_counts.items()) or "no class counts attached") + ".",
    ]
    if class_summary:
        lines.append("**Rule class gate summary:**")
        for rule_class in ("HARD_RULE", "CONDITIONAL_RULE", "GUIDANCE", "OBSERVATION"):
            item = class_summary.get(rule_class) if isinstance(class_summary.get(rule_class), Mapping) else {}
            per_status = item.get("status_counts") if isinstance(item.get("status_counts"), Mapping) else {}
            status_text = ", ".join(f"{state}={count}" for state, count in per_status.items())
            lines.append(f"- `{rule_class}` · rows `{item.get('row_count', 0)}` · gate effect `{item.get('gate_effect', 'NOT_RECORDED')}` · {status_text or 'status counts not attached'}.")
    if not candidates:
        lines.append("**Rule detail:** no candidate-level rows were attached; no synthetic rule outcomes are produced.")

    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            lines.append("- Malformed candidate retained; detailed rule rows unavailable.")
            continue
        cid = candidate.get("candidate_id") or "UNASSIGNED"
        idx = candidate.get("input_index", "UNKNOWN")
        lines.extend([
            "",
            f"## Candidate `{str(cid).replace('`', '\\u0060')}` · input `{idx}`",
            f"**Candidate status:** `{candidate.get('diagnostic_status', 'UNKNOWN')}` · record SHA-256 `{candidate.get('input_record_sha256') or 'NOT_RECORDED'}` · composite identity SHA-256 `{candidate.get('composite_candidate_identity_sha256') or 'NOT_RECORDED'}`.",
            f"**Evidence binding:** `{candidate.get('evidence_contract_status', 'UNRECORDED')}` · contract SHA-256 `{candidate.get('evidence_contract_sha256') or 'NOT_RECORDED'}` · timeframe `{candidate.get('timeframe') or 'NOT_RECORDED'}` · immutable cutoff `{candidate.get('immutable_cutoff') or 'NOT_RECORDED'}`.",
            f"**Rule-row reconciliation:** expected `{candidate.get('expected_rule_count', 'NOT_RECORDED')}` · reported `{candidate.get('reported_rule_row_count', 0)}` · `{candidate.get('rule_row_completeness')}`.",
        ])
        missing = candidate.get("missing_rule_ids") if isinstance(candidate.get("missing_rule_ids"), list) else []
        duplicates = candidate.get("duplicate_rule_ids") if isinstance(candidate.get("duplicate_rule_ids"), list) else []
        if missing:
            lines.append("**Missing registered rule IDs (no outcomes synthesized):** " + ", ".join(f"`{x}`" for x in missing) + ".")
        if duplicates:
            lines.append("**Duplicate rule IDs retained:** " + ", ".join(f"`{x}`" for x in duplicates) + ".")
        unexpected = candidate.get("unexpected_rule_ids") if isinstance(candidate.get("unexpected_rule_ids"), list) else []
        if unexpected:
            lines.append("**Unregistered rule IDs retained:** " + ", ".join(f"`{x}`" for x in unexpected) + ".")
        malformed = candidate.get("malformed_rule_rows") if isinstance(candidate.get("malformed_rule_rows"), list) else []
        if malformed:
            lines.append(f"**Malformed rule rows retained:** `{len(malformed)}`; see machine-readable report JSON.")

        for rule in candidate.get("rules", []):
            if not isinstance(rule, Mapping):
                continue
            rid = str(rule.get("rule_id") or "UNKNOWN")
            source = rule.get("report_source_locator") if isinstance(rule.get("report_source_locator"), Mapping) else {}
            lines.extend([
                "",
                f"### `{rid}` — **{rule.get('status', 'UNKNOWN')}**",
                f"- **Classification:** `{rule.get('rule_class', rule.get('normative_class', 'UNCLASSIFIED'))}` · severity `{rule.get('severity', 'NOT_RECORDED')}` · modality `{rule.get('source_modality', 'NOT_RECORDED')}` · gate effect `{rule.get('gate_effect', 'NOT_RECORDED')}`.",
                f"- **Applicability:** `{rule.get('applicability', 'UNKNOWN')}` · trigger: {rule.get('applicability_trigger') or 'NOT_RECORDED'}.",
                f"- **Source statement:** {rule.get('normative_statement') or 'NOT_RECORDED'}",
                f"- **Outcome:** `{rule.get('status', 'UNKNOWN')}` — {rule.get('status_definition') or 'Status definition not attached.'}",
                f"- **Reason:** `{rule.get('status_reason_code', 'NOT_RECORDED')}` — {rule.get('detail') or 'No rule-specific rationale attached.'}",
                f"- **source page locator:** section `{source.get('section_id', 'NOT_RECORDED')}` · Chapter-relative page(s) `{source.get('chapter_relative_pages', rule.get('source', {}).get('chapter_relative_pages', 'NOT_RECORDED') if isinstance(rule.get('source'), Mapping) else 'NOT_RECORDED')}` · physical PDF page(s) `{source.get('physical_pdf_pages', 'NOT_RECORDED')}` · printed footer folio(s) `{source.get('footer_folios', 'NOT_RECORDED')}` · figures `{source.get('figure_references', [])}`.",
                f"- **Source verification:** primary `{source.get('primary_source_status', 'NOT_RECORDED')}` · basis `{source.get('primary_source_evidence', 'NOT_RECORDED')}` · figure evidence `{source.get('figure_evidence_status', 'NOT_RECORDED')}` · no-linear-conversion `{source.get('no_linear_coordinate_conversion', 'NOT_RECORDED')}.",
                f"- **Source hashes:** Bible PDF `{source.get('source_pdf_sha256', 'NOT_RECORDED')}` · source locator SHA-256 `{rule.get('source_locator_sha256', 'NOT_RECORDED')}` · crosswalk `{rule.get('source', {}).get('source_crosswalk_sha256', 'NOT_RECORDED') if isinstance(rule.get('source'), Mapping) else 'NOT_RECORDED'}.",
                f"- **Measured evidence / lineage:** `{_ch9_report_inline(rule.get('evidence', []))}`",
                f"- **Source locator completeness:** `{rule.get('source_locator_completeness', 'NOT_RECORDED')}` · workflow step `{rule.get('workflow_step', 'NOT_APPLICABLE_OR_NOT_RECORDED')}` · execution SHA `{rule.get('workflow_execution_sha256', 'NOT_RECORDED')}`.",
            ])
    lines.extend([
        "",
        "**Status contract:** `FAIL` means measured contradiction; `BLOCKED` means prerequisite validation withheld evaluation; `UNTESTABLE` means available evidence/source operational definition is insufficient; `PENDING` means a defined artifact or completion event is awaited; `NOT_APPLICABLE` requires verified absence of the activation condition; `PASS` means an applicable rule was evaluated and satisfied.",
        "**Gate semantics:** only `HARD_RULE` and triggered `CONDITIONAL_RULE` rows affect the normative aggregate. `GUIDANCE` and `OBSERVATION` rows remain visible but are non-gating. A CH9 diagnostic result never grants or vetoes final lock.",
        f"**Authority:** final-lock permitted `{payload.get('authority', {}).get('final_lock_permitted', False)}` · certification `{payload.get('authority', {}).get('certification_authority', 'NONE')}` · structural mutation `{payload.get('authority', {}).get('structural_mutation_allowed', False)}`.",
    ])
    return "\n".join(lines)

def _format_chapter8_report(evidence: Mapping[str, Any] | None) -> str:
    if not isinstance(evidence, Mapping):
        return (
            "Chapter 8 candidate evidence was not attached to this locked report payload. "
            "The renderer does not infer complex-wave rule results or candidate inputs.\n\n"
            "**Authority:** diagnostic-only pending the exact upstream evidence bridge; "
            "final-lock permission remains `False`."
        )
    candidates = evidence.get("candidates") if isinstance(evidence.get("candidates"), list) else []
    malformed = evidence.get("malformed_records") if isinstance(evidence.get("malformed_records"), list) else []
    rejected = evidence.get("rejected_records") if isinstance(evidence.get("rejected_records"), list) else []
    sources = evidence.get("candidate_collection_sources") if isinstance(evidence.get("candidate_collection_sources"), list) else []
    lines = [
        f"**Engine:** `{evidence.get('engine', 'UNKNOWN')}` · diagnostic `{evidence.get('diagnostic_status', evidence.get('status', 'UNKNOWN'))}` · authorization `{evidence.get('authorization_status', 'NOT_RECORDED')}`.",
        f"**Candidate accounting:** input `{evidence.get('input_record_count', evidence.get('candidate_count', len(candidates)))}` · preserved `{evidence.get('preserved_record_count', len(candidates))}` · accepted `{evidence.get('accepted_candidate_count', evidence.get('evaluated_candidate_count', 0))}` · rejected `{evidence.get('rejected_candidate_count', len(rejected))}` · malformed `{evidence.get('malformed_record_count', len(malformed))}`.",
        f"**Accounting invariant:** `{evidence.get('candidate_accounting_status', 'NOT_RECORDED')}` (accounting only, not structural PASS) · unaccounted input indices `{evidence.get('unaccounted_input_indices', [])}`.",
        f"**Preservation invariant:** input order `{evidence.get('input_order_preserved', 'NOT_RECORDED')}` · all records retained `{evidence.get('all_input_records_preserved', 'NOT_RECORDED')}`. Every input index is retained; rejected rows remain in the candidate ledger.",
    ]
    if sources:
        lines.append("**Input sources:** " + " · ".join(
            f"`{row.get('source_field', 'UNKNOWN')}` count `{row.get('input_count', 'UNKNOWN')}` span `[{row.get('input_start_index', '?')},{row.get('input_end_index_exclusive', '?')})`"
            for row in sources if isinstance(row, Mapping)
        ) + ".")
    if candidates:
        lines.append("**Candidate ledger:**")
        for row in candidates[:40]:
            if not isinstance(row, Mapping):
                lines.append("- A non-mapping result row was itself retained by the aggregate.")
                continue
            idx = row.get("input_index", "UNKNOWN")
            cid = row.get("candidate_id") or "UNASSIGNED"
            status = row.get("diagnostic_status", row.get("status", "UNKNOWN"))
            digest = row.get("record_hash", row.get("input_record_sha256", "UNAVAILABLE"))
            if row.get("admission_status") == "REJECTED":
                reason = row.get("rejection_reason") if isinstance(row.get("rejection_reason"), Mapping) else {}
                lines.append(f"- Input `{idx}` · `{cid}` · **REJECTED** · `{reason.get('code', 'REASON_UNAVAILABLE')}` — {reason.get('detail', 'No detail recorded')} · SHA-256 `{digest}` · raw snapshot complete `{row.get('raw_record_snapshot_complete', False)}.")
            else:
                lines.append(f"- Input `{idx}` · `{cid}` · diagnostic `{status}` · accepted `{row.get('admission_status', 'NOT_RECORDED')}` · SHA-256 `{digest}`.")
        if len(candidates) > 40:
            lines.append(f"- Additional retained candidate rows: `{len(candidates) - 40}`; consult `CH8_COMPLEX_CONSTRUCTION.json` for the complete ledger.")
    if malformed and not candidates:
        lines.append("**Malformed-record ledger:**")
        for row in malformed[:40]:
            if isinstance(row, Mapping):
                reason = row.get("rejection_reason") if isinstance(row.get("rejection_reason"), Mapping) else {}
                lines.append(f"- Input `{row.get('input_index', 'UNKNOWN')}` · `{reason.get('code', row.get('reason', 'MALFORMED'))}` · SHA-256 `{row.get('record_hash', row.get('input_record_sha256', 'UNAVAILABLE'))}`.")
    source_candidates = [x for x in candidates if isinstance(x, Mapping)
                         and isinstance(x.get("source_specific_structure_evaluation"), Mapping)]
    if source_candidates:
        lines.append("**Source-specific Chapter 8 structure measurements:**")
        for candidate in source_candidates[:20]:
            src = candidate.get("source_specific_structure_evaluation")
            if not isinstance(src, Mapping):
                continue
            ev = src.get("evidence") if isinstance(src.get("evidence"), Mapping) else {}
            rule_rows = src.get("rows") if isinstance(src.get("rows"), list) else []
            counts = {}
            for rule in rule_rows:
                if isinstance(rule, Mapping):
                    label = str(rule.get("status", "UNKNOWN"))
                    counts[label] = counts.get(label, 0) + 1
            lines.append(
                f"- Candidate `{candidate.get('candidate_id', 'UNASSIGNED')}` · engine `{src.get('engine', 'UNKNOWN')}` · "
                f"source diagnostic `{src.get('diagnostic_status', ev.get('status', 'UNKNOWN'))}` · "
                f"root `{ev.get('root_node_id', 'UNAVAILABLE')}` / `{ev.get('root_pattern', 'UNAVAILABLE')}` · "
                f"rule rows `{len(rule_rows)}` · statuses `{counts}`.")
            strength = src.get("rule_strength_summary") if isinstance(src.get("rule_strength_summary"), Mapping) else {}
            if strength:
                lines.append(
                    f"  - **Normative separation:** hard-rule aggregate `{strength.get('hard_rule_status', 'UNKNOWN')}` · "
                    f"hard-rule rows `{strength.get('hard_rule_row_count', 0)}` · "
                    f"non-blocking guidance rows `{strength.get('nonblocking_guidance_row_count', 0)}` · "
                    f"guidance can fail hard-rule gate `{strength.get('guidance_can_fail_hard_rule_gate', 'NOT_RECORDED')}` · "
                    f"registry complete `{strength.get('rule_registry_complete', False)}`.")
            if ev.get("ohlc_content_sha256") or ev.get("pivot_ledger_content_sha256"):
                lines.append(
                    f"  - OHLC content SHA-256 `{ev.get('ohlc_content_sha256', 'UNAVAILABLE')}` · "
                    f"pivot-ledger SHA-256 `{ev.get('pivot_ledger_content_sha256', 'UNAVAILABLE')}` · "
                    f"upstream authentication `{ev.get('upstream_ch3_ch5_ch6_ch7_authentication', 'NOT_RECORDED')}`.")
            if ev.get("nonstandard_sequence"):
                seq = ev["nonstandard_sequence"]
                lines.append(f"  - Ordered correction/X sequence `{seq.get('ordered_sequence', [])}` · "
                             f"Table A `{seq.get('table_a_series')}` · large-X list `{seq.get('large_x_series')}`.")
            if isinstance(ev.get("impulsive_multiwave"), Mapping):
                mw = ev["impulsive_multiwave"]
                lines.append(f"  - Impulsive Multiwave: measured extension `{mw.get('measured_extended_wave')}` · "
                             f"thrust distances `{mw.get('thrust_price_distances')}` · corrective durations `{mw.get('corrective_durations_seconds')}` · "
                             f"branch `{mw.get('timing_branch')}` · timing condition `{mw.get('timing_condition')}`.")
            if isinstance(ev.get("extension_subdivision"), Mapping):
                ext = ev["extension_subdivision"]
                lines.append(f"  - Extension/Subdivision independence: extended wave `{ext.get('measured_extended_wave')}` · "
                             f"subdivided wave `{ext.get('measured_subdivided_wave')}` · "
                             f"candidate positions `{ext.get('verified_subdivided_thrust_positions', [])}` · "
                             f"status `{ext.get('status')}`. Raw leaf-count/depth substitutions are not used.")
            if isinstance(ev.get("impulsive_macrowave"), Mapping):
                macro = ev["impulsive_macrowave"]
                lines.append(f"  - Impulsive Macrowave child roles: Multiwave `{macro.get('multiwave_thrust_positions', [])}` · "
                             f"Polywave `{macro.get('polywave_thrust_positions', [])}` · "
                             f"Monowave `{macro.get('monowave_thrust_positions', [])}` · "
                             f"Triplexity `{macro.get('triplexity_status')}`.")
            if isinstance(ev.get("corrective_macrowave"), Mapping):
                macro = ev["corrective_macrowave"]
                lines.append(f"  - Corrective Macrowave child roles: Multiwave `{macro.get('multiwave_child_positions', [])}` · "
                             f"Polywave `{macro.get('polywave_child_positions', [])}` · "
                             f"Monowave `{macro.get('monowave_child_positions', [])}` · "
                             f"single-Multiwave-at-C `{macro.get('single_multiwave_is_C_of_Flat_or_Zigzag')}` · "
                             f"Triplexity `{macro.get('triplexity_status')}`.")
            alt_rows = [r for r in rule_rows if isinstance(r, Mapping)
                        and r.get('rule_id') == 'CH8-ALT-ANY-DIMENSION']
            for alt in alt_rows:
                alt_ev = alt.get('evidence') if isinstance(alt.get('evidence'), Mapping) else {}
                lines.append("  - Measured alternation: " + json.dumps(alt_ev, ensure_ascii=False, sort_keys=True, default=str)[:1200] + ".")
            if isinstance(ev.get("complex_multiwave"), Mapping):
                cmw = ev["complex_multiwave"]
                lines.append(f"  - Complex Multiwave adjacent corrective retracements `{cmw.get('retracement_relationships', [])}`.")
            if isinstance(ev.get("termination"), Mapping):
                term = ev["termination"]
                lines.append(f"  - Termination causes `{term.get('causes', [])}` · chart extreme `{term.get('chart_extreme')}` · "
                             f"termination after extreme `{term.get('termination_after_extreme')}` · "
                             f"conditional non-extreme rule `{term.get('non_extreme_condition_applies')}`.")
            hard_rule_rows = [r for r in rule_rows if isinstance(r, Mapping)
                              and r.get("rule_class") in ("HARD_RULE", "CONDITIONAL_HARD_RULE", "HARD_DEFINITION")]
            guidance_rule_rows = [r for r in rule_rows if isinstance(r, Mapping)
                                  and r.get("rule_class") not in ("HARD_RULE", "CONDITIONAL_HARD_RULE", "HARD_DEFINITION")]
            lines.append("  - **Hard construction rules and conditional requirements:**")
            for rule in hard_rule_rows:
                source = rule.get('source') if isinstance(rule.get('source'), Mapping) else {}
                lines.append(f"    - `{rule.get('rule_id', 'UNKNOWN')}`: `{rule.get('status', 'UNKNOWN')}` · "
                             f"class `{rule.get('rule_class', 'UNCLASSIFIED')}` · "
                             f"source modality `{rule.get('source_modality', 'UNSPECIFIED')}` · "
                             f"effect `{rule.get('authorization_effect', 'UNSPECIFIED')}` · "
                             f"chapter reference `{source.get('chapter_relative_reference', 'UNSPECIFIED')}` · "
                             f"physical PDF pages `{source.get('physical_pdf_pages', [])}`.")
            lines.append("  - **Probabilistic guidance, preferences, expectations and diagnostics (non-blocking):**")
            for rule in guidance_rule_rows:
                source = rule.get('source') if isinstance(rule.get('source'), Mapping) else {}
                lines.append(f"    - `{rule.get('rule_id', 'UNKNOWN')}`: `{rule.get('status', 'UNKNOWN')}` · "
                             f"class `{rule.get('rule_class', 'UNCLASSIFIED')}` · "
                             f"source modality `{rule.get('source_modality', 'UNSPECIFIED')}` · "
                             f"effect `{rule.get('authorization_effect', 'UNSPECIFIED')}` · "
                             f"chapter reference `{source.get('chapter_relative_reference', 'UNSPECIFIED')}` · "
                             f"physical PDF pages `{source.get('physical_pdf_pages', [])}`.")
        lines.append("Source measurements are diagnostic only. Content hashes establish payload identity, not provider authentication or CH3–CH7 authority.")
    lines.append(
        "**Authority boundary:** Chapter 8 remains an active required finalization gate. "
        f"Final-lock permission `{evidence.get('final_lock_permitted', False)}` · "
        f"certification authority `{evidence.get('certification_authority', 'NONE')}`. "
        "A diagnostic PASS cannot grant finalization."
    )
    return "\n".join(lines)


def _format_chapter7_report(evidence: Mapping[str, Any] | None) -> str:
    if not isinstance(evidence, Mapping):
        return (
            "Chapter 7 evidence was not attached to this locked report payload. "
            "The renderer does not infer compaction, complexity, Degree, or same-Degree results from other chapters.\n\n"
            "**Authority:** non-gating diagnostic only · canonical selection `NONE` · structural mutation `False` · final-lock grant/veto `False`."
        )
    lines = [
        f"**Engine:** `{evidence.get('engine', 'UNKNOWN')}` · aggregate status `{evidence.get('status', 'UNKNOWN')}`.",
        f"**Candidate branches:** input `{evidence.get('input_record_count', evidence.get('candidate_count', 0))}` · preserved `{evidence.get('preserved_record_count', 0)}` · evaluated `{evidence.get('evaluated_candidate_count', 0)}` · failed `{evidence.get('failed_candidate_count', 0)}` · rejected `{evidence.get('rejected_candidate_count', 0)}` · malformed `{evidence.get('malformed_record_count', 0)}`.",
    ]
    counts = evidence.get("candidate_status_counts") if isinstance(evidence.get("candidate_status_counts"), Mapping) else {}
    if counts:
        lines.append("**Candidate statuses:** " + " · ".join(f"`{k}` {v}" for k, v in counts.items()) + ".")
    binding = evidence.get("candidate_binding_summary") if isinstance(evidence.get("candidate_binding_summary"), Mapping) else {}
    if binding:
        lines.append(f"**CH3–CH5 / CH6 binding summary:** `{json.dumps(binding, ensure_ascii=False, sort_keys=True, default=str)[:900]}`.")
    lines.append(f"**Preservation:** input order `{evidence.get('input_order_preserved', 'NOT_RECORDED')}` · all records preserved `{evidence.get('all_input_records_preserved', 'NOT_RECORDED')}` · provider authentication `{evidence.get('provider_authentication', 'NOT_PERFORMED')}`.")

    candidates = evidence.get("candidates") if isinstance(evidence.get("candidates"), list) else []
    if evidence.get("summary_only"):
        lines.append("**Detail availability:** this payload carries only the Chapter 7 non-gating summary. Candidate-level rule, identity, complexity, Degree and reassessment rows were not attached; no missing detail has been synthesized.")
    elif candidates:
        lines.append("**Candidate evidence (all retained branches):**")
        for idx, row in enumerate(candidates, 1):
            if not isinstance(row, Mapping):
                lines.append(f"- Input {idx}: malformed non-mapping row retained.")
                continue
            cid = row.get("candidate_id") or "UNASSIGNED"
            input_index = row.get("input_index", idx - 1)
            cstatus = row.get("status", "UNKNOWN")
            comp = row.get("source_compaction_mapping") if isinstance(row.get("source_compaction_mapping"), Mapping) else {}
            cx = row.get("complexity_derivation") if isinstance(row.get("complexity_derivation"), Mapping) else {}
            deg = row.get("same_degree_assessment") if isinstance(row.get("same_degree_assessment"), Mapping) else {}
            inc = row.get("compacted_degree_derivation") if isinstance(row.get("compacted_degree_derivation"), Mapping) else {}
            ident = row.get("candidate_identity_binding") if isinstance(row.get("candidate_identity_binding"), Mapping) else {}
            ch6 = row.get("chapter6_evidence_binding") if isinstance(row.get("chapter6_evidence_binding"), Mapping) else {}
            rule_rows = row.get("rules") if isinstance(row.get("rules"), list) else []
            rule_statuses = ", ".join(f"{r.get('rule_id','RULE?')}={r.get('status','UNKNOWN')}" for r in rule_rows if isinstance(r, Mapping)) or "no rule rows attached"
            lines.append(f"- **[{input_index}] `{cid}` — `{cstatus}`** · candidate binding `{row.get('candidate_binding_status', ident.get('status', 'NOT_RECORDED'))}` (valid `{ident.get('valid', 'NOT_RECORDED')}`) · exact CH6 `{ch6.get('status', 'NOT_RECORDED')}` (valid `{ch6.get('valid', 'NOT_RECORDED')}`).")
            if comp:
                lines.append(f"  - Compaction: `{comp.get('status', 'UNKNOWN')}` · `{comp.get('rule_id', 'RULE_UNAVAILABLE')}` · family `{comp.get('family', 'UNKNOWN')}` · sequence `{','.join(str(x) for x in (comp.get('observed_sequence') or [])) or 'UNAVAILABLE'}` → base `{comp.get('computed_base_structure', 'UNAVAILABLE')}`. No compaction action is performed by the report renderer.")
            else:
                lines.append("  - Compaction: `UNTESTABLE` / no source-map result supplied.")
            lines.append(f"  - Recursive complexity: `{cx.get('status', 'UNTESTABLE')}` · level `{cx.get('complexity_level', 'UNRESOLVED')}` · category `{cx.get('complexity_category', 'UNRESOLVED')}` · proof SHA `{cx.get('proof_tree_sha256', 'UNAVAILABLE')}`.")
            lines.append(f"  - Same-Degree: `{deg.get('status', 'UNTESTABLE')}` · title `{deg.get('degree_title', deg.get('assigned_degree_title', 'UNRESOLVED'))}` · holds `{', '.join(str(x) for x in (deg.get('holds') or [])) or 'none recorded'}` · errors `{', '.join(str(x) for x in (deg.get('errors') or [])) or 'none recorded'}`.")
            lines.append(f"  - Compacted Degree increment: `{inc.get('status', 'UNTESTABLE')}` · resulting title `{inc.get('computed_degree_title', inc.get('derived_degree_title', 'UNRESOLVED'))}`.")
            lines.append(f"  - Rule results: {rule_statuses}.")
            if row.get("hard_blockers"):
                lines.append("  - Hard blockers: " + "; ".join(str(x) for x in row.get("hard_blockers") or []) + ".")
            if row.get("schema_errors"):
                lines.append("  - Schema errors: " + "; ".join(str(x) for x in row.get("schema_errors") or []) + ".")
    else:
        lines.append("**Candidate evidence:** no per-candidate rows were attached. The aggregate count is displayed as supplied; no alternatives are invented.")

    failures = evidence.get("failed_candidates") if isinstance(evidence.get("failed_candidates"), list) else []
    rejected = evidence.get("rejected_candidates") if isinstance(evidence.get("rejected_candidates"), list) else []
    malformed = evidence.get("malformed_records") if isinstance(evidence.get("malformed_records"), list) else []
    if failures or rejected or malformed:
        lines.append(f"**Failure and malformed-record ledger:** failed `{len(failures)}` · rejected `{len(rejected)}` · malformed `{len(malformed)}`; original input indices and content hashes are retained in the full evidence artifact.")
        for row in (rejected + malformed)[:20]:
            if isinstance(row, Mapping):
                lines.append(f"- Input `{row.get('input_index', 'UNKNOWN')}` · candidate `{row.get('candidate_id') or 'UNASSIGNED'}` · `{row.get('rejection_code', 'MALFORMED_OR_REJECTED')}` · errors `{', '.join(str(x) for x in (row.get('schema_errors') or [])) or 'see full evidence'}` · SHA `{row.get('input_record_sha256', 'UNAVAILABLE') }`.")

    reassess = evidence.get("post_compaction_reassessments") if isinstance(evidence.get("post_compaction_reassessments"), Mapping) else {}
    if reassess:
        lines.append(f"**Post-compaction reassessment:** `{reassess.get('status', 'UNKNOWN')}` · candidates `{reassess.get('candidate_count', 0)}` · hard blockers `{', '.join(str(x) for x in (reassess.get('hard_blockers') or [])) or 'none recorded'}` · holds `{', '.join(str(x) for x in (reassess.get('holds') or [])) or 'none recorded'}.")
        for row in reassess.get("candidates") or []:
            if not isinstance(row, Mapping): continue
            stage_text = ", ".join(f"{x.get('stage', 'STAGE?')}={x.get('status', 'UNKNOWN')}" for x in (row.get("stages") or []) if isinstance(x, Mapping))
            lines.append(f"- Parent `{row.get('parent_candidate_id') or 'UNASSIGNED'}` · `{row.get('status', 'UNKNOWN')}` · actual CH3 `{row.get('actual_ch3_status', 'NOT_RECORDED')}` · fresh CH4 re-entry `{row.get('ch4_reentry_status', 'NOT_RECORDED')}` ({row.get('ch4_reentry_candidate_count', 0)} candidates) · stages: {stage_text or 'not recorded'}.")
            lines.append(f"  - Parent ledger unchanged `{row.get('parent_wave_ledger_unchanged', 'NOT_RECORDED')}` · parent CH4 replaced `{row.get('parent_ch4_result_replaced', 'NOT_RECORDED')}` · parent CH6 receipt reused `{row.get('parent_ch6_receipt_reused', 'NOT_RECORDED')}` · fresh child CH5/CH6 required `{row.get('fresh_ch5_replay_required', 'NOT_RECORDED')}` / `{row.get('fresh_ch6_receipt_required', 'NOT_RECORDED')}`.")
    artifact = evidence.get("full_evidence_artifact")
    if artifact:
        lines.append(f"**Full candidate audit:** `{artifact}` · SHA-256 `{evidence.get('full_evidence_sha256') or 'NOT_RECORDED'}`.")
    auth = evidence.get("authority") if isinstance(evidence.get("authority"), Mapping) else {}
    lines.append(
        "**Authority boundary:** Chapter 7 is `NON_GATING_DIAGNOSTIC` / `STRUCTURAL_EVIDENCE_ONLY`; "
        f"certification authority `{auth.get('certification_authority', 'NONE')}` · final-lock grant `{auth.get('final_lock_grant_authority', False)}` · "
        f"final-lock veto `{auth.get('final_lock_veto_authority', False)}` · canonical selection `{auth.get('canonical_selection', 'NONE')}` · "
        f"structural mutation `{auth.get('structural_mutation_allowed', False)}`. Chapter 7 evidence cannot grant or veto final lock."
    )
    if evidence.get("hard_blockers"):
        lines.append("**Aggregate blockers:** " + "; ".join(str(x) for x in evidence.get("hard_blockers") or []) + ".")
    if evidence.get("holds"):
        lines.append("**Aggregate holds:** " + "; ".join(str(x) for x in evidence.get("holds") or []) + ".")
    return "\n".join(lines)


def build_detailed_report(lock: Mapping[str, Any]) -> str:
    inst = lock.get("instrument") or {}
    raw_identity = lock.get("structural_identity") or {}
    validation = lock.get("validation") or {}
    manifest = lock.get("completed_bar_manifest") or []
    scenarios = _scenarios(lock)
    rules = lock.get("rule_ledger") or []
    targets = lock.get("governed_targets") or {}
    next_ev = lock.get("next_evidence") or []
    data_acq = lock.get("data_acquisition") or {}
    structural = lock.get("structural_disclosure") or {}
    mfe15 = lock.get("mfe_15m") or {}
    mfe_mtf = lock.get("mfe_mtf") or {}
    cutoff = lock.get("analysis_cutoff") or "UNKNOWN"
    rendered_at_utc = datetime.now(timezone.utc)
    temporal = lock.get("temporal_integrity") or data_acq.get("temporal_integrity") or {}

    sym = str(inst.get("symbol") or "UNKNOWN")
    ex = str(inst.get("exchange") or "NSE")
    company = str(inst.get("company") or sym)
    cert = str(validation.get("structural_certification") or validation.get("analysis_validation") or "BLOCKED")
    level = "LOCKED" if validation.get("final_structural_lock_permitted") else "BLOCKED"

    tf_lines = []
    for row in manifest:
        if not isinstance(row, Mapping): continue
        tf_lines.append(f"- **{row.get('timeframe_id','?')}** — last completed bar: `{row.get('last_completed_bar','UNAVAILABLE')}`; developing bar excluded: `{row.get('developing_bar_excluded', True)}`")
    tf_text = "\n".join(tf_lines) if tf_lines else "No machine-readable completed-bar manifest was available."
    future_rows = temporal.get("future_rows_excluded") if isinstance(temporal, Mapping) else {}
    future_count = sum(int(v or 0) for v in (future_rows or {}).values()) if isinstance(future_rows, Mapping) else 0
    temporal_text = (
        f"**Temporal integrity:** `{temporal.get('status','UNKNOWN')}` · policy `{temporal.get('policy','SINGLE_IMMUTABLE_ANALYSIS_CUTOFF')}` · "
        f"cutoff source `{temporal.get('cutoff_source') or (lock.get('cutoff_provenance') or {}).get('source','UNKNOWN')}` · future rows excluded `{future_count}`. "
        "No admitted bar may exceed the immutable analysis cutoff."
    )

    identity = raw_identity.get("identity") or raw_identity.get("pattern_family") or "UNRESOLVED"
    identity_status = raw_identity.get("status") or "UNRESOLVED"
    current_wave = lock.get("current_wave") or {}
    _subwave_report = lock.get("subwave_analysis") if isinstance(lock.get("subwave_analysis"), Mapping) else {}
    _forecast_first_plane = lock.get("forecast_first_plane") if isinstance(lock.get("forecast_first_plane"), Mapping) else {}
    _recursive_source = _subwave_report.get("recursive_mtf_forecast") if isinstance(_subwave_report.get("recursive_mtf_forecast"), Mapping) else {}
    _recursive_payload_hash_status = _compute_recursive_payload_hash_status(_recursive_source) if _recursive_source else "NO_RECURSIVE_PAYLOAD"
    _recursive_cutoff_match = bool(_recursive_source and _timestamp_equal(_recursive_source.get("analysis_cutoff"), cutoff))
    _recursive_rows_source = [x for x in (_recursive_source.get("timeframes") or []) if isinstance(x, Mapping)]

    # Expose a directional, non-certifying current-monowave assessment even when
    # canonical parent-wave identity/degree is unresolved. This is not relabelled
    # as a Neely C/W5/etc. leg without parent evidence.
    provisional_leg_text = "Unavailable — no valid source-bounded recursive timeframe leg candidate was supplied."
    # The same recursive forecast object used by section 7B is the source of truth
    # for the headline directional candidate. MFE can provide supporting evidence,
    # but must not contradict/overwrite the dedicated per-timeframe forecast matrix.
    _recursive_order = {tf: i for i, tf in enumerate(("15M", "1H", "3H", "1D", "1W", "1M"))}
    _valid_recursive_candidates = []
    for _row in _recursive_rows_source:
        _leg = _row.get("current_leg") if isinstance(_row.get("current_leg"), Mapping) else None
        if not _leg or str(_leg.get("direction") or "").upper() not in {"UP", "DOWN"}:
            continue
        _st = _leg.get("start") if isinstance(_leg.get("start"), Mapping) else {}
        _et = _leg.get("current_extreme") if isinstance(_leg.get("current_extreme"), Mapping) else {}
        _st_time = _st.get("timestamp"); _et_time = _et.get("timestamp")
        _st_price = _num(_st.get("price")); _et_price = _num(_et.get("price"))
        if not _timestamp_is_strictly_before(_st_time, _et_time) or _st_price is None or _et_price is None:
            continue
        _fresh_state = str(_row.get("source_cutoff_status") or "UNKNOWN")
        _freshness_label = "CURRENT_SOURCE" if _fresh_state == "MATCHES_GLOBAL_CUTOFF" else "STALE_OR_DIFFERENT_TIMEFRAME_CUTOFF"
        _fresh_rank = 0 if _fresh_state == "MATCHES_GLOBAL_CUTOFF" else 1
        _valid_recursive_candidates.append((_fresh_rank, _row.get("source_staleness_minutes_vs_global_cutoff", float("inf")), _recursive_order.get(str(_row.get("timeframe")), 99), _row, _leg, _freshness_label))
    if _valid_recursive_candidates:
        # Freshness has priority over timeframe preference: a stale 15M pivot may
        # not outrank a source-current 1H/1D leg for the report headline.
        _valid_recursive_candidates.sort(key=lambda v: (v[0], v[1], v[2]))
        _best_fresh_rank, _best_staleness, _best_order, _best_row, _best_leg, _best_freshness = _valid_recursive_candidates[0]
        _best_start = _best_leg.get("start") or {}; _best_end = _best_leg.get("current_extreme") or {}
        _best_tf = str(_best_row.get("timeframe") or "TF")
        _best_eta = str(_best_row.get("timeframe_as_of") or "UNKNOWN")
        _best_status = "CUTOFF_MATCH" if _best_freshness == "CURRENT_SOURCE" and _recursive_cutoff_match else "STALE_OR_CUTOFF_MISMATCH"
        provisional_leg_text = (f"`{_best_tf}` `{_best_leg.get('direction')}` directional monowave candidate; "
            f"{_best_start.get('timestamp','UNKNOWN')} / {_display_price(_best_start.get('price'))} → "
            f"{_best_end.get('timestamp','UNKNOWN')} / {_display_price(_best_end.get('price'))}; "
            f"SDE-local degree candidate `{_best_leg.get('degree_candidate','UNRESOLVED')}`; source as-of `{_best_eta}`; "
            f"freshness `{_best_status}`; recursive payload hash `{_recursive_payload_hash_status}`. "
            "This is directional candidate evidence only; canonical parent-wave identity and Neely degree remain unresolved.")
    elif isinstance(mfe_mtf, Mapping):
        _mtf_tfs_for_leg = mfe_mtf.get("timeframes") if isinstance(mfe_mtf.get("timeframes"), Mapping) else {}
        if isinstance(_mtf_tfs_for_leg, Mapping):
            for _leg_tf in ("15M", "1H", "3H", "1D"):
                _leg_tf_payload = _mtf_tfs_for_leg.get(_leg_tf)
                if not isinstance(_leg_tf_payload, Mapping):
                    continue
                _leg_direction = str(_leg_tf_payload.get("current_leg_direction") or "").upper()
                _leg_status = str(_leg_tf_payload.get("status") or "").upper()
                if _leg_direction in {"UP", "DOWN"} and _leg_status not in {"MISSING", "UNAVAILABLE", "FAILED"}:
                    _leg_name = str(_leg_tf_payload.get("current_leg") or "UNASSIGNED_CURRENT_MICRO_LEG")
                    provisional_leg_text = (f"`{_leg_tf}` `{_leg_direction}` directional monowave candidate; "
                        f"source label `{_leg_name}`; source path `MFE_ONLY_FALLBACK` because recursive MTF payload is unavailable. "
                        "This legacy fallback is not cross-report reconciled or canonically labelled.")
                    break

    scenario_lines = []
    status_human = {
        "A": "APPROVED/CONFIRMED",
        "R": "REJECTED",
        "P": "PENDING/PROVISIONAL",
        "B": "BLOCKED / NON-CERTIFYING",
    }
    for s in scenarios:
        labels = _wave_labels(s)
        status = _status_code(s)
        human = status_human.get(status, f"UNRESOLVED STATUS [{status}]")
        fam = str(s.get("pattern_family") or "UNRESOLVED")
        tf = str(s.get("timeframe") or "UNSPECIFIED")
        scenario_lines.append(f"- **{s.get('id') or s.get('scenario_id') or '?'}** — {fam} · {tf} · {human} · wave map: `{', '.join(labels) if labels else 'UNRESOLVED'}`")
    scenario_text = "\n".join(scenario_lines) if scenario_lines else "No structural scenarios were emitted."

    target_text = json.dumps(targets, ensure_ascii=False, indent=2) if targets else "No governed target records were available."
    next_text = "\n".join(f"- **{x.get('phase') or x.get('event') or 'EVIDENCE'}** — {x.get('requirement') or x.get('effect') or x.get('reason') or json.dumps(x,ensure_ascii=False)}" for x in next_ev if isinstance(x, Mapping))
    if not next_text: next_text = "No next-evidence conditions were emitted."

    pass_count = sum(1 for r in rules if str((r or {}).get("result") or (r or {}).get("status")) == "PASS")
    fail_count = sum(1 for r in rules if str((r or {}).get("result") or (r or {}).get("status")).upper() in {"FAIL", "FAILED"})
    untest_count = sum(1 for r in rules if str((r or {}).get("result") or (r or {}).get("status")).upper() == "UNTESTABLE")

    lines = [f"# $NEOWAVE — {company} ({ex}:{sym})", "",
             f"Generated by local Windows runtime `{OUTPUT_VERSION}` from the immutable analysis payload.", "",
             f"**Analysis cutoff:** `{cutoff}`  ", f"**Structural Identity:** `{identity}` · `{identity_status}`  ",
             f"**Canonical current wave:** `{current_wave.get('label') or 'UNRESOLVED'}` · `{current_wave.get('state') or 'UNRESOLVED'}`  ",
             f"**Provisional current leg:** {provisional_leg_text}  ",
             f"**Recursive forecast payload:** `{_recursive_source.get('engine','UNAVAILABLE')}` · cutoff match `{_recursive_cutoff_match}` · payload hash `{_recursive_payload_hash_status}`  ",
             f"**Certification:** **{cert}**  ", f"**Level Lock:** **{level}**", ""]
    _cutoff_prov = lock.get("cutoff_provenance") or temporal.get("cutoff_provenance") or {}
    if isinstance(_cutoff_prov, Mapping) and _cutoff_prov:
        temporal_text += f"\n\nCutoff provenance: `{_cutoff_prov.get('source', temporal.get('cutoff_source', 'UNKNOWN'))}` · immutability `{_cutoff_prov.get('immutability', 'UNRECORDED')}`."
    lines.append(_report_section("1. Runtime / data integrity", f"The runtime records the analysis as **{cert}** with Level Lock **{level}**. The output layer is read-only and does not promote TradingView labels or visual evidence into canonical structure.\n\n{temporal_text}\n\n{tf_text}"))
    _input_freshness_status = str(temporal.get("input_data_freshness_status") or "UNKNOWN").upper()
    _freshest_source_end = temporal.get("freshest_source_bar_end") or "UNAVAILABLE"
    _freshest_source_tf = temporal.get("freshest_source_timeframe") or "UNAVAILABLE"
    _source_age_hours = temporal.get("freshest_source_bar_age_hours_at_cutoff_resolution")
    _cutoff_behind_data = bool(temporal.get("analysis_cutoff_behind_available_data"))
    _cutoff_lag_hours = temporal.get("analysis_cutoff_lag_hours_vs_latest_available_completed_bar")
    if _input_freshness_status in {"STALE", "UNAVAILABLE"} or _cutoff_behind_data:
        _age_text = f"{_source_age_hours} hours" if _source_age_hours is not None else "unknown age"
        _lag_text = f" Analysis cutoff trails the latest completed input by {_cutoff_lag_hours} hours." if _cutoff_behind_data else ""
        lines.append(_report_section(
            "Input OHLC freshness / cutoff warning",
            f"**Input data freshness: {_input_freshness_status}.** Freshest completed source bar is `{_freshest_source_end}` on `{_freshest_source_tf}` ({_age_text} old when cutoff was resolved).{_lag_text} A newly generated report is not proof that source OHLC is current. Refresh the canonical OHLC inputs and rerun; absent an explicit intentional historical cutoff, the cutoff follows the latest completed bar actually available and is never advanced by the wall clock alone."
        ))
    _minor_freshness_payload = _subwave_report.get("current_leg_structural_candidates") if isinstance(_subwave_report.get("current_leg_structural_candidates"), Mapping) else {}
    _minor_freshness = _minor_freshness_payload.get("forecast_freshness") if isinstance(_minor_freshness_payload.get("forecast_freshness"), Mapping) else {}
    _minor_freshness_status = str(_minor_freshness.get("status") or "UNKNOWN").upper()
    _minor_expired_count = int(_minor_freshness.get("expired_forecast_item_count") or 0)
    if _minor_freshness_status in {"STALE", "PARTIALLY_STALE", "EXPIRED"} or _minor_expired_count > 0:
        _freshness_warning = (f"**Do not use the report's forecast ETAs as current.** Payload freshness is `{_minor_freshness_status}` with `{_minor_expired_count}` expired ETA objects. "
                              f"The immutable analysis cutoff remains `{lock.get('analysis_cutoff') or 'UNKNOWN'}`; this renderer does not refresh OHLC, recalculate forecasts, or move that cutoff. "
                              "Rerun the governed analysis with fresh completed canonical OHLC before making a current-time decision.")
        lines.append(_report_section("Forecast freshness warning — read before using targets or ETAs (C-wave / structural candidates)", _freshness_warning))
    if _recursive_source:
        _recursive_expired = 0
        _recursive_stale_tfs = []
        for _row in _recursive_rows_source:
            if str(_row.get("source_cutoff_status") or "").upper() not in {"MATCHES_GLOBAL_CUTOFF"}:
                _recursive_stale_tfs.append(str(_row.get("timeframe") or "UNKNOWN"))
            for _key in ("primary", "alternate"):
                _branch = _row.get(_key) if isinstance(_row.get(_key), Mapping) else None
                _fresh = (_branch or {}).get("global_cutoff_freshness") if isinstance((_branch or {}).get("global_cutoff_freshness"), Mapping) else {}
                if _fresh.get("state") == "EXPIRED_BEFORE_GLOBAL_CUTOFF":
                    _recursive_expired += 1
        if _recursive_expired or _recursive_stale_tfs or not _recursive_cutoff_match or _recursive_payload_hash_status != "PASS":
            _recursive_warning = (f"Recursive forecast payload hash `{_recursive_payload_hash_status}`; parent-cutoff match `{_recursive_cutoff_match}`; "
                f"stale/different-cutoff timeframes `{', '.join(sorted(set(_recursive_stale_tfs))) or 'none'}`; "
                f"expired primary/alternate ETA branches `{_recursive_expired}`. Recursive targets remain audit-only where their timeframe source is stale or the payload cutoff/hash does not match. "
                "Do not merge them with current MFE targets unless source hash, cutoff, pivots and branch IDs agree.")
            lines.append(_report_section("Recursive MTF forecast freshness / payload-integrity warning", _recursive_warning))
    lines.append(_report_section("2. Structural identity", f"The canonical payload currently reports **{identity}** with status **{identity_status}**. This is the runtime's current structural identity state; it is not reclassified by the report generator."))
    lines.append(_report_section("3. Multi-timeframe evidence", "The completed-bar manifest is the governing machine-readable timebase for structural analysis. Missing timeframes remain missing rather than being synthesized."))
    lines.append(_report_section("4. Primary / alternate / rejected scenarios", scenario_text))
    # Independent forecast rank trace: identical role percentages may be valid
    # heuristic outputs, but must expose their timeframe-specific evidence and
    # whether structurally identical candidates are being ranked separately.
    audit_lines = [f"MFE score model: `{mfe_mtf.get('calibration_status') or 'UN_CALIBRATED_HEURISTIC_V1'}`. Probabilities are uncalibrated scenario-ranking weights, not outcome/profit probabilities."]
    _audit_tfs = mfe_mtf.get("timeframes") if isinstance(mfe_mtf.get("timeframes"), Mapping) else {}
    _any_rank_audit = False
    for _tf in ("15M", "1H", "3H", "1D"):
        _tfo = _audit_tfs.get(_tf) if isinstance(_audit_tfs, Mapping) else None
        _res = (_tfo or {}).get("scenario_resolution") if isinstance(_tfo, Mapping) else None
        if not isinstance(_res, Mapping):
            _freshness = _tfo.get("data_freshness") if isinstance(_tfo, Mapping) and isinstance(_tfo.get("data_freshness"), Mapping) else {}
            audit_lines.append(f"- `{_tf}`: candidate ranking unavailable because the MFE gate is `{_tfo.get('status','LIMITED') if isinstance(_tfo, Mapping) else 'MISSING'}`; freshness `{_freshness.get('status','NOT_RECORDED')}`; reason `{_freshness.get('reason','No active ranking payload was emitted')}`.")
            continue
        _ranked = _res.get("ranked_scenarios") if isinstance(_res.get("ranked_scenarios"), list) else []
        _fa = _res.get("fingerprint_audit") if isinstance(_res.get("fingerprint_audit"), Mapping) else {}
        if not _ranked:
            audit_lines.append(f"- `{_tf}`: rank trace unavailable; status `{_res.get('status','LIMITED')}`.")
            continue
        _any_rank_audit = True
        _dupes = _fa.get("duplicate_geometry_groups") or []
        audit_lines.append(f"- `{_tf}`: ranked `{len(_ranked)}` · distinct geometry fingerprints `{_fa.get('unique_structural_fingerprint_count','UNKNOWN')}` · duplicate geometry groups `{len(_dupes)}` · fingerprint audit `{_fa.get('status','UNKNOWN')}`.")
        for _entry in _ranked[:3]:
            _trace = _entry.get("rank_trace") if isinstance(_entry.get("rank_trace"), Mapping) else {}
            _micro = _trace.get("micro_evidence") if isinstance(_trace.get("micro_evidence"), Mapping) else {}
            audit_lines.append(f"  - rank `{_entry.get('rank')}` `{_entry.get('scenario_id')}` · score `{_entry.get('score')}` / traced `{_trace.get('reconstructed_score','UNKNOWN')}` · base `{_trace.get('base_score','UNKNOWN')}` · weight `{_entry.get('probability')}%` · rank/confidence priors `{_trace.get('rank_prior','?')}/{_trace.get('confidence_prior','?')}` · direction/developing/triangle multipliers `{_trace.get('direction_compatibility_multiplier','?')}/{_trace.get('developing_C_or_W5_multiplier','?')}/{_trace.get('triangle_E_multiplier','?')}` · fingerprint `{_entry.get('structural_fingerprint','UNAVAILABLE')}` · micro-dir `{_trace.get('micro_direction','UNKNOWN')}` · direction evidence `{_trace.get('direction_evidence_status','UNKNOWN')}` · aligned fraction `{_micro.get('momentum_aligned_fraction','UNKNOWN')}` · extension ratio `{_micro.get('extension_ratio','UNKNOWN')}` · last bar `{_micro.get('last_timestamp','UNKNOWN')}`")
        for _dupe in _dupes:
            audit_lines.append(f"  - duplicate geometry: fingerprint `{_dupe.get('fingerprint')}` shared by `{', '.join(_dupe.get('scenario_ids') or [])}`; canonical scenarios retained but duplicate ranking is disclosed.")
    if not _any_rank_audit:
        audit_lines.append("No ranked-scenario trace was supplied. The report will not infer that candidate probabilities are independently calibrated.")
    lines.append(_report_section("5. Forecast scoring, scenario fingerprint and evidence audit", "\n".join(audit_lines)))
    mfe_lines = []
    mtf_timeframes = mfe_mtf.get("timeframes") if isinstance(mfe_mtf, Mapping) else {}
    if isinstance(mtf_timeframes, Mapping) and mtf_timeframes:
        mfe_lines.append(f"**Engine:** `{mfe_mtf.get('engine', 'MFE-MTF-1.5-CLOSE-LEG-SCOPE-RECONCILIATION')}` · active timeframes: `{', '.join(str(x) for x in (mfe_mtf.get('active_timeframes') or [])) or 'NONE'}` · authority: `CANDIDATE_EVIDENCE_ONLY`")
        for tf in ("15M", "1H", "3H", "1D"):
            tf_out = mtf_timeframes.get(tf) if isinstance(mtf_timeframes, Mapping) else None
            if not isinstance(tf_out, Mapping):
                continue
            resolution = tf_out.get("scenario_resolution") or {}
            roles = resolution.get("roles") if isinstance(resolution, Mapping) else {}
            mfe_lines.append(f"### {tf} micro analysis — status `{tf_out.get('status','LIMITED')}`")
            _xra_common = tf_out.get("cross_engine_reconciliation_audit") if isinstance(tf_out.get("cross_engine_reconciliation_audit"), Mapping) else {}
            if _xra_common and int(_xra_common.get("blocked_scenario_count", 0) or 0) > 0:
                mfe_lines.append(f"  - Cross-engine SDE/CSEA/MFE reconciliation: `{_xra_common.get('status','NOT_RECORDED')}` · blocked scenarios `{_xra_common.get('blocked_scenario_count',0)}`. Only listed scenarios had their targets and ETA suppressed at emission.")
                for _blocked in (_xra_common.get("blocked_scenarios") or [])[:8]:
                    _audit = _blocked.get("audit") if isinstance(_blocked.get("audit"), Mapping) else {}
                    for _conflict in (_audit.get("errors") or [])[:8]:
                        mfe_lines.append(f"    - **BLOCK `{_conflict.get('code','UNKNOWN_CONFLICT')}`** · evidence `{json.dumps(_conflict, sort_keys=True, default=str, ensure_ascii=False)[:900]}`")
            _warning_rows = _xra_common.get("warning_scenarios") if isinstance(_xra_common.get("warning_scenarios"), list) else []
            if _xra_common.get("status") == "PASS_WITH_WARNINGS" and _warning_rows:
                mfe_lines.append(f"  - Cross-engine SDE/CSEA/MFE reconciliation: `PASS_WITH_WARNINGS` · blocked scenarios `{_xra_common.get('blocked_scenario_count',0)}`. Micro forecasts remain conditional; parent assignment and intra-bar direction differences are not promoted into certified wave labels.")
                _printed_warnings = set()
                for _warning_row in _warning_rows[:5]:
                    _waudit = _warning_row.get("audit") if isinstance(_warning_row.get("audit"), Mapping) else {}
                    for _warning in (_waudit.get("warnings") or []):
                        _wcode = str(_warning.get("code") or "UNKNOWN_WARNING")
                        if _wcode in _printed_warnings:
                            continue
                        _printed_warnings.add(_wcode)
                        mfe_lines.append(f"    - **WARN `{_wcode}`** · `{_warning.get('reason','Diagnostic evidence retained; forecast remains non-certifying.')}` · scenario `{_warning_row.get('scenario_id','?')}`")
            if isinstance(roles, Mapping) and resolution.get("status") == "ACTIVE":
                mfe_lines.append(f"Resolution: `{resolution.get('method','—')}` · candidates `{resolution.get('candidate_count',0)}` · probability sum **{resolution.get('probability_sum',0)}%**")
                for role in ("PRIMARY", "ALTERNATE", "INVALIDATION_THIRD_BRANCH"):
                    b = roles.get(role)
                    if not isinstance(b, Mapping):
                        continue
                    tgt = b.get("target") or {}
                    inv = b.get("invalidation_zone") or {}
                    _consistency = b.get("consistency_audit") if isinstance(b.get("consistency_audit"), Mapping) else {}
                    _consistency_status = str(_consistency.get("status") or "NOT_RECORDED").upper()
                    _consistency_pass = _consistency_status == "PASS"
                    _target_gate = b.get("forecast_integrity_gate") if isinstance(b.get("forecast_integrity_gate"), Mapping) else {}
                    _target_gate_status = str(_target_gate.get("target_gate") or _target_gate.get("direction_anchor_gate") or "NOT_RECORDED").upper()
                    _target_status = str(b.get("target_status") or _target_gate.get("target_status") or "PROVISIONAL_NONCERTIFYING")
                    _target_gate_pass = _target_gate_status == "PASS"
                    tgt_txt = (f"{_display_range(tgt)} (PROVISIONAL; {_target_status})" if _consistency_pass and _target_gate_pass and isinstance(tgt, Mapping) and tgt.get("low") is not None and tgt.get("high") is not None else ("WITHHELD (CONSISTENCY/TARGET GATE NOT VERIFIED)" if tgt and (not _consistency_pass or not _target_gate_pass) else "—"))
                    inv_txt = (_display_range(inv) if _consistency_pass and isinstance(inv, Mapping) and inv.get("low") is not None else ("WITHHELD (CONSISTENCY NOT VERIFIED)" if inv and not _consistency_pass else "—"))
                    _tw = b.get("time_window") if isinstance(b.get("time_window"), Mapping) else {}
                    _cal_status = str(_tw.get("calendar_status", "UNKNOWN"))
                    _elapsed = _tw.get("elapsed_wall_clock_minutes_from_anchor")
                    _nominal = _tw.get("nominal_trading_minutes") or _tw.get("minutes")
                    _horizon = (f"nominal trading minutes `{_nominal[0]}–{_nominal[1]}`; elapsed wall-clock minutes from anchor `{_elapsed[0]}–{_elapsed[1]}`" if isinstance(_nominal, list) and len(_nominal) == 2 and isinstance(_elapsed, list) and len(_elapsed) == 2 else f"horizon semantics `{_tw.get('horizon_semantics','UNRECORDED')}`")
                    _eta_start, _eta_end = _tw.get("start"), _tw.get("end")
                    _eta_expired = False
                    if _eta_start and _eta_end:
                        try:
                            _eta_end_dt = datetime.fromisoformat(str(_eta_end).replace("Z", "+00:00"))
                            if _eta_end_dt.tzinfo is None or _eta_end_dt.utcoffset() is None:
                                _eta_end_dt = None
                            _eta_expired = bool(_eta_end_dt and _eta_end_dt <= rendered_at_utc)
                        except (TypeError, ValueError):
                            _eta_expired = False
                    if not _consistency_pass:
                        _eta_text = f"ETA WITHHELD (CONSISTENCY_{_consistency_status})"
                    elif _eta_expired:
                        _eta_text = f"ETA EXPIRED (window ended {_eta_end}); rerun with fresh completed OHLC"
                    elif _cal_status == "PASS" and _eta_start and _eta_end:
                        _eta_text = f"{_eta_start} → {_eta_end} ({_tw.get('text','')}; {_horizon})"
                    else:
                        _eta_text = f"ETA WITHHELD ({_cal_status})"
                    _leg_scope = str(b.get("current_leg_scope") or "")
                    _parent_claim = str(b.get("parent_wave_claim") or "")
                    _leg_context = (f" · parent claim `{_parent_claim}` (not assigned)" if _parent_claim and _leg_scope else "")
                    mfe_lines.append(f"- **{role}** — scenario `{b.get('scenario_id','?')}` · leg `{b.get('current_leg','UNRESOLVED')}`{_leg_context} · next `{b.get('next_event','—')}` · target `{tgt_txt}` · invalidation zone `{inv_txt}` · forecast `{_eta_text}` · consistency `{_consistency_status}` · **{b.get('probability','—')}%`")
                    _trigger_txt = (b.get('trigger') or b.get('invalidation_trigger') or '—') if _consistency_pass else "WITHHELD (CONSISTENCY NOT VERIFIED)"
                    mfe_lines.append(f"  - invalidation trigger: `{_trigger_txt}` · covered scenarios: `{', '.join(str(x) for x in (b.get('covered_scenarios') or [])) or b.get('scenario_id','?')}`")
            else:
                _freshness = tf_out.get("data_freshness") if isinstance(tf_out.get("data_freshness"), Mapping) else {}
                _reasons = [str(x.get("reason")) for x in (tf_out.get("scenarios") or []) if isinstance(x, Mapping) and x.get("reason")]
                _reason = tf_out.get("reason") or (_reasons[0] if _reasons else _freshness.get("reason")) or "No valid candidate resolution was emitted."
                mfe_lines.append(f"No active {tf} MFE resolution; status `{tf_out.get('status','LIMITED')}`. Forecast is withheld rather than treated as current. Reason: `{_reason}`.")
                if _freshness:
                    mfe_lines.append(f"  - Freshness gate `{_freshness.get('status','UNKNOWN')}` · latest bar `{_freshness.get('latest_bar','UNKNOWN')}` · expected latest close `{_freshness.get('expected_latest_close','UNKNOWN')}` · immutable cutoff `{_freshness.get('analysis_cutoff','UNKNOWN')}`.")
        mfe_lines.append("MFE scenario probabilities are non-certifying heuristic rankings, not calibrated outcome/profit probabilities. Time windows count future exchange-session candle closes, so elapsed wall-clock time can span overnight closures, weekends and holidays. An ETA is withheld if the published/configured holiday calendar does not cover the full horizon. Target zones are forecast ranges; invalidation zones are price regions whose breach removes support for the corresponding scenario. Neither promotes parent structure.")
    else:
        resolution = mfe15.get("scenario_resolution") if isinstance(mfe15, Mapping) else None
        roles = (resolution or {}).get("roles") if isinstance(resolution, Mapping) else {}
        if isinstance(resolution, Mapping) and resolution.get("status") == "ACTIVE" and isinstance(roles, Mapping):
            mfe_lines.append(f"**Resolution:** `{resolution.get('method','STRUCTURAL_SCENARIO_RESOLUTION')}` · candidates **{resolution.get('candidate_count',0)}** · probability sum **{resolution.get('probability_sum',0)}%**")
            for role in ("PRIMARY", "ALTERNATE", "INVALIDATION_THIRD_BRANCH"):
                b = roles.get(role)
                if not isinstance(b, Mapping): continue
                tgt = b.get("target") or {}; inv = b.get("invalidation_zone") or {}
                _legacy_gate = b.get("forecast_integrity_gate") if isinstance(b.get("forecast_integrity_gate"), Mapping) else {}
                _legacy_target_gate = str(_legacy_gate.get("target_gate") or _legacy_gate.get("direction_anchor_gate") or "NOT_RECORDED").upper()
                _legacy_consistency = b.get("consistency_audit") if isinstance(b.get("consistency_audit"), Mapping) else {}
                _legacy_consistency_pass = str(_legacy_consistency.get("status") or "NOT_RECORDED").upper() == "PASS"
                _legacy_target_pass = _legacy_target_gate == "PASS" and _legacy_consistency_pass
                _tgt = (f"{_display_range(tgt)} (PROVISIONAL; {b.get('target_status') or 'NOT_LOCKED'})" if _legacy_target_pass and isinstance(tgt,Mapping) and tgt.get('low') is not None and tgt.get('high') is not None else ("WITHHELD (CONSISTENCY/TARGET GATE NOT VERIFIED)" if isinstance(tgt, Mapping) and tgt.get('low') is not None else "—"))
                _inv = _display_range(inv) if _legacy_consistency_pass and isinstance(inv,Mapping) and inv.get('low') is not None else ("WITHHELD (CONSISTENCY NOT VERIFIED)" if isinstance(inv, Mapping) and inv.get('low') is not None else "—")
                _tw = b.get("time_window") if isinstance(b.get("time_window"), Mapping) else {}
                _cal_status = str(_tw.get("calendar_status", "UNKNOWN"))
                _eta_start, _eta_end = _tw.get("start"), _tw.get("end")
                _eta_expired = False
                if _eta_start and _eta_end:
                    try:
                        _end_dt = datetime.fromisoformat(str(_eta_end).replace("Z", "+00:00"))
                        _eta_expired = _end_dt.tzinfo is not None and _end_dt <= rendered_at_utc
                    except (TypeError, ValueError):
                        pass
                _eta_text = (f"ETA WITHHELD (TARGET/CONSISTENCY GATE NOT VERIFIED)" if not _legacy_target_pass else (f"ETA EXPIRED (window ended {_eta_end}); rerun with fresh completed OHLC" if _eta_expired else f"{_eta_start} → {_eta_end} ({_tw.get('text','')})" if _cal_status == "PASS" and _eta_start and _eta_end else f"ETA WITHHELD ({_cal_status})"))
                mfe_lines.append(f"- **{role}** — scenario `{b.get('scenario_id','?')}` · current leg `{b.get('current_leg','UNRESOLVED')}` · target `{_tgt}` · invalidation zone `{_inv}` · forecast `{_eta_text}` · **{b.get('probability','—')}%`")
    lines.append(_report_section("6. MFE-MTF micro-timeframe forecast", "\n".join(mfe_lines) if mfe_lines else "MFE-MTF unavailable; upload/ingest completed OHLC for 15M, 1H, 3H and/or 1D to activate the relevant timeframe layer."))
    lines.append(_report_section("7. Wave maps — price + occurrence time", "Each structural scenario retains canonical wave labels and endpoint geometry. MFE-MTF additionally exposes read-only micro pivot points with exact prices/timestamps and renders forecast target and invalidation zones from the same payload. The presentation layer never fabricates observed wave times or prices."))
    subwave = lock.get("subwave_analysis") or {}
    subwave_lines = [f"**Engine:** `{subwave.get('engine','SDE-SUBWAVE-FORECAST-1.6-CORRECTIVE-STRUCTURE-ADJUDICATION')}` · status `{subwave.get('status','LIMITED')}` · authority `CANDIDATE_EVIDENCE_ONLY` · canonical mutation `False`"]
    selected_subwave = subwave.get("selected_candidate") if isinstance(subwave.get("selected_candidate"), Mapping) else None
    if selected_subwave:
        subwave_lines.append(f"**Selected candidate:** `{selected_subwave.get('scenario_id','?')}` · `{selected_subwave.get('pattern_family','UNRESOLVED')}` · parent TF `{selected_subwave.get('parent_timeframe','?')}` · subdivision TF `{selected_subwave.get('source_timeframe','?')}` / degree `{selected_subwave.get('source_degree','L1')}`")
        geom = selected_subwave.get("c_wave_window") or {}
        cstart = geom.get("start") or {}; cend = geom.get("analysis_window_end") or (geom.get("observed_c_endpoint") or {}).get("timestamp") or "UNAVAILABLE"
        subwave_lines.append(f"C-wave candidate window: `{cstart.get('timestamp','UNAVAILABLE')}` at `{cstart.get('price','?')}` → `{cend}`; developing-window assumption `{geom.get('developing_assumption',False)}.")
        _parent_audit = selected_subwave.get("parent_child_geometry_audit") if isinstance(selected_subwave.get("parent_child_geometry_audit"), Mapping) else {}
        _sequence_audit = selected_subwave.get("child_sequence_coverage_audit") if isinstance(selected_subwave.get("child_sequence_coverage_audit"), Mapping) else {}
        subwave_lines.append(f"**Parent/child geometry audit:** `{_parent_audit.get('status','NOT_RECORDED')}` · geometry pass `{_parent_audit.get('parent_child_geometry_pass','UNKNOWN')}` · child endpoint policy `{_parent_audit.get('policy','NOT_RECORDED')}`.")
        _extension = _parent_audit.get("parent_c_endpoint_extension_evidence") if isinstance(_parent_audit.get("parent_c_endpoint_extension_evidence"), Mapping) else None
        if _extension:
            _xe = _extension.get("timestamp", "TIME_UNAVAILABLE")
            _xp = _extension.get("price", "PRICE_UNAVAILABLE")
            subwave_lines.append(f"**Candidate C-endpoint extension (noncanonical):** `{_extension.get('evidence_state','CANDIDATE')}` · `{_extension.get('direction','UNKNOWN')}` · `{_xe}` / `{_xp}` · current-window candidate `{_extension.get('is_current_endpoint_candidate', False)}` · canonical parent endpoint unchanged.")
        subwave_lines.append(f"**Child sequence coverage:** `{_sequence_audit.get('status','NOT_RECORDED')}` · count `{_sequence_audit.get('child_count',selected_subwave.get('completed_subwave_count',0))}` · starts at parent endpoint `{_sequence_audit.get('starts_at_parent_endpoint','UNKNOWN')}` · ends at parent endpoint `{_sequence_audit.get('ends_at_parent_endpoint','UNKNOWN')}` · continuous neighbors `{_sequence_audit.get('contiguous_neighbors','UNKNOWN')}`.")
        subwave_lines.append(f"**Enumerated completed monowave candidates:** `{selected_subwave.get('completed_subwave_count',len(selected_subwave.get('completed_subwaves') or []))}` (full sequence follows; candidate identifiers do not certify NEoWave :3/:5 labels).")
        for sw in (selected_subwave.get("completed_subwaves") or []):
            a, b = sw.get("start") or {}, sw.get("end") or {}
            subwave_lines.append(f"- **{sw.get('label','C.?')}** · `{sw.get('direction','?')}` · `{sw.get('state','CANDIDATE')}` · {a.get('timestamp','TIME_UNAVAILABLE')} / {a.get('price','PRICE_UNAVAILABLE')} → {b.get('timestamp','TIME_UNAVAILABLE')} / {b.get('price','PRICE_UNAVAILABLE')} · confidence `{sw.get('confidence','—')}`")
        _post_parent = subwave.get("current_unassigned_monowave_trace") if isinstance(subwave.get("current_unassigned_monowave_trace"), Mapping) else None
        if _post_parent:
            subwave_lines.append(f"**Current swings after selected parent C endpoint:** `{_post_parent.get('status','LIMITED')}` · timeframe `{_post_parent.get('source_timeframe','UNKNOWN')}` · last bar `{_post_parent.get('last_observed_bar_timestamp','UNKNOWN')}` · freshness `{(_post_parent.get('freshness') or {}).get('status','UNKNOWN')}` · assignment `{_post_parent.get('assignment','UNASSIGNED')}`.")
            subwave_lines.append(f"**Endpoint scope:** `{_post_parent.get('developing_endpoint_semantics','OBSERVED_INTRABAR_CURRENT_EXTREME_CANDIDATE; NOT_EQUIVALENT_TO_BAR_CLOSE')}` · close-side reconciliation `{_post_parent.get('close_side_endpoint_reconciliation','SEPARATE_MFE_CLOSE_SIDE_GATE; NOT_COMPARED_HERE')}`. Different intrabar-extreme and close values are not treated as a same-scope conflict without corresponding close-side evidence; true same-scope timestamp/OHLC/semantic conflicts still block downstream targets.")
            if _post_parent.get("reason"):
                subwave_lines.append(f"  - {_post_parent.get('reason')}")
            for _pw in (_post_parent.get("completed_monowaves") or []):
                _pa, _pb = _pw.get("start") or {}, _pw.get("end") or {}
                subwave_lines.append(f"  - **POST-C `{_pw.get('direction','UNKNOWN')}` candidate** · {_pa.get('timestamp','TIME_UNAVAILABLE')} / {_pa.get('price','PRICE_UNAVAILABLE')} → {_pb.get('timestamp','TIME_UNAVAILABLE')} / {_pb.get('price','PRICE_UNAVAILABLE')} · not assigned to C.n without extension evidence")
            for _pw in (_post_parent.get("developing_monowave_candidates") or []):
                _pa, _pb = _pw.get("start") or {}, _pw.get("current_extreme") or {}
                subwave_lines.append(f"  - **POST-C developing `{_pw.get('direction','UNKNOWN')}` candidate** · {_pa.get('timestamp','TIME_UNAVAILABLE')} / {_pa.get('price','PRICE_UNAVAILABLE')} → {_pb.get('timestamp','TIME_UNAVAILABLE')} / {_pb.get('price','PRICE_UNAVAILABLE')} · non-certifying")
        internal_assessments = selected_subwave.get("internal_structure_assessments") or []
        for assessment in internal_assessments:
            if not isinstance(assessment, Mapping):
                continue
            if assessment.get("status") == "CANDIDATE_CLASSIFICATION_AVAILABLE":
                passed = assessment.get("essential_rules_passed") or []
                failed = assessment.get("essential_rules_failed") or []
                subwave_lines.append(f"**Internal {assessment.get('group_size')}-segment class screen:** `{', '.join(assessment.get('candidate_labels') or [])}` → `{assessment.get('wave_class','INDETERMINATE')}` · skill result `{assessment.get('skill_result_certification','INSUFFICIENT')}` · passed `{len(passed)}` · failed `{len(failed)}` · certification `BLOCKED/NON-CERTIFYING` because the input is SDE candidate evidence. This screen does not name a corrective subtype and does not substitute for CH3–CH12 / CH8 validation.")
                if failed:
                    subwave_lines.append(f"  - Candidate rule failures: `{', '.join(str(x) for x in failed)}`")
                    _metrics = assessment.get("metrics") if isinstance(assessment.get("metrics"), Mapping) else {}
                    _lengths = _metrics.get("wave_lengths") if isinstance(_metrics.get("wave_lengths"), Mapping) else {}
                    if "E7_wave3_not_shortest" in failed and all(k in _lengths for k in ("w1", "w3", "w5")):
                        _w1, _w3, _w5 = (_display_price(_lengths[k]) for k in ("w1", "w3", "w5"))
                        subwave_lines.append(f"  - E7 diagnostic lengths: W1 `{_w1}`, W3 `{_w3}`, W5 `{_w5}`; rule expects W3 not to be the shortest of W1/W3/W5. Measurements are candidate-input diagnostics, not certification.")
            else:
                subwave_lines.append(f"**Internal {assessment.get('group_size','?')}-segment class screen:** `{assessment.get('status','LIMITED')}` — {assessment.get('reason','Insufficient contiguous endpoints/indexes')}")
        active = selected_subwave.get("current_subwave_candidate")
        if isinstance(active, Mapping):
            a, b = active.get("start") or {}, active.get("current_extreme") or {}
            subwave_lines.append(f"**Current internal candidate:** `{active.get('display_label') or active.get('label')}` · direction `{active.get('direction','?')}` · start `{a.get('timestamp','TIME_UNAVAILABLE')}` / `{a.get('price','PRICE_UNAVAILABLE')}` → current observed extreme `{b.get('timestamp','TIME_UNAVAILABLE')}` / `{b.get('price','PRICE_UNAVAILABLE')}`. This is an ordinal monowave candidate, not a certified Neely :3/:5 label.")
        if selected_subwave.get("status") == "BLOCKED_PARENT_CHILD_WINDOW_MISMATCH":
            subwave_lines.append("**Current subwave/forecast withheld:** the declared developing parent C endpoint is stale relative to the immutable cutoff; the renderer will not extend child monowaves beyond the supplied parent C geometry.")
        elif selected_subwave.get("status") == "HISTORICAL_SUBDIVISION_ONLY":
            subwave_lines.append("**Historical subdivision only:** the parent C endpoint predates the immutable cutoff beyond the timeframe tolerance. No current next-monowave target or ETA is permitted from this parent count.")
        elif _sequence_audit.get("status") == "CURRENT_DEVELOPING_PARTIAL_SEQUENCE_BOUNDARIES_MATCH":
            subwave_lines.append("**Current developing sequence:** parent-start linkage, completed-child continuity and developing extreme-to-parent-endpoint linkage pass, but the final child is still developing; this is partial candidate evidence, not a completed C-wave subdivision.")
        elif _sequence_audit.get("status") != "FULL_PARENT_COVERAGE":
            subwave_lines.append("**Coverage warning:** one or more parent/child boundary pivots or shared child pivots fail timestamp-and-price matching; the sequence remains partial candidate evidence and no next-monowave target/ETA is permitted.")
        projection = selected_subwave.get("next_monowave_projection") or {}
        target = projection.get("target") or {}; window = projection.get("time_window") or {}
        if projection.get("status") == "AVAILABLE_NON_CERTIFYING_STATISTICAL_PROJECTION" and target:
            _eta_status = projection.get("time_eta_status") or (window.get("calendar_status") if isinstance(window, Mapping) else None) or "UNKNOWN"
            _eta_start = window.get("start") or "UNAVAILABLE"
            _eta_end = window.get("end") or "UNAVAILABLE"
            _eta_note = "" if _eta_status == "PASS" else f" ETA withheld: `{_eta_status}`; no verified calendar was available for the full horizon."
            subwave_lines.append(f"**Conditional next-monowave projection:** `{projection.get('expected_direction')}` · price range **{_display_range(target)}** · estimated time `{_eta_start}` to `{_eta_end}` · calendar ETA `{_eta_status}` · median `{window.get('median_bars','?')}` bars · comparable samples `{projection.get('sample_count','?')}. Basis: `{projection.get('calculation_basis')}`. This is a historical-distribution heuristic, not a source-rule/GSI target or locked level.{_eta_note}")
        else:
            _reason = projection.get('reason') or 'Insufficient governed comparable-wave evidence; no target or ETA fabricated.'
            if projection.get("time_eta_status") and projection.get("time_eta_status") != "PASS":
                _reason += f" Exchange-session ETA withheld: {projection.get('time_eta_status')}."
            subwave_lines.append(f"**Conditional next-monowave projection:** `{projection.get('status','LIMITED')}` — {_reason}")
        mfe_forecasts = selected_subwave.get("next_monowave_forecasts") or []
        if mfe_forecasts:
            subwave_lines.append("**Separate MFE current-leg forecasts (not the historical next-monowave projection):**")
            for fc in mfe_forecasts:
                t, tw = fc.get("target") or {}, fc.get("time_window") or {}
                subwave_lines.append(f"- `{fc.get('timeframe')}` / `{fc.get('role')}` · `{fc.get('current_leg') or 'CURRENT LEG UNRESOLVED'}` · target `{_display_range(t)}` · forecast time `{tw.get('start') or 'UNAVAILABLE'}` → `{tw.get('end') or 'UNAVAILABLE'}` · calendar `{tw.get('calendar_status','UNKNOWN')}` · `{fc.get('probability','—')}%` · authority `CANDIDATE_EVIDENCE_ONLY`.")
    else:
        subwave_lines.append(str(subwave.get("reason") or "No eligible provisional correction C-wave geometry was available to subdivide. The runtime leaves the subdivision unresolved and does not fabricate subwaves or targets."))
    _minor = subwave.get("current_leg_structural_candidates") if isinstance(subwave.get("current_leg_structural_candidates"), Mapping) else {}
    if _minor:
        _minor_source_tf = str(_minor.get("candidate_source_timeframe") or _minor.get("source_timeframe") or "UNAVAILABLE")
        _minor_parent_tf = str(_minor.get("parent_timeframe") or "UNRESOLVED")
        _minor_swing_count = _minor.get("connected_swing_count")
        _minor_swing_text = str(_minor_swing_count) if _minor_swing_count is not None else "NOT EVALUATED"
        _minor_source_freshness = _minor.get("source_data_freshness") if isinstance(_minor.get("source_data_freshness"), Mapping) else {}
        _minor_source_audit = _minor.get("source_trace_audit") if isinstance(_minor.get("source_trace_audit"), Mapping) else {}
        subwave_lines.append(f"**Current minor corrective-structure candidates:** engine `{_minor.get('engine','UNKNOWN')}` · status `{_minor.get('status','LIMITED')}` · candidate source timeframe `{_minor_source_tf}` · parent timeframe `{_minor_parent_tf}` · connected swings `{_minor_swing_text}` · source freshness `{_minor_source_freshness.get('status', _minor_source_audit.get('status', 'UNKNOWN'))}` · parent assignment `{_minor.get('parent_assignment','UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED')}` · authority `CANDIDATE_EVIDENCE_ONLY`.")
        if _minor_source_audit.get("reason") or _minor_source_freshness.get("reason"):
            subwave_lines.append(f"**Minor candidate source gate:** `{_minor_source_audit.get('status', _minor_source_freshness.get('status', _minor.get('status','UNKNOWN')))}` — {_minor_source_audit.get('reason') or _minor_source_freshness.get('reason')}. Higher-timeframe substitution is forbidden; an MFE reconciliation block does not suppress an eligible independent 15M registry.")
        if _minor.get("latest_current_leg"):
            _latest_leg = _minor.get("latest_current_leg") or {}
            _la, _lb = _latest_leg.get("start") or {}, _latest_leg.get("end") or {}
            subwave_lines.append(f"  - Current trace endpoint: `{_latest_leg.get('direction','UNKNOWN')}` · {_la.get('timestamp','UNKNOWN')} / {_la.get('price','UNKNOWN')} → {_lb.get('timestamp','UNKNOWN')} / {_lb.get('price','UNKNOWN')} · state `{_latest_leg.get('state','UNKNOWN')}`.")
        _minor_rows = [x for x in (_minor.get("candidates") or []) if isinstance(x, Mapping)]
        _family_order = ["ZIGZAG", "FLAT", "DOUBLE_CORRECTION", "TRIPLE_CORRECTION", "TRIANGLE", "DIAMETRIC", "SYMMETRICAL"]
        _family_forms = {"ZIGZAG": "A-B-C", "FLAT": "A-B-C", "DOUBLE_CORRECTION": "W-X-Y",
                         "TRIPLE_CORRECTION": "W-X-Y-X-Z", "TRIANGLE": "A-B-C-D-E", "DIAMETRIC": "A-B-C-D-E-F-G",
                         "SYMMETRICAL": "A-B-C-D-E-F-G-H-I"}
        _family_audit = [x for x in (_minor.get("family_generation_audit") or []) if isinstance(x, Mapping)]
        _audit_by_family = {str(x.get("pattern_family")): x for x in _family_audit}
        _grouped_minor: dict[str, list[Mapping[str, Any]]] = {fam: [] for fam in _family_order}
        for _row in _minor_rows:
            _fam = str(_row.get("pattern_family") or "UNKNOWN")
            _grouped_minor.setdefault(_fam, []).append(_row)
        _status_priority = {"UNDERDETERMINED_NESTED_SUBDIVISION_REQUIRED": 0,
                            "UNDERDETERMINED_MISSING_NESTED_POLYWAVES": 0,
                            "UNDERDETERMINED_CH8_TRIANGLE_VALIDATION_REQUIRED": 0,
                            "UNDERDETERMINED_DIAMETRIC_RULE_ADJUDICATION_REQUIRED": 0,
                            "UNDERDETERMINED_SYMMETRICAL_RULE_ADJUDICATION_REQUIRED": 0,
                            "UNDERDETERMINED_SYMMETRICAL_CONTEXT_REQUIRED": 0,
                            "REJECTED_GEOMETRY": 1}
        for _fam in _grouped_minor:
            # Within each family, probability rank determines order. Rejected
            # geometry stays present (with a score penalty and status), rather
            # than being silently hidden behind all underdetermined rows.
            _grouped_minor[_fam].sort(key=lambda x: (-float(x.get("candidate_probability_pct") or 0.0),
                                                     int(x.get("rank") or 9999), str(x.get("candidate_id") or "")))
        _prob_model = str(_minor.get("probability_model") or "UNAVAILABLE")
        _family_probability_sum = sum(float(x.get("family_probability_pct") or 0.0) for x in _family_audit)
        _candidate_probability_sum = sum(float(x.get("candidate_probability_pct") or 0.0) for x in _minor_rows)
        _under_total = sum(1 for x in _minor_rows if str((x.get('adjudication') or {}).get('status','')).startswith('UNDERDETERMINED'))
        _rejected_total = sum(1 for x in _minor_rows if str((x.get('adjudication') or {}).get('status','')) == 'REJECTED_GEOMETRY')
        _supported_total = sum(1 for x in _minor_rows if str((x.get('adjudication') or {}).get('status','')).upper() in {'SUPPORTED','PASS_SUPPORTED','CONFIRMED'})
        _full_generated_total = sum(int(x.get('generated_candidate_count') or 0) for x in _family_audit)
        _full_under_total = sum(int(x.get('underdetermined_count') or 0) for x in _family_audit)
        _full_rejected_total = sum(int(x.get('rejected_geometry_count') or 0) for x in _family_audit)
        _excluded_under_total = sum(int(x.get('excluded_underdetermined_count') or 0) for x in _family_audit)
        _excluded_rejected_total = sum(int(x.get('excluded_rejected_geometry_count') or 0) for x in _family_audit)
        _excluded_total = sum(int(x.get('excluded_by_candidate_cap_count') or 0) for x in _family_audit)
        subwave_lines.append(f"**Candidate-family generation audit:** expected families `{len(_family_order)}` · full bounded search generated `{_full_generated_total}` · returned for review `{len(_minor_rows)}` · omitted by per-family cap `{_excluded_total}`. FULL-SEARCH outcome counts: underdetermined `{_full_under_total}` · preliminary geometry-rejected `{_full_rejected_total}`. RETURNED subset: source-adjudicated supported/confirmed `{_supported_total}` · underdetermined `{_under_total}` · geometry-rejected `{_rejected_total}`. CAP-OMITTED subset: underdetermined `{_excluded_under_total}` · geometry-rejected `{_excluded_rejected_total}`. ‘Supported’ means source-adjudicated supported/confirmed; a geometry pass is not support or certification. Rejection-reason tallies are non-exclusive and may count several issues for one candidate.")
        _supported_weight_sum = sum(float(x.get("supported_set_relative_weight_pct") or 0.0) for x in _minor_rows if x.get("supported_set_relative_weight_pct") is not None)
        _pass_weight_sum = sum(float(x.get("preliminary_geometry_pass_conditional_weight_pct") or 0.0) for x in _minor_rows if x.get("preliminary_geometry_pass_conditional_weight_pct") is not None)
        _prob_semantics = _minor.get("probability_semantics") if isinstance(_minor.get("probability_semantics"), Mapping) else {}
        _minor_payload_sha = str(_minor.get("payload_sha256") or "UNAVAILABLE")
        if _minor_payload_sha != "UNAVAILABLE":
            subwave_lines.append(f"**Minor-candidate payload identity:** `MINOR_CANDIDATE_PAYLOAD_SHA256: {_minor_payload_sha}`. Pine and this report must embed this exact identity; the render manifest audits cross-artifact matching.")
        if _minor_rows:
            subwave_lines.append(f"**Probabilistic micro-leg candidates — auditable relative weights:** model `{_prob_model}` · retained-set relative-weight sum `{_candidate_probability_sum:.2f}%` · non-rejected/underdetermined conditional weight sum `{_supported_weight_sum:.2f}%` · preliminary-geometry-pass conditional weight sum `{_pass_weight_sum:.2f}%`. These sums have different denominators and MUST NOT be compared as if they were a single probability scale. Empirical probability: `NOT AVAILABLE` (`{_prob_semantics.get('calibration_status','NOT_CALIBRATED')}`); the runtime has no outcome backtest/calibration curve. Geometry-rejected hypotheses remain visible and separately flagged.")
        else:
            subwave_lines.append("**Candidate weights:** NOT APPLICABLE — no hypotheses were generated; zero candidate rows are not interpreted as zero probability for any family.")
        _recursive_audit = _minor.get("recursive_expansion_audit") if isinstance(_minor.get("recursive_expansion_audit"), Mapping) else {}
        if _recursive_audit:
            subwave_lines.append(f"**Iterative multi-degree candidate composition:** `{_recursive_audit.get('status','UNAVAILABLE')}` · top hypotheses expanded `{_recursive_audit.get('deepened_root_candidate_count',0)}` · maximum candidate depth `{_recursive_audit.get('maximum_depth',0)}` · deeper nodes generated `{_recursive_audit.get('recursive_nodes_used',0)}` · nodes omitted by explicit recursion budget `{_recursive_audit.get('recursive_nodes_skipped_by_budget',0)}`. Constituents are re-partitioned only where connected child swings exist; SDE-local degrees remain non-canonical; these results do not assert that any parent/child structure is certified.")
        _ch3_mono_audit = _minor.get("chapter3_mono_context_audit") if isinstance(_minor.get("chapter3_mono_context_audit"), Mapping) else {}
        if _ch3_mono_audit:
            _ch3_inventory = _ch3_mono_audit.get("source_inventory") if isinstance(_ch3_mono_audit.get("source_inventory"), Mapping) else {}
            subwave_lines.append(f"**Chapter 3 source-context integration:** `{_ch3_mono_audit.get('status','UNAVAILABLE')}` · completed monowaves `{_ch3_mono_audit.get('completed_monowave_count',0)}` · M0–M3 contexts `{_ch3_mono_audit.get('context_count',0)}` · untestable windows `{_ch3_mono_audit.get('untestable_window_count',0)}` · paragraph predicates `{_ch3_inventory.get('paragraph_predicates','UNKNOWN')}` · rules 6/7 transforms `{_ch3_inventory.get('rules_6_7_transform_lists','UNKNOWN')}`. Evidence is attached to exact constituent IDs and is NOT used as a heuristic probability or pattern certificate while full source predicates remain partial.")
        _freshness = _minor.get("forecast_freshness") if isinstance(_minor.get("forecast_freshness"), Mapping) else {}
        subwave_lines.append(f"**Forecast freshness:** status `{_freshness.get('status','UNAVAILABLE')}` · evaluated `{_freshness.get('evaluated_at') or _minor.get('generated_at') or 'UNKNOWN'}` · expired ETA objects `{_freshness.get('expired_forecast_item_count',0)}` · action `{_freshness.get('action','REVIEW_FRESHNESS')}`. The immutable analysis cutoff remains `{_minor.get('analysis_cutoff') or 'UNKNOWN'}`; expiry never rewrites the cutoff.")
        _shared_micro = _minor.get("shared_micro_forecast") if isinstance(_minor.get("shared_micro_forecast"), Mapping) else {}
        if _shared_micro:
            subwave_lines.append(f"**Shared current-micro forecast (drawn once; not a separate target set for every candidate):** ID `{_shared_micro.get('id','UNKNOWN')}` · timeframe `{_shared_micro.get('source_timeframe','UNKNOWN')}` · direction `{_shared_micro.get('current_micro_direction','UNKNOWN')}` · price anchor `{_shared_micro.get('current_price_at_cutoff','UNKNOWN')}` · scope `{_shared_micro.get('scope','SHARED_TRACE_ANCHORED')}`. Its continuation/retracement target and time geometry is shared across candidate templates; terminal completion envelopes below remain candidate-conditioned. Branch weights are `{_shared_micro.get('branch_weight_semantics','UNCALIBRATED')}`, not measured probabilities.")
            for _shared_branch in (_shared_micro.get('branches') or []):
                if not isinstance(_shared_branch, Mapping):
                    continue
                _s_target = _shared_branch.get('target') if isinstance(_shared_branch.get('target'), Mapping) else None
                _s_tw = _shared_branch.get('time_window') if isinstance(_shared_branch.get('time_window'), Mapping) else {}
                _s_fresh = _shared_branch.get('forecast_freshness') if isinstance(_shared_branch.get('forecast_freshness'), Mapping) else {}
                _target_gate = _target_direction_gate(_shared_micro.get('current_price_at_cutoff'), _shared_branch.get('direction'), _s_target)
                _gate_failed = _target_gate.get('status') == 'FAIL'
                _target_text = 'WITHHELD_DIRECTION_CONFLICT' if _gate_failed else _display_range(_s_target)
                _eta_text = 'WITHHELD_DIRECTION_CONFLICT' if _gate_failed else f"{_s_tw.get('start') or 'UNAVAILABLE'} → {_s_tw.get('end') or 'UNAVAILABLE'}"
                subwave_lines.append(f"  - **Shared `{_shared_branch.get('role','BRANCH')}` / `{_shared_branch.get('direction','?')}`** — target `{_target_text}` · direction gate `{_target_gate.get('status')}/{_target_gate.get('reason')}` · anchor `{_target_gate.get('anchor','UNAVAILABLE')}` · ETA `{_eta_text}` · ETA state `{('BLOCKED_TARGET_DIRECTION_CONFLICT' if _gate_failed else _s_fresh.get('status') or _shared_branch.get('eta_status') or 'NOT_EVALUATED')}` · relative baseline `{float(_shared_branch.get('conditional_probability_pct') or 0.0):.2f}%` · invalidation `{((_shared_branch.get('invalidation') or {}).get('price','UNAVAILABLE'))}`. Shared trace-anchored geometry; not an independent candidate-specific forecast.")
        for _fam in _family_order:
            _fa = _audit_by_family.get(_fam, {})
            _family_rows = _grouped_minor.get(_fam, [])
            _generated = int(_fa.get("generated_candidate_count", len(_family_rows)) or 0)
            _returned = int(_fa.get("returned_candidate_count", len(_family_rows)) or 0)
            _under = int(_fa.get("underdetermined_count", sum(1 for x in _family_rows if str((x.get("adjudication") or {}).get("status", "")).startswith("UNDERDETERMINED"))) or 0)
            _rejected = int(_fa.get("rejected_geometry_count", sum(1 for x in _family_rows if str((x.get("adjudication") or {}).get("status", "")) == "REJECTED_GEOMETRY")) or 0)
            _family_status = str(_fa.get("family_status") or ("HAS_UNDERDETERMINED_CANDIDATE" if _under else "ALL_CANDIDATES_REJECTED_GEOMETRY" if _generated else "NO_HYPOTHESIS_GENERATED"))
            _reason = str(_fa.get("reason") or "No family-specific generation audit supplied by this payload.")
            _family_prob = float(_fa.get("family_probability_pct") or 0.0)
            _compatible_family_prob = _fa.get("geometry_compatible_conditional_weight_pct")
            _pass_family_prob = _fa.get("preliminary_geometry_pass_conditional_weight_pct")
            _excluded = int(_fa.get("excluded_by_candidate_cap_count", max(0, _generated - _returned)) or 0)
            _coverage = _fa.get("search_coverage") if isinstance(_fa.get("search_coverage"), Mapping) else {}
            _coverage_text = (f" · bounded search `{_coverage.get('enumerated_groupings','N/A')}/{_coverage.get('theoretical_contiguous_groupings','N/A')}` groupings · exhaustive `{_coverage.get('coverage_complete_for_bounded_suffix_space','N/A')}" if _coverage else "")
            _reason_counts = _fa.get("geometry_rejection_reason_counts") if isinstance(_fa.get("geometry_rejection_reason_counts"), Mapping) else {}
            _reason_text = f" · rejection reasons `{json.dumps(dict(_reason_counts), sort_keys=True)}`" if _reason_counts else ""
            _returned_states = _fa.get("returned_status_counts") if isinstance(_fa.get("returned_status_counts"), Mapping) else {}
            _excluded_states = _fa.get("excluded_by_cap_status_counts") if isinstance(_fa.get("excluded_by_cap_status_counts"), Mapping) else {}
            _returned_states_text = json.dumps(dict(_returned_states), sort_keys=True) if _returned_states else "{}"
            _excluded_states_text = json.dumps(dict(_excluded_states), sort_keys=True) if _excluded_states else "{}"
            subwave_lines.append(f"  - **`{_fam}` / `{_family_forms[_fam]}`** — retained-set *uncalibrated relative weight* `{_family_prob:.2f}%` · non-rejected returned-set weight `{_compatible_family_prob if _compatible_family_prob is not None else 'N/A'}%` · preliminary-screen-PASS conditional weight `{_pass_family_prob if _pass_family_prob is not None else 'N/A'}%` · full search `{_generated}` · returned `{_returned}` · omitted by cap `{_excluded}` · full-search underdetermined `{_under}` · full-search geometry-rejected `{_rejected}` · returned status counts `{_returned_states_text}` · cap-excluded status counts `{_excluded_states_text}` · family status `{_family_status}`{_coverage_text}{_reason_text}. {_reason}")
        # Keep the full candidate audit, but order the visible detail globally by
        # retained-set relative weight. Family-level blocks belong in the family audit,
        # not in the candidate-card ordering.
        _minor_display: list[Mapping[str, Any]] = sorted(
            _minor_rows, key=_minor_candidate_sort_key)
        subwave_lines.append(f"**Displayed hypothesis detail:** `{len(_minor_display)}` of `{len(_minor_rows)}` returned candidates, sorted globally by retained-set relative weight (descending). This detailed report remains the complete audit; the web/Pine default shortlist uses non-rejected candidates with retained-set relative weight >{MINOR_CANDIDATE_WEIGHT_THRESHOLD_PCT:.0f}%, or the top three non-rejected rows when none qualify (top three audit-only if every candidate is rejected). Candidates excluded by the generator's per-family cap are disclosed in each family audit.")
        for _display_rank, _candidate in enumerate(_minor_display, 1):
            _adj = _candidate.get("adjudication") if isinstance(_candidate.get("adjudication"), Mapping) else {}
            _geom = _candidate.get("geometry_audit") if isinstance(_candidate.get("geometry_audit"), Mapping) else {}
            _cand_prob = float(_candidate.get("candidate_probability_pct") or 0.0)
            _fam_prob = float(_candidate.get("family_probability_pct") or 0.0)
            _within_prob = float(_candidate.get("within_family_probability_pct") or 0.0)
            _compatible_weight = _candidate.get("supported_set_relative_weight_pct")
            _pass_weight = _candidate.get("preliminary_geometry_pass_conditional_weight_pct")
            _fresh = _candidate.get("forecast_freshness") if isinstance(_candidate.get("forecast_freshness"), Mapping) else {}
            subwave_lines.append(f"  - **Display rank {_display_rank} · source rank {_candidate.get('rank','?')} · `{_candidate.get('display_form','?')}` / `{_candidate.get('pattern_family','UNKNOWN')}` · ID `{_candidate.get('candidate_id','UNASSIGNED')}`** — retained-set relative weight **{_cand_prob:.2f}%**; family weight **{_fam_prob:.2f}%**; within-family weight **{_within_prob:.2f}%**; after excluding rejected geometry `{_compatible_weight if _compatible_weight is not None else 'N/A'}%`; conditional on preliminary screen PASS `{_pass_weight if _pass_weight is not None else 'N/A'}%`; empirical probability `N/A`; calibration `{_candidate.get('calibration_status','NOT_CALIBRATED')}`; evidence score `{float(_candidate.get('heuristic_evidence_score') or 0.0):.2f}`; adjudication `{_adj.get('status','UNDERDETERMINED')}`; geometry `{_geom.get('status','NOT_EVALUATED')}`; forecast freshness `{_fresh.get('status','UNAVAILABLE')}`; includes developing swing `{_candidate.get('includes_developing_swing',False)}`; no certified wave count.")
            _micro = _candidate.get("micro_leg_forecast") if isinstance(_candidate.get("micro_leg_forecast"), Mapping) else {}
            _projection = _micro.get("candidate_completion_projection") if isinstance(_micro.get("candidate_completion_projection"), Mapping) else {}
            _projection_target = _projection.get("target") if isinstance(_projection.get("target"), Mapping) else None
            if not _projection_target:
                _projection_status = str(_projection.get("status") or "NO_CANDIDATE_COMPLETION_PROJECTION_RECORD")
                _projection_reason = str(_projection.get("reason") or _projection.get("withheld_reason") or _projection.get("status_reason") or "Projection/target object was not supplied by the engine.")
                _projection_inv = _projection.get("invalidation") if isinstance(_projection.get("invalidation"), Mapping) else {}
                _projection_tw = _projection.get("time_window") if isinstance(_projection.get("time_window"), Mapping) else {}
                subwave_lines.append(f"    - **Candidate-conditioned terminal target WITHHELD:** status `{_projection_status}` · reason `{_projection_reason}` · invalidation `{_projection_inv.get('price','UNAVAILABLE')}` · ETA `{_projection_tw.get('start') or 'WITHHELD'} → {_projection_tw.get('end') or 'WITHHELD'}`. This scenario is not treated as covered by another candidate's target.")
            if _projection_target:
                _sub = _projection.get("target_reference") if isinstance(_projection.get("target_reference"), Mapping) else {}
                _inv = _projection.get("invalidation") if isinstance(_projection.get("invalidation"), Mapping) else {}
                _proj_tw = _projection.get("time_window") if isinstance(_projection.get("time_window"), Mapping) else {}
                _proj_fresh = _projection.get("forecast_freshness") if isinstance(_projection.get("forecast_freshness"), Mapping) else {}
                subwave_lines.append(f"    - **Candidate-conditioned terminal completion envelope**: `{_projection.get('status','UNKNOWN')}` · wave `{_projection.get('target_wave','?')}` / `{_projection.get('target_direction','?')}` · target `{_display_range(_projection_target)}` · reference `{_sub.get('wave','?')}` size `{_sub.get('size','?')}` · envelope `{_sub.get('minimum_factor','?')}–{_sub.get('maximum_factor','?')}×` · ETA `{_proj_tw.get('start') or 'WITHHELD'} → {_proj_tw.get('end') or 'WITHHELD'}` · calendar `{_proj_tw.get('status','WITHHELD')}` · ETA freshness `{_proj_fresh.get('status') or _projection.get('eta_status') or 'UNAVAILABLE'}` · candidate-local invalidation `{_inv.get('price','UNAVAILABLE')}`. This is pattern-conditioned but heuristic; not a canonical/locked target.")
            _branches = [x for x in (_micro.get("branches") or []) if isinstance(x, Mapping)]
            for _branch in _branches:
                _b_fresh = _branch.get("forecast_freshness") if isinstance(_branch.get("forecast_freshness"), Mapping) else {}
                subwave_lines.append(f"    - Shared branch link `{_micro.get('shared_forecast_id','UNAVAILABLE')}` / `{_branch.get('role','BRANCH')}`: baseline relative branch weight `{float(_branch.get('conditional_probability_pct') or 0.0):.2f}%`; joint retained-set candidate×branch relative weight `{float(_branch.get('joint_probability_pct') or 0.0):.4f}%`; ETA freshness `{_b_fresh.get('status') or _branch.get('eta_status') or 'UNAVAILABLE'}`. Target/time geometry is shown once in the shared current-micro forecast above, not re-presented as an independent target for each pattern.")
            for _wave in (_candidate.get("waves") or []):
                _wa, _wb = _wave.get("start") or {}, _wave.get("end") or {}
                _src_ids = list(_wave.get("constituent_monowave_ids") or [])
                subwave_lines.append(f"    - `{_wave.get('label','?')}` / `{_wave.get('direction','?')}` · {_wa.get('timestamp','UNKNOWN')} / {_wa.get('price','UNKNOWN')} → {_wb.get('timestamp','UNKNOWN')} / {_wb.get('price','UNKNOWN')} · constituent raw monowaves `{', '.join(str(x) for x in _src_ids) if _src_ids else (_wave.get('source_monowave_id') or 'UNASSIGNED')}`")
            _issues = list(_geom.get("issues") or [])
            if _issues:
                subwave_lines.append(f"    - Geometry reasons: `{', '.join(str(x) for x in _issues)}`")
            if str(_candidate.get("pattern_family") or "").upper() == "DIAMETRIC":
                _dia_diag = {k: _geom.get(k) for k in ("direction_sequence", "leg_durations_seconds", "duration_ratios_to_median", "leg_magnitudes", "magnitude_ratios_to_median", "required_followup", "screen_scope") if k in _geom}
                subwave_lines.append(f"    - **Diametric seven-leg diagnostic (non-certifying):** `{json.dumps(_dia_diag, sort_keys=True, default=str)}`")
            _missing = list(_adj.get("missing_evidence") or [])
            if _missing:
                subwave_lines.append(f"    - Missing adjudication evidence: `{', '.join(str(x) for x in _missing)}`")
            _ch3_lower = _candidate.get("chapter3_lower_degree_evidence") if isinstance(_candidate.get("chapter3_lower_degree_evidence"), Mapping) else {}
            if _ch3_lower:
                _ch3_contexts = [_x for _x in (_ch3_lower.get("rule_contexts") or []) if isinstance(_x, Mapping)]
                _ch3_context_summary = "; ".join(f"{_x.get('source_monowave_id')}={_x.get('rule_identifier') or 'R?'}-{_x.get('condition_identifier') or 'C?'} [{_x.get('transformation_status') or 'TRANSFORM_UNRESOLVED'}]" for _x in _ch3_contexts[:8])
                subwave_lines.append(f"    - **Chapter 3 lower-degree trace:** `{_ch3_lower.get('status','UNAVAILABLE')}` · candidate constituent monowaves `{len(_ch3_lower.get('candidate_source_monowave_ids') or [])}` · linked Rule/Condition contexts `{_ch3_lower.get('linked_rule_context_count',0)}` · context examples `{_ch3_context_summary or 'NONE'}` · used in heuristic weight `False`. This joins source context to a hypothesis but does not certify A/B/C labels.")
            _nested_audit = _candidate.get("nested_hypothesis_audit") if isinstance(_candidate.get("nested_hypothesis_audit"), Mapping) else {}
            if _nested_audit:
                _nested_slots = [x for x in (_nested_audit.get("slots") or []) if isinstance(x, Mapping)]
                _nested_catalogue = [f"{x.get('family')}/{x.get('display_form')}" for x in (_nested_audit.get("candidate_template_catalogue") or []) if isinstance(x, Mapping)]
                subwave_lines.append(f"    - **Nested candidate audit:** `{_nested_audit.get('status','UNAVAILABLE')}` · reported depth `{_nested_audit.get('recursion_depth',2)}` / max `{_nested_audit.get('maximum_recursion_depth',2)}` · slots `{len(_nested_slots)}` · generated child hypotheses `{_nested_audit.get('generated_candidate_count',0)}` · underdetermined `{_nested_audit.get('underdetermined_count',0)}` · geometry-rejected `{_nested_audit.get('rejected_geometry_count',0)}` · recursive budget used/skipped `{_nested_audit.get('recursive_nodes_used',0)}/{_nested_audit.get('recursive_nodes_skipped_by_budget',0)}` · template catalogue `{', '.join(_nested_catalogue)}`. Each generated child remains non-certifying; templates that lack sufficient connected child swings are listed as not generated, not silently dropped.")
                for _nested_entry in _flatten_nested_hypothesis_tree(_candidate):
                    _nested = _nested_entry["candidate"]
                    _slot_label = str(_nested_entry.get("parent_wave_label") or "?")
                    _nested_depth = int(_nested_entry.get("candidate_depth") or 2)
                    _nested_parent_id = str(_nested_entry.get("parent_candidate_id") or _candidate.get("candidate_id") or "UNASSIGNED")
                    _nested_geom = _nested.get("geometry_audit") if isinstance(_nested.get("geometry_audit"), Mapping) else {}
                    _nested_adj = _nested.get("adjudication") if isinstance(_nested.get("adjudication"), Mapping) else {}
                    _nested_ids = sorted({str(i) for w in (_nested.get("waves") or []) if isinstance(w, Mapping) for i in (w.get("constituent_monowave_ids") or [])})
                    subwave_lines.append(f"      - Nested ID `{_nested.get('candidate_id','UNASSIGNED')}` · depth `{_nested_depth}` · immediate parent `{_nested_parent_id}` · parent wave `{_slot_label}` · `{_nested.get('display_form','?')}` / `{_nested.get('pattern_family','UNKNOWN')}` · partition `{_nested.get('partition_swing_counts',[])}` · geometry `{_nested_geom.get('status','NOT_EVALUATED')}` · adjudication `{_nested_adj.get('status','UNDERDETERMINED')}` · constituent source swings `{', '.join(_nested_ids) or 'UNASSIGNED'}` · state `NESTED_CANDIDATE_ONLY_NOT_CERTIFIED`.")
                for _slot in _nested_slots:
                    for _pending in (_slot.get("not_generated_templates") or []):
                        if isinstance(_pending, Mapping):
                            subwave_lines.append(f"      - Nested template `{_pending.get('family')}` / `{_pending.get('display_form')}`: `{_pending.get('status')}` — connected child swings `{_pending.get('available_connected_child_swings')}`; requires `{_pending.get('required_group_count')}`.")
    subwave_lines.append("Governance: retained-set weights are uncalibrated ranking weights; geometry-compatible and preliminary-pass conditional weights use explicitly different denominators; empirical probability remains unavailable until a timestamped walk-forward outcome backtest and calibration audit exist. Shared current-micro target/time geometry is trace-anchored and shown once; terminal-wave envelopes are candidate-conditioned and separate. `C.n`, `A-B-C`, `W-X-Y`, `W-X-Y-X-Z` and `A-B-C-D-E` remain non-certified hypotheses. Nested templates are listed but not asserted valid without finer connected data. Geometry screens do not replace nested subdivision analysis, CH3–CH12, or CH8. Expired ETAs require fresh OHLC; immutable cutoff is not rewritten. Certification and Level Lock are unchanged.")
    lines.append(_report_section("7A. C-wave subdivision and next-monowave price/time forecast", "\n".join(subwave_lines)))

    # Independent forecast matrix: the current-mono forecast must be visible even
    # when the historical parent-C subdivision is blocked/stale. It is a separate,
    # non-certifying evidence layer with per-timeframe source freshness and its own
    # primary/alternate target, invalidation and ETA rows.
    _recursive = _recursive_source
    _recursive_rows = _recursive_rows_source
    _recursive_lines = [
        f"**Engine:** `{_recursive.get('engine','UNAVAILABLE')}` · status `{_recursive.get('status','UNAVAILABLE')}` · authority `PROVISIONAL_FORECAST_EVIDENCE_ONLY` · cutoff `{_recursive.get('analysis_cutoff') or _subwave_report.get('analysis_cutoff') or 'UNAVAILABLE'}` · cutoff matches parent `{_recursive_cutoff_match}` · payload hash `{_recursive_payload_hash_status}` · payload SHA-256 `{_recursive.get('payload_sha256','MISSING') }.",
        "This matrix is independent of the selected historical C-wave endpoint. It deliberately separates (a) current monowave direction candidates, (b) Chapter 3 Rule/Condition measurements, (c) provisional empirical target envelopes, and (d) certification. A measured R1–R7 identifier is not by itself a price target or a certified wave label.",
    ]
    _coverage_audit = _recursive.get("coverage_audit") if isinstance(_recursive.get("coverage_audit"), Mapping) else {}
    if _coverage_audit:
        _coverage_status = _recursive.get("forecast_coverage_status", "UNKNOWN")
        _covered_n = int(_coverage_audit.get("timeframes_with_any_forward_eligible_branch") or 0)
        _expected_n = int(_coverage_audit.get("expected_timeframe_count") or 6)
        _recursive_lines.append(f"**Forecast coverage:** `{_coverage_status}` · forward-eligible timeframe count `{_covered_n}/{_expected_n}`. Matrix rows are not synonymous with usable forward forecasts; each TF must have a fresh source and at least one target that remains forward-reachable at cutoff.")
    if not _recursive_rows:
        _recursive_lines.append("No recursive multi-timeframe rows were supplied by the engine. This is an integration failure, not evidence that no target exists.")
    for _tfrow in _recursive_rows:
        _tf = str(_tfrow.get("timeframe") or "TF")
        _leg = _tfrow.get("current_leg") if isinstance(_tfrow.get("current_leg"), Mapping) else {}
        _start = _leg.get("start") if isinstance(_leg.get("start"), Mapping) else {}
        _extreme = _leg.get("current_extreme") if isinstance(_leg.get("current_extreme"), Mapping) else {}
        _rule = _tfrow.get("chapter3_identifier") if isinstance(_tfrow.get("chapter3_identifier"), Mapping) else {}
        _rule_id = _rule.get("rule_identifier") or "R?"
        _cond_id = _rule.get("condition_identifier")
        _rule_text = f"{_rule_id}{('-' + str(_cond_id)) if _cond_id else ''}" if _rule.get("status") == "IDENTIFIED_MEASUREMENT_ONLY" else f"UNTESTABLE ({_rule.get('status','NOT_RECORDED')})"
        _ratio = (_leg.get("close_retracement_since_extreme_ratio"))
        _ratio_text = f"{float(_ratio):.1%}" if isinstance(_ratio, (int, float)) else "UNAVAILABLE"
        _source_stale = str(_tfrow.get("source_cutoff_status") or "UNKNOWN") != "MATCHES_GLOBAL_CUTOFF"
        _recursive_lines.append(
            f"### {_tf} · current leg candidate `{_leg.get('direction','UNRESOLVED')}` / degree candidate `{_leg.get('degree_candidate','UNRESOLVED')}` · source as-of `{_tfrow.get('timeframe_as_of','UNAVAILABLE')}` · frame source `{_tfrow.get('timeframe_source_mode','NATIVE_CANONICAL_FRAME')}` · retracement since extreme `{_ratio_text}`."
        )
        if _tfrow.get("forecast_withheld_reason") or _tfrow.get("candidate_geometry_audit"):
            _ga = _tfrow.get("candidate_geometry_audit") if isinstance(_tfrow.get("candidate_geometry_audit"), Mapping) else {}
            _recursive_lines.append(f"**Candidate geometry audit:** timeframe status `{_tfrow.get('status','UNKNOWN')}` · reason `{_tfrow.get('forecast_withheld_reason') or _ga.get('_candidate_geometry_error') or _ga.get('status') or 'NOT_RECORDED'}` · endpoints `{_ga.get('start_timestamp', 'UNAVAILABLE')} → {_ga.get('extreme_timestamp','UNAVAILABLE')}` · last admitted bar `{_ga.get('timeframe_last_admitted_bar','UNAVAILABLE')}`. No target is emitted from invalid pivot geometry.")
        _recursive_lines.append(
            f"Observed candidate: `{_start.get('timestamp','TIME_UNAVAILABLE')}` at **{_display_price(_start.get('price'))}** → `{_extreme.get('timestamp','TIME_UNAVAILABLE')}` at **{_display_price(_extreme.get('price'))}**. Chapter 3 measured identifier: **`{_rule_text}`**. Measurement status `{_rule.get('status','NOT_RECORDED')}`; semantic boundary: identifier measurement alone does not select an impulse/corrective subwave number."
        )
        _ch3_pipe = _rule.get("preconstructive_pipeline") if isinstance(_rule.get("preconstructive_pipeline"), Mapping) else {}
        if _ch3_pipe:
            _latest_ctx = _ch3_pipe.get("latest_rule_context") if isinstance(_ch3_pipe.get("latest_rule_context"), Mapping) else {}
            _transform = _latest_ctx.get("rule_identifier_transformation") if isinstance(_latest_ctx.get("rule_identifier_transformation"), Mapping) else {}
            _labels = [f"{x.get('label')}[{x.get('tier')}]" for x in (_transform.get("candidate_labels") or []) if isinstance(x, Mapping)]
            _recursive_lines.append(
                f"**Chapter 3 pre-constructive trace:** engine `{_ch3_pipe.get('engine','UNKNOWN')}` · `{_ch3_pipe.get('status','UNKNOWN')}` · connected rule contexts `{_ch3_pipe.get('context_count',0)}` · untestable windows `{_ch3_pipe.get('untestable_window_count',0)}` · latest transform `{_transform.get('status','UNAVAILABLE')}` · candidate labels `{', '.join(_labels) if _labels else 'none source-attested for this context'}` · Position Indicator template matches `{_ch3_pipe.get('position_indicator_template_match_count',0)}` · Pattern Isolation candidates `{_ch3_pipe.get('pattern_isolation_candidate_count',0)}."
            )
            _inventory = _ch3_pipe.get("source_inventory") if isinstance(_ch3_pipe.get("source_inventory"), Mapping) else {}
            if _inventory:
                _recursive_lines.append(f"CH3 limits: rules 6/7 structure transforms `{_inventory.get('rules_6_7_transform_lists','UNKNOWN')}`; complete paragraph predicates `{_inventory.get('paragraph_predicates','UNKNOWN')}`; compound PI templates retained but not executed `{_inventory.get('compound_position_indicator_templates_not_executed',0)}. Candidate lists do not certify a label.")
        if _tfrow.get("timeframe_source_mode", "NATIVE_CANONICAL_FRAME").startswith("FORECAST_ONLY_PARTIAL_"):
            _recursive_lines.append("**FORECAST-ONLY PARTIAL PERIOD BAR** — this weekly/monthly leg context is aggregated from completed daily OHLC through the immutable cutoff; it is not a completed weekly/monthly candle and does not mutate canonical structure.")
        if _source_stale:
            _recursive_lines.append(f"**SOURCE STALE AT GLOBAL CUTOFF** — this timeframe's last admitted bar is `{_tfrow.get('timeframe_as_of','UNAVAILABLE')}` ({_tfrow.get('source_staleness_minutes_vs_global_cutoff','?')} minutes behind cutoff). Price ranges are retained for audit but must not be treated as current-timeframe targets until OHLC is refreshed.")
        _all_branches = _tfrow.get("branches") if isinstance(_tfrow.get("branches"), Mapping) else {}
        _next_mono = _all_branches.get("NEXT_MONOWAVE") if isinstance(_all_branches.get("NEXT_MONOWAVE"), Mapping) else None
        if _next_mono:
            _nm_target = _next_mono.get("target_zone") if isinstance(_next_mono.get("target_zone"), Mapping) else {}
            _nm_inv = _next_mono.get("invalidation_zone") if isinstance(_next_mono.get("invalidation_zone"), Mapping) else {}
            _nm_eta = _next_mono.get("eta") if isinstance(_next_mono.get("eta"), Mapping) else {}
            _nm_fresh = _next_mono.get("global_cutoff_freshness") if isinstance(_next_mono.get("global_cutoff_freshness"), Mapping) else {}
            _nm_gate = _next_mono.get("forward_reachability_audit") if isinstance(_next_mono.get("forward_reachability_audit"), Mapping) else {}
            _nm_target_text = _display_range(_nm_target) if _nm_target.get("low") is not None and _nm_target.get("high") is not None else f"WITHHELD ({_next_mono.get('reason') or _next_mono.get('status','NO_TARGET')})"
            if not _nm_gate.get("forecast_eligible", True):
                _nm_target_text = "AUDIT ONLY / NOT A FORWARD TARGET: " + _nm_target_text
            _nm_inv_text = _display_range(_nm_inv) if _nm_inv.get("low") is not None and _nm_inv.get("high") is not None else "UNAVAILABLE"
            _nm_eta_text = f"{_nm_eta.get('start','WITHHELD')} → {_nm_eta.get('end','WITHHELD')}"
            _nm_eta_expired_at_render = False
            try:
                _nm_eta_end_dt = datetime.fromisoformat(str(_nm_eta.get("end")).replace("Z", "+00:00"))
                if _nm_eta_end_dt.tzinfo is not None:
                    _nm_eta_expired_at_render = _nm_eta_end_dt.astimezone(timezone.utc) <= rendered_at_utc
            except (TypeError, ValueError):
                pass
            if _nm_eta_expired_at_render:
                _nm_eta_text += " (ETA EXPIRED AT REPORT RENDER TIME; IMMUTABLE CUTOFF UNCHANGED)"
            _nm_trace = _next_mono.get("target_derivation_trace") if isinstance(_next_mono.get("target_derivation_trace"), Mapping) else {}
            _nm_diag = _next_mono.get("rule_conditioned_diagnostic") if isinstance(_next_mono.get("rule_conditioned_diagnostic"), Mapping) else {}
            _nm_ch3_n = _nm_trace.get("matched_rule_condition_samples", _nm_diag.get("sample_count", _next_mono.get("rule_conditioned_sample_count", 0)))
            _nm_same_sde_n = _nm_trace.get("same_degree_exact_sample_count", _nm_diag.get("same_degree_exact_sample_count"))
            _nm_dist_n = int(_next_mono.get("selected_distribution_sample_count", _next_mono.get("sample_count")) or 0)
            _nm_same_sde_text = f" · same-SDE CH3 matches n=`{int(_nm_same_sde_n)}`" if isinstance(_nm_same_sde_n, (int, float)) else ""
            if _nm_fresh.get("state") == "EXPIRED_BEFORE_GLOBAL_CUTOFF":
                _nm_eta_text += " (EXPIRED BEFORE GLOBAL CUTOFF)"
            elif "SOURCE_STALE" in str(_nm_fresh.get("state") or ""):
                _nm_eta_text += f" (STALE SOURCE: {_nm_fresh.get('state')})"
            elif _nm_eta.get("calendar_status") not in {"PASS", "PERIOD_CLOSE_ESTIMATE_HOLIDAY_UNVERIFIED"}:
                _nm_eta_text += f" (ETA CALENDAR UNVERIFIED: {_nm_eta.get('calendar_status','UNKNOWN')})"
            elif _nm_eta.get("calendar_status") == "PERIOD_CLOSE_ESTIMATE_HOLIDAY_UNVERIFIED":
                _nm_eta_text += " (WEEKDAY-ONLY PERIOD-CLOSE ESTIMATE; HOLIDAYS UNVERIFIED)"
            _recursive_lines.append(
                f"**NEXT MONOWAVE — explicit projection, independent of PRIMARY/ALTERNATE rank:** direction `{_next_mono.get('direction','UNKNOWN')}` · target **{_nm_target_text}** · invalidation **{_nm_inv_text}** · estimated time `{_nm_eta_text}` · selected distribution samples n=`{_nm_dist_n}` · Rule/Condition-matched outcomes n=`{int(_nm_ch3_n or 0)}`{_nm_same_sde_text} · source degree `{_next_mono.get('forecast_degree','UNKNOWN')}` · model `{_next_mono.get('model','UNKNOWN')}` · generic fallback `{_next_mono.get('generic_fallback_used', False)}`. Invalidation trigger `{_nm_inv.get('trigger') or 'NOT_RECORDED'}`."
            )
        _branches = [("PRIMARY", _tfrow.get("primary")), ("ALTERNATE", _tfrow.get("alternate"))]
        if not isinstance(_tfrow.get("primary"), Mapping) and isinstance(_tfrow.get("branches"), Mapping):
            _branches = [("CONTINUATION", _tfrow["branches"].get("CONTINUATION")), ("NEXT MONOWAVE", _tfrow["branches"].get("NEXT_MONOWAVE"))]
        for _role, _branch in _branches:
            if _role == "INVALIDATION_THIRD_BRANCH" and isinstance(_branch, Mapping):
                _covered = _branch.get("covered_scenarios") or _branch.get("covered_scenario_ids") or []
                if _covered:
                    _recursive_lines.append(f"  - **Residual aggregate branch note:** this row aggregates {len(_covered)} scenario hypotheses and is not one structural pattern. A universal aggregate target is not valid; inspect Section 7A for a candidate-specific terminal projection or its explicit withholding reason for each constituent scenario.")
            if not isinstance(_branch, Mapping):
                _recursive_lines.append(f"- **{_role}:** target/invalidation/ETA unavailable in payload; this should be surfaced as a generation limitation.")
                continue
            _target = _branch.get("target_zone") if isinstance(_branch.get("target_zone"), Mapping) else {}
            _inv = _branch.get("invalidation_zone") if isinstance(_branch.get("invalidation_zone"), Mapping) else {}
            _eta = _branch.get("eta") if isinstance(_branch.get("eta"), Mapping) else {}
            _fresh = _branch.get("global_cutoff_freshness") if isinstance(_branch.get("global_cutoff_freshness"), Mapping) else {}
            _target_text = _display_range(_target) if _target.get("low") is not None and _target.get("high") is not None else f"WITHHELD ({_branch.get('reason') or _branch.get('status','NO_TARGET')})"
            _reach = _branch.get("forward_reachability_audit") if isinstance(_branch.get("forward_reachability_audit"), Mapping) else {}
            if not _reach.get("forecast_eligible", True):
                _target_text = "AUDIT ONLY / NOT FORWARD-ELIGIBLE: " + _target_text
            _inv_text = _display_range(_inv) if _inv.get("low") is not None and _inv.get("high") is not None else "UNAVAILABLE — invalidation geometry not generated"
            _eta_text = f"{_eta.get('start','WITHHELD')} → {_eta.get('end','WITHHELD')}"
            _eta_expired_at_render = False
            try:
                _eta_end_dt_render = datetime.fromisoformat(str(_eta.get("end")).replace("Z", "+00:00"))
                if _eta_end_dt_render.tzinfo is not None:
                    _eta_expired_at_render = _eta_end_dt_render.astimezone(timezone.utc) <= rendered_at_utc
            except (TypeError, ValueError):
                pass
            if _eta_expired_at_render:
                _eta_text += " (ETA EXPIRED AT REPORT RENDER TIME; IMMUTABLE CUTOFF UNCHANGED)"
            _fresh_state = str(_fresh.get("state") or "FRESHNESS_NOT_RECORDED")
            if _fresh_state == "EXPIRED_BEFORE_GLOBAL_CUTOFF":
                _eta_text += " (EXPIRED BEFORE GLOBAL CUTOFF)"
            elif "SOURCE_STALE" in _fresh_state:
                _eta_text += f" (NOT CURRENT: {_fresh_state})"
            elif _eta.get("calendar_status") not in {"PASS", "PERIOD_CLOSE_ESTIMATE_HOLIDAY_UNVERIFIED"}:
                _eta_text += f" (ETA UNVERIFIED: {_eta.get('calendar_status','UNKNOWN')})"
            _trace = _branch.get("target_derivation_trace") if isinstance(_branch.get("target_derivation_trace"), Mapping) else {}
            _diag = _branch.get("rule_conditioned_diagnostic") if isinstance(_branch.get("rule_conditioned_diagnostic"), Mapping) else {}
            _conditioned_n = _trace.get("matched_rule_condition_samples", _diag.get("sample_count", _branch.get("rule_conditioned_sample_count", 0)))
            _same_sde_n = _trace.get("same_degree_exact_sample_count", _diag.get("same_degree_exact_sample_count"))
            _sample_display = int(_branch.get("selected_distribution_sample_count", _branch.get("sample_count")) or 0)
            _same_sde_text = f" · same-SDE CH3 matches `{int(_same_sde_n)}`" if isinstance(_same_sde_n, (int, float)) else ""
            _recursive_lines.append(
                f"- **{_role} — `{_branch.get('branch_semantics','BRANCH_UNSPECIFIED')}` / `{_branch.get('direction','UNKNOWN')}`:** target **{_target_text}** · invalidation **{_inv_text}** · estimated time `{_eta_text}` · status `{_branch.get('status','UNKNOWN')}` · source/ETA state `{_fresh_state}` · forward gate `{_reach.get('status','NOT_RECORDED')}` · invalidation policy `{_branch.get('invalidation_policy','CLOSE_CONFIRMED_DEFAULT')}` · method `{_branch.get('model','UNKNOWN')}` · selected distribution sample count `{_sample_display}` · total CH3 matched outcomes `{int(_conditioned_n or 0)}`{_same_sde_text} · generic fallback `{_branch.get('generic_fallback_used', False)}`. Trigger: `{_inv.get('trigger') or 'NOT_RECORDED'}`."
            )
            if _trace:
                _recursive_lines.append(f"  - Target derivation audit: `{_trace.get('selection','UNKNOWN')}` · fallback `{_trace.get('fallback_reason','none')}` · equation status `{_trace.get('deterministic_source_target_equation','UNKNOWN')}`.")
        if _tfrow.get("branch_rank_basis"):
            _recursive_lines.append(f"Branch ordering rationale: `{_tfrow.get('branch_rank_basis')}`. This is not a calibrated probability.")
    # Cross-engine comparison: surface conflicts instead of allowing legacy MFE output
    # and the recursive matrix to silently publish different current-leg directions.
    _mfe_rows = mfe_mtf.get("timeframes") if isinstance(mfe_mtf.get("timeframes"), Mapping) else {}
    if _recursive_rows:
        _recursive_lines.append("### Cross-engine reconciliation — legacy MFE-MTF vs recursive forecast payload")
        _recursive_lines.append("The recursive forecast is the source of truth for Section 7B. MFE direction is supporting evidence only; disagreements are exposed and do not mutate canonical wave labels.")
        _recursive_lines.extend(["| TF | Recursive direction / pivots | MFE direction / endpoints | Reconciliation |", "|---|---|---|---|"])
        for _cmp in _recursive_rows:
            _ctf = str(_cmp.get("timeframe") or "UNKNOWN")
            _cleg = _cmp.get("current_leg") if isinstance(_cmp.get("current_leg"), Mapping) else {}
            _cstart = _cleg.get("start") if isinstance(_cleg.get("start"), Mapping) else {}
            _cext = _cleg.get("current_extreme") if isinstance(_cleg.get("current_extreme"), Mapping) else {}
            _mfe_item = _mfe_rows.get(_ctf) if isinstance(_mfe_rows.get(_ctf), Mapping) else {}
            _mfe_dir = str(_mfe_item.get("current_leg_direction") or _mfe_item.get("micro_direction") or "UNAVAILABLE").upper()
            _rec_dir = str(_cleg.get("direction") or "UNAVAILABLE").upper()
            _valid_geometry = bool(_timestamp_is_strictly_before(_cstart.get("timestamp"), _cext.get("timestamp")) and _num(_cstart.get("price")) is not None and _num(_cext.get("price")) is not None)
            _mfe_leg_obj = _mfe_item.get("current_leg") if isinstance(_mfe_item.get("current_leg"), Mapping) else {}
            _mfe_start = _mfe_leg_obj.get("start") if isinstance(_mfe_leg_obj.get("start"), Mapping) else {}
            _mfe_end = _mfe_leg_obj.get("current_extreme") if isinstance(_mfe_leg_obj.get("current_extreme"), Mapping) else _mfe_leg_obj.get("end") if isinstance(_mfe_leg_obj.get("end"), Mapping) else {}
            _endpoint_conflict = False
            if _mfe_start and _mfe_end and _valid_geometry:
                _endpoint_conflict = (not _timestamp_equal(_cstart.get("timestamp"), _mfe_start.get("timestamp")) or
                                      not _timestamp_equal(_cext.get("timestamp"), _mfe_end.get("timestamp")) or
                                      _num(_cstart.get("price")) != _num(_mfe_start.get("price")) or
                                      _num(_cext.get("price")) != _num(_mfe_end.get("price")))
            if not _valid_geometry:
                _reconcile = "RECURSIVE_GEOMETRY_INVALID_OR_UNAVAILABLE"
            elif _mfe_dir not in {"UP", "DOWN"}:
                _reconcile = "MFE_DIRECTION_UNAVAILABLE; RECURSIVE_CANDIDATE_RETAINED"
            elif _rec_dir != _mfe_dir:
                _reconcile = "DIRECTION_CONFLICT_REQUIRES_ADJUDICATION"
            elif _endpoint_conflict:
                _reconcile = "ENDPOINT_GEOMETRY_CONFLICT_REQUIRES_ADJUDICATION"
            else:
                _reconcile = "DIRECTION_AGREEMENT_ONLY; STRUCTURE_NOT_CERTIFIED"
            _pivtxt = f"{_cstart.get('timestamp','?')} @ {_display_price(_cstart.get('price'))} → {_cext.get('timestamp','?')} @ {_display_price(_cext.get('price'))}"
            _mfe_pivtxt = (f"{_mfe_start.get('timestamp','?')} @ {_display_price(_mfe_start.get('price'))} → {_mfe_end.get('timestamp','?')} @ {_display_price(_mfe_end.get('price'))}" if _mfe_start and _mfe_end else "ENDPOINTS_NOT_EXPOSED")
            _recursive_lines.append(f"| {_ctf} | `{_rec_dir}` · {_pivtxt} | `{_mfe_dir}` · {_mfe_pivtxt} | `{_reconcile}` |")
    _degree_tree = _recursive.get("recursive_degree_tree") if isinstance(_recursive.get("recursive_degree_tree"), Mapping) else {}
    if _degree_tree:
        _recursive_lines.append("### Recursive parent/child degree tree — candidate-only")
        _recursive_lines.append(f"Engine `{_degree_tree.get('engine','UNKNOWN')}` · nodes `{len(_degree_tree.get('nodes') or [])}` · links `{len(_degree_tree.get('links') or [])}` · canonical mutation `{_degree_tree.get('structural_mutation_allowed',False)}`. Expected example path is diagnostic only; it is not forced.")
        _partition_graph = _degree_tree.get("recursive_candidate_graph") if isinstance(_degree_tree.get("recursive_candidate_graph"), Mapping) else {}
        if _partition_graph:
            _pg_counts = _partition_graph.get("counts") if isinstance(_partition_graph.get("counts"), Mapping) else {}
            _recursive_lines.append("### Cross-scale partition DAG — competing groupings retained, no single count forced")
            _recursive_lines.append(
                f"Graph `{_partition_graph.get('status','UNKNOWN')}` · candidate nodes `{_pg_counts.get('candidate_node_count',0)}` · "
                f"parent/child containment edges `{_pg_counts.get('parent_child_link_count',0)}` · "
                f"competing same-window sets `{_pg_counts.get('competing_window_set_count',0)}` · "
                f"hypotheses enumerated `{_pg_counts.get('full_search_generated_hypothesis_count',0)}` · "
                f"geometry-screened/rejected `{_pg_counts.get('rejected_geometry_count',0)}` · "
                f"payload hash `{str(_partition_graph.get('payload_sha256') or 'UNAVAILABLE')[:16]}`."
            )
            _recursive_lines.append("Each node remains a pattern-family/partition hypothesis. Edge admission requires whole-window time containment and whole observed price-envelope containment within a named parent leg; edges are not canonical Neely-degree assignments.")
            for _scale in (_partition_graph.get("scale_coverage_audit") or []):
                if not isinstance(_scale, Mapping):
                    continue
                _recursive_lines.append(
                    f"- `{_scale.get('timeframe')}` / `{_scale.get('sde_local_resolution_scale')}`: "
                    f"source `{(_scale.get('source_freshness') or {}).get('status','UNKNOWN')}` · "
                    f"input monowaves `{_scale.get('cutoff_eligible_completed_monowave_count',0)}` · "
                    f"generated `{_scale.get('generated_hypotheses',0)}` · retained `{_scale.get('retained_nonrejected_hypotheses',0)}` · "
                    f"geometry-rejected `{_scale.get('rejected_geometry_count',0)}`."
                )
            _competing = [x for x in (_partition_graph.get("competing_hypothesis_sets") or []) if isinstance(x, Mapping)]
            _competing = sorted(_competing, key=lambda x: (-int(x.get("candidate_count") or 0), str(x.get("competition_set_id") or "")))[:10]
            if _competing:
                _recursive_lines.append("**Representative competing same-window groupings:**")
                for _cmp_set in _competing:
                    _recursive_lines.append(
                        f"- `{_cmp_set.get('timeframe')}` / `{_cmp_set.get('sde_local_resolution_scale')}` window "
                        f"`{_cmp_set.get('window_start')}` → `{_cmp_set.get('window_end')}`: "
                        f"{_cmp_set.get('candidate_count')} retained alternatives across "
                        f"{', '.join(_cmp_set.get('competing_families') or []) or 'unresolved families'}; "
                        f"set `{_cmp_set.get('competition_set_id')}` remains unresolved."
                    )
            _sample_nodes = [x for x in (_partition_graph.get("candidate_nodes") or []) if isinstance(x, Mapping)]
            _sample_nodes = sorted(_sample_nodes, key=lambda x: (int(x.get("scale_score_coarse_to_fine") or 0), str(x.get("node_id") or "")))[:12]
            if _sample_nodes:
                _recursive_lines.append("**Representative recursive candidates (first 12 by coarser-to-finer scale order):**")
                for _node in _sample_nodes:
                    _recursive_lines.append(
                        f"- `{_node.get('node_id')}` · `{_node.get('timeframe')}/{_node.get('sde_local_resolution_scale')}` · "
                        f"`{_node.get('pattern_family_candidate')}` · `{_node.get('adjudication_status')}` · "
                        f"{len(_node.get('parent_candidate_node_ids') or [])} parent links / {len(_node.get('child_candidate_node_ids') or [])} child links · "
                        f"freshness `{(_node.get('source_freshness') or {}).get('status','UNKNOWN')}`."
                    )
            _sample_edges = [x for x in (_partition_graph.get("parent_child_links") or []) if isinstance(x, Mapping)][:20]
            if _sample_edges:
                _recursive_lines.append("**Representative parent → child candidate links (first 20 in deterministic order):**")
                for _edge in _sample_edges:
                    _recursive_lines.append(
                        f"- `{_edge.get('parent_timeframe')}/{_edge.get('parent_pattern_family')}` leg "
                        f"`{_edge.get('parent_named_leg')}` → `{_edge.get('child_timeframe')}/{_edge.get('child_pattern_family')}` · "
                        f"`{_edge.get('status')}` · both containment gates passed."
                    )
            _recursive_lines.append("**Source parity limitation:** this DAG is a complete bounded candidate search for the latest ten connected monowaves per scale, not exhaustive arbitrary-length search. It preserves the full generated count and rejection codes, but the complete R1–R5 pre-constructive conjunctions and individual R6/R7 paragraph predicates remain open; therefore no node or path is certified. Stale nodes are historical-only.")
        for _link in (_degree_tree.get("links") or []):
            if not isinstance(_link, Mapping):
                continue
            _roles = [f"{x.get('candidate_role')} (wave {_x})" for x in (_link.get('candidate_paths') or []) if isinstance(x, Mapping) for _x in [x.get('candidate_wave_number') or '?']]
            _recursive_lines.append(f"- `{_link.get('parent_timeframe')}` → `{_link.get('child_timeframe')}`: status `{_link.get('status')}` · contained completed child swings `{_link.get('contained_completed_child_count',0)}` · connected suffix `{len(_link.get('connected_suffix_before_current_child_leg') or [])}` · ordinal `{_link.get('subwave_ordinal')}` · role candidates `{', '.join(_roles) if _roles else 'unresolved'}`. No link is canonical unless required structure rules are adjudicated.")
    _recursive_lines.append("**Forecast limitation:** Chapter-3-conditioned targets are labelled as such only when at least three eligible Rule/Condition/(Rule-4 category where applicable) follow-on outcomes actually matched. Below threshold, the model uses a separate, explicitly generic planning envelope based on the live leg size and robust ATR proxy; it has zero historical-sample count, an uncalibrated 1–3 bar ETA, and is not described as a Chapter 3 target. Invalid timestamp/price geometry receives no target. The bundled Chapter 3 corpus does not encode a universal deterministic price equation, and this engine does not invent one. Outcome calibration remains incomplete until longer, non-overlapping rolling-origin tests validate stability. When source freshness is stale, ranges stay labelled stale. Cross-timeframe links remain hypotheses until parent/child structure and CH3–CH12/CH8 evidence establish the actual NEoWave labels.")
    lines.append(_report_section("7B. Recursive multi-timeframe monowave forecast matrix", "\n".join(_recursive_lines)))

    # Forecast-first architecture summary: this plane is a read-only projection of
    # the recursive forecast payload and has no CH3-CH12 / SCG / NRVE / MQG gate.
    _ff_rows = [x for x in (_forecast_first_plane.get("timeframes") or []) if isinstance(x, Mapping)]
    _ff_coverage = _forecast_first_plane.get("forecast_coverage") if isinstance(_forecast_first_plane.get("forecast_coverage"), Mapping) else {}
    _ff_cert = _forecast_first_plane.get("certification_context") if isinstance(_forecast_first_plane.get("certification_context"), Mapping) else {}
    _ff_lines = [
        f"**Engine:** `{_forecast_first_plane.get('engine','NOT_AVAILABLE')}` · status `{_forecast_first_plane.get('status','NOT_AVAILABLE')}` · authority `{_forecast_first_plane.get('authority','UNKNOWN')}` · cutoff `{_forecast_first_plane.get('analysis_cutoff','UNKNOWN')}` · plane SHA-256 `{_forecast_first_plane.get('forecast_plane_sha256','NOT_SEALED')}`.",
        f"**Coverage:** valid current anchors `{_ff_coverage.get('timeframes_with_valid_current_anchors',0)}/6` · next-monowave target geometries `{_ff_coverage.get('timeframes_with_next_monowave_targets',0)}/6` · current forward-eligible next-monowaves `{_ff_coverage.get('timeframes_with_current_forward_eligible_next_monowave',0)}/6` · stale timeframe rows kept audit-only `{_ff_coverage.get('stale_timeframes_audit_only',0)}.",
        f"**Certification separation:** status `{_ff_cert.get('status','NOT_ATTACHED')}` · final lock permitted `{_ff_cert.get('final_lock_permitted',False)}` · gating applied to forecasts `{_ff_cert.get('gating_applied_to_forecast',False)}` · forecast values rewritten `{_ff_cert.get('forecast_values_rewritten',False)}`. A blocked certification state is not a reason to erase an independently valid provisional forecast.",
        "Targets remain provisional. Generic ATR/active-leg-size fallbacks are planning envelopes, not deterministic NEoWave price rules. Structural identity, canonical degree and Level Lock remain separate.",
    ]
    if _ff_rows:
        _ff_lines += ["| TF | Current monowave | Next direction | Point target | Target zone | Invalidation | ETA earliest / expected / latest | Forecast state |", "|---|---|---|---:|---:|---:|---|---|"]
        for _ff in _ff_rows:
            _tf = str(_ff.get("timeframe") or "?")
            _cur = _ff.get("current_monowave") if isinstance(_ff.get("current_monowave"), Mapping) else {}
            _cur_start = _cur.get("start") if isinstance(_cur.get("start"), Mapping) else {}
            _cur_end = _cur.get("current_extreme") if isinstance(_cur.get("current_extreme"), Mapping) else {}
            _cur_text = (f"{_cur.get('direction','?')} `{_cur_start.get('timestamp','?')}` / {_display_price(_cur_start.get('price'))} → `{_cur_end.get('timestamp','?')}` / {_display_price(_cur_end.get('price'))} · {_cur.get('degree_candidate','SDE DEGREE UNASSIGNED')}" if _cur else "NO VALID ANCHOR")
            _nxt = _ff.get("next_monowave") if isinstance(_ff.get("next_monowave"), Mapping) else {}
            _pt = _nxt.get("point_target") if isinstance(_nxt.get("point_target"), Mapping) else {}
            _pt_price = _pt.get("price")
            _zone = _nxt.get("target_zone") if isinstance(_nxt.get("target_zone"), Mapping) else {}
            _inv = _nxt.get("invalidation_zone") if isinstance(_nxt.get("invalidation_zone"), Mapping) else {}
            _eta = _nxt.get("eta_window") if isinstance(_nxt.get("eta_window"), Mapping) else {}
            _eta_text = " / ".join(str(_eta.get(k) or "WITHHELD") for k in ("earliest","expected","latest"))
            _pt_text = f"{float(_pt_price):,.2f}" if isinstance(_pt_price,(int,float)) else "WITHHELD"
            _zone_text = _display_range(_zone) if _zone else "WITHHELD"
            _inv_text = _display_range(_inv) if _inv else "WITHHELD"
            _ff_lines.append(f"| {_tf} | {_cur_text} | {_nxt.get('direction','WITHHELD')} | {_pt_text} | {_zone_text} | {_inv_text} | {_eta_text} | `{_ff.get('forecast_status','UNKNOWN')}` |")
            _conf = _nxt.get("confidence_dimensions") if isinstance(_nxt.get("confidence_dimensions"), Mapping) else {}
            _pivot_conf = _conf.get("pivot_confidence") if isinstance(_conf.get("pivot_confidence"), Mapping) else {}
            _struct_conf = _conf.get("structural_confidence") if isinstance(_conf.get("structural_confidence"), Mapping) else {}
            _confir = _nxt.get("confirmation_policy") if isinstance(_nxt.get("confirmation_policy"), Mapping) else {}
            _ff_lines.append(f"  - {_tf} next-monowave provenance: method `{_nxt.get('target_method','NOT_RECORDED')}` · model `{_nxt.get('target_model','NOT_RECORDED')}` · generic fallback `{_nxt.get('generic_fallback_used',False)}` · selected samples `{_nxt.get('sample_count',0)}` · calibration `{_nxt.get('calibration_status','NOT_RECORDED')}` · pivot confidence `{_pivot_conf.get('status','NOT_RECORDED')} / {_pivot_conf.get('value')}` · structural confidence `{_struct_conf.get('status','NOT_RECORDED')}` · invalidation policy `{_nxt.get('invalidation_policy','NOT_RECORDED')}` · confirmation `{_confir.get('condition','NOT_RECORDED')} ({_confir.get('authority','UNKNOWN')}) · reason `{_ff.get('forecast_reason','NOT_RECORDED')}`.")
    else:
        _ff_lines.append("No forecast-first projection was supplied by the full-stack runtime. The recursive forecast adapter did not run; this is an integration limitation, not proof that a timeframe has no forecast.")
    lines.append(_report_section("7C. Forecast-first next-monowave matrix — certification independent", "\n".join(_ff_lines)))
    _ch7_report_evidence = _chapter7_evidence_from_lock(lock)
    lines.append(_report_section("7D. Chapter 7 conclusions — compaction, complexity and Degree evidence (NON-GATING)",
                                 _format_chapter7_report(_ch7_report_evidence)))
    _ch8_report_evidence = _chapter8_evidence_from_lock(lock)
    lines.append(_report_section("7E. Chapter 8 complex-construction diagnostics — candidate preservation and authorization boundary",
                                 _format_chapter8_report(_ch8_report_evidence)))
    _ch9_report_evidence = _chapter9_evidence_from_lock(lock)
    lines.append(_report_section("7F. Chapter 9 rule classes and distinct evidence statuses",
                                 _format_chapter9_report(_ch9_report_evidence)))
    lines.append(_report_section("8. Structural rule ledger", f"Rule measurements recorded: **{len(rules)}** · PASS **{pass_count}** · FAIL **{fail_count}** · UNTESTABLE **{untest_count}**. Supporting logic cannot mutate canonical structure."))
    lines.append(_report_section("9. Higher-degree interpretation", f"The report does not infer an unreported parent degree. The canonical payload must supply that identity. Where identity remains ambiguous, the correct state is ambiguity/pending adjudication rather than forced classification."))
    lines.append(_report_section("10. Current development", f"Current-wave record: `{current_wave.get('label') or 'UNRESOLVED'}` · state `{current_wave.get('state') or 'UNRESOLVED'}` · degree `{current_wave.get('degree') or 'UNRESOLVED'}`. A wave may be in development while still carrying governed developmental targets when provenance permits."))
    lines.append(_report_section("11. Target provenance / hard lock", target_text))
    lines.append(_report_section("12. Trigger / next-evidence map", next_text))
    lines.append(_report_section("13. Supporting intelligence boundary", "Indicator, fundamental, valuation, institutional and late-stage-exhaustion signals are supporting intelligence. They cannot classify or mutate canonical NEOWAVE structure."))
    lines.append(_report_section("14. Structural failure hierarchy", "Failure semantics remain distinct: BLOCKED ≠ FAILED, UNTESTABLE ≠ FAILED, CANDIDATE ≠ CONFIRMED, CONFIRMED ≠ CERTIFIED, and TARGET_CALCULATED ≠ TARGET_ACTIVE ≠ TARGET_LOCKED."))
    lines.append(_report_section("15. Decision state", f"Decision Map eligibility is determined by the governed lock. Current Level Lock: **{level}**. No downstream report text can override this state."))
    _core_cov = data_acq.get('timeframe_coverage') or {}
    _opt_cov = data_acq.get('optional_timeframe_coverage') or {}
    lines.append(_report_section("16. NEOWAVE audit", f"Data acquisition mode: `{data_acq.get('source_mode') or 'UNKNOWN'}` · canonical timeframe coverage: `{json.dumps(_core_cov, ensure_ascii=False)}` · optional MFE timeframe coverage: `{json.dumps(_opt_cov, ensure_ascii=False)}`. Canonical structural provider provenance is retained in the lock."))
    lines.append(_report_section("17. Bottom line", f"The defensible machine state for **{ex}:{sym}** is **{identity} / {identity_status}**, with certification **{cert}** and Level Lock **{level}**. The runtime exposes all emitted scenarios, their provisional wave maps, rejection/promotion semantics and downstream evidence requirements without silently promoting diagnostic evidence."))
    return "\n".join(lines).strip() + "\n"


def _pine_safe(v: Any) -> str:
    return str(v if v is not None else "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def _pine_safe_cell(v: Any) -> str:
    """Escape table text while preserving explicit 
 line breaks inside Pine strings."""
    return str(v if v is not None else "").replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n")


def _timestamp_parts(ts: Any, default_timezone: str = "Asia/Kolkata") -> tuple[str, int, int, int, int, int] | None:
    s = str(ts or "").strip()
    if not s: return None
    # Explicit timezone/UTC timestamps are normalized to UTC. Naive exchange-local
    # timestamps are interpreted in the configured exchange timezone.
    try:
        iso = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc)
            return ("UTC", dt.year, dt.month, dt.day, dt.hour, dt.minute)
        return (default_timezone, dt.year, dt.month, dt.day, dt.hour, dt.minute)
    except Exception:
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?", s)
        if not m: return None
        y, mo, d, hh, mm = (int(x or 0) for x in m.groups())
        return (default_timezone, y, mo, d, hh, mm)


def _pine_time(ep: Mapping[str, Any], pine_timezone: str = "Asia/Kolkata") -> str | None:
    p = _timestamp_parts(ep.get("timestamp") or ep.get("date"), pine_timezone)
    if not p: return None
    tz, y, mo, d, hh, mm = p
    return f"timestamp(\"{tz}\",{y},{mo},{d},{hh},{mm})"


def _pine_timezone(lock: Mapping[str, Any]) -> str:
    inst = lock.get("instrument") or {}
    exchange = str(inst.get("exchange") or "NSE").upper()
    if exchange in {"NSE", "BSE"}:
        return "Asia/Kolkata"
    return str(inst.get("timezone") or "UTC")


def build_pine_v6(lock: Mapping[str, Any]) -> str:
    """Build a TradingView Pine v6 overlay from canonical scenario geometry.

    Scenario selection is intentionally mutually exclusive in the generated
    Pine UI: the user selects one scenario from a dropdown, or ALL.  Selecting
    a single scenario makes every other scenario inactive, so the redraw pass
    removes all prior lines/labels before plotting only the requested scenario.

    The renderer still separates scenario identity from geometry for ALL mode:
    scenarios with identical canonical start/end price+timestamp sequences are
    grouped into one plotted path, while their individual identities remain
    visible in the endpoint labels and scenario table. No price or timestamp is
    synthesized.
    """
    inst = lock.get("instrument") or {}
    sym = str(inst.get("symbol") or "NEOWAVE")
    scenarios = _scenarios(lock)
    pine_timezone = _pine_timezone(lock)
    _forecast_cutoff_expr = _pine_time({"timestamp": lock.get("analysis_cutoff")}, pine_timezone) if lock.get("analysis_cutoff") else None
    _forecast_cutoff_expr = _forecast_cutoff_expr or "na"

    prepared: list[dict[str, Any]] = []
    for i, s in enumerate(scenarios, 1):
        sid = str(s.get("id") or s.get("scenario_id") or f"S{i}")
        rejected = _status_code(s) == "R"
        primary = str(s.get("classification") or "").upper() == "PRIMARY"
        legs = _wave_map(s)
        prepared.append({
            "index": i,
            "sid": sid,
            "scenario": s,
            "rejected": rejected,
            "primary": primary,
            "legs": legs,
        })

    _subwave_input = lock.get("subwave_analysis") if isinstance(lock.get("subwave_analysis"), Mapping) else {}
    _forecast_first_pine = lock.get("forecast_first_plane") if isinstance(lock.get("forecast_first_plane"), Mapping) else {}
    _minor_payload_input = _subwave_input.get("current_leg_structural_candidates") if isinstance(_subwave_input.get("current_leg_structural_candidates"), Mapping) else {}
    _minor_rows_input = [dict(x) for x in (_minor_payload_input.get("candidates") or []) if isinstance(x, Mapping)]
    _minor_selector_mode = str(_minor_payload_input.get("pine_candidate_selector_mode") or "DIRECT").upper()
    _minor_fallback_used = False
    if _minor_selector_mode not in {"SHORTLIST", "AUDIT_REMAINDER"}:
        _minor_rows_input, _minor_remainder_input, _minor_fallback_used = _minor_candidate_display_policy(_minor_rows_input)
        _minor_selector_mode = "SHORTLIST"

    # Exact-enough presentation grouping.  This only merges decimal-serialization
    # differences; plotted values remain the untouched source endpoint values.
    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    unrenderable: list[dict[str, Any]] = []
    for item in prepared:
        legs = item["legs"]
        signature_parts: list[Any] = []
        valid = bool(legs)
        for leg in legs[:20]:
            a = leg.get("start") or {}
            b = leg.get("end") or {}
            p1 = _num(a.get("price")); p2 = _num(b.get("price"))
            t1 = _pine_time(a, pine_timezone); t2 = _pine_time(b, pine_timezone)
            if p1 is None or p2 is None or t1 is None or t2 is None:
                valid = False
                break
            signature_parts.append((t1, round(p1, 4), t2, round(p2, 4)))
        key = tuple(signature_parts) if valid and signature_parts else ("__UNRENDERABLE__", item["index"])
        if not valid or not signature_parts:
            unrenderable.append(item)
            continue
        group = groups.setdefault(key, {"members": [], "legs": legs})
        group["members"].append(item)

    grouped = sorted(groups.values(), key=lambda g: min(m["index"] for m in g["members"]))

    # The candidate-only overlays expose each retained candidate in a real dropdown.
    # Their default is the highest-weighted surfaced candidate, not every candidate
    # at once. Low-weight/rejected records live in the optional audit overlay.
    _minor_option_by_id: dict[str, str] = {}
    _minor_weight_ordered = sorted(_minor_rows_input, key=_minor_candidate_sort_key)
    for _i, _row in enumerate(_minor_weight_ordered, 1):
        _cid = str(_row.get("candidate_id") or f"MINOR-{_i}")
        _fam = str(_row.get("pattern_family") or "UNKNOWN").upper()
        _w = _minor_candidate_weight(_row)
        _wp = f"{_w:.2f}%" if _w is not None else "WEIGHT N/A"
        _id_option = _pine_safe(f"{_i:02d} · {_fam} · {_wp} · {_cid}")
        _minor_option_by_id[_cid] = _id_option
    _minor_default_id = str(_minor_weight_ordered[0].get("candidate_id") or "") if _minor_weight_ordered else ""
    _audit_mode = _minor_selector_mode == "AUDIT_REMAINDER"
    _minor_all_option = "ALL AUDIT CANDIDATES" if _audit_mode else "ALL DISPLAY CANDIDATES"
    _minor_top_option = "OFF — LOW-WEIGHT / REJECTED AUDIT" if _audit_mode else "TOP WEIGHTED CANDIDATE"

    # Stable structural scenario options remain untouched when the canonical scenario
    # registry is present. If it is absent (the candidate-only overlay), repurpose the
    # primary dropdown to enumerate the minor corrective candidates instead of the
    # useless single-option ALL dropdown that caused the reported UI problem.
    ALL_OPTION = "ALL — SHOW ALL SCENARIOS" if prepared else (_minor_all_option if _minor_rows_input else "NO SCENARIOS AVAILABLE")
    option_by_index: dict[int, str] = {}
    for item in prepared:
        sc = item["scenario"]
        fam = str(sc.get("pattern_family") or "UNRESOLVED")
        tf = str(sc.get("timeframe") or "?")
        option_by_index[item["index"]] = f'{item["sid"]} — {fam} · {tf}'

    _default_scenario_option = "NO SCENARIOS AVAILABLE"
    if prepared:
        _primary_item = next((item for item in prepared if str((item.get("scenario") or {}).get("classification") or "").upper() == "PRIMARY"), None)
        _default_scenario_option = option_by_index[_primary_item["index"]] if _primary_item is not None else ALL_OPTION
    elif _minor_rows_input:
        _default_scenario_option = _minor_top_option

    _primary_selector = "selectedScenario" if (not prepared and _minor_rows_input) else "selectedScenario"
    _minor_selector_var = "selectedMinorCandidate" if prepared else "selectedScenario"
    _minor_selector_group = "MINOR CORRECTIVE CANDIDATES"
    _selector_options = []
    if prepared:
        _selector_options = [_pine_safe(ALL_OPTION)] + [_pine_safe(option_by_index[i]) for i in sorted(option_by_index)]
    elif _minor_rows_input:
        _selector_options = [_pine_safe(_minor_top_option), _pine_safe(_minor_all_option)] + [_minor_option_by_id[str(row.get("candidate_id") or f"MINOR-{i}")] for i, row in enumerate(_minor_weight_ordered, 1)]
    else:
        _selector_options = [_pine_safe("NO SCENARIOS AVAILABLE")]

    _indicator_title = str(lock.get("pine_indicator_title") or f"$NEOWAVE {sym} — Scenario Map v6").replace('"', "'")
    lines: list[str] = [
        "//@version=6",
        f'indicator("{_pine_safe(_indicator_title)}", overlay=true, max_lines_count=500, max_labels_count=500, max_boxes_count=500)',
        "",
        f"// Pine timestamp timezone: {pine_timezone} (source timestamps with explicit offsets are normalized to UTC)",
        f"// IMMUTABLE ANALYSIS CUTOFF (inclusive candle end): {_pine_safe(str(lock.get('analysis_cutoff') or 'UNAVAILABLE'))}",
        f"// FORECAST-FIRST PLANE: {_pine_safe(str(_forecast_first_pine.get('engine') or 'NOT_ATTACHED'))} · status {_pine_safe(str(_forecast_first_pine.get('status') or 'NOT_AVAILABLE'))}",
        f"// FORECAST_FIRST_PLANE_SHA256: {_pine_safe(str(_forecast_first_pine.get('forecast_plane_sha256') or 'NOT_SEALED'))}",
        "// Forecast projections are certification-independent and provisional; this script cannot grant canonical wave identity or Level Lock.",
        "// Generated by local NEOWAVE V4.17-M3 runtime.",
        "// All price-path drawings explicitly use force_overlay=true so they render on the main price chart.",
        "// Scenario geometry is read-only/provisional presentation; it never changes the canonical lock.",
        "// Main dropdown: one candidate by default, or explicitly select ALL surfaced candidates.",
        "",
        'group = "NEOWAVE SCENARIOS"',
        "selectedScenario = input.string(",
        f'    "{_pine_safe(_default_scenario_option)}",',
        f'    "{"Scenario" if prepared else "Minor candidate"}",',
        "    options=[",
    ]
    for _opt_index, _opt in enumerate(_selector_options):
        _comma = "," if _opt_index < len(_selector_options) - 1 else ""
        lines.append(f'        "{_opt}"{_comma}')
    lines += [
        "    ],",
        "    group=group)",
        'showPrices = input.bool(false, "Show wave endpoint prices (detail)", group="DISPLAY")',
        'showTimes = input.bool(false, "Show wave occurrence timestamps (detail)", group="DISPLAY")',
        f'showLegend = input.bool({str(bool(prepared)).lower()}, "Show scenario legend", group="DISPLAY")',
        'showCSubwaves = input.bool(true, "Show provisional C-wave subdivision", group="DISPLAY")',
        'showNextMonowaveTargets = input.bool(true, "Show next-monowave target + estimated time", group="DISPLAY")',
        'showRecursiveMTFTargets = input.bool(true, "Show recursive MTF targets + invalidations", group="MTF FORECASTS")',
        'showRecursiveMTFTable = input.bool(true, "Show recursive MTF forecast table", group="MTF FORECASTS")',
        'forecastTfDisplay = input.string("CHART TF ONLY", "Forecast overlay timeframe", options=["CHART TF ONLY", "ALL TIMEFRAMES", "SELECTED TIMEFRAME"], group="MTF FORECASTS")',
        'forecastTfSelected = input.string("15M", "Selected forecast timeframe", options=["15M", "1H", "3H", "1D", "1W", "1M"], group="MTF FORECASTS")',
        'forecastMaxAgeMinutes = input.int(120, "Forecast cutoff freshness limit (minutes)", minval=15, maxval=10080, group="MTF FORECASTS")',
        f'nwForecastAnalysisCutoffTime = {_forecast_cutoff_expr}',
        'f_neowave_cutoff_is_fresh() => not na(nwForecastAnalysisCutoffTime) and timenow >= nwForecastAnalysisCutoffTime and (timenow - nwForecastAnalysisCutoffTime) <= forecastMaxAgeMinutes * 60000',
        'recursiveLabelSizeChoice = input.string("Small", "Recursive target label size", options=["Tiny", "Small", "Normal", "Large"], group="MTF FORECASTS")',
        'f_neowave_chart_tf_matches(tf) => (tf == "15M" and timeframe.period == "15") or (tf == "1H" and timeframe.period == "60") or (tf == "3H" and timeframe.period == "180") or (tf == "1D" and timeframe.period == "D") or (tf == "1W" and timeframe.period == "W") or (tf == "1M" and timeframe.period == "M")',
        'f_neowave_tf_visible(tf) => forecastTfDisplay == "ALL TIMEFRAMES" or (forecastTfDisplay == "SELECTED TIMEFRAME" and forecastTfSelected == tf) or (forecastTfDisplay == "CHART TF ONLY" and f_neowave_chart_tf_matches(tf))',
        'f_recursive_text_size() => recursiveLabelSizeChoice == "Tiny" ? size.tiny : recursiveLabelSizeChoice == "Normal" ? size.normal : recursiveLabelSizeChoice == "Large" ? size.large : size.small',
        'showMinorCandidatePrices = input.bool(true, "Show minor candidate endpoint prices", group="MINOR STRUCTURE CANDIDATES")',
        'showMinorCandidateTimes = input.bool(true, "Show minor candidate endpoint timestamps + ETA status", group="MINOR STRUCTURE CANDIDATES")',
        'showMinorCandidateTargets = input.bool(true, "Show candidate-conditioned target envelopes", group="MINOR STRUCTURE CANDIDATES")',
        'showMinorCandidateDiagnostics = input.bool(false, "Show minor-candidate diagnostics table", group="MINOR STRUCTURE CANDIDATES")',
        'showSharedMicroTargets = input.bool(true, "Show shared current-micro targets", group="MINOR STRUCTURE CANDIDATES")',
        'nestedCandidateMode = input.string("OFF", "Nested corrective legs", options=["OFF", "TOP RANKED PARENT", "BEST PER FAMILY PARENTS", "ALL GENERATED"], group="MINOR STRUCTURE CANDIDATES")',
        'showNestedCandidateIDs = input.bool(false, "Show nested IDs + adjudication", group="MINOR STRUCTURE CANDIDATES")',
        'nestedCandidateSegmentCap = input.int(60, "Nested leg segment cap", minval=0, maxval=200, group="MINOR STRUCTURE CANDIDATES")',
    ]
    if prepared and _minor_rows_input:
        lines += [
            "selectedMinorCandidate = input.string(",
            f'    "{_pine_safe(_minor_top_option if not _audit_mode else _minor_top_option)}",',
            '    "Minor candidate",',
            "    options=[",
        ]
        for _opt_index, _opt in enumerate([_pine_safe(_minor_top_option), _pine_safe(_minor_all_option)] + [_minor_option_by_id[str(row.get("candidate_id") or f"MINOR-{i}")] for i, row in enumerate(_minor_weight_ordered, 1)]):
            _comma = "," if _opt_index < len([_minor_top_option, _minor_all_option] + _minor_weight_ordered) - 1 else ""
            lines.append(f'        "{_opt}"{_comma}')
        lines += ["    ],", '    group="MINOR STRUCTURE CANDIDATES")']
    lines.append("")

    for item in prepared:
        idx = item["index"]
        option = option_by_index[idx]
        lines.append(
            f's{idx} = selectedScenario == "{_pine_safe(ALL_OPTION)}" or selectedScenario == "{_pine_safe(option)}"'
        )

    lines += [
        "",
        "var line[] nwLines = array.new_line()",
        "var label[] nwLabels = array.new_label()",
        "f_clear() =>",
        "    if array.size(nwLines) > 0",
        "        for i = array.size(nwLines) - 1 to 0",
        "            line.delete(array.get(nwLines, i))",
        "        array.clear(nwLines)",
        "    if array.size(nwLabels) > 0",
        "        for i = array.size(nwLabels) - 1 to 0",
        "            label.delete(array.get(nwLabels, i))",
        "        array.clear(nwLabels)",
        "",
        "f_draw(t1, p1, t2, p2, txt, priceText, timeText, rejected, primary) =>",
        "    if not na(t1) and not na(t2) and not na(p1) and not na(p2)",
        "        col = rejected ? color.gray : primary ? color.yellow : color.aqua",
        "        sty = rejected ? line.style_dotted : primary ? line.style_solid : line.style_dashed",
        "        ln = line.new(t1, p1, t2, p2, xloc=xloc.bar_time, extend=extend.none, color=col, width=primary ? 3 : 2, style=sty, force_overlay=true)",
        "        array.push(nwLines, ln)",
        '        meta = (showPrices ? priceText : "") + (showTimes and showPrices ? "\\n" : "") + (showTimes ? timeText : "")',
        '        labelText = txt + (str.length(meta) > 0 ? "\\n" + meta : "")',
        '        labelTip = txt + \"\\n\" + priceText + \"\\n\" + timeText',
        '        midT = int(math.round((t1 + t2) / 2.0))',
        '        midP = (p1 + p2) / 2.0',
        '        lb = label.new(midT, midP, labelText, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(col, 12), size=size.small, tooltip=labelTip, force_overlay=true)',
        "        array.push(nwLabels, lb)",
        "",
        "var box[] nwSubwaveBoxes = array.new_box()",
        "var line[] nwSubwaveLines = array.new_line()",
        "var label[] nwSubwaveLabels = array.new_label()",
        "var string[] nwMinorSegmentKeys = array.new_string()",
        "var line[] nwMinorSegmentLineRefs = array.new_line()",
        "var label[] nwMinorSegmentLabelRefs = array.new_label()",
        "var string[] nwMinorSegmentBaseTexts = array.new_string()",
        "var int[] nwMinorSegmentDupCounts = array.new_int()",
        "f_clear_subwave() =>",
        "    if array.size(nwSubwaveLines) > 0",
        "        for i = array.size(nwSubwaveLines) - 1 to 0",
        "            line.delete(array.get(nwSubwaveLines, i))",
        "        array.clear(nwSubwaveLines)",
        "    if array.size(nwSubwaveLabels) > 0",
        "        for i = array.size(nwSubwaveLabels) - 1 to 0",
        "            label.delete(array.get(nwSubwaveLabels, i))",
        "        array.clear(nwSubwaveLabels)",
        "    if array.size(nwSubwaveBoxes) > 0",
        "        for i = array.size(nwSubwaveBoxes) - 1 to 0",
        "            box.delete(array.get(nwSubwaveBoxes, i))",
        "        array.clear(nwSubwaveBoxes)",
        "    array.clear(nwMinorSegmentKeys)",
        "    array.clear(nwMinorSegmentLineRefs)",
        "    array.clear(nwMinorSegmentLabelRefs)",
        "    array.clear(nwMinorSegmentBaseTexts)",
        "    array.clear(nwMinorSegmentDupCounts)",
        "f_subwave_zone(t1, t2, lo, hi, col, txt) =>",
        "    if not na(t1) and not na(t2) and not na(lo) and not na(hi)",
        "        bx = box.new(left=t1, top=hi, right=t2, bottom=lo, xloc=xloc.bar_time, border_color=col, border_width=2, bgcolor=color.new(col, 86), force_overlay=true)",
        "        array.push(nwSubwaveBoxes, bx)",
        "        if showNextMonowaveTargets",
        "            box.set_text(bx, txt)",
        "            box.set_text_color(bx, color.white)",
        "            box.set_text_size(bx, size.tiny)",
        "f_subwave_draw(t1, p1, t2, p2, txt, priceText, timeText, primary) =>",
        "    if not na(t1) and not na(t2) and not na(p1) and not na(p2)",
        "        col = primary ? color.yellow : color.aqua",
        "        ln = line.new(t1, p1, t2, p2, xloc=xloc.bar_time, extend=extend.none, color=col, width=1, style=line.style_solid, force_overlay=true)",
        "        array.push(nwSubwaveLines, ln)",
        '        meta = (showPrices ? priceText : "") + (showTimes and showPrices ? "\\n" : "") + (showTimes ? timeText : "")',
        '        labelText = txt + (str.length(meta) > 0 ? "\\n" + meta : "")',
        '        labelTip = txt + \"\\n\" + priceText + \"\\n\" + timeText',
        '        midT = int(math.round((t1 + t2) / 2.0))',
        '        midP = (p1 + p2) / 2.0',
        '        lb = label.new(midT, midP, labelText, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(col, 18), size=size.tiny, tooltip=labelTip, force_overlay=true)',
        "        array.push(nwSubwaveLabels, lb)",
        "f_minor_draw(t1, p1, t2, p2, txt, priceText, timeText, col, rejected) =>",
        "    if not na(t1) and not na(t2) and not na(p1) and not na(p2)",
        '        meta = (showMinorCandidatePrices ? priceText : "") + (showMinorCandidateTimes and showMinorCandidatePrices ? "\\n" : "") + (showMinorCandidateTimes ? timeText : "")',
        '        labelText = txt + (str.length(meta) > 0 ? "\\n" + meta : "")',
        '        segmentKey = str.tostring(t1) + "|" + str.tostring(p1, "#.####") + "|" + str.tostring(t2) + "|" + str.tostring(p2, "#.####")',
        "        segmentIndex = array.indexof(nwMinorSegmentKeys, segmentKey)",
        "        if segmentIndex == -1",
        "            ln = line.new(t1, p1, t2, p2, xloc=xloc.bar_time, extend=extend.none, color=rejected ? color.gray : col, width=2, style=rejected ? line.style_dotted : line.style_dashed, force_overlay=true)",
        "            array.push(nwSubwaveLines, ln)",
        "            midT = int(math.round((t1 + t2) / 2.0))",
        "            midP = (p1 + p2) / 2.0",
        '            lb = label.new(midT, midP, labelText, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(rejected ? color.gray : col, 18), size=size.tiny, tooltip=labelText + \"\\n\" + priceText + \"\\n\" + timeText, force_overlay=true)',
        "            array.push(nwSubwaveLabels, lb)",
        "            array.push(nwMinorSegmentKeys, segmentKey)",
        "            array.push(nwMinorSegmentLineRefs, ln)",
        "            array.push(nwMinorSegmentLabelRefs, lb)",
        "            array.push(nwMinorSegmentBaseTexts, labelText)",
        "            array.push(nwMinorSegmentDupCounts, 1)",
        "        else",
        "            dupCount = array.get(nwMinorSegmentDupCounts, segmentIndex) + 1",
        "            array.set(nwMinorSegmentDupCounts, segmentIndex, dupCount)",
        "            sharedLine = array.get(nwMinorSegmentLineRefs, segmentIndex)",
        "            sharedLabel = array.get(nwMinorSegmentLabelRefs, segmentIndex)",
        "            line.set_color(sharedLine, color.silver)",
        "            line.set_width(sharedLine, 3)",
        '            label.set_text(sharedLabel, array.get(nwMinorSegmentBaseTexts, segmentIndex) + "\\nSHARED GEOMETRY x" + str.tostring(dupCount))',
        "            label.set_color(sharedLabel, color.new(color.silver, 10))",
        "f_nested_minor_draw(t1, p1, t2, p2, txt, col, rejected) =>",
        "    if not na(t1) and not na(t2) and not na(p1) and not na(p2)",
        "        nestedCol = rejected ? color.gray : color.new(col, 25)",
        "        nestedStyle = rejected ? line.style_dotted : line.style_dashed",
        "        ln = line.new(t1, p1, t2, p2, xloc=xloc.bar_time, extend=extend.none, color=nestedCol, width=1, style=nestedStyle, force_overlay=true)",
        "        array.push(nwSubwaveLines, ln)",
        "        midT = int(math.round((t1 + t2) / 2.0))",
        "        midP = (p1 + p2) / 2.0",
        '        lb = label.new(midT, midP, txt, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(nestedCol, 8), size=f_recursive_text_size(), tooltip=txt, force_overlay=true)',
        "        array.push(nwSubwaveLabels, lb)",
        "f_minor_target(t1, t2, lo, hi, txt, priceText, timeText, col, rejected) =>",
        "    if not na(t1) and not na(t2) and not na(lo) and not na(hi) and hi >= lo",
        "        bx = box.new(left=t1, top=hi, right=t2, bottom=lo, xloc=xloc.bar_time, border_color=rejected ? color.gray : col, border_width=1, bgcolor=color.new(rejected ? color.gray : col, 86), force_overlay=true)",
        "        array.push(nwSubwaveBoxes, bx)",
        '        meta = (showMinorCandidatePrices ? priceText : "") + (showMinorCandidateTimes and showMinorCandidatePrices ? "\\n" : "") + (showMinorCandidateTimes ? timeText : "")',
        '        box.set_text(bx, txt + (str.length(meta) > 0 ? "\\n" + meta : ""))',
        "        box.set_text_color(bx, color.white)",
        "        box.set_text_size(bx, f_recursive_text_size())",
        "f_minor_target_marker(ts, price, txt, priceText, timeText, col, rejected) =>",
        "    if not na(ts) and not na(price)",
        '        detail = (showMinorCandidatePrices ? "\\n" + priceText : "") + (showMinorCandidateTimes ? "\\n" + timeText : "")',
        '        lb = label.new(ts, price, txt + detail, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(rejected ? color.gray : col, 8), size=size.small, tooltip=txt + "\\n" + priceText + "\\n" + timeText, force_overlay=true)',
        "        array.push(nwSubwaveLabels, lb)",
        "f_minor_level(t1, t2, price, txt, col, rejected) =>",
        "    if not na(t1) and not na(t2) and not na(price)",
        "        ln = line.new(t1, price, t2, price, xloc=xloc.bar_time, extend=extend.none, color=rejected ? color.gray : col, width=1, style=line.style_dotted, force_overlay=true)",
        "        array.push(nwSubwaveLines, ln)",
        "        lb = label.new(t2, price, txt, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(rejected ? color.gray : col, 25), size=f_recursive_text_size(), tooltip=txt, force_overlay=true)",
        "        array.push(nwSubwaveLabels, lb)",
        "",
        "var int nwNestedSegmentsDrawn = 0",
        "var int nwNestedSegmentsSuppressed = 0",
        "if barstate.islast",
        "    f_clear()",
        "    f_clear_subwave()",
        "    nwNestedSegmentsDrawn := 0",
        "    nwNestedSegmentsSuppressed := 0",
    ]

    def pine_group_label_expr(members: list[dict[str, Any]], leg_index: int) -> str:
        parts: list[str] = []
        prior: list[int] = []
        for m in members:
            idx = m["index"]
            legs = m["legs"]
            label = str(legs[leg_index].get("label") or f"L{leg_index + 1}") if leg_index < len(legs) else f"L{leg_index + 1}"
            sid = m["sid"]
            if prior:
                prefix = f'(({" or ".join("s" + str(x) for x in prior)}) ? " / " : "")'
                term = f'(s{idx} ? ({prefix} + "{_pine_safe(sid + " " + label)}") : "")'
            else:
                term = f'(s{idx} ? "{_pine_safe(sid + " " + label)}" : "")'
            parts.append(term)
            prior.append(idx)
        return " + ".join(parts) if parts else '"SCENARIO"'

    for group_index, group in enumerate(grouped, 1):
        members = group["members"]
        legs = group["legs"]
        visibility = " or ".join(f"s{m['index']}" for m in members)
        all_rejected = all(m["rejected"] for m in members)
        any_primary = any(m["primary"] for m in members)
        group_primary = any_primary and not all_rejected
        group_rejected = all_rejected

        lines.append(f"// GEOMETRY GROUP {group_index}: " + ", ".join(m["sid"] for m in members))
        lines.append(f"// Exact canonical path shared by {len(members)} scenario interpretation(s).")
        lines.append(f"if barstate.islast and ({visibility})")
        for leg_index, leg in enumerate(legs[:20]):
            a = leg.get("start") or {}
            b = leg.get("end") or {}
            t1 = _pine_time(a, pine_timezone); t2 = _pine_time(b, pine_timezone)
            p1 = _num(a.get("price")); p2 = _num(b.get("price"))
            if t1 is None or t2 is None or p1 is None or p2 is None:
                continue
            price_text = _pine_safe(f"FROM ₹{p1:,.2f} → TO ₹{p2:,.2f}")
            time_text = _pine_safe(str(b.get("timestamp") or b.get("date") or "TIME_UNAVAILABLE"))
            label_expr = pine_group_label_expr(members, leg_index)
            lines.append(
                f'    f_draw({t1}, {p1}, {t2}, {p2}, {label_expr}, "{price_text}", "{time_text}", {str(group_rejected).lower()}, {str(group_primary).lower()})'
            )

    if unrenderable:
        lines += [
            "",
            "// The following scenarios had incomplete price/time geometry and",
            "// therefore are selectable but intentionally not plotted.",
        ]
        for item in unrenderable:
            lines.append(f'    // {item["sid"]} · INSUFFICIENT CANONICAL PRICE/TIME ENDPOINTS')

    lines += [
        "",
        f"var table nwScenarioTable = table.new(position.top_right, 4, {max(1, len(prepared) + 1)}, bgcolor=color.new(color.black, 15), frame_color=color.gray, frame_width=1, border_color=color.new(color.gray, 50), border_width=1, force_overlay=true)",
        "f_set_scenario_row(row, sid, typeText, geometryText, isActive, typeColor) =>",
        '    table.cell(nwScenarioTable, 0, row, sid, text_color=color.white)',
        '    table.cell(nwScenarioTable, 1, row, typeText, text_color=typeColor)',
        '    table.cell(nwScenarioTable, 2, row, geometryText, text_color=color.silver)',
        '    table.cell(nwScenarioTable, 3, row, isActive ? "ACTIVE" : "OFF", text_color=isActive ? color.lime : color.gray)',
        "if barstate.islast and showLegend",
        '    table.cell(nwScenarioTable, 0, 0, "SCENARIO", text_color=color.white, bgcolor=color.new(color.black, 0))',
        '    table.cell(nwScenarioTable, 1, 0, "TYPE", text_color=color.white, bgcolor=color.new(color.black, 0))',
        '    table.cell(nwScenarioTable, 2, 0, "GEOMETRY", text_color=color.white, bgcolor=color.new(color.black, 0))',
        '    table.cell(nwScenarioTable, 3, 0, "STATUS", text_color=color.white, bgcolor=color.new(color.black, 0))',
    ]

    group_by_index: dict[int, int] = {}
    for gidx, group in enumerate(grouped, 1):
        for m in group["members"]:
            group_by_index[m["index"]] = gidx

    for item in prepared:
        s = item["scenario"]
        idx = item["index"]
        fam = _pine_safe(str(s.get("pattern_family") or "UNRESOLVED"))
        tf = _pine_safe(str(s.get("timeframe") or "?"))
        geom = str(group_by_index.get(idx, "—"))
        text_color = "color.gray" if item["rejected"] else ("color.yellow" if item["primary"] else "color.aqua")
        lines.append(f"if barstate.islast and showLegend")
        lines.append(f'    f_set_scenario_row({idx}, "{_pine_safe(item["sid"])}", "{fam} · {tf}", "G{geom}", s{idx}, {text_color})')

    lines += [
        "if barstate.islast and not showLegend",
        f"    table.clear(nwScenarioTable, 0, 0, 3, {len(prepared)})",
    ]

    lines += [
        "",
        "var label nwLegend = na",
        "if barstate.islast and showLegend",
        "    if not na(nwLegend)",
        "        label.delete(nwLegend)",
        '    nwLegend := label.new(bar_index, high, "NEOWAVE v6 · Scenario: " + selectedScenario + " · price + occurrence time", style=label.style_label_left, textcolor=color.white, color=color.new(color.black, 70), force_overlay=true)',
        "else if barstate.islast and not showLegend",
        "    if not na(nwLegend)",
        "        label.delete(nwLegend)",
        "        nwLegend := na",
    ]
    # --- MFE-MTF v1.0 visual layer: read-only rendering of NEOWAVE-computed
    # micro wave points, target zones, and scenario invalidation zones. ---
    mfe_mtf = lock.get("mfe_mtf") or {}
    mfe_timeframes = mfe_mtf.get("timeframes") if isinstance(mfe_mtf, Mapping) else {}
    if isinstance(mfe_timeframes, Mapping) and mfe_timeframes:
        lines += [
            "",
            'mfeGroup = "NEOWAVE MTF MFE"',
            'mfeTimeframe = input.string("ALL", "MFE timeframe", options=["ALL", "15M", "1H", "3H", "1D", "1W", "1M"], group=mfeGroup)',
            'mfeRole = input.string("ALL", "MFE scenario role", options=["ALL", "PRIMARY", "ALTERNATE", "INVALIDATION_THIRD_BRANCH"], group=mfeGroup)',
            'showMfeWaves = input.bool(true, "Show micro wave points + paths", group=mfeGroup)',
            'showMfeTargets = input.bool(true, "Show target zones", group=mfeGroup)',
            'showMfeInvalidation = input.bool(true, "Show invalidation zones", group=mfeGroup)',
            'showMfeLabels = input.bool(true, "Show MFE labels", group=mfeGroup)',
            'showMfeDetails = input.bool(true, "Show detailed MFE timestamps", group=mfeGroup)',
            'mfeLabelSizeChoice = input.string("Normal", "Forecast label size", options=["Tiny", "Small", "Normal", "Large"], group=mfeGroup)',
            "f_mfe_text_size() => mfeLabelSizeChoice == \"Tiny\" ? size.tiny : mfeLabelSizeChoice == \"Small\" ? size.small : mfeLabelSizeChoice == \"Large\" ? size.large : size.normal",
            "",
            "var line[] mfeLines = array.new_line()",
            "var box[] mfeBoxes = array.new_box()",
            "var label[] mfeLabels = array.new_label()",
            "f_clear_mfe() =>",
            "    if array.size(mfeLines) > 0",
            "        for i = array.size(mfeLines) - 1 to 0",
            "            line.delete(array.get(mfeLines, i))",
            "        array.clear(mfeLines)",
            "    if array.size(mfeBoxes) > 0",
            "        for i = array.size(mfeBoxes) - 1 to 0",
            "            box.delete(array.get(mfeBoxes, i))",
            "        array.clear(mfeBoxes)",
            "    if array.size(mfeLabels) > 0",
            "        for i = array.size(mfeLabels) - 1 to 0",
            "            label.delete(array.get(mfeLabels, i))",
            "        array.clear(mfeLabels)",
            "f_mfe_path(t1, p1, t2, p2, txt, col) =>",
            "    if not na(t1) and not na(t2) and not na(p1) and not na(p2)",
            "        ln = line.new(t1, p1, t2, p2, xloc=xloc.bar_time, extend=extend.none, color=col, width=2, style=line.style_dashed, force_overlay=true)",
            "        array.push(mfeLines, ln)",
            "        if showMfeLabels",
            "            lb = label.new(t2, p2, txt, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_down, textcolor=color.white, color=color.new(col, 10), size=f_mfe_text_size(), force_overlay=true)",
            "            array.push(mfeLabels, lb)",
            "f_mfe_zone(t1, t2, lo, hi, border, bg, txt) =>",
            "    if not na(t1) and not na(t2) and not na(lo) and not na(hi)",
            "        bx = box.new(left=t1, top=hi, right=t2, bottom=lo, xloc=xloc.bar_time, border_color=border, border_width=2, bgcolor=bg, force_overlay=true)",
            "        array.push(mfeBoxes, bx)",
            "        if showMfeLabels",
            "            box.set_text(bx, txt)",
            "            box.set_text_color(bx, color.white)",
            "            box.set_text_size(bx, f_mfe_text_size())",
            "f_mfe_marker(ts, price, txt, col) =>",
            "    if not na(ts) and not na(price)",
            "        lb = label.new(ts, price, txt, xloc=xloc.bar_time, yloc=yloc.price, style=label.style_label_left, textcolor=color.white, color=color.new(col, 5), size=f_mfe_text_size(), tooltip=txt, force_overlay=true)",
            "        array.push(mfeLabels, lb)",
            "",
            "if barstate.islast",
            "    f_clear_mfe()",
        ]

        def tf_color(tf: str) -> str:
            return {"15M":"color.yellow", "1H":"color.aqua", "3H":"color.fuchsia", "1D":"color.orange", "1W":"color.purple", "1M":"color.blue"}.get(tf, "color.silver")

        for tf in ("15M", "1H", "3H", "1D", "1W", "1M"):
            tf_out = mfe_timeframes.get(tf)
            if not isinstance(tf_out, Mapping) or str(tf_out.get("status") or "").startswith("BLOCKED_"):
                continue
            resolution = tf_out.get("scenario_resolution") or {}
            roles = resolution.get("roles") if isinstance(resolution, Mapping) else {}
            if not isinstance(roles, Mapping):
                continue
            show_tf = f'(mfeTimeframe == "ALL" or mfeTimeframe == "{tf}") and f_neowave_tf_visible("{tf}")'
            role_color = tf_color(tf)
            # The candidate set shares one observed micro-pivot path. Draw it once
            # per timeframe rather than repeating identical lines for each role.
            primary_branch = roles.get("PRIMARY") if isinstance(roles.get("PRIMARY"), Mapping) else None
            pts = (primary_branch or {}).get("micro_wave_points") or []
            if pts and len(pts) >= 2:
                for j in range(len(pts)-1):
                    a = pts[j] if isinstance(pts[j], Mapping) else {}
                    b = pts[j+1] if isinstance(pts[j+1], Mapping) else {}
                    ta = _pine_time(a, pine_timezone); tb = _pine_time(b, pine_timezone)
                    pa = _num(a.get("price")); pb = _num(b.get("price"))
                    if not ta or not tb or pa is None or pb is None:
                        continue
                    lbl = _pine_safe(f"{tf} {b.get('label','M')} · {float(pb):,.2f}")
                    detail = _pine_safe(f"{b.get('timestamp') or b.get('date') or 'TIME_UNAVAILABLE'}")
                    lines.append(f'    if {show_tf}')
                    lines.append(f'        f_mfe_path({ta}, {pa}, {tb}, {pb}, showMfeDetails ? "{lbl}\\n{detail}" : "{lbl}", {role_color})')
            else:
                lines.append(f"    // {tf}: no valid shared micro-pivot path to render.")

            # Scenario-specific forecast zones are drawn by role. The third
            # aggregate/invalidation branch intentionally has no universal target.
            for role in ("PRIMARY", "ALTERNATE", "INVALIDATION_THIRD_BRANCH"):
                branch = roles.get(role)
                if not isinstance(branch, Mapping):
                    continue
                show_role = f'(mfeRole == "ALL" or mfeRole == "{role}")'
                lines.append(f"if barstate.islast and {show_tf} and {show_role}")
                # A role can intentionally have no universal target. Add a no-op
                # declaration so Pine never receives an empty conditional block.
                _role_var = f"mfeRolePresent_{tf}_{role}"
                lines.append(f"    bool {_role_var} = true")
                _consistency = branch.get("consistency_audit") if isinstance(branch.get("consistency_audit"), Mapping) else {}
                _consistency_status = str(_consistency.get("status") or "NOT_RECORDED").upper()
                _consistency_pass = _consistency_status == "PASS"
                target = branch.get("target") if isinstance(branch.get("target"), Mapping) else None
                tw = branch.get("time_window") if isinstance(branch.get("time_window"), Mapping) else {}
                target_low = _num(target.get("low")) if target else None
                target_high = _num(target.get("high")) if target else None
                tt1 = _pine_time({"timestamp": tw.get("start")}, pine_timezone) if tw.get("start") else None
                tt2 = _pine_time({"timestamp": tw.get("end")}, pine_timezone) if tw.get("end") else None
                latest_point = pts[-1] if pts and isinstance(pts[-1], Mapping) else {}
                latest_point_time = _pine_time(latest_point, pine_timezone)
                latest_point_price = _num(latest_point.get("price"))
                eta_status = str(tw.get("freshness") or tw.get("status") or branch.get("eta_status") or "ETA_STATUS_UNAVAILABLE")
                eta_status_upper = eta_status.upper()
                mfe_eta_stale_or_unknown = any(token in eta_status_upper for token in ("STALE", "EXPIRED", "WITHHELD", "UNVERIFIED", "UNKNOWN", "BLOCKED", "UNAVAILABLE"))
                scenario_name = str(branch.get("scenario_id") or "SCENARIO_UNRESOLVED")
                current_leg = str(branch.get("current_leg") or "CURRENT_LEG_UNRESOLVED")
                next_event = str(branch.get("next_event") or "NEXT_EVENT_UNRESOLVED")
                if not _consistency_pass:
                    lines.append(f"    // {tf} {role}: target/invalidation values are not plotted because branch consistency is {_consistency_status}.")
                    if latest_point_time and latest_point_price is not None:
                        _blocked_txt = _pine_safe(f"{tf} {role} TARGET WITHHELD · {scenario_name} · {current_leg} → {next_event}\nCONSISTENCY: {_consistency_status}\nTIME: WITHHELD; review source reconciliation")
                        lines.append(f'    if showMfeTargets\n        f_mfe_marker({latest_point_time}, {latest_point_price}, "{_blocked_txt}", color.gray)')
                elif target and target_low is not None and target_high is not None:
                    target_text = f"TARGET ₹{target_low:,.2f}–₹{target_high:,.2f}"
                    if tt1 and tt2:
                        if mfe_eta_stale_or_unknown:
                            txt = _pine_safe(f"{tf} {role} · AUDIT ONLY\n{scenario_name} · {current_leg} → {next_event}\n{target_text}\nNO LIVE BOX: ETA/source state {eta_status}")
                            marker_time = latest_point_time or tt2
                            marker_price = latest_point_price if latest_point_price is not None else (target_low + target_high) / 2.0
                            lines.append(f'    if showMfeTargets\n        f_mfe_marker({marker_time}, {marker_price}, "{txt}", color.gray)')
                        else:
                            txt = _pine_safe(f"{tf} {role} · {scenario_name}\n{current_leg} → {next_event}\n{target_text}\nETA: {tw.get('start')} → {tw.get('end')}\nETA STATE: {eta_status}; provisional, non-certifying")
                            lines.append(f'    if showMfeTargets and f_neowave_cutoff_is_fresh() and timenow <= {tt2}\n        f_mfe_zone({tt1}, {tt2}, {target_low}, {target_high}, {role_color}, color.new({role_color}, 82), "{txt}")')
                            expired_txt = _pine_safe(f"{tf} {role} · HISTORICAL TARGET\n{target_text}\nCUTOFF STALE OR ETA EXPIRED — rerun with fresh OHLC")
                            lines.append(f'    else if showMfeTargets and (not f_neowave_cutoff_is_fresh() or timenow > {tt2})\n        f_mfe_marker({tt2}, ({target_low} + {target_high}) / 2.0, "{expired_txt}", color.gray)')
                    elif latest_point_time:
                        txt = _pine_safe(f"{tf} {role} · AUDIT ONLY\n{scenario_name} · {current_leg} → {next_event}\n{target_text}\nETA WITHHELD · {eta_status}\nTarget range is not a live projection")
                        lines.append(f'    if showMfeTargets\n        f_mfe_marker({latest_point_time}, ({target_low} + {target_high}) / 2.0, "{txt}", color.gray)')

                inv = branch.get("invalidation_zone") if _consistency_pass and isinstance(branch.get("invalidation_zone"), Mapping) else None
                if inv:
                    il = _num(inv.get("low")); ih = _num(inv.get("high"))
                    inv_start = _pine_time({"timestamp": (pts[-1].get("timestamp") if pts and isinstance(pts[-1], Mapping) else None)}, pine_timezone)
                    inv_end = _pine_time({"timestamp": (tw or {}).get("end")}, pine_timezone) if (tw or {}).get("end") else None
                    if il is not None and ih is not None and inv_start and inv_end and not mfe_eta_stale_or_unknown:
                        txt = _pine_safe(f"{tf} {role} INVALIDATION\n{il:,.2f}–{ih:,.2f}")
                        lines.append(f'    if showMfeInvalidation and f_neowave_cutoff_is_fresh() and timenow <= {inv_end}\n        f_mfe_zone({inv_start}, {inv_end}, {il}, {ih}, color.red, color.new(color.red, 80), "{txt}")')

        lines += [
            "",
            '// MFE probabilities are candidate-set heuristic ranks; chart zones do not certify structure.',
        ]

    # --- SDE C-wave ordinal subdivision: one selected parent candidate, complete available sequence. ---
    subwave = lock.get("subwave_analysis") or {}
    selected_subwave = subwave.get("selected_candidate") if isinstance(subwave, Mapping) and isinstance(subwave.get("selected_candidate"), Mapping) else None
    if selected_subwave is None and isinstance(subwave, Mapping):
        # Backward-compatible ingestion: older immutable payloads exposed only
        # candidates[]. Select one governed candidate rather than overlaying all.
        _candidate_rows = [x for x in (subwave.get("candidates") or []) if isinstance(x, Mapping)]
        _candidate_rows.sort(key=lambda x: (0 if str(x.get("scenario_classification") or "").upper() == "PRIMARY" else 1, str(x.get("scenario_id") or "")))
        selected_subwave = _candidate_rows[0] if _candidate_rows else None
    if selected_subwave:
        sid = str(selected_subwave.get("scenario_id") or "")
        idx = next((int(item["index"]) for item in prepared if str(item["sid"]) == sid), None)
        geom_audit = selected_subwave.get("parent_child_geometry_audit") if isinstance(selected_subwave.get("parent_child_geometry_audit"), Mapping) else {}
        coverage_audit = selected_subwave.get("child_sequence_coverage_audit") if isinstance(selected_subwave.get("child_sequence_coverage_audit"), Mapping) else {}
        lines += [
            "",
            f"// SDE-SUBWAVE-FORECAST-1.6 — selected parent {sid}; ordinal monowave candidates only, not certified Neely labels.",
            f"// Parent/child geometry: {geom_audit.get('status','NOT_RECORDED')}; child sequence coverage: {coverage_audit.get('status','NOT_RECORDED')}.",
            "// Full eligible sequence is rendered (subject to TradingView object ceiling); price/time detail is off by default for readability.",
        ]
        if idx is None:
            lines.append("// Subwave candidate references a scenario not present in the scenario registry; rendering withheld.")
        elif (geom_audit.get("status") in {"BLOCKED_PARENT_CHILD_WINDOW_MISMATCH", "PARENT_C_ENDPOINT_PRECEDES_CUTOFF"}
              or selected_subwave.get("status") in {"HISTORICAL_SUBDIVISION_ONLY", "LIMITED_STALE_SUBDIVISION_DATA", "LIMITED_PARTIAL_PARENT_CHILD_COVERAGE", "BLOCKED_PARENT_CHILD_GEOMETRY", "BLOCKED_PARENT_CHILD_WINDOW_MISMATCH"}
              or geom_audit.get("current_forecast_allowed") is False):
            lines.append("// C-WAVE NEXT-MONOWAVE FORECAST WITHHELD: parent-child geometry/freshness gate failed; inspect audit for exact boundary errors.")
            _subwave_gate = f'(selectedScenario == "{_pine_safe(ALL_OPTION)}" or s{idx})'
            # Historical observed child pivots may be drawn within the parent C geometry;
            # the current/developing tag and target are withheld.
            for sw in (selected_subwave.get("completed_subwaves") or [])[:350]:
                a, b = sw.get("start") or {}, sw.get("end") or {}
                t1, t2 = _pine_time(a, pine_timezone), _pine_time(b, pine_timezone)
                p1, p2 = _num(a.get("price")), _num(b.get("price"))
                if t1 is None or t2 is None or p1 is None or p2 is None: continue
                arrow = "↑" if str(sw.get("direction") or "").upper() == "UP" else "↓" if str(sw.get("direction") or "").upper() == "DOWN" else "•"
                label = _pine_safe(f"{sw.get('label','C.?')} {arrow} · HISTORICAL")
                price_text = _pine_safe(f"FROM ₹{p1:,.2f} → TO ₹{p2:,.2f}")
                time_text = _pine_safe(f"FROM {a.get('timestamp') or a.get('date') or 'TIME_UNAVAILABLE'} → TO {b.get('timestamp') or b.get('date') or 'TIME_UNAVAILABLE'}")
                is_primary = str(selected_subwave.get("scenario_classification") or "").upper() == "PRIMARY"
                lines.append(f'if barstate.islast and showCSubwaves and {_subwave_gate}\n    f_subwave_draw({t1}, {p1}, {t2}, {p2}, "{label}", "{price_text}", "{time_text}", {str(is_primary).lower()})')
        else:
            _subwave_gate = f'(selectedScenario == "{_pine_safe(ALL_OPTION)}" or s{idx})'
            completed = selected_subwave.get("completed_subwaves") or []
            active = selected_subwave.get("current_subwave_candidate")
            max_chart_children = 350
            for sw in completed[:max_chart_children]:
                a, b = sw.get("start") or {}, sw.get("end") or {}
                t1, t2 = _pine_time(a, pine_timezone), _pine_time(b, pine_timezone)
                p1, p2 = _num(a.get("price")), _num(b.get("price"))
                if t1 is None or t2 is None or p1 is None or p2 is None:
                    continue
                direction = str(sw.get("direction") or "?").upper()
                arrow = "↑" if direction == "UP" else "↓" if direction == "DOWN" else "•"
                state = "CANDIDATE" if str(sw.get("state") or "").upper() != "COMPLETED_MONOWAVE_CANDIDATE" else "COMPLETED CANDIDATE"
                label = _pine_safe(f"{sw.get('label','C.?')} {arrow} · {state}")
                price_text = _pine_safe(f"FROM ₹{p1:,.2f} → TO ₹{p2:,.2f}")
                time_text = _pine_safe(f"FROM {a.get('timestamp') or a.get('date') or 'TIME_UNAVAILABLE'} → TO {b.get('timestamp') or b.get('date') or 'TIME_UNAVAILABLE'}")
                is_primary = str(selected_subwave.get("scenario_classification") or "").upper() == "PRIMARY"
                lines.append(f'if barstate.islast and showCSubwaves and {_subwave_gate}\n    f_subwave_draw({t1}, {p1}, {t2}, {p2}, "{label}", "{price_text}", "{time_text}", {str(is_primary).lower()})')
            if len(completed) > max_chart_children:
                lines.append(f"// RENDER LIMIT: {len(completed)-max_chart_children} additional candidates retained in report/payload but not drawn to stay below TradingView object limits.")
            if isinstance(active, Mapping):
                a, b = active.get("start") or {}, active.get("current_extreme") or {}
                t1, t2 = _pine_time(a, pine_timezone), _pine_time(b, pine_timezone)
                p1, p2 = _num(a.get("price")), _num(b.get("price"))
                if t1 is not None and t2 is not None and p1 is not None and p2 is not None:
                    direction = str(active.get("direction") or "?").upper()
                    arrow = "↑" if direction == "UP" else "↓" if direction == "DOWN" else "•"
                    label = _pine_safe(f"{active.get('label','C.?')} {arrow} · DEVELOPING CANDIDATE")
                    price_text = _pine_safe(f"FROM ₹{p1:,.2f} → CURRENT ₹{p2:,.2f}")
                    time_text = _pine_safe(f"FROM {a.get('timestamp') or a.get('date') or 'TIME_UNAVAILABLE'} → CURRENT {b.get('timestamp') or b.get('date') or 'TIME_UNAVAILABLE'}")
                    is_primary = str(selected_subwave.get("scenario_classification") or "").upper() == "PRIMARY"
                    lines.append(f'if barstate.islast and showCSubwaves and {_subwave_gate}\n    f_subwave_draw({t1}, {p1}, {t2}, {p2}, "{label}", "{price_text}", "{time_text}", {str(is_primary).lower()})')
            projection = selected_subwave.get("next_monowave_projection") or {}
            target, tw = projection.get("target") or {}, projection.get("time_window") or {}
            if projection.get("status") == "AVAILABLE_NON_CERTIFYING_STATISTICAL_PROJECTION" and target and tw:
                tl, th = _num(target.get("low")), _num(target.get("high"))
                tt1 = _pine_time({"timestamp": tw.get("start")}, pine_timezone)
                tt2 = _pine_time({"timestamp": tw.get("end")}, pine_timezone)
                if tl is not None and th is not None and tt1 is not None and tt2 is not None:
                    nlabel = str(active.get("label") if isinstance(active, Mapping) else "C.?next")
                    try:
                        ordinal = int(nlabel.split(".")[-1]) + 1
                        next_label = f"C.{ordinal}"
                    except Exception:
                        next_label = "NEXT C MONOWAVE"
                    txt = _pine_safe(f"{sid} {next_label} NEXT MONOWAVE · {projection.get('expected_direction')}\\nTARGET: {tl:,.2f}–{th:,.2f}\\nEST TIME: {tw.get('start')} → {tw.get('end')}\\nHISTORICAL Q25–Q75 · n={projection.get('sample_count')}")
                    lines.append(f"if barstate.islast and showCSubwaves and {_subwave_gate} and showNextMonowaveTargets")
                    lines.append(f'    f_subwave_zone({tt1}, {tt2}, {tl}, {th}, color.aqua, "{txt}")')
            if coverage_audit.get("status") != "FULL_PARENT_COVERAGE":
                lines.append(f"// WARNING: child sequence coverage is {coverage_audit.get('status','UNKNOWN')}; do not interpret as a complete nested structure.")
            lines += [
                "",
                "// C.n is a chronological SDE ordinal, not a certified NEOWAVE :3/:5 label.",
                "// Forecasts remain candidate-only and are not GSI-TGT levels; no structural mutation occurs.",
            ]
        # Draw later swings separately if they cannot be assigned to the selected
        # parent C count. Never relabel these as C.n merely to fill the sequence.
        trace = subwave.get("current_unassigned_monowave_trace") if isinstance(subwave, Mapping) else None
        if isinstance(trace, Mapping) and idx is not None:
            lines += [
                "",
                f"// Current post-parent trace: {trace.get('status','LIMITED')}; assignment {trace.get('assignment','UNASSIGNED')}; source timeframe {trace.get('source_timeframe','UNKNOWN')}.",
                "// Developing endpoint is an observed intrabar extreme candidate, not a bar-close price; same-scope close-side reconciliation remains a separate gate.",
            ]
            _subwave_gate = f'(selectedScenario == "{_pine_safe(ALL_OPTION)}" or s{idx})' 
            for post_wave in (trace.get("completed_monowaves") or [])[-12:]:
                a, b = post_wave.get("start") or {}, post_wave.get("end") or {}
                t1, t2 = _pine_time(a, pine_timezone), _pine_time(b, pine_timezone)
                p1, p2 = _num(a.get("price")), _num(b.get("price"))
                if t1 is None or t2 is None or p1 is None or p2 is None:
                    continue
                direction = str(post_wave.get("direction") or "UNKNOWN").upper()
                arrow = "↑" if direction == "UP" else "↓" if direction == "DOWN" else "•"
                _post_state = "CURRENT UNASSIGNED" if trace.get("status") == "CURRENT_CANDIDATE_EVIDENCE" else "HISTORICAL ONLY"
                label = _pine_safe(f"POST-C {arrow} · {_post_state}")
                price_text = _pine_safe(f"FROM ₹{p1:,.2f} → TO ₹{p2:,.2f}")
                time_text = _pine_safe(f"FROM {a.get('timestamp') or 'TIME_UNAVAILABLE'} → TO {b.get('timestamp') or 'TIME_UNAVAILABLE'}")
                lines.append(f'if barstate.islast and showCSubwaves and {_subwave_gate}\n    f_subwave_draw({t1}, {p1}, {t2}, {p2}, "{label}", "{price_text}", "{time_text}", false)')
            for post_wave in (trace.get("developing_monowave_candidates") or [])[-3:]:
                a, b = post_wave.get("start") or {}, post_wave.get("current_extreme") or {}
                t1, t2 = _pine_time(a, pine_timezone), _pine_time(b, pine_timezone)
                p1, p2 = _num(a.get("price")), _num(b.get("price"))
                if t1 is None or t2 is None or p1 is None or p2 is None:
                    continue
                direction = str(post_wave.get("direction") or "UNKNOWN").upper()
                arrow = "↑" if direction == "UP" else "↓" if direction == "DOWN" else "•"
                _post_state = "DEVELOPING, UNASSIGNED · CURRENT EXTREME (NOT CLOSE)" if trace.get("status") == "CURRENT_CANDIDATE_EVIDENCE" else "DEVELOPING, HISTORICAL ONLY · INTRABAR EXTREME"
                label = _pine_safe(f"POST-C {arrow} · {_post_state}")
                price_text = _pine_safe(f"FROM ₹{p1:,.2f} → CURRENT EXTREME ₹{p2:,.2f} (NOT CLOSE)")
                time_text = _pine_safe(f"FROM {a.get('timestamp') or 'TIME_UNAVAILABLE'} → CURRENT EXTREME {b.get('timestamp') or 'TIME_UNAVAILABLE'}")
                lines.append(f'if barstate.islast and showCSubwaves and {_subwave_gate}\n    f_subwave_draw({t1}, {p1}, {t2}, {p2}, "{label}", "{price_text}", "{time_text}", false)')

    # --- Read-only grouped minor corrective-structure hypotheses. ---
    _minor_payload = subwave.get("current_leg_structural_candidates") if isinstance(subwave, Mapping) else None
    _minor_rows = [dict(x) for x in _minor_rows_input]
    _minor_rows.sort(key=_minor_candidate_sort_key)
    _minor_family_order = ["ZIGZAG", "FLAT", "DOUBLE_CORRECTION", "TRIPLE_CORRECTION", "TRIANGLE", "DIAMETRIC", "SYMMETRICAL"]
    _minor_color_by_family = {"ZIGZAG": "color.aqua", "FLAT": "color.teal", "DOUBLE_CORRECTION": "color.orange",
                              "TRIPLE_CORRECTION": "color.fuchsia", "TRIANGLE": "color.purple", "DIAMETRIC": "color.orange", "SYMMETRICAL": "color.aqua"}
    _minor_by_family: dict[str, list[Mapping[str, Any]]] = {family: [] for family in _minor_family_order}
    for _candidate in _minor_rows:
        _minor_by_family.setdefault(str(_candidate.get("pattern_family") or "UNKNOWN"), []).append(_candidate)
    _minor_best_by_family: dict[str, Mapping[str, Any]] = {}
    for _family in _minor_family_order:
        _rows_for_family = _minor_by_family.get(_family, [])
        _rows_for_family.sort(key=lambda x: (-float(x.get("candidate_probability_pct") or 0.0), int(x.get("rank") or 9999), str(x.get("candidate_id") or "")))
        if _rows_for_family:
            _minor_best_by_family[_family] = _rows_for_family[0]
    _minor_global_best = max(_minor_rows, key=lambda x: (float(x.get("candidate_probability_pct") or 0.0), -int(x.get("rank") or 999999)), default=None)
    _minor_global_best_id = str(_minor_global_best.get("candidate_id") or "") if isinstance(_minor_global_best, Mapping) else ""
    _nested_hypothesis_entries_for_pine = [entry for c in _minor_rows for entry in _flatten_nested_hypothesis_tree(c)]
    _nested_hypotheses_for_pine = [entry["candidate"] for entry in _nested_hypothesis_entries_for_pine]
    _nested_hypothesis_ids_for_pine = [str(n.get("candidate_id") or "") for n in _nested_hypotheses_for_pine if n.get("candidate_id")]
    _nested_expected_segments_for_pine = 0
    _nested_latest_endpoint_ms = None
    _candidate_earliest_endpoint_ms = None
    for _candidate_for_time in _minor_rows:
        _wave_groups = [w for w in (_candidate_for_time.get("waves") or []) if isinstance(w, Mapping)]
        for _top_wave_for_time in _wave_groups:
            _top_start_for_time = _top_wave_for_time.get("start") if isinstance(_top_wave_for_time.get("start"), Mapping) else {}
            _top_end_for_time = _top_wave_for_time.get("end") if isinstance(_top_wave_for_time.get("end"), Mapping) else {}
            _top_start_ts_for_time = _pine_time(_top_start_for_time, pine_timezone)
            _top_end_ts_for_time = _pine_time(_top_end_for_time, pine_timezone)
            if _top_start_ts_for_time is not None:
                _candidate_earliest_endpoint_ms = _top_start_ts_for_time if _candidate_earliest_endpoint_ms is None else min(_candidate_earliest_endpoint_ms, _top_start_ts_for_time)
            if _top_end_ts_for_time is not None:
                _nested_latest_endpoint_ms = _top_end_ts_for_time if _nested_latest_endpoint_ms is None else max(_nested_latest_endpoint_ms, _top_end_ts_for_time)
                _candidate_earliest_endpoint_ms = _top_end_ts_for_time if _candidate_earliest_endpoint_ms is None else min(_candidate_earliest_endpoint_ms, _top_end_ts_for_time)
        _nested_audit_for_time = _candidate_for_time.get("nested_hypothesis_audit") if isinstance(_candidate_for_time.get("nested_hypothesis_audit"), Mapping) else {}
        for _slot_for_time in (_nested_audit_for_time.get("slots") or []):
            if not isinstance(_slot_for_time, Mapping):
                continue
            for _nested_for_time in (_slot_for_time.get("candidate_alternatives") or []):
                if not isinstance(_nested_for_time, Mapping):
                    continue
                for _nested_wave_for_time in (_nested_for_time.get("waves") or []):
                    if not isinstance(_nested_wave_for_time, Mapping):
                        continue
                    _na = _nested_wave_for_time.get("start") if isinstance(_nested_wave_for_time.get("start"), Mapping) else {}
                    _nb = _nested_wave_for_time.get("end") if isinstance(_nested_wave_for_time.get("end"), Mapping) else {}
                    _nt1, _nt2 = _pine_time(_na, pine_timezone), _pine_time(_nb, pine_timezone)
                    _np1, _np2 = _num(_na.get("price")), _num(_nb.get("price"))
                    if _nt1 is not None and _nt2 is not None and _np1 is not None and _np2 is not None:
                        _nested_expected_segments_for_pine += 1
                        _nested_latest_endpoint_ms = _nt2 if _nested_latest_endpoint_ms is None else max(_nested_latest_endpoint_ms, _nt2)
                        _candidate_earliest_endpoint_ms = _nt1 if _candidate_earliest_endpoint_ms is None else min(_candidate_earliest_endpoint_ms, _nt1)
    if isinstance(_minor_payload, Mapping):
        lines += [
            "",
            "// PROBABILISTIC MICRO-LEG CANDIDATES: all returned hypotheses remain available for review.",
            f"// Generator `{_minor_payload.get('engine','UNKNOWN')}` · candidate source timeframe {_pine_safe(str(_minor_payload.get('candidate_source_timeframe') or _minor_payload.get('source_timeframe') or 'UNAVAILABLE'))} · parent timeframe {_pine_safe(str(_minor_payload.get('parent_timeframe') or 'UNRESOLVED'))} · source gate {_pine_safe(str(_minor_payload.get('status') or 'UNKNOWN'))} · connected swings {_pine_safe(str(_minor_payload.get('connected_swing_count') if _minor_payload.get('connected_swing_count') is not None else 'NOT EVALUATED'))} · parent assignment {_pine_safe(str(_minor_payload.get('parent_assignment') or 'UNASSIGNED_TO_PARENT_C; PARENT_DEGREE_UNRESOLVED'))}.",
            "// Probabilities are uncalibrated relative weights. Candidate paths are non-certifying and never locked levels.",
        ]
        if bool(_minor_payload.get("historical_only")):
            lines += [
                "// HISTORICAL GEOMETRY ONLY: candidate waves below are source-stamped historical evidence.",
                "// CURRENT TARGETS, INVALIDATION LEVELS AND ETA ARE WITHHELD because the 15M source is stale.",
                "// Refresh 15M OHLC and rerun before using any current-price/current-time projection.",
            ]
        for _family in _minor_family_order:
            _fam_rows = _minor_by_family.get(_family, [])
            _best = _minor_best_by_family.get(_family)
            _best_id = str(_best.get("candidate_id") or "") if isinstance(_best, Mapping) else ""
            if not _fam_rows:
                lines.append(f"// {_family}: no candidate generated; inspect family-generation audit.")
                continue
            for _candidate in _fam_rows:
                _cid = str(_candidate.get("candidate_id") or "UNASSIGNED")
                _is_best = _cid == _best_id
                _candidate_option = _minor_option_by_id.get(_cid, _pine_safe(_cid))
                _condition_parts = [f'{_minor_selector_var} == "{_pine_safe(_minor_all_option)}"', f'{_minor_selector_var} == "{_candidate_option}"']
                if not _audit_mode and _cid == _minor_default_id:
                    _condition_parts.append(f'{_minor_selector_var} == "{_pine_safe(_minor_top_option)}"')
                _condition = "(" + " or ".join(_condition_parts) + ")"
                _adj = _candidate.get("adjudication") if isinstance(_candidate.get("adjudication"), Mapping) else {}
                _geom = _candidate.get("geometry_audit") if isinstance(_candidate.get("geometry_audit"), Mapping) else {}
                _adj_status = str(_adj.get("status") or "UNDERDETERMINED")
                _rejected = _adj_status == "REJECTED_GEOMETRY" or str(_geom.get("status") or "").startswith("FAIL")
                _candidate_prob = float(_candidate.get("candidate_probability_pct") or 0.0)
                _family_prob = float(_candidate.get("family_probability_pct") or 0.0)
                _micro = _candidate.get("micro_leg_forecast") if isinstance(_candidate.get("micro_leg_forecast"), Mapping) else {}
                _projection = _micro.get("candidate_completion_projection") if isinstance(_micro.get("candidate_completion_projection"), Mapping) else {}
                lines.append(f"// Candidate {_pine_safe(_cid)} · {_adj_status} · geometry {str(_geom.get('status') or 'NOT_EVALUATED')} · candidate RW={_candidate_prob:.2f}% · family RW={_family_prob:.2f}%")
                _waves = _candidate.get("waves") if isinstance(_candidate.get("waves"), list) else []
                for _wave in _waves:
                    if not isinstance(_wave, Mapping):
                        continue
                    _wa = _wave.get("start") if isinstance(_wave.get("start"), Mapping) else {}
                    _wb = _wave.get("end") if isinstance(_wave.get("end"), Mapping) else {}
                    _t1, _t2 = _pine_time(_wa, pine_timezone), _pine_time(_wb, pine_timezone)
                    _p1, _p2 = _num(_wa.get("price")), _num(_wb.get("price"))
                    if _t1 is None or _t2 is None or _p1 is None or _p2 is None:
                        continue
                    _short_family = {"ZIGZAG": "ZZ", "FLAT": "FL", "DOUBLE_CORRECTION": "DC", "TRIPLE_CORRECTION": "TC", "TRIANGLE": "TRI", "DIAMETRIC": "DIA", "SYMMETRICAL": "SYM"}.get(_family, _family[:4])
                    _label = _pine_safe(f"MINOR {_short_family} {_wave.get('label','?')} · {_cid[-5:]} · {_candidate_prob:.1f}%")
                    _price_text = _pine_safe(f"FROM ₹{_p1:,.2f} → TO ₹{_p2:,.2f}")
                    _time_text = _pine_safe(f"FROM {_wa.get('timestamp') or 'TIME_UNAVAILABLE'} → TO {_wb.get('timestamp') or 'TIME_UNAVAILABLE'}")
                    lines.append(f"if barstate.islast and {_condition}")
                    lines.append(f'    f_minor_draw({_t1}, {_p1}, {_t2}, {_p2}, "{_label}", "{_price_text}", "{_time_text}", {_minor_color_by_family.get(_family, "color.silver")}, {str(_rejected).lower()})')

                # Nested alternatives are separately guarded per drawable segment;
                # they are not nested under the whole parent candidate's block.
                _nested_audit = _candidate.get("nested_hypothesis_audit") if isinstance(_candidate.get("nested_hypothesis_audit"), Mapping) else {}
                _parent_is_global_best = _cid == _minor_global_best_id
                _nested_parent_gate = (
                    f'(nestedCandidateMode == "ALL GENERATED" or '
                    f'(nestedCandidateMode == "TOP RANKED PARENT" and {str(_parent_is_global_best).lower()}) or '
                    f'(nestedCandidateMode == "BEST PER FAMILY PARENTS" and {str(_is_best).lower()}))'
                )
                for _nested_entry in _flatten_nested_hypothesis_tree(_candidate):
                    _nested = _nested_entry["candidate"]
                    _nested_id = str(_nested.get("candidate_id") or "UNASSIGNED")
                    _nested_parent_id = str(_nested_entry.get("parent_candidate_id") or _cid)
                    _nested_depth = int(_nested_entry.get("candidate_depth") or 2)
                    _parent_wave_label = str(_nested_entry.get("parent_wave_label") or "?")
                    _nested_family = str(_nested.get("pattern_family") or "UNKNOWN").upper()
                    _nested_col = _minor_color_by_family.get(_nested_family, "color.silver")
                    _nested_adj = _nested.get("adjudication") if isinstance(_nested.get("adjudication"), Mapping) else {}
                    _nested_geom = _nested.get("geometry_audit") if isinstance(_nested.get("geometry_audit"), Mapping) else {}
                    _nested_rejected = str(_nested_adj.get("status") or "").startswith("REJECTED") or str(_nested_geom.get("status") or "").startswith("FAIL")
                    lines.append(f"// NESTED CHILD {_pine_safe(_nested_id)} · ROOT {_pine_safe(_cid)} · PARENT {_pine_safe(_nested_parent_id)} · DEPTH {_nested_depth} · PARENT WAVE {_pine_safe(_parent_wave_label)} · {_nested_family} · {_nested_adj.get('status', 'UNDERDETERMINED')}")
                    for _nested_wave in (_nested.get("waves") or []):
                        if not isinstance(_nested_wave, Mapping):
                            continue
                        _nwa = _nested_wave.get("start") if isinstance(_nested_wave.get("start"), Mapping) else {}
                        _nwb = _nested_wave.get("end") if isinstance(_nested_wave.get("end"), Mapping) else {}
                        _nt1, _nt2 = _pine_time(_nwa, pine_timezone), _pine_time(_nwb, pine_timezone)
                        _np1, _np2 = _num(_nwa.get("price")), _num(_nwb.get("price"))
                        if _nt1 is None or _nt2 is None or _np1 is None or _np2 is None:
                            continue
                        _nlabel_base = _pine_safe(f'NESTED D{_nested_depth} {_nested_family} {_nested_wave.get("label", "?")} · PARENT {_family}/{_parent_wave_label} · {_nested_id[-6:]} / {_cid[-6:]}')
                        _nlabel_full = _pine_safe(f'ID {_nested_id} · ROOT {_cid} · PARENT {_nested_parent_id} · {_nested_adj.get("status", "UNDERDETERMINED")} · geometry {_nested_geom.get("status", "NOT_EVALUATED")}')
                        _nlabel_expr = f'"{_nlabel_base}" + (showNestedCandidateIDs ? "\\n{_nlabel_full}" : "")'
                        _nested_guard = f'barstate.islast and ({_condition}) and nestedCandidateMode != "OFF" and ({_nested_parent_gate})'
                        lines.append(f"if {_nested_guard}")
                        lines.append("    if nwNestedSegmentsDrawn < nestedCandidateSegmentCap")
                        lines.append(f'        f_nested_minor_draw({_nt1}, {_np1}, {_nt2}, {_np2}, {_nlabel_expr}, {_nested_col}, {str(_nested_rejected).lower()})')
                        lines.append("        nwNestedSegmentsDrawn += 1")
                        lines.append("    else")
                        lines.append("        nwNestedSegmentsSuppressed += 1")

                # Pattern-conditioned terminal envelope and invalidation are their
                # own tiny scopes; ETA may be withheld for intersected/crossed targets.
                _proj_target = _projection.get("target") if isinstance(_projection.get("target"), Mapping) else None
                _tw = _projection.get("time_window") if isinstance(_projection.get("time_window"), Mapping) else {}
                _pt1 = _pine_time({"timestamp": _tw.get("start")}, pine_timezone) if _tw.get("start") else None
                _pt2 = _pine_time({"timestamp": _tw.get("end")}, pine_timezone) if _tw.get("end") else None
                _pl = _num((_proj_target or {}).get("low")); _ph = _num((_proj_target or {}).get("high"))
                _ref = _projection.get("target_reference") if isinstance(_projection.get("target_reference"), Mapping) else {}
                if _proj_target and _pl is not None and _ph is not None:
                    _proj_status = str(_projection.get("status") or "TARGET_STATUS_UNAVAILABLE")
                    _ahead = _projection.get("target_envelope_is_ahead_of_cutoff") is True
                    _proj_label = _pine_safe(f"{_family} {_projection.get('target_wave','?')} TERMINAL ENVELOPE · {_cid} · {'AUDIT ONLY NON-ACTIONABLE · ' if _rejected else ''}RW={_candidate_prob:.2f}% · {_proj_status}")
                    _proj_price = _pine_safe(f"{'AUDIT ENVELOPE (NOT A FORECAST)' if _rejected else 'PROVISIONAL TARGET'} {_pl:,.2f}–{_ph:,.2f} · reference {_ref.get('wave','?')} × {_ref.get('minimum_factor','?')}–{_ref.get('maximum_factor','?')}")
                    _tw_status = "BLOCKED_GEOMETRY_REJECTED_AUDIT_ONLY" if _rejected else str(_tw.get("status") or _projection.get("eta_status") or "ETA_UNAVAILABLE")
                    if _tw.get("start") and _tw.get("end") and not _rejected:
                        _proj_time = _pine_safe(f"ESTIMATED WINDOW {_tw.get('start')} → {_tw.get('end')} · {_tw_status}")
                    else:
                        _proj_time = _pine_safe(f"TIME: WITHHELD · {_tw_status} · no actionable ETA for this candidate")
                    lines.append(f"if barstate.islast and showMinorCandidateTargets and ({_condition})")
                    if _ahead and _pt1 and _pt2 and not _rejected:
                        lines.append(f'    f_minor_target({_pt1}, {_pt2}, {_pl}, {_ph}, "{_proj_label}", "{_proj_price}", "{_proj_time}", {_minor_color_by_family.get(_family, "color.silver")}, {str(_rejected).lower()})')
                    else:
                        # A crossed/intersecting/ETA-withheld envelope must not be
                        # masqueraded as a forward target. Show it as an explicit
                        # reference marker anchored to the final observed candidate leg.
                        _anchor = None
                        if _waves:
                            _last_wave = _waves[-1] if isinstance(_waves[-1], Mapping) else {}
                            _last_end = _last_wave.get("end") if isinstance(_last_wave.get("end"), Mapping) else {}
                            _anchor = _pine_time(_last_end, pine_timezone)
                        if _anchor:
                            _marker_label = _pine_safe(f"{_family} {_projection.get('target_wave','?')} ENVELOPE · NOT A LIVE FORWARD TARGET · {_projection.get('status','DIAGNOSTIC')}")
                            lines.append(f'    f_minor_target_marker({_anchor}, ({_pl} + {_ph}) / 2.0, "{_marker_label} · {_cid}", "{_proj_price}", "{_proj_time}", {_minor_color_by_family.get(_family, "color.silver")}, {str(_rejected).lower()})')
                    _inv = _projection.get("invalidation") if isinstance(_projection.get("invalidation"), Mapping) else {}
                    _inv_price = _num(_inv.get("price"))
                    if _inv_price is not None and _pt1 and _pt2:
                        _inv_label = _pine_safe(f"{_cid} INVALIDATION · RW={_candidate_prob:.2f}% · {_inv.get('trigger','CANDIDATE_LOCAL')}")
                        lines.append(f"if barstate.islast and showMinorCandidateTargets and ({_condition})")
                        lines.append(f'    f_minor_level({_pt1}, {_pt2}, {_inv_price}, "{_inv_label}", {_minor_color_by_family.get(_family, "color.silver")}, {str(_rejected).lower()})')

        # Shared current-micro geometry is emitted once per branch, not repeated
        # as a candidate-specific projection. Every guard remains shallow.
        _shared = _minor_payload.get("shared_micro_forecast")
        if isinstance(_shared, Mapping):
            lines += [
                "// SHARED CURRENT-MICRO BRANCH GEOMETRY — shared across templates, separate from terminal envelopes.",
                f"// Shared forecast ID: {_pine_safe(str(_shared.get('id') or 'UNAVAILABLE'))}; scope: {_pine_safe(str(_shared.get('scope') or 'TRACE_ANCHORED'))}.",
            ]
            _shared_color = _minor_color_by_family.get("ZIGZAG", "color.aqua")
            for _branch in (_shared.get("branches") or []):
                if not isinstance(_branch, Mapping):
                    continue
                _bt = _branch.get("target") if isinstance(_branch.get("target"), Mapping) else None
                _btw = _branch.get("time_window") if isinstance(_branch.get("time_window"), Mapping) else {}
                _bt1 = _pine_time({"timestamp": _btw.get("start")}, pine_timezone) if _btw.get("start") else None
                _bt2 = _pine_time({"timestamp": _btw.get("end")}, pine_timezone) if _btw.get("end") else None
                _blo, _bhi = _num((_bt or {}).get("low")), _num((_bt or {}).get("high"))
                _branch_gate = _target_direction_gate(_shared.get("current_price_at_cutoff"), _branch.get("direction"), _bt)
                if _branch_gate.get("status") == "FAIL":
                    lines.append(f"// BLOCKED_TARGET_DIRECTION_CONFLICT: shared {_pine_safe(str(_branch.get('role') or 'BRANCH'))}; anchor={_branch_gate.get('anchor')}; direction={_branch_gate.get('direction')}; target={_branch_gate.get('target_low')}..{_branch_gate.get('target_high')}; target/ETA intentionally not plotted.")
                elif _bt and _bt1 and _bt2 and _blo is not None and _bhi is not None:
                    _branch_label = _pine_safe(f"SHARED MICRO {_branch.get('role','BRANCH')} · baseline RW={float(_branch.get('conditional_probability_pct') or 0.0):.1f}% · {_branch.get('eta_status') or 'ETA_REVIEW'}")
                    _branch_price = _pine_safe(f"TARGET {_blo:,.2f}–{_bhi:,.2f} · {_branch.get('direction','?')}")
                    _branch_time = _pine_safe(f"ETA {_btw.get('start','UNAVAILABLE')} → {_btw.get('end','UNAVAILABLE')} · freshness {_branch.get('eta_status') or 'UNAVAILABLE'}")
                    lines.append('if barstate.islast and showSharedMicroTargets')
                    lines.append(f'    f_minor_target({_bt1}, {_bt2}, {_blo}, {_bhi}, "{_branch_label}", "{_branch_price}", "{_branch_time}", {_shared_color}, false)')
                    _branch_inv = _branch.get("invalidation") if isinstance(_branch.get("invalidation"), Mapping) else {}
                    _branch_inv_price = _num(_branch_inv.get("price"))
                    if _branch_inv_price is not None:
                        _branch_inv_label = _pine_safe(f"SHARED MICRO {_branch.get('role','BRANCH')} INVALIDATION · {_branch_inv.get('trigger','CANDIDATE_LOCAL')}")
                        lines.append('if barstate.islast and showSharedMicroTargets')
                        lines.append(f'    f_minor_level({_bt1}, {_bt2}, {_branch_inv_price}, "{_branch_inv_label}", {_shared_color}, false)')

        # Static retained-set counts help distinguish "not generated" from "generated
        # but visually overlapped". Runtime unique-segment count is computed after dedupe.
        _minor_geometry_pass = sum(1 for c in _minor_rows if str(((c.get("geometry_audit") or {}).get("status") if isinstance(c.get("geometry_audit"), Mapping) else "")).upper() in {"PASS", "PASS_SKELETON_ONLY"})
        _minor_underdetermined = sum(1 for c in _minor_rows if "UNDERDETERMINED" in str(((c.get("adjudication") or {}).get("status") if isinstance(c.get("adjudication"), Mapping) else "")).upper())
        _minor_rejected = sum(1 for c in _minor_rows if str(((c.get("adjudication") or {}).get("status") if isinstance(c.get("adjudication"), Mapping) else "")).upper() == "REJECTED_GEOMETRY")
        _minor_tf = str(_minor_payload.get("candidate_source_timeframe") or _minor_payload.get("source_timeframe") or "UNAVAILABLE").upper()
        _minor_parent_tf = str(_minor_payload.get("parent_timeframe") or "UNRESOLVED").upper()
        _minor_source_gate = str(_minor_payload.get("status") or "UNKNOWN").upper()
        _minor_diag_value = (f"HISTORICAL ONLY; TARGET/TIME WITHHELD; PARENT {_minor_parent_tf}"
                             if bool(_minor_payload.get("historical_only")) else f"{_minor_source_gate} / {_minor_parent_tf}")
        _tf_res = {"15M": "15", "1H": "60", "3H": "180", "1D": "1D", "1W": "1W", "1M": "1M"}.get(_minor_tf, "15")
        lines += [
            "    // All target envelopes are non-certifying; CH3-CH12, nested subdivisions and CH8 remain mandatory.",
            "// Visible-bar built-ins are bar opens; compare candidate end timestamps to the visible right bar close.",
            "nwVisibleRightCloseTime = ta.valuewhen(time == chart.right_visible_bar_time, time_close, 0)",
            "var table nwMinorDiagnostics = table.new(position.bottom_right, 2, 11, bgcolor=color.new(color.black, 18), frame_color=color.gray, frame_width=1, border_color=color.new(color.gray, 60), border_width=1, force_overlay=true)",
            "f_minor_diag_row(row, titleText, valueText, valueColor) =>",
            "    table.cell(nwMinorDiagnostics, 0, row, titleText, text_color=color.white)",
            "    table.cell(nwMinorDiagnostics, 1, row, valueText, text_color=valueColor)",
            "if barstate.islast and showMinorCandidateDiagnostics",
            '    table.cell(nwMinorDiagnostics, 0, 0, "MINOR CANDIDATES", text_color=color.white, bgcolor=color.new(color.black, 0))',
            f'    table.cell(nwMinorDiagnostics, 1, 0, "{_minor_tf} source", text_color=color.aqua, bgcolor=color.new(color.black, 0))',
            '    f_minor_diag_row(1, "Retained candidate IDs", "' + str(len(_minor_rows)) + '", color.white)',
            '    f_minor_diag_row(2, "Geometry pass / skeleton", "' + str(_minor_geometry_pass) + '", color.lime)',
            '    f_minor_diag_row(3, "Underdetermined", "' + str(_minor_underdetermined) + '", color.yellow)',
            '    f_minor_diag_row(4, "Rejected geometry", "' + str(_minor_rejected) + '", color.silver)',
            '    f_minor_diag_row(5, "Unique visible segments", str.tostring(array.size(nwMinorSegmentKeys)), color.aqua)',
            '    f_minor_diag_row(6, "Nested hypotheses available", "' + str(len(_nested_hypotheses_for_pine)) + '", color.aqua)',
            '    f_minor_diag_row(7, "Nested mode / drawn / capped", nestedCandidateMode + " / " + str.tostring(nwNestedSegmentsDrawn) + " / " + str.tostring(nwNestedSegmentsSuppressed), nwNestedSegmentsSuppressed > 0 ? color.orange : color.aqua)',
            '    f_minor_diag_row(8, "Chart / source timeframe", timeframe.period == "' + str(_tf_res) + '" ? "MATCH" : timeframe.period + " / ' + str(_minor_tf) + '", timeframe.period == "' + str(_tf_res) + '" ? color.lime : color.orange)',
            (f'    f_minor_diag_row(9, "Timeline / latest candidate", na(chart.left_visible_bar_time) or na(nwVisibleRightCloseTime) ? "VISIBLE WINDOW UNKNOWN" : (nwVisibleRightCloseTime < {_candidate_earliest_endpoint_ms} ? "VIEW BEFORE CANDIDATES" : (chart.left_visible_bar_time > {_nested_latest_endpoint_ms} ? "VIEW AFTER CANDIDATES" : "CANDIDATES IN VIEW WINDOW")), na(chart.left_visible_bar_time) or na(nwVisibleRightCloseTime) ? color.orange : (nwVisibleRightCloseTime < {_candidate_earliest_endpoint_ms} or chart.left_visible_bar_time > {_nested_latest_endpoint_ms} ? color.orange : color.lime))' if _nested_latest_endpoint_ms is not None and _candidate_earliest_endpoint_ms is not None else '    f_minor_diag_row(9, "Timeline / latest candidate", "NO TIMED CANDIDATE ENDPOINT", color.orange)'),
            f'    f_minor_diag_row(10, "Source gate / parent timeframe", "{_pine_safe(_minor_diag_value)}", {"color.lime" if _minor_source_gate == "CURRENT_CORRECTIVE_CANDIDATES_GENERATED" else "color.orange"})',
            "else if barstate.islast and not showMinorCandidateDiagnostics",
            '    table.clear(nwMinorDiagnostics, 0, 0, 1, 10)',
        ]

    # --- Recursive multi-timeframe current-monowave forecasts. ---
    # Every expected timeframe receives a row, including missing-source rows. Chart
    # drawings are live only for eligible branches on the selected/chart timeframe;
    # stale/expired geometry remains labelled audit-only in the table/marker layer.
    _recursive_pine = subwave.get("recursive_mtf_forecast") if isinstance(subwave, Mapping) and isinstance(subwave.get("recursive_mtf_forecast"), Mapping) else {}
    _recursive_pine_by_tf = {str(x.get("timeframe")): x for x in (_recursive_pine.get("timeframes") or []) if isinstance(x, Mapping)}
    _recursive_expected_tfs = ("1M", "1W", "1D", "3H", "1H", "15M")
    _recursive_pine_rows = [_recursive_pine_by_tf.get(tf, {"timeframe": tf, "status": "SOURCE_FRAME_MISSING_OR_UNSUPPORTED", "source_cutoff_status": "MISSING_OR_UNSUPPORTED", "current_leg": None, "primary": None, "alternate": None, "forecast_withheld_reason": "No source frame for this timeframe; no cross-timeframe substitution."}) for tf in _recursive_expected_tfs]
    _mtf_table_rows: list[dict[str, Any]] = []
    _mtf_target_calls: list[str] = []
    _tf_colors = {"1M": "color.blue", "1W": "color.purple", "1D": "color.teal", "3H": "color.aqua", "1H": "color.orange", "15M": "color.fuchsia"}
    _links_by_child = {str(lk.get("child_timeframe")): lk for lk in (_recursive_pine.get("hierarchy_links") or []) if isinstance(lk, Mapping)}

    def _mtf_table_branch_text(branch: Any, row_stale: bool = False) -> str:
        if not isinstance(branch, Mapping):
            return "NO BRANCH / SOURCE MISSING"
        zz = branch.get("target_zone") if isinstance(branch.get("target_zone"), Mapping) else {}
        ii = branch.get("invalidation_zone") if isinstance(branch.get("invalidation_zone"), Mapping) else {}
        ee = branch.get("eta") if isinstance(branch.get("eta"), Mapping) else {}
        ff = branch.get("global_cutoff_freshness") if isinstance(branch.get("global_cutoff_freshness"), Mapping) else {}
        reach = branch.get("forward_reachability_audit") if isinstance(branch.get("forward_reachability_audit"), Mapping) else {}
        low, high = _num(zz.get("low")), _num(zz.get("high"))
        ilow, ihigh = _num(ii.get("low")), _num(ii.get("high"))
        target_point = branch.get("target_point") if isinstance(branch.get("target_point"), Mapping) else {}
        point_price = _num(target_point.get("price"))
        target_text = f"{low:,.0f}-{high:,.0f}" if low is not None and high is not None else "NO TARGET"
        if point_price is not None:
            target_text = f"PT {point_price:,.0f} · Z {target_text}"
        inv_text = f"{ilow:,.0f}-{ihigh:,.0f}" if ilow is not None and ihigh is not None else "NO INV"
        eta_start, eta_end = str(ee.get("start") or "ETA N/A"), str(ee.get("end") or "ETA N/A")
        # Compact date strings keep the table usable at typical TradingView widths.
        def _short_ts(value: str) -> str:
            try:
                dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
                return dt.strftime("%m-%d %H:%M")
            except Exception:
                return value[:16]
        eta_text = f"{_short_ts(eta_start)}→{_short_ts(eta_end)}" if eta_start != "ETA N/A" and eta_end != "ETA N/A" else "ETA N/A"
        eligibility = str(branch.get("forecast_eligibility") or "").upper()
        reachable = bool(reach.get("forecast_eligible", True))
        branch_fresh = not bool(ff.get("source_is_stale")) and bool(ff.get("current_forecast_eligible", not row_stale))
        audit_only = row_stale or eligibility == "INELIGIBLE_AUDIT_ONLY" or not reachable or not branch_fresh
        trace = branch.get("target_derivation_trace") if isinstance(branch.get("target_derivation_trace"), Mapping) else {}
        model = str(branch.get("model") or "").upper()
        matched = int(branch.get("rule_conditioned_sample_count") or trace.get("matched_rule_condition_samples") or 0)
        selected = int(branch.get("selected_distribution_sample_count") or branch.get("sample_count") or 0)
        sample_quality = "NO-SAMPLE" if selected <= 0 else ("LOW-N" if selected < 5 else ("LIMITED-N" if selected < 20 else "HIST-N"))
        if branch.get("generic_fallback_used") or "GENERIC" in model or "GENERIC" in str(trace.get("selection") or "").upper():
            provenance = f"GENERIC ATR/LEG-SIZE · CH3 n={matched}"
        elif "CH3" in model or "RULE_CONDITIONED" in str(trace.get("selection") or "").upper():
            provenance = f"CH3 Q25–Q75 · n={selected} {sample_quality}"
        else:
            provenance = f"HIST Q25–Q75 · n={selected} · CH3 ?"
        status = "AUDIT ONLY" if audit_only else "ELIGIBLE AS ISSUED · LIVE ONLY WHEN CUTOFF FRESH"
        return _pine_safe_cell(f"{branch.get('direction','?')} {target_text}\nETA {eta_text}\nINV {inv_text}\n{provenance}\n{status}")

    for _r in _recursive_pine_rows:
        _tf = str(_r.get("timeframe") or "TF")
        _leg = _r.get("current_leg") if isinstance(_r.get("current_leg"), Mapping) else {}
        _asof = str(_r.get("timeframe_as_of") or "AS-OF UNKNOWN")
        _stale = str(_r.get("source_cutoff_status") or "UNKNOWN") != "MATCHES_GLOBAL_CUTOFF"
        _dir = str(_leg.get("direction") or "UNRESOLVED")
        _rule = _r.get("chapter3_identifier") if isinstance(_r.get("chapter3_identifier"), Mapping) else {}
        _rule_tag = str(_rule.get("rule_identifier") or "R?") + ("-" + str(_rule.get("condition_identifier")) if _rule.get("condition_identifier") else "")
        _frame_mode = str(_r.get("timeframe_source_mode") or "NATIVE_CANONICAL_FRAME")
        _partial_period = _frame_mode.startswith("FORECAST_ONLY_PARTIAL_")
        _phase = _pine_safe(f"{_dir} {_leg.get('degree_candidate','?')} · {_rule_tag}" + (" · SOURCE STALE" if _stale else "") + (" · PARTIAL PERIOD" if _partial_period else ""))
        _branch_map = _r.get("branches") if isinstance(_r.get("branches"), Mapping) else {}
        _parent_link_obj = _links_by_child.get(_tf, {})
        _parent_link_text = _pine_safe(f"{_parent_link_obj.get('parent_timeframe','ROOT')} · {_parent_link_obj.get('status','ROOT/NO PARENT LINK')}")

        for _role in ("primary", "alternate"):
            _b = _r.get(_role) if isinstance(_r.get(_role), Mapping) else None
            if not isinstance(_b, Mapping):
                continue
            _z = _b.get("target_zone") if isinstance(_b.get("target_zone"), Mapping) else {}
            _iv = _b.get("invalidation_zone") if isinstance(_b.get("invalidation_zone"), Mapping) else {}
            _eta = _b.get("eta") if isinstance(_b.get("eta"), Mapping) else {}
            _fresh = _b.get("global_cutoff_freshness") if isinstance(_b.get("global_cutoff_freshness"), Mapping) else {}
            _reach_gate = _b.get("forward_reachability_audit") if isinstance(_b.get("forward_reachability_audit"), Mapping) else {}
            _eligibility = str(_b.get("forecast_eligibility") or "").upper()
            _source_fresh = (not _stale and not bool(_fresh.get("source_is_stale")) and bool(_fresh.get("current_forecast_eligible", not _stale)))
            _forward_eligible = (_eligibility == "ELIGIBLE_PROVISIONAL") if _eligibility else (bool(_reach_gate.get("forecast_eligible", True)) and _source_fresh)
            _lo, _hi = _num(_z.get("low")), _num(_z.get("high"))
            _ilo, _ihi = _num(_iv.get("low")), _num(_iv.get("high"))
            _eta_start = _pine_time({"timestamp": _eta.get("start")}, pine_timezone) if _eta.get("start") else None
            _eta_end = _pine_time({"timestamp": _eta.get("end")}, pine_timezone) if _eta.get("end") else None
            _calendar_unverified = bool(_eta.get("start") and _eta.get("end") and _eta.get("calendar_status") not in {"PASS"})
            _fresh_text = str(_fresh.get("state") or "ETA STATUS UNKNOWN")
            _status_word = "AUDIT ONLY / STALE SOURCE" if not _source_fresh else ("AUDIT ONLY / GATE FAILED" if not _forward_eligible else ("ETA CALENDAR UNVERIFIED" if _calendar_unverified else _fresh_text))
            _color = "color.gray" if not _forward_eligible or _calendar_unverified else (_tf_colors.get(_tf, "color.silver") if _role == "primary" else "color.orange")
            _semantic_label = "NEXT MONOWAVE" if str(_b.get("branch_semantics")) == "NEXT_MONOWAVE_AFTER_ACTIVE_LEG" else "CURRENT-LEG CONTINUATION"
            _target_trace = _b.get("target_derivation_trace") if isinstance(_b.get("target_derivation_trace"), Mapping) else {}
            _target_model = str(_b.get("model") or "").upper()
            _target_sample_count = int(_b.get("selected_distribution_sample_count") or _b.get("sample_count") or 0)
            _target_ch3_matches = int(_b.get("rule_conditioned_sample_count") or _target_trace.get("matched_rule_condition_samples") or 0)
            if _b.get("generic_fallback_used") or "GENERIC" in _target_model or "GENERIC" in str(_target_trace.get("selection") or "").upper():
                _target_origin = f"GENERIC ATR/LEG-SIZE FALLBACK · CH3 MATCHED {_target_ch3_matches} · NOT CH3 PRICE RULE"
            elif "CH3" in _target_model or "RULE_CONDITIONED" in str(_target_trace.get("selection") or "").upper():
                _quality = "LOW-N" if _target_sample_count < 5 else ("LIMITED-N" if _target_sample_count < 20 else "HIST-N")
                _target_origin = f"CH3-CONDITIONED Q25–Q75 · n={_target_sample_count} {_quality} · matched={_target_ch3_matches or _target_sample_count}"
            else:
                _target_origin = f"HISTORICAL Q25–Q75 · n={_target_sample_count} · CH3 CONDITION UNVERIFIED"
            if _lo is not None and _hi is not None:
                _branch_label = _pine_safe(f"{_tf} {_role.upper()} / {_semantic_label} · {_b.get('direction','?')} · {_status_word} · {_target_origin} · AS OF {_asof}")
                _point = _b.get("target_point") if isinstance(_b.get("target_point"), Mapping) else {}
                _point_price = _num(_point.get("price"))
                _point_text = f"POINT TARGET {_point_price:,.2f} · " if _point_price is not None else "POINT TARGET N/A · "
                _price_text = _pine_safe(f"{_point_text}ZONE {_lo:,.2f}–{_hi:,.2f} · INVALIDATION {_ilo if _ilo is not None else 'NA'}–{_ihi if _ihi is not None else 'NA'} · {_target_origin}")
                _time_text = _pine_safe(f"ETA {_eta.get('start') or 'UNAVAILABLE'} → {_eta.get('end') or 'UNAVAILABLE'} · {_status_word} · calendar {_eta.get('calendar_status','UNKNOWN')}")
                if _eta_start and _eta_end and _forward_eligible and not _calendar_unverified:
                    _mtf_target_calls.append(f'if barstate.islast and showRecursiveMTFTargets and f_neowave_tf_visible("{_tf}") and f_neowave_cutoff_is_fresh() and timenow <= {_eta_end}\n    f_minor_target({_eta_start}, {_eta_end}, {_lo}, {_hi}, "{_branch_label}", "{_price_text}", "{_time_text}", {_color}, false)')
                    _expired_label = _pine_safe(f"{_tf} {_role.upper()} · HISTORICAL TARGET · CUTOFF STALE OR ETA EXPIRED · rerun with fresh OHLC · AS OF {_asof}")
                    _mtf_target_calls.append(f'if barstate.islast and showRecursiveMTFTargets and f_neowave_tf_visible("{_tf}") and (not f_neowave_cutoff_is_fresh() or timenow > {_eta_end})\n    f_minor_target_marker({_eta_end}, ({_lo} + {_hi}) / 2.0, "{_expired_label}", "{_price_text}", "{_time_text}", color.gray, true)')
                else:
                    _marker_ts = _pine_time({"timestamp": _asof}, pine_timezone) if _asof != "AS-OF UNKNOWN" else None
                    if _marker_ts:
                        _audit_label = _pine_safe(f"{_tf} {_role.upper()} · AUDIT ONLY · {_status_word} · no live target box · AS OF {_asof}")
                        _mtf_target_calls.append(f'if barstate.islast and showRecursiveMTFTargets and f_neowave_tf_visible("{_tf}")\n    f_minor_target_marker({_marker_ts}, ({_lo} + {_hi}) / 2.0, "{_audit_label}", "{_price_text}", "{_time_text}", color.gray, true)')
            if _eta_start and _eta_end and _ilo is not None and _ihi is not None and _forward_eligible and not _calendar_unverified:
                _invalid_label = _pine_safe(f"{_tf} {_role.upper()} INVALIDATION · close-confirmation boundary · AS OF {_asof}")
                _mtf_target_calls.append(f'if barstate.islast and showRecursiveMTFTargets and f_neowave_tf_visible("{_tf}") and f_neowave_cutoff_is_fresh() and timenow <= {_eta_end}\n    f_minor_level({_eta_start}, {_eta_end}, {_ilo}, "{_invalid_label} LOWER EDGE", color.red, false)')
                _mtf_target_calls.append(f'if barstate.islast and showRecursiveMTFTargets and f_neowave_tf_visible("{_tf}") and f_neowave_cutoff_is_fresh() and timenow <= {_eta_end}\n    f_minor_level({_eta_start}, {_eta_end}, {_ihi}, "{_invalid_label} UPPER EDGE", color.red, false)')

        _next_branch = _branch_map.get("NEXT_MONOWAVE") if isinstance(_branch_map.get("NEXT_MONOWAVE"), Mapping) else None
        _primary_branch = _r.get("primary") if isinstance(_r.get("primary"), Mapping) else None
        _alternate_branch = _r.get("alternate") if isinstance(_r.get("alternate"), Mapping) else None
        _mtf_table_rows.append({
            "timeframe": _tf, "phase": _phase, "parent_link": _parent_link_text,
            "asof": _pine_safe(_asof), "source_status": "AUDIT ONLY / STALE" if _stale else "SOURCE CUTOFF MATCH",
            "primary_eta_end": _pine_time({"timestamp": (((_primary_branch or {}).get("eta") or {}).get("end"))}, pine_timezone) if isinstance(_primary_branch, Mapping) and isinstance(_primary_branch.get("eta"), Mapping) and (_primary_branch.get("eta") or {}).get("end") else None,
            "alternate_eta_end": _pine_time({"timestamp": (((_alternate_branch or {}).get("eta") or {}).get("end"))}, pine_timezone) if isinstance(_alternate_branch, Mapping) and isinstance(_alternate_branch.get("eta"), Mapping) and (_alternate_branch.get("eta") or {}).get("end") else None,
            "next": _mtf_table_branch_text(_next_branch, _stale),
            "primary": _mtf_table_branch_text(_primary_branch, _stale),
            "alternate": _mtf_table_branch_text(_alternate_branch, _stale),
        })

    lines.extend(["", "// RECURSIVE MTF FORECASTS: chart timeframe filter affects drawings and compact six-row table; target zones remain provisional, not certification."])
    lines.extend(_mtf_target_calls)
    if _mtf_table_rows:
        lines += [
            f"var table nwRecursiveMTFTable = table.new(position.bottom_left, 6, 7, bgcolor=color.new(color.black, 8), frame_color=color.gray, frame_width=1, border_color=color.new(color.gray, 55), border_width=1, force_overlay=true)",
            "if barstate.islast and showRecursiveMTFTable",
            "    table.clear(nwRecursiveMTFTable, 0, 0, 5, 6)",
            '    table.cell(nwRecursiveMTFTable, 0, 0, "TF", text_color=color.white, bgcolor=color.new(color.black, 0), text_size=f_recursive_text_size())',
            '    table.cell(nwRecursiveMTFTable, 1, 0, "CURRENT LEG / CH3 / PARENT", text_color=color.white, bgcolor=color.new(color.black, 0), text_size=f_recursive_text_size())',
            '    table.cell(nwRecursiveMTFTable, 2, 0, "NEXT MONOWAVE", text_color=color.white, bgcolor=color.new(color.black, 0), text_size=f_recursive_text_size())',
            '    table.cell(nwRecursiveMTFTable, 3, 0, "PRIMARY · TARGET / ETA / INV", text_color=color.white, bgcolor=color.new(color.black, 0), text_size=f_recursive_text_size())',
            '    table.cell(nwRecursiveMTFTable, 4, 0, "ALTERNATE · TARGET / ETA / INV", text_color=color.white, bgcolor=color.new(color.black, 0), text_size=f_recursive_text_size())',
            '    table.cell(nwRecursiveMTFTable, 5, 0, "SOURCE / AS-OF", text_color=color.white, bgcolor=color.new(color.black, 0), text_size=f_recursive_text_size())',
            "    int nwRecursiveRow = 1",
        ]
        for _row in _mtf_table_rows:
            _tf = _row["timeframe"]
            _leg_text = _row["phase"] + "\nPARENT " + _row["parent_link"]
            _row_status_color = "color.orange" if "STALE" in _row["source_status"] else "color.silver"
            _tf_color = _tf_colors.get(_tf, "color.white")
            _source_expr = f'"{_pine_safe(_row["source_status"] + " · " + _row["asof"])}"'
            _source_expr += ' + (f_neowave_cutoff_is_fresh() ? " · CUTOFF FRESH" : " · CUTOFF STALE — RERUN")'
            _source_expr += (f' + (timenow <= {_row["primary_eta_end"]} ? " · P ETA LIVE" : " · P ETA EXPIRED")' if _row.get("primary_eta_end") else ' + " · P ETA N/A"')
            _source_expr += (f' + (timenow <= {_row["alternate_eta_end"]} ? " · A ETA LIVE" : " · A ETA EXPIRED")' if _row.get("alternate_eta_end") else ' + " · A ETA N/A"')
            lines += [
                f'    if f_neowave_tf_visible("{_tf}")',
                f'        table.cell(nwRecursiveMTFTable, 0, nwRecursiveRow, "{_pine_safe(_tf)}", text_color={_tf_color}, bgcolor=color.new(color.black, 12), text_size=f_recursive_text_size())',
                f'        table.cell(nwRecursiveMTFTable, 1, nwRecursiveRow, "{_pine_safe_cell(_leg_text)}", text_color=color.aqua, text_size=f_recursive_text_size())',
                f'        table.cell(nwRecursiveMTFTable, 2, nwRecursiveRow, "{_row["next"]}", text_color=color.aqua, text_size=f_recursive_text_size())',
                f'        table.cell(nwRecursiveMTFTable, 3, nwRecursiveRow, "{_row["primary"]}", text_color=color.white, text_size=f_recursive_text_size())',
                f'        table.cell(nwRecursiveMTFTable, 4, nwRecursiveRow, "{_row["alternate"]}", text_color=color.orange, text_size=f_recursive_text_size())',
                f'        table.cell(nwRecursiveMTFTable, 5, nwRecursiveRow, {_source_expr}, text_color={_row_status_color}, text_size=f_recursive_text_size())',
                "        nwRecursiveRow := nwRecursiveRow + 1",
            ]
        lines += ["else if barstate.islast and not showRecursiveMTFTable", "    table.clear(nwRecursiveMTFTable, 0, 0, 5, 6)"]

    # Embed exact candidate-payload identity in the Pine artifact so the render
    # manifest can prove which report payload it used.
    if isinstance(_minor_payload, Mapping):
        _payload_id = str(_minor_payload.get("payload_sha256") or "UNAVAILABLE")
        lines.insert(4, f"// MINOR_CANDIDATE_PAYLOAD_SHA256: {_payload_id}")
        lines.insert(5, f"// MINOR_CANDIDATE_GENERATOR: {_pine_safe(str(_minor_payload.get('engine') or 'UNKNOWN'))}")
    return "\n".join(lines) + "\n"


def _pine_if_scope_audit(pine: str, max_direct_statements: int = 24) -> dict[str, Any]:
    """Linear-time static guard against oversized generated Pine if scopes.

    This is deliberately not a TradingView compiler. It checks indentation-based
    direct children and verifies that generated minor-wave draw calls have their
    own independent guards. A stack keeps the audit O(lines), including large MTF
    payloads, instead of rescanning the whole suffix for every `if` statement.
    """
    lines = pine.splitlines()
    maximum = 0
    max_line = None
    scope_count = 0
    stack: list[dict[str, int]] = []
    def close_scope(scope: dict[str, int]) -> None:
        nonlocal maximum, max_line
        if scope["direct"] > maximum:
            maximum = scope["direct"]
            max_line = scope["line"]
    for index, line in enumerate(lines):
        stripped = line.lstrip()
        if not stripped or stripped.startswith("//"):
            continue
        indent = len(line) - len(stripped)
        while stack and indent <= stack[-1]["indent"]:
            close_scope(stack.pop())
        # A direct child is one indentation level deeper than the active scope.
        if stack and indent == stack[-1]["indent"] + 4:
            stack[-1]["direct"] += 1
        if stripped.startswith("if "):
            scope_count += 1
            stack.append({"indent": indent, "direct": 0, "line": index + 1})
    while stack:
        close_scope(stack.pop())

    marker = "// PROBABILISTIC MICRO-LEG CANDIDATES:"
    shared_marker = "// SHARED CURRENT-MICRO BRANCH GEOMETRY"
    registry_start = pine.find(marker)
    shared_start = pine.find(shared_marker, registry_start + len(marker)) if registry_start >= 0 else -1
    registry_section = pine[registry_start:shared_start if shared_start >= 0 else None] if registry_start >= 0 else ""
    has_mega_candidate_parent = bool(re.search(r'if barstate\.islast and (?:minorCandidateMode|selectedMinorCandidate|selectedScenario)[^\n]*\n\s+// Candidate MINOR', registry_section))
    candidate_wave_calls = sum(1 for line in lines if re.match(r"^\s{4}f_minor_draw\(.*\"MINOR ", line))
    # Every candidate draw call is emitted at column 5 after an independent,
    # column-1 if guard; the helper definition itself is not counted.
    independent_guards = 0
    for index, line in enumerate(lines):
        if not re.match(r"^\s{4}f_minor_draw\(.*\"MINOR ", line):
            continue
        previous = index - 1
        while previous >= 0 and (not lines[previous].strip() or lines[previous].lstrip().startswith("//")):
            previous -= 1
        if previous >= 0 and lines[previous].startswith("if barstate.islast and ("):
            independent_guards += 1
    passed = maximum <= max_direct_statements and not has_mega_candidate_parent and candidate_wave_calls == independent_guards
    return {
        "status": "PASS" if passed else "FAIL",
        "audit_type": "STATIC_GENERATED_PINE_SCOPE_HEURISTIC_NOT_NATIVE_COMPILER",
        "if_scope_count": scope_count,
        "maximum_direct_statements_in_if_scope": maximum,
        "maximum_scope_source_line": max_line,
        "maximum_allowed_direct_statements": max_direct_statements,
        "candidate_wave_draw_calls": candidate_wave_calls,
        "candidate_wave_draw_calls_with_independent_guards": independent_guards,
        "candidate_registry_wrapped_in_single_mode_if": has_mega_candidate_parent,
        "ce10205_regression_contract": "NO_MEGA_IF; SMALL_INDEPENDENT_DRAW_GUARDS; MAX_DIRECT_SCOPE_COUNT_ENFORCED",
    }


def emit_runtime_outputs(lock: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    compact = build_chatgpt_compact(lock)
    report = build_detailed_report(lock)
    ch9_report_evidence = _chapter9_evidence_from_lock(lock)
    ch9_rule_report_payload = _chapter9_rule_level_report_payload(ch9_report_evidence)
    ch9_rule_report_json = json.dumps(ch9_rule_report_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    # TradingView can reject a validly-scoped script when the total main body is
    # too large (CE10295). Emit four independently compilable overlays from
    # filtered copies of the same canonical lock. Candidate audit data is size-balanced
    # across two opt-in audit scripts so one huge audit script cannot recreate CE10295.
    import copy
    def _pine_variant(*, keep_scenarios: bool, keep_minor: bool, keep_mfe: bool, candidate_part: int = 0) -> dict:
        variant = copy.deepcopy(dict(lock))
        if not keep_scenarios:
            variant["scenario_registry"] = []
            variant["scenarios"] = []
        if not keep_minor:
            sw = variant.get("subwave_analysis")
            if isinstance(sw, dict):
                sw.pop("current_leg_structural_candidates", None)
                sw.pop("next_monowave_forecasts", None)
        elif candidate_part in (1, 2, 3):
            sw = variant.get("subwave_analysis")
            minor_payload = sw.get("current_leg_structural_candidates") if isinstance(sw, dict) else None
            if isinstance(minor_payload, dict):
                all_candidates = [x for x in (minor_payload.get("candidates") or []) if isinstance(x, dict)]
                surfaced, remainder, fallback = _minor_candidate_display_policy(all_candidates)
                if candidate_part == 1:
                    selected = surfaced
                else:
                    # Balance serialized candidate payload size, not just counts:
                    # nested-child audits vary greatly in generated Pine source size.
                    bins: list[list[dict[str, Any]]] = [[], []]
                    bin_sizes = [0, 0]
                    for row in sorted(remainder, key=lambda x: len(json.dumps(x, ensure_ascii=False, sort_keys=True)), reverse=True):
                        row_size = len(json.dumps(row, ensure_ascii=False, sort_keys=True))
                        target_bin = 0 if bin_sizes[0] <= bin_sizes[1] else 1
                        bins[target_bin].append(row)
                        bin_sizes[target_bin] += row_size
                    selected = bins[candidate_part - 2]
                minor_payload["candidates"] = sorted(selected, key=_minor_candidate_sort_key)
                minor_payload["pine_candidate_selector_mode"] = "SHORTLIST" if candidate_part == 1 else "AUDIT_REMAINDER"
                minor_payload["pine_candidate_display_fallback"] = bool(fallback)
                minor_payload["pine_candidate_policy_threshold_pct"] = MINOR_CANDIDATE_WEIGHT_THRESHOLD_PCT
                minor_payload["pine_candidate_partition"] = ("DISPLAY_SHORTLIST" if candidate_part == 1 else f"LOW_WEIGHT_AND_REJECTED_AUDIT_REMAINDER_PART_{candidate_part - 1}")
                if candidate_part in (2, 3):
                    # Shared current-micro forecast belongs on the main shortlist overlay once.
                    minor_payload.pop("shared_micro_forecast", None)
        if not keep_mfe:
            variant.pop("mfe_15m", None)
            variant.pop("mfe_mtf", None)
        return variant
    pine_variants = {
        # Main surface contains only the weight-ranked shortlist.
        "TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine": build_pine_v6(_pine_variant(keep_scenarios=False, keep_minor=True, keep_mfe=False, candidate_part=1)),
        # The heavier audit remainder is split into two size-balanced, opt-in overlays.
        "TRADINGVIEW_NEOWAVE_MINOR_CORRECTIVE_CANDIDATES_PART2_V6.pine": build_pine_v6(_pine_variant(keep_scenarios=False, keep_minor=True, keep_mfe=False, candidate_part=2)),
        "TRADINGVIEW_NEOWAVE_MINOR_CORRECTIVE_CANDIDATES_PART3_V6.pine": build_pine_v6(_pine_variant(keep_scenarios=False, keep_minor=True, keep_mfe=False, candidate_part=3)),
        # Structural scenarios and MFE projections share a script; candidate rendering is isolated.
        "TRADINGVIEW_NEOWAVE_STRUCTURAL_MFE_MTF_V6.pine": build_pine_v6(_pine_variant(keep_scenarios=True, keep_minor=False, keep_mfe=True)),
        # Small copy-ready target overlay: exact MFE micro pivots, target/invalidation
        # zones, scenario nomenclature and estimate windows without the structural registry.
        "TRADINGVIEW_NEOWAVE_FORECAST_TARGETS_V6.pine": build_pine_v6({
            **_pine_variant(keep_scenarios=False, keep_minor=False, keep_mfe=True),
            "subwave_analysis": {},
            "pine_indicator_title": f"$NEOWAVE {str((lock.get('instrument') or {}).get('symbol') or 'NEOWAVE')} — Forecast Targets + Time v6",
        }),
    }
    # The candidate integrity audit sees all three candidate overlays together; each
    # remains an independent Pine script and must compile on its own in TradingView.
    pine = "\n".join(pine_variants[name] for name in (
        "TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine",
        "TRADINGVIEW_NEOWAVE_MINOR_CORRECTIVE_CANDIDATES_PART2_V6.pine",
        "TRADINGVIEW_NEOWAVE_MINOR_CORRECTIVE_CANDIDATES_PART3_V6.pine",
    ))
    compact_path = output_dir / "CHATGPT_SCENARIO_MIN.json"
    report_path = output_dir / "LOCAL_NEOWAVE_DETAILED_REPORT.md"
    pine_path = output_dir / "TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine"
    manifest_path = output_dir / "NEOWAVE_PINE_RENDER_MANIFEST.json"
    ch9_rule_report_path = output_dir / "CH9_RULE_LEVEL_REPORT.json"
    compact_path.write_text(compact + "\n", encoding="utf-8")
    report_path.write_text(report, encoding="utf-8")
    ch9_rule_report_path.write_text(ch9_rule_report_json, encoding="utf-8")
    for _name, _source in pine_variants.items():
        (output_dir / _name).write_text(_source, encoding="utf-8")

    subwave = lock.get("subwave_analysis") if isinstance(lock.get("subwave_analysis"), Mapping) else {}
    minor = subwave.get("current_leg_structural_candidates") if isinstance(subwave.get("current_leg_structural_candidates"), Mapping) else {}
    candidates = [x for x in (minor.get("candidates") or []) if isinstance(x, Mapping)]
    candidate_ids = [str(x.get("candidate_id") or "") for x in candidates if x.get("candidate_id")]
    nested_candidate_entries = [entry for c in candidates for entry in _flatten_nested_hypothesis_tree(c)]
    nested_candidates = [entry["candidate"] for entry in nested_candidate_entries]
    nested_candidate_ids = [str(x.get("candidate_id") or "") for x in nested_candidates if x.get("candidate_id")]
    rendered_ids = [cid for cid in candidate_ids if cid in pine]
    missing_ids = [cid for cid in candidate_ids if cid not in pine]
    expected_wave_segments = 0
    candidate_geometry_signatures: set[tuple[Any, ...]] = set()
    for candidate in candidates:
        for wave in (candidate.get("waves") or []):
            if not isinstance(wave, Mapping):
                continue
            a, b = wave.get("start") or {}, wave.get("end") or {}
            if _num(a.get("price")) is not None and _num(b.get("price")) is not None and _pine_time(a, _pine_timezone(lock)) and _pine_time(b, _pine_timezone(lock)):
                expected_wave_segments += 1
                candidate_geometry_signatures.add((_pine_time(a, _pine_timezone(lock)), round(float(_num(a.get("price"))), 4),
                                                   _pine_time(b, _pine_timezone(lock)), round(float(_num(b.get("price"))), 4)))
    rendered_wave_segments = sum(1 for line in pine.splitlines() if "f_minor_draw(" in line and '"MINOR ' in line)
    expected_terminal_targets = 0
    for candidate in candidates:
        micro = candidate.get("micro_leg_forecast") if isinstance(candidate.get("micro_leg_forecast"), Mapping) else {}
        projection = micro.get("candidate_completion_projection") if isinstance(micro.get("candidate_completion_projection"), Mapping) else {}
        target = projection.get("target") if isinstance(projection.get("target"), Mapping) else None
        window = projection.get("time_window") if isinstance(projection.get("time_window"), Mapping) else {}
        if target:
            expected_terminal_targets += 1
    rendered_terminal_targets = sum(1 for line in pine.splitlines() if ("f_minor_target(" in line or "f_minor_target_marker(" in line) and ("TERMINAL ENVELOPE" in line or "NOT A LIVE FORWARD TARGET" in line))
    # Audit the dedicated forecast overlay separately. A supported target must be
    # drawn with its name/price/time, or a safe explicit-withheld marker must appear;
    # a consistency failure may never leak a numerical target into the chart.
    mfe_expected_target_annotations = 0
    mfe_mtf_audit = lock.get("mfe_mtf") if isinstance(lock.get("mfe_mtf"), Mapping) else {}
    mfe_timeframes_audit = mfe_mtf_audit.get("timeframes") if isinstance(mfe_mtf_audit.get("timeframes"), Mapping) else {}
    for _tf, _tf_data in mfe_timeframes_audit.items():
        if not isinstance(_tf_data, Mapping):
            continue
        _resolution = _tf_data.get("scenario_resolution") if isinstance(_tf_data.get("scenario_resolution"), Mapping) else {}
        _roles = _resolution.get("roles") if isinstance(_resolution.get("roles"), Mapping) else {}
        for _role, _branch in _roles.items():
            if not isinstance(_branch, Mapping):
                continue
            _ca = _branch.get("consistency_audit") if isinstance(_branch.get("consistency_audit"), Mapping) else {}
            _consistent = str(_ca.get("status") or "NOT_RECORDED").upper() == "PASS"
            _target = _branch.get("target") if isinstance(_branch.get("target"), Mapping) else None
            _tw = _branch.get("time_window") if isinstance(_branch.get("time_window"), Mapping) else {}
            _points = _branch.get("micro_wave_points") if isinstance(_branch.get("micro_wave_points"), list) else []
            _lastpoint = _points[-1] if _points and isinstance(_points[-1], Mapping) else {}
            _lastpoint_renderable = bool(_pine_time(_lastpoint, _pine_timezone(lock)) and _num(_lastpoint.get("price")) is not None)
            _time_renderable = bool(_tw.get("start") and _tw.get("end") and _pine_time({"timestamp": _tw.get("start")}, _pine_timezone(lock)) and _pine_time({"timestamp": _tw.get("end")}, _pine_timezone(lock)))
            _target_renderable = bool(_target and _num(_target.get("low")) is not None and _num(_target.get("high")) is not None)
            if (_consistent and _target_renderable and (_time_renderable or _lastpoint_renderable)) or (not _consistent and _lastpoint_renderable):
                mfe_expected_target_annotations += 1
    _forecast_target_pine = pine_variants["TRADINGVIEW_NEOWAVE_FORECAST_TARGETS_V6.pine"]
    rendered_mfe_target_annotations = sum(1 for line in _forecast_target_pine.splitlines() if ("f_mfe_zone(" in line or "f_mfe_marker(" in line) and not line.lstrip().startswith(("f_mfe_zone(t1", "f_mfe_marker(ts")) and "TARGET" in line.upper() and "INVALIDATION" not in line.upper() and "ETA EXPIRED" not in line.upper())
    shared = minor.get("shared_micro_forecast") if isinstance(minor.get("shared_micro_forecast"), Mapping) else {}
    _shared_branch_rows = [b for b in (shared.get("branches") or []) if isinstance(b, Mapping)]
    _shared_direction_conflicts = [b for b in _shared_branch_rows if _target_direction_gate(shared.get("current_price_at_cutoff"), b.get("direction"), b.get("target")).get("status") == "FAIL"]
    expected_shared_branches = sum(1 for b in _shared_branch_rows if isinstance(b.get("target"), Mapping) and (b.get("time_window") or {}).get("start") and (b.get("time_window") or {}).get("end") and b not in _shared_direction_conflicts)
    _primary_minor_pine = pine_variants["TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine"]
    rendered_shared_branches = sum(1 for line in _primary_minor_pine.splitlines() if "f_minor_target(" in line and '"SHARED MICRO ' in line)
    _source_rejected_candidate_eta_objects = sum(1 for c in candidates if str(((c.get("adjudication") or {}).get("status") if isinstance(c.get("adjudication"), Mapping) else "")).upper() == "REJECTED_GEOMETRY" and isinstance((((c.get("micro_leg_forecast") or {}).get("candidate_completion_projection") or {}).get("time_window")), Mapping) and bool((((c.get("micro_leg_forecast") or {}).get("candidate_completion_projection") or {}).get("time_window") or {}).get("start")))
    _rendered_rejected_candidate_eta_leaks = sum(1 for line in pine.splitlines() if "AUDIT ONLY NON-ACTIONABLE" in line and "ESTIMATED WINDOW" in line)
    payload_sha = str(minor.get("payload_sha256") or "UNAVAILABLE")
    pine_sha = hashlib.sha256(pine_variants["TRADINGVIEW_NEOWAVE_SCENARIOS_V6.pine"].encode("utf-8")).hexdigest()
    pine_if_scope_audit = _pine_if_scope_audit(pine)
    report_sha = hashlib.sha256(report.encode("utf-8")).hexdigest()
    compact_sha = hashlib.sha256((compact + "\n").encode("utf-8")).hexdigest()
    nested_ids_missing_from_pine = [nid for nid in nested_candidate_ids if f"NESTED CHILD {nid}" not in pine]
    expected_nested_segments = 0
    for nested_candidate in nested_candidates:
        for wave in (nested_candidate.get("waves") or []):
            if not isinstance(wave, Mapping):
                continue
            a, b = wave.get("start") or {}, wave.get("end") or {}
            if _num(a.get("price")) is not None and _num(b.get("price")) is not None and _pine_time(a, _pine_timezone(lock)) and _pine_time(b, _pine_timezone(lock)):
                expected_nested_segments += 1
    rendered_nested_segments = sum(1 for line in pine.splitlines() if "f_nested_minor_draw(" in line and not line.lstrip().startswith("f_nested_minor_draw(t1, p1"))
    counts_match = (not missing_ids and not nested_ids_missing_from_pine and expected_wave_segments == rendered_wave_segments and
                    expected_nested_segments == rendered_nested_segments and
                    expected_terminal_targets == rendered_terminal_targets and expected_shared_branches == rendered_shared_branches and
                    mfe_expected_target_annotations == rendered_mfe_target_annotations and
                    _rendered_rejected_candidate_eta_leaks == 0 and
                    len(_shared_direction_conflicts) == sum(1 for line in _primary_minor_pine.splitlines() if "BLOCKED_TARGET_DIRECTION_CONFLICT" in line) and
                    pine_if_scope_audit["status"] == "PASS")
    payload_marker = f"MINOR_CANDIDATE_PAYLOAD_SHA256: {payload_sha}"
    pine_payload_match = payload_sha != "UNAVAILABLE" and payload_marker in pine
    report_payload_match = payload_sha != "UNAVAILABLE" and payload_marker in report
    # A blocked/zero-candidate registry is still an auditable payload. Its report and
    # Pine hash markers must match just as they do for non-empty candidate sets.
    cross_artifact_payload_match = pine_payload_match and report_payload_match
    _integrity_gate_rows: list[dict[str, Any]] = []
    def _collect_integrity_gates(node: Any, *, path: str = "root") -> None:
        if isinstance(node, Mapping):
            gate = node.get("forecast_integrity_gate")
            if isinstance(gate, Mapping) and gate.get("gate") in {"PASS", "BLOCKED"}:
                _integrity_gate_rows.append({"path": path, "forecast_id": gate.get("forecast_id"),
                                             "gate": gate.get("gate"),
                                             "target_emission_allowed": gate.get("target") is not None,
                                             "eta_emission_allowed": gate.get("eta") is not None,
                                             "withheld_annotation": gate.get("withheld_annotation"),
                                             "issues": list(gate.get("issues") or [])})
            for key, value in node.items():
                if isinstance(value, (Mapping, list)):
                    _collect_integrity_gates(value, path=f"{path}.{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                if isinstance(value, (Mapping, list)):
                    _collect_integrity_gates(value, path=f"{path}[{index}]")
    _collect_integrity_gates(lock)
    _integrity_gate_counts = {status: sum(1 for row in _integrity_gate_rows if row["gate"] == status) for status in ("PASS", "BLOCKED")}
    render_manifest = {
        "schema": "NEOWAVE-PINE-RENDER-INTEGRITY-1.2",
        "runtime_output_version": OUTPUT_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "instrument": dict(lock.get("instrument") or {}),
        "analysis_cutoff": lock.get("analysis_cutoff"),
        "minor_candidate_payload_sha256": payload_sha,
        "minor_candidate_source_gate": {
            "status": str(minor.get("status") or "UNKNOWN"),
            "source_timeframe": str(minor.get("candidate_source_timeframe") or minor.get("source_timeframe") or "UNAVAILABLE"),
            "parent_timeframe": str(minor.get("parent_timeframe") or "UNRESOLVED"),
            "historical_only": bool(minor.get("historical_only")),
            "candidate_generation_attempted": bool((minor.get("candidate_generation") or {}).get("generation_attempted", (minor.get("source_trace_audit") or {}).get("generation_attempted", False))),
            "connected_swing_count_evaluated": bool(minor.get("connected_swing_count_evaluated", (minor.get("source_trace_audit") or {}).get("connected_swing_count_evaluated", False))),
            "connected_swing_count": minor.get("connected_swing_count"),
            "candidate_count": len(candidates),
            "current_target_invalidation_eta": "WITHHELD_STALE_15M_SOURCE" if bool(minor.get("historical_only")) else "ELIGIBILITY_DEPENDENT",
        },
        "pine_file": pine_path.name,
        "pine_sha256": pine_sha,
        "pine_scripts": {name: {"sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(), "characters": len(source), "lines": len(source.splitlines()), "scope_audit": _pine_if_scope_audit(source)} for name, source in pine_variants.items()},
        "copy_ready_forecast_target_overlay": "TRADINGVIEW_NEOWAVE_FORECAST_TARGETS_V6.pine; MFE TARGET/INVALIDATION ZONES WITH SCENARIO NOMENCLATURE AND ESTIMATED WINDOW; ETA-WITHHELD MARKERS WHEN SAFE; LABEL SIZE SELECTOR; NO STRUCTURAL MUTATION",
        "pine_split_reason": "CE10295_MAIN_BODY_TOO_LONG; FIVE_INDEPENDENT_OVERLAYS; THREE_CANDIDATE_SCRIPTS_PLUS_STRUCTURAL_MFE_AND_DEDICATED_TARGET_TIME_OVERLAY; AUDIT_REMAINDER_SIZE_BALANCED_ACROSS_TWO_OPT_IN_FILES; NO_CANDIDATE_TRUNCATION",
        "mfe_forecast_target_render_audit": {"expected_target_or_withheld_annotations": mfe_expected_target_annotations, "rendered_target_or_withheld_annotations": rendered_mfe_target_annotations, "status": "PASS" if mfe_expected_target_annotations == rendered_mfe_target_annotations else "FAIL", "includes_nomenclature_price_and_time_or_explicit_withheld_reason": True},
        "native_tradingview_compilation": {"status": "NOT_PERFORMED_IN_LOCAL_ENVIRONMENT", "reason": "TradingView's Pine compiler is not available in this runtime; static checks do not constitute native compilation."},
        "pine_if_scope_audit": pine_if_scope_audit,
        "scenario_candidate_visibility": {
            "scenarios_panel": "WEIGHT_RANKED_SHORTLIST_WITH_FULL_AUDIT_REMAINDER",
            "mfe_panels": ["15M", "1H", "3H", "1D"],
            "mfe_family_leaders": "VISIBLE_IN_EACH_ACTIVE_TIMEFRAME",
            "mfe_1d_full_registry": "COLLAPSED_BY_DEFAULT",
            "mfe_role_probability_denominator_includes_minor_weights": False,
        },
        "pine_embeds_same_payload_sha256": pine_payload_match,
        "report_embeds_same_payload_sha256": report_payload_match,
        "report_and_pine_payload_identity_match": cross_artifact_payload_match,
        "report_file": report_path.name,
        "report_sha256": report_sha,
        "chapter9_rule_level_report": {
            "schema": ch9_rule_report_payload.get("schema"),
            "file": ch9_rule_report_path.name,
            "sha256": hashlib.sha256(ch9_rule_report_path.read_bytes()).hexdigest(),
            "report_status": ch9_rule_report_payload.get("report_status"),
            "expected_rule_count": ch9_rule_report_payload.get("expected_rule_count"),
            "reported_rule_row_count": ch9_rule_report_payload.get("reported_rule_row_count"),
            "missing_rule_row_count": ch9_rule_report_payload.get("missing_rule_row_count"),
            "duplicate_rule_row_count": ch9_rule_report_payload.get("duplicate_rule_row_count"),
            "no_synthetic_rule_rows": ch9_rule_report_payload.get("no_synthetic_rule_rows"),
        },
        "compact_file": compact_path.name,
        "compact_sha256": compact_sha,
        "candidate_ids_expected": candidate_ids,
        "candidate_ids_rendered": rendered_ids,
        "candidate_ids_missing_from_pine": missing_ids,
        "expected_candidate_count": len(candidate_ids),
        "nested_hypothesis_count": len(nested_candidate_ids),
        "nested_hypothesis_ids_in_report": nested_candidate_ids,
        "nested_hypothesis_ids_embedded_in_pine": [nid for nid in nested_candidate_ids if f"NESTED CHILD {nid}" in pine],
        "nested_hypothesis_ids_missing_from_pine": nested_ids_missing_from_pine,
        "nested_hypotheses_intentionally_not_plotted_in_pine": False,
        "nested_hypotheses_available_in_pine": True,
        "nested_pine_render_modes": ["OFF", "TOP RANKED PARENT", "BEST PER FAMILY PARENTS", "ALL GENERATED"],
        "nested_pine_default_mode": "OFF",
        "nested_pine_object_limit_policy": "RUNTIME_CAP_100_DEFAULT; USER_ADJUSTABLE_0_TO_200; DRAWN_AND_SUPPRESSED_SEGMENT_COUNTS_SHOWN_ON_CHART; NO_SILENT_TRUNCATION",
        "expected_nested_candidate_count": len(nested_candidate_ids),
        "expected_nested_wave_path_segments": expected_nested_segments,
        "nested_wave_draw_calls_embedded": rendered_nested_segments,
        "rendered_candidate_id_count": len(rendered_ids),
        "expected_candidate_wave_path_segments": expected_wave_segments,
        "rendered_candidate_wave_path_segments": rendered_wave_segments,
        "unique_candidate_geometry_segments": len(candidate_geometry_signatures),
        "candidate_geometry_overlap_draw_requests": max(0, expected_wave_segments - len(candidate_geometry_signatures)),
        "runtime_unique_segment_count_source": "PINE_ARRAY_SIZE_NW_MINOR_SEGMENT_KEYS_EXPOSED_IN_DIAGNOSTICS_PANEL",
        "expected_candidate_terminal_target_envelopes": expected_terminal_targets,
        "rendered_candidate_terminal_target_envelopes": rendered_terminal_targets,
        "expected_shared_micro_branch_targets": expected_shared_branches,
        "rendered_shared_micro_branch_targets": rendered_shared_branches,
        "shared_target_direction_conflict_count": len(_shared_direction_conflicts),
        "shared_target_direction_conflicts": [{"role": b.get("role"), "direction": b.get("direction"), "gate": _target_direction_gate(shared.get("current_price_at_cutoff"), b.get("direction"), b.get("target"))} for b in _shared_direction_conflicts],
        "source_rejected_candidate_eta_objects_with_time_window": _source_rejected_candidate_eta_objects,
        "rendered_rejected_candidate_forward_eta_leak_count": _rendered_rejected_candidate_eta_leaks,
        "forecast_integrity_policy": "FINAL_MFE_EMISSION_GATE_REQUIRES_EXPLICIT_INTENT_DIRECTION_CANONICAL_ANCHOR_HASH_TARGET_INVALIDATION_AND_INGEST_MANIFEST_LATEST_BAR; MISSING_PROVENANCE_OR_GATE_INPUTS_FAIL_CLOSED; GEOMETRY_REJECTED_CANDIDATE_TARGETS_AUDIT_ONLY_WITH_ETA_WITHHELD; DIRECTION_CONFLICT_TARGETS_NOT_RENDERED",
        "forecast_integrity_gate_rows": _integrity_gate_rows,
        "forecast_integrity_gate_status_counts": _integrity_gate_counts,
        "forecast_integrity_gate_status": ("PASS" if _integrity_gate_rows and _integrity_gate_counts["BLOCKED"] == 0 else "PASS_WITH_BLOCKED_ROWS" if _integrity_gate_rows and _integrity_gate_counts["PASS"] > 0 else "BLOCKED_MISSING_OR_BLOCKED_FORECAST_PROVENANCE" if _integrity_gate_rows else "NOT_PRESENT_NO_MFE_GATE_RECORDS"),
        "candidate_family_counts": {family: sum(1 for c in candidates if str(c.get("pattern_family") or "UNKNOWN") == family) for family in ("ZIGZAG", "FLAT", "DOUBLE_CORRECTION", "TRIPLE_CORRECTION", "TRIANGLE", "DIAMETRIC", "SYMMETRICAL", "UNKNOWN")},
        "candidate_geometry_status_counts": {
            "preliminary_pass_or_skeleton": sum(1 for c in candidates if str(((c.get("geometry_audit") or {}).get("status") if isinstance(c.get("geometry_audit"), Mapping) else "")).upper() in {"PASS", "PASS_SKELETON_ONLY"}),
            "underdetermined": sum(1 for c in candidates if "UNDERDETERMINED" in str(((c.get("adjudication") or {}).get("status") if isinstance(c.get("adjudication"), Mapping) else "")).upper()),
            "rejected_geometry": sum(1 for c in candidates if str(((c.get("adjudication") or {}).get("status") if isinstance(c.get("adjudication"), Mapping) else "")).upper() == "REJECTED_GEOMETRY"),
        },
        "cutoff_policy": "LATEST_COMPLETED_CANONICAL_CANDLE_END; SINGLE_IMMUTABLE_CUTOFF_RESOLVED_BEFORE_SDE_CSEA_MFE; NO_RELEASE_DATE_CAP; EXPLICIT_CUTOFF_BEYOND_AVAILABLE_DATA_FAILS_CLOSED; STALE_INPUTS_FLAGGED",
        "minor_candidate_source_timeframe": str(minor.get("candidate_source_timeframe") or minor.get("source_timeframe") or "UNAVAILABLE") if isinstance(minor, Mapping) else "UNAVAILABLE",
        "minor_candidate_parent_timeframe": str(minor.get("parent_timeframe") or "UNRESOLVED") if isinstance(minor, Mapping) else "UNRESOLVED",
        "minor_candidate_source_policy": str(minor.get("candidate_source_policy") or "UNRECORDED") if isinstance(minor, Mapping) else "UNRECORDED",
        "minor_candidate_source_data_freshness": dict(minor.get("source_data_freshness") or {}) if isinstance(minor, Mapping) and isinstance(minor.get("source_data_freshness"), Mapping) else {},
        "minor_candidate_source_trace_audit": dict(minor.get("source_trace_audit") or {}) if isinstance(minor, Mapping) and isinstance(minor.get("source_trace_audit"), Mapping) else {},
        "minor_candidate_endpoint_semantics": str(minor.get("developing_endpoint_semantics") or "OBSERVED_INTRABAR_CURRENT_EXTREME_CANDIDATE; NOT_EQUIVALENT_TO_BAR_CLOSE") if isinstance(minor, Mapping) else "UNAVAILABLE",
        "close_side_endpoint_reconciliation": str(minor.get("close_side_endpoint_reconciliation") or "SEPARATE_MFE_CLOSE_SIDE_GATE; NOT_COMPARED_HERE") if isinstance(minor, Mapping) else "UNAVAILABLE",
        "visual_geometry_deduplication": "EXACT_START_TIME_PRICE_END_TIME_PRICE_SEGMENTS_DRAWN_ONCE; LABEL_SHOWS_SHARED_GEOMETRY_COUNT; CANDIDATE_IDS_RETAINED_IN_PINE_COMMENTS_AND_REPORT",
        "minor_candidate_display_policy": {"weight_basis": "RETAINED_SET_RELATIVE_WEIGHT_UNCALIBRATED", "threshold_pct_strictly_greater_than": MINOR_CANDIDATE_WEIGHT_THRESHOLD_PCT, "fallback": "TOP_THREE_NON_REJECTED_OR_TOP_THREE_AUDIT_ONLY_IF_ALL_REJECTED", "shortlist_candidate_ids": [str(x.get("candidate_id") or "") for x in _minor_candidate_display_policy(candidates)[0]], "audit_remainder_candidate_ids": [str(x.get("candidate_id") or "") for x in _minor_candidate_display_policy(candidates)[1]], "full_candidate_registry_preserved": True},
        "diagnostics_panel": "RETAINED_IDS_PASS_UNDERDETERMINED_REJECTED_UNIQUE_TOP_LEVEL_SEGMENTS_NESTED_HYPOTHESIS_COUNT_MODE_DRAWN_SUPPRESSED_CHART_SOURCE_TIMEFRAME_AND_VISIBLE_VIEWPORT_OVERLAP_WITH_CANDIDATE_TIMELINE",
        "chart_visible_viewport_diagnostic": "CHART_LEFT_VISIBLE_BAR_OPEN_AND_RIGHT_VISIBLE_BAR_CLOSE_COMPARE_AGAINST_EARLIEST_AND_LATEST_CANDIDATE_ENDPOINTS; RIGHT_CLOSE_DERIVED_USING_TA_VALUEWHEN; VIEW_BEFORE_OR_AFTER_CANDIDATES_EXPLICIT; DOES_NOT_ASSUME_LOADED_DATA_END_EQUALS_VISIBLE_WINDOW",
        "render_integrity_status": "PASS" if counts_match and cross_artifact_payload_match else "FAIL",
        "integrity_policy": "REPORT_AND_PINE_MUST_SHARE_MINOR_PAYLOAD_HASH_FOR_NONEMPTY_AND_BLOCKED_ZERO-CANDIDATE_REGISTRIES; ALL_TOP_LEVEL_AND_NESTED_CANDIDATE_IDS_AND_DRAW_CALL_COUNTS_ARE_AUDITED; SOURCE_TIMEFRAME_AND_PARENT_TIMEFRAME_ARE_DISTINCT; NO_HIGHER_TIMEFRAME_SUBSTITUTION; RUNTIME_MODE/CAP DISCLOSED; NO_SILENT_RENDER_TRUNCATION",
        "structural_mutation_allowed": False,
        "certification_effect": "NONE",
        "level_lock_effect": "NONE",
    }
    manifest_path.write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "version": OUTPUT_VERSION,
        "chatgpt_scenario_min": compact,
        "chatgpt_scenario_min_chars": len(compact),
        "detailed_report_file": report_path.name,
        "chapter9_rule_level_report_file": ch9_rule_report_path.name,
        "chapter9_rule_level_report_sha256": hashlib.sha256(ch9_rule_report_path.read_bytes()).hexdigest(),
        "chapter9_rule_level_report_status": ch9_rule_report_payload.get("report_status"),
        "chapter9_rule_level_reported_rows": ch9_rule_report_payload.get("reported_rule_row_count"),
        "pine_v6_file": pine_path.name,
        "pine_v6_sha256": pine_sha,
        "pine_render_manifest_file": manifest_path.name,
        "pine_render_integrity_status": render_manifest["render_integrity_status"],
        "pine_if_scope_audit_status": pine_if_scope_audit["status"],
        "pine_if_scope_audit_max_direct_statements": pine_if_scope_audit["maximum_direct_statements_in_if_scope"],
        "pine_render_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "pine_v6_scenario_count": len(_scenarios(lock)),
        "minor_candidate_count": len(candidate_ids),
        "presentation_only": True,
        "structural_mutation_allowed": False,
    }
