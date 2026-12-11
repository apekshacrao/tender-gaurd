// Owner: Shared | Module: Frontend Components
import React from "react";
import { SeverityDot, type SeverityTone } from "./SeverityDot";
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
  const tone: SeverityTone =
    severity === "critical" || severity === "high"
      ? "high"
      : severity === "medium" || severity === "moderate"
        ? "review"
        : "info";

  return (
    <div className="border-t border-b border-line bg-panel p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="mt-1.5">
            <SeverityDot tone={tone} />
          </div>
          <div>
            <h3 className="font-serif text-base font-medium text-ink">{title}</h3>
            {meta && <p className="mt-0.5 text-xs text-slate">{meta}</p>}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="border border-line bg-paper px-2 py-0.5 text-xs font-medium text-ink tabular-nums">
            Score {riskScore.toFixed(0)}
          </span>
          <StatusBadge status={status} />
        </div>
      </div>
      <p className="mt-2 text-sm text-slate">{summary}</p>
    </div>
  );
};
