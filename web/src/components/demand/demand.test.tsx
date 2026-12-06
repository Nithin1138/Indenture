import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TooltipProvider } from "@/components/ui/tooltip";
import DemandIntelligencePage from "@/app/workspace/demand/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/workspace/demand",
}));

describe("Phase 5 Demand Intelligence", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Mode A observed demand estimation with provenance, caveats, and accessible chart/table toggle", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).endsWith("/api/v1/demand/observed")) {
          return new Response(
            JSON.stringify({
              status: "VALID",
              method: "gated_log_log_ols",
              instrument_id: "FIXTURE-USD-5Y-REG",
              estimation_mode: "OBSERVED_PRICE_QUANTITY",
              data_provenance: "SYNTHETIC_EXPERIMENT",
              provenance_label: "[SYNTHETIC_EXPERIMENT | OBSERVED_PRICE_QUANTITY]",
              price_basis: "DIRTY_PRICE",
              quantity_unit: "LOTS",
              sample_size: 5,
              distinct_price_count: 5,
              observations: [
                {
                  observation_id: "OBS-1",
                  observed_at: "2026-03-10T10:00:00+00:00",
                  price: "95.0000",
                  quantity: "11367",
                  observation_type: "INDICATION",
                },
                {
                  observation_id: "OBS-5",
                  observed_at: "2026-03-10T10:20:00+00:00",
                  price: "106.0000",
                  quantity: "8648",
                  observation_type: "INDICATION",
                },
              ],
              signed_elasticity: "-2.499801",
              abs_elasticity: "2.499801",
              intercept_ln_scale: "20.72",
              r_squared: "0.999998",
              residual_standard_error: "0.0002",
              ci_95_lower_normal: "-2.5010",
              ci_95_upper_normal: "-2.4986",
              ci_95_lower_student_t: "-2.5016",
              ci_95_upper_student_t: "-2.4980",
              ci_95_lower_hc3_student_t: "-2.5019",
              ci_95_upper_hc3_student_t: "-2.4977",
              ci_95_lower_bootstrap: "-2.5015",
              ci_95_upper_bootstrap: "-2.4981",
              max_cooks_distance: "0.4120",
              log_price_span: "0.1178",
              degrees_of_freedom: 3,
              warnings: [],
              caveats: ["Observational regression cannot establish causality."],
            })
          );
        }
        return new Response("{}", { status: 404 });
      })
    );

    render(
      <TooltipProvider>
        <DemandIntelligencePage />
      </TooltipProvider>
    );

    await user.click(screen.getByRole("button", { name: /Estimate Observed Elasticity/i }));
    await waitFor(() => {
      expect(screen.getByText(/Estimation Output \(gated_log_log_ols\)/i)).toBeInTheDocument();
    });

    expect(screen.getByText("-2.499801")).toBeInTheDocument();
    expect(screen.getByText(/95% Student-t CI/i)).toBeInTheDocument();
    expect(screen.getByText(/95% HC3-t CI/i)).toBeInTheDocument();
    expect(screen.getByText(/Max Cook's D/i)).toBeInTheDocument();
    expect(screen.getByText(/ln\(Pmax\/Pmin\):/i)).toBeInTheDocument();
    expect(screen.getByText(/Synthetic Data Notice/i)).toBeInTheDocument();
    expect(screen.getByRole("graphics-document")).toBeInTheDocument();

    // Editing manifest invalidates stale estimation output cleanly
    await user.click(screen.getByRole("tab", { name: /Data Table View/i }));
    expect(screen.getByText("OBS-1")).toBeInTheDocument();

    const textarea = screen.getByLabelText(/ObservedDemandInput JSON Manifest/i);
    await user.type(textarea, " ");
    expect(screen.queryByText(/Estimation Output/i)).not.toBeInTheDocument();
  });

  it("separates Mode B order-book curve and clears auctions with discrete step function chart", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).endsWith("/api/v1/demand/orderbook")) {
          return new Response(
            JSON.stringify({
              status: "VALID",
              instrument_id: "FIXTURE-USD-5Y-REG",
              estimation_mode: "ORDERBOOK_IMPLIED",
              data_provenance: "SYNTHETIC_EXPERIMENT",
              provenance_label: "[SYNTHETIC_EXPERIMENT | ORDERBOOK_IMPLIED]",
              price_basis: "DIRTY_PRICE",
              quantity_unit: "FACE_AMOUNT",
              is_step_function: true,
              point_derivative_exists: false,
              non_competitive_total_quantity: "1000",
              mapped_orders: [
                {
                  order_id: "ORD-001",
                  instrument_id: "FIXTURE-USD-5Y-REG",
                  quantity: "2000",
                  quantity_unit: "FACE_AMOUNT",
                  source_type: "SYNTHETIC_ORDERBOOK",
                  valid_from: "2026-03-10T09:00:00+00:00",
                  valid_until: "2026-03-10T12:00:00+00:00",
                  is_non_competitive: false,
                  limit_type: "MINIMUM_YIELD",
                  limit_value: "0.0490",
                  reservation_price_per_100: "103.0051",
                  price_basis: "DIRTY_PRICE",
                  is_active: true,
                },
              ],
              steps_count: 2,
              steps: [
                {
                  price_threshold_per_100: "100.8000",
                  cumulative_quantity: "9000",
                  marginal_quantity_at_threshold: "4000",
                },
                {
                  price_threshold_per_100: "103.0051",
                  cumulative_quantity: "2000",
                  marginal_quantity_at_threshold: "2000",
                },
              ],
              auction: {
                auction_method: "UNIFORM_PRICE",
                tie_breaking: "PRO_RATA",
                non_competitive_allocation: "CAPPED_PRO_RATA",
                lot_size: "1000",
                supply_quantity: "6000",
                non_competitive_allocated: "1000",
                competitive_supply_available: "5000",
                competitive_allocated: "5000",
                total_allocated: "6000",
                clearing_price_per_100: "100.8000",
                weighted_avg_competitive_price_per_100: "100.8000",
                is_undersubscribed: false,
                allocations: [
                  {
                    order_id: "ORD-001",
                    is_non_competitive: false,
                    submitted_quantity: "2000",
                    allocated_quantity: "2000",
                    unfilled_quantity: "0",
                    reservation_price_per_100: "103.0051",
                    pay_price_per_100: "100.8000",
                    fill_status: "FILLED",
                  },
                ],
                warnings: [],
              },
            })
          );
        }
        return new Response("{}", { status: 404 });
      })
    );

    render(
      <TooltipProvider>
        <DemandIntelligencePage />
      </TooltipProvider>
    );

    await user.click(screen.getByRole("tab", { name: /Mode B: Order-Book-Implied/i }));
    await user.click(screen.getByRole("button", { name: /Build Demand Curve & Clear Auction/i }));

    await waitFor(() => {
      expect(screen.getByText(/Stepwise Demand Curve \(FIXTURE-USD-5Y-REG\)/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/point_derivative_exists: false/i)).toBeInTheDocument();
    expect(screen.getByText(/Auction Clearing \(UNIFORM_PRICE/i)).toBeInTheDocument();
    expect(screen.getByText("103.0051")).toBeInTheDocument();
    expect(screen.getByText("FILLED")).toBeInTheDocument();
  });
});
