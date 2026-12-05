import { PageHeader } from "@/components/ui/page-header";
import { BatchWorkspace } from "@/components/batch/batch-workspace";

export default function BatchValuationPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Batch Valuation" },
        ]}
        title="Batch Valuation"
        description="Execute multi-instrument manifests deterministically with strict per-item error isolation and INV-11 sequential/process-pool parity."
      />
      <BatchWorkspace />
    </div>
  );
}
