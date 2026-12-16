"""Recursive cross-timeframe degree-tree candidate construction.

Builds all supported parent/child containment hypotheses and candidate ordinal
wave roles from actual SDE endpoint geometry. It does not equate SDE L1-L4 with
Glenn Neely degree names, and it never certifies a wave number.
"""
from __future__ import annotations
from typing import Any, Mapping, Sequence, Callable
from datetime import datetime
import hashlib, json, math, importlib.util, sys, time
from bisect import bisect_left, bisect_right
from pathlib import Path
import pandas as pd

ENGINE_VERSION = "RECURSIVE-NEOWAVE-DEGREE-TREE-2.1-LINEAR-ADJACENCY-PROGRESS"
AUTHORITY = "NONCERTIFYING_CROSS_TIMEFRAME_CANDIDATE_MAP"
STRUCTURAL_MUTATION_ALLOWED = False


def _emit_progress(callback: Callable[[Mapping[str, Any]], Any] | None, event: Mapping[str, Any]) -> None:
    """Emit read-only progress without allowing observers to alter search semantics."""
    if callback is None:
        return
    try:
        callback(dict(event))
    except Exception:
        # Progress transport must never change candidate generation or its outcome.
        return


def _ts(v: Any) -> pd.Timestamp | None:
    if v in (None, ""):
        return None
    try:
        x = pd.Timestamp(v)
        if x.tzinfo is None:
            x = x.tz_localize("Asia/Kolkata")
        return x.tz_convert("UTC")
    except Exception:
        return None


def _num(v: Any) -> float | None:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _pt(w: Mapping[str, Any], side: str) -> tuple[pd.Timestamp | None, float | None]:
    row = w.get(side) if isinstance(w.get(side), Mapping) else {}
    return _ts(row.get("timestamp") or row.get("time")), _num(row.get("price"))


def _dir(w: Mapping[str, Any]) -> str | None:
    d = str(w.get("direction") or "").upper()
    if d in {"UP", "DOWN"}:
        return d
    _, a = _pt(w, "start")
    _, b = _pt(w, "end")
    return "UP" if a is not None and b is not None and b > a else "DOWN" if a is not None and b is not None and b < a else None


