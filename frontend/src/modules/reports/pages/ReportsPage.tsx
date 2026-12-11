// Owner: Shared | Module: Reports
import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { Button } from "../../../shared/components/ui/button";
import { useReducedMotion } from "../../../shared/hooks/useReducedMotion";
import type {
  ContractDTO,
  DataStatisticsDTO,
  DatasetStatDTO,
  IntelligenceOverviewDTO,
  InvestigationCaseDTO,
  ProcurementHealthDTO,
} from "../../../shared/types/contracts";
import { formatCount, formatDate, formatINR, formatPercent } from "../../../shared/utils/formatters";
import { reportsService } from "../services/reportsService";

type ReportType = "intelligence_summary" | "contract_health" | "case_dossier";

export const ReportsPage: React.FC = () => {
  const reducedMotion = useReducedMotion();
  const [reportType, setReportType] = useState<ReportType>("intelligence_summary");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [selectedCaseId, setSelectedCaseId] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [intelOverview, setIntelOverview] = useState<IntelligenceOverviewDTO | null>(null);
  const [dataStats, setDataStats] = useState<DataStatisticsDTO | null>(null);
  const [contractHealth, setContractHealth] = useState<ProcurementHealthDTO | null>(null);
  const [contracts, setContracts] = useState<ContractDTO[]>([]);
  const [cases, setCases] = useState<InvestigationCaseDTO[]>([]);
  const [dossier, setDossier] = useState<Record<string, unknown> | null>(null);

  const [exportStatus, setExportStatus] = useState<"idle" | "checking" | "unsupported">("idle");

  const loadPreview = useCallback(async () => {
    setLoading(true);
    setError(null);
    setExportStatus("idle");
    try {
      if (reportType === "intelligence_summary") {
        const [intel, stats] = await Promise.all([
          reportsService.getIntelligenceOverview(),
          reportsService.getDataStatistics(),
        ]);
        setIntelOverview(intel);
        setDataStats(stats);
      } else if (reportType === "contract_health") {
        const [health, list] = await Promise.all([
          reportsService.getContractHealth(),
          reportsService.listContracts(),
        ]);
        setContractHealth(health);
        setContracts(list.items);
      } else {
        const caseRes = await reportsService.listCases();
        setCases(caseRes.items);
        const targetId = selectedCaseId || caseRes.items[0]?.id || "";
        if (targetId) {
          setSelectedCaseId(targetId);
          const dossierRes = await reportsService.getCaseDossier(targetId);
          setDossier(dossierRes);
        } else {
          setDossier(null);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load report preview");
    } finally {
      setLoading(false);
    }
  }, [reportType, selectedCaseId]);

  useEffect(() => {
    loadPreview();
  }, [loadPreview]);

  const handleRequestExport = () => {
    setExportStatus("checking");
    window.setTimeout(() => {
      setExportStatus("unsupported");
    }, 200);
  };

  const filteredContracts = contracts.filter((c) => {
    const t = new Date(c.start_date).getTime();
    if (dateFrom && t < new Date(dateFrom).getTime()) return false;
    if (dateTo && t > new Date(`${dateTo}T23:59:59`).getTime()) return false;
    return true;
  });

  const resolutionChartData = intelOverview
    ? [
        { name: "Resolved", count: intelOverview.entity_resolution_breakdown.resolved ?? 0 },
        {
          name: "Needs review",
          count: intelOverview.entity_resolution_breakdown.needs_review ?? 0,
        },
        {
          name: "Unresolved",
          count: intelOverview.entity_resolution_breakdown.unresolved ?? 0,
        },
      ]
    : [];

  const datasetColumns: DataTableColumn<DatasetStatDTO>[] = [
    { key: "name", header: "Dataset", render: (row) => <span className="font-medium text-ink">{row.name}</span> },
    { key: "layer", header: "Layer", render: (row) => row.layer },
    {
      key: "records",
      header: "Record count",
      align: "right",
      render: (row) => formatCount(row.record_count),
    },
    {
      key: "available",
      header: "Availability",
      render: (row) => (
        <span className={row.available ? "text-teal" : "text-slate"}>
          {row.available ? "Available" : "Unavailable"}
        </span>
      ),
    },
  ];

  const isEmptyPreview =
    !loading &&
    !error &&
    ((reportType === "contract_health" && filteredContracts.length === 0 && (contractHealth?.total_contracts ?? 0) === 0) ||
      (reportType === "case_dossier" && cases.length === 0));

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Reports</h1>
          <p className="mt-2 text-base text-slate">
            Choose a report type and date range, preview live records from the API, and check export status.
          </p>
        </div>
        <Button asChild variant="secondary">
          <Link to="/">Return to overview</Link>
        </Button>
      </header>

      {/* Report controls */}
      <section className="border-t border-b border-line bg-panel p-5 space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <label className="text-sm text-ink sm:col-span-2">
            Report type
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value as ReportType)}
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            >
              <option value="intelligence_summary">Dataset & bidder intelligence summary</option>
              <option value="contract_health">Post-award contract health summary</option>
              <option value="case_dossier">Investigation case vigilance dossier</option>
            </select>
          </label>

          <label className="text-sm text-ink">
            From date
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            />
          </label>

          <label className="text-sm text-ink">
            To date
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            />
          </label>
        </div>

        {reportType === "case_dossier" && cases.length > 0 && (
          <label className="block text-sm text-ink max-w-md">
            Select investigation case
            <select
              value={selectedCaseId}
              onChange={(e) => setSelectedCaseId(e.target.value)}
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            >
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.case_title} ({c.case_status})
                </option>
              ))}
            </select>
          </label>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-2">
          <Button variant="secondary" loading={loading} onClick={loadPreview}>
            Preview report
          </Button>
          <Button
            variant="primary"
            loading={exportStatus === "checking"}
            onClick={handleRequestExport}
          >
            Export report
          </Button>
        </div>

        {exportStatus === "unsupported" && (
          <div role="status" className="border-t-2 border-b border-review bg-paper p-4 text-sm text-ink">
            <p className="font-medium">Backend export endpoint not available yet</p>
            <p className="mt-1 text-slate">
              Server-side PDF or CSV export (<code>POST /api/v1/reports/export</code>) is not implemented in the backend yet. No download was generated.
            </p>
          </div>
        )}
      </section>

      {/* Preview output */}
      <DataState
        loading={loading}
        error={error}
        isEmpty={isEmptyPreview}
        onRetry={loadPreview}
        emptyMessage={
          reportType === "case_dossier"
            ? "No investigation cases exist to generate a dossier preview."
            : "No contracts match the selected date range."
        }
        emptyAction={
          <Button asChild variant="secondary">
            <Link to={reportType === "case_dossier" ? "/cases" : "/contracts"}>
              {reportType === "case_dossier" ? "Open cases" : "Open contracts"}
            </Link>
          </Button>
        }
      >
        {reportType === "intelligence_summary" && intelOverview && dataStats && (
          <div className="space-y-6">
            <div className="border-t-2 border-ink pt-4 flex flex-wrap justify-between gap-4">
              <div>
                <h2 className="font-serif text-xl font-medium text-ink">
                  Entity resolution grouped counts
                </h2>
                <p className="text-sm text-slate">
                  Generated {formatDate(intelOverview.generated_at)} across{" "}
                  {formatCount(intelOverview.dataset_rows)} bidder rows.
                </p>
              </div>
              <span className="text-xs text-slate">
                Data version: {dataStats.data_version}
              </span>
            </div>

            <div className="h-56 w-full border border-line bg-panel p-4">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={resolutionChartData} margin={{ top: 10, right: 20, left: 20, bottom: 5 }}>
                  <XAxis dataKey="name" stroke="var(--slate)" tick={{ fill: "var(--ink)", fontSize: 13 }} />
                  <YAxis
                    stroke="var(--slate)"
                    tick={{ fill: "var(--slate)", fontSize: 12 }}
                    tickFormatter={(v: number) => formatCount(v)}
                  />
                  <RechartsTooltip
                    formatter={(value: number) => [formatCount(value), "Records"]}
                    contentStyle={{
                      backgroundColor: "var(--panel)",
                      borderColor: "var(--ink)",
                      borderRadius: 0,
                      color: "var(--ink)",
                    }}
                  />
                  <Bar
                    dataKey="count"
                    animationDuration={400}
                    isAnimationActive={!reducedMotion}
                  >
                    {resolutionChartData.map((item) => (
                      <Cell
                        key={item.name}
                        fill={
                          item.name === "Resolved"
                            ? "var(--teal)"
                            : item.name === "Needs review"
                              ? "var(--review)"
                              : "var(--slate)"
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <DataTable columns={datasetColumns} rows={dataStats.datasets} />
          </div>
        )}

        {reportType === "contract_health" && contractHealth && (
          <div className="space-y-6 border-t-2 border-ink pt-4">
            <div>
              <h2 className="font-serif text-xl font-medium text-ink">
                Post-award contract health preview
              </h2>
              <p className="text-xs text-slate">
                Note: aggregate KPIs from <code>/api/v1/contracts/analytics/health</code> reflect all contracts (date-range filtering is applied client-side to listed contracts below).
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 border-b border-line pb-4">
              <div>
                <div className="text-xs text-slate">Total contracts</div>
                <div className="font-serif text-2xl font-medium text-ink tabular-nums">
                  {formatCount(contractHealth.total_contracts)}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate">Average health score</div>
                <div className="font-serif text-2xl font-medium text-ink tabular-nums">
                  {formatPercent(contractHealth.average_health_score)}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate">Current portfolio value</div>
                <div className="font-serif text-2xl font-medium text-ink tabular-nums">
                  {formatINR(contractHealth.total_current_value)}
                </div>
              </div>
            </div>

            {filteredContracts.length > 0 && (
              <ul className="divide-y divide-line border-t border-b border-line bg-panel">
                {filteredContracts.map((c) => (
                  <li key={c.id} className="p-3 text-sm flex items-center justify-between gap-4">
                    <div>
                      <div className="font-medium text-ink">{c.title}</div>
                      <div className="text-xs text-slate">
                        {c.contract_number} · {formatDate(c.start_date)}
                      </div>
                    </div>
                    <div className="tabular-nums text-ink">{formatINR(c.current_value)}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {reportType === "case_dossier" && dossier && (
          <div className="border-t-2 border-ink pt-4 space-y-3">
            <h2 className="font-serif text-xl font-medium text-ink">
              Vigilance dossier preview
            </h2>
            <pre className="overflow-x-auto border border-line bg-panel p-4 text-xs text-ink">
              {JSON.stringify(dossier, null, 2)}
            </pre>
          </div>
        )}
      </DataState>
    </div>
  );
};
