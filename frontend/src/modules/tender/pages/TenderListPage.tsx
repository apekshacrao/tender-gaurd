// Owner: Chinmay | Module: Tender
import React, { useState } from "react";
import { Link } from "react-router-dom";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../../shared/components/ui/tabs";
import type { TenderAnalysisDTO, TenderDTO } from "../../../shared/types/contracts";
import { TenderPublicationStatus } from "../../../shared/types/enums";
import { formatDate, formatINR, formatPercent } from "../../../shared/utils/formatters";
import { useTenders } from "../hooks/useTenders";
import { tenderService } from "../services/tenderService";

export const TenderListPage: React.FC = () => {
  const { tenders, loading, error, reload } = useTenders();
  const [selectedTender, setSelectedTender] = useState<TenderDTO | null>(null);
  const [analysis, setAnalysis] = useState<TenderAnalysisDTO | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [runningAnalyze, setRunningAnalyze] = useState(false);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  // Create tender form state
  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [refCode, setRefCode] = useState("");
  const [title, setTitle] = useState("");
  const [department, setDepartment] = useState("");
  const [budget, setBudget] = useState("");
  const [description, setDescription] = useState("");

  const awaitingReview = tenders.filter(
    (t) =>
      t.publication_status === TenderPublicationStatus.UNDER_REVIEW ||
      t.publication_status === TenderPublicationStatus.DRAFT
  );

  const openTenderDetail = async (tender: TenderDTO) => {
    setSelectedTender(tender);
    setAnalysis(null);
    setAnalysisError(null);
    setActionNotice(null);
    setAnalysisLoading(true);
    try {
      const existing = await tenderService.getAnalysis(tender.id);
      setAnalysis(existing);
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
    } catch (err) {
      setAnalysisError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setRunningAnalyze(false);
    }
  };

  const handleUploadDocument = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedTender) return;
    setUploadingDoc(true);
    setActionNotice(null);
    try {
      const doc = await tenderService.uploadDocument(selectedTender.id, file);
      setActionNotice(`Uploaded ${doc.file_name} (${doc.file_size_bytes} bytes). Run clause analysis to inspect extracted text.`);
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploadingDoc(false);
      e.target.value = "";
    }
  };

  const handleCreateTender = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      await tenderService.create({
        reference_code: refCode,
        title,
        department,
        description: description || undefined,
        estimated_budget: Number(budget),
        currency: "INR",
        publication_status: TenderPublicationStatus.UNDER_REVIEW,
      });
      setRefCode("");
      setTitle("");
      setDepartment("");
      setBudget("");
      setDescription("");
      setShowCreate(false);
      reload();
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Unable to register tender");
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
            Check each tender's clauses for brand locks, narrow specifications, and short deadlines.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button
            variant="secondary"
            onClick={() => setShowCreate((prev) => !prev)}
          >
            {showCreate ? "Close form" : "Register tender"}
          </Button>
          <Button asChild variant="primary">
            <Link to="/bidders">Inspect bidder network</Link>
          </Button>
        </div>
      </header>

      {showCreate && (
        <form
          onSubmit={handleCreateTender}
          className="border-t-2 border-b border-ink bg-panel p-6 space-y-4"
        >
          <h2 className="font-serif text-xl font-medium text-ink">Register tender for clause review</h2>
          {createError && (
            <p role="alert" className="text-sm text-alert">
              {createError}
            </p>
          )}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="block text-sm text-ink">
              Reference code
              <input
                required
                value={refCode}
                onChange={(e) => setRefCode(e.target.value)}
                placeholder="e.g. PWD-2026-009"
                className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
              />
            </label>
            <label className="block text-sm text-ink">
              Department
              <input
                required
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                placeholder="e.g. Public Works"
                className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
              />
            </label>
            <label className="block text-sm text-ink">
              Tender title
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. District Hospital Radiology Equipment"
                className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
              />
            </label>
            <label className="block text-sm text-ink">
              Estimated budget (INR)
              <input
                required
                type="number"
                min="1"
                step="0.01"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="e.g. 5000000"
                className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
              />
            </label>
          </div>
          <label className="block text-sm text-ink">
            Specification summary
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Paste clause text or technical eligibility rules to screen"
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            />
          </label>
          <div className="flex justify-end gap-3">
            <Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={creating}>
              Save tender
            </Button>
          </div>
        </form>
      )}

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
                Register tender for review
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
                Register first tender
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

              {/* Actions */}
              <div className="flex flex-wrap gap-3 border-b border-line pb-4">
                <Button variant="primary" loading={runningAnalyze} onClick={handleRunAnalysis}>
                  Run clause analysis
                </Button>

                <label className="inline-flex min-h-[44px] cursor-pointer items-center justify-center border border-ink px-[20px] py-[12px] text-sm font-medium text-ink hover:bg-paper whitespace-nowrap">
                  <span>{uploadingDoc ? "Uploading..." : "Upload RFP document"}</span>
                  <input
                    type="file"
                    accept=".pdf,.txt"
                    disabled={uploadingDoc}
                    onChange={handleUploadDocument}
                    className="sr-only"
                  />
                </label>
              </div>

              {actionNotice && (
                <p className="border border-teal bg-paper p-3 text-sm text-ink">{actionNotice}</p>
              )}

              {/* Flagged clauses */}
              <div className="space-y-3">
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
                  <p className="text-sm text-slate">Checking existing analysis...</p>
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
              </div>

              {/* Explicit API gaps for Mark reviewed & Escalate to case */}
              <div className="border-t-2 border-ink pt-4 space-y-3">
                <div className="flex flex-wrap gap-3">
                  <Button variant="secondary" disabled>
                    Mark reviewed
                  </Button>
                  <Button variant="destructive" disabled>
                    Escalate to case
                  </Button>
                </div>
                <p className="text-xs text-slate">
                  Not available from the API yet: updating tender status requires{" "}
                  <code>PATCH /api/v1/tenders/&#123;tender_id&#125;/status</code>, and{" "}
                  <code>POST /api/v1/investigations/cases</code> currently accepts{" "}
                  <code>source_module: "bidder" | "contracts"</code> only.
                </p>
              </div>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
};
