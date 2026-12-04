---
title: "Indenture"
subtitle: "Product Requirements Document, Research Protocol and Delivery Plan"
author: "Indenture Project"
date: "4 December 2026"
---

**Product:** Indenture  
**Working title:** Convention-Aware, Numerically Verified Bond Pricing and Demand Intelligence  
**Document version:** 1.0  
**Status:** Baseline specification for implementation  
**Prepared:** 4 December 2026  
**Challenge:** Yubi Engineering Campus Challenge — Problem 1: High-Precision Bond Pricing Engine  
**Primary implementation language:** Python 3.12  
**Primary execution mode:** deterministic JSON/CLI batch engine  

> **Purpose of this document.** This is the authoritative implementation specification for Indenture. It translates the Yubi challenge into product requirements, financial calculation contracts, architecture, research hypotheses, experiments, detailed implementation phases, acceptance criteria, submission controls and technical-defense preparation. It distinguishes requirements stated by Yubi from Indenture design decisions and research hypotheses.

---

# Document control and interpretation

## Source hierarchy

Use the following precedence when making implementation decisions:

1. **Yubi challenge brief** — mandatory challenge requirements, submission format, repository expectations, deadline and evaluation weights.
2. **Coordinator/evaluator clarification** — authoritative clarification of ambiguous evaluation input or domain interpretation, if received in writing.
3. **Product requirements in this document** — Indenture's chosen implementation and scope.
4. **External financial standards and references** — definitions and cross-checks for the exact convention/product being implemented.
5. **Engineering judgement** — only where the preceding sources do not specify a rule; every such decision must be documented as an assumption.

Do not present a Indenture design decision as if Yubi explicitly required it. Do not silently fill gaps in the challenge with assumptions.

## Requirement labels

- **YUBI-MANDATORY:** explicitly stated by the challenge brief.
- **PRODUCT-MUST:** required for Indenture to be considered complete.
- **RESEARCH:** an experimental contribution or hypothesis to investigate.
- **SHOULD:** strongly recommended, but may be deferred with a recorded reason.
- **FUTURE:** outside the baseline release.

## Key source documents

- **[S1] Yubi Engineering Campus Challenge: Guidelines & Protocol**, supplied PDF, 4 pages. It defines the five problem statements, repository shape, one-command execution within three minutes, dependency pinning, invariant testing, out-of-sample/adversarial generalization, the 800-word submission report and evaluation weights.
- **[S2] Yubi Software Engineer — VIT Job Description**, supplied PDF, 2 pages. It describes a Java/Spring Boot backend role and required/preferred engineering skills. This is used as an interview-readiness crosswalk, not as a requirement to implement the challenge in Java.

---

# 1. Executive summary

## 1.1 Product vision

Indenture is a deterministic, convention-aware bond valuation engine that produces not only a price, but also the contractual interpretation, generated cash flows, numerical calculation evidence, market-data provenance, verification outcomes and replay information needed to understand and reproduce that price.

It also studies how contractual convention errors can propagate through valuation and into investor reservation prices and price-elasticity measurements. It supports two distinct demand-data modes:

1. **Observed demand:** elasticity estimated from observed price/quantity data.
2. **Order-book-implied demand:** investor reservation yields are converted into reservation prices using the same bond-pricing kernel, then used to construct a cumulative demand curve.

Indenture's research direction is an applied framework, not a claim to invent a new bond-pricing formula. Its proposed contribution is the controlled measurement of convention-to-demand error propagation, complemented by an adaptive interval method for determining whether the final quoted price is stable under a specified rounding policy.

## 1.2 One-line product thesis

**Do not trust a bond price merely because a pricing function returned it: inspect the contract interpretation, replay the computation, and verify the result independently.**

## 1.3 What Indenture is

- A fixed-income pricing and analytics engine for explicitly supported bond structures.
- A term-sheet compiler that converts raw input into a canonical, immutable contract representation.
- A calculation pipeline with explicit conventions and versioned market inputs.
- A high-precision decimal computation system with controlled rounding.
- A demand-analysis module with clearly distinguished empirical and simulated modes.
- A verification and research environment with golden vectors, property-based tests, metamorphic tests, ablations and controlled fault injection.
- A reproducible CLI product that runs on sample evaluation data with one command.

## 1.4 What Indenture is not

- Not a live market-data terminal.
- Not an investment recommendation or trading system.
- Not a production-certified institutional pricing library.
- Not a universal pricer for every bond, derivative or embedded-option structure.
- Not proof that synthetic demand represents actual investor behaviour.
- Not a cryptographic guarantee of authenticity merely because a SHA-256 digest is present.
- Not a claim of a new fundamental financial theory.

## 1.5 Definition of success

Indenture succeeds when a reviewer can:

1. Supply a valid supported term sheet and market snapshot.
2. Obtain a price, accrued interest, clean/dirty price, yield/risk results and an explainable cash-flow ledger.
3. Inspect the conventions and market-data decisions used.
4. Replay a valuation from its versioned inputs and reproduce its canonical result.
5. Observe the verification system detect a deliberately introduced defect.
6. Run both demand modes and see actual-versus-synthetic provenance clearly distinguished.
7. Execute the sample evaluation using one documented command within three minutes in the declared clean-container environment.
8. Inspect reproducible performance and research reports with no fabricated metrics.

---

# 2. Challenge interpretation and traceability

## 2.1 Selected problem statement

**Problem 1 — High-Precision Bond Pricing Engine.** Yubi asks for a deterministic, high-throughput bond pricing engine that handles market data, complex term-sheet conventions, day-count fractions, cash-flow schedules and price elasticity of demand. [S1, p. 1]

## 2.2 Decomposition of the problem statement

| Challenge phrase | Indenture interpretation | Evidence required |
|---|---|---|
| Deterministic | Same versioned contractual inputs, market snapshot, algorithm version and numerical policy produce the same canonical output | Replay test, stable ordering, canonical receipt |
| High-throughput | Batch processing can price large input sets efficiently and predictably | Reproducible batch benchmark; p50/p95/p99; throughput and resource data |
| Market data | Data are validated, timestamped, sourced and frozen into a valuation snapshot | Trust-gate outcomes, snapshot ID/hash, stale/missing/duplicate tests |
| Complex term-sheet conventions | Instrument terms explicitly define coupons, dates, day-count, settlement, compounding and schedule rules | Canonical contract, typed validation, convention registry |
| Day-count fractions | Convention-aware year fractions with required schedule/reference-period context | Known vectors, convention conformance tests |
| Cash-flow schedules | Generate contractual unadjusted dates, adjusted payment dates and period-specific cash flows | Schedule fixtures, stub/EOM/calendar tests |
| Price elasticity of demand | Quantify price-demand response using observed data and a separately labelled order-book-implied method | Both modes, model diagnostics, synthetic ground truth and provenance |

## 2.3 Yubi submission constraints

The following are mandatory and must be treated as release gates, not optional polish. [S1, pp. 2–4]

| ID | Yubi requirement | Indenture control |
|---|---|---|
| YUBI-01 | Repository includes README.md, SUBMISSION.md, a production container definition or pinned lockfile, modular source and tests | Repository structure and pre-submission audit |
| YUBI-02 | One command builds/runs end-to-end on sample evaluation data within 3 minutes | `make run` clean-container timing test |
| YUBI-03 | Dependencies are strictly pinned and build is reproducible | Exact interpreter/base image and transitive dependency lock with hashes |
| YUBI-04 | Automated tests demonstrate core invariants | Named invariant tests and test report |
| YUBI-05 | Hardcoding/overfitting is disallowed; unseen/adversarial data may be used | Formula-driven generalization tests and held-out scenario families |
| YUBI-06 | No post-cutoff commits to submitted branch | Frozen branch and submitted commit SHA |
| YUBI-07 | SUBMISSION.md is no more than 800 words and follows the eight-section template | Word-count check and section checklist |
| YUBI-08 | AI assistance audit log is mandatory and must document a real flawed AI output and its correction | Contemporaneous AI audit log; no invented example |
| YUBI-09 | Public or reviewer-accessible GitHub repository and exact target commit SHA are supplied | Access check and SHA verification |

The challenge brief states a hard cutoff of Sunday at 5:00 PM IST. It does not identify the calendar date in the supplied text. Confirm the exact calendar date with the campus coordinator; do not rely on an inferred date. A schedule must be built backward from the coordinator-confirmed date and preserve a safety buffer for repository access and commit-SHA verification.

## 2.4 Evaluation weights

| Evaluation pillar | Weight | Indenture evidence |
|---|---:|---|
| Correctness & system invariants | 35% | Financial reference vectors, invariant tests, conformance, metamorphic and adversarial tests |
| Software engineering rigor & maintainability | 25% | Typed modular architecture, dependency pinning, docs, deterministic build, CLI and clean code |
| Performance optimization & quantitative depth | 20% | Reproducible batch benchmarks, latency percentiles, throughput, profiling and research measurements |
| Technical defense & architectural mastery | 20% | Derivations, trade-offs, failure analysis, live convention addition, replay and demand demonstrations |

## 2.5 Alignment with the Software Engineer JD

The supplied JD emphasizes Java/Spring Boot backend services, REST APIs, production code, unit/integration tests, scalable low-latency services, relational/NoSQL databases, debugging/profiling, CI/CD, monitoring and cloud deployment. [S2, pp. 1–2]

Indenture uses Python because the challenge permits any stack and prioritizes high-precision `Decimal` arithmetic, reproducible invariant verification, and quantitative research depth. It does not claim to satisfy language-specific Java/Spring Boot hiring criteria by itself.

---

# 3. Product goals, non-goals and success measures

## 3.1 Product goals

- **G-01 Financial correctness:** implement the documented fixed-income conventions and pricing model for the declared support scope.
- **G-02 Determinism:** guarantee reproducibility for fixed, versioned inputs and engine configuration.
- **G-03 Explainability:** expose every material step from contract compilation to cash-flow present value.
- **G-04 Data integrity:** reject, warn on or accept market observations according to explicit policy; never silently fabricate missing values.
- **G-05 Demand analysis:** provide separate observed-data and order-book-implied elasticity methods.
- **G-06 Numerical stability:** determine whether a computed price interval rounds to one stable quoted value under a specified tick and rounding rule.
- **G-07 Research evidence:** test convention-to-demand error propagation under controlled experiments.
- **G-08 Performance:** measure throughput and tail latency using declared workloads and hardware.
- **G-09 Reproducibility:** one-command execution, pinned dependencies, deterministic fixtures and replayable receipts.
- **G-10 Defensibility:** every major design decision can be explained and linked to tests/evidence.

## 3.2 Non-goals for the initial release

- Live broker/exchange connectivity.
- Real-time streaming market data.
- Production authentication/authorization, multi-tenant administration or regulatory reporting.
- Portfolio construction or investment advice.
- Full valuation of callable/putable bonds or embedded options.
- Full floating-rate note valuation with reset curves and caps/floors.
- Inflation-linked instruments.
- Multi-currency cross-currency funding and FX conversion.
- Full enterprise microservice deployment, Kafka, Kubernetes or distributed cache.
- Claiming synthetic investor orders are real market demand.
- Claiming SHA-256 alone provides authenticity, non-repudiation or tamper-proof storage.

## 3.3 Quantitative release measures

| Measure | Release requirement / target |
|---|---|
| `make run` duration | Must complete within 180 seconds in the declared clean-container evaluation environment [YUBI-MANDATORY] |
| Dependency determinism | All direct/transitive dependencies locked; container base image pinned by digest where used |
| Sample data | At least 20 varied, deterministic sample cases, including boundary/edge examples |
| Replay | All deterministic sample receipts replay to identical canonical calculation payload/hash |
| Core test suite | All required golden, invariant, conformance, metamorphic, edge and replay tests pass |
| Research tests | Hypotheses evaluated with versioned datasets/seeds and saved result artifacts |
| Performance | Report actual P50/P95/P99, throughput, batch size, concurrency, memory and environment; no fabricated threshold |
| Research reproducibility | Each experiment can be rerun from committed config, seed, dataset generator and code version |
| Submission report | At most 800 words; all eight required headings present |

Do not set arbitrary throughput claims before measuring a baseline. The project must demonstrate high-throughput capability quantitatively, but the final numbers must be measured on a declared environment.

---

# 4. Users, stakeholders and primary use cases

## 4.1 Stakeholders

| Stakeholder | Need | Indenture response |
|---|---|---|
| Yubi engineering evaluator | Correct, robust and generalizable implementation | Deterministic engine, tests, adversarial cases and benchmark evidence |
| Fixed-income analyst | Understand how a bond price was obtained | Cash-flow ledger, conventions, market-data provenance and price decomposition |
| Quant/financial engineer | Inspect formulas, numerical assumptions and sensitivities | Mathematical specification, yield solver, risk measures and ARSC output |
| Developer/maintainer | Add conventions without destabilizing existing code | Registry contract, typed interfaces, conformance tests and modular design |
| Research reviewer | Reproduce experiments and evaluate claims | RESEARCH.md, datasets, seeds, baseline definitions and ablation outputs |
| Technical interviewer | Challenge assumptions and observe live changes | Demonstration scripts and traceable tests |

## 4.2 Main user journeys

### UC-01 Price one bond

1. User submits a term sheet and market snapshot.
2. Compiler validates required terms and produces a canonical bond contract.
3. Market-data trust gate assesses quote freshness/consistency.
4. Schedule compiler generates contractual periods and payment dates.
5. Cash-flow engine generates coupons and redemption.
6. Pricing kernel discounts cash flows under the selected yield convention.
7. Accrued interest and clean/dirty prices are calculated.
8. Verification and numerical stability checks execute.
9. System emits a receipt and explainable cash-flow ledger.

