# Requirements Traceability Matrix

**Status:** Phase 0 Baseline  
**Date:** 2026-12-05  
**Product:** Indenture  
**Scope:** Yubi Engineering Campus Challenge — Problem 1 (`High-Precision Bond Pricing Engine`)

This matrix traces every mandatory challenge requirement, evaluation pillar, PRD functional/non-functional requirement, and system invariant to its planned implementation module, verification layer, and evidence artifact.

---

## 1. Challenge Mandates & Submission Requirements (`YUBI-01`–`YUBI-09`)

| ID | Mandate | Gate | Planned Implementation | Verification & Evidence |
|---|---|---|---|---|
| `YUBI-01` | Repository includes `README.md`, `SUBMISSION.md`, `Dockerfile` or pinned lockfile, modular `src/`, and `tests/` | Release Gate | Root layout + `pyproject.toml` + `uv.lock` + `Dockerfile` | Repository audit + CI `package-build` (`SUBMISSION.md` finalized in Phase 13) |
| `YUBI-02` | One command (`make run` / `docker run`) runs end-to-end on sample evaluation data within 180 seconds | Release Gate | `Makefile` `run` target + `cli.py` + `batch/` | Clean-container timing check in Phase 13 (`<= 180s`) |
| `YUBI-03` | Dependencies strictly pinned; clean container initialization reproducible | Release Gate | `uv.lock` + `.python-version` (`3.12`) + `Dockerfile` (digest-pinned in Phase 13) | `uv lock --check`, `uv sync --locked --no-editable`, Docker clean build |
| `YUBI-04` | Automated test suites demonstrate core system invariants | Release Gate | `tests/` (`unit/`, `integration/`, `property/`, `regression/`, `invariant/`) | Named invariant suite `INV-01`–`INV-12` + `pytest` JUnit/coverage reports |
| `YUBI-05` | Dynamic & adversarial generalization (no hardcoding, lookup tables, or overfitting) | Release Gate | Formula-driven `conventions/`, `schedule/`, `pricing/`, `demand/` | Hypothesis property tests, metamorphic tests, held-out & adversarial suites |
| `YUBI-06` | Freeze target commit SHA before Sunday 5:00 PM IST cutoff; zero post-cutoff commits | Release Gate | Git `main` branch + recorded `git rev-parse HEAD` | Final commit timestamp & remote SHA check |
| `YUBI-07` | `SUBMISSION.md` <= 800 words following the exact 8-section template | Release Gate | Root `SUBMISSION.md` (Phase 13) | Automated word-count & section-heading validator script |
| `YUBI-08` | Mandatory AI Assistance Audit Log documenting tools used and at least one real flawed AI suggestion + diagnosis/fix | Release Gate | `SUBMISSION.md` §8 + `AI_AUDIT_LOG.md` | Contemporaneous review ledger (no fabricated entries) |
| `YUBI-09` | Submit Candidate Full Name & College Roll Number, Problem Statement ID & Title, public/reviewer-accessible GitHub URL, and Frozen Target Git Commit SHA to campus coordinator | Release Gate | `https://github.com/Nithin1138/Indenture` + `SUBMISSION.md` header | Coordinator submission verification |

---

## 2. Evaluation Pillars Crosswalk

| Pillar | Weight | Primary Indenture Deliverables |
|---|---:|---|
| Correctness & System Invariants | 35% | Canonical contract compiler, explicit convention registry, `Decimal` pricing kernel, market-data trust gate, `INV-01`–`INV-12`, golden/conformance/metamorphic/adversarial tests |
| Software Engineering Rigor & Maintainability | 25% | Modular monolith (`src/indenture/`), strict typing (`mypy --strict`), Ruff lint/format, `uv.lock`, Docker, CI/Security workflows, ADRs, mathematical spec |
| Performance Optimization & Quantitative Depth | 20% | Deterministic sequential & process-pool batch engine, P50/P95/P99 latency & throughput benchmarks, C2D error-propagation experiments, ARSC interval stability, dual demand modes |
| Technical Defense & Architectural Mastery | 20% | First-principles derivations, documented trade-offs, live convention addition via registry, receipt replay/tamper demo, explicit 10x scalability analysis |

---

## 3. Functional Requirements Traceability (`PRD` Section 7)

