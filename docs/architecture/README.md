# Architecture Overview

> **Status:** Core valuation, trust-gate, ARSC interval, demand, canonical receipt, deterministic replay, and research experiment layers implemented (`domain`, `provenance`, `schema`, `compiler`, `conventions`, `schedule`, `numerics`, `marketdata`, `cashflows`, `pricing`, `risk`, `demand`, `receipts`, `replay`, `research`, `cli.py`); batch orchestration remains planned.

Indenture is structured as a **modular monolith** with a pure financial calculation kernel isolated from I/O adapters, schema validation, and experimental runners.

## Dependency Direction Rules

1. **Domain & Financial Core** (`domain/`, `conventions/`, `schedule/`, `numerics/`, `marketdata/`, `cashflows/`, `pricing/`, `risk/`, `demand/` active):
   - Must not import CLI, filesystem, network, Pydantic, or research modules.
   - Must construct `decimal.Decimal` exclusively from strings or integers under explicit contexts.
2. **Boundary & Validation Layer** (`schema/`, `compiler/` active):
   - Validates untrusted JSON inputs and compiles immutable canonical domain objects.
   - Rejects binary floats, non-finite numbers (`NaN`, `Infinity`), and silent material defaults.
3. **Evidence & Orchestration** (`receipts/`, `replay/`, `cli.py` active; `batch/` planned):
   - Serializes canonical calculation payloads without altering calculation results.
   - Isolates per-item batch errors and initializes explicit `Decimal` contexts in worker processes.
4. **Research Layer** (`research/` active; `experiments/`):
   - Invokes the production engine solely through stable public interfaces and reports results transparently under pinned seeds without importing back into Layer 1–3 modules.

See [`docs/product/PRD.md`](../product/PRD.md) Section 10 for the complete module catalog and data contracts.
