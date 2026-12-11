# Stage 5.1 — Retrospective Temporal Distribution Shift Report

- **Audit Date:** `2026-12-11T00:48:34.374920+00:00`
- **Dataset Fingerprint:** `sha256:57c64b959e02bffb125407c2e5d9ea0143844b7ff4f45bedb2de0baf686b94f9` (`880,829` rows, feature set `v1`, preprocessing `stage5_prep_v1`)
- **Reference Cutoff:** `2024-06-30T23:59:59+00:00` | Pre-cutoff rows: `601,315` | Post-cutoff rows: `279,430`
- **Excluded Implausible Last Dates (>2026 / <2005 / inverted):** `84` (`inverted first>last: 0`)
- **Suitability:** Retrospective cohort screening only; does NOT predict future misconduct.

## Root Cause of Post-Cutoff Anomaly Rate Elevation
- Full-population `isolation_forest:v1.0.0` flags `1.8385%` pre-cutoff vs `5.4926%` post-cutoff (`statistical_baseline:v1.0.0`: `2.0661%` vs `5.0059%`).
- When evaluated on a pre-cutoff-fitted model, post-cutoff bidders exhibit cumulative multi-year award accumulation (`>=10` awards: `20.883%` post vs `4.465%` pre; single-award bidders: `31.498%` post vs `49.408%` pre).
- Thus, higher post-cutoff flagging stems from cumulative profile composition & portal activity growth rather than predictive out-of-time fraud emergence.
