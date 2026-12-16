# NEOWAVE Source Corpus — Master Bible V2

Primary source: Glenn Neely, _Mastering Elliott Wave_, Version 2.0 (1990 revised edition).

- Source file: `mastering-elliott-wave-present-glenn-neely-pdf-free.pdf`
- SHA-256: `2324521ae6938a2a90489c44b03f1a33ad40f0c0bd1041d8fe1787437c5c4585`
- 513 pages; A4; PDF 1.4; unencrypted; text-extractable.
- Previous 169-page scan hash `fbeefbe6070b32bcd896486b583f5a4aa890be12e7cb9b72bbe8c7f449f96eb4` is superseded provenance.

### Archive quality boundary
Text/rule auditability is HIGH and the file is searchable/self-contained. It is **not** verified as a publisher-original archival master and is **not** uniformly high-resolution for embedded figures; many raster figure assets are 96/150 dpi.

### Governance and registry counting

This corpus is read-only source evidence. It grants no structural mutation or certification authority. The global `verification_registry.json` status counts are recomputed from its `items` and reconciled to `CORPUS_MANIFEST.json`. `OCR_DERIVED_FROM_SCAN` is a recognized registry status even when its current global count is zero.

Do not conflate two different rule counts:

- `MASTER_BIBLE_SOURCE_V2.json` records **43/43 core Master Bible rule attestations** (the base/core subset).
- The global verification registry contains **104 rule-attestation records**: the 43 core records plus **61 Chapter 9 atomic rule records**.

The global registry also tracks 14 page-source attestation records, two page-reference issue records, and 11 Chapter 2 figure-scoped visual attestations. Its present reconciliation is 131 records: 129 verified, one unresolved reference and one retained conflict. These figures describe the current registry snapshot; tests derive global status totals from the individual records rather than pinning stale status-count literals.

Source attestation and implementation status are separate dimensions. `VERIFIED_FIGURE_IMAGE_READ` establishes the named figure's caption and corresponding visual presence only; it does not attest full diagram semantics or implementation completion. The Chapter 2 figures remain scope-limited in this way. The corpus as a whole remains not uniformly human-verified.

### Chapter map

| Ch. | Title | Physical PDF body pages | Printed chapter body pages | Runtime status / opening pages |
|---:|---|---:|---:|---|
| 1 | Introduction | 13–36 | 1-1..1-24 | FOUNDATION / CORPUS; opening/index 11–12 |
| 2 | General Concepts | 38–61 | 2-1..2-24 | GOVERNED CH2 INGRESS + NATIVE ONE-PRICE SDE + SEPARATE RAW-OHLC RANGE CHANNEL; PARTIAL IMPLEMENTATION / NO PROVIDER AUTH; contents/index 37 |
| 3 | Preliminary Analysis | 62–169 | 3-1..3-108 | ENGINE + CORPUS; source-parity status recorded separately |
| 4 | Intermediary Observations | 172–183 | 4-1..4-12 | ENGINE + CORPUS; opening/index 170–171 |
| 5 | Central Considerations | 184–250 | 5-1..5-67 | ENGINE + CORPUS |
| 6 | Post-Constructive Rules of Logic | 253–259 | 6-1..6-7 | ENGINE + CORPUS; opening/index 251–252 |
| 7 | Conclusions | 261–286 | 7-1..7-26 | ENGINE + CORPUS; opening/index 260 |
| 8 | Construction of Complex Polywaves, Multiwaves, etc. | 287–334 | Unresolved as a complete range; explicit internal references only | ENGINE + CORPUS; 48-page physical inventory; 8-27 figure citation conflict retained |
| 9 | Basic Neely Extensions | 335–352 | 9-1..9-18 | ENGINE + CORPUS |
| 10 | Advanced Logic Rules | 353–371 | 10-1..10-19 | ENGINE + CORPUS |
| 11 | Advanced Progress Label Application | 372–422 | 11-1..11-51 | ENGINE + CORPUS |
| 12 | Advanced Neely Extensions | 423–498 | 12-1..12-76 | ENGINE + CORPUS |

### Chapter 2 source and implementation record

Chapter 2 body pages are physical PDF 38–61 (2-1..2-24); physical page 37 is the contents/index page and is excluded from the body range. The figure crosswalk lists all 11 identifiers, including 2-4a and 2-4b. Caption and illustration pages are separate where the illustration follows the caption. Seven rendered source-page assets are hash-bound in the page and figure inventories.

The Chapter 2 implementation-status object records governed analytical-price-series ingress, native one-price SDE handoff and a separate original-OHLC range channel. Explicit instrument provenance is required. Those implementation facts do not expand the three Chapter 2 core rule attestations, authenticate any provider/calendar, or establish full Chapter 2 semantic/implementation parity. See `ch02_general_concepts.json`, the 3.3.124 inventories, `CH2_SOURCE_TO_TEST_MATRIX.csv` and the implementation report.

### Page coordinate contract

Chapter-relative body pages, one-based physical PDF pages and visible six-digit document footer folios are distinct fields. Opening/contents pages are explicitly excluded where verified. Whole-document searches are not assigned an invented single-page locator. Historical page maps remain historical artifacts; the cumulative registry is `verification_registry.json`.

Verification states are scoped: `VERIFIED_IMAGE_READ` is a full-page image read; `VERIFIED_FIGURE_IMAGE_READ` is limited to the named figure; `VERIFIED_PDF_CITED` is a cited PDF text-layer locator; `VERIFIED_SECTION_SPAN` and `VERIFIED_SECTION_PAGE` express their corresponding section-level scopes; OCR-derived, unresolved and conflict states remain distinct. Source-review states do not imply implementation completion.

### Historical upgrade notes

- Chapter 3/4/5/6/7/8/9/10/11/12 corpus and engine work remains versioned in its individual reports and matrices.
- `verification_registry_page_map_3_3_99.csv` is a historical crosswalk and is not the current full global registry.
- `ch08_source_page_inventory_3_3_99.csv` retains the Chapter 8 physical-page evidence and explicitly scoped visual review.

## Chapter 1 source traceability (3.3.130)

Chapter 1 now has a 45-entry section/page crosswalk (`ch01_section_inventory_1_1.json`) and a separate doctrine decomposition (`ch01_doctrine_atomic_records_1_0.json`). The three legacy doctrine IDs remain aggregate parents; 23 atomic child claims have individual PDF text locators in `verification_registry.json`. These introductory claims are not formal numbered rules. The 45 heading/span and 22 claim records attest only their stated source scope. All Chapter 1 implementation states remain `NOT_ASSESSED`; the 104 formal rule attestations and 14 page-source attestations remain unchanged.

## Chapter 1 non-certifying doctrine audit receipt

- `ch01_doctrine_audit_receipt_1_0.json` records the 24-page text-digest reproduction, the 45 section records, the three aggregate parents and 23 atomic doctrine claims.
- It is traceability-only. Chapter 1 implementation remains `NOT_ASSESSED`; formal numbered-rule and page-source attestations remain zero; no certification or final-lock authority is granted.
