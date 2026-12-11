// Owner: Shared | Module: Overview
import { apiClient } from "../../../shared/api/client";
import type {
  BidderAlertDTO,
  ContractDTO,
  IntelligenceOverviewDTO,
  InvestigationCaseDTO,
  PaginatedResponse,
  TenderAnalysisDTO,
  TenderDTO,
} from "../../../shared/types/contracts";

export interface OverviewFinding {
  id: string;
  severity: "high" | "review" | "info";
  moduleLabel: string;
  title: string;
  evidence: string;
  valueNum: number | null;
  targetPath: string;
}

export interface OverviewPayload {
  datasetRows: number;
  profilesNeedingReview: number;
  monitoredTenders: number;
  awaitingReview: number;
  openCases: number;
  findings: OverviewFinding[];
  resolutionBreakdown: Array<{ category: string; count: number; plotCount: number }>;
}

export const overviewService = {
  async fetchOverview(): Promise<OverviewPayload> {
    const [tendersRes, casesRes, alertsRes, contractsRes, intelRes] = await Promise.all([
      apiClient.get<PaginatedResponse<TenderDTO>>("/tenders/?page=1&page_size=50"),
      apiClient.get<PaginatedResponse<InvestigationCaseDTO>>("/investigations/cases?page=1&page_size=50"),
      apiClient.get<PaginatedResponse<BidderAlertDTO>>("/bidders/alerts?page=1&page_size=50"),
      apiClient.get<PaginatedResponse<ContractDTO>>("/contracts/?page=1&page_size=50"),
      apiClient.get<IntelligenceOverviewDTO>("/intelligence/overview"),
    ]);

    const awaitingTenders = tendersRes.items.filter(
      (t) => t.publication_status === "under_review" || t.publication_status === "draft"
    );
    const openCasesList = casesRes.items.filter(
      (c) => c.case_status !== "closed" && c.case_status !== "dismissed"
    );

    const findings: OverviewFinding[] = [];

    for (const alert of alertsRes.items) {
      findings.push({
        id: `alert-${alert.id}`,
        severity: alert.severity === "critical" || alert.severity === "high" ? "high" : "review",
        moduleLabel: "Bidder network",
        title: alert.alert_type.replace(/_/g, " "),
        evidence: alert.summary,
        valueNum: null,
        targetPath: "/bidders",
      });
    }

    for (const c of openCasesList) {
      findings.push({
        id: `case-${c.id}`,
        severity: c.priority === "critical" || c.priority === "high" ? "high" : "review",
        moduleLabel: "Cases",
        title: c.case_title,
        evidence: `${c.evidence_items.length} evidence item(s) · Status: ${c.case_status.replace(/_/g, " ")}`,
        valueNum: null,
        targetPath: "/cases",
      });
    }

    // Fetch analysis for up to 5 recent tenders awaiting review without failing the whole overview
    const tenderAnalysisTargets = awaitingTenders.slice(0, 5);
    const analyses = await Promise.allSettled(
      tenderAnalysisTargets.map((t) => apiClient.get<TenderAnalysisDTO>(`/tenders/${t.id}/analysis`))
    );
    tenderAnalysisTargets.forEach((tender, idx) => {
      const result = analyses[idx];
      const analysis = result && result.status === "fulfilled" ? result.value : null;
      const budget = Number(tender.estimated_budget);
      const isHigh = analysis?.risk_score !== null && analysis?.risk_score !== undefined && analysis.risk_score >= 60;
      findings.push({
        id: `tender-${tender.id}`,
        severity: isHigh ? "high" : "review",
        moduleLabel: "Tender review",
        title: tender.title,
        evidence: analysis
          ? analysis.summary
          : `Status: ${tender.publication_status.replace(/_/g, " ")} · Awaiting clause review`,
        valueNum: Number.isFinite(budget) ? budget : null,
        targetPath: "/tenders",
      });
    });

    for (const ctr of contractsRes.items) {
      const orig = Number(ctr.original_value);
      const curr = Number(ctr.current_value);
      const pct = orig > 0 ? ((curr - orig) / orig) * 100 : 0;
      if (ctr.health_score < 80 || pct > 10) {
        findings.push({
          id: `contract-${ctr.id}`,
          severity: ctr.health_score < 60 || pct > 15 ? "high" : "review",
          moduleLabel: "Contracts",
          title: ctr.title,
          evidence: `Post-award variance ${pct.toFixed(1)}% · Health ${ctr.health_score.toFixed(0)}%`,
          valueNum: Number.isFinite(curr) ? curr : null,
          targetPath: "/contracts",
        });
      }
    }

    const rankWeight = { high: 0, review: 1, info: 2 };
    findings.sort((a, b) => rankWeight[a.severity] - rankWeight[b.severity]);

    const breakdown = intelRes.entity_resolution_breakdown || {};
    const resolutionBreakdown = [
      {
        category: "Resolved",
        count: breakdown.resolved ?? 0,
        plotCount: Math.max(1, breakdown.resolved ?? 0),
      },
      {
        category: "Needs review",
        count: breakdown.needs_review ?? 0,
        plotCount: Math.max(1, breakdown.needs_review ?? 0),
      },
      {
        category: "Unresolved",
        count: breakdown.unresolved ?? 0,
        plotCount: Math.max(1, breakdown.unresolved ?? 0),
      },
    ];

    return {
      datasetRows: intelRes.dataset_rows ?? 0,
      profilesNeedingReview: breakdown.needs_review ?? 0,
      monitoredTenders: tendersRes.total,
      awaitingReview: awaitingTenders.length,
      openCases: openCasesList.length,
      findings,
      resolutionBreakdown,
    };
  },
};
