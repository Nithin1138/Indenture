# ADR-005 — Web Application Architecture, Decimal Boundaries, and HTTP Constraints

- **Status:** Accepted (Web Phase 1)
- **Date:** 2026-12-05
- **Supersedes / Extends:** [ADR-001](ADR-001-modular-monolith-and-python-runtime.md), [ADR-002](ADR-002-decimal-arithmetic-and-no-hidden-defaults.md)

## Context

Indenture requires an institutional web workbench (`Next.js` + `TypeScript` frontend paired with a `FastAPI` backend adapter) without compromising the pure Python `Decimal` core (`src/indenture/`), AST layering constraints (`test_architecture_layering_regression.py`), strict input validation, or determinism.

## Decisions

1. **Thin Layer-4 FastAPI Adapter (`src/indenture/api/`):**
   - Place HTTP routers, Pydantic transport envelopes, and domain error handlers alongside `cli.py` (Layer 4).
   - Every endpoint invokes existing pure/orchestration interfaces in Layers 1–3 directly in-process. HTTP handlers MUST NOT spawn `indenture` CLI subprocesses and MUST NOT duplicate financial calculations.
   - AST layering tests will preserve strict isolation for Layers 1–3 (`fastapi` / `pydantic` web bindings stay strictly in Layer 4 and `schema/`).
2. **Decimal-String-Only Wire & UI Contract:**
   - All financial inputs and outputs (`price`, `coupon_rate`, `face_value`, `yield`, `duration`, `convexity`, `DV01`, `tick`, `elasticity`, `quantity`) travel across JSON strictly as canonical base-10 decimal strings.
   - Frontend formatting converts server decimal strings cleanly for visual display (`tabular-nums`) and retains the exact string in attributes/export payloads. Any floating-point projection used by SVG/chart axes stays strictly local to visualization rendering.
3. **Browser-Safe Inputs & Bounded Synchronous HTTP Batching:**
   - Endpoints never accept server filesystem paths from browsers; bundled samples are exposed read-only via an allow-listed `/api/v1/fixtures` catalog.
   - Synchronous HTTP batch requests are bounded (`<= 5 MiB` body, `<= 1,000` items, concurrency-limited via `BoundedSemaphore`), while large `10k–100k` manifests run on CLI `indenture batch` using chunked NDJSON streaming in **`O(chunk_size)` bounded host RAM** (`DiskBackedItemIdIndex` buffers at most `chunk_size` staging IDs in RAM and persists prior `item_id` entries to a temporary disk SQLite `WITHOUT ROWID` table capped at `1 MiB` page cache).
4. **WCAG 2.1 AA Refined Tokens (`tokens.json`):**
   - Preserve the light-first institutional palette (`#F6F7F9`, `#FFFFFF`, `#172033`, `#244B73`, `#2C7A78`) while refining warning ink (`#8A4F09` on `#FEF6E7`, `#92540A` on `#FFFFFF`, reserving `#B7791F` for `>= 3px` graphics) and interactive control borders (`#8A94A6`, `3.06:1`) to pass WCAG 2.1 AA contrast programmatically.

## Consequences

- Existing CLI, test suites, golden vectors, invariants, and AST architecture gates remain 100% intact.
- Frontend engineering proceeds cleanly from frozen tokens, explicit page contracts, and verifiable API specifications starting in Phase 2 (`FastAPI`) and Phase 3 (`Next.js`).