| Requirement ID(s) | Scope Summary | Planned Module(s) | Planned Test Evidence | Phase |
|---|---|---|---|---|
| `FR-COMP-01`, `FR-COMP-02` | Typed JSON term-sheet schema, float/`NaN`/`Inf` rejection, required-field validation (no hidden defaults) | `schema/` | `tests/unit/test_term_sheet_schema.py` | Phase 2 |
| `FR-COMP-03`, `FR-COMP-04`, `FR-COMP-05` | Immutable canonical contract, typed error codes, convention registry discovery | `domain/`, `compiler/`, `conventions/` | `tests/unit/test_contract_compiler.py`, `tests/conformance/test_registry.py` | Phases 2–3 |
| `FR-MKT-01`–`FR-MKT-06` | Market snapshot schema, `ACCEPT`/`WARN`/`REJECT` trust gate, staleness/duplicate/conflict checks, single-snapshot binding | `marketdata/` | `tests/unit/test_market_trust_gate.py`, `test_market_trust_gate_rejects_invalid_required_data`, `test_valuation_binds_single_snapshot` | Phase 6 |
| `FR-SCH-01`–`FR-SCH-04` | Regular forward/backward schedules, short/long stubs, EOM roll, separate unadjusted vs. adjusted dates | `schedule/` | `tests/unit/test_schedule_compiler.py`, `test_schedule_has_no_missing_or_duplicate_periods`, `test_schedule_date_adjustments` | Phase 3 |
| `FR-SCH-05`–`FR-SCH-07` | Versioned calendars, Following/Modified Following/Preceding, explicit settlement lag vs. direct settlement date | `conventions/calendars/`, `schedule/` | `tests/unit/test_calendars.py`, `tests/conformance/test_calendar_rules.py` | Phase 3 |
| `FR-DC-01`–`FR-DC-04` | Uniform day-count interface, all 6 conventions (`ACT_ACT_ICMA` with reference-period context), explainable trace | `conventions/day_count/` | `tests/golden/test_day_count_vectors.py`, `tests/conformance/test_day_count_axioms.py` | Phase 3 |
| `FR-CF-01`–`FR-CF-05` | Period-specific coupon accrual, bullet principal uniqueness, zero-coupon flows, deterministic ordering, per-100 vs. notional | `cashflows/` | `tests/unit/test_cashflows.py`, `test_bullet_principal_redeemed_once` | Phase 4 |
| `FR-PR-01`–`FR-PR-03`, `FR-PR-06`, `FR-PR-07` | Explicit yield convention, periodic discounting (`1 + y/m > 0`), clean/dirty/accrued identity, output-only rounding, determinism | `pricing/`, `numerics/` | `tests/golden/test_bond_pricing_vectors.py`, `test_clean_dirty_reconciliation`, `test_rounding_policy_is_explicit` | Phase 4 |
| `FR-PR-04`, `FR-PR-05` | Safeguarded Newton/bisection price-to-yield solver and valid negative-yield domain | `pricing/` | `tests/unit/test_yield_solver.py`, `tests/metamorphic/test_pricing_metamorphic.py`, `test_price_monotonic_in_yield` | Phase 5 |
| `FR-RISK-01`–`FR-RISK-04` | Macaulay/modified duration, convexity, explicitly signed DV01/PV01, finite-difference repricing check | `risk/` | `tests/unit/test_risk_metrics.py`, `tests/metamorphic/test_risk_finite_diff.py` | Phase 5 |
| `FR-DEM-01`–`FR-DEM-03`, `FR-DEM-10` | Separated `estimation_mode` & `data_provenance`, observed two-point midpoint arc elasticity, gated log-log diagnostics, observation-type labels | `demand/observed/`, `demand/diagnostics/` | `tests/demand/test_observed_elasticity.py`, `tests/demand/test_synthetic_recovery.py` | Phase 7 |
| `FR-DEM-04`–`FR-DEM-09` | Order-book yield-limit reservation price mapping, stepwise cumulative curve, interval arc elasticity, yield-space chain rule, explicit auction rules | `demand/orderbook/` | `tests/demand/test_orderbook_demand.py`, `tests/demand/test_auction_clearing.py` | Phase 7 |
| `FR-NUM-01`–`FR-NUM-06` | Explicit `Decimal` context, outward-rounded intervals, monotone `ln`/`exp` enclosures, adaptive precision escalation, `ROUNDING_UNRESOLVED`, certificate scope | `numerics/` | `tests/numerical/test_arsc_intervals.py`, `tests/numerical/test_arsc_stability.py` | Phase 8 |
| `FR-REC-01`–`FR-REC-05` | Canonical payload, deterministic JSON serialization, SHA-256 digest, versioned replay & tamper detection, integrity caveat | `receipts/`, `replay/` | `tests/replay/test_receipt_replay.py`, `test_replay_is_deterministic`, `test_fingerprint_prevents_incompatible_replay` | Phase 9 |
| `FR-RES-01`–`FR-RES-07` | Seeded generators, independent ground truth, C2D one-factor/factorial perturbations, ablations, raw outputs & metrics | `research/`, `experiments/` | `tests/integration/test_c2d_pipeline.py`, reproducible artifacts in `reports/` | Phase 11 |

---

## 4. Non-Functional, Acceptance, and Verification Traceability (`PRD` §§12.3, 13, 14–15)

