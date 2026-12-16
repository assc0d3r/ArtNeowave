#!/usr/bin/env python3
"""NEOWAVE V3.5 Master Quality Gate (MQG-1.2).

Fail-closed assurance layer for structural readiness, research completeness,
point-in-time integrity, data freshness disclosure and infographic readiness.
It never creates or mutates a NEOWAVE wave count.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import importlib.util
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence

MQG_VERSION = "MQG-1.2"

HERE = Path(__file__).resolve().parent
SCG_PATH = HERE / "NEOWAVE_STRUCTURAL_CERTIFICATION_GATE_V1_2.py"

def _load_scg():
    if not SCG_PATH.exists():
        raise FileNotFoundError(SCG_PATH)
    spec=importlib.util.spec_from_file_location("neowave_scg11",SCG_PATH)
    mod=importlib.util.module_from_spec(spec)
    import sys
    sys.modules["neowave_scg11"]=mod
    spec.loader.exec_module(mod)
    return mod

RULE_FAMILIES = {
    "proportion": ("proportion",),
    "neutrality": ("neutrality",),
    "observation": ("observation",),
    "rule_identifier": ("rule-identifier", "rule identifier", "retracement / rule", "retracement/rule"),
    "logic": ("rule of logic", "reverse logic", "logic"),
    "overlap": ("overlap",),
    "extension": ("extension",),
    "equality": ("equality",),
    "alternation": ("alternation", "alteration"),
}


def _safe_float(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _walk(obj: Any) -> Iterable[Any]:
    yield obj
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            yield k
            yield from _walk(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _walk(v)


def _text_blob(obj: Any) -> str:
    parts = []
    for x in _walk(obj):
        if isinstance(x, str):
            parts.append(x)
    return "\n".join(parts)


def _find_dict(structural: Mapping[str, Any], *keys: str) -> Dict[str, Any]:
    for k in keys:
        v = structural.get(k)
        if isinstance(v, Mapping):
            return dict(v)
    lsm = structural.get("level_state_machine")
    if isinstance(lsm, Mapping) and isinstance(lsm.get("levels"), Mapping):
        return dict(lsm["levels"])
    return {}


def _scenario_list(structural: Mapping[str, Any]):
    s = structural.get("scenarios") or structural.get("scenario_registry") or []
    if isinstance(s, Mapping):
        out = []
        for sid, row in s.items():
            if isinstance(row, Mapping):
                r = dict(row); r.setdefault("id", sid); out.append(r)
        return out
    return [dict(x) for x in s if isinstance(x, Mapping)] if isinstance(s, list) else []


def _rule_ledger(structural: Mapping[str, Any]):
    x = structural.get("rule_ledger") or structural.get("rules") or []
    return [dict(r) for r in x if isinstance(r, Mapping)] if isinstance(x, list) else []


def _primary_scenario(scenarios):
    for s in scenarios:
        if str(s.get("classification", "")).upper() == "PRIMARY":
            return s
    for s in scenarios:
        if str(s.get("rank", "")) == "1":
            return s
    return scenarios[0] if scenarios else {}


def _status_text(row: Mapping[str, Any]) -> str:
    return " ".join(str(row.get(k, "")) for k in ("status", "result", "state", "lifecycle")).upper()


def structural_assurance(structural: Optional[Mapping[str, Any]], manifest: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Backward-compatible MQG wrapper around SCG-1.0."""
    cert=_load_scg().certify(structural, manifest)
    score=round((cert.get("acceptable_family_coverage_pct",0.0)*0.55) + (cert.get("family_coverage_pct",0.0)*0.20) + (15 if cert.get("finalized_structural_levels_present") else 0),1)
    # Use certification result directly; preserve legacy readiness field name.
    out=dict(cert)
    out["structural_readiness_score"] = min(100.0, max(0.0, score if score else cert.get("acceptable_family_coverage_pct",0.0)))
    out["score_semantics"] = "readiness/certification coverage score; not probability of correctness or profit"
    return out


