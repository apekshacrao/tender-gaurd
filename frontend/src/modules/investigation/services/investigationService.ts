// Owner: Sushanth | Module: Investigation
import { apiClient } from "../../../shared/api/client";
import type {
  InvestigationCaseDetailDTO,
  InvestigationCaseDTO,
  PaginatedResponse,
} from "../../../shared/types/contracts";

export const investigationService = {
  listCases: (page = 1, pageSize = 20) =>
    apiClient.get<PaginatedResponse<InvestigationCaseDTO>>(
      `/investigations/cases?page=${page}&page_size=${pageSize}`
    ),
  getCase: (caseId: string) =>
    apiClient.get<InvestigationCaseDetailDTO>(`/investigations/cases/${caseId}`),
};
