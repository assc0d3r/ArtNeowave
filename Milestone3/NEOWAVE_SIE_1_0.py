#!/usr/bin/env python3
"""NEOWAVE SIE-1.0 — Sector Intelligence Engine.

Purpose
-------
Adds source-gated sector and peer intelligence to the NEOWAVE supporting-evidence
layer. It never creates or mutates canonical wave counts, structural levels,
activation/invalidation states, or target states.

Important source rule
---------------------
This module DOES NOT scrape Tradomate or any other website. Inputs must be supplied
through an authorized channel such as a licensed API/export, official exchange data,
or a user-provided export. A payload declaring scraping/systematic website collection
is rejected.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

ENGINE_VERSION = "SIE-1.0"

ALLOWED_ACQUISITION_MODES = {
    "OFFICIAL_EXCHANGE",
    "LICENSED_API",
    "AUTHORIZED_EXPORT",
    "USER_SUPPLIED_EXPORT",
    "MANUAL_VERIFIED",
    "INTERNAL_RESEARCH_PIPELINE",
}
PROHIBITED_ACQUISITION_MODES = {
    "SCRAPE",
    "SCRAPED",
    "WEB_SCRAPE",
    "SYSTEMATIC_WEBSITE_COLLECTION",
    "UNAUTHORIZED_AUTOMATION",
}

HIGHER_IS_BETTER = {
    "roe_pct", "roce_pct", "roic_pct", "ebitda_margin_pct", "net_margin_pct",
    "revenue_growth_pct", "profit_growth_pct", "revenue_cagr_3y_pct",
    "profit_cagr_3y_pct", "interest_coverage", "dividend_yield_pct",
}
LOWER_IS_BETTER = {
    "pe", "pb", "price_to_sales", "ev_ebitda", "debt_equity",
}
NEUTRAL_METRICS = {"market_cap_cr"}

ALIASES = {
    "p/e": "pe", "pe_ratio": "pe", "p/e_ratio": "pe", "price_earnings": "pe",
    "p/b": "pb", "pb_ratio": "pb", "p/b_ratio": "pb", "price_to_book": "pb",
    "p/sales": "price_to_sales", "ps_ratio": "price_to_sales", "p/s_ratio": "price_to_sales",
    "ev/ebitda": "ev_ebitda", "ev_to_ebitda": "ev_ebitda",
    "roe": "roe_pct", "return_on_equity": "roe_pct", "return_on_equity_pct": "roe_pct",
    "roce": "roce_pct", "return_on_capital_employed": "roce_pct", "return_on_capital_employed_pct": "roce_pct",
    "roic": "roic_pct", "return_on_invested_capital": "roic_pct",
    "revenue_growth": "revenue_growth_pct", "revenue_growth_%": "revenue_growth_pct",
    "profit_growth": "profit_growth_pct", "profit_growth_%": "profit_growth_pct",
    "net_profit_margin": "net_margin_pct", "net_profit_margin_pct": "net_margin_pct",
    "ebitda_margin": "ebitda_margin_pct", "ebitda_margin_%": "ebitda_margin_pct",
    "debt/equity": "debt_equity", "debt_to_equity": "debt_equity",
    "interest_cover": "interest_coverage", "interest_coverage_ratio": "interest_coverage",
    "market_cap": "market_cap_cr", "market_cap_cr": "market_cap_cr",
}


def _norm_key(k: str) -> str:
    s = str(k).strip().lower().replace(" ", "_").replace("-", "_")
    while "__" in s:
        s = s.replace("__", "_")
    return ALIASES.get(s, s)


def _num(v: Any) -> Optional[float]:
    try:
        if v is None or v == "":
            return None
        if isinstance(v, str):
            x = v.strip().replace(",", "").replace("₹", "").replace("%", "")
            if not x or x.lower() in {"na", "n/a", "null", "none", "-"}:
                return None
            v = x
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _normalize_metrics(d: Optional[Mapping[str, Any]]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for k, v in (d or {}).items():
        nk = _norm_key(k)
        nv = _num(v)
        if nv is not None:
            out[nk] = nv
    return out


def _flatten_ratio_groups(obj: Mapping[str, Any]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for k, v in (obj or {}).items():
        if isinstance(v, Mapping):
            out.update(_normalize_metrics(v))
        else:
            nv = _num(v)
            if nv is not None:
                out[_norm_key(k)] = nv
    return out


def _require_authorized_source(payload: Mapping[str, Any]) -> Dict[str, Any]:
    meta = dict(payload.get("meta") or payload.get("source") or {})
    mode = str(meta.get("acquisition_mode") or meta.get("mode") or "").strip().upper()
    if mode in PROHIBITED_ACQUISITION_MODES:
        raise ValueError(f"PROHIBITED_SOURCE_MODE:{mode}")
    if mode not in ALLOWED_ACQUISITION_MODES:
        raise ValueError("SOURCE_MODE_REQUIRED_AND_MUST_BE_AUTHORIZED")
    if meta.get("authorized_use") is False:
        raise ValueError("SOURCE_NOT_AUTHORIZED_FOR_USE")
    meta["acquisition_mode"] = mode
    meta.setdefault("authorized_use", True)
    meta.setdefault("source_name", "UNSPECIFIED_AUTHORIZED_SOURCE")
    return meta


def _metric_verdict(stock: Optional[float], sector: Optional[float], metric: str) -> Optional[str]:
    if stock is None or sector is None:
        return None
    if metric in HIGHER_IS_BETTER:
        return "BETTER" if stock > sector else ("WORSE" if stock < sector else "MATCH")
    if metric in LOWER_IS_BETTER:
        return "BETTER" if stock < sector else ("WORSE" if stock > sector else "MATCH")
    return "CONTEXT_ONLY"


def _peer_percentile(values: Sequence[float], x: float, higher_is_better: bool) -> Optional[float]:
    a = np.asarray([v for v in values if v is not None and math.isfinite(v)], dtype=float)
    if len(a) < 3:
        return None
    if higher_is_better:
        return float((a <= x).mean() * 100.0)
    return float((a >= x).mean() * 100.0)


def _score_from_percentiles(pcts: Iterable[Optional[float]]) -> Optional[float]:
    a = [float(x) for x in pcts if x is not None and math.isfinite(float(x))]
    return float(np.mean(a)) if a else None


def _clamp100(x: Optional[float]) -> Optional[float]:
    return None if x is None else float(np.clip(x, 0, 100))


def _sector_market_score(sector: Mapping[str, Any]) -> Tuple[Optional[float], Dict[str, Any]]:
    breadth = _num(sector.get("breadth_above_ema14_pct") or sector.get("breadth_pct"))
    rvol = _num(sector.get("relative_volume") or sector.get("relative_volume_ratio"))
    r1 = _num(sector.get("return_1d_pct"))
    r5 = _num(sector.get("return_5d_pct"))
    r20 = _num(sector.get("return_20d_pct"))
    components = []
    detail: Dict[str, Any] = {}
    if breadth is not None:
        detail["breadth_score"] = _clamp100(breadth); components.append(detail["breadth_score"])
    if rvol is not None:
        # 0.5x -> 0, 1.0x -> 50, 1.5x -> 100, clipped.
        detail["relative_volume_score"] = _clamp100((rvol - 0.5) * 100.0); components.append(detail["relative_volume_score"])
    ret_scores=[]
    for label, val, scale in [("1d", r1, 2.0), ("5d", r5, 5.0), ("20d", r20, 10.0)]:
        if val is not None:
            s=_clamp100(50.0 + val/scale*50.0)
            detail[f"return_{label}_score"] = s; ret_scores.append(s)
    if ret_scores:
        detail["momentum_score"] = float(np.mean(ret_scores)); components.append(detail["momentum_score"])
    return (_score_from_percentiles(components), detail)


def _normalize_peer_row(row: Mapping[str, Any]) -> Dict[str, Any]:
    symbol = str(row.get("symbol") or row.get("ticker") or row.get("stock") or row.get("name") or "").strip().upper()
    name = row.get("company_name") or row.get("name") or symbol
    metrics = _normalize_metrics(row.get("metrics") if isinstance(row.get("metrics"), Mapping) else row)
    return {"symbol": symbol, "company_name": name, "metrics": metrics}


def compute_sector_intelligence(payload: Mapping[str, Any], *, symbol: Optional[str] = None,
                                sector_rs: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    meta = _require_authorized_source(payload)
    sector_obj = dict(payload.get("sector") or {})
    stock_obj = dict(payload.get("stock") or {})
    peer_rows = [_normalize_peer_row(x) for x in (payload.get("peers") or []) if isinstance(x, Mapping)]
    sector_name = sector_obj.get("name") or payload.get("sector_name")
    benchmark_symbol = sector_obj.get("benchmark_symbol") or sector_obj.get("index_symbol")

    sector_metrics = _flatten_ratio_groups(sector_obj.get("ratios") or sector_obj.get("metrics") or {})
    # Allow ratios directly on sector object as well.
    sector_metrics.update(_normalize_metrics({k:v for k,v in sector_obj.items() if not isinstance(v,(dict,list))}))
    stock_metrics = _flatten_ratio_groups(stock_obj.get("ratios") or stock_obj.get("metrics") or {})
    stock_metrics.update(_normalize_metrics({k:v for k,v in stock_obj.items() if not isinstance(v,(dict,list))}))

    comparisons={}
    better=worse=0
    for metric in sorted(set(stock_metrics) & set(sector_metrics)):
        if metric in NEUTRAL_METRICS:
            verdict="CONTEXT_ONLY"
        else:
            verdict=_metric_verdict(stock_metrics.get(metric), sector_metrics.get(metric), metric)
        if verdict=="BETTER": better+=1
        elif verdict=="WORSE": worse+=1
        comparisons[metric]={
            "stock": stock_metrics.get(metric),
            "sector": sector_metrics.get(metric),
            "verdict": verdict,
        }

    stock_symbol = str(stock_obj.get("symbol") or symbol or "").strip().upper()
    peer_percentiles={}
    for metric in sorted(HIGHER_IS_BETTER | LOWER_IS_BETTER):
        x=stock_metrics.get(metric)
        if x is None: continue
        vals=[p["metrics"].get(metric) for p in peer_rows if p["metrics"].get(metric) is not None]
        pct=_peer_percentile(vals+[x],x,metric in HIGHER_IS_BETTER)
        if pct is not None:
            peer_percentiles[metric]=pct
    peer_quality_score=_score_from_percentiles(peer_percentiles.values())

    sector_market_score, sector_market_detail = _sector_market_score(sector_obj)
    sector_ratio_score = None
    decisive=better+worse
    if decisive:
        sector_ratio_score = better/decisive*100.0

    rs_score=None
    if sector_rs:
        # Prefer long/intermediate horizon; map positive vs-sector return into bounded score.
        vals=[]
        for key in ("rs_excess_return_20d_pct","rs_excess_return_60d_pct","rs_excess_return_120d_pct","rs_20d_pct","rs_60d_pct","rs_120d_pct"):
            v=_num(sector_rs.get(key))
            if v is not None: vals.append(_clamp100(50.0+v*2.5))
        if vals: rs_score=float(np.mean(vals))

    components={
        "stock_vs_sector_ratio_score": sector_ratio_score,
        "peer_quality_percentile_score": peer_quality_score,
        "sector_market_context_score": sector_market_score,
        "stock_vs_sector_rs_score": rs_score,
    }
    weights={
        "stock_vs_sector_rs_score":0.40,
        "sector_market_context_score":0.20,
        "stock_vs_sector_ratio_score":0.25,
        "peer_quality_percentile_score":0.15,
    }
    present=[k for k,v in components.items() if v is not None]
    sector_alignment_score=None
    if present:
        denom=sum(weights[k] for k in present)
        sector_alignment_score=sum(float(components[k])*weights[k] for k in present)/denom if denom else None

    if sector_alignment_score is None: alignment="UNAVAILABLE"
    elif sector_alignment_score >= 70: alignment="STRONG_ALIGNMENT"
    elif sector_alignment_score >= 55: alignment="CONSTRUCTIVE_ALIGNMENT"
    elif sector_alignment_score >= 45: alignment="NEUTRAL_MIXED"
    elif sector_alignment_score >= 30: alignment="WEAK_ALIGNMENT"
    else: alignment="ADVERSE_ALIGNMENT"

    return {
        "engine":"SIE-1.0",
        "structural_mutation_allowed":False,
        "source_provenance":meta,
        "sector_identity":{
            "sector":sector_name,
            "benchmark_symbol":benchmark_symbol,
            "source_sector_id":sector_obj.get("id") or sector_obj.get("sector_id"),
        },
        "sector_market_context":{
            "breadth_above_ema14_pct":_num(sector_obj.get("breadth_above_ema14_pct") or sector_obj.get("breadth_pct")),
            "relative_volume":_num(sector_obj.get("relative_volume") or sector_obj.get("relative_volume_ratio")),
            "return_1d_pct":_num(sector_obj.get("return_1d_pct")),
            "return_5d_pct":_num(sector_obj.get("return_5d_pct")),
            "return_20d_pct":_num(sector_obj.get("return_20d_pct")),
            "volatility_20d_pct":_num(sector_obj.get("volatility_20d_pct")),
            **sector_market_detail,
        },
        "sector_ratios":sector_metrics,
        "stock_metrics":stock_metrics,
        "stock_vs_sector":{
            "symbol":stock_symbol,
            "comparisons":comparisons,
            "better_count":better,
            "worse_count":worse,
            "ratio_score":sector_ratio_score,
        },
        "peer_universe":{
            "peer_count":len(peer_rows),
            "peers":peer_rows,
            "stock_peer_percentiles":peer_percentiles,
            "peer_quality_percentile_score":peer_quality_score,
        },
        "alignment":{
            "components":components,
            "weights":weights,
            "sector_alignment_score":sector_alignment_score,
            "classification":alignment,
            "semantics":"Availability-normalized analytical alignment score; not a probability of profit and never a structural override.",
        },
        "source_policy":{
            "website_scraping_allowed":False,
            "authorized_input_required":True,
            "tradomate_role":"AUTHORIZED_SUPPORTING_OR_CROSSCHECK_SOURCE_ONLY",
            "official_exchange_sector_index_ohlc_preferred_for_rs":True,
        },
    }


def load_payload(path: str) -> Dict[str, Any]:
    p=Path(path)
    if p.suffix.lower()==".json":
        obj=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(obj,dict): raise ValueError("Sector intelligence JSON must be an object")
        return obj
    if p.suffix.lower() in {".csv",".tsv"}:
        sep="\t" if p.suffix.lower()==".tsv" else ","
        df=pd.read_csv(p,sep=sep)
        # Generic user-export contract: rows tagged as STOCK/SECTOR/PEER with metric columns.
        cols={c.lower():c for c in df.columns}
        role_col=cols.get("role") or cols.get("row_type") or cols.get("type")
        if not role_col: raise ValueError("CSV requires role/row_type/type column")
        meta={"source_name":"USER_SUPPLIED_EXPORT","acquisition_mode":"USER_SUPPLIED_EXPORT","authorized_use":True}
        sector={}; stock={}; peers=[]
        for _,r in df.iterrows():
            role=str(r[role_col]).strip().upper(); raw={str(k):v for k,v in r.to_dict().items() if k!=role_col and pd.notna(v)}
            if role=="SECTOR": sector=raw
            elif role=="STOCK": stock=raw
            elif role=="PEER": peers.append(raw)
        return {"meta":meta,"sector":sector,"stock":stock,"peers":peers}
    raise ValueError("Only JSON/CSV/TSV authorized inputs are supported")


def main():
    ap=argparse.ArgumentParser(description="NEOWAVE SIE-1.0 authorized sector intelligence adapter")
    ap.add_argument("--input",required=True)
    ap.add_argument("--symbol")
    ap.add_argument("--output",required=True)
    a=ap.parse_args()
    result=compute_sector_intelligence(load_payload(a.input),symbol=a.symbol)
    out=Path(a.output); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({"engine":ENGINE_VERSION,"sector":result["sector_identity"].get("sector"),"alignment":result["alignment"]},indent=2))


if __name__=="__main__":
    main()
