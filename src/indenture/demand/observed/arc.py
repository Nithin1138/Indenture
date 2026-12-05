"""Two-point midpoint observed price-quantity arc elasticity estimator (FR-DEM-02)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, Overflow
from fractions import Fraction

from indenture.demand.diagnostics.validation import (
    coerce_observed_manifest,
    provenance_banner,
    resolve_quantity_scale_factor,
    validate_observation_type_comparability,
)
from indenture.demand.models import (
    ObservedDemandManifestLike,
    TwoPointArcElasticityResult,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    fraction_to_policy_decimal,
)


def estimate_two_point_arc_elasticity(
    manifest: ObservedDemandManifestLike,
    *,
    pair_indices: tuple[int, int] | None = None,
    target_quantity_unit: str | None = None,
    unit_conversion_factors: Mapping[str, Decimal | str | int] | None = None,
    allow_mixed_observation_types: bool = False,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> TwoPointArcElasticityResult:
    """Compute midpoint arc price elasticity between two comparable observations."""
    coerced = coerce_observed_manifest(manifest)
    n_obs = len(coerced.observations)

    if pair_indices is None:
        if n_obs != 2:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                        field_path="observations",
                        message=(
                            f"Two-point arc elasticity requires exactly 2 observations unless "
                            f"pair_indices is specified explicitly (got {n_obs})."
                        ),
                        remediation="Supply 2 observations or pass explicit pair_indices=(i, j).",
                    )
                ]
            )
        idx1, idx2 = 0, 1
    else:
        idx1, idx2 = pair_indices
        if idx1 == idx2 or not (0 <= idx1 < n_obs) or not (0 <= idx2 < n_obs):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="pair_indices",
                        message=f"Invalid distinct pair_indices {pair_indices} for n={n_obs}.",
                        remediation="Supply two distinct 0-based observation indices.",
                    )
                ]
            )

    pt1 = coerced.observations[idx1]
    pt2 = coerced.observations[idx2]
    warnings = list(
        validate_observation_type_comparability(
            (pt1.observation_type, pt2.observation_type),
            allow_mixed_observation_types=allow_mixed_observation_types,
        )
    )

    out_unit = target_quantity_unit if target_quantity_unit is not None else coerced.quantity_unit
    scale = resolve_quantity_scale_factor(coerced.quantity_unit, out_unit, unit_conversion_factors)

    p1 = Fraction(pt1.price)
    p2 = Fraction(pt2.price)
    q1 = Fraction(pt1.quantity) * scale
    q2 = Fraction(pt2.quantity) * scale

    if p1 == p2:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                    field_path="observations.price",
                    message=(
                        f"Arc elasticity undefined when prices are identical "
                        f"(P1 = P2 = {pt1.price})."
                    ),
                    remediation="Provide two observations at distinct positive prices.",
                )
            ]
        )
    if q1 + q2 == 0:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                    field_path="observations.quantity",
                    message="Arc elasticity undefined when mean quantity is zero (Q1 = Q2 = 0).",
                    remediation="Ensure at least one positive quantity observation.",
                )
            ]
        )

    p_mid_exact = (p1 + p2) / 2
    q_mid_exact = (q1 + q2) / 2
    pct_dq_exact = (q2 - q1) / q_mid_exact
    pct_dp_exact = (p2 - p1) / p_mid_exact
    eps_exact = pct_dq_exact / pct_dp_exact

    if eps_exact > 0:
        warnings.append(
            "POSITIVE_OBSERVED_ELASTICITY: Higher price paired with higher quantity; "
            "verify comparability or supply-side confounding."
        )

    ctx = build_decimal_context(policy)
    try:
        q1_dec = fraction_to_policy_decimal(q1, ctx)
        q2_dec = fraction_to_policy_decimal(q2, ctx)
        p_mid_dec = fraction_to_policy_decimal(p_mid_exact, ctx)
        q_mid_dec = fraction_to_policy_decimal(q_mid_exact, ctx)
        pct_dq_dec = fraction_to_policy_decimal(pct_dq_exact, ctx)
        pct_dp_dec = fraction_to_policy_decimal(pct_dp_exact, ctx)
        eps_dec = fraction_to_policy_decimal(eps_exact, ctx)
        abs_eps_dec = ctx.abs(eps_dec)
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="policy",
                    message="Arc elasticity ratio overflows DecimalPolicy exponent limits.",
                    remediation="Supply realistic magnitudes or widen DecimalPolicy emax.",
                )
            ]
        ) from exc

    return TwoPointArcElasticityResult(
        instrument_id=coerced.instrument_id,
        estimation_mode=coerced.estimation_mode,
        data_provenance=coerced.data_provenance,
        provenance_label=provenance_banner(coerced.estimation_mode, coerced.data_provenance),
        price_basis=coerced.price_basis,
        quantity_unit=out_unit,
        observation_types=(pt1.observation_type, pt2.observation_type),
        price_1=pt1.price,
        quantity_1=q1_dec,
        price_2=pt2.price,
        quantity_2=q2_dec,
        price_midpoint=p_mid_dec,
        quantity_midpoint=q_mid_dec,
        pct_change_quantity=pct_dq_dec,
        pct_change_price=pct_dp_dec,
        signed_elasticity=eps_dec,
        abs_elasticity=abs_eps_dec,
        warnings=tuple(warnings),
        decimal_policy=policy,
    )
