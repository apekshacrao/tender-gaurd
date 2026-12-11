// Owner: Sushanth | Module: Investigation
import React from "react";

interface CasePriorityStatsProps {
  openCount: number;
  totalCount: number;
}

export const CasePriorityStats: React.FC<CasePriorityStatsProps> = ({ openCount, totalCount }) => {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">Total cases</div>
        <div className="mt-1 font-serif text-2xl font-medium text-ink tabular-nums">{totalCount}</div>
      </div>
      <div className="border-t-2 border-ink bg-panel p-4">
        <div className="text-xs text-slate">Open investigations</div>
        <div className="mt-1 font-serif text-2xl font-medium text-review tabular-nums">{openCount}</div>
      </div>
    </div>
  );
};
