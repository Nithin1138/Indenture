# Technical Defence & Adversarial Examination Package

> **Scope:** Indenture `v0.1.0` — Live oral/practical defence preparation grounded exclusively in verified implementation paths, functions, and tests.

---

## 1. Architecture Questions (`30` Items)

1. **Q:** What architectural style does Indenture use and why?  
   **A:** A four-layer modular monolith ([`ADR-001`](../architecture/decisions/ADR-001-modular-monolith-and-python-runtime.md)) keeping pure financial logic isolated from CLI (`cli.py`), HTTP (`api/`), and frontend (`web/`) for deterministic offline reproducibility within the 180s SLA.
2. **Q:** How are acyclic package boundaries enforced automatically?  
   **A:** `test_core_packages_respect_acyclic_layering_and_io_isolation` in `tests/regression/test_architecture_layering_regression.py` AST-parses all modules across `domain`, `provenance`, `conventions`, `schedule`, `numerics`, `marketdata`, `cashflows`, `pricing`, `risk`, `demand`, `receipts`, and `replay`.
3. **Q:** Which imports are forbidden in the core financial layers?  
   **A:** `pydantic`, `argparse`, `fastapi`, `httpx`, `requests`, `os`, `pathlib`, `subprocess`, `socket`, `urllib`, `http`, `importlib`, `io`, `sys`, `json`, `csv`, `tempfile`, `shutil`, `random`, `secrets`, plus `float`, `from_float`, `getcontext`, `setcontext`, `localcontext`, `eval`, `exec`, and `open`.
4. **Q:** Why is `QuantLib` absent from `src/indenture/`?  
   **A:** Runtime purity & minimal dependency surface (`Dockerfile` installs `--no-dev`); `test_core_packages_contain_no_float_literals` fails CI if any core package imports `quantlib`.
5. **Q:** Where do Pydantic models sit relative to pure domain dataclasses?  
   **A:** Pydantic v2 `StrictSchemaModel` adapters live strictly in `src/indenture/schema/` and tokenize inputs at boundaries before `compile_term_sheet` constructs immutable `@dataclass(frozen=True, slots=True)` objects in `src/indenture/domain/contract.py`.
6. **Q:** How does Indenture prevent Pydantic from sneaking bare `str`/`float`/`bool` types into input models?  
   **A:** `test_strict_schema_models_forbid_bare_scalar_annotations` introspects every `StrictSchemaModel` subclass recursively and fails if any field lacks strict annotated validators or uses `float`.
7. **Q:** Why use `MappingProxyType` and `tuple` in domain models?  
   **A:** Prevents post-construction mutation across schedule grids, cash-flow ledgers, demand manifests, and true-parameter records (e.g., `SyntheticDemandDataset.__post_init__` in `demand/models.py`).
8. **Q:** Where do inline holidays live cleanly without mutating global registries?  
   **A:** `DEFAULT_CALENDAR_REGISTRY` is `.freeze()`-locked at import (`conventions/calendars/registry.py`); `resolve_contract_calendars` builds per-contract calendar instances on demand when `schedule.holidays` is provided.
9. **Q:** How does replay reconstruct inline holidays cleanly?  
   **A:** Contract serialization includes `schedule.holidays` (`contract.py`), and `replay/verifier.py` resolves inline holidays via `resolve_contract_calendars` instead of assuming registry-only calendars.
10. **Q:** Why are `compiler/` and `schedule/` separate packages?  
    **A:** `compiler/termsheet_compiler.py` validates schemas, date ordering, and provenance into `CanonicalBondContract`; `schedule/compiler.py` applies calendars, roll rules, EOM checks, and stub construction into `BondSchedule`.
11. **Q:** How do Layer-3 modules (`batch/`) avoid pulling in CLI or research dependencies?  
    **A:** `test_batch_layer_isolates_from_research_benchmark_cli_and_network` forbids `cli`, `research`, `benchmark`, `evaluation`, `api`, `os`, `pathlib`, `json`, `random`, `secrets`, and networking modules inside `batch/`.
12. **Q:** How does `DiskBackedItemIdIndex` satisfy `batch/` I/O isolation tests?  
    **A:** `src/indenture/batch/id_index.py` uses stdlib `sqlite3`, `tempfile`, and `weakref` cleanly without forbidden `os`/`pathlib`/`json` imports.
13. **Q:** How is market quality decoupled from pricing?  
    **A:** `marketdata/trust_gate.py` (`evaluate_market_trust_gate`) produces `ValidatedMarketSnapshot`; `pricing/snapshot_valuation.py` requires explicit snapshots or rejects via typed `IndentureError`.
14. **Q:** How is demand Mode A prevented from coercing Mode B data?  
    **A:** `ObservedDemandManifest` validates `estimation_mode == OBSERVED_PRICE_QUANTITY`, and `OrderBookDemandManifest` validates `ORDERBOOK_IMPLIED` in both constructors and `demand/diagnostics/validation.py` coercers.
15. **Q:** How does FastAPI avoid copying domain math?  
    **A:** Routes in `src/indenture/api/routes/` delegate solely to `api/services/`, which call compiled core functions directly (`compile_term_sheet`, `value_bond_from_snapshot`, `estimate_log_log_elasticity`, `run_batch_valuations`).
16. **Q:** Why is the frontend workbench purely thin UI without client financial pricing?  
    **A:** `ADR-005`: JavaScript IEEE-754 doubles corrupt bond arithmetic; `web/` collects string inputs and renders raw decimal strings (`data-raw-decimal`) returned by FastAPI.
