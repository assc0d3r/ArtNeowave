"""Chapter 4 Structure-Series grouping handoff for Chapter 3 dotted-base integration.

This is a source-grounded candidate enumerator, not a pattern certifier. It keeps
all 3/5-segment windows that include the earlier dotted/compacted base Structure
and the terminal :L3/:L5, tests Figure 4-3 Structure-Series templates, and audits
the Chapter 4 one-third price/time similarity rule. No candidate is selected,
compacted, relabeled, or certified here.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime
from typing import Any, Mapping, Sequence
import importlib.util
from pathlib import Path

_REG_PATH = Path(__file__).resolve().parent / "neowave_ch4_series_registry.py"
_spec = importlib.util.spec_from_file_location("neowave_ch4_series_registry", _REG_PATH)
_registry = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_registry)

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH4-GROUPING-HANDOFF-1.3-NO-SYNTHETIC-IDS-STRICT-TRACE"
AUTHORITY = "NONCERTIFYING_STRUCTURE_SERIES_CANDIDATE_EVIDENCE"
SOURCE_LOCATORS = {
    "chapter3_handoff": {"chapter_relative_pages": ["3-66", "3-67"], "physical_pdf_pages": [127, 128], "printed_footer_counters": [115, 116]},
    "chapter4_series": {"chapter_relative_pages": ["4-1", "4-2"], "physical_pdf_pages": [172, 173], "printed_footer_counters": [160, 161]},
    "chapter4_similarity": {"chapter_relative_pages": ["4-3", "4-4"], "physical_pdf_pages": [174, 175], "printed_footer_counters": [162, 163]},
    "source_pdf_sha256": SOURCE_PDF_SHA256,
}

# Figure 4-3. The triangle/terminal distinction is retained as separate series.
# Unpositioned :3/:5 in the official table accept a legally positioned label of
# the same class; positioned labels in the table remain exact requirements.
STANDARD_SERIES = tuple({"id":x["id"], "name":x["name"], "class":x["class"], "labels":list(x["slots"])} for x in _registry.SERIES)


def _label(value: Any) -> str | None:
    if value in (None, ""):
        return None
    s = str(value).strip()
    token = _registry.normalize_token(s)
    if token is None: return None
    return token if token == 'x:c3' else ":" + token


def _labels(row: Mapping[str, Any]) -> list[str]:
    raw = row.get("candidate_labels", row.get("structure_labels", row.get("labels")))
    if raw is None:
        raw = [row.get("structure_label", row.get("label"))]
    if isinstance(raw, str):
        raw = [raw]
    return [x for x in (_label(v) for v in raw or []) if x]


def _class(label: str | None) -> str | None:
    if label == "x:c3":
        return "3"
    if not label:
        return None
    if label.endswith("3"):
        return "3"
    if label.endswith("5"):
        return "5"
    return None


def _positioned_class_match(observed: str, expected: str) -> bool:
    if expected == ":3":
        return observed in {":3", ":F3", ":c3", ":L3", ":sL3"}
    if expected == ":5":
        return observed in {":5", ":s5", ":L5"}
    return observed == expected


def _number(row: Mapping[str, Any], *keys: str) -> float | None:
    for key in keys:
        try:
            value = row.get(key)
            if isinstance(value, bool): continue
            if value is not None and value != "":
                result = float(value)
                if result == result and abs(result) != float("inf"):
                    return result
        except (TypeError, ValueError):
            pass
    return None


def _point(row: Mapping[str, Any], side: str) -> tuple[float | None, Any]:
    point = row.get(side) if isinstance(row.get(side), Mapping) else {}
    price = _number(point, "price", "value")
    timestamp = point.get("timestamp", point.get("time"))
    if price is None:
        price = _number(row, f"{side}_price", f"{side}_value")
    if timestamp is None:
        timestamp = row.get(f"{side}_timestamp", row.get(f"{side}_time"))
    return price, timestamp


def _dt(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None and parsed.utcoffset() is not None else None
    except Exception:
        return None


def _measure(row: Mapping[str, Any]) -> dict[str, Any]:
    sp, st = _point(row, "start")
    ep, et = _point(row, "end")
    supplied_mag = _number(row, "abs_change", "price_magnitude")
    derived_mag = abs(ep - sp) if sp is not None and ep is not None else None
    mag_mismatch = supplied_mag is not None and derived_mag is not None and abs(supplied_mag-derived_mag) > max(1e-8, derived_mag*1e-8)
    mag = derived_mag if derived_mag is not None else supplied_mag
    if mag_mismatch: mag = None
    t0, t1 = _dt(st), _dt(et)
    try:
        duration = (t1 - t0).total_seconds() if t0 and t1 else None
    except TypeError:
        duration = None
    if duration is not None and duration <= 0:
        duration = None
    start_row = row.get("start") if isinstance(row.get("start"), Mapping) else {}
    end_row = row.get("end") if isinstance(row.get("end"), Mapping) else {}
    fallback_ref = row.get("source_ref")
    return {"price_magnitude": mag, "duration_seconds": duration, "measurement_mismatch":mag_mismatch,
            "start_price": sp, "end_price": ep, "start_timestamp": st, "end_timestamp": et,
            "start_source_ref": start_row.get("source_ref") or fallback_ref,
            "end_source_ref": end_row.get("source_ref") or fallback_ref}


def _similarity(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    ma, mb = _measure(a), _measure(b)
    p1, p2 = ma["price_magnitude"], mb["price_magnitude"]
    t1, t2 = ma["duration_seconds"], mb["duration_seconds"]
    pr = min(p1, p2) / max(p1, p2) if p1 is not None and p2 is not None and max(p1, p2) > 0 else None
    tr = min(t1, t2) / max(t1, t2) if t1 is not None and t2 is not None and max(t1, t2) > 0 else None
    price_pass = pr is not None and pr >= (1.0 / 3.0)
    time_pass = tr is not None and tr >= (1.0 / 3.0)
    price_fail = pr is not None and pr < (1.0 / 3.0)
    time_fail = tr is not None and tr < (1.0 / 3.0)
    if price_pass or time_pass:
        status = "SIMILARITY_SCREEN_PASSED_POSSIBLE_SAME_DEGREE"
    elif price_fail and time_fail:
        status = "SIMILARITY_SCREEN_FAILED_DIRECT_COMBINATION_REQUIRES_COMPACTION"
    else:
        status = "SIMILARITY_UNTESTABLE_MISSING_PRICE_OR_TIME_EVIDENCE"
    return {"status": status, "price_ratio_smaller_over_larger": pr,
            "time_ratio_smaller_over_larger": tr, "price_similarity_pass": price_pass,
            "time_similarity_pass": time_pass, "threshold": 1.0 / 3.0,
            "left_price_span": p1, "right_price_span": p2,
            "left_duration_seconds": t1, "right_duration_seconds": t2,
            "left_measurement_source_refs": [ma.get("start_source_ref"), ma.get("end_source_ref")],
            "right_measurement_source_refs": [mb.get("start_source_ref"), mb.get("end_source_ref")],
            "same_degree_proven": False}


def _series_match(observed: list[str], expected: list[str], dotted_local_index: int) -> dict[str, Any] | None:
    if len(observed) != len(expected):
        return None
    substitutions = []
    normalized_expected = []
    for i, (got, want) in enumerate(zip(observed, expected)):
        wildcard = str(want).startswith("ANY")
        want_class = str(want)[3] if wildcard else _class(want)
        if wildcard:
            legal = _registry.validate_tokens([got])["status"] == "PASS" and _class(got) == want_class
            if str(want).endswith("NON_L"):
                legal = legal and not (got.startswith(":L") or got.startswith(":sL"))
            if not legal: return None
            normalized_expected.append(want)
            if got != want:
                substitutions.append({"index":i,"observed_base_structure":got,"series_position_requirement":want,
                                       "interpretation":"SOURCE_FIGURE_4_3_LEGAL_POSITION_INDICATOR_WILDCARD"})
            continue
        if i == dotted_local_index and got != want and _class(got) == want_class and got != "x:c3":
            substitutions.append({"index": i, "observed_base_structure": got,
                                   "series_position_requirement": want,
                                   "interpretation": "DOTTED_COMPACTED_BASE_STRUCTURE_SUBSTITUTION"})
            normalized_expected.append(want)
            continue
        want_token = want if str(want).startswith(":") else ":" + str(want)
        if _positioned_class_match(got, want_token):
            if got != want_token:
                substitutions.append({"index": i, "observed_base_structure": got,
                                       "series_position_requirement": want,
                                       "interpretation": "UNPOSITIONED_SERIES_SLOT_ACCEPTS_SAME_CLASS_POSITIONED_LABEL"})
            normalized_expected.append(want)
            continue
        return None
    return {"substitutions": substitutions}


def _window_integrity(window: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect known chronology/disconnection failures; missing boundary evidence stays unknown."""
    issues=[]; unknown=[]
    for i,row in enumerate(window):
        m=row["measure"]
        st,et=_dt(m.get("start_timestamp")),_dt(m.get("end_timestamp"))
        if st is None or et is None:
            unknown.append({"wave_id":row["wave_id"],"field":"START_END_TIMEZONE_AWARE_TIMESTAMP"})
        elif et.timestamp() <= st.timestamp():
            issues.append({"wave_id":row["wave_id"],"reason":"NON_POSITIVE_OR_REVERSED_WAVE_TIME"})
        if m.get('measurement_mismatch'):
            issues.append({'wave_id':row['wave_id'],'reason':'SUPPLIED_PRICE_MAGNITUDE_CONFLICTS_WITH_ENDPOINTS'})
        if i:
            prev=window[i-1]["measure"]
            pst,pet=_dt(prev.get("start_timestamp")),_dt(prev.get("end_timestamp"))
            if pet is not None and st is not None and st.timestamp() < pet.timestamp():
                issues.append({"left_wave_id":window[i-1]["wave_id"],"right_wave_id":row["wave_id"],"reason":"REVERSED_OR_OVERLAPPING_CHRONOLOGY"})
            if pet is not None and st is not None and abs(st.timestamp()-pet.timestamp()) > 1e-6:
                issues.append({"left_wave_id":window[i-1]["wave_id"],"right_wave_id":row["wave_id"],"reason":"NON_ADJACENT_TIME_BOUNDARIES"})
            pp=prev.get("end_price"); cp=m.get("start_price")
            if pp is None or cp is None:
                unknown.append({"left_wave_id":window[i-1]["wave_id"],"right_wave_id":row["wave_id"],"field":"SHARED_PIVOT_PRICE"})
            elif abs(float(pp)-float(cp)) > max(1e-8,abs(float(pp))*1e-8):
                issues.append({"left_wave_id":window[i-1]["wave_id"],"right_wave_id":row["wave_id"],"reason":"DISCONNECTED_SHARED_PIVOT_PRICE"})
            prev_end=window[i-1]["raw"].get("end") if isinstance(window[i-1]["raw"].get("end"),Mapping) else {}
            curr_start=row["raw"].get("start") if isinstance(row["raw"].get("start"),Mapping) else {}
            prev_pid=prev_end.get("pivot_id"); curr_pid=curr_start.get("pivot_id")
            if prev_pid and curr_pid and str(prev_pid)!=str(curr_pid):
                issues.append({"left_wave_id":window[i-1]["wave_id"],"right_wave_id":row["wave_id"],"reason":"SHARED_PIVOT_ID_MISMATCH"})
            elif not prev_pid or not curr_pid:
                unknown.append({"left_wave_id":window[i-1]["wave_id"],"right_wave_id":row["wave_id"],"field":"SHARED_PIVOT_ID"})
    status="FAIL" if issues else "UNTESTABLE" if unknown else "PASS"
    return {"status":status,"issues":issues,"unknowns":unknown}


