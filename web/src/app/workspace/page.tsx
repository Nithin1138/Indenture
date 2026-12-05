"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Calculator, FlaskConical, Layers, RefreshCw, ShieldCheck } from "lucide-react";
import { fetchCapabilities, fetchFixtures, fetchHealth, IndentureApiError } from "@/lib/api-client";
import type {
  CapabilitiesResponse,
  FixtureSummary,
  HealthResponse,
  SessionHistoryEntry,
} from "@/lib/api-types";
import { formatDecimalForDisplay, truncateDigest } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable, type TableColumn } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorBanner, LoadingState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";

const FIXTURE_COLUMNS: TableColumn<FixtureSummary>[] = [
  {
    key: "title",
    header: "Sample Fixture",
    sortable: true,
    sortValue: (row) => row.title,
    render: (row) => (
      <div>
        <p className="font-medium text-[var(--text-primary)]">{row.title}</p>
        <p className="text-xs text-[var(--text-muted)] font-mono">{row.fixture_id}</p>
      </div>
    ),
  },
  {
    key: "category",
    header: "Category",
    sortable: true,
    sortValue: (row) => row.category,
    render: (row) => <span className="font-mono text-xs">{row.category}</span>,
  },
  {
    key: "provenance",
    header: "Provenance",
    render: (row) => <StatusBadge value="SYNTHETIC_EXPERIMENT" label={row.provenance_note} />,
  },
  {
    key: "description",
    header: "Description",
    render: (row) => (
      <span className="text-xs text-[var(--text-secondary)] whitespace-normal block max-w-md">
        {row.description}
      </span>
    ),
  },
];

