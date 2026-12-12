// Owner: Chinmay | Module: Tender
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Clock,
  Eye,
  Gavel,
  Lock,
  Network,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { DataState } from "../../../shared/components/DataState";
import { Button } from "../../../shared/components/ui/button";
import type {
  LiveBiddingStateDTO,
  TenderPublicationReviewDTO,
} from "../../../shared/types/contracts";
import { formatINR } from "../../../shared/utils/formatters";
import { tenderService } from "../services/tenderService";

function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export const PreBidFiltrationPage: React.FC = () => {
  const { tenderId } = useParams<{ tenderId: string }>();
  const navigate = useNavigate();
  const [state, setState] = useState<LiveBiddingStateDTO | null>(null);
  const [review, setReview] = useState<TenderPublicationReviewDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const [bidderQuery, setBidderQuery] = useState("");

  const loadData = useCallback(async () => {
    if (!tenderId) return;
    setLoading(true);
    setError(null);
    try {
      const [liveRes, revRes] = await Promise.all([
        tenderService.getLiveBidding(tenderId),
        tenderService.getReview(tenderId).catch(() => null),
      ]);
      setState(liveRes);
      setReview(revRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load pre-bid filtration report");
    } finally {
      setLoading(false);
    }
  }, [tenderId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Real-time countdown until bidding_start_at; auto-redirect to Live Bidding when reached
  useEffect(() => {
    if (!state || !tenderId) return;
    if (state.status === "ended") {
      setSecondsLeft(0);
      return;
    }
    const startMs = new Date(state.bidding_start_at).getTime();
    if (Number.isNaN(startMs)) return;

    const tick = () => {
      const diff = Math.ceil((startMs - Date.now()) / 1000);
      if (diff <= 0) {
        setSecondsLeft(0);
        navigate(`/tenders/${tenderId}/live`, { replace: true });
      } else {
        setSecondsLeft(diff);
      }
    };
    tick();
    const iv = window.setInterval(tick, 1000);
    return () => window.clearInterval(iv);
  }, [state, tenderId, navigate]);

  const prebid = state?.prebid;
  const extracted = prebid?.extracted_bidders ?? [];
  const filteredFake = prebid?.filtered_fake_companies ?? [];
  const sharedIps = prebid?.shared_ip_clusters ?? [];
  const awareness = prebid?.awareness_notices ?? [];
  const eligible = prebid?.eligible_bidders ?? [];

  const filteredEligible = useMemo(() => {
    const q = bidderQuery.trim().toLowerCase();
    if (!q) return eligible;
    return eligible.filter(
      (b) =>
        b.company_name.toLowerCase().includes(q) ||
        (b.owner_name ?? "").toLowerCase().includes(q) ||
        (b.ip_address ?? "").toLowerCase().includes(q) ||
        (b.registration_number ?? "").toLowerCase().includes(q)
    );
  }, [eligible, bidderQuery]);

  const clauses = review?.latest_analysis?.restrictive_clauses ?? [];

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/tenders"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-teal hover:underline tg-focus-ring"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Tender review
        </Link>
        {state?.upload_frozen && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-review/40 bg-[#FEF3C7] px-3 py-1 text-xs font-semibold text-review">
            <Lock className="h-3.5 w-3.5" aria-hidden="true" />
            Uploading frozen — bidding window started
          </span>
        )}
      </div>

      <DataState
        loading={loading}
        error={error}
        isEmpty={!loading && !error && !state}
        emptyMessage="Pre-bid filtration report not found."
        onRetry={loadData}
      >
        {state && (
          <>
            {/* Centered Pre-Bid Command Header */}
            <header className="tg-surface border-teal/30 bg-gradient-to-r from-[#EBF8F6] via-[#FFFFFF] to-[#EFF5FF] p-6 sm:p-8 space-y-5">
              <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
                <div className="space-y-2 max-w-3xl">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="rounded-md bg-ink px-2.5 py-1 font-mono text-xs font-semibold text-[#FFFFFF]">
                      {state.tender.reference_code}
                    </span>
                    <span className="rounded-full border border-teal/30 bg-[#CCFBF1] px-3 py-0.5 text-xs font-semibold text-teal">
                      Stage 1 · Pre-Bid Filtration & Awareness
                    </span>
                    <span className="text-xs text-slate">
                      Engine: <strong className="text-ink">{prebid?.legitimacy_engine ?? "deterministic"}</strong>
                    </span>
                  </div>
                  <h1 className="font-serif text-2xl sm:text-3xl font-semibold text-ink">
                    {state.tender.title}
                  </h1>
                  <p className="text-sm sm:text-base text-slate">
                    {state.tender.department} · Estimated Ceiling:{" "}
                    <strong className="text-ink tabular-nums">{formatINR(state.tender.estimated_budget)}</strong> ·
                    Auction Duration: <strong className="text-ink">{state.bidding_duration_minutes} min</strong>
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3 shrink-0">
                  <div className="rounded-[10px] border border-line bg-[#FFFFFF] px-4 py-2.5 text-center shadow-sm">
                    <div className="flex items-center justify-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate">
                      <Clock className="h-3.5 w-3.5 text-teal" aria-hidden="true" />
                      {state.status === "ended"
                        ? "Auction Ended"
                        : secondsLeft !== null && secondsLeft > 0
                          ? "Bidding Starts In"
                          : "Live Now"}
                    </div>
                    <div className="font-mono text-2xl font-semibold text-ink tabular-nums">
                      {secondsLeft !== null ? formatClock(secondsLeft) : "--:--"}
                    </div>
                  </div>
                  <Button asChild variant="primary">
                    <Link to={`/tenders/${state.tender.id}/live`}>
                      <Gavel className="h-4 w-4" aria-hidden="true" />
                      Enter Live Bidding Room
                    </Link>
                  </Button>
                </div>
              </div>

              <div className="rounded-[8px] border border-[#2563EB]/25 bg-[#EFF6FF] px-4 py-3 text-sm text-ink">
                <strong>Pre-Bid Policy Notice:</strong> Fake/forged entities are filtered out below before the auction
                begins. Legitimate companies with shared IPs, shared ownership, or historical ML patterns are surfaced
                for <strong>officer awareness only</strong>—no company is flagged until live bidding concludes. Once
                the start time is reached, uploads freeze and this page redirects automatically to the Live Bidding Room.
              </div>
            </header>

            {/* 4 KPI Summary Cards */}
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="tg-surface tg-border-ink p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate">
                  Companies Extracted
                </div>
                <div className="mt-1 font-serif text-3xl font-semibold text-ink tabular-nums">
                  {extracted.length}
                </div>
                <div className="mt-1 text-xs text-slate">From uploaded tender dossier</div>
              </div>
              <div className="tg-surface tg-border-alert p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-alert">
                  Filtered Fake Entities
                </div>
                <div className="mt-1 font-serif text-3xl font-semibold text-alert tabular-nums">
                  {filteredFake.length}
                </div>
                <div className="mt-1 text-xs text-slate">Excluded prior to auction</div>
              </div>
              <div className="tg-surface tg-border-review p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-review">
                  Shared IP / Subnet Clusters
                </div>
                <div className="mt-1 font-serif text-3xl font-semibold text-review tabular-nums">
                  {sharedIps.length}
                </div>
                <div className="mt-1 text-xs text-slate">Exact IP & /24 block matches</div>
              </div>
              <div className="tg-surface tg-border-teal p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-teal">
                  Cleared Eligible Bidders
                </div>
                <div className="mt-1 font-serif text-3xl font-semibold text-teal tabular-nums">
                  {eligible.length}
                </div>
                <div className="mt-1 text-xs text-slate">Authorized for live bidding</div>
              </div>
            </section>

            {/* Section 1: Filtered Fake Companies */}
            <section className="tg-surface border-l-4 border-l-alert p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="h-5 w-5 text-alert" aria-hidden="true" />
                  <h2 className="font-serif text-xl font-semibold text-ink">
                    1. Pre-Bid Filtration — Removed Fake / Forged Companies ({filteredFake.length})
                  </h2>
                </div>
                <span className="rounded-full bg-[#FEE2E2] px-3 py-1 text-xs font-semibold text-alert">
                  Excluded from Live Bidding
                </span>
              </div>
              {filteredFake.length === 0 ? (
                <p className="text-sm text-slate">
                  No forged or invalid shell entities were detected during pre-bid legitimacy checks.
                </p>
              ) : (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {filteredFake.map((fk, idx) => (
                    <div
                      key={idx}
                      className="rounded-[8px] border border-alert/30 bg-[#FEF2F2] p-4 space-y-1.5"
                    >
                      <div className="text-base font-semibold text-ink">{fk.company_name}</div>
                      <div className="text-sm font-medium text-alert">{fk.reason}</div>
                      <p className="text-sm text-ink/90">
                        <strong>Proof:</strong> {fk.proof}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Section 2: Shared IP Clusters & Awareness Notices */}
            <section className="tg-surface border-l-4 border-l-review p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Eye className="h-5 w-5 text-review" aria-hidden="true" />
                  <h2 className="font-serif text-xl font-semibold text-ink">
                    2. Pre-Bid Awareness — Shared IP, Ownership & Historical ML Signals ({sharedIps.length + awareness.length})
                  </h2>
                </div>
                <span className="rounded-full bg-[#FEF3C7] px-3 py-1 text-xs font-semibold text-review">
                  Awareness Only — Not Flagged Yet
                </span>
              </div>

              {sharedIps.length > 0 && (
                <div className="space-y-3">
                  <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate">
                    <Network className="h-4 w-4 text-review" aria-hidden="true" />
                    Shared IP Address & Subnet Clusters ({sharedIps.length})
                  </h3>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    {sharedIps.map((cl, idx) => (
                      <div
                        key={idx}
                        className="rounded-[8px] border border-review/35 bg-[#FFFBEB] p-4 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-base font-semibold text-ink">{cl.ip_address}</span>
                          <span className="rounded bg-[#FEF3C7] px-2 py-0.5 text-xs font-semibold uppercase text-review">
                            {cl.cluster_type.replace(/_/g, " ")}
                          </span>
                        </div>
                        <p className="text-sm text-ink">{cl.proof}</p>
                        <div className="flex flex-wrap gap-1.5">
                          {cl.companies.map((c) => (
                            <span
                              key={c}
                              className="rounded border border-review/30 bg-[#FFFFFF] px-2 py-0.5 text-xs font-medium text-ink"
                            >
                              {c}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {awareness.length > 0 ? (
                <div className="space-y-3">
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-slate">
                    Suspicious Activity & Registry Justification Notices ({awareness.length})
                  </h3>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {awareness.map((n, idx) => (
                      <div
                        key={idx}
                        className="rounded-[8px] border border-line bg-[#FFFFFF] p-4 space-y-1.5 shadow-sm"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-ink">{n.title}</span>
                          <span className="rounded bg-panel px-2 py-0.5 text-[11px] font-medium uppercase text-slate">
                            {n.category.replace(/_/g, " ")}
                          </span>
                        </div>
                        <p className="text-sm text-slate">
                          <strong className="text-ink">Justification:</strong> {n.proof}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-sm text-slate">No pre-bid awareness notices detected.</p>
              )}
            </section>

            {/* Section 3: Cleared Eligible Bidders */}
            <section className="tg-surface border-l-4 border-l-teal p-6 space-y-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-5 w-5 text-teal" aria-hidden="true" />
                  <h2 className="font-serif text-xl font-semibold text-ink">
                    3. Cleared Bidders Entering Live Auction ({eligible.length})
                  </h2>
                </div>
                <div className="relative w-full sm:w-72">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate" />
                  <input
                    value={bidderQuery}
                    onChange={(e) => setBidderQuery(e.target.value)}
                    placeholder="Filter by company, owner, CIN, or IP..."
                    className="w-full rounded-[6px] border border-line bg-paper pl-9 pr-3 py-2 text-sm text-ink tg-focus-ring"
                  />
                </div>
              </div>

              <div className="max-h-96 overflow-y-auto rounded-[8px] border border-line">
                <table className="w-full border-collapse text-left text-sm">
                  <thead className="sticky top-0 bg-panel border-b border-line text-xs uppercase tracking-wider text-slate">
                    <tr>
                      <th className="px-4 py-3">Company</th>
                      <th className="px-4 py-3">Owner / Director</th>
                      <th className="px-4 py-3">Experience</th>
                      <th className="px-4 py-3">CIN / Registration</th>
                      <th className="px-4 py-3">Submission IP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line bg-[#FFFFFF]">
                    {filteredEligible.map((b, idx) => (
                      <tr key={idx} className="hover:bg-panel/60">
                        <td className="px-4 py-3 font-medium text-ink">{b.company_name}</td>
                        <td className="px-4 py-3 text-slate">{b.owner_name || "N/A"}</td>
                        <td className="px-4 py-3 tabular-nums text-ink">
                          {b.experience_years != null ? `${b.experience_years} yrs` : "N/A"}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-slate">
                          {b.registration_number || "Pending"}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-ink">
                          {b.ip_address || "Not declared"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Section 4: Pre-Bid Tender Clause Findings */}
            {clauses.length > 0 && (
              <section className="tg-surface p-6 space-y-3">
                <h2 className="font-serif text-xl font-semibold text-ink">
                  4. Pre-Bid Tender Document Clause Findings ({clauses.length})
                </h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {clauses.map((c, idx) => (
                    <div key={idx} className="rounded-[8px] border border-line bg-panel/50 p-4 text-sm space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-ink">{String(c.category ?? "Clause")}</span>
                        <span className="text-xs font-semibold uppercase text-review">{String(c.severity ?? "review")}</span>
                      </div>
                      <p className="text-slate">{String(c.explanation ?? "")}</p>
                      <p className="text-xs italic text-ink">Evidence: “{String(c.evidence ?? "")}”</p>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </DataState>
    </div>
  );
};
