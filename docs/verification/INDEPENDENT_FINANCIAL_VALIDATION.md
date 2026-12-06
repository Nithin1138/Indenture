# Independent Financial Reference Validation (`QuantLib 1.44` & Analytical Oracles)

> **Status:** Executed & Verified (`tests/differential/test_quantlib_reference_suite.py`)  
> **Scope Boundary:** QuantLib (`QuantLib>=1.44,<2.0`) is strictly isolated in `[dependency-groups].dev` and AST-forbidden across all production packages under `src/indenture/`. Production pricing remains self-contained Python `decimal.Decimal` (`prec=50`, `ROUND_HALF_EVEN`).

---

## 1. Independent Oracle Methodology

To avoid verifying Indenture solely against self-authored functions, [`tests/differential/test_quantlib_reference_suite.py`](../../tests/differential/test_quantlib_reference_suite.py) validates production outputs against three independent sources:

1. **QuantLib 1.44 (`ql.Schedule`, `ql.FixedRateBond`, `ql.ZeroCouponBond`, `ql.BondFunctions`):** Industry-standard C++ fixed-income library run in test-only differential comparisons (`1e-13` IEEE-754 double bounds for day counts, `1e-12` accrued interest, `1e-11` clean/dirty price & central DV01, `1e-10` YTM & duration, `1e-9` convexity).
2. **Independent 120-Digit First-Principles Analytical & `Fraction` Oracle:** Separately derived exact rational day counts and 120-digit direct-$\tau_i$ compounding series (`1e-40` prices & accrued interest, `1e-24` duration, `1e-22` convexity & central DV01, `1e-12` YTM solver round-trip).
3. **External Published Vectors (`tests/golden/test_day_count_vectors.py`, `tests/golden/test_bond_pricing_vectors.py`):** ISDA 2006 §4.16(f)/(g) day-count edge cases, ICMA Rule 251 examples, and Microsoft Excel `PRICE(2008-02-15, 2017-11-15, 5.75%, 6.5%, 100, 2, 0) = 94.63436162`.

### Explicit Five-Tier Precision Separation (`50` vs. `50..256` vs. `120` vs. `500` vs. `600` Digits)

| Tier | Component / File | Precision Mode | Purpose & Tolerance Boundary |
|---|---|---|---|
| **Production Kernel** | `src/indenture/{pricing,risk,demand}/` | `decimal.Decimal(prec=50, ROUND_HALF_EVEN)` | Live valuation, safeguarded YTM (`1e-18` step / `1e-24` residual), `1 bp`-normalized FD risk (`h=1e-4`), and demand OLS inference |
| **ARSC Interval Ladder** | `src/indenture/pricing/arsc.py` | Escalating `prec=(50, 80, 120, 180, 256)` | Outward-rounded `DecimalInterval` verification of forward yield-to-price tick rounding (`ROUNDING_UNRESOLVED` -> `INV-12` replay block) |
| **QuantLib & Analytical Suite** | `tests/differential/test_quantlib_reference_suite.py` | `QuantLib 1.44` (`IEEE-754 float64`) + `120`-digit `Fraction`/Decimal | Independent C++ parity (`1e-13..1e-9`) & high-precision direct-$\tau_i$ checks across `520` bonds (`<= 1e-40` prices/AI, `<= 1e-24` dur, `<= 1e-22` conv/DV01, `<= 1e-12` YTM) |
| **Deep Multi-Convention Oracle** | `tests/differential/test_independent_reference.py` | `fractions.Fraction` + `Context(prec=500)` | Separate multi-convention schedules & quantized target inversion (`<= 1e-32` prices, `<= 1e-28` YTM vs. quantized target) |
| **ARSC Boundary Ground Truth** | `src/indenture/research/arsc_study.py` | `Context(prec=600)` | Ground-truth enclosure audit proving zero under-enclosures across `23` interior and `+10^-60` midpoint tie-break bonds (`H3`) |

---

## 2. Case Counts & Convention Matrix (`180` Day Counts + `520` Diverse Bonds)

### 2.1 Day-Count Vector Parity (`180` Pairs)
- `30_360_US_NASD (end_of_month=True)` $\leftrightarrow$ `ql.Thirty360(ql.Thirty360.USA)`: exact `Fraction` match + `<= 1e-13` QuantLib match.
- `30_360_US_NASD (end_of_month=False)` $\leftrightarrow$ `ql.Thirty360(ql.Thirty360.BondBasis)`: exact `Fraction` match + `<= 1e-13` QuantLib match.
- `30E_360_EURO` $\leftrightarrow$ `ql.Thirty360(ql.Thirty360.European)`: exact `Fraction` match + `<= 1e-13` QuantLib match.
- `ACT_360` $\leftrightarrow$ `ql.Actual360()`: exact `Fraction` match + `<= 1e-13` QuantLib match.
- `ACT_365F` $\leftrightarrow$ `ql.Actual365Fixed()`: exact `Fraction` match + `<= 1e-13` QuantLib match.
- `ACT_ACT_ISDA` $\leftrightarrow$ `ql.ActualActual(ql.ActualActual.ISDA)`: exact `Fraction` match + `<= 1e-13` QuantLib match.
- `ACT_ACT_ICMA` $\leftrightarrow$ `ql.ActualActual(ql.ActualActual.ISMA, ql_sched)`: exact `Fraction` match + `<= 1e-13` QuantLib match across regular, short-stub, and multi-period long-stub windows.

