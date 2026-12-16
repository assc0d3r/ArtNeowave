"""Offline-first exchange-session calendar for candidate forecast time windows.

NSE regular equity session: 09:15–15:30 Asia/Kolkata, weekdays excluding
exchange-declared holidays. Holiday data below is the NSE 2026 equity list
published on the official exchange holiday page. For years not in the embedded
calendar, forecast ETAs fail closed unless an updated local calendar is supplied.
This module affects forecast timestamps only; it never affects OHLC admission,
wave identity, certification, or Level Lock.
"""
from __future__ import annotations
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
import json
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)
OFFICIAL_SOURCE = "https://www.nseindia.com/resources/exchange-communication-holidays"
CALENDAR_VERSION = "NSE-EQUITIES-2026-OFFICIAL-1.0"
# Trading holidays (NSE India, Equities segment, 2026). The special Sunday
# Muhurat session on 08-Nov-2026 is intentionally not modeled as a regular day.
NSE_HOLIDAYS = {
    2026: {
        "2026-01-15", "2026-01-26", "2026-03-03", "2026-03-26",
        "2026-03-31", "2026-04-03", "2026-04-14", "2026-05-01",
        "2026-05-28", "2026-06-26", "2026-09-14", "2026-10-02",
        "2026-10-20", "2026-11-10", "2026-11-24", "2026-12-25",
    }
}
CALENDAR_DIR = Path(__file__).resolve().parents[2] / "exchange_calendars"


