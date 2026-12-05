# Indenture — User Journeys, Navigation & Page-by-Page Wireframes

> **Status:** Web Phase 1 Information Architecture & Page Specification covering all 8 required application views (`/` and `/workspace/*`). Grounded directly against [`src/indenture/schema/`](../../src/indenture/schema/) and [`src/indenture/domain/enums.py`](../../src/indenture/domain/enums.py).

---

## 1. Primary Personas & Core User Journeys

| User Role | Primary Goal | Critical Path |
|---|---|---|
| **Fixed-Income Analyst** | Enter or load a bond contract + market quote, verify conventions, compute price/risk/cash flows, and archive an auditable receipt. | `/` -> `/workspace/pricing` (Steps 1–5) -> Download Receipt JSON -> `/workspace/verify` |
| **Financial Engineer / Technical Evaluator** | Stress-test strict schema validation, inspect convention sensitivity (day-count, stub, BDC), inspect ARSC stability bounds, and prove zero client calculation or hidden defaults. | `/workspace/pricing` (Toggle Advanced Conventions & ARSC) -> `/workspace/verify` (Tamper/Replay Diff) -> `/workspace/batch` |
| **Quantitative Researcher** | Distinguish observational elasticity from order-book-implied demand, inspect nonlinear kernel clearing, and review seeded C2D/ARSC/demand-recovery limitations honestly. | `/workspace/demand` (Mode A vs Mode B) -> `/workspace/research` (C2D / ARSC / Demand Recovery / Benchmarks) |

---

## 2. Navigation & Page Hierarchy

```text
/                         Page 1: Product Landing (Public entry; Product / Capabilities / Research / Documentation nav)
/workspace                Page 2: Overview Workspace (Workspace shell home; quick launch, scope, capabilities, real/empty history)
/workspace/pricing        Page 3: Bond Pricing Workspace (5-step primary valuation workflow)
/workspace/batch          Page 4: Batch Valuation (Manifest load, execution mode selector, isolated results table)
/workspace/demand         Page 5: Demand Intelligence (Strict Tab A: Observed P/Q vs Tab B: Order-Book + Auction)
/workspace/verify         Page 6: Verification & Replay (Receipt digest check vs full deterministic pipeline replay)
/workspace/research       Page 7: Research Lab (C2D, ARSC, Demand Recovery, Ablations, Benchmarks)
/workspace/docs           Page 8: Documentation Hub (Canonical links to repo specifications & OpenAPI /docs)
```

---

## 3. Page-by-Page Specifications & Wireframes

### PAGE 1 — Product Landing (`/`)

- **Purpose:** Communicate Indenture's exact Release 1 fixed-income scope clearly without exaggeration, preview real interactive structure, and route users directly into `/workspace` or `/workspace/docs`.
- **Anti-Filler Guardrails:** Zero fake customer logos, testimonials, pricing tiers, or live yield tickers.

```text
+-----------------------------------------------------------------------------------+
| [I] INDENTURE        Product   Capabilities   Research   Documentation  [Open ->] |
+-----------------------------------------------------------------------------------+
| HERO (2-col desktop, stacked mobile)                                              |
| Convention-Aware Bond Valuation & Demand Intelligence                             |
| "Every valuation explained. Every convention explicit. Every result reproducible." |
| [Open Valuation Workspace]   [Explore Methodology]                                |
|   +---------------------------------------------------------------------------+   |
|   | INTERACTIVE COMPONENT PREVIEW (Sample FIXTURE-USD-5Y-REG Snapshot)        |   |
|   | Dirty 101.969346 | Clean 101.129068 | Mod Dur 3.43 | [VERIFIED] [STABLE]  |   |
|   +---------------------------------------------------------------------------+   |
+-----------------------------------------------------------------------------------+
| CORE CAPABILITIES (5 concise items — NOT bloated card wall)                       |
| 1. Convention-Aware Valuation  2. Explainable Cash Flows  3. ARSC Verification    |
| 4. Separated Demand Modes      5. SHA-256 Deterministic Replay                    |
+-----------------------------------------------------------------------------------+
| ARCHITECTURE OVERVIEW (4 strict acyclic layers + Python Decimal isolation)        |
| RESEARCH & SCOPE BOUNDARY (Bullet & ZCB only; honest noisy-OLS / whale caveats)   |
| DOCUMENTATION LINKS & FOOTER                                                      |
+-----------------------------------------------------------------------------------+
```

---

### PAGE 2 — Overview Workspace (`/workspace`)

- **Purpose:** Calm command center inside the persistent left-rail shell showing what Indenture supports, sample fixtures, and real session state.
- **Zero Fake Metrics Rule:** Recent Valuations shows **only** user valuations computed in the current client session (or opt-in local storage if approved) — otherwise an informative empty state with **"Run Sample Bond Valuation"**.

