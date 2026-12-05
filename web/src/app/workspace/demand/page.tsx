import { ScheduledPhaseView } from "@/components/layout/scheduled-phase-view";

export default function DemandIntelligencePage() {
  return (
    <ScheduledPhaseView
      title="Demand Intelligence"
      description="Strictly separated Mode A observed price/quantity elasticity and Mode B nonlinear order-book curve & auction clearing."
      phaseLabel="PHASE 5"
      apiEndpoint="POST /api/v1/demand/observed & POST /api/v1/demand/orderbook"
      cliCommand="indenture demand observed --input ... / indenture demand orderbook --termsheet ... --input ..."
    />
  );
}
