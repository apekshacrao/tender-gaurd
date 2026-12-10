// Owner: Apeksha | Module: Contracts
import { useEffect, useState } from "react";
import type { ContractDTO, ProcurementHealthDTO } from "../../../shared/types/contracts";
import { contractsService } from "../services/contractsService";

export function useContractsOverview() {
  const [contracts, setContracts] = useState<ContractDTO[]>([]);
  const [health, setHealth] = useState<ProcurementHealthDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([contractsService.list(), contractsService.getHealth()])
      .then(([listRes, healthRes]) => {
        setContracts(listRes.items);
        setHealth(healthRes);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return { contracts, health, loading, error };
}
