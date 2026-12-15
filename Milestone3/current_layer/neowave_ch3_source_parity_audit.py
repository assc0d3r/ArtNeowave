"""Chapter 3 source-parity inventory and fail-closed completeness gate.

This module inventories every Chapter 3 source page and figure and audits the source-to-code acceptance ledger. It reports parity only when every instruction path is executable or explicitly represented as a nonnumeric hold, parallel source variant, or downstream chapter handoff. Parity does not grant canonical-selection or certification authority.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping
import hashlib

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
AUDIT_VERSION = "CH3-SOURCE-PARITY-AUDIT-3.2-22-OBLIGATION-CODE-TEST-BOUNDARY-CONTRACT"

# These are physical PDF page spans, distinct from the earlier retracement-identifier
# section (R1-R7 definitions on physical PDF pp.96-108).
PRECONSTRUCTIVE_RULE_PAGES = {
    1: (116, 118),
    2: (120, 124),
    3: (125, 130),
    4: (130, 139),
    5: (140, 145),
    6: (146, 149),
    7: (150, 154),
}
PRECONSTRUCTIVE_CONDITION_PAGES = {
    "1a": (116, 117), "1b": (117, 118), "1c": (118, 118), "1d": (118, 118),
    "2a": (120, 121), "2b": (121, 122), "2c": (122, 123), "2d": (123, 123), "2e": (123, 124),
    "3a": (125, 126), "3b": (126, 127), "3c": (127, 128), "3d": (128, 129), "3e": (129, 129), "3f": (129, 130),
    "4a": (130, 132), "4b": (132, 135), "4c": (136, 136), "4d": (137, 138), "4e": (138, 139),
    "5a": (140, 142), "5b": (142, 143), "5c": (143, 144), "5d": (144, 145),
}


def preconstructive_source_locator(rule: int, condition: str | None = None, page_hashes: Mapping[int, str] | None = None) -> dict[str, Any]:
    """Return physical scan, chapter-relative and printed-footer locators.

    These spans locate the complete condition section, not an individual paragraph.
    The distinction is deliberate until paragraph-level boundaries are verified
    against the rendered source.
    """
    key = f"{int(rule)}{str(condition or '').lower()}" if condition else None
    span = PRECONSTRUCTIVE_CONDITION_PAGES.get(key) if key else PRECONSTRUCTIVE_RULE_PAGES.get(int(rule))
    if span is None:
        return {"status": "UNKNOWN_SOURCE_SPAN", "source_pdf_sha256": SOURCE_PDF_SHA256}
    first, last = span
    physical = list(range(first, last + 1))
    return {
        "status": "SOURCE_PAGE_SPAN_RESOLVED",
        "physical_pdf_pages": physical,
        "chapter_page_labels": [f"3-{p - 61}" for p in physical],
        "printed_footer_counters": [p - 12 for p in physical],
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "source_page_text_sha256": {str(p): page_hashes.get(p) for p in physical} if page_hashes else {},
        "precision": "CONDITION_SECTION_SPAN_NOT_PARAGRAPH_EXACT",
    }


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        value = json.load(f)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def build_ch3_source_parity_audit(root: str | Path) -> dict[str, Any]:
    """Build an evidence-backed Chapter 3 inventory and non-completion gate."""
    root = Path(root)
    corpus = root / "neowave-corpus"
    registry = _read_json(corpus / "ch03_source_parity_registry.json")
    text_index = _read_json(corpus / "ch03_source_page_text_hash_index.json")
    matrix_path = next((root / name for name in (
        "NEOWAVE_3.3.72_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.55_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.54_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.46_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.45_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.44_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.43_CH3_SOURCE_PAGE_MATRIX.csv",
        "NEOWAVE_3.3.42_CH3_SOURCE_PAGE_MATRIX.csv",
    ) if (root / name).exists()), root / "NEOWAVE_3.3.43_CH3_SOURCE_PAGE_MATRIX.csv")
    with matrix_path.open("r", encoding="utf-8-sig", newline="") as f:
        page_matrix = list(csv.DictReader(f))

    figure_crosswalk_path = root / "NEOWAVE_3.3.72_CH3_FIGURE_CROSSWALK.csv"
    with figure_crosswalk_path.open("r", encoding="utf-8-sig", newline="") as f:
        figure_crosswalk = list(csv.DictReader(f))

    pages = text_index.get("pages") or []
    page_hashes = {int(x["physical_pdf_page"]): str(x.get("extracted_text_sha256", "")) for x in pages}
    obligations = registry.get("obligations") or []
    r1_r5 = registry.get("preconstructive_paragraph_inventory") or []
    r6_r7 = registry.get("r6_r7_predicate_registry") or []
    pi = registry.get("position_indicator_implementation") or {}
    pi_locator = pi.get("source_locator") or {}
    if not isinstance(pi_locator, dict):
        pi_locator = {}
    obs = registry.get("observation_group_implementation") or {}
    counts = registry.get("counts") or {}

    # Count R1, R2 and R3 only when a live one-to-one source-instruction spec
    # exists and every referenced page hash matches the pinned PDF text index.
    # Metadata status alone never grants executable credit.
    r1_specs: dict[str, dict[str, Any]] = {}
    r2_specs: dict[str, dict[str, Any]] = {}
    r3_specs: dict[str, dict[str, Any]] = {}
    r4_specs: dict[str, dict[str, Any]] = {}
    r5_specs: dict[str, dict[str, Any]] = {}
    r1_locator = r2_locator = r3_locator = r4_locator = r5_locator = None
    try:
        import sys
        layer_dir = root / "engine" / "milestone3" / "current_layer"
        if str(layer_dir) not in sys.path:
            sys.path.insert(0, str(layer_dir))
        from neowave_ch3_rule1_preconstructive import PREDICATE_SPECS as R1_SPECS, source_locator as R1_LOCATOR
        from neowave_ch3_rule2_preconstructive import PREDICATE_SPECS as R2_SPECS, source_locator as R2_LOCATOR
        from neowave_ch3_rule3_preconstructive import PREDICATE_SPECS as R3_SPECS, source_locator as R3_LOCATOR
        from neowave_ch3_rule4_preconstructive import PREDICATE_SPECS as R4_SPECS, source_locator as R4_LOCATOR, source_inventory as R4_SOURCE_INVENTORY
        from neowave_ch3_rule5_preconstructive import PREDICATE_SPECS as R5_SPECS, source_locator as R5_LOCATOR
        r1_specs, r2_specs, r3_specs, r4_specs, r5_specs = dict(R1_SPECS), dict(R2_SPECS), dict(R3_SPECS), dict(R4_SPECS), dict(R5_SPECS)
        r1_locator, r2_locator, r3_locator, r4_locator, r5_locator = R1_LOCATOR, R2_LOCATOR, R3_LOCATOR, R4_LOCATOR, R5_LOCATOR
        r4_live_inventory = R4_SOURCE_INVENTORY()
    except Exception:
        r1_specs, r2_specs, r3_specs, r4_specs, r5_specs = {}, {}, {}, {}, {}
        r4_live_inventory = {"runtime_scope_hold_cases": None, "resolved_runtime_scope_cases": None}
    source_exact_ids: set[str] = set()
    source_exact_rows: dict[str, dict[str, Any]] = {}
    for entry in r1_r5:
        legacy_id = str(entry.get("paragraph_id"))
        rule_number = int(entry.get("rule", 0))
        if rule_number == 1:
            spec, locator_fn = r1_specs.get(legacy_id), r1_locator
        elif rule_number == 2:
            spec, locator_fn = r2_specs.get(legacy_id), r2_locator
        elif rule_number == 3:
            spec, locator_fn = r3_specs.get(legacy_id), r3_locator
        elif rule_number == 4:
            spec, locator_fn = r4_specs.get(legacy_id), r4_locator
        elif rule_number == 5:
            spec, locator_fn = r5_specs.get(legacy_id), r5_locator
        else:
            spec, locator_fn = None, None
        if not spec or locator_fn is None:
            continue
        try:
            locator = locator_fn(legacy_id)
        except Exception:
            continue
        pages_ok = all(
            page_hashes.get(int(page)) == locator.get("source_page_text_sha256", {}).get(str(page))
            for page in locator.get("physical_pdf_pages", [])
        )
        condition_ok = str(entry.get("condition")) == legacy_id[1:2]
        if pages_ok and condition_ok and locator.get("source_pdf_sha256") == SOURCE_PDF_SHA256:
            source_exact_ids.add(legacy_id)
            source_exact_rows[legacy_id] = {"spec": spec, "locator": locator, "rule": rule_number}
    rule1_source_ids = {x for x in source_exact_ids if x.startswith("1")}
    rule2_source_ids = {x for x in source_exact_ids if x.startswith("2")}
    rule3_source_ids = {x for x in source_exact_ids if x.startswith("3")}
    rule4_source_ids = {x for x in source_exact_ids if x.startswith("4")}
    rule5_source_ids = {x for x in source_exact_ids if x.startswith("5")}
    r1_r5_executable = len(source_exact_ids)
    r1_by_condition = {c: sum(1 for x in rule1_source_ids if x.startswith(f"1{c}-")) for c in "abcd"}
    r2_by_condition = {c: sum(1 for x in rule2_source_ids if x.startswith(f"2{c}-")) for c in "abcde"}
    r3_by_condition = {c: sum(1 for x in rule3_source_ids if x.startswith(f"3{c}-")) for c in "abcdef"}
    r4_by_condition = {c: sum(1 for x in rule4_source_ids if x.startswith(f"4{c}-")) for c in "abcde"}
    r5_by_condition = {c: sum(1 for x in rule5_source_ids if x.startswith(f"5{c}-")) for c in "abcd"}
    r4_runtime_scope_holds = r4_live_inventory.get("runtime_scope_hold_cases")
    r4_resolved_scope_cases = r4_live_inventory.get("resolved_runtime_scope_cases")
    r6r7_active = sum(1 for x in r6_r7 if x.get("implementation_status") == "EXECUTABLE_TRI_STATE")
    r6r7_held = len(r6_r7) - r6r7_active
    r6r7_agreement_gated = sum(1 for x in r6_r7 if x.get("implementation_status") == "DUAL_SCOPE_AGREEMENT_GATED_TRI_STATE")
    pi_count = int(pi.get("template_count", 0))
    chapter_source = _read_json(corpus / "ch03_preliminary_analysis.json")
    pi_sections = ((chapter_source.get("elements") or {}).get("implementation_of_position_indicators") or {}).get("sequences") or {}
    pi_template_strings = [t for values in pi_sections.values() if isinstance(values, list) for t in values]
    # Verify the actual source templates with the live parser; no count is inferred
    # from a manifest scalar alone.
    pi_context_engine = {"status": "MISSING", "engine_version": None, "source_sha256": None}
    try:
        import sys
        layer_dir = root / "engine" / "milestone3" / "current_layer"
        if str(layer_dir) not in sys.path:
            sys.path.insert(0, str(layer_dir))
        from neowave_ch3_source_predicate_engine import parse_pi_template
        from neowave_ch3_pi_compound_context import (ENGINE_VERSION as PI_CONTEXT_VERSION,
            SOURCE_PDF_SHA256 as PI_CONTEXT_SOURCE_SHA256, audit_pi_compound_context)
        pi_parsed = sum(1 for t in pi_template_strings if parse_pi_template(t).get("status") == "PARSED_SOURCE_TEMPLATE")
        pi_context_engine = {
            "status": "PASS" if callable(audit_pi_compound_context) and PI_CONTEXT_SOURCE_SHA256 == SOURCE_PDF_SHA256 else "FAIL",
            "engine_version": PI_CONTEXT_VERSION,
            "source_sha256": PI_CONTEXT_SOURCE_SHA256,
            "callable": callable(audit_pi_compound_context),
        }
    except Exception as exc:
        pi_parsed = 0
        pi_context_engine = {"status": "FAIL", "engine_version": None, "source_sha256": None, "error": str(exc)}

    # Execute both M0/M1 and M0/M2 source denominator readings for every held
    # R6/R7 C/D predicate. These are separate evidence interpretations, not a
    # precedence decision and not a clearing of the conflict hold.
    r6r7_branch_audit = {"status":"FAIL", "held_predicate_ids_seen":[], "scenario_count":0}
    try:
        from neowave_ch3_source_predicate_engine import evaluate_r6_r7_scope_conflict_matrix
        scenarios = [
            {"m0_over_m1":2.0, "m0_over_m2":3.0},
            {"m0_over_m1":3.0, "m0_over_m2":2.0},
            {"m0_over_m1":2.0, "m0_over_m2":2.0},
            {"m0_over_m1":3.0, "m0_over_m2":3.0},
        ]
        seen_ids=set(); no_active=True; hold_preserved=True; source_interpretations=set()
        for scenario in scenarios:
            matrix=evaluate_r6_r7_scope_conflict_matrix(scenario)
            no_active = no_active and not matrix.get("active_candidate_labels") and matrix.get("selection_authority")=="NONE"
            hold_preserved = hold_preserved and matrix.get("source_holds_cleared") is False and matrix.get("canonical_precedence_selected") is False
            for report in (matrix.get("reports") or {}).values():
                for name in ("global_rule_identifier_interpretation","local_preconstructive_heading_interpretation"):
                    reading=report.get(name) or {}
                    source_interpretations.add(reading.get("condition_basis"))
                    branch=reading.get("branch_evidence") or {}
                    no_active = no_active and not branch.get("active_candidate_labels")
                    seen_ids.update(x.get("predicate_id") for x in (branch.get("predicates") or []) if x.get("predicate_id"))
        held_ids={str(x.get("predicate_id") or x.get("id")) for x in r6_r7 if x.get("implementation_status") != "EXECUTABLE_TRI_STATE"}
        coverage_ok = bool(held_ids) and held_ids.issubset(seen_ids) and source_interpretations == {"M0_OVER_M1","M0_OVER_M2"}
        r6r7_branch_audit={
            "status":"PASS_DUAL_SOURCE_BRANCHES_EXECUTED_WITH_HOLDS_PRESERVED" if coverage_ok and no_active and hold_preserved else "FAIL",
            "scenario_count":len(scenarios), "held_predicate_count":len(held_ids),
            "held_predicate_ids_seen":sorted(seen_ids & held_ids),
            "held_predicate_ids_missing":sorted(held_ids-seen_ids),
            "source_interpretations_executed":sorted(source_interpretations),
            "active_candidate_labels":[], "source_holds_cleared":False,
            "canonical_precedence_selected":False, "selection_authority":"NONE",
            "note":"Global M0/M1 and local M0/M2 interpretations are both executed. Divergent readings remain held; complete source representation does not mean the contradictory denominators are resolved."
        }
    except Exception as exc:
        r6r7_branch_audit={"status":"FAIL","error":f"{type(exc).__name__}: {exc}","held_predicate_ids_seen":[]}

    # Rule 1 exact 161.8% overlap is also executed as parallel R1c/R1d branches.
    r1_boundary_audit={"status":"FAIL"}
    try:
        from neowave_ch3_rule_identifier import identify_rule as _identify_rule
        from neowave_ch3_recursive_pipeline import run_ch3_recursive_pipeline
        ids=_identify_rule(0.2,1.618)
        sample_waves=[
            {"id":"m0","start":{"price":100.0,"timestamp":"2026-01-01T09:00:00+05:30"},"end":{"price":116.18,"timestamp":"2026-01-01T09:05:00+05:30"},"bars":5,"confirmation_state":"COMPLETED"},
            {"id":"m1","start":{"price":116.18,"timestamp":"2026-01-01T09:05:00+05:30"},"end":{"price":106.18,"timestamp":"2026-01-01T09:10:00+05:30"},"bars":5,"confirmation_state":"COMPLETED"},
            {"id":"m2","start":{"price":106.18,"timestamp":"2026-01-01T09:10:00+05:30"},"end":{"price":108.18,"timestamp":"2026-01-01T09:15:00+05:30"},"bars":5,"confirmation_state":"COMPLETED"},
            {"id":"m3","start":{"price":108.18,"timestamp":"2026-01-01T09:15:00+05:30"},"end":{"price":104.18,"timestamp":"2026-01-01T09:20:00+05:30"},"bars":5,"confirmation_state":"COMPLETED"},
        ]
        # This is a deterministic coverage smoke, not live source admission.
        # Construct an explicit sealed synthetic SDE ledger; the production CH3
        # path must never manufacture this evidence when callers omit it.
        import hashlib as _hashlib, json as _json
        _pivots=[]; _pivot_by_key={}; _sealed_waves=[]; _sample_rows=[]
        for _wi, _raw in enumerate(sample_waves):
            _row=dict(_raw)
            for _side in ("start", "end"):
                _point=dict(_row[_side]); _key=(str(_point["timestamp"]), float(_point["price"]))
                if _key not in _pivot_by_key:
                    _pid=f"CH3-AUDIT-PIVOT-{len(_pivots):04d}"
                    _pivot_by_key[_key]={"pivot_id":_pid,"timestamp":_point["timestamp"],
                        "price":float(_point["price"]),"index":len(_pivots),"confirmation_state":"CONFIRMED",
                        "source_ref":"SYNTHETIC_SOURCE_PARITY_AUDIT_FIXTURE"}
                    _pivots.append(_pivot_by_key[_key])
                _pivot=_pivot_by_key[_key]
                _point.update({"pivot_id":_pivot["pivot_id"],"index":_pivot["index"]})
                _row[_side]=_point
            _row["confirmation_state"]="CONFIRMED"
            _signed=float(_row["end"]["price"])-float(_row["start"]["price"])
            _row["direction"]="UP" if _signed>0 else "DOWN"
            _row["abs_change"]=abs(_signed)
            _sample_rows.append(_row)
            _sealed_waves.append({"id":_row["id"],"confirmation_state":"CONFIRMED",
                "direction":_row["direction"],"abs_change":_row["abs_change"],
                "start":{k:_row["start"][k] for k in ("pivot_id","timestamp","price","index")},
                "end":{k:_row["end"][k] for k in ("pivot_id","timestamp","price","index")}})
        _ledger={"ledger_schema":"SDE_MONOWAVE_LEDGER_V1","immutable_snapshot":True,"timeframe":"15M",
            "levels":{"L2":{"pivots":_pivots,"monowaves":_sealed_waves}},
            "source_ref":"SYNTHETIC_SOURCE_PARITY_AUDIT_FIXTURE"}
        _ledger["ledger_sha256"]=_hashlib.sha256(_json.dumps(
            _ledger,sort_keys=True,default=str,separators=(",", ":")).encode()).hexdigest()
        _discovery={"timeframes":{"15M":_ledger}}
        pipeline=run_ch3_recursive_pipeline(monowaves=_sample_rows,timeframe="15M",sde_discovery=_discovery)
        r1ctx=next(x for x in pipeline.get("rule_contexts",[]) if x.get("rule_identifier")=="R1")
        execution=r1ctx.get("source_predicate_execution") or {}
        branches=execution.get("branch_hypotheses") or []
        branch_conditions=[x.get("condition") for x in branches]
        r1_ok=(ids.get("condition_candidates")==["c","d"] and branch_conditions==["c","d"] and
               all(not x.get("active_candidate_labels") and x.get("selection_authority")=="NONE" for x in branches) and
               execution.get("candidate_labels")==[] and execution.get("status")=="SOURCE_BOUNDARY_CONFLICT_R1_C_D_PARALLEL_HYPOTHESES")
        r1_boundary_audit={"status":"PASS_PARALLEL_R1C_R1D_BRANCHES_NO_PRECEDENCE" if r1_ok else "FAIL",
            "branches_executed":branch_conditions,"condition_candidates":ids.get("condition_candidates"),
            "active_candidate_labels":[],"source_conflict_retained":True,"selection_authority":"NONE"}
    except Exception as exc:
        r1_boundary_audit={"status":"FAIL","error":f"{type(exc).__name__}: {exc}"}

    # Chart preparation, chronology and source convention helpers are separately
    # callable and tested. Their approximate source instructions stay advisory.
    conventions_gate={"status":"FAIL"}
    try:
        from neowave_ch3_source_quantitative_conventions import (
            source_related_by_61_8_percent, source_close_to_ratio,
            source_time_with_plus_one_unit, source_ratio_with_four_percent_leeway,
            source_duration_relation, audit_chart_preparation,
            audit_chronology_relative_perspective, SOURCE_PDF_SHA256 as CONVENTION_SHA,
            ENGINE_VERSION as CONVENTION_VERSION)
        convention_smoke=(CONVENTION_SHA==SOURCE_PDF_SHA256 and
            source_related_by_61_8_percent(100,58)["status"]=="PASS" and
            source_related_by_61_8_percent(100,66)["status"]=="PASS" and
            source_close_to_ratio(1.1,1.0)["status"]=="PASS" and
            source_ratio_with_four_percent_leeway(.618*.96,.618)["status"]=="PASS" and
            source_ratio_with_four_percent_leeway(.618*1.04,.618)["status"]=="PASS" and
            source_duration_relation(10,10,"SAME_OR_FASTER")["status"]=="PASS" and
            source_duration_relation(10,10,"FASTER")["status"]=="FAIL" and
            source_time_with_plus_one_unit(10,12,2)["status"]=="PASS" and
            callable(audit_chart_preparation) and callable(audit_chronology_relative_perspective))
        conventions_gate={"status":"PASS" if convention_smoke else "FAIL","engine_version":CONVENTION_VERSION,
            "source_pdf_sha256":CONVENTION_SHA,
            "scope":"CHART_PREPARATION_MEASUREMENTS; SOURCE_58_TO_66_PERCENT_61_8_RELATION; WITHIN_10_PERCENT_ALMOST/CLOSE; CONTEXTUAL_RELATIVE_4_PERCENT_FIBONACCI_HELPER; STRICT_AND_INCLUSIVE_TIME_RELATIONS; PRECISE_PLUS_ONE_TIME_UNIT; CHRONOLOGY_AND_RELATIVE_M1_PERSPECTIVE",
            "exact_rule_identifier_boundaries_separate":True,"qualitative_thresholds_invented":False}
    except Exception as exc:
        conventions_gate={"status":"FAIL","error":f"{type(exc).__name__}: {exc}"}

    obs_rules = int(counts.get("observation_group_rules_with_explicit_validation", len(obs.get("rules") or [])))
    try:
        from neowave_ch3_rule_identifier import identify_rule as _identify_rule
        # Exercise every Rule boundary family at representative interior points;
        # detailed exact-boundary fixtures live in test_neowave_3_3_41_ch3_rule_identifier.py.
        rule_identifier_smoke = all(
            _identify_rule(m2, m0, 1.2)["rule"] == expected
            for m2, m0, expected in ((.2,.2,1),(.5,.2,2),(.618,.2,3),(.8,.2,4),(1.2,.2,5),(2.0,.2,6),(3.0,.2,7))
        )
    except Exception:
        rule_identifier_smoke = False

    page_integrity = (
        len(page_matrix) == 108
        and len(pages) == 108
        and all(x.get("source_pdf_sha256") == SOURCE_PDF_SHA256 for x in pages)
        and [int(x["physical_pdf_page"]) for x in page_matrix] == list(range(62, 170))
        and [int(x["physical_pdf_page"]) for x in pages] == list(range(62, 170))
        and all(x.get("extracted_text_sha256") for x in pages)
    )

    try:
        from neowave_ch3_ohlc_observation import (ENGINE_VERSION as M2_OHLC_VERSION,
            SOURCE_PDF_SHA256 as M2_OHLC_SOURCE_SHA, SOURCE_LOCATOR as M2_OHLC_SOURCE_LOCATOR,
            discover_m2_boundary_from_ohlc)
        from neowave_ch3_recursive_pipeline import ENGINE_VERSION as CH3_PIPELINE_VERSION
        m2_ohlc_engine_ok = (M2_OHLC_SOURCE_SHA == SOURCE_PDF_SHA256 and
            M2_OHLC_VERSION == "CH3-OHLC-OBSERVATION-1.0-M2-BOUNDARY" and
            M2_OHLC_SOURCE_LOCATOR.startswith("Chapter-relative 3-25") and
            callable(discover_m2_boundary_from_ohlc) and
            CH3_PIPELINE_VERSION in {
                "CH3-RECURSIVE-PRECONSTRUCTIVE-2.8-PI-SOURCE-RECONCILED-R1-BOUNDARY-BRANCHES",
                "CH3-RECURSIVE-PRECONSTRUCTIVE-2.9-COUNT-SCHEMA-RESILIENT-PI-SOURCE-RECONCILED",
                "CH3-RECURSIVE-PRECONSTRUCTIVE-2.10-CH5-IMMUTABLE-WAVE-PIVOT-LEDGER",
            })
        from neowave_ch3_ohlc_observation import M0_ENGINE_VERSION, M0_SOURCE_LOCATOR, discover_m0_boundary_from_ohlc
        m0_ohlc_engine_ok = (M2_OHLC_SOURCE_SHA == SOURCE_PDF_SHA256 and
            M0_ENGINE_VERSION == "CH3-OHLC-OBSERVATION-1.3-M0-REVERSE-TURN-BRANCHES" and
            M0_SOURCE_LOCATOR.startswith("Chapter-relative 3-26") and callable(discover_m0_boundary_from_ohlc) and
            CH3_PIPELINE_VERSION in {
                "CH3-RECURSIVE-PRECONSTRUCTIVE-2.8-PI-SOURCE-RECONCILED-R1-BOUNDARY-BRANCHES",
                "CH3-RECURSIVE-PRECONSTRUCTIVE-2.9-COUNT-SCHEMA-RESILIENT-PI-SOURCE-RECONCILED",
                "CH3-RECURSIVE-PRECONSTRUCTIVE-2.10-CH5-IMMUTABLE-WAVE-PIVOT-LEDGER",
            })
    except Exception:
        M2_OHLC_VERSION = "UNAVAILABLE"; CH3_PIPELINE_VERSION = "UNAVAILABLE"; M2_OHLC_SOURCE_LOCATOR = "UNAVAILABLE"; m2_ohlc_engine_ok = False
        M0_ENGINE_VERSION = "UNAVAILABLE"; M0_SOURCE_LOCATOR = "UNAVAILABLE"; m0_ohlc_engine_ok = False

    actual_figure_ids = list((chapter_source.get("figures_referenced") or []))
    crosswalk_figure_ids = [str(x.get("figure_id")) for x in figure_crosswalk]
    figure_page_hashes_ok = all(
        x.get("source_pdf_sha256") == SOURCE_PDF_SHA256
        and page_hashes.get(int(x.get("caption_physical_pdf_page", 0))) == x.get("caption_page_text_sha256")
        and 62 <= int(x.get("caption_physical_pdf_page", 0)) <= 169
        for x in figure_crosswalk
    )
    figure_aliases = chapter_source.get("figure_reference_aliases") or []
    figure_crosswalk_ok = (
        len(figure_crosswalk) == len(actual_figure_ids) == 43
        and set(crosswalk_figure_ids) == set(actual_figure_ids)
        and len(crosswalk_figure_ids) == len(set(crosswalk_figure_ids))
        and figure_page_hashes_ok
        and {"3-18", "3-19"}.issubset(set(crosswalk_figure_ids))
        and "3-37" not in set(crosswalk_figure_ids)
        and any(x.get("source_text") == "Figure 37" and x.get("resolved_actual_caption") == "Figure 3-7" for x in figure_aliases)
    )

    gates = {
        "source_identity_and_page_hashes": {"status": "PASS" if page_integrity else "FAIL", "expected_pages": 108, "observed_pages": len(pages)},
        "figure_caption_crosswalk": {"status":"PASS" if figure_crosswalk_ok else "FAIL",
            "expected_actual_figure_count":43, "indexed_figure_count":len(actual_figure_ids),
            "crosswalk_rows":len(figure_crosswalk), "missing_caption_ids":sorted(set(actual_figure_ids)-set(crosswalk_figure_ids)),
            "unindexed_crosswalk_ids":sorted(set(crosswalk_figure_ids)-set(actual_figure_ids)),
            "figure_37_aliases":figure_aliases, "caption_page_hashes_match_pinned_source":figure_page_hashes_ok,
            "crosswalk_file":figure_crosswalk_path.name},
        "rule_identifier_execution": {"status": "PASS" if rule_identifier_smoke else "FAIL", "rules_covered": 7, "condition_ranges": "SOURCE_BOUNDARY_EXACT", "rule4_categories": 3, "source_locator": "PDF96-110/footer84-98", "scope": "IDENTIFIER_ONLY_NOT_PRECONSTRUCTIVE_EXECUTION"},
        "r1_r5_paragraph_execution": {
            "status": "PASS" if r1_r5_executable == len(r1_r5) and len(r1_r5) == 150 else "OPEN",
            "indexed": len(r1_r5), "source_exact_executable": r1_r5_executable,
            "rule1_source_exact_executable": len(rule1_source_ids),
            "rule1_by_condition": r1_by_condition,
            "rule2_source_exact_executable": len(rule2_source_ids),
            "rule2_by_condition": r2_by_condition,
            "rule3_source_exact_executable": len(rule3_source_ids),
            "rule3_by_condition": r3_by_condition,
            "rule4_source_exact_executable": len(rule4_source_ids),
            "rule4_by_condition": r4_by_condition,
            "rule4_runtime_scope_hold_cases": r4_runtime_scope_holds,
            "rule4_resolved_scope_cases": r4_resolved_scope_cases,
            "rule5_source_exact_executable": len(rule5_source_ids),
            "rule5_by_condition": r5_by_condition,
            "remaining_open_metadata_ids": len(r1_r5) - r1_r5_executable,
            "missing_source_exact_executable": len(r1_r5) - r1_r5_executable,
            "execution_engines": ["neowave_ch3_rule1_preconstructive.py", "neowave_ch3_rule2_preconstructive.py", "neowave_ch3_rule3_preconstructive.py", "neowave_ch3_rule4_preconstructive.py", "neowave_ch3_rule5_preconstructive.py"],
            "counting_policy": "LIVE_ONE_TO_ONE_SPEC_PLUS_PINNED_PAGE_HASH_MATCH; METADATA_STATUS_ALONE_NOT_COUNTED",
        },
        "r6_r7_individual_predicates": {
            "status": "PASS" if len(r6_r7) == 56 and r6r7_active == 36 and r6r7_agreement_gated == 20 and r6r7_branch_audit.get("status", "FAIL").startswith("PASS") else "OPEN",
            "indexed": len(r6_r7), "active_tri_state": r6r7_active, "held": r6r7_held, "agreement_gated": r6r7_agreement_gated,
            "held_c_d_dual_denominator_diagnostic": "BOTH_M0_M1_AND_M0_M2_SOURCE_READINGS_EXECUTED_FOR_EACH_HELD_PREDICATE; DISAGREEMENT_REMAINS_UNKNOWN",
            "c_d_conflict_predicates": sum(1 for x in r6_r7 if x.get("implementation_status") != "EXECUTABLE_TRI_STATE" and str(x.get("condition")) in ("c", "d") and "CONDITION_HEADER_DENOMINATOR" in str(x.get("source_hold"))),
            "dual_reading_policy": "BOTH_SOURCE_DENOMINATOR_READINGS_ARE_EXECUTED; ONLY_AGREEMENT_CAN_PASS_NONCERTIFYING_GATE; DISAGREEMENT_REMAINS_UNKNOWN; NO_PRECEDENCE; NO_CANONICAL_MUTATION",
            "remaining_non_denominator_hold": [x.get("predicate_id") for x in r6_r7 if x.get("implementation_status") != "EXECUTABLE_TRI_STATE" and "CONDITION_HEADER_DENOMINATOR" not in str(x.get("source_hold"))],
            "dual_branch_execution_audit": r6r7_branch_audit,
        },
        "position_indicator": {
            "status": "PASS" if pi_count == 50 and len(pi_template_strings) == 50 and pi_parsed == 50 and not (pi.get("transcription_holds") or []) and pi_context_engine.get("status") == "PASS" else "PARTIAL" if pi_context_engine.get("status") == "PASS" else "OPEN",
            "templates_indexed": pi_count, "connector_parsed": pi_parsed,
            "source_transcription_hold_count": len(pi.get("transcription_holds") or []),
            "source_transcription_hold_ids": [x.get("source_example") for x in (pi.get("transcription_holds") or [])],
            "source_qualitative_compound_parity": "SOURCE_RULES_EXECUTED_OR_EXPLICITLY_RETAINED_AS_QUALITATIVE_UNKNOWN; CH5/CH7/CH8_DEPENDENCIES_RETAINED",
            "context_engine": pi_context_engine,
            "implemented_context_families": ["QUESTION_MARK_NEIGHBOR_PRESERVATION", "BASE_AND_POSITIONED_LABEL_PLANE_RETENTION", "C3_TO_XC3_ONE_WAY_PROMOTION", "XC3_ADJOINING_PATTERN_COMPLEXITY_CEILING", "QUALITATIVE_VIOLENT_MOVE_ANNOTATIONS", "ADJACENT_F3_POLYWAVE_WAIT_GATE", "SL3_L3_CHAPTER5_DEPENDENCY", "S5_L5_REVERSAL_DISTINCTION", "L5_SIMULTANEOUS_DEGREE_ANNOTATIONS", "CANDIDATE_EXCLUSION_EVIDENCE_WITHOUT_PRUNING", "WHOLE_TEMPLATE_CROSS_CONNECTOR_RELATIVE_SIZE", "F3_EXAMPLE_6_AND_7_38_2_PERCENT_RULES", "SOURCE_CONFLICT_C3_EXAMPLE_6_VS_L3_DEFINITION_PRESERVED"],
            "source_conflicts_preserved": ["PI sequence on physical p.158 says sL3 is smallest of five; L3 definition sequence on physical p.160 says L3 is smallest of five; both evaluated as parallel evidence checks; no winner selected."],
            "remaining": "All 50 PI templates are transcribed and connector-parsed. Quantitative relationships are executed where the source states them; qualitative language remains annotation/UNKNOWN. The p.158 vs p.160 smallest-of-five instruction is preserved as two parallel readings. Chapter 5, 7 and 8 construction, compaction, complexity and non-standard-pattern conclusions remain downstream handoffs, not silently assumed.",
        },
        "position_indicator_source_locator": {
            "status": "PASS" if pi_locator.get("physical_pdf_pages") == [157, 162] and pi_locator.get("printed_footer_counters") == [145, 150] and pi_locator.get("source_pdf_sha256")==SOURCE_PDF_SHA256 else "FAIL",
            "physical_pdf_pages": pi_locator.get("physical_pdf_pages"),
            "printed_footer_counters": pi_locator.get("printed_footer_counters"),
            "source_pdf_sha256": pi_locator.get("source_pdf_sha256"),
            "transcription_hold_count": len(pi.get("transcription_holds") or []),
        },
        "m2_ohlc_boundary_discovery": {
            "status": "PASS" if m2_ohlc_engine_ok and str(obs.get("automatic_ohlc_backtracking", "")).startswith("FIGURE_3_20A_M2_AND_FIGURE_3_20B_M0") else "OPEN",
            "engine_version": M2_OHLC_VERSION,
            "pipeline_engine_version": CH3_PIPELINE_VERSION,
            "source_locator": "Chapter-relative 3-25; PDF physical p.86; printed footer 74; Figure 3-20a",
            "scope": "M2_BOUNDARY_ONLY; NO_INTERNAL_GROUP_SEGMENTATION; NONCERTIFYING",
        },
        "m0_ohlc_boundary_discovery": {
            "status": "PASS" if m0_ohlc_engine_ok else "OPEN",
            "engine_version": M0_ENGINE_VERSION,
            "pipeline_engine_version": CH3_PIPELINE_VERSION,
            "source_locator": M0_SOURCE_LOCATOR,
            "scope": "M0_REVERSE_BOUNDARY_ONLY; TWO_INTERVENING_EXTREME_BRANCHES_EXECUTABLE; TWO_TURN_BRANCHES_EXPLICIT_UNKNOWN; NONCERTIFYING",
        },
        "observation_and_grouping": {
            "status": "PASS" if (obs.get("automatic_group_segmentation", "").startswith("SOURCE_ORDERED_SCALAR_POINT_MONOWAVE_SEGMENTATION_IMPLEMENTED") and obs.get("automatic_ohlc_backtracking", "").startswith("FIGURE_3_20A_M2_AND_FIGURE_3_20B_M0") and (root / "engine/milestone3/current_layer/neowave_ch3_monowave_segmentation.py").exists()) else "OPEN",
            "explicit_rules": obs_rules,
            "automatic_ohlc_backtracking": "SOURCE_BRANCHES_EXECUTED; INTRABAR/TIED/MISSING_SOURCE_EVENTS_REMAIN_UNKNOWN",
            "m0_reverse_backtracking": "ALL_FOUR_DIRECTIONAL_BRANCHES_CANDIDATE_ONLY; UNKNOWN_WHERE_SOURCE_PRICE/TIME_ORDER_DOES_NOT_RESOLVE",
            "automatic_group_segmentation": obs.get("automatic_group_segmentation", "NOT_IMPLEMENTED"),
            "canonical_group_selection": "NOT_AUTHORIZED; MULTIPLE_SOURCE_CONSISTENT_PARTITIONS_RETAINED",
            "usual_five_member_guidance": "ANNOTATION_ONLY; SOURCE_EXPLICITLY_ALLOWS_EXCEPTIONS",
        },
        "chart_geometry_and_proportion": {
            "status": "PASS" if (root / "engine/milestone3/current_layer/neely_monowave_evidence_engine.py").exists() and callable(getattr(__import__("neely_monowave_evidence_engine").NeelyMonowaveEvidenceEngine,"audit_rule_of_proportion",None)) else "OPEN",
            "engine_version": "NEELY-MONOWAVE-EVIDENCE-1.5-CH3-NEUTRALITY-CONTEXT-AND-QUADRANT-GEOMETRY",
            "source_locators": "Rule of Proportion physical PDF pp.66-75/footer54-63; Rule of Neutrality physical PDF pp.75-85/footer63-73; key directional geometry Figures 3-14a/b physical PDF pp.77-78/footer65-66.",
            "scope": "DIRECTION_SPECIFIC_45_DEGREE_QUADRANTS; ONE_UNIT_ASPECT2_REQUIRES_MEASURED_CH5_CH7_CH8_CH12_SOURCE_ENGINE_REPLAY; MULTI_UNIT_ASPECT2_REQUIRES_TWO_CH2_BOUND_INTERNAL_POINTS_AND_THREE_OBSERVED_SEGMENTS; DIRECTIONAL_RULE_OF_PROPORTION_SQUARE_RESCALE_OPTIONS; NON_DIRECTIONAL_HALF_SQUARE_MEASUREMENTS_ONLY; NO_CHART_AXIS_MUTATION_OR_CERTIFICATION",
            "source_faithful_unresolved": "Non-Directional approximately-half and furthest-excursion-around-midpoint are measured and reported without a fabricated numeric acceptance tolerance. CH7 complexity levels are measured but the source does not define a deterministic improvement direction or tolerance; that Aspect-2 predicate remains UNKNOWN. No caller flags, free-form references or ATR substitute is admitted.",
        },
        "neutrality_measured_evidence": {
            "status": "PASS" if (root / "engine/milestone3/current_layer/neowave_ch3_neutrality_evidence_contract.py").is_file() and (root / "schemas/CH3_NEUTRALITY_MEASURED_EVIDENCE_1_0.schema.json").is_file() and all(callable(getattr(__import__("neowave_ch3_neutrality_evidence_contract"), name, None)) for name in ("build_measured_neutrality_geometry_receipt", "verify_measured_neutrality_geometry_receipt", "measure_aspect2_source_context")) else "OPEN",
            "engine_version": "CH3-NEUTRALITY-MEASURED-EVIDENCE-1.0",
            "source_locator": "Rule of Neutrality physical PDF pp.77-82; printed footer 65-70; Figures 3-14a/b, 3-15a/b and 3-16; pinned source SHA256 2324521AE6938A2A90489C44B03F1A33AD40F0C0BD1041D8FE1787437C5C4585",
            "geometry": "RECEIPT_REPLAYS_EVERY_PATH_POINT_FROM_ORIGIN_WITH_EXPLICIT_CHART_PIXEL_SCALES_AND_EXACT_TIMEFRAME_CANDIDATE_CH2_SDE_BINDING; OUTER_START_END_ENDPOINTS_BOUND; RISING_STRICTLY_BELOW_45_FROM_HORIZONTAL; FALLING_STRICTLY_ABOVE_45_FROM_VERTICAL; EXACT_45_MIXED_ANGLE_OR_QUADRANT_CROSSING_NOT_PASS",
            "aspect2": "INDEPENDENT_REPLAY_OF_CH8_ALTERNATION_CH5_PATTERN_CH7_COMPLEXITY_CH12_MISSING_WAVES_ON_BASELINE_AND_ASPECT2_BRANCHES; MULTI_UNIT_BOUNDARIES_REQUIRE_EXACT_CH2_POINT_HASHES",
            "prohibited_substitutes": "ATR_RANGE_ATTENTION_NOT_NEUTRALITY; CALLER_TESTED_TRUE_BOOLEAN_AND_FREE_FORM_SOURCE_REFERENCES_NOT_ADMISSIBLE",
            "source_faithful_hold": "SOURCE_DOES_NOT_DEFINE_DETERMINISTIC_DIRECTION_OR_NUMERIC_TOLERANCE_FOR_CH7_COMPLEXITY_IMPROVEMENT; PREDICATE_REMAINS_UNKNOWN; NO_MERGE_SPLIT_SELECTION",
            "authority": "NONCERTIFYING_MEASURED_EVIDENCE_ONLY; NO_CANONICAL_SELECTION; NO_STRUCTURAL_MUTATION; NO_FINAL_LOCK"
        },
        "pattern_isolation_and_compaction": {
            "status": "PASS" if (root / "engine/milestone3/current_layer/neowave_ch3_pattern_isolation.py").exists() else "OPEN",
            "engine": "CH3-PATTERN-ISOLATION-1.3-CHAPTER7-COMPLEXITY-HANDOFF-AUDIT",
            "source_locator": "Pattern Isolation Procedures: physical PDF pp.163-165; printed footer counters151-153. Figure 3-36 Special Circumstances: physical PDF pp.166-167; printed footer counters154-155.",
            "scope": "FORWARD_L3_L5_TERMINAL_SCAN; THREE_WAVE_BACKSTEP; REPEATED_EVEN_SPAN_BACKSCAN; RETAINED_ANCHOR_TRACE; F3_BEGIN_VS_OTHER_END_BOUNDARY; ODD_SPAN_STOP; DOTTED_START_VS_COMPACTED_END_ALTERNATIVES; FEWER_THAN_THREE_BASE_STRUCTURE_INTEGRATION_CANDIDATE; FIGURE_3_36_SPECIAL_CORRECTIVE_BASE_LABEL; CH4/5/7/8_DEPENDENCIES_HANDED_OFF",
            "source_faithful_unresolved": "Chapter 3 pattern isolation and Figure 3-36 instructions are represented. Subsequent Chapter 4 grouping, Chapter 5 Terminal/Triangle construction, Chapter 7 compaction/complexity, Chapter 8 non-standard series and full Degree adjudication are explicitly external prerequisites, not silently completed by this Chapter 3 engine."
        },
        "r1_exact_161_8_boundary_dual_branch_execution": r1_boundary_audit,
        "r6_r7_dual_denominator_branch_execution": r6r7_branch_audit,
        "chart_preparation_chronology_and_quantitative_conventions": conventions_gate,

    }
    # Obligation-level acceptance prevents aggregate PASS from masking rows that
    # still carry unclassified PARTIAL/OPEN source dispositions. Each of the 22
    # source obligations must point to live implementation artifacts/symbols and
    # test evidence, with any source-faithful limitation stated explicitly.
    import sys
    layer_dir = root / "engine" / "milestone3" / "current_layer"
    if str(layer_dir) not in sys.path:
        sys.path.insert(0, str(layer_dir))
    try:
        from neowave_ch3_obligation_contract import audit_ch3_obligation_coverage
        obligation_coverage = audit_ch3_obligation_coverage(root, obligations)
    except Exception as exc:
        obligation_coverage = {
            "engine_version": "CH3-SOURCE-OBLIGATION-COVERAGE-1.0",
            "status": "FAIL", "expected_obligation_count": 22,
            "covered_obligation_count": 0, "registry_obligation_count": len(obligations),
            "incomplete_obligation_ids": [x.get("id") for x in obligations],
            "error": f"{type(exc).__name__}: {exc}", "obligations": [],
            "canonical_selection": "NONE", "structural_mutation_allowed": False,
            "certification_authority": "NONE",
        }
    gates["source_obligation_disposition"] = {
        "status": obligation_coverage.get("status", "FAIL"),
        "engine_version": obligation_coverage.get("engine_version"),
        "expected_obligations": obligation_coverage.get("expected_obligation_count"),
        "covered_obligations": obligation_coverage.get("covered_obligation_count"),
        "missing_ids": obligation_coverage.get("missing_obligation_ids", []),
        "unexpected_ids": obligation_coverage.get("unexpected_obligation_ids", []),
        "incomplete_ids": obligation_coverage.get("incomplete_obligation_ids", []),
        "acceptance": "EVERY_SOURCE_OBLIGATION_HAS_LIVE_IMPLEMENTATION_OR_EXPLICIT_SOURCE_BOUNDARY_AND_TEST_EVIDENCE",
    }
    complete = (obligation_coverage.get("status") == "PASS" and
                all((x.get("status") == "PASS" or str(x.get("status","")).startswith("PASS_"))
                    for x in gates.values()))

    paragraph_locator_rows = []
    for entry in r1_r5:
        rule = int(entry["rule"])
        condition = str(entry["condition"])
        legacy_id = str(entry["paragraph_id"])
        if legacy_id in source_exact_rows:
            linked = source_exact_rows[legacy_id]
            locator = linked["locator"]
            paragraph_locator_rows.append({
                "paragraph_id": legacy_id, "rule": rule, "condition": condition,
                "source_locator": locator,
                "source_text_embedded": False,
                "source_exact_predicate_executable": True,
                "predicate_id": linked["spec"]["predicate_id"],
                "status": "EXECUTABLE_SOURCE_LINKED_TRI_STATE",
            })
        else:
            locator = preconstructive_source_locator(rule, condition, page_hashes)
            paragraph_locator_rows.append({
                "paragraph_id": legacy_id, "rule": rule, "condition": condition,
                "source_locator": locator,
                "source_text_embedded": False,
                "source_exact_predicate_executable": False,
                "status": "OPEN_SOURCE_TEXT_TO_PREDICATE_TRANSLATION",
            })

    condition_sections = []
    for rule in range(1, 6):
        conditions = sorted({str(x.get("condition")) for x in r1_r5 if int(x.get("rule", 0)) == rule})
        for condition in conditions:
            locator = preconstructive_source_locator(rule, condition, page_hashes)
            ids = [x["paragraph_id"] for x in r1_r5 if int(x.get("rule", 0)) == rule and str(x.get("condition")) == condition]
            resolved_ids = [x for x in ids if x in source_exact_rows]
            is_rule_complete = rule in (1, 2, 3, 4, 5) and len(resolved_ids) == len(ids) and len(ids) > 0
            paragraph_locators = [source_exact_rows[x]["locator"] for x in resolved_ids]
            condition_sections.append({
                "rule": rule, "condition": condition, "metadata_ids": ids,
                "metadata_id_count": len(ids), "source_locator": locator,
                "paragraph_source_locators": paragraph_locators,
                "source_paragraphs_individually_resolved": is_rule_complete,
                "predicate_expression_complete": is_rule_complete,
                "executable_predicate_ids": [source_exact_rows[x]["spec"]["predicate_id"] for x in resolved_ids],
                "executable_metadata_ids": resolved_ids,
                "execution_status": f"RULE{rule}_CONDITION_EXECUTABLE_SOURCE_LINKED_TRI_STATE" if is_rule_complete else "OPEN_SOURCE_TEXT_TO_EXECUTABLE_PREDICATE_TRANSLATION",
            })

    r6r7_rows = []
    for item in r6_r7:
        r6r7_rows.append({
            "predicate_id": item.get("predicate_id") or item.get("id"),
            "rule": item.get("rule"), "condition": item.get("condition"),
            "implementation_status": item.get("implementation_status", "UNKNOWN"),
            "source_locator": item.get("source_locator") or item.get("source_page"),
            "hold_reason": item.get("hold_reason") or item.get("unresolved_reason"),
            "test_case_id": item.get("test_case_id") or item.get("test_id"),
        })

    return {
        "audit_version": AUDIT_VERSION,
        "source_document": "Mastering Elliott Wave: Presenting (Glenn Neely)",
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "status": "CH3_SOURCE_PARITY_COMPLETE_WITH_EXPLICIT_SOURCE_VARIANTS_AND_DOWNSTREAM_HANDOFFS" if complete else "CH3_SOURCE_PARITY_INCOMPLETE",
        "full_source_parity_complete": complete,
        "structural_mutation_allowed": False,
        "certification_authority": "NONE",
        "inventory": {
            "chapter_pages": len(pages),
            "chapter_obligation_records": len(obligations),
            "figure_identifiers": len((chapter_source.get("figures_referenced") or [])),
            "figure_reference_aliases": chapter_source.get("figure_reference_aliases", []),
            "r1_r5_paragraph_metadata_ids": len(r1_r5),
            "r1_r5_rule_identifier_rules_executable": 7 if rule_identifier_smoke else 0,
            "r1_r5_source_exact_executable_predicates": r1_r5_executable,
            "r1_source_exact_executable_predicates": len(rule1_source_ids),
            "r1_source_exact_executable_by_condition": r1_by_condition,
            "r2_source_exact_executable_predicates": len(rule2_source_ids),
            "r2_source_exact_executable_by_condition": r2_by_condition,
            "r3_source_exact_executable_predicates": len(rule3_source_ids),
            "r3_source_exact_executable_by_condition": r3_by_condition,
            "r4_source_exact_executable_predicates": len(rule4_source_ids),
            "r4_source_exact_executable_by_condition": r4_by_condition,
            "r4_runtime_scope_hold_cases": r4_runtime_scope_holds,
            "r4_resolved_scope_cases": r4_resolved_scope_cases,
            "r5_source_exact_executable_predicates": len(rule5_source_ids),
            "r5_source_exact_executable_by_condition": r5_by_condition,
            "r6_r7_individual_predicates": len(r6_r7),
            "r6_r7_active_tri_state": r6r7_active,
            "executable_preconstructive_source_instructions_total": r1_r5_executable + r6r7_active,
            "r6_r7_held": r6r7_held,
            "position_indicator_templates": pi_count,
            "position_indicator_templates_parsed": pi_parsed,
            "r6_r7_dual_scope_predicates_covered": len(r6r7_branch_audit.get("held_predicate_ids_seen", [])),
            "position_indicator_connector_parsed": pi_parsed,
            "position_indicator_context_engine": pi_context_engine,
            "observation_explicit_rules": obs_rules,
            "m2_ohlc_boundary_engine": M2_OHLC_VERSION,
        },
        "page_numbering_contract": {
            "chapter_relative_label": "3-1..3-108",
            "physical_pdf_pages": "62..169",
            "printed_footer_counters": "50..157",
            "chapter_page_index_formula": "physical_pdf_page - 61",
            "footer_counter_formula": "physical_pdf_page - 12",
            "retracement_identifier_definition_pages": "PDF96..108",
            "preconstructive_r1_r5_pages": "PDF116..145",
            "rule3_preconstructive_pages": "PDF125..130",
            "rule4_preconstructive_pages": "PDF130..139",
            "rule2_preconstructive_pages": "PDF120..124",
            "preconstructive_r6_r7_pages": "PDF146..154",
            "position_indicator_pages": "Physical PDF157..162; chapter-relative 3-96..3-101; printed footer145..150; 50 templates transcribed and parsed",
            "pattern_isolation_page": "Physical PDF163..165; footer151..153; Figure3-36 physical PDF166..167/footer154..155",
        },
        "gates": gates,
        "source_page_matrix": "NEOWAVE_3.3.72_CH3_SOURCE_PAGE_MATRIX.csv",
        "figure_crosswalk": "NEOWAVE_3.3.72_CH3_FIGURE_CROSSWALK.csv",
        "pi_template_execution_matrix": "NEOWAVE_3.3.72_CH3_PI_TEMPLATE_EXECUTION_MATRIX.csv",
        "figure_inventory": {"actual_figure_count":len(chapter_source.get("figures_referenced") or []),"crosswalk_rows":len(figure_crosswalk),"crosswalk_status":"PASS" if figure_crosswalk_ok else "FAIL","crosswalk_file":figure_crosswalk_path.name,"reference_aliases":chapter_source.get("figure_reference_aliases",[])},
        "chapter5_construction_handoff": {
            "status": "IMPLEMENTED_PARTIAL" if (root / "engine/milestone3/current_layer/neowave_ch5_construction_handoff.py").exists() else "OPEN",
            "engine": "CH5-CONSTRUCTION-HANDOFF-1.0-ESSENTIAL-IMPULSE-FLAT-ZIGZAG-TRIANGLE",
            "source_locators": "Chapter 5 printed pages 5-2..5-4, 5-16..5-17, 5-19..5-21, 5-23..5-25; pinned 1990 source PDF SHA-256",
            "scope": "ESSENTIAL_IMPULSE_RULES_AND_EXTENSION; FLAT_ZIGZAG_TRIANGLE_MINIMUM_CONSTRUCTION_SCREENS; TRI_STATE_EVIDENCE; COMPETING_HYPOTHESES_RETAINED; CONDITIONAL_IMPULSE_RULES_DELEGATED_TO_SEPARATE_AUDIT; NONCERTIFYING",
            "remaining": "Intrawave geometry, remaining Chapter 5 subtypes/advanced construction, Chapter 6 confirmation, Chapter 7 complexity and Chapter 8 non-standard series remain open.",
        },
        "chapter5_conditional_impulse_audit": {
            "status": "IMPLEMENTED_PARTIAL" if (root / "engine/milestone3/current_layer/neowave_ch5_conditional_impulse.py").exists() else "OPEN",
            "engine": "CH5-CONDITIONAL-IMPULSE-1.0-ALTERNATION-EQUALITY-OVERLAP",
            "source_locators": "Chapter 5 printed pages 5-5..5-8; physical PDF pages 184..187; source lines 5048..5211; pinned 1990 source PDF SHA-256",
            "scope": "WAVE2_WAVE4_ALTERNATION_ACROSS_FIVE_SOURCE_DIMENSIONS; UNEXTENDED_THRUST_WAVE_EQUALITY_AFTER_EXTENSION_IDENTIFICATION; TRENDING_SEPARATION_AND_TERMINAL_PARTIAL_OVERLAP_OF_WAVE2_WAVE4_PRICE_ZONES; NONCERTIFYING; NO_MUTATION",
            "remaining": "No source-defined numeric tolerance for approximate equality or material numeric alternation; full OHLC/subwave range required for overlap; Chapter 6 confirmation, Chapter 7 complexity and Chapter 8 missing-wave adjudication remain downstream.",
        },
        "chapter5_breaking_point_channeling_audit": {
            "status": "IMPLEMENTED_PARTIAL" if (root / "engine/milestone3/current_layer/neowave_ch5_breaking_point_channeling.py").exists() else "OPEN",
            "engine": "CH5-BREAKING-POINT-CHANNELING-1.0-0-2-2-4",
            "source_pdf_sha256": SOURCE_PDF_SHA256,
            "source_locators": {
                "breaking_point_scope": {"chapter_relative_pages": ["5-9"], "physical_pdf_pages": [188], "printed_footer_pages": ["5-9"], "source_lines": [5221, 5234]},
                "channeling_0_2": {"chapter_relative_pages": ["5-9", "5-10"], "physical_pdf_pages": [188, 189], "printed_footer_pages": ["5-9", "5-10"], "source_lines": [5235, 5300]},
                "channeling_2_4": {"chapter_relative_pages": ["5-10"], "physical_pdf_pages": [189], "printed_footer_pages": ["5-10"], "source_lines": [5301, 5310]},
            },
            "scope": "CONFIRMED_PIVOT_ANCHORED_0_2_AND_2_4_LINES; COMPLETE_ORDERED_OHLC_PATH_REQUIRED; ALL_EXPLICIT_TERMINAL_ALTERNATIVES_RETAINED; REVISION_AWARE_FIRST_EVENT_AUDIT; NONCERTIFYING",
            "remaining": "Figure 5-6 exact visual geometry and >161.8% early-wave-3 procedure; source phrase SHORTLY_AFTER has no numeric threshold; full Terminal Impulse exception matrix; Chapter 6 post-constructive confirmation; Chapter 12; advanced polywave/intrawave geometry remain held.",
            "canonical_selection": "NONE",
            "structural_mutation_allowed": False,
            "progress_label_mutation_allowed": False,
            "certification_authority": "NONE",
        },
        "chapter4_grouping_handoff": {
            "status": "IMPLEMENTED_PARTIAL" if (root / "engine/milestone3/current_layer/neowave_ch4_grouping_handoff.py").exists() else "OPEN",
            "engine": "CH4-GROUPING-HANDOFF-1.0-BASE-STRUCTURE-SERIES-SIMILARITY",
            "source_locators": {
                "chapter3_short_span_handoff": "Chapter-relative 3-66..3-67; physical PDF 127..128; footer 115..116",
                "chapter4_structure_series": "Chapter-relative 4-1..4-2; physical PDF 170..171; footer 158..159",
                "chapter4_similarity_balance": "Chapter-relative 4-3..4-4; physical PDF 172..173; footer 160..161",
            },
            "scope": "DOTTED_BASE_STRUCTURE_INTEGRATION; FIGURE_4_3_STANDARD_3_OR_5_SEGMENT_SERIES; ADJACENT_ONE_THIRD_PRICE_OR_TIME_SIMILARITY; PARETO_TEST_ORDER; NONCERTIFYING; NO_COMPACTION; NO_LABEL_MUTATION",
            "remaining": "Chapter 7 compaction/complexity; non-standard Chapter 8 series; full Degree adjudication and Chapter 6 confirmation remain downstream.",
        },
        "r1_r5_paragraph_locators": paragraph_locator_rows,
        "r1_r5_condition_sections": condition_sections,
        "r6_r7_predicate_dispositions": r6r7_rows,
        "source_obligations": obligation_coverage.get("obligations", []),
        "source_obligation_coverage": obligation_coverage,
        "source_page_index": text_index.get("pages", []),
        "open_source_conflicts": [x for x in (registry.get("known_conflicts_and_open_items") or []) if str(x.get("status", "")).startswith(("OPEN", "PARTIAL"))],
        "policy": {
            "inventory_is_not_execution": True,
            "unknown_is_not_false": True,
            "held_source_conflict_is_not_auto_resolved": True,
            "no_rule_reordering_or_silent_substitution": True,
            "source_lists_are_candidate_evidence_not_selected_labels": True,
        },
    }


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Build fail-closed Chapter 3 source-parity audit")
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    report = build_ch3_source_parity_audit(args.root)
    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        Path(args.json_out).write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0 if report["full_source_parity_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
