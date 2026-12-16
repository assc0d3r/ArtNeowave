#!/usr/bin/env python3
"""NEOWAVE AIR-2.1 deterministic master infographic renderer.

Produces a mandatory 2:3 master dashboard for every completed runtime payload.
Primary output: 2048x3072 PNG (Pillow). Fallback: dependency-free SVG.
The renderer is composition-only: it never calculates wave counts, targets, or
financial/technical metrics. Missing evidence is displayed explicitly.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import os
import textwrap
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence

AIR_VERSION = "AIR-2.1"
W, H = 2048, 3072
BG = "#02101b"
PANEL = "#041b2b"
PANEL2 = "#062238"
CYAN = "#28c9ff"
BLUE = "#168eea"
WHITE = "#f4f7fb"
MUTED = "#a9bfd0"
GREEN = "#40e887"
YELLOW = "#ffd84a"
RED = "#ff5964"
ORANGE = "#ffae42"
BORDER = "#1ea9e9"
GRID = "#15374a"


def _safe(v, default="N/A"):
    if v is None: return default
    if isinstance(v, float) and not math.isfinite(v): return default
    if isinstance(v, str) and not v.strip(): return default
    return v


def _fmt(v, kind=None):
    if v is None: return "N/A"
    try:
        f = float(v)
        if not math.isfinite(f): return "N/A"
        if kind == "pct": return f"{f:+.2f}%"
        if kind == "inr": return f"₹{f:,.2f}"
        if abs(f) >= 1_000_000_000: return f"{f/1_000_000_000:.2f}B"
        if abs(f) >= 10_000_000: return f"{f/10_000_000:.2f}Cr"
        if abs(f) >= 100_000: return f"{f/100_000:.2f}L"
        if abs(f) >= 1000: return f"{f:,.0f}"
        return f"{f:.2f}"
    except Exception:
        return str(v)


def _deep(obj: Any, path: str, default=None):
    cur = obj
    for p in path.split("."):
        if isinstance(cur, Mapping) and p in cur:
            cur = cur[p]
        else:
            return default
    return cur


def _first(obj: Mapping[str, Any], paths: Sequence[str], default=None):
    for p in paths:
        v = _deep(obj, p)
        if v not in (None, "", [], {}): return v
    return default


def _hexrgb(x):
    x = x.lstrip("#")
    return tuple(int(x[i:i+2],16) for i in (0,2,4))


def _artifact(path: Path, kind: str, status: str):
    return {"path": str(path), "kind": kind, "status": status, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def _extract_rows(payload: Mapping[str, Any]):
    d = payload.get("dashboard_data") or {}
    fam = d.get("families") or payload.get("families") or {}
    flat = payload.get("eligible_metric_values") or {}
    return d, fam, flat


def _svg_fallback(payload: Mapping[str, Any], path: Path, reason: str = "PNG renderer unavailable"):
    instrument = payload.get("instrument") or {}
    d, fam, _ = _extract_rows(payload)
    title = _first(d, ["company_name"], instrument.get("symbol", "UNKNOWN"))
    cmpv = _first(fam, ["market.current_price"], None)
    structural = _first(fam, ["structural.structural_state", "structural.current_state", "structural.pattern_family", "structural.pattern"], "NOT AVAILABLE")
    verdict = _first(d, ["research_stance", "final_verdict"], "RESEARCH STANCE NOT DETERMINED")
    lines = [
        ("NEOWAVE | V3.4 HARDENED FULLSTACK", CYAN, 42),
        (str(title), WHITE, 56),
        (f"{instrument.get('exchange','')}:{instrument.get('symbol','')}  |  CMP {_fmt(cmpv,'inr')}", MUTED, 32),
        ("STRUCTURAL STATE", CYAN, 30), (str(structural), WHITE, 30),
        ("FINAL RESEARCH STANCE", GREEN, 30), (str(verdict), WHITE, 34),
        ("Renderer fallback used: " + reason, YELLOW, 24),
        ("Missing data remains explicit. No structural values were invented by the renderer.", MUTED, 22),
    ]
    y=120; chunks=[]
    for text,color,size in lines:
        esc=html.escape(text)
        chunks.append(f'<text x="80" y="{y}" fill="{color}" font-family="Arial, sans-serif" font-size="{size}" font-weight="600">{esc}</text>')
        y += int(size*1.55)
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1536" viewBox="0 0 1024 1536">
<rect width="1024" height="1536" fill="{BG}"/><rect x="32" y="32" width="960" height="1472" rx="12" fill="{PANEL}" stroke="{BORDER}" stroke-width="2"/>
{''.join(chunks)}</svg>'''
    path.write_text(svg, encoding="utf-8")
    return _artifact(path, "svg", "FALLBACK_SVG")



def _scenario_rows(structural: Mapping[str,Any]):
    x=structural.get("scenarios") or structural.get("scenario_registry") or structural.get("hypotheses") or []
    if isinstance(x,Mapping): return [dict(v,id=k) if isinstance(v,Mapping) else {"id":k,"label":v} for k,v in x.items()]
    return [dict(v) for v in x if isinstance(v,Mapping)] if isinstance(x,list) else []

def _primary_scenario(structural: Mapping[str,Any]):
    rows=_scenario_rows(structural)
    for r in rows:
        if str(r.get("classification","")).upper()=="PRIMARY": return r
    for r in rows:
        if str(r.get("rank",""))=="1": return r
    return rows[0] if rows else {}

def _display_levels(structural: Mapping[str,Any]):
    x=structural.get("finalized_structural_levels") or structural.get("finalized_levels") or ((structural.get("level_state_machine") or {}).get("levels") if isinstance(structural.get("level_state_machine"),Mapping) else {}) or {}
    if isinstance(x,Mapping) and isinstance(x.get("levels"),list):
        out={}
        for r in x["levels"]:
            if not isinstance(r,Mapping) or r.get("scenario_only") is True: continue
            key=r.get("id") or r.get("role") or f"level_{len(out)+1}"
            out[str(key)]=r.get("zone") if r.get("zone") is not None else r.get("price")
        return out
    if isinstance(x,Mapping) and isinstance(x.get("levels"),Mapping): return dict(x["levels"])
    return dict(x) if isinstance(x,Mapping) else {}

def render_master_infographic(payload: Mapping[str, Any], output_dir: str, filename: str = "NEOWAVE_MASTER_INFOGRAPHIC_2K.png") -> Dict[str, Any]:
    outdir = Path(output_dir); outdir.mkdir(parents=True, exist_ok=True)
    png_path = outdir / filename
    svg_path = outdir / "NEOWAVE_MASTER_INFOGRAPHIC_FALLBACK.svg"
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:
        art=_svg_fallback(payload, svg_path, f"Pillow unavailable: {type(exc).__name__}")
        return {"engine":AIR_VERSION,"status":"FALLBACK_SVG","artifacts":[art],"primary_artifact":art["path"],"error":str(exc)}

    try:
        im = Image.new("RGB", (W,H), _hexrgb(BG)); draw=ImageDraw.Draw(im)
        font_paths=[
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        ]
        bold_paths=[
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ]
        fp=next((p for p in font_paths if Path(p).exists()),None); bp=next((p for p in bold_paths if Path(p).exists()),fp)
        def F(sz,b=False):
            try:return ImageFont.truetype(bp if b else fp, sz) if fp else ImageFont.load_default()
            except:return ImageFont.load_default()
        def rect(box, fill=PANEL, outline=BORDER, radius=10, width=2):
            draw.rounded_rectangle(box, radius=radius, fill=_hexrgb(fill), outline=_hexrgb(outline), width=width)
        def txt(xy, text, size=24, color=WHITE, bold=False, anchor=None):
            draw.text(xy, str(text), font=F(size,bold), fill=_hexrgb(color), anchor=anchor)
        def wrap(text, width):
            return textwrap.wrap(str(text), width=max(8,width)) or [""]
        def panel(x,y,w,h,title,color=CYAN):
            rect((x,y,x+w,y+h)); txt((x+16,y+12),title,size=28,color=color,bold=True); draw.line((x+14,y+52,x+w-14,y+52),fill=_hexrgb(GRID),width=2); return y+64
        def kv(x,y,w,label,value,valcolor=WHITE,size=22):
            txt((x,y),label,size=size,color=MUTED); txt((x+w,y),value,size=size,color=valcolor,bold=True,anchor="ra"); return y+34
        def badge(x,y,w,h,text,color):
            draw.rounded_rectangle((x,y,x+w,y+h),radius=8,fill=_hexrgb(color)); txt((x+w/2,y+h/2),text,size=22,color=BG,bold=True,anchor="mm")

        d,fam,flat=_extract_rows(payload); inst=payload.get("instrument") or {}
        company=_first(d,["company_name","identity.company_name"],inst.get("symbol","UNKNOWN"))
        sector=_first(d,["sector"],inst.get("sector") or "SECTOR N/A")
        cmpv=_first(fam,["market.current_price"],None)
        asof=_first(fam,["market.data_as_of"],"")
        quality=payload.get("master_quality_gate") or d.get("master_quality_gate") or {}
        structural=fam.get("structural") or {}
        technical=((fam.get("technical") or {}).get("timeframes") or {}).get("1D",{})
        part=fam.get("participation") or {}
        rs=fam.get("relative_strength") or {}
        execm=fam.get("execution") or {}
        financial=fam.get("financial") or {}
        sector_intel=fam.get("sector_intelligence") or {}
        scores=fam.get("scores") or {}
        research_forensic=fam.get("research_forensic") or {}
        research_val=fam.get("research_valuation") or {}
        scenarios=_scenario_rows(structural)
        primary_scenario=_primary_scenario(structural)
        levels=_display_levels(structural)
        chart=payload.get("chart_data") or []

        # Header
        txt((42,24),"$NEO",54,WHITE,True); txt((164,24),"WAVE",54,CYAN,True); txt((330,35),"|  V3.5 HARDENED FULLSTACK ANALYSIS",34,WHITE,True)
        txt((44,86),"STRUCTURE | TECHNICAL | PARTICIPATION | SECTOR | FUNDAMENTAL | RISK | DECISION",22,MUTED)
        txt((W-46,28),"DISCIPLINE BUILDS WEALTH",25,WHITE,False,"ra"); draw.line((W-470,68,W-46,68),fill=_hexrgb(CYAN),width=1)
        txt((W-46,78),"DATA. STRUCTURE. EVIDENCE.",19,MUTED,False,"ra")
        rect((16,130,W-16,260),fill=PANEL2)
        txt((40,150),company,48,WHITE,True); txt((40,210),f"{inst.get('exchange','')}:{inst.get('symbol','')}  |  {sector}  |  {asof}",23,MUTED,True)
        txt((W-320,150),_fmt(cmpv,"inr"),48,YELLOW,True,"ra")
        lock_status=_first(quality,["overall_status"],"QUALITY GATE N/A")
        txt((W-40,212),lock_status,22,GREEN if "READY" in str(lock_status) else YELLOW,True,"ra")

        # Top chart + structural view
        y0=282; chart_x=16; chart_w=1360; top_h=650; sx=1390; sw=W-1406
        py=panel(chart_x,y0,chart_w,top_h,"PRICE CHART & NEOWAVE STRUCTURE (Daily)")
        cx0,cy0,cx1,cy1=chart_x+28,py+8,chart_x+chart_w-24,y0+top_h-28
        draw.rectangle((cx0,cy0,cx1,cy1),outline=_hexrgb(GRID),width=1)
        if chart:
            vals=[]
            for r in chart:
                try: vals += [float(r.get("High")),float(r.get("Low"))]
                except: pass
            if vals:
                lo,hi=min(vals),max(vals); pad=(hi-lo)*.06 or 1; lo-=pad; hi+=pad
                n=len(chart); step=(cx1-cx0)/max(n,1)
                for i,r in enumerate(chart):
                    try:
                        o,h,l,c=[float(r[k]) for k in ("Open","High","Low","Close")]
                    except: continue
                    x=cx0+(i+.5)*step
                    yy=lambda v: cy1-(v-lo)/(hi-lo)*(cy1-cy0)
                    col=GREEN if c>=o else RED
                    draw.line((x,yy(l),x,yy(h)),fill=_hexrgb(col),width=max(1,int(step*.15)))
                    bw=max(2,int(step*.55)); draw.rectangle((x-bw/2,min(yy(o),yy(c)),x+bw/2,max(yy(o),yy(c))+1),fill=_hexrgb(col))
                txt((cx0+8,cy0+8),f"High {_fmt(max(vals),'inr')}  |  Low {_fmt(min(vals),'inr')}",20,MUTED)
            else: txt(((cx0+cx1)/2,(cy0+cy1)/2),"OHLC chart data unavailable",28,YELLOW,True,"mm")
        else: txt(((cx0+cx1)/2,(cy0+cy1)/2),"OHLC chart data unavailable",28,YELLOW,True,"mm")

        py=panel(sx,y0,sw,top_h,"NEOWAVE STRUCTURAL VIEW")
        structural_rows=[
            ("Current state",_first(structural,["structural_state","current_state","state"],primary_scenario.get("status") or primary_scenario.get("lifecycle") or "N/A")),
            ("Pattern",_first(structural,["primary_pattern_family","pattern_family","pattern"],primary_scenario.get("pattern_family") or primary_scenario.get("label") or "N/A")),
            ("Activation",_first(structural,["structural_activation_status","activation_status"],"N/A")),
            ("Invalidation",_first(structural,["structural_invalidation_status","invalidation_status"],"N/A")),
            ("Readiness",_deep(quality,"structural_assurance.status","N/A")),
            ("Rule coverage",_fmt(_deep(quality,"structural_assurance.family_coverage_pct"),"pct")),
            ("Numeric audit",_deep(quality,"structural_assurance.numeric_rule_verification.status","N/A")),
        ]
        yy=py
        for a,b in structural_rows:
            for line in wrap(b,25)[:2]: yy=kv(sx+16,yy,sw-32,a if line==wrap(b,25)[0] else "",line,YELLOW if "PROVISION" in str(line) or "BLOCK" in str(line) else WHITE,20)
        if levels:
            yy+=8; txt((sx+16,yy),"FINALIZED LEVELS",21,CYAN,True); yy+=34
            for k,v in list(levels.items())[:7]: yy=kv(sx+16,yy,sw-32,str(k).replace("_"," ").title(),_fmt(v,"inr"),WHITE,19)

        # Four mid panels row 1
        y1=948; gap=12; colw=(W-32-gap*3)//4; h1=520
        panels=[
            ("TECHNICAL INDICATORS", technical, ["rsi14","macd","adx14","atr14","roc20_pct","sma20","sma50","ema20","ema50","kaufman_er20"]),
            ("VOLUME & PARTICIPATION", {**((fam.get("volume") or {}).get("daily") or {}),**part}, ["latest_volume","volume_avg_20","volume_breakout_ratio_20","volume_percentile_60","latest_delivery_pct","delivery_avg_20","participation_confirmation_score"]),
            ("RELATIVE STRENGTH / SECTOR", {**(rs.get("vs_market") or {}), **{f"sector_{k}":v for k,v in (rs.get("vs_sector") or {}).items()}, **((sector_intel.get("alignment") or {}))}, ["return_20_pct","return_60_pct","rs_20_pct","rs_60_pct","sector_rs_20_pct","sector_rs_60_pct","sector_alignment_score"]),
            ("EXECUTION & LIQUIDITY", execm, ["market_cap","adtv_20","turnover_avg_20","turnover_percentile_60","amihud_20","gap_frequency_2pct","execution_quality_score"]),
        ]
        for i,(title,data,keys) in enumerate(panels):
            x=16+i*(colw+gap); yy=panel(x,y1,colw,h1,title); count=0
            for k in keys:
                v=data.get(k) if isinstance(data,Mapping) else None
                if v is None: continue
                label=k.replace("_"," ").title(); col=GREEN if isinstance(v,(int,float)) and v>0 else WHITE
                yy=kv(x+14,yy,colw-28,label,_fmt(v),col,18); count+=1
            if count==0: txt((x+colw/2,y1+h1/2),"NOT AVAILABLE",24,YELLOW,True,"mm")
        
        # Financial / governance / valuation row
        y2=1482; h2=540; wfin=660; wrat=480; wgov=430; wval=W-16*2-gap*3-wfin-wrat-wgov
        x=16; yy=panel(x,y2,wfin,h2,"FINANCIAL PERFORMANCE / QUALITY")
        fkeys=["latest_revenue","latest_ebitda","latest_ebit","latest_pat","latest_cfo","latest_fcf","revenue_cagr_pct","ebitda_margin_pct","pat_margin_pct"]
        for k in fkeys:
            if k in financial: yy=kv(x+14,yy,wfin-28,k.replace("_"," ").title(),_fmt(financial[k]),GREEN if _safe_float_local(financial[k]) and _safe_float_local(financial[k])>0 else WHITE,19)
        if yy < y2+100: txt((x+wfin/2,y2+h2/2),"FINANCIAL DATA NOT AVAILABLE",22,YELLOW,True,"mm")
        x+=wfin+gap; yy=panel(x,y2,wrat,h2,"KEY FUNDAMENTAL RATIOS")
        for k in ["roe_pct","roa_pct","roic_pct","croic_pct","debt_equity","net_debt_ebitda","interest_coverage","cash_conversion_cycle_days"]:
            if k in financial: yy=kv(x+14,yy,wrat-28,k.replace("_"," ").title(),_fmt(financial[k]),WHITE,18)
        x+=wrat+gap; yy=panel(x,y2,wgov,h2,"CREDIT & GOVERNANCE")
        gov_items=[]
        if isinstance(research_forensic,Mapping):
            for k,v in list(research_forensic.items())[:10]:
                if not isinstance(v,(dict,list)): gov_items.append((k,v))
        if gov_items:
            for k,v in gov_items[:9]: yy=kv(x+14,yy,wgov-28,str(k).replace("_"," ").title(),str(v),RED if "HIGH" in str(v).upper() or "AVOID" in str(v).upper() else WHITE,17)
        else: txt((x+wgov/2,y2+h2/2),"GOVERNANCE RESEARCH\nNOT AVAILABLE",21,YELLOW,True,"mm")
        x+=wgov+gap; yy=panel(x,y2,wval,h2,"VALUATION")
        if isinstance(research_val,Mapping) and research_val:
            for k,v in list(research_val.items())[:10]:
                if not isinstance(v,(dict,list)): yy=kv(x+12,yy,wval-24,str(k).replace("_"," ").title(),str(v),WHITE,17)
        else: txt((x+wval/2,y2+h2/2),"VALUATION\nNOT AVAILABLE",21,YELLOW,True,"mm")

        # Bottom scenario / decision / verdict
        y3=2036; h3=770; w1=555; w2=775; w3=W-32-gap*2-w1-w2
        x=16; yy=panel(x,y3,w1,h3,"NEOWAVE SCENARIO MAP")
        scenlist=[]
        if isinstance(scenarios,Mapping): scenlist=[dict(v, id=k) if isinstance(v,Mapping) else {"id":k,"label":v} for k,v in scenarios.items()]
        elif isinstance(scenarios,list): scenlist=[v for v in scenarios if isinstance(v,Mapping)]
        if scenlist:
            for s in scenlist[:8]:
                sid=s.get("id") or s.get("scenario_id") or "?"; cls=s.get("classification") or s.get("lifecycle") or ""; pf=s.get("pattern_family") or s.get("label") or ""
                txt((x+14,yy),f"{sid}  {cls}",19,CYAN,True); yy+=28
                for line in wrap(pf,34)[:2]: txt((x+28,yy),line,17,WHITE); yy+=24
                yy+=8
        else: txt((x+w1/2,y3+h3/2),"SCENARIOS NOT AVAILABLE",21,YELLOW,True,"mm")
        x+=w1+gap; yy=panel(x,y3,w2,h3,"DECISION MAP / FINALIZED LEVELS")
        if levels:
            for k,v in list(levels.items())[:13]:
                col=GREEN if any(z in str(k).lower() for z in ["target","recovery","activation","breakout"]) else (RED if "invalid" in str(k).lower() else YELLOW)
                yy=kv(x+16,yy,w2-32,str(k).replace("_"," ").title(),_fmt(v,"inr"),col,19)
        else: txt((x+w2/2,y3+h3/2),"FINALIZED LEVELS NOT AVAILABLE",21,YELLOW,True,"mm")
        x+=w2+gap; yy=panel(x,y3,w3,h3,"FINAL VERDICT",GREEN)
        verdict_rows=[
            ("NEOWAVE state",_first(structural,["structural_state","current_state"],"N/A")),
            ("Technical",_fmt(scores.get("technical_confirmation_score"))),
            ("Participation",_fmt(scores.get("participation_score"))),
            ("Sector",_fmt(scores.get("sector_alignment_score"))),
            ("Execution",_fmt(scores.get("execution_quality_score"))),
            ("Fundamental",_fmt(scores.get("fundamental_quality_proxy"))),
            ("Structural lock", "PERMITTED" if _deep(quality,"final_structural_lock_permitted",False) else "BLOCKED / PROVISIONAL"),
            ("Investment stance", "PERMITTED" if _deep(quality,"investment_stance_permitted",False) else "RESEARCH INCOMPLETE / CONDITIONAL"),
        ]
        for a,b in verdict_rows:
            c=GREEN if any(z in str(b).upper() for z in ["PERMITTED","PASS","READY"]) else (RED if "BLOCK" in str(b).upper() else YELLOW)
            yy=kv(x+14,yy,w3-28,a,b,c,17)
        yy+=12
        stance=_first(d,["research_stance","final_verdict"],None)
        if stance:
            badge(x+20,yy,w3-40,52,str(stance)[:40],GREEN if "AVOID" not in str(stance).upper() else RED)
        else:
            badge(x+20,yy,w3-40,52,"NO FINAL STANCE WITHOUT EVIDENCE",YELLOW)

        # Footer
        footy=2828
        draw.line((16,footy,W-16,footy),fill=_hexrgb(CYAN),width=2)
        txt((30,footy+22),"A TURNAROUND STORY MUST FIRST SURVIVE THE BALANCE SHEET.",21,WHITE,False)
        txt((W/2,footy+80),"STRUCTURE SHOWS THE PATH.  FUNDAMENTALS KEEP YOU ALIVE.",25,WHITE,True,"mm")
        txt((30,H-58),"$NEOWAVE V3.4  |  AIR-2.0  |  MQG-1.0",19,CYAN)
        txt((W/2,H-58),"RESEARCH TOOL • NOT PERSONALIZED INVESTMENT ADVICE",17,MUTED,False,"ma")
        txt((W-30,H-58),"DISCIPLINE > OPINION",17,CYAN,False,"ra")

        im.save(png_path, format="PNG", optimize=True)
        art=_artifact(png_path,"png","SUCCESS")
        return {"engine":AIR_VERSION,"status":"SUCCESS","canvas":{"width":W,"height":H,"aspect_ratio":"2:3"},"artifacts":[art],"primary_artifact":art["path"],"fallback_used":False}
    except Exception as exc:
        art=_svg_fallback(payload,svg_path,f"PNG render failed: {type(exc).__name__}: {exc}")
        return {"engine":AIR_VERSION,"status":"FALLBACK_SVG","artifacts":[art],"primary_artifact":art["path"],"fallback_used":True,"error":f"{type(exc).__name__}: {exc}"}


def _safe_float_local(v):
    try:
        x=float(v); return x if math.isfinite(x) else None
    except:return None


def main():
    import argparse
    ap=argparse.ArgumentParser(description="NEOWAVE AIR-2.0 mandatory master infographic renderer")
    ap.add_argument("--payload",required=True); ap.add_argument("--output-dir",required=True); ap.add_argument("--filename",default="NEOWAVE_MASTER_INFOGRAPHIC_2K.png")
    a=ap.parse_args(); payload=json.loads(Path(a.payload).read_text(encoding="utf-8")); result=render_master_infographic(payload,a.output_dir,a.filename); print(json.dumps(result,indent=2))


if __name__=="__main__": main()
