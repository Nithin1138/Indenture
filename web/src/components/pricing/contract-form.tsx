"use client";

import * as React from "react";
import { FileCheck2, RotateCcw, Sparkles } from "lucide-react";
import type { ValidateTermSheetResponse } from "@/lib/api-types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DigestPill } from "@/components/ui/copy-button";
import { CheckboxField, DateInput, DecimalInput, TextInput } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { ErrorBanner } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { InfoTooltip, TechnicalDisclosure } from "@/components/ui/tooltip";
import {
  BDC_OPTIONS,
  CALENDAR_OPTIONS,
  DAY_COUNT_OPTIONS,
  DISCOUNT_DATE_BASIS_OPTIONS,
  FREQUENCY_OPTIONS,
  GENERATION_DIRECTION_OPTIONS,
  INSTRUMENT_TYPE_OPTIONS,
  QUOTE_BASIS_OPTIONS,
  ROUNDING_MODE_OPTIONS,
  STUB_RULE_OPTIONS,
  YIELD_METHOD_OPTIONS,
  type ContractFormState,
} from "./pricing-models";

export interface ContractFormProps {
  form: ContractFormState;
  onChange: (updater: (prev: ContractFormState) => ContractFormState) => void;
  onLoadSample: () => void;
  onRequestReset: () => void;
  onValidate: () => void;
  loadingSample: boolean;
  validating: boolean;
  validationResult: ValidateTermSheetResponse | null;
  fieldErrors: Record<string, string>;
  onFocusField: (fieldPath: string) => void;
  advancedOpen: boolean;
  onAdvancedOpenChange: (open: boolean) => void;
}

