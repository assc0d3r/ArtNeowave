#!/usr/bin/env python3
"""V4.17 governed structural identity / developmental-target consumer layer.

This module does not create a new structural analysis engine. It provides the
canonical governance contract needed by downstream consumers after the
structural pipeline has emitted candidate/scenario evidence and before/around
final certification/level locking.

Hard boundaries:
- identity is sourced only from canonical structural state / scenario outputs;
- downstream layers cannot promote a hypothesis to certification;
- target records must carry explicit source-authorized provenance;
- TARGET_* state is distinct from Level Lock;
- forecast/delta/disclosure/audit are read-only consumers.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Mapping, Sequence

ENGINE_VERSION = "GSI-TGT-1.0"
STRUCTURAL_MUTATION_ALLOWED = False
ALLOWED_IDENTITIES = {"IMPULSE", "CORRECTION", "AMBIGUOUS"}
ALLOWED_WAVE_STATES = {
    "PROVISIONAL", "DEVELOPING", "COMPLETE_CANDIDATE", "CONFIRMED_COMPLETE",
    "INVALIDATED", "REJECTED", "UNRESOLVED"
}
TARGET_STATES = {
    "TARGET_CALCULATED", "TARGET_ACTIVE", "TARGET_CONFIRMED", "TARGET_INVALIDATED",
    "TARGET_LOCKED", "TARGET_UNTESTABLE", "TARGET_NOT_APPLICABLE"
}
FORMATION_BY_FAMILY = {
    "IMPULSE": "IMPULSE",
    "ZIGZAG": "CORRECTION",
    "FLAT": "CORRECTION",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)


def sha256_obj(obj: Any) -> str:
    return hashlib.sha256(_json(obj).encode("utf-8")).hexdigest()


def _primary_scenario(structural: Mapping[str, Any]) -> dict[str, Any]:
    rows = structural.get("scenario_registry") or structural.get("scenarios") or structural.get("hypotheses") or []
    if isinstance(rows, Mapping):
        rows = [dict(v, id=k) for k, v in rows.items() if isinstance(v, Mapping)]
    rows = [dict(x) for x in rows if isinstance(x, Mapping)] if isinstance(rows, list) else []
    for row in rows:
        if str(row.get("classification", "")).upper() == "PRIMARY":
            return row
    for row in sorted(rows, key=lambda x: int(x.get("rank") or 999)):
        if int(row.get("rank") or 999) == 1:
            return row
    return rows[0] if rows else {}


def _scenario_rows(structural: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = structural.get("scenario_registry") or structural.get("scenarios") or structural.get("hypotheses") or []
    if isinstance(rows, Mapping):
        rows = [dict(v, id=k) for k, v in rows.items() if isinstance(v, Mapping)]
    return [dict(x) for x in rows if isinstance(x, Mapping)] if isinstance(rows, list) else []


def _unwrap_explicit_identity(value: Any) -> dict[str, Any] | None:
    if isinstance(value, str):
        ident = value.strip().upper()
        return {"identity": ident} if ident in ALLOWED_IDENTITIES else None
    if not isinstance(value, Mapping):
        return None
    ident = str(value.get("identity") or value.get("formation") or value.get("formation_identity") or "").upper().strip()
    if ident not in ALLOWED_IDENTITIES:
        return None
    return dict(value)


def _identity_from_structural(structural: Mapping[str, Any]) -> tuple[str, str, str, dict[str, Any]]:
    explicit = None
    for key in ("governed_structural_identity", "structural_identity", "current_structural_identity", "canonical_identity"):
        explicit = _unwrap_explicit_identity(structural.get(key))
        if explicit:
            source = f"structural.{key}"
            status = str(explicit.get("status") or explicit.get("identity_status") or "CURRENT_CANDIDATE").upper()
            return ident_value(explicit), status, source, explicit
    primary = _primary_scenario(structural)
    family = str(primary.get("pattern_family") or primary.get("formation") or "").upper().strip()
    mapped = FORMATION_BY_FAMILY.get(family, "AMBIGUOUS")
    # CSEA explicitly labels family rows as hypotheses. Preserve that semantics.
    status = "CURRENT_CANDIDATE" if mapped in ALLOWED_IDENTITIES and mapped != "AMBIGUOUS" else "AMBIGUOUS"
    source = "canonical.scenario_registry.primary_candidate" if primary else "canonical.no_structural_identity"
    meta = {
        "identity": mapped,
        "status": status,
        "candidate_id": primary.get("candidate_id"),
        "scenario_id": primary.get("id") or primary.get("scenario_id"),
        "pattern_family": family or None,
        "hypothesis": bool(primary and str(primary.get("lifecycle", "")).upper().startswith("PROVISIONAL")) or str(structural.get("family_status", "")).upper().startswith("HYPOTHESIS"),
        "identity_authority": "CANONICAL_STRUCTURAL_CANDIDATE",
    }
    return mapped, status, source, meta


def ident_value(explicit: Mapping[str, Any]) -> str:
    ident = str(explicit.get("identity") or explicit.get("formation") or explicit.get("formation_identity") or "AMBIGUOUS").upper().strip()
    return ident if ident in ALLOWED_IDENTITIES else "AMBIGUOUS"


def _certification_state(structural: Mapping[str, Any], scg: Mapping[str, Any] | None, mqg: Mapping[str, Any] | None) -> dict[str, Any]:
    scg = scg or {}
    mqg = mqg or {}
    final_permitted = bool(scg.get("final_structural_lock_permitted"))
    status_raw = str(scg.get("status") or "").upper()
    if final_permitted and status_raw == "CERTIFIED":
        status = "CERTIFIED"
    else:
        status = "BLOCKED"
    reasons = list(scg.get("block_reasons") or scg.get("workflow_blocks") or [])
    if not reasons and not final_permitted:
        reasons = ["SCG_FINAL_STRUCTURAL_LOCK_NOT_PERMITTED"]
    return {
        "status": status,
        "scg_status": status_raw or "UNKNOWN",
        "mqg_status": str(mqg.get("overall_status") or "UNKNOWN"),
        "final_structural_lock_permitted": final_permitted,
        "reasons": [str(x) for x in reasons],
        "blocked_not_failed": status == "BLOCKED",
    }


def _wave_context(structural: Mapping[str, Any]) -> dict[str, Any]:
    current = structural.get("current_wave")
    if isinstance(current, Mapping):
        label = current.get("label") or current.get("id") or current.get("wave")
        state = current.get("state") or current.get("lifecycle") or structural.get("current_wave_lifecycle")
        degree = current.get("degree") or structural.get("degree")
        out = {"label": label, "state": state, "degree": degree, "source": "structural.current_wave"}
    else:
        label = structural.get("current_wave_label") or structural.get("current_wave") or structural.get("wave_label")
        state = structural.get("current_wave_lifecycle") or structural.get("wave_state")
        degree = structural.get("wave_degree") or structural.get("degree")
        out = {"label": label, "state": state, "degree": degree, "source": "structural.current_wave_fields"}
    norm = str(out.get("state") or "UNRESOLVED").upper().replace(" ", "_")
    if norm not in ALLOWED_WAVE_STATES:
        norm = "UNRESOLVED"
    out["state"] = norm
    out["label"] = str(out.get("label")) if out.get("label") is not None else None
    return out


def _chapter_status(row: Mapping[str, Any] | None) -> str:
    if not isinstance(row, Mapping):
        return "UNTESTABLE"
    status = str(row.get("status") or "").upper()
    hard = row.get("hard_blockers") or row.get("hard_failures") or []
    holds = row.get("certification_holds") or []
    if status in {"FAILED", "FAILED_VALIDATION", "FAIL", "REJECTED"} or hard:
        return "FAILED"
    if bool(row.get("final_lock_permitted")) and status not in {"BLOCKED", "PROVISIONAL"}:
        return "PASS"
    if holds or status in {"BLOCKED", "PROVISIONAL", "NO_STRUCTURED_CANDIDATES", "PENDING"}:
        return "PENDING"
    return "UNTESTABLE"


def _evidence(structural: Mapping[str, Any], families: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for chapter in range(3, 13):
        key = {
            3: "chapter3_preliminary_analysis", 4: "chapter4_intermediary_observations",
            5: "chapter5_central_considerations", 6: "chapter6_post_constructive_rules",
            7: "chapter7_conclusions", 8: "chapter8_complex_construction",
            9: "chapter9_basic_neely_extensions", 10: "chapter10_advanced_logic_rules",
            11: "chapter11_advanced_progress_labels", 12: "chapter12_source_tightening",
        }[chapter]
        row = families.get(key) or {}
        rows.append({"chapter": f"CH{chapter}", "status": _chapter_status(row), "engine": row.get("engine"),
                     "hard_blockers": list(row.get("hard_blockers") or row.get("hard_failures") or []),
                     "holds": list(row.get("certification_holds") or [])})
    return rows


def _alternatives(structural: Mapping[str, Any], current_scenario_id: Any) -> dict[str, list[dict[str, Any]]]:
    alternatives, rejected = [], []
    for row in _scenario_rows(structural):
        sid = row.get("id") or row.get("scenario_id")
        cls = str(row.get("classification") or "").upper()
        entry = {
            "scenario_id": sid,
            "classification": cls or "ALTERNATE",
            "label": row.get("label"),
            "pattern_family": row.get("pattern_family"),
            "lifecycle": row.get("lifecycle"),
            "reason": row.get("rejection_reason") or row.get("reason"),
            "rule_refs": deepcopy(row.get("rule_refs") or []),
        }
        if sid == current_scenario_id or cls == "PRIMARY":
            continue
        if cls == "REJECTED": rejected.append(entry)
        else: alternatives.append(entry)
    return {"alternate": alternatives, "rejected": rejected}


def _raw_target_items(structural: Mapping[str, Any]) -> list[dict[str, Any]]:
    sources = [
        structural.get("developmental_targets"),
        structural.get("target_candidates"),
        structural.get("targets"),
    ]
    tsm = structural.get("target_state_machine")
    if isinstance(tsm, Mapping):
        sources.append(tsm.get("items"))
    out: list[dict[str, Any]] = []
    for src in sources:
        if isinstance(src, Mapping):
            src = [src]
        if isinstance(src, list):
            out.extend(dict(x) for x in src if isinstance(x, Mapping))
    return out


def _normalize_target(item: Mapping[str, Any], identity: Mapping[str, Any], certification: Mapping[str, Any]) -> dict[str, Any]:
    target = deepcopy(dict(item))
    state = str(target.get("target_state") or target.get("status") or "").upper().replace(" ", "_")
    if state in {"CALCULATED", "DEVELOPMENTAL", "CONDITIONAL", "PROVISIONAL"}: state = "TARGET_CALCULATED"
    elif state in {"ACTIVE", "TRIGGERED"}: state = "TARGET_ACTIVE"
    elif state in {"CONFIRMED", "COMPLETE"}: state = "TARGET_CONFIRMED"
    elif state in {"INVALIDATED", "INVALID"}: state = "TARGET_INVALIDATED"
    elif state in {"LOCKED", "FINALIZED", "FINAL"}: state = "TARGET_LOCKED"
    elif state not in TARGET_STATES: state = "TARGET_UNTESTABLE"
    # A target cannot be marked locked unless the certification/level-lock layer has explicitly permitted it.
    if state == "TARGET_LOCKED" and not bool(certification.get("final_structural_lock_permitted")):
        state = "TARGET_UNTESTABLE"
        target.setdefault("governance_note", "TARGET_LOCKED_SUPPLIED_WHILE_LEVEL_LOCK_NOT_PERMITTED")
    target_id = str(target.get("target_id") or target.get("id") or "")
    zone_low = target.get("zone_low", target.get("low", target.get("value")))
    zone_high = target.get("zone_high", target.get("high", target.get("value")))
    provenance = target.get("provenance") if isinstance(target.get("provenance"), Mapping) else {}
    required_prov = {
        "scenario_id": target.get("scenario_id") or identity.get("scenario_id"),
        "formation": identity.get("identity"),
        "wave": target.get("wave") or identity.get("wave"),
        "wave_state": target.get("wave_state") or identity.get("wave_state"),
        "degree": target.get("degree") or identity.get("degree"),
        "rule_id": target.get("rule_id") or provenance.get("rule_id"),
        "source_authority": target.get("source_authority") or provenance.get("source_authority"),
    }
    missing = [k for k, v in required_prov.items() if v in (None, "")]
    target["target_id"] = target_id or f"UNIDENTIFIED-{sha256_obj({k: target.get(k) for k in ('rule_id','wave','zone_low','zone_high')})[:12]}"
    target["zone_low"] = zone_low
    target["zone_high"] = zone_high
    target["target_state"] = state
    target["calculation_basis"] = target.get("calculation_basis") or target.get("basis")
    target["activation_condition"] = target.get("activation_condition")
    target["invalidation_condition"] = target.get("invalidation_condition") or target.get("invalidation_before_activation")
    target["provenance"] = {**dict(provenance), **required_prov,
                             "operand_snapshot": deepcopy(target.get("operands") or provenance.get("operand_snapshot") or {}),
                             "calculation_basis": target.get("calculation_basis"),
                             "rule_version": target.get("rule_version") or provenance.get("rule_version"),
                             "chapter": target.get("chapter") or provenance.get("chapter"),
                             "nrve_status": target.get("nrve_status") or provenance.get("nrve_status"),
                             "certification_state": certification.get("status"),
                             "lock_state": "LOCKED" if state == "TARGET_LOCKED" else "NOT_LOCKED"}
    target["provenance_complete"] = not missing
    target["provenance_missing"] = missing
    if not target["provenance_complete"] and state in {"TARGET_CALCULATED", "TARGET_ACTIVE", "TARGET_CONFIRMED", "TARGET_LOCKED"}:
        target["target_state_before_provenance_guard"] = state
        target["target_state"] = "TARGET_UNTESTABLE"
    target["provenance_hash"] = sha256_obj(target["provenance"])
    return target


def build_governed_structure(*, structural: Mapping[str, Any] | None, families: Mapping[str, Any] | None = None) -> dict[str, Any]:
    structural = deepcopy(dict(structural or {}))
    families = families or {}
    scg = families.get("structural_certification") or (families.get("master_quality_gate") or {}).get("structural_certification") or {}
    mqg = families.get("master_quality_gate") or {}
    identity, identity_status, source, explicit = _identity_from_structural(structural)
    wave = _wave_context(structural)
    cert = _certification_state(structural, scg, mqg)
    scenario = _primary_scenario(structural)
    scenario_id = scenario.get("id") or scenario.get("scenario_id")
    alternatives = _alternatives(structural, scenario_id)
    evidence = _evidence(structural, families)
    supported = any(x["status"] == "PASS" for x in evidence)
    failed = [x for x in evidence if x["status"] == "FAILED"]
    formation_evidence_state = "CONTRADICTED" if failed and identity_status != "CURRENT_CANDIDATE" else ("SUPPORTED" if supported else "PENDING")
    identity_obj = {
        "identity": identity,
        "status": identity_status,
        "evidence_state": formation_evidence_state,
        "candidate_status": "CURRENT CANDIDATE" if identity_status == "CURRENT_CANDIDATE" else identity_status,
        "canonical_source": source,
        "identity_authority": explicit.get("identity_authority") if isinstance(explicit, Mapping) else "CANONICAL_STRUCTURAL_CANDIDATE",
        "scenario_id": scenario_id,
        "candidate_id": scenario.get("candidate_id") or explicit.get("candidate_id"),
        "pattern_family": scenario.get("pattern_family") or explicit.get("pattern_family"),
        "wave": wave.get("label"),
        "wave_state": wave.get("state"),
        "degree": wave.get("degree"),
        "evidence": evidence,
        "alternatives": alternatives,
        "certification": cert,
        "structural_mutation_allowed": False,
    }
    targets = [_normalize_target(x, {**identity_obj, "wave": wave.get("label"), "wave_state": wave.get("state"), "degree": wave.get("degree")}, cert) for x in _raw_target_items(structural)]
    target_status = "AVAILABLE" if targets and any(t["target_state"] not in {"TARGET_UNTESTABLE", "TARGET_NOT_APPLICABLE"} for t in targets) else ("UNTESTABLE" if targets else "NOT_APPLICABLE")
    target_bundle = {
        "engine": ENGINE_VERSION,
        "formation": identity,
        "wave": wave,
        "status": target_status,
        "targets": targets,
        "target_calculation_authority": "CANONICAL_STRUCTURAL_TARGET_RECORDS_ONLY",
        "generic_fibonacci_generation": False,
        "level_lock_separation": True,
        "structural_mutation_allowed": False,
    }
    governed = {
        "engine": ENGINE_VERSION,
        "structural_identity": identity_obj,
        "targets": target_bundle,
        "certification": cert,
        "level_lock_state": "LOCKED" if cert.get("final_structural_lock_permitted") else "BLOCKED",
        "schema_version": "1.0",
    }
    governed["governed_state_sha256"] = sha256_obj(governed)
    return governed


def forecast_from_governed_state(governed: Mapping[str, Any]) -> dict[str, Any]:
    """Build a schema-compliant, read-only forecast snapshot from governed state.

    V2.2 canonical locks require ``frozen_at``, ``forecast_id``, ``scenario_id``,
    ``projections`` and ``outcome_status`` even when forecasting is unavailable.
    Those required fields are therefore populated for both conditional and blocked
    forecasts. This function never creates or mutates structural identity.
    """
    identity = deepcopy(dict(governed.get("structural_identity") or {}))
    target_bundle = deepcopy(dict(governed.get("targets") or {}))
    valid = [
        t for t in (target_bundle.get("targets") or [])
        if t.get("target_state") in {"TARGET_CALCULATED", "TARGET_ACTIVE", "TARGET_CONFIRMED", "TARGET_LOCKED"}
    ]
    forecast_status = "CONDITIONAL" if valid else "UNAVAILABLE"
    outcome_status = "OPEN" if valid else "BLOCKED"
    scenario_id = identity.get("scenario_id")
    governed_hash = governed.get("governed_state_sha256") or sha256_obj(governed)
    forecast_id = f"GSI-TGT-{scenario_id or 'NO_SCENARIO'}-{governed_hash[:16]}"
    frozen_at = str(governed.get("frozen_at") or _now())
    return {
        "engine": ENGINE_VERSION,
        "role": "READ_ONLY_GOVERNED_CONSUMER",
        "forecast_status": forecast_status,
        "frozen_at": frozen_at,
        "forecast_id": forecast_id,
        "scenario_id": scenario_id,
        "outcome_status": outcome_status,
        "structural_identity": identity,
        "current_wave": identity.get("wave"),
        "current_wave_state": identity.get("wave_state"),
        "targets": valid,
        "target_ids": [t.get("target_id") for t in valid],
        "invalidation_conditions": [t.get("invalidation_condition") for t in valid if t.get("invalidation_condition")],
        "cannot_reclassify_structure": True,
        "source_governed_state_sha256": governed_hash,
        "projections": [
            {"target_id": t.get("target_id"), "zone_low": t.get("zone_low"), "zone_high": t.get("zone_high"), "state": t.get("target_state"), "conditional": True}
            for t in valid
        ],
        "structural_mutation_allowed": False,
    }


def delta_governed_states(previous: Mapping[str, Any] | None, current: Mapping[str, Any]) -> dict[str, Any]:
    prev = deepcopy(dict(previous or {}))
    cur = deepcopy(dict(current or {}))
    def pick(g: Mapping[str, Any]) -> dict[str, Any]:
        ident = g.get("structural_identity") or {}
        targets = g.get("targets") or {}
        return {
            "formation": ident.get("identity"), "formation_status": ident.get("status"), "evidence_state": ident.get("evidence_state"),
            "scenario_id": ident.get("scenario_id"), "wave": ident.get("wave"), "wave_state": ident.get("wave_state"),
            "degree": ident.get("degree"), "certification": (g.get("certification") or {}).get("status"),
            "level_lock_state": g.get("level_lock_state"),
            "target_snapshot": [
                {"target_id": t.get("target_id"), "state": t.get("target_state"), "zone_low": t.get("zone_low"), "zone_high": t.get("zone_high"), "provenance_hash": t.get("provenance_hash")}
                for t in (targets.get("targets") or [])
            ],
        }
    before, after = pick(prev), pick(cur)
    changes = []
    unchanged = []
    for k in before.keys() | after.keys():
        b, a = before.get(k), after.get(k)
        if b == a: unchanged.append(k)
        else: changes.append({"field": k, "before": b, "after": a})
    return {
        "engine": ENGINE_VERSION,
        "status": "UNCHANGED" if not changes else "CHANGED",
        "previous_governed_state_sha256": prev.get("governed_state_sha256"),
        "current_governed_state_sha256": cur.get("governed_state_sha256"),
        "changes": changes,
        "unchanged": sorted(unchanged),
        "history_immutable": True,
        "structural_mutation_allowed": False,
    }


def build_disclosure(governed: Mapping[str, Any]) -> dict[str, Any]:
    ident = governed.get("structural_identity") or {}
    cert = governed.get("certification") or {}
    targets = governed.get("targets") or {}
    evidence = ident.get("evidence") or []
    return {
        "engine": ENGINE_VERSION,
        "formation": ident.get("identity"),
        "formation_status": ident.get("status"),
        "evidence_state": ident.get("evidence_state"),
        "why": [
            {"chapter": x.get("chapter"), "status": x.get("status"), "hard_blockers": x.get("hard_blockers"), "holds": x.get("holds")}
            for x in evidence
        ],
        "alternate_interpretations": ident.get("alternatives", {}).get("alternate", []),
        "rejected_interpretations": ident.get("alternatives", {}).get("rejected", []),
        "current_wave": ident.get("wave"),
        "current_wave_state": ident.get("wave_state"),
        "targets": [{"target_id": t.get("target_id"), "state": t.get("target_state"), "zone_low": t.get("zone_low"), "zone_high": t.get("zone_high"), "provenance_complete": t.get("provenance_complete")} for t in targets.get("targets", [])],
        "certification": cert,
        "level_lock_state": governed.get("level_lock_state"),
        "limitations": [
            "BLOCKED is not FAILED.",
            "Developmental targets are not completed endpoints.",
            "Downstream layers cannot change structural identity.",
        ],
        "structural_mutation_allowed": False,
    }


def build_lineage_audit(*, governed: Mapping[str, Any], structural: Mapping[str, Any], families: Mapping[str, Any], completed_bars: Mapping[str, Any] | Sequence[Any] | None = None, manifest: Mapping[str, Any] | None = None, engine_versions: Mapping[str, Any] | None = None) -> dict[str, Any]:
    ident = governed.get("structural_identity") or {}
    targets = governed.get("targets") or {}
    scg = families.get("structural_certification") or (families.get("master_quality_gate") or {}).get("structural_certification") or {}
    lineage = {
        "user_visible_formation": ident.get("identity"),
        "formation_status": ident.get("status"),
        "evidence_state": ident.get("evidence_state"),
        "scenario_id": ident.get("scenario_id"),
        "candidate_id": ident.get("candidate_id"),
        "wave": ident.get("wave"),
        "wave_state": ident.get("wave_state"),
        "degree": ident.get("degree"),
        "identity_source": ident.get("canonical_source"),
        "scg": {
            "engine": scg.get("engine"), "status": scg.get("status"), "primary_scenario_id": scg.get("primary_scenario_id"),
            "block_reasons": deepcopy(scg.get("block_reasons") or []), "family_states": deepcopy(scg.get("family_states") or {})
        },
        "chapter_evidence": deepcopy(ident.get("evidence") or []),
        "canonical_monowaves": {
            "count": len(structural.get("monowaves") or []),
            "sha256": sha256_obj(structural.get("monowaves") or []),
        },
        "canonical_endpoints": {
            "count": len(structural.get("endpoints") or []),
            "sha256": sha256_obj(structural.get("endpoints") or []),
        },
        "completed_bars": {"sha256": sha256_obj(completed_bars or {})},
        "data_manifest": {"sha256": sha256_obj(manifest or {})},
        "targets": deepcopy(targets.get("targets") or []),
        "target_provenance_hashes": [t.get("provenance_hash") for t in targets.get("targets", [])],
        "engine_versions": deepcopy(engine_versions or {}),
        "governed_state_sha256": governed.get("governed_state_sha256"),
        "audited_at": _now(),
        "structural_mutation_allowed": False,
    }
    lineage["audit_sha256"] = sha256_obj(lineage)
    return lineage
