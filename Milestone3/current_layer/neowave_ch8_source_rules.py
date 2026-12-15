"""Source-specific Chapter 8 structural rules.

Evidence-only. The module consumes an ordered, OHLC/pivot-bound structure tree;
it never accepts caller-supplied pass Booleans or summary ratios as measurements.
The upstream provider/CH3-CH7 authentication bridge is intentionally not claimed
here. Outputs remain diagnostic and Chapter 8 authorization remains contained.

Source: Mastering Elliott Wave, Chapter 8, physical PDF pages 287-334;
primary clauses: 293, 302-303, 308-311, 313-318, 331-332.
"""
from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import json
import math
from typing import Any, Mapping

ENGINE = "CH8-SOURCE-TOPOLOGY-1.0"
SCHEMA = "CH8-SOURCE-STRUCTURE-1.0"
SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"


SOURCE_PHYSICAL_PDF_PAGES = {
    "CH8-CW-STD-01": [289, 290],
    "CH8-CW-NS-01": [291],
    "CH8-CW-RETRACE-01": [291],
    "CH8-NS-COND1": [292],
    "CH8-NS-COND2": [292, 293],
    "CH8-TABLE-A-STRUCTURE": [293],
    "CH8-TABLE-B-X-CONSTRUCTION": [302, 303],
    "CH8-TABLE-LARGE-X": [303],
    "CH8-SMALL-X": [293],
    "CH8-LARGE-X": [303],
    "CH8-X-TIME-PREFERENCE": [303],
    "CH8-MW-IMP-01": [308, 309],
    "CH8-MW-COR-01": [310, 311],
    "CH8-MW-COR-B-PROBABILITY": [311],
    "CH8-CMW-01": [313],
    "CH8-MACRO-IMP-01": [314],
    "CH8-MACRO-COR-01": [314],
    "CH8-MACRO-COR-SINGLE-MW-C-PREFERENCE": [314],
    "CH8-MACRO-TRIPLEXITY-CONTEXT": [314],
    "CH8-ALT-INTRICACY": [315, 316],
    "CH8-ALT-CONSTRUCTION": [316, 317, 318],
    "CH8-ALT-ANY-DIMENSION": [315, 316, 317, 318],
    "CH8-MOMENTUM-LOSS": [331, 332],
    "CH8-TERMINATION-CONDITION": [331, 332],
    "CH8-TERMINATION-NOT-EXTREME": [331, 332],
    "CH8-START-POINT": [327, 328, 329, 330, 331, 332],
    "CH8-5TH-FAILURE-START": [331],
    "CH8-EXT-SUB-INDEPENDENT": [319, 320, 321],
    "CH8-EXT-WAVE-ID": [319, 320, 321, 322, 323, 324, 325, 326],
    "CH8-EXT-W1": [322, 323, 324, 325, 326],
    "CH8-EXT-W3": [322, 323, 324, 325, 326],
    "CH8-EXT-W5": [322, 323, 324, 325, 326],
    "CH8-HIGHER-DEGREE": [322, 323, 324, 325, 326],
    "CH8-DIAGRAM-REVIEW": [303, 304, 305, 306, 307],
}


# Chapter-relative page numbers are admitted only from direct internal source citations.
# There is deliberately no arithmetic PHYSICAL_PDF_PAGE -> CHAPTER_PAGE transform.
SOURCE_CHAPTER_PAGE_CROSS_REFERENCES = {
    "8-1": {"target_physical_pdf_pages": [290], "occurrence_physical_pdf_pages": [291], "status": "DIRECT_INTERNAL_CROSS_REFERENCE_CONFIRMED"},
    "8-4": {"target_physical_pdf_pages": [294], "occurrence_physical_pdf_pages": [290], "status": "DIRECT_INTERNAL_CROSS_REFERENCE_CONFIRMED"},
    "8-11": {"target_physical_pdf_pages": [302, 303], "occurrence_physical_pdf_pages": [292, 293], "status": "DIRECT_INTERNAL_CROSS_REFERENCE_CONFIRMED"},
    "8-15": {"target_physical_pdf_pages": [], "candidate_physical_pdf_pages": [304, 305, 306, 307], "occurrence_physical_pdf_pages": [303], "status": "UNRESOLVED_TARGET_NOT_SILENTLY_INFERRED"},
    "8-21": {"target_physical_pdf_pages": [319], "occurrence_physical_pdf_pages": [308], "status": "DIRECT_INTERNAL_CROSS_REFERENCE_CONFIRMED"},
    "8-27": {"target_physical_pdf_pages": [], "occurrence_physical_pdf_pages": [331], "status": "CONFLICT_DETECTED_FIGURE_ID_MISMATCH", "cited_figure": "8-21b", "observed_figure": "8-24b"},
}

RULE_CHAPTER_PAGE_REFERENCES = {
    "CH8-CW-STD-01": ["8-1"],
    "CH8-TABLE-B-X-CONSTRUCTION": ["8-11"],
    "CH8-TABLE-LARGE-X": ["8-11"],
    "CH8-LARGE-X": ["8-11"],
    "CH8-START-POINT": ["8-27"],
    "CH8-EXT-SUB-INDEPENDENT": ["8-21"],
    "CH8-DIAGRAM-REVIEW": ["8-15"],
}

RULE_IDS = (
    "CH8-CW-STD-01", "CH8-CW-NS-01", "CH8-CW-RETRACE-01",
    "CH8-NS-COND1", "CH8-NS-COND2", "CH8-TABLE-A-STRUCTURE",
    "CH8-TABLE-B-X-CONSTRUCTION", "CH8-TABLE-LARGE-X",
    "CH8-SMALL-X", "CH8-LARGE-X", "CH8-X-TIME-PREFERENCE",
    "CH8-MW-IMP-01", "CH8-MW-COR-01", "CH8-MW-COR-B-PROBABILITY",
    "CH8-CMW-01", "CH8-MACRO-IMP-01", "CH8-MACRO-COR-01",
    "CH8-MACRO-COR-SINGLE-MW-C-PREFERENCE", "CH8-MACRO-TRIPLEXITY-CONTEXT",
    "CH8-ALT-INTRICACY", "CH8-ALT-CONSTRUCTION", "CH8-ALT-ANY-DIMENSION",
    "CH8-MOMENTUM-LOSS", "CH8-TERMINATION-CONDITION",
    "CH8-TERMINATION-NOT-EXTREME", "CH8-START-POINT",
    "CH8-5TH-FAILURE-START", "CH8-EXT-SUB-INDEPENDENT",
    "CH8-EXT-WAVE-ID", "CH8-EXT-W1", "CH8-EXT-W3", "CH8-EXT-W5",
    "CH8-HIGHER-DEGREE", "CH8-DIAGRAM-REVIEW",
)

# Normative strength is explicit and independent from evidence availability.
# Only HARD_RULE, CONDITIONAL_HARD_RULE and HARD_DEFINITION may affect the
# hard-rule aggregate. Guidance outcomes are observational and non-blocking.
RULE_NORMATIVITY = {
    "CH8-CW-STD-01": {"class":"HARD_RULE", "source_modality":"DEFINITION / NO-SUBDIVIDED-:5 CONDITION", "source_basis":"A Complex Polywave cannot contain a subdivided :5 segment.", "effect":"BLOCKING_IF_VIOLATED_OR_UNTESTABLE"},
    "CH8-CW-NS-01": {"class":"HARD_RULE", "source_modality":"ONLY-POSSIBLE-IF", "source_basis":"A Non-Standard pattern requires two or more corrective Polywaves separated by a corrective phase.", "effect":"BLOCKING_IF_VIOLATED_OR_UNTESTABLE"},
    "CH8-CW-RETRACE-01": {"class":"CONDITIONAL_HARD_RULE", "source_modality":"IF-THEN-PROCEDURE", "source_basis":"When the specified retracement and following-correction trigger occurs, the Specifications procedure applies.", "effect":"BLOCKING_WHEN_TRIGGERED_AND_UNRESOLVED"},
    "CH8-NS-COND1": {"class":"PROBABILISTIC_GUIDANCE", "source_modality":"STRONGEST-SIGNAL / PROBABLY / USUALLY", "source_basis":"Condition 1 is described as the strongest X-wave signal; lower complexity is usual, not mandatory.", "effect":"NON_BLOCKING_SIGNAL_ONLY"},
    "CH8-NS-COND2": {"class":"PROBABILISTIC_GUIDANCE", "source_modality":"PROBABILITIES-VERY-HIGH / USUALLY", "source_basis":"Condition 2 describes a very-high-probability X-wave inference and usual complexity relationships.", "effect":"NON_BLOCKING_SIGNAL_ONLY"},
    "CH8-TABLE-A-STRUCTURE": {"class":"HARD_RULE", "source_modality":"SOURCE-LISTED-SEQUENCES", "source_basis":"Table A lists ordered Double and Triple correction sequences.", "effect":"BLOCKING_IF_NAMED_SEQUENCE_MISMATCHES"},
    "CH8-TABLE-B-X-CONSTRUCTION": {"class":"HARD_RULE", "source_modality":"SOURCE-LISTED-X-CONSTRUCTIONS", "source_basis":"Table B lists X-wave constructions and the conditional Category 2 fallback.", "effect":"BLOCKING_IF_PROHIBITED_CONSTRUCTION"},
    "CH8-TABLE-LARGE-X": {"class":"HARD_RULE", "source_modality":"SOURCE-LISTED-LARGE-X-SEQUENCES", "source_basis":"The source separately lists the Double/Triple Three formations for large X-waves.", "effect":"BLOCKING_IF_NAMED_LARGE_X_SEQUENCE_MISMATCHES"},
    "CH8-SMALL-X": {"class":"PROBABILISTIC_GUIDANCE", "source_modality":"CHANCES-MUCH-GREATER / OFTEN / LESS-THAN-61.8", "source_basis":"A small X-wave is often under 61.8%; the source describes a probability, not an absolute rule.", "effect":"NON_BLOCKING_SIZE_SIGNAL"},
    "CH8-LARGE-X": {"class":"CONDITIONAL_HARD_RULE", "source_modality":"WHEN-X-IS-LARGER / FORMATION-IS-CATEGORIZED", "source_basis":"When X exceeds the prior correction in price, the source routes it to the separate large-X list.", "effect":"BLOCKING_ONLY_WHEN_LARGE_X_IS_CLAIMED"},
    "CH8-X-TIME-PREFERENCE": {"class":"PREFERENCE", "source_modality":"ALMOST-ALWAYS", "source_basis":"X-waves are almost always the smallest corrective patterns time-wise.", "effect":"NON_BLOCKING_PREFERENCE"},
    "CH8-MW-IMP-01": {"class":"HARD_RULE", "source_modality":"CONDITIONS-REQUIRED / ONE-AND-ONLY-ONE / AT-LEAST-ONE", "source_basis":"Impulsive Multiwave requires exactly one subdivided thrust wave and at least one corrective Polywave.", "effect":"BLOCKING_IF_CONSTRUCTION_VIOLATED_OR_UNTESTABLE"},
    "CH8-MW-COR-01": {"class":"HARD_RULE", "source_modality":"MUST / IF-ONLY-ONE-THEN", "source_basis":"One or two :5 positions must subdivide; if only one does, it must be C of a Flat or Zigzag.", "effect":"BLOCKING_IF_CONSTRUCTION_VIOLATED_OR_UNTESTABLE"},
    "CH8-MW-COR-B-PROBABILITY": {"class":"PROBABILISTIC_GUIDANCE", "source_modality":"PROBABILITIES-STRONGLY-FAVOR", "source_basis":"A corrective B-wave Polywave is strongly favored but is not mandatory.", "effect":"NON_BLOCKING_PROBABILITY_SIGNAL"},
    "CH8-CMW-01": {"class":"CONDITIONAL_HARD_RULE", "source_modality":"IF-THRESHOLD-THEN-COMPLEX-PATTERN-FORMING", "source_basis":"A corrective Multiwave retraced at least 161.8% or less than 61.8% triggers Complex Multiwave procedures.", "effect":"BLOCKING_WHEN_COMPLEX_MULTIWAVE_IS_CLAIMED_AND_UNRESOLVED"},
    "CH8-MACRO-IMP-01": {"class":"HARD_RULE", "source_modality":"MINIMUM-CONSTRUCTION / AT-LEAST-ONE", "source_basis":"Impulsive Macrowave requires a Multiwave and a distinct :5 thrust Polywave.", "effect":"BLOCKING_IF_MINIMUM_CONSTRUCTION_VIOLATED_OR_UNTESTABLE"},
    "CH8-MACRO-COR-01": {"class":"HARD_RULE", "source_modality":"MINIMUM-CONSTRUCTION / AT-LEAST-ONE", "source_basis":"Corrective Macrowave requires a Multiwave and a separate Polywave.", "effect":"BLOCKING_IF_MINIMUM_CONSTRUCTION_VIOLATED_OR_UNTESTABLE"},
    "CH8-MACRO-COR-SINGLE-MW-C-PREFERENCE": {"class":"CONDITIONAL_GUIDANCE", "source_modality":"IF-ONLY-ONE-THEN-SHOULD", "source_basis":"If there is only one corrective Multiwave, the source says it should be wave C of a Zigzag or Flat.", "effect":"NON_BLOCKING_POSITION_GUIDANCE"},
    "CH8-MACRO-TRIPLEXITY-CONTEXT": {"class":"OBSERVATIONAL_GUIDANCE", "source_modality":"USUALLY / RARE-OCCASIONS / FROM-OBSERVATION-APPEARS", "source_basis":"Triplexity is rare; W5-extension and C-most-complex contexts are described as observational possibilities.", "effect":"NON_BLOCKING_OBSERVATION_ONLY"},
    "CH8-ALT-INTRICACY": {"class":"PREFERENCE", "source_modality":"ALWAYS-PREFERABLE / WHERE-POSSIBLE", "source_basis":"One adjacent wave subdividing and the other not is always preferable where possible.", "effect":"NON_BLOCKING_PREFERENCE"},
    "CH8-ALT-CONSTRUCTION": {"class":"EXPECTATION", "source_modality":"EXPECT / SHOULD", "source_basis":"The source gives expected construction alternation examples, not standalone deterministic invalidation tests.", "effect":"NON_BLOCKING_EXPECTATION"},
    "CH8-ALT-ANY-DIMENSION": {"class":"HARD_RULE", "source_modality":"MUST-BE-PRESENT-AT-LEAST-ONE-DIMENSION", "source_basis":"The referenced Rule of Alternation requires at least one distinction among the listed dimensions.", "effect":"BLOCKING_IF_MEASURED_PAIR_HAS_NO_ALTERNATION"},
    "CH8-MOMENTUM-LOSS": {"class":"PROBABILISTIC_GUIDANCE", "source_modality":"GENERALLY-MANIFESTS", "source_basis":"Loss of momentum generally manifests in one of four listed forms; these are diagnostic cases, not mandatory pattern requirements.", "effect":"NON_BLOCKING_DIAGNOSTIC"},
    "CH8-TERMINATION-CONDITION": {"class":"CONDITIONAL_HARD_RULE", "source_modality":"THREE-OF-FOUR-ALWAYS / TERMINAL-CASE-IF", "source_basis":"Three listed cases always imply a non-extreme termination; the Terminal case is conditional on subdivided W5 and a nested a/b/c case.", "effect":"BLOCKING_WHEN_SOURCE_CONDITION_IS_ESTABLISHED"},
    "CH8-TERMINATION-NOT-EXTREME": {"class":"CONDITIONAL_HARD_RULE", "source_modality":"ALWAYS-CREATE / IF-THEN", "source_basis":"When the source conditions apply, the pattern termination is after the chart extreme.", "effect":"BLOCKING_IF_CONDITIONAL_IMPLICATION_IS_VIOLATED"},
    "CH8-START-POINT": {"class":"PROBABILISTIC_GUIDANCE", "source_modality":"MOST / OFTEN / ALWAYS-BE-ON-LOOKOUT", "source_basis":"Most large patterns do not finish at the chart extreme; the source advises watching for later spikes, troughs or consolidation.", "effect":"NON_BLOCKING_COUNT_ORIGIN_GUIDANCE"},
    "CH8-5TH-FAILURE-START": {"class":"DERIVED_DIAGNOSTIC", "source_modality":"NO-EXPLICIT-START-PRICE-MANDATE-IN-CH8", "source_basis":"Chapter 8 names W5 failure as a momentum-loss case but does not mandate a count origin beyond the failure price.", "effect":"NON_BLOCKING_DERIVED_DIAGNOSTIC"},
    "CH8-EXT-SUB-INDEPENDENT": {"class":"METHODOLOGICAL_CONSTRAINT", "source_modality":"SHOULD-BE-APPLIED-SEPARATELY / NOT-AUTOMATIC", "source_basis":"Extension and subdivision are separate phenomena and must not be inferred from one another.", "effect":"ENGINE_METHOD_INVARIANT_NOT_PATTERN_GATE"},
    "CH8-EXT-WAVE-ID": {"class":"HARD_DEFINITION", "source_modality":"DEFINITION-OF-EXTENSION", "source_basis":"Extension describes the longest trending wave among W1, W3 and W5.", "effect":"BLOCKING_IF_EXTENSION_IDENTITY_CANNOT_BE_ESTABLISHED"},
    "CH8-EXT-W1": {"class":"ILLUSTRATIVE_GUIDANCE", "source_modality":"FIGURE-SPECIFIC-RELATIONSHIP", "source_basis":"The W1 extension relationships are illustrated as a variation, not a standalone universal pass/fail rule.", "effect":"NON_BLOCKING_VARIANT_CONTEXT"},
    "CH8-EXT-W3": {"class":"ILLUSTRATIVE_GUIDANCE", "source_modality":"FIGURE-SPECIFIC-RELATIONSHIP", "source_basis":"The W3 extension relationships are illustrated as a variation, not a standalone universal pass/fail rule.", "effect":"NON_BLOCKING_VARIANT_CONTEXT"},
    "CH8-EXT-W5": {"class":"ILLUSTRATIVE_GUIDANCE", "source_modality":"FIGURE-SPECIFIC-RELATIONSHIP", "source_basis":"The W5 extension relationships are illustrated as a variation, not a standalone universal pass/fail rule.", "effect":"NON_BLOCKING_VARIANT_CONTEXT"},
    "CH8-HIGHER-DEGREE": {"class":"ANALYTIC_DEPENDENCY", "source_modality":"DEGREE-RELATIONSHIP-CONTEXT", "source_basis":"Higher-Degree interpretation consumes the Chapter 7 Degree hierarchy and is not a caller-asserted pass condition.", "effect":"NON_BLOCKING_UPSTREAM_DEPENDENCY"},
    "CH8-DIAGRAM-REVIEW": {"class":"PROCEDURAL_GUIDANCE", "source_modality":"REVIEW / EXAMINE", "source_basis":"The source directs analysts to review Logic Rules and realistic diagrams after selecting a Non-Standard variation.", "effect":"NON_BLOCKING_REVIEW_DEPENDENCY"},
}

