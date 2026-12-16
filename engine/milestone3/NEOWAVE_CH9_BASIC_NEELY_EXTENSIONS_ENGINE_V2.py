#!/usr/bin/env python3
"""$NEOWAVE Chapter 9 — Basic Neely Extensions, source-reconciled V2.
Evidence/audit engine only. It never creates or mutates canonical wave structure.
Source: Master Bible, current 513-page PDF physical pages 335-352 / printed chapter pages 9-1..9-10; distinct coordinate systems.
"""
from __future__ import annotations
import hashlib, json, math, importlib.util, sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping, Sequence

ENGINE = "CH9-BNE-2.1-ACTUAL-AJ-CONTROLLED-COMPACTION-RECURSIVE-REASSESSMENT"
SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
SOURCE = {
    "authority": "MASTER_BIBLE_CHAPTER_9_BASIC_NEELY_EXTENSIONS",
    "source_sha256": SOURCE_SHA256,
    "physical_pdf_pages": [335,352],
    "printed_pages": "9-1..9-10",
    "document_footer_folios": ["000323", "000340"],
    "source_crosswalk_path": "neowave-corpus/ch09_rule_source_crosswalk_3_3_107.json",
    "sections": {
        "trendline_touchpoints": "9-1..9-3",
        "time_rule": "9-4..9-5",
        "independent_rule": "9-6..9-7",
        "simultaneous_occurrence": "9-7",
        "exception_rule": "9-7..9-8",
        "structure_integrity": "9-8",
        "locking_in_structure": "9-8..9-9",
        "progress_label_flexibility": "9-10",
    },
}

# 61 atomic registered branches. The registry is intentionally explicit so that
# source coverage can be audited without counting implementation statements.

# Internal full-stack capability token. Public/direct callers cannot establish an
# A-J result by supplying observation fields or a workflow-shaped dictionary.
_PIPELINE_WORKFLOW_TOKEN = object()

def _load_actual_aj_workflow():
    path = Path(__file__).resolve().parent / "current_layer" / "neowave_ch9_locking_workflow.py"
    name = "neowave_ch9_actual_aj_locking_workflow"
    module = sys.modules.get(name)
    if module is None:
        if not path.is_file():
            raise FileNotFoundError(str(path))
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError("CH9_ACTUAL_AJ_WORKFLOW_MODULE_UNAVAILABLE")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module

RULE_REGISTRY = (
    # Trendline Touchpoints (8)
    "CH9-TT-01", "CH9-TT-02", "CH9-TT-03", "CH9-TT-04",
    "CH9-TT-05", "CH9-TT-06", "CH9-TT-07", "CH9-TT-08",
    # Time Rule (8)
    "CH9-TIME-01", "CH9-TIME-02", "CH9-TIME-03", "CH9-TIME-04",
    "CH9-TIME-05", "CH9-TIME-06", "CH9-TIME-07", "CH9-TIME-08",
    # Independent Rule (4)
    "CH9-IND-01", "CH9-IND-02", "CH9-IND-03", "CH9-IND-04",
    # Simultaneous Occurrence (6)
    "CH9-SIM-01", "CH9-SIM-02", "CH9-SIM-03", "CH9-SIM-04", "CH9-SIM-05", "CH9-SIM-06",
    # Exception Aspect 1 (8)
    "CH9-EX1-01", "CH9-EX1-02", "CH9-EX1-03", "CH9-EX1-04",
    "CH9-EX1-05", "CH9-EX1-06", "CH9-EX1-07", "CH9-EX1-08",
    # Exception Aspect 2 (3)
    "CH9-EX2-01", "CH9-EX2-02", "CH9-EX2-03",
    # Structure Integrity (5)
    "CH9-SI-01", "CH9-SI-02", "CH9-SI-03", "CH9-SI-04", "CH9-SI-05",
    # Locking in Structure (11)
    "CH9-LOCK-01", "CH9-LOCK-02", "CH9-LOCK-03", "CH9-LOCK-04", "CH9-LOCK-05",
    "CH9-LOCK-06", "CH9-LOCK-07", "CH9-LOCK-08", "CH9-LOCK-09", "CH9-LOCK-10", "CH9-LOCK-11",
    # Progress Label flexibility (8)
    "CH9-PL-01", "CH9-PL-02", "CH9-PL-03", "CH9-PL-04", "CH9-PL-05", "CH9-PL-06", "CH9-PL-07", "CH9-PL-08",
)

# Rule-specific physical-page and footer locators are loaded from the pinned
# source crosswalk. This makes output provenance auditable and avoids the
# previous section-wide page alias being mistaken for an exact page locator.
_SOURCE_CROSSWALK_PATH = Path(__file__).resolve().parents[2] / "neowave-corpus" / "ch09_rule_source_crosswalk_3_3_107.json"
_SOURCE_CROSSWALK_RAW = _SOURCE_CROSSWALK_PATH.read_bytes()
_SOURCE_CROSSWALK_DATA = json.loads(_SOURCE_CROSSWALK_RAW.decode("utf-8"))
if _SOURCE_CROSSWALK_DATA.get("source", {}).get("source_sha256") != SOURCE_SHA256:
    raise ValueError("CH9_SOURCE_CROSSWALK_SOURCE_SHA256_MISMATCH")
RULE_SOURCE_LOCATORS = _SOURCE_CROSSWALK_DATA.get("rule_locators", {})
if set(RULE_SOURCE_LOCATORS) != set(RULE_REGISTRY):
    raise ValueError("CH9_SOURCE_CROSSWALK_RULE_REGISTRY_MISMATCH")
SOURCE["source_crosswalk_version"] = _SOURCE_CROSSWALK_DATA.get("release")
SOURCE["source_crosswalk_sha256"] = hashlib.sha256(_SOURCE_CROSSWALK_RAW).hexdigest()
SOURCE["chapter_relative_page_range"] = _SOURCE_CROSSWALK_DATA.get("source", {}).get("chapter_relative_page_range")
SOURCE["document_footer_folio_range"] = _SOURCE_CROSSWALK_DATA.get("source", {}).get("document_footer_folio_range")


def _hash(x: Any) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()).hexdigest()


def _f(x: Any):
    try:
        y = float(x)
        return y if math.isfinite(y) else None
    except Exception:
        return None


def _bool(x: Any):
    return x is True


def _row(rule_id: str, status: str, detail: str, evidence: Any = None, severity: str = "HARD", page: str = "9-1"):
    rule_class = RULE_CLASS_BY_ID.get(rule_id, "HARD_RULE")
    if status not in RULE_STATUSES:
        status = "BLOCKED"
    return {
        "rule_id": rule_id,
        "status": status,
        "severity": ("HARD" if rule_class == "HARD_RULE" else "CONDITIONAL" if rule_class == "CONDITIONAL_RULE" else "CONTEXTUAL"),
        "rule_class": rule_class,
        "normative_class": rule_class,
        "applicability": ("NOT_APPLICABLE" if status == "NOT_APPLICABLE" else "BLOCKED" if status == "BLOCKED" else "APPLICABLE" if status in {"PASS", "FAIL", "PENDING"} else "UNKNOWN"),
        "gate_effect": "GATING_WHEN_APPLICABLE" if rule_class in GATING_RULE_CLASSES else "NON_GATING_CONTEXT_ONLY",
        "status_reason_code": _status_reason(status),
        "status_definition": RULE_STATUS_DEFINITIONS[status],
        "source_modality": RULE_CATALOG.get(rule_id, {}).get("source_modality", "NORMATIVE_REQUIREMENT"),
        "normative_statement": RULE_CATALOG.get(rule_id, {}).get("statement"),
        "applicability_trigger": RULE_CATALOG.get(rule_id, {}).get("applicability_trigger"),
        "detail": detail,
        "evidence": evidence if evidence is not None else [],
        "source": {
            "authority": SOURCE["authority"],
            "printed_page": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("chapter_relative_pages", page),
            "chapter_relative_pages": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("chapter_relative_pages"),
            "section_id": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("section_id"),
            "physical_pdf_pages": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("physical_pdf_pages", []),
            "footer_folios": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("footer_folios", []),
            "figure_references": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("figure_references", []),
            "primary_source_status": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("primary_source_status"),
            "primary_source_evidence": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("primary_source_evidence"),
            "figure_evidence_status": RULE_SOURCE_LOCATORS.get(rule_id, {}).get("figure_evidence_status"),
            "source_pdf_sha256": SOURCE_SHA256,
            "source_crosswalk_version": SOURCE.get("source_crosswalk_version"),
            "source_crosswalk_sha256": SOURCE.get("source_crosswalk_sha256"),
            "legacy_source_page_argument": page,
        },
        # Preserve the complete rule-specific source locator. The legacy `source`
        # field remains for compatibility; `source_locator` is the audit-grade map.
        "source_locator": deepcopy(RULE_SOURCE_LOCATORS.get(rule_id, {})),
        "source_locator_sha256": _hash(RULE_SOURCE_LOCATORS.get(rule_id, {})),
    }




# Normative taxonomy and status model for every registered Chapter-9 row.
# Class controls gate effect; status describes the evidence conclusion. These
# dimensions are intentionally orthogonal.
RULE_CLASSES = ("HARD_RULE", "CONDITIONAL_RULE", "GUIDANCE", "OBSERVATION")
RULE_STATUSES = ("PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED")
RULE_STATUS_DEFINITIONS = {
    "PASS": "Applicable rule evaluated from adequate evidence and satisfied.",
    "PENDING": "Applicable rule awaits a defined future artifact or completion event; evaluation can resume when it arrives.",
    "UNTESTABLE": "The available evidence, provenance, resolution or source-defined operational detail is insufficient to conclude.",
    "NOT_APPLICABLE": "Authenticated structure establishes that the rule's activation condition is false.",
    "FAIL": "Adequate authenticated evidence demonstrates a contradiction to an applicable rule.",
    "BLOCKED": "Evaluation was withheld because a required prerequisite failed validation or a dependency was blocked; this is not a market-structure failure.",
}


def _build_rule_semantics():
    classes = {}
    for rid in RULE_REGISTRY:
        if rid.startswith("CH9-TT-"):
            n = int(rid[-2:])
            cls = "CONDITIONAL_RULE" if n in {2, 3, 4, 6} else ("GUIDANCE" if n in {5, 7, 8} else "OBSERVATION")
        elif rid.startswith("CH9-TIME-"):
            cls = "CONDITIONAL_RULE" if rid.endswith(("01", "02")) else "OBSERVATION"
        elif rid.startswith("CH9-IND-"):
            cls = "HARD_RULE"
        elif rid.startswith("CH9-SIM-"):
            n = int(rid[-2:])
            cls = "CONDITIONAL_RULE" if n in {1, 2, 3} else ("OBSERVATION" if n == 5 else "GUIDANCE")
        elif rid.startswith("CH9-EX1-"):
            n = int(rid[-2:])
            cls = "GUIDANCE" if n == 4 else "CONDITIONAL_RULE"
        elif rid.startswith("CH9-EX2-"):
            cls = "CONDITIONAL_RULE"
        elif rid.startswith("CH9-SI-"):
            cls = "HARD_RULE"
        elif rid.startswith("CH9-LOCK-"):
            cls = "HARD_RULE"
        elif rid.startswith("CH9-PL-"):
            n = int(rid[-2:])
            cls = "CONDITIONAL_RULE" if n in {3, 5, 7, 8} else ("OBSERVATION" if n == 2 else "GUIDANCE")
        else:
            raise AssertionError(f"Unclassified Chapter-9 rule: {rid}")
        classes[rid] = cls
    return classes


RULE_CLASS_BY_ID = _build_rule_semantics()
GATING_RULE_CLASSES = frozenset({"HARD_RULE", "CONDITIONAL_RULE"})
NON_GATING_RULE_CLASSES = frozenset({"GUIDANCE", "OBSERVATION"})

