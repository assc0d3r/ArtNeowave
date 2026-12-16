"""Leak-free walk-forward outcome scoring for NEOWAVE provisional target branches.

The evaluator does not infer trades or calibrated probabilities. It scores frozen
forecast objects against later OHLC bars, distinguishes target-first from
invalidation-first, and calls same-bar dual touches ambiguous when OHLC cannot
establish event ordering.
"""
from __future__ import annotations
from typing import Any, Callable, Mapping, Sequence
from copy import deepcopy
from pathlib import Path
import hashlib, json, math
import pandas as pd

ENGINE_VERSION = "NEOWAVE-WALK-FORWARD-OUTCOME-EVALUATOR-1.4-RIGHT-CENSORING"


def _ts(value: Any) -> pd.Timestamp | None:
    if value in (None, ""):
        return None
    try:
        v = pd.Timestamp(value)
        if v.tzinfo is None:
            v = v.tz_localize("Asia/Kolkata")
        return v.tz_convert("UTC")
    except Exception:
        return None


def _num(value: Any) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _future_rows(frame: Any, cutoff: pd.Timestamp) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close"])
    x = frame.copy()
    columns = {str(c).strip().lower().replace("_", "").replace(" ", ""): c for c in x.columns}
    ts_col = next((columns[k] for k in ("candleend", "timestamputc", "timestampist", "timestamp", "datetime", "date", "time") if k in columns), None)
    if ts_col is None:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close"])
    x["Timestamp"] = pd.to_datetime(x[ts_col], errors="coerce", utc=True)
    for key in ("Open", "High", "Low", "Close"):
        src = columns.get(key.lower())
        if src is None:
            return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close"])
        x[key] = pd.to_numeric(x[src], errors="coerce")
    x = x.loc[x["Timestamp"].notna() & (x["Timestamp"] > cutoff)].dropna(subset=["Open", "High", "Low", "Close"])
    x = x.sort_values("Timestamp").drop_duplicates("Timestamp", keep="last")
    return x[["Timestamp", "Open", "High", "Low", "Close"]].reset_index(drop=True)


