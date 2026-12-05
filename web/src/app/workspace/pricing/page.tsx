"use client";

import * as React from "react";
import {
  fetchFixtureById,
  IndentureApiError,
  priceValuation,
  validateTermSheet,
} from "@/lib/api-client";
import type {
  ErrorDetail,
  PriceValuationResponse,
  SessionHistoryEntry,
  ValidateTermSheetResponse,
} from "@/lib/api-types";
import { ConfirmationDialog } from "@/components/ui/confirm-dialog";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorBanner, LoadingState } from "@/components/ui/states";
import { StatusBadge } from "@/components/ui/status-badge";
import { ContractForm } from "@/components/pricing/contract-form";
import { MarketSnapshotForm } from "@/components/pricing/market-snapshot-form";
import {
  buildMarketAndPolicyPayload,
  buildTermSheetPayload,
  EMPTY_CONTRACT_FORM,
  EMPTY_MARKET_FORM,
  mapMarketPolicyJsonToForm,
  mapTermsheetJsonToForm,
  type ContractFormState,
  type MarketFormState,
} from "@/components/pricing/pricing-models";
import { ValuationResults } from "@/components/pricing/valuation-results";

function mapErrorsToFields(details: ErrorDetail[]): Record<string, string> {
  const mapped: Record<string, string> = {};
  for (const err of details) {
    const cleanPath = err.field_path.replace(/^termsheet\./, "");
    if (!mapped[cleanPath]) {
      mapped[cleanPath] = `${err.message} (${err.remediation})`;
    }
    if (!mapped[err.field_path]) {
      mapped[err.field_path] = `${err.message} (${err.remediation})`;
    }
  }
  return mapped;
}

