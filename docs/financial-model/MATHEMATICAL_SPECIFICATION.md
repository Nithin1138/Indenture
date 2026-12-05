# Mathematical Specification (`Phase 1`)

**Status:** Active Specification (`v0.1.0`; implemented & verified across golden, differential, invariant, and ARSC suites)  
**Date:** 2026-12-05  
**Product:** Indenture  
**Scope:** Release 1 fixed-rate bullet bonds and zero-coupon bonds (cum-coupon only)

Every financial calculation in Indenture uses Python `decimal.Decimal` constructed strictly from strings or integers under an explicit context (`precision`, `rounding`, exponent limits, traps). Binary `float`, `NaN`, and `Infinity` are rejected at input boundaries.

---

## 1. Bond Lifecycle, Dates, and Quote Basis (`P1-T1`)

### 1.1 Distinct Contractual Date Concepts

Indenture represents the following dates as distinct fields and **never** overwrites unadjusted accrual dates with adjusted payment dates:

| Symbol / Field | Definition |
|---|---|
| `issue_date` ($d_{\text{issue}}$) | Date the security is issued. |
| `trade_date` ($d_{\text{trade}}$) | Optional execution date for market/trade provenance (required when settlement lag is used). |
| `settlement_date` ($d_{\text{settle}}$) | Date cash and security settle. Either supplied explicitly or computed via `settlement_lag_business_days` from `trade_date` using `settlement_calendar_id`. |
| `accrual_start_date` ($d_{\text{acc0}}$) | Date interest begins accruing (dated date). Must satisfy $d_{\text{acc0}} < d_{\text{mat}}$. |
| `first_coupon_date` ($d_{c,1}$) | Optional explicit unadjusted end date of the first coupon period (initial stub boundary). |
| `last_coupon_date` ($d_{c,\text{last}}$) | Optional explicit unadjusted boundary date preceding maturity (final stub boundary). |
| `maturity_date` ($d_{\text{mat}}$) | Contractual principal redemption date (unadjusted, $u_N = d_{\text{mat}}$). |
| Unadjusted schedule dates $\{u_0, u_1, \dots, u_N\}$ | Contractual accrual period boundaries ($u_0 = d_{\text{acc0}}$, $u_N = d_{\text{mat}}$). |
| Adjusted payment dates $\{p_1, \dots, p_N\}$ | Business-day-adjusted cash-flow payment dates derived from $\{u_1, \dots, u_N\}$ using `business_day_convention` and `calendar_id`. |

### 1.2 Face Value, Principal Basis, and Quote Normalization

- Let $N_{\text{face}} > 0$ be the contractual face/notional amount in currency $C$, and $Q_{\text{basis}} = 100$ be the Release 1 quotation basis (`PER_100_FACE`).
- Let $c \ge 0$ be the annual nominal coupon rate as a decimal (e.g., `"0.0725"` for $7.25\%$), and $m \in \{1, 2, 4, 12\}$ be the coupon frequency per year (for zero-coupon bonds, $c = 0$).
- **Quoted Price per 100 vs. Total Trade Consideration:**
  - All per-100 prices ($P_{\text{clean}}$, $P_{\text{dirty}}$, $AI_{\text{per100}}$) use principal basis $F = 100$.
  - For a trade notional $N_{\text{trade}} > 0$:
    $$\text{Consideration}(N_{\text{trade}}) = P_{\text{dirty}} \times \frac{N_{\text{trade}}}{100}$$
  - Intermediate per-100 pricing does **not** round to quote tick; tick rounding occurs only at defined output boundaries.

### 1.3 Clean Price, Dirty Price, Accrued Interest, and Settlement Precedence

Release 1 is **strictly cum-coupon**. Ex-coupon periods are excluded (`UNSUPPORTED_CONVENTION` if requested). Under matched contractual accrual, settlement, and quote conventions:
$$P_{\text{dirty}} = P_{\text{clean}} + AI, \qquad P_{\text{clean}} = P_{\text{dirty}} - AI$$
where $AI \ge 0$ for positive coupon rates when $d_{\text{acc0}} \le d_{\text{settle}} < \min(u_N, p_N)$.

**Settlement boundary & maturity precedence (ordered checks):**
1. If $d_{\text{settle}} < d_{\text{acc0}}$: reject with `INVALID_DATE_ORDER`.
2. **Maturity check (highest boundary precedence):** If $d_{\text{settle}} \ge \min(u_N, p_N)$ (whether $d_{\text{settle}} \ge p_N$ with zero remaining payments, or $d_{\text{settle}} \ge u_N$ past contractual maturity), reject with `MATURED_INSTRUMENT`.
3. **Intermediate coupon payment boundaries ($1 \le i < N$):** Reject **both** forward-shifted boundaries ($u_i \le d_{\text{settle}} < p_i$) and backward-shifted boundaries ($p_i \le d_{\text{settle}} < u_i$, e.g. under `PRECEDING` or `MODIFIED_FOLLOWING`) with `AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY`.

With rules 1–3 enforced, every valid valuation satisfies $p_i > d_{\text{settle}} \iff u_i > d_{\text{settle}}$ for all periods $i$, guaranteeing consistent future cash flows, non-negative clean/dirty reconciliation, and $P_{\text{dirty}} > 0$.

---

## 2. Day-Count Conventions (`P1-T2`)

### 2.1 Half-Open Interval & Preconditions

