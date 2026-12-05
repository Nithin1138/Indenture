"use client";

import * as React from "react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { ChevronDown, HelpCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export function TooltipProvider({ children }: { children: React.ReactNode }) {
  return <TooltipPrimitive.Provider delayDuration={200}>{children}</TooltipPrimitive.Provider>;
}

export interface InfoTooltipProps {
  label: string;
  explanation: string;
}

export function InfoTooltip({ label, explanation }: InfoTooltipProps) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>
        <button
          type="button"
          aria-label={`Explain ${label}`}
          className="inline-flex items-center justify-center rounded-full text-[var(--text-muted)] hover:text-[var(--text-primary)] p-0.5 align-middle cursor-help"
        >
          <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      </TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          sideOffset={6}
          className="z-50 max-w-xs rounded-[6px] border border-[var(--border-default)] bg-[var(--text-primary)] px-3 py-2 text-xs leading-4 text-[var(--text-inverse)] shadow-md"
        >
          {explanation}
          <TooltipPrimitive.Arrow className="fill-[var(--text-primary)]" />
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}

export interface TechnicalDisclosureProps {
  title: string;
  subtitle?: string;
  defaultOpen?: boolean;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  children: React.ReactNode;
  className?: string;
}

export function TechnicalDisclosure({
  title,
  subtitle,
  defaultOpen = false,
  open,
  onOpenChange,
  children,
  className,
}: TechnicalDisclosureProps) {
  return (
    <details
      open={open !== undefined ? open : defaultOpen ? true : undefined}
      onToggle={(event) => {
        if (onOpenChange) {
          onOpenChange(event.currentTarget.open);
        }
      }}
      className={cn(
        "group rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-subtle)]",
        className
      )}
    >
      <summary className="flex items-center justify-between gap-2 px-4 py-3 text-sm font-medium text-[var(--text-primary)] cursor-pointer select-none list-none [&::-webkit-details-marker]:hidden rounded-[8px]">
        <div>
          <span>{title}</span>
          {subtitle && (
            <span className="ml-2 text-xs font-normal text-[var(--text-secondary)]">
              {subtitle}
            </span>
          )}
        </div>
        <ChevronDown
          className="h-4 w-4 text-[var(--text-secondary)] transition-transform group-open:rotate-180 shrink-0"
          aria-hidden="true"
        />
      </summary>
      <div className="border-t border-[var(--border-default)] bg-[var(--bg-surface)] px-4 py-4 rounded-b-[8px]">
        {children}
      </div>
    </details>
  );
}
