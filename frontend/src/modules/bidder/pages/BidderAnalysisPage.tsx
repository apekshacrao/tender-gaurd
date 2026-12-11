// Owner: Vishal | Module: Bidder
import React, { useState } from "react";
import { Loader2 } from "lucide-react";
import { Link } from "react-router-dom";
import { DataState } from "../../../shared/components/DataState";
import { DataTable, type DataTableColumn } from "../../../shared/components/DataTable";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import { Button } from "../../../shared/components/ui/button";
import { Skeleton } from "../../../shared/components/ui/skeleton";
import type { BidderSummaryDTO } from "../../../shared/types/contracts";
import { formatCount, formatDate, formatINR } from "../../../shared/utils/formatters";
import { BidderNetworkGraph } from "../components/BidderNetworkGraph";
import { useBidderOverview } from "../hooks/useBidderOverview";

export const BidderAnalysisPage: React.FC = () => {
  const {
    searchQuery,
    setSearchQuery,
    minAwards,
    setMinAwards,
    bidders,
    selectedBidder,
    setSelectedBidder,
    selectById,
    relationships,
    participations,
    awards,
    awardsUnavailableNote,
    loadingList,
    loadingDetail,
    error,
    reload,
  } = useBidderOverview();

  const [draftQuery, setDraftQuery] = useState(searchQuery);
  const [minSharedWeight, setMinSharedWeight] = useState(1);

  const handleFilterSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchQuery(draftQuery);
  };

  const columns: DataTableColumn<BidderSummaryDTO>[] = [
    {
      key: "name",
      header: "Company",
      render: (row) => (
        <div>
          <div className="font-medium text-ink">{row.bidder_display_name || row.bidder_id}</div>
          <div className="font-mono text-xs text-slate">{row.matched_cin || row.bidder_id}</div>
        </div>
      ),
    },
    {
      key: "tenders",
      header: "Observed tenders",
      align: "right",
      render: (row) => formatCount(row.observed_tenders_count),
    },
    {
      key: "awards",
      header: "Awards won",
      align: "right",
      render: (row) => formatCount(row.awards_received_count),
    },
    {
      key: "value",
      header: "Total awarded",
      align: "right",
      render: (row) => formatINR(row.total_awarded_value),
    },
    {
      key: "status",
      header: "Identity status",
      render: (row) => <StatusBadge status={row.resolution_status} />,
    },
  ];

  return (
    <div className="space-y-8">
      <header className="border-b-2 border-ink pb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-medium text-ink">Bidder network</h1>
          <p className="mt-2 text-base text-slate">
            Inspect NetworkX repeat pairings, shared awarding organisations, and winner-rotation warning signals for human review.
          </p>
        </div>
        <Button asChild variant="primary">
          <Link
            to={
              selectedBidder
                ? `/cases?create=1&source=bidder&title=${encodeURIComponent(
                    `Bidder alert review: ${selectedBidder.bidder_display_name || selectedBidder.bidder_id}`
                  )}`
                : "/cases?create=1&source=bidder"
            }
          >
            Create investigation case
          </Link>
        </Button>
      </header>

      {/* Filters */}
      <form
        onSubmit={handleFilterSubmit}
        className="border-t border-b border-line bg-panel p-4 flex flex-wrap items-end gap-4"
      >
        <label className="flex-1 min-w-[200px] text-sm text-ink">
          Search company or CIN
          <input
            value={draftQuery}
            onChange={(e) => setDraftQuery(e.target.value)}
            placeholder="e.g. Pyrotech Electronics or U31909DL2004PTC..."
            className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
          />
        </label>

        <label className="w-44 text-sm text-ink">
          Minimum awards
          <input
            type="number"
            min={0}
            max={1000}
            value={minAwards}
            onChange={(e) => setMinAwards(Math.max(0, Number(e.target.value) || 0))}
            placeholder="e.g. 5"
            className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tabular-nums tg-focus-ring"
          />
        </label>

        <label className="w-52 text-sm text-ink">
          Minimum pairing weight ({minSharedWeight})
          <input
            type="range"
            min={1}
            max={8}
            value={minSharedWeight}
            onChange={(e) => setMinSharedWeight(Number(e.target.value))}
            className="mt-3 w-full accent-teal"
          />
        </label>

        <Button type="submit" variant="secondary" loading={loadingList}>
          Apply filters
        </Button>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            const target = "PYROTECH ELECTRONICS PRIVATE LIMITED";
            setDraftQuery(target);
            setSearchQuery(target);
          }}
        >
          Focus: PYROTECH ELECTRONICS PRIVATE LIMITED
        </Button>
      </form>

      {/* Graph + Side Panel */}
      <DataState
        loading={loadingList}
        error={error}
        isEmpty={!loadingList && !error && bidders.length === 0}
        onRetry={reload}
        emptyMessage="No bidders matched the current minimum awards or search filter."
        emptyAction={
          <Button
            variant="secondary"
            onClick={() => {
              setDraftQuery("");
              setSearchQuery("");
              setMinAwards(0);
            }}
          >
            Reset filters
          </Button>
        }
      >
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="lg:col-span-7 space-y-3">
            <h2 className="font-serif text-xl font-medium text-ink">
              Supplier relationship graph
            </h2>
            <BidderNetworkGraph
              centerBidder={selectedBidder}
              observations={relationships?.observations ?? []}
              participations={participations}
              minSharedWeight={minSharedWeight}
              onSelectEntity={selectById}
            />
          </div>

          {/* Side panel listing selected company's shared tenders & observations */}
          <aside className="lg:col-span-5 border-t-2 border-ink bg-panel p-5 space-y-4">
            <div className="border-b border-line pb-3">
              <div className="text-xs text-slate">Selected company</div>
              <h2 className="mt-0.5 font-serif text-xl font-medium text-ink">
                {selectedBidder?.bidder_display_name || selectedBidder?.bidder_id || "None"}
              </h2>
              {selectedBidder && (
                <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate tabular-nums">
                  <span>Graph degree: {formatCount(relationships?.graph_degree ?? 0)}</span>
                  <span>
                    Rotation partners: {formatCount(relationships?.org_rotation_partner_count ?? 0)}
                  </span>
                </div>
              )}
            </div>

            {loadingDetail ? (
              <div className="space-y-3" aria-busy="true">
                <div className="flex items-center gap-2 text-sm text-slate">
                  <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />
                  <span>Loading company intelligence...</span>
                </div>
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : (
              <>
                {(() => {
                  const deg = relationships?.graph_degree ?? 0;
                  const rot = relationships?.org_rotation_partner_count ?? 0;
                  const obsCount = relationships?.observations.length ?? 0;
                  const rawScore = Math.min(100, deg * 8 + rot * 14 + obsCount * 10 + (awards.length > 10 ? 15 : 0));
                  const tier =
                    rawScore >= 75
                      ? { label: "High", cls: "bg-[#FEE2E2] text-alert border-alert/30" }
                      : rawScore >= 50
                        ? { label: "Elevated", cls: "bg-[#FEF3C7] text-review border-review/30" }
                        : rawScore >= 25
                          ? { label: "Moderate", cls: "bg-[#DBEAFE] text-[#2563EB] border-[#2563EB]/30" }
                          : { label: "Low", cls: "bg-[#CCFBF1] text-teal border-teal/30" };
                  return (
                    <div className="rounded-[8px] border border-teal/30 bg-[#FFFFFF] p-3.5 shadow-sm space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate">
                          Detective Dossier · Review Priority
                        </span>
                        <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold tabular-nums ${tier.cls}`}>
                          {rawScore}/100 · {tier.label}
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed text-ink">
                        <strong>Look at this company first, and here is why:</strong>{" "}
                        {obsCount > 0 || rot > 0
                          ? `Exhibits ${obsCount} structural signal(s), ${rot} rotation partner(s), and graph degree ${deg} across ${awards.length} observed award(s).`
                          : `Currently shows ${deg} graph connection(s) across ${awards.length} observed award(s); continue routine monitoring.`}
                      </p>
                    </div>
                  );
                })()}

                <div className="space-y-2">
                  <h3 className="font-serif text-base font-medium text-ink">
                    Observed shared tenders & awards ({awards.length})
                  </h3>
                  {awards.length === 0 ? (
                    <p className="text-sm text-slate">
                      {awardsUnavailableNote || "No tender award records returned for this company."}
                    </p>
                  ) : (
                    <ul className="divide-y divide-line border-t border-b border-line max-h-56 overflow-y-auto">
                      {awards.slice(0, 8).map((award) => (
                        <li key={award.internal_id} className="py-2.5 text-sm">
                          <div className="flex items-baseline justify-between gap-2">
                            <span className="font-medium text-ink truncate">
                              {award.tender_id || award.internal_id}
                            </span>
                            <span className="tabular-nums text-xs text-ink shrink-0">
                              {formatINR(award.contract_value_amount)}
                            </span>
                          </div>
                          <div className="text-xs text-slate truncate">
                            {award.organisation_name || "Organisation undisclosed"} ·{" "}
                            {formatDate(award.contract_date || award.aoc_date)}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="space-y-2">
                  <h3 className="font-serif text-base font-medium text-ink">
                    Warning signals & alerts for review ({relationships?.observations.length ?? 0})
                  </h3>
                  {!relationships || relationships.observations.length === 0 ? (
                    <p className="text-sm text-slate">
                      No structural warning signals recorded for this bidder.
                    </p>
                  ) : (
                    <ul className="space-y-2 max-h-48 overflow-y-auto">
                      {relationships.observations.slice(0, 5).map((obs) => (
                        <li
                          key={obs.observation_id}
                          className="border border-line bg-paper p-2.5 text-xs text-ink"
                        >
                          <div className="font-medium">
                            {obs.relationship_type.replace(/_/g, " ")} → {obs.related_entity_key}
                          </div>
                          <p className="mt-1 text-slate">{obs.interpretation}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            )}
          </aside>
        </div>

        {/* Selectable bidder table */}
        <section className="space-y-3 pt-4">
          <h2 className="font-serif text-xl font-medium text-ink">
            Bidders matching filter ({bidders.length})
          </h2>
          <DataTable
            columns={columns}
            rows={bidders}
            onRowClick={(row) => setSelectedBidder(row)}
          />
        </section>
      </DataState>
    </div>
  );
};
