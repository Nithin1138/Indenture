"""Term-sheet validation and snapshot-bound single-bond valuation service."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from indenture.batch.models import parse_aware_iso_timestamp
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import resolve_contract_calendars
from indenture.domain.canonical import canonical_json_encode
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.enums import MarketDataType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata import build_validated_snapshot
from indenture.marketdata.policy_parser import parse_quality_policy_mapping
from indenture.pricing import value_bond_from_snapshot
from indenture.receipts import build_valuation_receipt
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule
from indenture.schema import MarketSnapshotInput, parse_market_snapshot


def _d(val: Any) -> str | None:
    if val is None:
        return None
    return canonical_output_decimal_str(val)


def _parse_market_input(raw_market: object) -> list[MarketSnapshotInput]:
    if isinstance(raw_market, list):
        if not raw_market:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="market",
                        message="market list cannot be empty.",
                        remediation="Supply a non-empty list of market snapshots.",
                    )
                ]
            )
        return [parse_market_snapshot(item) for item in raw_market]
    if not isinstance(raw_market, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="market",
                    message="Expected JSON object or list of objects for market.",
                    remediation="Supply a MarketSnapshotInput object or list.",
                )
            ]
        )
    return [parse_market_snapshot(raw_market)]


def validate_termsheet_dict(raw_termsheet: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and compile a term sheet via compile_term_sheet without hidden defaults."""
    try:
        compiled = compile_term_sheet(raw_termsheet)
    except IndentureError as exc:
        return {
            "status": "INVALID",
            "instrument_id": None,
            "convention_fingerprint": None,
            "canonical_contract": None,
            "provenance": None,
            "warnings": [],
            "errors": [detail.to_dict() for detail in exc.details],
        }
    return {
        "status": "VALID",
        "instrument_id": compiled.contract.instrument_id,
        "convention_fingerprint": compiled.convention_fingerprint,
        "canonical_contract": compiled.contract.to_canonical_dict(),
        "provenance": {
            "term_sheet_source": compiled.provenance.term_sheet_source,
            "source_reference": compiled.provenance.source_reference,
            "field_sources_count": len(compiled.provenance.field_sources),
        },
        "warnings": list(compiled.warnings),
        "errors": [],
    }


