// Owner: Shared | Module: Frontend Routing
import React from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { BidderAnalysisPage } from "../modules/bidder";
import { ContractMonitorPage } from "../modules/contracts";
import { InvestigationDashboardPage } from "../modules/investigation";
import { TenderListPage } from "../modules/tender";
import { DashboardLayout } from "../shared/layouts/DashboardLayout";

export const AppRoutes: React.FC = () => {
  return (
    <Routes>
      <Route element={<DashboardLayout />}>
        <Route path="/" element={<Navigate to="/tenders" replace />} />
        <Route path="/tenders" element={<TenderListPage />} />
        <Route path="/bidders" element={<BidderAnalysisPage />} />
        <Route path="/investigations" element={<InvestigationDashboardPage />} />
        <Route path="/contracts" element={<ContractMonitorPage />} />
      </Route>
    </Routes>
  );
};