def score_branch_outcome(*, branch: Mapping[str, Any], future_frame: Any, analysis_cutoff: Any,
                         timeframe: str | None = None) -> dict[str, Any]:
    """Score a frozen branch without lookahead and retain both invalidation views.

    Targets count only inside the originally declared ETA window. Invalidation
    assessment begins at the first bar strictly after the immutable cutoff and
    continues through ETA end. Close-confirmed invalidation is the branch default;
    intrabar excursion is reported separately as a conservative sensitivity view.
    """
    cutoff = _ts(analysis_cutoff)
    target = branch.get("target_zone") if isinstance(branch.get("target_zone"), Mapping) else None
    invalidation = branch.get("invalidation_zone") if isinstance(branch.get("invalidation_zone"), Mapping) else None
    eta = branch.get("eta") if isinstance(branch.get("eta"), Mapping) else None
    direction = str(branch.get("direction") or "").upper()
    if cutoff is None:
        return {"status": "UNSCORABLE_INVALID_CUTOFF", "outcome": None}
    if branch.get("forecast_eligibility") == "INELIGIBLE_AUDIT_ONLY" or (isinstance(branch.get("forward_reachability_audit"), Mapping) and not branch["forward_reachability_audit"].get("forecast_eligible", True)):
        return {"status": "EXCLUDED_TARGET_NOT_FORWARD_REACHABLE_AT_CUTOFF", "outcome": None,
                "forward_reachability_audit": branch.get("forward_reachability_audit")}
    if not target or not invalidation:
        return {"status": "UNSCORABLE_MISSING_TARGET_OR_INVALIDATION", "outcome": None}
    if direction not in {"UP", "DOWN"}:
        return {"status": "UNSCORABLE_DIRECTION", "outcome": None}
    if not eta or not eta.get("end"):
        return {"status": "UNSCORABLE_MISSING_ETA", "outcome": None}
    eta_start, eta_end = _ts(eta.get("start") or cutoff), _ts(eta.get("end"))
    if eta_end is None or eta_end <= cutoff:
        return {"status": "EXCLUDED_ETA_NOT_AFTER_CUTOFF", "outcome": None}
    if eta_start is None:
        eta_start = cutoff
    lo, hi = _num(target.get("low")), _num(target.get("high"))
    inv_lo, inv_hi = _num(invalidation.get("low")), _num(invalidation.get("high"))
    if None in (lo, hi, inv_lo, inv_hi) or lo > hi or inv_lo > inv_hi:
        return {"status": "UNSCORABLE_INVALID_ZONE", "outcome": None}
    all_future = _future_rows(future_frame, cutoff)
    horizon_rows = all_future.loc[all_future["Timestamp"] <= eta_end].copy()
    observed_end = all_future["Timestamp"].max() if not all_future.empty else None
    eta_window_reaches_end = observed_end is not None and observed_end >= eta_end
    if horizon_rows.empty:
        return {"status": "CENSORED_NO_FUTURE_BARS_IN_ETA_WINDOW",
                "outcome": None,
                "censored": True,
                "censor_reason": "NO_COMPLETED_FUTURE_BAR_OBSERVES_THE_DECLARED_ETA_WINDOW",
                "timeframe": timeframe,
                "analysis_cutoff": cutoff.tz_convert("Asia/Kolkata").isoformat(),
                "eta_start": eta_start.tz_convert("Asia/Kolkata").isoformat(),
                "eta_end": eta_end.tz_convert("Asia/Kolkata").isoformat(),
                "observed_through": observed_end.tz_convert("Asia/Kolkata").isoformat() if observed_end is not None else None,
                "eta_window_reaches_end": bool(eta_window_reaches_end),
                "bars_scored": 0, "target_bars_scored": 0,
                "target_first_timestamp": None,
                "invalidation_first_timestamp": None,
                "invalidation_excursion_first_timestamp": None,
                "target_accuracy_metric_eligible": False,
                "empirical_probability_created": False}
    target_rows = horizon_rows.loc[horizon_rows["Timestamp"] >= eta_start]
    early_rows = horizon_rows.loc[horizon_rows["Timestamp"] < eta_start]
    target_by_ts = {r["Timestamp"] for _, r in target_rows.iterrows()
                    if float(r["High"]) >= lo and float(r["Low"]) <= hi}
    early_target_by_ts = {r["Timestamp"] for _, r in early_rows.iterrows()
                          if float(r["High"]) >= lo and float(r["Low"]) <= hi}
    confirmed_by_ts = set()
    excursion_by_ts = set()
    for _, row in horizon_rows.iterrows():
        ts = row["Timestamp"]
        close = float(row["Close"])
        confirmed = close < inv_lo if direction == "UP" else close > inv_hi
        excursion = float(row["Low"]) < inv_lo if direction == "UP" else float(row["High"]) > inv_hi
        if confirmed:
            confirmed_by_ts.add(ts)
        if excursion:
            excursion_by_ts.add(ts)
    # Any confirmed invalidation before ETA start remains the first adverse event;
    # it cannot be erased by a later target touch during the ETA window.
    first_target = min(target_by_ts) if target_by_ts else None
    first_early_target = min(early_target_by_ts) if early_target_by_ts else None
    first_confirmed = min(confirmed_by_ts) if confirmed_by_ts else None
    first_excursion = min(excursion_by_ts) if excursion_by_ts else None

    def resolve(first_inv):
        if first_inv is None and first_target is None:
            return "NEITHER_TARGET_NOR_INVALIDATION_WITHIN_WINDOW", None, "ETA_WINDOW_EXPIRED_WITHOUT_EITHER_EVENT"
        if first_inv is None:
            return "TARGET_BEFORE_INVALIDATION", first_target, "FIRST_TARGET_OVERLAP_BAR_WITHIN_ETA"
        if first_target is None:
            return "INVALIDATION_BEFORE_TARGET", first_inv, "FIRST_INVALIDATION_EVENT_BEFORE_ANY_ETA_TARGET_TOUCH"
        if first_target == first_inv:
            return "AMBIGUOUS_SAME_BAR_BOTH_TOUCHED", first_inv, "OHLC_CANNOT_ORDER_INTRABAR_EVENTS"
        if first_inv < first_target:
            return "INVALIDATION_BEFORE_TARGET", first_inv, "FIRST_INVALIDATION_EVENT_BEFORE_ANY_ETA_TARGET_TOUCH"
        return "TARGET_BEFORE_INVALIDATION", first_target, "FIRST_TARGET_OVERLAP_BAR_WITHIN_ETA"

    close_outcome, event_ts, event_rule = resolve(first_confirmed)
    excursion_outcome, excursion_ts, excursion_rule = resolve(first_excursion)
    policy = str(branch.get("invalidation_policy") or "CLOSE_CONFIRMED").upper()

    # Report whether a target was touched earlier than the ETA window instead of
    # silently treating it as if the ETA were correct. Only in-window touches can
    # constitute TARGET_BEFORE_INVALIDATION.
    if first_early_target is not None and (first_target is None or first_early_target < first_target) and (first_confirmed is None or first_early_target < first_confirmed):
        eta_timing_state = "TARGET_REACHED_BEFORE_ETA_START"
        timing_error_minutes = (first_early_target - eta_start).total_seconds() / 60.0
        target_precision_row = early_rows.loc[early_rows["Timestamp"] == first_early_target].iloc[0]
        target_precision_price = float(target_precision_row["High"] if direction == "UP" else target_precision_row["Low"])
        target_precision_basis = "EARLY_TARGET_TOUCH_CANDLE_FAVOURABLE_EXTREME"
    elif first_target is not None and (first_confirmed is None or first_target < first_confirmed):
        eta_timing_state = "TARGET_REACHED_WITHIN_ETA"
        timing_error_minutes = 0.0
        target_precision_row = target_rows.loc[target_rows["Timestamp"] == first_target].iloc[0]
        target_precision_price = float(target_precision_row["High"] if direction == "UP" else target_precision_row["Low"])
        target_precision_basis = "FIRST_ON_TIME_TARGET_TOUCH_CANDLE_FAVOURABLE_EXTREME"
    elif first_target is not None and first_confirmed is not None and first_confirmed <= first_target:
        eta_timing_state = "TARGET_TOUCHED_ONLY_AFTER_INVALIDATION" if first_confirmed < first_target else "TARGET_AND_INVALIDATION_SAME_BAR_AMBIGUOUS"
        timing_error_minutes = None
        target_precision_row = None
        target_precision_price = None
        target_precision_basis = "EXCLUDED_TARGET_TOUCH_AFTER_OR_AMBIGUOUS_WITH_INVALIDATION"
    else:
        eta_timing_state = "TARGET_NOT_REACHED_WITHIN_ETA"
        timing_error_minutes = None
        target_precision_row = None
        target_precision_price = None
        target_precision_basis = "BEST_FAVOURABLE_EXCURSION_BEFORE_INVALIDATION_OR_ETA_END"

    # Frozen target-zone midpoint is the point reference; zone distance and point
    # error are separate because a price can enter a broad zone while missing its
    # midpoint materially. An invalidation-first path is scored only up to the
    # first close-confirmed invalidation, never using later recovery as forecast skill.
    target_midpoint = (lo + hi) / 2.0
    target_point_obj = branch.get("target_point") if isinstance(branch.get("target_point"), Mapping) else {}
    target_point_price = _num(target_point_obj.get("price"))
    target_reference_price = target_point_price if target_point_price is not None else target_midpoint
    target_reference_basis = "EMPIRICAL_Q50_POINT_TARGET" if target_point_price is not None else "TARGET_ZONE_MIDPOINT_FALLBACK"
    if target_precision_price is None:
        if first_confirmed is not None and first_confirmed < eta_start:
            precision_rows = horizon_rows.loc[horizon_rows["Timestamp"] <= first_confirmed]
        else:
            precision_rows = target_rows.copy()
            if first_confirmed is not None:
                precision_rows = precision_rows.loc[precision_rows["Timestamp"] <= first_confirmed]
        if not precision_rows.empty:
            target_precision_price = float(precision_rows["High"].max() if direction == "UP" else precision_rows["Low"].min())
            target_precision_basis = "BEST_FAVOURABLE_EXCURSION_BEFORE_INVALIDATION_OR_ETA_END"
    precision_is_ambiguous = close_outcome == "AMBIGUOUS_SAME_BAR_BOTH_TOUCHED"
    if target_precision_price is not None and target_reference_price > 0 and not precision_is_ambiguous:
        target_reference_error_pct = abs(target_precision_price - target_reference_price) / target_reference_price * 100.0
        # Paired baseline: the prior implementation used the zone midpoint as the
        # point forecast. Keep it alongside the Q50 point so the improvement is
        # measured on identical outcome bars rather than compared across runs.
        target_zone_midpoint_error_pct = abs(target_precision_price - target_midpoint) / target_midpoint * 100.0
        target_midpoint_error_pct = target_reference_error_pct  # backward-compatible field name
        if target_precision_price < lo:
            target_zone_distance_error_pct = (lo - target_precision_price) / target_midpoint * 100.0
        elif target_precision_price > hi:
            target_zone_distance_error_pct = (target_precision_price - hi) / target_midpoint * 100.0
        else:
            target_zone_distance_error_pct = 0.0
        target_accuracy_metric_eligible = True
    else:
        target_reference_error_pct = None
        target_zone_midpoint_error_pct = None
        target_midpoint_error_pct = None  # backward-compatible field name
        target_zone_distance_error_pct = None
        target_accuracy_metric_eligible = False
    selected_outcome, selected_ts, selected_rule = (excursion_outcome, excursion_ts, excursion_rule) if policy == "INTRABAR_EXCURSION" else (close_outcome, event_ts, event_rule)
    fmt = lambda x: x.tz_convert("Asia/Kolkata").isoformat() if x is not None else None
    # A no-event result is valid only when at least one completed bar exists in
    # the forecast ETA interval and the source has been observed through ETA end.
    # Otherwise the branch is right-censored and must not enter outcome or price-
    # accuracy denominators. A target/invalidation/ambiguous event already
    # observed before the data boundary remains a resolved first-event outcome.
    if selected_outcome == "NEITHER_TARGET_NOR_INVALIDATION_WITHIN_WINDOW" and first_early_target is None and (not eta_window_reaches_end or target_rows.empty):
        reason = ("NO_COMPLETED_BAR_DURING_DECLARED_ETA_WINDOW" if target_rows.empty
                  else "SOURCE_DATA_END_BEFORE_DECLARED_ETA_END")
        return {"status": "CENSORED_RIGHT", "outcome": None, "censored": True,
                "censor_reason": reason, "timeframe": timeframe,
                "branch_role": branch.get("role"), "branch_semantics": branch.get("branch_semantics"),
                "direction": direction, "analysis_cutoff": fmt(cutoff),
                "eta_start": fmt(eta_start), "eta_end": fmt(eta_end),
                "observed_through": fmt(observed_end),
                "eta_window_reaches_end": bool(eta_window_reaches_end),
                "eta_window_bar_count": int(len(target_rows)),
                "bars_scored": int(len(horizon_rows)),
                "target_bars_scored": int(len(target_rows)),
                "target_first_timestamp": fmt(first_target),
                "target_first_touch_before_eta_timestamp": fmt(first_early_target),
                "invalidation_confirmed_first_timestamp": fmt(first_confirmed),
                "invalidation_excursion_first_timestamp": fmt(first_excursion),
                "eta_timing_state": eta_timing_state,
                "partial_close_confirmed_outcome": close_outcome,
                "partial_intrabar_excursion_outcome": excursion_outcome,
                "target_accuracy_metric_eligible": False,
                "empirical_probability_created": False,
                "limitation": "RIGHT_CENSORED: no-event branch omitted from outcome and target-error metrics until its complete ETA window is observed."}
    return {"status": "SCORED", "outcome": selected_outcome, "timeframe": timeframe,
            "branch_role": branch.get("role"), "branch_semantics": branch.get("branch_semantics"),
            "direction": direction, "target_zone": dict(target), "invalidation_zone": dict(invalidation),
            "analysis_cutoff": cutoff.tz_convert("Asia/Kolkata").isoformat(),
            "eta_start": fmt(eta_start), "eta_end": fmt(eta_end),
            "observed_through": fmt(observed_end), "eta_window_reaches_end": bool(eta_window_reaches_end),
            "eta_window_bar_count": int(len(target_rows)),
            "event_timestamp": fmt(selected_ts), "event_rule": selected_rule,
            "invalidation_policy": policy,
            "target_first_timestamp": fmt(first_target),
            "target_first_touch_before_eta_timestamp": fmt(first_early_target),
            "target_touches_before_eta_count": int(len(early_target_by_ts)),
            "eta_timing_state": eta_timing_state,
            "target_eta_timing_error_minutes": timing_error_minutes,
            "invalidation_confirmed_first_timestamp": fmt(first_confirmed),
            "invalidation_excursion_first_timestamp": fmt(first_excursion),
            "target_zone_midpoint": target_midpoint,
            "target_point_price": target_point_price,
            "target_reference_price": target_reference_price,
            "target_reference_basis": target_reference_basis,
            "target_point_method": target_point_obj.get("method"),
            "target_precision_observed_favourable_price": target_precision_price,
            "target_precision_basis": target_precision_basis,
            "target_reference_error_pct": target_reference_error_pct,
            "target_point_error_pct": target_reference_error_pct,
            "target_zone_midpoint_error_pct": target_zone_midpoint_error_pct,
            "target_midpoint_error_pct": target_midpoint_error_pct,  # deprecated legacy alias; now aliases Q50 point error when present
            "target_zone_distance_error_pct": target_zone_distance_error_pct,
            "target_accuracy_metric_eligible": target_accuracy_metric_eligible,
            "target_midpoint_tolerance_0_3pct_met": bool(target_midpoint_error_pct is not None and target_midpoint_error_pct <= 0.3),
            "target_zone_tolerance_0_3pct_met": bool(target_zone_distance_error_pct is not None and target_zone_distance_error_pct <= 0.3),
            # Backward-compatible alias; its semantics are explicitly midpoint error.
            "target_tolerance_0_3pct_met": bool(target_midpoint_error_pct is not None and target_midpoint_error_pct <= 0.3),
            "close_confirmed_outcome": close_outcome,
            "intrabar_excursion_sensitivity_outcome": excursion_outcome,
            "confirmed_invalidation_event_count": len(confirmed_by_ts),
            "invalidation_excursion_event_count": len(excursion_by_ts),
            "target_touches_within_eta_count": len(target_by_ts),
            "bars_scored": int(len(horizon_rows)),
            "target_bars_scored": int(len(target_rows)),
            "first_future_bar": fmt(horizon_rows.iloc[0]["Timestamp"]),
            "last_future_bar": fmt(horizon_rows.iloc[-1]["Timestamp"]),
            "empirical_probability_created": False,
            "limitation": "Targets count only inside ETA. Close-confirmed invalidation begins immediately after cutoff. Intrabar excursion is separately scored. OHLC cannot sequence two events on one candle."}


