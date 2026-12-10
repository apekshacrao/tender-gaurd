// Owner: Apeksha | Module: Contracts
import React from "react";
import type { ProcurementHealthDTO } from "../../../shared/types/contracts";

interface HealthMetricsGridProps {
  health: ProcurementHealthDTO | null;
}

export const HealthMetricsGrid: React.FC<HealthMetricsGridProps> = ({ health }) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">Active Contracts</div>
        <div className="mt-1 text-2xl font-bold text-white">{health?.active_contracts ?? 0}</div>
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">High-Risk Contracts</div>
        <div className="mt-1 text-2xl font-bold text-rose-400">{health?.high_risk_contracts ?? 0}</div>
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">Average Health Score</div>
        <div className="mt-1 text-2xl font-bold text-emerald-400">
          {health ? `${health.average_health_score.toFixed(1)}%` : "100.0%"}
        </div>
      </div>
    </div>
  );
};