HARD_RULE_CLASSES = {"HARD_RULE", "CONDITIONAL_HARD_RULE", "HARD_DEFINITION"}

def _normative_status(rule_class: str, status: str) -> str:
    if rule_class in HARD_RULE_CLASSES:
        return status
    if status in ("UNTESTABLE", "PENDING", "NOT_APPLICABLE", "FAILED_VALIDATION"):
        return status
    observed = {"PASS", "CONTEXTUAL", "OBSERVED", "SIGNAL_OBSERVED"}
    contrary = {"FAIL", "CONTEXTUAL_CONFLICT", "NOT_OBSERVED"}
    if rule_class == "PROBABILISTIC_GUIDANCE":
        return "SIGNAL_OBSERVED" if status in observed else "SIGNAL_NOT_OBSERVED" if status in contrary else status
    if rule_class == "PREFERENCE":
        return "PREFERENCE_OBSERVED" if status in observed else "PREFERENCE_NOT_OBSERVED" if status in contrary else status
    if rule_class in ("EXPECTATION", "CONDITIONAL_GUIDANCE"):
        return "EXPECTATION_OBSERVED" if status in observed else "EXPECTATION_NOT_OBSERVED" if status in contrary else status
    if rule_class == "OBSERVATIONAL_GUIDANCE":
        return "OBSERVATION_RECORDED" if status in observed else "OBSERVATION_NOT_RECORDED" if status in contrary else status
    if rule_class == "DERIVED_DIAGNOSTIC":
        return "DIAGNOSTIC_OBSERVED" if status in observed else "DIAGNOSTIC_NOT_OBSERVED" if status in contrary else status
    if rule_class in ("ILLUSTRATIVE_GUIDANCE", "ANALYTIC_DEPENDENCY", "PROCEDURAL_GUIDANCE", "METHODOLOGICAL_CONSTRAINT"):
        return "CONTEXTUAL_CONFLICT" if status in contrary else "CONTEXTUAL" if status in observed else status
    return status

# Table A: ordered corrective phase, X-wave, corrective phase, ...
# Table A explicitly says the X-wave's construction does not affect the name.
TABLE_A = {
    ("ZIGZAG", "X", "ZIGZAG"): "DOUBLE_ZIGZAG",
    ("ZIGZAG", "X", "CONTRACTING_TRIANGLE"): "DOUBLE_COMBINATION",
    ("ZIGZAG", "X", "CONTRACTING_NON_LIMITING_TRIANGLE"): "DOUBLE_COMBINATION",
    ("ZIGZAG", "X", "FLAT"): "DOUBLE_COMBINATION",
    ("FLAT", "X", "FLAT"): "DOUBLE_FLAT",
    ("FLAT", "X", "CONTRACTING_TRIANGLE"): "DOUBLE_COMBINATION",
    ("FLAT", "X", "CONTRACTING_NON_LIMITING_TRIANGLE"): "DOUBLE_COMBINATION",
    ("ZIGZAG", "X", "ZIGZAG", "X", "ZIGZAG"): "TRIPLE_ZIGZAG",
    ("ZIGZAG", "X", "ZIGZAG", "X", "CONTRACTING_TRIANGLE"): "TRIPLE_COMBINATION",
    ("ZIGZAG", "X", "ZIGZAG", "X", "CONTRACTING_NON_LIMITING_TRIANGLE"): "TRIPLE_COMBINATION",
    ("ZIGZAG", "X", "FLAT", "X", "CONTRACTING_TRIANGLE"): "TRIPLE_COMBINATION",
    ("ZIGZAG", "X", "FLAT", "X", "CONTRACTING_NON_LIMITING_TRIANGLE"): "TRIPLE_COMBINATION",
}

# Large-X formations are listed separately immediately after Table B.
TABLE_LARGE_X = {
    ("FLAT", "X", "CONTRACTING_TRIANGLE"): "DOUBLE_THREE_COMBINATION",
    ("FLAT", "X", "CONTRACTING_NON_LIMITING_TRIANGLE"): "DOUBLE_THREE_COMBINATION",
    ("FLAT", "X", "FLAT"): "DOUBLE_THREE",
    ("FLAT", "X", "FLAT", "X", "CONTRACTING_TRIANGLE"): "TRIPLE_THREE_COMBINATION",
    ("FLAT", "X", "FLAT", "X", "CONTRACTING_NON_LIMITING_TRIANGLE"): "TRIPLE_THREE_COMBINATION",
    ("FLAT", "X", "FLAT", "X", "FLAT"): "TRIPLE_THREE",
}


def _digest(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                     allow_nan=False, default=str).encode("utf-8")
    return sha256(raw).hexdigest()


def _row(rule_id: str, status: str, evidence: Mapping[str, Any] | None = None,
         *, severity: str = "HARD", page: str = "8-1..8-48", note: str | None = None) -> dict:
    physical_pages = SOURCE_PHYSICAL_PDF_PAGES.get(rule_id, [])
    cited_chapter_pages = list(RULE_CHAPTER_PAGE_REFERENCES.get(rule_id, []))
    chapter_reference = ";".join(cited_chapter_pages) if cited_chapter_pages else "UNRESOLVED_NO_DIRECT_INTERNAL_CROSS_REFERENCE"
    crossref_records = [SOURCE_CHAPTER_PAGE_CROSS_REFERENCES[x] for x in cited_chapter_pages]
    confirmed_chapter_pages = [page for page, record in zip(cited_chapter_pages, crossref_records)
                               if record.get("status") == "DIRECT_INTERNAL_CROSS_REFERENCE_CONFIRMED" and record.get("target_physical_pdf_pages")]
    mapped_targets = sorted({p for record in crossref_records for p in record.get("target_physical_pdf_pages", [])})
    mapping_statuses = sorted({record["status"] for record in crossref_records})
    chapter_mapping_status = (mapping_statuses[0] if len(mapping_statuses) == 1 else "MULTIPLE_CROSS_REFERENCE_STATUSES") if mapping_statuses else "UNRESOLVED_NO_DIRECT_INTERNAL_CROSS_REFERENCE"
    reference_occurrences = sorted({p for record in crossref_records for p in record.get("occurrence_physical_pdf_pages", [])})
    semantics = RULE_NORMATIVITY.get(rule_id, {
        "class": "UNCLASSIFIED_SOURCE_RULE", "source_modality": "UNCLASSIFIED",
        "source_basis": "No normative classification is registered; this record is non-blocking until source attestation.",
        "effect": "NON_BLOCKING_UNCLASSIFIED"})
    rule_class = semantics["class"]
    normalized_status = _normative_status(rule_class, status)
    effective_severity = "HARD" if rule_class in HARD_RULE_CLASSES else "CONTEXTUAL"
    row = {
        "rule_id": rule_id, "status": normalized_status, "severity": effective_severity,
        "rule_class": rule_class, "normative_strength": rule_class,
        "source_modality": semantics["source_modality"], "source_basis": semantics["source_basis"],
        "authorization_effect": semantics["effect"],
        "original_evaluator_status": status if normalized_status != status else None,
        "evidence": dict(evidence or {}),
        "source": {"authority": "MASTER_BIBLE_CHAPTER_8", "source_pdf_sha256": SOURCE_SHA256,
                   "chapter_relative_reference": chapter_reference,
                   "cited_chapter_relative_references": cited_chapter_pages,
                   "chapter_relative_pages": confirmed_chapter_pages,
                   "chapter_relative_mapping_status": chapter_mapping_status,
                   "chapter_relative_reference_occurrence_physical_pdf_pages": reference_occurrences,
                   "chapter_relative_cross_reference_evidence": crossref_records,
                   "chapter_relative_mapped_target_physical_pdf_pages": mapped_targets,
                   "physical_pdf_pages": physical_pages, "pdf_footer_pages": [x - 12 for x in physical_pages],
                   "coordinate_basis": "PHYSICAL_PDF_PAGE_AUTHORITATIVE; CHAPTER_RELATIVE_PAGE_ONLY_FROM_DIRECT_INTERNAL_CROSS_REFERENCE; NO_LINEAR_PHYSICAL_OFFSET; FOOTER_READ_FROM_PINNED_PDF_AND_VALIDATED"},
    }
    if note: row["note"] = note
    return row


def _all_untestable(reason: str, evidence: Mapping[str, Any] | None = None) -> list[dict]:
    out = []
    for rid in RULE_IDS:
        out.append(_row(rid, "UNTESTABLE", {"reason": reason, **dict(evidence or {})}))
    return out


def _parse_dt(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None
    return dt if dt.tzinfo is not None else None


class Tree:
    def __init__(self, envelope: Mapping[str, Any]):
        self.envelope = envelope
        self.errors: list[str] = []
        self.bars: dict[int, dict] = {}
        self.pivots: dict[str, dict] = {}
        self.nodes: dict[str, dict] = {}
        self.root_id = envelope.get("root_node_id")
        self._descendant_cache: dict[str, list[str]] = {}
        self._load()

    def _load(self) -> None:
        e = self.envelope
        if e.get("schema") != SCHEMA:
            self.errors.append("SCHEMA_VERSION_MISMATCH")
        bars = e.get("ohlc_bars")
        pivots = e.get("pivots")
        nodes = e.get("nodes")
        if not isinstance(bars, list) or not bars:
            self.errors.append("OHLC_BARS_MISSING_OR_EMPTY")
            bars = []
        if not isinstance(pivots, list) or not pivots:
            self.errors.append("PIVOTS_MISSING_OR_EMPTY")
            pivots = []
        if not isinstance(nodes, list) or not nodes:
            self.errors.append("NODES_MISSING_OR_EMPTY")
            nodes = []
        for i, b in enumerate(bars):
            if not isinstance(b, Mapping):
                self.errors.append(f"BAR_{i}_NOT_OBJECT"); continue
            idx = b.get("bar_index")
            if isinstance(idx, bool) or not isinstance(idx, int):
                self.errors.append(f"BAR_{i}_INDEX_INVALID"); continue
            if idx in self.bars:
                self.errors.append(f"DUPLICATE_BAR_INDEX_{idx}"); continue
            dt = _parse_dt(b.get("timestamp"))
            vals = [b.get(k) for k in ("open", "high", "low", "close")]
            if dt is None or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) for v in vals):
                self.errors.append(f"BAR_{idx}_OHLC_OR_TIMESTAMP_INVALID"); continue
            op, hi, lo, cl = map(float, vals)
            if lo > min(op, cl) or hi < max(op, cl) or lo > hi:
                self.errors.append(f"BAR_{idx}_OHLC_ENVELOPE_INVALID"); continue
            self.bars[idx] = {**dict(b), "_dt": dt, "_o": op, "_h": hi, "_l": lo, "_c": cl}
        if self.bars:
            ordered = sorted(self.bars)
            if ordered != list(range(ordered[0], ordered[-1] + 1)):
                self.errors.append("OHLC_BAR_INDEX_GAP")
            times = [self.bars[i]["_dt"] for i in ordered]
            if any(b <= a for a, b in zip(times, times[1:])):
                self.errors.append("OHLC_TIMESTAMP_NOT_STRICTLY_INCREASING")
        for i, p in enumerate(pivots):
            if not isinstance(p, Mapping):
                self.errors.append(f"PIVOT_{i}_NOT_OBJECT"); continue
            pid, idx, price, kind = p.get("pivot_id"), p.get("bar_index"), p.get("price"), p.get("kind")
            if not isinstance(pid, str) or not pid:
                self.errors.append(f"PIVOT_{i}_ID_INVALID"); continue
            if pid in self.pivots:
                self.errors.append(f"DUPLICATE_PIVOT_ID_{pid}"); continue
            if isinstance(idx, bool) or not isinstance(idx, int) or idx not in self.bars:
                self.errors.append(f"PIVOT_{pid}_BAR_INDEX_INVALID"); continue
            if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(float(price)):
                self.errors.append(f"PIVOT_{pid}_PRICE_INVALID"); continue
            if kind not in ("HIGH", "LOW"):
                self.errors.append(f"PIVOT_{pid}_KIND_INVALID"); continue
            bar = self.bars[idx]
            # Strict pivot-to-OHLC correspondence; nearby prices are not enough.
            if float(price) != (bar["_h"] if kind == "HIGH" else bar["_l"]):
                self.errors.append(f"PIVOT_{pid}_DOES_NOT_MATCH_OHLC_EXTREME")
            if _parse_dt(p.get("timestamp")) != bar["_dt"]:
                self.errors.append(f"PIVOT_{pid}_TIMESTAMP_MISMATCH")
            self.pivots[pid] = {**dict(p), "_price": float(price), "_idx": idx, "_dt": bar["_dt"]}
        for i, n in enumerate(nodes):
            if not isinstance(n, Mapping):
                self.errors.append(f"NODE_{i}_NOT_OBJECT"); continue
            nid = n.get("node_id")
            if not isinstance(nid, str) or not nid:
                self.errors.append(f"NODE_{i}_ID_INVALID"); continue
            if nid in self.nodes:
                self.errors.append(f"DUPLICATE_NODE_ID_{nid}"); continue
            if not isinstance(n.get("role"), str) or not isinstance(n.get("pattern"), str):
                self.errors.append(f"NODE_{nid}_ROLE_OR_PATTERN_INVALID"); continue
            if not isinstance(n.get("children", []), list) or any(not isinstance(x, str) for x in n.get("children", [])):
                self.errors.append(f"NODE_{nid}_CHILDREN_INVALID"); continue
            if n.get("start_pivot_id") not in self.pivots or n.get("end_pivot_id") not in self.pivots:
                self.errors.append(f"NODE_{nid}_PIVOT_REFERENCE_INVALID"); continue
            start = self.pivots[n["start_pivot_id"]]
            end = self.pivots[n["end_pivot_id"]]
            if start["_idx"] >= end["_idx"]:
                self.errors.append(f"NODE_{nid}_NONCHRONOLOGICAL_PIVOTS"); continue
            self.nodes[nid] = dict(n)
        if self.root_id not in self.nodes:
            self.errors.append("ROOT_NODE_NOT_FOUND")
            return
        self._validate_graph()
        cutoff = e.get("cutoff")
        cutoff_dt = _parse_dt(cutoff) if cutoff is not None else None
        if cutoff is not None and cutoff_dt is None:
            self.errors.append("CUTOFF_TIMESTAMP_INVALID")
        if cutoff_dt and self.bars and max(b["_dt"] for b in self.bars.values()) > cutoff_dt:
            self.errors.append("OHLC_AFTER_DECLARED_CUTOFF")
        # Content hashes are mandatory and recomputed. These are content identities,
        # not provider signatures or proof of authenticated source authority.
        actual_ohlc = _digest([{k: b[k] for k in ("bar_index", "timestamp", "open", "high", "low", "close")} for _, b in sorted(self.bars.items())])
        actual_pivots = _digest([{k: p[k] for k in ("pivot_id", "bar_index", "price", "kind", "timestamp")} for _, p in sorted(self.pivots.items())])
        supplied_ohlc = e.get("ohlc_sha256")
        supplied_pivots = e.get("pivot_ledger_sha256")
        if not isinstance(supplied_ohlc, str) or len(supplied_ohlc) != 64:
            self.errors.append("OHLC_CONTENT_HASH_MISSING_OR_INVALID")
        elif supplied_ohlc.lower() != actual_ohlc:
            self.errors.append("OHLC_CONTENT_HASH_MISMATCH")
        if not isinstance(supplied_pivots, str) or len(supplied_pivots) != 64:
            self.errors.append("PIVOT_LEDGER_HASH_MISSING_OR_INVALID")
        elif supplied_pivots.lower() != actual_pivots:
            self.errors.append("PIVOT_LEDGER_HASH_MISMATCH")
        self.ohlc_hash, self.pivot_hash = actual_ohlc, actual_pivots

    def _validate_graph(self) -> None:
        child_owner: dict[str, str] = {}
        for nid, n in self.nodes.items():
            children = n.get("children", [])
            if len(children) != len(set(children)):
                self.errors.append(f"NODE_{nid}_DUPLICATE_CHILD")
            for cid in children:
                if cid not in self.nodes:
                    self.errors.append(f"NODE_{nid}_MISSING_CHILD_{cid}"); continue
                if cid in child_owner:
                    self.errors.append(f"CHILD_{cid}_HAS_MULTIPLE_PARENTS")
                child_owner[cid] = nid
                if self.nodes[cid].get("parent_id") != nid:
                    self.errors.append(f"CHILD_{cid}_PARENT_LINK_MISMATCH")
            if children and all(cid in self.nodes for cid in children):
                c_nodes = [self.nodes[cid] for cid in children]
                c_nodes.sort(key=lambda x: self.pivots[x["start_pivot_id"]]["_idx"])
                if c_nodes[0]["start_pivot_id"] != n["start_pivot_id"] or c_nodes[-1]["end_pivot_id"] != n["end_pivot_id"]:
                    self.errors.append(f"NODE_{nid}_CHILD_BOUNDARIES_DO_NOT_MATCH_PARENT")
                for left, right in zip(c_nodes, c_nodes[1:]):
                    if left["end_pivot_id"] != right["start_pivot_id"]:
                        self.errors.append(f"NODE_{nid}_CHILD_PIVOTS_NOT_CONTIGUOUS")
                # Child list order is semantically meaningful and must already be chronological.
                ordered_ids = [x["node_id"] for x in c_nodes]
                if ordered_ids != children:
                    self.errors.append(f"NODE_{nid}_CHILD_ORDER_NOT_CHRONOLOGICAL")
        roots = [nid for nid, n in self.nodes.items() if n.get("parent_id") is None]
        if roots != [self.root_id]:
            self.errors.append("TREE_MUST_HAVE_EXACTLY_ONE_DECLARED_ROOT")
        seen, active = set(), set()
        def walk(nid: str) -> None:
            if nid in active:
                self.errors.append(f"TREE_CYCLE_AT_{nid}"); return
            if nid in seen:
                return
            seen.add(nid); active.add(nid)
            for cid in self.nodes[nid].get("children", []):
                if cid in self.nodes: walk(cid)
            active.remove(nid)
        walk(self.root_id)
        if seen != set(self.nodes):
            self.errors.append("ORPHAN_NODES_PRESENT")

    def node(self, node_id: str) -> dict:
        return self.nodes[node_id]

    def children(self, node: Mapping[str, Any]) -> list[dict]:
        return [self.nodes[x] for x in node.get("children", [])]

    def pivot(self, node: Mapping[str, Any], start: bool) -> dict:
        return self.pivots[node["start_pivot_id"] if start else node["end_pivot_id"]]

    def span(self, node: Mapping[str, Any]) -> dict:
        a, b = self.pivot(node, True), self.pivot(node, False)
        return {"start_price": a["_price"], "end_price": b["_price"],
                "price_distance": abs(b["_price"] - a["_price"]),
                "duration_seconds": (b["_dt"] - a["_dt"]).total_seconds(),
                "bar_duration": b["_idx"] - a["_idx"],
                "start_index": a["_idx"], "end_index": b["_idx"]}

    def descendants(self, nid: str) -> list[str]:
        if nid in self._descendant_cache:
            return self._descendant_cache[nid]
        out = []
        def rec(x: str):
            for child in self.nodes[x].get("children", []):
                out.append(child); rec(child)
        rec(nid)
        self._descendant_cache[nid] = out
        return out

    def subdivision_count(self, node: Mapping[str, Any]) -> int:
        """Count direct subdivisions at this wave's own structural level."""
        return len(node.get("children", []))

    def leaf_count(self, nid: str) -> int:
        # Retained for non-alternation diagnostics only. Intricacy must use the
        # immediate subdivision count, not recursively flattened descendants.
        return sum(1 for x in self.descendants(nid) if not self.nodes[x].get("children"))

    def duration(self, node: Mapping[str, Any]) -> float:
        return self.span(node)["duration_seconds"]

    def retracement_ratio(self, prior: Mapping[str, Any], following: Mapping[str, Any]) -> float | None:
        p = self.span(prior); f = self.span(following)
        if p["price_distance"] == 0 or p["end_index"] != f["start_index"]:
            return None
        # A retracement must move counter to the immediately preceding swing.
        prior_direction = 1 if p["end_price"] > p["start_price"] else -1 if p["end_price"] < p["start_price"] else 0
        next_direction = 1 if f["end_price"] > f["start_price"] else -1 if f["end_price"] < f["start_price"] else 0
        if prior_direction == 0 or next_direction != -prior_direction:
            return None
        return f["price_distance"] / p["price_distance"]

    def rolemap(self, node: Mapping[str, Any]) -> dict[str, dict]:
        return {str(c.get("role")).upper(): c for c in self.children(node)}

    def direction(self, node: Mapping[str, Any]) -> str:
        s = self.span(node)
        return "UP" if s["end_price"] > s["start_price"] else "DOWN" if s["end_price"] < s["start_price"] else "FLAT"

    def chart_extreme(self, direction: str) -> dict:
        if not self.bars:
            return {}
        if direction == "UP":
            idx = max(self.bars, key=lambda i: (self.bars[i]["_h"], -i))
            return {"kind": "HIGHEST_HIGH", "bar_index": idx, "price": self.bars[idx]["_h"]}
        idx = min(self.bars, key=lambda i: (self.bars[i]["_l"], i))
        return {"kind": "LOWEST_LOW", "bar_index": idx, "price": self.bars[idx]["_l"]}


