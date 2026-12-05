import Link from "next/link";
import { ExternalLink } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { StatusBadge } from "@/components/ui/status-badge";

const DOC_SECTIONS = [
  {
    title: "Supported Instrument Scope & Limitations",
    source: "docs/product/SCOPE_AND_LIMITATIONS.md",
    summary:
      "Release 1 strictly supports fixed-rate bullet and zero-coupon bonds under cum-coupon pricing. Ex-coupon, FRNs, embedded options, and live feeds are out of scope.",
  },
  {
    title: "Financial Conventions Matrix",
    source: "docs/financial-model/CONVENTION_MATRIX.md",
    summary:
      "Formal rules across 30/360 US NASD, 30E/360 Eurobond, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, EOM rolling, stub modes, and calendars.",
  },
  {
    title: "Mathematical Specification",
    source: "docs/financial-model/MATHEMATICAL_SPECIFICATION.md",
    summary:
      "Nominal periodic compounding, safeguarded Newton-bisection root solver, analytical duration/convexity/DV01 formulas, and outward-rounded ARSC interval bounds.",
  },
  {
    title: "API & OpenAPI Reference",
    source: "docs/api/README.md · Live /docs",
    summary:
      "REST endpoints (/api/v1/*), ASCII Decimal wire serialization rules, structured ErrorDetail categories, batch HTTP bounds, and CLI commands.",
    href: "/docs",
  },
  {
    title: "Verification, Receipts & Fault Injection",
    source: "docs/verification/VERIFICATION_AND_FAULT_INJECTION.md",
    summary:
      "System invariants INV-01..INV-12, independent Fraction differential oracles, SHA-256 stage receipts, replay guarantees, and 14/14 injected defect detections.",
  },
  {
    title: "Demand Methodology & Honest Research Limitations",
    source: "docs/research/README.md · reports/EXPERIMENT_RESULTS.md",
    summary:
      "Strictly separated Mode A observed elasticity vs Mode B order-book pricing-kernel demand curves, including noisy-narrow OLS and concentrated-whale failure boundaries.",
  },
];

export default function DocumentationPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        breadcrumbs={[
          { label: "Workspace", href: "/workspace" },
          { label: "Documentation" },
        ]}
        title="Documentation & Technical Reference"
        description="Authoritative single-source specifications backed directly by repository markdown docs and live OpenAPI introspection."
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
        {DOC_SECTIONS.map((doc) => (
          <Card key={doc.title} className="min-w-0">
            <CardHeader>
              <div className="min-w-0">
                <CardTitle>{doc.title}</CardTitle>
                <CardDescription className="font-mono text-[11px] break-all">{doc.source}</CardDescription>
              </div>
              <StatusBadge value="CANONICAL" tone="neutral" />
            </CardHeader>
            <CardContent className="text-xs leading-5 text-[var(--text-secondary)] space-y-3">
              <p>{doc.summary}</p>
              {doc.href && (
                <div>
                  <a
                    href={doc.href}
                    className="inline-flex items-center gap-1 font-semibold text-[var(--accent-primary)] hover:underline"
                  >
                    <span>Open Interactive OpenAPI Explorer</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="text-xs text-[var(--text-muted)]">
        <Link href="/workspace" className="text-[var(--accent-primary)] font-medium hover:underline">
          &lt;- Return to Overview Workspace
        </Link>
      </div>
    </div>
  );
}
