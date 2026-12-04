# ADR-002: Decimal-Only Financial Inputs and Zero Hidden Material Defaults

- **Status:** Accepted (Phase 0)
- **Date:** 2026-12-05

## Context

Binary IEEE-754 floating-point representations (`float`) introduce representation rounding errors for decimal coupon rates, face values, and quote ticks (e.g., `0.0725`, `0.0001`). Furthermore, silently defaulting missing contractual conventions (day count, business-day adjustment, compounding frequency, settlement lag) produces plausible-looking but contractually wrong prices.

## Decision

1. Reject binary `float`, `NaN`, and `Infinity` at all financial input boundaries; construct `decimal.Decimal` exclusively from strings or integers.
2. Require explicit `Decimal` context configuration (precision, rounding mode, exponent bounds, traps) per calculation and inside every worker process.
3. Require all material contractual conventions to be explicitly supplied and registered; missing or unsupported terms fail immediately with typed domain errors.

## Alternatives Considered

- **Binary `float` or NumPy `float64` in the core kernel:** Faster raw array math, but violates financial determinism/exact decimal representation requirements and blurs rounding provenance.
- **Implicit market defaults when fields are omitted:** Convenient for toy inputs, but unsafe and incompatible with convention-aware verification and C2D studies.

## Consequences

- Guaranteed input fidelity and deterministic cross-platform decimal behavior.
- Requires explicit schema definitions and clear typed error messages so users know every required contractual parameter.
- Transcendental `Decimal` operations (`ln`, `exp`) remain finite-precision rounded operations and are therefore paired with ARSC interval enclosures in Phase 8 rather than assumed exact.
