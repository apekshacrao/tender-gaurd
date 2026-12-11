// Owner: Vishal | Module: Bidder
import React from "react";

interface CartelSummaryStripProps {
  companyCount: number;
  alertCount: number;
}

export const CartelSummaryStrip: React.FC<CartelSummaryStripProps> = ({
  companyCount,
  alertCount,
}) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">Registered vendors</div>
        <div className="mt-1 font-serif text-2xl font-medium text-ink tabular-nums">{companyCount}</div>
      </div>
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">Active collusion alerts</div>
        <div className="mt-1 font-serif text-2xl font-medium text-alert tabular-nums">{alertCount}</div>
      </div>
    </div>
  );
};
