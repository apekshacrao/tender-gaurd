// Owner: Apeksha | Module: Contracts
import React, { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Loader2, ShieldCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { apiClient } from "../../../shared/api/client";
import { CountUpValue } from "../../../shared/components/CountUpValue";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { SeverityDot } from "../../../shared/components/SeverityDot";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import { Button } from "../../../shared/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../../../shared/components/ui/dialog";
import { Skeleton } from "../../../shared/components/ui/skeleton";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "../../../shared/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../../shared/components/ui/tabs";
import type {
  CompanyDTO,
  ContractAnalysisDTO,
  ContractChangeDTO,
  ContractDTO,
  ContractPerformanceReportDTO,
  LiveBiddingStateDTO,
  PaginatedResponse,
  TenderDTO,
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
  const [activeTab, setActiveTab] = useState<"oversight" | "changes" | "submit">("oversight");
  const [history, setHistory] = useState<ContractChangeDTO[]>([]);
  const [perfReport, setPerfReport] = useState<ContractPerformanceReportDTO | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [decidingChangeId, setDecidingChangeId] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<ContractAnalysisDTO | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  // Register awarded contract form
  const [searchParams, setSearchParams] = useSearchParams();
  const [showCreate, setShowCreate] = useState(false);
  const [creatingContract, setCreatingContract] = useState(false);
  const [createContractError, setCreateContractError] = useState<string | null>(null);
  const [autoAwardBanner, setAutoAwardBanner] = useState<string | null>(null);
  const [availableTenders, setAvailableTenders] = useState<TenderDTO[]>([]);
  const [availableCompanies, setAvailableCompanies] = useState<CompanyDTO[]>([]);
  const [contractNumber, setContractNumber] = useState("");
  const [contractTitle, setContractTitle] = useState("");
  const [contractTenderId, setContractTenderId] = useState("");
  const [contractCompanyId, setContractCompanyId] = useState("");
  const [contractOriginalValue, setContractOriginalValue] = useState("");
  const [contractExpectedEndDate, setContractExpectedEndDate] = useState(() => {
    const d = new Date(Date.now() + 90 * 24 * 60 * 60 * 1000);
    return d.toISOString().slice(0, 10);
  });

  useEffect(() => {
    const tid = searchParams.get("tender_id");
    const autoAward = searchParams.get("auto_award") === "1";
    if (!tid || !autoAward) return;

    setShowCreate(true);
    Promise.allSettled([
      apiClient.get<LiveBiddingStateDTO>(`/tenders/${encodeURIComponent(tid)}/live-bidding`),
      apiClient.get<PaginatedResponse<TenderDTO>>("/tenders/?page=1&page_size=100"),
      apiClient.get<PaginatedResponse<CompanyDTO>>("/bidders/companies?page=1&page_size=100"),
    ]).then(([liveRes, tRes, cRes]) => {
      if (tRes.status === "fulfilled") setAvailableTenders(tRes.value.items);
      const companiesList = cRes.status === "fulfilled" ? cRes.value.items : [];
      setAvailableCompanies(companiesList);

      if (liveRes.status === "fulfilled") {
        const liveData = liveRes.value;
        const rep = liveData.live.final_report;
        setContractTenderId(liveData.tender.id);
        setContractTitle(liveData.tender.title);
        setContractNumber(`CTR-${liveData.tender.reference_code}-${Date.now().toString().slice(-4)}`);

        const chosen =
          rep?.winner_status === "flagged_winner" && rep.next_legit_candidate
            ? rep.next_legit_candidate
            : rep?.winner ?? rep?.leaderboard?.[0] ?? null;

        if (chosen) {
          setContractOriginalValue(String(Math.round(chosen.latest_bid)));
          const matchedComp = companiesList.find(
            (c) => c.name.toLowerCase() === chosen.company_name.toLowerCase()
          );
          if (matchedComp) {
            setContractCompanyId(matchedComp.id);
          }
          if (rep?.winner_status === "flagged_winner" && rep.next_legit_candidate) {
            setAutoAwardBanner(
              `L1 Winner (${rep.winner?.company_name}) was flagged by TenderGuard. Automatically selected next genuine bidder: ${chosen.company_name} (${formatINR(chosen.latest_bid)}).`
            );
          } else {
            setAutoAwardBanner(
              `Selected verified L1 winning bidder from live auction: ${chosen.company_name} (${formatINR(chosen.latest_bid)}).`
            );
          }
        }
      }
    });
  }, [searchParams]);

  useEffect(() => {
    if (!showCreate) return;
    Promise.allSettled([
      apiClient.get<PaginatedResponse<TenderDTO>>("/tenders/?page=1&page_size=100"),
      apiClient.get<PaginatedResponse<CompanyDTO>>("/bidders/companies?page=1&page_size=100"),
    ]).then(([tRes, cRes]) => {
      if (tRes.status === "fulfilled") {
        setAvailableTenders(tRes.value.items);
        if (!contractTenderId && tRes.value.items[0]?.id) {
          setContractTenderId(tRes.value.items[0].id);
        }
      }
      if (cRes.status === "fulfilled") {
        setAvailableCompanies(cRes.value.items);
        if (!contractCompanyId && cRes.value.items[0]?.id) {
          setContractCompanyId(cRes.value.items[0].id);
        }
      }
    });
  }, [showCreate, contractTenderId, contractCompanyId]);

  const handleCreateContract = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingContract(true);
    setCreateContractError(null);
    try {
      const created = await contractsService.create({
        contract_number: contractNumber.trim(),
        tender_id: contractTenderId.trim(),
        company_id: contractCompanyId.trim(),
        title: contractTitle.trim(),
        original_value: Number(contractOriginalValue),
        currency: "INR",
        expected_end_date: contractExpectedEndDate ? `${contractExpectedEndDate}T00:00:00Z` : undefined,
      });
      setContractNumber("");
      setContractTitle("");
      setContractOriginalValue("");
      setAutoAwardBanner(null);
      setShowCreate(false);
      if (searchParams.get("auto_award")) {
        setSearchParams({}, { replace: true });
      }
      reload();
      await openContractLog({ ...created, pctChange: 0 });
    } catch (err) {
      setCreateContractError(err instanceof Error ? err.message : "Failed to register contract");
    } finally {
      setCreatingContract(false);
    }
  };

  // Record post-award event / amendment form
  const [changeType, setChangeType] = useState("financial_variation");
  const [changeDesc, setChangeDesc] = useState("");
  const [costDelta, setCostDelta] = useState("");
  const [newEndDate, setNewEndDate] = useState("");
  const [requestedBy, setRequestedBy] = useState("");
  const [supportingDocName, setSupportingDocName] = useState("");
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
    setActiveTab("oversight");
    setHistory([]);
    setPerfReport(null);
    setAnalysis(null);
    setChangeError(null);
    setHistoryLoading(true);
    try {
      const [items, report, analyzed] = await Promise.all([
        contractsService.getHistory(row.id),
        contractsService.getPerformanceReport(row.id),
        contractsService.analyze(row.id),
      ]);
      setHistory(items);
      setPerfReport(report);
      setAnalysis(analyzed);
      setSelected((prev) =>
        prev && prev.id === row.id ? { ...prev, health_score: analyzed.health_score } : prev
      );
    } catch (err) {
      setChangeError(err instanceof Error ? err.message : "Failed to load post-award monitoring data");
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleChangeDecision = async (
    changeId: string,
    decision: "approved" | "rejected" | "escalated"
  ) => {
    if (!selected) return;
    setDecidingChangeId(changeId);
    setChangeError(null);
    try {
      await contractsService.decideChange(selected.id, changeId, {
        decision,
        reason: `Reviewer marked ${decision}`,
      });
      const [items, report, analyzed] = await Promise.all([
        contractsService.getHistory(selected.id),
        contractsService.getPerformanceReport(selected.id),
        contractsService.analyze(selected.id),
      ]);
      setHistory(items);
      setPerfReport(report);
      setAnalysis(analyzed);
      const orig = Number(selected.original_value);
      const curr = Number(report.current_approved_value);
      const nextPct = orig > 0 ? ((curr - orig) / orig) * 100 : 0;
      setSelected({
        ...selected,
        current_value: report.current_approved_value,
        expected_end_date: report.contract.expected_end_date,
        health_score: analyzed.health_score,
        pctChange: nextPct,
      });
      setActiveTab("oversight");
      reload();
    } catch (err) {
      setChangeError(err instanceof Error ? err.message : "Failed to record decision");
    } finally {
      setDecidingChangeId(null);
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
        new_end_date: newEndDate ? `${newEndDate}T00:00:00Z` : undefined,
        requested_by: requestedBy.trim() || undefined,
        approved_by: approvedBy.trim() || undefined,
        supporting_doc_name: supportingDocName.trim() || undefined,
      });
      setChangeDesc("");
      setCostDelta("");
      setNewEndDate("");
      setRequestedBy("");
      setSupportingDocName("");
      setApprovedBy("");
      const [updated, report, analyzed] = await Promise.all([
        contractsService.getHistory(selected.id),
        contractsService.getPerformanceReport(selected.id),
        contractsService.analyze(selected.id),
      ]);
      setHistory(updated);
      setPerfReport(report);
      setAnalysis(analyzed);
      setSelected((prev) =>
        prev ? { ...prev, health_score: analyzed.health_score } : prev
      );
      setActiveTab("changes");
      reload();
    } catch (err) {
      setChangeError(err instanceof Error ? err.message : "Failed to record post-award event");
    } finally {
      setSubmittingChange(false);
    }
  };

  const applyMonitoringPreset = (preset: "budget" | "deadline" | "scope") => {
    if (!selected) return;
    const orig = Number(selected.original_value) || 1000000;
    const baseEnd = selected.expected_end_date
      ? new Date(selected.expected_end_date)
      : new Date(Date.now() + 90 * 24 * 60 * 60 * 1000);
    if (preset === "budget") {
      setChangeType("financial_variation");
      setCostDelta(String(Math.round(orig * 0.18)));
      setNewEndDate("");
      setRequestedBy("Awarded Contractor Billing Desk");
      setSupportingDocName("RA-Bill-Variation-02.pdf");
      setChangeDesc("Post-award material & BOQ price escalation claim (+18% above awarded contract value)");
    } else if (preset === "deadline") {
      const extended = new Date(baseEnd.getTime() + 60 * 24 * 60 * 60 * 1000);
      setChangeType("deadline_extension");
      setCostDelta("0");
      setNewEndDate(extended.toISOString().slice(0, 10));
      setRequestedBy("Site Project Manager");
      setSupportingDocName("EOT-Request-Note.pdf");
      setChangeDesc("60-day completion deadline extension requested citing site clearance & supply delay");
    } else {
      setChangeType("scope_variation");
      setCostDelta(String(Math.round(orig * 0.12)));
      setNewEndDate("");
      setRequestedBy("Contractor Representative");
      setSupportingDocName("");
      setChangeDesc("Unscheduled auxiliary civil/electrical scope addition submitted without engineer annexure");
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
    {
      key: "actions",
      header: "Monitoring",
      align: "right",
      render: (row) => (
        <Button
          type="button"
          variant="secondary"
          onClick={(e) => {
            e.stopPropagation();
            void openContractLog(row);
          }}
        >
          Monitor post-award
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Contracts</h1>
          <p className="mt-2 text-base text-slate">
            Monitor awarded contracts for post-award cost escalation, deadline extensions, and contract modifications.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" onClick={() => setShowCreate(true)}>
            Register contract
          </Button>
          <Button asChild variant="secondary">
            <Link to="/reports">Prepare audit reports</Link>
          </Button>
        </div>
      </header>

      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Register awarded contract</DialogTitle>
            <DialogDescription>
              Link an awarded tender and winning supplier to begin post-award cost escalation and amendment tracking.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateContract} className="mt-4 space-y-4">
            {autoAwardBanner && (
              <div className="flex items-start gap-2.5 rounded-[6px] border border-teal/40 bg-[#F0FDFA] p-3 text-xs text-ink">
                <ShieldCheck className="h-4 w-4 text-teal shrink-0 mt-0.5" aria-hidden="true" />
                <span>{autoAwardBanner}</span>
              </div>
            )}
            {createContractError && (
              <p role="alert" className="rounded-[4px] border border-alert bg-[#FFF5F5] p-3 text-sm text-alert">
                {createContractError}
              </p>
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block text-sm font-medium text-ink">
                Contract number
                <input
                  required
                  value={contractNumber}
                  onChange={(e) => setContractNumber(e.target.value)}
                  placeholder="e.g. CTR-2026-001"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm font-medium text-ink">
                Contract title
                <input
                  required
                  value={contractTitle}
                  onChange={(e) => setContractTitle(e.target.value)}
                  placeholder="e.g. Solar Streetlight Annual Maintenance"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm font-medium text-ink">
                Awarded tender
                {availableTenders.length > 0 ? (
                  <select
                    required
                    value={contractTenderId}
                    onChange={(e) => setContractTenderId(e.target.value)}
                    className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  >
                    {availableTenders.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.reference_code} — {t.title}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    required
                    value={contractTenderId}
                    onChange={(e) => setContractTenderId(e.target.value)}
                    placeholder="e.g. 63485dad-317b-4ed1-966a-cd3f6e8cc5a1"
                    className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink font-mono tg-focus-ring"
                  />
                )}
              </label>
              <label className="block text-sm font-medium text-ink">
                Awarded supplier (Company)
                {availableCompanies.length > 0 ? (
                  <select
                    required
                    value={contractCompanyId}
                    onChange={(e) => setContractCompanyId(e.target.value)}
                    className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  >
                    {availableCompanies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.registration_number})
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    required
                    value={contractCompanyId}
                    onChange={(e) => setContractCompanyId(e.target.value)}
                    placeholder="e.g. 9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"
                    className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink font-mono tg-focus-ring"
                  />
                )}
              </label>
              <label className="block text-sm font-medium text-ink">
                Original value (INR)
                <input
                  required
                  type="number"
                  min="1"
                  step="0.01"
                  value={contractOriginalValue}
                  onChange={(e) => setContractOriginalValue(e.target.value)}
                  placeholder="e.g. 2500000 (₹25,00,000)"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm font-medium text-ink">
                Expected completion date
                <input
                  type="date"
                  value={contractExpectedEndDate}
                  onChange={(e) => setContractExpectedEndDate(e.target.value)}
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
            </div>
            <DialogFooter>
              <Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" loading={creatingContract}>
                Save contract
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Portfolio summary strip */}
      <section className="grid grid-cols-1 gap-5 sm:grid-cols-3 border-b border-line pb-6">
        <div className="tg-surface tg-border-teal tg-card-interactive border-l-4 border-l-teal p-4">
          <div className="text-sm text-slate">Active contracts</div>
          <div className="mt-1 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? <Skeleton className="mt-1 h-9 w-20" /> : <CountUpValue value={health?.active_contracts ?? 0} />}
          </div>
        </div>
        <div className="tg-surface tg-border-alert tg-card-interactive border-l-4 border-l-alert p-4">
          <div className="text-sm text-slate">High-risk contracts</div>
          <div className="mt-1 font-serif text-3xl font-medium text-alert tabular-nums">
            {loading ? <Skeleton className="mt-1 h-9 w-20" /> : <CountUpValue value={health?.high_risk_contracts ?? 0} />}
          </div>
        </div>
        <div className="tg-surface tg-border-ink tg-card-interactive border-l-4 border-l-ink p-4">
          <div className="text-sm text-slate">Total current value</div>
          <div className="mt-1 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? <Skeleton className="mt-1 h-9 w-28" /> : formatINR(health?.total_current_value ?? "0")}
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
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" onClick={() => setShowCreate(true)}>
              Register contract
            </Button>
            <Button asChild variant="secondary">
              <Link to="/tenders">Review active tenders</Link>
            </Button>
          </div>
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
                <p role="alert" className="rounded-[4px] border border-alert bg-[#FFF5F5] p-3 text-sm text-alert">
                  {changeError}
                </p>
              )}

              <div className="rounded-[6px] border border-ink bg-[#FFFFFF] p-3.5 shadow-sm space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate">
                    Oversight actions
                  </span>
                  <span className="text-xs text-slate tabular-nums">
                    Started {formatDate(selected.start_date)}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button variant="primary" loading={analyzing} onClick={handleAnalyze}>
                    Run anomaly check
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => setActiveTab("submit")}
                  >
                    + Log post-award event
                  </Button>
                  <Button asChild variant="secondary">
                    <Link
                      to={`/cases?create=1&source=contracts&tender_id=${encodeURIComponent(
                        selected.tender_id
                      )}&title=${encodeURIComponent(`Contract escalation: ${selected.title}`)}`}
                    >
                      Escalate to case
                    </Link>
                  </Button>
                </div>
              </div>

              <Tabs
                value={activeTab}
                onValueChange={(v) => setActiveTab(v as "oversight" | "changes" | "submit")}
                className="w-full"
              >
                <TabsList className="w-full justify-start">
                  <TabsTrigger value="oversight">Post-Award Monitor</TabsTrigger>
                  <TabsTrigger value="changes">
                    Change Requests ({history.length})
                  </TabsTrigger>
                  <TabsTrigger value="submit">Log Event</TabsTrigger>
                </TabsList>

                <TabsContent value="oversight" className="mt-4 space-y-4">
                  <div className="grid grid-cols-3 gap-2.5">
                    <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-3">
                      <div className="text-[11px] font-medium text-slate">Budget inflation</div>
                      <div
                        className={`mt-0.5 font-serif text-lg font-semibold tabular-nums ${
                          selected.pctChange > 15
                            ? "text-alert"
                            : selected.pctChange > 5
                              ? "text-review"
                              : "text-teal"
                        }`}
                      >
                        {formatPercent(selected.pctChange, true)}
                      </div>
                      <div className="text-[10px] text-slate">Threshold: 15%</div>
                    </div>
                    <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-3">
                      <div className="text-[11px] font-medium text-slate">Deadline adherence</div>
                      <div
                        className={`mt-0.5 font-serif text-lg font-semibold tabular-nums ${
                          (perfReport?.deadline_extensions_count ?? 0) >= 2
                            ? "text-alert"
                            : (perfReport?.deadline_extensions_count ?? 0) > 0
                              ? "text-review"
                              : "text-teal"
                        }`}
                      >
                        {perfReport?.deadline_extensions_count ?? 0} ext.
                      </div>
                      <div className="text-[10px] text-slate">
                        Due {selected.expected_end_date ? formatDate(selected.expected_end_date) : "Unset"}
                      </div>
                    </div>
                    <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-3">
                      <div className="text-[11px] font-medium text-slate">Modifications</div>
                      <div
                        className={`mt-0.5 font-serif text-lg font-semibold tabular-nums ${
                          history.length >= 3 ? "text-alert" : "text-ink"
                        }`}
                      >
                        {history.length} / 3
                      </div>
                      <div className="text-[10px] text-slate">Flagged at ≥3</div>
                    </div>
                  </div>

                  {((analysis && (analysis.findings.length > 0 || analysis.cost_overrun_pct > 15)) ||
                    (perfReport && (perfReport.oversight_alerts.length > 0 || perfReport.deadline_extensions_count > 0)) ||
                    selected.pctChange > 15) && (
                    <div className="rounded-[8px] border-2 border-alert bg-[#FEF2F2] p-4 space-y-2.5">
                      <div className="flex items-center gap-2 text-sm font-semibold text-alert">
                        <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                        Post-Award Authority Alert — Budget / Deadline Risk Detected
                      </div>
                      <p className="text-xs text-ink">
                        Post-award monitoring detected budget escalation ({formatPercent(selected.pctChange, true)}) or{" "}
                        {perfReport?.deadline_extensions_count ?? 0} deadline extension(s). Escalate with all collected proofs.
                      </p>
                      <div className="flex flex-wrap gap-2">
                        <Button asChild variant="destructive">
                          <Link
                            to={`/cases?create=1&source=contracts&tender_id=${encodeURIComponent(
                              selected.tender_id
                            )}&title=${encodeURIComponent(`Post-award escalation: ${selected.title}`)}`}
                          >
                            Alert Authorities (Create Case)
                          </Link>
                        </Button>
                        <Button asChild variant="secondary">
                          <Link to={`/reports?tender_id=${encodeURIComponent(selected.tender_id)}`}>
                            Open Official A4 Report
                          </Link>
                        </Button>
                      </div>
                    </div>
                  )}

                  {analysis && (
                    <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 space-y-2">
                      <div className="text-sm font-semibold text-ink tabular-nums">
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

                  {perfReport && (
                    <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 text-xs space-y-2">
                      <div className="font-semibold text-ink tabular-nums">
                        Cumulative approved variation: {formatINR(perfReport.cumulative_approved_variation)} (
                        {perfReport.cumulative_variation_pct}%) · Pending: {perfReport.pending_changes.length} · Approved:{" "}
                        {perfReport.approved_changes.length} · Rejected: {perfReport.rejected_changes.length}
                      </div>
                      {perfReport.oversight_alerts.length > 0 && (
                        <ul className="list-disc pl-4 text-review space-y-0.5">
                          {perfReport.oversight_alerts.map((al, i) => (
                            <li key={i}>{al}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  {!analysis && !perfReport && (
                    <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 text-sm text-slate">
                      Click <strong>Run anomaly check</strong> above to compute cost overrun and variation health metrics.
                    </div>
                  )}
                </TabsContent>

                <TabsContent value="changes" className="mt-4 space-y-3">
                  <h3 className="font-serif text-lg font-medium text-ink">
                    Amendment log ({history.length})
                  </h3>
                  {historyLoading ? (
                    <div className="space-y-2 py-1" aria-busy="true">
                      <div className="flex items-center gap-2 text-sm text-slate">
                        <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />
                        <span>Loading amendment history...</span>
                      </div>
                      <Skeleton className="h-12 w-full" />
                    </div>
                  ) : history.length === 0 ? (
                    <p className="text-sm text-slate">No contract amendments recorded yet.</p>
                  ) : (
                    <ul className="divide-y divide-line rounded-[6px] border border-line bg-[#FFFFFF]">
                      {history.map((item) => (
                        <li key={item.id} className="p-3.5 text-sm space-y-1.5">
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
                          <div className="text-xs text-slate flex flex-wrap items-center justify-between gap-2">
                            <span>
                              Status: <strong className="text-ink">{item.approval_status ?? "pending"}</strong> ·{" "}
                              {formatDate(item.created_at)}
                              {item.approved_by ? ` · By ${item.approved_by}` : ""}
                            </span>
                            {(item.approval_status ?? "pending") === "pending" && (
                              <span className="flex flex-wrap gap-1.5">
                                <button
                                  type="button"
                                  disabled={decidingChangeId === item.id}
                                  onClick={() => handleChangeDecision(item.id, "approved")}
                                  className="inline-flex items-center gap-1 cursor-pointer rounded-[6px] border border-teal bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-teal shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-teal hover:text-[#FFFFFF] hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                                >
                                  {decidingChangeId === item.id && <Loader2 className="h-3 w-3 animate-spin" />}
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  disabled={decidingChangeId === item.id}
                                  onClick={() => handleChangeDecision(item.id, "rejected")}
                                  className="cursor-pointer rounded-[6px] border border-alert bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-alert shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-alert hover:text-[#FFFFFF] hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                                >
                                  Reject
                                </button>
                                <button
                                  type="button"
                                  disabled={decidingChangeId === item.id}
                                  onClick={() => handleChangeDecision(item.id, "escalated")}
                                  className="cursor-pointer rounded-[6px] border border-review bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-ink shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-review hover:text-[#FFFFFF] hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                                >
                                  Escalate
                                </button>
                              </span>
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </TabsContent>

                <TabsContent value="submit" className="mt-4">
                  <form onSubmit={handleAddAmendment} className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 space-y-3">
                    <div className="space-y-1">
                      <h3 className="font-serif text-base font-medium text-ink">
                        Log post-award behaviour or variation
                      </h3>
                      <p className="text-xs text-slate">
                        Record billing variations, deadline slippage, or scope additions to feed the post-award AI monitor.
                      </p>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() => applyMonitoringPreset("budget")}
                        className="cursor-pointer rounded-[4px] border border-alert/50 bg-[#FFF5F5] px-2.5 py-1 text-[11px] font-medium text-alert hover:bg-[#FEE2E2]"
                      >
                        Preset: Budget Inflation (+18%)
                      </button>
                      <button
                        type="button"
                        onClick={() => applyMonitoringPreset("deadline")}
                        className="cursor-pointer rounded-[4px] border border-review/60 bg-[#FFFBEB] px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-[#FEF3C7]"
                      >
                        Preset: Deadline Slippage (+60d)
                      </button>
                      <button
                        type="button"
                        onClick={() => applyMonitoringPreset("scope")}
                        className="cursor-pointer rounded-[4px] border border-teal/50 bg-[#F0FDFA] px-2.5 py-1 text-[11px] font-medium text-teal hover:bg-[#CCFBF1]"
                      >
                        Preset: Undocumented Scope Creep
                      </button>
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <select
                        value={changeType}
                        onChange={(e) => setChangeType(e.target.value)}
                        className="rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      >
                        <option value="financial_variation">Financial variation (Budget inflation)</option>
                        <option value="deadline_extension">Deadline extension (Slippage)</option>
                        <option value="scope_variation">Scope variation</option>
                        <option value="other_amendment">Other amendment</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        value={costDelta}
                        onChange={(e) => setCostDelta(e.target.value)}
                        placeholder="Cost delta INR (e.g. 350000)"
                        className="rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tabular-nums tg-focus-ring"
                      />
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <label className="block text-xs text-slate">
                        Revised completion date (optional)
                        <input
                          type="date"
                          value={newEndDate}
                          onChange={(e) => setNewEndDate(e.target.value)}
                          className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                        />
                      </label>
                      <label className="block text-xs text-slate">
                        Supporting doc reference (optional)
                        <input
                          value={supportingDocName}
                          onChange={(e) => setSupportingDocName(e.target.value)}
                          placeholder="e.g. RA-Bill-03.pdf or EOT-Letter.pdf"
                          className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                        />
                      </label>
                    </div>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <input
                        value={requestedBy}
                        onChange={(e) => setRequestedBy(e.target.value)}
                        placeholder="Requested by (e.g. Contractor Billing Desk)"
                        className="w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      />
                      <input
                        value={approvedBy}
                        onChange={(e) => setApprovedBy(e.target.value)}
                        placeholder="Reviewing authority (e.g. Chief Engineer, PWD)"
                        className="w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      />
                    </div>
                    <textarea
                      required
                      rows={3}
                      value={changeDesc}
                      onChange={(e) => setChangeDesc(e.target.value)}
                      placeholder="e.g. Additional 1.2 km drainage culvert required per monsoon soil survey"
                      className="w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                    />
                    <Button type="submit" variant="primary" loading={submittingChange}>
                      Record event &amp; run oversight check
                    </Button>
                  </form>
                </TabsContent>
              </Tabs>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
};
