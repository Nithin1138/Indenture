# Indenture — Visual Design System Specification

> **Status:** Web Phase 1 Design Specification (tokens, typography, tables, charts, responsive rules, and accessibility standards; UI implementation begins in Web Phase 3).

---

## 1. Visual Direction & Product Principles

Indenture is built for institutional fixed-income analysts, financial engineers, and technical evaluators who need verifiable precision, zero hidden assumptions, and auditable provenance.

- **Light-First Institutional Chrome:** Warm off-white canvas (`#F6F7F9`), crisp `#FFFFFF` working surfaces, deep ink typography (`#172033`), muted hairline dividers (`#E4E7EC`), and restrained navy (`#244B73`) + deep teal (`#1F6361` / `#2C7A78`) functional accents.
- **Deliberate Hierarchy:** Maximum one primary decision per screen structured across three layers: **(1) Valuation / Decision Summary -> (2) Analytical & Convention Context -> (3) Audit Evidence / Cash-Flow Table**.
- **Anti-Patterns Explicitly Forbidden:**
  - No neon gradients, glassmorphism, floating decorative icons, or oversized display typography.
  - No repetitive decorative metric grids, fake portfolio balances, fake trading volume, or simulated live feeds.
  - No smooth splines fitted across discrete stepwise order-book quantities.
  - No client-side floating-point pricing, yield solving, or rounding overrides.

---

## 2. Verified Design Tokens & WCAG Contrast Audit

Base tokens live cleanly in [`docs/design/tokens.json`](tokens.json) and map directly to CSS custom properties and Tailwind configuration in Phase 3.

### 2.1 Color Palette & Computed WCAG 2.1 Contrast Ratios

Every foreground/background pair below was programmatically verified against WCAG 2.1 AA (`>= 4.5:1` normal text, `>= 3.0:1` UI graphics & borders):

| Token | Hex | Role | Contrast Check | Target |
|---|---|---|---|---|
| `--bg-canvas` | `#F6F7F9` | Global workspace background | — | Canvas |
| `--bg-surface` | `#FFFFFF` | Working cards, tables, forms | — | Surface |
| `--bg-subtle` | `#EEF1F5` | Collapsible technical wells & table footers | — | Well |
| `--text-primary` | `#172033` | Primary headings, numbers, body ink | `16.27:1` on `#FFFFFF` / `15.18:1` on `#F6F7F9` | AA/AAA |
| `--text-secondary` | `#525D70` | Secondary body copy, table column labels | `6.65:1` on `#FFFFFF` / `6.20:1` on `#F6F7F9` | AA |
| `--text-muted` | `#667085` | Supporting helper captions (`>= 12px` AA) | `4.97:1` on `#FFFFFF` / `4.64:1` on `#F6F7F9` | AA |
| `--accent-primary` | `#244B73` | Primary CTAs, active nav indicator, focus ring | `9.02:1` white-on-navy & navy-on-white | AA/AAA |
| `--accent-secondary` | `#1F6361` | Interactive links, secondary technical highlights | `6.96:1` on `#FFFFFF` (graphic stroke `#2C7A78` `5.05:1`) | AA |
| `--border-default` | `#E4E7EC` | Structural hairline dividers & table row rules | `1.24:1` (structural separator) | Layout |
| `--border-control` | `#8A94A6` | Input/select/checkbox interactive boundaries | `3.06:1` on `#FFFFFF` | WCAG 1.4.11 |
| `--status-success-ink` | `#116B49` | `VALID`, `ACCEPT`, `VERIFIED`, `STABLE`, `PASS` | `6.52:1` on `#FFFFFF` / `6.18:1` on `#ECFDF3` (`#16845B` graphics `4.68:1`) | AA |
| `--status-warning-ink` | `#8A4F09` | `WARN`, `ROUNDING_UNRESOLVED`, synthetic warnings | `6.10:1` on `#FEF6E7` / `6.01:1` (`#92540A`) on `#FFFFFF` (`#B7791F` stroke `3.64:1` >= `3:1` graphics only) | AA *(Refined from `#B7791F` text which fails AA at `3.64:1`)* |
| `--status-error-ink` | `#B42331` | `INVALID`, `REJECT`, `MISMATCH`, `FAILED` | `5.96:1` on `#FEF2F3` (`#C43D4B` graphics `5.10:1`) | AA |
| `--status-neutral-ink` | `#475467` | Provenance & informational metadata tags | `>= 5.8:1` on `#F2F4F7` | AA |

