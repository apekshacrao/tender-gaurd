// Owner: Apeksha | Module: Contracts
import React from "react";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import type { ContractDTO } from "../../../shared/types/contracts";
import { HealthMetricsGrid } from "../components/HealthMetricsGrid";
import { useContractsOverview } from "../hooks/useContractsOverview";

const contractColumns: DataTableColumn<ContractDTO>[] = [
  { key: "num", header: "Contract #", render: (row) => <span className="font-mono text-xs">{row.contract_number}</span> },
  { key: "title", header: "Title", render: (row) => <span className="font-medium text-white">{row.title}</span> },
  {
    key: "value",
    header: "Current Value",
    render: (row) => `${row.currency} ${Number(row.current_value).toLocaleString()}`,
  },
  {
    key: "health",
    header: "Health",
    render: (row) => (
      <span className={row.health_score < 60 ? "text-rose-400 font-semibold" : "text-emerald-400 font-semibold"}>
        {row.health_score.toFixed(1)}%
      </span>
    ),
  },
  { key: "status", header: "Status", render: (row) => <StatusBadge status={row.status} /> },
];

export const ContractMonitorPage: React.FC = () => {
  const { contracts, health, loading, error } = useContractsOverview();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Contracts & Procurement Health</h1>
        <p className="text-sm text-slate-400">Module Owner: Apeksha — Post-Award Monitoring & KPIs</p>
      </div>

      <HealthMetricsGrid health={health} />

      {error && (
        <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 px-4 py-3 text-sm text-amber-200">
          API unavailable ({error}). Start the FastAPI backend to load live contract health analytics.
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-400">Loading contracts...</div>
      ) : (
        <DataTable columns={contractColumns} rows={contracts} emptyMessage="No contracts registered yet." />
      )}
    </div>
  );
};
