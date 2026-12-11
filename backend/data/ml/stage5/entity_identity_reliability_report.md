# Stage 5.1 — Entity Resolution & Bidder Identity Reliability Report

- **Audit Date:** `2026-12-11T00:48:34.374920+00:00`
- **Dataset Fingerprint:** `sha256:57c64b959e02bffb125407c2e5d9ea0143844b7ff4f45bedb2de0baf686b94f9` (`880,829` rows, feature set `v1`, preprocessing `stage5_prep_v1`)
- **Models Covered:** `isolation_forest:v1.0.0`, `lof:v1.1.0`, `statistical_baseline:v1.0.0`
- **Suitability:** Validated for **source-record behavioral profile screening**; NOT verified legal-entity attribution for unresolved profiles.

## Coverage & Key Integrity
- Total bidder feature profiles: `880,829` (`unique_bidder_entity_key = 880,829`, missing/blank = `0`).
- Verified `resolved`: `18,120` (2.0572%) | IF flagged: `16.8267%`.
- Uncertain `needs_review`: `9,496` (1.0781%) | IF flagged: `9.4461%` (candidate CIN isolated, not verified).
- `unresolved` (name-normalized keys): `853,213` (96.8648%) | IF flagged: `2.6346%`.
- Cross-key observations: `2,298` CINs appear across both a resolved CIN key and a `needs_review` name key; `5` rows share an identical display name across different keys.
- Generic/placeholder source keys (`NIL`, `NA`, `TEST`, `.`, digits-only, `<3` chars): `166` profiles (`13` IF-flagged, `7.831%`). Stage 6 MUST filter/deprioritize placeholder text keys so unrelated aggregated portal awards are not treated as one anomalous bidder.