Every day-count function $\alpha(d_1, d_2, \text{ctx})$ evaluates the **half-open** date interval $[d_1, d_2)$ (start date included, end date excluded):
- Domain: $d_1 \le d_2$. If $d_1 = d_2$, $\alpha = 0$. If $d_1 > d_2$, raise `INVALID_DATE_ORDER`.
- Let $(Y_1, M_1, D_1) = d_1$, $(Y_2, M_2, D_2) = d_2$, and $\Delta_{\text{act}}(d_1, d_2) = (d_2 - d_1).\text{days}$.
- Define `last_day_of_month(Y, M)` and `is_leap(Y)` per the proleptic Gregorian calendar (`Y % 4 == 0 and (Y % 100 != 0 or Y % 400 == 0)`). Define `is_end_of_feb(d)` as `d.month == 2 and d.day == last_day_of_month(d.year, 2)`.

### 2.2 Six Supported Day-Count Algorithms

#### 1. `30_360_US_NASD` (30U/360 US / SIA / NASD)
- **Required context:** `end_of_month: bool` (explicit from contract schedule or yield `time_basis_ctx`; never defaulted silently).
- **Date adjustment rules** (applied sequentially to copies $d'_1 = D_1$, $d'_2 = D_2$):
  1. If `end_of_month` is `True` and `is_end_of_feb(d_1)` and `is_end_of_feb(d_2)`: set $d'_2 \leftarrow 30$.
  2. If `end_of_month` is `True` and `is_end_of_feb(d_1)`: set $d'_1 \leftarrow 30$.
  3. If $d'_2 = 31$ and $d'_1 \in \{30, 31\}$: set $d'_2 \leftarrow 30$.
  4. If $d'_1 = 31$: set $d'_1 \leftarrow 30$.
- **Formula:**
  $$\alpha = \frac{360(Y_2 - Y_1) + 30(M_2 - M_1) + (d'_2 - d'_1)}{360}$$
- *Boundary consequence:* When `end_of_month = True` on a Feb-end period such as `[2024-08-31, 2025-02-28)`, rule 2 does not trigger ($D_1 = 31 \to 30$ via rule 4, $D_2 = 28$ stays $28$), yielding $178/360$, whereas `[2025-02-28, 2025-08-31)` yields $180/360$. When `end_of_month = False`, steps 1–2 do not run and `30_360_US_NASD` reduces to 2006 ISDA §4.16(f) Bond Basis.

#### 2. `30E_360_EURO` (30E/360 Eurobond Basis, 2006 ISDA §4.16(g))
- **Required context:** None beyond $(d_1, d_2)$.
- **Date adjustment rules:**
  1. If $D_1 = 31$: set $d'_1 \leftarrow 30$. Else $d'_1 \leftarrow D_1$.
  2. If $D_2 = 31$: set $d'_2 \leftarrow 30$. Else $d'_2 \leftarrow D_2$.
- **Formula:**
  $$\alpha = \frac{360(Y_2 - Y_1) + 30(M_2 - M_1) + (d'_2 - d'_1)}{360}$$
- **February rule:** None; Feb 28/29 remain 28/29.

#### 3. `ACT_360`
- **Formula:** $\alpha = \dfrac{\Delta_{\text{act}}(d_1, d_2)}{360}$.

#### 4. `ACT_365F` (Actual/365 Fixed)
- **Formula:** $\alpha = \dfrac{\Delta_{\text{act}}(d_1, d_2)}{365}$ (including leap years).

#### 5. `ACT_ACT_ISDA` (2006 ISDA §4.16(b) / 1999 ISDA)
- **Required context:** None beyond $(d_1, d_2)$.
- **Formula:** Partition $[d_1, d_2)$ across calendar years $y \in \{Y_1, \dots, Y_2\}$ where $y_{\text{start}} = \max(d_1, \text{Date}(y, 1, 1))$ and $y_{\text{end}} = \min(d_2, \text{Date}(y + 1, 1, 1))$:
  $$\alpha = \sum_{y = Y_1}^{Y_2} \frac{\Delta_{\text{act}}(y_{\text{start}}, y_{\text{end}})}{L(y)}, \qquad L(y) = \begin{cases} 366 & \text{if } \text{is\_leap}(y) \\ 365 & \text{otherwise} \end{cases}$$

#### 6. `ACT_ACT_ICMA` (ICMA Rule 251 / ISMA-99)
- **Required context:** `frequency` $m \in \{1, 2, 4, 12\}$ and ordered quasi-coupon nominal reference grid $\{r_0, r_1, \dots, r_K\}$ spanning $[d_1, d_2)$ ($r_0 \le d_1 < d_2 \le r_K$). Missing context fails with `MISSING_CONVENTION_CONTEXT`.
- **Zero-coupon boundary:** Disallowed on zero-coupon bonds unless an explicit notional reference frequency and reference schedule are supplied; otherwise rejected with `UNSUPPORTED_CONVENTION_CONTEXT`.
- **Regular anchor & grid direction:** Quasi-coupon reference dates $\{r_k\}$ **must always anchor on a regular contractual coupon boundary** (never on an irregular stub endpoint):
  - For `BACKWARD` schedules (no stub or initial stub): anchor on $d_{\text{mat}}$ (`roll_day`, `end_of_month`) and step backward across initial stubs; step forward past $d_{\text{mat}}$ only if needed to enclose a final date.
  - For `FORWARD` schedules (no stub or final stub): anchor on $d_{\text{acc0}}$ (`roll_day`, `end_of_month`) and step forward across final stubs; step backward before $d_{\text{acc0}}$ only if needed for an initial reference boundary.
