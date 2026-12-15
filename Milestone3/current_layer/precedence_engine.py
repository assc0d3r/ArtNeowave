from __future__ import annotations
from copy import deepcopy
from typing import Any, Mapping


def deep_merge_precedence(base_contract: Mapping[str, Any], extension_layer: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively merge an extension layer over a baseline without losing nested siblings.

    The baseline is never mutated. Mapping values merge recursively; scalar/list values
    from the later layer replace the earlier value. This function is for rule/config
    contracts only, not canonical structural state.
    """
    merged = deepcopy(dict(base_contract))
    for key, value in extension_layer.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge_precedence(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def apply_source_precedence(base_contract: Mapping[str, Any], extension_layer: Mapping[str, Any], *, active_source: str, supersedes: str) -> dict[str, Any]:
    """Apply a later source layer while preserving non-colliding baseline rules."""
    merged = deep_merge_precedence(base_contract, extension_layer)
    merged.setdefault("_provenance", {})
    merged["_provenance"] = deep_merge_precedence(
        merged.get("_provenance", {}),
        {"precedence": {"active_source": active_source, "supersedes": supersedes}},
    )
    return merged
