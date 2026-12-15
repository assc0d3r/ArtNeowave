"""Institutional Equity Research OS V2.0.

Research/supporting-intelligence engine for NEOWAVE V4.17.  It is deliberately
subordinate to canonical NEOWAVE structure: structural_mutation_allowed is
always False and no research output is permitted to rewrite endpoints, labels,
degree, scenario lifecycle, or finalized levels.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from math import isfinite
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

ENGINE_VERSION = "IER-OS-2.0"
FRAMEWORK_VERSION = "ER-OS 2.0"
SOURCE_DOC_SHA256 = "b932d7fc5f4a37f84b194654b671bd7b2dea330792e7fa790c1769ffff78540c"
STRUCTURAL_MUTATION_ALLOWED = False

SOURCE_HIERARCHY = [
    "STATUTORY_OR_EXCHANGE",
    "COMPANY_FILINGS_AND_IR",
    "REGULATOR_OR_RATING_AGENCY",
    "LICENSED_DATA",
    "MANAGEMENT_COMMENTARY",
    "VERIFIED_SECONDARY",
    "UNVERIFIED_SECONDARY",
]
CLAIM_TYPES = ["FACT", "CALCULATION", "ESTIMATE", "ATTRIBUTED_CLAIM", "OPINION"]

FULL_RESEARCH_MEMO_ORDER = [
    "Research Manifest & data cutoff",
    "90-Second PM Dashboard",
    "Historical share-price/event attribution",
    "Business model & value chain",
    "Economic driver tree",
    "Industry structure & competitive positioning",
    "Moat durability",
    "Peer selection & relative comparison",
    "Product/customer/supplier/geography concentration",
    "Pipeline, capacity and future growth visibility",
    "Historical business performance",
    "Margins, working capital and cash conversion",
    "Earnings-quality bridge",
    "ROCE, Incremental ROIC and reinvestment",
    "Analyst Q&A and management commentary",
    "Management/promoter track record",
    "Walk-the-Talk scorecard",
    "Capital allocation",
    "Forensic financial audit",
    "Auditor/RPT/subsidiary/governance audit",
    "Shareholding and institutional activity",
    "Guidance and future outlook",
    "Consensus and variant perception",
    "Growth trigger engine",
    "Driver-based forecast",
    "Bear/Base/Bull scenarios and probabilities",
    "Valuation triangulation",
    "Reverse DCF / what is priced in",
    "Risks and thesis breakers",
    "Next-four-quarter monitorables",
    "Evidence/confidence scores",
    "Quality-gate results",
    "Locked Research Record reference / delta versus prior lock",
]

OPTIONAL_MODULES = [
    "volume_profile",
    "relative_rotation_rrg",
    "persistence_statistics",
    "depth_market_impact",
    "derivatives_positioning",
    "slb_short_interest",
    "insider_block_activity",
    "debt_maturity_ladder",
    "credit_rating_trajectory",
    "consensus_revision_momentum",
    "earnings_surprise_history",
    "forecast_calibration_statistics",
    "metric_level_data_lineage",
]

SECTOR_ADAPTERS = {
    "Banks", "NBFC/HFC", "Insurance", "Asset Management", "SaaS/Internet",
    "IT Services", "Manufacturing", "Auto", "Retail/QSR", "Pharma",
    "EPC/Capital Goods", "Hotels", "Airlines", "Commodities/Cement/Metals",
}


def _num(v: Any) -> Optional[float]:
    try:
        x = float(v)
        return x if isfinite(x) else None
    except Exception:
        return None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_obj(obj: Any) -> str:
    import json
    raw = json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode()
    return sha256(raw).hexdigest()


def validate_source_hierarchy(records: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    invalid = []
    for idx, rec in enumerate(records or []):
        tier = rec.get("source_tier")
        if tier is not None and tier not in SOURCE_HIERARCHY:
            invalid.append({"index": idx, "source_tier": tier})
    return {"status": "PASS" if not invalid else "BLOCKED", "invalid": invalid}


def validate_claim_typing(claims: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    invalid = []
    for idx, rec in enumerate(claims or []):
        if rec.get("claim_type") not in CLAIM_TYPES:
            invalid.append({"index": idx, "claim_type": rec.get("claim_type")})
    return {"status": "PASS" if not invalid else "BLOCKED", "invalid": invalid}


def enforce_pit_cutoff(records: Iterable[Mapping[str, Any]], cutoff: Optional[str]) -> Dict[str, Any]:
    if not cutoff:
        return {"status": "UNTESTABLE", "violations": []}
    try:
        c = datetime.fromisoformat(str(cutoff).replace("Z", "+00:00"))
    except Exception:
        return {"status": "BLOCKED", "violations": [{"reason": "INVALID_CUTOFF"}]}
    if c.tzinfo is None:
        c = c.replace(tzinfo=timezone.utc)
    violations = []
    for idx, rec in enumerate(records or []):
        asof = rec.get("as_of")
        if not asof:
            continue
        try:
            a = datetime.fromisoformat(str(asof).replace("Z", "+00:00"))
            if a.tzinfo is None:
                a = a.replace(tzinfo=timezone.utc)
            if a > c:
                violations.append({"index": idx, "as_of": asof, "cutoff": cutoff})
        except Exception:
            violations.append({"index": idx, "reason": "INVALID_AS_OF", "as_of": asof})
    return {"status": "PASS" if not violations else "BLOCKED", "violations": violations}


def institutional_sponsorship_proxy(payload: Mapping[str, Any]) -> Dict[str, Any]:
    # Delivery/volume alone cannot identify investor class.
    legacy = payload.get("institutional_cluster_buying")
    holdings = payload.get("ownership_changes") or payload.get("institutional_holdings")
    blocks = payload.get("block_bulk_transactions") or payload.get("bulk_block_deals")
    order_flow = payload.get("order_flow") or {}
    defensible_order_flow = bool(order_flow.get("defensible_institutional_evidence"))
    evidence = []
    if holdings:
        evidence.append("ownership_change")
    if blocks:
        evidence.append("block_bulk")
    if defensible_order_flow:
        evidence.append("defensible_order_flow")
    allowed = bool(holdings or blocks)
    proxy = bool(evidence) if evidence else None
    return {
        "institutional_cluster_buying": None if not allowed else bool(legacy) if legacy is not None else True,
        "institutional_sponsorship_proxy": True if proxy else "NOT AVAILABLE",
        "institutional_buying_call_allowed": bool(allowed),
        "evidence_basis": evidence or ["delivery_volume_is_not_investor_identity"],
        "delivery_based_proxy_only": not allowed,
        "order_flow_is_proxy_only": defensible_order_flow and not allowed,
        "structural_mutation_allowed": False,
    }


def order_flow_engine(payload: Mapping[str, Any]) -> Dict[str, Any]:
    trades = payload.get("trades") or payload.get("tick_data") or []
    if not trades:
        return {
            "tick_data_available": False,
            "aggressor_classification_method": None,
            "true_cvd": None,
            "cvd_slope": None,
            "trade_imbalance": None,
            "order_flow_divergence": "NOT AVAILABLE",
            "data_confidence": "NOT AVAILABLE",
            "cumulative_volume_delta_status": "NOT AVAILABLE",
        }
    method = payload.get("aggressor_classification_method")
    if not method:
        return {
            "tick_data_available": True,
            "aggressor_classification_method": None,
            "true_cvd": None,
            "cvd_slope": None,
            "trade_imbalance": None,
            "order_flow_divergence": "UNTESTABLE",
            "data_confidence": "UNTESTABLE",
            "cumulative_volume_delta_status": "NOT AVAILABLE",
        }
    deltas = []
    for t in trades:
        side = str(t.get("aggressor_side", t.get("side", ""))).upper()
        qty = _num(t.get("quantity", t.get("volume")))
        if side not in {"BUY", "SELL"} or qty is None:
            continue
        deltas.append(qty if side == "BUY" else -qty)
    if not deltas:
        return {
            "tick_data_available": True,
            "aggressor_classification_method": method,
            "true_cvd": None,
            "cvd_slope": None,
            "trade_imbalance": None,
            "order_flow_divergence": "UNTESTABLE",
            "data_confidence": "LOW",
            "cumulative_volume_delta_status": "NOT AVAILABLE",
        }
    cvd = sum(deltas)
    slope = (sum(deltas[-len(deltas)//2:]) / max(1, len(deltas)//2)) - (sum(deltas[:len(deltas)//2]) / max(1, len(deltas)//2)) if len(deltas) >= 4 else None
    gross = sum(abs(x) for x in deltas)
    imbalance = cvd / gross if gross else 0.0
    return {
        "tick_data_available": True,
        "aggressor_classification_method": method,
        "true_cvd": cvd,
        "cvd_slope": slope,
        "trade_imbalance": imbalance,
        "order_flow_divergence": "NOT_COMPUTED",
        "data_confidence": "HIGH" if len(deltas) >= 20 else "MEDIUM",
        "cumulative_volume_delta_status": "COMPUTED_VALID",
    }


def peer_similarity_and_tiering(peer: Mapping[str, Any]) -> Dict[str, Any]:
    weights = {
        "revenue_business_model": 0.25,
        "product_end_market": 0.20,
        "customer": 0.20,
        "geographic": 0.15,
        "margin_profile": 0.10,
        "capital_intensity": 0.10,
    }
    score = sum(_num(peer.get(k)) or 0.0 for k in weights) / 100.0
    score = round(score * 100.0, 2)
    tier = "Tier 1" if score >= 75 else "Tier 2" if score >= 50 else "Tier 3"
    return {"similarity_score": score, "tier": tier, "weights": weights}


def forecast_calibration_statistics(records: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    if not records:
        return {"status": "NOT_AVAILABLE", "brier_score": None, "calibration_error": None, "sample_size": 0}
    pairs = [(float(r["probability"]), float(r["outcome"])) for r in records if "probability" in r and "outcome" in r]
    if not pairs:
        return {"status": "INSUFFICIENT_HISTORY", "brier_score": None, "calibration_error": None, "sample_size": 0}
    brier = sum((p-o)**2 for p, o in pairs) / len(pairs)
    cal = sum(abs(p-o) for p, o in pairs) / len(pairs)
    return {"status": "COMPUTED_VALID", "brier_score": brier, "calibration_error": cal, "sample_size": len(pairs)}


def _optional_module(name: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
    data = payload.get(name)
    if data is None:
        return {"status": "NOT_AVAILABLE", "structural_mutation_allowed": False}
    if name == "volume_profile":
        return {"status": "COMPUTED_VALID", "poc": data.get("poc"), "vah": data.get("vah"), "val": data.get("val"), "hvns": data.get("hvns"), "lvns": data.get("lvns"), "structural_mutation_allowed": False}
    if name == "relative_rotation_rrg":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("rs_ratio","rs_momentum","quadrant","rotation")}, "structural_mutation_allowed": False}
    if name == "persistence_statistics":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("hurst","variance_ratio","autocorrelation","fractal_dimension")}, "structural_mutation_allowed": False}
    if name == "depth_market_impact":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("depth_10bps","depth_25bps","impact_cost_stress")}, "structural_mutation_allowed": False}
    if name == "derivatives_positioning":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("futures_oi","basis","rollover","iv_percentile","skew","pcr")}, "structural_mutation_allowed": False}
    if name == "slb_short_interest":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("borrow_rate","lending_quantity","squeeze_risk")}, "structural_mutation_allowed": False}
    if name == "insider_block_activity":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("promoter_purchases","promoter_sales","bulk_deals","block_deals")}, "structural_mutation_allowed": False}
    if name == "debt_maturity_ladder":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("due_12m_cr","due_24m_cr","due_36m_cr","refinancing_dependency_pct","weighted_avg_maturity_years")}, "structural_mutation_allowed": False}
    if name == "credit_rating_trajectory":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("current_rating","outlook","rating_change_12m","rating_change_36m","watch_status")}, "structural_mutation_allowed": False}
    if name == "consensus_revision_momentum":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("eps_revision_30d_pct","eps_revision_90d_pct","estimate_dispersion_pct","revision_breadth_pct")}, "structural_mutation_allowed": False}
    if name == "earnings_surprise_history":
        return {"status": "COMPUTED_VALID", **{k: data.get(k) for k in ("revenue_surprise_avg_pct","ebitda_surprise_avg_pct","pat_surprise_avg_pct","positive_surprise_rate")}, "structural_mutation_allowed": False}
    if name == "forecast_calibration_statistics":
        return {**forecast_calibration_statistics(data if isinstance(data, list) else data.get("records", [])), "structural_mutation_allowed": False}
    if name == "metric_level_data_lineage":
        return {"status": "COMPUTED_VALID", "records": data, "structural_mutation_allowed": False}
    return {"status": "NOT_AVAILABLE", "structural_mutation_allowed": False}


def _forecast_state(payload: Mapping[str, Any]) -> Dict[str, Any]:
    anchors = [
        payload.get("historical"), payload.get("management_guidance"), payload.get("capacity_orderbook"),
        payload.get("industry"), payload.get("consensus"),
    ]
    if all(a is not None for a in anchors):
        return {"status": "COMPUTED_VALID", "anchors": ["historical","management_guidance","capacity_orderbook","industry","consensus"]}
    return {"status": "SOURCE_NOT_AVAILABLE", "anchors_present": sum(a is not None for a in anchors), "required": 5}


def _scenario_state(payload: Mapping[str, Any]) -> Dict[str, Any]:
    scenarios = payload.get("scenarios") or []
    if not scenarios:
        return {"status": "NOT_AVAILABLE", "probability_sum": None, "probability_gate": "BLOCKED"}
    probs = [(_num(s.get("probability")) or 0.0) for s in scenarios]
    total = round(sum(probs), 8)
    gate = "PASS" if abs(total - 100.0) < 1e-6 else "BLOCKED"
    return {"status": "COMPUTED_VALID" if gate == "PASS" else "BLOCKED", "probability_sum": total, "probability_gate": gate, "scenarios": deepcopy(scenarios)}



_SECTION_INPUT_MAP = {
    "Research Manifest & data cutoff": ("research_manifest", "data_cutoff"),
    "90-Second PM Dashboard": ("pm_dashboard", "dashboard"),
    "Historical share-price/event attribution": ("price_event_attribution", "historical_share_price"),
    "Business model & value chain": ("business",),
    "Economic driver tree": ("driver_tree", "economic_driver_tree"),
    "Industry structure & competitive positioning": ("industry", "competitive_positioning", "sector"),
    "Moat durability": ("moat",),
    "Peer selection & relative comparison": ("peers", "peer_comparison"),
    "Product/customer/supplier/geography concentration": ("concentration",),
    "Pipeline, capacity and future growth visibility": ("pipeline", "capacity", "order_book"),
    "Historical business performance": ("fundamental", "financial"),
    "Margins, working capital and cash conversion": ("financial", "margins_working_capital"),
    "Earnings-quality bridge": ("earnings_quality",),
    "ROCE, Incremental ROIC and reinvestment": ("roic", "returns_on_capital"),
    "Analyst Q&A and management commentary": ("management", "analyst_qa", "management_commentary"),
    "Management/promoter track record": ("management", "promoter"),
    "Walk-the-Talk scorecard": ("management_walk_the_talk", "walk_the_talk", "management"),
    "Capital allocation": ("capital_allocation",),
    "Forensic financial audit": ("forensic",),
    "Auditor/RPT/subsidiary/governance audit": ("governance", "audit", "subsidiaries", "related_party_transactions"),
    "Shareholding and institutional activity": ("shareholding", "holdings", "institutional_activity"),
    "Guidance and future outlook": ("guidance", "outlook", "management_guidance"),
    "Consensus and variant perception": ("consensus", "variant_perception"),
    "Growth trigger engine": ("catalyst", "growth_triggers", "triggers"),
    "Driver-based forecast": ("forecast", "forecast_model"),
    "Bear/Base/Bull scenarios and probabilities": ("scenarios",),
    "Valuation triangulation": ("valuation", "valuation_methods"),
    "Reverse DCF / what is priced in": ("reverse_dcf", "valuation"),
    "Risks and thesis breakers": ("risks", "thesis_breakers", "stress"),
    "Next-four-quarter monitorables": ("monitorables", "next_four_quarters"),
    "Evidence/confidence scores": ("sources", "claims"),
    "Quality-gate results": ("quality_gate",),
    "Locked Research Record reference / delta versus prior lock": ("locked_research_record", "delta"),
}

def _present(value: Any) -> bool:
    if value is None or value == "":
        return False
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True

def _section_status(payload: Mapping[str, Any], keys: Sequence[str], computed_override: Optional[str] = None) -> str:
    for key in keys:
        if key in payload and _present(payload.get(key)):
            value = payload.get(key)
            if isinstance(value, Mapping) and str(value.get("status") or "").upper() in {
                "SOURCE_NOT_AVAILABLE", "INSUFFICIENT_HISTORY", "DEPENDENCY_MISSING", "VALIDATION_FAILED", "NOT_APPLICABLE", "SUPPRESSED", "BLOCKED"
            }:
                return str(value.get("status")).upper()
            return computed_override or "COMPUTED_VALID"
    return "NOT_AVAILABLE"

def _build_research_record(payload: Mapping[str, Any], quality_gate_status: str, locked_record: Mapping[str, Any], delta_state: Mapping[str, Any]) -> Dict[str, Any]:
    sections = []
    for ordinal, name in enumerate(FULL_RESEARCH_MEMO_ORDER, 1):
        keys = _SECTION_INPUT_MAP.get(name, ())
        status = _section_status(payload, keys)
        if name == "Quality-gate results":
            status = quality_gate_status
        elif name == "Locked Research Record reference / delta versus prior lock":
            status = "COMPUTED_VALID" if locked_record else "NOT_AVAILABLE"
            if delta_state.get("prior_lock_present") and delta_state.get("status") not in {"NOT_EVALUATED", "COMPUTED_VALID"}:
                status = str(delta_state.get("status")).upper()
        sections.append({
            "ordinal": ordinal,
            "name": name,
            "status": status,
            "source_fields": list(keys),
            "structural_mutation_allowed": False,
        })
    valid_count = sum(1 for x in sections if x["status"] == "COMPUTED_VALID")
    return {
        "engine_version": ENGINE_VERSION,
        "framework_version": FRAMEWORK_VERSION,
        "section_count": len(sections),
        "sections": sections,
        "computed_sections": valid_count,
        "coverage_pct": round((valid_count / len(sections)) * 100.0, 2) if sections else 0.0,
        "optional_module_count": len(OPTIONAL_MODULES),
        "optional_module_names": list(OPTIONAL_MODULES),
        "structural_mutation_allowed": False,
    }

def run_ier_v2(payload: Mapping[str, Any], prior: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    payload = deepcopy(dict(payload or {}))
    manifest = payload.get("research_manifest") or {}
    claims = payload.get("claims") or []
    sources = payload.get("sources") or []
    cutoff = manifest.get("data_cutoff") or payload.get("data_cutoff")
    hierarchy = validate_source_hierarchy(sources)
    typing = validate_claim_typing(claims)
    pit = enforce_pit_cutoff(sources + claims, cutoff)
    sponsorship = institutional_sponsorship_proxy(payload)
    order_flow = order_flow_engine(payload.get("order_flow") or {})
    optionals = {k: _optional_module(k, payload) for k in OPTIONAL_MODULES}
    forecast = _forecast_state(payload.get("forecast") or payload)
    scenarios = _scenario_state(payload)
    valuation = payload.get("valuation_methods") or []
    valuation_state = {"status": "COMPUTED_VALID" if len(valuation) >= 2 else "SOURCE_NOT_AVAILABLE", "methods": deepcopy(valuation)}
    quality_gate = "PASS" if hierarchy["status"] == "PASS" and typing["status"] == "PASS" and pit["status"] in {"PASS", "UNTESTABLE"} else "BLOCKED"
    locked = {
        "engine_version": ENGINE_VERSION,
        "framework_version": FRAMEWORK_VERSION,
        "structural_mutation_allowed": False,
        "research_hash": _hash_obj({"payload": payload, "prior": prior}),
        "lock_status": "LOCKED" if quality_gate == "PASS" else "BLOCKED",
    }
    return {
        "engine_version": ENGINE_VERSION,
        "framework_version": FRAMEWORK_VERSION,
        "source_doc_sha256": SOURCE_DOC_SHA256,
        "generated_at": _now(),
        "structural_mutation_allowed": STRUCTURAL_MUTATION_ALLOWED,
        "source_hierarchy_validation": hierarchy,
        "claim_typing_validation": typing,
        "point_in_time_cutoff": pit,
        "research_manifest": manifest,
        "institutional_sponsorship_proxy": sponsorship,
        "order_flow_engine": order_flow,
        "business": payload.get("business") or {"status": "NOT_AVAILABLE"},
        "fundamental": payload.get("fundamental") or {"status": "NOT_AVAILABLE"},
        "financial": payload.get("financial") or {"status": "NOT_AVAILABLE"},
        "management_walk_the_talk": payload.get("management") or {"status": "NOT_AVAILABLE"},
        "forensic": payload.get("forensic") or {"status": "NOT_AVAILABLE"},
        "forecast_model": forecast,
        "catalyst": payload.get("catalyst") or {"status": "NOT_AVAILABLE"},
        "variant_perception": payload.get("variant_perception") or {"status": "NOT_AVAILABLE"},
        "scenarios": scenarios,
        "valuation": valuation_state,
        "sector_adapter": payload.get("sector") if payload.get("sector") in SECTOR_ADAPTERS else "NOT_AVAILABLE",
        "peer_selection": [peer_similarity_and_tiering(x) for x in (payload.get("peers") or [])],
        "optional_modules": optionals,
        "quality_gate": {"status": quality_gate},
        "locked_research_record": locked,
        "delta": {"status": "NOT_EVALUATED", "prior_lock_present": bool(prior)},
        "outcome_evaluation": {"status": "NOT_EVALUATED"},
        "full_research_memo_order": list(FULL_RESEARCH_MEMO_ORDER),
        "research_record": _build_research_record(payload, quality_gate, locked, {"status": "NOT_EVALUATED", "prior_lock_present": bool(prior)}),
        "optional_module_record": [
            {"name": name, **dict(optionals.get(name) or {})} for name in OPTIONAL_MODULES
        ],
        "implementation_contract": {
            "no_skip": True, "no_reorder": True, "no_silent_substitution": True,
            "structural_authority": "canonical_neowave_only",
        },
    }


def run(payload: Mapping[str, Any], prior: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    return run_ier_v2(payload, prior=prior)
