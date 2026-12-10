// Owner: Sushanth | Module: Investigation
import { useEffect, useState } from "react";
import type { InvestigationCaseDTO } from "../../../shared/types/contracts";
import { investigationService } from "../services/investigationService";

export function useInvestigationCases() {
  const [cases, setCases] = useState<InvestigationCaseDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    investigationService
      .listCases()
      .then((res) => setCases(res.items))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return { cases, loading, error };
}
