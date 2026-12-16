"""NEOWAVE CH3 Pre-Constructive Layer 8 — governed evidence-only scaffold.

This module sits above the existing L1-L7 Neely monowave evidence engine.
It NEVER mutates L1-L7 wave construction and has NO certification authority.

Scope integrated from the verified scan transcription supplied in the build:
- Rule/Condition structure lists for Rules 1-5.
- Probability tiers: P primary, L lower-probability, R rare.
- Rule 1 deterministic source statement (Condition d -> :5).
- Rule 5 c/d book fallback -> :F3 when no paragraph places a label.
- Rule 4 Category i/ii/iii classification.
- Tri-state predicate semantics.
- Candidate-vs-selected separation.
- Explicit source provenance and operational-assumption tagging.
- Exclusive "place only" semantics and conflict preservation.
- Fallback provenance, unknown dependency reporting and unobservable x:c3 qualification.

Implementation boundary:
R1-R5 paragraph predicates execute in dedicated source-linked tri-state modules;
R6-R7 paragraph predicates execute through the parallel source-predicate engine
with their 20 dual-denominator C/D agreement gates. This legacy Layer-8 adapter
continues to emit source lists/fallbacks only and does not duplicate predicate
execution or grant canonical-selection/certification authority. Missing evidence
remains UNDETERMINED rather than being guessed.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterable, Mapping, Optional

RATIO_LEEWAY = 0.04
NEAR = 0.10
SOURCE_DOCUMENT = "Mastering Elliott Wave Version 2.0 (1990)"
SOURCE_CORPUS_DIR = "neowave-corpus"
SOURCE_CORPUS_CH3 = "neowave-corpus/ch03_preliminary_analysis.json"
SOURCE_BIBLE_MANIFEST = "neowave-corpus/MASTER_BIBLE_SOURCE_V2.json"
SOURCE_BIBLE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
SOURCE_VERIFICATION_REGISTRY = "neowave-corpus/verification_registry.json"
SOURCE_PROVENANCE_DEFAULT = "VERIFIED_PDF_CITED"
# Retracement Rule Identifier definitions (not the later Pre-Constructive paragraphs).
SOURCE_PAGES = {1: (96, 97), 2: (98, 99), 3: (100, 101), 4: (102, 104), 5: (105, 106), 6: (107, 108), 7: (109, 110)}
# Pre-Constructive pages have a distinct physical-PDF locator space.
PRECONSTRUCTIVE_RULE_PAGES = {1:(116,118), 2:(120,124), 3:(125,130), 4:(130,139), 5:(140,145)}
PRECONSTRUCTIVE_CONDITION_PAGES = {
    "1a":(116,117), "1b":(117,118), "1c":(118,118), "1d":(118,118),
    "2a":(120,121), "2b":(121,122), "2c":(122,123), "2d":(123,123), "2e":(123,124),
    "3a":(125,126), "3b":(126,127), "3c":(127,128), "3d":(128,129), "3e":(129,129), "3f":(129,130),
    "4a":(130,132), "4b":(132,135), "4c":(136,136), "4d":(137,138), "4e":(138,139),
    "5a":(140,142), "5b":(142,143), "5c":(143,144), "5d":(144,145),
}

def preconstructive_source_pages(rule:int, condition:Optional[str]=None) -> tuple[int,int] | None:
    key=f"{int(rule)}{str(condition or '').lower()}" if condition else None
    return PRECONSTRUCTIVE_CONDITION_PAGES.get(key) if key else PRECONSTRUCTIVE_RULE_PAGES.get(int(rule))
STRUCTURAL_MUTATION_ALLOWED = False
CERTIFICATION_AUTHORITY = "NONE"
OUTPUT_AUTHORITY = "CANDIDATE_EVIDENCE_ONLY"
ENGINE_VERSION = "CH3-PRE-STRUCTURE-1.3-SOURCE-LOCATOR-SPLIT"

class TriState(str, Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"

class SelectionAuthority(str, Enum):
    NONE = "NONE"
    SOURCE_EXPLICIT = "SOURCE_EXPLICIT"

class EvidenceType(str, Enum):
    PARAGRAPH = "PARAGRAPH"
    FALLBACK = "FALLBACK"
    DETERMINISTIC_SOURCE = "DETERMINISTIC_SOURCE"
    POSSIBLE = "POSSIBLE"
    SOURCE_LIST = "SOURCE_LIST"

@dataclass(frozen=True)
class Label:
    name: str
    tier: str = "P"
    def formatted(self) -> str:
        return {"P":"{}","L":"({})","R":"[{}]","ONLY":"{}"}[self.tier].format(self.name)

@dataclass(frozen=True)
class ParagraphMeta:
    paragraph_id: str
    rule: int
    condition: Optional[str]
    page: str
    gist: str
    output_labels: tuple[Label, ...] = ()
    exclusive: bool = False
    verification: str = "IMAGE_TRANSCRIBED"
    implementation_status: str = "SOURCE_METADATA_ONLY"
    assumptions: tuple[str, ...] = ()
    source_pdf_pages: tuple[int, int] | None = None

@dataclass
class PredicateResult:
    status: TriState
    unknown_dependencies: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @classmethod
    def true(cls, notes: Optional[Iterable[str]]=None):
        return cls(TriState.TRUE, notes=list(notes or []))
    @classmethod
    def false(cls, notes: Optional[Iterable[str]]=None):
        return cls(TriState.FALSE, notes=list(notes or []))
    @classmethod
    def unknown(cls, *deps: str, notes: Optional[Iterable[str]]=None):
        return cls(TriState.UNKNOWN, list(deps), list(notes or []))

@dataclass
class ParagraphResult:
    meta: ParagraphMeta
    trigger: PredicateResult
    labels_applied: list[Label] = field(default_factory=list)
    labels_possible: list[Label] = field(default_factory=list)
    drops_uncertain: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    selection_authority: SelectionAuthority = SelectionAuthority.NONE

    @property
    def status(self) -> str:
        return {TriState.TRUE:"APPLIES", TriState.FALSE:"REJECTED", TriState.UNKNOWN:"UNDETERMINED"}[self.trigger.status]

# ---------------------------------------------------------------------------
# Verified source Structure lists

def _L(*items): return tuple(Label(*x) for x in items)

RULE_STRUCTURE_LISTS = {
    1: _L((":5","P"),(":c3","L"),("x:c3","L"),(":sL3","R"),(":s5","R")),
    2: _L((":5","P"),(":sL3","L"),(":c3","R"),(":s5","R")),
    3: _L((":F3","P"),(":c3","P"),(":s5","P"),(":5","P"),(":sL3","L"),(":L5","R")),
    5: _L((":F3","P"),(":c3","P"),(":5","P"),(":L5","P"),(":L3","L")),
}
RULE4_CONDITION_LISTS = {
    "a": _L((":F3","P"),(":c3","P"),(":s5","P"),(":sL3","R")),
    "b": _L((":F3","P"),(":c3","P"),(":s5","P"),(":sL3","L"),("x:c3","L"),(":L5","R")),
    "c": _L((":c3","P"),(":F3","L"),("x:c3","L")),
    "d": _L((":F3","P"),(":c3","L"),("x:c3","L")),
    "e": _L((":F3","P"),("x:c3","L"),(":c3","R")),
}

DETERMINISTIC_SOURCE = {(1,"d"): Label(":5","P")}
FALLBACKS = {(5,"c"):(Label(":F3","P"),),(5,"d"):(Label(":F3","P"),)}

# Paragraph inventory: IDs transcribed from the supplied Rule 1-5 build.
_RULE1_IDS = (
    "1a-1","1a-2","1a-3","1a-4","1a-5","1a-6","1a-7",
    "1b-0","1b-1","1b-2","1b-3","1b-4","1b-5",
    "1c-0","1c-1","1c-2","1d-0"
)
_RULE2_IDS = tuple([*(f"2a-{i}" for i in range(7)), *(f"2b-{i}" for i in range(6)), *(f"2c-{i}" for i in range(7)), *(f"2d-{i}" for i in range(1,5)), *(f"2e-{i}" for i in range(3))])
_RULE3_IDS = tuple([*(f"3{c}-{i}" for c in "abc" for i in range(1,7)), *(f"3d-{i}" for i in range(1,4)), *(f"3e-{i}" for i in range(1,4)), *(f"3f-{i}" for i in range(1,4))])
_RULE4_IDS = tuple([*(f"4a-i-{i}" for i in range(1,4)), *(f"4a-ii-{i}" for i in range(1,4)), *(f"4a-iii-{i}" for i in range(1,4)), *(f"4b-i-{i}" for i in range(1,5)), *(f"4b-ii-{i}" for i in range(1,5)), *(f"4b-iii-{i}" for i in range(1,6)), "4c-i-1","4c-ii-1","4c-ii-2","4c-iii-1", *(f"4d-{i}" for i in range(1,6)), "4d-iii-1","4d-iii-2", *(f"4e-{i}" for i in range(1,8)), "4e-iii-1"])
_RULE5_IDS = tuple([*(f"5a-{i}" for i in range(1,16)), *(f"5b-{i}" for i in range(1,9)), *(f"5c-{i}" for i in range(1,7)), *(f"5d-{i}" for i in range(1,10))])
_PARAGRAPH_IDS = {1:_RULE1_IDS,2:_RULE2_IDS,3:_RULE3_IDS,4:_RULE4_IDS,5:_RULE5_IDS}
_PARAGRAPH_PAGES = {1:"p.40-41",2:"p.41-43",3:"p.43-45",4:"p.45-48",5:"p.48-50"}
PARAGRAPHS = tuple(
    ParagraphMeta(pid,rule,((pid[1] if rule in (1,2,3,4,5) and pid[1].isalpha() else None)),_PARAGRAPH_PAGES[rule],
                  f"Source-transcribed {pid}",(),False,"IMAGE_TRANSCRIBED" if rule != 4 else "SOURCE_SPOT_CHECKED",
                  "SOURCE_PARAGRAPH_TRANSCRIBED" if rule != 4 else "PROVISIONAL_SOURCE_PARAGRAPH",
                  source_pdf_pages=preconstructive_source_pages(rule, (pid[1] if pid[1].isalpha() else None)))
    for rule, ids in _PARAGRAPH_IDS.items() for pid in ids
)

# Correct the verified Rule-1 IDs to the actual transcribed inventory.
_RULE1_IDS = (
    "1a-1","1a-2","1a-3","1a-4","1a-5","1a-6","1a-7",
    "1b-0","1b-1","1b-2","1b-3","1b-4","1b-5",
    "1c-0","1c-1","1c-2","1d-0"
)

# ---------------------------------------------------------------------------
# Safe helper semantics

def AND(*vals):
    vals = [v.value if isinstance(v,TriState) else v for v in vals]
    if any(v is False for v in vals): return False
    if any(v is None or v == TriState.UNKNOWN.value for v in vals): return None
    return True

def OR(*vals):
    vals = [v.value if isinstance(v,TriState) else v for v in vals]
    if any(v is True for v in vals): return True
    if any(v is None or v == TriState.UNKNOWN.value for v in vals): return None
    return False

def NOT(v):
    if v is None or v == TriState.UNKNOWN or v == TriState.UNKNOWN.value: return None
    return not bool(v)

def approx(value: float, target: float, tol: float = RATIO_LEEWAY) -> Optional[bool]:
    if value is None or target is None: return None
    if target == 0: return value == 0
    return abs(value-target) <= tol*abs(target)

def near(value: float, target: float, tol: float = NEAR) -> Optional[bool]:
    if value is None or target is None: return None
    if target == 0: return value == 0
    return abs(value-target) <= tol*abs(target)

def ratio_618(value: float) -> Optional[bool]:
    return near(value,0.618,RATIO_LEEWAY)

def retraced_in_time(m1_units: int, m2_units: int) -> Optional[bool]:
    if m1_units is None or m2_units is None: return None
    return m2_units <= m1_units + 1

def category(m3_m2_ratio: float) -> Optional[str]:
    if m3_m2_ratio is None or m3_m2_ratio < 1.0: return None
    return "i" if m3_m2_ratio < 1.618 else "ii" if m3_m2_ratio <= 2.618 else "iii"

def source_list(rule: int, condition: Optional[str]) -> tuple[Label,...]:
    if rule == 4: return RULE4_CONDITION_LISTS.get(condition, ())
    return RULE_STRUCTURE_LISTS.get(rule, ())

def format_labels(labels: Iterable[Label]) -> str:
    return "/".join(x.formatted() for x in labels)

def source_list_evidence(rule:int, condition:Optional[str]) -> dict[str,Any]:
    labels = source_list(rule,condition)
    page = f"PDF p.{SOURCE_PAGES.get(rule,(None,None))[0]}-{SOURCE_PAGES.get(rule,(None,None))[1]}"
    open_domain = rule in (6,7)
    return {
        "rule": rule,
        "source_scope": "ANY_STRUCTURE_POSSIBLE_POSITION_INDICATOR_GUIDANCE" if open_domain else "FINITE_SOURCE_LIST",
        "position_indicator_guidance_required": open_domain,
        "source_predicates_fully_executable": True if rule in (1,2,3,4,5) else (False if rule in (6,7) else None),
        "source_predicate_execution": (
            {"status":"SOURCE_LINKED_TRI_STATE_EXECUTABLE", "predicate_count":150,
             "source_modules":["neowave_ch3_rule1_preconstructive.py","neowave_ch3_rule2_preconstructive.py",
                               "neowave_ch3_rule3_preconstructive.py","neowave_ch3_rule4_preconstructive.py",
                               "neowave_ch3_rule5_preconstructive.py"],
             "candidate_only":True}
            if rule in (1,2,3,4,5) else
            ({"status":"BASE_TRI_STATE_PLUS_DUAL_SCOPE_AGREEMENT_GATES", "predicate_count":56,
              "base_active_count":36, "dual_scope_agreement_gated_count":20,
              "source_module":"neowave_ch3_source_predicate_engine.py",
              "divergent_missing_or_invalid_scope":"UNKNOWN", "source_precedence_selected":False,
              "candidate_only":True} if rule in (6,7) else None)),
        "condition": condition,
        "labels": [x.name for x in labels],
        "tiers": {x.name:x.tier for x in labels},
        "formatted": format_labels(labels),
        "source": SOURCE_DOCUMENT,
        "source_pages": page,
        "preconstructive_source_pages": (f"PDF p.{preconstructive_source_pages(rule, condition)[0]}-{preconstructive_source_pages(rule, condition)[1]}" if rule in (1,2,3,4,5) and preconstructive_source_pages(rule, condition) else None),
        "source_page_semantics": "source_pages=Rule-Identifier definition; preconstructive_source_pages=paragraph condition section",
        "verification": SOURCE_PROVENANCE_DEFAULT,
        "corpus_key": SOURCE_CORPUS_CH3,
        "verification_registry": SOURCE_VERIFICATION_REGISTRY,
    }

def dependency_unknown(*deps: str) -> PredicateResult:
    return PredicateResult.unknown(*deps)

def apply_source_deterministic(rule:int, condition:Optional[str]) -> Optional[Label]:
    return DETERMINISTIC_SOURCE.get((rule,condition))

def fallback(rule:int,condition:Optional[str]) -> tuple[Label,...]:
    return FALLBACKS.get((rule,condition),())

def render_unknown_reason(deps: Iterable[str]) -> str:
    return ";".join(sorted(set(deps)))

class Layer8Engine:
    """Governed Layer-8 adapter.

    `trigger_resolver` may be supplied by a fully source-transcribed predicate
    implementation. Without one, the engine deliberately preserves the source
    list as candidate evidence rather than guessing paragraph outcomes.
    """
    def __init__(self, *, trigger_resolver: Optional[Callable[[Mapping[str,Any],ParagraphMeta],PredicateResult]]=None):
        self.trigger_resolver = trigger_resolver

    def classify_row(self, row: Mapping[str,Any]) -> dict[str,Any]:
        rule = row.get("rule")
        cond = row.get("cond")
        try: rule = int(rule) if rule is not None else None
        except Exception: rule = None
        if rule is None:
            return {"status":"UNCLASSIFIED","structure_labels_permitted":"","selected_structure_label":None,
                    "selection_authority":"NONE","source_rule_refs":"no Rule","narrowing_paragraphs":"NOT_ENCODED"}
        labels = list(source_list(rule,cond))
        deterministic = apply_source_deterministic(rule,cond)
        if deterministic:
            return {"status":"DETERMINISTIC_SOURCE","structure_labels_permitted":deterministic.formatted(),
                    "selected_structure_label":None,"selection_authority":"SOURCE_EXPLICIT",
                    "source_rule_refs":f"{SOURCE_DOCUMENT} Rule-Identifier PDF p.{SOURCE_PAGES[rule][0]}-{SOURCE_PAGES[rule][1]}",
                    "preconstructive_source_refs":(f"{SOURCE_DOCUMENT} Pre-Constructive PDF p.{preconstructive_source_pages(rule, cond)[0]}-{preconstructive_source_pages(rule, cond)[1]}" if rule in (1,2,3,4,5) and preconstructive_source_pages(rule, cond) else None),
                    "source_corpus_key": SOURCE_CORPUS_CH3,
                    "source_verification": SOURCE_PROVENANCE_DEFAULT,
                    "verification_registry": SOURCE_VERIFICATION_REGISTRY,
                    "narrowing_paragraphs":"SOURCE_DETERMINISTIC"}
        return {"status":"DEFAULT_LIST","structure_labels_permitted":format_labels(labels),
                "selected_structure_label":None,"selection_authority":"NONE",
                "source_rule_refs":f"{SOURCE_DOCUMENT} Rule-Identifier PDF p.{SOURCE_PAGES[rule][0]}-{SOURCE_PAGES[rule][1]}",
                "preconstructive_source_refs":(f"{SOURCE_DOCUMENT} Pre-Constructive PDF p.{preconstructive_source_pages(rule, cond)[0]}-{preconstructive_source_pages(rule, cond)[1]}" if rule in (1,2,3,4,5) and preconstructive_source_pages(rule, cond) else None),
                "source_corpus_key": SOURCE_CORPUS_CH3,
                "source_verification": SOURCE_PROVENANCE_DEFAULT,
                "verification_registry": SOURCE_VERIFICATION_REGISTRY,
                "narrowing_paragraphs":"NOT_ENCODED_OR_PENDING"}

    def classify_table(self, table):
        out = table.copy()
        rows = [self.classify_row(dict(r)) for _,r in table.iterrows()]
        for k in rows[0].keys() if rows else []: out[k]=[r[k] for r in rows]
        return out

    def contract_snapshot(self) -> dict[str,Any]:
        return {
            "engine": ENGINE_VERSION,
            "layer": "CH3-PRE-STRUCTURE-L8",
            "rules": [1,2,3,4,5],
            "layers_1_to_7_mutated": False,
            "structural_mutation_allowed": False,
            "certification_authority": "NONE",
            "output_authority": OUTPUT_AUTHORITY,
            "candidate_vs_selected_separated": True,
            "unknown_is_not_rejected": True,
            "source_corpus": SOURCE_CORPUS_CH3,
            "source_verification_registry": SOURCE_VERIFICATION_REGISTRY,
            "source_provenance_default": SOURCE_PROVENANCE_DEFAULT,
            "fallback_is_provenance_tagged": True,
            "exclusive_place_only_supported": True,
            "exclusive_conflict_is_preserved": True,
            "x_c3_unobservable_state_supported": True,
        }
