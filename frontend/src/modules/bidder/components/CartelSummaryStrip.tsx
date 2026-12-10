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
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">Registered Vendors</div>
        <div className="mt-1 text-2xl font-bold text-white">{companyCount}</div>
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">Active Collusion Alerts</div>
        <div className="mt-1 text-2xl font-bold text-rose-400">{alertCount}</div>
      </div>
    </div>
  );
};
