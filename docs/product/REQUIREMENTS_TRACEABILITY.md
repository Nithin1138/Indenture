# Requirements Traceability Matrix

**Status:** Release 1 Implemented (`v0.1.0`; Phase 0–13 Engine & Web Phases 0–9 Verified)  
**Date:** 2026-12-05  
**Product:** Indenture  
**Scope:** Yubi Engineering Campus Challenge — Problem 1 (`High-Precision Bond Pricing Engine`)

This matrix traces every mandatory challenge requirement, evaluation pillar, PRD functional/non-functional requirement, and system invariant to its implemented source module, verification layer, and evidence artifact.

---

## 1. Challenge Mandates & Submission Requirements (`YUBI-01`–`YUBI-09`)

| ID | Mandate | Gate | Implemented Artifact | Verification & Evidence |
|---|---|---|---|---|
| `YUBI-01` | Repository includes `README.md`, `SUBMISSION.md`, `Dockerfile` or pinned lockfile, modular `src/`, and `tests/` | Release Gate | Root layout + `pyproject.toml` + `uv.lock` + `Dockerfile` | Repository audit + CI `package-build` (`SUBMISSION.md` verified under 800-word limit) |
| `YUBI-02` | One command (`make run` / `docker run`) runs end-to-end on sample evaluation data within 180 seconds | Release Gate | `Makefile` `run` / `verify-release` targets + `cli.py` + `evaluation.py` + `batch/` | Warm `.venv` `make run` (`2.33s`, `13` checks across `20` term sheets) and fresh GitHub clone `docker build --no-cache && docker run --rm` (`8.49s` combined: `2.4s` build + `3.14s` run `<= 180s`, `d4f8933` `CI #47613686390`) verified |
| `YUBI-03` | Dependencies strictly pinned; clean container initialization reproducible | Release Gate | `uv.lock` + `web/pnpm-lock.yaml` + `.python-version` (`3.12`) + digest-pinned Python `Dockerfile` | `uv lock --check`, `pnpm --dir web install --frozen-lockfile`, `0` `pip-audit`/`pnpm audit` advisories, and digest-pinned Docker build (`python:3.12-slim-bookworm`, non-root `uid=999`) verified |
| `YUBI-04` | Automated test suites demonstrate core system invariants | Release Gate | `tests/` (`tests/unit/`, `tests/integration/`, `tests/property/`, `tests/regression/`, `tests/invariant/`, `tests/api/`) + `web/{src,e2e}/` | Named invariant suite `INV-01`–`INV-12` + `pytest` (`210 passed`, `86.50%` branch coverage) + QuantLib `1.44` parity (`520` bonds + `180` DC vectors) + Vitest (`30 passed`) + Playwright E2E (`4/4` specs / `12` workflows) + direct `d4f8933` CI `#47613686390` (`6/6`) |
| `YUBI-05` | Dynamic & adversarial generalization (no hardcoding, lookup tables, or overfitting) | Release Gate | Formula-driven `conventions/`, `schedule/`, `pricing/`, `demand/` | Hypothesis property tests, metamorphic tests, held-out (`20261206`) & adversarial suites |
| `YUBI-06` | Freeze target commit SHA before Sunday 5:00 PM IST cutoff; zero post-cutoff commits | Release Gate | Git `main` branch + recorded `git rev-parse HEAD` | Frozen runtime SHA `8c4aadb3c1e5ca202b6cc0ef86c00f5e6052332e` (`CI #47616285214` & `Security #47616285179` green; zero core diff vs. `ce36aa6`/`d4f8933`; docs-only commit follows) |
| `YUBI-07` | `SUBMISSION.md` <= 800 words following the exact 8-section template | Release Gate | Root `SUBMISSION.md` | Verified `<= 800` words (`wc -w SUBMISSION.md`) and all 8 headings present |
| `YUBI-08` | Mandatory AI Assistance Audit Log documenting tools used and at least one real flawed AI suggestion + diagnosis/fix | Release Gate | `SUBMISSION.md` §8 (`AI Assistance Audit Log`) | Real AI defects & fixes recorded (no fabricated entries) |
| `YUBI-09` | Submit Candidate Full Name & College Roll Number, Problem Statement ID & Title, public/reviewer-accessible GitHub URL, and Frozen Target Git Commit SHA to campus coordinator | Release Gate | `https://github.com/Nithin1138/Indenture` + `SUBMISSION.md` | Identity & frozen code SHA populated in `SUBMISSION.md` (`Isunuri Veera Nithin` / `VIT-AP University` / `23BCE20064`) |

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

