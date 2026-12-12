// Owner: Apeksha | Module: Contracts
import { apiClient } from "../../../shared/api/client";
import type {
  ContractAnalysisDTO,
  ContractChangeDTO,
  ContractDTO,
  ContractPerformanceReportDTO,
  PaginatedResponse,
  ProcurementHealthDTO,
} from "../../../shared/types/contracts";

export const contractsService = {
  create: (payload: {
    contract_number: string;
    tender_id: string;
    company_id: string;
    title: string;
    original_value: number;
    currency?: string;
    start_date?: string;
    expected_end_date?: string;
  }) => apiClient.post<ContractDTO>("/contracts/", payload),
  list: (page = 1, pageSize = 50) =>
    apiClient.get<PaginatedResponse<ContractDTO>>(`/contracts/?page=${page}&page_size=${pageSize}`),
  getHealth: () => apiClient.get<ProcurementHealthDTO>("/contracts/analytics/health"),
  getHistory: (contractId: string) =>
    apiClient.get<ContractChangeDTO[]>(`/contracts/${contractId}/history`),
  addChange: (
    contractId: string,
    payload: {
      change_type: string;
      description: string;
      cost_delta: number;
      new_end_date?: string;
      requested_by?: string;
      approved_by?: string;
      supporting_doc_name?: string;
    }
  ) => apiClient.post<ContractChangeDTO>(`/contracts/${contractId}/changes`, payload),
  analyze: (contractId: string) =>
    apiClient.post<ContractAnalysisDTO>(`/contracts/${contractId}/analyze`),
  decideChange: (
    contractId: string,
    changeId: string,
    payload: {
      decision:
        | "approved"
        | "rejected"
        | "clarification_requested"
        | "returned_for_revision"
        | "escalated";
      reason: string;
      decided_by?: string;
    }
  ) =>
    apiClient.post<ContractChangeDTO>(
      `/contracts/${contractId}/changes/${changeId}/decision`,
      payload
    ),
  getPerformanceReport: (contractId: string) =>
    apiClient.get<ContractPerformanceReportDTO>(`/contracts/${contractId}/performance-report`),
};
