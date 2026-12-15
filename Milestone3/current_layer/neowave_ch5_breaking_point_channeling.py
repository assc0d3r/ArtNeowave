"""Chapter 5 Breaking Point / Channeling: non-certifying 0-2 and 2-4 audits.

Only explicitly identified terminal-pivot alternatives are used as candidate
anchors. Complete OHLC path evidence is required for a clean/no-event reading.
The source gives no numerical near-touch tolerance; equality is exact unless a
separate upstream data-normalization step has already been applied. This module
never chooses a terminal point, changes a progress label, or certifies a wave.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Mapping, Sequence

SOURCE_PDF_SHA256 = "2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585"
ENGINE_VERSION = "CH5-BREAKING-POINT-CHANNELING-1.1-STRICT-PATH-AND-PIVOT-CONFIRMATION"
AUTHORITY = "NONCERTIFYING_CH5_BREAKING_POINT_CHANNELING_EVIDENCE"
SOURCE_LOCATORS = {
    "breaking_point_0_2": {"physical_pdf_pages": [201, 204], "printed_footer_pages": [189, 192], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5221, 5234]},
    "channeling_0_2": {"physical_pdf_pages": [201, 204], "printed_footer_pages": [189, 192], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5235, 5300]},
    "channeling_2_4": {"physical_pdf_pages": [203, 204], "printed_footer_pages": [191, 192], "chapter_page_locator": "UNVERIFIED_FROM_SCAN", "source_lines": [5301, 5310]},
    "source_pdf_sha256": SOURCE_PDF_SHA256,
}


def _num(obj: Mapping[str, Any], *keys: str) -> float | None:
    for key in keys:
        try:
            value = obj.get(key)
            if value is not None and value != "":
                n = float(value)
                if n == n and abs(n) != float("inf"):
                    return n
        except (TypeError, ValueError):
            continue
    return None


def _coordinate(obj: Mapping[str, Any]) -> tuple[float | None, str | None]:
    for key in ("bar_index", "index", "sequence", "timestamp", "time", "datetime", "x"):
        value = obj.get(key)
        if value is None or value == "":
            continue
        if isinstance(value, (int, float)):
            basis = "INDEX" if key in {"bar_index", "index", "sequence", "x"} else "NUMERIC_TIME"
            return float(value), basis
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return parsed.timestamp(), "DATETIME"
        except (TypeError, ValueError, OverflowError):
            return None, None
    return None, None


def _confirmed(obj: Mapping[str, Any]) -> bool:
    """Accept only an explicit completed confirmation state.

    `pivot_confirmed`, `is_pivot`, and `candidate_status=OBSERVED_EXTREME`
    are descriptive/caller assertions, not confirmation witnesses. A
    contradictory emerging flag vetoes an otherwise confirmed state.
    """
    state = str(obj.get("confirmation_state", "")).strip().upper()
    candidate_state = str(obj.get("candidate_status", "")).strip().upper()
    return (
        state == "CONFIRMED"
        and obj.get("is_emerging") is not True
        and obj.get("pivot_confirmed") is not False
        and candidate_state not in {"EMERGING", "EMERGING_EXTREME", "UNCONFIRMED", "REJECTED"}
    )


def _point(obj: Any) -> dict[str, Any] | None:
    if not isinstance(obj, Mapping):
        return None
    price, coord = _num(obj, "price", "value"), _coordinate(obj)
    pivot_id = obj.get("pivot_id", obj.get("id"))
    if price is None or coord[0] is None or not pivot_id:
        return None
    confirmation_state = str(obj.get("confirmation_state", "UNCONFIRMED")).strip().upper()
    return {
        "price": price, "x": coord[0], "x_basis": coord[1],
        "pivot_id": str(pivot_id), "confirmed": _confirmed(obj),
        "confirmation_state": confirmation_state,
        "confirmation_basis": "EXPLICIT_CONFIRMATION_STATE_ONLY" if _confirmed(obj) else "STRICT_CONFIRMATION_NOT_ESTABLISHED",
        "raw": deepcopy(dict(obj)),
    }


def _confirmed_anchor(row: Mapping[str, Any], side: str) -> dict[str, Any] | None:
    raw = row.get(side)
    point = _point(raw)
    return point if point is not None and point["confirmed"] else None


def _terminal_candidates(row: Mapping[str, Any], side: str = "end") -> list[dict[str, Any]]:
    """Read only expressly declared terminal candidates; never infer from `end`."""
    raw: list[Any] = []
    for key in ("terminal_point_candidates", "terminal_point_alternatives", "terminal_pivots", "candidate_terminal_pivots"):
        items = row.get(key)
        if isinstance(items, list):
            raw.extend(items)
    pivots = row.get("pivots")
    if isinstance(pivots, list):
        for item in pivots:
            if not isinstance(item, Mapping):
                continue
            role = str(item.get("role", item.get("kind", ""))).upper()
            if (item.get("terminal_candidate") is True or item.get("is_terminal_candidate") is True
                    or "TERMINAL" in role or role in {"END", "WAVE_END"}):
                raw.append(item)
    endpoint = row.get(side)
    if isinstance(endpoint, Mapping) and (endpoint.get("terminal_candidate") is True or row.get("terminal_pivot_confirmed") is True):
        raw.append(endpoint)

    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    seen_pivots: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, Mapping):
            out.append({"candidate_id": f"UNRESOLVED_{index + 1}",
                        "status": "UNKNOWN_TERMINAL_POINT_NOT_A_MAPPING", "point": None})
            continue
        pivot_ident = str(item.get("pivot_id") or item.get("id") or "")
        ident = str(item.get("candidate_id") or pivot_ident or f"UNRESOLVED_{index + 1}")
        if ident in seen or (pivot_ident and pivot_ident in seen_pivots):
            continue
        seen.add(ident)
        if pivot_ident:
            seen_pivots.add(pivot_ident)
        point = _point(item)
        if point is None:
            status = "UNKNOWN_TERMINAL_PIVOT_REQUIRES_PIVOT_ID_PRICE_AND_TIME"
        elif not point["confirmed"]:
            status = "UNCONFIRMED_TERMINAL_PIVOT_ALTERNATIVE_RETAINED"
        else:
            status = "EXPLICIT_CONFIRMED_TERMINAL_PIVOT"
        out.append({"candidate_id": ident, "status": status, "point": point,
                    "source_point": deepcopy(dict(item))})
    return out


def _path_pivots(row: Mapping[str, Any], bars: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Extract explicitly supplied path pivots; never infer pivots from OHLC.

    Accepted row-level collections are intentionally named and enumerable.
    A path bar may carry a `pivot` object or a `pivots` list. Every extracted
    point is still subject to `_point` identity/time/price validation and the
    strict CONFIRMED state above.
    """
    raw_items: list[tuple[str, Any]] = []
    for key in ("wave2_touch_pivots", "confirmed_path_pivots", "path_pivots",
                "pivots", "interior_pivots", "pivot_candidates"):
        value = row.get(key)
        if isinstance(value, list):
            raw_items.extend((key, item) for item in value)
        elif isinstance(value, Mapping):
            raw_items.append((key, value))
    for bar_index, bar in enumerate(bars):
        raw_bar = bar.get("raw", {}) if isinstance(bar, Mapping) else {}
        if not isinstance(raw_bar, Mapping):
            continue
        one = raw_bar.get("pivot")
        if isinstance(one, Mapping):
            raw_items.append((f"path_bars[{bar_index}].pivot", one))
        many = raw_bar.get("pivots")
        if isinstance(many, list):
            raw_items.extend((f"path_bars[{bar_index}].pivots", item) for item in many)

    out: list[dict[str, Any]] = []
    seen: set[tuple[str, float, float, str]] = set()
    for source, item in raw_items:
        if not isinstance(item, Mapping):
            out.append({"status": "INVALID_PATH_PIVOT_NOT_A_MAPPING", "source": source})
            continue
        point = _point(item)
        if point is None:
            out.append({"status": "INVALID_PATH_PIVOT_ID_PRICE_OR_TIME_MISSING", "source": source,
                        "raw": deepcopy(dict(item))})
            continue
        key = (point["pivot_id"], point["x"], point["price"], point["x_basis"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"status": "CONFIRMED_PATH_PIVOT" if point["confirmed"] else "UNCONFIRMED_PATH_PIVOT_HELD",
                    "source": source, "point": point})
    return out


