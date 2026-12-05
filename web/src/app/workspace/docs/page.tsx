import Link from "next/link";
import { ArrowRight, ExternalLink, FileText } from "lucide-react";
import { CANONICAL_DOCS, GITHUB_REPO_BLOB_BASE } from "@/lib/docs-catalog";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";

export default function DocumentationPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Documentation" },
        ]}
        title="Documentation & Technical Reference"
        description="Direct in-app reader and canonical repository links backed by authoritative Markdown documentation and live OpenAPI introspection."
        actions={
          <a
            href="/docs"
            className="inline-flex h-9 items-center gap-1.5 rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] px-4 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
          >
            <span>Open Swagger /docs</span>
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {CANONICAL_DOCS.map((doc) => (
          <Card key={doc.slug} className="min-w-0">
            <CardHeader>
              <div className="min-w-0">
                <CardTitle>{doc.title}</CardTitle>
                <CardDescription className="font-mono text-[11px] break-all">
                  <Link
                    href={`/workspace/docs/${doc.slug}`}
                    className="text-[var(--accent-primary-ink)] hover:underline"
                  >
                    {doc.repoPath}
                  </Link>
                </CardDescription>
              </div>
              <StatusBadge value="CANONICAL" tone="neutral" />
            </CardHeader>
            <CardContent className="text-xs leading-5 text-[var(--text-secondary)] space-y-3">
              <p>{doc.summary}</p>
              <div className="flex flex-wrap items-center gap-4 pt-1">
                <Link
                  href={`/workspace/docs/${doc.slug}`}
                  className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent-primary-ink)] hover:underline"
                >
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Read Canonical Document</span>
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
                <a
                  href={`${GITHUB_REPO_BLOB_BASE}/${doc.repoPath}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:underline"
                >
                  <span>GitHub Source</span>
                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                </a>
                {doc.openApiHref && (
                  <a
                    href={doc.openApiHref}
                    className="inline-flex items-center gap-1 font-semibold text-[var(--accent-secondary-ink)] hover:underline"
                  >
                    <span>Open Interactive OpenAPI Explorer</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="text-xs text-[var(--text-muted)]">
        <Link href="/workspace" className="text-[var(--accent-primary-ink)] font-medium hover:underline">
          &lt;- Return to Overview Workspace
        </Link>
      </div>
    </div>
  );
}
