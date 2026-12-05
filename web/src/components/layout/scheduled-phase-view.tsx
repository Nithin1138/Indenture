import Link from "next/link";
import { ArrowLeft, BookOpen } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";

export function ScheduledPhaseView({
  title,
  description,
  phaseLabel,
  apiEndpoint,
  cliCommand,
}: {
  title: string;
  description: string;
  phaseLabel: string;
  apiEndpoint: string;
  cliCommand: string;
}) {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[{ label: "Workspace", href: "/workspace" }, { label: title }]}
        title={title}
        description={description}
        actions={
          <Link
            href="/workspace"
            className="inline-flex h-9 items-center gap-1.5 rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] px-4 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Back to Overview</span>
          </Link>
        }
      />

      <Card>
        <CardHeader>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>{title} Interactive Interface</CardTitle>
              <StatusBadge value={phaseLabel} tone="neutral" />
            </div>
            <CardDescription>
              Backend HTTP and CLI endpoints are active and tested; interactive UI is scheduled in {phaseLabel}.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-4 text-xs leading-5 text-[var(--text-secondary)]">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3.5">
              <p className="font-semibold text-[var(--text-primary)]">Active FastAPI Endpoint</p>
              <code className="mt-1.5 block font-mono text-[var(--accent-primary)]">
                {apiEndpoint}
              </code>
            </div>
            <div className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-3.5">
              <p className="font-semibold text-[var(--text-primary)]">Active CLI Command</p>
              <code className="mt-1.5 block font-mono text-[var(--text-primary)]">
                {cliCommand}
              </code>
            </div>
          </div>
          <div className="flex items-center gap-4 pt-1">
            <Link
              href="/workspace/docs"
              className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent-primary)] hover:underline"
            >
              <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
              <span>View API &amp; Methodology Reference</span>
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
