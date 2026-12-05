import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TooltipProvider } from "@/components/ui/tooltip";
import BatchValuationPage from "@/app/workspace/batch/page";
import ResearchLabPage from "@/app/workspace/research/page";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
  usePathname: () => "/workspace/batch",
}));

describe("Phase 7 Batch Valuation & Research Lab", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("loads batch manifest, executes batch with mixed SUCCEEDED/FAILED isolation, and renders error details", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/fixtures/batch_sample_manifest")) {
          return new Response(
            JSON.stringify({
              fixture_id: "batch_sample_manifest",
              payload: {
                manifest_version: "1.0",
                batch_id: "SAMPLE-BATCH-01",
                items: [{ item_id: "I1" }, { item_id: "I2" }],
              },
            })
          );
        }
        if (url.endsWith("/api/v1/valuations/batch")) {
          return new Response(
            JSON.stringify({
              batch_id: "SAMPLE-BATCH-01",
              execution_mode_requested: "AUTO",
              execution_mode_used: "SEQUENTIAL",
              workers: 4,
              parallel_threshold: 250,
              total_items: 2,
              succeeded_count: 1,
              failed_count: 1,
              http_sync_max_items: 1000,
              items: [
                {
                  input_index: 0,
                  item_id: "I1",
                  status: "SUCCEEDED",
                  instrument_id: "BENCH-REG-USD-5Y",
                  dirty_price_per_100: "101.7013",
                  clean_price_per_100: "100.8610",
                  accrued_interest_per_100: "0.8403",
                  receipt_calculation_hash: "sha256:aaaabbbbccccddddeeeeffff",
                  receipt: { calculation_hash: "sha256:aaaa" },
                  errors: [],
                },
                {
                  input_index: 1,
                  item_id: "I2",
                  status: "FAILED",
                  instrument_id: null,
                  dirty_price_per_100: null,
                  clean_price_per_100: null,
                  accrued_interest_per_100: null,
                  receipt_calculation_hash: null,
                  receipt: null,
                  errors: [
                    {
                      code: "INVALID_INPUT_TYPE",
                      field_path: "coupon_rate",
                      message: "Coupon cannot be negative.",
                      remediation: "Pass non-negative coupon_rate.",
                    },
                  ],
                },
              ],
            })
          );
        }
        return new Response("{}", { status: 404 });
      })
    );

    render(
      <TooltipProvider>
        <BatchValuationPage />
      </TooltipProvider>
    );

    await user.click(screen.getByRole("button", { name: /Load Sample Batch/i }));
    await waitFor(() => {
      expect(screen.getByText("MANIFEST: 2 ITEMS")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Execute Batch/i }));
    await waitFor(() => {
      expect(screen.getByText(/Batch Results · SAMPLE-BATCH-01/i)).toBeInTheDocument();
    });

    expect(screen.getByText("1/2 SUCCEEDED")).toBeInTheDocument();
    expect(screen.getByText("1 FAILED")).toBeInTheDocument();
    expect(screen.getAllByText(/Coupon cannot be negative/i).length).toBeGreaterThanOrEqual(1);

    await user.click(screen.getByRole("button", { name: /Replay/i }));
    expect(window.sessionStorage.getItem("indenture.pendingReplayReceipt")).toContain("sha256:aaaa");

    // Editing manifest invalidates stale batch results immediately
    const manifestBox = screen.getByLabelText(/Batch Manifest JSON/i);
    await user.type(manifestBox, " ");
    expect(screen.queryByText(/Batch Results · SAMPLE-BATCH-01/i)).not.toBeInTheDocument();
  });

  it("renders all 5 Research Lab sections with honest negative findings and benchmark telemetry", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/research/run")) {
          return new Response(
            JSON.stringify({
              engine_version: "0.1.0",
              generator_version: "1.0.0",
              python_version: "3.12.13",
              platform_tag: "Darwin-arm64",
              config_hash: "sha256:config1234567890",
              dataset_hash: "sha256:dataset1234567890",
              reproduction_command: "indenture research run --out-dir experiments/output",
              hypotheses: {
                H1: {
                  hypothesis_id: "H1",
                  statement: "C2D propagation differs across regimes.",
                  status: "SUPPORTED",
                  falsified: false,
                  evidence_summary: "Observed median delta.",
                  caveat_or_null_finding: "Some rejected.",
                },
                H2: {
                  hypothesis_id: "H2",
                  statement: "Combined deltas exceed single factors.",
                  status: "SUPPORTED",
                  falsified: false,
                  evidence_summary: "Factorial > single.",
                  caveat_or_null_finding: "Step-absorbed zeros exist.",
                },
                H3: {
                  hypothesis_id: "H3",
                  statement: "ARSC eliminates under-enclosure.",
                  status: "SUPPORTED",
                  falsified: false,
                  evidence_summary: "0 under-enclosures.",
                  caveat_or_null_finding: "Forward yield path only.",
                },
                H4: {
                  hypothesis_id: "H4",
                  statement: "Clean recovery succeeds but noisy/whale stress fails.",
                  status: "PARTIALLY_SUPPORTED",
                  falsified: false,
                  evidence_summary: "Noisy OLS fails.",
                  caveat_or_null_finding: "Noisy narrow flips sign.",
                },
                H5: {
                  hypothesis_id: "H5",
                  statement: "Suites catch injected flaws.",
                  status: "SUPPORTED",
                  falsified: false,
                  evidence_summary: "All ablations positive.",
                  caveat_or_null_finding: "Requires leap coverage.",
                },
              },
              c2d_study: {
                dev_seed: 20261205,
                held_out_seed: 20261206,
                summary: {
                  total_runs: 110,
                  evaluated_runs: 92,
                  rejected_perturbation_runs: 18,
                  null_step_absorbed_runs: 23,
                  regular_median_dirty_error: "0.025000",
                  irregular_median_dirty_error: "0.080000",
                  max_dirty_price_error_bps: "15.20",
                  single_factor_median_niad: "0.010000",
                  factorial_median_niad: "0.030000",
                  held_out_median_niad: "0.020000",
                  max_niad: "0.100000",
                  max_clearing_price_delta: "0.20",
                },
                records: [
                  {
                    scenario_id: "DEV-01",
                    split: "development",
                    structure_regime: "regular",
                    perturbation_id: "PERT-DC",
                    factor_count: 1,
                    status: "EVALUATED",
                    dirty_price_abs_error: "0.025",
                    dirty_price_error_bps: "2.50",
                    demand_curve_niad: "0.01",
                    clearing_price_delta: "0.0",
                    step_absorbed_null_demand_shift: false,
                    error_note: null,
                  },
                ],
              },
              arsc_study: {
                reference_precision: 600,
                total_cases: 12,
                zero_under_enclosures: 12,
                prec28_mismatch_count: 2,
                prec50_mismatch_count: 1,
                boundary_unresolved_detected: true,
                interior_early_exit_rate: "0.9",
                median_runtime_ratio_vs_fixed256: "0.6",
                records: [
                  {
                    case_id: "ARSC-01",
                    regime: "boundary_midpoint",
                    yield_annual: "0.0525",
                    arsc_status: "STABLE",
                    resolved_precision: 50,
                    arsc_clean_width: "1e-45",
                    prec28_rounded_matches_ref: false,
                    prec50_rounded_matches_ref: true,
                    prec100_rounded_matches_ref: true,
                    encloses_600_digit_reference: true,
                  },
                ],
              },
              demand_study: {
                clean_isoelastic_max_rel_error: "0.0001",
                stress_regime_max_rel_error: "1.40625",
                monotonic_degradation_observed: true,
                records: [
                  {
                    regime_id: "isoelastic_noisy_narrow",
                    estimation_mode: "OBSERVED_PRICE_QUANTITY",
                    stress_level: "1",
                    data_provenance: "SYNTHETIC_EXPERIMENT",
                    true_elasticity: "-2.5000",
                    estimated_elasticity: "0.3733",
                    abs_relative_error: "1.149320",
                  },
                  {
                    regime_id: "concentrated_whale_stress_book",
                    estimation_mode: "ORDERBOOK_IMPLIED",
                    stress_level: "2",
                    data_provenance: "SYNTHETIC_EXPERIMENT",
                    true_elasticity: "-2.5000",
                    estimated_elasticity: "-0.8500",
                    abs_relative_error: "0.660000",
                  },
                ],
              },
              ablation_records: [
                {
                  ablation_id: "ABL-01-CONVENTION-CONTEXT",
                  removed_safeguard: "ISDA leap split",
                  baseline_metric_label: "dirty",
                  baseline_value: "100.0000",
                  ablated_value: "100.0200",
                  impact_delta: "0.0200",
                  failure_description: "Substitutes ACT/365F across leap boundary.",
                },
              ],
            })
          );
        }
        return new Response(
          JSON.stringify({
            source: "RECORDED_STANDARD_ARTIFACT",
            reproduction_command: "indenture benchmark --profile standard",
            profile: "standard",
            schema_version: "1.0",
            seed: 42,
            default_parallel_threshold: 250,
            empirical_break_even_batch_size: 250,
            pool_startup_overhead_ms: "135.60",
            peak_rss_kib: 1489088,
            environment: {
              engine_version: "0.1.0",
              os_platform: "Darwin",
              machine_arch: "arm64",
              cpu_count: 10,
              python_version: "3.12.13",
              git_commit: "c6f0d5e",
              uv_lock_sha256: "sha256:lock",
              timestamp_utc: "2026-12-05T12:00:00Z",
            },
            single_workloads: [
              {
                workload_id: "single_regular_bullet",
                label: "Regular Bullet",
                cold_start_ms: "1.50",
                warm_p50_ms: "1.224",
                warm_p95_ms: "1.310",
                warm_p99_ms: "1.450",
                warm_throughput_per_sec: "817.1",
                peak_traced_kib: "180.0",
                emit_receipt: true,
                include_arsc: false,
              },
            ],
            overhead_comparisons: [],
            scaling_curve: [
              {
                batch_size: 250,
                workers: 4,
                sequential_wall_ms: "420.0",
                sequential_throughput_per_sec: "595.2",
                process_pool_wall_ms: "300.0",
                process_pool_throughput_per_sec: "833.3",
                speedup_ratio: "1.40",
                parity_verified: true,
                succeeded_count: 250,
                failed_count: 0,
              },
            ],
            cprofile_hotspots: [
              {
                function_key: "canonical.py:canonical_json_encode",
                call_count: 1000,
                total_seconds: "0.15",
                cumulative_seconds: "0.45",
                share_of_total_pct: "12.50",
              },
            ],
          })
        );
      })
    );

    render(
      <TooltipProvider>
        <ResearchLabPage />
      </TooltipProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Reproducible Experiment Suite Provenance/i)).toBeInTheDocument();
    });
    expect(screen.getByText("DEV-01")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /3\. Demand Recovery/i }));
    expect(screen.getByText(/Honest Negative & Failed Recovery Regimes/i)).toBeInTheDocument();
    expect(screen.getAllByText("isoelastic_noisy_narrow").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("concentrated_whale_stress_book").length).toBeGreaterThanOrEqual(1);

    await user.click(screen.getByRole("tab", { name: /5\. Benchmarks & RSS/i }));
    expect(screen.getByText(/Darwin \(arm64, 10 CPUs\)/i)).toBeInTheDocument();
    expect(screen.getByText(/1,489,088 KiB/i)).toBeInTheDocument();
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
});
