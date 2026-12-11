// Owner: Shared | Module: Frontend Components
import React from "react";
import { Loader2 } from "lucide-react";
import { Button } from "./ui/button";
import { Skeleton } from "./ui/skeleton";

interface DataStateProps {
  loading: boolean;
  error: string | null;
  isEmpty: boolean;
  onRetry: () => void;
  emptyMessage: string;
  emptyAction?: React.ReactNode;
  skeletonRows?: number;
  children: React.ReactNode;
}

export const DataState: React.FC<DataStateProps> = ({
  loading,
  error,
  isEmpty,
  onRetry,
  emptyMessage,
  emptyAction,
  skeletonRows = 4,
  children,
}) => {
  if (loading) {
    return (
      <div aria-busy="true" aria-label="Loading content" className="space-y-3 py-2">
        <div className="flex items-center gap-2 text-sm text-slate">
          <Loader2 className="h-4 w-4 animate-spin text-teal" aria-hidden="true" />
          <span>Loading intelligence data...</span>
        </div>
        {Array.from({ length: skeletonRows }).map((_, idx) => (
          <Skeleton key={idx} className="h-12 w-full" />
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        className="border-t-2 border-b border-alert bg-panel p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"
      >
        <div>
          <p className="font-serif text-base font-medium text-ink">Unable to load records</p>
          <p className="mt-1 text-sm text-slate">{error}</p>
        </div>
        <Button variant="secondary" onClick={onRetry}>
          Retry request
        </Button>
      </div>
    );
  }

  if (isEmpty) {
    return (
      <div className="border-t border-b border-line bg-panel p-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-ink">{emptyMessage}</p>
        {emptyAction && <div className="shrink-0">{emptyAction}</div>}
      </div>
    );
  }

  return <>{children}</>;
};
