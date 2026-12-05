"use client";

import * as React from "react";
import { Play, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CheckboxField, DecimalInput, TextInput } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { StatusBadge } from "@/components/ui/status-badge";
import { TechnicalDisclosure } from "@/components/ui/tooltip";
import {
  defaultUnitForDataType,
  MARKET_DATA_TYPE_OPTIONS,
  MARKET_UNIT_OPTIONS,
  type MarketFormState,
} from "./pricing-models";

export interface MarketSnapshotFormProps {
  market: MarketFormState;
  onChange: (updater: (prev: MarketFormState) => MarketFormState) => void;
  onLoadSampleMarket: () => void;
  loadingSample: boolean;
  includeRisk: boolean;
  onIncludeRiskChange: (checked: boolean) => void;
  includeArsc: boolean;
  onIncludeArscChange: (checked: boolean) => void;
  onCalculate: () => void;
  calculating: boolean;
  fieldErrors: Record<string, string>;
}

export function MarketSnapshotForm({
  market,
  onChange,
  onLoadSampleMarket,
  loadingSample,
  includeRisk,
  onIncludeRiskChange,
  includeArsc,
  onIncludeArscChange,
  onCalculate,
  calculating,
  fieldErrors,
}: MarketSnapshotFormProps) {
  const isYieldQuote = market.data_type === "YIELD";

  function setField<K extends keyof MarketFormState>(key: K, value: MarketFormState[K]) {
    onChange((prev) => ({ ...prev, [key]: value }));
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Step 3 &amp; 4 · Market Snapshot, Quality Policy &amp; Execution</CardTitle>
            {market.is_synthetic && (
              <StatusBadge value="SYNTHETIC_EXPERIMENT" label="SAMPLE / NON-LIVE QUOTE" />
            )}
          </div>
          <CardDescription>
            Indenture binds each valuation strictly to one validated quote snapshot and explicit
            staleness policy. Live market data feeds are not connected.
          </CardDescription>
        </div>

        <Button
          variant="secondary"
          size="sm"
          loading={loadingSample}
          onClick={onLoadSampleMarket}
        >
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          Load Sample Quote &amp; Policy
        </Button>
      </CardHeader>

      <CardContent className="space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <Select
            id="field-market.data_type"
            label="Market Quote Type"
            required
            options={MARKET_DATA_TYPE_OPTIONS}
            value={market.data_type}
            onChange={(e) => {
              const nextType = e.target.value;
              const nextUnit = defaultUnitForDataType(nextType);
              onChange((prev) => ({ ...prev, data_type: nextType, unit: nextUnit }));
              if (nextType !== "YIELD" && includeArsc) {
                onIncludeArscChange(false);
              }
            }}
            error={fieldErrors["market.data_type"]}
          />
          <DecimalInput
            id="field-market.value"
            label="Quote Value"
            unitLabel={market.unit || "explicit unit"}
            required
            placeholder="0.0525"
            value={market.value}
            onChange={(e) => setField("value", e.target.value)}
            error={fieldErrors["market.value"]}
          />
          <Select
            id="field-market.unit"
            label="Quote Unit"
            required
            options={MARKET_UNIT_OPTIONS}
            value={market.unit}
            onChange={(e) => setField("unit", e.target.value)}
            error={fieldErrors["market.unit"] || fieldErrors["snapshot.unit"]}
          />
          <TextInput
            id="field-market.snapshot_id"
            label="Snapshot ID"
            required
            placeholder="SNAP-MANUAL-001"
            value={market.snapshot_id}
            onChange={(e) => setField("snapshot_id", e.target.value)}
            error={fieldErrors["market.snapshot_id"]}
            monospace
          />
          <TextInput
            id="field-market.source"
            label="Observation Source"
            required
            placeholder="SYNTHETIC_EVAL_FEED"
            value={market.source}
            onChange={(e) => setField("source", e.target.value)}
            error={fieldErrors["market.source"]}
            monospace
          />
          <TextInput
            id="field-as_of"
            label="Valuation As-Of Timestamp (ISO UTC)"
            required
            placeholder="2026-03-10T10:30:00+00:00"
            value={market.as_of}
            onChange={(e) => setField("as_of", e.target.value)}
            error={fieldErrors["as_of"]}
            monospace
          />
          <TextInput
            id="field-market.observed_at"
            label="Observed At (ISO TZ-Aware)"
            required
            placeholder="2026-03-10T10:29:45+00:00"
            value={market.observed_at}
            onChange={(e) => setField("observed_at", e.target.value)}
            error={fieldErrors["market.observed_at"]}
            monospace
          />
          <TextInput
            id="field-market.received_at"
            label="Received At (ISO TZ-Aware)"
            required
            placeholder="2026-03-10T10:29:50+00:00"
            value={market.received_at}
            onChange={(e) => setField("received_at", e.target.value)}
            error={fieldErrors["market.received_at"]}
            monospace
          />
        </div>

        <TechnicalDisclosure
          title="Explicit Trust-Gate Staleness & Outlier Policy"
          subtitle="Policy tags, synthetic provenance, age thresholds & value bounds"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <TextInput
              id="field-policy.policy_id"
              label="Policy ID"
              required
              value={market.policy_id}
              onChange={(e) => setField("policy_id", e.target.value)}
              error={fieldErrors["policy.policy_id"]}
              monospace
            />
            <TextInput
              id="field-policy.policy_version"
              label="Policy Version"
              required
              value={market.policy_version}
              onChange={(e) => setField("policy_version", e.target.value)}
              error={fieldErrors["policy.policy_version"]}
              monospace
            />
            <TextInput
              id="field-policy.warn_max_age_seconds"
              label="Warn Max Age (sec)"
              required
              value={market.warn_max_age_seconds}
              onChange={(e) => setField("warn_max_age_seconds", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.warn_max_age_seconds`] || fieldErrors["policy.warn_max_age_seconds"]}
              monospace
            />
            <TextInput
              id="field-policy.reject_max_age_seconds"
              label="Reject Max Age (sec)"
              required
              value={market.reject_max_age_seconds}
              onChange={(e) => setField("reject_max_age_seconds", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.reject_max_age_seconds`] || fieldErrors["policy.reject_max_age_seconds"]}
              monospace
            />
            <DecimalInput
              id="field-policy.warn_min_value"
              label="Warn Min Value (Optional)"
              value={market.warn_min_value}
              onChange={(e) => setField("warn_min_value", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.warn_min_value`]}
            />
            <DecimalInput
              id="field-policy.warn_max_value"
              label="Warn Max Value (Optional)"
              value={market.warn_max_value}
              onChange={(e) => setField("warn_max_value", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.warn_max_value`]}
            />
            <DecimalInput
              id="field-policy.reject_min_value"
              label="Reject Min Value (Optional)"
              value={market.reject_min_value}
              onChange={(e) => setField("reject_min_value", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.reject_min_value`]}
            />
            <DecimalInput
              id="field-policy.reject_max_value"
              label="Reject Max Value (Optional)"
              value={market.reject_max_value}
              onChange={(e) => setField("reject_max_value", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.reject_max_value`]}
            />
            <DecimalInput
              id="field-policy.max_abs_deviation_from_peer_median"
              label="Max Peer Deviation (Optional)"
              value={market.max_abs_deviation_from_peer_median}
              onChange={(e) => setField("max_abs_deviation_from_peer_median", e.target.value)}
              error={fieldErrors[`policy.rules_by_type.${market.data_type}.max_abs_deviation_from_peer_median`]}
            />
            <CheckboxField
              id="field-policy.allow_warn_outcomes"
              label="Allow WARN Quotes"
              description="Permit valuation with explicit WARN badge before reject threshold."
              checked={market.allow_warn_outcomes}
              onChange={(e) => setField("allow_warn_outcomes", e.target.checked)}
            />
            <CheckboxField
              id="field-market.is_synthetic"
              label="Synthetic / Non-Live Quote"
              description="Mark quote provenance as synthetic test/evaluation data."
              checked={market.is_synthetic}
              onChange={(e) => setField("is_synthetic", e.target.checked)}
            />
          </div>
        </TechnicalDisclosure>

        <div className="rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-subtle)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-2.5">
            <CheckboxField
              id="opt-include-risk"
              label="Include Risk Analytics (Duration, Convexity, DV01)"
              checked={includeRisk}
              onChange={(e) => onIncludeRiskChange(e.target.checked)}
            />
            <CheckboxField
              id="opt-include-arsc"
              label="Include ARSC Numerical Stability Certificate"
              disabled={!isYieldQuote}
              description={
                isYieldQuote
                  ? "Forward YIELD -> Price precision escalation across [50, 80, 120, 180, 256] digits."
                  : "Disabled: ARSC certifies only forward nominal periodic YIELD quotes, not inverse price/DF solving."
              }
              checked={isYieldQuote && includeArsc}
              onChange={(e) => onIncludeArscChange(e.target.checked)}
            />
          </div>

          <Button size="lg" loading={calculating} onClick={onCalculate}>
            <Play className="h-4 w-4" aria-hidden="true" />
            Calculate Valuation
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
