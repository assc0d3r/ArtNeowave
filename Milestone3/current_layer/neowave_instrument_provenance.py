"""NEOWAVE Instrument Provenance Contract 1.0.

Portable validation and content-binding helpers for Chapter 2 ingress.
This module does not authenticate a vendor, exchange, calendar, or contract
master. It validates declared provenance and binds it cryptographically to
CH2/SDE evidence so callers cannot silently change instrument semantics.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import date, datetime, time
from typing import Any, Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCHEMA_ID = "NEOWAVE_INSTRUMENT_PROVENANCE_1_0"
CONTRACT_VERSION = "1.0"
CASH_FUTURES = {"CASH", "FUTURES"}
INSTRUMENT_KINDS = {"EQUITY", "INDEX", "ETF", "COMMODITY", "CURRENCY", "OTHER", "FUTURES"}
PRICE_BASES = {"ADJUSTED", "UNADJUSTED"}
ADJUSTMENT_METHODS = {
    "NONE", "SPLIT_ONLY", "SPLIT_AND_DISTRIBUTION", "TOTAL_RETURN",
    "BACK_ADJUSTED_DIFFERENCE", "BACK_ADJUSTED_RATIO", "CUSTOM",
}
ROLL_MODES = {"SINGLE_CONTRACT", "CONTINUOUS_CHAIN"}
ROLL_POLICIES = {"NONE", "CALENDAR_DAYS_BEFORE_EXPIRY", "VOLUME_CROSSOVER", "OPEN_INTEREST_CROSSOVER", "EXPLICIT_DATES"}
ROLL_ADJUSTMENTS = {"NONE", "DIFFERENCE", "RATIO"}
TIMEFRAMES = {"15M", "1H", "3H", "1D", "1W", "1M"}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_MIC = re.compile(r"^[A-Z0-9]{4}$")


class ProvenanceError(ValueError):
    """Declared instrument provenance is incomplete, inconsistent, or invalid."""


def _require(condition: bool, code: str, detail: str = "") -> None:
    if not condition:
        raise ProvenanceError(code if not detail else f"{code}:{detail}")


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _no_extra(value: Mapping[str, Any], allowed: set[str], code: str) -> None:
    extra = sorted(set(value) - allowed)
    _require(not extra, code, ",".join(extra))


def _parse_date(value: Any, field: str) -> date:
    _require(_nonempty(value), "PROVENANCE_DATE_REQUIRED", field)
    try:
        return date.fromisoformat(value)
    except Exception as exc:
        raise ProvenanceError(f"PROVENANCE_DATE_INVALID:{field}") from exc


def _parse_offset_datetime(value: Any, field: str) -> datetime:
    _require(_nonempty(value), "PROVENANCE_OFFSET_DATETIME_REQUIRED", field)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception as exc:
        raise ProvenanceError(f"PROVENANCE_DATETIME_INVALID:{field}") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None,
             "PROVENANCE_DATETIME_OFFSET_REQUIRED", field)
    return parsed


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _validate_session(session: Mapping[str, Any]) -> None:
    _require(_nonempty(session.get("session_id")), "PROVENANCE_SESSION_ID_REQUIRED")
    _require(_nonempty(session.get("calendar_id")), "PROVENANCE_SESSION_CALENDAR_REQUIRED")
    tz = session.get("timezone")
    _require(_nonempty(tz), "PROVENANCE_TIMEZONE_REQUIRED")
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ProvenanceError("PROVENANCE_TIMEZONE_NOT_IANA") from exc
    _require(isinstance(session.get("trading_days"), list) and bool(session["trading_days"]),
             "PROVENANCE_TRADING_DAYS_REQUIRED")
    _require(all(isinstance(x, int) and 1 <= x <= 7 for x in session["trading_days"]),
             "PROVENANCE_TRADING_DAYS_INVALID")
    _require(len(set(session["trading_days"])) == len(session["trading_days"]),
             "PROVENANCE_TRADING_DAYS_DUPLICATE")
    open_clock = None
    close_clock = None
    for field in ("regular_open", "regular_close"):
        _require(_nonempty(session.get(field)), "PROVENANCE_SESSION_CLOCK_REQUIRED", field)
        try:
            parsed_clock = time.fromisoformat(session[field])
            if field == "regular_open": open_clock = parsed_clock
            else: close_clock = parsed_clock
        except Exception as exc:
            raise ProvenanceError(f"PROVENANCE_SESSION_CLOCK_INVALID:{field}") from exc
    overnight = session.get("overnight_session", False)
    if open_clock is not None and close_clock is not None:
        _require((open_clock > close_clock) if overnight else (open_clock < close_clock),
                 "PROVENANCE_SESSION_CLOCK_ORDER_INVALID")
    breaks = session.get("breaks", [])
    _require(isinstance(breaks, list), "PROVENANCE_SESSION_BREAKS_INVALID")
    for idx, item in enumerate(breaks):
        _require(isinstance(item, Mapping), "PROVENANCE_SESSION_BREAK_INVALID", str(idx))
        for field in ("start", "end"):
            _require(_nonempty(item.get(field)), "PROVENANCE_SESSION_BREAK_CLOCK_REQUIRED", f"{idx}:{field}")
            try:
                time.fromisoformat(item[field])
            except Exception as exc:
                raise ProvenanceError(f"PROVENANCE_SESSION_BREAK_CLOCK_INVALID:{idx}:{field}") from exc
        _require(item["start"] != item["end"], "PROVENANCE_SESSION_BREAK_ZERO_LENGTH", str(idx))
    _require(isinstance(session.get("overnight_session", False), bool), "PROVENANCE_OVERNIGHT_FLAG_INVALID")


def _validate_price_adjustment(adjustment: Mapping[str, Any], cash_futures_status: str) -> None:
    basis = adjustment.get("basis")
    method = adjustment.get("method")
    _require(basis in PRICE_BASES, "PROVENANCE_PRICE_BASIS_REQUIRED")
    _require(method in ADJUSTMENT_METHODS, "PROVENANCE_ADJUSTMENT_METHOD_REQUIRED")
    source_id = adjustment.get("source_id")
    factor_hash = adjustment.get("factor_series_sha256")
    if basis == "UNADJUSTED":
        _require(method == "NONE", "UNADJUSTED_BASIS_REQUIRES_NONE_METHOD")
        _require(source_id in (None, "") and factor_hash in (None, ""),
                 "UNADJUSTED_BASIS_CANNOT_DECLARE_ADJUSTMENT_SOURCE_OR_FACTORS")
        return
    _require(method != "NONE", "ADJUSTED_BASIS_REQUIRES_ADJUSTMENT_METHOD")
    _require(_nonempty(source_id), "ADJUSTED_BASIS_SOURCE_ID_REQUIRED")
    _require(isinstance(factor_hash, str) and bool(_SHA256.match(factor_hash)),
             "ADJUSTMENT_FACTOR_SERIES_SHA256_REQUIRED")
    if cash_futures_status == "CASH":
        _require(method in {"SPLIT_ONLY", "SPLIT_AND_DISTRIBUTION", "TOTAL_RETURN", "CUSTOM"},
                 "CASH_ADJUSTMENT_METHOD_INVALID")
    else:
        _require(method in {"BACK_ADJUSTED_DIFFERENCE", "BACK_ADJUSTED_RATIO", "CUSTOM"},
                 "FUTURES_ADJUSTMENT_METHOD_INVALID")


def _validate_futures(futures: Mapping[str, Any], price_adjustment: Mapping[str, Any]) -> None:
    mode = futures.get("series_mode")
    policy = futures.get("roll_policy")
    _require(mode in ROLL_MODES, "FUTURES_SERIES_MODE_REQUIRED")
    _require(policy in ROLL_POLICIES, "FUTURES_ROLL_POLICY_REQUIRED")
    contracts = futures.get("contracts")
    _require(isinstance(contracts, list) and bool(contracts), "FUTURES_CONTRACT_LIST_REQUIRED")
    seen: set[str] = set()
    parsed_contracts: list[dict[str, Any]] = []
    previous_expiry: date | None = None
    for idx, contract in enumerate(contracts):
        _require(isinstance(contract, Mapping), "FUTURES_CONTRACT_RECORD_INVALID", str(idx))
        _no_extra(contract, {"contract_id", "expiry_date", "first_notice_date", "last_trade_date"}, "FUTURES_CONTRACT_UNKNOWN_FIELDS")
        cid = contract.get("contract_id")
        _require(_nonempty(cid), "FUTURES_CONTRACT_ID_REQUIRED", str(idx))
        _require(cid not in seen, "FUTURES_CONTRACT_ID_DUPLICATE", str(cid))
        seen.add(cid)
        expiry = _parse_date(contract.get("expiry_date"), f"contracts[{idx}].expiry_date")
        if previous_expiry is not None:
            _require(expiry > previous_expiry, "FUTURES_CONTRACT_EXPIRIES_NOT_STRICTLY_INCREASING", cid)
        previous_expiry = expiry
        first_notice = contract.get("first_notice_date")
        last_trade = contract.get("last_trade_date")
        if first_notice is not None:
            first_notice_d = _parse_date(first_notice, f"contracts[{idx}].first_notice_date")
            _require(first_notice_d <= expiry, "FUTURES_FIRST_NOTICE_AFTER_EXPIRY", cid)
        else:
            first_notice_d = None
        if last_trade is not None:
            last_trade_d = _parse_date(last_trade, f"contracts[{idx}].last_trade_date")
        else:
            last_trade_d = None
        if first_notice_d is not None and last_trade_d is not None:
            _require(first_notice_d <= last_trade_d, "FUTURES_FIRST_NOTICE_AFTER_LAST_TRADE", cid)
        parsed_contracts.append({"contract_id": cid, "expiry": expiry, "first_notice": first_notice, "last_trade": last_trade})
    events = futures.get("roll_events", [])
    _require(isinstance(events, list), "FUTURES_ROLL_EVENTS_INVALID")
    event_pairs: list[tuple[str, str, datetime]] = []
    last_event_time: datetime | None = None
    for idx, event in enumerate(events):
        _require(isinstance(event, Mapping), "FUTURES_ROLL_EVENT_INVALID", str(idx))
        _no_extra(event, {"from_contract_id", "to_contract_id", "effective_at", "trigger", "adjustment_method", "adjustment_value", "adjustment_factor"}, "FUTURES_ROLL_EVENT_UNKNOWN_FIELDS")
        old_id, new_id = event.get("from_contract_id"), event.get("to_contract_id")
        _require(old_id in seen and new_id in seen and old_id != new_id,
                 "FUTURES_ROLL_EVENT_CONTRACT_REFERENCE_INVALID", str(idx))
        when = _parse_offset_datetime(event.get("effective_at"), f"roll_events[{idx}].effective_at")
        if last_event_time is not None:
            _require(when > last_event_time, "FUTURES_ROLL_EVENTS_NOT_STRICTLY_CHRONOLOGICAL", str(idx))
        last_event_time = when
        trigger = event.get("trigger")
        _require(isinstance(trigger, Mapping), "FUTURES_ROLL_TRIGGER_REQUIRED", str(idx))
        _no_extra(trigger, {"type", "evidence_ref", "value"}, "FUTURES_ROLL_TRIGGER_UNKNOWN_FIELDS")
        _require(_nonempty(trigger.get("type")), "FUTURES_ROLL_TRIGGER_TYPE_REQUIRED", str(idx))
        _require(_nonempty(trigger.get("evidence_ref")), "FUTURES_ROLL_TRIGGER_EVIDENCE_REF_REQUIRED", str(idx))
        adjustment_method = event.get("adjustment_method")
        _require(adjustment_method in ROLL_ADJUSTMENTS, "FUTURES_ROLL_ADJUSTMENT_METHOD_INVALID", str(idx))
        if adjustment_method == "DIFFERENCE":
            _require(isinstance(event.get("adjustment_value"), (int, float)) and not isinstance(event.get("adjustment_value"), bool),
                     "FUTURES_ROLL_DIFFERENCE_VALUE_REQUIRED", str(idx))
        elif adjustment_method == "RATIO":
            factor = event.get("adjustment_factor")
            _require(isinstance(factor, (int, float)) and not isinstance(factor, bool) and factor > 0,
                     "FUTURES_ROLL_RATIO_FACTOR_REQUIRED", str(idx))
        else:
            _require(event.get("adjustment_value") in (None, 0) and event.get("adjustment_factor") in (None, 1),
                     "FUTURES_ROLL_NONE_CANNOT_DECLARE_ADJUSTMENT", str(idx))
        event_pairs.append((old_id, new_id, when))
    if mode == "SINGLE_CONTRACT":
        _require(len(contracts) == 1, "SINGLE_CONTRACT_MODE_REQUIRES_ONE_CONTRACT")
        _require(policy == "NONE" and len(events) == 0, "SINGLE_CONTRACT_MODE_CANNOT_HAVE_ROLL_POLICY_OR_EVENTS")
        _require(futures.get("continuous_series_id") in (None, ""), "SINGLE_CONTRACT_MODE_CONTINUOUS_ID_FORBIDDEN")
    else:
        _require(len(contracts) >= 2, "CONTINUOUS_FUTURES_REQUIRES_MULTIPLE_CONTRACTS")
        _require(policy != "NONE", "CONTINUOUS_FUTURES_REQUIRES_ROLL_POLICY")
        _require(len(events) >= 1, "CONTINUOUS_FUTURES_REQUIRES_ROLL_EVENTS")
        _require(_nonempty(futures.get("continuous_series_id")), "CONTINUOUS_SERIES_ID_REQUIRED")
        _require(all(event_pairs[i][1] == event_pairs[i + 1][0] for i in range(len(event_pairs) - 1)),
                 "FUTURES_ROLL_EVENT_CHAIN_DISCONNECTED")
        expected_pairs = list(zip([x["contract_id"] for x in contracts], [x["contract_id"] for x in contracts][1:]))
        declared_pairs = [(x[0], x[1]) for x in event_pairs]
        _require(declared_pairs == expected_pairs, "FUTURES_ROLL_EVENTS_DO_NOT_COVER_DECLARED_CONTRACT_SEQUENCE")
    # A continuous futures price series can be back-adjusted; a single contract
    # may still carry adjustment metadata only where its basis explicitly says so.
    if price_adjustment.get("basis") == "ADJUSTED":
        method = price_adjustment.get("method")
        _require(method in {"BACK_ADJUSTED_DIFFERENCE", "BACK_ADJUSTED_RATIO", "CUSTOM"},
                 "FUTURES_ADJUSTMENT_METHOD_INVALID")
        if method == "BACK_ADJUSTED_DIFFERENCE":
            _require(all(e.get("adjustment_method") == "DIFFERENCE" for e in events),
                     "FUTURES_ROLL_ADJUSTMENT_METHOD_PROVENANCE_MISMATCH")
        elif method == "BACK_ADJUSTED_RATIO":
            _require(all(e.get("adjustment_method") == "RATIO" for e in events),
                     "FUTURES_ROLL_ADJUSTMENT_METHOD_PROVENANCE_MISMATCH")


def validate_instrument_provenance(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and return a canonical deep-copied provenance record.

    Required fields deliberately exclude implicit defaults for market identity,
    venue, country, session/timezone and price basis.
    """
    _require(isinstance(record, Mapping), "INSTRUMENT_PROVENANCE_MAPPING_REQUIRED")
    data = copy.deepcopy(dict(record))
    _no_extra(data, {"schema", "contract_version", "instrument", "venue", "session", "price_adjustment", "futures", "source", "declared_at", "provider_authenticated", "canonical_selection", "certification_authority", "final_lock_permitted", "structural_mutation_allowed"}, "INSTRUMENT_PROVENANCE_UNKNOWN_FIELDS")
    _require(data.get("schema") == SCHEMA_ID, "INSTRUMENT_PROVENANCE_SCHEMA_MISMATCH")
    _require(data.get("contract_version") == CONTRACT_VERSION, "INSTRUMENT_PROVENANCE_VERSION_MISMATCH")
    instrument = data.get("instrument")
    _require(isinstance(instrument, Mapping), "INSTRUMENT_IDENTITY_REQUIRED")
    _no_extra(instrument, {"symbol", "instrument_id", "display_name", "instrument_kind", "cash_futures_status", "currency"}, "INSTRUMENT_IDENTITY_UNKNOWN_FIELDS")
    for field in ("symbol", "instrument_id", "display_name"):
        _require(_nonempty(instrument.get(field)), "INSTRUMENT_IDENTITY_FIELD_REQUIRED", field)
    kind = instrument.get("instrument_kind")
    _require(kind in INSTRUMENT_KINDS, "INSTRUMENT_KIND_REQUIRED")
    status = instrument.get("cash_futures_status")
    _require(status in CASH_FUTURES, "CASH_FUTURES_STATUS_REQUIRED")
    _require((status == "FUTURES") == (kind == "FUTURES"), "CASH_FUTURES_KIND_CONTRADICTION")
    currency = instrument.get("currency")
    _require(isinstance(currency, str) and bool(_CURRENCY.match(currency)), "INSTRUMENT_CURRENCY_ISO4217_REQUIRED")
    venue = data.get("venue")
    _require(isinstance(venue, Mapping), "INSTRUMENT_VENUE_REQUIRED")
    _no_extra(venue, {"venue_code", "venue_name", "mic", "country_code"}, "INSTRUMENT_VENUE_UNKNOWN_FIELDS")
    for field in ("venue_code", "venue_name"):
        _require(_nonempty(venue.get(field)), "INSTRUMENT_VENUE_FIELD_REQUIRED", field)
    country = venue.get("country_code")
    _require(isinstance(country, str) and bool(_COUNTRY.match(country)), "VENUE_COUNTRY_ISO3166_ALPHA2_REQUIRED")
    mic = venue.get("mic")
    if mic is not None:
        _require(isinstance(mic, str) and bool(_MIC.match(mic)), "VENUE_MIC_INVALID")
    session = data.get("session")
    _require(isinstance(session, Mapping), "INSTRUMENT_SESSION_REQUIRED")
    _no_extra(session, {"session_id", "calendar_id", "timezone", "trading_days", "regular_open", "regular_close", "breaks", "overnight_session"}, "INSTRUMENT_SESSION_UNKNOWN_FIELDS")
    _validate_session(session)
    adjustment = data.get("price_adjustment")
    _require(isinstance(adjustment, Mapping), "INSTRUMENT_PRICE_ADJUSTMENT_REQUIRED")
    _no_extra(adjustment, {"basis", "method", "source_id", "factor_series_sha256"}, "INSTRUMENT_PRICE_ADJUSTMENT_UNKNOWN_FIELDS")
    _validate_price_adjustment(adjustment, status)
    futures = data.get("futures")
    if status == "FUTURES":
        _require(isinstance(futures, Mapping), "FUTURES_ROLL_METADATA_REQUIRED")
        _no_extra(futures, {"series_mode", "roll_policy", "continuous_series_id", "contracts", "roll_events"}, "FUTURES_PROVENANCE_UNKNOWN_FIELDS")
        _validate_futures(futures, adjustment)
    else:
        _require(futures in (None, {}), "CASH_INSTRUMENT_CANNOT_DECLARE_FUTURES_ROLL_METADATA")
    source = data.get("source")
    _require(isinstance(source, Mapping), "INSTRUMENT_PROVENANCE_SOURCE_REQUIRED")
    _no_extra(source, {"source_id", "source_type", "source_dataset_id", "source_artifact_sha256"}, "INSTRUMENT_PROVENANCE_SOURCE_UNKNOWN_FIELDS")
    for field in ("source_id", "source_type", "source_dataset_id"):
        _require(_nonempty(source.get(field)), "INSTRUMENT_PROVENANCE_SOURCE_FIELD_REQUIRED", field)
    source_hash = source.get("source_artifact_sha256")
    _require(isinstance(source_hash, str) and bool(_SHA256.match(source_hash)), "INSTRUMENT_SOURCE_ARTIFACT_SHA256_REQUIRED")
    _require(_nonempty(data.get("declared_at")), "INSTRUMENT_PROVENANCE_DECLARED_AT_REQUIRED")
    _parse_offset_datetime(data["declared_at"], "declared_at")
    _require(data.get("provider_authenticated") is False, "PROVENANCE_PROVIDER_AUTHORITY_MUST_REMAIN_FALSE")
    _require(data.get("canonical_selection") is None, "PROVENANCE_CANONICAL_SELECTION_MUST_REMAIN_NULL")
    _require(data.get("certification_authority") == "NONE", "PROVENANCE_CERTIFICATION_AUTHORITY_MUST_REMAIN_NONE")
    _require(data.get("final_lock_permitted") is False, "PROVENANCE_FINAL_LOCK_MUST_REMAIN_FALSE")
    _require(data.get("structural_mutation_allowed") is False, "PROVENANCE_STRUCTURAL_MUTATION_MUST_REMAIN_FALSE")
    return data


