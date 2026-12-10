// Owner: Sushanth | Module: Investigation
import React from "react";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import type { InvestigationCaseDTO } from "../../../shared/types/contracts";
import { InvestigationStatus } from "../../../shared/types/enums";
import { CasePriorityStats } from "../components/CasePriorityStats";
import { useInvestigationCases } from "../hooks/useInvestigationCases";

const caseColumns: DataTableColumn<InvestigationCaseDTO>[] = [
  { key: "number", header: "Case #", render: (row) => <span className="font-mono text-xs">{row.case_number}</span> },
  { key: "title", header: "Title", render: (row) => <span className="font-medium text-white">{row.title}</span> },
  { key: "priority", header: "Priority", render: (row) => <span className="capitalize">{row.priority}</span> },
  { key: "status", header: "Status", render: (row) => <StatusBadge status={row.status} /> },
  {
    key: "opened",
    header: "Opened",
    render: (row) => new Date(row.opened_at).toLocaleDateString(),
  },
];

export const InvestigationDashboardPage: React.FC = () => {
  const { cases, loading, error } = useInvestigationCases();
  const activeCount = cases.filter(
    (c) => c.status !== InvestigationStatus.CLOSED && c.status !== InvestigationStatus.DISMISSED
  ).length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Investigations & Case Vault</h1>
        <p className="text-sm text-slate-400">Module Owner: Sushanth — Case Lifecycle, Evidence & Audit Logs</p>
      </div>

      <CasePriorityStats openCount={activeCount} totalCount={cases.length} />

      {error && (
        <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 px-4 py-3 text-sm text-amber-200">
          API unavailable ({error}). Start the FastAPI backend to load investigation cases.
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-400">Loading investigation cases...</div>
      ) : (
        <DataTable columns={caseColumns} rows={cases} emptyMessage="No investigation cases opened yet." />
      )}
    </div>
  );
};