17. **Q:** How does frontend HTTP submission preserve raw numeric string precision?  
    **A:** `web/src/lib/api-client.ts` uses `requestRawJson` with raw JSON tokens rather than `Number(...)` parsing, matching backend `StrictJsonGuardMiddleware` in `src/indenture/api/app.py`.
18. **Q:** How are internal AI control files prevented from entering public git/archives?  
    **A:** `.gitignore` ignores `/private/`, `/AGENTS.md`, `/.agents/`, `/docs/reference/`, `/prompts/`, `*.zip`, plus release audit checks before packing `Indenture-public.zip`.
19. **Q:** How are deterministic metadata and non-deterministic execution timestamps kept separate?  
    **A:** `receipts/canonical.py` computes `calculation_hash` strictly over `{algorithm_versions, calculation_payload, engine_version, receipt_schema_version}`, leaving wall timestamps inside `non_deterministic_metadata`.
20. **Q:** Why pin `algorithm_versions` in receipts?  
    **A:** Enables `INV-10` in `replay/verifier.py`: replay refuses silent re-verification (`UNSUPPORTED_REPLAY_VERSION`) if algorithm versions change.
21. **Q:** Why exclude discount-curve pricing from Release 1 rather than adding a partial curve module?  
    **A:** Preserves declared scope (`SCOPE_AND_LIMITATIONS.md`) rather than mixing yield discounting with under-verified bootstrapping/extrapolation under challenge deadlines.
22. **Q:** How does `evaluation.py` power `make run` without network dependencies?  
    **A:** `indenture evaluate` executes 13 deterministic offline showcase checks over bundled repo fixtures (`fixtures/`) inside `<= 3s` in both native and Docker non-root (`uid=999`) runs.
23. **Q:** Why does `make sync` reinstall non-editably (`--no-editable`)?  
    **A:** Mirrors wheel installation in CI/Docker (`uv sync --locked --no-editable`) so entrypoints execute the built wheel package rather than stale working-tree shims.
24. **Q:** Where are day-count conventions registered and looked up?  
    **A:** `conventions/day_count/registry.py` (`DEFAULT_DAY_COUNT_REGISTRY`) maps `DayCountConvention` enums to frozen dataclass implementations in `implementations.py`.
25. **Q:** What happens when `pyproject.toml` dependencies change?  
    **A:** `Security` CI (`uv lock --check`, `pip-audit`, `pnpm audit --audit-level=moderate`) fails if lockfiles drift or known CVEs appear.
26. **Q:** How does `pricing/kernel.py` eliminate code duplication across pricer, solver, and risk?  
    **A:** All three share `prepare_valuation_context` (computing accrued interest + `PreparedFlow` exact `tau_exact`) and `evaluate_price_and_derivatives` (0th, 1st, and 2nd yield derivatives).
27. **Q:** Why separate `cashflows/` from `schedule/`?  
    **A:** Schedules define unadjusted accrual intervals, quasi-coupon grids, and adjusted payment dates; `cashflows/generator.py` binds contractual face, coupon rate, and future-flow filtering against `settlement_date`.
28. **Q:** Where are error taxonomies and HTTP status mappings centralized?  
    **A:** `domain/errors.py` defines `ErrorCode` (`ErrorDetail`, `IndentureError`); `api/errors.py` (`classify_error_category`) maps `INPUT_ERROR` -> `400`, missing fixture -> `404`, domain/trust failures -> `422`, oversized payload -> `413`.
29. **Q:** How does research code ensure dev/held-out split integrity?  
    **A:** `tests/research/test_c2d_and_research_suite.py` verifies `build_development_scenarios` (`seed=20261205`) and held-out scenarios (`seed=20261206`) are structurally disjoint.
30. **Q:** Why separate `api_matrix.py` benchmarks from `runner.py` production CLI runs?  
    **A:** Multi-worker Uvicorn scaling (`k=1..8`, `c=1..64`) performs sustained multi-second socket sweeps (`~13s`), keeping default `make bench` fast while full multi-worker sweeps remain independently runnable.

---

## 2. Financial Mathematics Questions (`30` Items)

1. **Q:** How is dirty price defined mathematically under Indenture's yield model?  
   **A:** $P_{\text{dirty}}(y) = \sum_{p_i > d_{\text{settle}}} \text{CF}_i \cdot (1 + y/m_y)^{-m_y \tau_i}$ evaluated via $\exp(-m_y \tau_i \ln(1 + y/m_y))$ (`pricing/kernel.py`, `MATHEMATICAL_SPECIFICATION.md` §4.2).
2. **Q:** Why keep unadjusted accrual dates distinct from adjusted payment dates (`INV-06`)?  
   **A:** Standard bullet bond coupons accrue between contractual unadjusted dates $(u_{i-1}, u_i)$, even when `FOLLOWING`/`MODIFIED_FOLLOWING`/`PRECEDING` shifts $p_i$ off weekends/holidays (`schedule/compiler.py`).
3. **Q:** What happens when `settlement_date` falls between $u_i$ and $p_i$?  
   **A:** Both forward-shifted ($u_i \le d_{\text{settle}} < p_i$) and backward-shifted ($p_i \le d_{\text{settle}} < u_i$) settlement boundaries reject with `AMBIGUOUS_SETTLEMENT_ON_PAYMENT_BOUNDARY` so future cash-flow inclusion never flips signs.
4. **Q:** How does Indenture handle the maturity boundary $d_{\text{settle}} \ge \min(u_N, p_N)$?  
   **A:** Maturity precedence rejects with `MATURED_INSTRUMENT` cleanly (`schedule/compiler.py`, `pricing/kernel.py`).
