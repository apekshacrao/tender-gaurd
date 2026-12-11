// Owner: Apeksha | Module: Contracts
import { apiClient } from "../../../shared/api/client";
import type {
  ContractAnalysisDTO,
  ContractChangeDTO,
  ContractDTO,
  PaginatedResponse,
  ProcurementHealthDTO,
} from "../../../shared/types/contracts";

export const contractsService = {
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
      approved_by?: string;
    }
  ) => apiClient.post<ContractChangeDTO>(`/contracts/${contractId}/changes`, payload),
  analyze: (contractId: string) =>
    apiClient.post<ContractAnalysisDTO>(`/contracts/${contractId}/analyze`),
};
