# Convention Comparison Matrix (`Phase 1`)

**Status:** Active Reference Matrix (`v0.1.0`)  
**Date:** 2026-12-05  
**Product:** Indenture

---

## 1. Day-Count Convention Comparison

| Convention ID | Required Context | 31st Day Rule ($D_1, D_2$) | February 28/29 Rule | Year / Period Denominator | Additivity on Arbitrary Split? | Yield Time-Basis Eligibility (Release 1) |
|---|---|---|---|---|---|---|
| `30_360_US_NASD` | `end_of_month: bool` | $D_1=31 \to 30$; $D_2=31 \to 30$ iff $D_1' \in \{30,31\}$ | When `end_of_month=True`: Feb-end $D_1 \to 30$, and Feb-end $D_2 \to 30$ if Feb-end $D_1$. When `False`: no Feb rule. | $360$ | Conditional (not guaranteed across month-end splits) | Yes (direct $[d_{\text{settle}}, p_i)$ with explicit `end_of_month`) |
| `30E_360_EURO` | None | $D_1=31 \to 30$; $D_2=31 \to 30$ independently | None (Feb 28/29 remain 28/29) | $360$ | Yes across month-internal splits; check 31st boundaries | Yes (direct $[d_{\text{settle}}, p_i)$) |
| `ACT_360` | None | None | Actual days | $360$ | Yes ($\alpha(a,b)+\alpha(b,c)=\alpha(a,c)$) | Yes (direct $[d_{\text{settle}}, p_i)$) |
| `ACT_365F` | None | None | Actual days (ignores leap year in denominator) | $365$ | Yes | Yes (direct $[d_{\text{settle}}, p_i)$) |
| `ACT_ACT_ISDA` | None | None | Splits across Jan 1 boundary; leap year uses $366$, non-leap uses $365$ | $365$ / $366$ per year slice | Yes | Yes (direct $[d_{\text{settle}}, p_i)$) |
| `ACT_ACT_ICMA` | `frequency` $m \in \{1,2,4,12\}$ + anchored quasi-coupon grid $\{r_k\}$ (with `end_of_month`) | None | Uses actual days inside each nominal coupon period | $m \cdot \Delta_{\text{act}}(r_k, r_{k+1})$ | Yes **within** the same fixed nominal reference grid | Quasi-coupon sum $m \cdot \alpha_{\text{ICMA}}(d_{\text{settle}}, u_i)$ only when $m_y = m$ |

---

## 2. `30_360_US_NASD` vs. `30E_360_EURO` Edge-Case Differences

| Interval $[d_1, d_2)$ | `30_360_US_NASD` (`eom=True`) | `30_360_US_NASD` (`eom=False`) | `30E_360_EURO` | Why They Differ |
|---|---|---|---|---|
| `2025-01-30` to `2025-03-31` | `60 / 360` | `60 / 360` | `60 / 360` | Both $D_1=30$ and $D_2=31 \to 30$ |
| `2025-01-29` to `2025-03-31` | `62 / 360` | `62 / 360` | `61 / 360` | US keeps $D_2=31$ when $D_1=29$; Euro always clamps $D_2=31 \to 30$ |
| `2025-02-28` to `2025-03-31` | `30 / 360` | `33 / 360` | `32 / 360` | US `eom=True` maps Feb 28 $\to 30$, triggering $D_2=31 \to 30$; Euro maps only $D_2=31 \to 30$ |
| `2024-02-29` to `2025-02-28` | `360 / 360` | `359 / 360` | `359 / 360` | US `eom=True` maps both Feb-ends to $30$ |

---

## 3. Business-Day Adjustments & Settlement Rules

| Rule Identifier | Behavior on Non-Business Day $d$ | Month-Boundary Rollback? | Required Inputs |
|---|---|---|---|
| `UNADJUSTED` | Returns $d$ unchanged | No | None |
| `FOLLOWING` | Earliest business day $d' > d$ | No | Versioned calendar `(calendar_id, calendar_version)` |
| `PRECEDING` | Latest business day $d' < d$ | No | Versioned calendar `(calendar_id, calendar_version)` |
| `MODIFIED_FOLLOWING` | `FOLLOWING(d)` unless month changes; otherwise `PRECEDING(d)` | Yes (stays in $d$'s month) | Versioned calendar `(calendar_id, calendar_version)` |

---

## 4. Schedule Stubs & Zero-Coupon Exclusions

| Feature | Supported Values (Release 1) | Required Context / Rejection Behavior |
|---|---|---|
| Generation Direction | `BACKWARD`, `FORWARD` | Explicit in term sheet; missing value rejected; Release 1 supports at most one stub per bond |
| Stub Rules | `NONE`, `SHORT_INITIAL`, `LONG_INITIAL`, `SHORT_FINAL`, `LONG_FINAL` | `NONE` rejects non-divisible tenors; initial stubs require `BACKWARD`; final stubs require `FORWARD`; `LONG_*` rejects total tenors `< 1` regular period |
| Zero-Coupon Day Count | Period-independent conventions for yield `time_basis` | `ACT_ACT_ICMA` rejected on zero-coupon bonds unless explicit notional reference frequency & schedule are supplied |

---

## 5. Indian G-Sec Example Profile (`ASM-05` Reference)

Per RBI's educational primer (`[R4]`, `FAQView.aspx?Id=79`), Indian dated Government Securities are modelled in Indenture only as an **explicitly configured versioned example profile** (never as an implicit default):

- **Coupon frequency:** Semiannual (`m = 2`)
- **Day count (example profile):** `30E_360_EURO` (or explicitly specified `30_360` variant matching the issue's contractual terms; note `Coupon_i = F * c * alpha_i` reduces to `F * c / 2` on regular 6-month `30E_360_EURO` periods whose boundaries do not fall in February, whereas Feb-end periods evaluate `178/360` or `179/360` and `182/360` or `181/360` unless a fixed `F * c / m` coupon-payment rule is specified)
- **Settlement:** Explicit `settlement_lag_business_days = 1` (`T+1`) with a versioned sample `EXAMPLE_INR_CALENDAR` (labelled synthetic/sample unless verified against an official NSE/RBI holiday schedule)
- **Auction example:** Explicit `auction_method` matching the relevant RBI issue notification (`MULTIPLE_PRICE` or `UNIFORM_PRICE`)
