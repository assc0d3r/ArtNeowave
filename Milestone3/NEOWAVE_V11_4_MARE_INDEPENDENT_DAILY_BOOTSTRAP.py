#!/usr/bin/env python3
"""
$NEOWAVE V11.2 MARE OpenChart
=====================
Multi-Route Acquisition & Recovery Engine layered on top of the V10 autonomous
NSE/BSE input engine.

Design goals
------------
1. Preserve V10 as the official-exchange primary route and cache authority.
2. Detect incomplete intraday coverage and recover only missing/needed segments.
3. Use alternate NSE-family transport (OpenChart) before independent broker recovery (Upstox V3, Angel One).
4. Reconcile recovered intraday candles against official-exchange daily OHLC before acceptance.
5. Preserve per-candle provenance and immutable raw provider observations.
6. Never infer/synthesize 1H/3H from 1D candles.
7. Keep the canonical handoff compatible with the existing NEOWAVE structural pipeline.

Environment variables (optional secondary routes)
-------------------------------------------------
UPSTOX_ACCESS_TOKEN     Upstox bearer token. If omitted, the adapter also tries the
                        documented public historical endpoint without Authorization;
                        if rejected, the route is marked unavailable.
ANGEL_API_KEY           SmartAPI API key
ANGEL_JWT_TOKEN         SmartAPI JWT/bearer token
ANGEL_SYMBOL_TOKEN      SmartAPI numeric symbol token for the requested NSE instrument
ANGEL_CLIENT_LOCAL_IP   Optional, defaults 127.0.0.1
ANGEL_CLIENT_PUBLIC_IP  Optional, defaults 127.0.0.1
ANGEL_MAC_ADDRESS       Optional, defaults 00:00:00:00:00:00

Usage
-----
python NEOWAVE_V11_MARE.py --exchange NSE --symbol AETHER \
  --start 2022-01-01 --end 2026-09-08 --cache-root .neowave_market_cache

This module intentionally does not embed secrets and does not automate broker login/TOTP.
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import importlib.util
import json
import os
import sys
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
V10_PATH = HERE / "NEOWAVE_V10_COMPLETE_AUTONOMOUS.py"
BOOTSTRAP_HELPER_PATH = HERE / "NEOWAVE_V11_4_BOOTSTRAP_HELPER.py"
if not V10_PATH.exists():
    raise RuntimeError(f"Required V10 engine missing: {V10_PATH}")

_spec = importlib.util.spec_from_file_location("neowave_v10", V10_PATH)
V10 = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(V10)

ENGINE_VERSION = "11.4-MARE-INDEPENDENT-DAILY-BOOTSTRAP"
MARE_SCHEMA_VERSION = "MARE-1.4-INDEPENDENT-DAILY-BOOTSTRAP"
DEFAULT_TICK_SIZE = 0.05
DEFAULT_PRICE_TICKS_TOLERANCE = 1
DEFAULT_VOLUME_REL_TOLERANCE = 0.02
DEFAULT_BREAKER_THRESHOLD = 2
DEFAULT_BREAKER_COOLDOWN_SECONDS = 900
DEFAULT_HTTP_TIMEOUT = 6
DEFAULT_PRIMARY_PREFLIGHT_BUDGET = 8
DEFAULT_GLOBAL_RECOVERY_BUDGET = 35
DEFAULT_IDENTITY_BOOTSTRAP_BUDGET = 5
DEFAULT_DAILY_BOOTSTRAP_CHUNK_BUDGET = 7
DEFAULT_DAILY_BOOTSTRAP_TOTAL_BUDGET = 14
DEFAULT_DAILY_BOOTSTRAP_CHUNK_DAYS = 90
DEFAULT_DAILY_BOOTSTRAP_MAX_CHUNKS = 2
DEFAULT_OPENCHART_TIMEOUT = 6
DEFAULT_INDEPENDENT_DAILY_BUDGET = 8
INDEPENDENT_DAILY_PRIORITY = 80
INDEPENDENT_DAILY_SOURCE = "YAHOO_FINANCE_DAILY"
INDEPENDENT_DAILY_SOURCE_FAMILY = "YAHOO_FINANCE"
OPENCHART_SOURCE_FAMILY = "NSE_CHARTING"
PROVENANCE_COLUMNS = [
    "Timestamp", "Open", "High", "Low", "Close", "Volume",
    "Source", "SourcePriority", "SourceInstrumentID", "FetchedAt",
    "ValidationState", "NSEDailyReconciled", "OriginalHash",
    "SourceFamily", "Transport", "IndependentSource",
]


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def json_sha256(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _safe_symbol(s: str) -> str:
    return V10._safe_symbol(str(s).strip().upper())


def _atomic_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _atomic_parquet_or_csv(df: pd.DataFrame, path_base: Path) -> str:
    """Prefer parquet, fall back to gzipped CSV without adding a hard pyarrow dependency."""
    path_base.parent.mkdir(parents=True, exist_ok=True)
    parquet = path_base.with_suffix(".parquet")
    try:
        df.to_parquet(parquet, index=False)
        return str(parquet)
    except Exception:
        csvp = path_base.with_suffix(".csv.gz")
        df.to_csv(csvp, index=False, compression="gzip")
        return str(csvp)


@dataclasses.dataclass
class CircuitBreaker:
    name: str
    threshold: int = DEFAULT_BREAKER_THRESHOLD
    cooldown_seconds: int = DEFAULT_BREAKER_COOLDOWN_SECONDS
    failures: int = 0
    opened_at: Optional[float] = None
    last_error: Optional[str] = None

    def allow(self) -> bool:
        if self.opened_at is None:
            return True
        if time.time() - self.opened_at >= self.cooldown_seconds:
            # half-open probe
            return True
        return False

    def success(self) -> None:
        self.failures = 0
        self.opened_at = None
        self.last_error = None

    def failure(self, exc: Exception) -> None:
        self.failures += 1
        self.last_error = f"{type(exc).__name__}: {exc}"
        if self.failures >= self.threshold:
            self.opened_at = time.time()

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "CLOSED"
        if time.time() - self.opened_at >= self.cooldown_seconds:
            return "HALF_OPEN"
        return "OPEN"

    def snapshot(self) -> dict:
        return {
            "name": self.name,
            "state": self.state,
            "failures": self.failures,
            "last_error": self.last_error,
            "cooldown_seconds": self.cooldown_seconds,
        }


class AcquisitionLedger:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: dict) -> None:
        event = {"ts_utc": utc_now_iso(), **event}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")


class OpenChartNSEAdapter:
    """Alternate transport for the NSE Charting source family.

    Uses the public request shape implemented by marketcalls/openchart.  If the
    `openchart` package is installed, it is used first.  Otherwise an embedded
    compatible transport is used so MARE does not gain a hard runtime dependency.

    IMPORTANT: OpenChart is NOT an independent market-data authority.  It belongs
    to source family NSE_CHARTING and must never count as independent consensus
    against the native NSE Charting adapter.
    """
    name = "OPENCHART_NSE"
    priority = 98
    source_family = OPENCHART_SOURCE_FAMILY
    transport = "OPENCHART"
    independent_source = False
    search_url = "https://charting.nseindia.com/v1/exchanges/symbolsDynamic"
    historical_url = "https://charting.nseindia.com/v1/charts/symbolHistoricalData"

    def __init__(self, timeout=DEFAULT_OPENCHART_TIMEOUT):
        self.timeout = min(float(timeout), float(DEFAULT_OPENCHART_TIMEOUT))
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/json",
            "Origin": "https://charting.nseindia.com",
            "Referer": "https://charting.nseindia.com/",
        })
        self._cookies_warmed = False
        try:
            from openchart import NSEData  # type: ignore
            self._client = NSEData()
        except Exception:
            self._client = None

    def _warm(self):
        if self._cookies_warmed:
            return
        try:
            self.session.get("https://www.nseindia.com", timeout=self.timeout)
        except requests.RequestException:
            pass
        self._cookies_warmed = True

    @staticmethod
    def _normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=["Timestamp","Open","High","Low","Close","Volume"])
        x = df.copy().reset_index()
        # OpenChart may return Timestamp as index; preserve only canonical columns.
        if "Timestamp" not in x.columns:
            for c in x.columns:
                if str(c).lower() in ("timestamp", "time", "datetime", "date"):
                    x = x.rename(columns={c:"Timestamp"}); break
        rename={c:c.title() for c in x.columns if str(c).lower() in {"open","high","low","close","volume"}}
        x=x.rename(columns=rename)
        req=["Timestamp","Open","High","Low","Close"]
        if any(c not in x.columns for c in req):
            raise RuntimeError(f"OpenChart frame missing canonical columns: {list(x.columns)}")
        if "Volume" not in x.columns: x["Volume"]=0
        ts=pd.to_datetime(x["Timestamp"], errors="coerce")
        # Upstream OpenChart drops timezone after UTC conversion.  Detect the common
        # UTC-looking intraday clock and convert it back to IST.  Daily reconciliation
        # remains the final authority and rejects an incorrect interpretation.
        if getattr(ts.dt, "tz", None) is not None:
            ts=ts.dt.tz_convert(V10.IST)
        else:
            valid=ts.dropna()
            median_hour=float(valid.dt.hour.median()) if not valid.empty else 9.0
            if median_hour < 8.0:  # typical NSE session appears 03:45-10:00 in UTC
                ts=ts.dt.tz_localize("UTC").dt.tz_convert(V10.IST)
            else:
                ts=ts.dt.tz_localize(V10.IST)
        x["Timestamp"]=ts
        for c in ["Open","High","Low","Close","Volume"]:
            x[c]=pd.to_numeric(x[c], errors="coerce")
        x=x.dropna(subset=["Timestamp","Open","High","Low","Close"])
        # Keep only NSE cash-session candles.  Daily reconciliation additionally checks OHLC.
        tod=x["Timestamp"].dt.tz_convert(V10.IST).dt.time
        x=x[(tod >= V10.MARKET_OPEN) & (tod < V10.MARKET_CLOSE)]
        return x[["Timestamp","Open","High","Low","Close","Volume"]].sort_values("Timestamp").drop_duplicates("Timestamp", keep="last").reset_index(drop=True)

    def _search_embedded(self, symbol: str) -> dict:
        self._warm()
        r=self.session.post(self.search_url, json={"symbol":symbol, "segment":"EQ"}, timeout=self.timeout)
        r.raise_for_status(); js=r.json(); data=js.get("data") or []
        if not js.get("status") or not data:
            raise RuntimeError(f"OpenChart search returned no EQ match for {symbol}")
        su=symbol.upper(); exact=None
        for row in data:
            rs=str(row.get("symbol","")).upper()
            if rs==su or rs==f"{su}-EQ": exact=row; break
        if exact is None:
            # Do not silently select a lexical first result; this avoids the class of
            # symbol-misresolution reported by OpenChart users.
            raise RuntimeError(f"OpenChart search had no exact {su}/ {su}-EQ match")
        return exact

    def _fetch_embedded(self, token: str, symbol: str, symbol_type: str, start: dt.date, end: dt.date) -> pd.DataFrame:
        self._warm()
        # Match upstream OpenChart request shape.  Use local-midnight timestamps with
        # explicit timezone to avoid host-timezone ambiguity.
        st=pd.Timestamp(start, tz=V10.IST).to_pydatetime(); en=(pd.Timestamp(end, tz=V10.IST)+pd.Timedelta(hours=23,minutes=59,seconds=59)).to_pydatetime()
        payload={"token":str(token), "fromDate":int(st.timestamp()), "toDate":int(en.timestamp()),
                 "symbol":symbol, "symbolType":symbol_type, "chartType":"I", "timeInterval":5}
        r=self.session.post(self.historical_url, json=payload, timeout=self.timeout)
        r.raise_for_status(); js=r.json(); data=js.get("data") or []
        if not js.get("status") or not data:
            return pd.DataFrame(columns=["Timestamp","Open","High","Low","Close","Volume"])
        raw=pd.DataFrame(data).rename(columns={"time":"Timestamp","open":"Open","high":"High","low":"Low","close":"Close","volume":"Volume"})
        if "Timestamp" in raw.columns and pd.api.types.is_numeric_dtype(raw["Timestamp"]):
            raw["Timestamp"]=pd.to_datetime(raw["Timestamp"], unit="ms", errors="coerce", utc=True)
        return self._normalize_frame(raw)

    def resolve(self, symbol: str) -> dict:
        if self._client is not None:
            try:
                df=self._client.search(symbol, "EQ")
                if df is not None and not df.empty:
                    su=symbol.upper(); m=df[df["symbol"].astype(str).str.upper().isin([su, f"{su}-EQ"])]
                    if not m.empty: return m.iloc[0].to_dict()
            except Exception:
                pass
        return self._search_embedded(symbol)

    def fetch_5m(self, symbol: str, start: dt.date, end: dt.date, token: Optional[str]=None) -> Tuple[pd.DataFrame, str, str]:
        """Return (candles, instrument_id, mode). Direct-token path is preferred."""
        resolved_symbol=f"{symbol.upper()}-EQ"; symbol_type="Equity"
        if token:
            iid=f"NSE:{resolved_symbol}:token={token}"
            if self._client is not None:
                try:
                    df=self._client.historical_direct(str(token), resolved_symbol, symbol_type,
                        start=pd.Timestamp(start).to_pydatetime(), end=pd.Timestamp(end)+pd.Timedelta(hours=23,minutes=59), interval="5m")
                    return self._normalize_frame(df), iid, "LIBRARY_DIRECT_TOKEN"
                except Exception:
                    pass
            return self._fetch_embedded(str(token), resolved_symbol, symbol_type, start, end), iid, "EMBEDDED_DIRECT_TOKEN"
        info=self.resolve(symbol)
        token=str(info.get("scripcode") or info.get("token") or "")
        if not token: raise RuntimeError("OpenChart exact symbol resolved without scripcode/token")
        resolved_symbol=str(info.get("symbol") or resolved_symbol)
        symbol_type=str(info.get("type") or symbol_type)
        iid=f"NSE:{resolved_symbol}:token={token}"
        # Once search resolves token, use direct fetch to reduce repeated symbol ambiguity.
        if self._client is not None:
            try:
                df=self._client.historical_direct(token, resolved_symbol, symbol_type,
                    start=pd.Timestamp(start).to_pydatetime(), end=(pd.Timestamp(end)+pd.Timedelta(hours=23,minutes=59)).to_pydatetime(), interval="5m")
                return self._normalize_frame(df), iid, "LIBRARY_SEARCH_THEN_DIRECT"
            except Exception:
                pass
        return self._fetch_embedded(token, resolved_symbol, symbol_type, start, end), iid, "EMBEDDED_SEARCH_THEN_DIRECT"


class UpstoxV3Adapter:
    name = "UPSTOX_V3"
    priority = 90
    base = "https://api.upstox.com/v3/historical-candle"

    def __init__(self, timeout=DEFAULT_HTTP_TIMEOUT, access_token: Optional[str] = None):
        self.timeout = timeout
        self.access_token = access_token or os.getenv("UPSTOX_ACCESS_TOKEN")
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json", "User-Agent": "NEOWAVE-MARE/1.0"})
        if self.access_token:
            self.session.headers["Authorization"] = f"Bearer {self.access_token}"

    @staticmethod
    def instrument_key(exchange: str, isin: str) -> str:
        if exchange.upper() != "NSE":
            raise ValueError("Upstox V3 adapter currently configured for NSE cash equities only")
        if not isin:
            raise ValueError("ISIN required for Upstox instrument key")
        return f"NSE_EQ|{isin.strip().upper()}"

    def fetch_5m(self, instrument_key: str, start: dt.date, end: dt.date) -> pd.DataFrame:
        # Upstox V3 limit for <=15-minute candles is one month. Use conservative 28-day chunks.
        frames: List[pd.DataFrame] = []
        cursor = start
        while cursor <= end:
            chunk_end = min(cursor + dt.timedelta(days=27), end)
            enc = quote(instrument_key, safe="")
            url = f"{self.base}/{enc}/minutes/5/{chunk_end.isoformat()}/{cursor.isoformat()}"
            r = self.session.get(url, timeout=self.timeout)
            if r.status_code != 200:
                raise RuntimeError(f"Upstox HTTP {r.status_code}: {r.text[:300]}")
            js = r.json()
            candles = ((js.get("data") or {}).get("candles") or [])
            if candles:
                rows = []
                for c in candles:
                    if len(c) < 6:
                        continue
                    rows.append(c[:6])
                if rows:
                    df = pd.DataFrame(rows, columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
                    frames.append(df)
            cursor = chunk_end + dt.timedelta(days=1)
        if not frames:
            return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
        out = pd.concat(frames, ignore_index=True)
        out["Timestamp"] = pd.to_datetime(out["Timestamp"], errors="coerce", utc=True).dt.tz_convert(V10.IST)
        for c in ["Open", "High", "Low", "Close", "Volume"]:
            out[c] = pd.to_numeric(out[c], errors="coerce")
        out = out.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
        out = out.sort_values("Timestamp").drop_duplicates("Timestamp", keep="last").reset_index(drop=True)
        return out


class AngelSmartAPIAdapter:
    name = "ANGEL_SMARTAPI"
    priority = 85
    endpoint = "https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getCandleData"

    def __init__(self, timeout=DEFAULT_HTTP_TIMEOUT):
        self.timeout = timeout
        self.api_key = os.getenv("ANGEL_API_KEY")
        self.jwt = os.getenv("ANGEL_JWT_TOKEN")
        self.symbol_token = os.getenv("ANGEL_SYMBOL_TOKEN")

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.jwt and self.symbol_token)

    def fetch_5m(self, symbol: str, start: dt.date, end: dt.date) -> pd.DataFrame:
        if not self.configured:
            raise RuntimeError("Angel route not configured: ANGEL_API_KEY, ANGEL_JWT_TOKEN, ANGEL_SYMBOL_TOKEN required")
        headers = {
            "Authorization": f"Bearer {self.jwt}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": os.getenv("ANGEL_CLIENT_LOCAL_IP", "127.0.0.1"),
            "X-ClientPublicIP": os.getenv("ANGEL_CLIENT_PUBLIC_IP", "127.0.0.1"),
            "X-MACAddress": os.getenv("ANGEL_MAC_ADDRESS", "00:00:00:00:00:00"),
            "X-PrivateKey": self.api_key,
        }
        frames = []
        cursor = start
        # SmartAPI docs allow up to 100 days for FIVE_MINUTE; use 90-day chunks.
        while cursor <= end:
            chunk_end = min(cursor + dt.timedelta(days=89), end)
            payload = {
                "exchange": "NSE",
                "symboltoken": str(self.symbol_token),
                "interval": "FIVE_MINUTE",
                "fromdate": f"{cursor.isoformat()} 09:15",
                "todate": f"{chunk_end.isoformat()} 15:30",
            }
            r = requests.post(self.endpoint, headers=headers, json=payload, timeout=self.timeout)
            if r.status_code != 200:
                raise RuntimeError(f"Angel HTTP {r.status_code}: {r.text[:300]}")
            js = r.json()
            if not js.get("status", False):
                raise RuntimeError(f"Angel API error: {js.get('message') or js}")
            data = js.get("data") or []
            if data:
                # [timestamp, open, high, low, close, volume]
                frames.append(pd.DataFrame(data, columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]))
            cursor = chunk_end + dt.timedelta(days=1)
        if not frames:
            return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"])
        out = pd.concat(frames, ignore_index=True)
        ts = pd.to_datetime(out["Timestamp"], errors="coerce")
        if getattr(ts.dt, "tz", None) is None:
            ts = ts.dt.tz_localize(V10.IST)
        else:
            ts = ts.dt.tz_convert(V10.IST)
        out["Timestamp"] = ts
        for c in ["Open", "High", "Low", "Close", "Volume"]:
            out[c] = pd.to_numeric(out[c], errors="coerce")
        return out.dropna(subset=["Timestamp", "Open", "High", "Low", "Close"]).sort_values("Timestamp").drop_duplicates("Timestamp", keep="last").reset_index(drop=True)


def _daily_anchor_map(daily_df: pd.DataFrame) -> Dict[dt.date, dict]:
    if daily_df is None or daily_df.empty:
        return {}
    df = daily_df.copy()
    date_col = "TradeDate" if "TradeDate" in df.columns else ("Date" if "Date" in df.columns else None)
    if date_col is None:
        return {}
    out = {}
    for _, r in df.iterrows():
        d = r[date_col]
        if isinstance(d, pd.Timestamp):
            d = d.date()
        elif isinstance(d, str):
            d = pd.to_datetime(d).date()
        out[d] = {
            "Open": float(r["Open"]), "High": float(r["High"]), "Low": float(r["Low"]), "Close": float(r["Close"]),
            "Volume": None if pd.isna(r.get("Volume")) else float(r.get("Volume")),
        }
    return out


def reconcile_intraday_to_daily(
    intraday: pd.DataFrame,
    daily_anchor: pd.DataFrame,
    tick_size: float = DEFAULT_TICK_SIZE,
    price_ticks_tolerance: int = DEFAULT_PRICE_TICKS_TOLERANCE,
    volume_rel_tolerance: float = DEFAULT_VOLUME_REL_TOLERANCE,
) -> Tuple[pd.DataFrame, List[dict]]:
    """Accept only sessions whose reconstructed OHLC matches the official daily anchor."""
    if intraday.empty:
        return intraday.copy(), []
    anchors = _daily_anchor_map(daily_anchor)
    x = intraday.copy()
    x["SessionDate"] = x["Timestamp"].dt.tz_convert(V10.IST).dt.date
    accepted = []
    ledger = []
    price_tol = tick_size * price_ticks_tolerance + 1e-9
    for d, g in x.groupby("SessionDate", sort=True):
        anchor = anchors.get(d)
        if anchor is None:
            ledger.append({"date": str(d), "state": "NO_NSE_DAILY_ANCHOR", "accepted": False})
            continue
        g = g.sort_values("Timestamp")
        recon = {
            "Open": float(g.iloc[0]["Open"]),
            "High": float(g["High"].max()),
            "Low": float(g["Low"].min()),
            "Close": float(g.iloc[-1]["Close"]),
            "Volume": float(g["Volume"].fillna(0).sum()),
        }
        deltas = {k: abs(recon[k] - anchor[k]) for k in ("Open", "High", "Low", "Close")}
        price_ok = all(v <= price_tol for v in deltas.values())
        volume_state = "UNTESTED"
        volume_ok = True
        if anchor.get("Volume") not in (None, 0):
            rel = abs(recon["Volume"] - anchor["Volume"]) / max(anchor["Volume"], 1.0)
            volume_ok = rel <= volume_rel_tolerance
            volume_state = "MATCH" if volume_ok else "MINOR_OR_MATERIAL_VARIANCE"
        state = "EXACT_OR_TICK_TOLERANCE_MATCH" if price_ok else "MATERIAL_PRICE_MISMATCH"
        ledger.append({
            "date": str(d), "state": state, "accepted": bool(price_ok),
            "price_deltas": deltas, "price_tolerance": price_tol,
            "volume_state": volume_state, "volume_accepted": bool(volume_ok),
            "reconstructed": recon, "nse_daily": anchor,
        })
        if price_ok:
            accepted.append(g.drop(columns=["SessionDate"]))
    if not accepted:
        return pd.DataFrame(columns=intraday.columns), ledger
    return pd.concat(accepted, ignore_index=True).sort_values("Timestamp").drop_duplicates("Timestamp", keep="last"), ledger


def add_provenance(df: pd.DataFrame, source: str, priority: int, instrument_id: str, validation_state="PENDING", source_family: Optional[str]=None, transport: Optional[str]=None, independent_source: Optional[bool]=None) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=PROVENANCE_COLUMNS)
    out = df.copy()
    out["Source"] = source
    out["SourcePriority"] = priority
    out["SourceInstrumentID"] = instrument_id
    out["FetchedAt"] = utc_now_iso()
    out["ValidationState"] = validation_state
    out["NSEDailyReconciled"] = validation_state.startswith("NSE_DAILY_")
    hashes = []
    for _, r in out.iterrows():
        payload = [str(r.get(c, "")) for c in ["Timestamp", "Open", "High", "Low", "Close", "Volume", "Source", "SourceInstrumentID"]]
        hashes.append(hashlib.sha256("|".join(payload).encode()).hexdigest())
    out["OriginalHash"] = hashes
    out["SourceFamily"] = source_family or source
    out["Transport"] = transport or source
    out["IndependentSource"] = bool(independent_source) if independent_source is not None else True
    return out[PROVENANCE_COLUMNS]



def _load_provenance_store(path_base: Path) -> pd.DataFrame:
    """Load prior canonical provenance without upgrading its authority."""
    candidates=[path_base.with_suffix('.parquet'), path_base.with_suffix('.csv.gz')]
    for p in candidates:
        if not p.exists():
            continue
        try:
            df = pd.read_parquet(p) if p.suffix == '.parquet' else pd.read_csv(p)
            if df.empty:
                return pd.DataFrame(columns=PROVENANCE_COLUMNS)
            df['Timestamp']=pd.to_datetime(df['Timestamp'], errors='coerce', utc=True).dt.tz_convert(V10.IST)
            df=df.dropna(subset=['Timestamp']).copy()
            for c in PROVENANCE_COLUMNS:
                if c not in df.columns:
                    df[c]=None
            df['SourcePriority']=pd.to_numeric(df['SourcePriority'], errors='coerce').fillna(0).astype(int)
            df['NSEDailyReconciled']=df['NSEDailyReconciled'].astype(str).str.lower().isin({'true','1','yes'})
            df['IndependentSource']=df['IndependentSource'].astype(str).str.lower().isin({'true','1','yes'})
            return df[PROVENANCE_COLUMNS].sort_values('Timestamp').drop_duplicates('Timestamp',keep='last').reset_index(drop=True)
        except Exception:
            continue
    return pd.DataFrame(columns=PROVENANCE_COLUMNS)


def merge_by_authority(existing: pd.DataFrame, incoming: pd.DataFrame) -> pd.DataFrame:
    """Merge canonical 5m rows; higher SourcePriority wins at identical Timestamp."""
    if existing is None or existing.empty:
        return incoming.sort_values("Timestamp").reset_index(drop=True)
    if incoming is None or incoming.empty:
        return existing.sort_values("Timestamp").reset_index(drop=True)
    allx = pd.concat([existing, incoming], ignore_index=True)
    allx["SourcePriority"] = pd.to_numeric(allx["SourcePriority"], errors="coerce").fillna(0)
    allx = allx.sort_values(["Timestamp", "SourcePriority"]).drop_duplicates("Timestamp", keep="last")
    return allx.sort_values("Timestamp").reset_index(drop=True)


def find_missing_sessions(daily: pd.DataFrame, intraday: pd.DataFrame, start: dt.date, end: dt.date) -> List[dt.date]:
    anchors = sorted(d for d in _daily_anchor_map(daily) if start <= d <= end)
    if not anchors:
        return []
    if intraday is None or intraday.empty:
        return anchors
    got = set(intraday["Timestamp"].dt.tz_convert(V10.IST).dt.date)
    return [d for d in anchors if d not in got]


def compress_dates_to_ranges(dates: List[dt.date]) -> List[Tuple[dt.date, dt.date]]:
    if not dates:
        return []
    dates = sorted(set(dates))
    ranges = []
    a = b = dates[0]
    for d in dates[1:]:
        if (d - b).days <= 3:  # bridge weekends/short exchange gaps; daily-anchor validation controls acceptance
            b = d
        else:
            ranges.append((a, b)); a = b = d
    ranges.append((a, b))
    return ranges


class NEOWAVEV11MAREInput:
    """Bounded NSE acquisition + OpenChart NSE-family transport + independent recovery + canonical rebuild."""

    def __init__(self, cache_root=V10.DEFAULT_CACHE_ROOT, timeout=V10.REQUEST_TIMEOUT):
        self.cache_root = Path(cache_root)
        self.timeout = timeout
        self.v10 = V10.NEOWAVEV10AutonomousInput(cache_root=cache_root, timeout=timeout)
        self.breakers = {
            "OPENCHART_NSE": CircuitBreaker("OPENCHART_NSE"),
            "UPSTOX_V3": CircuitBreaker("UPSTOX_V3"),
            "ANGEL_SMARTAPI": CircuitBreaker("ANGEL_SMARTAPI"),
        }

    def _identity_cache_path(self, cache_dir: Path) -> Path:
        return cache_dir / "instrument_identity_v114.json"

    def _load_cached_identity(self, cache_dir: Path) -> dict:
        p = self._identity_cache_path(cache_dir)
        if not p.exists():
            return {}
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}

    def _bootstrap_identity_independent(self, symbol: str, reference_date: dt.date, cache_dir: Path, ledger: AcquisitionLedger) -> dict:
        """Resolve official NSE security-master identity in a bounded child process.

        This route is independent of Charting preflight. A Charting outage therefore
        cannot prevent token/identity bootstrap. Cached identity and explicit env
        overrides are preferred before any network call.
        """
        cached = self._load_cached_identity(cache_dir)
        if cached.get("token") and cached.get("symbol"):
            ledger.write({"layer":"identity_bootstrap","route":"CACHE","status":"SUCCESS","identity":cached})
            return cached
        env_isin = os.getenv("NEOWAVE_ISIN")
        env_token = os.getenv("NEOWAVE_NSE_TOKEN")
        if env_token:
            obj={"symbol":f"{symbol}-EQ","base_symbol":symbol,"token":str(env_token).strip(),"scripcode":str(env_token).strip(),
                 "series":"EQ","exchange":"NSE","isin":env_isin,"source":"ENV_OVERRIDE"}
            _atomic_json(self._identity_cache_path(cache_dir), obj)
            ledger.write({"layer":"identity_bootstrap","route":"ENV","status":"SUCCESS","identity":obj})
            return obj
        if not BOOTSTRAP_HELPER_PATH.exists():
            ledger.write({"layer":"identity_bootstrap","route":"NSE_MII_SECURITY_MASTER","status":"FAILED_HELPER_MISSING"})
            return {}
        started=time.monotonic()
        try:
            cp=subprocess.run([sys.executable,str(BOOTSTRAP_HELPER_PATH),'--mode','identity','--symbol',symbol,
                               '--reference-date',str(reference_date),'--timeout',str(min(self.timeout,5))],
                              capture_output=True,text=True,timeout=DEFAULT_IDENTITY_BOOTSTRAP_BUDGET)
            marker='NEOWAVE_BOOTSTRAP_JSON='
            line=next((x for x in (cp.stdout or '').splitlines() if x.startswith(marker)),None)
            if cp.returncode==0 and line:
                obj=json.loads(line[len(marker):])
                _atomic_json(self._identity_cache_path(cache_dir), obj)
                ledger.write({"layer":"identity_bootstrap","route":"NSE_MII_SECURITY_MASTER","status":"SUCCESS",
                              "elapsed_ms":int((time.monotonic()-started)*1000),"identity":obj})
                return obj
            ledger.write({"layer":"identity_bootstrap","route":"NSE_MII_SECURITY_MASTER","status":f"FAILED_RC_{cp.returncode}",
                          "elapsed_ms":int((time.monotonic()-started)*1000),"error":((cp.stderr or cp.stdout or '')[-1200:])})
        except subprocess.TimeoutExpired:
            ledger.write({"layer":"identity_bootstrap","route":"NSE_MII_SECURITY_MASTER","status":"FAST_FAIL_TIMEOUT",
                          "hard_budget_seconds":DEFAULT_IDENTITY_BOOTSTRAP_BUDGET})
        except Exception as exc:
            ledger.write({"layer":"identity_bootstrap","route":"NSE_MII_SECURITY_MASTER","status":"FAILED",
                          "error":f"{type(exc).__name__}: {exc}"})
        return {}

    def _bootstrap_official_daily_independent(self, symbol: str, start_d: dt.date, end_d: dt.date, cache_dir: Path, ledger: AcquisitionLedger) -> dict:
        """Progressively acquire official NSE UDiFF daily anchors newest-first.

        Runs independently of native Charting in bounded child processes. Existing
        daily cache is never discarded. Newest chunks are prioritized so current
        1H/3H recovery can activate even before multi-year backfill completes.
        """
        daily_path=cache_dir/'daily_raw.csv.gz'
        cache=V10._load_daily_cache(daily_path)
        existing_dates=set(cache['TradeDate'].tolist()) if not cache.empty else set()
        chunks=[]; cursor=end_d
        while cursor>=start_d and len(chunks)<DEFAULT_DAILY_BOOTSTRAP_MAX_CHUNKS:
            a=max(start_d,cursor-dt.timedelta(days=DEFAULT_DAILY_BOOTSTRAP_CHUNK_DAYS-1))
            weekdays=[a+dt.timedelta(days=i) for i in range((cursor-a).days+1) if (a+dt.timedelta(days=i)).weekday()<5]
            if any(d not in existing_dates for d in weekdays):
                chunks.append((a,cursor))
            cursor=a-dt.timedelta(days=1)
        started_total=time.monotonic(); added=0; attempted=0
        tmpdir=cache_dir/'bootstrap_tmp'; tmpdir.mkdir(parents=True,exist_ok=True)
        for idx,(a,b) in enumerate(chunks,1):
            if time.monotonic()-started_total>=DEFAULT_DAILY_BOOTSTRAP_TOTAL_BUDGET:
                ledger.write({"layer":"daily_bootstrap","route":"NSE_UDIFF_ARCHIVE","status":"GLOBAL_BUDGET_EXHAUSTED",
                              "hard_budget_seconds":DEFAULT_DAILY_BOOTSTRAP_TOTAL_BUDGET})
                break
            attempted+=1; out=tmpdir/f'daily_{a}_{b}.csv'; t0=time.monotonic()
            try:
                cp=subprocess.run([sys.executable,str(BOOTSTRAP_HELPER_PATH),'--mode','daily','--symbol',symbol,
                                   '--start',str(a),'--end',str(b),'--out',str(out),'--timeout',str(min(self.timeout,5))],
                                  capture_output=True,text=True,timeout=DEFAULT_DAILY_BOOTSTRAP_CHUNK_BUDGET)
                if cp.returncode==0 and out.exists():
                    df=pd.read_csv(out)
                    if not df.empty:
                        df=V10.normalize_daily_raw(df)
                        cache=V10._merge_daily(cache,df)
                        V10._save_daily_cache(cache,daily_path)
                        added+=len(df)
                    ledger.write({"layer":"daily_bootstrap","route":"NSE_UDIFF_ARCHIVE","status":"SUCCESS","range":[str(a),str(b)],
                                  "rows":len(df),"elapsed_ms":int((time.monotonic()-t0)*1000)})
                else:
                    ledger.write({"layer":"daily_bootstrap","route":"NSE_UDIFF_ARCHIVE","status":f"FAILED_RC_{cp.returncode}",
                                  "range":[str(a),str(b)],"error":((cp.stderr or cp.stdout or '')[-1200:])})
            except subprocess.TimeoutExpired:
                ledger.write({"layer":"daily_bootstrap","route":"NSE_UDIFF_ARCHIVE","status":"FAST_FAIL_TIMEOUT","range":[str(a),str(b)],
                              "hard_budget_seconds":DEFAULT_DAILY_BOOTSTRAP_CHUNK_BUDGET})
            except Exception as exc:
                ledger.write({"layer":"daily_bootstrap","route":"NSE_UDIFF_ARCHIVE","status":"FAILED","range":[str(a),str(b)],
                              "error":f"{type(exc).__name__}: {exc}"})
            finally:
                try: out.unlink(missing_ok=True)
                except Exception: pass
        cache=V10._load_daily_cache(daily_path)
        req=cache[cache['TradeDate'].map(lambda d:start_d<=d<=end_d)].copy() if not cache.empty else cache
        return {"attempted_chunks":attempted,"added_rows":added,"available_rows":int(len(req)),
                "available_start":str(req['TradeDate'].min()) if not req.empty else None,
                "available_end":str(req['TradeDate'].max()) if not req.empty else None}


    def _independent_daily_cache_path(self, cache_dir: Path) -> Path:
        return cache_dir / "daily_independent_v114.csv.gz"

    def _load_independent_daily_cache(self, cache_dir: Path) -> pd.DataFrame:
        p = self._independent_daily_cache_path(cache_dir)
        empty = pd.DataFrame(columns=["TradeDate","Open","High","Low","Close","Volume"])
        if not p.exists():
            return empty
        try:
            df=pd.read_csv(p)
            if df.empty or "TradeDate" not in df.columns:
                return empty
            # Independent cache is written in ISO YYYY-MM-DD. Parse explicitly; do not
            # pass ISO strings through V10's non-dayfirst timestamp normalizer.
            out=pd.DataFrame()
            out["TradeDate"]=pd.to_datetime(df["TradeDate"],format="%Y-%m-%d",errors="coerce").dt.date
            for c in ["Open","High","Low","Close","Volume"]:
                out[c]=pd.to_numeric(df[c],errors="coerce") if c in df.columns else None
            return out.dropna(subset=["TradeDate","Open","High","Low","Close"]).sort_values("TradeDate").drop_duplicates("TradeDate",keep="last").reset_index(drop=True)
        except Exception:
            return empty

    def _save_independent_daily_cache(self, cache_dir: Path, df: pd.DataFrame) -> None:
        p = self._independent_daily_cache_path(cache_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        norm = V10.normalize_daily_raw(df)
        norm.to_csv(p, index=False, compression="gzip")

    def _bootstrap_independent_daily(self, symbol: str, start_d: dt.date, end_d: dt.date, cache_dir: Path, ledger: AcquisitionLedger) -> dict:
        """Acquire an independent provisional daily anchor when NSE official daily is unavailable.

        V11.4 deliberately keeps this cache separate from the official NSE daily cache.
        The default provider is Yahoo Finance's chart transport (`<SYMBOL>.NS`).  These
        rows are independent but *not* exchange-authoritative; they may activate recovery
        and provisional structural analysis, but may not produce FINALIZED structural locks
        until later reconciled to official NSE daily data.
        """
        cache = self._load_independent_daily_cache(cache_dir)
        req = cache[cache["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy() if not cache.empty else cache
        # Reuse a recent-enough cached independent span without a network call.
        if not req.empty and req["TradeDate"].max() >= end_d - dt.timedelta(days=5):
            ledger.write({"layer":"independent_daily_bootstrap","route":INDEPENDENT_DAILY_SOURCE,"status":"CACHE_SUCCESS",
                          "rows":int(len(req)),"available_start":str(req["TradeDate"].min()),"available_end":str(req["TradeDate"].max())})
            return {"provider":INDEPENDENT_DAILY_SOURCE,"status":"CACHE_SUCCESS","rows":int(len(req)),
                    "available_start":str(req["TradeDate"].min()),"available_end":str(req["TradeDate"].max()),
                    "priority":INDEPENDENT_DAILY_PRIORITY,"independent_source":True}
        if not BOOTSTRAP_HELPER_PATH.exists():
            ledger.write({"layer":"independent_daily_bootstrap","route":INDEPENDENT_DAILY_SOURCE,"status":"FAILED_HELPER_MISSING"})
            return {"provider":INDEPENDENT_DAILY_SOURCE,"status":"FAILED_HELPER_MISSING","rows":int(len(req))}
        out = cache_dir / "bootstrap_tmp" / f"independent_daily_{start_d}_{end_d}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        try:
            cp = subprocess.run([sys.executable, str(BOOTSTRAP_HELPER_PATH), '--mode', 'independent_daily',
                                 '--symbol', symbol, '--start', str(start_d), '--end', str(end_d),
                                 '--out', str(out), '--timeout', str(min(self.timeout, 6))],
                                capture_output=True, text=True, timeout=DEFAULT_INDEPENDENT_DAILY_BUDGET)
            if cp.returncode == 0 and out.exists():
                df = V10.normalize_daily_raw(pd.read_csv(out))
                if not df.empty:
                    merged = V10._merge_daily(cache, df)
                    self._save_independent_daily_cache(cache_dir, merged)
                    req = merged[merged["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy()
                    ledger.write({"layer":"independent_daily_bootstrap","route":INDEPENDENT_DAILY_SOURCE,"status":"SUCCESS",
                                  "rows":int(len(df)),"available_rows":int(len(req)),
                                  "elapsed_ms":int((time.monotonic()-t0)*1000)})
                    return {"provider":INDEPENDENT_DAILY_SOURCE,"status":"SUCCESS","rows":int(len(req)),
                            "available_start":str(req["TradeDate"].min()) if not req.empty else None,
                            "available_end":str(req["TradeDate"].max()) if not req.empty else None,
                            "priority":INDEPENDENT_DAILY_PRIORITY,"independent_source":True}
            err=(cp.stderr or cp.stdout or '')[-1200:]
            ledger.write({"layer":"independent_daily_bootstrap","route":INDEPENDENT_DAILY_SOURCE,"status":f"FAILED_RC_{cp.returncode}",
                          "error":err,"elapsed_ms":int((time.monotonic()-t0)*1000)})
            return {"provider":INDEPENDENT_DAILY_SOURCE,"status":f"FAILED_RC_{cp.returncode}","rows":int(len(req)),"error":err}
        except subprocess.TimeoutExpired:
            ledger.write({"layer":"independent_daily_bootstrap","route":INDEPENDENT_DAILY_SOURCE,"status":"FAST_FAIL_TIMEOUT",
                          "hard_budget_seconds":DEFAULT_INDEPENDENT_DAILY_BUDGET})
            return {"provider":INDEPENDENT_DAILY_SOURCE,"status":"FAST_FAIL_TIMEOUT","rows":int(len(req))}
        except Exception as exc:
            ledger.write({"layer":"independent_daily_bootstrap","route":INDEPENDENT_DAILY_SOURCE,"status":"FAILED",
                          "error":f"{type(exc).__name__}: {exc}"})
            return {"provider":INDEPENDENT_DAILY_SOURCE,"status":"FAILED","rows":int(len(req)),"error":str(exc)}
        finally:
            try: out.unlink(missing_ok=True)
            except Exception: pass

    @staticmethod
    def _daily_crosscheck(independent: pd.DataFrame, official: pd.DataFrame) -> dict:
        """Compare independent daily rows to official NSE on overlap without mutating either cache."""
        if independent.empty or official.empty:
            return {"overlap_sessions":0,"matched_price_sessions":0,"mismatched_price_sessions":0,"state":"NO_OVERLAP"}
        a=independent.set_index('TradeDate'); b=official.set_index('TradeDate')
        dates=sorted(set(a.index).intersection(b.index))
        matched=0; mismatched=0; max_abs=0.0
        tol=DEFAULT_TICK_SIZE * DEFAULT_PRICE_TICKS_TOLERANCE + 1e-9
        for d in dates:
            diffs=[abs(float(a.loc[d,c])-float(b.loc[d,c])) for c in ('Open','High','Low','Close')]
            max_abs=max(max_abs,max(diffs))
            if max(diffs) <= tol: matched += 1
            else: mismatched += 1
        return {"overlap_sessions":len(dates),"matched_price_sessions":matched,"mismatched_price_sessions":mismatched,
                "max_abs_price_difference":round(max_abs,6),
                "state":"EXACT_OR_TICK_TOLERANCE_MATCH" if dates and mismatched==0 else ("MATERIAL_PRICE_MISMATCH" if mismatched else "NO_OVERLAP")}

    def _load_nse_isin(self, symbol: str, reference_date: dt.date) -> Optional[str]:
        """Use V10 official MII resolver metadata if exposed; otherwise query NSE equity quote API."""
        try:
            s, token, meta = self.v10.downloader._nse_charting_v2_symbol(symbol, reference_date=reference_date)
            for key in ("isin", "ISIN", "isinCode", "identifier"):
                val = meta.get(key) if isinstance(meta, dict) else None
                if val and str(val).upper().startswith("INE"):
                    return str(val).strip().upper()
        except Exception:
            pass
        try:
            self.v10.downloader.bootstrap_nse()
            url = "https://www.nseindia.com/api/quote-equity"
            r = self.v10.downloader.request(self.v10.downloader.nse, "GET", url, params={"symbol": symbol})
            js = r.json()
            info = js.get("info") or {}
            for key in ("isin", "isinCode"):
                if info.get(key):
                    return str(info[key]).strip().upper()
        except Exception:
            pass
        return None

    def _cached_nse_charting_token(self, symbol: str, cache_dir: Path) -> Optional[str]:
        env=os.getenv("NEOWAVE_NSE_TOKEN")
        if env: return str(env).strip()
        candidates=[cache_dir/"instrument_identity_v114.json", cache_dir/"identity.json", cache_dir/"instrument_identity.json", cache_dir/"NEOWAVE_INPUT_MANIFEST_V11_4_MARE.json"]
        for p in candidates:
            if not p.exists(): continue
            try:
                obj=json.loads(p.read_text(encoding="utf-8"))
                stack=[obj]
                while stack:
                    cur=stack.pop()
                    if isinstance(cur,dict):
                        for k,v in cur.items():
                            if str(k).lower() in {"token","scripcode","nse_token","charting_token"} and v not in (None,""):
                                sv=str(v).strip()
                                if sv.isdigit(): return sv
                            if isinstance(v,(dict,list)): stack.append(v)
                    elif isinstance(cur,list): stack.extend(cur)
            except Exception: pass
        return None

    def _recover_range(self, symbol: str, isin: Optional[str], a: dt.date, b: dt.date, daily_req: pd.DataFrame, ledger: AcquisitionLedger, daily_authority_state: str = "NSE_OFFICIAL") -> Tuple[pd.DataFrame, List[dict]]:
        validation_events = []
        # OpenChart is always eligible because it needs no broker credentials.  It is
        # an alternate TRANSPORT inside NSE_CHARTING, not an independent provider.
        routes = [("OPENCHART_NSE", OpenChartNSEAdapter(timeout=min(self.timeout, DEFAULT_OPENCHART_TIMEOUT)))]
        if isin and os.getenv("UPSTOX_ACCESS_TOKEN"):
            routes.append(("UPSTOX_V3", UpstoxV3Adapter(timeout=min(self.timeout, DEFAULT_HTTP_TIMEOUT))))
        if os.getenv("ANGEL_API_KEY") and os.getenv("ANGEL_JWT_TOKEN") and os.getenv("ANGEL_SYMBOL_TOKEN"):
            routes.append(("ANGEL_SMARTAPI", AngelSmartAPIAdapter(timeout=min(self.timeout, DEFAULT_HTTP_TIMEOUT))))

        for route_name, adapter in routes:
            breaker = self.breakers[route_name]
            if not breaker.allow():
                ledger.write({"layer": "intraday_recovery", "route": route_name, "range": [str(a), str(b)], "status": "SKIPPED_CIRCUIT_OPEN", "breaker": breaker.snapshot()})
                continue
            started = time.monotonic()
            try:
                route_mode = None
                if route_name == "OPENCHART_NSE":
                    token = self._cached_nse_charting_token(symbol, self.cache_root / "NSE" / _safe_symbol(symbol))
                    raw, iid, route_mode = adapter.fetch_5m(symbol, a, b, token=token)
                elif route_name == "UPSTOX_V3":
                    iid = adapter.instrument_key("NSE", isin)
                    raw = adapter.fetch_5m(iid, a, b)
                else:
                    iid = f"NSE:{symbol}:token={adapter.symbol_token or 'UNCONFIGURED'}"
                    raw = adapter.fetch_5m(symbol, a, b)
                if raw.empty:
                    raise RuntimeError("route returned zero intraday rows")
                accepted, checks = reconcile_intraday_to_daily(raw, daily_req)
                validation_events.extend({"route": route_name, **x} for x in checks)
                if accepted.empty:
                    raise RuntimeError("all recovered sessions failed daily-anchor reconciliation")
                breaker.success()
                source_family = getattr(adapter, "source_family", route_name)
                transport = getattr(adapter, "transport", route_name)
                independent = bool(getattr(adapter, "independent_source", route_name not in {"OPENCHART_NSE"}))
                validation_state = "NSE_DAILY_RECONCILED" if daily_authority_state == "NSE_OFFICIAL" else "INDEPENDENT_DAILY_RECONCILED_PROVISIONAL"
                prov = add_provenance(accepted, route_name, adapter.priority, iid, validation_state,
                                      source_family=source_family, transport=transport,
                                      independent_source=independent)
                ledger.write({
                    "layer": "intraday_recovery", "route": route_name, "source_family": source_family,
                    "transport": transport, "independent_source": independent, "mode": route_mode,
                    "range": [str(a), str(b)], "status": "SUCCESS", "raw_rows": len(raw), "accepted_rows": len(prov),
                    "elapsed_ms": int((time.monotonic() - started) * 1000), "breaker": breaker.snapshot(),
                })
                return prov, validation_events
            except Exception as exc:
                breaker.failure(exc)
                ledger.write({
                    "layer": "intraday_recovery", "route": route_name, "range": [str(a), str(b)],
                    "status": "FAILED", "error": f"{type(exc).__name__}: {exc}",
                    "elapsed_ms": int((time.monotonic() - started) * 1000), "breaker": breaker.snapshot(),
                })
        return pd.DataFrame(columns=PROVENANCE_COLUMNS), validation_events

    def prepare(self, exchange: str, symbol: str, start, end, output_dir=None, generate_charts=True):
        exchange = str(exchange).strip().upper()
        symbol = str(symbol).strip().upper()
        if exchange != "NSE":
            # V11.2 MARE currently preserves V10 unchanged for BSE; secondary routes are NSE-focused.
            manifest, frames = self.v10.prepare(exchange, symbol, start, end, output_dir=output_dir, generate_charts=generate_charts)
            manifest["mare"] = {"enabled": True, "schema": MARE_SCHEMA_VERSION, "secondary_recovery": "NSE_ONLY_NOT_APPLIED"}
            return manifest, frames

        start_d, end_d = V10.as_date(start), V10.as_date(end)
        safe = _safe_symbol(symbol)
        cache_dir = self.cache_root / exchange / safe
        cache_dir.mkdir(parents=True, exist_ok=True)
        ledger = AcquisitionLedger(cache_dir / "acquisition_ledger.jsonl")
        validation_path = cache_dir / "validation_ledger.jsonl"

        # Phase 0A (V11.4): instrument identity is bootstrapped independently of Charting.
        identity = self._bootstrap_identity_independent(symbol, end_d, cache_dir, ledger)

        # Phase 0B (V11.4): official NSE UDiFF daily anchors are bootstrapped independently,
        # newest-first and progressively cached. This is the critical decoupling that allows
        # OpenChart/broker recovery to activate even when native NSE Charting is unavailable.
        daily_bootstrap = self._bootstrap_official_daily_independent(symbol, start_d, end_d, cache_dir, ledger)

        # Phase 0C (V11.4): if official daily is absent/stale, independently bootstrap
        # a provisional daily anchor. This cache is physically separate from NSE official
        # data and cannot be promoted to official authority merely because it is usable.
        official_pre = V10._load_daily_cache(cache_dir / "daily_raw.csv.gz")
        official_pre_req = official_pre[official_pre["TradeDate"].map(lambda d:start_d<=d<=end_d)].copy() if not official_pre.empty else official_pre
        need_independent_daily = bool(official_pre_req.empty or official_pre_req["TradeDate"].max() < end_d - dt.timedelta(days=5))
        independent_daily_bootstrap = self._bootstrap_independent_daily(symbol, start_d, end_d, cache_dir, ledger) if need_independent_daily else {
            "provider": INDEPENDENT_DAILY_SOURCE, "status": "SKIPPED_OFFICIAL_DAILY_AVAILABLE", "rows": 0,
            "priority": INDEPENDENT_DAILY_PRIORITY, "independent_source": True
        }

        # Phase 1: bounded native V10 primary probe. MARE owns the wall-clock budget.
        # The inherited V10 process may never monopolize recovery routing. It is executed
        # as a killable child process; whatever official cache it successfully writes is
        # retained, then MARE immediately evaluates gaps and proceeds to configured routes.
        primary_cmd = [
            sys.executable, str(V10_PATH), "--exchange", exchange, "--symbol", symbol,
            "--start", str(start_d), "--end", str(end_d),
            "--cache-root", str(self.cache_root), "--no-charts",
        ]
        primary_state = "NOT_RUN"
        primary_error = None
        primary_started = time.monotonic()
        try:
            cp = subprocess.run(primary_cmd, capture_output=True, text=True,
                                timeout=DEFAULT_PRIMARY_PREFLIGHT_BUDGET)
            primary_state = "COMPLETED" if cp.returncode == 0 else f"FAILED_RC_{cp.returncode}"
            if cp.returncode != 0:
                primary_error = (cp.stderr or cp.stdout or "")[-2000:]
        except subprocess.TimeoutExpired:
            primary_state = "FAST_FAIL_TIMEOUT"
            primary_error = f"V10 primary route exceeded {DEFAULT_PRIMARY_PREFLIGHT_BUDGET}s wall-clock budget"
        except Exception as exc:
            primary_state = f"FAILED_{type(exc).__name__}"
            primary_error = str(exc)
        ledger.write({
            "layer": "primary_preflight", "route": "V10_NSE_OFFICIAL",
            "status": primary_state, "error": primary_error,
            "elapsed_ms": int((time.monotonic()-primary_started)*1000),
            "hard_budget_seconds": DEFAULT_PRIMARY_PREFLIGHT_BUDGET,
        })
        v10_manifest = {
            "engine": "$NEOWAVE_AUTONOMOUS_INPUT_V10_BOUNDED_CHILD",
            "engine_version": getattr(V10, "ENGINE_VERSION", "V10"),
            "instrument": {"exchange": exchange, "symbol": symbol, "currency": "INR"},
            "primary_preflight_state": primary_state,
        }
        frames = {}

        daily_path = cache_dir / "daily_raw.csv.gz"
        intra_path = cache_dir / "intraday_5m_raw.csv.gz"
        daily_cache = V10._load_daily_cache(daily_path)
        independent_daily_cache = self._load_independent_daily_cache(cache_dir)
        intra_cache = V10._load_intraday_cache(intra_path)
        official_daily_req = daily_cache[daily_cache["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy() if not daily_cache.empty else daily_cache
        independent_daily_req = independent_daily_cache[independent_daily_cache["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy() if not independent_daily_cache.empty else independent_daily_cache
        daily_crosscheck = self._daily_crosscheck(independent_daily_req, official_daily_req)
        if not official_daily_req.empty:
            daily_req = official_daily_req
            daily_authority_state = "NSE_OFFICIAL"
            daily_authority_source = "NSE_OFFICIAL_DAILY"
            daily_authority_priority = 100
        else:
            daily_req = independent_daily_req
            daily_authority_state = "INDEPENDENT_PROVISIONAL" if not independent_daily_req.empty else "NONE"
            daily_authority_source = INDEPENDENT_DAILY_SOURCE if not independent_daily_req.empty else None
            daily_authority_priority = INDEPENDENT_DAILY_PRIORITY if not independent_daily_req.empty else 0
        if not intra_cache.empty:
            s_ts = V10.session_ts(start_d, V10.MARKET_OPEN)
            e_ts = V10.session_ts(end_d, V10.MARKET_CLOSE) + pd.Timedelta(seconds=1)
            intra_req = intra_cache[(intra_cache["Timestamp"] >= s_ts) & (intra_cache["Timestamp"] < e_ts)].copy()
        else:
            intra_req = intra_cache

        # Preserve prior per-candle authority. Provisional rows must never be silently
        # reclassified as exchange-official merely because they were merged into the raw cache.
        prov_path_base = cache_dir / "intraday" / "canonical_5m_with_provenance"
        prior_prov = _load_provenance_store(prov_path_base)
        if not prior_prov.empty:
            prior_prov = prior_prov[(prior_prov["Timestamp"] >= s_ts) & (prior_prov["Timestamp"] < e_ts)].copy() if not intra_cache.empty else prior_prov

        # When official NSE daily data later becomes available, revalidate every candle
        # previously accepted only against an independent provisional daily anchor.
        if not official_daily_req.empty and not prior_prov.empty:
            provisional_mask = prior_prov["ValidationState"].astype(str).eq("INDEPENDENT_DAILY_RECONCILED_PROVISIONAL")
            provisional = prior_prov.loc[provisional_mask].copy()
            if not provisional.empty:
                rawp = provisional[["Timestamp","Open","High","Low","Close","Volume"]].copy()
                accepted_official, promote_checks = reconcile_intraday_to_daily(rawp, official_daily_req)
                accepted_ts=set(accepted_official["Timestamp"].tolist()) if not accepted_official.empty else set()
                all_ts=set(provisional["Timestamp"].tolist())
                rejected_ts=all_ts-accepted_ts
                if accepted_ts:
                    m=prior_prov["Timestamp"].isin(accepted_ts) & provisional_mask
                    prior_prov.loc[m,"ValidationState"]="NSE_DAILY_RECONCILED"
                    prior_prov.loc[m,"NSEDailyReconciled"]=True
                if rejected_ts:
                    prior_prov=prior_prov[~prior_prov["Timestamp"].isin(rejected_ts)].copy()
                    if not intra_cache.empty:
                        intra_cache=intra_cache[~intra_cache["Timestamp"].isin(rejected_ts)].copy()
                        V10._save_intraday_cache(intra_cache, intra_path)
                        intra_req=intra_req[~intra_req["Timestamp"].isin(rejected_ts)].copy()
                ledger.write({"layer":"provisional_reconciliation","route":"NSE_OFFICIAL_DAILY",
                              "status":"REVALIDATED","provisional_rows":int(len(provisional)),
                              "promoted_rows":int(len(accepted_ts)),"rejected_rows":int(len(rejected_ts))})

        missing = find_missing_sessions(daily_req, intra_req, start_d, end_d)
        ranges = compress_dates_to_ranges(missing)
        isin = os.getenv("NEOWAVE_ISIN") or identity.get("isin") or identity.get("ISIN")
        if not isin and os.getenv("UPSTOX_ACCESS_TOKEN"):
            # Last-resort bounded resolver only when independent Upstox recovery is usable.
            try:
                isin = self._load_nse_isin(symbol, end_d)
            except Exception:
                isin = None

        # Build provenance baseline while preserving any previously persisted lower-authority rows.
        existing_prov = prior_prov.copy() if 'prior_prov' in locals() and not prior_prov.empty else pd.DataFrame(columns=PROVENANCE_COLUMNS)
        if not intra_req.empty:
            known=set(existing_prov["Timestamp"].tolist()) if not existing_prov.empty else set()
            untracked=intra_req[~intra_req["Timestamp"].isin(known)].copy()
            if not untracked.empty:
                native=add_provenance(untracked, "NSE_OFFICIAL_CACHE_OR_CHARTING", 100, f"NSE:{symbol}", "OFFICIAL_EXCHANGE",
                                      source_family="NSE_OFFICIAL_OR_CHARTING", transport="V10_NATIVE", independent_source=True)
                existing_prov=merge_by_authority(existing_prov,native)

        all_validation = []
        recovered_total = 0
        recovered_sources = set()
        recovery_started = time.monotonic()
        recovery_budget_exhausted = False
        for a, b in ranges:
            if time.monotonic() - recovery_started >= DEFAULT_GLOBAL_RECOVERY_BUDGET:
                recovery_budget_exhausted = True
                ledger.write({"layer":"intraday_recovery","status":"GLOBAL_RECOVERY_BUDGET_EXHAUSTED",
                              "hard_budget_seconds":DEFAULT_GLOBAL_RECOVERY_BUDGET})
                break
            recovered, checks = self._recover_range(symbol, isin, a, b, daily_req, ledger, daily_authority_state=daily_authority_state)
            all_validation.extend(checks)
            if not recovered.empty:
                recovered_total += len(recovered)
                recovered_sources.update(recovered["Source"].unique().tolist())
                existing_prov = merge_by_authority(existing_prov, recovered)

        # Persist validation ledger separately.
        if all_validation:
            with validation_path.open("a", encoding="utf-8") as f:
                for ev in all_validation:
                    f.write(json.dumps({"ts_utc": utc_now_iso(), **ev}, default=str) + "\n")

        provenance_store = _atomic_parquet_or_csv(existing_prov, prov_path_base) if not existing_prov.empty else None

        # Merge accepted secondary rows back into V10's canonical raw 5m cache.
        accepted_secondary = existing_prov[existing_prov["SourcePriority"] < 100].copy() if not existing_prov.empty else pd.DataFrame()
        if not accepted_secondary.empty:
            sec_raw = accepted_secondary[["Timestamp", "Open", "High", "Low", "Close", "Volume"]].copy()
            intra_cache = V10._merge_intraday(intra_cache, sec_raw)
            V10._save_intraday_cache(intra_cache, intra_path)

        # Phase 2: rebuild canonical timeframes locally WITHOUT re-hitting NSE.
        # Refresh daily authority after recovery without contaminating the official cache.
        daily_cache = V10._load_daily_cache(daily_path)
        independent_daily_cache = self._load_independent_daily_cache(cache_dir)
        official_daily_req = daily_cache[daily_cache["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy() if not daily_cache.empty else daily_cache
        independent_daily_req = independent_daily_cache[independent_daily_cache["TradeDate"].map(lambda d: start_d <= d <= end_d)].copy() if not independent_daily_cache.empty else independent_daily_cache
        if not official_daily_req.empty:
            daily_req = official_daily_req; daily_authority_state = "NSE_OFFICIAL"; daily_authority_source = "NSE_OFFICIAL_DAILY"; daily_authority_priority = 100
        else:
            daily_req = independent_daily_req; daily_authority_state = "INDEPENDENT_PROVISIONAL" if not independent_daily_req.empty else "NONE"
            daily_authority_source = INDEPENDENT_DAILY_SOURCE if not independent_daily_req.empty else None
            daily_authority_priority = INDEPENDENT_DAILY_PRIORITY if not independent_daily_req.empty else 0
        if not intra_cache.empty:
            s_ts = V10.session_ts(start_d, V10.MARKET_OPEN)
            e_ts = V10.session_ts(end_d, V10.MARKET_CLOSE) + pd.Timedelta(seconds=1)
            intra_req = intra_cache[(intra_cache["Timestamp"] >= s_ts) & (intra_cache["Timestamp"] < e_ts)].copy()
        d1_source = "NSE official daily + persistent cache" if daily_authority_state == "NSE_OFFICIAL" else f"{INDEPENDENT_DAILY_SOURCE} provisional daily anchor"
        d1 = V10.daily_to_1d(daily_req, exchange, symbol, d1_source)
        i_source = "MARE validated canonical 5m: NSE official/cache + reconciled secondary recovery"
        frames = {
            "1H": V10.resample_intraday(intra_req, exchange, symbol, 60, i_source),
            "3H": V10.resample_intraday(intra_req, exchange, symbol, 180, i_source),
            "1D": d1,
            "1W": V10.aggregate_daily(d1, "1W"),
            "1M": V10.aggregate_daily(d1, "1M"),
        }
        frames = V10._exclude_developing(frames)
        canonical_dir = Path(output_dir) if output_dir else cache_dir / "canonical"
        paths = V10._save_standard_frames(frames, canonical_dir, exchange, symbol)

        charts = {}
        if generate_charts:
            charts_dir = cache_dir / "charts"
            for tf in ("1M", "1W", "1D", "3H", "1H"):
                p = charts_dir / f"{exchange}_{safe}_{tf}_CANONICAL.png"
                made = V10._generate_chart(frames[tf], p, f"{exchange}:{symbol} | {tf} | $NEOWAVE V11.4 MARE canonical OHLC")
                if made:
                    charts[tf] = {"path": made, "sha256": V10.sha256_file(Path(made))}

        tf_stats = {tf: V10._frame_stats(df, start_d, end_d) for tf, df in frames.items()}
        missing_after = find_missing_sessions(daily_req, intra_req, start_d, end_d)

        status = "READY"
        if frames["1D"].empty:
            status = "BLOCKED_NO_DAILY_DATA"
        elif daily_authority_state == "INDEPENDENT_PROVISIONAL":
            if frames["1H"].empty or frames["3H"].empty:
                status = "READY_PROVISIONAL_DAILY_WITH_INTRADAY_GAP"
            elif missing_after:
                status = "READY_PROVISIONAL_DAILY_WITH_PARTIAL_INTRADAY_COVERAGE"
            else:
                status = "READY_PROVISIONAL_DAILY_AUTHORITY"
        elif frames["1H"].empty or frames["3H"].empty:
            status = "READY_WITH_INTRADAY_GAP"
        elif missing_after:
            status = "READY_WITH_PARTIAL_INTRADAY_COVERAGE"

        # Coverage is session-based and explicit.
        daily_requested_weekdays = sum(1 for i in range((end_d-start_d).days+1) if (start_d+dt.timedelta(days=i)).weekday()<5)
        daily_history_complete = bool(not daily_req.empty and daily_req["TradeDate"].min() <= start_d and daily_req["TradeDate"].max() >= end_d)
        total_sessions = len(_daily_anchor_map(daily_req))
        covered_sessions = total_sessions - len(missing_after)
        coverage_pct = round(100.0 * covered_sessions / total_sessions, 4) if total_sessions else 0.0

        manifest = dict(v10_manifest)
        manifest.update({
            "engine": "$NEOWAVE_AUTONOMOUS_INPUT_V11_4_MARE_INDEPENDENT_DAILY_BOOTSTRAP",
            "engine_version": ENGINE_VERSION,
            "status": status,
            "identity_bootstrap": identity,
            "daily_bootstrap": daily_bootstrap,
            "independent_daily_bootstrap": independent_daily_bootstrap,
            "timeframes": tf_stats,
            "canonical_files": {
                tf: {"path": str(p), "sha256": V10.sha256_file(p), "rows": int(len(frames[tf]))}
                for tf, p in paths.items()
            },
            "generated_charts": charts,
            "source_policy": {
                "authority_100": "official NSE numeric data / exchange-derived cache",
                "authority_98": "OpenChart alternate transport of NSE Charting; same source family, not independent consensus",
                "authority_80": "Yahoo Finance daily chart transport; independent provisional daily anchor only, never exchange-authoritative",
                "authority_90": "Upstox NSE candles accepted only after official NSE daily reconciliation",
                "authority_85": "Angel SmartAPI NSE candles accepted only after official NSE daily reconciliation",
                "authority_50": "explicit user OHLC override/reconciliation",
                "authority_10": "visual chart evidence only",
                "authority_0": "synthetic/inferred intraday data PROHIBITED",
                "fabricate_missing_intraday": False,
            },
            "mare": {
                "schema": MARE_SCHEMA_VERSION,
                "enabled": True,
                "router_owns_wall_clock": True,
                "openchart": {"enabled": True, "source_family": "NSE_CHARTING", "transport": "OPENCHART", "independent_source": False,
                              "direct_token_env_supported": "NEOWAVE_NSE_TOKEN", "priority": 98},
                "consensus_policy": "Routes sharing SourceFamily=NSE_CHARTING count as one authority family; OpenChart agreement with native NSE Charting never increases independent-source consensus.",
                "primary_preflight_state": primary_state,
                "primary_preflight_budget_seconds": DEFAULT_PRIMARY_PREFLIGHT_BUDGET,
                "global_recovery_budget_seconds": DEFAULT_GLOBAL_RECOVERY_BUDGET,
                "recovery_budget_exhausted": recovery_budget_exhausted,
                "isin": isin,
                "daily_authority": {
                    "state": daily_authority_state,
                    "source": daily_authority_source,
                    "priority": daily_authority_priority,
                    "official_nse_available": bool(not official_daily_req.empty),
                    "independent_daily_available": bool(not independent_daily_req.empty),
                    "independent_daily_provider": INDEPENDENT_DAILY_SOURCE,
                    "crosscheck_vs_nse": daily_crosscheck,
                    "structural_analysis_permitted": bool(not daily_req.empty),
                    "finalized_structural_lock_permitted": bool(daily_authority_state == "NSE_OFFICIAL"),
                    "provisional_label_required": bool(daily_authority_state == "INDEPENDENT_PROVISIONAL"),
                    "provisional_intraday_promotion_rule": "Persist original provenance; when NSE official daily appears, revalidate provisional sessions. Matching rows are upgraded to NSE_DAILY_RECONCILED; mismatching rows are removed from canonical cache.",
                },
                "missing_sessions_before": [str(x) for x in missing],
                "recovery_ranges": [[str(a), str(b)] for a, b in ranges],
                "recovered_rows": recovered_total,
                "recovered_sources": sorted(recovered_sources),
                "missing_sessions_after": [str(x) for x in missing_after],
                "daily_history": {
                    "requested_start": str(start_d), "requested_end": str(end_d),
                    "available_start": str(daily_req["TradeDate"].min()) if not daily_req.empty else None,
                    "available_end": str(daily_req["TradeDate"].max()) if not daily_req.empty else None,
                    "requested_weekdays_approx": daily_requested_weekdays,
                    "complete_requested_span": daily_history_complete,
                    "progressive_backfill": True,
                },
                "session_coverage": {
                    "daily_anchor_sessions": total_sessions,
                    "daily_anchor_state": daily_authority_state,
                    "official_daily_sessions": len(_daily_anchor_map(official_daily_req)),
                    "independent_daily_sessions": len(_daily_anchor_map(independent_daily_req)),
                    "intraday_covered_sessions": covered_sessions,
                    "coverage_pct": coverage_pct,
                },
                "circuit_breakers": {k: v.snapshot() for k, v in self.breakers.items()},
                "provenance_store": provenance_store,
                "acquisition_ledger": str(ledger.path),
                "validation_ledger": str(validation_path),
                "secondary_credentials": {
                    "openchart_auth_required": False,
                    "nse_direct_token_configured": bool(os.getenv("NEOWAVE_NSE_TOKEN")),
                    "upstox_token_configured": bool(os.getenv("UPSTOX_ACCESS_TOKEN")),
                    "angel_configured": bool(os.getenv("ANGEL_API_KEY") and os.getenv("ANGEL_JWT_TOKEN") and os.getenv("ANGEL_SYMBOL_TOKEN")),
                },
            },
        })
        manifest_path = cache_dir / "NEOWAVE_INPUT_MANIFEST_V11_4_MARE.json"
        _atomic_json(manifest_path, manifest)
        manifest["manifest_path"] = str(manifest_path)
        manifest["manifest_sha256"] = V10.sha256_file(manifest_path)
        return manifest, frames


def _print_summary(manifest, frames):
    print("\n" + "=" * 100)
    print("$NEOWAVE V11.4 MARE Independent Daily Bootstrap - ACQUISITION & RECOVERY SUMMARY")
    print("=" * 100)
    print(f"Status: {manifest['status']}")
    print(f"Instrument: {manifest['instrument']['exchange']}:{manifest['instrument']['symbol']}")
    mare = manifest.get("mare", {})
    print(f"ISIN: {mare.get('isin')}")
    print(f"Recovered rows: {mare.get('recovered_rows', 0)} | sources={mare.get('recovered_sources', [])}")
    cov = mare.get("session_coverage", {})
    print(f"Intraday session coverage: {cov.get('intraday_covered_sessions', 0)}/{cov.get('daily_anchor_sessions', cov.get('official_daily_sessions', 0))} = {cov.get('coverage_pct', 0)}%")
    for tf in ("1H", "3H", "1D", "1W", "1M"):
        st = manifest["timeframes"][tf]
        print(f"{tf:>3}: {len(frames[tf]):>7,} bars | {st.get('first')} -> {st.get('last')} | {st.get('status')}")
    print(f"Manifest: {manifest['manifest_path']}")


def main():
    ap = argparse.ArgumentParser(description="$NEOWAVE V11.4 MARE independent daily bootstrap autonomous market-data engine")
    ap.add_argument("--exchange", default="NSE", choices=["NSE", "BSE", "nse", "bse"])
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--cache-root", default=V10.DEFAULT_CACHE_ROOT)
    ap.add_argument("--output-dir")
    ap.add_argument("--no-charts", action="store_true")
    args = ap.parse_args()

    engine = NEOWAVEV11MAREInput(cache_root=args.cache_root)
    manifest, frames = engine.prepare(
        args.exchange, args.symbol, args.start, args.end,
        output_dir=args.output_dir, generate_charts=not args.no_charts,
    )
    _print_summary(manifest, frames)


if __name__ == "__main__":
    main()
