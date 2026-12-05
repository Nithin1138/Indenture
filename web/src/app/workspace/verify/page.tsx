import { ScheduledPhaseView } from "@/components/layout/scheduled-phase-view";

export default function VerifyReplayPage() {
  return (
    <ScheduledPhaseView
      title="Verification & Replay"
      description="SHA-256 receipt digest integrity inspection, deterministic full-pipeline replay, and stage-by-stage mismatch diagnostics."
      phaseLabel="PHASE 6"
      apiEndpoint="POST /api/v1/receipts/verify & POST /api/v1/receipts/replay"
      cliCommand="indenture replay --receipt ... [--trusted-digest sha256:...]"
    />
  );
}
