"use client";

import * as React from "react";
import { Check, Copy } from "lucide-react";
import { cn, truncateDigest } from "@/lib/utils";

export interface CopyButtonProps {
  value: string;
  label?: string;
  className?: string;
}

export function CopyButton({ value, label = "Copy value", className }: CopyButtonProps) {
  const [copied, setCopied] = React.useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <button
      type="button"
      onClick={handleCopy}
      aria-label={copied ? "Copied to clipboard" : label}
      title={copied ? "Copied" : value}
      className={cn(
        "inline-flex items-center gap-1 rounded-[5px] border border-[var(--border-default)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] transition-colors cursor-pointer",
        className
      )}
    >
      {copied ? (
        <>
          <Check className="h-3.5 w-3.5 text-[var(--status-success-ink)]" aria-hidden="true" />
          <span className="text-[var(--status-success-ink)]">Copied</span>
        </>
      ) : (
        <>
          <Copy className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Copy</span>
        </>
      )}
    </button>
  );
}

export function DigestPill({
  digest,
  label = "SHA-256 Digest",
}: {
  digest: string;
  label?: string;
}) {
  return (
    <span className="inline-flex items-center gap-2 rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-subtle)] px-2.5 py-1 text-xs">
      <span className="text-[var(--text-muted)] font-medium">{label}:</span>
      <code className="tabular-nums-mono text-[var(--text-primary)]" title={digest}>
        {truncateDigest(digest)}
      </code>
      <CopyButton value={digest} label={`Copy ${label}`} />
    </span>
  );
}