def _wilson_interval(successes: int, trials: int, z: float = 1.96) -> dict[str, Any]:
    """Descriptive binomial interval; not a claim of independent observations."""
    n = max(0, int(trials)); k = max(0, min(int(successes), n))
    if n == 0:
        return {"low": None, "high": None, "z": z, "status": "NO_RESOLVED_EVENTS"}
    p = k / n
    den = 1.0 + z*z/n
    center = (p + z*z/(2*n)) / den
    half = z * math.sqrt((p*(1-p) + z*z/(4*n)) / n) / den
    return {"low": max(0.0, center-half), "high": min(1.0, center+half), "z": z,
            "status": "DESCRIPTIVE_WILSON_INTERVAL_SMALL_DEPENDENT_SAMPLE" if n < 30 else "DESCRIPTIVE_WILSON_INTERVAL_DEPENDENCE_UNTESTED"}


def target_accuracy_summary(rows: Sequence[Mapping[str, Any]], *, target_tolerance_pct: float = 0.3) -> dict[str, Any]:
    """Summarize forecast target deviations with an explicit, reproducible definition.

    The primary point-target metric compares the frozen empirical Q50 point (or
    legacy target-zone midpoint if no point was emitted) with a reproducible OHLC
    favourable-extreme proxy. The paired baseline compares the old zone midpoint on
    the exact same branch/bars. Same-bar dual-hit ambiguity is excluded. Zone-distance
    error measures distance outside the target-zone bounds, which is not point-target
    accuracy. These are diagnostic OHLC metrics, not tick-level fills or probabilities.
    """
    eligible = [r for r in rows if r.get("target_accuracy_metric_eligible") is True
                and isinstance(r.get("target_reference_error_pct", r.get("target_midpoint_error_pct")), (int, float))]
    midpoint = sorted(float(r.get("target_reference_error_pct", r.get("target_midpoint_error_pct"))) for r in eligible)
    zone_midpoint = sorted(float(r["target_zone_midpoint_error_pct"]) for r in eligible
                           if isinstance(r.get("target_zone_midpoint_error_pct"), (int, float)))
    zone = sorted(float(r["target_zone_distance_error_pct"]) for r in eligible
                  if isinstance(r.get("target_zone_distance_error_pct"), (int, float)))
    scored = len(rows)
    target_first = sum(1 for r in rows if r.get("outcome") == "TARGET_BEFORE_INVALIDATION")
    within_midpoint = sum(1 for v in midpoint if v <= float(target_tolerance_pct))
    zone_eligible = [r for r in rows if r.get("target_accuracy_metric_eligible") is True
                     and isinstance(r.get("target_zone_distance_error_pct"), (int, float))]
    zone_values = sorted(float(r["target_zone_distance_error_pct"]) for r in zone_eligible)
    within_zone = sum(1 for v in zone_values if v <= float(target_tolerance_pct))
    timing_counts: dict[str, int] = {}
    for row in rows:
        state = str(row.get("eta_timing_state") or "NOT_RECORDED")
        timing_counts[state] = timing_counts.get(state, 0) + 1
    eta_errors = [abs(float(r["target_eta_timing_error_minutes"])) for r in rows if isinstance(r.get("target_eta_timing_error_minutes"), (int, float))]
    def pct(values: list[float], quantile: float) -> float | None:
        if not values:
            return None
        if len(values) == 1:
            return values[0]
        pos = (len(values) - 1) * quantile
        lo_i = int(math.floor(pos)); hi_i = int(math.ceil(pos))
        if lo_i == hi_i:
            return values[lo_i]
        return values[lo_i] * (hi_i - pos) + values[hi_i] * (pos - lo_i)
    return {
        "metric_definition": "POINT-TARGET ERROR: ABS(actual_favourable_extreme - frozen target_point.price) / target_point.price * 100 when present; legacy payloads fall back to target-zone midpoint. Target-first uses first target-touch candle High for UP or Low for DOWN; failed targets use best favourable excursion before first close-confirmed invalidation or ETA end; same-bar dual-hit ambiguity excluded. OHLC cannot observe the exact first crossing price.",
        "zone_distance_definition": "PRIMARY RANGE-ERROR METRIC: distance of actual favourable extreme outside [target_low,target_high], zero if the observed favourable extreme lies inside the zone, divided by target midpoint * 100. This evaluates a zone forecast and is distinct from midpoint precision.",
        "target_tolerance_pct": float(target_tolerance_pct),
        "scored_branch_count": scored,
        "priced_branch_count": len(midpoint),
        "target_zone_distance_priced_branch_count": len(zone_values),
        "target_first_branch_count": target_first,
        "target_first_rate_all_scored": target_first / scored if scored else None,
        "eta_timing_state_counts": timing_counts,
        "on_time_target_count": timing_counts.get("TARGET_REACHED_WITHIN_ETA", 0),
        "early_target_count": timing_counts.get("TARGET_REACHED_BEFORE_ETA_START", 0),
        "target_after_invalidation_count": timing_counts.get("TARGET_TOUCHED_ONLY_AFTER_INVALIDATION", 0),
        "same_bar_ambiguous_target_timing_count": timing_counts.get("TARGET_AND_INVALIDATION_SAME_BAR_AMBIGUOUS", 0),
        "not_reached_by_eta_count": timing_counts.get("TARGET_NOT_REACHED_WITHIN_ETA", 0),
        "mean_absolute_eta_timing_error_minutes_when_numeric": (sum(eta_errors) / len(eta_errors)) if eta_errors else None,
        "mean_abs_target_point_error_pct": (sum(midpoint) / len(midpoint)) if midpoint else None,
        "median_abs_target_point_error_pct": pct(midpoint, 0.5),
        "p90_abs_target_point_error_pct": pct(midpoint, 0.9),
        "mean_abs_target_reference_error_pct": (sum(midpoint) / len(midpoint)) if midpoint else None,
        "median_abs_target_reference_error_pct": pct(midpoint, 0.5),
        "p90_abs_target_reference_error_pct": pct(midpoint, 0.9),
        "mean_abs_target_midpoint_error_pct": (sum(midpoint) / len(midpoint)) if midpoint else None,
        "median_abs_target_midpoint_error_pct": pct(midpoint, 0.5),
        "p90_abs_target_midpoint_error_pct": pct(midpoint, 0.9),  # legacy alias for target reference error
        "baseline_zone_midpoint_error_mean_pct": (sum(zone_midpoint) / len(zone_midpoint)) if zone_midpoint else None,
        "baseline_zone_midpoint_error_median_pct": pct(zone_midpoint, 0.5),
        "baseline_zone_midpoint_error_p90_pct": pct(zone_midpoint, 0.9),
        "baseline_zone_midpoint_within_tolerance_count": sum(1 for v in zone_midpoint if v <= float(target_tolerance_pct)),
        "baseline_zone_midpoint_within_tolerance_rate": (sum(1 for v in zone_midpoint if v <= float(target_tolerance_pct)) / len(zone_midpoint)) if zone_midpoint else None,
        "branches_within_tolerance_count": within_midpoint,
        "branches_within_tolerance_rate": within_midpoint / len(midpoint) if midpoint else None,
        "branches_within_midpoint_tolerance_count": within_midpoint,
        "branches_within_midpoint_tolerance_rate": within_midpoint / len(midpoint) if midpoint else None,
        "branches_within_midpoint_tolerance_pct_of_all_scored": within_midpoint / scored if scored else None,
        "branches_within_zone_tolerance_count": within_zone,
        "branches_within_zone_tolerance_rate": within_zone / len(zone_values) if zone_values else None,
        "branches_within_zone_tolerance_pct_of_all_scored": within_zone / scored if scored else None,
        "median_target_zone_distance_error_pct": pct(zone_values, 0.5),
        "p90_target_zone_distance_error_pct": pct(zone_values, 0.9),
        "calibration_status": "DESCRIPTIVE_OHLC_TARGET_ERROR_NOT_CALIBRATED; OVERLAPPING_FOLDS_AND_CORRELATED_TIMEFRAMES_NOT_INDEPENDENT",
        "intrabar_price_precision_limit": "OHLC highs/lows bound the candle but do not reveal the exact intrabar path or executable fill; first-touch-candle favourable extreme is a conservative, reproducible proxy rather than a true tick-level fill.",
    }