_RULE_DETAIL_GROUPS = {
    "TT": {
        1: ("Six possible same-Degree contact opportunities in a five-segment sequence.", "Authenticated five-segment identity and six ordered same-Degree pivots."),
        2: ("No more than four of six same-Degree contacts may touch the two opposing lines in qualifying five-segment Impulse/Terminal/Triangle patterns.", "Qualifying five-segment family and measured contacts on pivot-derived opposing lines."),
        3: ("Only same-Degree contacts count toward the touchpoint rule.", "Exact CH7 same-Degree proof for the ordered wave series."),
        4: ("Touchpoints are counted against two opposing, distinct trendlines.", "Two distinct lines independently constructed from the A-C and B-D pivot pairs."),
        5: ("More than four contacts at complex Poly/Multi/Macrowave scale signal corrective activity; they do not automatically relabel structure.", "Complex-scale identity and measured excess contacts."),
        6: ("Excess Impulse contacts cannot be treated as same-Degree without evidence that distinguishes the degrees.", "Impulse family, measured excess contacts and exact CH7 Degree support."),
        7: ("Four same-Degree contacts in a Standard non-Triangle correction indicate likely Complex/Non-Standard development.", "Authenticated Standard-correction identity and source-defined correction trendline anchors."),
        8: ("A Zigzag fourth-touch branch requires resolution through the source-described X-wave/larger-complex or C-wave-first-extension alternatives.", "Authenticated Zigzag identity plus higher/lower-Degree source line anchors."),
    },
    "TIME": {
        1: ("No three adjacent waves of the same Degree can be simultaneously equivalent in time.", "Three adjacent completed waves, exact CH7 same-Degree support and sealed endpoint timestamps."),
        2: ("The three compared segments must be adjacent and of the same Degree.", "Exact ordered CH7 same-Degree series proof."),
        3: ("Observe the source's A/B/C time-relationship patterns without inventing a threshold for qualitative terms.", "Measured three-wave durations and sufficient source-defined relationship evidence."),
        4: ("Observation A: after an equal first pair, compare the third duration with their accumulated duration.", "Exact first-pair equality and sealed duration arithmetic."),
        5: ("Observation B: when the second is much longer, compare the third with the first; 'much longer' is qualitative.", "A source-supported 'much longer' determination; numeric threshold is not supplied."),
        6: ("Observation C: when no two durations are equal, inspect Fibonacci time relationships.", "Three measured durations and source-grounded Fibonacci comparison; no invented tolerance."),
        7: ("Observe Flat-pattern time relationships shown in the Chapter 9 examples.", "Authenticated Flat identity and sealed adjacent-wave durations."),
        8: ("An exact three-way time conflict above simple Polywave scale prompts incomplete-third or lower-Degree reassessment.", "Exact equal-time conflict, complexity context, and reassessment evidence."),
    },
    "IND": {
        1: ("Enumerate each rule applicable to the candidate as a separate assessment.", "Authenticated source-bound applicable-rule manifest."),
        2: ("Retain an independent result for every applicable rule.", "Bound result receipt for every rule in the applicable-rule manifest."),
        3: ("Evaluate Extension and Subdivision independently rather than assuming they coincide.", "Separate source-bound Extension and Subdivision measurements."),
        4: ("Insufficient detailed price action prevents application of a rule.", "Authenticated price path with completeness sufficient for the relevant rule."),
    },
    "SIM": {
        1: ("Surface every applicable hard-rule contradiction together.", "Authenticated applicable-rule set and verified rule-result ledger."),
        2: ("Identify missing applicable rules rather than silently omitting them.", "Complete applicable-rule manifest and exact result coverage."),
        3: ("Retain the ordered investigative chain from Preliminary Analysis through post-pattern behavior.", "Bound investigative-stage receipts."),
        4: ("Prefer the interpretation meeting all or most applicable parameters without an invented percentage threshold.", "Comparative evidence across applicable parameters; qualitative interpretation remains guidance."),
        5: ("Consider post-pattern behavior as part of pattern investigation.", "Source-bound post-pattern observations."),
        6: ("Do not assume characteristics such as Extension and Subdivision are synonymous.", "Independent characteristic measurements."),
    },
    "EX1": {
        1: ("An exception-eligible broken rule must be source-scoped to a pre-Breaking-Point rule.", "Authenticated complete CH3/CH4/CH5 pre-Breaking-Point failure ledger."),
        2: ("A broken important rule requires at least one source-defined unusual context.", "Authenticated Multiwave-end, Terminal Wave-5/C, or Contracting/Expanding Triangle context."),
        3: ("No more than one important pre-Breaking-Point rule may be broken simultaneously.", "Complete authenticated rule-failure universe, not a partial Chapter-5 subset."),
        4: ("Review Triangle/Terminal/Multiwave exception context; these are contextual substantiation pathways.", "Authenticated pattern identity and measured geometry."),
        5: ("Substantiate the specific failed rule with evidence for the actual exception context.", "Bound failed-rule record and context-specific substantiation."),
        6: ("Preserve the broken rule in the exception ledger; an exception is not deletion.", "Source-bound failure ledger."),
        7: ("Treat an exception as a candidate/reclassification pathway, never an automatic waiver.", "Non-waiving state transition with immutable parent candidate."),
        8: ("Determine Aspect-1 eligibility only after the complete failure universe and substantiation are available.", "Complete CH3/CH4/CH5 failure coverage, exact context and one-failure maximum."),
    },
    "EX2": {
        1: ("Wave 3 must not break a valid Impulse 2-4 trendline.", "Authenticated five-wave Impulse and OHLC path measured against the P2-P4 line."),
        2: ("A Wave-5 break of the true 2-4 line activates Terminal Impulse reclassification.", "Measured Wave-5 line break and exact Terminal candidate identity/reclassification branch."),
        3: ("Triangle thrust beyond the measured apex-time zone activates Terminal or prior Non-Limiting Triangle alternatives.", "Authenticated Triangle A-C/B-D geometry, apex time and post-E OHLC path."),
    },
    "SI": {
        1: ("Preserve past provable Structure as the basis for interpretation.", "Authenticated immutable upstream Structure ledger."),
        2: ("Do not alter correctly compacted Structure to fit a preferred interpretation.", "Bound compaction receipt and parent/child ledger hashes."),
        3: ("External context must not rewrite canonical Structure.", "Canonical Structure identity and separation of non-structural context."),
        4: ("Structure changes require data correction or replay invalidation evidence.", "Authenticated data-correction or replay-invalidation receipt."),
        5: ("Do not assign extreme directional confidence before the last segment terminates.", "Sealed last-segment completion/termination state."),
    },
    "LOCK": {
        1: ("Mark every Monowave termination.", "Complete sealed Monowave termination ledger."),
        2: ("Apply retracement and pre-constructive logic.", "Bound CH3 retracement and pre-constructive receipts."),
        3: ("Group and label Structure only from source-bound evidence.", "Exact ordered grouping and label ledger."),
        4: ("Classify each candidate as Impulsive or Corrective.", "Bound CH3/CH4 classification receipt."),
        5: ("Apply all applicable essential rules.", "Rule-level results and applicable-rule coverage."),
        6: ("Apply Progress Labels and conditional rules after prerequisites.", "Bound label and conditional-rule receipts."),
        7: ("Apply advanced rules and guidelines independently.", "Bound Chapter 10/11 rule and guidance results."),
        8: ("Compact to the source-defined base Structure.", "Verified CH7 compaction map receipt."),
        9: ("Assign Complexity from the verified recursive tree.", "Exact CH7 complexity derivation."),
        10: ("Recursively reassess the resulting Structure.", "Reassessment run identity and exact upstream result hashes."),
        11: ("Repeat B-J until surrounding Structure is stable.", "Immutable reassessment-loop receipt ending in STABLE."),
    },
    "PL": {
        1: ("Do not guess Progress Labels before the Series ends.", "Bound Series termination and label receipt."),
        2: ("Trend direction may be assessed without assigning a Progress Label.", "This is a source observation/guideline, not a structural gate."),
        3: ("At least three or five Structure Labels are required before completing/naming a pattern as specified by the applicable structure.", "Authenticated pattern family and ordered Structure Label ledger."),
        4: ("Avoid preconceived assumptions about future market behavior.", "Audit of analytical procedure; not a machine-certifiable market rule."),
        5: ("Combine patterns only when an identifiable Series is complete and source criteria are met.", "Bound complete-series and structure validation receipts."),
        6: ("Progress Labels are the final descriptive layer, not the starting construction assumption.", "Workflow provenance showing labels assigned after structural analysis."),
        7: ("Use the compacted base Structure, rather than internal labels, for longer-term representation.", "Verified compaction receipt and longer-term representation identity."),
        8: ("Integrate the base Structure into the larger Series only with source-supported boundaries.", "Bound parent Series and base Structure endpoint linkage."),
    },
}


def _build_rule_catalog():
    pages = {"TT":"9-1..9-3", "TIME":"9-4..9-5", "IND":"9-6", "SIM":"9-7", "EX1":"9-7..9-8", "EX2":"9-8", "SI":"9-8", "LOCK":"9-8..9-9", "PL":"9-10"}
    catalog = {}
    for rid in RULE_REGISTRY:
        match = __import__("re").fullmatch(r"CH9-([A-Z0-9]+)-(\d{2})", rid)
        if not match:
            raise AssertionError(rid)
        group, number = match.group(1), int(match.group(2))
        title, trigger = _RULE_DETAIL_GROUPS[group][number]
        rule_class = RULE_CLASS_BY_ID[rid]
        catalog[rid] = {
            "rule_id": rid, "rule_class": rule_class,
            "source_modality": {"HARD_RULE":"NORMATIVE_REQUIREMENT", "CONDITIONAL_RULE":"NORMATIVE_REQUIREMENT_WHEN_TRIGGERED", "GUIDANCE":"NON_NORMATIVE_INTERPRETIVE_GUIDANCE", "OBSERVATION":"DESCRIPTIVE_SOURCE_OBSERVATION"}[rule_class],
            "gate_effect": "GATING_WHEN_APPLICABLE" if rule_class in GATING_RULE_CLASSES else "NON_GATING_CONTEXT_ONLY",
            "source_page": RULE_SOURCE_LOCATORS[rid]["chapter_relative_pages"], "source_authority": SOURCE["authority"],
            "source_locator": RULE_SOURCE_LOCATORS[rid],
            "statement": title, "applicability_trigger": trigger,
        }
    return catalog


RULE_CATALOG = _build_rule_catalog()


def _status_reason(status: str) -> str:
    return {
        "PASS": "MEASURED_OR_VERIFIED_RULE_SATISFIED",
        "PENDING": "APPLICABLE_EVIDENCE_OR_WORKFLOW_ARTIFACT_AWAITED",
        "UNTESTABLE": "INSUFFICIENT_EVIDENCE_PROVENANCE_OR_SOURCE_OPERATIONAL_DEFINITION",
        "NOT_APPLICABLE": "VERIFIED_ACTIVATION_CONDITION_FALSE",
        "FAIL": "AUTHENTICATED_EVIDENCE_CONTRADICTS_APPLICABLE_RULE",
        "BLOCKED": "PREREQUISITE_VALIDATION_FAILED_EVALUATION_WITHHELD",
    }.get(status, "UNKNOWN_STATUS_REQUIRES_REVIEW")


def _status_counts(rows):
    return {status: sum(1 for row in rows if row.get("status") == status) for status in RULE_STATUSES}


def _class_status_summary(rows):
    output = {}
    for rule_class in RULE_CLASSES:
        subset = [row for row in rows if row.get("rule_class") == rule_class]
        output[rule_class] = {
            "row_count": len(subset),
            "status_counts": _status_counts(subset),
            "gate_effect": "GATING_WHEN_APPLICABLE" if rule_class in GATING_RULE_CLASSES else "NON_GATING_CONTEXT_ONLY",
        }
    return output