def instrument_provenance_sha256(record: Mapping[str, Any]) -> str:
    return sha256_json(validate_instrument_provenance(record))


def validate_provenance_matches_source_manifest(record: Mapping[str, Any], source_manifest: Mapping[str, Any]) -> None:
    data = validate_instrument_provenance(record)
    _require(isinstance(source_manifest, Mapping), "CH2_SOURCE_MANIFEST_REQUIRED_FOR_PROVENANCE")
    venue_code = data["venue"]["venue_code"].strip().upper()
    source_venue = str(source_manifest.get("exchange") or "").strip().upper()
    _require(source_venue == venue_code, "PROVENANCE_VENUE_SOURCE_MANIFEST_MISMATCH")
    symbol = data["instrument"]["symbol"].strip().upper()
    source_symbol = str(source_manifest.get("instrument_symbol") or "").strip().upper()
    _require(source_symbol == symbol, "PROVENANCE_SYMBOL_SOURCE_MANIFEST_MISMATCH")
    source_country = source_manifest.get("country_code")
    if source_country is not None:
        _require(str(source_country).upper() == data["venue"]["country_code"],
                 "PROVENANCE_COUNTRY_SOURCE_MANIFEST_MISMATCH")
    source_basis = source_manifest.get("price_basis")
    if source_basis is not None:
        _require(source_basis == data["price_adjustment"]["basis"],
                 "PROVENANCE_PRICE_BASIS_SOURCE_MANIFEST_MISMATCH")