5. **Q:** What distinguishes `30_360_US_NASD` (`end_of_month=True`) from `end_of_month=False` and `30E_360_EURO`?  
   **A:** `30_360_US_NASD` with `EOM=True` adjusts Feb-end `d1` (and Feb-end `d2` iff `d1` is Feb-end) to `30`, then clamps `d2=31 -> 30` only when `d1 in {30,31}` and `d1=31 -> 30`; `EOM=False` skips February checks; `30E_360_EURO` maps any `31 -> 30` independently with no February adjustment (`day_count/implementations.py`).
6. **Q:** How does `ACT_ACT_ISDA` handle multi-year and leap-year intervals?  
   **A:** Partitions $[d_1, d_2)$ at Jan 1 boundaries and divides each slice's actual days by `366` (leap year) or `365` (`ActualActualISDA.fraction`).
7. **Q:** Why does `ACT_ACT_ICMA` require `frequency` and `reference_grid`?  
   **A:** Nominal coupon fractions depend on regular quasi-coupon reference periods $[r_k, r_{k+1})$ dividing days by $m \cdot (r_{k+1} - r_k)$ (`ActualActualICMA`).
8. **Q:** How are long stubs split under `ACT_ACT_ICMA`?  
   **A:** Across consecutive anchored nominal periods $[r_0, r_1)$ and $[r_1, r_2)$ inside `nominal_reference_grid`, handling mid-stub accrued interest identically before and after $r_1$.
9. **Q:** Why can `ACT_ACT_ICMA` yield discounting use `UNADJUSTED_ACCRUAL_DATE` (`sigma u_i`) instead of `ADJUSTED_PAYMENT_DATE`?  
   **A:** ICMA Rule 251.2 discounts along nominal unadjusted coupon dates; Indenture enforces this explicitly and rejects pairing `ACT_ACT_ICMA` with `ADJUSTED_PAYMENT_DATE` (`termsheet_compiler.py`, `pricing/kernel.py`).
10. **Q:** Why are zero-coupon bonds disallowed under `ACT_ACT_ICMA` without a reference schedule?  
    **A:** ZCBs lack coupon dates from which to construct nominal ICMA reference periods (`SCOPE_AND_LIMITATIONS.md`).
11. **Q:** What happens to clean price vs. dirty price when yields are very high (e.g., 200%)?  
    **A:** Dirty price remains strictly positive while clean price ($P_{\text{dirty}} - AI$) can legitimately become negative; the solver accepts negative clean price targets so long as $P_{\text{dirty}}^* = P^* + AI > 0$ (`pricing/yield_solver.py`).
12. **Q:** How does the pricing model treat negative yields?  
    **A:** Allowed strictly inside $y > -m_y$ (`1 + y/m_y > 0`); any $y \le -m_y$ raises `INVALID_COMPOUNDING_DOMAIN`.
13. **Q:** Why enforce $P_{\text{dirty}} > 0$ and $\sum \text{CF}_i \tau_i > 0$ before running the yield solver?  
    **A:** Same-month `30/360` settlement day 30 to maturity day 31 gives $\tau = 0$, making $P_{\text{dirty}}(y)$ constant in $y$; `solve_yield_from_price` catches this cleanly via `DEGENERATE_ZERO_DISCOUNT_TIME`.
14. **Q:** How is Macaulay duration computed in Indenture?  
    **A:** $D_{\text{Mac}} = \frac{1}{P_{\text{dirty}}} \sum_{i} \tau_i \cdot \text{CF}_i \cdot \text{DF}_i(y)$ (`risk/metrics.py`).
15. **Q:** How do Modified Duration and Convexity relate to analytic yield derivatives?  
    **A:** $D_{\text{mod}} = -\frac{1}{P}\frac{dP}{dy} = \frac{D_{\text{Mac}}}{1 + y/m_y}$ and $\text{Conv} = \frac{1}{P}\frac{d^2 P}{dy^2} = \frac{1}{P}\sum_i \tau_i(\tau_i + 1/m_y)\text{CF}_i(1 + y/m_y)^{-m_y\tau_i - 2}$.
16. **Q:** Why use symmetric central difference `(P(y-h)-P(y+h))/2 * (0.0001/h)` for `dv01_per_100` instead of one-sided `P(y)-P(y+h)`?  
    **A:** Symmetric differences cancel the $O(h)$ second-derivative convexity bias, converging cleanly as $O(h^2)$ toward $-P'(y)\cdot 10^{-4}$ across custom bump sizes `h`.
