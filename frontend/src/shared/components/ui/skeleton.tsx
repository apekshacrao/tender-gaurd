// Owner: Shared | Module: Frontend UI Primitives
import * as React from "react";
import { cn } from "../../../lib/utils";

export const Skeleton: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({
  className,
  ...props
}) => {
  return <div className={cn("tg-skeleton", className)} {...props} />;
};
