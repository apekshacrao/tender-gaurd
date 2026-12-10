// Owner: Vishal | Module: Bidder
import React from "react";
import { AlertCard } from "../../../shared/components/AlertCard";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import type { CompanyDTO } from "../../../shared/types/contracts";
import { CartelSummaryStrip } from "../components/CartelSummaryStrip";
import { useBidderOverview } from "../hooks/useBidderOverview";

const companyColumns: DataTableColumn<CompanyDTO>[] = [
  { key: "name", header: "Company", render: (row) => <span className="font-medium text-white">{row.name}</span> },
  { key: "reg", header: "Reg. Number", render: (row) => <span className="font-mono text-xs">{row.registration_number}</span> },
  { key: "directors", header: "Directors", render: (row) => row.director_names.join(", ") || "—" },
  { key: "status", header: "Verification", render: (row) => <StatusBadge status={row.verification_status} /> },
];

export const BidderAnalysisPage: React.FC = () => {
  const { companies, alerts, loading, error } = useBidderOverview();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Bidders & Cartel Detection</h1>
        <p className="text-sm text-slate-400">Module Owner: Vishal — NetworkX Relationship & Collusion Graph</p>
      </div>

      <CartelSummaryStrip companyCount={companies.length} alertCount={alerts.length} />

      {error && (
        <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 px-4 py-3 text-sm text-amber-200">
          API unavailable ({error}). Start the FastAPI backend to load bidder graphs and alerts.
        </div>
      )}

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-white">Recent Cartel & Bid Alerts</h2>
        {alerts.length === 0 ? (
          <p className="text-sm text-slate-400">No cartel alerts detected yet.</p>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {alerts.map((alert) => (
              <AlertCard
                key={alert.id}
                title={alert.alert_type.replace(/_/g, " ").toUpperCase()}
                severity={alert.severity}
                riskScore={alert.risk_score}
                status={alert.status}
                summary={alert.summary}
                meta={`Tender ${alert.tender_id.slice(0, 8)}`}
              />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-white">Registered Bidding Companies</h2>
        {loading ? (
          <div className="text-sm text-slate-400">Loading companies...</div>
        ) : (
          <DataTable columns={companyColumns} rows={companies} emptyMessage="No companies registered yet." />
        )}
      </section>
    </div>
  );
};