def _continuous(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    at, ap = _pt(a, "end")
    bt, bp = _pt(b, "start")
    return bool(at is not None and bt is not None and ap is not None and bp is not None and at == bt and abs(ap-bp) <= max(.05, abs(ap)*1e-5))


def _wave_rows(ledger: Mapping[str, Any], timeframe: str) -> list[dict[str, Any]]:
    rows = []
    levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
    for degree, lv in levels.items():
        if not isinstance(lv, Mapping):
            continue
        for raw in lv.get("monowaves") or []:
            if not isinstance(raw, Mapping):
                continue
            st, sp = _pt(raw, "start")
            et, ep = _pt(raw, "end")
            if st is None or et is None or sp is None or ep is None or et <= st:
                continue
            d = _dir(raw)
            if d not in {"UP", "DOWN"}:
                continue
            rows.append({"id": raw.get("id"), "timeframe": timeframe, "sde_degree": degree,
                         "direction": d, "start": dict(raw.get("start") or {}), "end": dict(raw.get("end") or {}),
                         "start_ts": st, "end_ts": et, "start_price": sp, "end_price": ep,
                         "abs_change": _num(raw.get("abs_change")) or abs(ep-sp),
                         "bars": int(_num(raw.get("bars")) or 0),
                         "confirmation_state": raw.get("confirmation_state"),
                         "source_wave": raw})
    # Sort by end, then prioritize coarser representation only for identical geometry.
    degree_pref = {"L1": 1, "L2": 2, "L3": 3, "L4": 4}
    rows.sort(key=lambda x: (x["start_ts"], x["end_ts"], degree_pref.get(str(x["sde_degree"]), 0)))
    return rows


def _parent_window(parent_leg: Mapping[str, Any]) -> dict[str, Any] | None:
    st, sp = _pt(parent_leg, "start")
    et, ep = _pt(parent_leg, "current_extreme")
    if st is None or et is None or sp is None or ep is None:
        return None
    return {"start_ts": st, "end_ts": et, "start_price": sp, "end_price": ep,
            "low": min(sp, ep), "high": max(sp, ep), "direction": str(parent_leg.get("direction") or "").upper()}


def _in_parent(w: Mapping[str, Any], win: Mapping[str, Any], tolerance: float) -> bool:
    if w["start_ts"] < win["start_ts"] or w["end_ts"] > win["end_ts"]:
        return False
    lo, hi = min(w["start_price"], w["end_price"]), max(w["start_price"], w["end_price"])
    return lo >= win["low"] - tolerance and hi <= win["high"] + tolerance


def _role_for_ordinal(ordinal: int, direction: str, trend_direction: str, alternating_ok: bool) -> dict[str, Any]:
    if ordinal < 1 or ordinal > 5:
        return {"status": "ORDINAL_OUTSIDE_FIVE_WAVE_SCREEN", "ordinal_candidate": ordinal, "wave_role_candidates": []}
    if not alternating_ok:
        return {"status": "DIRECTION_SEQUENCE_NOT_COMPATIBLE_WITH_SIMPLE_IMPULSE_SKELETON", "ordinal_candidate": ordinal, "wave_role_candidates": []}
    expected = trend_direction if ordinal in (1, 3, 5) else ("DOWN" if trend_direction == "UP" else "UP")
    if direction != expected:
        return {"status": "ORDINAL_DIRECTION_CONFLICT", "ordinal_candidate": ordinal, "wave_role_candidates": [], "expected_direction": expected}
    role = {1:"WAVE_1_CANDIDATE", 2:"WAVE_2_CANDIDATE", 3:"WAVE_3_CANDIDATE", 4:"WAVE_4_CANDIDATE", 5:"WAVE_5_CANDIDATE"}[ordinal]
    return {"status": "NONCANONICAL_IMPULSE_ORDINAL_CANDIDATE", "ordinal_candidate": ordinal,
            "wave_role_candidates": [role], "expected_direction": expected,
            "semantic_boundary": "ORDINAL_AND_DIRECTION_SCREEN_ONLY; RULES_2_4_AND_PATTERN_VALIDATION_STILL_REQUIRED"}


def _source_id(raw: Mapping[str, Any], index: int, timeframe: str, degree: str) -> str:
    raw_id = raw.get("id") or raw.get("wave_id") or raw.get("source_id") or f"MONO-{index:03d}"
    return f"{timeframe}:{degree}:{raw_id}"


def _candidate_graph_freshness(timeframe: str, source_asof: pd.Timestamp | None,
                               latest_wave_end: pd.Timestamp | None, cutoff: pd.Timestamp | None) -> dict[str, Any]:
    if cutoff is None:
        return {"status": "UNTESTABLE_NO_IMMUTABLE_CUTOFF", "historical_only": True,
                "reason": "No valid immutable cutoff was supplied."}
    observed = source_asof or latest_wave_end
    if observed is None:
        return {"status": "UNTESTABLE_NO_SOURCE_ASOF", "historical_only": True,
                "reason": "The scale has no parseable source as-of timestamp."}
    age_minutes = max(0.0, (cutoff - observed).total_seconds() / 60.0)
    intervals = {"15M": 30.0, "1H": 90.0, "3H": 240.0, "1D": 2880.0,
                 "1W": 10080.0, "1M": 46080.0}
    limit = intervals.get(str(timeframe).upper(), 1440.0)
    if observed > cutoff:
        return {"status": "BLOCKED_SOURCE_TOPOLOGY_AFTER_CUTOFF", "historical_only": True,
                "source_asof": observed.isoformat(), "analysis_cutoff": cutoff.isoformat(),
                "age_minutes": round(age_minutes, 2), "freshness_limit_minutes": limit,
                "reason": "Source topology was built from a bar after the immutable cutoff; filtering endpoints alone cannot remove look-ahead pivots."}
    if age_minutes > limit:
        return {"status": "HISTORICAL_ONLY_STALE_AT_CUTOFF", "historical_only": True,
                "source_asof": observed.isoformat(), "analysis_cutoff": cutoff.isoformat(),
                "age_minutes": round(age_minutes, 2), "freshness_limit_minutes": limit,
                "reason": "Candidate geometry may be audited historically, but it is not eligible for current forecasts."}
    return {"status": "SOURCE_CUTOFF_FRESH", "historical_only": False,
            "source_asof": observed.isoformat(), "analysis_cutoff": cutoff.isoformat(),
            "age_minutes": round(age_minutes, 2), "freshness_limit_minutes": limit,
            "reason": "Scale source is within its freshness window at the immutable cutoff."}


def _compact_candidate_graph_summary(row: Mapping[str, Any], *, timeframe: str, degree: str,
                                     source_scale_score: int, source_cutoff: Mapping[str, Any],
                                     ch3_audit: Mapping[str, Any]) -> dict[str, Any]:
    source_ids = {str(x) for x in (row.get("source_swing_ids") or [])}
    contexts = [x for x in (ch3_audit.get("rule_contexts") or []) if isinstance(x, Mapping)]
    contexts_by_id: dict[str, list[Mapping[str, Any]]] = {}
    for context in contexts:
        wid = context.get("wave_id")
        if wid is not None:
            contexts_by_id.setdefault(str(wid), []).append(context)
    linked_contexts = []
    for sid in sorted(source_ids):
        for ctx in contexts_by_id.get(sid, []):
            linked_contexts.append({
                "source_monowave_id": sid, "context_wave_ids": list(ctx.get("context_wave_ids") or []),
                "rule_identifier": ctx.get("rule_identifier"),
                "condition_identifier": ctx.get("condition_identifier"),
                "rule4_category_identifier": ctx.get("rule4_category_identifier"),
                "ratios": dict(ctx.get("ratios") or {}),
                "transformation_status": ((ctx.get("rule_identifier_transformation") or {}).get("status")
                    if isinstance(ctx.get("rule_identifier_transformation"), Mapping) else None),
                "selected_label": ((ctx.get("rule_identifier_transformation") or {}).get("selected_label")
                    if isinstance(ctx.get("rule_identifier_transformation"), Mapping) else None),
                "source_authority": "CHAPTER3_RULE_CONTEXT_EVIDENCE_ONLY",
            })
    waves = []
    for wave in row.get("waves") or []:
        if not isinstance(wave, Mapping):
            continue
        waves.append({"label": wave.get("label"), "direction": wave.get("direction"),
                      "start": dict(wave.get("start") or {}), "end": dict(wave.get("end") or {}),
                      "constituent_monowave_ids": list(wave.get("constituent_monowave_ids") or []),
                      "constituent_swing_count": int(wave.get("constituent_swing_count") or 0),
                      "internal_direction_sequence": list(wave.get("internal_direction_sequence") or [])})
    adjudication_status = str(row.get("adjudication_status") or "UNDERDETERMINED")
    source_cov = {"source_monowave_count": len(source_ids),
                  "source_monowaves_with_rule_context": len({x.get("source_monowave_id") for x in linked_contexts}),
                  "linked_rule_context_count": len(linked_contexts),
                  "rule_contexts": linked_contexts,
                  "paragraph_predicates_fully_executed": False,
                  "certifying": False}
    stable = {"timeframe": timeframe, "sde_scale": degree, "candidate_id": row.get("candidate_id"),
              "window_start": row.get("window_start"), "window_end": row.get("window_end")}
    node_id = f"DG-{hashlib.sha256(json.dumps(stable, sort_keys=True, default=str).encode()).hexdigest()[:16].upper()}"
    return {"node_id": node_id, "candidate_id": row.get("candidate_id"),
            "timeframe": timeframe, "sde_local_resolution_scale": degree,
            "scale_score_coarse_to_fine": int(source_scale_score),
            "pattern_family_candidate": row.get("pattern_family"), "display_form": row.get("display_form"),
            "window_start": dict(row.get("window_start") or {}), "window_end": dict(row.get("window_end") or {}),
            "partition_swing_counts": list(row.get("partition_swing_counts") or []),
            "source_swing_ids": sorted(source_ids), "includes_developing_swing": bool(row.get("includes_developing_swing")),
            "geometry_status": row.get("geometry_status"), "geometry_issue_codes": list(row.get("geometry_issue_codes") or []),
            "adjudication_status": adjudication_status,
            "candidate_state": "HYPOTHESIS_RETAINED_FOR_RECURSIVE_COMPARISON",
            "source_freshness": dict(source_cutoff), "chapter3_rule_context_linkage": source_cov,
            "waves": waves,
            "missing_evidence": ["FULL_PRECONSTRUCTIVE_PARAGRAPH_PREDICATES", "VALIDATED_LOWER_DEGREE_POLYWAVES",
                                 "PARENT_DEGREE_RULES", "CH3_CH12_RECONCILIATION", "CH8_WHERE_APPLICABLE"],
            "probability_pct": None, "rank": None, "target": None, "canonical_wave_number": None,
            "authority": "NONCERTIFYING_RECURSIVE_STRUCTURE_HYPOTHESIS", "structural_mutation_allowed": False}


def _build_child_time_scale_index(nodes: Sequence[Mapping[str, Any]],
                                 node_windows: Mapping[str, Mapping[str, Any]]) -> dict[int, tuple[list[Any], list[tuple[Any, str, Mapping[str, Any]]]]]:
    """Index nodes by scale and start time without dropping duplicate windows."""
    grouped: dict[int, list[tuple[Any, str, Mapping[str, Any]]]] = {}
    for child in nodes:
        child_id = str(child.get("node_id") or "")
        child_win = node_windows.get(child_id)
        if not child_id or not isinstance(child_win, Mapping):
            continue
        scale = int(child.get("scale_score_coarse_to_fine") or 0)
        grouped.setdefault(scale, []).append((child_win["start_ts"], child_id, child))
    indexed = {}
    for scale, rows in grouped.items():
        rows.sort(key=lambda x: (x[0], x[1]))
        indexed[scale] = ([x[0] for x in rows], rows)
    return indexed


def _iter_finer_children_in_time_range(scale_index: Mapping[int, tuple[list[Any], list[Any]]],
                                       parent_scale: int, lower_start: Any, upper_start: Any):
    """Yield every finer-scale node whose start lies in a closed time interval."""
    for child_scale in sorted(x for x in scale_index if x > parent_scale):
        start_times, indexed_rows = scale_index[child_scale]
        left = bisect_left(start_times, lower_start)
        right = bisect_right(start_times, upper_start)
        for row in indexed_rows[left:right]:
            yield row[1], row[2]


def _attach_candidate_graph_adjacency(nodes: list[dict[str, Any]],
                                        parent_child_links: Sequence[Mapping[str, Any]]) -> dict[str, int | str]:
    """Attach parent/child IDs in one O(V+E) pass without changing edge coverage."""
    parent_ids_by_child: dict[str, set[str]] = {}
    child_ids_by_parent: dict[str, set[str]] = {}
    valid_edge_count = 0
    for edge in parent_child_links:
        parent_id = str(edge.get("parent_node_id") or "")
        child_id = str(edge.get("child_node_id") or "")
        if not parent_id or not child_id:
            continue
        parent_ids_by_child.setdefault(child_id, set()).add(parent_id)
        child_ids_by_parent.setdefault(parent_id, set()).add(child_id)
        valid_edge_count += 1
    parented_child_ids = set(parent_ids_by_child)
    for node in nodes:
        node_id = str(node.get("node_id") or "")
        node["parent_candidate_node_ids"] = sorted(parent_ids_by_child.get(node_id, set()))
        node["child_candidate_node_ids"] = sorted(child_ids_by_parent.get(node_id, set()))
        node["candidate_tree_role"] = "ROOT_OR_UNCONTAINED_ALTERNATIVE" if node_id not in parented_child_ids else "NESTED_CHILD_ALTERNATIVE"
    return {"candidate_node_count":len(nodes), "parent_child_link_count":valid_edge_count,
            "algorithm":"SINGLE_PASS_O(V+E)"}


def _restore_legacy_parent_child_link_order(parent_child_links: list[dict[str, Any]],
                                            nodes: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Keep the legacy parent -> child -> named-leg output ordering."""
    node_order = {str(node["node_id"]): i for i, node in enumerate(nodes)}
    return sorted(parent_child_links, key=lambda edge: (
        node_order.get(str(edge.get("parent_node_id")), len(node_order)),
        node_order.get(str(edge.get("child_node_id")), len(node_order)),
        int(edge.get("parent_named_leg_index") or 0),
    ))


def _build_recursive_candidate_graph(*, records: Mapping[str, Mapping[str, Any]],
                                     ledgers: Mapping[str, Mapping[str, Any]],
                                     timeframe_order: Sequence[str], analysis_cutoff: Any,
                                     progress_callback: Callable[[Mapping[str, Any]], Any] | None = None) -> dict[str, Any]:
    """Build a cross-timeframe, cross-SDE-scale DAG of competing pattern hypotheses.

    All contiguous grouping hypotheses within the candidate engine's ten-monowave
    search horizon are counted. Every non-geometry-rejected hypothesis is retained
    as a compact node; rejected candidates remain fully counted in the scale audit.
    Parent/child links require observed time and price containment inside a named
    parent leg. This is evidence adjudication, not canonical wave certification.
    """
    graph_started = time.perf_counter()
    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"STARTED",
        "timeframe_count":len(timeframe_order), "scale_count":len(timeframe_order)*4})
    cutoff = _ts(analysis_cutoff)
    candidate_path = Path(__file__).with_name("neowave_minor_structure_candidates.py")
    generator = None
    load_error = None
    try:
        module = sys.modules.get("neowave_minor_structure_candidates_recursive_graph")
        if module is None:
            spec = importlib.util.spec_from_file_location("neowave_minor_structure_candidates_recursive_graph", candidate_path)
            if spec is None or spec.loader is None:
                raise ImportError(f"Cannot load {candidate_path}")
            module = importlib.util.module_from_spec(spec)
            sys.modules["neowave_minor_structure_candidates_recursive_graph"] = module
            spec.loader.exec_module(module)
        generator = getattr(module, "generate_current_corrective_candidates")
    except Exception as exc:
        load_error = {"type": type(exc).__name__, "message": str(exc)[:300]}

    nodes: list[dict[str, Any]] = []
    scale_audit: list[dict[str, Any]] = []
    scale_source_waves: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    degree_rank = {"L1": 1, "L2": 2, "L3": 3, "L4": 4}
    timeframe_rank = {tf: i for i, tf in enumerate(timeframe_order)}
    if generator is not None:
        for tf in timeframe_order:
            record = records.get(tf) if isinstance(records.get(tf), Mapping) else {}
            ledger = ledgers.get(tf) if isinstance(ledgers.get(tf), Mapping) else {}
            source_asof = _ts(record.get("timeframe_as_of") or record.get("source_asof") or record.get("last_observed_bar_timestamp"))
            levels = ledger.get("levels") if isinstance(ledger.get("levels"), Mapping) else {}
            for degree in ("L1", "L2", "L3", "L4"):
                scale_started = time.perf_counter()
                _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"SCALE_RUNNING",
                    "timeframe":tf, "degree":degree, "scale_index":len(scale_audit)+1,
                    "scale_total":len(timeframe_order)*4})
                level = levels.get(degree) if isinstance(levels.get(degree), Mapping) else {}
                raw_waves = level.get("monowaves") if isinstance(level.get("monowaves"), list) else []
                normalized = []
                source_wave_map: dict[str, dict[str, Any]] = {}
                latest_end = None
                future_endpoint_detected = False
                for idx, raw in enumerate(raw_waves):
                    if not isinstance(raw, Mapping):
                        continue
                    st, sp = _pt(raw, "start")
                    et, ep = _pt(raw, "end")
                    if st is None or et is None or sp is None or ep is None or et <= st:
                        continue
                    if cutoff is not None and (st > cutoff or et > cutoff):
                        future_endpoint_detected = True
                        continue
                    state = str(raw.get("confirmation_state") or raw.get("state") or raw.get("status") or "COMPLETED_MONOWAVE_CANDIDATE").upper()
                    if any(token in state for token in ("DEVELOPING", "UNCONFIRMED", "INCOMPLETE")):
                        continue
                    sid = _source_id(raw, idx, tf, degree)
                    start_point = dict(raw.get("start") or {})
                    end_point = dict(raw.get("end") or {})
                    start_point["timestamp"] = str(start_point.get("timestamp") or start_point.get("time") or st.isoformat())
                    end_point["timestamp"] = str(end_point.get("timestamp") or end_point.get("time") or et.isoformat())
                    row = {"source_id": sid, "start": start_point, "end": end_point,
                           "direction": _dir(raw) or ("UP" if ep > sp else "DOWN"),
                           "is_x_wave": bool(raw.get("is_x_wave")),
                           "state": "COMPLETED_MONOWAVE_CANDIDATE",
                           "confirmation_state": state}
                    normalized.append(row)
                    source_wave_map[sid] = {"start_ts": st, "end_ts": et, "start_price": sp, "end_price": ep,
                                            "low": min(sp, ep), "high": max(sp, ep), "raw": raw}
                    latest_end = et if latest_end is None or et > latest_end else latest_end
                scale_source_waves[(tf, degree)] = source_wave_map
                source_gate = _candidate_graph_freshness(tf, source_asof, latest_end, cutoff)
                scale_score = timeframe_rank.get(tf, len(timeframe_order)) * 10 + (4 - degree_rank[degree])
                if future_endpoint_detected and source_gate.get("status") != "BLOCKED_SOURCE_TOPOLOGY_AFTER_CUTOFF":
                    source_gate = {**source_gate, "status": "BLOCKED_FUTURE_ENDPOINTS_REMOVED", "historical_only": True,
                                   "reason": "At least one SDE monowave endpoint exceeds the immutable cutoff; scale candidate generation is withheld until SDE is rebuilt on cutoff-filtered OHLC."}
                if not normalized or source_gate.get("status") in {"BLOCKED_SOURCE_TOPOLOGY_AFTER_CUTOFF", "BLOCKED_FUTURE_ENDPOINTS_REMOVED", "UNTESTABLE_NO_IMMUTABLE_CUTOFF", "UNTESTABLE_NO_SOURCE_ASOF"}:
                    scale_audit.append({"timeframe": tf, "sde_local_resolution_scale": degree,
                        "source_freshness": source_gate, "input_monowave_count": len(raw_waves),
                        "cutoff_eligible_completed_monowave_count": len(normalized),
                        "status": "NOT_GENERATED_SOURCE_GATE_OR_NO_COMPLETED_MONOWAVES",
                        "generated_hypotheses": 0, "retained_nonrejected_hypotheses": 0,
                        "structural_mutation_allowed": False})
                    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"SCALE_SKIPPED",
                        "timeframe":tf, "degree":degree, "elapsed_seconds":round(time.perf_counter()-scale_started,4)})
                    continue
                if source_gate.get("historical_only"):
                    trace_status = "HISTORICAL_ONLY_STALE_DATA"
                    freshness = {"status": "BLOCKED_STALE_SUBDIVISION_DATA", "reason": source_gate.get("reason")}
                else:
                    trace_status = "CURRENT_CANDIDATE_EVIDENCE"
                    freshness = {"status": "FRESH", "reason": source_gate.get("reason")}
                latest_bar = source_asof or latest_end
                trace = {"source_timeframe": tf, "source_degree": degree,
                         "status": trace_status, "historical_only": bool(source_gate.get("historical_only")),
                         "freshness": freshness, "last_observed_bar_timestamp": latest_bar.isoformat() if latest_bar is not None else None,
                         "latest_observed_timestamp": latest_bar.isoformat() if latest_bar is not None else None,
                         "trend_direction": (record.get("current_leg") or {}).get("direction") if isinstance(record.get("current_leg"), Mapping) else None,
                         "completed_monowaves": normalized, "developing_monowave_candidates": []}
                try:
                    generated = generator(trace, analysis_cutoff=cutoff.isoformat() if cutoff is not None else None,
                                          evaluated_at=cutoff.isoformat() if cutoff is not None else None,
                                          recursive_graph_mode=True, include_full_search_summaries=True)
                except TypeError:
                    # Package schema mismatch must remain visible rather than silently
                    # downgrading to the capped candidate response.
                    generated = {"status": "RUNTIME_SIGNATURE_MISMATCH", "full_search_candidate_summaries": None,
                                 "family_generation_audit": [], "error": "candidate engine does not expose recursive graph mode"}
                except Exception as exc:
                    generated = {"status": "RUNTIME_ERROR", "full_search_candidate_summaries": None,
                                 "family_generation_audit": [], "error": f"{type(exc).__name__}: {str(exc)[:250]}"}
                inventory = generated.get("full_search_candidate_summaries")
                if not isinstance(inventory, list):
                    inventory = []
                # The Chapter 3 context is computed once on the same cutoff chain.
                ch3_audit = generated.get("chapter3_mono_context_audit") if isinstance(generated.get("chapter3_mono_context_audit"), Mapping) else {}
                inventory_node_ids = []
                for candidate in inventory:
                    if not isinstance(candidate, Mapping):
                        continue
                    node = _compact_candidate_graph_summary(candidate, timeframe=tf, degree=degree,
                        source_scale_score=scale_score, source_cutoff=source_gate, ch3_audit=ch3_audit)
                    # A geometry-compatible but underdetermined node is retained. A stale
                    # scale remains strictly historical/audit-only throughout the DAG.
                    nodes.append(node); inventory_node_ids.append(node["node_id"])
                family_audit = generated.get("family_generation_audit") or []
                scale_audit.append({"timeframe": tf, "sde_local_resolution_scale": degree,
                    "source_freshness": source_gate, "input_monowave_count": len(raw_waves),
                    "cutoff_eligible_completed_monowave_count": len(normalized),
                    "generator_status": generated.get("status"),
                    "generated_hypotheses": sum(int(x.get("generated_candidate_count") or 0) for x in family_audit if isinstance(x, Mapping)),
                    "retained_nonrejected_hypotheses": len(inventory),
                    "retained_by_adjudication_status": {status: sum(1 for x in inventory if x.get("adjudication_status") == status)
                                                         for status in sorted({str(x.get("adjudication_status") or "UNKNOWN") for x in inventory})},
                    "rejected_geometry_count": sum(int(x.get("rejected_geometry_count") or 0) for x in family_audit if isinstance(x, Mapping)),
                    "cap_excluded_count_from_normal_generator": sum(int(x.get("excluded_by_candidate_cap_count") or 0) for x in family_audit if isinstance(x, Mapping)),
                    "bounded_search_coverage": [dict(x) for x in family_audit if isinstance(x, Mapping)],
                    "retained_node_ids": inventory_node_ids,
                    "enumeration_semantics": "ALL_CONTIGUOUS_SUFFIX_PARTITIONS_WITHIN_GENERATOR_MAX_TEN_SWINGS; NONREJECTED_HYPOTHESES_RETAINED; REJECTED_GEOMETRY COUNTS AND REASONS PRESERVED",
                    "structural_mutation_allowed": False})
                _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"SCALE_COMPLETE",
                    "timeframe":tf, "degree":degree, "generated_hypotheses":scale_audit[-1].get("generated_hypotheses",0),
                    "retained_nodes":len(inventory_node_ids), "total_nodes":len(nodes),
                    "elapsed_seconds":round(time.perf_counter()-scale_started,4)})

    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"ALL_SCALES_COMPLETE",
        "scale_audit_rows":len(scale_audit), "candidate_nodes":len(nodes),
        "elapsed_seconds":round(time.perf_counter()-graph_started,4)})
    # Candidate alternatives on an identical observed window are explicit competitors,
    # not silently ranked to one winner. Group by source scale and exact time bounds.
    competing_map: dict[tuple[str, str, str, str], list[str]] = {}
    for node in nodes:
        st = _ts((node.get("window_start") or {}).get("timestamp") or (node.get("window_start") or {}).get("time"))
        et = _ts((node.get("window_end") or {}).get("timestamp") or (node.get("window_end") or {}).get("time"))
        if st is None or et is None:
            continue
        key = (str(node.get("timeframe")), str(node.get("sde_local_resolution_scale")), st.isoformat(), et.isoformat())
        competing_map.setdefault(key, []).append(str(node["node_id"]))
    node_family_by_id = {str(n.get("node_id")):str(n.get("pattern_family_candidate") or "UNKNOWN") for n in nodes}
    competing_sets = [{"competition_set_id": "CMP-" + hashlib.sha256("|".join(key).encode()).hexdigest()[:12].upper(),
                       "timeframe": key[0], "sde_local_resolution_scale": key[1],
                       "window_start": key[2], "window_end": key[3],
                       "candidate_node_ids": sorted(ids), "candidate_count": len(ids),
                       "competing_families": sorted({node_family_by_id.get(node_id,"UNKNOWN") for node_id in ids}),
                       "status": "UNRESOLVED_COMPETING_PATTERN_HYPOTHESES"}
                      for key, ids in competing_map.items() if len(ids) > 1]
    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"COMPETITION_SETS_COMPLETE",
        "competition_set_count":len(competing_sets), "elapsed_seconds":round(time.perf_counter()-graph_started,4)})

    # Link a smaller-scale candidate only when its complete window lies inside a
    # named leg of a coarser candidate and its whole price envelope is supported by
    # observed constituent prices from the parent SDE scale.
    scale_waves: dict[tuple[str, str], dict[str, dict[str, Any]]] = scale_source_waves
    parent_child_links: list[dict[str, Any]] = []
    nodes_by_id = {str(n["node_id"]): n for n in nodes}
    node_windows = {}
    for n in nodes:
        st = _ts((n.get("window_start") or {}).get("timestamp") or (n.get("window_start") or {}).get("time"))
        et = _ts((n.get("window_end") or {}).get("timestamp") or (n.get("window_end") or {}).get("time"))
        sp = _num((n.get("window_start") or {}).get("price")); ep = _num((n.get("window_end") or {}).get("price"))
        if st is not None and et is not None and sp is not None and ep is not None and et >= st:
            observed_prices = [sp, ep]
            for candidate_leg in (n.get("waves") or []):
                if not isinstance(candidate_leg, Mapping):
                    continue
                _, leg_sp = _pt(candidate_leg, "start")
                _, leg_ep = _pt(candidate_leg, "end")
                if leg_sp is not None: observed_prices.append(leg_sp)
                if leg_ep is not None: observed_prices.append(leg_ep)
            node_windows[str(n["node_id"])] = {"start_ts":st,"end_ts":et,"start_price":sp,"end_price":ep,
                "low":min(observed_prices),"high":max(observed_prices),
                "price_envelope_source":"ALL_OBSERVED_CANDIDATE_LEG_ENDPOINTS"}
    # Stable time indexes preserve the complete containment relation while avoiding
    # the previous O(N^2) parent-by-child scan.  A child is considered only in a
    # finer scale bucket and only when its start can lie inside a parent wave's
    # closed time interval.  The subsequent end-time and price-envelope tests are
    # identical to the previous implementation; no candidates or valid links are
    # capped, ranked away, or silently omitted.
    scale_indexes = _build_child_time_scale_index(nodes, node_windows)
    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"LINKING_STARTED",
        "candidate_nodes":len(nodes), "indexed_nodes":len(node_windows),
        "elapsed_seconds":round(time.perf_counter()-graph_started,4)})

    for parent_index, parent in enumerate(nodes, start=1):
        if parent_index == 1 or parent_index % 100 == 0:
            _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"LINKING_PROGRESS",
                "parent_nodes_processed":parent_index, "parent_node_count":len(nodes),
                "links_emitted":len(parent_child_links), "elapsed_seconds":round(time.perf_counter()-graph_started,4)})
        p_id = str(parent["node_id"]); p_win = node_windows.get(p_id)
        if p_win is None:
            continue
        p_scale = int(parent.get("scale_score_coarse_to_fine") or 0)
        p_waves = parent.get("waves") or []
        source_map = scale_waves.get((str(parent.get("timeframe")), str(parent.get("sde_local_resolution_scale"))), {})
        for wave_index, wave in enumerate(p_waves):
            if not isinstance(wave, Mapping):
                continue
            ws = _ts((wave.get("start") or {}).get("timestamp") or (wave.get("start") or {}).get("time"))
            we = _ts((wave.get("end") or {}).get("timestamp") or (wave.get("end") or {}).get("time"))
            wsa = _num((wave.get("start") or {}).get("price")); wea = _num((wave.get("end") or {}).get("price"))
            if ws is None or we is None or wsa is None or wea is None or we < ws:
                continue
            lower_start = max(p_win["start_ts"], ws)
            upper_start = min(p_win["end_ts"], we)
            if upper_start < lower_start:
                continue
            for c_id, child in _iter_finer_children_in_time_range(scale_indexes, p_scale, lower_start, upper_start):
                if c_id == p_id:
                    continue
                c_win = node_windows[c_id]
                # These are the same inclusive time-containment predicates
                # applied by the old all-pairs loop.
                if c_win["start_ts"] < p_win["start_ts"] or c_win["end_ts"] > p_win["end_ts"]:
                    continue
                if c_win["start_ts"] < ws or c_win["end_ts"] > we:
                    continue
                pids = {str(x) for x in (wave.get("constituent_monowave_ids") or [])}
                lows = [source_map[x]["low"] for x in pids if x in source_map]
                highs = [source_map[x]["high"] for x in pids if x in source_map]
                leg_low = min([wsa, wea] + lows); leg_high = max([wsa, wea] + highs)
                tolerance = max(0.05, abs((leg_low + leg_high) / 2.0) * 1e-5)
                if c_win["low"] < leg_low - tolerance or c_win["high"] > leg_high + tolerance:
                    continue
                same_tf = parent.get("timeframe") == child.get("timeframe")
                link_kind = "SAME_TIMEFRAME_COARSER_TO_FINER_SDE_CANDIDATE" if same_tf else "CROSS_TIMEFRAME_COARSER_TO_FINER_PATTERN_CANDIDATE"
                parent_child_links.append({"parent_node_id":p_id,"child_node_id":c_id,
                    "parent_timeframe":parent.get("timeframe"),"parent_sde_local_resolution_scale":parent.get("sde_local_resolution_scale"),
                    "child_timeframe":child.get("timeframe"),"child_sde_local_resolution_scale":child.get("sde_local_resolution_scale"),
                    "parent_pattern_family":parent.get("pattern_family_candidate"),"child_pattern_family":child.get("pattern_family_candidate"),
                    "parent_named_leg":wave.get("label"),"parent_named_leg_index":wave_index,
                    "relationship_type":link_kind,
                    "time_containment_pass":True,"price_envelope_containment_pass":True,
                    "price_envelope": {"low":leg_low,"high":leg_high,"tolerance":tolerance},
                    "status":"NESTED_STRUCTURE_HYPOTHESIS_SUPPORTED_BY_PRICE_TIME_CONTAINMENT",
                    "remaining_adjudication": ["LOWER_DEGREE_CH3_RULE_SEQUENCE", "PARENT_PATTERN_RULES", "CH8_IF_COMPLEX", "NO_CANONICAL_NEELY_DEGREE_PROMOTION"],
                    "authority":"NONCERTIFYING_CANDIDATE_LINK","structural_mutation_allowed":False})
    # The indexed enumerator changes discovery order only; restore the legacy
    # parent -> child -> named-leg ordering before exposing the link list.
    parent_child_links = _restore_legacy_parent_child_link_order(parent_child_links, nodes)

    # Single-pass adjacency avoids the old O(V*E) repeated full-edge scans.
    adjacency_audit = _attach_candidate_graph_adjacency(nodes, parent_child_links)
    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"ADJACENCY_COMPLETE",
        "candidate_nodes":len(nodes), "parent_child_links":len(parent_child_links),
        "elapsed_seconds":round(time.perf_counter()-graph_started,4)})
    status_counts = {}
    family_counts = {}
    for node in nodes:
        status = str(node.get("adjudication_status") or "UNKNOWN")
        fam = str(node.get("pattern_family_candidate") or "UNKNOWN")
        status_counts[status] = status_counts.get(status, 0) + 1
        family_counts[fam] = family_counts.get(fam, 0) + 1
    graph = {"engine": ENGINE_VERSION + "-CANDIDATE-GRAPH", "status": "RECURSIVE_CANDIDATE_DAG_GENERATED" if nodes else ("CANDIDATE_GRAPH_GENERATOR_UNAVAILABLE" if load_error else "NO_COMPETING_HYPOTHESES_AVAILABLE"),
        "authority": "NONCERTIFYING_CROSS_SCALE_STRUCTURE_ADJUDICATION",
        "analysis_cutoff": str(analysis_cutoff), "timeframe_order": list(timeframe_order),
        "search_scope": {"all_timeframes_preserved": True,"sde_local_scales": ["L1","L2","L3","L4"],
            "per_scale_bounded_horizon": "LATEST_TEN_CONNECTED_COMPLETED_MONOWAVES",
            "all_contiguous_suffix_partitions_enumerated": True,
            "all_non_geometry_rejected_hypotheses_retained_as_nodes": True,
            "all_rejected_hypotheses_preserved_by_counts_and_issue_codes": True,
            "recursive_node_expansion": "CROSS_SCALE_PARENT_LEG_CONTAINMENT_DAG; RECURSIVE LINKS ARE REPRESENTED AS REPEATABLE NODE EDGES, NOT A SINGLE GREEDY COUNT",
            "selected_probabilities": None,"empirical_probabilities": None,"canonical_degrees": None},
        "counts": {"candidate_node_count": len(nodes), "parent_child_link_count": len(parent_child_links),
            "competing_window_set_count": len(competing_sets), "nodes_by_adjudication_status": dict(sorted(status_counts.items())),
            "nodes_by_family": dict(sorted(family_counts.items())),
            "full_search_generated_hypothesis_count": sum(int(x.get("generated_hypotheses") or 0) for x in scale_audit),
            "retained_nonrejected_hypothesis_count": len(nodes),
            "rejected_geometry_count": sum(int(x.get("rejected_geometry_count") or 0) for x in scale_audit)},
        "scale_coverage_audit": scale_audit, "candidate_nodes": nodes,
        "competing_hypothesis_sets": competing_sets, "parent_child_links": parent_child_links,
        "execution_audit": {"node_count":len(nodes), "edge_count":len(parent_child_links),
            "adjacency_algorithm":adjacency_audit["algorithm"], "adjacency_edge_count":adjacency_audit["parent_child_link_count"],
            "search_exhaustive_within_declared_ten_swing_horizon":True},
        "known_limits": ["L1-L4 ARE SDE LOCAL RESOLUTION SCALES, NOT CANONICAL NEOWAVE DEGREE LABELS",
            "PRECONSTRUCTIVE PARAGRAPH PREDICATES ARE NOT FULLY EXECUTABLE; SOURCE STATUS REMAINS EXPLICIT",
            "GEOMETRY COMPATIBILITY IS NOT SOURCE-RULE CERTIFICATION OR AN EMPIRICAL PROBABILITY",
            "STALE SCALE NODES ARE HISTORICAL AUDIT ONLY AND CANNOT SUPPORT CURRENT TARGET/ETA"],
        "load_error": load_error, "structural_mutation_allowed":False,"certification_effect":"NONE","level_lock_effect":"NONE"}
    graph["payload_sha256"] = hashlib.sha256(json.dumps(graph, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    _emit_progress(progress_callback, {"phase":"RECURSIVE_GRAPH", "stage":"COMPLETE",
        "node_count":len(nodes), "edge_count":len(parent_child_links),
        "elapsed_seconds":round(time.perf_counter()-graph_started,4)})
    return graph


def build_recursive_degree_tree(*, records: Mapping[str, Mapping[str, Any]], ledgers: Mapping[str, Mapping[str, Any]],
                                timeframe_order: Sequence[str], analysis_cutoff: Any,
                                progress_callback: Callable[[Mapping[str, Any]], Any] | None = None) -> dict[str, Any]:
    tree_started = time.perf_counter()
    tf_rows = list(timeframe_order)
    _emit_progress(progress_callback, {"phase":"DEGREE_TREE", "stage":"STARTED",
        "timeframe_count":len(tf_rows), "scale_count":len(tf_rows)*4})
    links: list[dict[str, Any]] = []
    nodes = []
    for tf in tf_rows:
        rec = records.get(tf) if isinstance(records.get(tf), Mapping) else {}
        leg = rec.get("current_leg") if isinstance(rec.get("current_leg"), Mapping) else {}
        nodes.append({"timeframe": tf, "direction_candidate": leg.get("direction"),
                      "timeframe_local_sde_degree_candidate": leg.get("degree_candidate"),
                      "start": leg.get("start"), "current_extreme": leg.get("current_extreme"),
                      "wave_number": None, "wave_family": None,
                      "record_status": rec.get("status", "MISSING_TIMEFRAME_RECORD"),
                      "status": "CURRENT_MONOWAVE_CANDIDATE_NOT_CANONICALLY_LABELED" if leg else "NO_VALID_CURRENT_MONOWAVE_CANDIDATE"})
    for parent_tf, child_tf in zip(tf_rows, tf_rows[1:]):
        parent_rec = records.get(parent_tf) if isinstance(records.get(parent_tf), Mapping) else {}
        child_rec = records.get(child_tf) if isinstance(records.get(child_tf), Mapping) else {}
        parent_leg = parent_rec.get("current_leg") if isinstance(parent_rec.get("current_leg"), Mapping) else {}
        child_leg = child_rec.get("current_leg") if isinstance(child_rec.get("current_leg"), Mapping) else {}
        if not parent_leg or not child_leg:
            links.append({"parent_timeframe": parent_tf, "child_timeframe": child_tf,
                "status": "UNTESTABLE_MISSING_PARENT_OR_CHILD_CURRENT_LEG",
                "parent_record_status": parent_rec.get("status", "MISSING_TIMEFRAME_RECORD"),
                "child_record_status": child_rec.get("status", "MISSING_TIMEFRAME_RECORD"),
                "parent_current_leg_present": bool(parent_leg), "child_current_leg_present": bool(child_leg),
                "candidate_paths": [], "wave_role_candidates": [], "contained_completed_child_count": 0,
                "structural_mutation_allowed": False,
                "reason": "The adjacent timeframe link is retained; no available timeframe is silently skipped or substituted."})
            continue
        window = _parent_window(parent_leg)
        child_st, child_sp = _pt(child_leg, "start")
        child_et, child_ep = _pt(child_leg, "current_extreme")
        parent_dir = str(parent_leg.get("direction") or "").upper()
        child_dir = str(child_leg.get("direction") or "").upper()
        base = {"parent_timeframe": parent_tf, "child_timeframe": child_tf,
                "parent_leg_start": parent_leg.get("start"), "parent_leg_extreme": parent_leg.get("current_extreme"),
                "child_current_leg_start": child_leg.get("start"), "child_current_leg_extreme": child_leg.get("current_extreme"),
                "parent_direction": parent_dir, "child_direction": child_dir,
                "sde_degree_semantics": "L1-L4_ARE_TIMEFRAME_LOCAL_SCALES_NOT_NEOWAVE_DEGREE_NAMES"}
        if window is None or child_st is None or child_sp is None or child_et is None or child_ep is None:
            links.append({**base, "status": "UNTESTABLE_MISSING_PARENT_OR_CHILD_ENDPOINT", "subwave_ordinal": None, "wave_role_candidates": []})
            continue
        child_ledger = ledgers.get(child_tf) or {}
        parent_ledger = ledgers.get(parent_tf) or {}
        parent_atr = _num((((parent_ledger.get("levels") or {}).get(parent_leg.get("degree_candidate") or "") or {}).get("pivots") or [{}])[-1].get("local_atr14"))
        price_tolerance = max(0.05, 0.15 * (parent_atr or 0.0))
        rows = _wave_rows(child_ledger, child_tf)
        contained = [w for w in rows if _in_parent(w, window, price_tolerance)]
        completed_contained_before_current = [w for w in contained if w["end_ts"] <= child_st]
        if child_st > window["end_ts"]:
            links.append({**base, "status": "PARENT_TERMINATION_OR_NEXT_DEGREE_WAVE_UNRESOLVED",
                          "child_starts_after_parent_observed_extreme": True,
                          "status_reason": "Current child monowave begins after selected parent monowave extreme; it may be retracement or a subsequent wave.",
                          "contained_completed_child_count": len(completed_contained_before_current),
                          "contained_completed_child_swings": [{"id": w["id"], "degree": w["sde_degree"], "direction": w["direction"], "start": w["start"], "end": w["end"]} for w in completed_contained_before_current],
                          "completed_child_sequence_starts_at_parent_start": bool(completed_contained_before_current and completed_contained_before_current[0]["start_ts"] == window["start_ts"]),
                          "subwave_ordinal": None, "wave_role_candidates": [], "candidate_paths": [],
                          "structural_mutation_allowed": False})
            continue
        if child_st < window["start_ts"] or child_et > window["end_ts"]:
            links.append({**base, "status": "CURRENT_CHILD_MONOWAVE_NOT_FULLY_CONTAINED",
                          "contained_completed_child_count": len(completed_contained_before_current),
                          "contained_completed_child_swings": [{"id": w["id"], "degree": w["sde_degree"], "direction": w["direction"], "start": w["start"], "end": w["end"]} for w in completed_contained_before_current],
                          "subwave_ordinal": None, "wave_role_candidates": [], "candidate_paths": []})
            continue
        # To avoid counting the same physical wave at four SDE scales, exact endpoint
        # geometries are grouped and the highest-confidence scale is kept in the audit.
        unique: dict[tuple[str, str, float, float], dict[str, Any]] = {}
        for w in contained:
            key = (str(w["start_ts"]), str(w["end_ts"]), round(w["start_price"], 2), round(w["end_price"], 2))
            prior = unique.get(key)
            if prior is None or {"L1":1,"L2":2,"L3":3,"L4":4}.get(str(w["sde_degree"]),0) > {"L1":1,"L2":2,"L3":3,"L4":4}.get(str(prior["sde_degree"]),0):
                unique[key] = w
        contained = sorted(unique.values(), key=lambda x: (x["start_ts"], x["end_ts"]))
        # Retain only the connected suffix ending exactly at the current child start.
        connected_suffix: list[dict[str, Any]] = []
        expected_t, expected_p = child_st, child_sp
        for w in reversed(completed_contained_before_current):
            if w["end_ts"] != expected_t or abs(w["end_price"]-expected_p) > max(.05, abs(expected_p)*1e-5):
                if connected_suffix:
                    break
                continue
            connected_suffix.append(w)
            expected_t, expected_p = w["start_ts"], w["start_price"]
        connected_suffix.reverse()
        starts_at_parent = bool(connected_suffix and connected_suffix[0]["start_ts"] == window["start_ts"] and abs(connected_suffix[0]["start_price"]-window["start_price"]) <= price_tolerance)
        full_sequence_coverage = starts_at_parent and bool(connected_suffix) and connected_suffix[-1]["end_ts"] == child_st
        directions = [w["direction"] for w in connected_suffix] + ([child_dir] if child_dir in {"UP", "DOWN"} else [])
        trend = parent_dir if parent_dir in {"UP", "DOWN"} else (directions[0] if directions else None)
        expected_directions = []
        if trend:
            for i in range(len(directions)):
                expected_directions.append(trend if i % 2 == 0 else ("DOWN" if trend == "UP" else "UP"))
        alternating_ok = bool(directions) and directions == expected_directions
        ordinal = len(connected_suffix) + 1 if full_sequence_coverage else None
        role = _role_for_ordinal(ordinal, child_dir, trend, alternating_ok) if ordinal is not None and trend else {"status": "ORDINAL_UNRESOLVED_PARENT_SEQUENCE_NOT_FULLY_COVERED", "ordinal_candidate": None, "wave_role_candidates": []}
        candidate_paths = []
        if full_sequence_coverage and alternating_ok and ordinal is not None:
            candidate_paths.append({"candidate_wave_number": ordinal if ordinal <= 5 else None,
                                    "candidate_role": (role.get("wave_role_candidates") or [None])[0],
                                    "parent_wave_direction": trend, "child_subwave_direction_sequence": directions,
                                    "sequence_start_matches_parent_start": starts_at_parent,
                                    "sequence_end_matches_child_current_start": True,
                                    "status": role.get("status")})
        if full_sequence_coverage and alternating_ok and len(directions) >= 3:
            if len(directions) >= 3 and directions[:3] == [trend, "DOWN" if trend == "UP" else "UP", trend]:
                candidate_paths.append({"candidate_role": "IMPULSE_WAVE_3_DEVELOPING_CANDIDATE",
                                        "candidate_wave_number": 3, "status": "PARTIAL_SIMPLE_IMPULSE_DIRECTION_SKELETON",
                                        "evidence": "FIRST_TWO_CHILD_SWINGS_ALTERNATE_AND_CURRENT_THIRD_DIRECTION_MATCHES_PARENT",
                                        "requires": ["source-rule restrictions", "wave-2 origin not exceeded", "wave-3 not shortest", "wave-4 overlap check", "parent-pattern validation"]})
        links.append({**base,
            "status": "NESTED_SUBWAVE_ROLE_CANDIDATE" if full_sequence_coverage and alternating_ok else "NESTING_CANDIDATE_NEEDS_MORE_ENDPOINT_OR_RULE_EVIDENCE",
            "child_starts_after_parent_observed_extreme": False,
            "parent_price_envelope": {"low": window["low"], "high": window["high"]},
            "price_tolerance": round(price_tolerance, 3), "contained_completed_child_count": len(contained),
            "connected_suffix_before_current_child_leg": [{"id": w["id"], "degree": w["sde_degree"], "direction": w["direction"],
                "start": w["start"], "end": w["end"]} for w in connected_suffix],
            "sequence_starts_at_parent_start": starts_at_parent, "sequence_ends_at_current_child_start": full_sequence_coverage,
            "direction_sequence": directions, "expected_impulse_direction_sequence": expected_directions,
            "alternating_parent_direction_screen": alternating_ok,
            "subwave_ordinal": ordinal, "wave_role_candidates": role.get("wave_role_candidates", []),
            "candidate_paths": candidate_paths,
            "candidate_role_semantics": "CANDIDATE_ORDINAL_FROM_CONNECTED_CHILD_SWINGS; NOT_A_CANONICAL_NEOWAVE_WAVE_NUMBER",
            "authority": AUTHORITY, "structural_mutation_allowed": False})
    # Give each timeframe node the immediately finer link's parent-context role hypotheses.
    for node in nodes:
        outgoing = next((x for x in links if x.get("child_timeframe") == node["timeframe"]), None)
        if outgoing:
            node["role_within_parent"] = {"parent_timeframe": outgoing.get("parent_timeframe"), "status": outgoing.get("status"),
                                           "wave_number_candidates": [x.get("candidate_wave_number") for x in outgoing.get("candidate_paths", []) if x.get("candidate_wave_number")],
                                           "wave_role_candidates": outgoing.get("wave_role_candidates", [])}
    _emit_progress(progress_callback, {"phase":"DEGREE_TREE", "stage":"TIMEFRAME_LINKS_COMPLETE",
        "timeframe_nodes":len(nodes), "adjacent_links":len(links),
        "elapsed_seconds":round(time.perf_counter()-tree_started,4)})
    recursive_candidate_graph = _build_recursive_candidate_graph(records=records, ledgers=ledgers,
        timeframe_order=tf_rows, analysis_cutoff=analysis_cutoff, progress_callback=progress_callback)
    payload = {"engine": ENGINE_VERSION, "authority": AUTHORITY, "analysis_cutoff": str(analysis_cutoff),
               "timeframe_order": list(tf_rows), "nodes": nodes, "links": links,
               "recursive_candidate_graph": recursive_candidate_graph,
               "integration_contract": {"all_timeframes_preserved": True, "adjacent_links_preserved": True,
                   "missing_timeframes_are_not_skipped": True, "candidate_only": True,
                   "cross_scale_partition_graph_emitted": True,
                   "competing_family_groupings_preserved": True,
                   "candidate_edges_require_price_and_time_containment": True,
                   "SDE_L1_L4_are_not_promoted_to_canonical_NEOWAVE_degrees": True},
               "example_chain_support": {"desired_pattern": ["1M_WAVE_3", "1W_WAVE_1", "1D_WAVE_1", "3H_WAVE_1", "1H_WAVE_1", "15M_WAVE_3"],
                 "status": "NOT_FORCED; EACH_LINK_REQUIRES_CONTAINED_CONNECTED_CHILD_SEQUENCE_AND_SOURCE_RULE_SCREEN",
                 "what_is_proven": "Only the links whose endpoint/time/price and direction sequence constraints pass are retained as role candidates."},
               "structural_mutation_allowed": False, "certification_effect": "NONE", "level_lock_effect": "NONE"}
    payload["execution_audit"] = {"timeframe_node_count":len(nodes), "adjacent_timeframe_link_count":len(links),
        "recursive_candidate_graph_status":recursive_candidate_graph.get("status"),
        "recursive_candidate_graph_nodes":((recursive_candidate_graph.get("counts") or {}).get("candidate_node_count") if isinstance(recursive_candidate_graph, Mapping) else None),
        "recursive_candidate_graph_edges":((recursive_candidate_graph.get("counts") or {}).get("parent_child_link_count") if isinstance(recursive_candidate_graph, Mapping) else None)}
    payload["payload_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    _emit_progress(progress_callback, {"phase":"DEGREE_TREE", "stage":"COMPLETE",
        **payload["execution_audit"], "elapsed_seconds":round(time.perf_counter()-tree_started,4)})
    return payload
