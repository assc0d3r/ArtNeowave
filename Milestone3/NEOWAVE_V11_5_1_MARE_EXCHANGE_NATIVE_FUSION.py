#!/usr/bin/env python3
"""$NEOWAVE V11.5.1 MARE Exchange-Native Fusion

Extends V11.4 with a bounded direct NSE Charting 60-minute fallback extracted
from the user's V9 downloader. The fallback never populates canonical 5-minute
storage. It may rescue 1H and derive 3H only after session OHLC reconciliation
against the currently-authorized daily anchor.
"""
from __future__ import annotations
import argparse, datetime as dt, importlib.util, json, os, subprocess, sys, time
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
V114_PATH = HERE / 'NEOWAVE_V11_4_MARE_INDEPENDENT_DAILY_BOOTSTRAP.py'
V9_HELPER_PATH = HERE / 'NEOWAVE_V11_5_V9_60M_HELPER.py'
spec = importlib.util.spec_from_file_location('neowave_v114', V114_PATH)
V114 = importlib.util.module_from_spec(spec); sys.modules['neowave_v114'] = V114; spec.loader.exec_module(V114)
V10 = V114.V10

# Deployment hardening: V11.5.1 carries the V11.4 bootstrap helper inline so
# materializing only the main engine cannot silently disable identity/daily routes.
_EMBEDDED_V114_HELPER = '#!/usr/bin/env python3\nimport argparse, importlib.util, json, sys, datetime as dt\nfrom pathlib import Path\nimport pandas as pd\nimport requests\n\nHERE=Path(__file__).resolve().parent\nV10_PATH=HERE/\'NEOWAVE_V10_COMPLETE_AUTONOMOUS.py\'\nspec=importlib.util.spec_from_file_location(\'v10\', V10_PATH)\nV10=importlib.util.module_from_spec(spec); sys.modules[\'v10\']=V10; spec.loader.exec_module(V10)\n\np=argparse.ArgumentParser()\np.add_argument(\'--mode\', choices=[\'identity\',\'daily\',\'independent_daily\'], required=True)\np.add_argument(\'--symbol\', required=True)\np.add_argument(\'--reference-date\')\np.add_argument(\'--start\')\np.add_argument(\'--end\')\np.add_argument(\'--out\')\np.add_argument(\'--timeout\', type=int, default=5)\na=p.parse_args()\n\nif a.mode in {\'identity\',\'daily\'}:\n    dl=V10.ExchangeOHLCDownloader(timeout=a.timeout)\n    if a.mode==\'identity\':\n        meta=dl._nse_token_from_security_master(a.symbol, reference_date=a.reference_date)\n        print(\'NEOWAVE_BOOTSTRAP_JSON=\'+json.dumps(meta, default=str))\n    else:\n        if not (a.start and a.end and a.out):\n            raise SystemExit(\'daily mode requires --start --end --out\')\n        df=dl._fetch_nse_daily_from_official_archive(a.symbol, V10.as_date(a.start), V10.as_date(a.end))\n        out=Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)\n        df.to_csv(out, index=False)\n        print(\'NEOWAVE_BOOTSTRAP_DAILY=\'+json.dumps({\'rows\':len(df),\'out\':str(out)}, default=str))\nelse:\n    if not (a.start and a.end and a.out):\n        raise SystemExit(\'independent_daily mode requires --start --end --out\')\n    start=pd.Timestamp(a.start, tz=\'Asia/Kolkata\')\n    end=pd.Timestamp(a.end, tz=\'Asia/Kolkata\') + pd.Timedelta(days=1)\n    if start.date() < dt.date(1980,1,1) or (end-pd.Timedelta(days=1)).date() > dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=2) or start.date() > (end-pd.Timedelta(days=1)).date():\n        raise SystemExit(f\'INVALID_DATA_DATE_WINDOW:start={start.date()}:end={(end-pd.Timedelta(days=1)).date()}\')\n    p1=int(start.tz_convert(\'UTC\').timestamp())\n    p2=int(end.tz_convert(\'UTC\').timestamp())\n    ticker=f"{a.symbol.strip().upper()}.NS"\n    url=f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"\n    params={\'period1\':p1,\'period2\':p2,\'interval\':\'1d\',\'events\':\'history\',\'includeAdjustedClose\':\'true\'}\n    r=requests.get(url,params=params,timeout=min(max(a.timeout,1),8),headers={\'User-Agent\':\'Mozilla/5.0\'})\n    r.raise_for_status()\n    js=r.json(); result=((js.get(\'chart\') or {}).get(\'result\') or [])\n    if not result:\n        err=((js.get(\'chart\') or {}).get(\'error\'))\n        raise RuntimeError(f\'Yahoo chart returned no result: {err}\')\n    x=result[0]; ts=x.get(\'timestamp\') or []; q=(((x.get(\'indicators\') or {}).get(\'quote\') or [{}])[0])\n    n=min(len(ts),*(len(q.get(k) or []) for k in [\'open\',\'high\',\'low\',\'close\',\'volume\'])) if ts else 0\n    rows=[]\n    for i in range(n):\n        vals=[q.get(\'open\')[i],q.get(\'high\')[i],q.get(\'low\')[i],q.get(\'close\')[i]]\n        if any(v is None for v in vals):\n            continue\n        d=pd.Timestamp(ts[i],unit=\'s\',tz=\'UTC\').tz_convert(\'Asia/Kolkata\').date()\n        rows.append({\'TradeDate\':d,\'Open\':vals[0],\'High\':vals[1],\'Low\':vals[2],\'Close\':vals[3],\n                     \'Volume\':(q.get(\'volume\')[i] if q.get(\'volume\') and i < len(q.get(\'volume\')) else None)})\n    df=V10.normalize_daily_raw(pd.DataFrame(rows))\n    out=Path(a.out); out.parent.mkdir(parents=True, exist_ok=True); df.to_csv(out,index=False)\n    print(\'NEOWAVE_BOOTSTRAP_INDEPENDENT_DAILY=\'+json.dumps({\'provider\':\'YAHOO_FINANCE_DAILY\',\'ticker\':ticker,\'rows\':len(df),\'out\':str(out)},default=str))\n'

