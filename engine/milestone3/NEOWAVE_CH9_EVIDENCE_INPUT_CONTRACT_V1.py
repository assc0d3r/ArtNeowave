#!/usr/bin/env python3
"""NEOWAVE Chapter 9 Evidence Input Contract 1.1.

Strict, candidate-specific, content-bound bridge for CH3-CH8, OHLC and pivot
lineage. Content hashes are not provider authentication. Authentication is
accepted only from approved release-pinned trust roots.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import math
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Optional

SCHEMA = "CH9_EVIDENCE_INPUT_1_2"
CONTRACT_VERSION = "1.2"
MEASURED_SCHEMA = "CH9_MEASURED_EVIDENCE_1_0"
CH3_CH5_SCHEMA = "NEOWAVE_CH3_CH4_CH5_IMMUTABLE_CANDIDATE_IDENTITY_V1"
CH6_RECEIPT_SCHEMA = "CH7_APPLICABLE_CH6_EVIDENCE_RECEIPT_V1"
CH7_TREE_SCHEMA = "NEOWAVE_CH7_VERIFIED_STRUCTURE_TREE_V1"
CH8_ENGINE_PREFIX = "CH8-"
MDA_RECEIPT_SCHEMA = "CH6_INDEPENDENT_REPLAY_FIXTURE_V1"
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_TIMEFRAMES = frozenset({"5M", "15M", "30M", "1H", "3H", "1D", "1W", "1M"})
REQUIRED_SIGNATURE_ROLES = ("MARKET_DATA_PROVIDER", "INDEPENDENT_CH6_ADJUDICATOR")


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      default=str, ensure_ascii=True, allow_nan=False).encode("utf-8")


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def valid_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA_RE.fullmatch(value.lower()))


def _instant(value: Any) -> Optional[dt.datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.timezone.utc)


def _safe_number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _load_ch7(ch7_engine_path: Optional[str] = None):
    import importlib.util
    path = Path(ch7_engine_path) if ch7_engine_path else Path(__file__).with_name("NEOWAVE_CH7_CONCLUSIONS_ENGINE_V1.py")
    name = "neowave_ch7_evidence_contract_validator"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError("CH7_IDENTITY_VALIDATOR_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _normalize_bars(bars: Any) -> Optional[list[dict[str, Any]]]:
    if not isinstance(bars, (list, tuple)) or not bars:
        return None
    normalized: list[dict[str, Any]] = []
    prev_index = None
    prev_timestamp = None
    for raw in bars:
        if not isinstance(raw, Mapping):
            return None
        raw_index = _safe_number(raw.get("bar_index", raw.get("index")))
        stamp = _instant(raw.get("timestamp_utc", raw.get("timestamp")))
        values = [_safe_number(raw.get(key)) for key in ("open", "high", "low", "close")]
        if raw_index is None or not raw_index.is_integer() or stamp is None or any(x is None for x in values):
            return None
        o, h, low, close = values
        if h < low or h < max(o, close) or low > min(o, close):
            return None
        index = int(raw_index)
        stamp_text = stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")
        if prev_index is not None and index != prev_index + 1:
            return None
        if prev_timestamp is not None and stamp <= prev_timestamp:
            return None
        normalized.append({"bar_index": index, "timestamp_utc": stamp_text,
                           "open": o, "high": h, "low": low, "close": close})
        prev_index, prev_timestamp = index, stamp
    return normalized


def _validate_pivot_lineage(pivot_ledger: Any, declared_hash: Any, endpoints: Any,
                            bars: list[dict[str, Any]], cutoff: dt.datetime) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    if not isinstance(pivot_ledger, list) or not pivot_ledger:
        return {"status": "UNTESTABLE", "pivot_count": 0}, ["CH9_PIVOT_LEDGER_MISSING"]
    try:
        computed = sha256(pivot_ledger)
    except (TypeError, ValueError):
        return {"status": "FAILED_VALIDATION", "pivot_count": len(pivot_ledger)}, ["CH9_PIVOT_LEDGER_NOT_CANONICAL_JSON"]
    if not valid_sha(declared_hash) or computed != str(declared_hash).lower():
        errors.append("CH9_PIVOT_LEDGER_HASH_MISMATCH")
    pivot_by_id: dict[str, Mapping[str, Any]] = {}
    for index, pivot in enumerate(pivot_ledger):
        if not isinstance(pivot, Mapping):
            errors.append(f"CH9_PIVOT_ROW_{index}_NOT_A_MAPPING")
            continue
        pid = pivot.get("pivot_id")
        if not isinstance(pid, str) or not pid.strip():
            errors.append(f"CH9_PIVOT_ROW_{index}_ID_MISSING")
            continue
        if pid in pivot_by_id:
            errors.append(f"CH9_DUPLICATE_PIVOT_ID:{pid}")
            continue
        pivot_by_id[pid] = pivot
        stamp = _instant(pivot.get("timestamp"))
        price = _safe_number(pivot.get("price"))
        if stamp is None or price is None:
            errors.append(f"CH9_PIVOT_ROW_{index}_COORDINATE_INVALID")
        elif stamp > cutoff:
            errors.append(f"CH9_PIVOT_AFTER_IMMUTABLE_CUTOFF:{pid}")
    if not isinstance(endpoints, (Mapping, list, tuple)):
        errors.append("CH9_CANDIDATE_ENDPOINTS_MISSING")
        endpoint_rows = []
    elif isinstance(endpoints, Mapping):
        endpoint_rows = list(endpoints.items())
    else:
        endpoint_rows = [(None, row) for row in endpoints]
    seen_endpoint_ids = set()
    bars_by_time: dict[str, list[dict[str, Any]]] = {}
    for bar in bars:
        bars_by_time.setdefault(bar["timestamp_utc"], []).append(bar)
    aligned = 0
    for role, endpoint in endpoint_rows:
        if not isinstance(endpoint, Mapping):
            errors.append("CH9_ENDPOINT_NOT_A_MAPPING")
            continue
        pid = endpoint.get("pivot_id")
        if not isinstance(pid, str) or pid not in pivot_by_id:
            errors.append(f"CH9_ENDPOINT_PIVOT_NOT_IN_LEDGER:{pid}")
            continue
        if pid in seen_endpoint_ids:
            errors.append(f"CH9_DUPLICATE_ENDPOINT_PIVOT_ID:{pid}")
            continue
        seen_endpoint_ids.add(pid)
        source = pivot_by_id[pid]
        source_stamp = _instant(source.get("timestamp"))
        endpoint_stamp = _instant(endpoint.get("timestamp"))
        source_price = _safe_number(source.get("price"))
        endpoint_price = _safe_number(endpoint.get("price"))
        if source_stamp is None or endpoint_stamp is None or source_stamp != endpoint_stamp:
            errors.append(f"CH9_ENDPOINT_TIMESTAMP_MISMATCH:{pid}")
            continue
        if source_price is None or endpoint_price is None or not math.isclose(source_price, endpoint_price, rel_tol=0.0, abs_tol=1e-10):
            errors.append(f"CH9_ENDPOINT_PRICE_MISMATCH:{pid}")
            continue
        stamp_text = source_stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")
        matches = bars_by_time.get(stamp_text, [])
        if len(matches) != 1:
            errors.append(f"CH9_ENDPOINT_BAR_TIMESTAMP_NOT_UNIQUE:{pid}")
            continue
        bar = matches[0]
        if not (bar["low"] <= source_price <= bar["high"]):
            errors.append(f"CH9_ENDPOINT_PRICE_OUTSIDE_SOURCE_BAR:{pid}")
            continue
        if endpoint.get("bar_index", endpoint.get("index")) is not None:
            endpoint_index = _safe_number(endpoint.get("bar_index", endpoint.get("index")))
            if endpoint_index is None or int(endpoint_index) != bar["bar_index"]:
                errors.append(f"CH9_ENDPOINT_BAR_INDEX_MISMATCH:{pid}")
                continue
        aligned += 1
    return ({"status": "PASS" if not errors else "FAIL", "pivot_count": len(pivot_ledger),
             "endpoint_count": len(endpoint_rows), "aligned_endpoint_count": aligned,
             "pivot_ledger_sha256": computed, "endpoint_pivot_ids": sorted(seen_endpoint_ids),
             "authority": "CONTENT_BOUND_LINEAGE_NOT_PIVOT_DISCOVERY_AUTHORITY"}, errors)


def _external_replay_canonical_bytes(value: Any) -> bytes:
    # Exact encoding used by scripts/ch6_independent_replay.py.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _external_replay_sha(value: Any) -> str:
    return hashlib.sha256(_external_replay_canonical_bytes(value)).hexdigest()


def _verify_mda_receipt(receipt: Any, trust_roots: Any, *, expected: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the repository's existing CH6_INDEPENDENT_REPLAY_FIXTURE_V1 envelopes.

    This deliberately reuses the provider/adjudicator roles and signed payload
    semantics defined by scripts/ch6_independent_replay.py. No embedded key is
    trusted; only keys activated in qualification/CH6_EXTERNAL_TRUST_ROOTS.json.
    """
    errors: list[str] = []
    missing: list[str] = []
    if not isinstance(receipt, Mapping):
        return {"status": "UNTESTABLE", "verified": False,
                "errors": [], "missing": ["CH6_INDEPENDENT_REPLAY_FIXTURE_MISSING"],
                "authority": "NO_PROVIDER_AUTHENTICATION"}
    if receipt.get("schema") != MDA_RECEIPT_SCHEMA:
        return {"status": "FAILED_VALIDATION", "verified": False,
                "errors": ["MDA_RECEIPT_SCHEMA_MISMATCH_EXPECTED_CH6_INDEPENDENT_REPLAY_FIXTURE_V1"],
                "missing": [], "authority": "NOT_AUTHENTICATED"}

    provider = receipt.get("market_data_receipt")
    adjudicator = receipt.get("reference_label_receipt")
    candidate = receipt.get("candidate")
    if not isinstance(provider, Mapping) or not isinstance(provider.get("payload"), Mapping):
        missing.append("MDA_PROVIDER_SIGNED_ENVELOPE_MISSING")
        provider = {}
    if not isinstance(adjudicator, Mapping) or not isinstance(adjudicator.get("payload"), Mapping):
        missing.append("MDA_INDEPENDENT_ADJUDICATOR_ENVELOPE_MISSING")
        adjudicator = {}
    if not isinstance(candidate, Mapping):
        missing.append("MDA_REPLAY_CANDIDATE_MISSING")
        candidate = {}

    provider_payload = provider.get("payload") if isinstance(provider.get("payload"), Mapping) else {}
    adjudicator_payload = adjudicator.get("payload") if isinstance(adjudicator.get("payload"), Mapping) else {}
    candidate_sha = _external_replay_sha(candidate) if isinstance(candidate, Mapping) else None
    if candidate_sha != expected.get("candidate_sha256"):
        errors.append("MDA_REPLAY_CANDIDATE_CONTENT_HASH_MISMATCH")
    expected_provider_fields = {
        "ohlc_file_sha256": expected.get("source_file_sha256"),
        "ohlc_bars_sha256": expected.get("ohlc_bars_sha256"),
        "instrument": expected.get("instrument"),
        "exchange": expected.get("exchange"),
        "timeframe": expected.get("timeframe"),
        "cutoff": expected.get("analysis_cutoff"),
    }
    for field, wanted in expected_provider_fields.items():
        if wanted is None:
            missing.append(f"EXPECTED_MDA_{field.upper()}_MISSING")
        elif provider_payload.get(field) != wanted:
            errors.append(f"MDA_PROVIDER_{field.upper()}_MISMATCH")
    mda_ledger_sha = provider_payload.get("mda_ledger_sha256")
    if not valid_sha(mda_ledger_sha):
        missing.append("MDA_2_1_LEDGER_SHA256_MISSING_OR_INVALID")
    if not isinstance(provider_payload.get("ohlc_file"), str) or not provider_payload.get("ohlc_file").strip():
        missing.append("MDA_PROVIDER_OHLC_FILE_REFERENCE_MISSING")
    else:
        rel = Path(provider_payload["ohlc_file"])
        if rel.is_absolute() or ".." in rel.parts:
            errors.append("MDA_PROVIDER_OHLC_FILE_REFERENCE_UNSAFE")
    for field in ("license_or_entitlement_id", "source_endpoint_or_file_id", "retrieval_timestamp"):
        if not isinstance(provider_payload.get(field), str) or not provider_payload.get(field).strip():
            missing.append(f"MDA_PROVIDER_{field.upper()}_MISSING")
    if _instant(provider_payload.get("retrieval_timestamp")) is None:
        errors.append("MDA_PROVIDER_RETRIEVAL_TIMESTAMP_INVALID")

    # The external adjudicator signs the exact candidate digest and exact source file digest.
    if adjudicator_payload.get("candidate_sha256") != candidate_sha:
        errors.append("MDA_ADJUDICATOR_CANDIDATE_HASH_MISMATCH")
    if adjudicator_payload.get("ch6_receipt_sha256") != expected.get("ch6_receipt_sha256"):
        errors.append("MDA_ADJUDICATOR_CH6_RECEIPT_HASH_MISMATCH")
    if adjudicator_payload.get("ohlc_file_sha256") != provider_payload.get("ohlc_file_sha256"):
        errors.append("MDA_ADJUDICATOR_OHLC_HASH_MISMATCH")
    pinned_source = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
    if adjudicator_payload.get("source_pdf_sha256") != pinned_source:
        errors.append("MDA_ADJUDICATOR_SOURCE_PDF_HASH_MISMATCH")
    expected_rules = adjudicator_payload.get("expected_rules")
    if not isinstance(expected_rules, list) or not expected_rules:
        missing.append("MDA_ADJUDICATOR_EXPECTED_RULE_LABELS_MISSING")
    else:
        seen = set()
        allowed = {"PASS", "FAIL", "PENDING", "UNTESTABLE", "NOT_APPLICABLE"}
        for row in expected_rules:
            if not isinstance(row, Mapping) or not isinstance(row.get("rule_id"), str) or str(row.get("result", "")).upper() not in allowed:
                errors.append("MDA_ADJUDICATOR_EXPECTED_RULE_LABEL_SCHEMA_INVALID")
                break
            if row["rule_id"] in seen:
                errors.append("MDA_ADJUDICATOR_EXPECTED_RULE_LABEL_DUPLICATE")
                break
            seen.add(row["rule_id"])
    if adjudicator_payload.get("independent_of_evaluator") is not True:
        errors.append("MDA_ADJUDICATOR_INDEPENDENCE_NOT_DECLARED")
    if adjudicator_payload.get("adjudication_status") != "EXTERNAL_INDEPENDENT":
        errors.append("MDA_ADJUDICATION_STATUS_NOT_EXTERNAL_INDEPENDENT")
    if not isinstance(adjudicator_payload.get("adjudication_methodology"), str) or not adjudicator_payload.get("adjudication_methodology").strip():
        missing.append("MDA_ADJUDICATION_METHODOLOGY_MISSING")

    trust_roots = trust_roots if isinstance(trust_roots, Mapping) else {}
    roots_raw = trust_roots.get("trust_roots") if isinstance(trust_roots.get("trust_roots"), list) else []
    roots = {str(root.get("key_id")): root for root in roots_raw if isinstance(root, Mapping)
             and root.get("key_id") and root.get("status") == "ACTIVE"}
    policy = trust_roots.get("policy") if isinstance(trust_roots.get("policy"), Mapping) else {}
    activation = trust_roots.get("authority_activation_status")
    if activation != "ACTIVE" or not roots:
        missing.append("PRODUCTION_EXTERNAL_TRUST_ROOTS_NOT_ACTIVE_OR_EMPTY")

    def verify(envelope: Mapping[str, Any], role: str) -> tuple[bool, str, Optional[str]]:
        key_id = str(envelope.get("key_id") or "")
        root = roots.get(key_id)
        if not isinstance(root, Mapping):
            return False, "SIGNING_KEY_NOT_PINNED_IN_EXTERNAL_TRUST_STORE", key_id or None
        if root.get("authority_role") != role:
            return False, "SIGNING_KEY_ROLE_MISMATCH", key_id
        if root.get("status") != "ACTIVE":
            return False, "SIGNING_KEY_NOT_ACTIVE", key_id
        payload = envelope.get("payload")
        if not isinstance(payload, Mapping):
            return False, "SIGNED_PAYLOAD_MISSING", key_id
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(str(root["public_key_hex"])))
            signature = base64.b64decode(str(envelope.get("signature_base64") or ""), validate=True)
            pub.verify(signature, _external_replay_canonical_bytes(payload))
        except Exception as exc:
            return False, f"SIGNATURE_INVALID:{type(exc).__name__}", key_id
        return True, "SIGNATURE_VERIFIED_AGAINST_PINNED_TRUST_ROOT", key_id

    provider_ok = False
    adjudicator_ok = False
    provider_reason = "TRUST_ROOTS_INACTIVE"
    adjudicator_reason = "TRUST_ROOTS_INACTIVE"
    provider_key = adjudicator_key = None
    if activation == "ACTIVE" and roots:
        provider_ok, provider_reason, provider_key = verify(provider, "MARKET_DATA_PROVIDER")
        adjudicator_ok, adjudicator_reason, adjudicator_key = verify(adjudicator, "INDEPENDENT_CH6_ADJUDICATOR")
        if not provider_ok:
            errors.append("MDA_PROVIDER_SIGNATURE_" + provider_reason)
        if not adjudicator_ok:
            errors.append("MDA_ADJUDICATOR_SIGNATURE_" + adjudicator_reason)
    min_authorities = policy.get("minimum_distinct_authorities", 2)
    if policy.get("provider_role") != "MARKET_DATA_PROVIDER" or policy.get("adjudicator_role") != "INDEPENDENT_CH6_ADJUDICATOR":
        errors.append("MDA_TRUST_ROOT_REQUIRED_ROLES_POLICY_MISMATCH")
    if policy.get("fixture_embedded_keys_trusted") is not False or policy.get("self_signed_fixture_permitted") is not False:
        errors.append("MDA_TRUST_ROOT_POLICY_MUST_REJECT_EMBEDDED_OR_SELF_SIGNED_KEYS")
    if isinstance(min_authorities, bool) or not isinstance(min_authorities, int) or min_authorities < 2:
        errors.append("MDA_TRUST_ROOT_MINIMUM_DISTINCT_AUTHORITIES_INVALID")
    elif activation == "ACTIVE" and len({x for x in (provider_key, adjudicator_key) if x}) < min_authorities:
        errors.append("MDA_MINIMUM_DISTINCT_AUTHORITIES_NOT_MET")
    if provider_key and provider_key == adjudicator_key:
        errors.append("MDA_PROVIDER_AND_ADJUDICATOR_KEYS_MUST_BE_DISTINCT")

    verified = not errors and not missing and provider_ok and adjudicator_ok
    return {"status": "PASS" if verified else "FAILED_VALIDATION" if errors else "UNTESTABLE",
            "verified": verified, "mda_ledger_sha256": mda_ledger_sha,
            "provider_key_id": provider_key, "adjudicator_key_id": adjudicator_key,
            "provider_signature_status": provider_reason, "adjudicator_signature_status": adjudicator_reason,
            "errors": sorted(set(errors)), "missing": sorted(set(missing)),
            "authority": "CH6_PINNED_PROVIDER_AND_INDEPENDENT_ADJUDICATOR" if verified else "NOT_AUTHENTICATED"}



