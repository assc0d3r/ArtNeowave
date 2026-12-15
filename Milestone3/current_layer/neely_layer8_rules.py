"""Source-facing Rule 1-5 Layer-8 paragraph registry and safe merge semantics.

This is intentionally a separate module from L1-L7. It provides the common
operations needed by source-transcribed Rule 1-5 implementations without
allowing candidate evidence to mutate certification state.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional
from neely_preconstructive import Label, EvidenceType, SelectionAuthority, TriState, format_labels

@dataclass
class Operation:
    op: str
    label: Optional[str] = None
    tier: Optional[str] = None
    target: str = "m1"
    condition: Optional[str] = None

@dataclass
class ParagraphEvaluation:
    paragraph_id: str
    trigger_status: str
    labels_applied: list[Label] = field(default_factory=list)
    labels_possible: list[Label] = field(default_factory=list)
    drops_uncertain: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    unknown_dependencies: list[str] = field(default_factory=list)
    exclusive: bool = False
    evidence_type: str = EvidenceType.PARAGRAPH.value


def execute_paragraph(paragraph_id:str, trigger:TriState, place:Iterable[Label]=(), *,
                      exclusive:bool=False, unknown_dependencies:Iterable[str]=(),
                      warnings:Iterable[str]=(), notes:Iterable[str]=[]) -> ParagraphEvaluation:
    if trigger == TriState.TRUE:
        return ParagraphEvaluation(paragraph_id,"APPLIES",list(place),[],[],list(warnings),list(notes),[],exclusive)
    if trigger == TriState.FALSE:
        return ParagraphEvaluation(paragraph_id,"REJECTED",[],[],[],[],[],[],exclusive)
    return ParagraphEvaluation(paragraph_id,"UNDETERMINED",[],list(place),[],list(warnings),list(notes),list(unknown_dependencies),exclusive,EvidenceType.POSSIBLE.value)


def merge_results(results:Iterable[ParagraphEvaluation], *, fallback:Iterable[Label]=()) -> dict[str,Any]:
    results=list(results)
    applying=[r for r in results if r.trigger_status=="APPLIES"]
    unknown=[r for r in results if r.trigger_status=="UNDETERMINED"]
    exclusive=[r for r in applying if r.exclusive]
    applied:dict[str,Label]={}; possible:dict[str,Label]={}
    for r in exclusive or applying:
        for lab in r.labels_applied: applied[lab.name]=lab
    if exclusive:
        exclusive_sets=[frozenset(x.name for x in r.labels_applied) for r in exclusive]
        conflict=len(set(exclusive_sets))>1
        for r in applying:
            if not r.exclusive:
                for lab in r.labels_applied:
                    if lab.name not in applied: possible.setdefault(lab.name,lab)
    else:
        conflict=False
        for r in applying:
            for lab in r.labels_applied: applied[lab.name]=lab
    for r in applying:
        for lab in r.labels_possible:
            if lab.name not in applied: possible.setdefault(lab.name,lab)
    for r in unknown:
        for lab in r.labels_possible:
            if lab.name not in applied: possible.setdefault(lab.name,lab)
    fallback_used=False
    if not applied and not unknown and not exclusive:
        f=list(fallback)
        if f:
            applied={x.name:x for x in f}
            fallback_used=True
    return {
        "labels_applied":format_labels(applied.values()),
        "labels_possible":format_labels(possible.values()),
        "selection_status":"EXCLUSIVE_CONFLICT" if conflict else ("FALLBACK" if fallback_used else "EVIDENCE_ONLY"),
        "selection_authority":SelectionAuthority.NONE.value,
        "exclusive_applied":bool(exclusive),
        "exclusive_conflict":conflict,
        "fallback_used":fallback_used,
        "pc_applies":",".join(r.paragraph_id for r in applying),
        "pc_undetermined":",".join(r.paragraph_id for r in unknown),
        "unknown_dependencies":";".join(sorted({d for r in results for d in r.unknown_dependencies})),
        "drops_uncertain":";".join(sorted({d for r in results for d in r.drops_uncertain})),
        "warnings":"; ".join(x for r in results for x in r.warnings),
        "notes":"; ".join(x for r in results for x in r.notes),
        "evidence_type":EvidenceType.FALLBACK.value if fallback_used else EvidenceType.PARAGRAPH.value,
    }
