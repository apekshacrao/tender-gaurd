// Owner: Vishal | Module: Bidder
import { useEffect, useState } from "react";
import type { BidderAlertDTO, CompanyDTO } from "../../../shared/types/contracts";
import { bidderService } from "../services/bidderService";

export function useBidderOverview() {
  const [companies, setCompanies] = useState<CompanyDTO[]>([]);
  const [alerts, setAlerts] = useState<BidderAlertDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([bidderService.listCompanies(), bidderService.listAlerts()])
      .then(([companyRes, alertRes]) => {
        setCompanies(companyRes.items);
        setAlerts(alertRes.items);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return { companies, alerts, loading, error };
}
