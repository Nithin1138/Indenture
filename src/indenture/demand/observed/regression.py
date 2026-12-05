"""Gated multi-point observed log-log OLS elasticity estimator (FR-DEM-03)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal, DivisionByZero, InvalidOperation, Overflow
from fractions import Fraction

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
from indenture.domain.enums import ObservationType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    extract_arithmetic_flags,
)

_MIN_SAMPLE_SIZE = 5
_MIN_DISTINCT_PRICES = 3


def estimate_log_log_elasticity(
    manifest: ObservedDemandManifestLike,
    *,
    aggregation_mode: SamePriceAggregationMode = SamePriceAggregationMode.NONE,
    exclude_non_positive: bool = False,
    target_quantity_unit: str | None = None,
    unit_conversion_factors: Mapping[str, Decimal | str | int] | None = None,
    allow_mixed_observation_types: bool = False,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> LogLogRegressionResult:
    """Estimate multi-point log-log OLS ln(Q) = a + eps * ln(P) when eligibility gates pass."""
    coerced = coerce_observed_manifest(manifest)
    warnings = list(
        validate_observation_type_comparability(
            tuple(pt.observation_type for pt in coerced.observations),
            allow_mixed_observation_types=allow_mixed_observation_types,
        )
    )
    out_unit = target_quantity_unit if target_quantity_unit is not None else coerced.quantity_unit
    scale = resolve_quantity_scale_factor(coerced.quantity_unit, out_unit, unit_conversion_factors)

    raw_pairs: list[tuple[Fraction, Fraction, ObservationType]] = []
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
        raw_pairs.append((p_exact, q_exact, pt.observation_type))

    if excluded > 0:
        warnings.append(
            f"EXCLUDED_NON_POSITIVE_OBSERVATIONS: Dropped {excluded} point(s) "
            "with Q <= 0 or P <= 0."
        )

    # Apply documented same-price aggregation rule
    ctx = build_decimal_context(policy)
    eligible_pairs: list[tuple[Decimal, Decimal]] = []
    surviving_types = tuple(dict.fromkeys(obs_type for _, _, obs_type in raw_pairs))
    if aggregation_mode == SamePriceAggregationMode.NONE:
        for p_ex, q_ex, _ in raw_pairs:
            eligible_pairs.append(
                (
                    fraction_to_demand_decimal(p_ex, ctx, "observations.price"),
                    fraction_to_demand_decimal(q_ex, ctx, "observations.quantity"),
                )
            )
    else:
        buckets: dict[Fraction, list[Fraction]] = defaultdict(list)
        for p_ex, q_ex, _ in raw_pairs:
            buckets[p_ex].append(q_ex)
        for p_ex in sorted(buckets):
            qs = buckets[p_ex]
            q_agg = sum(qs, Fraction(0, 1))
            if aggregation_mode == SamePriceAggregationMode.MEAN_QUANTITY:
                q_agg = q_agg / Fraction(len(qs), 1)
            eligible_pairs.append(
                (
                    fraction_to_demand_decimal(p_ex, ctx, "observations.price"),
                    fraction_to_demand_decimal(q_agg, ctx, "observations.quantity"),
                )
            )

    n = len(eligible_pairs)
    distinct_prices = len({p for p, _ in eligible_pairs})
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

    try:
        xs = [ctx.ln(p) for p, _ in eligible_pairs]
        zs = [ctx.ln(q) for _, q in eligible_pairs]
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
        for xi, zi in zip(xs, zs, strict=True):
            dx = ctx.subtract(xi, x_bar)
            dz = ctx.subtract(zi, z_bar)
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

        if len(set(zs)) == 1:
            eps_hat = Decimal("0")
            alpha_hat = zs[0]
            residuals_list = [Decimal("0")] * n
            rss = Decimal("0")
            tss = Decimal("0")
            r_sq = Decimal("1")
            df = n - 2
            se_resid = Decimal("0")
            se_eps = Decimal("0")
            ci_lo = Decimal("0")
            ci_hi = Decimal("0")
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

            df = n - 2
            se_resid = ctx.sqrt(ctx.divide(rss, Decimal(df)))
            se_eps = ctx.divide(se_resid, ctx.sqrt(s_xx))
            margin = ctx.multiply(Decimal("1.96"), se_eps)
            ci_lo = ctx.subtract(eps_hat, margin)
            ci_hi = ctx.add(eps_hat, margin)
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
        uncertainty_method="OLS_RESIDUAL_STANDARD_ERROR_NORMAL_APPROX_95",
        residuals=tuple(residuals_list),
        warnings=tuple(warnings),
        caveats=LOG_LOG_CAVEATS,
        decimal_policy=policy,
        arithmetic_flags=extract_arithmetic_flags(ctx),
    )
