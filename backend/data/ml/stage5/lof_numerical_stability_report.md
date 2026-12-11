# Stage 5.1 — LOF Numerical Stability Investigation & Hardening Report

- **Audit Date:** `2026-12-11T00:48:34.374920+00:00`
- **Dataset Fingerprint:** `sha256:57c64b959e02bffb125407c2e5d9ea0143844b7ff4f45bedb2de0baf686b94f9` (`880,829` rows, feature set `v1`, preprocessing `stage5_prep_v1`)
- **Models Audited:** `lof:v1.0.0` (preserved) and `lof:v1.1.0` (hardened deduplicated reference)
- **Stage 6 Status:** **Experimental / Complementary Local-Density Detector** (`v1.0.0` restricted)

## Root Cause & Duplicate Vector Statistics
- Out of `880,829` transformed feature rows, `824,276` are unique and `56,553` are exact duplicates (largest identical cluster: `1,658` bidders, e.g., single-award commodity profiles).
- In `lof:v1.0.0`, sampling `50,000` reference rows without deduplication left `295` reference rows with `k_distance(k=35) == 0.0` (`1727` zero-1NN pairs). In scikit-learn LOF, those clusters get `lrd = 1 / max(0, 1e-10) = 1e10`, causing **`2,702`** scored records (even unique neighbors adjacent to duplicate clusters) to explode up to `10000000001.0`.

## Before (`v1.0.0`) vs After (`v1.1.0` Deduplicated Reference)
| Metric | `lof:v1.0.0` (Unmodified Ref) | `lof:v1.1.0` (Deduplicated Ref) |
| :--- | ---: | ---: |
| Ref `k_dist == 0` rows | 295 | **0** |
| Finite score count | 880,829 / 880,829 | 880,829 / 880,829 |
| Scores `>= 1e6` | 2,702 | **0** |
| Median / P95 / P99 | 1.027685 / 1.444146 / 3.790195 | 1.024915 / 1.347288 / 2.196099 |
| P99.9 / Max | 669689357.607924 / 10000000001.0 | **12.466021 / 254.880575** |
| Flagged (`pct`) | 27,655 (3.1397%) | 26,953 (3.06%) |

## Remaining Limitations & Suitability
- Across 50,000-row deduplicated reference draws (seed `42` vs `101`), `lof:v1.1.0` achieves Spearman `r = 0.6222` and Jaccard `= 0.5558`, vs `r > 0.99` for Isolation Forest. Retain `lof:v1.1.0` strictly as an **experimental complementary detector** rather than equal-weight primary gating.