### UC-02 Batch-price many bonds

1. User submits a deterministic batch manifest.
2. Engine validates each request independently.
3. Valid requests are processed sequentially or in a measured parallel mode.
4. Results preserve input order and carry per-item status.
5. Failed items return typed errors; one bad item does not corrupt unrelated results.
6. Batch summary includes successful/rejected counts and performance metrics.

### UC-03 Replay a valuation

1. User provides a receipt.
2. Replay checks schema and engine compatibility.
3. Exact versioned inputs and algorithm settings are reconstructed.
4. Computation is rerun.
5. Canonical outputs and stage hashes are compared.
6. Result is `MATCH`, `MISMATCH` or `UNSUPPORTED_REPLAY_VERSION`, with explanation.

### UC-04 Add a convention

1. Developer implements the convention behind the registry interface.
2. Developer declares required context (dates, schedule, frequency/reference periods, etc.).
3. Registry discovers the convention.
4. Conformance harness executes its applicable tests.
5. Golden vectors and edge cases are added.
6. Convention cannot be marked supported until all required tests pass.

### UC-05 Estimate observed elasticity

1. User supplies timestamped price/quantity observations and provenance.
2. Input validation checks positive prices, units, time range and comparable instrument/issuance context.
3. The two-point arc estimator or multi-point estimator is selected.
4. Diagnostics report sample sufficiency, price variation and model limitations.
5. Output includes signed elasticity, absolute magnitude, data provenance and confidence/uncertainty diagnostics where statistically justified.

### UC-06 Construct order-book-implied demand

1. User supplies investor order quantities and limit yields or reservation prices.
2. Each limit yield is converted into a reservation price by the same supported bond-pricing kernel.
3. Orders are normalized to the same price basis and settlement assumptions.
4. A stepwise cumulative demand curve is built.
5. Arc elasticity is calculated over defined price intervals; point elasticity is not reported at discontinuities.
6. Optional auction allocation is performed using an explicitly selected auction mechanism.
7. All simulated outputs are labelled as simulated/implied.

### UC-07 Run C2D research experiment

1. Load a validated baseline term sheet and data snapshot.
2. Generate controlled convention perturbations.
3. Price baseline and perturbed cases.
4. Map outputs into the same demand book.
5. Measure price, yield, curve, elasticity and clearing outcome differences.
6. Save scenario-level results, config, seed and code version.
7. Produce summaries and figures.

---

# 5. Financial domain and terminology

## 5.1 Bond concepts

- **Issuer:** entity borrowing funds by issuing the bond.
- **Investor/bondholder:** holder of the contractual cash flows.
- **Face/par value:** principal amount repaid according to the contract.
- **Coupon rate:** contractual annual interest rate applied to the relevant principal basis.
- **Coupon frequency:** number of coupon payments per year.
- **Maturity date:** date the contractual principal is due, subject to product terms.
- **Settlement date:** date cash and security are exchanged; may differ from trade date.
- **Cash flow:** coupon, principal redemption or other contractual payment.
- **Yield to maturity (YTM):** yield solving the specified price equation under a defined compounding/time convention; not a universal return measure for all embedded-option bonds.
- **Clean price:** quoted bond price excluding accrued interest under the selected market convention.
- **Dirty/flat price:** price including accrued interest under the selected convention.
- **Accrued interest (AI):** interest accrued between relevant coupon boundaries and settlement under the specified contract/market rules.
- **Day-count convention:** method converting a date interval into a year fraction.
- **Business-day convention:** method for adjusting a date falling on a non-business day.
- **Roll/EOM rule:** rule used to generate regular schedule dates, including end-of-month treatment.
- **Stub period:** irregular first or final coupon period.
- **Discount factor:** present value multiplier for a future cash flow at a particular date.
- **Duration/convexity:** measures describing price sensitivity to yield changes under defined assumptions.
- **DV01/PV01:** price sensitivity to a one-basis-point yield change; sign and bump convention must be specified.
- **Price elasticity of demand:** percentage change in quantity demanded divided by percentage change in price; conventionally negative for a downward-sloping demand curve. Report signed value and absolute magnitude separately.

## 5.2 Contractual dates must remain distinct

Indenture must represent at least these date concepts separately:

- Issue date.
- Accrual start date.
- First coupon date.
- Last coupon date.
- Maturity date.
- Unadjusted schedule dates.
- Adjusted payment dates.
- Settlement date.
- Ex-coupon date, if later supported.

Never overwrite unadjusted accrual dates with adjusted payment dates. Business-day adjustment and coupon accrual logic are not interchangeable.

## 5.3 Convention identifiers

Convention names must be explicit and unambiguous. Avoid aliases such as `ACT_ACT` without a qualifier.

Initial registry candidates:

1. `30_360_US_NASD` — exact variant and February/end-date rules documented.
2. `30E_360_EURO` — exact Eurobond variant documented.
3. `ACT_360`.
4. `ACT_365F`.
5. `ACT_ACT_ISDA`.
6. `ACT_ACT_ICMA` — requires coupon frequency and schedule/reference-period context.

Potential later conventions: `30E_360_ISDA`, `ACT_365L`, `ACT_ACT_AFB`, market-specific variants. Do not claim support until independently specified and tested.

OpenGamma Strata's public documentation distinguishes Actual/Actual ISDA from Actual/Actual ICMA; ICMA depends on nominal coupon periods and schedule information. [R2] This is a reminder that a day-count label alone may not be enough to calculate the fraction.

## 5.4 Indian market context

RBI's Government Securities Market primer describes Indian dated G-Secs as typically paying fixed coupons semi-annually and its educational material identifies 30/360 for the bond market and Actual/365 for the money market in its stated context. [R4] This must not be generalized to every bond market or every product. Indenture must make convention selection contractual/configurable and should include an Indian G-Sec profile as a versioned example only after the exact terms and current applicable market documents are checked.

---

# 6. Product scope and release boundaries

## 6.1 Release 1 — mandatory core

- Fixed-rate bullet bonds.
- Zero-coupon bonds under an explicitly defined yield convention.
- Price quotation per 100 of face value.
- Explicit face/notional amount and currency.
- Annual, semiannual, quarterly and monthly coupon frequency where supported by the schedule engine.
- Regular schedules and short/long first or final stubs.
- Forward/backward date generation.
- Explicit EOM/roll convention.
- Explicit business-day adjustment and versioned holiday calendar.
- Explicit settlement date or settlement-lag rule.
- Six initial day-count conventions listed in Section 5.3.
- Yield-based periodic-compounding price engine with explicit yield day-count/time basis and compounding frequency.
- Clean price, dirty price and accrued interest.
- Safeguarded price-to-yield solver.
- Duration, convexity and DV01/PV01 under a documented bump convention.
- Market-data trust gate.
- Convention fingerprint.
- Calculation trace and canonical receipt.
- Replay and integrity verification.
- Observed and order-book-implied elasticity, including gated multi-point log-log diagnostics and yield-to-price transformation.
- C2D experiment runner and controlled manual fault-injection verification.
- ARSC rounding stability method for the supported forward periodic-compounding yield-to-price path.
- Unit, integration, golden, invariant, conformance, metamorphic, adversarial and replay tests.
- CLI, batch processing, benchmark and Docker.

## 6.2 Release 1.1 — advanced but desirable

- Discount-curve pricing for fixed contractual cash flows.
- Explicit curve interpolation policy, initially log-linear interpolation of discount factors/log discount factors, with versioned configuration.
- Fixed-rate amortizing bonds.
- Ex-coupon rules after validated specification.
- Additional day-count conventions (`30E_360_ISDA`, `ACT_365L`, `ACT_ACT_AFB`).
- Automated mutation-testing tooling (e.g., `mutmut`) for critical financial modules (complementing Release 1 controlled fault injection).
- Optional minimal HTTP API adapter if it does not compromise CLI/build requirements.

## 6.3 Future extensions

- Floating-rate notes with reset schedules and reference-rate curves.
- Callable/putable bonds using an appropriate interest-rate/option model.
- Inflation-linked instruments.
- Credit spread models, Z-spread and key-rate duration.
- Multi-currency curves and FX.
- Distributed deployment and live data feeds.

## 6.4 Explicit exclusions

No claim of support for a product or feature should appear in README, report or demo unless its implementation, tests and mathematical assumptions are complete.

---

# 7. Functional requirements

Each requirement has a unique identifier. A requirement is complete only when its acceptance criteria pass.

## 7.1 Term-sheet compiler and canonical contract

**FR-COMP-01 — Typed input schema (PRODUCT-MUST)**  
Accept JSON term sheets using typed fields. Financial decimal values must be supplied as strings or integer minor/scale representations; binary floats are rejected.

Acceptance:
- Valid supported term sheet parses.
- Invalid types, unsupported enums and malformed dates produce typed errors.
- `NaN`, infinity and non-finite values are rejected.
- Unknown material fields are rejected or explicitly preserved under a versioned extension policy; they are never silently ignored.

**FR-COMP-02 — Required-field validation (PRODUCT-MUST)**  
Require all fields necessary for the selected instrument, schedule, day-count and pricing convention.

Acceptance:
- Missing day-count, schedule, settlement, compounding or currency fields cause a deterministic validation error when required by the selected model.
- A material assumption cannot be introduced as a hidden default.

**FR-COMP-03 — Canonical Bond Contract Representation (PRODUCT-MUST)**  
Compile raw JSON into an immutable canonical representation.

Acceptance:
- The canonical representation records normalized values, explicit conventions and source/provenance of each important term.
- Equivalent semantically identical input produces identical canonical contract content.
- A material contractual change changes the canonical representation and convention fingerprint.

**FR-COMP-04 — Typed error model (PRODUCT-MUST)**  
Expose stable error codes such as `MISSING_REQUIRED_TERM`, `UNSUPPORTED_CONVENTION`, `INVALID_DATE_ORDER`, `INVALID_COMPOUNDING_DOMAIN`, `STALE_MARKET_DATA` and `INSUFFICIENT_DEMAND_DATA`.

Acceptance:
- Errors identify field, value/path where safe, reason and remediation.
- Errors do not expose stack traces in normal CLI output.

**FR-COMP-05 — Convention registry (PRODUCT-MUST)**  
Register convention implementations by stable identifier and version.

Acceptance:
- Each convention declares input-context requirements and supported properties.
- Adding a convention makes it discoverable and triggers conformance tests.
- Pricing code does not contain scattered `if convention == ...` branches across unrelated modules.

## 7.2 Market-data trust gate

**FR-MKT-01 — Market snapshot schema (PRODUCT-MUST)**  
Market snapshot must include instrument identity, observed value/type, unit/currency, source, observed timestamp, received timestamp and snapshot identifier.

**FR-MKT-02 — Quality outcomes (PRODUCT-MUST)**  
Each observation receives exactly one outcome: `ACCEPT`, `WARN` or `REJECT`, with machine-readable reason codes.

**FR-MKT-03 — Staleness policy (PRODUCT-MUST)**  
Staleness thresholds are explicit per data type/instrument profile. Do not invent a universal freshness threshold.

**FR-MKT-04 — Duplicate/conflict detection (PRODUCT-MUST)**  
Detect duplicate observations and conflicting values for the same instrument/field/time/source according to a documented policy.

**FR-MKT-05 — No silent imputation (PRODUCT-MUST)**  
Missing required yield/price data cannot be filled with zero, last-known value or synthetic value without an explicit, visible fallback policy.

**FR-MKT-06 — Immutable snapshot (PRODUCT-MUST)**  
A valuation binds to one market snapshot ID/hash. A calculation must not mix market observations from incompatible snapshots.

Acceptance for FR-MKT-01 to FR-MKT-06:
- Tests cover stale, missing, duplicate, invalid-unit, currency-mismatch, future-timestamp and outlier cases.
- Accepted/warned/rejected observations are visible in receipt evidence.

## 7.3 Schedule and date engine

**FR-SCH-01 — Schedule generation (PRODUCT-MUST)**  
Generate regular coupon dates from explicit effective date, maturity, frequency, generation direction and roll rule.

**FR-SCH-02 — Stub configuration (PRODUCT-MUST)**  
Support configured short/long initial and final stubs within declared scope.

**FR-SCH-03 — EOM/roll rules (PRODUCT-MUST)**  
Handle end-of-month roll as a first-class convention; do not use naïve month addition.

**FR-SCH-04 — Unadjusted and adjusted dates (PRODUCT-MUST)**  
Retain both contractual unadjusted dates and adjusted payment dates.

**FR-SCH-05 — Business-day calendars (PRODUCT-MUST)**  
Use a named, versioned calendar whose holidays are supplied or explicitly configured. A weekend-only calendar must be identified as such, not described as an official market calendar.

**FR-SCH-06 — Business-day adjustment (PRODUCT-MUST)**  
Support Following, Modified Following and Preceding in the initial implementation; each algorithm must have boundary tests.

**FR-SCH-07 — Settlement lag (PRODUCT-MUST)**  
If lag-based settlement is used, calculate it using the selected calendar and explicit lag unit. If direct settlement date is supplied, do not recalculate it.

Acceptance:
- No duplicate or missing coupon periods.
- Dates strictly ordered according to contract rules.
- EOM, February, leap-year, stub and holiday tests pass.
- Actual/Actual ICMA receives schedule/reference-period context and refuses an unsupported context.

