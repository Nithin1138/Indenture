# Test-Vector Plan (`Phase 1`)

**Status:** Active Verification Matrix (`v0.1.0`; implemented in `tests/golden/`, `tests/conformance/`, `tests/differential/`, and `tests/numerical/`)  
**Date:** 2026-12-05  
**Product:** Indenture

This document defines the independent test vectors, tolerance policies, and invariant checks required before any Phase 2–10 financial module can be marked `DONE`. Consistent with `FR-RES-02`, reference expectations must come from **closed-form analytic derivations** or **independently checked external reference calculations**, never by copying outputs from Indenture's own production functions.

---

## 1. Tolerance & Provenance Policy

| Category | Tolerance | Provenance Required |
|---|---|---|
| Exact rational day counts (`30/360`, `ACT/360`, `ACT/365F`, `ACT/ACT ISDA`, `ACT/ACT ICMA`) | Exact numerator/denominator fraction match (or `<= 1e-24` in `Decimal(prec=50)`) | Hand-verified arithmetic / ISDA-ICMA formula derivation |
| Schedule unadjusted & adjusted dates | Exact ISO-8601 date equality | Calendar + roll rule hand trace |
| Periodic-compounding clean/dirty/AI | `<= 1e-12` per 100 face (unrounded) and exact quote-tick match after `round_to_tick` | Closed-form geometric series / analytic par & zero-coupon checks |
| Yield solver round-trip | `|P(y_solved) - P_target| <= 1e-12` AND `(|y_new - y_prev| <= 1e-12 OR (y_hi - y_lo) <= 1e-12)` (plus `|y_solved - y_true| <= 1e-10` on well-conditioned tenors) | Known-yield forward price -> inverse solve |
| Finite-difference vs. analytic risk | `|D_mod_analytic - D_mod_fd| <= 1e-7`, `|Conv_analytic - Conv_fd| <= 1e-5` (bump $h=10^{-6}$) | Analytic derivative vs. central finite difference |
| ARSC enclosures | `0` under-enclosures against `prec >= 512` reference | Independent high-precision evaluation |
| Synthetic demand recovery | Clean high-dispersion isoelastic relative error `< 1e-6` (two-point / exact OLS) | Independent generator with frozen seed & known $(A, \varepsilon)$ |

---

## 2. Planned Golden & Boundary Vector Suites

### 2.1 Day-Count & Leap-Year Boundary Matrix (`Phase 3`)
1. **31st & February boundaries (`30_360_US_NASD` vs `30E_360_EURO`):**
   - `[2025-01-29, 2025-03-31)`, `[2025-02-28, 2025-03-31)` (`eom=True` vs `eom=False`), `[2024-02-29, 2025-02-28)`, `[2024-02-29, 2024-03-31)`, `[2024-08-31, 2025-02-28)` (`178/360` under both `30_360_US_NASD` `eom=True` and `30E_360_EURO`), and `[2025-02-28, 2025-08-31)` (`180/360` under `30_360_US_NASD` `eom=True` vs `182/360` under `30E_360_EURO`).
2. **Leap-year crossing (`ACT_ACT_ISDA`):**
   - Single-year leap `[2024-01-01, 2024-07-01)` (`182/366`), cross-year `[2023-10-01, 2024-04-01)` (`92/365 + 91/366`), multi-year spanning leap and non-leap years `[2023-06-15, 2026-06-15)`.
3. **ICMA reference periods (`ACT_ACT_ICMA`):**
   - Regular semiannual/quarterly periods (`1/m` exact), short initial stub `[2025-03-01, 2025-07-15)` backward-anchored on `[2025-01-15, 2025-07-15)`, long initial stub `[2024-11-01, 2025-07-15)` partitioned at `2025-01-15`, **mid-stub accrued interest** inside that long stub at `2024-12-01` and `2025-03-01`, **forward-anchored final stub** `[2025-07-15, 2025-10-15)`, and typed error checks when `frequency`/reference grid is missing or zero-coupon lacks notional context.

