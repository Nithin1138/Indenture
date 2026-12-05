import fs from "node:fs";
import path from "node:path";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { CANONICAL_DOCS, findCanonicalDoc, GITHUB_REPO_BLOB_BASE } from "@/lib/docs-catalog";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";

export function generateStaticParams() {
  return CANONICAL_DOCS.map((doc) => ({ slug: doc.slug }));
}

export default async function CanonicalDocViewerPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const doc = findCanonicalDoc(slug);
  if (!doc) {
    notFound();
  }

  const absPath = path.resolve(process.cwd(), "..", doc.repoPath);
  const content = fs.existsSync(absPath)
    ? fs.readFileSync(absPath, "utf-8")
    : `Canonical document file ${doc.repoPath} is available in the repository root.`;

  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Documentation", href: "/workspace/docs" },
          { label: doc.title },
        ]}
        title={doc.title}
        description={doc.summary}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge value="CANONICAL" tone="neutral" />
            <a
              href={`${GITHUB_REPO_BLOB_BASE}/${doc.repoPath}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-9 items-center gap-1.5 rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] px-3.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
            >
              <span>View on GitHub</span>
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          </div>
        }
      />

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Canonical Repository Document</CardTitle>
            <CardDescription className="font-mono text-xs">{doc.repoPath}</CardDescription>
          </div>
          <Link
            href="/workspace/docs"
            className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>All Documentation</span>
          </Link>
        </CardHeader>
        <CardContent>
          <pre className="whitespace-pre-wrap break-words rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] p-4 font-mono text-xs leading-6 text-[var(--text-primary)] overflow-x-auto">
            {content}
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}
