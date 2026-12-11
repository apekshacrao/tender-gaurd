# TenderGuard Stage 5 — Bidder Intelligence ML Models

Stage 5 develops, evaluates, versions, and exposes reproducible unsupervised anomaly detection models over the bidder-level feature dataset produced in Stage 3 (`backend/data/features/tenders_aoc/v1/bidder_features.parquet`, 880,829 bidder rows).

> **Responsible Interpretation Notice:** Model scores measure statistical deviation from observed public procurement peers in `fireboy21/tenders_aoc`. A high `anomaly_score` or `is_anomaly = True` flag **is NOT proof or probability of fraud or collusion**. Stage 6 will combine these signals with graph indicators, entity resolution status, and rule checks.

---

## 1. Architecture & Directory Layout

```text
backend/
├── app/modules/bidder/ml/
│   ├── __init__.py
│   ├── feature_audit.py         # Phase 5.1–5.2 feature & leakage audit generator
│   ├── schemas.py               # Pydantic contracts (BidderAnomalyPrediction, ModelMetadata)
│   ├── preprocessing.py         # Log1p + median imputation + RobustScaler (stage5_prep_v1)
│   ├── statistical_detector.py  # Robust MAD Z-score + IQR + P99 statistical baseline
│   ├── isolation_forest.py      # Primary full-population Isolation Forest detector
│   ├── lof.py                   # Scalable Local Outlier Factor (novelty=True, kd_tree)
│   ├── evaluation.py            # Contamination sensitivity, stability, ablation, temporal, cross-model
│   ├── registry.py              # Immutable semantic versioning + SHA-256 artifact verification
│   ├── inference.py             # Stage 6 Python inference interface & batched Parquet scorer
│   ├── training.py              # End-to-end training, evaluation, registration & batch scoring CLI
│   ├── tests/
│   │   └── test_stage5_ml.py    # Fast synthetic unit & contract tests
│   └── README.md
├── models/bidder_intelligence/  # Excluded from Git (*.joblib); holds versioned artifacts + registry.json
└── data/ml/stage5/              # Excluded from Git; holds reports, run logs, & batch predictions
    ├── feature_audit_report.{md,json}
    ├── model_evaluation_report.{md,json}
    ├── predictions/
    └── runs/
```

---

## 2. Feature Policy & Preprocessing (`stage5_prep_v1`)

1. **Included Features (14)**:
   - Volume & Award Activity: `awards_received_count`, `observed_tenders_count`, `unique_organisations_count`, `unique_categories_count`
   - Financial Magnitude: `total_awarded_value`, `avg_contract_value`, `median_contract_value`
   - Concentration & Rotation: `max_org_award_count`, `top_org_award_share`, `max_consecutive_org_wins`, `org_rotation_partner_count`
   - Procurement Network Graph: `graph_degree`, `graph_weighted_degree`, `connected_component_size`
