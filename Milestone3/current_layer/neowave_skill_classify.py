#!/usr/bin/env python3
"""NEOWAVE Skill — Impulse vs Corrective structural classification.

Boundary
--------
This module makes one structural class decision for a completed 3- or 5-segment
wave group: IMPULSIVE or CORRECTIVE. It deliberately does not certify Zigzag,
Flat, Triangle, Progress Labels, channeling, Fibonacci relationships, or later
Chapter-6/8/12 construction logic.

Governance
----------
* RAW / direct completed segments may become IMPULSIVE only when all Essential
  Impulse rules and the Extension Rule pass.
* A documented Extension exception can yield PROVISIONAL Impulsive status, but
  never certifying=True.
* Any Essential Impulse failure routes a 5-segment group to CORRECTIVE by
  default, with exact rejection reasons.
* A 3-segment completed alternating group is classified as CORRECTIVE; its
  corrective subtype is intentionally withheld.
* BLOCKED_EVIDENCE is first-class when input provenance is candidate/synthetic
  or otherwise not eligible for structural certification.
* This module never mutates caller-owned inputs.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from typing import Any, Mapping, Optional, Sequence

ENGINE_VERSION = "NEOWAVE-SKILL-IMPULSE-CORRECTIVE-1.0"
STRUCTURAL_MUTATION_ALLOWED = False
CERTIFICATION_AUTHORITY = "STRUCTURAL_CLASS_ONLY"


class WaveClass(str, Enum):
    IMPULSIVE = "IMPULSIVE"
    CORRECTIVE = "CORRECTIVE"
    INDETERMINATE = "INDETERMINATE"


class Certification(str, Enum):
    CERTIFIED = "CERTIFIED"
    PROVISIONAL = "PROVISIONAL"
    DEFAULT_CORRECTIVE = "DEFAULT_CORRECTIVE"
    INSUFFICIENT = "INSUFFICIENT"
    BLOCKED_EVIDENCE = "BLOCKED_EVIDENCE"


class RejectionReason(str, Enum):
    E1_SEGMENT_COUNT = "E1_segment_count_not_5"
    E2_THRUST_COUNT = "E2_not_3_thrusts_same_direction"
    E2_COUNTERTREND = "E2_countertrend_direction_invalid"
    E3_W2_RETRACES_W1 = "E3_wave2_retraced_100pct_of_wave1"
    E4_W3_NOT_LONGER_W2 = "E4_wave3_not_longer_than_wave2"
    E5_W4_RETRACES_W3 = "E5_wave4_retraced_100pct_of_wave3"
    E6_W5_TOO_SMALL = "E6_wave5_less_than_38.2pct_of_wave4"
    E7_W3_SHORTEST = "E7_wave3_shortest_of_1_3_5"
    EXT_NO_EXTENSION = "EXT_no_wave_reaches_161.8pct_of_next_longest"
    INPUT_NON_ALTERNATING = "INPUT_non_alternating_or_invalid_direction"
    INPUT_DISCONTIGUOUS = "INPUT_segments_not_price_contiguous"
    INPUT_NONFINITE = "INPUT_nonfinite_price_operand"
    INPUT_INCOMPLETE = "INPUT_incomplete_segment"


@dataclass(frozen=True)
class WaveSegment:
    """Observed wave segment adapter used by the classifier.

    The object intentionally accepts optional downstream metadata. The
    classifier uses only what is needed for its bounded structural decision.
    """

    start_idx: int
    end_idx: int
    start_price: float
    end_price: float
    direction: int
    source: str = "DIRECT"
    status: str = "RAW"
    confidence: str = "DETERMINISTIC"
    certifying: bool = False
    retracement_ratio: Optional[float] = None
    subdivision_count: Optional[int] = None
    construction: Optional[str] = None

    @property
    def price_range(self) -> float:
        return abs(float(self.end_price) - float(self.start_price))

    @property
    def time_span(self) -> int:
        return abs(int(self.end_idx) - int(self.start_idx))

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "WaveSegment":
        if not isinstance(value, Mapping):
            raise TypeError("Wave segment must be a mapping or WaveSegment.")
        start = value.get("start") if isinstance(value.get("start"), Mapping) else None
        end = value.get("end") if isinstance(value.get("end"), Mapping) else None
        if start is not None and end is not None:
            sidx = start.get("index", start.get("idx"))
            eidx = end.get("index", end.get("idx"))
            sp = start.get("price")
            ep = end.get("price")
        else:
            sidx = value.get("start_idx", value.get("start_index"))
            eidx = value.get("end_idx", value.get("end_index"))
            sp = value.get("start_price")
            ep = value.get("end_price")
        direction = value.get("direction")
        if isinstance(direction, str):
            d = 1 if direction.upper() == "UP" else -1 if direction.upper() == "DOWN" else 0
        else:
            d = int(direction or 0)
        source = str(value.get("source") or "DIRECT")
        status = str(value.get("status") or "RAW")
        confidence = str(value.get("confidence") or "DETERMINISTIC")
        certifying = bool(value.get("certifying", False))
        return cls(
            start_idx=int(sidx),
            end_idx=int(eidx),
            start_price=float(sp),
            end_price=float(ep),
            direction=d,
            source=source,
            status=status,
            confidence=confidence,
            certifying=certifying,
            retracement_ratio=_optional_float(value.get("retracement_ratio")),
            subdivision_count=(int(value["subdivision_count"]) if value.get("subdivision_count") is not None else None),
            construction=(str(value.get("construction")) if value.get("construction") is not None else None),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "start_idx": int(self.start_idx),
            "end_idx": int(self.end_idx),
            "start_price": float(self.start_price),
            "end_price": float(self.end_price),
            "direction": int(self.direction),
            "source": self.source,
            "status": self.status,
            "confidence": self.confidence,
            "certifying": bool(self.certifying),
            "retracement_ratio": self.retracement_ratio,
            "subdivision_count": self.subdivision_count,
            "construction": self.construction,
        }


@dataclass
class ClassificationResult:
    wave_class: WaveClass
    certification: Certification
    essential_rules_passed: list[str] = field(default_factory=list)
    essential_rules_failed: list[str] = field(default_factory=list)
    extension_rule_passed: Optional[bool] = None
    extension_exception: Optional[str] = None
    overlap_rule: Optional[str] = None
    alternation_present: Optional[bool] = None
    alternation_basis: list[str] = field(default_factory=list)
    equality_relationship: Optional[str] = None
    metrics: dict[str, Any] = field(default_factory=dict)
    rejection_reasons: list[RejectionReason] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    source_eligible: bool = True
    certifying: bool = False
    structural_mutation_allowed: bool = STRUCTURAL_MUTATION_ALLOWED
    subtype_authority: str = "NONE"
    engine: str = ENGINE_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "wave_class": self.wave_class.value,
            "certification": self.certification.value,
            "essential_rules_passed": list(self.essential_rules_passed),
            "essential_rules_failed": list(self.essential_rules_failed),
            "extension_rule_passed": self.extension_rule_passed,
            "extension_exception": self.extension_exception,
            "overlap_rule": self.overlap_rule,
            "alternation_present": self.alternation_present,
            "alternation_basis": list(self.alternation_basis),
            "equality_relationship": self.equality_relationship,
            "metrics": deepcopy(self.metrics),
            "rejection_reasons": [r.value for r in self.rejection_reasons],
            "notes": list(self.notes),
            "source_eligible": self.source_eligible,
            "certifying": self.certifying,
            "structural_mutation_allowed": False,
            "subtype_authority": self.subtype_authority,
        }

    def summary(self) -> str:
        return "\n".join([
            f"Class: {self.wave_class.value}",
            f"Certification: {self.certification.value}",
            f"Essential passed: {len(self.essential_rules_passed)}/7",
            f"Essential failed: {len(self.essential_rules_failed)}",
            f"Extension rule: {self.extension_rule_passed}",
            f"Overlap: {self.overlap_rule}",
            f"Alternation: {self.alternation_present}",
            f"Certifying: {self.certifying}",
        ])


def _optional_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        x = float(value)
    except Exception:
        return None
    return x if isfinite(x) else None


class NeelyClassifySkill:
    """Bounded Neely-style 3/5 segment structural-class classifier."""

    EXTENSION_MIN = 1.618
    W5_MIN_PCT_OF_W4 = 0.382
    ALT_PRICE_TOLERANCE = 0.618
    ALT_TIME_TOLERANCE = 0.618
    EQUALITY_TOLERANCE = 0.05
    EPS = 1e-9
    RETRACE_FULL_TOLERANCE = 1e-6

    def __init__(self, segments: Sequence[WaveSegment | Mapping[str, Any]]):
        self.segments = [
            s if isinstance(s, WaveSegment) else WaveSegment.from_mapping(s)
            for s in deepcopy(list(segments))
        ]

    # ------------------------------------------------------------------
    # Public decision
    # ------------------------------------------------------------------
    def classify(self) -> ClassificationResult:
        n = len(self.segments)
        if n == 3:
            return self._classify_three_segment_group()
        if n != 5:
            return ClassificationResult(
                wave_class=WaveClass.INDETERMINATE,
                certification=Certification.INSUFFICIENT,
                rejection_reasons=[RejectionReason.E1_SEGMENT_COUNT],
                notes=[f"Completed group contains {n} segments; classifier accepts only 3 or 5."],
                source_eligible=False,
            )

        result = ClassificationResult(
            wave_class=WaveClass.INDETERMINATE,
            certification=Certification.INSUFFICIENT,
        )
        validation = self._validate_input(topology="IMPULSE")
        if validation:
            result.rejection_reasons.extend(validation)
            result.essential_rules_failed.extend(r.value for r in validation)
            result.wave_class = WaveClass.CORRECTIVE
            result.certification = Certification.DEFAULT_CORRECTIVE
            result.source_eligible = False
            result.notes.append("Input group failed structural preconditions; 5-segment default is corrective.")
            return result

        result.source_eligible = self._source_eligible()
        # E1
        result.essential_rules_passed.append("E1_five_segments")

        s1, s2, s3, s4, s5 = self.segments

        # E2
        thrust_dirs = [s1.direction, s3.direction, s5.direction]
        if len(set(thrust_dirs)) != 1:
            self._fail(result, "E2_three_thrusts_same_direction", RejectionReason.E2_THRUST_COUNT)
        else:
            result.essential_rules_passed.append("E2_three_thrusts_same_direction")
        if s2.direction == s1.direction or s4.direction == s3.direction:
            self._fail(result, "E2_countertrend_directions", RejectionReason.E2_COUNTERTREND)
        else:
            result.essential_rules_passed.append("E2_countertrend_directions")

        # E3 / E5 — geometric retracement, not merely equal segment size.
        if self._retraces_entire_previous(s1, s2):
            self._fail(result, "E3_wave2_does_not_retrace_100pct_wave1", RejectionReason.E3_W2_RETRACES_W1)
        else:
            result.essential_rules_passed.append("E3_wave2_does_not_retrace_100pct_wave1")

        # E4
        if s3.price_range <= s2.price_range + self.EPS:
            self._fail(result, "E4_wave3_longer_than_wave2", RejectionReason.E4_W3_NOT_LONGER_W2)
        else:
            result.essential_rules_passed.append("E4_wave3_longer_than_wave2")

        if self._retraces_entire_previous(s3, s4):
            self._fail(result, "E5_wave4_does_not_retrace_100pct_wave3", RejectionReason.E5_W4_RETRACES_W3)
        else:
            result.essential_rules_passed.append("E5_wave4_does_not_retrace_100pct_wave3")

        # E6
        if s5.price_range + self.EPS < s4.price_range * self.W5_MIN_PCT_OF_W4:
            self._fail(result, "E6_wave5_min_size", RejectionReason.E6_W5_TOO_SMALL)
            result.notes.append("5th Wave Failure threshold breached by supplied price-distance test.")
        else:
            result.essential_rules_passed.append("E6_wave5_min_size")

        # E7
        thrust_lengths = [s1.price_range, s3.price_range, s5.price_range]
        if s3.price_range <= min(thrust_lengths) + self.EPS:
            self._fail(result, "E7_wave3_not_shortest", RejectionReason.E7_W3_SHORTEST)
        else:
            result.essential_rules_passed.append("E7_wave3_not_shortest")

        # Diagnostics
        result.extension_rule_passed, result.extension_exception = self._extension_test(s1, s3, s5)
        if result.extension_rule_passed is False:
            result.rejection_reasons.append(RejectionReason.EXT_NO_EXTENSION)
        result.overlap_rule = self._overlap_rule(s2, s4)
        result.alternation_present, result.alternation_basis = self._alternation_present(s2, s4)
        result.equality_relationship = self._equality_relationship(s1, s3, s5)
        result.metrics = self._metrics_5(s1, s2, s3, s4, s5, result.extension_rule_passed)

        if result.essential_rules_failed:
            result.wave_class = WaveClass.CORRECTIVE
            result.certification = Certification.DEFAULT_CORRECTIVE
            result.certifying = False
            result.notes.append("Essential Impulse rule failure collapses the structural class to Corrective by default.")
            return result

        if result.extension_rule_passed is False:
            result.wave_class = WaveClass.CORRECTIVE
            result.certification = Certification.DEFAULT_CORRECTIVE
            result.certifying = False
            result.notes.append("Extension Rule failure prevents Impulsive classification under this skill boundary.")
            return result

        result.wave_class = WaveClass.IMPULSIVE
        if result.extension_exception:
            result.certification = Certification.PROVISIONAL
            result.certifying = False
            result.notes.append("Extension Rule was relaxed under a documented exception; this remains non-certifying.")
        elif result.source_eligible:
            result.certification = Certification.CERTIFIED
            result.certifying = True
        else:
            result.certification = Certification.BLOCKED_EVIDENCE
            result.certifying = False
            result.notes.append("Structural class is Impulsive, but input provenance is not certification-eligible.")
        return result

    # ------------------------------------------------------------------
    # 3-segment routing
    # ------------------------------------------------------------------
    def _classify_three_segment_group(self) -> ClassificationResult:
        result = ClassificationResult(
            wave_class=WaveClass.INDETERMINATE,
            certification=Certification.INSUFFICIENT,
        )
        validation = self._validate_input(topology="CORRECTIVE")
        if validation:
            result.rejection_reasons.extend(validation)
            result.source_eligible = False
            result.notes.append("Three-segment group is not structurally usable as a completed corrective group.")
            return result
        a, b, c = self.segments
        if not (a.direction == c.direction and b.direction != a.direction):
            result.wave_class = WaveClass.INDETERMINATE
            result.certification = Certification.INSUFFICIENT
            result.rejection_reasons.append(RejectionReason.INPUT_NON_ALTERNATING)
            result.notes.append("A 3-segment group must alternate A-B-C directions before this skill can classify it.")
            return result
        result.wave_class = WaveClass.CORRECTIVE
        result.certification = Certification.DEFAULT_CORRECTIVE
        result.source_eligible = self._source_eligible()
        result.certifying = False
        result.notes.append("Three-segment completed group is classified Corrective; subtype naming is intentionally withheld.")
        result.notes.append("Zigzag/Flat/Triangle naming is downstream and outside this skill's authority.")
        result.overlap_rule = None
        result.alternation_present, result.alternation_basis = self._alternation_present(a, b)
        result.equality_relationship = self._equality_relationship_three(a, c)
        result.metrics = {
            "segment_lengths": [a.price_range, b.price_range, c.price_range],
            "a_to_c_price_ratio": (min(a.price_range, c.price_range) / max(a.price_range, c.price_range)) if max(a.price_range, c.price_range) else None,
        }
        return result

    # ------------------------------------------------------------------
    # Validation and provenance
    # ------------------------------------------------------------------
    def _validate_input(self, *, topology: str) -> list[RejectionReason]:
        errors: list[RejectionReason] = []
        for seg in self.segments:
            if seg.start_idx > seg.end_idx or seg.start_idx == seg.end_idx:
                errors.append(RejectionReason.INPUT_INCOMPLETE)
            if not all(isfinite(float(x)) for x in (seg.start_price, seg.end_price)):
                errors.append(RejectionReason.INPUT_NONFINITE)
            if seg.direction not in (-1, 1):
                errors.append(RejectionReason.INPUT_NON_ALTERNATING)
        for left, right in zip(self.segments, self.segments[1:]):
            if left.end_idx != right.start_idx:
                errors.append(RejectionReason.INPUT_INCOMPLETE)
            if abs(left.end_price - right.start_price) > self.EPS:
                errors.append(RejectionReason.INPUT_DISCONTIGUOUS)
        # Alternation is a substantive rule, not an input-integrity precondition:
        # 5-segment groups must reach E2 before being defaulted to Corrective, and
        # 3-segment groups are checked explicitly by the corrective router.
        seen: set[RejectionReason] = set()
        return [e for e in errors if not (e in seen or seen.add(e))]

    def _source_eligible(self) -> bool:
        # Explicit synthetic/candidate transformations can participate in class
        # analysis, but they can never carry certification authority here.
        blocked_tokens = ("ASPECT2", "SYNTHETIC", "CANDIDATE", "BLOCKED", "UNRESOLVED")
        for s in self.segments:
            blob = " ".join([s.source.upper(), s.status.upper(), s.confidence.upper()])
            if any(token in blob for token in blocked_tokens):
                return False
            if s.certifying:
                # The classifier does not inherit certification from its input.
                continue
        return True

    # ------------------------------------------------------------------
    # Essential Rule helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _retraces_entire_previous(previous: WaveSegment, correction: WaveSegment) -> bool:
        length = previous.price_range
        if length <= 0:
            return True
        # A 100% retracement returns the corrective endpoint to the start of
        # the prior wave. Therefore the traveled retracement is measured from
        # the prior wave endpoint to the corrective endpoint.
        # Measure how far the corrective endpoint remains from the prior
        # wave's origin. A value near zero means a 100% retracement.
        retracement_remaining = abs(correction.end_price - previous.start_price) / length
        return retracement_remaining <= NeelyClassifySkill.RETRACE_FULL_TOLERANCE

    @classmethod
    def _fail(cls, result: ClassificationResult, passed_rule: str, reason: RejectionReason) -> None:
        result.essential_rules_failed.append(passed_rule)
        result.rejection_reasons.append(reason)

    # ------------------------------------------------------------------
    # Extension Rule
    # ------------------------------------------------------------------
    def _extension_test(self, s1: WaveSegment, s3: WaveSegment, s5: WaveSegment) -> tuple[bool, Optional[str]]:
        lengths = {"W1": s1.price_range, "W3": s3.price_range, "W5": s5.price_range}
        ordered = sorted(lengths.items(), key=lambda x: x[1], reverse=True)
        longest, second = ordered[0], ordered[1]
        if second[1] > 0 and longest[1] / second[1] + self.EPS >= self.EXTENSION_MIN:
            return True, None

        # Exception 1: W1 longest. The supplied endpoint criterion is retained:
        # W3 may be below 161.8% of W1 provided it does not project >61.8% of W1
        # beyond W1's endpoint in the trend direction.
        if s1.price_range >= s3.price_range - self.EPS and s1.price_range >= s5.price_range - self.EPS:
            if s1.price_range > 0:
                beyond = abs(s3.end_price - s1.end_price) / s1.price_range
                if beyond <= 0.618 + self.EPS:
                    return True, "EXCEPTION_1_W1_LONGEST"

        # Exception 2: W3 longest but <161.8% of W1, and W5 < W3.
        if s3.price_range > s1.price_range + self.EPS and s3.price_range > s5.price_range + self.EPS:
            ratio = s3.price_range / s1.price_range if s1.price_range else float("inf")
            if ratio < self.EXTENSION_MIN and s5.price_range < s3.price_range:
                return True, "EXCEPTION_2_TERMINAL_IMPULSE_VARIANT"

        return False, None

    def _metrics_5(self, s1: WaveSegment, s2: WaveSegment, s3: WaveSegment, s4: WaveSegment, s5: WaveSegment, extension_passed: Optional[bool]) -> dict[str, Any]:
        lengths = [s1.price_range, s2.price_range, s3.price_range, s4.price_range, s5.price_range]
        ext = sorted([s1.price_range, s3.price_range, s5.price_range], reverse=True)
        return {
            "wave_lengths": {"w1": lengths[0], "w2": lengths[1], "w3": lengths[2], "w4": lengths[3], "w5": lengths[4]},
            "w2_retracement_of_w1": (1.0 - abs(s2.end_price - s1.start_price) / s1.price_range) if s1.price_range else None,
            "w4_retracement_of_w3": (1.0 - abs(s4.end_price - s3.start_price) / s3.price_range) if s3.price_range else None,
            "w3_to_w2_ratio": (s3.price_range / s2.price_range) if s2.price_range else None,
            "w5_to_w4_ratio": (s5.price_range / s4.price_range) if s4.price_range else None,
            "extension_ratio_longest_to_next": (ext[0] / ext[1]) if len(ext) > 1 and ext[1] else None,
            "extension_rule_passed": extension_passed,
        }

    # ------------------------------------------------------------------
    # Diagnostics only
    # ------------------------------------------------------------------
    @staticmethod
    def _overlap_rule(s2: WaveSegment, s4: WaveSegment) -> str:
        w2_low, w2_high = sorted((s2.start_price, s2.end_price))
        w4_low, w4_high = sorted((s4.start_price, s4.end_price))
        overlap = not (w4_low > w2_high or w4_high < w2_low)
        return "terminal_overlap_present" if overlap else "trending_no_overlap"

    def _alternation_present(self, s2: WaveSegment, s4: WaveSegment) -> tuple[Optional[bool], list[str]]:
        basis: list[str] = []
        if s2.price_range > 0 and s4.price_range > 0:
            ratio = min(s2.price_range, s4.price_range) / max(s2.price_range, s4.price_range)
            if ratio < self.ALT_PRICE_TOLERANCE:
                basis.append("price")
        if s2.time_span > 0 and s4.time_span > 0:
            ratio = min(s2.time_span, s4.time_span) / max(s2.time_span, s4.time_span)
            if ratio < self.ALT_TIME_TOLERANCE:
                basis.append("time")
        if s2.retracement_ratio is not None and s4.retracement_ratio is not None:
            if abs(s2.retracement_ratio - s4.retracement_ratio) > self.EPS:
                basis.append("severity")
        if s2.subdivision_count is not None and s4.subdivision_count is not None:
            if s2.subdivision_count != s4.subdivision_count:
                basis.append("intricacy")
        if s2.construction and s4.construction and s2.construction != s4.construction:
            basis.append("construction")
        if basis:
            return True, basis
        available = any([
            s2.price_range > 0 and s4.price_range > 0,
            s2.time_span > 0 and s4.time_span > 0,
            s2.retracement_ratio is not None and s4.retracement_ratio is not None,
            s2.subdivision_count is not None and s4.subdivision_count is not None,
            bool(s2.construction and s4.construction),
        ])
        return (False if available else None), basis

    def _equality_relationship(self, s1: WaveSegment, s3: WaveSegment, s5: WaveSegment) -> str:
        lengths = {"w1": s1.price_range, "w3": s3.price_range, "w5": s5.price_range}
        longest = max(lengths, key=lengths.get)
        unextended = [k for k in lengths if k != longest]
        if len(unextended) != 2:
            return "indeterminate"
        a, b = (lengths[x] for x in unextended)
        if max(a, b) <= 0:
            return "indeterminate"
        ratio = min(a, b) / max(a, b)
        if abs(ratio - 1.0) <= self.EQUALITY_TOLERANCE:
            return f"{unextended[0]}≈{unextended[1]}"
        if abs(ratio - 0.618) <= 0.05:
            return f"{unextended[0]}≈61.8% of {unextended[1]}"
        return f"{unextended[0]}/{unextended[1]}={ratio:.3f}"

    @staticmethod
    def _equality_relationship_three(a: WaveSegment, c: WaveSegment) -> str:
        if max(a.price_range, c.price_range) <= 0:
            return "indeterminate"
        ratio = min(a.price_range, c.price_range) / max(a.price_range, c.price_range)
        return f"a/c={ratio:.3f}"


def classify_wave_group(segments: Sequence[WaveSegment | Mapping[str, Any]]) -> ClassificationResult:
    return NeelyClassifySkill(segments).classify()


def classify_candidate(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Classify one CSEA/SDE candidate without mutating it."""
    legs = candidate.get("legs") or candidate.get("waves") or []
    result = classify_wave_group(legs)
    out = result.to_dict()
    out.update({
        "candidate_id": candidate.get("candidate_id"),
        "scenario_id": candidate.get("scenario_id"),
        "timeframe": candidate.get("timeframe"),
        "segment_count": len(legs),
        "source_candidate_id": candidate.get("source_candidate_id"),
        "structural_mutation_allowed": False,
    })
    return out


