# NEOWAVE 3.3.60 Chapter 5 + qualification increment

Built from the user-supplied, exact matching 3.3.59 runtime and skill-source archives. This release does not claim full Chapter 5 or Chapter 3 source parity.

## Changes
- Integrates `CH5-REMAINING-HOLDS-1.0` as a separate, candidate-only audit in the fullstack pipeline, after `CH5-CC-1.0` and before CH6. It preserves the structural input by deep copy and cannot select canonical structures, mutate Progress Labels, certify, or final-lock.
- Extends Chapter 5 0–2 audit evidence: each terminal alternative/revision is retained; a break inside the declared wave-2 zone reopens wave 2; only earlier exact touch events are labelled possible wave-a candidates. Existing `terminal_role_interpretation` enum remains backward compatible.
- Records analogous 2–4 line revisions and possible wave-a corrective extreme candidates. Same-bar event order remains unknown.
- Adds six-timeframe OHLC manifest preflight, explicit completed-bar attestation, per-timeframe opt-in age thresholds, and Windows-native startup qualifier.
- Regenerates five Pine v6 overlays with the exact 3.3.59 runtime renderer; includes static scope audit and per-script hashes.

## Validation limits
- Linux build/test host cannot execute the Windows-native PowerShell startup qualification.
- No TradingView Pine compiler is available; static generated-Pine scope audit is not a compile result.
- No current forecast was created. Forecast creation still requires fresh canonical 15M/1H/3H/1D/1W/1M inputs plus runtime completed-bar, temporal, source, structure, and certification/level gates.
- `BLOCKED` and `UNRESOLVED` are not reclassified as failures unless an actual validation failed.

## Governance
`structural_mutation_allowed=false`; `canonical_selection_allowed=false`; `certification_authority=NONE`; `final_lock_permitted=false` for this increment.