def _ensure_v114_bootstrap_helper():
    p = HERE / 'NEOWAVE_V11_4_BOOTSTRAP_HELPER.py'
    if not p.exists():
        p.write_text(_EMBEDDED_V114_HELPER, encoding='utf-8')
    V114.BOOTSTRAP_HELPER_PATH = p
    return p

_ensure_v114_bootstrap_helper()

ENGINE_VERSION = '11.5.1-MARE-EXCHANGE-NATIVE-FUSION-SELFHEAL'
MARE_SCHEMA_VERSION = 'MARE-1.5.1-EXCHANGE-NATIVE-FUSION-SELFHEAL'
V9_60M_PRIORITY = 96
V9_60M_SOURCE = 'NSE_CHARTING_V9_DIRECT_60M'
V9_60M_SOURCE_FAMILY = 'NSE_CHARTING'
V9_60M_TRANSPORT = 'V9_NATIVE_60M'
DEFAULT_V9_60M_WALL_BUDGET = 12


def _atomic_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    os.replace(tmp, path)


def _normalize_60m_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=['Timestamp','Open','High','Low','Close','Volume'])
    try:
        raw = pd.read_csv(path)
    except Exception:
        return pd.DataFrame(columns=['Timestamp','Open','High','Low','Close','Volume'])
    if raw.empty:
        return pd.DataFrame(columns=['Timestamp','Open','High','Low','Close','Volume'])
    return V10.normalize_intraday_raw(raw)


def _load_daily_anchor_for_manifest(cache_dir: Path, manifest: dict, start_d: dt.date, end_d: dt.date) -> pd.DataFrame:
    authority = ((manifest.get('mare') or {}).get('daily_authority') or {}).get('state')
    if authority == 'NSE_OFFICIAL':
        d = V10._load_daily_cache(cache_dir / 'daily_raw.csv.gz')
    else:
        # V11.4 independent cache is deliberately separate from official cache.
        candidates = [cache_dir/'daily_independent_v114.csv.gz', cache_dir/'daily_independent_v114.csv']
        d = pd.DataFrame()
        for p in candidates:
            if p.exists():
                try:
                    x = pd.read_csv(p)
                    x['TradeDate'] = pd.to_datetime(x['TradeDate'], format='%Y-%m-%d', errors='coerce').dt.date
                    for c in ['Open','High','Low','Close','Volume']:
                        if c in x: x[c] = pd.to_numeric(x[c], errors='coerce')
                    d = x.dropna(subset=['TradeDate','Open','High','Low','Close'])
                    break
                except Exception:
                    pass
    if d is None or d.empty:
        return pd.DataFrame(columns=['TradeDate','Open','High','Low','Close','Volume'])
    return d[d['TradeDate'].map(lambda x: start_d <= x <= end_d)].copy()