def _subdivided(node: Mapping[str, Any]) -> bool:
    return bool(node.get("children"))


def _pattern(node: Mapping[str, Any]) -> str:
    return str(node.get("pattern", "")).upper()


def _is_correction(node: Mapping[str, Any]) -> bool:
    return _pattern(node) in {"ZIGZAG", "FLAT", "TRIANGLE", "CONTRACTING_TRIANGLE", "CONTRACTING_NON_LIMITING_TRIANGLE", "CORRECTION", "COMPLEX_CORRECTION", "COMPLEX_POLYWAVE", "NONSTANDARD_CORRECTION"}

def _is_corrective_phase(node: Mapping[str, Any]) -> bool:
    return _is_correction(node) or _pattern(node) in {"MONOWAVE", "MONO", "CORRECTIVE_MONOWAVE"}


def _triangle_contraction(tree: Tree, node: Mapping[str, Any]) -> dict:
    """Measure converging A/C/E and B/D boundary pivots for a contracting triangle."""
    roles = tree.rolemap(node)
    if set(roles) != {"A", "B", "C", "D", "E"} or len(roles) != 5:
        return {"valid": False, "reason": "TRIANGLE_REQUIRES_ORDERED_A_TO_E_CHILDREN"}
    ordered = [roles[x] for x in ("A", "B", "C", "D", "E")]
    expected = [":3"] * 5
    structures = [x.get("base_structure") for x in ordered]
    if structures != expected:
        return {"valid": False, "reason": "TRIANGLE_A_TO_E_CHILDREN_MUST_EACH_BE_BASE_STRUCTURE_3", "base_structures": structures}
    start = tree.pivot(node, True)
    ends = [tree.pivot(x, False) for x in ordered]
    expected_kinds = (["LOW", "HIGH", "LOW", "HIGH", "LOW"] if start["kind"] == "HIGH"
                      else ["HIGH", "LOW", "HIGH", "LOW", "HIGH"] if start["kind"] == "LOW" else [])
    actual_kinds = [x["kind"] for x in ends]
    if actual_kinds != expected_kinds:
        return {"valid": False, "reason": "TRIANGLE_PIVOT_EXTREMES_DO_NOT_ALTERNATE",
                "expected_end_kinds": expected_kinds, "actual_end_kinds": actual_kinds}
    # The terminal pivots must alternate opposite to the start pivot.
    if start["kind"] == "HIGH":
        highs = [start["_price"], ends[1]["_price"], ends[3]["_price"]]
        lows = [ends[0]["_price"], ends[2]["_price"], ends[4]["_price"]]
        upper_contracts = highs[0] > highs[1] > highs[2]
        lower_contracts = lows[0] < lows[1] < lows[2]
    elif start["kind"] == "LOW":
        lows = [start["_price"], ends[1]["_price"], ends[3]["_price"]]
        highs = [ends[0]["_price"], ends[2]["_price"], ends[4]["_price"]]
        lower_contracts = lows[0] < lows[1] < lows[2]
        upper_contracts = highs[0] > highs[1] > highs[2]
    else:
        return {"valid": False, "reason": "TRIANGLE_START_PIVOT_KIND_INVALID"}
    return {"valid": bool(upper_contracts and lower_contracts),
            "upper_boundary_pivots": highs, "lower_boundary_pivots": lows,
            "upper_boundary_contracts": upper_contracts,
            "lower_boundary_contracts": lower_contracts,
            "measured_contracting_triangle": bool(upper_contracts and lower_contracts)}


def _valid_correction_topology(tree: Tree, node: Mapping[str, Any]) -> tuple[bool, dict]:
    """Validate the exact Chapter 8/Table-A correction series from child labels."""
    p = _pattern(node)
    roles = tree.rolemap(node)
    children = tree.children(node)
    if p == "ZIGZAG":
        ok = (len(children) == 3 and set(roles) == {"A", "B", "C"}
              and [roles[x].get("base_structure") for x in ("A", "B", "C")] == [":5", ":3", ":5"])
        return ok, {"required_roles": ["A", "B", "C"], "required_base_structure": [":5", ":3", ":5"]}
    if p == "FLAT":
        ok = (len(children) == 3 and set(roles) == {"A", "B", "C"}
              and [roles[x].get("base_structure") for x in ("A", "B", "C")] == [":3", ":3", ":5"]
              and str(node.get("subtype", "")).upper() not in ("", "UNKNOWN"))
        return ok, {"required_roles": ["A", "B", "C"], "required_base_structure": [":3", ":3", ":5"],
                    "flat_subtype": node.get("subtype"), "elongated_allowed_in_table_a": True}
    if p in ("CONTRACTING_TRIANGLE", "CONTRACTING_NON_LIMITING_TRIANGLE"):
        geom = _triangle_contraction(tree, node)
        return geom.get("valid") is True, {"triangle_geometry": geom}
    return False, {"reason": "PATTERN_NOT_A_TABLE_A_CORRECTIVE_POLYWAVE", "pattern": p}


def _impulse_roles(tree: Tree, node: Mapping[str, Any]) -> dict[str, dict] | None:
    roles = tree.rolemap(node)
    return roles if all(x in roles for x in ("1", "2", "3", "4", "5")) and len(roles) == 5 else None


def _alternation(tree: Tree, left: Mapping[str, Any], right: Mapping[str, Any], *, impulse: bool) -> dict:
    ls, rs = tree.span(left), tree.span(right)
    metrics: dict[str, Any] = {
        "price_distances": [ls["price_distance"], rs["price_distance"]],
        "price_differs": ls["price_distance"] != rs["price_distance"],
        "durations_seconds": [ls["duration_seconds"], rs["duration_seconds"]],
        "time_differs": ls["duration_seconds"] != rs["duration_seconds"],
        "subdivision_counts": [tree.subdivision_count(left), tree.subdivision_count(right)],
        "intricacy_differs": tree.subdivision_count(left) != tree.subdivision_count(right),
        "intricacy_measure": "IMMEDIATE_CHILD_SUBDIVISION_COUNT; RECURSIVE_LEAF_FLATTENING_NOT_USED",
        "construction_types": [_pattern(left), _pattern(right)],
        "construction_differs": _pattern(left) != _pattern(right),
    }
    if impulse:
        lm = tree.rolemap(left.get("parent_id") and tree.node(left["parent_id"]) or {})
        rm = lm
        p1, p3 = lm.get("1"), lm.get("3")
        if p1 and p3:
            r2 = tree.retracement_ratio(p1, left)
            r4 = tree.retracement_ratio(p3, right)
            metrics["severity_retracement_ratios"] = [r2, r4]
            metrics["severity_differs"] = (r2 is not None and r4 is not None and r2 != r4)
        else:
            metrics["severity_retracement_ratios"] = [None, None]
            metrics["severity_differs"] = False
    else:
        metrics["severity_retracement_ratios"] = None
        metrics["severity_differs"] = None
    applicable = [metrics["price_differs"], metrics["time_differs"], metrics["intricacy_differs"], metrics["construction_differs"]]
    if impulse:
        applicable.append(bool(metrics["severity_differs"]))
    metrics["measurable_difference_count"] = sum(bool(x) for x in applicable)
    metrics["all_required_metrics_available"] = all((
        ls.get("duration_seconds") is not None, rs.get("duration_seconds") is not None,
        ls.get("price_distance") is not None, rs.get("price_distance") is not None,
    )) and (not impulse or all(x is not None for x in metrics.get("severity_retracement_ratios", [])))
    metrics["alternation_present"] = metrics["measurable_difference_count"] >= 1
    metrics["source_time_priority"] = "TIME_IS_THE_MAJOR_DECIDING_FACTOR; NO_INVENTED_NUMERIC_THRESHOLD"
    return metrics


def _node_is_polywave(tree: Tree, node: Mapping[str, Any], _active: set[str] | None = None) -> tuple[bool, dict]:
    """Verify a source-recognized Polywave from its ordered child topology.

    A generic caller label such as ``POLYWAVE`` is deliberately insufficient.
    The node must resolve to an impulse, zigzag, flat, or contracting triangle
    with the source-defined segment roles/base structures. Where a :3 corrective
    phase itself subdivides, it must recursively resolve to a corrective
    Polywave. A subdivided :5 position is a Multiwave, not a Polywave.
    """
    nid = str(node.get("node_id", "<UNBOUND>"))
    active = set(_active or ())
    if nid in active:
        return False, {"reason": "POLYWAVE_TOPOLOGY_RECURSION_CYCLE", "node_id": nid}
    active.add(nid)
    pattern = _pattern(node)
    children = tree.children(node)
    if not children:
        return False, {"reason": "POLYWAVE_REQUIRES_ORDERED_CHILD_SEGMENTS", "pattern": pattern}

    if pattern == "IMPULSE":
        roles = _impulse_roles(tree, node)
        expected = {"1": ":5", "2": ":3", "3": ":5", "4": ":3", "5": ":5"}
        if not roles or {k: roles[k].get("base_structure") for k in expected} != expected:
            return False, {"reason": "IMPULSE_POLYWAVE_REQUIRES_5_3_5_3_5_ROLE_SERIES"}
        root_direction = tree.direction(node)
        expected_directions = {"1": root_direction, "2": "DOWN" if root_direction == "UP" else "UP",
                               "3": root_direction, "4": "DOWN" if root_direction == "UP" else "UP",
                               "5": root_direction}
        measured_directions = {role: tree.direction(roles[role]) for role in expected}
        if root_direction == "FLAT" or measured_directions != expected_directions:
            return False, {"reason": "IMPULSE_CHILD_DIRECTIONS_DO_NOT_MATCH_1_2_3_4_5_SEQUENCE",
                           "root_direction": root_direction, "expected_directions": expected_directions,
                           "measured_directions": measured_directions}
        subdivided_thrust = [roles[x]["role"] for x in ("1", "3", "5") if tree.children(roles[x])]
        if subdivided_thrust:
            return False, {"reason": "A_SUBDIVIDED_TRENDING_5_POSITION_IS_MULTIWAVE", "positions": subdivided_thrust}
        invalid_thrust_leaves = [roles[x]["role"] for x in ("1", "3", "5") if not _is_monowave_node(roles[x])]
        if invalid_thrust_leaves:
            return False, {"reason": "UNSUBDIVIDED_THRUST_POSITIONS_MUST_BE_MONOWAVES", "positions": invalid_thrust_leaves}
        corrective_children = []
        for role in ("2", "4"):
            child = roles[role]
            if tree.children(child):
                valid, evidence = _node_is_polywave(tree, child, active)
                if not valid or not _is_correction(child):
                    return False, {"reason": "IMPULSE_CORRECTIVE_PHASE_POLYWAVE_TOPOLOGY_INVALID",
                                    "position": role, "child_evidence": evidence}
                corrective_children.append(role)
            elif not _is_monowave_node(child):
                return False, {"reason": "UNSUBDIVIDED_CORRECTIVE_PHASE_MUST_BE_MONOWAVE", "position": role}
        return True, {"polywave_type": "IMPULSE", "ordered_base_series": [expected[str(i)] for i in (1,2,3,4,5)],
                      "corrective_polywave_positions": corrective_children,
                      "trending_5_positions_are_monowaves": True}

    if pattern in ("TERMINAL", "TERMINAL_IMPULSE"):
        roles = _impulse_roles(tree, node)
        if not roles or any(roles[x].get("base_structure") != ":3" for x in ("1", "2", "3", "4", "5")):
            return False, {"reason": "TERMINAL_POLYWAVE_REQUIRES_FIVE_3_STRUCTURE_SEGMENTS"}
        subdivided = [x for x in ("1", "2", "3", "4", "5") if tree.children(roles[x])]
        if subdivided:
            return False, {"reason": "TERMINAL_SUBDIVISION_REQUIRES_SEPARATE_HIGHER_COMPLEXITY_CLASSIFICATION",
                           "subdivided_positions": subdivided}
        invalid_leaves = [x for x in ("1", "2", "3", "4", "5") if not _is_monowave_node(roles[x])]
        if invalid_leaves:
            return False, {"reason": "TERMINAL_SEGMENTS_MUST_BE_MONOWAVES", "positions": invalid_leaves}
        return True, {"polywave_type": "TERMINAL", "ordered_base_series": [":3"] * 5}

    if pattern in ("ZIGZAG", "FLAT"):
        valid, topology = _valid_correction_topology(tree, node)
        if not valid:
            return False, {"reason": "CORRECTIVE_POLYWAVE_BASE_TOPOLOGY_INVALID", "topology": topology}
        overall_direction = tree.direction(node)
        roles = tree.rolemap(node)
        expected_directions = {"A": overall_direction,
                               "B": "DOWN" if overall_direction == "UP" else "UP",
                               "C": overall_direction}
        measured_directions = {role: tree.direction(roles[role]) for role in ("A", "B", "C")}
        if overall_direction == "FLAT" or measured_directions != expected_directions:
            return False, {"reason": "CORRECTIVE_A_B_C_DIRECTIONS_DO_NOT_MATCH_PATTERN",
                           "expected_directions": expected_directions,
                           "measured_directions": measured_directions, "topology": topology}
        child_series = []
        for child in children:
            base = child.get("base_structure")
            if not tree.children(child) and not _is_monowave_node(child):
                return False, {"reason": "UNSUBDIVIDED_CORRECTIVE_POSITION_MUST_BE_MONOWAVE",
                               "position": child.get("role"), "pattern": _pattern(child)}
            if tree.children(child):
                if base == ":5":
                    return False, {"reason": "SUBDIVIDED_5_STRUCTURE_CHILD_IS_MULTIWAVE", "position": child.get("role")}
                if base != ":3" or not _is_correction(child):
                    return False, {"reason": "ONLY_NESTED_CORRECTIVE_3_STRUCTURE_POLYWAVES_ALLOWED",
                                    "position": child.get("role")}
                nested_ok, nested_evidence = _node_is_polywave(tree, child, active)
                if not nested_ok:
                    return False, {"reason": "NESTED_CORRECTIVE_POLYWAVE_INVALID",
                                    "position": child.get("role"), "nested_evidence": nested_evidence}
            child_series.append({"role": child.get("role"), "base_structure": base,
                                 "subdivided": bool(tree.children(child))})
        return True, {"polywave_type": pattern, "base_topology": topology,
                      "ordered_children": child_series}

    if pattern in ("CONTRACTING_TRIANGLE", "CONTRACTING_NON_LIMITING_TRIANGLE"):
        valid, topology = _valid_correction_topology(tree, node)
        if not valid:
            return False, {"reason": "TRIANGLE_POLYWAVE_GEOMETRY_INVALID", "topology": topology}
        subdivided = [x.get("role") for x in children if tree.children(x)]
        if subdivided:
            return False, {"reason": "TRIANGLE_CHILD_SUBDIVISION_NOT_ESTABLISHED_BY_CH8_POLYWAVE_TOPOLOGY",
                           "subdivided_positions": subdivided}
        return True, {"polywave_type": pattern, "triangle_topology": topology}

    return False, {"reason": "PATTERN_HAS_NO_SUPPORTED_SOURCE_POLYWAVE_TOPOLOGY", "pattern": pattern}


