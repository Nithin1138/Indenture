"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Download, ShieldCheck } from "lucide-react";
import type { CashFlowTraceDto, PriceValuationResponse } from "@/lib/api-types";
import { downloadTextFile, escapeCsvCell, formatDecimalForDisplay } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DigestPill } from "@/components/ui/copy-button";
import { DataTable, type TableColumn } from "@/components/ui/data-table";
import { StatusBadge } from "@/components/ui/status-badge";
import { TechnicalDisclosure } from "@/components/ui/tooltip";

function DecimalValue({
  raw,
  maxFractionDigits = 6,
  className = "tabular-nums-mono",
}: {
  raw: string;
  maxFractionDigits?: number;
  className?: string;
}) {
  return (
    <span className={className} data-raw-decimal={raw} title={raw}>
      {formatDecimalForDisplay(raw, { maxFractionDigits })}
    </span>
  );
}

function MetricTile({
  label,
  value,
  unit,
  rawDecimal,
}: {
  label: string;
  value: string;
  unit?: string;
  rawDecimal?: string;
}) {
  return (
    <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs text-[var(--text-secondary)] font-medium">{label}</span>
        {unit && <span className="text-[11px] font-mono text-[var(--text-muted)]">{unit}</span>}
      </div>
      <p
        className="mt-1.5 text-lg font-semibold tabular-nums-mono text-[var(--text-primary)] truncate"
        data-raw-decimal={rawDecimal}
        title={rawDecimal}
      >
        {value}
      </p>
    </div>
  );
}

