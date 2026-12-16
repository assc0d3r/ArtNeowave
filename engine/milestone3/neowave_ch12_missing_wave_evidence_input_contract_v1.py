#!/usr/bin/env python3
"""Authenticated Chapter 12 Missing Waves evidence-input contract 1.1.

The contract revalidates a full CH9_EVIDENCE_INPUT_1_1 envelope against the
release-pinned CH6/MDA trust-root file. Public caller-supplied trust roots are
accepted only as a deprecated compatibility argument and are never read.
No caller-provided point counts, pattern labels, scale flags or
standard-correction booleans are consumed. Point count is reconstructed from
authenticated normalized OHLC observations across the exact sealed pivot span.

A SHA-256 digest provides content integrity only. EVIDENCE_VERIFIED requires
CH9's independent provider + adjudicator signature verification against the
locally pinned trust-root file to pass. This module grants no final-lock or
structural authority.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import math
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Optional

from neowave_ch12_missing_wave_policy import normalize_pattern_key, minimum_for

SCHEMA = "CH12_MISSING_WAVE_EVIDENCE_INPUT_1_1"
CONTRACT_VERSION = "1.1"
SOURCE_CONTRACT_SCHEMA = "CH9_EVIDENCE_INPUT_1_1"
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
TRUST_ROOTS_RELATIVE_PATH = "qualification/CH6_EXTERNAL_TRUST_ROOTS.json"
# Release pin: any production trust-root rotation requires a reviewed code +
# DNA-lock update. A modified trust-root file is unavailable, not trusted.
PINNED_TRUST_ROOTS_SHA256 = "41e24d6732a497243142e7c2bad7eb8bb95712650cc89a278b435df918b97ada"


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      default=str, ensure_ascii=True, allow_nan=False).encode("utf-8")


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _load_ch9(ch9_engine_path: Optional[str] = None):
    path = Path(ch9_engine_path) if ch9_engine_path else Path(__file__).with_name("NEOWAVE_CH9_EVIDENCE_INPUT_CONTRACT_V1.py")
    spec = importlib.util.spec_from_file_location("neowave_ch12_mw_ch9_validator", path)
    if spec is None or spec.loader is None:
        raise ImportError("CH12_MW_CH9_VALIDATOR_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_pinned_trust_roots() -> tuple[Optional[dict[str, Any]], dict[str, Any]]:
    """Load roots only from this release's pinned qualification file.

    This intentionally has no caller-controlled path or key argument. The
    digest is compiled into the reviewed module and also recorded in the DNA
    lock. A root rotation therefore cannot silently authorize a new issuer.
    Tests may replace this private loader with isolated fixture keys; no public
    API can do so.
    """
    path = Path(__file__).resolve().parents[2] / TRUST_ROOTS_RELATIVE_PATH
    try:
        raw = path.read_bytes()
        observed_sha = hashlib.sha256(raw).hexdigest()
        binding = {
            "status": "PINNED_FILE_HASH_MATCH" if observed_sha == PINNED_TRUST_ROOTS_SHA256 else "PINNED_FILE_HASH_MISMATCH",
            "relative_path": TRUST_ROOTS_RELATIVE_PATH,
            "sha256": observed_sha,
            "expected_sha256": PINNED_TRUST_ROOTS_SHA256,
        }
        if observed_sha != PINNED_TRUST_ROOTS_SHA256:
            return None, binding
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict) or parsed.get("schema") != "CH6_EXTERNAL_TRUST_ROOTS_V1":
            binding["status"] = "PINNED_FILE_SCHEMA_INVALID"
            return None, binding
        return parsed, binding
    except Exception as exc:
        return None, {"status": "PINNED_FILE_UNAVAILABLE", "relative_path": TRUST_ROOTS_RELATIVE_PATH,
                      "expected_sha256": PINNED_TRUST_ROOTS_SHA256,
                      "error_type": type(exc).__name__}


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
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def _sha_ok(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA_RE.fullmatch(value.lower()))


def _scale_from_sealed_ch7(ch7_evidence: Mapping[str, Any]) -> tuple[Optional[str], dict[str, Any]]:
    complexity = ch7_evidence.get("complexity_derivation")
    complexity = complexity if isinstance(complexity, Mapping) else {}
    category = str(complexity.get("complexity_category") or "").strip().upper()
    level = complexity.get("complexity_level")
    if isinstance(level, bool) or not isinstance(level, int) or level < 0:
        return None, {"status": "UNTESTABLE", "reason": "SEALED_CH7_COMPLEXITY_LEVEL_MISSING_OR_INVALID",
                      "complexity_category": category or None, "complexity_level": level}
    if level == 0:
        return "POLYWAVE_OR_LOWER", {"status": "PASS", "derived_from": "CH7_VERIFIED_COMPLEXITY_DERIVATION",
                                      "complexity_category": category, "complexity_level": level}
    if level == 1 and category == "POLYWAVE":
        return "POLYWAVE", {"status": "PASS", "derived_from": "CH7_VERIFIED_COMPLEXITY_DERIVATION",
                             "complexity_category": category, "complexity_level": level}
    if level == 2 and category == "MULTIWAVE":
        return "MULTIWAVE", {"status": "FAIL", "derived_from": "CH7_VERIFIED_COMPLEXITY_DERIVATION",
                              "complexity_category": category, "complexity_level": level,
                              "reason": "MISSING_WAVES_NOT_AUTHORIZED_ABOVE_POLYWAVE_SCALE"}
    if level >= 3 and category == "MACROWAVE":
        return "MACROWAVE", {"status": "FAIL", "derived_from": "CH7_VERIFIED_COMPLEXITY_DERIVATION",
                              "complexity_category": category, "complexity_level": level,
                              "reason": "MISSING_WAVES_NOT_AUTHORIZED_ABOVE_POLYWAVE_SCALE"}
    return None, {"status": "UNTESTABLE", "reason": "CH7_COMPLEXITY_CATEGORY_LEVEL_PAIR_UNRECOGNIZED",
                  "complexity_category": category or None, "complexity_level": level}


def _standard_correction_from_identity(pattern_key: Optional[str]) -> tuple[Optional[bool], dict[str, Any]]:
    """Do not infer standard/nonstandard correction from a caller boolean.

    Impulses and explicitly complex double/triple families are not standard
    corrections, so the predicate is not applicable. Simple corrective families
    require a dedicated source-rule assessment that is not currently emitted by
    CH4-CH8; they remain UNTESTABLE instead of being defaulted to False.
    """
    if pattern_key in {"IMPULSE", "DOUBLE_FLAT_OR_ZIGZAG", "DOUBLE_ENDING_TRIANGLE",
                       "TRIPLE_FLAT_OR_ZIGZAG", "TRIPLE_ENDING_TRIANGLE"}:
        return False, {"status": "NOT_APPLICABLE", "derived_from": "SEALED_CH4_PATTERN_FAMILY",
                       "reason": "PATTERN_IS_IMPULSIVE_OR_EXPLICITLY_COMPLEX_NOT_A_STANDARD_CORRECTION"}
    if pattern_key in {"ZIGZAG", "FLAT", "TRIANGLE"}:
        return None, {"status": "UNTESTABLE",
                      "reason": "NO_AUTHENTICATED_CH4_CH8_STANDARD_CORRECTION_CLASSIFICATION_RECEIPT"}
    return None, {"status": "UNTESTABLE", "reason": "STANDARD_CORRECTION_SCOPE_NOT_SOURCE_CLASSIFIED"}


def _derive_measured_evidence(source_contract: Mapping[str, Any]) -> tuple[Optional[dict[str, Any]], list[str], list[str]]:
    errors: list[str] = []
    missing: list[str] = []
    identity = source_contract.get("ch3_ch4_ch5_candidate_identity")
    identity = identity if isinstance(identity, Mapping) else {}
    ch4 = identity.get("ch4") if isinstance(identity.get("ch4"), Mapping) else {}
    ch7 = source_contract.get("ch7_evidence") if isinstance(source_contract.get("ch7_evidence"), Mapping) else {}
    pivot_lineage = source_contract.get("pivot_lineage") if isinstance(source_contract.get("pivot_lineage"), Mapping) else {}
    ohlc = source_contract.get("ohlc_evidence") if isinstance(source_contract.get("ohlc_evidence"), Mapping) else {}
    immutable_cutoff = _instant(source_contract.get("immutable_cutoff"))

    candidate_id = source_contract.get("candidate_id")
    identity_sha = source_contract.get("ch3_ch4_ch5_candidate_identity_sha256")
    timeframe = source_contract.get("timeframe")
    raw_family = ch4.get("structure_series_name")
    pattern_key = normalize_pattern_key(raw_family)
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        errors.append("CH12_MW_CANDIDATE_ID_MISSING")
    if not _sha_ok(identity_sha):
        errors.append("CH12_MW_COMPOSITE_IDENTITY_SHA_INVALID")
    if not isinstance(timeframe, str) or not timeframe.strip():
        errors.append("CH12_MW_TIMEFRAME_MISSING")
    if immutable_cutoff is None:
        missing.append("CH12_MW_IMMUTABLE_CUTOFF_MISSING_OR_INVALID")
    if pattern_key is None or minimum_for(pattern_key) is None:
        missing.append("CH12_MW_PATTERN_FAMILY_NOT_IN_CLOSED_POLICY_REGISTRY")

    bars = ohlc.get("normalized_bars")
    if not isinstance(bars, list) or not bars:
        missing.append("CH12_MW_AUTHENTICATED_NORMALIZED_OHLC_MISSING")
        bars = []
    bars_by_time: dict[dt.datetime, list[dict[str, Any]]] = {}
    bars_by_index: dict[int, dict[str, Any]] = {}
    last_index = None
    last_time = None
    normalized_bars: list[dict[str, Any]] = []
    for row_index, raw in enumerate(bars):
        if not isinstance(raw, Mapping):
            errors.append(f"CH12_MW_OHLC_ROW_{row_index}_NOT_A_MAPPING")
            continue
        raw_index = raw.get("bar_index", raw.get("index"))
        if isinstance(raw_index, bool) or not isinstance(raw_index, int):
            errors.append(f"CH12_MW_OHLC_ROW_{row_index}_BAR_INDEX_INVALID")
            continue
        stamp = _instant(raw.get("timestamp_utc", raw.get("timestamp")))
        values = [_number(raw.get(k)) for k in ("open", "high", "low", "close")]
        if stamp is None or any(x is None for x in values):
            errors.append(f"CH12_MW_OHLC_ROW_{row_index}_TIMESTAMP_OR_PRICE_INVALID")
            continue
        op, hi, lo, close = values
        if hi < lo or hi < max(op, close) or lo > min(op, close):
            errors.append(f"CH12_MW_OHLC_ROW_{row_index}_OHLC_RELATION_INVALID")
            continue
        if raw_index in bars_by_index:
            errors.append(f"CH12_MW_DUPLICATE_OHLC_BAR_INDEX:{raw_index}")
            continue
        if last_index is not None and raw_index != last_index + 1:
            errors.append("CH12_MW_OHLC_BAR_INDEX_SEQUENCE_NOT_CONTIGUOUS")
        if last_time is not None and stamp <= last_time:
            errors.append("CH12_MW_OHLC_TIMESTAMPS_NOT_STRICTLY_INCREASING")
        if immutable_cutoff is not None and stamp > immutable_cutoff:
            errors.append("CH12_MW_OHLC_BAR_AFTER_IMMUTABLE_CUTOFF")
        stamp_text = stamp.isoformat(timespec="microseconds").replace("+00:00", "Z")
        normalized = {"bar_index": raw_index, "timestamp_utc": stamp_text,
                      "open": op, "high": hi, "low": lo, "close": close}
        bars_by_index[raw_index] = normalized
        bars_by_time.setdefault(stamp, []).append(normalized)
        normalized_bars.append(normalized)
        last_index, last_time = raw_index, stamp

    pivot_rows = pivot_lineage.get("pivot_ledger")
    endpoint_source = pivot_lineage.get("endpoints")
    if not isinstance(pivot_rows, list) or not pivot_rows:
        missing.append("CH12_MW_SELECTED_PIVOT_LEDGER_MISSING")
        pivot_rows = []
    try:
        actual_pivot_sha = sha256(pivot_rows)
    except (TypeError, ValueError):
        actual_pivot_sha = None
        errors.append("CH12_MW_PIVOT_LEDGER_NOT_CANONICAL_JSON")
    if actual_pivot_sha != pivot_lineage.get("pivot_ledger_sha256"):
        errors.append("CH12_MW_PIVOT_LEDGER_DIGEST_MISMATCH")
    if pivot_lineage.get("ch4_selected_pivot_ledger_sha256") != actual_pivot_sha:
        errors.append("CH12_MW_CH4_SELECTED_PIVOT_DIGEST_MISMATCH")
    if pivot_lineage.get("ch5_selected_pivot_ledger_sha256") != actual_pivot_sha:
        errors.append("CH12_MW_CH5_SELECTED_PIVOT_DIGEST_MISMATCH")

    if isinstance(endpoint_source, Mapping):
        endpoint_rows = list(endpoint_source.values())
    elif isinstance(endpoint_source, (list, tuple)):
        endpoint_rows = list(endpoint_source)
    else:
        endpoint_rows = []
        missing.append("CH12_MW_ORDERED_CANDIDATE_ENDPOINTS_MISSING")
    pivot_by_id: dict[str, Mapping[str, Any]] = {}
    for index, row in enumerate(pivot_rows):
        if not isinstance(row, Mapping):
            errors.append(f"CH12_MW_PIVOT_ROW_{index}_NOT_A_MAPPING")
            continue
        pid = row.get("pivot_id")
        stamp = _instant(row.get("timestamp"))
        price = _number(row.get("price"))
        if not isinstance(pid, str) or not pid.strip():
            errors.append(f"CH12_MW_PIVOT_ROW_{index}_ID_MISSING")
            continue
        if pid in pivot_by_id:
            errors.append(f"CH12_MW_DUPLICATE_PIVOT_ID:{pid}")
            continue
        if stamp is None or price is None:
            errors.append(f"CH12_MW_PIVOT_ROW_{index}_COORDINATE_INVALID")
            continue
        if immutable_cutoff is None or stamp > immutable_cutoff:
            errors.append(f"CH12_MW_PIVOT_AFTER_OR_WITHOUT_CUTOFF:{pid}")
            continue
        pivot_by_id[pid] = row

    aligned_points: list[dict[str, Any]] = []
    endpoint_ids: list[str] = []
    for index, endpoint in enumerate(endpoint_rows):
        if not isinstance(endpoint, Mapping):
            errors.append(f"CH12_MW_ENDPOINT_ROW_{index}_NOT_A_MAPPING")
            continue
        pid = endpoint.get("pivot_id")
        if not isinstance(pid, str) or pid not in pivot_by_id:
            errors.append(f"CH12_MW_ENDPOINT_PIVOT_NOT_IN_LEDGER:{pid}")
            continue
        endpoint_ids.append(pid)
        pivot = pivot_by_id[pid]
        p_stamp = _instant(pivot.get("timestamp"))
        e_stamp = _instant(endpoint.get("timestamp"))
        p_price, e_price = _number(pivot.get("price")), _number(endpoint.get("price"))
        if p_stamp is None or e_stamp is None or p_stamp != e_stamp:
            errors.append(f"CH12_MW_ENDPOINT_TIMESTAMP_MISMATCH:{pid}")
            continue
        if p_price is None or e_price is None or not math.isclose(p_price, e_price, rel_tol=0.0, abs_tol=1e-10):
            errors.append(f"CH12_MW_ENDPOINT_PRICE_MISMATCH:{pid}")
            continue
        matches = bars_by_time.get(p_stamp, [])
        if len(matches) != 1:
            errors.append(f"CH12_MW_ENDPOINT_NOT_UNIQUELY_ALIGNED_TO_OHLC:{pid}")
            continue
        bar = matches[0]
        if not (bar["low"] <= p_price <= bar["high"]):
            errors.append(f"CH12_MW_ENDPOINT_PRICE_OUTSIDE_OHLC:{pid}")
            continue
        aligned_points.append({"pivot_id": pid, "timestamp_utc": bar["timestamp_utc"],
                               "price": p_price, "bar_index": bar["bar_index"]})

    if len(endpoint_rows) != len(pivot_rows):
        errors.append("CH12_MW_ENDPOINT_COUNT_MUST_EQUAL_COMPLETE_PIVOT_LEDGER_COUNT")
    if len(endpoint_ids) != len(set(endpoint_ids)):
        errors.append("CH12_MW_DUPLICATE_ENDPOINT_PIVOT_ID")
    if set(endpoint_ids) != set(pivot_by_id):
        errors.append("CH12_MW_ENDPOINTS_DO_NOT_COVER_EXACT_PIVOT_LEDGER")
    if len(aligned_points) != len(pivot_rows):
        missing.append("CH12_MW_COMPLETE_PIVOT_TO_OHLC_ALIGNMENT_UNAVAILABLE")
    aligned_points.sort(key=lambda x: x["bar_index"])
    if any(aligned_points[i]["bar_index"] >= aligned_points[i + 1]["bar_index"] for i in range(len(aligned_points) - 1)):
        errors.append("CH12_MW_PIVOT_BAR_ORDER_NOT_STRICT")
    if any(aligned_points[i]["timestamp_utc"] >= aligned_points[i + 1]["timestamp_utc"] for i in range(len(aligned_points) - 1)):
        errors.append("CH12_MW_PIVOT_TIME_ORDER_NOT_STRICT")

    if len(aligned_points) < 2:
        missing.append("CH12_MW_CANDIDATE_SPAN_REQUIRES_TWO_ALIGNED_ENDPOINTS")
        start_index = end_index = None
        point_rows: list[dict[str, Any]] = []
    else:
        start_index = aligned_points[0]["bar_index"]
        end_index = aligned_points[-1]["bar_index"]
        point_rows = [bars_by_index[i] for i in range(start_index, end_index + 1) if i in bars_by_index]
        if len(point_rows) != end_index - start_index + 1:
            errors.append("CH12_MW_SOURCE_POINT_SPAN_NOT_CONTIGUOUS")

    if not normalized_bars:
        missing.append("CH12_MW_NORMALIZED_SOURCE_SERIES_EMPTY")
    normalized_bars_sha = sha256(normalized_bars) if normalized_bars else None
    if normalized_bars_sha != ohlc.get("normalized_bars_sha256"):
        errors.append("CH12_MW_NORMALIZED_SOURCE_SERIES_DIGEST_MISMATCH")

    # Full-certifier-compatible close-series digest, so L17 can prove it is
    # examining the same exact admitted source sequence as the CH9 evidence.
    close_rows = [[i, float(row["close"]), _instant(row["timestamp_utc"]).isoformat()]
                  for i, row in enumerate(normalized_bars)]
    close_series_sha = hashlib.sha256(json.dumps(close_rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    scale, scale_assessment = _scale_from_sealed_ch7(ch7)
    standard_correction, standard_assessment = _standard_correction_from_identity(pattern_key)
    extension = None
    for name in ("extension", "extension_type", "impulse_extension"):
        value = ch4.get(name)
        if isinstance(value, str) and value.strip():
            extension = value.strip().upper()
            break

    if errors or missing:
        return None, sorted(set(errors)), sorted(set(missing))

    point_ledger_sha = sha256(point_rows)
    result = {
        "schema": "CH12_MW_MEASURED_EVIDENCE_1_0",
        "candidate_id": candidate_id,
        "timeframe": timeframe,
        "immutable_cutoff": immutable_cutoff.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "ch3_ch4_ch5_candidate_identity_sha256": identity_sha,
        "pattern_family_source": raw_family,
        "pattern_key": pattern_key,
        "minimum_data_points": minimum_for(pattern_key),
        "observed_data_points": len(point_rows),
        "point_count_basis": "COUNT_OF_AUTHENTICATED_NORMALIZED_OHLC_BARS_WITHIN_FIRST_TO_LAST_SELECTED_PIVOT_ENDPOINTS_INCLUSIVE",
        "source_span": {"start_bar_index": start_index, "end_bar_index": end_index,
                         "first_timestamp_utc": point_rows[0]["timestamp_utc"],
                         "last_timestamp_utc": point_rows[-1]["timestamp_utc"]},
        "point_ledger": point_rows,
        "point_ledger_sha256": point_ledger_sha,
        "aligned_candidate_pivots": aligned_points,
        "pivot_ledger_sha256": actual_pivot_sha,
        "ohlc_source_file_sha256": ohlc.get("source_file_sha256"),
        "normalized_bars_sha256": normalized_bars_sha,
        "close_series_sha256": close_series_sha,
        "scale": scale,
        "scale_assessment": scale_assessment,
        "standard_correction": standard_correction,
        "standard_correction_assessment": standard_assessment,
        "extension": extension,
        "extension_source": "SEALED_CH4_IDENTITY" if extension else None,
        "authority": "CH9_CH3_CH4_CH5_CH6_CH7_CH8_IDENTITY_PLUS_TWO_AUTHORITY_MDA_VERIFIED_OHLC",
        "authentication_status": "PASS",
        "final_lock_permitted": False,
        "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }
    return result, [], []


def build_missing_wave_evidence_input(*, ch9_evidence_input: Any, trust_roots: Any = None,
                                      expected_candidate_id: Any = None,
                                      expected_identity_sha256: Any = None,
                                      ch9_engine_path: Optional[str] = None) -> dict[str, Any]:
    """Build an authenticated CH12-MW contract from a full CH9 evidence input.

    Caller-provided ``data_points``, ``pattern_family``, ``scale`` and
    ``standard_correction`` values are not accepted or read.
    """
    if not isinstance(ch9_evidence_input, Mapping):
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "status": "FAILED_VALIDATION", "errors": ["CH12_MW_SOURCE_CH9_CONTRACT_NOT_A_MAPPING"],
                "missing": [], "final_lock_permitted": False, "certification_authority": "NONE"}
    pinned_roots, trust_root_binding = _load_pinned_trust_roots()
    if pinned_roots is None:
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "candidate_id": ch9_evidence_input.get("candidate_id"),
                "source_contract_sha256": ch9_evidence_input.get("contract_sha256"),
                "trust_root_binding": trust_root_binding,
                "status": "UNTESTABLE", "errors": [],
                "missing": ["CH12_MW_PINNED_TRUST_ROOTS_UNAVAILABLE_OR_INVALID"],
                "final_lock_permitted": False, "certification_authority": "NONE",
                "structural_mutation_allowed": False}
    try:
        ch9_mod = _load_ch9(ch9_engine_path)
        # The deprecated public trust_roots keyword is intentionally ignored.
        upstream_validation = ch9_mod.validate_contract(ch9_evidence_input, trust_roots=pinned_roots)
    except Exception as exc:
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "trust_root_binding": trust_root_binding,
                "status": "FAILED_VALIDATION", "errors": [f"CH12_MW_CH9_VALIDATOR_FAILURE:{type(exc).__name__}"],
                "missing": [], "final_lock_permitted": False, "certification_authority": "NONE"}
    if expected_candidate_id is not None and ch9_evidence_input.get("candidate_id") != expected_candidate_id:
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "status": "FAILED_VALIDATION", "errors": ["CH12_MW_EXPECTED_CANDIDATE_ID_MISMATCH"],
                "missing": [], "final_lock_permitted": False, "certification_authority": "NONE"}
    if expected_identity_sha256 is not None and ch9_evidence_input.get("ch3_ch4_ch5_candidate_identity_sha256") != expected_identity_sha256:
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "status": "FAILED_VALIDATION", "errors": ["CH12_MW_EXPECTED_IDENTITY_SHA256_MISMATCH"],
                "missing": [], "final_lock_permitted": False, "certification_authority": "NONE"}
    if upstream_validation.get("status") != "EVIDENCE_VERIFIED":
        state = "FAILED_VALIDATION" if upstream_validation.get("status") == "FAILED_VALIDATION" else "UNTESTABLE"
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "candidate_id": ch9_evidence_input.get("candidate_id"),
                "source_contract_sha256": ch9_evidence_input.get("contract_sha256"),
                "trust_root_binding": trust_root_binding,
                "upstream_validation": {"status": upstream_validation.get("status"),
                    "errors": upstream_validation.get("errors", []), "missing": upstream_validation.get("missing", []),
                    "mda_validation": upstream_validation.get("mda_validation")},
                "status": state,
                "errors": list(upstream_validation.get("errors") or []),
                "missing": list(upstream_validation.get("missing") or []) + ["CH12_MW_CH9_SOURCE_CONTRACT_NOT_AUTHENTICATED"],
                "final_lock_permitted": False, "certification_authority": "NONE",
                "structural_mutation_allowed": False}
    measured, errors, missing = _derive_measured_evidence(ch9_evidence_input)
    if errors or missing or measured is None:
        status = "FAILED_VALIDATION" if errors else "UNTESTABLE"
        return {"schema": SCHEMA, "contract_version": CONTRACT_VERSION,
                "candidate_id": ch9_evidence_input.get("candidate_id"),
                "source_contract_sha256": ch9_evidence_input.get("contract_sha256"),
                "upstream_validation": {"status": upstream_validation.get("status"),
                    "mda_validation": upstream_validation.get("mda_validation")},
                "status": status, "errors": errors, "missing": missing,
                "final_lock_permitted": False, "certification_authority": "NONE",
                "structural_mutation_allowed": False}
    body = {
        "schema": SCHEMA, "contract_version": CONTRACT_VERSION,
        "candidate_id": measured["candidate_id"], "timeframe": measured["timeframe"],
        "immutable_cutoff": measured["immutable_cutoff"],
        "source_contract_sha256": ch9_evidence_input.get("contract_sha256"),
        "trust_root_binding": trust_root_binding,
        "source_identity_sha256": measured["ch3_ch4_ch5_candidate_identity_sha256"],
        "source_contract": deepcopy(dict(ch9_evidence_input)),
        "measured_evidence": measured,
        "upstream_validation": {"status": upstream_validation.get("status"),
            "mda_validation": upstream_validation.get("mda_validation"),
            "pivot_lineage_validation": upstream_validation.get("pivot_lineage_validation")},
        "authority": "TWO_AUTHORITY_PROVIDER_AND_INDEPENDENT_CH6_ADJUDICATOR",
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False,
    }
    digest = sha256(body)
    return {**body, "contract_sha256": digest, "status": "EVIDENCE_VERIFIED",
            "errors": [], "missing": [], "eligible_for_missing_wave_policy": True}


def validate_missing_wave_evidence_input(contract: Any, *, trust_roots: Any = None,
                                         expected_candidate_id: Any = None,
                                         expected_identity_sha256: Any = None,
                                         expected_pattern: Any = None,
                                         expected_source_series_sha256: Any = None,
                                         expected_source_span: Any = None,
                                         ch9_engine_path: Optional[str] = None) -> dict[str, Any]:
    """Independently revalidate source signatures and recompute all measurements."""
    if contract is None:
        return {"status": "UNTESTABLE", "errors": [],
                "missing": ["CH12_MW_AUTHENTICATED_EVIDENCE_INPUT_NOT_SUPPLIED"],
                "final_lock_permitted": False, "certification_authority": "NONE",
                "structural_mutation_allowed": False, "authority": "NOT_AUTHENTICATED"}
    if not isinstance(contract, Mapping):
        return {"status": "FAILED_VALIDATION", "errors": ["CH12_MW_CONTRACT_NOT_A_MAPPING"],
                "missing": [], "final_lock_permitted": False, "certification_authority": "NONE"}
    declared_status = str(contract.get("status") or "").upper()
    if (declared_status in {"UNTESTABLE", "FAILED_VALIDATION"}
            and "source_contract" not in contract and not contract.get("contract_sha256")):
        # Preserve a builder's unavailable/invalid envelope as a non-authorizing
        # outcome. A previously complete contract whose status was edited is
        # not eligible for this propagation path and is rejected below.
        return {"status": declared_status,
                "errors": list(contract.get("errors") or []),
                "missing": list(contract.get("missing") or []),
                "contract_sha256": contract.get("contract_sha256"),
                "measured_evidence": None,
                "final_lock_permitted": False, "certification_authority": "NONE",
                "structural_mutation_allowed": False, "authority": "NOT_AUTHENTICATED"}
    errors: list[str] = []
    missing: list[str] = []
    pinned_roots, trust_root_binding = _load_pinned_trust_roots()
    if pinned_roots is None:
        missing.append("CH12_MW_PINNED_TRUST_ROOTS_UNAVAILABLE_OR_INVALID")
    if contract.get("trust_root_binding") != trust_root_binding:
        errors.append("CH12_MW_TRUST_ROOT_BINDING_MISMATCH")
    if contract.get("schema") != SCHEMA or contract.get("contract_version") != CONTRACT_VERSION:
        errors.append("CH12_MW_SCHEMA_OR_VERSION_MISMATCH")
    if contract.get("status") != "EVIDENCE_VERIFIED":
        errors.append("CH12_MW_DECLARED_STATUS_NOT_EVIDENCE_VERIFIED")
    if contract.get("authority") != "TWO_AUTHORITY_PROVIDER_AND_INDEPENDENT_CH6_ADJUDICATOR":
        errors.append("CH12_MW_AUTHORITY_DECLARATION_INVALID")
    if contract.get("final_lock_permitted") is not False:
        errors.append("CH12_MW_CONTRACT_CANNOT_GRANT_FINAL_LOCK")
    if contract.get("certification_authority") != "NONE":
        errors.append("CH12_MW_CONTRACT_CERTIFICATION_AUTHORITY_MUST_BE_NONE")
    if contract.get("structural_mutation_allowed") is not False:
        errors.append("CH12_MW_CONTRACT_STRUCTURAL_MUTATION_MUST_BE_FALSE")
    if contract.get("eligible_for_missing_wave_policy") is not True:
        errors.append("CH12_MW_CONTRACT_NOT_DECLARED_POLICY_ELIGIBLE")
    body = {k: deepcopy(v) for k, v in contract.items() if k not in {"contract_sha256", "status", "errors", "missing", "eligible_for_missing_wave_policy"}}
    try:
        declared = contract.get("contract_sha256")
        actual = sha256(body)
        if not _sha_ok(declared) or actual != declared:
            errors.append("CH12_MW_CONTRACT_HASH_MISMATCH")
    except (TypeError, ValueError):
        errors.append("CH12_MW_CONTRACT_NOT_CANONICAL_JSON")
    source_contract = contract.get("source_contract") if isinstance(contract.get("source_contract"), Mapping) else None
    if source_contract is None:
        missing.append("CH12_MW_FULL_SOURCE_CH9_CONTRACT_MISSING")
    else:
        try:
            ch9_mod = _load_ch9(ch9_engine_path)
            if pinned_roots is None:
                upstream_validation = {"status": "UNTESTABLE", "errors": [],
                    "missing": ["CH12_MW_PINNED_TRUST_ROOTS_UNAVAILABLE_OR_INVALID"]}
            else:
                # Never use the deprecated caller-supplied `trust_roots` value.
                upstream_validation = ch9_mod.validate_contract(source_contract, trust_roots=pinned_roots)
        except Exception as exc:
            upstream_validation = {"status": "FAILED_VALIDATION", "errors": [f"CH12_MW_CH9_REVALIDATION_FAILURE:{type(exc).__name__}"], "missing": []}
        if upstream_validation.get("status") != "EVIDENCE_VERIFIED":
            errors.extend(upstream_validation.get("errors") or [])
            missing.extend(upstream_validation.get("missing") or [])
            if not upstream_validation.get("errors") and not upstream_validation.get("missing"):
                missing.append("CH12_MW_CH9_SOURCE_CONTRACT_NOT_AUTHENTICATED")
        recomputed, derive_errors, derive_missing = _derive_measured_evidence(source_contract)
        errors.extend(derive_errors)
        missing.extend(derive_missing)
        measured = contract.get("measured_evidence") if isinstance(contract.get("measured_evidence"), Mapping) else {}
        if recomputed is None:
            missing.append("CH12_MW_MEASURED_EVIDENCE_NOT_RECOMPUTABLE")
        else:
            try:
                if sha256(recomputed) != sha256(measured):
                    errors.append("CH12_MW_MEASURED_EVIDENCE_RECOMPUTATION_MISMATCH")
            except (TypeError, ValueError):
                errors.append("CH12_MW_MEASURED_EVIDENCE_NOT_CANONICAL_JSON")
            if contract.get("source_contract_sha256") != source_contract.get("contract_sha256"):
                errors.append("CH12_MW_SOURCE_CONTRACT_DIGEST_BINDING_MISMATCH")
            if contract.get("source_identity_sha256") != recomputed.get("ch3_ch4_ch5_candidate_identity_sha256"):
                errors.append("CH12_MW_SOURCE_IDENTITY_BINDING_MISMATCH")
            if contract.get("candidate_id") != recomputed.get("candidate_id"):
                errors.append("CH12_MW_CANDIDATE_ID_BINDING_MISMATCH")
            if contract.get("timeframe") != recomputed.get("timeframe"):
                errors.append("CH12_MW_TIMEFRAME_BINDING_MISMATCH")
            if contract.get("immutable_cutoff") != recomputed.get("immutable_cutoff"):
                errors.append("CH12_MW_CUTOFF_BINDING_MISMATCH")
            if expected_candidate_id is not None and recomputed.get("candidate_id") != expected_candidate_id:
                errors.append("CH12_MW_EXPECTED_CANDIDATE_ID_MISMATCH")
            if expected_identity_sha256 is not None and recomputed.get("ch3_ch4_ch5_candidate_identity_sha256") != expected_identity_sha256:
                errors.append("CH12_MW_EXPECTED_IDENTITY_SHA256_MISMATCH")
            if expected_pattern is not None and normalize_pattern_key(expected_pattern) != recomputed.get("pattern_key"):
                errors.append("CH12_MW_EXPECTED_PATTERN_IDENTITY_MISMATCH")
            if expected_source_series_sha256 is not None and recomputed.get("close_series_sha256") != expected_source_series_sha256:
                errors.append("CH12_MW_SOURCE_SERIES_SHA256_MISMATCH")
            if expected_source_span is not None and recomputed.get("source_span") != expected_source_span:
                errors.append("CH12_MW_SOURCE_SPAN_MISMATCH")
    status = "FAILED_VALIDATION" if errors else "UNTESTABLE" if missing else "EVIDENCE_VERIFIED"
    return {"status": status, "errors": sorted(set(errors)), "missing": sorted(set(missing)),
            "contract_sha256": contract.get("contract_sha256"),
            "measured_evidence": deepcopy(dict(contract.get("measured_evidence") or {})) if status == "EVIDENCE_VERIFIED" else None,
            "final_lock_permitted": False, "certification_authority": "NONE",
            "structural_mutation_allowed": False,
            "authority": contract.get("authority") if status == "EVIDENCE_VERIFIED" else "NOT_AUTHENTICATED"}


__all__ = ["SCHEMA", "CONTRACT_VERSION", "PINNED_TRUST_ROOTS_SHA256",
           "build_missing_wave_evidence_input", "validate_missing_wave_evidence_input",
           "sha256", "canonical_bytes"]
