# TenderGuard Stage 5 — Feature Audit & Semantics Report

Generated: `2026-12-11T00:32:55.004039+00:00`
Dataset: `bidder_features.parquet` | Rows: **880,829** | Columns: **27**

## 1. Entity Resolution Coverage Policy
- Coverage breakdown: `{'unresolved': 853213, 'resolved': 18120, 'needs_review': 9496}`
- **Policy**: All `bidder_entity_key` records are scored to avoid silently dropping ~95% of public procurement entities, while `matched_cin`, `bidder_entity_key`, and `bidder_display_name` are **strictly excluded** from model features.
- `needs_review` candidate CINs are **never** treated as verified identity information; `entity_resolution_status` (`resolved` / `needs_review` / `unresolved`) is preserved verbatim alongside every model output.

## 2. Special Audit: `low_bid_count_share` & Competition Proxies
- **Source**: `aoc_details.number_of_bids_received` across **winning AOC contracts only**.
- **Limitation**: `fireboy21/tenders_aoc` does not contain losing bidder identities or losing bid amounts. Thus `low_bid_count_share`, `low_bid_count_awards`, and `single_bidder_awards` cannot verify competitive bid spreads or underbidding and are **EXCLUDED** from the primary Stage 5 model matrix (evaluated separately in feature ablation only).
- **Recommended future definition**: When full tender bid opening sheets become available, compute actual bidder-count per tender, 2nd-lowest-to-winning bid spread %, and losing-to-estimated ratios.

