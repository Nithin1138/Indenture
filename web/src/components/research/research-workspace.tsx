"use client";

import * as React from "react";
import { RefreshCw } from "lucide-react";
import {
  fetchBenchmarkResults,
  IndentureApiError,
  runResearchSuite,
} from "@/lib/api-client";
import type {
  AblationRecordDto,
  ArscStudyRecordDto,
  BenchmarkHotspotDto,
  BenchmarkResultsResponse,
  BenchmarkWorkloadMetricDto,
  C2DScenarioRecordDto,
  DemandRecoveryRecordDto,
  ResearchSuiteResponse,
} from "@/lib/api-types";
import { formatDecimalForDisplay } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CopyButton, DigestPill } from "@/components/ui/copy-button";
import { DataTable, type TableColumn } from "@/components/ui/data-table";
import { ErrorBanner, LoadingState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BenchmarkScalingChart } from "./scaling-chart";

export function ResearchWorkspace() {
  const [research, setResearch] = React.useState<ResearchSuiteResponse | null>(null);
  const [benchmarks, setBenchmarks] = React.useState<BenchmarkResultsResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [refreshing, setRefreshing] = React.useState(false);
  const [error, setError] = React.useState<IndentureApiError | null>(null);
  const [c2dFilter, setC2dFilter] = React.useState<string>("ALL");

  const loadReqSeqRef = React.useRef(0);
  const loadAbortRef = React.useRef<AbortController | null>(null);

  const loadAll = React.useCallback(async (forceRefresh = false) => {
    loadReqSeqRef.current += 1;
    const reqId = loadReqSeqRef.current;
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;

    if (forceRefresh) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const [resData, benchData] = await Promise.all([
        runResearchSuite(forceRefresh, controller.signal),
        fetchBenchmarkResults(controller.signal),
      ]);
      if (reqId !== loadReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setResearch(resData);
      setBenchmarks(benchData);
    } catch (err) {
      if (reqId !== loadReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) setError(err);
    } finally {
      if (reqId === loadReqSeqRef.current) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, []);

  React.useEffect(() => {
    loadAll(false);
    return () => {
      loadReqSeqRef.current += 1;
      loadAbortRef.current?.abort();
    };
  }, [loadAll]);

  const filteredC2d = React.useMemo(() => {
    if (!research) return [];
    const recs = research.c2d_study.records;
    if (c2dFilter === "EVALUATED") return recs.filter((r) => r.status === "EVALUATED");
    if (c2dFilter === "REJECTED") return recs.filter((r) => r.status === "REJECTED_INVALID");
    if (c2dFilter === "NO_OP") return recs.filter((r) => r.status === "NO_OP");
    if (c2dFilter === "NULL_STEP") return recs.filter((r) => r.step_absorbed_null_demand_shift);
    return recs;
  }, [research, c2dFilter]);

  const c2dCols: TableColumn<C2DScenarioRecordDto>[] = [
    { key: "scen", header: "Scenario", render: (r) => <span className="font-mono text-xs">{r.scenario_id}</span> },
    { key: "split", header: "Split", render: (r) => <span className="font-mono text-xs">{r.split}</span> },
    { key: "pert", header: "Perturbation", render: (r) => <span className="font-mono text-xs">{r.perturbation_id}</span> },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <StatusBadge
          value={r.status === "EVALUATED" ? "VALID" : "WARN"}
          label={r.status}
        />
      ),
    },
    {
      key: "dirty_bps",
      header: "Dirty Error",
      unit: "bps",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.dirty_price_error_bps, { maxFractionDigits: 2 }),
    },
    {
      key: "niad",
      header: "Demand NIAD",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.demand_curve_niad, { maxFractionDigits: 6 }),
    },
    {
      key: "null",
      header: "Note",
      render: (r) => (
        <span className="text-xs text-[var(--text-secondary)]">
          {r.step_absorbed_null_demand_shift ? "Step-absorbed NIAD=0" : r.error_note ?? "—"}
        </span>
      ),
    },
  ];

  const arscCols: TableColumn<ArscStudyRecordDto>[] = [
    { key: "case", header: "Case ID", render: (r) => <span className="font-mono text-xs">{r.case_id}</span> },
    { key: "regime", header: "Regime", render: (r) => <span className="font-mono text-xs">{r.regime}</span> },
    {
      key: "yield",
      header: "Yield",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.yield_annual, { maxFractionDigits: 6 }),
    },
    {
      key: "status",
      header: "ARSC Status",
      render: (r) => <StatusBadge value={r.arsc_status} />,
    },
    {
      key: "prec",
      header: "Resolved Digits",
      align: "right",
      render: (r) => (r.resolved_precision != null ? String(r.resolved_precision) : "Unresolved"),
    },
    {
      key: "p28",
      header: "Prec 28 Match",
      render: (r) => <StatusBadge value={r.prec28_rounded_matches_ref ? "PASS" : "MISMATCH"} />,
    },
    {
      key: "enc",
      header: "Encloses 600d Ref",
      render: (r) => <StatusBadge value={r.encloses_600_digit_reference ? "PASS" : "MISMATCH"} />,
    },
  ];

  const demandCols: TableColumn<DemandRecoveryRecordDto>[] = [
    { key: "reg", header: "Regime", render: (r) => <span className="font-mono font-medium">{r.regime_id}</span> },
    { key: "mode", header: "Mode", render: (r) => <span className="font-mono text-xs">{r.estimation_mode}</span> },
    { key: "stress", header: "Stress Level", render: (r) => <span className="font-mono text-xs">{r.stress_level}</span> },
    { key: "prov", header: "Provenance", render: (r) => <StatusBadge value={r.data_provenance} /> },
    {
      key: "true_e",
      header: "True / Baseline",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.true_elasticity, { maxFractionDigits: 4 }),
    },
    {
      key: "est_e",
      header: "Estimated",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.estimated_elasticity, { maxFractionDigits: 4 }),
    },
    {
      key: "rel_err",
      header: "Abs Rel Error",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.abs_relative_error, { maxFractionDigits: 6 }),
    },
  ];

  const ablationCols: TableColumn<AblationRecordDto>[] = [
    { key: "id", header: "Ablation ID", render: (r) => <span className="font-mono font-semibold">{r.ablation_id}</span> },
    { key: "safe", header: "Removed Safeguard", render: (r) => r.removed_safeguard },
    {
      key: "base",
      header: "Baseline",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.baseline_value, { maxFractionDigits: 6 }),
    },
    {
      key: "abl",
      header: "Ablated",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.ablated_value, { maxFractionDigits: 6 }),
    },
    {
      key: "delta",
      header: "Impact Delta",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.impact_delta, { maxFractionDigits: 6 }),
    },
    {
      key: "desc",
      header: "Failure Mechanism",
      render: (r) => <span className="text-xs whitespace-normal block max-w-md">{r.failure_description}</span>,
    },
  ];

  const workloadCols: TableColumn<BenchmarkWorkloadMetricDto>[] = [
    { key: "id", header: "Workload", render: (r) => <span className="font-mono text-xs">{r.workload_id}</span> },
    { key: "cold", header: "Cold", unit: "ms", align: "right", render: (r) => formatDecimalForDisplay(r.cold_start_ms, { maxFractionDigits: 2 }) },
    { key: "p50", header: "Warm P50", unit: "ms", align: "right", render: (r) => formatDecimalForDisplay(r.warm_p50_ms, { maxFractionDigits: 3 }) },
    { key: "p95", header: "Warm P95", unit: "ms", align: "right", render: (r) => formatDecimalForDisplay(r.warm_p95_ms, { maxFractionDigits: 3 }) },
    { key: "tp", header: "Throughput", unit: "val/s", align: "right", render: (r) => formatDecimalForDisplay(r.warm_throughput_per_sec, { maxFractionDigits: 1 }) },
    { key: "mem", header: "Peak Traced", unit: "KiB", align: "right", render: (r) => formatDecimalForDisplay(r.peak_traced_kib, { maxFractionDigits: 1 }) },
  ];

  const hotspotCols: TableColumn<BenchmarkHotspotDto>[] = [
    { key: "fn", header: "Function Frame", render: (r) => <code className="font-mono text-xs">{r.function_key}</code> },
    { key: "calls", header: "Calls", align: "right", render: (r) => r.call_count },
    { key: "self", header: "Self", unit: "s", align: "right", render: (r) => formatDecimalForDisplay(r.total_seconds, { maxFractionDigits: 4 }) },
    { key: "cum", header: "Cumul", unit: "s", align: "right", render: (r) => formatDecimalForDisplay(r.cumulative_seconds, { maxFractionDigits: 4 }) },
    { key: "share", header: "Share", unit: "%", align: "right", render: (r) => formatDecimalForDisplay(r.share_of_total_pct, { maxFractionDigits: 2 }) },
  ];

  if (loading) {
    return <LoadingState label="Running deterministic research suite & loading benchmark telemetry..." />;
  }

  if (error) {
    return (
      <ErrorBanner
        title="Unable to Load Research & Benchmark Telemetry"
        errorCategory={error.errorCategory}
        errors={error.details}
        action={
          <Button variant="secondary" size="sm" onClick={() => loadAll(false)}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Configuration, Seeds, Provenance & Reproduction */}
      {research && (
        <Card>
          <CardHeader>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>Reproducible Experiment Suite Provenance</CardTitle>
                <StatusBadge value="SYNTHETIC_EXPERIMENT" />
              </div>
              <CardDescription>
                Engine v{research.engine_version} · Generator v{research.generator_version} · Dev
                seed {research.c2d_study.dev_seed} / Held-out seed {research.c2d_study.held_out_seed}{" "}
                · Python {research.python_version} ({research.platform_tag})
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" loading={refreshing} onClick={() => loadAll(true)}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Re-run Suite Live
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <DigestPill digest={research.config_hash} label="Config Hash" />
              <DigestPill digest={research.dataset_hash} label="Dataset Hash" />
            </div>
            <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2">
              <code className="font-mono text-[var(--text-primary)]">{research.reproduction_command}</code>
              <CopyButton value={research.reproduction_command} label="Copy reproduction command" />
            </div>
            <p className="text-[var(--text-secondary)]">
              <strong>Provenance Guardrail:</strong> Research experiments operate over pinned
              synthetic corpora (<code>SYNTHETIC_EXPERIMENT</code>). Do not present synthetic
              results as causal empirical market findings.
            </p>
          </CardContent>
        </Card>
      )}

      {/* Five Research Sections */}
      <Tabs defaultValue="c2d">
        <TabsList aria-label="Research experiment sections">
          <TabsTrigger value="c2d">1. C2D Propagation</TabsTrigger>
          <TabsTrigger value="arsc">2. ARSC Stability</TabsTrigger>
          <TabsTrigger value="demand">3. Demand Recovery</TabsTrigger>
          <TabsTrigger value="ablation">4. Ablations</TabsTrigger>
          <TabsTrigger value="benchmarks">5. Benchmarks &amp; RSS</TabsTrigger>
        </TabsList>

        {research && (
          <>
            <TabsContent value="c2d" className="space-y-4">
              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Convention-to-Demand (C2D) Error Propagation (H1, H2)</CardTitle>
                    <CardDescription>
                      Evaluated {research.c2d_study.summary.evaluated_runs} valid runs ·{" "}
                      {research.c2d_study.summary.rejected_perturbation_runs} structurally rejected
                      · {research.c2d_study.summary.null_step_absorbed_runs} step-absorbed NIAD=0
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {["ALL", "EVALUATED", "REJECTED", "NULL_STEP", "NO_OP"].map((mode) => (
                      <Button
                        key={mode}
                        size="sm"
                        variant={c2dFilter === mode ? "primary" : "secondary"}
                        onClick={() => setC2dFilter(mode)}
                      >
                        {mode}
                      </Button>
                    ))}
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                      <dt className="text-[var(--text-muted)]">Regular Median Dirty Err</dt>
                      <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                        {formatDecimalForDisplay(research.c2d_study.summary.regular_median_dirty_error, {
                          maxFractionDigits: 6,
                        })}
                      </dd>
                    </div>
                    <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                      <dt className="text-[var(--text-muted)]">Irregular Median Dirty Err</dt>
                      <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                        {formatDecimalForDisplay(research.c2d_study.summary.irregular_median_dirty_error, {
                          maxFractionDigits: 6,
                        })}
                      </dd>
                    </div>
                    <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                      <dt className="text-[var(--text-muted)]">Max Dirty Error (bps)</dt>
                      <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                        {formatDecimalForDisplay(research.c2d_study.summary.max_dirty_price_error_bps, {
                          maxFractionDigits: 2,
                        })}
                      </dd>
                    </div>
                    <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                      <dt className="text-[var(--text-muted)]">Held-Out Median NIAD</dt>
                      <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                        {formatDecimalForDisplay(research.c2d_study.summary.held_out_median_niad, {
                          maxFractionDigits: 6,
                        })}
                      </dd>
                    </div>
                  </dl>
                  <DataTable
                    caption="Convention-to-demand scenario propagation records"
                    columns={c2dCols}
                    rows={filteredC2d}
                    rowKey={(r, i) => `${r.scenario_id}-${r.perturbation_id}-${i}`}
                    pageSize={15}
                  />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="arsc" className="space-y-4">
              <Card>
                <CardHeader>
                  <div>
                    <div className="flex items-center gap-2">
                      <CardTitle>ARSC Numerical Precision Study (H3)</CardTitle>
                      {research.hypotheses.H3 && <StatusBadge value={research.hypotheses.H3.status} label={`H3: ${research.hypotheses.H3.status}`} />}
                    </div>
                    <CardDescription>
                      Compared against {research.arsc_study.reference_precision}-digit rational oracle ·
                      Zero under-enclosures: {research.arsc_study.zero_under_enclosures} · 28-digit mismatches:{" "}
                      {research.arsc_study.prec28_mismatch_count}
                    </CardDescription>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <p className="text-xs text-[var(--text-secondary)]">
                    <strong>Caveat:</strong> {research.hypotheses.H3?.caveat_or_null_finding}
                  </p>
                  <DataTable
                    caption="ARSC stability vs fixed-precision comparison"
                    columns={arscCols}
                    rows={research.arsc_study.records}
                    rowKey={(r) => r.case_id}
                  />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="demand" className="space-y-4">
              <Card>
                <CardHeader>
                  <div>
                    <div className="flex items-center gap-2">
                      <CardTitle>Demand Recovery &amp; Failure-Mode Stress Study (H4)</CardTitle>
                      {research.hypotheses.H4 && <StatusBadge value={research.hypotheses.H4.status} label={`H4: ${research.hypotheses.H4.status}`} />}
                    </div>
                    <CardDescription>
                      Clean max relative error: {research.demand_study.clean_isoelastic_max_rel_error} ·
                      Stress max relative error: {research.demand_study.stress_regime_max_rel_error}
                    </CardDescription>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="rounded-[8px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] p-4 text-xs leading-5 text-[var(--status-warning-ink)] space-y-1.5">
                    <p className="font-semibold uppercase tracking-wide">
                      Honest Negative &amp; Failed Recovery Regimes
                    </p>
                    <p>
                      Under <code>isoelastic_noisy_narrow</code> (±4% log noise across a narrow
                      price spread), log-log OLS degrades severely relative to true{" "}
                      <code>-2.50</code> (measured{" "}
                      <code>
                        abs_relative_error=
                        {formatDecimalForDisplay(
                          research.demand_study.records.find(
                            (r) => r.regime_id === "isoelastic_noisy_narrow"
                          )?.abs_relative_error,
                          { maxFractionDigits: 4 }
                        )}
                      </code>
                      ). Under <code>concentrated_whale_stress_book</code>, discrete midpoint arc
                      elasticity over a sparse book diverges from continuous{" "}
                      <code>Q = 1e8 · P^-2.50</code> (measured{" "}
                      <code>
                        abs_relative_error=
                        {formatDecimalForDisplay(
                          research.demand_study.records.find(
                            (r) => r.regime_id === "concentrated_whale_stress_book"
                          )?.abs_relative_error,
                          { maxFractionDigits: 4 }
                        )}
                      </code>
                      ).
                    </p>
                  </div>
                  <DataTable
                    caption="Demand recovery benchmark outcomes across clean and stress regimes"
                    columns={demandCols}
                    rows={research.demand_study.records}
                    rowKey={(r) => r.regime_id}
                  />
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="ablation" className="space-y-4">
              <Card>
                <CardHeader>
                  <div>
                    <div className="flex items-center gap-2">
                      <CardTitle>Safeguard Verification Ablations (H5)</CardTitle>
                      {research.hypotheses.H5 && <StatusBadge value={research.hypotheses.H5.status} label={`H5: ${research.hypotheses.H5.status}`} />}
                    </div>
                    <CardDescription>{research.hypotheses.H5?.evidence_summary}</CardDescription>
                  </div>
                </CardHeader>
                <CardContent>
                  <DataTable
                    caption="Verification safeguard ablation study"
                    columns={ablationCols}
                    rows={research.ablation_records}
                    rowKey={(r) => r.ablation_id}
                  />
                </CardContent>
              </Card>
            </TabsContent>
          </>
        )}

        {benchmarks && (
          <TabsContent value="benchmarks" className="space-y-6">
            <Card>
              <CardHeader>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <CardTitle>Performance, Break-Even &amp; Memory Telemetry</CardTitle>
                    <StatusBadge value={benchmarks.source} tone="neutral" />
                  </div>
                  <CardDescription>
                    {benchmarks.environment.os_platform} ({benchmarks.environment.machine_arch},{" "}
                    {benchmarks.environment.cpu_count} CPUs) · Python{" "}
                    {benchmarks.environment.python_version} · Measured at{" "}
                    {benchmarks.environment.timestamp_utc}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-5">
                <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-[var(--text-muted)]">Pool Startup Overhead</dt>
                    <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                      {formatDecimalForDisplay(benchmarks.pool_startup_overhead_ms, {
                        maxFractionDigits: 2,
                      })}{" "}
                      ms
                    </dd>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-[var(--text-muted)]">Measured Break-Even N</dt>
                    <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                      {benchmarks.empirical_break_even_batch_size !== null
                        ? `>= ${benchmarks.empirical_break_even_batch_size}`
                        : "Not reached"}
                    </dd>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-[var(--text-muted)]">Peak Process RSS</dt>
                    <dd className="mt-1 text-base font-semibold tabular-nums-mono">
                      {benchmarks.peak_rss_kib.toLocaleString()} KiB
                    </dd>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-[var(--text-muted)]">Benchmark Profile</dt>
                    <dd className="mt-1 text-base font-semibold font-mono">{benchmarks.profile}</dd>
                  </div>
                </dl>

                <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <code className="font-mono text-[var(--text-primary)]">{benchmarks.reproduction_command}</code>
                  <CopyButton value={benchmarks.reproduction_command} label="Copy benchmark command" />
                </div>

                <div className="rounded-[6px] border border-[var(--status-neutral-border)] bg-[var(--status-neutral-bg)] px-3.5 py-2.5 text-xs text-[var(--status-neutral-ink)]">
                  <strong>Memory &amp; Sync API Bound Note:</strong> Full serialized valuation
                  receipts grow linear RSS when buffered end-to-end; synchronous HTTP{" "}
                  <code>/api/v1/valuations/batch</code> enforces a 1,000-item bound while CLI{" "}
                  <code>indenture batch</code> streams up to 100,000 items in 500-item chunks using{" "}
                  <code>O(chunk_size)</code> worker RAM and <code>O(N)</code> SHA-256 item-ID hashes.
                </div>

                <BenchmarkScalingChart points={benchmarks.scaling_curve} />

                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    Single-Instrument &amp; Receipt/ARSC Latency Profiles
                  </h3>
                  <DataTable
                    caption="Single instrument benchmark latencies"
                    columns={workloadCols}
                    rows={[...benchmarks.single_workloads, ...benchmarks.overhead_comparisons]}
                    rowKey={(r, i) => `${r.workload_id}-${i}`}
                  />
                </div>

                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    Measured cProfile CPU Hotspots
                  </h3>
                  <DataTable
                    caption="Top measured Python cProfile CPU frames"
                    columns={hotspotCols}
                    rows={benchmarks.cprofile_hotspots}
                    rowKey={(r) => r.function_key}
                  />
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}
