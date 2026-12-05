import { PageHeader } from "@/components/ui/page-header";
import { VerifyWorkspace } from "@/components/verify/verify-workspace";

export default function VerifyReplayPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Verification & Replay" },
        ]}
        title="Receipt Verification & Deterministic Replay"
        description="Compare fast SHA-256 payload/stage integrity checks against full end-to-end deterministic recalculation in the Python engine."
      />
      <VerifyWorkspace />
    </div>
  );
}
