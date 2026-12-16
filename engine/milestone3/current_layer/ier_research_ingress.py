from __future__ import annotations

"""IER-RESEARCH-INGRESS-1.0 — Windows-local stock-bound canonical IER ingress."""

import base64
import datetime as dt
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

SCHEMA = "NEOWAVE_IER_CANONICAL_RESEARCH_INPUT"
SCHEMA_VERSION = "1.0.0"
FORBIDDEN_STRUCTURAL_KEYS = {
    "canonical_structural_state",
    "primary_wave_count",
    "structural_levels",
    "SCG_state",
    "LEVEL_LOCK",
}
REQUIRED_MEMO_SECTIONS = [
    "01_research_manifest_and_data_cutoff",
    "02_pm_dashboard",
    "03_historical_share_price_and_event_attribution",
    "04_business_model_and_value_chain",
    "05_economic_driver_tree",
    "06_industry_structure_and_competitive_positioning",
    "07_moat_durability",
    "08_peer_selection_and_relative_comparison",
    "09_product_customer_supplier_geography_concentration",
    "10_pipeline_capacity_and_future_growth_visibility",
    "11_historical_business_performance",
    "12_margins_working_capital_and_cash_conversion",
    "13_earnings_quality_bridge",
    "14_roce_incremental_roic_and_reinvestment",
    "15_analyst_qa_and_management_commentary",
    "16_management_promoter_track_record",
    "17_walk_the_talk_scorecard",
    "18_capital_allocation",
    "19_forensic_financial_audit",
    "20_auditor_rpt_subsidiary_governance_audit",
    "21_shareholding_and_institutional_activity",
    "22_guidance_and_future_outlook",
    "23_consensus_and_variant_perception",
    "24_growth_trigger_engine",
    "25_driver_based_forecast",
    "26_bear_base_bull_scenarios",
    "27_valuation_triangulation",
    "28_reverse_valuation_what_is_priced_in",
    "29_risks_and_thesis_breakers",
    "30_next_four_quarter_monitorables",
    "31_evidence_and_confidence_scores",
    "32_quality_gate_results",
    "33_locked_research_record",
]


