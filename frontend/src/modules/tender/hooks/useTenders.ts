// Owner: Chinmay | Module: Tender
import { useCallback, useEffect, useState } from "react";
import type { TenderDTO } from "../../../shared/types/contracts";
import { tenderService } from "../services/tenderService";

export function useTenders() {
  const [tenders, setTenders] = useState<TenderDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    tenderService
      .list()
      .then((res) => setTenders(res.items))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  return { tenders, loading, error, reload };
}
