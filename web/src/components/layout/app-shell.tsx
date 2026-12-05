"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BookOpen,
  Calculator,
  FlaskConical,
  Layers,
  LayoutDashboard,
  Menu,
  ShieldCheck,
  TrendingDown,
  X,
} from "lucide-react";
import { fetchHealth } from "@/lib/api-client";
import type { HealthResponse } from "@/lib/api-types";
import { cn } from "@/lib/utils";
import { StatusBadge } from "@/components/ui/status-badge";
import { ThemeToggle } from "@/components/theme/theme-provider";

export interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  matchExact?: boolean;
}

export const WORKSPACE_NAV_ITEMS: NavItem[] = [
  { href: "/workspace", label: "Overview", icon: LayoutDashboard, matchExact: true },
  { href: "/workspace/pricing", label: "Bond Pricing", icon: Calculator },
  { href: "/workspace/demand", label: "Demand Intelligence", icon: TrendingDown },
  { href: "/workspace/verify", label: "Verification & Replay", icon: ShieldCheck },
  { href: "/workspace/batch", label: "Batch Valuation", icon: Layers },
  { href: "/workspace/research", label: "Research Lab", icon: FlaskConical },
  { href: "/workspace/docs", label: "Documentation", icon: BookOpen },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const menuTriggerRef = React.useRef<HTMLButtonElement | null>(null);
  const [health, setHealth] = React.useState<HealthResponse | null>(null);
  const [healthOffline, setHealthOffline] = React.useState(false);

  const closeMobileMenu = React.useCallback(() => {
    setMobileOpen(false);
    window.requestAnimationFrame(() => {
      menuTriggerRef.current?.focus();
    });
  }, []);

  const mobileDialogRef = React.useRef<HTMLDivElement | null>(null);
  const contentWrapperRef = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    const contentEl = contentWrapperRef.current as (HTMLDivElement & { inert?: boolean }) | null;
    if (contentEl) {
      contentEl.inert = mobileOpen;
    }
    if (!mobileOpen) return;
    const dialog = mobileDialogRef.current;
    if (dialog) {
      const firstFocusable = dialog.querySelector<HTMLElement>(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
      );
      window.requestAnimationFrame(() => firstFocusable?.focus());
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        closeMobileMenu();
        return;
      }
      if (e.key === "Tab" && dialog) {
        const focusables = Array.from(
          dialog.querySelectorAll<HTMLElement>(
            'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
          )
        );
        if (focusables.length === 0) return;
        const first = focusables[0]!;
        const last = focusables[focusables.length - 1]!;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      if (contentEl) {
        contentEl.inert = false;
      }
    };
  }, [mobileOpen, closeMobileMenu]);

  React.useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((res) => {
        setHealth(res);
        setHealthOffline(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setHealthOffline(true);
        }
      });
    return () => controller.abort();
  }, []);

  function isActive(item: NavItem): boolean {
    if (item.matchExact) {
      return pathname === item.href;
    }
    return pathname === item.href || pathname.startsWith(`${item.href}/`);
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[var(--bg-surface)] border-r border-[var(--border-default)]">
      <div>
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-default)] px-4">
          <Link
            href="/"
            className="flex items-center gap-2.5 text-sm font-semibold tracking-tight text-[var(--text-primary)]"
          >
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-[var(--accent-primary)] text-[11px] font-bold text-[var(--text-inverse)] tabular-nums-mono">
              IN
            </span>
            <span>INDENTURE</span>
          </Link>
          <button
            type="button"
            onClick={closeMobileMenu}
            aria-label="Close navigation menu"
            className="lg:hidden rounded p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <nav aria-label="Workspace navigation" className="p-3 space-y-1">
          {WORKSPACE_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isActive(item);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-[6px] px-3 py-2 text-[13px] font-medium transition-colors",
                  active
                    ? "bg-[var(--accent-primary-tint)] text-[var(--accent-primary-ink)] font-semibold"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-[var(--border-default)] p-4 text-xs space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[var(--text-muted)] font-medium inline-flex items-center gap-1.5">
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            Engine API
          </span>
          {health ? (
            <StatusBadge value="OK" label={`v${health.version}`} />
          ) : healthOffline ? (
            <StatusBadge value="WARN" label="OFFLINE" />
          ) : (
            <StatusBadge value="CHECKING" tone="neutral" />
          )}
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-[var(--text-muted)] font-medium">Theme</span>
          <ThemeToggle />
        </div>
        <p className="text-[11px] leading-4 text-[var(--text-muted)]">
          Release 1 scope: Fixed-rate bullet &amp; ZCB, cum-coupon, explicit conventions.
        </p>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop persistent left navigation rail */}
      <aside className="hidden lg:block w-[248px] shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile slide-over navigation */}
      {mobileOpen && (
        <div
          ref={mobileDialogRef}
          role="dialog"
          aria-modal="true"
          aria-label="Workspace navigation menu"
          className="fixed inset-0 z-50 lg:hidden flex"
        >
          <div
            className="fixed inset-0 bg-[var(--bg-scrim)]"
            onClick={closeMobileMenu}
            aria-hidden="true"
          />
          <div className="relative z-10 w-[264px] max-w-[85vw] h-full">{sidebarContent}</div>
        </div>
      )}

      <div
        ref={contentWrapperRef}
        aria-hidden={mobileOpen || undefined}
        className="flex-1 min-w-0 flex flex-col"
      >
        {/* Compact mobile top bar */}
        <header className="lg:hidden sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[var(--border-default)] bg-[var(--bg-surface)] px-4">
          <button
            ref={menuTriggerRef}
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-expanded={mobileOpen}
            aria-label="Open workspace navigation"
            className="inline-flex h-9 items-center gap-2 rounded-[6px] border border-[var(--border-control)] px-3 text-xs font-medium text-[var(--text-primary)] cursor-pointer"
          >
            <Menu className="h-4 w-4" aria-hidden="true" />
            <span>Menu</span>
          </button>
          <Link href="/" className="text-sm font-semibold text-[var(--text-primary)]">
            INDENTURE
          </Link>
          <div className="flex items-center gap-2">
            <ThemeToggle compact />
            <Link
              href="/workspace/pricing"
              className="text-xs font-semibold text-[var(--accent-primary-ink)] hover:underline"
            >
              Price Bond
            </Link>
          </div>
        </header>

        <main
          id="main-content"
          className="scroll-mt-16 flex-1 w-full max-w-[1360px] mx-auto px-4 sm:px-6 lg:px-8 py-8 pb-14"
        >
          {children}
        </main>

        <footer className="border-t border-[var(--border-default)] bg-[var(--bg-surface)] px-4 sm:px-6 lg:px-8 py-3 text-[11px] text-[var(--text-muted)]">
          <div className="max-w-[1360px] mx-auto flex flex-wrap items-center justify-between gap-2">
            <span>
              Indenture — Every valuation explained. Every convention explicit. Every result reproducible.
            </span>
            <span>All calculations execute server-side in Python Decimal arithmetic.</span>
          </div>
        </footer>
      </div>
    </div>
  );
}
