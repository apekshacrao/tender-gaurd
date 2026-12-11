// Owner: Sushanth | Module: Investigation
import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../shared/auth/AuthContext";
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
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "../../../shared/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../../shared/components/ui/tabs";
import type { InvestigationCaseDTO } from "../../../shared/types/contracts";
import { InvestigationStatus } from "../../../shared/types/enums";
import { formatDate, formatRelativeTime } from "../../../shared/utils/formatters";
import { useInvestigationCases } from "../hooks/useInvestigationCases";
import { investigationService } from "../services/investigationService";

export const InvestigationDashboardPage: React.FC = () => {
  const { user } = useAuth();
  const { cases, loading, error, reload } = useInvestigationCases();
  const [selectedCase, setSelectedCase] = useState<InvestigationCaseDTO | null>(null);
  const [aiBrief, setAiBrief] = useState<Record<string, string> | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Assign officer form
  const [officerIdInput, setOfficerIdInput] = useState<string>(user?.id ?? "");
  const [assignRemarks, setAssignRemarks] = useState("");
  const [assigning, setAssigning] = useState(false);

  // Add evidence form
  const [evidenceType, setEvidenceType] = useState("document_analysis");
  const [evidenceDesc, setEvidenceDesc] = useState("");
  const [evidenceRef, setEvidenceRef] = useState("");
  const [addingEvidence, setAddingEvidence] = useState(false);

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
    setActionError(null);
    setAiBrief(null);
    if (!officerIdInput && user?.id) {
      setOfficerIdInput(user.id);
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
      setAssignRemarks("");
      await refreshSelected(selectedCase.id);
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
      await investigationService.addEvidence(selectedCase.id, {
        evidence_type: evidenceType,
        description: evidenceDesc.trim(),
        source_reference: evidenceRef.trim() || undefined,
      });
      setEvidenceDesc("");
      setEvidenceRef("");
      await refreshSelected(selectedCase.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to attach evidence");
    } finally {
      setAddingEvidence(false);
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
            Work alerts into cases, verify supporting evidence, and document every review action.
          </p>
        </div>
        <Button asChild variant="primary">
          <Link to="/contracts">Track post-award contracts</Link>
        </Button>
      </header>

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
              <Button asChild variant="secondary">
                <Link to="/bidders">Inspect bidder network</Link>
              </Button>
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
              <Button asChild variant="secondary">
                <Link to="/bidders">Inspect bidder network</Link>
              </Button>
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

              {actionError && (
                <div role="alert" className="border border-alert bg-paper p-3 text-sm text-alert">
                  {actionError}
                </div>
              )}

              {aiBrief && (
                <div className="border border-line bg-paper p-4 space-y-1">
                  <h3 className="font-serif text-base font-medium text-ink">Case brief</h3>
                  <p className="text-sm text-ink">
                    {aiBrief.summary || aiBrief.explanation || Object.values(aiBrief).join(" ")}
                  </p>
                </div>
              )}

              {/* Assign Officer */}
              <form onSubmit={handleAssignOfficer} className="border-t border-line pt-4 space-y-3">
                <h3 className="font-serif text-lg font-medium text-ink">Assign officer</h3>
                <p className="text-xs text-slate">
                  Note: <code>GET /api/v1/users</code> is not available from the API yet; enter an officer UUID directly.
                </p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    required
                    value={officerIdInput}
                    onChange={(e) => setOfficerIdInput(e.target.value)}
                    placeholder="Officer UUID"
                    className="border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                  <input
                    value={assignRemarks}
                    onChange={(e) => setAssignRemarks(e.target.value)}
                    placeholder="Assignment note (optional)"
                    className="border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                </div>
                <Button type="submit" variant="secondary" loading={assigning}>
                  Assign officer
                </Button>
              </form>

              {/* Evidence */}
              <section className="border-t border-line pt-4 space-y-3">
                <h3 className="font-serif text-lg font-medium text-ink">
                  Evidence ({selectedCase.evidence_items.length})
                </h3>
                {selectedCase.evidence_items.length === 0 ? (
                  <p className="text-sm text-slate">No evidence items attached yet.</p>
                ) : (
                  <ul className="divide-y divide-line border-t border-b border-line bg-paper">
                    {selectedCase.evidence_items.map((ev) => (
                      <li key={ev.id} className="p-3 text-sm space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-ink">{ev.evidence_type}</span>
                          <StatusBadge status={ev.verification_status} />
                        </div>
                        <p className="text-slate">{ev.description}</p>
                        <div className="text-xs text-slate">
                          Added {formatDate(ev.added_at)}
                          {ev.source_reference ? ` · Ref: ${ev.source_reference}` : ""}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}

                <form onSubmit={handleAddEvidence} className="space-y-3 pt-2">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <input
                      required
                      value={evidenceType}
                      onChange={(e) => setEvidenceType(e.target.value)}
                      placeholder="Evidence type"
                      className="border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                    />
                    <input
                      value={evidenceRef}
                      onChange={(e) => setEvidenceRef(e.target.value)}
                      placeholder="Source reference (optional)"
                      className="border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                    />
                  </div>
                  <textarea
                    required
                    rows={2}
                    value={evidenceDesc}
                    onChange={(e) => setEvidenceDesc(e.target.value)}
                    placeholder="Describe the supporting evidence"
                    className="w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                  <Button type="submit" variant="secondary" loading={addingEvidence}>
                    Add evidence
                  </Button>
                </form>
              </section>

              {/* Dated Audit Log Feed */}
              <section className="border-t border-line pt-4 space-y-3">
                <h3 className="font-serif text-lg font-medium text-ink">
                  Dated log ({selectedCase.logs.length})
                </h3>
                {selectedCase.logs.length === 0 ? (
                  <p className="text-sm text-slate">No activity logged yet.</p>
                ) : (
                  <ul className="divide-y divide-line border-t border-b border-line bg-paper">
                    {selectedCase.logs.map((entry) => (
                      <li key={entry.id} className="p-3 text-sm">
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

                <form onSubmit={handleAddLog} className="flex flex-wrap gap-3 pt-2">
                  <input
                    required
                    value={logAction}
                    onChange={(e) => setLogAction(e.target.value)}
                    placeholder="Action"
                    className="w-40 border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                  <input
                    value={logRemarks}
                    onChange={(e) => setLogRemarks(e.target.value)}
                    placeholder="Review remarks"
                    className="flex-1 min-w-[180px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                  <Button type="submit" variant="secondary" loading={addingLog}>
                    Add log entry
                  </Button>
                </form>
              </section>

              {/* Close Case Action (requires confirmation dialog) */}
              {selectedCase.case_status !== InvestigationStatus.CLOSED && (
                <div className="border-t-2 border-ink pt-4 flex items-center justify-between gap-4">
                  <span className="text-xs text-slate">
                    Closing locks the review status and records an immutable closure log.
                  </span>
                  <Button variant="destructive" onClick={() => setCloseDialogOpen(true)}>
                    Close case
                  </Button>
                </div>
              )}
            </div>
          )}
        </SheetContent>
      </Sheet>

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
              placeholder="Summarize outcome and verification rationale"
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
