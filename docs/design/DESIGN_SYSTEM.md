# Indenture — Visual Design System Specification

> **Status:** Implemented & Synchronized (`v1.1.0`; authoritative CSS runtime variables in [`web/src/styles/globals.css`](../../web/src/styles/globals.css) mirrored in [`docs/design/tokens.json`](tokens.json)).

---

## 1. Visual Direction & Product Principles

Indenture is built for institutional fixed-income analysts, financial engineers, and technical evaluators who need verifiable precision, zero hidden assumptions, and auditable provenance across both **Light Theme (default)** and **Dark Theme** modes.

- **Light Theme Chrome:** Clean `#FAFBFD` canvas, `#FFFFFF` surfaces, deep `#172033` typography, hairline dividers (`#E4E7EC`), and restrained navy (`#244B73`) + teal (`#1F6361` / `#2C7A78`) accents.
- **Dark Theme Chrome:** Obsidian navy `#0B111B` canvas, elevated `#111927` surfaces, `#F1F5F9` ink, `#233044` hairlines, navy fills (`#2C5F99`) with accessible bright ink accents (`#7DB4F0` / `#5EEAD4`), and persisted user toggle (`localStorage["indenture.theme"]`).
- **Deliberate Hierarchy:** Maximum one primary decision per screen structured across three layers: **(1) Valuation / Decision Summary -> (2) Analytical & Convention Context -> (3) Audit Evidence / Cash-Flow Table**.
- **Anti-Patterns Explicitly Forbidden:**
  - No neon gradients, glassmorphism, floating decorative icons, or oversized display typography.
  - No repetitive decorative metric grids, fake portfolio balances, fake trading volume, or simulated live feeds.
  - No smooth splines fitted across discrete stepwise order-book quantities.
  - No client-side floating-point pricing, yield solving, rounding overrides, or stale valuation state retention across input edits.

---

## 2. Verified Design Tokens & WCAG 2.1 Contrast Audit

The authoritative CSS custom properties live in [`web/src/styles/globals.css`](../../web/src/styles/globals.css) and map symmetrically to [`docs/design/tokens.json`](tokens.json).

### 2.1 Light Theme Contrast Ratios (`[data-theme="light"]`)

| Token | Hex | Role | Computed WCAG 2.1 Ratio | Target |
|---|---|---|---|---|
| `--bg-canvas` | `#FAFBFD` | Global light workspace canvas | — | Canvas |
| `--bg-surface` | `#FFFFFF` | Working cards, tables, forms, sidebar | — | Surface |
| `--bg-subtle` | `#F1F4F8` | Technical disclosures, tab tracks & table headers | — | Well |
| `--text-primary` | `#172033` | Primary headings, numbers, body ink | `16.27:1` on `#FFFFFF` / `15.71:1` on `#FAFBFD` | AAA |
| `--text-secondary` | `#525D70` | Secondary body copy, column labels | `6.65:1` on `#FFFFFF` / `6.42:1` on `#FAFBFD` | AA |
| `--text-muted` | `#667085` | Helper captions | `4.97:1` on `#FFFFFF` / `4.80:1` on `#FAFBFD` | AA |
| `--accent-primary` | `#244B73` | Primary CTA background (`#FFFFFF` inverse ink) | `9.02:1` white-on-navy | AAA |
| `--accent-primary-ink` | `#244B73` | Links, brand highlights, active nav label | `9.02:1` on `#FFFFFF` | AAA |
| `--accent-secondary-ink` | `#1F6361` | Secondary links & graphic strokes (`#2C7A78`) | `6.96:1` (`#1F6361`) / `5.05:1` (`#2C7A78`) on `#FFFFFF` | AA |
| `--border-control` | `#8A94A6` | Input, select, and checkbox borders | `3.06:1` on `#FFFFFF` | WCAG 1.4.11 |
| `--status-success-ink` | `#116B49` | `VALID`, `ACCEPT`, `STABLE`, `VERIFIED`, `PASS` | `6.18:1` on `#ECFDF3` | AA |
| `--status-warning-ink` | `#8A4F09` | `WARN`, `ROUNDING_UNRESOLVED`, synthetic warnings | `6.10:1` on `#FEF6E7` | AA |
| `--status-error-ink` | `#B42331` | `INVALID`, `REJECT`, `MISMATCH`, `FAILED` | `5.96:1` on `#FEF2F3` | AA |
| `--status-neutral-ink` | `#475467` | Provenance & metadata tags | `6.98:1` on `#F2F4F7` | AA |

