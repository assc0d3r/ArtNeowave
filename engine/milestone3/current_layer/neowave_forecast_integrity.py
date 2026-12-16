"""Fail-closed forecast, freshness, candidate-coverage, Diametric, and parity gates.

This module is intentionally dependency-free so it can be integrated into the Windows
NEOWAVE runtime without a new package installation. It validates evidence; it does not
infer or certify a NeoWave pattern.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import math
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

DIRECTIONS = {"UP", "DOWN"}
KNOWN_FAMILIES = (
    "ZIGZAG", "FLAT", "DOUBLE_CORRECTION", "TRIPLE_CORRECTION", "TRIANGLE", "DIAMETRIC", "SYMMETRICAL"
)
DIAMETRIC_FOLLOWUP = [
    "VALIDATE_INTERNAL_CORRECTIVE_SUBDIVISIONS_FOR_ALL_SEVEN_LEGS",
    "APPLY_GOVERNED_DIAMETRIC_TIME_AND_PRICE_RULES",
    "CHECK_PARENT_DEGREE_AND_SURROUNDING_STRUCTURE",
    "RUN_CH3_CH12_AND_CH8_ADJUDICATION",
]
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def parse_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise TypeError(f"timestamp must be an ISO-8601 string or datetime, got {type(value).__name__}")
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset")
    return dt


def canonical_anchor_sha256(*, anchor_price: float, anchor_time: str,
                            anchor_source_timeframe: str, anchor_source_record_id: str) -> str:
    """Hash the canonical anchor identity record used by forecast provenance."""
    anchor_doc = {
        "anchor_price": float(anchor_price),
        "anchor_source_record_id": str(anchor_source_record_id),
        "anchor_source_timeframe": str(anchor_source_timeframe),
        "anchor_time": str(anchor_time),
    }
    payload = json.dumps(anchor_doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _number(record: Mapping[str, Any], key: str, issues: list[dict[str, str]]) -> float | None:
    try:
        value = float(record[key])
        if not math.isfinite(value):
            raise ValueError("not finite")
        return value
    except (KeyError, TypeError, ValueError):
        issues.append({"code": "REQUIRED_FINITE_NUMERIC_FIELD_MISSING_OR_INVALID", "field": key})
        return None


def _issue(code: str, detail: str = "", **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"code": code}
    if detail:
        out["detail"] = detail
    out.update(extra)
    return out


def validate_forecast(record: Mapping[str, Any], *, price_epsilon: float = 1e-8) -> dict[str, Any]:
    """Validate one forecast before any target or ETA can be emitted.

    Required fields deliberately include explicit anchor provenance. Missing provenance is
    a blocking issue, not an excuse to silently borrow an anchor from another timeframe.
    """
    issues: list[dict[str, Any]] = []
    required_text = (
        "forecast_id", "source_timeframe", "scenario_intent", "current_leg_direction",
        "forecast_direction", "anchor_time", "anchor_source_timeframe",
        "anchor_source_record_id", "anchor_payload_sha256", "analysis_cutoff",
        "forecast_start", "forecast_end",
    )
    for key in required_text:
        if not isinstance(record.get(key), str) or not record.get(key, "").strip():
            issues.append(_issue("REQUIRED_PROVENANCE_OR_LABEL_MISSING", field=key))

    anchor = _number(record, "anchor_price", issues)
    target_low = _number(record, "target_low", issues)
    target_high = _number(record, "target_high", issues)
    invalid_low = _number(record, "invalidation_low", issues)
    invalid_high = _number(record, "invalidation_high", issues)

    current_dir = str(record.get("current_leg_direction", "")).upper()
    forecast_dir = str(record.get("forecast_direction", "")).upper()
    intent = str(record.get("scenario_intent", "")).upper()
    if current_dir not in DIRECTIONS:
        issues.append(_issue("CURRENT_LEG_DIRECTION_INVALID", str(current_dir)))
    if forecast_dir not in DIRECTIONS:
        issues.append(_issue("FORECAST_DIRECTION_INVALID", str(forecast_dir)))

    if target_low is not None and target_high is not None and target_low > target_high:
        issues.append(_issue("TARGET_RANGE_INVERTED", "target_low must be <= target_high"))
    if invalid_low is not None and invalid_high is not None and invalid_low > invalid_high:
        issues.append(_issue("INVALIDATION_RANGE_INVERTED", "invalidation_low must be <= invalidation_high"))

    if record.get("source_timeframe") and record.get("anchor_source_timeframe") and (
        record["source_timeframe"] != record["anchor_source_timeframe"]
    ):
        issues.append(_issue(
            "ANCHOR_TIMEFRAME_MISMATCH",
            "forecast and anchor must refer to the same declared source timeframe",
            forecast_timeframe=record["source_timeframe"],
            anchor_timeframe=record["anchor_source_timeframe"],
        ))

    payload_hash = record.get("anchor_payload_sha256")
    if not isinstance(payload_hash, str) or not SHA256_RE.fullmatch(payload_hash.lower()):
        issues.append(_issue("ANCHOR_PAYLOAD_HASH_INVALID", "expected a 64-character SHA-256 hex digest"))
    elif anchor is not None and all(isinstance(record.get(k), str) and record.get(k) for k in (
        "anchor_time", "anchor_source_timeframe", "anchor_source_record_id"
    )):
        calculated_anchor_hash = canonical_anchor_sha256(
            anchor_price=anchor, anchor_time=record["anchor_time"],
            anchor_source_timeframe=record["anchor_source_timeframe"],
            anchor_source_record_id=record["anchor_source_record_id"],
        )
        if calculated_anchor_hash != payload_hash.lower():
            issues.append(_issue(
                "ANCHOR_RECORD_HASH_MISMATCH",
                "anchor SHA-256 does not match its canonical price/time/timeframe/record identity",
                expected=calculated_anchor_hash, actual=payload_hash.lower(),
            ))

    if current_dir in DIRECTIONS and forecast_dir in DIRECTIONS:
        expected = current_dir if "CONTINUATION" in intent else (
            ("UP" if current_dir == "DOWN" else "DOWN") if "RETRACEMENT" in intent else None
        )
        if expected is None:
            issues.append(_issue("SCENARIO_INTENT_UNSUPPORTED", intent))
        elif forecast_dir != expected:
            issues.append(_issue(
                "FORECAST_DIRECTION_CONTRADICTS_SCENARIO_INTENT",
                f"intent {intent} with current leg {current_dir} requires target direction {expected}",
                actual=forecast_dir,
                expected=expected,
            ))

        if anchor is not None and target_low is not None and target_high is not None and expected is not None:
            if expected == "DOWN" and not target_high < anchor - price_epsilon:
                issues.append(_issue(
                    "TARGET_DIRECTION_CONTRADICTS_ANCHOR",
                    "a DOWN target must lie strictly below its trace-proven anchor",
                    anchor=anchor, target_low=target_low, target_high=target_high,
                ))
            elif expected == "UP" and not target_low > anchor + price_epsilon:
                issues.append(_issue(
                    "TARGET_DIRECTION_CONTRADICTS_ANCHOR",
                    "an UP target must lie strictly above its trace-proven anchor",
                    anchor=anchor, target_low=target_low, target_high=target_high,
                ))

    # A directional invalidation must lie on the adverse side of the target anchor.
    if anchor is not None and invalid_low is not None and invalid_high is not None and forecast_dir in DIRECTIONS:
        if forecast_dir == "DOWN" and invalid_low < anchor - price_epsilon:
            issues.append(_issue(
                "INVALIDATION_ON_WRONG_SIDE_OF_ANCHOR",
                "a DOWN forecast invalidation must be at/above the anchor",
                anchor=anchor, invalidation_low=invalid_low, invalidation_high=invalid_high,
            ))
        elif forecast_dir == "UP" and invalid_high > anchor + price_epsilon:
            issues.append(_issue(
                "INVALIDATION_ON_WRONG_SIDE_OF_ANCHOR",
                "an UP forecast invalidation must be at/below the anchor",
                anchor=anchor, invalidation_low=invalid_low, invalidation_high=invalid_high,
            ))

    parsed: dict[str, datetime] = {}
    for key in ("anchor_time", "analysis_cutoff", "forecast_start", "forecast_end"):
        try:
            parsed[key] = parse_timestamp(record[key])
        except (KeyError, TypeError, ValueError) as exc:
            issues.append(_issue("TIMESTAMP_INVALID_OR_TIMEZONE_MISSING", str(exc), field=key))
    if all(k in parsed for k in ("anchor_time", "analysis_cutoff")):
        if parsed["anchor_time"] > parsed["analysis_cutoff"]:
            issues.append(_issue("ANCHOR_AFTER_ANALYSIS_CUTOFF"))
    if all(k in parsed for k in ("analysis_cutoff", "forecast_start", "forecast_end")):
        if parsed["forecast_start"] < parsed["analysis_cutoff"]:
            issues.append(_issue("FORECAST_ETA_START_BEFORE_ANALYSIS_CUTOFF"))
        if parsed["forecast_end"] < parsed["forecast_start"]:
            issues.append(_issue("FORECAST_ETA_RANGE_INVERTED"))

    unique: list[dict[str, Any]] = []
    seen = set()
    for item in issues:
        key = (item.get("code"), item.get("field"), item.get("detail"))
        if key not in seen:
            seen.add(key)
            unique.append(item)

    # The target and its time window are separate outputs.  An invalid/stale ETA must
    # not erase a geometrically valid target anchored to the immutable analysis cutoff.
    # Only ETA-specific defects are excluded from the target gate; provenance,
    # direction, anchor/hash, target range and invalidation defects still block target.
    eta_only_codes = {
        "FORECAST_ETA_START_BEFORE_ANALYSIS_CUTOFF",
        "FORECAST_ETA_RANGE_INVERTED",
    }
    def is_eta_only(item: Mapping[str, Any]) -> bool:
        code = str(item.get("code") or "")
        field = str(item.get("field") or "")
        return (code in eta_only_codes or
                (code == "REQUIRED_PROVENANCE_OR_LABEL_MISSING" and field in {"forecast_start", "forecast_end"}) or
                (code == "TIMESTAMP_INVALID_OR_TIMEZONE_MISSING" and field in {"forecast_start", "forecast_end"}))

    target_issues = [item for item in unique if not is_eta_only(item)]
    eta_issues = list(unique)  # An ETA requires every target and time condition to pass.
    target_allowed = not target_issues
    eta_allowed = not eta_issues
    passed = target_allowed and eta_allowed
    return {
        "forecast_id": record.get("forecast_id"),
        "gate": "PASS" if passed else "BLOCKED",
        "target_gate": "PASS" if target_allowed else "BLOCKED",
        "eta_gate": "PASS" if eta_allowed else "BLOCKED",
        "target_emission_allowed": target_allowed,
        "eta_emission_allowed": eta_allowed,
        "blocking_issue_count": len(unique),
        "target_blocking_issue_count": len(target_issues),
        "eta_blocking_issue_count": len(eta_issues),
        "issues": unique,
        "target_issues": target_issues,
        "eta_issues": eta_issues,
        "generated_consistency": "PASS" if passed else "FAIL_CLOSED",
        "source_consistency_label_ignored": record.get("source_consistency_label"),
        "note": "Target geometry/provenance and ETA timing are independently gated. A provisional target may remain visible when the ETA is unavailable or stale; neither result certifies structural identity or calibrates probabilities.",
    }


def gate_before_emit(record: Mapping[str, Any], *, expected_latest_completed_bar: str | None = None,
                     historical_run: bool = False) -> dict[str, Any]:
    """Return a validated provisional target separately from its freshness-gated ETA.

    Structural certification remains independent. When target geometry and provenance
    pass but the analysis cutoff is stale/unverified, the target is returned as a
    historical-as-of-cutoff provisional value while the ETA is withheld.
    """
    forecast = validate_forecast(record)
    freshness = validate_freshness(
        record.get("analysis_cutoff", ""), expected_latest_completed_bar,
        historical_run=historical_run,
    ) if expected_latest_completed_bar else {
        "gate": "BLOCKED", "mode": "CURRENT",
        "issues": [_issue("EXPECTED_LATEST_COMPLETED_BAR_NOT_SUPPLIED")]
    }
    issues = list(forecast["issues"]) + list(freshness["issues"])
    target_allowed = bool(forecast.get("target_emission_allowed"))
    eta_allowed = bool(forecast.get("eta_emission_allowed")) and freshness["gate"] == "PASS"
    allowed = target_allowed and eta_allowed
    target_state = (
        "PROVISIONAL_AS_OF_IMMUTABLE_CUTOFF" if freshness["gate"] == "PASS"
        else "PROVISIONAL_STALE_OR_UNVERIFIED_AS_OF_IMMUTABLE_CUTOFF"
    ) if target_allowed else "WITHHELD_TARGET_GEOMETRY_OR_PROVENANCE_FAILED"
    eta_state = "PASS" if eta_allowed else (
        "WITHHELD_TARGET_GATE_FAILED" if not target_allowed else
        "WITHHELD_ETA_OR_FRESHNESS_GATE_FAILED"
    )
    if not target_allowed:
        annotation = "TARGET_WITHHELD_GEOMETRY_OR_PROVENANCE_GATE"
    elif not eta_allowed:
        annotation = "ETA_WITHHELD_TARGET_RETAINED_AS_PROVISIONAL"
    else:
        annotation = None
    return {
        "forecast_id": record.get("forecast_id"),
        "gate": "PASS" if allowed else "BLOCKED",
        "target_gate": forecast.get("target_gate", "BLOCKED"),
        "eta_gate": "PASS" if eta_allowed else "BLOCKED",
        "target": {"low": record.get("target_low"), "high": record.get("target_high")} if target_allowed else None,
        "target_status": target_state,
        "eta": {"start": record.get("forecast_start"), "end": record.get("forecast_end")} if eta_allowed else None,
        "eta_status": eta_state,
        "withheld_annotation": annotation,
        "issues": issues,
        "target_issues": forecast.get("target_issues", forecast["issues"]),
        "eta_issues": list(forecast.get("eta_issues", forecast["issues"])) + list(freshness.get("issues") or []),
        "direction_anchor_gate": forecast["target_gate"],
        "freshness_gate": freshness["gate"],
        "freshness_mode": freshness.get("mode", "CURRENT"),
    }


def validate_freshness(analysis_cutoff: str, expected_latest_completed_bar: str | None,
                       *, historical_run: bool = False) -> dict[str, Any]:
    """Require explicit agreement with the ingestion manifest in live/current mode.

    The module does not guess exchange holidays or data availability. The caller must pass
    the latest completed canonical bar declared by the actual input-data manifest.
    """
    issues: list[dict[str, Any]] = []
    try:
        cutoff = parse_timestamp(analysis_cutoff)
    except (TypeError, ValueError) as exc:
        return {"gate": "BLOCKED", "issues": [_issue("ANALYSIS_CUTOFF_INVALID", str(exc))]}
    if not expected_latest_completed_bar:
        return {"gate": "BLOCKED", "issues": [_issue("EXPECTED_LATEST_COMPLETED_BAR_NOT_SUPPLIED")]}
    try:
        latest = parse_timestamp(expected_latest_completed_bar)
    except (TypeError, ValueError) as exc:
        return {"gate": "BLOCKED", "issues": [_issue("EXPECTED_LATEST_COMPLETED_BAR_INVALID", str(exc))]}

    if cutoff > latest:
        issues.append(_issue("ANALYSIS_CUTOFF_AFTER_LATEST_COMPLETED_BAR", analysis_cutoff=analysis_cutoff,
                             latest_completed_bar=expected_latest_completed_bar))
    elif cutoff < latest and not historical_run:
        issues.append(_issue("ANALYSIS_CUTOFF_STALE_VS_EXPECTED_LATEST_COMPLETED_BAR",
                             "live/current run must consume the newest completed bar; use historical_run only for an intentional replay",
                             analysis_cutoff=analysis_cutoff, latest_completed_bar=expected_latest_completed_bar))
    return {
        "gate": "PASS" if not issues else "BLOCKED",
        "mode": "HISTORICAL_REPLAY" if historical_run else "CURRENT",
        "analysis_cutoff": analysis_cutoff,
        "expected_latest_completed_bar": expected_latest_completed_bar,
        "issues": issues,
    }


def validate_diametric_candidate(legs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit the seven-leg direction/continuity skeleton; never certify a Diametric here."""
    issues: list[dict[str, Any]] = []
    if len(legs) != 7:
        return {
            "skeleton_gate": "FAIL", "overall_candidate_status": "REJECTED_GEOMETRY",
            "issues": [_issue("DIAMETRIC_REQUIRES_EXACTLY_SEVEN_LEGS", f"received {len(legs)}")],
            "required_followup": DIAMETRIC_FOLLOWUP,
            "screen_scope": "SEVEN_LEG_DIRECTION_AND_CONNECTED_GEOMETRY_ONLY_NOT_CERTIFICATION",
        }
    directions: list[str] = []
    durations: list[float] = []
    magnitudes: list[float] = []
    for idx, leg in enumerate(legs):
        label = chr(ord("A") + idx)
        direction = str(leg.get("direction", "")).upper()
        directions.append(direction)
        if direction not in DIRECTIONS:
            issues.append(_issue("DIAMETRIC_LEG_DIRECTION_INVALID", label, leg=label))
        try:
            p0, p1 = float(leg["from_price"]), float(leg["to_price"])
            if not math.isfinite(p0) or not math.isfinite(p1) or abs(p1 - p0) < 1e-12:
                raise ValueError("prices must be finite and distinct")
            inferred = "UP" if p1 > p0 else "DOWN"
            magnitudes.append(abs(p1 - p0))
            if direction in DIRECTIONS and inferred != direction:
                issues.append(_issue("DIAMETRIC_DIRECTION_PRICE_MISMATCH", label, leg=label,
                                     declared=direction, inferred=inferred))
        except (KeyError, TypeError, ValueError) as exc:
            issues.append(_issue("DIAMETRIC_LEG_PRICE_GEOMETRY_INVALID", str(exc), leg=label))
        try:
            t0 = parse_timestamp(leg["start_time"])
            t1 = parse_timestamp(leg["end_time"])
            seconds = (t1 - t0).total_seconds()
            if seconds <= 0:
                raise ValueError("end_time must be later than start_time")
            durations.append(seconds)
        except (KeyError, TypeError, ValueError) as exc:
            issues.append(_issue("DIAMETRIC_LEG_TIME_GEOMETRY_INVALID", str(exc), leg=label))

    same_direction_transitions: list[str] = []
    for idx in range(1, len(directions)):
        if directions[idx] in DIRECTIONS and directions[idx - 1] == directions[idx]:
            left, right = chr(ord("A") + idx - 1), chr(ord("A") + idx)
            same_direction_transitions.append(f"{left}-{right}")
    if same_direction_transitions:
        issues.append(_issue("DIAMETRIC_LEGS_MUST_ALTERNATE_DIRECTION",
                             ", ".join(same_direction_transitions), transitions=same_direction_transitions))

    # Adjacent legs must connect both in price and timestamp. This prevents accidental
    # validation of seven detached swings which happen to alternate direction.
    for idx in range(1, len(legs)):
        prev, curr = legs[idx - 1], legs[idx]
        try:
            if not math.isclose(float(prev["to_price"]), float(curr["from_price"]), abs_tol=1e-8, rel_tol=0):
                issues.append(_issue("DIAMETRIC_LEGS_NOT_PRICE_CONNECTED",
                                     f"{chr(ord('A') + idx - 1)}-{chr(ord('A') + idx)}"))
            if parse_timestamp(prev["end_time"]) != parse_timestamp(curr["start_time"]):
                issues.append(_issue("DIAMETRIC_LEGS_NOT_TIME_CONNECTED",
                                     f"{chr(ord('A') + idx - 1)}-{chr(ord('A') + idx)}"))
        except (KeyError, TypeError, ValueError):
            # Corresponding per-leg geometry error was already recorded.
            pass

    unique: list[dict[str, Any]] = []
    seen = set()
    for issue in issues:
        marker = (issue.get("code"), issue.get("detail"), issue.get("leg"), tuple(issue.get("transitions", [])))
        if marker not in seen:
            seen.add(marker)
            unique.append(issue)
    skeleton_pass = not unique
    return {
        "skeleton_gate": "PASS" if skeleton_pass else "FAIL",
        # A valid direction/continuity screen is necessary, never sufficient for a valid pattern.
        "overall_candidate_status": "PENDING_FULL_NEO_WAVE_RULES" if skeleton_pass else "REJECTED_GEOMETRY",
        "directions": directions,
        "leg_magnitudes": magnitudes,
        "leg_durations_seconds": durations,
        "issues": unique,
        "required_followup": DIAMETRIC_FOLLOWUP,
        "screen_scope": "SEVEN_LEG_DIRECTION_AND_CONNECTED_GEOMETRY_ONLY_NOT_CERTIFICATION",
        "certified_diametric": False,
    }


