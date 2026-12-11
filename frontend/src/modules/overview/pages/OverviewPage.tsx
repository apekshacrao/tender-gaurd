// Owner: Shared | Module: Overview
import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bar,
  BarChart,
  Cell,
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
import { useReducedMotion } from "../../../shared/hooks/useReducedMotion";
import { formatCount, formatINR } from "../../../shared/utils/formatters";
import {
  overviewService,
  type OverviewFinding,
  type OverviewPayload,
} from "../services/overviewService";

const LIFECYCLE_STAGES = [
  { label: "Tender review", path: "/tenders" },
  { label: "Bidder network", path: "/bidders" },
  { label: "Cases", path: "/cases" },
  { label: "Contracts", path: "/contracts" },
];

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
    <div className="space-y-10">
      {/* Header & single animated hero motif */}
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Overview</h1>
          <p className="mt-2 text-base text-slate">
            See where procurement integrity attention is needed today and open the highest-priority finding.
          </p>
        </div>
        <ReactBitsMotif />
      </header>

      {/* Procurement lifecycle strip */}
      <nav aria-label="Procurement lifecycle stages" className="border-b border-line pb-4">
        <ol className="flex flex-wrap items-center gap-3 text-sm">
          {LIFECYCLE_STAGES.map((stage, idx) => (
            <li key={stage.path} className="flex items-center gap-3">
              <Link
                to={stage.path}
                className="inline-flex min-h-[44px] items-center justify-center whitespace-nowrap border border-line bg-panel px-[20px] py-[12px] text-ink hover:border-ink transition-colors duration-[180ms] tg-focus-ring"
              >
                {stage.label}
              </Link>
              {idx < LIFECYCLE_STAGES.length - 1 && (
                <span aria-hidden="true" className="text-slate">
                  →
                </span>
              )}
            </li>
          ))}
        </ol>
      </nav>

      {/* Three KPI figures */}
      <section aria-label="Key oversight indicators" className="grid grid-cols-1 gap-6 sm:grid-cols-3 border-b border-line pb-8">
        <div className="border-t-2 border-ink pt-3">
          <div className="text-sm text-slate">Monitored tenders</div>
          <div className="mt-1 font-serif text-3xl font-medium text-ink tabular-nums">
            {loading ? "—" : <CountUpValue value={data?.monitoredTenders ?? 0} />}
          </div>
        </div>
        <div className="border-t-2 border-ink pt-3">
          <div className="text-sm text-slate">Awaiting review</div>
          <div className="mt-1 font-serif text-3xl font-medium text-review tabular-nums">
            {loading ? "—" : <CountUpValue value={data?.awaitingReview ?? 0} />}
          </div>
        </div>
        <div className="border-t-2 border-ink pt-3">
          <div className="text-sm text-slate">Open cases</div>
          <div className="mt-1 font-serif text-3xl font-medium text-alert tabular-nums">
            {loading ? "—" : <CountUpValue value={data?.openCases ?? 0} />}
          </div>
        </div>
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
          emptyMessage="No operational tenders, alerts, open cases, or flagged contracts are recorded yet."
          emptyAction={
            <div className="flex flex-wrap gap-3">
              <Button asChild variant="primary">
                <Link to="/tenders">Register a tender</Link>
              </Button>
              <Button asChild variant="secondary">
                <Link to="/bidders">Explore bidder network</Link>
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

          <div className="h-56 w-full border border-line bg-panel p-4">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.resolutionBreakdown}
                margin={{ top: 10, right: 20, left: 20, bottom: 5 }}
              >
                <XAxis
                  dataKey="category"
                  stroke="var(--slate)"
                  tick={{ fill: "var(--ink)", fontSize: 13 }}
                />
                <YAxis
                  stroke="var(--slate)"
                  tick={{ fill: "var(--slate)", fontSize: 12 }}
                  tickFormatter={(v: number) => formatCount(v)}
                />
                <RechartsTooltip
                  formatter={(value: number) => [formatCount(value), "Profiles"]}
                  contentStyle={{
                    backgroundColor: "var(--panel)",
                    borderColor: "var(--ink)",
                    borderRadius: 0,
                    color: "var(--ink)",
                  }}
                />
                <Bar
                  dataKey="count"
                  animationDuration={400}
                  isAnimationActive={!reducedMotion}
                >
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
