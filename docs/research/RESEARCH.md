# Indenture Research Charter

**Status:** Active & Implemented (`indenture.research`, Release 1 Core Complete)  
**Date:** 2026-12-05  
**Product:** Indenture  
**Domain:** Applied Computational Finance & Fixed-Income Verification

---

## 1. Research Positioning & Novelty Boundary

Indenture is an applied computational-finance and software-engineering research project. **It does not claim to invent bond pricing formulas, day-count conventions, price elasticity, interval arithmetic, `Decimal` arithmetic, SHA-256 hashing, or metamorphic testing.**

Existing literature already studies price elasticity in sovereign-bond auctions and corporate-bond primary markets (see [`SOURCES.md`](SOURCES.md): `[R7]` Albuquerque et al., 2024; `[R8]` Hotchkiss et al., 2026 SSRN working paper/preprint, not treated as peer-reviewed unless independently confirmed). Moreover, an exhaustive systematic literature review has not yet been completed, so Indenture avoids any "first" or sweeping novelty claims. Its defensible applied contribution is a **reproducible experimental framework connecting**:

1. Explicit contractual convention compilation;
2. Schedule and cash-flow generation;
3. High-precision `Decimal` valuation and yield solving;
4. Yield-to-price mapping of investor reservation limits;
5. Separated demand estimation (`OBSERVED_PRICE_QUANTITY` vs. `ORDERBOOK_IMPLIED`) with explicit `data_provenance` (`EMPIRICAL` vs. `SYNTHETIC_EXPERIMENT`); and
6. Adaptive interval quote-rounding stability certification (**ARSC**) for the forward pricing path.

---

## 2. Research Questions (`RQ1`–`RQ5`)

- **RQ1 (Convention Sensitivity):** Under which bond structures, schedule patterns, and date/convention combinations do incorrect contractual assumptions materially alter accrued interest, cash flows, and dirty/clean prices?
- **RQ2 (Convention-to-Demand Propagation — C2D):** How do convention-induced valuation errors propagate downstream into investor reservation prices, cumulative demand curves, elasticity measurements, and auction-clearing outcomes?
- **RQ3 (Adaptive Rounding Stability — ARSC):** Can adaptive outward-rounded interval evaluation on the forward yield-to-price path certify quote-tick rounding stability at lower precision than a fixed maximum precision, and what is its runtime overhead versus fixed-precision execution?
- **RQ4 (Demand Estimator Recovery):** Under which order-book and observation conditions do two-point midpoint arc elasticity and gated multi-point log-log estimators accurately recover known synthetic demand parameters or fail?
- **RQ5 (Verification Effectiveness):** Which Indenture verification layers (unit, golden, conformance, invariant, metamorphic, differential, adversarial) detect which classes of injected defects, and which defects survive?

---

## 3. Hypotheses & Operational Falsification Criteria (`H1`–`H5`)

| ID | Hypothesis | Expected Effect | Operational Falsification / Negative-Result Criterion |
|---|---|---|---|
| **H1** | **Convention Sensitivity:** Irregular schedules (stubs, EOM, Feb 28/29, leap years) and settlement interactions exhibit larger valuation error under convention substitution than regular mid-period bonds. | Larger price/accrual divergence on irregular/boundary cases. | Falsified or qualified if irregular/boundary perturbations exhibit median absolute dirty-price error `< 1` configured contract quote tick (e.g., `< 0.0001` per 100) or do not exceed regular-bond error across tested cases. |
| **H2** | **Downstream Propagation (C2D):** Contractual misinterpretation measurably shifts investor reservation prices, cumulative demand curves, and interval elasticity or auction clearing outcomes. | Non-zero reservation-price displacement and demand-curve integrated difference. | Falsified if perturbations produce zero normalized integrated absolute difference (NIAD `= 0`) and zero clearing-outcome shift even on dense, non-degenerate order books (step-absorption regimes must be reported explicitly as boundary qualifications). |
| **H3** | **Adaptive Quote Stability (ARSC):** Escalating precision from a moderate base precision resolves interior cases early while catching boundary tick-straddling cases as `ROUNDING_UNRESOLVED` and strictly enclosing high-precision references. | Sound enclosure (`x_ref in [x_L, x_U]`), early exit on interior cases, and explicit `ROUNDING_UNRESOLVED` on tick-straddling cases. | **Soundness falsification:** any single verified test case where a higher-precision independent reference `x_ref` falls outside `[x_L, x_U]` invalidates the interval implementation. **Utility falsification:** ARSC escalates to max precision on `>= 90%` of interior non-boundary cases or yields `0` resolved savings while adding `> 2x` runtime over fixed max precision. |
| **H4** | **Estimator Sensitivity:** Demand parameter recovery degrades predictably under sparse price levels, narrow dispersion, high order concentration, rounding noise, and step discontinuities. | Accurate recovery on clean high-dispersion isoelastic books and measurable degradation under adverse regimes. | **Correctness falsification:** estimator relative error exceeds `5%` on noise-free, high-dispersion isoelastic synthetic benchmarks (`Q(P) = A * P^ε`). **Regime falsification:** recovery error shows no monotonic increase under controlled sparsity, noise, or concentration stress. |
| **H5** | **Test Effectiveness:** Property-based, conformance, and metamorphic suites catch injected defects missed by small fixed golden-vector sets. | Combined verification suite achieves higher fault detection than golden tests alone. | Falsified if combined property/conformance/metamorphic layers detect `<= 0` additional injected defects beyond the golden-vector suite, or if any critical financial/receipt defect survives undetected (all survivors must be recorded and remediated). |

