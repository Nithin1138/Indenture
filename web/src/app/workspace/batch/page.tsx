import { ScheduledPhaseView } from "@/components/layout/scheduled-phase-view";

export default function BatchValuationPage() {
  return (
    <ScheduledPhaseView
      title="Batch Valuation"
      description="Deterministic sequential and process-pool batch execution with isolated per-item error diagnostics."
      phaseLabel="PHASE 7"
      apiEndpoint="POST /api/v1/valuations/batch"
      cliCommand="indenture batch --manifest ... --mode AUTO --workers 4"
    />
  );
}
