"""Observed-demand and order-book demand service adapters."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import resolve_contract_calendars
from indenture.demand import (
    SamePriceAggregationMode,
    build_orderbook_demand_curve,
    clear_order_book_auction,
    estimate_log_log_elasticity,
    estimate_two_point_arc_elasticity,
)
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.schedule import compile_schedule
from indenture.schema import parse_observed_demand, parse_orderbook_demand


def _d(val: Any) -> str | None:
    if val is None:
        return None
    return canonical_output_decimal_str(val)


def _parse_optional_as_of(raw_as_of: object) -> datetime | None:
    if raw_as_of is None:
        return None
    if not isinstance(raw_as_of, str):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message="as_of must be a timezone-aware ISO-8601 string or null.",
                    remediation="Supply e.g. '2026-03-10T10:30:00+00:00' or null.",
                )
            ]
        )
    try:
        parsed = datetime.fromisoformat(raw_as_of)
    except ValueError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message=f"Invalid as_of timestamp '{raw_as_of}': {exc}.",
                    remediation="Supply a valid ISO-8601 timestamp with timezone offset.",
                )
            ]
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message="as_of timestamp must include explicit timezone offset.",
                    remediation="Include timezone offset such as 'Z' or '+00:00'.",
                )
            ]
        )
    return parsed


def execute_observed_demand(raw_payload: Mapping[str, Any]) -> dict[str, Any]:
    """Execute observed price/quantity elasticity via arc or gated log-log OLS."""
    raw_demand = raw_payload.get("demand")
    if not isinstance(raw_demand, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="demand",
                    message="demand must be an ObservedDemandInput JSON object.",
                    remediation="Supply a valid ObservedDemandInput object under 'demand'.",
                )
            ]
        )
    agg_raw = raw_payload.get("aggregation_mode", SamePriceAggregationMode.NONE.value)
    if not isinstance(agg_raw, str):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="aggregation_mode",
                    message="aggregation_mode must be a SamePriceAggregationMode string.",
                    remediation="Use NONE, SUM_QUANTITIES, or MEAN_QUANTITY.",
                )
            ]
        )
    try:
        agg_mode = SamePriceAggregationMode(agg_raw)
    except ValueError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="aggregation_mode",
                    message=f"Unsupported aggregation_mode '{agg_raw}'.",
                    remediation="Use NONE, SUM_QUANTITIES, or MEAN_QUANTITY.",
                )
            ]
        ) from exc

    exclude_non_pos = raw_payload.get("exclude_non_positive", False)
    allow_mixed = raw_payload.get("allow_mixed_observation_types", False)
    if not isinstance(exclude_non_pos, bool) or not isinstance(allow_mixed, bool):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="demand",
                    message=(
                        "exclude_non_positive and allow_mixed_observation_types must be booleans."
                    ),
                    remediation="Pass strict true or false values.",
                )
            ]
        )

    obs_input = parse_observed_demand(raw_demand)
    obs_points = [
        {
            "observation_id": pt.observation_id,
            "observed_at": pt.observed_at.isoformat(),
            "price": _d(pt.price),
            "quantity": _d(pt.quantity),
            "observation_type": pt.observation_type.value,
        }
        for pt in obs_input.observations
    ]

    if len(obs_input.observations) == 2:
        arc = estimate_two_point_arc_elasticity(
            obs_input,
            allow_mixed_observation_types=allow_mixed,
        )
        return {
            "status": "VALID",
            "method": "two_point_midpoint_arc",
            "instrument_id": arc.instrument_id,
            "estimation_mode": arc.estimation_mode.value,
            "data_provenance": arc.data_provenance.value,
            "provenance_label": arc.provenance_label,
            "price_basis": arc.price_basis.value,
            "quantity_unit": arc.quantity_unit,
            "sample_size": 2,
            "distinct_price_count": len({pt.price for pt in obs_input.observations}),
            "observations": obs_points,
            "signed_elasticity": _d(arc.signed_elasticity),
            "abs_elasticity": _d(arc.abs_elasticity),
            "price_midpoint": _d(arc.price_midpoint),
            "quantity_midpoint": _d(arc.quantity_midpoint),
            "pct_change_quantity": _d(arc.pct_change_quantity),
            "pct_change_price": _d(arc.pct_change_price),
            "warnings": list(arc.warnings),
            "caveats": [
                (
                    "Observational price/quantity elasticity does not establish causal "
                    "demand response."
                ),
            ],
        }

    ols = estimate_log_log_elasticity(
        obs_input,
        aggregation_mode=agg_mode,
        exclude_non_positive=exclude_non_pos,
        allow_mixed_observation_types=allow_mixed,
    )
    return {
        "status": "VALID",
        "method": "gated_log_log_ols",
        "instrument_id": ols.instrument_id,
        "estimation_mode": ols.estimation_mode.value,
        "data_provenance": ols.data_provenance.value,
        "provenance_label": ols.provenance_label,
        "price_basis": ols.price_basis.value,
        "quantity_unit": ols.quantity_unit,
        "aggregation_mode": ols.aggregation_mode.value,
        "sample_size": ols.sample_size,
        "distinct_price_count": ols.distinct_price_count,
        "excluded_non_positive_count": ols.excluded_non_positive_count,
        "observations": obs_points,
        "signed_elasticity": _d(ols.estimated_elasticity),
        "abs_elasticity": _d(ols.abs_elasticity),
        "intercept_ln_scale": _d(ols.intercept_ln_scale),
        "r_squared": _d(ols.r_squared),
        "residual_sum_of_squares": _d(ols.residual_sum_of_squares),
        "total_sum_of_squares": _d(ols.total_sum_of_squares),
        "residual_standard_error": _d(ols.residual_standard_error),
        "elasticity_standard_error": _d(ols.elasticity_standard_error),
        "ci_95_lower_normal": _d(ols.ci_95_lower_normal),
        "ci_95_upper_normal": _d(ols.ci_95_upper_normal),
        "student_t_critical_95": _d(ols.student_t_critical_95),
        "ci_95_lower_student_t": _d(ols.ci_95_lower_student_t),
        "ci_95_upper_student_t": _d(ols.ci_95_upper_student_t),
        "elasticity_se_hc3": _d(ols.elasticity_se_hc3),
        "ci_95_lower_hc3_student_t": _d(ols.ci_95_lower_hc3_student_t),
        "ci_95_upper_hc3_student_t": _d(ols.ci_95_upper_hc3_student_t),
        "ci_95_lower_bootstrap": _d(ols.ci_95_lower_bootstrap),
        "ci_95_upper_bootstrap": _d(ols.ci_95_upper_bootstrap),
        "bootstrap_valid_draws": ols.bootstrap_valid_draws,
        "max_leverage": _d(ols.max_leverage),
        "max_cooks_distance": _d(ols.max_cooks_distance),
        "influential_observation_ids": list(ols.influential_observation_ids),
        "log_price_span": _d(ols.log_price_span),
        "degrees_of_freedom": ols.degrees_of_freedom,
        "uncertainty_method": ols.uncertainty_method,
        "residuals": [_d(r) for r in ols.residuals],
        "warnings": list(ols.warnings),
        "caveats": list(ols.caveats),
    }


def execute_orderbook_demand(raw_payload: Mapping[str, Any]) -> dict[str, Any]:
    """Build stepwise order-book demand curve via pricing kernel and optional auction."""
    raw_ts = raw_payload.get("termsheet")
    raw_book = raw_payload.get("orderbook")
    if not isinstance(raw_ts, Mapping) or not isinstance(raw_book, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="orderbook",
                    message="Both 'termsheet' and 'orderbook' JSON objects are required.",
                    remediation="Supply valid TermSheetInput and OrderBookDemandInput objects.",
                )
            ]
        )

    as_of_dt = _parse_optional_as_of(raw_payload.get("as_of"))
    compiled = compile_term_sheet(raw_ts)
    contract = compiled.contract
    sched_cal, settle_cal = resolve_contract_calendars(contract)
    sched = compile_schedule(contract, sched_cal, settle_cal)
    ledger = generate_cash_flows(contract, sched)
    ob_input = parse_orderbook_demand(raw_book)

    curve = build_orderbook_demand_curve(contract, sched, ledger, ob_input, as_of=as_of_dt)

    auction_out: dict[str, Any] | None = None
    if ob_input.auction is not None:
        clr = clear_order_book_auction(contract, sched, ledger, ob_input, as_of=as_of_dt)
        auction_out = {
            "auction_method": clr.auction_method.value,
            "tie_breaking": clr.tie_breaking.value,
            "non_competitive_allocation": clr.non_competitive_allocation.value,
            "lot_size": _d(clr.lot_size),
            "supply_quantity": _d(clr.supply_quantity),
            "non_competitive_allocated": _d(clr.non_competitive_allocated),
            "competitive_supply_available": _d(clr.competitive_supply_available),
            "competitive_allocated": _d(clr.competitive_allocated),
            "total_allocated": _d(clr.total_allocated),
            "clearing_price_per_100": _d(clr.clearing_price_per_100),
            "weighted_avg_competitive_price_per_100": _d(
                clr.weighted_avg_competitive_price_per_100
            ),
            "is_undersubscribed": clr.is_undersubscribed,
            "allocations": [
                {
                    "order_id": alloc.order_id,
                    "is_non_competitive": alloc.is_non_competitive,
                    "submitted_quantity": _d(alloc.submitted_quantity),
                    "allocated_quantity": _d(alloc.allocated_quantity),
                    "unfilled_quantity": _d(alloc.unfilled_quantity),
                    "reservation_price_per_100": _d(alloc.reservation_price_per_100),
                    "pay_price_per_100": _d(alloc.pay_price_per_100),
                    "fill_status": alloc.fill_status,
                }
                for alloc in clr.allocations
            ],
            "warnings": list(clr.warnings),
        }

    return {
        "status": "VALID",
        "instrument_id": curve.instrument_id,
        "estimation_mode": curve.estimation_mode.value,
        "data_provenance": curve.data_provenance.value,
        "provenance_label": curve.provenance_label,
        "price_basis": curve.price_basis.value,
        "quantity_unit": curve.quantity_unit,
        "is_step_function": curve.is_step_function,
        "point_derivative_exists": curve.point_derivative_exists,
        "non_competitive_total_quantity": _d(curve.non_competitive_total_quantity),
        "mapped_orders": [
            {
                "order_id": mo.order_id,
                "instrument_id": mo.instrument_id,
                "quantity": _d(mo.quantity),
                "quantity_unit": mo.quantity_unit,
                "source_type": mo.source_type,
                "valid_from": mo.valid_from.isoformat(),
                "valid_until": mo.valid_until.isoformat(),
                "is_non_competitive": mo.is_non_competitive,
                "limit_type": mo.limit_type.value if mo.limit_type is not None else None,
                "limit_value": _d(mo.limit_value),
                "reservation_price_per_100": _d(mo.reservation_price_per_100),
                "price_basis": mo.price_basis.value,
                "is_active": mo.is_active,
            }
            for mo in curve.mapped_orders
        ],
        "steps_count": len(curve.steps),
        "steps": [
            {
                "price_threshold_per_100": _d(step.price_threshold_per_100),
                "cumulative_quantity": _d(step.cumulative_quantity),
                "marginal_quantity_at_threshold": _d(step.marginal_quantity_at_threshold),
            }
            for step in curve.steps
        ],
        "auction": auction_out,
    }
