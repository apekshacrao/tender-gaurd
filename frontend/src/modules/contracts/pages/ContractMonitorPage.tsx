// Owner: Apeksha | Module: Contracts
import React, { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CountUpValue } from "../../../shared/components/CountUpValue";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { SeverityDot } from "../../../shared/components/SeverityDot";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import { Button } from "../../../shared/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "../../../shared/components/ui/sheet";
import type {
  ContractAnalysisDTO,
  ContractChangeDTO,
  ContractDTO,
} from "../../../shared/types/contracts";
import { formatDate, formatINR, formatPercent } from "../../../shared/utils/formatters";
import { useContractsOverview } from "../hooks/useContractsOverview";
import { contractsService } from "../services/contractsService";

interface ContractRow extends ContractDTO {
  pctChange: number;
}

export const ContractMonitorPage: React.FC = () => {
  const { contracts, health, loading, error, reload } = useContractsOverview();
  const [sortKey, setSortKey] = useState<string>("pctChange");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const [selected, setSelected] = useState<ContractRow | null>(null);
  const [history, setHistory] = useState<ContractChangeDTO[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [analysis, setAnalysis] = useState<ContractAnalysisDTO | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  // Record amendment form
  const [changeType, setChangeType] = useState("cost_variation");
  const [changeDesc, setChangeDesc] = useState("");
  const [costDelta, setCostDelta] = useState("");
  const [approvedBy, setApprovedBy] = useState("");
  const [submittingChange, setSubmittingChange] = useState(false);
  const [changeError, setChangeError] = useState<string | null>(null);

  const rows: ContractRow[] = useMemo(() => {
    const mapped = contracts.map((c) => {
      const orig = Number(c.original_value);
      const curr = Number(c.current_value);
      const pctChange = orig > 0 ? ((curr - orig) / orig) * 100 : 0;
      return { ...c, pctChange };
    });

    return [...mapped].sort((a, b) => {
      let diff = 0;
      if (sortKey === "pctChange") diff = a.pctChange - b.pctChange;
      else if (sortKey === "current_value") diff = Number(a.current_value) - Number(b.current_value);
      else if (sortKey === "health_score") diff = a.health_score - b.health_score;
      return sortDir === "asc" ? diff : -diff;
    });
  }, [contracts, sortKey, sortDir]);

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  const openContractLog = async (row: ContractRow) => {
    setSelected(row);
    setHistory([]);
    setAnalysis(null);
    setChangeError(null);
    setHistoryLoading(true);
    try {
      const items = await contractsService.getHistory(row.id);
      setHistory(items);
    } catch (err) {
      setChangeError(err instanceof Error ? err.message : "Failed to load amendment history");
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleAnalyze = async () => {
    if (!selected) return;
    setAnalyzing(true);
    try {
      const res = await contractsService.analyze(selected.id);
      setAnalysis(res);
      reload();
    } catch (err) {
      setChangeError(err instanceof Error ? err.message : "Contract analysis failed");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleAddAmendment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSubmittingChange(true);
    setChangeError(null);
    try {
      await contractsService.addChange(selected.id, {
        change_type: changeType,
        description: changeDesc,
        cost_delta: Number(costDelta || 0),
        approved_by: approvedBy || undefined,
      });
      setChangeDesc("");
      setCostDelta("");
      setApprovedBy("");
      const updated = await contractsService.getHistory(selected.id);
      setHistory(updated);
      reload();
    } catch (err) {
      setChangeError(err instanceof Error ? err.message : "Failed to record amendment");
    } finally {
      setSubmittingChange(false);
    }
  };

  const columns: DataTableColumn<ContractRow>[] = [
    {
      key: "contract_number",
      header: "Contract #",
      render: (row) => <span className="font-mono text-xs text-slate">{row.contract_number}</span>,
    },
    {
      key: "title",
      header: "Title",
      render: (row) => <span className="font-medium text-ink">{row.title}</span>,
    },
    {
      key: "original_value",
      header: "Original value",
      align: "right",
      render: (row) => formatINR(row.original_value),
    },
    {
      key: "current_value",
      header: "Current value",
      align: "right",
      sortable: true,
      render: (row) => formatINR(row.current_value),
    },
    {
      key: "pctChange",
      header: "Change",
      align: "right",
      sortable: true,
      render: (row) => (
        <span
          className={
            row.pctChange > 15
              ? "font-medium text-alert"
              : row.pctChange > 5
                ? "font-medium text-review"
                : "text-ink"
          }
        >
          {formatPercent(row.pctChange, true)}
        </span>
      ),
    },
    {
      key: "health_score",
      header: "Health",
      align: "right",
      sortable: true,
      render: (row) => (
        <SeverityDot
          tone={row.health_score < 60 ? "high" : row.health_score < 85 ? "review" : "info"}
          label={formatPercent(row.health_score)}
        />
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
  ];

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Contracts</h1>
          <p className="mt-2 text-base text-slate">
            Track post-award changes, sort by value escalation, and inspect each contract's amendment log.
          </p>
        </div>
        <Button asChild variant="primary">
          <Link to="/reports">Prepare audit reports</Link>
        </Button>
      </header>

      {/* Portfolio summary strip */}
      <section className="grid grid-cols-1 gap-6 sm:grid-cols-3 border-b border-line pb-6">
        <div className="border-t-2 border-ink pt-3">
          <div className="text-sm text-slate">Active contracts</div>
          <div className="mt-1 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? "—" : <CountUpValue value={health?.active_contracts ?? 0} />}
          </div>
        </div>
        <div className="border-t-2 border-ink pt-3">
          <div className="text-sm text-slate">High-risk contracts</div>
          <div className="mt-1 font-serif text-3xl font-medium text-alert tabular-nums">
            {loading ? "—" : <CountUpValue value={health?.high_risk_contracts ?? 0} />}
          </div>
        </div>
        <div className="border-t-2 border-ink pt-3">
          <div className="text-sm text-slate">Total current value</div>
          <div className="mt-1 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? "—" : formatINR(health?.total_current_value ?? "0")}
          </div>
        </div>
      </section>

      <DataState
        loading={loading}
        error={error}
        isEmpty={!loading && !error && rows.length === 0}
        onRetry={reload}
        emptyMessage="No awarded contracts have been registered yet. Once a tender is awarded, its contract amendments appear here."
        emptyAction={
          <Button asChild variant="secondary">
            <Link to="/tenders">Review active tenders</Link>
          </Button>
        }
      >
        <DataTable
          columns={columns}
          rows={rows}
          sortKey={sortKey}
          sortDirection={sortDir}
          onSort={handleSort}
          onRowClick={openContractLog}
        />
      </DataState>

      {/* Amendment Log Sheet */}
      <Sheet open={Boolean(selected)} onOpenChange={(open) => !open && setSelected(null)}>
        <SheetContent side="right" className="w-full max-w-xl bg-panel">
          {selected && (
            <div className="space-y-6 pt-2">
              <div className="border-b-2 border-ink pb-4">
                <div className="text-xs font-mono text-slate">{selected.contract_number}</div>
                <SheetTitle className="mt-1 font-serif text-2xl font-medium text-ink">
                  {selected.title}
                </SheetTitle>
                <SheetDescription className="mt-1 text-sm text-slate tabular-nums">
                  Original {formatINR(selected.original_value)} → Current{" "}
                  {formatINR(selected.current_value)} ({formatPercent(selected.pctChange, true)})
                </SheetDescription>
              </div>

              {changeError && (
                <p role="alert" className="border border-alert bg-paper p-3 text-sm text-alert">
                  {changeError}
                </p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <Button variant="primary" loading={analyzing} onClick={handleAnalyze}>
                  Run anomaly check
                </Button>
                <span className="text-xs text-slate tabular-nums">
                  Started {formatDate(selected.start_date)}
                </span>
              </div>

              {analysis && (
                <div className="border border-line bg-paper p-4 space-y-2">
                  <div className="text-sm font-medium text-ink tabular-nums">
                    Health score {formatPercent(analysis.health_score)} · Cost overrun{" "}
                    {formatPercent(analysis.cost_overrun_pct, true)}
                  </div>
                  {analysis.findings.length === 0 ? (
                    <p className="text-sm text-slate">No post-award anomalies flagged.</p>
                  ) : (
                    <ul className="list-disc pl-5 text-sm text-ink space-y-1">
                      {analysis.findings.map((f, idx) => (
                        <li key={idx}>{f}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              <section className="space-y-3 border-t border-line pt-4">
                <h3 className="font-serif text-lg font-medium text-ink">
                  Amendment log ({history.length})
                </h3>
                {historyLoading ? (
                  <p className="text-sm text-slate">Loading amendment history...</p>
                ) : history.length === 0 ? (
                  <p className="text-sm text-slate">No contract amendments recorded yet.</p>
                ) : (
                  <ul className="divide-y divide-line border-t border-b border-line bg-paper">
                    {history.map((item) => (
                      <li key={item.id} className="p-3 text-sm space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <SeverityDot
                            tone={item.risk_flagged ? "high" : "info"}
                            label={item.change_type.replace(/_/g, " ")}
                          />
                          <span className="tabular-nums font-medium text-ink">
                            {formatINR(item.cost_delta)}
                          </span>
                        </div>
                        <p className="text-slate">{item.description}</p>
                        <div className="text-xs text-slate">
                          {formatDate(item.created_at)}
                          {item.approved_by ? ` · Approved by ${item.approved_by}` : ""}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <form onSubmit={handleAddAmendment} className="border-t border-line pt-4 space-y-3">
                <h3 className="font-serif text-base font-medium text-ink">Record amendment</h3>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    required
                    value={changeType}
                    onChange={(e) => setChangeType(e.target.value)}
                    placeholder="Change type"
                    className="border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                  <input
                    type="number"
                    step="0.01"
                    value={costDelta}
                    onChange={(e) => setCostDelta(e.target.value)}
                    placeholder="Cost delta (INR)"
                    className="border border-ink bg-paper px-3 py-2 text-sm text-ink tabular-nums tg-focus-ring"
                  />
                </div>
                <input
                  value={approvedBy}
                  onChange={(e) => setApprovedBy(e.target.value)}
                  placeholder="Approved by (optional)"
                  className="w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
                <textarea
                  required
                  rows={2}
                  value={changeDesc}
                  onChange={(e) => setChangeDesc(e.target.value)}
                  placeholder="Amendment justification"
                  className="w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
                <Button type="submit" variant="secondary" loading={submittingChange}>
                  Save amendment
                </Button>
              </form>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
};
