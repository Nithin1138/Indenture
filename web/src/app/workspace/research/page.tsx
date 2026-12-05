import { ScheduledPhaseView } from "@/components/layout/scheduled-phase-view";

export default function ResearchLabPage() {
  return (
    <ScheduledPhaseView
      title="Research Lab"
      description="Reproducible C2D error propagation, ARSC precision scaling, demand recovery negatives, verification ablations, and performance benchmarks."
      phaseLabel="PHASE 7"
      apiEndpoint="POST /api/v1/research/run & GET /api/v1/research/benchmarks"
      cliCommand="indenture research run --out-dir experiments/output"
    />
  );
}