export function ContractForm({
  form,
  onChange,
  onLoadSample,
  onRequestReset,
  onValidate,
  loadingSample,
  validating,
  validationResult,
  fieldErrors,
  onFocusField,
  advancedOpen,
  onAdvancedOpenChange,
}: ContractFormProps) {
  const isZeroCoupon = form.instrument_type === "ZERO_COUPON";

  function setField<K extends keyof ContractFormState>(key: K, value: ContractFormState[K]) {
    onChange((prev) => ({ ...prev, [key]: value }));
  }

  return (
    <Card>
      <CardHeader>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Step 1 &amp; 2 · Bond Contract &amp; Server Validation</CardTitle>
            {validationResult && <StatusBadge value={validationResult.status} />}
          </div>
          <CardDescription>
            Enter explicit contractual terms or load the sample fixture. No material day-count,
            calendar, or settlement rule is silently inferred.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            loading={loadingSample}
            onClick={onLoadSample}
          >
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Load Sample Bond
          </Button>
          <Button variant="ghost" size="sm" onClick={onRequestReset}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-6">
        {/* Release 1 explicit instrument notice */}
        <p className="text-xs rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3 py-2 text-[var(--text-secondary)]">
          Supported Release 1 structures:{" "}
          <strong className="text-[var(--text-primary)]">FIXED_RATE_BULLET</strong> and{" "}
          <strong className="text-[var(--text-primary)]">ZERO_COUPON</strong> (cum-coupon only).
        </p>

        {/* Primary Group A: Instrument Identity */}
        <div className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
            Instrument Identity
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <TextInput
              id="field-instrument_id"
              label="Instrument Identifier"
              required
              placeholder="e.g. CORP-USD-5Y-01"
              value={form.instrument_id}
              onChange={(e) => setField("instrument_id", e.target.value)}
              error={fieldErrors["instrument_id"]}
              monospace
            />
            <Select
              id="field-instrument_type"
              label="Instrument Structure"
              required
              options={INSTRUMENT_TYPE_OPTIONS}
              value={form.instrument_type}
              onChange={(e) => setField("instrument_type", e.target.value)}
              error={fieldErrors["instrument_type"]}
            />
            <TextInput
              id="field-currency"
              label="Currency (ISO-4217)"
              required
              placeholder="USD or INR"
              value={form.currency}
              onChange={(e) => setField("currency", e.target.value)}
              error={fieldErrors["currency"]}
              monospace
            />
            <DecimalInput
              id="field-face_value_per_unit"
              label="Face / Notional Per Unit"
              unitLabel={form.currency || "CCY"}
              required
              placeholder="1000.00"
              value={form.face_value_per_unit}
              onChange={(e) => setField("face_value_per_unit", e.target.value)}
              error={fieldErrors["face_value_per_unit"]}
            />
            <DateInput
              id="field-issue_date"
              label="Issue Date"
              required
              value={form.issue_date}
              onChange={(e) => setField("issue_date", e.target.value)}
              error={fieldErrors["issue_date"]}
            />
            <DateInput
              id="field-accrual_start_date"
              label="Accrual Start Date"
              required
              value={form.accrual_start_date}
              onChange={(e) => setField("accrual_start_date", e.target.value)}
              error={fieldErrors["accrual_start_date"]}
            />
            <DateInput
              id="field-maturity_date"
              label="Maturity Date"
              required
              value={form.maturity_date}
              onChange={(e) => setField("maturity_date", e.target.value)}
              error={fieldErrors["maturity_date"]}
            />
          </div>
        </div>

        {/* Primary Group B: Coupon & Day-Count */}
        <div className="space-y-3 pt-2 border-t border-[var(--border-default)]">
          <div className="flex items-center gap-1.5">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
              Coupon, Day Count &amp; Yield Convention
            </h3>
            <InfoTooltip
              label="Explicit Conventions"
              explanation="Indenture separates coupon accrual day-count from yield time-basis and compounding frequency so mixed conventions are never conflated."
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <DecimalInput
              id="field-coupon_rate"
              label="Annual Coupon Rate"
              unitLabel="decimal (0.055 = 5.5%)"
              required={!isZeroCoupon}
              disabled={isZeroCoupon}
              placeholder={isZeroCoupon ? "0 (Zero-Coupon)" : "0.0550"}
              value={isZeroCoupon ? "0" : form.coupon_rate}
              onChange={(e) => setField("coupon_rate", e.target.value)}
              error={fieldErrors["coupon_rate"]}
            />
            <Select
              id="field-coupon_frequency_per_year"
              label="Coupon Frequency"
              required={!isZeroCoupon}
              disabled={isZeroCoupon}
              options={FREQUENCY_OPTIONS}
              placeholder={isZeroCoupon ? "Disabled for Zero-Coupon" : "Select frequency..."}
              value={isZeroCoupon ? "" : form.coupon_frequency_per_year}
              onChange={(e) => setField("coupon_frequency_per_year", e.target.value)}
              error={fieldErrors["coupon_frequency_per_year"]}
            />
            <Select
              id="field-accrual_day_count"
              label="Accrual Day-Count Convention"
              required
              options={DAY_COUNT_OPTIONS}
              value={form.accrual_day_count}
              onChange={(e) => setField("accrual_day_count", e.target.value)}
              error={fieldErrors["accrual_day_count"]}
            />
            <Select
              id="field-yield_convention.method"
              label="Yield Compounding Method"
              required
              options={YIELD_METHOD_OPTIONS}
              value={form.yield_method}
              onChange={(e) => setField("yield_method", e.target.value)}
              error={fieldErrors["yield_convention.method"]}
              helperText="Release 1 supports NOMINAL_PERIODIC only."
            />
            <Select
              id="field-yield_convention.compounding_frequency_per_year"
              label="Compounding Frequency"
              required
              options={FREQUENCY_OPTIONS}
              value={form.compounding_frequency_per_year}
              onChange={(e) => setField("compounding_frequency_per_year", e.target.value)}
              error={fieldErrors["yield_convention.compounding_frequency_per_year"]}
            />
            <Select
              id="field-yield_convention.time_basis"
              label="Yield Time Basis"
              required
              options={DAY_COUNT_OPTIONS}
              value={form.yield_time_basis}
              onChange={(e) => setField("yield_time_basis", e.target.value)}
              error={fieldErrors["yield_convention.time_basis"]}
            />
            <Select
              id="field-yield_convention.discount_date_basis"
              label="Discount Date Basis (Optional)"
              options={DISCOUNT_DATE_BASIS_OPTIONS}
              placeholder="Omit unless explicit override needed"
              value={form.discount_date_basis}
              onChange={(e) => setField("discount_date_basis", e.target.value)}
              error={fieldErrors["yield_convention.discount_date_basis"]}
            />
          </div>
        </div>

        {/* Primary Group C: Settlement */}
        <div className="space-y-3 pt-2 border-t border-[var(--border-default)]">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
            Settlement Rule
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Select
              id="field-settlement_mode"
              label="Settlement Basis"
              required
              options={[
                { value: "DIRECT", label: "Explicit Settlement Date" },
                { value: "LAG", label: "Trade Date + T+k Business-Day Lag" },
              ]}
              value={form.settlement_mode}
              onChange={(e) =>
                setField("settlement_mode", e.target.value as ContractFormState["settlement_mode"])
              }
            />
            {form.settlement_mode !== "LAG" ? (
              <DateInput
                id="field-settlement.settlement_date"
                label="Settlement Date"
                required
                value={form.settlement_date}
                onChange={(e) => setField("settlement_date", e.target.value)}
                error={fieldErrors["settlement.settlement_date"]}
              />
            ) : (
              <>
                <DateInput
                  id="field-settlement.trade_date"
                  label="Trade Date"
                  required
                  value={form.trade_date}
                  onChange={(e) => setField("trade_date", e.target.value)}
                  error={fieldErrors["settlement.trade_date"]}
                />
                <TextInput
                  id="field-settlement.settlement_lag_business_days"
                  label="Lag (Business Days)"
                  required
                  placeholder="1 or 2"
                  value={form.settlement_lag_business_days}
                  onChange={(e) => setField("settlement_lag_business_days", e.target.value)}
                  error={fieldErrors["settlement.settlement_lag_business_days"]}
                  monospace
                />
                <Select
                  id="field-settlement.settlement_calendar_id"
                  label="Settlement Calendar"
                  required
                  options={CALENDAR_OPTIONS}
                  value={form.settlement_calendar_id}
                  onChange={(e) => setField("settlement_calendar_id", e.target.value)}
                  error={fieldErrors["settlement.settlement_calendar_id"]}
                />
              </>
            )}
          </div>
        </div>

        {/* Collapsible Advanced Schedule, Stub, Quote & Provenance */}
        <TechnicalDisclosure
          title="Advanced Schedule, Stub, Quote Rounding & Provenance"
          subtitle="Required explicit settings (expanded automatically if invalid)"
          open={advancedOpen}
          onOpenChange={onAdvancedOpenChange}
        >
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              <Select
                id="field-schedule.generation_direction"
                label="Schedule Generation Direction"
                required
                options={GENERATION_DIRECTION_OPTIONS}
                value={form.generation_direction}
                onChange={(e) => setField("generation_direction", e.target.value)}
                error={fieldErrors["schedule.generation_direction"]}
              />
              <TextInput
                id="field-schedule.roll_convention"
                label="Roll Convention"
                required
                placeholder="DAY_15 or EOM"
                value={form.roll_convention}
                onChange={(e) => setField("roll_convention", e.target.value)}
                error={fieldErrors["schedule.roll_convention"]}
                monospace
              />
              <Select
                id="field-schedule.stub_rule"
                label="Stub Rule"
                required={!isZeroCoupon}
                disabled={isZeroCoupon}
                options={STUB_RULE_OPTIONS}
                value={isZeroCoupon ? "NONE" : form.stub_rule}
                onChange={(e) => setField("stub_rule", e.target.value)}
                error={fieldErrors["schedule.stub_rule"]}
              />
              <DateInput
                id="field-first_coupon_date"
                label="First Coupon Date (Optional / Stub)"
                disabled={isZeroCoupon}
                value={form.first_coupon_date}
                onChange={(e) => setField("first_coupon_date", e.target.value)}
                error={fieldErrors["first_coupon_date"]}
              />
              <DateInput
                id="field-last_coupon_date"
                label="Last Coupon Date (Optional / Stub)"
                disabled={isZeroCoupon}
                value={form.last_coupon_date}
                onChange={(e) => setField("last_coupon_date", e.target.value)}
                error={fieldErrors["last_coupon_date"]}
              />
              <Select
                id="field-schedule.business_day_convention"
                label="Business-Day Convention"
                required
                options={BDC_OPTIONS}
                value={form.business_day_convention}
                onChange={(e) => setField("business_day_convention", e.target.value)}
                error={fieldErrors["schedule.business_day_convention"]}
              />
              <Select
                id="field-schedule.calendar_id"
                label="Payment Calendar"
                required
                options={CALENDAR_OPTIONS}
                value={form.calendar_id}
                onChange={(e) => setField("calendar_id", e.target.value)}
                error={fieldErrors["schedule.calendar_id"]}
              />
              <TextInput
                id="field-schedule.calendar_version"
                label="Calendar Version"
                required
                value={form.calendar_version}
                onChange={(e) => setField("calendar_version", e.target.value)}
                error={fieldErrors["schedule.calendar_version"]}
                monospace
              />
              <TextInput
                id="field-schedule.holidays"
                label="Explicit Holiday Dates (Optional CSV)"
                placeholder="2026-01-26, 2026-08-15"
                value={form.holidays}
                onChange={(e) => setField("holidays", e.target.value)}
                error={fieldErrors["schedule.holidays"]}
                monospace
              />
              <Select
                id="field-quote.basis"
                label="Quote Basis"
                required
                options={QUOTE_BASIS_OPTIONS}
                value={form.quote_basis}
                onChange={(e) => setField("quote_basis", e.target.value)}
                error={fieldErrors["quote.basis"]}
              />
              <DecimalInput
                id="field-quote.tick"
                label="Quote Tick Size"
                unitLabel="per 100"
                required
                placeholder="0.0001"
                value={form.quote_tick}
                onChange={(e) => setField("quote_tick", e.target.value)}
                error={fieldErrors["quote.tick"]}
              />
              <Select
                id="field-quote.rounding_mode"
                label="Quote Rounding Mode"
                required
                options={ROUNDING_MODE_OPTIONS}
                value={form.quote_rounding_mode}
                onChange={(e) => setField("quote_rounding_mode", e.target.value)}
                error={fieldErrors["quote.rounding_mode"]}
              />
              <TextInput
                id="field-provenance.term_sheet_source"
                label="Term Sheet Source"
                required
                value={form.term_sheet_source}
                onChange={(e) => setField("term_sheet_source", e.target.value)}
                error={fieldErrors["provenance.term_sheet_source"]}
                monospace
              />
              <TextInput
                id="field-provenance.source_reference"
                label="Source Reference"
                required
                value={form.source_reference}
                onChange={(e) => setField("source_reference", e.target.value)}
                error={fieldErrors["provenance.source_reference"]}
                monospace
              />
            </div>

            <CheckboxField
              id="field-schedule.end_of_month"
              label="Apply End-of-Month (EOM) Roll Rule"
              description="Enabled only when roll_convention is EOM and accrual/maturity anchors fall on month-end."
              checked={form.end_of_month}
              onChange={(e) => setField("end_of_month", e.target.checked)}
            />
          </div>
        </TechnicalDisclosure>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <p className="text-xs text-[var(--text-muted)]">
            Contract validation compiles canonical dates &amp; SHA-256 convention fingerprint in Python.
          </p>
          <Button variant="secondary" loading={validating} onClick={onValidate}>
            <FileCheck2 className="h-4 w-4" aria-hidden="true" />
            Validate Contract via API
          </Button>
        </div>

        {/* Step 2 Validation Output */}
        {validationResult?.status === "INVALID" && (
          <ErrorBanner
            title="Contract Validation Failed"
            errorCategory="VALIDATION_ERROR"
            errors={validationResult.errors}
            onSelectField={(fp) => {
              onAdvancedOpenChange(true);
              onFocusField(fp);
            }}
          />
        )}

        {validationResult?.status === "VALID" && validationResult.canonical_contract && (
          <div className="rounded-[8px] border border-[var(--status-success-border)] bg-[var(--status-success-bg)] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <StatusBadge value="VALID" />
                <span className="text-xs font-semibold text-[var(--status-success-ink)]">
                  Compiled Canonical Contract: {validationResult.instrument_id}
                </span>
              </div>
              {validationResult.convention_fingerprint && (
                <DigestPill
                  digest={validationResult.convention_fingerprint}
                  label="Convention Fingerprint"
                />
              )}
            </div>
            <TechnicalDisclosure title="Inspect Compiled Canonical Contract JSON">
              <pre className="max-h-60 overflow-auto text-[11px] leading-4 tabular-nums-mono text-[var(--text-primary)]">
                {JSON.stringify(validationResult.canonical_contract, null, 2)}
              </pre>
            </TechnicalDisclosure>
            {validationResult.warnings && validationResult.warnings.length > 0 && (
              <div className="rounded-[6px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] p-3 text-xs text-[var(--status-warning-ink)] space-y-1">
                {validationResult.warnings.map((w, i) => (
                  <p key={i}>{w}</p>
                ))}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