## 7.4 Day-count engine

**FR-DC-01 — Day-count interface (PRODUCT-MUST)**  
Provide a uniform interface that receives start/end dates and all convention-required context, returning a year fraction plus an explainable numerator/denominator or period decomposition.

**FR-DC-02 — Initial implementations (PRODUCT-MUST)**  
Implement the six conventions in Section 5.3 with separately documented rules.

**FR-DC-03 — Convention-specific context (PRODUCT-MUST)**  
Actual/Actual ICMA receives coupon frequency and nominal reference period(s); it must not be implemented as a simple actual-days/365 or actual-days/366 shortcut.

**FR-DC-04 — Day-count evidence (PRODUCT-MUST)**  
Trace output records convention ID/version, dates, schedule reference period, numerator/denominator components and returned fraction.

Acceptance:
- Independently checked vectors per convention.
- Boundary tests for month ends, February and leap years.
- Additivity tests only where the convention's definition makes them valid.
- Invalid or incomplete context returns typed errors.

## 7.5 Cash-flow engine

**FR-CF-01 — Coupon generation (PRODUCT-MUST)**  
Generate coupon cash flows from coupon rate, principal basis and actual accrual fraction for each period. Regular coupon shorthand must not be used for irregular stubs unless mathematically equivalent.

**FR-CF-02 — Principal redemption (PRODUCT-MUST)**  
For a bullet bond, redeem principal exactly once at contractual maturity/payment date.

**FR-CF-03 — Cash-flow ordering (PRODUCT-MUST)**  
Return cash flows in deterministic date order, with stable tie-breaking for same-date events.

**FR-CF-04 — Per-100 quote basis (PRODUCT-MUST)**  
Clearly distinguish price per 100 face from currency consideration on actual notional.

**FR-CF-05 — Trace (PRODUCT-MUST)**  
Each cash flow includes period dates, adjusted payment date, accrual fraction, coupon amount, principal amount and total amount.

Acceptance:
- Coupon totals and principal amount reconcile to contractual terms.
- Bullet principal appears exactly once.
- Zero-coupon instrument generates no coupon flows and one redemption flow.

## 7.6 Pricing engine

**FR-PR-01 — Explicit yield convention (PRODUCT-MUST)**  
A yield is not accepted without compounding frequency/method and yield time basis.

**FR-PR-02 — Yield-based pricing (PRODUCT-MUST)**  
For the supported nominal periodic-compounding model, calculate dirty price per 100 as:

`P_dirty = Σ CF_i × (1 + y/m)^(-m × τ_i)`

where `CF_i` is the cash flow per 100, `y` is nominal annual yield as a decimal, `m` is compounding frequency and `τ_i` is the explicitly specified year fraction from settlement to payment under the yield time basis. The implementation must record the exact exponent inputs and reject a non-positive base (`1 + y/m <= 0`). This formula is not a universal formula for every yield convention.

**FR-PR-03 — Clean/dirty calculation (PRODUCT-MUST)**  
Under the selected supported convention, enforce `dirty price = clean price + accrued interest` and `clean price = dirty price - accrued interest`.

**FR-PR-04 — Price-to-yield solver (PRODUCT-MUST)**  
Use a safeguarded solver with a valid bracket and a Newton step where safe; fall back to bisection when the Newton step is invalid, leaves the bracket or fails to improve.

**FR-PR-05 — Negative yield domain (PRODUCT-MUST)**  
Support negative yields only inside the selected compounding formula's valid domain. For nominal periodic compounding, require `1 + y/m > 0`.

**FR-PR-06 — Rounding policy (PRODUCT-MUST)**  
No arbitrary rounding of intermediate cash flows. Apply output rounding only at defined boundaries with a named mode and tick/scale.

**FR-PR-07 — Reproducible output (PRODUCT-MUST)**  
Same versioned input, engine version, algorithm version and numerical policy must produce identical canonical outputs.

Acceptance:
- Golden prices, analytic special cases and price/yield round-trips pass.
- Non-convergence and out-of-domain cases return typed errors.
- Price decreases with yield for positive fixed cash flows over the valid domain.

## 7.7 Risk analytics

**FR-RISK-01 — Duration (PRODUCT-MUST)**  
Implement Macaulay and modified duration only under a clearly specified yield convention; otherwise label the result as a numerical sensitivity estimate.

**FR-RISK-02 — Convexity (PRODUCT-MUST)**  
Calculate convexity using documented analytic or finite-difference definition.

**FR-RISK-03 — DV01/PV01 (PRODUCT-MUST)**  
Define the bump direction, bump size, price basis and sign convention. Do not report a DV01 without documenting these.

**FR-RISK-04 — Repricing verification (SHOULD)**  
Compare analytic sensitivity measures with controlled reprice bumps for representative cases.

Acceptance:
- Results are stable under smaller bump sizes within stated tolerance.
- Price/yield sensitivity direction is correct for conventional positive fixed cash flows.

## 7.8 Demand analytics

**FR-DEM-01 — Mode and provenance separation (PRODUCT-MUST)**  
Every demand input/output separates `estimation_mode` (`OBSERVED_PRICE_QUANTITY` or `ORDERBOOK_IMPLIED`) from `data_provenance` (`EMPIRICAL` or `SYNTHETIC_EXPERIMENT`); no mode or provenance is silently converted into another.

**FR-DEM-02 — Two-point observed arc elasticity (PRODUCT-MUST)**  
Implement midpoint/arc elasticity using two comparable price/quantity points. Return undefined status if price does not change or mean quantity is zero.

**FR-DEM-03 — Multi-point observed estimation (SHOULD)**  
Provide log-log regression only when sample/data sufficiency checks pass. Report sample size, distinct price levels, fit diagnostics, residual diagnostics and uncertainty method. Do not log zero/negative quantities or add arbitrary offsets.

**FR-DEM-04 — Order-book input (PRODUCT-MUST)**  
Accept quantity and reservation yield or maximum reservation price per order, with source/status and order validity.

**FR-DEM-05 — Reservation price mapping (PRODUCT-MUST)**  
Convert limit yields into prices using the same instrument contract, settlement assumptions and pricing kernel used by the main engine.

**FR-DEM-06 — Demand curve (PRODUCT-MUST)**  
Build a cumulative stepwise demand curve `Q(P) = Σ q_i × 1(P <= P_i_max)` for compatible orders.

**FR-DEM-07 — Arc elasticity on a step curve (PRODUCT-MUST)**  
Calculate interval-based arc elasticity between declared price thresholds. Do not claim a classical derivative exists at step discontinuities.

**FR-DEM-08 — Yield-to-price transformation (RESEARCH)**  
Where demand is modelled in yield space, compute price elasticity using the chain rule `d ln Q / d ln P = (d ln Q / dy) / (d ln P / dy)`, with sign and domain checks.

**FR-DEM-09 — Auction allocation (SHOULD)**  
Support configurable `MULTIPLE_PRICE` and `UNIFORM_PRICE` methods. The method must be explicit in the auction input; do not hardcode one rule for all markets or issues. Indian G-Sec examples must use the method specified by the relevant auction terms/notification. Tie-breaking, partial allocation, lot-size rounding, non-competitive bids and rejection/cut-off handling must be separately configured and tested; if a required rule is not supplied, the auction simulation must reject the incomplete configuration rather than invent it.

**FR-DEM-10 — Provenance/limitations (PRODUCT-MUST)**  
Outputs identify whether quantities are indications, submitted orders, accepted bids or executed trades. These are not interchangeable measures of demand.

Acceptance:
- Tests use known synthetic demand functions and order books.
- Estimator recovery/error is measured under controlled data generation.
- Insufficient/invalid data returns status and reason, not a fabricated coefficient.
- Synthetic outputs are prominently labelled.

## 7.9 Numerical stability and ARSC

**FR-NUM-01 — Explicit decimal context (PRODUCT-MUST)**  
Every calculation declares precision, rounding mode, exponent limits and traps. Never construct Decimal from a binary float for financial inputs.

**FR-NUM-02 — Interval primitives (RESEARCH)**  
Implement interval addition, subtraction, multiplication and division with outward rounding; division rejects intervals containing zero.

**FR-NUM-03 — Monotone transcendental enclosure (RESEARCH)**  
For supported logarithm/exponential operations, use documented correctly-rounded Decimal operations and expand the returned representable value to adjacent representable values under the same context, with implementation tests. This is a numerical enclosure for the implemented operations, not a proof of economic-model correctness.

**FR-NUM-04 — Adaptive precision (RESEARCH)**  
Start from configured base precision, calculate a price interval, round both interval endpoints to the configured quote tick/mode, and certify quote stability only if both endpoints map to the same quoted value. Otherwise increase precision up to a configured cap; if stability is still not established, return `ROUNDING_UNRESOLVED`.

**FR-NUM-05 — Certificate scope (PRODUCT-MUST)**  
ARSC certificate states inputs, precision, rounding mode, quote tick, interval method version, lower/upper values and status. It explicitly says it does not validate market data or contractual interpretation.

**FR-NUM-06 — Audit comparison (RESEARCH)**  
Compare ARSC with fixed precision runs and a higher-precision independent numerical check on a held-out suite.

Acceptance:
- Boundary test cases straddle a quote tick and trigger precision escalation.
- Stable cases certify the same result from both interval endpoints.
- Failure to certify is returned as unresolved, never silently rounded.
- Tests cover zero, negative and positive values where supported, sign changes, underflow/overflow and domain errors.

## 7.10 Receipt, hashing and replay

**FR-REC-01 — Canonical calculation payload (PRODUCT-MUST)**  
Receipt contains schema version, engine version, algorithm identifiers, canonical contract, market snapshot identity/hash, numerical context, convention fingerprint, cash-flow trace, outputs and verification results.

**FR-REC-02 — Canonical serialization (PRODUCT-MUST)**  
Keys are sorted recursively; list order is preserved; decimals are represented as canonical strings; non-finite numbers and binary floats are prohibited; text encoding and separators are fixed; semantic decimal normalization is documented.

**FR-REC-03 — Hash (PRODUCT-MUST)**  
Compute SHA-256 over the canonical calculation payload. Timestamps, random IDs and display-only metadata are outside the deterministic calculation payload unless explicitly versioned as calculation inputs.

**FR-REC-04 — Replay (PRODUCT-MUST)**  
Replay reconstructs calculation from stored inputs and compatible engine/algorithm version. It compares canonical output and stage hashes.

**FR-REC-05 — Integrity limitation (PRODUCT-MUST)**  
A hash stored beside the payload detects accidental/unauthorized change only when compared to a trusted digest. It does not authenticate the author or prevent an attacker from modifying both payload and hash. Digital signing or trusted external anchoring is future scope.

Acceptance:
- Same payload produces same digest across repeated runs in the pinned environment.
- Changing any material input changes the calculation payload/hash.
- Replaying with changed input, version or stage produces an explicit mismatch/unsupported-version outcome.

## 7.11 Research and experiment engine

**FR-RES-01 — Deterministic generators (RESEARCH)**  
Generate term sheets, convention perturbations, market snapshots and demand observations from fixed seeds and versioned generator configuration.

**FR-RES-02 — Independent ground truth (RESEARCH)**  
Ground-truth calculations must not be generated by the same production function under test. Use analytic special cases and independently generated reference vectors with documented source/version/mapping/tolerance.

**FR-RES-03 — C2D perturbations (RESEARCH)**  
Perturb one convention/term at a time initially, then run controlled factorial combinations. Record exact perturbation and affected stages.

**FR-RES-04 — Metrics (RESEARCH)**  
Measure price error, accrued-interest error, schedule mismatch, implied-yield error, reservation-price movement, demand-curve distance, elasticity difference and auction clearing difference.

**FR-RES-05 — Ablation (RESEARCH)**  
Remove one feature at a time (convention context, stub handling, ARSC, yield-price mapping, fingerprint/replay) and measure outcomes.

**FR-RES-06 — Held-out scenarios (RESEARCH)**  
Reserve schedule/convention/date combinations and generator seeds that are not used during implementation tuning.

**FR-RES-07 — Reproducible report (RESEARCH)**  
Experiment outputs include configuration, seed, dataset hash, code version, environment, metric definitions and raw result file.

Acceptance:
- Every hypothesis has a stated test and falsification condition.
- No research metric is hardcoded as an expected result.
- Negative or null findings are recorded honestly.

---

# 8. Mathematical specification and calculation contracts

This section is a contract for implementation. Each formula must be accompanied by a stated domain and convention.

## 8.1 Input representation

- Rates are decimal strings, e.g. `"0.075"` for 7.5%.
- Prices are per 100 face unless `quote_basis` specifies otherwise.
- All dates use ISO `YYYY-MM-DD`.
- Currency is an explicit ISO currency code.
- Quantity units are explicit (face amount, nominal amount, lots or another defined unit).
- Financial numbers are not accepted as JSON binary floating-point values.

## 8.2 Coupon accrual

For a fixed coupon bond with principal basis `F`, annual coupon rate `c` and period accrual factor `α_i`:

`Coupon_i = F × c × α_i`

For regular periods under a compatible convention, this may reduce to `F × c / frequency`; do not apply that shortcut to irregular stub periods unless the convention definition supports it.

## 8.3 Discounting

For the supported nominal periodic-compounding yield model:

`DF_i = (1 + y/m)^(-m × τ_i)`

`DirtyPrice_per100 = Σ_i CF_i × DF_i`

