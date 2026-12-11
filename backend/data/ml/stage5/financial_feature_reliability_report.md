# Stage 5.1 — Financial Feature Semantics & Robustness Report

- **Audit Date:** `2026-12-11T00:48:34.374920+00:00`
- **Dataset Fingerprint:** `sha256:57c64b959e02bffb125407c2e5d9ea0143844b7ff4f45bedb2de0baf686b94f9` (`880,829` rows, feature set `v1`, preprocessing `stage5_prep_v1`)
- **Features Audited:** `total_awarded_value`, `avg_contract_value`, `median_contract_value`
- **Unit Status:** **UNCERTAIN** — Stage 3 currency inspection shows null `contract_value_currency` across sampled AOC records; heterogeneous units (INR vs lakhs/rupee-one placeholders) cannot be ruled out.

## Distribution & Preprocessing Findings
- `total_awarded_value`: missing=`2,825` (`0.3207%`), negative=`0`, zero=`5,888`, `0 < v <= 100`=`7,915`, `> 1e12`=`20`, median=`2,169,610.50`, max=`340,000,136,016,636.56`.
- `log1p(clip(x, 0, None))` is mathematically valid across 100% of existing training rows (`negative_count == 0` across all 3 financial columns) and explicit negative-clamp warnings guard future inference inputs.
- **Stage 6 Restriction:** `49.1%` of `total_awarded_value == 0` rows and `15.254%` of `total_awarded_value == 1` rows are flagged by `isolation_forest:v1.0.0` (e.g., percentage/item-rate portals such as sampled `BHEL Hyderabad` records reporting `0.0`). Stage 6 must inspect `total_awarded_value == 0 / <= 100` before escalating scale-driven flags.
