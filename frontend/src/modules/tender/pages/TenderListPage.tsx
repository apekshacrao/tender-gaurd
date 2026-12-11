// Owner: Chinmay | Module: Tender
import React, { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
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
  TenderAnalysisDTO,
  TenderDTO,
  TenderPublicationReviewDTO,
  TenderWorkflowIngestDTO,
} from "../../../shared/types/contracts";
import { TenderPublicationStatus } from "../../../shared/types/enums";
import { formatDate, formatINR, formatPercent } from "../../../shared/utils/formatters";
import { useTenders } from "../hooks/useTenders";
import { tenderService } from "../services/tenderService";

export const TenderListPage: React.FC = () => {
  const { tenders, loading, error, reload } = useTenders();
  const [selectedTender, setSelectedTender] = useState<TenderDTO | null>(null);
  const [analysis, setAnalysis] = useState<TenderAnalysisDTO | null>(null);
  const [publicationReview, setPublicationReview] = useState<TenderPublicationReviewDTO | null>(null);
  const [decisionReason, setDecisionReason] = useState("");
  const [decidingFindingId, setDecidingFindingId] = useState<string | null>(null);
  const [decidingStatus, setDecidingStatus] = useState(false);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [runningAnalyze, setRunningAnalyze] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  // Create & upload tender form state
  const [searchParams, setSearchParams] = useSearchParams();
  const [showCreate, setShowCreate] = useState(() => searchParams.get("upload") === "1");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [refCode, setRefCode] = useState("");
  const [title, setTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [budget, setBudget] = useState("");
  const [description, setDescription] = useState("");
  const [initialFile, setInitialFile] = useState<File | null>(null);
  const [biddingFile, setBiddingFile] = useState<File | null>(null);
  const [workflowResult, setWorkflowResult] = useState<TenderWorkflowIngestDTO | null>(null);

  useEffect(() => {
    if (searchParams.get("upload") === "1") {
      setShowCreate(true);
    }
  }, [searchParams]);

  const awaitingReview = tenders.filter(
    (t) =>
      t.publication_status === TenderPublicationStatus.UNDER_REVIEW ||
      t.publication_status === TenderPublicationStatus.DRAFT
  );

  const openTenderDetail = async (tender: TenderDTO) => {
    setSelectedTender(tender);
    setAnalysis(null);
    setPublicationReview(null);
    setAnalysisError(null);
    setActionNotice(null);
    setWorkflowResult(null);
    setAnalysisLoading(true);
    try {
      const review = await tenderService.getReview(tender.id);
      setPublicationReview(review);
      setSelectedTender(review.tender);
      setAnalysis(review.latest_analysis ?? null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "No prior analysis found.";
      setAnalysisError(msg);
    } finally {
      setAnalysisLoading(false);
    }
  };

  const handleRunAnalysis = async () => {
    if (!selectedTender) return;
    setRunningAnalyze(true);
    setAnalysisError(null);
    setActionNotice(null);
    try {
      const result = await tenderService.analyze(selectedTender.id);
      setAnalysis(result);
      const review = await tenderService.getReview(selectedTender.id);
      setPublicationReview(review);
      setSelectedTender(review.tender);
      reload();
    } catch (err) {
      setAnalysisError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setRunningAnalyze(false);
    }
  };

  const handleFindingDecision = async (
    findingId: string,
    decision: "accepted" | "revision_requested" | "clarification_requested" | "escalated" | "dismissed"
  ) => {
    if (!selectedTender) return;
    setDecidingFindingId(findingId);
    setActionNotice(null);
    try {
      await tenderService.decideFinding(selectedTender.id, findingId, {
        decision,
        comment: decisionReason.trim() || `Marked ${decision.replace(/_/g, " ")} during review`,
      });
      const review = await tenderService.getReview(selectedTender.id);
      setPublicationReview(review);
      setActionNotice(`Finding updated to ${decision.replace(/_/g, " ")}.`);
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : "Failed to record finding decision");
    } finally {
      setDecidingFindingId(null);
    }
  };

  const handlePublicationDecision = async (statusValue: TenderPublicationStatus) => {
    if (!selectedTender) return;
    const reason = decisionReason.trim() || `Publication status set to ${statusValue.replace(/_/g, " ")}`;
    setDecidingStatus(true);
    setActionNotice(null);
    try {
      const updated = await tenderService.updateStatus(selectedTender.id, {
        publication_status: statusValue,
        reason,
      });
      setSelectedTender(updated);
      const review = await tenderService.getReview(selectedTender.id);
      setPublicationReview(review);
      setDecisionReason("");
      reload();
      setActionNotice(`Publication status updated to ${statusValue.replace(/_/g, " ")}.`);
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : "Failed to update publication status");
    } finally {
      setDecidingStatus(false);
    }
  };

  const handleUploadDocument = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedTender) return;
    setUploadingDoc(true);
    setActionNotice(null);
    try {
      const doc = await tenderService.uploadDocument(selectedTender.id, file);
      const review = await tenderService.getReview(selectedTender.id);
      setPublicationReview(review);
      setSelectedTender(review.tender);
      setAnalysis(review.latest_analysis ?? null);
      reload();
      setActionNotice(`Uploaded ${doc.file_name} (v${doc.version_number ?? 1}, ${doc.file_size_bytes} bytes).`);
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploadingDoc(false);
      e.target.value = "";
    }
  };

  const handleSelectInitialFile = (file: File | null) => {
    setInitialFile(file);
    if (!file) return;
    const stem = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
    const cleanTitle = stem.length >= 3 ? stem.slice(0, 200) : "Uploaded tender document";
    if (!refCode.trim()) {
      setRefCode(`TND-${Date.now().toString().slice(-6)}`);
    }
    if (!title.trim()) {
      setTitle(cleanTitle);
    }
    if (!department.trim()) {
      setDepartment("General Procurement");
    }
    if (!budget.trim()) {
      setBudget("1000000");
    }
  };

  const handleCreateTender = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      let openedTender: TenderDTO;
      if (initialFile) {
        const formData = new FormData();
        formData.append("tender_file", initialFile);
        if (biddingFile) {
          formData.append("bidding_file", biddingFile);
        }
        if (refCode.trim()) formData.append("reference_code", refCode.trim());
        if (title.trim()) formData.append("title", title.trim());
        if (department.trim()) formData.append("department", department.trim());
        if (budget.trim()) formData.append("estimated_value", budget.trim());
        if (description.trim()) formData.append("description", description.trim());

        const ingested = await tenderService.ingestWorkflow(formData);
        openedTender = ingested.tender;
        setWorkflowResult(ingested);
        setSelectedTender(ingested.tender);
        setAnalysis(ingested.analysis);
        setActionNotice(
          `Auto-extracted ${ingested.extracted_bidders.length} bidder(s) and ${ingested.bidding_rounds.length} bidding round(s) (${ingested.legitimacy_engine}).`
        );
      } else {
        const effectiveRef = refCode.trim() || `TND-${Date.now().toString().slice(-6)}`;
        const effectiveTitle = title.trim();
        const effectiveDept = department.trim();
        const effectiveBudget = Number(budget || "0");

        openedTender = await tenderService.create({
          reference_code: effectiveRef,
          title: effectiveTitle,
          department: effectiveDept,
          description: description || undefined,
          estimated_budget: effectiveBudget,
          currency: "INR",
          publication_status: TenderPublicationStatus.UNDER_REVIEW,
        });
        setWorkflowResult(null);
        await openTenderDetail(openedTender);
      }

      setRefCode("");
      setTitle("");
      setDepartment("");
      setBudget("");
      setDescription("");
      setInitialFile(null);
      setBiddingFile(null);
      setShowCreate(false);
      if (searchParams.get("upload")) {
        setSearchParams({}, { replace: true });
      }
      reload();
      if (initialFile) {
        try {
          const review = await tenderService.getReview(openedTender.id);
          setPublicationReview(review);
        } catch {
          // keep immediate ingested view
        }
      }
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Unable to upload tender");
    } finally {
      setCreating(false);
    }
  };

  const columns: DataTableColumn<TenderDTO>[] = [
    {
      key: "reference_code",
      header: "Reference",
      render: (row) => <span className="font-mono text-xs text-slate">{row.reference_code}</span>,
    },
    {
      key: "title",
      header: "Tender title",
      render: (row) => <span className="font-medium text-ink">{row.title}</span>,
    },
    {
      key: "department",
      header: "Department",
      render: (row) => row.department,
    },
    {
      key: "estimated_budget",
      header: "Estimated value",
      align: "right",
      render: (row) => formatINR(row.estimated_budget),
    },
    {
      key: "submission_deadline",
      header: "Deadline",
      render: (row) => formatDate(row.submission_deadline),
    },
    {
      key: "publication_status",
      header: "Status",
      render: (row) => <StatusBadge status={row.publication_status} />,
    },
  ];

  const renderClauseItems = (item: TenderAnalysisDTO) => {
    const clauses = item.restrictive_clauses ?? [];
    const findings = item.findings ?? [];
    if (clauses.length === 0 && findings.length === 0) {
      return (
        <p className="text-sm text-slate">
          No restrictive clauses or narrow specifications detected in the latest analysis.
        </p>
      );
    }
    return (
      <div className="space-y-3">
        {clauses.map((clause, idx) => (
          <div key={`c-${idx}`} className="border-t border-b border-line bg-paper p-3.5">
            <div className="flex items-center justify-between gap-2">
              <SeverityDot
                tone={clause.severity === "high" ? "high" : "review"}
                label={String(clause.code ?? "Clause flag").replace(/_/g, " ")}
              />
              {Boolean(clause.matched_phrase) && (
                <span className="text-xs font-mono text-slate">
                  “{String(clause.matched_phrase)}”
                </span>
              )}
            </div>
            <p className="mt-1.5 text-sm text-ink">
              {String(clause.reason ?? clause.description ?? "Flagged clause requires review.")}
            </p>
          </div>
        ))}
        {findings.map((f, idx) => (
          <div key={`f-${idx}`} className="border-t border-b border-line bg-paper p-3.5">
            <SeverityDot
              tone={f.severity === "high" || f.severity === "critical" ? "high" : "review"}
              label={f.title ?? f.component ?? "Analysis finding"}
            />
            {f.description && <p className="mt-1.5 text-sm text-ink">{f.description}</p>}
            {f.evidence && <p className="mt-1 text-xs text-slate">Evidence: {f.evidence}</p>}
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Tender review</h1>
          <p className="mt-2 text-base text-slate">
            Upload tender documents (PDF/DOCX) or datasets to inspect restrictive eligibility clauses, narrow technical specs, short deadlines, and benchmark price anomalies.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button
            variant="primary"
            onClick={() => setShowCreate(true)}
          >
            Upload tender PDF / CSV
          </Button>
          <Button asChild variant="secondary">
            <Link to="/bidders">Inspect bidder network</Link>
          </Button>
        </div>
      </header>

      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Upload tender documents for clause & price review</DialogTitle>
            <DialogDescription>
              Attach a PDF or DOCX to auto-fill metadata and run clause screening immediately, or enter details manually.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateTender} className="mt-4 space-y-4">
            {createError && (
              <p role="alert" className="rounded-[4px] border border-alert bg-paper p-3 text-sm text-alert">
                {createError}
              </p>
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block text-sm font-medium text-ink">
                1st File — Tender & Bidder Details (PDF / DOCX / CSV)
                <input
                  type="file"
                  accept=".pdf,.docx,.csv"
                  onChange={(e) => handleSelectInitialFile(e.target.files?.[0] ?? null)}
                  className="mt-1 block w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
                <span className="mt-1 block text-[11px] font-normal text-slate">
                  Auto-fetches tender details, clauses & bidder profiles.
                </span>
              </label>
              <label className="block text-sm font-medium text-ink">
                2nd File — Post-Bidding Round Details (PDF / CSV, optional)
                <input
                  type="file"
                  accept=".pdf,.docx,.csv"
                  onChange={(e) => setBiddingFile(e.target.files?.[0] ?? null)}
                  className="mt-1 block w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
                <span className="mt-1 block text-[11px] font-normal text-slate">
                  Extracts bidding sequence, amounts, collusion & winner suggestion.
                </span>
              </label>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="block text-sm text-ink">
                Reference code {initialFile && <span className="text-xs text-slate">(auto-filled)</span>}
                <input
                  required={!initialFile}
                  value={refCode}
                  onChange={(e) => setRefCode(e.target.value)}
                  placeholder="e.g. PWD-KA-2026-009"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm text-ink">
                Department {initialFile && <span className="text-xs text-slate">(auto-filled)</span>}
                <input
                  required={!initialFile}
                  value={department}
                  onChange={(e) => setDepartment(e.target.value)}
                  placeholder="e.g. Public Works Department"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm text-ink">
                Tender title {initialFile && <span className="text-xs text-slate">(auto-filled)</span>}
                <input
                  required={!initialFile}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. District Hospital 64-Slice CT Scanner Supply"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
              <label className="block text-sm text-ink">
                Estimated budget (INR) {initialFile && <span className="text-xs text-slate">(optional)</span>}
                <input
                  required={!initialFile}
                  type="number"
                  min="1"
                  step="0.01"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="e.g. 5000000 (₹50,00,000)"
                  className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                />
              </label>
            </div>
            <label className="block text-sm text-ink">
              Specification summary
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="e.g. OEM must have 10+ years ISO-13485 presence and ₹50 Cr average annual turnover..."
                className="mt-1 w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
              />
            </label>
            <DialogFooter>
              <Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" loading={creating}>
                Upload & screen tender
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Tabs defaultValue="awaiting">
        <TabsList>
          <TabsTrigger value="awaiting">
            Awaiting review ({awaitingReview.length})
          </TabsTrigger>
          <TabsTrigger value="all">
            All tenders ({tenders.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="awaiting">
          <DataState
            loading={loading}
            error={error}
            isEmpty={!loading && !error && awaitingReview.length === 0}
            onRetry={reload}
            emptyMessage="No tenders are currently awaiting clause review."
            emptyAction={
              <Button variant="primary" onClick={() => setShowCreate(true)}>
                Upload tender PDF / CSV
              </Button>
            }
          >
            <DataTable
              columns={columns}
              rows={awaitingReview}
              onRowClick={openTenderDetail}
            />
          </DataState>
        </TabsContent>

        <TabsContent value="all">
          <DataState
            loading={loading}
            error={error}
            isEmpty={!loading && !error && tenders.length === 0}
            onRetry={reload}
            emptyMessage="No tenders have been ingested yet."
            emptyAction={
              <Button variant="primary" onClick={() => setShowCreate(true)}>
                Upload tender PDF / CSV
              </Button>
            }
          >
            <DataTable
              columns={columns}
              rows={tenders}
              onRowClick={openTenderDetail}
            />
          </DataState>
        </TabsContent>
      </Tabs>

      {/* Tender detail & clause inspection sheet */}
      <Sheet open={Boolean(selectedTender)} onOpenChange={(open) => !open && setSelectedTender(null)}>
        <SheetContent side="right" className="w-full max-w-xl bg-panel">
          {selectedTender && (
            <div className="space-y-6 pt-2">
              <div className="border-b-2 border-ink pb-4">
                <div className="text-xs font-mono text-slate">{selectedTender.reference_code}</div>
                <SheetTitle className="mt-1 font-serif text-2xl font-medium text-ink">
                  {selectedTender.title}
                </SheetTitle>
                <SheetDescription className="mt-1 text-sm text-slate">
                  {selectedTender.department} · {formatINR(selectedTender.estimated_budget)} · Deadline{" "}
                  {formatDate(selectedTender.submission_deadline)}
                </SheetDescription>
                <div className="mt-3">
                  <StatusBadge status={selectedTender.publication_status} />
                </div>
              </div>

              {selectedTender.description && (
                <div className="border-b border-line pb-4">
                  <h3 className="font-serif text-base font-medium text-ink">Specification excerpt</h3>
                  <p className="mt-1 text-sm text-slate">{selectedTender.description}</p>
                </div>
              )}

              {/* Prominent Action Command Area */}
              <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-3.5 shadow-sm space-y-2.5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-slate">
                  Officer actions
                </div>
                <div className="flex flex-wrap gap-2.5">
                  <Button variant="primary" loading={runningAnalyze} onClick={handleRunAnalysis}>
                    Run clause analysis
                  </Button>

                  <label className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-[6px] border border-ink bg-[#FFFFFF] px-[18px] py-[10px] text-sm font-medium text-ink shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-ink hover:text-[#FFFFFF] hover:shadow active:scale-[0.95] whitespace-nowrap">
                    {uploadingDoc && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                    <span>{uploadingDoc ? "Uploading..." : "Upload revised PDF / DOCX"}</span>
                    <input
                      type="file"
                      accept=".pdf,.docx"
                      disabled={uploadingDoc}
                      onChange={handleUploadDocument}
                      className="sr-only"
                    />
                  </label>

                  <Button asChild variant="secondary">
                    <Link
                      to={`/cases?create=1&source=tender&tender_id=${encodeURIComponent(
                        selectedTender.id
                      )}&title=${encodeURIComponent(`Tender review escalation: ${selectedTender.title}`)}`}
                    >
                      Escalate to case
                    </Link>
                  </Button>
                </div>
              </div>

              {actionNotice && (
                <p className="rounded-[6px] border border-teal bg-[#FFFFFF] p-3 text-sm text-ink shadow-sm">
                  {actionNotice}
                </p>
              )}

              <Tabs defaultValue="screening">
                <TabsList>
                  <TabsTrigger value="screening">Screening & Findings</TabsTrigger>
                  <TabsTrigger value="review">
                    Officer Review ({publicationReview?.finding_reviews.length ?? 0})
                  </TabsTrigger>
                  <TabsTrigger value="revisions">
                    Revisions & History ({publicationReview?.documents.length ?? 0})
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="screening" className="space-y-4">
                  {workflowResult && (
                    <div className="space-y-3">
                      {workflowResult.candidate_recommendation && (
                        <div className="tg-surface tg-border-teal border-l-4 border-l-teal p-4 space-y-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-semibold uppercase tracking-wider text-teal">
                              Recommended Candidate Winner
                            </span>
                            <span className="rounded-full bg-[#CCFBF1] px-2.5 py-0.5 text-[11px] font-medium text-teal">
                              Confidence: {workflowResult.candidate_recommendation.confidence}
                            </span>
                          </div>
                          <div className="font-serif text-lg font-medium text-ink">
                            {workflowResult.candidate_recommendation.company_name}
                            {workflowResult.candidate_recommendation.final_bid_amount != null && (
                              <span className="ml-2 text-sm font-normal text-slate tabular-nums">
                                ({formatINR(workflowResult.candidate_recommendation.final_bid_amount)})
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-slate">
                            {workflowResult.candidate_recommendation.rationale}
                          </p>
                          <div className="pt-1">
                            <Link
                              to={`/bidders?q=${encodeURIComponent(
                                workflowResult.candidate_recommendation.company_name
                              )}`}
                              className="text-xs font-medium text-teal hover:underline"
                            >
                              Inspect candidate in Bidder network →
                            </Link>
                          </div>
                        </div>
                      )}

                      {workflowResult.flagged_companies.length > 0 && (
                        <div className="tg-surface tg-border-alert border-l-4 border-l-alert p-4 space-y-2.5">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-semibold uppercase tracking-wider text-alert">
                              Flagged Companies & Hidden Collaboration Alerts ({workflowResult.flagged_companies.length})
                            </span>
                            <span className="text-[11px] text-slate">
                              Engine: {workflowResult.legitimacy_engine}
                            </span>
                          </div>
                          <ul className="space-y-2">
                            {workflowResult.flagged_companies.map((flag, i) => (
                              <li key={i} className="rounded-[6px] border border-alert/25 bg-[#FFFFFF] p-3 text-xs space-y-1">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-ink">{flag.company_name}</span>
                                  <span className="uppercase text-[10px] font-semibold text-alert">
                                    {flag.severity} · {flag.pattern_type.replace(/_/g, " ")}
                                  </span>
                                </div>
                                <p className="text-ink">{flag.reason}</p>
                                <p className="text-slate">Evidence: {flag.evidence}</p>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {workflowResult.extracted_bidders.length > 0 && (
                        <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-3.5 text-xs space-y-1.5">
                          <div className="font-semibold text-ink">
                            Extracted Bidders ({workflowResult.extracted_bidders.length}) · Legitimacy check:{" "}
                            <span className="text-teal">{workflowResult.legitimacy_engine}</span>
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {workflowResult.extracted_bidders.map((b, idx) => (
                              <span
                                key={idx}
                                className="rounded-[4px] border border-line bg-panel px-2 py-0.5 text-[11px] text-ink"
                              >
                                {b.company_name}
                                {b.owner_name ? ` (Owner: ${b.owner_name})` : ""}
                                {b.experience_years != null ? ` · ${b.experience_years}y` : ""}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="flex items-center justify-between">
                    <h3 className="font-serif text-lg font-medium text-ink">Clause & price screening</h3>
                    {analysis && (
                      <span className="text-sm font-medium text-ink tabular-nums">
                        Risk score:{" "}
                        {analysis.risk_score !== null ? analysis.risk_score.toFixed(0) : "Insufficient data"}
                      </span>
                    )}
                  </div>

                  {analysisLoading ? (
                    <div className="space-y-2 py-1" aria-busy="true">
                      <div className="flex items-center gap-2 text-sm text-slate">
                        <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />
                        <span>Checking existing analysis...</span>
                      </div>
                      <Skeleton className="h-10 w-full" />
                      <Skeleton className="h-16 w-full" />
                    </div>
                  ) : analysis ? (
                    <div className="space-y-4">
                      <p className="text-sm text-ink">{analysis.summary}</p>
                      {analysis.price_deviation_pct !== null && (
                        <p className="text-xs text-slate tabular-nums">
                          Price deviation from historical benchmark:{" "}
                          {formatPercent(analysis.price_deviation_pct, true)}
                        </p>
                      )}
                      {renderClauseItems(analysis)}
                    </div>
                  ) : (
                    <p className="text-sm text-slate">
                      {analysisError || "No analysis run yet. Select Run clause analysis above."}
                    </p>
                  )}
                </TabsContent>

                <TabsContent value="review" className="space-y-5">
                  {publicationReview && publicationReview.finding_reviews.length > 0 ? (
                    <ul className="space-y-2.5">
                      {publicationReview.finding_reviews.map((fr) => (
                        <li key={fr.id} className="rounded-[6px] border border-line bg-[#FFFFFF] p-3.5 text-xs shadow-sm space-y-2">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-ink">{fr.finding_key}</span>
                            <span className="rounded-[4px] bg-panel px-2 py-0.5 uppercase tracking-wider text-slate">
                              {fr.review_status.replace(/_/g, " ")}
                            </span>
                          </div>
                          {fr.evidence && <p className="text-slate">Evidence: {fr.evidence}</p>}
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              disabled={decidingFindingId === fr.id}
                              onClick={() => handleFindingDecision(fr.id, "accepted")}
                              className="inline-flex items-center gap-1 cursor-pointer rounded-[6px] border border-ink bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-ink shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-ink hover:text-[#FFFFFF] hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                            >
                              {decidingFindingId === fr.id && <Loader2 className="h-3 w-3 animate-spin" />}
                              Accept
                            </button>
                            <button
                              type="button"
                              disabled={decidingFindingId === fr.id}
                              onClick={() => handleFindingDecision(fr.id, "revision_requested")}
                              className="cursor-pointer rounded-[6px] border border-review bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-ink shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-review hover:text-[#FFFFFF] hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                            >
                              Request revision
                            </button>
                            <button
                              type="button"
                              disabled={decidingFindingId === fr.id}
                              onClick={() => handleFindingDecision(fr.id, "escalated")}
                              className="cursor-pointer rounded-[6px] border border-alert bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-alert shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:bg-alert hover:text-[#FFFFFF] hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                            >
                              Escalate
                            </button>
                            <button
                              type="button"
                              disabled={decidingFindingId === fr.id}
                              onClick={() => handleFindingDecision(fr.id, "dismissed")}
                              className="cursor-pointer rounded-[6px] border border-line bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-slate shadow-sm transition-all duration-150 hover:-translate-y-[1px] hover:border-ink hover:text-ink hover:shadow active:translate-y-[1px] active:scale-[0.95] disabled:opacity-50"
                            >
                              Dismiss
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-slate">Run clause analysis to populate reviewable findings.</p>
                  )}

                  <div className="rounded-[6px] border border-line bg-[#FFFFFF] p-4 shadow-sm space-y-3">
                    <h3 className="font-serif text-base font-medium text-ink">Publication decision gate</h3>
                    <input
                      value={decisionReason}
                      onChange={(e) => setDecisionReason(e.target.value)}
                      placeholder="e.g. Approved after removing brand-specific OEM clause in Section 3.1"
                      className="w-full rounded-[4px] border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button
                        variant="primary"
                        loading={decidingStatus}
                        onClick={() => handlePublicationDecision(TenderPublicationStatus.APPROVED_FOR_PUBLICATION)}
                      >
                        Approve publication
                      </Button>
                      <Button
                        variant="secondary"
                        loading={decidingStatus}
                        onClick={() => handlePublicationDecision(TenderPublicationStatus.REVISION_REQUESTED)}
                      >
                        Request revision
                      </Button>
                      <Button
                        variant="destructive"
                        loading={decidingStatus}
                        onClick={() => handlePublicationDecision(TenderPublicationStatus.REJECTED)}
                      >
                        Reject
                      </Button>
                    </div>
                  </div>
                </TabsContent>

                <TabsContent value="revisions" className="space-y-4">
                  {publicationReview && publicationReview.revision_comparisons.length > 0 ? (
                    <div className="space-y-2">
                      <h3 className="font-serif text-base font-medium text-ink">Document revision comparison</h3>
                      {publicationReview.revision_comparisons.map((comp) => (
                        <div key={comp.id} className="rounded-[6px] border border-line bg-[#FFFFFF] p-3.5 text-xs shadow-sm space-y-1">
                          <div className="text-teal font-medium">
                            Resolved flags: {comp.resolved_flags.length > 0 ? comp.resolved_flags.join(", ") : "None"}
                          </div>
                          <div className="text-review font-medium">
                            Remaining flags: {comp.remaining_flags.length > 0 ? comp.remaining_flags.join(", ") : "None"}
                          </div>
                          <div className="text-slate">
                            +{comp.added_lines.length} added line(s) · -{comp.removed_lines.length} removed line(s)
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate">Upload a revised document version to compare changes.</p>
                  )}

                  {publicationReview && publicationReview.approval_history.length > 0 && (
                    <div className="space-y-2">
                      <h3 className="font-serif text-base font-medium text-ink">
                        Approval & decision history ({publicationReview.approval_history.length})
                      </h3>
                      <ul className="divide-y divide-line rounded-[6px] border border-line bg-[#FFFFFF] text-xs shadow-sm">
                        {publicationReview.approval_history.map((h) => (
                          <li key={h.id} className="p-3 space-y-0.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-ink">{h.action.replace(/_/g, " ")}</span>
                              <span className="text-slate">{formatDate(h.created_at)}</span>
                            </div>
                            <div className="text-slate">
                              {h.from_status} → <strong className="text-ink">{h.to_status}</strong>
                              {h.reason ? ` · ${h.reason}` : ""}
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </TabsContent>
              </Tabs>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
};
