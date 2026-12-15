"""Chapter 3 recursive rule-identification and pre-constructive evidence pipeline.

Authority boundary:
- Implements the source-attested R1-R7/condition measurements and source-listed
  structure-label possibilities using the bundled CH3 source list.
- Executes deterministic source cases that are explicitly encoded in the corpus.
- Evaluates Position Indicator templates and Pattern-Isolation boundary candidates
  against the possibility sets; it never deletes candidates solely on a soft match.
- Any paragraph-specific pre-constructive rule not encoded as an executable predicate
  stays UNDETERMINED. No canonical wave-label or Level Lock mutation is permitted.
"""
from __future__ import annotations
from pathlib import Path
from copy import deepcopy
from typing import Any, Mapping, Sequence
import hashlib, importlib.util, json, math, numbers, re, sys
import pandas as pd

ENGINE_VERSION = "CH3-RECURSIVE-PRECONSTRUCTIVE-2.10-CH5-IMMUTABLE-WAVE-PIVOT-LEDGER"
SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
AUTHORITY = "NONCERTIFYING_SOURCE_TRACEABLE_CANDIDATE_EVIDENCE"
STRUCTURAL_MUTATION_ALLOWED = False
CERTIFICATION_AUTHORITY = "NONE"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CH3_ENGINE_PATH = HERE.parent / "NEOWAVE_CH3_PRELIMINARY_ANALYSIS_ENGINE_V1.py"
CH3_LIST_PATH = ROOT / "neowave-corpus" / "ch03_structure_lists.json"
CH3_DOCTRINE_PATH = ROOT / "neowave-corpus" / "ch03_preliminary_analysis.json"
PRECONSTRUCTIVE_PATH = HERE / "neely_preconstructive.py"
SOURCE_PREDICATE_PATH = HERE / "neowave_ch3_source_predicate_engine.py"
RULE1_PRECONSTRUCTIVE_PATH = HERE / "neowave_ch3_rule1_preconstructive.py"
RULE2_PRECONSTRUCTIVE_PATH = HERE / "neowave_ch3_rule2_preconstructive.py"
RULE3_PRECONSTRUCTIVE_PATH = HERE / "neowave_ch3_rule3_preconstructive.py"
RULE4_PRECONSTRUCTIVE_PATH = HERE / "neowave_ch3_rule4_preconstructive.py"
RULE5_PRECONSTRUCTIVE_PATH = HERE / "neowave_ch3_rule5_preconstructive.py"
OHLC_OBSERVATION_PATH = HERE / "neowave_ch3_ohlc_observation.py"
PI_COMPOUND_CONTEXT_PATH = HERE / "neowave_ch3_pi_compound_context.py"
PATTERN_ISOLATION_PATH = HERE / "neowave_ch3_pattern_isolation.py"
MONOWAVE_SEGMENTATION_PATH = HERE / "neowave_ch3_monowave_segmentation.py"
CH4_GROUPING_HANDOFF_PATH = HERE / "neowave_ch4_grouping_handoff.py"
CH5_CONSTRUCTION_HANDOFF_PATH = HERE / "neowave_ch5_construction_handoff.py"
CH5_CONDITIONAL_IMPULSE_PATH = HERE / "neowave_ch5_conditional_impulse.py"
CH5_BREAKING_POINT_CHANNELING_PATH = HERE / "neowave_ch5_breaking_point_channeling.py"


_MODULE_LOAD_CACHE: dict[str, tuple[str, int, int, Any]] = {}


def _load(name: str, path: Path):
    """Load a CH3 dependency once per unchanged source-file signature.

    Chapter-3 context audits call several rule modules repeatedly while the
    recursive candidate graph is built. Re-executing identical module source for
    each call wastes time and memory. Cache by module name + resolved path + file
    signature; a changed source file is always reloaded, so development/runtime
    updates are not hidden behind a stale cache.
    """
    resolved = Path(path).resolve()
    stat = resolved.stat()
    signature = (str(resolved), int(stat.st_mtime_ns), int(stat.st_size))
    cached = _MODULE_LOAD_CACHE.get(name)
    if cached is not None and cached[:3] == signature:
        module = cached[3]
        if sys.modules.get(name) is module:
            return module
    spec = importlib.util.spec_from_file_location(name, resolved)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {resolved}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    _MODULE_LOAD_CACHE[name] = (*signature, mod)
    return mod


def _strict_finite_number(v: Any) -> float | None:
    """Accept real numeric scalars only; bools, strings and non-finite values are invalid."""
    if isinstance(v, bool) or not isinstance(v, numbers.Real):
        return None
    try:
        value = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _timestamp_utc(value: Any):
    """Parse an ISO-like timestamp to UTC; naive values retain the project IST convention."""
    # pandas accepts integers as nanoseconds from epoch; that is not a valid
    # caller-supplied market cutoff and must not silently become 1970.
    if isinstance(value, bool) or isinstance(value, numbers.Real):
        return None
    try:
        parsed = pd.Timestamp(value)
        if pd.isna(parsed):
            return None
        if parsed.tzinfo is None:
            parsed = parsed.tz_localize("Asia/Kolkata")
        return parsed.tz_convert("UTC")
    except Exception:
        return None


def _cutoff_utc(value: Any):
    """Return (UTC timestamp, error); explicit invalid values are never treated as no cutoff."""
    if value is None:
        return None, None
    parsed = _timestamp_utc(value)
    if parsed is None:
        return None, "INVALID_EXPLICIT_AS_OF_CUTOFF"
    return parsed, None