def validate_observed_contract_sequence(
    provenance: Mapping[str, Any],
    observations: Sequence[Mapping[str, Any]],
) -> None:
    """Check per-source-row futures contract IDs against the declared roll chain.

    Each observation requires an offset-aware `timestamp` and `contract_id`.
    Cash instruments must not carry contract IDs.
    """
    data = validate_instrument_provenance(provenance)
    _require(isinstance(observations, Sequence) and len(observations) > 0, "SOURCE_CONTRACT_OBSERVATIONS_REQUIRED")
    status = data["instrument"]["cash_futures_status"]
    if status == "CASH":
        _require(all(not x.get("contract_id") for x in observations), "CASH_SOURCE_ROW_HAS_FUTURES_CONTRACT_ID")
        return
    fut = data["futures"]
    allowed = {x["contract_id"] for x in fut["contracts"]}
    events = fut.get("roll_events", [])
    observed_pairs: list[tuple[str, str, datetime]] = []
    prev_id: str | None = None
    prev_ts: datetime | None = None
    for idx, item in enumerate(observations):
        _require(isinstance(item, Mapping), "SOURCE_CONTRACT_OBSERVATION_INVALID", str(idx))
        cid = item.get("contract_id")
        _require(cid in allowed, "SOURCE_ROW_CONTRACT_NOT_IN_DECLARED_CHAIN", str(idx))
        ts = _parse_offset_datetime(item.get("timestamp"), f"observations[{idx}].timestamp")
        if prev_ts is not None:
            _require(ts > prev_ts, "SOURCE_CONTRACT_OBSERVATION_TIME_NOT_INCREASING", str(idx))
        if prev_id is not None and cid != prev_id:
            observed_pairs.append((prev_id, cid, ts))
        prev_id, prev_ts = cid, ts
    if fut["series_mode"] == "SINGLE_CONTRACT":
        _require(len({x.get("contract_id") for x in observations}) <= 1, "SINGLE_CONTRACT_SOURCE_ROWS_CONTAIN_MULTIPLE_CONTRACTS")
        return
    declared = [(e["from_contract_id"], e["to_contract_id"], _parse_offset_datetime(e["effective_at"], "roll_event.effective_at")) for e in events]
    for old_id, new_id, observed_at in observed_pairs:
        matches = [(a, b, effective) for a, b, effective in declared if a == old_id and b == new_id and observed_at >= effective]
        _require(bool(matches), "OBSERVED_FUTURES_CONTRACT_TRANSITION_WITHOUT_DECLARED_ROLL_EVENT", f"{old_id}->{new_id}@{observed_at.isoformat()}")


