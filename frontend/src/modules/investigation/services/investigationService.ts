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
    source_module: "bidder" | "contracts" | "tender";
    source_alert_id: string;
    tender_id: string;
    case_title: string;
    description?: string;
    priority: "low" | "medium" | "high" | "critical";
    initial_evidence?: Array<{ type: string; description: string; reference_id?: string }>;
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

  uploadEvidenceFile: (
    caseId: string,
    payload: {
      file: File;
      evidence_type: string;
      description: string;
      source_reference?: string;
      linked_finding?: string;
    }
  ) => {
    const formData = new FormData();
    formData.append("file", payload.file);
    formData.append("evidence_type", payload.evidence_type);
    formData.append("description", payload.description);
    if (payload.source_reference) formData.append("source_reference", payload.source_reference);
    if (payload.linked_finding) formData.append("linked_finding", payload.linked_finding);
    return apiClient.post<EvidenceDTO>(`/investigations/cases/${caseId}/evidence/upload`, formData);
  },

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
