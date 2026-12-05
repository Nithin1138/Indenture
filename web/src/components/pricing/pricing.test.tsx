import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TooltipProvider } from "@/components/ui/tooltip";
import BondPricingWorkspacePage from "@/app/workspace/pricing/page";
import { buildTermSheetPayload, EMPTY_CONTRACT_FORM, EMPTY_MARKET_FORM } from "./pricing-models";
import { ValuationResults } from "./valuation-results";
import type { PriceValuationResponse } from "@/lib/api-types";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
  usePathname: () => "/workspace/pricing",
}));

const SAMPLE_BOND_FIXTURE = {
  schema_version: "1.0",
  instrument_id: "FIXTURE-USD-5Y-REG",
  instrument_type: "FIXED_RATE_BULLET",
  currency: "USD",
  face_value_per_unit: "1000.00",
  coupon_rate: "0.0550",
  coupon_frequency_per_year: 2,
  issue_date: "2025-01-15",
  accrual_start_date: "2025-01-15",
  first_coupon_date: null,
  last_coupon_date: null,
  maturity_date: "2030-01-15",
  schedule: {
    generation_direction: "BACKWARD",
    roll_convention: "DAY_15",
    end_of_month: false,
    stub_rule: "NONE",
    business_day_convention: "UNADJUSTED",
    calendar_id: "WEEKEND_ONLY",
    calendar_version: "2026.1",
  },
  accrual_day_count: "30_360_US_NASD",
  settlement: {
    trade_date: null,
    settlement_date: "2026-03-10",
    settlement_lag_business_days: null,
    settlement_calendar_id: null,
  },
  yield_convention: {
    method: "NOMINAL_PERIODIC",
    compounding_frequency_per_year: 2,
    time_basis: "30_360_US_NASD",
  },
  quote: {
    basis: "PER_100_FACE",
    tick: "0.0001",
    rounding_mode: "ROUND_HALF_EVEN",
  },
  provenance: {
    term_sheet_source: "indenture_sample_fixture",
    source_reference: "fixtures/bonds/regular_usd_5y.json",
  },
};

const SAMPLE_MARKET_FIXTURE = {
  snapshot_schema_version: "1.0",
  snapshot_id: "SNAP-FIXTURE-USD-5Y",
  instrument_id: "FIXTURE-USD-5Y-REG",
  observed_at: "2026-03-10T10:29:45+00:00",
  received_at: "2026-03-10T10:29:50+00:00",
  data_type: "YIELD",
  value: "0.0525",
  unit: "DECIMAL_ANNUAL_YIELD",
  currency: "USD",
  source: "SYNTHETIC_EVAL_FEED",
  quality_metadata: {
    is_synthetic: true,
    quality_policy_id: "EVAL_EXPLICIT_POLICY",
    quality_policy_version: "1.0",
  },
};

const SAMPLE_POLICY_FIXTURE = {
  policy_id: "EVAL_EXPLICIT_POLICY",
  policy_version: "1.0",
  instrument_profile: "fixed_rate_and_zcb_evaluation",
  max_clock_skew_seconds: 5,
  require_policy_metadata_match: true,
  allow_exact_duplicate_dedup: true,
  allow_warn_outcomes: true,
  rules_by_type: {
    YIELD: {
      warn_max_age_seconds: 120,
      reject_max_age_seconds: 600,
      allowed_units: ["DECIMAL_ANNUAL_YIELD"],
    },
  },
};

