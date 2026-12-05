import * as React from "react";
import { AlertCircle, Inbox, Loader2 } from "lucide-react";
import type { ErrorDetail } from "@/lib/api-types";
import { cn } from "@/lib/utils";

export function LoadingState({
  label = "Running calculation against Python engine...",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex items-center gap-3 rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] px-4 py-4 text-sm text-[var(--text-secondary)]",
        className
      )}
    >
      <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-primary-ink)] shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  className,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center text-center rounded-[8px] border border-dashed border-[var(--border-control)] bg-[var(--bg-surface)] px-6 py-8",
        className
      )}
    >
      <Inbox className="h-7 w-7 text-[var(--text-muted)] mb-2.5" aria-hidden="true" />
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-5 text-[var(--text-secondary)]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  title,
  errorCategory,
  errors,
  onSelectField,
  action,
  className,
}: {
  title: string;
  errorCategory?: string;
  errors: ErrorDetail[];
  onSelectField?: (fieldPath: string) => void;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      role="alert"
      aria-live="polite"
      className={cn(
        "rounded-[8px] border border-[var(--status-error-border)] bg-[var(--status-error-bg)] p-4 text-[var(--status-error-ink)]",
        className
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="text-sm font-semibold">{title}</span>
          {errorCategory && (
            <span className="rounded px-1.5 py-0.5 text-[10px] font-mono font-semibold uppercase border border-[var(--status-error-border)] bg-[var(--bg-surface)]">
              {errorCategory}
            </span>
          )}
        </div>
        {action}
      </div>
      {errors.length > 0 && (
        <ul className="mt-3 space-y-2 text-xs">
          {errors.map((err, idx) => (
            <li
              key={`${err.code}-${err.field_path}-${idx}`}
              className="rounded-[6px] bg-[var(--bg-surface)] border border-[var(--status-error-border)] p-2.5 text-[var(--text-primary)]"
            >
              <div className="flex flex-wrap items-center gap-2">
                <code className="font-mono font-semibold text-[11px] text-[var(--status-error-ink)]">
                  {err.code}
                </code>
                {onSelectField ? (
                  <button
                    type="button"
                    onClick={() => onSelectField(err.field_path)}
                    className="font-mono text-[11px] underline text-[var(--accent-primary-ink)] cursor-pointer"
                  >
                    {err.field_path}
                  </button>
                ) : (
                  <code className="font-mono text-[11px] text-[var(--text-secondary)]">
                    {err.field_path}
                  </code>
                )}
              </div>
              <p className="mt-1 font-medium text-[var(--text-primary)]">{err.message}</p>
              <p className="mt-0.5 text-[var(--text-secondary)]">{err.remediation}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
