"use client";

import * as React from "react";
import { Play, Sparkles } from "lucide-react";
import {
  analyzeOrderbookDemandRaw,
  fetchFixtureById,
  IndentureApiError,
} from "@/lib/api-client";
import type {
  AuctionOrderAllocationDto,
  MappedInvestorOrderDto,
  OrderBookDemandResponse,
} from "@/lib/api-types";
import { formatDecimalForDisplay } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { OrderBookStepChart } from "@/components/ui/chart-frame";
import { DataTable, type TableColumn } from "@/components/ui/data-table";
import { TextInput } from "@/components/ui/input";
import { ErrorBanner, LoadingState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { TechnicalDisclosure } from "@/components/ui/tooltip";

const SAMPLE_BOND_DEFAULT = `{
  "schema_version": "1.0",
  "instrument_id": "FIXTURE-USD-5Y-REG",
  "instrument_type": "FIXED_RATE_BULLET",
  "currency": "USD",
  "face_value_per_unit": "1000.00",
  "coupon_rate": "0.0550",
  "coupon_frequency_per_year": 2,
  "issue_date": "2025-01-15",
  "accrual_start_date": "2025-01-15",
  "first_coupon_date": null,
  "last_coupon_date": null,
  "maturity_date": "2030-01-15",
  "schedule": {
    "generation_direction": "BACKWARD",
    "roll_convention": "DAY_15",
    "end_of_month": false,
    "stub_rule": "NONE",
    "business_day_convention": "UNADJUSTED",
    "calendar_id": "WEEKEND_ONLY",
    "calendar_version": "2026.1"
  },
  "accrual_day_count": "30_360_US_NASD",
  "settlement": {
    "trade_date": null,
    "settlement_date": "2026-03-10",
    "settlement_lag_business_days": null,
    "settlement_calendar_id": null
  },
  "yield_convention": {
    "method": "NOMINAL_PERIODIC",
    "compounding_frequency_per_year": 2,
    "time_basis": "30_360_US_NASD"
  },
  "quote": {
    "basis": "PER_100_FACE",
    "tick": "0.0001",
    "rounding_mode": "ROUND_HALF_EVEN"
  },
  "provenance": {
    "term_sheet_source": "indenture_sample_fixture",
    "source_reference": "fixtures/bonds/regular_usd_5y.json"
  }
}`;

const SAMPLE_ORDERBOOK_DEFAULT = `{
  "schema_version": "1.0",
  "instrument_id": "FIXTURE-USD-5Y-REG",
  "estimation_mode": "ORDERBOOK_IMPLIED",
  "data_provenance": "SYNTHETIC_EXPERIMENT",
  "price_basis": "DIRTY_PRICE",
  "quantity_unit": "FACE_AMOUNT",
  "orders": [
    {
      "order_id": "ORD-001",
      "instrument_id": "FIXTURE-USD-5Y-REG",
      "quantity": "2000",
      "quantity_unit": "FACE_AMOUNT",
      "limit_type": "MINIMUM_YIELD",
      "limit_value": "0.0490",
      "valid_from": "2026-03-10T09:00:00+00:00",
      "valid_until": "2026-03-10T12:00:00+00:00",
      "source_type": "SYNTHETIC_ORDERBOOK",
      "is_non_competitive": false
    },
    {
      "order_id": "ORD-002",
      "instrument_id": "FIXTURE-USD-5Y-REG",
      "quantity": "3000",
      "quantity_unit": "FACE_AMOUNT",
      "limit_type": "MINIMUM_YIELD",
      "limit_value": "0.0525",
      "valid_from": "2026-03-10T09:00:00+00:00",
      "valid_until": "2026-03-10T12:00:00+00:00",
      "source_type": "SYNTHETIC_ORDERBOOK",
      "is_non_competitive": false
    },
    {
      "order_id": "ORD-003",
      "instrument_id": "FIXTURE-USD-5Y-REG",
      "quantity": "4000",
      "quantity_unit": "FACE_AMOUNT",
      "limit_type": "MINIMUM_YIELD",
      "limit_value": "0.0550",
      "valid_from": "2026-03-10T09:00:00+00:00",
      "valid_until": "2026-03-10T12:00:00+00:00",
      "source_type": "SYNTHETIC_ORDERBOOK",
      "is_non_competitive": false
    },
    {
      "order_id": "ORD-NC-001",
      "instrument_id": "FIXTURE-USD-5Y-REG",
      "quantity": "1000",
      "quantity_unit": "FACE_AMOUNT",
      "limit_type": null,
      "limit_value": null,
      "valid_from": "2026-03-10T09:00:00+00:00",
      "valid_until": "2026-03-10T12:00:00+00:00",
      "source_type": "SYNTHETIC_ORDERBOOK",
      "is_non_competitive": true
    }
  ],
  "auction": {
    "supply_quantity": "6000",
    "auction_method": "UNIFORM_PRICE",
    "lot_size": "1000",
    "tie_breaking": "PRO_RATA",
    "non_competitive_allocation": "CAPPED_PRO_RATA",
    "non_competitive_cap": "1000",
    "cut_off_price_floor": null
  }
}`;

export function OrderBookDemandPanel() {
  const [termsheetJson, setTermsheetJson] = React.useState(SAMPLE_BOND_DEFAULT);
  const [orderbookJson, setOrderbookJson] = React.useState(SAMPLE_ORDERBOOK_DEFAULT);
  const [asOf, setAsOf] = React.useState("2026-03-10T10:30:00+00:00");
  const [loadingSample, setLoadingSample] = React.useState(false);
  const [running, setRunning] = React.useState(false);
  const [error, setError] = React.useState<IndentureApiError | null>(null);
  const [result, setResult] = React.useState<OrderBookDemandResponse | null>(null);

  const sampleReqSeqRef = React.useRef(0);
  const runReqSeqRef = React.useRef(0);
  const sampleAbortRef = React.useRef<AbortController | null>(null);
  const runAbortRef = React.useRef<AbortController | null>(null);

  const invalidateSampleRequests = React.useCallback(() => {
    sampleReqSeqRef.current += 1;
    sampleAbortRef.current?.abort();
    sampleAbortRef.current = null;
    setLoadingSample(false);
  }, []);

  const invalidateRunRequests = React.useCallback(() => {
    runReqSeqRef.current += 1;
    runAbortRef.current?.abort();
    runAbortRef.current = null;
    setRunning(false);
  }, []);

  React.useEffect(() => {
    return () => {
      sampleAbortRef.current?.abort();
      runAbortRef.current?.abort();
    };
  }, []);

  const parsedInstrumentId = React.useMemo(() => {
    try {
      const obj = JSON.parse(termsheetJson) as Record<string, unknown>;
      return typeof obj?.instrument_id === "string" && obj.instrument_id.trim()
        ? obj.instrument_id.trim()
        : null;
    } catch {
      return null;
    }
  }, [termsheetJson]);

  async function handleLoadSample() {
    invalidateSampleRequests();
    invalidateRunRequests();
    const reqId = ++sampleReqSeqRef.current;
    const controller = new AbortController();
    sampleAbortRef.current = controller;

    setLoadingSample(true);
    setError(null);
    setResult(null);
    try {
      const [bondFix, bookFix] = await Promise.all([
        fetchFixtureById("bond_regular_usd_5y", controller.signal),
        fetchFixtureById("demand_orderbook_sample", controller.signal),
      ]);
      if (reqId !== sampleReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setTermsheetJson(JSON.stringify(bondFix.payload, null, 2));
      setOrderbookJson(JSON.stringify(bookFix.payload, null, 2));
      setAsOf("2026-03-10T10:30:00+00:00");
    } catch (err) {
      if (reqId !== sampleReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) setError(err);
    } finally {
      if (reqId === sampleReqSeqRef.current) {
        setLoadingSample(false);
      }
    }
  }

  async function handleRunOrderbook() {
    invalidateRunRequests();
    const reqId = ++runReqSeqRef.current;
    const controller = new AbortController();
    runAbortRef.current = controller;

    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const termsheet = JSON.parse(termsheetJson);
      const orderbook = JSON.parse(orderbookJson);
      if (!termsheet || typeof termsheet !== "object" || Array.isArray(termsheet)) {
        throw new Error("TermSheetInput must be a JSON object.");
      }
      if (!orderbook || typeof orderbook !== "object" || Array.isArray(orderbook)) {
        throw new Error("OrderBookDemandInput must be a JSON object.");
      }
      const rawBody = `{"termsheet":${termsheetJson.trim()},"orderbook":${orderbookJson.trim()},"as_of":${
        asOf.trim() ? JSON.stringify(asOf.trim()) : "null"
      }}`;
      const res = await analyzeOrderbookDemandRaw(rawBody, controller.signal);
      if (reqId !== runReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setResult(res);
    } catch (err) {
      if (reqId !== runReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) {
        setError(err);
      } else {
        setError(
          new IndentureApiError("Invalid JSON syntax.", 400, "INPUT_ERROR", [
            {
              code: "INPUT_FILE_ERROR",
              field_path: "orderbook",
              message: err instanceof Error ? err.message : "Could not parse order-book JSON.",
              remediation: "Provide valid UTF-8 JSON for TermSheetInput and OrderBookDemandInput.",
            },
          ])
        );
      }
    } finally {
      if (reqId === runReqSeqRef.current) {
        setRunning(false);
      }
    }
  }

  const orderColumns: TableColumn<MappedInvestorOrderDto>[] = [
    { key: "id", header: "Order ID", render: (r) => <span className="font-mono font-medium">{r.order_id}</span> },
    {
      key: "type",
      header: "Bid Type",
      render: (r) =>
        r.is_non_competitive ? (
          <StatusBadge value="NON-COMPETITIVE" tone="neutral" />
        ) : (
          <span className="font-mono text-xs">{r.limit_type}</span>
        ),
    },
    {
      key: "limit",
      header: "Submitted Limit",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.limit_value, { maxFractionDigits: 6 }),
    },
    {
      key: "resPrice",
      header: "Kernel Reservation Price",
      unit: "per 100",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.reservation_price_per_100, { maxFractionDigits: 6 }),
    },
    {
      key: "qty",
      header: "Quantity",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.quantity, { maxFractionDigits: 2 }),
    },
    {
      key: "active",
      header: "Window Status",
      render: (r) => <StatusBadge value={r.is_active ? "ACCEPT" : "WARN"} label={r.is_active ? "ACTIVE" : "EXPIRED"} />,
    },
  ];

  const allocColumns: TableColumn<AuctionOrderAllocationDto>[] = [
    { key: "order_id", header: "Order ID", render: (r) => <span className="font-mono font-medium">{r.order_id}</span> },
    {
      key: "submitted",
      header: "Submitted",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.submitted_quantity, { maxFractionDigits: 2 }),
    },
    {
      key: "allocated",
      header: "Allocated",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.allocated_quantity, { maxFractionDigits: 2 }),
    },
    {
      key: "unfilled",
      header: "Unfilled",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.unfilled_quantity, { maxFractionDigits: 2 }),
    },
    {
      key: "pay",
      header: "Pay Price",
      unit: "per 100",
      align: "right",
      render: (r) => formatDecimalForDisplay(r.pay_price_per_100, { maxFractionDigits: 6 }),
    },
    {
      key: "fill",
      header: "Fill Status",
      render: (r) => (
        <StatusBadge
          value={r.fill_status === "FILLED" ? "ACCEPT" : r.fill_status === "PARTIAL" ? "WARN" : "REJECT"}
          label={r.fill_status}
        />
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Mode B · Order-Book-Implied Curve &amp; Auction Clearing</CardTitle>
              <StatusBadge
                value={result ? result.data_provenance : "NOT_RUN"}
                label={result?.data_provenance ?? "EXPLICIT PROVENANCE REQUIRED"}
                tone={result ? undefined : "neutral"}
              />
            </div>
            <CardDescription>
              Converts limit yields via Indenture&apos;s exact nonlinear bond-pricing kernel (no
              linear duration proxy) and emits a discrete stepwise Q(P) schedule.
            </CardDescription>
          </div>
          <Button variant="secondary" size="sm" loading={loadingSample} onClick={handleLoadSample}>
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Load Bond &amp; Order-Book Sample
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="orderbook-manifest-json"
                className="block text-xs font-medium text-[var(--text-primary)] mb-1.5"
              >
                OrderBookDemandInput JSON Manifest
              </label>
              <textarea
                id="orderbook-manifest-json"
                rows={12}
                spellCheck={false}
                value={orderbookJson}
                onChange={(e) => {
                  invalidateSampleRequests();
                  invalidateRunRequests();
                  setOrderbookJson(e.target.value);
                  setResult(null);
                  setError(null);
                }}
                className="w-full rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] p-3 text-xs leading-5 tabular-nums-mono text-[var(--text-primary)]"
              />
            </div>

            <div className="space-y-4">
              <TechnicalDisclosure
                title={`Bound Bond TermSheet JSON (${parsedInstrumentId ?? "Unparsed"})`}
              >
                <textarea
                  aria-label="Bound Bond TermSheet JSON"
                  rows={10}
                  spellCheck={false}
                  value={termsheetJson}
                  onChange={(e) => {
                    invalidateSampleRequests();
                    invalidateRunRequests();
                    setTermsheetJson(e.target.value);
                    setResult(null);
                    setError(null);
                  }}
                  className="w-full rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] p-3 text-xs leading-5 tabular-nums-mono text-[var(--text-primary)]"
                />
              </TechnicalDisclosure>
              <TextInput
                id="orderbook-as-of"
                label="Active Order Window Filter (Optional ISO UTC)"
                placeholder="2026-03-10T10:30:00+00:00"
                helperText="Orders outside [valid_from, valid_until] at as_of are filtered cleanly."
                value={asOf}
                onChange={(e) => {
                  invalidateRunRequests();
                  setAsOf(e.target.value);
                  setResult(null);
                  setError(null);
                }}
                monospace
              />
              <div className="flex justify-end">
                <Button loading={running} onClick={handleRunOrderbook}>
                  <Play className="h-4 w-4" aria-hidden="true" />
                  Build Demand Curve &amp; Clear Auction
                </Button>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {running && <LoadingState label="Converting order yields through nonlinear pricing kernel..." />}

      {error && !running && (
        <ErrorBanner
          title="Order-Book Demand Rejected"
          errorCategory={error.errorCategory}
          errors={error.details}
        />
      )}

      {result && !running && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle>Stepwise Demand Curve ({result.instrument_id})</CardTitle>
                  <StatusBadge value={result.data_provenance} />
                  <StatusBadge value="DISCRETE STEP FUNCTION" tone="neutral" />
                </div>
                <CardDescription>
                  {result.provenance_label} · point_derivative_exists:{" "}
                  {String(result.point_derivative_exists)} · Steps: {result.steps_count} ·
                  Non-competitive total: {result.non_competitive_total_quantity}{" "}
                  {result.quantity_unit}
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-5">
              {result.data_provenance === "SYNTHETIC_EXPERIMENT" && (
                <div className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] px-3.5 py-2.5 text-xs text-[var(--status-warning-ink)]">
                  <strong>Synthetic Order Book:</strong> Generated under explicit synthetic
                  assumptions. Do not treat as live investor demand.
                </div>
              )}

              <OrderBookStepChart
                steps={result.steps.map((s) => ({
                  priceThreshold: s.price_threshold_per_100,
                  cumulativeQuantity: s.cumulative_quantity,
                  marginalQuantity: s.marginal_quantity_at_threshold,
                }))}
                priceLabel={`Reservation Price (${result.price_basis}, per 100)`}
                quantityLabel={`Cumulative Quantity (${result.quantity_unit})`}
                clearingPrice={result.auction?.clearing_price_per_100}
                caption={`${result.provenance_label} stepwise order-book demand schedule computed via nonlinear pricing kernel.`}
              />

              <DataTable
                caption="Mapped investor orders with nonlinear pricing-kernel reservation prices"
                columns={orderColumns}
                rows={result.mapped_orders}
                rowKey={(r) => r.order_id}
              />
            </CardContent>
          </Card>

          {result.auction && (
            <Card>
              <CardHeader>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <CardTitle>
                      Auction Clearing ({result.auction.auction_method} ·{" "}
                      {result.auction.tie_breaking})
                    </CardTitle>
                    <StatusBadge
                      value={result.auction.is_undersubscribed ? "WARN" : "SUCCEEDED"}
                      label={
                        result.auction.is_undersubscribed ? "UNDERSUBSCRIBED" : "CLEARED"
                      }
                    />
                  </div>
                  <CardDescription>
                    Supply: {result.auction.supply_quantity} · Lot size: {result.auction.lot_size}{" "}
                    · Non-comp mode: {result.auction.non_competitive_allocation}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-xs text-[var(--text-muted)]">Clearing Price (per 100)</dt>
                    <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                      {formatDecimalForDisplay(result.auction.clearing_price_per_100, {
                        maxFractionDigits: 6,
                      })}
                    </dd>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-xs text-[var(--text-muted)]">Wtd Avg Price</dt>
                    <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                      {formatDecimalForDisplay(
                        result.auction.weighted_avg_competitive_price_per_100,
                        { maxFractionDigits: 6 }
                      )}
                    </dd>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-xs text-[var(--text-muted)]">Total Allocated</dt>
                    <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                      {formatDecimalForDisplay(result.auction.total_allocated)}
                    </dd>
                  </div>
                  <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                    <dt className="text-xs text-[var(--text-muted)]">Non-Comp Allocated</dt>
                    <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                      {formatDecimalForDisplay(result.auction.non_competitive_allocated)}
                    </dd>
                  </div>
                </dl>

                {result.auction.warnings.length > 0 && (
                  <div className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] p-3 text-xs text-[var(--status-warning-ink)]">
                    <ul className="list-disc pl-4 space-y-1">
                      {result.auction.warnings.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <DataTable
                  caption="Per-order auction clearing allocations"
                  columns={allocColumns}
                  rows={result.auction.allocations}
                  rowKey={(r) => r.order_id}
                />
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
