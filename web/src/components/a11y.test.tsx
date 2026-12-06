import fs from "node:fs";
import path from "node:path";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LandingPage from "@/app/page";
import OverviewWorkspacePage from "@/app/workspace/page";
import BondPricingWorkspacePage from "@/app/workspace/pricing/page";
import DemandIntelligencePage from "@/app/workspace/demand/page";
import VerifyReplayPage from "@/app/workspace/verify/page";
import BatchValuationPage from "@/app/workspace/batch/page";
import ResearchLabPage from "@/app/workspace/research/page";
import DocumentationPage from "@/app/workspace/docs/page";
import { AppShell } from "@/components/layout/app-shell";
import { ThemeProvider, ThemeToggle } from "@/components/theme/theme-provider";
import { DataTable } from "@/components/ui/data-table";
import { TooltipProvider } from "@/components/ui/tooltip";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/workspace",
}));

function buildMockFetchResponse(url: string): Response {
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
        calendars: ["WEEKEND_ONLY"],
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
  if (url.endsWith("/api/v1/fixtures")) {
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
  }
  if (url.endsWith("/api/v1/research/benchmarks")) {
    return new Response(
      JSON.stringify({
        schema_version: "1.0",
        command: "python -m indenture.benchmark",
        benchmarks: [],
        notes: ["Synthetic benchmark probe."],
      })
    );
  }
  return new Response(JSON.stringify({ detail: "Mock not configured" }), { status: 404 });
}

describe("Phase 8 cross-page accessibility & UI refinements", () => {
  beforeEach(() => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) =>
      Promise.resolve(buildMockFetchResponse(String(input)))
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("enforces single h1, main landmark, skip link, and zero raw markdown backticks across all 8 routes", async () => {
    const layoutSrc = fs.readFileSync(path.resolve(process.cwd(), "src/app/layout.tsx"), "utf-8");
    expect(layoutSrc).toContain('href="#main-content"');
    expect(layoutSrc).toContain('className="skip-link"');

    const landing = render(
      <TooltipProvider>
        <LandingPage />
      </TooltipProvider>
    );
    expect(landing.container.querySelectorAll("h1")).toHaveLength(1);
    expect(landing.container.querySelector("main#main-content")).toBeInTheDocument();
    expect(landing.container.textContent).not.toContain("`");
    landing.unmount();

    const workspacePages: Array<{ name: string; element: React.ReactElement }> = [
      { name: "overview", element: <OverviewWorkspacePage /> },
      { name: "pricing", element: <BondPricingWorkspacePage /> },
      { name: "demand", element: <DemandIntelligencePage /> },
      { name: "verify", element: <VerifyReplayPage /> },
      { name: "batch", element: <BatchValuationPage /> },
      { name: "research", element: <ResearchLabPage /> },
      { name: "docs", element: <DocumentationPage /> },
    ];

    for (const page of workspacePages) {
      const rendered = render(
        <TooltipProvider>
          <AppShell>{page.element}</AppShell>
        </TooltipProvider>
      );
      await waitFor(() => {
        expect(rendered.container.querySelectorAll("h1")).toHaveLength(1);
      });
      expect(rendered.container.querySelector("main#main-content")).toBeInTheDocument();
      expect(rendered.container.querySelector('nav[aria-label="Workspace navigation"]')).toBeInTheDocument();
      expect(rendered.container.querySelector('nav[aria-label="Breadcrumb"]')).toBeInTheDocument();
      expect(rendered.container.textContent, `${page.name} rendered raw backticks`).not.toContain("`");
      rendered.unmount();
    }
  });

  it("opens and closes the mobile navigation drawer with Escape and restores focus", async () => {
    const user = userEvent.setup();
    render(
      <TooltipProvider>
        <AppShell>
          <h1>Workspace Heading</h1>
        </AppShell>
      </TooltipProvider>
    );

    const trigger = screen.getByRole("button", { name: "Open workspace navigation" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const dialog = screen.getByRole("dialog", { name: "Workspace navigation menu" });
    expect(dialog).toHaveAttribute("aria-modal", "true");

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Workspace navigation menu" })).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    await waitFor(() => {
      expect(trigger).toHaveFocus();
    });
  });

  it("provides a focusable scrollable region and mobile hint on DataTable", () => {
    render(
      <DataTable
        caption="Verification matrix"
        rows={[{ id: "INV-01", status: "PASS" }]}
        rowKey={(row) => row.id}
        columns={[
          { key: "id", header: "Invariant", render: (row) => row.id },
          { key: "status", header: "Result", render: (row) => row.status },
        ]}
      />
    );

    const scrollRegion = screen.getByRole("region", { name: "Verification matrix scrollable table" });
    expect(scrollRegion).toHaveAttribute("tabindex", "0");
    expect(
      screen.getByText("Swipe or arrow-scroll horizontally to inspect all financial columns.")
    ).toBeInTheDocument();
  });

  it("toggles between light and dark theme with accessible state and storage persistence", async () => {
    const user = userEvent.setup();
    window.localStorage.removeItem("indenture.theme");
    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>
    );

    const toggleBtn = screen.getByRole("button", { name: "Switch to dark theme" });
    expect(toggleBtn).toHaveAttribute("aria-pressed", "false");
    expect(document.documentElement.dataset.theme).toBe("light");

    await user.click(toggleBtn);
    const lightBtn = screen.getByRole("button", { name: "Switch to light theme" });
    expect(lightBtn).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("indenture.theme")).toBe("dark");
  });

  it("defines focus-visible, skip-link, light/dark themes, and reduced-motion safeguards in globals.css", () => {
    const cssPath = path.resolve(import.meta.dirname, "../styles/globals.css");
    const css = fs.readFileSync(cssPath, "utf-8");
    expect(css).toContain(":focus-visible");
    expect(css).toContain(".skip-link");
    expect(css).toContain("color-scheme: light");
    expect(css).toContain("color-scheme: dark");
    expect(css).toContain('[data-theme="dark"]');
    expect(css).toContain("@media (prefers-reduced-motion: reduce)");
  });
});
