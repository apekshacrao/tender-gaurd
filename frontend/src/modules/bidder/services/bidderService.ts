// Owner: Vishal | Module: Bidder
import { apiClient } from "../../../shared/api/client";
import type { BidderAlertDTO, CompanyDTO, PaginatedResponse } from "../../../shared/types/contracts";

export const bidderService = {
  listCompanies: (page = 1, pageSize = 20) =>
    apiClient.get<PaginatedResponse<CompanyDTO>>(`/bidders/companies?page=${page}&page_size=${pageSize}`),
  listAlerts: (page = 1, pageSize = 20) =>
    apiClient.get<PaginatedResponse<BidderAlertDTO>>(`/bidders/alerts?page=${page}&page_size=${pageSize}`),
  analyzeTenderBids: (tenderId: string) =>
    apiClient.post(`/bidders/tenders/${tenderId}/analyze`),
};
