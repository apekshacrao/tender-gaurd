// Owner: Chinmay | Module: Tender
import React from "react";

interface TenderRiskBannerProps {
  totalTenders: number;
}

export const TenderRiskBanner: React.FC<TenderRiskBannerProps> = ({ totalTenders }) => {
  return (
    <div className="border-t border-b border-line bg-panel p-4 flex items-center justify-between">
      <div>
        <h2 className="font-serif text-base font-medium text-ink">Tender clause and price screening</h2>
        <p className="text-xs text-slate">
          Document extraction, restrictive clause detection, and historical benchmark comparison.
        </p>
      </div>
      <div className="text-right">
        <div className="font-serif text-xl font-medium text-ink tabular-nums">{totalTenders}</div>
        <div className="text-xs text-slate">Tracked tenders</div>
      </div>
    </div>
  );
};