17. **Q:** Why does `QuantLib::BondFunctions::basisPointValue` differ from Indenture `dv01_per_100` by $\sim 10^{-5}$?  
    **A:** QuantLib computes a second-order Taylor one-sided shift ($-P'\cdot 10^{-4} + \frac{1}{2}P''\cdot 10^{-8}$), whereas Indenture computes central difference; comparing Indenture's Taylor expression reproduces QuantLib's `basisPointValue` to $\le 10^{-11}$.
18. **Q:** Why does QuantLib `FixedRateBond` yield price differ from Indenture direct-$\tau_i$ pricing on certain non-additive `30/360` cases?  
    **A:** QuantLib chains period discounts incrementally and computes remaining time in Period 1 as `(full_period - accrued)`, which breaks additivity across day `31` transitions (`17/360` vs direct `18/360`).
19. **Q:** What happens when trade settlement lag $k$ is specified on a weekend trade date?  
    **A:** `resolve_settlement_date` normalizes `FOLLOWING(trade_date, settlement_cal)` first (`T+0` business day) before advancing $k$ business days, preventing `k=0` and `k=1` collisions.
20. **Q:** How does Hamilton largest-remainder lot allocation clear marginal auction ties?  
    **A:** `demand/orderbook/auction.py` allocates exact floor integer multiples of `lot_size` proportional to $\text{bid}_j / \sum \text{tied}$, then assigns remaining single lots sequentially by descending fractional remainder (`order_id` ascending tie-break).
21. **Q:** Why does `ORDERBOOK_IMPLIED` map yield limits through the nonlinear pricing kernel rather than using $-D_{\text{mod}} \cdot \Delta y$?  
    **A:** Linear duration ignores convexity under large yield moves (`ABL-04-KERNEL-YIELD-MAPPING` shows `0.4344` reservation price error at large shifts).
22. **Q:** Why does `StepCurveArcElasticityResult` state `point_derivative_exists = False`?  
    **A:** Cumulative demand $Q(P)$ across discrete limit orders is a right-step function whose derivative is $0$ almost everywhere and undefined at bid jumps.
23. **Q:** When is yield-space chain rule $\varepsilon_P = \frac{d\ln Q / dy}{-D_{\text{mod}} \cdot P_{\text{dirty}}/P_{\text{basis}}}$ valid?  
    **A:** Strictly inside the valid compounding domain $1+y/m_y > 0$ for smooth positive yield demand when $P_{\text{basis}} > 0$ and $D_{\text{mod}} \ne 0$ (`CHAIN_RULE_CAVEATS`).
24. **Q:** Why compute clean consideration from dirty consideration minus accrued consideration?  
    **A:** Respects `INV-04` ($P_{\text{clean}} = P_{\text{dirty}} - AI$) consistently per 100 face and contractual notional.
25. **Q:** Why must stubs be checked as at most one stub (`BACKWARD -> initial` or `FORWARD -> final`)?  
    **A:** Dual initial+final stub ambiguity cannot be uniquely anchored without explicit interior periods (`schedule/compiler.py`).
26. **Q:** How is Normalized Integrated Absolute Difference (`NIAD`) defined in C2D research?  
    **A:** Integrates $|Q_{\text{base}}(P) - Q_{\text{pert}}(P)|$ across a shared common price grid normalized by total book curve area (`research/c2d.py`).
27. **Q:** Why did single-period `par yield = coupon` fail in naively written mutant checks inside short stubs?  
    **A:** Inside a short stub, coupon cash flow is $\alpha_{\text{stub}} \cdot c < c/m$ while discount factor matches fractional period only under exact convention conditions.
28. **Q:** When does non-zero `d_tau = 0` allow pricing invariance across yields without breaking forward pricing?  
    **A:** Forward valuation still returns exact `CF_i * 1` (`df = 1`), whereas inverse YTM solving rejects with `DEGENERATE_ZERO_DISCOUNT_TIME` because $f'(y) = 0$.
29. **Q:** What distinguishes `MULTIPLE_PRICE` vs `UNIFORM_PRICE` auction clearing for non-competitive bids?  
    **A:** Uniform allocates accepted non-competitive bids at `clearing_price_per_100`; discriminatory (`MULTIPLE_PRICE`) prices them at `weighted_avg_competitive_price_per_100`.
30. **Q:** Why is OLS on $(P_i, Q_i)$ NOT a structural causal demand curve?  
    **A:** Observed transactions equilibrate supply and demand simultaneously (`LOG_LOG_CAVEATS`); without an instrument shifting supply independently, $\hat{\varepsilon}$ blends demand and supply responses.

---

## 3. Numerical Precision Questions (`20` Items)

1. **Q:** How does Indenture prevent ambient `decimal.localcontext()` mutations in caller code from corrupting calculations?  
   **A:** Every function builds its own explicit `Context` (`build_decimal_context(policy)`) and performs arithmetic strictly via `ctx.add`, `ctx.multiply`, `ctx.divide`, `ctx.ln`, `ctx.exp`, `ctx.sqrt`, never bare infix `+`/`-`/`*`/`/` (except exact integer/Fraction math or explicitly enclosed contexts).
2. **Q:** Why did unary `-term` in the Student-$t$ series initially fail the ambient `Context(prec=5, traps=[Inexact])` test?  
   **A:** Unary `-term` uses thread-local ambient context; switching to `ctx.minus(term)` eliminated the ambient context leak completely.
3. **Q:** Why are floats rejected even inside raw dictionaries before `Decimal` construction?  
   **A:** Converting `0.1` float via `Decimal(str(0.1))` or `Decimal.from_float(0.1)` hides binary representation error (`0.10000000000000000555...`). `json_boundary.py` intercepts JSON tokens (`parse_constant` / `parse_float`) losslessly into strings while `reject_float_value` blocks `isinstance(val, float)` everywhere.
4. **Q:** What happens when `NaN`, `Infinity`, or `-Infinity` appear in JSON payloads?  
   **A:** Blocked cleanly at JSON decoding (`json_boundary.py`) AND `DecimalPolicy` (`traps=[InvalidOperation, DivisionByZero, Overflow]` plus `.is_finite()` checks).
5. **Q:** How does `Fraction` improve day-count precision?  
   **A:** Day counts are exact rationals (`exact_numerator`, `exact_denominator`); intermediate `Fraction` arithmetic accumulates zero rounding drift before terminal `fraction_to_policy_decimal`.
6. **Q:** How does `round_to_tick(x, t, R)` avoid double rounding?  
   **A:** Divides `x / t` under exact full precision (`Decimal.quantize` with explicit tick ratio), rounding once directly onto discrete tick multiples.
7. **Q:** Why does `round_to_tick` reject `> 4300`-digit integer division or extreme scales cleanly?  
   **A:** Traps `InvalidOperation`/`Overflow` and enforces finite bounds rather than hitting CPython `int_max_str_digits` (`tests/adversarial/test_malformed_and_extreme_inputs.py`).
8. **Q:** How does `DecimalInterval` implement outward rounding without hardware IEEE interval modes?  
   **A:** Pair `Decimal` contexts (`prec=p`, `ROUND_FLOOR` for `lo`, `ROUND_CEILING` for `hi`) in `numerics/intervals.py`.
9. **Q:** How does `DecimalInterval` enclose non-algebraic `ln` and `exp` rigorously?  
   **A:** Exploits strict monotonicity: evaluates `ctx_p.ln(lo)` and steps one ULP outward (`next_minus` / `next_plus`), handling `Overflow` by escalating precision or returning `ROUNDING_UNRESOLVED`.
10. **Q:** Why must ARSC re-construct $\alpha_i$, $\text{CF}_i$, $\tau_i$, and $1+y/m_y$ from exact rationals inside EVERY ladder step $p \in \{50, 80, 120, 180, 256\}$?  
    **A:** Re-using pre-rounded `prec=50` decimals at `prec=180` would fail to narrow rounding uncertainty (`MATHEMATICAL_SPECIFICATION.md` §4.5).
11. **Q:** How does ARSC detect tick-midpoint ties without false positives?  
    **A:** Computes quantized ticks $q_L$ on $\nabla_p(x_L / t)$ and $q_U$ on $\Delta_p(x_U / t)$; only certifies `STABLE` when $q_L = q_U$, escalating up to `prec=256` on `+10^-60` midpoint perturbations and returning `ROUNDING_UNRESOLVED` on exact ties.
12. **Q:** What is NOT covered by ARSC?  
    **A:** The iterative price-to-yield solver (`solve_yield_from_price`), contractual correctness, market-data accuracy, and empirical demand estimation.
13. **Q:** Why does the yield solver normalize stopping tolerances simultaneously on residual $|f(y)| \le \varepsilon_P$ AND bracket width/step $\Delta y \le \varepsilon_y$?  
    **A:** Pure Newton near flat/high-duration curvature can stall one-sided; pairing bisection safeguards guarantees guaranteed $O(\log_2(1/\varepsilon_y))$ worst-case termination (`yield_solver.py`).
14. **Q:** How does Newton safeguarding enforce monotonicity?  
    **A:** Accepts Newton proposal $y_{\text{nt}}$ only when $y_{\text{lo}} < y_{\text{nt}} < y_{\text{hi}}$ AND $|f(y_{\text{nt}})| \le 0.99|f(y)|$; otherwise bisects cleanly.
15. **Q:** How are $t_{0.975, df}$ quantiles computed without importing SciPy?  
    **A:** Exact finite closed-form trigonometric/algebraic series for integer-`df` Student-$t$ CDF inverted in `Decimal(prec=50)` (`regression.py`), matching standard $t$ tables to $\le 10^{-10}$.
16. **Q:** How is HC3 protected when high leverage approaches $h_i \to 1$?  
    **A:** Checks `1 - h_i <= 1e-24`; if triggered, suppresses HC3 with `HIGH_LEVERAGE_HC3_SINGULAR` instead of raising `DivisionByZero`.
17. **Q:** Why does pairs bootstrap filter out `S_xx* <= 1e-24` resamples?  
    **A:** Resampling with replacement can pick a single distinct price repeated $n$ times ($S_{xx}^*=0$); discarding degenerate draws and requiring `>= 200` valid draws keeps percentiles well-defined.
18. **Q:** Why use an explicit `_DeterministicSplitMix64` integer PRNG for synthetic demand and bootstrap draws?  
    **A:** Avoids Python `random` floats and platform state mutation (`Bitwise int64` only, AST-clean across runs and architectures).
19. **Q:** What precision/scale preserves `ZCB-19` (`28.6Y` at `19.5%` yield -> `0.395`) during YTM round-trip?  
    **A:** `Decimal(prec=50)` gives `2.65e-24` yield accuracy despite 30-year compounding (`1.01625^-343`).
20. **Q:** How do `canonical_output_decimal_str` vs `canonical_decimal_str` differ?  
    **A:** Clean canonical Decimal formatting strips insignificant trailing fractional zeroes / normalizes zero (`-0 -> 0`) without scientific-notation drift across JSON wire boundaries (`domain/decimals.py`).

---

## 4. Concurrency & Backend Questions (`20` Items)

1. **Q:** Why use `multiprocessing` `"spawn"` context instead of `"fork"` in batch execution?  
   **A:** Avoids inheriting open locks/FD state or macOS CoreFoundation fork-unsafety while explicitly initializing deterministic state per worker (`batch/orchestrator.py`).
2. **Q:** How was the `MappingProxyType` pickling bug fixed?  
   **A:** Inputs serialize across process pools via pure tuple/primitive `_SerializedWorkItem` wrappers (`batch/orchestrator.py`).
3. **Q:** How does `INV-11` prove sequential-vs-pool parity?  
   **A:** `test_parallel_equals_sequential` compares ordered outputs item-for-item (including canonical digests and isolated item errors) between `SEQUENTIAL` and `PROCESS_POOL`.
4. **Q:** Why is `DEFAULT_PARALLEL_THRESHOLD = 250`?  
   **A:** Spawn pool startup is measured at `161.00 ms` (`BENCHMARK_RESULTS.md`); below ~250 items sequential outperforms IPC overhead (`100 items -> 0.70x`), crossing break-even cleanly at `N=250` (`1.26x`).
5. **Q:** How does `DiskBackedItemIdIndex` guarantee bounded RAM across arbitrarily large NDJSON streams?  
   **A:** Keeps only `_pending` ($\le \text{chunk\_size}$) IDs in heap RAM and flushes into an unlogged SQLite `WITHOUT ROWID` table capped at `PRAGMA cache_size = -1024` (~1 MiB); measured kernel peak RSS stays `56.61–59.16 MiB` (`57,968–60,576 KiB`) from `N=2,000` (`4.97 MiB`) all the way to `MAX_BATCH_ITEMS = 100,000` (`248.62 MiB`), vs. `199.42 MiB` on just `10,000` collected JSON records.
6. **Q:** What happens if the process crashes midway during CLI file write (`--out`)?  
   **A:** `_open_safe_output_writer` uses `os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW` on a PID-scoped temp file, unlinking on exception and atomically invoking `os.replace` only on complete success.
7. **Q:** What happens if `--out` or `--manifest` points to a symlink?  
   **A:** Refused upfront (`is_symlink()` + kernel `O_NOFOLLOW`), blocking symlink overwrite attacks (`test_batch_parity.py`).
8. **Q:** How does streaming NDJSON prevent partial stdout confusion on cross-chunk duplicates?  
   **A:** Exits `1` emitting `record_type="batch_error"` and never emits `batch_summary` (`cli.py`, verified in `test_ndjson_and_schedule_guards.py`).
9. **Q:** Why cap FastAPI synchronous HTTP batches at `MAX_HTTP_BATCH_ITEMS = 1000` and bodies at `MAX_HTTP_REQUEST_BYTES`?  
   **A:** Prevents HTTP event-loop starvation and memory exhaustion; large manifests route to bounded CLI NDJSON streaming.
10. **Q:** How does `StrictJsonGuardMiddleware` prevent body allocation DoS before JSON parsing?  
    **A:** Rejects oversized `Content-Length` headers (`HTTP 413`) and tracks streaming chunk byte sums before accumulating request payloads (`api/app.py`).
11. **Q:** Why register `CORSMiddleware` outermost around `StrictJsonGuardMiddleware`?  
    **A:** Guarantees browser clients receive valid CORS headers even on `400`/`413` middleware rejections (`api/app.py` lines 221-230).
12. **Q:** Why add `x-content-type-options: nosniff` and `cache-control: no-store` on `/api/` responses?  
    **A:** Mitigates MIME sniffing and stale intermediary caching of sensitive valuation/trust-gate outputs.
13. **Q:** Why did single-worker Uvicorn plateau at ~`459 req/s` under `conc=32` while 4-worker hit `1,515 req/s`?  
    **A:** Sync FastAPI endpoints run CPU-bound Decimal pricing under one Python process/GIL per worker; 4 OS worker processes scale cleanly (`82.4%–87.8%` efficiency).
14. **Q:** Why did 8-worker Uvicorn efficiency fall to `53.6%–61.8%` on the test machine?  
    **A:** Shared 10-core Apple Silicon CPU contention between 8 server workers, efficiency cores, and 64 Python client load threads, plus `~520 MiB` forked RSS.
15. **Q:** How did sustained `1,600`-request load confirm zero worker memory leaks?  
    **A:** Total 4-worker RSS moved by just `+80 KiB` (`339,552 -> 339,632 KiB`) with Window 2 P99 (`46.70 ms`) equal/faster than Window 1 (`56.15 ms`).
16. **Q:** How is the frontend protected from out-of-order stale HTTP valuation race conditions?  
    **A:** `validationReqSeqRef` / `valuationReqSeqRef` monotonic counters paired with `AbortController` aborting superseded fetches (`web/src/app/workspace/pricing/page.tsx`).
17. **Q:** Why did `downloadTextFile` trigger a headless Chromium Playwright download flake under Linux CI?  
    **A:** Synchronous `URL.revokeObjectURL(url)` right after `anchor.click()` raced headless blob teardown; deferring revocation via `window.setTimeout(..., 1000)` resolved it cleanly (`web/src/lib/utils.ts`).
18. **Q:** Why exclude `uvicorn` reload mode and debug tracebacks in API error handlers?  
    **A:** Errors return sanitized structured `ApiErrorResponse` payloads with field paths and codes without leaking internal stack frames.
19. **Q:** How does `/api/v1/valuations/batch` handle one invalid item in a 50-item payload?  
    **A:** Returns HTTP `200` with batch-level summary (`failed_count > 0`) isolating errors to the failing `BatchItemResult` rather than dropping valid sibling items (`test_api_endpoints.py`).
20. **Q:** What happens if concurrent identical HTTP valuation requests arrive across 4 workers?  
    **A:** `identical_concurrent_all_equal = True` across `128` requests (`conc=64`): byte-identical JSON prices, risk, ARSC certificates, and `calculation_hash` digests.

---

## 5. Adversarial Scenarios (`20` Items)

1. Binary Python `float` (`0.0725` or `float('nan')`) passed anywhere -> `FLOAT_INPUT_FORBIDDEN` (`json_boundary.py` / `reject_float_value`).
2. JSON duplicate keys `{"coupon_rate": "0.05", "coupon_rate": "0.09"}` -> `INPUT_FILE_ERROR` via strict `object_pairs_hook`.
3. JSON literal `NaN`, `Infinity`, `-Infinity` -> rejected via `parse_constant` in `decode_strict_json_object_bytes`.
4. Deeply nested JSON object (`depth = 2000`, `depth > 64`) -> `RecursionError` cleanly converted to typed `400` / exit `1` `IndentureError`.
5. Non-UTF-8 raw bytes (`b"\xff\xfe..."`) in CLI file or HTTP body -> `INPUT_FILE_ERROR` / HTTP `400`.
6. Arabic-Indic/fullwidth digits inside schema decimal tokens -> rejected by strict ASCII regex validation (`decimals.py`).
7. Underscore numeric strings (`"1_000"`) -> rejected by strict decimal parser (`INV-08`).
8. Boolean passed into integer field (`compounding_frequency_per_year=True`) -> rejected via explicit `isinstance(v, bool)` guard.
9. Empty `--trusted-digest ""` on replay -> refused rather than treating empty digest as trusted match.
10. Symlink input `--manifest` or output `--out` (including dangling symlink) -> blocked by `is_symlink()` + `O_NOFOLLOW`.
11. Unknown field injected (`extra="forbid"`) -> `UNKNOWN_FIELD_FORBIDDEN`.
12. `yield <= -m_y` (`-2.0` for semiannual, `-1.0` for annual) -> `INVALID_COMPOUNDING_DOMAIN`.
13. Zero-discount-time edge (`30/360` Jan 30 -> Jan 31 maturity) -> forward price returns undiscounted sum, solver returns `DEGENERATE_ZERO_DISCOUNT_TIME`.
14. Stale quote older than `reject_max_age_seconds` -> `REJECT` in trust gate, zero pricing, HTTP `422`.
15. Tick-midpoint tie `100.00005` or `+10^-60` boundary -> `10^-60` resolved cleanly at `prec=80`, exact tie flagged `ROUNDING_UNRESOLVED` and blocked from `VERIFIED` replay (`INV-12`).
16. Tampered receipt payload OR tampered `algorithm_versions` header -> `VERIFICATION_FAILED` / `UNSUPPORTED_REPLAY_VERSION` (`INV-10`/`INV-12`).
17. NDJSON duplicate `item_id` spanning line `1` (`chunk 0`) and line `10,000` (`chunk 39`) -> caught in `O(chunk_size)` RAM by `DiskBackedItemIdIndex`, zero `--out` file created, exit `1`.
18. `MAX_SCHEDULE_PERIODS` overflow (`> 2,400` periods, e.g. `5,000Y` synthetic contract) -> $O(1)$ pre-generation rejection (`< 8 KiB` RAM, zero roll iterations).
19. Zero-quantity row in log-log OLS without `exclude_non_positive=True` -> `INSUFFICIENT_DEMAND_DATA` without silent `+1` offset (`regression.py`).
20. High-leverage extreme outlier (`10x` quantity at edge price) -> detected by `max_cooks_distance > 1`, `INFLUENTIAL_OBSERVATION_DETECTED`, ID surfaced in `influential_observation_ids`.

---

## 6. Live Code Modification Exercises (`15` Exercises)

1. **Add `ACT_365L` day count:** Implement `DayCountSpec` class in `conventions/day_count/implementations.py` (leap denominator on Feb 29 inclusion in period end), add enum in `domain/enums.py`, register in `registry.py`, bump `algorithm_versions.day_count` in `receipts/canonical.py`.
2. **Add custom market calendar:** Register frozen entry in `conventions/calendars/registry.py` or pass explicit `schedule.holidays` in term sheet without breaking registry immutability.
3. **Support custom ARSC precision ladder:** Pass custom strictly ascending tuple (e.g., `(60, 120, 300)`) to `certify_forward_price_stability` (`pricing/arsc.py`).
4. **Optimize `ACT_ACT_ICMA` from $\Theta(P^2)$ to $O(P)$:** Inside `pricing/kernel.py`, accumulate incremental period fractions `[max(settle, u_{k-1}), u_k)` along sorted remaining events over shared `full_reference_grid` instead of recomputing from `settlement_date` for every future `u_k` (`alpha_ICMA` is additive on a fixed shared `full_reference_grid`).
5. **Enforce stricter OLS sample floor (`n >= 10`):** Update `_MIN_SAMPLE_SIZE = 10` in `demand/observed/regression.py` and adjust eligibility tests cleanly.
6. **Add HC2 standard error beside HC3:** Use `(1 - h_i)` instead of `(1 - h_i)^2` in `regression.py` loop cleanly sharing `leverages` and `residuals_list`.
7. **Expose `GET /api/v1/benchmark/matrix` or CLI `--matrix` flag:** Add `--matrix` arg in `cli.py` `_handle_benchmark` calling `run_multi_worker_api_benchmark()`.
8. **Support ex-coupon days window:** Extend `CanonicalBondContract` with explicit `ex_coupon_days` & `ex_coupon_calendar_id`, zero out upcoming first coupon when settlement enters window, bump `cashflows` + `pricing` algorithm versions.
9. **Add log-linear discount-curve pricer (`Release 1.1`):** Create isolated `src/indenture/curves/` module consuming `CashFlowLedger`, preserving acyclic layering (`pricing -> curves` excluded; parallel branch alongside `pricing`), separate `algorithm_versions.curve`.
10. **Add Prometheus `/metrics` endpoint:** Track request histograms & error codes without importing internal financial modules into metrics middleware (`api/app.py`).
11. **Export CSV of cash-flow schedule with CSV-formula escaping:** Reuse safe formula-prefix sanitization (`=`, `+`, `-`, `@`) matching `web/src/lib/utils.ts`!
12. **Add HMAC-SHA256 receipt signing (`RECEIPT_SCHEMA_VERSION = "2.0"`):** Sign canonical `calculation_hash` using external key provider in CLI/API adapter (never inside pure domain `receipts/`), keeping `non_deterministic_metadata` excluded.
13. **Support configurable NDJSON temporary directory (`--tmp-dir`):** Pass explicit dir to `DiskBackedItemIdIndex` -> `tempfile.TemporaryDirectory(dir=...)`.
14. **Add yield-target sensitivity solver (`dv01` inverse target):** Wrap `calculate_risk_metrics` inside bounded bisection cleanly in `risk/`.
15. **Add `SAME_DAY` / `NEAREST` business-day adjustment:** Extend `BusinessDayConvention` and `adjust_date` in `conventions/calendars/models.py` with independent property tests.

---

## 7. Practical Demonstrations (`Scenarios A–J`)

- **Scenario A (Day-Count Convention Swap & Downstream Effects):** Switching `30_360_US_NASD` $\leftrightarrow$ `ACT_ACT_ISDA` or `ACT_365F` alters coupon fractions (`CashFlowEvent.accrual_fraction`), accrued interest, dirty/clean prices (up to `76.00 bps` measured in `research/c2d.py`), investor reservation prices (`0.4344`/100 max displacement under nonlinear vs linear mapping), cumulative demand (`NIAD = 0.060224`), and auction clearing price (`0.8336`). Demonstrated via `indenture research run` and `tests/research/test_c2d_and_research_suite.py`.
- **Scenario B (Stale Market Data & Trust Gate):** Submitting an observation older than `reject_max_age_seconds` in `POST /api/v1/valuations/price` triggers `evaluate_market_trust_gate` -> `TrustOutcome.REJECT`, emits zero valuation/receipt, returns HTTP `422` (`api_price_stale_reject`: `5,506.8 req/s` at `w=4, c=32`).
- **Scenario C (Concurrent Identical Requests Determinism):** `128` concurrent identical HTTP requests (`conc=64`, `workers=4`) return `100%` byte-identical canonical JSON responses (`identical_concurrent_all_equal = True`, verified in `api_matrix.py`).
- **Scenario D (Receipt Tampering Blocks `VERIFIED` Replay):** Altering any calculated field or digest in a saved receipt causes `replay/verifier.py` (`verify_and_replay_receipt`) to return `ReplayOutcome.MISMATCH_DETECTED` / `BLOCKED_ROUNDING_UNRESOLVED` (`INV-12`), tested in `tests/replay/test_receipts_and_replay.py` and `test_api_endpoints.py`.
- **Scenario E (Yield Domain Singularity `y <= -m_y`):** Passing `y = "-2.0"` for semiannual compounding (`1 + (-2)/2 = 0`) triggers `INVALID_COMPOUNDING_DOMAIN` immediately in `evaluate_price_and_derivatives`; solving distressed prices safely approaches `-2.0` from above (`yield_solver.py`).
- **Scenario F (Cross-Chunk NDJSON Duplicate IDs):** `indenture batch --input-format ndjson --chunk-size 2 --ndjson-out --out ...` catches duplicates across chunks via `DiskBackedItemIdIndex`, exits `1`, creates zero output file (`_open_safe_output_writer`), and omits `batch_summary` (`tests/integration/test_ndjson_and_schedule_guards.py`).
- **Scenario G (Schedule Limit `> 2,400` Periods):** Valid `2,400`-period monthly bond succeeds; `2,401` periods and `5,000Y` synthetic contracts reject deterministically with `INVALID_SCHEDULE_STUB` in $O(1)$ before loop iteration (`< 8 KiB` RAM, zero `_add_months_roll` calls).
- **Scenario H (Difficult `ACT/ACT ICMA` Irregular Long Stub):** Long initial stub spanning leap `2024-11-01..2025-07-15` settled mid-stub (`2024-12-01` & `2025-03-01`) partitions across `nominal_reference_grid = (2024-07-15, 2025-01-15, 2025-07-15)` and matches QuantLib `ActualActual.ISMA` to `<= 1e-14` (`tests/golden/test_bond_pricing_vectors.py`, `tests/property/test_act_act_icma_properties.py`).
- **Scenario I (High-Concurrency API Bottleneck):** Moving `k=1 -> k=4` scales throughput `467.5 -> 1,528.1 req/s` (`77.3%–82.2%` efficiency); pushing to `k=8` hits `2,051.0 req/s` with efficiency dropping to `42.0%–55.1%` due to shared 10-core host scheduling + `~520 MiB` spawned RSS + per-request canonical serialization (`docs/benchmarks/MULTI_WORKER_API_BENCHMARK.md`).
- **Scenario J (Noisy Demand Data Unreliability):** On `isoelastic_noisy_narrow` (`P = 99.5..100.5`, `noise = 0.04`), log-quantity noise overwhelms tiny $\ln P$ variance, flipping OLS slope to `+0.3733` (`114.93%` relative error vs true `-2.5000`); Student-$t$, HC3-$t$, and bootstrap intervals widen cleanly to flag unreliability (`docs/research/H4_RESEARCH_REASSESSMENT.md`).
