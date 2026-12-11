# TenderGuard Stage 5 — Unsupervised Model Evaluation Report

Generated: `2026-12-11T00:35:05.950823+00:00`
Full Scoring Population: **880,829** | Sensitivity/Ablation Sample: **100,000**

## 1. Score Distributions (Higher = More Unusual)
| Model | Count | Min | Median | Mean | P95 | P99 | Max | Flagged | Flagged % |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `isolation_forest` | 880,829 | 0.328404 | 0.368077 | 0.393746 | 0.528753 | 0.614148 | 0.812646 | 26,425 | 3.00% |
| `lof` | 880,829 | 0.941657 | 1.027685 | 3547144.064374 | 1.444146 | 3.790195 | 10000000001.0 | 27,655 | 3.14% |
| `statistical_baseline` | 880,829 | 0.0 | 1.356746 | 2.085062 | 5.580882 | 8.428354 | 15.000168 | 26,425 | 3.00% |

## 2. Cross-Model Comparison (Full Population)
- Consensus flagged by all 3 models: **654** | Flagged by any model: **61,650**
- `isolation_forest` vs `lof`: Spearman `r = 0.3432`, Flagged Jaccard = `0.0274`
- `isolation_forest` vs `statistical_baseline`: Spearman `r = 0.8488`, Flagged Jaccard = `0.422`
- `lof` vs `statistical_baseline`: Spearman `r = 0.2535`, Flagged Jaccard = `0.0461`

## 3. Isolation Forest Seed Stability
- Seed `42` vs `101`: Spearman `r = 0.9956`, Flagged Jaccard = `0.7953`
- Seed `42` vs `202`: Spearman `r = 0.992`, Flagged Jaccard = `0.8315`

## 4. Feature Group Ablation
- `without_financial_scale` (remaining=11): Spearman `r = 0.9006`, Flagged Jaccard = `0.4888`
- `without_award_concentration` (remaining=11): Spearman `r = 0.9817`, Flagged Jaccard = `0.7432`
- `without_participation_volume` (remaining=10): Spearman `r = 0.9812`, Flagged Jaccard = `0.638`
- `without_graph_structure` (remaining=10): Spearman `r = 0.8373`, Flagged Jaccard = `0.6326`

## 5. Synthetic Directional Checks (Software Mechanics Only)
- Checks: `{'iforest_multi_outlier_higher_than_median': True, 'lof_multi_outlier_higher_than_median': True, 'stat_multi_outlier_higher_than_median': True}`

## 6. Temporal Validation
- Cutoff `2024-06-30T23:59:59+00:00` (excluded implausible dates: 84): train=100,000 (flagged=3.00%), val=100,000 (flagged=12.73%)

## 7. Limitations
- No verified fraud or collusion ground-truth labels exist in fireboy21/tenders_aoc; accuracy, precision, recall, F1, and ROC-AUC for real collusion are intentionally omitted.
- LOF was fitted in novelty=True mode on a stratified 50,000-bidder reference sample and scored over all records in batches to remain memory-bounded.
- Temporal splits exclude implausible portal timestamps outside 2005–2026 (e.g., 0002 / 9999).
