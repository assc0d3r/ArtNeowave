#!/usr/bin/env python3
"""NEOWAVE V4.17-M3-DNA-GOSPEL — L17-L20 completion layers.

These layers sit after L16 and before the sole final certification gate.
They never set ``certifying=True`` and never fabricate missing evidence.

L17 Missing Waves
L18 Emulation
L19 Expansion of Possibilities / Reverse Logic
L20 Localized Progress Label Changes

The module is deliberately dependency-light so it can be imported by the
full certifier without circular imports. Pattern/class values are represented
by their enum-compatible strings at this boundary.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from math import isfinite
from typing import Any, List, Optional, Sequence, Tuple
from pathlib import Path
import sys

_M3_ROOT = Path(__file__).resolve().parents[1]
if str(_M3_ROOT) not in sys.path:
    sys.path.insert(0, str(_M3_ROOT))
from neowave_ch12_missing_wave_evidence_input_contract_v1 import (  # noqa: E402
    validate_missing_wave_evidence_input,
)
from neowave_skill_classify import NeelyClassifySkill  # noqa: E402
from neowave_ch12_missing_wave_policy import (  # noqa: E402
    POLICY_VERSION as CH12_MW_POLICY_VERSION,
    PATTERN_MINIMUMS as _PATTERN_MINIMUMS,
    evaluate_missing_wave_count,
    minimum_for as _shared_minimum_for,
    normalize_point_count as _normalize_point_count,
    likely_hidden_correction as _likely_hidden_correction,
)

ENGINE_VERSION = "NEOWAVE-COMPLETION-LAYERS-L17-L20-1.3"


@dataclass
class MissingWaveReport:
    pattern_expected: str
    minimum_data_points: Optional[int]
    observed_data_points: int
    missing: bool
    severity: str  # NONE | TIGHT | MISSING | UNDETERMINED
    notes: List[str] = field(default_factory=list)
    policy_version: str = CH12_MW_POLICY_VERSION
    state: str = "UNTESTABLE"
    possibility_open: Optional[bool] = None
    evidence_status: str = "UNTESTABLE"
    evidence_contract_sha256: Optional[str] = None
    evidence_errors: List[str] = field(default_factory=list)


class MissingWaveDetector:
    """L17 adapter over the canonical Chapter 12 Missing Waves policy."""

    MINIMUMS = dict(_PATTERN_MINIMUMS)

    @classmethod
    def minimum_for(cls, pattern: Any) -> Optional[int]:
        return _shared_minimum_for(pattern)

    @staticmethod
    def _contiguous_source_point_count(segments: Sequence[Any]) -> Optional[int]:
        """Count inclusive source-point indices without fabricating gap points."""
        intervals = []
        for segment in segments:
            start = _normalize_point_count(getattr(segment, "start_idx", None))
            end = _normalize_point_count(getattr(segment, "end_idx", None))
            if start is None or end is None or end < start:
                return None
            intervals.append((start, end))
        if not intervals:
            return None
        intervals.sort()
        merged = []
        lo, hi = intervals[0]
        for start, end in intervals[1:]:
            if start > hi + 1:
                return None
            if end > hi:
                hi = end
        # All intervals are connected (overlap or touch by adjacent indices).
        return hi - lo + 1

    @staticmethod
    def detect(segments: Sequence[Any], expected_pattern: Any, *,
               evidence_input: Any = None, trust_roots: Any = None,
               expected_source_series_sha256: Any = None,
               source_times: Optional[Sequence[Any]] = None,
               expected_candidate_id: Any = None,
               expected_identity_sha256: Any = None) -> MissingWaveReport:
        pattern_value = getattr(expected_pattern, "value", str(expected_pattern))
        min_pts = _shared_minimum_for(expected_pattern)
        observed_span_count = MissingWaveDetector._contiguous_source_point_count(segments) if segments else None
        if observed_span_count is None:
            return MissingWaveReport(
                pattern_expected=pattern_value, minimum_data_points=min_pts,
                observed_data_points=0, missing=False, severity="UNDETERMINED",
                notes=["Completed segments do not establish a contiguous, exact source-point span."],
                state="UNTESTABLE", possibility_open=None, evidence_status="UNTESTABLE")

        starts = [_normalize_point_count(getattr(x, "start_idx", None)) for x in segments]
        ends = [_normalize_point_count(getattr(x, "end_idx", None)) for x in segments]
        if any(x is None for x in starts + ends):
            span = None
        else:
            lo, hi = min(starts), max(ends)
            def _stamp(index):
                if source_times is None or not (0 <= index < len(source_times)):
                    return None
                try:
                    import pandas as pd
                    ts = pd.Timestamp(source_times[index])
                    if ts.tzinfo is None:
                        return None
                    return ts.tz_convert("UTC").isoformat(timespec="microseconds").replace("+00:00", "Z")
                except Exception:
                    return None
            first_stamp, last_stamp = _stamp(lo), _stamp(hi)
            span = ({"start_bar_index": lo, "end_bar_index": hi,
                     "first_timestamp_utc": first_stamp, "last_timestamp_utc": last_stamp}
                    if first_stamp and last_stamp else None)

        if (not isinstance(expected_candidate_id, str) or not expected_candidate_id.strip()
                or not isinstance(expected_identity_sha256, str)
                or len(expected_identity_sha256) != 64
                or any(ch not in "0123456789abcdef" for ch in expected_identity_sha256.lower())):
            return MissingWaveReport(
                pattern_expected=pattern_value, minimum_data_points=min_pts,
                observed_data_points=0, missing=False, severity="UNDETERMINED",
                notes=["L17 requires an exact candidate ID and CH3-CH4-CH5 composite identity digest."],
                state="UNTESTABLE", possibility_open=None, evidence_status="UNTESTABLE",
                evidence_errors=["CH12_MW_L17_CANDIDATE_IDENTITY_BINDING_MISSING"])

        auth = validate_missing_wave_evidence_input(
            evidence_input, # legacy trust_roots argument is intentionally ignored by the contract module.
            expected_candidate_id=expected_candidate_id,
            expected_identity_sha256=expected_identity_sha256,
            expected_pattern=pattern_value,
            expected_source_series_sha256=expected_source_series_sha256,
            expected_source_span=span,
        )
        evidence_status = str(auth.get("status") or "UNTESTABLE").upper()
        if evidence_status != "EVIDENCE_VERIFIED":
            return MissingWaveReport(
                pattern_expected=pattern_value, minimum_data_points=min_pts,
                observed_data_points=0, missing=False, severity="UNDETERMINED",
                notes=["L17 cannot use segment counts without an authenticated CH12-MW evidence contract.",
                       *list(auth.get("errors") or []), *list(auth.get("missing") or [])],
                state="UNTESTABLE", possibility_open=None, evidence_status=evidence_status,
                evidence_contract_sha256=auth.get("contract_sha256"),
                evidence_errors=list(auth.get("errors") or []) + list(auth.get("missing") or []))

        measured = auth.get("measured_evidence") or {}
        observed = measured.get("observed_data_points")
        # Segment indexes are used only as an identity/span cross-check above.
        # The policy count is always the recomputed sealed OHLC span count.
        if isinstance(observed, bool) or not isinstance(observed, int) or observed != observed_span_count:
            return MissingWaveReport(
                pattern_expected=pattern_value, minimum_data_points=min_pts,
                observed_data_points=0, missing=False, severity="UNDETERMINED",
                notes=["Authenticated OHLC count and certifier segment span disagree."],
                state="UNTESTABLE", possibility_open=None, evidence_status="FAILED_VALIDATION",
                evidence_contract_sha256=auth.get("contract_sha256"),
                evidence_errors=["CH12_MW_L17_SEGMENT_COUNT_MISMATCH"])

        decision = evaluate_missing_wave_count(measured.get("pattern_key"), observed)
        if decision.state == "MISSING_WAVE_STRONGLY_INDICATED_IF_LABELS_VALID":
            severity, missing_flag = "MISSING", True
        elif decision.state == "MISSING_WAVE_POSSIBLE_DECREASING_WITH_ADDITIONAL_POINTS":
            severity, missing_flag = "TIGHT", False
        elif decision.state in {"REJECTED_TOO_FEW_POINTS", "REJECTED_TOO_MANY_POINTS"}:
            severity, missing_flag = "NONE", False
        else:
            severity, missing_flag = "UNDETERMINED", False
        return MissingWaveReport(
            pattern_expected=pattern_value, minimum_data_points=decision.minimum_data_points,
            observed_data_points=observed, missing=missing_flag, severity=severity,
            notes=[decision.reason, "COUNT_DERIVED_FROM_AUTHENTICATED_CH9_OHLC_AND_SELECTED_PIVOT_SPAN"],
            policy_version=decision.policy_version, state=decision.state,
            possibility_open=decision.possibility_open, evidence_status="EVIDENCE_VERIFIED",
            evidence_contract_sha256=auth.get("contract_sha256"), evidence_errors=[])

    @staticmethod
    def where_possible_missing_wave(expected_pattern: Any, extension: Any = None) -> List[str]:
        hidden = _likely_hidden_correction(expected_pattern, extension)
        return [hidden.lower().replace("_", "-")] if hidden else []

    @staticmethod
    def apply_double_flat_emulation_fix(segments: Sequence[Any]) -> Optional[Tuple[int, int]]:
        if len(segments) != 5:
            return None
        middle = segments[2]
        middle_len = float(getattr(middle, "price_range"))
        if middle_len > float(getattr(segments[1], "price_range")) and middle_len > float(getattr(segments[3], "price_range")):
            return int(middle.start_idx), int(middle.end_idx)
        return None


@dataclass
class EmulationReport:
    suspected: bool
    apparent_pattern: str
    actual_pattern: Optional[str]
    rule_broken: Optional[str]
    confidence: str  # NONE | WEAK | STRONG | DEFINITE; current layer emits NONE only
    notes: List[str] = field(default_factory=list)
    evidence_status: str = "UNTESTABLE"
    measurement_authority: str = "NONE"


class EmulationDetector:
    """Compatibility facade; source-complete Emulation lives in CH12-ST.

    L18 receives segment/classification objects, not a revalidated CH9/CH6
    envelope, CH4 identity and recursive CH7 proof tree. It therefore cannot
    emit a source-supported Emulation finding. Legacy price-ratio and channel
    residual heuristics are deliberately retired rather than passed downstream.
    """

    @staticmethod
    def detect(segments: Sequence[Any], classification: Any, proposed_pattern: Any) -> EmulationReport:
        apparent = getattr(proposed_pattern, "value", str(proposed_pattern))
        return EmulationReport(
            suspected=False,
            apparent_pattern=str(apparent),
            actual_pattern=None,
            rule_broken=None,
            confidence="NONE",
            notes=[
                "UNTESTABLE: L18 has no authenticated CH9/CH6 market-data contract.",
                "Source-complete six-case Emulation is evaluated only by CH12-ST with sealed CH4 identity and CH7 recursive evidence.",
                "Legacy ratio, feature-boolean and channel-residual heuristics are disabled.",
            ],
            evidence_status="UNTESTABLE",
            measurement_authority="NONE",
        )


@dataclass
class PossibilityCandidate:
    pattern: str
    wave_class: str
    segments: List[Any]
    weight: Optional[float] = None
    supporting: List[str] = field(default_factory=list)
    contradicting: List[str] = field(default_factory=list)
    blocked: bool = False


@dataclass
class PossibilityExpansionReport:
    candidates: List[PossibilityCandidate]
    ambiguity_severity: str  # UNTESTABLE until a sealed complete same-series candidate pool exists
    reverse_logic_note: str
    collapse_trigger: Optional[str]
    evidence_status: str = "UNTESTABLE"
    interpretation_pool_sha256: Optional[str] = None
    source_center_positions: List[str] = field(default_factory=lambda: [
        "WAVE_B_OF_WAVE_B", "WAVE_3_OF_WAVE_3", "WAVE_X_OF_NONSTANDARD_COMPLEX_CORRECTION"
    ])
    single_interpretation_claim_permitted: bool = False
    turn_confirmation_permitted: bool = False


class PossibilityExpander:
    """No heuristic alternative generation or uncalibrated candidate weights.

    Reverse Logic is delegated to CH12-ST's evidence-bound batch evaluator.
    L19 lacks a sealed same-series candidate-universe manifest and cannot infer
    whether the supplied candidate list is complete, collapse through time, or
    confirm a market turn from one cutoff. Preserve the API but return a visible
    UNTESTABLE state instead of fabricating candidates or weights.
    """

    @staticmethod
    def expand(segments: Sequence[Any], classification: Any, proposed_pattern: Any,
               emulation: Optional[EmulationReport] = None) -> PossibilityExpansionReport:
        return PossibilityExpansionReport(
            candidates=[],
            ambiguity_severity="UNTESTABLE",
            reverse_logic_note=(
                "UNTESTABLE: L19 lacks an authenticated same-series CH9 candidate-pool manifest. "
                "Do not infer uniqueness, temporal collapse or a market turn from a single candidate/cutoff. "
                "CH12-ST computes B-of-B, 3-of-3 and X-of-nonstandard-complex center positions."
            ),
            collapse_trigger=None,
            evidence_status="UNTESTABLE",
            interpretation_pool_sha256=None,
            single_interpretation_claim_permitted=False,
            turn_confirmation_permitted=False,
        )


@dataclass
class ProgressLabelPatch:
    segment_index: int
    old_label: str
    new_label: str
    reason: str
    structural_preserved: bool
    audit_ok: bool
    evidence_status: str = "UNTESTABLE"
    reevaluation_status: str = "UNTESTABLE"
    reevaluated_rule_ids: List[str] = field(default_factory=list)
    rejection_reasons: List[str] = field(default_factory=list)


class ProgressLabelPatcher:
    """L20 localized relabel gate with mandatory authenticated Essential Rule replay.

    This boundary does not authorize a label change from a string trigger or an
    empty prior-failure list. Only a validated CH12-LPLC evidence envelope plus
    a complete deterministic replay of every prior Chapter-5 impulse Essential
    Rule can approve the currently implemented 5 -> 1 wave-5 expansion case.
    """

    ALLOWED_RELABELS = {
        ("3", "1"), ("1", "3"),
        ("5", "1"), ("1", "5"),
        ("3", "5"), ("5", "3"),
        ("2", "4"), ("4", "2"),
        ("a", "c"), ("c", "a"),
        ("b", "c"), ("c", "b"),
        ("d", "e"), ("e", "d"),
    }
    IMPULSE_ESSENTIAL_RULE_IDS = (
        "E1_five_segments",
        "E2_three_thrusts_same_direction",
        "E2_countertrend_directions",
        "E3_wave2_does_not_retrace_100pct_wave1",
        "E4_wave3_longer_than_wave2",
        "E5_wave4_does_not_retrace_100pct_wave3",
        "E6_wave5_min_size",
        "E7_wave3_not_shortest",
    )

    @classmethod
    def patch_proposed(cls, candidate: Any, proposed_changes: Sequence[Tuple[int, str, str]], trigger: str = "") -> List[ProgressLabelPatch]:
        patches: List[ProgressLabelPatch] = []
        structure = str(getattr(candidate, "structure_label", "?"))
        labels = list(getattr(candidate, "progress_labels", []))
        for raw in proposed_changes:
            try:
                if not isinstance(raw, (list, tuple)) or len(raw) != 3:
                    raise ValueError("PATCH_ROW_MUST_HAVE_INDEX_OLD_NEW")
                idx_raw, old_raw, new_raw = raw
                if isinstance(idx_raw, bool):
                    raise ValueError("PATCH_INDEX_INVALID")
                idx = int(idx_raw)
                old, new_label = str(old_raw), str(new_raw)
                current = labels[idx] if 0 <= idx < len(labels) else None
                structural_ok = (
                    (structure == "5" and new_label in {"1", "2", "3", "4", "5"}) or
                    (structure == "3" and new_label in {"a", "b", "c", "d", "e", "x"})
                )
                reasons = []
                if current != old:
                    reasons.append("CURRENT_LABEL_DOES_NOT_MATCH_PROPOSAL")
                if (old, new_label) not in cls.ALLOWED_RELABELS:
                    reasons.append("RELABEL_PAIR_NOT_IN_CLOSED_ALLOWLIST")
                if not structural_ok:
                    reasons.append("BASE_STRUCTURE_NOT_PRESERVED")
                # Deliberately false until evidence authentication and Essential
                # Rule replay complete. A caller trigger string has no authority.
                patches.append(ProgressLabelPatch(
                    segment_index=idx, old_label=old, new_label=new_label,
                    reason="AUTHENTICATED_CH12_TRIGGER_REQUIRED",
                    structural_preserved=bool(structural_ok), audit_ok=False,
                    evidence_status="UNTESTABLE", reevaluation_status="NOT_RUN",
                    rejection_reasons=reasons,
                ))
            except Exception as exc:
                patches.append(ProgressLabelPatch(
                    segment_index=-1, old_label="", new_label="",
                    reason="MALFORMED_PATCH_ROW", structural_preserved=False,
                    audit_ok=False, evidence_status="FAILED_VALIDATION",
                    reevaluation_status="NOT_RUN",
                    rejection_reasons=[f"MALFORMED_PATCH_ROW:{type(exc).__name__}"],
                ))
        return patches

    @classmethod
    def replay_all_previously_certified_essential_rules(cls, candidate: Any, patched_candidate: Any) -> dict[str, Any]:
        """Recompute the complete applicable E1-E7 rule ledger after relabel.

        The current full-certifier's Essential Rule vocabulary is the seven
        source rules, with E2 represented by its two separately testable clauses.
        Corrective three-segment family rules are not emitted by this classifier;
        they remain UNTESTABLE here rather than receiving a fabricated replay.
        """
        expected = set(cls.IMPULSE_ESSENTIAL_RULE_IDS)
        before_cls = getattr(candidate, "classification", None)
        before_passed = list(getattr(before_cls, "essential_rules_passed", []) or []) if before_cls else []
        before_failed = list(getattr(before_cls, "essential_rules_failed", []) or []) if before_cls else []
        before_all = before_passed + before_failed
        if (str(getattr(candidate, "structure_label", "")) != "5"
                or int(getattr(candidate, "segment_count", 0) or 0) != 5
                or len(getattr(candidate, "segments", []) or []) != 5
                or getattr(getattr(before_cls, "wave_class", None), "value", None) != "IMPULSIVE"):
            return {"status": "UNTESTABLE", "reason": "NO_COMPLETE_SUPPORTED_IMPULSE_ESSENTIAL_RULE_LEDGER",
                    "previously_passed": before_passed, "previously_failed": before_failed,
                    "replayed_rule_ids": [], "rule_results": []}
        if len(before_all) != len(set(before_all)):
            return {"status": "FAILED_VALIDATION", "reason": "DUPLICATE_PRE_RELABELLING_ESSENTIAL_RULE_IDS",
                    "previously_passed": before_passed, "previously_failed": before_failed,
                    "replayed_rule_ids": [], "rule_results": []}
        if set(before_all) != expected:
            return {"status": "UNTESTABLE", "reason": "PRE_RELABELLING_ESSENTIAL_RULE_LEDGER_INCOMPLETE_OR_UNKNOWN",
                    "previously_passed": before_passed, "previously_failed": before_failed,
                    "expected_rule_ids": list(cls.IMPULSE_ESSENTIAL_RULE_IDS),
                    "observed_rule_ids": before_all, "replayed_rule_ids": [], "rule_results": []}
        if before_failed or set(before_passed) != expected:
            return {"status": "FAILED_VALIDATION", "reason": "BASE_CANDIDATE_DID_NOT_HAVE_ALL_ESSENTIAL_RULES_PASSED",
                    "previously_passed": before_passed, "previously_failed": before_failed,
                    "replayed_rule_ids": [], "rule_results": []}

        try:
            replay = NeelyClassifySkill([s.to_classifier() for s in patched_candidate.segments]).classify()
        except Exception as exc:
            return {"status": "UNTESTABLE", "reason": f"ESSENTIAL_RULE_REPLAY_EXECUTION_ERROR:{type(exc).__name__}",
                    "previously_passed": before_passed, "previously_failed": before_failed,
                    "replayed_rule_ids": [], "rule_results": []}
        replay_passed = list(replay.essential_rules_passed or [])
        replay_failed = list(replay.essential_rules_failed or [])
        replay_all = replay_passed + replay_failed
        rows = []
        for rule_id in cls.IMPULSE_ESSENTIAL_RULE_IDS:
            before = "PASS" if rule_id in before_passed else "FAIL" if rule_id in before_failed else "MISSING"
            after = "PASS" if rule_id in replay_passed else "FAIL" if rule_id in replay_failed else "MISSING"
            rows.append({"rule_id": rule_id, "source_locator": "CH5-IMPULSE-ESSENTIAL-RULES",
                         "source_printed_page": "5-2", "source_physical_pdf_page": 185,
                         "before_relabel": before, "after_relabel": after,
                         "preserved": before == "PASS" and after == "PASS"})
        if len(replay_all) != len(set(replay_all)) or set(replay_all) != expected:
            status, reason = "FAILED_VALIDATION", "POST_RELABELLING_RULE_LEDGER_INCOMPLETE_OR_DUPLICATE"
        elif replay_failed or set(replay_passed) != expected or replay.wave_class.value != "IMPULSIVE":
            status, reason = "FAILED_VALIDATION", "ONE_OR_MORE_PREVIOUSLY_PASSED_ESSENTIAL_RULES_NO_LONGER_PASS"
        else:
            status, reason = "PASS", "ALL_PREVIOUSLY_PASSED_ESSENTIAL_RULES_RECOMPUTED_AND_REMAIN_PASS"
        return {"status": status, "reason": reason,
                "previously_passed": before_passed, "previously_failed": before_failed,
                "replayed_rule_ids": list(cls.IMPULSE_ESSENTIAL_RULE_IDS),
                "replay_passed": replay_passed, "replay_failed": replay_failed,
                "rule_results": rows, "replay_wave_class": replay.wave_class.value,
                "replay_engine": replay.engine}

    @classmethod
    def authorize_after_authenticated_replay(cls, candidate: Any, patches: Sequence[ProgressLabelPatch],
                                             evidence_validation: Mapping[str, Any]) -> tuple[Any, List[ProgressLabelPatch], dict[str, Any]]:
        """Approve only when signed trigger evidence and the complete rule replay pass."""
        base_ok = bool(patches) and all(p.structural_preserved and not p.rejection_reasons for p in patches)
        provisional = [deepcopy(p) for p in patches]
        for p in provisional:
            p.audit_ok = True
        patched = cls.apply_to_candidate(candidate, provisional)
        evidence_status = str(evidence_validation.get("status") or "UNTESTABLE").upper()
        if evidence_status != "EVIDENCE_VERIFIED" or not base_ok:
            out = deepcopy(candidate)
            reason = "AUTHENTICATED_TRIGGER_EVIDENCE_NOT_VERIFIED" if evidence_status != "EVIDENCE_VERIFIED" else "PATCH_STRUCTURE_OR_LABEL_CHECK_FAILED"
            report = {"status": "UNTESTABLE" if evidence_status == "UNTESTABLE" else "FAILED_VALIDATION",
                      "reason": reason, "evidence_status": evidence_status,
                      "evidence_errors": list(evidence_validation.get("errors") or []),
                      "evidence_missing": list(evidence_validation.get("missing") or []),
                      "replayed_rule_ids": [], "rule_results": [],
                      "final_lock_permitted": False, "certification_authority": "NONE"}
            final_patches = []
            for p in patches:
                q = deepcopy(p)
                q.evidence_status = evidence_status
                q.reevaluation_status = "NOT_RUN"
                q.audit_ok = False
                q.rejection_reasons = list(q.rejection_reasons) + [reason]
                final_patches.append(q)
            return out, final_patches, report

        replay = cls.replay_all_previously_certified_essential_rules(candidate, patched)
        authorized = replay.get("status") == "PASS"
        trigger = evidence_validation.get("trigger_validation") or {}
        report = {
            "status": "PASS" if authorized else replay.get("status", "UNTESTABLE"),
            "reason": replay.get("reason"),
            "evidence_status": evidence_status,
            "evidence_contract_sha256": evidence_validation.get("contract_sha256"),
            "trigger_validation": deepcopy(trigger),
            "previously_certified_essential_rule_ids": list(replay.get("previously_passed") or []),
            "replayed_rule_ids": list(replay.get("replayed_rule_ids") or []),
            "rule_results": deepcopy(replay.get("rule_results") or []),
            "replay_passed": list(replay.get("replay_passed") or []),
            "replay_failed": list(replay.get("replay_failed") or []),
            "replay_engine": replay.get("replay_engine"),
            "base_structure_preserved": bool(authorized and getattr(candidate, "structure_label", None) == getattr(patched, "structure_label", None)
                                              and len(candidate.segments) == len(patched.segments)),
            "final_lock_permitted": False, "certification_authority": "NONE",
            "structural_mutation_allowed": False,
        }
        final_patches = []
        for p in patches:
            q = deepcopy(p)
            q.evidence_status = evidence_status
            q.reevaluation_status = str(replay.get("status") or "UNTESTABLE")
            q.reevaluated_rule_ids = list(replay.get("replayed_rule_ids") or [])
            q.audit_ok = bool(authorized and p.structural_preserved and not p.rejection_reasons)
            if authorized and q.audit_ok:
                q.reason = "AUTHENTICATED_TRIGGER_AND_ALL_ESSENTIAL_RULES_REPLAYED"
            elif not authorized:
                q.rejection_reasons = list(q.rejection_reasons) + [str(replay.get("reason") or "ESSENTIAL_RULE_REPLAY_NOT_PASSED")]
            final_patches.append(q)
        if not authorized:
            patched = deepcopy(candidate)
        return patched, final_patches, report

    @staticmethod
    def apply_to_candidate(candidate: Any, patches: Sequence[ProgressLabelPatch]) -> Any:
        out = deepcopy(candidate)
        applied = [p for p in patches if p.audit_ok]
        for p in applied:
            if 0 <= p.segment_index < len(out.progress_labels):
                out.progress_labels[p.segment_index] = p.new_label
            if 0 <= p.segment_index < len(out.segments):
                out.segments[p.segment_index].progress_label = p.new_label
        return out


__all__ = [
    "ENGINE_VERSION",
    "MissingWaveReport", "MissingWaveDetector",
    "EmulationReport", "EmulationDetector",
    "PossibilityCandidate", "PossibilityExpansionReport", "PossibilityExpander",
    "ProgressLabelPatch", "ProgressLabelPatcher",
]
