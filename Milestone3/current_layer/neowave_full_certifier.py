#!/usr/bin/env python3
"""NEOWAVE V4.17-M3-DNA-GOSPEL — governed L1-L20 Neely Full Certifier.

Boundary contract
-----------------
This module orchestrates a one-price-per-time-unit series through the governed
Neely evidence/classification pipeline.  It never guesses when required
information is unavailable.  Only the final certification gate may set
``certifying=True``.

Implemented stages
------------------
L1 Input Validation
L2 Monowave Extraction
L3 Rule-of-Proportion Calibration
L4 Rule of Neutrality
L5 Structure-Series Matching
L6 Essential Construction Rules
L7 Extension Rule
L8 Overlap / Alternation / Equality
L9 Pattern Naming (candidate / bounded structural naming)
L10 Fibonacci Relationships
L11 Channeling (explicit geometry required for certification)
L12 Power Ratings / Pattern Implications
L13 Compaction + Complexity
L14 Degree Tiling + Symbolizing (explicit degree required for certification)
L15 Progress Label Assignment
L16 Post-Constructive Logic (following price action required for certification)
L17 Missing Waves
L18 Emulation
L19 Expansion of Possibilities / Reverse Logic
L20 Localized Progress Label Changes

L17-L20 never create certification authority. They refine, block, or preserve
competing hypotheses before the sole final gate.

Hard invariants
---------------
* BLOCKED != FAILED.
* Candidate / synthetic evidence can be analyzed but cannot certify.
* Degree is never invented from chart length.
* Terminal unfinished price action is never treated as a completed segment.
* Pattern naming does not override structural-class failures.
* Only ``_final_gate`` can set ``certifying=True``.
* Caller-owned input is never mutated.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

ENGINE_VERSION = "NEOWAVE-FULL-CERTIFIER-L1-L20-1.2"
STRUCTURAL_MUTATION_ALLOWED = False
CERTIFICATION_AUTHORITY = "FINAL_GATE_ONLY"

CURRENT_LAYER = Path(__file__).resolve().parent
if str(CURRENT_LAYER) not in sys.path:
    sys.path.insert(0, str(CURRENT_LAYER))

from neely_monowave_evidence_engine import NeelyMonowaveEvidenceEngine  # noqa: E402
from neowave_skill_classify import (  # noqa: E402
    ClassificationResult,
    NeelyClassifySkill,
    WaveSegment as ClassifierWaveSegment,
    WaveClass as StructuralWaveClass,
)
from neowave_completion_layers import (  # noqa: E402
    EmulationDetector,
    EmulationReport,
    MissingWaveDetector,
    MissingWaveReport,
    PossibilityExpansionReport,
    PossibilityExpander,
    ProgressLabelPatch,
    ProgressLabelPatcher,
)
from neowave_ch12_localized_label_evidence_contract_v1 import (  # noqa: E402
    validate_localized_label_evidence_input,
)


class Status(str, Enum):
    RAW = "RAW"
    CANDIDATE = "CANDIDATE"
    ADJUSTED = "ADJUSTED"
    CERTIFIED = "CERTIFIED"
    PROVISIONAL = "PROVISIONAL"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    INSUFFICIENT = "INSUFFICIENT"


class Provenance(str, Enum):
    DIRECT = "DIRECT"
    ASPECT1 = "ASPECT1"
    ASPECT2_MERGE = "ASPECT2_MERGE"
    ASPECT2_SPLIT = "ASPECT2_SPLIT"
    INFERRED = "INFERRED"


class WaveClass(str, Enum):
    IMPULSIVE = "IMPULSIVE"
    CORRECTIVE = "CORRECTIVE"
    INDETERMINATE = "INDETERMINATE"


class PatternName(str, Enum):
    TRENDING_IMPULSE = "TRENDING_IMPULSE"
    TERMINAL_IMPULSE = "TERMINAL_IMPULSE"
    ZIGZAG_NORMAL = "ZIGZAG_NORMAL"
    ZIGZAG_TRUNCATED = "ZIGZAG_TRUNCATED"
    ZIGZAG_ELONGATED = "ZIGZAG_ELONGATED"
    FLAT_COMMON = "FLAT_COMMON"
    FLAT_B_FAILURE = "FLAT_B_FAILURE"
    FLAT_C_FAILURE = "FLAT_C_FAILURE"
    FLAT_DOUBLE_FAILURE = "FLAT_DOUBLE_FAILURE"
    FLAT_ELONGATED = "FLAT_ELONGATED"
    FLAT_IRREGULAR = "FLAT_IRREGULAR"
    FLAT_IRREGULAR_FAILURE = "FLAT_IRREGULAR_FAILURE"
    FLAT_RUNNING = "FLAT_RUNNING"
    TRIANGLE_CONTRACTING = "TRIANGLE_CONTRACTING"
    TRIANGLE_EXPANDING = "TRIANGLE_EXPANDING"
    DOUBLE_ZIGZAG = "DOUBLE_ZIGZAG"
    TRIPLE_ZIGZAG = "TRIPLE_ZIGZAG"
    DOUBLE_FLAT = "DOUBLE_FLAT"
    TRIPLE_FLAT = "TRIPLE_FLAT"
    DOUBLE_COMBINATION = "DOUBLE_COMBINATION"
    TRIPLE_COMBINATION = "TRIPLE_COMBINATION"
    DOUBLE_THREE = "DOUBLE_THREE"
    TRIPLE_THREE = "TRIPLE_THREE"
    UNKNOWN = "UNKNOWN"


class CertificationLevel(str, Enum):
    CERTIFIED = "CERTIFIED"
    PROVISIONAL = "PROVISIONAL"
    PARTIAL = "PARTIAL"
    DEFAULT_CORRECTIVE = "DEFAULT_CORRECTIVE"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    INSUFFICIENT = "INSUFFICIENT"


class DegreeTitle(str, Enum):
    SUB_MICRO = "Sub-Micro"
    MICRO = "Micro"
    SUB_MINUETTE = "Sub-Minuette"
    MINUETTE = "Minuette"
    MINUTE = "Minute"
    MINOR = "Minor"
    INTERMEDIATE = "Intermediate"
    PRIMARY = "Primary"
    CYCLE = "Cycle"
    SUPERCYCLE = "Supercycle"
    GRAND_SUPERCYCLE = "Grand Supercycle"


@dataclass
class TurningPoint:
    idx: int
    price: float
    time: Optional[pd.Timestamp]
    reason: str
    status: Status = Status.RAW


@dataclass
class WaveSegment:
    start_idx: int
    end_idx: int
    start_price: float
    end_price: float
    direction: int
    start_time: Optional[pd.Timestamp] = None
    end_time: Optional[pd.Timestamp] = None
    structure_label: Optional[str] = None
    progress_label: Optional[str] = None
    degree: Optional[DegreeTitle] = None
    complexity: int = 0
    status: Status = Status.RAW
    provenance: Provenance = Provenance.DIRECT
    certifying: bool = False
    notes: List[str] = field(default_factory=list)

    @property
    def price_range(self) -> float:
        return abs(float(self.end_price) - float(self.start_price))

    @property
    def time_span(self) -> int:
        return max(0, int(self.end_idx) - int(self.start_idx))

    @property
    def price_low(self) -> float:
        return min(self.start_price, self.end_price)

    @property
    def price_high(self) -> float:
        return max(self.start_price, self.end_price)

    def to_classifier(self) -> ClassifierWaveSegment:
        return ClassifierWaveSegment(
            start_idx=self.start_idx,
            end_idx=self.end_idx,
            start_price=self.start_price,
            end_price=self.end_price,
            direction=self.direction,
            source=self.provenance.value,
            status=self.status.value,
            confidence="DETERMINISTIC" if self.provenance is Provenance.DIRECT else "HEURISTIC",
            certifying=False,
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            "start_idx": self.start_idx,
            "end_idx": self.end_idx,
            "start_price": float(self.start_price),
            "end_price": float(self.end_price),
            "direction": int(self.direction),
            "start_time": str(self.start_time) if self.start_time is not None else None,
            "end_time": str(self.end_time) if self.end_time is not None else None,
            "structure_label": self.structure_label,
            "progress_label": self.progress_label,
            "degree": self.degree.value if self.degree else None,
            "complexity": self.complexity,
            "status": self.status.value,
            "provenance": self.provenance.value,
            "certifying": False,
            "notes": list(self.notes),
        }


@dataclass
class NeutralityZone:
    wave_indices: Tuple[int, int]
    before_dir: int
    after_dir: int
    aspect: Optional[int]
    status: Status
    reason: str
    hypotheses: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class PatternImplication:
    power_rating: int
    expected_min_retracement: float
    expected_max_retracement: float
    notes: List[str] = field(default_factory=list)


@dataclass
class CertificationAudit:
    stage: str
    status: Status
    provenance: str
    detail: str = ""
    dependencies: List[str] = field(default_factory=list)
    certifying: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage,
            "status": self.status.value,
            "provenance": self.provenance,
            "detail": self.detail,
            "dependencies": list(self.dependencies),
            "certifying": False,
        }


@dataclass
class CandidateEvaluation:
    candidate_id: str
    start_segment: int
    segment_count: int
    segments: List[WaveSegment]
    classification: ClassificationResult
    pattern_name: PatternName = PatternName.UNKNOWN
    pattern_status: Status = Status.BLOCKED
    fibonacci: Dict[str, Optional[float]] = field(default_factory=dict)
    channeling: Dict[str, Any] = field(default_factory=dict)
    power: Optional[PatternImplication] = None
    structure_label: Optional[str] = None
    complexity: Optional[int] = None
    degree: Optional[DegreeTitle] = None
    progress_labels: List[str] = field(default_factory=list)
    post_pattern_status: Status = Status.BLOCKED
    missing_wave_report: Optional[MissingWaveReport] = None
    emulation_report: Optional[EmulationReport] = None
    possibility_report: Optional[PossibilityExpansionReport] = None
    label_patches: List[ProgressLabelPatch] = field(default_factory=list)
    label_patch_report: Optional[Dict[str, Any]] = None
    audits: List[CertificationAudit] = field(default_factory=list)
    final_status: CertificationLevel = CertificationLevel.BLOCKED
    certifying: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "start_segment": self.start_segment,
            "segment_count": self.segment_count,
            "segments": [s.as_dict() for s in self.segments],
            "classification": self.classification.to_dict(),
            "pattern_name": self.pattern_name.value,
            "pattern_status": self.pattern_status.value,
            "fibonacci": deepcopy(self.fibonacci),
            "channeling": deepcopy(self.channeling),
            "power": self.power.__dict__ if self.power else None,
            "structure_label": self.structure_label,
            "complexity": self.complexity,
            "degree": self.degree.value if self.degree else None,
            "progress_labels": list(self.progress_labels),
            "post_pattern_status": self.post_pattern_status.value,
            "missing_wave_report": (
                {
                    "pattern_expected": self.missing_wave_report.pattern_expected,
                    "minimum_data_points": self.missing_wave_report.minimum_data_points,
                    "observed_data_points": self.missing_wave_report.observed_data_points,
                    "missing": self.missing_wave_report.missing,
                    "severity": self.missing_wave_report.severity,
                    "policy_version": self.missing_wave_report.policy_version,
                    "state": self.missing_wave_report.state,
                    "possibility_open": self.missing_wave_report.possibility_open,
                    "evidence_status": self.missing_wave_report.evidence_status,
                    "evidence_contract_sha256": self.missing_wave_report.evidence_contract_sha256,
                    "evidence_errors": list(self.missing_wave_report.evidence_errors),
                    "notes": list(self.missing_wave_report.notes),
                } if self.missing_wave_report else None
            ),
            "emulation_report": (
                {
                    "suspected": self.emulation_report.suspected,
                    "apparent_pattern": self.emulation_report.apparent_pattern,
                    "actual_pattern": self.emulation_report.actual_pattern,
                    "rule_broken": self.emulation_report.rule_broken,
                    "confidence": self.emulation_report.confidence,
                    "notes": list(self.emulation_report.notes),
                } if self.emulation_report else None
            ),
            "possibility_report": (
                {
                    "ambiguity_severity": self.possibility_report.ambiguity_severity,
                    "reverse_logic_note": self.possibility_report.reverse_logic_note,
                    "collapse_trigger": self.possibility_report.collapse_trigger,
                    "candidates": [
                        {
                            "pattern": c.pattern,
                            "wave_class": c.wave_class,
                            "weight": c.weight,
                            "supporting": list(c.supporting),
                            "contradicting": list(c.contradicting),
                            "blocked": c.blocked,
                        } for c in self.possibility_report.candidates
                    ],
                } if self.possibility_report else None
            ),
            "label_patches": [
                {
                    "segment_index": p.segment_index,
                    "old_label": p.old_label,
                    "new_label": p.new_label,
                    "reason": p.reason,
                    "structural_preserved": p.structural_preserved,
                    "audit_ok": p.audit_ok,
                    "evidence_status": p.evidence_status,
                    "reevaluation_status": p.reevaluation_status,
                    "reevaluated_rule_ids": list(p.reevaluated_rule_ids),
                    "rejection_reasons": list(p.rejection_reasons),
                } for p in self.label_patches
            ],
            "label_patch_report": deepcopy(self.label_patch_report),
            "final_status": self.final_status.value,
            "certifying": False,
            "audits": [a.as_dict() for a in self.audits],
        }


@dataclass
class CertifiedWave:
    pattern_name: PatternName
    wave_class: WaveClass
    degree: DegreeTitle
    complexity: int
    structure_label: str
    progress_label: str
    power: Optional[PatternImplication] = None
    certification: CertificationLevel = CertificationLevel.CERTIFIED
    segments: List[WaveSegment] = field(default_factory=list)
    audit: List[CertificationAudit] = field(default_factory=list)
    certifying: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern_name": self.pattern_name.value,
            "wave_class": self.wave_class.value,
            "degree": self.degree.value,
            "complexity": self.complexity,
            "structure_label": self.structure_label,
            "progress_label": self.progress_label,
            "certification": self.certification.value,
            "power_rating": self.power.power_rating if self.power else None,
            "segments": [s.as_dict() for s in self.segments],
            "audit": [a.as_dict() for a in self.audit],
            "certifying": self.certifying,
        }


class Neely:
    W5_MIN_OF_W4 = 0.382
    EXTENSION_MIN = 1.618
    ALT_TOL = 0.618
    PROPORTION_TOL = 0.25
    FIB = (0.236, 0.382, 0.5, 0.618, 1.0, 1.618, 2.618)
    ZIG_C_MIN = 0.618
    ZIG_C_MAX = 1.618
    ZIG_TRUNCATED_POST_MIN = 0.81
    FLAT_B_MIN = 0.618
    FLAT_C_MIN = 0.382
    FLAT_B_NORMAL_MIN = 0.81
    FLAT_B_NORMAL_MAX = 1.0
    FLAT_B_STRONG_MAX = 1.236
    FLAT_B_IRREG_MAX = 1.382
    FLAT_ELONGATED_C_MIN = 1.382
    TRI_B_MIN = 0.382
    TRI_B_MAX = 2.618
    TRI_RETRACE_MIN = 0.50
    TRI_THRUST_MIN = 0.75
    TRI_THRUST_MAX = 1.25
    DEGREE_ORDER = (
        DegreeTitle.SUB_MICRO, DegreeTitle.MICRO, DegreeTitle.SUB_MINUETTE,
        DegreeTitle.MINUETTE, DegreeTitle.MINUTE, DegreeTitle.MINOR,
        DegreeTitle.INTERMEDIATE, DegreeTitle.PRIMARY, DegreeTitle.CYCLE,
        DegreeTitle.SUPERCYCLE, DegreeTitle.GRAND_SUPERCYCLE,
    )


class FibonacciEngine:
    @staticmethod
    def closest_ratio(a: float, b: float) -> Optional[float]:
        if b == 0 or not math.isfinite(a) or not math.isfinite(b):
            return None
        ratio = abs(a) / abs(b)
        best = min(Neely.FIB, key=lambda x: abs(ratio - x) / x)
        return float(best) if abs(ratio - best) / best <= 0.05 else None

    @staticmethod
    def pattern_relationships(pattern: PatternName, segments: List[WaveSegment]) -> Dict[str, Optional[float]]:
        out: Dict[str, Optional[float]] = {}
        if len(segments) == 3:
            out["c/a"] = FibonacciEngine.closest_ratio(segments[2].price_range, segments[0].price_range)
            out["b/a"] = FibonacciEngine.closest_ratio(segments[1].price_range, segments[0].price_range)
        elif len(segments) == 5:
            out["3/1"] = FibonacciEngine.closest_ratio(segments[2].price_range, segments[0].price_range)
            out["5/1"] = FibonacciEngine.closest_ratio(segments[4].price_range, segments[0].price_range)
            out["5/3"] = FibonacciEngine.closest_ratio(segments[4].price_range, segments[2].price_range)
            out["c/a"] = FibonacciEngine.closest_ratio(segments[2].price_range, segments[0].price_range)
        return out


class PatternNamer:
    @staticmethod
    def name(segments: List[WaveSegment], cls: ClassificationResult) -> Tuple[PatternName, Status, str]:
        if cls.wave_class is StructuralWaveClass.IMPULSIVE:
            overlap = cls.overlap_rule or ""
            if overlap.startswith("terminal"):
                return PatternName.TERMINAL_IMPULSE, Status.CANDIDATE, "Impulse class + Wave-2/Wave-4 overlap diagnostic."
            return PatternName.TRENDING_IMPULSE, Status.CANDIDATE, "Impulse class; subtype remains downstream geometry-sensitive."
        if cls.wave_class is not StructuralWaveClass.CORRECTIVE:
            return PatternName.UNKNOWN, Status.BLOCKED, "Structural class indeterminate."
        if len(segments) != 3:
            return PatternName.UNKNOWN, Status.BLOCKED, "Only 3-segment corrective naming is implemented in L9."
        a, b, c = segments
        if a.price_range <= 0:
            return PatternName.UNKNOWN, Status.BLOCKED, "Wave-a has zero price range."
        b_ratio = b.price_range / a.price_range
        c_ratio = c.price_range / a.price_range
        if b_ratio < Neely.ZIG_C_MIN:
            if c_ratio < Neely.ZIG_C_MIN:
                return PatternName.ZIGZAG_TRUNCATED, Status.CANDIDATE, "Candidate truncated zigzag by c/a size; post-retracement confirmation required."
            if c_ratio > Neely.ZIG_C_MAX:
                return PatternName.ZIGZAG_ELONGATED, Status.CANDIDATE, "Candidate elongated zigzag by c/a size."
            return PatternName.ZIGZAG_NORMAL, Status.CANDIDATE, "Candidate normal zigzag by b/a and c/a ranges."
        if b_ratio < Neely.FLAT_B_NORMAL_MIN:
            return PatternName.FLAT_B_FAILURE, Status.CANDIDATE, "Candidate flat B-failure range."
        if b_ratio <= Neely.FLAT_B_NORMAL_MAX:
            if c_ratio < 1.0:
                return PatternName.FLAT_C_FAILURE, Status.CANDIDATE, "Candidate flat C-failure range."
            if c_ratio >= Neely.FLAT_ELONGATED_C_MIN:
                return PatternName.FLAT_ELONGATED, Status.CANDIDATE, "Candidate elongated flat."
            return PatternName.FLAT_COMMON, Status.CANDIDATE, "Candidate common flat."
        if b_ratio <= Neely.FLAT_B_STRONG_MAX:
            return (PatternName.FLAT_IRREGULAR if c_ratio >= 1.0 else PatternName.FLAT_IRREGULAR_FAILURE,
                    Status.CANDIDATE, "Candidate irregular flat. Requires larger-degree and endpoint context.")
        if b_ratio <= Neely.FLAT_B_IRREG_MAX:
            return PatternName.FLAT_IRREGULAR_FAILURE, Status.CANDIDATE, "Candidate irregular-failure flat."
        return PatternName.FLAT_RUNNING, Status.CANDIDATE, "Candidate running flat; larger-degree direction context required."


class PowerRatings:
    TABLE = {
        PatternName.TRIPLE_ZIGZAG: 3,
        PatternName.TRIPLE_COMBINATION: 3,
        PatternName.TRIPLE_FLAT: 3,
        PatternName.DOUBLE_ZIGZAG: 2,
        PatternName.DOUBLE_COMBINATION: 2,
        PatternName.DOUBLE_FLAT: 2,
        PatternName.ZIGZAG_ELONGATED: 1,
        PatternName.FLAT_ELONGATED: 1,
        PatternName.ZIGZAG_NORMAL: 0,
        PatternName.FLAT_B_FAILURE: 0,
        PatternName.FLAT_COMMON: 0,
        PatternName.FLAT_C_FAILURE: -1,
        PatternName.FLAT_IRREGULAR: -1,
        PatternName.FLAT_IRREGULAR_FAILURE: -2,
        PatternName.DOUBLE_THREE: -3,
        PatternName.TRIPLE_THREE: -3,
        PatternName.FLAT_RUNNING: -3,
        PatternName.ZIGZAG_TRUNCATED: -1,
        PatternName.TRENDING_IMPULSE: 0,
        PatternName.TERMINAL_IMPULSE: -1,
        PatternName.UNKNOWN: 0,
    }

    @classmethod
    def implication(cls, pattern: PatternName) -> PatternImplication:
        rating = int(cls.TABLE.get(pattern, 0))
        max_retrace = {0: 1.0, 1: 0.90, 2: 0.80, 3: 0.70}[abs(rating)]
        return PatternImplication(rating, 0.0, max_retrace, [f"Power rating {rating:+d}"])


class Channeling:
    @staticmethod
    def range_channel(segments: List[WaveSegment]) -> Dict[str, Any]:
        if len(segments) < 5:
            return {"status": Status.BLOCKED.value, "reason": "Need a completed 5-segment structure for bounded channel diagnostics."}
        s1, s3, s5 = segments[0], segments[2], segments[4]
        if s3.time_span <= 0 or s1.time_span <= 0:
            return {"status": Status.BLOCKED.value, "reason": "Insufficient time span for channel slope."}
        upper_slope = (s5.end_price - s1.end_price) / max(1, s5.end_idx - s1.end_idx)
        return {
            "status": Status.CANDIDATE.value,
            "thrust_slope": upper_slope,
            "rule_of_proportion_visual_required": True,
            "certification_ready": False,
        }


class Compaction:
    @staticmethod
    def base_structure(wave_class: WaveClass) -> str:
        return "5" if wave_class is WaveClass.IMPULSIVE else "3" if wave_class is WaveClass.CORRECTIVE else "?"

    @staticmethod
    def complexity(segments: List[WaveSegment]) -> int:
        nested = [max(0, int(s.complexity)) for s in segments]
        return max(nested, default=0) + (1 if len(segments) > 1 and any(nested) else 0)


class DegreeAssigner:
    @staticmethod
    def parse(value: Any) -> Optional[DegreeTitle]:
        if value is None:
            return None
        if isinstance(value, DegreeTitle):
            return value
        text = str(value).strip().lower()
        for d in DegreeTitle:
            if text == d.value.lower() or text == d.name.lower():
                return d
        return None

    @staticmethod
    def derive(segments: List[WaveSegment], explicit: Any = None) -> Tuple[Optional[DegreeTitle], Status, str]:
        if explicit is not None:
            d = DegreeAssigner.parse(explicit)
            if d:
                return d, Status.CERTIFIED, "Explicit degree context supplied."
            return None, Status.BLOCKED, "Explicit degree could not be parsed."
        degrees = [s.degree for s in segments if s.degree is not None]
        if len(degrees) != len(segments):
            return None, Status.BLOCKED, "Degree cannot be invented from price length; explicit or complete sub-segment degree metadata is required."
        max_idx = max(Neely.DEGREE_ORDER.index(d) for d in degrees)
        promoted = Neely.DEGREE_ORDER[min(max_idx + 1, len(Neely.DEGREE_ORDER) - 1)]
        return promoted, Status.CERTIFIED, "Derived from complete input degree metadata."


class ProgressLabels:
    @staticmethod
    def assign(pattern: PatternName, n: int) -> List[str]:
        if pattern in (PatternName.TRENDING_IMPULSE, PatternName.TERMINAL_IMPULSE):
            return ["1", "2", "3", "4", "5"][:n]
        if pattern.name.startswith("TRIANGLE_"):
            return ["a", "b", "c", "d", "e"][:n]
        if pattern.name.startswith("ZIGZAG_") or pattern.name.startswith("FLAT_"):
            return ["a", "b", "c"][:n]
        return []


class LogicRules:
    @staticmethod
    def expected(pattern: PatternName, cls: ClassificationResult) -> Dict[str, float]:
        if cls.wave_class is WaveClass.IMPULSIVE:
            if cls.overlap_rule and cls.overlap_rule.startswith("terminal"):
                return {"min_retrace": 1.0, "max_retrace": 1.0, "time_ratio": 0.50}
            return {"min_retrace": 0.618, "max_retrace": 1.0, "time_ratio": 1.0}
        rating = abs(PowerRatings.TABLE.get(pattern, 0))
        return {"min_retrace": 0.0, "max_retrace": 0.70 if rating >= 3 else 0.80 if rating >= 2 else 1.0, "time_ratio": 1.0}

    @staticmethod
    def validate(pattern: PatternName, cls: ClassificationResult, completed_group: List[WaveSegment], next_segments: Optional[List[WaveSegment]]) -> Tuple[Status, Dict[str, Any], str]:
        if not next_segments:
            return Status.BLOCKED, {}, "Following price action is required for post-constructive confirmation."
        start = completed_group[0].start_price
        end = completed_group[-1].end_price
        span = abs(end - start)
        if span <= 0:
            return Status.BLOCKED, {}, "Completed pattern has zero net price span; retracement cannot be measured."
        nxt = next_segments[0]
        retrace = abs(nxt.end_price - end) / span
        exp = LogicRules.expected(pattern, cls)
        passed = exp["min_retrace"] - 1e-9 <= retrace <= exp["max_retrace"] + 1e-9
        detail = {"observed_retrace": retrace, **exp, "pass": passed}
        return (Status.CERTIFIED if passed else Status.FAILED), detail, "Post-pattern retracement within expected bounds." if passed else "Post-pattern retracement outside expected bounds."


class NeowaveFullCertifier:
    """Governed L1-L16 certifier.

    Certification requires an explicit completed 3/5-segment window, timezone-aware
    source timestamps, hash-bound chart calibration, source-bound channel evidence
    or an explicit not-applicable finding, and hash-bound following-price evidence.
    It does not auto-select a latest window and never promotes SDE to canonical.
    """

    def __init__(
        self,
        prices: Sequence[float],
        times: Optional[Sequence[Any]] = None,
        price_per_bar: Optional[float] = None,
        proportion_mode: str = "range_normalized",
        apply_neutrality: bool = True,
        segment_start: Optional[int] = None,
        segment_count: Optional[int] = None,
        degree: Optional[DegreeTitle | str] = None,
        next_segments: Optional[Sequence[WaveSegment | Mapping[str, Any]]] = None,
        channel_geometry: Optional[Mapping[str, Any]] = None,
        previous_impulse_range: Optional[float] = None,
        enable_missing_waves: bool = True,
        enable_emulation: bool = True,
        enable_possibilities: bool = True,
        enable_label_patch: bool = True,
        proposed_label_changes: Optional[Sequence[Tuple[int, str, str]]] = None,
        label_patch_trigger: str = "neely_localized_relabel",
        localized_label_evidence_input: Optional[Mapping[str, Any]] = None,
        localized_label_candidate_id: Optional[str] = None,
        localized_label_candidate_identity_sha256: Optional[str] = None,
        aspect2_context_evidence: Optional[Mapping[str, Mapping[str, Any]]] = None,
        aspect2_segment_boundaries: Optional[Mapping[str, Any]] = None,
        neutrality_ch2_bundle: Optional[Mapping[str, Any]] = None,
        neutrality_sde_evidence: Optional[Mapping[str, Any]] = None,
        neutrality_measurement_inputs: Optional[Mapping[str, Mapping[str, Any]]] = None,
        aspect2_source_engine_inputs: Optional[Mapping[str, Mapping[str, Any]]] = None,
        calibration_evidence: Optional[Mapping[str, Any]] = None,
        next_segment_evidence: Optional[Mapping[str, Any]] = None,
        missing_wave_evidence_input: Optional[Mapping[str, Any]] = None,
        missing_wave_trust_roots: Optional[Mapping[str, Any]] = None,
        missing_wave_candidate_id: Optional[str] = None,
        missing_wave_identity_sha256: Optional[str] = None,
    ):
        self.prices = np.asarray(prices, dtype=float)
        self.times_input = times
        self.calibration_evidence = deepcopy(dict(calibration_evidence or {}))
        self.next_segment_evidence = deepcopy(dict(next_segment_evidence or {}))
        self.missing_wave_evidence_input = deepcopy(dict(missing_wave_evidence_input)) if isinstance(missing_wave_evidence_input, Mapping) else None
        # Deprecated compatibility input: L17 obtains authority only from the
        # contract module's release-pinned trust-root file. Never retain caller roots.
        self.missing_wave_trust_roots = None
        self.missing_wave_candidate_id = missing_wave_candidate_id
        self.missing_wave_identity_sha256 = missing_wave_identity_sha256
        self.input_series_sha256 = self._input_series_hash(self.prices, times)
        self.segment_start = segment_start
        self.segment_count = segment_count
        self.degree_input = degree
        self.next_segments_input = deepcopy(list(next_segments or []))
        self.channel_geometry = deepcopy(dict(channel_geometry or {}))
        self.previous_impulse_range = float(previous_impulse_range) if previous_impulse_range is not None else None
        raw_price_scale = self.calibration_evidence.get("chart_price_scale_px_per_unit")
        raw_time_scale = self.calibration_evidence.get("chart_time_scale_px_per_unit")
        safe_price_scale = self._safe_positive_float(raw_price_scale)
        safe_time_scale = self._safe_positive_float(raw_time_scale)
        if price_per_bar is None and safe_price_scale and safe_time_scale:
            price_per_bar = safe_time_scale / safe_price_scale
            proportion_mode = "calibrated"
        self.enable_missing_waves = bool(enable_missing_waves)
        self.enable_emulation = bool(enable_emulation)
        self.enable_possibilities = bool(enable_possibilities)
        self.enable_label_patch = bool(enable_label_patch)
        self.proposed_label_changes = [tuple(x) for x in (proposed_label_changes or [])]
        # Deprecated free-form trigger text is retained for call compatibility only;
        # L20 authority comes exclusively from the signed CH12-LPLC evidence contract.
        self.label_patch_trigger = "IGNORED_CALLER_TRIGGER_TEXT"
        self.localized_label_evidence_input = deepcopy(dict(localized_label_evidence_input)) if isinstance(localized_label_evidence_input, Mapping) else None
        self.localized_label_candidate_id = localized_label_candidate_id
        self.localized_label_candidate_identity_sha256 = localized_label_candidate_identity_sha256
        self.engine = NeelyMonowaveEvidenceEngine(
            prices=prices,
            times=times,
            price_per_bar=price_per_bar,
            proportion_mode=proportion_mode,
            detect_neutrality=apply_neutrality,
            require_geometry_for_aspect2=True,
            chart_price_scale_px_per_unit=safe_price_scale,
            chart_time_scale_px_per_unit=safe_time_scale,
            aspect2_context_evidence=deepcopy(dict(aspect2_context_evidence or {})),
            aspect2_segment_boundaries=deepcopy(dict(aspect2_segment_boundaries or {})),
            ch2_bundle=deepcopy(dict(neutrality_ch2_bundle)) if isinstance(neutrality_ch2_bundle, Mapping) else None,
            sde_evidence=deepcopy(dict(neutrality_sde_evidence)) if isinstance(neutrality_sde_evidence, Mapping) else None,
            neutrality_measurement_inputs=deepcopy(dict(neutrality_measurement_inputs or {})),
            aspect2_source_engine_inputs=deepcopy(dict(aspect2_source_engine_inputs or {})),
        )
        self._calibration_validation = self._validate_calibration_evidence()
        self._next_evidence_validation = self._validate_next_segment_evidence()
        self._channel_evidence_validation = self._validate_channel_evidence(channel_geometry)
        self.audit: List[CertificationAudit] = []
        self.candidates: List[CandidateEvaluation] = []
        self.certified: List[CertifiedWave] = []
        self.final_status: CertificationLevel = CertificationLevel.INSUFFICIENT
        self.selected_candidate_id: Optional[str] = None
        self.blocked: List[str] = []

    @staticmethod
    def _safe_positive_float(value: Any) -> Optional[float]:
        try:
            result = float(value)
            return result if math.isfinite(result) and result > 0 else None
        except Exception:
            return None

    @staticmethod
    def _input_series_hash(prices: np.ndarray, times: Optional[Sequence[Any]]) -> str:
        rows = []
        if times is None or len(times) != len(prices):
            return hashlib.sha256(json.dumps({"prices": [float(x) for x in prices], "times": None}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        for i, (price, raw_time) in enumerate(zip(prices, times)):
            try:
                ts = pd.Timestamp(raw_time)
                if ts.tzinfo is None:
                    return ""
                ts = ts.tz_convert("UTC")
                rows.append([i, float(price), ts.isoformat()])
            except Exception:
                return ""
        return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def _validate_calibration_evidence(self) -> Dict[str, Any]:
        ev = self.calibration_evidence
        required = {"schema", "status", "series_sha256", "chart_price_scale_px_per_unit",
                    "chart_time_scale_px_per_unit", "source_reference"}
        missing = sorted(required - set(ev))
        if missing:
            return {"status": "BLOCKED", "reason": "CALIBRATION_EVIDENCE_FIELDS_MISSING", "missing": missing}
        if ev.get("schema") != "NEOWAVE_CHART_CALIBRATION_EVIDENCE_V1" or str(ev.get("status")).upper() != "PASS":
            return {"status": "BLOCKED", "reason": "CALIBRATION_SCHEMA_OR_STATUS_INVALID"}
        if not self.input_series_sha256 or ev.get("series_sha256") != self.input_series_sha256:
            return {"status": "BLOCKED", "reason": "CALIBRATION_SERIES_HASH_MISMATCH"}
        if not str(ev.get("source_reference") or "").strip():
            return {"status": "BLOCKED", "reason": "CALIBRATION_SOURCE_REFERENCE_MISSING"}
        try:
            price_scale = float(ev["chart_price_scale_px_per_unit"])
            time_scale = float(ev["chart_time_scale_px_per_unit"])
        except Exception:
            return {"status": "BLOCKED", "reason": "CALIBRATION_SCALES_INVALID"}
        if not (math.isfinite(price_scale) and math.isfinite(time_scale) and price_scale > 0 and time_scale > 0):
            return {"status": "BLOCKED", "reason": "CALIBRATION_SCALES_NONPOSITIVE"}
        derived = time_scale / price_scale
        if self.engine.price_per_bar is not None and not math.isclose(float(self.engine.price_per_bar), derived, rel_tol=1e-9, abs_tol=1e-12):
            return {"status": "BLOCKED", "reason": "PRICE_PER_BAR_DOES_NOT_MATCH_AXIS_CALIBRATION"}
        if self.engine.proportion_mode != "calibrated":
            return {"status": "BLOCKED", "reason": "ENGINE_NOT_IN_CALIBRATED_PROPORTION_MODE"}
        return {"status": "PASS", "series_sha256": self.input_series_sha256,
                "chart_price_scale_px_per_unit": price_scale,
                "chart_time_scale_px_per_unit": time_scale,
                "derived_price_per_bar": derived, "source_reference": ev["source_reference"]}

    def _validate_channel_evidence(self, raw: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
        ev = dict(raw or {})
        if ev.get("schema") == "NEOWAVE_CHANNEL_NOT_APPLICABLE_EVIDENCE_V1":
            if (ev.get("series_sha256") == self.input_series_sha256 and
                str(ev.get("source_reference") or "").strip() and str(ev.get("reason") or "").strip()):
                return {"status": "NOT_APPLICABLE", "reason": ev["reason"], "source_reference": ev["source_reference"]}
            return {"status": "BLOCKED", "reason": "CHANNEL_NA_EVIDENCE_INVALID"}
        required = {"schema", "status", "series_sha256", "source_reference", "upper_boundary_points", "lower_boundary_points"}
        if required - set(ev):
            return {"status": "BLOCKED", "reason": "CHANNEL_GEOMETRY_EVIDENCE_INCOMPLETE", "missing": sorted(required - set(ev))}
        if ev.get("schema") != "NEOWAVE_CHANNEL_GEOMETRY_EVIDENCE_V1" or str(ev.get("status")).upper() != "PASS":
            return {"status": "BLOCKED", "reason": "CHANNEL_GEOMETRY_SCHEMA_OR_STATUS_INVALID"}
        if ev.get("series_sha256") != self.input_series_sha256 or not str(ev.get("source_reference") or "").strip():
            return {"status": "BLOCKED", "reason": "CHANNEL_GEOMETRY_PROVENANCE_MISMATCH"}
        def points(name: str) -> Optional[list[tuple[int, float]]]:
            raw_points = ev.get(name)
            if not isinstance(raw_points, list) or len(raw_points) < 2:
                return None
            out = []
            for point in raw_points:
                if not isinstance(point, Mapping) or "index" not in point or "price" not in point:
                    return None
                idx, price = int(point["index"]), float(point["price"])
                if idx < 0 or idx >= len(self.prices) or not math.isfinite(price):
                    return None
                if not math.isclose(price, float(self.prices[idx]), rel_tol=1e-9, abs_tol=1e-8):
                    return None
                out.append((idx, price))
            if out != sorted(out, key=lambda x: x[0]) or len({x[0] for x in out}) != len(out):
                return None
            return out
        upper, lower = points("upper_boundary_points"), points("lower_boundary_points")
        if upper is None or lower is None:
            return {"status": "BLOCKED", "reason": "CHANNEL_BOUNDARY_ANCHORS_NOT_SOURCE_VERIFIABLE"}
        overlap_start = max(upper[0][0], lower[0][0])
        overlap_end = min(upper[-1][0], lower[-1][0])
        if overlap_end <= overlap_start:
            return {"status": "BLOCKED", "reason": "CHANNEL_BOUNDARIES_HAVE_NO_SHARED_INDEX_DOMAIN"}
        def line_at(anchors: list[tuple[int, float]], x: int) -> float:
            for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
                if x0 <= x <= x1:
                    return y0 + (y1 - y0) * ((x - x0) / (x1 - x0))
            raise ValueError("index outside anchor domain")
        for x in range(overlap_start, overlap_end + 1):
            if line_at(upper, x) <= line_at(lower, x):
                return {"status": "FAILED", "reason": "CHANNEL_BOUNDARIES_CROSS_OR_INVERT", "index": x}
        return {"status": "PASS", "series_sha256": self.input_series_sha256,
                "source_reference": ev["source_reference"],
                "upper_boundary_points": upper, "lower_boundary_points": lower,
                "validated_index_domain": [overlap_start, overlap_end]}

    def _validate_next_segment_evidence(self) -> Dict[str, Any]:
        ev = self.next_segment_evidence
        items = self.next_segments_input
        if not items:
            return {"status": "BLOCKED", "reason": "FOLLOWING_PRICE_ACTION_MISSING"}
        if ev.get("schema") != "NEOWAVE_NEXT_SEGMENT_EVIDENCE_V1" or ev.get("series_sha256") != self.input_series_sha256:
            return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_EVIDENCE_SCHEMA_OR_SERIES_HASH_INVALID"}
        refs = ev.get("segments")
        if not isinstance(refs, list) or len(refs) != len(items):
            return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_EVIDENCE_COUNT_MISMATCH"}
        if not str(ev.get("source_reference") or "").strip() or self.times_input is None:
            return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_SOURCE_REFERENCE_OR_TIMES_MISSING"}
        normalized_times = [pd.Timestamp(x).tz_convert("UTC") for x in self.times_input]
        checked = []
        for raw_item, ref in zip(items, refs):
            if not isinstance(ref, Mapping) or not str(ref.get("source_reference") or "").strip():
                return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_ITEM_SOURCE_REFERENCE_MISSING"}
            try:
                segment = self._normalize_external_segment(raw_item)
                sidx, eidx = int(segment.start_idx), int(segment.end_idx)
                if sidx < 0 or eidx >= len(self.prices) or eidx <= sidx:
                    return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_INDEX_OUT_OF_RANGE"}
                if not math.isclose(float(segment.start_price), float(self.prices[sidx]), rel_tol=1e-9, abs_tol=1e-8):
                    return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_START_PRICE_MISMATCH"}
                if not math.isclose(float(segment.end_price), float(self.prices[eidx]), rel_tol=1e-9, abs_tol=1e-8):
                    return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_END_PRICE_MISMATCH"}
                if not all((pd.Timestamp(ref.get("start_time")).tzinfo is not None,
                            pd.Timestamp(ref.get("end_time")).tzinfo is not None)):
                    return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_TIMESTAMPS_NOT_TIMEZONE_AWARE"}
                if pd.Timestamp(ref["start_time"]).tz_convert("UTC") != normalized_times[sidx] or pd.Timestamp(ref["end_time"]).tz_convert("UTC") != normalized_times[eidx]:
                    return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_TIMESTAMP_SOURCE_MISMATCH"}
                if int(ref.get("start_idx", -1)) != sidx or int(ref.get("end_idx", -1)) != eidx:
                    return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_INDEX_EVIDENCE_MISMATCH"}
                checked.append({"start_idx": sidx, "end_idx": eidx, "source_reference": ref["source_reference"]})
            except Exception as exc:
                return {"status": "BLOCKED", "reason": "NEXT_SEGMENT_EVIDENCE_INVALID", "error": type(exc).__name__}
        return {"status": "PASS", "series_sha256": self.input_series_sha256,
                "source_reference": ev["source_reference"], "segments": checked}

    def run(self) -> "NeowaveFullCertifier":
        self.audit.clear()
        self.candidates.clear()
        self.certified.clear()
        self.blocked.clear()
        self._l1_validate_input()
        if self._stage_blocked("L1"):
            self.final_status = CertificationLevel.BLOCKED
            return self

        try:
            self.engine.observe()
        except Exception as exc:
            self.audit.append(CertificationAudit("L1", Status.FAILED, "DIRECT", f"Evidence engine failed: {exc}"))
            self.final_status = CertificationLevel.FAILED
            return self

        self._audit_l2_l4()
        groups = self._select_groups(self.engine.adjusted_waves)
        if self._stage_blocked("L5"):
            self.final_status = CertificationLevel.BLOCKED
            return self
        if not groups:
            self.audit.append(CertificationAudit("L5", Status.INSUFFICIENT, "DIRECT", "No completed explicit 3/5-segment group available."))
            self.final_status = CertificationLevel.INSUFFICIENT
            return self

        for cid, start, group in groups:
            candidate = self._evaluate_candidate(cid, start, group)
            self._apply_completion_layers(candidate)
            candidate.final_status = self._candidate_final_status(candidate)
            # CandidateEvaluation is never a certification authority.
            candidate.certifying = False
            self.candidates.append(candidate)

        cert_candidates = [c for c in self.candidates if self._eligible_for_final(c)]
        if len(cert_candidates) == 1:
            selected = cert_candidates[0]
            self.selected_candidate_id = selected.candidate_id
            self.certified = [self._final_gate(selected)]
            self.final_status = CertificationLevel.CERTIFIED
        elif len(cert_candidates) > 1:
            self.selected_candidate_id = None
            self.blocked.append("MULTIPLE_CERTIFIABLE_CANDIDATES")
            self.final_status = CertificationLevel.BLOCKED
        elif any(c.final_status is CertificationLevel.FAILED for c in self.candidates):
            self.final_status = CertificationLevel.FAILED
        elif any(c.final_status is CertificationLevel.BLOCKED for c in self.candidates):
            self.final_status = CertificationLevel.BLOCKED
        else:
            self.final_status = CertificationLevel.PARTIAL
        return self

    # ------------------------------------------------------------------
    # L1
    # ------------------------------------------------------------------
    def _l1_validate_input(self) -> None:
        errors: List[str] = []
        if self.prices.ndim != 1 or len(self.prices) < 2:
            errors.append("Need >=2 one-price-per-time-unit observations.")
        if not np.isfinite(self.prices).all() if self.prices.size else True:
            errors.append("Non-finite price detected.")
        if self.times_input is not None and len(self.times_input) != len(self.prices):
            errors.append("times length must equal prices length.")
        if self.times_input is None:
            errors.append("Timezone-aware source timestamps are required for certification.")
        elif len(self.times_input) != len(self.prices):
            pass
        elif len(self.times_input) > 0:
            raw = list(self.times_input)
            parsed_values = []
            for value in raw:
                try:
                    stamp = pd.Timestamp(value)
                    if stamp.tzinfo is None:
                        errors.append("Timezone-naive source timestamp is not admissible.")
                        break
                    parsed_values.append(stamp.tz_convert("UTC"))
                except Exception:
                    errors.append("Unparseable timestamp detected.")
                    break
            if parsed_values:
                parsed = pd.DatetimeIndex(parsed_values)
                if not parsed.is_monotonic_increasing:
                    errors.append("Chronology is not monotonic increasing.")
                if parsed.has_duplicates:
                    errors.append("Duplicate source timestamps are not admissible.")
        if errors:
            self.blocked.extend([f"L1:{x}" for x in errors])
            self.audit.append(CertificationAudit("L1", Status.BLOCKED, "DIRECT", "; ".join(errors), certifying=False))
        else:
            self.audit.append(CertificationAudit("L1", Status.CERTIFIED, "DIRECT", "Input validation passed.", certifying=False))

    def _stage_blocked(self, stage: str) -> bool:
        return any(a.stage == stage and a.status is Status.BLOCKED for a in self.audit)

    # ------------------------------------------------------------------
    # L2-L4
    # ------------------------------------------------------------------
    def _audit_l2_l4(self) -> None:
        self.audit.append(CertificationAudit("L2", Status.CERTIFIED, "DIRECT", f"{len(self.engine.raw_waves)} deterministic raw monowaves."))
        l3_status = Status.CERTIFIED if self._calibration_validation.get("status") == "PASS" else Status.BLOCKED
        detail = json.dumps({"mode": self.engine.proportion_mode, "price_per_bar": self.engine.price_per_bar,
            "calibration": self.engine.calibration_status, "evidence": self._calibration_validation}, sort_keys=True, default=str)
        self.audit.append(CertificationAudit("L3", l3_status, "DIRECT" if l3_status is Status.CERTIFIED else "INFERRED", detail, dependencies=[] if l3_status is Status.CERTIFIED else ["chart_aspect_ratio"], certifying=False))
        if l3_status is Status.BLOCKED:
            self.blocked.append("L3_EXPLICIT_HASH_BOUND_CHART_CALIBRATION_REQUIRED")
        l4_status = Status.BLOCKED if self.engine.blocked_zones else Status.CERTIFIED
        l4_detail = f"adjusted={len(self.engine.adjusted_waves)}; blocked_zones={len(self.engine.blocked_zones)}"
        self.audit.append(CertificationAudit("L4", l4_status, "ASPECT1/ASPECT2", l4_detail, dependencies=["visual_geometry"] if self.engine.blocked_zones else []))
        if self.engine.blocked_zones:
            self.blocked.append("L4_ASPECT2_VISUAL_GEOMETRY_REQUIRED")

    # ------------------------------------------------------------------
    # L5
    # ------------------------------------------------------------------
    def _select_groups(self, waves: List[Any]) -> List[Tuple[str, int, List[WaveSegment]]]:
        converted = [self._convert_monowave(w) for w in waves]
        n = len(converted)
        if self.segment_count not in (3, 5) or self.segment_start is None:
            self.audit.append(CertificationAudit("L5", Status.BLOCKED, "CONFIG",
                "Explicit segment_start and segment_count (3 or 5) are mandatory; automatic latest-window selection is prohibited."))
            self.blocked.append("L5_EXPLICIT_STRUCTURAL_WINDOW_REQUIRED")
            return []
        if self.segment_start < 0 or self.segment_start + self.segment_count > n:
            self.audit.append(CertificationAudit("L5", Status.INSUFFICIENT, "DIRECT", "Requested explicit segment window is unavailable."))
            return []
        group = converted[self.segment_start:self.segment_start + self.segment_count]
        if any(group[i].end_idx != group[i+1].start_idx or not math.isclose(group[i].end_price, group[i+1].start_price, rel_tol=1e-9, abs_tol=1e-8)
               for i in range(len(group)-1)):
            self.audit.append(CertificationAudit("L5", Status.BLOCKED, "DIRECT", "Explicit segment window is not a connected endpoint chain."))
            self.blocked.append("L5_SEGMENT_CHAIN_DISCONNECTED")
            return []
        self.audit.append(CertificationAudit("L5", Status.CANDIDATE, "DIRECT", f"Explicit group {self.segment_start}:{self.segment_start+self.segment_count}."))
        return [(f"G{self.segment_start+1}-{self.segment_start+self.segment_count}", self.segment_start, group)]

    # ------------------------------------------------------------------
    # Candidate evaluation L6-L16
    # ------------------------------------------------------------------
    def _evaluate_candidate(self, cid: str, start: int, group: List[WaveSegment]) -> CandidateEvaluation:
        cls = NeelyClassifySkill([s.to_classifier() for s in group]).classify()
        # The upstream structural-classifier may report its own class-level
        # eligibility, but this full certifier deliberately owns the sole final
        # certification authority. Never propagate that flag across the boundary.
        upstream_class_certifying = bool(cls.certifying)
        cls.certifying = False
        candidate = CandidateEvaluation(candidate_id=cid, start_segment=start, segment_count=len(group), segments=deepcopy(group), classification=cls)

        if len(group) == 3 and cls.wave_class is StructuralWaveClass.CORRECTIVE:
            l6 = Status.CERTIFIED
        elif cls.essential_rules_failed:
            l6 = Status.FAILED
        else:
            l6 = Status.CERTIFIED
        candidate.audits.append(CertificationAudit("L6", l6, "DIRECT", f"Essential construction classification completed; upstream_class_certifying={upstream_class_certifying}."))
        if len(group) == 3 and cls.wave_class is StructuralWaveClass.CORRECTIVE:
            l7 = Status.CERTIFIED
            extension_detail = "Not applicable to 3-segment Corrective classification."
        elif cls.extension_rule_passed is False:
            l7 = Status.FAILED
            extension_detail = f"extension={cls.extension_rule_passed}; exception={cls.extension_exception}"
        elif cls.extension_rule_passed is True:
            l7 = Status.PROVISIONAL if cls.extension_exception else Status.CERTIFIED
            extension_detail = f"extension={cls.extension_rule_passed}; exception={cls.extension_exception}"
        else:
            l7 = Status.BLOCKED
            extension_detail = f"extension={cls.extension_rule_passed}; exception={cls.extension_exception}"
        candidate.audits.append(CertificationAudit("L7", l7, "DIRECT", extension_detail))

        if len(group) == 3:
            l8 = Status.CERTIFIED if cls.alternation_present is True else Status.FAILED
        else:
            l8 = Status.CERTIFIED if cls.overlap_rule is not None and cls.alternation_present is not None else Status.BLOCKED
        candidate.audits.append(CertificationAudit("L8", l8, "DIRECT", f"overlap={cls.overlap_rule}; alternation={cls.alternation_present}; equality={cls.equality_relationship}"))

        pattern, pattern_status, pattern_detail = PatternNamer.name(candidate.segments, cls)
        if cls.wave_class is StructuralWaveClass.IMPULSIVE and pattern is not PatternName.UNKNOWN:
            pattern_status = Status.CERTIFIED
        candidate.pattern_name = pattern
        candidate.pattern_status = pattern_status
        if len(group) == 3 and cls.wave_class is StructuralWaveClass.CORRECTIVE:
            pattern_status, pattern_detail = self._validate_three_segment_pattern(pattern, candidate.segments)
            candidate.pattern_status = pattern_status
            candidate.audits.append(CertificationAudit("L9", pattern_status, "INFERRED", pattern_detail, dependencies=["larger_degree_context"] if pattern.name.startswith("ZIGZAG_") else []))
        else:
            candidate.audits.append(CertificationAudit("L9", pattern_status, "INFERRED", pattern_detail, dependencies=["larger_degree_context"] if len(group) == 3 else []))

        candidate.fibonacci = FibonacciEngine.pattern_relationships(pattern, candidate.segments)
        candidate.audits.append(CertificationAudit("L10", Status.CERTIFIED, "INFERRED", json.dumps(candidate.fibonacci, sort_keys=True, default=str)))

        if self._channel_evidence_validation.get("status") in {"PASS", "NOT_APPLICABLE"}:
            candidate.channeling = {"status": self._channel_evidence_validation["status"],
                                    "evidence": deepcopy(self._channel_evidence_validation)}
            l11 = Status.CERTIFIED
        else:
            candidate.channeling = {"status": Status.BLOCKED.value,
                                    "candidate_geometry": Channeling.range_channel(candidate.segments),
                                    "evidence_validation": deepcopy(self._channel_evidence_validation)}
            l11 = Status.BLOCKED
        candidate.audits.append(CertificationAudit("L11", l11, "INFERRED", json.dumps(candidate.channeling, sort_keys=True, default=str), dependencies=["chart_geometry"] if l11 is Status.BLOCKED else []))

        candidate.power = PowerRatings.implication(pattern)
        candidate.audits.append(CertificationAudit("L12", Status.CERTIFIED, "INFERRED", f"power={candidate.power.power_rating:+d}"))

        local_class = WaveClass.IMPULSIVE if cls.wave_class is StructuralWaveClass.IMPULSIVE else WaveClass.CORRECTIVE if cls.wave_class is StructuralWaveClass.CORRECTIVE else WaveClass.INDETERMINATE
        candidate.structure_label = Compaction.base_structure(local_class)
        candidate.complexity = Compaction.complexity(candidate.segments)
        candidate.audits.append(CertificationAudit("L13", Status.CERTIFIED, "INFERRED", f"base={candidate.structure_label}; complexity={candidate.complexity}"))

        candidate.degree, l14, degree_detail = DegreeAssigner.derive(candidate.segments, self.degree_input)
        candidate.audits.append(CertificationAudit("L14", l14, "DIRECT" if self.degree_input is not None else "INFERRED", degree_detail))

        candidate.progress_labels = ProgressLabels.assign(pattern, len(candidate.segments))
        l15 = Status.CERTIFIED if len(candidate.progress_labels) == len(candidate.segments) else Status.BLOCKED
        candidate.audits.append(CertificationAudit("L15", l15, "INFERRED", f"labels={candidate.progress_labels}"))

        next_segments = [self._normalize_external_segment(x) for x in self.next_segments_input]
        l16, l16_detail, l16_note = LogicRules.validate(pattern, cls, candidate.segments, next_segments)
        if self._next_evidence_validation.get("status") != "PASS":
            l16 = Status.BLOCKED
            l16_note = "Following-price evidence is not bound to the exact source series."
            l16_detail = deepcopy(self._next_evidence_validation)
        candidate.post_pattern_status = l16
        candidate.audits.append(CertificationAudit("L16", l16, "DIRECT" if l16 is Status.CERTIFIED else "BLOCKED", l16_note + (f" {l16_detail}" if l16_detail else ""), dependencies=["following_price_action_source_provenance"] if l16 is Status.BLOCKED else []))

        candidate.final_status = self._candidate_final_status(candidate)
        candidate.certifying = candidate.final_status is CertificationLevel.CERTIFIED
        # Absolute safety: candidate evaluation can never mutate the final flag.
        candidate.certifying = False
        return candidate

    def _apply_completion_layers(self, candidate: CandidateEvaluation) -> None:
        """Run L17-L20 as non-certifying completion/ambiguity layers."""
        # L17 Missing Waves
        if self.enable_missing_waves:
            expected = candidate.pattern_name if candidate.pattern_name is not PatternName.UNKNOWN else (
                PatternName.TRENDING_IMPULSE if candidate.classification.wave_class is StructuralWaveClass.IMPULSIVE
                else PatternName.UNKNOWN
            )
            mw = MissingWaveDetector.detect(
                candidate.segments, expected,
                evidence_input=self.missing_wave_evidence_input,
                expected_source_series_sha256=self.input_series_sha256,
                source_times=self.times_input,
                expected_candidate_id=self.missing_wave_candidate_id,
                expected_identity_sha256=self.missing_wave_identity_sha256,
            )
            candidate.missing_wave_report = mw
            if mw.severity == "MISSING":
                l17 = Status.BLOCKED
                detail = f"{mw.observed_data_points} source points lie above 50% but below the {mw.minimum_data_points}-point minimum; missing wave is strongly indicated if labels are valid."
            elif mw.severity == "TIGHT":
                l17 = Status.BLOCKED
                detail = f"{mw.observed_data_points} source points remain below 2× the {mw.minimum_data_points}-point minimum; missing-wave possibility remains open."
            elif mw.severity == "UNDETERMINED":
                l17 = Status.BLOCKED
                detail = "Data density could not be determined."
            elif candidate.pattern_name is PatternName.UNKNOWN:
                l17 = Status.BLOCKED
                detail = "Expected pattern is unresolved; missing-wave minimum is not certifiable."
            elif mw.possibility_open is False and mw.state.startswith("REJECTED_"):
                l17 = Status.CERTIFIED
                detail = f"Missing-wave hypothesis eliminated at the shared source boundary (≤50% or ≥2× {mw.minimum_data_points})."
            else:
                l17 = Status.BLOCKED
                detail = "Missing-wave possibility is not explicitly eliminated by the shared Chapter 12 policy."
            candidate.audits.append(CertificationAudit("L17", l17, "DIRECT", detail, dependencies=["data_density"] if l17 is Status.BLOCKED else []))
        else:
            candidate.audits.append(CertificationAudit("L17", Status.BLOCKED, "CONFIG", "Missing-wave layer disabled; no certification through L20.", dependencies=["L17_enabled"]))

        # L18 Emulation
        if self.enable_emulation:
            em = EmulationDetector.detect(candidate.segments, candidate.classification, candidate.pattern_name)
            candidate.emulation_report = em
            if em.suspected and em.confidence in {"STRONG", "DEFINITE"}:
                candidate.audits.append(CertificationAudit("L18", Status.BLOCKED, "INFERRED", f"Emulation suspected: {em.apparent_pattern} -> {em.actual_pattern}.", dependencies=["downstream_complex_structure_validation"]))
            elif em.suspected:
                candidate.audits.append(CertificationAudit("L18", Status.PROVISIONAL, "INFERRED", f"Weak emulation signal: {em.apparent_pattern} -> {em.actual_pattern}."))
            else:
                candidate.audits.append(CertificationAudit("L18", Status.CERTIFIED, "INFERRED", "No documented emulation trigger fired."))
        else:
            candidate.audits.append(CertificationAudit("L18", Status.BLOCKED, "CONFIG", "Emulation layer disabled; no certification through L20.", dependencies=["L18_enabled"]))

        # L19 Expansion of Possibilities
        if self.enable_possibilities:
            rep = PossibilityExpander.expand(candidate.segments, candidate.classification, candidate.pattern_name, candidate.emulation_report)
            candidate.possibility_report = rep
            if rep.ambiguity_severity == "HIGH":
                l19 = Status.BLOCKED
            elif rep.ambiguity_severity == "MEDIUM":
                l19 = Status.PROVISIONAL
            else:
                l19 = Status.CERTIFIED
            detail = f"severity={rep.ambiguity_severity}; candidates={len(rep.candidates)}"
            candidate.audits.append(CertificationAudit("L19", l19, "INFERRED", detail, dependencies=["downstream_confirmation"] if l19 is not Status.CERTIFIED else []))
        else:
            candidate.audits.append(CertificationAudit("L19", Status.BLOCKED, "CONFIG", "Possibility expansion disabled; no certification through L20.", dependencies=["L19_enabled"]))

        # L20 Localized Progress Label Changes. A requested relabel is not
        # approved by a caller string or by an empty failed-rules list. The
        # exact candidate, OHLC series, pivot event and degree transition must
        # be authenticated by the pinned CH6 provider/adjudicator roots, then
        # every previously passed impulse Essential Rule is recomputed.
        if self.enable_label_patch:
            patches = ProgressLabelPatcher.patch_proposed(
                candidate, self.proposed_label_changes, self.label_patch_trigger)
            if not self.proposed_label_changes:
                candidate.label_patches = []
                candidate.label_patch_report = {
                    "status": "NO_CHANGE", "reason": "NO_LOCALIZED_LABEL_CHANGE_REQUESTED",
                    "base_structure_preserved": True, "replayed_rule_ids": [],
                    "final_lock_permitted": False, "certification_authority": "NONE"}
                l20 = Status.CERTIFIED
                detail = "No localized relabel requested; existing structure preserved."
            else:
                expected_context = self._localized_label_expected_context(candidate, patches)
                evidence = validate_localized_label_evidence_input(
                    self.localized_label_evidence_input, expected_context=expected_context)
                patched, patches, replay_report = ProgressLabelPatcher.authorize_after_authenticated_replay(
                    candidate, patches, evidence)
                if replay_report.get("status") == "PASS":
                    degree_transition = expected_context.get("degree_transition") or {}
                    degree_idx = degree_transition.get("segment_index")
                    next_degree = DegreeAssigner.parse(degree_transition.get("to_degree"))
                    if (isinstance(degree_idx, int) and 0 <= degree_idx < len(patched.segments)
                            and next_degree is not None):
                        # Chapter 12's concrete new-high example moves the final
                        # monowave down one Degree while relabeling 5 -> 1.
                        patched.segments[degree_idx].degree = next_degree
                    else:
                        replay_report["status"] = "UNTESTABLE"
                        replay_report["reason"] = "SOURCE_REQUIRED_NEXT_SMALLER_DEGREE_TRANSITION_UNAVAILABLE"
                        for patch in patches:
                            patch.audit_ok = False
                            patch.rejection_reasons.append("SOURCE_REQUIRED_NEXT_SMALLER_DEGREE_TRANSITION_UNAVAILABLE")
                        patched = deepcopy(candidate)
                candidate.label_patches = patches
                candidate.label_patch_report = replay_report
                if patches and all(p.audit_ok for p in patches) and replay_report.get("status") == "PASS":
                    candidate.progress_labels = list(patched.progress_labels)
                    candidate.segments = deepcopy(patched.segments)
                    l20 = Status.CERTIFIED
                    detail = "Authenticated Chapter 12 trigger verified; all previously passed applicable Essential Rules replayed and preserved."
                else:
                    l20 = Status.BLOCKED
                    detail = json.dumps(replay_report, sort_keys=True, default=str)
            candidate.audits.append(CertificationAudit(
                "L20", l20, "DIRECT" if l20 is Status.CERTIFIED else "BLOCKED", detail,
                dependencies=["authenticated_localized_label_trigger", "complete_essential_rule_replay"] if l20 is Status.BLOCKED else []))
        else:
            candidate.audits.append(CertificationAudit("L20", Status.BLOCKED, "CONFIG", "Localized-label layer disabled; no certification through L20.", dependencies=["L20_enabled"]))

    def _localized_label_expected_context(self, candidate: CandidateEvaluation,
                                          patches: Sequence[ProgressLabelPatch]) -> Dict[str, Any]:
        """Build caller-inaccessible expected bindings from this certifier run."""
        geometry = [{
            "start_idx": int(seg.start_idx), "end_idx": int(seg.end_idx),
            "start_price": float(seg.start_price), "end_price": float(seg.end_price),
            "direction": int(seg.direction),
        } for seg in candidate.segments]
        changes = [{"segment_index": int(p.segment_index), "old_label": p.old_label,
                    "new_label": p.new_label} for p in patches]
        series_rows = []
        if self.times_input is not None and len(self.times_input) == len(self.prices):
            for i, (price, raw_time) in enumerate(zip(self.prices, self.times_input)):
                try:
                    stamp = pd.Timestamp(raw_time)
                    if stamp.tzinfo is None:
                        series_rows = []
                        break
                    series_rows.append([i, float(price), stamp.tz_convert("UTC").isoformat()])
                except Exception:
                    series_rows = []
                    break
        cutoff = None
        if self.times_input is not None and len(self.times_input):
            try:
                ts = pd.Timestamp(self.times_input[-1])
                if ts.tzinfo is not None:
                    cutoff = ts.tz_convert("UTC").isoformat(timespec="microseconds").replace("+00:00", "Z")
            except Exception:
                cutoff = None
        degree_transition = None
        degree_values = [d.value for d in Neely.DEGREE_ORDER]
        current_degree = candidate.degree.value if candidate.degree is not None else None
        if len(patches) == 1 and current_degree in degree_values:
            pos = degree_values.index(current_degree)
            if pos > 0:
                degree_transition = {"segment_index": patches[0].segment_index,
                                     "from_degree": current_degree,
                                     "to_degree": degree_values[pos - 1]}
        return {
            "candidate_id": self.localized_label_candidate_id,
            "candidate_identity_sha256": self.localized_label_candidate_identity_sha256,
            "source_series_sha256": self.input_series_sha256,
            "series_rows": series_rows,
            "immutable_cutoff": cutoff,
            "structure_label": candidate.structure_label,
            "base_progress_labels": list(candidate.progress_labels),
            "segment_geometry": geometry,
            "proposed_changes": changes,
            "degree_transition": degree_transition,
            "terminal_segment": geometry[-1] if geometry else None,
        }


    def _validate_three_segment_pattern(self, pattern: PatternName, segs: List[WaveSegment]) -> Tuple[Status, str]:
        if pattern is PatternName.UNKNOWN:
            return Status.BLOCKED, "Corrective subtype could not be determined from the 3-segment geometry."
        a, b, c = segs
        if a.price_range <= 0:
            return Status.FAILED, "Wave-a has zero price range."
        b_ratio = b.price_range / a.price_range
        c_ratio = c.price_range / a.price_range
        if pattern.name.startswith("ZIGZAG_"):
            if self.previous_impulse_range is None:
                return Status.BLOCKED, "Zigzag certification requires the prior one-degree-larger impulse range for Z1."
            if a.price_range > 0.618 * self.previous_impulse_range + 1e-9:
                return Status.FAILED, f"Z1 failed: a/previous_impulse={a.price_range/self.previous_impulse_range:.3f}>0.618."
            if b_ratio < 0.01:
                return Status.FAILED, "Z2 failed: b retracement < 1% of a."
            if (c.end_price - a.end_price) * a.direction <= 0:
                return Status.FAILED, "Z3 failed: c does not move beyond the end of a."
            if b_ratio > 0.618 + 1e-9:
                return Status.BLOCKED, "Z5 condition triggered: b >61.8%; complex internal structure is required."
            if pattern is PatternName.ZIGZAG_TRUNCATED and c_ratio >= 0.618:
                return Status.FAILED, "Truncated-zigzag c threshold not satisfied."
            if pattern is PatternName.ZIGZAG_NORMAL and not (0.618 - 1e-9 <= c_ratio <= 1.618 + 1e-9):
                return Status.FAILED, "Normal-zigzag c/a range not satisfied."
            return Status.CERTIFIED, f"Zigzag rules passed: b/a={b_ratio:.3f}, c/a={c_ratio:.3f}."
        if pattern.name.startswith("FLAT_"):
            if b_ratio < 0.618 - 1e-9:
                return Status.FAILED, "F1 failed: b retraces less than 61.8% of a."
            if c_ratio < 0.382 - 1e-9:
                return Status.FAILED, "F2 failed: c is less than 38.2% of a."
            return Status.CERTIFIED, f"Flat essential rules passed: b/a={b_ratio:.3f}, c/a={c_ratio:.3f}."
        return Status.BLOCKED, "Pattern subtype requires additional visual or complex-structure context."

    def _candidate_final_status(self, c: CandidateEvaluation) -> CertificationLevel:
        if c.classification.wave_class is StructuralWaveClass.INDETERMINATE:
            return CertificationLevel.INSUFFICIENT
        if c.classification.wave_class is StructuralWaveClass.CORRECTIVE and c.segment_count == 5 and c.classification.essential_rules_failed:
            return CertificationLevel.DEFAULT_CORRECTIVE
        statuses = {a.stage: a.status for a in c.audits}
        if any(statuses.get(stage) is Status.FAILED for stage in ("L6", "L7", "L8", "L9", "L16")):
            return CertificationLevel.FAILED
        if any(statuses.get(stage) is Status.BLOCKED for stage in ("L6", "L7", "L8", "L9", "L10", "L11", "L12", "L13", "L14", "L15", "L16", "L17", "L18", "L20")):
            return CertificationLevel.BLOCKED
        if statuses.get("L19") is Status.BLOCKED:
            return CertificationLevel.PARTIAL
        if statuses.get("L18") is Status.PROVISIONAL or statuses.get("L19") is Status.PROVISIONAL:
            return CertificationLevel.PROVISIONAL
        global_statuses = {a.stage: a.status for a in self.audit}
        if any(global_statuses.get(stage) is Status.BLOCKED for stage in ("L1", "L2", "L3", "L4")):
            return CertificationLevel.BLOCKED
        if c.classification.certification.value == "PROVISIONAL":
            return CertificationLevel.PROVISIONAL
        if self._eligible_for_final(c):
            return CertificationLevel.CERTIFIED
        return CertificationLevel.PARTIAL

    def _eligible_for_final(self, c: CandidateEvaluation) -> bool:
        global_statuses = {a.stage: a.status for a in self.audit}
        candidate_statuses = {a.stage: a.status for a in c.audits}
        if any(global_statuses.get(stage) is not Status.CERTIFIED for stage in ("L1", "L2", "L3", "L4")):
            return False
        if any(candidate_statuses.get(stage) is not Status.CERTIFIED for stage in ("L6", "L7", "L8", "L9", "L10", "L11", "L12", "L13", "L14", "L15", "L16", "L17", "L18", "L20")):
            return False
        if candidate_statuses.get("L19") is not Status.CERTIFIED:
            return False
        if c.classification.wave_class is StructuralWaveClass.IMPULSIVE:
            if c.classification.certification.value != "CERTIFIED":
                return False
        elif c.classification.wave_class is StructuralWaveClass.CORRECTIVE:
            if c.segment_count != 3 or c.pattern_status is not Status.CERTIFIED:
                return False
            if c.classification.certification.value not in {"DEFAULT_CORRECTIVE", "CERTIFIED"}:
                return False
        else:
            return False
        return c.degree is not None

    def _final_gate(self, candidate: CandidateEvaluation) -> CertifiedWave:
        """The only method permitted to set certifying=True."""
        if candidate.degree is None:
            raise RuntimeError("FINAL_GATE_REQUIRES_DEGREE")
        global_statuses = {a.stage: a.status for a in self.audit}
        required_statuses = {a.stage: a.status for a in candidate.audits}
        if any(global_statuses.get(stage) is not Status.CERTIFIED for stage in ("L1", "L2", "L3", "L4")):
            raise RuntimeError("FINAL_GATE_GLOBAL_DEPENDENCY_NOT_CERTIFIED")
        if any(required_statuses.get(stage) is not Status.CERTIFIED for stage in ("L6", "L7", "L8", "L9", "L10", "L11", "L12", "L13", "L14", "L15", "L16", "L17", "L18", "L20")):
            raise RuntimeError("FINAL_GATE_DEPENDENCY_NOT_CERTIFIED")
        if required_statuses.get("L19") is not Status.CERTIFIED:
            raise RuntimeError("FINAL_GATE_POSSIBILITY_AMBIGUITY")
        if candidate.classification.wave_class is StructuralWaveClass.IMPULSIVE:
            if candidate.classification.certification.value != "CERTIFIED":
                raise RuntimeError("FINAL_GATE_CLASSIFICATION_NOT_CERTIFIED")
        elif candidate.classification.wave_class is StructuralWaveClass.CORRECTIVE:
            if candidate.segment_count != 3 or candidate.pattern_status is not Status.CERTIFIED:
                raise RuntimeError("FINAL_GATE_CORRECTIVE_PATTERN_NOT_CERTIFIED")
        else:
            raise RuntimeError("FINAL_GATE_CLASS_INDETERMINATE")
        for seg, label in zip(candidate.segments, candidate.progress_labels):
            seg.progress_label = label
            seg.degree = candidate.degree
            seg.status = Status.CERTIFIED
            seg.certifying = False
        audits = candidate.audits + [CertificationAudit("FINAL", Status.CERTIFIED, "FINAL_GATE", "All L1-L20 certification dependencies passed.", certifying=True)]
        return CertifiedWave(
            pattern_name=candidate.pattern_name,
            wave_class=WaveClass.IMPULSIVE if candidate.classification.wave_class is StructuralWaveClass.IMPULSIVE else WaveClass.CORRECTIVE,
            degree=candidate.degree,
            complexity=int(candidate.complexity or 0),
            structure_label=candidate.structure_label or "?",
            progress_label=(candidate.progress_labels[0] if candidate.progress_labels else ""),
            power=candidate.power,
            certification=CertificationLevel.CERTIFIED,
            segments=deepcopy(candidate.segments),
            audit=audits,
            certifying=True,
        )

    @staticmethod
    def _convert_monowave(w: Any) -> WaveSegment:
        provenance = Provenance.DIRECT
        src = getattr(w, "source", None)
        if src is not None:
            text = getattr(src, "value", str(src))
            provenance = Provenance(text) if text in {p.value for p in Provenance} else Provenance.INFERRED
        status_val = getattr(getattr(w, "status", None), "value", str(getattr(w, "status", "RAW")))
        status = Status(status_val) if status_val in {s.value for s in Status} else Status.RAW
        return WaveSegment(
            start_idx=int(w.start_idx),
            end_idx=int(w.end_idx),
            start_price=float(w.start_price),
            end_price=float(w.end_price),
            direction=1 if int(w.direction) > 0 else -1,
            start_time=getattr(w, "start_time", None),
            end_time=getattr(w, "end_time", None),
            status=status,
            provenance=provenance,
            certifying=False,
        )

    @staticmethod
    def _normalize_external_segment(value: Any) -> WaveSegment:
        if isinstance(value, WaveSegment):
            return deepcopy(value)
        if isinstance(value, ClassifierWaveSegment):
            return WaveSegment(value.start_idx, value.end_idx, value.start_price, value.end_price, value.direction)
        if isinstance(value, Mapping):
            start = value.get("start") if isinstance(value.get("start"), Mapping) else None
            end = value.get("end") if isinstance(value.get("end"), Mapping) else None
            if start and end:
                sidx, eidx = start.get("index", start.get("idx")), end.get("index", end.get("idx"))
                sp, ep = start.get("price"), end.get("price")
            else:
                sidx, eidx = value.get("start_idx", value.get("start_index")), value.get("end_idx", value.get("end_index"))
                sp, ep = value.get("start_price"), value.get("end_price")
            d = value.get("direction", 0)
            d = 1 if str(d).upper() == "UP" or d == 1 else -1
            return WaveSegment(int(sidx), int(eidx), float(sp), float(ep), d)
        raise TypeError("Unsupported next_segments item")

    def report(self) -> Dict[str, Any]:
        return {
            "engine": ENGINE_VERSION,
            "certification_authority": CERTIFICATION_AUTHORITY,
            "structural_mutation_allowed": False,
            "input": {
                "bars": int(len(self.prices)),
                "price_per_bar": self.engine.price_per_bar,
                "proportion_mode": self.engine.proportion_mode,
                "input_series_sha256": self.input_series_sha256,
                "calibration_evidence": deepcopy(self._calibration_validation),
                "channel_evidence": deepcopy(self._channel_evidence_validation),
                "next_segment_evidence": deepcopy(self._next_evidence_validation),
            },
            "final_status": self.final_status.value,
            "selected_candidate_id": self.selected_candidate_id,
            "counts": {
                "turning_points": len(self.engine.turning_points),
                "raw_waves": len(self.engine.raw_waves),
                "adjusted_waves": len(self.engine.adjusted_waves),
                "blocked_neutrality_zones": len(self.engine.blocked_zones),
                "candidates": len(self.candidates),
                "certified_waves": len(self.certified),
                "missing_wave_reports": sum(1 for c in self.candidates if c.missing_wave_report is not None),
                "emulation_reports": sum(1 for c in self.candidates if c.emulation_report is not None),
                "possibility_reports": sum(1 for c in self.candidates if c.possibility_report is not None),
                "label_patch_reports": sum(1 for c in self.candidates if c.label_patches),
            },
            "certified": [w.to_dict() for w in self.certified],
            "candidates": [c.to_dict() for c in self.candidates],
            "audit": [a.as_dict() for a in self.audit],
            "blocked": list(self.blocked),
        }


def certify_neowave(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    """Convenience wrapper returning the immutable report projection."""
    return NeowaveFullCertifier(*args, **kwargs).run().report()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--prices", nargs="+", type=float, required=True)
    parser.add_argument("--price-per-bar", type=float)
    parser.add_argument("--degree")
    args = parser.parse_args()
    out = certify_neowave(prices=args.prices, price_per_bar=args.price_per_bar, degree=args.degree)
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