## 3. Feature Statistics & Inclusion Decisions
| Feature | Dtype | Role | Missing % | Unique | Min | Median | Mean | Max | Std | Skew | Decision | Reason |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| `bidder_entity_key` | `str` | identifier | 0.00% | 880,829 | None | None | None | None | None | None | **EXCLUDE** | Entity identifier — excluded to prevent identifier memorization/leakage. |
| `matched_cin` | `str` | identifier | 96.86% | 24,616 | None | None | None | None | None | None | **EXCLUDE** | MCA registration identifier — excluded to prevent identity leakage; candidate-only on needs_review rows. |
| `bidder_display_name` | `str` | identifier | 0.00% | 880,824 | None | None | None | None | None | None | **EXCLUDE** | Free-text entity name identifier — excluded from numeric model matrix. |
| `awards_received_count` | `int64` | numeric | 0.00% | 655 | 1.0 | 2.0 | 5.154128 | 6269.0 | 23.166008 | 63.41 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `observed_tenders_count` | `int64` | numeric | 0.00% | 460 | 1.0 | 1.0 | 3.48085 | 2617.0 | 13.049841 | 39.002 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `historical_award_rate` | `object` | all_null | 100.00% | 0 | None | None | None | None | None | None | **EXCLUDE** | 100% null because losing-bidder denominators do not exist in tenders_aoc. |
| `unique_organisations_count` | `int64` | numeric | 0.00% | 160 | 0.0 | 1.0 | 1.544203 | 332.0 | 2.798056 | 29.657 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `unique_categories_count` | `int64` | numeric | 0.00% | 28 | 0.0 | 1.0 | 1.088392 | 31.0 | 0.50723 | 10.683 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `total_awarded_value` | `float64` | numeric | 0.32% | 761,356 | 0.0 | 2169610.5 | 1466802346.797342 | 340000136016636.56 | 548134867450.484 | 492.115 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `avg_contract_value` | `float64` | numeric | 0.32% | 757,081 | 0.0 | 1016150.7 | 198524228.107123 | 93772749138276.67 | 103096994734.54822 | 865.116 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `median_contract_value` | `float64` | numeric | 0.32% | 713,965 | 0.0 | 949074.425 | 197784959.632334 | 140659123101986.0 | 150216589622.21664 | 935.122 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `recent_awards_count` | `int64` | numeric | 0.00% | 6 | 0.0 | 0.0 | 0.000116 | 5.0 | 0.01484 | 170.879 | **EXCLUDE** | 99.99% zeros (mean=0.000116) distorted by outlier portal date 9999-01-01 shifting the 365-day cutoff. |
| `source_record_count` | `int64` | numeric | 0.00% | 655 | 1.0 | 2.0 | 5.154128 | 6269.0 | 23.166008 | 63.41 | **EXCLUDE** | Exact 1:1 duplicate of awards_received_count (r = 1.0000); excluded to avoid double-weighting volume. |
| `first_award_date_iso` | `str` | temporal_metadata | 0.00% | 29,984 | None | None | None | None | None | None | **EXCLUDE** | Temporal metadata string — retained for temporal validation splits, excluded from feature vector. |
| `last_award_date_iso` | `str` | temporal_metadata | 0.00% | 27,761 | None | None | None | None | None | None | **EXCLUDE** | Temporal metadata string — retained for temporal validation splits, excluded from feature vector. |
| `max_org_award_count` | `int64` | numeric | 0.00% | 446 | 0.0 | 2.0 | 3.639939 | 3835.0 | 15.767812 | 90.513 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `top_org_award_share` | `float64` | numeric | 0.02% | 3,982 | 0.0312 | 1.0 | 0.924879 | 1.0 | 0.18184 | -2.374 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `max_consecutive_org_wins` | `int64` | numeric | 0.00% | 96 | 0.0 | 1.0 | 1.704456 | 449.0 | 1.854527 | 43.538 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `low_bid_count_awards` | `int64` | numeric | 0.00% | 428 | 0.0 | 0.0 | 1.692495 | 5166.0 | 15.988533 | 126.026 | **EXCLUDE** | Derived from portal-reported AOC bid count on winning awards only; lacks individual losing-bid prices. |
| `low_bid_count_share` | `float64` | numeric | 0.20% | 3,907 | 0.0 | 0.0 | 0.256598 | 1.0 | 0.409435 | 1.119 | **EXCLUDE** | Derived solely from AOC-reported Number of bids received <= 2 on winning records; does NOT measure true competitive bid spreads or underbidding. |
| `single_bidder_awards` | `int64` | numeric | 0.00% | 374 | 0.0 | 0.0 | 0.661285 | 4700.0 | 14.128599 | 151.61 | **EXCLUDE** | Derived solely from AOC-reported Number of bids received == 1 on winning records; portal gaps prevent validating true single-bidder participation. |
| `org_rotation_partner_count` | `int64` | numeric | 0.00% | 576 | 0.0 | 2.0 | 5.568336 | 4073.0 | 18.409457 | 40.845 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `graph_degree` | `int64` | numeric | 0.00% | 427 | 0.0 | 1.0 | 5.412149 | 1433.0 | 13.868411 | 18.604 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `graph_weighted_degree` | `float64` | numeric | 0.00% | 1,603 | 0.0 | 2.0 | 7.097666 | 6309.0 | 26.077587 | 51.384 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `graph_degree_centrality` | `float64` | numeric | 0.00% | 427 | 0.0 | 1e-06 | 6e-06 | 0.001489 | 1.4e-05 | 18.552 | **EXCLUDE** | Exact scalar multiple of graph_degree (r = 1.0000); graph_degree retained instead. |
| `connected_component_size` | `int64` | numeric | 0.00% | 80 | 1.0 | 905675.0 | 867139.716724 | 905675.0 | 182796.755813 | -4.533 | **INCLUDE** | Validated numeric behavioural/structural feature. |
| `graph_community_id` | `int64` | numeric | 0.00% | 18,485 | 0.0 | 8832.0 | 7134.247143 | 18484.0 | 3880.878206 | -1.026 | **EXCLUDE** | Nominal cluster ID integer assigned by community detection; arithmetic magnitude has no meaning. |

## 4. High Correlation Pairs (|r| >= 0.85)
- `awards_received_count` <-> `source_record_count`: `r = 1.0`
- `awards_received_count` <-> `org_rotation_partner_count`: `r = 0.8712`
- `awards_received_count` <-> `graph_weighted_degree`: `r = 0.9779`
- `observed_tenders_count` <-> `org_rotation_partner_count`: `r = 0.9202`
- `observed_tenders_count` <-> `graph_weighted_degree`: `r = 0.864`
- `avg_contract_value` <-> `median_contract_value`: `r = 0.972`
- `source_record_count` <-> `org_rotation_partner_count`: `r = 0.8712`
- `source_record_count` <-> `graph_weighted_degree`: `r = 0.9779`
- `low_bid_count_awards` <-> `single_bidder_awards`: `r = 0.9338`
- `org_rotation_partner_count` <-> `graph_weighted_degree`: `r = 0.8804`
- `graph_degree` <-> `graph_degree_centrality`: `r = 1.0`

## 5. Temporal Coverage
- `first_award_date_iso`: non_null=880,829, min=`0002-12-02T00:00:00+00:00`, p80=`2024-07-25T00:00:00+00:00`, max=`9999-01-01T00:00:00+00:00`
- `last_award_date_iso`: non_null=880,829, min=`2009-10-07T00:00:00+00:00`, p80=`2025-05-21T00:00:00+00:00`, max=`9999-01-01T00:00:00+00:00`