| Requirement / Section | Scope Summary | Planned Module / Control | Planned Test / Gate Evidence | Phase |
|---|---|---|---|---|
| `PRD §12.3` (`make run` 13 checks) | Offline clean-container run, >=20 varied cases, cash-flow/clean-dirty/round-trip traces, smoke conformance, receipt replay & tamper mismatch, both demand modes, <=180s | `Makefile`, `cli.py`, `batch/`, sample fixtures | Clean Docker `make run` timing & output log | Phase 13 |
| `PRD §13.1` (Determinism) | Fixed seeds, no local timezone/locale dependence, explicit `Decimal` context, canonical sorting/serialization, metadata provenance | `numerics/`, `receipts/`, `research/` | `INV-01`, `INV-10`, cross-run digest equality tests | Phases 4, 9, 11 |
| `PRD §13.2` (Performance & Batch) | Single & 1k/10k/100k batch P50/P95/P99, sequential vs. process-pool parity, worker `Decimal` context, 10x scalability analysis | `batch/`, `experiments/performance/` | `tests/concurrency/test_batch_parity.py` (`INV-11`), benchmark raw logs | Phase 12 |
| `PRD §13.3` (Reliability) | Per-item batch error isolation, failed valuation emits no success receipt, mismatch blocks `VERIFIED` (`INV-12`) | `batch/`, `verification/`, `receipts/` | `tests/adversarial/test_error_isolation.py`, `test_verification_failure_blocks_verified_status` | Phases 10, 12 |
| `PRD §13.4` (Security & Input Hygiene) | Untrusted JSON/path handling, no `eval`/dynamic imports, bounded file size/magnitude, no secrets, offline core | `schema/`, `cli.py`, `.github/workflows/security.yml` | `tests/adversarial/test_malformed_inputs.py`, `pip-audit`, Ruff `S` | Phases 2, 10 |
| `PRD §13.5` (Maintainability) | Strict typing, immutable domain objects, decoupled pure kernel, documented algorithms, minimal locked deps | `src/indenture/`, `pyproject.toml`, `uv.lock` | `make lint`, `make format-check`, `make typecheck`, `uv lock --check` | Continuous |
| `PRD §15` (`P10-T8`–`P10-T9`) | Controlled defect injection in test-only copies and mutant detection/survivor reporting | `verification/`, `tests/` | Phase 10 fault-injection report & adversarial suite | Phase 10 |

---

## 5. Core System Invariants (`INV-01`–`INV-12`)

| ID | Invariant Statement | Planned Test Identifier |
|---|---|---|
| `INV-01` | Fixed versioned inputs and calculation configuration yield identical canonical output | `test_replay_is_deterministic` |
| `INV-02` | Every supported contractual coupon period is represented exactly once | `test_schedule_has_no_missing_or_duplicate_periods` |
| `INV-03` | Bullet principal is redeemed exactly once at maturity | `test_bullet_principal_redeemed_once` |
| `INV-04` | Dirty price equals clean price plus accrued interest under the selected supported convention | `test_clean_dirty_reconciliation` |
| `INV-05` | For positive fixed cash flows, price decreases as yield increases within the valid domain | `test_price_monotonic_in_yield` |
| `INV-06` | Payment-date adjustment follows the selected calendar and business-day rule without altering unadjusted accrual dates | `test_schedule_date_adjustments` |
| `INV-07` | Invalid or stale required market data cannot silently pass | `test_market_trust_gate_rejects_invalid_required_data` |
| `INV-08` | Precision and quote rounding follow the declared policy | `test_rounding_policy_is_explicit` |
| `INV-09` | One valuation binds to one immutable market snapshot | `test_valuation_binds_single_snapshot` |
| `INV-10` | Receipt/replay identity includes all material convention and algorithm versions | `test_fingerprint_prevents_incompatible_replay` |
| `INV-11` | Parallel batch output equals sequential output and preserves input order | `test_parallel_equals_sequential` |
| `INV-12` | Verification mismatches and unresolved numerical stability are never reported as `VERIFIED` | `test_verification_failure_blocks_verified_status` |

---

## 6. Mandatory `SUBMISSION.md` Structure (Phase 13 Target)

Root `SUBMISSION.md` must stay `<= 800` words with the exact 5-line header (`Submission Header`, `Candidate Name`, `Institution & Roll Identifier`, `GitHub Repository Link`, `Target Commit Hash`) and the 8 required sections:

1. Problem Definition
2. Solution Approach with usecase
3. User Interface Design wherever applicable
4. System Architecture & Technical Approach
5. Invariants, Concurrency & Edge Conditions
6. Empirical Benchmarks & Performance Metrics
7. Trade-Off Analysis & Scalability Limits
8. AI Assistance Audit Log (Mandatory)