def outcome_frequency_summary(rows: Sequence[Mapping[str, Any]], *, group_key: str | None = None) -> dict[str, Any]:
    """Summarize target-first frequency without claiming forecast-probability calibration.

    Target-first among resolved events conditions on a target or invalidation event
    occurring in the ETA window. A separate all-scored fraction keeps no-hit and
    ambiguous rows visible. The confidence interval is diagnostic only because
    rolling folds/timeframes can overlap and are not independent Bernoulli trials.
    """
    groups: dict[str, list[Mapping[str, Any]]] = {"ALL": list(rows)}
    if group_key:
        groups = {}
        for row in rows:
            key = str(row.get(group_key) or "UNKNOWN")
            groups.setdefault(key, []).append(row)
    out = {}
    for name, items in groups.items():
        counts: dict[str, int] = {}
        for item in items:
            key = str(item.get("outcome") or "UNKNOWN")
            counts[key] = counts.get(key, 0) + 1
        target = counts.get("TARGET_BEFORE_INVALIDATION", 0)
        invalid = counts.get("INVALIDATION_BEFORE_TARGET", 0)
        resolved = target + invalid
        out[name] = {
            "scored_count": len(items),
            "outcome_counts": counts,
            "target_first_fraction_all_scored": target / len(items) if items else None,
            "target_first_frequency_among_resolved": target / resolved if resolved else None,
            "resolved_event_count": resolved,
            "target_first_wilson_95pct_interval_among_resolved": _wilson_interval(target, resolved),
            "calibration_status": "NOT_CALIBRATED_DESCRIPTIVE_OUTCOME_FREQUENCY_ONLY",
            "independence_assumption": "NOT_ESTABLISHED_OVERLAPPING_FOLDS_AND_CORRELATED_TIMEFRAMES",
        }
    return out

