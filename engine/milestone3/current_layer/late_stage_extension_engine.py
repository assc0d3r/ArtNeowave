from __future__ import annotations

"""Late-stage extension / exhaustion screen for NEOWAVE supporting intelligence.

This engine is deliberately non-structural.  It consumes canonical OHLCV frames and
already-governed structural context, but it cannot create, relabel, invalidate or
certify a NEOWAVE structure.  It produces an availability-aware 0-100 screening
score plus a two-stage MACD/PSAR state machine.

Weights (100 total):
    MACD deterioration        20
    PSAR trend state           15
    RSI bearish divergence     10
    200D moving-average ext    15
    VWAP / price acceptance    10
    Volume-price stress        15
    NEOWAVE context             15

Score bands are screening states, not probabilities or trade recommendations.
"""

from dataclasses import dataclass
from typing import Any, Mapping, Optional
import math

import numpy as np
import pandas as pd

ENGINE_VERSION = "LSE-1.1-LATE-STAGE-EXTENSION-SCREEN"
STRUCTURAL_MUTATION_ALLOWED = False

WEIGHTS = {
    "macd": 20,
    "psar": 15,
    "rsi_divergence": 10,
    "ma_extension": 15,
    "vwap": 10,
    "volume_price": 15,
    "neowave_context": 15,
}

STATE_BANDS = {
    "NORMAL_EXTENSION": (0, 34),
    "EXHAUSTION_WATCH": (35, 54),
    "HIGH_EXHAUSTION": (55, 69),
    "TACTICAL_REVERSAL_RISK": (70, 84),
    "MULTI_FACTOR_FAILURE_RISK": (85, 100),
}


def _num(v: Any) -> Optional[float]:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _finite_series(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)


def canonical_ohlcv(df: Optional[pd.DataFrame]) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
    x = df.copy()
    aliases = {
        "timestamp": "Timestamp", "datetime": "Timestamp", "date": "Timestamp", "tradedate": "Timestamp",
        "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume",
        "traded_volume": "Volume", "tradedvolume": "Volume",
    }
    ren = {}
    for c in x.columns:
        key = str(c).strip().lower().replace("_", "").replace(" ", "")
        for a, target in aliases.items():
            if key == a.replace("_", "").replace(" ", ""):
                ren[c] = target
                break
    x = x.rename(columns=ren)
    if "Timestamp" not in x.columns:
        x["Timestamp"] = pd.RangeIndex(len(x))
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        if c not in x.columns:
            x[c] = np.nan
        x[c] = _finite_series(x[c])
    x = x.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    x["Timestamp"] = pd.to_datetime(x["Timestamp"], errors="coerce")
    x = x.sort_values("Timestamp").drop_duplicates(subset=["Timestamp"], keep="last").reset_index(drop=True)
    return x