---

## 4. Core Experimental Subsystems & Controls

### 4.1 Convention-to-Demand (C2D) Propagation Study
- **Independent Ground Truth (`FR-RES-02`):** Baseline reference scenarios are validated via analytic closed-form special cases and independently derived reference vectors, **never** generated by the same production function under test.
- **Perturbation Families:** Single-factor perturbations initially (day-count variant swap, stub direction/length, EOM flag, business-day convention, settlement lag, yield compounding frequency, coupon period interpretation), followed by a documented factorial subset.
- **Mandatory Experimental Controls (`PRD` §9.4):**
  - Fixed random seeds, generator version, and schema version.
  - **Identical investor order book** applied to both baseline and perturbed bond valuations.
  - **Fixed common price grid** for computing normalized integrated absolute difference (NIAD) between cumulative demand curves.
  - **Disjoint development vs. held-out scenario splits** across contract/schedule families (no tuning on held-out scenarios).
  - **Raw scenario-level output preservation** alongside aggregate distributions (median, quantiles, and confidence intervals only where sampling design justifies them).
- **Metrics:** Cash-flow date mismatch count, accrued interest absolute/relative error, dirty/clean price error (currency per 100 and price bps), implied yield error (bps), per-order and aggregate reservation-price displacement, NIAD, signed/absolute elasticity delta, and clearing price/yield delta.

### 4.2 Adaptive Rounding Stability Certificate (ARSC) Study
- **Path Scope Boundary:** Release 1 ARSC covers **only the forward nominal periodic-compounding yield-to-price calculation path** (`P_dirty`, `P_clean`, `AI`). It does **not** enclose the iterative price-to-yield solver, nor does it certify contractual interpretation, market-data truth, or economic model validity.
- **Comparison Baselines:** Fixed Decimal precision `28`, `50`, and `100` vs. configurable adaptive sequence (e.g., `50 -> 80 -> 120 -> 180 -> 256`) checked against an independent higher-precision reference (`>= 512` digits).
- **Metrics:** Enclosure soundness rate, agreement with high-precision reference, quote-rounding ambiguity rate, `ROUNDING_UNRESOLVED` rate, average/maximum precision used, escalation frequency, interval width relative to quote tick, and runtime overhead.

### 4.3 Synthetic Demand & Provenance Controls
- **Orthogonal Metadata:** Every demand run records both `estimation_mode` (`OBSERVED_PRICE_QUANTITY` or `ORDERBOOK_IMPLIED`) and `data_provenance` (`EMPIRICAL` or `SYNTHETIC_EXPERIMENT`).
- **Six Synthetic Generator Families (`PRD` §9.6):** Isoelastic (`Q(P) = A * P^ε`), yield-space exponential (`Q(y) = A * exp(βy)`), heterogeneous investor cohorts, concentrated books, stress books, and noisy/rounded sparse observations—with frozen seeds and held-out generator configs.

### 4.4 Ablation & Controlled Fault-Injection Protocols
- **Ablation Study (`PRD` §9.7):** Remove one safeguard at a time (contract-aware convention context, stub-aware schedules, ARSC adaptive intervals, kernel-based yield-to-price mapping, independent verification, receipt fingerprint checks) and measure impact on correctness, rounding stability, demand distortion, defect detection, and runtime.
- **Controlled Fault Injection (`PRD` Phase 10 `P10-T8`–`P10-T9`):** Inject known defects into isolated test-only copies (wrong day-count denominator, broken EOM roll, missing principal, wrong accrued sign, invalid settlement handling, altered receipt stage) and measure per-layer detection and surviving mutants.