def _branch_records(forecast: Mapping[str, Any]):
    for rec in forecast.get("timeframes") or []:
        if not isinstance(rec, Mapping):
            continue
        tf = str(rec.get("timeframe") or "")
        branches = []
        # Prefer ranked rows once they exist, but score each semantic branch only once.
        for label in ("primary", "alternate"):
            b = rec.get(label)
            if isinstance(b, Mapping):
                branches.append((label.upper(), b))
        if not branches:
            raw = rec.get("branches") or {}
            for key, b in raw.items() if isinstance(raw, Mapping) else []:
                if isinstance(b, Mapping):
                    branches.append((str(key), b))
        seen = set()
        for role, b in branches:
            signature = (role, b.get("branch_semantics"), b.get("direction"),
                         (b.get("target_zone") or {}).get("low"), (b.get("target_zone") or {}).get("high"))
            if signature in seen:
                continue
            seen.add(signature)
            yield tf, role, b, rec


def score_frozen_forecast(*, forecast: Mapping[str, Any], frames: Mapping[str, Any], analysis_cutoff: Any) -> dict[str, Any]:
    rows = []
    excluded = []
    for tf, role, branch, rec in _branch_records(forecast):
        freshness = branch.get("global_cutoff_freshness") if isinstance(branch.get("global_cutoff_freshness"), Mapping) else {}
        if freshness and (freshness.get("source_is_stale") or not freshness.get("current_forecast_eligible")):
            excluded.append({"timeframe": tf, "role": role, "status": "EXCLUDED_STALE_OR_INELIGIBLE_SOURCE"})
            continue
        scored = score_branch_outcome(branch=branch, future_frame=frames.get(tf), analysis_cutoff=analysis_cutoff, timeframe=tf)
        scored["ranked_role"] = role
        scored["source_forecast_payload_sha256"] = forecast.get("payload_sha256")
        if scored.get("status") == "SCORED":
            rows.append(scored)
        else:
            excluded.append({"timeframe": tf, "role": role, **scored})
    counts = {}
    for row in rows:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    scored_count = len(rows)
    resolved = counts.get("TARGET_BEFORE_INVALIDATION", 0) + counts.get("INVALIDATION_BEFORE_TARGET", 0)
    payload = {"engine": ENGINE_VERSION, "status": "SCORED" if rows else "NO_SCORABLE_BRANCHES",
               "analysis_cutoff": str(analysis_cutoff), "scored_branch_count": scored_count,
               "excluded_branch_count": len(excluded), "outcome_counts": counts,
               "target_accuracy_diagnostics": target_accuracy_summary(rows),
               "target_first_rate_among_resolved": (counts.get("TARGET_BEFORE_INVALIDATION",0)/resolved) if resolved else None,
               "note": "The resolved rate excludes neither-hit and ambiguous bars; it is a descriptive score, not a calibrated probability or trading return.",
               "rows": rows, "excluded": excluded, "no_lookahead_policy": "Forecast inputs are cutoff-filtered; scorer sees only OHLC rows strictly after that frozen cutoff.",
               "payload_sha256": None}
    payload["payload_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return payload


def run_walk_forward(*, frames: Mapping[str, Any], cutoffs: Sequence[Any],
                     forecast_builder: Callable[..., Mapping[str, Any]]) -> dict[str, Any]:
    """Generate each forecast at its frozen cutoff, then score against future OHLC."""
    folds, outcomes = [], {}
    for cutoff in cutoffs:
        forecast = forecast_builder(frames=frames, analysis_cutoff=cutoff)
        if not isinstance(forecast, Mapping):
            folds.append({"analysis_cutoff": str(cutoff), "status": "FORECAST_BUILDER_RETURNED_NONMAPPING"})
            continue
        # Freeze an auditable as-issued projection before outcome scoring. This is
        # copied from the forecast, not recomputed from future bars.
        snapshot_rows = []
        for rec in forecast.get("timeframes") or []:
            if not isinstance(rec, Mapping):
                continue
            current = rec.get("current_leg") if isinstance(rec.get("current_leg"), Mapping) else {}
            branches = []
            for role in ("primary", "alternate"):
                b = rec.get(role)
                if not isinstance(b, Mapping):
                    continue
                branches.append({"role": role.upper(), "branch_semantics": b.get("branch_semantics"),
                    "direction": b.get("direction"), "target_zone": deepcopy(dict(b.get("target_zone") or {})) if isinstance(b.get("target_zone"), Mapping) else None,
                    "target_point": deepcopy(dict(b.get("target_point") or {})) if isinstance(b.get("target_point"), Mapping) else None,
                    "invalidation_zone": deepcopy(dict(b.get("invalidation_zone") or {})) if isinstance(b.get("invalidation_zone"), Mapping) else None,
                    "eta": deepcopy(dict(b.get("eta") or {})) if isinstance(b.get("eta"), Mapping) else None,
                    "forecast_eligibility": b.get("forecast_eligibility"),
                    "forward_reachability_audit": deepcopy(dict(b.get("forward_reachability_audit") or {})) if isinstance(b.get("forward_reachability_audit"), Mapping) else None,
                    "global_cutoff_freshness": deepcopy(dict(b.get("global_cutoff_freshness") or {})) if isinstance(b.get("global_cutoff_freshness"), Mapping) else None})
            snapshot_rows.append({"timeframe": rec.get("timeframe"), "record_status": rec.get("status"),
                "timeframe_as_of": rec.get("timeframe_as_of"), "current_leg": {
                    "direction": current.get("direction"), "degree_candidate": current.get("degree_candidate"),
                    "start": deepcopy(dict(current.get("start") or {})) if isinstance(current.get("start"), Mapping) else None,
                    "current_extreme": deepcopy(dict(current.get("current_extreme") or {})) if isinstance(current.get("current_extreme"), Mapping) else None},
                "branches": branches})
        snapshot = {"schema": "NEOWAVE_AS_ISSUED_FORECAST_SNAPSHOT_V1", "analysis_cutoff": str(cutoff),
            "forecast_engine": forecast.get("engine"), "forecast_status": forecast.get("status"),
            "forecast_coverage_status": forecast.get("forecast_coverage_status"),
            "source_forecast_payload_sha256": forecast.get("payload_sha256"), "timeframes": snapshot_rows}
        snapshot["snapshot_sha256"] = hashlib.sha256(json.dumps(snapshot, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
        scored = score_frozen_forecast(forecast=forecast, frames=frames, analysis_cutoff=cutoff)
        fold = {"analysis_cutoff": str(cutoff), "forecast_status": forecast.get("status"),
                "forecast_payload_sha256": forecast.get("payload_sha256"),
                "as_issued_forecast_snapshot": snapshot,
                "as_issued_snapshot_sha256": snapshot["snapshot_sha256"],
                "scored_branch_count": scored.get("scored_branch_count", 0),
                "outcome_counts": scored.get("outcome_counts", {}), "scored": scored}
        folds.append(fold)
        for key, n in (scored.get("outcome_counts") or {}).items():
            outcomes[key] = outcomes.get(key, 0) + int(n)
    all_scored_rows = [row for fold in folds for row in ((fold.get("scored") or {}).get("rows") or [])]
    payload = {"engine": ENGINE_VERSION, "status": "COMPLETED" if folds else "NO_FOLDS",
               "fold_count": len(folds), "folds": folds, "aggregate_outcome_counts": outcomes,
               "target_accuracy_diagnostics": target_accuracy_summary(all_scored_rows),
               "evaluation_scope": "SHORT_HISTORY_WALK_FORWARD_DIAGNOSTIC_NOT_FINAL_MODEL_VALIDATION",
               "forecast_before_outcome": True,
               "no_lookahead_policy": "Each forecast builder receives an immutable cutoff; evaluator uses only later OHLC rows and never mutates the original forecast."}
    payload["payload_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()
    return payload