| Requirement ID(s) | Scope Summary | Implemented Module(s) | Verified Test Evidence | Phase |
|---|---|---|---|---|
| `FR-COMP-01`, `FR-COMP-02` | Typed JSON term-sheet schema, float/`NaN`/`Inf` rejection, required-field validation (no hidden defaults) | `schema/` | `tests/unit/test_schemas_and_compiler.py`, `tests/adversarial/test_malformed_and_extreme_inputs.py` | Phase 2 |
| `FR-COMP-03`, `FR-COMP-04`, `FR-COMP-05` | Immutable canonical contract, typed error codes, convention registry discovery | `domain/`, `compiler/`, `conventions/` | `tests/unit/test_schemas_and_compiler.py`, `tests/conformance/test_convention_conformance.py` | Phases 2–3 |
| `FR-MKT-01`–`FR-MKT-06` | Market snapshot schema, `ACCEPT`/`WARN`/`REJECT` trust gate, staleness/duplicate/conflict checks, single-snapshot binding | `marketdata/` | `tests/unit/test_market_trust_gate.py` (`test_market_trust_gate_rejects_invalid_required_data`, `test_valuation_binds_single_snapshot`) | Phase 6 |
| `FR-SCH-01`–`FR-SCH-04` | Regular forward/backward schedules, short/long stubs, EOM roll, separate unadjusted vs. adjusted dates | `schedule/` | `tests/unit/test_schedule_compiler.py`, `tests/invariant/test_system_invariants.py` (`test_schedule_has_no_missing_or_duplicate_periods`, `test_schedule_date_adjustments`) | Phase 3 |
| `FR-SCH-05`–`FR-SCH-07` | Versioned calendars, Following/Modified Following/Preceding, explicit settlement lag vs. direct settlement date | `conventions/calendars/`, `schedule/` | `tests/unit/test_schedule_compiler.py`, `tests/conformance/test_convention_conformance.py` | Phase 3 |
| `FR-DC-01`–`FR-DC-04` | Uniform day-count interface, all 6 conventions (`ACT_ACT_ICMA` with reference-period context), explainable trace | `conventions/day_count/` | `tests/golden/test_day_count_vectors.py`, `tests/conformance/test_convention_conformance.py` | Phase 3 |
| `FR-CF-01`–`FR-CF-05` | Period-specific coupon accrual, bullet principal uniqueness, zero-coupon flows, deterministic ordering, per-100 vs. notional | `cashflows/` | `tests/unit/test_numerics_and_cashflows.py`, `tests/invariant/test_system_invariants.py` (`test_bullet_principal_redeemed_once`) | Phase 4 |
| `FR-PR-01`–`FR-PR-03`, `FR-PR-06`, `FR-PR-07` | Explicit yield convention, periodic discounting (`1 + y/m > 0`), clean/dirty/accrued identity, output-only rounding, determinism | `pricing/`, `numerics/` | `tests/golden/test_bond_pricing_vectors.py`, `tests/unit/test_yield_pricer.py`, `tests/invariant/test_system_invariants.py` (`test_clean_dirty_reconciliation`, `test_rounding_policy_is_explicit`) | Phase 4 |
| `FR-PR-04`, `FR-PR-05` | Safeguarded Newton/bisection price-to-yield solver and valid negative-yield domain | `pricing/` | `tests/unit/test_yield_solver.py`, `tests/metamorphic/test_solver_and_risk_metamorphic.py`, `tests/invariant/test_system_invariants.py` (`test_price_monotonic_in_yield`) | Phase 5 |
| `FR-RISK-01`–`FR-RISK-04` | Macaulay/modified duration, convexity, explicitly signed DV01/PV01, finite-difference repricing check | `risk/` | `tests/unit/test_risk_metrics.py`, `tests/metamorphic/test_solver_and_risk_metamorphic.py` | Phase 5 |
| `FR-DEM-01`–`FR-DEM-03`, `FR-DEM-10` | Separated `estimation_mode` & `data_provenance`, observed two-point midpoint arc elasticity, gated log-log diagnostics, observation-type labels | `demand/observed/`, `demand/diagnostics/`, `demand/synthetic.py` | `tests/demand/test_observed_elasticity.py`, `tests/research/test_c2d_and_research_suite.py` | Phase 7 |
| `FR-DEM-04`–`FR-DEM-09` | Order-book yield-limit reservation price mapping, stepwise cumulative curve, interval arc elasticity, yield-space chain rule, explicit auction rules | `demand/orderbook/` | `tests/demand/test_orderbook_and_auction.py` | Phase 7 |
| `FR-NUM-01`–`FR-NUM-06` | Explicit `Decimal` context, outward-rounded intervals, monotone `ln`/`exp` enclosures, adaptive precision escalation, `ROUNDING_UNRESOLVED`, certificate scope | `numerics/`, `pricing/arsc.py` | `tests/numerical/test_arsc_intervals.py`, `tests/unit/test_numerics_and_cashflows.py` | Phase 6 & 8 |
| `FR-REC-01`–`FR-REC-05` | Canonical payload, deterministic JSON serialization, SHA-256 digest, versioned replay & tamper detection, integrity caveat | `receipts/`, `replay/` | `tests/replay/test_receipts_and_replay.py` (`test_replay_is_deterministic`, `test_fingerprint_prevents_incompatible_replay`), `tests/integration/test_cli_receipts.py` | Phase 8 & 9 |
| `FR-RES-01`–`FR-RES-07` | Seeded generators, independent ground truth, C2D one-factor/factorial perturbations, ablations, raw outputs & metrics | `research/`, `reports/` | `tests/research/test_c2d_and_research_suite.py`, `reports/EXPERIMENT_RESULTS.md` | Phase 11 |