### 2.2 Schedule, Settlement & Calendar Vectors (`Phase 3`)
- Month-end roll on the 31st across 30-day months and Feb 28/29 (`2024-02-29` -> `2024-08-31` -> `2025-02-28` -> `2025-08-31`); non-EOM anchor with `eom=True` rejected (`INVALID_EOM_ANCHOR`).
- `MODIFIED_FOLLOWING` crossing a month-end weekend/holiday (`2026-10-31` Sat -> `2026-10-30` Fri vs `FOLLOWING` `2026-11-02` Mon).
- **Backward & forward settlement boundary checks:** Reject $u_i \le d_{\text{settle}} < p_i$ and $p_i \le d_{\text{settle}} < u_i$ (`AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY`), and reject $d_{\text{settle}} \ge \min(u_N, p_N)$ (`MATURED_INSTRUMENT`, e.g. `2026-10-30` when $p_N = 2026\text{-}10\text{-}30 < u_N = 2026\text{-}10\text{-}31$).
- `T+0` vs `T+1` settlement lag from a weekend `trade_date` (confirming `FOLLOWING` normalization prevents collision).
- `SHORT_INITIAL`, `LONG_INITIAL`, `SHORT_FINAL`, `LONG_FINAL`, and rejection of `< 1`-period `LONG_*` or indivisible `NONE`.
- Unadjusted accrual dates preserved intact while $p_i$ shifts for holidays (`INV-06`).

### 2.3 Cash-Flow, Pricing, Solver & Risk Vectors (`Phases 4–5`)
- **Analytic Par Bond:** Matched regular coupon/compounding/accrual on coupon date (`AI=0`, `P_clean = P_dirty = 100.0000`).
- **Mid-Period Accrued Interest & Clean/Dirty Reconciliation (`INV-04`):** Coupon rate `7.25%`, semiannual, mid-period settlement; verify `Dirty = Clean + AI`.
- **Irregular Stub & `ACT_ACT_ICMA` Yield Discounting:** Short final stub and long initial stub evaluated with quasi-coupon period counting $m \cdot \alpha_{\text{ICMA}}(d_{\text{settle}}, u_i)$.
- **Zero-Coupon Bond:** Single maturity redemption, `AI = 0`, positive and valid negative yield (`y = -0.015`, `m = 2`).
- **`30/360` Zero-Discount-Time Degeneracy:** $d_{\text{settle}} = \text{month-30}$, $p_N = \text{month-31}$ ($\tau_N = 0$) rejected cleanly by solver (`DEGENERATE_ZERO_DISCOUNT_TIME`, no `DivisionByZero` trap).
- **Solver Robustness:** Left-sided monotone Newton convergence without bracket stall; geometric expansion above `y_max = 5.0` for distressed short-dated bonds (`P = 80`, 30 days); steep discount (`P = 45.0`), deep premium (`P = 140.0`), negative yield (`P = 103.5`), valid high-yield `CLEAN_PRICE <= 0` when `DIRTY_PRICE > 0`, and `INVALID_PRICE_TARGET` on `P_dirty <= 0`.

### 2.4 Market Trust Gate, Demand, ARSC & Replay Vectors (`Phases 6–9`)
- **Trust Gate (`INV-07`, `INV-09`):** Fresh `ACCEPT`, border-stale `WARN`, expired-stale `REJECT`, future timestamp `REJECT`, duplicate conflict `REJECT`, missing required yield `REJECT`.
- **Observed vs. Order-Book Demand:** Zero price change (`INSUFFICIENT_DEMAND_DATA`), identical zero quantity, 5-point clean isoelastic OLS recovery, stepwise demand curve discontinuity behavior, clean-price vs dirty-price chain-rule parity, and `UNIFORM_PRICE` vs `MULTIPLE_PRICE` auctions (with non-competitive carve-out, Hamilton lot-size remainder, and under-subscription).
- **ARSC Boundaries:** Non-terminating rational inputs (`m_y = 12`, `ACT_365F`) re-enclosed across precision escalation vs `prec >= 512` reference (`0` under-enclosures); non-power-of-10 tick (`"0.03125"`) without double-rounding; near-midpoint escalation; exact midpoint returning `ROUNDING_UNRESOLVED`.
- **Receipts & Replay (`INV-01`, `INV-10`, `INV-12`):** Identical payload hash across runs; single field tamper triggers `MISMATCH`; convention/engine version change triggers `UNSUPPORTED_REPLAY_VERSION` or mismatch.