def _bars(row: Mapping[str, Any], shared: Sequence[Mapping[str, Any]] | None = None,
          shared_complete: bool = False) -> tuple[list[dict[str, Any]], str, bool]:
    raw = None
    source = None
    for key in ("path_bars", "ohlc_bars", "ohlc", "bars"):
        if isinstance(row.get(key), list):
            raw, source = row[key], key.upper()
            break
    complete = any(row.get(k) is True for k in ("path_bars_complete", "path_evidence_complete", "path_complete"))

    if raw is None and shared:
        wave_id = row.get("id", row.get("wave_id"))
        matched = [b for b in shared if isinstance(b, Mapping) and wave_id is not None
                   and str(b.get("wave_id", b.get("segment_id"))) == str(wave_id)]
        if not matched:
            start, end = _confirmed_anchor(row, "start"), _confirmed_anchor(row, "end")
            if start and end and start["x_basis"] == end["x_basis"]:
                matched = [b for b in shared if isinstance(b, Mapping) and _coordinate(b)[0] is not None
                           and start["x"] <= _coordinate(b)[0] <= end["x"]]
        if matched:
            raw, source, complete = matched, "SHARED_OHLC_TIME_OR_WAVE_ID_FILTER", shared_complete

    if not isinstance(raw, list) or not raw:
        return [], "MISSING_PATH_BARS", False
    result: list[dict[str, Any]] = []
    basis = None
    previous_x = None
    for index, bar in enumerate(raw):
        if not isinstance(bar, Mapping):
            return [], f"INCOMPLETE_PATH_BAR_{index}", False
        coord = _coordinate(bar)
        open_price = _num(bar, "open", "o")
        low, high = _num(bar, "low", "l"), _num(bar, "high", "h")
        close_price = _num(bar, "close", "c")
        if (coord[0] is None or open_price is None or low is None or high is None or close_price is None
                or high < low or not (low <= open_price <= high) or not (low <= close_price <= high)):
            return [], f"INCOMPLETE_OR_INVALID_OHLC_PATH_BAR_{index}", False
        if basis is None:
            basis = coord[1]
        elif basis != coord[1]:
            return [], "MIXED_PATH_TIME_BASES", False
        if previous_x is not None and coord[0] <= previous_x:
            reason = "DUPLICATE_PATH_TIME_ORDER_UNKNOWN" if coord[0] == previous_x else "NONMONOTONIC_PATH_TIME_ORDER_UNKNOWN"
            return [], reason, False
        previous_x = coord[0]
        result.append({"x": coord[0], "x_basis": coord[1], "open": open_price,
                       "low": low, "high": high, "close": close_price,
                       "raw": deepcopy(dict(bar))})
    # Deliberately do not sort supplied path bars: silently repairing chronology
    # would conceal a malformed observation sequence and alter first-event logic.
    return result, source or "UNKNOWN", complete


def _line(a: Mapping[str, Any], b: Mapping[str, Any], x: float) -> float | None:
    dx = float(b["x"]) - float(a["x"])
    if dx == 0:
        return None
    return float(a["price"]) + (float(b["price"]) - float(a["price"])) * ((x - float(a["x"])) / dx)


def _direction(rows: Sequence[Mapping[str, Any]]) -> str | None:
    start, end = _confirmed_anchor(rows[0], "start"), _confirmed_anchor(rows[0], "end")
    if not start or not end or start["x_basis"] != end["x_basis"] or start["price"] == end["price"]:
        return None
    return "UP" if end["price"] > start["price"] else "DOWN"