> **Rule:** Never communicate semantic status by color alone. Every badge pairs **distinct status icon + uppercase concise code label + background tint + border**.

---

## 3. Typography & Financial Number Rules

| Style Role | Font Family | Size / Line Height | Weight | Usage Rules |
|---|---|---|---|---|
| Page Title | `Inter` | `24px / 32px` | `600` | One per view (`h1`), crisp letter-spacing `-0.015em` |
| Section Heading | `Inter` | `18px / 24px` | `600` | Major analytical region (`h2`), paired with concise subtitle |
| Subsection / Card Title | `Inter` | `15px / 22px` | `600` | Logical grouping (`h3`) |
| Body / Helper Copy | `Inter` | `14px / 20px` (`12–13px` hints) | `400` | Explanations, scope disclaimers, validation guidance |
| Dense Table Header | `Inter` | `12px / 16px` | `600` | Sticky header, explicit unit label (`(USD)`, `(per 100)`) |
| Financial KPI Value | `IBM Plex Mono` (`tabular-nums`) | `22px / 28px` | `600` | Valuation price, yield, duration, DV01 |
| Financial Table Cell / Input | `IBM Plex Mono` (`tabular-nums lining-nums`) | `13px / 18px` | `400–500` | Right-aligned numeric columns; left-aligned dates & IDs |
| Identifiers / SHA-256 Digests | `IBM Plex Mono` | `12px / 18px` | `400` | Truncated with full copyable tooltip + copy button |

### Precision Preservation Contract

1. **Zero Client Arithmetic:** All prices, accrued interest, yields, fractions, discount factors, durations, convexities, DV01s, intervals, elasticities, and clearing prices originate as exact ASCII decimal strings from FastAPI.
2. **Exact Underlying Storage:** Render numeric values via helper `formatDisplayDecimal(rawString, unit)` that retains the raw backend string in `data-raw-decimal` and tooltips/copy actions, never rounding through IEEE-754 `Number` for storage or resubmission.
3. **Explicit Units Everywhere:** Every price specifies `per 100 face` vs `contractual currency`, every yield notes `decimal annual` or `% (derived label only)`, and risk metrics explicitly annotate sign (`DV01 per +1bp`, `-1bp`) and bump convention.

---

## 4. Spacing, Layout & Component Inventory