def _line_from_points(a: Mapping[str, Any], b: Mapping[str, Any]) -> Optional[dict[str, float]]:
    dx = float(b["bar_index"]) - float(a["bar_index"])
    if abs(dx) <= 0.0:
        return None
    slope = (float(b["price"]) - float(a["price"])) / dx
    intercept = float(a["price"]) - slope * float(a["bar_index"])
    if not math.isfinite(slope) or not math.isfinite(intercept):
        return None
    return {"slope_per_bar": slope, "intercept": intercept}


def _line_value(line: Mapping[str, Any], bar_index: float) -> float:
    return float(line["slope_per_bar"]) * float(bar_index) + float(line["intercept"])


def _numerical_epsilon(*values: float) -> float:
    # Floating-point arithmetic guard only; not a market tick or price tolerance.
    scale = max([1.0] + [abs(float(x)) for x in values if math.isfinite(float(x))])
    return 64.0 * float.fromhex("0x1.0000000000000p-52") * scale


def _derive_ch9_measured_evidence(*, candidate_id: Any, identity_envelope: Any,
                                   ch7_evidence: Any, ch7_degree_evidence: Any,
                                   ch5_immutable_identity: Any, specialist_bundle: Any,
                                   ohlc_evidence: Any, immutable_cutoff: Any,
                                   authentication_verified: bool, identity_sha256: Any = None) -> dict[str, Any]:
    """Derive Chapter-9 evidence only from sealed CH3/CH4/CH5/CH7 artifacts and OHLC.

    No CH9 observation booleans, duration arrays, touch counts, trendline flags,
    exception-context assertions or reclassification assertions are read here.
    """
    errors: list[str] = []
    missing: list[str] = []
    identity = identity_envelope if isinstance(identity_envelope, Mapping) else {}
    ch3 = identity.get("ch3") if isinstance(identity.get("ch3"), Mapping) else {}
    ch4 = identity.get("ch4") if isinstance(identity.get("ch4"), Mapping) else {}
    family = str(ch4.get("structure_series_name") or "").strip().upper().replace(" ", "_")
    triangle_families = {"TRIANGLE", "CONTRACTING_TRIANGLE", "EXPANDING_TRIANGLE",
                         "NEUTRAL_TRIANGLE", "TRIANGLE_CONTRACTING", "TRIANGLE_EXPANDING",
                         "TRIANGLE_NEUTRAL", "NON_LIMITING_TRIANGLE"}
    ordered_ids = [str(x) for x in ch4.get("ordered_wave_ids", [])] if isinstance(ch4.get("ordered_wave_ids"), list) else []
    labels = [str(x) for x in ch4.get("structure_labels", [])] if isinstance(ch4.get("structure_labels"), list) else []
    complexity_root = ch7_evidence.get("complexity_derivation") if isinstance(ch7_evidence, Mapping) and isinstance(ch7_evidence.get("complexity_derivation"), Mapping) else {}
    degree_root = ch7_degree_evidence.get("same_degree_assessment") if isinstance(ch7_degree_evidence, Mapping) and isinstance(ch7_degree_evidence.get("same_degree_assessment"), Mapping) else {}
    waves = complexity_root.get("verified_source_waves") if isinstance(complexity_root.get("verified_source_waves"), list) else []
    proof_nodes = complexity_root.get("nodes") if isinstance(complexity_root.get("nodes"), list) else []
    node_wave_hashes = [str(x.get("wave_ledger_sha256")) for x in proof_nodes if isinstance(x, Mapping)]
    bars = ohlc_evidence.get("normalized_bars") if isinstance(ohlc_evidence, Mapping) and isinstance(ohlc_evidence.get("normalized_bars"), list) else []
    immutable = ch5_immutable_identity if isinstance(ch5_immutable_identity, Mapping) else {}
    pivot_rows = immutable.get("pivot_ledger") if isinstance(immutable.get("pivot_ledger"), list) else []
    bundle = specialist_bundle if isinstance(specialist_bundle, Mapping) else {}
    construction = bundle.get("construction") if isinstance(bundle.get("construction"), Mapping) else {}
    construction_audit = construction.get("construction_audit") if isinstance(construction.get("construction_audit"), Mapping) else {}

    if not ordered_ids or len(ordered_ids) not in (3, 5):
        missing.append("CH9_EXACT_ORDERED_THREE_OR_FIVE_WAVE_SERIES_MISSING")
    if complexity_root.get("status") != "PASS" or not waves:
        missing.append("CH9_SEALED_CH7_SOURCE_WAVES_MISSING")
    if len(waves) != len(ordered_ids):
        errors.append("CH9_SEALED_WAVE_COUNT_DOES_NOT_MATCH_CH4_IDENTITY")
    wave_ids = [str(w.get("wave_id", w.get("id", ""))) for w in waves if isinstance(w, Mapping)]
    if wave_ids != ordered_ids:
        errors.append("CH9_SEALED_WAVE_ORDER_DOES_NOT_MATCH_CH4_IDENTITY")
    if not node_wave_hashes or any(x != ch3.get("wave_ledger_sha256") for x in node_wave_hashes):
        errors.append("CH9_CH7_SOURCE_WAVE_LEDGER_HASH_DOES_NOT_MATCH_CH3_IDENTITY")
    if degree_root.get("candidate_id") != candidate_id or degree_root.get("status") != "PASS":
        missing.append("CH9_CH7_SAME_DEGREE_SUPPORT_NOT_PASS")
    degree_segments = degree_root.get("segments") if isinstance(degree_root.get("segments"), list) else []
    degree_ids = [str(x.get("wave_id", "")) for x in degree_segments if isinstance(x, Mapping)]
    if degree_ids != ordered_ids:
        errors.append("CH9_DEGREE_SEGMENTS_DO_NOT_MATCH_EXACT_ORDERED_WAVES")

    if not bars:
        missing.append("CH9_NORMALIZED_OHLC_PATH_MISSING")
    bars_by_time: dict[str, list[dict[str, Any]]] = {}
    for bar in bars:
        if isinstance(bar, Mapping):
            bars_by_time.setdefault(str(bar.get("timestamp_utc")), []).append(dict(bar))
    pivots_by_id = {str(x.get("pivot_id")): x for x in pivot_rows if isinstance(x, Mapping) and x.get("pivot_id") is not None}
    cutoff = _instant(immutable_cutoff)
    geometry_points: list[dict[str, Any]] = []
    wave_metrics: list[dict[str, Any]] = []
    geometry_errors: list[str] = []
    for idx, wave in enumerate(waves):
        if not isinstance(wave, Mapping):
            geometry_errors.append(f"WAVE_{idx}_NOT_A_MAPPING")
            continue
        wave_id = str(wave.get("wave_id", wave.get("id", "")))
        points = []
        for side in ("start", "end"):
            point = wave.get(side) if isinstance(wave.get(side), Mapping) else {}
            pid = str(point.get("pivot_id") or "")
            stamp = _instant(point.get("timestamp"))
            price = _safe_number(point.get("price"))
            ledger = pivots_by_id.get(pid)
            if not pid or stamp is None or price is None or not isinstance(ledger, Mapping):
                geometry_errors.append(f"{wave_id}_{side.upper()}_PIVOT_BINDING_MISSING")
                continue
            ledger_stamp = _instant(ledger.get("timestamp"))
            ledger_price = _safe_number(ledger.get("price"))
            if ledger_stamp != stamp or ledger_price is None or not math.isclose(ledger_price, price, rel_tol=0.0, abs_tol=1e-10):
                geometry_errors.append(f"{wave_id}_{side.upper()}_DOES_NOT_MATCH_IMMUTABLE_PIVOT")
                continue
            if cutoff is None or stamp > cutoff:
                geometry_errors.append(f"{wave_id}_{side.upper()}_AFTER_OR_WITHOUT_IMMUTABLE_CUTOFF")
                continue
            stamp_text = stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")
            matches = bars_by_time.get(stamp_text, [])
            if len(matches) != 1:
                geometry_errors.append(f"{wave_id}_{side.upper()}_BAR_NOT_UNIQUE")
                continue
            bar = matches[0]
            if not (float(bar["low"]) <= price <= float(bar["high"])):
                geometry_errors.append(f"{wave_id}_{side.upper()}_PRICE_OUTSIDE_OHLC_BAR")
                continue
            points.append({"pivot_id": pid, "timestamp_utc": stamp_text, "price": price,
                           "bar_index": int(bar["bar_index"]), "wave_id": wave_id, "side": side})
        if len(points) == 2:
            start, end = points
            delta = _instant(end["timestamp_utc"]) - _instant(start["timestamp_utc"])
            duration_microseconds = ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds)
            duration = duration_microseconds / 1_000_000.0
            if duration_microseconds <= 0:
                geometry_errors.append(f"{wave_id}_DURATION_NOT_POSITIVE")
            wave_metrics.append({"wave_id": wave_id, "start_pivot_id": start["pivot_id"],
                "end_pivot_id": end["pivot_id"], "start_timestamp_utc": start["timestamp_utc"],
                "end_timestamp_utc": end["timestamp_utc"], "duration_seconds": duration,
                "duration_microseconds": duration_microseconds,
                "price_span": abs(end["price"] - start["price"]),
                "start_bar_index": start["bar_index"], "end_bar_index": end["bar_index"]})
            if idx == 0:
                geometry_points.append(start)
            geometry_points.append(end)
    if len(wave_metrics) != len(ordered_ids) or len(geometry_points) != len(ordered_ids) + 1:
        geometry_errors.append("CH9_COMPLETE_CONTIGUOUS_WAVE_ENDPOINT_SEQUENCE_UNAVAILABLE")
    for idx in range(len(waves) - 1):
        left = waves[idx].get("end") if isinstance(waves[idx], Mapping) else None
        right = waves[idx + 1].get("start") if isinstance(waves[idx + 1], Mapping) else None
        if not isinstance(left, Mapping) or not isinstance(right, Mapping):
            geometry_errors.append(f"CH9_WAVE_BOUNDARY_{idx}_MISSING")
            continue
        if (str(left.get("pivot_id")) != str(right.get("pivot_id")) or
            _instant(left.get("timestamp")) != _instant(right.get("timestamp")) or
            _safe_number(left.get("price")) is None or _safe_number(right.get("price")) is None or
            not math.isclose(float(left.get("price")), float(right.get("price")), rel_tol=0.0, abs_tol=1e-10)):
            geometry_errors.append(f"CH9_WAVE_BOUNDARY_{idx}_DISCONTINUOUS")
    if geometry_errors:
        for reason in geometry_errors:
            # Missing endpoints / bar coverage are evidence gaps. Disagreement with
            # already-present immutable data is a contradiction and fails closed.
            if (reason.endswith('_PIVOT_BINDING_MISSING') or reason.endswith('_BAR_NOT_UNIQUE')
                    or reason == 'CH9_COMPLETE_CONTIGUOUS_WAVE_ENDPOINT_SEQUENCE_UNAVAILABLE'
                    or reason == 'CH9_WAVE_BOUNDARY_0_MISSING' or reason.endswith('_MISSING')):
                missing.append(reason)
            else:
                errors.append(reason)

    same_degree_supported = (degree_root.get("status") == "PASS" and
                             degree_root.get("candidate_id") == candidate_id and
                             degree_ids == ordered_ids and len(ordered_ids) in (3, 5))
    wave_path_valid = (not geometry_errors and len(wave_metrics) == len(ordered_ids) and
                       len(geometry_points) == len(ordered_ids) + 1)
    # Time Rule: wall-clock duration derives only from the exact sealed endpoints.
    time_windows = []
    if wave_path_valid and same_degree_supported:
        for start_index in range(max(0, len(wave_metrics) - 2)):
            triple = wave_metrics[start_index:start_index + 3]
            duration_us = [int(x["duration_microseconds"]) for x in triple]
            durations = [float(x["duration_seconds"]) for x in triple]
            all_exact_equal = duration_us[0] == duration_us[1] == duration_us[2]
            third_to_first_milli_ratio = (duration_us[2] * 1000 / duration_us[0]) if duration_us[0] else None
            exact_b_ratio = ("EQUAL" if duration_us[2] == duration_us[0] else
                             "61.8%" if duration_us[2] * 1000 == duration_us[0] * 618 else
                             "161.8%" if duration_us[2] * 1000 == duration_us[0] * 1618 else None)
            pairwise_ratios = []
            for left_index in range(3):
                for right_index in range(left_index + 1, 3):
                    left_us, right_us = duration_us[left_index], duration_us[right_index]
                    larger, smaller = max(left_us, right_us), min(left_us, right_us)
                    fib_exact = bool(smaller and larger * 1000 == smaller * 1618)
                    pairwise_ratios.append({"left_wave_id": triple[left_index]["wave_id"],
                        "right_wave_id": triple[right_index]["wave_id"],
                        "right_to_left_ratio": right_us / left_us,
                        "larger_to_smaller_ratio": larger / smaller if smaller else None,
                        "exact_161_8_percent_relation": fib_exact,
                        "tolerance": None})
            time_windows.append({
                "wave_ids": [x["wave_id"] for x in triple],
                "durations_seconds": durations,
                "durations_microseconds": duration_us,
                "duration_ratios_to_first": [1.0, durations[1] / durations[0], durations[2] / durations[0]],
                "third_to_first_milli_ratio": third_to_first_milli_ratio,
                "observation_b_exact_third_to_first_relation": exact_b_ratio,
                "pairwise_time_ratios": pairwise_ratios,
                "third_to_combined_first_two": durations[2] / (durations[0] + durations[1]) if durations[0] + durations[1] else None,
                "all_three_exactly_equal": all_exact_equal,
                "equivalence_tolerance": None,
                "equivalence_policy": "NO_NUMERIC_TOLERANCE_IN_MASTER_BIBLE; ONLY_EXACT_EQUALITY_CAN_PROVE_EQUALITY",
                "observation_a_candidate": durations[0] == durations[1],
                "observation_b_review_candidate_only": durations[1] > durations[0],
                "observation_b_classification": "UNTESTABLE_NO_SOURCE_THRESHOLD_FOR_MUCH_LONGER",
                "observation_c_candidate": len(set(duration_us)) == 3,
            })
    else:
        missing.append("CH9_SEALED_SAME_DEGREE_WAVE_TIME_MEASUREMENTS_UNAVAILABLE")

    # Trendline contacts: only a six-pivot/five-segment series has the source's six opportunities.
    touchpoints = {"status": "UNTESTABLE", "pattern_family": family,
        "same_degree_supported": same_degree_supported, "contact_count": None,
        "contact_opportunities": 6, "touch_events": [], "trendlines": [],
        "geometry_method": "LINE_AC_THROUGH_PIVOTS_0_AND_2; LINE_BD_THROUGH_PIVOTS_1_AND_3; EVALUATE_ALL_SIX_SEALED_TURNING_POINTS",
        "numeric_tolerance": "FLOATING_POINT_ROUNDOFF_ONLY_NOT_MARKET_TICK_OR_PRICE_TOLERANCE"}
    if wave_path_valid and same_degree_supported and len(geometry_points) == 6 and family in {"IMPULSION", "IMPULSE", "TERMINAL", "TERMINAL_IMPULSE"} | triangle_families:
        line_a = _line_from_points(geometry_points[0], geometry_points[2])
        line_b = _line_from_points(geometry_points[1], geometry_points[3])
        if line_a is not None and line_b is not None:
            distinct = (abs(line_a["slope_per_bar"] - line_b["slope_per_bar"]) >
                        _numerical_epsilon(line_a["slope_per_bar"], line_b["slope_per_bar"]) or
                        abs(line_a["intercept"] - line_b["intercept"]) >
                        _numerical_epsilon(line_a["intercept"], line_b["intercept"]))
            if distinct:
                events = []
                for point_index, point in enumerate(geometry_points):
                    va, vb = _line_value(line_a, point["bar_index"]), _line_value(line_b, point["bar_index"])
                    eps_a, eps_b = _numerical_epsilon(point["price"], va), _numerical_epsilon(point["price"], vb)
                    if point_index in (0, 2):
                        touched_lines = ["A_C"] if abs(point["price"] - va) <= eps_a else []
                    elif point_index in (1, 3):
                        touched_lines = ["B_D"] if abs(point["price"] - vb) <= eps_b else []
                    else:
                        touched_lines = (["A_C"] if abs(point["price"] - va) <= eps_a else []) + (["B_D"] if abs(point["price"] - vb) <= eps_b else [])
                    events.append({**point, "line_a_c_value": va, "line_b_d_value": vb,
                                   "touches": bool(touched_lines), "touched_lines": touched_lines,
                                   "numerical_epsilon": max(eps_a, eps_b)})
                touchpoints.update({"status": "PASS", "contact_count": sum(1 for x in events if x["touches"]),
                    "touch_events": events,
                    "trendlines": [{"id": "A_C", **line_a,
                        "anchor_pivot_ids": [geometry_points[0]["pivot_id"], geometry_points[2]["pivot_id"]]},
                       {"id": "B_D", **line_b,
                        "anchor_pivot_ids": [geometry_points[1]["pivot_id"], geometry_points[3]["pivot_id"]]}],
                    "two_distinct_opposing_lines": True})
            else:
                missing.append("CH9_TWO_DISTINCT_OPPOSING_TRENDLINES_NOT_ESTABLISHED")
        else:
            missing.append("CH9_TRENDLINE_GEOMETRY_DEGENERATE")
    elif len(ordered_ids) == 3:
        missing.append("CH9_STANDARD_CORRECTION_TOUCHPOINTS_REQUIRE_AUTHENTICATED_LINE_ANCHORS_NOT_PRESENT_IN_CH3_CH5_IDENTITY")
    else:
        missing.append("CH9_SIX_SEALED_TOUCHPOINTS_OR_APPLICABLE_FAMILY_UNAVAILABLE")

    # Impulse 2-4 line geometry. Wave 3 and 5 intrawave OHLC paths are measured against P2-P4.
    impulse_line = {"status": "UNTESTABLE", "wave3_break": None, "wave5_break": None,
                    "line": None, "break_events": [], "direction": None}
    if wave_path_valid and len(geometry_points) == 6 and family in {"IMPULSION", "IMPULSE", "TERMINAL", "TERMINAL_IMPULSE"}:
        line_24 = _line_from_points(geometry_points[2], geometry_points[4])
        direction = 1 if geometry_points[5]["price"] > geometry_points[0]["price"] else -1
        if line_24 is not None:
            def _scan_segment(start_idx: int, end_idx: int, segment_name: str):
                events = []
                for bar in bars:
                    bi = int(bar["bar_index"])
                    if bi <= start_idx or bi > end_idx:
                        continue
                    value = _line_value(line_24, bi)
                    eps = _numerical_epsilon(value, float(bar["high"]), float(bar["low"]))
                    crossed = (float(bar["low"]) < value - eps) if direction > 0 else (float(bar["high"]) > value + eps)
                    if crossed:
                        events.append({"segment": segment_name, "bar_index": bi,
                            "timestamp_utc": bar["timestamp_utc"], "line_value": value,
                            "bar_high": bar["high"], "bar_low": bar["low"], "direction": direction})
                return events
            w3_events = _scan_segment(geometry_points[2]["bar_index"], geometry_points[3]["bar_index"], "WAVE_3")
            w5_events = _scan_segment(geometry_points[4]["bar_index"], geometry_points[5]["bar_index"], "WAVE_5")
            impulse_line = {"status": "PASS", "wave3_break": bool(w3_events), "wave5_break": bool(w5_events),
                "line": {"id": "WAVE_2_TO_WAVE_4", **line_24,
                         "anchor_pivot_ids": [geometry_points[2]["pivot_id"], geometry_points[4]["pivot_id"]]},
                "break_events": w3_events + w5_events, "direction": "UP" if direction > 0 else "DOWN",
                "wave3_path_bar_count": max(0, geometry_points[3]["bar_index"] - geometry_points[2]["bar_index"]),
                "wave5_path_bar_count": max(0, geometry_points[5]["bar_index"] - geometry_points[4]["bar_index"]),
                "break_test": "STRICT_OHLC_EXTREME_CROSSING; FLOATING_POINT_ROUNDOFF_ONLY"}
        else:
            missing.append("CH9_WAVE_2_4_TRENDLINE_DEGENERATE")
    else:
        missing.append("CH9_IMPULSE_FIVE_WAVE_GEOMETRY_NOT_APPLICABLE_OR_INCOMPLETE")

    # Triangle apex/time exception: derive the A-C/B-D intersection and whether a
    # post-E thrust first exits before apex-time and continues beyond that time zone.
    triangle_thrust = {"status": "UNTESTABLE", "apex_bar_index": None,
        "pre_apex_thrust": None, "continued_beyond_apex_time": None,
        "direction": None, "triggered_alternatives": [], "break_events": []}
    if wave_path_valid and len(geometry_points) == 6 and family in triangle_families:
        ac = _line_from_points(geometry_points[0], geometry_points[2])
        bd = _line_from_points(geometry_points[1], geometry_points[3])
        if ac is not None and bd is not None and not math.isclose(ac["slope_per_bar"], bd["slope_per_bar"], rel_tol=0.0, abs_tol=1e-14):
            apex_x = (bd["intercept"] - ac["intercept"]) / (ac["slope_per_bar"] - bd["slope_per_bar"])
            if not math.isfinite(apex_x) or apex_x <= geometry_points[5]["bar_index"]:
                missing.append("CH9_TRIANGLE_APEX_NOT_AFTER_WAVE_E_OR_INVALID")
                apex_time = None
            else:
                # Chart time is interpolated in consecutive bar-index space, not
                # wall-clock time between A and C (which would smear overnight gaps).
                indexed_bars = sorted((b for b in bars if isinstance(b, Mapping)), key=lambda b: int(b["bar_index"]))
                lower = max((b for b in indexed_bars if int(b["bar_index"]) <= apex_x), key=lambda b: int(b["bar_index"]), default=None)
                upper = min((b for b in indexed_bars if int(b["bar_index"]) >= apex_x), key=lambda b: int(b["bar_index"]), default=None)
                if lower is None or upper is None:
                    apex_time = None
                elif int(lower["bar_index"]) == int(upper["bar_index"]):
                    apex_time = _instant(lower["timestamp_utc"])
                else:
                    x0, x1 = int(lower["bar_index"]), int(upper["bar_index"])
                    t0, t1 = _instant(lower["timestamp_utc"]), _instant(upper["timestamp_utc"])
                    apex_time = t0 + (t1 - t0) * ((apex_x - x0) / (x1 - x0))
            post_e = [b for b in bars if int(b["bar_index"]) > geometry_points[5]["bar_index"]]
            pre_apex_break = None
            continuation = None
            events = []
            for bar in post_e:
                bi = int(bar["bar_index"])
                if bi >= apex_x:
                    continue
                va, vb = _line_value(ac, bi), _line_value(bd, bi)
                upper, lower = max(va, vb), min(va, vb)
                eps = _numerical_epsilon(upper, lower, float(bar["high"]), float(bar["low"]))
                breakout_direction = "UP" if float(bar["high"]) > upper + eps else ("DOWN" if float(bar["low"]) < lower - eps else None)
                if breakout_direction:
                    extreme = float(bar["high"]) if breakout_direction == "UP" else float(bar["low"])
                    pre_apex_break = {"bar_index": bi, "timestamp_utc": bar["timestamp_utc"],
                                      "direction": breakout_direction, "breakout_extreme": extreme}
                    events.append(pre_apex_break)
                    break
            if pre_apex_break is not None:
                for bar in post_e:
                    bi = int(bar["bar_index"])
                    if bi < apex_x:
                        continue
                    extreme = float(bar["high"]) if pre_apex_break["direction"] == "UP" else float(bar["low"])
                    continued = extreme > pre_apex_break["breakout_extreme"] + _numerical_epsilon(extreme, pre_apex_break["breakout_extreme"]) if pre_apex_break["direction"] == "UP" else extreme < pre_apex_break["breakout_extreme"] - _numerical_epsilon(extreme, pre_apex_break["breakout_extreme"])
                    if continued:
                        continuation = {"bar_index": bi, "timestamp_utc": bar["timestamp_utc"],
                                        "direction": pre_apex_break["direction"], "continued_extreme": extreme}
                        events.append(continuation)
                        break
            if apex_time is None:
                missing.append("CH9_TRIANGLE_APEX_TIME_MAPPING_UNAVAILABLE")
            elif not post_e:
                missing.append("CH9_TRIANGLE_POST_E_OHLC_PATH_MISSING")
            elif not any(int(b["bar_index"]) >= apex_x for b in post_e):
                missing.append("CH9_IMMUTABLE_CUTOFF_PRECEDES_TRIANGLE_APEX_TIME_ZONE")
            else:
                thrust_seen = pre_apex_break is not None and continuation is not None
                triangle_thrust = {"status": "PASS", "apex_bar_index": apex_x,
                    "apex_timestamp_utc": apex_time.isoformat(timespec="microseconds").replace("+00:00", "Z"),
                    "pre_apex_thrust": pre_apex_break is not None,
                    "continued_beyond_apex_time": thrust_seen,
                    "direction": pre_apex_break.get("direction") if pre_apex_break else None,
                    "triggered_alternatives": (["TERMINAL_PATTERN_CANDIDATE", "PRIOR_TRIANGLE_NON_LIMITING_CANDIDATE"] if thrust_seen else []),
                    "break_events": events,
                    "method": "A_C_AND_B_D_INTERSECTION; POST_E_BREAKOUT_BEFORE_APEX; SAME_DIRECTION_EXTENSION_AT_OR_AFTER_APEX",
                    "authority": "MEASURED_PATTERN_GEOMETRY_NO_STRUCTURAL_RECLASSIFICATION"}
        else:
            missing.append("CH9_TRIANGLE_APEX_TIME_UNDEFINED_PARALLEL_OR_DEGENERATE_TRENDLINES")
    else:
        missing.append("CH9_TRIANGLE_PATTERN_GEOMETRY_NOT_APPLICABLE_OR_INCOMPLETE")

    # Exception Aspect 1 unusual contexts and pre-Breaking-Point failures.
    source_candidate = construction.get("source_ch4_candidate") if isinstance(construction.get("source_ch4_candidate"), Mapping) else {}
    checks = construction_audit.get("checks") if isinstance(construction_audit.get("checks"), list) else []
    failures = []
    for row in checks:
        if isinstance(row, Mapping) and row.get("status") == "FALSE" and isinstance(row.get("rule_id"), str):
            failures.append({"rule_id": row["rule_id"], "status": "FAIL",
                "observed": deepcopy(row.get("observed")), "requirement": deepcopy(row.get("requirement")),
                "source_scope": "CH5_CONSTRUCTION_ENGINE_PRE_BREAKING_POINT_SCREEN"})
    root_segment_rows = complexity_root.get("root_segment_audit") if isinstance(complexity_root.get("root_segment_audit"), list) else []
    complete_pattern = (wave_path_valid and len(waves) == len(ordered_ids) and
                        [str(x.get("wave_id")) for x in root_segment_rows if isinstance(x, Mapping)] == ordered_ids and
                        all(isinstance(x, Mapping) and x.get("status") == "PASS" for x in root_segment_rows))
    complexity_level = complexity_root.get("complexity_level")
    complexity_category = str(complexity_root.get("complexity_category") or "").upper()
    contexts: list[dict[str, Any]] = []
    # CH7 complexity describes recursive construction complexity, not proof that
    # this is the terminal end of a same-degree Multiwave/Macrowave. No end marker
    # currently exists in the sealed handoff; do not infer this exception context.
    multiwave_end_context = {"context": "END_MULTIWAVE_OR_LARGER", "status": "UNTESTABLE",
        "basis": "CH7_COMPLEXITY_IS_NOT_A_PATTERN_TERMINATION_RECEIPT",
        "complexity_level": complexity_level, "complexity_category": complexity_category,
        "required_evidence": "AUTHENTICATED_SAME_DEGREE_MULTI_OR_MACROWAVE_TERMINATION_RECEIPT"}
    final_label = labels[-1].strip().upper() if labels else ""
    source_family = str(source_candidate.get("structure_series_name") or "").strip().upper().replace(" ", "_")
    if complete_pattern and family in {"TERMINAL", "TERMINAL_IMPULSE"} and source_family in {"TERMINAL", "TERMINAL_IMPULSE"} and final_label in {":5", "5", "WAVE_5", ":3", "3", "C", ":C", "WAVE_C"}:
        contexts.append({"context": "TERMINAL_WAVE5_OR_C", "status": "PASS",
                         "basis": "EXACT_CH4_TERMINAL_SERIES_IDENTITY_AND_FINAL_STRUCTURE_LABEL"})
    if family in triangle_families and complete_pattern and len(geometry_points) == 6:
        ac = _line_from_points(geometry_points[0], geometry_points[2])
        bd = _line_from_points(geometry_points[1], geometry_points[3])
        if ac is not None and bd is not None:
            x0, x5 = geometry_points[0]["bar_index"], geometry_points[5]["bar_index"]
            width0 = abs(_line_value(ac, x0) - _line_value(bd, x0))
            width5 = abs(_line_value(ac, x5) - _line_value(bd, x5))
            eps = _numerical_epsilon(width0, width5)
            subtype = "CONTRACTING" if width5 < width0 - eps else ("EXPANDING" if width5 > width0 + eps else None)
            declared_subtype = str(ch4.get("triangle_subtype", ch4.get("subtype", ""))).strip().upper()
            family_subtype = ("CONTRACTING" if family in {"CONTRACTING_TRIANGLE", "TRIANGLE_CONTRACTING"} else
                              "EXPANDING" if family in {"EXPANDING_TRIANGLE", "TRIANGLE_EXPANDING"} else
                              "NEUTRAL" if family in {"NEUTRAL_TRIANGLE", "TRIANGLE_NEUTRAL"} else "")
            source_subtype = "CONTRACTING" if "CONTRACT" in declared_subtype else ("EXPANDING" if "EXPAND" in declared_subtype else "NEUTRAL" if "NEUTRAL" in declared_subtype else family_subtype)
            if subtype and subtype in {"CONTRACTING", "EXPANDING"} and (not source_subtype or source_subtype == subtype):
                contexts.append({"context": "CONTRACTING_OR_EXPANDING_TRIANGLE", "status": "PASS",
                    "measured_subtype": subtype, "width_at_first_pivot": width0, "width_at_last_pivot": width5,
                    "basis": "EXACT_CH4_TRIANGLE_SERIES_IDENTITY_PLUS_MEASURED_A_C_B_D_LINE_SEPARATION"})
            elif subtype and source_subtype and source_subtype != subtype:
                errors.append("CH9_TRIANGLE_MEASURED_SUBTYPE_CONFLICTS_WITH_CH4_IDENTITY")
    known_failure_count = len(failures)
    # CH5 currently emits measured construction checks only. There is no complete,
    # authenticated Chapter-3 + Chapter-4 + pre-Breaking-Point rule-failure ledger.
    pre_breaking_ledger = {"status": "PARTIAL", "known_failures": failures,
        "known_failure_count": known_failure_count,
        "coverage": ["CH5_CONSTRUCTION_SPECIALIST"],
        "missing_coverage": ["CH3_PRE_BREAKING_POINT_RULE_LEDGER", "CH4_PRE_BREAKING_POINT_RULE_LEDGER"],
        "complete_coverage": False,
        "source_pdf_sha256": construction.get("source_pdf_sha256"),
        "construction_engine": bundle.get("engine_replay", {}).get("construction_engine") if isinstance(bundle.get("engine_replay"), Mapping) else None}

    auth_status = "PASS" if authentication_verified else "UNTESTABLE"
    if geometry_errors:
        derived_status = "UNTESTABLE"
    elif errors:
        derived_status = "FAILED_VALIDATION"
    else:
        derived_status = "CONTENT_BOUND" if not authentication_verified else "AUTHENTICATED"
    return {
        "schema": MEASURED_SCHEMA,
        "candidate_id": candidate_id,
        "identity_sha256": identity_sha256,
        "pattern_family": family,
        "ordered_wave_ids": ordered_ids,
        "wave_ledger_sha256": ch3.get("wave_ledger_sha256"),
        "pivot_ledger_sha256": immutable.get("pivot_ledger_sha256"),
        "wave_path_status": "PASS" if wave_path_valid else "UNTESTABLE",
        "wave_path_errors": sorted(set(geometry_errors)),
        "same_degree_supported_by_ch7": same_degree_supported,
        "wave_time_measurements": {"status": "PASS" if wave_path_valid and same_degree_supported else "UNTESTABLE",
            "waves": wave_metrics, "adjacent_three_wave_windows": time_windows,
            "equivalence_tolerance": None,
            "source_policy": "NO_UNPUBLISHED_EQUIVALENCE_THRESHOLD; EXACT_EQUALITY_ONLY_PROVES_TIME_EQUALITY"},
        "trendline_touchpoints": touchpoints,
        "impulse_2_4_trendline": impulse_line,
        "triangle_apex_thrust": triangle_thrust,
        "exception_aspect1": {"unusual_contexts": contexts,
            "context_assessments": [multiwave_end_context],
            "pre_breaking_point_rule_failure_ledger": pre_breaking_ledger,
            "exception_candidate_available": bool(authentication_verified and known_failure_count == 1 and bool(contexts)),
            "automatic_waiver": False,
            "authorization_effect": "NONE"},
        "authentication_status": auth_status,
        "evidence_status": derived_status,
        "content_binding_status": "PASS" if not errors else "FAIL",
        "errors": sorted(set(errors)), "missing": sorted(set(missing)),
        "authority": "TWO_AUTHORITY_PROVIDER_AND_INDEPENDENT_CH6_ADJUDICATOR" if authentication_verified else "CONTENT_BOUND_NOT_PROVIDER_AUTHENTICATED",
        "structural_mutation_allowed": False, "final_lock_permitted": False,
    }