def _build_v9_frames(accepted: pd.DataFrame, exchange: str, symbol: str):
    """Build 1H directly from validated 60m observations and 3H from them.

    V10 resampling is used so both frames retain the 09:15 session anchor and
    final 15-minute partial-session semantics.
    """
    if accepted is None or accepted.empty:
        return V10.empty_frame(), V10.empty_frame()
    source = 'NSE Charting direct 60m fallback (V9), daily-anchor reconciled'
    h1 = V10.resample_intraday(accepted, exchange, symbol, 60, source)
    h3 = V10.resample_intraday(accepted, exchange, symbol, 180, source)
    return h1, h3


class NEOWAVEV115MAREInput(V114.NEOWAVEV11MAREInput):
    def _v9_cache_path(self, cache_dir: Path) -> Path:
        return cache_dir / 'intraday_60m_v9_raw.csv.gz'

    def _load_v9_cache(self, cache_dir: Path) -> pd.DataFrame:
        p = self._v9_cache_path(cache_dir)
        if not p.exists():
            return pd.DataFrame(columns=['Timestamp','Open','High','Low','Close','Volume'])
        try:
            return V10.normalize_intraday_raw(pd.read_csv(p))
        except Exception:
            return pd.DataFrame(columns=['Timestamp','Open','High','Low','Close','Volume'])

    def _save_v9_cache(self, cache_dir: Path, df: pd.DataFrame):
        if df is None or df.empty: return
        p = self._v9_cache_path(cache_dir); p.parent.mkdir(parents=True, exist_ok=True)
        out = df.copy(); out['Timestamp'] = out['Timestamp'].astype(str)
        out.to_csv(p, index=False, compression='gzip')

    def _bounded_v9_60m(self, symbol: str, start_d: dt.date, end_d: dt.date, cache_dir: Path, ledger) -> dict:
        existing = self._load_v9_cache(cache_dir)
        if not existing.empty:
            got = set(existing['Timestamp'].dt.tz_convert(V10.IST).dt.date)
            requested = {start_d + dt.timedelta(days=i) for i in range((end_d-start_d).days+1)}
            if any(d in got for d in requested):
                ledger.write({'layer':'v9_60m_fallback','route':V9_60M_TRANSPORT,'status':'CACHE_AVAILABLE','rows':len(existing)})
                return {'status':'CACHE_AVAILABLE','rows':int(len(existing)),'cache':str(self._v9_cache_path(cache_dir))}
        tmp = cache_dir / 'bootstrap_tmp' / f'v9_60m_{start_d}_{end_d}.csv'
        tmp.parent.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        try:
            cp = subprocess.run([
                sys.executable, str(V9_HELPER_PATH), '--symbol', symbol, '--start', str(start_d), '--end', str(end_d),
                '--out', str(tmp), '--timeout', '4'
            ], capture_output=True, text=True, timeout=DEFAULT_V9_60M_WALL_BUDGET)
            if cp.returncode != 0:
                err = (cp.stderr or cp.stdout or '')[-1600:]
                ledger.write({'layer':'v9_60m_fallback','route':V9_60M_TRANSPORT,'status':f'FAILED_RC_{cp.returncode}','error':err,'elapsed_ms':int((time.monotonic()-started)*1000)})
                return {'status':f'FAILED_RC_{cp.returncode}','rows':0,'error':err}
            new = _normalize_60m_csv(tmp)
            merged = V10._merge_intraday(existing, new) if not existing.empty else new
            self._save_v9_cache(cache_dir, merged)
            ledger.write({'layer':'v9_60m_fallback','route':V9_60M_TRANSPORT,'status':'SUCCESS','rows':len(new),'cached_rows':len(merged),'elapsed_ms':int((time.monotonic()-started)*1000)})
            return {'status':'SUCCESS','rows':int(len(new)),'cached_rows':int(len(merged)),'cache':str(self._v9_cache_path(cache_dir))}
        except subprocess.TimeoutExpired:
            ledger.write({'layer':'v9_60m_fallback','route':V9_60M_TRANSPORT,'status':'FAST_FAIL_TIMEOUT','hard_budget_seconds':DEFAULT_V9_60M_WALL_BUDGET})
            return {'status':'FAST_FAIL_TIMEOUT','rows':0,'hard_budget_seconds':DEFAULT_V9_60M_WALL_BUDGET}
        except Exception as exc:
            ledger.write({'layer':'v9_60m_fallback','route':V9_60M_TRANSPORT,'status':'FAILED','error':f'{type(exc).__name__}: {exc}'})
            return {'status':'FAILED','rows':0,'error':f'{type(exc).__name__}: {exc}'}
        finally:
            try: tmp.unlink(missing_ok=True)
            except Exception: pass

    def prepare(self, exchange: str, symbol: str, start, end, output_dir=None, generate_charts=True):
        manifest, frames = super().prepare(exchange, symbol, start, end, output_dir=output_dir, generate_charts=generate_charts)
        exchange = str(exchange).strip().upper(); symbol = str(symbol).strip().upper()
        if exchange != 'NSE':
            manifest['engine'] = '$NEOWAVE_AUTONOMOUS_INPUT_V11_5_1_MARE_EXCHANGE_NATIVE_FUSION'
            manifest['engine_version'] = ENGINE_VERSION
            return manifest, frames

        start_d, end_d = V10.as_date(start), V10.as_date(end)
        cache_dir = self.cache_root / exchange / V10._safe_symbol(symbol)
        ledger = V114.AcquisitionLedger(cache_dir / 'acquisition_ledger.jsonl')
        daily_anchor = _load_daily_anchor_for_manifest(cache_dir, manifest, start_d, end_d)
        canonical_5m_usable = not frames.get('1H', V10.empty_frame()).empty and not frames.get('3H', V10.empty_frame()).empty

        fallback = {'status':'NOT_NEEDED','rows':0}
        validation = []
        accepted = pd.DataFrame(columns=['Timestamp','Open','High','Low','Close','Volume'])
        use_v9 = not canonical_5m_usable and not daily_anchor.empty
        if use_v9:
            fallback = self._bounded_v9_60m(symbol, start_d, end_d, cache_dir, ledger)
            raw60 = self._load_v9_cache(cache_dir)
            if not raw60.empty:
                s = V10.session_ts(start_d, V10.MARKET_OPEN); e = V10.session_ts(end_d, V10.MARKET_CLOSE)+pd.Timedelta(seconds=1)
                raw60 = raw60[(raw60['Timestamp']>=s)&(raw60['Timestamp']<e)].copy()
                accepted, validation = V114.reconcile_intraday_to_daily(raw60, daily_anchor)
                for ev in validation:
                    ledger.write({'layer':'v9_60m_validation','route':V9_60M_TRANSPORT,**ev})
                if not accepted.empty:
                    h1, h3 = _build_v9_frames(accepted, exchange, symbol)
                    if frames.get('1H', V10.empty_frame()).empty: frames['1H'] = h1
                    if frames.get('3H', V10.empty_frame()).empty: frames['3H'] = h3
                    frames = V10._exclude_developing(frames)
                    canonical_dir = Path(output_dir) if output_dir else cache_dir / 'canonical'
                    paths = V10._save_standard_frames(frames, canonical_dir, exchange, symbol)
                    manifest['canonical_files'] = {tf:{'path':str(p),'sha256':V10.sha256_file(p),'rows':int(len(frames[tf]))} for tf,p in paths.items()}
                    manifest['timeframes'] = {tf:V10._frame_stats(df,start_d,end_d) for tf,df in frames.items()}

        authority_state = (((manifest.get('mare') or {}).get('daily_authority') or {}).get('state') or 'NONE')
        v9_active = bool(not accepted.empty and (not canonical_5m_usable))
        if v9_active:
            if authority_state == 'NSE_OFFICIAL':
                manifest['status'] = 'READY_WITH_V9_60M_STRUCTURAL_FALLBACK'
            else:
                manifest['status'] = 'READY_PROVISIONAL_WITH_V9_60M_STRUCTURAL_FALLBACK'

        manifest['engine'] = '$NEOWAVE_AUTONOMOUS_INPUT_V11_5_MARE_EXCHANGE_NATIVE_FUSION'
        manifest['engine_version'] = ENGINE_VERSION
        mare = manifest.setdefault('mare', {})
        mare['schema'] = MARE_SCHEMA_VERSION
        mare['v9_60m_fallback'] = {
            **fallback,
            'enabled': True,
            'priority': V9_60M_PRIORITY,
            'source': V9_60M_SOURCE,
            'source_family': V9_60M_SOURCE_FAMILY,
            'transport': V9_60M_TRANSPORT,
            'independent_source': False,
            'canonical_5m_usable_before_fallback': canonical_5m_usable,
            'activated': v9_active,
            'accepted_60m_rows': int(len(accepted)),
            'validation_events': len(validation),
            'writes_to_canonical_5m': False,
        }
        mare['structural_capability'] = {
            'higher_degree_analysis': bool(not frames.get('1H',V10.empty_frame()).empty and not frames.get('3H',V10.empty_frame()).empty and not frames.get('1D',V10.empty_frame()).empty),
            'lower_degree_confirmation': 'FULL' if canonical_5m_usable else ('LIMITED_60M_FALLBACK' if v9_active else 'UNAVAILABLE'),
            'canonical_5m_required_for_full_lower_degree_confirmation': True,
            'v9_60m_may_finalize_structural_lock': bool(v9_active and authority_state == 'NSE_OFFICIAL'),
            'note': 'V9 60m fallback can support 1H/3H structural analysis after daily OHLC reconciliation but never impersonates canonical 5m evidence.'
        }
        manifest.setdefault('source_policy', {})['authority_96'] = 'Direct NSE Charting 60m fallback extracted from V9; SourceFamily=NSE_CHARTING; non-independent; 1H/3H only; never canonical 5m.'
        manifest_path = cache_dir / 'NEOWAVE_INPUT_MANIFEST_V11_5_MARE.json'
        _atomic_json(manifest_path, manifest)
        manifest['manifest_path'] = str(manifest_path)
        manifest['manifest_sha256'] = V10.sha256_file(manifest_path)
        return manifest, frames