export default function BondPricingWorkspacePage() {
  const [contractForm, setContractForm] = React.useState<ContractFormState>(EMPTY_CONTRACT_FORM);
  const [marketForm, setMarketForm] = React.useState<MarketFormState>(EMPTY_MARKET_FORM);
  const [includeRisk, setIncludeRisk] = React.useState(true);
  const [includeArsc, setIncludeArsc] = React.useState(false);
  const [advancedOpen, setAdvancedOpen] = React.useState(false);
  const [resetDialogOpen, setResetDialogOpen] = React.useState(false);

  const [loadingSampleBond, setLoadingSampleBond] = React.useState(false);
  const [loadingSampleMarket, setLoadingSampleMarket] = React.useState(false);
  const [validating, setValidating] = React.useState(false);
  const [calculating, setCalculating] = React.useState(false);

  const [validationResult, setValidationResult] =
    React.useState<ValidateTermSheetResponse | null>(null);
  const [valuationResult, setValuationResult] = React.useState<PriceValuationResponse | null>(null);
  const [apiError, setApiError] = React.useState<IndentureApiError | null>(null);
  const [fieldErrors, setFieldErrors] = React.useState<Record<string, string>>({});

  const validationReqSeqRef = React.useRef(0);
  const valuationReqSeqRef = React.useRef(0);
  const validationAbortRef = React.useRef<AbortController | null>(null);
  const valuationAbortRef = React.useRef<AbortController | null>(null);

  const sampleBondReqSeqRef = React.useRef(0);
  const sampleMarketReqSeqRef = React.useRef(0);
  const sampleBondAbortRef = React.useRef<AbortController | null>(null);
  const sampleMarketAbortRef = React.useRef<AbortController | null>(null);

  const invalidateSampleBondRequests = React.useCallback(() => {
    sampleBondReqSeqRef.current += 1;
    sampleBondAbortRef.current?.abort();
    sampleBondAbortRef.current = null;
    setLoadingSampleBond(false);
  }, []);

  const invalidateSampleMarketRequests = React.useCallback(() => {
    sampleMarketReqSeqRef.current += 1;
    sampleMarketAbortRef.current?.abort();
    sampleMarketAbortRef.current = null;
    setLoadingSampleMarket(false);
  }, []);

  const invalidateValidationRequests = React.useCallback(() => {
    validationReqSeqRef.current += 1;
    validationAbortRef.current?.abort();
    validationAbortRef.current = null;
    setValidating(false);
  }, []);

  const invalidateValuationRequests = React.useCallback(() => {
    valuationReqSeqRef.current += 1;
    valuationAbortRef.current?.abort();
    valuationAbortRef.current = null;
    setCalculating(false);
  }, []);

  React.useEffect(() => {
    return () => {
      sampleBondAbortRef.current?.abort();
      sampleMarketAbortRef.current?.abort();
      validationAbortRef.current?.abort();
      valuationAbortRef.current?.abort();
    };
  }, []);

  function focusFieldByPath(fieldPath: string) {
    window.requestAnimationFrame(() => {
      const normalized = fieldPath.replace(/^termsheet\./, "");
      const el =
        document.getElementById(`field-${normalized}`) ??
        document.getElementById(`field-${fieldPath}`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        el.focus();
      }
    });
  }

  async function handleLoadSampleBond() {
    invalidateSampleBondRequests();
    invalidateValidationRequests();
    invalidateValuationRequests();
    const reqId = ++sampleBondReqSeqRef.current;
    const controller = new AbortController();
    sampleBondAbortRef.current = controller;

    setLoadingSampleBond(true);
    setApiError(null);
    setFieldErrors({});
    setValidationResult(null);
    setValuationResult(null);
    try {
      const fix = await fetchFixtureById("bond_regular_usd_5y", controller.signal);
      if (reqId !== sampleBondReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setContractForm(mapTermsheetJsonToForm(fix.payload));
    } catch (err) {
      if (reqId !== sampleBondReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setApiError(
        err instanceof IndentureApiError
          ? err
          : new IndentureApiError("Failed to load sample bond fixture.", 0, "NETWORK_ERROR", [])
      );
    } finally {
      if (reqId === sampleBondReqSeqRef.current) {
        setLoadingSampleBond(false);
      }
    }
  }

  async function handleLoadSampleMarket() {
    invalidateSampleMarketRequests();
    invalidateValuationRequests();
    const reqId = ++sampleMarketReqSeqRef.current;
    const controller = new AbortController();
    sampleMarketAbortRef.current = controller;

    setLoadingSampleMarket(true);
    setApiError(null);
    setFieldErrors({});
    setValuationResult(null);
    try {
      const [mktFix, polFix] = await Promise.all([
        fetchFixtureById("market_regular_usd_yield", controller.signal),
        fetchFixtureById("policy_explicit_market", controller.signal),
      ]);
      if (reqId !== sampleMarketReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setMarketForm(
        mapMarketPolicyJsonToForm(
          mktFix.payload,
          polFix.payload,
          "2026-03-10T10:30:00+00:00"
        )
      );
      setIncludeArsc(true);
    } catch (err) {
      if (reqId !== sampleMarketReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setApiError(
        err instanceof IndentureApiError
          ? err
          : new IndentureApiError("Failed to load sample market fixture.", 0, "NETWORK_ERROR", [])
      );
    } finally {
      if (reqId === sampleMarketReqSeqRef.current) {
        setLoadingSampleMarket(false);
      }
    }
  }

  async function handleValidateContract() {
    invalidateValidationRequests();
    invalidateValuationRequests();
    const reqId = ++validationReqSeqRef.current;
    const controller = new AbortController();
    validationAbortRef.current = controller;

    setValidating(true);
    setApiError(null);
    setFieldErrors({});
    setValidationResult(null);
    setValuationResult(null);
    try {
      const payload = buildTermSheetPayload(contractForm);
      const res = await validateTermSheet(payload, controller.signal);
      if (reqId !== validationReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setValidationResult(res);
      if (res.status === "INVALID") {
        setFieldErrors(mapErrorsToFields(res.errors));
        setAdvancedOpen(true);
      }
    } catch (err) {
      if (reqId !== validationReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) {
        setApiError(err);
        setFieldErrors(mapErrorsToFields(err.details));
      }
    } finally {
      if (reqId === validationReqSeqRef.current) {
        setValidating(false);
      }
    }
  }

  async function handleCalculateValuation() {
    invalidateValuationRequests();
    const reqId = ++valuationReqSeqRef.current;
    const controller = new AbortController();
    valuationAbortRef.current = controller;

    setCalculating(true);
    setApiError(null);
    setFieldErrors({});
    setValuationResult(null);
    try {
      const termsheet = buildTermSheetPayload(contractForm);
      const { market, policy, as_of } = buildMarketAndPolicyPayload(contractForm, marketForm);
      const res = await priceValuation(
        {
          termsheet,
          market,
          as_of,
          policy,
          include_arsc: marketForm.data_type === "YIELD" ? includeArsc : false,
          include_risk: includeRisk,
        },
        controller.signal
      );
      if (reqId !== valuationReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      setValuationResult(res);
      setValidationResult({
        status: "VALID",
        instrument_id: res.instrument_id,
        convention_fingerprint: res.convention_fingerprint,
        canonical_contract: res.canonical_contract,
        provenance: null,
        warnings: res.warnings,
        errors: [],
      });
      try {
        const entry: SessionHistoryEntry = {
          instrumentId: res.instrument_id,
          timestampIso: as_of,
          quoteType: res.trust_gate.bound_data_type,
          dirtyPricePer100: res.valuation.dirty_price_per_100,
          cleanPricePer100: res.valuation.clean_price_per_100,
          calculationHash: res.receipt.calculation_hash,
        };
        const rawHist = window.sessionStorage.getItem("indenture.sessionHistory");
        const prev = rawHist ? (JSON.parse(rawHist) as SessionHistoryEntry[]) : [];
        window.sessionStorage.setItem(
          "indenture.sessionHistory",
          JSON.stringify([entry, ...prev.slice(0, 9)])
        );
      } catch {
        /* sessionStorage disabled */
      }
    } catch (err) {
      if (reqId !== valuationReqSeqRef.current || controller.signal.aborted) {
        return;
      }
      if (err instanceof IndentureApiError) {
        setApiError(err);
        setFieldErrors(mapErrorsToFields(err.details));
        setAdvancedOpen(true);
      }
    } finally {
      if (reqId === valuationReqSeqRef.current) {
        setCalculating(false);
      }
    }
  }

  function handleConfirmReset() {
    invalidateSampleBondRequests();
    invalidateSampleMarketRequests();
    invalidateValidationRequests();
    invalidateValuationRequests();
    setContractForm(EMPTY_CONTRACT_FORM);
    setMarketForm(EMPTY_MARKET_FORM);
    setValidationResult(null);
    setValuationResult(null);
    setApiError(null);
    setFieldErrors({});
    setIncludeRisk(true);
    setIncludeArsc(false);
    setAdvancedOpen(false);
  }

  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Bond Pricing" },
        ]}
        title="Bond Pricing & Valuation Evidence"
        description="Complete 5-step convention-explicit bond valuation executed entirely by the Python Decimal engine."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              value={validationResult ? validationResult.status : "STEP 1"}
              label={validationResult ? `Contract: ${validationResult.status}` : "Contract Unvalidated"}
              tone={validationResult ? undefined : "neutral"}
            />
            {valuationResult && (
              <StatusBadge value="SUCCEEDED" label="Valuation Ready" />
            )}
          </div>
        }
      />

      <ContractForm
        form={contractForm}
        onChange={(updater) => {
          invalidateSampleBondRequests();
          invalidateValidationRequests();
          invalidateValuationRequests();
          setContractForm(updater);
          setValidationResult(null);
          setValuationResult(null);
          setApiError(null);
          setFieldErrors({});
        }}
        onLoadSample={handleLoadSampleBond}
        onRequestReset={() => setResetDialogOpen(true)}
        onValidate={handleValidateContract}
        loadingSample={loadingSampleBond}
        validating={validating}
        validationResult={validationResult}
        fieldErrors={fieldErrors}
        onFocusField={focusFieldByPath}
        advancedOpen={advancedOpen}
        onAdvancedOpenChange={setAdvancedOpen}
      />

      <MarketSnapshotForm
        market={marketForm}
        onChange={(updater) => {
          invalidateSampleMarketRequests();
          invalidateValuationRequests();
          setMarketForm(updater);
          setValuationResult(null);
          setApiError(null);
          setFieldErrors({});
        }}
        onLoadSampleMarket={handleLoadSampleMarket}
        loadingSample={loadingSampleMarket}
        includeRisk={includeRisk}
        onIncludeRiskChange={(checked) => {
          invalidateValuationRequests();
          setIncludeRisk(checked);
          setValuationResult(null);
        }}
        includeArsc={includeArsc}
        onIncludeArscChange={(checked) => {
          invalidateValuationRequests();
          setIncludeArsc(checked);
          setValuationResult(null);
        }}
        onCalculate={handleCalculateValuation}
        calculating={calculating}
        fieldErrors={fieldErrors}
      />

      {calculating && <LoadingState label="Executing Python Decimal pricing, risk, ARSC, and receipt pipeline..." />}

      {apiError && !calculating && (
        <ErrorBanner
          title="Valuation Request Rejected"
          errorCategory={apiError.errorCategory}
          errors={apiError.details}
          onSelectField={focusFieldByPath}
        />
      )}

      {valuationResult && !calculating && <ValuationResults result={valuationResult} />}

      <ConfirmationDialog
        open={resetDialogOpen}
        onOpenChange={setResetDialogOpen}
        title="Reset Bond Contract & Valuation Inputs?"
        description="This clears all entered contract terms, market snapshot values, and displayed valuation results without altering any downloaded receipt files."
        confirmLabel="Clear Form"
        destructive
        onConfirm={handleConfirmReset}
      />
    </div>
  );
}
