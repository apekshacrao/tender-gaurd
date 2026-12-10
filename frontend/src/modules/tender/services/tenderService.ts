// Owner: Chinmay | Module: Tender
import { apiClient } from "../../../shared/api/client";
import type { PaginatedResponse, TenderAnalysisDTO, TenderDTO } from "../../../shared/types/contracts";

export const tenderService = {
  list: (page = 1, pageSize = 20) =>
    apiClient.get<PaginatedResponse<TenderDTO>>(`/tenders/?page=${page}&page_size=${pageSize}`),
  getById: (tenderId: string) => apiClient.get<TenderDTO>(`/tenders/${tenderId}`),
  analyze: (tenderId: string) => apiClient.post<TenderAnalysisDTO>(`/tenders/${tenderId}/analyze`),
};