---

## 4. Non-Functional, Acceptance, and Verification Traceability (`PRD` §§12.3, 13, 14–15)

| Requirement / Section | Scope Summary | Implemented Module / Control | Verified Test / Gate Evidence | Phase |
|---|---|---|---|---|
| `PRD §12.3` (`make run` 13 checks) | Offline run, >=20 varied cases, cash-flow/clean-dirty/round-trip traces, smoke conformance, receipt replay & tamper mismatch, both demand modes, <=180s | `Makefile`, `cli.py`, `evaluation.py`, `batch/`, `fixtures/` | `tests/integration/test_demand_and_evaluation_cli.py`, warm `indenture evaluate` `1.71s` internal (`1.99s` wall) | Phase 13 |
| `PRD §13.1` (Determinism) | Fixed seeds, no local timezone/locale dependence, explicit `Decimal` context, canonical sorting/serialization, metadata provenance | `numerics/`, `receipts/`, `research/` | `INV-01`, `INV-10`, cross-run digest equality tests | Phases 4, 9, 11 |
| `PRD §13.2` (Performance & Batch) | Single & 1k/10k batch P50/P95/P99, sequential vs. process-pool parity, worker `Decimal` context, 10x scalability analysis | `batch/`, `benchmark/`, `reports/BENCHMARK_RESULTS.md` | `tests/concurrency/test_batch_parity.py` (`INV-11`), `tests/benchmark/test_benchmark_harness.py` | Phase 12 |
| `PRD §13.3` (Reliability) | Per-item batch error isolation, failed valuation emits no success receipt, mismatch blocks `VERIFIED` (`INV-12`) | `batch/`, `replay/`, `receipts/` | `tests/concurrency/test_batch_parity.py`, `tests/replay/test_receipts_and_replay.py` (`test_verification_failure_blocks_verified_status`) | Phases 10, 12 |
| `PRD §13.4` (Security & Input Hygiene) | Untrusted JSON/path handling, no `eval`/dynamic imports, bounded file size/magnitude, no secrets, offline core | `schema/`, `cli.py`, `.github/workflows/security.yml` | `tests/adversarial/test_malformed_and_extreme_inputs.py`, `pip-audit`, Ruff `S` | Phases 2, 10 |
| `PRD §13.5` (Maintainability) | Strict typing, immutable domain objects, decoupled pure kernel, documented algorithms, minimal locked deps | `src/indenture/`, `pyproject.toml`, `uv.lock` | `make lint`, `make format-check`, `make typecheck`, `uv lock --check` | Continuous |
| `PRD §15` (`P10-T8`–`P10-T9`) | Controlled defect probes & scoped live AST/monkeypatch source mutation detection | `tests/fault_injection/test_real_mutation_suite.py`, `test_fault_injection_matrix.py`, `docs/verification/` | `make test-fault-injection` (`15/15` scoped live source mutants killed; not whole-codebase exhaustive), `docs/verification/VERIFICATION_AND_FAULT_INJECTION.md` | Phase 10 |

