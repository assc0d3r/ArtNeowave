#!/usr/bin/env python3
"""Immutable V4.17-M3-DNA-GOSPEL execution contract.

This module is the machine-readable source of truth for execution order and
promotion boundaries. Consumer modules must not define a second sequence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Tuple

ARCHITECTURE_ID: Final[str] = "V4.17-M3-DNA-GOSPEL"
CANONICAL_IDENTITY: Final[str] = (
    "NEOWAVE V4.17 M3 CH3–CH12 + SDE DNA/GOSPEL Guarded Runtime"
)
SDE_VERSION: Final[str] = "SDE-1.0"
BRIDGE_VERSION: Final[str] = "CH3-SCG-BRIDGE-1.0"
EXECUTION_POLICY: Final[Tuple[str, ...]] = (
    "FAIL-CLOSED",
    "NO-SKIP",
    "NO-REORDER",
    "NO-SILENT-SUBSTITUTION",
    "NO-FABRICATION",
)
MASTER_EXECUTION_SEQUENCE: Final[Tuple[str, ...]] = (
    "DATA",
    "COMPLETED_BARS",
    "SDE_DISCOVERY",
    "CH3",
    "CH4",
    "CH5",
    "CH6",
    "CH7",
    "CH8",
    "CH9",
    "CH10",
    "CH11",
    "CH12",
    "SCENARIOS",
    "POST_BOOK",
    "MTF",
    "SUPPORTING_INTELLIGENCE",
    "NRVE",
    "SCG",
    "CONSISTENCY",
    "MQG",
    "LEVEL_LOCK",
    "STANCE",
    "DECISION_MAP",
    "FORECAST",
    "DELTA",
    "INFOGRAPHIC",
    "DISCLOSURE",
    "AUDIT",
)
CHAPTER_SEQUENCE: Final[Tuple[str, ...]] = tuple(f"CH{i}" for i in range(3, 13))
# Chapter 7 executes and contributes structural evidence, but cannot grant or veto final lock.
NON_GATING_CHAPTERS: Final[Tuple[str, ...]] = ("CH7", "CH11")
ACTIVE_CERTIFICATION_CHAPTERS: Final[Tuple[str, ...]] = tuple(
    chapter for chapter in CHAPTER_SEQUENCE if chapter not in NON_GATING_CHAPTERS
)
CHAPTER_GATE_NAMES: Final[Tuple[str, ...]] = (
    "CH3_PRELIMINARY_ANALYSIS", "CH4_INTERMEDIARY_OBSERVATIONS",
    "CH5_CENTRAL_CONSIDERATIONS", "CH6_POST_CONSTRUCTIVE_LOGIC",
    "CH7_CONCLUSIONS", "CH8_COMPLEX_CONSTRUCTION",
    "CH9_BASIC_NEELY_EXTENSIONS", "CH10_ADVANCED_LOGIC_RULES",
    "CH11_ADVANCED_PROGRESS_LABELS", "CH12_SOURCE_TIGHTENING",
)
NON_GATING_CHAPTER_GATE_NAMES: Final[Tuple[str, ...]] = ("CH7_CONCLUSIONS", "CH11_ADVANCED_PROGRESS_LABELS")
ACTIVE_CERTIFICATION_GATE_NAMES: Final[Tuple[str, ...]] = tuple(
    name for name in CHAPTER_GATE_NAMES if name not in NON_GATING_CHAPTER_GATE_NAMES
)

# Supporting layers are evidence-only; canonical structure stays behind the firewall.
STRUCTURAL_MUTATION_ALLOWED: Final[bool] = False
DECISION_MAP_SOURCE: Final[str] = "LOCKED_FINALIZED_LEVELS_ONLY"
INFOGRAPHIC_ROLE: Final[str] = "COMPOSITION_ONLY"
SDE_PROMOTION_STATE: Final[str] = "DISCOVERED_NOT_PROMOTED"
CH2_INSTRUMENT_PROVENANCE_REQUIRED: Final[bool] = True
CH2_RAW_OHLC_RANGE_CHANNEL_SEPARATE: Final[bool] = True
CH2_RAW_OHLC_SDE_FALLBACK_ALLOWED: Final[bool] = False
CH3_NEUTRALITY_MEASURED_SOURCE_EVIDENCE_REQUIRED: Final[bool] = True
CH3_NEUTRALITY_ATR_SUBSTITUTION_ALLOWED: Final[bool] = False
CH3_NEUTRALITY_CALLER_TESTED_FLAG_ADMISSIBLE: Final[bool] = False
STRUCTURAL_IDENTITY_STATES: Final[Tuple[str, ...]] = ("IMPULSE", "CORRECTION", "AMBIGUOUS")
FORMATION_STATUS_STATES: Final[Tuple[str, ...]] = ("CURRENT_CANDIDATE", "CERTIFIED", "REJECTED", "UNRESOLVED")
WAVE_LIFECYCLE_STATES: Final[Tuple[str, ...]] = ("PROVISIONAL", "DEVELOPING", "COMPLETE_CANDIDATE", "CONFIRMED_COMPLETE", "INVALIDATED", "REJECTED", "UNRESOLVED")
TARGET_STATES: Final[Tuple[str, ...]] = ("TARGET_CALCULATED", "TARGET_ACTIVE", "TARGET_CONFIRMED", "TARGET_INVALIDATED", "TARGET_LOCKED", "TARGET_UNTESTABLE", "TARGET_NOT_APPLICABLE")
DOWNSTREAM_ROLES: Final[dict[str, str]] = {"FORECAST":"CONSUME", "DELTA":"COMPARE", "INFOGRAPHIC":"RENDER", "DISCLOSURE":"EXPLAIN", "AUDIT":"PROVE"}

@dataclass(frozen=True)
class DNAContract:
    architecture_id: str = ARCHITECTURE_ID
    canonical_identity: str = CANONICAL_IDENTITY
    sde_version: str = SDE_VERSION
    bridge_version: str = BRIDGE_VERSION
    execution_policy: Tuple[str, ...] = EXECUTION_POLICY
    sequence: Tuple[str, ...] = MASTER_EXECUTION_SEQUENCE
    chapters: Tuple[str, ...] = CHAPTER_SEQUENCE
    non_gating_chapters: Tuple[str, ...] = NON_GATING_CHAPTERS
    active_certification_chapters: Tuple[str, ...] = ACTIVE_CERTIFICATION_CHAPTERS
    structural_mutation_allowed: bool = STRUCTURAL_MUTATION_ALLOWED
    decision_map_source: str = DECISION_MAP_SOURCE
    infographic_role: str = INFOGRAPHIC_ROLE
    sde_promotion_state: str = SDE_PROMOTION_STATE
    structural_identity_states: Tuple[str, ...] = STRUCTURAL_IDENTITY_STATES
    formation_status_states: Tuple[str, ...] = FORMATION_STATUS_STATES
    wave_lifecycle_states: Tuple[str, ...] = WAVE_LIFECYCLE_STATES
    target_states: Tuple[str, ...] = TARGET_STATES

MASTER_DNA: Final[DNAContract] = DNAContract()


def validate_sequence(observed: list[str] | tuple[str, ...] | None) -> None:
    if observed is None or tuple(observed) != MASTER_EXECUTION_SEQUENCE:
        raise ValueError("ARCHITECTURE_SEQUENCE_MISMATCH")


def as_dict() -> dict:
    return {
        "architecture_id": MASTER_DNA.architecture_id,
        "canonical_identity": MASTER_DNA.canonical_identity,
        "sde_version": MASTER_DNA.sde_version,
        "bridge_version": MASTER_DNA.bridge_version,
        "execution_policy": list(MASTER_DNA.execution_policy),
        "required_sequence": list(MASTER_DNA.sequence),
        "chapter_sequence": list(MASTER_DNA.chapters),
        "non_gating_chapters": list(MASTER_DNA.non_gating_chapters),
        "active_certification_chapters": list(MASTER_DNA.active_certification_chapters),
        "non_gating_chapter_gate_names": list(NON_GATING_CHAPTER_GATE_NAMES),
        "active_certification_gate_names": list(ACTIVE_CERTIFICATION_GATE_NAMES),
        "structural_mutation_allowed": MASTER_DNA.structural_mutation_allowed,
        "decision_map_source": MASTER_DNA.decision_map_source,
        "infographic_role": MASTER_DNA.infographic_role,
        "sde_promotion_state": MASTER_DNA.sde_promotion_state,
        "structural_identity_states": list(MASTER_DNA.structural_identity_states),
        "formation_status_states": list(MASTER_DNA.formation_status_states),
        "wave_lifecycle_states": list(MASTER_DNA.wave_lifecycle_states),
        "target_states": list(MASTER_DNA.target_states),
        "downstream_roles": dict(DOWNSTREAM_ROLES),
        "target_calculation_activation_confirmation_lock_separation": True,
        "blocked_not_failed": True,
        "ch2_instrument_provenance_required": CH2_INSTRUMENT_PROVENANCE_REQUIRED,
        "ch2_raw_ohlc_range_channel_separate": CH2_RAW_OHLC_RANGE_CHANNEL_SEPARATE,
        "ch2_raw_ohlc_sde_fallback_allowed": CH2_RAW_OHLC_SDE_FALLBACK_ALLOWED,
        "ch3_neutrality_measured_source_evidence_required": CH3_NEUTRALITY_MEASURED_SOURCE_EVIDENCE_REQUIRED,
        "ch3_neutrality_atr_substitution_allowed": CH3_NEUTRALITY_ATR_SUBSTITUTION_ALLOWED,
        "ch3_neutrality_caller_tested_flag_admissible": CH3_NEUTRALITY_CALLER_TESTED_FLAG_ADMISSIBLE,
    }