export function ValuationResults({ result }: { result: PriceValuationResponse }) {
  const router = useRouter();
  const { valuation, risk_metrics, arsc_certificate, contract_interpretation, trust_gate, receipt } =
    result;
  const exp = valuation.price_explanation;
  const rawConsistencyStatus = (
    receipt.calculation_payload?.verification_result as { status?: unknown } | undefined
  )?.status;
  const consistencyStatus =
    typeof rawConsistencyStatus === "string" && rawConsistencyStatus.trim().length > 0
      ? rawConsistencyStatus.trim().toUpperCase()
      : "NOT_AVAILABLE";

  const cashFlowColumns: TableColumn<CashFlowTraceDto>[] = [
    {
      key: "period",
      header: "#",
      align: "right",
      sortable: true,
      sortValue: (r) => r.period_index,
      render: (r) => <span className="tabular-nums-mono">{r.period_index}</span>,
    },
    {
      key: "flow_type",
      header: "Type",
      render: (r) => <span className="font-mono text-xs">{r.flow_type}</span>,
    },
    {
      key: "accrual_start",
      header: "Accrual Start",
      render: (r) => <span className="tabular-nums-mono">{r.accrual_start}</span>,
    },
    {
      key: "accrual_end",
      header: "Accrual End",
      render: (r) => <span className="tabular-nums-mono">{r.accrual_end}</span>,
    },
    {
      key: "payment_date",
      header: "Pay Date",
      sortable: true,
      sortValue: (r) => r.payment_date,
      render: (r) => <span className="tabular-nums-mono">{r.payment_date}</span>,
    },
    {
      key: "fraction",
      header: "Accrual Frac",
      align: "right",
      render: (r) => <DecimalValue raw={r.accrual_fraction} maxFractionDigits={6} />,
    },
    {
      key: "coupon",
      header: "Coupon",
      unit: `${valuation.currency}/unit`,
      align: "right",
      render: (r) => <DecimalValue raw={r.coupon_amount} maxFractionDigits={4} />,
    },
    {
      key: "principal",
      header: "Principal",
      unit: `${valuation.currency}/unit`,
      align: "right",
      render: (r) => <DecimalValue raw={r.principal_amount} maxFractionDigits={4} />,
    },
    {
      key: "total",
      header: "Total CF",
      unit: `${valuation.currency}/unit`,
      align: "right",
      render: (r) => <DecimalValue raw={r.total_amount} maxFractionDigits={4} />,
    },
    {
      key: "df",
      header: "Discount Factor",
      align: "right",
      render: (r) => <DecimalValue raw={r.discount_factor} maxFractionDigits={8} />,
    },
    {
      key: "pv",
      header: "PV",
      unit: "per 100",
      align: "right",
      render: (r) => <DecimalValue raw={r.pv_per_100} maxFractionDigits={6} />,
    },
  ];

  function handleSendToReplay() {
    try {
      window.sessionStorage.setItem(
        "indenture.pendingReplayReceipt",
        result.receipt_canonical_json
      );
    } catch {
      /* sessionStorage unavailable */
    }
    router.push("/workspace/verify");
  }

  function handleDownloadCashFlowsCsv() {
    const header = [
      "period_index",
      "flow_type",
      "accrual_start",
      "accrual_end",
      "payment_date",
      "accrual_fraction",
      "coupon_amount",
      "principal_amount",
      "total_amount",
      "discount_factor",
      "pv_per_100",
    ]
      .map((cell) => escapeCsvCell(cell))
      .join(",");
    const rows = valuation.cash_flow_traces.map((cf) =>
      [
        cf.period_index,
        cf.flow_type,
        cf.accrual_start,
        cf.accrual_end,
        cf.payment_date,
        cf.accrual_fraction,
        cf.coupon_amount,
        cf.principal_amount,
        cf.total_amount,
        cf.discount_factor,
        cf.pv_per_100,
      ]
        .map((cell) => escapeCsvCell(cell))
        .join(",")
    );
    downloadTextFile(
      `${result.instrument_id}_cash_flows.csv`,
      [header, ...rows].join("\n"),
      "text/csv"
    );
  }

  return (
    <div className="space-y-6" aria-live="polite">
      {/* A. Valuation Summary */}
      <Card>
        <CardHeader>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Step 5A · Valuation Summary ({result.instrument_id})</CardTitle>
              <StatusBadge value={result.status} />
              <StatusBadge value={trust_gate.trust_status} label={`TRUST: ${trust_gate.trust_status}`} />
            </div>
            <CardDescription>
              Engine Decimal Policy precision: {valuation.decimal_policy_precision} digits · Display
              shows 6 fractional digits; exact strings retained in attributes and receipt JSON.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <MetricTile
              label="Dirty Price (per 100)"
              unit={valuation.currency}
              value={formatDecimalForDisplay(valuation.dirty_price_per_100, { maxFractionDigits: 6 })}
              rawDecimal={valuation.dirty_price_per_100}
            />
            <MetricTile
              label="Clean Price (per 100)"
              unit={valuation.currency}
              value={formatDecimalForDisplay(valuation.clean_price_per_100, { maxFractionDigits: 6 })}
              rawDecimal={valuation.clean_price_per_100}
            />
            <MetricTile
              label="Accrued Interest (per 100)"
              unit={valuation.currency}
              value={formatDecimalForDisplay(valuation.accrued_interest_per_100, { maxFractionDigits: 6 })}
              rawDecimal={valuation.accrued_interest_per_100}
            />
            <MetricTile
              label="Yield (Nominal Annual)"
              unit="decimal"
              value={formatDecimalForDisplay(valuation.yield_annual, { maxFractionDigits: 6 })}
              rawDecimal={valuation.yield_annual}
            />
            <MetricTile label="Settlement Date" unit="ISO" value={valuation.settlement_date} />
          </div>

          {result.warnings && result.warnings.length > 0 && (
            <div className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] p-3 text-xs text-[var(--status-warning-ink)] space-y-1">
              <p className="font-semibold">Engine Precision &amp; Validation Advisories</p>
              {result.warnings.map((w, i) => (
                <p key={i}>{w}</p>
              ))}
            </div>
          )}

          {valuation.solve_result && (
            <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-subtle)] p-3 text-xs flex flex-wrap gap-x-6 gap-y-1.5">
              <span>
                <strong>Yield Solver:</strong> {valuation.solve_result.status} (
                {valuation.solve_result.iterations} iterations)
              </span>
              <span className="tabular-nums-mono">
                <strong>Target ({valuation.solve_result.target_price_basis}):</strong>{" "}
                <DecimalValue raw={valuation.solve_result.target_price} maxFractionDigits={6} />
              </span>
              <span className="tabular-nums-mono">
                <strong>Price Residual:</strong>{" "}
                <DecimalValue
                  raw={valuation.solve_result.final_price_residual}
                  maxFractionDigits={12}
                />
              </span>
            </div>
          )}

          {/* Trust Gate Decision Trace */}
          <TechnicalDisclosure title={`Market-Data Trust Gate Decisions (${trust_gate.snapshot_id})`}>
            <div className="space-y-2 text-xs">
              {trust_gate.decisions.map((d) => (
                <div
                  key={`${d.snapshot_id}-${d.observation_index}`}
                  className="rounded-[6px] border border-[var(--border-default)] p-2.5 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-2">
                    <StatusBadge value={d.outcome} />
                    <span className="font-mono">
                      {d.data_type} = {d.value} ({d.unit})
                    </span>
                  </div>
                  <span className="text-[var(--text-secondary)]">
                    [{d.reason_codes.join(", ")}] {d.explanation}
                  </span>
                </div>
              ))}
            </div>
          </TechnicalDisclosure>
        </CardContent>
      </Card>

      {/* B & E: Risk Analytics + Price Explanation */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Step 5B · Risk Analytics</CardTitle>
              <CardDescription>
                Analytical sensitivities verified against sequential central finite differences
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {risk_metrics ? (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <MetricTile
                    label="Macaulay Duration"
                    unit="years"
                    value={formatDecimalForDisplay(risk_metrics.macaulay_duration_years, {
                      maxFractionDigits: 6,
                    })}
                    rawDecimal={risk_metrics.macaulay_duration_years}
                  />
                  <MetricTile
                    label="Modified Duration"
                    unit="years"
                    value={formatDecimalForDisplay(risk_metrics.modified_duration_years, {
                      maxFractionDigits: 6,
                    })}
                    rawDecimal={risk_metrics.modified_duration_years}
                  />
                  <MetricTile
                    label="Convexity"
                    unit="yr^2"
                    value={formatDecimalForDisplay(risk_metrics.convexity, {
                      maxFractionDigits: 6,
                    })}
                    rawDecimal={risk_metrics.convexity}
                  />
                  <MetricTile
                    label="DV01 (per 100 face)"
                    unit={`${valuation.currency}/1bp`}
                    value={formatDecimalForDisplay(risk_metrics.dv01_per_100, {
                      maxFractionDigits: 6,
                    })}
                    rawDecimal={risk_metrics.dv01_per_100}
                  />
                </div>
                <div className="text-xs text-[var(--text-secondary)] space-y-1 pt-1">
                  <p>
                    <strong>Sign &amp; Bump Convention:</strong> {risk_metrics.dv01_sign_convention}{" "}
                    ({risk_metrics.bump_method}, bump={risk_metrics.bump_size}, basis=
                    {risk_metrics.dv01_price_basis})
                  </p>
                  <p className="tabular-nums-mono">
                    Contractual DV01 (per unit):{" "}
                    <DecimalValue raw={risk_metrics.dv01_contractual} maxFractionDigits={6} />{" "}
                    {valuation.currency} · FD Mod Dur:{" "}
                    <DecimalValue
                      raw={risk_metrics.fd_modified_duration_years}
                      maxFractionDigits={6}
                    />
                  </p>
                </div>
              </>
            ) : (
              <p className="text-xs text-[var(--text-secondary)]">
                Risk analytics were disabled for this valuation run. Enable &ldquo;Include Risk
                Analytics&rdquo; in Step 4 to inspect duration, convexity, and DV01.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Step 5E · Price &amp; Accrual Reconciliation</CardTitle>
              <CardDescription>
                Dirty = Clean + Accrued Interest ({valuation.quote_rounding_mode}, tick=
                {valuation.quote_tick})
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <dl className="divide-y divide-[var(--border-default)] rounded-[6px] border border-[var(--border-default)]">
              <div className="flex items-center justify-between px-3.5 py-2.5">
                <dt className="text-[var(--text-secondary)]">Accrual Window</dt>
                <dd className="tabular-nums-mono">
                  {exp.accrual_start_date} -&gt; {exp.settlement_date} (period end{" "}
                  {exp.accrual_end_date})
                </dd>
              </div>
              <div className="flex items-center justify-between px-3.5 py-2.5">
                <dt className="text-[var(--text-secondary)]">Accrual Day-Count Fraction</dt>
                <dd className="tabular-nums-mono">
                  {exp.accrual_fraction_numerator}/{exp.accrual_fraction_denominator} (
                  <DecimalValue raw={exp.accrual_fraction} maxFractionDigits={6} />)
                </dd>
              </div>
              <div className="flex items-center justify-between px-3.5 py-2.5">
                <dt className="text-[var(--text-secondary)]">Rounded Dirty / Clean (per 100)</dt>
                <dd className="tabular-nums-mono font-semibold">
                  <DecimalValue
                    raw={valuation.rounded_dirty_price_per_100}
                    maxFractionDigits={6}
                    className="tabular-nums-mono font-semibold"
                  />{" "}
                  /{" "}
                  <DecimalValue
                    raw={valuation.rounded_clean_price_per_100}
                    maxFractionDigits={6}
                    className="tabular-nums-mono font-semibold"
                  />
                </dd>
              </div>
              <div className="flex items-center justify-between px-3.5 py-2.5">
                <dt className="text-[var(--text-secondary)]">Contractual Dirty Consideration</dt>
                <dd className="tabular-nums-mono font-semibold">
                  <DecimalValue
                    raw={valuation.dirty_consideration}
                    maxFractionDigits={6}
                    className="tabular-nums-mono font-semibold"
                  />{" "}
                  {valuation.currency}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      </div>

      {/* C. Contract Interpretation */}
      <Card>
        <CardHeader>
          <CardTitle>Step 5C · Explicit Contract Interpretation</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <dt className="text-[var(--text-muted)]">Day Count</dt>
              <dd className="mt-0.5 font-mono font-semibold">
                {contract_interpretation.accrual_day_count}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-muted)]">Frequency / Direction</dt>
              <dd className="mt-0.5 font-mono font-semibold">
                {contract_interpretation.coupon_frequency_per_year ?? "0 (ZCB)"} ·{" "}
                {contract_interpretation.generation_direction}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-muted)]">Stub / Roll</dt>
              <dd className="mt-0.5 font-mono font-semibold">
                {contract_interpretation.stub_rule} · {contract_interpretation.roll_convention}
              </dd>
            </div>
            <div>
              <dt className="text-[var(--text-muted)]">Calendar &amp; BDC</dt>
              <dd className="mt-0.5 font-mono font-semibold">
                {contract_interpretation.calendar_id} ({contract_interpretation.business_day_convention})
              </dd>
            </div>
            {contract_interpretation.discount_date_basis && (
              <div>
                <dt className="text-[var(--text-muted)]">Discount Date Basis</dt>
                <dd className="mt-0.5 font-mono font-semibold">
                  {contract_interpretation.discount_date_basis}
                </dd>
              </div>
            )}
          </dl>
        </CardContent>
      </Card>

      {/* D. Cash-Flow Explorer */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-primary)]">
              Step 5D · Cash-Flow Explorer ({valuation.cash_flow_traces.length} scheduled events)
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Exact Python ledger coupon/principal breakdown and periodic discounting factors.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={handleDownloadCashFlowsCsv}>
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Export Cash Flows CSV
          </Button>
        </div>
        <DataTable
          caption="Cash-flow schedule and present-value trace"
          columns={cashFlowColumns}
          rows={valuation.cash_flow_traces}
          rowKey={(row) => String(row.event_index)}
        />
      </div>

      {/* F & G: ARSC Stability + Evidence Receipt */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <div>
              <div className="flex items-center gap-2">
                <CardTitle>Step 5F · ARSC Numerical Stability</CardTitle>
                {arsc_certificate && <StatusBadge value={arsc_certificate.status} />}
              </div>
              <CardDescription>
                Outward-rounded interval enclosure across escalating Decimal precision
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="text-xs space-y-3">
            {arsc_certificate ? (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="rounded-[6px] border border-[var(--border-default)] p-2.5">
                    <span className="text-[var(--text-muted)]">Resolved Precision / Ladder</span>
                    <p className="mt-1 font-mono font-semibold">
                      {arsc_certificate.resolved_precision ?? "Unresolved"} digits · [
                      {arsc_certificate.precision_ladder.join(", ")}]
                    </p>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] p-2.5">
                    <span className="text-[var(--text-muted)]">Tick &amp; Rounding Rule</span>
                    <p className="mt-1 font-mono font-semibold">
                      {arsc_certificate.quote_tick} · {arsc_certificate.quote_rounding_mode}
                    </p>
                  </div>
                </div>
                {arsc_certificate.dirty_interval && (
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-2.5 font-mono text-[11px] space-y-1">
                    <p>
                      Dirty Interval: [
                      <DecimalValue raw={arsc_certificate.dirty_interval.lower} maxFractionDigits={8} />,{" "}
                      <DecimalValue raw={arsc_certificate.dirty_interval.upper} maxFractionDigits={8} />]
                    </p>
                    {arsc_certificate.clean_interval && (
                      <p>
                        Clean Interval: [
                        <DecimalValue raw={arsc_certificate.clean_interval.lower} maxFractionDigits={8} />,{" "}
                        <DecimalValue raw={arsc_certificate.clean_interval.upper} maxFractionDigits={8} />]
                      </p>
                    )}
                  </div>
                )}
                <p className="rounded-[6px] border border-[var(--status-neutral-border)] bg-[var(--status-neutral-bg)] p-2.5 text-[var(--status-neutral-ink)] leading-4">
                  <strong>Scope Disclosure:</strong> {arsc_certificate.scope_disclaimer} ARSC checks
                  rounding-to-tick stability; it does not prove financial model or term-sheet correctness.
                </p>
              </>
            ) : (
              <p className="text-[var(--text-secondary)]">
                ARSC was not run for this valuation (either disabled or quote type is inverse
                CLEAN_PRICE/DIRTY_PRICE/DISCOUNT_FACTOR).
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>Step 5G · Canonical Evidence Receipt</CardTitle>
                <StatusBadge
                  value={consistencyStatus}
                  label={`ENGINE CONSISTENCY: ${consistencyStatus}`}
                  tone={consistencyStatus === "NOT_AVAILABLE" ? "neutral" : undefined}
                />
              </div>
              <CardDescription>
                Receipt Schema v{receipt.receipt_schema_version} · Engine v{receipt.engine_version}
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <p className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-2.5 py-2 text-[var(--text-secondary)] leading-4">
              Creation-time engine invariant check (<code>INV-02</code>, <code>INV-03</code>,{" "}
              <code>INV-04</code>, <code>INV-07</code>, <code>INV-09</code>, <code>INV-12</code>).
              Not equivalent to SHA-256 digest checking or full deterministic receipt replay.
            </p>
            <div className="flex flex-wrap gap-2">
              <DigestPill digest={receipt.calculation_hash} label="Calculation Hash" />
              <DigestPill digest={result.convention_fingerprint} label="Contract Fingerprint" />
            </div>
            <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-2.5 font-mono text-[11px]">
              Snapshot ID: {trust_gate.snapshot_id} · Algorithm Versions:{" "}
              {Object.entries(receipt.algorithm_versions)
                .map(([k, v]) => `${k}=${v}`)
                .join(" ")}
            </div>
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  downloadTextFile(
                    `${result.instrument_id}_receipt.json`,
                    result.receipt_canonical_json
                  )
                }
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Download Receipt JSON
              </Button>
              <Button variant="primary" size="sm" onClick={handleSendToReplay}>
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Verify &amp; Replay Receipt
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
