// Owner: Apeksha | Module: Contracts
import { apiClient } from "../../../shared/api/client";
import type {
  ContractDTO,
  PaginatedResponse,
  ProcurementHealthDTO,
} from "../../../shared/types/contracts";

export const contractsService = {
  list: (page = 1, pageSize = 20) =>
    apiClient.get<PaginatedResponse<ContractDTO>>(`/contracts/?page=${page}&page_size=${pageSize}`),
  getHealth: () => apiClient.get<ProcurementHealthDTO>("/contracts/analytics/health"),
  analyze: (contractId: string) => apiClient.post(`/contracts/${contractId}/analyze`),
};
