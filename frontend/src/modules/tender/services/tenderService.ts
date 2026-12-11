// Owner: Chinmay | Module: Tender
import { apiClient } from "../../../shared/api/client";
import type {
  PaginatedResponse,
  TenderAnalysisDTO,
  TenderDocumentDTO,
  TenderDTO,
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
};