def _overall(rows):
    """Aggregate only normative rules and never collapse the six statuses.

    Guidance and observations are retained in class/status summaries but do
    not independently fail the structural gate. Among gating rows, the most
    consequential unresolved state is reported while every row state remains
    visible: FAIL > BLOCKED > UNTESTABLE > PENDING > PASS/NOT_APPLICABLE.
    """
    gating = [row for row in rows if row.get("rule_class") in GATING_RULE_CLASSES
              and row.get("applicability") != "NOT_APPLICABLE"]
    states = {row.get("status") for row in gating}
    if "FAIL" in states:
        return "FAIL"
    if "BLOCKED" in states:
        return "BLOCKED"
    if "UNTESTABLE" in states:
        return "UNTESTABLE"
    if "PENDING" in states:
        return "PENDING"
    if not gating or states <= {"NOT_APPLICABLE"}:
        return "NOT_APPLICABLE"
    if states <= {"PASS", "NOT_APPLICABLE"}:
        return "PASS"
    return "UNTESTABLE"


def _decorate_rule_rows(rows):
    """Attach class, applicability, reason and explicit gate effect per row."""
    seen = set()
    for row in rows:
        rid = row.get("rule_id")
        if rid not in RULE_CLASS_BY_ID:
            continue
        if rid in seen:
            row["duplicate_rule_row"] = True
        seen.add(rid)
        rule_class = RULE_CLASS_BY_ID[rid]
        status = row.get("status")
        if status not in RULE_STATUSES:
            # Invalid evaluator output must not be promoted into a valid rule state.
            row["raw_invalid_status"] = status
            row["status"] = "BLOCKED"
            status = "BLOCKED"
        row["rule_class"] = rule_class
        row["normative_class"] = rule_class
        row["applicability"] = (
            "NOT_APPLICABLE" if status == "NOT_APPLICABLE" else
            "BLOCKED" if status == "BLOCKED" else
            "APPLICABLE" if status in {"PASS", "FAIL", "PENDING"} else "UNKNOWN"
        )
        row["gate_effect"] = "GATING_WHEN_APPLICABLE" if rule_class in GATING_RULE_CLASSES else "NON_GATING_CONTEXT_ONLY"
        row["severity"] = "HARD" if rule_class == "HARD_RULE" else "CONDITIONAL" if rule_class == "CONDITIONAL_RULE" else "CONTEXTUAL"
        row["status_reason_code"] = row.get("status_reason_code") or _status_reason(status)
        row["status_definition"] = RULE_STATUS_DEFINITIONS[status]
        row["source_modality"] = RULE_CATALOG[rid]["source_modality"]
        row["normative_statement"] = RULE_CATALOG[rid]["statement"]
        row["applicability_trigger"] = RULE_CATALOG[rid]["applicability_trigger"]
        locator = RULE_SOURCE_LOCATORS.get(rid, {})
        if not isinstance(row.get("source_locator"), Mapping):
            row["source_locator"] = deepcopy(locator)
        if not row.get("source_locator_sha256"):
            row["source_locator_sha256"] = _hash(locator)
        source = row.get("source") if isinstance(row.get("source"), Mapping) else {}
        source = dict(source)
        source.setdefault("section_id", locator.get("section_id"))
        source.setdefault("primary_source_status", locator.get("primary_source_status"))
        source.setdefault("primary_source_evidence", locator.get("primary_source_evidence"))
        source.setdefault("figure_evidence_status", locator.get("figure_evidence_status"))
        source.setdefault("secondary_transcription_url", locator.get("secondary_transcription_url"))
        source.setdefault("secondary_transcription_lines", locator.get("secondary_transcription_lines"))
        row["source"] = source
    return rows


def _set_rows_status(rows, rule_ids, status, reason_code, detail=None):
    for row in rows:
        if row.get("rule_id") in rule_ids:
            prior = row.get("status")
            if prior != status:
                row["prior_untrusted_status"] = prior
            row["status"] = status
            row["status_reason_code"] = reason_code
            if detail:
                row["detail"] = detail



def _durations(obs):
    """Select the canonical duration field by key presence, never truthiness."""
    if "adjacent_pattern_durations" in obs:
        return obs["adjacent_pattern_durations"]
    if "durations" in obs:
        return obs["durations"]
    return []


def _mapping_section(parent: Mapping[str, Any], key: str) -> dict:
    """Return an optional section mapping without silently coercing bad values."""
    if key not in parent:
        return {}
    value = parent[key]
    if not isinstance(value, Mapping):
        raise TypeError(f"CH9_INPUT_SCHEMA:{key}:EXPECTED_MAPPING:ACTUAL_{type(value).__name__}")
    return dict(value)


def _select_observation_payload(candidate: Mapping[str, Any]):
    """Use the primary observation field if present, even when empty.

    The legacy alias is consulted only when the primary key is absent. If both
    are present, the primary value wins by presence and the ignored alias is
    explicitly reported; there is no truthy fallback or content substitution.
    """
    primary = "chapter9_observations"
    legacy = "basic_neely_extensions"
    if primary in candidate:
        selected = primary
    elif legacy in candidate:
        selected = legacy
    else:
        return {}, None, []
    value = candidate[selected]
    if not isinstance(value, Mapping):
        raise TypeError(f"CH9_INPUT_SCHEMA:{selected}:EXPECTED_MAPPING:ACTUAL_{type(value).__name__}")
    diagnostics = []
    if primary in candidate and legacy in candidate:
        diagnostics.append({
            "code": "CH9_LEGACY_OBSERVATION_ALIAS_IGNORED",
            "selected_source_field": primary,
            "ignored_source_field": legacy,
            "detail": "Both fields were present; canonical primary field selected by key presence, not truthiness.",
        })
    return dict(value), selected, diagnostics


