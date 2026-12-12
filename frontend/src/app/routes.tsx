// Owner: Shared | Module: Frontend Routing
import React from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { BidderAnalysisPage } from "../modules/bidder";
import { LoginPage } from "../modules/auth/pages/LoginPage";
import { ContractMonitorPage } from "../modules/contracts";
import { InvestigationDashboardPage } from "../modules/investigation";
import { OverviewPage } from "../modules/overview";
import { ReportsPage } from "../modules/reports";
import { LiveBiddingPage, PreBidFiltrationPage, TenderListPage } from "../modules/tender";
import { DashboardLayout } from "../shared/layouts/DashboardLayout";

export const AppRoutes: React.FC = () => {
  return (
    <Routes>
      <Route element={<DashboardLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/tenders" element={<TenderListPage />} />
        <Route path="/tenders/:tenderId/prebid" element={<PreBidFiltrationPage />} />
        <Route path="/tenders/:tenderId/live" element={<LiveBiddingPage />} />
        <Route path="/bidders" element={<BidderAnalysisPage />} />
        <Route path="/network" element={<Navigate to="/bidders" replace />} />
        <Route path="/cases" element={<InvestigationDashboardPage />} />
        <Route path="/contracts" element={<ContractMonitorPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
};
