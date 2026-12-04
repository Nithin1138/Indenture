# ADR-001: Modular Monolith Architecture and Python 3.12+ Runtime

- **Status:** Accepted (Phase 0)
- **Date:** 2026-12-05

## Context

Indenture must satisfy deterministic financial valuation, clean one-command execution within 180 seconds in a clean container, strict dependency pinning, and measurable high-throughput batch processing. Although the employer job description centers on Java/Spring Boot backend roles, the engineering challenge explicitly permits any tech stack and prioritizes mathematical correctness, invariants, reproducibility, and quantitative depth.

## Decision

1. Structure Indenture as a **modular monolith** in Python (`requires-python = ">=3.12,<3.15"`, baseline pinned to `3.12` in `.python-version` and `Dockerfile`).
2. Keep the financial calculation kernel pure and decoupled from CLI, Pydantic boundary adapters, filesystem I/O, networking, and research runners.
3. Manage direct and transitive dependencies strictly via `uv` and `uv.lock` with `pydantic` as the sole runtime dependency.

## Alternatives Considered

- **Java / Spring Boot implementation:** Would align with the JD language but is not required by the challenge and would trade off rapid quantitative prototyping with `Decimal`, Hypothesis, and reproducible research scripts.
- **Microservices / distributed message bus:** Rejected as unnecessary operational complexity that jeopardizes the 180-second clean-container execution mandate without improving pricing correctness.

## Consequences

- Clean offline reproducibility (`make run`, Docker, CI) with minimal dependency surface.
- Process-based batch parallelism can be added cleanly in Phase 12 behind the pure domain kernel without rewriting domain logic.
- Explicitly scopes the codebase to the Python challenge deliverables without building a redundant parallel Java implementation.
