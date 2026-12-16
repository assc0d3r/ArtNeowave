#!/usr/bin/env python3
"""Digest-pinned closed Chapter 12 rule, locator and applicability registry."""
from __future__ import annotations
import hashlib, json, math
from pathlib import Path
from typing import Any, Mapping

REGISTRY_SCHEMA = "CH12_CLOSED_RULE_REGISTRY_1_6"
REGISTRY_ID = "NEOWAVE_MASTER_BIBLE_V2_CHAPTER_12_CLOSED_RULE_REGISTRY"
REGISTRY_VERSION = "1.6"
REGISTRY_RELATIVE_PATH = "neowave-corpus/ch12_closed_rule_registry_1_6.json"
PINNED_REGISTRY_SHA256 = "ad44cea6fc601f855f5067257bc4e7f356b208378d5f5e9ecd6ada353e9b9836"
PINNED_SOURCE_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0cbd1041d8fe1787437c5c4585"

def _sha(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _unique_object_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"DUPLICATE_JSON_KEY:{key}")
        out[key] = value
    return out

def _load() -> tuple[dict[str, Any], str]:
    path = Path(__file__).resolve().parents[2] / REGISTRY_RELATIVE_PATH
    raw = path.read_bytes()
    actual = _sha(raw)
    if actual != PINNED_REGISTRY_SHA256:
        raise RuntimeError(f"CH12_RULE_REGISTRY_DIGEST_MISMATCH:{actual}")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object_pairs)
    except Exception as exc:
        raise RuntimeError(f"CH12_RULE_REGISTRY_JSON_INVALID:{type(exc).__name__}:{exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != REGISTRY_SCHEMA:
        raise RuntimeError("CH12_RULE_REGISTRY_SCHEMA_INVALID")
    if data.get("registry_id") != REGISTRY_ID or data.get("registry_version") != REGISTRY_VERSION:
        raise RuntimeError("CH12_RULE_REGISTRY_IDENTITY_INVALID")
    required_root = {"schema","registry_id","registry_version","chapter","source","authority","sections","source_locators","rules","special_obligations","applicability_predicates"}
    if set(data) != required_root:
        raise RuntimeError("CH12_RULE_REGISTRY_ROOT_KEYS_INVALID")
    source = data.get("source") if isinstance(data.get("source"), Mapping) else {}
    if source.get("source_pdf_sha256") != PINNED_SOURCE_SHA256 or source.get("page_count") != 513:
        raise RuntimeError("CH12_RULE_REGISTRY_SOURCE_IDENTITY_INVALID")
    if data.get("chapter") != 12:
        raise RuntimeError("CH12_RULE_REGISTRY_CHAPTER_INVALID")
    rules, locators, sections, predicates = (data.get("rules"), data.get("source_locators"), data.get("sections"), data.get("applicability_predicates"))
    if not all(isinstance(x, dict) and x for x in (rules, locators, sections, predicates)):
        raise RuntimeError("CH12_RULE_REGISTRY_COLLECTIONS_INVALID")
    if data.get("authority", {}).get("registry_is_closed") is not True:
        raise RuntimeError("CH12_RULE_REGISTRY_NOT_CLOSED")
    if data.get("authority", {}).get("caller_source_reference_authority") is not False:
        raise RuntimeError("CH12_CALLER_SOURCE_REFERENCE_AUTHORITY_ENABLED")
    if data.get("authority", {}).get("caller_not_applicable_authority") is not False:
        raise RuntimeError("CH12_CALLER_NA_AUTHORITY_ENABLED")
    for lid, locator in locators.items():
        if not isinstance(locator, Mapping) or locator.get("locator_id") != lid:
            raise RuntimeError(f"CH12_RULE_LOCATOR_ID_MISMATCH:{lid}")
        locator_copy = dict(locator); declared = locator_copy.pop("locator_sha256", None)
        if declared != _sha(_canonical(locator_copy)):
            raise RuntimeError(f"CH12_RULE_LOCATOR_HASH_MISMATCH:{lid}")
        if locator.get("source_pdf_sha256") != PINNED_SOURCE_SHA256:
            raise RuntimeError(f"CH12_RULE_LOCATOR_SOURCE_MISMATCH:{lid}")
        pages = locator.get("physical_pdf_pages")
        if locator.get("status") == "VERIFIED_SECTION_SPAN":
            if not isinstance(pages, list) or not pages or any(isinstance(p, bool) or not isinstance(p, int) or p < 1 or p > 513 for p in pages):
                raise RuntimeError(f"CH12_RULE_LOCATOR_PAGES_INVALID:{lid}")
            if pages != list(range(min(pages), max(pages)+1)):
                raise RuntimeError(f"CH12_RULE_LOCATOR_PAGES_NOT_CONTIGUOUS:{lid}")
        elif locator.get("status") == "UNRESOLVED":
            if pages != [] or locator.get("printed_pages") is not None:
                raise RuntimeError(f"CH12_UNRESOLVED_LOCATOR_HAS_PAGES:{lid}")
        else:
            raise RuntimeError(f"CH12_RULE_LOCATOR_STATUS_INVALID:{lid}")
    allowed_predicate_kinds = {
        "ALWAYS","MW_MEASUREMENT","MW_IDENTITY","NONEMPTY_FAMILY","FAMILY_IN",
        "EXTENSION_AND_FAMILY","EMULATION_BRANCH","TRIANGULAR_BOOLEAN_TRUE",
        "TRIANGULAR_POSITIVE_INTEGER","EXTENSION_IN","ENDPOINTS_WITH_FAMILY",
        "MW_EXTENSION","MW_SEALED_CLASSIFICATION","RUNNING_DOUBLE_THREE","EMULATION_SCOPE",
        "EMULATION_CASE","REVERSE_LOGIC",
    }
    for pid, predicate in predicates.items():
        if not isinstance(predicate, Mapping) or predicate.get("kind") not in allowed_predicate_kinds:
            raise RuntimeError(f"CH12_APPLICABILITY_PREDICATE_INVALID:{pid}")
    for rid, rule in rules.items():
        if not isinstance(rule, Mapping) or rule.get("rule_id") != rid:
            raise RuntimeError(f"CH12_RULE_IDENTITY_INVALID:{rid}")
        if rule.get("section") not in sections:
            raise RuntimeError(f"CH12_RULE_SECTION_INVALID:{rid}")
        if rule.get("source_locator_id") not in locators:
            raise RuntimeError(f"CH12_RULE_LOCATOR_MISSING:{rid}")
        pid = rule.get("applicability_id")
        if not isinstance(pid, str) or not pid.strip() or pid not in predicates or rule.get("applicability_predicate_id") != pid:
            raise RuntimeError(f"CH12_RULE_APPLICABILITY_NOT_CLOSED:{rid}")
        if not isinstance(rule.get("allowed_results"), list) or not rule["allowed_results"] or len(set(rule["allowed_results"])) != len(rule["allowed_results"]):
            raise RuntimeError(f"CH12_RULE_RESULT_ALPHABET_INVALID:{rid}")
        if not isinstance(rule.get("allowed_severities"), list) or not rule["allowed_severities"] or len(set(rule["allowed_severities"])) != len(rule["allowed_severities"]):
            raise RuntimeError(f"CH12_RULE_SEVERITY_ALPHABET_INVALID:{rid}")
    for section, spec in sections.items():
        if not isinstance(spec, Mapping) or spec.get("source_locator_id") not in locators:
            raise RuntimeError(f"CH12_SECTION_LOCATOR_MISSING:{section}")
    return data, actual

REGISTRY, REGISTRY_SHA256 = _load()
RULES = REGISTRY["rules"]
LOCATORS = REGISTRY["source_locators"]
SECTIONS = REGISTRY["sections"]
PREDICATES = REGISTRY["applicability_predicates"]


def rule_entry(rule_id: Any) -> dict[str, Any] | None:
    if not isinstance(rule_id, str): return None
    value = RULES.get(rule_id)
    return dict(value) if isinstance(value, Mapping) else None

def locator_entry(locator_id: str) -> dict[str, Any]:
    value = LOCATORS.get(locator_id)
    if not isinstance(value, Mapping): raise KeyError(f"CH12_SOURCE_LOCATOR_UNKNOWN:{locator_id}")
    return dict(value)

def source_object(locator_id: str) -> dict[str, Any]:
    loc = locator_entry(locator_id); printed = loc.get("printed_pages")
    source_reference = f"MASTER_BIBLE_V2:CH12:{printed}" if printed else f"UNRESOLVED:MASTER_BIBLE_V2:CH12:{locator_id}"
    return {"authority":"MASTER_BIBLE_CH12","source_reference":source_reference,
        "source_title":loc.get("source_title"),"source_pdf_sha256":loc.get("source_pdf_sha256"),
        "source_locator_id":locator_id,"locator_sha256":loc.get("locator_sha256"),
        "printed":printed,"pdf_pages":list(loc.get("physical_pdf_pages") or []),
        "locator_status":loc.get("status"),"locator_scope":loc.get("locator_scope"),
        "locator_attestation":loc.get("attestation"),"registry_id":REGISTRY_ID,
        "registry_version":REGISTRY_VERSION,"registry_sha256":REGISTRY_SHA256}

def registry_attestation(rule_id: str) -> dict[str, Any]:
    entry = rule_entry(rule_id)
    if entry is None: raise KeyError(f"CH12_RULE_ID_NOT_REGISTERED:{rule_id}")
    return {"registry_id":REGISTRY_ID,"registry_version":REGISTRY_VERSION,"registry_sha256":REGISTRY_SHA256,
        "rule_id":rule_id,"section":entry["section"],"source_locator_id":entry["source_locator_id"],
        "locator_sha256":LOCATORS[entry["source_locator_id"]]["locator_sha256"],
        "applicability_id":entry["applicability_id"],"implementation_status":entry["implementation_status"]}

def section_source(section: str) -> dict[str, Any]:
    spec=SECTIONS.get(section)
    if not isinstance(spec, Mapping): raise KeyError(f"CH12_SECTION_NOT_REGISTERED:{section}")
    source=source_object(str(spec["source_locator_id"]))
    source["section"]=section
    source["section_implementation_status"]=spec.get("implementation_status")
    source["section_completeness_effect"]=spec.get("completeness_effect")
    return source

def _family(candidate: Mapping[str, Any]) -> str:
    raw = candidate.get("pattern_family", candidate.get("family", ""))
    key = str(raw).strip().upper().replace(" ", "_").replace("-", "_")
    if key in {"IMPULSION","IMPULSIVE","TRENDING_IMPULSE","TERMINAL_IMPULSE"}: return "IMPULSE"
    if "TRIANGLE" in key: return "TRIANGLE"
    if key in {"ZIG_ZAG"}: return "ZIGZAG"
    if key in {"EXPANDED_FLAT","RUNNING_FLAT","REGULAR_FLAT"}: return "FLAT"
    aliases = {
        "DOUBLE_COMBINATION_FLAT_START": "DOUBLE_FLAT",
        "TRIPLE_COMBINATION_FLAT_START": "TRIPLE_FLAT",
        "DOUBLE_COMBINATION_ZIGZAG_START": "DOUBLE_ZIGZAG",
        "TRIPLE_COMBINATION_ZIGZAG_START": "TRIPLE_ZIGZAG",
    }
    return aliases.get(key, key)

def _extension(candidate: Mapping[str, Any]) -> str:
    raw = str(candidate.get("extension", "")).strip().upper().replace(" ", "_").replace("-", "_")
    aliases = {"WAVE1":"1ST","1ST_WAVE":"1ST","WAVE_1":"1ST","FIRST":"1ST","FIRST_WAVE":"1ST","1":"1ST",
               "WAVE3":"3RD","3RD_WAVE":"3RD","WAVE_3":"3RD","THIRD":"3RD","THIRD_WAVE":"3RD","3":"3RD",
               "WAVE5":"5TH","5TH_WAVE":"5TH","WAVE_5":"5TH","FIFTH":"5TH","FIFTH_WAVE":"5TH","5":"5TH",
               "DOUBLE_EXTENSION":"DOUBLE"}
    return aliases.get(raw, raw)

def _endpoints(candidate: Mapping[str, Any]) -> dict[str, Any]:
    eps = candidate.get("endpoints")
    if isinstance(eps, Mapping): return {str(k).lower().replace("wave-", "").replace("wave", ""):v for k,v in eps.items()}
    if isinstance(eps, list):
        result={}
        for p in eps:
            if isinstance(p, Mapping):
                label=str(p.get("label","")).lower().replace("wave-","").replace("wave","")
                if label: result[label]=p
        return result
    return {}

def _valid_endpoint(value: Any) -> bool:
    if not isinstance(value, Mapping): return False
    x=value.get("index", value.get("bar_index", value.get("x")))
    y=value.get("price", value.get("y"))
    return (isinstance(x,(int,float)) and not isinstance(x,bool) and isinstance(y,(int,float)) and not isinstance(y,bool)
            and math.isfinite(float(x)) and math.isfinite(float(y)))

def applicability_error(applicability_id: str, candidate: Any, evidence: Any,
                         result: str, missing_waves_result: Any = None) -> str | None:
    """Recompute applicability from the candidate; never trust its declaration."""
    if not isinstance(candidate, Mapping) or not isinstance(evidence, Mapping): return "APPLICABILITY_CONTEXT_NOT_OBJECT"
    pred=PREDICATES.get(applicability_id)
    if not isinstance(pred, Mapping): return f"APPLICABILITY_PREDICATE_UNKNOWN:{applicability_id}"
    kind=pred.get("kind"); fam=_family(candidate); ext=_extension(candidate); eps=_endpoints(candidate)
    allowed_families=set(pred.get("families") or [])
    alleged=str(candidate.get("alleged_pattern", "")).strip().upper().replace(" ", "_")
    def mw(): return missing_waves_result if isinstance(missing_waves_result, Mapping) else {}
    if kind == "ALWAYS": return None
    if kind == "NONEMPTY_FAMILY": return None if fam else "CANDIDATE_PATTERN_FAMILY_MISSING"
    if kind == "FAMILY_IN": return None if fam in allowed_families else f"CANDIDATE_FAMILY_OUTSIDE_APPLICABILITY:{fam}"
    if kind == "EXTENSION_AND_FAMILY":
        return None if fam == pred.get("family") and ext in set(pred.get("extensions") or []) else f"CANDIDATE_EXTENSION_CLASS_MISMATCH:{fam}:{ext}"
    if kind == "EXTENSION_IN": return None if ext in set(pred.get("extensions") or []) else f"CANDIDATE_EXTENSION_MISMATCH:{ext}"
    if kind == "ENDPOINTS_WITH_FAMILY":
        if fam != pred.get("family"): return f"CANDIDATE_FAMILY_MISMATCH:{fam}"
        missing=[key for key in pred.get("endpoints", []) if not _valid_endpoint(eps.get(key))]
        # Missing geometry is an ordinary UNTESTABLE evidence state when no
        # authenticated measured path exists. It is not a forged PASS; a claimed
        # PASS with missing endpoints remains a schema block.
        if missing and result == "UNTESTABLE" and evidence.get("measurement_authority") == "NONE": return None
        return f"REQUIRED_ENDPOINTS_MISSING_OR_INVALID:{','.join(missing)}" if missing else None
    if kind == "RUNNING_DOUBLE_THREE":
        ctx=candidate.get("running_double_three")
        eps=_endpoints(candidate)
        if fam != "IMPULSE": return f"RUNNING_DOUBLE_THREE_FAMILY_NOT_IMPULSE:{fam}"
        missing=[key for key in ("0","1","2","3") if not _valid_endpoint(eps.get(key))]
        if missing and result == "UNTESTABLE" and evidence.get("measurement_authority") == "NONE": return None
        if missing: return f"RUNNING_DOUBLE_THREE_REQUIRED_ENDPOINTS_MISSING:{','.join(missing)}"
        if not isinstance(ctx, Mapping): return "RUNNING_DOUBLE_THREE_CONTEXT_MISSING"
        if not any(ctx.get(k) is not None for k in ("corrective_phase_breaks_0_2","advance_sustained_as_wave3")):
            return "RUNNING_DOUBLE_THREE_TRIGGER_FIELDS_ABSENT"
        pairs=(("corrective_phase_breaks_0_2","corrective_phase_breaks_0_2"),("advance_sustained_as_wave3","advance_sustained_as_wave3"),("wave2_wave4_alternation","lack_of_alternation_support"))
        for src,dst in pairs:
            v=ctx.get(src)
            want=(v is False) if src=="wave2_wave4_alternation" and v is not None else v
            if evidence.get(dst) != want: return f"RUNNING_DOUBLE_THREE_EVIDENCE_MISMATCH:{dst}"
        return None
    if kind == "EMULATION_CASE":
        ctx = candidate.get("__ch12_market_context") if isinstance(candidate.get("__ch12_market_context"), Mapping) else {}
        if ctx.get("status") != "EVIDENCE_VERIFIED":
            if result == "UNTESTABLE" and evidence.get("measurement_authority") == "NONE":
                return None
            return "EMULATION_CASE_WITHOUT_AUTHENTICATED_MARKET_CONTEXT"
        case = pred.get("case")
        raw_family = str(ctx.get("pattern_family", "")).strip().upper().replace(" ", "_").replace("-", "_")
        fam = _family({"pattern_family": ctx.get("pattern_family")})
        ext = _normalize_extension_value(ctx.get("extension"))
        applies = {
            "DOUBLE_FAILURE_VS_TRIANGLE": raw_family in {"DOUBLE_FAILURE", "DOUBLE_FAILURE_CORRECTION"},
            "DOUBLE_FLAT_EMULATES_IMPULSE": raw_family == "DOUBLE_FLAT",
            "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE": raw_family in {"DOUBLE_ZIGZAG", "TRIPLE_ZIGZAG", "DOUBLE_COMBINATION_ZIGZAG_START"},
            "TRIPLE_COMBINATION_EMULATES_IMPULSE": raw_family in {"TRIPLE_COMBINATION", "TRIPLE_COMBINATION_CORRECTION", "TRIPLE_COMBINATION_ZIGZAG_START", "TRIPLE_COMBINATION_FLAT_START"},
            "EXT1_MISSING_W4_EMULATES_ZIGZAG": fam in {"IMPULSE", "TERMINAL_IMPULSE"} and ext == "1ST",
            "EXT5_MISSING_W2_EMULATES_ZIGZAG": fam in {"IMPULSE", "TERMINAL_IMPULSE"} and ext == "5TH",
        }.get(case, False)
        if not applies:
            return f"EMULATION_MEASURED_CASE_NOT_APPLICABLE_FROM_SEALED_CH4:{case}"
        expected_sealed_family = {"IMPULSION": "IMPULSE", "TERMINAL": "TERMINAL_IMPULSE"}.get(raw_family, raw_family)
        if evidence.get("case") != case or evidence.get("sealed_pattern_family") != expected_sealed_family or _normalize_extension_value(evidence.get("sealed_extension")) != ext:
            return "EMULATION_CASE_IDENTITY_EVIDENCE_MISMATCH"
        if evidence.get("authenticated_market_evidence_sha256") != ctx.get("evidence_sha256") or evidence.get("measurement_authority") != "REVALIDATED_CH9_CH6_MDA_NORMALIZED_OHLC_CH4_CH7_EVIDENCE":
            return "EMULATION_CASE_MARKET_EVIDENCE_NOT_BOUND"
        for field in ("source_contract_sha256", "normalized_bars_sha256", "pivot_ledger_sha256", "ch7_proof_tree_sha256"):
            value = evidence.get(field)
            if not isinstance(value, str) or len(value) != 64:
                return f"EMULATION_CASE_PROVENANCE_MISSING:{field}"
        return None
    if kind == "REVERSE_LOGIC":
        ctx = candidate.get("__ch12_market_context") if isinstance(candidate.get("__ch12_market_context"), Mapping) else {}
        rev = candidate.get("__ch12_reverse_logic") if isinstance(candidate.get("__ch12_reverse_logic"), Mapping) else {}
        if ctx.get("status") != "EVIDENCE_VERIFIED":
            return None if result == "UNTESTABLE" else "REVERSE_LOGIC_WITHOUT_AUTHENTICATED_CONTEXT"
        if evidence.get("authenticated_market_evidence_sha256") != ctx.get("evidence_sha256"):
            return "REVERSE_LOGIC_MARKET_EVIDENCE_NOT_BOUND"
        if evidence.get("measurement_authority") != "REVALIDATED_CH9_CH6_MDA_NORMALIZED_OHLC_CH4_CH7_EVIDENCE":
            return "REVERSE_LOGIC_MEASUREMENT_AUTHORITY_INVALID"
        if result != "UNTESTABLE" and (not rev or evidence.get("reverse_logic_evidence_sha256") != rev.get("reverse_logic_evidence_sha256")):
            return "REVERSE_LOGIC_POOL_EVIDENCE_NOT_BOUND"
        if evidence.get("interpretation_pool_sha256") and evidence.get("interpretation_pool_sha256") != rev.get("interpretation_pool_sha256"):
            return "REVERSE_LOGIC_POOL_DIGEST_MISMATCH"
        return None
    if kind == "TRIANGULAR_BOOLEAN_TRUE":
        ctx=candidate.get("triangular_activity")
        return None if isinstance(ctx,Mapping) and ctx.get(pred.get("field")) is True and evidence.get(pred.get("field")) is True else "TRIANGULAR_BOOLEAN_TRIGGER_NOT_TRUE"
    if kind == "TRIANGULAR_POSITIVE_INTEGER":
        ctx=candidate.get("triangular_activity"); v=ctx.get(pred.get("field")) if isinstance(ctx,Mapping) else None
        return None if isinstance(v,int) and not isinstance(v,bool) and v>0 and evidence.get(pred.get("field"))==v else "TRIANGULAR_FALSE_BREAK_COUNT_NOT_VALID_POSITIVE_INTEGER"
    if kind == "EMULATION_BRANCH":
        valid=(fam in allowed_families) or (alleged in set(pred.get("alleged_patterns") or []))
        if not valid: return f"EMULATION_BRANCH_TRIGGER_NOT_PRESENT:{fam}:{alleged}"
        features=candidate.get("features") if isinstance(candidate.get("features"),Mapping) else {}
        branch=pred.get("branch")
        trigger_fields={
            "DOUBLE_FAILURE_VS_TRIANGLE":("supposed_d_exceeds_wave_a_endpoint","triangle_c_vs_b_near_618","double_failure_c_external_relation"),
            "DOUBLE_FLAT_EMULATES_IMPULSE":("assumed_wave2_retracement_of_wave1","wave2_wave4_alternation","assumed_wave3_vs_wave1","x_wave_hidden_near_halfway"),
            "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE":("first_zigzag_b_retracement_le_618","wave2_wave4_alternation","assumed_wave3_vs_wave1","post_assumed5_breaks_2_4_promptly","well_contained_parallel_channel","directional_legs_similar_price_time"),
        }.get(branch)
        if trigger_fields and not any(features.get(key) is not None for key in trigger_fields):
            return f"EMULATION_BRANCH_TRIGGER_FIELDS_ABSENT:{branch}"
        if branch=="EXT1_MISSING_W4_EMULATES_ZIGZAG" and ext!="1ST":
            return "EMULATION_FIRST_EXTENSION_TRIGGER_ABSENT"
        if branch=="EXT5_MISSING_W2_EMULATES_ZIGZAG" and ext!="5TH":
            return "EMULATION_FIFTH_EXTENSION_TRIGGER_ABSENT"
        # The emitted branch fields are measured from this exact feature mapping.
        if pred.get("branch")=="DOUBLE_FAILURE_VS_TRIANGLE":
            expected={"supposed_d_exceeds_wave_a_endpoint":features.get("supposed_d_exceeds_wave_a_endpoint"),
                      "triangle_c_vs_b_near_618":features.get("triangle_c_vs_b_near_618"),
                      "double_failure_c_external_relation":features.get("double_failure_c_external_relation")}
        elif pred.get("branch")=="DOUBLE_FLAT_EMULATES_IMPULSE":
            expected={"wave2_retracement":features.get("assumed_wave2_retracement_of_wave1"),
                      "lack_of_alternation":(features.get("wave2_wave4_alternation") is False if features.get("wave2_wave4_alternation") is not None else None),
                      "assumed_wave3_vs_wave1":features.get("assumed_wave3_vs_wave1"),
                      "x_wave_hidden_near_halfway":features.get("x_wave_hidden_near_halfway")}
        elif pred.get("branch")=="DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE":
            expected={"first_zigzag_b_le_618":features.get("first_zigzag_b_retracement_le_618"),
                      "lack_of_alternation":(features.get("wave2_wave4_alternation") is False if features.get("wave2_wave4_alternation") is not None else None),
                      "assumed_wave3_vs_wave1":features.get("assumed_wave3_vs_wave1"),
                      "post5_2_4_break_prompt":features.get("post_assumed5_breaks_2_4_promptly"),
                      "parallel_channel":features.get("well_contained_parallel_channel"),
                      "similar_directional_legs":features.get("directional_legs_similar_price_time")}
        else:
            hidden="WAVE_4" if ext=="1ST" else "WAVE_2"
            expected={"likely_missing_wave":hidden,"visible_c_vs_a":features.get("visible_zigzag_c_vs_a"),"confirm_only_after_completion":True} if ext=="1ST" else {"likely_missing_wave":hidden,"visible_c_vs_a":features.get("visible_zigzag_c_vs_a")}
        for key,val in expected.items():
            if evidence.get(key) != val: return f"EMULATION_BRANCH_EVIDENCE_NOT_BOUND:{key}"
        return None
    if kind == "EMULATION_SCOPE":
        ctx = candidate.get("__ch12_market_context") if isinstance(candidate.get("__ch12_market_context"), Mapping) else {}
        if ctx.get("status") != "EVIDENCE_VERIFIED":
            return None if result == "UNTESTABLE" and evidence.get("reason") == "AUTHENTICATED_CH9_CH6_MARKET_CONTEXT_REQUIRED" else "EMULATION_SCOPE_REQUIRES_AUTHENTICATED_CONTEXT"
        if evidence.get("authenticated_market_evidence_sha256") != ctx.get("evidence_sha256"):
            return "EMULATION_SCOPE_MARKET_EVIDENCE_NOT_BOUND"
        expected_family = str(ctx.get("pattern_family", "")).upper().replace(" ", "_")
        if evidence.get("sealed_pattern_family") != expected_family or _normalize_extension_value(evidence.get("sealed_extension")) != _normalize_extension_value(ctx.get("extension")):
            return "EMULATION_SCOPE_IDENTITY_MISMATCH"
        return None if evidence.get("reason") == "NO_SOURCE_DEFINED_EMULATION_CASE_APPLIES_TO_AUTHENTICATED_CH4_IDENTITY" else "EMULATION_SCOPE_REASON_INVALID"
    if kind == "MW_MEASUREMENT":
        status=mw().get("evidence_contract_status")
        if result == "UNTESTABLE" and status != "EVIDENCE_VERIFIED": return None
        if status != "EVIDENCE_VERIFIED": return "MISSING_WAVES_MEASUREMENT_NOT_AUTHENTICATED"
        measured=mw().get("observed_data_points")
        return None if evidence.get("data_points")==measured and evidence.get("point_ledger_sha256") and evidence.get("normalized_bars_sha256") else "MISSING_WAVES_MEASUREMENT_BINDING_MISMATCH"
    if kind == "MW_IDENTITY":
        if result == "UNTESTABLE" and mw().get("evidence_contract_status") != "EVIDENCE_VERIFIED": return None
        return None if mw().get("evidence_contract_status")=="EVIDENCE_VERIFIED" and evidence.get("derived_from")=="AUTHENTICATED_CH4_PATTERN_IDENTITY" and evidence.get("family")==mw().get("measured_pattern_key") else "MISSING_WAVES_PATTERN_IDENTITY_NOT_AUTHENTICATED"
    if kind == "MW_SEALED_CLASSIFICATION":
        if result == "UNTESTABLE" and mw().get("evidence_contract_status") != "EVIDENCE_VERIFIED": return None
        return None if mw().get("evidence_contract_status")=="EVIDENCE_VERIFIED" else "MISSING_WAVES_CH4_CH7_CLASSIFICATION_NOT_AUTHENTICATED"
    if kind == "MW_EXTENSION":
        measured=mw().get("measured_evidence") if isinstance(mw().get("measured_evidence"),Mapping) else {}
        measured_ext=_normalize_extension_value(measured.get("extension"))
        if mw().get("evidence_contract_status")!="EVIDENCE_VERIFIED": return "MISSING_WAVES_EXTENSION_NOT_AUTHENTICATED"
        return None if measured_ext in set(pred.get("extensions") or []) and _normalize_extension_value(evidence.get("extension"))==measured_ext else "MISSING_WAVES_EXTENSION_CLASS_MISMATCH"
    return f"APPLICABILITY_KIND_NOT_IMPLEMENTED:{kind}"

def _candidate_rule_applies(rule_id: str, candidate: Mapping[str, Any], missing_waves_result: Any = None) -> bool:
    """Closed candidate-only applicability; no caller-supplied N/A declaration."""
    entry = rule_entry(rule_id)
    if entry is None: return False
    pid = str(entry["applicability_id"]); pred = PREDICATES[pid]; kind = pred["kind"]
    family = _family(candidate); extension = _extension(candidate); eps = _endpoints(candidate)
    if kind == "ALWAYS": return True
    if kind in {"MW_MEASUREMENT", "MW_IDENTITY", "MW_SEALED_CLASSIFICATION"}: return True
    if kind == "NONEMPTY_FAMILY": return bool(family)
    if kind == "FAMILY_IN": return family in set(pred.get("families") or [])
    if kind == "EXTENSION_AND_FAMILY": return family == pred.get("family") and extension in set(pred.get("extensions") or [])
    if kind == "EXTENSION_IN": return extension in set(pred.get("extensions") or [])
    if kind == "ENDPOINTS_WITH_FAMILY": return family == pred.get("family") and all(_valid_endpoint(eps.get(k)) for k in pred.get("endpoints", []))
    if kind == "RUNNING_DOUBLE_THREE":
        ctx = candidate.get("running_double_three")
        eps = _endpoints(candidate)
        return (_family(candidate) == "IMPULSE"
                and all(_valid_endpoint(eps.get(k)) for k in ("0", "1", "2", "3"))
                and isinstance(ctx, Mapping)
                and any(ctx.get(k) is not None for k in ("corrective_phase_breaks_0_2", "advance_sustained_as_wave3")))
    if kind == "TRIANGULAR_BOOLEAN_TRUE":
        ctx = candidate.get("triangular_activity")
        return isinstance(ctx, Mapping) and ctx.get(pred.get("field")) is True
    if kind == "TRIANGULAR_POSITIVE_INTEGER":
        ctx = candidate.get("triangular_activity")
        value = ctx.get(pred.get("field")) if isinstance(ctx, Mapping) else None
        # A supplied non-zero malformed value must still create a row; validation
        # will then reject it rather than quietly treating the rule as inapplicable.
        return value is not None and value != 0
    if kind == "EMULATION_CASE":
        ctx = candidate.get("__ch12_market_context") if isinstance(candidate.get("__ch12_market_context"), Mapping) else {}
        if ctx.get("status") != "EVIDENCE_VERIFIED":
            return False
        raw_family = str(ctx.get("pattern_family", "")).strip().upper().replace(" ", "_").replace("-", "_")
        fam = _family({"pattern_family": ctx.get("pattern_family")})
        ext = _normalize_extension_value(ctx.get("extension"))
        case = pred.get("case")
        return {
            "DOUBLE_FAILURE_VS_TRIANGLE": raw_family in {"DOUBLE_FAILURE", "DOUBLE_FAILURE_CORRECTION"},
            "DOUBLE_FLAT_EMULATES_IMPULSE": raw_family == "DOUBLE_FLAT",
            "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE": raw_family in {"DOUBLE_ZIGZAG", "TRIPLE_ZIGZAG", "DOUBLE_COMBINATION_ZIGZAG_START"},
            "TRIPLE_COMBINATION_EMULATES_IMPULSE": raw_family in {"TRIPLE_COMBINATION", "TRIPLE_COMBINATION_CORRECTION", "TRIPLE_COMBINATION_ZIGZAG_START", "TRIPLE_COMBINATION_FLAT_START"},
            "EXT1_MISSING_W4_EMULATES_ZIGZAG": fam in {"IMPULSE", "TERMINAL_IMPULSE"} and ext == "1ST",
            "EXT5_MISSING_W2_EMULATES_ZIGZAG": fam in {"IMPULSE", "TERMINAL_IMPULSE"} and ext == "5TH",
        }.get(case, False)
    if kind == "REVERSE_LOGIC":
        return True
    if kind == "EMULATION_BRANCH":
        alleged = str(candidate.get("alleged_pattern", "")).strip().upper().replace(" ", "_")
        trigger = family in set(pred.get("families") or []) or alleged in set(pred.get("alleged_patterns") or [])
        if not trigger: return False
        features = candidate.get("features") if isinstance(candidate.get("features"), Mapping) else {}
        branch = pred.get("branch")
        if branch == "DOUBLE_FAILURE_VS_TRIANGLE":
            return any(features.get(k) is not None for k in ("supposed_d_exceeds_wave_a_endpoint", "triangle_c_vs_b_near_618", "double_failure_c_external_relation"))
        if branch == "DOUBLE_FLAT_EMULATES_IMPULSE":
            return any(features.get(k) is not None for k in ("assumed_wave2_retracement_of_wave1", "wave2_wave4_alternation", "assumed_wave3_vs_wave1", "x_wave_hidden_near_halfway"))
        if branch == "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE":
            return any(features.get(k) is not None for k in ("first_zigzag_b_retracement_le_618", "wave2_wave4_alternation", "assumed_wave3_vs_wave1", "post_assumed5_breaks_2_4_promptly", "well_contained_parallel_channel", "directional_legs_similar_price_time"))
        if branch == "EXT1_MISSING_W4_EMULATES_ZIGZAG": return extension == "1ST"
        if branch == "EXT5_MISSING_W2_EMULATES_ZIGZAG": return extension == "5TH"
        return False
    if kind == "EMULATION_SCOPE":
        ctx = candidate.get("__ch12_market_context") if isinstance(candidate.get("__ch12_market_context"), Mapping) else {}
        if ctx.get("status") != "EVIDENCE_VERIFIED": return True
        for rid, other in RULES.items():
            if other.get("section") == "emulation" and rid != "EMU-SCOPE-EVIDENCE":
                if _candidate_rule_applies(rid, candidate, missing_waves_result): return False
        return True
    if kind == "MW_EXTENSION":
        mw = missing_waves_result if isinstance(missing_waves_result, Mapping) else {}
        return mw.get("evidence_contract_status") == "EVIDENCE_VERIFIED" and _normalize_extension_value(mw.get("measured_extension")) in set(pred.get("extensions") or [])
    return False


def expected_applicable_rule_ids(candidate: Mapping[str, Any], missing_waves_result: Any = None) -> dict[str, list[str]]:
    expected: dict[str, list[str]] = {}
    for rule_id, entry in RULES.items():
        if _candidate_rule_applies(rule_id, candidate, missing_waves_result):
            expected.setdefault(str(entry["section"]), []).append(rule_id)
    return {section: sorted(ids) for section, ids in expected.items()}


def _normalize_extension_value(value: Any) -> str:
    raw=str(value or "").strip().upper().replace(" ","_")
    return {"WAVE1":"1ST","1ST_WAVE":"1ST","WAVE_1":"1ST","WAVE3":"3RD","3RD_WAVE":"3RD","WAVE_3":"3RD","WAVE5":"5TH","5TH_WAVE":"5TH","WAVE_5":"5TH"}.get(raw,raw)

def validate_rule_row(row: Any, expected_section: str, candidate: Any = None,
                      missing_waves_result: Any = None) -> tuple[bool,str,dict[str,Any]|None]:
    if not isinstance(row,Mapping): return False,"RULE_ROW_NOT_OBJECT",None
    rid=row.get("rule_id"); entry=rule_entry(rid)
    if entry is None: return False,f"RULE_ID_NOT_IN_CLOSED_REGISTRY:{rid!r}",None
    if entry.get("section")!=expected_section or row.get("section")!=entry.get("section"): return False,f"RULE_SECTION_MISMATCH:{rid}",entry
    if row.get("applicability_id")!=entry.get("applicability_id"): return False,f"RULE_APPLICABILITY_ID_MISMATCH:{rid}",entry
    if row.get("registry_attestation")!=registry_attestation(rid): return False,f"RULE_REGISTRY_ATTESTATION_MISMATCH:{rid}",entry
    result=str(row.get("result","")).strip().upper()
    if result not in set(entry.get("allowed_results") or []): return False,f"RULE_RESULT_NOT_ALLOWED_BY_REGISTRY:{rid}:{result}",entry
    severity=str(row.get("severity","")).strip().upper()
    if severity not in set(entry.get("allowed_severities") or []): return False,f"RULE_SEVERITY_NOT_ALLOWED_BY_REGISTRY:{rid}:{severity}",entry
    if not isinstance(row.get("evidence"),Mapping): return False,"RULE_EVIDENCE_NOT_OBJECT",entry
    expected_source=source_object(str(entry["source_locator_id"]))
    if row.get("source")!=expected_source: return False,f"RULE_SOURCE_LOCATOR_NOT_AUTHENTICATED:{rid}",entry
    # Applicability is checked before the trust-boundary outcome, so an altered
    # candidate receives the specific applicability failure rather than a generic
    # missing-context error. This check never authorizes PASS/FAIL by itself.
    err=applicability_error(str(entry["applicability_id"]),candidate,row["evidence"],result,missing_waves_result)
    if err: return False,f"RULE_APPLICABILITY_RECOMPUTATION_FAILED:{rid}:{err}",entry
    # All channeling, Fibonacci and Waterfall outcomes are measured predicates.
    # Their evidence must bind the exact CH9 contract-derived market-path digest
    # held in the private evaluator context. Caller-supplied contexts cannot pass.
    measured_rule = (str(rid).startswith(("CHN-", "AFR-", "EMU-", "RLOG-"))
                     or rid == "CCF-WATERFALL-FAMILY")
    if measured_rule:
        market_sha = candidate.get("__ch12_market_evidence_sha256") if isinstance(candidate, Mapping) else None
        measurement_authority = row["evidence"].get("measurement_authority")
        evidence_sha = row["evidence"].get("authenticated_market_evidence_sha256")
        if market_sha:
            expected_authority = ("REVALIDATED_CH9_CH6_MDA_NORMALIZED_OHLC_CH4_CH7_EVIDENCE"
                                  if str(rid).startswith(("EMU-", "RLOG-"))
                                  else "REVALIDATED_CH9_CH6_MDA_NORMALIZED_OHLC_AND_CH4_LABELS")
            if evidence_sha != market_sha or measurement_authority != expected_authority:
                return False,f"MEASURED_RULE_MARKET_EVIDENCE_NOT_BOUND_TO_AUTHENTICATED_CONTEXT:{rid}",entry
            required_fields = ["source_contract_sha256", "normalized_bars_sha256", "pivot_ledger_sha256"]
            if str(rid).startswith(("EMU-", "RLOG-")):
                required_fields.append("ch7_proof_tree_sha256")
            for field in required_fields:
                value = row["evidence"].get(field)
                if not isinstance(value,str) or len(value)!=64:
                    return False,f"MEASURED_RULE_PROVENANCE_FIELD_MISSING:{rid}:{field}",entry
        elif result != "UNTESTABLE" or measurement_authority != "NONE" or evidence_sha is not None:
            return False,f"MEASURED_RULE_WITHOUT_AUTHENTICATED_CONTEXT_MUST_BE_UNTESTABLE:{rid}",entry
    return True,"",entry

def validate_section_source(source: Any, section: str) -> bool:
    return isinstance(source,Mapping) and dict(source)==section_source(section)

def not_applicable_predicate_valid(rule_id: str, candidate: Mapping[str,Any], evidence: Mapping[str,Any], missing_waves_result: Any=None) -> bool:
    entry=rule_entry(rule_id)
    if not entry or entry.get("not_applicable_permitted") is not True: return False
    family=_family(candidate); extension=_extension(candidate)
    if rule_id=="AFR-E-EXT3-NO-RELIABLE-RELATION":
        return extension=="3RD" and evidence.get("reason")=="MASTER_BIBLE_CH12_DOES_NOT_DEFINE_A_RELIABLE_EXTERNAL_RELATION_FOR_THIRD_WAVE_EXTENSION"
    if rule_id=="CCF-WATERFALL-FAMILY":
        if evidence.get("family")!=family: return False
        eligible={"DOUBLE_ZIGZAG","TRIPLE_ZIGZAG","DOUBLE_COMBINATION_ZIGZAG_START","TRIPLE_COMBINATION_ZIGZAG_START"}
        uncertain_family={"DOUBLE_FLAT","TRIPLE_FLAT","DOUBLE_COMBINATION_FLAT_START","TRIPLE_COMBINATION_FLAT_START","DOUBLE_COMBINATION","TRIPLE_COMBINATION"}
        # Families for which the source Waterfall mechanism could apply cannot be
        # caller-declared N/A. They require authenticated first-Zigzag lineage.
        if family in eligible or family in uncertain_family: return False
        return evidence.get("waterfall_allowed") is False and evidence.get("reason")=="PATTERN_FAMILY_OUTSIDE_CH12_WATERFALL_FAMILY_SET"
    if rule_id=="MW-STANDARD-CORRECTION":
        mw=missing_waves_result if isinstance(missing_waves_result,Mapping) else {}
        assessment=evidence.get("assessment") if isinstance(evidence.get("assessment"),Mapping) else {}
        return (mw.get("evidence_contract_status")=="EVIDENCE_VERIFIED" and assessment.get("status")=="NOT_APPLICABLE"
                and assessment.get("derived_from")=="SEALED_CH4_PATTERN_FAMILY"
                and evidence.get("standard_correction") is False and bool(str(evidence.get("reason","")).strip()))
    if rule_id=="EMU-SCOPE-EVIDENCE":
        ctx=candidate.get("__ch12_market_context") if isinstance(candidate.get("__ch12_market_context"),Mapping) else {}
        if ctx.get("status")!="EVIDENCE_VERIFIED":
            return evidence.get("reason")=="AUTHENTICATED_CH9_CH6_MARKET_CONTEXT_REQUIRED"
        if evidence.get("sealed_pattern_family")!=str(ctx.get("pattern_family","" )).upper().replace(" ","_"):
            return False
        if _normalize_extension_value(evidence.get("sealed_extension"))!=_normalize_extension_value(ctx.get("extension")):
            return False
        for rid, other in RULES.items():
            if rid.startswith("EMU-") and rid!="EMU-SCOPE-EVIDENCE" and _candidate_rule_applies(rid,candidate,missing_waves_result):
                return False
        return evidence.get("reason")=="NO_SOURCE_DEFINED_EMULATION_CASE_APPLIES_TO_AUTHENTICATED_CH4_IDENTITY"
    return False

def registry_summary() -> dict[str,Any]:
    return {"registry_id":REGISTRY_ID,"registry_version":REGISTRY_VERSION,"registry_sha256":REGISTRY_SHA256,
        "rule_count":len(RULES),"section_count":len(SECTIONS),"source_locator_count":len(LOCATORS),
        "applicability_predicate_count":len(PREDICATES),"unknown_rule_policy":"BLOCK","duplicate_rule_policy":"BLOCK",
        "unknown_applicability_policy":"BLOCK","caller_source_reference_authority":False,
        "caller_not_applicable_authority":False,"final_lock_grant":False,"certification_authority":"NONE"}