def evaluate_candidate(candidate: Mapping[str, Any], *, _workflow_context: Mapping[str, Any] | None = None, _pipeline_token: Any = None) -> dict:
    if not isinstance(candidate, Mapping):
        raise TypeError(f"CH9_CANDIDATE_NOT_A_MAPPING:{type(candidate).__name__}")
    c = dict(candidate)
    o, observation_source_field, input_alias_diagnostics = _select_observation_payload(c)
    rows = []

    # ---------------- Trendline Touchpoints ----------------
    # All Chapter-9 touchpoint inputs are sourced from measured contract geometry.
    # Caller-provided touch counts, line flags, family aliases and review booleans are ignored.
    tt = {}
    n = None
    family = ""
    nonlim = False
    if isinstance(n, int) and n >= 0:
        if family in {"IMPULSE", "IMPULSIVE", "TERMINAL", "TERMINAL_IMPULSE", "TRIANGLE", "CONTRACTING_TRIANGLE", "EXPANDING_TRIANGLE", "CORRECTION", "CORRECTIVE", "FLAT", "ZIGZAG", "STANDARD_CORRECTION"}:
            rows.append(_row("CH9-TT-01", "PASS" if n <= 6 else "FAIL", "Five-segment topology has at most six same-Degree touch opportunities.", n, page="9-1"))
            tt_status = "PASS" if n <= 4 or nonlim else ("PASS" if family in {"CORRECTION","CORRECTIVE","FLAT","ZIGZAG","STANDARD_CORRECTION"} and n == 4 else "FAIL")
            rows.append(_row("CH9-TT-02", tt_status, "Four-contact rule for five-segment families; four same-Degree contacts in a Standard non-Triangle correction are a Complex/Non-Standard diagnostic rather than an automatic hard failure.", {"count": n, "non_limiting": nonlim, "family": family}, severity="CONTEXTUAL" if family in {"CORRECTION","CORRECTIVE","FLAT","ZIGZAG","STANDARD_CORRECTION"} and n == 4 else "HARD", page="9-1..9-2"))
            rows.append(_row("CH9-TT-03", "PASS" if tt.get("all_counted_contacts_same_degree") is True else "UNTESTABLE", "Only same-Degree contacts may be counted by this Rule.", tt, page="9-2"))
            rows.append(_row("CH9-TT-04", "PASS" if tt.get("two_opposing_trendlines") is True else "UNTESTABLE", "Contacts must be on the two opposing trendlines.", tt, page="9-1"))
        else:
            rows += [
                _row("CH9-TT-01", "UNTESTABLE", "Pattern family is outside the explicit five-segment scope.", page="9-1"),
                _row("CH9-TT-02", "UNTESTABLE", "Five-segment touchpoint rule not applicable without qualifying family.", page="9-1"),
                _row("CH9-TT-03", "UNTESTABLE", "Same-Degree scope not established.", page="9-2"),
                _row("CH9-TT-04", "UNTESTABLE", "Opposing trendline scope not established.", page="9-1"),
            ]
        rows.append(_row("CH9-TT-05", "PASS" if tt.get("complex_scale_more_than_four_signal_handled") is True else "UNTESTABLE", "More than four contacts at Complex Poly/Multi/Macrowave scale are treated as a corrective diagnostic, not automatic relabeling.", tt, severity="CONTEXTUAL", page="9-2"))
        rows.append(_row("CH9-TT-06", "PASS" if tt.get("impulse_excess_contacts_degree_reviewed") is True else "UNTESTABLE", "Excess contacts in an Impulse cannot all be asserted as one Degree.", tt, page="9-2"))
        rows.append(_row("CH9-TT-07", "PASS" if tt.get("standard_correction_fourth_touch_reviewed") is True else "UNTESTABLE", "Four same-Degree contacts in a Standard non-Triangle correction are a Complex/Non-Standard signal.", tt, severity="CONTEXTUAL", page="9-2"))
        rows.append(_row("CH9-TT-08", "PASS" if tt.get("zigzag_fourth_touch_resolution") in {"X_WAVE_LARGER_COMPLEX", "C_WAVE_FIRST_EXTENSION", "NOT_REACHED", "NOT_APPLICABLE"} else "UNTESTABLE", "Zigzag fourth-touch branch must be explicitly resolved or marked not reached.", tt, severity="CONTEXTUAL", page="9-3"))
    else:
        for rid in ("CH9-TT-01","CH9-TT-02","CH9-TT-03","CH9-TT-04","CH9-TT-05","CH9-TT-06","CH9-TT-07","CH9-TT-08"):
            rows.append(_row(rid, "UNTESTABLE", "Trendline touchpoint evidence is absent.", page="9-1..9-3"))

    # ---------------- Time Rule ----------------
    # Time durations, same-Degree relationships and Fibonacci comparisons are
    # reconstructed from CH7-sealed wave timestamps; caller arrays are ignored.
    tm = {}
    ds = _durations(tm)
    if not isinstance(ds, (list, tuple)):
        raise TypeError(f"CH9_INPUT_SCHEMA:time_rule.durations:EXPECTED_ORDERED_SEQUENCE:ACTUAL_{type(ds).__name__}")
    tol = _f(tm.get("equivalence_tolerance"))
    same_degree = tm.get("same_degree") is True
    if len(ds) == 3 and all(_f(x) is not None for x in ds):
        a,b,d = map(float, ds)
        if tol is None:
            rows.append(_row("CH9-TIME-01", "UNTESTABLE", "Three durations supplied but no operational equivalence tolerance; the source does not specify a numerical threshold.", ds, page="9-4"))
        else:
            mx=max(abs(a),abs(b),abs(d),1e-12)
            eq=abs(a-b)<=tol*mx and abs(b-d)<=tol*mx and abs(a-d)<=tol*mx
            rows.append(_row("CH9-TIME-01", "FAIL" if eq and same_degree else "PASS", "No three adjacent same-Degree waves may be simultaneously equivalent in time.", {"durations":ds,"tolerance":tol,"same_degree":same_degree}, page="9-4"))
        rows.append(_row("CH9-TIME-02", "PASS" if tm.get("three_adjacent_same_degree") is True else "UNTESTABLE", "Three adjacent same-Degree relationship must be explicitly established.", tm, page="9-4"))
        rel = tm.get("relationship_class")
        rows.append(_row("CH9-TIME-03", "PASS" if rel in {"A","B","C","NONE"} else "UNTESTABLE", "Time relationship classified as source Observation A/B/C or none.", rel, severity="CONTEXTUAL", page="9-4"))
        rows.append(_row("CH9-TIME-04", "PASS" if (rel != "A" or tm.get("third_consumes_combined_time") is not None) else "UNTESTABLE", "Relationship A records whether the third segment consumes the accumulated time of the first two.", tm, severity="CONTEXTUAL", page="9-4"))
        rows.append(_row("CH9-TIME-05", "PASS" if (rel != "B" or tm.get("third_vs_first_relation") in {"EQUAL","61.8%","161.8%","OTHER"}) else "UNTESTABLE", "Relationship B compares the third with the first when the second is much longer.", tm, severity="CONTEXTUAL", page="9-4"))
        rows.append(_row("CH9-TIME-06", "PASS" if (rel != "C" or tm.get("fibonacci_relation_checked") is True) else "UNTESTABLE", "Relationship C requires Fibonacci relation review when no two durations are equal.", tm, severity="CONTEXTUAL", page="9-4"))
        rows.append(_row("CH9-TIME-07", "PASS" if tm.get("flat_time_relationship") in {"A_PLUS_B_EQ_C","A_PLUS_C_EQ_B","FIB_SPLIT","NONE","NOT_APPLICABLE"} else "UNTESTABLE", "Flat time examples are separately classified.", tm, severity="CONTEXTUAL", page="9-5"))
        rows.append(_row("CH9-TIME-08", "PASS" if tm.get("equal_time_conflict_resolution") in {"INCOMPLETE_THIRD","LOWER_DEGREE","RUNNING_CORRECTION","C_WAVE_SUBDIVISION","NOT_APPLICABLE"} else "UNTESTABLE", "Figure 9-5 conflict is explicitly resolved or marked not applicable.", tm, severity="CONTEXTUAL", page="9-5..9-6"))
    else:
        for rid in ("CH9-TIME-01","CH9-TIME-02","CH9-TIME-03","CH9-TIME-04","CH9-TIME-05","CH9-TIME-06","CH9-TIME-07","CH9-TIME-08"):
            rows.append(_row(rid, "UNTESTABLE", "Three adjacent completed durations are not available.", page="9-4..9-5"))

    # ---------------- Independent Rule ----------------
    ind = _mapping_section(o, "independent_rule")
    applicable = ind.get("applicable_rules")
    if isinstance(applicable, Mapping) and applicable:
        vals = list(applicable.values())
        rows.append(_row("CH9-IND-01", "PASS", "Applicable Rules are enumerated independently.", list(applicable.keys()), page="9-6"))
        rows.append(_row("CH9-IND-02", "PASS" if all(isinstance(v, Mapping) and v.get("status") in {"PASS","FAIL","PENDING","UNTESTABLE"} for v in vals) else "FAIL", "Each applicable Rule has its own result.", applicable, page="9-6"))
        rows.append(_row("CH9-IND-03", "PASS" if ind.get("extension_subdivision_independent") is True else ("FAIL" if ind.get("extension_subdivision_independent") is False else "UNTESTABLE"), "Extension and Subdivision are evaluated independently.", ind, page="9-6"))
        rows.append(_row("CH9-IND-04", "PASS" if ind.get("enough_detailed_price_action") is not False else "FAIL", "Insufficient detailed price action prevents application rather than permitting a guessed result.", ind, page="9-6"))
    else:
        for rid in ("CH9-IND-01","CH9-IND-02","CH9-IND-03","CH9-IND-04"):
            rows.append(_row(rid, "UNTESTABLE", "Independent-rule manifest is absent.", page="9-6"))

    # ---------------- Simultaneous Occurrence ----------------
    sim = _mapping_section(o, "simultaneous_occurrence")
    expected = sim.get("expected_applicable_rules")
    observed = sim.get("observed_rule_results")
    if isinstance(expected, list) and isinstance(observed, Mapping):
        missing=[x for x in expected if x not in observed]
        hardfails=[x for x,v in observed.items() if isinstance(v, Mapping) and v.get("status")=="FAIL" and v.get("severity","HARD")=="HARD"]
        rows.append(_row("CH9-SIM-01", "FAIL" if hardfails else "PASS", "All applicable hard Rule failures are surfaced together.", hardfails, page="9-7"))
        rows.append(_row("CH9-SIM-02", "UNTESTABLE" if missing else "PASS", "Missing applicable Rules are explicitly identified.", missing, page="9-7"))
        rows.append(_row("CH9-SIM-03", "PASS" if sim.get("investigative_chain_complete") is True else "UNTESTABLE", "Preliminary through post-pattern investigative chain is explicitly represented.", sim, page="9-7"))
        rows.append(_row("CH9-SIM-04", "PASS" if sim.get("all_or_most_interpretation_selection") is True else "UNTESTABLE", "Best interpretation uses the applicable-parameter comparison without an invented percentage threshold.", sim, severity="CONTEXTUAL", page="9-7"))
        rows.append(_row("CH9-SIM-05", "PASS" if sim.get("post_pattern_behavior_considered") is True else "UNTESTABLE", "Post-pattern behavior remains part of the investigation.", sim, severity="CONTEXTUAL", page="9-7"))
        rows.append(_row("CH9-SIM-06", "PASS" if sim.get("characteristics_not_assumed_synonymous") is True else "UNTESTABLE", "Co-occurring characteristics are not assumed synonymous.", sim, severity="CONTEXTUAL", page="9-7"))
    else:
        for rid in ("CH9-SIM-01","CH9-SIM-02","CH9-SIM-03","CH9-SIM-04","CH9-SIM-05","CH9-SIM-06"):
            rows.append(_row(rid, "UNTESTABLE", "Simultaneous-Occurrence manifest is absent.", page="9-7"))

    # ---------------- Exception Rule Aspect 1 ----------------
    # Exception conditions are computed from authenticated pattern identity,
    # measured geometry and sealed Chapter-5 specialist evidence only.
    ex1 = {}
    failures = ex1.get("important_pre_breaking_point_failures")
    context_values = ex1["unusual_contexts"] if "unusual_contexts" in ex1 else []
    if not isinstance(context_values, (list, tuple, set)):
        raise TypeError(f"CH9_INPUT_SCHEMA:exception_aspect1.unusual_contexts:EXPECTED_SEQUENCE:ACTUAL_{type(context_values).__name__}")
    if any(not isinstance(value, str) for value in context_values):
        raise TypeError("CH9_INPUT_SCHEMA:exception_aspect1.unusual_contexts:EXPECTED_STRING_ITEMS")
    contexts = set(context_values)
    if failures is not None and not isinstance(failures, (list, tuple)):
        raise TypeError(f"CH9_INPUT_SCHEMA:exception_aspect1.important_pre_breaking_point_failures:EXPECTED_SEQUENCE:ACTUAL_{type(failures).__name__}")
    allowed_contexts = {"END_MULTIWAVE_OR_LARGER","TERMINAL_WAVE5_OR_C","CONTRACTING_OR_EXPANDING_TRIANGLE"}
    if isinstance(failures, list):
        validctx=bool(contexts & allowed_contexts)
        rows.append(_row("CH9-EX1-01", "PASS" if all(ex1.get("provenance_verified",{}).get(x) is True for x in failures) else "FAIL", "Every exception-eligible important Rule must be proven to originate before the Chapter-5 Breaking Point.", failures, page="9-7"))
        rows.append(_row("CH9-EX1-02", "PASS" if validctx else "FAIL", "At least one source-defined unusual context is substantiated.", list(contexts), page="9-7"))
        rows.append(_row("CH9-EX1-03", "FAIL" if len(failures)>1 else "PASS", "No more than one important pre-Breaking-Point Rule may be broken simultaneously.", failures, page="9-7"))
        rows.append(_row("CH9-EX1-04", "PASS" if ex1.get("triangle_terminal_exception_hotspot_reviewed") is True else "UNTESTABLE", "Triangle/Terminal exception scope is explicitly reviewed.", ex1, severity="CONTEXTUAL", page="9-7"))
        rows.append(_row("CH9-EX1-05", "PASS" if ex1.get("substantiation_present") is True else "FAIL", "The Rule failure must have substantiation.", ex1, page="9-8"))
        rows.append(_row("CH9-EX1-06", "PASS" if ex1.get("failed_rule_preserved") is True else "FAIL", "The broken Rule remains visible in the exception ledger.", ex1, page="9-8"))
        rows.append(_row("CH9-EX1-07", "PASS" if ex1.get("exception_is_candidate_not_waiver") is True else "FAIL", "Exception creates a candidate/reclassification pathway, not a silent waiver.", ex1, page="9-8"))
        rows.append(_row("CH9-EX1-08", "PASS" if (len(failures)==0 or (len(failures)==1 and validctx and ex1.get("substantiation_present") is True)) else "FAIL", "Aspect-1 eligibility gate.", ex1, page="9-8"))
    else:
        for rid in ("CH9-EX1-01","CH9-EX1-02","CH9-EX1-03","CH9-EX1-04","CH9-EX1-05","CH9-EX1-06","CH9-EX1-07","CH9-EX1-08"):
            rows.append(_row(rid, "UNTESTABLE", "Exception Aspect-1 evidence is absent.", page="9-7..9-8"))

    # ---------------- Exception Rule Aspect 2 ----------------
    # Wave-3/Wave-5 breaks and triangle apex-time thrust are OHLC measurements.
    ex2 = {}
    if ex2:
        w3 = ex2.get("wave3_breaks_2_4_trendline") is True
        w5 = ex2.get("wave5_breaks_2_4_trendline") is True
        rows.append(_row("CH9-EX2-01", "FAIL" if w3 else "PASS", "Wave-3 breaking a true 2-4 trendline is a hard contradiction.", ex2, page="9-8"))
        rows.append(_row("CH9-EX2-02", "PASS" if (not w5 or ex2.get("terminal_reclassification_activated") is True) else "FAIL", "Wave-5 breaking a true 2-4 trendline activates Terminal Impulse reclassification.", ex2, page="9-8"))
        thrust = ex2.get("triangle_thrust_beyond_apex_time") is True
        rows.append(_row("CH9-EX2-03", "PASS" if (not thrust or ex2.get("terminal_or_prior_nonlimiting_alternative_activated") is True) else "FAIL", "Triangle thrust beyond apex time activates the source-supported alternatives.", ex2, page="9-8"))
    else:
        for rid in ("CH9-EX2-01","CH9-EX2-02","CH9-EX2-03"):
            rows.append(_row(rid, "UNTESTABLE", "Exception Aspect-2 evidence is absent.", page="9-8"))

    # ---------------- Structure Integrity ----------------
    si = _mapping_section(o, "structure_integrity")
    if si:
        rows.append(_row("CH9-SI-01", "PASS" if si.get("past_provable_structure_preserved") is True else "FAIL", "Past provable Structure remains authoritative.", si, page="9-8"))
        rows.append(_row("CH9-SI-02", "PASS" if si.get("compacted_structure_immutable") is True else "FAIL", "Properly compacted Structure is not changed merely to fit a preferred interpretation.", si, page="9-8"))
        rows.append(_row("CH9-SI-03", "PASS" if si.get("external_context_cannot_rewrite_structure") is True else "FAIL", "Fundamentals, indicators, sentiment, volume, open interest, news and narrative cannot rewrite canonical Structure.", si, page="9-8"))
        rows.append(_row("CH9-SI-04", "PASS" if si.get("change_requires_data_correction_or_replay_invalidation") is True else "FAIL", "A Structure change requires explicit data-correction or replay-invalidation evidence.", si, page="9-8"))
        rows.append(_row("CH9-SI-05", "PASS" if si.get("extreme_direction_confidence_requires_last_segment_termination") is True else "UNTESTABLE", "Extreme confidence in a directional change is restricted until the last wave segment terminates.", si, severity="HARD", page="9-8"))
    else:
        for rid in ("CH9-SI-01","CH9-SI-02","CH9-SI-03","CH9-SI-04","CH9-SI-05"):
            rows.append(_row(rid, "UNTESTABLE", "Structure-integrity evidence is absent.", page="9-8"))

    # ---------------- Locking in Structure A-J ----------------
    lk = _mapping_section(o, "locking_workflow")
    required = [
        "A_mark_every_monowave_termination", "B_retracement_and_preconstructive_logic",
        "C_group_structure_labels", "D_classify_impulsive_or_corrective", "E_apply_essential_rules",
        "F_progress_labels_and_conditional_rules", "G_advanced_rules_and_guidelines",
        "H_compact_to_base_structure", "I_assign_complexity", "J_recursive_reassessment",
    ]
    for i,key in enumerate(required,1):
        rows.append(_row(f"CH9-LOCK-{i:02d}", "PASS" if lk.get(key) is True else "UNTESTABLE", f"Lock workflow step {key} must be explicitly evidenced.", lk, page="9-8..9-9"))
    stable = lk.get("recursive_reassessment_result")
    rows.append(_row("CH9-LOCK-11", "PASS" if stable == "STABLE" else ("FAIL" if stable == "UNSTABLE" else "UNTESTABLE"), "B-J reassessment must return to Step B until surrounding Structure is stable.", lk, page="9-9"))

    # ---------------- Progress-label flexibility ----------------
    pl = _mapping_section(o, "progress_label_flexibility")
    checks = [
        ("CH9-PL-01", pl.get("labels_not_guessed_before_series_end") is True, "Progress Labels are not guessed before the Series ends."),
        ("CH9-PL-02", pl.get("trend_direction_can_be_traded_without_label") is True, "Trading need not depend on knowing the current Progress Label."),
        ("CH9-PL-03", pl.get("minimum_structure_labels") in (3,5), "At least three or five Structure Labels are required before completing/naming an Elliott pattern."),
        ("CH9-PL-04", pl.get("no_preconceived_future_behavior") is True, "No preconceived future behavior is used."),
        ("CH9-PL-05", pl.get("combine_only_complete_series") is True, "Patterns are combined only when an identifiable Series is complete and criteria are met."),
        ("CH9-PL-06", pl.get("progress_labels_are_final_touch") is True, "Progress Labels are the final descriptive layer, not the construction starting point."),
        ("CH9-PL-07", pl.get("compaction_replaces_internal_labels_on_longer_term") is True, "After compaction, the base Structure—not internal Progress Labels—is used on longer-term charts."),
        ("CH9-PL-08", pl.get("base_structure_integrated_into_larger_series") is True, "Compacted base Structure is integrated into the larger Series."),
    ]
    for rid, ok, detail in checks:
        rows.append(_row(rid, "PASS" if ok else "UNTESTABLE", detail, pl, severity="HARD" if rid in {"CH9-PL-03","CH9-PL-05"} else "CONTEXTUAL", page="9-10"))

    # Replace caller-assertion-derived rows with measurements in the independently
    # assembled and signed CH9 evidence contract. A content digest alone is not
    # provider authentication, so rule statuses remain UNTESTABLE until EVIDENCE_VERIFIED.
    contract = c.get("ch9_evidence_contract_result")
    if not isinstance(contract, Mapping):
        contract = {"status": "UNTESTABLE", "errors": [], "missing": ["CH9_EVIDENCE_INPUT_NOT_BUILT"]}
    contract_status = str(contract.get("evidence_status") or contract.get("status") or "UNTESTABLE").upper()
    measured = contract.get("measured_ch9_evidence") if isinstance(contract.get("measured_ch9_evidence"), Mapping) else {}
    measured_authenticated = (
        contract_status == "EVIDENCE_VERIFIED" and measured.get("authentication_status") == "PASS"
        and measured.get("evidence_status") == "AUTHENTICATED"
        and measured.get("content_binding_status") == "PASS"
    )
    def _replace(rule_id, status_value, detail, evidence=None, *, severity="HARD", page="9-1"):
        replacement_row = _row(rule_id, status_value, detail, evidence, severity=severity, page=page)
        for pos, existing in enumerate(rows):
            if existing.get("rule_id") == rule_id:
                rows[pos] = replacement_row
                return
        rows.append(replacement_row)

    measured_tt = measured.get("trendline_touchpoints") if isinstance(measured.get("trendline_touchpoints"), Mapping) else {}
    tt_ready = measured_authenticated and measured_tt.get("status") == "PASS" and measured.get("same_degree_supported_by_ch7") is True
    contact_count = measured_tt.get("contact_count")
    measured_family = str(measured.get("pattern_family") or "").upper()
    complex_level = None
    ch7_complexity = contract.get("ch7_evidence", {}).get("complexity_derivation") if isinstance(contract.get("ch7_evidence"), Mapping) else None
    if isinstance(ch7_complexity, Mapping):
        complex_level = ch7_complexity.get("complexity_level")
    if tt_ready and isinstance(contact_count, int):
        _replace("CH9-TT-01", "PASS" if contact_count <= 6 else "FAIL",
                 "Six same-Degree pivot opportunities were counted from the two derived opposing trendlines.", measured_tt, page="9-1")
        if measured_family in {"IMPULSION", "IMPULSE", "TERMINAL", "TERMINAL_IMPULSE", "TRIANGLE", "CONTRACTING_TRIANGLE", "EXPANDING_TRIANGLE"}:
            _replace("CH9-TT-02", "PASS" if contact_count <= 4 else "FAIL",
                     "Measured count against the two pivot-derived trendlines; more than four same-Degree contacts contradicts the source rule for five-segment Impulse/Triangle patterns.", measured_tt, page="9-1..9-2")
        else:
            _replace("CH9-TT-02", "NOT_APPLICABLE" if measured_authenticated and measured_family else "UNTESTABLE", "The authenticated family is outside the measured five-segment Impulse/Terminal/Triangle scope; absence of authenticated family remains UNTESTABLE.", measured_tt, page="9-1")
        _replace("CH9-TT-03", "PASS", "CH7 supports the exact ordered wave series as same-Degree; this remains diagnostic support, not absolute proof.", {"same_degree_supported_by_ch7": True, "ordered_wave_ids": measured.get("ordered_wave_ids")}, page="9-2")
        _replace("CH9-TT-04", "PASS" if measured_tt.get("two_distinct_opposing_lines") is True else "UNTESTABLE",
                 "Opposing trendlines are independently constructed from the sealed pivot pairs A-C and B-D.", measured_tt.get("trendlines"), page="9-1")
        if isinstance(complex_level, int) and complex_level >= 2 and contact_count > 4:
            _replace("CH9-TT-05", "PASS", "The measured excess-contact signal is surfaced as a corrective-activity diagnostic at Complex Poly/Multi/Macrowave scale; no structural relabeling is performed.", {"complexity_level": complex_level, "contact_count": contact_count, "diagnostic": "CORRECTIVE_ACTIVITY_SIGNAL"}, severity="CONTEXTUAL", page="9-2")
        elif contact_count <= 4 or (isinstance(complex_level, int) and complex_level < 2):
            _replace("CH9-TT-05", "NOT_APPLICABLE", "The measured contact/complexity conditions do not activate the Complex-scale excess-contact observation.", {"complexity_level": complex_level, "contact_count": contact_count}, severity="CONTEXTUAL", page="9-2")
        else:
            _replace("CH9-TT-05", "UNTESTABLE", "More than four contacts are measured but Complex Poly/Multi/Macrowave Degree is not established.", measured_tt, severity="CONTEXTUAL", page="9-2")
        impulse_family = measured_family in {"IMPULSION", "IMPULSE", "TERMINAL", "TERMINAL_IMPULSE"}
        _replace("CH9-TT-06", ("FAIL" if contact_count > 4 else "PASS") if impulse_family else "NOT_APPLICABLE",
                 "Impulse excess contacts are compared with CH7 same-Degree support; non-Impulse families are outside this conditional branch.", measured_tt, page="9-2")
    else:
        for rid, detail, page, severity in (
            ("CH9-TT-01", "Measured six-pivot/two-line geometry is not authenticated or complete.", "9-1", "HARD"),
            ("CH9-TT-02", "Measured five-segment trendline geometry is unavailable.", "9-1..9-2", "HARD"),
            ("CH9-TT-03", "CH7 same-Degree support is not authenticated for the exact ordered wave series.", "9-2", "HARD"),
            ("CH9-TT-04", "Two distinct opposing trendlines are not geometrically established.", "9-1", "HARD"),
            ("CH9-TT-05", "Complex-scale contact count is not measured.", "9-2", "CONTEXTUAL"),
            ("CH9-TT-06", "Impulse contact count / Degree support is not measured.", "9-2", "HARD"),
        ):
            _replace(rid, "UNTESTABLE", detail, measured_tt, severity=severity, page=page)
    if measured_authenticated and measured_family not in {"CORRECTION", "CORRECTIVE", "FLAT", "ZIGZAG", "STANDARD_CORRECTION"}:
        _replace("CH9-TT-07", "NOT_APPLICABLE", "The authenticated candidate is not a Standard non-Triangle correction.", measured_tt, severity="CONTEXTUAL", page="9-2")
    else:
        _replace("CH9-TT-07", "UNTESTABLE", "Standard-correction four-point touch test requires authenticated source trendline anchors; the CH3-CH5 handoff does not provide them. No proxy lines are fitted through all four points.", measured_tt, severity="CONTEXTUAL", page="9-2")
    if measured_authenticated and measured_family not in {"ZIGZAG"}:
        _replace("CH9-TT-08", "NOT_APPLICABLE", "The authenticated candidate is not a Zigzag; the fourth-touch Zigzag branch is inactive.", measured_tt, severity="CONTEXTUAL", page="9-3")
    else:
        _replace("CH9-TT-08", "UNTESTABLE", "The source's Zigzag fourth-touch resolution requires authenticated higher/lower-degree line and pattern context not present in this measured geometry envelope.", measured_tt, severity="CONTEXTUAL", page="9-3")

    measured_time = measured.get("wave_time_measurements") if isinstance(measured.get("wave_time_measurements"), Mapping) else {}
    time_windows = measured_time.get("adjacent_three_wave_windows") if isinstance(measured_time.get("adjacent_three_wave_windows"), list) else []
    time_ready = measured_authenticated and measured_time.get("status") == "PASS" and bool(time_windows)
    any_exact_triple = any(isinstance(w, Mapping) and w.get("all_three_exactly_equal") is True for w in time_windows)
    if time_ready:
        _replace("CH9-TIME-01", "FAIL" if any_exact_triple else "UNTESTABLE",
                 "Wall-clock durations are measured from sealed CH7 wave start/end timestamps. Exact equality proves a violation; unequal values remain UNTESTABLE because the Bible supplies no numeric equivalence tolerance.", measured_time, page="9-4")
        _replace("CH9-TIME-02", "PASS", "Exact ordered three-wave group is supported as same-Degree by CH7.", {"same_degree_supported_by_ch7": True, "windows": time_windows}, page="9-4")
        _replace("CH9-TIME-03", "PASS" if any(w.get("observation_a_candidate") or w.get("observation_c_candidate") for w in time_windows) else "UNTESTABLE",
                 "Observation A/C are shown as exact-time candidates only; Observation B's 'much longer' has no source numeric threshold.", time_windows, severity="CONTEXTUAL", page="9-4")
        exact_a_sum = any(w.get("observation_a_candidate") and
                          (w.get("durations_seconds", [None,None,None])[2] == sum(w.get("durations_seconds", [0,0,0])[:2])) for w in time_windows)
        _replace("CH9-TIME-04", "PASS" if exact_a_sum else "UNTESTABLE",
                 "For an exact-equal first pair, the third-to-combined-duration comparison is computed; no unstated tolerance is introduced.", time_windows, severity="CONTEXTUAL", page="9-4")
        has_b_candidate = any(w.get("observation_b_review_candidate_only") for w in time_windows)
        _replace("CH9-TIME-05", "UNTESTABLE" if has_b_candidate else "NOT_APPLICABLE",
                 "Observation B remains a review candidate only: the source gives no numerical threshold for 'much longer'; raw time ratios remain visible.", time_windows, severity="CONTEXTUAL", page="9-4")
        has_c_candidate = any(w.get("observation_c_candidate") for w in time_windows)
        _replace("CH9-TIME-06", "UNTESTABLE" if has_c_candidate else "NOT_APPLICABLE",
                 "Fibonacci time ratios are measured and displayed, but a numeric acceptance tolerance is not source-defined.", time_windows, severity="CONTEXTUAL", page="9-4")
        _replace("CH9-TIME-07", "UNTESTABLE" if measured_family == "FLAT" else "NOT_APPLICABLE",
                 "Flat time-example classification requires additional source context; sealed durations and ratios are preserved without caller labels.", time_windows, severity="CONTEXTUAL", page="9-5")
        level_for_time = complex_level if isinstance(complex_level, int) else 0
        _replace("CH9-TIME-08", "UNTESTABLE" if any_exact_triple and level_for_time > 1 else "NOT_APPLICABLE",
                 "An exact three-way time conflict above simple Polywave scale is surfaced for incomplete-third/lower-Degree reassessment; it is not silently resolved.", time_windows, severity="CONTEXTUAL", page="9-5..9-6")
    else:
        for rid in ("CH9-TIME-01","CH9-TIME-02","CH9-TIME-03","CH9-TIME-04","CH9-TIME-05","CH9-TIME-06","CH9-TIME-07","CH9-TIME-08"):
            _replace(rid, "UNTESTABLE", "Authenticated sealed-wave wall-clock measurements are unavailable.", measured_time, severity="HARD" if rid in {"CH9-TIME-01","CH9-TIME-02"} else "CONTEXTUAL", page="9-4..9-5")

    ex1m = measured.get("exception_aspect1") if isinstance(measured.get("exception_aspect1"), Mapping) else {}
    contexts = ex1m.get("unusual_contexts") if isinstance(ex1m.get("unusual_contexts"), list) else []
    failure_ledger = ex1m.get("pre_breaking_point_rule_failure_ledger") if isinstance(ex1m.get("pre_breaking_point_rule_failure_ledger"), Mapping) else {}
    known_failures = failure_ledger.get("known_failures") if isinstance(failure_ledger.get("known_failures"), list) else []
    known_failure_count = failure_ledger.get("known_failure_count") if isinstance(failure_ledger.get("known_failure_count"), int) else len(known_failures)
    ex1_ready = measured_authenticated and measured.get("wave_path_status") == "PASS"
    if ex1_ready:
        _replace("CH9-EX1-01", "PASS" if known_failures and all(isinstance(x, Mapping) and str(x.get("rule_id", "")).startswith("CH5-") and x.get("source_scope") == "CH5_CONSTRUCTION_ENGINE_PRE_BREAKING_POINT_SCREEN" for x in known_failures) else ("UNTESTABLE" if known_failure_count else "NOT_APPLICABLE"),
                 "Only measured Chapter-5 construction failures with explicit pre-Breaking-Point source scope are counted; the Chapter 3/4 ledgers remain absent.", failure_ledger, page="9-7")
        _replace("CH9-EX1-02", "PASS" if contexts else ("FAIL" if known_failure_count else "NOT_APPLICABLE"),
                 "An unusual context is required only when an important-rule failure is being excused; contexts are derived from authenticated pattern identity and measured geometry.", contexts, page="9-7")
        _replace("CH9-EX1-03", "FAIL" if known_failure_count > 1 else ("UNTESTABLE" if known_failure_count else "NOT_APPLICABLE"),
                 "At least two measured important Chapter-5 rule failures eliminate an exception; zero failures means no exception is invoked, while one remains unresolved because Chapter 3/4 coverage is absent.", failure_ledger, page="9-7")
        _replace("CH9-EX1-04", "PASS" if contexts else ("UNTESTABLE" if known_failure_count else "NOT_APPLICABLE"),
                 "Triangle/Terminal/Multiwave context review is generated from authenticated source structure and geometry; no caller hotspot flag is accepted.", contexts, severity="CONTEXTUAL", page="9-7")
        _replace("CH9-EX1-05", "FAIL" if known_failure_count > 1 else ("UNTESTABLE" if known_failure_count == 1 else "NOT_APPLICABLE"),
                 "A single known Chapter-5 construction failure cannot be certified as the only important pre-Breaking-Point failure while complete Chapter 3/4 ledgers are missing.", failure_ledger, page="9-8")
        _replace("CH9-EX1-06", "PASS" if known_failures else "NOT_APPLICABLE",
                 "The source-linked measured failure ledger is retained without caller-supplied rule names.", failure_ledger, page="9-8")
        _replace("CH9-EX1-07", "PASS",
                 "Exception handling is non-waiving: it creates only a candidate pathway and cannot mutate Structure or authorize a lock.", {"automatic_waiver": False, "structural_mutation_allowed": False, "final_lock_permitted": False}, page="9-8")
        _replace("CH9-EX1-08", "FAIL" if known_failure_count > 1 else ("UNTESTABLE" if known_failure_count else "NOT_APPLICABLE"),
                 "Aspect-1 eligibility cannot pass until the complete authenticated Chapter-3/4/5 pre-Breaking-Point failure ledger exists.", failure_ledger, page="9-8")
    else:
        for rid in ("CH9-EX1-01","CH9-EX1-02","CH9-EX1-03","CH9-EX1-04","CH9-EX1-05","CH9-EX1-06","CH9-EX1-07","CH9-EX1-08"):
            _replace(rid, "UNTESTABLE", "Authenticated pattern context and pre-Breaking-Point failure measurements are unavailable.", ex1m, page="9-7..9-8")

    ex2_impulse = measured.get("impulse_2_4_trendline") if isinstance(measured.get("impulse_2_4_trendline"), Mapping) else {}
    ex2_triangle = measured.get("triangle_apex_thrust") if isinstance(measured.get("triangle_apex_thrust"), Mapping) else {}
    impulse_scope = measured_family in {"IMPULSION", "IMPULSE", "TERMINAL", "TERMINAL_IMPULSE"}
    if measured_authenticated and not impulse_scope:
        _replace("CH9-EX2-01", "NOT_APPLICABLE", "The authenticated pattern family is not an Impulse/Terminal; the 2-4 line restriction is inactive.", ex2_impulse, page="9-8")
        _replace("CH9-EX2-02", "NOT_APPLICABLE", "The authenticated pattern family is not an Impulse/Terminal; the Wave-5 Terminal-reclassification branch is inactive.", ex2_impulse, page="9-8")
    elif measured_authenticated and ex2_impulse.get("status") == "PASS":
        w3_break = ex2_impulse.get("wave3_break") is True
        w5_break = ex2_impulse.get("wave5_break") is True
        _replace("CH9-EX2-01", "FAIL" if w3_break else "PASS",
                 "Wave-3 intrusion through the measured P2-P4 line is detected from authenticated OHLC extremes.", ex2_impulse, page="9-8")
        terminal_family = measured_family in {"TERMINAL", "TERMINAL_IMPULSE"}
        _replace("CH9-EX2-02", "FAIL" if (w5_break and not terminal_family) else "PASS",
                 "A measured Wave-5 break of the true P2-P4 line requires Terminal Impulse classification; caller reclassification flags are ignored.",
                 {**ex2_impulse, "terminal_classification_in_CH4_identity": terminal_family,
                  "terminal_reclassification_candidate": w5_break}, page="9-8")
    else:
        _replace("CH9-EX2-01", "UNTESTABLE", "Authenticated five-wave impulse/terminal P2-P4 intrawave geometry is unavailable.", ex2_impulse, page="9-8")
        _replace("CH9-EX2-02", "UNTESTABLE", "Authenticated Wave-5 path and Terminal classification evidence are unavailable.", ex2_impulse, page="9-8")
    triangle_scope = measured_family in {"TRIANGLE", "CONTRACTING_TRIANGLE", "EXPANDING_TRIANGLE"}
    if measured_authenticated and not triangle_scope:
        _replace("CH9-EX2-03", "NOT_APPLICABLE", "The authenticated pattern family is not a Triangle; apex-time thrust exception branch is inactive.", ex2_triangle, page="9-8")
    elif measured_authenticated and ex2_triangle.get("status") == "PASS":
        thrust = ex2_triangle.get("continued_beyond_apex_time") is True
        _replace("CH9-EX2-03", "PASS",
                 "Triangle thrust continuation beyond the measured A-C/B-D apex time is derived from post-E OHLC; when triggered, both source-supported alternatives are emitted as candidates.", ex2_triangle, page="9-8")
    else:
        _replace("CH9-EX2-03", "UNTESTABLE", "Authenticated triangle apex-time geometry and post-E thrust observations are unavailable.", ex2_triangle, page="9-8")

    # Caller-entered summaries for Independent, Simultaneous Occurrence, Structure
    # Integrity and Progress Labels are retained as observations, not accepted as
    # authenticated proof. Lock workflow claims are PENDING until the pipeline emits
    # an exact workflow receipt bound to the immutable candidate identity.
    caller_only_sections = {
        "CH9-IND-": ("UNTESTABLE", "CALLER_OBSERVATION_NOT_AUTHENTICATED"),
        "CH9-SIM-": ("UNTESTABLE", "APPLICABILITY_AND_RULE_RESULTS_NOT_AUTHENTICATED"),
        "CH9-SI-": ("UNTESTABLE", "STRUCTURE_INTEGRITY_RECEIPT_NOT_BOUND"),
        "CH9-PL-": ("UNTESTABLE", "PROGRESS_LABEL_OBSERVATION_NOT_AUTHENTICATED"),
        "CH9-LOCK-": ("PENDING", "PIPELINE_BOUND_A_TO_J_WORKFLOW_RECEIPT_AWAITED"),
    }
    for prefix, (forced_status, reason_code) in caller_only_sections.items():
        for _row_item in rows:
            if _row_item.get("rule_id", "").startswith(prefix):
                _row_item["caller_assertion_only"] = True
                _row_item["caller_asserted_status"] = _row_item.get("status")
                _row_item["status"] = forced_status
                _row_item["status_reason_code"] = reason_code
                _row_item["detail"] += " Caller-supplied Boolean/label values are retained for audit but cannot establish this result without a bound internal evidence receipt."

    locking_workflow_execution = None
    if _pipeline_token is _PIPELINE_WORKFLOW_TOKEN and isinstance(_workflow_context, Mapping):
        try:
            _workflow_module = _load_actual_aj_workflow()
            locking_workflow_execution = _workflow_module.evaluate_workflow(c, _workflow_context)
            _step_to_rule = {"A":"CH9-LOCK-01", "B":"CH9-LOCK-02", "C":"CH9-LOCK-03",
                             "D":"CH9-LOCK-04", "E":"CH9-LOCK-05", "F":"CH9-LOCK-06",
                             "G":"CH9-LOCK-07", "H":"CH9-LOCK-08", "I":"CH9-LOCK-09",
                             "J":"CH9-LOCK-10", "J_REPEAT":"CH9-LOCK-11"}
            _states = {str(row.get("step")): row for row in locking_workflow_execution.get("steps", []) if isinstance(row, Mapping)}
            for _row_item in rows:
                _step = next((k for k, v in _step_to_rule.items() if v == _row_item.get("rule_id")), None)
                if _step is None:
                    continue
                _workflow_row = _states.get(_step)
                if isinstance(_workflow_row, Mapping):
                    _row_item["caller_assertion_only"] = False
                    _row_item["status"] = _workflow_row.get("status", "UNTESTABLE")
                    _row_item["status_reason_code"] = _workflow_row.get("reason_code", "ACTUAL_AJ_WORKFLOW_STATUS")
                    _row_item["detail"] = str(_workflow_row.get("detail") or _row_item.get("detail") or "")
                    _row_item["evidence"] = deepcopy(_workflow_row.get("evidence", []))
                    _row_item["workflow_step"] = _step
                    _row_item["workflow_execution_sha256"] = locking_workflow_execution.get("workflow_result_sha256")
                else:
                    _row_item["status"] = "UNTESTABLE"
                    _row_item["status_reason_code"] = "ACTUAL_AJ_WORKFLOW_STEP_RESULT_MISSING"
        except Exception as _workflow_exc:
            locking_workflow_execution = {
                "engine": "CH9-AJ-WORKFLOW-1.0", "status": "BLOCKED",
                "error": f"{type(_workflow_exc).__name__}: {str(_workflow_exc)[:500]}",
                "caller_locking_workflow_fields_accepted": False,
                "final_lock_permitted": False, "certification_authority": "NONE",
                "structural_mutation_allowed": False,
            }
            for _row_item in rows:
                if str(_row_item.get("rule_id", "")).startswith("CH9-LOCK-"):
                    _row_item["status"] = "BLOCKED"
                    _row_item["status_reason_code"] = "ACTUAL_AJ_WORKFLOW_EXECUTION_BLOCKED"
                    _row_item["evidence"] = locking_workflow_execution

    # Failed evidence-contract validation blocks downstream measurement; it is
    # not converted into a market-rule FAIL. Missing/inactive trust roots remain
    # UNTESTABLE. This preserves the root cause and avoids status substitution.
    if contract_status == "FAILED_VALIDATION":
        measured_rule_ids = {f"CH9-{group}-{i:02d}" for group, count in (("TT",8),("TIME",8),("EX1",8),("EX2",3)) for i in range(1,count+1)}
        _set_rows_status(rows, measured_rule_ids, "BLOCKED", "EVIDENCE_CONTRACT_VALIDATION_FAILED",
                         "Measurement withheld because the authenticated evidence contract failed validation; no structural conclusion is inferred.")
        _set_rows_status(rows, {f"CH9-LOCK-{i:02d}" for i in range(1,12)}, "BLOCKED", "UPSTREAM_EVIDENCE_PREREQUISITE_FAILED",
                         "The A-J structural workflow cannot execute while the candidate evidence contract is invalid.")

    # Recompute status metadata after all measured and provenance corrections.
    _decorate_rule_rows(rows)

    caller_assertions_ignored = {
        "trendline_touchpoints": sorted((o.get("trendline_touchpoints") or {}).keys()) if isinstance(o.get("trendline_touchpoints"), Mapping) else [],
        "time_rule": sorted((o.get("time_rule") or {}).keys()) if isinstance(o.get("time_rule"), Mapping) else [],
        "exception_aspect1": sorted((o.get("exception_aspect1") or {}).keys()) if isinstance(o.get("exception_aspect1"), Mapping) else [],
        "exception_aspect2": sorted((o.get("exception_aspect2") or {}).keys()) if isinstance(o.get("exception_aspect2"), Mapping) else [],
        "policy": "CALLER_ASSERTIONS_NOT_OPERANDS_FOR_CH9_TT_TIME_EX1_EX2",
    }
    status = _overall(rows)
    rule_status_counts = _status_counts(rows)
    class_status_summary = _class_status_summary(rows)
    hard_failures = [r["rule_id"] for r in rows if r["status"] == "FAIL" and r["rule_class"] == "HARD_RULE"]
    conditional_failures = [r["rule_id"] for r in rows if r["status"] == "FAIL" and r["rule_class"] == "CONDITIONAL_RULE"]
    blocked_rules = [r["rule_id"] for r in rows if r["status"] == "BLOCKED" and r["rule_class"] in GATING_RULE_CLASSES]
    hard_pending = [r["rule_id"] for r in rows if r["status"] in ("PENDING", "UNTESTABLE", "BLOCKED") and r["rule_class"] in GATING_RULE_CLASSES]
    return {
        "engine": ENGINE,
        "candidate_id": c.get("candidate_id") if isinstance(c.get("candidate_id"), str) else None,
        "observation_source_field": observation_source_field,
        "input_alias_diagnostics": input_alias_diagnostics,
        # Preserve the structural diagnostic status and all 61 rule rows.
        "evidence_contract_status": contract_status,
        "evidence_contract": contract,
        "measured_ch9_evidence": measured,
        "locking_workflow_execution": locking_workflow_execution,
        "caller_assertions_ignored": caller_assertions_ignored,
        # Chapter 9 diagnostics consume the measured evidence contract but have
        # no final-lock grant or veto authority.
        "status": status,
        "diagnostic_status": status,
        "authorization_status": ("BLOCKED_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY" if contract_status == "EVIDENCE_VERIFIED" else ("BLOCKED_EVIDENCE_VALIDATION_FAILED" if contract_status == "FAILED_VALIDATION" else "BLOCKED_PENDING_AUTHENTICATED_EVIDENCE")),
        "authorization_blockers": (["CH9_HAS_NO_FINAL_LOCK_GRANT_AUTHORITY"] if contract_status == "EVIDENCE_VERIFIED" else (["CH9_EVIDENCE_VALIDATION_FAILED"] if contract_status == "FAILED_VALIDATION" else ["CH9_EVIDENCE_INPUT_NOT_VERIFIED"])),
        "certification_authority": "NONE",
        "final_lock_authority": "NONE",
        "final_lock_grant_authority": False,
        "final_lock_veto_authority": False,
        "final_lock_permitted": False,
        "structural_mutation_allowed": False,
        "rule_count": len(RULE_REGISTRY),
        "registered_rule_ids": list(RULE_REGISTRY),
        "executed_rule_ids": [r["rule_id"] for r in rows],
        "coverage": {"registered": len(RULE_REGISTRY), "executed_unique": len(set(r["rule_id"] for r in rows)), "pct": 100.0 if set(RULE_REGISTRY)==set(r["rule_id"] for r in rows) else 100.0*len(set(r["rule_id"] for r in rows))/len(RULE_REGISTRY)},
        "rules": rows,
        "rule_status_counts": rule_status_counts,
        "rule_class_summary": class_status_summary,
        "hard_blockers": hard_failures,
        "conditional_rule_failures": conditional_failures,
        "blocked_rules": blocked_rules,
        "certification_holds": hard_pending,
        "source": SOURCE,
        "source_manifest_hash": _hash(SOURCE),
    }