def build_candidate_evidence_input(*, ch9_candidate: Any, upstream_candidate: Any,
                                   ch6_receipt: Any, ch7_candidate_result: Any,
                                   ch7_candidate_input: Any, ch8_candidate_result: Any,
                                   ch8_candidate_input: Any, ch8_aggregate_result: Any, timeframe_bars: Any,
                                   source_file_sha256: Any, observed_path_binding: Any,
                                   analysis_cutoff: Any, instrument: Any, exchange: Any,
                                   mda_receipt: Any, trust_roots: Any,
                                   ch7_engine: Any = None) -> dict[str, Any]:
    """Build and validate a candidate-specific contract from internal CH3-CH8 results.

    Caller-supplied `ch9_evidence_input` is never accepted as an input source;
    the full-stack caller must pass independently generated upstream outputs.
    """
    errors: list[str] = []
    missing: list[str] = []
    if not isinstance(ch9_candidate, Mapping):
        return {"schema": SCHEMA, "status": "FAILED_VALIDATION", "evidence_status": "FAILED_VALIDATION",
                "errors": ["CH9_CANDIDATE_NOT_A_MAPPING"], "missing": [],
                "final_lock_permitted": False, "certification_authority": "NONE"}
    if not isinstance(upstream_candidate, Mapping):
        missing.append("EXACT_CH3_CH5_UPSTREAM_CANDIDATE_MISSING")
        upstream_candidate = {}
    if not isinstance(ch7_engine, Mapping) and ch7_engine is not None:
        ch7_engine = None
    try:
        ch7_validator = _load_ch7()
        identity = ch7_validator.validate_candidate_identity(upstream_candidate)
    except Exception as exc:
        identity = {"status": "UNTESTABLE", "valid": False, "errors": [f"CH3_CH5_IDENTITY_VALIDATOR_FAILURE:{type(exc).__name__}"], "missing": []}
    identity_envelope = upstream_candidate.get("ch3_ch4_ch5_candidate_identity") if isinstance(upstream_candidate, Mapping) else None
    identity_sha = upstream_candidate.get("ch3_ch4_ch5_candidate_identity_sha256") if isinstance(upstream_candidate, Mapping) else None
    candidate_id = ch9_candidate.get("candidate_id")
    if identity.get("valid") is not True:
        errors.extend(identity.get("errors") or [])
        missing.extend(identity.get("missing") or [])
    if candidate_id != identity.get("candidate_id"):
        errors.append("CH9_CANDIDATE_ID_DOES_NOT_MATCH_CH3_CH5_IDENTITY")
    if ch9_candidate.get("ch3_ch4_ch5_candidate_identity_sha256") != identity_sha:
        errors.append("CH9_CANDIDATE_CH3_CH5_IDENTITY_HASH_MISMATCH")
    if not isinstance(identity_envelope, Mapping):
        missing.append("CH3_CH5_IDENTITY_ENVELOPE_MISSING")

    # Exact CH6 receipt: validate with the same validator used by CH7.
    try:
        ch6_binding = ch7_validator.validate_ch6_receipt(ch6_receipt, identity)
    except Exception as exc:
        ch6_binding = {"status": "UNTESTABLE", "valid": False,
                       "errors": [f"CH6_RECEIPT_VALIDATOR_FAILURE:{type(exc).__name__}"], "missing": []}
    if ch6_binding.get("valid") is not True:
        errors.extend(ch6_binding.get("errors") or [])
        missing.extend(ch6_binding.get("missing") or [])
    if ch6_binding.get("ch6_candidate_status") != "PASS":
        missing.append("CH6_CANDIDATE_STATUS_NOT_PASS")

    # Chapter 7 evidence is a digest-bound output of the exact CH3-CH5/CH6 identity.
    ch7_result = ch7_candidate_result if isinstance(ch7_candidate_result, Mapping) else {}
    ch7_input = ch7_candidate_input if isinstance(ch7_candidate_input, Mapping) else {}
    ch7_identity = ch7_result.get("candidate_identity_binding") if isinstance(ch7_result.get("candidate_identity_binding"), Mapping) else {}
    if ch7_identity.get("valid") is not True or ch7_identity.get("identity_sha256") != identity_sha:
        errors.append("CH7_CANDIDATE_IDENTITY_BINDING_MISMATCH")
    if ch7_result.get("candidate_id") != candidate_id:
        errors.append("CH7_CANDIDATE_ID_MISMATCH")
    if ch7_input.get("candidate_id") != candidate_id:
        errors.append("CH7_INPUT_CANDIDATE_ID_MISMATCH")
    ch7_input_pattern = ch7_input.get("pattern") if isinstance(ch7_input.get("pattern"), Mapping) else {}
    ch7_input_identity = ch7_input.get("ch3_ch4_ch5_candidate_identity_sha256", ch7_input_pattern.get("ch3_ch4_ch5_candidate_identity_sha256"))
    if ch7_input_identity != identity_sha:
        errors.append("CH7_INPUT_COMPOSITE_IDENTITY_MISMATCH")
    complexity = ch7_result.get("complexity_derivation") if isinstance(ch7_result.get("complexity_derivation"), Mapping) else {}
    proof_tree = ch7_input.get("verified_structure_tree")
    if proof_tree is None and isinstance(ch7_input.get("pattern"), Mapping):
        proof_tree = ch7_input["pattern"].get("verified_structure_tree")
    if not isinstance(proof_tree, Mapping):
        missing.append("CH7_VERIFIED_COMPLEXITY_PROOF_TREE_MISSING")
        proof_tree_sha = None
    else:
        try:
            proof_tree_sha = sha256(proof_tree)
        except (TypeError, ValueError):
            proof_tree_sha = None
            errors.append("CH7_PROOF_TREE_NOT_CANONICAL_JSON")
        if proof_tree.get("schema") != CH7_TREE_SCHEMA:
            errors.append("CH7_PROOF_TREE_SCHEMA_MISMATCH")
        if proof_tree.get("root_candidate_id") != candidate_id:
            errors.append("CH7_PROOF_TREE_ROOT_CANDIDATE_ID_MISMATCH")
        if proof_tree.get("root_identity_sha256") != identity_sha:
            errors.append("CH7_PROOF_TREE_ROOT_IDENTITY_MISMATCH")
    if complexity.get("proof_tree_sha256") != proof_tree_sha:
        errors.append("CH7_COMPLEXITY_DERIVATION_PROOF_HASH_MISMATCH")
    if complexity.get("status") != "PASS":
        missing.append("CH7_RECURSIVE_COMPLEXITY_NOT_PASS")
    degree = ch7_result.get("same_degree_assessment") if isinstance(ch7_result.get("same_degree_assessment"), Mapping) else {}
    compacted_degree = ch7_result.get("compacted_degree_derivation") if isinstance(ch7_result.get("compacted_degree_derivation"), Mapping) else {}
    if degree.get("candidate_id") != candidate_id:
        errors.append("CH7_DEGREE_CANDIDATE_ID_MISMATCH")
    if degree.get("status") not in ("PASS", "NOT_APPLICABLE"):
        missing.append("CH7_DEGREE_EVIDENCE_NOT_RESOLVED")
    if compacted_degree.get("status") not in ("PASS", "NOT_APPLICABLE"):
        missing.append("CH7_COMPACTED_DEGREE_EVIDENCE_NOT_RESOLVED")
    ch7_digest_payload = {
        "candidate_id": candidate_id, "identity_sha256": identity_sha,
        "complexity_derivation": complexity, "proof_tree_sha256": proof_tree_sha,
        "degree_assessment": degree, "compacted_degree_derivation": compacted_degree,
    }
    try:
        ch7_evidence_sha = sha256(ch7_digest_payload)
    except (TypeError, ValueError):
        ch7_evidence_sha = None
        errors.append("CH7_EVIDENCE_NOT_CANONICAL_JSON")

    # CH8 identity: exact candidate input digest and CH8 evaluator result, both
    # tied to the same upstream composite identity. Name-only matching is forbidden.
    ch8_input = ch8_candidate_input if isinstance(ch8_candidate_input, Mapping) else {}
    ch8_row = ch8_candidate_result if isinstance(ch8_candidate_result, Mapping) else {}
    if ch8_input.get("candidate_id") != candidate_id or ch8_row.get("candidate_id") != candidate_id:
        errors.append("CH8_CANDIDATE_ID_MISMATCH")
    if ch8_input.get("ch3_ch4_ch5_candidate_identity_sha256") != identity_sha:
        errors.append("CH8_INPUT_DOES_NOT_DECLARE_EXACT_CH3_CH5_IDENTITY")
    try:
        ch8_input_sha = sha256(ch8_input)
    except (TypeError, ValueError):
        ch8_input_sha = None
        errors.append("CH8_INPUT_NOT_CANONICAL_JSON")
    if ch8_row.get("record_hash") != ch8_input_sha:
        errors.append("CH8_EVALUATED_RECORD_HASH_MISMATCH")
    if ch8_row.get("admission_status") != "ACCEPTED":
        errors.append("CH8_CANDIDATE_NOT_ACCEPTED_FOR_RULE_EVALUATION")
    if not valid_sha(ch8_row.get("audit_hash")):
        missing.append("CH8_CANDIDATE_AUDIT_HASH_MISSING_OR_INVALID")
    if ch8_row.get("evidence_bridge_status") != "CONTENT_BOUND":
        state = str(ch8_row.get("evidence_bridge_status") or "UNTESTABLE").upper()
        if state == "FAILED_VALIDATION":
            errors.append("CH8_OUTPUT_EVIDENCE_BRIDGE_FAILED_VALIDATION")
        else:
            missing.append("CH8_OUTPUT_EVIDENCE_BRIDGE_NOT_CONTENT_BOUND")
    if ch8_row.get("evidence_bridge_input_sha256") != ch8_row.get("record_hash"):
        errors.append("CH8_OUTPUT_EVIDENCE_BRIDGE_INPUT_RECORD_HASH_MISMATCH")

    # CH9 must consume the actual CH8 source-structure evidence, not merely a
    # candidate ID and a syntactically valid CH8 audit hash. The complete input
    # tree must be bound to the exact CH3-CH5 identity, CH6 receipt and CH7 proof.
    ch8_tree = ch8_input.get("chapter8_structure")
    if not isinstance(ch8_tree, Mapping):
        missing.append("CH8_SOURCE_STRUCTURE_TREE_MISSING")
    else:
        if ch8_tree.get("schema") != "CH8-SOURCE-STRUCTURE-1.0":
            errors.append("CH8_SOURCE_STRUCTURE_SCHEMA_MISMATCH")
        if ch8_tree.get("candidate_id") != candidate_id:
            errors.append("CH8_SOURCE_STRUCTURE_CANDIDATE_ID_MISMATCH")
        for field in ("ohlc_sha256", "pivot_ledger_sha256"):
            if not valid_sha(ch8_tree.get(field)):
                missing.append(f"CH8_SOURCE_STRUCTURE_{field.upper()}_MISSING_OR_INVALID")

    ch8_binding = ch8_input.get("chapter8_evidence_binding")
    if isinstance(ch8_binding, Mapping):
        if ch8_row.get("evidence_bridge_binding_sha256") != sha256(ch8_binding):
            errors.append("CH8_OUTPUT_EVIDENCE_BINDING_DIGEST_MISMATCH")
    if not isinstance(ch8_binding, Mapping):
        missing.append("CH8_FULLSTACK_EVIDENCE_BINDING_MISSING")
    else:
        if ch8_binding.get("schema") != "CH8_FULLSTACK_EVIDENCE_INPUT_1_0":
            errors.append("CH8_FULLSTACK_EVIDENCE_BINDING_SCHEMA_MISMATCH")
        if ch8_binding.get("status") != "CONTENT_BOUND":
            state = str(ch8_binding.get("status") or "UNTESTABLE").upper()
            if state == "FAILED_VALIDATION":
                errors.append("CH8_FULLSTACK_EVIDENCE_BINDING_FAILED_VALIDATION")
            else:
                missing.append("CH8_FULLSTACK_EVIDENCE_BINDING_NOT_CONTENT_BOUND")
        if ch8_binding.get("candidate_identity_sha256") != identity_sha:
            errors.append("CH8_BINDING_COMPOSITE_IDENTITY_MISMATCH")
        if ch8_binding.get("chapter5_immutable_identity_sha256") != identity.get("chapter5_immutable_identity_sha256"):
            errors.append("CH8_BINDING_CH5_IMMUTABLE_IDENTITY_MISMATCH")
        if ch8_binding.get("ch6_receipt_sha256") != ch6_receipt.get("receipt_sha256"):
            errors.append("CH8_BINDING_CH6_RECEIPT_MISMATCH")
        if ch8_binding.get("ch7_input_record_sha256") != sha256(ch7_input):
            errors.append("CH8_BINDING_CH7_INPUT_RECORD_MISMATCH")
        if ch8_binding.get("ch7_proof_tree_sha256") != proof_tree_sha:
            errors.append("CH8_BINDING_CH7_PROOF_TREE_MISMATCH")
        tree_lineage = ch8_binding.get("tree_lineage") if isinstance(ch8_binding.get("tree_lineage"), Mapping) else {}
        if tree_lineage.get("status") != "CONTENT_BOUND":
            if tree_lineage.get("status") == "FAILED_VALIDATION":
                errors.append("CH8_TREE_SOURCE_LINEAGE_FAILED_VALIDATION")
            else:
                missing.append("CH8_TREE_SOURCE_LINEAGE_NOT_CONTENT_BOUND")
        if isinstance(ch8_tree, Mapping) and tree_lineage.get("chapter8_structure_sha256") != sha256(ch8_tree):
            errors.append("CH8_BINDING_STRUCTURE_TREE_HASH_MISMATCH")

    ch8_input_envelope = ch8_input.get("chapter8_evidence_input")
    if not isinstance(ch8_input_envelope, Mapping):
        missing.append("CH8_FULLSTACK_EVIDENCE_INPUT_ENVELOPE_MISSING")
    else:
        if ch8_input_envelope.get("schema") != "CH8_FULLSTACK_EVIDENCE_INPUT_1_0":
            errors.append("CH8_FULLSTACK_EVIDENCE_INPUT_SCHEMA_MISMATCH")
        if ch8_input_envelope.get("candidate_identity_sha256") != identity_sha:
            errors.append("CH8_EVIDENCE_INPUT_COMPOSITE_IDENTITY_MISMATCH")
        if ch8_input_envelope.get("chapter5_immutable_identity_sha256") != identity.get("chapter5_immutable_identity_sha256"):
            errors.append("CH8_EVIDENCE_INPUT_CH5_IDENTITY_MISMATCH")
        embedded_upstream = ch8_input_envelope.get("upstream_candidate_evidence_envelope")
        embedded_upstream_sha = ch8_input_envelope.get("upstream_candidate_evidence_envelope_sha256")
        if not isinstance(embedded_upstream, Mapping):
            missing.append("CH8_EVIDENCE_INPUT_UPSTREAM_ENVELOPE_MISSING")
        elif not valid_sha(embedded_upstream_sha) or sha256(embedded_upstream) != embedded_upstream_sha or sha256(embedded_upstream) != sha256(upstream_candidate):
            errors.append("CH8_EVIDENCE_INPUT_UPSTREAM_ENVELOPE_HASH_OR_CONTENT_MISMATCH")
        if ch8_input_envelope.get("ch6_receipt") != ch6_receipt:
            errors.append("CH8_EVIDENCE_INPUT_CH6_RECEIPT_CONTENT_MISMATCH")
        if ch8_input_envelope.get("ch7_input_record") != ch7_input:
            errors.append("CH8_EVIDENCE_INPUT_CH7_INPUT_CONTENT_MISMATCH")
        if ch8_input_envelope.get("ch7_candidate_result") != ch7_result:
            errors.append("CH8_EVIDENCE_INPUT_CH7_RESULT_CONTENT_MISMATCH")

    ch8_source_eval = ch8_row.get("source_specific_structure_evaluation")
    if not isinstance(ch8_source_eval, Mapping):
        missing.append("CH8_SOURCE_SPECIFIC_STRUCTURE_EVALUATION_MISSING")
    else:
        ch8_source_evidence = ch8_source_eval.get("evidence") if isinstance(ch8_source_eval.get("evidence"), Mapping) else {}
        if ch8_source_evidence.get("status") == "FAILED_VALIDATION":
            errors.append("CH8_SOURCE_SPECIFIC_STRUCTURE_EVIDENCE_FAILED_VALIDATION")
        elif ch8_source_evidence.get("status") == "UNTESTABLE" or not ch8_source_evidence:
            missing.append("CH8_SOURCE_SPECIFIC_STRUCTURE_EVIDENCE_UNTESTABLE")
        elif isinstance(ch8_tree, Mapping):
            if ch8_source_evidence.get("ohlc_content_sha256") != ch8_tree.get("ohlc_sha256"):
                errors.append("CH8_SOURCE_EVALUATION_OHLC_HASH_MISMATCH")
            if ch8_source_evidence.get("pivot_ledger_content_sha256") != ch8_tree.get("pivot_ledger_sha256"):
                errors.append("CH8_SOURCE_EVALUATION_PIVOT_HASH_MISMATCH")

    ch8_aggregate = ch8_aggregate_result if isinstance(ch8_aggregate_result, Mapping) else {}
    if not str(ch8_aggregate.get("engine") or "").startswith(CH8_ENGINE_PREFIX):
        errors.append("CH8_AGGREGATE_ENGINE_IDENTITY_MISSING")
    if not valid_sha(ch8_aggregate.get("audit_hash")):
        missing.append("CH8_AGGREGATE_AUDIT_HASH_MISSING_OR_INVALID")
    ch8_structure_sha = sha256(ch8_tree) if isinstance(ch8_tree, Mapping) else None
    ch8_binding_sha = sha256(ch8_binding) if isinstance(ch8_binding, Mapping) else None
    ch8_source_eval_sha = sha256(ch8_source_eval) if isinstance(ch8_source_eval, Mapping) else None
    ch8_evidence_input_sha = sha256(ch8_input_envelope) if isinstance(ch8_input_envelope, Mapping) else None
    ch8_identity_payload = {
        "candidate_id": candidate_id, "ch3_ch4_ch5_candidate_identity_sha256": identity_sha,
        "ch8_engine": ch8_aggregate.get("engine"), "ch8_input_record_sha256": ch8_input_sha,
        "ch8_candidate_audit_hash": ch8_row.get("audit_hash"),
        "ch8_aggregate_audit_hash": ch8_aggregate.get("audit_hash"),
        "ch8_diagnostic_status": ch8_row.get("diagnostic_status", ch8_row.get("status")),
        "ch8_evidence_bridge_status": ch8_row.get("evidence_bridge_status"),
        "ch8_source_structure_sha256": ch8_structure_sha,
        "ch8_evidence_binding_sha256": ch8_binding_sha,
        "ch8_source_evaluation_sha256": ch8_source_eval_sha,
        "ch8_evidence_input_sha256": ch8_evidence_input_sha,
    }
    ch8_identity_sha = sha256(ch8_identity_payload)

    # Immutable timeframe/cutoff and observed OHLC path.
    timeframe = str(upstream_candidate.get("timeframe") or "").upper()
    if timeframe not in ALLOWED_TIMEFRAMES:
        errors.append("CH9_TIMEFRAME_INVALID_OR_MISSING")
    if ch9_candidate.get("timeframe") != timeframe:
        errors.append("CH9_CANDIDATE_TIMEFRAME_MISMATCH")
    cutoff = _instant(analysis_cutoff)
    if cutoff is None:
        missing.append("IMMUTABLE_ANALYSIS_CUTOFF_MISSING_OR_INVALID")
    cutoff_text = cutoff.isoformat(timespec="microseconds").replace("+00:00", "Z") if cutoff else None
    _identity_ch3 = identity_envelope.get("ch3") if isinstance(identity_envelope, Mapping) and isinstance(identity_envelope.get("ch3"), Mapping) else {}
    _identity_ch4 = identity_envelope.get("ch4") if isinstance(identity_envelope, Mapping) and isinstance(identity_envelope.get("ch4"), Mapping) else {}
    ch3_cutoff = _instant(_identity_ch3.get("as_of"))
    ch5_immutable = upstream_candidate.get("chapter5_specialist_evidence", {}).get("immutable_identity") if isinstance(upstream_candidate.get("chapter5_specialist_evidence"), Mapping) else None
    ch5_cutoff = _instant(ch5_immutable.get("as_of")) if isinstance(ch5_immutable, Mapping) else None
    if cutoff is not None and (ch3_cutoff != cutoff or ch5_cutoff != cutoff):
        errors.append("CH3_CH5_IMMUTABLE_CUTOFF_MISMATCH")
    if not isinstance(ch5_immutable, Mapping):
        missing.append("CH5_IMMUTABLE_IDENTITY_ENVELOPE_MISSING")
    else:
        try:
            ch5_immutable_recomputed = sha256(ch5_immutable)
        except (TypeError, ValueError):
            ch5_immutable_recomputed = None
        if ch5_immutable_recomputed != upstream_candidate.get("chapter5_immutable_identity_sha256"):
            errors.append("CH5_IMMUTABLE_IDENTITY_CONTENT_HASH_MISMATCH")
        if identity_envelope.get("ch3", {}).get("pivot_ledger_sha256") != ch5_immutable.get("ch3_pivot_ledger_sha256"):
            errors.append("CH3_TO_CH5_SOURCE_PIVOT_LEDGER_HASH_MISMATCH")
        if identity_envelope.get("ch4", {}).get("pivot_ledger_sha256") != ch5_immutable.get("pivot_ledger_sha256"):
            errors.append("CH4_TO_CH5_CANDIDATE_PIVOT_LEDGER_HASH_MISMATCH")

    bars = _normalize_bars(timeframe_bars)
    if bars is None:
        missing.append("AUTHENTICATED_OHLC_BAR_PATH_MISSING_OR_INVALID")
        ohlc_sha = None
    else:
        ohlc_sha = sha256(bars)
        if cutoff is not None:
            for bar in bars:
                if _instant(bar["timestamp_utc"]) > cutoff:
                    errors.append("OHLC_BAR_AFTER_IMMUTABLE_CUTOFF")
                    break
    if not valid_sha(source_file_sha256):
        missing.append("OHLC_SOURCE_FILE_SHA256_MISSING_OR_INVALID")
    binding = observed_path_binding if isinstance(observed_path_binding, Mapping) else {}
    if binding.get("schema") != "CH6_OBSERVED_OHLC_BINDING_V3":
        missing.append("CH6_OHLC_PATH_BINDING_MISSING_OR_INVALID")
    if binding.get("candidate_id") != candidate_id:
        errors.append("CH6_OHLC_BINDING_CANDIDATE_ID_MISMATCH")
    if binding.get("timeframe") != timeframe:
        errors.append("CH6_OHLC_BINDING_TIMEFRAME_MISMATCH")
    if binding.get("declared_source_file_sha256") != source_file_sha256:
        errors.append("CH6_OHLC_SOURCE_FILE_HASH_MISMATCH")
    if binding.get("observed_path_sha256") != ohlc_sha:
        errors.append("CH6_OHLC_OBSERVED_PATH_HASH_MISMATCH")
    if binding.get("measurement_authority") != "CONTENT_BOUND_NONCANONICAL_INPUT":
        errors.append("CH6_OHLC_BINDING_AUTHORITY_LABEL_MISMATCH")
    if bars:
        if binding.get("bar_count") != len(bars):
            errors.append("CH6_OHLC_BINDING_BAR_COUNT_MISMATCH")
        if binding.get("first_bar_index") != bars[0]["bar_index"] or binding.get("last_bar_index") != bars[-1]["bar_index"]:
            errors.append("CH6_OHLC_BINDING_BAR_RANGE_MISMATCH")
    if not valid_sha(binding.get("declared_mda_ledger_sha256")):
        missing.append("CH6_LOCAL_RESEARCH_LEDGER_DIGEST_MISSING_OR_INVALID")
    if bars and cutoff:
        for bar in bars:
            if _instant(bar["timestamp_utc"]) > cutoff:
                errors.append("OHLC_AFTER_IMMUTABLE_CUTOFF")
                break
    pivot_ledger = ch5_immutable.get("pivot_ledger") if isinstance(ch5_immutable, Mapping) else None
    pivot_ledger_sha = ch5_immutable.get("pivot_ledger_sha256") if isinstance(ch5_immutable, Mapping) else None
    endpoints = upstream_candidate.get("endpoints")
    pivot_summary, pivot_errors = _validate_pivot_lineage(pivot_ledger, pivot_ledger_sha, endpoints, bars or [], cutoff or dt.datetime.min.replace(tzinfo=dt.timezone.utc))
    errors.extend(pivot_errors)

    # Independently reconcile every CH8 tree observation to the exact CH9
    # OHLC and CH5 pivot ledgers. The CH8 engine's self-consistent hashes alone
    # are insufficient if they describe a different local data set.
    if isinstance(ch8_tree, Mapping) and bars is not None:
        tree_bars = _normalize_bars(ch8_tree.get("ohlc_bars"))
        if tree_bars is None:
            missing.append("CH8_TREE_OHLC_PATH_MISSING_OR_INVALID")
        else:
            bars_by_index = {row["bar_index"]: row for row in bars}
            for tree_bar in tree_bars:
                source_bar = bars_by_index.get(tree_bar["bar_index"])
                if source_bar is None:
                    errors.append(f"CH8_TREE_BAR_NOT_IN_CH9_OHLC_PATH:{tree_bar['bar_index']}")
                    continue
                if tree_bar != source_bar:
                    errors.append(f"CH8_TREE_BAR_CONTENT_MISMATCH:{tree_bar['bar_index']}")

        if not isinstance(pivot_ledger, list):
            missing.append("CH8_TREE_CH5_PIVOT_LEDGER_MISSING")
        else:
            source_pivots = {str(row.get("pivot_id")): row for row in pivot_ledger if isinstance(row, Mapping)}
            tree_pivots = ch8_tree.get("pivots")
            if not isinstance(tree_pivots, list) or not tree_pivots:
                missing.append("CH8_TREE_PIVOT_ROWS_MISSING")
            else:
                for tree_pivot in tree_pivots:
                    if not isinstance(tree_pivot, Mapping):
                        errors.append("CH8_TREE_PIVOT_ROW_NOT_A_MAPPING")
                        continue
                    pid = str(tree_pivot.get("pivot_id") or "")
                    source_pivot = source_pivots.get(pid)
                    if source_pivot is None:
                        errors.append(f"CH8_TREE_PIVOT_NOT_IN_CH5_LEDGER:{pid}")
                        continue
                    source_kind = source_pivot.get("kind", source_pivot.get("pivot_type"))
                    tree_kind = tree_pivot.get("kind", tree_pivot.get("pivot_type"))
                    if (source_pivot.get("bar_index", source_pivot.get("index")) != tree_pivot.get("bar_index", tree_pivot.get("index"))
                            or source_kind != tree_kind
                            or _instant(source_pivot.get("timestamp")) != _instant(tree_pivot.get("timestamp"))
                            or _safe_number(source_pivot.get("price")) != _safe_number(tree_pivot.get("price"))):
                        errors.append(f"CH8_TREE_PIVOT_CONTENT_MISMATCH:{pid}")
    if not valid_sha(source_file_sha256):
        source_file_sha256 = None

    specialist_evidence = upstream_candidate.get("chapter5_specialist_evidence") if isinstance(upstream_candidate.get("chapter5_specialist_evidence"), Mapping) else {}
    specialist_bundle = {key: deepcopy(specialist_evidence.get(key)) for key in ("construction", "conditional_impulse", "breaking_point_channeling", "engine_replay")}
    ch5_identity = identity_envelope.get("ch5") if isinstance(identity_envelope, Mapping) and isinstance(identity_envelope.get("ch5"), Mapping) else {}
    try:
        specialist_bundle_sha = sha256(specialist_bundle)
    except (TypeError, ValueError):
        specialist_bundle_sha = None
        errors.append("CH5_SPECIALIST_BUNDLE_NOT_CANONICAL_JSON")
    if not valid_sha(ch5_identity.get("specialist_bundle_sha256")):
        missing.append("CH5_SPECIALIST_BUNDLE_IDENTITY_HASH_MISSING")
    elif specialist_bundle_sha != ch5_identity.get("specialist_bundle_sha256"):
        errors.append("CH5_SPECIALIST_BUNDLE_HASH_MISMATCH")

    # Production MDA receipt must be externally signed by two independently
    # approved authorities. The current trust-root file intentionally has none.
    try:
        upstream_candidate_sha256 = _external_replay_sha(upstream_candidate) if isinstance(upstream_candidate, Mapping) else None
    except (TypeError, ValueError):
        upstream_candidate_sha256 = None
        errors.append("CH9_UPSTREAM_CANDIDATE_NOT_CANONICAL_FOR_MDA_BINDING")
    mda_expected = {
        "source_file_sha256": source_file_sha256,
        "ohlc_bars_sha256": ohlc_sha,
        "instrument": instrument,
        "exchange": exchange,
        "timeframe": timeframe,
        "analysis_cutoff": cutoff_text,
        "candidate_sha256": upstream_candidate_sha256,
        "ch6_receipt_sha256": ch6_receipt.get("receipt_sha256") if isinstance(ch6_receipt, Mapping) else None,
    }
    mda_validation = _verify_mda_receipt(mda_receipt, trust_roots, expected=mda_expected)
    if mda_validation.get("verified") is not True:
        errors.extend(mda_validation.get("errors") or [])
        missing.extend(mda_validation.get("missing") or [])

    contract_body = {
        "schema": SCHEMA, "contract_version": CONTRACT_VERSION,
        "candidate_id": candidate_id, "timeframe": timeframe,
        "immutable_cutoff": cutoff_text,
        "upstream_candidate_sha256": upstream_candidate_sha256,
        "ch3_ch4_ch5_candidate_identity": identity_envelope,
        "ch3_ch4_ch5_candidate_identity_sha256": identity_sha,
        "chapter5_immutable_identity": ch5_immutable,
        "chapter5_immutable_identity_sha256": upstream_candidate.get("chapter5_immutable_identity_sha256"),
        "chapter5_specialist_bundle": specialist_bundle,
        "chapter5_specialist_bundle_sha256": specialist_bundle_sha,
        "ch6_receipt": ch6_receipt,
        "ch6_receipt_validation": ch6_binding,
        "ch7_evidence": ch7_digest_payload,
        "ch7_evidence_sha256": ch7_evidence_sha,
        "ch7_proof_tree": proof_tree,
        "ch7_degree_evidence": {"same_degree_assessment": degree,
                                 "compacted_degree_derivation": compacted_degree},
        "ch8_identity": ch8_identity_payload,
        "ch8_identity_sha256": ch8_identity_sha,
        "ch8_source_structure": deepcopy(dict(ch8_tree)) if isinstance(ch8_tree, Mapping) else None,
        "ch8_source_structure_sha256": ch8_structure_sha,
        "ch8_evidence_binding": deepcopy(dict(ch8_binding)) if isinstance(ch8_binding, Mapping) else None,
        "ch8_evidence_binding_sha256": ch8_binding_sha,
        "ch8_source_evaluation": deepcopy(dict(ch8_source_eval)) if isinstance(ch8_source_eval, Mapping) else None,
        "ch8_source_evaluation_sha256": ch8_source_eval_sha,
        "ch8_evidence_input": deepcopy(dict(ch8_input_envelope)) if isinstance(ch8_input_envelope, Mapping) else None,
        "ch8_evidence_input_sha256": ch8_evidence_input_sha,
        "ohlc_evidence": {
            "source_file_sha256": source_file_sha256,
            "instrument": instrument, "exchange": exchange,
            "normalized_bars_sha256": ohlc_sha,
            "normalized_bars": bars,
            "observed_path_sha256": binding.get("observed_path_sha256"),
            "bar_count": len(bars) if bars else 0,
            "first_bar_timestamp_utc": bars[0]["timestamp_utc"] if bars else None,
            "last_bar_timestamp_utc": bars[-1]["timestamp_utc"] if bars else None,
            "ch6_local_binding": binding,
            "mda_2_1_receipt": mda_receipt,
            "mda_ledger_sha256": mda_validation.get("mda_ledger_sha256"),
            "mda_2_1_validation": mda_validation,
        },
        "pivot_lineage": {**pivot_summary,
            "pivot_ledger": pivot_ledger, "endpoints": endpoints,
            "ch3_source_pivot_ledger_sha256": _identity_ch3.get("pivot_ledger_sha256"),
            "ch4_selected_pivot_ledger_sha256": _identity_ch4.get("pivot_ledger_sha256"),
            "ch5_selected_pivot_ledger_sha256": ch5_immutable.get("pivot_ledger_sha256") if isinstance(ch5_immutable, Mapping) else None},
        "identity_validation": identity,
        "diagnostic_evaluation_preserved": True,
        "interpretation_eligibility_scope": "AUTHORITATIVE_SOURCE_LINKED_INTERPRETATION_ONLY",
        "content_binding_status": "PASS" if not errors else "FAIL",
        "authentication_status": "PASS" if mda_validation.get("verified") is True else ("FAIL" if mda_validation.get("status") == "FAILED_VALIDATION" else "UNTESTABLE"),
        "provider_authentication": "VERIFIED_TWO_AUTHORITY_MDA_2_1" if mda_validation.get("verified") else "NOT_VERIFIED",
        "authority": "EVIDENCE_INPUT_ONLY_NO_FINAL_LOCK_GRANT",
    }
    measured = _derive_ch9_measured_evidence(
        candidate_id=candidate_id, identity_envelope=identity_envelope,
        ch7_evidence=ch7_digest_payload,
        ch7_degree_evidence={"same_degree_assessment": degree, "compacted_degree_derivation": compacted_degree},
        ch5_immutable_identity=ch5_immutable, specialist_bundle=specialist_bundle,
        ohlc_evidence=contract_body["ohlc_evidence"], immutable_cutoff=cutoff_text,
        authentication_verified=mda_validation.get("verified") is True,
        identity_sha256=identity_sha)
    contract_body["measured_ch9_evidence"] = measured
    if measured.get("content_binding_status") == "FAIL":
        errors.extend(measured.get("errors") or ["CH9_MEASURED_EVIDENCE_CONTENT_BINDING_FAILED"])
    contract_body["content_binding_status"] = "PASS" if not errors else "FAIL"
    try:
        contract_digest = sha256(contract_body)
    except (TypeError, ValueError):
        contract_digest = None
        errors.append("CH9_EVIDENCE_INPUT_NOT_CANONICAL_JSON")

    status = "EVIDENCE_VERIFIED" if not errors and not missing and mda_validation.get("verified") is True else (
        "FAILED_VALIDATION" if errors else "UNTESTABLE")
    return {
        **contract_body, "contract_sha256": contract_digest,
        "status": status, "evidence_status": status,
        "errors": sorted(set(errors)), "missing": sorted(set(missing)),
        "eligible_for_ch9_rule_evaluation": status == "EVIDENCE_VERIFIED",
        "diagnostic_evaluation_preserved": True,
        "interpretation_eligibility_scope": "AUTHORITATIVE_SOURCE_LINKED_INTERPRETATION_ONLY",
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }


