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

// --- Tender Module (Chinmay) ---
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
  uploaded_at: string;
}

export interface TenderAnalysisDTO {
  id: string;
  tender_id: string;
  risk_score: number;
  restrictive_clauses: Array<Record<string, unknown>>;
  similarity_flags: Array<Record<string, unknown>>;
  price_deviation_pct: number;
  summary: string;
  analyzed_at: string;
}

// --- Bidder Module (Vishal) ---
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

// --- Investigation Module (Sushanth) ---
export interface EvidenceDTO {
  id: string;
  case_id: string;
  title: string;
  evidence_type: string;
  file_path?: string | null;
  checksum_sha256?: string | null;
  uploaded_by?: string | null;
  notes?: string | null;
  collected_at: string;
}

export interface CaseAssignmentDTO {
  id: string;
  case_id: string;
  investigator_id: string;
  assigned_by?: string | null;
  role: string;
  assigned_at: string;
}

export interface InvestigationLogDTO {
  id: string;
  case_id: string;
  actor_id?: string | null;
  action: string;
  notes: string;
  created_at: string;
}

export interface InvestigationCaseDTO {
  id: string;
  case_number: string;
  alert_id?: string | null;
  tender_id?: string | null;
  title: string;
  description?: string | null;
  priority: string;
  status: InvestigationStatus;
  ai_summary?: string | null;
  opened_at: string;
  closed_at?: string | null;
  updated_at: string;
}

export interface InvestigationCaseDetailDTO extends InvestigationCaseDTO {
  evidence_items: EvidenceDTO[];
  assignments: CaseAssignmentDTO[];
  logs: InvestigationLogDTO[];
}

// --- Contracts Module (Apeksha) ---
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
  new_end_date?: string | null;
  approved_by?: string | null;
  risk_flagged: boolean;
  created_at: string;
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