def _node_is_multiwave(tree: Tree, node: Mapping[str, Any]) -> tuple[bool, dict]:
    """Verify the Chapter 8 Multiwave topology from its ordered child tree."""
    pattern = _pattern(node)
    roles = _impulse_roles(tree, node) if pattern in ("IMPULSE", "TERMINAL_IMPULSE", "IMPULSION") else None
    if roles:
        expected_base = {"1": ":5", "2": ":3", "3": ":5", "4": ":3", "5": ":5"}
        measured_base = {role: roles[role].get("base_structure") for role in expected_base}
        base_series_ok = measured_base == expected_base
        root_direction = tree.direction(node)
        expected_directions = {"1": root_direction, "2": "DOWN" if root_direction == "UP" else "UP",
                               "3": root_direction, "4": "DOWN" if root_direction == "UP" else "UP",
                               "5": root_direction}
        measured_directions = {role: tree.direction(roles[role]) for role in expected_base}
        directions_ok = root_direction != "FLAT" and measured_directions == expected_directions
        thrust = [roles[x] for x in ("1", "3", "5")]
        corrective = [roles[x] for x in ("2", "4")]
        thrust_records = []
        for child in thrust:
            subdivided = bool(tree.children(child))
            valid_poly, poly_evidence = _node_is_polywave(tree, child) if subdivided else (False, {})
            thrust_records.append({"position": child["role"], "subdivided": subdivided,
                                   "verified_polywave": valid_poly, "polywave_evidence": poly_evidence})
        corrective_records = []
        for child in corrective:
            subdivided = bool(tree.children(child))
            valid_poly, poly_evidence = _node_is_polywave(tree, child) if subdivided else (False, {})
            corrective_records.append({"position": child["role"], "subdivided": subdivided,
                                       "verified_polywave": valid_poly and _is_correction(child),
                                       "polywave_evidence": poly_evidence})
        thrust_polys = [x for x in thrust_records if x["verified_polywave"]]
        corr_polys = [x for x in corrective_records if x["verified_polywave"]]
        invalid_thrust_leaves = [x["position"] for x, node in zip(thrust_records, thrust)
                                 if not x["subdivided"] and not _is_monowave_node(node)]
        invalid_corrective_leaves = [x["position"] for x, node in zip(corrective_records, corrective)
                                     if not x["subdivided"] and not _is_monowave_node(node)]
        topology_ok = (base_series_ok and directions_ok and len(thrust_polys) == 1 and
                       sum(x["subdivided"] for x in thrust_records) == 1 and
                       len(corr_polys) >= 1 and
                       all(not x["subdivided"] or x["verified_polywave"] for x in corrective_records) and
                       not invalid_thrust_leaves and not invalid_corrective_leaves)
        distances = {x["role"]: tree.span(x)["price_distance"] for x in thrust}
        maximum = max(distances.values())
        longest = [k for k, v in distances.items() if v == maximum]
        extended = longest[0] if len(longest) == 1 else None
        durations = {x["role"]: tree.duration(x) for x in corrective}
        alt = _alternation(tree, roles["2"], roles["4"], impulse=True)
        if extended == "1":
            timing_ok, branch = durations["2"] > durations["4"], "W1_EXTENDED_W2_MOST_TIME"
        elif extended == "5":
            timing_ok, branch = durations["4"] > durations["2"], "W5_EXTENDED_W4_MORE_TIME_THAN_W2"
        elif extended == "3":
            timing_ok, branch = bool(alt["alternation_present"]), "W3_EXTENDED_ALTERNATION_REQUIRED"
        else:
            timing_ok, branch = None, "EXTENDED_WAVE_NOT_UNIQUELY_MEASURED"
        valid = topology_ok and timing_ok is True
        return valid, {"multiwave_type": "IMPULSIVE", "thrust_children": thrust_records,
                       "corrective_children": corrective_records, "base_series": measured_base,
                       "base_series_valid": base_series_ok, "root_direction": root_direction,
                       "wave_directions": measured_directions, "wave_directions_valid": directions_ok,
                       "exactly_one_thrust_polywave": len(thrust_polys) == 1,
                       "at_least_one_corrective_polywave": len(corr_polys) >= 1,
                       "invalid_unsubdivided_thrust_monowave_positions": invalid_thrust_leaves,
                       "invalid_unsubdivided_corrective_monowave_positions": invalid_corrective_leaves,
                       "measured_extended_wave": extended, "thrust_price_distances": distances,
                       "corrective_durations_seconds": durations, "timing_branch": branch,
                       "timing_condition": timing_ok, "w2_w4_alternation": alt if extended == "3" else None}

    if pattern in ("FLAT", "ZIGZAG"):
        base_ok, base_evidence = _valid_correction_topology(tree, node)
        children = tree.children(node)
        five_positions = [x for x in children if x.get("base_structure") == ":5"]
        sub_fives = [x for x in five_positions if tree.children(x)]
        sub_five_evidence = []
        for child in sub_fives:
            poly_ok, poly_evidence = _node_is_polywave(tree, child)
            sub_five_evidence.append({"position": child.get("role"), "verified_polywave": poly_ok,
                                      "polywave_evidence": poly_evidence})
        invalid_three_subdivisions = []
        invalid_leaf_positions = []
        for child in children:
            if child.get("base_structure") == ":3" and tree.children(child):
                poly_ok, poly_evidence = _node_is_polywave(tree, child)
                if not poly_ok or not _is_correction(child):
                    invalid_three_subdivisions.append({"position": child.get("role"), "polywave_evidence": poly_evidence})
            elif not tree.children(child) and not _is_monowave_node(child):
                invalid_leaf_positions.append({"position": child.get("role"), "pattern": _pattern(child)})
        for child in five_positions:
            if not tree.children(child) and not _is_monowave_node(child):
                invalid_leaf_positions.append({"position": child.get("role"), "pattern": _pattern(child)})
        one_ok = not (len(sub_fives) == 1 and str(sub_fives[0].get("role", "")).upper() not in ("C", "WAVE_C"))
        valid = (base_ok and 1 <= len(sub_fives) <= 2 and
                 all(x["verified_polywave"] for x in sub_five_evidence) and
                 not invalid_three_subdivisions and not invalid_leaf_positions and one_ok)
        return valid, {"multiwave_type": "CORRECTIVE", "base_topology": base_evidence,
                       "five_structure_positions": [x.get("role") for x in five_positions],
                       "subdivided_five_positions": [x.get("role") for x in sub_fives],
                       "subdivided_five_polywave_evidence": sub_five_evidence,
                       "invalid_subdivided_three_positions": invalid_three_subdivisions,
                       "invalid_leaf_positions": invalid_leaf_positions,
                       "single_subdivided_five_must_be_C": one_ok}
    return False, {"reason": "NODE_IS_NOT_A_SOURCE_DEFINED_MULTIWAVE_PATTERN", "pattern": pattern}


def _get_sequence(tree: Tree, root: Mapping[str, Any]) -> tuple[tuple[str, ...], list[dict]]:
    children = tree.children(root)
    seq = []
    x_nodes = []
    for n in children:
        role = str(n.get("role", "")).upper()
        if role in ("X", "X_WAVE"):
            seq.append("X"); x_nodes.append(n)
        else:
            seq.append(_pattern(n))
    return tuple(seq), x_nodes


def _triangle_receipt_valid(tree: Tree, node: Mapping[str, Any], expected: str = "CONTRACTING_NON_LIMITING") -> bool:
    """Validate only the content-bound shape of a CH5 CNL receipt.

    No CH5 signature/trust-root verifier is present in this Chapter 8 adapter.
    The return value therefore means shape-matched, not authenticated.
    """
    receipt = node.get("ch5_triangle_receipt")
    if not isinstance(receipt, Mapping):
        return False
    payload = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    digest = receipt.get("receipt_sha256")
    identity = tree.envelope.get("candidate_identity_sha256")
    def hash_ok(value: Any) -> bool:
        return isinstance(value, str) and len(value) == 64 and all(
            ch in "0123456789abcdefABCDEF" for ch in value
        )
    checks = {
        "schema": receipt.get("schema") == "NEOWAVE_CH5_CNL_TRIANGLE_RECEIPT_V1",
        "status": receipt.get("status") == "PASS",
        "node_id": receipt.get("node_id") == node.get("node_id"),
        "candidate_id": receipt.get("candidate_id") == tree.envelope.get("candidate_id"),
        "classification": receipt.get("classification") == expected,
        "candidate_identity_sha256": hash_ok(identity) and receipt.get("candidate_identity_sha256") == identity,
        "ohlc_hash": receipt.get("ohlc_content_sha256") == tree.ohlc_hash,
        "pivot_hash": receipt.get("pivot_ledger_content_sha256") == tree.pivot_hash,
        "ch5_output_hash": hash_ok(receipt.get("ch5_output_sha256")),
        "construction_evidence_hash": hash_ok(receipt.get("construction_evidence_sha256")),
        "receipt_digest": hash_ok(digest) and digest.lower() == _digest(payload),
    }
    return all(checks.values())

def _table_b_x_type(tree: Tree, xnode: Mapping[str, Any], series_length: int,
                    prior_correction: Mapping[str, Any] | None = None) -> tuple[str, str]:
    p = _pattern(xnode)
    if prior_correction is None:
        return "UNTESTABLE", "X_WAVE_REQUIRES_IMMEDIATELY_PRECEDING_CORRECTION"
    prior_direction = tree.direction(prior_correction)
    x_direction = tree.direction(xnode)
    if prior_direction == "FLAT" or x_direction != ("DOWN" if prior_direction == "UP" else "UP"):
        return "FAIL", "X_WAVE_MUST_BE_CORRECTIVE_COUNTERTREND_TO_PRECEDING_CORRECTION"
    if p == "ZIGZAG":
        valid, topology = _node_is_polywave(tree, xnode)
        return ("PASS", "TABLE_B_ZIGZAG_5_3_5") if valid else ("FAIL", f"ZIGZAG_TOPOLOGY_INVALID:{topology}")
    if p == "FLAT":
        subtype = str(xnode.get("subtype", "")).upper()
        valid, topology = _node_is_polywave(tree, xnode)
        if not subtype or subtype == "UNKNOWN":
            return "UNTESTABLE", "FLAT_VARIATION_NOT_IDENTIFIED"
        if subtype == "ELONGATED":
            return "FAIL", "ELONGATED_FLAT_EXCLUDED"
        return ("PASS", "TABLE_B_FLAT_NON_ELONGATED") if valid else ("FAIL", f"FLAT_TOPOLOGY_INVALID:{topology}")
    if p == "CONTRACTING_NON_LIMITING_TRIANGLE":
        valid, topology = _node_is_polywave(tree, xnode)
        receipt_ok = _triangle_receipt_valid(tree, xnode)
        if not valid:
            return "FAIL", f"CONTRACTING_TRIANGLE_TOPOLOGY_INVALID:{topology}"
        if not receipt_ok:
            return "UNTESTABLE", "CH5_IDENTITY_BOUND_NON_LIMITING_TRIANGLE_RECEIPT_REQUIRED"
        return "UNTESTABLE", "CH5_RECEIPT_SHAPE_MATCHES_BUT_UPSTREAM_AUTHENTICATION_NOT_PERFORMED"
    if p in ("MONOWAVE", "MONO"):
        return ("PASS", "TABLE_B_CORRECTIVE_MONOWAVE_SIMPLE_DOUBLE_TRIPLE") if series_length in (3, 5) else ("FAIL", "MONOWAVE_X_RESTRICTED_TO_SIMPLE_DOUBLE_TRIPLE")
    if p in ("NONSTANDARD", "NONSTANDARD_CORRECTION"):
        # Table B item 5 applies only when the X-wave is shorter in price than
        # the immediately preceding correction. Category-2 evidence is separate
        # and remains contextual until Chapter 10 authority is reconciled.
        if prior_correction is None:
            return "UNTESTABLE", "PRECEDING_CORRECTION_REQUIRED_TO_MEASURE_CATEGORY_2_SIZE"
        prior_distance = tree.span(prior_correction)["price_distance"]
        x_distance = tree.span(xnode)["price_distance"]
        if x_distance >= prior_distance:
            return "FAIL", "CATEGORY_2_FALLBACK_REQUIRES_X_SHORTER_THAN_PRECEDING_CORRECTION"
        receipt = xnode.get("chapter10_category2_receipt")
        candidate_id = tree.envelope.get("candidate_id")
        digest = receipt.get("evidence_sha256") if isinstance(receipt, Mapping) else None
        if (isinstance(receipt, Mapping) and receipt.get("candidate_node_id") == xnode.get("node_id")
                and receipt.get("candidate_id") == candidate_id
                and receipt.get("rule_family") == "NONSTANDARD_CATEGORY_2"
                and isinstance(receipt.get("receipt_id"), str) and bool(receipt.get("receipt_id"))
                and isinstance(digest, str) and len(digest) == 64
                and all(ch in "0123456789abcdefABCDEF" for ch in digest)):
            return "UNTESTABLE", "CATEGORY_2_RECEIPT_SHAPE_MATCHES_BUT_CH10_AUTHORITY_RECONCILIATION_NOT_PERFORMED"
        return "UNTESTABLE", "SHORTER_X_REQUIRES_CH10_CATEGORY_2_EVIDENCE_OR_AUTHORITY_REVIEW"
    return "FAIL", "X_CONSTRUCTION_NOT_LISTED_IN_TABLE_B_OR_CATEGORY_2"


