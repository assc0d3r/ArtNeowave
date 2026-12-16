#!/usr/bin/env python3
"""Canonical Chapter 12 Missing Waves policy shared by CH12-ST and L17.

Source basis: Mastering Elliott Wave, Chapter 12, Missing Waves, printed
pages 12-61..12-66 (PDF physical pages 483..488).

The policy deliberately separates *possibility* from proof that a wave is
actually missing. A missing-wave hypothesis remains open for every observed
point count strictly above half the published minimum and strictly below
twice that minimum. Such an open hypothesis is never a certification PASS.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Optional

POLICY_VERSION = "CH12-MW-POLICY-1.0"
SOURCE = {
    "authority": "MASTER_BIBLE_CH12",
    "printed": "12-61..12-66",
    "pdf_pages": [483, 484, 485, 486, 487, 488],
}

# Closed canonical minimum registry. The values are the pattern-family
# minima already represented by the two v3.3.109 implementations, reconciled
# to the source-family distinctions (including ending-triangle variants).
MINIMUM_DATA_POINTS = {
    "IMPULSE": 8,
    "ZIGZAG": 5,
    "FLAT": 5,
    "TRIANGLE": 8,
    "DOUBLE_FLAT_OR_ZIGZAG": 10,
    "DOUBLE_ENDING_TRIANGLE": 13,
    "TRIPLE_FLAT_OR_ZIGZAG": 15,
    "TRIPLE_ENDING_TRIANGLE": 18,
}

_PATTERN_ALIASES = {
    "IMPULSE": "IMPULSE",
    "IMPULSION": "IMPULSE",
    "TRENDING_IMPULSE": "IMPULSE",
    "TERMINAL_IMPULSE": "IMPULSE",
    "TERMINAL": "IMPULSE",
    "ZIGZAG": "ZIGZAG",
    "ZIGZAG_NORMAL": "ZIGZAG",
    "ZIGZAG_TRUNCATED": "ZIGZAG",
    "ZIGZAG_ELONGATED": "ZIGZAG",
    "FLAT": "FLAT",
    "FLAT_COMMON": "FLAT",
    "FLAT_B_FAILURE": "FLAT",
    "FLAT_C_FAILURE": "FLAT",
    "FLAT_DOUBLE_FAILURE": "FLAT",
    "FLAT_ELONGATED": "FLAT",
    "FLAT_IRREGULAR": "FLAT",
    "FLAT_IRREGULAR_FAILURE": "FLAT",
    "FLAT_RUNNING": "FLAT",
    "TRIANGLE": "TRIANGLE",
    "TRIANGLE_CONTRACTING": "TRIANGLE",
    "TRIANGLE_EXPANDING": "TRIANGLE",
    "CONTRACTING_TRIANGLE": "TRIANGLE",
    "EXPANDING_TRIANGLE": "TRIANGLE",
    "DOUBLE_FLAT_OR_ZIGZAG": "DOUBLE_FLAT_OR_ZIGZAG",
    "DOUBLE_ZIGZAG": "DOUBLE_FLAT_OR_ZIGZAG",
    "DOUBLE_FLAT": "DOUBLE_FLAT_OR_ZIGZAG",
    "DOUBLE_ENDING_TRIANGLE": "DOUBLE_ENDING_TRIANGLE",
    "DOUBLE_COMBINATION": "DOUBLE_ENDING_TRIANGLE",
    "DOUBLE_THREE": "DOUBLE_ENDING_TRIANGLE",
    "DOUBLE_COMBINATION_ZIGZAG_START": "DOUBLE_ENDING_TRIANGLE",
    "DOUBLE_COMBINATION_FLAT_START": "DOUBLE_ENDING_TRIANGLE",
    "TRIPLE_FLAT_OR_ZIGZAG": "TRIPLE_FLAT_OR_ZIGZAG",
    "TRIPLE_ZIGZAG": "TRIPLE_FLAT_OR_ZIGZAG",
    "TRIPLE_FLAT": "TRIPLE_FLAT_OR_ZIGZAG",
    "TRIPLE_ENDING_TRIANGLE": "TRIPLE_ENDING_TRIANGLE",
    "TRIPLE_COMBINATION": "TRIPLE_ENDING_TRIANGLE",
    "TRIPLE_THREE": "TRIPLE_ENDING_TRIANGLE",
    "TRIPLE_COMBINATION_ZIGZAG_START": "TRIPLE_ENDING_TRIANGLE",
    "TRIPLE_COMBINATION_FLAT_START": "TRIPLE_ENDING_TRIANGLE",
}

# Public alias-expanded view preserves the legacy lookup surface while keeping
# one canonical minimum per source-defined family.
PATTERN_MINIMUMS = {
    alias: MINIMUM_DATA_POINTS[canonical]
    for alias, canonical in _PATTERN_ALIASES.items()
}


@dataclass(frozen=True)
class MissingWaveDecision:
    policy_version: str
    pattern_key: Optional[str]
    minimum_data_points: Optional[int]
    observed_data_points: Optional[int]
    half_minimum: Optional[float]
    twice_minimum: Optional[int]
    state: str
    possibility_open: Optional[bool]
    strength: str
    reason: str

    @property
    def certifiable_clear(self) -> bool:
        return self.possibility_open is False and self.state.startswith("REJECTED_")


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value)).strip().upper()


def normalize_pattern_key(pattern: Any) -> Optional[str]:
    raw = _enum_value(pattern)
    return _PATTERN_ALIASES.get(raw)


def minimum_for(pattern: Any) -> Optional[int]:
    key = normalize_pattern_key(pattern)
    return MINIMUM_DATA_POINTS.get(key) if key else None


def normalize_point_count(value: Any) -> Optional[int]:
    """Accept only exact non-boolean integer counts; never truncate/coerce."""
    if isinstance(value, bool) or isinstance(value, (str, bytes, bytearray)):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    # Permit integer-valued finite numeric scalars (e.g. numpy.int64) only
    # when they are genuinely integral; never truncate 12.7 to 12.
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numeric) or numeric < 0 or not numeric.is_integer():
        return None
    return int(numeric)


def evaluate_missing_wave_count(pattern: Any, observed_data_points: Any) -> MissingWaveDecision:
    key = normalize_pattern_key(pattern)
    minimum = MINIMUM_DATA_POINTS.get(key) if key else None
    observed = normalize_point_count(observed_data_points)
    if minimum is None:
        return MissingWaveDecision(
            POLICY_VERSION, key, None, observed, None, None,
            "UNTESTABLE", None, "UNKNOWN",
            "Pattern is absent from the closed Chapter 12 Missing Waves minimum registry.",
        )
    if observed is None or observed == 0:
        return MissingWaveDecision(
            POLICY_VERSION, key, minimum, observed, minimum / 2.0, 2 * minimum,
            "UNTESTABLE", None, "UNKNOWN",
            "A positive exact integer count of completed source points is required.",
        )

    half = minimum / 2.0
    twice = 2 * minimum
    if observed <= half:
        state = "REJECTED_TOO_FEW_POINTS"
        possibility_open = False
        strength = "ELIMINATED_BY_LOW_DENSITY_BOUNDARY"
        reason = "Observed count is at or below 50% of the published minimum."
    elif observed < minimum:
        state = "MISSING_WAVE_STRONGLY_INDICATED_IF_LABELS_VALID"
        possibility_open = True
        strength = "STRONGLY_INDICATED"
        reason = "Count is above 50% but below the published minimum; the missing-wave hypothesis remains open and strongly indicated if labels are valid."
    elif observed < twice:
        state = "MISSING_WAVE_POSSIBLE_DECREASING_WITH_ADDITIONAL_POINTS"
        possibility_open = True
        strength = "POSSIBLE_DECREASING"
        reason = "Count meets the minimum but remains below 2× the minimum; possibility decreases with additional points but is not eliminated."
    else:
        state = "REJECTED_TOO_MANY_POINTS"
        possibility_open = False
        strength = "ELIMINATED_BY_HIGH_DENSITY_BOUNDARY"
        reason = "Observed count is at least 2× the published minimum."

    return MissingWaveDecision(
        POLICY_VERSION, key, minimum, observed, half, twice,
        state, possibility_open, strength, reason,
    )


def likely_hidden_correction(pattern: Any, extension: Any) -> Optional[str]:
    """Return only source-conditioned impulse locations; never guess by default."""
    key = normalize_pattern_key(pattern)
    ext = _enum_value(extension)
    if key != "IMPULSE":
        return None
    if ext in {"1ST", "WAVE1", "1ST_WAVE", "WAVE_1"}:
        return "WAVE_4"
    if ext in {"5TH", "WAVE5", "5TH_WAVE", "WAVE_5"}:
        return "WAVE_2"
    return None