- **Spacing Scale:** `4px` base grid (`4, 8, 12, 16, 24, 32, 48px`). Section gaps `24px`–`32px`; form field gaps `16px`; table cell padding `10px 12px` (compact mode) / `12px 16px` (standard).
- **Elevation & Radius:** Strictly restrained (`border-radius: 6px` controls, `8px` containers, `1px solid #E4E7EC` border, minimal `0 1px 2px rgba(16, 24, 40, 0.04)` only on sticky headers/popovers). Do **not** wrap every section in a card — reserve containers for cohesive analytical boundaries.
- **Core Reusable Component Primitives (Built in Phase 3):**
  1. `Button` (`primary`, `secondary`, `ghost`, `destructive` + disabled loading lock to prevent double submits)
  2. `Input` / `DecimalInput` (monospace ASCII base-10 hint + explicit inline unit suffix + field error binding)
  3. `Select` & `DateInput` (explicit ISO `YYYY-MM-DD` / timezone-aware `YYYY-MM-DDTHH:MM:SS+00:00` guidance)
  4. `Tabs` (Radix keyboard-roving tabs — used specifically for Mode A vs Mode B separation and Research Lab sections)
  5. `Tooltip` & `TechnicalDisclosure` (`details`/`summary` or accessible accordion for formulas, ARSC semantics, and convention explanations)
  6. `StatusBadge` (`VALID`, `INVALID`, `ACCEPT`, `WARN`, `REJECT`, `STABLE`, `ROUNDING_UNRESOLVED`, `VERIFIED`, `MISMATCH`, `UNSUPPORTED_VERSION`, `EMPIRICAL`, `SYNTHETIC_EXPERIMENT`)
  7. `DataTable` (sticky header, sortable columns with `aria-sort`, right-aligned numerics, pagination/virtualization hook, `<768px` responsive card drawer / horizontal scroll wrapper)
  8. `EmptyState`, `LoadingState`, `ErrorBanner` (structured `ErrorDetail[]` list mapping clickable field jumps via `field_path`)
  9. `ChartFrame` (wraps SVG/Recharts plots with axes, units, explicit `<figcaption>`, and **"View as Data Table"** toggle)
  10. `ReceiptInspector` & `CopyDigestButton` (`calculation_hash`, `convention_fingerprint`, download `.json`)
  11. `ConfirmationDialog` (destructive reset / sample overwrite confirmation)
  12. `PageHeader`, `Breadcrumb`, `AppShellSidebar` (`<= 1280px` drawer collapse).

---

## 5. Responsive, Table & Chart Patterns

### 5.1 Responsive Breakpoints

- **`>= 1280px` (Primary Desktop Workbench):** Persistent `248px` left navigation + Fluid content (`max-w-[1360px]`) allowing split 2-column form/summary layouts.
- **`768px – 1279px` (Small Laptop / Tablet):** Collapsible top/drawer sidebar; split two-column inputs stack cleanly into single-column progression while wide financial tables gain sticky first column + crisp horizontal scroll shadows.
- **`< 768px` (Mobile):** Single-column layout, 44x44px minimum touch targets, condensed summary KPI strip (`2-up` grid), and responsive financial table strategy where dense multi-column cash-flow/order-book tables keep horizontal scroll with frozen period/ID column **or** expandable per-row detail drawer (never shrinking font size below `12px`).

### 5.2 Chart Rules

- **Cash-Flow Profile (Optional Secondary View on Page 3):** Discrete vertical bars separated cleanly into Coupon vs Principal components (`#244B73` vs `#2C7A78`).
- **Mode A Observed Demand (Page 5):** Distinct scatter dots for observations + dashed OLS fitted log-log curve (`price` x-axis or `quantity` labeled with exact basis), shaded confidence band only when regression actually computed standard errors, and prominent non-causality + weak-fit warnings.
- **Mode B Order-Book Curve (Page 5):** Strictly **stepwise (`step-after` / `step-before`)** polyline derived directly from API cumulative reservation levels (`#244B73`), with vertical/horizontal dashed marker at auction clearing cut-off price (when auction run). Never interpolate or smooth order-book steps.
- **Accessibility:** Every chart must support keyboard-focusable summary inspection or a sibling **Data Table** tab exposing the identical raw decimal strings.

---

## 6. Accessibility Bar (`WCAG 2.1 AA`)

1. **Landmarks & Skip Link:** `<header>`, `<nav aria-label="Workspace">`, `<main id="main-content">`, `<footer>`, plus visible-on-focus "Skip to main content" anchor.
2. **Focus Order & Visibility:** Global `:focus-visible` `2px solid #244B73` with `2px` offset; zero `outline: none` without replacement.
3. **Form Validation Announcements:** Bind `aria-invalid`, `aria-describedby` (pointing to field error message + remediation hint), and a top `role="alert"` / `aria-live="polite"` error summary linking directly to `field_path` inputs.
4. **Reduced Motion:** Wrap transitions cleanly inside `@media (prefers-reduced-motion: reduce)` (`transition-duration: 0.01ms !important`).