def _ch9_preserve_record(value: Any, _seen=None, _depth: int = 0) -> Any:
    """Return a bounded JSON-safe snapshot without dropping malformed values.

    JSON-native structures are retained recursively. Non-string mapping keys,
    cycles, sets, bytes and opaque Python objects receive explicit typed
    representations. Such representations are hashable but are not claimed to
    be byte-identical to an original transport payload.
    """
    if _seen is None:
        _seen = set()
    if _depth > 64:
        return {"__snapshot_marker__": "MAX_DEPTH_REACHED", "__python_type__": type(value).__name__}
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"__nonfinite_float__": repr(value)}
    if isinstance(value, bytes):
        import base64
        return {"__bytes_base64__": base64.b64encode(value).decode("ascii")}
    if isinstance(value, bytearray):
        import base64
        return {"__bytearray_base64__": base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, Mapping):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            if all(isinstance(key, str) for key in value.keys()):
                return {key: _ch9_preserve_record(item, _seen, _depth + 1) for key, item in value.items()}
            return {
                "__mapping_entries__": [
                    [_ch9_preserve_record(key, _seen, _depth + 1),
                     _ch9_preserve_record(item, _seen, _depth + 1)]
                    for key, item in value.items()
                ],
                "__python_type__": type(value).__name__,
            }
        finally:
            _seen.discard(ident)
    if isinstance(value, (list, tuple)):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            return [_ch9_preserve_record(item, _seen, _depth + 1) for item in value]
        finally:
            _seen.discard(ident)
    if isinstance(value, (set, frozenset)):
        ident = id(value)
        if ident in _seen:
            return {"__snapshot_marker__": "CIRCULAR_REFERENCE", "__python_type__": type(value).__name__}
        _seen.add(ident)
        try:
            items = [_ch9_preserve_record(item, _seen, _depth + 1) for item in value]
            items.sort(key=lambda item: json.dumps(item, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
            return {"__set_items__": items, "__python_type__": type(value).__name__}
        finally:
            _seen.discard(ident)
    try:
        rendered = repr(value)
    except Exception as exc:
        rendered = f"<repr-failed:{type(exc).__name__}>"
    return {
        "__python_type__": f"{type(value).__module__}.{type(value).__qualname__}",
        "__repr__": rendered[:8192],
        "__snapshot_marker__": "OPAQUE_OBJECT_REPR",
    }


def _ch9_snapshot_is_complete(snapshot: Any) -> bool:
    if isinstance(snapshot, Mapping):
        if snapshot.get("__snapshot_marker__") in {"MAX_DEPTH_REACHED", "CIRCULAR_REFERENCE", "OPAQUE_OBJECT_REPR"}:
            return False
        return all(_ch9_snapshot_is_complete(value) for value in snapshot.values())
    if isinstance(snapshot, list):
        return all(_ch9_snapshot_is_complete(value) for value in snapshot)
    return True


def input_record_metadata(value: Any, *, input_index: int = 0,
                          input_source_field: str | None = None,
                          source_item_index: int | None = None) -> dict:
    """Fingerprint one raw CH9 ingress value before normalization or mutation."""
    snapshot = _ch9_preserve_record(value)
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return {
        "input_index": int(input_index),
        "input_source_field": input_source_field,
        "source_item_index": int(input_index if source_item_index is None else source_item_index),
        "record_hash": digest,
        "input_record_sha256": digest,
        "record_hash_algorithm": "SHA256",
        "record_hash_basis": "CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1",
        "raw_record_snapshot": snapshot,
        "raw_record_snapshot_complete": _ch9_snapshot_is_complete(snapshot),
        "raw_record_preserved": True,
        "hash_computed_before_normalization": True,
    }


def _ch9_rejected_candidate(meta: Mapping[str, Any], *, candidate_id: Any,
                             reason_code: str, detail: str,
                             actual_type: str, path: str = "$",
                             error_type: str = "SCHEMA_VALIDATION") -> dict:
    """Create a schema-complete rejection row with its original ingress record."""
    snapshot = meta.get("raw_record_snapshot")
    return {
        "engine": ENGINE,
        "input_index": meta.get("input_index"),
        "input_source_field": meta.get("input_source_field"),
        "source_item_index": meta.get("source_item_index"),
        "candidate_id": candidate_id if isinstance(candidate_id, str) else None,
        "status": "FAILED_VALIDATION",
        "diagnostic_status": "FAILED_VALIDATION",
        "rules": [], "executed_rule_ids": [],
        "registered_rule_ids": list(RULE_REGISTRY), "rule_count": len(RULE_REGISTRY),
        "admission_status": "REJECTED", "malformed_record": True,
        "malformed_reason": reason_code,
        "rejection_reason": {"code": reason_code, "detail": str(detail)},
        "validation_errors": [{"path": path, "code": reason_code,
                               "actual_type": actual_type, "detail": str(detail),
                               "error_type": error_type}],
        "record_hash": meta.get("record_hash"),
        "input_record_sha256": meta.get("input_record_sha256", meta.get("record_hash")),
        "record_hash_algorithm": meta.get("record_hash_algorithm", "SHA256"),
        "record_hash_basis": meta.get("record_hash_basis", "CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1"),
        "raw_record_snapshot": snapshot,
        "raw_record_snapshot_complete": bool(meta.get("raw_record_snapshot_complete", False)),
        "raw_record_preserved": bool(meta.get("raw_record_preserved", snapshot is not None)),
        "hash_computed_before_normalization": bool(meta.get("hash_computed_before_normalization", True)),
        "evidence_contract_status": "UNTESTABLE",
        "authorization_status": "BLOCKED_PENDING_AUTHENTICATED_EVIDENCE",
        "authorization_blockers": ["CH9_EVIDENCE_INPUT_NOT_VERIFIED"],
        "final_lock_permitted": False, "certification_authority": "NONE",
        "structural_mutation_allowed": False,
        "hard_blockers": [reason_code],
    }


def evaluate_candidates(candidates: Sequence[Mapping[str, Any]], *,
                        input_metadata: Sequence[Mapping[str, Any]] | None = None,
                        collection_sources: Sequence[Mapping[str, Any]] | None = None,
                        present_source_fields: Sequence[str] | None = None,
                        workflow_contexts: Sequence[Mapping[str, Any] | None] | None = None,
                        _pipeline_token: Any = None) -> dict:
    """Evaluate every input in order; never filter, deduplicate or silently omit.

    A malformed root, malformed observation section, or candidate-local
    evaluation exception produces a retained rejection row. Processing then
    continues with the next input. Optional input_metadata is intended for the
    full-stack adapter, which fingerprints the original caller record before
    stripping caller-supplied CH9 evidence-contract fields.
    """
    if isinstance(candidates, Mapping):
        inputs = [candidates]
    elif isinstance(candidates, (list, tuple)):
        inputs = list(candidates)
    else:
        inputs = [candidates]

    supplied_meta = list(input_metadata) if isinstance(input_metadata, (list, tuple)) else []
    results = []
    for index, item in enumerate(inputs):
        supplied = supplied_meta[index] if index < len(supplied_meta) and isinstance(supplied_meta[index], Mapping) else None
        # Recompute from the exact value received by this evaluator unless the
        # internal full-stack bridge provides the pre-mutation raw-record receipt.
        if supplied is None:
            meta = input_record_metadata(item, input_index=index)
        else:
            meta = dict(supplied)
            meta.setdefault("input_index", index)
            meta.setdefault("source_item_index", index)
            meta.setdefault("record_hash_algorithm", "SHA256")
            meta.setdefault("record_hash_basis", "CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1")
            meta.setdefault("raw_record_preserved", "raw_record_snapshot" in meta)
            meta.setdefault("raw_record_snapshot_complete", False)
            meta.setdefault("hash_computed_before_normalization", True)
            if not isinstance(meta.get("record_hash"), str) or len(meta["record_hash"]) != 64:
                meta = input_record_metadata(item, input_index=index,
                    input_source_field=meta.get("input_source_field"),
                    source_item_index=meta.get("source_item_index", index))

        if not isinstance(item, Mapping):
            row = _ch9_rejected_candidate(meta, candidate_id=None,
                reason_code="CH9_CANDIDATE_NOT_A_MAPPING",
                detail=f"Expected candidate mapping; received {type(item).__name__}.",
                actual_type=type(item).__name__, path="$", error_type="SCHEMA_VALIDATION")
            results.append(row)
            continue

        try:
            # Validate explicit aliases and nested section containers before the
            # rule evaluator can coerce them or fail deep inside a rule path.
            _select_observation_payload(item)
            observation_map, _, _ = _select_observation_payload(item)
            for section_name in (
                "trendline_touchpoints", "time_rule", "independent_rule",
                "simultaneous_occurrence", "exception_aspect1", "exception_aspect2",
                "structure_integrity", "locking_workflow", "progress_label_flexibility",
            ):
                _mapping_section(observation_map, section_name)
            if "candidate_id" in item and item["candidate_id"] is not None and not isinstance(item["candidate_id"], str):
                raise TypeError(f"CH9_INPUT_SCHEMA:candidate_id:EXPECTED_STRING_OR_NULL:ACTUAL_{type(item['candidate_id']).__name__}")
            if "timeframe" in item and item["timeframe"] is not None and not isinstance(item["timeframe"], str):
                raise TypeError(f"CH9_INPUT_SCHEMA:timeframe:EXPECTED_STRING_OR_NULL:ACTUAL_{type(item['timeframe']).__name__}")
            _wf_context = workflow_contexts[index] if isinstance(workflow_contexts, (list, tuple)) and index < len(workflow_contexts) else None
            if _pipeline_token is _PIPELINE_WORKFLOW_TOKEN and isinstance(_wf_context, Mapping):
                row = evaluate_candidate(item, _workflow_context=_wf_context, _pipeline_token=_pipeline_token)
            else:
                row = evaluate_candidate(item)
            if not isinstance(row, Mapping):
                raise TypeError("CH9_CANDIDATE_EVALUATOR_RETURNED_NON_MAPPING")
            row = dict(row)
            row.update({
                "input_index": meta.get("input_index", index),
                "input_source_field": meta.get("input_source_field"),
                "source_item_index": meta.get("source_item_index", index),
                "record_hash": meta.get("record_hash"),
                "input_record_sha256": meta.get("input_record_sha256", meta.get("record_hash")),
                "record_hash_algorithm": meta.get("record_hash_algorithm", "SHA256"),
                "record_hash_basis": meta.get("record_hash_basis", "CANONICAL_JSON_SAFE_SNAPSHOT_UTF8_V1"),
                "raw_record_snapshot": meta.get("raw_record_snapshot"),
                "raw_record_preserved": bool(meta.get("raw_record_preserved", True)),
                "raw_record_snapshot_complete": bool(meta.get("raw_record_snapshot_complete", False)),
                "hash_computed_before_normalization": bool(meta.get("hash_computed_before_normalization", True)),
                "admission_status": "ACCEPTED", "malformed_record": False,
                "rejection_reason": None, "validation_errors": [],
            })
            results.append(row)
        except Exception as exc:
            raw_candidate_id = item.get("candidate_id") if isinstance(item.get("candidate_id"), str) else None
            message = f"{type(exc).__name__}: {exc}"
            reason_code = "CH9_CANDIDATE_SCHEMA_INVALID" if isinstance(exc, (TypeError, ValueError, KeyError)) else "CH9_CANDIDATE_EVALUATION_EXCEPTION"
            row = _ch9_rejected_candidate(meta, candidate_id=raw_candidate_id,
                reason_code=reason_code, detail=message,
                actual_type=type(exc).__name__, path="$", error_type=type(exc).__name__)
            results.append(row)

    diagnostics = [str((x["diagnostic_status"] if "diagnostic_status" in x else x.get("status", "UNKNOWN")) or "NOT_EVALUATED").upper() for x in results]
    if not results:
        diagnostic_status = "NO_STRUCTURED_CANDIDATES"
    elif "FAILED_VALIDATION" in diagnostics:
        diagnostic_status = "FAILED_VALIDATION"
    elif "FAIL" in diagnostics:
        diagnostic_status = "FAIL"
    elif "BLOCKED" in diagnostics:
        diagnostic_status = "BLOCKED"
    elif "UNTESTABLE" in diagnostics:
        diagnostic_status = "UNTESTABLE"
    elif "PENDING" in diagnostics:
        diagnostic_status = "PENDING"
    elif all(x == "NOT_APPLICABLE" for x in diagnostics):
        diagnostic_status = "NOT_APPLICABLE"
    elif all(x in {"PASS", "NOT_APPLICABLE"} for x in diagnostics):
        diagnostic_status = "PASS"
    else:
        diagnostic_status = "UNTESTABLE"

    accepted = sum(x.get("admission_status") == "ACCEPTED" for x in results)
    rejected = sum(x.get("admission_status") == "REJECTED" for x in results)
    contract_states = [str(x.get("evidence_contract_status") or "UNTESTABLE") for x in results]
    contract_status = "EVIDENCE_VERIFIED" if results and all(x == "EVIDENCE_VERIFIED" for x in contract_states) else (
        "FAILED_VALIDATION" if "FAILED_VALIDATION" in contract_states else "UNTESTABLE")
    input_count = len(inputs)
    accounted_indices = [x.get("input_index") for x in results]
    unaccounted = [i for i in range(input_count) if i not in accounted_indices]
    accounting_ok = (len(results) == input_count and accepted + rejected == input_count
                     and accounted_indices == list(range(input_count)))
    rejected_records = [dict(row) for row in results if row.get("admission_status") == "REJECTED"]
    malformed_records = [dict(row) for row in results if row.get("malformed_record") is True]
    return {
        "engine": ENGINE, "status": diagnostic_status, "diagnostic_status": diagnostic_status,
        "candidate_count": input_count, "input_record_count": input_count,
        "preserved_record_count": len(results), "accepted_candidate_count": accepted,
        "rejected_candidate_count": rejected, "malformed_record_count": len(malformed_records),
        "candidate_accounting_invariant": accounting_ok,
        "candidate_accounting_status": "PASS" if accounting_ok else "FAIL",
        "unaccounted_input_indices": unaccounted,
        "all_input_records_preserved": (accounting_ok and all(x.get("raw_record_preserved") for x in results)),
        "candidate_input_indices": accounted_indices,
        "input_order_preserved": accounted_indices == list(range(input_count)),
        "candidate_input_ledger": [{
            "input_index": x.get("input_index"), "input_source_field": x.get("input_source_field"),
            "source_item_index": x.get("source_item_index"), "candidate_id": x.get("candidate_id"),
            "record_hash": x.get("record_hash"), "record_hash_basis": x.get("record_hash_basis"),
            "admission_status": x.get("admission_status"), "rejection_reason": x.get("rejection_reason"),
        } for x in results],
        "rejected_records": rejected_records, "malformed_records": malformed_records,
        "candidate_collection_sources": [dict(x) for x in collection_sources or [] if isinstance(x, Mapping)],
        "present_input_source_fields": list(present_source_fields or []),
        "candidates": results,
        "candidate_diagnostic_status_counts": {state: diagnostics.count(state) for state in ("PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED", "FAILED_VALIDATION")},
        "actual_aj_workflow_candidate_count": sum(1 for x in results if isinstance(x.get("locking_workflow_execution"), Mapping)),
        "actual_aj_workflow_status_counts": {state: sum(1 for x in results if (x.get("locking_workflow_execution") or {}).get("status") == state) for state in ("PASS", "PENDING", "UNTESTABLE", "NOT_APPLICABLE", "FAIL", "BLOCKED")},
        "rule_status_counts": {state: sum((x.get("rule_status_counts") or {}).get(state, 0) for x in results) for state in RULE_STATUSES},
        "rule_class_summary": {cls: {"row_count": sum((x.get("rule_class_summary") or {}).get(cls, {}).get("row_count", 0) for x in results), "status_counts": {state: sum((x.get("rule_class_summary") or {}).get(cls, {}).get("status_counts", {}).get(state, 0) for x in results) for state in RULE_STATUSES}, "gate_effect": "GATING_WHEN_APPLICABLE" if cls in GATING_RULE_CLASSES else "NON_GATING_CONTEXT_ONLY"} for cls in RULE_CLASSES},
        "hard_blockers": sorted({rid for row in results for rid in row.get("hard_blockers", [])}),
        "conditional_rule_failures": sorted({rid for row in results for rid in row.get("conditional_rule_failures", [])}),
        "blocked_rules": sorted({rid for row in results for rid in row.get("blocked_rules", [])}),
        "certification_holds": sorted({rid for row in results for rid in row.get("certification_holds", [])}),
        "rule_count": len(RULE_REGISTRY), "registered_rule_ids": list(RULE_REGISTRY),
        "evidence_contract_status": contract_status,
        "evidence_contract_status_counts": {state: contract_states.count(state) for state in sorted(set(contract_states))},
        "authorization_status": "BLOCKED_NO_CH9_FINAL_LOCK_GRANT_AUTHORITY" if contract_status == "EVIDENCE_VERIFIED" else ("BLOCKED_EVIDENCE_VALIDATION_FAILED" if contract_status == "FAILED_VALIDATION" else "BLOCKED_PENDING_AUTHENTICATED_EVIDENCE"),
        "authorization_blockers": ["CH9_HAS_NO_FINAL_LOCK_GRANT_AUTHORITY"] if contract_status == "EVIDENCE_VERIFIED" else (["CH9_EVIDENCE_VALIDATION_FAILED"] if contract_status == "FAILED_VALIDATION" else ["CH9_EVIDENCE_INPUT_NOT_VERIFIED"]),
        "final_lock_permitted": False, "certification_authority": "NONE",
        "final_lock_authority": "NONE", "final_lock_grant_authority": False,
        "final_lock_veto_authority": False, "structural_mutation_allowed": False,
        "source": SOURCE,
    }