- **Formula:** Partition $[d_1, d_2)$ across each overlapping quasi-coupon period $[r_k, r_{k+1})$:
  $$\alpha = \sum_{k=0}^{K-1} \frac{\Delta_{\text{act}}\!\left(\max(d_1, r_k),\; \min(d_2, r_{k+1})\right)}{m \cdot \Delta_{\text{act}}(r_k, r_{k+1})}$$
  - For a regular period $[d_1, d_2) = [r_0, r_1)$, $\alpha = 1/m$ exactly.
  - For a short stub strictly inside $[r_0, r_1)$, $\alpha = \frac{\Delta_{\text{act}}(d_1, d_2)}{m \cdot \Delta_{\text{act}}(r_0, r_1)}$.
  - For a long stub spanning $[r_0, r_1)$ and $[r_1, r_2)$, both coupon accrual and mid-stub accrued interest partition across the stored quasi-coupon split boundary $r_1$.
  - *Implementation complexity note:* Because cumulative valuation invokes `ActualActualICMA.fraction` from $d_{\text{settle}}$ to each future accrual date $u_k$ over `full_reference_grid`, `ACT_ACT_ICMA` valuation scales empirically as $\Theta(P^2)$ across $P$ remaining periods (`0.59 ms` at $P=20$, `762.11 ms` at $P=1200$, `3034.17 ms` at the `2,400`-period cap).

*(See [`CONVENTION_MATRIX.md`](CONVENTION_MATRIX.md) for a side-by-side comparison and the Indian G-Sec example profile.)*

---

## 3. Schedule and Calendar Mathematics (`P1-T3`)

### 3.1 Unadjusted Date Generation & EOM Roll

Let period step in months be $\Delta_m = 12 / m$ ($m \in \{1, 2, 4, 12\}$).
- **EOM Anchor Validation:** If `end_of_month = True`, the regular schedule anchor date **must** be the last day of its month; otherwise reject with `INVALID_EOM_ANCHOR` rather than silently overriding `end_of_month`.
- Define `add_months_roll(anchor, k * \Delta_m, roll_day, eom)`:
  1. Target year/month shifts by $k \cdot \Delta_m$ months from `anchor`.
  2. If `eom = True`, the target day is `last_day_of_month(target_Y, target_M)`.
  3. Otherwise, the target day is `min(roll_day, last_day_of_month(target_Y, target_M))`.

### 3.2 Direction and Single-Stub Construction (`BACKWARD` vs. `FORWARD`)

Release 1 supports **at most one stub per bond** (an initial stub via `BACKWARD`, or a final stub via `FORWARD`). Optional `first_coupon_date` ($d_{c,1}$) and `last_coupon_date` ($d_{c,\text{last}}$), when supplied, must satisfy $d_{\text{acc0}} < d_{c,1} \le d_{c,\text{last}} < d_{\text{mat}}$ (or $d_{c,1} = d_{\text{mat}}$ for a single-period bond).

- **`BACKWARD` generation** (anchors at $d_{\text{mat}}$, supports `NONE`, `SHORT_INITIAL`, `LONG_INITIAL`; rejects `SHORT_FINAL`/`LONG_FINAL` or mismatched `last_coupon_date` with `INVALID_SCHEDULE_STUB`):
  - Step backward from $d_{\text{mat}}$ by $\Delta_m$ months until reaching or overshooting $d_{\text{acc0}}$.
  - `NONE`: Regular grid must land exactly on $d_{\text{acc0}}$; any remainder raises `INVALID_SCHEDULE_STUB`.
  - `SHORT_INITIAL`: If the grid lands exactly on $d_{\text{acc0}}$ (zero remainder), produce a regular schedule (unless an incompatible `first_coupon_date` is supplied); otherwise replace the overshoot date $< d_{\text{acc0}}$ with $d_{\text{acc0}}$ and verify $u_1 = d_{c,1}$ if supplied.
  - `LONG_INITIAL`: Require total tenor $\ge 1$ full regular period (if total tenor $< 1$ regular period, raise `INVALID_SCHEDULE_STUB` because no second period exists to merge). If a non-zero remnant exists, merge $[d_{\text{acc0}}, u_1)$ with $[u_1, u_2)$ into $[d_{\text{acc0}}, u_2)$ and verify $u_2 = d_{c,1}$ if supplied.
- **`FORWARD` generation** (anchors at $d_{\text{acc0}}$, supports `NONE`, `SHORT_FINAL`, `LONG_FINAL`; symmetric rules with `last_coupon_date`).
- **Invariants:** Strictly increasing unadjusted dates $u_0 < u_1 < \dots < u_N$, no duplicates, full coverage of $[d_{\text{acc0}}, d_{\text{mat}}]$.

### 3.3 Business-Day Calendars, Adjustments, and Settlement