where:
- `CF_i` is the future cash flow expressed per 100 of face value.
- `y` is nominal annual yield as a decimal.
- `m` is compounding periods per year.
- `τ_i` is the year fraction from settlement to payment under the explicitly selected yield time basis.
- Domain: `1 + y/m > 0`.

Other yield conventions (effective annual, continuous, different market-specific fractional-period rules) require separate named implementations and must not silently reuse this equation.

## 8.4 Clean and dirty prices

`CleanPrice = DirtyPrice - AccruedInterest`

`DirtyPrice = CleanPrice + AccruedInterest`

The convention for accrued interest, coupon boundaries and settlement must be explicit. Release 1 is strictly cum-coupon; ex-coupon rules are excluded from Release 1 and deferred to Release 1.1.

## 8.5 Price-to-yield solving

Define a price function `P(y)` under a fixed contract, settlement and yield convention. For ordinary fixed positive cash flows over the valid periodic-compounding domain, price is decreasing in yield. Use a bracketed solver; use Newton steps only when they remain inside the bracket and improve the solution. Bisection provides the safe fallback.

Return convergence metadata: iterations, final bracket, final price residual, yield residual/tolerance and solver path.

## 8.6 Duration, convexity and DV01

For finite-difference risk measures, document bump `h`, whether the result uses clean or dirty price, and units. A central-difference approximation may be used for modified duration/convexity, but it must be validated against smaller bumps and analytic formulas for cases where those are available.

A practical DV01 definition for this product is:

`DV01_down = P(y - 0.0001) - P(y)`

for a one-basis-point downward yield shift, subject to the valid yield domain. Report the sign convention and quote basis. Do not use the word DV01 without this definition.

## 8.7 Observed arc elasticity

For two comparable positive-price observations `(P1,Q1)` and `(P2,Q2)`:

`ε_arc = [(Q2-Q1)/((Q1+Q2)/2)] / [(P2-P1)/((P1+P2)/2)]`

Requirements:
- `P1` and `P2` are positive and distinct.
- Mean quantity is nonzero.
- Observations use a consistent quantity unit and comparable context.
- The signed elasticity is reported; absolute magnitude may be reported separately.
- If observations are not comparable, the result is rejected or flagged.

## 8.8 Multi-point demand regression

Optional estimator:

`ln(Q) = a + ε ln(P) + error`

Only positive `Q` and `P` are eligible. The result is an estimated association under the fitted sample/model, not automatically a causal demand response. Report sample size, distinct prices, residual diagnostics, standard-error/interval method and limitations. Do not add arbitrary constants to make zero quantities loggable.

## 8.9 Order-book-implied demand

For investor order `i` with quantity `q_i` and maximum acceptable price `P_i_max`:

`Q(P) = Σ_i q_i × I(P ≤ P_i_max)`

For a yield-limited order, compute `P_i_max` through the same contract/pricing kernel, ensuring consistent price basis, settlement and yield convention.

The resulting curve is a step function. Report arc elasticity between selected distinct price thresholds. Do not claim a point derivative at a jump.

## 8.10 Yield-space transformation

Where a smooth demand model is estimated in yield space and price is a differentiable function of yield:

`ε_price = (d ln Q / dy) / (d ln P / dy)`

Check the denominator is nonzero and that the derivative is evaluated in a valid domain. The transformation is a chain-rule identity, not an empirical guarantee.

## 8.11 ARSC interval method

Represent a computed value by `[x_L,x_U]` intended to enclose the exact value under the implemented numeric model.

- Basic interval arithmetic uses outward rounding (lower operations toward negative infinity; upper operations toward positive infinity).
- Division is allowed only when the denominator interval excludes zero.
- `ln([a,b])` requires `a > 0`; use monotonicity and conservative neighboring representable Decimal values around correctly rounded endpoint results.
- `exp([a,b])` uses monotonicity similarly.
- Interval multiplication uses min/max of all endpoint products.
- Every operation tracks context precision and exceptions/flags.

For quote tick `t` and configured rounding mode `R`, define `round_to_tick(x,t,R) = t × round_to_integer(x/t,R)`. Certify the displayed quote only when `round_to_tick(x_L,t,R) == round_to_tick(x_U,t,R)`.

If not equal, increase precision according to configured sequence up to maximum. If still not equal, return `ROUNDING_UNRESOLVED`.

**Certificate boundary:** ARSC is evidence about numerical rounding stability of the implemented calculation under the declared assumptions. It does not prove correct term-sheet interpretation, correct market inputs, correct economics or absence of software defects in the interval implementation. The interval primitives themselves require independent tests and audit.

---

# 9. Research contribution and methodology

## 9.1 Research positioning

Indenture is an applied computational-finance and software-engineering research project. It does not claim to create a new foundational pricing theory or a new general theory of elasticity.

The defensible contribution is a reproducible experimental framework connecting:

1. contractual convention interpretation;
2. schedule and cash-flow generation;
3. price and implied-yield calculation;
4. yield-to-price conversion of investor reservation thresholds;
5. demand-curve and elasticity measurement; and
6. numerical quote-rounding stability.

A literature review must be completed before making a novelty claim. Existing work already studies price elasticity in sovereign-bond auctions and corporate-bond primary markets. [R7, R8] The 2026 corporate-bond paper is a working paper/preprint in the cited SSRN record and must not be described as peer-reviewed unless its publication status is independently confirmed.

## 9.2 Research questions

- **RQ1:** Under what bond structures and date/convention combinations do incorrect contractual assumptions materially change accrued interest, cash flows and price?
- **RQ2:** How do convention-induced price/yield changes propagate into investor reservation prices, cumulative demand curves, elasticity estimates and auction-clearing outcomes?
- **RQ3:** Can adaptive interval evaluation determine whether a computed price maps to one stable market quote increment, and what is its runtime overhead versus fixed precision?
- **RQ4:** Under what order-book conditions do two-point arc elasticity and multi-point estimators recover known synthetic demand parameters accurately or fail?
- **RQ5:** Which Indenture verification components detect which classes of injected defects, and which defects remain undetected?

## 9.3 Hypotheses and falsification

| Hypothesis | Expected relationship | Falsification/qualification |
|---|---|---|
| H1 Convention sensitivity | Irregular schedules, leap-year/month-end boundaries and settlement interactions may exhibit greater error under wrong convention substitution than regular cases | If errors are negligible in tested configurations, report that; do not force a positive result |
| H2 Downstream propagation | Contractual misinterpretation can alter reservation prices and downstream demand outcomes | If a convention change leaves the demand curve unchanged for a particular case, report the reason and boundary |
| H3 Adaptive quote stability | ARSC can certify some quotes at lower precision than the maximum configured precision and identify ambiguous boundary cases | If it always escalates or costs more without benefit, report the limitation |
| H4 Estimator sensitivity | Estimator accuracy depends on price dispersion, order-book depth, heterogeneity, concentration and data noise | Report scenario-specific results, including poor recovery |
| H5 Test effectiveness | Independent/metamorphic/conformance tests detect injected faults beyond a small fixed golden set | Record undetected mutations and improve tests; do not hide them |

## 9.4 C2D — Convention-to-Demand error propagation

### Ground-truth design

Create a baseline dataset of supported bond contracts and market inputs. Validate a representative sample with analytic calculations and independent external reference fixtures. The baseline contract is the ground-truth scenario for the experiment; it must not be generated by a deliberately perturbed production code path.

### Perturbation families

- Wrong day-count variant.
- Wrong stub direction/length.
- EOM flag changed.
- Business-day adjustment changed.
- Settlement lag/date changed.
- Yield compounding frequency changed.
- Cash-flow coupon period misinterpreted.

Only one factor should be changed in initial one-factor experiments. Then use a documented factorial subset to evaluate interactions.

### Propagation stages

1. Contract/schedule difference.
2. Year-fraction difference.
3. Coupon/accrued-interest difference.
4. Dirty/clean price difference.
5. Implied-yield difference.
6. Reservation-price difference for each investor order.
7. Cumulative demand-curve difference.
8. Elasticity difference.
9. Auction allocation/clearing price/yield difference, where applicable.

### Metrics

- Cash-flow date mismatch count.
- Accrued-interest absolute/relative difference.
- Price error in currency per 100 and basis points of price.
- Implied-yield error in basis points.
- Reservation-price displacement by order and aggregate.
- Normalized integrated absolute difference between cumulative demand curves over a fixed common price grid.
- Signed/absolute elasticity difference.
- Clearing-price and clearing-yield difference.

### Experiment controls

- Fixed random seeds.
- Scenario generator and schema versions.
- Same investor book applied to baseline and perturbed pricing.
- Disjoint development/held-out scenario families.
- Repeated seeds for stochastic demand generators.
- Confidence intervals only where the sampling design justifies them.
- Preserve raw scenario outputs; do not report only aggregate averages.

## 9.5 ARSC — Adaptive Rounding Stability Certificate experiment

Compare:

- Fixed precision 28.
- Fixed precision 50.
- Fixed precision 100.
- Adaptive precision sequence (configurable, e.g. 50/80/120/180/256).

Measure:
- Agreement with a higher-precision/independent reference on the test corpus.
- Quote-rounding ambiguity rate.
- Certificate success/unresolved rate.
- Average and maximum precision used.
- Escalation frequency.
- Runtime per valuation and batch throughput.
- Interval width relative to quote tick.

The precision sequence is a proposed configuration, not a claim that any one starting precision is universally sufficient.

## 9.6 Demand experiment design

Synthetic demand generators must have independent known parameters and must not use the production estimator as their ground-truth generator.

Required generator families:

1. Isoelastic demand: `Q(P) = A × P^ε`.
2. Yield-space exponential demand: `Q(y) = A × exp(βy)`.
3. Heterogeneous investor cohorts with distinct reservation yields/quantities.
4. Concentrated demand dominated by a small number of orders.
5. Stress demand with reduced capacity and shifted reservation yields.
6. Noisy/rounded observations and sparse price levels.

Hold out entire generator configurations and seeds from estimator tuning.

## 9.7 Ablation study

Remove one component at a time and compare:

- No contract-aware convention context.
- No stub-aware schedule handling.
- Fixed precision only (no ARSC).
- Yield-to-price mapping replaced by simplistic price proxy.
- No independent verification.
- No receipt/fingerprint check.

Measure correctness, numerical stability, demand distortion, defect detection and runtime. An ablation demonstrates the effect of a feature under the tested setup; it does not prove universal superiority.

## 9.8 Literature/novelty statement

Acceptable statement:

> “Indenture presents an applied, reproducible framework for measuring how bond-contract convention perturbations propagate into valuation and demand analytics, alongside an interval-based quote-rounding stability method. The work integrates established financial and numerical methods and evaluates their interaction through controlled experiments.”

Unacceptable statements:

- “The world's first bond pricing engine.”
- “A new bond-pricing formula.”
- “SHA-256 proves the price is correct.”
- “ARSC certifies the entire financial valuation.”
- “Simulated order-book elasticity is actual investor demand.”

---

# 10. System architecture

## 10.1 Architectural style

Use a modular monolith with a pure financial core and thin adapters.

Rationale:
- The challenge evaluates correctness, reproducibility and performance, not the number of deployed services.
- A pure computation core can be tested without database/network state.
- A modular monolith reduces operational failure modes and makes a clean one-command execution easier.
- Process-based batch execution can be added behind a stable batch interface after sequential correctness is established.

## 10.2 Layers

1. **Input adapters:** CLI/JSON/file interfaces.
2. **Schema/semantic validation:** Pydantic models and typed domain errors.
3. **Domain contract:** immutable canonical bond representation and provenance.
4. **Financial rules:** convention registry, calendars, schedule and day-count engines.
5. **Valuation core:** cash flows, yield pricing, yield solver and risk analytics.
6. **Demand analytics:** observed demand and order-book-implied demand.
7. **Numerical assurance:** interval primitives and ARSC.
8. **Verification:** golden references, conformance, invariants, metamorphic and differential tests.
9. **Evidence:** receipt serialization, hash, replay and comparison.
10. **Research:** scenario generators, C2D, ablations and report generation.
11. **Batch/performance:** sequential path, process pool, benchmarks.

## 10.3 Dependency direction

- Domain objects must not import CLI, file-system or research modules.
- Pricing code must not depend on Pydantic; schema adapters compile into domain objects.
- Research modules call the production engine through stable public interfaces.
- Tests may import internals where required, but public behavior is tested through domain functions/CLI.
- Receipt logic serializes outputs; it must not change the financial calculation.
- External reference libraries are not required at production runtime. Independent reference values are stored as provenance-rich fixtures.

## 10.4 Core module responsibilities

| Module | Responsibility | Must not do |
|---|---|---|
| `schema/` | Parse/validate JSON and produce typed errors | Calculate bond price |
| `domain/` | Canonical immutable financial terms | Read files or global mutable state |
| `conventions/` | Day-count/business-day/roll rule algorithms and registry | Generate arbitrary hidden defaults |
| `schedule/` | Unadjusted periods and adjusted payment dates | Calculate present value |
| `marketdata/` | Validate observations and create immutable snapshots | Silently impute values |
| `cashflows/` | Generate contractual coupons/redemption | Discount cash flows |
| `pricing/` | Price/solve yield under explicit convention | Interpret raw JSON |
| `risk/` | Duration/convexity/DV01 | Use undocumented bumps |
| `demand/` | Estimate/construct demand curves | Mix observed and synthetic provenance |
| `numerics/` | Interval operations and quote stability | Claim model correctness |
| `verification/` | Golden/conformance/invariant/differential checks | Suppress mismatches |
| `receipts/` | Canonical evidence and digest | Claim digest is authentication |
| `replay/` | Re-execute and compare | Substitute a different engine version silently |
| `research/` | Controlled experiments and metrics | Hardcode conclusions |
| `batch/` | Sequential/process-pool orchestration | Change financial calculations |

