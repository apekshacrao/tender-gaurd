// Owner: Shared | Module: Frontend Components
import React from "react";

interface StatusBadgeProps {
  status: string;
}

const STATUS_STYLES: Record<string, string> = {
  draft: "bg-slate-800 text-slate-300 border-slate-700",
  under_review: "bg-amber-950/60 text-amber-300 border-amber-800",
  published: "bg-sky-950/60 text-sky-300 border-sky-800",
  active: "bg-emerald-950/60 text-emerald-300 border-emerald-800",
  verified: "bg-emerald-950/60 text-emerald-300 border-emerald-800",
  qualified: "bg-emerald-950/60 text-emerald-300 border-emerald-800",
  resolved: "bg-emerald-950/60 text-emerald-300 border-emerald-800",
  closed: "bg-slate-800 text-slate-300 border-slate-700",
  completed: "bg-emerald-950/60 text-emerald-300 border-emerald-800",
  new: "bg-indigo-950/60 text-indigo-300 border-indigo-800",
  open: "bg-indigo-950/60 text-indigo-300 border-indigo-800",
  assigned: "bg-cyan-950/60 text-cyan-300 border-cyan-800",
  investigating: "bg-amber-950/60 text-amber-300 border-amber-800",
  escalated: "bg-rose-950/60 text-rose-300 border-rose-800",
  rejected: "bg-rose-950/60 text-rose-300 border-rose-800",
  terminated: "bg-rose-950/60 text-rose-300 border-rose-800",
  cancelled: "bg-rose-950/60 text-rose-300 border-rose-800",
  suspended: "bg-orange-950/60 text-orange-300 border-orange-800",
  dismissed: "bg-slate-800 text-slate-400 border-slate-700",
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status }) => {
  const normalized = status.toLowerCase();
  const style = STATUS_STYLES[normalized] ?? "bg-slate-800 text-slate-200 border-slate-700";

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${style}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
};
