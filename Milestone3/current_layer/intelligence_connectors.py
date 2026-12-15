from __future__ import annotations

"""Source-gated Sector, Financial and Research adapters for the NEOWAVE terminal.

Adapters are intentionally provider-agnostic: production connectors inject a callable
that returns a provider payload. No web scraping, guessing, or fabricated values are
allowed. Every normalized module carries provenance and a validation status.
"""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Optional, Sequence
import copy, hashlib, json, math

VALID_STATUSES = {"COMPUTED_VALID", "SOURCE_NOT_AVAILABLE", "INSUFFICIENT_HISTORY",
                  "DEPENDENCY_MISSING", "VALIDATION_FAILED", "SUPPRESSED", "NOT_APPLICABLE"}
AUTHORIZED_MODES = {"OFFICIAL_EXCHANGE", "LICENSED_API", "AUTHORIZED_EXPORT",
                    "USER_SUPPLIED_EXPORT", "MANUAL_VERIFIED", "INTERNAL_RESEARCH_PIPELINE"}
PROHIBITED_MODES = {"SCRAPE", "WEB_SCRAPE", "SYSTEMATIC_WEBSITE_COLLECTION", "UNAUTHORIZED_AUTOMATION"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _num(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        if isinstance(v, str):
            v = v.strip().replace(",", "").replace("₹", "")
            if v.lower() in {"na", "n/a", "null", "none", "-"}:
                return None
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _hash_payload(payload: Mapping[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _freshness(meta: Mapping[str, Any], max_age_days: Optional[int]) -> tuple[bool, Optional[float], Optional[str]]:
    if max_age_days is None:
        return True, None, None
    raw = meta.get("retrieved_at") or meta.get("as_of")
    if not raw:
        return False, None, "retrieved_at/as_of missing"
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds() / 86400
        return age <= max_age_days, age, None if age <= max_age_days else f"stale:{age:.2f}d>{max_age_days}d"
    except Exception as exc:
        return False, None, f"invalid timestamp:{exc}"


def _validate_meta(payload: Mapping[str, Any], *, max_age_days: Optional[int] = None) -> tuple[dict[str, Any], list[str]]:
    meta = dict(payload.get("source") or payload.get("meta") or {})
    mode = str(meta.get("acquisition_mode") or meta.get("mode") or "").upper()
    errors: list[str] = []
    if mode in PROHIBITED_MODES:
        errors.append(f"prohibited_acquisition_mode:{mode}")
    elif mode not in AUTHORIZED_MODES:
        errors.append("authorized_acquisition_mode_required")
    if meta.get("authorized_use") is False:
        errors.append("source_not_authorized")
    fresh, age, ferr = _freshness(meta, max_age_days)
    if ferr:
        errors.append(ferr)
    meta.setdefault("source_name", "UNSPECIFIED")
    meta.setdefault("provider", meta.get("source_name"))
    meta.setdefault("retrieved_at", _now())
    meta["acquisition_mode"] = mode
    meta["age_days"] = age
    meta["payload_sha256"] = _hash_payload(payload)
    return meta, errors


def _result(module: str, status: str, *, data: Optional[Mapping[str, Any]] = None,
            provenance: Optional[Mapping[str, Any]] = None, errors: Sequence[str] = ()) -> dict[str, Any]:
    assert status in VALID_STATUSES
    return {"module": module, "status": status, "data": copy.deepcopy(dict(data or {})),
            "source_provenance": copy.deepcopy(dict(provenance or {})),
            "validation_errors": list(errors), "structural_mutation_allowed": False,
            "validated_at": _now()}


@dataclass(frozen=True)
class AdapterSpec:
    name: str
    module: str
    acquisition_mode: str
    enabled: bool = True
    freshness_days: Optional[int] = None


class IntelligenceAdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, tuple[AdapterSpec, Callable[[str], Mapping[str, Any]]]] = {}

    def register(self, spec: AdapterSpec, fetcher: Callable[[str], Mapping[str, Any]]) -> None:
        self._adapters[spec.name] = (spec, fetcher)

    def resolve(self, name: str) -> Optional[tuple[AdapterSpec, Callable[[str], Mapping[str, Any]]]]:
        return self._adapters.get(name)

    def manifest(self) -> list[dict[str, Any]]:
        return [asdict(s) for s, _ in self._adapters.values()]


def resolve_sector_identity(symbol: str, payload: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    p = dict(payload or {})
    mode = str(p.get("acquisition_mode") or p.get("mode") or "").upper()
    if mode and mode not in AUTHORIZED_MODES:
        return _result("sector_resolver", "VALIDATION_FAILED", errors=[f"invalid_acquisition_mode:{mode}"])
    sector = p.get("sector") or p.get("industry")
    if not sector:
        return _result("sector_resolver", "SOURCE_NOT_AVAILABLE", errors=["sector_identity_source_missing"])
    return _result("sector_resolver", "COMPUTED_VALID", data={
        "symbol": symbol.upper(), "sector": sector, "industry": p.get("industry"),
        "sector_index": p.get("sector_index") or p.get("benchmark_symbol"),
        "peer_symbols": [str(x).upper() for x in p.get("peer_symbols", [])],
    }, provenance=p.get("source") or p.get("meta") or {})


def validate_sector_payload(symbol: str, payload: Optional[Mapping[str, Any]], *, max_age_days: Optional[int] = 30) -> dict[str, Any]:
    if not payload:
        return _result("sector_intelligence", "SOURCE_NOT_AVAILABLE", errors=["adapter_returned_no_payload"])
    meta, errors = _validate_meta(payload, max_age_days=max_age_days)
    if errors:
        return _result("sector_intelligence", "VALIDATION_FAILED", provenance=meta, errors=errors)
    sector = payload.get("sector") or {}
    if not isinstance(sector, Mapping):
        return _result("sector_intelligence", "VALIDATION_FAILED", provenance=meta, errors=["sector_not_mapping"])
    required = ["name", "industry", "sector_index"]
    missing = [x for x in required if not sector.get(x)]
    if missing:
        return _result("sector_intelligence", "VALIDATION_FAILED", provenance=meta, errors=[f"missing:{x}" for x in missing])
    peers = payload.get("peers") or []
    if not isinstance(peers, Sequence) or isinstance(peers, (str, bytes)):
        return _result("sector_intelligence", "VALIDATION_FAILED", provenance=meta, errors=["peers_not_sequence"])
    return _result("sector_intelligence", "COMPUTED_VALID", data={
        "sector": sector.get("name"), "industry": sector.get("industry"),
        "sector_index": sector.get("sector_index"),
        "peer_symbols": [str(x.get("symbol", "")).upper() for x in peers if isinstance(x, Mapping)],
        "sector_returns": copy.deepcopy(payload.get("sector_returns") or {}),
        "relative_strength": copy.deepcopy(payload.get("relative_strength") or {}),
        "breadth": copy.deepcopy(payload.get("breadth") or {}),
        "facts": copy.deepcopy(payload.get("facts") or []),
    }, provenance=meta)


def normalize_financial_period(row: Mapping[str, Any]) -> tuple[Optional[dict[str, Any]], list[str]]:
    required_period = row.get("period") or row.get("period_end")
    if not required_period:
        return None, ["period_missing"]
    out = {"period": str(required_period), "period_end": row.get("period_end") or str(required_period),
           "currency": str(row.get("currency") or "").upper(),
           "unit": str(row.get("unit") or "").upper()}
    fields = ["revenue", "ebitda", "ebit", "pat", "eps", "operating_cash_flow", "free_cash_flow",
              "total_debt", "cash", "receivables", "inventory", "share_count"]
    for f in fields:
        out[f] = _num(row.get(f))
    out["audited"] = bool(row.get("audited"))
    out["filing_date"] = row.get("filing_date")
    out["document_id"] = row.get("document_id")
    errors=[]
    if out["currency"] != "INR": errors.append("currency_missing_or_not_INR")
    if not out["unit"]: errors.append("unit_missing")
    if row.get("restated") and not row.get("restatement_reference"):
        errors.append("restatement_reference_missing")
    return out, errors


def validate_financial_payload(symbol: str, payload: Optional[Mapping[str, Any]], *, max_age_days: Optional[int] = 450) -> dict[str, Any]:
    if not payload:
        return _result("financial", "SOURCE_NOT_AVAILABLE", errors=["financial_adapter_returned_no_payload"])
    meta, errors = _validate_meta(payload, max_age_days=max_age_days)
    periods = payload.get("periods") or payload.get("statements") or []
    if not isinstance(periods, Sequence) or isinstance(periods, (str, bytes)):
        errors.append("periods_not_sequence")
        periods=[]
    norm=[]; seen=set()
    for row in periods:
        if not isinstance(row, Mapping):
            errors.append("period_row_not_mapping"); continue
        item, row_errors = normalize_financial_period(row)
        errors.extend(row_errors)
        if item:
            key=(item["period_end"], item.get("filing_date"), item.get("document_id"))
            if key in seen: errors.append(f"duplicate_period:{item['period_end']}")
            seen.add(key); norm.append(item)
    if errors:
        return _result("financial", "VALIDATION_FAILED", data={"periods": norm}, provenance=meta, errors=errors)
    if not norm:
        return _result("financial", "INSUFFICIENT_HISTORY", provenance=meta, errors=["no_valid_periods"])
    return _result("financial", "COMPUTED_VALID", data={"symbol":symbol.upper(),"periods":norm}, provenance=meta)

RESEARCH_MODULES = ["research_business","research_management","research_forensic","research_macro",
                    "research_catalyst","research_stress","research_valuation"]


def validate_research_payload(module: str, payload: Optional[Mapping[str, Any]], *, max_age_days: Optional[int] = 365) -> dict[str, Any]:
    if module not in RESEARCH_MODULES:
        return _result(module, "NOT_APPLICABLE", errors=["unknown_research_module"])
    if not payload:
        return _result(module, "SOURCE_NOT_AVAILABLE", errors=["research_adapter_returned_no_payload"])
    meta, errors = _validate_meta(payload, max_age_days=max_age_days)
    items = payload.get("items") or payload.get("claims") or []
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        errors.append("items_not_sequence"); items=[]
    normalized=[]
    for item in items:
        if not isinstance(item, Mapping):
            errors.append("claim_not_mapping"); continue
        claim=item.get("claim")
        evidence=item.get("evidence") or []
        if not claim: errors.append("claim_missing"); continue
        if not isinstance(evidence, Sequence) or isinstance(evidence, (str, bytes)) or not evidence:
            errors.append(f"evidence_missing:{claim}"); continue
        valid_evidence=[]
        for e in evidence:
            if not isinstance(e, Mapping):
                errors.append(f"evidence_invalid:{claim}"); continue
            if not e.get("source_type") or not e.get("document_date"):
                errors.append(f"evidence_provenance_incomplete:{claim}"); continue
            valid_evidence.append({k:copy.deepcopy(v) for k,v in e.items()})
        if valid_evidence: normalized.append({"claim":str(claim),"evidence":valid_evidence,
                                                "confidence":_num(item.get("confidence")),
                                                "freshness":item.get("freshness")})
    if errors:
        return _result(module, "VALIDATION_FAILED", data={"items":normalized}, provenance=meta, errors=errors)
    return _result(module, "COMPUTED_VALID", data={"items":normalized}, provenance=meta)


def suppress_if_unsupported(result: Mapping[str, Any]) -> dict[str, Any]:
    r=copy.deepcopy(dict(result))
    if r.get("status") != "COMPUTED_VALID":
        r["suppressed"] = True
        r["display_status"] = "SUPPRESSED"
        r["status_before_suppression"] = r.get("status")
        r["status"] = "SUPPRESSED"
    else:
        r["suppressed"] = False
        r["display_status"] = "COMPUTED_VALID"
    return r


class IntelligenceOrchestrator:
    """Runs only adapters with valid evidence and returns explicit suppression states."""
    def __init__(self, registry: Optional[IntelligenceAdapterRegistry] = None):
        self.registry = registry or IntelligenceAdapterRegistry()

    def run(self, symbol: str, *, sector_payload: Optional[Mapping[str, Any]]=None,
            financial_payload: Optional[Mapping[str, Any]]=None,
            research_payloads: Optional[Mapping[str, Mapping[str, Any]]]=None) -> dict[str, Any]:
        sector=validate_sector_payload(symbol, sector_payload)
        financial=validate_financial_payload(symbol, financial_payload)
        research={m:validate_research_payload(m,(research_payloads or {}).get(m)) for m in RESEARCH_MODULES}
        outputs={"symbol":symbol.upper(),"sector_intelligence":suppress_if_unsupported(sector),
                 "financial":suppress_if_unsupported(financial),
                 "financial_periods":suppress_if_unsupported(financial),
                 **{m:suppress_if_unsupported(r) for m,r in research.items()}}
        return {"status":"COMPUTED_VALID" if any(v.get("display_status")=="COMPUTED_VALID" for v in outputs.values() if isinstance(v,Mapping)) else "SOURCE_NOT_AVAILABLE",
                "outputs":outputs,"structural_mutation_allowed":False,
                "provenance_policy":"SOURCE-GATED; supporting evidence only; never mutates canonical structure."}
