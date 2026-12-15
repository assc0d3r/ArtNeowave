#!/usr/bin/env python3
"""Measured Chapter 12 Emulation and evidence-based Reverse Logic.

All predicates consume only the already revalidated CH9/CH6 market context.
Caller-authored feature booleans, ratios, interpretation counts, source refs,
weights and asserted centre positions are intentionally ignored.

This module is diagnostic only. It cannot certify, select a canonical count,
force completion, mutate structure or infer a market turn from one cutoff.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence

AUTHORITY = "REVALIDATED_CH9_CH6_MDA_NORMALIZED_OHLC_CH4_CH7_EVIDENCE"


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=str).encode("utf-8")


def _sha(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def _d(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        v = Decimal(str(value))
        return v if v.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _norm(value: Any) -> str:
    return str(value or "").strip().upper().replace(" ", "_").replace("-", "_")


def _family(ctx: Mapping[str, Any]) -> str:
    """Normalize spelling only; do not collapse Combination families into Zigzags."""
    value = _norm(ctx.get("pattern_family"))
    return {"IMPULSION": "IMPULSE", "TERMINAL": "TERMINAL_IMPULSE"}.get(value, value)


def _ext(ctx: Mapping[str, Any]) -> str:
    value = _norm(ctx.get("extension"))
    return {"WAVE1": "1ST", "1ST_WAVE": "1ST", "WAVE_1": "1ST",
            "WAVE3": "3RD", "3RD_WAVE": "3RD", "WAVE_3": "3RD",
            "WAVE5": "5TH", "5TH_WAVE": "5TH", "WAVE_5": "5TH"}.get(value, value)


def _points(ctx: Mapping[str, Any]) -> Mapping[str, Any]:
    value = ctx.get("endpoints")
    return value if isinstance(value, Mapping) else {}


def _pt(ctx: Mapping[str, Any], label: str) -> Mapping[str, Any] | None:
    value = _points(ctx).get(label.lower()) or _points(ctx).get(label.upper())
    return value if isinstance(value, Mapping) else None


def _price(point: Mapping[str, Any] | None) -> Decimal | None:
    if not isinstance(point, Mapping):
        return None
    return _d(point.get("price_decimal", point.get("price")))


def _length(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> Decimal | None:
    pa, pb = _price(a), _price(b)
    return abs(pb - pa) if pa is not None and pb is not None else None


def _ratio_cmp(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None,
               c: Mapping[str, Any] | None, d: Mapping[str, Any] | None,
               threshold: str) -> int | None:
    n, den, t = _length(a, b), _length(c, d), _d(threshold)
    if n is None or den in (None, Decimal(0)) or t is None:
        return None
    return -1 if n < t * den else 1 if n > t * den else 0


def _ratio_value(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None,
                 c: Mapping[str, Any] | None, d: Mapping[str, Any] | None) -> str | None:
    n, den = _length(a, b), _length(c, d)
    if n is None or den in (None, Decimal(0)):
        return None
    return format(n / den, "f")


def _label(value: Any) -> str:
    return str(value or "").strip().upper().replace("WAVE", "").replace(":", "").replace("-", "_").strip(" _()")


def _root_labels(ctx: Mapping[str, Any]) -> dict[str, str]:
    ids = ctx.get("ch4_ordered_wave_ids") or []
    labels = ctx.get("ch4_structure_labels") or []
    if isinstance(ids, list) and isinstance(labels, list) and len(ids) == len(labels):
        return {str(w): _label(l) for w, l in zip(ids, labels)}
    return {}


def _tree_root(ctx: Mapping[str, Any]) -> Mapping[str, Any] | None:
    value = ctx.get("ch7_proof_tree")
    return value if isinstance(value, Mapping) else None


def _tree_segments(ctx: Mapping[str, Any], node: Mapping[str, Any] | None = None):
    root = node if isinstance(node, Mapping) else _tree_root(ctx)
    segments = root.get("segments") if isinstance(root, Mapping) else None
    if not isinstance(segments, list):
        return []
    fallback = _root_labels(ctx) if root is _tree_root(ctx) else {}
    out = []
    for raw in segments:
        if not isinstance(raw, Mapping):
            continue
        wave_id = str(raw.get("wave_id", raw.get("id", "")))
        label = _label(raw.get("structure_label") or raw.get("progress_label") or fallback.get(wave_id))
        out.append((label, raw))
    return out


def _subtree(segment: Mapping[str, Any]) -> Mapping[str, Any] | None:
    child = segment.get("child_node")
    return child if isinstance(child, Mapping) else None


def _recursive_segments(ctx: Mapping[str, Any], node: Mapping[str, Any] | None = None,
                        path: tuple[str, ...] = (), depth: int = 0):
    if depth > 32:
        return
    for label, segment in _tree_segments(ctx, node):
        wave_id = str(segment.get("wave_id", segment.get("id", "")))
        current = path + ((label or f"ID:{wave_id}"),)
        yield current, label, segment
        child = _subtree(segment)
        if child is not None:
            yield from _recursive_segments(ctx, child, current, depth + 1)


def _evidence_base(ctx: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "measurement_authority": AUTHORITY,
        "authenticated_market_evidence_sha256": ctx.get("evidence_sha256"),
        "source_contract_sha256": ctx.get("ch9_source_contract_sha256"),
        "normalized_bars_sha256": ctx.get("normalized_bars_sha256"),
        "pivot_ledger_sha256": ctx.get("pivot_ledger_sha256"),
        "ch7_proof_tree_sha256": ctx.get("ch7_proof_tree_sha256"),
        "immutable_cutoff": ctx.get("immutable_cutoff"),
        "timeframe": ctx.get("timeframe"),
    }


def _rule(rule_id: str, result: str, evidence: Mapping[str, Any]) -> dict[str, Any]:
    return {"rule_id": rule_id, "result": result, "severity": "MAJOR",
            "evidence": dict(evidence)}


def _family_case(ctx: Mapping[str, Any], case: str) -> bool:
    fam, ext = _family(ctx), _ext(ctx)
    if case == "DOUBLE_FAILURE_VS_TRIANGLE":
        return fam in {"DOUBLE_FAILURE", "DOUBLE_FAILURE_CORRECTION"}
    if case == "DOUBLE_FLAT_EMULATES_IMPULSE":
        return fam == "DOUBLE_FLAT"
    if case == "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE":
        return fam in {"DOUBLE_ZIGZAG", "TRIPLE_ZIGZAG", "DOUBLE_COMBINATION_ZIGZAG_START"}
    if case == "TRIPLE_COMBINATION_EMULATES_IMPULSE":
        return fam in {"TRIPLE_COMBINATION", "TRIPLE_COMBINATION_CORRECTION",
                       "TRIPLE_COMBINATION_ZIGZAG_START", "TRIPLE_COMBINATION_FLAT_START"}
    if case == "EXT1_MISSING_W4_EMULATES_ZIGZAG":
        return fam in {"IMPULSE", "TERMINAL_IMPULSE"} and ext == "1ST"
    if case == "EXT5_MISSING_W2_EMULATES_ZIGZAG":
        return fam in {"IMPULSE", "TERMINAL_IMPULSE"} and ext == "5TH"
    return False


def _peer_impulse_contexts(ctx: Mapping[str, Any], peers: Sequence[Mapping[str, Any]], *,
                           include_terminal: bool = False) -> list[Mapping[str, Any]]:
    key = (ctx.get("normalized_bars_sha256"), ctx.get("instrument"), ctx.get("exchange"),
           ctx.get("timeframe"), ctx.get("immutable_cutoff"))
    out = []
    for peer in peers:
        if not isinstance(peer, Mapping) or peer.get("status") != "EVIDENCE_VERIFIED":
            continue
        pkey = (peer.get("normalized_bars_sha256"), peer.get("instrument"), peer.get("exchange"),
                peer.get("timeframe"), peer.get("immutable_cutoff"))
        if pkey != key:
            continue
        peer_family = _family(peer)
        if peer_family == "IMPULSE" or (include_terminal and peer_family == "TERMINAL_IMPULSE"):
            out.append(peer)
    return out


def _first_zigzag_metrics(ctx: Mapping[str, Any]) -> dict[str, Any]:
    component = ctx.get("first_zigzag_component")
    if not isinstance(component, Mapping) or len(component) != 4:
        return {"status": "UNTESTABLE", "reason": "SEALED_FIRST_ZIGZAG_0_A_B_C_PIVOTS_MISSING"}
    p = {str(k).lower(): v for k, v in component.items()}
    ratio = _ratio_value(p.get("a"), p.get("b"), p.get("0"), p.get("a"))
    cmp = _ratio_cmp(p.get("a"), p.get("b"), p.get("0"), p.get("a"), "0.618")
    return {"status": "MEASURED" if ratio is not None else "UNTESTABLE",
            "b_retracement_of_a": ratio,
            "b_retracement_vs_0_618": cmp,
            "b_does_not_exceed_0_618": cmp in (-1, 0) if cmp is not None else None,
            "pivots": {k: {"pivot_id": v.get("pivot_id"), "bar_index": v.get("bar_index"),
                           "price_decimal": v.get("price_decimal", v.get("price"))}
                       for k, v in p.items() if isinstance(v, Mapping)}}


def _correction_retracement_after_c(ctx: Mapping[str, Any]) -> dict[str, Any]:
    p0, pc = _pt(ctx, "0"), _pt(ctx, "c")
    bars = ctx.get("bars")
    if not isinstance(p0, Mapping) or not isinstance(pc, Mapping) or not isinstance(bars, list):
        return {"status": "UNTESTABLE", "reason": "COMPLETE_CORRECTION_ENDPOINTS_AND_POST_C_OHLC_REQUIRED"}
    a, c = _price(p0), _price(pc)
    if a is None or c is None or a == c:
        return {"status": "UNTESTABLE", "reason": "CORRECTION_0_C_LENGTH_INVALID"}
    cidx = pc.get("bar_index")
    post = [b for b in bars if isinstance(b, Mapping) and isinstance(b.get("bar_index"), int) and b["bar_index"] > cidx]
    if not post:
        return {"status": "NOT_OBSERVED", "post_c_bar_count": 0}
    span = abs(c - a)
    low_values = [_d(b.get("low_decimal", b.get("low"))) for b in post]
    high_values = [_d(b.get("high_decimal", b.get("high"))) for b in post]
    if any(v is None for v in (low_values if c > a else high_values)):
        return {"status": "UNTESTABLE", "reason": "POST_C_OHLC_DECIMAL_INVALID"}
    retraced = (c - min(low_values) if c > a else max(high_values) - c)
    if retraced is None:
        return {"status": "UNTESTABLE", "reason": "POST_C_OHLC_DECIMAL_INVALID"}
    cmp = -1 if retraced < Decimal("0.618") * span else 1 if retraced > Decimal("0.618") * span else 0
    return {"status": "MEASURED", "retracement_of_complete_0_C": format(retraced / span, "f"),
            "greater_than_0_618": cmp == 1, "exactly_0_618": cmp == 0,
            "post_c_bar_count": len(post), "post_c_extreme_retracement_decimal": format(retraced, "f")}


def _x_wave_summary(ctx: Mapping[str, Any]) -> dict[str, Any]:
    tree = _tree_root(ctx)
    if tree is None or not isinstance(tree.get("segments"), list):
        return {"status": "UNTESTABLE", "reason": "SEALED_CH7_RECURSIVE_TREE_MISSING"}
    labels = _root_labels(ctx)
    xs = []
    for label, seg in _tree_segments(ctx):
        effective = label or _label(labels.get(str(seg.get("wave_id", ""))))
        if effective in {"X", "X1", "X2"}:
            child = _subtree(seg)
            child_segments = _tree_segments(ctx, child) if child is not None else []
            xs.append({"wave_id": seg.get("wave_id"), "label": effective,
                       "child_segment_count": len(child_segments),
                       "child_structure_labels": [lab for lab, _ in child_segments],
                       "has_measured_subdivision": bool(child_segments),
                       "unsubdivided": not bool(child_segments)})
    return {"status": "MEASURED", "x_wave_count": len(xs),
            "unsubdivided_x_wave_count": sum(1 for x in xs if x["unsubdivided"]),
            "x_waves": xs, "tree_sha256": ctx.get("ch7_proof_tree_sha256"),
            "subdivision_basis": "NONEMPTY_AUTHENTICATED_CH7_CHILD_SEGMENT_LIST_ONLY"}


def _alternation_assessment(ctx: Mapping[str, Any], p1: Mapping[str, Any] | None,
                            p2: Mapping[str, Any] | None, p3: Mapping[str, Any] | None,
                            p4: Mapping[str, Any] | None) -> dict[str, Any]:
    """Measure Wave-2/Wave-4 price, time and CH7 subdivision equality.

    Chapter 12 calls for absence of alternation in all three dimensions but does
    not define a numerical near-equality band. Exact equality is therefore the
    only deterministic NO-ALTERNATION result; differences are not promoted to
    an affirmative alternation finding.
    """
    w2 = _length(p1, p2)
    w4 = _length(p3, p4)
    price_equal = (w2 == w4) if w2 is not None and w4 is not None else None
    elapsed = _elapsed(p1, p2, p3, p4)
    t2, t4 = _d(elapsed.get("wave2_seconds")), _d(elapsed.get("wave4_seconds"))
    time_equal = (t2 == t4) if t2 is not None and t4 is not None and t2 > 0 and t4 > 0 else None
    signatures = _wave_child_signatures(ctx, {"2", "4"})
    structure_equal = (signatures.get("2") == signatures.get("4")
                       if isinstance(signatures.get("2"), list) and isinstance(signatures.get("4"), list)
                       and signatures.get("2") and signatures.get("4") else None)
    dimensions = {"price": price_equal, "time": time_equal, "structure": structure_equal}
    if any(value is None for value in dimensions.values()):
        status = "UNTESTABLE"
    elif all(value is True for value in dimensions.values()):
        status = "NO_ALTERNATION_OBSERVED_EXACT_EQUALITY_ALL_DIMENSIONS"
    else:
        status = "NO_ALTERNATION_NOT_ESTABLISHED_EXACT_DIFFERENCES_OBSERVED"
    return {"status": status, "dimensions": dimensions,
            "wave2_price_length_decimal": format(w2, "f") if w2 is not None else None,
            "wave4_price_length_decimal": format(w4, "f") if w4 is not None else None,
            "wave2_elapsed_seconds": elapsed.get("wave2_seconds"),
            "wave4_elapsed_seconds": elapsed.get("wave4_seconds"),
            "wave2_ch7_child_signature": signatures.get("2"),
            "wave4_ch7_child_signature": signatures.get("4"),
            "comparison_policy": "EXACT_EQUALITY_ONLY; SOURCE_HAS_NO_NUMERIC_NEAR_ALTERNATION_TOLERANCE"}


def _extension_visible_zigzag_metrics(ctx: Mapping[str, Any], extension: str) -> dict[str, Any]:
    """Measure an explicitly CH4-sealed visible Zigzag associated with the impulse.

    The substructure must be supplied as pivot IDs in the authenticated CH4
    identity and independently resolved against the signed pivot ledger. The
    routine never manufactures a Zigzag by relabelling arbitrary impulse pivots.
    """
    component = ctx.get("emulation_visible_zigzag_component")
    if not isinstance(component, Mapping) or set(component) != {"0", "a", "b", "c"}:
        return {"status": "UNTESTABLE", "reason": "CH4_SEALED_EMULATION_VISIBLE_ZIGZAG_PIVOTS_MISSING"}
    p0, pa, pb, pc = (component.get(k) for k in ("0", "a", "b", "c"))
    if not all(isinstance(x, Mapping) for x in (p0, pa, pb, pc)):
        return {"status": "UNTESTABLE", "reason": "CH4_SEALED_EMULATION_VISIBLE_ZIGZAG_PIVOTS_INVALID"}
    order = [x.get("bar_index") for x in (p0, pa, pb, pc)]
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in order) or not all(order[i] < order[i + 1] for i in range(3)):
        return {"status": "UNTESTABLE", "reason": "CH4_SEALED_EMULATION_VISIBLE_ZIGZAG_PIVOTS_NOT_ORDERED"}
    c_a = _ratio_value(pb, pc, p0, pa)
    if c_a is None:
        return {"status": "UNTESTABLE", "reason": "VISIBLE_ZIGZAG_C_A_RATIO_NOT_MEASURABLE"}
    c_a_d = _d(c_a)
    comparison = 0 if c_a_d == Decimal("1.0") else -1 if c_a_d < Decimal("1.0") else 1
    condition = comparison <= 0 if extension == "1ST" else comparison >= 0 if extension == "5TH" else None
    return {"status": "MEASURED", "extension": extension, "c_to_a_ratio": c_a,
            "c_vs_a_exact_comparison": comparison,
            "visible_c_not_longer_than_a": comparison <= 0 if extension == "1ST" else None,
            "visible_c_at_least_as_long_as_a": comparison >= 0 if extension == "5TH" else None,
            "source_shape_condition_met": condition,
            "pivot_ids": {k: component[k].get("pivot_id") for k in ("0", "a", "b", "c")},
            "evidence_binding_sha256": ctx.get("emulation_visible_zigzag_component_sha256"),
            "source_limitation": "SHAPE_SUSCEPTIBILITY_ONLY; DOES_NOT_PROVE_A_MISSING_WAVE_OR_PATTERN_COMPLETION"}


def _validated_missing_wave_summary(mw: Any, ctx: Mapping[str, Any]) -> tuple[bool, str]:
    """Require the CH12 Missing-Waves output to bind to this exact market path.

    This is a consumer-side consistency check, not a replacement for the CH6
    signature validation performed by the Missing-Waves evidence contract.
    It prevents an unbound caller summary or a result from a different series
    from activating either extension-emulation case.
    """
    if not isinstance(mw, Mapping):
        return False, "MISSING_WAVE_POLICY_RESULT_MISSING"
    if mw.get("evidence_contract_status") != "EVIDENCE_VERIFIED":
        return False, "MISSING_WAVE_EVIDENCE_CONTRACT_NOT_VERIFIED"
    contract_sha = mw.get("evidence_contract_sha256")
    measured_sha = mw.get("measured_evidence_sha256")
    if not _is_sha256(contract_sha) or not _is_sha256(measured_sha):
        return False, "MISSING_WAVE_CONTRACT_OR_MEASURED_EVIDENCE_DIGEST_MISSING"
    rows = mw.get("rules")
    if not isinstance(rows, list):
        return False, "MISSING_WAVE_VALIDATED_RULE_LEDGER_MISSING"
    by_id = {str(row.get("rule_id")): row for row in rows if isinstance(row, Mapping)}
    contract = by_id.get("MW-EVIDENCE-CONTRACT")
    minimum = by_id.get("MW-MINIMUM-POINTS")
    scale = by_id.get("MW-SCALE")
    standard = by_id.get("MW-STANDARD-CORRECTION")
    susceptibility = by_id.get("MW-SUSCEPTIBILITY")
    if not all(isinstance(x, Mapping) for x in (contract, minimum, scale, standard, susceptibility)):
        return False, "MISSING_WAVE_REQUIRED_MEASUREMENT_ROWS_MISSING"
    if contract.get("result") != "PASS" or (contract.get("evidence") or {}).get("contract_sha256") != contract_sha:
        return False, "MISSING_WAVE_CONTRACT_ROW_NOT_BOUND"
    min_ev = minimum.get("evidence") or {}
    if (min_ev.get("normalized_bars_sha256") != ctx.get("normalized_bars_sha256") or
            min_ev.get("pivot_ledger_sha256") != ctx.get("pivot_ledger_sha256") or
            not _is_sha256(min_ev.get("point_ledger_sha256"))):
        return False, "MISSING_WAVE_MEASUREMENTS_FROM_DIFFERENT_MARKET_PATH"
    if min_ev.get("data_points") != mw.get("observed_data_points") or min_ev.get("minimum_points") != mw.get("minimum_data_points"):
        return False, "MISSING_WAVE_POINT_COUNT_NOT_BOUND_TO_POLICY_RESULT"
    if min_ev.get("state") != mw.get("status"):
        return False, "MISSING_WAVE_POLICY_STATE_NOT_BOUND_TO_MEASURED_ROW"
    expected_open = mw.get("status") in {
        "MISSING_WAVE_STRONGLY_INDICATED_IF_LABELS_VALID",
        "MISSING_WAVE_POSSIBLE_DECREASING_WITH_ADDITIONAL_POINTS",
    }
    if mw.get("possibility_open") is not expected_open:
        return False, "MISSING_WAVE_POSSIBILITY_FLAG_CONTRADICTS_SOURCE_DENSITY_BAND"
    if scale.get("result") != "PASS" or (scale.get("evidence") or {}).get("scale") != mw.get("measured_scale"):
        return False, "MISSING_WAVE_SCALE_NOT_AUTHENTICATED"
    if standard.get("result") not in {"PASS", "NOT_APPLICABLE"}:
        return False, "MISSING_WAVE_STANDARD_CORRECTION_CLASS_NOT_AUTHENTICATED"
    if susceptibility.get("result") != "PASS" or (susceptibility.get("evidence") or {}).get("family") != mw.get("measured_pattern_key"):
        return False, "MISSING_WAVE_PATTERN_IDENTITY_NOT_AUTHENTICATED"
    if mw.get("measured_pattern_key") != _family(ctx) or _norm(mw.get("measured_extension")) != _ext(ctx):
        return False, "MISSING_WAVE_CH4_PATTERN_OR_EXTENSION_BINDING_MISMATCH"
    return True, "BOUND_TO_AUTHENTICATED_CH9_CH6_CH4_CH7_MARKET_PATH"


def _is_sha256(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
        return True
    except ValueError:
        return False


def evaluate_emulation(ctx: Mapping[str, Any] | None, *, missing_waves: Mapping[str, Any] | None = None,
                       peer_contexts: Sequence[Mapping[str, Any]] = (),
                       channeling_by_candidate: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate each source-defined Emulation case using sealed market data.

    Only family/extension sealed into CH4 and measurements reconstructed from
    CH9/CH6 bars, pivots and CH7 recursive tree determine applicability.
    """
    if not isinstance(ctx, Mapping) or ctx.get("status") != "EVIDENCE_VERIFIED":
        ev = {"reason": "AUTHENTICATED_CH9_CH6_MARKET_CONTEXT_REQUIRED",
              "context_status": ctx.get("status") if isinstance(ctx, Mapping) else "MISSING",
              "measurement_authority": "NONE",
              "authenticated_market_evidence_sha256": None}
        row = _rule("EMU-SCOPE-EVIDENCE", "UNTESTABLE", ev)
        return {"engine": "EMU-3.0-MEASURED", "status": "UNTESTABLE", "branches": [], "rules": [row],
                "measurement_authority": "NONE", "final_lock_permitted": False,
                "structural_mutation_allowed": False}

    base = _evidence_base(ctx)
    family, extension = _family(ctx), _ext(ctx)
    mw = missing_waves if isinstance(missing_waves, Mapping) else {}
    mw_bound, mw_binding_reason = _validated_missing_wave_summary(mw, ctx)
    # An unbound MW summary is not consumed, even if it asserts VERIFIED/POSSIBLE.
    if not mw_bound:
        mw = {}
    peers = _peer_impulse_contexts(ctx, peer_contexts)
    peers_including_terminal = _peer_impulse_contexts(ctx, peer_contexts, include_terminal=True)
    rows: list[dict[str, Any]] = []
    branches: list[dict[str, Any]] = []
    active_cases = [case for case in (
        "DOUBLE_FAILURE_VS_TRIANGLE", "DOUBLE_FLAT_EMULATES_IMPULSE",
        "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE", "TRIPLE_COMBINATION_EMULATES_IMPULSE",
        "EXT1_MISSING_W4_EMULATES_ZIGZAG", "EXT5_MISSING_W2_EMULATES_ZIGZAG")
        if _family_case(ctx, case)]

    for case in active_cases:
        evidence = dict(base)
        evidence.update({"sealed_pattern_family": family, "sealed_extension": extension,
                         "case": case, "source_rule_semantics": "MEASURED_NO_CALLER_FEATURES_OR_HEURISTIC_SCORE"})
        result = "UNTESTABLE"

        if case == "DOUBLE_FAILURE_VS_TRIANGLE":
            origin, a, b, c, d = (_pt(ctx, key) for key in ("0", "a", "b", "c", "d"))
            p0, pa, pb, pc, pd = (_price(x) for x in (origin, a, b, c, d))
            if all(x is not None for x in (p0, pa, pb, pc, pd)) and pa != p0:
                # Source text: the presumed D wave exceeds the top/extreme of
                # Wave A. It does NOT state a D-beyond-B requirement.
                beyond_a = (pd - pa) * (pa - p0) > 0
                cmp_d_a = 1 if beyond_a else 0 if pd == pa else -1
                wave_a_length = abs(pa - p0)
                wave_c_length = abs(pc - pb)
                internal_c_a = (wave_c_length / wave_a_length) if wave_a_length else None
                # External relationship is the C endpoint's displacement from
                # the end of A, not the internal B-C length repeated as an
                # external ratio. No unsourced numeric match tolerance is used.
                external_c_endpoint_from_a = abs(pc - pa) / wave_a_length if wave_a_length else None
                c_direction = 1 if pc > pb else -1 if pc < pb else 0
                external_levels = {level: pa + Decimal(c_direction) * Decimal(level) * wave_a_length
                                   for level in ("0.618", "1.0", "1.618", "2.618")} if c_direction else {}
                exact_level_matches = [level for level, price in external_levels.items() if pc == price]
                evidence.update({"wave_0_endpoint": origin.get("price_decimal", origin.get("price")),
                                 "wave_a_endpoint": a.get("price_decimal", a.get("price")),
                                 "wave_b_endpoint": b.get("price_decimal", b.get("price")),
                                 "wave_c_endpoint": c.get("price_decimal", c.get("price")),
                                 "wave_d_endpoint": d.get("price_decimal", d.get("price")),
                                 "d_exceeds_wave_a_extreme_in_0_to_a_direction": beyond_a,
                                 "d_vs_a_directional_comparison": cmp_d_a,
                                 "d_beyond_b_observation_only_not_source_decisive": bool((pd - pb) * (pa - p0) > 0),
                                 "wave_c_to_wave_a_internal_length_ratio": format(internal_c_a, "f") if internal_c_a is not None else None,
                                 "wave_c_endpoint_external_displacement_from_a_end_over_a_length": format(external_c_endpoint_from_a, "f") if external_c_endpoint_from_a is not None else None,
                                 "external_c_endpoint_projection_levels_from_a_end": {k: format(v, "f") for k, v in external_levels.items()},
                                 "external_c_endpoint_exact_fibonacci_level_matches": exact_level_matches,
                                 "internal_triangle_a_c_0_618_comparison": _ratio_cmp(origin, a, b, c, "0.618"),
                                 "external_level_interpretation": "SOURCE_CALLS_FOR_AN_IMPORTANT_WAVE_A_EXTERNAL_PRICE_LEVEL; NO_SINGLE_REQUIRED_RATIO_OR_MATCH_TOLERANCE_IS_SPECIFIED",
                                 "source_decisive_test": "D_WAVE_EXCEEDS_WAVE_A_EXTREME_DURING_FORMATION; B_EXTREME_IS_REPORTED_BUT_IS_NOT_THE_SOURCE_DECISIVE_TEST"})
                result = "DOUBLE_FAILURE_SUPPORTED" if beyond_a else "UNRESOLVED"
            else:
                evidence["missing_measurements"] = [name for name, value in
                    (("0", origin), ("A", a), ("B", b), ("C", c), ("D", d)) if not isinstance(value, Mapping)]

        elif case == "DOUBLE_FLAT_EMULATES_IMPULSE":
            if len(peers) != 1:
                evidence.update({"paired_impulse_candidate_count": len(peers),
                                 "reason": "EXACTLY_ONE_SAME_SERIES_AUTHENTICATED_IMPULSE_ALTERNATIVE_REQUIRED"})
            else:
                imp = peers[0]
                p0, p1, p2, p3, p4, p5 = (_pt(imp, k) for k in ("0", "1", "2", "3", "4", "5"))
                w2cmp = _ratio_cmp(p1, p2, p0, p1, "0.618")
                w31 = _ratio_value(p2, p3, p0, p1)
                w3cmp = _ratio_cmp(p2, p3, p0, p1, "1.618")
                xs = _x_wave_summary(ctx)
                xpoints = [(lab, _pt(ctx, lab.lower())) for lab in ("x", "x1", "x2")]
                impulse_legs = [
                    ("WAVE_1", p0, p1), ("WAVE_2", p1, p2), ("WAVE_3", p2, p3),
                    ("WAVE_4", p3, p4), ("WAVE_5", p4, p5),
                ]
                leg_lengths = {name: _length(start, end) for name, start, end in impulse_legs}
                valid_lengths = {name: value for name, value in leg_lengths.items() if value is not None}
                longest_length = max(valid_lengths.values()) if len(valid_lengths) == 5 else None
                longest_names = sorted(name for name, value in valid_lengths.items()
                                       if longest_length is not None and value == longest_length)
                longest_midpoints = {}
                for name, start, end in impulse_legs:
                    if name not in longest_names:
                        continue
                    ps, pe = _price(start), _price(end)
                    if ps is not None and pe is not None:
                        longest_midpoints[name] = (ps + pe) / 2
                midpoint_matches = [
                    {"longest_wave": name, "x_label": lab}
                    for name, midpoint in longest_midpoints.items()
                    for lab, point in xpoints if _price(point) == midpoint
                ]
                midpoint_deltas = {
                    name: {lab: format(abs(_price(point) - midpoint), "f")
                           for lab, point in xpoints if _price(point) is not None}
                    for name, midpoint in longest_midpoints.items()
                }
                longest_name = longest_names[0] if len(longest_names) == 1 else None
                elapsed = _elapsed(p1,p2,p3,p4)
                price_lengths = {"wave2": format(_length(p1,p2),"f") if _length(p1,p2) is not None else None,
                                 "wave4": format(_length(p3,p4),"f") if _length(p3,p4) is not None else None}
                structure_signatures = _wave_child_signatures(imp, {"2", "4"})
                w2_indices = [x.get("bar_index") if isinstance(x, Mapping) else None for x in (p1,p2,p3)]
                wave2_complete = all(isinstance(x, int) and not isinstance(x, bool) for x in w2_indices) and w2_indices[0] < w2_indices[1] < w2_indices[2]
                evidence.update({"paired_impulse_candidate_id": imp.get("candidate_id"),
                                 "paired_impulse_evidence_sha256": imp.get("evidence_sha256"),
                                 "wave2_retracement_vs_0_618": w2cmp, "wave3_to_wave1_ratio": w31,
                                 "wave3_to_wave1_vs_1_618": w3cmp,
                                 "wave2_and_wave4_price_lengths": price_lengths,
                                 "wave2_vs_wave4_price_length_ratio_smaller_over_larger": _ratio_from_lengths(price_lengths),
                                 "wave2_and_wave4_elapsed_seconds": elapsed,
                                 "wave2_vs_wave4_time_ratio_smaller_over_larger": _time_ratio_seconds(elapsed),
                                 "wave2_and_wave4_ch7_child_structure": structure_signatures,
                                 "wave2_and_wave4_structure_alternation_observable": (structure_signatures.get("2") != structure_signatures.get("4") if structure_signatures.get("2") is not None and structure_signatures.get("4") is not None else None),
                                 "wave2_completion_proved_by_following_wave3_pivot": wave2_complete,
                                 "x_wave_unsubdivision": xs, "longest_impulse_wave_by_measured_price_length": longest_name,
                                 "longest_impulse_wave_tied_labels": longest_names,
                                 "longest_impulse_wave_length_decimal": format(longest_length, "f") if longest_length is not None else None,
                                 "longest_impulse_wave_length_by_label": {k: format(v, "f") for k, v in leg_lengths.items() if v is not None},
                                 "longest_impulse_wave_midpoints_by_label": {k: format(v, "f") for k, v in longest_midpoints.items()},
                                 "x_wave_exact_longest_wave_midpoint_matches": midpoint_matches,
                                 "x_wave_midpoint_absolute_price_deltas": midpoint_deltas,
                                 "midpoint_method": "HALF_OF_MEASURED_LONGEST_IMPULSE_LEG; NO_UNSOURCED_TOLERANCE_FOR_MATCH",
                                 "wave5_vs_wave3_length": _ratio_value(p4,p5,p2,p3) if p2 and p3 and p4 and p5 else None,
                                 "wave5_exceeds_wave3": (_length(p4,p5) > _length(p2,p3)) if all((_length(p4,p5),_length(p2,p3))) else None,
                                 "price_time_structure_alternation": "MEASURED_METRICS_REPORTED_NO_UNSOURCE_DEFINED_SIMILARITY_TOLERANCE"})
                alternation = _alternation_assessment(imp, p1, p2, p3, p4)
                x_midpoint_exact = any(match["longest_wave"] == "WAVE_3" for match in midpoint_matches)
                w5_not_larger_than_w3 = (_length(p4, p5) <= _length(p2, p3)
                                         if _length(p4, p5) is not None and _length(p2, p3) is not None else None)
                w3_not_extended = (w3cmp in (-1, 0)) if w3cmp is not None else None
                clues = {
                    "completed_wave2_terminates_beyond_61_8_percent": bool(wave2_complete and w2cmp == 1),
                    "overdeep_wave2_observed_but_not_yet_completed": bool(not wave2_complete and w2cmp == 1),
                    "no_alternation_in_price_time_and_structure_exactly_observed": alternation.get("status") == "NO_ALTERNATION_OBSERVED_EXACT_EQUALITY_ALL_DIMENSIONS",
                    "presumed_wave3_not_more_than_161_8_percent_of_wave1": w3_not_extended,
                    "presumed_wave5_not_larger_than_wave3": w5_not_larger_than_w3,
                    "presumed_wave3_midpoint_is_exactly_observed_as_x": x_midpoint_exact,
                }
                evidence.update({"wave2_wave4_alternation_assessment": alternation,
                                 "source_three_clue_ledger": clues,
                                 "missing_x_midpoint_hypothesis": "EXACT_WAVE3_MIDPOINT_MATCH_ONLY; OTHERWISE_MIDPOINT_IS_A_PROJECTION_NOT_AN_OBSERVED_X",
                                 "wave5_should_be_larger_if_presumed_wave3_is_not_extended": w5_not_larger_than_w3})
                if w2cmp == 1:
                    # A beyond-61.8 termination is corrective evidence; an in-
                    # progress excursion remains only possible, not complete.
                    result = "CORRECTIVE_EMULATION_SUPPORTED" if wave2_complete else "POSSIBLE"
                elif (clues["no_alternation_in_price_time_and_structure_exactly_observed"] and
                      w3_not_extended is True and w5_not_larger_than_w3 is True):
                    result = "POSSIBLE"
                elif (w2cmp is not None or w3cmp is not None or
                      alternation.get("status") != "UNTESTABLE"):
                    result = "WEAK"

        elif case == "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE":
            first = _first_zigzag_metrics(ctx)
            retrace = _correction_retracement_after_c(ctx)
            candidate_peers = peers_including_terminal
            imp = candidate_peers[0] if len(candidate_peers) == 1 else None
            imp_metrics: dict[str, Any] = {}
            if imp:
                p0, p1, p2, p3, p4, p5 = (_pt(imp, k) for k in ("0", "1", "2", "3", "4", "5"))
                elapsed = _elapsed(p1, p2, p3, p4)
                price_lengths = {"wave2": _length(p1, p2), "wave4": _length(p3, p4)}
                lengths_text = {k: format(v, "f") if v is not None else None for k, v in price_lengths.items()}
                alternation = _alternation_assessment(imp, p1, p2, p3, p4)
                w31cmp = _ratio_cmp(p2, p3, p0, p1, "1.618")
                w53cmp = _ratio_cmp(p4, p5, p2, p3, "1.0")
                channel = (channeling_by_candidate or {}).get(str(imp.get("candidate_id")), {})
                break_result = _registered_result(channel, "CHN-REAL-2_4-BREAK-TIME")
                terminal = _family(imp) == "TERMINAL_IMPULSE"
                peer_extension = _ext(imp)
                odd_wave_signatures = _wave_child_signatures(imp, {"3", "5"})
                odd_wave_zigzags = all(isinstance(odd_wave_signatures.get(k), list) and
                                       [x for x in odd_wave_signatures.get(k, [])] == ["5", "3", "5"]
                                       for k in ("3", "5"))
                imp_metrics = {
                    "paired_impulse_candidate_id": imp.get("candidate_id"),
                    "paired_impulse_pattern_family": _family(imp),
                    "paired_impulse_extension": peer_extension,
                    "wave3_to_wave1_ratio": _ratio_value(p2, p3, p0, p1),
                    "wave3_to_wave1_vs_1_618": w31cmp,
                    "wave5_to_wave3_ratio": _ratio_value(p4, p5, p2, p3),
                    "wave5_not_a_measured_extension_vs_wave3": (w53cmp in (-1, 0)) if w53cmp is not None else None,
                    "wave5_extension_exception_to_wave3_extension_requirement": peer_extension == "5TH",
                    "wave2_retracement_of_wave1": _ratio_value(p2, p1, p0, p1),
                    "wave4_retracement_of_wave3": _ratio_value(p4, p3, p2, p3),
                    "wave2_wave4_price_and_time_structure_alternation": alternation,
                    "post_wave5_2_4_break_result": break_result,
                    "post_wave5_break_too_late_for_source_clue": break_result == "FAIL",
                    "terminal_exception_present": terminal,
                    "wave3_wave5_ch7_substructures": odd_wave_signatures,
                    "triple_zigzag_odd_waves_are_5_3_5": odd_wave_zigzags,
                    "qualitative_channeling_similarity": "OBSERVATIONAL_ONLY_NO_NUMERIC_THRESHOLD",
                }
            xs = _x_wave_summary(ctx)
            clues = {
                "first_zigzag_b_does_not_exceed_61_8_percent_of_a": first.get("b_does_not_exceed_0_618"),
                "later_complete_double_zigzag_retraced_more_than_61_8_percent": retrace.get("greater_than_0_618"),
                "paired_impulse_wave3_ratio_not_extending": (imp_metrics.get("wave3_to_wave1_vs_1_618") in (-1, 0)) if imp_metrics else None,
                "paired_impulse_has_no_5th_extension_exception": (imp_metrics.get("wave5_extension_exception_to_wave3_extension_requirement") is False) if imp_metrics else None,
                "paired_impulse_wave3_nonextension_clue_applies": (
                    imp_metrics.get("wave3_to_wave1_vs_1_618") in (-1, 0) and
                    imp_metrics.get("wave5_extension_exception_to_wave3_extension_requirement") is False
                ) if imp_metrics else None,
                "paired_impulse_wave2_wave4_no_exact_alternation": (imp_metrics.get("wave2_wave4_price_and_time_structure_alternation", {}).get("status") == "NO_ALTERNATION_OBSERVED_EXACT_EQUALITY_ALL_DIMENSIONS") if imp_metrics else None,
                "post_wave5_2_4_break_too_late": imp_metrics.get("post_wave5_break_too_late_for_source_clue") if imp_metrics else None,
                "triple_zigzag_odd_waves_are_not_impulsions_unless_terminal": (imp_metrics.get("triple_zigzag_odd_waves_are_5_3_5") is True and not imp_metrics.get("terminal_exception_present")) if imp_metrics else None,
            }
            channel_rows = channeling_by_candidate or {}
            own_channel = channel_rows.get(str(ctx.get("candidate_id")), {})
            own_containment = _registered_result(own_channel, "CHN-COMPLEX-CORRECTION-CONTAINMENT")
            evidence.update({"first_zigzag_b_vs_a": first, "complete_correction_retracement": retrace,
                             "paired_impulse_metrics": imp_metrics, "source_clue_ledger": clues,
                             "x_wave_evidence": xs,
                             "complex_correction_channel_containment_result": own_containment,
                             "qualitative_channeling_similarity": "OBSERVATIONAL_ONLY_NO_NUMERIC_THRESHOLD",
                             "directional_leg_similarity": "OBSERVATIONAL_ONLY_NO_NUMERIC_THRESHOLD",
                             "paired_impulse_candidate_count": len(candidate_peers)})
            if retrace.get("greater_than_0_618") is True:
                result = "CORRECTIVE_EMULATION_SUPPORTED"
            elif imp_metrics and (clues["paired_impulse_wave3_nonextension_clue_applies"] is True or
                                  clues["paired_impulse_wave2_wave4_no_exact_alternation"] is True or
                                  clues["post_wave5_2_4_break_too_late"] is True):
                result = "POSSIBLE"
            elif first.get("status") == "MEASURED" or imp is not None:
                result = "WEAK"

        elif case == "TRIPLE_COMBINATION_EMULATES_IMPULSE":
            xs = _x_wave_summary(ctx)
            evidence.update({"x_wave_structure": xs,
                             "source_definition": "TRIPLE_COMBINATION_CAN_EMULATE_AN_IMPULSE_WHEN_ITS_X_WAVE_CONNECTORS_ARE_NOT_RECOGNIZED_AS_SUBDIVIDED_CORRECTIVE_CONNECTORS"})
            if xs.get("status") == "MEASURED":
                if xs.get("x_wave_count", 0) >= 2 and xs.get("unsubdivided_x_wave_count", 0) >= 2:
                    result = "POSSIBLE"
                elif xs.get("x_wave_count", 0) > 0:
                    result = "WEAK"
                else:
                    result = "UNTESTABLE"

        elif case in {"EXT1_MISSING_W4_EMULATES_ZIGZAG", "EXT5_MISSING_W2_EMULATES_ZIGZAG"}:
            expected_wave = "WAVE_4" if case.startswith("EXT1") else "WAVE_2"
            possibility = mw.get("possibility_open")
            evidence.update({"likely_missing_wave_from_sealed_extension": expected_wave if mw_bound else None,
                             "missing_wave_binding_status": "BOUND" if mw_bound else "UNBOUND",
                             "missing_wave_binding_reason": mw_binding_reason,
                             "missing_wave_contract_status": mw.get("evidence_contract_status"),
                             "missing_wave_evidence_contract_sha256": mw.get("evidence_contract_sha256"),
                             "missing_wave_measured_evidence_sha256": mw.get("measured_evidence_sha256"),
                             "missing_wave_observed_points": mw.get("observed_data_points"),
                             "missing_wave_minimum_points": mw.get("minimum_data_points"),
                             "missing_wave_state": mw.get("status"),
                             "pattern_completion_confirmed": False,
                             "source_limitation": "MISSING_WAVE_CANNOT_BE_PROVEN_UNTIL_PATTERN_COMPLETES"})
            visible = _extension_visible_zigzag_metrics(ctx, extension)
            evidence.update({"visible_zigzag_shape_measurement": visible})
            condition = visible.get("source_shape_condition_met")
            if mw_bound and possibility is True and condition is True:
                result = "POSSIBLE"
            elif mw_bound and possibility is True and condition is False:
                result = "WEAK"
            elif mw_bound and possibility is False:
                result = "WEAK"

        evidence["case_result"] = result
        branches.append({"branch": case, "result": result, "evidence": evidence})
        rows.append(_rule(_CASE_RULE_IDS[case], result, evidence))

    if not active_cases:
        evidence = dict(base)
        evidence.update({"sealed_pattern_family": family, "sealed_extension": extension,
                         "reason": "NO_SOURCE_DEFINED_EMULATION_CASE_APPLIES_TO_AUTHENTICATED_CH4_IDENTITY"})
        rows.append(_rule("EMU-SCOPE-EVIDENCE", "NOT_APPLICABLE", evidence))
    status = "MEASURED_DIAGNOSTIC" if branches else "NOT_APPLICABLE"
    return {"engine": "EMU-3.0-MEASURED", "status": status, "branches": branches, "rules": rows,
            "measurement_authority": AUTHORITY, "market_evidence_sha256": ctx.get("evidence_sha256"),
            "final_lock_permitted": False, "certification_authority": "NONE",
            "structural_mutation_allowed": False}