def audit_diametric_search(*, generated: int, explored: int, declared_search_space: int | None,
                            valid_skeletons: int, search_space_complete: bool,
                            rejection_reasons: Mapping[str, int] | None = None) -> dict[str, Any]:
    """Separate exhaustive-within-bound from exhaustive-over-the-entire-space."""
    issues: list[dict[str, Any]] = []
    if min(generated, explored, valid_skeletons) < 0:
        issues.append(_issue("SEARCH_COUNTS_CANNOT_BE_NEGATIVE"))
    if valid_skeletons > generated or explored > generated:
        issues.append(_issue("SEARCH_COUNT_RELATIONSHIP_INVALID"))
    bounded_exhaustive = declared_search_space is not None and explored == declared_search_space
    globally_exhaustive = bool(search_space_complete and bounded_exhaustive)
    return {
        "generated": generated,
        "explored": explored,
        "declared_search_space": declared_search_space,
        "valid_direction_skeletons": valid_skeletons,
        "exhaustive_within_declared_space": bounded_exhaustive,
        "global_search_exhaustive": globally_exhaustive,
        "search_completeness_claim": "GLOBAL_EXHAUSTIVE" if globally_exhaustive else (
            "BOUNDED_SPACE_EXHAUSTIVE_ONLY" if bounded_exhaustive else "TRUNCATED_OR_UNPROVEN"
        ),
        "rejection_reasons": dict(rejection_reasons or {}),
        "issues": issues,
        "certifies_any_diametric": False,
    }


