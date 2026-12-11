# TenderGuard Stage 6 — Bidder Intelligence & Risk Detection Engine

Stage 6 builds an explainable, identity-aware, evidence-grounded analytical layer on top of Stage 3 procurement feature datasets (`backend/data/features/tenders_aoc/v1/`) and Stage 5 / 5.1 validated anomaly models (`backend/models/bidder_intelligence/`).

> **Engineering Principle:** Outputs prioritize human investigative review. Anomaly scores, behavioural observations, network links, and heuristic review priorities **are NOT fraud probabilities or proof of collusion**.

---

## 1. Architecture & Module Responsibilities

```text
backend/app/modules/bidder/intelligence/
├── __init__.py
├── schemas.py                # Pydantic contracts (Eligibility, Signals, Evidence, Priority, API responses)
├── eligibility.py            # Key validation, placeholder screening, entity-resolution boundaries
├── signal_service.py         # Checksum-verified ML signal loader/scorer (blocks LOF v1.0.0)
├── behavior_analyzer.py      # Empirical Stage 3 quantile behavioural indicators & financial guards
├── relationship_analyzer.py  # Bounded relationship-edge & graph-feature analysis (no global Graph rebuild)
├── evidence_aggregator.py    # Traceable category-separated EvidenceItem builder with provenance
├── explainability.py         # Analyst narrative, non-causal sensitivity note, & verification next steps
├── priority_assessor.py      # Transparent 0-100 review-priority heuristic with explicit caps & disclaimers
├── service.py                # Unified orchestration + fast O(1) overview metadata aggregator
├── dependencies.py           # FastAPI DI wiring (reusing AnalyticalDataPaths & ModelRegistry)
├── router.py                 # FastAPI endpoints under /bidders/{bidder_id}/intelligence & /intelligence/overview
├── tests/
│   └── test_stage6_intelligence.py
└── README.md
```

---

## 2. Data Flow & Model Restrictions

1. **Identity & Feature Retrieval:** `AnalyticalBidderRepository.get_bidder_feature_row()` queries `bidder_features.parquet` via projected PyArrow column pushdown (without loading all 880,829 rows into memory).
2. **Eligibility Screening (`eligibility.py`):**
   - Classifies profiles into `eligible`, `eligible_with_restrictions`, `limited_data`, `excluded_placeholder`, or `insufficient_evidence`.
   - Placeholder tokens (`NIL`, `NA`, `N/A`, `TEST`, `.`, `--`, numeric-only, `<3` chars) remain in raw storage but receive `excluded_placeholder`.
   - Legal attribution is restricted exclusively to `resolved` profiles (`bidder_entity_key == matched_cin`). Unverified `needs_review` candidate CINs remain isolated.
### Model Mathematical Semantics (Verified in Stage 6.1)
- **Isolation Forest (`v1.0.0`):** Scikit-learn `decision_function(X) = score_samples(X) - offset_` (`offset_ = -0.55672936`). Stage 5 transforms `anomaly_score = -score_samples(X)` and `threshold = -offset_` (`0.55672936`), so `anomaly_score >= threshold` is mathematically identical to `decision_function(X) <= 0` (`predict(X) == -1`). Live and stored flags match native sklearn 100% (`8`-decimal JSON rounding preserves near-threshold visibility).
- **Statistical Baseline (`v1.0.0`):** Composite robust Z-score `0.5 * max(z_i) + 0.5 * mean(top_3(z_i))` using `0.6745 * |x - median| / scale` (`MAD` with `IQR / 1.349` zero-MAD fallback, constant features zeroed via `active_mask_`), threshold at Train P97 (`6.537152`).
- **LOF (`v1.1.0` Experimental):** Fitted on 50,000 deduplicated unique transformed vectors; outputs `-score_samples(X)`. Strictly capped in priority weighting and never permitted to trigger `elevated` or `high` priority alone.

### Permitted Stage 5 / 5.1 ML Models (`signal_service.py`)

