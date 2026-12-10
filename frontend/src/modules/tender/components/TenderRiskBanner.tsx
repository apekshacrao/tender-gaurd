// Owner: Chinmay | Module: Tender
import React from "react";

interface TenderRiskBannerProps {
  totalTenders: number;
}

export const TenderRiskBanner: React.FC<TenderRiskBannerProps> = ({ totalTenders }) => {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex items-center justify-between">
      <div>
        <h2 className="text-sm font-semibold text-white">Tender Clause & Price Screening</h2>
        <p className="text-xs text-slate-400">
          Automated PyMuPDF extraction, brand lock-in checks, and baseline price deviations.
        </p>
      </div>
      <div className="text-right">
        <div className="text-xl font-bold text-emerald-400">{totalTenders}</div>
        <div className="text-[11px] text-slate-400">Tracked Tenders</div>
      </div>
    </div>
  );
};
