"""Deterministic seeded synthetic demand and order-book generators."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, Overflow

from indenture.demand.diagnostics.validation import provenance_banner
from indenture.demand.models import (
    AuctionConfig,
    InvestorOrder,
    ObservedDataPoint,
    ObservedDemandManifest,
    OrderBookDemandManifest,
    SyntheticDemandDataset,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.decimals import canonical_decimal_str
from indenture.domain.enums import (
    DataProvenance,
    DemandEstimationMode,
    ObservationType,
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

SYNTHETIC_GENERATOR_VERSION = "1.0"
_BASE_TS = datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)


_MASK64 = (1 << 64) - 1


class _DeterministicSplitMix64:
    """Self-contained deterministic integer PRNG (zero binary float state)."""

    def __init__(self, seed: int) -> None:
        self._state = seed & _MASK64

    def next_u64(self) -> int:
        self._state = (self._state + 0x9E3779B97F4A7C15) & _MASK64
        z = self._state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
        return z ^ (z >> 31)

    def randint(self, low: int, high: int) -> int:
        span = high - low + 1
        return low + (self.next_u64() % span)


def _signed_zero_mean_noise_decimal(
    rng: _DeterministicSplitMix64,
    max_abs_noise: Decimal,
    ctx: Context,
) -> Decimal:
    """Zero-float integer triangular noise mapped into exact Decimal range."""
    if max_abs_noise == Decimal("0"):
        return Decimal("0")
    u1 = rng.randint(-10000, 10000)
    u2 = rng.randint(-10000, 10000)
    scale = ctx.divide(Decimal(u1 + u2), Decimal(20000))
    return ctx.multiply(scale, max_abs_noise)


def generate_isoelastic_observed_demand(
    *,
    instrument_id: str,
    seed: int,
    true_scale_a: Decimal | str | int,
    true_elasticity: Decimal | str | int,
    prices: Sequence[Decimal | str | int],
    noise_log_amplitude: Decimal | str | int = Decimal("0"),
    price_basis: PriceBasis = PriceBasis.DIRTY_PRICE,
    quantity_unit: str = "FACE_AMOUNT",
    observation_type: ObservationType = ObservationType.SUBMITTED_ORDER,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> SyntheticDemandDataset:
    """Generate seeded isoelastic observed demand Q_i = A * P_i^eps * exp(eta_i)."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="seed",
                    message="seed must be a strict integer.",
                    remediation="Supply a fixed integer seed (e.g., 42).",
                )
            ]
        )
    a_dec = reject_float_value(true_scale_a, "true_scale_a", policy=policy)
    eps_dec = reject_float_value(true_elasticity, "true_elasticity", policy=policy)
    noise_amp = reject_float_value(noise_log_amplitude, "noise_log_amplitude", policy=policy)
    if a_dec <= Decimal("0") or noise_amp < Decimal("0"):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="synthetic.parameters",
                    message="true_scale_a must be > 0 and noise_log_amplitude >= 0.",
                    remediation="Supply positive scale A and non-negative noise amplitude.",
                )
            ]
        )

    p_list = [reject_float_value(p, "prices", policy=policy) for p in prices]
    if not p_list or any(p <= Decimal("0") for p in p_list):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="prices",
                    message="prices must be non-empty with every P_i > 0.",
                    remediation="Provide strictly positive synthetic prices.",
                )
            ]
        )

    rng = _DeterministicSplitMix64(seed)
    ctx = build_decimal_context(policy)
    obs_points: list[ObservedDataPoint] = []
    try:
        ln_a = ctx.ln(a_dec)
        for idx, p_dec in enumerate(p_list):
            eta = (
                _signed_zero_mean_noise_decimal(rng, noise_amp, ctx)
                if noise_amp > Decimal("0")
                else Decimal("0")
            )
            ln_q = ctx.add(ctx.add(ln_a, ctx.multiply(eps_dec, ctx.ln(p_dec))), eta)
            q_dec = ctx.exp(ln_q)
            obs_points.append(
                ObservedDataPoint(
                    observation_id=f"SYN-ISO-{seed}-{idx + 1:03d}",
                    observed_at=_BASE_TS + timedelta(minutes=idx),
                    price=p_dec,
                    quantity=q_dec,
                    observation_type=observation_type,
                    decimal_policy=policy,
                )
            )
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="synthetic.parameters",
                    message="Synthetic isoelastic generation overflowed DecimalPolicy limits.",
                    remediation="Reduce exponent/scale magnitudes or widen DecimalPolicy emax.",
                )
            ]
        ) from exc

    manifest = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id=instrument_id,
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=price_basis,
        quantity_unit=quantity_unit,
        observations=tuple(obs_points),
    )
    return SyntheticDemandDataset(
        generator_name="isoelastic_observed_demand",
        generator_version=SYNTHETIC_GENERATOR_VERSION,
        seed=seed,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        provenance_label=provenance_banner(
            DemandEstimationMode.OBSERVED_PRICE_QUANTITY, DataProvenance.SYNTHETIC_EXPERIMENT
        ),
        true_parameters={
            "noise_log_amplitude": canonical_decimal_str(noise_amp),
            "true_elasticity": canonical_decimal_str(eps_dec),
            "true_scale_a": canonical_decimal_str(a_dec),
        },
        observed_manifest=manifest,
        orderbook_manifest=None,
    )


