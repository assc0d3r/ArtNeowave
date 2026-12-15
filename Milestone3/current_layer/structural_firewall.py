from __future__ import annotations
from copy import deepcopy
from typing import Any, Mapping

STRUCTURAL_FIELDS = {
    "wave_endpoints", "wave_labels", "degree", "pattern_family", "structure_series",
    "scenario_lifecycle", "structural_activation", "structural_invalidation",
    "finalized_structural_levels", "target_activation_states"
}


def snapshot_core(state: Mapping[str, Any]) -> dict:
    return deepcopy({k: state.get(k) for k in STRUCTURAL_FIELDS if k in state})


def run_current_layer_isolated(current_engine, payload: Mapping[str, Any], canonical_state: Mapping[str, Any]):
    before = snapshot_core(canonical_state)
    safe_payload = deepcopy(dict(payload))
    result = current_engine.run_extension_audit(safe_payload)
    # Current layer output is not permitted to assert mutation authority.
    if result.get("structural_mutation_allowed") is not False:
        raise AssertionError("Current layer did not return structural_mutation_allowed=false")
    after = snapshot_core(canonical_state)
    if after != before:
        raise AssertionError("Current layer mutated Master-Bible structural state")
    return result