def research_completeness(families: Mapping[str, Any], research_facts: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    rf = dict(research_facts or {})
    required = {
        "financial": bool((families.get("financial") or {}).get("status") == "COMPUTED_VALID"),
        "business_quality": bool(families.get("research_business")),
        "forensic_governance": bool(families.get("research_forensic")),
        "valuation": bool(families.get("research_valuation")),
        "execution_liquidity": bool(families.get("execution")),
        "sector_context": bool(families.get("sector_intelligence") or (families.get("relative_strength") or {}).get("vs_sector")),
    }
    coverage = round(100 * sum(required.values()) / len(required), 1)

    mode = str(rf.get("research_mode") or rf.get("mode") or "CURRENT").upper()
    pit_status = str(rf.get("point_in_time_guard_status") or rf.get("point_in_time_leakage_guard") or "UNKNOWN").upper()
    if mode == "POINT_IN_TIME" and pit_status not in {"PASS", "PASSED"}:
        temporal = "FAIL_OR_UNKNOWN"
    else:
        temporal = "PASS" if mode == "CURRENT" or pit_status in {"PASS", "PASSED"} else "UNKNOWN"

    final_investment_stance_permitted = coverage >= 66.7 and required["financial"] and required["forensic_governance"] and temporal != "FAIL_OR_UNKNOWN"
    missing = [k for k, v in required.items() if not v]
    return {
        "status": "RESEARCH_READY" if final_investment_stance_permitted else "RESEARCH_INCOMPLETE",
        "coverage_pct": coverage,
        "components": required,
        "missing": missing,
        "research_mode": mode,
        "point_in_time_guard_status": pit_status,
        "temporal_integrity": temporal,
        "final_investment_stance_permitted": final_investment_stance_permitted,
        "note": "Research completeness gates investment-level stance; tactical structural/technical monitoring may remain available with explicit limitations.",
    }


def master_quality_gate(
    *, structural: Optional[Mapping[str, Any]], manifest: Optional[Mapping[str, Any]],
    families: Mapping[str, Any], research_facts: Optional[Mapping[str, Any]] = None,
    infographic_renderer_available: bool = True,
) -> Dict[str, Any]:
    sa = structural_assurance(structural, manifest)
    rc = research_completeness(families, research_facts)

    market_data_ok = bool((families.get("market") or {}).get("current_price") is not None)
    cross = (families.get("hard_gates") or {}).get("CROSS_FIELD_STATE_CONSISTENCY", "UNKNOWN")
    cross_ok = str(cross).upper() in {"PASS", "PASSED"}

    lock_permitted = bool(sa.get("final_structural_lock_permitted") and market_data_ok and cross_ok)
    investment_stance_permitted = bool(lock_permitted and rc.get("final_investment_stance_permitted"))

    if not market_data_ok:
        overall = "BLOCKED_NO_MARKET_DATA"
    elif not sa.get("final_structural_lock_permitted"):
        overall = "PROVISIONAL_OR_BLOCKED_STRUCTURE"
    elif not rc.get("final_investment_stance_permitted"):
        overall = "STRUCTURE_READY_RESEARCH_INCOMPLETE"
    elif not infographic_renderer_available:
        overall = "ANALYSIS_READY_RENDERER_DEGRADED"
    else:
        overall = "FULLSTACK_READY"

    return {
        "engine": MQG_VERSION,
        "overall_status": overall,
        "structural_certification": sa,
        "market_data_gate": "PASS" if market_data_ok else "FAIL",
        "cross_field_gate": "PASS" if cross_ok else str(cross),
        "structural_assurance": sa,
        "research_completeness": rc,
        "final_structural_lock_permitted": lock_permitted,
        "investment_stance_permitted": investment_stance_permitted,
        "infographic_required": True,
        "infographic_renderer_available": bool(infographic_renderer_available),
        "fail_closed": True,
        "structural_mutation_allowed": False,
    }


if __name__ == "__main__":
    import json, sys
    obj = json.load(sys.stdin)
    print(json.dumps(structural_assurance(obj), indent=2))
