#!/usr/bin/env python3
"""NEOWAVE Structural Certification Gate SCG-1.2.

Fail-closed certification layer for canonical NEOWAVE structure. It never creates,
repairs, or mutates wave counts. It only evaluates whether supplied structural
work is sufficiently evidenced to be locked, named, or kept provisional.
"""
from __future__ import annotations

import math
import re
import json
import importlib.util
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional

SCG_VERSION = "SCG-1.2"

HERE = Path(__file__).resolve().parent
NRVE_PATH = HERE / "NEOWAVE_NUMERIC_RULE_VERIFICATION_ENGINE_V2.py"

def _load_nrve():
    if not NRVE_PATH.exists():
        raise FileNotFoundError(NRVE_PATH)
    spec=importlib.util.spec_from_file_location("neowave_nrve20", NRVE_PATH)
    mod=importlib.util.module_from_spec(spec)
    import sys
    sys.modules["neowave_nrve20"] = mod
    spec.loader.exec_module(mod)
    return mod


CORE_FAMILIES = {
    "pre_construction": ("pre-construct", "preconstruct", "pre construction", "monowave construction"),
    "retracement_rule_identifier": ("retracement", "rule identifier", "rule-identifier", "rule_identifier", "transformation"),
    "proportion": ("proportion",),
    "neutrality": ("neutrality", "neutral"),
    "observation": ("observation",),
    "equality": ("equality", "equal"),
    "alternation": ("alternation", "alteration"),
    "overlap": ("overlap",),
    "extension": ("extension", "extended"),
    "logic": ("logic", "reverse logic"),
    "post_pattern_confirmation": ("post_confirmation", "post confirmation", "post-pattern", "post pattern", "confirmation"),
}

PASS_STATES = {"PASS", "PASSED", "VALID", "SATISFIED", "SUPPORTING", "CONFIRMED"}
FAIL_STATES = {"FAIL", "FAILED", "REJECT", "REJECTED", "VIOLATED", "INVALID"}
UNTESTABLE_STATES = {"UNTESTABLE", "UNKNOWN", "NOT_EVALUATED", "UNRESOLVED", "INSUFFICIENT_DATA", "DEPENDENCY_MISSING"}
NA_STATES = {"NOT_APPLICABLE", "N/A", "NA"}


def _scenario_list(s: Mapping[str, Any]):
    rows = s.get("scenarios") or s.get("scenario_registry") or s.get("hypotheses") or []
    if isinstance(rows, Mapping):
        out=[]
        for sid,row in rows.items():
            if isinstance(row, Mapping):
                x=dict(row); x.setdefault("id",sid); out.append(x)
        return out
    return [dict(x) for x in rows if isinstance(x, Mapping)] if isinstance(rows,list) else []


def _primary(scenarios):
    for x in scenarios:
        if str(x.get("classification","")).upper()=="PRIMARY": return x
    for x in scenarios:
        if str(x.get("rank", ""))=="1": return x
    return scenarios[0] if scenarios else {}


def _norm_severity(row: Mapping[str, Any]) -> str:
    raw=" ".join(str(row.get(k,"")) for k in ("severity","rule_status","status")).lower()
    if "hard" in raw: return "HARD"
    if "major" in raw: return "MAJOR"
    if "support" in raw or "soft" in raw: return "SUPPORTING"
    if "unresolved" in raw: return "UNRESOLVED"
    return "UNSPECIFIED"


def _norm_result(row: Mapping[str, Any]) -> str:
    raw=str(row.get("result", row.get("state", row.get("status", "")))).strip().upper().replace(" ","_")
    if raw in PASS_STATES: return "PASS"
    if raw in FAIL_STATES: return "FAIL"
    if raw in UNTESTABLE_STATES: return "UNTESTABLE"
    if raw in NA_STATES: return "NOT_APPLICABLE"
    if raw in {"", "NONE"}: return "NOT_EVALUATED"
    return raw


def _collect_rules(s: Mapping[str, Any], scenarios):
    out=[]
    top=s.get("rule_ledger") or s.get("rules") or []
    if isinstance(top,list):
        for r in top:
            if isinstance(r,Mapping): out.append(dict(r))
    for sc in scenarios:
        sid=str(sc.get("id") or sc.get("scenario_id") or "")
        checks=sc.get("rule_checks") or sc.get("rules") or []
        if isinstance(checks,list):
            for r in checks:
                if isinstance(r,Mapping):
                    x=dict(r); x.setdefault("scenario_id",sid); out.append(x)
    return out


def _row_family(row: Mapping[str, Any]) -> str:
    direct=str(row.get("family") or row.get("category") or "").lower().replace("-","_").replace(" ","_")
    aliases={
        "structure_series":"pre_construction",
        "hard_price":"retracement_rule_identifier",
        "degree_complexity":"proportion",
        "alternation":"alternation",
        "post_confirmation":"post_pattern_confirmation",
    }
    if direct in CORE_FAMILIES: return direct
    if direct in aliases: return aliases[direct]
    blob=" ".join(str(row.get(k,"")) for k in ("family","category","rule_id","id","label","evidence")).lower()
    for fam, needles in CORE_FAMILIES.items():
        if any(n in blob for n in needles): return fam
    return "other"