def price_single_bond(raw_payload: Mapping[str, Any]) -> dict[str, Any]:
    """Run full deterministic single-bond valuation and build canonical receipt."""
    raw_ts = raw_payload["termsheet"]
    raw_as_of = str(raw_payload["as_of"])
    raw_pol = raw_payload["policy"]
    include_arsc = bool(raw_payload.get("include_arsc", False))
    include_risk = bool(raw_payload.get("include_risk", True))
    raw_target = raw_payload.get("target_data_type")
    target_dtype = MarketDataType(str(raw_target)) if raw_target is not None else None

    compiled = compile_term_sheet(raw_ts)
    observations = _parse_market_input(raw_payload.get("market"))
    as_of_dt = parse_aware_iso_timestamp(raw_as_of, field_path="as_of")
    quality_policy = parse_quality_policy_mapping(raw_pol)

    contract = compiled.contract
    schedule_cal, settlement_cal = resolve_contract_calendars(contract)
    schedule = compile_schedule(contract, schedule_cal, settlement_cal)
    ledger = generate_cash_flows(contract, schedule)
    snapshot, _ = build_validated_snapshot(
        contract,
        observations,
        policy=quality_policy,
        as_of=as_of_dt,
        required_data_type=target_dtype,
    )
    snapshot_val = value_bond_from_snapshot(
        contract,
        schedule,
        ledger,
        snapshot,
        target_data_type=target_dtype,
        include_arsc=include_arsc,
    )
    risk_metrics = (
        calculate_risk_metrics(contract, schedule, ledger, snapshot_val.valuation.yield_annual)
        if include_risk
        else None
    )
    receipt = build_valuation_receipt(
        contract=contract,
        provenance=compiled.provenance,
        schedule_calendar=schedule_cal,
        settlement_calendar=settlement_cal,
        schedule=schedule,
        ledger=ledger,
        snapshot=snapshot,
        snapshot_valuation=snapshot_val,
        quality_policy=quality_policy,
        risk_metrics=risk_metrics,
    )

    val = snapshot_val.valuation
    acc = val.accrued_interest
    arsc_dict: dict[str, Any] | None = None
    if snapshot_val.arsc_certificate is not None:
        cert = snapshot_val.arsc_certificate
        arsc_dict = {
            "certificate_version": cert.certificate_version,
            "interval_method_version": cert.interval_method_version,
            "path_scope": cert.path_scope,
            "scope_disclaimer": cert.scope_disclaimer,
            "status": cert.status.value,
            "resolved_precision": cert.resolved_precision,
            "quote_tick": _d(cert.quote_tick),
            "quote_rounding_mode": cert.quote_rounding_mode.value,
            "precision_ladder": list(cert.precision_ladder),
            "dirty_interval": (
                {
                    "lower": _d(cert.dirty_interval.lower),
                    "upper": _d(cert.dirty_interval.upper),
                }
                if cert.dirty_interval is not None
                else None
            ),
            "clean_interval": (
                {
                    "lower": _d(cert.clean_interval.lower),
                    "upper": _d(cert.clean_interval.upper),
                }
                if cert.clean_interval is not None
                else None
            ),
            "accrued_interval": (
                {
                    "lower": _d(cert.accrued_interval.lower),
                    "upper": _d(cert.accrued_interval.upper),
                }
                if cert.accrued_interval is not None
                else None
            ),
            "certified_dirty_price_per_100": _d(cert.certified_dirty_price_per_100),
            "certified_clean_price_per_100": _d(cert.certified_clean_price_per_100),
            "certified_accrued_interest_per_100": _d(cert.certified_accrued_interest_per_100),
            "unresolved_reason": cert.unresolved_reason,
        }

    risk_dict: dict[str, Any] | None = None
    if risk_metrics is not None:
        risk_dict = {
            "macaulay_duration_years": _d(risk_metrics.macaulay_duration_years),
            "modified_duration_years": _d(risk_metrics.modified_duration_years),
            "convexity": _d(risk_metrics.convexity),
            "bump_size": _d(risk_metrics.bump_size),
            "bump_method": risk_metrics.bump_method,
            "dv01_price_basis": risk_metrics.dv01_price_basis.value,
            "dv01_sign_convention": risk_metrics.dv01_sign_convention,
            "dv01_per_100": _d(risk_metrics.dv01_per_100),
            "dv01_down_per_100": _d(risk_metrics.dv01_down_per_100),
            "dv01_contractual": _d(risk_metrics.dv01_contractual),
            "fd_modified_duration_years": _d(risk_metrics.fd_modified_duration_years),
            "fd_convexity": _d(risk_metrics.fd_convexity),
            "arithmetic_flags": list(risk_metrics.arithmetic_flags),
        }

    solve_dict: dict[str, Any] | None = None
    if snapshot_val.solve_result is not None:
        sr = snapshot_val.solve_result
        solve_dict = {
            "status": sr.status,
            "yield_annual": _d(sr.yield_annual),
            "target_price": _d(sr.target_price),
            "target_price_basis": sr.target_price_basis.value,
            "target_dirty_price_per_100": _d(sr.target_dirty_price_per_100),
            "iterations": sr.iterations,
            "final_bracket": [_d(sr.final_bracket[0]), _d(sr.final_bracket[1])],
            "final_price_residual": _d(sr.final_price_residual),
            "yield_step_delta": _d(sr.yield_step_delta),
            "solver_path": list(sr.solver_path),
        }

    return {
        "status": "SUCCEEDED",
        "instrument_id": contract.instrument_id,
        "convention_fingerprint": compiled.convention_fingerprint,
        "canonical_contract": contract.to_canonical_dict(),
        "contract_interpretation": {
            "instrument_type": contract.instrument_type.value,
            "currency": contract.currency,
            "accrual_day_count": contract.accrual_day_count.value,
            "coupon_frequency_per_year": contract.coupon_frequency_per_year,
            "generation_direction": contract.schedule.generation_direction.value,
            "roll_convention": contract.schedule.roll_convention,
            "end_of_month": contract.schedule.end_of_month,
            "stub_rule": contract.schedule.stub_rule.value,
            "business_day_convention": contract.schedule.business_day_convention.value,
            "calendar_id": contract.schedule.calendar_id,
            "calendar_version": contract.schedule.calendar_version,
            "settlement_date": schedule.settlement_date.isoformat(),
            "settlement_calendar_id": contract.settlement.settlement_calendar_id,
            "compounding_method": contract.yield_convention.method.value,
            "compounding_frequency_per_year": (
                contract.yield_convention.compounding_frequency_per_year
            ),
            "yield_time_basis": contract.yield_convention.time_basis.value,
            "discount_date_basis": (
                contract.yield_convention.discount_date_basis.value
                if contract.yield_convention.discount_date_basis is not None
                else (
                    "UNADJUSTED_ACCRUAL_DATE"
                    if contract.yield_convention.time_basis.value == "ACT_ACT_ICMA"
                    else "ADJUSTED_PAYMENT_DATE"
                )
            ),
        },
        "trust_gate": {
            "snapshot_id": snapshot.snapshot_id,
            "snapshot_hash": snapshot.snapshot_hash,
            "trust_status": snapshot.trust_status.value,
            "bound_data_type": snapshot_val.bound_data_type.value,
            "bound_quote_value": _d(snapshot_val.bound_quote_value),
            "bound_observation_hash": snapshot_val.bound_observation_hash,
            "decisions": [
                {
                    "observation_index": d.observation_index,
                    "snapshot_id": d.snapshot_id,
                    "data_type": d.data_type.value,
                    "value": _d(d.value),
                    "unit": d.unit,
                    "outcome": d.outcome.value,
                    "reason_codes": [rc.value for rc in d.reason_codes],
                    "explanation": d.explanation,
                    "observation_hash": d.observation_hash,
                }
                for d in snapshot_val.trust_decisions
            ],
        },
        "valuation": {
            "settlement_date": val.settlement_date.isoformat(),
            "currency": val.currency,
            "face_value_per_unit": _d(val.face_value_per_unit),
            "yield_annual": _d(val.yield_annual),
            "dirty_price_per_100": _d(val.dirty_price_per_100),
            "clean_price_per_100": _d(val.clean_price_per_100),
            "accrued_interest_per_100": _d(acc.accrued_interest_per_100),
            "rounded_dirty_price_per_100": _d(val.rounded_dirty_price_per_100),
            "rounded_clean_price_per_100": _d(val.rounded_clean_price_per_100),
            "rounded_accrued_interest_per_100": _d(val.rounded_accrued_interest_per_100),
            "dirty_consideration": _d(val.dirty_consideration),
            "clean_consideration": _d(val.clean_consideration),
            "accrued_interest_amount": _d(acc.accrued_interest_amount),
            "quote_tick": _d(val.quote_tick),
            "quote_rounding_mode": val.quote_rounding_mode.value,
            "decimal_policy_precision": val.decimal_policy.prec,
            "price_explanation": {
                "accrued_period_index": acc.accrued_period_index,
                "accrual_start_date": acc.accrual_start_date.isoformat(),
                "accrual_end_date": acc.accrual_end_date.isoformat(),
                "settlement_date": acc.settlement_date.isoformat(),
                "accrual_fraction": _d(acc.accrual_fraction),
                "accrual_fraction_numerator": acc.accrual_fraction_numerator,
                "accrual_fraction_denominator": acc.accrual_fraction_denominator,
                "dirty_minus_accrued_equals_clean": True,
            },
            "cash_flow_traces": [
                {
                    "event_index": cf.event_index,
                    "period_index": cf.period_index,
                    "flow_type": cf.flow_type.value,
                    "accrual_start": cf.accrual_start.isoformat(),
                    "accrual_end": cf.accrual_end.isoformat(),
                    "payment_date": cf.payment_date.isoformat(),
                    "discount_target_date": cf.discount_target_date.isoformat(),
                    "accrual_fraction": _d(cf.accrual_fraction),
                    "coupon_per_100": _d(cf.coupon_per_100),
                    "principal_per_100": _d(cf.principal_per_100),
                    "total_per_100": _d(cf.total_per_100),
                    "coupon_amount": _d(cf.coupon_amount),
                    "principal_amount": _d(cf.principal_amount),
                    "total_amount": _d(cf.total_amount),
                    "discount_time_years": _d(cf.discount_time_years),
                    "discount_factor": _d(cf.discount_factor),
                    "pv_per_100": _d(cf.pv_per_100),
                    "pv_amount": _d(cf.pv_amount),
                }
                for cf in val.cash_flow_traces
            ],
            "solve_result": solve_dict,
            "arithmetic_flags": list(val.arithmetic_flags),
        },
        "risk_metrics": risk_dict,
        "arsc_certificate": arsc_dict,
        "warnings": (
            [*compiled.warnings, snapshot_val.precision_discrepancy_warning]
            if snapshot_val.precision_discrepancy_warning is not None
            else list(compiled.warnings)
        ),
        "receipt": receipt.to_canonical_dict(),
        "receipt_canonical_json": canonical_json_encode(receipt.to_canonical_dict()),
    }
