// Owner: Sushanth | Module: Investigation
import React from "react";

interface CasePriorityStatsProps {
  openCount: number;
  totalCount: number;
}

export const CasePriorityStats: React.FC<CasePriorityStatsProps> = ({ openCount, totalCount }) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">Total Cases</div>
        <div className="mt-1 text-2xl font-bold text-white">{totalCount}</div>
      </div>
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="text-xs text-slate-400">Active / Open Investigations</div>
        <div className="mt-1 text-2xl font-bold text-amber-400">{openCount}</div>
      </div>
    </div>
  );
};
