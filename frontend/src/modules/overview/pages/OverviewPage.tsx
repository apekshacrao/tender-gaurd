// Owner: Shared | Module: Overview
import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Database,
  FileSearch,
  FolderKanban,
  Loader2,
  Upload,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bar,
  BarChart,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CountUpValue } from "../../../shared/components/CountUpValue";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { ReactBitsMotif } from "../../../shared/components/ReactBitsMotif";
import { SeverityDot } from "../../../shared/components/SeverityDot";
import { Button } from "../../../shared/components/ui/button";
import { Skeleton } from "../../../shared/components/ui/skeleton";
import { useReducedMotion } from "../../../shared/hooks/useReducedMotion";
import { formatCount, formatINR } from "../../../shared/utils/formatters";
import {
  overviewService,
  type OverviewFinding,
  type OverviewPayload,
} from "../services/overviewService";

export const OverviewPage: React.FC = () => {
  const navigate = useNavigate();
  const reducedMotion = useReducedMotion();
  const [data, setData] = useState<OverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(() => {
    setLoading(true);
    setError(null);
    overviewService
      .fetchOverview()
      .then((res) => setData(res))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const topFinding = data?.findings[0] ?? null;

  const columns: DataTableColumn<OverviewFinding>[] = [
    {
      key: "severity",
      header: "Severity",
      render: (row) => (
        <SeverityDot
          tone={row.severity}
          label={row.severity === "high" ? "High" : "Needs review"}
        />
      ),
    },
    {
      key: "module",
      header: "Module",
      render: (row) => <span className="text-slate">{row.moduleLabel}</span>,
    },
    {
      key: "evidence",
      header: "Finding & evidence",
      render: (row) => (
        <div>
          <div className="font-medium text-ink">{row.title}</div>
          <div className="text-xs text-slate">{row.evidence}</div>
        </div>
      ),
    },
    {
      key: "value",
      header: "Value",
      align: "right",
      render: (row) => (row.valueNum !== null ? formatINR(row.valueNum) : "—"),
    },
  ];

  return (
    <div className="space-y-8">
      {/* Command Hero Banner */}
      <header className="tg-surface border-teal/30 bg-gradient-to-r from-[#EBF8F6] via-[#FFFFFF] to-[#EFF5FF] p-6 flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-2 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-teal/30 bg-[#EBF5F5] px-3 py-1 text-xs font-medium text-teal">
            <span className="tg-live-dot" aria-hidden="true" />
            Preventive Vigilance Command Center
          </div>
          <h1 className="font-serif text-3xl font-medium text-ink">
            Procurement Integrity Overview
          </h1>
          <p className="text-sm sm:text-base text-slate">
            Monitor pre-bid restrictive clauses, bidder collusion networks, open vigilance cases, and post-award contract escalations in one unified workspace.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <ReactBitsMotif />
          <Button asChild variant="primary">
            <Link to="/tenders?upload=1">
              <Upload className="h-4 w-4" aria-hidden="true" />
              Upload tender PDF / CSV
            </Link>
          </Button>
          <Button asChild variant="secondary">
            <Link to="/bidders">Inspect bidder network</Link>
          </Button>
        </div>
      </header>

      {/* Four live intelligence KPI figures */}
      <section aria-label="Key oversight indicators" className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <div className="tg-surface tg-border-teal tg-card-interactive border-l-4 border-l-teal p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate">
              Bidder rows analyzed
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#CCFBF1] text-teal">
              <Database className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
          <div className="mt-2 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? <Skeleton className="mt-1 h-9 w-32" /> : <CountUpValue value={data?.datasetRows ?? 0} />}
          </div>
          <div className="mt-1 text-xs text-slate">Historical procurement corpus</div>
        </div>

        <div className="tg-surface tg-border-review tg-card-interactive border-l-4 border-l-review p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate">
              Profiles needing review
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#FEF3C7] text-review">
              <AlertTriangle className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
          <div className="mt-2 font-serif text-3xl font-medium text-review tabular-nums">
            {loading ? <Skeleton className="mt-1 h-9 w-24" /> : <CountUpValue value={data?.profilesNeedingReview ?? 0} />}
          </div>
          <div className="mt-1 text-xs text-slate">Entity resolution queue</div>
        </div>

        <div className="tg-surface tg-border-ink tg-card-interactive border-l-4 border-l-[#2563EB] p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate">
              Monitored tenders
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#DBEAFE] text-[#2563EB]">
              <FileSearch className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
          <div className="mt-2 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? <Skeleton className="mt-1 h-9 w-20" /> : <CountUpValue value={data?.monitoredTenders ?? 0} />}
          </div>
          <div className="mt-1 text-xs text-slate">Active pre-bid screenings</div>
        </div>

        <div className="tg-surface tg-border-alert tg-card-interactive border-l-4 border-l-alert p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate">
              Open investigation cases
            </span>
            <span className="flex h-8 w-8 items-center justify-center rounded-[8px] bg-[#FEE2E2] text-alert">
              <FolderKanban className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
          <div
            className={`mt-2 font-serif text-3xl font-medium tabular-nums ${
              (data?.openCases ?? 0) > 0 ? "text-alert" : "text-ink"
            }`}
          >
            {loading ? <Skeleton className="mt-1 h-9 w-20" /> : <CountUpValue value={data?.openCases ?? 0} />}
          </div>
          <div className="mt-1 text-xs text-slate">Escalated vigilance dossiers</div>
        </div>
      </section>

      {/* Officer Work Queue */}
      <section aria-label="Officer work queue" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Link
          to="/tenders"
          className="group tg-surface tg-border-teal tg-card-interactive p-4 tg-focus-ring"
        >
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate">
            <span>Work queue · Tenders</span>
            <ArrowUpRight className="h-3.5 w-3.5 text-slate/60 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-teal" />
          </div>
          <div className="mt-1.5 font-serif text-lg font-medium text-ink">
            {loading ? "Loading..." : `${formatCount(data?.awaitingReview ?? 0)} awaiting review`}
          </div>
          <div className="mt-1 text-xs text-teal font-medium">Open Tender review →</div>
        </Link>
        <Link
          to="/cases"
          className="group tg-surface tg-border-alert tg-card-interactive p-4 tg-focus-ring"
        >
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate">
            <span>Work queue · Cases</span>
            <ArrowUpRight className="h-3.5 w-3.5 text-slate/60 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-teal" />
          </div>
          <div className="mt-1.5 font-serif text-lg font-medium text-ink">
            {loading ? "Loading..." : `${formatCount(data?.openCases ?? 0)} open investigations`}
          </div>
          <div className="mt-1 text-xs text-teal font-medium">Open Investigation workbench →</div>
        </Link>
        <Link
          to="/contracts"
          className="group tg-surface tg-border-review tg-card-interactive p-4 tg-focus-ring"
        >
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate">
            <span>Work queue · Contracts</span>
            <ArrowUpRight className="h-3.5 w-3.5 text-slate/60 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-teal" />
          </div>
          <div className="mt-1.5 font-serif text-lg font-medium text-ink">Variation approvals</div>
          <div className="mt-1 text-xs text-teal font-medium">Open Contract oversight →</div>
        </Link>
        <Link
          to="/reports"
          className="group tg-surface tg-border-ink tg-card-interactive p-4 tg-focus-ring"
        >
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate">
            <span>Work queue · Audit</span>
            <ArrowUpRight className="h-3.5 w-3.5 text-slate/60 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-teal" />
          </div>
          <div className="mt-1.5 font-serif text-lg font-medium text-ink">Central audit trail</div>
          <div className="mt-1 text-xs text-teal font-medium">View audit events →</div>
        </Link>
      </section>

      {/* Ranked priority findings table */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h2 className="font-serif text-2xl font-medium text-ink">Highest-priority findings</h2>
          <Button asChild variant="primary">
            <Link to={topFinding ? topFinding.targetPath : "/tenders"}>
              Review the top finding
            </Link>
          </Button>
        </div>

        <DataState
          loading={loading}
          error={error}
          isEmpty={!loading && !error && (data?.findings.length ?? 0) === 0}
          onRetry={loadOverview}
          emptyMessage="No uploaded tenders or open investigation cases yet. Upload a tender PDF/CSV to run pre-bid clause analysis, or inspect historical bidder patterns."
          emptyAction={
            <div className="flex flex-wrap gap-3">
              <Button asChild variant="primary">
                <Link to="/tenders?upload=1">Upload tender PDF / CSV</Link>
              </Button>
              <Button asChild variant="secondary">
                <Link to="/bidders">Inspect bidder network</Link>
              </Button>
            </div>
          }
        >
          <DataTable
            columns={columns}
            rows={data?.findings ?? []}
            onRowClick={(row) => navigate(row.targetPath)}
          />
        </DataState>
      </section>

      {/* Grouped count chart from /api/v1/intelligence/overview */}
      {loading && (
        <section className="border-t-2 border-ink pt-6 space-y-4" aria-busy="true">
          <div className="flex items-center gap-2 text-sm text-slate">
            <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />
            <span>Loading distribution chart...</span>
          </div>
          <Skeleton className="h-64 w-full" />
        </section>
      )}
      {!loading && !error && data && data.resolutionBreakdown.length > 0 && (
        <section className="border-t-2 border-ink pt-6 space-y-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h2 className="font-serif text-xl font-medium text-ink">
                Bidder entity resolution distribution
              </h2>
              <p className="text-sm text-slate">
                Grouped counts across {formatCount(data.datasetRows)} historical bidder feature rows from intelligence overview.
              </p>
            </div>
            <Link
              to="/bidders"
              className="text-sm font-medium text-teal hover:underline tg-focus-ring"
            >
              Inspect bidder network
            </Link>
          </div>

          <div className="tg-surface h-72 w-full p-5">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.resolutionBreakdown}
                margin={{ top: 26, right: 20, left: 20, bottom: 5 }}
              >
                <XAxis
                  dataKey="category"
                  stroke="var(--slate)"
                  tick={{ fill: "var(--ink)", fontSize: 13 }}
                />
                <YAxis
                  scale="log"
                  domain={[1, "auto"]}
                  allowDataOverflow
                  stroke="var(--slate)"
                  tick={{ fill: "var(--slate)", fontSize: 12 }}
                  tickFormatter={(v: number) => formatCount(v)}
                />
                <RechartsTooltip
                  formatter={(_value: number, _name: string, props: { payload?: { count?: number } }) => [
                    formatCount(props?.payload?.count ?? 0),
                    "Profiles",
                  ]}
                  contentStyle={{
                    backgroundColor: "#FFFFFF",
                    borderColor: "var(--line)",
                    borderRadius: 8,
                    boxShadow: "0 8px 20px rgba(20,32,43,0.08)",
                    color: "var(--ink)",
                  }}
                />
                <Bar
                  dataKey="plotCount"
                  radius={[6, 6, 0, 0]}
                  animationDuration={400}
                  isAnimationActive={!reducedMotion}
                >
                  <LabelList
                    dataKey="count"
                    position="top"
                    formatter={(value: number) => formatCount(value)}
                    style={{ fill: "var(--ink)", fontSize: 12, fontWeight: 500 }}
                  />
                  {data.resolutionBreakdown.map((entry) => (
                    <Cell
                      key={entry.category}
                      fill={
                        entry.category === "Resolved"
                          ? "var(--teal)"
                          : entry.category === "Needs review"
                            ? "var(--review)"
                            : "var(--slate)"
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
    </div>
  );
};