def _localize(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt.astimezone(IST)
    except Exception:
        return None


def _holidays(exchange: str, year: int) -> tuple[set[str] | None, str]:
    name = str(exchange or "NSE").upper()
    if name not in {"NSE", "NSE_EQ", "NSE:EQUITY"}:
        return None, "UNSUPPORTED_EXCHANGE_CALENDAR"
    holidays = set(NSE_HOLIDAYS.get(year, set())) if year in NSE_HOLIDAYS else None
    local_path = CALENDAR_DIR / f"{name}.json"
    if local_path.exists():
        try:
            payload = json.loads(local_path.read_text(encoding="utf-8"))
            yr = (payload.get("years") or {}).get(str(year))
            if isinstance(yr, list):
                holidays = set(str(x)[:10] for x in yr)
        except Exception:
            # Do not silently trust a malformed override; callers degrade ETA.
            return None, "LOCAL_CALENDAR_INVALID"
    if holidays is None:
        return None, "HOLIDAY_CALENDAR_YEAR_UNAVAILABLE"
    return holidays, "OFFICIAL_HOLIDAY_CALENDAR"


def _is_regular_session_day(day: date, holidays: set[str]) -> bool:
    return day.weekday() < 5 and day.isoformat() not in holidays


def _session_closes(day: date, interval_minutes: int, holidays: set[str]) -> list[datetime]:
    if not _is_regular_session_day(day, holidays):
        return []
    if interval_minutes >= 1440:
        return [datetime.combine(day, SESSION_CLOSE, IST)]
    start = datetime.combine(day, SESSION_OPEN, IST)
    close = datetime.combine(day, SESSION_CLOSE, IST)
    out = []
    cursor = start + timedelta(minutes=interval_minutes)
    while cursor < close:
        out.append(cursor)
        cursor += timedelta(minutes=interval_minutes)
    # The exchange's final partial aggregation bar can be stamped at the cash
    # market close; include 15:30 even when 375 minutes is not a multiple of TF.
    if not out or out[-1] != close:
        out.append(close)
    return out


def _next_bar_times(anchor: datetime, timeframe: str, count: int, exchange: str = "NSE") -> tuple[list[datetime], str, dict[str, Any]]:
    tf = str(timeframe or "").upper()
    intervals = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440}
    if tf not in {*intervals, "1W", "1M"}:
        return [], "UNSUPPORTED_TIMEFRAME", {"calendar": CALENDAR_VERSION, "source": OFFICIAL_SOURCE}
    interval = intervals.get(tf, 1440)
    target_n = max(0, int(count))
    if target_n == 0:
        return [], "PASS", {"calendar": CALENDAR_VERSION, "source": OFFICIAL_SOURCE}
    cursor_day = anchor.date()
    out: list[datetime] = []
    seen_years: set[int] = set()
    for _ in range(0, 366 * 6):
        seen_years.add(cursor_day.year)
        holidays, status = _holidays(exchange, cursor_day.year)
        if holidays is None:
            return [], status, {"calendar": CALENDAR_VERSION, "source": OFFICIAL_SOURCE, "unsupported_year": cursor_day.year}
        if tf in {"1W", "1M"} and _is_regular_session_day(cursor_day, holidays):
            if tf == "1W":
                same_period = lambda day: day.isocalendar()[:2] == cursor_day.isocalendar()[:2]
                period_end = cursor_day + timedelta(days=1)
                while same_period(period_end):
                    future_holidays, _future_status = _holidays(exchange, period_end.year)
                    if future_holidays is None:
                        return [], _future_status, {"calendar": CALENDAR_VERSION, "source": OFFICIAL_SOURCE, "unsupported_year": period_end.year}
                    if _is_regular_session_day(period_end, future_holidays):
                        break
                    period_end += timedelta(days=1)
            else:
                same_period = lambda day: (day.year, day.month) == (cursor_day.year, cursor_day.month)
                period_end = cursor_day + timedelta(days=1)
                while same_period(period_end):
                    future_holidays, _future_status = _holidays(exchange, period_end.year)
                    if future_holidays is None:
                        return [], _future_status, {"calendar": CALENDAR_VERSION, "source": OFFICIAL_SOURCE, "unsupported_year": period_end.year}
                    if _is_regular_session_day(period_end, future_holidays):
                        break
                    period_end += timedelta(days=1)
            if not same_period(period_end) and datetime.combine(cursor_day, SESSION_CLOSE, IST) > anchor:
                out.append(datetime.combine(cursor_day, SESSION_CLOSE, IST))
        else:
            for close_ts in _session_closes(cursor_day, interval, holidays):
                if close_ts > anchor:
                    out.append(close_ts)
        if len(out) >= target_n:
            return out, "PASS", {
                "calendar": CALENDAR_VERSION,
                "calendar_source": OFFICIAL_SOURCE,
                "calendar_status": "OFFICIAL_HOLIDAY_CALENDAR",
                "calendar_years": sorted(seen_years),
                "session_open": SESSION_OPEN.isoformat(),
                "session_close": SESSION_CLOSE.isoformat(),
                "timezone": "Asia/Kolkata",
                "bar_timing_policy": "EXCHANGE_SESSION_AWARE_CLOSES; DAILY/WEEKLY/MONTHLY_AT_PERIOD_FINAL_SESSION_CLOSE",
            }
        cursor_day += timedelta(days=1)
    return [], "CALENDAR_SEARCH_LIMIT", {"calendar": CALENDAR_VERSION, "source": OFFICIAL_SOURCE}



def latest_expected_bar_close(anchor: Any, timeframe: str, exchange: str = "NSE") -> dict[str, Any]:
    """Return the expected latest regular-session bar close at/before anchor.

    Used only as a freshness audit. If exchange/year coverage is unavailable,
    status is limited and callers must not claim the input is fresh.
    """
    local = _localize(anchor)
    tf = str(timeframe or "").upper()
    intervals = {"15M": 15, "1H": 60, "3H": 180, "1D": 1440}
    if local is None:
        return {"status": "LIMITED_INVALID_ANCHOR", "expected_latest_close": None}
    if tf not in intervals:
        return {"status": "UNSUPPORTED_TIMEFRAME", "expected_latest_close": None}
    cursor_day = local.date()
    for _ in range(0, 366 * 6):
        holidays, status = _holidays(exchange, cursor_day.year)
        if holidays is None:
            return {"status": status, "expected_latest_close": None, "unsupported_year": cursor_day.year, "calendar": CALENDAR_VERSION}
        closes = _session_closes(cursor_day, intervals[tf], holidays)
        valid = [x for x in closes if x <= local]
        if valid:
            return {
                "status": "PASS",
                "expected_latest_close": max(valid).isoformat(),
                "calendar": CALENDAR_VERSION,
                "calendar_source": OFFICIAL_SOURCE,
                "timezone": "Asia/Kolkata",
                "timeframe": tf,
            }
        cursor_day -= timedelta(days=1)
    return {"status": "CALENDAR_SEARCH_LIMIT", "expected_latest_close": None, "calendar": CALENDAR_VERSION}

