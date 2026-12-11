// Owner: Chinmay | Module: Tender
import { apiClient } from "../../../shared/api/client";
import type {
  PaginatedResponse,
  TenderAnalysisDTO,
  TenderDocumentDTO,
  TenderDTO,
  TenderFindingReviewDTO,
  TenderPublicationReviewDTO,
  TenderWorkflowIngestDTO,
} from "../../../shared/types/contracts";
import { TenderPublicationStatus } from "../../../shared/types/enums";

export interface TenderCreateInput {
  reference_code: string;
  title: string;
  department: string;
  description?: string;
  estimated_budget: number;
  currency: string;
  publication_status: TenderPublicationStatus;
  submission_deadline?: string;
}

export const tenderService = {
  list: (page = 1, pageSize = 50) =>
    apiClient.get<PaginatedResponse<TenderDTO>>(`/tenders/?page=${page}&page_size=${pageSize}`),
  create: (payload: TenderCreateInput) => apiClient.post<TenderDTO>("/tenders/", payload),
  getById: (tenderId: string) => apiClient.get<TenderDTO>(`/tenders/${tenderId}`),
  getAnalysis: (tenderId: string) =>
    apiClient.get<TenderAnalysisDTO>(`/tenders/${tenderId}/analysis`),
  analyze: (tenderId: string) =>
    apiClient.post<TenderAnalysisDTO>(`/tenders/${tenderId}/analyze`, {}),
  uploadDocument: (tenderId: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiClient.post<TenderDocumentDTO>(`/tenders/${tenderId}/documents`, formData);
  },
  ingestWorkflow: (formData: FormData) =>
    apiClient.post<TenderWorkflowIngestDTO>("/tenders/ingest-workflow", formData),
  getReview: (tenderId: string) =>
    apiClient.get<TenderPublicationReviewDTO>(`/tenders/${tenderId}/review`),
  decideFinding: (
    tenderId: string,
    findingId: string,
    payload: {
      decision:
        | "accepted"
        | "revision_requested"
        | "clarification_requested"
        | "assigned"
        | "escalated"
        | "dismissed";
      comment?: string;
      assigned_to?: string;
    }
  ) =>
    apiClient.post<TenderFindingReviewDTO>(
      `/tenders/${tenderId}/findings/${findingId}/decision`,
      payload
    ),
  updateStatus: (
    tenderId: string,
    payload: { publication_status: TenderPublicationStatus; reason: string }
  ) => apiClient.patch<TenderDTO>(`/tenders/${tenderId}/status`, payload),
};
