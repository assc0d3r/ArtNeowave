# NEOWAVE SDE-1.1 independent reference benchmark protocol (V2)

## Purpose and authority

This benchmark measures SDE-1.1 pivot detection against reference pivots adjudicated independently of SDE. It is diagnostic only: it does not certify NEoWave interpretation, canonical structure, market-data source authority, forecasts, or trading decisions. `structural_mutation_allowed` is always false.

## Required reference coverage

A complete benchmark requires all 24 scopes: 15M, 1H, 3H, 1D, 1W, and 1M, each annotated independently at L1, L2, L3, and L4. Every scope must contain at least one reference pivot. Partial coverage remains blocked.

Each CSV row must provide `timeframe`, `degree_level`, timezone-aware exact `timestamp`, `pivot_type` (`HIGH` or `LOW`), `price`, unique `reference_id`, `reference_basis`, `source_locator`, `reviewer_id`, and timezone-aware `adjudicated_at`. For `SOURCE_RULE_DERIVED`, `source_rule_id` is additionally mandatory and must identify the external rule independently of SDE. Reference price must equal the source bar High for HIGH or Low for LOW within the manifest's declared absolute tolerance.

A source-rule-derived label is acceptable only when its governing source rule and locator are explicit and independent of SDE. The reference set may not be initialized, edited, filtered, or re-labelled using SDE predictions.

## Reviewer blinding and adjudication

Reviewers must not see SDE pivots, SDE confidence, degree proposals, or SDE-derived charts before annotation is frozen. Document the independent procedure, reviewer identities, adjudication date, disagreement resolution, degree assignment, and source locators in the manifest. Placeholder protocol or approval text is rejected. If reviewers saw SDE outputs, do not attest independence or submit that set as independent.

## Dataset binding and integrity

The manifest must bind to the exact six-frame OHLC dataset using `source_frame_sha256_by_timeframe` and the aggregate `source_dataset_sha256`. The canonical frame digest covers UTC CandleEnd plus Open, High, Low, Close in chronological order. Any frame edit, bar exclusion, timestamp change, or OHLC correction invalidates the binding.

The canonical annotation digest is produced by `reference_annotation_sha256()` in `neowave_sde_reference_benchmark.py`. The draft-manifest helper never approves a reference set. Approval, independence, and reviewer-blinding attestations require authorized human action.

## Scoring

The scorer performs same-degree, same-pivot-type, one-to-one, order-preserving matching within the declared bar tolerance. It maximizes matched boundaries, then minimizes total timing distance. It reports precision, recall, F1, timing error, unmatched predictions/references, and matched-pivot price error by each timeframe × degree scope and in aggregate.

A missing scope, unbound timestamp, non-extreme price, invalid provenance, incomplete manifest, or hash mismatch blocks the entire benchmark. Missing reference rows are never converted to zero scores. Successful scoring remains `INDEPENDENT_REFERENCE_BENCHMARK_ONLY_NOT_CERTIFICATION`.
