# Stage 5.1 — Model Reliability Summary & Stage 6 Readiness

- **Audit Date:** `2026-12-11T00:48:34.374920+00:00`
- **Dataset Fingerprint:** `sha256:57c64b959e02bffb125407c2e5d9ea0143844b7ff4f45bedb2de0baf686b94f9` (`880,829` rows, feature set `v1`, preprocessing `stage5_prep_v1`)
- **Decision:** **`READY WITH RESTRICTIONS`**

| Model | Version | Status | Training Scope | Flagged (3% ref) | Suitability |
| :--- | :--- | :--- | :--- | ---: | :--- |
| `isolation_forest` | `v1.0.0` | **Validated for statistical anomaly screening** | 880,829 | 26,425 (exact: 26,425) | Primary multivariate outlier ranker |
| `statistical_baseline` | `v1.0.0` | **Validated for statistical anomaly screening** | 880,829 | 26,425 | Transparent MAD/IQR benchmark |
| `lof` | `v1.1.0` | **Experimental / Complementary** | 50,000 deduplicated | 26,953 | Local-density signal only; lower seed stability (`r=0.6222`) |
| `lof` | `v1.0.0` | **Restricted (Preserved Legacy)** | 50,000 raw sample | 27,655 | Unusable continuous scores (`max ~ 1e10` from zero-distance ties) |

## Cross-Model Agreement (`v1.0.0` IF/Stat + `v1.1.0` LOF)
- Consensus flagged by all 3: `964` | Union flagged by any: `61,040`.
- Feature attribution (`explain_row_perturbation`) is deterministic (`True`) and strictly documented as non-causal coordinate sensitivity on preprocessed features (`total/avg/median` share effect due to `r=0.972` correlation).