def _pareto_priority(candidates: list[dict[str, Any]]) -> None:
    """Rank by Pareto dominance on total price span and elapsed time; no weighted score."""
    for c in candidates:
        c["test_priority"] = "UNRANKED_MISSING_GROUP_PRICE_OR_TIME"
    complete = [c for c in candidates if c.get("evidence_completeness") == "COMPLETE" and c.get("group_price_span") is not None and c.get("group_duration_seconds") is not None]
    for c in complete:
        dominated = any((o is not c and o["group_price_span"] <= c["group_price_span"]
                         and o["group_duration_seconds"] <= c["group_duration_seconds"]
                         and (o["group_price_span"] < c["group_price_span"]
                              or o["group_duration_seconds"] < c["group_duration_seconds"])) for o in complete)
        c["test_priority"] = "PARETO_LATER" if dominated else "PARETO_FIRST_TEST_TIER"


def build_ch4_grouping_handoff(waves: Sequence[Mapping[str, Any]],
                               pattern_isolation_audit: Mapping[str, Any]) -> dict[str, Any]:
    """Build Figure 4-3 grouping hypotheses for Chapter 3 short dotted spans.

    Only 3- or 5-segment adjacent windows ending at the isolated :L3/:L5 and
    containing the dotted base-Structure segment are considered. All matching
    series remain alternatives. Missing source labels/measurements are not inferred.
    """
    if not isinstance(waves, Sequence) or isinstance(waves, (str, bytes)) or not isinstance(pattern_isolation_audit, Mapping):
        return {"status": "INVALID_INPUT", "candidates": [], "authority": AUTHORITY,
                "canonical_selection": "NONE", "structural_mutation_allowed": False}
    rows = []
    invalid_rows=[]
    for i, raw in enumerate(waves):
        if not isinstance(raw, Mapping):
            invalid_rows.append({"input_index":i,"status":"REJECTED_NOT_MAPPING"})
            rows.append({"index":i,"wave_id":None,"labels":[],"previously_circled":False,"compacted_pattern":False,"base_structure_label":None,"raw":{},"measure":_measure({})})
            continue
        wave_id=raw.get('wave_id',raw.get('id'))
        if wave_id in (None,''):
            invalid_rows.append({"input_index":i,"status":"REJECTED_MISSING_WAVE_ID"})
            rows.append({"index":i,"wave_id":None,"labels":[],"previously_circled":False,"compacted_pattern":False,"base_structure_label":None,"raw":raw,"measure":_measure(raw)})
            continue
        rows.append({"index": i, "wave_id": wave_id,
                     "labels": _labels(raw), "previously_circled": raw.get("previously_circled") is True,
                     "compacted_pattern": raw.get("compacted_pattern") is True,
                     "base_structure_label": _label(raw.get("base_structure_label")),
                     "raw": raw, "measure": _measure(raw)})

    short_cases = [c for c in (pattern_isolation_audit.get("candidates") or [])
                   if isinstance(c, Mapping) and c.get("interpretation") == "INSUFFICIENT_INTERVENING_WAVES_INTEGRATE_BASE_STRUCTURE"]
    candidates: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    for case in short_cases:
        dotted, terminal = case.get("start_index"), case.get("end_index")
        if not isinstance(dotted, int) or not isinstance(terminal, int) or dotted < 0 or terminal >= len(rows) or dotted >= terminal:
            trace.append({"status": "UNRESOLVED_INVALID_PATTERN_ISOLATION_INDICES", "source_case": deepcopy(dict(case))})
            continue
        base = rows[dotted]["base_structure_label"] or case.get("base_structure_label")
        terminal_labels = rows[terminal]["labels"]
        if not base:
            trace.append({"status": "UNRESOLVED_BASE_STRUCTURE_MISSING", "dotted_index": dotted, "terminal_index": terminal})
            continue
        if len(terminal_labels) != 1 or terminal_labels[0] not in {":L3", ":L5"}:
            trace.append({"status": "UNRESOLVED_TERMINAL_LABEL_NOT_SINGLE_L3_L5", "dotted_index": dotted,
                          "terminal_index": terminal, "terminal_labels": terminal_labels})
            continue
        if not rows[dotted]["compacted_pattern"] and not rows[dotted]["previously_circled"]:
            trace.append({"status": "UNRESOLVED_DOTTED_BASE_NOT_ATTESTED", "dotted_index": dotted})
            continue

        windows = []
        for size in (3, 5):
            start = terminal - size + 1
            if start < 0 or start > dotted:
                continue
            window = rows[start:terminal + 1]
            if len(window) != size or any(len(x["labels"]) != 1 for x in window):
                trace.append({"status": "WINDOW_HELD_NOT_SINGLE_LABEL_OR_INCOMPLETE", "start_index": start,
                              "end_index": terminal, "required_segments": size})
                continue
            observed = [x["base_structure_label"] if x["index"] == dotted and x["base_structure_label"] else x["labels"][0]
                        for x in window]
            dotted_local = dotted - start
            integrity = _window_integrity(window)
            if integrity["status"] == "FAIL":
                trace.append({"status":"WINDOW_REJECTED_DISCONNECTED_OR_REVERSED","start_index":start,
                              "end_index":terminal,"integrity":integrity})
                continue
            matched_any = False
            for series in STANDARD_SERIES:
                match = _series_match(observed, list(series["labels"]), dotted_local)
                if not match:
                    continue
                matched_any = True
                pair_audits = []
                for j in range(1, len(window)):
                    pair_audits.append({"left_wave_id": window[j-1]["wave_id"], "right_wave_id": window[j]["wave_id"],
                                        **_similarity(window[j-1]["raw"], window[j]["raw"])})
                failed = [x for x in pair_audits if x["status"] == "SIMILARITY_SCREEN_FAILED_DIRECT_COMBINATION_REQUIRES_COMPACTION"]
                untested = [x for x in pair_audits if x["status"] == "SIMILARITY_UNTESTABLE_MISSING_PRICE_OR_TIME_EVIDENCE"]
                if failed:
                    degree_status = "DIRECT_COMBINATION_NOT_SUPPORTED_COMPACTION_REQUIRED"
                elif untested:
                    degree_status = "SAME_DEGREE_UNTESTABLE_MISSING_EVIDENCE"
                else:
                    degree_status = "POSSIBLE_SAME_DEGREE_NOT_PROVEN"
                points = [v for x in window for v in (x["measure"]["start_price"], x["measure"]["end_price"]) if v is not None]
                times = [_dt(x["measure"]["start_timestamp"]) for x in window] + [_dt(x["measure"]["end_timestamp"]) for x in window]
                times = [x for x in times if x is not None]
                group_price_span = max(points) - min(points) if len(points) >= 2 else None
                try:
                    group_duration = (max(times) - min(times)).total_seconds() if len(times) >= 2 else None
                except TypeError:
                    group_duration = None
                boundary_pivots = []
                first_start = window[0]["raw"].get("start") if isinstance(window[0]["raw"].get("start"), Mapping) else {}
                if first_start:
                    boundary_pivots.append({"pivot_id":first_start.get("pivot_id"), "timestamp":first_start.get("timestamp",first_start.get("time")),
                        "price":first_start.get("price",first_start.get("value")), "source_ref":first_start.get("source_ref",window[0]["raw"].get("source_ref"))})
                for part in window:
                    endpoint = part["raw"].get("end") if isinstance(part["raw"].get("end"), Mapping) else {}
                    boundary_pivots.append({"pivot_id":endpoint.get("pivot_id"), "timestamp":endpoint.get("timestamp",endpoint.get("time")),
                        "price":endpoint.get("price",endpoint.get("value")), "source_ref":endpoint.get("source_ref",part["raw"].get("source_ref"))})
                candidates.append({
                    "candidate_id": f"CH4-{case.get('start_index')}-{terminal}-{series['id']}",
                    "source_case_interpretation": case.get("interpretation"),
                    "start_index": start, "end_index": terminal, "dotted_base_index": dotted,
                    "wave_ids": [x["wave_id"] for x in window], "observed_group_labels": observed,
                    "structure_series_id": series["id"], "structure_series_name": series["name"],
                    "pattern_class_candidate": series["class"], "required_segment_count": size,
                    "base_structure_substitutions": match["substitutions"],
                    "chronology_and_pivot_integrity": integrity,
                    "boundary_pivots": boundary_pivots,
                    "evidence_completeness": "COMPLETE" if integrity["status"] == "PASS" and len(boundary_pivots) == len(window)+1 and all(p.get("pivot_id") and p.get("source_ref") for p in boundary_pivots) else "INCOMPLETE",
                    "adjacent_similarity_audit": pair_audits, "degree_screen_status": degree_status,
                    "group_price_span": group_price_span, "group_duration_seconds": group_duration,
                    "test_priority": "PENDING_PARETO_RANK", "status": "STRUCTURE_SERIES_MATCH_CANDIDATE",
                    "next_gate": "CHAPTER_5_PATTERN_CONSTRUCTION_AND_CONFIRMATION; CHAPTER_7_COMPACTION_AND_COMPLEXITY_WHERE_APPLICABLE",
                    "authority": AUTHORITY,
                })
            if not matched_any:
                trace.append({"status": "NO_FIGURE_4_3_STANDARD_SERIES_MATCH", "start_index": start,
                              "end_index": terminal, "observed_group_labels": observed,
                              "x_c3_present": "x:c3" in observed,
                              "note": "Non-standard x:c3 series require the advanced Chapter 8 pathway; not inferred here."})
        if not windows:
            trace.append({"status": "NO_COMPLETE_ADJACENT_3_OR_5_SEGMENT_WINDOW_AVAILABLE",
                          "dotted_index": dotted, "terminal_index": terminal,
                          "required_next_input": "ADDITIONAL_CHRONOLOGICAL_STRUCTURE_LABELS_BEFORE_DOTTED_BASE_OR_COMPACTED_GROUPS"})

    _pareto_priority(candidates)
    candidates.sort(key=lambda x: (0 if x["test_priority"] == "PARETO_FIRST_TEST_TIER" else 1,
                                   x["group_price_span"] if x["group_price_span"] is not None else float("inf"),
                                   x["group_duration_seconds"] if x["group_duration_seconds"] is not None else float("inf"),
                                   x["start_index"], x["structure_series_id"]))
    status = "GROUPING_HYPOTHESES_FOUND" if candidates else ("UNRESOLVED" if short_cases else "NOT_APPLICABLE")
    return {"status": status, "engine_version": ENGINE_VERSION, "source_locators": deepcopy(SOURCE_LOCATORS),
            "authority": AUTHORITY, "source_pattern_isolation_case_count": len(short_cases),
            "candidate_count": len(candidates), "candidates": candidates, "trace": trace,
            "test_order_policy": "PARETO_MINIMUM_OVER_TOTAL_PRICE_SPAN_AND_ELAPSED_TIME; NO_WEIGHTED_SCORE; TIES_RETAINED",
            "similarity_rule": "ADJACENT_WAVES_PASS_IF_PRICE_OR_TIME_SMALLER_OVER_LARGER_RATIO_GE_1_3; PASS_ONLY_INDICATES_POSSIBLE_SAME_DEGREE",
            "canonical_selection": "NONE", "structural_mutation_allowed": False,
            "compaction_allowed": False, "certification_authority": "NONE"}