const SAMPLE_VALUATION_RESPONSE: PriceValuationResponse = {
  status: "SUCCEEDED",
  instrument_id: "FIXTURE-USD-5Y-REG",
  convention_fingerprint: "sha256:aaaabbbbccccddddeeeeffff",
  canonical_contract: SAMPLE_BOND_FIXTURE,
  contract_interpretation: {
    instrument_type: "FIXED_RATE_BULLET",
    currency: "USD",
    accrual_day_count: "30_360_US_NASD",
    coupon_frequency_per_year: 2,
    generation_direction: "BACKWARD",
    roll_convention: "DAY_15",
    end_of_month: false,
    stub_rule: "NONE",
    business_day_convention: "UNADJUSTED",
    calendar_id: "WEEKEND_ONLY",
    calendar_version: "2026.1",
    settlement_date: "2026-03-10",
    settlement_calendar_id: null,
    compounding_method: "NOMINAL_PERIODIC",
    compounding_frequency_per_year: 2,
    yield_time_basis: "30_360_US_NASD",
  },
  trust_gate: {
    snapshot_id: "SNAP-FIXTURE-USD-5Y",
    snapshot_hash: "sha256:snap",
    trust_status: "ACCEPT",
    bound_data_type: "YIELD",
    bound_quote_value: "0.0525",
    bound_observation_hash: "sha256:obs",
    decisions: [
      {
        observation_index: 0,
        snapshot_id: "SNAP-FIXTURE-USD-5Y",
        data_type: "YIELD",
        value: "0.0525",
        unit: "DECIMAL_ANNUAL_YIELD",
        outcome: "ACCEPT",
        reason_codes: ["VALID_OBSERVATION"],
        explanation: "Accepted within age and bounds.",
        observation_hash: "sha256:obs",
      },
    ],
  },
  valuation: {
    settlement_date: "2026-03-10",
    currency: "USD",
    face_value_per_unit: "1000.00",
    yield_annual: "0.0525",
    dirty_price_per_100: "101.701285999999",
    clean_price_per_100: "100.861008",
    accrued_interest_per_100: "0.8402777777",
    rounded_dirty_price_per_100: "101.7013",
    rounded_clean_price_per_100: "100.8610",
    rounded_accrued_interest_per_100: "0.8403",
    dirty_consideration: "1017.01286",
    clean_consideration: "1008.61008",
    accrued_interest_amount: "8.402778",
    quote_tick: "0.0001",
    quote_rounding_mode: "ROUND_HALF_EVEN",
    decimal_policy_precision: 50,
    price_explanation: {
      accrued_period_index: 3,
      accrual_start_date: "2026-01-15",
      accrual_end_date: "2026-07-15",
      settlement_date: "2026-03-10",
      accrual_fraction: "0.152777777777",
      accrual_fraction_numerator: 55,
      accrual_fraction_denominator: 360,
      dirty_minus_accrued_equals_clean: true,
    },
    cash_flow_traces: [
      {
        event_index: 0,
        period_index: 3,
        flow_type: "COUPON",
        accrual_start: "2026-01-15",
        accrual_end: "2026-07-15",
        payment_date: "2026-07-15",
        discount_target_date: "2026-07-15",
        accrual_fraction: "0.5",
        coupon_per_100: "2.75",
        principal_per_100: "0",
        total_per_100: "2.75",
        coupon_amount: "27.50",
        principal_amount: "0",
        total_amount: "27.50",
        discount_time_years: "0.3472222",
        discount_factor: "0.98216",
        pv_per_100: "2.7009",
        pv_amount: "27.009",
      },
    ],
    solve_result: null,
    arithmetic_flags: [],
  },
  risk_metrics: {
    macaulay_duration_years: "3.480000",
    modified_duration_years: "3.391000",
    convexity: "13.200000",
    bump_size: "0.0001",
    bump_method: "CENTRAL_FINITE_DIFFERENCE",
    dv01_price_basis: "DIRTY_PRICE",
    dv01_sign_convention: "POSITIVE_FOR_1BP_YIELD_DROP",
    dv01_per_100: "0.034500",
    dv01_down_per_100: "0.034510",
    dv01_contractual: "0.345000",
    fd_modified_duration_years: "3.391000",
    fd_convexity: "13.200000",
    arithmetic_flags: [],
  },
  arsc_certificate: {
    certificate_version: "1.0",
    interval_method_version: "1.0",
    path_scope: "FORWARD_YIELD_TO_PRICE_ONLY",
    scope_disclaimer: "Checks rounding-to-tick stability only.",
    status: "STABLE",
    resolved_precision: 50,
    quote_tick: "0.0001",
    quote_rounding_mode: "ROUND_HALF_EVEN",
    precision_ladder: [50, 80, 120, 180, 256],
    dirty_interval: { lower: "101.701285", upper: "101.701286" },
    clean_interval: { lower: "100.861008", upper: "100.861009" },
    accrued_interval: { lower: "0.840277", upper: "0.840278" },
    certified_dirty_price_per_100: "101.7013",
    certified_clean_price_per_100: "100.8610",
    certified_accrued_interest_per_100: "0.8403",
    unresolved_reason: null,
  },
  receipt: {
    receipt_schema_version: "1.0",
    engine_version: "0.1.0",
    calculation_hash: "sha256:deadbeefdeadbeefdeadbeefdeadbeef",
    algorithm_versions: { pricing: "1.0", arsc: "1.0" },
    calculation_payload: { verification_result: { status: "VERIFIED" } },
  },
  receipt_canonical_json: '{"calculation_hash":"sha256:deadbeef"}',
};

