"use client";

import * as React from "react";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { EmptyState } from "./states";

export interface TableColumn<T> {
  key: string;
  header: string;
  unit?: string;
  align?: "left" | "right";
  sortable?: boolean;
  sortValue?: (row: T) => string | number;
  render: (row: T) => React.ReactNode;
}

export interface DataTableProps<T> {
  caption: string;
  columns: TableColumn<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  pageSize?: number;
  emptyTitle?: string;
  emptyDescription?: string;
}

export function DataTable<T>({
  caption,
  columns,
  rows,
  rowKey,
  pageSize = 25,
  emptyTitle = "No rows to display",
  emptyDescription = "Run a calculation or load a sample fixture to populate this table.",
}: DataTableProps<T>) {
  const [sortColKey, setSortColKey] = React.useState<string | null>(null);
  const [sortDir, setSortDir] = React.useState<"asc" | "desc">("asc");
  const [page, setPage] = React.useState(0);

  const sortedRows = React.useMemo(() => {
    if (!sortColKey) return rows;
    const col = columns.find((c) => c.key === sortColKey);
    if (!col?.sortValue) return rows;
    const getVal = col.sortValue;
    return [...rows].sort((a, b) => {
      const av = getVal(a);
      const bv = getVal(b);
      if (av < bv) return sortDir === "asc" ? -1 : 1;
      if (av > bv) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
  }, [rows, columns, sortColKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(sortedRows.length / pageSize));
  const clampedPage = Math.min(page, totalPages - 1);
  const pagedRows = sortedRows.slice(clampedPage * pageSize, (clampedPage + 1) * pageSize);

  function toggleSort(colKey: string) {
    if (sortColKey === colKey) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortColKey(colKey);
      setSortDir("asc");
    }
    setPage(0);
  }

  if (rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  return (
    <div className="rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] overflow-hidden">
      <div className="sm:hidden border-b border-[var(--border-default)] bg-[var(--bg-canvas)] px-3 py-1.5 text-[11px] text-[var(--text-muted)]">
        Swipe or arrow-scroll horizontally to inspect all financial columns.
      </div>
      <div
        role="region"
        aria-label={`${caption} scrollable table`}
        tabIndex={0}
        className="overflow-x-auto"
      >
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-[var(--border-default)] bg-[var(--bg-subtle)]">
              {columns.map((col) => {
                const isSorted = sortColKey === col.key;
                const ariaSort = col.sortable
                  ? isSorted
                    ? sortDir === "asc"
                      ? "ascending"
                      : "descending"
                    : "none"
                  : undefined;
                return (
                  <th
                    key={col.key}
                    scope="col"
                    aria-sort={ariaSort}
                    className={cn(
                      "sticky top-0 px-3.5 py-2.5 text-[12px] font-semibold text-[var(--text-secondary)] whitespace-nowrap",
                      col.align === "right" ? "text-right" : "text-left"
                    )}
                  >
                    {col.sortable && col.sortValue ? (
                      <button
                        type="button"
                        onClick={() => toggleSort(col.key)}
                        className={cn(
                          "inline-flex items-center gap-1 cursor-pointer hover:text-[var(--text-primary)]",
                          col.align === "right" && "flex-row-reverse"
                        )}
                      >
                        <span>
                          {col.header}
                          {col.unit && (
                            <span className="ml-1 font-normal text-[var(--text-muted)]">
                              ({col.unit})
                            </span>
                          )}
                        </span>
                        {isSorted ? (
                          sortDir === "asc" ? (
                            <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : (
                            <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                          )
                        ) : (
                          <ArrowUpDown className="h-3.5 w-3.5 opacity-60" aria-hidden="true" />
                        )}
                      </button>
                    ) : (
                      <span>
                        {col.header}
                        {col.unit && (
                          <span className="ml-1 font-normal text-[var(--text-muted)]">
                            ({col.unit})
                          </span>
                        )}
                      </span>
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-default)]">
            {pagedRows.map((row, idx) => (
              <tr
                key={rowKey(row, clampedPage * pageSize + idx)}
                className="hover:bg-[var(--bg-hover)] transition-colors"
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={cn(
                      "px-3.5 py-2.5 text-[13px] text-[var(--text-primary)] whitespace-nowrap",
                      col.align === "right" && "text-right tabular-nums-mono"
                    )}
                  >
                    {col.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="flex items-center justify-between border-t border-[var(--border-default)] bg-[var(--bg-subtle)] px-4 py-2 text-xs text-[var(--text-secondary)]">
          <span className="tabular-nums-mono">
            Showing {clampedPage * pageSize + 1}–
            {Math.min((clampedPage + 1) * pageSize, sortedRows.length)} of {sortedRows.length}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={clampedPage === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="min-h-8 rounded border border-[var(--border-control)] bg-[var(--bg-surface)] px-3 py-1 disabled:opacity-50 cursor-pointer"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={clampedPage >= totalPages - 1}
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              className="min-h-8 rounded border border-[var(--border-control)] bg-[var(--bg-surface)] px-3 py-1 disabled:opacity-50 cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