def _evaluate_nonstandard(tree: Tree, root: Mapping[str, Any], rows: list[dict], metrics: dict) -> None:
    seq, xnodes = _get_sequence(tree, root)
    small_series = TABLE_A.get(seq)
    large_series = TABLE_LARGE_X.get(seq)
    spans = [tree.span(n) for n in tree.children(root)]
    # A Non-Standard pattern requires two compacted corrective polywaves
    # separated by at least one intervening corrective phase (the X-wave).
    corrections = [n for n in tree.children(root) if str(n.get("role", "")).upper() not in ("X", "X_WAVE")]
    ordered_nodes = tree.children(root)
    x_corrective_checks = []
    for i, xnode in enumerate(ordered_nodes):
        if str(xnode.get("role", "")).upper() not in ("X", "X_WAVE"):
            continue
        prior = ordered_nodes[i - 1] if i > 0 else None
        prior_direction = tree.direction(prior) if prior is not None else "FLAT"
        x_direction = tree.direction(xnode)
        x_corrective_checks.append(_is_corrective_phase(xnode) and prior_direction != "FLAT"
            and x_direction == ("DOWN" if prior_direction == "UP" else "UP"))
    x_corrective = bool(xnodes) and all(x_corrective_checks)
    separated = (len(corrections) >= 2 and len(xnodes) >= 1 and x_corrective
                 and all(str(n.get("base_structure", ":3")) == ":3" for n in corrections))
    correction_topology = [_node_is_polywave(tree, n) for n in corrections]
    correction_polywaves = all(ok for ok, _ in correction_topology)
    ns_ok = separated and correction_polywaves and (bool(small_series) or bool(large_series))
    rows.append(_row("CH8-CW-NS-01", "PASS" if ns_ok else "FAIL", {
        "corrective_polywave_node_ids": [n["node_id"] for n in corrections],
        "intervening_x_wave_node_ids": [n["node_id"] for n in xnodes],
        "two_or_more_compacted_corrective_polywaves": len(corrections) >= 2,
        "x_wave_separates_corrections": separated, "all_x_waves_are_corrective_phases": x_corrective,
        "all_corrective_phases_have_source_valid_topology": correction_polywaves,
        "correction_topology_evidence": [x[1] for x in correction_topology],
    }, page="8-2"))
    # Source additional-retracement trigger: an intervening phase retraces the
    # preceding compacted correction <61.8% or >161.8%, and another correction
    # immediately follows it. End-point measurements come from connected pivots.
    trigger_records = []
    ordered = tree.children(root)
    for i in range(1, len(ordered)-1):
        prior, middle, following = ordered[i-1:i+2]
        if str(middle.get("role", "")).upper() not in ("X", "X_WAVE"):
            continue
        prior_ok, prior_topology = _node_is_polywave(tree, prior)
        following_ok, following_topology = _node_is_polywave(tree, following)
        middle_is_allowed = (_is_monowave_node(middle) or
                             (_is_correction(middle) and _node_is_polywave(tree, middle)[0]))
        if (_is_correction(prior) and _is_correction(following) and prior_ok and following_ok
                and prior.get("base_structure") == ":3" and following.get("base_structure") == ":3"
                and middle_is_allowed):
            ratio = tree.retracement_ratio(prior, middle)
            trigger_records.append({"prior": prior["node_id"], "intervening": middle["node_id"],
                                    "following": following["node_id"], "measured_ratio": ratio,
                                    "prior_confirmed_corrective_polywave": prior_ok,
                                    "following_confirmed_corrective_polywave": following_ok,
                                    "x_is_monowave_or_corrective_polywave": middle_is_allowed,
                                    "prior_topology": prior_topology, "following_topology": following_topology,
                                    "triggered": ratio is not None and (ratio < .618 or ratio > 1.618)})
    if trigger_records:
        trig = any(x["triggered"] for x in trigger_records)
        rows.append(_row("CH8-CW-RETRACE-01", "PASS" if trig else "NOT_APPLICABLE", {
            "measured_intervening_retracements": trigger_records, "trigger": "<0.618_OR_>1.618",
        }, page="8-2"))
    else:
        rows.append(_row("CH8-CW-RETRACE-01", "UNTESTABLE", {"reason": "NO_CONNECTED_CORRECTION_X_CORRECTION_TRIPLE"}, page="8-2"))
    if small_series:
        rows.append(_row("CH8-TABLE-A-STRUCTURE", "PASS" if correction_polywaves else "FAIL", {
            "ordered_sequence": seq, "table_a_series": small_series,
            "correction_topology_evidence": [x[1] for x in correction_topology],
            "source_table": "TABLE_A"}, page="8-3..8-10"))
    elif large_series:
        rows.append(_row("CH8-TABLE-A-STRUCTURE", "NOT_APPLICABLE", {"ordered_sequence": seq, "large_x_series": large_series}, page="8-3..8-10"))
    else:
        rows.append(_row("CH8-TABLE-A-STRUCTURE", "FAIL", {"ordered_sequence": seq, "permitted_table_a_sequences": [list(x) for x in TABLE_A]}, page="8-3..8-10"))
    if large_series:
        rows.append(_row("CH8-TABLE-B-X-CONSTRUCTION", "NOT_APPLICABLE", {
            "reason": "LARGE_X_SERIES_ARE_LISTED_SEPARATELY_AFTER_TABLE_B"}, page="8-11"))
    elif not xnodes:
        rows.append(_row("CH8-TABLE-B-X-CONSTRUCTION", "UNTESTABLE", {"reason": "NO_X_NODE_IN_ORDERED_SEQUENCE"}, page="8-11"))
    else:
        table_b = []
        for x in xnodes:
            position = tree.children(root).index(x)
            prior = tree.children(root)[position - 1] if position > 0 else None
            table_b.append(_table_b_x_type(tree, x, len(seq), prior))
        statuses = [x[0] for x in table_b]
        status = "FAIL" if "FAIL" in statuses else "UNTESTABLE" if any(x in ("UNTESTABLE", "PENDING", "CONTEXTUAL") for x in statuses) else "PASS"
        rows.append(_row("CH8-TABLE-B-X-CONSTRUCTION", status, {
            "x_wave_nodes": [{"node_id": n["node_id"], "pattern": _pattern(n), "result": r[0], "reason": r[1]} for n, r in zip(xnodes, table_b)],
            "table_b_scope": ["ZIGZAG", "FLAT_ALL_EXCEPT_ELONGATED", "CONTRACTING_NON_LIMITING_TRIANGLE", "MONOWAVE_SIMPLE_DOUBLE_TRIPLE", "NONSTANDARD_CATEGORY_2_IF_SHORTER_AND_CH10_CONFIRMS"],
        }, page="8-11"))
    if small_series:
        small_ratios = [tree.retracement_ratio(tree.children(root)[i-1], n)
                        for i, n in enumerate(tree.children(root)) if n in xnodes]
        small_observed = bool(small_ratios) and all(x is not None and x < .618 for x in small_ratios)
        ratios_measured = bool(small_ratios) and all(x is not None for x in small_ratios)
        rows.append(_row("CH8-SMALL-X", "PASS" if small_observed else "FAIL" if ratios_measured else "UNTESTABLE", {
            "table_a_series": small_series,
            "x_price_ratios_to_preceding_correction": small_ratios,
            "under_61_8_percent_observed": small_observed,
            "source_modality": "CHANCES_MUCH_GREATER_AND_OFTEN; NOT_A_HARD_THRESHOLD",
            "definition": "PROBABILISTIC_REFERENCE_NOT_STRUCTURAL_REJECTION"}, page="8-3..8-10"))
    else:
        rows.append(_row("CH8-SMALL-X", "NOT_APPLICABLE", {"matched_table_a": bool(small_series)}, page="8-3..8-10"))
    if large_series:
        large_ratios = []
        for i, node in enumerate(tree.children(root)):
            if node in xnodes and i > 0:
                large_ratios.append(tree.retracement_ratio(tree.children(root)[i-1], node))
        large_measured = bool(large_ratios) and all(x is not None for x in large_ratios)
        large_confirmed = large_measured and all(x > 1.0 for x in large_ratios)
        large_status = "PASS" if large_confirmed and correction_polywaves else (
            "NOT_APPLICABLE" if large_measured and not large_confirmed else "UNTESTABLE")
        rows.append(_row("CH8-TABLE-LARGE-X", large_status, {
            "ordered_sequence": seq, "large_x_series": large_series, "measured_x_to_prior_ratios": large_ratios,
            "large_x_measured": large_measured, "large_x_confirmed": large_confirmed,
            "correction_topology_evidence": [x[1] for x in correction_topology],
            "source_table": "LARGE_X_LIST_AFTER_TABLE_B",
            "not_applicable_reason": "X_IS_NOT_LARGER_THAN_PRECEDING_CORRECTION" if large_measured and not large_confirmed else None}, page="8-11"))
        rows.append(_row("CH8-LARGE-X", large_status, {
            "large_x_series": large_series, "measured_x_to_prior_ratios": large_ratios,
            "large_x_measured": large_measured, "large_x_confirmed": large_confirmed,
            "correction_topology_evidence": [x[1] for x in correction_topology],
            "definition": "X_WAVE_PRICE_DISTANCE_GREATER_THAN_PRECEDING_CORRECTION"}, page="8-11"))
    else:
        rows.append(_row("CH8-TABLE-LARGE-X", "NOT_APPLICABLE", {"ordered_sequence": seq}, page="8-11"))
        rows.append(_row("CH8-LARGE-X", "NOT_APPLICABLE", {"ordered_sequence": seq}, page="8-11"))
    # The prose says X-waves are almost always the smallest corrective patterns
    # time-wise: preserve this as a measured preference, never a hard gate.
    corr_nodes = [n for n in tree.children(root) if n not in xnodes]
    if xnodes:
        for x in xnodes:
            xdur = tree.duration(x)
            minimum = min([tree.duration(n) for n in corr_nodes] + [xdur])
            rows.append(_row("CH8-X-TIME-PREFERENCE", "PASS" if xdur == minimum else "NOT_OBSERVED", {
                "x_node_id": x["node_id"], "x_duration_seconds": xdur,
                "all_corrective_phase_durations_seconds": {n["node_id"]: tree.duration(n) for n in corr_nodes},
                "x_is_shortest_timewise": xdur == minimum, "source_wording": "ALMOST_ALWAYS_SMALLEST_TIMEWISE"}, severity="CONTEXTUAL", page="8-11"))
    else:
        rows.append(_row("CH8-X-TIME-PREFERENCE", "UNTESTABLE", {}, severity="CONTEXTUAL", page="8-11"))
    metrics["nonstandard_sequence"] = {"ordered_sequence": seq, "table_a_series": small_series, "large_x_series": large_series}
    # Condition 1: two compacted corrective Polywaves separated by a corrective
    # phase that retraces the first by less than 61.8%. The one-level-lower
    # Complexity relation is a source tendency and requires exact CH7 receipts.
    if len(xnodes) >= 1 and len(spans) >= 3:
        ordered_nodes = tree.children(root)
        condition_records = []
        for xnode in xnodes:
            xidx = ordered_nodes.index(xnode)
            if not (0 < xidx < len(ordered_nodes) - 1):
                continue
            prior, following = ordered_nodes[xidx - 1], ordered_nodes[xidx + 1]
            ratio = tree.retracement_ratio(prior, xnode)
            receipts = []
            for node in (prior, xnode, following):
                valid, receipt_evidence = _ch7_complexity_receipt(tree, node)
                receipts.append({"node_id": node["node_id"], "valid": valid,
                                 "complexity_level": receipt_evidence.get("complexity_level") if valid else None,
                                 "receipt_evidence": receipt_evidence})
            levels = [x["complexity_level"] for x in receipts]
            complexity_tendency = (all(x["valid"] for x in receipts) and
                                   levels[1] == levels[0] - 1 and levels[2] == levels[0])
            condition_records.append({"x_node_id": xnode["node_id"],
                "prior_node_id": prior["node_id"], "following_node_id": following["node_id"],
                "measured_x_retracement_ratio": ratio, "retracement_condition": ratio is not None and ratio < .618,
                "ch7_complexity_receipts": receipts,
                "one_level_lower_complexity_tendency": complexity_tendency,
                "complexity_status": "SUPPORTS" if complexity_tendency else "UNTESTABLE_OR_NOT_SUPPORTIVE"})
        structural_trigger = any(x["retracement_condition"] for x in condition_records)
        condition_measured = bool(condition_records) and all(x["measured_x_retracement_ratio"] is not None for x in condition_records)
        rows.append(_row("CH8-NS-COND1", "PASS" if structural_trigger else "NOT_APPLICABLE" if condition_measured else "UNTESTABLE", {
            "measured_condition_records": condition_records,
            "source_threshold": "STRICTLY_LESS_THAN_0.618",
            "complexity_relation_is_probabilistic_tendency_not_hard_gate": True,
            "ch7_authentication": "NOT_VERIFIED_BY_CH8_MODULE"}, page="8-2"))
    else:
        rows.append(_row("CH8-NS-COND1", "UNTESTABLE", {"reason": "AT_LEAST_ONE_X_BETWEEN_TWO_CORRECTIVE_PHASES_REQUIRED"}, page="8-2"))
    # Condition 2: among three consecutive compacted corrective Polywaves, the
    # middle corrective X-wave retraces >=161.8% of the first. X-waves are
    # corrective by definition, so the direction-aware retracement is required.
    cond2_nodes = tree.children(root)
    candidates = []
    for i in range(1, len(cond2_nodes)-1):
        a, middle, c = cond2_nodes[i-1:i+2]
        # The source condition concerns three consecutive compacted corrective
        # Polywaves, not merely three correction-labelled endpoint swings.
        topologies = [_node_is_polywave(tree, node) for node in (a, middle, c)]
        if (_is_correction(a) and _is_correction(middle) and _is_correction(c)
                and str(middle.get("role", "")).upper() in ("X", "X_WAVE")
                and all(ok for ok, _ in topologies)):
            ratio = tree.retracement_ratio(a, middle)
            compacted_base_3 = all(x.get("base_structure") == ":3" for x in (a, middle, c))
            if ratio is not None:
                candidates.append({"first": a, "middle_x": middle, "last": c, "ratio": ratio,
                                   "direction_relation": "OPPOSITE_COUNTERTREND",
                                   "all_three_compacted_corrective_polywaves": True,
                                   "all_three_are_compacted_base_3": compacted_base_3,
                                   "topology_evidence": [x[1] for x in topologies]})
    selected = next((x for x in candidates if x["ratio"] >= 1.618 and
                     x["all_three_are_compacted_base_3"]), None)
    cond2_status = "PASS" if selected else "NOT_APPLICABLE" if candidates else "UNTESTABLE"
    rows.append(_row("CH8-NS-COND2", cond2_status, {
        "tested_triples": [{"node_ids": [x["first"]["node_id"], x["middle_x"]["node_id"], x["last"]["node_id"]],
                            "middle_x_retracement_ratio": x["ratio"],
                            "middle_x_direction_relation_to_first": x["direction_relation"],
                            "all_three_compacted_corrective_polywaves": x["all_three_compacted_corrective_polywaves"],
                            "all_three_are_compacted_base_3": x["all_three_are_compacted_base_3"],
                            "topology_evidence": x["topology_evidence"]} for x in candidates],
        "selected_middle_x_node": selected["middle_x"]["node_id"] if selected else None,
        "boundary": ">=1.618", "source_interpretation": "PROBABILITIES_VERY_HIGH_NOT_ABSOLUTE_RULE"}, severity="CONTEXTUAL", page="8-2..8-3"))


def _evaluate_multiwaves(tree: Tree, root: Mapping[str, Any], rows: list[dict], metrics: dict) -> None:
    pattern = _pattern(root)
    impulse_roles = _impulse_roles(tree, root)
    if impulse_roles and pattern in ("IMPULSE", "TERMINAL_IMPULSE", "IMPULSION"):
        thrust = [impulse_roles[x] for x in ("1", "3", "5")]
        any_thrust_subdivided = any(tree.children(x) for x in thrust)
        if not any_thrust_subdivided:
            rows.append(_row("CH8-MW-IMP-01", "NOT_APPLICABLE", {
                "reason": "NO_TRENDING_5_STRUCTURE_POSITION_SUBDIVIDES; COMPLEX_POLYWAVE_SCOPE_REMAINS_POSSIBLE"}, page="8-16"))
        else:
            valid, evidence = _node_is_multiwave(tree, root)
            extension = evidence.get("measured_extended_wave")
            status = "UNTESTABLE" if extension is None else "PASS" if valid else "FAIL"
            rows.append(_row("CH8-MW-IMP-01", status, evidence, page="8-16"))
            metrics["impulsive_multiwave"] = {"status": status, **evidence}
    else:
        rows.append(_row("CH8-MW-IMP-01", "NOT_APPLICABLE" if pattern == "MACROWAVE" else
                         "UNTESTABLE" if pattern in ("IMPULSE", "TERMINAL_IMPULSE", "IMPULSION") else "NOT_APPLICABLE",
                         {"root_pattern": pattern,
                          "reason": "MACROWAVE_HAS_SEPARATE_CONSTRUCTION_RULE" if pattern == "MACROWAVE" else "ROOT_IS_NOT_A_FIVE_WAVE_IMPULSE"}, page="8-16"))

    # Corrective Multiwave: one or two :5 positions must each be a validated
    # Polywave; if only one subdivides, it must be C of a Flat or Zigzag.
    if pattern in ("FLAT", "ZIGZAG"):
        children = tree.children(root)
        five_positions = [x for x in children if x.get("base_structure") == ":5"]
        sub_fives = [x for x in five_positions if tree.children(x)]
        if not sub_fives:
            rows.append(_row("CH8-MW-COR-01", "NOT_APPLICABLE", {
                "reason": "NO_5_STRUCTURE_CHILD_SUBDIVIDES"}, page="8-17"))
        else:
            valid, evidence = _node_is_multiwave(tree, root)
            rows.append(_row("CH8-MW-COR-01", "PASS" if valid else "FAIL", evidence, page="8-17"))
        bnode = next((x for x in children if str(x.get("role", "")).upper() == "B"), None)
        b_valid = False
        b_evidence = {}
        if bnode and tree.children(bnode) and _is_correction(bnode):
            b_valid, b_evidence = _node_is_polywave(tree, bnode)
        b_probability_status = "NOT_APPLICABLE" if bnode is None else ("PASS" if b_valid else "NOT_OBSERVED")
        rows.append(_row("CH8-MW-COR-B-PROBABILITY", b_probability_status, {
            "b_wave_node": bnode.get("node_id") if bnode else None,
            "b_wave_is_verified_corrective_polywave": b_valid,
            "b_wave_polywave_evidence": b_evidence,
            "source_interpretation": "PROBABILITIES_STRONGLY_FAVOR; NOT_MANDATORY; NO_HARD_RULE_EFFECT"},
            severity="CONTEXTUAL", page="8-17"))
    else:
        rows.append(_row("CH8-MW-COR-01", "NOT_APPLICABLE", {"root_pattern": pattern}, page="8-17"))
        rows.append(_row("CH8-MW-COR-B-PROBABILITY", "NOT_APPLICABLE", {
            "reason": "CORRECTIVE_MULTIWAVE_B_PREFERENCE_NOT_APPLICABLE"}, severity="CONTEXTUAL", page="8-17"))


def _evaluate_complex_multiwave(tree: Tree, root: Mapping[str, Any], rows: list[dict], metrics: dict) -> None:
    if _pattern(root) != "COMPLEX_MULTIWAVE":
        rows.append(_row("CH8-CMW-01", "NOT_APPLICABLE", {"root_pattern": _pattern(root)}, page="8-18")); return
    components = tree.children(root)
    verified = []
    for node in components:
        ok, evidence = _node_is_multiwave(tree, node)
        verified.append({"node_id": node["node_id"], "pattern": _pattern(node),
                         "corrective_component": _is_correction(node),
                         "verified_multiwave": ok, "topology": evidence})
    # Source says a Complex Multiwave is formed from a collection of Multiwaves.
    if (len(components) < 2 or not all(x["verified_multiwave"] and x["corrective_component"] for x in verified)):
        rows.append(_row("CH8-CMW-01", "FAIL", {"multiwave_components": verified,
                    "minimum_component_count": 2, "all_components_must_be_corrective_multiwaves": True}, page="8-18")); return
    # A Complex Multiwave is a collection of Multiwaves. For the source retrace
    # screen, compare the ordered corrective-Multiwave components themselves;
    # do not cherry-pick non-adjacent nested subwaves from inside them.
    corrective_nodes = [component for component in components if _is_correction(component)]
    ratios = []
    for left, right in zip(corrective_nodes, corrective_nodes[1:]):
        ratio = tree.retracement_ratio(left, right)
        ratios.append({"from": left["node_id"], "to": right["node_id"], "retracement_ratio": ratio,
                       "complexity_trigger": bool(ratio is not None and (ratio >= 1.618 or ratio < .618))})
    triggered = [x for x in ratios if x["complexity_trigger"]]
    rows.append(_row("CH8-CMW-01", "PASS" if triggered else "FAIL", {
        "verified_multiwave_components": verified,
        "measured_adjacent_corrective_retracements": ratios,
        "triggered_relationships": triggered,
        "exact_boundaries": "RETRACE >=1.618 OR <0.618",
    }, page="8-18"))
    metrics["complex_multiwave"] = {"components": verified, "retracement_relationships": ratios}


def _ch7_complexity_receipt(tree: Tree, node: Mapping[str, Any]) -> tuple[bool, dict]:
    """Validate a node-specific, candidate-identity-bound CH7 complexity receipt.

    This validates the receipt envelope and its content digest only. It does not
    authenticate CH7 execution or grant any authority; that remains upstream.
    """
    receipt = node.get("ch7_complexity_receipt")
    expected_identity = tree.envelope.get("candidate_identity_sha256")
    def hash_ok(value: Any) -> bool:
        return isinstance(value, str) and len(value) == 64 and all(
            ch in "0123456789abcdefABCDEF" for ch in value
        )
    if not isinstance(receipt, Mapping):
        return False, {"reason": "CH7_COMPLEXITY_NODE_RECEIPT_MISSING"}
    payload = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    actual_digest = _digest(payload)
    level = receipt.get("complexity_level")
    checks = {
        "schema": receipt.get("schema") == "NEOWAVE_CH7_COMPLEXITY_NODE_RECEIPT_V1",
        "status": receipt.get("status") == "PASS",
        "candidate_id": receipt.get("candidate_id") == tree.envelope.get("candidate_id"),
        "node_id": receipt.get("node_id") == node.get("node_id"),
        "source_wave_id": isinstance(node.get("source_wave_id"), str) and bool(node.get("source_wave_id"))
                          and receipt.get("source_wave_id") == node.get("source_wave_id"),
        "candidate_identity": hash_ok(expected_identity)
                              and receipt.get("candidate_identity_sha256") == expected_identity,
        "complexity_level": isinstance(level, int) and not isinstance(level, bool) and level >= 0,
        "ch7_output_hash": hash_ok(receipt.get("ch7_output_sha256")),
        "ch7_tree_hash": hash_ok(receipt.get("ch7_complexity_tree_sha256")),
        "receipt_digest": hash_ok(receipt.get("receipt_sha256"))
                          and receipt.get("receipt_sha256", "").lower() == actual_digest,
    }
    return all(checks.values()), {"checks": checks,
        "node_id": node.get("node_id"), "source_wave_id": node.get("source_wave_id"),
        "complexity_level": level if checks["complexity_level"] else None,
        "receipt_sha256": receipt.get("receipt_sha256"),
        "assurance": "CONTENT_BOUND_SHAPE_ONLY; CH7_EXECUTION_AUTHENTICATION_NOT_PERFORMED"}


def _is_monowave_node(node: Mapping[str, Any]) -> bool:
    return (_pattern(node) in ("MONOWAVE", "MONO", "CORRECTIVE_MONOWAVE")
            and not node.get("children") and node.get("base_structure") in (":3", ":5"))


