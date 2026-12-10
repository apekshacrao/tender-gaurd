// Owner: Chinmay | Module: Tender
import React from "react";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import type { TenderDTO } from "../../../shared/types/contracts";
import { TenderRiskBanner } from "../components/TenderRiskBanner";
import { useTenders } from "../hooks/useTenders";

const columns: DataTableColumn<TenderDTO>[] = [
  { key: "ref", header: "Reference", render: (row) => <span className="font-mono text-xs">{row.reference_code}</span> },
  { key: "title", header: "Title", render: (row) => <span className="font-medium text-white">{row.title}</span> },
  { key: "dept", header: "Department", render: (row) => row.department },
  {
    key: "budget",
    header: "Budget",
    render: (row) => `${row.currency} ${Number(row.estimated_budget).toLocaleString()}`,
  },
  {
    key: "status",
    header: "Status",
    render: (row) => <StatusBadge status={row.publication_status} />,
  },
];

export const TenderListPage: React.FC = () => {
  const { tenders, loading, error } = useTenders();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Tenders</h1>
        <p className="text-sm text-slate-400">Module Owner: Chinmay — Tender Intelligence</p>
      </div>

      <TenderRiskBanner totalTenders={tenders.length} />

      {error && (
        <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 px-4 py-3 text-sm text-amber-200">
          API unavailable ({error}). Start the FastAPI backend to load live tender records.
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-400">Loading tenders...</div>
      ) : (
        <DataTable columns={columns} rows={tenders} emptyMessage="No tenders created yet." />
      )}
    </div>
  );
};
