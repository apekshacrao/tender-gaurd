// Owner: Vishal | Module: Bidder
import { apiClient } from "../../../shared/api/client";
import type {
  BidderAlertDTO,
  BidderAwardDTO,
  BidderIntelligenceDTO,
  BidderParticipationDTO,
  BidderSummaryDTO,
  DataStatisticsDTO,
  PaginatedResponse,
  RelationshipIntelligenceDTO,
} from "../../../shared/types/contracts";

let cachedAvailability: { participations: boolean; awards: boolean } | null = null;

export const bidderService = {
  async getDatasetAvailability(): Promise<{ participations: boolean; awards: boolean }> {
    if (cachedAvailability) return cachedAvailability;
    try {
      const stats = await apiClient.get<DataStatisticsDTO>("/data/statistics");
      const map = new Map(stats.datasets.map((d) => [d.name, d.available]));
      cachedAvailability = {
        participations: Boolean(map.get("integrated_tenders")),
        awards: Boolean(map.get("award_records")),
      };
      return cachedAvailability;
    } catch {
      return { participations: true, awards: true };
    }
  },
  listAnalyticalBidders: (params: {
    q?: string;
    minAwards?: number;
    page?: number;
    pageSize?: number;
  }) => {
    const sp = new URLSearchParams();
    sp.set("page", String(params.page ?? 1));
    sp.set("page_size", String(params.pageSize ?? 20));
    sp.set("sort_by", "awards_received_count");
    sp.set("sort_order", "desc");
    if (params.q?.trim()) sp.set("q", params.q.trim());
    if (params.minAwards && params.minAwards > 0) sp.set("min_awards", String(params.minAwards));
    return apiClient.get<PaginatedResponse<BidderSummaryDTO>>(`/bidders?${sp.toString()}`);
  },

  getIntelligence: (bidderId: string) =>
    apiClient.get<BidderIntelligenceDTO>(`/bidders/${encodeURIComponent(bidderId)}/intelligence`),

  getRelationships: (bidderId: string) =>
    apiClient.get<RelationshipIntelligenceDTO>(
      `/bidders/${encodeURIComponent(bidderId)}/intelligence/relationships?page=1&page_size=30`
    ),

  getParticipations: (bidderId: string) =>
    apiClient.get<PaginatedResponse<BidderParticipationDTO>>(
      `/bidders/${encodeURIComponent(bidderId)}/participations?page=1&page_size=15`
    ),

  getAwards: (bidderId: string) =>
    apiClient.get<PaginatedResponse<BidderAwardDTO>>(
      `/bidders/${encodeURIComponent(bidderId)}/awards?page=1&page_size=15`
    ),

  listAlerts: (page = 1, pageSize = 20) =>
    apiClient.get<PaginatedResponse<BidderAlertDTO>>(
      `/bidders/alerts?page=${page}&page_size=${pageSize}`
    ),
};