| Model | Version | Role | Stage 6 Authority |
| :--- | :--- | :--- | :--- |
| `isolation_forest` | `v1.0.0` | Primary ML Signal | Global multivariate anomaly signal (max `35.0` pts inside Family 1) |
| `statistical_baseline` | `v1.0.0` | Supporting Benchmark | Corroboration benchmark (`+7.0` cap when IF flagged; `18.0` standalone) |
| `lof` | `v1.1.0` | Experimental Secondary | Deduplicated-reference LOF supplementary check (`+3.0` pts strict cap) |
| `lof` | `v1.0.0` | **FORBIDDEN** | Blocked via `ForbiddenModelVersionError` due to zero-distance `1e10` explosions |

---

## 3. Behavioural & Relationship Indicators

- **Empirical Stage 3 Benchmarks (880,829 bidders):** `awards_received_count` (`p90=9`, `p99=58`), `max_org_award_count` (`p90=6`, `p99=34`), `max_consecutive_org_wins` (`p95=4`, `p99=7`), `graph_degree` (`p95=27`, `p99=50`), `org_rotation_partner_count` (`p95=19`).
- **Concentration Guard:** `top_org_award_share` (`p90=1.00`) is flagged **only** when paired with `awards_received_count >= 9` and `max_org_award_count >= 6`, preventing false concentration alerts on 1–2 award vendors.
- **Relationship Bounds (`relationship_analyzer.py`):** Queries `relationship_edges.parquet` per bidder via `AnalyticalBidderRepository.list_bidder_relationships()`. Never reconstructs the full 962,196-node graph in memory, never infers shared directors/ownership from addresses or shared organisations, and explicitly notes that `connected_component_size = 905,675` is the normal baseline giant component.

---

## 4. Evidence & Explainability

`evidence_aggregator.py` generates deterministic, deduplicated `EvidenceItem` records separated strictly by category:
- `observed_fact` (verified CIN identity)
- `statistical_anomaly` (ML model deviations + version/cutoff provenance)
- `behavioural_indicator` / `relationship_indicator` (observed AOC & graph structure)
- `identity_uncertainty` / `data_quality_issue` / `missing_evidence` (unresolved identity, placeholder tokens, absent losing bidders, uncertain currency units)

Perturbation attributions (`explainability.py`) are strictly described as **"Feature sensitivity observations in the transformed model input space (non-causal)"**.

---

## 5. Investigation-Priority Heuristic (`priority_assessor.py` — Stage 6.1 Calibrated)

Priority tiers (`low`, `moderate`, `elevated`, `high`, `insufficient_data`) use three **non-overlapping Evidence Families** summing to `100.0` max (explicitly calibrated to prevent double-counting correlated models and shared graph features):

- **Family 1 — ML Statistical Anomalies (`max 45.0` pts):**
  - `isolation_forest:v1.0.0` (`0–35.0` pts)
  - `statistical_baseline:v1.0.0`: correlation-dampened (`+0–7.0` pts when IF already flagged due to `r = 0.8488` rank correlation; up to `18.0` pts standalone if IF is normal/unavailable)
  - `lof:v1.1.0` experimental (`0–3.0` pts strict cap)
- **Family 2 — Direct Observed Procurement Behaviour (`max 30.0` pts):**
  - Deduplicated non-graph, non-financial indicators (`AWARD_ACTIVITY_VOLUME`, `ORGANISATION_CONCENTRATION`, `CONSECUTIVE_ORG_WIN_STREAK`) using diminishing weights (`1.0`, `0.75`, `0.50`). `NETWORK_ACTIVITY_DEGREE` is excluded here to prevent cross-family double counting with Relationships.
- **Family 3 — Relationship & Network Evidence (`max 25.0` pts):**
  - Direct external `relationship_edges.parquet` sub-family (`max 18.0` pts: `shared_registered_address`, `similar_legal_name`, `shared_awarding_organisation`) + derived `bidder_features` graph metrics strictly sub-capped at `7.0` pts.

*(Old vs. New Behavior: Original Stage 6 used flat `40 + 20 + 22 + 13 + 5` weights that could double-count correlated IF/Statistical signals and derived graph degree across Behaviour & Relationships; Stage 6.1 eliminates cross-family overlap and requires multi-family corroboration for `high` priority.)*

**Mandatory Safeguards:**
- `excluded_placeholder` and `insufficient_evidence` profiles receive score `0.0` and `insufficient_data`.
- Experimental LOF-only flags stay `low` (`<= 15.0`).
- Uncorroborated `total_awarded_value <= 100` scale flags are damped (`<= 24.0`).
- `high` priority (`>= 65.0`) strictly requires Primary Isolation Forest anomaly detection **and** at least two distinct evidence families with independent non-ML corroboration (Family 2 direct behaviour or Family 3 external edges).

