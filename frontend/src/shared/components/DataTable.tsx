// Owner: Shared | Module: Frontend Components
import React from "react";
import { ArrowUpDown, ChevronRight } from "lucide-react";
import { cn } from "../../lib/utils";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "./ui/table";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  sortable?: boolean;
  render: (row: T) => React.ReactNode;
}

interface DataTableProps<T> {
  columns: DataTableColumn<T>[];
  rows: T[];
  emptyMessage?: string;
  sortKey?: string;
  sortDirection?: "asc" | "desc";
  onSort?: (key: string) => void;
  onRowClick?: (row: T) => void;
}

export function DataTable<T>({
  columns,
  rows,
  emptyMessage = "No records found.",
  sortKey,
  sortDirection = "desc",
  onSort,
  onRowClick,
}: DataTableProps<T>): React.ReactElement {
  return (
    <Table>
      <TableHeader>
        <TableRow className="hover:bg-paper">
          {columns.map((col) => {
            const isActiveSort = sortKey === col.key;
            return (
              <TableHead
                key={col.key}
                className={cn(col.align === "right" && "text-right")}
              >
                {col.sortable && onSort ? (
                  <button
                    type="button"
                    onClick={() => onSort(col.key)}
                    className={cn(
                      "inline-flex min-h-[32px] items-center gap-1.5 font-semibold text-slate hover:text-teal tg-focus-ring",
                      col.align === "right" && "ml-auto"
                    )}
                  >
                    <span>{col.header}</span>
                    <ArrowUpDown
                      className={cn(
                        "h-3.5 w-3.5 transition-transform duration-[180ms]",
                        isActiveSort && sortDirection === "asc" && "rotate-180 text-teal",
                        isActiveSort && sortDirection === "desc" && "text-teal"
                      )}
                    />
                  </button>
                ) : (
                  col.header
                )}
              </TableHead>
            );
          })}
          {onRowClick && <TableHead className="w-8" aria-label="Open details" />}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.length === 0 ? (
          <TableRow className="hover:bg-[#FFFFFF]">
            <TableCell colSpan={columns.length + (onRowClick ? 1 : 0)} className="py-10 text-center text-slate">
              {emptyMessage}
            </TableCell>
          </TableRow>
        ) : (
          rows.map((row, idx) => (
            <TableRow
              key={idx}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              tabIndex={onRowClick ? 0 : undefined}
              onKeyDown={
                onRowClick
                  ? (e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onRowClick(row);
                      }
                    }
                  : undefined
              }
              className={cn(
                onRowClick &&
                  "group cursor-pointer transition-colors duration-150 hover:bg-panel/80 tg-focus-ring"
              )}
            >
              {columns.map((col) => (
                <TableCell
                  key={col.key}
                  className={cn(col.align === "right" && "text-right tabular-nums")}
                >
                  {col.render(row)}
                </TableCell>
              ))}
              {onRowClick && (
                <TableCell className="w-8 text-right">
                  <ChevronRight
                    className="ml-auto h-4 w-4 text-slate/50 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-teal"
                    aria-hidden="true"
                  />
                </TableCell>
              )}
            </TableRow>
          ))
        )}
      </TableBody>
    </Table>
  );
}