function createPricingFetchMock({ failSecondValidation = false }: { failSecondValidation?: boolean } = {}) {
  let validateCount = 0;
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/api/v1/fixtures/bond_regular_usd_5y")) {
      return new Response(
        JSON.stringify({ fixture_id: "bond_regular_usd_5y", payload: SAMPLE_BOND_FIXTURE })
      );
    }
    if (url.endsWith("/api/v1/fixtures/market_regular_usd_yield")) {
      return new Response(
        JSON.stringify({ fixture_id: "market_regular_usd_yield", payload: SAMPLE_MARKET_FIXTURE })
      );
    }
    if (url.endsWith("/api/v1/fixtures/policy_explicit_market")) {
      return new Response(
        JSON.stringify({ fixture_id: "policy_explicit_market", payload: SAMPLE_POLICY_FIXTURE })
      );
    }
    if (url.endsWith("/api/v1/termsheets/validate")) {
      validateCount += 1;
      if (failSecondValidation && validateCount > 1) {
        return new Response(
          JSON.stringify({
            status: "INVALID",
            instrument_id: "FIXTURE-USD-5Y-REG",
            convention_fingerprint: null,
            canonical_contract: null,
            provenance: null,
            errors: [
              {
                code: "INVALID_DECIMAL",
                field_path: "termsheet.coupon_rate",
                message: "Coupon rate is invalid.",
                remediation: "Provide a strict decimal annual rate.",
              },
            ],
          })
        );
      }
      return new Response(
        JSON.stringify({
          status: "VALID",
          instrument_id: "FIXTURE-USD-5Y-REG",
          convention_fingerprint: "sha256:aaaabbbbccccddddeeeeffff",
          canonical_contract: SAMPLE_BOND_FIXTURE,
          provenance: {},
          errors: [],
        })
      );
    }
    if (url.endsWith("/api/v1/valuations/price")) {
      return new Response(JSON.stringify(SAMPLE_VALUATION_RESPONSE));
    }
    return new Response("{}", { status: 404 });
  });
}

async function setupCalculatedSample(user: ReturnType<typeof userEvent.setup>) {
  render(
    <TooltipProvider>
      <BondPricingWorkspacePage />
    </TooltipProvider>
  );
  await user.click(screen.getByRole("button", { name: /Load Sample Bond/i }));
  await waitFor(() => {
    expect(screen.getByLabelText(/Instrument Identifier/i)).toHaveValue("FIXTURE-USD-5Y-REG");
  });
  await user.click(screen.getByRole("button", { name: /Validate Contract via API/i }));
  await waitFor(() => {
    expect(screen.getByText(/Compiled Canonical Contract: FIXTURE-USD-5Y-REG/i)).toBeInTheDocument();
  });
  await user.click(screen.getByRole("button", { name: /Load Sample Quote/i }));
  await waitFor(() => {
    expect(screen.getByLabelText(/Quote Value/i)).toHaveValue("0.0525");
  });
  await user.click(screen.getByRole("button", { name: /Calculate Valuation/i }));
  await waitFor(() => {
    expect(screen.getByText(/Step 5A · Valuation Summary/i)).toBeInTheDocument();
  });
}

