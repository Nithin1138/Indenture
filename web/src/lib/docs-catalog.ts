export interface CanonicalDocEntry {
  slug: string;
  title: string;
  repoPath: string;
  summary: string;
  openApiHref?: string;
}

export const GITHUB_REPO_BLOB_BASE = "https://github.com/Nithin1138/Indenture/blob/main";

export const CANONICAL_DOCS: CanonicalDocEntry[] = [
  {
    slug: "scope",
    title: "Product Scope & Limitations",
    repoPath: "docs/product/SCOPE_AND_LIMITATIONS.md",
    summary:
      "Release 1 strictly supports fixed-rate bullet and zero-coupon bonds under cum-coupon pricing. Ex-coupon, FRNs, embedded options, and live feeds are excluded.",
  },
  {
    slug: "conventions",
    title: "Financial Conventions Matrix",
    repoPath: "docs/financial-model/CONVENTION_MATRIX.md",
    summary:
      "Authoritative matrix across 30/360 US NASD, 30E/360 Eurobond, ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, EOM rolling, stub modes, and business-day calendars.",
  },
  {
    slug: "math-spec",
    title: "Mathematical Specification",
    repoPath: "docs/financial-model/MATHEMATICAL_SPECIFICATION.md",
    summary:
      "Nominal periodic compounding, safeguarded Newton-bisection solver, analytical duration/convexity/DV01, outward-rounded ARSC intervals, and demand elasticity math.",
  },
  {
    slug: "verification",
    title: "Verification Methodology & Fault Injection",
    repoPath: "docs/verification/VERIFICATION_AND_FAULT_INJECTION.md",
    summary:
      "System invariants INV-01..INV-12, independent Fraction/500-digit differential checks, SHA-256 stage receipts, replay guarantees, and 14/14 injected defect detection.",
  },
  {
    slug: "research",
    title: "Research Methodology & Limitations",
    repoPath: "docs/research/README.md",
    summary:
      "Seeded Convention-to-Demand (C2D), ARSC precision escalation, Mode A/Mode B demand separation, synthetic negatives, and ablation experiment design.",
  },
  {
    slug: "api-reference",
    title: "API & CLI Reference",
    repoPath: "docs/api/README.md",
    summary:
      "REST endpoints (/api/v1/*), strict ASCII decimal wire rules, structured error categories, bounded synchronous batch limits, and full CLI subcommands.",
    openApiHref: "/docs",
  },
  {
    slug: "user-guide",
    title: "User Guide, CLI & Container Execution",
    repoPath: "docs/user-guide/README.md",
    summary:
      "Offline setup from uv.lock, CLI showcase (make run), local FastAPI + Next.js workbench launch, and non-root digest-pinned Docker execution (make docker-test).",
  },
];

export function findCanonicalDoc(slug: string): CanonicalDocEntry | undefined {
  return CANONICAL_DOCS.find((entry) => entry.slug === slug);
}