def atr_wilder(df: pd.DataFrame, period: int = 14) -> pd.Series:
    pc = df["Close"].shift(1)
    tr = pd.concat(
        [(df["High"] - df["Low"]), (df["High"] - pc).abs(), (df["Low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def rsi_wilder(close: pd.Series, period: int = 14) -> pd.Series:
    d = close.diff()
    gain = d.clip(lower=0)
    loss = (-d).clip(lower=0)
    ag = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    al = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    rs = ag / al.replace(0, np.nan)
    out = 100.0 - 100.0 / (1.0 + rs)
    return out.where(al.ne(0), 100.0)


def macd_series(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    ef = close.ewm(span=fast, adjust=False).mean()
    es = close.ewm(span=slow, adjust=False).mean()
    line = ef - es
    sig = line.ewm(span=signal, adjust=False).mean()
    hist = line - sig
    return line, sig, hist


def psar(df: pd.DataFrame, step: float = 0.02, max_step: float = 0.20) -> pd.Series:
    """Standard Wilder-style Parabolic SAR implementation.

    The implementation is deterministic and dependency-free.  The first valid SAR is
    seeded from the initial bar's extreme and the trend direction is inferred from the
    first two closes.
    """
    x = canonical_ohlcv(df)
    if x.empty:
        return pd.Series(dtype="float64")
    n = len(x)
    out = np.full(n, np.nan, dtype=float)
    if n == 1:
        out[0] = float(x.iloc[0]["Low"])
        return pd.Series(out, index=x.index)

    high = x["High"].to_numpy(float)
    low = x["Low"].to_numpy(float)
    close = x["Close"].to_numpy(float)

    bull = close[1] >= close[0]
    sar = low[0] if bull else high[0]
    ep = high[0] if bull else low[0]
    af = step
    out[0] = sar

    for i in range(1, n):
        sar = sar + af * (ep - sar)
        if bull:
            prev1_low = low[i - 1]
            prev2_low = low[i - 2] if i >= 2 else prev1_low
            sar = min(sar, prev1_low, prev2_low)
            if low[i] < sar:
                bull = False
                sar = ep
                ep = low[i]
                af = step
            else:
                if high[i] > ep:
                    ep = high[i]
                    af = min(max_step, af + step)
        else:
            prev1_high = high[i - 1]
            prev2_high = high[i - 2] if i >= 2 else prev1_high
            sar = max(sar, prev1_high, prev2_high)
            if high[i] > sar:
                bull = True
                sar = ep
                ep = high[i]
                af = step
            else:
                if low[i] < ep:
                    ep = low[i]
                    af = min(max_step, af + step)
        out[i] = sar
    return pd.Series(out, index=x.index)


def _score_band(score: float) -> str:
    score = max(0.0, min(100.0, score))
    for state, (lo, hi) in STATE_BANDS.items():
        if lo <= score <= hi:
            return state
    return "MULTI_FACTOR_FAILURE_RISK"


def _linear_slope(values: pd.Series) -> Optional[float]:
    s = _finite_series(values).dropna()
    if len(s) < 3:
        return None
    x = np.arange(len(s), dtype=float)
    return float(np.polyfit(x, s.to_numpy(), 1)[0])


def _pivot_highs(series: pd.Series, window: int = 3) -> list[int]:
    s = _finite_series(series).to_numpy(float)
    out: list[int] = []
    if len(s) < 2 * window + 1:
        return out
    for i in range(window, len(s) - window):
        left = s[i - window:i]
        right = s[i + 1:i + window + 1]
        if np.isfinite(s[i]) and np.nanmax(left) < s[i] and np.nanmax(right) <= s[i]:
            out.append(i)
    return out


def _macd_score(df: pd.DataFrame) -> dict[str, Any]:
    x = canonical_ohlcv(df)
    required = 35
    if len(x) < required:
        return {"score": 0.0, "max_available": WEIGHTS["macd"], "available": False,
                "status": "INSUFFICIENT_HISTORY", "reason": f"MACD requires at least {required} bars."}
    line, sig, hist = macd_series(x["Close"])
    vals = {"line": _num(line.iloc[-1]), "signal": _num(sig.iloc[-1]), "histogram": _num(hist.iloc[-1])}
    if any(v is None for v in vals.values()):
        return {"score": 0.0, "max_available": WEIGHTS["macd"], "available": False,
                "status": "DEPENDENCY_MISSING", "reason": "MACD operands unavailable."}

    score = 0.0
    histogram_contraction = False
    if len(hist.dropna()) >= 3:
        h3 = float(hist.iloc[-3]); h2 = float(hist.iloc[-2]); h1 = float(hist.iloc[-1])
        c1 = float(x["Close"].iloc[-1]); c2 = float(x["Close"].iloc[-2])
        histogram_contraction = bool(h1 < h2 < h3 and c1 >= c2)
        if histogram_contraction:
            score += 8.0

    macd_slope_5 = _linear_slope(line.tail(5))
    if macd_slope_5 is not None and macd_slope_5 < 0:
        score += 5.0

    bearish_cross_recent = False
    if histogram_contraction:
        start = max(1, len(line) - 3)
        for i in range(start, len(line)):
            p_line, p_sig = _num(line.iloc[i - 1]), _num(sig.iloc[i - 1])
            c_line, c_sig = _num(line.iloc[i]), _num(sig.iloc[i])
            if None not in (p_line, p_sig, c_line, c_sig) and p_line >= p_sig and c_line < c_sig:
                bearish_cross_recent = True
        if bearish_cross_recent:
            score += 4.0

    zero_line_penalty = bool(float(line.iloc[-1]) < 0)
    if zero_line_penalty:
        score += 3.0

    return {
        "score": min(score, WEIGHTS["macd"]), "max_available": WEIGHTS["macd"], "available": True, "status": "COMPUTED_VALID",
        "macd": vals, "histogram_contraction_3bar": histogram_contraction,
        "macd_slope_5": macd_slope_5, "bearish_cross_recent": bearish_cross_recent,
        "zero_line_below": zero_line_penalty,
    }

def _psar_flip(close: pd.Series, sar: pd.Series) -> bool:
    if len(close) < 2 or len(sar) < 2:
        return False
    p_close, p_sar = _num(close.iloc[-2]), _num(sar.iloc[-2])
    c_close, c_sar = _num(close.iloc[-1]), _num(sar.iloc[-1])
    if None in (p_close, p_sar, c_close, c_sar):
        return False
    return bool(p_close >= p_sar and c_close < c_sar)


def _psar_score(daily: pd.DataFrame, intraday3h: Optional[pd.DataFrame]) -> dict[str, Any]:
    d = canonical_ohlcv(daily)
    if len(d) < 20:
        return {"score": 0.0, "max_available": WEIGHTS["psar"], "available": False,
                "status": "INSUFFICIENT_HISTORY", "reason": "Daily PSAR requires at least 20 bars."}
    dpsar = psar(d)
    d_atr = atr_wilder(d, 14)
    d_close = _num(d["Close"].iloc[-1]); d_s = _num(dpsar.iloc[-1]); d_a = _num(d_atr.iloc[-1])
    if None in (d_close, d_s):
        return {"score": 0.0, "max_available": WEIGHTS["psar"], "available": False,
                "status": "DEPENDENCY_MISSING", "reason": "Daily PSAR operands unavailable."}

    daily_flip = _psar_flip(d["Close"], dpsar)
    daily_bearish = bool(d_close < d_s)
    score = 7.0 if daily_flip else 0.0

    distance_atr = None
    if d_a and d_a > 0:
        distance_atr = abs(d_close - d_s) / d_a
    if distance_atr is not None:
        if distance_atr >= 1.0:
            score += 3.0
        elif distance_atr >= 0.5:
            score += 2.0
        else:
            score += 1.0

    three_available = False
    three_flip = False
    three_bearish = None
    three_psar = None
    three_close = None
    if intraday3h is not None and not intraday3h.empty:
        t = canonical_ohlcv(intraday3h)
        if len(t) >= 20:
            tpsar = psar(t)
            three_close = _num(t["Close"].iloc[-1]); three_psar = _num(tpsar.iloc[-1])
            if None not in (three_close, three_psar):
                three_available = True
                three_bearish = bool(three_close < three_psar)
                three_flip = _psar_flip(t["Close"], tpsar)
                if three_flip:
                    score += 5.0

    return {
        "score": min(score, WEIGHTS["psar"]), "max_available": WEIGHTS["psar"], "available": True, "status": "COMPUTED_VALID" if three_available else "COMPUTED_WARNING",
        "daily": {"close": d_close, "psar": d_s, "bearish": daily_bearish, "flip": daily_flip, "distance_atr": distance_atr},
        "three_hour": {"available": three_available, "close": three_close, "psar": three_psar, "bearish": three_bearish, "flip": three_flip},
        "daily_psar_flip": daily_flip, "three_hour_psar_flip": three_flip,
        "daily_psar_bearish": daily_bearish, "three_hour_psar_bearish": three_bearish,
        "dual_psar_confirmation": bool(daily_flip and three_available and three_flip),
        "atr_distance_gate": bool(distance_atr is not None and distance_atr >= 0.75),
    }

def _rsi_divergence_score(df: pd.DataFrame, lookback: int = 50, pivot_strength: int = 3) -> dict[str, Any]:
    x = canonical_ohlcv(df)
    if len(x) < max(60, lookback + 2):
        return {"score": 0.0, "max_available": WEIGHTS["rsi_divergence"], "available": False,
                "status": "INSUFFICIENT_HISTORY", "reason": "RSI divergence requires sufficient 14-period RSI and 20-50 bar pivot history.",
                "lookback_bars": lookback, "pivot_strength": pivot_strength}
    rsi = rsi_wilder(x["Close"], 14)
    pivots = _pivot_highs(x["High"], window=pivot_strength)
    pivots = [i for i in pivots if np.isfinite(rsi.iloc[i]) and i >= len(x) - lookback - 1]
    if len(pivots) < 2:
        return {"score": 0.0, "max_available": WEIGHTS["rsi_divergence"], "available": False,
                "status": "DEPENDENCY_MISSING", "reason": "Insufficient confirmed price/RSI pivot highs in the configured lookback.",
                "lookback_bars": lookback, "pivot_strength": pivot_strength}

    i1, i2 = pivots[-2], pivots[-1]
    p1, p2 = float(x["High"].iloc[i1]), float(x["High"].iloc[i2])
    r1, r2 = float(rsi.iloc[i1]), float(rsi.iloc[i2])
    separation = i2 - i1
    price_higher = p2 > p1
    rsi_lower = r2 < r1
    strict = bool(price_higher and rsi_lower and 1 <= separation <= lookback)
    weak = bool(price_higher and r2 <= r1 and 1 <= separation <= lookback)
    score = 10.0 if strict else (6.0 if weak else 0.0)
    return {
        "score": score, "max_available": WEIGHTS["rsi_divergence"], "available": True, "status": "COMPUTED_VALID",
        "bearish_divergence": strict, "weak_non_confirmation": weak and not strict,
        "lookback_bars": lookback, "pivot_strength": pivot_strength, "pivot_separation": separation,
        "price_highs": [p1, p2], "rsi_highs": [r1, r2], "pivot_indices": [i1, i2],
        "latest_rsi14": _num(rsi.iloc[-1]),
    }

def _ma_extension_score(df: pd.DataFrame) -> dict[str, Any]:
    x = canonical_ohlcv(df)
    if len(x) < 200:
        return {"score": 0.0, "max_available": 15.0, "available": False,
                "status": "INSUFFICIENT_HISTORY", "reason": "200-day extension requires at least 200 daily bars."}
    c = float(x["Close"].iloc[-1]); sma200 = float(x["Close"].rolling(200).mean().iloc[-1])
    if not math.isfinite(sma200) or sma200 <= 0:
        return {"score": 0.0, "max_available": 15.0, "available": False,
                "status": "DEPENDENCY_MISSING", "reason": "SMA200 unavailable."}
    ext_pct = (c / sma200 - 1.0) * 100.0
    if ext_pct <= 20:
        score = 0.0
    elif ext_pct <= 35:
        score = 5.0
    elif ext_pct <= 50:
        score = 10.0
    else:
        score = 15.0
    return {"score": score, "max_available": 15.0, "available": True, "status": "COMPUTED_VALID",
            "close": c, "sma200": sma200, "extension_pct": ext_pct}


def _session_vwap(df: pd.DataFrame) -> Optional[dict[str, Any]]:
    x = canonical_ohlcv(df)
    if x.empty or x["Volume"].notna().sum() == 0:
        return None
    if not pd.api.types.is_datetime64_any_dtype(x["Timestamp"]):
        return None
    d = x.dropna(subset=["Volume"]).copy()
    d = d[d["Volume"] >= 0]
    if d.empty:
        return None
    session = d["Timestamp"].dt.normalize().iloc[-1]
    s = d[d["Timestamp"].dt.normalize() == session]
    if s.empty or s["Volume"].sum() <= 0:
        return None
    tp = (s["High"] + s["Low"] + s["Close"]) / 3.0
    vwap = float((tp * s["Volume"]).sum() / s["Volume"].sum())
    return {"vwap": vwap, "bars": int(len(s)), "session": str(session)}


def _vwap_score(frames: Mapping[str, pd.DataFrame]) -> dict[str, Any]:
    # Intraday preference is 1H, then 3H.  No daily approximation is substituted.
    source_tf = None
    sv = None
    for tf in ("1H", "3H"):
        f = frames.get(tf)
        if isinstance(f, pd.DataFrame) and not f.empty:
            sv = _session_vwap(f)
            if sv is not None:
                source_tf = tf
                break
    if sv is None:
        return {"score": 0.0, "max_available": 10.0, "available": False,
                "status": "SOURCE_NOT_AVAILABLE", "reason": "Intraday 1H/3H session VWAP unavailable."}

    c = canonical_ohlcv(frames[source_tf]); last = float(c["Close"].iloc[-1]); vwap = float(sv["vwap"])
    atr = atr_wilder(c, 14); atr_last = _num(atr.iloc[-1])
    below = last < vwap
    delta_pct = (last / vwap - 1.0) * 100.0 if vwap else None
    distance_atr = (vwap - last) / atr_last if atr_last and atr_last > 0 else None
    score = 0.0
    if below:
        score = 5.0
        if distance_atr is not None and distance_atr >= 1.0:
            score = 8.0
        if distance_atr is not None and distance_atr >= 1.5:
            score = 10.0
    return {"score": score, "max_available": 10.0, "available": True, "status": "COMPUTED_VALID",
            "timeframe": source_tf, "session_vwap": vwap, "close": last, "below_vwap": below,
            "distance_pct": delta_pct, "distance_atr": distance_atr, **sv}


def _volume_price_score(df: pd.DataFrame) -> dict[str, Any]:
    x = canonical_ohlcv(df)
    if len(x) < 25 or x["Volume"].notna().sum() < 20:
        return {"score": 0.0, "max_available": 15.0, "available": False,
                "status": "INSUFFICIENT_HISTORY", "reason": "Volume-price stress requires at least 20 valid daily volume observations."}
    last = x.iloc[-1]
    avg20 = float(x["Volume"].tail(20).mean())
    if not avg20 or not math.isfinite(avg20):
        return {"score": 0.0, "max_available": 15.0, "available": False,
                "status": "DEPENDENCY_MISSING", "reason": "20-day average volume unavailable."}
    down = float(last["Close"]) < float(last["Open"])
    ratio = float(last["Volume"]) / avg20 if _num(last["Volume"]) is not None else None
    if not down or ratio is None:
        score = 0.0
    elif ratio >= 2.0:
        score = 15.0
    elif ratio >= 1.5:
        score = 10.0
    elif ratio >= 1.0:
        score = 5.0
    else:
        score = 0.0

    neg = x.loc[x["Close"] < x["Open"], "Volume"].tail(20).mean()
    pos = x.loc[x["Close"] > x["Open"], "Volume"].tail(20).mean()
    down_up_ratio = float(neg / pos) if pos and math.isfinite(pos) else None
    return {"score": score, "max_available": 15.0, "available": True, "status": "COMPUTED_VALID",
            "latest_down_candle": down, "volume_ratio_20": ratio, "down_up_volume_ratio_20": down_up_ratio,
            "latest_volume": _num(last["Volume"]), "volume_avg20": avg20,
            "institutional_intent_inferred": False,
            "interpretation_boundary": "Volume-price stress only; institutional intent is not inferred from OHLCV alone.",}


def _find_any(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
    for k in keys:
        if k in mapping:
            return mapping[k]
    return None


def _neowave_context_score(daily: pd.DataFrame, structural_state: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    s = dict(structural_state or {})
    if not s:
        return {"score": 0.0, "max_available": 15.0, "available": False,
                "status": "SOURCE_NOT_AVAILABLE", "reason": "Canonical structural context unavailable."}

    identity = s.get("structural_identity") if isinstance(s.get("structural_identity"), Mapping) else {}
    wave_state = str(_find_any(s, ("current_wave_state", "wave_state")) or identity.get("wave_state") or "").upper()
    current_wave = str(_find_any(s, ("current_wave", "wave")) or identity.get("current_wave") or "").upper()
    formation = str(_find_any(s, ("pattern_family", "formation", "pattern")) or identity.get("formation") or identity.get("pattern_family") or "").upper()

    score = 0.0
    available = True
    if "IMPULSE" in formation and ("W5" in current_wave or "W5" in wave_state):
        score += 5.0

    # Governed targets only.  Do not accept a raw numeric target without an explicit state.
    targets = s.get("governed_targets") or s.get("targets") or {}
    if not isinstance(targets, Mapping):
        targets = {}
    current_price = _num(daily["Close"].iloc[-1]) if not daily.empty else None
    target_candidate = None
    target_state = None
    if isinstance(targets, Mapping):
        for key, value in targets.items():
            if isinstance(value, Mapping):
                state = str(value.get("target_state") or value.get("state") or "").upper()
                price = _num(value.get("price") or value.get("target") or value.get("numeric_zone"))
                if price is not None and state in {"TARGET_CALCULATED", "TARGET_CONDITIONAL", "TARGET_ACTIVE", "TARGET_LOCKED", "CALCULATED", "CONDITIONAL", "ACTIVE", "LOCKED"}:
                    target_candidate = price
                    target_state = state
                    break
            else:
                # Raw numeric values are intentionally ignored for governed target scoring.
                continue

    target_proximity = None
    if current_price is not None and target_candidate is not None and target_candidate > current_price:
        target_proximity = current_price / target_candidate
        if target_proximity >= 0.95:
            score += 5.0
        elif target_proximity >= 0.85:
            score += 3.0

    levels = s.get("finalized_structural_levels") or s.get("levels") or {}
    invalidation = None
    if isinstance(levels, Mapping):
        invalidation = _num(levels.get("structural_invalidation") or levels.get("invalidation"))
    if invalidation is not None and current_price is not None:
        # Nearness to a governed invalidation is contextual stress, not structural relabeling.
        if current_price > invalidation:
            gap = (current_price - invalidation) / max(current_price, 1e-9)
            if gap <= 0.05:
                score += 5.0
            elif gap <= 0.10:
                score += 2.0

    max_available = 15.0
    if not ("IMPULSE" in formation and ("W5" in current_wave or "W5" in wave_state)):
        max_available -= 5.0
    if target_candidate is None:
        max_available -= 5.0
    if invalidation is None:
        max_available -= 5.0
    max_available = max(max_available, 0.0)
    if max_available == 0:
        return {"score": 0.0, "max_available": 0.0, "available": False,
                "status": "DEPENDENCY_MISSING", "reason": "No governed NEOWAVE context fields available for this component."}
    return {
        "score": min(score, max_available), "max_available": max_available, "available": True, "status": "COMPUTED_VALID",
        "formation": formation, "current_wave": current_wave, "wave_state": wave_state,
        "governed_target": target_candidate, "governed_target_state": target_state,
        "target_proximity_ratio": target_proximity, "structural_invalidation": invalidation,
    }


def _state_machine(score: float, *, macd_warning: bool, daily_psar_flip: bool,
                   dual_psar: bool, atr_distance_gate: bool,
                   canonical_structural_break: bool, tactical_failure_breached: bool,
                   coverage_pct: float) -> dict[str, Any]:
    if coverage_pct < 70.0:
        state = "DATA_LIMITED"
    elif tactical_failure_breached and dual_psar and atr_distance_gate:
        state = "MULTI_FACTOR_FAILURE_STATE"
    elif canonical_structural_break:
        state = "STRUCTURAL_BREAK_OBSERVED"
    elif daily_psar_flip and not dual_psar:
        state = "TACTICAL_TREND_WARNING"
    elif dual_psar and atr_distance_gate and score >= 70:
        state = "TACTICAL_REVERSAL_RISK"
    elif score >= 70:
        state = "TACTICAL_REVERSAL_RISK"
    elif score >= 55:
        state = "HIGH_EXHAUSTION"
    elif score >= 35 or macd_warning:
        state = "EXHAUSTION_WATCH"
    else:
        state = "EXTENSION_INTACT"

    transition = "EXTENSION_INTACT"
    if macd_warning:
        transition = "EXHAUSTION_WATCH"
    if daily_psar_flip and not dual_psar:
        transition = "TACTICAL_TREND_WARNING"
    if dual_psar and atr_distance_gate:
        transition = "TACTICAL_REVERSAL_RISK" if not tactical_failure_breached else "MULTI_FACTOR_FAILURE_STATE"
    if tactical_failure_breached:
        transition = "STRUCTURAL_FAILURE_BOUNDARY_OBSERVED"
    if canonical_structural_break:
        transition = "CANONICAL_STRUCTURAL_BREAK_OBSERVED"
    return {
        "screen_state": state,
        "transition_state": transition,
        "macd_warning": macd_warning,
        "daily_psar_flip": daily_psar_flip,
        "psar_confirmation": dual_psar,
        "atr_distance_gate": atr_distance_gate,
        "tactical_failure_breached": tactical_failure_breached,
        "canonical_structural_break": canonical_structural_break,
        "classification_authority": "SUPPORTING_INTELLIGENCE_ONLY",
        "structural_mutation_allowed": False,
    }

def run_late_stage_extension_screen(*, frames: Mapping[str, pd.DataFrame],
                                    structural_state: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """Compute the availability-aware 100-point exhaustion screen.

    No component can promote, invalidate or relabel canonical NEOWAVE structure.
    """
    frames = dict(frames or {})
    daily = canonical_ohlcv(frames.get("1D"))
    three = frames.get("3H")

    components = {
        "macd": _macd_score(daily),
        "psar": _psar_score(daily, three),
        "rsi_divergence": _rsi_divergence_score(daily, lookback=50, pivot_strength=3),
        "ma_extension": _ma_extension_score(daily),
        "vwap": _vwap_score(frames),
        "volume_price": _volume_price_score(daily),
        "neowave_context": _neowave_context_score(daily, structural_state),
    }
    raw_score = sum(float(v.get("score", 0.0)) for v in components.values())
    available_weight = sum(float(v.get("max_available", 0.0)) for v in components.values() if v.get("available"))
    normalized = (raw_score / available_weight * 100.0) if available_weight > 0 else None
    coverage_pct = (available_weight / 100.0 * 100.0) if available_weight > 0 else 0.0

    macd_warning = bool(components["macd"].get("available") and components["macd"].get("score", 0.0) >= 8.0)
    dual_psar = bool(components["psar"].get("dual_psar_confirmation"))

    canonical_structural_break = False
    tactical_failure_breached = False
    invalidation = None
    tactical_failure_level = None
    current_price = _num(daily["Close"].iloc[-1]) if not daily.empty else None
    s = dict(structural_state or {})
    levels = s.get("finalized_structural_levels") or s.get("levels") or {}
    if isinstance(levels, Mapping):
        invalidation = _num(levels.get("structural_invalidation") or levels.get("invalidation"))
        tactical_failure_level = _num(levels.get("tactical_failure_level") or levels.get("micro_invalidation") or levels.get("micro_failure"))
    if tactical_failure_level is None:
        tactical_failure_level = _num(s.get("tactical_failure_level"))
    if current_price is not None and invalidation is not None:
        canonical_structural_break = current_price < invalidation
    if current_price is not None and tactical_failure_level is not None:
        tactical_failure_breached = current_price < tactical_failure_level

    psar_component = components["psar"]
    score_for_state = normalized if normalized is not None else 0.0
    state = _state_machine(
        score_for_state,
        macd_warning=macd_warning,
        daily_psar_flip=bool(psar_component.get("daily_psar_flip")),
        dual_psar=dual_psar,
        atr_distance_gate=bool(psar_component.get("atr_distance_gate")),
        canonical_structural_break=canonical_structural_break,
        tactical_failure_breached=tactical_failure_breached,
        coverage_pct=coverage_pct,
    )

    status = "COMPUTED_VALID" if normalized is not None else "SOURCE_NOT_AVAILABLE"
    return {
        "engine": ENGINE_VERSION,
        "status": status,
        "screen_score": round(float(score_for_state), 4) if normalized is not None else None,
        "raw_score": round(float(raw_score), 4),
        "available_weight": round(float(available_weight), 4),
        "coverage_pct": round(float(coverage_pct), 4),
        "weights": dict(WEIGHTS),
        "score_bands": {k: list(v) for k, v in STATE_BANDS.items()},
        "components": components,
        "state_machine": state,
        "market_snapshot": {"current_price": current_price, "structural_invalidation": invalidation, "tactical_failure_level": tactical_failure_level,
                            "canonical_structural_break": canonical_structural_break, "tactical_failure_breached": tactical_failure_breached},
        "policy": {
            "structural_mutation_allowed": False,
            "classification_authority": "SUPPORTING_INTELLIGENCE_ONLY",
            "generic_fibonacci_generation": False,
            "institutional_intent_inference_from_ohlcv": False,
            "macd_role": "MOMENTUM_DETERIORATION_WARNING",
            "psar_role": "TREND_STATE_CONFIRMATION",
            "two_stage_gate": "MACD_WARNING_THEN_DAILY_PSAR_THEN_DUAL_3H_PSAR_PLUS_ATR_DISTANCE",
            "rsi_divergence_lookback": "50_BARS",
            "rsi_divergence_pivot_strength": 3,
            "tactical_failure_boundary": "SUPPORTING_INTELLIGENCE_ONLY; DOES_NOT_REWRITE_CSEA_OR_SCAL",
            "structural_failure_boundary": "CANONICAL_LEVEL_LOCK_ONLY; SCG/CSEA REMAIN AUTHORITATIVE",
        },
        "provenance": {
            "source": "CANONICAL_OHLCV_FRAMES_AND_GOVERNED_STRUCTURAL_STATE",
            "calculation_version": ENGINE_VERSION,
        },
    }