def _event(a: Mapping[str, Any], b: Mapping[str, Any], bar: Mapping[str, Any], direction: str) -> tuple[str, float | None]:
    line_price = _line(a, b, bar["x"])
    if line_price is None:
        return "UNKNOWN", None
    # For an uptrend, the lower side of the candle tests the rising line;
    # for a downtrend, the upper side tests the falling line.
    tested = bar["low"] if direction == "UP" else bar["high"]
    gap = tested - line_price if direction == "UP" else line_price - tested
    if gap < 0:
        return "BREAK", line_price
    if gap == 0:
        return "TOUCH", line_price
    return "CLEAR", line_price


def _after(bars: Sequence[Mapping[str, Any]], x: float) -> list[dict[str, Any]]:
    return [dict(bar) for bar in bars if bar["x"] > x]


def _wave_zone(row: Mapping[str, Any], bars: Sequence[Mapping[str, Any]], complete: bool) -> tuple[list[float] | None, str]:
    for key in ("price_zone", "price_range", "range"):
        raw = row.get(key)
        if isinstance(raw, Mapping):
            low = _num(raw, "low", "min", "price_low")
            high = _num(raw, "high", "max", "price_high")
            if low is not None and high is not None and high >= low:
                return [low, high], f"EXPLICIT_{key.upper()}"
    low, high = _num(row, "price_low", "range_low"), _num(row, "price_high", "range_high")
    if low is not None and high is not None and high >= low:
        return [low, high], "EXPLICIT_PRICE_LOW_HIGH"
    if bars and complete:
        return [min(b["low"] for b in bars), max(b["high"] for b in bars)], "COMPLETE_WAVE2_OHLC_PATH_ENVELOPE"
    return None, "UNKNOWN_INCOMPLETE_OR_MISSING_WAVE2_PRICE_ZONE"


def _path_covers_wave(row: Mapping[str, Any], bars: Sequence[Mapping[str, Any]]) -> tuple[bool, str]:
    start, end = _confirmed_anchor(row, "start"), _confirmed_anchor(row, "end")
    if start is None or end is None:
        return False, "MISSING_CONFIRMED_WAVE_START_OR_END_PIVOT"
    if start["x_basis"] != end["x_basis"]:
        return False, "WAVE_ENDPOINT_TIME_BASE_MISMATCH"
    if not bars:
        return False, "MISSING_PATH_BARS"
    if any(bar["x_basis"] != start["x_basis"] for bar in bars):
        return False, "PATH_AND_PIVOT_TIME_BASE_MISMATCH"
    # Boundary bars may be owned by the preceding/following wave in a
    # segmented OHLC stream. Accept the first intrawave bar after the start
    # pivot, but require the final declared endpoint to be covered.
    if bars[0]["x"] < start["x"] or bars[-1]["x"] < end["x"]:
        return False, "PATH_DOES_NOT_SPAN_DECLARED_WAVE_START_AND_END"
    return True, "PATH_SPANS_DECLARED_WAVE_ENDPOINTS"


def _line_event_rows(a: Mapping[str, Any], b: Mapping[str, Any], bars: Sequence[Mapping[str, Any]],
                     direction: str, *, after_x: float | None = None, through_x: float | None = None) -> list[dict[str, Any]]:
    events = []
    for bar in bars:
        if after_x is not None and bar["x"] <= after_x:
            continue
        if through_x is not None and bar["x"] > through_x:
            continue
        event, line_price = _event(a, b, bar, direction)
        if event in {"BREAK", "TOUCH"}:
            tested_side = "LOW" if direction == "UP" else "HIGH"
            tested_price = bar["low"] if direction == "UP" else bar["high"]
            events.append({"x": bar["x"], "x_basis": bar.get("x_basis"),
                           "event": event, "line_price": line_price,
                           "tested_extreme_side": tested_side,
                           "tested_extreme_price": tested_price,
                           "bar_low": bar["low"], "bar_high": bar["high"]})
    return events


