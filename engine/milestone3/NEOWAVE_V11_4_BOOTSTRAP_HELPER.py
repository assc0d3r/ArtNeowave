#!/usr/bin/env python3
import argparse, importlib.util, json, sys, datetime as dt
from pathlib import Path
import pandas as pd
import requests

HERE=Path(__file__).resolve().parent
V10_PATH=HERE/'NEOWAVE_V10_COMPLETE_AUTONOMOUS.py'
spec=importlib.util.spec_from_file_location('v10', V10_PATH)
V10=importlib.util.module_from_spec(spec); sys.modules['v10']=V10; spec.loader.exec_module(V10)

p=argparse.ArgumentParser()
p.add_argument('--mode', choices=['identity','daily','independent_daily'], required=True)
p.add_argument('--symbol', required=True)
p.add_argument('--reference-date')
p.add_argument('--start')
p.add_argument('--end')
p.add_argument('--out')
p.add_argument('--timeout', type=int, default=5)
a=p.parse_args()

if a.mode in {'identity','daily'}:
    dl=V10.ExchangeOHLCDownloader(timeout=a.timeout)
    if a.mode=='identity':
        meta=dl._nse_token_from_security_master(a.symbol, reference_date=a.reference_date)
        print('NEOWAVE_BOOTSTRAP_JSON='+json.dumps(meta, default=str))
    else:
        if not (a.start and a.end and a.out):
            raise SystemExit('daily mode requires --start --end --out')
        df=dl._fetch_nse_daily_from_official_archive(a.symbol, V10.as_date(a.start), V10.as_date(a.end))
        out=Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        print('NEOWAVE_BOOTSTRAP_DAILY='+json.dumps({'rows':len(df),'out':str(out)}, default=str))
else:
    if not (a.start and a.end and a.out):
        raise SystemExit('independent_daily mode requires --start --end --out')
    start=pd.Timestamp(a.start, tz='Asia/Kolkata')
    end=pd.Timestamp(a.end, tz='Asia/Kolkata') + pd.Timedelta(days=1)
    p1=int(start.tz_convert('UTC').timestamp())
    p2=int(end.tz_convert('UTC').timestamp())
    ticker=f"{a.symbol.strip().upper()}.NS"
    url=f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    params={'period1':p1,'period2':p2,'interval':'1d','events':'history','includeAdjustedClose':'true'}
    r=requests.get(url,params=params,timeout=min(max(a.timeout,1),8),headers={'User-Agent':'Mozilla/5.0'})
    r.raise_for_status()
    js=r.json(); result=((js.get('chart') or {}).get('result') or [])
    if not result:
        err=((js.get('chart') or {}).get('error'))
        raise RuntimeError(f'Yahoo chart returned no result: {err}')
    x=result[0]; ts=x.get('timestamp') or []; q=(((x.get('indicators') or {}).get('quote') or [{}])[0])
    n=min(len(ts),*(len(q.get(k) or []) for k in ['open','high','low','close','volume'])) if ts else 0
    rows=[]
    for i in range(n):
        vals=[q.get('open')[i],q.get('high')[i],q.get('low')[i],q.get('close')[i]]
        if any(v is None for v in vals):
            continue
        d=pd.Timestamp(ts[i],unit='s',tz='UTC').tz_convert('Asia/Kolkata').date()
        rows.append({'TradeDate':d,'Open':vals[0],'High':vals[1],'Low':vals[2],'Close':vals[3],
                     'Volume':(q.get('volume')[i] if q.get('volume') and i < len(q.get('volume')) else None)})
    df=V10.normalize_daily_raw(pd.DataFrame(rows))
    out=Path(a.out); out.parent.mkdir(parents=True, exist_ok=True); df.to_csv(out,index=False)
    print('NEOWAVE_BOOTSTRAP_INDEPENDENT_DAILY='+json.dumps({'provider':'YAHOO_FINANCE_DAILY','ticker':ticker,'rows':len(df),'out':str(out)},default=str))