---

## 5. Core System Invariants (`INV-01`–`INV-12`)

| ID | Invariant Statement | Test Identifier & Location |
|---|---|---|
| `INV-01` | Fixed versioned inputs and calculation configuration yield identical canonical output | `test_replay_is_deterministic` (`tests/replay/test_receipts_and_replay.py`) |
| `INV-02` | Every supported contractual coupon period is represented exactly once | `test_schedule_has_no_missing_or_duplicate_periods` (`tests/invariant/test_system_invariants.py`) |
| `INV-03` | Bullet principal is redeemed exactly once at maturity | `test_bullet_principal_redeemed_once` (`tests/invariant/test_system_invariants.py`) |
| `INV-04` | Dirty price equals clean price plus accrued interest under the selected supported convention | `test_clean_dirty_reconciliation` (`tests/invariant/test_system_invariants.py`) |
| `INV-05` | For positive fixed cash flows, price decreases as yield increases within the valid domain | `test_price_monotonic_in_yield` (`tests/invariant/test_system_invariants.py`) |
| `INV-06` | Payment-date adjustment follows the selected calendar and business-day rule without altering unadjusted accrual dates | `test_schedule_date_adjustments` (`tests/invariant/test_system_invariants.py`) |
| `INV-07` | Invalid or stale required market data cannot silently pass | `test_market_trust_gate_rejects_invalid_required_data` (`tests/unit/test_market_trust_gate.py`) |
| `INV-08` | Precision and quote rounding follow the declared policy | `test_rounding_policy_is_explicit` (`tests/invariant/test_system_invariants.py`) |
| `INV-09` | One valuation binds to one immutable market snapshot | `test_valuation_binds_single_snapshot` (`tests/unit/test_market_trust_gate.py`) |
| `INV-10` | Receipt/replay identity includes all material convention and algorithm versions | `test_fingerprint_prevents_incompatible_replay` (`tests/replay/test_receipts_and_replay.py`) |
| `INV-11` | Parallel batch output equals sequential output and preserves input order | `test_parallel_equals_sequential` (`tests/invariant/test_system_invariants.py`) |
| `INV-12` | Verification mismatches and unresolved numerical stability are never reported as `VERIFIED` | `test_verification_failure_blocks_verified_status` (`tests/replay/test_receipts_and_replay.py`) |

---

## 6. Mandatory `SUBMISSION.md` Structure

Root `SUBMISSION.md` remains `<= 800` words with the top metadata header (`Problem`, `Repository`, `Candidate / Roll Number`) and the 8 required sections:

1. Problem Definition
2. Solution Approach with usecase
3. User Interface Design wherever applicable
4. System Architecture & Technical Approach
5. Invariants, Concurrency & Edge Conditions
6. Empirical Benchmarks & Performance Metrics
7. Trade-Off Analysis & Scalability Limits
8. AI Assistance Audit Log (Mandatory)