def _print_summary(manifest, frames):
    print('\n' + '='*100)
    print('$NEOWAVE V11.5.1 MARE Exchange-Native Fusion - ACQUISITION & RECOVERY SUMMARY')
    print('='*100)
    print('Status:', manifest.get('status'))
    print('Instrument:', f"{manifest.get('instrument',{}).get('exchange')}:{manifest.get('instrument',{}).get('symbol')}")
    v9 = ((manifest.get('mare') or {}).get('v9_60m_fallback') or {})
    print(f"V9 60m fallback: {v9.get('status')} | activated={v9.get('activated')} | accepted={v9.get('accepted_60m_rows',0)}")
    cap = ((manifest.get('mare') or {}).get('structural_capability') or {})
    print('Structural capability:', cap.get('higher_degree_analysis'), '| lower-degree:', cap.get('lower_degree_confirmation'))
    for tf in ('1H','3H','1D','1W','1M'):
        st = (manifest.get('timeframes') or {}).get(tf,{})
        print(f"{tf:>3}: {len(frames.get(tf,[])):>7,} bars | {st.get('first')} -> {st.get('last')} | {st.get('status')}")
    print('Manifest:', manifest.get('manifest_path'))


def main():
    ap=argparse.ArgumentParser(description='$NEOWAVE V11.5 MARE Exchange-Native Fusion')
    ap.add_argument('--exchange',default='NSE',choices=['NSE','BSE','nse','bse'])
    ap.add_argument('--symbol',required=True); ap.add_argument('--start',required=True); ap.add_argument('--end',required=True)
    ap.add_argument('--cache-root',default=V10.DEFAULT_CACHE_ROOT); ap.add_argument('--output-dir'); ap.add_argument('--no-charts',action='store_true')
    a=ap.parse_args(); eng=NEOWAVEV115MAREInput(cache_root=a.cache_root)
    m,f=eng.prepare(a.exchange,a.symbol,a.start,a.end,output_dir=a.output_dir,generate_charts=not a.no_charts); _print_summary(m,f)

if __name__=='__main__': main()
