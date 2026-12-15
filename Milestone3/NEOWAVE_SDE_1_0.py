#!/usr/bin/env python3
"""Compatibility entry point for the governed SDE-1.0 ABI.

The implementation lives under current_layer as the SDE-1.1 adaptive,
multi-degree capability layer.  This wrapper intentionally loads that module by
absolute sibling path so importlib-based bridge execution cannot lose the
current_layer directory from sys.path.
"""
from __future__ import annotations

from pathlib import Path
import importlib.util
import sys

_IMPL_PATH = Path(__file__).resolve().parent / "current_layer" / "NEOWAVE_SDE_1_1_ADAPTIVE_MONOWAVE.py"
_IMPL_NAME = "neowave_sde11_capability_impl"

_spec = importlib.util.spec_from_file_location(_IMPL_NAME, _IMPL_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"Unable to load governed SDE-1.1 capability layer: {_IMPL_PATH}")
_mod = importlib.util.module_from_spec(_spec)
sys.modules[_IMPL_NAME] = _mod
_spec.loader.exec_module(_mod)

# Preserve the legacy SDE-1.0 callable surface while exporting the capability
# metadata and helper symbols expected by governed downstream tests.
for _name, _value in vars(_mod).items():
    if _name.startswith("__"):
        continue
    globals()[_name] = _value
