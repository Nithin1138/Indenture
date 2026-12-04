# ADR-003: Strictly Separated Demand Estimation Modes and Data Provenance

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The challenge asks for "price elasticity of demand" alongside bond pricing without specifying whether inputs are empirical price/quantity observations or investor order books with yield limits. Furthermore, testing parameter recovery of an observed-data estimator using synthetic isoelastic data (`Q(P) = A * P^ε`) requires identifying both *which estimator* is running and *whether the input data are empirical or synthetic*. Collapsing mode and provenance into a single enum creates a contradiction.

## Decision

1. Enforce two orthogonal, mandatory metadata fields on every demand input and output:
   - `estimation_mode`:
     - `OBSERVED_PRICE_QUANTITY`: two-point midpoint arc elasticity and gated multi-point log-log diagnostics (plus yield-space chain-rule transformation where specified).
     - `ORDERBOOK_IMPLIED`: investor limit yields converted to reservation prices via the exact production bond-pricing kernel, aggregated into a stepwise cumulative demand curve with interval arc elasticity and optional explicitly configured auction clearing.
   - `data_provenance`:
     - `EMPIRICAL`: real market/auction observations with source, unit, and observation-type provenance (e.g., indication, submitted bid, accepted bid, or executed-volume proxy).
     - `SYNTHETIC_EXPERIMENT`: deterministic generated data with fixed seed and generator configuration.
2. Never silently convert one mode or provenance into another, and label every synthetic or implied result visibly.

## Alternatives Considered

- **Single combined 3-value enum (`OBSERVED`, `SIMULATED_ORDERBOOK`, `SYNTHETIC_EXPERIMENT`):** Ambiguous when running the `OBSERVED_PRICE_QUANTITY` estimator on synthetic recovery benchmarks.
- **Implementing only one estimation mode:** Risks mismatching evaluator expectations if unseen evaluation workloads test the other interpretation.

## Consequences

- Both interpretations and synthetic validation benchmarks coexist cleanly without semantic confusion.
- Adds schema and validation discipline in Phase 7 to verify sample sufficiency, unit comparability, and step-discontinuity handling.