def summarize_candidate_families(rows: Sequence[Mapping[str, Any]], *, expected_families: Iterable[str] = KNOWN_FAMILIES) -> dict[str, Any]:
    """Summarize returned-candidate statuses without conflating supported/underdetermined/rejected."""
    summary: dict[str, dict[str, int]] = {}
    for row in rows:
        fam = str(row.get("family", "UNKNOWN")).upper()
        status = str(row.get("status", "UNKNOWN")).upper()
        summary.setdefault(fam, {"returned": 0, "supported": 0, "underdetermined": 0, "rejected_geometry": 0, "other": 0})
        summary[fam]["returned"] += 1
        if status in {"SUPPORTED", "SUPPORTED_CANDIDATE"}:
            summary[fam]["supported"] += 1
        elif status in {"UNDERDETERMINED", "UNDERDETERMINED_NESTED_SUBDIVISION_REQUIRED", "PENDING"}:
            summary[fam]["underdetermined"] += 1
        elif status in {"REJECTED_GEOMETRY", "GEOMETRY_REJECTED", "REJECTED"}:
            summary[fam]["rejected_geometry"] += 1
        else:
            summary[fam]["other"] += 1
    expected = set(x.upper() for x in expected_families)
    missing = sorted(expected - set(summary))
    returned_total = sum(x["returned"] for x in summary.values())
    supported_total = sum(x["supported"] for x in summary.values())
    underdetermined_total = sum(x["underdetermined"] for x in summary.values())
    rejected_total = sum(x["rejected_geometry"] for x in summary.values())
    return {
        "expected_family_count": len(expected),
        "families_present": sorted(summary),
        "missing_families": missing,
        "coverage_gate": "PASS" if not missing else "BLOCKED",
        "returned": returned_total,
        "supported": supported_total,
        "underdetermined": underdetermined_total,
        "geometry_rejected": rejected_total,
        "other_status": returned_total - supported_total - underdetermined_total - rejected_total,
        "family_summary": summary,
    }