```text
+--------------------+--------------------------------------------------------------+
| LEFT NAV RAIL      | BREADCRUMB: Workspace / Overview                            |
|                    | H1: Fixed-Income Valuation Workbench        [+ New Valuation]|
| * Overview         +--------------------------------------------------------------+
|   Bond Pricing     | QUICK WORKFLOWS: [Batch Valuation] [Demand] [Verify Receipt] |
|   Demand Intel     +------------------------------+-------------------------------+
|   Verify & Replay  | SAMPLE FIXTURE LAUNCHPAD     | RELEASE 1 ENGINE SCOPE        |
|   Batch Valuation  | - FIXTURE-USD-5Y-REG (Bullet)| * Fixed-Rate Bullet & ZCB     |
|   Research Lab     | - Observed Demand (Synthetic)| * Cum-Coupon Settlement Only  |
|   Documentation    | - Order Book + Auction (Syn.)| * 6 Day Counts (30/360..ICMA) |
|                    | - Mixed Batch (Sample JSON)  | * Forward-Path ARSC Only      |
| ------------------ +------------------------------+-------------------------------+
| API: [OK v0.1.0]   | SESSION ACTIVITY / EMPTY STATE                               |
| Scope: Release 1   | "No valuations computed yet. Load FIXTURE-USD-5Y-REG to..."  |
+--------------------+--------------------------------------------------------------+
```

---

### PAGE 3 — Bond Pricing Workspace (`/workspace/pricing`) **[Primary Workflow]**

- **Purpose:** End-to-end 5-step guided contract -> validation -> market trust gate -> execution -> full explainable evidence & cash-flow explorer.
- **Schema Mapping (`TermSheetInput` + `MarketSnapshotInput` + `MarketQualityPolicy`):**
  - **Step 1 — Contract Input:**
    - *Primary visible group:*
      - Identity: `instrument_id`, `instrument_type` (`FIXED_RATE_BULLET` | `ZERO_COUPON`), `currency`, `face_value_per_unit`, `issue_date`, `accrual_start_date`, `maturity_date`.
      - Coupon (disabled/nulled explicitly when `ZERO_COUPON` selected): `coupon_rate`, `coupon_frequency_per_year` (`1`, `2`, `4`, `12`).
      - Conventions (explicit selection required — placeholder `"Select explicit convention..."`, never silent fallback): `accrual_day_count` (6 conventions), `settlement.settlement_date` (or explicit `trade_date` + `settlement_lag_business_days` + `settlement_calendar_id` toggle), `yield_convention` (`method = NOMINAL_PERIODIC`, `compounding_frequency_per_year`, `time_basis`).
    - *Collapsible "Advanced Schedule, Stub & Quote Controls" (`<details>` default collapsed unless fixture/invalid error inside):*
      - `first_coupon_date`, `last_coupon_date`, `schedule.generation_direction` (`BACKWARD`/`FORWARD`), `schedule.roll_convention` (`DAY_1..DAY_31` or `EOM`), `schedule.end_of_month`, `schedule.stub_rule`, `schedule.business_day_convention`, `schedule.calendar_id` (`WEEKEND_ONLY`, `EXAMPLE_INR_CALENDAR`), `quote.basis` (`PER_100_FACE`), `quote.tick`, `quote.rounding_mode`, `provenance` (`term_sheet_source`, `source_reference`).
    - *Top utility actions:* **[Load Sample: regular_usd_5y]**, **[Inspect Raw JSON]**, **[Validate Contract ->]**.
  - **Step 2 — Contract Validation (`/api/v1/termsheets/validate`):**
    - Shows server `VALID` / `INVALID` badge. On failure, displays clickable `ErrorDetail[]` list (`code`, `field_path`, `message`, `remediation`) jumping focus straight to the offending control. On success, shows collapsible compiled canonical contract + SHA-256 `convention_fingerprint`.
  - **Step 3 — Market Snapshot & Quality Policy:**
    - Fields: `snapshot_id`, `data_type` (`YIELD`, `CLEAN_PRICE`, `DIRTY_PRICE`, `DISCOUNT_FACTOR`), `value` + paired explicit `unit` (`DECIMAL_ANNUAL_YIELD`, `PER_100_FACE`, `CURRENCY_AMOUNT`, `UNITLESS_FACTOR`), `observed_at`, `received_at`, `source`, `quality_metadata.is_synthetic` (labelled visibly when sample/synthetic), and explicit staleness `MarketQualityPolicy` (`warn_max_age_seconds`, `reject_max_age_seconds`, value range checks). Displays `[Load Sample Yield Snapshot]` + live **`ACCEPT` / `WARN` / `REJECT`** trust decision panel returned with valuation.
  - **Step 4 — Execution Controls:**
    - Toggles: `include_risk` (checkbox), `include_arsc` (checkbox — automatically disabled with inline explanation `"ARSC applies to forward YIELD quotes only"` when `data_type != YIELD`), `as_of` ISO timestamp. Primary button: **[Calculate Valuation]** (locks while in-flight).
  - **Step 5 — Results Hierarchy (`A` through `G`):**