def bind_provenance_to_payload(payload: Mapping[str, Any], provenance: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of a CH2/SDE payload bound to the validated provenance digest."""
    _require(isinstance(payload, Mapping), "PROVENANCE_BINDING_PAYLOAD_MAPPING_REQUIRED")
    data = validate_instrument_provenance(provenance)
    digest = sha256_json(data)
    result = copy.deepcopy(dict(payload))
    existing = result.get("instrument_provenance_sha256")
    _require(existing in (None, digest), "INSTRUMENT_PROVENANCE_DIGEST_CONFLICT")
    result["instrument_provenance"] = data
    result["instrument_provenance_sha256"] = digest
    source_receipt = result.get("receipt_sha256") or result.get("ch2_receipt_sha256")
    if source_receipt is not None:
        _require(isinstance(source_receipt, str) and bool(_SHA256.match(source_receipt)), "CH2_RECEIPT_SHA256_INVALID_FOR_PROVENANCE_BINDING")
        result["instrument_bound_receipt_sha256"] = sha256_json({
            "base_receipt_sha256": source_receipt,
            "instrument_provenance_sha256": digest,
            "contract": SCHEMA_ID,
        })
    return result


def verify_provenance_binding(payload: Mapping[str, Any], expected_provenance: Mapping[str, Any]) -> dict[str, Any]:
    """Verify exact provenance object and digest in a CH2/SDE evidence payload."""
    data = validate_instrument_provenance(expected_provenance)
    expected_digest = sha256_json(data)
    _require(isinstance(payload, Mapping), "PROVENANCE_BINDING_PAYLOAD_MAPPING_REQUIRED")
    actual = payload.get("instrument_provenance")
    actual_digest = payload.get("instrument_provenance_sha256")
    _require(isinstance(actual, Mapping), "INSTRUMENT_PROVENANCE_PAYLOAD_MISSING")
    actual_validated = validate_instrument_provenance(actual)
    actual_content_digest = sha256_json(actual_validated)
    _require(actual_digest == expected_digest and actual_content_digest == expected_digest,
             "INSTRUMENT_PROVENANCE_DIGEST_MISMATCH")
    source_receipt = payload.get("receipt_sha256") or payload.get("ch2_receipt_sha256")
    if source_receipt is not None:
        expected_bound = sha256_json({"base_receipt_sha256": source_receipt,
            "instrument_provenance_sha256": expected_digest, "contract": SCHEMA_ID})
        _require(payload.get("instrument_bound_receipt_sha256") == expected_bound,
                 "INSTRUMENT_BOUND_RECEIPT_SHA256_MISMATCH")
    return {"status": "PASS_CONTENT_BINDING_ONLY", "instrument_provenance_sha256": expected_digest,
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False}


def validate_timeframe_provenance_set(records_by_timeframe: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Require the exact CH2 six-timeframe set to share one provenance digest."""
    _require(isinstance(records_by_timeframe, Mapping), "TIMEFRAME_PROVENANCE_MAPPING_REQUIRED")
    _require(set(records_by_timeframe) == TIMEFRAMES, "TIMEFRAME_PROVENANCE_EXACT_SIX_SET_REQUIRED",
             f"expected={sorted(TIMEFRAMES)} actual={sorted(records_by_timeframe)}")
    digests = {tf: instrument_provenance_sha256(record) for tf, record in records_by_timeframe.items()}
    unique = set(digests.values())
    _require(len(unique) == 1, "TIMEFRAME_INSTRUMENT_PROVENANCE_DIGEST_MISMATCH")
    return {"status": "PASS_CONTENT_BINDING_ONLY", "timeframes": sorted(TIMEFRAMES),
            "instrument_provenance_sha256": next(iter(unique)), "digest_by_timeframe": digests,
            "provider_authenticated": False, "canonical_selection": None,
            "certification_authority": "NONE", "final_lock_permitted": False,
            "structural_mutation_allowed": False}