_CASE_RULE_IDS = {
    "DOUBLE_FAILURE_VS_TRIANGLE": "EMU-DOUBLE_FAILURE_VS_TRIANGLE",
    "DOUBLE_FLAT_EMULATES_IMPULSE": "EMU-DOUBLE_FLAT_EMULATES_IMPULSE",
    "DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE": "EMU-DOUBLE_TRIPLE_ZIGZAG_EMULATES_IMPULSE",
    "TRIPLE_COMBINATION_EMULATES_IMPULSE": "EMU-TRIPLE_COMBINATION_EMULATES_IMPULSE",
    "EXT1_MISSING_W4_EMULATES_ZIGZAG": "EMU-EXT1_MISSING_W4_EMULATES_ZIGZAG",
    "EXT5_MISSING_W2_EMULATES_ZIGZAG": "EMU-EXT5_MISSING_W2_EMULATES_ZIGZAG",
}


def _elapsed(p1: Mapping[str, Any] | None, p2: Mapping[str, Any] | None,
             p3: Mapping[str, Any] | None, p4: Mapping[str, Any] | None) -> dict[str, Any]:
    def sec(a, b):
        if not isinstance(a, Mapping) or not isinstance(b, Mapping): return None
        try:
            from datetime import datetime
            ta = datetime.fromisoformat(str(a.get("timestamp_utc")).replace("Z", "+00:00"))
            tb = datetime.fromisoformat(str(b.get("timestamp_utc")).replace("Z", "+00:00"))
            return (tb - ta).total_seconds()
        except Exception:
            return None
    return {"wave2_seconds": sec(p1, p2), "wave4_seconds": sec(p3, p4)}


