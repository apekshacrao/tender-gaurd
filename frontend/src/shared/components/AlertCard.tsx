// Owner: Shared | Module: Frontend Components
import React from "react";
import { StatusBadge } from "./StatusBadge";

interface AlertCardProps {
  title: string;
  severity: string;
  riskScore: number;
  status: string;
  summary: string;
  meta?: string;
}

export const AlertCard: React.FC<AlertCardProps> = ({
  title,
  severity,
  riskScore,
  status,
  summary,
  meta,
}) => {
  const borderClass =
    severity === "critical" || severity === "high"
      ? "border-rose-800/70 bg-rose-950/20"
      : "border-amber-800/60 bg-amber-950/15";

  return (
    <div className={`rounded-xl border p-4 ${borderClass}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
          {meta && <p className="mt-0.5 text-xs text-slate-400">{meta}</p>}
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-md bg-slate-900 px-2 py-0.5 text-xs font-semibold text-slate-200">
            Risk {riskScore.toFixed(0)}
          </span>
          <StatusBadge status={status} />
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-300">{summary}</p>
    </div>
  );
};