## 10.5 Proposed repository structure

```text
Indenture/
├── README.md
├── SUBMISSION.md
├── docs/
│   ├── product/PRD.md
│   ├── architecture/README.md
│   ├── research/RESEARCH.md
│   └── ...
├── pyproject.toml
├── uv.lock
├── Dockerfile
├── Makefile
├── src/indenture/
│   ├── schema/
│   ├── domain/
│   ├── compiler/
│   ├── provenance/
│   ├── conventions/
│   │   ├── day_count/
│   │   └── calendars/
│   ├── schedule/
│   ├── marketdata/
│   ├── cashflows/
│   ├── pricing/
│   ├── risk/
│   ├── demand/
│   │   ├── observed/
│   │   ├── orderbook/
│   │   └── diagnostics/
│   ├── numerics/
│   ├── verification/
│   ├── receipts/
│   ├── replay/
│   ├── research/
│   ├── batch/
│   └── cli.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── golden/
│   ├── conformance/
│   ├── invariant/
│   ├── metamorphic/
│   ├── differential/
│   ├── numerical/
│   ├── demand/
│   ├── adversarial/
│   ├── concurrency/
│   └── replay/
├── datasets/
│   ├── sample/
│   ├── synthetic/
│   └── reference/
├── experiments/
│   ├── c2d/
│   ├── precision/
│   ├── demand/
│   ├── ablation/
│   └── performance/
├── reports/
│   ├── figures/
│   └── benchmark-results/
└── scripts/
```

---

# 11. Data contracts and JSON examples

These are illustrative schemas. The implementation must validate them and document versioning.

## 11.1 Term-sheet example

```json
{
  "schema_version": "1.0",
  "instrument_id": "PB-GOV-001",
  "instrument_type": "FIXED_RATE_BULLET",
  "currency": "INR",
  "face_value_per_unit": "100.00",
  "coupon_rate": "0.0725",
  "coupon_frequency_per_year": 2,
  "issue_date": "2025-01-15",
  "accrual_start_date": "2025-01-15",
  "first_coupon_date": "2025-07-15",
  "maturity_date": "2030-01-15",
  "schedule": {
    "generation_direction": "BACKWARD",
    "roll_convention": "DAY_15",
    "end_of_month": false,
    "stub_rule": "NONE",
    "business_day_convention": "MODIFIED_FOLLOWING",
    "calendar_id": "EXAMPLE_INR_CALENDAR",
    "calendar_version": "2026.1"
  },
  "accrual_day_count": "30_360_US_NASD",
  "settlement": {
    "settlement_date": "2026-02-10",
    "settlement_lag_business_days": null
  },
  "yield_convention": {
    "method": "NOMINAL_PERIODIC",
    "compounding_frequency_per_year": 2,
    "time_basis": "30_360_US_NASD"
  },
  "quote": {
    "basis": "PER_100_FACE",
    "tick": "0.0001",
    "rounding_mode": "ROUND_HALF_UP"
  },
  "provenance": {
    "term_sheet_source": "sample_dataset",
    "source_reference": "fixtures/bonds/PB-GOV-001.json"
  }
}
```

Notes:
- Do not assume this illustrative contract reflects a specific real security.
- If the product convention requires a field not present, reject or extend the schema.
- The example's `30_360_US_NASD` is a selected test convention, not a universal Indian market default.
- A direct settlement date and a settlement lag are mutually exclusive unless a documented precedence rule is introduced; this example intentionally sets the lag to null.

## 11.2 Market snapshot example

```json
{
  "snapshot_schema_version": "1.0",
  "snapshot_id": "MD-SAMPLE-0001",
  "instrument_id": "PB-GOV-001",
  "observed_at": "2026-12-04T10:00:00+05:30",
  "received_at": "2026-12-04T10:00:02+05:30",
  "data_type": "YIELD",
  "value": "0.0690",
  "unit": "DECIMAL_ANNUAL_YIELD",
  "currency": "INR",
  "source": "SYNTHETIC_SAMPLE",
  "quality_metadata": {
    "is_synthetic": true,
    "quality_policy_id": "SAMPLE-MARKET-POLICY",
    "quality_policy_version": "1.0"
  }
}
```

## 11.3 Investor order example

```json
{
  "order_id": "ORD-001",
  "instrument_id": "PB-GOV-001",
  "quantity": "1000000",
  "quantity_unit": "FACE_AMOUNT",
  "limit_type": "MINIMUM_YIELD",
  "minimum_yield": "0.0710",
  "valid_from": "2026-12-04T10:00:00+05:30",
  "valid_until": "2026-12-04T12:00:00+05:30",
  "source_type": "SYNTHETIC_ORDERBOOK",
  "is_synthetic": true
}
```

The reservation price must be calculated from the same bond terms and price/yield convention as the valuation engine. Order quantity units must match before aggregation.

## 11.4 Receipt structure

```json
{
  "receipt_schema_version": "1.0",
  "engine_version": "git-sha-or-release-version",
  "algorithm_versions": {
    "schedule": "1.0",
    "day_count": "1.0",
    "pricing": "1.0",
    "arsc": "1.0"
  },
  "calculation_payload": {
    "canonical_contract": {},
    "market_snapshot_hash": "...",
    "convention_fingerprint": "...",
    "numerical_policy": {
      "precision": 50,
      "rounding_mode": "ROUND_HALF_EVEN",
      "quote_tick": "0.0001"
    },
    "cashflow_trace": [],
    "valuation_result": {},
    "verification_result": {}
  },
  "calculation_hash": "sha256:...",
  "non_deterministic_metadata": {
    "created_at": "2026-12-04T10:00:03+05:30",
    "run_id": "..."
  }
}
```

The hash is computed over the canonical `calculation_payload` plus explicitly included version identifiers. Non-deterministic metadata is kept outside that payload unless it is intentionally a calculation input. Define decimal canonicalization precisely, including negative zero and trailing zeros. A trusted digest must be retained separately if the goal is to detect tampering by an actor who can rewrite both receipt and hash.

---

# 12. CLI and execution contract

## 12.1 Required commands

Proposed CLI interface:

```bash
indenture price --termsheet fixtures/bonds/example.json --market fixtures/market/example.json --out out/receipt.json
indenture batch --manifest fixtures/batch/sample_batch.json --out out/batch_results.json
indenture replay --receipt out/receipt.json
indenture verify --receipt out/receipt.json
indenture demand observed --input fixtures/demand/observed_sample.json
indenture demand orderbook --input fixtures/demand/orderbook_sample.json
indenture research run --suite c2d --config experiments/c2d/config.json
indenture benchmark --config experiments/performance/config.json
```

## 12.2 Make targets

```bash
make run
make test
make test-fast
make bench
make research-c2d
make research-precision
make research-demand
make docker-test
make clean
```

## 12.3 `make run` acceptance

`make run` must:

1. Start from the documented clean environment.
2. Avoid external API calls and live market-data dependencies.
3. Validate at least 20 deterministic sample term sheets/cases.
4. Include regular and irregular schedules and boundary-date examples.
5. Produce cash-flow traces and prices.
6. Demonstrate clean/dirty price reconciliation.
7. Demonstrate price-to-yield round-trip on selected cases.
8. Run a trimmed conformance/property smoke test.
9. Generate receipts and replay at least one.
10. Demonstrate a tampered-receipt mismatch.
11. Demonstrate both demand modes with labelled synthetic fixtures.
12. Print a concise conformance/test summary and small benchmark.
13. Finish within 180 seconds in the specified evaluation container.

The full property-test suite and large research benchmarks run through separate commands.

---

# 13. Non-functional requirements

## 13.1 Determinism and reproducibility

- No unseeded randomness in committed fixtures or research runs.
- No reliance on local timezone or locale defaults.
- No reliance on machine-specific holiday data.
- Explicit Decimal context per calculation/worker.
- Stable iteration and sorting rules.
- Stable JSON canonicalization.
- Versioned schedule, convention, pricing, ARSC and receipt algorithms.
- Store Python version, dependency lock hash and Git commit in run metadata.

## 13.2 Performance

- Benchmark single and batch workloads.
- Report cold and warm execution separately where relevant.
- Report p50/p95/p99 latency, throughput, CPU, memory, batch size and concurrency.
- Separate kernel timing from end-to-end CLI timing.
- Compare sequential processing with process-based parallel processing.
- Introduce multiprocessing only above a measured batch-size threshold.
- Preserve result ordering and deterministic errors.
- Each worker initializes its own Decimal context; never assume parent context carries into worker processes.
- Avoid unbounded process creation or loading all large datasets into memory without limits.

## 13.3 Reliability and failure handling

- One malformed term sheet cannot corrupt another request.
- A failed valuation does not emit a success receipt.
- An independent verification mismatch is visible and prevents a `VERIFIED` status.
- Unresolved ARSC status is not converted to a stable quote.
- Insufficient elasticity data returns a typed status.
- Batch output includes per-item status and aggregate summary.

## 13.4 Security and input hygiene

- Treat input JSON and file names as untrusted.
- No `eval`, arbitrary code execution or dynamic imports from user input.
- Restrict input file sizes and numeric magnitude/exponent ranges.
- Reject non-finite numbers and invalid timestamps.
- Do not log secrets or unneeded personal data.
- No credentials or API keys in repository.
- No unsupported data downloads at runtime.

## 13.5 Maintainability

- Type hints on public interfaces.
- Immutable domain objects where practical.
- Clear separation of domain, schema, pricing, research and adapters.
- Each algorithm has a mathematical specification and tests.
- Stable error codes.
- Code formatting/linting and static type checks where feasible.
- No dependency added without a written reason.

---

# 14. Testing and verification strategy

## 14.1 Test pyramid

1. **Unit tests:** individual date, fraction, schedule, cash-flow, pricing, interval and hash functions.
2. **Integration tests:** full term sheet to receipt; batch; demand book to elasticity.
3. **Golden/reference tests:** independently checked expected values.
4. **Property-based tests:** generated dates, coupons, yields and valid parameter ranges.
5. **Metamorphic tests:** financial relationships without requiring a known final answer for every generated case.
6. **Conformance tests:** convention registry and convention-specific axioms.
7. **Differential tests:** compare compatible cases with independent library/reference fixtures.
8. **Adversarial tests:** malformed terms, pathological schedules, extreme values and stale/conflicting data.
9. **Concurrency tests:** sequential/parallel equality, deterministic order and worker error isolation.
10. **Mutation/fault-injection tests:** measure whether tests detect intentionally introduced defects.

## 14.2 Invariant register

| ID | Invariant | Test evidence |
|---|---|---|
| INV-01 | Fixed versioned inputs and calculation configuration yield identical canonical output | `test_replay_is_deterministic` |
| INV-02 | Every supported contractual coupon period is represented exactly once | `test_schedule_has_no_missing_or_duplicate_periods` |
| INV-03 | Bullet principal is redeemed exactly once at maturity | `test_bullet_principal_redeemed_once` |
| INV-04 | Dirty price equals clean price plus accrued interest under the selected supported convention | `test_clean_dirty_reconciliation` |
| INV-05 | For positive fixed cash flows, price decreases as yield increases within the valid domain | `test_price_monotonic_in_yield` |
| INV-06 | Payment-date adjustment follows the selected calendar and business-day rule without altering unadjusted accrual dates | `test_schedule_date_adjustments` |
| INV-07 | Invalid/stale required market data cannot silently pass | `test_market_trust_gate_rejects_invalid_required_data` |
| INV-08 | Precision and quote rounding follow the declared policy | `test_rounding_policy_is_explicit` |
| INV-09 | One valuation uses one immutable market snapshot | `test_valuation_binds_single_snapshot` |
| INV-10 | Receipt/replay/cache identity includes all material convention and algorithm versions | `test_fingerprint_prevents_incompatible_replay` |
| INV-11 | Parallel batch output equals sequential output and preserves input order | `test_parallel_equals_sequential` |
| INV-12 | Verification mismatches and unresolved numerical stability are never reported as success | `test_verification_failure_blocks_verified_status` |

Additional properties:
- Scaling notional by factor `k` scales currency cash flows and currency value by `k`; price per 100 remains unchanged.
- Under matched regular coupon, settlement, compounding and schedule conventions, a par bond at coupon yield prices at par.
- Price-to-yield-to-price round-trip returns the original input within declared numerical tolerance.
- A valid convention configuration hashes deterministically; a material convention change changes the fingerprint.
- A new convention cannot be marked supported unless required conformance/golden tests exist.
- Demand curve is non-increasing in price for non-negative order quantities.

Do not apply a property outside its stated domain. For example, par-at-coupon is not a universal rule across arbitrary stubs, dates and yield conventions.

## 14.3 Independent reference policy

Reference fixtures must record:
- Reference engine/tool and exact version.
- Exact input values and convention mapping.
- Output values and units.
- Date/schedule settings.
- Tolerance and reason.
- Date generated and reviewer.

Use analytic special cases and independently checked external vectors. An external library is a reference only for the exact convention/product subset that it supports and whose mapping has been verified. Do not treat a library as a universal oracle.

## 14.4 AI-assisted development quality control