def forecast_window(anchor: Any, timeframe: str, low_bars: int, high_bars: int,
                    median_bars: int | None = None, exchange: str = "NSE") -> dict[str, Any]:
    """Map bar-count ranges to future regular-session candle-close timestamps.

    If a required future year lacks published/configured holiday coverage, no ETA
    is returned; callers may retain a separately supported price projection.
    """
    local = _localize(anchor)
    if local is None:
        return {"status": "LIMITED_INVALID_ANCHOR", "start": None, "end": None, "midpoint": None, "calendar": CALENDAR_VERSION}
    lo = max(1, int(low_bars))
    hi = max(lo, int(high_bars))
    mid = max(lo, min(hi, int(median_bars if median_bars is not None else round((lo + hi) / 2))))
    lo_rows, lo_status, metadata = _next_bar_times(local, timeframe, lo, exchange)
    if lo_status != "PASS" or len(lo_rows) < lo:
        return {"status": lo_status, "start": None, "end": None, "midpoint": None, "calendar_metadata": metadata}
    mid_rows, mid_status, _ = _next_bar_times(local, timeframe, mid, exchange)
    hi_rows, hi_status, _ = _next_bar_times(local, timeframe, hi, exchange)
    if mid_status != "PASS" or hi_status != "PASS" or len(mid_rows) < mid or len(hi_rows) < hi:
        status = mid_status if mid_status != "PASS" else hi_status
        return {"status": status, "start": None, "end": None, "midpoint": None, "calendar_metadata": metadata}
    start, midpoint, end = lo_rows[lo - 1], mid_rows[mid - 1], hi_rows[hi - 1]
    elapsed_start = max(0, int((start - local).total_seconds() // 60))
    elapsed_end = max(0, int((end - local).total_seconds() // 60))
    # Trading-duration semantics are only asserted for supported candle sizes.
    # One NSE 1D candle is one 375-minute regular session, not 1,440 wall-clock
    # minutes; W/M bars retain candle-count plus elapsed-wall-time semantics.
    nominal_unit = {"15M": 15, "1H": 60, "3H": 180, "1D": 375}.get(str(timeframe).upper())
    nominal_minutes = [lo * nominal_unit, hi * nominal_unit] if nominal_unit is not None else None
    return {
        "status": "PASS",
        "anchor": local.isoformat(),
        "start": start.isoformat(),
        "midpoint": midpoint.isoformat(),
        "end": end.isoformat(),
        "bars": [lo, hi],
        "median_bars": mid,
        "timeframe": str(timeframe).upper(),
        "nominal_trading_minutes": nominal_minutes,
        "elapsed_wall_clock_minutes_from_anchor": [elapsed_start, elapsed_end],
        "horizon_semantics": "CANDLE_CLOSE_COUNT; NOMINAL_TRADING_MINUTES_EXCLUDE_SESSION_CLOSURES; ELAPSED_WALL_CLOCK_MINUTES_INCLUDE_CLOSURES",
        "nominal_trading_minutes_basis": ("1D=375-minute regular NSE session" if str(timeframe).upper() == "1D" else "timeframe interval in nominal trading minutes" if nominal_unit is not None else "not asserted for calendar-period candle; use bar count and elapsed wall-clock time"),
        "calendar_metadata": metadata,
    }


def normalize_price(value: Any, decimals: int = 2) -> float | None:
    try:
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return round(number, max(0, min(8, int(decimals))))
    except Exception:
        return None
