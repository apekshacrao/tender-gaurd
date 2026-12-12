// Owner: Shared | Module: Frontend Shared Contracts
import {
  AlertStatus,
  BidStatus,
  ContractStatus,
  InvestigationStatus,
  TenderPublicationStatus,
  VerificationStatus,
} from "./enums";

export interface ErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface APIResponse<T> {
  success: boolean;
  message: string;
  data: T | null;
  error: ErrorDetail | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface UserDTO {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponseDTO {
  access_token: string;
  token_type: string;
  user: UserDTO;
}

// --- Tender Module ---
export interface TenderDTO {
  id: string;
  reference_code: string;
  title: string;
  department: string;
  description?: string | null;
  estimated_budget: string;
  currency: string;
  publication_status: TenderPublicationStatus;
  submission_deadline?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TenderDocumentDTO {
  id: string;
  tender_id: string;
  file_name: string;
  file_path: string;
  mime_type: string;
  file_size_bytes: number;
  checksum_sha256: string;
  version_number?: number;
  uploaded_at: string;
}

export interface TenderAnalysisFindingDTO {
  component?: string;
  category?: string;
  severity?: string;
  title?: string;
  description?: string;
  evidence?: string;
  matched_phrase?: string;
  reason?: string;
  code?: string;
}

export interface TenderAnalysisDTO {
  id: string;
  tender_id: string;
  risk_score: number | null;
  risk_classification: string;
  analysis_status: string;
  evaluated_components: string[];
  unavailable_components: string[];
  unavailable_reasons: Record<string, string>;
  analysis_coverage: number;
  restrictive_clauses: Array<Record<string, unknown>>;
  similarity_flags: Array<Record<string, unknown>>;
  price_deviation_pct: number | null;
  summary: string;
  findings: TenderAnalysisFindingDTO[];
  recommendations: string[];
  disclaimer: string;
  analyzed_at: string;
}

// --- Bidder & Stage 6 Intelligence Module ---
export interface CompanyDTO {
  id: string;
  name: string;
  registration_number: string;
  tax_id?: string | null;
  address?: string | null;
  director_names: string[];
  verification_status: VerificationStatus;
  risk_rating: number;
  created_at: string;
  updated_at: string;
}

export interface BidDTO {
  id: string;
  tender_id: string;
  company_id: string;
  bid_amount: string;
  currency: string;
  status: BidStatus;
  submitted_at: string;
  document_hash?: string | null;
  metadata_json: Record<string, unknown>;
}

export interface BidderIntelligenceDTO {
  bidder_id: string;
  bidder_display_name?: string | null;
  entity_resolution_status: string;
  intelligence_summary: string;
  data_completeness: number;
  limitations: string[];
  generated_at: string;
}

export interface BidderAlertCompanyDTO {
  company_id: string;
  involvement_role: string;
}

export interface BidderAlertDTO {
  id: string;
  tender_id: string;
  alert_type: string;
  severity: string;
  risk_score: number;
  status: AlertStatus;
  summary: string;
  details: Record<string, unknown>;
  implicated_companies: BidderAlertCompanyDTO[];
  created_at: string;
  updated_at: string;
}

export interface BidderSummaryDTO {
  bidder_id: string;
  bidder_display_name?: string | null;
  matched_cin?: string | null;
  awards_received_count: number;
  observed_tenders_count: number;
  unique_organisations_count: number;
  total_awarded_value?: number | null;
  first_award_date?: string | null;
  last_award_date?: string | null;
  resolution_status: string;
  data_source: string;
}

export interface BidderParticipationDTO {
  internal_id: string;
  tender_id?: string | null;
  organisation_name?: string | null;
  aoc_date?: string | null;
  contract_date?: string | null;
  contract_value_amount?: number | null;
  number_of_bids_received?: number | null;
  selected_bidder_name?: string | null;
  matched_cin?: string | null;
  resolution_status?: string | null;
}

export interface BidderAwardDTO {
  internal_id: string;
  tender_id?: string | null;
  tender_ref_no?: string | null;
  title?: string | null;
  organisation_name?: string | null;
  tender_type?: string | null;
  contract_date?: string | null;
  aoc_date?: string | null;
  contract_value_amount?: number | null;
  number_of_bids_received?: number | null;
  selected_bidder_name?: string | null;
  matched_cin?: string | null;
  resolution_status?: string | null;
}

export interface RelationshipObservationDTO {
  observation_id: string;
  source_bidder_key: string;
  related_entity_key?: string | null;
  related_entity_resolution_status?: string | null;
  relationship_type: string;
  relationship_weight_or_confidence?: number | null;
  evidence: Record<string, unknown>;
  source_dataset: string;
  interpretation: string;
  limitations: string;
}

export interface RelationshipIntelligenceDTO {
  bidder_id: string;
  entity_resolution_status: string;
  eligibility_status: string;
  graph_degree?: number | null;
  graph_weighted_degree?: number | null;
  connected_component_size?: number | null;
  org_rotation_partner_count?: number | null;
  observations: RelationshipObservationDTO[];
  total_relationship_edges: number;
  page: number;
  page_size: number;
  limitations: string[];
  generated_at: string;
}

export interface IntelligenceOverviewDTO {
  dataset_rows: number;
  entity_resolution_breakdown: Record<string, number>;
  permitted_models: Record<string, Record<string, unknown>>;
  restricted_legacy_models: string[];
  cross_model_summary: Record<string, unknown>;
  placeholder_profiles_identified: number;
  stage6_restrictions: string[];
  generated_at: string;
}

// --- Investigation Module (aligned with CaseOut) ---
export interface EvidenceDTO {
  id: string;
  case_id: string;
  evidence_type: string;
  description: string;
  source_reference?: string | null;
  linked_finding?: string | null;
  file_name?: string | null;
  mime_type?: string | null;
  file_size_bytes?: number | null;
  checksum_sha256?: string | null;
  uploaded_by?: string | null;
  verification_status: VerificationStatus;
  added_at: string;
}

export interface CaseAssignmentDTO {
  id: string;
  case_id: string;
  officer_id: string;
  assigned_by?: string | null;
  reason?: string | null;
  due_date?: string | null;
  assigned_at: string;
}

export interface InvestigationLogDTO {
  id: string;
  case_id: string;
  officer_id: string;
  action: string;
  remarks?: string | null;
  created_at: string;
}

export interface InvestigationCaseDTO {
  id: string;
  case_number?: string;
  source_module: string;
  source_alert_id: string;
  tender_id: string;
  case_title: string;
  description?: string | null;
  priority: string;
  assigned_to?: string | null;
  due_date?: string | null;
  disposition_reason?: string | null;
  case_status: InvestigationStatus;
  created_at: string;
  updated_at: string;
  evidence_items: EvidenceDTO[];
  assignments: CaseAssignmentDTO[];
  logs: InvestigationLogDTO[];
}

export type InvestigationCaseDetailDTO = InvestigationCaseDTO;

// --- Contracts Module ---
export interface ContractDTO {
  id: string;
  contract_number: string;
  tender_id: string;
  company_id: string;
  title: string;
  original_value: string;
  current_value: string;
  currency: string;
  start_date: string;
  expected_end_date?: string | null;
  actual_end_date?: string | null;
  status: ContractStatus;
  health_score: number;
  created_at: string;
  updated_at: string;
}

export interface ContractChangeDTO {
  id: string;
  contract_id: string;
  change_type: string;
  description: string;
  cost_delta: string;
  proposed_revised_value?: string | null;
  variation_pct?: string | null;
  new_end_date?: string | null;
  approval_status?: string;
  requested_by?: string | null;
  approved_by?: string | null;
  decision_reason?: string | null;
  decided_at?: string | null;
  supporting_doc_name?: string | null;
  risk_flagged: boolean;
  created_at: string;
}

export interface ContractPerformanceReportDTO {
  contract: ContractDTO;
  original_value: string;
  current_approved_value: string;
  cumulative_approved_variation: string;
  cumulative_variation_pct: string;
  approved_changes: ContractChangeDTO[];
  pending_changes: ContractChangeDTO[];
  rejected_changes: ContractChangeDTO[];
  deadline_extensions_count: number;
  oversight_alerts: string[];
}

export interface TenderFindingReviewDTO {
  id: string;
  tender_id: string;
  analysis_id: string;
  finding_key: string;
  category: string;
  severity: string;
  evidence: string;
  explanation: string;
  recommendation: string;
  review_status: string;
  officer_comment?: string | null;
  assigned_to?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  created_at: string;
}

export interface TenderApprovalHistoryDTO {
  id: string;
  tender_id: string;
  actor_id?: string | null;
  from_status: string;
  to_status: string;
  action: string;
  reason?: string | null;
  created_at: string;
}

export interface TenderRevisionComparisonDTO {
  id: string;
  tender_id: string;
  previous_document_id: string;
  new_document_id: string;
  added_lines: string[];
  removed_lines: string[];
  modified_clauses: string[];
  remaining_flags: string[];
  resolved_flags: string[];
  new_flags: string[];
  created_at: string;
}

export interface TenderPublicationReviewDTO {
  tender: TenderDTO;
  latest_analysis?: TenderAnalysisDTO | null;
  documents: TenderDocumentDTO[];
  finding_reviews: TenderFindingReviewDTO[];
  revision_comparisons: TenderRevisionComparisonDTO[];
  approval_history: TenderApprovalHistoryDTO[];
}

export interface AuditEventDTO {
  id: string;
  actor_id?: string | null;
  department?: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  previous_state?: string | null;
  new_state?: string | null;
  reason?: string | null;
  created_at: string;
}

export interface ContractAnalysisDTO {
  contract_id: string;
  health_score: number;
  cost_overrun_pct: number;
  deadline_risk: boolean;
  suspicious_modifications: number;
  findings: string[];
}

export interface ProcurementHealthDTO {
  total_contracts: number;
  active_contracts: number;
  high_risk_contracts: number;
  average_health_score: number;
  total_original_value: string;
  total_current_value: string;
  total_change_orders: number;
}

// --- Data Statistics ---
export interface DatasetStatDTO {
  name: string;
  layer: string;
  record_count: number;
  part_count: number;
  available: boolean;
  notes?: string | null;
}

export interface DataStatisticsDTO {
  data_version: string;
  acquisition_status: string;
  last_processed_at?: string | null;
  total_source_rows_acquired?: number | null;
  datasets: DatasetStatDTO[];
  entity_resolution_summary: Record<string, number>;
  ml_readiness_summary: Record<string, unknown>;
}

export type BidStatusType = BidStatus;

export interface ExtractedBidderDTO {
  company_name: string;
  owner_name?: string | null;
  experience_years?: number | null;
  registration_number?: string | null;
  ip_address?: string | null;
  past_bids_count?: number | null;
  legitimacy_status: string;
  legitimacy_note: string;
  historical_ml_summary?: string | null;
  historical_graph_degree?: number;
  historical_rotation_partners?: number;
}

export interface SharedIPClusterDTO {
  ip_address: string;
  cluster_type: string;
  companies: string[];
  proof: string;
}

export interface AwarenessNoticeDTO {
  company_name: string;
  category: string;
  severity: string;
  title: string;
  proof: string;
}

export interface FilteredFakeCompanyDTO {
  company_name: string;
  reason: string;
  proof: string;
}

export interface TenderWorkflowIngestDTO {
  tender: TenderDTO;
  analysis: TenderAnalysisDTO;
  legitimacy_engine: string;
  bidding_start_at: string;
  bidding_duration_minutes: number;
  upload_frozen: boolean;
  extracted_bidders: ExtractedBidderDTO[];
  eligible_bidders: ExtractedBidderDTO[];
  shared_ip_clusters: SharedIPClusterDTO[];
  filtered_fake_companies: FilteredFakeCompanyDTO[];
  awareness_notices: AwarenessNoticeDTO[];
}

export interface LiveBidEntryDTO {
  sequence_order: number;
  round_number: number;
  company_name: string;
  bid_amount: number;
  pct_vs_estimate: number;
  timestamp: string;
}

export interface LiveLeaderboardRowDTO {
  rank: string;
  company_name: string;
  latest_bid: number;
  pct_vs_estimate: number;
  round_number: number;
  last_bid_at: string;
}

export interface AnomalySeriesPointDTO {
  tick: number;
  time_label: string;
  leader_company: string;
  leader_bid: number;
  integrity_index: number;
  lower_bound: number;
  status: "positive" | "alert";
  coordinating_companies: string[];
  reason: string;
}

export interface FinalSuspiciousCompanyDTO {
  company_name: string;
  ip_address?: string | null;
  owner_name?: string | null;
  experience_years?: number | null;
  registration_number?: string | null;
  latest_bid?: number | null;
  pct_vs_estimate?: number | null;
  rank?: string | null;
  past_ml_proof: string[];
  live_bidding_proof: string[];
  is_suspicious: boolean;
}

export interface FinalGenuineCompanyDTO {
  company_name: string;
  ip_address?: string | null;
  owner_name?: string | null;
  experience_years?: number | null;
  registration_number?: string | null;
  latest_bid?: number | null;
  pct_vs_estimate?: number | null;
  rank?: string | null;
  verification_proof: string;
}

export interface FinalBiddingReportDTO {
  finalized_at: string;
  winner_status: "flagged_winner" | "genuine_winner" | "no_bids";
  winner?: (LiveLeaderboardRowDTO & { past_ml_proof: string[]; live_bidding_proof: string[] }) | null;
  next_legit_candidate?: (LiveLeaderboardRowDTO & { justification: string }) | null;
  future_recommendation?: string | null;
  all_suspicious_companies: FinalSuspiciousCompanyDTO[];
  genuine_companies?: FinalGenuineCompanyDTO[];
  filtered_fake_companies: FilteredFakeCompanyDTO[];
  total_bids_recorded: number;
  leaderboard: LiveLeaderboardRowDTO[];
}

export interface LiveBiddingStateDTO {
  tender: TenderDTO;
  status: "scheduled" | "live" | "ended";
  upload_frozen: boolean;
  bidding_start_at: string;
  bidding_duration_minutes: number;
  seconds_until_start: number;
  seconds_remaining: number;
  prebid: {
    legitimacy_engine?: string;
    bidding_start_at?: string;
    bidding_duration_minutes?: number;
    extracted_bidders?: ExtractedBidderDTO[];
    eligible_bidders?: ExtractedBidderDTO[];
    shared_ip_clusters?: SharedIPClusterDTO[];
    filtered_fake_companies?: FilteredFakeCompanyDTO[];
    awareness_notices?: AwarenessNoticeDTO[];
  };
  live: {
    status: string;
    estimated_budget: number;
    bids: LiveBidEntryDTO[];
    leaderboard?: LiveLeaderboardRowDTO[];
    anomaly_series: AnomalySeriesPointDTO[];
    suspicious_events: Array<{
      tick: number;
      company_name: string;
      coordinating_companies: string[];
      integrity_index: number;
      reason: string;
      timestamp: string;
    }>;
    final_report?: FinalBiddingReportDTO | null;
  };
}
