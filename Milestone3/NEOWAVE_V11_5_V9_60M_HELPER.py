#!/usr/bin/env python3
import argparse, importlib.util, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADAPTER_PATH = HERE / 'NEOWAVE_V11_5_EXCHANGE_NATIVE_60M_ADAPTER.py'
spec = importlib.util.spec_from_file_location('v9_adapter', ADAPTER_PATH)
V9 = importlib.util.module_from_spec(spec)
sys.modules['v9_adapter'] = V9
spec.loader.exec_module(V9)

p = argparse.ArgumentParser()
p.add_argument('--symbol', required=True)
p.add_argument('--start', required=True)
p.add_argument('--end', required=True)
p.add_argument('--out', required=True)
p.add_argument('--timeout', type=int, default=4)
a = p.parse_args()

dl = V9.ExchangeOHLCDownloader(timeout=max(1, min(a.timeout, 8)))
df = dl.fetch_nse_intraday(a.symbol, a.start, a.end)
out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(out, index=False)
print('NEOWAVE_V9_60M_JSON=' + json.dumps({'rows': len(df), 'out': str(out)}, default=str))
