// Owner: Shared | Module: Frontend Components
import React from "react";
import { Badge } from "./ui/badge";
import { SeverityDot, type SeverityTone } from "./SeverityDot";

interface StatusBadgeProps {
  status: string;
}

const TONE_MAP: Record<string, { badge: "neutral" | "info" | "review" | "alert" | "solid"; dot?: SeverityTone }> = {
  draft: { badge: "neutral" },
  under_review: { badge: "review", dot: "review" },
  needs_review: { badge: "review", dot: "review" },
  pending_information: { badge: "review", dot: "review" },
  published: { badge: "info", dot: "info" },
  active: { badge: "info", dot: "info" },
  resolved: { badge: "info", dot: "info" },
  verified: { badge: "info", dot: "info" },
  qualified: { badge: "info" },
  completed: { badge: "neutral" },
  closed: { badge: "neutral" },
  dismissed: { badge: "neutral" },
  new: { badge: "review", dot: "review" },
  open: { badge: "review", dot: "review" },
  assigned: { badge: "info", dot: "info" },
  investigating: { badge: "review", dot: "review" },
  escalated: { badge: "alert", dot: "high" },
  high: { badge: "alert", dot: "high" },
  critical: { badge: "alert", dot: "high" },
  rejected: { badge: "alert", dot: "high" },
  terminated: { badge: "alert", dot: "high" },
  cancelled: { badge: "alert", dot: "high" },
  suspended: { badge: "review", dot: "review" },
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status }) => {
  const key = status.toLowerCase();
  const mapped = TONE_MAP[key] ?? { badge: "neutral" as const };
  const label = key.replace(/_/g, " ");
  const sentenceCase = label.charAt(0).toUpperCase() + label.slice(1);

  return (
    <Badge tone={mapped.badge}>
      {mapped.dot && <SeverityDot tone={mapped.dot} />}
      <span>{sentenceCase}</span>
    </Badge>
  );
};
