// Owner: Shared | Module: Reports
import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { Button } from "../../../shared/components/ui/button";
import { useReducedMotion } from "../../../shared/hooks/useReducedMotion";
import { apiClient } from "../../../shared/api/client";
import type {
  AuditEventDTO,
  ContractDTO,
  DataStatisticsDTO,
  DatasetStatDTO,
  IntelligenceOverviewDTO,
  InvestigationCaseDTO,
  PaginatedResponse,
  ProcurementHealthDTO,
  TenderDTO,
} from "../../../shared/types/contracts";
import { formatCount, formatDate, formatINR, formatPercent } from "../../../shared/utils/formatters";
import { reportsService } from "../services/reportsService";

type ReportType =
  | "official_tender_pdf"
  | "intelligence_summary"
  | "contract_health"
  | "case_dossier"
  | "central_audit";

function formatDatasetLabel(raw: string): string {
  const spaced = raw.replace(/_/g, " ").trim();
  if (!spaced) return raw;
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export const ReportsPage: React.FC = () => {
  const reducedMotion = useReducedMotion();
  const [reportType, setReportType] = useState<ReportType>("official_tender_pdf");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [tendersList, setTendersList] = useState<TenderDTO[]>([]);
  const [selectedTenderId, setSelectedTenderId] = useState("");
  const [pdfBlob, setPdfBlob] = useState<Blob | null>(null);
  const [pdfPreviewUrl, setPdfPreviewUrl] = useState<string | null>(null);
  const [pdfFilename, setPdfFilename] = useState("tenderguard-report.pdf");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [intelOverview, setIntelOverview] = useState<IntelligenceOverviewDTO | null>(null);
  const [dataStats, setDataStats] = useState<DataStatisticsDTO | null>(null);
  const [contractHealth, setContractHealth] = useState<ProcurementHealthDTO | null>(null);
  const [contracts, setContracts] = useState<ContractDTO[]>([]);
  const [cases, setCases] = useState<InvestigationCaseDTO[]>([]);
  const [dossier, setDossier] = useState<Record<string, unknown> | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEventDTO[]>([]);

  const [exportNote, setExportNote] = useState<string | null>(null);

  const loadPreview = useCallback(async () => {
    setLoading(true);
    setError(null);
    setExportNote(null);
    try {
      if (reportType === "official_tender_pdf") {
        let tid = selectedTenderId;
        if (tendersList.length === 0) {
          const tRes = await apiClient.get<PaginatedResponse<TenderDTO>>("/tenders/?page=1&page_size=50");
          setTendersList(tRes.items);
          tid = tid || tRes.items[0]?.id || "";
          if (tid) setSelectedTenderId(tid);
        }
        if (tid) {
          const apiBase = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
          const resp = await fetch(`${apiBase}/tenders/${encodeURIComponent(tid)}/report/pdf?disposition=inline`);
          if (!resp.ok) {
            throw new Error(`PDF generation failed (HTTP ${resp.status})`);
          }
          const blob = await resp.blob();
          const matchedTender = tendersList.find((t) => t.id === tid);
          setPdfFilename(`${matchedTender?.reference_code ?? tid}-tenderguard-report.pdf`);
          setPdfBlob(blob);
          setPdfPreviewUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return URL.createObjectURL(blob);
          });
        } else {
          setPdfBlob(null);
          setPdfPreviewUrl(null);
        }
      } else if (reportType === "intelligence_summary") {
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
      } else if (reportType === "central_audit") {
        const auditRes = await apiClient.get<PaginatedResponse<AuditEventDTO>>(
          "/audit/events?page=1&page_size=50"
        );
        setAuditEvents(auditRes.items);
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
  }, [reportType, selectedCaseId, selectedTenderId, tendersList]);

  useEffect(() => {
    loadPreview();
  }, [loadPreview]);

  const handleDownloadPdf = async () => {
    let blobToSave = pdfBlob;
    let nameToSave = pdfFilename;
    if (!blobToSave && selectedTenderId) {
      const apiBase = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";
      const resp = await fetch(`${apiBase}/tenders/${encodeURIComponent(selectedTenderId)}/report/pdf?disposition=inline`);
      if (!resp.ok) {
        setError(`PDF download failed (HTTP ${resp.status})`);
        return;
      }
      blobToSave = await resp.blob();
      setPdfBlob(blobToSave);
      setPdfPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(blobToSave!);
      });
    }
    if (!blobToSave) return;
    const url = URL.createObjectURL(blobToSave);
    const a = document.createElement("a");
    a.href = url;
    a.download = nameToSave;
    a.click();
    URL.revokeObjectURL(url);
    setExportNote(`Downloaded ${nameToSave} (${blobToSave.size.toLocaleString()} bytes) — identical to previewed PDF.`);
  };

  const triggerDownload = (filename: string, mimeType: string, content: string) => {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportJson = () => {
    const payload =
      reportType === "intelligence_summary"
        ? { intelOverview, datasets: nonZeroDatasets }
        : reportType === "contract_health"
          ? { contractHealth, contracts: filteredContracts }
          : reportType === "central_audit"
            ? { auditEvents }
            : { dossier };
    const filename = `tenderguard-${reportType}-${new Date().toISOString().slice(0, 10)}.json`;
    triggerDownload(filename, "application/json;charset=utf-8", JSON.stringify(payload, null, 2));
    setExportNote(`Downloaded ${filename} from live preview data.`);
  };

  const handleExportCsv = () => {
    const escapeCsv = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    let csv = "";
    if (reportType === "intelligence_summary") {
      csv = ["Dataset,Layer,Record Count,Available"]
        .concat(
          nonZeroDatasets.map((d) =>
            [escapeCsv(formatDatasetLabel(d.name)), escapeCsv(d.layer), d.record_count, d.available].join(",")
          )
        )
        .join("\n");
    } else if (reportType === "contract_health") {
      csv = ["Contract Number,Title,Original Value,Current Value,Health Score,Status,Start Date"]
        .concat(
          filteredContracts.map((c) =>
            [
              escapeCsv(c.contract_number),
              escapeCsv(c.title),
              c.original_value,
              c.current_value,
              c.health_score,
              escapeCsv(c.status),
              escapeCsv(c.start_date),
            ].join(",")
          )
        )
        .join("\n");
    } else if (reportType === "central_audit") {
      csv = ["Timestamp,Action,Entity Type,Entity ID,Previous State,New State,Reason"]
        .concat(
          auditEvents.map((ev) =>
            [
              escapeCsv(ev.created_at),
              escapeCsv(ev.action),
              escapeCsv(ev.entity_type),
              escapeCsv(ev.entity_id),
              escapeCsv(ev.previous_state ?? ""),
              escapeCsv(ev.new_state ?? ""),
              escapeCsv(ev.reason ?? ""),
            ].join(",")
          )
        )
        .join("\n");
    } else {
      csv = ["Case Dossier Field,Value"]
        .concat(Object.entries(dossier ?? {}).map(([k, v]) => `${escapeCsv(k)},${escapeCsv(JSON.stringify(v))}`))
        .join("\n");
    }
    const filename = `tenderguard-${reportType}-${new Date().toISOString().slice(0, 10)}.csv`;
    triggerDownload(filename, "text/csv;charset=utf-8", csv);
    setExportNote(`Downloaded ${filename} from live preview data.`);
  };

  const filteredContracts = contracts.filter((c) => {
    const t = new Date(c.start_date).getTime();
    if (dateFrom && t < new Date(dateFrom).getTime()) return false;
    if (dateTo && t > new Date(`${dateTo}T23:59:59`).getTime()) return false;
    return true;
  });

  const resolutionChartData = intelOverview
    ? [
        {
          name: "Resolved",
          count: intelOverview.entity_resolution_breakdown.resolved ?? 0,
          plotCount: Math.max(1, intelOverview.entity_resolution_breakdown.resolved ?? 0),
        },
        {
          name: "Needs review",
          count: intelOverview.entity_resolution_breakdown.needs_review ?? 0,
          plotCount: Math.max(1, intelOverview.entity_resolution_breakdown.needs_review ?? 0),
        },
        {
          name: "Unresolved",
          count: intelOverview.entity_resolution_breakdown.unresolved ?? 0,
          plotCount: Math.max(1, intelOverview.entity_resolution_breakdown.unresolved ?? 0),
        },
      ]
    : [];

  const nonZeroDatasets = (dataStats?.datasets ?? []).filter((d) => d.record_count > 0);

  const datasetColumns: DataTableColumn<DatasetStatDTO>[] = [
    {
      key: "name",
      header: "Dataset",
      render: (row) => <span className="font-medium text-ink">{formatDatasetLabel(row.name)}</span>,
    },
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
    ((reportType === "official_tender_pdf" && !pdfPreviewUrl) ||
      (reportType === "contract_health" && filteredContracts.length === 0 && (contractHealth?.total_contracts ?? 0) === 0) ||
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
              <option value="official_tender_pdf">Official Procurement Vigilance Report (A4 PDF)</option>
              <option value="intelligence_summary">Dataset &amp; bidder intelligence summary</option>
              <option value="contract_health">Post-award contract health summary</option>
              <option value="case_dossier">Investigation case vigilance dossier</option>
              <option value="central_audit">Central procurement audit trail</option>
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

        {reportType === "official_tender_pdf" && tendersList.length > 0 && (
          <label className="block text-sm text-ink max-w-xl">
            Select tender for consolidated A4 PDF report
            <select
              value={selectedTenderId}
              onChange={(e) => setSelectedTenderId(e.target.value)}
              className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            >
              {tendersList.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.reference_code} — {t.title} ({t.department})
                </option>
              ))}
            </select>
          </label>
        )}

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
            Preview Report
          </Button>
          {reportType === "official_tender_pdf" ? (
            <Button variant="primary" disabled={loading || !selectedTenderId} onClick={handleDownloadPdf}>
              Download PDF
            </Button>
          ) : (
            <>
              <Button variant="primary" disabled={loading} onClick={handleExportCsv}>
                Export CSV
              </Button>
              <Button variant="secondary" disabled={loading} onClick={handleExportJson}>
                Export JSON
              </Button>
            </>
          )}
        </div>

        {exportNote && (
          <div role="status" className="border-t-2 border-b border-teal bg-paper p-3 text-sm text-ink">
            {exportNote}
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
          reportType === "official_tender_pdf"
            ? "No tenders exist yet to generate an A4 PDF report."
            : reportType === "case_dossier"
              ? "No investigation cases exist to generate a dossier preview."
              : "No contracts match the selected date range."
        }
        emptyAction={
          <Button asChild variant="secondary">
            <Link
              to={
                reportType === "official_tender_pdf"
                  ? "/tenders"
                  : reportType === "case_dossier"
                    ? "/cases"
                    : "/contracts"
              }
            >
              {reportType === "official_tender_pdf"
                ? "Open tenders"
                : reportType === "case_dossier"
                  ? "Open cases"
                  : "Open contracts"}
            </Link>
          </Button>
        }
      >
        {reportType === "official_tender_pdf" && pdfPreviewUrl && (
          <div className="tg-surface p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-semibold text-ink">
                Inline A4 PDF Preview — {pdfFilename}
              </div>
              <span className="text-xs text-slate">
                Identical bytes used for both Preview and Download
              </span>
            </div>
            <iframe
              src={pdfPreviewUrl}
              title="TenderGuard Official Procurement Vigilance Report (A4 PDF)"
              className="h-[780px] w-full rounded-[8px] border border-line bg-[#FFFFFF]"
            />
          </div>
        )}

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

            <div className="h-64 w-full border border-line bg-panel p-4">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={resolutionChartData} margin={{ top: 26, right: 20, left: 20, bottom: 5 }}>
                  <XAxis dataKey="name" stroke="var(--slate)" tick={{ fill: "var(--ink)", fontSize: 13 }} />
                  <YAxis
                    scale="log"
                    domain={[1, "auto"]}
                    allowDataOverflow
                    stroke="var(--slate)"
                    tick={{ fill: "var(--slate)", fontSize: 12 }}
                    tickFormatter={(v: number) => formatCount(v)}
                  />
                  <RechartsTooltip
                    formatter={(_value: number, _name: string, props: { payload?: { count?: number } }) => [
                      formatCount(props?.payload?.count ?? 0),
                      "Records",
                    ]}
                    contentStyle={{
                      backgroundColor: "var(--panel)",
                      borderColor: "var(--ink)",
                      borderRadius: 0,
                      color: "var(--ink)",
                    }}
                  />
                  <Bar
                    dataKey="plotCount"
                    animationDuration={400}
                    isAnimationActive={!reducedMotion}
                  >
                    <LabelList
                      dataKey="count"
                      position="top"
                      formatter={(value: number) => formatCount(value)}
                      style={{ fill: "var(--ink)", fontSize: 12, fontWeight: 500 }}
                    />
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

            <DataTable columns={datasetColumns} rows={nonZeroDatasets} />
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

        {reportType === "central_audit" && (
          <div className="border-t-2 border-ink pt-4 space-y-3">
            <h2 className="font-serif text-xl font-medium text-ink">
              Central procurement audit trail ({auditEvents.length})
            </h2>
            {auditEvents.length === 0 ? (
              <p className="text-sm text-slate">No audit events recorded yet.</p>
            ) : (
              <ul className="divide-y divide-line border-t border-b border-line bg-panel">
                {auditEvents.map((ev) => (
                  <li key={ev.id} className="p-3 text-sm space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-ink">{ev.action.replace(/_/g, " ")}</span>
                      <span className="text-xs text-slate">{formatDate(ev.created_at)}</span>
                    </div>
                    <div className="text-xs text-slate">
                      {ev.entity_type} · <span className="font-mono">{ev.entity_id}</span>
                      {ev.new_state ? ` · State: ${ev.previous_state ?? "—"} → ${ev.new_state}` : ""}
                    </div>
                    {ev.reason && <p className="text-xs text-ink">{ev.reason}</p>}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </DataState>
    </div>
  );
};