export default function OverviewWorkspacePage() {
  const [health, setHealth] = React.useState<HealthResponse | null>(null);
  const [capabilities, setCapabilities] = React.useState<CapabilitiesResponse | null>(null);
  const [fixtures, setFixtures] = React.useState<FixtureSummary[]>([]);
  const [sessionHistory, setSessionHistory] = React.useState<SessionHistoryEntry[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [apiError, setApiError] = React.useState<IndentureApiError | null>(null);

  const loadWorkspaceData = React.useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setApiError(null);
    try {
      const [h, caps, fix] = await Promise.all([
        fetchHealth(signal),
        fetchCapabilities(signal),
        fetchFixtures(signal),
      ]);
      setHealth(h);
      setCapabilities(caps);
      setFixtures(fix.fixtures);
    } catch (err) {
      if (signal?.aborted) return;
      if (err instanceof IndentureApiError) {
        setApiError(err);
      } else {
        setApiError(
          new IndentureApiError("Unexpected error loading workspace capabilities.", 0, "NETWORK_ERROR", [
            {
              code: "UNKNOWN_ERROR",
              field_path: "<workspace>",
              message: err instanceof Error ? err.message : "Failed to load API capabilities.",
              remediation: "Verify FastAPI backend is reachable and retry.",
            },
          ])
        );
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  React.useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem("indenture.sessionHistory");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          setSessionHistory(parsed as SessionHistoryEntry[]);
        }
      }
    } catch {
      /* sessionStorage unavailable */
    }
    const controller = new AbortController();
    loadWorkspaceData(controller.signal);
    return () => controller.abort();
  }, [loadWorkspaceData]);

  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[{ label: "Indenture", href: "/" }, { label: "Overview Workspace" }]}
        title="Fixed-Income Valuation Workbench"
        description="Launch bond contract compilation, demand estimation, deterministic receipt replay, or reproducible benchmarks directly from the verified Python Decimal engine."
        actions={
          <Link
            href="/workspace/pricing"
            className="inline-flex h-9 items-center gap-2 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-medium text-[var(--text-inverse)] hover:bg-[var(--accent-primary-hover)] transition-colors"
          >
            <Calculator className="h-4 w-4" aria-hidden="true" />
            <span>New Bond Valuation</span>
          </Link>
        }
      />

      {/* Secondary Quick Workflows */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Link
          href="/workspace/batch"
          className="group rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-4 hover:border-[var(--accent-primary)] transition-colors"
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-[var(--text-primary)]">
              Batch Valuation
            </span>
            <Layers className="h-4 w-4 text-[var(--accent-primary-ink)]" aria-hidden="true" />
          </div>
          <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
            Run deterministic error-isolated manifests sequentially or via process pool.
          </p>
        </Link>

        <Link
          href="/workspace/demand"
          className="group rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-4 hover:border-[var(--accent-primary)] transition-colors"
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-[var(--text-primary)]">
              Demand Analysis
            </span>
            <FlaskConical className="h-4 w-4 text-[var(--accent-secondary-ink)]" aria-hidden="true" />
          </div>
          <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
            Strictly separated Mode A observed elasticity and Mode B order-book clearing.
          </p>
        </Link>

        <Link
          href="/workspace/verify"
          className="group rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-4 hover:border-[var(--accent-primary)] transition-colors"
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-[var(--text-primary)]">
              Verify Receipt
            </span>
            <ShieldCheck className="h-4 w-4 text-[var(--status-success-ink)]" aria-hidden="true" />
          </div>
          <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
            Verify SHA-256 stage digests and execute full deterministic receipt replay.
          </p>
        </Link>
      </div>

      {/* Live Engine API State */}
      {loading && <LoadingState label="Fetching live engine capabilities and sample fixtures..." />}

      {apiError && !loading && (
        <ErrorBanner
          title="FastAPI Backend Unreachable"
          errorCategory={apiError.errorCategory}
          errors={apiError.details}
          action={
            <Button variant="secondary" size="sm" onClick={() => loadWorkspaceData()}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              Retry Connection
            </Button>
          }
        />
      )}

      {/* Session Valuation History — Real Session Data Only */}
      <Card>
        <CardHeader>
          <div>
            <CardTitle>Recent Session Valuations</CardTitle>
            <CardDescription>
              Displays only verified valuations executed in this browser tab — never synthetic portfolio filler.
            </CardDescription>
          </div>
          {sessionHistory.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                try {
                  window.sessionStorage.removeItem("indenture.sessionHistory");
                } catch {
                  /* noop */
                }
                setSessionHistory([]);
              }}
            >
              Clear Session History
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {sessionHistory.length === 0 ? (
            <EmptyState
              title="No valuations computed in this session yet"
              description="Submit a fixed-rate bullet or zero-coupon contract in Bond Pricing to inspect cash flows, risk sensitivities, and SHA-256 receipts."
              action={
                <Link
                  href="/workspace/pricing"
                  className="inline-flex h-9 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-4 text-xs font-medium text-[var(--text-inverse)] hover:bg-[var(--accent-primary-hover)] transition-colors"
                >
                  <span>Start Bond Pricing Workflow</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              }
            />
          ) : (
            <DataTable
              caption="Recent valuations computed in this browser session"
              rows={sessionHistory}
              rowKey={(row, i) => `${row.calculationHash}-${i}`}
              columns={[
                {
                  key: "instrument",
                  header: "Instrument",
                  render: (r) => <span className="font-mono font-semibold">{r.instrumentId}</span>,
                },
                {
                  key: "quote",
                  header: "Quote Basis",
                  render: (r) => <span className="font-mono text-xs">{r.quoteType}</span>,
                },
                {
                  key: "dirty",
                  header: "Dirty Price",
                  unit: "per 100",
                  align: "right",
                  render: (r) => formatDecimalForDisplay(r.dirtyPricePer100, { maxFractionDigits: 6 }),
                },
                {
                  key: "clean",
                  header: "Clean Price",
                  unit: "per 100",
                  align: "right",
                  render: (r) => formatDecimalForDisplay(r.cleanPricePer100, { maxFractionDigits: 6 }),
                },
                {
                  key: "hash",
                  header: "Calculation Hash",
                  render: (r) => (
                    <code className="tabular-nums-mono text-xs" title={r.calculationHash}>
                      {truncateDigest(r.calculationHash)}
                    </code>
                  ),
                },
              ]}
            />
          )}
        </CardContent>
      </Card>

      {/* Authoritative Capabilities & Supported Scope */}
      {capabilities && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <div>
                <div className="flex items-center gap-2">
                  <CardTitle>Live Engine Capabilities</CardTitle>
                  {health && <StatusBadge value="OK" label={`v${health.version}`} />}
                </div>
                <CardDescription>
                  Retrieved directly from GET /api/v1/capabilities (Receipt Schema v
                  {capabilities.receipt_schema_version})
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="rounded-[6px] border border-[var(--border-default)] p-3">
                  <p className="text-[var(--text-muted)] font-medium">Supported Instruments</p>
                  <p className="mt-1 font-mono text-[var(--text-primary)]">
                    {capabilities.instrument_types.join(", ")}
                  </p>
                </div>
                <div className="rounded-[6px] border border-[var(--border-default)] p-3">
                  <p className="text-[var(--text-muted)] font-medium">Calendars</p>
                  <p className="mt-1 font-mono text-[var(--text-primary)]">
                    {capabilities.calendars.join(", ")}
                  </p>
                </div>
              </div>
              <div className="rounded-[6px] border border-[var(--border-default)] p-3">
                <p className="text-[var(--text-muted)] font-medium">Day-Count Conventions (6)</p>
                <p className="mt-1 font-mono text-[var(--text-primary)]">
                  {capabilities.day_count_conventions.join(" · ")}
                </p>
              </div>
              <div className="rounded-[6px] border border-[var(--border-default)] p-3">
                <p className="text-[var(--text-muted)] font-medium">ARSC Precision Ladder &amp; HTTP Limits</p>
                <p className="mt-1 font-mono text-[var(--text-primary)]">
                  Ladder [{capabilities.arsc_precision_ladder.join(", ")}] · Parallel break-even{" "}
                  {capabilities.default_parallel_threshold} · Max HTTP batch{" "}
                  {capabilities.max_http_batch_items}
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Release 1 Scope Boundaries</CardTitle>
                <CardDescription>
                  Features explicitly rejected by the Python engine boundary
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <ul className="space-y-2.5 text-xs leading-5 text-[var(--text-secondary)]">
                {capabilities.unsupported_scope_notice.map((notice) => (
                  <li
                    key={notice}
                    className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] px-3.5 py-2.5 text-[var(--status-warning-ink)]"
                  >
                    {notice}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Clearly Labelled Sample Workspace */}
      <div className="space-y-3">
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            Allow-Listed Synthetic Sample Fixtures
          </h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Deterministic JSON fixtures exposed safely via GET /api/v1/fixtures without browser filesystem access.
          </p>
        </div>
        <DataTable
          caption="Allow-listed synthetic sample fixtures"
          columns={FIXTURE_COLUMNS}
          rows={fixtures}
          rowKey={(row) => row.fixture_id}
          emptyTitle="No sample fixtures loaded"
          emptyDescription="Connect to the Indenture FastAPI backend to load bundled sample fixtures."
        />
      </div>
    </div>
  );
}
