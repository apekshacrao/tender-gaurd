// Owner: Chinmay | Module: Tender
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  Gavel,
  Lock,
  Pause,
  Play,
  ShieldAlert,
  ShieldCheck,
  TrendingDown,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DataState } from "../../../shared/components/DataState";
import { StatusBadge } from "../../../shared/components/StatusBadge";
import { Button } from "../../../shared/components/ui/button";
import type { LiveBiddingStateDTO } from "../../../shared/types/contracts";
import { formatDate, formatINR } from "../../../shared/utils/formatters";
import { tenderService } from "../services/tenderService";

function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export const LiveBiddingPage: React.FC = () => {
  const { tenderId } = useParams<{ tenderId: string }>();
  const [state, setState] = useState<LiveBiddingStateDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ticking, setTicking] = useState(false);
  const tickingRef = useRef(false);
  const finalizingRef = useRef(false);
  const [finalizing, setFinalizing] = useState(false);
  const [autoStream, setAutoStream] = useState(true);
  const [countdown, setCountdown] = useState<number>(0);
  const [phase, setPhase] = useState<"scheduled" | "live" | "ended">("live");

  const loadState = useCallback(async () => {
    if (!tenderId) return;
    try {
      const res = await tenderService.getLiveBidding(tenderId);
      setState(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load live bidding room");
    } finally {
      setLoading(false);
    }
  }, [tenderId]);

  useEffect(() => {
    loadState();
  }, [loadState]);

  const handleTick = useCallback(async () => {
    if (!tenderId || tickingRef.current || finalizingRef.current) return;
    tickingRef.current = true;
    setTicking(true);
    try {
      const updated = await tenderService.tickLiveBidding(tenderId);
      setState(updated);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to record live bid";
      if (msg.toLowerCase().includes("already ended")) {
        setAutoStream(false);
        await loadState();
      } else {
        setError(msg);
      }
    } finally {
      tickingRef.current = false;
      setTicking(false);
    }
  }, [tenderId, loadState]);

  const handleFinalize = useCallback(async () => {
    if (!tenderId || finalizingRef.current) return;
    finalizingRef.current = true;
    setFinalizing(true);
    setAutoStream(false);
    try {
      const updated = await tenderService.finalizeLiveBidding(tenderId);
      setState(updated);
      setPhase("ended");
      setCountdown(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to finalize bidding");
    } finally {
      finalizingRef.current = false;
      setFinalizing(false);
    }
  }, [tenderId]);

  // Real-time wall-clock countdown & automatic post-bid finalization when duration ends
  useEffect(() => {
    if (!state) return;
    if (state.live.status === "ended" || state.live.final_report) {
      setPhase("ended");
      setCountdown(0);
      return;
    }

    const startMs = new Date(state.bidding_start_at).getTime();
    const durationMs = Math.max(1, state.bidding_duration_minutes || 5) * 60_000;
    const endMs = startMs + durationMs;

    const updateClock = () => {
      const now = Date.now();
      if (now >= endMs) {
        setPhase("ended");
        setCountdown(0);
        if (!finalizingRef.current) {
          handleFinalize();
        }
      } else if (now >= startMs || state.live.status === "live") {
        setPhase("live");
        setCountdown(Math.max(0, Math.ceil((endMs - now) / 1000)));
      } else {
        setPhase("scheduled");
        setCountdown(Math.max(0, Math.ceil((startMs - now) / 1000)));
      }
    };

    updateClock();
    const timer = window.setInterval(updateClock, 1000);
    return () => window.clearInterval(timer);
  }, [state?.bidding_start_at, state?.bidding_duration_minutes, state?.live.status, state?.live.final_report, handleFinalize]);

  // Continuously stream live GeM ticks across all eligible companies while live
  useEffect(() => {
    if (!autoStream || phase === "ended") return;
    const iv = window.setInterval(() => {
      handleTick();
    }, 1800);
    return () => window.clearInterval(iv);
  }, [autoStream, phase, handleTick]);

  const latestPoint = useMemo(() => {
    const series = state?.live.anomaly_series ?? [];
    return series.length > 0 ? series[series.length - 1] : null;
  }, [state]);

  const leaderboard = state?.live.leaderboard ?? [];
  const reversedBids = useMemo(() => [...(state?.live.bids ?? [])].reverse(), [state]);
  const finalReport = state?.live.final_report ?? null;

  const downloadJsonReport = () => {
    if (!state) return;
    const blob = new Blob([JSON.stringify(state, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${state.tender.reference_code}-vigilance-report.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadHtmlReport = () => {
    if (!state || !finalReport) return;
    const html = `<!doctype html>
<html><head><meta charset="utf-8"><title>${state.tender.reference_code} — Post-Bidding Vigilance Report</title>
<style>body{font-family:Inter,system-ui,sans-serif;max-width:920px;margin:32px auto;color:#0F172A;line-height:1.55}
h1,h2{margin-bottom:6px} .card{border:1px solid #CBD5E1;border-radius:8px;padding:16px;margin:14px 0}
.alert{border-color:#DC2626;background:#FEF2F2} .ok{border-color:#0D9488;background:#F0FDFA}
table{width:100%;border-collapse:collapse;margin-top:8px} th,td{border:1px solid #CBD5E1;padding:8px;text-align:left;font-size:13px}
</style></head><body>
<h1>TenderGuard Post-Bidding Vigilance Report</h1>
<p><strong>Tender:</strong> ${state.tender.reference_code} — ${state.tender.title} (${state.tender.department})<br/>
<strong>Estimated Budget:</strong> ${formatINR(state.tender.estimated_budget)} | <strong>Finalized:</strong> ${finalReport.finalized_at}</p>
<div class="card ${finalReport.winner_status === "flagged_winner" ? "alert" : "ok"}">
<h2>Outcome: ${finalReport.winner_status === "flagged_winner" ? "FLAGGED WINNER DETECTED" : "GENUINE VERIFIED WINNER"}</h2>
${finalReport.winner ? `<p><strong>L1 Bidder:</strong> ${finalReport.winner.company_name} (${formatINR(finalReport.winner.latest_bid)})</p>` : ""}
${finalReport.next_legit_candidate ? `<p><strong>Recommended Next Legitimate Bidder:</strong> ${finalReport.next_legit_candidate.company_name} (${formatINR(finalReport.next_legit_candidate.latest_bid)}) — ${finalReport.next_legit_candidate.justification}</p>` : ""}
${finalReport.future_recommendation ? `<p><strong>Future Procurement Recommendation:</strong> ${finalReport.future_recommendation}</p>` : ""}
</div>
<h2>All Suspicious Activities Observed (${finalReport.all_suspicious_companies.length})</h2>
${finalReport.all_suspicious_companies.map((s) => `<div class="card alert"><strong>${s.company_name}</strong> (IP: ${s.ip_address || "N/A"})<ul>${[...s.past_ml_proof, ...s.live_bidding_proof].map((p) => `<li>${p}</li>`).join("")}</ul></div>`).join("") || "<p>None detected.</p>"}
<h2>Final Leaderboard</h2>
<table><thead><tr><th>Rank</th><th>Company</th><th>Latest Bid</th><th>% vs Estimate</th></tr></thead><tbody>
${finalReport.leaderboard.map((r) => `<tr><td>${r.rank}</td><td>${r.company_name}</td><td>${formatINR(r.latest_bid)}</td><td>${r.pct_vs_estimate}%</td></tr>`).join("")}
</tbody></table></body></html>`;
    const blob = new Blob([html], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${state.tender.reference_code}-vigilance-report.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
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
            Pre-bid upload interface frozen (auction window active)
          </span>
        )}
      </div>

      <DataState
        loading={loading}
        error={error}
        isEmpty={!loading && !error && !state}
        emptyMessage="Live bidding room not found for this tender."
        onRetry={loadState}
      >
        {state && (
          <>
            {/* GeM-Style Auction Header */}
            <header className="tg-surface border-teal/30 bg-gradient-to-r from-[#EBF8F6] via-[#FFFFFF] to-[#EFF5FF] p-6 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-xs font-semibold text-slate">
                    {state.tender.reference_code}
                  </span>
                  {phase === "live" ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-teal/30 bg-[#CCFBF1] px-2.5 py-0.5 text-xs font-semibold text-teal">
                      <span className="tg-live-dot" aria-hidden="true" />
                      GeM Live Reverse Auction
                    </span>
                  ) : phase === "ended" ? (
                    <StatusBadge status="completed" />
                  ) : (
                    <StatusBadge status="under_review" />
                  )}
                </div>
                <h1 className="font-serif text-2xl sm:text-3xl font-medium text-ink">
                  {state.tender.title}
                </h1>
                <p className="text-sm text-slate">
                  {state.tender.department} · L1 Ceiling Estimate:{" "}
                  <strong className="text-ink tabular-nums">{formatINR(state.tender.estimated_budget)}</strong>
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <div className="rounded-[8px] border border-line bg-[#FFFFFF] px-4 py-2 text-center shadow-sm">
                  <div className="flex items-center justify-center gap-1 text-[11px] uppercase tracking-wider text-slate">
                    <Clock className="h-3 w-3" aria-hidden="true" />
                    {phase === "ended" ? "Auction Closed" : phase === "scheduled" ? "Starts in" : "Time Remaining"}
                  </div>
                  <div className="font-mono text-xl font-semibold text-ink tabular-nums">
                    {phase === "ended" ? "00:00" : formatClock(countdown)}
                  </div>
                </div>

                {phase !== "ended" && (
                  <>
                    <Button
                      variant="secondary"
                      onClick={() => setAutoStream((prev) => !prev)}
                    >
                      {autoStream ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                      {autoStream ? "Pause Auto-Bids" : "Resume Auto-Bids"}
                    </Button>
                    <Button variant="secondary" loading={ticking} onClick={handleTick}>
                      <Gavel className="h-4 w-4" />
                      Simulate Bid
                    </Button>
                    <Button variant="primary" loading={finalizing} onClick={handleFinalize}>
                      End Bidding & Analyze
                    </Button>
                  </>
                )}
              </div>
            </header>

            {/* Stock-Market-Style Leading Company Anomaly Graph + Live Leader Status */}
            <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="lg:col-span-8 tg-surface p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Activity className="h-4 w-4 text-teal" aria-hidden="true" />
                      <h2 className="font-serif text-xl font-medium text-ink">
                        Leading Bidder Live Integrity & Anomaly Monitor
                      </h2>
                    </div>
                    <p className="text-xs text-slate mt-0.5">
                      Stock-market style real-time integrity index (0–100) for the active L1 leader. Falling below the{" "}
                      <strong className="text-alert">Lower Bound (50)</strong> indicates detected coordination or bid anomalies.
                    </p>
                  </div>
                  {latestPoint && (
                    <span
                      className={`rounded-full border px-3 py-1 text-xs font-semibold tabular-nums ${
                        latestPoint.integrity_index < 50
                          ? "border-alert/35 bg-[#FEE2E2] text-alert"
                          : "border-teal/35 bg-[#CCFBF1] text-teal"
                      }`}
                    >
                      Leader: {latestPoint.leader_company} · {latestPoint.integrity_index}/100
                    </span>
                  )}
                </div>

                <div className="h-72 w-full">
                  {state.live.anomaly_series.length === 0 ? (
                    <div className="flex h-full items-center justify-center rounded-[8px] border border-dashed border-line bg-panel/60 text-sm text-slate">
                      Waiting for first live bid tick (auto-streaming or click “Simulate Bid”)...
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart
                        data={state.live.anomaly_series}
                        margin={{ top: 16, right: 20, left: 0, bottom: 5 }}
                      >
                        <defs>
                          <linearGradient id="tgIntegrityFill" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#0D9488" stopOpacity={0.25} />
                            <stop offset="95%" stopColor="#0D9488" stopOpacity={0.02} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="time_label" stroke="#475569" tick={{ fontSize: 12 }} />
                        <YAxis domain={[0, 100]} stroke="#475569" tick={{ fontSize: 12 }} />
                        <RechartsTooltip
                          contentStyle={{
                            backgroundColor: "#FFFFFF",
                            borderColor: "#CBD5E1",
                            borderRadius: 8,
                            boxShadow: "0 8px 20px rgba(15,23,42,0.08)",
                          }}
                          formatter={(val: number) => [`${val}/100`, "Integrity Index"]}
                          labelFormatter={(label: string, payload) => {
                            const pt = payload?.[0]?.payload;
                            return pt ? `${label} · Leader: ${pt.leader_company} (${formatINR(pt.leader_bid)})` : label;
                          }}
                        />
                        <ReferenceLine
                          y={50}
                          stroke="#DC2626"
                          strokeDasharray="6 4"
                          strokeWidth={2}
                          label={{ value: "Lower Bound (50)", position: "insideBottomRight", fill: "#DC2626", fontSize: 11 }}
                        />
                        <Area
                          type="monotone"
                          dataKey="integrity_index"
                          fill="url(#tgIntegrityFill)"
                          stroke="none"
                        />
                        <Line
                          type="monotone"
                          dataKey="integrity_index"
                          stroke={latestPoint && latestPoint.integrity_index < 50 ? "#DC2626" : "#0D9488"}
                          strokeWidth={2.5}
                          dot={{ r: 4, fill: "#FFFFFF", strokeWidth: 2 }}
                          activeDot={{ r: 6 }}
                        />
                      </ComposedChart>
                    </ResponsiveContainer>
                  )}
                </div>

                {latestPoint && (
                  <div
                    className={`rounded-[8px] border p-3.5 text-sm space-y-1 ${
                      latestPoint.integrity_index < 50
                        ? "border-alert/35 bg-[#FEF2F2] text-ink"
                        : "border-teal/30 bg-[#F0FDFA] text-ink"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
                      <span className="flex items-center gap-1.5">
                        {latestPoint.integrity_index < 50 ? (
                          <TrendingDown className="h-4 w-4 text-alert" aria-hidden="true" />
                        ) : (
                          <CheckCircle2 className="h-4 w-4 text-teal" aria-hidden="true" />
                        )}
                        {latestPoint.integrity_index < 50
                          ? `Suspicious Activity Detected on L1 Leader (${latestPoint.leader_company})`
                          : `L1 Leader (${latestPoint.leader_company}) Operating Within Normal Bounds`}
                      </span>
                      {latestPoint.coordinating_companies.length > 0 && (
                        <span className="text-xs font-medium text-alert">
                          Coordinating with: {latestPoint.coordinating_companies.join(", ")}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate">{latestPoint.reason}</p>
                  </div>
                )}
              </div>

              {/* Right Column: Live L1 Leaderboard (Fixed-height Scrollable Box) */}
              <div className="lg:col-span-4 tg-surface p-5 flex flex-col space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="font-serif text-xl font-medium text-ink">GeM L1 Leaderboard</h2>
                  <span className="rounded-full bg-panel border border-line px-2.5 py-0.5 text-xs font-medium text-slate tabular-nums">
                    {leaderboard.length} active
                  </span>
                </div>
                {leaderboard.length === 0 ? (
                  <p className="text-sm text-slate">No bids placed yet.</p>
                ) : (
                  <div className="h-[410px] overflow-y-auto rounded-[8px] border border-line/70 bg-panel/40 p-2 pr-1.5">
                    <ul className="space-y-2">
                      {leaderboard.map((row) => (
                        <li
                          key={row.company_name}
                          className={`rounded-[8px] border p-3 text-sm ${
                            row.rank === "L1"
                              ? "border-teal/45 bg-[#F0FDFA] shadow-sm"
                              : "border-line bg-[#FFFFFF]"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="flex items-center gap-2 min-w-0 font-semibold text-ink">
                              <span
                                className={`shrink-0 inline-block rounded px-1.5 py-0.5 font-mono text-[11px] text-[#FFFFFF] ${
                                  row.rank === "L1" ? "bg-teal" : "bg-ink"
                                }`}
                              >
                                {row.rank}
                              </span>
                              <span className="truncate" title={row.company_name}>
                                {row.company_name}
                              </span>
                            </span>
                            <span className="shrink-0 whitespace-nowrap font-mono font-semibold text-ink tabular-nums">
                              {formatINR(row.latest_bid)}
                            </span>
                          </div>
                          <div className="mt-1 flex items-center justify-between text-xs text-slate tabular-nums">
                            <span>Round {row.round_number}</span>
                            <span>{row.pct_vs_estimate > 0 ? `+${row.pct_vs_estimate}%` : `${row.pct_vs_estimate}%`} vs est.</span>
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </section>

            {/* Live Bid Stream */}
            <section className="tg-surface p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-serif text-xl font-medium text-ink">
                  Live Bidding Sequence ({reversedBids.length})
                </h2>
                <span className="text-xs text-slate">Updated in real time</span>
              </div>
              {reversedBids.length === 0 ? (
                <p className="text-sm text-slate">No bids recorded yet.</p>
              ) : (
                <div className="max-h-64 overflow-y-auto divide-y divide-line border border-line rounded-[8px]">
                  {reversedBids.map((b) => (
                    <div key={b.sequence_order} className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5 text-sm">
                      <div className="flex items-center gap-3">
                        <span className="font-mono text-xs text-slate">#{b.sequence_order}</span>
                        <span className="rounded bg-panel px-2 py-0.5 text-xs font-medium text-slate">
                          Round {b.round_number}
                        </span>
                        <span className="font-medium text-ink">{b.company_name}</span>
                      </div>
                      <div className="flex items-center gap-4 tabular-nums">
                        <span className="font-mono font-semibold text-ink">{formatINR(b.bid_amount)}</span>
                        <span className="text-xs text-slate">{formatDate(b.timestamp)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Post-Bidding Final Report & Downloadable Output */}
            {finalReport && (
              <section className="tg-surface border-2 border-ink p-6 space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line pb-4">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wider text-teal">
                      Post-Bidding Vigilance Output
                    </div>
                    <h2 className="font-serif text-2xl font-medium text-ink">
                      Final Auction Analysis & Downloadable Report
                    </h2>
                  </div>
                  <div className="flex flex-wrap gap-2.5">
                    <Button variant="primary" onClick={downloadHtmlReport}>
                      <FileText className="h-4 w-4" />
                      Download Report (HTML)
                    </Button>
                    <Button variant="secondary" onClick={downloadJsonReport}>
                      <Download className="h-4 w-4" />
                      Download Raw Data (JSON)
                    </Button>
                  </div>
                </div>

                {/* Winner Evaluation */}
                {finalReport.winner_status === "flagged_winner" && finalReport.winner ? (
                  <div className="rounded-[8px] border-2 border-alert bg-[#FEF2F2] p-5 space-y-3">
                    <div className="flex items-center gap-2 text-alert font-semibold">
                      <ShieldAlert className="h-5 w-5" aria-hidden="true" />
                      FLAGGED WINNER: {finalReport.winner.company_name} ({formatINR(finalReport.winner.latest_bid)})
                    </div>
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
                      <div className="rounded bg-[#FFFFFF] p-3 border border-alert/25 space-y-1">
                        <div className="font-semibold text-ink">Past ML / Pre-Bid Proof</div>
                        {finalReport.winner.past_ml_proof.length === 0 ? (
                          <p className="text-slate">New company — no prior historical records.</p>
                        ) : (
                          <ul className="list-disc pl-4 text-ink space-y-1">
                            {finalReport.winner.past_ml_proof.map((p, i) => (
                              <li key={i}>{p}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                      <div className="rounded bg-[#FFFFFF] p-3 border border-alert/25 space-y-1">
                        <div className="font-semibold text-ink">Live Bidding Proof</div>
                        {finalReport.winner.live_bidding_proof.length === 0 ? (
                          <p className="text-slate">Flagged via pre-bid IP/ML proof.</p>
                        ) : (
                          <ul className="list-disc pl-4 text-ink space-y-1">
                            {finalReport.winner.live_bidding_proof.map((p, i) => (
                              <li key={i}>{p}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>

                    {finalReport.next_legit_candidate && (
                      <div className="rounded-[6px] border border-teal/40 bg-[#F0FDFA] p-4 space-y-1">
                        <div className="text-xs font-semibold uppercase tracking-wider text-teal">
                          Recommended Next Legitimate Bidder
                        </div>
                        <div className="font-serif text-lg font-medium text-ink">
                          {finalReport.next_legit_candidate.company_name} (
                          {formatINR(finalReport.next_legit_candidate.latest_bid)})
                        </div>
                        <p className="text-xs text-ink">{finalReport.next_legit_candidate.justification}</p>
                      </div>
                    )}
                  </div>
                ) : finalReport.winner_status === "genuine_winner" && finalReport.winner ? (
                  <div className="rounded-[8px] border-2 border-teal bg-[#F0FDFA] p-5 space-y-2">
                    <div className="flex items-center gap-2 text-teal font-semibold">
                      <ShieldCheck className="h-5 w-5" aria-hidden="true" />
                      GENUINE VERIFIED WINNER: {finalReport.winner.company_name} ({formatINR(finalReport.winner.latest_bid)})
                    </div>
                    <p className="text-sm text-ink">{finalReport.future_recommendation}</p>
                  </div>
                ) : null}

                {/* All Suspicious Activities (regardless of win/loss) */}
                <div className="space-y-3">
                  <h3 className="font-serif text-lg font-medium text-ink flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-alert" aria-hidden="true" />
                    Suspicious / Flagged Companies ({finalReport.all_suspicious_companies.length})
                  </h3>
                  {finalReport.all_suspicious_companies.length === 0 ? (
                    <p className="text-sm text-slate">No suspicious bidding activities detected during this auction.</p>
                  ) : (
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      {finalReport.all_suspicious_companies.map((susp) => (
                        <div key={susp.company_name} className="rounded-[8px] border border-alert/35 bg-[#FEF2F2] p-4 text-xs space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-sm text-ink">
                              {susp.rank && (
                                <span className="mr-1.5 rounded bg-alert px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#FFFFFF]">
                                  {susp.rank}
                                </span>
                              )}
                              {susp.company_name}
                            </span>
                            <span className="font-mono text-alert font-semibold tabular-nums">
                              {susp.latest_bid != null ? formatINR(susp.latest_bid) : "No bid"}
                              {susp.pct_vs_estimate != null ? ` (${susp.pct_vs_estimate}%)` : ""}
                            </span>
                          </div>
                          <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate">
                            <span>Owner: <strong className="text-ink">{susp.owner_name || "N/A"}</strong></span>
                            <span>Exp: <strong className="text-ink">{susp.experience_years ?? 0} yrs</strong></span>
                            <span className="font-mono">CIN: {susp.registration_number || "Pending"}</span>
                            <span className="font-mono">IP: {susp.ip_address || "N/A"}</span>
                          </div>
                          <ul className="list-disc pl-4 text-ink space-y-1">
                            {[...susp.past_ml_proof, ...susp.live_bidding_proof].map((item, idx) => (
                              <li key={idx}>{item}</li>
                            ))}
                          </ul>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Verified Genuine Companies */}
                <div className="space-y-3 border-t border-line pt-4">
                  <h3 className="font-serif text-lg font-medium text-ink flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-teal" aria-hidden="true" />
                    Verified Genuine Companies ({finalReport.genuine_companies?.length ?? 0})
                  </h3>
                  {!finalReport.genuine_companies || finalReport.genuine_companies.length === 0 ? (
                    <p className="text-sm text-slate">No verified genuine bidders recorded.</p>
                  ) : (
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
                      {finalReport.genuine_companies.map((gen) => (
                        <div key={gen.company_name} className="rounded-[8px] border border-teal/30 bg-[#F0FDFA] p-3.5 text-xs space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-sm text-ink">{gen.company_name}</span>
                            {gen.rank && (
                              <span className="rounded bg-teal px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#FFFFFF]">
                                {gen.rank}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center justify-between text-ink tabular-nums">
                            <span className="font-mono font-semibold">
                              {gen.latest_bid != null ? formatINR(gen.latest_bid) : "No bid placed"}
                            </span>
                            <span className="font-mono text-slate">IP: {gen.ip_address || "N/A"}</span>
                          </div>
                          <div className="text-slate">
                            Owner: <strong className="text-ink">{gen.owner_name || "N/A"}</strong> · Exp: {gen.experience_years ?? 0}y · CIN: <span className="font-mono">{gen.registration_number || "N/A"}</span>
                          </div>
                          <p className="text-slate">{gen.verification_proof}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Pre-Bid Filtered Fake Entities */}
                {finalReport.filtered_fake_companies.length > 0 && (
                  <div className="space-y-2 border-t border-line pt-4">
                    <h3 className="font-serif text-base font-medium text-ink">
                      Pre-Bid Excluded Fake / Forged Entities ({finalReport.filtered_fake_companies.length})
                    </h3>
                    <div className="grid grid-cols-1 gap-2 md:grid-cols-3 text-xs">
                      {finalReport.filtered_fake_companies.map((fk, idx) => (
                        <div key={idx} className="rounded-[6px] border border-alert/25 bg-[#FFFFFF] p-3 space-y-1">
                          <div className="font-semibold text-ink">{fk.company_name}</div>
                          <div className="text-alert">{fk.reason}</div>
                          <div className="text-slate">{fk.proof}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Handoff to Investigation & Contract Intelligence */}
                <div className="flex flex-wrap gap-3 border-t border-line pt-4">
                  <Button asChild variant="primary">
                    <Link
                      to={`/cases?create=1&source=tender&tender_id=${encodeURIComponent(
                        state.tender.id
                      )}&title=${encodeURIComponent(`Post-bidding vigilance: ${state.tender.title}`)}`}
                    >
                      Escalate to Investigation Case
                    </Link>
                  </Button>
                  <Button asChild variant="secondary">
                    <Link to="/contracts">Register Contract</Link>
                  </Button>
                </div>
              </section>
            )}
          </>
        )}
      </DataState>
    </div>
  );
};