def _evaluate_macrowaves(tree: Tree, root: Mapping[str, Any], rows: list[dict], metrics: dict) -> None:
    impulse_roles = _impulse_roles(tree, root)
    if impulse_roles:
        thrust = [impulse_roles[x] for x in ("1", "3", "5")]
        classifications = []
        for node in thrust:
            mw, mw_e = _node_is_multiwave(tree, node)
            pw, pw_e = _node_is_polywave(tree, node)
            source_thrust_family = _pattern(node) in ("IMPULSE", "TERMINAL", "TERMINAL_IMPULSE", "IMPULSION")
            if node.get("base_structure") != ":5":
                kind, evidence = "UNCLASSIFIED", {"reason": "MACROWAVE_THRUST_CHILD_MUST_BE_BASE_5",
                                                     "base_structure": node.get("base_structure")}
            elif _is_monowave_node(node):
                kind, evidence = "MONOWAVE", {"base_structure": node.get("base_structure")}
            elif not source_thrust_family:
                kind, evidence = "UNCLASSIFIED", {"reason": "IMPULSIVE_MACROWAVE_THRUST_CHILD_MUST_BE_IMPULSIVE_FAMILY",
                                                     "pattern": _pattern(node)}
            elif mw:
                kind, evidence = "MULTIWAVE", mw_e
            elif pw:
                kind, evidence = "POLYWAVE", pw_e
            else:
                kind, evidence = "UNCLASSIFIED", {"multiwave": mw_e, "polywave": pw_e}
            classifications.append({"node": node, "kind": kind, "evidence": evidence})
        multi = [x for x in classifications if x["kind"] == "MULTIWAVE"]
        poly = [x for x in classifications if x["kind"] == "POLYWAVE"]
        mono = [x for x in classifications if x["kind"] == "MONOWAVE"]
        unknown = [x for x in classifications if x["kind"] == "UNCLASSIFIED"]
        distinct = bool(multi and poly and multi[0]["node"]["node_id"] != poly[0]["node"]["node_id"])
        triplex_status = "NOT_APPLICABLE"
        triplex_evidence: dict[str, Any] = {}
        if mono or unknown:
            distances = {x["node"]["role"]: tree.span(x["node"])["price_distance"] for x in classifications}
            minimum = min(distances.values())
            smallest_positions = [role for role, value in distances.items() if value == minimum]
            mono_is_unique_smallest = (len(mono) == 1 and not unknown
                                       and mono[0]["node"]["role"] in smallest_positions
                                       and len(smallest_positions) == 1)
            w5 = impulse_roles["5"]
            w5_mw, w5_evidence = _node_is_multiwave(tree, w5)
            maximum = max(distances.values())
            w5_extended_and_subdivided = (w5_mw and distances.get("5") == maximum
                                          and sum(1 for value in distances.values() if value == maximum) == 1)
            # The alternative source context is that C is the most complex child
            # of a Flat/Zigzag. Raw recursive leaf counts are not CH7 levels.
            c_contexts = []
            c_receipts_complete = True
            c_most_complex = False
            for nid in tree.descendants(root["node_id"]):
                cnode = tree.node(nid)
                if str(cnode.get("role", "")).upper() not in ("C", "WAVE_C"):
                    continue
                parent_id = cnode.get("parent_id")
                if parent_id not in tree.nodes or _pattern(tree.node(parent_id)) not in ("FLAT", "ZIGZAG"):
                    continue
                siblings = tree.children(tree.node(parent_id))
                receipts = []
                for sibling in siblings:
                    receipt_ok, receipt_evidence = _ch7_complexity_receipt(tree, sibling)
                    receipts.append({"node_id": sibling["node_id"], "valid": receipt_ok,
                                     "evidence": receipt_evidence})
                if not all(x["valid"] for x in receipts):
                    c_receipts_complete = False
                    c_contexts.append({"c_node_id": cnode["node_id"], "status": "UNTESTABLE",
                                       "receipts": receipts})
                    continue
                levels = {x["node_id"]: x["evidence"]["complexity_level"] for x in receipts}
                c_level = levels[cnode["node_id"]]
                greater_than_all = all(c_level > value for sid, value in levels.items() if sid != cnode["node_id"])
                c_contexts.append({"c_node_id": cnode["node_id"], "status": "PASS" if greater_than_all else "FAIL",
                                   "complexity_levels": levels, "c_strictly_most_complex": greater_than_all,
                                   "receipts": receipts})
                c_most_complex = c_most_complex or greater_than_all
            if not c_contexts:
                c_receipts_complete = False
            if mono_is_unique_smallest and w5_extended_and_subdivided:
                triplex_status = "PASS"
            elif mono_is_unique_smallest:
                triplex_status = "UNTESTABLE"
            else:
                triplex_status = "FAIL"
            triplex_evidence = {
                "thrust_price_distances": distances,
                "smallest_thrust_positions": smallest_positions,
                "exactly_one_mono_is_unique_smallest": mono_is_unique_smallest,
                "wave5_is_measured_multiwave": w5_mw,
                "wave5_multiwave_topology": w5_evidence,
                "wave5_is_uniquely_extended_and_subdivided": w5_extended_and_subdivided,
                "c_most_complex_ch7_receipt_comparisons": c_contexts,
                "c_complexity_receipts_complete": c_receipts_complete,
                "triplexity_source_context": "W5_EXTENDS_AND_SUBDIVIDES_OR_C_WAVE_MOST_COMPLEX_OF_FLAT_OR_ZIGZAG",
            }
        if unknown:
            status = "UNTESTABLE"
        elif not distinct:
            status = "FAIL"
        else:
            status = "PASS"
        evidence = {
            "multiwave_thrust_positions": [x["node"]["role"] for x in multi],
            "polywave_thrust_positions": [x["node"]["role"] for x in poly],
            "monowave_thrust_positions": [x["node"]["role"] for x in mono],
            "unclassified_thrust_positions": [x["node"]["role"] for x in unknown],
            "thrust_child_classifications": [{"position": x["node"]["role"], "kind": x["kind"],
                                               "evidence": x["evidence"]} for x in classifications],
            "multiwave_and_polywave_are_distinct_positions": distinct,
            "triplexity_context_required": bool(mono or unknown),
            "triplexity_status": triplex_status,
            "triplexity_evidence": triplex_evidence,
        }
        rows.append(_row("CH8-MACRO-IMP-01", status, evidence, page="8-18"))
        triplex_guidance = ("PASS" if triplex_status == "PASS" else "UNTESTABLE" if triplex_status == "UNTESTABLE"
                            else "FAIL" if triplex_status == "FAIL" else "NOT_APPLICABLE")
        rows.append(_row("CH8-MACRO-TRIPLEXITY-CONTEXT", triplex_guidance, {
            "triplexity_status": triplex_status, "triplexity_evidence": triplex_evidence,
            "source_modality": "FROM_OBSERVATION_IT_APPEARS_ONLY_POSSIBLE_IN_STATED_CONTEXTS",
            "does_not_veto_base_macrowave_minimum": True}, page="8-18"))
        metrics["impulsive_macrowave"] = {"status": status, **evidence, "triplexity_context": triplex_evidence}
    else:
        rows.append(_row("CH8-MACRO-IMP-01", "NOT_APPLICABLE", {"reason": "ROOT_IS_NOT_IMPULSE"}, page="8-18"))
        if _pattern(root) not in ("FLAT", "ZIGZAG"):
            rows.append(_row("CH8-MACRO-TRIPLEXITY-CONTEXT", "NOT_APPLICABLE", {"root_pattern": _pattern(root)}, page="8-18"))

    # Corrective Macrowave: at least one Multiwave and a separate Polywave;
    # where only one Multiwave occurs, it should be C of a Flat/Zigzag.
    # Triplexity is the rare one-Multiwave/one-Polywave/one-Monowave case and
    # requires CH7 content-bound complexity evidence that C is most complex.
    children = tree.children(root)
    if _pattern(root) in ("ZIGZAG", "FLAT") and children:
        classifications = []
        for node in children:
            mw, mw_e = _node_is_multiwave(tree, node)
            pw, pw_e = _node_is_polywave(tree, node)
            if mw:
                kind, evidence = "MULTIWAVE", mw_e
            elif pw:
                kind, evidence = "POLYWAVE", pw_e
            elif _is_monowave_node(node):
                kind, evidence = "MONOWAVE", {"base_structure": node.get("base_structure")}
            elif _subdivided(node):
                kind, evidence = "UNCLASSIFIED", {"multiwave": mw_e, "polywave": pw_e}
            else:
                kind, evidence = "UNCLASSIFIED", {"reason": "CORRECTIVE_MACROWAVE_CHILD_NOT_CLASSIFIABLE"}
            classifications.append({"node": node, "kind": kind, "evidence": evidence})
        multi_nodes = [x for x in classifications if x["kind"] == "MULTIWAVE"]
        poly_nodes = [x for x in classifications if x["kind"] == "POLYWAVE"]
        mono_nodes = [x for x in classifications if x["kind"] == "MONOWAVE"]
        unknown_nodes = [x for x in classifications if x["kind"] == "UNCLASSIFIED"]
        distinct = bool(multi_nodes and poly_nodes and
                        multi_nodes[0]["node"]["node_id"] != poly_nodes[0]["node"]["node_id"])
        single_multiwave_is_c = (len(multi_nodes) != 1 or
                                  str(multi_nodes[0]["node"].get("role", "")).upper() in ("C", "WAVE_C"))
        triplex_status = "NOT_APPLICABLE"
        triplex_evidence: dict[str, Any] = {}
        if mono_nodes or unknown_nodes:
            cnode = next((x["node"] for x in classifications
                          if str(x["node"].get("role", "")).upper() in ("C", "WAVE_C")), None)
            distances = {x["node"]["role"]: tree.span(x["node"])["price_distance"] for x in classifications}
            min_distance = min(distances.values())
            smallest = [role for role, value in distances.items() if value == min_distance]
            mono_unique_smallest = (len(mono_nodes) == 1 and not unknown_nodes
                                    and mono_nodes[0]["node"]["role"] in smallest and len(smallest) == 1)
            receipts = []
            if cnode is not None:
                for item in classifications:
                    node = item["node"]
                    valid_receipt, receipt_evidence = _ch7_complexity_receipt(tree, node)
                    receipts.append({"node_id": node["node_id"], "role": node["role"],
                                     "valid": valid_receipt, "evidence": receipt_evidence})
            receipts_complete = len(receipts) == len(children) and all(x["valid"] for x in receipts)
            c_most_complex = False
            complexity_levels = {}
            if receipts_complete and cnode is not None:
                complexity_levels = {x["node_id"]: x["evidence"]["complexity_level"] for x in receipts}
                c_level = complexity_levels[cnode["node_id"]]
                c_most_complex = all(c_level > value for sid, value in complexity_levels.items()
                                     if sid != cnode["node_id"])
            # A content hash cannot authenticate a CH7 conclusion. The measured
            # values are retained, but the source-defined C-most-complex branch
            # remains UNTESTABLE until the upstream CH7 trust bridge is active.
            triplex_status = "UNTESTABLE" if mono_unique_smallest else "FAIL"
            triplex_evidence = {"price_distances": distances, "smallest_child_positions": smallest,
                "exactly_one_monowave_is_unique_smallest": mono_unique_smallest,
                "c_node_id": cnode.get("node_id") if cnode else None,
                "ch7_complexity_levels": complexity_levels,
                "ch7_receipts": receipts, "ch7_receipts_complete": receipts_complete,
                "c_is_strictly_most_complex": c_most_complex,
                "upstream_ch7_authentication": "NOT_PERFORMED",
                "content_bound_receipts_do_not_authorize_complexity_classification": True,
                "source_context": "TRIPLEXITY_REQUIRES_C_MOST_COMPLEX_OF_FLAT_OR_ZIGZAG"}
        if unknown_nodes:
            status = "UNTESTABLE"
        elif not distinct:
            status = "FAIL"
        else:
            status = "PASS"
        evidence = {
            "multiwave_child_positions": [x["node"]["role"] for x in multi_nodes],
            "polywave_child_positions": [x["node"]["role"] for x in poly_nodes],
            "monowave_child_positions": [x["node"]["role"] for x in mono_nodes],
            "unclassified_child_positions": [x["node"]["role"] for x in unknown_nodes],
            "distinct_child_positions": distinct,
            "single_multiwave_is_C_of_Flat_or_Zigzag": single_multiwave_is_c,
            "triplexity_status": triplex_status, "triplexity_evidence": triplex_evidence,
            "child_classifications": [{"position": x["node"]["role"], "kind": x["kind"],
                                        "evidence": x["evidence"]} for x in classifications],
        }
        rows.append(_row("CH8-MACRO-COR-01", status, evidence, page="8-18"))
        if len(multi_nodes) == 1:
            pref_status = "PASS" if single_multiwave_is_c else "NOT_OBSERVED"
            pref_evidence = {"single_multiwave_node_id": multi_nodes[0]["node"]["node_id"],
                "single_multiwave_position": multi_nodes[0]["node"].get("role"),
                "recommended_position": "C_OF_ZIGZAG_OR_FLAT", "observed_at_C": single_multiwave_is_c,
                "source_modality": "SHOULD; NON_MANDATORY_POSITION_GUIDANCE"}
        else:
            pref_status = "NOT_APPLICABLE"
            pref_evidence = {"multiwave_count": len(multi_nodes), "reason": "ONLY_APPLIES_WHEN_EXACTLY_ONE_MULTIWAVE"}
        rows.append(_row("CH8-MACRO-COR-SINGLE-MW-C-PREFERENCE", pref_status, pref_evidence, page="8-18"))
        triplex_guidance = ("PASS" if triplex_status == "PASS" else "UNTESTABLE" if triplex_status == "UNTESTABLE"
                            else "FAIL" if triplex_status == "FAIL" else "NOT_APPLICABLE")
        rows.append(_row("CH8-MACRO-TRIPLEXITY-CONTEXT", triplex_guidance, {
            "triplexity_status": triplex_status, "triplexity_evidence": triplex_evidence,
            "source_modality": "FROM_OBSERVATION_IT_APPEARS_ONLY_POSSIBLE_IN_STATED_CONTEXTS",
            "does_not_veto_base_macrowave_minimum": True}, page="8-18"))
        metrics["corrective_macrowave"] = {"status": status, **evidence,
            "single_multiwave_position_guidance": pref_evidence, "triplexity_context": triplex_evidence}
    else:
        rows.append(_row("CH8-MACRO-COR-01", "NOT_APPLICABLE", {"root_pattern": _pattern(root)}, page="8-18"))
        rows.append(_row("CH8-MACRO-COR-SINGLE-MW-C-PREFERENCE", "NOT_APPLICABLE", {"root_pattern": _pattern(root)}, page="8-18"))
        if not impulse_roles:
            rows.append(_row("CH8-MACRO-TRIPLEXITY-CONTEXT", "NOT_APPLICABLE", {"root_pattern": _pattern(root)}, page="8-18"))


def _evaluate_alternation(tree: Tree, root: Mapping[str, Any], rows: list[dict]) -> None:
    roles = tree.rolemap(root)
    if "2" in roles and "4" in roles and _pattern(root) in ("IMPULSE", "TERMINAL", "TERMINAL_IMPULSE"):
        data = _alternation(tree, roles["2"], roles["4"], impulse=True)
        rows.append(_row("CH8-ALT-INTRICACY", "PASS" if data["intricacy_differs"] else "NOT_OBSERVED", data,
                         severity="CONTEXTUAL", page="8-19"))
        # Alternation must exist between W2/W4 under the general source rule; all
        # five measured dimensions are shown. Time has source priority but no invented threshold.
        construction_expected = _pattern(left := roles["2"]) != _pattern(right := roles["4"])
        rows.append(_row("CH8-ALT-CONSTRUCTION", "PASS" if construction_expected else "NOT_OBSERVED", {**data, "construction_alternates": construction_expected}, severity="CONTEXTUAL", page="8-20"))
        status = "PASS" if data["alternation_present"] else "FAIL" if data["all_required_metrics_available"] else "UNTESTABLE"
        rows.append(_row("CH8-ALT-ANY-DIMENSION", status, data, page="5-5; 8-19..8-20"))
        return
    if "A" in roles and "B" in roles and _pattern(root) in ("ZIGZAG", "FLAT", "CORRECTION"):
        data = _alternation(tree, roles["A"], roles["B"], impulse=False)
        rows.append(_row("CH8-ALT-INTRICACY", "PASS" if data["intricacy_differs"] else "NOT_OBSERVED", data,
                         severity="CONTEXTUAL", page="8-19"))
        construction_expected = _pattern(roles["A"]) != _pattern(roles["B"])
        rows.append(_row("CH8-ALT-CONSTRUCTION", "PASS" if construction_expected else "NOT_OBSERVED", {**data, "construction_alternates": construction_expected},
                         severity="CONTEXTUAL", page="8-20"))
        status = "PASS" if data["alternation_present"] else "FAIL" if data["all_required_metrics_available"] else "UNTESTABLE"
        rows.append(_row("CH8-ALT-ANY-DIMENSION", status, data,
                         severity="HARD", page="5-5; 8-19..8-20"))
        return
    # Construction between same-Degree patterns: Zigzag should be followed by a
    # pattern other than Zigzag; an Impulse should be followed by a Correction.
    next_same_degree = root.get("next_same_degree_node_id")
    if next_same_degree in tree.nodes:
        nxt = tree.node(next_same_degree)
        a, b = _pattern(root), _pattern(nxt)
        observed_consistency = (b != "ZIGZAG") if a == "ZIGZAG" else (
            b in ("ZIGZAG", "FLAT", "TRIANGLE", "CONTRACTING_TRIANGLE", "CONTRACTING_NON_LIMITING_TRIANGLE", "CORRECTION", "COMPLEX_CORRECTION")
            if a == "IMPULSE" else None)
        degree_receipt = root.get("ch7_same_degree_receipt")
        status = "UNTESTABLE"
        receipt_summary = {"reason": "EXACT_CH7_SAME_DEGREE_RECEIPT_REQUIRED"}
        if isinstance(degree_receipt, Mapping):
            receipt = dict(degree_receipt)
            digest = receipt.pop("receipt_sha256", None)
            valid = (receipt.get("schema") == "NEOWAVE_CH7_SAME_DEGREE_PAIR_RECEIPT_V1"
                     and receipt.get("status") == "PASS"
                     and receipt.get("candidate_id") == tree.envelope.get("candidate_id")
                     and receipt.get("left_node_id") == root["node_id"]
                     and receipt.get("right_node_id") == nxt["node_id"]
                     and receipt.get("candidate_identity_sha256") == tree.envelope.get("candidate_identity_sha256")
                     and isinstance(digest, str) and len(digest) == 64
                     and digest.lower() == _digest(receipt))
            receipt_summary = {"receipt_valid": valid, "receipt_sha256": digest}
            if valid:
                status = "CONTEXTUAL" if observed_consistency else "CONTEXTUAL_CONFLICT"
        rows.append(_row("CH8-ALT-CONSTRUCTION", status, {"first_pattern": a, "next_same_degree_pattern": b,
                         "observed_construction_consistency": observed_consistency,
                         "same_degree_receipt": receipt_summary,
                         "source_expectation_not_a_deterministic_pattern_rule": True}, severity="CONTEXTUAL", page="8-20"))
        rows.append(_row("CH8-ALT-ANY-DIMENSION", "UNTESTABLE", {"reason": "CONSTRUCTION_OBSERVATION_ONLY; FULL_ADJACENT_METRICS_UNAVAILABLE"}, page="5-5; 8-19..8-20"))
    else:
        rows.append(_row("CH8-ALT-CONSTRUCTION", "UNTESTABLE", {"reason": "NO_EXACT_NEXT_SAME_DEGREE_PATTERN_NODE"}, page="8-20"))
        rows.append(_row("CH8-ALT-ANY-DIMENSION", "UNTESTABLE", {"reason": "NO_SAME_DEGREE_ALTERNATION_PAIR"}, page="5-5; 8-19..8-20"))
    # Intricacy is a measured preference, not an automatic hard failure.
    same_degree_peers = root.get("alternation_peer_node_ids")
    if isinstance(same_degree_peers, list) and len(same_degree_peers) == 1 and same_degree_peers[0] in tree.nodes:
        peer = tree.node(same_degree_peers[0])
        pair_receipt = root.get("ch7_same_degree_receipt")
        valid_pair = False
        if isinstance(pair_receipt, Mapping):
            receipt = dict(pair_receipt); digest = receipt.pop("receipt_sha256", None)
            valid_pair = (receipt.get("schema") == "NEOWAVE_CH7_SAME_DEGREE_PAIR_RECEIPT_V1"
                          and receipt.get("status") == "PASS"
                          and receipt.get("candidate_id") == tree.envelope.get("candidate_id")
                          and receipt.get("left_node_id") == root["node_id"]
                          and receipt.get("right_node_id") == peer["node_id"]
                          and receipt.get("candidate_identity_sha256") == tree.envelope.get("candidate_identity_sha256")
                          and isinstance(digest, str) and len(digest) == 64 and digest.lower() == _digest(receipt))
        a_count, b_count = tree.subdivision_count(root), tree.subdivision_count(peer)
        rows.append(_row("CH8-ALT-INTRICACY", "CONTEXTUAL" if valid_pair and a_count != b_count else "UNTESTABLE", {
            "subdivision_counts": [a_count, b_count], "intricacy_differs": a_count != b_count,
            "intricacy_measure": "IMMEDIATE_CHILD_SUBDIVISION_COUNT", "same_degree_receipt_valid": valid_pair,
            "source_preference": "ONE_SUBDIVIDES_AND_ONE_DOES_NOT_WHERE_POSSIBLE"}, severity="CONTEXTUAL", page="8-19"))
    else:
        rows.append(_row("CH8-ALT-INTRICACY", "UNTESTABLE", {"reason": "ADJACENT_PATTERN_PAIR_NOT_BOUND"}, severity="CONTEXTUAL", page="8-19"))