def classify_candidates(candidates: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    rows = [classify_candidate(c) for c in deepcopy(list(candidates))]
    return {
        "engine": ENGINE_VERSION,
        "certification_authority": CERTIFICATION_AUTHORITY,
        "candidate_count": len(rows),
        "candidates": rows,
        "structural_mutation_allowed": False,
        "certifying": all(bool(r.get("certifying")) is False for r in rows),
        "class_counts": {
            cls.value: sum(r.get("wave_class") == cls.value for r in rows)
            for cls in WaveClass
        },
        "boundary": {
            "pattern_naming": "DOWNSTREAM",
            "progress_labels": "DOWNSTREAM",
            "channeling": "DOWNSTREAM",
            "fibonacci": "DOWNSTREAM",
            "compaction": "DOWNSTREAM",
            "complex_validation": "DOWNSTREAM_CH8",
        },
    }


if __name__ == "__main__":
    demo = [
        WaveSegment(0, 3, 100.0, 110.0, +1),
        WaveSegment(3, 5, 110.0, 105.0, -1),
        WaveSegment(5, 12, 105.0, 140.0, +1),
        WaveSegment(12, 15, 140.0, 128.0, -1),
        WaveSegment(15, 20, 128.0, 150.0, +1),
    ]
    print(classify_wave_group(demo).summary())
