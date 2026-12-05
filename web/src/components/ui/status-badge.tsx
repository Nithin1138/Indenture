import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  Info,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { cn } from "@/lib/utils";

export type StatusTone = "success" | "warning" | "error" | "neutral";

export type SemanticBadgeValue =
  | "VALID"
  | "INVALID"
  | "ACCEPT"
  | "WARN"
  | "REJECT"
  | "STABLE"
  | "ROUNDING_UNRESOLVED"
  | "VERIFIED"
  | "MISMATCH"
  | "UNSUPPORTED_VERSION"
  | "SUCCEEDED"
  | "FAILED"
  | "PASS"
  | "OK"
  | "EMPIRICAL"
  | "SYNTHETIC_EXPERIMENT"
  | string;

function resolveTone(value: string): StatusTone {
  const upper = value.toUpperCase();
  if (
    [
      "VALID",
      "ACCEPT",
      "STABLE",
      "VERIFIED",
      "SUCCEEDED",
      "PASS",
      "OK",
      "EMPIRICAL",
      "SUPPORTED",
    ].includes(
      upper
    )
  ) {
    return "success";
  }
  if (
    [
      "WARN",
      "ROUNDING_UNRESOLVED",
      "UNSUPPORTED_VERSION",
      "SYNTHETIC_EXPERIMENT",
      "PARTIALLY_SUPPORTED",
    ].includes(upper)
  ) {
    return "warning";
  }
  if (["INVALID", "REJECT", "MISMATCH", "FAILED", "ERROR"].includes(upper)) {
    return "error";
  }
  return "neutral";
}

const TONE_CLASSES: Record<StatusTone, string> = {
  success:
    "bg-[var(--status-success-bg)] text-[var(--status-success-ink)] border-[var(--status-success-border)]",
  warning:
    "bg-[var(--status-warning-bg)] text-[var(--status-warning-ink)] border-[var(--status-warning-border)]",
  error:
    "bg-[var(--status-error-bg)] text-[var(--status-error-ink)] border-[var(--status-error-border)]",
  neutral:
    "bg-[var(--status-neutral-bg)] text-[var(--status-neutral-ink)] border-[var(--status-neutral-border)]",
};

function StatusIcon({ tone, value }: { tone: StatusTone; value: string }) {
  const upper = value.toUpperCase();
  if (upper === "SYNTHETIC_EXPERIMENT") {
    return <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
  }
  if (upper === "VERIFIED") {
    return <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
  }
  if (tone === "success") {
    return <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
  }
  if (tone === "warning") {
    return <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
  }
  if (tone === "error") {
    return <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
  }
  return <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
}

export interface StatusBadgeProps {
  value: SemanticBadgeValue;
  label?: string;
  tone?: StatusTone;
  className?: string;
}

export function StatusBadge({ value, label, tone, className }: StatusBadgeProps) {
  const resolvedTone = tone ?? resolveTone(value);
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[5px] border px-2 py-0.5 text-[11px] font-semibold tracking-[0.02em] uppercase tabular-nums-mono whitespace-nowrap",
        TONE_CLASSES[resolvedTone],
        className
      )}
    >
      <StatusIcon tone={resolvedTone} value={value} />
      <span>{label ?? value}</span>
    </span>
  );
}