Maintain `AI_AUDIT_LOG.md` throughout implementation. For every significant AI-generated suggestion that affects financial correctness, record prompt/context, proposed logic, review method, test/failure, correction and final decision. Yubi specifically requires at least one real example of flawed AI-generated logic/assumption and the diagnosis/fix. Never invent or stage a fake mistake. If no genuine issue occurs, document the actual development evidence and seek a real review finding rather than fabricating one.

---

# 15. Phase-by-phase implementation plan — tasks and subtasks

Every phase ends with a gate. Do not proceed by merely writing code; satisfy the exit criteria.

## Phase 0 — Product, research and requirement baseline

**Objective:** convert the Yubi challenge into a precise scope, identify ambiguities and freeze the project thesis.

### Tasks

**P0-T1 Source extraction and requirement mapping**
- P0-T1.1 Extract Problem 1 wording from [S1].
- P0-T1.2 Extract all repository/one-command/dependency/test/freeze requirements.
- P0-T1.3 Extract eight SUBMISSION.md sections and 800-word cap.
- P0-T1.4 Extract evaluation weights.
- P0-T1.5 Build traceability map from Yubi requirement to product requirement, test and evidence.

**P0-T2 Ambiguity resolution**
- P0-T2.1 Ask coordinator what “price elasticity of demand” means in evaluation.
- P0-T2.2 Ask whether input data contains term sheets, market data, historical price/quantity data, investor order books or benchmark outputs.
- P0-T2.3 Ask which bond markets/currencies/conventions are expected.
- P0-T2.4 Ask whether sample data format/schema is prescribed.
- P0-T2.5 Record response or mark each point as an explicit project assumption.

**P0-T3 Research charter**
- P0-T3.1 Write RQ1–RQ5 and H1–H5.
- P0-T3.2 Record the limited novelty claim.
- P0-T3.3 Define C2D, ARSC and demand-analysis contributions.
- P0-T3.4 Define what would falsify each hypothesis.

**P0-T4 Scope freeze**
- P0-T4.1 Freeze core instruments/conventions.
- P0-T4.2 Freeze excluded products/features.
- P0-T4.3 Freeze Python version and dependency approach.
- P0-T4.4 Create initial risk register.

### Deliverables
`PRD.md`, `RESEARCH.md` skeleton, source traceability matrix, coordinator questions and assumptions register.

### Exit criteria
Every Yubi requirement is mapped; unknowns are labelled; no unsupported feature is represented as mandatory; initial scope is approved.

## Phase 1 — Fixed-income domain and mathematical specification

**Objective:** understand and define every formula before implementation.

### Tasks

**P1-T1 Bond lifecycle**
- P1-T1.1 Distinguish issue, trade, settlement, accrual, payment and maturity dates.
- P1-T1.2 Document face value, coupon, frequency, principal basis and currency.
- P1-T1.3 Define quoted price per 100 versus total trade consideration.
- P1-T1.4 Document clean/dirty/accrued-interest relationship and scope limits.

**P1-T2 Convention research**
- P1-T2.1 Write exact algorithm for each supported day count.
- P1-T2.2 Document date inclusion/exclusion convention.
- P1-T2.3 Document February 28/29 and month-end rules.
- P1-T2.4 Document Actual/Actual ISDA year splitting.
- P1-T2.5 Document Actual/Actual ICMA nominal reference periods and stub allocation.
- P1-T2.6 Document 30/360 US versus 30E/360 differences.
- P1-T2.7 Record authoritative/source references and reference vectors.

**P1-T3 Schedule mathematics**
- P1-T3.1 Define forward/backward schedule generation.
- P1-T3.2 Define roll dates and EOM behavior.
- P1-T3.3 Define short/long initial/final stub rules.
- P1-T3.4 Separate unadjusted schedule dates and adjusted payment dates.
- P1-T3.5 Define business-day calendars and adjustments.
- P1-T3.6 Define settlement lag calculation.

**P1-T4 Pricing mathematics**
- P1-T4.1 Define coupon amount by actual accrual fraction.
- P1-T4.2 Define supported yield convention and domain.
- P1-T4.3 Derive discount factor and dirty price.
- P1-T4.4 Define accrued interest and clean price.
- P1-T4.5 Define price-to-yield solver residual/tolerance.
- P1-T4.6 Define negative yield validity domain.
- P1-T4.7 Define numerical precision and output rounding.

**P1-T5 Risk and demand mathematics**
- P1-T5.1 Define duration/convexity/DV01 sign and bump conventions.
- P1-T5.2 Define observed arc elasticity.
- P1-T5.3 Define multi-point estimator eligibility/diagnostics.
- P1-T5.4 Define order-book reservation price.
- P1-T5.5 Define cumulative demand and interval elasticity.
- P1-T5.6 Define optional auction rules and allocation.

### Deliverables
`MATHEMATICAL_SPECIFICATION.md`, worked examples, convention comparison table and test-vector plan.

### Exit criteria
All implemented formulas have explicit domains, inputs, outputs, rounding rules and at least one worked example; ambiguous conventions are not coded by guesswork.

## Phase 2 — Project scaffold, schemas and canonical contract compiler

**Objective:** create the minimal reproducible codebase and immutable domain representation.

### Tasks

**P2-T1 Project scaffold**
- P2-T1.1 Create package/build configuration.
- P2-T1.2 Pin Python 3.12 runtime.
- P2-T1.3 Add Pydantic/pytest/Hypothesis and only justified dependencies.
- P2-T1.4 Create lock with hashes.
- P2-T1.5 Add formatting/lint/type-check commands.

**P2-T2 Input models**
- P2-T2.1 Define term-sheet schema.
- P2-T2.2 Define market-snapshot schema.
- P2-T2.3 Define settlement/yield/quote configuration.
- P2-T2.4 Define demand and order-book schema.
- P2-T2.5 Reject floats/non-finite values for monetary/rate inputs.

**P2-T3 Canonical contract compiler**
- P2-T3.1 Normalize explicit enumerations and date strings.
- P2-T3.2 Preserve raw source reference and field-level provenance.
- P2-T3.3 Validate required contextual fields.
- P2-T3.4 Build immutable contract object.
- P2-T3.5 Generate convention fingerprint from canonical settings.

**P2-T4 Typed errors**
- P2-T4.1 Define stable error codes.
- P2-T4.2 Define field/path and remediation metadata.
- P2-T4.3 Ensure batch errors remain isolated by item.

### Deliverables
Working input compiler, schemas, typed errors and first validation tests.

### Exit criteria
Valid fixtures compile identically; invalid/underspecified material terms fail clearly; raw input and canonical representation are traceable.

## Phase 3 — Convention registry, calendars and schedule compiler

**Objective:** produce correct schedule periods and date fractions.

### Tasks

**P3-T1 Registry**
- P3-T1.1 Define convention protocol/interface.
- P3-T1.2 Add stable convention IDs and versions.
- P3-T1.3 Declare context requirements and supported properties.
- P3-T1.4 Add registry enumeration test.

**P3-T2 Day-count implementations**
- P3-T2.1 Implement 30/360 US/NASD variant.
- P3-T2.2 Implement 30E/360 Euro variant.
- P3-T2.3 Implement Actual/360.
- P3-T2.4 Implement Actual/365 Fixed.
- P3-T2.5 Implement Actual/Actual ISDA.
- P3-T2.6 Implement Actual/Actual ICMA with reference schedule support.
- P3-T2.7 Add independent boundary/reference vectors.

**P3-T3 Calendar engine**
- P3-T3.1 Define calendar data schema and version.
- P3-T3.2 Implement business-day predicate.
- P3-T3.3 Implement Following, Modified Following and Preceding.
- P3-T3.4 Implement settlement lag.
- P3-T3.5 Add weekend-only test calendar and clearly labelled sample calendars.

**P3-T4 Schedule compiler**
- P3-T4.1 Generate unadjusted regular dates forward/backward.
- P3-T4.2 Implement roll/EOM logic.
- P3-T4.3 Implement short/long initial/final stubs.
- P3-T4.4 Apply business-day adjustment to payment dates.
- P3-T4.5 Preserve accrual boundaries/reference periods.
- P3-T4.6 Validate order, uniqueness and maturity coverage.

**P3-T5 Conformance harness**
- P3-T5.1 Define convention-specific mandatory tests.
- P3-T5.2 Add applicable additivity and monotonicity properties.
- P3-T5.3 Add leap-year/month-end tests.
- P3-T5.4 Require vectors before a convention becomes supported.

### Deliverables
Convention registry, six implementations, calendar module, schedule compiler and conformance test report.

### Exit criteria
Reference vectors pass; ICMA context works for regular and stub periods; schedule tests pass for EOM/leap-year/calendar/stub cases; unsupported contexts fail visibly.

## Phase 4 — Cash-flow engine and baseline yield pricer

**Objective:** generate contractual payments and calculate prices using the specified yield model.

### Tasks

**P4-T1 Cash-flow generation**
- P4-T1.1 Calculate period-specific accrual fractions.
- P4-T1.2 Generate coupon amounts.
- P4-T1.3 Generate principal redemption.
- P4-T1.4 Support zero-coupon redemption.
- P4-T1.5 Sort and validate flow ledger.

**P4-T2 Decimal numerical policy**
- P4-T2.1 Define Decimal context factory.
- P4-T2.2 Reject float construction.
- P4-T2.3 Define precision, rounding and trap policy.
- P4-T2.4 Capture arithmetic flags where relevant.
- P4-T2.5 Define canonical Decimal serializer.

**P4-T3 Yield-based pricing**
- P4-T3.1 Implement supported periodic discount factors.
- P4-T3.2 Discount each cash flow from settlement.
- P4-T3.3 Sum dirty price per 100.
- P4-T3.4 Calculate accrued interest.
- P4-T3.5 Calculate clean price.
- P4-T3.6 Emit complete cash-flow PV trace.

**P4-T4 Golden tests**
- P4-T4.1 Create analytic simple-bond examples.
- P4-T4.2 Create zero-coupon examples.
- P4-T4.3 Create premium/discount/par examples.
- P4-T4.4 Create irregular schedule examples.
- P4-T4.5 Compare selected cases with independent fixtures.

### Deliverables
Working pricing kernel and explainable cash-flow ledger.

### Exit criteria
Known prices reconcile within declared tolerance; clean/dirty identity passes; schedule-to-cash-flow completeness passes; deterministic repeated pricing passes.

## Phase 5 — Yield solver and risk analytics

**Objective:** solve the inverse pricing problem and expose risk sensitivities.

### Tasks

**P5-T1 Yield solver**
- P5-T1.1 Define valid yield domain.
- P5-T1.2 Define bracketing logic and expansion limits.
- P5-T1.3 Implement Newton proposal.
- P5-T1.4 Add bisection fallback.
- P5-T1.5 Define price/yield convergence tolerances.
- P5-T1.6 Return solver metadata and typed non-convergence.

**P5-T2 Risk measures**
- P5-T2.1 Implement Macaulay duration where supported.
- P5-T2.2 Implement modified duration.
- P5-T2.3 Implement convexity.
- P5-T2.4 Implement explicitly signed DV01/PV01.
- P5-T2.5 Validate against reprice bumps.

**P5-T3 Metamorphic tests**
- P5-T3.1 Price-yield-price round trip.
- P5-T3.2 Yield monotonicity.
- P5-T3.3 Par-condition test under matching regular assumptions.
- P5-T3.4 Notional scaling vs per-100 quote invariance.
- P5-T3.5 Precision convergence tests.

### Deliverables
Robust inverse solver and risk analytics.

### Exit criteria
All round trips converge within tolerance; negative-yield domain cases are handled; invalid targets and non-convergence are explicit; risk measures pass finite-difference checks.

## Phase 6 — Market-data trust and immutable snapshots

**Objective:** prevent mathematically correct calculations from being based on invalid or untraceable market data.

### Tasks

- P6-T1 Define quote types (clean price, dirty price, yield, discount factor) and units.
- P6-T2 Validate instrument/currency/unit compatibility.
- P6-T3 Validate timestamps and future/stale observations.
- P6-T4 Detect duplicates/conflicting observations.
- P6-T5 Define outlier policy as warning/rejection rules, not hidden clipping.
- P6-T6 Create immutable snapshot ID and content hash.
- P6-T7 Bind each valuation to exactly one snapshot.
- P6-T8 Add data-quality evidence to receipt.

### Deliverables
Trust gate with ACCEPT/WARN/REJECT, immutable snapshot schema and tests.

### Exit criteria
No required missing market value is silently substituted; every accepted/warned/rejected input has a reason and provenance.

## Phase 7 — Demand analytics: observed and order-book modes

**Objective:** handle both reasonable interpretations of Yubi's elasticity requirement without conflating them.

### Tasks

**P7-T1 Observed two-point arc elasticity**
- P7-T1.1 Validate comparable observations.
- P7-T1.2 Normalize quantity units.
- P7-T1.3 Implement midpoint formula.
- P7-T1.4 Handle zero/identical price and insufficient quantity cases.
- P7-T1.5 Report signed and absolute elasticity.

**P7-T2 Multi-point observed estimator**
- P7-T2.1 Validate positive price/quantity.
- P7-T2.2 Aggregate same-price observations only under documented rules.
- P7-T2.3 Implement log-log regression.
- P7-T2.4 Add residual/sample diagnostics and uncertainty method.
- P7-T2.5 Warn about non-comparability/endogeneity/quantity proxy limitations.