def _safe(value: str, limit: int = 80) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]", "_", str(value or "").strip().upper())
    return value[:limit] or "UNKNOWN"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def canonical_json_hash(payload: Mapping[str, Any]) -> str:
    obj = dict(payload)
    obj.pop("content_hash_sha256", None)
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _walk_for_forbidden(obj: Any, found: set[str] | None = None) -> set[str]:
    if found is None:
        found = set()
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            if str(k) in FORBIDDEN_STRUCTURAL_KEYS:
                found.add(str(k))
            _walk_for_forbidden(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _walk_for_forbidden(item, found)
    return found


def validate_canonical(payload: Mapping[str, Any], exchange: str, symbol: str) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    payload = dict(payload or {})
    ex = _safe(exchange, 12)
    sym = _safe(symbol, 32)

    if payload.get("schema") != SCHEMA:
        errors.append("SCHEMA_MISMATCH")
    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append("SCHEMA_VERSION_UNSUPPORTED")
    identity = payload.get("canonical_identity") or {}
    ingress = payload.get("ingress_contract") or {}
    manifest = payload.get("research_manifest") or {}
    research = payload.get("institutional_research") or {}
    memo = research.get("memo_sections") if isinstance(research, Mapping) else None

    if identity.get("structural_mutation_allowed") is not False:
        errors.append("STRUCTURAL_MUTATION_MUST_BE_FALSE")
    if identity.get("research_mutation_allowed") is not False:
        errors.append("RESEARCH_MUTATION_MUST_BE_FALSE")
    if ingress.get("intended_controller_field") != "institutional_research":
        errors.append("CONTROLLER_FIELD_MUST_BE_INSTITUTIONAL_RESEARCH")
    if ingress.get("prior_lock_field") != "prior_institutional_research":
        errors.append("PRIOR_LOCK_FIELD_MISMATCH")
    if not isinstance(ingress.get("must_not_mutate"), list):
        errors.append("MUST_NOT_MUTATE_CONTRACT_MISSING")

    mex = _safe(manifest.get("exchange"), 12)
    mticker = _safe(manifest.get("ticker"), 32)
    if mex != ex:
        errors.append(f"EXCHANGE_MISMATCH:{mex or 'MISSING'}->{ex}")
    if mticker != sym:
        errors.append(f"TICKER_MISMATCH:{mticker or 'MISSING'}->{sym}")

    if not isinstance(memo, Mapping):
        errors.append("MEMO_SECTIONS_MISSING")
    else:
        actual = list(memo.keys())
        missing = [x for x in REQUIRED_MEMO_SECTIONS if x not in memo]
        extra = [x for x in actual if x not in REQUIRED_MEMO_SECTIONS]
        if missing:
            errors.append("MISSING_MEMO_SECTIONS:" + ",".join(missing))
        if extra:
            errors.append("UNEXPECTED_MEMO_SECTIONS:" + ",".join(extra))
        if actual != REQUIRED_MEMO_SECTIONS:
            errors.append("MEMO_SECTION_ORDER_MISMATCH")

    if not isinstance(research.get("framework_version"), str):
        errors.append("FRAMEWORK_VERSION_MISSING")
    if not isinstance(research.get("final_judgments"), Mapping):
        errors.append("FINAL_JUDGMENTS_MISSING")

    forbidden = sorted(_walk_for_forbidden(payload))
    if forbidden:
        errors.append("PROTECTED_STRUCTURAL_FIELDS_PRESENT:" + ",".join(forbidden))

    declared = str(payload.get("content_hash_sha256") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", declared):
        errors.append("CONTENT_HASH_MISSING_OR_INVALID")
    computed = canonical_json_hash(payload)
    if declared and declared.lower() != computed.lower():
        # Existing canonical research packs may have been hashed using a prior
        # canonicalization routine. Preserve the supplied immutable hash but make
        # the mismatch visible rather than silently treating it as verified.
        warnings.append("DECLARED_CONTENT_HASH_DIFFERS_FROM_LOCAL_CANONICALIZATION")

    return {
        "status": "PASS" if not errors else "BLOCKED",
        "errors": errors,
        "warnings": warnings,
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "exchange": ex,
        "symbol": sym,
        "memo_section_count": len(memo) if isinstance(memo, Mapping) else 0,
        "declared_content_hash": declared or None,
        "local_canonicalization_hash": computed,
        "structural_mutation_allowed": False,
        "research_mutation_allowed": False,
        "validated_at": utc_now(),
    }


def _extract_json_from_zip(blob: bytes) -> tuple[bytes, str]:
    with tempfile.TemporaryDirectory(prefix="neowave_ier_") as td:
        zpath = Path(td) / "input.zip"
        zpath.write_bytes(blob)
        with zipfile.ZipFile(zpath) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir() and i.filename.lower().endswith(".json")]
            if len(infos) != 1:
                raise ValueError("IER ZIP must contain exactly one canonical JSON document")
            info = infos[0]
            if info.file_size > 12 * 1024 * 1024:
                raise ValueError("IER canonical JSON exceeds the local upload limit")
            name = Path(info.filename).name
            return zf.read(info), name


def decode_upload(blob: bytes, filename: str) -> tuple[bytes, str, str]:
    lower = str(filename or "").lower()
    if lower.endswith(".zip") or blob[:4] == b"PK\x03\x04":
        data, inner = _extract_json_from_zip(blob)
        return data, inner, "ZIP"
    return blob, Path(filename or "IER_CANONICAL.json").name, "JSON"


def ingest(root: Path, exchange: str, symbol: str, blob: bytes, filename: str, actor: str = "operator") -> dict[str, Any]:
    ex, sym = _safe(exchange, 12), _safe(symbol, 32)
    raw, source_name, source_kind = decode_upload(blob, filename)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"IER canonical JSON decode failed: {type(exc).__name__}") from exc
    if not isinstance(payload, dict):
        raise ValueError("IER canonical document must be a JSON object")
    validation = validate_canonical(payload, ex, sym)
    if validation["status"] != "PASS":
        raise ValueError(json.dumps(validation, ensure_ascii=False))

    store = root / "data" / "institutional_research" / ex / sym
    source_dir = store / "SOURCE_ORIGINAL"
    store.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    current = store / "CURRENT.json"
    prior = store / "PRIOR.json"
    status_path = store / "STATUS.json"
    raw_sha = hashlib.sha256(raw).hexdigest()

    prior_lock_id = None
    previous_hash = None
    if current.exists():
        previous = json.loads(current.read_text(encoding="utf-8"))
        prior_lock_id = ((previous.get("lock") or {}).get("lock_id") if isinstance(previous, dict) else None)
        previous_hash = hashlib.sha256(current.read_bytes()).hexdigest()
        shutil.copy2(current, prior)

    current.write_bytes(raw)
    stamped = re.sub(r"[^A-Za-z0-9._-]", "_", f"{dt.datetime.now().strftime('%Y%m%dT%H%M%S')}_{source_name}")[:180]
    (source_dir / stamped).write_bytes(raw)
    lock_id = ((payload.get("lock") or {}).get("lock_id"))
    status = {
        "status": "CURRENT_LOCKED_CANONICAL",
        "exchange": ex,
        "symbol": sym,
        "lock_id": lock_id,
        "prior_lock_id": prior_lock_id,
        "current_sha256": hashlib.sha256(current.read_bytes()).hexdigest(),
        "uploaded_source_sha256": raw_sha,
        "source_filename": source_name,
        "source_kind": source_kind,
        "actor": actor,
        "uploaded_at": utc_now(),
        "memo_section_count": validation["memo_section_count"],
        "validation": validation,
        "structural_mutation_allowed": False,
    }
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "status": status["status"],
        "exchange": ex,
        "symbol": sym,
        "lock_id": lock_id,
        "prior_lock_id": prior_lock_id,
        "source_kind": source_kind,
        "filename": source_name,
        "sha256": raw_sha,
        "memo_section_count": validation["memo_section_count"],
        "warnings": validation["warnings"],
        "store_path": str(store),
        "prior_created": bool(prior_lock_id),
        "structural_mutation_allowed": False,
    }


def status(root: Path, exchange: str, symbol: str) -> dict[str, Any]:
    ex, sym = _safe(exchange, 12), _safe(symbol, 32)
    store = root / "data" / "institutional_research" / ex / sym
    out = {
        "exchange": ex,
        "symbol": sym,
        "status": "SOURCE_NOT_AVAILABLE",
        "current_present": False,
        "prior_present": False,
        "structural_mutation_allowed": False,
    }
    sp = store / "STATUS.json"
    if sp.exists():
        try:
            out.update(json.loads(sp.read_text(encoding="utf-8")))
        except Exception:
            out["status"] = "STATUS_READ_ERROR"
    out["current_present"] = (store / "CURRENT.json").exists()
    out["prior_present"] = (store / "PRIOR.json").exists()
    return out
