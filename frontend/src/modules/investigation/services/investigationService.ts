// Owner: Sushanth | Module: Investigation
import { apiClient } from "../../../shared/api/client";
import type {
  EvidenceDTO,
  InvestigationCaseDTO,
  InvestigationLogDTO,
  PaginatedResponse,
} from "../../../shared/types/contracts";
import { InvestigationStatus, VerificationStatus } from "../../../shared/types/enums";

export const investigationService = {
  listCases: (page = 1, pageSize = 50) =>
    apiClient.get<PaginatedResponse<InvestigationCaseDTO>>(
      `/investigations/cases?page=${page}&page_size=${pageSize}`
    ),

  getCase: (caseId: string) =>
    apiClient.get<InvestigationCaseDTO>(`/investigations/cases/${caseId}`),

  createCase: (payload: {
    source_module: "bidder" | "contracts";
    source_alert_id: string;
    tender_id: string;
    case_title: string;
    priority: "low" | "medium" | "high" | "critical";
  }) => apiClient.post<InvestigationCaseDTO>("/investigations/cases", payload),

  assignOfficer: (caseId: string, payload: { officer_id: string; remarks?: string }) =>
    apiClient.post<InvestigationCaseDTO>(`/investigations/cases/${caseId}/assign`, payload),

  addEvidence: (
    caseId: string,
    payload: {
      evidence_type: string;
      description: string;
      source_reference?: string;
    }
  ) => apiClient.post<EvidenceDTO>(`/investigations/cases/${caseId}/evidence`, payload),

  verifyEvidence: (
    caseId: string,
    evidenceId: string,
    payload: {
      verification_status: VerificationStatus;
      officer_id: string;
      remarks?: string;
    }
  ) =>
    apiClient.patch<EvidenceDTO>(
      `/investigations/cases/${caseId}/evidence/${evidenceId}/verify`,
      payload
    ),

  addLog: (
    caseId: string,
    payload: { officer_id: string; action: string; remarks?: string }
  ) => apiClient.post<InvestigationLogDTO>(`/investigations/cases/${caseId}/logs`, payload),

  updateStatus: (
    caseId: string,
    payload: { case_status: InvestigationStatus; officer_id: string; remarks?: string }
  ) =>
    apiClient.patch<InvestigationCaseDTO>(`/investigations/cases/${caseId}/status`, payload),

  getAiBrief: (caseId: string) =>
    apiClient.get<Record<string, string>>(`/investigations/cases/${caseId}/ai-brief`),
};
