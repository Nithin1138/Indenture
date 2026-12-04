# Financial Model Specification

> **Status:** Planned specification. None of the financial calculation modules are implemented in the current scaffold commit.

## Planned Release 1 Scope

- **Instruments:** Fixed-rate bullet bonds and zero-coupon bonds, quoted per 100 face value with explicit notional and currency.
- **Day-Count Conventions:** `30_360_US_NASD`, `30E_360_EURO`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, and `ACT_ACT_ICMA` (requiring explicit coupon frequency and nominal reference periods).
- **Schedules & Calendars:** Forward/backward generation, explicit end-of-month (EOM) roll handling, short/long initial and final stubs, separation of unadjusted accrual dates from business-day-adjusted payment dates (`Following`, `Modified Following`, `Preceding`), and explicit versioned holiday calendars.
- **Pricing & Risk:** Nominal periodic-compounding dirty/clean price calculation with explicit domain check (`1 + y/m > 0`), safeguarded Newton/bisection price-to-yield solver, Macaulay/modified duration, convexity, and explicitly signed DV01/PV01.
- **Numerical Stability (ARSC):** Outward-rounded interval arithmetic for supported operations to test whether a computed price interval rounds unambiguously to a single configured quote tick.

For full mathematical equations and invariants (`INV-01` through `INV-12`), see [`docs/product/PRD.md`](../product/PRD.md) Sections 5–8 and 14.
