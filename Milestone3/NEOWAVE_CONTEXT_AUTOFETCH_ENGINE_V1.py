#!/usr/bin/env python3
"""NEOWAVE Context AutoFetch Engine CAE-1.0.

Adds autonomous supporting-data acquisition for:
- DPA-1.0: NSE delivery/participation history from official exchange reports.
- BRA-1.0: market/sector benchmark OHLC for relative-strength calculations.
- OFE-1.0: order-flow source contract/status only; no OHLCV inference.

This engine is supporting/context only. It can never mutate the canonical NEOWAVE
wave count or structural state.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

import pandas as pd
import requests

CAE_VERSION = "CAE-1.0"
DPA_VERSION = "DPA-1.0"
BRA_VERSION = "BRA-1.0"
OFE_VERSION = "OFE-1.0"

DEFAULT_DELIVERY_SESSIONS = int(os.getenv("NEOWAVE_DELIVERY_TARGET_SESSIONS", "60"))
DEFAULT_DELIVERY_LOOKBACK_DAYS = int(os.getenv("NEOWAVE_DELIVERY_LOOKBACK_DAYS", "110"))
REQUEST_TIMEOUT = float(os.getenv("NEOWAVE_CONTEXT_REQUEST_TIMEOUT", "10"))
DELIVERY_WORKERS = max(1, min(int(os.getenv("NEOWAVE_DELIVERY_WORKERS", "4")), 6))

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
)

# Yahoo ticker mapping for supporting benchmark context. These mappings are
# deliberately conservative. Unknown sectors remain explicit rather than being
# silently mapped to an unrelated index.
BENCHMARK_ALIASES = {
    "NIFTY 50": "^NSEI",
    "NIFTY50": "^NSEI",
    "NIFTY BANK": "^NSEBANK",
    "BANK NIFTY": "^NSEBANK",
    "NIFTY IT": "^CNXIT",
    "NIFTY PHARMA": "^CNXPHARMA",
    "NIFTY AUTO": "^CNXAUTO",
    "NIFTY FMCG": "^CNXFMCG",
    "NIFTY METAL": "^CNXMETAL",
    "NIFTY REALTY": "^CNXREALTY",
    "NIFTY ENERGY": "^CNXENERGY",
    "NIFTY MEDIA": "^CNXMEDIA",
    "NIFTY PSU BANK": "^CNXPSUBANK",
    "NIFTY INFRA": "^CNXINFRA",
    "NIFTY INFRASTRUCTURE": "^CNXINFRA",
    "SENSEX": "^BSESN",
    "BSE SENSEX": "^BSESN",
}

SECTOR_TO_BENCHMARK = {
    "PHARMA": "NIFTY PHARMA",
    "PHARMACEUTICAL": "NIFTY PHARMA",
    "HEALTHCARE": "NIFTY PHARMA",
    "BANK": "NIFTY BANK",
    "BANKING": "NIFTY BANK",
    "INFORMATION TECHNOLOGY": "NIFTY IT",
    "IT": "NIFTY IT",
    "SOFTWARE": "NIFTY IT",
    "AUTO": "NIFTY AUTO",
    "AUTOMOBILE": "NIFTY AUTO",
    "FMCG": "NIFTY FMCG",
    "CONSUMER STAPLES": "NIFTY FMCG",
    "METAL": "NIFTY METAL",
    "METALS": "NIFTY METAL",
    "REALTY": "NIFTY REALTY",
    "REAL ESTATE": "NIFTY REALTY",
    "ENERGY": "NIFTY ENERGY",
    "OIL & GAS": "NIFTY ENERGY",
    "OIL AND GAS": "NIFTY ENERGY",
    "MEDIA": "NIFTY MEDIA",
    "PSU BANK": "NIFTY PSU BANK",
    "INFRASTRUCTURE": "NIFTY INFRASTRUCTURE",
    "CONSTRUCTION": "NIFTY INFRASTRUCTURE",
}


def _norm_text(x: Any) -> str:
    return re.sub(r"\s+", " ", str(x or "").strip().upper())


def _num(v: Any) -> Optional[float]:
    try:
        x = float(str(v).replace(",", "").strip())
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/csv,text/plain,application/octet-stream,*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/all-reports/",
        "Connection": "keep-alive",
    })
    return s


def _cache_read(path: Path) -> Optional[str]:
    try:
        if path.exists() and path.stat().st_size > 0:
            return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        pass
    return None


def _cache_write(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


def _fetch_text(session: requests.Session, urls, timeout=REQUEST_TIMEOUT) -> Tuple[Optional[str], Optional[str], str]:
    last = "NOT_ATTEMPTED"
    for url in urls:
        try:
            r = session.get(url, timeout=timeout)
            if r.status_code == 200 and r.content:
                for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
                    try:
                        return r.content.decode(enc), url, "OK"
                    except UnicodeDecodeError:
                        continue
                return r.content.decode("latin1", errors="replace"), url, "OK_DECODE_REPLACED"
            last = f"HTTP_{r.status_code}"
        except requests.Timeout:
            last = "TIMEOUT"
        except requests.RequestException:
            last = "NETWORK_ERROR"
        except Exception as exc:
            last = f"ERROR_{type(exc).__name__}"
    return None, None, last


def _parse_sec_bhavdata(text: str, symbol: str) -> Optional[Dict[str, Any]]:
    """Parse NSE Full Bhavcopy and Security Deliverable data CSV."""
    if not text:
        return None
    try:
        sample = text[:8192]
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",|;\t").delimiter
        except csv.Error:
            delimiter = ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        if not reader.fieldnames:
            return None
        hmap = {_norm_text(h).replace(" ", "_"): h for h in reader.fieldnames if h}
        aliases = {
            "symbol": ["SYMBOL", "TCKRSYMB"],
            "series": ["SERIES", "SCTYSRS"],
            "close": ["CLOSE_PRICE", "CLOSE", "CLSPRIC"],
            "traded": ["TTL_TRD_QNTY", "TTLTRADGVOL", "TOTTRDQTY", "TOTAL_TRADED_QUANTITY"],
            "delivery": ["DELIV_QTY", "DELIVERY_QTY", "DELIVERABLE_QTY", "DELIVERABLE_QUANTITY"],
            "delivery_pct": ["DELIV_PER", "DELIVERY_PER", "DELIVERY_PCT", "DELIVERABLE_PERCENTAGE"],
        }
        def pick(key):
            for a in aliases[key]:
                if a in hmap:
                    return hmap[a]
            return None
        sk, serk = pick("symbol"), pick("series")
        if not sk:
            return None
        target = _norm_text(symbol).replace(".NS", "")
        for row in reader:
            if _norm_text(row.get(sk)).replace(".NS", "") != target:
                continue
            if serk and _norm_text(row.get(serk)) not in {"", "EQ", "BE", "BZ"}:
                continue
            traded = _num(row.get(pick("traded"))) if pick("traded") else None
            delivery = _num(row.get(pick("delivery"))) if pick("delivery") else None
            pct = _num(row.get(pick("delivery_pct"))) if pick("delivery_pct") else None
            if pct is None and traded not in (None, 0) and delivery is not None:
                pct = delivery / traded * 100.0
            if pct is None:
                return None
            return {
                "Close": _num(row.get(pick("close"))) if pick("close") else None,
                "TradedVolume": traded,
                "DeliveryVolume": delivery,
                "DeliveryPct": pct,
                "route": "NSE_SEC_BHAVDATA_FULL",
            }
    except Exception:
        return None
    return None


def _parse_mto(text: str, symbol: str) -> Optional[Dict[str, Any]]:
    """Parse NSE Security-wise Delivery Positions MTO DAT.

    Typical data rows are comma-separated and contain record type, serial,
    symbol, series, traded quantity, deliverable quantity, and deliverable %.
    Header/comment rows are ignored.
    """
    target = _norm_text(symbol).replace(".NS", "")
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or "," not in line:
            continue
        try:
            cols = next(csv.reader([line]))
        except Exception:
            continue
        cols = [c.strip().strip('"') for c in cols]
        if len(cols) < 7:
            continue
        # Find the symbol position rather than assuming a fixed prefix forever.
        idx = None
        for i, c in enumerate(cols[:6]):
            if _norm_text(c).replace(".NS", "") == target:
                idx = i
                break
        if idx is None:
            continue
        # Current MTO layout normally puts series/traded/delivery/pct after symbol.
        if idx + 4 >= len(cols):
            continue
        traded = _num(cols[idx + 2])
        delivery = _num(cols[idx + 3])
        pct = _num(cols[idx + 4])
        if pct is None and traded not in (None, 0) and delivery is not None:
            pct = delivery / traded * 100.0
        if pct is None:
            continue
        return {
            "Close": None,
            "TradedVolume": traded,
            "DeliveryVolume": delivery,
            "DeliveryPct": pct,
            "route": "NSE_MTO_SECURITY_WISE_DELIVERY",
        }
    return None


def _delivery_urls(day: dt.date):
    ddmmyyyy = day.strftime("%d%m%Y")
    # Both reports are explicitly listed by NSE's current All Reports surface.
    return {
        "sec_bhav": [
            f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv",
            f"https://archives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv",
        ],
        "mto": [
            f"https://nsearchives.nseindia.com/archives/equities/mto/MTO_{ddmmyyyy}.DAT",
            f"https://archives.nseindia.com/archives/equities/mto/MTO_{ddmmyyyy}.DAT",
        ],
    }



def _fetch_nse_delivery_api(symbol: str, start_date: dt.date, end_date: dt.date, cache_root: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Primary DPA route: NSE security-wise historical price/volume/deliverable API.

    This is the same NSE report family that exposes COP_DELIV_QTY/COP_DELIV_PERC.
    It is preferred over per-day report archives because one bounded request can
    return the complete recent history required by participation metrics.
    """
    symbol = _norm_text(symbol).replace(".NS", "")
    cache = cache_root / "delivery_api" / f"{symbol}_{start_date:%Y%m%d}_{end_date:%Y%m%d}.json"
    payload = None
    if cache.exists():
        try:
            payload = json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            payload = None
    route_status = "CACHE_HIT" if payload is not None else "NOT_ATTEMPTED"
    if payload is None:
        sess = _session()
        sess.headers.update({"Accept":"application/json,text/plain,*/*", "Referer":"https://www.nseindia.com/report-detail/eq_security", "X-Requested-With":"XMLHttpRequest"})
        try:
            try:
                sess.get("https://www.nseindia.com/report-detail/eq_security", timeout=min(REQUEST_TIMEOUT, 8))
            except Exception:
                pass
            r = sess.get(
                "https://www.nseindia.com/api/historicalOR/generateSecurityWiseHistoricalData",
                params={
                    "symbol": symbol,
                    "from": start_date.strftime("%d-%m-%Y"),
                    "to": end_date.strftime("%d-%m-%Y"),
                    "type": "priceVolumeDeliverable",
                    "series": "ALL",
                },
                timeout=REQUEST_TIMEOUT,
            )
            if r.status_code == 200:
                payload = r.json()
                route_status = "OK"
                try:
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    tmp = cache.with_suffix(".tmp")
                    tmp.write_text(json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8")
                    os.replace(tmp, cache)
                except Exception:
                    pass
            else:
                route_status = f"HTTP_{r.status_code}"
        except requests.Timeout:
            route_status = "TIMEOUT"
        except requests.RequestException:
            route_status = "NETWORK_ERROR"
        except Exception as exc:
            route_status = f"ERROR_{type(exc).__name__}"
    data = payload.get("data", []) if isinstance(payload, Mapping) else []
    rows = []
    for rec in data if isinstance(data, list) else []:
        if not isinstance(rec, Mapping):
            continue
        pct = _num(rec.get("COP_DELIV_PERC"))
        qty = _num(rec.get("COP_DELIV_QTY"))
        traded = _num(rec.get("CH_TOT_TRADED_QTY"))
        if pct is None and traded not in (None, 0) and qty is not None:
            pct = qty / traded * 100.0
        if pct is None:
            continue
        date_v = rec.get("CH_TIMESTAMP") or rec.get("mTIMESTAMP") or rec.get("TIMESTAMP") or rec.get("Date")
        # Parse ISO/standard ordering first; retain dayfirst=False so the Windows
        # / Pandas hot path stays warning-free and deterministic. A mixed-format
        # fallback still uses the same non-dayfirst convention.
        date_p = pd.to_datetime(date_v, errors="coerce", dayfirst=False)
        if pd.isna(date_p):
            date_p = pd.to_datetime(date_v, errors="coerce", format="mixed", dayfirst=False)
        if pd.isna(date_p):
            continue
        rows.append({
            "Date": date_p.normalize(),
            "Close": _num(rec.get("CH_CLOSING_PRICE") or rec.get("CLOSE") or rec.get("Close")),
            "TradedVolume": traded,
            "DeliveryVolume": qty,
            "DeliveryPct": pct,
            "Source": "NSE_HISTORICAL_PRICE_VOLUME_DELIVERABLE_API",
            "Status": route_status,
            "route": "NSE_HISTORICALOR_PRICE_VOLUME_DELIVERABLE",
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("Date").drop_duplicates("Date", keep="last").reset_index(drop=True)
    return df, {
        "route": "NSE_HISTORICALOR_PRICE_VOLUME_DELIVERABLE",
        "status": "READY" if not df.empty else route_status,
        "rows": int(len(df)),
        "fields": ["COP_DELIV_QTY", "COP_DELIV_PERC", "CH_TOT_TRADED_QTY", "CH_CLOSING_PRICE"],
    }

def fetch_nse_delivery_history(
    symbol: str,
    end_date: Optional[dt.date] = None,
    target_sessions: int = DEFAULT_DELIVERY_SESSIONS,
    lookback_days: int = DEFAULT_DELIVERY_LOOKBACK_DAYS,
    cache_root: str | Path = ".neowave_context_cache",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Fetch official NSE delivery history, fail-closed on source failure."""
    end_date = end_date or dt.date.today()
    start_date = end_date - dt.timedelta(days=max(lookback_days, target_sessions * 2))
    symbol = _norm_text(symbol).replace(".NS", "")
    root = Path(cache_root)
    api_df, api_meta = _fetch_nse_delivery_api(symbol, start_date, end_date, root)
    if len(api_df) >= min(20, target_sessions):
        api_df = api_df.tail(target_sessions).reset_index(drop=True) if target_sessions > 0 else api_df
        return api_df, {
            "engine": DPA_VERSION, "exchange": "NSE", "symbol": symbol, "status": "READY",
            "sessions": int(len(api_df)), "target_sessions": int(target_sessions),
            "source_policy": "OFFICIAL_NSE_REPORTS_ONLY",
            "primary_route": api_meta,
            "fallback_routes": ["Full Bhavcopy and Security Deliverable data", "Security-wise Delivery Positions (MTO)"],
            "structural_mutation_allowed": False,
        }
    cache_root = root / "delivery" / "NSE"

    days = []
    d = start_date
    while d <= end_date:
        if d.weekday() < 5:
            days.append(d)
        d += dt.timedelta(days=1)

    def one(day: dt.date):
        s = _session()
        daykey = day.strftime("%Y%m%d")
        # Prefer the combined price+deliverable report because it also supplies Close.
        sec_cache = cache_root / f"sec_bhavdata_full_{daykey}.csv"
        text = _cache_read(sec_cache)
        src_url = "CACHE"
        status = "CACHE_HIT" if text else None
        if not text:
            text, src_url, status = _fetch_text(s, _delivery_urls(day)["sec_bhav"])
            if text:
                _cache_write(sec_cache, text)
        row = _parse_sec_bhavdata(text or "", symbol)
        if row:
            row.update({"Date": day, "Source": src_url or "CACHE", "Status": status or "OK"})
            return row

        mto_cache = cache_root / f"MTO_{daykey}.DAT"
        mto = _cache_read(mto_cache)
        mto_url = "CACHE"
        mto_status = "CACHE_HIT" if mto else None
        if not mto:
            mto, mto_url, mto_status = _fetch_text(s, _delivery_urls(day)["mto"])
            if mto:
                _cache_write(mto_cache, mto)
        row = _parse_mto(mto or "", symbol)
        if row:
            row.update({"Date": day, "Source": mto_url or "CACHE", "Status": mto_status or "OK"})
            return row
        return None

    rows = []
    # Search backwards so enough recent sessions are found quickly, but materialize
    # results in chronological order.
    with ThreadPoolExecutor(max_workers=DELIVERY_WORKERS) as ex:
        futs = {ex.submit(one, day): day for day in reversed(days)}
        for fut in as_completed(futs):
            try:
                row = fut.result()
            except Exception:
                row = None
            if row:
                rows.append(row)
    rows = sorted(rows, key=lambda r: r["Date"])
    if target_sessions > 0:
        rows = rows[-target_sessions:]
    df = pd.DataFrame(rows)
    if not df.empty:
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    manifest = {
        "engine": DPA_VERSION,
        "exchange": "NSE",
        "symbol": symbol,
        "status": "READY" if len(df) >= min(20, target_sessions) else ("PARTIAL" if len(df) else "SOURCE_NOT_AVAILABLE"),
        "sessions": int(len(df)),
        "target_sessions": int(target_sessions),
        "source_policy": "OFFICIAL_NSE_REPORTS_ONLY",
        "primary_route": api_meta,
        "routes": ["NSE historicalOR priceVolumeDeliverable API", "Full Bhavcopy and Security Deliverable data", "Security-wise Delivery Positions (MTO)"],
        "structural_mutation_allowed": False,
    }
    return df, manifest


def market_benchmark_name(exchange: str) -> str:
    return "BSE SENSEX" if _norm_text(exchange) == "BSE" else "NIFTY 50"


def infer_sector_benchmark(sector: Optional[str], sector_intelligence_input: Optional[Mapping[str, Any]] = None) -> Optional[str]:
    if isinstance(sector_intelligence_input, Mapping):
        sec = sector_intelligence_input.get("sector")
        if isinstance(sec, Mapping):
            explicit = sec.get("benchmark_symbol") or sec.get("benchmark") or sec.get("index")
            if explicit:
                return _norm_text(explicit)
            if not sector:
                sector = sec.get("name")
    s = _norm_text(sector)
    if not s:
        return None
    # Exact/contains matching, longest keys first to avoid generic BANK taking PSU BANK.
    for key in sorted(SECTOR_TO_BENCHMARK, key=len, reverse=True):
        if key in s:
            return SECTOR_TO_BENCHMARK[key]
    if s.startswith("NIFTY "):
        return s
    return None


def _benchmark_yahoo_symbol(name: str) -> Optional[str]:
    n = _norm_text(name)
    if n in BENCHMARK_ALIASES:
        return BENCHMARK_ALIASES[n]
    # Allow a caller to provide an explicit Yahoo-style index symbol.
    if n.startswith("^"):
        return n
    return None


def _download_benchmark_yf(name: str, start: dt.date, end: dt.date) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    ticker = _benchmark_yahoo_symbol(name)
    if not ticker:
        return pd.DataFrame(), {"benchmark": name, "status": "NO_PROVIDER_MAPPING"}
    try:
        import yfinance as yf
    except Exception as exc:
        return pd.DataFrame(), {"benchmark": name, "ticker": ticker, "status": "YFINANCE_NOT_INSTALLED", "error": str(exc)}
    try:
        kwargs = dict(
            tickers=ticker, start=str(start), end=str(end + dt.timedelta(days=1)),
            interval="1d", auto_adjust=False, actions=False, progress=False,
            threads=False, group_by="column",
        )
        try:
            raw = yf.download(timeout=12, **kwargs)
        except TypeError:
            raw = yf.download(**kwargs)
        if raw is None or raw.empty:
            return pd.DataFrame(), {"benchmark": name, "ticker": ticker, "status": "NO_DATA"}
        if isinstance(raw.columns, pd.MultiIndex):
            # yfinance may return (Price,Ticker) or (Ticker,Price).
            picked = None
            for lvl in range(raw.columns.nlevels):
                vals = list(map(str, raw.columns.get_level_values(lvl)))
                if ticker in vals:
                    try:
                        picked = raw.xs(ticker, axis=1, level=lvl, drop_level=True)
                        break
                    except Exception:
                        pass
            if picked is not None:
                raw = picked
            else:
                raw.columns = raw.columns.get_level_values(0)
        x = raw.reset_index()
        date_col = "Date" if "Date" in x.columns else x.columns[0]
        out = pd.DataFrame({
            "Timestamp": pd.to_datetime(x[date_col], errors="coerce"),
            "Open": pd.to_numeric(x.get("Open"), errors="coerce"),
            "High": pd.to_numeric(x.get("High"), errors="coerce"),
            "Low": pd.to_numeric(x.get("Low"), errors="coerce"),
            "Close": pd.to_numeric(x.get("Close"), errors="coerce"),
            "Volume": pd.to_numeric(x.get("Volume"), errors="coerce"),
        }).dropna(subset=["Timestamp", "Open", "High", "Low", "Close"])
        return out.reset_index(drop=True), {
            "benchmark": name, "ticker": ticker, "provider": "YAHOO_FINANCE_YFINANCE",
            "authority": 70, "adjustment_basis": "RAW", "status": "READY" if len(out) >= 21 else "INSUFFICIENT_HISTORY",
            "rows": int(len(out)), "structural_mutation_allowed": False,
        }
    except Exception as exc:
        return pd.DataFrame(), {"benchmark": name, "ticker": ticker, "status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}


def fetch_benchmark_history(
    exchange: str,
    stock_daily: pd.DataFrame,
    sector: Optional[str] = None,
    sector_intelligence_input: Optional[Mapping[str, Any]] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Autofetch market and sector benchmark daily OHLC for supporting RS."""
    if stock_daily is None or stock_daily.empty:
        return pd.DataFrame(), pd.DataFrame(), {
            "engine": BRA_VERSION, "status": "BLOCKED_NO_STOCK_DAILY", "structural_mutation_allowed": False
        }
    tcol = "Timestamp" if "Timestamp" in stock_daily.columns else ("Date" if "Date" in stock_daily.columns else stock_daily.columns[0])
    ts = pd.to_datetime(stock_daily[tcol], errors="coerce").dropna()
    if ts.empty:
        return pd.DataFrame(), pd.DataFrame(), {"engine": BRA_VERSION, "status": "BLOCKED_NO_DATE_RANGE", "structural_mutation_allowed": False}
    start = ts.min().date() - dt.timedelta(days=14)
    end = ts.max().date()
    market_name = market_benchmark_name(exchange)
    sector_name = infer_sector_benchmark(sector, sector_intelligence_input)
    market, market_meta = _download_benchmark_yf(market_name, start, end)
    sector_df, sector_meta = (pd.DataFrame(), {"status": "NO_SECTOR_MAPPING"})
    if sector_name:
        sector_df, sector_meta = _download_benchmark_yf(sector_name, start, end)
    status = "READY" if not market.empty else "SOURCE_NOT_AVAILABLE"
    return market, sector_df, {
        "engine": BRA_VERSION,
        "status": status,
        "market": market_meta,
        "sector": sector_meta,
        "sector_benchmark_name": sector_name,
        "source_policy": "SUPPORTING_RS_ONLY_LOWER_AUTHORITY_ALLOWED_WITH_PROVENANCE",
        "structural_mutation_allowed": False,
    }


def order_flow_status(order_flow: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if order_flow:
        return {
            "engine": OFE_VERSION, "status": "SUPPLIED_OR_CONNECTED", "structural_mutation_allowed": False,
            "ohlcv_inference_allowed": False,
        }
    return {
        "engine": OFE_VERSION,
        "status": "OPTIONAL_FEED_NOT_CONNECTED",
        "required_for_structural_analysis": False,
        "ohlcv_inference_allowed": False,
        "accepted_evidence": ["tick trades with aggressor flag", "tick trades plus contemporaneous bid/ask", "licensed historical tick/order-book feed"],
        "structural_mutation_allowed": False,
    }


def autofetch_context(
    exchange: str,
    symbol: str,
    stock_daily: pd.DataFrame,
    sector: Optional[str] = None,
    sector_intelligence_input: Optional[Mapping[str, Any]] = None,
    delivery_df: Optional[pd.DataFrame] = None,
    benchmark_df: Optional[pd.DataFrame] = None,
    sector_benchmark_df: Optional[pd.DataFrame] = None,
    order_flow: Optional[Mapping[str, Any]] = None,
    cache_root: str | Path = ".neowave_context_cache",
) -> Dict[str, Any]:
    """Fill missing supporting context without overwriting supplied evidence."""
    delivery = delivery_df.copy() if isinstance(delivery_df, pd.DataFrame) else pd.DataFrame()
    benchmark = benchmark_df.copy() if isinstance(benchmark_df, pd.DataFrame) else pd.DataFrame()
    sector_benchmark = sector_benchmark_df.copy() if isinstance(sector_benchmark_df, pd.DataFrame) else pd.DataFrame()
    manifest: Dict[str, Any] = {"engine": CAE_VERSION, "structural_mutation_allowed": False}

    if delivery.empty:
        if _norm_text(exchange) == "NSE":
            end = None
            if stock_daily is not None and not stock_daily.empty:
                tc = "Timestamp" if "Timestamp" in stock_daily.columns else ("Date" if "Date" in stock_daily.columns else None)
                if tc:
                    t = pd.to_datetime(stock_daily[tc], errors="coerce").dropna()
                    if not t.empty:
                        end = t.max().date()
            delivery, dmeta = fetch_nse_delivery_history(symbol, end_date=end, cache_root=cache_root)
        else:
            dmeta = {
                "engine": DPA_VERSION, "exchange": _norm_text(exchange), "status": "NO_VERIFIED_AUTOFETCH_ROUTE",
                "note": "BSE delivery autofetch is not enabled until an exchange-authorized stable report route is verified.",
                "structural_mutation_allowed": False,
            }
    else:
        dmeta = {"engine": DPA_VERSION, "status": "SUPPLIED", "sessions": int(len(delivery)), "structural_mutation_allowed": False}
    manifest["delivery_participation"] = dmeta

    if benchmark.empty or sector_benchmark.empty:
        m, s, bmeta = fetch_benchmark_history(exchange, stock_daily, sector, sector_intelligence_input)
        if benchmark.empty and not m.empty:
            benchmark = m
        if sector_benchmark.empty and not s.empty:
            sector_benchmark = s
    else:
        bmeta = {"engine": BRA_VERSION, "status": "SUPPLIED", "structural_mutation_allowed": False}
    manifest["benchmark_relative_strength"] = bmeta
    manifest["order_flow"] = order_flow_status(order_flow)
    manifest["status"] = "READY" if (not delivery.empty and not benchmark.empty) else "PARTIAL"

    return {
        "delivery_df": delivery,
        "benchmark_df": benchmark,
        "sector_benchmark_df": sector_benchmark,
        "order_flow": dict(order_flow or {}),
        "manifest": manifest,
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="NEOWAVE CAE-1.0 supporting-context autofetch")
    ap.add_argument("--exchange", default="NSE")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--daily-csv", required=True)
    ap.add_argument("--sector")
    ap.add_argument("--cache-root", default=".neowave_context_cache")
    ap.add_argument("--output-dir", required=True)
    a = ap.parse_args()
    daily = pd.read_csv(a.daily_csv)
    r = autofetch_context(a.exchange, a.symbol, daily, sector=a.sector, cache_root=a.cache_root)
    out = Path(a.output_dir); out.mkdir(parents=True, exist_ok=True)
    for key, fn in [("delivery_df","DELIVERY_AUTOFETCH.csv"),("benchmark_df","MARKET_BENCHMARK_AUTOFETCH.csv"),("sector_benchmark_df","SECTOR_BENCHMARK_AUTOFETCH.csv")]:
        df = r[key]
        if isinstance(df, pd.DataFrame) and not df.empty:
            df.to_csv(out/fn, index=False)
    (out/"CONTEXT_AUTOFETCH_MANIFEST.json").write_text(json.dumps(r["manifest"], indent=2, default=str), encoding="utf-8")
    print(json.dumps(r["manifest"], indent=2, default=str))