def _levels(s: Mapping[str, Any], *, finalized_only: bool = False):
    for k in ("finalized_structural_levels","finalized_levels"):
        v=s.get(k)
        if isinstance(v,Mapping):
            if isinstance(v.get("levels"),Mapping): return dict(v["levels"])
            return dict(v)
    sm=s.get("level_state_machine")
    if isinstance(sm,Mapping) and isinstance(sm.get("levels"),Mapping):
        state=str(sm.get("current_state") or sm.get("state") or "").upper()
        if not finalized_only or state in {"FINALIZED","CERTIFIED","LOCK_READY","LOCKED"}: return dict(sm["levels"])
    return {}


def _workflow(s: Mapping[str, Any]) -> Mapping[str, Any]:
    w=s.get("workflow")
    return w if isinstance(w,Mapping) else {}


def _bounded_untestable(row: Mapping[str, Any]) -> bool:
    # Untestable is only acceptable when the record explicitly states why and what it limits.
    evidence=str(row.get("evidence") or row.get("reason") or row.get("notes") or "").strip()
    return len(evidence) >= 20


def certify(structural: Optional[Mapping[str, Any]], manifest: Optional[Mapping[str, Any]]=None) -> Dict[str, Any]:
    s=dict(structural or {})
    if not s:
        numeric_verification=_load_nrve().verify(s)
        return {
            "engine":SCG_VERSION,"status":"BLOCKED_NO_CANONICAL_STRUCTURE",
            "final_structural_lock_permitted":False,"named_pattern_lock_permitted":False,
            "primary_scenario_id":None,"family_states":{},"hard_failures":[],
            "unbounded_untestable":[],"missing":["canonical_structural_state"],
            "block_reasons":["canonical_structural_state"],
            "finalized_structural_levels_present":False,
            "numeric_rule_verification":numeric_verification,
            "structural_mutation_allowed":False,
        }

    scenarios=_scenario_list(s); primary=_primary(scenarios); primary_id=str(primary.get("id") or primary.get("scenario_id") or "P1") if primary else None
    rules=_collect_rules(s,scenarios); levels=_levels(s); finalized_levels=_levels(s, finalized_only=True); levels_present=bool(levels); finalized_levels_present=bool(finalized_levels); w=_workflow(s)
    numeric_verification=_load_nrve().verify(s)
    missing=[]
    if not scenarios: missing.append("scenario_registry_or_hypotheses")
    if not rules: missing.append("rule_ledger_or_rule_checks")
    if not finalized_levels_present: missing.append("finalized_structural_levels")

    next_evidence=s.get("next_required_evidence") or s.get("next_evidence") or s.get("next_required_evidence_engine")
    if next_evidence in (None,"",[],{}): missing.append("next_required_evidence")

    mtf_state=w.get("multi_timeframe_confirmed")
    levels_state=w.get("levels_finalized")
    workflow_block=[]
    if mtf_state is False: workflow_block.append("multi_timeframe_not_confirmed")
    if levels_state is False: workflow_block.append("levels_not_finalized")

    manifest_status=str((manifest or {}).get("status", "UNKNOWN")).upper()
    provisional_data="PROVISIONAL" in manifest_status
    data_block=manifest_status.startswith("BLOCKED") or manifest_status.startswith("FAILED")

    family_rows={k:[] for k in CORE_FAMILIES}
    hard_failures=[]; major_failures=[]; unbounded_untestable=[]; bounded_untestable=[]
    for r in rules:
        sid=str(r.get("scenario_id", ""))
        applies=sid in {"", "ALL", "PRIMARY", str(primary_id)}
        if not applies: continue
        fam=_row_family(r); result=_norm_result(r); sev=_norm_severity(r)
        if fam in family_rows: family_rows[fam].append({"id":r.get("rule_id") or r.get("id"),"result":result,"severity":sev,"evidence":r.get("evidence") or r.get("reason")})
        if result=="FAIL" and sev=="HARD": hard_failures.append(str(r.get("rule_id") or r.get("id") or fam))
        elif result=="FAIL" and sev=="MAJOR": major_failures.append(str(r.get("rule_id") or r.get("id") or fam))
        if result=="UNTESTABLE" and sev in {"HARD","MAJOR","UNRESOLVED"}:
            item=str(r.get("rule_id") or r.get("id") or fam)
            (bounded_untestable if _bounded_untestable(r) else unbounded_untestable).append(item)

    explicit_family=s.get("rule_family_status") or s.get("rule_family_ledger") or {}
    family_states={}
    missing_families=[]
    for fam,rows in family_rows.items():
        explicit=None
        if isinstance(explicit_family,Mapping): explicit=explicit_family.get(fam)
        ex=str(explicit or "").upper().replace(" ","_")
        results=[x["result"] for x in rows]
        if ex in NA_STATES: state="NOT_APPLICABLE"
        elif "FAIL" in results: state="FAIL"
        elif rows and all(x in {"PASS","NOT_APPLICABLE"} for x in results): state="PASS"
        elif rows and any(x=="PASS" for x in results) and any(x=="UNTESTABLE" for x in results): state="PASS_WITH_BOUNDED_UNTESTABLE" if all((x["result"]!="UNTESTABLE" or len(str(x.get("evidence") or ""))>=20) for x in rows) else "UNTESTABLE_UNBOUNDED"
        elif rows and all(x in {"UNTESTABLE","NOT_EVALUATED"} for x in results): state="BOUNDED_UNTESTABLE" if all(len(str(x.get("evidence") or ""))>=20 for x in rows) else "UNTESTABLE_UNBOUNDED"
        elif rows: state="PARTIAL"
        else:
            if ex in {"PASS","PASSED"}: state="PASS"
            elif ex in {"UNTESTABLE","BOUNDED_UNTESTABLE"}: state="BOUNDED_UNTESTABLE"
            else: state="MISSING"
        if state=="MISSING": missing_families.append(fam)
        family_states[fam]={"state":state,"rules":rows}

    # R1-R7 transformation coverage is separately visible and cannot be inferred from count labels.
    blob="\n".join(str(x) for x in [r.get("rule_id") or r.get("id") or "" for r in rules])
    rids=sorted(set(re.findall(r"\bR([1-7])(?:[a-z](?:\([ivx]+\))?)?\b", blob, flags=re.I)))
    rid_coverage=round(100*len(rids)/7,1)

    family_fail=[k for k,v in family_states.items() if v["state"] in {"FAIL","UNTESTABLE_UNBOUNDED"}]
    # Missing families do not automatically invalidate an UNKNOWN/UNNAMED developing formation,
    # but they do prevent named-pattern certification and final lock until explicitly resolved/NA/UT.
    pattern=str(primary.get("pattern_family") or primary.get("label") or "").lower() if primary else ""
    is_unknown_pattern=any(x in pattern for x in ("unknown","unresolved","unnamed","developing complex"))

    block_reasons=[]
    if missing: block_reasons.extend(missing)
    if workflow_block: block_reasons.extend(workflow_block)
    if data_block: block_reasons.append("market_data_manifest_blocked")
    if hard_failures: block_reasons.append("hard_rule_failure")
    if unbounded_untestable: block_reasons.append("unbounded_hard_or_major_untestable")
    if family_fail: block_reasons.append("rule_family_failure")
    if missing_families: block_reasons.append("rule_family_coverage_incomplete")
    if provisional_data: block_reasons.append("provisional_market_data_authority")
    if numeric_verification.get("mismatches"):
        block_reasons.append("numeric_rule_computed_mismatch")
    if numeric_verification.get("hard_major_unverified"):
        block_reasons.append("hard_or_major_numeric_claim_unverified")

    final_lock = not bool(block_reasons)
    named_pattern = final_lock and not major_failures and not bounded_untestable and not is_unknown_pattern
    if hard_failures or data_block or workflow_block:
        status="BLOCKED"
    elif final_lock:
        status="CERTIFIED"
    else:
        status="PROVISIONAL"

    evaluated=sum(1 for v in family_states.values() if v["state"]!="MISSING")
    passed=sum(1 for v in family_states.values() if v["state"] in {"PASS","NOT_APPLICABLE","BOUNDED_UNTESTABLE","PASS_WITH_BOUNDED_UNTESTABLE"})
    coverage=round(100*evaluated/len(CORE_FAMILIES),1)
    acceptable=round(100*passed/len(CORE_FAMILIES),1)

    return {
        "engine":SCG_VERSION,
        "status":status,
        "primary_scenario_id":primary_id,
        "primary_pattern_family":primary.get("pattern_family") or primary.get("label") if primary else None,
        "levels_present":levels_present,
        "finalized_structural_levels_present":finalized_levels_present,
        "finalized_structural_levels_sha256": __import__("hashlib").sha256(json.dumps(finalized_levels,sort_keys=True,default=str,separators=(",",":")).encode()).hexdigest(),
        "final_structural_lock_permitted":final_lock,
        "named_pattern_lock_permitted":named_pattern,
        "family_coverage_pct":coverage,
        "acceptable_family_coverage_pct":acceptable,
        "rule_identifier_R1_R7_coverage_pct":rid_coverage,
        "R_identifiers_detected":rids,
        "family_states":family_states,
        "hard_failures":hard_failures,
        "major_failures":major_failures,
        "bounded_untestable":bounded_untestable,
        "unbounded_untestable":unbounded_untestable,
        "missing_families":missing_families,
        "missing":missing,
        "workflow_blocks":workflow_block,
        "manifest_status":manifest_status,
        "block_reasons":block_reasons,
        "numeric_rule_verification":numeric_verification,
        "certification_semantics":"Evidence + independent arithmetic certification gate; not probability of correctness or profit. DSEE supplies deterministic preconstruction evidence, while canonical wave labels/pattern interpretation remain upstream.",
        "structural_mutation_allowed":False,
    }


if __name__=="__main__":
    import json,sys
    print(json.dumps(certify(json.load(sys.stdin)), indent=2))
