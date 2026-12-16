#!/usr/bin/env python3
"""Authenticated Chapter 12 Localized Progress Label Change contract 1.0.

The signed envelope binds a localized label proposal to the exact candidate,
its unchanged completed-segment geometry, the input OHLC close/time series,
a source-recognized post-correction new-high event, and the degree transition.
Only the release-pinned CH6 provider + independent-adjudicator trust roots are
accepted. Caller-supplied roots, trigger strings, PASS flags and replay claims
are never authority.

The current source-recognized trigger implemented here is deliberately narrow:
after a completed impulse ending at wave 5, a correction occurs and price then
makes a strictly higher high. Other Chapter 12 examples remain UNTESTABLE until
their separate evidence predicates are source-attested and implemented.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Mapping, Optional

SCHEMA = "CH12_LOCALIZED_LABEL_CHANGE_EVIDENCE_INPUT_1_0"
CONTRACT_VERSION = "1.0"
SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0cbd1041d8fe1787437c5c4585"
TRIGGER_TYPE = "POST_CORRECTION_NEW_HIGH_AFTER_PREVIOUS_IMPULSE_WAVE5"
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
REQUIRED_ROLES = ("MARKET_DATA_PROVIDER", "INDEPENDENT_CH6_ADJUDICATOR")


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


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


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return out if math.isfinite(out) else None


def _pinned_roots() -> tuple[Optional[dict[str, Any]], dict[str, Any]]:
    """Reuse the CH12 Missing-Waves loader, which pins the exact CH6 file hash."""
    try:
        from neowave_ch12_missing_wave_evidence_input_contract_v1 import _load_pinned_trust_roots
        return _load_pinned_trust_roots()
    except Exception as exc:
        return None, {"status": "PINNED_TRUST_ROOT_LOADER_UNAVAILABLE",
                      "error_type": type(exc).__name__}


def _verify_signature(envelope: Any, role: str, roots: Mapping[str, Any], payload: Mapping[str, Any]) -> tuple[bool, str, Optional[str]]:
    if not isinstance(envelope, Mapping):
        return False, "SIGNED_ENVELOPE_MISSING", None
    if set(envelope) != {"key_id", "signature_base64"}:
        return False, "SIGNATURE_ENVELOPE_KEYS_NOT_CLOSED", None
    key_id = str(envelope.get("key_id") or "")
    roots_list = roots.get("trust_roots") if isinstance(roots.get("trust_roots"), list) else []
    root_map = {str(row.get("key_id")): row for row in roots_list
                if isinstance(row, Mapping) and row.get("key_id") and row.get("status") == "ACTIVE"}
    root = root_map.get(key_id)
    if not isinstance(root, Mapping):
        return False, "SIGNING_KEY_NOT_PINNED_IN_EXTERNAL_TRUST_STORE", key_id or None
    if root.get("authority_role") != role:
        return False, "SIGNING_KEY_ROLE_MISMATCH", key_id
    if root.get("status") != "ACTIVE":
        return False, "SIGNING_KEY_NOT_ACTIVE", key_id
    if not isinstance(root.get("authority_id"), str) or not root.get("authority_id").strip():
        return False, "SIGNING_ROOT_AUTHORITY_ID_MISSING", key_id
    signature_text = envelope.get("signature_base64")
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(str(root.get("public_key_hex") or "")))
        signature = base64.b64decode(str(signature_text or ""), validate=True)
        pub.verify(signature, canonical_bytes(payload))
    except Exception as exc:  # signature/encoding/key failure is a validation failure
        return False, f"SIGNATURE_INVALID:{type(exc).__name__}", key_id
    return True, "SIGNATURE_VERIFIED_AGAINST_PINNED_CH6_ROOT", key_id


def _normalize_expected_rows(rows: Any) -> Optional[list[list[Any]]]:
    if not isinstance(rows, list) or not rows:
        return None
    out: list[list[Any]] = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            return None
        index, price, raw_time = row
        if isinstance(index, bool) or not isinstance(index, int):
            return None
        p = _number(price)
        stamp = _instant(raw_time)
        if p is None or stamp is None:
            return None
        out.append([index, p, stamp])
    return out


def _validate_bars_and_series(payload: Mapping[str, Any], expected: Mapping[str, Any], errors: list[str], missing: list[str]) -> Optional[dict[int, dict[str, Any]]]:
    raw_bars = payload.get("normalized_bars")
    if not isinstance(raw_bars, list) or not raw_bars:
        missing.append("LPLC_AUTHENTICATED_NORMALIZED_OHLC_MISSING")
        return None
    normalized: list[dict[str, Any]] = []
    bars_by_index: dict[int, dict[str, Any]] = {}
    previous_index: Optional[int] = None
    previous_time: Optional[dt.datetime] = None
    cutoff = _instant(payload.get("immutable_cutoff"))
    if cutoff is None:
        missing.append("LPLC_IMMUTABLE_CUTOFF_MISSING_OR_INVALID")
    for row_i, raw in enumerate(raw_bars):
        if not isinstance(raw, Mapping):
            errors.append(f"LPLC_OHLC_ROW_{row_i}_NOT_A_MAPPING")
            continue
        if set(raw) != {"bar_index", "timestamp_utc", "open", "high", "low", "close"}:
            errors.append(f"LPLC_OHLC_ROW_{row_i}_KEYS_NOT_CLOSED")
            continue
        idx = raw.get("bar_index")
        stamp = _instant(raw.get("timestamp_utc"))
        values = [_number(raw.get(k)) for k in ("open", "high", "low", "close")]
        if isinstance(idx, bool) or not isinstance(idx, int) or stamp is None or any(v is None for v in values):
            errors.append(f"LPLC_OHLC_ROW_{row_i}_INVALID_INDEX_TIME_OR_PRICE")
            continue
        op, hi, lo, close = values
        if hi < lo or hi < max(op, close) or lo > min(op, close):
            errors.append(f"LPLC_OHLC_ROW_{row_i}_INVALID_OHLC_RELATION")
        if previous_index is not None and idx != previous_index + 1:
            errors.append("LPLC_OHLC_BAR_INDEX_NOT_CONTIGUOUS")
        if previous_time is not None and stamp <= previous_time:
            errors.append("LPLC_OHLC_TIMESTAMPS_NOT_STRICTLY_INCREASING")
        if cutoff is not None and stamp > cutoff:
            errors.append("LPLC_OHLC_BAR_AFTER_IMMUTABLE_CUTOFF")
        bar = {"bar_index": idx,
               "timestamp_utc": stamp.isoformat(timespec="microseconds").replace("+00:00", "Z"),
               "open": op, "high": hi, "low": lo, "close": close}
        normalized.append(bar)
        if idx in bars_by_index:
            errors.append(f"LPLC_DUPLICATE_OHLC_BAR_INDEX:{idx}")
        else:
            bars_by_index[idx] = bar
        previous_index, previous_time = idx, stamp

    try:
        actual_bars_sha = sha256(normalized)
    except (TypeError, ValueError):
        actual_bars_sha = None
        errors.append("LPLC_OHLC_NOT_CANONICAL_JSON")
    if actual_bars_sha != payload.get("normalized_bars_sha256"):
        errors.append("LPLC_OHLC_CONTENT_HASH_MISMATCH")

    expected_rows = _normalize_expected_rows(expected.get("series_rows"))
    if expected_rows is None:
        missing.append("LPLC_EXPECTED_RUNTIME_SERIES_ROWS_MISSING")
    elif len(expected_rows) != len(normalized):
        errors.append("LPLC_RUNTIME_SERIES_LENGTH_DIFFERS_FROM_SIGNED_OHLC")
    else:
        for expected_row, bar in zip(expected_rows, normalized):
            idx, price, stamp = expected_row
            if idx != bar["bar_index"] or stamp != _instant(bar["timestamp_utc"]):
                errors.append("LPLC_RUNTIME_SERIES_TIME_OR_INDEX_MISMATCH")
                break
            if not math.isclose(price, bar["close"], rel_tol=0.0, abs_tol=1e-10):
                errors.append("LPLC_RUNTIME_PRICE_DIFFERS_FROM_SIGNED_OHLC_CLOSE")
                break
    if expected.get("source_series_sha256") != payload.get("source_series_sha256"):
        errors.append("LPLC_RUNTIME_SOURCE_SERIES_HASH_MISMATCH")
    expected_cutoff = _instant(expected.get("immutable_cutoff"))
    if cutoff is not None and (expected_cutoff is None or expected_cutoff != cutoff):
        errors.append("LPLC_RUNTIME_IMMUTABLE_CUTOFF_MISMATCH")
    if payload.get("source_series_sha256") != expected.get("source_series_sha256"):
        errors.append("LPLC_SIGNED_SERIES_HASH_MISMATCH")
    return bars_by_index


def _validate_pivot_ledger(payload: Mapping[str, Any], bars: Mapping[int, Mapping[str, Any]], errors: list[str], missing: list[str]) -> dict[str, Mapping[str, Any]]:
    rows = payload.get("pivot_ledger")
    if not isinstance(rows, list) or not rows:
        missing.append("LPLC_AUTHENTICATED_PIVOT_LEDGER_MISSING")
        return {}
    try:
        observed_sha = sha256(rows)
    except (TypeError, ValueError):
        errors.append("LPLC_PIVOT_LEDGER_NOT_CANONICAL_JSON")
        return {}
    if observed_sha != payload.get("pivot_ledger_sha256"):
        errors.append("LPLC_PIVOT_LEDGER_HASH_MISMATCH")
    by_id: dict[str, Mapping[str, Any]] = {}
    last_index: Optional[int] = None
    for row_i, row in enumerate(rows):
        if not isinstance(row, Mapping):
            errors.append(f"LPLC_PIVOT_ROW_{row_i}_NOT_A_MAPPING")
            continue
        if set(row) != {"pivot_id", "bar_index", "timestamp_utc", "price", "kind"}:
            errors.append(f"LPLC_PIVOT_ROW_{row_i}_KEYS_NOT_CLOSED")
            continue
        pid = row.get("pivot_id")
        idx = row.get("bar_index")
        stamp = _instant(row.get("timestamp_utc"))
        price = _number(row.get("price"))
        kind = str(row.get("kind") or "").upper()
        if not isinstance(pid, str) or not pid.strip() or isinstance(idx, bool) or not isinstance(idx, int) or stamp is None or price is None or kind not in {"HIGH", "LOW"}:
            errors.append(f"LPLC_PIVOT_ROW_{row_i}_INVALID_FIELDS")
            continue
        if pid in by_id:
            errors.append(f"LPLC_DUPLICATE_PIVOT_ID:{pid}")
            continue
        if last_index is not None and idx <= last_index:
            errors.append("LPLC_PIVOT_LEDGER_NOT_STRICTLY_CHRONOLOGICAL")
        last_index = idx
        bar = bars.get(idx)
        if bar is None or _instant(bar.get("timestamp_utc")) != stamp:
            errors.append(f"LPLC_PIVOT_NOT_ALIGNED_TO_OHLC:{pid}")
        elif kind == "HIGH" and not math.isclose(price, float(bar["high"]), rel_tol=0.0, abs_tol=1e-10):
            errors.append(f"LPLC_HIGH_PIVOT_NOT_EQUAL_TO_SOURCE_BAR_HIGH:{pid}")
        elif kind == "LOW" and not math.isclose(price, float(bar["low"]), rel_tol=0.0, abs_tol=1e-10):
            errors.append(f"LPLC_LOW_PIVOT_NOT_EQUAL_TO_SOURCE_BAR_LOW:{pid}")
        by_id[pid] = row
    return by_id


def _validate_trigger(payload: Mapping[str, Any], expected: Mapping[str, Any], bars: Mapping[int, Mapping[str, Any]], pivots: Mapping[str, Mapping[str, Any]], errors: list[str], missing: list[str]) -> dict[str, Any]:
    trigger = payload.get("trigger_evidence")
    if not isinstance(trigger, Mapping):
        missing.append("LPLC_SOURCE_RECOGNIZED_TRIGGER_EVIDENCE_MISSING")
        return {"status": "UNTESTABLE", "trigger_type": None}
    if set(trigger) != {"trigger_type", "prior_wave5_terminal_pivot_id", "correction_end_pivot_id", "new_high_pivot_id"}:
        errors.append("LPLC_TRIGGER_EVIDENCE_KEYS_NOT_CLOSED")
    if trigger.get("trigger_type") != TRIGGER_TYPE:
        missing.append("LPLC_TRIGGER_TYPE_NOT_IMPLEMENTED_AS_SOURCE_RECOGNIZED")
        return {"status": "UNTESTABLE", "trigger_type": trigger.get("trigger_type")}
    ids = [trigger.get("prior_wave5_terminal_pivot_id"),
           trigger.get("correction_end_pivot_id"), trigger.get("new_high_pivot_id")]
    if any(not isinstance(x, str) or not x for x in ids) or len(set(ids)) != 3:
        errors.append("LPLC_TRIGGER_PIVOT_IDS_MISSING_OR_DUPLICATE")
        return {"status": "FAILED_VALIDATION", "trigger_type": TRIGGER_TYPE}
    prior, correction, new_high = (pivots.get(x) for x in ids)
    if any(x is None for x in (prior, correction, new_high)):
        errors.append("LPLC_TRIGGER_PIVOT_NOT_IN_AUTHENTICATED_LEDGER")
        return {"status": "FAILED_VALIDATION", "trigger_type": TRIGGER_TYPE}
    prior_i, correction_i, high_i = (int(x["bar_index"]) for x in (prior, correction, new_high))
    prior_p, correction_p, high_p = (float(x["price"]) for x in (prior, correction, new_high))
    if prior.get("kind") != "HIGH" or correction.get("kind") != "LOW" or new_high.get("kind") != "HIGH":
        errors.append("LPLC_TRIGGER_PIVOT_KIND_SEQUENCE_INVALID")
    if not (prior_i < correction_i < high_i):
        errors.append("LPLC_TRIGGER_PIVOT_CHRONOLOGY_INVALID")
    if not correction_p < prior_p:
        errors.append("LPLC_INTERVENING_CORRECTION_NOT_BELOW_PRIOR_WAVE5_HIGH")
    if not high_p > prior_p:
        errors.append("LPLC_SUBSEQUENT_HIGH_DID_NOT_EXCEED_PRIOR_WAVE5_TERMINAL")
    expected_terminal = expected.get("terminal_segment")
    if not isinstance(expected_terminal, Mapping):
        missing.append("LPLC_EXPECTED_TERMINAL_SEGMENT_MISSING")
    else:
        if prior_i != expected_terminal.get("end_idx") or not math.isclose(prior_p, float(expected_terminal.get("end_price")), rel_tol=0.0, abs_tol=1e-10):
            errors.append("LPLC_PRIOR_WAVE5_PIVOT_DIFFERS_FROM_SELECTED_CANDIDATE_ENDPOINT")
    if len(bars) == 0 or any(x not in bars for x in (prior_i, correction_i, high_i)):
        errors.append("LPLC_TRIGGER_PIVOT_SOURCE_BAR_MISSING")
    return {"status": "PASS" if not errors and not missing else "FAILED_VALIDATION" if errors else "UNTESTABLE",
            "trigger_type": TRIGGER_TYPE,
            "prior_wave5_terminal_pivot_id": ids[0], "correction_end_pivot_id": ids[1],
            "new_high_pivot_id": ids[2], "prior_wave5_high": prior_p,
            "correction_low": correction_p, "subsequent_high": high_p,
            "source_page": "12-76", "physical_pdf_page": 498}


def validate_localized_label_evidence_input(contract: Any, *, expected_context: Mapping[str, Any]) -> dict[str, Any]:
    """Revalidate every consumption against release-pinned CH6 trust roots."""
    errors: list[str] = []
    missing: list[str] = []
    if not isinstance(contract, Mapping):
        return {"status": "UNTESTABLE", "evidence_status": "UNTESTABLE", "errors": [],
                "missing": ["LPLC_EVIDENCE_INPUT_MISSING"], "authority": "NONE",
                "structural_mutation_allowed": False, "final_lock_permitted": False}
    allowed = {"schema", "contract_version", "contract_sha256", "payload",
               "market_data_provider_signature", "independent_adjudicator_signature"}
    if set(contract) != allowed:
        errors.append("LPLC_ENVELOPE_KEYS_NOT_CLOSED")
    if contract.get("schema") != SCHEMA or contract.get("contract_version") != CONTRACT_VERSION:
        errors.append("LPLC_SCHEMA_OR_VERSION_MISMATCH")
    payload = contract.get("payload")
    if not isinstance(payload, Mapping):
        errors.append("LPLC_SIGNED_PAYLOAD_MISSING")
        payload = {}
    allowed_payload = {
        "candidate_id", "candidate_identity_sha256", "source_series_sha256",
        "structure_label", "base_progress_labels", "segment_geometry",
        "proposed_changes", "immutable_cutoff", "degree_transition",
        "normalized_bars", "normalized_bars_sha256", "pivot_ledger",
        "pivot_ledger_sha256", "trigger_evidence", "source_pdf_sha256",
        "source_file_sha256", "source_endpoint_or_file_id",
        "license_or_entitlement_id", "retrieval_timestamp", "instrument",
        "exchange", "timeframe",
    }
    if set(payload) != allowed_payload:
        errors.append("LPLC_SIGNED_PAYLOAD_KEYS_NOT_CLOSED")
    try:
        payload_sha = sha256(payload)
    except (TypeError, ValueError):
        payload_sha = None
        errors.append("LPLC_PAYLOAD_NOT_CANONICAL_JSON")
    if not valid_sha(contract.get("contract_sha256")) or payload_sha != contract.get("contract_sha256"):
        errors.append("LPLC_CONTRACT_HASH_MISMATCH")

    # No caller-provided status, authority, replay verdict or certification flag
    # is accepted; all decisions below are recomputed from the signed payload.
    for name, wanted in (
        ("candidate_id", expected_context.get("candidate_id")),
        ("candidate_identity_sha256", expected_context.get("candidate_identity_sha256")),
        ("source_series_sha256", expected_context.get("source_series_sha256")),
        ("structure_label", expected_context.get("structure_label")),
        ("base_progress_labels", expected_context.get("base_progress_labels")),
        ("segment_geometry", expected_context.get("segment_geometry")),
        ("proposed_changes", expected_context.get("proposed_changes")),
        ("immutable_cutoff", expected_context.get("immutable_cutoff")),
        ("degree_transition", expected_context.get("degree_transition")),
    ):
        if wanted is None:
            missing.append(f"LPLC_EXPECTED_{name.upper()}_MISSING")
        elif payload.get(name) != wanted:
            errors.append(f"LPLC_{name.upper()}_CONTEXT_MISMATCH")

    # The source example implemented in this release is narrowly defined:
    # completed impulse 1-2-3-4-5, then correction, then a new high; relabel
    # only the prior wave-5 terminal as wave 1 and lower its Degree one step.
    # Other Chapter 12 localized-change families stay untestable, not inferred.
    geometry = payload.get("segment_geometry")
    changes = payload.get("proposed_changes")
    transition = payload.get("degree_transition")
    implemented_case = (
        payload.get("structure_label") == "5"
        and payload.get("base_progress_labels") == ["1", "2", "3", "4", "5"]
        and isinstance(geometry, list) and len(geometry) == 5
        and changes == [{"segment_index": 4, "old_label": "5", "new_label": "1"}]
        and isinstance(transition, Mapping)
        and set(transition) == {"segment_index", "from_degree", "to_degree"}
        and transition.get("segment_index") == 4
        and isinstance(transition.get("from_degree"), str)
        and isinstance(transition.get("to_degree"), str)
        and transition.get("from_degree") != transition.get("to_degree")
    )
    if not implemented_case:
        missing.append("LPLC_LOCALIZED_CHANGE_CASE_OUTSIDE_IMPLEMENTED_SOURCE_SCHEMA")
    else:
        # DegreeTitle order is the engine's canonical large-to-small order.
        degree_order = ("Sub-Micro", "Micro", "Sub-Minuette", "Minuette",
                        "Minute", "Minor", "Intermediate", "Primary",
                        "Cycle", "Supercycle", "Grand Supercycle")
        from_degree = transition.get("from_degree")
        to_degree = transition.get("to_degree")
        if from_degree not in degree_order or to_degree not in degree_order:
            errors.append("LPLC_DEGREE_TRANSITION_UNKNOWN_DEGREE")
        elif degree_order.index(to_degree) != degree_order.index(from_degree) - 1:
            errors.append("LPLC_DEGREE_TRANSITION_NOT_EXACTLY_ONE_LEVEL_SMALLER")
        # The original five monowaves must remain the same connected base geometry.
        for i, row in enumerate(geometry):
            if not isinstance(row, Mapping) or set(row) != {"start_idx", "end_idx", "start_price", "end_price", "direction"}:
                errors.append(f"LPLC_BASE_GEOMETRY_ROW_{i}_INVALID_OR_KEYS_NOT_CLOSED")
                continue
            try:
                start_idx = row.get("start_idx")
                end_idx = row.get("end_idx")
                start_price = _number(row.get("start_price"))
                end_price = _number(row.get("end_price"))
                direction = row.get("direction")
                if (isinstance(start_idx, bool) or not isinstance(start_idx, int)
                        or isinstance(end_idx, bool) or not isinstance(end_idx, int)
                        or end_idx <= start_idx or start_price is None or end_price is None
                        or direction not in (-1, 1)
                        or (end_price > start_price and direction != 1)
                        or (end_price < start_price and direction != -1)
                        or end_price == start_price):
                    errors.append(f"LPLC_BASE_GEOMETRY_ROW_{i}_INVALID")
                if i and isinstance(geometry[i - 1], Mapping):
                    prev = geometry[i - 1]
                    if row.get("start_idx") != prev.get("end_idx") or not math.isclose(float(row.get("start_price")), float(prev.get("end_price")), rel_tol=0.0, abs_tol=1e-10):
                        errors.append("LPLC_BASE_GEOMETRY_NOT_CONNECTED")
            except (TypeError, ValueError, OverflowError):
                errors.append(f"LPLC_BASE_GEOMETRY_ROW_{i}_INVALID")

    if payload.get("source_pdf_sha256") != SOURCE_PDF_SHA256:
        errors.append("LPLC_SOURCE_PDF_DIGEST_MISMATCH")
    for name in ("source_file_sha256", "source_series_sha256", "candidate_identity_sha256"):
        if not valid_sha(payload.get(name)):
            missing.append(f"LPLC_{name.upper()}_INVALID_OR_MISSING")
    for name in ("source_endpoint_or_file_id", "license_or_entitlement_id"):
        if not isinstance(payload.get(name), str) or not payload.get(name).strip():
            missing.append(f"LPLC_{name.upper()}_MISSING")
    if _instant(payload.get("retrieval_timestamp")) is None:
        missing.append("LPLC_RETRIEVAL_TIMESTAMP_INVALID")
    if not all(isinstance(payload.get(k), str) and payload.get(k).strip() for k in ("instrument", "exchange", "timeframe")):
        missing.append("LPLC_MARKET_SERIES_IDENTITY_INCOMPLETE")

    bars = _validate_bars_and_series(payload, expected_context, errors, missing)
    pivot_map = _validate_pivot_ledger(payload, bars or {}, errors, missing) if bars is not None else {}
    trigger_report = _validate_trigger(payload, expected_context, bars or {}, pivot_map, errors, missing)

    roots, binding = _pinned_roots()
    root_status = str((binding or {}).get("status") or "UNAVAILABLE")
    if roots is None or root_status != "PINNED_FILE_HASH_MATCH":
        missing.append("LPLC_RELEASE_PINNED_CH6_TRUST_ROOTS_UNAVAILABLE")
        status = "UNTESTABLE" if not errors else "FAILED_VALIDATION"
        return {"status": status, "evidence_status": status, "errors": sorted(set(errors)),
                "missing": sorted(set(missing)), "contract_sha256": payload_sha,
                "trust_root_binding": binding, "trigger_validation": trigger_report,
                "authority": "NONE", "structural_mutation_allowed": False,
                "final_lock_permitted": False, "certification_authority": "NONE"}

    policy = roots.get("policy") if isinstance(roots.get("policy"), Mapping) else {}
    root_rows = roots.get("trust_roots") if isinstance(roots.get("trust_roots"), list) else []
    active = [r for r in root_rows if isinstance(r, Mapping) and r.get("status") == "ACTIVE"]
    active_key_ids = [str(r.get("key_id") or "") for r in active]
    if (any(not key_id for key_id in active_key_ids)
            or len(active_key_ids) != len(set(active_key_ids))):
        errors.append("LPLC_ACTIVE_TRUST_ROOT_KEY_IDS_MISSING_OR_DUPLICATE")
    if roots.get("authority_activation_status") != "ACTIVE" or not active:
        missing.append("LPLC_PRODUCTION_CH6_TRUST_ROOTS_NOT_ACTIVE_OR_EMPTY")
    if policy.get("provider_role") != REQUIRED_ROLES[0] or policy.get("adjudicator_role") != REQUIRED_ROLES[1]:
        errors.append("LPLC_CH6_TRUST_ROOT_ROLE_POLICY_MISMATCH")
    if policy.get("fixture_embedded_keys_trusted") is not False or policy.get("self_signed_fixture_permitted") is not False:
        errors.append("LPLC_CH6_TRUST_ROOT_POLICY_ALLOWS_UNTRUSTED_KEYS")
    min_authorities = policy.get("minimum_distinct_authorities")
    if isinstance(min_authorities, bool) or not isinstance(min_authorities, int) or min_authorities < 2:
        errors.append("LPLC_CH6_MINIMUM_DISTINCT_AUTHORITIES_INVALID")

    provider_ok, provider_reason, provider_key = _verify_signature(
        contract.get("market_data_provider_signature"), REQUIRED_ROLES[0], roots, payload)
    adjudicator_ok, adjudicator_reason, adjudicator_key = _verify_signature(
        contract.get("independent_adjudicator_signature"), REQUIRED_ROLES[1], roots, payload)
    if not provider_ok:
        errors.append("LPLC_PROVIDER_" + provider_reason)
    if not adjudicator_ok:
        errors.append("LPLC_ADJUDICATOR_" + adjudicator_reason)
    if provider_key and adjudicator_key and provider_key == adjudicator_key:
        errors.append("LPLC_PROVIDER_AND_ADJUDICATOR_KEYS_NOT_DISTINCT")
    root_by_id = {str(r.get("key_id")): r for r in root_rows if isinstance(r, Mapping)}
    provider_root = root_by_id.get(str(provider_key)) if provider_key else None
    adjudicator_root = root_by_id.get(str(adjudicator_key)) if adjudicator_key else None
    if provider_ok and adjudicator_ok:
        provider_authority = str(provider_root.get("authority_id") or "") if provider_root else ""
        adjudicator_authority = str(adjudicator_root.get("authority_id") or "") if adjudicator_root else ""
        if not provider_authority or not adjudicator_authority or provider_authority == adjudicator_authority:
            errors.append("LPLC_PROVIDER_AND_ADJUDICATOR_AUTHORITIES_NOT_DISTINCT")
        provider_public = str(provider_root.get("public_key_hex") or "").lower() if provider_root else ""
        adjudicator_public = str(adjudicator_root.get("public_key_hex") or "").lower() if adjudicator_root else ""
        if not provider_public or provider_public == adjudicator_public:
            errors.append("LPLC_PROVIDER_AND_ADJUDICATOR_PUBLIC_KEYS_NOT_DISTINCT")
    if provider_ok and adjudicator_ok and min_authorities is not None and len({provider_key, adjudicator_key}) < min_authorities:
        errors.append("LPLC_MINIMUM_DISTINCT_AUTHORITIES_NOT_MET")

    status = "FAILED_VALIDATION" if errors else "UNTESTABLE" if missing or trigger_report.get("status") != "PASS" else "EVIDENCE_VERIFIED"
    return {"status": status, "evidence_status": status, "verified": status == "EVIDENCE_VERIFIED",
            "errors": sorted(set(errors)), "missing": sorted(set(missing)),
            "contract_sha256": payload_sha, "trigger_validation": trigger_report,
            "trust_root_binding": binding, "provider_key_id": provider_key,
            "adjudicator_key_id": adjudicator_key,
            "provider_signature_status": provider_reason,
            "adjudicator_signature_status": adjudicator_reason,
            "authority": "CH6_PINNED_PROVIDER_AND_INDEPENDENT_ADJUDICATOR" if status == "EVIDENCE_VERIFIED" else "NONE",
            "structural_mutation_allowed": False, "final_lock_permitted": False,
            "certification_authority": "NONE"}


__all__ = ["SCHEMA", "CONTRACT_VERSION", "TRIGGER_TYPE", "SOURCE_PDF_SHA256",
           "canonical_bytes", "sha256", "validate_localized_label_evidence_input"]