**P7-T3 Order-book-implied demand**
- P7-T3.1 Parse investor quantity and limit-yield/reservation-price orders.
- P7-T3.2 Map yield limits through the pricing kernel.
- P7-T3.3 Normalize price/quantity basis.
- P7-T3.4 Construct sorted stepwise demand curve.
- P7-T3.5 Calculate interval arc elasticity.
- P7-T3.6 Compute optional issue-clearing result under explicit auction rule.

**P7-T4 Yield-price transformation**
- P7-T4.1 Define demand model in yield space.
- P7-T4.2 Compute/approximate derivatives.
- P7-T4.3 Apply chain rule.
- P7-T4.4 Validate against finite-difference price-space estimator.

**P7-T5 Synthetic demand generator**
- P7-T5.1 Generate isoelastic demand.
- P7-T5.2 Generate yield-space exponential demand.
- P7-T5.3 Generate heterogeneous investors.
- P7-T5.4 Generate concentrated and stress books.
- P7-T5.5 Save seeds and known generator parameters.

### Deliverables
Demand engine with distinct modes, diagnostics and reproducible synthetic data.

### Exit criteria
Known synthetic parameter recovery is measured; observed and synthetic provenance cannot be confused; insufficient data is handled honestly.

## Phase 8 — ARSC adaptive numerical stability

**Objective:** determine whether the final price is robust to numerical uncertainty at the specified quote tick.

### Tasks

- P8-T1 Define interval type and invariants (`lower <= upper`).
- P8-T2 Implement outward-rounded add/subtract/multiply/divide.
- P8-T3 Implement positive-domain logarithm enclosure.
- P8-T4 Implement exponential enclosure.
- P8-T5 Implement interval discount-factor evaluation.
- P8-T6 Implement interval present-value aggregation.
- P8-T7 Implement quote-tick rounding on both endpoints.
- P8-T8 Implement adaptive precision escalation and cap.
- P8-T9 Implement unresolved status and explainability.
- P8-T10 Compare against high-precision/independent references.
- P8-T11 Benchmark fixed vs adaptive precision.

### Deliverables
ARSC module, certificate schema and numerical experiment.

### Exit criteria
Boundary tests prove stable-vs-unresolved decisions; interval enclosure tests pass; certificate limits are documented; no unsupported calculation path is labelled certified.

## Phase 9 — Evidence receipts, canonical hash and replay

**Objective:** make the valuation reproducible and inspectable.

### Tasks
- P9-T1 Define receipt schema/version.
- P9-T2 Define canonical JSON rules.
- P9-T3 Define decimal semantic normalization.
- P9-T4 Include contract, market snapshot, algorithm versions, numeric policy, cash flows and outputs.
- P9-T5 Exclude nondeterministic display metadata from calculation hash or separately hash it under another schema.
- P9-T6 Generate convention fingerprint.
- P9-T7 Generate SHA-256 calculation digest.
- P9-T8 Implement replay from receipt inputs.
- P9-T9 Implement stage hashes and mismatch diagnosis.
- P9-T10 Document authenticity limits and trusted-digest requirement.

### Deliverables
Receipt/replay subsystem and forensic comparison output.

### Exit criteria
Repeated identical inputs produce identical digest; material changes create mismatch; receipt replay is complete and version-aware.

## Phase 10 — Verification, adversarial testing and fault injection

**Objective:** provide evidence that the engine detects realistic failures.

### Tasks
- P10-T1 Complete 12 named invariants.
- P10-T2 Add convention-specific conformance tests.
- P10-T3 Add broad Hypothesis strategies for dates/rates/frequencies.
- P10-T4 Add financial metamorphic relations with explicit domains.
- P10-T5 Add golden/reference suite.
- P10-T6 Add differential test subset against an independent reference.
- P10-T7 Add malformed/oversized/extreme input tests.
- P10-T8 Inject known day-count/schedule/cash-flow/receipt defects in test-only versions.
- P10-T9 Measure fault/mutation detection and document survivors.
- P10-T10 Ensure verification mismatches block VERIFIED status.

### Deliverables
Full test report, fault-injection report and invariant traceability table.

### Exit criteria
Critical financial and receipt defects are detected by tests; unresolved defects are documented; all standard tests pass.

## Phase 11 — C2D research experiments and ablation

**Objective:** test the main applied research contribution.

### Tasks
- P11-T1 Freeze scenario generator and seeds.
- P11-T2 Create baseline contract/market corpus.
- P11-T3 Create convention perturbation families.
- P11-T4 Run baseline and perturbed valuations.
- P11-T5 Map resulting prices to identical investor demand books.
- P11-T6 Calculate downstream demand/elasticity/clearing differences.
- P11-T7 Create stratified held-out scenarios.
- P11-T8 Run one-factor and factorial subset experiments.
- P11-T9 Run ablation experiments.
- P11-T10 Calculate distributions, confidence intervals where justified, heatmaps and tables.
- P11-T11 Write findings and limitations, including null/negative findings.

### Deliverables
C2D reproducible results, figures, raw CSV/JSON outputs and `EXPERIMENT_RESULTS.md`.

### Exit criteria
Every figure/table can be reproduced from committed config, seed, data and code; no conclusion is presented without supporting outputs.

## Phase 12 — Performance, batch execution and scalability

**Objective:** establish actual high-throughput behaviour and identify bottlenecks.

### Tasks
- P12-T1 Define representative simple/complex workload mixes.
- P12-T2 Implement deterministic sequential batch mode.
- P12-T3 Implement process-pool batch mode.
- P12-T4 Initialize Decimal context in every worker.
- P12-T5 Preserve input/result order and per-item status.
- P12-T6 Benchmark process serialization/startup overhead.
- P12-T7 Determine break-even batch threshold empirically.
- P12-T8 Benchmark 1k/10k/100k case sets as feasible.
- P12-T9 Report P50/P95/P99, throughput, CPU, memory and error rate.
- P12-T10 Perform 10x workload analysis.
- P12-T11 Profile schedule generation, Decimal transcendental operations, yield solver and receipt serialization.
- P12-T12 Optimize only measured bottlenecks and rerun correctness tests.

### Deliverables
Benchmark scripts, raw outputs, environment manifest and scalability section.

### Exit criteria
Sequential/parallel outputs match; benchmark is reproducible; bottlenecks and remediation are evidence-based.

## Phase 13 — Integration, Docker, documentation and submission

**Objective:** deliver the exact repository and frozen commit requested by Yubi.

### Tasks

**P13-T1 Integration**
- P13-T1.1 Integrate CLI and all core modules.
- P13-T1.2 Validate sample dataset end-to-end.
- P13-T1.3 Ensure no experimental module contaminates production imports.
- P13-T1.4 Validate all exit/error codes.

**P13-T2 Reproducible environment**
- P13-T2.1 Pin Python runtime version.
- P13-T2.2 Pin base image by immutable digest if Docker is used.
- P13-T2.3 Pin direct/transitive dependencies with hashes.
- P13-T2.4 Build from clean environment.
- P13-T2.5 Ensure no live API/network is required at run time.

**P13-T3 One-command routine**
- P13-T3.1 Implement `make run`.
- P13-T3.2 Include sample price, receipt, replay, conformance and small benchmark.
- P13-T3.3 Measure from a clean evaluation container.
- P13-T3.4 Confirm completion within 180 seconds.

**P13-T4 Documentation**
- P13-T4.1 Write README with problem, features, architecture, setup, run commands and examples.
- P13-T4.2 Write mathematical specification.
- P13-T4.3 Write research protocol/results.
- P13-T4.4 Complete AI audit log truthfully.
- P13-T4.5 Write SUBMISSION.md within 800 words and exactly eight required sections.

**P13-T5 Repository hygiene**
- P13-T5.1 Remove generated files/secrets/unnecessary dependencies.
- P13-T5.2 Run tests from a fresh clone.
- P13-T5.3 Verify public/reviewer access.
- P13-T5.4 Confirm problem number/title/candidate/college/roll details.
- P13-T5.5 Record exact commit SHA.
- P13-T5.6 Freeze submitted branch before cutoff.

### Deliverables
Runnable repository, README, SUBMISSION.md, Dockerfile/lockfile, src, tests, research outputs and exact commit SHA.

### Exit criteria
All YUBI-MANDATORY requirements pass; final repository is accessible; no post-cutoff commits.

---

# 16. Benchmark plan

## 16.1 Workloads

- Single regular fixed-rate bond.
- Single irregular/stub bond.
- Month-end/leap-year schedule.
- Negative-yield valid-domain case.
- Batch of 1,000 standard bonds.
- Batch of 10,000 bonds.
- Batch of 100,000 bonds where environment allows.
- Mixed simple/complex workload.
- Receipt generation on/off comparison.
- ARSC fixed/adaptive precision comparison.
- Sequential/process-pool comparison.

## 16.2 Metrics

- Throughput (valuations/second).
- P50/P95/P99 latency.
- Maximum/average memory.
- CPU utilization.
- Batch serialization time.
- Process start-up overhead.
- Receipt generation overhead.
- ARSC overhead and escalation rate.
- Error/rejection rate.
- Correctness parity across modes.

## 16.3 Benchmark protocol

- Record CPU, RAM, OS, Python build, container image digest and dependency lock hash.
- Separate cold start from warmed benchmark.
- Use warm-up rounds for repeated timing where appropriate.
- Run multiple repetitions and report median and spread.
- Fix workload ordering and random seeds.
- Preserve raw results.
- Do not compare runs across different environments without declaring the difference.
- Use a profiler to identify bottlenecks; do not infer a CPU hot spot from intuition.

## 16.4 Ten-times scalability analysis

Analyze at least:
- Input and schedule memory growth.
- Cash-flow object allocation.
- Decimal logarithm/exponential cost.
- Yield solver iteration count.
- Receipt serialization/hash cost.
- Process serialization and IPC.
- Demand curve sorting/aggregation cost.

Possible remediation must be tied to measured evidence: bounded streaming batches, schedule cache keyed by canonical contract/fingerprint, less allocation in inner loops, process pool threshold, precompiled reference periods or separate slow/fast numerical paths. Cache keys must include every material convention and market-data version; cache must never return an incompatible price.

---

# 17. Submission package and exact checklist

## 17.1 Repository top level

At minimum, satisfy Yubi's expected structure:

```text
Indenture/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── pyproject.toml / uv.lock
├── src/
└── tests/
```

Additional research/docs/fixtures/benchmarks directories are permitted and recommended.

## 17.2 README requirements

- Project title and selected problem statement identifier.
- Problem definition and concise product pitch.
- Supported scope and explicit exclusions.
- Architecture flow diagram.
- Technology stack and pinned environment.
- One-command run instruction.
- Test and benchmark commands.
- Sample input/output.
- Explanation of receipts/replay.
- Explanation of demand modes and provenance.
- Known limitations.
- Repository/commit information.

## 17.3 SUBMISSION.md — Yubi's required eight-section structure

Strict maximum: 800 words. Keep section headings aligned with the challenge brief.

1. **Problem Definition** — state understanding of deterministic high-throughput bond pricing and the supported domain.
2. **Solution Approach with usecase** — user workflow, core choices and trade-offs.
3. **User Interface Design wherever applicable** — CLI/JSON interface and sample output; do not invent a dashboard if none is built.
4. **System Architecture & Technical Approach** — mathematics, convention registry, numerical kernel, structures, algorithms and reasons.
5. **Invariants, Concurrency & Edge Conditions** — INV-01 to INV-12, tested boundaries and concurrency parity.
6. **Empirical Benchmarks & Performance Metrics** — real measured latency/throughput, environment, baseline and assumptions.
7. **Trade-Off Analysis & Scalability Limits** — what is in/out of scope, bottlenecks at 10x and evidence-backed remediation.
8. **AI Assistance Audit Log (Mandatory)** — actual tools/models, actual flawed suggestion and how it was diagnosed/fixed.

## 17.4 Submission metadata

Provide coordinator:
- Candidate full name.
- College roll number.
- Selected problem identifier and exact title: Problem 1 — High-Precision Bond Pricing Engine.
- Public GitHub repository URL or explicit reviewer access.
- Exact target commit SHA (7–40 character SHA).

## 17.5 Final freeze procedure

1. Stop development before the hard cutoff.
2. Run full tests and clean-container check.
3. Commit final state before cutoff.
4. Record `git rev-parse HEAD`.
5. Confirm remote branch points to that commit.
6. Submit that SHA and repository access to coordinator.
7. Do not push post-cutoff commits to the submitted branch.

## 17.6 Three-minute execution acceptance test

Run `make run` from the specified clean Docker/container environment and record start/end time. It must complete end-to-end in less than or equal to 180 seconds on the declared evaluation setup. Do not rely on artifacts generated by a previous local run.

---

# 18. Technical defense preparation

## 18.1 Financial mathematics

Be able to derive and explain:
- Coupon cash-flow amount for regular and irregular periods.
- Accrual fraction under each supported day-count convention.
- Why Actual/Actual ICMA requires reference periods.
- Why unadjusted accrual dates differ from adjusted payment dates.
- Dirty vs clean price.
- Yield-based discount factor and domain.
- Why price falls as yield rises for conventional positive fixed cash flows.
- Yield solver bracketing and fallback.
- Duration, modified duration, convexity and DV01 definitions.

## 18.2 Architecture and engineering

- Why canonical contract compilation exists.
- Why the pricing kernel does not import Pydantic/CLI.
- Why no hidden convention default is allowed.
- How the convention registry discovers/validates a new rule.
- What is included in the convention fingerprint.
- What the market-data trust gate accepts/warns/rejects.
- Why Decimal is used and where it is not a mathematical exactness guarantee.
- Why process-pool execution is measured rather than assumed faster.
- How a receipt is serialized and replayed.
- Why SHA-256 is integrity evidence but not authentication.