def _time_ratio_seconds(elapsed: Mapping[str, Any]) -> str | None:
    w2, w4 = _d(elapsed.get("wave2_seconds")), _d(elapsed.get("wave4_seconds"))
    if w2 is None or w4 is None or w2 <= 0 or w4 <= 0:
        return None
    return format(min(w2, w4) / max(w2, w4), "f")


def _ratio_from_lengths(lengths: Mapping[str, Any]) -> str | None:
    a, b = _d(lengths.get("wave2")), _d(lengths.get("wave4"))
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return format(min(a, b) / max(a, b), "f")


def _wave_child_signatures(ctx: Mapping[str, Any], wanted: set[str]) -> dict[str, list[str] | None]:
    found: dict[str, list[str] | None] = {}
    for label, segment in _tree_segments(ctx):
        if label not in wanted:
            continue
        child = _subtree(segment)
        found[label] = ([lab for lab, _ in _tree_segments(ctx, child)] if child is not None else None)
    return found


def _registered_result(section: Mapping[str, Any], rule_id: str) -> str | None:
    rows = section.get("rules") if isinstance(section, Mapping) else None
    if not isinstance(rows, list): return None
    row = next((r for r in rows if isinstance(r, Mapping) and r.get("rule_id") == rule_id), None)
    return str(row.get("result")) if row else None