def _evaluate_extension_structure(tree: Tree, root: Mapping[str, Any], rows: list[dict], metrics: dict) -> None:
    """Measure Extension and Subdivision as separate structural properties.

    Chapter 8 explicitly warns that the longest trending wave need not be the
    most subdivided one. The measured positions are therefore reported
    independently. The figure-specific consequences are contextual, not
    caller-asserted pass/fail predicates.
    """
    pattern = _pattern(root)
    roles = _impulse_roles(tree, root) if pattern in ("IMPULSE", "TERMINAL_IMPULSE", "IMPULSION") else None
    if not roles:
        for rid in ("CH8-EXT-SUB-INDEPENDENT", "CH8-EXT-WAVE-ID", "CH8-EXT-W1", "CH8-EXT-W3", "CH8-EXT-W5"):
            rows.append(_row(rid, "NOT_APPLICABLE" if pattern not in ("IMPULSE", "TERMINAL_IMPULSE", "IMPULSION") else "UNTESTABLE",
                             {"root_pattern": pattern, "reason": "ORDERED_IMPULSE_W1_TO_W5_REQUIRED"},
                             severity="CONTEXTUAL", page="8-21..8-26"))
        return
    thrust = {role: roles[role] for role in ("1", "3", "5")}
    distances = {role: tree.span(node)["price_distance"] for role, node in thrust.items()}
    largest = max(distances.values())
    extended = [role for role, value in distances.items() if value == largest]
    extended_wave = extended[0] if len(extended) == 1 else None
    subdivision_candidates = []
    subdivision_evidence = {}
    for role, node in thrust.items():
        if not tree.children(node):
            subdivision_evidence[role] = {"subdivided": False, "kind": "MONOWAVE" if _is_monowave_node(node) else "UNCLASSIFIED"}
            continue
        mw, mw_e = _node_is_multiwave(tree, node)
        pw, pw_e = _node_is_polywave(tree, node)
        kind = "MULTIWAVE" if mw else "POLYWAVE" if pw else "UNCLASSIFIED"
        subdivision_evidence[role] = {"subdivided": True, "kind": kind,
                                      "multiwave_topology": mw_e, "polywave_topology": pw_e}
        if kind in ("MULTIWAVE", "POLYWAVE"):
            subdivision_candidates.append(role)
    # One unique source-verified subdivided thrust is identifiable. If multiple
    # positions subdivide, CH7 complexity evidence is required to rank them;
    # leaf counts and raw recursion depth are not promoted to CH7 Complexity.
    subdivided_wave = subdivision_candidates[0] if len(subdivision_candidates) == 1 else None
    evidence = {"measured_thrust_price_distances": distances,
                "measured_extended_wave": extended_wave,
                "extension_tie_positions": extended if len(extended) != 1 else [],
                "verified_subdivided_thrust_positions": subdivision_candidates,
                "measured_subdivided_wave": subdivided_wave,
                "subdivision_evidence": subdivision_evidence,
                "extension_and_subdivision_are_independently_measured": True,
                "complexity_ranking_not_inferred_from_leaf_count_or_raw_depth": True}
    if extended_wave is None:
        status = "UNTESTABLE"
    elif len(subdivision_candidates) == 1:
        status = "CONTEXTUAL"
    else:
        status = "UNTESTABLE"
    rows.append(_row("CH8-EXT-SUB-INDEPENDENT", status, evidence,
                     severity="CONTEXTUAL", page="8-21"))
    rows.append(_row("CH8-EXT-WAVE-ID", "PASS" if extended_wave else "UNTESTABLE",
                     {"measured_extended_wave": extended_wave, "thrust_price_distances": distances,
                      "tie_positions": extended if len(extended) != 1 else []},
                     severity="CONTEXTUAL", page="8-21..8-26"))
    for role, rid in (("1", "CH8-EXT-W1"), ("3", "CH8-EXT-W3"), ("5", "CH8-EXT-W5")):
        branch_status = "CONTEXTUAL" if extended_wave == role else "NOT_APPLICABLE" if extended_wave else "UNTESTABLE"
        rows.append(_row(rid, branch_status, {**evidence,
            "branch_applies": extended_wave == role,
            "source_figure": "FIGURE_8_20_EXTENSION_VARIATION",
            "branch_specific_interpretation": "CONTEXT_ONLY; FIGURE_REVIEW_REQUIRED_FOR_CHANNEL_AND_CORRECTION_EXPECTATIONS"},
            severity="CONTEXTUAL", page="8-24..8-26"))
    metrics["extension_subdivision"] = {"status": status, **evidence}


def _evaluate_higher_degree_and_diagram(tree: Tree, root: Mapping[str, Any], rows: list[dict]) -> None:
    # CH8's higher-degree discussion consumes a CH7 Degree/complexity tree.
    # Do not accept the legacy caller flag relationship_reviewed.
    degree_receipt = tree.envelope.get("ch7_degree_tree_receipt")
    degree_valid = False
    degree_evidence = {"reason": "EXACT_CH7_DEGREE_TREE_RECEIPT_REQUIRED",
                       "caller_relationship_reviewed_ignored": True}
    if isinstance(degree_receipt, Mapping):
        payload = {k: v for k, v in degree_receipt.items() if k != "receipt_sha256"}
        digest = degree_receipt.get("receipt_sha256")
        degree_valid = (degree_receipt.get("schema") == "NEOWAVE_CH7_DEGREE_TREE_RECEIPT_V1"
                        and degree_receipt.get("candidate_id") == tree.envelope.get("candidate_id")
                        and degree_receipt.get("root_node_id") == root.get("node_id")
                        and isinstance(degree_receipt.get("candidate_identity_sha256"), str)
                        and degree_receipt.get("candidate_identity_sha256") == tree.envelope.get("candidate_identity_sha256")
                        and isinstance(digest, str) and len(digest) == 64 and digest.lower() == _digest(payload)
                        and isinstance(degree_receipt.get("ch7_output_sha256"), str)
                        and len(degree_receipt.get("ch7_output_sha256")) == 64
                        and isinstance(degree_receipt.get("ch7_degree_tree_sha256"), str)
                        and len(degree_receipt.get("ch7_degree_tree_sha256")) == 64)
        degree_evidence = {"receipt_shape_matches": degree_valid,
            "receipt_sha256": digest, "degree_tree_sha256": degree_receipt.get("ch7_degree_tree_sha256"),
            "assurance": "CONTENT_BOUND_SHAPE_ONLY; CH7_AUTHENTICATION_NOT_PERFORMED"}
    degree_evidence["upstream_ch7_authentication"] = "NOT_PERFORMED"
    rows.append(_row("CH8-HIGHER-DEGREE", "UNTESTABLE",
                     degree_evidence, severity="CONTEXTUAL", page="8-23..8-26"))

    review = tree.envelope.get("ch8_diagram_review_receipt")
    review_valid = False
    review_evidence = {"reason": "CANDIDATE_BOUND_DIAGRAM_REVIEW_RECEIPT_REQUIRED",
                       "caller_source_figure_reviewed_and_matches_booleans_ignored": True}
    if isinstance(review, Mapping):
        payload = {k: v for k, v in review.items() if k != "receipt_sha256"}
        digest = review.get("receipt_sha256")
        review_valid = (review.get("schema") == "CH8_DIAGRAM_REVIEW_RECEIPT_V1"
                        and review.get("candidate_id") == tree.envelope.get("candidate_id")
                        and review.get("root_node_id") == root.get("node_id")
                        and review.get("source_pdf_sha256") == SOURCE_SHA256
                        and isinstance(review.get("figure_page"), str) and bool(review.get("figure_page"))
                        and isinstance(review.get("reviewer_id"), str) and bool(review.get("reviewer_id"))
                        and isinstance(review.get("figure_sha256"), str) and len(review.get("figure_sha256")) == 64
                        and isinstance(review.get("structure_sha256"), str) and len(review.get("structure_sha256")) == 64
                        and isinstance(digest, str) and len(digest) == 64 and digest.lower() == _digest(payload))
        review_evidence = {"receipt_shape_matches": review_valid, "figure_page": review.get("figure_page"),
            "reviewer_id": review.get("reviewer_id"), "figure_sha256": review.get("figure_sha256"),
            "assurance": "CONTENT_BOUND_SHAPE_ONLY; REVIEWER_AUTHENTICATION_NOT_PERFORMED"}
    review_evidence["reviewer_authentication"] = "NOT_PERFORMED"
    rows.append(_row("CH8-DIAGRAM-REVIEW", "UNTESTABLE",
                     review_evidence, severity="CONTEXTUAL", page="8-11..8-12"))


def _evaluate_termination(tree: Tree, root: Mapping[str, Any], rows: list[dict], metrics: dict) -> None:
    pattern = _pattern(root)
    direction = tree.direction(root)
    extreme = tree.chart_extreme(direction)
    end = tree.span(root)
    roles = tree.rolemap(root)
    causes: list[str] = []
    cause_evidence: dict[str, Any] = {}

    # (a) Impulse fifth-wave failure: compare the measured W5 termination with
    # W3's termination, direction-aware.
    if pattern in ("IMPULSE", "TERMINAL", "TERMINAL_IMPULSE") and all(x in roles for x in ("3", "5")):
        w3_end = tree.pivot(roles["3"], False)["_price"]
        w5_end = tree.pivot(roles["5"], False)["_price"]
        failed = w5_end <= w3_end if direction == "UP" else w5_end >= w3_end
        cause_evidence["impulse_fifth_wave_failure"] = {"w3_end": w3_end, "w5_end": w5_end, "measured_failure": failed}
        if failed:
            causes.append("IMPULSE_5_FAILURE")

    # (b) Flat C-wave failure: C does not exceed A's termination in the
    # direction of the corrective pattern.
    if pattern == "FLAT" and all(x in roles for x in ("A", "C")):
        a_end = tree.pivot(roles["A"], False)["_price"]
        c_end = tree.pivot(roles["C"], False)["_price"]
        failed = c_end > a_end if direction == "DOWN" else c_end < a_end
        cause_evidence["flat_c_wave_failure"] = {"a_end": a_end, "c_end": c_end, "measured_failure": failed}
        if failed:
            causes.append("FLAT_C_FAILURE")

    # (c) Complex/rare formation ends with a measured Contracting Non-Limiting
    # Triangle, not merely a node carrying that pattern label.
    complex_families = ("COMPLEX_CORRECTION", "COMPLEX_POLYWAVE", "NONSTANDARD_CORRECTION", "COMPLEX_MULTIWAVE", "MACROWAVE")
    if pattern in complex_families:
        last = tree.children(root)[-1] if tree.children(root) else None
        geometry = _triangle_contraction(tree, last) if last and _pattern(last) == "CONTRACTING_NON_LIMITING_TRIANGLE" else {"valid": False, "reason": "LAST_CHILD_NOT_CNL_TRIANGLE"}
        receipt_ok = bool(last and _triangle_receipt_valid(tree, last))
        confirmed = False  # CH5 classification requires an authenticated upstream receipt.
        potential_unverified_triangle = bool(last and geometry.get("valid") is True and receipt_ok)
        cause_evidence["complex_terminal_triangle"] = {"last_child": last.get("node_id") if last else None,
            "contracting_non_limiting_geometry": geometry, "ch5_receipt_shape_matches": receipt_ok,
            "upstream_ch5_authentication": "NOT_PERFORMED",
            "classification_status": "UNTESTABLE" if potential_unverified_triangle else "NOT_ESTABLISHED"}
        if confirmed:
            causes.append("COMPLEX_CONTRACTING_NONLIMITING_TRIANGLE")

    # (d) An Impulsion can conclude with a Terminal pattern. This is a measured
    # momentum-loss cause but does not, on its own, activate the non-extreme
    # termination exception.
    w5 = roles.get("5")
    w5_terminal = bool(w5 and _pattern(w5) == "TERMINAL")
    if pattern in ("IMPULSION", "TERMINAL_IMPULSE") and w5_terminal:
        causes.append("IMPULSION_TERMINAL_COMPLETION")
        cause_evidence["impulsion_terminal_completion"] = {
            "wave5_node_id": w5["node_id"], "wave5_pattern": _pattern(w5),
            "terminal_child_position": True}

    # A Terminal pattern's non-extreme exception is conditional: its fifth wave
    # must subdivide and exhibit one of the measured a/b/c loss conditions.
    terminal_root = pattern in ("TERMINAL", "TERMINAL_IMPULSE", "IMPULSION")
    nested_abc: list[dict] = []
    nested_ch5_triangle_unverified: list[dict] = []
    if w5 is not None:
        for nid in tree.descendants(w5["node_id"]):
            n = tree.node(nid)
            nroles = tree.rolemap(n)
            if _pattern(n) in ("IMPULSE", "TERMINAL", "TERMINAL_IMPULSE"):
                failed = _evaluate_local_fifth_failure(tree, n)
                if failed:
                    nested_abc.append({"node_id": nid, "cause": "IMPULSE_5_FAILURE"})
            elif _pattern(n) == "FLAT":
                failed = _flat_c_failure(tree, n)
                if failed:
                    nested_abc.append({"node_id": nid, "cause": "FLAT_C_FAILURE"})
            elif _pattern(n) in complex_families:
                last = tree.children(n)[-1] if tree.children(n) else None
                if last and _pattern(last) == "CONTRACTING_NON_LIMITING_TRIANGLE":
                    geometry = _triangle_contraction(tree, last)
                    if geometry.get("valid") is True and _triangle_receipt_valid(tree, last):
                        nested_ch5_triangle_unverified.append({"node_id": nid,
                            "triangle_node_id": last.get("node_id"),
                            "reason": "CH5_RECEIPT_SHAPE_MATCHES_BUT_UPSTREAM_AUTHENTICATION_NOT_PERFORMED"})
    if w5_terminal:
        terminal_internal_roles = tree.rolemap(w5)
        terminal_fifth = terminal_internal_roles.get("5")
        w5_subdivides = bool(terminal_fifth and _subdivided(terminal_fifth))
        terminal_fifth_node_id = terminal_fifth.get("node_id") if terminal_fifth else None
    else:
        w5_subdivides = bool(w5 and _subdivided(w5))
        terminal_fifth_node_id = w5.get("node_id") if w5 else None
    terminal_path_matches = (pattern == "TERMINAL" or w5_terminal)
    terminal_non_extreme_exception = terminal_root and terminal_path_matches and w5_subdivides and bool(nested_abc)
    cause_evidence["terminal_non_extreme_condition"] = {
        "terminal_root": terminal_root, "terminal_path_matches": terminal_path_matches,
        "wave5_is_terminal": w5_terminal,
        "wave5_subdivides": w5_subdivides, "terminal_fifth_node_id": terminal_fifth_node_id,
        "nested_a_b_or_c_loss_conditions": nested_abc,
        "nested_ch5_triangle_classification_unverified": nested_ch5_triangle_unverified,
        "condition_satisfied": terminal_non_extreme_exception}

    abc_causes = {"IMPULSE_5_FAILURE", "FLAT_C_FAILURE", "COMPLEX_CONTRACTING_NONLIMITING_TRIANGLE"}
    ch5_triangle_unverified = (bool(cause_evidence.get("complex_terminal_triangle", {}).get("classification_status") == "UNTESTABLE")
                               or bool(nested_ch5_triangle_unverified))
    root_abc_applies = any(x in abc_causes for x in causes) and not terminal_root
    condition_applies = root_abc_applies or terminal_non_extreme_exception
    is_after_extreme = bool(extreme) and end["end_index"] > extreme.get("bar_index", end["end_index"])
    end_equals_extreme = end["end_price"] == extreme.get("price")
    post_extreme_pivots = []
    if extreme:
        for pid, pivot in tree.pivots.items():
            if extreme["bar_index"] < pivot["_idx"] <= end["end_index"]:
                post_extreme_pivots.append({"pivot_id": pid, "bar_index": pivot["_idx"],
                                            "price": pivot["_price"], "kind": pivot["kind"]})
        post_extreme_pivots.sort(key=lambda x: x["bar_index"])

    supported_family = pattern in ("IMPULSE", "TERMINAL", "TERMINAL_IMPULSE", "IMPULSION", "FLAT",
        "COMPLEX_CORRECTION", "COMPLEX_POLYWAVE", "NONSTANDARD_CORRECTION", "COMPLEX_MULTIWAVE", "MACROWAVE")
    rows.append(_row("CH8-MOMENTUM-LOSS", "PASS" if causes else "UNTESTABLE" if ch5_triangle_unverified else "NOT_APPLICABLE" if supported_family else "UNTESTABLE", {
        "measured_loss_of_momentum_causes": causes, "cause_measurements": cause_evidence,
        "chart_direction": direction, "source_cases": {"a": "IMPULSE_5_FAILURE", "b": "FLAT_C_FAILURE",
            "c": "COMPLEX_CONTRACTING_NONLIMITING_TRIANGLE", "d": "IMPULSION_TERMINAL_COMPLETION"}}, page="8-28..8-29"))
    rows.append(_row("CH8-TERMINATION-CONDITION", "PASS" if condition_applies else "UNTESTABLE" if ch5_triangle_unverified else "NOT_APPLICABLE", {
        "pattern": pattern, "non_extreme_condition_applies": condition_applies,
        "root_a_b_c_causes": [x for x in causes if x in abc_causes],
        "terminal_wave5_conditional_case": terminal_non_extreme_exception}, page="8-28..8-29"))
    if condition_applies:
        rows.append(_row("CH8-TERMINATION-NOT-EXTREME", "PASS" if is_after_extreme else "FAIL", {
            "chart_extreme": extreme, "candidate_termination": {"bar_index": end["end_index"], "price": end["end_price"]},
            "termination_occurs_after_extreme": is_after_extreme, "termination_equals_chart_extreme": end_equals_extreme,
            "post_extreme_pivot_lineage": post_extreme_pivots}, page="8-28..8-29"))
    elif ch5_triangle_unverified:
        rows.append(_row("CH8-TERMINATION-NOT-EXTREME", "UNTESTABLE", {
            "reason": "POTENTIAL_CNL_TERMINATION_REQUIRES_AUTHENTICATED_CH5_CLASSIFICATION",
            "chart_extreme": extreme, "candidate_termination": end,
            "unverified_triangle_classifications": nested_ch5_triangle_unverified,
            "post_extreme_pivot_lineage": post_extreme_pivots}, page="8-28..8-29"))
    else:
        rows.append(_row("CH8-TERMINATION-NOT-EXTREME", "NOT_APPLICABLE", {
            "reason": "NO_SOURCE_CONDITION_ACTIVATES_NON_EXTREME_TERMINATION",
            "chart_extreme": extreme, "candidate_termination": end,
            "post_extreme_pivot_lineage": post_extreme_pivots}, page="8-28..8-29"))

    # Count-origin review requires exact CH3 lineage identity. A pivot-name match
    # alone is not a sealed termination receipt and cannot make this a hard PASS.
    start_pivot_id = tree.envelope.get("count_start_pivot_id")
    actual_start = tree.pivot(root, True)
    receipt = tree.envelope.get("ch3_count_origin_receipt")
    receipt_payload = ({k: v for k, v in receipt.items() if k != "receipt_sha256"}
                       if isinstance(receipt, Mapping) else {})
    receipt_hash = receipt.get("receipt_sha256") if isinstance(receipt, Mapping) else None
    identity_hash = tree.envelope.get("candidate_identity_sha256")
    receipt_ok = (isinstance(receipt, Mapping)
        and receipt.get("schema") == "NEOWAVE_CH3_COUNT_ORIGIN_RECEIPT_V1"
        and receipt.get("root_node_id") == root.get("node_id")
        and receipt.get("count_start_pivot_id") == actual_start["pivot_id"]
        and receipt.get("candidate_id") == tree.envelope.get("candidate_id")
        and isinstance(identity_hash, str) and len(identity_hash) == 64
        and receipt.get("candidate_identity_sha256") == identity_hash
        and receipt.get("pivot_ledger_sha256") == tree.pivot_hash
        and isinstance(receipt.get("ch3_output_sha256"), str) and len(receipt.get("ch3_output_sha256")) == 64
        and isinstance(receipt_hash, str) and len(receipt_hash) == 64
        and receipt_hash.lower() == _digest(receipt_payload))
    pivot_match = start_pivot_id == actual_start["pivot_id"]
    rows.append(_row("CH8-START-POINT", "UNTESTABLE", {
        "declared_count_start_pivot_id": start_pivot_id,
        "candidate_root_start_pivot_id": actual_start["pivot_id"],
        "exact_pivot_identity_match": pivot_match, "ch3_count_origin_receipt_shape_matches": receipt_ok,
        "upstream_ch3_authentication": "NOT_PERFORMED",
        "reason": "EXACT_CH3_TERMINATION_LINEAGE_REQUIRED" if not receipt_ok else "IDENTITY_BOUND_DIAGNOSTIC_ONLY"},
        severity="CONTEXTUAL", page="8-27"))

    # Fifth-wave failure start: compare actual price coordinates, never caller flags.
    ff = tree.envelope.get("fifth_wave_failure_start")
    if isinstance(ff, Mapping) and ff.get("pivot_id") in tree.pivots:
        fail_p = tree.pivots[ff["pivot_id"]]["_price"]
        count_start_price = actual_start["_price"]
        ok = count_start_price > fail_p if direction == "UP" else count_start_price < fail_p
        rows.append(_row("CH8-5TH-FAILURE-START", "UNTESTABLE", {
            "failure_pivot_id": ff["pivot_id"], "failure_price": fail_p,
            "count_start_pivot_id": actual_start["pivot_id"], "count_start_price": count_start_price,
            "measured_start_beyond_failure_level": ok,
            "ch3_count_origin_receipt_shape_matches": receipt_ok,
            "upstream_ch3_authentication": "NOT_PERFORMED"}, page="8-27..8-28"))
    else:
        failure_exists = "IMPULSE_5_FAILURE" in causes
        rows.append(_row("CH8-5TH-FAILURE-START", "UNTESTABLE" if failure_exists else "NOT_APPLICABLE", {
            "reason": "SOURCE_BOUND_FAILURE_PIVOT_REQUIRED" if failure_exists else "NO_MEASURED_FIFTH_WAVE_FAILURE"}, page="8-27..8-28"))
    metrics["termination"] = {"pattern": pattern, "direction": direction, "causes": causes,
        "chart_extreme": extreme, "termination": end, "termination_after_extreme": is_after_extreme,
        "non_extreme_condition_applies": condition_applies, "terminal_non_extreme_exception": terminal_non_extreme_exception,
        "post_extreme_pivot_lineage": post_extreme_pivots}

