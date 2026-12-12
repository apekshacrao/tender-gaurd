// Owner: Sushanth | Module: Investigation
import React, { useEffect, useState } from "react";
import { CheckCircle2, Loader2 } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../../shared/auth/AuthContext";
import { apiClient } from "../../../shared/api/client";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { SeverityDot } from "../../../shared/components/SeverityDot";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import { Button } from "../../../shared/components/ui/button";
import { Skeleton } from "../../../shared/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../../../shared/components/ui/dialog";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "../../../shared/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../../shared/components/ui/tabs";
import type {
  InvestigationCaseDTO,
  PaginatedResponse,
  TenderDTO,
} from "../../../shared/types/contracts";
import { InvestigationStatus, VerificationStatus } from "../../../shared/types/enums";
import { formatDate, formatRelativeTime } from "../../../shared/utils/formatters";
import { useInvestigationCases } from "../hooks/useInvestigationCases";
import { investigationService } from "../services/investigationService";

export const InvestigationDashboardPage: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { cases, loading, error, reload } = useInvestigationCases();
  const [selectedCase, setSelectedCase] = useState<InvestigationCaseDTO | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [aiBrief, setAiBrief] = useState<Record<string, string> | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Create case form state
  const [showCreate, setShowCreate] = useState(() => searchParams.get("create") === "1");
  const [creatingCase, setCreatingCase] = useState(false);
  const [createCaseError, setCreateCaseError] = useState<string | null>(null);
  const [availableTenders, setAvailableTenders] = useState<TenderDTO[]>([]);
  const [caseSourceModule, setCaseSourceModule] = useState<"bidder" | "contracts" | "tender">(() => {
    const src = searchParams.get("source");
    if (src === "contracts") return "contracts";
    if (src === "tender") return "tender";
    return "bidder";
  });
  const [caseTenderId, setCaseTenderId] = useState(() => searchParams.get("tender_id") ?? "");
  const [caseTitle, setCaseTitle] = useState(() => searchParams.get("title") ?? "");
  const [casePriority, setCasePriority] = useState<"low" | "medium" | "high" | "critical">("high");
  const [caseInitialEvidence, setCaseInitialEvidence] = useState("");

  useEffect(() => {
    if (!showCreate) return;
    apiClient
      .get<PaginatedResponse<TenderDTO>>("/tenders/?page=1&page_size=50")
      .then((res) => {
        setAvailableTenders(res.items);
        if (!caseTenderId && res.items[0]?.id) {
          setCaseTenderId(res.items[0].id);
        }
      })
      .catch(() => {
        // Keep manual tender UUID input available
      });
  }, [showCreate, caseTenderId]);

  const handleCreateCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!caseTenderId.trim() || !caseTitle.trim()) return;
    setCreatingCase(true);
    setCreateCaseError(null);
    try {
      const created = await investigationService.createCase({
        source_module: caseSourceModule,
        source_alert_id: crypto.randomUUID(),
        tender_id: caseTenderId.trim(),
        case_title: caseTitle.trim(),
        priority: casePriority,
        initial_evidence: caseInitialEvidence.trim()
          ? [{ type: "analyst_note", description: caseInitialEvidence.trim() }]
          : undefined,
      });
      setCaseTitle("");
      setCaseInitialEvidence("");
      setShowCreate(false);
      if (searchParams.get("create")) {
        setSearchParams({}, { replace: true });
      }
      reload();
      await openCaseDetail(created);
    } catch (err) {
      setCreateCaseError(err instanceof Error ? err.message : "Failed to create investigation case");
    } finally {
      setCreatingCase(false);
    }
  };

  // Assign officer form (pre-filled with seeded demo Vigilance Officer UUID when unauthenticated)
  const DEMO_OFFICER_UUID = "3fa85f64-5717-4562-b3fc-2c963f66afa6";
  const [officerIdInput, setOfficerIdInput] = useState<string>(user?.id ?? DEMO_OFFICER_UUID);
  const [assignRemarks, setAssignRemarks] = useState("");
  const [assigning, setAssigning] = useState(false);
  const [assignSuccessInfo, setAssignSuccessInfo] = useState<{
    officerId: string;
    caseTitle: string;
    tenderId: string;
  } | null>(null);

  // Add evidence form
  const [evidenceType, setEvidenceType] = useState("document_analysis");
  const [evidenceDesc, setEvidenceDesc] = useState("");
  const [evidenceRef, setEvidenceRef] = useState("");
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [addingEvidence, setAddingEvidence] = useState(false);
  const [verifyingEvidenceId, setVerifyingEvidenceId] = useState<string | null>(null);

  // Add log form
  const [logAction, setLogAction] = useState("REVIEW_NOTE");
  const [logRemarks, setLogRemarks] = useState("");
  const [addingLog, setAddingLog] = useState(false);

  // Close case confirmation dialog
  const [closeDialogOpen, setCloseDialogOpen] = useState(false);
  const [closeRemarks, setCloseRemarks] = useState("");
  const [closingCase, setClosingCase] = useState(false);

  const openCases = cases.filter(
    (c) =>
      c.case_status !== InvestigationStatus.CLOSED &&
      c.case_status !== InvestigationStatus.DISMISSED
  );

  const openCaseDetail = async (item: InvestigationCaseDTO) => {
    setSelectedCase(item);
    setLoadingDetail(true);
    setActionError(null);
    setAiBrief(null);
    if (!officerIdInput) {
      setOfficerIdInput(user?.id ?? DEMO_OFFICER_UUID);
    }
    try {
      const [freshCase, brief] = await Promise.all([
        investigationService.getCase(item.id),
        investigationService.getAiBrief(item.id),
      ]);
      setSelectedCase(freshCase);
      setAiBrief(brief);
    } catch {
      // Keep list copy if detail/brief call fails
    } finally {
      setLoadingDetail(false);
    }
  };

  const refreshSelected = async (caseId: string) => {
    const fresh = await investigationService.getCase(caseId);
    setSelectedCase(fresh);
    reload();
  };

  const handleAssignOfficer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCase || !officerIdInput.trim()) return;
    setAssigning(true);
    setActionError(null);
    try {
      await investigationService.assignOfficer(selectedCase.id, {
        officer_id: officerIdInput.trim(),
        remarks: assignRemarks || undefined,
      });
      const assignedSummary = {
        officerId: officerIdInput.trim(),
        caseTitle: selectedCase.case_title,
        tenderId: selectedCase.tender_id,
      };
      setAssignRemarks("");
      setSelectedCase(null);
      reload();
      setAssignSuccessInfo(assignedSummary);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to assign officer");
    } finally {
      setAssigning(false);
    }
  };

  const handleAddEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCase || !evidenceDesc.trim()) return;
    setAddingEvidence(true);
    setActionError(null);
    try {
      if (evidenceFile) {
        await investigationService.uploadEvidenceFile(selectedCase.id, {
          file: evidenceFile,
          evidence_type: evidenceType,
          description: evidenceDesc.trim(),
          source_reference: evidenceRef.trim() || undefined,
        });
      } else {
        await investigationService.addEvidence(selectedCase.id, {
          evidence_type: evidenceType,
          description: evidenceDesc.trim(),
          source_reference: evidenceRef.trim() || undefined,
        });
      }
      setEvidenceDesc("");
      setEvidenceRef("");
      setEvidenceFile(null);
      await refreshSelected(selectedCase.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to attach evidence");
    } finally {
      setAddingEvidence(false);
    }
  };

  const handleVerifyEvidence = async (
    evidenceId: string,
    status: VerificationStatus.VERIFIED | VerificationStatus.REJECTED
  ) => {
    if (!selectedCase) return;
    const actorUuid = officerIdInput.trim() || selectedCase.assigned_to || user?.id || "";
    if (!actorUuid) {
      setActionError("Enter or assign an Officer UUID above before verifying evidence.");
      return;
    }
    setVerifyingEvidenceId(evidenceId);
    setActionError(null);
    try {
      await investigationService.verifyEvidence(selectedCase.id, evidenceId, {
        verification_status: status,
        officer_id: actorUuid,
        remarks: `Evidence marked ${status} in Investigation Workbench.`,
      });
      await refreshSelected(selectedCase.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update evidence status");
    } finally {
      setVerifyingEvidenceId(null);
    }
  };

  const handleQuickStatus = async (
    newStatus: InvestigationStatus.INVESTIGATING | InvestigationStatus.ESCALATED
  ) => {
    if (!selectedCase) return;
    const actorUuid = officerIdInput.trim() || selectedCase.assigned_to || user?.id || "";
    if (!actorUuid) {
      setActionError("Enter or assign an Officer UUID above before updating case status.");
      return;
    }
    setActionError(null);
    try {
      await investigationService.updateStatus(selectedCase.id, {
        case_status: newStatus,
        officer_id: actorUuid,
        remarks: `Status transitioned to ${newStatus} from Investigation Workbench.`,
      });
      await refreshSelected(selectedCase.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update case status");
    }
  };

  const handleAddLog = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCase || !officerIdInput.trim()) {
      setActionError("Enter an officer UUID to record an investigation log entry.");
      return;
    }
    setAddingLog(true);
    setActionError(null);
    try {
      await investigationService.addLog(selectedCase.id, {
        officer_id: officerIdInput.trim(),
        action: logAction,
        remarks: logRemarks.trim() || undefined,
      });
      setLogRemarks("");
      await refreshSelected(selectedCase.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to record log");
    } finally {
      setAddingLog(false);
    }
  };

  const handleConfirmCloseCase = async () => {
    if (!selectedCase) return;
    const actorUuid = officerIdInput.trim() || selectedCase.assigned_to || "";
    if (!actorUuid) {
      setActionError("Assign or enter an officer UUID before closing the case.");
      setCloseDialogOpen(false);
      return;
    }
    setClosingCase(true);
    setActionError(null);
    try {
      await investigationService.updateStatus(selectedCase.id, {
        case_status: InvestigationStatus.CLOSED,
        officer_id: actorUuid,
        remarks: closeRemarks.trim() || "Closed following vigilance review.",
      });
      setCloseRemarks("");
      setCloseDialogOpen(false);
      await refreshSelected(selectedCase.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to close case");
    } finally {
      setClosingCase(false);
    }
  };

  const columns: DataTableColumn<InvestigationCaseDTO>[] = [
    {
      key: "priority",
      header: "Priority",
      render: (row) => (
        <SeverityDot
          tone={row.priority === "critical" || row.priority === "high" ? "high" : "review"}
          label={row.priority.charAt(0).toUpperCase() + row.priority.slice(1)}
        />
      ),
    },
    {
      key: "case_title",
      header: "Case title",
      render: (row) => (
        <div>
          <div className="font-medium text-ink">{row.case_title}</div>
          <div className="text-xs text-slate">Source: {row.source_module}</div>
        </div>
      ),
    },
    {
      key: "assigned_to",
      header: "Assigned officer",
      render: (row) => (
        <span className="font-mono text-xs text-slate">
          {row.assigned_to ? `${row.assigned_to.slice(0, 8)}...` : "Unassigned"}
        </span>
      ),
    },
    {
      key: "case_status",
      header: "Status",
      render: (row) => <StatusBadge status={row.case_status} />,
    },
    {
      key: "created_at",
      header: "Opened",
      render: (row) => formatDate(row.created_at),
    },
  ];

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Cases</h1>
          <p className="mt-2 text-base text-slate">
            Create investigation cases from tender or bidder alerts, attach supporting evidence, assign an officer, and record findings.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" onClick={() => setShowCreate(true)}>
            Create investigation case
          </Button>
          <Button asChild variant="secondary">
            <Link to="/contracts">Track post-award contracts</Link>
          </Button>
        </div>
      </header>

      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create investigation case</DialogTitle>
            <DialogDescription>
              Escalate a tender, bidder, or contract warning signal into a tracked vigilance case with initial evidence.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateCase} className="mt-4 space-y-4">
            {createCaseError && (
              <p role="alert" className="rounded-[4px] border border-alert bg-[#FFF5F5] p-3 text-sm text-alert">
                {createCaseError}
              </p>
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block text-sm font-medium text-ink">
                Case title
                <input
                  required
                  value={caseTitle}
                  onChange={(e) => setCaseTitle(e.target.value)}
                  placeholder="e.g. Repeat bidder pairing review"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm font-medium text-ink">
                Linked tender
                {availableTenders.length > 0 ? (
                  <select
                    required
                    value={caseTenderId}
                    onChange={(e) => setCaseTenderId(e.target.value)}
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
                    value={caseTenderId}
                    onChange={(e) => setCaseTenderId(e.target.value)}
                    placeholder="e.g. 63485dad-317b-4ed1-966a-cd3f6e8cc5a1"
                    className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink font-mono tg-focus-ring"
                  />
                )}
              </label>
              <label className="block text-sm font-medium text-ink">
                Source module
                <select
                  value={caseSourceModule}
                  onChange={(e) =>
                    setCaseSourceModule(e.target.value as "bidder" | "contracts" | "tender")
                  }
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                >
                  <option value="bidder">Bidder intelligence</option>
                  <option value="tender">Tender intelligence</option>
                  <option value="contracts">Contract intelligence</option>
                </select>
              </label>
              <label className="block text-sm font-medium text-ink">
                Priority
                <select
                  value={casePriority}
                  onChange={(e) =>
                    setCasePriority(e.target.value as "low" | "medium" | "high" | "critical")
                  }
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </label>
            </div>
            <label className="block text-sm font-medium text-ink">
              Initial evidence note (optional)
              <textarea
                rows={3}
                value={caseInitialEvidence}
                onChange={(e) => setCaseInitialEvidence(e.target.value)}
                placeholder="Summarize the warning signal or clause finding being escalated"
                className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
              />
            </label>
            <DialogFooter>
              <Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" loading={creatingCase}>
                Open case
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Tabs defaultValue="open">
        <TabsList>
          <TabsTrigger value="open">Open cases ({openCases.length})</TabsTrigger>
          <TabsTrigger value="all">All cases ({cases.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="open">
          <DataState
            loading={loading}
            error={error}
            isEmpty={!loading && !error && openCases.length === 0}
            onRetry={reload}
            emptyMessage="No open investigation cases. Escalate an alert from Bidder network or Contracts to begin a review."
            emptyAction={
              <div className="flex flex-wrap gap-3">
                <Button variant="primary" onClick={() => setShowCreate(true)}>
                  Create investigation case
                </Button>
                <Button asChild variant="secondary">
                  <Link to="/bidders">Inspect bidder network</Link>
                </Button>
              </div>
            }
          >
            <DataTable columns={columns} rows={openCases} onRowClick={openCaseDetail} />
          </DataState>
        </TabsContent>

        <TabsContent value="all">
          <DataState
            loading={loading}
            error={error}
            isEmpty={!loading && !error && cases.length === 0}
            onRetry={reload}
            emptyMessage="No investigation cases have been created yet."
            emptyAction={
              <div className="flex flex-wrap gap-3">
                <Button variant="primary" onClick={() => setShowCreate(true)}>
                  Create investigation case
                </Button>
                <Button asChild variant="secondary">
                  <Link to="/bidders">Inspect bidder network</Link>
                </Button>
              </div>
            }
          >
            <DataTable columns={columns} rows={cases} onRowClick={openCaseDetail} />
          </DataState>
        </TabsContent>
      </Tabs>

      {/* Case Detail Sheet */}
      <Sheet open={Boolean(selectedCase)} onOpenChange={(open) => !open && setSelectedCase(null)}>
        <SheetContent side="right" className="w-full max-w-2xl bg-panel">
          {selectedCase && (
            <div className="space-y-6 pt-2">
              <div className="border-b-2 border-ink pb-4">
                <div className="text-xs text-slate">
                  {selectedCase.case_number ? `${selectedCase.case_number} · ` : ""}
                  Source module: {selectedCase.source_module} · Opened {formatDate(selectedCase.created_at)}
                </div>
                <SheetTitle className="mt-1 font-serif text-2xl font-medium text-ink">
                  {selectedCase.case_title}
                </SheetTitle>
                <SheetDescription className="mt-2 flex flex-wrap items-center gap-3">
                  <StatusBadge status={selectedCase.case_status} />
                  <span className="text-xs text-slate">
                    Assigned officer: {selectedCase.assigned_to || "Unassigned"}
                  </span>
                </SheetDescription>
              </div>

              {selectedCase.case_status !== InvestigationStatus.CLOSED && (
                <div className="rounded-[6px] border border-ink bg-[#FFFFFF] p-3.5 shadow-sm space-y-2.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate">
                    Case actions
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="primary"
                        onClick={() => handleQuickStatus(InvestigationStatus.INVESTIGATING)}
                      >
                        Mark investigating
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        onClick={() => handleQuickStatus(InvestigationStatus.ESCALATED)}
                      >
                        Escalate case
                      </Button>
                    </div>
                    <Button variant="destructive" onClick={() => setCloseDialogOpen(true)}>
                      Close case
                    </Button>
                  </div>
                </div>
              )}

              {actionError && (
                <div role="alert" className="rounded-[4px] border border-alert bg-[#FFF5F5] p-3 text-sm text-alert">
                  {actionError}
                </div>
              )}

              <Tabs defaultValue="overview" className="w-full">
                <TabsList className="w-full justify-start">
                  <TabsTrigger value="overview">Overview & Assignment</TabsTrigger>
                  <TabsTrigger value="evidence">
                    Evidence Vault ({selectedCase.evidence_items.length})
                  </TabsTrigger>
                  <TabsTrigger value="log">
                    Audit Log ({selectedCase.logs.length})
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="overview" className="mt-4 space-y-5">
                  {loadingDetail ? (
                    <div className="space-y-2 py-1" aria-busy="true">
                      <div className="flex items-center gap-2 text-sm text-slate">
                        <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />
                        <span>Loading case brief & details...</span>
                      </div>
                      <Skeleton className="h-16 w-full" />
                    </div>
                  ) : (
                    aiBrief && (
                      <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 space-y-1.5">
                        <h3 className="font-serif text-base font-medium text-ink">Case brief</h3>
                        <p className="text-sm leading-relaxed text-ink">
                          {aiBrief.summary || aiBrief.explanation || Object.values(aiBrief).join(" ")}
                        </p>
                      </div>
                    )
                  )}

                  {/* Assign Officer */}
                  <form onSubmit={handleAssignOfficer} className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 space-y-3">
                    <h3 className="font-serif text-lg font-medium text-ink">Assign officer</h3>
                    <p className="text-xs text-slate">
                      Enter the investigating officer UUID to assign or reassign case ownership.
                    </p>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <input
                        required
                        value={officerIdInput}
                        onChange={(e) => setOfficerIdInput(e.target.value)}
                        placeholder="e.g. 3fa85f64-5717-4562-b3fc-2c963f66afa6"
                        className="rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink font-mono tg-focus-ring"
                      />
                      <input
                        value={assignRemarks}
                        onChange={(e) => setAssignRemarks(e.target.value)}
                        placeholder="e.g. Assigned to Vigilance Desk-2 for review"
                        className="rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      />
                    </div>
                    <Button type="submit" variant="primary" loading={assigning}>
                      Assign officer
                    </Button>
                  </form>
                </TabsContent>

                <TabsContent value="evidence" className="mt-4 space-y-5">
                  <section className="space-y-3">
                    <h3 className="font-serif text-lg font-medium text-ink">
                      Attached evidence ({selectedCase.evidence_items.length})
                    </h3>
                    {selectedCase.evidence_items.length === 0 ? (
                      <p className="text-sm text-slate">No evidence items attached yet.</p>
                    ) : (
                      <ul className="divide-y divide-line rounded-[6px] border border-line bg-[#FFFFFF]">
                        {selectedCase.evidence_items.map((ev) => (
                          <li key={ev.id} className="p-3.5 text-sm space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-ink">{ev.evidence_type}</span>
                              <StatusBadge status={ev.verification_status} />
                            </div>
                            <p className="text-slate">{ev.description}</p>
                            <div className="text-xs text-slate flex flex-wrap items-center justify-between gap-2">
                              <span>
                                Added {formatDate(ev.added_at)}
                                {ev.source_reference ? ` · Ref: ${ev.source_reference}` : ""}
                                {ev.file_name ? ` · File: ${ev.file_name}` : ""}
                              </span>
                              <span className="flex flex-wrap items-center gap-2">
                                {ev.file_name && (
                                  <a
                                    href={`${
                                      import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1"
                                    }/investigations/cases/${selectedCase.id}/evidence/${ev.id}/download`}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="font-medium text-teal hover:underline"
                                  >
                                    Download file
                                  </a>
                                )}
                                {ev.verification_status === VerificationStatus.UNVERIFIED && (
                                  <>
                                    <button
                                      type="button"
                                      disabled={verifyingEvidenceId === ev.id}
                                      onClick={() => handleVerifyEvidence(ev.id, VerificationStatus.VERIFIED)}
                                      className="cursor-pointer rounded-[4px] border border-teal bg-[#FFFFFF] px-2.5 py-0.5 text-xs font-medium text-teal shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-teal hover:text-[#FFFFFF] active:scale-[0.95] disabled:opacity-50"
                                    >
                                      Verify
                                    </button>
                                    <button
                                      type="button"
                                      disabled={verifyingEvidenceId === ev.id}
                                      onClick={() => handleVerifyEvidence(ev.id, VerificationStatus.REJECTED)}
                                      className="cursor-pointer rounded-[4px] border border-alert bg-[#FFFFFF] px-2.5 py-0.5 text-xs font-medium text-alert shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-alert hover:text-[#FFFFFF] active:scale-[0.95] disabled:opacity-50"
                                    >
                                      Reject
                                    </button>
                                  </>
                                )}
                              </span>
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}

                    <form onSubmit={handleAddEvidence} className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 space-y-3">
                      <h4 className="text-sm font-semibold text-ink">Add supporting evidence</h4>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <input
                          required
                          value={evidenceType}
                          onChange={(e) => setEvidenceType(e.target.value)}
                          placeholder="e.g. Bid Comparison Sheet, Clause Extract"
                          className="rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                        />
                        <input
                          value={evidenceRef}
                          onChange={(e) => setEvidenceRef(e.target.value)}
                          placeholder="e.g. PWD-2026-009 / Section 4.2"
                          className="rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                        />
                      </div>
                      <textarea
                        required
                        rows={2}
                        value={evidenceDesc}
                        onChange={(e) => setEvidenceDesc(e.target.value)}
                        placeholder="e.g. Two bidders submitted identical turnover annexures and shared address."
                        className="w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      />
                      <label className="block text-xs text-slate">
                        Attach supporting file (optional: PDF, DOCX, TXT, CSV, PNG, JPG)
                        <input
                          type="file"
                          accept=".pdf,.docx,.txt,.csv,.png,.jpg,.jpeg"
                          onChange={(e) => setEvidenceFile(e.target.files?.[0] ?? null)}
                          className="mt-1 block w-full rounded-[4px] border border-ink bg-paper px-3 py-1.5 text-xs text-ink"
                        />
                      </label>
                      <Button type="submit" variant="primary" loading={addingEvidence}>
                        {evidenceFile ? "Upload & attach evidence" : "Add evidence"}
                      </Button>
                    </form>
                  </section>
                </TabsContent>

                <TabsContent value="log" className="mt-4 space-y-4">
                  <section className="space-y-3">
                    <h3 className="font-serif text-lg font-medium text-ink">
                      Dated audit log ({selectedCase.logs.length})
                    </h3>
                    {selectedCase.logs.length === 0 ? (
                      <p className="text-sm text-slate">No activity logged yet.</p>
                    ) : (
                      <ul className="divide-y divide-line rounded-[6px] border border-line bg-[#FFFFFF]">
                        {selectedCase.logs.map((entry) => (
                          <li key={entry.id} className="p-3.5 text-sm">
                            <div className="flex items-baseline justify-between gap-2">
                              <span className="font-medium text-ink">{entry.action}</span>
                              <span className="text-xs text-slate">
                                {formatDate(entry.created_at)} · {formatRelativeTime(entry.created_at)}
                              </span>
                            </div>
                            {entry.remarks && <p className="mt-1 text-slate">{entry.remarks}</p>}
                          </li>
                        ))}
                      </ul>
                    )}

                    <form onSubmit={handleAddLog} className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 flex flex-wrap gap-3">
                      <input
                        required
                        value={logAction}
                        onChange={(e) => setLogAction(e.target.value)}
                        placeholder="e.g. Reviewed, Verified"
                        className="w-44 rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      />
                      <input
                        value={logRemarks}
                        onChange={(e) => setLogRemarks(e.target.value)}
                        placeholder="e.g. Cross-checked GSTIN & director DIN with MCA records"
                        className="flex-1 min-w-[180px] rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                      />
                      <Button type="submit" variant="primary" loading={addingLog}>
                        Add log entry
                      </Button>
                    </form>
                  </section>
                </TabsContent>
              </Tabs>
            </div>
          )}
        </SheetContent>
      </Sheet>

      {/* Officer Assigned Successfully Pop-up -> Redirect to Contracts */}
      <Dialog
        open={Boolean(assignSuccessInfo)}
        onOpenChange={(open) => {
          if (!open && assignSuccessInfo) {
            const tid = assignSuccessInfo.tenderId;
            setAssignSuccessInfo(null);
            navigate(`/contracts?tender_id=${encodeURIComponent(tid)}&auto_award=1`);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-teal">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
              Officer Assigned Successfully
            </DialogTitle>
            <DialogDescription>
              Officer <span className="font-mono text-ink">{assignSuccessInfo?.officerId}</span> has been assigned to{" "}
              <strong>“{assignSuccessInfo?.caseTitle}”</strong> and logged in the audit trail.
            </DialogDescription>
          </DialogHeader>
          <div className="mt-3 rounded-[8px] border border-teal/30 bg-[#F0FDFA] p-3.5 text-sm text-ink">
            Proceeding to <strong>Contract Intelligence</strong> to award the contract to the verified genuine bidder
            and monitor post-award budget & deadline compliance.
          </div>
          <DialogFooter>
            <Button
              variant="primary"
              onClick={() => {
                if (!assignSuccessInfo) return;
                const tid = assignSuccessInfo.tenderId;
                setAssignSuccessInfo(null);
                navigate(`/contracts?tender_id=${encodeURIComponent(tid)}&auto_award=1`);
              }}
            >
              Open Contract Section →
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Confirmation Dialog for closing a case */}
      <Dialog open={closeDialogOpen} onOpenChange={setCloseDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Confirm case closure</DialogTitle>
            <DialogDescription>
              Closing “{selectedCase?.case_title}” marks this investigation complete and records a permanent audit entry.
            </DialogDescription>
          </DialogHeader>
          <label className="mt-4 block text-sm text-ink">
            Closure remarks
            <textarea
              rows={3}
              value={closeRemarks}
              onChange={(e) => setCloseRemarks(e.target.value)}
              placeholder="e.g. Verified technical justification; no collusion evidence found. Signed off by vigilance committee."
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            />
          </label>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setCloseDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              confirmed
              loading={closingCase}
              onClick={handleConfirmCloseCase}
            >
              Confirm close case
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};
