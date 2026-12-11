// Owner: Shared | Module: Frontend UI Primitives
import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "../../../lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1.5 border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      tone: {
        neutral: "border-line bg-panel text-ink",
        info: "border-teal bg-panel text-teal",
        review: "border-review bg-panel text-review",
        alert: "border-alert bg-panel text-alert",
        solid: "border-ink bg-ink text-paper",
      },
    },
    defaultVariants: {
      tone: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export const Badge: React.FC<BadgeProps> = ({ className, tone, ...props }) => {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
};
