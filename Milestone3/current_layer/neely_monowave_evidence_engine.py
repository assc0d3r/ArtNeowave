#!/usr/bin/env python3
"""NEOWAVE Neely Monowave Evidence Engine.

Boundary contract
-----------------
This engine OBSERVES one-price-per-time-unit data and generates neutrality
candidate hypotheses. It never certifies Elliott/Neely structure.

Evidence planes
---------------
RAW                  deterministic observation only
CANDIDATE            neutrality transformation hypothesis
ADJUSTED             accepted computational transformation candidate only
BLOCKED              required visual/chart geometry is unavailable
UNRESOLVED           candidate remains for downstream adjudication

Hard invariants
---------------
* One price per time unit; no OHLC bar sequencing is inferred.
* The terminal unfinished move is never promoted to a completed monowave.
* Aspect-1/Aspect-2 transformations carry provenance and are non-certifying.
* Aspect-2 equal-third splitting is synthetic and never certifying.
* BLOCKED is distinct from FAILED and is never silently resolved.
* This module has zero certification authority.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, List, Optional, Sequence, Tuple, Mapping
from pathlib import Path
import hashlib, importlib.util, json

import numpy as np
import pandas as pd

ENGINE_VERSION = "NEELY-MONOWAVE-EVIDENCE-1.5-CH3-NEUTRALITY-CONTEXT-AND-QUADRANT-GEOMETRY"
CERTIFICATION_AUTHORITY = "NONE"
STRUCTURAL_MUTATION_ALLOWED = False


class MonowaveStatus(str, Enum):
    RAW = "RAW"
    NEUTRALITY_CANDIDATE = "NEUTRALITY_CANDIDATE"
    NEUTRALITY_TRANSFORM_CANDIDATE = "NEUTRALITY_TRANSFORM_CANDIDATE"
    BLOCKED = "BLOCKED"
    UNRESOLVED = "UNRESOLVED"


class MonowaveSource(str, Enum):
    DIRECT = "DIRECT"
    ASPECT1 = "ASPECT1"
    ASPECT2_MERGE = "ASPECT2_MERGE"
    ASPECT2_SPLIT = "ASPECT2_SPLIT"


class Confidence(str, Enum):
    DETERMINISTIC = "DETERMINISTIC"
    HEURISTIC = "HEURISTIC"
    SYNTHETIC = "SYNTHETIC"
    BLOCKED = "BLOCKED"


@dataclass
class TurningPoint:
    idx: int
    price: float
    time: Optional[pd.Timestamp]
    reason: str
    status: MonowaveStatus = MonowaveStatus.RAW


@dataclass
class Monowave:
    start_idx: int
    end_idx: int
    start_price: float
    end_price: float
    direction: int
    start_time: Optional[pd.Timestamp] = None
    end_time: Optional[pd.Timestamp] = None
    aspect: Optional[int] = None
    status: MonowaveStatus = MonowaveStatus.RAW
    source: MonowaveSource = MonowaveSource.DIRECT
    confidence: Confidence = Confidence.DETERMINISTIC
    certifying: bool = False
    notes: List[str] = field(default_factory=list)

    @property
    def price_range(self) -> float:
        return abs(self.end_price - self.start_price)

    @property
    def time_span(self) -> int:
        return self.end_idx - self.start_idx

    def as_dict(self) -> dict[str, Any]:
        return {
            "start_idx": self.start_idx,
            "end_idx": self.end_idx,
            "start_price": float(self.start_price),
            "end_price": float(self.end_price),
            "direction": "UP" if self.direction > 0 else "DOWN" if self.direction < 0 else "FLAT",
            "start_time": str(self.start_time) if self.start_time is not None else None,
            "end_time": str(self.end_time) if self.end_time is not None else None,
            "aspect": self.aspect,
            "status": self.status.value,
            "source": self.source.value,
            "confidence": self.confidence.value,
            "certifying": False,
            "notes": list(self.notes),
        }


@dataclass
class NeutralityZone:
    wave_indices: Tuple[int, int]
    before_dir: int
    after_dir: int
    aspect: Optional[int]
    status: MonowaveStatus
    reason: str
    hypotheses: List[dict[str, Any]] = field(default_factory=list)
    geometry_audit: Optional[dict[str, Any]] = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "wave_indices": list(self.wave_indices),
            "before_dir": self.before_dir,
            "after_dir": self.after_dir,
            "aspect": self.aspect,
            "status": self.status.value,
            "reason": self.reason,
            "hypotheses": deepcopy(self.hypotheses),
            "geometry_audit": deepcopy(self.geometry_audit),
        }


class NeelyMonowaveEvidenceEngine:
    """Evidence-first Neely-style monowave observer.

    The engine deliberately stops below certification. Downstream CH3-CH12,
    SCG/MQG/LEVEL_LOCK, or an approved structural provider owns certification.
    """

    def __init__(
        self,
        prices: Sequence[float],
        times: Optional[Sequence[Any]] = None,
        price_per_bar: Optional[float] = None,
        proportion_mode: str = "range_normalized",
        detect_neutrality: bool = True,
        slope_factor: float = 1.0,
        min_horizontal_bars: int = 3,
        require_geometry_for_aspect2: bool = True,
        chart_price_scale_px_per_unit: Optional[float] = None,
        chart_time_scale_px_per_unit: Optional[float] = None,
        require_source_geometry: bool = True,
        aspect2_context_evidence: Optional[dict[str, dict[str, Any]]] = None,
        aspect2_segment_boundaries: Optional[dict[str, Any]] = None,
        ch2_bundle: Optional[Mapping[str, Any]] = None,
        sde_evidence: Optional[Mapping[str, Any]] = None,
        neutrality_measurement_inputs: Optional[dict[str, dict[str, Any]]] = None,
        aspect2_source_engine_inputs: Optional[dict[str, dict[str, Any]]] = None,
    ):
        self.prices = np.asarray(prices, dtype=float)
        if self.prices.ndim != 1 or self.prices.size < 2:
            raise ValueError("Need at least two one-price-per-time-unit observations.")
        if not np.isfinite(self.prices).all():
            raise ValueError("Price series contains non-finite values.")

        if times is None:
            self.times = pd.RangeIndex(self.prices.size)
        else:
            if len(times) != self.prices.size:
                raise ValueError("times length must match prices length.")
            parsed = pd.to_datetime(pd.Index(times), errors="coerce")
            if not parsed.isna().any():
                if getattr(parsed, "tz", None) is None:
                    parsed = parsed.tz_localize("Asia/Kolkata")
                self.times = parsed
            else:
                self.times = pd.Index(times)

        mode = str(proportion_mode).strip().lower()
        if mode not in {"range_normalized", "calibrated"}:
            raise ValueError("proportion_mode must be 'range_normalized' or 'calibrated'.")
        self.proportion_mode = mode
        self.price_per_bar: Optional[float]
        self.calibration_status: str

        if price_per_bar is None:
            if mode == "calibrated":
                raise ValueError("price_per_bar is required when proportion_mode='calibrated'.")
            rng = float(self.prices.max() - self.prices.min())
            if rng <= 0:
                self.price_per_bar = None
                self.calibration_status = "BLOCKED_NO_PRICE_RANGE"
            else:
                self.price_per_bar = rng / max(1, self.prices.size - 1)
                self.calibration_status = "RANGE_NORMALIZED_REFERENCE"
        else:
            ppb = float(price_per_bar)
            if not np.isfinite(ppb) or ppb <= 0:
                raise ValueError("price_per_bar must be a finite positive number.")
            self.price_per_bar = ppb
            self.proportion_mode = "calibrated"
            self.calibration_status = "CALIBRATED_REFERENCE"

        self.detect_neutrality = bool(detect_neutrality)
        self.slope_factor = float(slope_factor)
        if self.slope_factor <= 0:
            raise ValueError("slope_factor must be positive.")
        self.min_horizontal_bars = max(1, int(min_horizontal_bars))
        self.require_geometry_for_aspect2 = bool(require_geometry_for_aspect2)
        self.chart_price_scale_px_per_unit = self._positive_scale(chart_price_scale_px_per_unit, "chart_price_scale_px_per_unit")
        self.chart_time_scale_px_per_unit = self._positive_scale(chart_time_scale_px_per_unit, "chart_time_scale_px_per_unit")
        self.require_source_geometry = bool(require_source_geometry)
        self.source_geometry_calibrated = (self.chart_price_scale_px_per_unit is not None and
                                           self.chart_time_scale_px_per_unit is not None)
        # Legacy caller booleans/references are retained only for diagnostics.
        # They are never accepted as Rule-of-Neutrality context evidence.
        self.aspect2_context_evidence = deepcopy(aspect2_context_evidence or {})
        self.aspect2_segment_boundaries = deepcopy(aspect2_segment_boundaries or {})
        self.ch2_bundle = deepcopy(dict(ch2_bundle)) if isinstance(ch2_bundle, Mapping) else None
        self.sde_evidence = deepcopy(dict(sde_evidence)) if isinstance(sde_evidence, Mapping) else None
        self.neutrality_measurement_inputs = deepcopy(neutrality_measurement_inputs or {})
        # Only this separately named input can carry actual source-engine inputs.
        # Legacy aspect2_context_evidence is retained for diagnostics and cannot gate.
        self.aspect2_source_engine_inputs = deepcopy(aspect2_source_engine_inputs or {})
        if not isinstance(self.aspect2_source_engine_inputs, dict):
            raise TypeError("aspect2_source_engine_inputs must be a mapping keyed by 'start_idx:end_idx'.")
        if not isinstance(self.neutrality_measurement_inputs, dict):
            raise TypeError("neutrality_measurement_inputs must be a mapping keyed by 'start_idx:end_idx'.")
        if not isinstance(self.aspect2_context_evidence, dict):
            raise TypeError("aspect2_context_evidence must be a mapping keyed by 'start_idx:end_idx'.")
        if not isinstance(self.aspect2_segment_boundaries, dict):
            raise TypeError("aspect2_segment_boundaries must be a mapping keyed by 'start_idx:end_idx'.")
        self.neutrality_context_audits: List[dict[str, Any]] = []

        self.turning_points: List[TurningPoint] = []
        self.raw_waves: List[Monowave] = []
        self.candidate_waves: List[Monowave] = []
        self.adjusted_waves: List[Monowave] = []
        self.neutrality_zones: List[NeutralityZone] = []
        self.blocked_zones: List[NeutralityZone] = []
        self.unresolved_zones: List[NeutralityZone] = []
        self.terminal_candidate: Optional[dict[str, Any]] = None
        self.rule_of_proportion_audits: List[dict[str, Any]] = []

    @staticmethod
    def _positive_scale(value: Optional[float], name: str) -> Optional[float]:
        if value is None:
            return None
        out = float(value)
        if not np.isfinite(out) or out <= 0:
            raise ValueError(f"{name} must be a finite positive number when supplied.")
        return out

    @staticmethod
    def _directional_path_shape_metrics(
        values: np.ndarray,
        direction: int,
        price_scale_px_per_unit: Optional[float],
        time_scale_px_per_unit: Optional[float],
    ) -> dict[str, Any]:
        """Describe path oscillation around the start-to-end diagonal.

        The source describes directional price action as oscillating around a
        roughly 45-degree progression but gives no numeric band for individual
        intermediate points. This helper therefore reports deviation only.
        """
        if price_scale_px_per_unit is None or time_scale_px_per_unit is None:
            return {"status": "UNKNOWN_MISSING_AXIS_CALIBRATION", "points": []}
        if len(values) < 2 or direction == 0:
            return {"status": "UNKNOWN_INSUFFICIENT_DIRECTIONAL_PATH", "points": []}
        duration = float(len(values) - 1)
        start_price = float(values[0])
        end_vertical_px = abs(float(values[-1]) - start_price) * float(price_scale_px_per_unit)
        if end_vertical_px <= 0:
            return {"status": "UNKNOWN_ZERO_NET_VERTICAL_DISPLACEMENT", "points": []}
        points = []
        for offset in range(1, len(values)):
            x_fraction = float(offset / duration)
            signed_vertical_px = float(direction) * (float(values[offset]) - start_price) * float(price_scale_px_per_unit)
            y_fraction = signed_vertical_px / end_vertical_px
            points.append({
                "offset": int(offset),
                "time_progress_fraction": x_fraction,
                "directional_price_progress_fraction": float(y_fraction),
                "absolute_deviation_from_diagonal_fraction": float(abs(y_fraction - x_fraction)),
                "crossed_start_price_level": bool(signed_vertical_px < 0),
                "extended_beyond_terminal_price_level": bool(y_fraction > 1.0),
            })
        deviations = [x["absolute_deviation_from_diagonal_fraction"] for x in points]
        return {
            "status": "MEASURED_ONLY_NO_NUMERIC_INTERMEDIATE_PATH_TOLERANCE",
            "max_absolute_deviation_fraction": float(max(deviations)),
            "mean_absolute_deviation_fraction": float(sum(deviations) / len(deviations)),
            "numeric_acceptance_threshold": None,
            "points": points,
        }

    def audit_neutrality_geometry(self, start_idx: int, end_idx: int) -> dict[str, Any]:
        """Apply the source's quadrant-specific 45-degree geometry test.

        The source describes the threshold from different reference axes in the
        rising and falling quadrants. For an advancing action the reference is
        the horizontal/time axis and a path strictly below 45 degrees is eligible.
        For a declining action the source angle is measured from the vertical
        price axis and must be strictly above 45 degrees. These are equivalent
        physical tests for a more-horizontal-than-vertical path, but the reported
        angles preserve the source's directional quadrant convention.

        A point that crosses back through the origin is not silently folded into
        an absolute-value slope; it remains UNKNOWN and requires re-segmentation.
        """
        base = {
            "source_locator": "Chapter 3 Rule of Neutrality; physical PDF pp.77-82; chapter-relative pp.3-16..3-21; printed footer counters 65-70; Figures 3-14a through 3-16",
            "source_pdf_sha256": "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585",
            "threshold_degrees": 45.0,
            "comparison": "UP: STRICTLY_BELOW_45_FROM_TIME_AXIS; DOWN: STRICTLY_ABOVE_45_FROM_PRICE_AXIS",
            "certifying": False,
        }
        if not self.source_geometry_calibrated:
            return {**base, "status": "UNKNOWN", "reason": "EXPLICIT_CHART_AXIS_CALIBRATION_MISSING",
                    "price_scale_px_per_unit": self.chart_price_scale_px_per_unit,
                    "time_scale_px_per_unit": self.chart_time_scale_px_per_unit,
                    "points": []}
        if (not isinstance(start_idx, (int, np.integer)) or not isinstance(end_idx, (int, np.integer)) or
                isinstance(start_idx, bool) or isinstance(end_idx, bool) or
                start_idx < 0 or end_idx >= len(self.prices) or end_idx <= start_idx):
            return {**base, "status": "UNKNOWN", "reason": "INVALID_OR_INSUFFICIENT_GEOMETRY_WINDOW", "points": []}
        origin = float(self.prices[start_idx])
        terminal = float(self.prices[end_idx])
        net_delta = terminal - origin
        if net_delta == 0:
            return {**base, "status": "UNKNOWN", "reason": "ZERO_NET_DIRECTION_FOR_QUADRANT_SELECTION",
                    "origin_index": int(start_idx), "origin_price": origin, "points": []}
        direction = 1 if net_delta > 0 else -1
        px = float(self.chart_price_scale_px_per_unit)
        tx = float(self.chart_time_scale_px_per_unit)
        points=[]
        for idx in range(start_idx + 1, end_idx + 1):
            horizontal = float(idx - start_idx) * tx
            signed_progress = float(direction) * (float(self.prices[idx]) - origin)
            if signed_progress < 0:
                points.append({"index": int(idx), "price": float(self.prices[idx]),
                               "horizontal_displacement_px": horizontal,
                               "directional_vertical_displacement_px": float(signed_progress * px),
                               "angle_degrees": None, "relation": "OUTSIDE_DIRECTIONAL_QUADRANT"})
                continue
            vertical = float(signed_progress) * px
            angle_from_time = float(np.degrees(np.arctan2(vertical, horizontal)))
            if direction > 0:
                source_angle = angle_from_time
                eligible = source_angle < 45.0
                reference_axis = "TIME_AXIS"
                threshold_relation = "STRICTLY_BELOW_45"
            else:
                source_angle = 90.0 - angle_from_time
                eligible = source_angle > 45.0
                reference_axis = "PRICE_AXIS"
                threshold_relation = "STRICTLY_ABOVE_45"
            points.append({"index": int(idx), "price": float(self.prices[idx]),
                           "horizontal_displacement_px": horizontal,
                           "directional_vertical_displacement_px": vertical,
                           "angle_from_time_axis_degrees": angle_from_time,
                           "angle_degrees": float(source_angle),
                           "source_angle_reference_axis": reference_axis,
                           "threshold_relation": threshold_relation,
                           "relation": "CONSIDER" if eligible else "DO_NOT_CONSIDER"})
        relations={p["relation"] for p in points}
        status = "CONSIDER_NEUTRALITY" if relations == {"CONSIDER"} else (
            "DO_NOT_CONSIDER_NEUTRALITY" if relations == {"DO_NOT_CONSIDER"} else "UNKNOWN")
        has_out_of_quadrant = any(p["relation"] == "OUTSIDE_DIRECTIONAL_QUADRANT" for p in points)
        reason = ("ALL_OBSERVED_POINTS_SATISFY_SOURCE_DIRECTIONAL_45_DEGREE_TEST" if status == "CONSIDER_NEUTRALITY" else
                  "ALL_OBSERVED_POINTS_FAIL_SOURCE_DIRECTIONAL_45_DEGREE_TEST" if status == "DO_NOT_CONSIDER_NEUTRALITY" else
                  "OUT_OF_DIRECTIONAL_QUADRANT_PATH_REQUIRES_UNRESOLVED_GEOMETRY_REVIEW" if has_out_of_quadrant else
                  "MIXED_ANGLE_PATH_REQUIRES_UNRESOLVED_GEOMETRY_REVIEW")
        return {**base, "status": status, "reason": reason,
                "price_scale_px_per_unit": px, "time_scale_px_per_unit": tx,
                "origin_index": int(start_idx), "origin_price": origin,
                "terminal_index": int(end_idx), "terminal_price": terminal,
                "direction": "UP" if direction > 0 else "DOWN",
                "points": points}

    @staticmethod
    def _zone_key(start_idx: int, end_idx: int) -> str:
        return f"{int(start_idx)}:{int(end_idx)}"

    @staticmethod
    def _neutrality_contract_module():
        path = Path(__file__).resolve().with_name("neowave_ch3_neutrality_evidence_contract.py")
        spec = importlib.util.spec_from_file_location("neowave_ch3_neutrality_evidence_contract", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("CH3_NEUTRALITY_MEASURED_EVIDENCE_CONTRACT_UNAVAILABLE")
        module = importlib.util.module_from_spec(spec)
        import sys
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def _build_measured_neutrality_receipt(self, start_idx: int, end_idx: int) -> tuple[Optional[dict[str, Any]], dict[str, Any]]:
        zone_key = self._zone_key(start_idx, end_idx)
        spec = self.neutrality_measurement_inputs.get(zone_key)
        if not isinstance(spec, Mapping):
            return None, {"status": "UNKNOWN", "reason": "MEASURED_CH2_SDE_CHART_CALIBRATION_INPUT_NOT_SUPPLIED"}
        if not isinstance(self.ch2_bundle, Mapping) or not isinstance(self.sde_evidence, Mapping):
            return None, {"status": "UNKNOWN", "reason": "VERIFIED_CH2_BUNDLE_AND_NATIVE_SDE_EVIDENCE_REQUIRED"}
        candidate_id = spec.get("candidate_id")
        calibration = spec.get("chart_calibration")
        if not isinstance(candidate_id, str) or not candidate_id.strip() or not isinstance(calibration, Mapping):
            return None, {"status": "UNKNOWN", "reason": "NEUTRALITY_CANDIDATE_ID_AND_CHART_CALIBRATION_REQUIRED"}
        try:
            contract = self._neutrality_contract_module()
            receipt = contract.build_measured_neutrality_geometry_receipt(
                self.ch2_bundle, self.sde_evidence, timeframe=str(spec.get("timeframe") or calibration.get("timeframe") or ""),
                candidate_id=candidate_id, chart_calibration=calibration,
                start_index=int(start_idx), end_index=int(end_idx))
            if receipt.get("start_index") != int(start_idx) or receipt.get("end_index") != int(end_idx):
                raise ValueError("MEASURED_NEUTRALITY_WINDOW_MISMATCH")
            # The caller's local price vector must be exactly the CH2 point path.
            points = ((self.ch2_bundle.get("analytical_series") or {}).get(receipt["timeframe"]) or {}).get("points") or []
            for idx in range(start_idx, end_idx + 1):
                if idx >= len(points) or float(self.prices[idx]) != float(points[idx].get("price")):
                    raise ValueError(f"NEUTRALITY_ENGINE_PRICE_VECTOR_CH2_MISMATCH:{idx}")
            verification = contract.verify_measured_neutrality_geometry_receipt(
                receipt, self.ch2_bundle, self.sde_evidence, chart_calibration=calibration)
            if verification.get("status") != "PASS_MEASURED_CONTENT_BOUND_ONLY":
                raise ValueError("MEASURED_NEUTRALITY_RECEIPT_REPLAY_FAILED:" + ";".join(verification.get("errors") or []))
            if self.chart_price_scale_px_per_unit != receipt.get("price_scale_px_per_unit") or self.chart_time_scale_px_per_unit != receipt.get("time_scale_px_per_time_unit"):
                raise ValueError("LOCAL_NEUTRALITY_CALIBRATION_MISMATCH_WITH_MEASURED_CHART_RECEIPT")
            return receipt, {"status": "PASS_MEASURED_CONTENT_BOUND_ONLY", "verification": verification}
        except Exception as exc:
            return None, {"status": "BLOCKED", "reason": f"{type(exc).__name__}:{exc}"}

    @staticmethod
    def audit_aspect2_one_unit_context(evidence: Optional[dict[str, Any]], expected_binding: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
        """Replay source engines for both baseline and Aspect-2 branches.

        Caller booleans, tested flags and free-form references are deliberately
        not recognized as measurements. Evidence must be bound to exact CH2/SDE
        and CH3-CH8 source envelopes.
        """
        if not isinstance(evidence, Mapping):
            return {"status": "UNKNOWN", "reason": "ONE_UNIT_ASPECT2_MEASURED_SOURCE_ENGINE_INPUTS_NOT_SUPPLIED",
                    "certifying": False, "selected_transform": None}
        engine_inputs = evidence.get("engine_inputs")
        if not isinstance(expected_binding, Mapping):
            expected_binding = evidence.get("candidate_binding") if isinstance(evidence.get("candidate_binding"), Mapping) else None
        if not isinstance(expected_binding, Mapping):
            return {"status": "UNKNOWN", "reason": "VERIFIED_NEUTRALITY_CANDIDATE_BINDING_REQUIRED",
                    "certifying": False, "selected_transform": None}
        required_binding = ("candidate_id", "candidate_identity_sha256", "timeframe", "ch2_receipt_sha256",
                            "series_sha256", "instrument_provenance_sha256", "sde_ledger_sha256")
        missing = [key for key in required_binding if not expected_binding.get(key)]
        if missing:
            return {"status": "UNKNOWN", "reason": "ASPECT2_CANDIDATE_BINDING_FIELDS_MISSING:" + ",".join(missing),
                    "certifying": False, "selected_transform": None}
        try:
            contract = NeelyMonowaveEvidenceEngine._load_contract_for_static()
            audit = contract.measure_aspect2_source_context(engine_inputs, expected_binding)
            audit["source_locator"] = "Chapter 3 Rule of Neutrality; physical PDF p.82; chapter-relative p.3-21; footer 70"
            audit["source_pdf_sha256"] = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
            audit["certifying"] = False
            return audit
        except Exception as exc:
            return {"status": "BLOCKED", "reason": f"ASPECT2_SOURCE_ENGINE_MEASUREMENT_REPLAY_ERROR:{type(exc).__name__}:{exc}",
                    "certifying": False, "selected_transform": None}

    @staticmethod
    def _load_contract_for_static():
        path = Path(__file__).resolve().with_name("neowave_ch3_neutrality_evidence_contract.py")
        spec = importlib.util.spec_from_file_location("neowave_ch3_neutrality_evidence_contract", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("CH3_NEUTRALITY_MEASURED_EVIDENCE_CONTRACT_UNAVAILABLE")
        import sys
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def audit_aspect2_three_segment_boundaries(
        self, start_idx: int, end_idx: int, direction: int, boundary_spec: Any
    ) -> dict[str, Any]:
        """Validate three segments using exact CH2 point bindings, never string references."""
        base = {"source_locator": "Chapter 3 Rule of Neutrality; physical PDF pp.81-82; chapter-relative pp.3-20..3-21; footer counters 69-70; Figure 3-16",
                "source_pdf_sha256": "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585",
                "required_segment_count": 3, "selected": False, "certifying": False}
        if not isinstance(boundary_spec, Mapping):
            return {**base, "status": "UNKNOWN", "reason": "THREE_SEGMENT_CH2_POINT_BINDINGS_NOT_SUPPLIED", "segments": [], "boundary_indices": []}
        indices = boundary_spec.get("indices")
        bindings = boundary_spec.get("point_bindings")
        timeframe = str(boundary_spec.get("timeframe") or "").upper()
        candidate_id = boundary_spec.get("candidate_id")
        if not isinstance(indices, list) or len(indices) != 2:
            return {**base, "status": "UNKNOWN", "reason": "EXACTLY_TWO_INTERNAL_BOUNDARY_INDICES_REQUIRED", "segments": [], "boundary_indices": []}
        if any(not isinstance(x, int) or isinstance(x, bool) for x in indices):
            return {**base, "status": "UNKNOWN", "reason": "BOUNDARY_INDICES_MUST_BE_INTEGERS", "segments": [], "boundary_indices": []}
        points = [int(start_idx), int(indices[0]), int(indices[1]), int(end_idx)]
        if not (points[0] < points[1] < points[2] < points[3]):
            return {**base, "status": "FAIL", "reason": "BOUNDARY_INDICES_NOT_STRICTLY_INCREASING_INSIDE_ZONE", "segments": [], "boundary_indices": indices}
        if not isinstance(bindings, list) or len(bindings) != 2:
            return {**base, "status": "UNKNOWN", "reason": "TWO_CONTENT_BOUND_CH2_POINT_BINDINGS_REQUIRED", "segments": [], "boundary_indices": indices}
        if self.ch2_bundle is None or self.sde_evidence is None or not candidate_id or timeframe not in ("15M","1H","3H","1D","1W","1M"):
            return {**base, "status": "UNKNOWN", "reason": "VERIFIED_CH2_SDE_CANDIDATE_REQUIRED_FOR_MULTI_UNIT_ASPECT2", "segments": [], "boundary_indices": indices}
        try:
            contract = self._load_contract_for_static()
            _receipt, series, _ledger, candidate, _identity = contract._verify_binding(self.ch2_bundle, self.sde_evidence, timeframe, candidate_id)
            source_points = list(series.get("points") or [])
            if not (int((candidate.get("start_endpoint") or {}).get("index", -1)) <= start_idx < end_idx <= int((candidate.get("end_endpoint") or {}).get("index", -1))):
                raise ValueError("ASPECT2_THREE_SEGMENT_WINDOW_OUTSIDE_SDE_CANDIDATE")
            for idx, binding in zip(indices, bindings):
                if not isinstance(binding, Mapping):
                    raise ValueError("ASPECT2_BOUNDARY_POINT_BINDING_MALFORMED")
                point = source_points[idx]
                if (binding.get("index") != idx or binding.get("point_sha256") != point.get("point_sha256") or
                    binding.get("series_sha256") != series.get("series_sha256") or
                    binding.get("ch2_receipt_sha256") != self.ch2_bundle["receipt"].get("receipt_sha256") or
                    binding.get("instrument_provenance_sha256") != self.ch2_bundle["receipt"].get("instrument_provenance_sha256")):
                    raise ValueError(f"ASPECT2_BOUNDARY_POINT_BINDING_MISMATCH:{idx}")
                if float(self.prices[idx]) != float(point.get("price")):
                    raise ValueError(f"ASPECT2_BOUNDARY_ENGINE_PRICE_MISMATCH:{idx}")
            segments=[]
            failures=[]
            for seg_i, (a,b) in enumerate(zip(points[:-1], points[1:]), start=1):
                segment=self.prices[a:b+1]
                delta=float(segment[-1]-segment[0])
                seg_direction=1 if delta>0 else -1 if delta<0 else 0
                counter=[int(a+i+1) for i,d in enumerate(np.diff(segment)) if (d*direction)<0]
                item={"segment_number":seg_i,"start_idx":a,"end_idx":b,"start_price":float(segment[0]),"end_price":float(segment[-1]),
                      "direction":"UP" if seg_direction>0 else "DOWN" if seg_direction<0 else "FLAT","counter_directional_indices":counter,
                      "source_start_point_sha256":source_points[a].get("point_sha256"),"source_end_point_sha256":source_points[b].get("point_sha256")}
                segments.append(item)
                if seg_direction != direction: failures.append(f"SEGMENT_{seg_i}_ENDPOINT_DIRECTION_MISMATCH")
                if counter: failures.append(f"SEGMENT_{seg_i}_CONTAINS_COUNTER_DIRECTIONAL_POINT")
            if failures:
                return {**base,"status":"FAIL","reason":";".join(failures),"segments":segments,"boundary_indices":indices,
                        "ch2_receipt_sha256":self.ch2_bundle["receipt"].get("receipt_sha256"),"series_sha256":series.get("series_sha256")}
            return {**base,"status":"PASS","reason":"THREE_NONEMPTY_DIRECTIONAL_SEGMENTS_BOUND_TO_CH2_POINT_HASHES","segments":segments,
                    "boundary_indices":indices,"ch2_receipt_sha256":self.ch2_bundle["receipt"].get("receipt_sha256"),
                    "series_sha256":series.get("series_sha256"),"candidate_id":candidate_id}
        except Exception as exc:
            return {**base,"status":"BLOCKED","reason":f"{type(exc).__name__}:{exc}","segments":[],"boundary_indices":indices}

    def _first_two_wave_retracement(self, start_idx: int, end_idx: int) -> dict[str, Any]:
        """Measure the first completed counter-wave for source class guidance.

        The Chapter 3 description distinguishes Directional from Non-Directional
        action using the retracement of the first monowave (61.8% boundary).
        This is emitted as candidate evidence only; it does not certify the
        overall action class or select a pattern.
        """
        segment = self.prices[start_idx:end_idx + 1]
        deltas = np.diff(segment)
        first_direction = 0
        for d in deltas:
            if d > 0:
                first_direction = 1
                break
            if d < 0:
                first_direction = -1
                break
        if first_direction == 0:
            return {"status": "UNKNOWN", "reason": "NO_INITIAL_DIRECTIONAL_MOVE"}

        first_turn = None
        second_turn = None
        for offset, d in enumerate(deltas):
            if first_turn is None and d * first_direction < 0:
                # The point immediately before this counter-directional step
                # is the first monowave terminal.
                first_turn = offset
                continue
            if first_turn is not None and d * first_direction > 0:
                # The point immediately before this resumption is the second
                # monowave terminal.
                second_turn = offset
                break
        if first_turn is None or second_turn is None:
            return {
                "status": "UNKNOWN",
                "reason": "TWO_COMPLETED_INITIAL_MONOWAVES_NOT_OBSERVED",
                "first_direction": "UP" if first_direction > 0 else "DOWN",
            }

        first_size = abs(float(segment[first_turn]) - float(segment[0]))
        second_size = abs(float(segment[second_turn]) - float(segment[first_turn]))
        if first_size <= 0:
            return {"status": "UNKNOWN", "reason": "ZERO_LENGTH_FIRST_MONOWAVE"}
        retracement_pct = second_size / first_size * 100.0
        return {
            "status": "MEASURED_CANDIDATE_EVIDENCE",
            "first_direction": "UP" if first_direction > 0 else "DOWN",
            "first_terminal_index": int(start_idx + first_turn),
            "second_terminal_index": int(start_idx + second_turn),
            "first_monowave_price_length": float(first_size),
            "second_monowave_retracement_length": float(second_size),
            "first_monowave_retracement_pct": float(retracement_pct),
            "source_boundary_pct": 61.8,
            "candidate_action_class": "DIRECTIONAL" if retracement_pct <= 61.8 + 1e-9 else "NON_DIRECTIONAL",
            "boundary_semantics": "DIRECTIONAL_NO_MORE_THAN_61_8_PERCENT; NON_DIRECTIONAL_MORE_THAN_61_8_PERCENT",
            "certifying": False,
        }

    def audit_rule_of_proportion(
        self,
        start_idx: int,
        end_idx: int,
        action_type: str = "AUTO",
        square_side_px: float = 1000.0,
        contracting: Optional[bool] = None,
        chart_price_scale_px_per_unit: Optional[float] = None,
        chart_time_scale_px_per_unit: Optional[float] = None,
    ) -> dict[str, Any]:
        """Audit Chapter 3 Rule of Proportion and propose non-mutating scales.

        Directional action is compared with a square: both axes should cover
        equal pixel lengths, with a source-stated real-time tolerance of no
        more than 25% of one square side on either axis. Non-Directional action
        uses a half-square vertical-coverage target and a 50% vertical midpoint
        observation. Because the source uses "approximately" without a numeric
        tolerance for this case, the method reports measurements only.

        Candidate scales are alternatives. No chart scale is changed, no pattern
        class is selected, and no certification authority is granted.
        """
        source = {
            "source_locator": (
                "Mastering Elliott Wave, Chapter 3 Rule of Proportion; chapter-relative "
                "pp.3-3..3-11; physical PDF pp.66-75; printed footer counters 54-63; "
                "Figures 3-3..3-11"
            ),
            "source_pdf_sha256": "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585",
        }
        base = {
            **source,
            "engine": ENGINE_VERSION,
            "certifying": False,
            "canonical_scale_selected": False,
            "chart_scale_mutated": False,
            "structural_mutation_allowed": False,
            "endpoint_authority": "CALLER_SUPPLIED_WINDOW; NOT_SELECTED_BY_THIS_AUDIT",
        }
        if (not isinstance(start_idx, (int, np.integer)) or
                not isinstance(end_idx, (int, np.integer)) or
                start_idx < 0 or end_idx >= len(self.prices) or end_idx <= start_idx):
            result = {**base, "status": "UNKNOWN", "reason": "INVALID_OR_INSUFFICIENT_PATTERN_WINDOW",
                      "start_idx": start_idx, "end_idx": end_idx, "hypotheses": []}
            self.rule_of_proportion_audits.append(deepcopy(result))
            return result

        side = float(square_side_px)
        if not np.isfinite(side) or side <= 0:
            raise ValueError("square_side_px must be finite and positive.")
        pscale = self._positive_scale(
            chart_price_scale_px_per_unit if chart_price_scale_px_per_unit is not None
            else self.chart_price_scale_px_per_unit,
            "chart_price_scale_px_per_unit",
        )
        tscale = self._positive_scale(
            chart_time_scale_px_per_unit if chart_time_scale_px_per_unit is not None
            else self.chart_time_scale_px_per_unit,
            "chart_time_scale_px_per_unit",
        )

        values = self.prices[start_idx:end_idx + 1].astype(float)
        duration = float(end_idx - start_idx)
        start_price = float(values[0])
        end_price = float(values[-1])
        net_change = end_price - start_price
        price_low = float(np.min(values))
        price_high = float(np.max(values))
        full_range = price_high - price_low
        furthest_excursion = float(np.max(np.abs(values - start_price)))
        class_evidence = self._first_two_wave_retracement(start_idx, end_idx)

        requested = str(action_type).strip().upper().replace("-", "_")
        if requested in {"AUTO", "UNKNOWN", "UNRESOLVED"}:
            # Preserve both action-class geometries. The first-wave retracement
            # marks evidence compatibility, but does not canonically discard
            # the competing class interpretation.
            action_types = ["DIRECTIONAL", "NON_DIRECTIONAL"]
            class_selection = "BOTH_CLASSES_RETAINED_WITH_SOURCE_RETRACEMENT_EVIDENCE"
        elif requested in {"DIRECTIONAL", "NON_DIRECTIONAL"}:
            action_types = [requested]
            class_selection = "CALLER_SUPPLIED_CANDIDATE_CLASS"
        else:
            raise ValueError("action_type must be AUTO, DIRECTIONAL, NON_DIRECTIONAL, or UNKNOWN.")

        hypotheses: list[dict[str, Any]] = []
        for candidate_class in action_types:
            if candidate_class == "DIRECTIONAL":
                movement = abs(net_change)
                current_geometry: dict[str, Any]
                rescalings: list[dict[str, Any]] = []
                if movement <= 0:
                    current_geometry = {
                        "status": "UNKNOWN",
                        "reason": "ZERO_NET_DIRECTIONAL_DISPLACEMENT",
                    }
                elif pscale is None or tscale is None:
                    current_geometry = {
                        "status": "UNKNOWN",
                        "reason": "EXPLICIT_CURRENT_CHART_AXIS_CALIBRATION_MISSING",
                        "price_scale_px_per_unit": pscale,
                        "time_scale_px_per_unit": tscale,
                    }
                else:
                    horizontal_px = duration * tscale
                    vertical_px = movement * pscale
                    square_side = max(horizontal_px, vertical_px)
                    short_axis_deviation = (square_side - min(horizontal_px, vertical_px)) / square_side
                    acceptable = short_axis_deviation <= 0.25 + 1e-12
                    current_geometry = {
                        "status": "WITHIN_25_PERCENT_GUIDANCE" if acceptable else "OUTSIDE_25_PERCENT_GUIDANCE",
                        "horizontal_extent_px": float(horizontal_px),
                        "vertical_net_extent_px": float(vertical_px),
                        "reference_square_side_px": float(square_side),
                        "horizontal_deviation_fraction_of_side": float(abs(square_side - horizontal_px) / square_side),
                        "vertical_deviation_fraction_of_side": float(abs(square_side - vertical_px) / square_side),
                        "short_axis_deviation_fraction_of_side": float(short_axis_deviation),
                        "approximate_progression_angle_degrees": float(np.degrees(np.arctan2(vertical_px, horizontal_px))),
                        "source_tolerance_fraction": 0.25,
                        "source_tolerance_semantics": "NO_MORE_THAN_25_PERCENT_OF_ONE_SQUARE_SIDE_ON_EITHER_AXIS",
                        "intermediate_path_shape": self._directional_path_shape_metrics(
                            values, 1 if net_change > 0 else -1, pscale, tscale
                        ),
                    }

                if movement > 0:
                    fit_time = side / duration
                    fit_price = side / movement
                    rescalings.append({
                        "strategy": "FIT_BOTH_AXES_TO_SQUARE",
                        "target_square_side_px": side,
                        "price_scale_px_per_unit": float(fit_price),
                        "time_scale_px_per_unit": float(fit_time),
                        "expected_horizontal_extent_px": side,
                        "expected_vertical_net_extent_px": side,
                        "scale_factors_vs_current": {
                            "price": float(fit_price / pscale) if pscale else None,
                            "time": float(fit_time / tscale) if tscale else None,
                        },
                        "intermediate_path_shape": self._directional_path_shape_metrics(
                            values, 1 if net_change > 0 else -1, fit_price, fit_time
                        ),
                        "selected": False,
                    })
                    if tscale is not None:
                        hold_time_price = duration * tscale / movement
                        rescalings.append({
                            "strategy": "HOLD_TIME_AXIS_RESCALE_PRICE_AXIS",
                            "price_scale_px_per_unit": float(hold_time_price),
                            "time_scale_px_per_unit": float(tscale),
                            "intermediate_path_shape": self._directional_path_shape_metrics(
                                values, 1 if net_change > 0 else -1, hold_time_price, tscale
                            ),
                            "selected": False,
                        })
                    if pscale is not None:
                        hold_price_time = movement * pscale / duration
                        rescalings.append({
                            "strategy": "HOLD_PRICE_AXIS_RESCALE_TIME_AXIS",
                            "price_scale_px_per_unit": float(pscale),
                            "time_scale_px_per_unit": float(hold_price_time),
                            "intermediate_path_shape": self._directional_path_shape_metrics(
                                values, 1 if net_change > 0 else -1, pscale, hold_price_time
                            ),
                            "selected": False,
                        })

                measured_class = class_evidence.get("candidate_action_class")
                class_consistency = (
                    "UNAVAILABLE" if measured_class is None else
                    "AGREES" if measured_class == candidate_class else "CONTRADICTS_CALLER_OR_BRANCH_CLASS"
                )
                hypotheses.append({
                    "action_class": candidate_class,
                    "source_class_evidence_consistency": class_consistency,
                    "status": current_geometry["status"],
                    "reason": "DIRECTIONAL_ACTION_APPROXIMATES_DIAGONAL_OF_PERFECT_SQUARE",
                    "current_geometry": current_geometry,
                    "rescaling_alternatives": rescalings,
                    "source_guidance": {
                        "target": "BOTTOM_LEFT_TO_TOP_RIGHT_OR_TOP_LEFT_TO_BOTTOM_RIGHT",
                        "ideal_progression_angle_degrees": 45.0,
                        "real_time_deviation_limit_fraction_of_square_side": 0.25,
                        "continue_existing_charts": True,
                        "new_shorter_term_chart_only_after_dramatically_different_progression": True,
                    },
                    "selected": False,
                })
            else:
                if contracting is None:
                    reference_modes = ["FULL_OBSERVED_PRICE_RANGE", "FURTHEST_EXCURSION_FROM_PATTERN_START"]
                else:
                    reference_modes = ["FURTHEST_EXCURSION_FROM_PATTERN_START" if contracting
                                       else "FULL_OBSERVED_PRICE_RANGE"]
                mode_hypotheses = []
                for reference_mode in reference_modes:
                    vertical_reference = full_range if reference_mode == "FULL_OBSERVED_PRICE_RANGE" else furthest_excursion
                    if vertical_reference <= 0:
                        scale_candidate = None
                    else:
                        scale_candidate = (0.5 * side) / vertical_reference
                    current_geometry = None
                    if pscale is not None and tscale is not None and vertical_reference > 0:
                        horizontal_px = duration * tscale
                        vertical_px = vertical_reference * pscale
                        measured_ratio = vertical_px / horizontal_px if horizontal_px else None
                        endpoint_midpoint_pct = (
                            ((end_price - price_low) / full_range) * 100.0 if full_range > 0 else None
                        )
                        current_geometry = {
                            "status": "MEASURED_ONLY_NO_NUMERIC_SOURCE_TOLERANCE",
                            "horizontal_extent_px": float(horizontal_px),
                            "vertical_reference_extent_px": float(vertical_px),
                            "vertical_to_horizontal_ratio": float(measured_ratio) if measured_ratio is not None else None,
                            "source_target_vertical_to_horizontal_ratio": 0.5,
                            "ratio_deviation_from_target": float(measured_ratio - 0.5) if measured_ratio is not None else None,
                            "endpoint_position_within_observed_price_range_pct": float(endpoint_midpoint_pct) if endpoint_midpoint_pct is not None else None,
                            "endpoint_distance_from_vertical_midpoint_percentage_points": (
                                float(abs(endpoint_midpoint_pct - 50.0)) if endpoint_midpoint_pct is not None else None
                            ),
                            "source_midpoint_target_pct": 50.0,
                        }
                    else:
                        current_geometry = {
                            "status": "UNKNOWN_CURRENT_CALIBRATION_OR_ZERO_REFERENCE",
                            "reason": "CURRENT_AXIS_SCALES_OR_NONZERO_PRICE_REFERENCE_REQUIRED_FOR_MEASUREMENT",
                            "price_scale_px_per_unit": pscale,
                            "time_scale_px_per_unit": tscale,
                        }
                    mode_hypotheses.append({
                        "reference_mode": reference_mode,
                        "vertical_reference_price_length": float(vertical_reference),
                        "recommended_rescaling": ({
                            "strategy": "HALF_SQUARE_VERTICAL_COVERAGE",
                            "target_square_side_px": side,
                            "price_scale_px_per_unit": float(scale_candidate),
                            "time_scale_px_per_unit": float(side / duration),
                            "expected_horizontal_extent_px": side,
                            "expected_vertical_reference_extent_px": float(0.5 * side),
                            "selected": False,
                        } if scale_candidate is not None else None),
                        "current_geometry": current_geometry,
                        "selected": False,
                    })
                measured_class = class_evidence.get("candidate_action_class")
                class_consistency = (
                    "UNAVAILABLE" if measured_class is None else
                    "AGREES" if measured_class == candidate_class else "CONTRADICTS_CALLER_OR_BRANCH_CLASS"
                )
                hypotheses.append({
                    "action_class": candidate_class,
                    "source_class_evidence_consistency": class_consistency,
                    "status": "MEASURED_ONLY_SOURCE_TOLERANCE_UNQUANTIFIED",
                    "reason": "NON_DIRECTIONAL_ACTION_APPROXIMATELY_HALF_SQUARE; NO NUMERIC_ACCEPTANCE_BAND_IN_SOURCE",
                    "geometry_alternatives": mode_hypotheses,
                    "source_guidance": {
                        "up_and_down_periods": "APPROXIMATELY_HALF_OF_A_PERFECT_SQUARE",
                        "horizontal_period_terminal": "AROUND_VERTICAL_50_PERCENT_RETRACEMENT_POINT",
                        "contracting_pattern_alternative": "FURTHEST_PRICE_LEVEL_FROM_PATTERN_BEGINNING_AROUND_50_PERCENT_POINT",
                    },
                    "selected": False,
                })

        result = {
            **base,
            "status": "CANDIDATE_GEOMETRY_AUDIT",
            "reason": "RULE_OF_PROPORTION_RESCALE_OPTIONS_GENERATED_WITHOUT_MUTATING_SOURCE_DATA_OR_CHART_SCALES",
            "start_idx": int(start_idx),
            "end_idx": int(end_idx),
            "start_price": start_price,
            "end_price": end_price,
            "duration_time_units": duration,
            "observed_price_low": price_low,
            "observed_price_high": price_high,
            "observed_full_price_range": float(full_range),
            "observed_furthest_excursion_from_start": float(furthest_excursion),
            "observed_net_price_change": float(net_change),
            "first_two_wave_class_evidence": class_evidence,
            "class_selection": class_selection,
            "requested_action_type": requested,
            "current_axis_scales": {
                "price_scale_px_per_unit": pscale,
                "time_scale_px_per_unit": tscale,
                "both_explicit": pscale is not None and tscale is not None,
            },
            "target_square_side_px": side,
            "hypotheses": hypotheses,
        }
        self.rule_of_proportion_audits.append(deepcopy(result))
        return result

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def observe(self) -> "NeelyMonowaveEvidenceEngine":
        self.turning_points = self._extract_turning_points()
        self.raw_waves = self._waves_from_turning_points(self.turning_points)
        self.candidate_waves = deepcopy(self.raw_waves)
        self.adjusted_waves = deepcopy(self.raw_waves)
        self.neutrality_zones = []
        self.blocked_zones = []
        self.unresolved_zones = []
        self.neutrality_context_audits = []
        self.terminal_candidate = self._terminal_candidate()

        if self.detect_neutrality:
            self._neutrality_pass()
        return self

    def evidence_report(self) -> dict[str, Any]:
        return {
            "engine": ENGINE_VERSION,
            "certification_authority": CERTIFICATION_AUTHORITY,
            "structural_mutation_allowed": STRUCTURAL_MUTATION_ALLOWED,
            "certifying": False,
            "proportion_mode": self.proportion_mode,
            "price_per_bar": self.price_per_bar,
            "calibration_status": self.calibration_status,
            "rule_of_proportion_audits": deepcopy(self.rule_of_proportion_audits),
            "neutrality_context_audits": deepcopy(self.neutrality_context_audits),
            "source_geometry": {"required": self.require_source_geometry,
                                "calibrated": self.source_geometry_calibrated,
                                "price_scale_px_per_unit": self.chart_price_scale_px_per_unit,
                                "time_scale_px_per_unit": self.chart_time_scale_px_per_unit,
                                "rule": "CH3 45-degree chart-plane test; exactly 45 degrees excluded"},
            "counts": {
                "turning_points": len(self.turning_points),
                "raw_waves": len(self.raw_waves),
                "candidate_waves": len(self.candidate_waves),
                "adjusted_waves": len(self.adjusted_waves),
                "neutrality_zones": len(self.neutrality_zones),
                "blocked_zones": len(self.blocked_zones),
                "unresolved_zones": len(self.unresolved_zones),
            },
            "terminal_candidate": deepcopy(self.terminal_candidate),
            "status_separation": {
                "BLOCKED_is_not_FAILED": True,
                "SYNTHETIC_is_not_OBSERVED": True,
                "CANDIDATE_is_not_CERTIFIED": True,
                "ADJUSTED_is_not_CERTIFIED": True,
            },
            "certification_boundary": (
                "Observation and candidate generation only. Structural certification "
                "belongs downstream (CH3-CH12 / approved structural provider)."
            ),
        }

    def to_dataframe(self, plane: str = "adjusted") -> pd.DataFrame:
        source = {
            "raw": self.raw_waves,
            "candidate": self.candidate_waves,
            "adjusted": self.adjusted_waves,
        }.get(plane)
        if source is None:
            raise ValueError("plane must be 'raw', 'candidate', or 'adjusted'.")
        return pd.DataFrame([w.as_dict() for w in source])

    # ------------------------------------------------------------------
    # Deterministic raw observation
    # ------------------------------------------------------------------
    def _extract_turning_points(self) -> List[TurningPoint]:
        tps: List[TurningPoint] = [
            TurningPoint(
                idx=0,
                price=float(self.prices[0]),
                time=self.times[0],
                reason="series_start",
            )
        ]

        direction = 0
        anchor = 0
        for i in range(1, self.prices.size):
            p = float(self.prices[i])
            if direction == 0:
                if p > self.prices[anchor]:
                    direction = 1
                elif p < self.prices[anchor]:
                    direction = -1
                else:
                    continue

            if direction == 1 and p < self.prices[i - 1]:
                tps.append(TurningPoint(
                    idx=i - 1,
                    price=float(self.prices[i - 1]),
                    time=self.times[i - 1],
                    reason="direction_change_up_to_down",
                ))
                direction = -1
                anchor = i - 1
            elif direction == -1 and p > self.prices[i - 1]:
                tps.append(TurningPoint(
                    idx=i - 1,
                    price=float(self.prices[i - 1]),
                    time=self.times[i - 1],
                    reason="direction_change_down_to_up",
                ))
                direction = 1
                anchor = i - 1

        return tps

    def _waves_from_turning_points(self, tps: Sequence[TurningPoint]) -> List[Monowave]:
        waves: List[Monowave] = []
        for a, b in zip(tps[:-1], tps[1:]):
            delta = float(b.price - a.price)
            if delta == 0:
                continue
            waves.append(Monowave(
                start_idx=a.idx,
                end_idx=b.idx,
                start_price=a.price,
                end_price=b.price,
                direction=1 if delta > 0 else -1,
                start_time=a.time,
                end_time=b.time,
                status=MonowaveStatus.RAW,
                source=MonowaveSource.DIRECT,
                confidence=Confidence.DETERMINISTIC,
                certifying=False,
                notes=["one_price_per_time_unit_direct_observation"],
            ))
        return waves

    def _terminal_candidate(self) -> Optional[dict[str, Any]]:
        if not self.turning_points:
            return None
        start = self.turning_points[-1]
        end_idx = self.prices.size - 1
        if end_idx <= start.idx:
            return None
        end_price = float(self.prices[-1])
        delta = end_price - start.price
        direction = "UP" if delta > 0 else "DOWN" if delta < 0 else "FLAT"
        return {
            "status": MonowaveStatus.UNRESOLVED.value,
            "completed": False,
            "certifying": False,
            "start_idx": start.idx,
            "start_price": float(start.price),
            "start_time": str(start.time),
            "current_idx": end_idx,
            "current_price": end_price,
            "current_time": str(self.times[-1]),
            "direction": direction,
            "reason": "terminal_move_has_not_yet_reversed; not_a_completed_monowave",
        }

    # ------------------------------------------------------------------
    # Rule of Neutrality: candidate generation only
    # ------------------------------------------------------------------
    def _is_horizontal_candidate(self, w: Monowave) -> bool:
        if self.source_geometry_calibrated:
            geometry = self.audit_neutrality_geometry(w.start_idx, w.end_idx)
            return geometry["status"] == "CONSIDER_NEUTRALITY"
        # Legacy range-normalized scan is retained only to avoid silently
        # dropping possible zones. The source geometry gate below will hold
        # these candidates UNKNOWN until explicit chart calibration is given.
        if self.price_per_bar is None:
            return False
        dt = max(1, w.time_span)
        return (w.price_range / dt) < self.slope_factor * self.price_per_bar

    @staticmethod
    def _direction(w: Monowave) -> int:
        return int(w.direction)

    def _aspect1_source_exception(self, prev: Monowave, zone_end: Monowave) -> str | None:
        """Return a source-grounded Aspect-1 exclusion reason, if observable.

        Chapter 3 warns against Aspect 1 when the monowave under endpoint
        transference is retraced by <61.8% before its end is exceeded, and when
        the proposed termination would be displaced beyond 38.2% of that wave.
        The first test uses only observations available in this input series.
        """
        wave_range = float(prev.price_range)
        if wave_range <= 0:
            return "A1_SKIP_UNTESTABLE_ZERO_RANGE_MONOWAVE"
        shifted_distance = abs(float(zone_end.end_price) - float(prev.end_price))
        if shifted_distance / wave_range > 0.382:
            return "A1_SKIP_SHIFT_BEYOND_38_2_PERCENT_OF_MONOWAVE_RANGE"

        start = max(0, int(prev.end_idx))
        end = len(self.prices)
        tail = self.prices[start:end]
        if tail.size < 2:
            return None
        if prev.direction > 0:
            breached = np.where(tail > float(prev.end_price))[0]
            if breached.size:
                first = int(breached[0])
                pre_breach = tail[:first + 1]
                retracement = max(0.0, float(prev.end_price) - float(np.min(pre_breach))) / wave_range
                if retracement < 0.618:
                    return "A1_SKIP_RETRACE_LT_61_8_PERCENT_THEN_PRIOR_END_EXCEEDED"
        elif prev.direction < 0:
            breached = np.where(tail < float(prev.end_price))[0]
            if breached.size:
                first = int(breached[0])
                pre_breach = tail[:first + 1]
                retracement = max(0.0, float(np.max(pre_breach)) - float(prev.end_price)) / wave_range
                if retracement < 0.618:
                    return "A1_SKIP_RETRACE_LT_61_8_PERCENT_THEN_PRIOR_END_EXCEEDED"
        return None

    def _aspect2_drift_is_compatible(self, start_idx: int, end_idx: int, direction: int) -> tuple[bool, dict[str, Any]]:
        """Source rule: no individual data point may drift counter to the waves."""
        if start_idx < 0 or end_idx >= len(self.prices) or end_idx <= start_idx:
            return False, {"status": "UNTESTABLE_INVALID_OR_INSUFFICIENT_PRICE_WINDOW"}
        segment = self.prices[start_idx:end_idx + 1]
        changes = np.diff(segment)
        counter = np.where(changes < 0)[0] if direction > 0 else np.where(changes > 0)[0]
        return counter.size == 0, {
            "status": "PASS" if counter.size == 0 else "FAIL_COUNTER_DIRECTIONAL_DATA_POINT",
            "same_direction": "UP" if direction > 0 else "DOWN" if direction < 0 else "UNRESOLVED",
            "sample_start_idx": start_idx, "sample_end_idx": end_idx,
            "counter_directional_step_indices": [int(start_idx + i) for i in counter.tolist()],
            "price_point_count": int(segment.size),
            "source_rule": "ANY_SINGLE_COUNTER_DIRECTIONAL_DATA_POINT_DISQUALIFIES_ASPECT_2"}

    def _neutrality_pass(self) -> None:
        """Populate source-constrained neutrality hypotheses without mutating raw evidence."""
        if not self.raw_waves:
            return
        horiz = [self._is_horizontal_candidate(w) for w in self.raw_waves]
        zones: List[Tuple[int, int]] = []
        i = 0
        while i < len(self.raw_waves):
            if horiz[i]:
                j = i
                while j < len(self.raw_waves) and horiz[j]:
                    j += 1
                zones.append((i, j - 1))
                i = j
            else:
                i += 1

        candidate = deepcopy(self.raw_waves)
        adjusted = deepcopy(self.raw_waves)

        # Work backwards so replacement indices remain local to candidate/adjusted.
        for zi, zj in reversed(zones):
            before_dir = self.raw_waves[zi - 1].direction if zi > 0 else 0
            after_dir = self.raw_waves[zj + 1].direction if zj + 1 < len(self.raw_waves) else 0
            prev = self.raw_waves[zi - 1] if zi > 0 else None
            zone_start_wave = self.raw_waves[zi]
            zone_end_wave = self.raw_waves[zj]
            span_start = int(zone_start_wave.start_idx)
            span_end = int(zone_end_wave.end_idx)
            zone_span = span_end - span_start
            geometry_audit = self.audit_neutrality_geometry(span_start, span_end)
            measured_receipt, measured_gate = self._build_measured_neutrality_receipt(span_start, span_end)
            geometry_audit["measured_evidence_receipt"] = deepcopy(measured_receipt) if measured_receipt else None
            geometry_audit["measured_evidence_verification"] = deepcopy(measured_gate)
            if measured_receipt is not None and measured_receipt.get("status") != geometry_audit.get("status"):
                measured_receipt = None
                measured_gate = {"status": "BLOCKED", "reason": "MEASURED_CH2_CHART_GEOMETRY_DISAGREES_WITH_LOCAL_PRICE_PATH"}
                geometry_audit["measured_evidence_receipt"] = None
                geometry_audit["measured_evidence_verification"] = deepcopy(measured_gate)
            if self.require_source_geometry and (geometry_audit["status"] != "CONSIDER_NEUTRALITY" or measured_receipt is None):
                status = (MonowaveStatus.UNRESOLVED if geometry_audit["status"] == "UNKNOWN"
                          else MonowaveStatus.BLOCKED)
                reason = ("CH3_NEUTRALITY_MEASURED_EVIDENCE_UNKNOWN:" + str(measured_gate.get("reason") or geometry_audit.get("reason"))
                          if geometry_audit["status"] == "CONSIDER_NEUTRALITY" and measured_receipt is None else
                          "CH3_NEUTRALITY_GEOMETRY_UNKNOWN:" + str(geometry_audit["reason"])
                          if status == MonowaveStatus.UNRESOLVED else
                          "CH3_NEUTRALITY_GEOMETRY_OUTSIDE_45_DEGREE_CONSIDERATION_REGION")
                zone = NeutralityZone(
                    wave_indices=(zi, zj), before_dir=before_dir, after_dir=after_dir,
                    aspect=None, status=status, reason=reason,
                    hypotheses=[{"id":"GEOMETRY-45-DEGREE-GATE", "type":"SOURCE_RULE_TRACE",
                                 "status":geometry_audit["status"], "certifying":False}],
                    geometry_audit=geometry_audit)
                self.neutrality_zones.append(zone)
                self.unresolved_zones.append(deepcopy(zone))
                if status == MonowaveStatus.BLOCKED:
                    self.blocked_zones.append(deepcopy(zone))
                continue

            # Aspect 1 requires two observed counter-directional waves. Do not
            # transform before checking the two explicit Chapter 3 exclusions.
            if before_dir != 0 and after_dir != 0 and before_dir != after_dir and prev is not None:
                exception = self._aspect1_source_exception(prev, zone_end_wave)
                if exception is not None:
                    zone = NeutralityZone(
                        wave_indices=(zi - 1, zj), before_dir=before_dir, after_dir=after_dir,
                        aspect=1, status=MonowaveStatus.UNRESOLVED, reason=exception,
                        hypotheses=[{"id":"A1-MERGE", "type":"TRANSFORM_CANDIDATE",
                                     "status":"WITHHELD_BY_CH3_SOURCE_EXCEPTION", "certifying":False,
                                     "source_exclusion":exception,
                                     "price_endpoint_shift":abs(float(zone_end_wave.end_price)-float(prev.end_price)),
                                     "reference_wave_range":float(prev.price_range)}], geometry_audit=geometry_audit)
                    self.neutrality_zones.append(zone)
                    self.unresolved_zones.append(deepcopy(zone))
                    continue
                merged = Monowave(
                    start_idx=prev.start_idx, end_idx=zone_end_wave.end_idx,
                    start_price=prev.start_price, end_price=zone_end_wave.end_price,
                    direction=prev.direction, start_time=prev.start_time, end_time=zone_end_wave.end_time,
                    aspect=1, status=MonowaveStatus.NEUTRALITY_TRANSFORM_CANDIDATE,
                    source=MonowaveSource.ASPECT1, confidence=Confidence.HEURISTIC,
                    certifying=False, notes=["aspect1_counter_directional_horizontal_zone",
                        "ch3_exceptions_checked_before_candidate_generation"])
                zone = NeutralityZone(
                    wave_indices=(zi - 1, zj), before_dir=before_dir, after_dir=after_dir,
                    aspect=1, status=MonowaveStatus.NEUTRALITY_TRANSFORM_CANDIDATE,
                    reason="counter_directional_horizontal_zone_source_exceptions_passed",
                    hypotheses=[{"id":"A1-MERGE", "type":"TRANSFORM_CANDIDATE",
                                 "status":MonowaveStatus.NEUTRALITY_TRANSFORM_CANDIDATE.value,
                                 "certifying":False, "source_exceptions_checked":True}], geometry_audit=geometry_audit)
                self.neutrality_zones.append(zone)
                candidate[zi - 1:zj + 1] = [deepcopy(merged)]
                adjusted[zi - 1:zj + 1] = [deepcopy(merged)]
                continue

            # Aspect 2 is not a fallback for a missing/contradictory context.
            # It requires same-direction waves on both sides of the horizontal zone.
            if before_dir == 0 or after_dir == 0 or before_dir != after_dir:
                zone = NeutralityZone(
                    wave_indices=(zi, zj), before_dir=before_dir, after_dir=after_dir,
                    aspect=None, status=MonowaveStatus.BLOCKED,
                    reason="NEUTRALITY_ASPECT_CONTEXT_NOT_ESTABLISHED",
                    hypotheses=[{"id":"A1", "type":"UNRESOLVED_ASPECT", "status":"NOT_EVALUATED_MISSING_OR_CONTRADICTORY_NEIGHBOR", "certifying":False},
                                {"id":"A2", "type":"UNRESOLVED_ASPECT", "status":"NOT_EVALUATED_MISSING_OR_CONTRADICTORY_NEIGHBOR", "certifying":False}], geometry_audit=geometry_audit)
                self.neutrality_zones.append(zone)
                self.blocked_zones.append(deepcopy(zone))
                self.unresolved_zones.append(deepcopy(zone))
                continue

            drift_ok, drift_trace = self._aspect2_drift_is_compatible(span_start, span_end, before_dir)
            if not drift_ok:
                zone = NeutralityZone(
                    wave_indices=(zi, zj), before_dir=before_dir, after_dir=after_dir,
                    aspect=2, status=MonowaveStatus.UNRESOLVED,
                    reason="ASPECT2_DISQUALIFIED_COUNTER_DIRECTIONAL_HORIZONTAL_DRIFT",
                    hypotheses=[{"id":"A2-MERGE", "type":"TRANSFORM_CANDIDATE", "status":"REJECTED_BY_CH3_NEUTRALITY_GATE", "certifying":False},
                                {"id":"A2-SPLIT", "type":"SYNTHETIC_CANDIDATE", "status":"REJECTED_BY_CH3_NEUTRALITY_GATE", "certifying":False},
                                {"id":"A2-DRIFT-AUDIT", "type":"SOURCE_RULE_TRACE", "status":"FAIL", "trace":drift_trace, "certifying":False}], geometry_audit=geometry_audit)
                self.neutrality_zones.append(zone)
                self.unresolved_zones.append(deepcopy(zone))
                continue

            zone_key = self._zone_key(span_start, span_end)
            multi_unit = zone_span > 1
            if multi_unit:
                boundary_spec = self.aspect2_segment_boundaries.get(zone_key)
                split_audit = self.audit_aspect2_three_segment_boundaries(
                    span_start, span_end, before_dir, boundary_spec)
                self.neutrality_context_audits.append({"zone_key": zone_key,
                    "aspect": 2, "audit_type": "MANDATORY_THREE_SEGMENT_BOUNDARIES",
                    **deepcopy(split_audit)})
                hypotheses = [
                    {"id": "A2-MERGE", "type": "TRANSFORM_CANDIDATE",
                     "status": "NOT_ALLOWED_FOR_MULTI_UNIT_HORIZONTAL_PERIOD",
                     "reason": "CHAPTER_3_REQUIRES_THREE_SEGMENTS_WHEN_SPAN_EXCEEDS_ONE_TIME_UNIT",
                     "selected": False, "certifying": False},
                    {"id": "A2-SPLIT", "type": "SOURCE_BOUNDARY_SPLIT_CANDIDATE",
                     "status": split_audit["status"], "audit": deepcopy(split_audit),
                     "selected": False, "certifying": False},
                    {"id": "A2-DRIFT-AUDIT", "type": "SOURCE_RULE_TRACE",
                     "status": "PASS", "trace": drift_trace, "certifying": False},
                ]
                if split_audit["status"] != "PASS":
                    status = MonowaveStatus.BLOCKED if split_audit["status"] == "UNKNOWN" else MonowaveStatus.UNRESOLVED
                    reason = ("ASPECT2_MULTI_UNIT_PERIOD_REQUIRES_THREE_SOURCE_REFERENCED_SEGMENTS:" +
                              str(split_audit.get("reason")))
                    zone = NeutralityZone(wave_indices=(zi, zj), before_dir=before_dir,
                        after_dir=after_dir, aspect=2, status=status, reason=reason,
                        hypotheses=hypotheses, geometry_audit=geometry_audit)
                    self.neutrality_zones.append(zone)
                    if status == MonowaveStatus.BLOCKED:
                        self.blocked_zones.append(deepcopy(zone))
                    self.unresolved_zones.append(deepcopy(zone))
                    continue

                # Both internal boundaries have been independently reconciled to
                # exact CH2 analytical points and the namespaced SDE candidate.
                # Preserve these three observed segments as candidates only.
                split_waves = []
                indices = [span_start, *split_audit["boundary_indices"], span_end]
                for seg_i, (a, b) in enumerate(zip(indices[:-1], indices[1:]), start=1):
                    delta = float(self.prices[b] - self.prices[a])
                    split_waves.append(Monowave(
                        start_idx=a, end_idx=b, start_price=float(self.prices[a]),
                        end_price=float(self.prices[b]), direction=1 if delta > 0 else -1 if delta < 0 else 0,
                        start_time=self.times[a], end_time=self.times[b], aspect=2,
                        status=MonowaveStatus.NEUTRALITY_CANDIDATE,
                        source=MonowaveSource.ASPECT2_SPLIT, confidence=Confidence.HEURISTIC,
                        certifying=False,
                        notes=["content_bound_ch2_sde_point_endpoints_independently_replayed",
                               "source_rule_three_segment_candidate_only_no_selection",
                               f"segment_number_{seg_i}"]))
                zone = NeutralityZone(wave_indices=(zi, zj), before_dir=before_dir,
                    after_dir=after_dir, aspect=2, status=MonowaveStatus.NEUTRALITY_CANDIDATE,
                    reason="MANDATORY_THREE_SEGMENT_CANDIDATE_PRESERVED_WITHOUT_SELECTION",
                    hypotheses=hypotheses + [{"id":"A2-THREE-SEGMENTS", "type":"OBSERVED_BOUNDARY_CANDIDATES",
                        "status":"CANDIDATE_ONLY", "segments":[w.as_dict() for w in split_waves],
                        "selected":False, "certifying":False}], geometry_audit=geometry_audit)
                self.neutrality_zones.append(zone)
                candidate[zi:zj + 1] = split_waves
                continue

            # At exactly one time unit the book makes Aspect-2 contextual.
            # Do not infer source context from ATR, caller booleans, or free-form
            # references. The context evaluator must independently replay CH3/CH4/
            # CH5/CH7/CH8/CH12 source engines against the same immutable candidate
            # and CH2/SDE evidence envelope. Preserve both transform hypotheses.
            # Legacy caller-supplied context is diagnostic-only. The measured path
            # uses a distinct input slot and independently replays source engines.
            legacy_context_diagnostic = self.aspect2_context_evidence.get(zone_key)
            context_evidence = self.aspect2_source_engine_inputs.get(zone_key)
            measured_binding = None
            if isinstance(measured_receipt, Mapping):
                measured_binding = {
                    "candidate_id": measured_receipt.get("candidate_id"),
                    "candidate_identity_sha256": measured_receipt.get("candidate_identity_sha256"),
                    "timeframe": measured_receipt.get("timeframe"),
                    "ch2_receipt_sha256": measured_receipt.get("ch2_receipt_sha256"),
                    "series_sha256": measured_receipt.get("ch2_series_sha256"),
                    "instrument_provenance_sha256": measured_receipt.get("instrument_provenance_sha256"),
                    "sde_ledger_sha256": measured_receipt.get("sde_ledger_sha256"),
                }
            context_audit = self.audit_aspect2_one_unit_context(context_evidence, measured_binding)
            self.neutrality_context_audits.append({"zone_key": zone_key,
                "aspect": 2, "audit_type": "ONE_TIME_UNIT_CONTEXT", **deepcopy(context_audit),
                "legacy_caller_context_ignored": legacy_context_diagnostic is not None})
            hypotheses = [
                {"id": "A2-MERGE", "type": "TRANSFORM_CANDIDATE",
                 "status": "POSSIBLE_ALTERNATIVE_NOT_SELECTED",
                 "reason": "IGNORE_HORIZONTAL_ACTION_AS_ONE_LARGER_MONOWAVE",
                 "selected": False, "certifying": False},
                {"id": "A2-SPLIT", "type": "THREE_SEGMENT_CANDIDATE",
                 "status": "POSSIBLE_ALTERNATIVE_REQUIRES_SOURCE_BOUNDARIES",
                 "reason": "DO_NOT_CREATE_EQUAL_THIRDS_OR_INFER_INTERNAL_PIVOTS",
                 "selected": False, "certifying": False},
                {"id": "A2-CONTEXT", "type": "SOURCE_RULE_TRACE",
                 "status": context_audit["status"], "trace": deepcopy(context_audit),
                 "selected": False, "certifying": False},
                {"id": "A2-DRIFT-AUDIT", "type": "SOURCE_RULE_TRACE",
                 "status": "PASS", "trace": drift_trace, "certifying": False},
            ]
            if context_audit["status"] == "CONTEXT_SUPPORTS_ASPECT2_CANDIDATE":
                status = MonowaveStatus.NEUTRALITY_CANDIDATE
                reason = "ONE_UNIT_ASPECT2_CONTEXT_SUPPORTS_REVIEW; BOTH_TRANSFORMS_RETAINED_UNSELECTED"
            elif context_audit["status"] == "DO_NOT_APPLY_ASPECT2":
                status = MonowaveStatus.BLOCKED
                reason = "SOURCE_CONTEXT_PROBLEM_DISQUALIFIES_ONE_UNIT_ASPECT2:creates_standard_pattern_problems"
            else:
                status = MonowaveStatus.UNRESOLVED
                reason = "ONE_UNIT_ASPECT2_CONTEXT_UNRESOLVED:" + str(context_audit.get("reason"))
            zone = NeutralityZone(wave_indices=(zi, zj), before_dir=before_dir,
                after_dir=after_dir, aspect=2, status=status, reason=reason,
                hypotheses=hypotheses, geometry_audit=geometry_audit)
            self.neutrality_zones.append(zone)
            if status == MonowaveStatus.BLOCKED:
                self.blocked_zones.append(deepcopy(zone))
            if status in {MonowaveStatus.BLOCKED, MonowaveStatus.UNRESOLVED}:
                self.unresolved_zones.append(deepcopy(zone))
            # No candidate/adjusted wave replacement here. The Rule of Neutrality
            # review is candidate evidence, not authority to choose merge or split.

        self.candidate_waves = candidate
        self.adjusted_waves = adjusted
        self._assert_non_certifying_planes()

    # ------------------------------------------------------------------
    # Explicit synthetic Aspect-2 split proposal (never used as a source split)
    # ------------------------------------------------------------------
    def propose_aspect2_split(self, wave: Monowave) -> List[Monowave]:
        if wave.time_span < 3:
            return []
        start_idx = wave.start_idx
        end_idx = wave.end_idx
        duration = end_idx - start_idx
        idx1 = start_idx + duration // 3
        idx2 = start_idx + (2 * duration) // 3

        def segment(a: int, b: int) -> Monowave:
            delta = float(self.prices[b] - self.prices[a])
            direction = 1 if delta > 0 else -1 if delta < 0 else 0
            return Monowave(
                start_idx=a,
                end_idx=b,
                start_price=float(self.prices[a]),
                end_price=float(self.prices[b]),
                direction=direction,
                start_time=self.times[a],
                end_time=self.times[b],
                aspect=2,
                status=MonowaveStatus.NEUTRALITY_CANDIDATE,
                source=MonowaveSource.ASPECT2_SPLIT,
                confidence=Confidence.SYNTHETIC,
                certifying=False,
                notes=["synthetic_equal_third_split_candidate_only", "requires_downstream_visual_validation"],
            )

        out = [segment(start_idx, idx1), segment(idx1, idx2), segment(idx2, end_idx)]
        for item in out:
            if item.direction == 0:
                item.notes.append("FLAT_SUBSEGMENT_REQUIRES_REVIEW")
        return out

    def _assert_non_certifying_planes(self) -> None:
        for plane in (self.raw_waves, self.candidate_waves, self.adjusted_waves):
            if any(bool(w.certifying) for w in plane):
                raise AssertionError("Neely evidence engine cannot emit certifying waves.")

    def contract_snapshot(self) -> dict[str, Any]:
        return {
            "engine": ENGINE_VERSION,
            "certification_authority": CERTIFICATION_AUTHORITY,
            "structural_mutation_allowed": False,
            "terminal_move_completed_by_detector": False,
            "aspect2_equal_thirds_certifying": False,
            "blocked_distinct_from_failed": True,
            "raw_plane_mutated_by_engine": False,
            "candidate_plane_certifying": False,
            "adjusted_plane_certifying": False,
            "chapter3_neutrality_exceptions_executed": True,
            "chapter3_aspect2_counter_drift_disqualifies": True,
            "mandatory_three_segment_split_above_one_time_unit": True,
            "chapter3_45_degree_neutrality_geometry_executed": True,
            "chapter3_directional_quadrant_45_degree_geometry_executed": True,
            "chapter3_one_unit_aspect2_context_requires_measured_source_engine_replay": True,
            "chapter3_caller_tested_flags_admissible": False,
            "chapter3_legacy_aspect2_context_field_is_diagnostic_only": True,
            "chapter3_aspect2_source_engine_inputs_use_separate_contract_field": True,
            "chapter3_atr_significance_satisfies_neutrality": False,
            "chapter3_multi_unit_aspect2_requires_three_source_referenced_segments": True,
            "chapter3_aspect2_context_never_selects_merge_or_split": True,
            "chapter3_rule_of_proportion_rescaling_candidates_executed": True,
            "rule_of_proportion_rescaling_is_non_mutating": True,
            "non_directional_source_tolerance_not_invented": True,
            "neutrality_geometry_requires_explicit_axis_calibration": True,
            "neutrality_geometry_exactly_45_degrees_excluded": True,
        }
