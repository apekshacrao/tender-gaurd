// Owner: Apeksha | Module: Contracts
import React from "react";
import type { ProcurementHealthDTO } from "../../../shared/types/contracts";

interface HealthMetricsGridProps {
  health: ProcurementHealthDTO | null;
}

export const HealthMetricsGrid: React.FC<HealthMetricsGridProps> = ({ health }) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">Active contracts</div>
        <div className="mt-1 font-serif text-2xl font-medium text-ink tabular-nums">
          {health?.active_contracts ?? 0}
        </div>
      </div>
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">High-risk contracts</div>
        <div className="mt-1 font-serif text-2xl font-medium text-alert tabular-nums">
          {health?.high_risk_contracts ?? 0}
        </div>
      </div>
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">Average health score</div>
        <div className="mt-1 font-serif text-2xl font-medium text-teal tabular-nums">
          {health ? `${health.average_health_score.toFixed(1)}%` : "100%"}
        </div>
      </div>
    </div>
  );
};
