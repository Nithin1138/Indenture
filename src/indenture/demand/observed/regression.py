"""Gated multi-point observed log-log OLS elasticity estimator (FR-DEM-03)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from decimal import Context, Decimal, DivisionByZero, InvalidOperation, Overflow
from fractions import Fraction
from functools import lru_cache

from indenture.demand.diagnostics.validation import (
    LOG_LOG_CAVEATS,
    coerce_observed_manifest,
    fraction_to_demand_decimal,
    provenance_banner,
    resolve_quantity_scale_factor,
    validate_observation_type_comparability,
)
from indenture.demand.models import (
    LogLogRegressionResult,
    ObservedDemandManifestLike,
    SamePriceAggregationMode,
)
from indenture.domain.enums import ObservationType, RoundingMode
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    extract_arithmetic_flags,
)

_MIN_SAMPLE_SIZE = 5
_MIN_DISTINCT_PRICES = 3
_RECOMMENDED_MIN_SAMPLE_SIZE = 15
_DEFAULT_BOOTSTRAP_SEED = 20261205
_MASK64 = (1 << 64) - 1
_PI_STR = "3.141592653589793238462643383279502884197169399375105820974944592307816406286"


def _atan_decimal(x: Decimal, ctx: Context) -> Decimal:
    neg = x < Decimal("0")
    ax = ctx.minus(x) if neg else ctx.plus(x)
    flipped = False
    if ax > Decimal("1"):
        ax = ctx.divide(Decimal("1"), ax)
        flipped = True
    u = ax
    for _ in range(4):
        root = ctx.sqrt(ctx.add(Decimal("1"), ctx.multiply(u, u)))
        u = ctx.divide(u, ctx.add(Decimal("1"), root))
    u2 = ctx.multiply(u, u)
    acc = Decimal("0")
    term = u
    for idx in range(36):
        signed_term = term if idx % 2 == 0 else ctx.minus(term)
        acc = ctx.add(acc, ctx.divide(signed_term, Decimal(2 * idx + 1)))
        term = ctx.multiply(term, u2)
    res = ctx.multiply(Decimal("16"), acc)
    if flipped:
        pi_half = ctx.divide(Decimal(_PI_STR), Decimal("2"))
        res = ctx.subtract(pi_half, res)
    return ctx.minus(res) if neg else res


def _student_t_cdf(t_val: Decimal, df: int, ctx: Context) -> Decimal:
    pi_val = Decimal(_PI_STR)
    t2_plus_df = ctx.add(ctx.multiply(t_val, t_val), Decimal(df))
    denom_root = ctx.sqrt(t2_plus_df)
    sin_th = ctx.divide(t_val, denom_root)
    cos_th2 = ctx.divide(Decimal(df), t2_plus_df)
    theta = _atan_decimal(ctx.divide(t_val, ctx.sqrt(Decimal(df))), ctx)

    if df == 1:
        return ctx.add(Decimal("0.5"), ctx.divide(theta, pi_val))
    if df % 2 == 0:
        term = ctx.divide(sin_th, Decimal("2"))
        acc = term
        for k in range(1, df // 2):
            factor = ctx.divide(Decimal(2 * k - 1), Decimal(2 * k))
            term = ctx.multiply(term, ctx.multiply(cos_th2, factor))
            acc = ctx.add(acc, term)
        return ctx.add(Decimal("0.5"), acc)

    cos_th = ctx.sqrt(cos_th2)
    term = ctx.multiply(sin_th, cos_th)
    acc = term
    for k in range(1, (df - 1) // 2):
        factor = ctx.divide(Decimal(2 * k), Decimal(2 * k + 1))
        term = ctx.multiply(term, ctx.multiply(cos_th2, factor))
        acc = ctx.add(acc, term)
    return ctx.add(Decimal("0.5"), ctx.divide(ctx.add(theta, acc), pi_val))


@lru_cache(maxsize=128)
def _student_t_critical_95(df: int, prec: int, rounding: RoundingMode) -> Decimal:
    """Compute exact two-sided 95% Student-t critical quantile via Decimal bisection."""
    ctx = build_decimal_context(DecimalPolicy(prec=max(prec, 50), rounding_mode=rounding))
    target = Decimal("0.975")
    lo = Decimal("0")
    hi = Decimal("20")
    while _student_t_cdf(hi, df, ctx) < target:
        lo = hi
        hi = ctx.multiply(hi, Decimal("2"))
    for _ in range(max(120, prec * 4)):
        mid = ctx.divide(ctx.add(lo, hi), Decimal("2"))
        if mid in (lo, hi):
            break
        if _student_t_cdf(mid, df, ctx) < target:
            lo = mid
        else:
            hi = mid
    return build_decimal_context(DecimalPolicy(prec=prec, rounding_mode=rounding)).plus(
        ctx.divide(ctx.add(lo, hi), Decimal("2"))
    )


def _pairs_bootstrap_ci(
    xs: list[Decimal],
    zs: list[Decimal],
    *,
    resamples: int,
    ctx: Context,
) -> tuple[Decimal | None, Decimal | None, int]:
    """Run deterministic SplitMix64 pairs bootstrap over (ln P_i, ln Q_i) in pure Decimal."""
    if resamples <= 0:
        return None, None, 0
    n = len(xs)
    n_dec = Decimal(n)
    state = _DEFAULT_BOOTSTRAP_SEED & _MASK64
    boot_slopes: list[Decimal] = []

    for _ in range(resamples):
        sx = Decimal("0")
        sz = Decimal("0")
        sxx_raw = Decimal("0")
        sxz_raw = Decimal("0")
        for _idx in range(n):
            state = (state + 0x9E3779B97F4A7C15) & _MASK64
            z_mix = state
            z_mix = ((z_mix ^ (z_mix >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
            z_mix = ((z_mix ^ (z_mix >> 27)) * 0x94D049BB133111EB) & _MASK64
            z_mix = z_mix ^ (z_mix >> 31)
            pick = z_mix % n
            xi = xs[pick]
            zi = zs[pick]
            sx = ctx.add(sx, xi)
            sz = ctx.add(sz, zi)
            sxx_raw = ctx.add(sxx_raw, ctx.multiply(xi, xi))
            sxz_raw = ctx.add(sxz_raw, ctx.multiply(xi, zi))
        denom = ctx.subtract(sxx_raw, ctx.divide(ctx.multiply(sx, sx), n_dec))
        if denom <= Decimal("1e-24"):
            continue
        numer = ctx.subtract(sxz_raw, ctx.divide(ctx.multiply(sx, sz), n_dec))
        boot_slopes.append(ctx.divide(numer, denom))

    valid_draws = len(boot_slopes)
    if valid_draws < 200:
        return None, None, valid_draws

    boot_slopes.sort()

    def _quantile(pct_num: Decimal) -> Decimal:
        pos = ctx.divide(ctx.multiply(pct_num, Decimal(valid_draws - 1)), Decimal("100"))
        lo_i = int(pos)
        hi_i = min(valid_draws - 1, lo_i + 1)
        frac = ctx.subtract(pos, Decimal(lo_i))
        return ctx.add(
            boot_slopes[lo_i],
            ctx.multiply(ctx.subtract(boot_slopes[hi_i], boot_slopes[lo_i]), frac),
        )

    return _quantile(Decimal("2.5")), _quantile(Decimal("97.5")), valid_draws


def estimate_log_log_elasticity(
    manifest: ObservedDemandManifestLike,
    *,
    aggregation_mode: SamePriceAggregationMode = SamePriceAggregationMode.NONE,
    exclude_non_positive: bool = False,
    target_quantity_unit: str | None = None,
    unit_conversion_factors: Mapping[str, Decimal | str | int] | None = None,
    allow_mixed_observation_types: bool = False,
    bootstrap_resamples: int = 1000,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> LogLogRegressionResult:
    """Estimate multi-point log-log OLS with Student-t, HC3, bootstrap, & influence checks."""
    coerced = coerce_observed_manifest(manifest)
    warnings = list(
        validate_observation_type_comparability(
            tuple(pt.observation_type for pt in coerced.observations),
            allow_mixed_observation_types=allow_mixed_observation_types,
        )
    )
    out_unit = target_quantity_unit if target_quantity_unit is not None else coerced.quantity_unit
    scale = resolve_quantity_scale_factor(coerced.quantity_unit, out_unit, unit_conversion_factors)

    raw_pairs: list[tuple[Fraction, Fraction, ObservationType, str]] = []
    excluded = 0
    for pt in coerced.observations:
        p_exact = Fraction(pt.price)
        q_exact = Fraction(pt.quantity) * scale
        if p_exact <= 0 or q_exact <= 0:
            if not exclude_non_positive:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                            field_path="observations.quantity",
                            message=(
                                "Log-log OLS requires strictly positive price and quantity (> 0); "
                                "zero or negative values are never offset silently."
                            ),
                            remediation=(
                                "Provide positive P and Q or set exclude_non_positive=True."
                            ),
                        )
                    ]
                )
            excluded += 1
            continue
        raw_pairs.append((p_exact, q_exact, pt.observation_type, pt.observation_id))

    if excluded > 0:
        warnings.append(
            f"EXCLUDED_NON_POSITIVE_OBSERVATIONS: Dropped {excluded} point(s) "
            "with Q <= 0 or P <= 0."
        )

    # Apply documented same-price aggregation rule
    ctx = build_decimal_context(policy)
    eligible_pairs: list[tuple[Decimal, Decimal, str]] = []
    surviving_types = tuple(dict.fromkeys(obs_type for _, _, obs_type, _ in raw_pairs))
    if aggregation_mode == SamePriceAggregationMode.NONE:
        for p_ex, q_ex, _, obs_id in raw_pairs:
            eligible_pairs.append(
                (
                    fraction_to_demand_decimal(p_ex, ctx, "observations.price"),
                    fraction_to_demand_decimal(q_ex, ctx, "observations.quantity"),
                    obs_id,
                )
            )
    else:
        buckets: dict[Fraction, list[Fraction]] = defaultdict(list)
        for p_ex, q_ex, _, _ in raw_pairs:
            buckets[p_ex].append(q_ex)
        for idx, p_ex in enumerate(sorted(buckets)):
            qs = buckets[p_ex]
            q_agg = sum(qs, Fraction(0, 1))
            if aggregation_mode == SamePriceAggregationMode.MEAN_QUANTITY:
                q_agg = q_agg / Fraction(len(qs), 1)
            eligible_pairs.append(
                (
                    fraction_to_demand_decimal(p_ex, ctx, "observations.price"),
                    fraction_to_demand_decimal(q_agg, ctx, "observations.quantity"),
                    f"AGG_PRICE_{idx + 1}",
                )
            )

    n = len(eligible_pairs)
    distinct_prices = len({p for p, _, _ in eligible_pairs})
    if n < _MIN_SAMPLE_SIZE or distinct_prices < _MIN_DISTINCT_PRICES:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                    field_path="observations",
                    message=(
                        f"Log-log OLS eligibility gate failed: need sample_size >= "
                        f"{_MIN_SAMPLE_SIZE} and distinct_prices >= {_MIN_DISTINCT_PRICES} "
                        f"(got n={n}, distinct_prices={distinct_prices})."
                    ),
                    remediation="Provide >= 5 positive observations spanning >= 3 distinct prices.",
                )
            ]
        )

    if n < _RECOMMENDED_MIN_SAMPLE_SIZE:
        warnings.append(
            f"SMALL_SAMPLE_OLS_WARNING: Sample size n={n} (< {_RECOMMENDED_MIN_SAMPLE_SIZE}) "
            "yields wide Student-t bounds and limited statistical power."
        )

    try:
        xs = [ctx.ln(p) for p, _, _ in eligible_pairs]
        zs = [ctx.ln(q) for _, q, _ in eligible_pairs]
        obs_ids = [obs_id for _, _, obs_id in eligible_pairs]
        log_price_span = ctx.subtract(max(xs), min(xs))
        if log_price_span < Decimal("0.05"):
            warnings.append(
                f"NARROW_PRICE_DISPERSION_WARNING: Log-price span {log_price_span:.4f} (< 0.05) "
                "yields small S_xx variance and high slope instability / sign-inversion risk."
            )
        n_dec = Decimal(n)
        x_sum = Decimal("0")
        z_sum = Decimal("0")
        for xi, zi in zip(xs, zs, strict=True):
            x_sum = ctx.add(x_sum, xi)
            z_sum = ctx.add(z_sum, zi)
        x_bar = ctx.divide(x_sum, n_dec)
        z_bar = ctx.divide(z_sum, n_dec)

        s_xx = Decimal("0")
        s_xz = Decimal("0")
        tss = Decimal("0")
        dxs: list[Decimal] = []
        for xi, zi in zip(xs, zs, strict=True):
            dx = ctx.subtract(xi, x_bar)
            dz = ctx.subtract(zi, z_bar)
            dxs.append(dx)
            s_xx = ctx.add(s_xx, ctx.multiply(dx, dx))
            s_xz = ctx.add(s_xz, ctx.multiply(dx, dz))
            tss = ctx.add(tss, ctx.multiply(dz, dz))

        if s_xx <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                        field_path="observations.price",
                        message="Log-price variance S_xx is zero after precision rounding.",
                        remediation="Provide sufficiently distinct price levels.",
                    )
                ]
            )

        df = n - 2
        t_crit = _student_t_critical_95(df, policy.prec, policy.rounding_mode)

        inv_n = ctx.divide(Decimal("1"), n_dec)
        leverages = [ctx.add(inv_n, ctx.divide(ctx.multiply(dx, dx), s_xx)) for dx in dxs]
        max_lev = max(leverages) if leverages else Decimal("0")

        cooks_list: list[Decimal] = []
        influential_ids: list[str] = []
        lev_cutoff = ctx.divide(Decimal("4"), n_dec)

        if len(set(zs)) == 1:
            eps_hat = Decimal("0")
            alpha_hat = zs[0]
            residuals_list = [Decimal("0")] * n
            rss = Decimal("0")
            tss = Decimal("0")
            r_sq = Decimal("1")
            se_resid = Decimal("0")
            se_eps = Decimal("0")
            ci_lo = Decimal("0")
            ci_hi = Decimal("0")
            ci_t_lo = Decimal("0")
            ci_t_hi = Decimal("0")
            se_hc3: Decimal | None = Decimal("0")
            ci_hc3_lo: Decimal | None = Decimal("0")
            ci_hc3_hi: Decimal | None = Decimal("0")
            boot_lo: Decimal | None = Decimal("0")
            boot_hi: Decimal | None = Decimal("0")
            boot_valid = bootstrap_resamples if bootstrap_resamples > 0 else 0
            cooks_list = [Decimal("0")] * n
            max_cooks = Decimal("0")
            warnings.append(
                "ZERO_QUANTITY_VARIANCE: All log-quantities are equal; slope is zero with "
                "zero variance."
            )
        else:
            eps_hat = ctx.divide(s_xz, s_xx)
            alpha_hat = ctx.subtract(z_bar, ctx.multiply(eps_hat, x_bar))

            residuals_list = []
            rss = Decimal("0")
            for xi, zi in zip(xs, zs, strict=True):
                fitted = ctx.add(alpha_hat, ctx.multiply(eps_hat, xi))
                resid = ctx.subtract(zi, fitted)
                residuals_list.append(resid)
                rss = ctx.add(rss, ctx.multiply(resid, resid))

            if tss == Decimal("0"):
                r_sq = Decimal("1") if rss == Decimal("0") else Decimal("0")
                warnings.append(
                    "ZERO_QUANTITY_VARIANCE: Total sum of squares TSS(ln Q) equals zero."
                )
            else:
                r_sq = ctx.subtract(Decimal("1"), ctx.divide(rss, tss))

            mse = ctx.divide(rss, Decimal(df))
            se_resid = ctx.sqrt(mse)
            se_eps = ctx.divide(se_resid, ctx.sqrt(s_xx))
            margin_norm = ctx.multiply(Decimal("1.96"), se_eps)
            ci_lo = ctx.subtract(eps_hat, margin_norm)
            ci_hi = ctx.add(eps_hat, margin_norm)

            margin_t = ctx.multiply(t_crit, se_eps)
            ci_t_lo = ctx.subtract(eps_hat, margin_t)
            ci_t_hi = ctx.add(eps_hat, margin_t)

            # HC3 heteroscedasticity-robust standard error and Cook's Distance influence checks
            hc3_sum = Decimal("0")
            hc3_singular = False
            for idx_pt, (dx, resid, hi) in enumerate(
                zip(dxs, residuals_list, leverages, strict=True)
            ):
                one_minus_h = ctx.subtract(Decimal("1"), hi)
                if one_minus_h <= Decimal("1e-24"):
                    hc3_singular = True
                    cooks_list.append(Decimal("0"))
                    influential_ids.append(obs_ids[idx_pt])
                    continue
                scaled_r = ctx.divide(resid, one_minus_h)
                hc3_sum = ctx.add(
                    hc3_sum, ctx.multiply(ctx.multiply(dx, dx), ctx.multiply(scaled_r, scaled_r))
                )
                if mse <= Decimal("1e-40"):
                    cooks_i = Decimal("0")
                else:
                    cooks_i = ctx.multiply(
                        ctx.divide(ctx.multiply(resid, resid), ctx.multiply(Decimal("2"), mse)),
                        ctx.divide(hi, ctx.multiply(one_minus_h, one_minus_h)),
                    )
                cooks_list.append(cooks_i)
                if cooks_i > lev_cutoff or hi > lev_cutoff:
                    influential_ids.append(obs_ids[idx_pt])

            if hc3_singular:
                se_hc3 = None
                ci_hc3_lo = None
                ci_hc3_hi = None
                warnings.append(
                    "HIGH_LEVERAGE_HC3_SINGULAR: At least one point reached leverage h_i ~ 1; "
                    "HC3 robust standard error suppressed."
                )
            else:
                se_hc3 = ctx.divide(ctx.sqrt(hc3_sum), s_xx)
                margin_hc3 = ctx.multiply(t_crit, se_hc3)
                ci_hc3_lo = ctx.subtract(eps_hat, margin_hc3)
                ci_hc3_hi = ctx.add(eps_hat, margin_hc3)

            max_cooks = max(cooks_list) if cooks_list else Decimal("0")
            if max_cooks > Decimal("1"):
                warnings.append(
                    f"INFLUENTIAL_OBSERVATION_DETECTED: Max Cook's D={max_cooks:.4f} > 1.0 "
                    f"(ids={influential_ids})."
                )
            elif max_cooks > lev_cutoff:
                warnings.append(
                    f"MODERATE_INFLUENCE_DIAGNOSTIC: Max Cook's D={max_cooks:.4f} > 4/n "
                    f"(ids={influential_ids})."
                )

            boot_lo, boot_hi, boot_valid = _pairs_bootstrap_ci(
                xs, zs, resamples=bootstrap_resamples, ctx=ctx
            )
            if bootstrap_resamples > 0 and boot_lo is None:
                warnings.append(
                    f"SPARSE_BOOTSTRAP_SUPPORT: Only {boot_valid}/{bootstrap_resamples} valid "
                    "non-collinear bootstrap resamples survived."
                )
            sign_t_crosses = ci_t_lo <= Decimal("0") <= ci_t_hi
            sign_hc3_crosses = (
                ci_hc3_lo is not None
                and ci_hc3_hi is not None
                and ci_hc3_lo <= Decimal("0") <= ci_hc3_hi
            )
            if sign_t_crosses or sign_hc3_crosses:
                warnings.append(
                    "UNIDENTIFIED_ELASTICITY_SIGN_WARNING: 95% Student-t / HC3 interval spans "
                    "zero; slope sign is not statistically distinguishable from zero under noise."
                )
    except (Overflow, DivisionByZero, InvalidOperation) as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="observations",
                    message="Log-log OLS calculation hit arithmetic overflow or domain error.",
                    remediation="Ensure prices and quantities remain within DecimalPolicy bounds.",
                )
            ]
        ) from exc

    return LogLogRegressionResult(
        instrument_id=coerced.instrument_id,
        estimation_mode=coerced.estimation_mode,
        data_provenance=coerced.data_provenance,
        provenance_label=provenance_banner(coerced.estimation_mode, coerced.data_provenance),
        price_basis=coerced.price_basis,
        quantity_unit=out_unit,
        observation_types=surviving_types,
        aggregation_mode=aggregation_mode,
        sample_size=n,
        distinct_price_count=distinct_prices,
        excluded_non_positive_count=excluded,
        estimated_elasticity=eps_hat,
        abs_elasticity=ctx.abs(eps_hat),
        intercept_ln_scale=alpha_hat,
        r_squared=r_sq,
        residual_sum_of_squares=rss,
        total_sum_of_squares=tss,
        residual_standard_error=se_resid,
        elasticity_standard_error=se_eps,
        ci_95_lower_normal=ci_lo,
        ci_95_upper_normal=ci_hi,
        degrees_of_freedom=df,
        uncertainty_method="OLS_STUDENT_T_HC3_AND_PAIRS_BOOTSTRAP_95",
        residuals=tuple(residuals_list),
        warnings=tuple(warnings),
        caveats=LOG_LOG_CAVEATS,
        decimal_policy=policy,
        arithmetic_flags=extract_arithmetic_flags(ctx),
        student_t_critical_95=t_crit,
        ci_95_lower_student_t=ci_t_lo,
        ci_95_upper_student_t=ci_t_hi,
        elasticity_se_hc3=se_hc3,
        ci_95_lower_hc3_student_t=ci_hc3_lo,
        ci_95_upper_hc3_student_t=ci_hc3_hi,
        ci_95_lower_bootstrap=boot_lo,
        ci_95_upper_bootstrap=boot_hi,
        bootstrap_valid_draws=boot_valid,
        leverages=tuple(leverages),
        cooks_distances=tuple(cooks_list),
        max_leverage=max_lev,
        max_cooks_distance=max_cooks,
        influential_observation_ids=tuple(influential_ids),
        log_price_span=log_price_span,
    )