---

## 6. FastAPI Endpoints

Mounted cleanly under `/api/v1` while preserving all Stage 4 bidder routes:
- `GET /api/v1/bidders/{bidder_id}/intelligence` — Full intelligence dossier
- `GET /api/v1/bidders/{bidder_id}/intelligence/evidence` — Paginated/filterable traceable evidence items
- `GET /api/v1/bidders/{bidder_id}/intelligence/behavior` — Empirical behavioural indicators & caveats
- `GET /api/v1/bidders/{bidder_id}/intelligence/relationships` — Supported network & relationship observations
- `GET /api/v1/bidders/{bidder_id}/intelligence/priority` — Transparent human review-priority breakdown
- `GET /api/v1/intelligence/overview` — O(1) aggregate dataset, identity, and model readiness overview

**Error Mapping:** `400` invalid bidder ID, `404` unknown bidder, `422` invalid query filters, `503` missing/corrupt Parquet source dataset.

---

## 7. Known Data Limitations

1. **Award-Only Source (`tenders_aoc`):** Lacks losing-bidder identities, losing bid prices, bid-price spreads, and true `historical_award_rate` denominators.
2. **Missing Director Data:** `registered_companies.csv` does not include company directors; shared-director detection is not possible or claimed.
3. **High Unresolved Coverage:** `96.86%` (`853,213`) of profiles carry normalized bidder strings rather than verified MCA CINs; `2.06%` (`18,120`) are resolved.
4. **Unverified Monetary Units:** `contract_value_currency` is 100% null in sampled records; zero/`1.0` portal conventions exist and monetary amounts are never assumed currency-comparable across portals.

---

## 8. Performance & SQLite Lookup Index (`feature_index.py`)

- **Bidder Point-Lookup Index:** `BidderFeatureIndex` (`data/ml/stage6/bidder_feature_index.sqlite`, `stage6_idx_v1`) maps `key_upper` and `resolved_cin` to JSON feature rows verified against source `(file_size, mtime_ns, sha256)`. If absent, stale, or corrupted, queries fall back automatically to direct `ParquetDatasetReader` projection.
- **Short-Circuit Award Sampling:** `sample_bidder_award_ids` uses `ParquetDatasetReader.find_matches(limit=5)` instead of sorting/counting all 4.54M award rows.
- **Measured Warm Latencies (`880,829`-row live dataset, `n=7` repeated requests):**
  - `GET /api/v1/intelligence/overview`: **`7.62 ms`** median
  - `GET /api/v1/bidders/{bidder_id}/intelligence/behavior`: **`5.30 ms`** median
  - `GET /api/v1/bidders/{bidder_id}/intelligence/relationships`: **`124.41 ms`** median
  - `GET /api/v1/bidders/{bidder_id}/intelligence/priority`: **`251.26 ms`** median
  - `GET /api/v1/bidders/{bidder_id}/intelligence`: **`434.02 ms`** median (`748.04 ms` cold; down from `~6,000 ms` with full award scan)

```powershell
# Optional: Build or refresh the fingerprint-verified Stage 6 SQLite bidder lookup index
.\.venv\Scripts\python.exe -m app.modules.bidder.intelligence.feature_index

# Run Stage 6 & Stage 6.1 unit & API integration tests
.\.venv\Scripts\python.exe -m pytest app/modules/bidder/intelligence/tests -v

# Run full backend regression suite
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 9. Example API Response (`GET /api/v1/bidders/{bidder_id}/intelligence`)

```json
{
  "success": true,
  "message": "Bidder intelligence retrieved",
  "data": {
    "bidder_id": "U99999KA2020PTC999999",
    "entity_resolution_status": "resolved",
    "eligibility": {
      "eligibility_status": "eligible",
      "is_verified_cin_entity": true,
      "data_completeness": 1.0
    },
    "priority_assessment": {
      "investigation_priority": "high",
      "priority_heuristic_score": 87.5,
      "disclaimer": "Investigation priority is a transparent review-triage heuristic for analyst attention ONLY; it is NOT a fraud probability, collusion score, or finding of wrongdoing."
    }
  }
}
```
