"""Order-book reservation mapping, stepwise demand curve, and yield chain rule."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, DivisionByZero, InvalidOperation, Overflow
from fractions import Fraction

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountRegistry
from indenture.demand.diagnostics.validation import (
    CHAIN_RULE_CAVEATS,
    coerce_orderbook_manifest,
    fraction_to_demand_decimal,
    provenance_banner,
    resolve_quantity_scale_factor,
)
from indenture.demand.models import (
    DemandCurveStep,
    MappedInvestorOrder,
    OrderBookDemandCurveResult,
    OrderBookDemandManifestLike,
    StepCurveArcElasticityResult,
    YieldSpaceChainRuleResult,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.decimals import safe_value_preview
from indenture.domain.enums import (
    DataProvenance,
    DemandEstimationMode,
    OrderLimitType,
    PriceBasis,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    reject_float_value,
)
from indenture.pricing.yield_pricer import price_bond_from_yield
from indenture.risk.metrics import calculate_risk_metrics
from indenture.schedule.models import BondSchedule


def build_orderbook_demand_curve(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    manifest: OrderBookDemandManifestLike,
    *,
    as_of: datetime | None = None,
    target_quantity_unit: str | None = None,
    unit_conversion_factors: Mapping[str, Decimal | str | int] | None = None,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> OrderBookDemandCurveResult:
    """Map order limits via the production pricing kernel into a stepwise demand curve."""
    coerced = coerce_orderbook_manifest(manifest)
    if coerced.instrument_id != contract.instrument_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="instrument_id",
                    message=(
                        f"Order-book manifest instrument '{coerced.instrument_id}' disagrees "
                        f"with contract '{contract.instrument_id}'."
                    ),
                    remediation="Bind order-book manifest strictly to matching bond contract.",
                )
            ]
        )

    if as_of is not None and (as_of.tzinfo is None or as_of.utcoffset() is None):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message="as_of timestamp must be timezone-aware.",
                    remediation="Supply a timezone-aware datetime for order validity filtering.",
                    value_preview=safe_value_preview(as_of),
                )
            ]
        )

    out_unit = target_quantity_unit if target_quantity_unit is not None else coerced.quantity_unit
    ctx = build_decimal_context(policy)

    mapped_list: list[MappedInvestorOrder] = []
    nc_total_exact = Fraction(0, 1)
    level_buckets: dict[Fraction, tuple[Decimal, Fraction]] = defaultdict(
        lambda: (Decimal("0"), Fraction(0, 1))
    )

    for order in coerced.orders:
        if order.instrument_id != contract.instrument_id:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"orders.{order.order_id}.instrument_id",
                        message=(
                            f"Order '{order.order_id}' targets '{order.instrument_id}', "
                            f"expected '{contract.instrument_id}'."
                        ),
                        remediation="Ensure every order matches contract instrument_id.",
                    )
                ]
            )

        scale = resolve_quantity_scale_factor(
            order.quantity_unit,
            out_unit,
            unit_conversion_factors,
        )
        qty_exact = Fraction(order.quantity) * scale
        qty_dec = fraction_to_demand_decimal(qty_exact, ctx, f"orders.{order.order_id}.quantity")
        is_active = True if as_of is None else (order.valid_from <= as_of < order.valid_until)

        if order.is_non_competitive:
            mapped_list.append(
                MappedInvestorOrder(
                    order_id=order.order_id,
                    instrument_id=order.instrument_id,
                    quantity=qty_dec,
                    quantity_unit=out_unit,
                    source_type=order.source_type,
                    valid_from=order.valid_from,
                    valid_until=order.valid_until,
                    is_non_competitive=True,
                    limit_type=None,
                    limit_value=None,
                    reservation_price_per_100=None,
                    price_basis=coerced.price_basis,
                    is_active=is_active,
                )
            )
            if is_active:
                nc_total_exact += qty_exact
            continue

        if order.limit_type is None or order.limit_value is None:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM,
                        field_path=f"orders.{order.order_id}.limit_value",
                        message="Competitive order requires both limit_type and limit_value.",
                        remediation="Supply MINIMUM_YIELD or MAXIMUM_PRICE and finite limit_value.",
                    )
                ]
            )
        if order.limit_type == OrderLimitType.MINIMUM_YIELD:
            val = price_bond_from_yield(
                contract,
                schedule,
                ledger,
                order.limit_value,
                day_count_registry=day_count_registry,
                policy=policy,
            )
            res_price = (
                val.clean_price_per_100
                if coerced.price_basis == PriceBasis.CLEAN_PRICE
                else val.dirty_price_per_100
            )
        else:
            res_price = order.limit_value

        if res_price <= Decimal("0"):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_PRICE_TARGET,
                        field_path=f"orders.{order.order_id}.limit_value",
                        message=(
                            f"Mapped reservation {coerced.price_basis.value} ({res_price}) must "
                            "be strictly positive (> 0) for order-book demand construction."
                        ),
                        remediation="Use DIRTY_PRICE basis or raise order limit price.",
                    )
                ]
            )

        mapped_list.append(
            MappedInvestorOrder(
                order_id=order.order_id,
                instrument_id=order.instrument_id,
                quantity=qty_dec,
                quantity_unit=out_unit,
                source_type=order.source_type,
                valid_from=order.valid_from,
                valid_until=order.valid_until,
                is_non_competitive=False,
                limit_type=order.limit_type,
                limit_value=order.limit_value,
                reservation_price_per_100=res_price,
                price_basis=coerced.price_basis,
                is_active=is_active,
            )
        )
        if is_active:
            p_key = Fraction(res_price)
            _, prev_q = level_buckets[p_key]
            level_buckets[p_key] = (res_price, prev_q + qty_exact)

    steps_desc: list[DemandCurveStep] = []
    running_exact = Fraction(0, 1)
    for p_key in sorted(level_buckets, reverse=True):
        p_dec, marginal_exact = level_buckets[p_key]
        running_exact += marginal_exact
        steps_desc.append(
            DemandCurveStep(
                price_threshold_per_100=p_dec,
                cumulative_quantity=fraction_to_demand_decimal(
                    running_exact, ctx, "curve.cumulative_quantity"
                ),
                marginal_quantity_at_threshold=fraction_to_demand_decimal(
                    marginal_exact, ctx, "curve.marginal_quantity"
                ),
            )
        )

    return OrderBookDemandCurveResult(
        instrument_id=coerced.instrument_id,
        estimation_mode=coerced.estimation_mode,
        data_provenance=coerced.data_provenance,
        provenance_label=provenance_banner(coerced.estimation_mode, coerced.data_provenance),
        price_basis=coerced.price_basis,
        quantity_unit=out_unit,
        mapped_orders=tuple(mapped_list),
        non_competitive_total_quantity=fraction_to_demand_decimal(
            nc_total_exact, ctx, "curve.non_competitive_total_quantity"
        ),
        steps=tuple(steps_desc),
        is_step_function=True,
        point_derivative_exists=False,
        decimal_policy=policy,
    )


def query_cumulative_demand(
    curve: OrderBookDemandCurveResult,
    price_per_100: Decimal | str | int,
    *,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> Decimal:
    """Evaluate Q(P) = sum q_i * I(P <= P_i_max) at ``price_per_100``."""
    p_dec = reject_float_value(price_per_100, "price_per_100", policy=policy)
    if p_dec <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="price_per_100",
                    message="Query price must be strictly positive (> 0).",
                    remediation="Supply price_per_100 > 0.",
                )
            ]
        )
    p_exact = Fraction(p_dec)
    total_exact = sum(
        (
            Fraction(step.marginal_quantity_at_threshold)
            for step in curve.steps
            if Fraction(step.price_threshold_per_100) >= p_exact
        ),
        Fraction(0, 1),
    )
    ctx = build_decimal_context(policy)
    return fraction_to_demand_decimal(total_exact, ctx, "curve.query_quantity")


def compute_stepwise_arc_elasticity(
    curve: OrderBookDemandCurveResult,
    price_low: Decimal | str | int,
    price_high: Decimal | str | int,
    *,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> StepCurveArcElasticityResult:
    """Compute midpoint arc elasticity over [price_low, price_high] on a step demand curve."""
    p_lo = reject_float_value(price_low, "price_low", policy=policy)
    p_hi = reject_float_value(price_high, "price_high", policy=policy)
    if p_lo <= Decimal("0") or p_hi <= p_lo:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="price_interval",
                    message="Interval arc elasticity requires 0 < price_low < price_high.",
                    remediation="Provide ordered positive threshold prices.",
                )
            ]
        )

    q_lo = query_cumulative_demand(curve, p_lo, policy=policy)
    q_hi = query_cumulative_demand(curve, p_hi, policy=policy)
    q_lo_exact = Fraction(q_lo)
    q_hi_exact = Fraction(q_hi)

    if q_lo_exact + q_hi_exact == 0:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INSUFFICIENT_DEMAND_DATA,
                    field_path="price_interval",
                    message=(
                        f"Cumulative demand is zero across [{p_lo}, {p_hi}]; "
                        "stepwise arc elasticity is undefined."
                    ),
                    remediation="Select thresholds within active order reservation levels.",
                )
            ]
        )

    p1 = Fraction(p_lo)
    p2 = Fraction(p_hi)
    q_mid = (q_lo_exact + q_hi_exact) / 2
    p_mid = (p1 + p2) / 2
    eps_exact = ((q_hi_exact - q_lo_exact) / q_mid) / ((p2 - p1) / p_mid)
    ctx = build_decimal_context(policy)
    eps_dec = fraction_to_demand_decimal(eps_exact, ctx, "curve.stepwise_elasticity")
    abs_eps_dec = ctx.abs(eps_dec)

    return StepCurveArcElasticityResult(
        instrument_id=curve.instrument_id,
        estimation_mode=curve.estimation_mode,
        data_provenance=curve.data_provenance,
        provenance_label=curve.provenance_label,
        price_basis=curve.price_basis,
        quantity_unit=curve.quantity_unit,
        price_low=p_lo,
        price_high=p_hi,
        quantity_at_low=q_lo,
        quantity_at_high=q_hi,
        signed_elasticity=eps_dec,
        abs_elasticity=abs_eps_dec,
        is_step_function=True,
        point_derivative_exists=False,
        notes=(
            (
                "STEP_FUNCTION_NO_POINT_DERIVATIVE: Classical dQ/dP does not exist at order-book "
                "jumps; interval arc elasticity reported."
            ),
        ),
        decimal_policy=policy,
    )


def transform_yield_elasticity_to_price(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    yield_annual: Decimal | str | int,
    d_ln_q_dy: Decimal | str | int,
    *,
    price_basis: PriceBasis,
    data_provenance: DataProvenance,
    fd_bump: Decimal | str | int | None = None,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> YieldSpaceChainRuleResult:
    """Transform yield semi-elasticity d ln Q / dy into price elasticity via chain rule."""
    y_dec = reject_float_value(yield_annual, "yield_annual", policy=policy)
    dlq_dec = reject_float_value(d_ln_q_dy, "d_ln_q_dy", policy=policy)

    risk = calculate_risk_metrics(
        contract,
        schedule,
        ledger,
        y_dec,
        day_count_registry=day_count_registry,
        policy=policy,
    )
    p_dirty = risk.dirty_price_per_100
    p_basis = risk.clean_price_per_100 if price_basis == PriceBasis.CLEAN_PRICE else p_dirty
    if p_basis <= Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="price_basis",
                    message=(
                        f"{price_basis.value} ({p_basis}) must be strictly positive for "
                        "logarithmic chain-rule transformation."
                    ),
                    remediation="Evaluate in DIRTY_PRICE basis or at yields where clean price > 0.",
                )
            ]
        )
    if risk.modified_duration_years == Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.DEGENERATE_ZERO_DISCOUNT_TIME,
                    field_path="yield_annual",
                    message="Modified duration is zero; d ln P / dy is identically zero.",
                    remediation="Ensure positive weighted discount time.",
                )
            ]
        )

    ctx = build_decimal_context(policy)
    try:
        d_ln_p_dy = ctx.multiply(
            ctx.minus(risk.modified_duration_years),
            ctx.divide(p_dirty, p_basis),
        )
        price_eps = ctx.divide(dlq_dec, d_ln_p_dy)
        abs_price_eps = ctx.abs(price_eps)

        fd_d_ln_p: Decimal | None = None
        fd_eps: Decimal | None = None
        h_dec: Decimal | None = None
        if fd_bump is not None:
            h_dec = reject_float_value(fd_bump, "fd_bump", policy=policy)
            if (
                h_dec <= Decimal("0")
                or ctx.add(y_dec, h_dec) <= y_dec
                or ctx.subtract(y_dec, h_dec) >= y_dec
            ):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="fd_bump",
                            message=(
                                "fd_bump must be > 0 and resolvable relative to yield_annual "
                                "without ULP cancellation."
                            ),
                            remediation="Supply a bump larger than 1 ULP (e.g., '0.0001').",
                        )
                    ]
                )
            val_up = price_bond_from_yield(
                contract,
                schedule,
                ledger,
                ctx.add(y_dec, h_dec),
                day_count_registry=day_count_registry,
                policy=policy,
            )
            val_dn = price_bond_from_yield(
                contract,
                schedule,
                ledger,
                ctx.subtract(y_dec, h_dec),
                day_count_registry=day_count_registry,
                policy=policy,
            )
            p_up = (
                val_up.clean_price_per_100
                if price_basis == PriceBasis.CLEAN_PRICE
                else val_up.dirty_price_per_100
            )
            p_dn = (
                val_dn.clean_price_per_100
                if price_basis == PriceBasis.CLEAN_PRICE
                else val_dn.dirty_price_per_100
            )
            if p_up <= Decimal("0") or p_dn <= Decimal("0"):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_PRICE_TARGET,
                            field_path="fd_bump",
                            message="Bumped basis prices must be strictly positive (> 0).",
                            remediation="Use smaller fd_bump or DIRTY_PRICE basis.",
                        )
                    ]
                )
            two_h = ctx.multiply(Decimal("2"), h_dec)
            fd_d_ln_p = ctx.divide(ctx.subtract(ctx.ln(p_up), ctx.ln(p_dn)), two_h)
            fd_eps = ctx.divide(dlq_dec, fd_d_ln_p)
    except (Overflow, DivisionByZero, InvalidOperation) as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="chain_rule",
                    message="Arithmetic overflow or domain error in chain-rule transformation.",
                    remediation="Verify yield domain and DecimalPolicy bounds.",
                )
            ]
        ) from exc

    return YieldSpaceChainRuleResult(
        instrument_id=contract.instrument_id,
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=data_provenance,
        provenance_label=provenance_banner(DemandEstimationMode.ORDERBOOK_IMPLIED, data_provenance),
        price_basis=price_basis,
        yield_annual=y_dec,
        d_ln_q_dy=dlq_dec,
        dirty_price_per_100=p_dirty,
        basis_price_per_100=p_basis,
        modified_duration_years=risk.modified_duration_years,
        d_ln_p_basis_dy=d_ln_p_dy,
        price_elasticity=price_eps,
        abs_price_elasticity=abs_price_eps,
        fd_d_ln_p_basis_dy=fd_d_ln_p,
        fd_price_elasticity=fd_eps,
        fd_bump_size=h_dec,
        caveats=CHAIN_RULE_CAVEATS,
        decimal_policy=policy,
    )
