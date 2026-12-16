"""Adapter from the existing Neely L1-L7 evidence result into CH3 Layer 8.

No L1-L7 object is edited. The adapter appends evidence columns only.
"""
from __future__ import annotations
from typing import Any, Mapping
from neely_preconstructive import Layer8Engine

ENGINE = "CH3-PRE-STRUCTURE-L8-ADAPTER-1.0"
CERTIFICATION_AUTHORITY = "NONE"
STRUCTURAL_MUTATION_ALLOWED = False

def apply_layer8(table, *, engine: Layer8Engine | None = None):
    engine = engine or Layer8Engine()
    out = engine.classify_table(table)
    # Explicit invariant: Layer 8 must not turn source candidates into a selected label.
    if "selected_structure_label" in out.columns:
        out["selected_structure_label"] = None
    return out

def report() -> dict[str, Any]:
    return {
        "engine": ENGINE,
        "source_engine_layers": "L1-L7 existing Neely evidence engine",
        "output": "additive Layer-8 evidence columns",
        "layers_1_to_7_mutated": False,
        "structural_mutation_allowed": STRUCTURAL_MUTATION_ALLOWED,
        "certification_authority": CERTIFICATION_AUTHORITY,
    }