2. **Excluded Columns (13)**:
   - Identifiers (`bidder_entity_key`, `matched_cin`, `bidder_display_name`) — retained separately for prediction joinback and entity resolution provenance (`resolved`, `needs_review`, `unresolved`).
   - Temporal / Timestamp Fields (`first_award_date_iso`, `last_award_date_iso`).
   - High-Null / Near-Constant / Corrupted Artifacts: `historical_award_rate` (100% null), `recent_awards_count` (99.99% zeros caused by `9999-01-01` portal date outliers inflating Stage 3's reference date).
   - Exact Redundant Duplicates (`r = 1.0`): `source_record_count` (identical to `awards_received_count`), `graph_degree_centrality` (exact linear scaling of `graph_degree`), plus arbitrary cluster label `graph_community_id`.
   - Incomplete-Source Caveat Fields: `low_bid_count_awards`, `low_bid_count_share`, `single_bidder_awards` (derived solely from winning-AOC `number_of_bids_received` without losing-bidder identities/prices).
3. **Transformations**:
   - Coerce `inf` / `-inf` to `NaN`, impute missing values with training medians, apply `log1p(clip(x, 0, None))` on 12 heavy-tailed volume/financial/concentration/graph features (warning on any negative inputs), and scale all features using `RobustScaler`.

---

## 3. Models, Stage 5.1 Validation Status & Score Convention

All detectors implement a unified contract where **higher `anomaly_score` means more statistically unusual**, and `is_anomaly = (anomaly_score >= threshold)`:

| Model | Active Version | Stage 5.1 Status | Scope | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `isolation_forest` (Primary) | `v1.0.0` | **Validated for statistical anomaly screening** | All 880,829 bidders | Primary global multivariate outlier detector (`max_samples=2048`, `r > 0.99` seed stability) |
| `statistical_baseline` | `v1.0.0` | **Validated for statistical anomaly screening** | All 880,829 bidders | Robust MAD Z-score (`IQR/1.349` zero-MAD fallback) + IQR + P99 benchmark |
| `lof` | `v1.1.0` | **Experimental (Complementary Local Density)** | 50,000 deduplicated ref; 880,829 batched | Deduplicated reference (`v1.1.0`) eliminates zero-distance `1e10` scores; moderate seed stability (`r~0.66`) |
| `lof` (Legacy) | `v1.0.0` | **Restricted (Preserved Legacy Artifact)** | 50,000 non-deduplicated ref | Deprecated for screening: 295 `k_dist==0` reference points caused `1e10` explosions |

---

## 4. Exact PowerShell Commands

Run all commands from `C:\Users\Vishal S Naik\MyProjects\tender-gaurd\backend` with the existing virtual environment (`.\.venv\Scripts\python.exe`):

```powershell
# 1. Regenerate only the Stage 5 feature & leakage audit report
.\.venv\Scripts\python.exe -m app.modules.bidder.ml.feature_audit

# 2. Run the full Stage 5 pipeline (audit, train all 3 models on 880,829 rows, evaluate, register v1.0.0, batch score)
.\.venv\Scripts\python.exe -m app.modules.bidder.ml.training --version v1.0.0

# To re-run and overwrite an existing version tag explicitly:
.\.venv\Scripts\python.exe -m app.modules.bidder.ml.training --version v1.0.0 --overwrite

# 3. Run fast Stage 5 unit & contract tests (synthetic fixtures only)
.\.venv\Scripts\python.exe -m pytest app/modules/bidder/ml/tests -v

# 4. Run Stage 5.1 hardening audit & report generation
.\.venv\Scripts\python.exe -m app.modules.bidder.ml.stage5_1_validation --overwrite

# 5. Run full backend test suite
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 5. Stage 6 Inference Interface

```python
from app.modules.bidder.ml.inference import (
    list_available_models,
    get_model_metadata,
    predict_bidder,
    predict_batch,
)

prediction = predict_bidder(
    bidder_features={
        "awards_received_count": 25,
        "observed_tenders_count": 28,
        "unique_organisations_count": 2,
        "unique_categories_count": 1,
        "total_awarded_value": 150000000.0,
        "avg_contract_value": 6000000.0,
        "median_contract_value": 5500000.0,
        "max_org_award_count": 20,
        "top_org_award_share": 0.80,
        "max_consecutive_org_wins": 8,
        "org_rotation_partner_count": 4,
        "graph_degree": 18,
        "graph_weighted_degree": 32.0,
        "connected_component_size": 120,
    },
    model_name="isolation_forest",
    entity_resolution_status="resolved",
    bidder_id="U12345KA2015PTC100000",
)
```

- Returns a validated `BidderAnomalyPrediction` with `anomaly_score`, `is_anomaly`, `threshold`, `data_completeness`, top `feature_contributions`, `model_metadata`, and `limitation_note`.
- Artifact loading in `ModelRegistry` validates SHA-256 checksums on every load and caches verified models in memory.

---

## 6. Known Limitations

1. **No Verified Fraud / Collusion Labels**: All metrics are unsupervised (distributions, seed stability, feature ablation, contamination sensitivity, cross-model agreement, retrospective temporal drift). Models are NOT validated for fraud classification; do not cite fraud accuracy, precision, recall, F1, or ROC-AUC.
2. **Award-Only Source Bias**: `fireboy21/tenders_aoc` represents selected/winning AOC awards without full losing bidder lists or losing bid prices.
3. **Entity Resolution Coverage & Placeholders**: ~96.86% of bidder profiles carry normalized bidder-name strings (`unresolved`) rather than verified MCA CINs (`2.06%`), including ~166 generic/placeholder keys (`NIL`, `NA`, `TEST`, `.`, digits). Stage 6 must filter placeholder keys and weight `entity_resolution_status` explicitly.
4. **Monetary Unit Uncertainty & Zero-Value Portals**: Sampled AOC currency metadata is null; heterogeneous units (INR vs lakhs) and legitimate `0.0` / `1.0` percentage-rate portal entries (`49.1%` of `total_awarded_value == 0` profiles flagged) require Stage 6 contextual checks before escalation.
