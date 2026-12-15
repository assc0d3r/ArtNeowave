#!/usr/bin/env python3
"""
$NEOWAVE V10 COMPLETE AUTONOMOUS MARKET-DATA ENGINE
=========================================================

Downloads exchange-native OHLCV and builds:
    1H, 3H, 1D, 1W, 1M

Key timestamp rules
-------------------
- Timezone: Asia/Kolkata when available; automatic UTC+05:30 fallback
- Regular cash-equity session: 09:15-15:30 IST
- Intraday candles are anchored to 09:15, never midnight.
- Because the session is 6h15m, the last 1H/3H bar is a 15-minute
  partial bar (15:15-15:30). It is preserved and marked IsPartialBar=True.
- Weekly/monthly bars preserve the ACTUAL first and last trading-session
  timestamps, not synthetic Friday/month-end timestamps.

Official exchange website/charting endpoints
--------------------------------------------
NSE daily:
    https://www.nseindia.com/api/historical/cm/equity

NSE charting:
    https://charting.nseindia.com/v1/exchanges/symbolsDynamic
    https://charting.nseindia.com/v1/charts/symbolHistoricalData

BSE charting:
    https://charting.bseindia.com/charting/RestDataProvider.svc/getDat
    https://charting.bseindia.com/charting/RestDataProvider.svc/getDatI

BSE symbol lookup:
    https://api.bseindia.com/Msource/1D/getQouteSearch.aspx

IMPORTANT
---------
The intraday charting endpoints are website/internal interfaces, not stable
documented commercial market-data APIs. NSE/BSE may change WAF rules,
response formats, or intraday retention without notice.

Requirements:
    pip install requests pandas numpy matplotlib

matplotlib is optional; without it numeric OHLC acquisition still works.

Examples:
    python NEOWAVE_V10_COMPLETE_AUTONOMOUS.py --exchange NSE --symbol TRENT \
        --start 2025-09-01 --end 2026-09-06

    python NEOWAVE_V10_COMPLETE_AUTONOMOUS.py --exchange BSE --symbol 500325 \
        --start 2025-09-01 --end 2026-09-06
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import os
import threading
import datetime as dt
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO, StringIO
from zipfile import ZipFile
import json
import re
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
import requests


# ---------------------------------------------------------------------------
# India timezone
# ---------------------------------------------------------------------------
# Termux/Python installations may not ship the IANA timezone database, causing
# ZoneInfoNotFoundError for "Asia/Kolkata". Try the real zone first; if it is
# unavailable, fall back to India's fixed UTC+05:30 offset.
#
# This preserves correct timestamps for modern NSE/BSE market data without
# requiring the external tzdata package.
try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        IST = ZoneInfo("Asia/Kolkata")
        IST_LABEL = "Asia/Kolkata"
    except ZoneInfoNotFoundError:
        IST = dt.timezone(dt.timedelta(hours=5, minutes=30), name="IST")
        IST_LABEL = "UTC+05:30 (IST fixed-offset fallback)"
except ImportError:
    IST = dt.timezone(dt.timedelta(hours=5, minutes=30), name="IST")
    IST_LABEL = "UTC+05:30 (IST fixed-offset fallback)"

MARKET_OPEN = dt.time(9, 15)
MARKET_CLOSE = dt.time(15, 30)

REQUEST_TIMEOUT = 30
MAX_RETRIES = 3
RETRY_SLEEP = 1.0
NSE_DAILY_CHUNK_DAYS = 350

# Official NSE report fallback. This avoids making the website historical API
# a single point of failure when NSE returns 503/WAF errors.
NSE_FULL_BHAV_BASE = "https://nsearchives.nseindia.com/products/content/"
NSE_ARCHIVE_DELAY_SECONDS = 0.0
NSE_ARCHIVE_WORKERS = 4
NSE_ARCHIVE_TIMEOUT = 10
NSE_PROGRESS_EVERY = 10

NSE_CHARTING_V2_BASE = "https://charting.nseindia.com"
NSE_CHARTING_SYMBOL_SEARCH = NSE_CHARTING_V2_BASE + "/v1/exchanges/symbolsDynamic"
NSE_CHARTING_HISTORY = NSE_CHARTING_V2_BASE + "/v1/charts/symbolHistoricalData"
NSE_INTRADAY_CHUNK_DAYS = 14
NSE_UDIFF_BASE = "https://nsearchives.nseindia.com/content/cm/"
NSE_SECURITY_MASTER_BASE = "https://nsearchives.nseindia.com/content/cm/"
NSE_SECURITY_MASTER_LOOKBACK_DAYS = 14

STANDARD_COLUMNS = [
    "Timestamp",
    "CandleStart",
    "CandleEnd",
    "Exchange",
    "Symbol",
    "Timeframe",
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
    "IsPartialBar",
    "Source",
]


def empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=STANDARD_COLUMNS)


def as_date(x) -> dt.date:
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    return pd.Timestamp(x).date()


def session_ts(day, clock: dt.time) -> pd.Timestamp:
    return pd.Timestamp.combine(pd.Timestamp(day).date(), clock).tz_localize(IST)


def parse_ts(v):
    """Return timezone-aware Asia/Kolkata Timestamp or NaT."""
    if v is None:
        return pd.NaT

    if isinstance(v, (int, float, np.integer, np.floating)) and not pd.isna(v):
        n = float(v)
        unit = "ms" if abs(n) > 10_000_000_000 else "s"
        try:
            return pd.to_datetime(n, unit=unit, utc=True).tz_convert(IST)
        except Exception:
            return pd.NaT

    s = str(v).strip()
    if not s:
        return pd.NaT

    if re.fullmatch(r"-?\d+(\.\d+)?", s):
        try:
            return parse_ts(float(s))
        except Exception:
            return pd.NaT

    for fmt in (
        "%m/%d/%Y %I:%M:%S %p",
        "%m/%d/%Y %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %I:%M:%S %p",
    ):
        try:
            return pd.Timestamp(dt.datetime.strptime(s, fmt)).tz_localize(IST)
        except Exception:
            pass

    try:
        x = pd.to_datetime(s, errors="coerce")
    except Exception:
        return pd.NaT

    if pd.isna(x):
        return pd.NaT

    x = pd.Timestamp(x)
    try:
        if x.tzinfo is None:
            return x.tz_localize(IST)
        return x.tz_convert(IST)
    except Exception:
        return pd.NaT


def normalize_intraday_raw(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])

    aliases = {
        "Timestamp": ["Timestamp", "timestamp", "Date", "DATE", "Datetime", "datetime", "Time", "time"],
        "Open": ["Open", "OPEN", "open", "o"],
        "High": ["High", "HIGH", "high", "h"],
        "Low": ["Low", "LOW", "low", "l"],
        "Close": ["Close", "CLOSE", "close", "c"],
        "Volume": ["Volume", "VOLUME", "volume", "v"],
    }

    resolved = {}
    for logical, choices in aliases.items():
        for c in choices:
            if c in df.columns:
                resolved[logical] = c
                break

    if not {"Timestamp", "Open", "High", "Low", "Close"}.issubset(resolved):
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])

    out = pd.DataFrame()
    out["Timestamp"] = df[resolved["Timestamp"]].map(parse_ts)
    for c in ["Open", "High", "Low", "Close"]:
        out[c] = pd.to_numeric(df[resolved[c]], errors="coerce")
    out["Volume"] = (
        pd.to_numeric(df[resolved["Volume"]], errors="coerce")
        if "Volume" in resolved else np.nan
    )

    out = (
        out.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
        .sort_values("Timestamp")
        .drop_duplicates("Timestamp", keep="last")
    )

    # Regular continuous cash market only.
    if not out.empty:
        tm = out["Timestamp"].dt.tz_convert(IST).dt.time
        keep = [(t >= MARKET_OPEN and t < MARKET_CLOSE) for t in tm]
        out = out.loc[keep].copy()

    return out.reset_index(drop=True)



def normalize_nse_charting_intraday(
    df: pd.DataFrame,
    requested_start=None,
    requested_end=None,
):
    """
    Normalize NSE Charting OHLC with adaptive timestamp semantics.

    NSE charting returns candle `time` in milliseconds. In practice different
    client implementations treat that millisecond value in two ways:

      A) true Unix UTC epoch -> convert to Asia/Kolkata;
      B) chart wall-clock encoded in epoch milliseconds -> remove UTC timezone
         WITHOUT shifting the clock, then localize that wall clock to IST.

    We construct both candidates and select the interpretation that yields the
    highest number of regular NSE-session timestamps (09:15 <= t < 15:30)
    inside the requested date window.

    This prevents valid recent intraday rows from being discarded merely
    because the clock interpretation is wrong.
    """
    empty = pd.DataFrame(
        columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]
    )
    if df is None or df.empty:
        return empty, "NO_DATA"

    aliases = {
        "Timestamp": [
            "Timestamp", "timestamp", "Date", "DATE",
            "Datetime", "datetime", "Time", "time"
        ],
        "Open": ["Open", "OPEN", "open", "o"],
        "High": ["High", "HIGH", "high", "h"],
        "Low": ["Low", "LOW", "low", "l"],
        "Close": ["Close", "CLOSE", "close", "c"],
        "Volume": ["Volume", "VOLUME", "volume", "v"],
    }

    resolved = {}
    for logical, choices in aliases.items():
        for c in choices:
            if c in df.columns:
                resolved[logical] = c
                break

    required = {"Timestamp", "Open", "High", "Low", "Close"}
    if not required.issubset(resolved):
        return empty, f"MISSING_COLUMNS:{list(df.columns)}"

    base = pd.DataFrame(index=df.index)
    for c in ["Open", "High", "Low", "Close"]:
        base[c] = pd.to_numeric(df[resolved[c]], errors="coerce")
    base["Volume"] = (
        pd.to_numeric(df[resolved["Volume"]], errors="coerce")
        if "Volume" in resolved else np.nan
    )

    raw_time = df[resolved["Timestamp"]]

    # Candidate 1: ordinary Unix epoch interpretation.
    epoch_candidate = pd.Series(pd.NaT, index=df.index, dtype=f"datetime64[ns, {IST}]")

    # Candidate 2: preserve the UTC-decoded wall clock and relabel it as IST.
    wall_candidate = pd.Series(pd.NaT, index=df.index, dtype=f"datetime64[ns, {IST}]")

    numeric = pd.to_numeric(raw_time, errors="coerce")
    numeric_ok = numeric.notna()

    if numeric_ok.any():
        vals = numeric[numeric_ok].astype(float)

        # NSE charting `time` is normally milliseconds, but retain seconds
        # support defensively.
        median_abs = float(vals.abs().median()) if not vals.empty else 0.0
        unit = "ms" if median_abs > 10_000_000_000 else "s"

        decoded_utc = pd.to_datetime(vals, unit=unit, utc=True, errors="coerce")

        # True epoch -> actual IST.
        epoch_candidate.loc[numeric_ok] = decoded_utc.dt.tz_convert(IST)

        # Wall-clock interpretation:
        # 09:15 "UTC-labeled" -> 09:15 IST, not 14:45 IST.
        wall_naive = decoded_utc.dt.tz_localize(None)
        wall_candidate.loc[numeric_ok] = wall_naive.dt.tz_localize(IST)

    # Non-numeric values: generic parser remains the safest fallback.
    if (~numeric_ok).any():
        generic = raw_time[~numeric_ok].map(parse_ts)
        epoch_candidate.loc[~numeric_ok] = generic
        wall_candidate.loc[~numeric_ok] = generic

    start_bound = (
        parse_ts(requested_start) if requested_start is not None else None
    )
    end_bound = (
        parse_ts(requested_end) if requested_end is not None else None
    )

    def candidate_score(ts_series):
        valid = ts_series.notna()
        if not valid.any():
            return (-1, -1, -1)

        ts = ts_series[valid]
        date_ok = pd.Series(True, index=ts.index)

        if start_bound is not None and pd.notna(start_bound):
            date_ok &= ts >= start_bound
        if end_bound is not None and pd.notna(end_bound):
            date_ok &= ts < end_bound

        times = ts.dt.tz_convert(IST).dt.time
        session_ok = pd.Series(
            [(t >= MARKET_OPEN and t < MARKET_CLOSE) for t in times],
            index=ts.index,
        )

        in_window_session = int((date_ok & session_ok).sum())
        in_window = int(date_ok.sum())
        session_total = int(session_ok.sum())

        # Lexicographic priority: valid in-window session bars first.
        return (in_window_session, in_window, session_total)

    score_epoch = candidate_score(epoch_candidate)
    score_wall = candidate_score(wall_candidate)

    if score_wall > score_epoch:
        chosen_ts = wall_candidate
        mode = "WALL_CLOCK_MS->IST"
        chosen_score = score_wall
    else:
        chosen_ts = epoch_candidate
        mode = "UNIX_EPOCH->IST"
        chosen_score = score_epoch

    out = base.copy()
    out.insert(0, "Timestamp", chosen_ts)

    out = (
        out.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
        .sort_values("Timestamp")
        .drop_duplicates("Timestamp", keep="last")
    )

    if not out.empty:
        tm = out["Timestamp"].dt.tz_convert(IST).dt.time
        session_mask = pd.Series(
            [(t >= MARKET_OPEN and t < MARKET_CLOSE) for t in tm],
            index=out.index,
        )
        out = out.loc[session_mask].copy()

    if start_bound is not None and pd.notna(start_bound):
        out = out[out["Timestamp"] >= start_bound]
    if end_bound is not None and pd.notna(end_bound):
        out = out[out["Timestamp"] < end_bound]

    return out.reset_index(drop=True), (
        f"{mode} epoch_score={score_epoch} wall_score={score_wall} "
        f"selected={chosen_score}"
    )



def normalize_daily_raw(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"])

    aliases = {
        "TradeDate": ["TradeDate", "Date", "DATE", "date", "TIMESTAMP", "mTIMESTAMP", "CH_TIMESTAMP"],
        "Open": ["Open", "OPEN", "open", "CH_OPENING_PRICE"],
        "High": ["High", "HIGH", "high", "CH_TRADE_HIGH_PRICE"],
        "Low": ["Low", "LOW", "low", "CH_TRADE_LOW_PRICE"],
        "Close": ["Close", "CLOSE", "close", "CH_CLOSING_PRICE"],
        "Volume": ["Volume", "VOLUME", "volume", "CH_TOT_TRADED_QTY", "CH_TRADED_QTY"],
    }

    resolved = {}
    for logical, choices in aliases.items():
        for c in choices:
            if c in df.columns:
                resolved[logical] = c
                break

    if not {"TradeDate", "Open", "High", "Low", "Close"}.issubset(resolved):
        return pd.DataFrame(columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"])

    out = pd.DataFrame()
    out["TradeDate"] = pd.to_datetime(
        df[resolved["TradeDate"]], errors="coerce", dayfirst=False, format="mixed"
    ).dt.date

    for c in ["Open", "High", "Low", "Close"]:
        out[c] = pd.to_numeric(df[resolved[c]], errors="coerce")

    out["Volume"] = (
        pd.to_numeric(df[resolved["Volume"]], errors="coerce")
        if "Volume" in resolved else np.nan
    )

    return (
        out.dropna(subset=["TradeDate", "Open", "High", "Low", "Close"])
        .sort_values("TradeDate")
        .drop_duplicates("TradeDate", keep="last")
        .reset_index(drop=True)
    )


def unwrap_json(value):
    x = value
    for _ in range(4):
        if isinstance(x, str):
            try:
                x = json.loads(x.strip())
                continue
            except Exception:
                break
        break
    return x


def bse_expand(items, key):
    vals = []
    if not isinstance(items, list):
        return vals

    for item in items:
        if isinstance(item, dict):
            v = item.get(key)
            if v is None and item:
                v = next(iter(item.values()))
        else:
            v = item

        if v is None:
            continue

        if isinstance(v, str):
            vals.extend([z.strip() for z in v.split(",") if z.strip()])
        else:
            vals.append(v)

    return vals


def parse_bse_chart(payload, intraday: bool) -> pd.DataFrame:
    x = unwrap_json(payload)

    if isinstance(x, dict):
        key = "getDatIResult" if intraday else "getDatResult"
        if key in x:
            x = unwrap_json(x[key])

    if not isinstance(x, dict):
        return pd.DataFrame()

    div = x.get("DataInputValues")
    if not isinstance(div, list) or not div or not isinstance(div[0], dict):
        return pd.DataFrame()

    obj = div[0]
    o = bse_expand(obj.get("OpenData", []), "Open")
    h = bse_expand(obj.get("HighData", []), "High")
    l = bse_expand(obj.get("LowData", []), "Low")
    c = bse_expand(obj.get("CloseData", []), "Close")
    v = bse_expand(obj.get("VolumeData", []), "Volume")
    d = bse_expand(obj.get("DateData", []), "Date")

    n = min(len(o), len(h), len(l), len(c), len(d))
    if n == 0:
        return pd.DataFrame()

    if len(v) < n:
        v += [np.nan] * (n - len(v))

    return pd.DataFrame({
        "Timestamp" if intraday else "Date": d[:n],
        "Open": o[:n],
        "High": h[:n],
        "Low": l[:n],
        "Close": c[:n],
        "Volume": v[:n],
    })


def parse_nse_chart(payload) -> pd.DataFrame:
    x = unwrap_json(payload)
    if not isinstance(x, dict):
        return pd.DataFrame()

    # TradingView-like shape.
    for keys in (
        ("t", "o", "h", "l", "c", "v"),
        ("T", "O", "H", "L", "C", "V"),
    ):
        kt, ko, kh, kl, kc, kv = keys
        if all(k in x for k in [kt, ko, kh, kl, kc]):
            t = list(x.get(kt, []))
            o = list(x.get(ko, []))
            h = list(x.get(kh, []))
            l = list(x.get(kl, []))
            c = list(x.get(kc, []))
            v = list(x.get(kv, []))
            n = min(len(t), len(o), len(h), len(l), len(c))
            if n:
                if len(v) < n:
                    v += [np.nan] * (n - len(v))
                return pd.DataFrame({
                    "Timestamp": t[:n], "Open": o[:n], "High": h[:n],
                    "Low": l[:n], "Close": c[:n], "Volume": v[:n],
                })

    # Array-of-records shape.
    data = x.get("data")
    if isinstance(data, list):
        rows = []
        for r in data:
            if not isinstance(r, dict):
                continue
            rows.append({
                "Timestamp": (
                    r.get("TIMESTAMP")
                    or r.get("timestamp")
                    or r.get("mTIMESTAMP")
                    or r.get("CH_TIMESTAMP")
                    or r.get("Date")
                ),
                "Open": r.get("CH_OPENING_PRICE", r.get("Open")),
                "High": r.get("CH_TRADE_HIGH_PRICE", r.get("High")),
                "Low": r.get("CH_TRADE_LOW_PRICE", r.get("Low")),
                "Close": r.get("CH_CLOSING_PRICE", r.get("Close")),
                "Volume": r.get("CH_TOT_TRADED_QTY", r.get("Volume")),
            })
        return pd.DataFrame(rows)

    return pd.DataFrame()


def resample_intraday(raw, exchange, symbol, minutes, source) -> pd.DataFrame:
    """
    Build exchange-session anchored candles.

    Example 1H:
      09:15-10:15
      10:15-11:15
      ...
      15:15-15:30  <-- partial, preserved
    """
    if raw is None or raw.empty:
        return empty_frame()

    tf = f"{minutes // 60}H"
    work = raw.copy()
    work["Timestamp"] = work["Timestamp"].map(parse_ts)
    work = work.dropna(subset=["Timestamp"]).sort_values("Timestamp")
    work["_TradeDate"] = work["Timestamp"].dt.tz_convert(IST).dt.date

    rows = []

    for trade_date, g in work.groupby("_TradeDate", sort=True):
        market_open = session_ts(trade_date, MARKET_OPEN)
        market_close = session_ts(trade_date, MARKET_CLOSE)
        g = g[(g["Timestamp"] >= market_open) & (g["Timestamp"] < market_close)]

        start = market_open
        while start < market_close:
            theoretical_end = start + pd.Timedelta(minutes=minutes)
            end = min(theoretical_end, market_close)

            bar = g[(g["Timestamp"] >= start) & (g["Timestamp"] < end)]
            if not bar.empty:
                rows.append({
                    "Timestamp": start,
                    "CandleStart": start,
                    "CandleEnd": end,
                    "Exchange": exchange,
                    "Symbol": symbol,
                    "Timeframe": tf,
                    "Open": float(bar.iloc[0]["Open"]),
                    "High": float(pd.to_numeric(bar["High"], errors="coerce").max()),
                    "Low": float(pd.to_numeric(bar["Low"], errors="coerce").min()),
                    "Close": float(bar.iloc[-1]["Close"]),
                    "Volume": float(pd.to_numeric(bar["Volume"], errors="coerce").fillna(0).sum()),
                    "IsPartialBar": bool(end - start < pd.Timedelta(minutes=minutes)),
                    "Source": source,
                })

            start = theoretical_end

    return pd.DataFrame(rows, columns=STANDARD_COLUMNS) if rows else empty_frame()


def daily_to_1d(daily, exchange, symbol, source):
    if daily is None or daily.empty:
        return empty_frame()

    rows = []
    for _, r in daily.iterrows():
        start = session_ts(r["TradeDate"], MARKET_OPEN)
        end = session_ts(r["TradeDate"], MARKET_CLOSE)
        rows.append({
            "Timestamp": start,
            "CandleStart": start,
            "CandleEnd": end,
            "Exchange": exchange,
            "Symbol": symbol,
            "Timeframe": "1D",
            "Open": float(r["Open"]),
            "High": float(r["High"]),
            "Low": float(r["Low"]),
            "Close": float(r["Close"]),
            "Volume": r.get("Volume", np.nan),
            "IsPartialBar": False,
            "Source": source,
        })

    return pd.DataFrame(rows, columns=STANDARD_COLUMNS)


def aggregate_daily(d1, timeframe):
    if d1 is None or d1.empty:
        return empty_frame()

    df = d1.copy().sort_values("CandleStart")
    naive = df["CandleStart"].dt.tz_convert(IST).dt.tz_localize(None)

    if timeframe == "1W":
        df["_Period"] = naive.dt.to_period("W-FRI")
    elif timeframe == "1M":
        df["_Period"] = naive.dt.to_period("M")
    else:
        raise ValueError("timeframe must be 1W or 1M")

    rows = []
    for _, g in df.groupby("_Period", sort=True):
        g = g.sort_values("CandleStart")
        rows.append({
            "Timestamp": g.iloc[0]["CandleStart"],
            "CandleStart": g.iloc[0]["CandleStart"],
            "CandleEnd": g.iloc[-1]["CandleEnd"],
            "Exchange": g.iloc[0]["Exchange"],
            "Symbol": g.iloc[0]["Symbol"],
            "Timeframe": timeframe,
            "Open": float(g.iloc[0]["Open"]),
            "High": float(pd.to_numeric(g["High"], errors="coerce").max()),
            "Low": float(pd.to_numeric(g["Low"], errors="coerce").min()),
            "Close": float(g.iloc[-1]["Close"]),
            "Volume": float(pd.to_numeric(g["Volume"], errors="coerce").fillna(0).sum()),
            "IsPartialBar": False,
            "Source": g.iloc[0]["Source"],
        })

    return pd.DataFrame(rows, columns=STANDARD_COLUMNS)


class ExchangeOHLCDownloader:
    def __init__(self, timeout=REQUEST_TIMEOUT):
        self.timeout = timeout

        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/134.0.0.0 Safari/537.36"
        )

        self.nse = requests.Session()
        self.nse.headers.update({
            "User-Agent": ua,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
        })

        self.bse = requests.Session()
        self.bse.headers.update({
            "User-Agent": ua,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Origin": "https://www.bseindia.com",
            "Referer": "https://www.bseindia.com/",
            "Connection": "keep-alive",
        })

    def request(self, session, method, url, **kwargs):
        last = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                r = session.request(method, url, timeout=self.timeout, **kwargs)
                if r.status_code == 200:
                    return r
                last = RuntimeError(f"HTTP {r.status_code}")
            except Exception as exc:
                last = exc
            time.sleep(RETRY_SLEEP * attempt)
        raise RuntimeError(f"{url}: {last}")

    # ---------------- NSE ----------------

    def bootstrap_nse(self):
        try:
            self.nse.get("https://www.nseindia.com/", timeout=self.timeout)
        except Exception:
            pass

    def _new_nse_charting_session(self):
        """
        Build a single session for NSE + charting subdomain.

        Important: current third-party NSE charting clients warm the same
        requests.Session against www.nseindia.com before POSTing to
        charting.nseindia.com. V6 warmed only the charting host, which could
        leave the charting search endpoint returning a default index list.
        """
        s = requests.Session()
        s.headers.update({
            "User-Agent": self.nse.headers.get("User-Agent", "Mozilla/5.0"),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/json",
            "Connection": "keep-alive",
        })

        # Warm NSE first so any .nseindia.com cookies can be reused.
        for warm_url in (
            "https://www.nseindia.com/",
            "https://www.nseindia.com/get-quotes/equity",
            NSE_CHARTING_V2_BASE + "/",
        ):
            try:
                s.get(warm_url, timeout=min(self.timeout, 12))
            except Exception:
                pass

        # Charting-specific browser headers after cookie warm-up.
        s.headers.update({
            "Referer": "https://charting.nseindia.com/",
            "Origin": "https://charting.nseindia.com",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        })
        return s

    @staticmethod
    def _parse_nse_security_master_gz(content, requested_symbol):
        """
        Extract the exchange token from the official NSE CM MII security file.

        Relevant standardized fields:
            FinInstrmId = exchange token / unique instrument identifier
            TckrSymb    = symbol
            SctySrs     = series
        """
        if not content:
            return None

        try:
            raw = gzip.decompress(content)
        except Exception:
            return None

        decoded = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
            try:
                decoded = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            return None

        symbol = str(requested_symbol).strip().upper()

        try:
            sample = decoded[:16384]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",|;\t")
                delimiter = dialect.delimiter
            except csv.Error:
                delimiter = ","

            reader = csv.DictReader(StringIO(decoded), delimiter=delimiter)
            if not reader.fieldnames:
                return None

            header_map = {
                str(h).strip().upper(): h
                for h in reader.fieldnames
                if h is not None
            }

            if not {"FININSTRMID", "TCKRSYMB", "SCTYSRS"}.issubset(header_map):
                return None

            id_key = header_map["FININSTRMID"]
            sym_key = header_map["TCKRSYMB"]
            srs_key = header_map["SCTYSRS"]

            for rec in reader:
                rec_symbol = str(rec.get(sym_key, "")).strip().upper()
                rec_series = str(rec.get(srs_key, "")).strip().upper()
                if rec_symbol == symbol and rec_series == "EQ":
                    token = str(rec.get(id_key, "")).strip()
                    if token and token.lower() not in {"nan", "none"}:
                        return {
                            "symbol": f"{symbol}-EQ",
                            "base_symbol": symbol,
                            "scripcode": token,
                            "token": token,
                            "type": "Equity",
                            "exchange": "NSE",
                            "series": "EQ",
                            "source": "NSE CM MII Security Master",
                        }
        except Exception:
            return None

        return None

    def _nse_token_from_security_master(self, symbol, reference_date=None):
        """
        Resolve SYMBOL+EQ to the official NSE exchange token without relying
        on the charting search endpoint.

        The MII security file is disseminated daily as:
            NSE_CM_security_DDMMYYYY.csv.gz
        """
        symbol = str(symbol).strip().upper()

        if reference_date is None:
            ref = pd.Timestamp.now(tz=IST).date()
        else:
            ref = as_date(reference_date)
            today = pd.Timestamp.now(tz=IST).date()
            if ref > today:
                ref = today

        headers = {
            "User-Agent": self.nse.headers.get("User-Agent", "Mozilla/5.0"),
            "Accept": "application/gzip,application/octet-stream,*/*",
            "Referer": "https://www.nseindia.com/all-reports/",
        }

        for offset in range(NSE_SECURITY_MASTER_LOOKBACK_DAYS + 1):
            day = ref - dt.timedelta(days=offset)
            if day.weekday() >= 5:
                continue

            url = (
                NSE_SECURITY_MASTER_BASE
                + "NSE_CM_security_"
                + day.strftime("%d%m%Y")
                + ".csv.gz"
            )

            try:
                r = requests.get(url, headers=headers, timeout=min(self.timeout, 12))
            except requests.RequestException:
                continue

            if r.status_code != 200:
                continue

            meta = self._parse_nse_security_master_gz(r.content, symbol)
            if meta:
                meta["security_master_date"] = day.isoformat()
                print(
                    f"NSE official token resolved: {symbol} -> "
                    f"{meta['symbol']} | token={meta['token']} | "
                    f"security-master={day}"
                )
                return meta

        raise ValueError(
            f"Could not resolve NSE EQ token for {symbol} from the official "
            f"MII security master within {NSE_SECURITY_MASTER_LOOKBACK_DAYS} days."
        )

    @staticmethod
    def _choose_nse_equity_candidate(data, requested_symbol):
        """
        Pick the exact NSE cash-equity instrument.

        NSE Charting search commonly returns equity symbols as SYMBOL-EQ
        (for example RELIANCE-EQ). Never fall back to result[0], because the
        search response can contain unrelated/index rows. That bug previously
        resolved TRENT to token 26000 (NIFTY 50).
        """
        requested = str(requested_symbol).strip().upper()
        wanted = {requested, f"{requested}-EQ"}

        eligible = []
        for item in data or []:
            sym = str(item.get("symbol", "")).strip().upper()
            typ = str(item.get("type", "")).strip().upper()
            exch = str(item.get("exchange", "")).strip().upper()

            # Require NSE equity semantics. Blank metadata is tolerated only
            # when the symbol itself is an exact requested cash-equity form.
            if exch not in {"", "NSE"}:
                continue
            if typ not in {"", "EQUITY"}:
                continue
            if sym in wanted:
                eligible.append(item)

        if not eligible:
            preview = [
                {
                    "symbol": x.get("symbol"),
                    "scripcode": x.get("scripcode") or x.get("token"),
                    "type": x.get("type"),
                    "exchange": x.get("exchange"),
                }
                for x in (data or [])[:8]
            ]
            raise ValueError(
                f"NSE Charting v2 returned no exact EQ match for "
                f"{requested}. Candidate preview: {preview}"
            )

        # Prefer SYMBOL-EQ because that is the canonical charting symbol for
        # cash equities in current NSE Charting search responses.
        eligible.sort(
            key=lambda x: 0
            if str(x.get("symbol", "")).strip().upper() == f"{requested}-EQ"
            else 1
        )
        return eligible[0]

    def _nse_charting_v2_symbol(self, symbol, reference_date=None):
        symbol = symbol.strip().upper()
        s = self._new_nse_charting_session()

        # PRIMARY token source: official MII CM security master.
        try:
            chosen = self._nse_token_from_security_master(
                symbol,
                reference_date=reference_date,
            )
            return s, str(chosen["token"]), chosen
        except Exception as master_exc:
            print(
                f"WARNING: official NSE security-master token lookup failed: "
                f"{type(master_exc).__name__}: {master_exc}"
            )

        # SECONDARY: charting dynamic search. Try current common variants.
        attempts = [
            {"symbol": symbol, "segment": "EQ"},
            {"symbol": f"{symbol}-EQ", "segment": "EQ"},
            {"symbol": symbol, "segment": ""},
        ]

        previews = []
        for payload in attempts:
            try:
                r = self.request(
                    s,
                    "POST",
                    NSE_CHARTING_SYMBOL_SEARCH,
                    json=payload,
                )
                js = r.json()
            except Exception as exc:
                previews.append(
                    {"payload": payload, "error": f"{type(exc).__name__}: {exc}"}
                )
                continue

            data = js.get("data", []) if isinstance(js, dict) else []
            if data:
                try:
                    chosen = self._choose_nse_equity_candidate(data, symbol)
                    token = chosen.get("scripcode") or chosen.get("token")
                    if token is None:
                        continue
                    chosen_symbol = str(chosen.get("symbol", "")).strip()
                    chosen_type = (
                        str(chosen.get("type", "Equity")).strip() or "Equity"
                    )
                    print(
                        f"NSE chart-search token resolved: {symbol} -> "
                        f"{chosen_symbol} | token={token} | type={chosen_type}"
                    )
                    return s, str(token), chosen
                except ValueError:
                    previews.append({
                        "payload": payload,
                        "preview": [
                            {
                                "symbol": x.get("symbol"),
                                "scripcode": x.get("scripcode") or x.get("token"),
                                "type": x.get("type"),
                                "exchange": x.get("exchange"),
                            }
                            for x in data[:8]
                        ],
                    })

        raise ValueError(
            f"NSE Charting v2 could not resolve exact EQ symbol {symbol}. "
            f"Attempt diagnostics: {previews}"
        )

    def _nse_charting_v2_history(
        self,
        session,
        symbol,
        token,
        chart_type,
        interval,
        start_ts,
        end_ts,
        symbol_type="Equity",
    ):
        """
        Current NSE charting historical request.

        IMPORTANT:
        The current charting client uses HTTP GET with query parameters for
        /v1/charts/symbolHistoricalData. V7 incorrectly used POST, which could
        return HTTP 200/status false or an empty data array for every range.
        """
        params = {
            "fromDate": int(start_ts.timestamp()),
            "toDate": int(end_ts.timestamp()),
            "symbol": str(symbol),
            "token": str(token),
            "symbolType": str(symbol_type or "Equity"),
            "chartType": str(chart_type),
            "timeInterval": str(interval),
        }

        # Match the current charting site's GET-style browser request.
        headers = {
            "User-Agent": session.headers.get(
                "User-Agent",
                self.nse.headers.get("User-Agent", "Mozilla/5.0"),
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-GB,en;q=0.5",
            "Referer": "https://charting.nseindia.com/",
            "Connection": "keep-alive",
        }

        r = self.request(
            session,
            "GET",
            NSE_CHARTING_HISTORY,
            params=params,
            headers=headers,
        )

        try:
            js = r.json()
        except Exception as exc:
            preview = r.text[:300].replace("\n", " ") if hasattr(r, "text") else ""
            raise RuntimeError(
                "NSE Charting historical GET returned non-JSON "
                f"({exc}); response preview={preview!r}"
            ) from exc

        if not isinstance(js, dict):
            return pd.DataFrame()

        data = js.get("data", [])
        if js.get("status") and isinstance(data, list) and data:
            return pd.DataFrame(data)

        # Keep the caller's normal empty-frame contract, but expose a concise
        # diagnostic when NSE explicitly provides one.
        message = (
            js.get("message")
            or js.get("msg")
            or js.get("error")
            or js.get("statusMessage")
        )
        if message:
            print(
                "    NSE charting response: "
                f"status={js.get('status')} message={str(message)[:180]}"
            )

        return pd.DataFrame()

    def _nse_charting_v2_history_variants(
        self,
        session,
        requested_symbol,
        meta,
        token,
        chart_type,
        interval,
        start_ts,
        end_ts,
    ):
        """
        Try coherent chart-symbol variants with the SAME verified token.

        Current charting clients may expose cash equities as TRENT-EQ while
        some paths accept TRENT. Never change the token between variants.
        """
        base = str(requested_symbol).strip().upper()
        preferred = str(meta.get("symbol", "")).strip()
        symbol_type = str(meta.get("type", "Equity")).strip() or "Equity"

        variants = []
        # Current NSE charting examples use the plain cash-market symbol with
        # the verified token. Keep -EQ as a fallback only.
        for candidate in (base, preferred, f"{base}-EQ"):
            if candidate and candidate not in variants:
                variants.append(candidate)

        for chart_symbol in variants:
            raw = self._nse_charting_v2_history(
                session,
                chart_symbol,
                token,
                chart_type,
                interval,
                start_ts,
                end_ts,
                symbol_type=symbol_type,
            )
            if raw is not None and not raw.empty:
                return raw, chart_symbol

        return pd.DataFrame(), variants[0] if variants else base


    def _fetch_nse_daily_charting_v2(self, symbol, start_d, end_d):
        """
        One-request daily OHLC path using the newer NSE Charting API v2.
        """
        print("NSE daily: trying Charting API v2...")
        s, token, meta = self._nse_charting_v2_symbol(symbol, reference_date=end_d)

        start_ts = session_ts(start_d, MARKET_OPEN)
        # Include the requested end trading date.
        end_ts = session_ts(end_d, MARKET_CLOSE) + pd.Timedelta(seconds=1)

        raw, chart_symbol = self._nse_charting_v2_history_variants(
            s,
            symbol,
            meta,
            token,
            "D",
            1,
            start_ts,
            end_ts,
        )
        if raw.empty:
            return pd.DataFrame(
                columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
            )

        # v2 uses lowercase time/open/high/low/close/volume.
        aliases = {
            "time": "time",
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
            "volume": "Volume",
        }
        rename = {k: v for k, v in aliases.items() if k in raw.columns}
        raw = raw.rename(columns=rename)

        if not {"time", "Open", "High", "Low", "Close"}.issubset(raw.columns):
            # If 'time' was renamed unexpectedly, recover it.
            if "Timestamp" in raw.columns and "time" not in raw.columns:
                raw["time"] = raw["Timestamp"]

        if not {"time", "Open", "High", "Low", "Close"}.issubset(raw.columns):
            return pd.DataFrame(
                columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
            )

        out = pd.DataFrame()
        out["TradeDate"] = raw["time"].map(parse_ts).map(
            lambda x: x.date() if pd.notna(x) else None
        )
        for c in ["Open", "High", "Low", "Close"]:
            out[c] = pd.to_numeric(raw[c], errors="coerce")
        out["Volume"] = pd.to_numeric(
            raw["Volume"] if "Volume" in raw.columns else np.nan,
            errors="coerce",
        )

        out = (
            out.dropna(subset=["TradeDate", "Open", "High", "Low", "Close"])
            .loc[lambda d: d["TradeDate"].map(lambda x: start_d <= x <= end_d)]
            .sort_values("TradeDate")
            .drop_duplicates("TradeDate", keep="last")
            .reset_index(drop=True)
        )
        if not out.empty:
            print(
                f"NSE Charting v2 daily: {len(out)} trading session(s) loaded."
            )
        return out


    def resolve_nse_token(self, symbol, reference_date=None):
        """Compatibility wrapper around the V10 official token resolver."""
        meta = self._nse_token_from_security_master(
            str(symbol).strip().upper(),
            reference_date=reference_date,
        )
        return str(meta["token"])

    @staticmethod
    def _nse_udiff_url(day):
        return (
            NSE_UDIFF_BASE
            + "BhavCopy_NSE_CM_0_0_0_"
            + day.strftime("%Y%m%d")
            + "_F_0000.csv.zip"
        )

    def _fetch_nse_daily_from_official_archive(self, symbol, start_d, end_d):
        """
        Current official daily fallback: CM-UDiFF Common Bhavcopy Final (ZIP).

        This replaces the V4 sec_bhavdata_full CSV parser that produced
        CSV_PARSE_ERROR for almost every date on the user's machine.
        """
        candidate_days = []
        day = start_d
        while day <= end_d:
            if day.weekday() < 5:
                candidate_days.append(day)
            day += dt.timedelta(days=1)

        total = len(candidate_days)
        if total == 0:
            return pd.DataFrame(
                columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
            )

        print(
            f"NSE UDiFF fallback: checking {total} weekday report(s) "
            f"with {NSE_ARCHIVE_WORKERS} workers..."
        )

        base_headers = {
            "User-Agent": self.nse.headers.get("User-Agent", "Mozilla/5.0"),
            "Accept": "application/zip,application/octet-stream,*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.nseindia.com/all-reports/",
            "Connection": "keep-alive",
        }

        thread_local = threading.local()

        def get_worker_session():
            if not hasattr(thread_local, "session"):
                s = requests.Session()
                s.headers.update(base_headers)
                # Warm cookies once per worker, not once per date.
                try:
                    s.get(
                        "https://www.nseindia.com/all-reports/",
                        timeout=min(NSE_ARCHIVE_TIMEOUT, 8),
                    )
                except Exception:
                    pass
                try:
                    s.get(
                        "https://nsearchives.nseindia.com/",
                        timeout=min(NSE_ARCHIVE_TIMEOUT, 8),
                    )
                except Exception:
                    pass
                thread_local.session = s
            return thread_local.session

        def fetch_one(day_obj):
            primary_url = self._nse_udiff_url(day_obj)
            fallback_url = primary_url.replace(
                "https://nsearchives.nseindia.com/",
                "https://archives.nseindia.com/",
                1,
            )
            s = get_worker_session()
            try:
                r = None
                last_status = None
                for url in (primary_url, fallback_url):
                    try:
                        candidate = s.get(url, timeout=NSE_ARCHIVE_TIMEOUT)
                    except requests.RequestException:
                        continue
                    last_status = candidate.status_code
                    if candidate.status_code == 200:
                        r = candidate
                        break

                if r is None:
                    if last_status in (404, 410):
                        return day_obj, None, "NO_REPORT"
                    return day_obj, None, (
                        f"HTTP_{last_status}" if last_status else "NETWORK_ERROR"
                    )

                # A valid ZIP must begin with the PK signature.
                if len(r.content) < 4 or r.content[:2] != b"PK":
                    return day_obj, None, "NOT_ZIP"

                try:
                    with ZipFile(BytesIO(r.content), "r") as zf:
                        csv_names = [
                            n for n in zf.namelist()
                            if n.lower().endswith(".csv")
                        ]
                        if not csv_names:
                            return day_obj, None, "ZIP_NO_CSV"
                        csv_bytes = zf.read(csv_names[0])
                except Exception as exc:
                    return day_obj, None, f"ZIP_READ_{type(exc).__name__}"

                # Parse only the requested symbol instead of forcing pandas to
                # ingest the entire market-wide UDiFF file. This is both faster
                # and more tolerant of rows that pandas' C parser may reject.
                decoded = None
                for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
                    try:
                        decoded = csv_bytes.decode(enc)
                        break
                    except UnicodeDecodeError:
                        continue
                if decoded is None:
                    return day_obj, None, "UDIFF_DECODE_ERROR"

                try:
                    # Detect delimiter from the header/sample; official UDiFF
                    # is normally comma-delimited.
                    sample = decoded[:8192]
                    try:
                        dialect = csv.Sniffer().sniff(
                            sample, delimiters=",|;\t"
                        )
                        delimiter = dialect.delimiter
                    except csv.Error:
                        delimiter = ","

                    reader = csv.DictReader(
                        StringIO(decoded),
                        delimiter=delimiter,
                    )
                    if not reader.fieldnames:
                        return day_obj, None, "UDIFF_NO_HEADER"

                    header_map = {
                        str(h).strip().upper(): h
                        for h in reader.fieldnames
                        if h is not None
                    }

                    required_upper = {
                        "TCKRSYMB", "OPNPRIC", "HGHPRIC",
                        "LWPRIC", "CLSPRIC", "TTLTRADGVOL"
                    }
                    if not required_upper.issubset(header_map):
                        return day_obj, None, "UDIFF_SCHEMA_MISMATCH"

                    sym_key = header_map["TCKRSYMB"]
                    series_key = header_map.get("SCTYSRS")

                    target = None
                    for rec in reader:
                        rec_symbol = str(rec.get(sym_key, "")).strip().upper()
                        if rec_symbol != symbol:
                            continue
                        if series_key is not None:
                            rec_series = str(
                                rec.get(series_key, "")
                            ).strip().upper()
                            if rec_series != "EQ":
                                continue
                        target = rec
                        break

                    if target is None:
                        return day_obj, None, "SYMBOL_NOT_FOUND"

                    def num(col_upper):
                        val = target.get(header_map[col_upper], "")
                        return pd.to_numeric(val, errors="coerce")

                    row = {
                        "TradeDate": day_obj,
                        "Open": num("OPNPRIC"),
                        "High": num("HGHPRIC"),
                        "Low": num("LWPRIC"),
                        "Close": num("CLSPRIC"),
                        "Volume": num("TTLTRADGVOL"),
                    }

                    if any(
                        pd.isna(row[k])
                        for k in ["Open", "High", "Low", "Close"]
                    ):
                        return day_obj, None, "UDIFF_BAD_OHLC"

                    return day_obj, row, "OK"

                except Exception as exc:
                    return day_obj, None, f"UDIFF_PARSE_{type(exc).__name__}"

            except requests.Timeout:
                return day_obj, None, "TIMEOUT"
            except requests.RequestException:
                return day_obj, None, "NETWORK_ERROR"
            except Exception as exc:
                return day_obj, None, f"ERROR_{type(exc).__name__}"

        rows = []
        completed = 0
        status_counts = {}
        workers = max(1, min(int(NSE_ARCHIVE_WORKERS), 6))

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(fetch_one, d): d
                for d in candidate_days
            }
            for future in as_completed(futures):
                completed += 1
                try:
                    day_obj, row, status = future.result()
                except Exception as exc:
                    day_obj = futures[future]
                    row = None
                    status = f"WORKER_{type(exc).__name__}"

                status_counts[status] = status_counts.get(status, 0) + 1
                if row is not None:
                    rows.append(row)

                if (
                    completed == 1
                    or completed % NSE_PROGRESS_EVERY == 0
                    or completed == total
                ):
                    print(
                        f"  NSE UDiFF progress: {completed}/{total} "
                        f"({completed/total*100:5.1f}%) | "
                        f"sessions found: {len(rows)}"
                    )

        non_ok = {
            k: v for k, v in sorted(status_counts.items())
            if k != "OK" and v
        }
        print(
            f"NSE UDiFF fallback complete: {len(rows)} session(s) found."
        )
        if non_ok:
            print("NSE UDiFF non-OK summary:", non_ok)

        if not rows:
            return pd.DataFrame(
                columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
            )

        out = pd.DataFrame(rows)
        return (
            out.dropna(subset=["TradeDate", "Open", "High", "Low", "Close"])
            .sort_values("TradeDate")
            .drop_duplicates("TradeDate", keep="last")
            .reset_index(drop=True)
        )

    def fetch_nse_daily(self, symbol, start, end):
        symbol = symbol.strip().upper()
        start_d, end_d = as_date(start), as_date(end)

        # Primary: current charting v2 POST API.
        try:
            out = self._fetch_nse_daily_charting_v2(
                symbol, start_d, end_d
            )
            if not out.empty:
                return out
            print(
                "WARNING: NSE Charting v2 daily returned no rows; "
                "switching to official UDiFF bhavcopy."
            )
        except Exception as exc:
            print(
                "WARNING: NSE Charting v2 daily failed "
                f"({type(exc).__name__}: {exc}); "
                "switching to official UDiFF bhavcopy."
            )

        # Fallback: official CM-UDiFF daily ZIP files.
        return self._fetch_nse_daily_from_official_archive(
            symbol, start_d, end_d
        )

    def fetch_nse_intraday(self, symbol, start, end, source_interval_minutes=5):
        """
        NSE intraday via Charting API v2 GET.

        V10 normally requests 5-minute source candles, then constructs exact
        session-anchored 1H/3H bars locally. The adaptive timestamp normalizer
        preserves NSE chart wall-clock milliseconds without an erroneous +05:30
        shift when that is the interpretation that matches the cash session.
        """
        symbol = symbol.strip().upper()
        start_d, end_d = as_date(start), as_date(end)

        try:
            s, token, meta = self._nse_charting_v2_symbol(symbol, reference_date=end_d)
            chart_symbol = str(meta.get("symbol", symbol)).strip()
            chart_type_name = str(meta.get("type", "Equity")).strip() or "Equity"
        except Exception as exc:
            print(
                "WARNING: NSE Charting v2 symbol search failed: "
                f"{type(exc).__name__}: {exc}"
            )
            return pd.DataFrame(
                columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]
            )

        source_interval_minutes = int(source_interval_minutes)
        print(
            f"NSE intraday: Charting API v2 | token={token} | "
            f"source interval={source_interval_minutes}Min | HTTP=GET"
        )

        frames = []
        cursor = start_d
        chunk_no = 0
        total_days = (end_d - start_d).days + 1
        total_chunks = max(
            1,
            (total_days + NSE_INTRADAY_CHUNK_DAYS - 1)
            // NSE_INTRADAY_CHUNK_DAYS
        )

        while cursor <= end_d:
            chunk_no += 1
            chunk_end = min(
                cursor + dt.timedelta(days=NSE_INTRADAY_CHUNK_DAYS - 1),
                end_d,
            )
            start_ts = session_ts(cursor, MARKET_OPEN)
            # Add one second so the requested end boundary is included by APIs
            # that treat toDate as inclusive.
            end_ts = session_ts(chunk_end, MARKET_CLOSE) + pd.Timedelta(seconds=1)

            try:
                raw, used_chart_symbol = self._nse_charting_v2_history_variants(
                    s,
                    symbol,
                    meta,
                    token,
                    "I",
                    source_interval_minutes,
                    start_ts,
                    end_ts,
                )
                norm_rows = 0
                norm_mode = "NO_RAW_DATA"

                if raw is not None and not raw.empty:
                    norm, norm_mode = normalize_nse_charting_intraday(
                        raw,
                        requested_start=start_ts,
                        requested_end=end_ts,
                    )
                    norm_rows = len(norm)
                    if not norm.empty:
                        frames.append(norm)

                print(
                    f"  NSE intraday chunk {chunk_no}/{total_chunks}: "
                    f"{cursor}..{chunk_end} | "
                    f"raw={0 if raw is None else len(raw)} | "
                    f"usable={norm_rows}"
                )
                if raw is not None and not raw.empty:
                    print(f"      timestamp mode: {norm_mode}")
            except Exception as exc:
                print(
                    f"  NSE intraday chunk {chunk_no}/{total_chunks}: "
                    f"{cursor}..{chunk_end} | "
                    f"FAILED {type(exc).__name__}: {exc}"
                )

            cursor = chunk_end + dt.timedelta(days=1)

        if not frames:
            print(
                f"WARNING: NSE Charting v2 returned no usable historical "
                f"intraday OHLC for {symbol} {start_d}..{end_d}. "
                "This can be a retention/access limitation of the NSE "
                "website chart service."
            )
            return pd.DataFrame(
                columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]
            )

        out = pd.concat(frames, ignore_index=True, sort=False)
        out = (
            out.sort_values("Timestamp")
            .drop_duplicates("Timestamp", keep="last")
            .reset_index(drop=True)
        )
        first_ts = out["Timestamp"].min()
        last_ts = out["Timestamp"].max()

        print(
            f"NSE Charting v2 intraday: {len(out):,} usable source candle(s) loaded."
        )
        print(
            f"NSE intraday available range: {first_ts} -> {last_ts}"
        )

        requested_start_ts = session_ts(start_d, MARKET_OPEN)
        if first_ts > requested_start_ts + pd.Timedelta(days=3):
            print(
                "WARNING: NSE public charting did not return the full requested "
                "intraday history. 1H/3H files will contain the AVAILABLE "
                "retained intraday range only; missing older intraday candles "
                "will not be fabricated."
            )

        return out


    # ---------------- BSE ----------------

    def resolve_bse_code(self, symbol_or_code):
        s = str(symbol_or_code).strip().upper()
        if re.fullmatch(r"\d{6}", s):
            return s

        url = "https://api.bseindia.com/Msource/1D/getQouteSearch.aspx"
        r = self.request(
            self.bse,
            "GET",
            url,
            params={"Type": "EQ", "text": s, "flag": "site"},
        )

        codes = re.findall(r"(?<!\d)(\d{6})(?!\d)", r.text)
        if not codes:
            raise ValueError(f"BSE scrip code not found for {s}")
        return codes[0]

    @staticmethod
    def bse_fromdate(start_d):
        x = dt.datetime.combine(start_d, MARKET_OPEN)
        return x.strftime("%m-%d-%Y-%I:%M:%S-%p")

    def fetch_bse_chart(self, code, start, intraday):
        endpoint = "getDatI" if intraday else "getDat"
        url = (
            "https://charting.bseindia.com/charting/"
            f"RestDataProvider.svc/{endpoint}"
        )
        params = {
            "exch": "B",
            "type": "b",
            "mode": "bseL",
            "fromdate": self.bse_fromdate(as_date(start)),
            "scode": code,
        }

        s = requests.Session()
        s.headers.update(self.bse.headers)

        for method in ("POST", "GET"):
            try:
                r = self.request(s, method, url, params=params)
                raw = parse_bse_chart(r.json(), intraday=intraday)
                if not raw.empty:
                    return raw
            except Exception:
                continue

        return pd.DataFrame()

    def fetch_bse_intraday(self, symbol_or_code, start, end):
        code = self.resolve_bse_code(symbol_or_code)
        raw = self.fetch_bse_chart(code, start, intraday=True)
        norm = normalize_intraday_raw(raw)

        if norm.empty:
            print(
                f"WARNING: BSE intraday data unavailable for {code}. "
                "The website chart endpoint may limit historical intraday depth."
            )
            return code, norm

        start_ts = session_ts(as_date(start), MARKET_OPEN)
        end_ts = session_ts(as_date(end), MARKET_CLOSE)

        norm = norm[
            (norm["Timestamp"] >= start_ts)
            & (norm["Timestamp"] < end_ts)
        ].reset_index(drop=True)

        return code, norm

    def fetch_bse_daily(self, symbol_or_code, start, end):
        code = self.resolve_bse_code(symbol_or_code)
        raw = self.fetch_bse_chart(code, start, intraday=False)

        if raw.empty:
            return code, pd.DataFrame(
                columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
            )

        if "Date" in raw.columns:
            raw = raw.rename(columns={"Date": "TradeDate"})

        daily = normalize_daily_raw(raw)
        start_d, end_d = as_date(start), as_date(end)

        if not daily.empty:
            daily = daily[
                daily["TradeDate"].map(lambda d: start_d <= d <= end_d)
            ].reset_index(drop=True)

        return code, daily

    # ---------------- public interface ----------------

    def download_all(self, exchange, symbol, start, end, save_folder=None) -> Dict[str, pd.DataFrame]:
        exchange = exchange.strip().upper()
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("exchange must be NSE or BSE")

        if exchange == "NSE":
            canonical = symbol.strip().upper()

            try:
                daily = self.fetch_nse_daily(canonical, start, end)
            except Exception as exc:
                print(
                    f"WARNING: NSE daily acquisition failed completely: "
                    f"{type(exc).__name__}: {exc}"
                )
                daily = pd.DataFrame(
                    columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
                )

            try:
                intra = self.fetch_nse_intraday(canonical, start, end, 5)
            except Exception as exc:
                print(
                    f"WARNING: NSE intraday acquisition failed: "
                    f"{type(exc).__name__}: {exc}"
                )
                intra = pd.DataFrame(
                    columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]
                )

            d_source = "NSE Charting v2 / official CM-UDiFF bhavcopy"
            i_source = "NSE Charting API v2 GET (5Min source)"

        else:
            try:
                canonical, daily = self.fetch_bse_daily(symbol, start, end)
            except Exception as exc:
                print(
                    f"WARNING: BSE daily acquisition failed: "
                    f"{type(exc).__name__}: {exc}"
                )
                canonical = str(symbol).strip().upper()
                daily = pd.DataFrame(
                    columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]
                )

            try:
                _, intra = self.fetch_bse_intraday(symbol, start, end)
            except Exception as exc:
                print(
                    f"WARNING: BSE intraday acquisition failed: "
                    f"{type(exc).__name__}: {exc}"
                )
                intra = pd.DataFrame(
                    columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]
                )

            d_source = "BSE charting daily"
            i_source = "BSE charting intraday"

        d1 = daily_to_1d(daily, exchange, canonical, d_source)
        frames = {
            "1H": resample_intraday(intra, exchange, canonical, 60, i_source),
            "3H": resample_intraday(intra, exchange, canonical, 180, i_source),
            "1D": d1,
            "1W": aggregate_daily(d1, "1W"),
            "1M": aggregate_daily(d1, "1M"),
        }

        if save_folder:
            self.save(frames, exchange, canonical, save_folder)

        return frames

    @staticmethod
    def save(frames, exchange, symbol, folder):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)

        safe_symbol = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(symbol))

        for tf, df in frames.items():
            out = df.copy()

            # Preserve timezone offset explicitly in CSV text.
            for c in ["Timestamp", "CandleStart", "CandleEnd"]:
                if c in out.columns and not out.empty:
                    out[c] = out[c].map(
                        lambda x: pd.Timestamp(x).isoformat()
                        if pd.notna(x) else ""
                    )

            path = folder / f"{exchange}_{safe_symbol}_{tf}_OHLC.csv"
            out.to_csv(path, index=False)
            print(f"Saved {tf}: {path} | rows={len(df):,}")

# =============================================================================
# $NEOWAVE V10 PERSISTENT AUTONOMOUS INPUT LAYER
# =============================================================================
ENGINE_VERSION = "10.0"
CACHE_SCHEMA_VERSION = "1.0"
RAW_INTRADAY_MINUTES = 5
DEFAULT_INTRADAY_REFRESH_DAYS = 45
DEFAULT_DAILY_REFRESH_DAYS = 10
DEFAULT_CACHE_ROOT = ".neowave_market_cache"
MANIFEST_NAME = "NEOWAVE_INPUT_MANIFEST_V10.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_symbol(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(symbol).strip().upper())


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".building")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _save_daily_cache(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    if not out.empty:
        out["TradeDate"] = out["TradeDate"].map(lambda x: as_date(x).isoformat())
    tmp = path.with_name(path.name + ".building")
    out.to_csv(tmp, index=False, compression="gzip")
    os.replace(tmp, path)


def _load_daily_cache(path: Path) -> pd.DataFrame:
    cols = ["TradeDate", "Open", "High", "Low", "Close", "Volume"]
    if not path.exists():
        return pd.DataFrame(columns=cols)
    try:
        df = pd.read_csv(path, compression="gzip")
    except Exception:
        return pd.DataFrame(columns=cols)
    if df.empty or "TradeDate" not in df.columns:
        return pd.DataFrame(columns=cols)
    df["TradeDate"] = pd.to_datetime(df["TradeDate"], errors="coerce").dt.date
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return (
        df.dropna(subset=["TradeDate", "Open", "High", "Low", "Close"])
        .sort_values("TradeDate")
        .drop_duplicates("TradeDate", keep="last")
        .reset_index(drop=True)
    )


def _save_intraday_cache(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    if not out.empty:
        out["Timestamp"] = out["Timestamp"].map(
            lambda x: pd.Timestamp(x).isoformat() if pd.notna(x) else ""
        )
    tmp = path.with_name(path.name + ".building")
    out.to_csv(tmp, index=False, compression="gzip")
    os.replace(tmp, path)


def _load_intraday_cache(path: Path) -> pd.DataFrame:
    cols = ["Timestamp", "Open", "High", "Low", "Close", "Volume"]
    if not path.exists():
        return pd.DataFrame(columns=cols)
    try:
        df = pd.read_csv(path, compression="gzip")
    except Exception:
        return pd.DataFrame(columns=cols)
    if df.empty or "Timestamp" not in df.columns:
        return pd.DataFrame(columns=cols)
    df["Timestamp"] = df["Timestamp"].map(parse_ts)
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return (
        df.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
        .sort_values("Timestamp")
        .drop_duplicates("Timestamp", keep="last")
        .reset_index(drop=True)
    )


def _merge_daily(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    frames = [x for x in (old, new) if x is not None and not x.empty]
    if not frames:
        return pd.DataFrame(columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"])
    out = pd.concat(frames, ignore_index=True, sort=False)
    out["TradeDate"] = out["TradeDate"].map(as_date)
    return (
        out.sort_values("TradeDate")
        .drop_duplicates("TradeDate", keep="last")
        .reset_index(drop=True)
    )


def _merge_intraday(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    frames = [x for x in (old, new) if x is not None and not x.empty]
    if not frames:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
    out = pd.concat(frames, ignore_index=True, sort=False)
    out["Timestamp"] = out["Timestamp"].map(parse_ts)
    return (
        out.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
        .sort_values("Timestamp")
        .drop_duplicates("Timestamp", keep="last")
        .reset_index(drop=True)
    )


def _daily_fetch_ranges(cache: pd.DataFrame, start_d: dt.date, end_d: dt.date):
    """Historical left-gap + recent refresh/right-gap, without needless full redownload."""
    ranges = []
    if cache is None or cache.empty:
        return [(start_d, end_d)]

    cmin = min(cache["TradeDate"])
    cmax = max(cache["TradeDate"])
    if start_d < cmin:
        ranges.append((start_d, min(end_d, cmin - dt.timedelta(days=1))))

    refresh_start = max(start_d, cmax - dt.timedelta(days=DEFAULT_DAILY_REFRESH_DAYS))
    if refresh_start <= end_d:
        ranges.append((refresh_start, end_d))

    # Collapse overlapping ranges.
    ranges = sorted({(a, b) for a, b in ranges if a <= b})
    if len(ranges) <= 1:
        return ranges
    merged = [list(ranges[0])]
    for a, b in ranges[1:]:
        if a <= merged[-1][1] + dt.timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def _intraday_refresh_range(start_d: dt.date, end_d: dt.date, cache: pd.DataFrame):
    # Public charting is rolling-retention. First run intentionally targets the
    # likely available window instead of wasting hundreds of empty requests.
    rolling_start = max(start_d, end_d - dt.timedelta(days=DEFAULT_INTRADAY_REFRESH_DAYS))
    if cache is None or cache.empty:
        return rolling_start, end_d
    last_cached = pd.Timestamp(cache["Timestamp"].max()).date()
    return max(rolling_start, last_cached - dt.timedelta(days=2)), end_d


def _exclude_developing(frames: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    now = pd.Timestamp.now(tz=IST)
    today = now.date()
    out = {}
    for tf, df in frames.items():
        if df is None or df.empty:
            out[tf] = empty_frame()
            continue
        x = df.copy()
        # Intraday and daily candles have explicit completed CandleEnd.
        if tf in {"1H", "3H", "1D"}:
            x = x[x["CandleEnd"].map(parse_ts) <= now].copy()
        elif tf == "1W":
            # Drop current developing W-FRI period before Friday 15:30.
            week_end = today + dt.timedelta(days=(4 - today.weekday()) % 7)
            if now < session_ts(week_end, MARKET_CLOSE):
                cur_period = pd.Timestamp(today).to_period("W-FRI")
                xperiod = x["CandleStart"].dt.tz_convert(IST).dt.tz_localize(None).dt.to_period("W-FRI")
                x = x[xperiod != cur_period].copy()
        elif tf == "1M":
            month_end = (pd.Timestamp(today) + pd.offsets.MonthEnd(0)).date()
            if now < session_ts(month_end, MARKET_CLOSE):
                cur_period = pd.Timestamp(today).to_period("M")
                xperiod = x["CandleStart"].dt.tz_convert(IST).dt.tz_localize(None).dt.to_period("M")
                x = x[xperiod != cur_period].copy()
        out[tf] = x.reset_index(drop=True)
    return out


def _save_standard_frames(frames, folder: Path, exchange: str, symbol: str):
    folder.mkdir(parents=True, exist_ok=True)
    result = {}
    safe = _safe_symbol(symbol)
    for tf, df in frames.items():
        path = folder / f"{exchange}_{safe}_{tf}_OHLC.csv"
        x = df.copy()
        for c in ["Timestamp", "CandleStart", "CandleEnd"]:
            if c in x.columns and not x.empty:
                x[c] = x[c].map(lambda v: pd.Timestamp(v).isoformat() if pd.notna(v) else "")
        tmp = path.with_name(path.name + ".building")
        x.to_csv(tmp, index=False)
        os.replace(tmp, path)
        result[tf] = path
    return result


def _generate_chart(df: pd.DataFrame, path: Path, title: str) -> Optional[str]:
    if df is None or df.empty:
        return None
    try:
        import matplotlib
        matplotlib.use("Agg", force=True)
        import matplotlib.pyplot as plt
    except Exception:
        return None

    path.parent.mkdir(parents=True, exist_ok=True)
    x = df.copy().sort_values("CandleStart")
    dates = x["CandleStart"].dt.tz_convert(IST).dt.tz_localize(None)

    fig, ax = plt.subplots(figsize=(14, 7))
    ax.plot(dates, pd.to_numeric(x["Close"], errors="coerce"), linewidth=1.25)
    ax.set_title(title)
    ax.set_xlabel("Time")
    ax.set_ylabel("Price")
    ax.grid(True, alpha=0.2)
    fig.autofmt_xdate()
    fig.tight_layout()
    tmp = path.with_name(path.stem + ".building" + path.suffix)
    fig.savefig(tmp, dpi=150, bbox_inches="tight")
    plt.close(fig)
    os.replace(tmp, path)
    return str(path)


def _frame_stats(df: pd.DataFrame, requested_start: dt.date, requested_end: dt.date):
    if df is None or df.empty:
        return {"status": "NO_DATA", "rows": 0, "first": None, "last": None}
    first = pd.Timestamp(df["CandleStart"].min())
    last = pd.Timestamp(df["CandleEnd"].max())
    first_date = first.tz_convert(IST).date()
    last_date = last.tz_convert(IST).date()
    status = "AVAILABLE"
    if first_date > requested_start + dt.timedelta(days=7):
        status = "PARTIAL_RETENTION"
    return {
        "status": status,
        "rows": int(len(df)),
        "first": first.isoformat(),
        "last": last.isoformat(),
        "requested_start": str(requested_start),
        "requested_end": str(requested_end),
        "partial_bars": int(df["IsPartialBar"].fillna(False).astype(bool).sum()) if "IsPartialBar" in df.columns else 0,
    }


class NEOWAVEV10AutonomousInput:
    """Ticker -> exchange data -> persistent cache -> canonical MTF package."""

    def __init__(self, cache_root=DEFAULT_CACHE_ROOT, timeout=REQUEST_TIMEOUT):
        self.cache_root = Path(cache_root)
        self.downloader = ExchangeOHLCDownloader(timeout=timeout)

    def prepare(self, exchange, symbol, start, end, output_dir=None, generate_charts=True):
        exchange = str(exchange).strip().upper()
        symbol = str(symbol).strip().upper()
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("exchange must be NSE or BSE")
        start_d, end_d = as_date(start), as_date(end)
        if start_d > end_d:
            raise ValueError("start must be <= end")

        safe = _safe_symbol(symbol)
        cache_dir = self.cache_root / exchange / safe
        cache_dir.mkdir(parents=True, exist_ok=True)
        daily_path = cache_dir / "daily_raw.csv.gz"
        intra_path = cache_dir / "intraday_5m_raw.csv.gz"
        canonical_dir = Path(output_dir) if output_dir else cache_dir / "canonical"
        charts_dir = cache_dir / "charts"

        daily_cache = _load_daily_cache(daily_path)
        intra_cache = _load_intraday_cache(intra_path)
        events = []
        warnings = []
        canonical_symbol = symbol

        # ---------------- Daily ----------------
        for a, b in _daily_fetch_ranges(daily_cache, start_d, end_d):
            try:
                if exchange == "NSE":
                    incoming = self.downloader.fetch_nse_daily(symbol, a, b)
                else:
                    canonical_symbol, incoming = self.downloader.fetch_bse_daily(symbol, a, b)
                daily_cache = _merge_daily(daily_cache, incoming)
                events.append({"layer": "daily", "range": [str(a), str(b)], "rows": int(len(incoming)), "status": "OK"})
            except Exception as exc:
                events.append({"layer": "daily", "range": [str(a), str(b)], "rows": 0, "status": f"FAILED:{type(exc).__name__}:{exc}"})

        if not daily_cache.empty:
            _save_daily_cache(daily_cache, daily_path)

        # ---------------- Intraday rolling refresh ----------------
        ia, ib = _intraday_refresh_range(start_d, end_d, intra_cache)
        try:
            if exchange == "NSE":
                incoming_i = self.downloader.fetch_nse_intraday(symbol, ia, ib, RAW_INTRADAY_MINUTES)
            else:
                canonical_symbol, incoming_i = self.downloader.fetch_bse_intraday(symbol, ia, ib)
            intra_cache = _merge_intraday(intra_cache, incoming_i)
            events.append({"layer": "intraday", "range": [str(ia), str(ib)], "rows": int(len(incoming_i)), "status": "OK"})
        except Exception as exc:
            events.append({"layer": "intraday", "range": [str(ia), str(ib)], "rows": 0, "status": f"FAILED:{type(exc).__name__}:{exc}"})

        if not intra_cache.empty:
            _save_intraday_cache(intra_cache, intra_path)

        # ---------------- Requested canonical subset ----------------
        if not daily_cache.empty:
            daily_req = daily_cache[daily_cache["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy()
        else:
            daily_req = daily_cache

        if not intra_cache.empty:
            s_ts = session_ts(start_d, MARKET_OPEN)
            e_ts = session_ts(end_d, MARKET_CLOSE) + pd.Timedelta(seconds=1)
            intra_req = intra_cache[(intra_cache["Timestamp"] >= s_ts) & (intra_cache["Timestamp"] < e_ts)].copy()
        else:
            intra_req = intra_cache

        d_source = f"{exchange} exchange-native daily + persistent cache"
        i_source = f"{exchange} exchange-native {RAW_INTRADAY_MINUTES}m + persistent cache"
        d1 = daily_to_1d(daily_req, exchange, canonical_symbol, d_source)
        frames = {
            "1H": resample_intraday(intra_req, exchange, canonical_symbol, 60, i_source),
            "3H": resample_intraday(intra_req, exchange, canonical_symbol, 180, i_source),
            "1D": d1,
            "1W": aggregate_daily(d1, "1W"),
            "1M": aggregate_daily(d1, "1M"),
        }
        frames = _exclude_developing(frames)
        paths = _save_standard_frames(frames, canonical_dir, exchange, canonical_symbol)

        # ---------------- Internal canonical charts ----------------
        charts = {}
        if generate_charts:
            for tf in ("1M", "1W", "1D", "3H", "1H"):
                p = charts_dir / f"{exchange}_{_safe_symbol(canonical_symbol)}_{tf}_CANONICAL.png"
                made = _generate_chart(frames[tf], p, f"{exchange}:{canonical_symbol} | {tf} | $NEOWAVE canonical OHLC")
                if made:
                    charts[tf] = {"path": made, "sha256": sha256_file(Path(made))}

        tf_stats = {tf: _frame_stats(df, start_d, end_d) for tf, df in frames.items()}
        if any(tf_stats[x]["status"] == "PARTIAL_RETENTION" for x in ("1H", "3H")):
            warnings.append(
                "Intraday history is retention-limited. Older cached candles are preserved; missing older intraday OHLC is never fabricated from daily data."
            )

        canonical_files = {
            tf: {"path": str(p), "sha256": sha256_file(p), "rows": int(len(frames[tf]))}
            for tf, p in paths.items()
        }
        status = "READY"
        if frames["1D"].empty:
            status = "BLOCKED_NO_DAILY_DATA"
        elif frames["1H"].empty or frames["3H"].empty:
            status = "READY_WITH_INTRADAY_GAP"

        manifest = {
            "engine": "$NEOWAVE_AUTONOMOUS_INPUT_V10",
            "engine_version": ENGINE_VERSION,
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "status": status,
            "instrument": {"exchange": exchange, "symbol": canonical_symbol, "currency": "INR"},
            "requested_range": {"start": str(start_d), "end": str(end_d)},
            "normal_input_contract": {
                "ticker_required": True,
                "manual_ohlc_upload_required": False,
                "manual_chart_upload_required": False,
                "manual_inputs_role": "OPTIONAL_OVERRIDE_OR_RECONCILIATION_ONLY",
            },
            "source_policy": {
                "primary": "official exchange website/chart/report data",
                "secondary": "persistent exchange-derived cache",
                "fabricate_missing_intraday": False,
            },
            "cache": {
                "root": str(cache_dir),
                "daily_raw": str(daily_path),
                "intraday_raw": str(intra_path),
                "intraday_base_interval_minutes": RAW_INTRADAY_MINUTES,
                "rolling_refresh_days": DEFAULT_INTRADAY_REFRESH_DAYS,
                "preserve_older_cached_intraday": True,
            },
            "timeframes": tf_stats,
            "canonical_files": canonical_files,
            "generated_charts": charts,
            "source_events": events,
            "warnings": warnings,
        }

        manifest_path = cache_dir / MANIFEST_NAME
        _atomic_text(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False))
        manifest["manifest_path"] = str(manifest_path)
        manifest["manifest_sha256"] = sha256_file(manifest_path)
        return manifest, frames


def _print_v10_summary(manifest, frames):
    print("\n" + "=" * 96)
    print("$NEOWAVE V10 AUTONOMOUS INPUT SUMMARY")
    print("=" * 96)
    print(f"Status: {manifest['status']}")
    print(f"Instrument: {manifest['instrument']['exchange']}:{manifest['instrument']['symbol']}")
    for tf in ("1H", "3H", "1D", "1W", "1M"):
        df = frames[tf]
        st = manifest["timeframes"][tf]
        if df.empty:
            print(f"{tf:>3}: NO DATA | {st['status']}")
        else:
            print(
                f"{tf:>3}: {len(df):>7,} bars | {st['first']} -> {st['last']} | "
                f"partial={st['partial_bars']} | {st['status']}"
            )
    print(f"Manifest: {manifest['manifest_path']}")
    if manifest.get("warnings"):
        print("Warnings:")
        for w in manifest["warnings"]:
            print(f"  - {w}")


def _run_self_test():
    # No network. Validate session anchoring, cache merge, and timestamp semantics.
    print("Running V10 offline self-test...")
    s = pd.Timestamp("2026-08-03 09:15", tz=IST)
    true_ist = pd.date_range("2026-08-03 09:15", periods=6, freq="5min", tz=IST)
    raw = pd.DataFrame({
        "time": (true_ist.tz_convert("UTC").astype("int64") // 1_000_000).astype("int64"),
        "open": np.arange(6) + 100,
        "high": np.arange(6) + 101,
        "low": np.arange(6) + 99,
        "close": np.arange(6) + 100.5,
        "volume": np.arange(6) + 1000,
    })
    norm, mode = normalize_nse_charting_intraday(raw, s, s + pd.Timedelta(minutes=31))
    assert len(norm) == 6, (len(norm), mode)
    bars = resample_intraday(norm, "NSE", "TEST", 60, "self-test")
    assert len(bars) == 1
    assert bars.iloc[0]["CandleStart"] == s
    d_old = pd.DataFrame([{ "TradeDate": dt.date(2026,8,1), "Open":1,"High":2,"Low":0.5,"Close":1.5,"Volume":10 }])
    d_new = pd.DataFrame([{ "TradeDate": dt.date(2026,8,1), "Open":2,"High":3,"Low":1,"Close":2.5,"Volume":20 }])
    dm = _merge_daily(d_old, d_new)
    assert len(dm) == 1 and float(dm.iloc[0]["Close"]) == 2.5
    print("Self-test PASS")


def _interactive_defaults():
    today = pd.Timestamp.now(tz=IST).date()
    try:
        start = today.replace(year=today.year - 5)
    except ValueError:
        start = today - dt.timedelta(days=365 * 5)
    return start, today


def main():
    ap = argparse.ArgumentParser(
        description="$NEOWAVE V10 complete autonomous NSE/BSE input engine"
    )
    ap.add_argument("--exchange", choices=["NSE", "BSE", "nse", "bse"])
    ap.add_argument("--symbol")
    ap.add_argument("--start", help="YYYY-MM-DD")
    ap.add_argument("--end", help="YYYY-MM-DD")
    ap.add_argument("--cache-root", default=DEFAULT_CACHE_ROOT)
    ap.add_argument("--output-dir")
    ap.add_argument("--no-charts", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        _run_self_test()
        return

    dstart, dend = _interactive_defaults()
    exchange = (args.exchange or input("Exchange (NSE/BSE) [NSE]: ").strip() or "NSE").upper()
    symbol = args.symbol or input(f"{exchange} symbol/scrip code: ").strip()
    if not symbol:
        raise SystemExit("Symbol is required.")
    start = args.start or input(f"Start date YYYY-MM-DD [{dstart}]: ").strip() or str(dstart)
    end = args.end or input(f"End date YYYY-MM-DD [{dend}]: ").strip() or str(dend)

    print("\n" + "=" * 96)
    print("$NEOWAVE V10 COMPLETE AUTONOMOUS MARKET-DATA ENGINE")
    print("=" * 96)
    print("Input contract: ticker/exchange only; OHLC and chart upload are optional.")
    print(f"Timeframes: 1H, 3H, 1D, 1W, 1M | Intraday source target: {RAW_INTRADAY_MINUTES}m")
    print(f"Timezone: {IST_LABEL} | Cash session: 09:15-15:30")
    print(f"Persistent cache: {Path(args.cache_root).resolve()}")

    engine = NEOWAVEV10AutonomousInput(args.cache_root)
    manifest, frames = engine.prepare(
        exchange, symbol, start, end,
        output_dir=args.output_dir,
        generate_charts=not args.no_charts,
    )
    _print_v10_summary(manifest, frames)

    if os.name == "nt" and not any(v is not None for v in (args.exchange, args.symbol, args.start, args.end)):
        try:
            input("\nPress ENTER to close...")
        except EOFError:
            pass


if __name__ == "__main__":
    main()