def _source_pivot_ledger(sde_discovery: Mapping[str, Any] | None, timeframe: str,
                         source_sde_level: str = "L2") -> dict[str, Any]:
    """Resolve one immutable SDE level ledger; never substitute another degree."""
    requested_level = str(source_sde_level or "L2").strip().upper()
    base = {"requested_level": requested_level, "level": requested_level,
            "timeframe": str(timeframe), "pivots": {}, "waves": {}, "ledger_sha256": None}
    if requested_level not in {"L1", "L2", "L3", "L4"}:
        return {**base, "status": "INVALID_SOURCE_SDE_LEVEL"}
    if not isinstance(sde_discovery, Mapping):
        return {**base, "status": "NOT_SUPPLIED"}
    timeframes = sde_discovery.get("timeframes")
    ledger = timeframes.get(str(timeframe)) if isinstance(timeframes, Mapping) else sde_discovery
    if not isinstance(ledger, Mapping):
        return {**base, "status": "TIMEFRAME_LEDGER_MISSING"}
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    level = levels.get(requested_level) if isinstance(levels, Mapping) else None
    provided_digest = ledger.get("ledger_sha256")
    if not isinstance(level, Mapping):
        return {**base, "status": f"{requested_level}_SOURCE_LEDGER_MISSING", "ledger_sha256": provided_digest}
    pivots_raw = level.get("pivots")
    waves_raw = level.get("monowaves")
    if (ledger.get("ledger_schema") != "SDE_MONOWAVE_LEDGER_V1" or ledger.get("immutable_snapshot") is not True
            or not isinstance(provided_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", provided_digest)
            or not isinstance(pivots_raw, list) or not isinstance(waves_raw, list)
            or not isinstance(ledger.get("timeframe"), str)
            or ledger.get("timeframe") != str(timeframe)):
        return {**base, "status": "SOURCE_LEDGER_NOT_SEALED_OR_MALFORMED", "ledger_sha256": provided_digest}
    ledger_body = deepcopy(dict(ledger))
    ledger_body.pop("ledger_sha256", None)
    computed_digest = hashlib.sha256(json.dumps(ledger_body, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    if computed_digest != provided_digest:
        return {**base, "status": "SOURCE_LEDGER_DIGEST_MISMATCH", "ledger_sha256": provided_digest}
    pivots: dict[str, Mapping[str, Any]] = {}
    duplicate_pivots: set[str] = set()
    malformed_pivot_rows: list[int] = []
    for pivot_index, pivot in enumerate(pivots_raw):
        if not isinstance(pivot, Mapping) or not isinstance(pivot.get("pivot_id"), str) or not pivot.get("pivot_id").strip():
            malformed_pivot_rows.append(pivot_index)
            continue
        pid = str(pivot.get("pivot_id"))
        if pid in pivots:
            duplicate_pivots.add(pid)
        pivots[pid] = pivot
    waves: dict[str, Mapping[str, Any]] = {}
    duplicate_waves: set[str] = set()
    malformed_wave_rows: list[int] = []
    for wave_index, wave in enumerate(waves_raw):
        if not isinstance(wave, Mapping) or not isinstance(wave.get("id"), str) or not wave.get("id").strip():
            malformed_wave_rows.append(wave_index)
            continue
        wid = str(wave.get("id"))
        if wid in waves:
            duplicate_waves.add(wid)
        waves[wid] = wave
    ledger_valid = bool(pivots and waves) and not duplicate_pivots and not duplicate_waves and not malformed_pivot_rows and not malformed_wave_rows
    if ledger_valid:
        ledger_status = "PASS"
    elif malformed_pivot_rows or malformed_wave_rows:
        ledger_status = "SOURCE_LEDGER_MALFORMED_ROW_IDENTIFIERS"
    else:
        ledger_status = "SOURCE_LEDGER_DUPLICATE_OR_EMPTY_IDENTIFIERS"
    return {**base, "status": ledger_status, "pivots": pivots, "waves": waves,
            "duplicate_pivot_ids": sorted(duplicate_pivots), "duplicate_wave_ids": sorted(duplicate_waves),
            "malformed_pivot_rows": malformed_pivot_rows, "malformed_wave_rows": malformed_wave_rows,
            "ledger_sha256": provided_digest, "ledger_schema": ledger.get("ledger_schema"),
            "timeframe": str(timeframe), "level": requested_level}


def _endpoint_matches_source(endpoint: Mapping[str, Any], pivot: Mapping[str, Any]) -> bool:
    pid = endpoint.get("pivot_id")
    if pid is None or str(pid) != str(pivot.get("pivot_id")):
        return False
    source_price = _strict_finite_number(pivot.get("price"))
    endpoint_price = _strict_finite_number(endpoint.get("price", endpoint.get("value")))
    source_time = _timestamp_utc(pivot.get("timestamp"))
    endpoint_time = _timestamp_utc(endpoint.get("timestamp") or endpoint.get("time"))
    if source_price is None or endpoint_price is None or source_time is None or endpoint_time is None:
        return False
    if not math.isclose(source_price, endpoint_price, rel_tol=1e-12, abs_tol=1e-12) or source_time != endpoint_time:
        return False
    if endpoint.get("index") is not None and pivot.get("index") is not None:
        try:
            if int(endpoint.get("index")) != int(pivot.get("index")):
                return False
        except (TypeError, ValueError, OverflowError):
            return False
    return str(pivot.get("confirmation_state") or "").upper() == "CONFIRMED"


def _blocked_invalid_cutoff_report(timeframe: str, as_of: Any, monowaves: Any) -> dict[str, Any]:
    payload = {"engine": ENGINE_VERSION, "timeframe": str(timeframe), "as_of": str(as_of),
               "status": "BLOCKED_INVALID_CUTOFF", "reason": "INVALID_EXPLICIT_AS_OF_CUTOFF",
               "context_count": 0, "untestable_window_count": 0, "latest_rule_context": None,
               "rule_contexts": [], "monowave_structure_candidate_map": [],
               "position_indicator_template_match_count": 0, "position_indicator_matches": [],
               "pattern_isolation_candidate_count": 0, "pattern_isolation_candidates": [],
               "observation_audit": {"status": "BLOCKED_INVALID_CUTOFF", "context_generation_allowed": False},
               "wave_admission_audit": {"status": "BLOCKED_INVALID_CUTOFF", "input_row_count": len(monowaves or []),
                                        "admitted_row_count": 0, "rejected_row_count": len(monowaves or []),
                                        "records": [{"input_index": i, "status": "REJECTED",
                                                     "reason": "INVALID_EXPLICIT_AS_OF_CUTOFF"} for i, _ in enumerate(monowaves or [])]},
               "window_count": 0, "eligible_window_count": 0, "window_audit": [],
               "untestable_windows": [], "authority": AUTHORITY, "structural_mutation_allowed": False,
               "certification_authority": "NONE"}
    payload["source_snapshot_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return payload


def _float(v: Any) -> float | None:
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except Exception:
        return None


_PREDICATE_COUNT_STATES = ("TRUE", "FALSE", "UNKNOWN")


def _summarize_source_predicate_execution(contexts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate CH3 predicate counts without inventing missing outcomes.

    Several source-rule evaluators can legitimately return an unexecuted state
    (for example, Rule 4 when its condition/category axis is not identified).
    Such results may contain no ``counts`` member.  A missing count vector is
    therefore reported as a coverage gap; it is never converted to zero TRUE,
    zero FALSE, or zero UNKNOWN, and it is never treated as UNKNOWN predicates.

    Only complete, non-negative integer tri-state vectors are aggregated.
    Vectors with a missing key, invalid value, or a mismatch against the
    evaluator's declared predicate count are retained in ``count_gaps`` and
    excluded in full from the numeric totals.
    """
    totals = {state: 0 for state in _PREDICATE_COUNT_STATES}
    executed_context_count = 0
    counted_context_count = 0
    evaluated_context_count = 0
    not_evaluated_context_count = 0
    count_gaps: list[dict[str, Any]] = []

    for index, context in enumerate(contexts):
        result = context.get("source_predicate_execution")
        if not result:
            continue
        executed_context_count += 1
        if not isinstance(result, Mapping):
            count_gaps.append({
                "context_index": index,
                "wave_id": context.get("wave_id"),
                "rule_identifier": context.get("rule_identifier"),
                "condition_identifier": context.get("condition_identifier"),
                "reason": "PREDICATE_RESULT_NOT_A_MAPPING",
                "predicate_count": None,
            })
            continue

        predicates = result.get("predicates")
        declared_count = result.get("predicate_count")
        if type(declared_count) is int and declared_count >= 0:
            expected_count: int | None = declared_count
        elif isinstance(predicates, (list, tuple)):
            expected_count = len(predicates)
        else:
            expected_count = None

        if result.get("execution_state") == "NOT_EVALUATED" or expected_count == 0:
            not_evaluated_context_count += 1
        elif expected_count is None or expected_count > 0:
            evaluated_context_count += 1

        counts = result.get("counts")
        reason = None
        if not isinstance(counts, Mapping):
            reason = "MISSING_COUNTS_MAPPING"
        elif any(state not in counts for state in _PREDICATE_COUNT_STATES):
            reason = "INCOMPLETE_TRI_STATE_COUNT_KEYS"
        elif any(type(counts[state]) is not int or counts[state] < 0 for state in _PREDICATE_COUNT_STATES):
            reason = "INVALID_TRI_STATE_COUNT_VALUE"
        elif expected_count is not None and sum(counts[state] for state in _PREDICATE_COUNT_STATES) != expected_count:
            reason = "COUNTS_TOTAL_DOES_NOT_MATCH_PREDICATE_COUNT"

        if reason:
            count_gaps.append({
                "context_index": index,
                "wave_id": context.get("wave_id"),
                "rule_identifier": context.get("rule_identifier"),
                "condition_identifier": context.get("condition_identifier"),
                "reason": reason,
                "predicate_count": expected_count,
                "reported_counts": dict(counts) if isinstance(counts, Mapping) else None,
                "result_status": result.get("status"),
            })
            continue

        counted_context_count += 1
        for state in _PREDICATE_COUNT_STATES:
            totals[state] += counts[state]

    uncounted_context_count = len(count_gaps)
    known_uncounted_predicate_count = sum(
        gap["predicate_count"] for gap in count_gaps
        if type(gap.get("predicate_count")) is int
    )
    return {
        "executed_context_count": executed_context_count,
        "evaluated_context_count": evaluated_context_count,
        "not_evaluated_context_count": not_evaluated_context_count,
        "counted_context_count": counted_context_count,
        "uncounted_context_count": uncounted_context_count,
        "uncounted_predicate_count": known_uncounted_predicate_count,
        "count_coverage_status": "COMPLETE" if uncounted_context_count == 0 else "PARTIAL_UNAVAILABLE_COUNTS",
        "true_predicate_count": totals["TRUE"],
        "false_predicate_count": totals["FALSE"],
        "unknown_predicate_count": totals["UNKNOWN"],
        "count_gaps": count_gaps,
        "authority": "NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY",
    }


def _ts(w: Mapping[str, Any], side: str) -> str | None:
    point = w.get(side) if isinstance(w.get(side), Mapping) else {}
    return str(point.get("timestamp") or point.get("time") or "") or None


def _price(w: Mapping[str, Any], side: str) -> float | None:
    point = w.get(side) if isinstance(w.get(side), Mapping) else {}
    return _float(point.get("price") if point.get("price") is not None else point.get("value"))


def _magnitude(w: Mapping[str, Any]) -> float | None:
    a = _strict_finite_number(_price(w, "start"))
    b = _strict_finite_number(_price(w, "end"))
    if a is None or b is None or b == a:
        return None
    # Endpoint geometry is authoritative. A caller-provided abs_change is
    # reconciled at the admission boundary and is never used as the operand.
    return abs(b - a)


def _label_key(label: Any) -> str:
    s = str(label or "").strip()
    if s.startswith(":"):
        s = s[1:]
    return s.upper().replace(" ", "")


def _labels_from_source() -> tuple[dict[str, Any], dict[str, Any]]:
    labels = json.loads(CH3_LIST_PATH.read_text(encoding="utf-8"))
    doctrine = json.loads(CH3_DOCTRINE_PATH.read_text(encoding="utf-8"))
    return labels, doctrine


def _rule_labels(rule: int, condition: str | None, source: Mapping[str, Any]) -> list[dict[str, Any]]:
    rules = source.get("rule_lists") or {}
    raw = rules.get(str(rule))
    if rule == 4 and isinstance(raw, Mapping):
        raw = raw.get(str(condition or ""))
    if not isinstance(raw, list):
        return []
    return [{"label": str(x.get("label")), "tier": str(x.get("tier") or "UNKNOWN"),
             "evidence": "SOURCE_TRANSCRIBED_RULE_STRUCTURE_LIST"} for x in raw if isinstance(x, Mapping) and x.get("label")]


def _source_transform(rule: int | None, condition: str | None, source: Mapping[str, Any]) -> dict[str, Any]:
    if rule is None or condition is None:
        return {"status": "UNTESTABLE_MISSING_RULE_OR_CONDITION", "candidate_labels": [], "selected_label": None}
    if rule in (6, 7):
        # Source explicitly says any structure may be possible when no specific
        # paragraph matches and directs the analyst to Position Indicator sequences.
        # It does not supply a fixed R6/R7 structure list; don't fabricate one.
        pred_mod = _load("neowave_ch3_source_predicate_engine", SOURCE_PREDICATE_PATH)
        return {"status":"SOURCE_EXPLICIT_ANY_STRUCTURE_POSSIBLE_POSITION_INDICATORS_REQUIRED",
                "candidate_labels":[], "selected_label":None,
                "candidate_domain":"ANY_SOURCE_DEFINED_STRUCTURE_LABEL",
                "position_indicator_sequences_required":True,
                "source_pages":"PDF physical pages 146-154 (book footer counters 134-142); Rule 6/7 identifier conditions PDF physical pages 107-110",
                "paragraph_predicates_executable":True,
                "individual_predicate_count":pred_mod.source_inventory()["predicate_count"],
                "individual_predicate_executable_count":pred_mod.source_inventory().get("executable_predicate_count", 36),
                "individual_predicate_held_count":pred_mod.source_inventory().get("held_predicate_count", 20),
                "predicate_execution_scope":"56 individually indexed R6/R7 paragraph tests; 36 base tri-state predicates; 20 C/D predicates execute only when valid global M0/M1 and local M0/M2 readings agree on the same condition; divergent or invalid scope remains UNKNOWN",
                "reason":"The source's generic any-structure branch remains; individually transcribed paragraph predicates are executed where evidence is available. No fixed R6/R7 structure list is fabricated."}
    deterministic = source.get("deterministic_source_statement") or {}
    if int(deterministic.get("rule") or -1) == rule and str(deterministic.get("condition")) == condition:
        label = str(deterministic.get("label"))
        return {"status": "SOURCE_EXPLICIT_DETERMINISTIC", "candidate_labels": [{"label": label, "tier": "P", "evidence": "SOURCE_EXPLICIT_DETERMINISTIC_STATEMENT"}],
                "selected_label": label, "selection_authority": "SOURCE_EXPLICIT", "source_deterministic": True}
    candidates = _rule_labels(rule, condition, source)
    if not candidates:
        return {"status": "SOURCE_TRANSFORMATION_NOT_ATTESTED_FOR_RULE", "candidate_labels": [], "selected_label": None,
                "missing_rule_list": f"R{rule}-{condition}"}
    # Fallbacks are recorded in the source-transcribed Layer-8 module rather than
    # the structure-list JSON. Load that inventory rather than silently dropping it.
    fallback_labels = []
    fallback_provenance = None
    if PRECONSTRUCTIVE_PATH.exists():
        pre = _load("neowave_ch3_pipeline_preconstructive", PRECONSTRUCTIVE_PATH)
        for item in pre.fallback(rule, condition):
            fallback_labels.append({"label": item.name, "tier": item.tier, "evidence": "SOURCE_DOCUMENTED_FALLBACK"})
        if fallback_labels:
            fallback_provenance = {"source_module": "neely_preconstructive.py", "source_pages": getattr(pre, "SOURCE_PAGES", {}).get(rule)}
    return {"status": "SOURCE_LIST_CANDIDATES_PARAGRAPH_PREDICATES_UNDERDETERMINED", "candidate_labels": candidates,
            "selected_label": None, "selection_authority": "NONE",
            "fallback_candidates": fallback_labels, "fallback_provenance": fallback_provenance,
            "candidate_selection_note": "List is candidate evidence only; fallback applies only under its encoded precondition that no paragraph places a label; all 150 R1-R5 paragraph predicates are evaluated tri-state; missing evidence remains UNKNOWN and must not be assumed true or false."}


def _connection_audit(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    """Compare adjacent endpoints using pivot identity plus source time/price."""
    a_end = a.get("end") if isinstance(a.get("end"), Mapping) else {}
    b_start = b.get("start") if isinstance(b.get("start"), Mapping) else {}
    a_end_price, b_start_price = _price(a, "end"), _price(b, "start")
    a_end_time, b_start_time = _ts(a, "end"), _ts(b, "start")
    a_pivot_id, b_pivot_id = a_end.get("pivot_id"), b_start.get("pivot_id")
    tolerance = max(0.05, abs(a_end_price) * 1e-5) if a_end_price is not None else None
    price_delta = abs(a_end_price - b_start_price) if a_end_price is not None and b_start_price is not None else None
    checks = {
        "same_pivot_id": bool(a_pivot_id and b_start_pivot_id_equal(a_pivot_id, b_pivot_id)),
        "same_timestamp": bool(a_end_time and b_start_time and a_end_time == b_start_time),
        "price_within_tolerance": bool(price_delta is not None and tolerance is not None and price_delta <= tolerance),
    }
    failures = []
    if not checks["same_pivot_id"]: failures.append("PIVOT_IDENTITY_DISCONTINUITY")
    if not checks["same_timestamp"]: failures.append("PIVOT_TIMESTAMP_DISCONTINUITY")
    if not checks["price_within_tolerance"]: failures.append("PIVOT_PRICE_DISCONTINUITY")
    return {"left_wave_id": a.get("wave_id"), "right_wave_id": b.get("wave_id"),
            "left_end_pivot_id": a_pivot_id, "right_start_pivot_id": b_pivot_id,
            "left_end_timestamp": a_end_time, "right_start_timestamp": b_start_time,
            "left_end_price": a_end_price, "right_start_price": b_start_price,
            "price_delta": price_delta, "price_tolerance": tolerance,
            "checks": checks, "failure_codes": failures, "connected": not failures}


def b_start_pivot_id_equal(left: Any, right: Any) -> bool:
    return bool(left is not None and right is not None and str(left) == str(right))


def _connected(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    return bool(_connection_audit(a, b).get("connected"))


def _direction(w: Mapping[str, Any]) -> str | None:
    a = _strict_finite_number(_price(w, "start"))
    b = _strict_finite_number(_price(w, "end"))
    if a is None or b is None or a == b:
        return None
    return "UP" if b > a else "DOWN"


def _sequence_templates(doctrine: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw = ((doctrine.get("elements") or {}).get("implementation_of_position_indicators") or {}).get("sequences") or {}
    predicate = _load("neowave_ch3_source_predicate_engine", SOURCE_PREDICATE_PATH)
    result = []
    for pi, templates in raw.items():
        for j, template in enumerate(templates if isinstance(templates, list) else []):
            parsed = predicate.parse_pi_template(str(template))
            source_pages = {"F3":[157,157],"c3":[157,158],"x:c3":[158,159],"sL3":[160,160],"L3":[160,160],":5":[161,161],"s5":[161,162],"L5":[162,162]}.get(pi,[157,162])
            result.append({"position_indicator": pi, "template": str(template),
                           "status": parsed["status"], "tokens": parsed.get("labels", []),
                           "connectors": parsed.get("connectors", []),
                           "connector_semantics": parsed.get("connector_semantics", []),
                           "compacted_base3_positions": parsed.get("compacted_base3_positions", []),
                           "source_locator": {"physical_pdf_pages": source_pages,
                               "printed_footer_counters":[source_pages[0]-12,source_pages[1]-12],
                               "source_pdf_sha256":SOURCE_PDF_SHA256},
                           "parse_audit": parsed, "template_index": j})
    return result


def _match_position_indicators(label_rows: list[dict[str, Any]], templates: list[dict[str, Any]],
                               wave_measurements: Mapping[str, Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Match PI label sequences and execute their measurable relative-size checks.

    Template presence alone is not treated as full validation. Every match carries
    tri-state size evidence from the actual wave price lengths; missing measurements
    stay UNRESOLVED and candidate labels are never pruned.
    """
    matches = []
    wave_measurements = wave_measurements or {}
    predicate_mod = _load("neowave_ch3_source_predicate_engine", SOURCE_PREDICATE_PATH)
    for template in templates:
        tokens = template.get("tokens") or []
        if not tokens or len(tokens) > len(label_rows) or template.get("status") != "PARSED_SOURCE_TEMPLATE":
            continue
        normalized = [_label_key(x) for x in tokens]
        for start in range(0, len(label_rows)-len(tokens)+1):
            window = label_rows[start:start+len(tokens)]
            candidate_sets = [{_label_key(x.get("label")) for x in (r.get("candidate_labels") or [])} for r in window]
            if not all(normalized[i] in candidate_sets[i] for i in range(len(tokens))):
                continue
            wave_ids = [r.get("wave_id") for r in window]
            lengths = []
            length_provenance = []
            for row in window:
                wid = str(row.get("wave_id"))
                measured = wave_measurements.get(wid) if isinstance(wave_measurements.get(wid), Mapping) else {}
                value = measured.get("abs_change") if measured else row.get("abs_change", row.get("price_length"))
                try:
                    value = float(value) if value is not None else None
                    if value is not None and (not math.isfinite(value) or value <= 0): value = None
                except (TypeError, ValueError, OverflowError):
                    value = None
                lengths.append(value)
                length_provenance.append({"wave_id":row.get("wave_id"),"value":value,
                    "source":"SDE_ABS_CHANGE" if value is not None else "MISSING_PRICE_LENGTH"})
            pi_validation = predicate_mod.validate_positioned_sequence(
                tokens, {"connectors":template.get("connectors", []), "wave_price_lengths":lengths})
            relative_checks = [x for x in pi_validation.get("checks", []) if x.get("relative_size_check") is True]
            relative_violations = [x for x in relative_checks if x.get("status")=="SOURCE_EXPLICIT_VIOLATION"]
            relative_unresolved = [x for x in relative_checks if str(x.get("status", "")).startswith("UNRESOLVED")]
            relative_status = "SOURCE_EXPLICIT_VIOLATION" if relative_violations else "UNRESOLVED" if relative_unresolved else "PASS" if relative_checks else "NOT_APPLICABLE_NO_SOURCE_SIZE_TEST_FOR_THIS_TEMPLATE"
            matches.append({"position_indicator": template["position_indicator"], "template": template["template"],
                            "start_index": start, "end_index": start+len(tokens)-1,
                            "wave_ids": wave_ids,
                            "labels": tokens, "connectors": template.get("connectors", []),
                            "connector_semantics": template.get("connector_semantics", []),
                            "status": "POSSIBLE_MATCH_FROM_LABEL_CANDIDATE_SETS_NOT_CANONICAL",
                            "relative_size_status":relative_status,
                            "relative_size_check_count":len(relative_checks),
                            "relative_size_violation_count":len(relative_violations),
                            "relative_size_unresolved_count":len(relative_unresolved),
                            "relative_size_checks":relative_checks,
                            "pi_validation_status":pi_validation.get("status"),
                            "wave_price_length_provenance":length_provenance,
                            "source_semantics": "TEMPLATE_MATCH_SUPPORTS_A_CANDIDATE; SIZE_CHECKS_ARE_TRI_STATE; DOES_NOT_DELETE_OTHER_LABELS",
                            "candidate_labels_preserved": True,"selection_authority":"NONE","structural_mutation_allowed":False})
    return matches


def _pattern_isolation(label_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply source's forward-first terminal search, three-label backstep and odd-count check."""
    terminal = {_label_key(x) for x in (":L5", ":L3")}
    starts = {_label_key(x) for x in (":F3", "x:c3", ":L3", ":s5", ":L5")}
    out = []
    first_terminal_index = None
    terminal_labels = []
    for i, row in enumerate(label_rows):
        candidates = {_label_key(x.get("label")) for x in (row.get("candidate_labels") or [])}
        if candidates and candidates.issubset(terminal):
            first_terminal_index = i
            terminal_labels = sorted(candidates)
            break
    if first_terminal_index is None:
        return out
    # The source says move back three Structure labels, then continue backward one
    # wave at a time until a single eligible label is found. The endpoint count
    # must be odd; an even count keeps the search moving backward.
    initial = first_terminal_index - 3
    if initial < 0:
        return [{"status":"UNDERDETERMINED_INSUFFICIENT_THREE_LABEL_BACKSTEP",
                 "terminal_index":first_terminal_index,"terminal_candidates":terminal_labels,
                 "source_locator":"PDF163/footer151","source_pdf_sha256":SOURCE_PDF_SHA256,"authority":"CANDIDATE_ONLY"}]
    chosen = None
    for start in range(initial, -1, -1):
        labels = [_label_key(x.get("label")) for x in (label_rows[start].get("candidate_labels") or [])]
        if len(labels) != 1 or labels[0] not in starts:
            continue
        wave_count = first_terminal_index - start + 1
        if wave_count % 2 == 1:
            chosen = (start, labels[0], wave_count)
            break
    if chosen is None:
        out.append({"status":"UNDERDETERMINED_NO_SINGLE_ELIGIBLE_START_WITH_ODD_WAVE_COUNT",
                    "terminal_index":first_terminal_index,"terminal_candidates":terminal_labels,
                    "initial_backstep_index":initial,"source_locator":"PDF163/footer151","source_pdf_sha256":SOURCE_PDF_SHA256,"authority":"CANDIDATE_ONLY"})
        return out
    start, start_label, wave_count = chosen
    middle_complete = all(bool(label_rows[j].get("candidate_labels")) for j in range(start+1, first_terminal_index))
    out.append({"start_index":start,"end_index":first_terminal_index,
                "start_wave_id":label_rows[start].get("wave_id"),
                "terminal_wave_id":label_rows[first_terminal_index].get("wave_id"),
                "start_label_candidates":[start_label],"terminal_candidates":terminal_labels,
                "intermediate_wave_ids":[label_rows[j].get("wave_id") for j in range(start+1,first_terminal_index)],
                "wave_count_inclusive":wave_count,
                "circle_start":"BEGINNING_OF_START_WAVE" if start_label=="F3" else "END_OF_START_WAVE",
                "circle_end":"END_OF_TERMINAL_WAVE",
                "status":"PATTERN_ISOLATION_CANDIDATE" if middle_complete else "PATTERN_ISOLATION_UNDERDETERMINED",
                "rule":"First forward wave with only L5/L3; step back three labels; continue backward to a single eligible F3/x:c3/L3/s5/L5; endpoint span must contain odd number of waves.",
                "source_locator":"PDF163/footer151","source_pdf_sha256":SOURCE_PDF_SHA256,"authority":"CANDIDATE_ONLY","candidate_labels_not_pruned":True})
    return out


def _rule1_preconstructive_evidence(source_features: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                                    i: int, window: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build only source-safe numeric geometry; qualitative judgments stay explicit."""
    evidence = dict(source_features or {})
    roles: dict[str, Mapping[str, Any]] = {f"M{j}": w for j, w in enumerate(window[:4])}
    for offset, role in ((1,"M(-1)"),(2,"M(-2)"),(3,"M(-3)"),(4,"M(-4)")):
        idx = i - 3 - offset
        if idx >= 0:
            roles[role] = rows[idx]
    for offset, role in ((1,"M4"),(2,"M5"),(3,"M6")):
        idx = i + offset
        if idx < len(rows):
            roles[role] = rows[idx]
    def put(key: str, value: Any) -> None:
        if key not in evidence or evidence.get(key) is None:
            evidence[key] = value
    keymap = {"M(-1)":"m_minus_1", "M(-2)":"m_minus_2", "M(-3)":"m_minus_3", "M(-4)":"m_minus_4",
              "M0":"m0", "M1":"m1", "M2":"m2", "M3":"m3", "M4":"m4", "M5":"m5", "M6":"m6"}
    for role, prefix in keymap.items():
        wave = roles.get(role)
        if not wave: continue
        put(prefix + "_length", _magnitude(wave))
        put(prefix + "_duration", _float(wave.get("bars")))
    m0, m1, m2, m3 = window[:4]
    # A grouped M0 count is known only from explicit member metadata.
    count = m0.get("group_member_count")
    members = m0.get("group_members")
    if count is None and isinstance(members, list): count = len(members)
    if count is not None: put("m0_monowave_count", count)
    # Full M0 retracement is endpoint geometry. It is computed only with explicit
    # alternating directions and actual M0 start/M1 end prices.
    m0_start = _price(m0,"start")
    m1_end = _price(m1,"end")
    d0, d1 = str(m0.get("direction") or "").upper(), str(m1.get("direction") or "").upper()
    retraced = None
    if m0_start is not None and m1_end is not None and d0 in {"UP","DOWN"} and d1 in {"UP","DOWN"}:
        retraced = (d0 == "UP" and d1 == "DOWN" and m1_end <= m0_start) or (d0 == "DOWN" and d1 == "UP" and m1_end >= m0_start)
    if retraced is not None: put("m1_retraces_all_m0", retraced)
    put("m1_retrace_duration", _float(m1.get("bars")))
    put("m0_duration", _float(m0.get("bars")))
    # Positive price-range intersection is an observable condition in 1b; the
    # qualitative "obviously different" and "more vertical" tests remain supplied.
    ranges=[]
    for wave in (m0,m2):
        a,b=_price(wave,"start"),_price(wave,"end")
        ranges.append((min(a,b),max(a,b)) if a is not None and b is not None else None)
    if all(r is not None for r in ranges):
        overlap = min(ranges[0][1],ranges[1][1]) - max(ranges[0][0],ranges[1][0])
        put("m2_shares_price_range_with_m0", overlap > 0)
    # "M1 is not the shortest" is an order statistic of the three explicit lengths.
    prior=_magnitude(roles["M(-1)"]) if "M(-1)" in roles else None
    m1_len=_magnitude(m1);m3_len=_magnitude(m3)
    if prior is not None and m1_len is not None and m3_len is not None:
        put("m1_not_shortest_of_m_minus_1_m1_m3", m1_len > min(prior,m3_len))
    # Rule 3 evidence: derive only objective geometry from the immediately adjacent
    # completed waves. Visual/chart judgments remain explicit source_features.
    m_minus_1 = roles.get("M(-1)")
    m_minus_3 = roles.get("M(-3)")
    m_minus_1_len = _magnitude(m_minus_1) if m_minus_1 else None
    m_minus_3_len = _magnitude(m_minus_3) if m_minus_3 else None
    if m1_len is not None and m_minus_1_len is not None and m_minus_3_len is not None:
        put("m1_longest_of_m_minus_1_m_minus_3", m1_len > m_minus_1_len and m1_len > m_minus_3_len)
    m4 = roles.get("M4")
    m5 = roles.get("M5")
    def full_retrace_fraction(earlier: Mapping[str, Any] | None, later: Mapping[str, Any] | None) -> float | None:
        if not earlier or not later: return None
        e0,e1=_price(earlier,"start"),_price(earlier,"end")
        l0,l1=_price(later,"start"),_price(later,"end")
        ed,ld=_direction(earlier),_direction(later)
        if None in (e0,e1,l0,l1) or ed not in {"UP","DOWN"} or ld not in {"UP","DOWN"} or ed==ld:
            return None
        magnitude=abs(e1-e0)
        if magnitude<=0:return None
        return max(0.0,abs(l1-e1)/magnitude)
    # M3 retracement by M4: endpoint-based, only if both waves are fully specified.
    m3_fraction=full_retrace_fraction(m3,m4)
    if m3_fraction is not None:
        put("m3_retracement_fraction",m3_fraction)
        put("m3_completely_retraced",m3_fraction>=1.0)
        if m4 is not None and m3.get("bars") is not None and m4.get("bars") is not None:
            m3_bars=float(m3.get("bars"));m4_bars=float(m4.get("bars"))
            put("m3_completely_retraced_faster",m3_fraction>=1.0 and m4_bars<m3_bars)
            put("m3_completely_retraced_same_or_faster",m3_fraction>=1.0 and m4_bars<=m3_bars)
            put("m3_completely_retraced_slower",m3_fraction>=1.0 and m4_bars>m3_bars)
            put("m3_completely_retraced_slower_than_formed",m3_fraction>=1.0 and m4_bars>m3_bars)
    # M2 retracement by M3. A slower-than-formation test is objective if the
    # retracement is complete and both durations are known.
    m2_fraction=full_retrace_fraction(m2,m3)
    if m2_fraction is not None and m3.get("bars") is not None and m2.get("bars") is not None:
        put("m2_completely_retraced_by_m3",m2_fraction>=1.0)
        put("m2_retraced_slower_than_formed",m2_fraction>=1.0 and float(m3.get("bars"))>float(m2.get("bars")))
        put("m2_retracement_fraction",m2_fraction)
    # Plain M1 retracement geometry is derivable; the separate source phrase
    # "M1 plus one time unit" remains an explicit source-feature requirement.
    m1_fraction=full_retrace_fraction(m1,m2)
    if m1_fraction is not None and m1.get("bars") is not None and m2.get("bars") is not None:
        put("m1_retracement_fraction",m1_fraction)
        put("m1_fully_retraced_slower_than_formed",m1_fraction>=1.0 and float(m2.get("bars"))>float(m1.get("bars")))
        put("m1_fully_retraced_same_or_faster",m1_fraction>=1.0 and float(m2.get("bars"))<=float(m1.get("bars")))
    # Rule 4 also uses M1/M2 retracement and the M3/M1 ratio as local
    # operands. Derive these only from completed adjacent wave endpoints.
    m1_fraction=full_retrace_fraction(m1,m2)
    if m1_fraction is not None:
        put("m1_retracement_fraction",m1_fraction)
        put("m1_completely_retraced_by_m2",m1_fraction>=1.0)
    m3_len=_magnitude(m3); m1_len=_magnitude(m1); m2_len=_magnitude(m2)
    if m3_len is not None and m1_len:
        put("m3_over_m1",m3_len/m1_len)
    if m3_len is not None and m2_len:
        put("m3_over_m2",m3_len/m2_len)
    # M5 retraces M4 faster is measurable by endpoint and duration; the source's
    # "plus one time unit" nuance is separately supplied and never inferred here.
    m4_fraction=full_retrace_fraction(m4,m5)
    if m4_fraction is not None and m4.get("bars") is not None and m5.get("bars") is not None:
        put("m5_retraces_m4_faster_than_m4_formed",m4_fraction>=1.0 and float(m5.get("bars"))<float(m4.get("bars")))
        put("m4_retraced_faster_than_formed",m4_fraction>=1.0 and float(m5.get("bars"))<float(m4.get("bars")))
    # A single raw monowave row is a monowave unless it explicitly represents a
    # grouped pattern. Never infer group size from a missing member list for M0;
    # M4 is the current SDE segment here, so a missing group count means monowave.
    m4_count=m4.get("group_member_count") if m4 else None
    if m4_count is None and m4 and isinstance(m4.get("group_members"),list): m4_count=len(m4["group_members"])
    if m4 is not None:
        put("m4_is_monowave", True if m4_count is None else int(m4_count)==1)
    # Price-territory non-overlap is derived only from explicit high/low endpoints.
    if m_minus_1 is not None:
        a0,a1=_price(m_minus_1,"start"),_price(m_minus_1,"end")
        b0,b1=_price(m1,"start"),_price(m1,"end")
        if None not in (a0,a1,b0,b1):
            overlap=min(max(a0,a1),max(b0,b1))-max(min(a0,a1),min(b0,b1))
            put("m_minus_1_shares_no_similar_price_territory_with_m1",overlap<=0)
    # M(-1)..M0 and multi-wave aggregate net lengths are not substituted with
    # sums of absolute monowaves. The source uses a grouped length for these tests;
    # they must arrive as explicit source-group evidence.
    return evidence


def _route_predicate_label_placements(*, predicate_result: Mapping[str, Any], window: Sequence[Mapping[str, Any]],
                                      later_waves: Sequence[Mapping[str, Any]], per_wave: dict[str, dict[str, Any]],
                                      timeframe: str, context_wave_ids: Sequence[Any],
                                      earlier_waves: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, Any]]:
    """Place source labels at the exact named wave/center, preserving predicate origin.

    Rule 6a missing-x-wave labels belong on opposite sides of the M1 center. Rule
    6b/7b missing-wave annotations belong at the M2 center; the corresponding
    x:c3? label is routed to the first two explicitly completed post-M2 monowaves
    moving in M1's direction. Incomplete chronology or direction remains UNKNOWN.
    """
    audit=[]
    if len(window)<4:return audit
    m0,m1,m2,m3=window[:4]
    # Some legacy predicate engines surface one source label in both the preferred
    # and conditional projections. Deduplicate exact same predicate/label/target
    # tuples, while preserving same-label alternatives from different predicates.
    placement_items = []
    placement_seen = set()
    for projection, projected_items in (("CANDIDATE", predicate_result.get("candidate_labels") or []),
                                        ("CONDITIONAL", predicate_result.get("conditional_labels") or [])):
        for item in projected_items:
            identity = (item.get("predicate_id"), tuple(item.get("source_predicate_ids") or ()),
                        item.get("label"), item.get("target_wave"), item.get("destination"), item.get("tier"))
            # Prefer the explicit candidate projection where an identical item
            # appears in both legacy arrays. Preserve genuinely conditional rows.
            if identity in placement_seen:
                continue
            placement_seen.add(identity)
            placement_items.append((projection, item))
    for projection, item in placement_items:
        source_ids=item.get("source_predicate_ids") or ([item.get("predicate_id")] if item.get("predicate_id") else [])
        if not source_ids:
            source_ids=[next((p.get("predicate_id") for p in predicate_result.get("predicates",[])
                              if item in (p.get("active_candidate_labels") or [])),None)]
        source_ids=[x for x in source_ids if x]
        if not source_ids: source_ids=[None]
        for source_id in source_ids:
            target=str(item.get("target_wave") or "M1")
            row={"predicate_id":source_id,"label":item.get("label"),"tier":item.get("tier"),
                 "source_target":target,"status":"UNRESOLVED_TARGET"}
            if target in {"M0_CENTER_LEFT","M0_CENTER_RIGHT","M1_CENTER_LEFT","M1_CENTER_RIGHT","M2_CENTER_LEFT","M2_CENTER_RIGHT"}:
                anchor_wave=m0 if target.startswith("M0_") else m1 if target.startswith("M1_") else m2
                anchor_id=str(anchor_wave.get("wave_id") or "")
                bucket=per_wave.setdefault(anchor_id,{"wave_id":anchor_wave.get("wave_id"),"timeframe":str(timeframe),
                    "contexts":[],"candidate_labels":[],"selected_label":None})
                bucket.setdefault("source_positioning_annotations",[])
                side="LEFT" if target.endswith("LEFT") else "RIGHT"
                anchor_name=("M0_CENTER_MISSING_X_WAVE_DOT" if target.startswith("M0_") else
                             "M1_CENTER_MISSING_X_WAVE_CIRCLE" if target.startswith("M1_") else
                             "M2_CENTER_MISSING_WAVE_CIRCLE")
                ann={"predicate_id":source_id,"label":item.get("label"),"tier":item.get("tier"),
                     "anchor_wave_id":anchor_wave.get("wave_id"),"anchor":anchor_name,"side":side,
                     "status":"SOURCE_DIRECTED_CONDITIONAL_CHART_ANNOTATION","candidate_structure_label":False,
                     "source_locator":item.get("source_locator") or ("PDF129-130/footer117-118" if target.startswith("M0_") else "PDF146/footer134" if target.startswith("M1_") else "PDF147-151/footer135-139"),
                     "authority":AUTHORITY}
                if ann not in bucket["source_positioning_annotations"]:bucket["source_positioning_annotations"].append(ann)
                row.update({"status":("PLACED_AS_M0_CENTER_ANNOTATION" if target.startswith("M0_") else
                                       "PLACED_AS_M1_CENTER_ANNOTATION" if target.startswith("M1_") else
                                       "PLACED_AS_M2_CENTER_ANNOTATION"),
                            "target_wave_id":anchor_wave.get("wave_id"),"side":side,"anchor":anchor_name})
            elif target=="POST_M2_FIRST_TWO_SAME_DIRECTION_AS_M1":
                direction=str(m1.get("direction") or "").upper()
                m2_direction=str(m2.get("direction") or "").upper()
                if direction not in {"UP","DOWN"} or m2_direction not in {"UP","DOWN"}:
                    row.update({"status":"UNRESOLVED_M1_OR_M2_DIRECTION","missing_dependencies":["known M1 and M2 direction"]})
                    selected=[]; qualifying=[]; excluded=0
                elif direction==m2_direction:
                    row.update({"status":"UNRESOLVED_M1_M2_DIRECTIONS_NOT_OPPOSITE","missing_dependencies":["M1 and M2 must have opposite directions before applying matching-direction routing"]})
                    selected=[]; qualifying=[]; excluded=0
                else:
                    raw_m2_end=m2.get("end_timestamp") or _ts(m2,"end")
                    if not raw_m2_end:
                        m2_end_ts=None
                    else:
                        try:
                            m2_end_ts=pd.Timestamp(raw_m2_end)
                            if m2_end_ts.tzinfo is None:m2_end_ts=m2_end_ts.tz_localize("Asia/Kolkata")
                            m2_end_ts=m2_end_ts.tz_convert("UTC")
                        except Exception:
                            m2_end_ts=None
                    qualifying=[]; excluded=0
                    # M3 is the first wave immediately after M2 and is part of
                    # the post-M2 destination search. `later_waves` begins after
                    # the four-wave context's M3, so include M3 explicitly.
                    candidate_stream = [m3, *later_waves]
                    candidate_stream_seen = set()
                    for candidate in candidate_stream:
                        candidate_id = str(candidate.get("wave_id") or "")
                        if candidate_id and candidate_id in candidate_stream_seen:
                            continue
                        if candidate_id:
                            candidate_stream_seen.add(candidate_id)
                        state=str(candidate.get("confirmation_state") or "UNKNOWN").upper()
                        explicit_completed=candidate.get("is_completed")
                        state_completed=state in {"COMPLETED","CONFIRMED","COMPLETED_CONFIRMED","CLOSED"}
                        completed=(explicit_completed is True or state_completed) and explicit_completed is not False
                        if not completed or any(x in state for x in ("DEVELOPING","UNCONFIRMED","INCOMPLETE","FUTURE","REJECTED")):
                            excluded+=1;continue
                        if str(candidate.get("direction") or "").upper()!=direction:
                            continue
                        st=candidate.get("start_timestamp") or _ts(candidate,"start")
                        et=candidate.get("end_timestamp") or _ts(candidate,"end")
                        try:
                            st_ts=pd.Timestamp(st);et_ts=pd.Timestamp(et)
                            if st_ts.tzinfo is None:st_ts=st_ts.tz_localize("Asia/Kolkata")
                            if et_ts.tzinfo is None:et_ts=et_ts.tz_localize("Asia/Kolkata")
                            st_ts=st_ts.tz_convert("UTC");et_ts=et_ts.tz_convert("UTC")
                        except Exception:
                            excluded+=1;continue
                        if et_ts<=st_ts or m2_end_ts is None or st_ts<m2_end_ts:
                            excluded+=1;continue
                        qualifying.append((st_ts,et_ts,candidate))
                    qualifying.sort(key=lambda x:(x[0],x[1],str(x[2].get("wave_id"))))
                    selected=[x[2] for x in qualifying[:2]]
                    if m2_end_ts is None:
                        row.update({"status":"UNRESOLVED_M2_END_TIME","missing_dependencies":["valid M2 end timestamp"]})
                row["required_target_count"]=2;row["qualifying_completed_count"]=len(qualifying)
                row["excluded_unconfirmed_or_uncompleted_count"]=excluded
                row["direction_rule"]="SAME_DIRECTION_AS_M1_AND_OPPOSITE_DIRECTION_TO_M2"
                row["target_wave_ids"]=[w.get("wave_id") for w in selected]
                if len(selected)==2:
                    for ordinal,w in enumerate(selected,1):
                        wid=str(w.get("wave_id"));bucket=per_wave.setdefault(wid,{"wave_id":w.get("wave_id"),"timeframe":str(timeframe),
                            "contexts":[],"candidate_labels":[],"selected_label":None})
                        if projection == "CONDITIONAL":
                            bucket.setdefault("conditional_label_candidates", [])
                            label={"label":item.get("label"),"tier":item.get("tier"),"evidence":"SOURCE_PREDICATE_CONDITIONAL_NOT_CONFIRMED",
                                   "predicate_id":source_id,"target_wave_id":w.get("wave_id"),"target_wave_role":f"POST_M2_MATCHING_DIRECTION_{ordinal}",
                                   "placement_ordinal":ordinal,"source_context_wave_ids":list(context_wave_ids),
                                   "source_locator":"PDF147-154/footer135-142"}
                            if label not in bucket["conditional_label_candidates"]: bucket["conditional_label_candidates"].append(label)
                        else:
                            label={"label":item.get("label"),"tier":item.get("tier"),"evidence":"SOURCE_R6B_R7B_MISSING_WAVE_PLACEMENT",
                                   "predicate_id":source_id,"target_wave_id":w.get("wave_id"),"target_wave_role":f"POST_M2_MATCHING_DIRECTION_{ordinal}",
                                   "placement_ordinal":ordinal,"source_context_wave_ids":list(context_wave_ids),
                                   "source_locator":"PDF147-154/footer135-142"}
                            if not any(x.get("predicate_id")==source_id and x.get("placement_ordinal")==ordinal for x in bucket["candidate_labels"]):
                                bucket["candidate_labels"].append(label)
                    row["status"]="PLACED_ON_FIRST_TWO_POST_M2_MONOWAVES_MATCHING_M1_DIRECTION"
                elif row.get("status","UNRESOLVED_TARGET")=="UNRESOLVED_TARGET":
                    row["status"]="UNRESOLVED_INSUFFICIENT_POST_M2_DIRECTION_MATCHES"
                    row["missing_dependencies"]=["two explicitly completed post-M2 monowaves moving in M1 direction"]
                if len(selected)!=2:
                    m2_id=str(m2.get("wave_id") or "")
                    bucket=per_wave.setdefault(m2_id,{"wave_id":m2.get("wave_id"),"timeframe":str(timeframe),
                        "contexts":[],"candidate_labels":[],"selected_label":None})
                    bucket.setdefault("unresolved_source_label_placements",[]).append(dict(row))
            else:
                mapping={"M0":m0,"M1":m1,"M2":m2,"M3":m3}
                if earlier_waves:
                    mapping["M(-1)"]=earlier_waves[-1]
                    if len(earlier_waves)>=2:mapping["M(-2)"]=earlier_waves[-2]
                    if len(earlier_waves)>=3:mapping["M(-3)"]=earlier_waves[-3]
                mapping.update({f"M{j+4}":w for j,w in enumerate(later_waves[:3])})
                target_wave=mapping.get(target)
                if target_wave is None:
                    row["status"]="UNRESOLVED_UNRECOGNIZED_TARGET_WAVE"
                else:
                    wid=str(target_wave.get("wave_id"));bucket=per_wave.setdefault(wid,{"wave_id":target_wave.get("wave_id"),"timeframe":str(timeframe),
                        "contexts":[],"candidate_labels":[],"selected_label":None})
                    if projection == "CONDITIONAL":
                        bucket.setdefault("conditional_label_candidates", [])
                        label={"label":item.get("label"),"tier":item.get("tier"),"evidence":"SOURCE_PREDICATE_CONDITIONAL_NOT_CONFIRMED",
                               "predicate_id":source_id,"target_wave_id":target_wave.get("wave_id"),"target_wave_role":target,
                               "source_locator":item.get("source_locator") or "PDF146-154/footer134-142"}
                        if label not in bucket["conditional_label_candidates"]: bucket["conditional_label_candidates"].append(label)
                    else:
                        label={"label":item.get("label"),"tier":item.get("tier"),"evidence":"SOURCE_PREDICATE_TRUE","predicate_id":source_id,
                               "target_wave_id":target_wave.get("wave_id"),"target_wave_role":target,
                               "source_locator":item.get("source_locator") or "PDF146-154/footer134-142"}
                        if not any(x.get("predicate_id")==source_id and x.get("label")==label["label"] for x in bucket["candidate_labels"]):
                            bucket["candidate_labels"].append(label)
                    row.update({"status":"PLACED_ON_EXPLICIT_TARGET_WAVE","target_wave_id":target_wave.get("wave_id")})
            audit.append(row)
    # Rule 4's M0-center and M0-end instructions are annotations, not
    # Structure labels. Route them to the named wave and preserve their
    # conditional/non-certifying status in the per-wave evidence map.
    for ann in predicate_result.get("annotations") or []:
        atype = ann.get("type")
        target = str(ann.get("target_wave") or "")
        if atype not in {"MISSING_WAVE_POSITION_WARNING", "MISSING_WAVE_DOT", "MISSING_WAVE_CENTER_NOTE"}:
            continue
        anchor_wave = m0 if target.startswith("M0") else m1 if target.startswith("M1") else m2 if target.startswith("M2") else None
        if anchor_wave is None:
            audit.append({"status":"UNRESOLVED_ANNOTATION_TARGET","annotation":dict(ann)})
            continue
        wid = str(anchor_wave.get("wave_id") or "")
        bucket = per_wave.setdefault(wid,{"wave_id":anchor_wave.get("wave_id"),"timeframe":str(timeframe),
                                          "contexts":[],"candidate_labels":[],"selected_label":None})
        bucket.setdefault("source_positioning_annotations",[])
        side = ann.get("side")
        if target == "M0_CENTER_RIGHT": anchor = "M0_CENTER_MISSING_X_WAVE_DOT"
        elif target == "M0_CENTER_LEFT": anchor = "M0_CENTER_MISSING_X_WAVE_DOT"
        elif target == "M0_CENTER": anchor = "M0_CENTER_MISSING_X_WAVE_DOT"
        elif target == "M0.end": anchor = "M0_END"
        else: anchor = target
        positioned = {"predicate_id":ann.get("predicate_id"),"label":ann.get("label"),
                      "annotation_type":atype,"anchor_wave_id":anchor_wave.get("wave_id"),
                      "anchor":anchor,"side":side,"note":ann.get("note"),
                      "status":"SOURCE_DIRECTED_CONDITIONAL_CHART_ANNOTATION",
                      "candidate_structure_label":False,"source_locator":ann.get("source_locator"),
                      "authority":AUTHORITY}
        if positioned not in bucket["source_positioning_annotations"]:
            bucket["source_positioning_annotations"].append(positioned)
        audit.append({"predicate_id":ann.get("predicate_id"),"label":ann.get("label"),
                      "source_target":target,"target_wave_id":anchor_wave.get("wave_id"),
                      "status":"PLACED_AS_SOURCE_POSITIONING_ANNOTATION","candidate_structure_label":False})
    return audit



def _rule5_preconstructive_evidence(source_features: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                                    i: int, window: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Add only directly measurable Rule 5 operands; preserve qualitative unknowns."""
    e=_rule1_preconstructive_evidence(source_features,rows,i,window)
    m0,m1,m2,m3=window[:4]
    roles={"m_minus_1":rows[i-4] if i-4>=0 else None,
           "m_minus_2":rows[i-5] if i-5>=0 else None,
           "m_minus_3":rows[i-6] if i-6>=0 else None,
           "m_minus_4":rows[i-7] if i-7>=0 else None,
           "m4":rows[i+1] if i+1<len(rows) else None,
           "m5":rows[i+2] if i+2<len(rows) else None,
           "m6":rows[i+3] if i+3<len(rows) else None}
    def put(k,v):
        if e.get(k) is None and v is not None: e[k]=v
    def length(w): return _magnitude(w) if w is not None else None
    # Explicit M2 cardinality: absence of group metadata is UNKNOWN, not <=3.
    count=m2.get("group_member_count")
    if count is None and isinstance(m2.get("group_members"),list): count=len(m2["group_members"])
    if count is not None:
        put("m2_group_gt_3",int(count)>3); put("m2_group_le_3",int(count)<=3); put("m2_group_count",int(count))
    # Strict observable price-range intersection for named wave pairs.
    def share(a,b):
        if a is None or b is None: return None
        a0,a1=_price(a,"start"),_price(a,"end"); b0,b1=_price(b,"start"),_price(b,"end")
        if None in (a0,a1,b0,b1): return None
        return min(max(a0,a1),max(b0,b1))-max(min(a0,a1),min(b0,b1))>0
    for key,a,b,invert in (("m1_m3_share_price_range",m1,m3,False),
                           ("m_minus_1_m1_share_price_range",roles["m_minus_1"],m1,False),
                           ("m_minus_2_m0_no_similar_price_territory",roles["m_minus_2"],m0,True)):
        v=share(a,b)
        if v is not None: put(key,(not v) if invert else v)
    # Derive non-shortest order statistics only from the named individual waves.
    mm1,mm2,mm3=length(roles["m_minus_1"]),length(roles["m_minus_2"]),length(roles["m_minus_3"])
    m0l,m1l,m2l,m3l=map(length,(m0,m1,m2,m3)); m4l=length(roles["m4"])
    if None not in (mm1,mm3,m1l): put("m_minus_1_not_shortest_of_m_minus_3_m_minus_1_m1",mm1>min(mm3,m1l))
    if None not in (mm2,m0l,m2l): put("m0_not_shortest_of_m_minus_2_m0_m2",m0l>min(mm2,m2l))
    if None not in (m0l,m2l,m4l): put("m2_not_shortest_of_m0_m2_m4",m2l>min(m0l,m4l))
    for key,num,den in (("m4_over_m2",m4l,m2l),("m4_over_m0",m4l,m0l),
                        ("m1_over_m_minus_1",m1l,mm1),("m_minus_1_over_m0",mm1,m0l),
                        ("m_minus_2_over_m_minus_1",mm2,mm1),
                        ("m_minus_3_over_m_minus_2",mm3,mm2)):
        if num is not None and den is not None and den>0: put(key,num/den)
    # Source labels are inputs only. This engine never writes or promotes them.
    labels=e.get("m1_current_structure_labels")
    if isinstance(labels,list):
        put("m1_current_structure_has_f3",any("F3" in str(x) for x in labels))
    prior_labels=e.get("m_minus_1_current_structure_labels")
    if isinstance(prior_labels,list):
        put("m_minus_1_has_c3_structure_label",any("c3" in str(x).lower() for x in prior_labels))
    # Rule 5a's first-three aggregate is net first-to-third displacement only
    # when an explicit group of at least three M2 members exists.
    if e.get("m2_first_three_retracement_fraction") is None:
        first3=e.get("first_three_m2_retrace_of_m1")
        if first3 is not None: put("m2_first_three_retracement_fraction",first3)
    # Preserve grouped price coverage as explicit evidence; never approximate it
    # with sums of absolute member lengths. Qualitative and time-return flags
    # must likewise remain explicit in source_features.
    m1_count=m1.get("group_member_count")
    if m1_count is None and isinstance(m1.get("group_members"),list): m1_count=len(m1["group_members"])
    if m1_count is not None: put("m1_is_monowave",int(m1_count)==1)
    elif m1.get("wave_id"): put("m1_is_monowave",True)
    return e

def run_ch3_recursive_pipeline(*, monowaves: Sequence[Mapping[str, Any]], timeframe: str,
                               as_of: Any = None, observation_groups: Mapping[str, Any] | None = None,
                               positioned_label_sequence: Sequence[Any] | None = None,
                               position_sequence_evidence: Mapping[str, Any] | None = None,
                               ohlc_bars: Sequence[Mapping[str, Any]] | None = None,
                               ohlc_bars_complete: bool = False,
                               m1_wave_id: str | None = None,
                               compacted_m2: bool = False,
                               m0_ohlc_bars: Sequence[Mapping[str, Any]] | None = None,
                               compacted_m0: bool = False,
                               m0_group_start_time: Any = None,
                               pattern_isolation_waves: Sequence[Mapping[str, Any]] | None = None,
                               adjacent_pattern_complexity_evidence: Sequence[Mapping[str, Any]] | None = None,
                               sde_discovery: Mapping[str, Any] | None = None,
                               source_sde_level: str = "L2",
                               sde_ohlc_bars: Sequence[Mapping[str, Any]] | None = None,
                               compacted_pattern_special_cases: Sequence[Mapping[str, Any]] | None = None,
                               ordered_chart_points: Sequence[Mapping[str, Any]] | None = None,
                               chart_points_anchor_index: int | None = None,
                               chart_points_initial_direction: str | None = None,
                               chart_points_source_dataset_ref: str | None = None) -> dict[str, Any]:
    """Run R/condition measurement, source-list transform, PI template match and Pattern Isolation.

    `monowaves` must be source SDE chronological waves. The function returns every
    eligible context and retains all underdetermined alternatives.
    """
    cutoff_ts, cutoff_error = _cutoff_utc(as_of)
    if cutoff_error:
        return _blocked_invalid_cutoff_report(timeframe, as_of, monowaves)
    source, doctrine = _labels_from_source()
    ch3 = _load("neowave_ch3_pipeline_ch3_engine", CH3_ENGINE_PATH)
    source_monowave_segmentation = {"status": "NOT_SUPPLIED", "completed_monowaves": [],
        "authority": "NONCERTIFYING_SOURCE_OBSERVATION_EVIDENCE_ONLY", "structural_mutation_allowed": False}
    source_sde_reconciliation = {"status": "NOT_SUPPLIED", "comparisons": [],
        "selection": "NONE", "structural_mutation_allowed": False, "certifying": False}
    if ordered_chart_points is not None:
        segmentation_mod = _load("neowave_ch3_monowave_segmentation", MONOWAVE_SEGMENTATION_PATH)
        source_monowave_segmentation = segmentation_mod.segment_ordered_chart_points(
            ordered_chart_points, anchor_index=chart_points_anchor_index,
            initial_direction=chart_points_initial_direction,
            source_dataset_ref=chart_points_source_dataset_ref)
        if isinstance(sde_discovery, Mapping):
            sde_ledger = sde_discovery.get("timeframes", {}).get(str(timeframe), sde_discovery) if isinstance(sde_discovery.get("timeframes", {}), Mapping) else sde_discovery
            level_reconciliations = {}
            levels_payload = sde_ledger.get("levels") if isinstance(sde_ledger.get("levels"), Mapping) else {}
            for level_name, level_payload in levels_payload.items():
                if not isinstance(level_payload, Mapping) or not isinstance(level_payload.get("monowaves"), list):
                    continue
                pivot_map = {str(p.get("pivot_id")): p for p in (level_payload.get("pivots") or [])
                             if isinstance(p, Mapping) and p.get("pivot_id") is not None}
                enriched_waves = []
                for raw_wave in level_payload["monowaves"]:
                    if not isinstance(raw_wave, Mapping):
                        enriched_waves.append({}); continue
                    item = dict(raw_wave)
                    for side in ("start", "end"):
                        endpoint = item.get(side) if isinstance(item.get(side), Mapping) else {}
                        pivot = pivot_map.get(str(endpoint.get("pivot_id")))
                        if pivot:
                            item[side] = {**dict(endpoint), "timestamp": pivot.get("timestamp"),
                                          "price": pivot.get("price"), "source_index": pivot.get("index")}
                    enriched_waves.append(item)
                level_reconciliations[str(level_name)] = segmentation_mod.reconcile_sde_monowaves(
                    source_monowave_segmentation.get("completed_monowaves", []), enriched_waves)
            states = [v.get("status") for v in level_reconciliations.values()]
            aggregate = "MATCH" if states and all(x == "MATCH" for x in states) else                         "DIVERGENT" if any(x == "DIVERGENT" for x in states) else "UNKNOWN"
            source_sde_reconciliation = {"status": aggregate, "by_sde_degree": level_reconciliations,
                "selection": "NONE; NO SDE DEGREE OR SOURCE SEGMENTATION IS PREFERRED",
                "structural_mutation_allowed": False, "certifying": False}
    rows = []
    source_ledger = _source_pivot_ledger(sde_discovery, str(timeframe), source_sde_level=source_sde_level)
    input_rows = list(monowaves or [])
    id_counts: dict[str, int] = {}
    for raw in input_rows:
        if isinstance(raw, Mapping) and raw.get("id") is not None:
            key = str(raw.get("id")); id_counts[key] = id_counts.get(key, 0) + 1
    admission_records: list[dict[str, Any]] = []
    geometry_rejections = 0
    for input_index, raw in enumerate(input_rows):
        record: dict[str, Any] = {"input_index": input_index, "status": "REJECTED", "wave_id": None, "reasons": []}
        if not isinstance(raw, Mapping):
            record["reasons"] = ["MONOWAVE_ROW_NOT_A_MAPPING"]
            admission_records.append(record)
            continue
        wave_id = str(raw.get("id")) if raw.get("id") is not None else None
        record["wave_id"] = wave_id
        if not wave_id:
            record["reasons"].append("MONOWAVE_ID_REQUIRED")
        elif id_counts.get(wave_id, 0) != 1:
            record["reasons"].append("MONOWAVE_ID_NOT_UNIQUE")
        if source_ledger.get("status") != "PASS":
            record["reasons"].append("SOURCE_PIVOT_LEDGER_" + str(source_ledger.get("status")))
        source_wave = source_ledger.get("waves", {}).get(wave_id) if wave_id else None
        if not isinstance(source_wave, Mapping):
            record["reasons"].append(f"MONOWAVE_NOT_PRESENT_IN_SDE_{source_ledger.get('level') or source_sde_level}_LEDGER")
        row_state = str(raw.get("confirmation_state") or "UNKNOWN").strip().upper()
        source_state = str((source_wave or {}).get("confirmation_state") or "UNKNOWN").strip().upper()
        if row_state != "CONFIRMED" or source_state != "CONFIRMED":
            record["reasons"].append("MONOWAVE_OR_SDE_SOURCE_NOT_CONFIRMED")
        endpoint_payloads = {}
        for side in ("start", "end"):
            endpoint = raw.get(side) if isinstance(raw.get(side), Mapping) else {}
            source_endpoint = (source_wave or {}).get(side) if isinstance((source_wave or {}).get(side), Mapping) else {}
            pivot_id = endpoint.get("pivot_id")
            source_pivot_id = source_endpoint.get("pivot_id")
            if pivot_id is None or source_pivot_id is None or str(pivot_id) != str(source_pivot_id):
                record["reasons"].append(f"{side.upper()}_PIVOT_REFERENCE_MISSING_OR_MISMATCHED")
                continue
            pivot = source_ledger.get("pivots", {}).get(str(pivot_id))
            if not isinstance(pivot, Mapping):
                record["reasons"].append(f"{side.upper()}_PIVOT_NOT_IN_SOURCE_LEDGER")
                continue
            if not _endpoint_matches_source(endpoint, pivot) or not _endpoint_matches_source(source_endpoint, pivot):
                record["reasons"].append(f"{side.upper()}_PIVOT_NOT_CONFIRMED_OR_ENDPOINT_MISMATCH")
                continue
            endpoint_payloads[side] = {"price": _strict_finite_number(pivot.get("price")),
                                       "timestamp": pivot.get("timestamp"), "pivot_id": str(pivot_id),
                                       "source_index": pivot.get("index")}
        if len(endpoint_payloads) == 2:
            start_price = endpoint_payloads["start"]["price"]
            end_price = endpoint_payloads["end"]["price"]
            if start_price is None or end_price is None or start_price == end_price:
                record["reasons"].append("SOURCE_ENDPOINT_GEOMETRY_INVALID_OR_FLAT")
            else:
                signed_delta = end_price - start_price
                derived_magnitude = abs(signed_delta)
                derived_direction = "UP" if signed_delta > 0 else "DOWN"
                supplied_direction = raw.get("direction")
                if supplied_direction is not None and str(supplied_direction).strip().upper() != derived_direction:
                    record["reasons"].append("CALLER_DIRECTION_CONTRADICTS_SOURCE_ENDPOINTS")
                if raw.get("abs_change") is not None:
                    supplied_magnitude = _strict_finite_number(raw.get("abs_change"))
                    if supplied_magnitude is None or not math.isclose(supplied_magnitude, derived_magnitude, rel_tol=1e-9, abs_tol=1e-9):
                        record["reasons"].append("CALLER_ABS_CHANGE_CONTRADICTS_SOURCE_ENDPOINTS")
                if raw.get("price_change") is not None:
                    supplied_delta = _strict_finite_number(raw.get("price_change"))
                    if supplied_delta is None or not math.isclose(supplied_delta, signed_delta, rel_tol=1e-9, abs_tol=1e-9):
                        record["reasons"].append("CALLER_PRICE_CHANGE_CONTRADICTS_SOURCE_ENDPOINTS")
        else:
            derived_direction = None
            derived_magnitude = None
        raw_start_endpoint = raw.get("start") if isinstance(raw.get("start"), Mapping) else {}
        raw_end_endpoint = raw.get("end") if isinstance(raw.get("end"), Mapping) else {}
        # Timestamp validity/cutoff diagnostics use the caller's observed
        # endpoint even when its pivot reference is rejected. A pivot-ID mismatch
        # must not be misreported as an invalid/missing timestamp.
        end_utc = _timestamp_utc(endpoint_payloads.get("end", {}).get("timestamp") or raw_end_endpoint.get("timestamp") or raw_end_endpoint.get("time"))
        if end_utc is None:
            record["reasons"].append("SOURCE_END_TIMESTAMP_INVALID")
        elif cutoff_ts is not None and end_utc > cutoff_ts:
            record["reasons"].append("MONOWAVE_ENDS_AFTER_IMMUTABLE_CUTOFF")
        start_utc = _timestamp_utc(endpoint_payloads.get("start", {}).get("timestamp") or raw_start_endpoint.get("timestamp") or raw_start_endpoint.get("time"))
        if start_utc is None:
            record["reasons"].append("SOURCE_START_TIMESTAMP_INVALID")
        elif end_utc is not None and end_utc <= start_utc:
            record["reasons"].append("SOURCE_MONOWAVE_TIMESTAMP_ORDER_INVALID")
        if record["reasons"]:
            geometry_rejections += 1
            admission_records.append(record)
            continue
        start_ts = str(endpoint_payloads["start"]["timestamp"])
        end_ts = str(endpoint_payloads["end"]["timestamp"])
        bars_value = raw.get("bars")
        bars_number = _strict_finite_number(bars_value) if bars_value is not None else 0.0
        if bars_number is None or bars_number < 0:
            bars_number = 0.0
        admitted = {"wave_id": wave_id, "direction": derived_direction,
                    "start": {**dict(raw.get("start") or {}), **endpoint_payloads["start"]},
                    "end": {**dict(raw.get("end") or {}), **endpoint_payloads["end"]},
                    "abs_change": derived_magnitude, "signed_change": end_price - start_price,
                    "bars": int(bars_number), "start_timestamp": start_ts, "end_timestamp": end_ts,
                    "input_index": input_index, "confirmation_state": "CONFIRMED",
                    "source_degree": raw.get("degree_candidate") or raw.get("source_degree") or source_ledger.get("level"),
                    "source_features": dict(raw.get("source_features") or raw.get("measurements") or {}),
                    "group_members": raw.get("group_members") if isinstance(raw.get("group_members"), list) else None,
                    "group_member_count": raw.get("group_member_count"),
                    "observation": dict(raw.get("observation") or {})}
        rows.append(admitted)
        record["status"] = "ADMITTED"
        record["reasons"] = []
        record["geometry"] = {"derived_direction": derived_direction, "derived_abs_change": derived_magnitude,
                              "signed_delta": end_price - start_price,
                              "start_pivot_id": endpoint_payloads["start"]["pivot_id"],
                              "end_pivot_id": endpoint_payloads["end"]["pivot_id"]}
        admission_records.append(record)
    # Preserve the caller's SDE sequence order. Sorting after admission could
    # silently repair a malformed/reordered source list and create false windows.
    wave_admission_audit = {
        "status": ("BLOCKED_SOURCE_PIVOT_LEDGER" if source_ledger.get("status") != "PASS" else
                   "NO_ADMISSIBLE_CONFIRMED_WAVES" if not rows else
                   "PASS" if len(rows) == len(input_rows) else "PARTIAL_ADMISSION"),
        "source_pivot_ledger_status": source_ledger.get("status"),
        "source_pivot_ledger_sha256": source_ledger.get("ledger_sha256"),
        "source_pivot_ledger_level": source_ledger.get("level"),
        "requested_source_sde_level": source_ledger.get("requested_level"),
        "input_row_count": len(input_rows), "admitted_row_count": len(rows),
        "rejected_row_count": sum(1 for x in admission_records if x.get("status") != "ADMITTED"),
        "geometry_rejection_count": geometry_rejections, "records": admission_records,
        "context_generation_requires": ["CONFIRMED_MONOWAVE", "CONFIRMED_SOURCE_START_PIVOT",
                                        "CONFIRMED_SOURCE_END_PIVOT", "SOURCE_ENDPOINT_GEOMETRY_MATCH",
                                        "IMMUTABLE_CUTOFF", "EXACT_SOURCE_SDE_LEVEL", "ADJACENT_INPUT_WINDOW",
                                        "IDENTICAL_SHARED_PIVOT_ID_TIMESTAMP_AND_PRICE"]}
    # Any row without source-pivot authority remains visible in the audit ledger
    # and cannot be converted into a Rule context.
    contexts = []
    per_wave: dict[str, dict[str, Any]] = {}
    window_audit: list[dict[str, Any]] = []
    untestable_windows: list[dict[str, Any]] = []
    admitted_by_input_index = {int(row.get("input_index")): row for row in rows}
    admission_by_input_index = {int(item.get("input_index")): item for item in admission_records}

    # Enumerate the source-input windows before filtering. Four consecutive
    # input rows produce one M0-M3 candidate window, even when one is rejected.
    for window_start in range(max(0, len(input_rows) - 3)):
        input_indices = list(range(window_start, window_start + 4))
        admission_rows = [admission_by_input_index.get(index, {
            "input_index": index, "status": "REJECTED", "wave_id": None,
            "reasons": ["ADMISSION_RECORD_MISSING"]}) for index in input_indices]
        wave_ids = [row.get("wave_id") for row in admission_rows]
        window_id = f"CH3-{str(timeframe).upper()}-M0M3-{window_start:04d}"
        failed_admissions = [dict(row) for row in admission_rows if row.get("status") != "ADMITTED"]
        record = {"window_id": window_id, "input_indices": input_indices,
                  "wave_ids": wave_ids, "source_sde_level": source_ledger.get("level"),
                  "eligible": False, "status": None, "reason_codes": [],
                  "ineligible_monowaves": failed_admissions}
        if failed_admissions:
            record["status"] = "INELIGIBLE_MONOWAVE_ADMISSION"
            record["reason_codes"] = sorted({reason for row in failed_admissions for reason in (row.get("reasons") or [])})
            window_audit.append(record)
            untestable_windows.append({**record, "status": "UNTESTABLE_MONOWAVE_ADMISSION"})
            continue

        window = [admitted_by_input_index[index] for index in input_indices]
        directions = [str(w.get("direction") or "UNKNOWN").upper() for w in window]
        connection_checks = [_connection_audit(window[j], window[j + 1]) for j in range(3)]
        failures = sorted({code for check in connection_checks for code in (check.get("failure_codes") or [])})
        if failures:
            record.update({"status": "INELIGIBLE_SOURCE_CONNECTIVITY", "reason_codes": failures,
                           "connection_checks": connection_checks, "directions": directions})
            window_audit.append(record)
            untestable_windows.append(dict(record))
            continue
        if any(directions[j] == directions[j + 1] for j in range(3)):
            record.update({"status": "INELIGIBLE_NONALTERNATING_DIRECTIONS",
                           "reason_codes": ["NONALTERNATING_MONOWAVE_DIRECTIONS"],
                           "connection_checks": connection_checks, "directions": directions})
            window_audit.append(record)
            untestable_windows.append(dict(record))
            continue
        if any(not _magnitude(w) for w in window):
            record.update({"status": "INELIGIBLE_ZERO_MAGNITUDE_OPERAND",
                           "reason_codes": ["ZERO_MAGNITUDE_MONOWAVE"],
                           "connection_checks": connection_checks, "directions": directions})
            window_audit.append(record)
            untestable_windows.append(dict(record))
            continue

        # The window is composed only of adjacent original input rows. Build a
        # contiguous admitted run for source rules that inspect M(-n)/M(+n).
        run_start = window_start
        while run_start > 0 and (run_start - 1) in admitted_by_input_index:
            previous = admitted_by_input_index[run_start - 1]
            current = admitted_by_input_index[run_start]
            if not _connected(previous, current):
                break
            run_start -= 1
        run_end = window_start + 3
        while (run_end + 1) in admitted_by_input_index:
            current = admitted_by_input_index[run_end]
            following = admitted_by_input_index[run_end + 1]
            if not _connected(current, following):
                break
            run_end += 1
        contiguous_run = [admitted_by_input_index[index] for index in range(run_start, run_end + 1)]
        local_m3_index = window_start + 3 - run_start
        record.update({"status": "ELIGIBLE_CONNECTED_MONOWAVE_WINDOW", "eligible": True,
                       "reason_codes": [], "connection_checks": connection_checks,
                       "directions": directions, "direction_alternation_verified": True,
                       "start_pivot_id": window[0]["start"].get("pivot_id"),
                       "end_pivot_id": window[3]["end"].get("pivot_id"),
                       "source_monowave_ids": wave_ids})
        window_audit.append(record)

        i = local_m3_index
        rows_for_context = contiguous_run
        # `window` remains the exact four source rows for this M0-M3 context.
        ids = [w.get("wave_id") for w in window]
        m0, m1, m2, m3 = window
        a0, a1, a2, a3 = (w["abs_change"] for w in window)
        ratio_m2_m1 = a2 / a1
        ratio_m0_m1 = a0 / a1
        ratio_m3_m2 = a3 / a2
        rule_id, rule_name = ch3.classify_rule(ratio_m2_m1)
        condition = ch3.condition_for(rule_id, ratio_m0_m1) if rule_id else None
        category = None
        category_status = "NOT_APPLICABLE"
        if rule_id == 4:
            category = "i" if 1.0 <= ratio_m3_m2 < 1.618 else "ii" if 1.618 <= ratio_m3_m2 <= 2.618 else "iii" if ratio_m3_m2 > 2.618 else None
            category_status = "COMPUTED_SOURCE_BOUNDARY" if category else "UNTESTABLE"
        # Structure transformation applies to M1 in the R/condition context M0-M1-M2.
        transform = _source_transform(rule_id, condition, source)
        source_predicate_result = None
        source_features = {}
        # Explicit paragraph measurements supplied alongside a monowave take precedence.
        for wave in window:
            source_features.update(wave.get("source_features") or {})
            source_features.update(wave.get("observation") or {})
        # Two C/D source readings must be evaluated side by side. The global
        # Rule Identifier remains M0/M1; local PCL C/D headings say M0/M2.
        # Explicitly supplied ratio evidence takes precedence over the direct
        # monowave magnitude ratio; neither is silently substituted for the other.
        explicit_m0_m1 = _float(source_features.get("m0_over_m1"))
        explicit_m0_m2 = _float(source_features.get("m0_over_m2"))
        def group_count(w):
            value=w.get("group_member_count")
            if value is None and isinstance(w.get("group_members"),list): value=len(w["group_members"])
            try: return int(value) if value is not None else None
            except (TypeError,ValueError): return None
        grouped_m0_m1_operands = any((group_count(w) or 0)>1 for w in (m0,m1))
        grouped_m0_m2_operands = any((group_count(w) or 0)>1 for w in (m0,m2))
        # A global M0/M1 or local M0/M2 ratio may participate in the agreement
        # gate only when its measurement scope is explicit. The classifier's
        # legacy ratio remains visible, but grouped ABS_CHANGE proxies cannot
        # prove that both source readings use the same group-net operands.
        explicit_m0_m1_valid = source_features.get("m0_over_m1_source_scope_valid")
        if explicit_m0_m1 is not None and explicit_m0_m1_valid is not False:
            measured_m0_m1=explicit_m0_m1
            m0_m1_ratio_provenance="EXPLICIT_SOURCE_FEATURE"
            m0_m1_scope_valid=True
        elif grouped_m0_m1_operands:
            measured_m0_m1=ratio_m0_m1
            m0_m1_ratio_provenance="WITHHELD_GROUP_NET_LENGTH_NOT_EXPLICIT"
            m0_m1_scope_valid=False
        else:
            measured_m0_m1=ratio_m0_m1
            m0_m1_ratio_provenance="DERIVED_ABS_CHANGE_PROXY_SINGLE_WAVE_OPERANDS"
            m0_m1_scope_valid=(explicit_m0_m1_valid is not False)
        explicit_m0_m2_valid = source_features.get("m0_over_m2_source_scope_valid")
        if explicit_m0_m2 is not None and explicit_m0_m2_valid is not False:
            measured_m0_m2=explicit_m0_m2
            m0_m2_ratio_provenance="EXPLICIT_SOURCE_FEATURE"
            m0_m2_scope_valid=True
        elif grouped_m0_m2_operands:
            measured_m0_m2=None
            m0_m2_ratio_provenance="WITHHELD_GROUP_NET_LENGTH_NOT_EXPLICIT"
            m0_m2_scope_valid=False
        else:
            measured_m0_m2=(a0/a2 if a2 else None)
            m0_m2_ratio_provenance=("DERIVED_ABS_CHANGE_PROXY_SINGLE_WAVE_OPERANDS" if measured_m0_m2 is not None else "MISSING")
            m0_m2_scope_valid=(explicit_m0_m2_valid is not False)
        source_features.update({"m0_over_m1": measured_m0_m1,
                                "m0_over_m1_provenance":m0_m1_ratio_provenance,
                                "m0_over_m1_source_scope_valid":m0_m1_scope_valid,
                                "m2_over_m1": ratio_m2_m1,
                                "m0_over_m2": measured_m0_m2, "m0_over_m2_provenance":m0_m2_ratio_provenance,
                                "m0_over_m2_source_scope_valid":m0_m2_scope_valid,
                                "m3_over_m2": ratio_m3_m2,
                                "m0_time_units": m0.get("bars"), "m1_time_units": m1.get("bars"),
                                "m2_time_units": m2.get("bars"), "m3_time_units": m3.get("bars")})
        # If an explicitly supplied grouped M2/M3 record is available, count its
        # components. Otherwise group cardinality remains UNKNOWN, not one by default.
        for role, wave in (("m2",m2),("m3",m3)):
            members = wave.get("group_members")
            count = wave.get("group_member_count")
            if count is None and isinstance(members,list): count=len(members)
            if count is not None:
                source_features[f"{role}_group_gt_3"] = int(count) > 3
                source_features[f"{role}_group_le_3"] = int(count) <= 3
        # For a directly supplied 3-wave group, derive the net first-three retracement
        # only where the M1/M2 directional reference and exact endpoints are present.
        for role, wave, base_mag, key in (("m2",m2,a1,"first_three_m2_retrace_of_m1"),("m3",m3,a2,"first_three_m3_retrace_of_m2")):
            members = wave.get("group_members")
            if key not in source_features and isinstance(members,list) and len(members)>=3:
                first_start = _float((members[0].get("start") or {}).get("price")) if isinstance(members[0],Mapping) else None
                third_end = _float((members[2].get("end") or {}).get("price")) if isinstance(members[2],Mapping) else None
                if first_start is not None and third_end is not None and base_mag>0:
                    source_features[key] = abs(third_end-first_start)/base_mag
        if rule_id == 2 and condition:
            rule2_mod = _load("neowave_ch3_rule2_preconstructive", RULE2_PRECONSTRUCTIVE_PATH)
            rule2_evidence = _rule1_preconstructive_evidence(source_features, rows_for_context, i, window)
            # The Rule 2 source makes several grouped and qualitative comparisons.
            # Only explicit grouped net-length/time and chart-judgement evidence is
            # accepted; no sum of absolute monowave lengths or visual proxy is used.
            m1_len = _float(rule2_evidence.get("m1_length"))
            pm1_len = _float(rule2_evidence.get("m_minus_1_length"))
            m3_len = _float(rule2_evidence.get("m3_length"))
            if m1_len is not None and pm1_len is not None and m3_len is not None:
                rule2_evidence.setdefault("m1_not_shortest_of_m_minus_1_m1_m3", m1_len >= min(pm1_len, m3_len))
                rule2_evidence.setdefault("m1_not_shortest_of_m3_m_minus_1", m1_len >= min(pm1_len, m3_len))
                rule2_evidence.setdefault("m1_longest_of_m_minus_1_m1_m3", m1_len > max(pm1_len, m3_len))
            m3_fraction = _float(rule2_evidence.get("m3_retracement_fraction"))
            if m3_fraction is not None:
                rule2_evidence.setdefault("m3_retraced_at_least_618_percent", m3_fraction >= 0.618)
                rule2_evidence.setdefault("m3_not_completely_retraced_by_m4", m3_fraction < 1.0)
                rule2_evidence.setdefault("m3_completely_retraced_by_m4_faster", m3_fraction >= 1.0 and rule2_evidence.get("m3_completely_retraced_faster") is True)
            rule2_evidence.setdefault("m3_completely_retraced_by_m4_faster", rule2_evidence.get("m3_completely_retraced_faster"))
            rule2_evidence.setdefault("m3_less_vertical_than_m1", source_features.get("m3_less_vertical_than_m1"))
            source_predicate_result = rule2_mod.evaluate_rule2_preconstructive(
                {"rule": rule_id, "condition": condition, "rule_condition": f"R{rule_id}{condition}"},
                rule2_evidence)
            source_predicate_result["evidence_provenance"] = {
                "derived_from_completed_monowave_geometry": ["lengths and durations", "M1 relative length order statistic", "M3 retracement fraction when M4 endpoint and duration are present", "M0/M2 positive price-range intersection"],
                "qualitative_inputs_required": ["M0/M2 0.618 price-time relationship", "quick return to M1 beginning", "more/less vertical", "M4 does not exceed M0 endpoint when chart segment context is insufficient", "source grouped M3-onward net length/time"],
                "plus_one_time_unit_tests_required_as_explicit_flags": ["M3+1 fully retraced by M4", "M2+1 fully retraced"],
                "automatic_group_length_proxy": False,
            }
        elif rule_id == 1 and condition is None and abs(ratio_m0_m1 - 1.618) <= 1e-9:
            rule1_mod = _load("neowave_ch3_rule1_preconstructive", RULE1_PRECONSTRUCTIVE_PATH)
            rule1_evidence = _rule1_preconstructive_evidence(source_features, rows_for_context, i, window)
            branch_hypotheses = []
            for branch_condition in ("c", "d"):
                branch_result = rule1_mod.evaluate_rule1_preconstructive(
                    {"rule": 1, "condition": branch_condition, "rule_condition": f"R1{branch_condition}"},
                    rule1_evidence)
                branch_hypotheses.append({
                    "condition": branch_condition,
                    "status": "PARALLEL_SOURCE_CONFLICT_HYPOTHESIS",
                    "predicate_result": branch_result,
                    "candidate_labels": branch_result.get("candidate_labels", []),
                    "triggered_predicate_ids": branch_result.get("triggered_predicate_ids", []),
                    "unknown_predicate_ids": branch_result.get("unknown_predicate_ids", []),
                    "active_candidate_labels": [],
                    "selection_authority": "NONE",
                })
            source_predicate_result = {
                "status": "SOURCE_BOUNDARY_CONFLICT_R1_C_D_PARALLEL_HYPOTHESES",
                "rule": 1, "condition": None, "condition_candidates": ["c", "d"],
                "measured_ratio": ratio_m0_m1,
                "source_boundary_conflict": {
                    "status": "OPEN_SOURCE_BOUNDARY_CONFLICT", "ratio": "M0/M1", "value": 1.618,
                    "condition_c_wording": "100%-161.8% inclusive",
                    "condition_d_wording": "more than 161.8% (inclusive)",
                    "resolution": "NONE; do not choose either condition at the overlapping boundary",
                },
                "branch_hypotheses": branch_hypotheses,
                "counts": {status: sum(int((x.get("predicate_result") or {}).get("counts", {}).get(status, 0)) for x in branch_hypotheses) for status in ("TRUE", "FALSE", "UNKNOWN")},
                "predicate_count": sum(int((x.get("predicate_result") or {}).get("predicate_count", len((x.get("predicate_result") or {}).get("predicates", [])))) for x in branch_hypotheses),
                "candidate_labels": [], "conditional_labels": [], "active_candidate_labels": [],
                "selection_authority": "NONE", "structural_mutation_allowed": False,
                "certification_authority": "NONE", "source_pdf_sha256": SOURCE_PDF_SHA256,
                "evidence_provenance": {
                    "shared_evidence_payload": "SAME_EXPLICIT_R1_EVIDENCE_SENT_TO_BOTH_C_AND_D_BRANCHES",
                    "qualitative_inputs_required": ["approximate/equivalent price-time relations", "very close Fibonacci relations", "obviously different", "more vertical", "F3/c3 structure-list membership"],
                    "automatic_proxy_for_qualitative_inputs": False,
                },
            }
        elif rule_id == 1 and condition:
            rule1_mod = _load("neowave_ch3_rule1_preconstructive", RULE1_PRECONSTRUCTIVE_PATH)
            rule1_evidence = _rule1_preconstructive_evidence(source_features, rows_for_context, i, window)
            source_predicate_result = rule1_mod.evaluate_rule1_preconstructive(
                {"rule": rule_id, "condition": condition, "rule_condition": f"R{rule_id}{condition}"},
                rule1_evidence)
            source_predicate_result["evidence_provenance"] = {
                "derived_from_completed_monowave_geometry": ["lengths", "bar_durations", "M0/M2 positive price-range overlap", "full M0 retracement endpoint check", "M1_not_shortest order statistic"],
                "qualitative_inputs_required": ["approximate/equivalent price-time relations", "very close Fibonacci relations", "obviously different", "more vertical", "F3/c3 structure-list membership"],
                "automatic_proxy_for_qualitative_inputs": False,
            }
        elif rule_id == 3 and condition:
            rule3_mod = _load("neowave_ch3_rule3_preconstructive", RULE3_PRECONSTRUCTIVE_PATH)
            rule3_evidence = _rule1_preconstructive_evidence(source_features, rows_for_context, i, window)
            source_predicate_result = rule3_mod.evaluate_rule3_preconstructive(
                {"rule": rule_id, "condition": condition, "rule_condition": f"R{rule_id}{condition}"},
                rule3_evidence)
            source_predicate_result["evidence_provenance"] = {
                "derived_from_completed_monowave_geometry": ["completed-wave length and duration operands", "M1 longest order statistic", "M3 retracement by M4 endpoint/time", "M2 retracement by M3 endpoint/time", "M5 retracement by M4 endpoint/time", "M(-1)/M1 price-range intersection"],
                "qualitative_inputs_required": ["more vertical", "trendline break", "M(-3)..M0 and M(-3)..M(-1) grouped net length ratios", "similar-price-territory visual judgments beyond strict range overlap"],
                "source_plus_one_time_unit_flags_required": ["m3_plus_one_time_unit_completely_retraced_faster", "m3_plus_one_time_unit_completely_retraced_slower", "m2_plus_one_time_unit_completely_retraced"],
                "automatic_proxy_for_qualitative_inputs": False,
            }
        elif rule_id == 4 and condition:
            rule4_mod = _load("neowave_ch3_rule4_preconstructive", RULE4_PRECONSTRUCTIVE_PATH)
            rule4_evidence = _rule1_preconstructive_evidence(source_features, rows_for_context, i, window)
            rule4_evidence.setdefault("m3_over_m2", ratio_m3_m2)
            rule4_evidence.setdefault("m3_over_m1", _float(rule4_evidence.get("m3_length")) / _float(rule4_evidence.get("m1_length"))
                                      if _float(rule4_evidence.get("m3_length")) is not None and _float(rule4_evidence.get("m1_length")) else None)
            source_predicate_result = rule4_mod.evaluate_rule4_preconstructive(
                {"rule": rule_id, "condition": condition, "category": category,
                 "category_status": category_status, "rule_condition": f"R{rule_id}{condition}"},
                rule4_evidence)
            source_predicate_result["evidence_provenance"] = {
                "derived_from_completed_monowave_geometry": ["M0-M6 and M(-1..-4) lengths/durations", "M3/M2 global category ratio", "M3/M1 local ratio when source explicitly uses it", "M1/M2 and M2/M3 endpoint retracement when later endpoints/durations are complete", "positive price-range intersections where directly observable"],
                "qualitative_inputs_required": ["more vertical", "quickly returns", "close/approximately equal", "similar price territory where chart grouping is required", "trendline breaks", "grouped M3..M5 net price coverage and duration"],
                "plus_one_time_unit_tests_required_as_explicit_flags": ["M2+1 complete retracement", "M3+1 complete retracement", "M4+1/M5+1 tests"],
                "automatic_group_length_proxy": False,
                "structural_mutation_allowed": False,
            }
        elif rule_id == 5 and condition:
            rule5_mod = _load("neowave_ch3_rule5_preconstructive", RULE5_PRECONSTRUCTIVE_PATH)
            rule5_evidence = _rule5_preconstructive_evidence(source_features, rows_for_context, i, window)
            source_predicate_result = rule5_mod.evaluate_rule5_preconstructive(
                {"rule":rule_id,"condition":condition,"rule_condition":f"R{rule_id}{condition}"},
                rule5_evidence)
            source_predicate_result["evidence_provenance"] = {
                "derived_from_completed_monowave_geometry":["individual M0-M6 and M(-1..-4) lengths/durations","M0/M1 and M0/M2 direct ratios","M1/M2 and M2/M3 retracement from completed endpoints/times","named-wave price-range intersections","explicit group cardinality and non-shortest order statistics"],
                "explicit_source_features_required":["M1+1/M2+1/M3+1/M4+1 timing tests; M2 group membership and first-three retracement","M2-M4 and M4-M6 grouped net price coverage; beginning-price approach/50% timing; four-times non-exceedance hold; extreme-price persistence","close/almost/very-close/approximately-equal/obviously-different/more-vertical judgments; existing Structure labels"],
                "automatic_group_length_proxy":False,"qualitative_numeric_proxy":False,
                "condition_c_scope":"Both global Rule Identifier M0/M1 [1.618,2.618] and printed Rule 5c local M0/M2 [1.618,2.618] are required; neither ratio substitutes for the other.",
                "source_physical_pdf_pages":[140,141,142,143,144,145],
                "source_page_text_hashes":"NEOWAVE_CH3_SOURCE_PARITY_REGISTRY_PAGE_HASH_INDEX"}
        elif rule_id in (6,7) and condition:
            predicate_mod = _load("neowave_ch3_source_predicate_engine", SOURCE_PREDICATE_PATH)
            source_predicate_result = predicate_mod.evaluate_predicates(rule_id, condition, source_features)
        target = window[1]
        context = {
            "timeframe": str(timeframe), "wave_id": target.get("wave_id"), "wave_role": "M1_TARGET_OF_M0_M1_M2_RETRACEMENT_CONTEXT",
            "context_window_id": window_id, "context_input_indices": input_indices,
            "source_sde_level": source_ledger.get("level"),
            "context_wave_ids": ids, "context_directions": directions,
            "operands": {f"M{j}": {"wave_id": w.get("wave_id"), "direction": w["direction"], "magnitude": w["abs_change"], "bars": w["bars"]} for j,w in enumerate(window)},
            "ratios": {"M2_over_M1": round(ratio_m2_m1, 8), "M0_over_M1": round(ratio_m0_m1, 8),
                       "M0_over_M1_scope_measurement": round(measured_m0_m1, 8) if measured_m0_m1 is not None else None,
                       "M0_over_M1_provenance":m0_m1_ratio_provenance,
                       "M0_over_M1_source_scope_valid":m0_m1_scope_valid,
                       "M0_over_M2": round(measured_m0_m2, 8) if measured_m0_m2 is not None else None,
                       "M0_over_M2_provenance":m0_m2_ratio_provenance,
                       "M0_over_M2_source_scope_valid":m0_m2_scope_valid,
                       "M3_over_M2": round(ratio_m3_m2, 8)},
            "condition_header_scope_audit": (source_predicate_result or {}).get("source_scope_conflict_diagnostic") or (source_predicate_result or {}).get("scope_diagnostic"),
            "rule_identifier": f"R{rule_id}" if rule_id else None, "rule_name": rule_name,
            "condition_identifier": condition,
            "condition_candidates": ["c", "d"] if rule_id == 1 and condition is None and abs(ratio_m0_m1-1.618)<=1e-9 else ([condition] if condition else []),
            "condition_boundary_status": "SOURCE_CONFLICT_OPEN" if rule_id == 1 and condition is None and abs(ratio_m0_m1-1.618)<=1e-9 else ("IDENTIFIED" if condition else "UNKNOWN"),
            "rule4_category_identifier": category, "rule4_category_status": category_status,
            "rule_identifier_transformation": transform,
            "source": {"chapter": 3, "chapter_relative_page_labels": "3-32..3-60", "structure_list_source": "neowave-corpus/ch03_structure_lists.json",
                       "source_pdf_sha256": source.get("source_sha256"), "status": source.get("status")},
            "paragraph_predicate_execution": ("R1_EXACT_1618_C_D_SOURCE_CONFLICT_PARALLEL_BRANCHES" if rule_id == 1 and source_predicate_result and source_predicate_result.get("status") == "SOURCE_BOUNDARY_CONFLICT_R1_C_D_PARALLEL_HYPOTHESES" else
                "INDIVIDUAL_R1_PARAGRAPH_PREDICATES_EXECUTED_TRI_STATE_SOURCE_LINKED" if rule_id == 1 and source_predicate_result else
                "INDIVIDUAL_R2_PARAGRAPH_PREDICATES_EXECUTED_TRI_STATE_SOURCE_LINKED" if rule_id == 2 and source_predicate_result else
                "INDIVIDUAL_R3_PARAGRAPH_PREDICATES_EXECUTED_TRI_STATE_SOURCE_LINKED" if rule_id == 3 and source_predicate_result else
                "INDIVIDUAL_R4_PARAGRAPH_PREDICATES_EXECUTED_TRI_STATE_SOURCE_LINKED" if rule_id == 4 and source_predicate_result else
                "INDIVIDUAL_R5_PARAGRAPH_PREDICATES_EXECUTED_TRI_STATE_SOURCE_LINKED" if rule_id == 5 and source_predicate_result else
                "INDIVIDUAL_R6_R7_PREDICATES_EXECUTED_WITH_TRI_STATE_AND_SOURCE_HOLDS" if rule_id in (6,7) and source_predicate_result else
                "R5_PARAGRAPH_PRECONSTRUCTIVE_PREDICATES_REMAIN_UNDERDETERMINED"),
            "source_predicate_execution": source_predicate_result,
            "candidate_label_semantics": "POSSIBLE_STRUCTURE_LABELS_NOT_SELECTED_UNLESS_SOURCE_EXPLICIT_DETERMINISTIC_CASE",
            "structural_mutation_allowed": False, "certification_authority": "NONE",
        }
        contexts.append(context)
        wave_key = str(target.get("wave_id") or f"idx-{i-2}")
        bucket = per_wave.setdefault(wave_key, {"wave_id": target.get("wave_id"), "timeframe": str(timeframe), "contexts": [], "candidate_labels": [], "selected_label": None})
        bucket["contexts"].append(context)
        bucket.setdefault("conditional_label_candidates", [])
        bucket.setdefault("source_candidate_exclusions", [])
        bucket.setdefault("source_scenario_exclusions", [])
        bucket.setdefault("source_preference_annotations", [])
        placement_audit = _route_predicate_label_placements(
            predicate_result=source_predicate_result or {}, window=window,
            # M3 is the first monowave immediately after M2 in this M0-M1-M2-M3 window.
            later_waves=rows_for_context[i+1:], earlier_waves=rows_for_context[:i-3], per_wave=per_wave,
            timeframe=str(timeframe), context_wave_ids=ids)
        context["source_label_placement_audit"] = placement_audit
        for label in ((source_predicate_result or {}).get("candidate_labels", []) if rule_id in (6,7) else []):
            if label.get("target_wave") in {"M1", None}:
                item = {"label": label.get("label"), "tier": label.get("tier", "UNKNOWN"),
                        "evidence": "SOURCE_PREDICATE_TRUE", "predicate_id": next((x.get("predicate_id") for x in (source_predicate_result or {}).get("predicates", []) if label in x.get("active_candidate_labels", [])), None)}
                if not any(x.get("label")==item["label"] and x.get("predicate_id")==item["predicate_id"] for x in bucket["candidate_labels"]):
                    bucket["candidate_labels"].append(item)
        for label in ((source_predicate_result or {}).get("conditional_labels", []) if rule_id in (6,7) else []):
            if label.get("target_wave") in {"M1", None}:
                item = {"label":label.get("label"),"tier":label.get("tier","UNKNOWN"),"evidence":"SOURCE_PREDICATE_CONDITIONAL_NOT_CONFIRMED"}
                if item not in bucket["conditional_label_candidates"]: bucket["conditional_label_candidates"].append(item)
        for exclusion in ((source_predicate_result or {}).get("candidate_exclusions", []) if rule_id in (6,7) else []):
            if exclusion.get("target_wave") in {"M1", None} and exclusion not in bucket["source_candidate_exclusions"]:
                bucket["source_candidate_exclusions"].append(dict(exclusion))
        for scenario in ((source_predicate_result or {}).get("scenario_exclusions", []) if rule_id in (6,7) else []):
            if scenario not in bucket["source_scenario_exclusions"]: bucket["source_scenario_exclusions"].append(scenario)
        for annotation in (source_predicate_result or {}).get("annotations", []):
            if annotation not in bucket["source_preference_annotations"]: bucket["source_preference_annotations"].append(annotation)
        for label in transform.get("candidate_labels") or []:
            existing = next((x for x in bucket["candidate_labels"] if x.get("label") == label.get("label")), None)
            if existing is None:
                bucket["candidate_labels"].append(dict(label))
        if transform.get("selected_label"):
            bucket["selected_label"] = transform["selected_label"]
            bucket["selection_authority"] = transform.get("selection_authority")

    label_rows = sorted(per_wave.values(), key=lambda x: next((r["start_timestamp"] for r in rows if str(r.get("wave_id")) == str(x.get("wave_id"))), ""))
    templates = _sequence_templates(doctrine)
    source_wave_measurements = {str(r.get("wave_id")):r for r in rows if r.get("wave_id") is not None}
    pi_matches = _match_position_indicators(label_rows, templates, source_wave_measurements)
    pattern_candidates = _pattern_isolation(label_rows)
    predicate_mod = _load("neowave_ch3_source_predicate_engine", SOURCE_PREDICATE_PATH)
    observation_audit = predicate_mod.audit_observation_context(rows, observation_groups)
    m2_ohlc_boundary = {"status": "NOT_SUPPLIED", "candidate_only": True,
                        "structural_mutation_allowed": False, "certifying": False}
    if ohlc_bars is not None:
        m2_ohlc_mod = _load("neowave_ch3_ohlc_observation", OHLC_OBSERVATION_PATH)
        m1_raw = next((x for x in (monowaves or []) if isinstance(x, Mapping)
                       and str(x.get("id")) == str(m1_wave_id)), None) if m1_wave_id is not None else None
        if m1_raw is None:
            m2_ohlc_boundary = {"status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED_OR_NOT_FOUND",
                                "candidate_only": True, "structural_mutation_allowed": False, "certifying": False}
        else:
            features = m1_raw.get("source_features") if isinstance(m1_raw.get("source_features"), Mapping) else (m1_raw.get("measurements") if isinstance(m1_raw.get("measurements"), Mapping) else {})
            m1_start = m1_raw.get("start") if isinstance(m1_raw.get("start"), Mapping) else {}
            m1_end = m1_raw.get("end") if isinstance(m1_raw.get("end"), Mapping) else {}
            m1_start_price = _float(m1_start.get("price")); m1_end_price = _float(m1_end.get("price"))
            m1_high = _float(m1_raw.get("high_price", features.get("high_price", features.get("m1_high_price"))))
            m1_low = _float(m1_raw.get("low_price", features.get("low_price", features.get("m1_low_price"))))
            compacted_m1 = bool(m1_raw.get("compacted_pattern") or features.get("compacted_pattern"))
            if m1_high is None and not compacted_m1 and m1_start_price is not None and m1_end_price is not None:
                m1_high = max(m1_start_price, m1_end_price)
            if m1_low is None and not compacted_m1 and m1_start_price is not None and m1_end_price is not None:
                m1_low = min(m1_start_price, m1_end_price)
            m1_input = {"start_time": _ts(m1_raw, "start"), "end_time": _ts(m1_raw, "end"),
                        "start_price": m1_start_price, "end_price": m1_end_price,
                        "high_price": m1_high, "low_price": m1_low}
            m2_ohlc_boundary = m2_ohlc_mod.discover_m2_boundary_from_ohlc(
                ohlc_bars, m1_input, compacted_m2=compacted_m2)
    m0_ohlc_boundary = {"status": "NOT_SUPPLIED", "candidate_only": True,
                        "structural_mutation_allowed": False, "certifying": False}
    if m0_ohlc_bars is not None:
        m0_ohlc_mod = _load("neowave_ch3_ohlc_observation", OHLC_OBSERVATION_PATH)
        m1_raw = next((x for x in (monowaves or []) if isinstance(x, Mapping)
                       and str(x.get("id")) == str(m1_wave_id)), None) if m1_wave_id is not None else None
        if m1_raw is None:
            m0_ohlc_boundary = {"status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED_OR_NOT_FOUND",
                                "candidate_only": True, "structural_mutation_allowed": False, "certifying": False}
        else:
            features = m1_raw.get("source_features") if isinstance(m1_raw.get("source_features"), Mapping) else (m1_raw.get("measurements") if isinstance(m1_raw.get("measurements"), Mapping) else {})
            m1_start = m1_raw.get("start") if isinstance(m1_raw.get("start"), Mapping) else {}
            m1_end = m1_raw.get("end") if isinstance(m1_raw.get("end"), Mapping) else {}
            m1_start_price = _float(m1_start.get("price")); m1_end_price = _float(m1_end.get("price"))
            m1_high = _float(m1_raw.get("high_price", features.get("high_price", features.get("m1_high_price"))))
            m1_low = _float(m1_raw.get("low_price", features.get("low_price", features.get("m1_low_price"))))
            compacted_m1 = bool(m1_raw.get("compacted_pattern") or features.get("compacted_pattern"))
            if m1_high is None and not compacted_m1 and m1_start_price is not None and m1_end_price is not None:
                m1_high = max(m1_start_price, m1_end_price)
            if m1_low is None and not compacted_m1 and m1_start_price is not None and m1_end_price is not None:
                m1_low = min(m1_start_price, m1_end_price)
            m1_input = {"start_time": _ts(m1_raw, "start"), "end_time": _ts(m1_raw, "end"),
                        "start_price": m1_start_price, "end_price": m1_end_price,
                        "high_price": m1_high, "low_price": m1_low}
            m0_ohlc_boundary = m0_ohlc_mod.discover_m0_boundary_from_ohlc(
                m0_ohlc_bars, m1_input, compacted_m0=compacted_m0)
    observation_audit["m2_ohlc_boundary_discovery"] = m2_ohlc_boundary
    observation_audit["m0_ohlc_boundary_discovery"] = m0_ohlc_boundary
    # Enumerate all odd-cardinality group candidates only after a source-bounded
    # OHLC terminal boundary is confirmed. No candidate is selected or promoted.
    group_discovery = {"M0": {"status": "NOT_SUPPLIED", "candidates": []},
                       "M2": {"status": "NOT_SUPPLIED", "candidates": []}}
    m1_row_index = next((i for i, row in enumerate(rows)
                         if m1_wave_id is not None and str(row.get("wave_id")) == str(m1_wave_id)), None)
    if m2_ohlc_boundary.get("status") == "PASS":
        terminal = (m2_ohlc_boundary.get("terminal_point") or {}).get("timestamp")
        if m1_row_index is None:
            group_discovery["M2"] = {"status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED_OR_NOT_FOUND", "candidates": []}
        else:
            group_discovery["M2"] = m2_ohlc_mod.enumerate_observation_group_candidates(
                rows[m1_row_index + 1:], "M2", reference_end_time=terminal, boundary_result=m2_ohlc_boundary)
    if m0_ohlc_boundary.get("status") == "PASS":
        terminal = (m0_ohlc_boundary.get("terminal_point") or {}).get("timestamp")
        if m1_row_index is None:
            group_discovery["M0"] = {"status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED_OR_NOT_FOUND", "candidates": []}
        else:
            group_discovery["M0"] = m2_ohlc_mod.enumerate_observation_group_candidates(
                rows[:m1_row_index], "M0", reference_end_time=terminal, boundary_result=m0_ohlc_boundary)
    observation_audit["odd_cardinality_group_candidates"] = group_discovery
    # Governed SDE-1.1 -> Chapter 3 handoff. This validates, but never creates,
    # the SDE pivot ledger and retains every degree and M1/group alternative.
    if isinstance(sde_discovery, Mapping):
        sde_ledger = sde_discovery.get("timeframes", {}).get(str(timeframe), sde_discovery) if isinstance(sde_discovery.get("timeframes", {}), Mapping) else sde_discovery
        # SDE pivot indices refer to its complete canonical input frame. Prefer
        # that exact frame explicitly; only fall back to the concatenated
        # pre/post-M1 windows when the caller has supplied the complete span.
        handoff_bars = list(sde_ohlc_bars) if sde_ohlc_bars is not None else list(m0_ohlc_bars or []) + list(ohlc_bars or [])
        observation_audit["sde_pivot_monowave_handoff"] = _load(
            "neowave_ch3_ohlc_observation", OHLC_OBSERVATION_PATH
        ).audit_sde_pivot_monowave_handoff(sde_ledger, handoff_bars, timeframe=str(timeframe))
    else:
        observation_audit["sde_pivot_monowave_handoff"] = {
            "status": "UNKNOWN", "reason": "SDE_1_1_DISCOVERY_LEDGER_NOT_SUPPLIED",
            "candidate_only": True, "structural_mutation_allowed": False, "certifying": False}
    # Figure 3-22a/b sequence audit: use both supplied sides of M1 when present.
    # Input order is preserved; the observation module rejects overlap, duplicate
    # timestamps or reordering rather than silently sorting the source bars.
    sequence_bars = list(m0_ohlc_bars or []) + list(ohlc_bars or [])
    if sequence_bars and m1_wave_id is not None:
        sequence_mod = _load("neowave_ch3_ohlc_observation", OHLC_OBSERVATION_PATH)
        observation_audit["m_minus2_through_m4_ohlc_sequence"] = (
            sequence_mod.discover_observation_sequence_from_ohlc(
                sequence_bars, monowaves or [], m1_wave_id,
                m0_group_start_time=m0_group_start_time,
                m2_group_end_time=(m2_ohlc_boundary.get("terminal_point") or {}).get("timestamp")
                    if m2_ohlc_boundary.get("status") == "PASS" else None)
        )
    else:
        observation_audit["m_minus2_through_m4_ohlc_sequence"] = {
            "status": "UNKNOWN", "reason": "BOTH_SIDED_OHLC_AND_EXPLICIT_M1_ID_REQUIRED",
            "candidate_only": True, "structural_mutation_allowed": False, "certifying": False}
    observation_extension_mod = _load("neowave_ch3_ohlc_observation", OHLC_OBSERVATION_PATH)
    observation_audit["observation_extension_break_audit"] = (
        observation_extension_mod.audit_observation_extension_waves(
            monowaves or [], m1_wave_id,
            m2_group_end_time=(m2_ohlc_boundary.get("terminal_point") or {}).get("timestamp")
                if m2_ohlc_boundary.get("status") == "PASS" else None,
            # M0 candidate enumeration is deliberately not promoted to a
            # canonical group boundary. Reverse-time extension scope is only
            # opened when the caller supplies an explicit/adjudicated M0 start.
            m0_group_start_time=m0_group_start_time)
        if m1_wave_id is not None else {"status": "UNKNOWN", "reason": "EXPLICIT_M1_WAVE_ID_REQUIRED",
        "candidate_only": True, "structural_mutation_allowed": False, "certifying": False})
    supplied_pi_validation = (predicate_mod.validate_positioned_sequence(positioned_label_sequence, position_sequence_evidence)
                              if positioned_label_sequence is not None else {"status":"NOT_SUPPLIED","candidate_labels_preserved":True,"authority":"NONE"})
    pi_context_mod = _load("neowave_ch3_pi_compound_context", PI_COMPOUND_CONTEXT_PATH)
    pi_context_validation = (pi_context_mod.audit_pi_compound_context(positioned_label_sequence, position_sequence_evidence)
                             if positioned_label_sequence is not None else {"status":"NOT_SUPPLIED","candidate_labels_preserved":True,
                             "structural_mutation_allowed":False,"certification_authority":"NONE"})
    pattern_isolation_mod = _load("neowave_ch3_pattern_isolation", PATTERN_ISOLATION_PATH)
    pattern_isolation_audit = (pattern_isolation_mod.isolate_patterns(
                                   pattern_isolation_waves,
                                   adjacent_pattern_complexity_evidence=adjacent_pattern_complexity_evidence)
                               if pattern_isolation_waves is not None else {"status":"NOT_SUPPLIED", "candidates":[], "authority":"NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY", "structural_mutation_allowed":False})
    compacted_pattern_special_audits = []
    for special_case in (compacted_pattern_special_cases or []):
        if not isinstance(special_case, Mapping):
            compacted_pattern_special_audits.append({"status":"UNKNOWN_INVALID_SPECIAL_CASE_INPUT",
                "authority":"NONCERTIFYING_SPECIAL_CIRCUMSTANCE_EVIDENCE_ONLY",
                "certifying":False,"structural_mutation_allowed":False})
            continue
        try:
            compacted_pattern_special_audits.append(
                pattern_isolation_mod.audit_compacted_pattern_special_circumstance(**dict(special_case)))
        except TypeError as exc:
            compacted_pattern_special_audits.append({"status":"UNKNOWN_SPECIAL_CASE_SCHEMA_MISMATCH",
                "reason":str(exc),"authority":"NONCERTIFYING_SPECIAL_CIRCUMSTANCE_EVIDENCE_ONLY",
                "certifying":False,"structural_mutation_allowed":False})
    ch4_grouping_mod = _load("neowave_ch4_grouping_handoff", CH4_GROUPING_HANDOFF_PATH)
    ch4_grouping_handoff = (ch4_grouping_mod.build_ch4_grouping_handoff(pattern_isolation_waves, pattern_isolation_audit)
                            if pattern_isolation_waves is not None else {"status":"NOT_SUPPLIED", "candidates":[],
                            "authority":"NONCERTIFYING_STRUCTURE_SERIES_CANDIDATE_EVIDENCE",
                            "canonical_selection":"NONE", "structural_mutation_allowed":False})
    ch4_standard_series_scan = (ch4_grouping_mod.build_ch4_standard_series_scan(pattern_isolation_waves, pattern_isolation_audit)
                            if pattern_isolation_waves is not None else {"status":"NOT_SUPPLIED", "candidates":[],
                            "canonical_selection":"NONE", "structural_mutation_allowed":False})
    ch5_construction_mod = _load("neowave_ch5_construction_handoff", CH5_CONSTRUCTION_HANDOFF_PATH)
    ch5_construction_handoff = (ch5_construction_mod.build_ch5_construction_handoff(pattern_isolation_waves, ch4_grouping_handoff)
                                if pattern_isolation_waves is not None else {"status":"NOT_SUPPLIED", "candidates":[],
                                "authority":"NONCERTIFYING_CH5_CONSTRUCTION_CANDIDATE_EVIDENCE",
                                "canonical_selection":"NONE", "structural_mutation_allowed":False})
    ch5_conditional_mod = _load("neowave_ch5_conditional_impulse", CH5_CONDITIONAL_IMPULSE_PATH)
    ch5_conditional_impulse_audit = (ch5_conditional_mod.build_ch5_conditional_impulse_audit(
        pattern_isolation_waves, ch4_grouping_handoff, ch5_construction_handoff)
        if pattern_isolation_waves is not None else {"status":"NOT_SUPPLIED", "candidates":[],
        "authority":"NONCERTIFYING_CH5_CONDITIONAL_IMPULSE_EVIDENCE",
        "canonical_selection":"NONE", "structural_mutation_allowed":False})
    ch5_channeling_mod = _load("neowave_ch5_breaking_point_channeling", CH5_BREAKING_POINT_CHANNELING_PATH)
    ch5_breaking_point_channeling_audit = (ch5_channeling_mod.build_ch5_breaking_point_channeling_audit(
        pattern_isolation_waves, ch4_grouping_handoff, ch5_construction_handoff,
        ohlc_bars=ohlc_bars, ohlc_bars_complete=ohlc_bars_complete)
        if pattern_isolation_waves is not None else {"status":"NOT_SUPPLIED", "candidates":[],
        "authority":"NONCERTIFYING_CH5_BREAKING_POINT_CHANNELING_EVIDENCE",
        "canonical_selection":"NONE", "structural_mutation_allowed":False})
    # Candidate support is added as positive evidence only. No alternate is removed
    # merely because it did not match one of the currently executable templates.
    support: dict[str, list[dict[str, Any]]] = {}
    for match in pi_matches:
        for wid in match.get("wave_ids") or []:
            support.setdefault(str(wid), []).append({"position_indicator": match["position_indicator"], "template": match["template"],
                "status": match["status"],"relative_size_status":match.get("relative_size_status"),
                "relative_size_check_count":match.get("relative_size_check_count",0),
                "relative_size_violation_count":match.get("relative_size_violation_count",0),
                "relative_size_unresolved_count":match.get("relative_size_unresolved_count",0)})
    isolation_by_wave: dict[str, list[dict[str, Any]]] = {}
    for candidate in pattern_candidates:
        for wave_id in [candidate.get("start_wave_id"), candidate.get("terminal_wave_id"), *(candidate.get("intermediate_wave_ids") or [])]:
            if wave_id is not None:
                isolation_by_wave.setdefault(str(wave_id), []).append(candidate)
    candidate_by_wave = {str(row.get("wave_id")): row for row in label_rows}
    for row in label_rows:
        row["position_indicator_support"] = support.get(str(row.get("wave_id")), [])
        if row["position_indicator_support"]:
            states={x.get("relative_size_status") for x in row["position_indicator_support"]}
            row["position_indicator_status"] = ("POSSIBLE_TEMPLATE_SUPPORT_WITH_SOURCE_SIZE_VIOLATION" if "SOURCE_EXPLICIT_VIOLATION" in states else
                "POSSIBLE_TEMPLATE_SUPPORT_SIZE_UNRESOLVED" if "UNRESOLVED" in states else "POSSIBLE_TEMPLATE_SUPPORT_SIZE_TESTED")
        else:
            row["position_indicator_status"] = "NO_MATCHING_EXECUTABLE_TEMPLATE; CANDIDATES_RETAINED"
        row["pattern_isolation_support"] = isolation_by_wave.get(str(row.get("wave_id")), [])
        row["candidate_labels_not_pruned"] = True
        row["source_candidate_exclusions"] = list(row.get("source_candidate_exclusions") or [])
        row["source_scenario_exclusions"] = list(row.get("source_scenario_exclusions") or [])
        row["source_preference_annotations"] = list(row.get("source_preference_annotations") or [])
    # Attach reduction evidence to the exact M1 target row for traceability, rather
    # than leaving it only at the aggregate pipeline level.
    for context in contexts:
        target = candidate_by_wave.get(str(context.get("wave_id")))
        context["position_indicator_support"] = (target or {}).get("position_indicator_support", [])
        context["position_indicator_status"] = (target or {}).get("position_indicator_status", "NO_CANDIDATE_ROW")
        context["candidate_structure_labels"] = (target or {}).get("candidate_labels", [])
        context["pattern_isolation_support"] = (target or {}).get("pattern_isolation_support", [])
    latest = contexts[-1] if contexts else None
    # Immutable Chapter-5 source wave ledger. The V4.14 full-stack gate must be
    # able to replay all three specialist engines against the exact CH3 wave/pivot
    # input that produced the CH4 grouping candidates. Keep this separate from
    # derived candidate records; never infer missing pivots or normalize labels.
    _ch5_source_waves = [deepcopy(dict(x)) if isinstance(x, Mapping) else {} for x in (pattern_isolation_waves or [])]
    _ch5_wave_ledger_payload = {"timeframe": str(timeframe), "as_of": str(as_of) if as_of is not None else None,
                                "waves": _ch5_source_waves}
    try:
        _ch5_wave_ledger_sha256 = hashlib.sha256(json.dumps(
            _ch5_wave_ledger_payload, sort_keys=True, default=str, separators=(",", ":"), allow_nan=False
        ).encode()).hexdigest()
        _ch5_wave_ledger_status = "SEALED"
        _ch5_wave_ledger_error = None
    except (TypeError, ValueError) as _ledger_exc:
        _ch5_wave_ledger_sha256 = None
        _ch5_wave_ledger_status = "BLOCKED_NONCANONICAL_SOURCE_WAVE_DATA"
        _ch5_wave_ledger_error = f"{type(_ledger_exc).__name__}: {_ledger_exc}"
    _ch5_source_pivots = {}
    for _wi, _wave in enumerate(_ch5_source_waves):
        for _side in ("start", "end"):
            _point = _wave.get(_side) if isinstance(_wave.get(_side), Mapping) else {}
            _pid = _point.get("pivot_id")
            if _pid is not None:
                _ref = deepcopy(_point.get("source_ref", _wave.get("source_ref")))
                _existing = _ch5_source_pivots.get(str(_pid))
                if _existing is None:
                    _ch5_source_pivots[str(_pid)] = {
                        "pivot_id": str(_pid), "timestamp": _point.get("timestamp", _point.get("time")),
                        "price": _point.get("price", _point.get("value")),
                        "source_ref": _ref, "source_refs": [_ref],
                        "observations": [{"source_ref": _ref, "wave_index": _wi, "endpoint": _side}],
                    }
                else:
                    if _existing.get("timestamp") != _point.get("timestamp", _point.get("time")) or _existing.get("price") != _point.get("price", _point.get("value")):
                        _existing.setdefault("conflicting_observations", []).append({
                            "timestamp": _point.get("timestamp", _point.get("time")),
                            "price": _point.get("price", _point.get("value")),
                            "source_ref": _ref, "wave_index": _wi, "endpoint": _side,
                        })
                    if not any(json.dumps(x, sort_keys=True, default=str) == json.dumps(_ref, sort_keys=True, default=str)
                               for x in _existing.setdefault("source_refs", [])):
                        _existing["source_refs"].append(_ref)
                    _existing.setdefault("observations", []).append({"source_ref": _ref, "wave_index": _wi, "endpoint": _side})
    _ch5_source_pivot_ledger = sorted(_ch5_source_pivots.values(), key=lambda x: (min((o.get("wave_index",0) for o in x.get("observations",[])), default=0), x["pivot_id"]))
    try:
        _ch5_source_pivot_ledger_sha256 = hashlib.sha256(json.dumps(
            _ch5_source_pivot_ledger, sort_keys=True, default=str, separators=(",", ":"), allow_nan=False
        ).encode()).hexdigest()
        _ch5_pivot_ledger_status = "SEALED"
        _ch5_pivot_ledger_error = None
    except (TypeError, ValueError) as _pivot_ledger_exc:
        _ch5_source_pivot_ledger_sha256 = None
        _ch5_pivot_ledger_status = "BLOCKED_NONCANONICAL_SOURCE_PIVOT_DATA"
        _ch5_pivot_ledger_error = f"{type(_pivot_ledger_exc).__name__}: {_pivot_ledger_exc}"

    return {
        "engine": ENGINE_VERSION, "timeframe": str(timeframe), "as_of": str(as_of) if as_of is not None else None,
        "chapter5_source_wave_ledger": _ch5_wave_ledger_payload,
        "chapter5_source_wave_ledger_sha256": _ch5_wave_ledger_sha256,
        "chapter5_source_wave_ledger_status": _ch5_wave_ledger_status,
        "chapter5_source_wave_ledger_error": _ch5_wave_ledger_error,
        "chapter5_source_pivot_ledger": _ch5_source_pivot_ledger,
        "chapter5_source_pivot_ledger_sha256": _ch5_source_pivot_ledger_sha256,
        "chapter5_source_pivot_ledger_status": _ch5_pivot_ledger_status,
        "chapter5_source_pivot_ledger_error": _ch5_pivot_ledger_error,
        "chapter5_source_ledger_authority": "IMMUTABLE_INPUT_SNAPSHOT_FOR_CH5_SPECIALIST_REPLAY; NONCERTIFYING; NO_STRUCTURAL_MUTATION",
        "status": "SOURCE_RULE_PIPELINE_PARTIALLY_EXECUTED" if contexts else "UNTESTABLE_INSUFFICIENT_CONNECTED_MONOWAVE_CONTEXT",
        "context_count": len(contexts), "window_count": len(window_audit),
        "eligible_window_count": sum(1 for item in window_audit if item.get("eligible") is True),
        "untestable_window_count": len(untestable_windows),
        "window_audit": window_audit,
        "latest_rule_context": latest, "rule_contexts": contexts,
        "monowave_structure_candidate_map": label_rows,
        "position_indicator_template_match_count": len(pi_matches), "position_indicator_matches": pi_matches,
        "position_indicator_relative_size_summary":{"matches_with_size_tests":sum(1 for x in pi_matches if x.get("relative_size_check_count",0)),
            "size_violations":sum(x.get("relative_size_violation_count",0) for x in pi_matches),
            "size_unresolved":sum(x.get("relative_size_unresolved_count",0) for x in pi_matches),
            "templates_without_defined_relative_size_test":sum(1 for x in pi_matches if x.get("relative_size_status")=="NOT_APPLICABLE_NO_SOURCE_SIZE_TEST_FOR_THIS_TEMPLATE"),
            "authority":"NONCERTIFYING_CANDIDATE_EVIDENCE_ONLY"},
        "pattern_isolation_candidate_count": len(pattern_candidates), "pattern_isolation_candidates": pattern_candidates,
        "observation_audit": observation_audit,
        "source_defined_monowave_segmentation": source_monowave_segmentation,
        "source_defined_vs_sde_endpoint_reconciliation": source_sde_reconciliation,
        "m2_ohlc_boundary_discovery": m2_ohlc_boundary,
        "m0_ohlc_boundary_discovery": m0_ohlc_boundary,
        "positioned_sequence_validation": supplied_pi_validation,
        "position_indicator_compound_context_validation": pi_context_validation,
        "pattern_isolation_procedure_audit": pattern_isolation_audit,
        "compacted_pattern_special_circumstance_audit": compacted_pattern_special_audits,
        "chapter4_grouping_handoff": ch4_grouping_handoff,
        "chapter4_standard_series_scan": ch4_standard_series_scan,
        "chapter5_construction_handoff": ch5_construction_handoff,
        "chapter5_conditional_impulse_audit": ch5_conditional_impulse_audit,
        "chapter5_breaking_point_channeling_audit": ch5_breaking_point_channeling_audit,
        "source_predicate_inventory": predicate_mod.source_inventory(),
        "source_predicate_execution_summary": _summarize_source_predicate_execution(contexts),
        "source_inventory": {"source_list_status": source.get("status"), "structure_rules_attested": sorted((source.get("rule_lists") or {}).keys(), key=int),
                             "rules_6_7_transform_lists": "SOURCE_EXPLICIT_ANY_STRUCTURE_POSSIBLE; POSITION_INDICATOR_SEQUENCES_REQUIRED; NO_FIXED_LIST_OR_SYNTHETIC_LABELS_CREATED",
                             "paragraph_predicates": "R1_R5_150_SOURCE_LINKED_TRI_STATE; R6_R7_36_BASE_ACTIVE_20_DUAL_SCOPE_AGREEMENT_GATED; R7A_01_SCAN_RESOLVED",
                             "compound_position_indicator_templates_not_executed": sum(1 for t in templates if t["status"] != "PARSED_SOURCE_TEMPLATE"),
                             "position_indicator_context_audit": "PI-COMPOUND-CONTEXT-1.0-NONCERTIFYING; QUALITATIVE_AND_COMPOUND_RULES_EXECUTED_WHEN_EXPLICIT_EVIDENCE_SUPPLIED; MISSING_EVIDENCE_UNKNOWN",
                             "position_indicator_templates_parsed": sum(1 for t in templates if t["status"] == "PARSED_SOURCE_TEMPLATE")},
        "wave_admission_audit": wave_admission_audit,
        "untestable_windows": untestable_windows,
        "structural_mutation_allowed": False, "certification_authority": "NONE",
        "source_snapshot_sha256": hashlib.sha256(json.dumps({"contexts": contexts, "window_audit": window_audit, "wave_admission_audit": wave_admission_audit, "label_rows": label_rows, "patterns": pattern_candidates, "m2_ohlc_boundary_discovery": m2_ohlc_boundary, "m0_ohlc_boundary_discovery": m0_ohlc_boundary, "pi_context_validation": pi_context_validation, "pattern_isolation_audit": pattern_isolation_audit, "compacted_pattern_special_audits": compacted_pattern_special_audits, "source_monowave_segmentation": source_monowave_segmentation, "source_sde_reconciliation": source_sde_reconciliation, "chapter4_grouping_handoff": ch4_grouping_handoff, "chapter4_standard_series_scan": ch4_standard_series_scan, "chapter5_construction_handoff": ch5_construction_handoff, "chapter5_conditional_impulse_audit": ch5_conditional_impulse_audit, "chapter5_breaking_point_channeling_audit": ch5_breaking_point_channeling_audit, "chapter5_source_wave_ledger_sha256": _ch5_wave_ledger_sha256, "chapter5_source_pivot_ledger_sha256": _ch5_source_pivot_ledger_sha256}, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest(),
    }