def audit_candidate_registry(candidates: Sequence[Mapping[str, Any]],
                            family_generation_audit: Sequence[Mapping[str, Any]],
                            *, expected_families: Iterable[str] = KNOWN_FAMILIES) -> dict[str, Any]:
    """Reconcile returned candidates against raw generation and cap-exclusion ledgers.

    `family_generation_audit` rows require `family`, `generated`, `returned`,
    `excluded_by_cap`, `generated_supported`, `generated_underdetermined`, and
    `generated_geometry_rejected`. Returned status counts are recomputed from candidate IDs.
    """
    returned_summary = summarize_candidate_families(candidates, expected_families=expected_families)
    expected = {name.upper() for name in expected_families}
    audit_by_family: dict[str, Mapping[str, Any]] = {}
    issues: list[dict[str, Any]] = []
    for row in family_generation_audit:
        family = str(row.get("family", "")).upper()
        if not family:
            issues.append(_issue("GENERATION_AUDIT_FAMILY_MISSING"))
        elif family in audit_by_family:
            issues.append(_issue("DUPLICATE_FAMILY_GENERATION_AUDIT", family))
        else:
            audit_by_family[family] = row
    missing_audits = sorted(expected - set(audit_by_family))
    unexpected_audits = sorted(set(audit_by_family) - expected)
    if missing_audits:
        issues.append(_issue("FAMILY_GENERATION_AUDIT_MISSING_FAMILIES", ",".join(missing_audits)))
    if unexpected_audits:
        issues.append(_issue("UNEXPECTED_FAMILY_GENERATION_AUDITS", ",".join(unexpected_audits)))

    all_family_details: dict[str, Any] = {}
    total_generated = total_returned = total_excluded = 0
    total_raw_supported = total_raw_underdetermined = total_raw_rejected = 0
    total_returned_supported = total_returned_underdetermined = total_returned_rejected = 0
    candidate_families = returned_summary["family_summary"]
    for family in sorted(expected | set(audit_by_family) | set(candidate_families)):
        audit = audit_by_family.get(family)
        ret = candidate_families.get(family, {"returned": 0, "supported": 0, "underdetermined": 0, "rejected_geometry": 0, "other": 0})
        if audit is None:
            all_family_details[family] = {"gate": "BLOCKED", "issue": "MISSING_GENERATION_AUDIT", "returned_status": ret}
            continue
        count_keys = ("generated", "returned", "excluded_by_cap", "generated_supported",
                      "generated_underdetermined", "generated_geometry_rejected")
        values: dict[str, int] = {}
        for key in count_keys:
            try:
                values[key] = int(audit[key])
                if values[key] < 0:
                    raise ValueError("negative")
            except (KeyError, TypeError, ValueError):
                issues.append(_issue("GENERATION_AUDIT_COUNT_MISSING_OR_INVALID", family=family, field=key))
                values[key] = -1
        generated = values["generated"]
        returned = values["returned"]
        excluded = values["excluded_by_cap"]
        raw_status_sum = values["generated_supported"] + values["generated_underdetermined"] + values["generated_geometry_rejected"]
        family_issues: list[str] = []
        if generated >= 0 and returned >= 0 and excluded >= 0 and generated != returned + excluded:
            family_issues.append("GENERATED_MUST_EQUAL_RETURNED_PLUS_CAP_EXCLUDED")
        if generated >= 0 and raw_status_sum >= 0 and generated != raw_status_sum:
            family_issues.append("RAW_GENERATED_STATUSES_DO_NOT_SUM_TO_GENERATED")
        if returned >= 0 and returned != ret["returned"]:
            family_issues.append("RETURNED_COUNT_DOES_NOT_MATCH_CANDIDATE_REGISTRY")

        excluded_supported = values["generated_supported"] - ret["supported"] if values["generated_supported"] >= 0 else -1
        excluded_undetermined = values["generated_underdetermined"] - ret["underdetermined"] if values["generated_underdetermined"] >= 0 else -1
        excluded_rejected = values["generated_geometry_rejected"] - ret["rejected_geometry"] if values["generated_geometry_rejected"] >= 0 else -1
        if min(excluded_supported, excluded_undetermined, excluded_rejected) < 0:
            family_issues.append("RETURNED_STATUS_EXCEEDS_RAW_GENERATED_STATUS")
        elif excluded >= 0 and excluded != excluded_supported + excluded_undetermined + excluded_rejected:
            family_issues.append("CAP_EXCLUDED_STATUS_COUNTS_DO_NOT_RECONCILE")
        issues.extend(_issue(code, family) for code in family_issues)

        raw_status = {"supported": values["generated_supported"],
                      "underdetermined": values["generated_underdetermined"],
                      "geometry_rejected": values["generated_geometry_rejected"]}
        excluded_status = {"supported": excluded_supported, "underdetermined": excluded_undetermined,
                           "geometry_rejected": excluded_rejected}
        all_family_details[family] = {
            "gate": "PASS" if not family_issues else "BLOCKED",
            "generated": generated, "returned": returned, "excluded_by_cap": excluded,
            "raw_generated_status": raw_status, "returned_status": {
                "supported": ret["supported"], "underdetermined": ret["underdetermined"],
                "geometry_rejected": ret["rejected_geometry"], "other": ret["other"],
            },
            "cap_excluded_status_derived": excluded_status,
            "family_search_metadata": {k: audit[k] for k in (
                "search_explored", "declared_search_space", "search_space_complete", "rejection_reasons"
            ) if k in audit},
            "issues": family_issues,
        }
        if generated >= 0: total_generated += generated
        if returned >= 0: total_returned += returned
        if excluded >= 0: total_excluded += excluded
        if values["generated_supported"] >= 0: total_raw_supported += values["generated_supported"]
        if values["generated_underdetermined"] >= 0: total_raw_underdetermined += values["generated_underdetermined"]
        if values["generated_geometry_rejected"] >= 0: total_raw_rejected += values["generated_geometry_rejected"]
        total_returned_supported += ret["supported"]
        total_returned_underdetermined += ret["underdetermined"]
        total_returned_rejected += ret["rejected_geometry"]

    # A family with an explicit zero-generated / zero-returned audit row is not
    # an omission. The complete generation ledger, not candidate-row presence,
    # determines whether every required family was considered for this run.
    audited_zero_return_families = {
        family for family, audit in audit_by_family.items()
        if family in expected and int(audit.get("generated", -1)) == 0 and int(audit.get("returned", -1)) == 0
    }
    missing_returned_without_zero_audit = sorted(set(returned_summary["missing_families"]) - audited_zero_return_families)
    if missing_returned_without_zero_audit:
        issues.append(_issue("RETURNED_CANDIDATE_REGISTRY_MISSING_FAMILIES", ",".join(missing_returned_without_zero_audit)))
    all_counts_reconcile = (
        total_generated == total_returned + total_excluded and
        total_generated == total_raw_supported + total_raw_underdetermined + total_raw_rejected and
        total_excluded == (total_raw_supported - total_returned_supported) +
                          (total_raw_underdetermined - total_returned_underdetermined) +
                          (total_raw_rejected - total_returned_rejected)
    )
    if not all_counts_reconcile:
        issues.append(_issue("GLOBAL_GENERATION_AND_CAP_EXCLUSION_COUNTS_DO_NOT_RECONCILE"))
    if total_returned != returned_summary["returned"]:
        issues.append(_issue("GLOBAL_RETURNED_COUNT_DOES_NOT_MATCH_REGISTRY"))
    return {
        "gate": "PASS" if (not issues and all(v.get("gate") == "PASS" for v in all_family_details.values())) else "BLOCKED",
        "expected_family_count": len(expected),
        "missing_generation_audits": missing_audits,
        "unexpected_generation_audits": unexpected_audits,
        "totals": {
            "generated": total_generated, "returned": total_returned, "excluded_by_cap": total_excluded,
            "raw_generated_status": {"supported": total_raw_supported, "underdetermined": total_raw_underdetermined, "geometry_rejected": total_raw_rejected},
            "returned_status": {"supported": total_returned_supported, "underdetermined": total_returned_underdetermined, "geometry_rejected": total_returned_rejected},
        },
        "family_details": all_family_details,
        "issues": issues,
        "note": "Raw generation statuses include cap-excluded hypotheses; returned status counts are recalculated from the returned registry. Do not mix these denominators.",
    }