def _confirmed_touch_pivots(
    touch_events: Sequence[Mapping[str, Any]], pivot_evidence: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Match line touches to explicit confirmed pivots on the actual tested extreme."""
    candidates: list[dict[str, Any]] = []
    holds: list[dict[str, Any]] = []
    for event in touch_events:
        matching = []
        unconfirmed = []
        for record in pivot_evidence:
            point = record.get("point") if isinstance(record, Mapping) else None
            if not isinstance(point, Mapping):
                continue
            if (point.get("x") != event.get("x") or point.get("x_basis") != event.get("x_basis")
                    or point.get("price") != event.get("tested_extreme_price")
                    or point.get("price") != event.get("line_price")):
                continue
            raw = point.get("raw", {})
            pivot_type = str(raw.get("type", raw.get("pivot_type", ""))).strip().upper() if isinstance(raw, Mapping) else ""
            expected_type = str(event.get("tested_extreme_side", "")).upper()
            if pivot_type and pivot_type not in {expected_type, "LOW" if expected_type == "LOW" else "HIGH", "L" if expected_type == "LOW" else "H"}:
                continue
            if point.get("confirmed") is True:
                matching.append(point)
            else:
                unconfirmed.append(point)
        if matching:
            for point in matching:
                candidates.append({
                    "pivot_id": point["pivot_id"], "x": point["x"], "price": point["price"],
                    "x_basis": point["x_basis"], "confirmation_state": point.get("confirmation_state"),
                    "candidate_role": "POSSIBLE_WAVE_A",
                    "reclassification_basis": "CONFIRMED_PIVOT_MATCHES_PREBREAK_0_2_LINE_TOUCH_ON_TESTED_EXTREME",
                    "source_point": deepcopy(point.get("raw", {})),
                })
        else:
            holds.append({
                "x": event.get("x"), "line_price": event.get("line_price"),
                "tested_extreme_price": event.get("tested_extreme_price"),
                "status": ("TOUCH_PIVOT_UNCONFIRMED" if unconfirmed else "TOUCH_HAS_NO_EXPLICIT_PIVOT"),
                "reclassification_permitted": False,
                "unconfirmed_pivot_ids": [p.get("pivot_id") for p in unconfirmed],
            })
    return candidates, holds


def _audit_0_2(rows: Sequence[Mapping[str, Any]], shared: Sequence[Mapping[str, Any]] | None,
               shared_complete: bool) -> dict[str, Any]:
    direction = _direction(rows)
    origin = _confirmed_anchor(rows[0], "start")
    wave1_end = _confirmed_anchor(rows[0], "end")
    alternatives = _terminal_candidates(rows[1])
    w1bars, s1, c1 = _bars(rows[0], shared, shared_complete)
    w2bars, s2, c2 = _bars(rows[1], shared, shared_complete)
    w3bars, s3, c3 = _bars(rows[2], shared, shared_complete)
    zone, zone_source = _wave_zone(rows[1], w2bars, c2)
    w2_pivot_evidence = _path_pivots(rows[1], w2bars)
    coverage = {
        "wave1": _path_covers_wave(rows[0], w1bars),
        "wave2": _path_covers_wave(rows[1], w2bars),
        "wave3": _path_covers_wave(rows[2], w3bars),
    }
    for key, path in (("wave1", w1bars), ("wave2", w2bars), ("wave3", w3bars)):
        if (coverage[key][0] and origin is not None
                and any(bar.get("x_basis") != origin["x_basis"] for bar in path)):
            coverage[key] = (False, "0_2_PATH_AND_PIVOT_TIME_BASE_MISMATCH")
    path_valid = all((c1, c2, c3)) and all(item[0] for item in coverage.values())

    if direction is None or origin is None or wave1_end is None:
        return {"status": "UNKNOWN_MISSING_CONFIRMED_WAVE1_ORIGIN_END_OR_DIRECTION",
                "terminal_point_alternatives": alternatives}
    if not alternatives:
        return {"status": "UNKNOWN_MISSING_EXPLICIT_W2_TERMINAL_PIVOT_ALTERNATIVES",
                "terminal_point_alternatives": [], "path_evidence": {"wave1": s1, "wave2": s2, "wave3": s3}}

    results = []
    revision_sequence = [str(x.get("candidate_id")) for x in alternatives]
    for revision_index, alternative in enumerate(alternatives, start=1):
        p2 = alternative.get("point")
        if p2 is None or not p2.get("confirmed"):
            results.append({**alternative, "status": alternative["status"]})
            continue
        if p2["x_basis"] != origin["x_basis"] or p2["x"] <= wave1_end["x"]:
            results.append({**alternative, "status": "UNKNOWN_NONINCREASING_OR_MIXED_BASIS_0_2_PIVOT_TIME"})
            continue
        line_a = {"x": origin["x"], "price": origin["price"]}
        line_b = {"x": p2["x"], "price": p2["price"]}
        if not path_valid:
            results.append({**alternative, "status": "UNKNOWN_COMPLETE_W1_W2_W3_PATH_AND_PIVOT_BASIS_REQUIRED",
                            "line_anchor": [line_a, line_b],
                            "path_evidence": {"wave1": {"source": s1, "complete": c1, "coverage": coverage["wave1"]},
                                              "wave2": {"source": s2, "complete": c2, "coverage": coverage["wave2"]},
                                              "wave3": {"source": s3, "complete": c3, "coverage": coverage["wave3"]}}})
            continue
        if zone is None:
            results.append({**alternative, "status": "UNKNOWN_EXPLICIT_OR_COMPLETE_WAVE2_PRICE_ZONE_REQUIRED",
                            "line_anchor": [line_a, line_b], "wave2_price_zone_source": zone_source})
            continue

        # A 0-2 line is not a real line if the completed wave-1 or wave-3 path
        # breaks it. Wave-2 is the exception and may partially break it.
        w1_events = _line_event_rows(line_a, line_b, w1bars, direction,
                                     after_x=origin["x"], through_x=wave1_end["x"])
        w1_breaks = [e for e in w1_events if e["event"] == "BREAK"]
        w2_events = _line_event_rows(line_a, line_b, w2bars, direction, after_x=p2["x"])
        w2_breaks_in_zone, w2_breaks_outside, w2_touches = [], [], []
        for event in w2_events:
            # Test the actual line-breaking extreme (LOW for an advancing UP
            # line; HIGH for a declining DOWN line). A candle's opposite-side
            # range intersecting the zone is not evidence that the break
            # occurred inside the wave-2 price zone.
            tested_extreme = event["tested_extreme_price"]
            within = zone[0] <= tested_extreme <= zone[1]
            event["tested_extreme_inside_wave2_zone"] = within
            event["bar_intersects_wave2_price_zone"] = (
                event["bar_low"] <= zone[1] and event["bar_high"] >= zone[0]
            )
            if event["event"] == "BREAK":
                (w2_breaks_in_zone if within else w2_breaks_outside).append(event)
            elif event["event"] == "TOUCH":
                w2_touches.append(event)
        w3_events = _line_event_rows(line_a, line_b, w3bars, direction, after_x=p2["x"])
        w3_breaks = [e for e in w3_events if e["event"] == "BREAK"]

        # The first actual W2 line break controls interpretation. A later
        # in-zone breach cannot erase an earlier out-of-zone breach.
        first_w2_break = next((e for e in w2_events if e["event"] == "BREAK"), None)
        first_in_zone_break = (first_w2_break if first_w2_break and
                               first_w2_break.get("tested_extreme_inside_wave2_zone") else None)
        first_outside_zone_break = (first_w2_break if first_w2_break and
                                    not first_w2_break.get("tested_extreme_inside_wave2_zone") else None)
        prior_touches = [event for event in w2_touches
                         if first_in_zone_break is not None and event["x"] < first_in_zone_break["x"]]
        confirmed_touch_pivots, touch_pivot_holds = _confirmed_touch_pivots(prior_touches, w2_pivot_evidence)
        reclassified_wave_a_touches = []
        if first_in_zone_break is not None:
            reclassified_wave_a_touches = confirmed_touch_pivots
            interpretation = ("PREVIOUS_CONFIRMED_TOUCH_PIVOT_BECOMES_POSSIBLE_WAVE_A"
                              if reclassified_wave_a_touches else
                              "W2_REOPENED_BUT_WAVE_A_RECLASSIFICATION_HELD_NO_CONFIRMED_TOUCH_PIVOT")
            status = "WAVE2_TERMINAL_POINT_NOT_CONFIRMED_BREAK_IN_W2_ZONE_REVISE_0_2"
        elif first_outside_zone_break is not None:
            status = "UNKNOWN_FIRST_0_2_BREAK_OUTSIDE_WAVE2_ZONE"
            interpretation = "UNRESOLVED_FIRST_BREAK_OUTSIDE_ZONE_LATER_EVENTS_CANNOT_REWRITE_SEQUENCE"
        elif w1_breaks and w3_breaks:
            status = "FALSE_OR_UNRESOLVED_0_2_LINE_WAVE1_AND_WAVE3_PATH_BREAKS_LINE"
            interpretation = "NOT_CONFIRMED_AS_REAL_0_2_LINE"
        elif w1_breaks:
            status = "FALSE_OR_UNRESOLVED_0_2_LINE_WAVE1_PATH_CROSSES_LINE"
            interpretation = "NOT_CONFIRMED_AS_REAL_0_2_LINE"
        elif w3_breaks:
            status = "FALSE_OR_UNRESOLVED_0_2_LINE_WAVE3_PATH_CROSSES_LINE"
            interpretation = "NOT_CONFIRMED_AS_REAL_0_2_LINE"
        elif w2_breaks_outside:
            status = "UNKNOWN_0_2_BREAK_OUTSIDE_WAVE2_ZONE_DOES_NOT_RESOLVE_WAVE2_TERMINAL"
            interpretation = "UNRESOLVED"
        elif w2_touches:
            status = "PROVISIONAL_W2_TERMINAL_CANDIDATE_TOUCH_RETEST_NO_BREAK"
            interpretation = "PROVISIONAL_TOUCH_RETEST_ONLY"
        else:
            status = "PROVISIONAL_W2_TERMINAL_CANDIDATE_NO_0_2_BREAK_OBSERVED"
            interpretation = "PROVISIONAL_ONLY"
        later_alternatives = [x["candidate_id"] for x in alternatives
                              if x.get("point") and x["point"]["x"] > p2["x"]]
        results.append({**alternative, "status": status, "terminal_role_interpretation": interpretation,
                        "line_revision_index": revision_index,
                        "line_revision_sequence": revision_sequence,
                        "revision_chain_key": "0_2_FROM_WAVE1_ORIGIN",
                        "wave2_reopened_incomplete": first_in_zone_break is not None,
                        "reclassified_wave_a_touch_candidates": reclassified_wave_a_touches,
                        "wave2_touch_pivot_evidence": w2_pivot_evidence,
                        "wave_a_reclassification_holds": touch_pivot_holds,
                        "first_w2_break": first_w2_break,
                        "first_in_zone_break": first_in_zone_break,
                        "first_outside_zone_break": first_outside_zone_break,
                        "line_anchor": [{**line_a, "pivot_id": origin["pivot_id"]},
                                        {**line_b, "pivot_id": p2["pivot_id"]}],
                        "wave2_price_zone": zone, "wave2_price_zone_source": zone_source,
                        "wave1_line_events": w1_events, "wave2_post_candidate_line_events": w2_events,
                        "wave3_line_events": w3_events,
                        "later_terminal_alternatives_to_test_as_revisions": later_alternatives,
                        "path_evidence": {"wave1": {"source": s1, "complete": c1},
                                          "wave2": {"source": s2, "complete": c2},
                                          "wave3": {"source": s3, "complete": c3}},
                        "repeated_revision_policy": "EACH_W2_ZONE_BREAK_REOPENS_WAVE2; PRIOR_TOUCH_IS_WAVE_A_CANDIDATE; EVALUATE_EACH_LATER_EXPLICIT_PIVOT_WITH_ITS_OWN_REVISED_LINE; NEVER_AUTOSELECT_LAST"})

    revision_history = [{
        "line_revision_index": item.get("line_revision_index"),
        "candidate_id": item.get("candidate_id"),
        "status": item.get("status"),
        "line_anchor": item.get("line_anchor"),
        "wave2_reopened_incomplete": item.get("wave2_reopened_incomplete", False),
        "reclassified_wave_a_touch_candidates": item.get("reclassified_wave_a_touch_candidates", []),
    } for item in results]
    return {"status": "0_2_ALTERNATIVES_EVALUATED", "direction": direction,
            "rule": "LINE_FROM_CONFIRMED_WAVE1_ORIGIN_0_TO_EACH_EXPLICIT_CONFIRMED_WAVE2_TERMINAL_PIVOT",
            "line_revision_history": revision_history,
            "all_line_revisions_retained": True,
            "revision_sequence_policy": "ORIGINAL_EXPLICIT_ALTERNATIVE_ORDER_PRESERVED; EACH_LINE_AUDITED_INDEPENDENTLY; NO_AUTOMATIC_ENDPOINT_SELECTION",
            "source_logic": "W2_ZONE_BREAK_REOPENS_WAVE2_AND_PRIOR_TOUCH_BECOMES_WAVE_A; W1_OR_W3_BREAK_INVALIDATES_REAL_0_2_LINE; W2_MAY_PARTIALLY_BREAK; REVISE_AND_RETEST",
            "terminal_point_alternatives": results, "candidate_count": len(results),
            "all_alternatives_retained": True, "wave2_price_zone": zone,
            "path_completeness": {"wave1": c1, "wave2": c2, "wave3": c3},
            "path_endpoint_coverage": {key: value[0] for key, value in coverage.items()},
            "missing_evidence_is_not_a_pass": True,
            "zone_test_policy": "TEST_ACTUAL_LINE_BREAKING_EXTREME_ONLY; OPPOSITE_CANDLE_RANGE_INTERSECTION_IS_NOT_ZONE_MEMBERSHIP",
            "wave_a_reclassification_policy": "ONLY_EXPLICIT_CONFIRMED_PATH_PIVOT_EXACTLY_MATCHING_A_PREBREAK_TOUCH_ON_THE_TESTED_EXTREME; OHLC_TOUCH_ALONE_IS_NOT_A_PIVOT"}


def _audit_2_4(rows: Sequence[Mapping[str, Any]], shared: Sequence[Mapping[str, Any]] | None,
               shared_complete: bool, w2_alternatives: Sequence[Mapping[str, Any]],
               series_name: str) -> dict[str, Any]:
    direction = _direction(rows)
    wave3_end = _confirmed_anchor(rows[2], "end")
    w3bars, s3, c3 = _bars(rows[2], shared, shared_complete)
    w4bars, s4, c4 = _bars(rows[3], shared, shared_complete)
    w5bars, s5, c5 = _bars(rows[4], shared, shared_complete)
    w4_alternatives = _terminal_candidates(rows[3])
    coverage = {
        "wave3": _path_covers_wave(rows[2], w3bars),
        "wave4": _path_covers_wave(rows[3], w4bars),
        "wave5": _path_covers_wave(rows[4], w5bars),
    }
    for key, path in (("wave3", w3bars), ("wave4", w4bars), ("wave5", w5bars)):
        if (coverage[key][0] and wave3_end is not None
                and any(bar.get("x_basis") != wave3_end["x_basis"] for bar in path)):
            coverage[key] = (False, "2_4_PATH_AND_PIVOT_TIME_BASE_MISMATCH")
    path_valid = all((c3, c4, c5)) and all(item[0] for item in coverage.values())
    if direction is None or wave3_end is None or not w2_alternatives or not w4_alternatives:
        return {"status": "UNKNOWN_MISSING_DIRECTION_W3_END_OR_EXPLICIT_W2_W4_TERMINAL_ALTERNATIVES",
                "wave2_terminal_alternatives": list(w2_alternatives),
                "wave4_terminal_alternatives": w4_alternatives,
                "path_evidence": {"wave3": s3, "wave4": s4, "wave5": s5}}

    results = []
    revision_index = 0
    for w2_alt in w2_alternatives:
        p2 = w2_alt.get("point")
        for w4_alt in w4_alternatives:
            revision_index += 1
            p4 = w4_alt.get("point")
            pair_prefix = {"line_revision_index": revision_index,
                           "revision_chain_key": f"2_4_FROM_W2:{w2_alt.get('candidate_id')}",
                           "wave2_pivot_id": w2_alt.get("candidate_id"),
                           "wave4_candidate_id": w4_alt.get("candidate_id"),
                           "wave2_terminal_status": w2_alt.get("status"),
                           "wave4_terminal_status": w4_alt.get("status")}
            if p2 is None or not p2.get("confirmed") or p4 is None or not p4.get("confirmed"):
                results.append({**pair_prefix, "status": "UNKNOWN_UNCONFIRMED_W2_OR_W4_TERMINAL_ALTERNATIVE_RETAINED"})
                continue
            if (p2["x_basis"] != p4["x_basis"] or p2["x_basis"] != wave3_end["x_basis"]
                    or p2["x"] >= wave3_end["x"] or wave3_end["x"] >= p4["x"]):
                results.append({**pair_prefix, "status": "UNKNOWN_NONINCREASING_OR_MIXED_BASIS_2_4_PIVOT_TIME"})
                continue
            line_a, line_b = {"x": p2["x"], "price": p2["price"]}, {"x": p4["x"], "price": p4["price"]}
            if not path_valid:
                results.append({**pair_prefix, "status": "UNKNOWN_COMPLETE_W3_W4_W5_PATH_AND_PIVOT_BASIS_REQUIRED",
                                "line_anchor": [line_a, line_b],
                                "path_evidence": {"wave3": {"source": s3, "complete": c3, "coverage": coverage["wave3"]},
                                                  "wave4": {"source": s4, "complete": c4, "coverage": coverage["wave4"]},
                                                  "wave5": {"source": s5, "complete": c5, "coverage": coverage["wave5"]}}})
                continue
            # The candidate 2-4 line is first fully defined at p4. Preserve
            # the source W4-then-W5 path order: sorting the two wave paths could
            # silently repair an overlap or a chronology inversion.
            after_w4 = _after(w4bars, p4["x"])
            after_w5 = _after(w5bars, p4["x"])
            if after_w4 and after_w5 and after_w4[-1]["x"] >= after_w5[0]["x"]:
                results.append({**pair_prefix,
                                "status": "UNKNOWN_CROSS_WAVE_PATH_OVERLAP_OR_ORDER_INVERSION",
                                "wave4_last_post_p4_x": after_w4[-1]["x"],
                                "wave5_first_post_p4_x": after_w5[0]["x"]})
                continue
            after_p4 = after_w4 + after_w5
            if any(after_p4[i]["x"] <= after_p4[i - 1]["x"] for i in range(1, len(after_p4))):
                results.append({**pair_prefix, "status": "UNKNOWN_CROSS_WAVE_PATH_TIME_ORDER"})
                continue
            first_event = None
            for bar in after_p4:
                event, line_price = _event(line_a, line_b, bar, direction)
                new_extreme = (bar["high"] > wave3_end["price"] if direction == "UP"
                               else bar["low"] < wave3_end["price"])
                if event in {"BREAK", "TOUCH"} and new_extreme:
                    first_event = {"status": "SAME_BAR_TRENDLINE_EVENT_AND_NEW_EXTREME_ORDER_UNKNOWN",
                                   "x": bar["x"], "event": event, "line_price": line_price,
                                   "bar_low": bar["low"], "bar_high": bar["high"]}
                    break
                if event in {"BREAK", "TOUCH"}:
                    first_event = {"status": f"{event}_BEFORE_NEW_EXTREME", "x": bar["x"],
                                   "event": event, "line_price": line_price,
                                   "bar_low": bar["low"], "bar_high": bar["high"]}
                    break
                if new_extreme:
                    first_event = {"status": "NEW_EXTREME_BEFORE_2_4_TOUCH_OR_BREAK",
                                   "x": bar["x"], "event": "NEW_EXTREME"}
                    break
            if first_event is None:
                status = "UNKNOWN_NO_POST_W4_PATH_EVENT_TO_RESOLVE_TERMINAL_POINT"
            elif first_event["status"] == "BREAK_BEFORE_NEW_EXTREME":
                status = "WAVE4_PROBABLY_STILL_FORMING_FIRST_CORRECTIVE_EXTREME_IS_WAVE_A_CANDIDATE"
            elif first_event["status"] == "TOUCH_BEFORE_NEW_EXTREME":
                status = "WAVE4_PROBABLY_STILL_FORMING_FIRST_CORRECTIVE_EXTREME_IS_WAVE_A_CANDIDATE_TRENDLINE_TOUCHED"
            elif first_event["status"] == "NEW_EXTREME_BEFORE_2_4_TOUCH_OR_BREAK":
                status = "WAVE5_PROBABLY_IN_PROGRESS_TERMINAL_POINT_CANDIDATE_ONLY"
            else:
                status = "UNKNOWN_SAME_BAR_EVENT_ORDER"
            wave4_open = status.startswith("WAVE4_PROBABLY_STILL_FORMING")
            wave_a_candidate = ({"candidate_id": w4_alt.get("candidate_id"),
                                 "pivot_id": p4.get("pivot_id"), "price": p4.get("price"),
                                 "x": p4.get("x"), "role": "POSSIBLE_WAVE_A",
                                 "status": "PROVISIONAL_FIRST_CORRECTIVE_EXTREME"}
                                if wave4_open and p4 is not None else None)
            results.append({**pair_prefix, "status": status,
                            "wave4_remains_open": wave4_open,
                            "first_corrective_extreme_as_wave_a_candidate": wave_a_candidate,
                            "line_anchor": [{**line_a, "pivot_id": p2["pivot_id"]},
                                            {**line_b, "pivot_id": p4["pivot_id"]}],
                            "first_post_wave4_event": first_event,
                            "path_evidence": {"wave3": {"source": s3, "complete": c3, "coverage": coverage["wave3"]},
                                              "wave4": {"source": s4, "complete": c4, "coverage": coverage["wave4"]},
                                              "wave5": {"source": s5, "complete": c5, "coverage": coverage["wave5"]}},
                            "terminal_point_policy": "EVERY_W2_X_W4_PIVOT_PAIR_IS_A_SEPARATE_HYPOTHESIS; NO_ALTERNATIVE_SELECTED_OR_DELETED"})

    revision_history = [{
        "line_revision_index": item.get("line_revision_index"),
        "revision_chain_key": item.get("revision_chain_key"),
        "wave2_pivot_id": item.get("wave2_pivot_id"),
        "wave4_candidate_id": item.get("wave4_candidate_id"),
        "status": item.get("status"),
        "line_anchor": item.get("line_anchor"),
        "wave4_remains_open": item.get("wave4_remains_open", False),
        "first_corrective_extreme_as_wave_a_candidate": item.get("first_corrective_extreme_as_wave_a_candidate"),
    } for item in results]
    return {"status": "2_4_ALTERNATIVE_PAIRS_EVALUATED", "direction": direction,
            "line_revision_history": revision_history,
            "all_line_revisions_retained": True,
            "revision_sequence_policy": "FULL_W2_X_W4_TERMINAL_ALTERNATIVE_CROSS_PRODUCT; ORIGINAL_EXPLICIT_INPUT_ORDER_PRESERVED; NO_CANONICAL_ENDPOINT_SELECTION",
            "rule": "LINE_FROM_EACH_EXPLICIT_CONFIRMED_WAVE2_TERMINAL_PIVOT_TO_EACH_EXPLICIT_CONFIRMED_WAVE4_TERMINAL_PIVOT",
            "source_logic": "IF_NEW_EXTREME_PRECEDES_ANY_2_4_TOUCH_OR_BREAK_WAVE5_PROBABLY_IN_PROGRESS; IF_TOUCH_OR_BREAK_PRECEDES_NEW_EXTREME_WAVE4_PROBABLY_STILL_FORMING; MULTIPLE_REVISIONS_ALLOWED",
            "wave2_terminal_alternatives": list(w2_alternatives),
            "wave4_terminal_alternatives": results, "candidate_pair_count": len(results),
            "path_completeness": {"wave3": c3, "wave4": c4, "wave5": c5},
            "path_endpoint_coverage": {key: value[0] for key, value in coverage.items()},
            "terminal_impulse_scope": ("TERMINAL_SERIES_SPECIAL_CHANNELING_CONTEXT_REMAINS_PARTIALLY_HELD"
                                        if series_name == "TERMINAL" else "TRENDING_IMPULSION_BASE_PROCEDURE"),
            "missing_evidence_is_not_a_pass": True}


def build_ch5_breaking_point_channeling_audit(
    waves: Sequence[Mapping[str, Any]], ch4_handoff: Mapping[str, Any], ch5_handoff: Mapping[str, Any], *,
    ohlc_bars: Sequence[Mapping[str, Any]] | None = None, ohlc_bars_complete: bool = False,
    line_epsilon: float = 0.0,
) -> dict[str, Any]:
    """Audit every eligible five-wave impulse candidate without selecting it.

    Wave rows require explicit `confirmation_state=CONFIRMED` for `start`/`end`
    pivots. Caller flags such as `pivot_confirmed=True`, `is_pivot=True`, or
    `candidate_status=OBSERVED_EXTREME` alone are insufficient. Wave 2 and wave
    4 must separately declare terminal-point alternatives. Complete OHLC
    `path_bars` with
    `path_bars_complete=True` are required for clean/no-event conclusions.
    A complete wave-2 path can supply its observed price-zone envelope.
    """
    base_output = {"authority": AUTHORITY, "canonical_selection": "NONE",
                   "structural_mutation_allowed": False, "progress_label_mutation_allowed": False,
                   "compaction_allowed": False, "certification_authority": "NONE"}
    if (not isinstance(waves, Sequence) or isinstance(waves, (str, bytes))
            or not isinstance(ch4_handoff, Mapping) or not isinstance(ch5_handoff, Mapping)):
        return {"status": "INVALID_INPUT", "candidates": [], **base_output}
    if not isinstance(ohlc_bars_complete, bool):
        return {"status": "INVALID_OHLC_COMPLETENESS_FLAG_MUST_BE_BOOLEAN", "candidates": [], **base_output}
    if not isinstance(line_epsilon, (int, float)) or line_epsilon != 0:
        return {"status": "UNSUPPORTED_NONZERO_LINE_EPSILON_SOURCE_SPECIFIES_NO_TOLERANCE",
                "candidates": [], **base_output}

    ch4_rows = ch4_handoff.get("candidates", [])
    ch4_by_id = {item.get("candidate_id"): item for item in ch4_rows if isinstance(item, Mapping)}
    output, trace = [], []
    for base in ch5_handoff.get("candidates", []):
        if not isinstance(base, Mapping) or base.get("structure_series_name") not in {"IMPULSION", "TERMINAL"}:
            continue
        source_candidate = ch4_by_id.get(base.get("candidate_id"), base.get("source_ch4_candidate", {}))
        if not isinstance(source_candidate, Mapping):
            trace.append({"candidate_id": base.get("candidate_id"), "status": "MISSING_CH4_SOURCE_CANDIDATE"})
            continue
        start, end = source_candidate.get("start_index"), source_candidate.get("end_index")
        if (not isinstance(start, int) or not isinstance(end, int) or start < 0
                or end >= len(waves) or end - start + 1 != 5):
            trace.append({"candidate_id": base.get("candidate_id"), "status": "INVALID_FIVE_WAVE_WINDOW"})
            continue
        rows = list(waves[start:end + 1])
        if not all(isinstance(row, Mapping) for row in rows):
            trace.append({"candidate_id": base.get("candidate_id"), "status": "INVALID_WAVE_ROWS"})
            continue
        construction = base.get("construction_audit", {})
        if not isinstance(construction, Mapping) or construction.get("status") != "ESSENTIAL_IMPULSE_RULES_PASSED_CANDIDATE_ONLY":
            channeling = {"status": "CHANNELING_NOT_RUN_ESSENTIAL_IMPULSE_GATE_NOT_PASSED_OR_UNTESTABLE"}
        else:
            audit_02 = _audit_0_2(rows, ohlc_bars, ohlc_bars_complete)
            valid_w2_alternatives = [alt for alt in audit_02.get("terminal_point_alternatives", [])
                                     if alt.get("point") is not None]
            audit_24 = _audit_2_4(rows, ohlc_bars, ohlc_bars_complete,
                                  valid_w2_alternatives, str(base.get("structure_series_name")))
            channeling = {
                "status": "CHANNELING_CANDIDATE_EVIDENCE_EMITTED",
                "breaking_point_policy": "POST_CORE_IMPULSE_RULES_ARE_CONDITIONAL_OR_SUPPLEMENTAL; ABSENCE_OR_NONMATCH_DOES_NOT_AUTOMATICALLY_RECLASSIFY_AS_CORRECTIVE",
                "channeling_0_2": audit_02, "channeling_2_4": audit_24,
                "terminal_point_alternatives_preserved": True, "candidate_labels_preserved": True,
            }
        output.append({"candidate_id": base.get("candidate_id"),
                       "structure_series_name": base.get("structure_series_name"),
                       "source_ch4_candidate": deepcopy(dict(source_candidate)),
                       "channeling_audit": channeling, "authority": AUTHORITY,
                       "candidate_labels_preserved": True})

    return {"status": "CHANNELING_AUDITS_EMITTED" if output else "NO_ELIGIBLE_IMPULSE_CANDIDATES",
            "engine_version": ENGINE_VERSION, "source_locators": deepcopy(SOURCE_LOCATORS),
            "source_pdf_sha256": SOURCE_PDF_SHA256, "candidate_count": len(output),
            "candidates": output, "trace": trace,
            "input_path_policy": "EXPLICIT_CONFIRMED_PIVOTS_AND_COMPLETE_OHLC_PATHS_FOR_NO_EVENT_CONCLUSIONS; ENDPOINTS_ALONE_NEVER_PROVE_TOUCH_OR_BREAK",
            "pivot_confirmation_policy": "ONLY_CONFIRMATION_STATE_CONFIRMED_IS_ACCEPTED; PIVOT_CONFIRMED_BOOLEAN_IS_PIVOT_AND_OBSERVED_EXTREME_ALONE_ARE_INSUFFICIENT",
            "terminal_point_policy": "ALL_W2_AND_W4_TERMINAL_ALTERNATIVES_RETAINED; NO_AUTO_REPLACEMENT_OR_CANONICAL_SELECTION",
            "unimplemented_scope": [
                "FIGURE_5_6_EXACT_VISUAL_GEOMETRY_RECONSTRUCTION",
                "SOURCE_QUALIFIER_SHORTLY_AFTER_HAS_NO_NUMERIC_TIME_THRESHOLD",
                "FULL_TERMINAL_IMPULSE_CHANNELING_EXCEPTION_MATRIX",
                "CHAPTER6_POST_CONSTRUCTIVE_2_4_BREAK_TIMING_AND_RETRACEMENT_CONFIRMATION",
                "CHAPTER12_ADVANCED_CHANNELING_AND_FALSE_BREAK_EXCEPTIONS",
                "ADVANCED_POLYWAVE_TERMINAL_POINT_AND_INTRAWAVE_REVISION_TEMPLATES",
            ], **base_output}