```text
+-----------------------------------------------------------------------------------+
| [Step 1 Contract] -> [Step 2 Validated] -> [Step 3 Snapshot] -> [Step 4/5 Output] |
+-----------------------------------------------------------------------------------+
| A. VALUATION SUMMARY (Clean horizontal metric strip)                              |
| Dirty Price (per 100)  | Clean Price (per 100) | Accrued Interest | Yield (Nom)   |
| 101.969346 USD         | 101.129068 USD        | 0.840278 USD     | 0.052500 (5.25%)|
| Settlement: 2026-03-10 | Trust Gate: [ACCEPT]  | Status: SUCCEEDED                |
+-----------------------------------------------------------------------------------+
| B. RISK ANALYTICS (Optional if include_risk)  | E. PRICE & ACCRUAL RECONCILIATION |
| Macaulay Dur: ... yrs  | Mod Dur: ... yrs     | Dirty = Clean + Accrued           |
| Convexity: ...         | DV01 (-1/+1bp): ...  | Explicit compounding/tick trace   |
| Sign/Bump Note: Exact sequential central FD   |                                   |
+-----------------------------------------------+-----------------------------------+
| C. CONTRACT INTERPRETATION (Day count, freq, direction, stub, BDC, EOM, calendar) |
+-----------------------------------------------------------------------------------+
| D. CASH-FLOW EXPLORER (Full-width tabular-nums, right-aligned numbers + CSV/copy) |
| # | Accrual Start | Accrual End | Pay Date   | Alpha  | Coupon | Principal | PV   |
| 1 | 2025-01-15    | ...         | 2026-07-15 | 0.5000 |  2.750 |      0.00 | ...  |
+-----------------------------------------------------------------------------------+
| F. ARSC STABILITY (Forward YIELD only)        | G. EVIDENCE RECEIPT               |
| [STABLE] Enclosure: [lo .. hi] | Tick: 0.0001 | Receipt v1.0.0 | Hash: sha256:... |
| Notice: Checks rounding stability, not model. | [Download Receipt] [Replay Now ->]|
+-----------------------------------------------------------------------------------+
```

---

### PAGE 4 — Batch Valuation (`/workspace/batch`)

- **Purpose:** Deterministic multi-bond execution using explicit manifests (`parse_batch_manifest_mapping`).
- **Sync Safety Note:** Prominently state HTTP synchronous cap (e.g., `<= 1,000` items with receipts; large `10k–100k` runs documented via `indenture batch --mode AUTO`). Never show fake `%` progress bars while awaiting synchronous HTTP response; show deterministic indeterminate spinner + elapsed timer.
- **UI Elements:** Load sample manifest / paste JSON / upload `.json`, manifest validation summary (`item_count`, manifest-level isolated errors), `execution_mode` (`AUTO`, `SEQUENTIAL`, `PROCESS_POOL`), `workers`, `parallel_threshold` (`250` default explanation), summary counts (`SUCCEEDED`, `FAILED`, `execution_mode_used`), sortable/paginated results table (`item_id`, `instrument_id`, `status`, `dirty_price`, `clean_price`, `calculation_hash`, expandable `errors[]`), and Download Batch JSON.

---

### PAGE 5 — Demand Intelligence (`/workspace/demand`)

- **Purpose:** Enforce strict visual and conceptual separation between empirical/observed elasticity and order-book reservation curves (`ADR-003`).
- **Top Control Strip:** Prominent **`Mode A: Observed Price/Quantity Elasticity`** vs **`Mode B: Order-Book-Implied Curve & Auction`** tabs. Mandatory high-contrast provenance badge (`EMPIRICAL` vs `SYNTHETIC_EXPERIMENT` amber banner: *"Synthetic experiment data — do not interpret as real market evidence"*).
- **Mode A Layout (`POST /api/v1/demand/observed`):**
  - Input manifest editor + sample loader (`observed_sample.json`).
  - Diagnostics strip: `method` (`TWO_POINT_ARC` vs `LOG_LOG_OLS`), `elasticity`, `95% CI` (when OLS ran), `r_squared`, `sample_size`, `price_basis`.
  - Prominent `warnings[]` panel + non-causality notice (*"Observational price/quantity correlation does not establish causal demand."*).
  - Scatter + fitted regression chart + raw observation table tab.
