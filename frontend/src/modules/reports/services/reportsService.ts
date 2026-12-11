// Owner: Shared | Module: Reports
import { apiClient } from "../../../shared/api/client";
import type {
  ContractDTO,
  DataStatisticsDTO,
  IntelligenceOverviewDTO,
  InvestigationCaseDTO,
  PaginatedResponse,
  ProcurementHealthDTO,
} from "../../../shared/types/contracts";

export const reportsService = {
  getIntelligenceOverview: () =>
    apiClient.get<IntelligenceOverviewDTO>("/intelligence/overview"),
  getDataStatistics: () => apiClient.get<DataStatisticsDTO>("/data/statistics"),
  getContractHealth: () =>
    apiClient.get<ProcurementHealthDTO>("/contracts/analytics/health"),
  listContracts: () =>
    apiClient.get<PaginatedResponse<ContractDTO>>("/contracts/?page=1&page_size=50"),
  listCases: () =>
    apiClient.get<PaginatedResponse<InvestigationCaseDTO>>("/investigations/cases?page=1&page_size=50"),
  getCaseDossier: (caseId: string) =>
    apiClient.get<Record<string, unknown>>(`/investigations/cases/${caseId}/dossier-report`),
};
