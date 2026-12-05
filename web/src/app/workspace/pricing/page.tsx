import { ScheduledPhaseView } from "@/components/layout/scheduled-phase-view";

export default function BondPricingPage() {
  return (
    <ScheduledPhaseView
      title="Bond Pricing"
      description="Five-step contract compilation, market trust validation, valuation summary, risk analytics, cash-flow explorer, ARSC verification, and evidence receipt export."
      phaseLabel="PHASE 4"
      apiEndpoint="POST /api/v1/termsheets/validate & POST /api/v1/valuations/price"
      cliCommand="indenture price --termsheet ... --market ... --policy ... --include-arsc --include-risk"
    />
  );
}
