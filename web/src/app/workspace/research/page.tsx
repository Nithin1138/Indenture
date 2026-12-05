import { PageHeader } from "@/components/ui/page-header";
import { ResearchWorkspace } from "@/components/research/research-workspace";

export default function ResearchLabPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Research Lab" },
        ]}
        title="Research Lab & Performance Telemetry"
        description="Inspect reproducible Convention-to-Demand propagation, ARSC precision scaling, demand-recovery limitations, safeguard ablations, and measured host scaling benchmarks."
      />
      <ResearchWorkspace />
    </div>
  );
}
