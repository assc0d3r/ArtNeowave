#!/usr/bin/env python3
"""$NEOWAVE V11.6.0 MARE Exchange + Yahoo/yfinance Recovery Fusion.

Cumulative patch over V11.5.1.

Design goals
------------
* Preserve NSE/BSE exchange-native routes and cache as higher-authority sources.
* Add Yahoo Finance through yfinance as an automatic lower-authority OHLC recovery route.
* Never silently replace valid exchange-native observations.
* Use RAW Yahoo OHLC (auto_adjust=False) for structural analysis; retain adjustment diagnostics.
* Build 3H only through the canonical session-aware resampler anchored to the Indian cash session.
* Promote Yahoo intraday to structural use only after daily-anchor reconciliation when an
  exchange-derived daily anchor exists. Same-provider Yahoo daily+intraday is provisional.
* Never synthesize intraday from daily data and never use a developing bar.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import math
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

HERE = Path(__file__).resolve().parent
V115_PATH = HERE / "NEOWAVE_V11_5_1_MARE_EXCHANGE_NATIVE_FUSION.py"
spec = importlib.util.spec_from_file_location("neowave_v1151_base", V115_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Unable to load {V115_PATH}")
V115 = importlib.util.module_from_spec(spec)
sys.modules["neowave_v1151_base"] = V115
spec.loader.exec_module(V115)
V10 = V115.V10

ENGINE_VERSION = "11.6.0-MARE-EXCHANGE-YFINANCE-RECOVERY-FUSION"
MARE_SCHEMA_VERSION = "MARE-1.6.0-EXCHANGE-YFINANCE-RECOVERY-FUSION"
YF_PRIORITY = 70
YF_SOURCE = "YFINANCE_OHLC_FALLBACK"
YF_SOURCE_FAMILY = "YAHOO_FINANCE"
YF_TRANSPORT = "YFINANCE"
YF_INTRADAY_LOOKBACK_DAYS = int(os.getenv("NEOWAVE_YF_60M_LOOKBACK_DAYS", "59"))
DEFAULT_PRICE_TICK = float(os.getenv("NEOWAVE_PRICE_TICK", "0.05"))
DEFAULT_PRICE_TICKS_TOLERANCE = int(os.getenv("NEOWAVE_PRICE_TICKS_TOLERANCE", "1"))
PROVIDER_MIN_DATE = dt.date.fromisoformat(os.getenv("NEOWAVE_MIN_DATA_DATE", "1980-01-01"))
PROVIDER_MAX_DATE_OFFSET_DAYS = int(os.getenv("NEOWAVE_MAX_FUTURE_DAYS", "2"))


def _provider_date(value: Any, field: str) -> dt.date:
    """Parse provider dates fail-closed; reject nanosecond-epoch 1969/1970 artifacts."""
    if isinstance(value, (dt.datetime, dt.date)):
        out = value.date() if isinstance(value, dt.datetime) else value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        x=float(value)
        if not math.isfinite(x):
            raise RuntimeError(f"INVALID_DATA_DATE:{field}:{value}")
        # Unix seconds are accepted only when clearly epoch-like. Other numeric
        # inputs are rejected instead of letting pandas interpret them as ns.
        if abs(x) < 1e8:
            raise RuntimeError(f"INVALID_DATA_DATE:{field}:{value}:numeric_value_not_supported")
        try:
            out=dt.datetime.fromtimestamp(x, tz=dt.timezone.utc).date()
        except Exception as exc:
            raise RuntimeError(f"INVALID_DATA_DATE:{field}:{value}:{exc}") from exc
    else:
        try:
            out=V10.as_date(value)
        except Exception as exc:
            raise RuntimeError(f"INVALID_DATA_DATE:{field}:{value}:{exc}") from exc
    max_date=dt.date.today()+dt.timedelta(days=PROVIDER_MAX_DATE_OFFSET_DAYS)
    if out < PROVIDER_MIN_DATE or out > max_date:
        raise RuntimeError(f"INVALID_DATA_DATE_WINDOW:{field}={out}:allowed={PROVIDER_MIN_DATE}..{max_date}")
    return out


def _validate_provider_window(start, end) -> tuple[dt.date, dt.date]:
    start_d=_provider_date(start,"start")
    end_d=_provider_date(end,"end")
    if start_d > end_d:
        raise RuntimeError(f"INVALID_DATA_DATE_WINDOW:start={start_d}:end={end_d}")
    return start_d,end_d


def _atomic_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _sha256_obj(obj) -> str:
    b = json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(b).hexdigest()


def _yf_ticker(exchange: str, symbol: str) -> str:
    exchange = exchange.strip().upper()
    s = symbol.strip().upper()
    if s.endswith(".NS") or s.endswith(".BO"):
        s = s.rsplit(".", 1)[0]
    if exchange == "NSE":
        return f"{s}.NS"
    if exchange == "BSE":
        return f"{s}.BO"
    raise ValueError("exchange must be NSE or BSE")


def _flatten_yf(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        levels = [list(map(str, out.columns.get_level_values(i))) for i in range(out.columns.nlevels)]
        picked = None
        for level in range(out.columns.nlevels):
            if ticker in levels[level]:
                try:
                    picked = out.xs(ticker, axis=1, level=level, drop_level=True)
                    break
                except Exception:
                    pass
        if picked is not None:
            out = picked
        elif out.columns.nlevels >= 1:
            out.columns = out.columns.get_level_values(0)
    return out


def _download_yf(ticker: str, start: dt.date, end: dt.date, interval: str) -> pd.DataFrame:
    start, end = _validate_provider_window(start, end)
    try:
        import yfinance as yf  # lazy optional dependency
    except Exception as exc:
        raise RuntimeError("YFINANCE_NOT_INSTALLED: pip install yfinance") from exc

    kwargs = dict(
        tickers=ticker,
        start=str(start),
        end=str(end + dt.timedelta(days=1)),
        interval=interval,
        auto_adjust=False,
        actions=False,
        progress=False,
        threads=False,
        group_by="column",
    )
    try:
        df = yf.download(timeout=12, **kwargs)
    except TypeError:
        df = yf.download(**kwargs)
    return _flatten_yf(df, ticker)


def _yf_daily(exchange: str, symbol: str, start_d: dt.date, end_d: dt.date) -> Tuple[pd.DataFrame, dict]:
    ticker = _yf_ticker(exchange, symbol)
    raw = _download_yf(ticker, start_d, end_d, "1d")
    if raw.empty:
        return pd.DataFrame(columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"]), {
            "ticker": ticker, "status": "NO_DATA", "adjustment_basis": "RAW"
        }
    x = raw.reset_index()
    date_col = "Date" if "Date" in x.columns else x.columns[0]
    work = pd.DataFrame({
        "TradeDate": pd.to_datetime(x[date_col], errors="coerce").dt.date,
        "Open": pd.to_numeric(x.get("Open"), errors="coerce"),
        "High": pd.to_numeric(x.get("High"), errors="coerce"),
        "Low": pd.to_numeric(x.get("Low"), errors="coerce"),
        "Close": pd.to_numeric(x.get("Close"), errors="coerce"),
        "Volume": pd.to_numeric(x.get("Volume"), errors="coerce") if "Volume" in x else None,
    })
    daily = V10.normalize_daily_raw(work)
    adjustment_rows = 0
    max_adjustment_pct = 0.0
    if "Adj Close" in x and "Close" in x:
        c = pd.to_numeric(x["Close"], errors="coerce")
        a = pd.to_numeric(x["Adj Close"], errors="coerce")
        valid = c.notna() & a.notna() & (c != 0)
        if valid.any():
            diff = ((a[valid] / c[valid]) - 1.0).abs() * 100.0
            adjustment_rows = int((diff > 1e-9).sum())
            max_adjustment_pct = float(diff.max()) if len(diff) else 0.0
    return daily, {
        "ticker": ticker,
        "status": "SUCCESS" if not daily.empty else "NO_DATA",
        "rows": int(len(daily)),
        "adjustment_basis": "RAW",
        "auto_adjust": False,
        "adjusted_close_available": bool("Adj Close" in x.columns),
        "rows_with_adj_close_difference": adjustment_rows,
        "max_abs_adj_close_difference_pct": max_adjustment_pct,
    }


def _yf_60m(exchange: str, symbol: str, start_d: dt.date, end_d: dt.date) -> Tuple[pd.DataFrame, dict]:
    ticker = _yf_ticker(exchange, symbol)
    bounded_start = max(start_d, end_d - dt.timedelta(days=max(1, YF_INTRADAY_LOOKBACK_DAYS)))
    raw = _download_yf(ticker, bounded_start, end_d, "60m")
    if raw.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]), {
            "ticker": ticker, "status": "NO_DATA", "requested_start": str(start_d),
            "fetch_start": str(bounded_start), "retention_limited": bounded_start > start_d,
        }
    x = raw.reset_index()
    time_col = "Datetime" if "Datetime" in x.columns else ("Date" if "Date" in x.columns else x.columns[0])
    work = pd.DataFrame({
        "Timestamp": x[time_col],
        "Open": x.get("Open"), "High": x.get("High"), "Low": x.get("Low"),
        "Close": x.get("Close"), "Volume": x.get("Volume"),
    })
    norm = V10.normalize_intraday_raw(work)
    return norm, {
        "ticker": ticker,
        "status": "SUCCESS" if not norm.empty else "NO_DATA",
        "rows": int(len(norm)),
        "requested_start": str(start_d),
        "fetch_start": str(bounded_start),
        "retention_limited": bool(bounded_start > start_d),
        "interval": "60m",
    }


def _has_exchange_daily_authority(exchange: str, manifest: dict, frame_1d: pd.DataFrame) -> bool:
    exchange = exchange.strip().upper()
    if frame_1d is None or frame_1d.empty:
        return False
    if exchange == "NSE":
        state = (((manifest.get("mare") or {}).get("daily_authority") or {}).get("state") or "").upper()
        return state == "NSE_OFFICIAL"
    if exchange == "BSE":
        # V11.5.1 preserves the V10 BSE route. Its canonical 1D Source explicitly
        # identifies BSE exchange-native daily/cache when that route succeeded.
        src = " ".join(map(str, frame_1d.get("Source", pd.Series(dtype=str)).dropna().unique())).upper()
        return "BSE EXCHANGE-NATIVE" in src or "BSE OFFICIAL" in src
    return False


def _frame_1d_to_anchor(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["TradeDate", "Open", "High", "Low", "Close", "Volume"])
    x = frame.copy()
    ts_col = "CandleStart" if "CandleStart" in x else "Timestamp"
    ts = pd.to_datetime(x[ts_col], errors="coerce", utc=True)
    try:
        dates = ts.dt.tz_convert(V10.IST).dt.date
    except Exception:
        dates = pd.to_datetime(x[ts_col], errors="coerce").dt.date
    out = pd.DataFrame({
        "TradeDate": dates,
        "Open": pd.to_numeric(x["Open"], errors="coerce"),
        "High": pd.to_numeric(x["High"], errors="coerce"),
        "Low": pd.to_numeric(x["Low"], errors="coerce"),
        "Close": pd.to_numeric(x["Close"], errors="coerce"),
        "Volume": pd.to_numeric(x.get("Volume"), errors="coerce") if "Volume" in x else None,
    })
    return V10.normalize_daily_raw(out)


def _reconcile_60m_to_daily(raw60: pd.DataFrame, daily_anchor: pd.DataFrame) -> Tuple[pd.DataFrame, List[dict]]:
    if raw60 is None or raw60.empty:
        return pd.DataFrame(columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"]), []
    if daily_anchor is None or daily_anchor.empty:
        return pd.DataFrame(columns=raw60.columns), [{"state": "NO_EXCHANGE_DAILY_ANCHOR", "accepted": False}]
    anchors = {r["TradeDate"]: r for _, r in daily_anchor.iterrows()}
    x = raw60.copy()
    x["SessionDate"] = x["Timestamp"].dt.tz_convert(V10.IST).dt.date
    tol = DEFAULT_PRICE_TICK * DEFAULT_PRICE_TICKS_TOLERANCE + 1e-9
    accepted = []
    events: List[dict] = []
    for d, g in x.groupby("SessionDate", sort=True):
        a = anchors.get(d)
        if a is None:
            events.append({"date": str(d), "state": "NO_EXCHANGE_DAILY_ANCHOR", "accepted": False})
            continue
        g = g.sort_values("Timestamp")
        recon = {
            "Open": float(g.iloc[0]["Open"]), "High": float(g["High"].max()),
            "Low": float(g["Low"].min()), "Close": float(g.iloc[-1]["Close"]),
            "Volume": float(pd.to_numeric(g["Volume"], errors="coerce").fillna(0).sum()),
        }
        deltas = {k: abs(float(recon[k]) - float(a[k])) for k in ("Open", "High", "Low", "Close")}
        price_ok = all(v <= tol for v in deltas.values())
        events.append({
            "date": str(d), "state": "EXACT_OR_TICK_TOLERANCE_MATCH" if price_ok else "MATERIAL_PRICE_MISMATCH",
            "accepted": bool(price_ok), "price_deltas": deltas, "price_tolerance": tol,
            "anchor_source": "EXCHANGE_DERIVED_DAILY", "reconstructed": recon,
        })
        if price_ok:
            accepted.append(g.drop(columns=["SessionDate"]))
    if not accepted:
        return pd.DataFrame(columns=raw60.columns), events
    return pd.concat(accepted, ignore_index=True).sort_values("Timestamp").drop_duplicates("Timestamp", keep="last"), events


def _save_frames(manifest: dict, frames: Dict[str, pd.DataFrame], exchange: str, symbol: str,
                 output_dir: Optional[str], cache_dir: Path, start_d: dt.date, end_d: dt.date,
                 generate_charts: bool = True) -> None:
    frames.update(V10._exclude_developing(frames))
    canonical_dir = Path(output_dir) if output_dir else cache_dir / "canonical"
    paths = V10._save_standard_frames(frames, canonical_dir, exchange, symbol)
    manifest["canonical_files"] = {
        tf: {"path": str(p), "sha256": V10.sha256_file(p), "rows": int(len(frames[tf]))}
        for tf, p in paths.items()
    }
    manifest["timeframes"] = {tf: V10._frame_stats(df, start_d, end_d) for tf, df in frames.items()}
    if generate_charts:
        charts_dir = cache_dir / "charts"
        charts = dict(manifest.get("generated_charts") or {})
        for tf in ("1M", "1W", "1D", "3H", "1H"):
            if frames.get(tf) is None or frames[tf].empty:
                continue
            cp = charts_dir / f"{exchange}_{V10._safe_symbol(symbol)}_{tf}_CANONICAL.png"
            made = V10._generate_chart(frames[tf], cp, f"{exchange}:{symbol} | {tf} | $NEOWAVE canonical OHLC")
            if made:
                charts[tf] = {"path": made, "sha256": V10.sha256_file(Path(made))}
        manifest["generated_charts"] = charts


class NEOWAVEV116MAREInput(V115.NEOWAVEV115MAREInput):
    """Exchange-first MARE with bounded Yahoo/yfinance recovery for NSE and BSE."""

    def prepare(self, exchange: str, symbol: str, start, end, output_dir=None, generate_charts=True):
        manifest, frames = super().prepare(exchange, symbol, start, end, output_dir=output_dir, generate_charts=generate_charts)
        exchange = str(exchange).strip().upper()
        symbol = str(symbol).strip().upper()
        start_d, end_d = _validate_provider_window(start, end)
        canonical_symbol = str((manifest.get("instrument") or {}).get("symbol") or symbol)
        cache_dir = self.cache_root / exchange / V10._safe_symbol(symbol)
        ledger_path = cache_dir / "yfinance_acquisition_ledger.jsonl"
        ledger_path.parent.mkdir(parents=True, exist_ok=True)

        def log(event: dict) -> None:
            event = {"ts": dt.datetime.now(dt.timezone.utc).isoformat(), **event}
            with ledger_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, default=str, ensure_ascii=False) + "\n")

        frame_1d_before_yf = frames.get("1D", V10.empty_frame())
        base_daily = _frame_1d_to_anchor(frame_1d_before_yf)
        exchange_daily_available = _has_exchange_daily_authority(exchange, manifest, frame_1d_before_yf)
        daily_meta = {"status": "NOT_NEEDED" if exchange_daily_available else ("UPSTREAM_PROVISIONAL_PRESENT" if not base_daily.empty else "MISSING")}
        yf_daily = pd.DataFrame()

        if base_daily.empty:
            try:
                yf_daily, daily_meta = _yf_daily(exchange, canonical_symbol, start_d, end_d)
                log({"layer": "daily_recovery", "route": YF_TRANSPORT, **daily_meta})
            except Exception as exc:
                daily_meta = {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}
                log({"layer": "daily_recovery", "route": YF_TRANSPORT, **daily_meta})
            if not yf_daily.empty:
                d1 = V10.daily_to_1d(yf_daily, exchange, canonical_symbol, "Yahoo Finance RAW daily provisional fallback")
                frames["1D"] = d1
                frames["1W"] = V10.aggregate_daily(d1, "1W")
                frames["1M"] = V10.aggregate_daily(d1, "1M")
                base_daily = yf_daily

        canonical_intraday_usable = not frames.get("1H", V10.empty_frame()).empty and not frames.get("3H", V10.empty_frame()).empty
        intraday_meta = {"status": "NOT_NEEDED"}
        validation_events: List[dict] = []
        accepted60 = pd.DataFrame()
        provisional60 = False

        if not canonical_intraday_usable:
            try:
                raw60, intraday_meta = _yf_60m(exchange, canonical_symbol, start_d, end_d)
                log({"layer": "intraday_recovery", "route": YF_TRANSPORT, **intraday_meta})
                if not raw60.empty:
                    if exchange_daily_available:
                        accepted60, validation_events = _reconcile_60m_to_daily(raw60, base_daily)
                        for ev in validation_events:
                            log({"layer": "intraday_validation", "route": YF_TRANSPORT, **ev})
                    elif not base_daily.empty:
                        # Same-provider daily+intraday can restore analytical continuity but cannot
                        # independently validate itself for a finalized structural lock.
                        accepted60 = raw60.copy()
                        provisional60 = True
                        validation_events = [{"state": "SAME_PROVIDER_DAILY_INTRADAY_PROVISIONAL", "accepted": True,
                                              "sessions": int(raw60["Timestamp"].dt.tz_convert(V10.IST).dt.date.nunique())}]
                        log({"layer": "intraday_validation", "route": YF_TRANSPORT, **validation_events[0]})
            except Exception as exc:
                intraday_meta = {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}
                log({"layer": "intraday_recovery", "route": YF_TRANSPORT, **intraday_meta})

        if not accepted60.empty:
            h1 = V10.resample_intraday(accepted60, exchange, canonical_symbol, 60,
                                       "Yahoo Finance RAW 60m fallback; session-aware")
            h3 = V10.resample_intraday(accepted60, exchange, canonical_symbol, 180,
                                       "Yahoo Finance RAW 60m fallback; session-aware")
            if frames.get("1H", V10.empty_frame()).empty:
                frames["1H"] = h1
            if frames.get("3H", V10.empty_frame()).empty:
                frames["3H"] = h3

        if not exchange_daily_available and not frames.get("1D", V10.empty_frame()).empty:
            manifest["status"] = "READY_PROVISIONAL_YFINANCE_DAILY"
        elif not accepted60.empty and provisional60:
            manifest["status"] = "READY_PROVISIONAL_YFINANCE_INTRADAY"
        elif not accepted60.empty and exchange_daily_available:
            manifest["status"] = "READY_WITH_YFINANCE_60M_RECONCILED_FALLBACK"

        if not accepted60.empty or (not yf_daily.empty):
            _save_frames(manifest, frames, exchange, canonical_symbol, output_dir, cache_dir, start_d, end_d, generate_charts=generate_charts)

        manifest["engine"] = "$NEOWAVE_AUTONOMOUS_INPUT_V11_6_0_MARE_EXCHANGE_YFINANCE_FUSION"
        manifest["engine_version"] = ENGINE_VERSION
        mare = manifest.setdefault("mare", {})
        mare["schema"] = MARE_SCHEMA_VERSION
        mare["yfinance_fallback"] = {
            "enabled": True,
            "priority": YF_PRIORITY,
            "source": YF_SOURCE,
            "source_family": YF_SOURCE_FAMILY,
            "transport": YF_TRANSPORT,
            "independent_of_exchange": True,
            "ticker": _yf_ticker(exchange, canonical_symbol),
            "daily": daily_meta,
            "intraday_60m": intraday_meta,
            "exchange_daily_anchor_available_before_yf": exchange_daily_available,
            "accepted_60m_rows": int(len(accepted60)),
            "validation_events": validation_events,
            "same_provider_provisional": provisional60,
            "writes_to_canonical_5m": False,
            "raw_ohlc_only_for_structure": True,
            "auto_adjust": False,
            "session_aware_3h": True,
            "completed_bar_exclusion": True,
            "finalized_structural_lock_permitted": bool(exchange_daily_available and not accepted60.empty) if not canonical_intraday_usable else True,
            "retention_policy": {
                "60m_requested_window_days": YF_INTRADAY_LOOKBACK_DAYS,
                "older_intraday_never_synthesized_from_daily": True,
            },
        }
        mare["corporate_action_policy_v116"] = {
            "structural_price_basis": "RAW_OHLC",
            "adjusted_close_role": "DIAGNOSTIC_ONLY",
            "require_reconciliation_on_adjustment_ambiguity": True,
            "silent_auto_adjust_prohibited": True,
        }
        manifest.setdefault("source_policy", {})["authority_70"] = (
            "Yahoo Finance/yfinance RAW OHLC fallback. Lower authority than NSE/BSE exchange-derived data; "
            "never overwrites valid exchange-native observations; 60m may populate 1H/3H only; never canonical 5m."
        )
        manifest.setdefault("warnings", [])
        if daily_meta.get("status") == "SUCCESS" and not exchange_daily_available:
            manifest["warnings"].append("Daily authority is Yahoo Finance provisional because no exchange-derived daily anchor was available; finalized structural lock must remain provisional.")
        if intraday_meta.get("retention_limited"):
            manifest["warnings"].append("Yahoo 60m recovery was intentionally bounded; older missing intraday remains missing and is never fabricated.")
        if provisional60:
            manifest["warnings"].append("Yahoo daily and Yahoo 60m are same-provider evidence; self-reconciliation is not treated as independent validation.")

        manifest_path = cache_dir / "NEOWAVE_INPUT_MANIFEST_V11_6_MARE.json"
        _atomic_json(manifest_path, manifest)
        manifest["manifest_path"] = str(manifest_path)
        manifest["manifest_sha256"] = V10.sha256_file(manifest_path)
        manifest["yfinance_ledger"] = str(ledger_path)
        return manifest, frames


def _print_summary(manifest, frames):
    print("\n" + "=" * 100)
    print("$NEOWAVE V11.6.0 MARE - EXCHANGE + YFINANCE RECOVERY SUMMARY")
    print("=" * 100)
    print("Status:", manifest.get("status"))
    print("Instrument:", f"{manifest.get('instrument',{}).get('exchange')}:{manifest.get('instrument',{}).get('symbol')}")
    yf = ((manifest.get("mare") or {}).get("yfinance_fallback") or {})
    print("YFinance daily:", (yf.get("daily") or {}).get("status"), "| 60m:", (yf.get("intraday_60m") or {}).get("status"), "| accepted:", yf.get("accepted_60m_rows"))
    for tf in ("1H", "3H", "1D", "1W", "1M"):
        st = (manifest.get("timeframes") or {}).get(tf, {})
        print(f"{tf:>3}: {len(frames.get(tf, [])):>7,} bars | {st.get('first')} -> {st.get('last')} | {st.get('status')}")
    print("Manifest:", manifest.get("manifest_path"))


def main():
    ap = argparse.ArgumentParser(description="$NEOWAVE V11.6.0 MARE Exchange + Yahoo/yfinance Recovery Fusion")
    ap.add_argument("--exchange", default="NSE", choices=["NSE", "BSE", "nse", "bse"])
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--cache-root", default=V10.DEFAULT_CACHE_ROOT)
    ap.add_argument("--output-dir")
    ap.add_argument("--no-charts", action="store_true")
    a = ap.parse_args()
    eng = NEOWAVEV116MAREInput(cache_root=a.cache_root)
    m, f = eng.prepare(a.exchange, a.symbol, a.start, a.end, output_dir=a.output_dir, generate_charts=not a.no_charts)
    _print_summary(m, f)


if __name__ == "__main__":
    main()