def validate_contract(contract: Any, *, trust_roots: Any, ch7_engine_path: Optional[str] = None) -> dict[str, Any]:
    """Independently revalidate a serialized contract; never grant lock authority."""
    if not isinstance(contract, Mapping):
        return {"status": "FAILED_VALIDATION", "errors": ["CH9_EVIDENCE_INPUT_NOT_A_MAPPING"],
                "final_lock_permitted": False, "certification_authority": "NONE"}
    errors: list[str] = []
    missing: list[str] = []
    if contract.get("schema") != SCHEMA or contract.get("contract_version") != CONTRACT_VERSION:
        errors.append("CH9_EVIDENCE_INPUT_SCHEMA_OR_VERSION_MISMATCH")
    declared = contract.get("contract_sha256")
    body = {k: v for k, v in contract.items() if k not in {"contract_sha256", "status", "evidence_status", "errors", "missing", "eligible_for_ch9_rule_evaluation", "final_lock_permitted", "certification_authority", "structural_mutation_allowed"}}
    try:
        if not valid_sha(declared) or sha256(body) != declared:
            errors.append("CH9_EVIDENCE_INPUT_CONTRACT_HASH_MISMATCH")
    except (TypeError, ValueError):
        errors.append("CH9_EVIDENCE_INPUT_NOT_CANONICAL_JSON")

    candidate_id = contract.get("candidate_id")
    identity_envelope = contract.get("ch3_ch4_ch5_candidate_identity")
    identity_sha = contract.get("ch3_ch4_ch5_candidate_identity_sha256")
    ch6_receipt = contract.get("ch6_receipt")
    ch5_immutable = contract.get("chapter5_immutable_identity")
    if not isinstance(ch5_immutable, Mapping):
        missing.append("CH5_IMMUTABLE_IDENTITY_ENVELOPE_MISSING")
    else:
        if sha256(ch5_immutable) != contract.get("chapter5_immutable_identity_sha256"):
            errors.append("CH5_IMMUTABLE_IDENTITY_CONTENT_HASH_MISMATCH")
        _id_ch3 = identity_envelope.get("ch3") if isinstance(identity_envelope, Mapping) and isinstance(identity_envelope.get("ch3"), Mapping) else {}
        _id_ch4 = identity_envelope.get("ch4") if isinstance(identity_envelope, Mapping) and isinstance(identity_envelope.get("ch4"), Mapping) else {}
        if _instant(_id_ch3.get("as_of")) != _instant(contract.get("immutable_cutoff")) or _instant(ch5_immutable.get("as_of")) != _instant(contract.get("immutable_cutoff")):
            errors.append("CH3_CH5_SERIALIZED_CUTOFF_BINDING_MISMATCH")
        if _id_ch3.get("pivot_ledger_sha256") != ch5_immutable.get("ch3_pivot_ledger_sha256"):
            errors.append("CH3_CH5_SERIALIZED_SOURCE_PIVOT_HASH_MISMATCH")
        if _id_ch4.get("pivot_ledger_sha256") != ch5_immutable.get("pivot_ledger_sha256"):
            errors.append("CH4_CH5_SERIALIZED_SELECTED_PIVOT_HASH_MISMATCH")
    try:
        ch7_validator = _load_ch7(ch7_engine_path)
        identity_payload = {
            "candidate_id": candidate_id,
            "chapter5_immutable_identity_sha256": (identity_envelope.get("ch5") or {}).get("immutable_identity_sha256") if isinstance(identity_envelope, Mapping) else None,
            "ch3_ch4_ch5_candidate_identity": identity_envelope,
            "ch3_ch4_ch5_candidate_identity_sha256": identity_sha,
        }
        identity_validation = ch7_validator.validate_candidate_identity(identity_payload)
        if identity_validation.get("valid") is not True:
            errors.extend(identity_validation.get("errors") or [])
            missing.extend(identity_validation.get("missing") or [])
        receipt_validation = ch7_validator.validate_ch6_receipt(ch6_receipt, identity_validation)
        if receipt_validation.get("valid") is not True:
            errors.extend(receipt_validation.get("errors") or [])
            missing.extend(receipt_validation.get("missing") or [])
    except Exception as exc:
        missing.append(f"CH7_REVALIDATOR_UNAVAILABLE:{type(exc).__name__}")
        identity_validation = {"valid": False}

    ch7_evidence = contract.get("ch7_evidence") if isinstance(contract.get("ch7_evidence"), Mapping) else {}
    complexity = ch7_evidence.get("complexity_derivation") if isinstance(ch7_evidence.get("complexity_derivation"), Mapping) else {}
    if complexity.get("status") != "PASS":
        missing.append("CH7_RECURSIVE_COMPLEXITY_NOT_PASS")
    proof_tree = contract.get("ch7_proof_tree")
    if not isinstance(proof_tree, Mapping):
        missing.append("CH7_PROOF_TREE_MISSING")
    else:
        try:
            proof_sha = sha256(proof_tree)
        except (TypeError, ValueError):
            proof_sha = None
            errors.append("CH7_PROOF_TREE_NOT_CANONICAL_JSON")
        if proof_sha != ch7_evidence.get("proof_tree_sha256") or proof_sha != complexity.get("proof_tree_sha256"):
            errors.append("CH7_PROOF_TREE_HASH_MISMATCH")
        if proof_tree.get("schema") != CH7_TREE_SCHEMA:
            errors.append("CH7_PROOF_TREE_SCHEMA_MISMATCH")
        if proof_tree.get("root_candidate_id") != candidate_id or proof_tree.get("root_identity_sha256") != identity_sha:
            errors.append("CH7_PROOF_TREE_IDENTITY_LINK_MISMATCH")
    if ch7_evidence.get("candidate_id") != candidate_id or ch7_evidence.get("identity_sha256") != identity_sha:
        errors.append("CH7_EVIDENCE_IDENTITY_LINK_MISMATCH")
    degree = contract.get("ch7_degree_evidence") if isinstance(contract.get("ch7_degree_evidence"), Mapping) else {}
    same_degree = degree.get("same_degree_assessment") if isinstance(degree.get("same_degree_assessment"), Mapping) else {}
    compacted_degree = degree.get("compacted_degree_derivation") if isinstance(degree.get("compacted_degree_derivation"), Mapping) else {}
    if same_degree.get("candidate_id") != candidate_id or same_degree.get("status") not in ("PASS", "NOT_APPLICABLE"):
        missing.append("CH7_DEGREE_EVIDENCE_NOT_RESOLVED_OR_IDENTITY_MISMATCH")
    if compacted_degree.get("status") not in ("PASS", "NOT_APPLICABLE"):
        missing.append("CH7_COMPACTED_DEGREE_EVIDENCE_NOT_RESOLVED")
    try:
        expected_ch7_sha = sha256({"candidate_id": candidate_id, "identity_sha256": identity_sha,
            "complexity_derivation": ch7_evidence.get("complexity_derivation"),
            "proof_tree_sha256": ch7_evidence.get("proof_tree_sha256"),
            "degree_assessment": same_degree, "compacted_degree_derivation": compacted_degree})
        if expected_ch7_sha != contract.get("ch7_evidence_sha256"):
            errors.append("CH7_EVIDENCE_DIGEST_MISMATCH")
    except (TypeError, ValueError):
        errors.append("CH7_EVIDENCE_NOT_CANONICAL_JSON")

    ch8_identity = contract.get("ch8_identity") if isinstance(contract.get("ch8_identity"), Mapping) else {}
    try:
        if sha256(ch8_identity) != contract.get("ch8_identity_sha256"):
            errors.append("CH8_IDENTITY_DIGEST_MISMATCH")
    except (TypeError, ValueError):
        errors.append("CH8_IDENTITY_NOT_CANONICAL_JSON")
    if ch8_identity.get("candidate_id") != candidate_id or ch8_identity.get("ch3_ch4_ch5_candidate_identity_sha256") != identity_sha:
        errors.append("CH8_IDENTITY_UPSTREAM_LINK_MISMATCH")
    if not valid_sha(ch8_identity.get("ch8_input_record_sha256")) or not valid_sha(ch8_identity.get("ch8_candidate_audit_hash")) or not valid_sha(ch8_identity.get("ch8_aggregate_audit_hash")):
        missing.append("CH8_INPUT_OR_AUDIT_DIGEST_MISSING")

    ch8_tree = contract.get("ch8_source_structure")
    ch8_binding = contract.get("ch8_evidence_binding")
    ch8_source_eval = contract.get("ch8_source_evaluation")
    if not isinstance(ch8_tree, Mapping):
        missing.append("CH8_SERIALIZED_SOURCE_STRUCTURE_MISSING")
    else:
        if ch8_tree.get("schema") != "CH8-SOURCE-STRUCTURE-1.0" or ch8_tree.get("candidate_id") != candidate_id:
            errors.append("CH8_SERIALIZED_SOURCE_STRUCTURE_IDENTITY_OR_SCHEMA_MISMATCH")
        if str(ch8_tree.get("timeframe") or "").upper() != str(contract.get("timeframe") or "").upper():
            errors.append("CH8_SERIALIZED_SOURCE_STRUCTURE_TIMEFRAME_MISMATCH")
        if _instant(ch8_tree.get("cutoff")) != _instant(contract.get("immutable_cutoff")):
            errors.append("CH8_SERIALIZED_SOURCE_STRUCTURE_CUTOFF_MISMATCH")
        if sha256(ch8_tree) != contract.get("ch8_source_structure_sha256"):
            errors.append("CH8_SERIALIZED_SOURCE_STRUCTURE_HASH_MISMATCH")
    if not isinstance(ch8_binding, Mapping):
        missing.append("CH8_SERIALIZED_EVIDENCE_BINDING_MISSING")
    else:
        if sha256(ch8_binding) != contract.get("ch8_evidence_binding_sha256"):
            errors.append("CH8_SERIALIZED_EVIDENCE_BINDING_HASH_MISMATCH")
        if ch8_binding.get("schema") != "CH8_FULLSTACK_EVIDENCE_INPUT_1_0" or ch8_binding.get("status") != "CONTENT_BOUND":
            errors.append("CH8_SERIALIZED_EVIDENCE_BINDING_NOT_CONTENT_BOUND")
        if ch8_binding.get("candidate_identity_sha256") != identity_sha:
            errors.append("CH8_SERIALIZED_EVIDENCE_BINDING_COMPOSITE_IDENTITY_MISMATCH")
        if ch8_binding.get("chapter5_immutable_identity_sha256") != contract.get("chapter5_immutable_identity_sha256"):
            errors.append("CH8_SERIALIZED_EVIDENCE_BINDING_CH5_IDENTITY_MISMATCH")
        if ch8_binding.get("ch6_receipt_sha256") != (ch6_receipt.get("receipt_sha256") if isinstance(ch6_receipt, Mapping) else None):
            errors.append("CH8_SERIALIZED_EVIDENCE_BINDING_CH6_RECEIPT_MISMATCH")
        if ch8_binding.get("ch7_proof_tree_sha256") != (sha256(contract.get("ch7_proof_tree")) if isinstance(contract.get("ch7_proof_tree"), Mapping) else None):
            errors.append("CH8_SERIALIZED_EVIDENCE_BINDING_CH7_PROOF_MISMATCH")
        tree_lineage = ch8_binding.get("tree_lineage") if isinstance(ch8_binding.get("tree_lineage"), Mapping) else {}
        if tree_lineage.get("status") != "CONTENT_BOUND" or tree_lineage.get("chapter8_structure_sha256") != contract.get("ch8_source_structure_sha256"):
            errors.append("CH8_SERIALIZED_TREE_LINEAGE_MISMATCH")
    if not isinstance(ch8_source_eval, Mapping):
        missing.append("CH8_SERIALIZED_SOURCE_EVALUATION_MISSING")
    else:
        if sha256(ch8_source_eval) != contract.get("ch8_source_evaluation_sha256"):
            errors.append("CH8_SERIALIZED_SOURCE_EVALUATION_HASH_MISMATCH")
        source_evidence = ch8_source_eval.get("evidence") if isinstance(ch8_source_eval.get("evidence"), Mapping) else {}
        if source_evidence.get("status") == "FAILED_VALIDATION":
            errors.append("CH8_SERIALIZED_SOURCE_EVALUATION_FAILED_VALIDATION")
        elif (source_evidence.get("status") == "UNTESTABLE"
              or not valid_sha(source_evidence.get("ohlc_content_sha256"))
              or not valid_sha(source_evidence.get("pivot_ledger_content_sha256"))):
            missing.append("CH8_SERIALIZED_SOURCE_EVALUATION_NOT_MEASURED")
        if isinstance(ch8_tree, Mapping):
            if source_evidence.get("ohlc_content_sha256") != ch8_tree.get("ohlc_sha256"):
                errors.append("CH8_SERIALIZED_SOURCE_EVALUATION_OHLC_HASH_MISMATCH")
            if source_evidence.get("pivot_ledger_content_sha256") != ch8_tree.get("pivot_ledger_sha256"):
                errors.append("CH8_SERIALIZED_SOURCE_EVALUATION_PIVOT_HASH_MISMATCH")
    if ch8_identity.get("ch8_evidence_bridge_status") != "CONTENT_BOUND":
        errors.append("CH8_IDENTITY_BRIDGE_STATUS_NOT_CONTENT_BOUND")
    if ch8_identity.get("ch8_source_structure_sha256") != contract.get("ch8_source_structure_sha256"):
        errors.append("CH8_IDENTITY_STRUCTURE_HASH_POINTER_MISMATCH")
    if ch8_identity.get("ch8_evidence_binding_sha256") != contract.get("ch8_evidence_binding_sha256"):
        errors.append("CH8_IDENTITY_BINDING_HASH_POINTER_MISMATCH")
    if ch8_identity.get("ch8_source_evaluation_sha256") != contract.get("ch8_source_evaluation_sha256"):
        errors.append("CH8_IDENTITY_SOURCE_EVALUATION_HASH_POINTER_MISMATCH")
    if ch8_identity.get("ch8_evidence_input_sha256") != contract.get("ch8_evidence_input_sha256"):
        errors.append("CH8_IDENTITY_EVIDENCE_INPUT_HASH_POINTER_MISMATCH")
    ch8_evidence_input = contract.get("ch8_evidence_input")
    if not isinstance(ch8_evidence_input, Mapping):
        missing.append("CH8_SERIALIZED_FULL_EVIDENCE_INPUT_ENVELOPE_MISSING")
    else:
        if sha256(ch8_evidence_input) != contract.get("ch8_evidence_input_sha256"):
            errors.append("CH8_SERIALIZED_FULL_EVIDENCE_INPUT_HASH_MISMATCH")
        if ch8_evidence_input.get("schema") != "CH8_FULLSTACK_EVIDENCE_INPUT_1_0":
            errors.append("CH8_SERIALIZED_FULL_EVIDENCE_INPUT_SCHEMA_MISMATCH")
        if ch8_evidence_input.get("candidate_identity_sha256") != identity_sha or ch8_evidence_input.get("chapter5_immutable_identity_sha256") != contract.get("chapter5_immutable_identity_sha256"):
            errors.append("CH8_SERIALIZED_FULL_EVIDENCE_INPUT_IDENTITY_MISMATCH")
        embedded = ch8_evidence_input.get("upstream_candidate_evidence_envelope")
        embedded_sha = ch8_evidence_input.get("upstream_candidate_evidence_envelope_sha256")
        if not isinstance(embedded, Mapping):
            missing.append("CH8_SERIALIZED_UPSTREAM_CANDIDATE_ENVELOPE_MISSING")
        elif sha256(embedded) != embedded_sha or embedded_sha != contract.get("upstream_candidate_sha256"):
            errors.append("CH8_SERIALIZED_UPSTREAM_CANDIDATE_ENVELOPE_HASH_MISMATCH")
        if ch8_evidence_input.get("ch6_receipt") != ch6_receipt:
            errors.append("CH8_SERIALIZED_EVIDENCE_INPUT_CH6_RECEIPT_MISMATCH")
        embedded_ch7_input = ch8_evidence_input.get("ch7_input_record")
        embedded_ch7_result = ch8_evidence_input.get("ch7_candidate_result")
        if not isinstance(embedded_ch7_input, Mapping) or not isinstance(embedded_ch7_result, Mapping):
            missing.append("CH8_SERIALIZED_CH7_INPUT_OR_RESULT_MISSING")
        else:
            if sha256(embedded_ch7_input.get("verified_structure_tree")) != sha256(proof_tree):
                errors.append("CH8_SERIALIZED_CH7_PROOF_TREE_CONTENT_MISMATCH")
            if embedded_ch7_result.get("candidate_id") != candidate_id:
                errors.append("CH8_SERIALIZED_CH7_RESULT_CANDIDATE_MISMATCH")
            embedded_complexity = embedded_ch7_result.get("complexity_derivation")
            if embedded_complexity != ch7_evidence.get("complexity_derivation"):
                errors.append("CH8_SERIALIZED_CH7_RESULT_COMPLEXITY_MISMATCH")
        if ch8_evidence_input.get("binding") != ch8_binding:
            errors.append("CH8_SERIALIZED_EVIDENCE_INPUT_BINDING_MISMATCH")
        if isinstance(embedded_ch7_input, Mapping):
            if ch8_binding.get("ch7_input_record_sha256") != sha256(embedded_ch7_input):
                errors.append("CH8_SERIALIZED_BINDING_CH7_INPUT_HASH_MISMATCH")
            embedded_proof = embedded_ch7_input.get("verified_structure_tree")
            if ch8_binding.get("ch7_proof_tree_sha256") != (sha256(embedded_proof) if isinstance(embedded_proof, Mapping) else None):
                errors.append("CH8_SERIALIZED_BINDING_CH7_PROOF_HASH_MISMATCH")
        if isinstance(embedded_ch7_result, Mapping) and ch8_binding.get("ch7_candidate_result_sha256") != sha256(embedded_ch7_result):
            errors.append("CH8_SERIALIZED_BINDING_CH7_RESULT_HASH_MISMATCH")

    ohlc = contract.get("ohlc_evidence") if isinstance(contract.get("ohlc_evidence"), Mapping) else {}
    bars = _normalize_bars(ohlc.get("normalized_bars"))
    if bars is None:
        missing.append("NORMALIZED_OHLC_BARS_MISSING_OR_INVALID")
    else:
        if sha256(bars) != ohlc.get("normalized_bars_sha256"):
            errors.append("NORMALIZED_OHLC_BAR_HASH_MISMATCH")
        if len(bars) != ohlc.get("bar_count") or bars[0].get("timestamp_utc") != ohlc.get("first_bar_timestamp_utc") or bars[-1].get("timestamp_utc") != ohlc.get("last_bar_timestamp_utc"):
            errors.append("OHLC_BAR_SUMMARY_MISMATCH")
    cutoff = _instant(contract.get("immutable_cutoff"))
    if cutoff is None:
        missing.append("IMMUTABLE_CUTOFF_MISSING_OR_INVALID")
    elif bars and any(_instant(x["timestamp_utc"]) > cutoff for x in bars):
        errors.append("OHLC_AFTER_IMMUTABLE_CUTOFF")
    if isinstance(ch8_tree, Mapping) and bars:
        tree_bars = _normalize_bars(ch8_tree.get("ohlc_bars"))
        if tree_bars is None:
            missing.append("CH8_SERIALIZED_TREE_OHLC_PATH_MISSING_OR_INVALID")
        else:
            bars_by_index = {row["bar_index"]: row for row in bars}
            for tree_bar in tree_bars:
                if bars_by_index.get(tree_bar["bar_index"]) != tree_bar:
                    errors.append(f"CH8_SERIALIZED_TREE_OHLC_CONTENT_MISMATCH:{tree_bar['bar_index']}")
    if not valid_sha(ohlc.get("source_file_sha256")):
        missing.append("OHLC_SOURCE_FILE_DIGEST_MISSING")
    if isinstance(ch8_binding, Mapping):
        if ch8_binding.get("ohlc_source_file_sha256") != ohlc.get("source_file_sha256"):
            errors.append("CH8_BINDING_OHLC_SOURCE_FILE_SHA256_MISMATCH")
        if ch8_binding.get("observed_ohlc_path_sha256") != ohlc.get("normalized_bars_sha256"):
            errors.append("CH8_BINDING_OBSERVED_OHLC_PATH_SHA256_MISMATCH")
    binding = ohlc.get("ch6_local_binding") if isinstance(ohlc.get("ch6_local_binding"), Mapping) else {}
    if binding.get("candidate_id") != candidate_id or binding.get("timeframe") != contract.get("timeframe"):
        errors.append("CH6_OHLC_BINDING_IDENTITY_OR_TIMEFRAME_MISMATCH")
    if binding.get("observed_path_sha256") != ohlc.get("normalized_bars_sha256"):
        errors.append("CH6_OHLC_BINDING_OBSERVED_PATH_DIGEST_MISMATCH")
    if binding.get("declared_source_file_sha256") != ohlc.get("source_file_sha256"):
        errors.append("CH6_OHLC_BINDING_SOURCE_FILE_DIGEST_MISMATCH")
    if binding.get("measurement_authority") != "CONTENT_BOUND_NONCANONICAL_INPUT":
        errors.append("CH6_OHLC_BINDING_NOT_MARKED_NONCANONICAL")
    if bars and (binding.get("bar_count") != len(bars) or binding.get("first_bar_index") != bars[0]["bar_index"] or binding.get("last_bar_index") != bars[-1]["bar_index"]):
        errors.append("CH6_OHLC_BINDING_BAR_RANGE_OR_COUNT_MISMATCH")
    pivot = contract.get("pivot_lineage") if isinstance(contract.get("pivot_lineage"), Mapping) else {}
    pivot_summary, pivot_errors = _validate_pivot_lineage(pivot.get("pivot_ledger"), pivot.get("pivot_ledger_sha256"),
        pivot.get("endpoints"), bars or [], cutoff or dt.datetime.min.replace(tzinfo=dt.timezone.utc))
    errors.extend(pivot_errors)
    for field in ("status", "pivot_count", "endpoint_count", "aligned_endpoint_count", "pivot_ledger_sha256"):
        if pivot.get(field) != pivot_summary.get(field):
            errors.append(f"PIVOT_LINEAGE_SUMMARY_FIELD_MISMATCH:{field}")
    for field in ("ch3_source_pivot_ledger_sha256", "ch4_selected_pivot_ledger_sha256", "ch5_selected_pivot_ledger_sha256"):
        if not valid_sha(pivot.get(field)):
            missing.append(f"{field.upper()}_MISSING_OR_INVALID")
    if pivot.get("ch4_selected_pivot_ledger_sha256") != pivot.get("ch5_selected_pivot_ledger_sha256"):
        errors.append("CH4_CH5_SELECTED_PIVOT_LEDGER_HASH_MISMATCH")
    if pivot.get("ch3_source_pivot_ledger_sha256") != ch5_immutable.get("ch3_pivot_ledger_sha256"):
        errors.append("CH3_CH5_SOURCE_PIVOT_LEDGER_HASH_MISMATCH")
    if isinstance(ch8_tree, Mapping):
        source_pivots = {str(x.get("pivot_id")): x for x in (pivot.get("pivot_ledger") or []) if isinstance(x, Mapping)}
        tree_pivots = ch8_tree.get("pivots")
        if not isinstance(tree_pivots, list) or not tree_pivots:
            missing.append("CH8_SERIALIZED_TREE_PIVOT_ROWS_MISSING")
        else:
            for tree_pivot in tree_pivots:
                if not isinstance(tree_pivot, Mapping):
                    errors.append("CH8_SERIALIZED_TREE_PIVOT_ROW_INVALID")
                    continue
                pid = str(tree_pivot.get("pivot_id") or "")
                source_pivot = source_pivots.get(pid)
                if source_pivot is None:
                    errors.append(f"CH8_SERIALIZED_TREE_PIVOT_NOT_IN_CH5_LEDGER:{pid}")
                    continue
                source_kind = source_pivot.get("kind", source_pivot.get("pivot_type"))
                tree_kind = tree_pivot.get("kind", tree_pivot.get("pivot_type"))
                if (source_pivot.get("bar_index", source_pivot.get("index")) != tree_pivot.get("bar_index", tree_pivot.get("index"))
                        or source_kind != tree_kind
                        or _instant(source_pivot.get("timestamp")) != _instant(tree_pivot.get("timestamp"))
                        or _safe_number(source_pivot.get("price")) != _safe_number(tree_pivot.get("price"))):
                    errors.append(f"CH8_SERIALIZED_TREE_PIVOT_CONTENT_MISMATCH:{pid}")

    mda_expected = {
        "source_file_sha256": ohlc.get("source_file_sha256"),
        "ohlc_bars_sha256": ohlc.get("normalized_bars_sha256"),
        "instrument": ohlc.get("instrument"), "exchange": ohlc.get("exchange"),
        "timeframe": contract.get("timeframe"), "analysis_cutoff": contract.get("immutable_cutoff"),
        "candidate_sha256": contract.get("upstream_candidate_sha256"),
        "ch6_receipt_sha256": ch6_receipt.get("receipt_sha256") if isinstance(ch6_receipt, Mapping) else None,
    }
    mda_validation = _verify_mda_receipt(ohlc.get("mda_2_1_receipt"), trust_roots, expected=mda_expected)
    if mda_validation.get("verified") is not True:
        errors.extend(mda_validation.get("errors") or [])
        missing.extend(mda_validation.get("missing") or [])
    if mda_validation.get("mda_ledger_sha256") != ohlc.get("mda_ledger_sha256"):
        errors.append("MDA_LEDGER_SHA256_SUMMARY_MISMATCH")

    specialist_bundle = contract.get("chapter5_specialist_bundle") if isinstance(contract.get("chapter5_specialist_bundle"), Mapping) else {}
    declared_bundle_sha = contract.get("chapter5_specialist_bundle_sha256")
    ch5_identity = identity_envelope.get("ch5") if isinstance(identity_envelope, Mapping) and isinstance(identity_envelope.get("ch5"), Mapping) else {}
    try:
        actual_bundle_sha = sha256(specialist_bundle)
    except (TypeError, ValueError):
        actual_bundle_sha = None
        errors.append("CH5_SPECIALIST_BUNDLE_NOT_CANONICAL_JSON")
    if actual_bundle_sha != declared_bundle_sha or actual_bundle_sha != ch5_identity.get("specialist_bundle_sha256"):
        errors.append("CH5_SPECIALIST_BUNDLE_HASH_MISMATCH")
    expected_measured = _derive_ch9_measured_evidence(
        candidate_id=candidate_id, identity_envelope=identity_envelope,
        ch7_evidence=ch7_evidence, ch7_degree_evidence=degree,
        ch5_immutable_identity=ch5_immutable, specialist_bundle=specialist_bundle,
        ohlc_evidence=ohlc, immutable_cutoff=contract.get("immutable_cutoff"),
        authentication_verified=mda_validation.get("verified") is True,
        identity_sha256=identity_sha)
    measured = contract.get("measured_ch9_evidence") if isinstance(contract.get("measured_ch9_evidence"), Mapping) else {}
    try:
        # Authentication can legitimately change from PASS to UNTESTABLE when a
        # verifier lacks the active production trust roots. Compare the measured
        # content, not that verifier-local authentication outcome. The MDA check
        # above independently controls the returned contract status.
        def _measurement_content_only(value):
            clone = deepcopy(dict(value))
            for field in ("authentication_status", "evidence_status", "authority"):
                clone.pop(field, None)
            return clone
        if sha256(_measurement_content_only(expected_measured)) != sha256(_measurement_content_only(measured)):
            errors.append("CH9_MEASURED_EVIDENCE_RECOMPUTATION_MISMATCH")
    except (TypeError, ValueError):
        errors.append("CH9_MEASURED_EVIDENCE_NOT_CANONICAL_JSON")

    status = "FAILED_VALIDATION" if errors else "UNTESTABLE" if missing else "EVIDENCE_VERIFIED"
    return {"status": status, "errors": sorted(set(errors)), "missing": sorted(set(missing)),
            "contract_sha256": declared, "identity_validation": identity_validation,
            "ch6_receipt_validation": receipt_validation if 'receipt_validation' in locals() else None,
            "pivot_lineage_validation": pivot_summary, "mda_validation": mda_validation,
            "measured_ch9_evidence": expected_measured,
            "eligible_for_ch9_rule_evaluation": status == "EVIDENCE_VERIFIED",
            "diagnostic_evaluation_preserved": True,
            "interpretation_eligibility_scope": "AUTHORITATIVE_SOURCE_LINKED_INTERPRETATION_ONLY",
            "final_lock_permitted": False, "certification_authority": "NONE",
            "structural_mutation_allowed": False}


__all__ = ["SCHEMA", "CONTRACT_VERSION", "build_candidate_evidence_input", "validate_contract", "sha256", "canonical_bytes"]