def _position_paths(ctx: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Find only the three exact nested center positions from the authenticated CH7 tree."""
    tree = _tree_root(ctx)
    if tree is None:
        return []
    found: list[dict[str, Any]] = []
    for path, label, segment in _recursive_segments(ctx):
        child = _subtree(segment)
        if child is not None:
            child_labels = [lab for lab, _ in _tree_segments(ctx, child)]
            if label == "B" and "B" in child_labels:
                found.append({"position": "WAVE_B_OF_WAVE_B", "path": list(path + ("B",)),
                              "parent_wave_id": segment.get("wave_id"),
                              "proof_tree_sha256": ctx.get("ch7_proof_tree_sha256")})
            if label == "3" and "3" in child_labels:
                found.append({"position": "WAVE_3_OF_WAVE_3", "path": list(path + ("3",)),
                              "parent_wave_id": segment.get("wave_id"),
                              "proof_tree_sha256": ctx.get("ch7_proof_tree_sha256")})
    # The X centre position is valid only when the authenticated parent family is
    # explicitly identified as a non-standard complex correction.
    fam = _family(ctx)
    if "NONSTANDARD" in fam or "NON_STANDARD" in fam:
        for path, label, segment in _recursive_segments(ctx):
            if label in {"X", "X1", "X2"}:
                found.append({"position": "WAVE_X_OF_NONSTANDARD_COMPLEX_CORRECTION",
                              "path": list(path), "wave_id": segment.get("wave_id"),
                              "proof_tree_sha256": ctx.get("ch7_proof_tree_sha256")})
    # Deterministic dedupe preserves proof paths but avoids duplicate leaf paths.
    seen = set(); out = []
    for item in found:
        key = (item["position"], tuple(item["path"]))
        if key not in seen:
            seen.add(key); out.append(item)
    return out


def _admissibility(entry: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """A Reverse Logic interpretation is acceptable only after source-required
    construction/completion sections are actually measured. Emulation is
    diagnostic: a possible emulation clue is not automatically a structural
    rejection, but a missing Emulation ledger or a hard measured failure is.
    """
    result = entry.get("result") if isinstance(entry.get("result"), Mapping) else {}
    ctx = entry.get("market_context") if isinstance(entry.get("market_context"), Mapping) else {}
    market = result.get("market_path_evidence") if isinstance(result.get("market_path_evidence"), Mapping) else {}
    if ctx.get("status") != "EVIDENCE_VERIFIED" or market.get("status") != "EVIDENCE_VERIFIED":
        return False, ["AUTHENTICATED_MARKET_PATH_NOT_VERIFIED"]
    if not isinstance(entry.get("candidate_id"), str) or not entry.get("candidate_id"):
        return False, ["CANDIDATE_ID_MISSING"]
    if not _is_sha256(ctx.get("candidate_identity_sha256")):
        return False, ["CANDIDATE_IDENTITY_DIGEST_MISSING_OR_INVALID"]
    required_bindings = ("instrument", "exchange", "timeframe", "immutable_cutoff",
                         "normalized_bars_sha256", "pivot_ledger_sha256",
                         "ch9_source_contract_sha256", "candidate_identity_sha256",
                         "evidence_sha256", "ch7_proof_tree_sha256")
    mismatched = [key for key in required_bindings if not ctx.get(key) or market.get(key) != ctx.get(key)]
    if mismatched:
        return False, ["CH12_MARKET_PATH_RESULT_BINDING_MISMATCH:" + ",".join(mismatched)]
    reasons: list[str] = []
    mandatory_sections = ("completion", "channeling", "advanced_fibonacci", "complex_correction", "missing_waves")
    for section_name in mandatory_sections:
        section = result.get(section_name)
        rules = section.get("rules") if isinstance(section, Mapping) else None
        if not isinstance(rules, list) or not rules:
            reasons.append(f"{section_name.upper()}_RULE_LEDGER_MISSING")
            continue
        for row in rules:
            if not isinstance(row, Mapping):
                reasons.append(f"{section_name.upper()}_RULE_ROW_MALFORMED")
                continue
            state = _norm(row.get("result"))
            sev = _norm(row.get("severity"))
            if state in {"FAIL", "UNTESTABLE", "PENDING", "NOT_OBSERVED", "WARNING", "UNRESOLVED", "POSSIBLE", "WEAK"}:
                reasons.append(f"{section_name.upper()}:{row.get('rule_id')}:{state}")
            if state == "FAIL" and sev in {"HARD", "MAJOR"}:
                reasons.append(f"{section_name.upper()}_MATERIAL_RULE_FAILURE:{row.get('rule_id')}")
    emulation = result.get("emulation")
    emu_rules = emulation.get("rules") if isinstance(emulation, Mapping) else None
    if not isinstance(emu_rules, list) or not emu_rules:
        reasons.append("EMULATION_RULE_LEDGER_MISSING")
    else:
        for row in emu_rules:
            if not isinstance(row, Mapping):
                reasons.append("EMULATION_RULE_ROW_MALFORMED")
                continue
            state = _norm(row.get("result"))
            if state in {"FAIL", "UNTESTABLE", "PENDING", "NOT_OBSERVED"}:
                reasons.append(f"EMULATION:{row.get('rule_id')}:{state}")
    return not reasons, sorted(set(reasons))


def evaluate_reverse_logic_batch(entries: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Evaluate observed interpretations grouped by identical sealed market series.

    One observed candidate is never called the only possible interpretation:
    CH9 authenticates candidate inputs but does not authenticate an exhaustive
    candidate-universe manifest. The source's temporal collapse/market-turn
    observation therefore remains unavailable from one immutable cutoff.
    """
    groups: dict[tuple[Any, ...], list[Mapping[str, Any]]] = {}
    out: dict[str, dict[str, Any]] = {}
    for entry in entries:
        ctx = entry.get("market_context") if isinstance(entry.get("market_context"), Mapping) else {}
        cid = str(entry.get("candidate_id", ""))
        out_key = str(entry.get("pool_key", cid))
        if ctx.get("status") != "EVIDENCE_VERIFIED":
            out[out_key] = _reverse_untestable(ctx, "AUTHENTICATED_CH9_CH6_CONTEXT_REQUIRED")
            continue
        key = (ctx.get("instrument"), ctx.get("exchange"), ctx.get("timeframe"),
               ctx.get("immutable_cutoff"), ctx.get("normalized_bars_sha256"))
        groups.setdefault(key, []).append(entry)

    for series_key, group in groups.items():
        group = sorted(group, key=lambda x: str(x.get("candidate_id", "")))
        series_sha = _sha({"series_key": series_key,
                           "candidates": sorted((str(x.get("candidate_id")),
                                                 (x.get("market_context") or {}).get("candidate_identity_sha256"),
                                                 (x.get("market_context") or {}).get("evidence_sha256")) for x in group)})
        admissible = []
        rejected = {}
        seen_identity = set()
        seen_candidate_ids = set()
        for entry in group:
            ok, reasons = _admissibility(entry)
            cid = str(entry.get("candidate_id", ""))
            ctx = entry.get("market_context") or {}
            identity = ctx.get("candidate_identity_sha256")
            pool_key = str(entry.get("pool_key", cid))
            if ok and identity in seen_identity:
                # Repeated identity is preserved in the caller's ingress ledger,
                # but cannot inflate Reverse Logic's distinct interpretation pool.
                rejected[pool_key] = ["DUPLICATE_CANDIDATE_IDENTITY_NOT_A_DISTINCT_INTERPRETATION"]
            elif ok and cid in seen_candidate_ids:
                rejected[pool_key] = ["DUPLICATE_CANDIDATE_ID_NOT_A_DISTINCT_INTERPRETATION"]
            elif ok:
                admissible.append(entry)
                seen_identity.add(identity)
                seen_candidate_ids.add(cid)
            else:
                rejected[pool_key] = reasons
        observed_centers: dict[str, list[dict[str, Any]]] = {}
        for entry in group:
            ctx = entry.get("market_context") or {}
            observed_centers[str(entry.get("pool_key", entry.get("candidate_id", "")))] = _position_paths(ctx)
        centers = {str(entry.get("pool_key", entry.get("candidate_id", ""))):
                   observed_centers.get(str(entry.get("pool_key", entry.get("candidate_id", ""))), [])
                   for entry in admissible}
        center_keys = sorted(key for key, paths in centers.items() if paths)
        admissible_keys = sorted(str(x.get("pool_key", x.get("candidate_id", ""))) for x in admissible)
        admissible_key_set = set(admissible_keys)
        center_ids = sorted(str(next((x.get("candidate_id") for x in admissible if str(x.get("pool_key", x.get("candidate_id", ""))) == key), key)) for key in center_keys)
        admissible_ids = sorted(str(x.get("candidate_id", "")) for x in admissible)
        if len(admissible) == 0:
            status = "UNTESTABLE"
            retained = []
            eliminated = []
            center_filter_applied = False
        elif len(admissible) == 1:
            # Reverse Logic is explicitly triggered only when MORE THAN ONE
            # perfectly acceptable interpretation exists on the same series.
            # A singleton submitted pool cannot be center-filtered or called unique.
            status = "SINGLE_ACCEPTABLE_INTERPRETATION_REVERSE_LOGIC_NOT_TRIGGERED"
            retained = list(admissible_ids)
            eliminated = []
            center_filter_applied = False
        else:
            if len(center_keys) > 1:
                center_filter_applied = True
                retained = center_ids
                eliminated = sorted(set(admissible_ids) - set(center_ids))
                status = "MIDDLE_OF_PATTERN_RISK"
            elif len(center_keys) == 1:
                center_filter_applied = True
                retained = center_ids
                eliminated = sorted(set(admissible_ids) - set(center_ids))
                status = "CENTER_FILTERED_SINGLE_REMAINS_NO_TURN_CLAIM"
            else:
                # If no submitted interpretation expresses one of the three
                # source-defined center positions, do not eliminate every
                # otherwise-admissible candidate by an empty intersection.
                center_filter_applied = False
                retained = list(admissible_ids)
                eliminated = []
                status = "NO_CENTER_POSITION_IN_SUBMITTED_POOL"

        if len(admissible) > 1:
            entry_guidance = "WAIT_FOR_ACCEPTABLE_INTERPRETATIONS_TO_NARROW_BEFORE_NEW_ENTRY; SUBMITTED_POOL_IS_NOT_PROVEN_EXHAUSTIVE"
        elif len(admissible) == 1:
            entry_guidance = "NO_ENTRY_CLEARANCE_FROM_SINGLE_OBSERVED_INTERPRETATION; CANDIDATE_UNIVERSE_COMPLETENESS_UNAUTHENTICATED"
        else:
            entry_guidance = "UNTESTABLE_NO_SOURCE_ADMISSIBLE_INTERPRETATION_IN_SUBMITTED_POOL"

        common = {
            "status": status,
            "market_series_key_sha256": _sha(series_key),
            "interpretation_pool_sha256": series_sha,
            "observation_cutoff": series_key[3],
            "timeframe": series_key[2],
            "normalized_bars_sha256": series_key[4],
            "observed_candidate_count": len(group),
            "source_admissible_candidate_count": len(admissible),
            "reverse_logic_triggered_by_more_than_one_acceptable_interpretation": len(admissible) > 1,
            "center_filter_applied": center_filter_applied,
            "duplicate_identity_rejection_count": sum(1 for reason in rejected.values() if "DUPLICATE_CANDIDATE_IDENTITY_NOT_A_DISTINCT_INTERPRETATION" in reason),
            "duplicate_candidate_id_rejection_count": sum(1 for reason in rejected.values() if "DUPLICATE_CANDIDATE_ID_NOT_A_DISTINCT_INTERPRETATION" in reason),
            "source_admissible_candidate_ids": admissible_ids,
            "center_candidate_ids": center_ids,
            "center_position_paths": centers,
            "observed_center_position_paths_in_all_submitted_candidates": observed_centers,
            "retained_candidate_ids_after_center_filter": retained,
            "eliminated_noncenter_candidate_ids": eliminated,
            "ineligible_candidate_reasons": rejected,
            "candidate_universe_completeness": "NOT_AUTHENTICATED_BY_CH9_CONTRACT",
            "single_interpretation_claim_permitted": False,
            "collapse_observation": "NOT_OBSERVABLE_FROM_SINGLE_IMMUTABLE_CUTOFF",
            "turn_confirmation_permitted": False,
            "new_entry_guidance": entry_guidance,
            "existing_profitable_position_guidance": "DO_NOT_EXIT_SOLELY_BECAUSE_ACCEPTABLE_INTERPRETATION_COUNT_INCREASES; POSITION_STATE_AND_PROFITABILITY_NOT_SUPPLIED",
            "source_center_positions": ["WAVE_B_OF_WAVE_B", "WAVE_3_OF_WAVE_3", "WAVE_X_OF_NONSTANDARD_COMPLEX_CORRECTION"],
            "measurement_authority": AUTHORITY,
            "final_lock_permitted": False,
            "certification_authority": "NONE",
            "structural_mutation_allowed": False,
        }
        for entry in group:
            cid = str(entry.get("candidate_id", ""))
            out_key = str(entry.get("pool_key", cid))
            identity_sha = (entry.get("market_context") or {}).get("candidate_identity_sha256")
            admissible_entry = out_key in admissible_key_set
            result = dict(common)
            result["candidate_id"] = cid
            result["candidate_identity_sha256"] = identity_sha
            result["candidate_admissible"] = admissible_entry
            result["candidate_center_paths"] = observed_centers.get(out_key, [])
            result["candidate_is_admissible"] = admissible_entry
            result["candidate_eliminated_by_center_filter"] = center_filter_applied and cid in eliminated and admissible_entry
            result["candidate_ineligible_reasons"] = rejected.get(out_key, [])
            result["reverse_logic_evidence_sha256"] = _sha({k: v for k, v in result.items() if k != "reverse_logic_evidence_sha256"})
            rows = [
                _rule("RLOG-INTERPRETATION-POOL", "OBSERVED_MULTIPLE" if len(admissible) > 1 else "OBSERVED_SINGLE" if len(admissible) == 1 else "UNTESTABLE",
                      {"authenticated_market_evidence_sha256": (entry.get("market_context") or {}).get("evidence_sha256"),
                       "measurement_authority": AUTHORITY, "interpretation_pool_sha256": series_sha,
                       "source_admissible_candidate_ids": admissible_ids, "observed_candidate_count": len(group),
                       "source_admissible_candidate_count": len(admissible), "candidate_universe_completeness": "NOT_AUTHENTICATED_BY_CH9_CONTRACT",
                       "reverse_logic_triggered_by_more_than_one_acceptable_interpretation": len(admissible) > 1,
                       "center_filter_applied": center_filter_applied,
                       "reverse_logic_evidence_sha256": result["reverse_logic_evidence_sha256"],
                       "source_contract_sha256": (entry.get("market_context") or {}).get("ch9_source_contract_sha256"),
                       "normalized_bars_sha256": (entry.get("market_context") or {}).get("normalized_bars_sha256"),
                       "pivot_ledger_sha256": (entry.get("market_context") or {}).get("pivot_ledger_sha256"),
                       "ch7_proof_tree_sha256": (entry.get("market_context") or {}).get("ch7_proof_tree_sha256")}),
                _rule("RLOG-CENTER-POSITION", "CENTER_POSITION_SUPPORTED" if centers.get(cid) else "CENTER_POSITION_NOT_OBSERVED" if cid in admissible_ids else "UNTESTABLE",
                      {"authenticated_market_evidence_sha256": (entry.get("market_context") or {}).get("evidence_sha256"),
                       "measurement_authority": AUTHORITY, "reverse_logic_evidence_sha256": result["reverse_logic_evidence_sha256"],
                       "candidate_center_paths": centers.get(out_key, []), "source_center_positions": common["source_center_positions"],
                       "source_contract_sha256": (entry.get("market_context") or {}).get("ch9_source_contract_sha256"),
                       "normalized_bars_sha256": (entry.get("market_context") or {}).get("normalized_bars_sha256"),
                       "pivot_ledger_sha256": (entry.get("market_context") or {}).get("pivot_ledger_sha256"),
                       "ch7_proof_tree_sha256": (entry.get("market_context") or {}).get("ch7_proof_tree_sha256")}),
                _rule("RLOG-ALTERNATE-ELIMINATION", "ALTERNATES_ELIMINATED" if cid in eliminated else "NO_ALTERNATE_ELIMINATION" if admissible_entry else "UNTESTABLE",
                      {"authenticated_market_evidence_sha256": (entry.get("market_context") or {}).get("evidence_sha256"),
                       "measurement_authority": AUTHORITY, "reverse_logic_evidence_sha256": result["reverse_logic_evidence_sha256"],
                       "retained_candidate_ids": retained, "eliminated_noncenter_candidate_ids": eliminated,
                       "pool_status": status,
                       "reverse_logic_triggered_by_more_than_one_acceptable_interpretation": len(admissible) > 1,
                       "center_filter_applied": center_filter_applied,
                       "source_contract_sha256": (entry.get("market_context") or {}).get("ch9_source_contract_sha256"),
                       "normalized_bars_sha256": (entry.get("market_context") or {}).get("normalized_bars_sha256"),
                       "pivot_ledger_sha256": (entry.get("market_context") or {}).get("pivot_ledger_sha256"),
                       "ch7_proof_tree_sha256": (entry.get("market_context") or {}).get("ch7_proof_tree_sha256")}),
            ]
            result["rules"] = rows
            out[out_key] = result
    return out


def _reverse_untestable(ctx: Mapping[str, Any], reason: str) -> dict[str, Any]:
    base = _evidence_base(ctx) if isinstance(ctx, Mapping) else {}
    evidence_sha = _sha({"reason": reason, "evidence": base})
    verified = bool(base.get("authenticated_market_evidence_sha256") and
                    base.get("source_contract_sha256") and base.get("normalized_bars_sha256") and
                    base.get("pivot_ledger_sha256") and base.get("ch7_proof_tree_sha256"))
    authority = AUTHORITY if verified else "NONE"
    out = {"status": "UNTESTABLE", "reason": reason,
           "observed_candidate_count": None, "source_admissible_candidate_count": None,
           "candidate_universe_completeness": "NOT_AUTHENTICATED_BY_CH9_CONTRACT",
           "collapse_observation": "NOT_OBSERVABLE_FROM_SINGLE_IMMUTABLE_CUTOFF",
           "single_interpretation_claim_permitted": False, "turn_confirmation_permitted": False,
           "measurement_authority": authority,
           "reverse_logic_evidence_sha256": evidence_sha,
           "final_lock_permitted": False, "certification_authority": "NONE",
           "structural_mutation_allowed": False}
    ev = dict(base)
    ev.update({"measurement_authority": authority,
          "authenticated_market_evidence_sha256": base.get("authenticated_market_evidence_sha256"),
          "reverse_logic_evidence_sha256": evidence_sha, "reason": reason})
    out["rules"] = [
        _rule("RLOG-INTERPRETATION-POOL", "UNTESTABLE", ev),
        _rule("RLOG-CENTER-POSITION", "UNTESTABLE", ev),
        _rule("RLOG-ALTERNATE-ELIMINATION", "UNTESTABLE", ev),
    ]
    return out
