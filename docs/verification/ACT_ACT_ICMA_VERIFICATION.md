# ACT/ACT ICMA (Rule 251) Edge-Case & Property Verification

> **Status:** Verified (`tests/property/test_act_act_icma_properties.py`, `tests/golden/test_day_count_vectors.py`, `tests/golden/test_bond_pricing_vectors.py`, `tests/differential/test_quantlib_reference_suite.py`)

---

## 1. Property & Structural Invariants Verified

[`tests/property/test_act_act_icma_properties.py`](../../tests/property/test_act_act_icma_properties.py) exercises `ACT_ACT_ICMA` via Hypothesis (`80` structured examples) across:

- All four coupon frequencies (`m` in `{1, 2, 4, 12}`);
- Regular schedules (`NONE`), `SHORT_INITIAL`, `LONG_INITIAL`, `SHORT_FINAL`, and `LONG_FINAL`;
- Both `BACKWARD` and `FORWARD` schedule generation directions;
- Month-end (`end_of_month=True`) and fixed roll-day (`DAY_01`–`DAY_31`) calendars spanning leap years (`2024`, `2028`) and Feb 28/29 roll transitions;
- Mid-period and **mid-stub settlement** inside short stubs and before/after internal quasi-coupon boundaries of long stubs;
- Negative (`-1.0%`), zero (`0.0%`), and high (`+12.0%`) nominal periodic yields.

### Conditional Additivity Boundary (`α(a, b) + α(b, c) = α(a, c)`)

Additivity holds **strictly and solely** when all three evaluations share a **single fixed nominal quasi-coupon grid** `{r_0, ..., r_K}` enclosing `[a, c)`. Both positive additivity on shared multi-period grids and negative rejection (`UNSUPPORTED_CONVENTION_CONTEXT`) on uncovered intervals are permanently verified. Applying single-period `α` across independently generated grids without a shared reference schedule is mathematically invalid and disallowed by `ActualActualICMA`.

---

## 2. End-to-End Consistency & Independent Cross-Checks

Every valid generated Hypothesis case asserts:
1. Full period consistency (`q_full == 1/m` for non-stub periods; `q_acc + q_rem == q_full` across all settlement splits).
2. Exact clean/dirty price and accrued-interest identity (`P_dirty - AI == P_clean`) under `Decimal(prec=50)`.
3. QuantLib `ql.ActualActual(ql.ActualActual.ISMA, ql_sched)` parity (`AI <= 1e-12`, `dirty <= 1e-11`) whenever QuantLib's schedule roll semantics align with the contract's `roll_convention` (with `DAY_31` + `eom=False` `Nov 30 -> Oct 30` QuantLib local-lookback divergence documented cleanly in [`INDEPENDENT_FINANCIAL_VALIDATION.md`](INDEPENDENT_FINANCIAL_VALIDATION.md)).
4. Safeguarded yield solver round-trip (`|y_solved - y_true| <= 1e-12`) and ARSC forward interval containment (`x_dirty in [x_L, x_U]` for all `STABLE` certificates).

---

## 3. Complexity Qualification

As documented in [`MATHEMATICAL_SPECIFICATION.md`](../financial-model/MATHEMATICAL_SPECIFICATION.md#L108), cumulative yield discounting under `ACT_ACT_ICMA` evaluates `ActualActualICMA.fraction(settlement_date, u_k)` over `full_reference_grid` per future period `k`, resulting in empirical $\Theta(P^2)$ runtime scaling (`~3.03 s` at `MAX_SCHEDULE_PERIODS = 2,400`). No correctness defects were found in `ActualActualICMA`.

---

## 4. Reproducibility Command

```bash
uv run --locked --no-editable pytest -v tests/property/test_act_act_icma_properties.py tests/golden/test_day_count_vectors.py
```
