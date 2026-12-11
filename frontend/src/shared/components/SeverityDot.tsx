// Owner: Shared | Module: Frontend Components
import React from "react";
import { cn } from "../../lib/utils";

export type SeverityTone = "high" | "review" | "info" | "neutral";

interface SeverityDotProps {
  tone: SeverityTone;
  label?: string;
}

export const SeverityDot: React.FC<SeverityDotProps> = ({ tone, label }) => {
  const colorClass =
    tone === "high"
      ? "bg-alert tg-severity-pulse-once"
      : tone === "review"
        ? "bg-review"
        : tone === "info"
          ? "bg-teal"
          : "bg-slate";

  return (
    <span className="inline-flex items-center gap-2">
      <span
        aria-hidden="true"
        className={cn("inline-block h-2.5 w-2.5 rounded-full shrink-0", colorClass)}
      />
      {label && <span className="text-sm text-ink">{label}</span>}
    </span>
  );
};
