"""Snapshot-bound valuation orchestration enforcing single-snapshot isolation (INV-09)."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, Overflow
from fractions import Fraction

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountRegistry
from indenture.domain.canonical import sha256_canonical_json
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import (
    ArscStatus,
    InstrumentType,
    MarketDataType,
    MarketQuoteUnit,
    PriceBasis,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata.models import ValidatedMarketSnapshot
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
    fraction_to_policy_decimal,
)
from indenture.pricing.arsc import DEFAULT_ARSC_PRECISION_LADDER, certify_forward_price_stability
from indenture.pricing.models import SnapshotBoundValuationResult
from indenture.pricing.yield_pricer import price_bond_from_yield
from indenture.pricing.yield_solver import solve_yield_from_price
from indenture.schedule.models import BondSchedule


def value_bond_from_snapshot(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    snapshot: ValidatedMarketSnapshot,
    *,
    target_data_type: MarketDataType | None = None,
    include_arsc: bool = False,
    arsc_precision_ladder: Sequence[int] = DEFAULT_ARSC_PRECISION_LADDER,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> SnapshotBoundValuationResult:
    """Bind valuation deterministically to exactly one immutable ValidatedMarketSnapshot."""
    if not isinstance(snapshot, ValidatedMarketSnapshot):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                    field_path="snapshot",
                    message=(
                        "Valuation requires a ValidatedMarketSnapshot produced by "
                        "build_validated_snapshot."
                    ),
                    remediation="Validate raw observations with the market-data trust gate first.",
                )
            ]
        )
    if snapshot.instrument_id != contract.instrument_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                    field_path="snapshot.instrument_id",
                    message=(
                        f"Snapshot instrument '{snapshot.instrument_id}' disagrees with "
                        f"contract '{contract.instrument_id}'."
                    ),
                    remediation="Bind the snapshot built for this exact bond contract.",
                )
            ]
        )
    if snapshot.currency != contract.currency:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                    field_path="snapshot.currency",
                    message=(
                        f"Snapshot currency '{snapshot.currency}' disagrees with "
                        f"contract '{contract.currency}'."
                    ),
                    remediation="Supply a currency-consistent market snapshot.",
                )
            ]
        )

    obs = snapshot.select_observation(target_data_type)
    obs_hash = sha256_canonical_json(obs.to_canonical_dict())

    if obs.data_type == MarketDataType.YIELD:
        if obs.unit != MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="snapshot.unit",
                        message=(
                            f"Unsupported yield unit '{obs.unit}'; "
                            f"expected '{MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}'."
                        ),
                        remediation="Use DECIMAL_ANNUAL_YIELD for YIELD quotes.",
                    )
                ]
            )
        valuation = price_bond_from_yield(
            contract,
            schedule,
            ledger,
            obs.value,
            day_count_registry=day_count_registry,
            policy=policy,
        )
        arsc_cert = (
            certify_forward_price_stability(
                contract,
                schedule,
                ledger,
                obs.value,
                precision_ladder=arsc_precision_ladder,
                day_count_registry=day_count_registry,
                base_policy=policy,
            )
            if include_arsc
            else None
        )
        precision_warning: str | None = None
        if (
            arsc_cert is not None
            and arsc_cert.status == ArscStatus.STABLE
            and (
                arsc_cert.certified_dirty_price_per_100 != valuation.rounded_dirty_price_per_100
                or arsc_cert.certified_clean_price_per_100 != valuation.rounded_clean_price_per_100
                or arsc_cert.certified_accrued_interest_per_100
                != valuation.rounded_accrued_interest_per_100
            )
        ):
            precision_warning = (
                f"Base policy precision (prec={policy.prec}) rounded prices "
                f"(dirty={valuation.rounded_dirty_price_per_100}, "
                f"clean={valuation.rounded_clean_price_per_100}) differ from ARSC "
                f"escalated precision (prec={arsc_cert.resolved_precision}) certified prices "
                f"(dirty={arsc_cert.certified_dirty_price_per_100}, "
                f"clean={arsc_cert.certified_clean_price_per_100})."
            )
        return SnapshotBoundValuationResult(
            snapshot_id=snapshot.snapshot_id,
            snapshot_hash=snapshot.snapshot_hash,
            bound_observation_hash=obs_hash,
            bound_data_type=obs.data_type,
            bound_quote_value=obs.value,
            valuation=valuation,
            solve_result=None,
            trust_decisions=snapshot.decisions,
            arsc_certificate=arsc_cert,
            precision_discrepancy_warning=precision_warning,
        )

    if include_arsc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="include_arsc",
                    message=(
                        "ARSC certifies only the forward nominal periodic yield-to-price path, "
                        "not inverse price-to-yield or discount-factor root solving."
                    ),
                    remediation=(
                        "Disable include_arsc when binding a price or discount-factor quote."
                    ),
                )
            ]
        )

    if obs.data_type in {MarketDataType.CLEAN_PRICE, MarketDataType.DIRTY_PRICE}:
        basis = (
            PriceBasis.CLEAN_PRICE
            if obs.data_type == MarketDataType.CLEAN_PRICE
            else PriceBasis.DIRTY_PRICE
        )
        if obs.unit == MarketQuoteUnit.PER_100_FACE.value:
            target_per_100 = obs.value
        elif obs.unit == MarketQuoteUnit.CURRENCY_AMOUNT.value:
            ctx = build_decimal_context(policy)
            scaled = (Fraction(obs.value) * Fraction(100, 1)) / Fraction(
                contract.face_value_per_unit
            )
            try:
                target_per_100 = fraction_to_policy_decimal(scaled, ctx)
            except Overflow as exc:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_PRICE_TARGET,
                            field_path="snapshot.value",
                            message="Scaled per-100 quote overflows Decimal policy limits.",
                            remediation=(
                                "Provide a quote magnitude representable under DecimalPolicy."
                            ),
                        )
                    ]
                ) from exc
        else:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="snapshot.unit",
                        message=f"Unsupported price unit '{obs.unit}' for {obs.data_type.value}.",
                        remediation="Use PER_100_FACE or CURRENCY_AMOUNT.",
                    )
                ]
            )
        solve_res = solve_yield_from_price(
            contract,
            schedule,
            ledger,
            target_per_100,
            basis,
            day_count_registry=day_count_registry,
            policy=policy,
        )
        return SnapshotBoundValuationResult(
            snapshot_id=snapshot.snapshot_id,
            snapshot_hash=snapshot.snapshot_hash,
            bound_observation_hash=obs_hash,
            bound_data_type=obs.data_type,
            bound_quote_value=obs.value,
            valuation=solve_res.valuation,
            solve_result=solve_res,
            trust_decisions=snapshot.decisions,
            arsc_certificate=None,
        )

    # MarketDataType.DISCOUNT_FACTOR: valid only for single-flow zero-coupon bonds
    if obs.unit != MarketQuoteUnit.UNITLESS_FACTOR.value:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="snapshot.unit",
                    message=(
                        f"Unsupported discount factor unit '{obs.unit}'; "
                        f"expected '{MarketQuoteUnit.UNITLESS_FACTOR.value}'."
                    ),
                    remediation="Use UNITLESS_FACTOR for DISCOUNT_FACTOR quotes.",
                )
            ]
        )
    if contract.instrument_type != InstrumentType.ZERO_COUPON:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="snapshot.data_type",
                    message=(
                        "A single DISCOUNT_FACTOR observation cannot price multi-coupon flows "
                        "without a full term structure."
                    ),
                    remediation=(
                        "Supply a YIELD, CLEAN_PRICE, or DIRTY_PRICE quote for coupon bonds."
                    ),
                )
            ]
        )
    ctx = build_decimal_context(policy)
    try:
        df_per_100 = ctx.multiply(Decimal(100), obs.value)
    except Overflow as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_PRICE_TARGET,
                    field_path="snapshot.value",
                    message="Discount-factor quote overflows per-100 Decimal policy limits.",
                    remediation="Supply a finite discount factor within DecimalPolicy limits.",
                )
            ]
        ) from exc
    solve_res = solve_yield_from_price(
        contract,
        schedule,
        ledger,
        df_per_100,
        PriceBasis.DIRTY_PRICE,
        day_count_registry=day_count_registry,
        policy=policy,
    )
    return SnapshotBoundValuationResult(
        snapshot_id=snapshot.snapshot_id,
        snapshot_hash=snapshot.snapshot_hash,
        bound_observation_hash=obs_hash,
        bound_data_type=obs.data_type,
        bound_quote_value=obs.value,
        valuation=solve_res.valuation,
        solve_result=solve_res,
        trust_decisions=snapshot.decisions,
        arsc_certificate=None,
    )