describe("Phase 4 & Phase A Bond Pricing Workflow", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("enforces zero silent material defaults on initial blank forms", () => {
    expect(EMPTY_CONTRACT_FORM.instrument_type).toBe("");
    expect(EMPTY_CONTRACT_FORM.accrual_day_count).toBe("");
    expect(EMPTY_CONTRACT_FORM.settlement_mode).toBe("");
    expect(EMPTY_CONTRACT_FORM.quote_rounding_mode).toBe("");
    expect(EMPTY_MARKET_FORM.data_type).toBe("");
    expect(EMPTY_MARKET_FORM.unit).toBe("");
  });

  it("disables coupon inputs on ZERO_COUPON and disables ARSC on non-YIELD quotes", async () => {
    const user = userEvent.setup();
    render(
      <TooltipProvider>
        <BondPricingWorkspacePage />
      </TooltipProvider>
    );

    const instSelect = screen.getByLabelText(/Instrument Structure/i);
    await user.selectOptions(instSelect, "ZERO_COUPON");
    expect(screen.getByLabelText(/Annual Coupon Rate/i)).toBeDisabled();
    expect(screen.getByLabelText(/Coupon Frequency/i)).toBeDisabled();

    const quoteType = screen.getByLabelText(/Market Quote Type/i);
    await user.selectOptions(quoteType, "CLEAN_PRICE");
    expect(screen.getByLabelText(/Include ARSC Numerical Stability Certificate/i)).toBeDisabled();
    expect(screen.getByLabelText(/Quote Unit/i)).toHaveValue("PER_100_FACE");
  });

  it("runs complete sample load -> validate -> valuation -> receipt inspection flow", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", createPricingFetchMock());
    await setupCalculatedSample(user);

    expect(screen.getAllByText("101.701285").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("STABLE")).toBeInTheDocument();
    expect(screen.getByText(/Step 5D · Cash-Flow Explorer \(1 scheduled events\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Step 5G · Canonical Evidence Receipt/i)).toBeInTheDocument();
    expect(screen.getByText("ENGINE CONSISTENCY: VERIFIED")).toBeInTheDocument();

    // Handoff to Verification & Replay stores receipt cleanly in sessionStorage
    await user.click(screen.getByRole("button", { name: /Verify & Replay Receipt/i }));
    expect(window.sessionStorage.getItem("indenture.pendingReplayReceipt")).toContain("sha256:deadbeef");
    expect(pushMock).toHaveBeenCalledWith("/workspace/verify");
  });

  it("invalidates stale valuation results and receipts when coupon, maturity, yield, quote type, or quote policy changes", async () => {
    const scenarios: Array<{ label: string; action: (user: ReturnType<typeof userEvent.setup>) => Promise<void> }> = [
      {
        label: "change coupon rate",
        action: async (user) => {
          const couponInput = screen.getByLabelText(/Annual Coupon Rate/i);
          await user.clear(couponInput);
          await user.type(couponInput, "0.0600");
        },
      },
      {
        label: "change maturity date",
        action: async (user) => {
          const matInput = screen.getByLabelText(/Maturity Date/i);
          await user.clear(matInput);
          await user.type(matInput, "2031-01-15");
        },
      },
      {
        label: "change yield value",
        action: async (user) => {
          const quoteInput = screen.getByLabelText(/Quote Value/i);
          await user.clear(quoteInput);
          await user.type(quoteInput, "0.0610");
        },
      },
      {
        label: "change quote type",
        action: async (user) => {
          const quoteType = screen.getByLabelText(/Market Quote Type/i);
          await user.selectOptions(quoteType, "CLEAN_PRICE");
        },
      },
      {
        label: "change market snapshot id / quality input",
        action: async (user) => {
          const snapInput = screen.getByLabelText(/Snapshot ID/i);
          await user.clear(snapInput);
          await user.type(snapInput, "SNAP-EDITED-01");
        },
      },
    ];

    for (const scenario of scenarios) {
      const user = userEvent.setup();
      vi.stubGlobal("fetch", createPricingFetchMock());
      await setupCalculatedSample(user);

      expect(screen.getByRole("button", { name: /Download Receipt JSON/i })).toBeInTheDocument();
      await scenario.action(user);

      expect(
        screen.queryByText(/Step 5A · Valuation Summary/i),
        `${scenario.label} failed to clear valuation summary`
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: /Download Receipt JSON/i }),
        `${scenario.label} left stale receipt downloadable`
      ).not.toBeInTheDocument();
      expect(screen.queryByText("Valuation Ready")).not.toBeInTheDocument();
      window.sessionStorage.clear();
      vi.restoreAllMocks();
      document.body.innerHTML = "";
    }
  });

  it("clears prior valuation when contract validation returns INVALID", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", createPricingFetchMock({ failSecondValidation: true }));
    await setupCalculatedSample(user);

    await user.click(screen.getByRole("button", { name: /Validate Contract via API/i }));
    await waitFor(() => {
      expect(screen.getByText("Contract: INVALID")).toBeInTheDocument();
    });

    expect(screen.queryByText(/Step 5A · Valuation Summary/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Download Receipt JSON/i })).not.toBeInTheDocument();
  });

  it("never falls back to VERIFIED when verification_result status is missing", () => {
    const missingStatusReceipt: PriceValuationResponse = {
      ...SAMPLE_VALUATION_RESPONSE,
      receipt: {
        ...SAMPLE_VALUATION_RESPONSE.receipt,
        calculation_payload: {},
      },
    };
    render(
      <TooltipProvider>
        <ValuationResults result={missingStatusReceipt} />
      </TooltipProvider>
    );

    expect(screen.getByText("ENGINE CONSISTENCY: NOT_AVAILABLE")).toBeInTheDocument();
    expect(
      screen.getByText(/Not equivalent to SHA-256 digest checking or full deterministic receipt replay/i)
    ).toBeInTheDocument();
  });

  it("ignores delayed in-flight valuation responses when coupon, quote, or ARSC changes mid-flight", async () => {
    const scenarios: Array<{ label: string; edit: (user: ReturnType<typeof userEvent.setup>) => Promise<void> }> = [
      {
        label: "edit coupon during in-flight valuation",
        edit: async (user) => {
          const couponInput = screen.getByLabelText(/Annual Coupon Rate/i);
          await user.clear(couponInput);
          await user.type(couponInput, "0.0925");
        },
      },
      {
        label: "edit market quote during in-flight valuation",
        edit: async (user) => {
          const quoteInput = screen.getByLabelText(/Quote Value/i);
          await user.clear(quoteInput);
          await user.type(quoteInput, "0.0815");
        },
      },
      {
        label: "toggle ARSC checkbox during in-flight valuation",
        edit: async (user) => {
          const arscToggle = screen.getByLabelText(/Include ARSC Numerical Stability Certificate/i);
          await user.click(arscToggle);
        },
      },
    ];

    for (const scenario of scenarios) {
      const user = userEvent.setup();
      let resolveDelayedPrice: ((val: Response) => void) | null = null;
      const baseFetch = createPricingFetchMock();
      vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url.endsWith("/api/v1/valuations/price")) {
          return new Promise<Response>((resolve) => {
            resolveDelayedPrice = resolve;
          });
        }
        return baseFetch(input);
      });

      render(
        <TooltipProvider>
          <BondPricingWorkspacePage />
        </TooltipProvider>
      );
      await user.click(screen.getByRole("button", { name: /Load Sample Bond/i }));
      await waitFor(() => {
        expect(screen.getByDisplayValue("FIXTURE-USD-5Y-REG")).toBeInTheDocument();
      });
      await user.click(screen.getByRole("button", { name: /Load Sample Quote/i }));
      await waitFor(() => {
        expect(screen.getByLabelText(/Quote Value/i)).toHaveValue("0.0525");
      });

      await user.click(screen.getByRole("button", { name: /Calculate Valuation/i }));
      expect(resolveDelayedPrice).not.toBeNull();

      await scenario.edit(user);

      // Delayed stale response arrives AFTER form mutation
      resolveDelayedPrice!(
        new Response(JSON.stringify(SAMPLE_VALUATION_RESPONSE), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
      await Promise.resolve();
      await Promise.resolve();

      expect(
        screen.queryByText(/Step 5A · Valuation Summary/i),
        `${scenario.label} rendered stale valuation`
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: /Download Receipt JSON/i }),
        `${scenario.label} exposed stale receipt download`
      ).not.toBeInTheDocument();
      expect(screen.queryByText("Valuation Ready")).not.toBeInTheDocument();
      expect(screen.queryByText("Valuation Request Rejected")).not.toBeInTheDocument();

      window.sessionStorage.clear();
      vi.restoreAllMocks();
      document.body.innerHTML = "";
    }
  });

  it("emits no silent defaults from empty contract form and renders precision advisories", () => {
    const emptyPayload = buildTermSheetPayload(EMPTY_CONTRACT_FORM);
    expect((emptyPayload.yield_convention as Record<string, unknown>).method).toBe("");
    expect((emptyPayload.quote as Record<string, unknown>).basis).toBe("");

    render(
      <TooltipProvider>
        <ValuationResults
          result={{
            ...SAMPLE_VALUATION_RESPONSE,
            warnings: ["ARSC precision 120 differs from policy prec 50"],
          }}
        />
      </TooltipProvider>
    );
    expect(screen.getByText("ARSC precision 120 differs from policy prec 50")).toBeInTheDocument();
  });
});
