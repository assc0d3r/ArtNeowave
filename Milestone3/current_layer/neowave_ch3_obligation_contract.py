"""Executable Chapter 3 source-obligation coverage contract.

This contract distinguishes source-rule implementation from explicit source
ambiguities, nonnumeric evidence holds, presentation handoffs, and dependencies
owned by later NEOWAVE chapters. It is a coverage contract, not a certification
or claim that every visual/manual task is automated.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH3-SOURCE-OBLIGATION-COVERAGE-1.2-EXACT-TEST-FUNCTION-AND-PATH-SELECTORS"

# Disposition classes are deliberately descriptive. They must not be reduced to
# a generic PASS in downstream reports without retaining the corresponding
# explicit boundary.
OBLIGATION_CONTRACT: tuple[dict[str, Any], ...] = (
    {"id":"CH3-01", "disposition":"SOURCE_INVENTORY_AND_PAGE_HASH_COVERAGE", "artifacts":["neowave-corpus/ch03_source_page_text_hash_index.json","NEOWAVE_3.3.72_CH3_SOURCE_PAGE_MATRIX.csv","NEOWAVE_3.3.72_CH3_FIGURE_CROSSWALK.csv"], "symbols":[], "tests":["tests/test_neowave_3_3_70_ch3_source_locator_crosswalk.py"], "boundary":"Inventory and page-text hash coverage only; does not itself prove a rule is executable."},
    {"id":"CH3-02", "disposition":"SOURCE_EXECUTED_WITH_PRESENTATION_HANDOFF", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_quantitative_conventions.py"], "symbols":["audit_chart_preparation"], "tests":["tests/test_neowave_3_3_72_ch3_source_parity_completion.py"], "boundary":"Source preparation sequence, cash-data type, chart point counts and layout measurements are represented. Approximate 60-point/8-inch language has no invented tolerance; actual chart rendering/scaling remains a presentation-layer responsibility."},
    {"id":"CH3-03", "disposition":"SOURCE_GEOMETRY_MEASURED_WITH_NONNUMERIC_HOLD", "artifacts":["engine/milestone3/current_layer/neely_monowave_evidence_engine.py"], "symbols":["audit_rule_of_proportion"], "tests":["tests/test_neowave_3_3_68_ch3_rule_of_proportion.py"], "boundary":"Directional geometry and square-rescale measurements are source-evidence only. Non-Directional 'approximately half' wording is measured without an invented numeric acceptance band."},
    {"id":"CH3-04", "disposition":"SOURCE_ORDERED_SEGMENTATION_WITH_VISUAL_HANDOFF", "artifacts":["engine/milestone3/current_layer/neowave_ch3_monowave_segmentation.py"], "symbols":["segment_ordered_chart_points","reconcile_sde_monowaves"], "tests":["tests/test_neowave_3_3_70_ch3_ordered_point_segmentation.py"], "boundary":"Strict ordered scalar-point reversal segmentation and SDE reconciliation are implemented. Selecting the initial chart origin and rendering visual dots remain caller/presentation actions; SDE is not silently substituted for source-point segmentation."},
    {"id":"CH3-05", "disposition":"SOURCE_ACTION_BRANCHES_MEASURED_WITH_VISUAL_HOLD", "artifacts":["engine/milestone3/current_layer/neely_monowave_evidence_engine.py"], "symbols":["audit_rule_of_proportion","audit_neutrality_geometry"], "tests":["tests/test_neowave_3_3_67_ch3_neutrality_geometry.py","tests/test_neowave_3_3_68_ch3_rule_of_proportion.py"], "boundary":"Directional/non-directional geometry measurements are retained. Visual angle/rectangle judgment and source qualitative descriptors remain explicit evidence/UNKNOWN, not guessed from absent chart pixels."},
    {"id":"CH3-06", "disposition":"SOURCE_EXECUTED_WITH_MEASURED_CONTENT_BOUND_EVIDENCE_AND_EXPLICIT_HOLDS", "artifacts":["engine/milestone3/current_layer/neely_monowave_evidence_engine.py","engine/milestone3/current_layer/neowave_ch3_neutrality_evidence_contract.py","schemas/CH3_NEUTRALITY_MEASURED_EVIDENCE_1_0.schema.json"], "symbols":["audit_neutrality_geometry","audit_aspect2_one_unit_context","audit_aspect2_three_segment_boundaries","build_measured_neutrality_geometry_receipt","verify_measured_neutrality_geometry_receipt","measure_aspect2_source_context"], "tests":["tests/test_neowave_3_3_67_ch3_neutrality_geometry.py","tests/test_neowave_3_3_69_ch3_neutrality_context.py","tests/test_neowave_ch3_neutrality_measured_evidence.py"], "boundary":"Direction-specific 45-degree chart geometry is replayed from calibrated chart evidence bound to exact CH2 points and SDE candidate endpoints. Aspect-2 context is independently replayed from CH8 alternation, CH5 pattern, CH7 complexity and CH12 missing-wave evidence. Caller booleans, tested flags, free-form source references and ATR are inadmissible. CH7 source does not define a deterministic direction/tolerance for improvement, so that predicate remains UNKNOWN; no merge/split selection or certification."},
    {"id":"CH3-07", "disposition":"SOURCE_CHRONOLOGY_EXECUTED_WITH_RENDERING_HANDOFF", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_quantitative_conventions.py","engine/milestone3/current_layer/neowave_ch3_recursive_pipeline.py"], "symbols":["audit_chronology_relative_perspective","run_ch3_recursive_pipeline"], "tests":["tests/test_neowave_3_3_72_ch3_source_parity_completion.py","tests/test_neowave_3_3_33_recursive_ch3_source_parity.py"], "boundary":"Chronological numbering and relative m0/m1/m2 perspective are executable. Printed chart/label layout remains a renderer responsibility; caller-verified Progress Labels are not invented."},
    {"id":"CH3-08", "disposition":"SOURCE_OBSERVATION_AND_PARTITION_CANDIDATES_EXECUTED", "artifacts":["engine/milestone3/current_layer/neowave_ch3_ohlc_observation.py","engine/milestone3/current_layer/neowave_ch3_monowave_segmentation.py"], "symbols":["discover_m2_boundary_from_ohlc","discover_m0_boundary_from_ohlc","enumerate_observation_group_candidates","audit_observation_extension_waves","discover_observation_sequence_from_ohlc","enumerate_sde_internal_turning_point_paths","segment_ordered_chart_points"], "tests":["tests/test_neowave_3_3_49_ch3_ohlc_m2_observation.py","tests/test_neowave_3_3_61_ch3_observation_group_candidates.py","tests/test_neowave_3_3_63_ch3_m0_reverse_turn_branches.py","tests/test_neowave_3_3_64_ch3_observation_sequence_ohlc.py","tests/test_neowave_3_3_65_ch3_sde_pivot_handoff.py","tests/test_neowave_3_3_66_ch3_internal_turning_point_paths.py","tests/test_neowave_3_3_70_ch3_unbounded_group_candidates.py"], "boundary":"All source-supported alternatives are candidate-enumerated; tied/intrabar ambiguous order, missing OHLC and incomplete windows remain UNKNOWN. Multiple valid group partitions are preserved; no canonical partition is selected."},
    {"id":"CH3-09", "disposition":"SOURCE_RULE_IDENTIFIER_BANDS_EXECUTED_EXACTLY", "artifacts":["engine/milestone3/current_layer/neowave_ch3_rule_identifier.py"], "symbols":["identify_rule"], "tests":["tests/test_neowave_3_3_41_ch3_rule_identifier.py"], "boundary":"Exact identifier boundaries are not softened by approximation helpers; result is measurement/identifier evidence only."},
    {"id":"CH3-10", "disposition":"SOURCE_CONDITIONS_EXECUTED_WITH_PARALLEL_R1_VARIANTS", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_predicate_engine.py","engine/milestone3/current_layer/neowave_ch3_rule1_preconstructive.py"], "symbols":["evaluate_predicates","PREDICATE_SPECS"], "tests":["tests/test_neowave_3_3_42_ch3_rule1_preconstructive.py","tests/test_neowave_3_3_71_ch3_remaining_work.py","tests/test_neowave_3_3_72_ch3_source_parity_completion.py"], "boundary":"The exact R1 161.8% c/d overlap is executed as parallel branches; neither reading is selected and candidate labels remain empty at the conflict point."},
    {"id":"CH3-11", "disposition":"SOURCE_RULE4_CATEGORIES_EXECUTED_EXACTLY", "artifacts":["engine/milestone3/current_layer/neowave_ch3_rule4_preconstructive.py"], "symbols":["PREDICATE_SPECS","source_inventory"], "tests":["tests/test_neowave_3_3_45_ch3_rule4_preconstructive.py"], "boundary":"Category i=[1,1.618), ii=[1.618,2.618], iii>2.618; below 1 or invalid measurement remains UNTESTABLE/UNKNOWN as source requires."},
    {"id":"CH3-12", "disposition":"ALL_150_R1_R5_SOURCE_LINKED_TRI_STATE_PREDICATES_EXECUTED", "artifacts":["engine/milestone3/current_layer/neowave_ch3_rule1_preconstructive.py","engine/milestone3/current_layer/neowave_ch3_rule2_preconstructive.py","engine/milestone3/current_layer/neowave_ch3_rule3_preconstructive.py","engine/milestone3/current_layer/neowave_ch3_rule4_preconstructive.py","engine/milestone3/current_layer/neowave_ch3_rule5_preconstructive.py"], "symbols":["PREDICATE_SPECS"], "tests":["tests/test_neowave_3_3_42_ch3_rule1_preconstructive.py","tests/test_neowave_3_3_44_ch3_rule2_preconstructive.py","tests/test_neowave_3_3_43_ch3_rule3_preconstructive.py","tests/test_neowave_3_3_45_ch3_rule4_preconstructive.py","tests/test_neowave_3_3_46_ch3_rule5_preconstructive.py"], "boundary":"150 source-linked instruction predicates are live and tri-state. Qualitative terms remain explicit evidence inputs; unavailable evidence is UNKNOWN, never assumed false or true."},
    {"id":"CH3-13", "disposition":"R6_R7_EXECUTED_WITH_20_DUAL_SCOPE_AGREEMENT_GATES", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_predicate_engine.py"], "symbols":["evaluate_predicates","evaluate_r6_r7_scope_conflict_matrix","source_inventory"], "tests":["tests/test_neowave_3_3_35_ch3_predicate_parity.py","tests/test_neowave_3_3_72_ch3_source_parity_completion.py"], "boundary":"56 predicates are indexed, 36 base predicates execute, and 20 C/D cases execute only when global M0/M1 and local M0/M2 readings agree. Divergence or invalidity stays UNKNOWN; no source precedence is selected."},
    {"id":"CH3-14", "disposition":"SOURCE_LABEL_TRANSFORMS_AND_FALLBACKS_EXECUTED_CANDIDATE_ONLY", "artifacts":["engine/milestone3/current_layer/neowave_ch3_recursive_pipeline.py","engine/milestone3/current_layer/neely_preconstructive.py"], "symbols":["_source_transform","source_list_evidence","fallback"], "tests":["tests/test_neowave_3_3_33_recursive_ch3_source_parity.py","tests/test_neowave_3_3_43_ch3_source_parity_audit.py"], "boundary":"Source lists, deterministic statements and fallbacks are carried; this list-only Layer-8 adapter explicitly points to the separate 150 R1-R5 / 56 R6-R7 predicate engines and their tri-state execution boundaries. Candidate lists are not canonical selection; generic R6/R7 ANY_STRUCTURE is not replaced with a fabricated list."},
    {"id":"CH3-15", "disposition":"SOURCE_APPROXIMATION_TOLERANCES_EXECUTED_CONTEXTUALLY", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_quantitative_conventions.py","engine/milestone3/current_layer/neely_preconstructive.py"], "symbols":["source_related_by_61_8_percent","source_close_to_ratio","source_ratio_with_four_percent_leeway"], "tests":["tests/test_neowave_3_3_72_ch3_source_parity_completion.py"], "boundary":"61.8-related 58–66%, almost/close-to ±10%, and relative Fibonacci ±4% helpers are separately callable and tested. Existing predicate engines retain source-specific exact comparators and explicit qualitative evidence inputs; the ±4% helper is not globally injected into every predicate. Exact Rule Identifier bands are never widened. Missing caller measurements remain UNKNOWN."},
    {"id":"CH3-16", "disposition":"SOURCE_TIME_RELATIONS_EXECUTED_WITH_EXACT_COMPARATORS", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_quantitative_conventions.py"], "symbols":["source_duration_relation","source_time_with_plus_one_unit"], "tests":["tests/test_neowave_3_3_72_ch3_source_parity_completion.py"], "boundary":"Same, faster and same-or-faster use distinct exact comparisons; plus-one-standard-unit is evaluated separately. Qualitative 'quickly/shortly' without source thresholds remains UNKNOWN/annotation."},
    {"id":"CH3-17", "disposition":"ALL_50_POSITION_INDICATOR_TEMPLATES_EXECUTED_WITH_EXPLICIT_VARIANTS", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_predicate_engine.py","engine/milestone3/current_layer/neowave_ch3_pi_compound_context.py","NEOWAVE_3.3.72_CH3_PI_TEMPLATE_EXECUTION_MATRIX.csv"], "symbols":["parse_pi_template","validate_positioned_sequence","audit_pi_compound_context"], "tests":["tests/test_neowave_3_3_72_ch3_source_parity_completion.py","tests/test_neowave_3_3_70_ch3_pi_xwave_exclusivity.py"], "boundary":"50 templates are connector-parsed with numeric clauses tested when evidence exists. Qualitative 'violent/swiftly/usually/preferably/almost always' remain explicit qualitative/UNKNOWN. p.158 sL3-smallest and p.160 L3-smallest both execute; no precedence is selected."},
    {"id":"CH3-18", "disposition":"PATTERN_ISOLATION_CANDIDATE_PROCEDURE_EXECUTED_WITH_DOWNSTREAM_HANDOFFS", "artifacts":["engine/milestone3/current_layer/neowave_ch3_pattern_isolation.py","engine/milestone3/current_layer/neowave_ch3_recursive_pipeline.py"], "symbols":["isolate_patterns","audit_adjacent_pattern_complexity","run_ch3_recursive_pipeline"], "tests":["tests/test_neowave_3_3_55_ch3_pattern_isolation.py","tests/test_neowave_3_3_69_ch3_compaction_special.py"], "boundary":"Forward scans, backsteps, dotted-boundary alternatives and candidate anchors are represented. Later CH4/CH5/CH7/CH8 construction, compaction, complexity and non-standard-series decisions remain downstream; no CH3 canonical selection."},
    {"id":"CH3-19", "disposition":"FIGURE_3_36_SPECIAL_CASE_EXECUTED_WITH_PROVENANCE_LIMIT", "artifacts":["engine/milestone3/current_layer/neowave_ch3_pattern_isolation.py"], "symbols":["audit_compacted_pattern_special_circumstance"], "tests":["tests/test_neowave_3_3_69_ch3_compaction_special.py"], "boundary":"The before-termination own-start exceedance test and required :3 base evidence are measured without mutation. Caller references are recorded but not independently authenticated; this remains a provenance boundary and cannot be treated as a signed receipt."},
    {"id":"CH3-20", "disposition":"EXPLICIT_DOWNSTREAM_CH4_CH7_DEGREE_COMPLEXITY_HANDOFF", "artifacts":["engine/milestone3/current_layer/neowave_ch4_grouping_handoff.py","engine/milestone3/current_layer/neowave_ch3_pattern_isolation.py"], "symbols":["audit_adjacent_pattern_complexity"], "tests":["tests/test_neowave_3_3_69_ch3_compaction_special.py","tests/test_neowave_3_3_71_ch3_remaining_work.py"], "boundary":"Chapter 3 records adjacency constraints; actual Degree/Complexity classification relies on CH4/CH7. CH3 does not independently assign Degree or certify complexity."},
    {"id":"CH3-21", "disposition":"SOURCE_GENERIC_ANY_STRUCTURE_DOMAIN_RETAINED", "artifacts":["engine/milestone3/current_layer/neowave_ch3_recursive_pipeline.py","engine/milestone3/current_layer/neowave_ch3_source_predicate_engine.py"], "symbols":["_source_transform","source_inventory"], "tests":["tests/test_neowave_3_3_35_ch3_predicate_parity.py","tests/test_neowave_3_3_33_recursive_ch3_source_parity.py"], "boundary":"Generic ANY_STRUCTURE source domain is preserved alongside individual R6/R7 paragraph predicates. A synthetic fixed structure list is not introduced."},
    {"id":"CH3-22", "disposition":"SOURCE_DOES_NOT_SPECIFY_DETERMINISTIC_TARGET_PRICE_EQUATION", "artifacts":["engine/milestone3/current_layer/neowave_ch3_source_parity_audit.py"], "symbols":["build_ch3_source_parity_audit"], "tests":["tests/test_neowave_3_3_72_ch3_source_parity_completion.py"], "boundary":"Chapter 3 supplies no deterministic price-target equation. Forecast calibration/estimation must remain an explicitly separate engine, not an invented Chapter 3 rule."},
)


# Exact regression selectors prevent a test file with an unrelated test from
# satisfying a source obligation. Each listed function is AST-checked and is
# also included in the selected Chapter 3 validation run.
REQUIRED_TEST_FUNCTIONS: dict[str, dict[str, list[str]]] = {
    "CH3-01": {"tests/test_neowave_3_3_70_ch3_source_locator_crosswalk.py": ["test_registry_page_inventory_and_active_locators_reconcile"]},
    "CH3-02": {"tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_chart_preparation_reports_measured_layout_without_inventing_approximation_tolerance"]},
    "CH3-03": {"tests/test_neowave_3_3_68_ch3_rule_of_proportion.py": ["test_non_directional_reports_measurements_without_invented_numeric_pass_fail"]},
    "CH3-04": {"tests/test_neowave_3_3_70_ch3_ordered_point_segmentation.py": ["test_first_strict_reverse_dots_completed_monowaves_and_keeps_tail_unconfirmed"]},
    "CH3-05": {
        "tests/test_neowave_3_3_67_ch3_neutrality_geometry.py": ["test_source_geometry_strictly_below_45_is_consider"],
        "tests/test_neowave_3_3_68_ch3_rule_of_proportion.py": ["test_directional_current_geometry_within_source_25_percent_guidance"],
    },
    "CH3-06": {
        "tests/test_neowave_3_3_67_ch3_neutrality_geometry.py": ["test_source_geometry_strictly_below_45_is_consider"],
        "tests/test_neowave_3_3_69_ch3_neutrality_context.py": ["test_caller_booleans_and_free_form_refs_cannot_pass_aspect2_context", "test_tested_true_and_atr_significance_do_not_pass_ch3_preliminary_neutrality", "test_aspect2_source_engine_replay_rejects_legacy_caller_receipts"],
        "tests/test_neowave_ch3_neutrality_measured_evidence.py": ["test_neutrality_geometry_receipt_replays_exact_ch2_sde_candidate_and_chart_path", "test_neutrality_chart_calibration_tampering_blocks_replay"],
    },
    "CH3-07": {
        "tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_chronology_labels_previous_current_future_and_neutral_before_aspect2"],
        "tests/test_neowave_3_3_33_recursive_ch3_source_parity.py": ["test_chapter3_inventory_spans_108_chapter_relative_scan_indices_not_printed_footer_pages"],
    },
    "CH3-08": {
        "tests/test_neowave_3_3_49_ch3_ohlc_m2_observation.py": ["test_same_bar_both_extremes_is_unknown_not_arbitrarily_ordered"],
        "tests/test_neowave_3_3_61_ch3_observation_group_candidates.py": ["test_enumerates_single_and_three_member_odd_windows_without_selecting"],
        "tests/test_neowave_3_3_63_ch3_m0_reverse_turn_branches.py": ["test_up_m1_older_low_break_uses_first_reverse_turn_up_terminal_low"],
        "tests/test_neowave_3_3_64_ch3_observation_sequence_ohlc.py": ["test_full_minus2_through_m4_ohlc_sequence_and_group_partitions"],
        "tests/test_neowave_3_3_65_ch3_sde_pivot_handoff.py": ["test_validates_all_sde_degree_ledgers_and_enumerates_m1_group_partitions"],
        "tests/test_neowave_3_3_66_ch3_internal_turning_point_paths.py": ["test_source_defined_reverse_and_forward_paths_pass_without_selecting"],
        "tests/test_neowave_3_3_70_ch3_unbounded_group_candidates.py": ["test_partition_adjudication_reports_unique_source_candidate_without_canonical_promotion"],
    },
    "CH3-09": {"tests/test_neowave_3_3_41_ch3_rule_identifier.py": ["test_rule4_category_boundaries", "test_missing_and_invalid_evidence_never_coerced_to_zero"]},
    "CH3-10": {
        "tests/test_neowave_3_3_42_ch3_rule1_preconstructive.py": ["test_rule1_registry_covers_all_17_legacy_metadata_ids_exactly_once"],
        "tests/test_neowave_3_3_71_ch3_remaining_work.py": ["test_r1_exact_1618_is_exposed_as_two_parallel_source_condition_hypotheses"],
        "tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_exact_rule_identifier_boundaries_are_not_softened_by_paragraph_tolerance"],
    },
    "CH3-11": {"tests/test_neowave_3_3_45_ch3_rule4_preconstructive.py": ["test_rule4_live_source_inventory_contains_all_41_one_to_one_instructions", "test_rule4_missing_qualitative_or_numeric_inputs_remain_unknown"]},
    "CH3-12": {
        "tests/test_neowave_3_3_42_ch3_rule1_preconstructive.py": ["test_rule1_registry_covers_all_17_legacy_metadata_ids_exactly_once"],
        "tests/test_neowave_3_3_44_ch3_rule2_preconstructive.py": ["test_each_rule2_instruction_has_source_locator_and_candidate_only_execution"],
        "tests/test_neowave_3_3_43_ch3_rule3_preconstructive.py": ["test_each_rule3_instruction_has_a_source_triggered_fixture"],
        "tests/test_neowave_3_3_45_ch3_rule4_preconstructive.py": ["test_rule4_live_source_inventory_contains_all_41_one_to_one_instructions"],
        "tests/test_neowave_3_3_46_ch3_rule5_preconstructive.py": ["test_rule5_inventory_has_38_stable_ids_and_expected_condition_partition"],
    },
    "CH3-13": {
        "tests/test_neowave_3_3_35_ch3_predicate_parity.py": ["test_every_individual_rule_6_7_predicate_has_source_linked_tri_state_test", "test_r6b_rule6c_and_rule7_c_d_source_conflicts_hold_when_denominators_diverge"],
        "tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_r6_r7_both_source_denominators_are_executed_for_all_20_conflicted_predicates_without_selection"],
    },
    "CH3-14": {
        "tests/test_neowave_3_3_33_recursive_ch3_source_parity.py": ["test_recursive_partition_dag_compares_competing_families_and_links_across_scales"],
        "tests/test_neowave_3_3_43_ch3_source_parity_audit.py": ["test_audit_counts_live_rule1_rule2_rule3_and_rule4_predicates_with_pinned_page_hashes"],
    },
    "CH3-15": {"tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_four_percent_fibonacci_approximation_is_relative_to_named_target_and_tri_state", "test_source_61_8_related_tolerance_is_exactly_58_to_66_percent_of_larger"]},
    "CH3-16": {"tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_same_faster_and_same_or_faster_time_relations_keep_distinct_boundaries", "test_plus_one_time_unit_is_exact_and_missing_data_is_unknown"]},
    "CH3-17": {
        "tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_all_50_pi_templates_have_a_source_to_live_check_execution_row", "test_pi_c3_and_l3_pages_preserve_conflicting_smallest_of_five_instructions"],
        "tests/test_neowave_3_3_70_ch3_pi_xwave_exclusivity.py": ["test_one_confirmed_xwave_location_excludes_other_two_without_mutating_candidates"],
    },
    "CH3-18": {
        "tests/test_neowave_3_3_55_ch3_pattern_isolation.py": ["test_forward_first_terminal_and_three_backstep_odd_candidate", "test_dotted_boundary_keeps_both_interpretations_without_degree_inference"],
        "tests/test_neowave_3_3_69_ch3_compaction_special.py": ["test_compacted_special_circumstance_forces_corrective_base_candidate"],
    },
    "CH3-19": {"tests/test_neowave_3_3_69_ch3_compaction_special.py": ["test_compacted_special_circumstance_forces_corrective_base_candidate", "test_trigger_records_unverified_caller_provenance_explicitly"]},
    "CH3-20": {
        "tests/test_neowave_3_3_71_ch3_remaining_work.py": ["test_adjacent_complexity_handoff_uses_explicit_chapter7_levels_without_assigning_them"],
        "tests/test_neowave_3_3_69_ch3_compaction_special.py": ["test_compacted_special_circumstance_forces_corrective_base_candidate"],
    },
    "CH3-21": {
        "tests/test_neowave_3_3_35_ch3_predicate_parity.py": ["test_all_rule_6_and_7_paragraph_predicates_have_source_locator_and_no_selection_authority"],
        "tests/test_neowave_3_3_33_recursive_ch3_source_parity.py": ["test_rule6_and_rule7_do_not_invent_fixed_structure_label_lists"],
    },
    "CH3-22": {"tests/test_neowave_3_3_72_ch3_source_parity_completion.py": ["test_complete_source_parity_audit_means_branch_coverage_not_canonical_certification"]},
}


def _ast_symbols(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    found.add(target.id)
    return found


def audit_ch3_obligation_coverage(root: str | Path, source_obligations: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Verify all 22 obligation IDs have live implementation/test artifacts.

    A PASS means the source obligation has a code-backed implementation or an
    explicit source-faithful hold/handoff, with tests and its limitation recorded.
    It does not mean all visual chart work is automated or all hypotheses are
    canonical/certified.
    """
    root = Path(root)
    existing = {str(x.get("id")): dict(x) for x in (source_obligations or []) if isinstance(x, Mapping)}
    rows: list[dict[str, Any]] = []
    for spec in OBLIGATION_CONTRACT:
        missing_artifacts = [p for p in spec["artifacts"] if not (root / p).is_file()]
        missing_symbols: list[str] = []
        symbol_artifacts: dict[str, list[str]] = {}
        # Symbols are located among artifacts ending in .py; ambiguity is
        # reported rather than resolved through a guessed import alias.
        py_files = [p for p in spec["artifacts"] if p.endswith(".py") and (root / p).is_file()]
        for symbol in spec["symbols"]:
            owners = []
            for rel in py_files:
                try:
                    if symbol in _ast_symbols(root / rel):
                        owners.append(rel)
                except (SyntaxError, UnicodeError, OSError):
                    continue
            if not owners:
                missing_symbols.append(symbol)
            else:
                symbol_artifacts[symbol] = owners
        missing_tests = []
        missing_test_functions: list[dict[str, Any]] = []
        test_evidence = []
        required_test_map = REQUIRED_TEST_FUNCTIONS.get(spec["id"], {})
        unexpected_test_selector_paths = sorted(set(required_test_map) - set(spec["tests"]))
        for rel in spec["tests"]:
            path = root / rel
            if not path.is_file():
                missing_tests.append(rel)
                continue
            try:
                funcs = [n.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")]
            except (SyntaxError, UnicodeError, OSError):
                funcs = []
            required_funcs = required_test_map.get(rel, [])
            missing_required = [name for name in required_funcs if name not in funcs]
            if not funcs or not required_funcs or missing_required:
                if not funcs or not required_funcs:
                    missing_tests.append(rel)
                if missing_required:
                    missing_test_functions.append({"path": rel, "missing": missing_required})
            else:
                test_evidence.append({"path": rel, "test_function_count": len(funcs), "required_test_functions": required_funcs, "matched_test_functions": [name for name in required_funcs if name in funcs]})
        prior = existing.get(spec["id"], {})
        complete = not (missing_artifacts or missing_symbols or missing_tests or missing_test_functions or unexpected_test_selector_paths)
        rows.append({
            "id": spec["id"],
            "topic": prior.get("topic"),
            "pages": prior.get("pages"),
            "prior_status": prior.get("legacy_status_before_3_3_82", prior.get("status")),
            "status": "SOURCE_COVERAGE_COMPLETE_WITH_EXPLICIT_BOUNDARY" if complete else "SOURCE_COVERAGE_INCOMPLETE",
            "disposition": spec["disposition"],
            "implementation_artifacts": spec["artifacts"],
            "implementation_symbols": spec["symbols"],
            "symbol_to_artifact": symbol_artifacts,
            "test_evidence": test_evidence,
            "missing_artifacts": missing_artifacts,
            "missing_symbols": missing_symbols,
            "missing_tests": missing_tests,
            "missing_test_functions": missing_test_functions,
            "unexpected_test_selector_paths": unexpected_test_selector_paths,
            "required_test_functions": required_test_map,
            "source_faithful_boundary": spec["boundary"],
            "source_pdf_sha256": SOURCE_PDF_SHA256,
            "authority": "CHAPTER3_SOURCE_COVERAGE_NONCERTIFYING",
            "canonical_selection": "NONE",
            "structural_mutation_allowed": False,
            "certification_authority": "NONE",
        })
    expected_ids = {x["id"] for x in OBLIGATION_CONTRACT}
    actual_ids = set(existing)
    missing_ids = sorted(expected_ids - actual_ids)
    unexpected_ids = sorted(actual_ids - expected_ids)
    incomplete = [x["id"] for x in rows if x["status"] != "SOURCE_COVERAGE_COMPLETE_WITH_EXPLICIT_BOUNDARY"]
    return {
        "engine_version": ENGINE_VERSION,
        "source_pdf_sha256": SOURCE_PDF_SHA256,
        "status": "PASS" if len(rows) == 22 and not missing_ids and not unexpected_ids and not incomplete else "FAIL",
        "expected_obligation_count": 22,
        "covered_obligation_count": len(rows) - len(incomplete),
        "registry_obligation_count": len(existing),
        "missing_obligation_ids": missing_ids,
        "unexpected_obligation_ids": unexpected_ids,
        "incomplete_obligation_ids": incomplete,
        "unexpected_test_selector_paths": sorted({p for row in rows for p in row.get("unexpected_test_selector_paths", [])}),
        "source_coverage_is_not_full_automation_claim": True,
        "canonical_selection": "NONE",
        "structural_mutation_allowed": False,
        "certification_authority": "NONE",
        "obligations": rows,
    }
