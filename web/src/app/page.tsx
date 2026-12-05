import Link from "next/link";
import { ArrowRight, BookOpen, Calculator, CheckCircle2, Layers, ShieldCheck } from "lucide-react";
import { LandingPreview } from "@/components/layout/landing-preview";
import { ThemeToggle } from "@/components/theme/theme-provider";
import { StatusBadge } from "@/components/ui/status-badge";

const CORE_CAPABILITIES = [
  {
    title: "Convention-Aware Valuation",
    description:
      "Explicit term-sheet compilation covering fixed-rate bullets, zero-coupon bonds, six verified day-count fractions, EOM/stub schedules, and strict market-data trust gates.",
    icon: Calculator,
  },
  {
    title: "Explainable Cash Flows & Risk",
    description:
      "Full period-by-period coupon/principal accrual, discount factor decomposition, Macaulay/modified duration, convexity, and central-difference DV01 verification.",
    icon: Layers,
  },
  {
    title: "ARSC Numerical Verification",
    description:
      "Forward periodic yield-to-price outward interval enclosure (50 to 256 digits) certifying whether binary rounding ambiguity affects quoted price ticks.",
    icon: CheckCircle2,
  },
  {
    title: "Separated Demand Intelligence",
    description:
      "Strictly isolated observed price/quantity elasticity (arc & gated log-log OLS) vs. nonlinear pricing-kernel order-book curves and uniform/discriminatory auctions.",
    icon: ArrowRight,
  },
  {
    title: "SHA-256 Receipts & Replay",
    description:
      "Every valuation issues an immutable canonical evidence receipt whose stage digests and full calculation pipeline can be deterministically replayed and audited.",
    icon: ShieldCheck,
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Sticky Top Header */}
      <header className="sticky top-0 z-40 h-14 border-b border-[var(--border-default)] bg-[var(--bg-surface)]">
        <div className="max-w-[1200px] h-full mx-auto px-4 sm:px-6 flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-2.5 text-sm font-semibold tracking-tight">
            <span className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-[var(--accent-primary)] text-[11px] font-bold text-[var(--text-inverse)] tabular-nums-mono">
              IN
            </span>
            <span>INDENTURE</span>
          </Link>

          <nav aria-label="Primary navigation" className="hidden md:flex items-center gap-6 text-sm text-[var(--text-secondary)]">
            <a href="#product" className="hover:text-[var(--text-primary)]">
              Product
            </a>
            <a href="#capabilities" className="hover:text-[var(--text-primary)]">
              Capabilities
            </a>
            <a href="#research" className="hover:text-[var(--text-primary)]">
              Research
            </a>
            <Link href="/workspace/docs" className="hover:text-[var(--text-primary)]">
              Documentation
            </Link>
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            <Link
              href="/workspace/docs"
              className="md:hidden text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Docs
            </Link>
            <ThemeToggle compact />
            <Link
              href="/workspace"
              aria-label="Open Valuation Workspace"
              className="inline-flex h-9 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-3 sm:px-4 text-xs sm:text-sm font-medium text-[var(--text-inverse)] hover:bg-[var(--accent-primary-hover)] transition-colors whitespace-nowrap"
            >
              <span className="sm:hidden">Workspace</span>
              <span className="hidden sm:inline">Open Valuation Workspace</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main id="main-content" className="flex-1">
        {/* Hero Section */}
        <section
          id="product"
          className="scroll-mt-16 min-h-[calc(100svh-3.5rem)] flex items-center border-b border-[var(--border-default)] bg-[var(--bg-surface)] py-12 lg:py-16"
        >
          <div className="w-full max-w-[1200px] mx-auto px-4 sm:px-6 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            <div className="lg:col-span-6 space-y-5">
              <StatusBadge value="RELEASE 1 ENGINE" label="DETERMINISTIC PYTHON DECIMAL CORE" tone="neutral" />
              <h1 className="text-3xl sm:text-4xl font-semibold tracking-[-0.02em] leading-tight text-[var(--text-primary)]">
                Convention-Aware Bond Valuation &amp; Demand Intelligence
              </h1>
              <p className="text-base font-medium text-[var(--accent-primary-ink)]">
                Every valuation explained. Every convention explicit. Every result reproducible.
              </p>
              <p className="text-sm sm:text-base leading-6 text-[var(--text-secondary)]">
                Indenture eliminates silent day-count defaults, binary floating-point rounding drift,
                and opaque price outputs across fixed-rate bullet and zero-coupon bonds. Every API
                response maps directly to a deterministic Python Decimal kernel and an auditable
                SHA-256 valuation receipt.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link
                  href="/workspace"
                  className="inline-flex h-11 items-center gap-2 rounded-[6px] bg-[var(--accent-primary)] px-5 text-sm font-medium text-[var(--text-inverse)] hover:bg-[var(--accent-primary-hover)] transition-colors"
                >
                  <span>Open Valuation Workspace</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link
                  href="/workspace/docs"
                  className="inline-flex h-11 items-center gap-2 rounded-[6px] border border-[var(--border-control)] bg-[var(--bg-surface)] px-5 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors"
                >
                  <BookOpen className="h-4 w-4" aria-hidden="true" />
                  <span>Explore Methodology</span>
                </Link>
              </div>
            </div>

            <div className="lg:col-span-6">
              <LandingPreview />
            </div>
          </div>
        </section>

        {/* Core Capabilities */}
        <section id="capabilities" className="scroll-mt-16 py-16 lg:py-24 border-b border-[var(--border-default)] bg-[var(--bg-canvas)]">
          <div className="max-w-[1200px] mx-auto px-4 sm:px-6">
            <div className="max-w-2xl mb-10">
              <h2 className="text-xl sm:text-2xl font-semibold text-[var(--text-primary)]">
                Core Institutional Capabilities
              </h2>
              <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
                Focused explicitly on verifiable Release 1 scope — no unverified instruments or
                simulated live market telemetry.
              </p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-6 gap-5">
              {CORE_CAPABILITIES.map((cap, idx) => {
                const Icon = cap.icon;
                const spanClass =
                  idx < 3
                    ? "lg:col-span-2"
                    : "lg:col-span-3 md:last:col-span-2 lg:last:col-span-3";
                return (
                  <div
                    key={cap.title}
                    className={`rounded-[8px] border border-[var(--border-default)] bg-[var(--bg-surface)] p-5 space-y-2.5 ${spanClass}`}
                  >
                    <div className="inline-flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--accent-primary-tint)] text-[var(--accent-primary-ink)]">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                    </div>
                    <h3 className="text-[15px] font-semibold text-[var(--text-primary)]">
                      {cap.title}
                    </h3>
                    <p className="text-xs leading-5 text-[var(--text-secondary)]">
                      {cap.description}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Architecture & Honest Research Summary */}
        <section id="research" className="scroll-mt-16 py-16 lg:py-24 bg-[var(--bg-surface)]">
          <div className="max-w-[1200px] mx-auto px-4 sm:px-6 grid grid-cols-1 lg:grid-cols-2 gap-8">
            <div className="space-y-3">
              <h2 className="text-xl font-semibold text-[var(--text-primary)]">
                Four-Layer Acyclic Architecture
              </h2>
              <p className="text-sm leading-6 text-[var(--text-secondary)]">
                Core domain, conventions, schedules, Decimal numerics, cash flows, pricing, risk,
                and demand engines are strictly isolated from FastAPI HTTP adapters, file I/O, and
                React rendering — guarded automatically by AST layering regression tests.
              </p>
              <ol className="space-y-2 text-xs text-[var(--text-primary)] pt-1">
                <li className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5">
                  <strong className="font-semibold">Layer 1 · Contracts &amp; Numerics:</strong>{" "}
                  Strict JSON boundary schemas, SHA-256 fingerprints, 6 day-count conventions, outward intervals.
                </li>
                <li className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5">
                  <strong className="font-semibold">Layer 2 · Valuation, Trust Gate &amp; Demand:</strong>{" "}
                  Periodic pricer, safeguarded yield solver, central-difference risk, Mode A/B demand.
                </li>
                <li className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5">
                  <strong className="font-semibold">Layer 3 · Receipts, Replay &amp; Research:</strong>{" "}
                  Evidence generation, deterministic stage replay, C2D studies, process-pool batching.
                </li>
                <li className="rounded-[6px] border border-[var(--border-default)] bg-[var(--bg-canvas)] px-3.5 py-2.5">
                  <strong className="font-semibold">Layer 4 · CLI &amp; FastAPI Workbench:</strong>{" "}
                  ASCII Decimal wire contracts serving this Next.js institutional interface.
                </li>
              </ol>
            </div>

            <div className="space-y-3">
              <h2 className="text-xl font-semibold text-[var(--text-primary)]">
                Research Scope &amp; Honest Limitations
              </h2>
              <p className="text-sm leading-6 text-[var(--text-secondary)]">
                Seeded Convention-to-Demand (C2D), ARSC precision escalation, demand-recovery, and
                fault-injection experiments measure sensitivity quantitatively without fabricating
                empirical claims.
              </p>
              <div className="rounded-[8px] border border-[var(--status-warning-border)] bg-[var(--status-warning-bg)] p-4 text-xs leading-5 text-[var(--status-warning-ink)] space-y-2">
                <p className="font-semibold uppercase tracking-wide">Documented Boundaries</p>
                <p>
                  <strong>Out-of-scope instruments:</strong> Callables, putables, floating-rate
                  notes, ex-coupon windows, inflation linkers, and multi-currency curves are
                  explicitly rejected.
                </p>
                <p>
                  <strong>Negative demand findings:</strong> Under narrow-range noisy price series
                  (<code>isoelastic_noisy_narrow</code>), log-log OLS elasticity breaks down cleanly
                  instead of masking weak identification; concentrated sparse whale order books
                  produce discrete step cliffs that diverge from smooth demand assumptions.
                </p>
              </div>
              <div className="pt-2 flex flex-wrap gap-3 text-xs font-semibold">
                <Link href="/workspace/docs" className="text-[var(--accent-primary-ink)] hover:underline">
                  Read Technical Documentation -&gt;
                </Link>
                <Link href="/workspace" className="text-[var(--accent-secondary-ink)] hover:underline">
                  Enter Workbench -&gt;
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[var(--border-default)] bg-[var(--bg-canvas)] py-6 text-xs text-[var(--text-muted)]">
        <div className="max-w-[1200px] mx-auto px-4 sm:px-6 flex flex-wrap items-center justify-between gap-3">
          <span>Indenture · Convention-Aware Bond Pricing &amp; Demand Intelligence</span>
          <div className="flex items-center gap-4">
            <Link href="/workspace" className="hover:text-[var(--text-primary)]">
              Overview Workspace
            </Link>
            <Link href="/workspace/docs" className="hover:text-[var(--text-primary)]">
              Documentation
            </Link>
            <a href="/docs" className="hover:text-[var(--text-primary)]">
              OpenAPI Reference
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