- **Mode B Layout (`POST /api/v1/demand/orderbook`):**
  - Target Bond Contract selector/loader + Investor Order Book manifest (`orderbook_sample.json`) + optional `as_of` active-window filter + explicit `AuctionConfig` panel (`UNIFORM_PRICE`/`MULTIPLE_PRICE`, `lot_size`, `tie_breaking`, `non_competitive_allocation`).
  - **Stepwise** cumulative demand curve SVG chart (`Q(P)`) plotted strictly horizontally/vertically across reservation prices derived by the Python nonlinear pricing kernel (zero spline smoothing).
  - Stepwise curve levels table + Order-by-order reservation conversion table + Auction Allocation output table (clearing price, fill fraction, allocated lots, warnings).

---

### PAGE 6 — Verification & Replay (`/workspace/verify`)

- **Purpose:** Visually distinguish **Digest Integrity Verification** from **Full Deterministic Pipeline Replay**.
- **Layout:**
  - Input area: Upload receipt `.json`, paste JSON, or receive receipt via route state from Page 3; optional `trusted_digest` input (`sha256:...`).
  - Action split: **[Verify Digest]** (`/api/v1/receipts/verify`) and **[Run Full Replay]** (`/api/v1/receipts/replay`).
  - Status Header: Distinct icon + badge (`VERIFIED` green, `MISMATCH` red, `UNSUPPORTED_VERSION` amber) + clear disclosure banner: *"SHA-256 digests verify internal integrity against a trusted digest; they do not prove authorship or cryptographic signatures."*
  - **Stage Comparison Table:** Lists each pipeline stage (`contract`, `market_snapshot`, `schedule`, `cashflow`, `valuation`, `arsc`, `verification`) with Expected Hash vs Replayed Hash, Match status, and field-level mismatch JSON diff if tampered.

---

### PAGE 7 — Research Lab (`/workspace/research`)

- **Purpose:** Organised technical workbench exposing all 5 empirical/synthetic evaluation pillars cleanly from real Python outputs.
- **Header Metadata Strip:** `engine_version`, `generator_version`, `config_hash`, `dataset_hash`, `development_seed` (`20261205`), `held_out_seed` (`20261206`), `[Re-run Research Suite]` (`/api/v1/research/run`) + CLI reproduction command copy box.
- **5 Tabbed / Anchored Sections:**
  1. **Convention-to-Demand (`C2D`):** Summary metrics across active evaluated perturbations (`NO_OP` equality perturbations excluded from `EVALUATED`), breakdown of `H1` & `H2`, filterable scenario error table.
  2. **ARSC Precision Study (`H3`):** Comparison vs fixed precisions (`28`, `50`, `100`, `256`) and 600-digit analytical oracle, showing `0` under-enclosures and tick-resolution behavior.
  3. **Demand Recovery (`H4`):** Clean vs narrow noisy (`isoelastic_noisy_narrow`) vs sparse discretized whale (`concentrated_whale_stress_book`) recovery scenarios compared dynamically against live engine output.
  4. **Verification Ablations (`H5`):** `ABL-01` through `ABL-05` live safeguard detection checks showing quantitative deltas when safeguards are disabled.
  5. **Performance & Memory Benchmarks:** Loaded from `/api/v1/research/benchmarks`, explicitly displaying host hardware/OS/Python telemetry, sequential vs process-pool `1..10,000` curve (`break-even N=250`), `cProfile` hotspots, `RUSAGE_SELF`/`RUSAGE_CHILDREN` worker RSS, and chunked NDJSON bounded-worker memory bounds.

---

### PAGE 8 — Documentation (`/workspace/docs`)

- **Purpose:** Clean browsable index linking straight to Indenture's canonical single-source docs & interactive OpenAPI specification without creating conflicting documentation copies.
- **Sections Mapped 1:1:**
  - Instrument Scope -> [`docs/product/SCOPE_AND_LIMITATIONS.md`](../product/SCOPE_AND_LIMITATIONS.md)
  - Financial Conventions -> [`docs/financial-model/CONVENTION_MATRIX.md`](../financial-model/CONVENTION_MATRIX.md)
  - Mathematical Methodology -> [`docs/financial-model/MATHEMATICAL_SPECIFICATION.md`](../financial-model/MATHEMATICAL_SPECIFICATION.md)
  - OpenAPI & CLI Reference -> FastAPI `/docs` (live in Phase 2) + [`docs/api/README.md`](../api/README.md)
  - Receipts, Replay & Verification -> [`docs/verification/VERIFICATION_AND_FAULT_INJECTION.md`](../verification/VERIFICATION_AND_FAULT_INJECTION.md)
  - Research Methodology & Limitations -> [`docs/research/README.md`](../research/README.md) + [`reports/EXPERIMENT_RESULTS.md`](../../reports/EXPERIMENT_RESULTS.md)
  - Reproducibility & User Guide -> [`docs/user-guide/README.md`](../user-guide/README.md)
