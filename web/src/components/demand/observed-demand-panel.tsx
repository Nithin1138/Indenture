"use client";

import * as React from "react";
import { Play, Sparkles } from "lucide-react";
import {
  estimateObservedDemandRaw,
  fetchFixtureById,
  IndentureApiError,
} from "@/lib/api-client";
import type { ObservedDemandResponse } from "@/lib/api-types";
import { formatDecimalForDisplay } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ObservedDemandChart } from "@/components/ui/chart-frame";
import { CheckboxField } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { ErrorBanner, LoadingState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";

const SAMPLE_OBSERVED_DEFAULT = `{
  "schema_version": "1.0",
  "instrument_id": "FIXTURE-USD-5Y-REG",
  "estimation_mode": "OBSERVED_PRICE_QUANTITY",
  "data_provenance": "SYNTHETIC_EXPERIMENT",
  "price_basis": "DIRTY_PRICE",
  "quantity_unit": "LOTS",
  "observations": [
    {
      "observation_id": "OBS-1",
      "observed_at": "2026-03-10T10:00:00+00:00",
      "price": "95.0000",
      "quantity": "11367",
      "observation_type": "INDICATION"
    },
    {
      "observation_id": "OBS-2",
      "observed_at": "2026-03-10T10:05:00+00:00",
      "price": "98.0000",
      "quantity": "10513",
      "observation_type": "INDICATION"
    },
    {
      "observation_id": "OBS-3",
      "observed_at": "2026-03-10T10:10:00+00:00",
      "price": "100.0000",
      "quantity": "10000",
      "observation_type": "INDICATION"
    },
    {
      "observation_id": "OBS-4",
      "observed_at": "2026-03-10T10:15:00+00:00",
      "price": "103.0000",
      "quantity": "9289",
      "observation_type": "INDICATION"
    },
    {
      "observation_id": "OBS-5",
      "observed_at": "2026-03-10T10:20:00+00:00",
      "price": "106.0000",
      "quantity": "8648",
      "observation_type": "INDICATION"
    }
  ]
}`;

export function ObservedDemandPanel() {
  const [manifestJson, setManifestJson] = React.useState(SAMPLE_OBSERVED_DEFAULT);
  const [aggregationMode, setAggregationMode] = React.useState("NONE");
  const [excludeNonPositive, setExcludeNonPositive] = React.useState(false);
  const [allowMixedTypes, setAllowMixedTypes] = React.useState(false);
  const [loadingSample, setLoadingSample] = React.useState(false);
  const [running, setRunning] = React.useState(false);
  const [error, setError] = React.useState<IndentureApiError | null>(null);
  const [result, setResult] = React.useState<ObservedDemandResponse | null>(null);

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
      const fix = await fetchFixtureById("demand_observed_sample", controller.signal);
      if (reqId !== sampleReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setManifestJson(JSON.stringify(fix.payload, null, 2));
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

  async function handleRunEstimation() {
    invalidateRunRequests();
    const reqId = ++runReqSeqRef.current;
    const controller = new AbortController();
    runAbortRef.current = controller;

    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const parsed = JSON.parse(manifestJson);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("ObservedDemandInput manifest must be a JSON object.");
      }
      const rawBody = `{"demand":${manifestJson.trim()},"aggregation_mode":${JSON.stringify(
        aggregationMode
      )},"exclude_non_positive":${Boolean(excludeNonPositive)},"allow_mixed_observation_types":${Boolean(
        allowMixedTypes
      )}}`;
      const res = await estimateObservedDemandRaw(rawBody, controller.signal);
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
          new IndentureApiError("Invalid JSON manifest syntax.", 400, "INPUT_ERROR", [
            {
              code: "INPUT_FILE_ERROR",
              field_path: "demand",
              message: err instanceof Error ? err.message : "Could not parse observed JSON.",
              remediation: "Provide valid UTF-8 JSON matching ObservedDemandInput.",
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

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Mode A · Observed Price/Quantity Elasticity</CardTitle>
              <StatusBadge
                value={result ? result.data_provenance : "NOT_RUN"}
                label={result?.data_provenance ?? "EXPLICIT PROVENANCE REQUIRED"}
                tone={result ? undefined : "neutral"}
              />
            </div>
            <CardDescription>
              Routes 2-point inputs to midpoint arc elasticity and multi-point inputs (&ge; 5 obs, &ge; 3
              distinct prices) to gated log-log OLS.
            </CardDescription>
          </div>
          <Button variant="secondary" size="sm" loading={loadingSample} onClick={handleLoadSample}>
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Load Observed Sample
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="rounded-[6px] border border-[var(--status-neutral-border)] bg-[var(--status-neutral-bg)] px-3.5 py-2.5 text-xs text-[var(--status-neutral-ink)]">
            <strong>Methodological Warning:</strong> Observational price/quantity correlation and
            log-log regression do not automatically establish causal demand response.
          </div>

          <div>
            <label
              htmlFor="observed-manifest-json"
              className="block text-xs font-medium text-[var(--text-primary)] mb-1.5"
            >
              ObservedDemandInput JSON Manifest (strict decimal strings)
            </label>
            <textarea
              id="observed-manifest-json"
              rows={11}
              spellCheck={false}
              value={manifestJson}
              onChange={(e) => {
                invalidateSampleRequests();
                invalidateRunRequests();
                setManifestJson(e.target.value);
                setResult(null);
                setError(null);
              }}
              className="w-full rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] p-3 text-xs leading-5 tabular-nums-mono text-[var(--text-primary)]"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <Select
              id="obs-aggregation-mode"
              label="Same-Price Aggregation (OLS)"
              options={[
                { value: "NONE", label: "NONE (Keep individual observations)" },
                { value: "SUM_QUANTITIES", label: "SUM_QUANTITIES" },
                { value: "MEAN_QUANTITY", label: "MEAN_QUANTITY" },
              ]}
              value={aggregationMode}
              onChange={(e) => {
                invalidateRunRequests();
                setAggregationMode(e.target.value);
                setResult(null);
                setError(null);
              }}
            />
            <div className="space-y-2 pb-1">
              <CheckboxField
                id="obs-exclude-non-pos"
                label="Exclude non-positive P/Q"
                checked={excludeNonPositive}
                onChange={(e) => {
                  invalidateRunRequests();
                  setExcludeNonPositive(e.target.checked);
                  setResult(null);
                  setError(null);
                }}
              />
              <CheckboxField
                id="obs-allow-mixed"
                label="Allow mixed observation_type"
                checked={allowMixedTypes}
                onChange={(e) => {
                  invalidateRunRequests();
                  setAllowMixedTypes(e.target.checked);
                  setResult(null);
                  setError(null);
                }}
              />
            </div>
            <div className="flex justify-end">
              <Button loading={running} onClick={handleRunEstimation}>
                <Play className="h-4 w-4" aria-hidden="true" />
                Estimate Observed Elasticity
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {running && <LoadingState label="Computing observed elasticity and diagnostics..." />}

      {error && !running && (
        <ErrorBanner
          title="Observed Demand Estimation Rejected"
          errorCategory={error.errorCategory}
          errors={error.details}
        />
      )}

      {result && !running && (
        <Card>
          <CardHeader>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>Estimation Output ({result.method})</CardTitle>
                <StatusBadge value={result.data_provenance} />
              </div>
              <CardDescription>
                {result.provenance_label} · Basis: {result.price_basis} · Unit: {result.quantity_unit}
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            {result.data_provenance === "SYNTHETIC_EXPERIMENT" && (
              <div className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] px-3.5 py-2.5 text-xs text-[var(--status-warning-ink)]">
                <strong>Synthetic Data Notice:</strong> This dataset carries{" "}
                <code>SYNTHETIC_EXPERIMENT</code> provenance. Never report synthetic recovery tests
                as empirical market proof.
              </div>
            )}

            <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                <dt className="text-xs text-[var(--text-muted)]">Signed Elasticity</dt>
                <dd
                  className="mt-1 text-lg font-semibold tabular-nums-mono"
                  data-raw-decimal={result.signed_elasticity}
                >
                  {formatDecimalForDisplay(result.signed_elasticity, { maxFractionDigits: 6 })}
                </dd>
              </div>
              <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                <dt className="text-xs text-[var(--text-muted)]">|Elasticity|</dt>
                <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                  {formatDecimalForDisplay(result.abs_elasticity, { maxFractionDigits: 6 })}
                </dd>
              </div>
              <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                <dt className="text-xs text-[var(--text-muted)]">Sample Size / Distinct Prices</dt>
                <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                  {result.sample_size} / {result.distinct_price_count}
                </dd>
              </div>
              <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3">
                <dt className="text-xs text-[var(--text-muted)]">
                  {result.r_squared !== undefined ? "OLS R²" : "Midpoint Price"}
                </dt>
                <dd className="mt-1 text-lg font-semibold tabular-nums-mono">
                  {result.r_squared !== undefined
                    ? formatDecimalForDisplay(result.r_squared, { maxFractionDigits: 6 })
                    : formatDecimalForDisplay(result.price_midpoint, { maxFractionDigits: 4 })}
                </dd>
              </div>
            </dl>

            {result.ci_95_lower_normal !== undefined && result.ci_95_upper_normal !== undefined && (
              <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-xs tabular-nums-mono flex flex-wrap gap-x-6 gap-y-1">
                {result.ci_95_lower_student_t !== undefined &&
                  result.ci_95_upper_student_t !== undefined && (
                    <span>
                      <strong>95% Student-t CI (df={result.degrees_of_freedom}):</strong> [
                      {formatDecimalForDisplay(result.ci_95_lower_student_t, {
                        maxFractionDigits: 4,
                      })}
                      ,{" "}
                      {formatDecimalForDisplay(result.ci_95_upper_student_t, {
                        maxFractionDigits: 4,
                      })}
                      ]
                    </span>
                  )}
                {result.ci_95_lower_hc3_student_t !== undefined &&
                  result.ci_95_lower_hc3_student_t !== null &&
                  result.ci_95_upper_hc3_student_t !== undefined &&
                  result.ci_95_upper_hc3_student_t !== null && (
                    <span>
                      <strong>95% HC3-t CI:</strong> [
                      {formatDecimalForDisplay(result.ci_95_lower_hc3_student_t, {
                        maxFractionDigits: 4,
                      })}
                      ,{" "}
                      {formatDecimalForDisplay(result.ci_95_upper_hc3_student_t, {
                        maxFractionDigits: 4,
                      })}
                      ]
                    </span>
                  )}
                {result.ci_95_lower_bootstrap !== undefined &&
                  result.ci_95_lower_bootstrap !== null &&
                  result.ci_95_upper_bootstrap !== undefined &&
                  result.ci_95_upper_bootstrap !== null && (
                    <span>
                      <strong>95% Bootstrap CI:</strong> [
                      {formatDecimalForDisplay(result.ci_95_lower_bootstrap, {
                        maxFractionDigits: 4,
                      })}
                      ,{" "}
                      {formatDecimalForDisplay(result.ci_95_upper_bootstrap, {
                        maxFractionDigits: 4,
                      })}
                      ]
                    </span>
                  )}
                <span>
                  <strong>95% Normal CI:</strong> [
                  {formatDecimalForDisplay(result.ci_95_lower_normal, { maxFractionDigits: 4 })},{" "}
                  {formatDecimalForDisplay(result.ci_95_upper_normal, { maxFractionDigits: 4 })}]
                </span>
                <span>
                  <strong>Residual SE:</strong>{" "}
                  {formatDecimalForDisplay(result.residual_standard_error, {
                    maxFractionDigits: 6,
                  })}
                </span>
                {result.max_cooks_distance !== undefined && (
                  <span>
                    <strong>Max Cook&apos;s D:</strong>{" "}
                    {formatDecimalForDisplay(result.max_cooks_distance, { maxFractionDigits: 4 })}
                  </span>
                )}
                {result.log_price_span !== undefined && (
                  <span>
                    <strong>ln(Pmax/Pmin):</strong>{" "}
                    {formatDecimalForDisplay(result.log_price_span, { maxFractionDigits: 4 })}
                  </span>
                )}
              </div>
            )}

            {(result.warnings.length > 0 || result.caveats.length > 0) && (
              <div className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] p-3.5 text-xs text-[var(--status-warning-ink)] space-y-1.5">
                <p className="font-semibold">Diagnostics &amp; Model Caveats</p>
                <ul className="list-disc pl-4 space-y-1">
                  {result.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                  {result.caveats.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
              </div>
            )}

            <ObservedDemandChart
              points={result.observations.map((o) => ({
                id: o.observation_id,
                price: o.price,
                quantity: o.quantity,
                label: o.observation_type,
              }))}
              priceLabel={`Price (${result.price_basis}, per 100)`}
              quantityLabel={`Quantity (${result.quantity_unit})`}
              interceptLnScale={result.intercept_ln_scale}
              signedElasticity={result.signed_elasticity}
              caption={`${result.provenance_label} observed price/quantity observations (${result.method}).`}
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