def generate_yield_exponential_demand(
    *,
    contract: CanonicalBondContract,
    seed: int,
    q0: Decimal | str | int,
    y0: Decimal | str | int,
    beta_yield_sensitivity: Decimal | str | int,
    yield_grid: Sequence[Decimal | str | int],
    prices_per_100: Sequence[Decimal | str | int],
    price_basis: PriceBasis = PriceBasis.DIRTY_PRICE,
    quantity_unit: str = "FACE_AMOUNT",
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> SyntheticDemandDataset:
    """Generate seeded exponential yield-space demand Q(y) = q0 * exp(beta * (y - y0))."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="seed",
                    message="seed must be a strict integer.",
                    remediation="Supply a fixed integer seed (e.g., 42).",
                )
            ]
        )
    q0_dec = reject_float_value(q0, "q0", policy=policy)
    y0_dec = reject_float_value(y0, "y0", policy=policy)
    beta_dec = reject_float_value(beta_yield_sensitivity, "beta_yield_sensitivity", policy=policy)
    if q0_dec <= Decimal("0") or len(yield_grid) != len(prices_per_100) or not yield_grid:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="yield_exponential_generator",
                    message="Require q0 > 0 and matching non-empty yield_grid and prices_per_100.",
                    remediation="Provide positive q0 and equal-length yield/price sequences.",
                )
            ]
        )

    ctx = build_decimal_context(policy)
    obs_points: list[ObservedDataPoint] = []
    try:
        for idx, (y_raw, p_raw) in enumerate(zip(yield_grid, prices_per_100, strict=True)):
            y_dec = reject_float_value(y_raw, "yield_grid", policy=policy)
            p_dec = reject_float_value(p_raw, "prices_per_100", policy=policy)
            q_val = ctx.multiply(
                q0_dec,
                ctx.exp(ctx.multiply(beta_dec, ctx.subtract(y_dec, y0_dec))),
            )
            obs_points.append(
                ObservedDataPoint(
                    observation_id=f"SYN-YEXP-{seed}-{idx + 1:03d}",
                    observed_at=_BASE_TS + timedelta(minutes=idx),
                    price=p_dec,
                    quantity=q_val,
                    observation_type=ObservationType.INDICATION,
                    decimal_policy=policy,
                )
            )
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="synthetic.parameters",
                    message=(
                        "Synthetic yield-exponential generation overflowed DecimalPolicy limits."
                    ),
                    remediation="Adjust beta_yield_sensitivity or yield spread bounds.",
                )
            ]
        ) from exc

    manifest = ObservedDemandManifest(
        schema_version="1.0",
        instrument_id=contract.instrument_id,
        estimation_mode=DemandEstimationMode.OBSERVED_PRICE_QUANTITY,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=price_basis,
        quantity_unit=quantity_unit,
        observations=tuple(obs_points),
    )
    return SyntheticDemandDataset(
        generator_name="yield_exponential_demand",
        generator_version=SYNTHETIC_GENERATOR_VERSION,
        seed=seed,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        provenance_label=provenance_banner(
            DemandEstimationMode.OBSERVED_PRICE_QUANTITY, DataProvenance.SYNTHETIC_EXPERIMENT
        ),
        true_parameters={
            "beta_d_ln_q_dy": canonical_decimal_str(beta_dec),
            "q0": canonical_decimal_str(q0_dec),
            "y0": canonical_decimal_str(y0_dec),
        },
        observed_manifest=manifest,
        orderbook_manifest=None,
    )


def generate_heterogeneous_order_book(
    *,
    contract: CanonicalBondContract,
    seed: int,
    num_competitive_orders: int,
    base_yield: Decimal | str | int,
    spread_bps_max: int = 120,
    lot_size: Decimal | str | int = Decimal("1000"),
    min_lots_per_order: int = 1,
    max_lots_per_order: int = 20,
    num_non_competitive_orders: int = 0,
    price_basis: PriceBasis = PriceBasis.DIRTY_PRICE,
    quantity_unit: str = "FACE_AMOUNT",
    auction: AuctionConfig | None = None,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> SyntheticDemandDataset:
    """Generate deterministic seeded heterogeneous investor yield-limited order book."""
    if (
        isinstance(seed, bool)
        or not isinstance(seed, int)
        or num_competitive_orders <= 0
        or min_lots_per_order <= 0
        or max_lots_per_order < min_lots_per_order
        or spread_bps_max < 0
        or num_non_competitive_orders < 0
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="orderbook_generator",
                    message="Invalid order-book generator parameters.",
                    remediation="Supply positive order counts and valid lot/spread bounds.",
                )
            ]
        )

    y_base = reject_float_value(base_yield, "base_yield", policy=policy)
    lot_dec = reject_float_value(lot_size, "lot_size", policy=policy)
    rng = _DeterministicSplitMix64(seed)
    ctx = build_decimal_context(policy)

    orders: list[InvestorOrder] = []
    valid_from = _BASE_TS
    valid_until = _BASE_TS + timedelta(hours=2)

    for idx in range(num_competitive_orders):
        bps_offset = rng.randint(-spread_bps_max, spread_bps_max)
        y_lim = ctx.add(y_base, ctx.divide(Decimal(bps_offset), Decimal(10000)))
        lots = rng.randint(min_lots_per_order, max_lots_per_order)
        orders.append(
            InvestorOrder(
                order_id=f"ORD-HET-{seed}-{idx + 1:03d}",
                instrument_id=contract.instrument_id,
                quantity=ctx.multiply(Decimal(lots), lot_dec),
                quantity_unit=quantity_unit,
                limit_type=OrderLimitType.MINIMUM_YIELD,
                limit_value=y_lim,
                valid_from=valid_from,
                valid_until=valid_until,
                source_type="SYNTHETIC_HETEROGENEOUS_COHORT",
                is_non_competitive=False,
                decimal_policy=policy,
            )
        )

    for nc_idx in range(num_non_competitive_orders):
        lots = rng.randint(min_lots_per_order, max_lots_per_order)
        orders.append(
            InvestorOrder(
                order_id=f"ORD-HET-NC-{seed}-{nc_idx + 1:03d}",
                instrument_id=contract.instrument_id,
                quantity=ctx.multiply(Decimal(lots), lot_dec),
                quantity_unit=quantity_unit,
                limit_type=None,
                limit_value=None,
                valid_from=valid_from,
                valid_until=valid_until,
                source_type="SYNTHETIC_HETEROGENEOUS_COHORT",
                is_non_competitive=True,
                decimal_policy=policy,
            )
        )

    manifest = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id=contract.instrument_id,
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=price_basis,
        quantity_unit=quantity_unit,
        orders=tuple(orders),
        auction=auction,
    )
    return SyntheticDemandDataset(
        generator_name="heterogeneous_order_book",
        generator_version=SYNTHETIC_GENERATOR_VERSION,
        seed=seed,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        provenance_label=provenance_banner(
            DemandEstimationMode.ORDERBOOK_IMPLIED, DataProvenance.SYNTHETIC_EXPERIMENT
        ),
        true_parameters={
            "base_yield": canonical_decimal_str(y_base),
            "num_competitive_orders": num_competitive_orders,
            "num_non_competitive_orders": num_non_competitive_orders,
            "spread_bps_max": spread_bps_max,
        },
        observed_manifest=None,
        orderbook_manifest=manifest,
    )


def generate_concentrated_stress_order_book(
    *,
    contract: CanonicalBondContract,
    seed: int,
    whale_yield: Decimal | str | int,
    whale_lots: int = 80,
    num_retail_orders: int = 8,
    retail_yield_step_bps: int = 15,
    lot_size: Decimal | str | int = Decimal("1000"),
    price_basis: PriceBasis = PriceBasis.DIRTY_PRICE,
    quantity_unit: str = "FACE_AMOUNT",
    auction: AuctionConfig | None = None,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> SyntheticDemandDataset:
    """Generate concentrated whale plus cliff-step stress order book."""
    if (
        isinstance(seed, bool)
        or not isinstance(seed, int)
        or whale_lots <= 0
        or num_retail_orders <= 0
        or retail_yield_step_bps <= 0
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="stress_orderbook_generator",
                    message="Invalid concentrated stress order-book parameters.",
                    remediation="Supply positive whale_lots, retail count, and yield step.",
                )
            ]
        )

    y_whale = reject_float_value(whale_yield, "whale_yield", policy=policy)
    lot_dec = reject_float_value(lot_size, "lot_size", policy=policy)
    rng = _DeterministicSplitMix64(seed)
    ctx = build_decimal_context(policy)
    valid_from = _BASE_TS
    valid_until = _BASE_TS + timedelta(hours=2)

    orders: list[InvestorOrder] = [
        InvestorOrder(
            order_id=f"ORD-WHALE-{seed}-001",
            instrument_id=contract.instrument_id,
            quantity=ctx.multiply(Decimal(whale_lots), lot_dec),
            quantity_unit=quantity_unit,
            limit_type=OrderLimitType.MINIMUM_YIELD,
            limit_value=y_whale,
            valid_from=valid_from,
            valid_until=valid_until,
            source_type="SYNTHETIC_STRESS_WHALE",
            is_non_competitive=False,
            decimal_policy=policy,
        )
    ]

    for idx in range(num_retail_orders):
        # Progressive higher-yield / lower-price cliff levels away from the whale anchor
        y_retail = ctx.add(
            y_whale,
            ctx.divide(Decimal((idx + 1) * retail_yield_step_bps), Decimal(10000)),
        )
        lots = rng.randint(1, 3)
        orders.append(
            InvestorOrder(
                order_id=f"ORD-STRESS-{seed}-{idx + 2:03d}",
                instrument_id=contract.instrument_id,
                quantity=ctx.multiply(Decimal(lots), lot_dec),
                quantity_unit=quantity_unit,
                limit_type=OrderLimitType.MINIMUM_YIELD,
                limit_value=y_retail,
                valid_from=valid_from,
                valid_until=valid_until,
                source_type="SYNTHETIC_STRESS_RETAIL",
                is_non_competitive=False,
                decimal_policy=policy,
            )
        )

    manifest = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id=contract.instrument_id,
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=price_basis,
        quantity_unit=quantity_unit,
        orders=tuple(orders),
        auction=auction,
    )
    return SyntheticDemandDataset(
        generator_name="concentrated_stress_order_book",
        generator_version=SYNTHETIC_GENERATOR_VERSION,
        seed=seed,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        provenance_label=provenance_banner(
            DemandEstimationMode.ORDERBOOK_IMPLIED, DataProvenance.SYNTHETIC_EXPERIMENT
        ),
        true_parameters={
            "num_retail_orders": num_retail_orders,
            "retail_yield_step_bps": retail_yield_step_bps,
            "whale_lots": whale_lots,
            "whale_yield": canonical_decimal_str(y_whale),
        },
        observed_manifest=None,
        orderbook_manifest=manifest,
    )
