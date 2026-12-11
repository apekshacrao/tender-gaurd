# Stage 5.1 — Closure Audit Report

- **Audit Date:** `2026-12-11T00:48:34.374920+00:00`
- **Dataset Fingerprint:** `sha256:57c64b959e02bffb125407c2e5d9ea0143844b7ff4f45bedb2de0baf686b94f9` (`880,829` rows, feature set `v1`, preprocessing `stage5_prep_v1`)
- **Traced Peak Load+Prep Memory:** `561.51 MB` (matrix float64: `94.08 MB`)
- **Stage 6 Readiness Decision:** **`READY WITH RESTRICTIONS`**

## Verified Artifacts & Checksums
- `isolation_forest` (`v1.0.0`): `validated_for_statistical_anomaly_screening` — model SHA-256 `be790216dd023ef24f4f1d757bbc175dd6eb769d33f399a9765991d3c3e59785`
- `lof_v100_preserved` (`v1.0.0`): `restricted_zero_distance_instability` — model SHA-256 `3f57b5d95e5b03be5272ff865a3dbe4d14250b721c9932bd65b52fada806e4fb`
- `lof` (`v1.1.0`): `experimental_complementary_local_density` — model SHA-256 `2b41c82eb2d916048a5f4481fc012c1c1e3c582dd36edb38c3a7abc180af9e74`
- `statistical_baseline` (`v1.0.0`): `validated_for_statistical_anomaly_screening` — model SHA-256 `52620359c44aab6a29386544f17b963f243ace9930b6a82371828648b97c8acd`

## Linked Stage 5.1 Reports
- `lof_numerical_stability_report.md`
- `entity_identity_reliability_report.md`
- `temporal_drift_report.md`
- `financial_feature_reliability_report.md`
- `model_reliability_summary.md`
