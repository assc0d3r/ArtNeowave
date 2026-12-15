#!/usr/bin/env python3
"""NEOWAVE Monowave Engine 2.0.

Evidence-preserving monowave discovery for SDE-1.0. This module does not
classify/certify patterns and never promotes structural state.

Key properties:
- Multi-resolution pivot discovery (orders 2/3/5/8).
- Explicit dual-extrema ambiguity; no OHLC-only intrabar sequencing is treated
  as observed fact.
- ATR-based range significance is an attention filter only; it is not Chapter 3 Rule of Neutrality evidence.
- Developing endpoint support without converting it into a confirmed pivot.
- Price, bar-time, elapsed-time and velocity measurements.
- Relative-length ratios are explicitly named as ratios, not "retracements".
- Candidate branch metadata remains available to CSEA/CH3-CH12.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence
import datetime as dt
import math
import pandas as pd
import numpy as np

ENGINE_VERSION = "MONOWAVE-2.0"
DEFAULT_PIVOT_ORDERS = (2, 3, 5, 8)
DEFAULT_ATR_PERIOD = 14
DEFAULT_ATR_FILTER_MULT = 0.5
MIN_VALID_DATE = pd.Timestamp("1980-01-01", tz="UTC")


def _finite(v: Any) -> float | None:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _ts(v: Any) -> pd.Timestamp | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    try:
        t = pd.Timestamp(v)
        if t.tzinfo is None:
            t = t.tz_localize("Asia/Kolkata")
        return t
    except Exception:
        return None


class InstitutionalNEoWaveEngine:
    """Evidence-first monowave engine; structural classification remains downstream."""

    def __init__(self, atr_filter_mult: float = DEFAULT_ATR_FILTER_MULT,
                 apply_neutrality_rule: bool = True,
                 atr_period: int = DEFAULT_ATR_PERIOD,
                 pivot_orders: Sequence[int] = DEFAULT_PIVOT_ORDERS):
        self.atr_filter_mult = float(atr_filter_mult)
        # Compatibility alias retained: this switch controls ATR range attention
        # only. It has no authority over Chapter 3 Rule of Neutrality.
        self.apply_atr_range_attention = bool(apply_neutrality_rule)
        self.apply_neutrality_rule = self.apply_atr_range_attention  # deprecated alias
        self.atr_period = max(2, int(atr_period))
        self.pivot_orders = tuple(sorted({max(1, int(x)) for x in pivot_orders}))

    @staticmethod
    def canonicalize(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or not isinstance(df, pd.DataFrame) or df.empty:
            return pd.DataFrame(columns=["Timestamp","Open","High","Low","Close","Volume"])
        x = df.copy()
        aliases={str(c).strip().lower().replace("_","").replace(" ",""):c for c in x.columns}
        def pick(names):
            for n in names:
                if n in aliases: return aliases[n]
            return None
        # Explicit period-end fields must win over row-start Timestamp fields.
        # The upload schema commonly carries both Timestamp/CandleStart and
        # CandleEnd; selecting Timestamp first shifted all pivots early and made
        # a current session look stale. Collapse time aliases into one canonical
        # Timestamp column before the structural engine sees the frame.
        ts_source = pick(["candleend", "timestamputc", "timestampist", "timestamp", "datetime", "date", "tradedate", "candlestart", "time"])
        if ts_source is not None:
            x["Timestamp"] = x[ts_source]
            ts_aliases = {"timestamp", "timestamputc", "timestampist", "datetime", "date", "tradedate", "candlestart", "candleend", "time"}
            drop = [c for c in x.columns if c != "Timestamp" and str(c).strip().lower().replace("_", "").replace(" ", "") in ts_aliases]
            if drop:
                x = x.drop(columns=drop)
        rename={}
        for target,names in {
            "Open":["open"],"High":["high"],"Low":["low"],"Close":["close"],"Volume":["volume"]
        }.items():
            c=pick(names)
            if c is not None and c in x.columns: rename[c]=target
        x=x.rename(columns=rename)
        for c in ("Open","High","Low","Close"):
            if c not in x.columns:
                return pd.DataFrame(columns=["Timestamp","Open","High","Low","Close","Volume"])
            x[c]=pd.to_numeric(x[c],errors="coerce")
        if "Volume" not in x.columns: x["Volume"]=np.nan
        x=x.dropna(subset=["Open","High","Low","Close"]).copy()
        if "Timestamp" not in x.columns: x["Timestamp"]=range(len(x))
        # Prefer parsed timestamps when possible, but retain integer row indices for
        # synthetic/test data and to avoid silently inventing dates.
        parsed=pd.to_datetime(x["Timestamp"],errors="coerce")
        if parsed.notna().all():
            x["Timestamp"]=parsed
            if parsed.dt.tz is None:
                x["Timestamp"]=parsed.dt.tz_localize("Asia/Kolkata")
            x=x.sort_values("Timestamp").drop_duplicates("Timestamp",keep="last")
        else:
            x=x.reset_index(drop=True)
        x=x.reset_index(drop=True)
        invalid=(x["High"] < x[["Open","Close"]].max(axis=1)) | (x["Low"] > x[["Open","Close"]].min(axis=1)) | (x["Low"] > x["High"])
        x=x.loc[~invalid].reset_index(drop=True)
        return x

    def _atr(self,x: pd.DataFrame) -> pd.Series:
        prev=x["Close"].shift(1)
        tr=pd.concat([
            (x["High"]-x["Low"]).abs(),
            (x["High"]-prev).abs(),
            (x["Low"]-prev).abs(),
        ],axis=1).max(axis=1)
        return tr.ewm(alpha=1.0/self.atr_period,adjust=False,min_periods=1).mean()

    def _atr_range_attention(self,x: pd.DataFrame) -> pd.Series:
        atr=self._atr(x)
        rng=(x["High"]-x["Low"]).abs()
        if not self.apply_atr_range_attention:
            return pd.Series(False,index=x.index)
        return rng <= (atr*self.atr_filter_mult)

    def _neutrality(self,x: pd.DataFrame) -> pd.Series:
        """Deprecated compatibility alias for ATR range attention only."""
        return self._atr_range_attention(x)

    def _pivot_rows(self,x: pd.DataFrame, order: int) -> list[dict[str,Any]]:
        out=[]
        if len(x) < 2*order+1:
            return out
        highs=x["High"].to_numpy(float); lows=x["Low"].to_numpy(float)
        # Materialize the scalar timestamp vector once. Repeated ``x.iloc[i]``
        # builds a full pandas Series for every detected pivot even though only
        # one scalar column is read; on large multi-timeframe frames this dominates
        # the otherwise vector-backed pivot scan.
        timestamps=x["Timestamp"].to_numpy(copy=False)
        low_range_attention=self._atr_range_attention(x).to_numpy(bool)
        for i in range(order,len(x)-order):
            hi=float(highs[i]); lo=float(lows[i])
            left_h=highs[i-order:i]; right_h=highs[i+1:i+order+1]
            left_l=lows[i-order:i]; right_l=lows[i+1:i+order+1]
            is_hi=bool(hi >= left_h.max() and hi >= right_h.max() and (hi > left_h.max() or hi > right_h.max()))
            is_lo=bool(lo <= left_l.min() and lo <= right_l.min() and (lo < left_l.min() or lo < right_l.min()))
            if not (is_hi or is_lo):
                continue
            ts=timestamps[i]
            ts_s=str(ts)
            quality="LOW_RANGE_SIGNIFICANCE_ATTENTION" if low_range_attention[i] else "NORMAL"
            if is_hi and is_lo:
                out.append({"index":i,"type":"DUAL_EXTREMA_AMBIGUOUS","price_high":hi,"price_low":lo,
                            "timestamp":ts_s,"timestamp_raw":ts_s,"order":order,
                            "intrabar_order":"UNKNOWN_FROM_OHLC","pivot_confidence":"AMBIGUOUS",
                            "atr_range_attention":bool(low_range_attention[i]),"quality":quality,
                            "quality_semantics":"ATR_RANGE_ATTENTION_ONLY_NOT_CH3_RULE_OF_NEUTRALITY"})
            elif is_hi:
                out.append({"index":i,"type":"HIGH","price":hi,"timestamp":ts_s,"timestamp_raw":ts_s,
                            "order":order,"intrabar_order":"OBSERVED_EXTREME_ONLY","pivot_confidence":"CONFIRMED_CANDIDATE",
                            "atr_range_attention":bool(low_range_attention[i]),"quality":quality,
                            "quality_semantics":"ATR_RANGE_ATTENTION_ONLY_NOT_CH3_RULE_OF_NEUTRALITY"})
            else:
                out.append({"index":i,"type":"LOW","price":lo,"timestamp":ts_s,"timestamp_raw":ts_s,
                            "order":order,"intrabar_order":"OBSERVED_EXTREME_ONLY","pivot_confidence":"CONFIRMED_CANDIDATE",
                            "atr_range_attention":bool(low_range_attention[i]),"quality":quality,
                            "quality_semantics":"ATR_RANGE_ATTENTION_ONLY_NOT_CH3_RULE_OF_NEUTRALITY"})
        return out

    def generate_neely_wave_chart(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compatibility surface: produces wave-point evidence, never inventing intrabar order."""
        x=self.canonicalize(df)
        rows=[]
        for order in self.pivot_orders:
            for p in self._pivot_rows(x,order):
                if p["type"] == "DUAL_EXTREMA_AMBIGUOUS":
                    rows.append({**p,"price":p["price_high"],"type":"HIGH","sequence_status":"AMBIGUOUS"})
                    rows.append({**p,"price":p["price_low"],"type":"LOW","sequence_status":"AMBIGUOUS"})
                else:
                    rows.append({**p,"sequence_status":"OBSERVED_EXTREME"})
        return pd.DataFrame(rows)

    def _deterministic_pivots(self, x: pd.DataFrame, order: int) -> tuple[list[dict[str,Any]], list[dict[str,Any]]]:
        raw=self._pivot_rows(x,order)
        ambiguous=[p for p in raw if p["type"]=="DUAL_EXTREMA_AMBIGUOUS"]
        # Canonical deterministic sequence excludes dual-extrema bars because OHLC
        # cannot tell whether HIGH→LOW or LOW→HIGH occurred inside the bar.
        piv=[p for p in raw if p["type"] in {"HIGH","LOW"}]
        piv.sort(key=lambda r:(int(r["index"]), 0 if r["type"]=="HIGH" else 1))
        return piv, ambiguous

    @staticmethod
    def compress_pivots(pivots: Sequence[Mapping[str,Any]]) -> list[dict[str,Any]]:
        out=[]
        for p in pivots:
            q=deepcopy(dict(p))
            if not out:
                out.append(q); continue
            last=out[-1]
            if last.get("type") == q.get("type"):
                better=(float(q.get("price",-math.inf))>float(last.get("price",-math.inf))) if q.get("type")=="HIGH" else (float(q.get("price",math.inf))<float(last.get("price",math.inf)))
                if better:
                    q["compressed_from"]=[last]
                    out[-1]=q
                else:
                    last.setdefault("compressed_members",[]).append(q)
            else:
                out.append(q)
        return out

    @staticmethod
    def _elapsed(a: Any,b: Any) -> float | None:
        ta,tb=_ts(a),_ts(b)
        if ta is None or tb is None: return None
        return max(0.0,(tb-ta).total_seconds())

    def monowaves_from_pivots(self,pivots: Sequence[Mapping[str,Any]]) -> list[dict[str,Any]]:
        waves=[]
        for n,(a,b) in enumerate(zip(pivots,pivots[1:]),1):
            delta=float(b["price"]-a["price"])
            bars=abs(int(b["index"])-int(a["index"]))
            elapsed=self._elapsed(a.get("timestamp"),b.get("timestamp"))
            waves.append({
                "id":f"MW{n}","start":deepcopy(dict(a)),"end":deepcopy(dict(b)),
                "direction":"UP" if delta>0 else "DOWN" if delta<0 else "FLAT",
                "price_change":delta,"abs_change":abs(delta),"bars":bars,
                "elapsed_seconds":elapsed,
                "price_velocity_per_bar":(delta/bars) if bars else None,
                "price_velocity_per_second":(delta/elapsed) if elapsed else None,
                "intrabar_order_basis":"EXTREME_ORDER_ONLY;OHLC_DOES_NOT_PROVE_HIGH_LOW_SEQUENCE",
            })
        return waves

    def developing_wave_candidates(self,x: pd.DataFrame,pivots: Sequence[Mapping[str,Any]]) -> list[dict[str,Any]]:
        if x.empty or not pivots:
            return []
        last=pivots[-1]
        row=x.iloc[-1]
        out=[]
        if last.get("type")=="LOW":
            out.append({"state":"DEVELOPING","direction":"UP","start":deepcopy(dict(last)),"current_extreme":{"price":float(row["High"]),"timestamp":str(row["Timestamp"]),"index":int(len(x)-1),"type":"HIGH_CANDIDATE"},"certified":False})
        elif last.get("type")=="HIGH":
            out.append({"state":"DEVELOPING","direction":"DOWN","start":deepcopy(dict(last)),"current_extreme":{"price":float(row["Low"]),"timestamp":str(row["Timestamp"]),"index":int(len(x)-1),"type":"LOW_CANDIDATE"},"certified":False})
        return out

    def neely_evidence_engine(self, prices, times=None, **kwargs):
        """Return the governed one-price Neely evidence engine.

        This compatibility surface leaves the legacy OHLC pivot discovery path
        unchanged. The returned engine observes one price per time unit and has
        zero certification authority.
        """
        from pathlib import Path
        import importlib.util
        import sys
        module_path = Path(__file__).resolve().with_name("neely_monowave_evidence_engine.py")
        spec = importlib.util.spec_from_file_location("neely_monowave_evidence_engine", module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load governed evidence engine: {module_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module.NeelyMonowaveEvidenceEngine(prices, times=times, **kwargs)

    def ratio_observations(mono_df: pd.DataFrame) -> pd.DataFrame:
        df=mono_df.copy()
        if df.empty: return df
        prev=df["abs_change"].shift(1) if "abs_change" in df else pd.Series(dtype=float)
        nxt=df["abs_change"].shift(-1) if "abs_change" in df else pd.Series(dtype=float)
        df["relative_length_to_previous_pct"]=(df["abs_change"]/prev*100.0).where(prev.ne(0))
        df["relative_next_length_to_current_pct"]=(nxt/df["abs_change"]*100.0).where(df["abs_change"].ne(0))
        # These are measurements only. They are NOT direct :3/:5/:F3/:L3 labels.
        df["position_note_status"]="DIAGNOSTIC_ONLY"
        return df

    def evaluate_position_notes(self, mono_df: pd.DataFrame) -> pd.DataFrame:
        return self.ratio_observations(mono_df)

    def extract_pure_monowaves(self, df: pd.DataFrame, order: int = 3) -> pd.DataFrame:
        x=self.canonicalize(df)
        piv,amb=self._deterministic_pivots(x,order)
        comp=self.compress_pivots(piv)
        waves=self.monowaves_from_pivots(comp)
        return pd.DataFrame(waves)

    def run_pipeline(self, ohlc_df: pd.DataFrame) -> dict[str,Any]:
        x=self.canonicalize(ohlc_df)
        if x.empty:
            return {"engine":ENGINE_VERSION,"status":"BLOCKED_NO_VALID_OHLC","orders":{},"developing":[]}
        orders={}; ambiguity={}
        for order in self.pivot_orders:
            piv,amb=self._deterministic_pivots(x,order)
            comp=self.compress_pivots(piv)
            mono=self.monowaves_from_pivots(comp)
            mdf=pd.DataFrame(mono)
            mdf=self.ratio_observations(mdf)
            orders[str(order)]={"pivot_count":len(piv),"ambiguous_bar_count":len(amb),"pivots":piv,"compressed_pivots":comp,"monowaves":mdf.to_dict(orient="records"),"developing":self.developing_wave_candidates(x,comp)}
            ambiguity[str(order)]=amb
        return {
            "engine":ENGINE_VERSION,"status":"PASS","structural_mutation_allowed":False,
            "policy":"DISCOVERY_ONLY","intrabar_order_policy":"NO_OHLC_ONLY_HIGH_LOW_ORDER_INFERENCE",
            "atr_policy":{"enabled":self.apply_atr_range_attention,"period":self.atr_period,"filter_mult":self.atr_filter_mult,"field":"atr_range_attention","semantic":"range-significance attention/confidence filter only; not Chapter 3 Rule of Neutrality geometry or Aspect evidence"},
            "orders":orders,"ambiguities":ambiguity,
        }
