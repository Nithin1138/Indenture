# Architecture Overview

> **Status:** Modular monolith architecture partially implemented (`domain`, `provenance`, `schema`, `compiler`, `conventions`, `schedule`, `numerics`, `cashflows`, `pricing`, `risk`); remaining adapter, evidence, and research layers are planned.

Indenture is structured as a **modular monolith** with a pure financial calculation kernel isolated from I/O adapters, schema validation, and experimental runners.

## Dependency Direction Rules

1. **Domain & Financial Core** (`domain/`, `conventions/`, `schedule/`, `numerics/`, `cashflows/`, `pricing/`, `risk/` active):
   - Must not import CLI, filesystem, network, Pydantic, or research modules.
   - Must construct `decimal.Decimal` exclusively from strings or integers under explicit contexts.
2. **Boundary & Trust Gate** (`schema/`, `compiler/`, `marketdata/` — *planned*):
   - Validates untrusted JSON inputs and compiles immutable canonical domain objects.
   - Rejects binary floats, non-finite numbers (`NaN`, `Infinity`), and silent material defaults.
3. **Evidence & Orchestration** (`receipts/`, `replay/`, `verification/`, `batch/`, `cli.py`):
   - Serializes canonical calculation payloads without altering calculation results.
   - Isolates per-item batch errors and initializes explicit `Decimal` contexts in worker processes.
4. **Research Layer** (`research/`, `experiments/`):
   - Invokes the production engine solely through stable public interfaces.

See [`docs/product/PRD.md`](../product/PRD.md) Section 10 for the complete module catalog and data contracts.