### 2.2 Diverse 520-Bond Verification Matrix (Reproducible Seed `20261206`)

| Dimension | Coverage Across 520 Cases |
|---|---|
| **Instrument Mix** | `480` Fixed-Rate Bullet + `40` Zero-Coupon (`1Y`–`30Y` tenors) |
| **Accrual Day Count** | `30_360_US_NASD` (`88`), `30E_360_EURO` (`88`), `ACT_360` (`88`), `ACT_365F` (`89`), `ACT_ACT_ISDA` (`88`), `ACT_ACT_ICMA` (`79`) |
| **Stub Structure** | `NONE` (`212`), `LONG_FINAL` (`120`), `SHORT_FINAL` (`89`), `LONG_INITIAL` (`58`), `SHORT_INITIAL` (`41`) |
| **Coupon Frequencies** | Annual (`107`), Semiannual (`149`), Quarterly (`126`), Monthly (`138`) |
| **Yield Regimes** | Negative (`-2.0%`, `-1.5%`: `98`), Zero (`0.0%`: `91`), Normal (`3.25%`–`9.0%`: `185`), High (`14.5%`–`22.0%`: `146`) |
| **Calendars & BDC** | `EXAMPLE_INR_CALENDAR` (`263`), `WEEKEND_ONLY` (`257`); `MODIFIED_FOLLOWING` (`156`), `UNADJUSTED` (`138`), `FOLLOWING` (`118`), `PRECEDING` (`108`) |

---

## 3. Verification Outcomes & Documented Model Differences

- **All 520 / 520 bonds** match the independent 120-digit first-principles analytical oracle within `<= 1e-40` (dirty price, clean price, accrued interest), `<= 1e-24` (Macaulay & modified duration), `<= 1e-22` (convexity & central DV01), and `<= 1e-12` (safeguarded YTM solver round-trip).
- **All 480 / 480 bullet schedules & accrued-interest amounts** match `ql.FixedRateBond` (`unadjusted_dates`, `payment_date` across `WEEKEND_ONLY` and `EXAMPLE_INR_CALENDAR`, and `accruedAmount <= 1e-12`).
- **371 / 371 additive yield-basis cases** (`347` bullets + `24` zero-coupon across `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`, `ACT_ACT_ICMA`) achieve full end-to-end QuantLib parity on dirty price (`<= 1e-11`), clean price (`<= 1e-11`), YTM (`<= 1e-10`), Macaulay/modified duration (`<= 1e-10`), convexity (`<= 1e-9`), central-bump DV01 (`<= 1e-11`), and exact 2nd-order Taylor `BondFunctions.basisPointValue` parity (`<= 1e-11`).

### Explained Reference-Model Differences (Not Tolerance Relaxation)

1. **Non-Additive `30/360` Yield Discounting (`133` bullets + `16` ZCBs):** QuantLib `CashFlows::npv` / `duration` chains discounting incrementally across coupon intervals and computes the active first period's remaining time as `(full_period - accrued)` (e.g., `[2025-10-13, 2025-10-31)` yields `30/360 - 13/360 = 17/360` in QuantLib). Indenture explicitly specifies direct $\tau_i = \text{day\_count}(d_{\text{settle}}, \text{target}_i)$ (`MATHEMATICAL_SPECIFICATION.md` §4.2), yielding `18/360 = 0.05`. Neither calculation is defective; both are verified cleanly against their respective formulas in `test_quantlib_model_semantic_differences_are_exact_and_explained`.
2. **QuantLib `BondFunctions.basisPointValue` vs. Central DV01:** QuantLib computes a 2nd-order Taylor one-sided shift ($-P' \cdot 10^{-4} + \frac{1}{2} P'' \cdot 10^{-8}$), whereas Indenture reports symmetric central difference $\frac{P(y - h) - P(y + h)}{2} \approx -P' \cdot 10^{-4}$. Both agree to `<= 1e-11` once the explicit convexity term is accounted for.
3. **Explicit `roll_convention` vs. Anchor-Inferred Roll (`DAY_31` + Apr 30 / Feb EOM):** Indenture preserves an explicit `roll_convention` field (`DAY_31` keeps July 31 even on `2026-04-30` maturity with `end_of_month=False`), whereas QuantLib `ql.Schedule` with `endOfMonth=False` infers the roll day solely from the maturity/coupon date (`30`). When testing `eom=False` on clamped months in QuantLib, `ql.FixedRateCoupon` derives `refPeriodStart = firstCoupon - 1M` locally (`Nov 30 -> Oct 30`, 31 days) whereas Indenture preserves contractual `DAY_31` (`Oct 31 -> Nov 30`, 30 days).

---

## 4. Reproducibility Command

```bash
uv run --locked --no-editable pytest -v tests/differential/test_quantlib_reference_suite.py
```