def build_ch4_standard_series_scan(waves: Sequence[Mapping[str, Any]], pattern_isolation_audit: Mapping[str, Any]) -> dict[str, Any]:
    """Enumerate all Figure 4-3 Standard 3/5 groups inside source-isolated ranges.

    Unlike the dotted-base bridge above, this scanner does not require the final
    label to be :L3/:L5; it therefore preserves Triangle and corrective-series
    cases governed by Figure 4-3 footnote 1. Every candidate remains noncertifying.
    """
    if not isinstance(waves,Sequence) or isinstance(waves,(str,bytes)) or not isinstance(pattern_isolation_audit,Mapping):
        return {"status":"INVALID_INPUT","candidates":[],"trace":[],"canonical_selection":"NONE","structural_mutation_allowed":False}
    rows=[]
    invalid_rows=[]
    for i,raw in enumerate(waves):
        if not isinstance(raw,Mapping):
            invalid_rows.append({"index":i,"reason":"INVALID_WAVE_ROW_NOT_MAPPING","input_type":type(raw).__name__})
            rows.append({"index":i,"raw":{},"wave_id":None,"labels":[],"measure":_measure({})})
            continue
        wid=raw.get("wave_id",raw.get("id"))
        if wid in (None,""):
            invalid_rows.append({"index":i,"reason":"MISSING_SOURCE_WAVE_ID"})
        rows.append({"index":i,"raw":raw,"wave_id":wid,"labels":_labels(raw),"measure":_measure(raw)})
    label_ledger=[]
    for row in rows:
        raw=row["raw"]; labels=list(row["labels"])
        label_ref=raw.get("structure_label_source_ref",raw.get("label_source_ref"))
        pi_ref=raw.get("position_indicator_source_ref")
        status="SOURCE_BOUND" if row.get("wave_id") not in (None,"") and len(labels)==1 and label_ref not in (None,"") and pi_ref not in (None,"") else "UNTESTABLE"
        label_ledger.append({"wave_id":row["wave_id"],"index":row["index"],"labels":labels,
          "label_source_ref":label_ref,"position_indicator_source_ref":pi_ref,"status":status})
    ranges=[]
    for case in (pattern_isolation_audit.get("candidates") or []):
        if not isinstance(case,Mapping): continue
        a,b=case.get("start_index"),case.get("end_index")
        if isinstance(a,int) and isinstance(b,int) and 0 <= a < b < len(rows): ranges.append((a,b,dict(case)))
    candidates=[]; trace=[]
    for a,b,case in ranges:
        for size in (3,5):
            for start in range(a,b-size+2):
                window=rows[start:start+size]
                if len(window)!=size: continue
                if any(x.get('wave_id') in (None,'') or len(x["labels"])!=1 for x in window):
                    trace.append({"status":"HELD_MULTI_OR_MISSING_LABELS","start_index":start,"end_index":start+size-1}); continue
                observed=[]; substitutions=[]; complete=True
                for i,x in enumerate(window):
                    token=x["labels"][0]
                    if x["raw"].get("compacted_pattern") is True or x["raw"].get("previously_circled") is True:
                        token=x["raw"].get("base_structure_label") or token
                    observed.append(token)
                integrity=_window_integrity(window)
                if integrity["status"]=="FAIL":
                    trace.append({"status":"WINDOW_REJECTED_DISCONNECTED_OR_REVERSED","start_index":start,"end_index":start+size-1,"integrity":integrity}); continue
                for series in STANDARD_SERIES:
                    if len(series["labels"])!=size: continue
                    match=_series_match(observed,list(series["labels"]),-1)
                    if not match:
                        # Compacted base Structure may substitute any legal positioned label of same class.
                        subs=[]; ok=True
                        for idx,(got,want) in enumerate(zip(observed,series["labels"])):
                            wildcard=str(want).startswith("ANY")
                            legal_token=_registry.validate_tokens([got])["status"]=="PASS"
                            same_class=_class(got)==(str(want)[3] if wildcard else _class(want))
                            compacted=window[idx]["raw"].get("compacted_pattern") is True or window[idx]["raw"].get("previously_circled") is True or got in (":3",":5","3","5")
                            if wildcard:
                                if not legal_token or not same_class or (str(want).endswith("NON_L") and got.replace(":","").startswith(("L","sL"))): ok=False; break
                            elif got.replace(":","") != str(want).replace(":",""):
                                if not (legal_token and same_class and compacted): ok=False; break
                                subs.append({"index":idx,"observed_base_structure":got,"series_position_requirement":want,"interpretation":"COMPACTED_BASE_CLASS_SUBSTITUTION"})
                        if not ok: continue
                        match={"substitutions":subs}
                    pairs=[{"left_wave_id":window[j-1]["wave_id"],"right_wave_id":window[j]["wave_id"],**_similarity(window[j-1]["raw"],window[j]["raw"])} for j in range(1,size)]
                    failed=any(x["status"].startswith("SIMILARITY_SCREEN_FAILED") for x in pairs)
                    unknown=any(x["status"].startswith("SIMILARITY_UNTESTABLE") for x in pairs)
                    degree="DIRECT_COMBINATION_NOT_SUPPORTED_COMPACTION_REQUIRED" if failed else "SAME_DEGREE_UNTESTABLE_MISSING_EVIDENCE" if unknown else "POSSIBLE_SAME_DEGREE_NOT_PROVEN"
                    points=[v for x in window for v in (x["measure"]["start_price"],x["measure"]["end_price"]) if v is not None]
                    times=[_dt(x["measure"]["start_timestamp"]) for x in window]+[_dt(x["measure"]["end_timestamp"]) for x in window]; times=[v for v in times if v is not None]
                    span=max(points)-min(points) if len(points)>=2 else None
                    duration=(max(times)-min(times)).total_seconds() if len(times)>=2 and len({v.tzinfo for v in times})==1 else None
                    first_start=window[0]["raw"].get("start") if isinstance(window[0]["raw"].get("start"),Mapping) else {}
                    boundary=[{"pivot_id":first_start.get("pivot_id"),"timestamp":window[0]["measure"].get("start_timestamp"),"price":window[0]["measure"].get("start_price"),"source_ref":first_start.get("source_ref",window[0]["raw"].get("source_ref"))}] + [
                      {"pivot_id":(x["raw"].get("end",{}).get("pivot_id") if isinstance(x["raw"].get("end"),Mapping) else None),
                       "timestamp":x["measure"].get("end_timestamp"),"price":x["measure"].get("end_price"),
                       "source_ref":(x["raw"].get("end",{}).get("source_ref",x["raw"].get("source_ref")) if isinstance(x["raw"].get("end"),Mapping) else x["raw"].get("source_ref"))} for x in window]
                    wave_segments=[]
                    for wi,x in enumerate(window):
                        m=x["measure"]
                        if m.get("start_price") is None or m.get("end_price") is None:
                            wave_segments=[]; break
                        start_point=x["raw"].get("start") if isinstance(x["raw"].get("start"),Mapping) else {}
                        end_point=x["raw"].get("end") if isinstance(x["raw"].get("end"),Mapping) else {}
                        start_idx=start_point.get("index",start_point.get("idx",wi))
                        end_idx=end_point.get("index",end_point.get("idx",wi+1))
                        delta=float(m["end_price"])-float(m["start_price"])
                        wave_segments.append({"wave_id":x["wave_id"],"start":{"index":start_idx,"price":m["start_price"]},
                          "end":{"index":end_idx,"price":m["end_price"]},"direction":"UP" if delta>0 else "DOWN" if delta<0 else "FLAT",
                          "source":"NEOWAVE_CH3_RESEARCH_CANDIDATE","status":"RAW","confidence":"DETERMINISTIC","certifying":False})
                    candidates.append({"candidate_id":f"CH4SCAN-{start}-{start+size-1}-{series['id']}","start_index":start,"end_index":start+size-1,
                      "wave_ids":[x["wave_id"] for x in window],"observed_group_labels":observed,"structure_series_id":series["id"],"structure_series_name":series["name"],
                      "pattern_class_candidate":series["class"],"required_segment_count":size,"base_structure_substitutions":match["substitutions"],
                      "chronology_and_pivot_integrity":integrity,"boundary_pivots":boundary,"wave_segments":wave_segments,
                      "evidence_completeness":"COMPLETE" if integrity["status"]=="PASS" and len(wave_segments)==size and all(x.get("source_ref") and x.get("pivot_id") for x in boundary) else "INCOMPLETE",
                      "adjacent_similarity_audit":pairs,"degree_screen_status":degree,"group_price_span":span,"group_duration_seconds":duration,
                      "corrective_footnote_1":"COMPACT_TO_BASE_3_AND_ROUTE_NONSTANDARD" if series.get("corrective") and not _registry.has_L_position(observed[-1]) else "NOT_TRIGGERED",
                      "metrics_basis":"RECOMPUTED_FROM_ORDERED_ENDPOINTS_AND_TIMEZONE_AWARE_BOUNDARIES",
                      "authority":AUTHORITY,"canonical_selection":"NONE","structural_mutation_allowed":False})
    _pareto_priority(candidates)
    candidates.sort(key=lambda x:(0 if x["test_priority"]=="PARETO_FIRST_TEST_TIER" else 1,x["group_price_span"] if x["group_price_span"] is not None else float("inf"),x["group_duration_seconds"] if x["group_duration_seconds"] is not None else float("inf"),x["start_index"],x["structure_series_id"]))
    trace.extend({"status":"UNTESTABLE_INVALID_SOURCE_WAVE_ROW",**x} for x in invalid_rows)
    return {"status":"STANDARD_SERIES_CANDIDATES_FOUND" if candidates else "NO_STANDARD_SERIES_CANDIDATES","engine_version":"CH4-STANDARD-SERIES-SCAN-1.1-NO-SYNTHETIC-WAVE-IDS",
      "source_locators":deepcopy(SOURCE_LOCATORS),"candidate_count":len(candidates),"candidates":candidates,"trace":trace,
      "analysis_window_wave_ids":[x["wave_id"] for x in rows],"monowave_label_ledger":label_ledger,
      "labelled_monowave_count":sum(1 for x in label_ledger if x["status"]=="SOURCE_BOUND"),
      "invalid_source_wave_rows":invalid_rows,
      "unlabelled_or_unbound_monowave_ids":[x["wave_id"] for x in label_ledger if x["status"]!="SOURCE_BOUND"],
      "canonical_selection":"NONE","structural_mutation_allowed":False,"certification_authority":"NONE"}
