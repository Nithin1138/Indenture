"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, FileCheck2 } from "lucide-react";
import { fetchFixtureById, validateTermSheet } from "@/lib/api-client";
import type { ValidateTermSheetResponse } from "@/lib/api-types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DigestPill } from "@/components/ui/copy-button";
import { StatusBadge } from "@/components/ui/status-badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const BUNDLED_SAMPLE_TERMSHEET: Record<string, unknown> = {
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

export function LandingPreview() {
  const [sampleTermsheet, setSampleTermsheet] =
    React.useState<Record<string, unknown>>(BUNDLED_SAMPLE_TERMSHEET);
  const [validation, setValidation] = React.useState<ValidateTermSheetResponse | null>(null);
  const [checking, setChecking] = React.useState(false);
  const [backendError, setBackendError] = React.useState<string | null>(null);

  React.useEffect(() => {
    const controller = new AbortController();
    fetchFixtureById("bond_regular_usd_5y", controller.signal)
      .then((res) => setSampleTermsheet(res.payload))
      .catch(() => {
        /* Retain bundled schema fixture cleanly when static preview loads without API */
      });
    return () => controller.abort();
  }, []);

  async function handleValidateSample() {
    setChecking(true);
    setBackendError(null);
    try {
      const res = await validateTermSheet(sampleTermsheet);
      setValidation(res);
    } catch (err) {
      setBackendError(
        err instanceof Error ? err.message : "Backend API unavailable to validate sample."
      );
    } finally {
      setChecking(false);
    }
  }

  return (
    <Card className="shadow-xs">
      <CardHeader className="bg-[var(--bg-subtle)]">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Contract &amp; Convention Inspector</CardTitle>
            <StatusBadge value="SYNTHETIC_EXPERIMENT" label="SAMPLE FIXTURE" />
          </div>
          <CardDescription>
            FIXTURE-USD-5Y-REG (5.50% USD Bullet, 30_360_US_NASD, explicit 2026-03-10 settlement)
          </CardDescription>
        </div>
        <Button
          variant="secondary"
          size="sm"
          loading={checking}
          onClick={handleValidateSample}
        >
          <FileCheck2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Compile via API</span>
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        <Tabs defaultValue="terms">
          <TabsList>
            <TabsTrigger value="terms">Explicit Conventions</TabsTrigger>
            <TabsTrigger value="json">Boundary JSON</TabsTrigger>
          </TabsList>

          <TabsContent value="terms">
            <dl className="grid grid-cols-1 min-[440px]:grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
              <div className="min-w-0 rounded-[6px] border border-[var(--border-default)] p-2.5">
                <dt className="text-[var(--text-muted)]">Instrument</dt>
                <dd className="mt-1 font-semibold tabular-nums-mono text-[var(--text-primary)] break-words">
                  FIXED_RATE_BULLET
                </dd>
              </div>
              <div className="min-w-0 rounded-[6px] border border-[var(--border-default)] p-2.5">
                <dt className="text-[var(--text-muted)]">Face / Coupon</dt>
                <dd className="mt-1 font-semibold tabular-nums-mono text-[var(--text-primary)] break-words">
                  1000.00 USD · 0.0550
                </dd>
              </div>
              <div className="min-w-0 rounded-[6px] border border-[var(--border-default)] p-2.5">
                <dt className="text-[var(--text-muted)]">Accrual Day Count</dt>
                <dd className="mt-1 font-semibold tabular-nums-mono text-[var(--text-primary)] break-words">
                  30_360_US_NASD
                </dd>
              </div>
              <div className="min-w-0 rounded-[6px] border border-[var(--border-default)] p-2.5">
                <dt className="text-[var(--text-muted)]">Settlement Date</dt>
                <dd className="mt-1 font-semibold tabular-nums-mono text-[var(--text-primary)] break-words">
                  2026-03-10
                </dd>
              </div>
              <div className="min-w-0 rounded-[6px] border border-[var(--border-default)] p-2.5">
                <dt className="text-[var(--text-muted)]">Compounding</dt>
                <dd className="mt-1 font-semibold tabular-nums-mono text-[var(--text-primary)] break-words">
                  NOMINAL_PERIODIC (2/yr)
                </dd>
              </div>
              <div className="min-w-0 rounded-[6px] border border-[var(--border-default)] p-2.5">
                <dt className="text-[var(--text-muted)]">Tick / Rounding</dt>
                <dd className="mt-1 font-semibold tabular-nums-mono text-[var(--text-primary)] break-words">
                  0.0001 · HALF_EVEN
                </dd>
              </div>
            </dl>
          </TabsContent>

          <TabsContent value="json">
            <pre className="max-h-56 overflow-auto rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-subtle)] p-3 text-[11px] leading-4 tabular-nums-mono text-[var(--text-primary)]">
              {JSON.stringify(sampleTermsheet, null, 2)}
            </pre>
          </TabsContent>
        </Tabs>

        {validation && (
          <div className="rounded-[6px] border border-[var(--status-success-border)] bg-[var(--status-success-bg)] p-3 text-xs flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <StatusBadge value={validation.status} />
              <span className="font-medium text-[var(--status-success-ink)]">
                Compiled {validation.instrument_id} via FastAPI engine boundary
              </span>
            </div>
            {validation.convention_fingerprint && (
              <DigestPill digest={validation.convention_fingerprint} label="Fingerprint" />
            )}
          </div>
        )}

        {backendError && (
          <p className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] px-3 py-2 text-xs text-[var(--status-warning-ink)]">
            {backendError}
          </p>
        )}

        <div className="pt-1 flex items-center justify-between border-t border-[var(--border-default)] text-xs">
          <span className="text-[var(--text-muted)]">
            Zero hidden defaults · ASCII Decimal strings only
          </span>
          <Link
            href="/workspace"
            className="inline-flex items-center gap-1 font-semibold text-[var(--accent-primary-ink)] hover:underline"
          >
            <span>Open Workspace</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