def candidate_family_counts_fingerprint(registry_audit: Mapping[str, Any]) -> str:
    """Hash the canonical per-family generation/cap/status ledger for render parity."""
    stable = {
        "expected_family_count": registry_audit.get("expected_family_count"),
        "totals": registry_audit.get("totals"),
        "family_details": registry_audit.get("family_details"),
    }
    canonical_json = json.dumps(stable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(canonical_json.encode("utf-8")).hexdigest()

def shortlist_candidates(rows: Sequence[Mapping[str, Any]], *, minimum_weight_percent: float = 7.0,
                         fallback_count: int = 3) -> dict[str, Any]:
    """Match documented shortlist behavior while retaining complete audit data elsewhere."""
    def rejected(row: Mapping[str, Any]) -> bool:
        return str(row.get("status", "")).upper() in {"REJECTED", "REJECTED_GEOMETRY", "GEOMETRY_REJECTED"}
    eligible = [r for r in rows if not rejected(r)]
    qualifying = [r for r in eligible if float(r.get("relative_weight_percent", 0.0)) > minimum_weight_percent]
    if qualifying:
        selected, mode = qualifying, "NON_REJECTED_ABOVE_THRESHOLD"
    elif eligible:
        selected, mode = sorted(eligible, key=lambda r: float(r.get("relative_weight_percent", 0.0)), reverse=True)[:fallback_count], "TOP_NON_REJECTED_FALLBACK"
    else:
        selected, mode = sorted(rows, key=lambda r: float(r.get("relative_weight_percent", 0.0)), reverse=True)[:fallback_count], "AUDIT_ONLY_ALL_REJECTED"
    return {"mode": mode, "threshold_percent": minimum_weight_percent,
            "selected_ids": [r.get("candidate_id") for r in selected],
            "selected_count": len(selected), "audit_candidate_count": len(rows),
            "rejected_candidates_hidden_from_shortlist": sum(1 for r in rows if rejected(r)),
            "note": "Shortlisting never deletes candidates from the full audit registry."}



def _canonical_decimal(value: Any, *, field: str, allow_none: bool = False) -> str | None:
    if value is None and allow_none:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be a finite decimal") from None
    if not number.is_finite():
        raise ValueError(f"{field} must be a finite decimal")
    # Fixed-point, no exponent, no insignificant trailing zeros. Do not round here.
    text = format(number.normalize(), "f")
    return "0" if text in {"-0", ""} else text


def _canonical_utc(value: Any, *, field: str, allow_none: bool = False) -> str | None:
    if value is None and allow_none:
        return None
    try:
        dt = parse_timestamp(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field}: {exc}") from None
    utc = dt.astimezone(timezone.utc)
    if utc.microsecond:
        return utc.isoformat().replace("+00:00", "Z")
    return utc.isoformat(timespec="seconds").replace("+00:00", "Z")


def normalize_render_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize renderer rows once so Markdown and Pine hash the same canonical records.

    Rows are sorted by stable forecast identity, not by presentation ranking. Target,
    invalidation, and ETA withheld states are explicit values in the normalized payload.
    """
    normalized: list[dict[str, Any]] = []
    identities: set[tuple[str, str, str]] = set()
    for ix, row in enumerate(rows):
        for field in ("forecast_id", "source_timeframe", "scenario_intent", "integrity_gate"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"render row {ix} missing required field {field}")
        identity = (row["forecast_id"], row["source_timeframe"], row["scenario_intent"])
        if identity in identities:
            raise ValueError(f"duplicate forecast render identity: {identity}")
        identities.add(identity)

        for flag in ("target_withheld", "eta_withheld", "invalidation_withheld"):
            if not isinstance(row.get(flag), bool):
                raise ValueError(f"render row {ix} requires explicit boolean {flag}")
        target_withheld = row["target_withheld"]
        eta_withheld = row["eta_withheld"]
        invalidation_withheld = row["invalidation_withheld"]
        if row["integrity_gate"].upper() != "PASS" and (not target_withheld or not eta_withheld):
            raise ValueError("non-PASS integrity rows must withhold both target and ETA")

        target_low = _canonical_decimal(row.get("target_low"), field="target_low", allow_none=target_withheld)
        target_high = _canonical_decimal(row.get("target_high"), field="target_high", allow_none=target_withheld)
        if target_withheld:
            if row.get("target_low") is not None or row.get("target_high") is not None:
                raise ValueError("withheld target rows must not retain target price values")
        elif target_low is None or target_high is None or Decimal(target_low) > Decimal(target_high):
            raise ValueError("visible target must have ordered finite low/high values")

        invalid_low = _canonical_decimal(row.get("invalidation_low"), field="invalidation_low", allow_none=invalidation_withheld)
        invalid_high = _canonical_decimal(row.get("invalidation_high"), field="invalidation_high", allow_none=invalidation_withheld)
        if invalidation_withheld:
            if row.get("invalidation_low") is not None or row.get("invalidation_high") is not None:
                raise ValueError("withheld invalidation rows must not retain invalidation price values")
        elif invalid_low is None or invalid_high is None or Decimal(invalid_low) > Decimal(invalid_high):
            raise ValueError("visible invalidation must have ordered finite low/high values")

        start = _canonical_utc(row.get("forecast_start"), field="forecast_start", allow_none=eta_withheld)
        end = _canonical_utc(row.get("forecast_end"), field="forecast_end", allow_none=eta_withheld)
        if eta_withheld:
            if row.get("forecast_start") is not None or row.get("forecast_end") is not None:
                raise ValueError("withheld ETA rows must not retain ETA values")
        elif start is None or end is None or parse_timestamp(start) > parse_timestamp(end):
            raise ValueError("visible ETA must have ordered timezone-aware start/end")

        anchor_price = _canonical_decimal(row.get("anchor_price"), field="anchor_price", allow_none=True)
        anchor_time = _canonical_utc(row.get("anchor_time"), field="anchor_time", allow_none=True)
        normalized.append({
            "forecast_id": row["forecast_id"],
            "source_timeframe": row["source_timeframe"],
            "scenario_intent": row["scenario_intent"],
            "current_leg_direction": str(row.get("current_leg_direction", "UNRESOLVED")).upper(),
            "forecast_direction": str(row.get("forecast_direction", "UNRESOLVED")).upper(),
            "anchor_source_record_id": row.get("anchor_source_record_id"),
            "anchor_price": anchor_price,
            "anchor_time": anchor_time,
            "target_low": target_low, "target_high": target_high, "target_withheld": target_withheld,
            "invalidation_low": invalid_low, "invalidation_high": invalid_high,
            "invalidation_withheld": invalidation_withheld,
            "forecast_start": start, "forecast_end": end, "eta_withheld": eta_withheld,
            "integrity_gate": row["integrity_gate"].upper(),
            "withheld_annotation": row.get("withheld_annotation") if (target_withheld or eta_withheld) else None,
        })
    normalized.sort(key=lambda r: (r["forecast_id"], r["source_timeframe"], r["scenario_intent"]))
    return normalized


def render_rows_fingerprint(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return canonical normalized rows, digest, row count, and withheld annotation count."""
    normalized = normalize_render_rows(rows)
    canonical_json = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = sha256(canonical_json.encode("utf-8")).hexdigest()
    withheld_count = sum(1 for row in normalized if row["target_withheld"] or row["eta_withheld"] or row["invalidation_withheld"])
    return {
        "rows": normalized,
        "forecast_rows_sha256": digest,
        "forecast_count": len(normalized),
        "withheld_annotation_count": withheld_count,
        "canonicalization": "UTF8_JSON_SORTED_KEYS_COMPACT_DECIMAL_STRINGS_UTC_TIMESTAMPS_STABLE_ID_SORT",
    }


def build_render_parity_evidence(report_rows: Sequence[Mapping[str, Any]],
                                pine_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute both artifact fingerprints from the runtime's normalized renderer rows."""
    report_fp = render_rows_fingerprint(report_rows)
    pine_fp = render_rows_fingerprint(pine_rows)
    return {
        "report": {k: report_fp[k] for k in ("forecast_rows_sha256", "forecast_count", "withheld_annotation_count")},
        "pine": {k: pine_fp[k] for k in ("forecast_rows_sha256", "forecast_count", "withheld_annotation_count")},
        "rows_match": report_fp["forecast_rows_sha256"] == pine_fp["forecast_rows_sha256"],
        "counts_match": report_fp["forecast_count"] == pine_fp["forecast_count"],
        "withheld_counts_match": report_fp["withheld_annotation_count"] == pine_fp["withheld_annotation_count"],
        "gate": "PASS" if (
            report_fp["forecast_rows_sha256"] == pine_fp["forecast_rows_sha256"]
            and report_fp["forecast_count"] == pine_fp["forecast_count"]
            and report_fp["withheld_annotation_count"] == pine_fp["withheld_annotation_count"]
        ) else "BLOCKED",
    }

def verify_render_parity(*, build_id: str, payload_sha256: str, report_text: str,
                         pine_text: str, report_forecast_rows_sha256: str | None = None,
                         pine_forecast_rows_sha256: str | None = None,
                         report_forecast_count: int | None = None,
                         pine_forecast_count: int | None = None,
                         report_withheld_count: int | None = None,
                         pine_withheld_count: int | None = None,
                         report_candidate_family_counts_sha256: str | None = None,
                         pine_candidate_family_counts_sha256: str | None = None) -> dict[str, Any]:
    """Verify artifact identity AND row/withheld-label parity; identity alone is insufficient."""
    issues: list[dict[str, Any]] = []
    if not SHA256_RE.fullmatch(payload_sha256.lower() if isinstance(payload_sha256, str) else ""):
        issues.append(_issue("CANONICAL_PAYLOAD_SHA256_INVALID"))
    if payload_sha256 and payload_sha256.lower() not in report_text.lower():
        issues.append(_issue("REPORT_MISSING_CURRENT_PAYLOAD_SHA256"))
    pine_build_marker = f"NEOWAVE_BUILD_ID: {build_id}"
    pine_hash_marker = f"NEOWAVE_MINOR_CANDIDATE_PAYLOAD_SHA256: {payload_sha256}"
    if pine_build_marker not in pine_text:
        issues.append(_issue("PINE_BUILD_ID_MISSING_OR_MISMATCHED"))
    if pine_hash_marker not in pine_text:
        issues.append(_issue("PINE_MISSING_CURRENT_MINOR_CANDIDATE_PAYLOAD_SHA256"))

    digest_values = (report_forecast_rows_sha256, pine_forecast_rows_sha256)
    if not all(isinstance(v, str) and SHA256_RE.fullmatch(v.lower()) for v in digest_values):
        issues.append(_issue("FORECAST_ROW_PARITY_DIGESTS_MISSING_OR_INVALID"))
    elif report_forecast_rows_sha256.lower() != pine_forecast_rows_sha256.lower():
        issues.append(_issue("FORECAST_ROW_DIGEST_MISMATCH"))
    if report_forecast_count is None or pine_forecast_count is None:
        issues.append(_issue("FORECAST_ROW_COUNTS_MISSING"))
    elif report_forecast_count != pine_forecast_count:
        issues.append(_issue("FORECAST_ROW_COUNT_MISMATCH", report=report_forecast_count, pine=pine_forecast_count))
    if report_withheld_count is None or pine_withheld_count is None:
        issues.append(_issue("WITHHELD_ANNOTATION_COUNTS_MISSING"))
    elif report_withheld_count != pine_withheld_count:
        issues.append(_issue("WITHHELD_ANNOTATION_COUNT_MISMATCH", report=report_withheld_count, pine=pine_withheld_count))
    family_hashes = (report_candidate_family_counts_sha256, pine_candidate_family_counts_sha256)
    if not all(isinstance(v, str) and SHA256_RE.fullmatch(v.lower()) for v in family_hashes):
        issues.append(_issue("CANDIDATE_FAMILY_COUNT_DIGESTS_MISSING_OR_INVALID"))
    elif report_candidate_family_counts_sha256.lower() != pine_candidate_family_counts_sha256.lower():
        issues.append(_issue("CANDIDATE_FAMILY_COUNT_DIGEST_MISMATCH"))
    return {
        "build_id": build_id,
        "gate": "PASS" if not issues else "BLOCKED",
        "parity_issues": issues,
        "parity_contract": [
            "same immutable payload SHA-256", "same build ID", "same normalized forecast-row SHA-256",
            "same forecast row count", "same withheld-target/ETA annotation count",
            "same normalized candidate-family/status/cap-exclusion ledger SHA-256",
        ],
        "note": "The report and Pine files can legitimately have different file hashes; parity is based on payload and normalized rendered rows.",
    }


def write_json(path: str | Path, data: Any) -> None:
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