- **Calendars:** Each calendar `(calendar_id, calendar_version)` defines `is_business_day(d)`: false on configured weekend days or explicit `holidays`. Weekend-only calendars must declare `is_weekend_only = true`.
- **Business-day conventions (`adjust(d, bdc, cal)`):**
  - `UNADJUSTED`: return $d$.
  - `FOLLOWING`: smallest $d' \ge d$ with `is_business_day(d')`.
  - `PRECEDING`: largest $d' \le d$ with `is_business_day(d')`.
  - `MODIFIED_FOLLOWING`: let $d' = \text{FOLLOWING}(d, \text{cal})$; if $d'.\text{month} \ne d.\text{month}$, return $\text{PRECEDING}(d, \text{cal})$, else $d'$.
- **Per-Period Metadata:** Each period $i \in \{1, \dots, N\}$ retains:
  - Unadjusted accrual boundaries $(u_{i-1}, u_i)$,
  - Ordered tuple of quasi-coupon reference boundaries $(r_{i,0}, r_{i,1}, \dots, r_{i,K_i})$ spanning $[u_{i-1}, u_i)$ (where $K_i = 1$ for regular/short periods and $K_i \ge 2$ for long stubs),
  - Adjusted payment date $p_i = \text{adjust}(u_i, \text{bdc}, \text{cal})$.
- **Settlement date resolution:**
  - Supplying both `settlement_date` and non-null `settlement_lag_business_days` fails with `AMBIGUOUS_SETTLEMENT`.
  - When `settlement_lag_business_days` $k \ge 0$ is supplied, `trade_date` and `settlement_calendar_id` are required. Normalize $d_0 = \text{FOLLOWING}(d_{\text{trade}}, \text{settle\_cal})$ **first** so non-business trade dates roll to the next business day (`T+0` business day), then advance `k` business days (preventing `k=0` and `k=1` collisions on weekend trades).

---

## 4. Cash Flows, Pricing, Yield Solver, and Numerical Policy (`P1-T4`)

### 4.1 Contractual Cash Flows

For each period $i \in \{1, \dots, N\}$ of a fixed-rate bullet bond (per $F = 100$ face):
$$\alpha_i = \text{day\_count}(u_{i-1}, u_i, \text{accrual\_dc\_ctx}_i), \qquad \text{Coupon}_i = F \cdot c \cdot \alpha_i$$
where $\text{accrual\_dc\_ctx}_i$ supplies `(frequency, r_{i,0..K_i})` when `ACT_ACT_ICMA` is selected, and `end_of_month` when `30_360_US_NASD` is selected. Principal redemption $\text{Principal}_N = F$ occurs exclusively on period $N$ ($p_N$). Zero-coupon bonds generate no coupon flows and a single cash flow $\text{Principal}_N = F$ at $p_N$.

### 4.2 Periodic-Compounding Yield Pricing & Domain

- **Required inputs:** `yield_convention.method = "NOMINAL_PERIODIC"`, explicit `compounding_frequency_per_year` $m_y \in \{1, 2, 4, 12\}$, and explicit `yield_convention.time_basis`.
- **Valid yield domain:**
  $$1 + \frac{y}{m_y} > 0 \iff y > -m_y$$
  Negative yields are supported strictly inside $(-m_y, 0)$. Any $y \le -m_y$ fails with `INVALID_COMPOUNDING_DOMAIN`.
- **Discount time $\tau_i$:**
  - For period-independent `time_basis` (`30_360_US_NASD` with explicit `end_of_month`, `30E_360_EURO`, `ACT_360`, `ACT_365F`, `ACT_ACT_ISDA`):
    $$\tau_i = \text{day\_count}(d_{\text{settle}}, p_i, \text{time\_basis\_ctx})$$
  - For `time_basis = "ACT_ACT_ICMA"` (ICMA Rule 251.2 street convention, discounting to unadjusted contractual dates $\{u_i\}$): requires $m_y = m$ and an explicit coupon schedule (otherwise `UNSUPPORTED_CONVENTION_CONTEXT`), and uses the general anchored quasi-coupon sum over $\{r_k\}$:
    $$m_y \cdot \tau_i = m \cdot \alpha_{\text{ICMA}}(d_{\text{settle}}, u_i;\; m, \{r_k\}) = \sum_{k=0}^{K-1} \frac{\Delta_{\text{act}}\!\left(\max(d_{\text{settle}}, r_k),\; \min(u_i, r_{k+1})\right)}{\Delta_{\text{act}}(r_k, r_{k+1})}$$
    *(For regular bonds without stubs, this reduces identically to $n_i + w_i$; for short final stubs and multi-period long stubs, it handles arbitrary stub lengths cleanly.)*
- **Discount factor & Dirty Price:**
  $$\text{DF}_i(y) = \left(1 + \frac{y}{m_y}\right)^{-m_y \tau_i} = \exp\!\left(-m_y \tau_i \ln\!\left(1 + \frac{y}{m_y}\right)\right)$$
  $$P_{\text{dirty}}(y) = \sum_{p_i > d_{\text{settle}}} \text{CF}_i \cdot \text{DF}_i(y)$$

### 4.3 Accrued Interest & Clean Price

For cum-coupon settlement $d_{\text{settle}} < \min(u_N, p_N)$, let period $k$ be the unique period satisfying $u_{k-1} \le d_{\text{settle}} < u_k$:
$$\alpha_{\text{acc}} = \text{day\_count}(u_{k-1}, d_{\text{settle}}, \text{accrual\_dc\_ctx}_k), \qquad AI = F \cdot c \cdot \alpha_{\text{acc}}$$
$$P_{\text{clean}}(y) = P_{\text{dirty}}(y) - AI$$
Notice $\text{accrual\_dc\_ctx}_k$ includes the full ordered quasi-coupon boundaries $(r_{k,0}, \dots, r_{k,K_k})$, ensuring exact mid-stub `ACT_ACT_ICMA` accrued interest across long stubs. For zero-coupon bonds, $c = 0 \implies AI = 0$ and $P_{\text{clean}} = P_{\text{dirty}}$.

### 4.4 Safeguarded Price-to-Yield Solver

Given target price $P^*$ (`DIRTY_PRICE` or `CLEAN_PRICE`):
1. Compute $P^*_{\text{dirty}} = P^*$ if `DIRTY_PRICE`, else $P^* + AI$. Reject $P^*_{\text{dirty}} \le 0$ with `INVALID_PRICE_TARGET` (valid high-yield clean targets where $P^*_{\text{clean}} \le 0$ but $P^*_{\text{dirty}} > 0$ are permitted).
2. **Zero-discount-time degeneracy guard:** Compute $\sum_{p_i > d_{\text{settle}}} \text{CF}_i \cdot \tau_i$. If this weighted time sum equals $0$ (which can occur e.g. under `30_360` when $d_{\text{settle}}$ is day 30 and $p_N$ is day 31 of the same month, giving $\tau_N = 0$), $P_{\text{dirty}}(y)$ is constant in $y$ and inverse solving fails with `DEGENERATE_ZERO_DISCOUNT_TIME`. (Accordingly, strict monotonicity `INV-05` applies wherever $\sum \text{CF}_i \cdot \tau_i > 0$ and all $\text{CF}_i > 0$.)
3. Define residual $f(y) = P_{\text{dirty}}(y) - P^*_{\text{dirty}}$ and analytic derivative:
   $$f'(y) = -\sum_{p_i > d_{\text{settle}}} \text{CF}_i \cdot \tau_i \cdot \left(1 + \frac{y}{m_y}\right)^{-m_y \tau_i - 1} < 0$$
4. **Bracketing:** Start with $[y_{\text{lo}}, y_{\text{hi}}] \subset (-m_y, y_{\max}]$ (initial `y_max = 5.0`), shrinking $y_{\text{lo}}$ geometrically toward $-m_y$ (while $1 + y_{\text{lo}}/m_y > 0$) if $f(y_{\text{lo}}) < 0$, and expanding $y_{\text{hi}}$ geometrically up to `y_cap = 10000.0` if $f(y_{\text{hi}}) > 0$ (supporting distressed short-dated bonds). If no bracket exists within bounds, return `SOLVER_BRACKET_FAILED`.
5. **Initialization & safeguarded iteration (max `100` iterations):**
   - Initialize $y = \frac{1}{2}(y_{\text{lo}} + y_{\text{hi}})$ (or coupon rate $c$ clamped strictly inside $(y_{\text{lo}}, y_{\text{hi}})$ when $c > 0$).
   - At each iteration: if $f'(y) \ne 0$, compute Newton proposal $y_{\text{nt}} = y - f(y)/f'(y)$; accept $y_{\text{new}} = y_{\text{nt}}$ iff $y_{\text{lo}} < y_{\text{nt}} < y_{\text{hi}}$ and $|f(y_{\text{nt}})| \le 0.99 \cdot |f(y)|$; otherwise take bisection midpoint $y_{\text{new}} = \frac{1}{2}(y_{\text{lo}} + y_{\text{hi}})$. Update bracket using sign of $f(y_{\text{new}})$ and set $y \leftarrow y_{\text{new}}$.
6. **Stopping tolerances:** Stop as `CONVERGED` when $|f(y_{\text{new}})| \le \varepsilon_P$ (default `1e-12` per 100 face) **and** $(|y_{\text{new}} - y_{\text{prev}}| \le \varepsilon_y \text{ or } (y_{\text{hi}} - y_{\text{lo}}) \le \varepsilon_y \text{ or } f(y_{\text{new}}) = 0)$ (default $\varepsilon_y = 10^{-12}$), preventing monotone left-sided Newton bracket stalls. Otherwise return typed `SOLVER_NON_CONVERGENCE`.

### 4.5 Decimal Policy & ARSC Forward-Path Enclosures

- **Working Decimal context:** Default `prec = 50`, `rounding = ROUND_HALF_EVEN`, traps on `InvalidOperation`, `DivisionByZero`, `Overflow`. Intermediate values are never rounded to quote tick.
- **Output quote rounding:** Given tick $t > 0$ and rounding mode $R$:
  $$\text{round\_to\_tick}(x, t, R) = t \cdot \text{quantize}\!\left(\frac{x}{t}, 1, R\right)$$
- **ARSC (Forward Periodic Yield-to-Price Path Only):**
  - Represent intermediate values as intervals $[x_L, x_U]$ ($x_L \le x_U$) with outward rounding (`ROUND_FLOOR` for lower, `ROUND_CEILING` for upper):
    - $[a_L, a_U] + [b_L, b_U] = [\nabla(a_L + b_L),\; \Delta(a_U + b_U)]$
    - $[a_L, a_U] - [b_L, b_U] = [\nabla(a_L - b_U),\; \Delta(a_U - b_L)]$
    - $[a_L, a_U] \times [b_L, b_U] = [\min \nabla(S),\; \max \Delta(S)]$ for $S = \{a_L b_L, a_L b_U, a_U b_L, a_U b_U\}$
    - $[a_L, a_U] / [b_L, b_U]$ allowed iff $0 \notin [b_L, b_U]$: multiply by $[\nabla(1/b_U),\; \Delta(1/b_L)]$.
  - **Mandatory rational re-enclosure per precision $p$:** Inside **each** precision step $p \in [50, 80, 120, 180, 256]$, construct all non-terminating rational inputs directly from exact integer/string numerators and denominators at precision $p$:
    - $\alpha_i(p) = \sum_k [\nabla_p(\text{num}_{i,k}/\text{den}_{i,k}),\; \Delta_p(\text{num}_{i,k}/\text{den}_{i,k})]$,
    - $\text{CF}_i(p) = [F, F] \cdot [c, c] \cdot \alpha_i(p)$ (plus $[F, F]$ at maturity),
    - $\tau_i(p)$ via outward-rounded rational division at precision $p$,
    - $b(p) = [1, 1] + ([y, y] / [m_y, m_y])$ at precision $p$ (if $b_L(p) \le 0$ while exact $1 + y/m_y > 0$, escalate $p$).
  - For monotone transcendental functions under `Decimal` context $C$ (`prec = p`):
    - $\ln([a_L, a_U])$ ($a_L > 0$): `[C.next_minus(C.ln(a_L)), C.next_plus(C.ln(a_U))]`
    - $\exp([a_L, a_U])$: `[max(Decimal("0"), C.next_minus(C.exp(a_L))), C.next_plus(C.exp(a_U))]` (if `Overflow` occurs, return `ROUNDING_UNRESOLVED`).
  - **Tick rounding inside ARSC (no double-rounding):** Evaluate $q_L = \text{quantize}(\nabla_p(x_L / t), 1, R) \cdot t$ and $q_U = \text{quantize}(\Delta_p(x_U / t), 1, R) \cdot t$. Certify `STABLE` iff $q_L = q_U$; otherwise escalate $p$, or return `ROUNDING_UNRESOLVED` at the `256`-digit cap.

---

## 5. Risk and Demand Analytics Mathematics (`P1-T5`)

### 5.1 Duration, Convexity, and DV01/PV01

Under the explicit nominal periodic-compounding yield convention ($P = P_{\text{dirty}}(y) > 0$):
- **Macaulay Duration (in years):**
  $$D_{\text{Mac}} = \frac{1}{P} \sum_{p_i > d_{\text{settle}}} \tau_i \cdot \text{CF}_i \cdot \text{DF}_i(y)$$
- **Modified Duration:**
  $$D_{\text{mod}} = \frac{D_{\text{Mac}}}{1 + y/m_y} = -\frac{1}{P}\frac{dP}{dy}$$
- **Convexity:**
  $$\text{Conv} = \frac{1}{P}\frac{d^2 P}{dy^2} = \frac{1}{P} \sum_{p_i > d_{\text{settle}}} \tau_i \left(\tau_i + \frac{1}{m_y}\right) \text{CF}_i \cdot \left(1 + \frac{y}{m_y}\right)^{-m_y \tau_i - 2}$$
- **DV01 / PV01 (Explicit Bump & Sign Convention):**
  Given symmetric central yield bump $h > 0$ (default $h = 1\text{ bp} = 0.0001$, requiring $y - h > -m_y$), per 100 face normalized strictly per $1\text{ bp}$:
  $$\text{DV01}_{\text{per100}} = \frac{0.0001}{h} \cdot \frac{P_{\text{dirty}}(y - h) - P_{\text{dirty}}(y + h)}{2}$$
  **Sign convention:** $\text{DV01} > 0$ represents the 1 bp price **gain** for a yield decrease ($\approx -\frac{dP}{dy} \cdot 10^{-4}$), invariant up to $O(h^2)$ across custom `bump_size`. Repricing cross-checks verify analytic $D_{\text{mod}}$ and $\text{Conv}$ against central finite differences.

### 5.2 Observed Demand Elasticity (`estimation_mode = OBSERVED_PRICE_QUANTITY`)

- **Two-Point Midpoint Arc Elasticity (`FR-DEM-02`):**
  Given two comparable observations $(P_1, Q_1)$ and $(P_2, Q_2)$ with $P_1, P_2 > 0$ and $Q_1, Q_2 \ge 0$:
  $$\varepsilon_{\text{arc}} = \frac{(Q_2 - Q_1) / \bar{Q}}{(P_2 - P_1) / \bar{P}}, \qquad \bar{Q} = \frac{Q_1 + Q_2}{2},\; \bar{P} = \frac{P_1 + P_2}{2}$$
  Return typed `INSUFFICIENT_DEMAND_DATA` if $P_1 = P_2$ or $\bar{Q} = 0$. Report signed $\varepsilon_{\text{arc}}$ and $|\varepsilon_{\text{arc}}|$ separately.
- **Gated Multi-Point Log-Log OLS (`FR-DEM-03`):**
  Evaluated under explicit working `Decimal` context (`prec = 50`).
  - Eligibility gate: sample size $n \ge 5$, at least $3$ distinct prices, all $P_i > 0$ and $Q_i > 0$ (never inject arbitrary offsets for $Q_i \le 0$), and $S_{xx} = \sum_{i=1}^n (x_i - \bar{x})^2 > 0$ where $x_i = \ln P_i$, $z_i = \ln Q_i$.
  - Estimator & diagnostics:
    $$\hat{\varepsilon} = \frac{S_{xz}}{S_{xx}} = \frac{\sum (x_i - \bar{x})(z_i - \bar{z})}{\sum (x_i - \bar{x})^2}, \qquad \hat{\alpha} = \bar{z} - \hat{\varepsilon}\bar{x}$$
    $$\text{RSS} = \sum_{i=1}^n (z_i - \hat{\alpha} - \hat{\varepsilon}x_i)^2, \qquad \text{TSS} = \sum_{i=1}^n (z_i - \bar{z})^2, \qquad R^2 = 1 - \frac{\text{RSS}}{\text{TSS}}$$
    $$\text{SE}_{\text{resid}} = \sqrt{\frac{\text{RSS}}{n - 2}}, \qquad \text{SE}(\hat{\varepsilon}) = \frac{\text{SE}_{\text{resid}}}{\sqrt{S_{xx}}}$$
    (Report $R^2 = 1$ if $\text{TSS} = 0$ and $\text{RSS} = 0$, or flag degenerate constant $Q$ with `ZERO_QUANTITY_VARIANCE` warning; always emit comparability/endogeneity/proxy caveats.)

### 5.3 Order-Book-Implied Demand & Auctions (`estimation_mode = ORDERBOOK_IMPLIED`)

- **Homogeneous Book Basis & Reservation Price Mapping (`FR-DEM-05`):** Every order $j$ in an order book must share the same declared `price_basis` (`CLEAN_PRICE` or `DIRTY_PRICE`) and uniform `quantity_unit`. Each limit yield $y_j^{\min}$ is converted into $P_j^{\max} = P_{\text{basis}}(y_j^{\min})$ via the **exact same** canonical bond contract, settlement date, and pricing kernel.
- **Stepwise Cumulative Demand Curve (`FR-DEM-06`, `FR-DEM-07`):**
  $$Q(P) = \sum_{j=1}^M q_j \cdot \mathbf{1}\!\left(P \le P_j^{\max}\right)$$
  $Q(P)$ is non-increasing and piecewise constant. Classical point derivatives $\frac{dQ}{dP}$ do **not** exist at jumps and are never reported; report interval arc elasticity across declared distinct thresholds $P_a < P_b$ where $Q(P_a) + Q(P_b) > 0$.
- **Yield-Space Chain-Rule Transformation (`FR-DEM-08`):**
  For smooth yield-space demand models $Q(y) > 0$ inside the valid pricing domain:
  $$\varepsilon_{P_{\text{basis}}} = \frac{d \ln Q / d y}{d \ln P_{\text{basis}} / d y} = \frac{d \ln Q / d y}{-D_{\text{mod}}(y) \cdot \left(P_{\text{dirty}}(y) / P_{\text{basis}}(y)\right)}$$
  Requires $P_{\text{basis}}(y) > 0$ and $D_{\text{mod}}(y) \ne 0$ (reduces to $(d\ln Q/dy)/(-D_{\text{mod}}(y))$ when `price_basis = DIRTY_PRICE`).
- **Configurable Auction Allocation (`FR-DEM-09`):**
  Requires explicit `auction_method` $\in \{\text{MULTIPLE\_PRICE}, \text{UNIFORM\_PRICE}\}$, `lot_size` $> 0$, `tie_breaking` $\in \{\text{PRO\_RATA}, \text{FIFO\_ORDER\_ID}\}$, `non_competitive_allocation` (`NONE` or explicit `cap` + `lot_size` rule), and optional `cut_off_price_floor` (incomplete configs fail with `MISSING_REQUIRED_TERM`):
  1. **Non-competitive carve-out:** If enabled, accept $Q_{\text{nc}} = \min(\sum q_{\text{nc}}, S_{\text{nc\_cap}})$ (pro-rata Hamilton lot allocation if oversubscribed vs $S_{\text{nc\_cap}}$), leaving $S_{\text{comp}} = S - Q_{\text{nc}}$.
  2. **Competitive filtering & sorting:** Filter bids with $P_j^{\max} \ge \text{cut\_off\_price\_floor}$ (if set), sort descending by $P_j^{\max}$ (ascending by `order_id` for ties).
  3. **Under-subscription:** If total eligible competitive quantity $< S_{\text{comp}}$, fill all eligible competitive bids (`is_undersubscribed = True`, $P_{\text{clear}}$ equals lowest accepted competitive bid price, or `null` if zero eligible bids).
  4. **Clearing & Hamilton remainder lot allocation:** Find marginal price $P_{\text{clear}}$ where cumulative competitive demand reaches $S_{\text{comp}}$. Bids strictly above $P_{\text{clear}}$ fill in full; marginal tied bids share remaining supply $S_{\text{rem}}$:
     - Under `FIFO_ORDER_ID`: fill marginal bids in ascending `order_id` order in integer multiples of `lot_size`.
     - Under `PRO_RATA`: assign $a_j^{\text{floor}} = \lfloor (S_{\text{rem}} \cdot q_j / \sum_{\text{tied}} q_k) / \text{lot\_size} \rfloor \cdot \text{lot\_size}$, then distribute remaining whole `lot_size` units one lot at a time by descending fractional remainder (breaking ties by ascending `order_id`).
  5. **Pricing:** Winning competitive bids pay $P_j^{\max}$ (`MULTIPLE_PRICE`) or $P_{\text{clear}}$ (`UNIFORM_PRICE`). Accepted non-competitive bids pay $P_{\text{clear}}$ (`UNIFORM_PRICE`) or the quantity-weighted average accepted competitive price (`MULTIPLE_PRICE`).

---

## 6. Worked Numerical Examples

### Worked Example 1: Regular Semiannual Bullet Bond (`30_360_US_NASD`)
- **Contract:** Fixed-rate bullet, $F = 100$, coupon rate $c = 0.08$, $m = 2$, `30_360_US_NASD` (`end_of_month = false`), maturity $2$ years from settlement ($4$ regular periods remaining on a coupon date: $d_{\text{settle}} = u_0$).
- **At par yield $y = 0.08$ ($m_y = 2$):** $\text{CF} = [4, 4, 4, 104]$, $\tau = [0.5, 1.0, 1.5, 2.0]$, $AI = 0 \implies P_{\text{dirty}} = P_{\text{clean}} = 100.0000$.
- **At lower yield $y = 0.06$ ($1 + y/2 = 1.03$):**
  - $P_{\text{dirty}} = 4(1.03)^{-1} + 4(1.03)^{-2} + 4(1.03)^{-3} + 104(1.03)^{-4} \approx 103.71709840$.
  - $D_{\text{Mac}} = \frac{1}{103.71709840}[0.5(3.88349515) + 1.0(3.77038364) + 1.5(3.66056664) + 2.0(92.40265298)] \approx 1.88984$ years; $D_{\text{mod}} \approx 1.88984 / 1.03 \approx 1.83479$.
  - Central-bump $\text{DV01} \approx +0.019030$ per 100 face.

### Worked Example 2: February Leap-Year Boundary Across All 6 Day Counts
Evaluate $[2024\text{-}02\text{-}29,\; 2024\text{-}03\text{-}31)$ (31 actual days in leap year 2024; semiannual $m=2$, regular nominal period $[2024\text{-}02\text{-}29, 2024\text{-}08\text{-}31)$ has $184$ days with `end_of_month = true`):
- `30_360_US_NASD` (`end_of_month=True`): $D_1=29 \to 30$, $D_2=31 \to 30 \implies 30/360 = 0.083333\dots$
- `30_360_US_NASD` (`end_of_month=False`): $D_1=29$, $D_2=31 \implies 32/360 = 0.088888\dots$
- `30E_360_EURO`: $D_1=29$, $D_2=31 \to 30 \implies 31/360 = 0.086111\dots$
- `ACT_360`: $31/360 = 0.086111\dots$
- `ACT_365F`: $31/365 \approx 0.0849315$
- `ACT_ACT_ISDA`: entire interval lies in leap year 2024 $\implies 31/366 \approx 0.0846995$
- `ACT_ACT_ICMA` ($m=2$, ref $[2024\text{-}02\text{-}29, 2024\text{-}08\text{-}31)$ = 184 days): $31 / (2 \times 184) = 31/368 \approx 0.0842391$

### Worked Example 3: Negative Yield Valid vs. Invalid Domain
- 1-year zero-coupon bond, $F = 100$, $m_y = 2$, `ACT_365F`, $\tau = 1.0$:
  - **Valid negative yield** $y = -0.015$ ($1 + (-0.015)/2 = 0.9925 > 0$): $P_{\text{dirty}} = 100 \times (0.9925)^{-2} \approx 101.517045$.
  - **Invalid domain boundary** $y = -2.00$ ($1 + (-2.00)/2 = 0 \le 0$): rejected immediately with `INVALID_COMPOUNDING_DOMAIN`.

### Worked Example 4: Demand Modes (Observed Arc vs. Order-Book Step Curve & Auction)
- **Observed two-point (`OBSERVED_PRICE_QUANTITY`):** $(P_1, Q_1) = (99.0, 1200)$, $(P_2, Q_2) = (101.0, 1000)$ $\implies \bar{P} = 100$, $\bar{Q} = 1100$, $\varepsilon_{\text{arc}} = \frac{-200/1100}{2/100} = -9.0909\dots$, $|\varepsilon_{\text{arc}}| = 9.0909\dots$
- **Order-book (`ORDERBOOK_IMPLIED`, `data_provenance = SYNTHETIC_EXPERIMENT`, `price_basis = DIRTY_PRICE`, `lot_size = "1"`, `non_competitive_allocation = NONE`):** Using Example 1's 2-year $8\%$ bond, Bid A ($q=500$, $y^{\min}=0.06 \implies P^{\max}_A \approx 103.7171$) and Bid B ($q=700$, $y^{\min}=0.08 \implies P^{\max}_B = 100.0000$):
  - Cumulative demand: $Q(100.0) = 1200$, $Q(102.0) = 500$, $Q(105.0) = 0$.
  - Over $[100.0, 102.0]$: $\varepsilon_{\text{arc}} = \frac{(500-1200)/850}{(102-100)/101} \approx -41.588$. Under `UNIFORM_PRICE` with supply $S=800$, clearing occurs at $P_{\text{clear}} = 100.0000$ (Bid A fills $500$, Bid B fills $300$).

### Worked Example 5: ARSC Tick-Rounding Boundary
- Suppose exact value is $x = 100.00005000000\dots$ with quote tick $t = 0.0001$ and `ROUND_HALF_UP` (midpoint is `100.00005`).
  - If an interval $[x_L, x_U] = [100.00004999, 100.00005001]$ straddles the midpoint, $q_L = 100.0000$ while $q_U = 100.0001$.
  - ARSC re-encloses all rationals and escalates precision (`50 -> 80 -> ... -> 256`). If the true midpoint lies strictly inside $[x_L, x_U]$ at `256` digits, ARSC returns `ROUNDING_UNRESOLVED` rather than guessing `100.0000` vs `100.0001`.
