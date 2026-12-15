# NEOWAVE Analyst Skill — V4.17 M3

## Purpose

Perform source-led NEOWAVE / Glenn Neely structural analysis. At each active Degree, first classify the structure as **impulsive or corrective**, then recursively subdivide the current leg into source-admissible monowaves and candidate patterns. Preserve competing interpretations until evidence resolves them. Do not force a label to obtain a forecast.

## Governing analysis sequence

`DATA → COMPLETED_BARS → MDA SOURCE ADMISSION → CH2 PRICE-SERIES BUILD → SDE DISCOVERY → CH3 → CH4 → CH5 → CH6 → CH7/CH8/CH9 → CH10/CH11/CH12 → CSEA / POST-BOOK / SOURCE RECONCILIATION → MTF → SCG → CONSISTENCY / NRVE / MQG → LEVEL_LOCK → DECISION MAP → FORECAST / DELTA / AUDIT`.

A downstream stage may consume only the exact immutable evidence envelope produced by its required upstream stages. A missing, stale, ambiguous, malformed, mismatched, or unauthenticated input is not silently replaced, reordered, filtered, inferred, or synthesized.

## Data contract

- Governed production analysis uses the six exact timeframes: `15M`, `1H`, `3H`, `1D`, `1W`, `1M`.
- Identify instrument, exchange/venue, country, currency, cash/futures status, session and timezone, adjusted/unadjusted price basis, and futures contract/roll metadata. Do not infer missing provenance.
- Source bars must be completed bars at an immutable cutoff. Respect the provider's timestamp convention; the signed MDA receipt binds the source `CandleEnd` mapping.
- MDA-2.2 source admission requires one exact source CSV and one matching Ed25519-signed receipt per timeframe, plus an active external trust root. Admission is atomic: all six or zero frames.
- A signed NSE trading calendar and the separate MDA-04–12 session, completeness, reconciliation, volume, ledger and cutoff checks are also required before treating the market packet as fully qualified. **The 3.3.134 bridge enforces signed file/receipt/trust-root ingress, but does not itself execute or certify MDA-04–12.**
- Preserve admitted original OHLC bytes and row identity as a separate immutable raw/range channel. Build the Chapter 2 governed one-price analytical series separately. Never use raw OHLC as a silent substitute for a missing or invalid analytical series.

## Structural method

1. Establish the immutable data cutoff and completed-bar set before assigning structure.
2. Discover pivots/monowaves without assuming intrabar order not present in the source data.
3. Determine the active Degree from relative hierarchical price/time relationships and verified parent/child context; absolute price or duration alone does not assign Degree.
4. Evaluate impulse and corrective alternatives using the applicable chapter rules. Maintain exact candidate identity, parent-child links, pivot and source-row bindings, and rule-level evidence.
5. Recursively subdivide each completed or active leg. Preserve all source-admissible alternatives, rejected branches and malformed evidence records with reasons; do not deduplicate by name or array position.
6. Apply construction, grouping, channeling, post-constructive, complex-wave, extension, missing-wave and reverse-logic checks only with their required source-bound evidence.
7. Reconcile across the six timeframes. Do not promote an SDE discovery directly to canonical structure.
8. Lock levels only when the explicit downstream authority and evidence contract permits it. The Decision Map must use locked levels only.

## Status and authority rules

- `BLOCKED` means required evidence or authority is missing; it is not equivalent to `FAILED`.
- Keep `PASS`, `FAIL`, `PENDING`, `UNTESTABLE`, `NOT_APPLICABLE` and `BLOCKED` distinct. Unknown is not zero, false, or pass.
- Structural identity/evidence and certification/authority are separate planes.
- The source corpus is read-only evidence. An attestation or content hash does not prove publisher identity, provider authenticity, or implementation completeness.
- The supplied 3.3.134 distribution does not bundle production provider receipts, an active external trust root, or a signed NSE calendar. Without all required external evidence, source admission/market qualification remains `BLOCKED`.
- Do not claim canonical selection, certification, final lock, trade authorization, or structural mutation from this package. Its release boundary is candidate evidence only; certification authority is `NONE`, canonical selection is `NONE`, final-lock permission is false, and structural mutation is false.

## Required analysis output

Report the selected working interpretation and all material alternatives; current Degree and recursive wave tree; completed/active monowave; source-bound evidence and rule states; primary and alternate target/invalidation levels; provisional next-monowave target and ETA; timeframe alignment; assumptions, holds and invalidation conditions; and the exact cutoff/source lineage. Label provisional targets as provisional. Never claim a price-accuracy guarantee or manufacture a numeric probability from qualitative evidence.