### 2.2 Dark Theme Contrast Ratios (`[data-theme="dark"]`)

| Token | Hex | Role | Computed WCAG 2.1 Ratio | Target |
|---|---|---|---|---|
| `--bg-canvas` | `#0B111B` | Global dark workspace canvas | — | Canvas |
| `--bg-surface` | `#111927` | Elevated cards, tables, forms, sidebar | — | Surface |
| `--bg-subtle` | `#182334` | Technical disclosures, tab tracks & table headers | — | Well |
| `--text-primary` | `#F1F5F9` | Primary headings, numbers, body ink | `16.08:1` on `#111927` / `17.27:1` on `#0B111B` | AAA |
| `--text-secondary` | `#CBD5E1` | Secondary body copy, column labels | `11.86:1` on `#111927` | AAA |
| `--text-muted` | `#94A3B8` | Helper captions | `6.87:1` on `#111927` | AA |
| `--accent-primary` | `#2C5F99` | Primary CTA background (`#FFFFFF` inverse ink) | `6.55:1` white-on-navy | AA |
| `--accent-primary-ink` | `#7DB4F0` | Links, brand highlights, active nav label | `8.10:1` on `#111927` (`#60A5FA` chart stroke `6.93:1`) | AAA |
| `--accent-secondary-ink` | `#5EEAD4` | Secondary links & teal curve strokes (`#2DD4BF`) | `11.91:1` (`#5EEAD4`) / `9.46:1` (`#2DD4BF`) on `#111927` | AAA |
| `--border-control` | `#64748B` | Input, select, and checkbox borders | `3.70:1` on `#111927` | WCAG 1.4.11 |
| `--status-success-ink` | `#6EE7B7` | Success badges on `#0F2920` | `10.14:1` | AAA |
| `--status-warning-ink` | `#FCD34D` | Warning badges on `#2C1E09` | `11.23:1` | AAA |
| `--status-error-ink` | `#FDA4AF` | Error badges on `#2D1218` | `9.17:1` | AAA |
| `--status-neutral-ink` | `#CBD5E1` | Neutral tags on `#1E293B` | `9.85:1` | AAA |

> **Rule:** Never communicate semantic status by color alone. Every badge pairs **distinct status icon + concise uppercase label + background tint + border**.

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
2. **Exact Underlying Storage:** Render numeric values via helper `formatDecimalForDisplay` that retains the raw backend string in `data-raw-decimal` and tooltips/copy actions, never rounding through IEEE-754 `Number` for storage or resubmission.
3. **Explicit Units Everywhere:** Every price specifies `per 100 face` vs `contractual currency`, every yield notes `decimal annual`, and risk metrics explicitly annotate sign (`POSITIVE_FOR_1BP_YIELD_DROP`) and bump convention (`CENTRAL_FINITE_DIFFERENCE`).

---

## 4. Accessibility & Chart Rules (`WCAG 2.1 AA`)

1. **Landmarks & Skip Link:** `<nav aria-label="Workspace navigation">`, `<nav aria-label="Breadcrumb">`, `<main id="main-content">`, `<footer>`, plus visible-on-focus "Skip to main content" anchor.
2. **Focus Order & Visibility:** Global `:focus-visible` `2px solid var(--border-focus)` with `2px` offset; zero `outline: none` without replacement.
3. **Theme Safety:** SVG charts bind stroke/fill directly to CSS custom properties (`var(--border-default)`, `var(--accent-primary-graphic)`, `var(--accent-secondary-graphic)`, `var(--text-primary)`) rather than hardcoded hex strings.
4. **Reduced Motion:** Transitions respect `@media (prefers-reduced-motion: reduce)` (`transition-duration: 0.01ms !important`).
