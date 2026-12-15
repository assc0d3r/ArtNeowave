# Installation and data-admission requirements

1. Extract one package to a clean directory. Do not overlay it onto an older NEOWAVE tree.
2. Use Python 3.10 or later and install the declared packages with `python -m pip install -r requirements.txt`.
3. Verify package integrity with `python dna_lock.py --verify`.
4. On Windows, start the local terminal with `start_local.bat`. Default address: `http://127.0.0.1:8080`.
5. Supply governed source files in the documented canonical/ingress workflow. Six exact timeframes are required: 15M, 1H, 3H, 1D, 1W and 1M.

## Required external authority evidence

The 3.3.134 MDA bridge requires one externally provider-signed Ed25519 receipt for each exact timeframe CSV and an active external trust-root file. The CSV hash, timeframe and `CandleEnd` mapping must match the signed receipt. All six files must admit atomically; any missing or invalid item blocks all frames. No directory scan, stale-source, partial-frame or raw-OHLC fallback is permitted.

A signed NSE trading calendar and separate MDA-04–12 checks (session/partial-bar governance, child completeness, OHLC reconciliation, volume, special sessions, ledger anchoring and cutoff reconciliation) remain external prerequisites. This 3.3.134 bridge does **not** execute or certify those checks. Do not treat a receipt/hash pass as full source qualification.

## Analytical data separation

Chapter 2 builds the governed one-price analytical series for SDE discovery. Original admitted OHLC remains a separate immutable raw/range channel for range-dependent consumers. Missing or invalid Chapter 2 evidence must block; it must never trigger raw-OHLC substitution. Preserve instrument provenance: cash/futures, venue, country, currency, session/timezone, adjusted basis, and futures contract/roll metadata.

## Runtime authority

The engines generate candidate structural evidence. The package does not grant provider authentication, canonical selection, certification, final lock, trade authorization or structural mutation. Keep `BLOCKED` distinct from `FAILED`; keep unknown evidence explicit.