## 18.3 Research defense

- What exact gap does C2D address?
- Which prior work already studies bond demand elasticity?
- What is genuinely new in the applied integration/experiment?
- How was ground truth established independently?
- How are synthetic investor orders labelled?
- Why is arc elasticity appropriate for two-point observations?
- Why is an order-book demand curve stepwise?
- What assumptions are needed for the yield-to-price chain rule?
- What does ARSC certify, and what does it not certify?
- What was the strongest null/negative result?
- What did the ablation reveal?

## 18.4 Live defense drills

1. Add a new convention to the registry and show the conformance gate.
2. Switch the settlement calendar or lag and explain which outputs change.
3. Introduce a short first coupon and inspect the schedule/cash-flow trace.
4. Submit a negative yield at the valid boundary and one outside the domain.
5. Change one market observation and demonstrate snapshot/receipt mismatch.
6. Alter one receipt field and replay it.
7. Construct a quote-rounding boundary case and trigger ARSC escalation.
8. Show observed and order-book demand modes side by side.
9. Deliberately perturb the day count and quantify downstream demand changes.
10. Run a batch sequentially and in parallel; explain measured break-even threshold.

---

# 19. Risk register

| Risk ID | Risk | Severity | Mitigation / release gate |
|---|---|---|---|
| R-01 | Wrong interpretation of day-count variant | Critical | Exact named convention; external vectors; boundary tests |
| R-02 | Actual/Actual ICMA implemented without reference schedule | Critical | Context-required interface; reject missing reference periods |
| R-03 | Schedule generator confuses unadjusted/adjusted dates | Critical | Store both; schedule golden tests |
| R-04 | Yield formula applied outside its convention | Critical | Named yield model; explicit time basis/frequency/domain |
| R-05 | Coupon stubs treated as regular coupons | Critical | Period-specific accrual cash flow |
| R-06 | Missing market data silently imputed | Critical | Trust gate and reject-by-default for required inputs |
| R-07 | ARSC overclaims correctness | High | Certificate scope text; independent interval tests |
| R-08 | Interval transcendental enclosure incorrect | High | Verify Decimal spec/version; outward expansion tests and independent reference |
| R-09 | Synthetic orders presented as actual demand | Critical | Provenance field and visible labels in every output/report |
| R-10 | Elasticity samples are not comparable | High | Context checks and explicit comparability assumptions |
| R-11 | Auction rule hardcoded incorrectly | High | Explicit auction method; follow relevant issue terms |
| R-12 | Receipt hash treated as authenticity | High | Document trusted-digest limitation; optional signing future |
| R-13 | Reference fixtures are not independent | Critical | Record source/version/mapping; analytic cases; reviewer sign-off |
| R-14 | Multiprocessing makes results nondeterministic | High | Worker context initialization; stable ordering; parity test |
| R-15 | Dependency/container build exceeds 3 minutes | High | Minimal deps, cached/warm? no hidden cache dependency; clean-container timing |
| R-16 | Over-scoping leads to incomplete core | Critical | Phase gates; Release 1 vs future boundary |
| R-17 | Research hypotheses are not supported | Medium | Report null/negative results honestly; no forced conclusion |
| R-18 | AI audit is fabricated or incomplete | Critical | Record actual AI use and corrections during development |
| R-19 | Python implementation choice vs. Java role context | High | Document architectural rationale clearly; maintain separate interview preparation outside repo |
| R-20 | No access to granular real order-book data | High | Use synthetic method for functional validation; label empirical mode unavailable; ask coordinator |

---

# 20. Open questions requiring coordinator or evaluator clarification

Send these before locking final submission assumptions. Record clarified answers and dates in `docs/product/SCOPE_AND_LIMITATIONS.md`.

1. **Price elasticity:** Does Yubi expect historical observed price/quantity elasticity, a simulated investor order-book demand curve, or both?
2. **Evaluation data:** Will Yubi provide term sheets, market snapshots, yield curves, historical price/quantity points, investor bids or order-book data?
3. **Term-sheet format:** Is there a prescribed JSON/CSV/schema, or can the team define its own?
4. **Supported instruments:** Are fixed-rate bonds sufficient, or are floating-rate/amortizing/other structures expected?
5. **Market scope:** Is the primary focus Indian G-Secs, Indian corporate bonds, or a general/global fixed-income convention set?
6. **Yield convention:** Are market-specific compounding, settlement and quotation conventions prescribed?
7. **Performance benchmark:** Is there a target batch size/throughput/latency, or should the submission establish and report its own reproducible benchmarks?
8. **Runtime interface:** Is CLI/batch execution sufficient, or is an HTTP API expected?
9. **Reference outputs:** Will Yubi supply expected price vectors or an independent reference implementation?
10. **Submission date:** What is the exact calendar date for the stated Sunday 5:00 PM IST cutoff?

Until clarified, Indenture uses the assumptions in this PRD and labels them explicitly.

---

# 21. Final definition of done

Indenture is ready to submit only when every mandatory item below is checked.

## Product correctness
- [ ] Supported instrument scope is documented and accurate.
- [ ] Every supported convention has definition, context requirements and reference/golden tests.
- [ ] Schedule generation passes EOM, stubs, leap-year and calendar tests.
- [ ] Cash-flow generation reconciles coupons/principal.
- [ ] Yield pricing uses an explicit convention and valid domain.
- [ ] Price-to-yield solver converges or returns typed non-convergence.
- [ ] Clean/dirty/accrued relationship passes.
- [ ] Risk measures have documented conventions and bump definitions.
- [ ] Demand modes are distinct and provenance-labelled.
- [ ] Market-data trust gate has ACCEPT/WARN/REJECT tests.

## Research evidence
- [ ] Research questions and hypotheses are explicit.
- [ ] Literature context and novelty claims are cautious.
- [ ] C2D scenarios and perturbations are reproducible.
- [ ] Ground truth is independent of production implementation.
- [ ] ARSC enclosure and quote-stability tests pass.
- [ ] Demand generators have known parameters and fixed seeds.
- [ ] Held-out scenarios are not used for tuning.
- [ ] Ablation/fault-injection findings are reported.
- [ ] Raw research results and environment metadata are saved.
- [ ] Negative/null findings are not hidden.

## Engineering quality
- [ ] Modular code and typed errors.
- [ ] No hidden material defaults.
- [ ] No floats in financial inputs/calculations unless explicitly isolated for a benchmark comparison.
- [ ] Decimal context is explicit in every worker.
- [ ] Sequential/parallel parity passes.
- [ ] Canonical receipts and replay work.
- [ ] Hash limitations are documented.
- [ ] All dependencies are pinned.
- [ ] Docker clean build succeeds.
- [ ] No network/live API required for `make run`.

## Yubi submission
- [ ] README.md complete.
- [ ] SUBMISSION.md contains all eight sections and is <=800 words.
- [ ] Dockerfile or pinned production environment/lockfile present.
- [ ] Modular `src/` present.
- [ ] Automated `tests/` present.
- [ ] `make run` completes under 180 seconds in clean container.
- [ ] Candidate name and college roll identifier correct.
- [ ] Problem title/identifier exactly correct.
- [ ] GitHub repo is public or reviewer handles have access.
- [ ] Exact target commit SHA recorded.
- [ ] AI audit log records actual AI use and a real flaw/correction.
- [ ] Submitted branch is frozen before cutoff.

---

# 22. References and source notes

## User-provided Yubi documents

**[S1]** Yubi, *Engineering Campus Challenge: Guidelines & Protocol*, supplied PDF, 4 pages. Primary source for Problem 1, mandatory repository format, execution/dependency/test/generalization rules, report template, deadline and scoring.

**[S2]** Yubi, *Software Engineer — VIT Job Description*, supplied PDF, 2 pages. Primary source for Java/Spring Boot responsibilities, required CS/backend skills and preferred experience.

## External technical and domain references

**[R1] Python Software Foundation.** *decimal — Decimal fixed-point and floating-point arithmetic*, Python 3.12 documentation. Covers Decimal values, contexts, precision, rounding, signals, `ln()`, `exp()`, `next_minus()` and `next_plus()`.  
https://docs.python.org/3.12/library/decimal.html

**[R2] OpenGamma.** *Day Counts — Strata Documentation.* Describes distinct day-count conventions, including Actual/Actual ISDA and ICMA, and the schedule/reference-period requirements for ICMA. Used as a secondary technical cross-check, not a runtime dependency.  
https://strata.opengamma.io/day_counts/

**[R3] OpenGamma.** *Schedules — Strata Documentation.* Explains unadjusted schedule generation, roll conventions, EOM and the distinction between schedule construction and business-day adjustment.  
https://strata.opengamma.io/schedules/

**[R4] Reserve Bank of India.** *Government Securities Market in India — A Primer* (dated 1 April 2020; FAQ ID 79). Educational background covering Indian G-Secs, coupon payments, price/yield, accrued interest, day-count context, competitive bidding, and uniform-price vs. multiple-price auction outcomes. RBI advises readers to refer to current specific circulars for decisions.  
https://www.rbi.org.in/scripts/FAQView.aspx?Id=79

**[R5] Reserve Bank of India.** *Auctions of Government Securities in India — An Analysis.* Discusses bidding behaviour, auction mechanisms and price discovery in Indian government securities.  
https://rbi.org.in/scripts/bs_viewcontent.aspx?Id=2025

**[R6] Reserve Bank of India.** *Government Securities Market in India — A Primer (Primary Issuance & Auction FAQs, FAQ ID 79).* Auction-specific section of `[R4]` explaining competitive/non-competitive bidding and uniform-price vs. multiple-price clearing; consult current issue-specific notifications before modelling any real auction.  
https://www.rbi.org.in/scripts/FAQView.aspx?Id=79

**[R7] Albuquerque, Rui; Cardoso-Costa, José Miguel; Faias, José Afonso (2024).** “Price elasticity of demand and risk-bearing capacity in sovereign bond auctions.” *The Review of Financial Studies*, 37(10), 3149–3187. DOI: 10.1093/rfs/hhae027.  
https://doi.org/10.1093/rfs/hhae027

**[R8] Hotchkiss, Edith S.; Wang, Liying; Zhao, Yijia (2026).** “Demand Elasticity in the Primary Market for Corporate Bonds.” SSRN working paper, posted 2 March 2026, last revised 16 June 2026 according to the SSRN record. Treat as a working paper unless peer-reviewed publication status is separately confirmed.  
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6305338

**[R9] OpenStax.** *Principles of Economics 2e*, section 5.1, midpoint/arc elasticity method. General economics reference for the midpoint calculation; bond-demand interpretation still requires domain-specific care.  
https://openstax.org/books/principles-of-economics-2e/pages/5-1-price-elasticity-of-demand-and-price-elasticity-of-supply

**[R10] International Swaps and Derivatives Association.** *Actual/Actual Day Count Fraction*, paper for use with the ISDA Market Conventions Survey, 3 June 1999.  
https://www.isda.org/book/actualactual-day-count-fraction/

## Source-use limitations

- RBI's 2020 primer is educational background, not a substitute for current issue-specific market documentation.
- OpenGamma documentation is useful for understanding convention/schedule distinctions; it does not make OpenGamma a drop-in oracle for every Indenture feature.
- The 2026 SSRN item is a working paper in the cited record; do not describe it as peer-reviewed without further verification.
- Research novelty has not been established by an exhaustive systematic literature review. The project must complete a targeted review before making any “first” or “novel method” claim.
- User-provided challenge/JD PDFs are the controlling sources for Yubi-specific requirements.

---

# Appendix A — Recommended coordinator message

Hi, I have selected Problem 1 — High-Precision Bond Pricing Engine.

Could you please clarify the expected interpretation of “price elasticity of demand”? Should we calculate it from historical/observed price-quantity data, derive it from investor bid/order-book data, or demonstrate both? Will evaluation data include order books or historical demand observations, or are we expected to generate a clearly labelled simulation? Also, is there a prescribed term-sheet/evaluation-data format or specific bond-market convention set?

Thank you.

# Appendix B — Suggested final demonstration sequence

1. Price a regular fixed-rate bond and show the cash-flow ledger.
2. Price a short-stub/EOM/leap-year case and show the convention context.
3. Change one convention and show the C2D downstream differences.
4. Run a price-to-yield-to-price round trip.
5. Show an ARSC stable quote and a rounding-boundary unresolved/escalated quote.
6. Estimate observed two-point elasticity from a labelled dataset.
7. Build an order-book-implied demand curve from yield limits.
8. Demonstrate auction allocation only with an explicit method setting.
9. Replay a receipt, then tamper with one calculation input and show the mismatch.
10. Inject a day-count defect in a test-only branch and show the test failure.
11. Run sequential and parallel batch pricing and compare results/benchmark metrics.
12. Run `make run` in a clean container and show it completes within three minutes.

# Appendix C — Release principles

1. Correctness precedes feature count.
2. No silent financial defaults.
3. No synthetic result represented as observed data.
4. No benchmark number without environment and raw evidence.
5. No novelty claim without a literature comparison and experiment.
6. No receipt hash described as proof of financial correctness.
7. No ARSC certificate outside its explicitly validated numerical scope.
8. No convention support without its conformance/golden tests.
9. No code added solely to make the architecture look enterprise-grade.
10. Every claim in README and SUBMISSION.md must be traceable to source code, tests or measured results.

**End of Indenture PRD v1.0.**
