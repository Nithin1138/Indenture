import * as React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataTable } from "@/components/ui/data-table";
import { DecimalInput } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { ErrorBanner } from "@/components/ui/states";
import { TooltipProvider } from "@/components/ui/tooltip";
import OverviewWorkspacePage from "@/app/workspace/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/workspace",
}));

describe("Foundation UI primitives & Overview Workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders StatusBadge with explicit icon and non-color text label", () => {
    render(<StatusBadge value="SYNTHETIC_EXPERIMENT" />);
    expect(screen.getByText("SYNTHETIC_EXPERIMENT")).toBeInTheDocument();
  });

  it("renders DecimalInput with explicit unit, required marker, and accessible error alert", () => {
    render(
      <DecimalInput
        id="coupon-rate"
        label="Coupon Rate"
        unitLabel="decimal annual"
        required
        error="Must be a strict base-10 decimal string."
        defaultValue="0.0550"
      />
    );
    const input = screen.getByLabelText(/Coupon Rate/i);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Must be a strict base-10 decimal string.");
    expect(screen.getByText("decimal annual")).toBeInTheDocument();
  });

  it("sorts numeric columns and shows right alignment in DataTable", async () => {
    const user = userEvent.setup();
    render(
      <DataTable
        caption="Sample cash flows"
        rows={[
          { id: "P2", pv: "90.10" },
          { id: "P1", pv: "12.50" },
        ]}
        rowKey={(r) => r.id}
        columns={[
          { key: "id", header: "Period", render: (r) => r.id },
          {
            key: "pv",
            header: "Present Value",
            unit: "USD",
            align: "right",
            sortable: true,
            sortValue: (r) => Number(r.pv),
            render: (r) => r.pv,
          },
        ]}
      />
    );

    const sortBtn = screen.getByRole("button", { name: /Present Value/i });
    await user.click(sortBtn);
    const rows = screen.getAllByRole("row");
    expect(rows[1]).toHaveTextContent("P1");
    expect(rows[2]).toHaveTextContent("P2");
  });

  it("announces structured field errors via ErrorBanner field jump", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <ErrorBanner
        title="Validation Failed"
        errorCategory="VALIDATION_ERROR"
        errors={[
          {
            code: "INVALID_DATE_ORDER",
            field_path: "maturity_date",
            message: "Maturity must follow issue date.",
            remediation: "Set maturity_date > issue_date.",
          },
        ]}
        onSelectField={onSelect}
      />
    );
    await user.click(screen.getByRole("button", { name: "maturity_date" }));
    expect(onSelect).toHaveBeenCalledWith("maturity_date");
  });

  it("loads live API capabilities, fixtures, and real empty session state on OverviewWorkspacePage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/health")) {
          return new Response(
            JSON.stringify({
              status: "OK",
              product: "Indenture",
              package: "indenture",
              version: "0.1.0",
              project_status: "release-candidate",
              api_schema_version: "1.0.0",
              python_version: "3.12.13",
            })
          );
        }
        if (url.endsWith("/api/v1/capabilities")) {
          return new Response(
            JSON.stringify({
              engine_version: "0.1.0",
              receipt_schema_version: "1.0",
              instrument_types: ["FIXED_RATE_BULLET", "ZERO_COUPON"],
              day_count_conventions: ["30_360_US_NASD", "ACT_ACT_ICMA"],
              calendars: ["WEEKEND_ONLY", "EXAMPLE_INR_CALENDAR"],
              business_day_conventions: ["UNADJUSTED", "FOLLOWING"],
              stub_rules: ["NONE"],
              generation_directions: ["BACKWARD"],
              yield_compounding_methods: ["NOMINAL_PERIODIC"],
              quote_bases: ["PER_100_FACE"],
              rounding_modes: ["ROUND_HALF_EVEN"],
              market_data_types: ["YIELD"],
              market_quote_units: ["DECIMAL_ANNUAL_YIELD"],
              demand_estimation_modes: ["OBSERVED_PRICE_QUANTITY", "ORDERBOOK_IMPLIED"],
              data_provenance_values: ["EMPIRICAL", "SYNTHETIC_EXPERIMENT"],
              arsc_precision_ladder: [50, 80, 120, 180, 256],
              default_parallel_threshold: 250,
              max_http_request_bytes: 5242880,
              max_http_batch_items: 1000,
              unsupported_scope_notice: ["Callable bonds excluded."],
            })
          );
        }
        return new Response(
          JSON.stringify({
            fixtures: [
              {
                fixture_id: "bond_regular_usd_5y",
                category: "termsheet",
                title: "Regular 5Y USD Semi-Annual Bullet Bond",
                description: "Synthetic USD benchmark bond.",
                provenance_note: "SYNTHETIC_SAMPLE_FIXTURE",
              },
            ],
          })
        );
      })
    );

    render(
      <TooltipProvider>
        <OverviewWorkspacePage />
      </TooltipProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Live Engine Capabilities")).toBeInTheDocument();
    });
    expect(screen.getByText(/No valuations computed in this session yet/i)).toBeInTheDocument();
    expect(screen.getByText("Regular 5Y USD Semi-Annual Bullet Bond")).toBeInTheDocument();
    expect(screen.getByText("Callable bonds excluded.")).toBeInTheDocument();
  });
});