def _evaluate_local_fifth_failure(tree: Tree, node: Mapping[str, Any]) -> bool:
    roles = tree.rolemap(node)
    if "3" not in roles or "5" not in roles:
        return False
    up = tree.direction(node) == "UP"
    p3 = tree.pivot(roles["3"], False)["_price"]
    p5 = tree.pivot(roles["5"], False)["_price"]
    return p5 <= p3 if up else p5 >= p3


def _flat_c_failure(tree: Tree, node: Mapping[str, Any]) -> bool:
    roles = tree.rolemap(node)
    if "A" not in roles or "C" not in roles:
        return False
    up = tree.direction(node) == "UP"
    pa = tree.pivot(roles["A"], False)["_price"]
    pc = tree.pivot(roles["C"], False)["_price"]
    return pc > pa if not up else pc < pa


def _evaluate_standard_polywave(tree: Tree, root: Mapping[str, Any], rows: list[dict]) -> None:
    pattern = _pattern(root)
    if pattern in ("IMPULSE", "TERMINAL", "TERMINAL_IMPULSE", "IMPULSION"):
        roles = _impulse_roles(tree, root)
        if not roles:
            rows.append(_row("CH8-CW-STD-01", "UNTESTABLE", {"reason": "IMPULSE_REQUIRES_ORDERED_1_TO_5_CHILDREN"}, page="8-1")); return
        thrust_sub = [x["role"] for x in (roles["1"], roles["3"], roles["5"]) if tree.children(x)]
        if thrust_sub:
            rows.append(_row("CH8-CW-STD-01", "NOT_APPLICABLE", {
                "reason": "A_TRENDING_5_STRUCTURE_SUBDIVIDES; MULTIWAVE_SCOPE",
                "subdivided_thrust_positions": thrust_sub}, page="8-1"))
        else:
            valid, evidence = _node_is_polywave(tree, root)
            rows.append(_row("CH8-CW-STD-01", "PASS" if valid else "FAIL", {
                "verified_standard_polywave": valid, "polywave_topology": evidence,
                "standard_type_condition": "NO_IMPULSIVE_POLYWAVE_NESTED_IN_A_TRENDING_5_POSITION"}, page="8-1..8-2"))
    elif pattern in ("NONSTANDARD_CORRECTION", "MACROWAVE", "COMPLEX_MULTIWAVE"):
        rows.append(_row("CH8-CW-STD-01", "NOT_APPLICABLE", {"reason": "ROOT_USES_NONSTANDARD_OR_HIGHER_COMPLEXITY_CONSTRUCTION_RULES"}, page="8-1..8-2"))
    elif pattern in ("ZIGZAG", "FLAT", "TRIANGLE", "CONTRACTING_TRIANGLE", "CONTRACTING_NON_LIMITING_TRIANGLE", "CORRECTION", "COMPLEX_CORRECTION"):
        children = tree.children(root)
        subdivided_fives = [x.get("role") for x in children if x.get("base_structure") == ":5" and tree.children(x)]
        if subdivided_fives:
            rows.append(_row("CH8-CW-STD-01", "NOT_APPLICABLE", {
                "reason": "A_SUBDIVIDED_5_STRUCTURE_CHILD_IS_MULTIWAVE_SCOPE",
                "subdivided_five_positions": subdivided_fives}, page="8-1..8-2"))
        else:
            valid, evidence = _node_is_polywave(tree, root)
            rows.append(_row("CH8-CW-STD-01", "PASS" if valid else "FAIL", {
                "verified_standard_polywave": valid, "polywave_topology": evidence,
                "standard_type_condition": "NO_SUBDIVIDED_5_STRUCTURE_CHILD"}, page="8-1..8-2"))
    else:
        rows.append(_row("CH8-CW-STD-01", "UNTESTABLE", {"reason": "UNSUPPORTED_ROOT_PATTERN"}, page="8-1"))


def _deduplicate_rule_rows(rows: list[dict]) -> list[dict]:
    """Return one row per registered rule while retaining all repeated contexts."""
    ordered: list[dict] = []
    by_id: dict[str, dict] = {}
    for row in rows:
        rule_id = row.get("rule_id")
        if rule_id not in by_id:
            clone = dict(row)
            by_id[rule_id] = clone
            ordered.append(clone)
            continue
        first = by_id[rule_id]
        prior_evidence = first.get("evidence") if isinstance(first.get("evidence"), Mapping) else {}
        if "context_occurrences" not in prior_evidence:
            occurrences = [dict(prior_evidence)]
        else:
            occurrences = list(prior_evidence.get("context_occurrences") or [])
        next_evidence = row.get("evidence") if isinstance(row.get("evidence"), Mapping) else {}
        occurrences.append(dict(next_evidence))
        first["evidence"] = {"context_occurrences": occurrences,
                             "occurrence_count": len(occurrences),
                             "aggregation": "ALL_CONTEXTS_RETAINED; GUIDANCE_ONLY"}
        statuses = [first.get("status"), row.get("status")]
        if "OBSERVATION_RECORDED" in statuses:
            first["status"] = "OBSERVATION_RECORDED"
        elif "UNTESTABLE" in statuses:
            first["status"] = "UNTESTABLE"
        elif all(x == "NOT_APPLICABLE" for x in statuses):
            first["status"] = "NOT_APPLICABLE"
        else:
            first["status"] = "OBSERVATION_NOT_RECORDED"
        first["original_evaluator_status"] = "MULTIPLE_CONTEXTS"
    return ordered


def _rule_strength_summary(rows: list[dict]) -> dict:
    hard_rows = [r for r in rows if r.get("rule_class") in HARD_RULE_CLASSES]
    guidance_rows = [r for r in rows if r.get("rule_class") not in HARD_RULE_CLASSES]
    hard_statuses = [r.get("status") for r in hard_rows]
    row_ids = [r.get("rule_id") for r in rows]
    unique_row_ids = set(row_ids)
    rule_rows_complete = (len(row_ids) == len(RULE_IDS)
                          and len(unique_row_ids) == len(row_ids)
                          and unique_row_ids == set(RULE_IDS))
    registry_complete = (set(RULE_NORMATIVITY) == set(RULE_IDS)
                         and set(SOURCE_PHYSICAL_PDF_PAGES) == set(RULE_IDS))
    classification_errors = []
    for row in rows:
        rid = row.get("rule_id")
        registered = RULE_NORMATIVITY.get(rid)
        expected_class = registered.get("class") if registered else None
        expected_severity = "HARD" if expected_class in HARD_RULE_CLASSES else "CONTEXTUAL"
        if expected_class is None or row.get("rule_class") != expected_class or row.get("severity") != expected_severity:
            classification_errors.append(str(rid))
        elif expected_class not in HARD_RULE_CLASSES and row.get("status") in ("PASS", "FAIL"):
            classification_errors.append(str(rid))
    # Unknown/malformed hard statuses are not silently promoted to PASS.
    # Every registered hard rule must resolve to PASS or NOT_APPLICABLE; FAIL
    # remains FAIL, and every other/missing/duplicate state remains PENDING.
    hard_status = ("FAIL" if "FAIL" in hard_statuses else
                   "PASS" if rule_rows_complete and registry_complete and not classification_errors and hard_rows
                   and all(x in ("PASS", "NOT_APPLICABLE") for x in hard_statuses)
                   else "PENDING")
    guidance_counts: dict[str, int] = {}
    for row in guidance_rows:
        key = f'{row.get("rule_class")}::{row.get("status")}'
        guidance_counts[key] = guidance_counts.get(key, 0) + 1
    return {"hard_rule_row_count": len(hard_rows),
        "nonblocking_guidance_row_count": len(guidance_rows),
        "hard_rule_status": hard_status,
        "guidance_outcomes": guidance_counts,
        "guidance_can_fail_hard_rule_gate": False,
        "hard_fail_only_from_registered_hard_rule_classes": True,
        "rule_registry_complete": registry_complete,
        "all_registered_rules_present_exactly_once": rule_rows_complete,
        "rule_row_classification_consistent": not classification_errors,
        "rule_row_classification_errors": sorted(set(classification_errors)),
        "unclassified_rule_ids": sorted(set(RULE_IDS) - set(RULE_NORMATIVITY)),
        "missing_rule_row_ids": sorted(set(RULE_IDS) - unique_row_ids),
        "duplicate_rule_row_ids": sorted({x for x in row_ids if row_ids.count(x) > 1}),
        "invalid_hard_statuses": sorted({str(x) for x in hard_statuses if x not in ("PASS", "FAIL", "PENDING", "UNTESTABLE", "NOT_APPLICABLE")}),
        "rule_registry_id_count": len(RULE_IDS),
        "unique_rule_row_count": len(unique_row_ids)}


def evaluate(candidate: Mapping[str, Any]) -> dict:
    """Evaluate selected Chapter 8 source rules from the candidate's structure tree.

    Missing structure is UNTESTABLE. Invalid evidence envelopes are FAILED_VALIDATION
    diagnostics. A source-topology FAIL is a rule result, not a malformed input row.
    """
    envelope = candidate.get("chapter8_structure") if isinstance(candidate, Mapping) else None
    if not isinstance(envelope, Mapping):
        rows = _all_untestable("CH8_SOURCE_STRUCTURE_TREE_NOT_SUPPLIED")
        strength = _rule_strength_summary(rows)
        return {"engine": ENGINE, "schema": SCHEMA, "rows": rows,
                "evidence": {"status": "UNTESTABLE", "reason": "CH8_SOURCE_STRUCTURE_TREE_NOT_SUPPLIED"},
                "diagnostic_status": "UNTESTABLE", "hard_rule_status": strength["hard_rule_status"],
                "rule_strength_summary": strength, "rule_record_count": len(rows),
                "authorization": {"final_lock_permitted": False, "certification_authority": "NONE",
                    "status": "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE"}}
    tree = Tree(envelope)
    outer_candidate_id = candidate.get("candidate_id") if isinstance(candidate, Mapping) else None
    if not isinstance(outer_candidate_id, str) or not outer_candidate_id:
        tree.errors.append("OUTER_CANDIDATE_ID_MISSING_OR_INVALID")
    elif envelope.get("candidate_id") != outer_candidate_id:
        tree.errors.append("OUTER_INNER_CANDIDATE_ID_MISMATCH")
    if tree.errors:
        rows = [_row(rid, "UNTESTABLE", {"tree_validation_errors": tree.errors}) for rid in RULE_IDS]
        strength = _rule_strength_summary(rows)
        return {"engine": ENGINE, "schema": SCHEMA, "rows": rows,
                "evidence": {"status": "FAILED_VALIDATION", "tree_validation_errors": tree.errors},
                "diagnostic_status": "FAILED_VALIDATION", "hard_rule_status": strength["hard_rule_status"],
                "rule_strength_summary": strength, "rule_record_count": len(rows),
                "authorization": {"final_lock_permitted": False, "certification_authority": "NONE",
                    "status": "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE"}}
    root = tree.node(tree.root_id)
    rows: list[dict] = []
    metrics: dict[str, Any] = {
        "root_node_id": tree.root_id, "root_pattern": _pattern(root),
        "ohlc_content_sha256": tree.ohlc_hash, "pivot_ledger_content_sha256": tree.pivot_hash,
        "provider_authentication": "NOT_PERFORMED_CONTENT_HASHES_ONLY",
        "upstream_ch3_ch5_ch6_ch7_authentication": "NOT_PERFORMED",
        "final_lock_permitted": False,
        "certification_authority": "NONE",
    }
    _evaluate_standard_polywave(tree, root, rows)
    if _pattern(root) == "NONSTANDARD_CORRECTION":
        _evaluate_nonstandard(tree, root, rows, metrics)
    else:
        for rid in ("CH8-CW-NS-01", "CH8-CW-RETRACE-01", "CH8-NS-COND1", "CH8-NS-COND2",
                    "CH8-TABLE-A-STRUCTURE", "CH8-TABLE-B-X-CONSTRUCTION", "CH8-TABLE-LARGE-X",
                    "CH8-SMALL-X", "CH8-LARGE-X", "CH8-X-TIME-PREFERENCE"):
            if rid not in {x["rule_id"] for x in rows}:
                rows.append(_row(rid, "NOT_APPLICABLE", {"root_pattern": _pattern(root)}, severity="CONTEXTUAL" if rid in ("CH8-NS-COND2", "CH8-X-TIME-PREFERENCE") else "HARD"))
    _evaluate_multiwaves(tree, root, rows, metrics)
    _evaluate_complex_multiwave(tree, root, rows, metrics)
    _evaluate_macrowaves(tree, root, rows, metrics)
    _evaluate_alternation(tree, root, rows)
    if "CH8-ALT-ANY-DIMENSION" not in {r["rule_id"] for r in rows}:
        rows.append(_row("CH8-ALT-ANY-DIMENSION", "UNTESTABLE", {"reason": "NO_MEASURED_ALTERNATION_PAIR"}, severity="CONTEXTUAL", page="5-5; 8-19..8-20"))
    _evaluate_extension_structure(tree, root, rows, metrics)
    _evaluate_higher_degree_and_diagram(tree, root, rows)
    _evaluate_termination(tree, root, rows, metrics)
    rows = _deduplicate_rule_rows(rows)
    strength_summary = _rule_strength_summary(rows)
    status = strength_summary["hard_rule_status"]
    return {"engine": ENGINE, "schema": SCHEMA, "rows": rows, "evidence": metrics,
            "diagnostic_status": status, "hard_rule_status": status,
            "rule_strength_summary": strength_summary, "rule_record_count": len(rows),
            "source_pdf_sha256": SOURCE_SHA256,
            "authorization": {"final_lock_permitted": False, "certification_authority": "NONE",
                "status": "BLOCKED_PENDING_UPSTREAM_EVIDENCE_BRIDGE"}}
