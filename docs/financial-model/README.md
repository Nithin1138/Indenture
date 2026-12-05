# Financial Model Specification

> **Status:** Mathematical specifications complete and aligned; day-count conventions (`conventions.day_count`), calendars (`conventions.calendars`), schedule compilation (`schedule.compiler`), Decimal policy & outward-rounded intervals (`numerics`), market-data trust gate & immutable snapshots (`marketdata`), cash-flow generation (`cashflows.generator`), yield pricing (`pricing.yield_pricer`), safeguarded yield solving (`pricing.yield_solver`), forward ARSC stability certification and high-precision reference comparison (`pricing.arsc`), risk sensitivities (`risk.metrics`), separated observed/order-book demand engines (`demand`), canonical receipts (`receipts`), and version-aware replay (`replay`) are implemented and tested; C2D research and batch benchmark runners remain planned.

## Financial Model Specifications

- **[`MATHEMATICAL_SPECIFICATION.md`](MATHEMATICAL_SPECIFICATION.md):** Formal definitions, input domains, equations, solver rules, ARSC interval arithmetic, risk sensitivities, demand/auction mathematics, and 5 worked numerical examples.
- **[`CONVENTION_MATRIX.md`](CONVENTION_MATRIX.md):** Side-by-side comparison of all 6 day-count conventions (`30_360_US_NASD`, `30E_360_EURO`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, `ACT_ACT_ICMA`), February/31st edge cases, business-day rules, and stub constraints.
- **[`TEST_VECTOR_PLAN.md`](TEST_VECTOR_PLAN.md):** Independent golden/boundary vector plan, provenance rules, and numerical tolerances.

For system invariants (`INV-01`–`INV-12`) and functional requirements, see [`docs/product/REQUIREMENTS_TRACEABILITY.md`](../product/REQUIREMENTS_TRACEABILITY.md).
