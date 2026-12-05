"""Builder constructing canonical valuation receipts with stage digests."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import cast

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.calendars.models import BusinessCalendar
from indenture.domain.canonical import (
    DEFAULT_ENGINE_VERSION as ENGINE_VERSION,
)
from indenture.domain.canonical import (
    canonical_json_encode,
    sha256_canonical_json,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.enums import ArscStatus, TrustOutcome
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata.models import MarketQualityPolicy, ValidatedMarketSnapshot
from indenture.numerics.context import build_decimal_context
from indenture.pricing.models import (
    ArscCertificate,
    SnapshotBoundValuationResult,
    ValuationResult,
    YieldSolveResult,
)
from indenture.provenance.models import ContractProvenance
from indenture.receipts.canonical import (
    INTEGRITY_LIMITATION_NOTICE,
    RECEIPT_SCHEMA_VERSION,
    ReceiptAlgorithmVersions,
    StageDigests,
    compute_receipt_calculation_hash,
)
from indenture.receipts.models import ValuationEvidenceReceipt
from indenture.risk.models import RiskMetricsResult
from indenture.schedule.models import BondSchedule

_DEFAULT_ALGORITHM_VERSIONS = ReceiptAlgorithmVersions()


def _serialize_calendar(cal: BusinessCalendar) -> dict[str, object]:
    return {
        "calendar_id": cal.calendar_id,
        "description": cal.description,
        "holidays": [d.isoformat() for d in sorted(cal.holidays)],
        "is_weekend_only": cal.is_weekend_only,
        "version": cal.version,
        "weekend_days": sorted(cal.weekend_days),
    }


def _serialize_quality_policy(policy: MarketQualityPolicy) -> dict[str, object]:
    rules_dict: dict[str, object] = {}
    for dtype in sorted(policy.rules_by_type, key=lambda d: d.value):
        r = policy.rules_by_type[dtype]
        rules_dict[dtype.value] = {
            "allowed_units": sorted(r.allowed_units),
            "max_abs_deviation_from_peer_median": (
                canonical_output_decimal_str(r.max_abs_deviation_from_peer_median)
                if r.max_abs_deviation_from_peer_median is not None
                else None
            ),
            "reject_max_age_seconds": r.reject_max_age_seconds,
            "reject_max_value": (
                canonical_output_decimal_str(r.reject_max_value)
                if r.reject_max_value is not None
                else None
            ),
            "reject_min_value": (
                canonical_output_decimal_str(r.reject_min_value)
                if r.reject_min_value is not None
                else None
            ),
            "warn_max_age_seconds": r.warn_max_age_seconds,
            "warn_max_value": (
                canonical_output_decimal_str(r.warn_max_value)
                if r.warn_max_value is not None
                else None
            ),
            "warn_min_value": (
                canonical_output_decimal_str(r.warn_min_value)
                if r.warn_min_value is not None
                else None
            ),
        }
    return {
        "allow_exact_duplicate_dedup": policy.allow_exact_duplicate_dedup,
        "allow_warn_outcomes": policy.allow_warn_outcomes,
        "instrument_profile": policy.instrument_profile,
        "max_clock_skew_seconds": policy.max_clock_skew_seconds,
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "require_policy_metadata_match": policy.require_policy_metadata_match,
        "rules_by_type": rules_dict,
    }


def _serialize_schedule(schedule: BondSchedule) -> dict[str, object]:
    return {
        "adjusted_payment_dates": [d.isoformat() for d in schedule.adjusted_payment_dates],
        "calendar_id": schedule.calendar_id,
        "calendar_version": schedule.calendar_version,
        "full_reference_grid": [d.isoformat() for d in schedule.full_reference_grid],
        "instrument_id": schedule.instrument_id,
        "is_weekend_only_calendar": schedule.is_weekend_only_calendar,
        "periods": [
            {
                "accrual_end": p.accrual_end.isoformat(),
                "accrual_start": p.accrual_start.isoformat(),
                "is_stub": p.is_stub,
                "nominal_reference_grid": [d.isoformat() for d in p.nominal_reference_grid],
                "payment_date": p.payment_date.isoformat(),
                "period_index": p.period_index,
            }
            for p in schedule.periods
        ],
        "settlement_date": schedule.settlement_date.isoformat(),
        "unadjusted_dates": [d.isoformat() for d in schedule.unadjusted_dates],
    }


def _serialize_ledger(ledger: CashFlowLedger) -> dict[str, object]:
    def _ev_dict(ev: object) -> dict[str, object]:
        from indenture.cashflows.models import CashFlowEvent

        item = cast(CashFlowEvent, ev)
        return {
            "accrual_end": item.accrual_end.isoformat(),
            "accrual_fraction": canonical_output_decimal_str(item.accrual_fraction),
            "accrual_fraction_denominator": item.accrual_fraction_denominator,
            "accrual_fraction_numerator": item.accrual_fraction_numerator,
            "accrual_start": item.accrual_start.isoformat(),
            "coupon_amount": canonical_output_decimal_str(item.coupon_amount),
            "coupon_per_100": canonical_output_decimal_str(item.coupon_per_100),
            "event_index": item.event_index,
            "flow_type": item.flow_type.value,
            "nominal_reference_grid": [d.isoformat() for d in item.nominal_reference_grid],
            "payment_date": item.payment_date.isoformat(),
            "period_index": item.period_index,
            "principal_amount": canonical_output_decimal_str(item.principal_amount),
            "principal_per_100": canonical_output_decimal_str(item.principal_per_100),
            "total_amount": canonical_output_decimal_str(item.total_amount),
            "total_per_100": canonical_output_decimal_str(item.total_per_100),
        }

    return {
        "accrual_day_count": ledger.accrual_day_count.value,
        "arithmetic_flags": list(ledger.arithmetic_flags),
        "coupon_rate": canonical_output_decimal_str(ledger.coupon_rate),
        "currency": ledger.currency,
        "events": [_ev_dict(ev) for ev in ledger.events],
        "face_value_per_unit": canonical_output_decimal_str(ledger.face_value_per_unit),
        "instrument_id": ledger.instrument_id,
        "instrument_type": ledger.instrument_type.value,
        "remaining_events": [_ev_dict(ev) for ev in ledger.remaining_events],
        "settlement_date": ledger.settlement_date.isoformat(),
        "total_coupon_amount": canonical_output_decimal_str(ledger.total_coupon_amount),
        "total_coupon_per_100": canonical_output_decimal_str(ledger.total_coupon_per_100),
        "total_principal_amount": canonical_output_decimal_str(ledger.total_principal_amount),
        "total_principal_per_100": canonical_output_decimal_str(ledger.total_principal_per_100),
    }


def _serialize_valuation(
    bound: SnapshotBoundValuationResult,
    risk_metrics: RiskMetricsResult | None,
) -> dict[str, object]:
    val: ValuationResult = bound.valuation
    ai = val.accrued_interest
    solve: YieldSolveResult | None = bound.solve_result
    return {
        "accrued_interest": {
            "accrual_end_date": ai.accrual_end_date.isoformat(),
            "accrual_fraction": canonical_output_decimal_str(ai.accrual_fraction),
            "accrual_fraction_denominator": ai.accrual_fraction_denominator,
            "accrual_fraction_numerator": ai.accrual_fraction_numerator,
            "accrual_start_date": ai.accrual_start_date.isoformat(),
            "accrued_interest_amount": canonical_output_decimal_str(ai.accrued_interest_amount),
            "accrued_interest_per_100": canonical_output_decimal_str(ai.accrued_interest_per_100),
            "accrued_period_index": ai.accrued_period_index,
        },
        "arithmetic_flags": list(val.arithmetic_flags),
        "bound_data_type": bound.bound_data_type.value,
        "bound_observation_hash": bound.bound_observation_hash,
        "bound_quote_value": canonical_output_decimal_str(bound.bound_quote_value),
        "cash_flow_traces": [
            {
                "discount_exponent": canonical_output_decimal_str(t.discount_exponent),
                "discount_factor": canonical_output_decimal_str(t.discount_factor),
                "discount_target_date": t.discount_target_date.isoformat(),
                "discount_time_denominator": t.discount_time_denominator,
                "discount_time_numerator": t.discount_time_numerator,
                "discount_time_years": canonical_output_decimal_str(t.discount_time_years),
                "event_index": t.event_index,
                "pv_amount": canonical_output_decimal_str(t.pv_amount),
                "pv_per_100": canonical_output_decimal_str(t.pv_per_100),
            }
            for t in val.cash_flow_traces
        ],
        "clean_consideration": canonical_output_decimal_str(val.clean_consideration),
        "clean_price_per_100": canonical_output_decimal_str(val.clean_price_per_100),
        "compounding_frequency_per_year": val.compounding_frequency_per_year,
        "compounding_method": val.compounding_method.value,
        "dirty_consideration": canonical_output_decimal_str(val.dirty_consideration),
        "dirty_price_per_100": canonical_output_decimal_str(val.dirty_price_per_100),
        "risk_metrics": (
            {
                "bump_size": canonical_output_decimal_str(risk_metrics.bump_size),
                "convexity": canonical_output_decimal_str(risk_metrics.convexity),
                "dv01_contractual": canonical_output_decimal_str(risk_metrics.dv01_contractual),
                "dv01_down_per_100": canonical_output_decimal_str(risk_metrics.dv01_down_per_100),
                "dv01_per_100": canonical_output_decimal_str(risk_metrics.dv01_per_100),
                "fd_convexity": canonical_output_decimal_str(risk_metrics.fd_convexity),
                "fd_modified_duration_years": canonical_output_decimal_str(
                    risk_metrics.fd_modified_duration_years
                ),
                "macaulay_duration_years": canonical_output_decimal_str(
                    risk_metrics.macaulay_duration_years
                ),
                "modified_duration_years": canonical_output_decimal_str(
                    risk_metrics.modified_duration_years
                ),
            }
            if risk_metrics is not None
            else None
        ),
        "rounded_accrued_interest_per_100": canonical_output_decimal_str(
            val.rounded_accrued_interest_per_100
        ),
        "rounded_clean_price_per_100": canonical_output_decimal_str(
            val.rounded_clean_price_per_100
        ),
        "rounded_dirty_price_per_100": canonical_output_decimal_str(
            val.rounded_dirty_price_per_100
        ),
        "solve_result": (
            {
                "final_bracket": [
                    canonical_output_decimal_str(solve.final_bracket[0]),
                    canonical_output_decimal_str(solve.final_bracket[1]),
                ],
                "final_price_residual": canonical_output_decimal_str(solve.final_price_residual),
                "iterations": solve.iterations,
                "solver_path": list(solve.solver_path),
                "status": solve.status,
                "target_price": canonical_output_decimal_str(solve.target_price),
                "target_price_basis": solve.target_price_basis.value,
                "yield_annual": canonical_output_decimal_str(solve.yield_annual),
            }
            if solve is not None
            else None
        ),
        "yield_annual": canonical_output_decimal_str(val.yield_annual),
        "yield_time_basis": val.yield_time_basis.value,
    }


def _serialize_arsc(arsc: ArscCertificate | None) -> dict[str, object] | None:
    if arsc is None:
        return None
    return {
        "accrued_interval": (
            [
                canonical_output_decimal_str(arsc.accrued_interval.lower),
                canonical_output_decimal_str(arsc.accrued_interval.upper),
            ]
            if arsc.accrued_interval is not None
            else None
        ),
        "certificate_version": arsc.certificate_version,
        "certified_accrued_interest_per_100": (
            canonical_output_decimal_str(arsc.certified_accrued_interest_per_100)
            if arsc.certified_accrued_interest_per_100 is not None
            else None
        ),
        "certified_clean_price_per_100": (
            canonical_output_decimal_str(arsc.certified_clean_price_per_100)
            if arsc.certified_clean_price_per_100 is not None
            else None
        ),
        "certified_dirty_price_per_100": (
            canonical_output_decimal_str(arsc.certified_dirty_price_per_100)
            if arsc.certified_dirty_price_per_100 is not None
            else None
        ),
        "clean_interval": (
            [
                canonical_output_decimal_str(arsc.clean_interval.lower),
                canonical_output_decimal_str(arsc.clean_interval.upper),
            ]
            if arsc.clean_interval is not None
            else None
        ),
        "dirty_interval": (
            [
                canonical_output_decimal_str(arsc.dirty_interval.lower),
                canonical_output_decimal_str(arsc.dirty_interval.upper),
            ]
            if arsc.dirty_interval is not None
            else None
        ),
        "interval_method_version": arsc.interval_method_version,
        "path_scope": arsc.path_scope,
        "precision_ladder": list(arsc.precision_ladder),
        "quote_rounding_mode": arsc.quote_rounding_mode.value,
        "quote_tick": canonical_output_decimal_str(arsc.quote_tick),
        "resolved_precision": arsc.resolved_precision,
        "scope_disclaimer": arsc.scope_disclaimer,
        "status": arsc.status.value,
        "steps": [
            {
                "accrued_stable": step.accrued.is_stable if step.accrued is not None else None,
                "arithmetic_flags": list(step.arithmetic_flags),
                "clean_stable": step.clean.is_stable if step.clean is not None else None,
                "dirty_stable": step.dirty.is_stable if step.dirty is not None else None,
                "escalation_reason": step.escalation_reason,
                "precision": step.precision,
                "step_stable": step.step_stable,
            }
            for step in arsc.steps
        ],
        "unresolved_reason": arsc.unresolved_reason,
    }


def build_valuation_receipt(
    *,
    contract: CanonicalBondContract,
    provenance: ContractProvenance,
    schedule_calendar: BusinessCalendar,
    settlement_calendar: BusinessCalendar | None = None,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    snapshot: ValidatedMarketSnapshot,
    snapshot_valuation: SnapshotBoundValuationResult,
    quality_policy: MarketQualityPolicy | None = None,
    risk_metrics: RiskMetricsResult | None = None,
    algorithm_versions: ReceiptAlgorithmVersions = _DEFAULT_ALGORITHM_VERSIONS,
    non_deterministic_metadata: Mapping[str, object] | None = None,
    engine_version: str = ENGINE_VERSION,
) -> ValuationEvidenceReceipt:
    """Assemble an immutable canonical ValuationEvidenceReceipt with per-stage hashes."""
    if snapshot_valuation.snapshot_id != snapshot.snapshot_id or (
        snapshot_valuation.snapshot_hash != snapshot.snapshot_hash
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                    field_path="snapshot",
                    message="Receipt snapshot disagrees with SnapshotBoundValuationResult binding.",
                    remediation="Pass the exact ValidatedMarketSnapshot bound to the valuation.",
                )
            ]
        )
    if snapshot.trust_status == TrustOutcome.REJECT:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MARKET_DATA_REJECTED,
                    field_path="snapshot.trust_status",
                    message="Cannot emit receipt for REJECTED market snapshot.",
                    remediation="Resolve market-data quality failures before receipt emission.",
                )
            ]
        )
    if schedule.instrument_id != contract.instrument_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="schedule.instrument_id",
                    message="Receipt schedule instrument_id disagrees with contract.",
                    remediation="Pass the schedule compiled for the exact contract.",
                )
            ]
        )
    if ledger.instrument_id != contract.instrument_id:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="ledger.instrument_id",
                    message="Receipt ledger instrument_id disagrees with contract.",
                    remediation="Pass the cash-flow ledger generated for the exact contract.",
                )
            ]
        )
    if (
        schedule_calendar.calendar_id != contract.schedule.calendar_id
        or schedule_calendar.version != contract.schedule.calendar_version
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="schedule_calendar",
                    message="Receipt schedule_calendar disagrees with contract schedule calendar.",
                    remediation="Pass the exact schedule BusinessCalendar bound to the contract.",
                )
            ]
        )
    if (
        settlement_calendar is not None
        and contract.settlement.settlement_calendar_id is not None
        and settlement_calendar.calendar_id != contract.settlement.settlement_calendar_id
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="settlement_calendar",
                    message="Receipt settlement_calendar disagrees with contract settlement.",
                    remediation="Pass the settlement BusinessCalendar matching the contract.",
                )
            ]
        )

    contract_dict = contract.to_canonical_dict()
    convention_fingerprint = sha256_canonical_json(contract_dict)
    prov_dict = {
        "source_reference": provenance.source_reference,
        "term_sheet_source": provenance.term_sheet_source,
    }

    calendars_dict: dict[str, object] = {
        "schedule_calendar": _serialize_calendar(schedule_calendar),
        "settlement_calendar": (
            _serialize_calendar(settlement_calendar) if settlement_calendar is not None else None
        ),
    }

    val = snapshot_valuation.valuation
    if risk_metrics is not None and (
        risk_metrics.instrument_id != contract.instrument_id
        or risk_metrics.yield_annual != val.yield_annual
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="risk_metrics",
                    message="Receipt risk_metrics disagrees with contract or valuation yield.",
                    remediation="Compute risk_metrics from the exact valuation yield.",
                )
            ]
        )
    ctx = build_decimal_context(val.decimal_policy)
    clean_dirty_ok = val.clean_price_per_100 == ctx.subtract(
        val.dirty_price_per_100, val.accrued_interest.accrued_interest_per_100
    )
    principal_count = sum(1 for ev in ledger.events if ev.principal_per_100 != Decimal("0"))
    principal_unique_ok = principal_count == 1
    arsc_unresolved = (
        snapshot_valuation.arsc_certificate is not None
        and snapshot_valuation.arsc_certificate.status == ArscStatus.ROUNDING_UNRESOLVED
    )

    if arsc_unresolved:
        ver_status = "BLOCKED_ROUNDING_UNRESOLVED"
        ver_notes = ["INV-12: ARSC returned ROUNDING_UNRESOLVED; quote stability is not VERIFIED."]
    elif not clean_dirty_ok or not principal_unique_ok:
        ver_status = "UNVERIFIED"
        ver_notes = [
            f"clean_dirty_reconciled={clean_dirty_ok}",
            f"bullet_principal_count={principal_count}",
        ]
    else:
        ver_status = "VERIFIED"
        ver_notes = [
            "Clean/dirty identity, single bullet redemption, and snapshot binding verified."
        ]

    verification_dict: dict[str, object] = {
        "arsc_status": (
            snapshot_valuation.arsc_certificate.status.value
            if snapshot_valuation.arsc_certificate is not None
            else None
        ),
        "bullet_principal_redemption_count": principal_count,
        "clean_dirty_reconciled": clean_dirty_ok,
        "invariants_checked": ["INV-02", "INV-03", "INV-04", "INV-07", "INV-09", "INV-12"],
        "notes": ver_notes,
        "snapshot_trust_status": snapshot.trust_status.value,
        "status": ver_status,
    }

    pol = val.decimal_policy
    numerical_policy_dict: dict[str, object] = {
        "clamp": pol.clamp,
        "emax": pol.emax,
        "emin": pol.emin,
        "policy_version": pol.policy_version,
        "precision": pol.prec,
        "quote_rounding_mode": contract.quote.rounding_mode.value,
        "quote_tick": canonical_output_decimal_str(contract.quote.tick),
        "rounding_mode": pol.rounding_mode.value,
        "traps": list(pol.traps),
    }

    market_dict = snapshot.to_canonical_dict()
    schedule_dict = _serialize_schedule(schedule)
    cashflow_dict = _serialize_ledger(ledger)
    valuation_dict = _serialize_valuation(snapshot_valuation, risk_metrics)
    arsc_dict = _serialize_arsc(snapshot_valuation.arsc_certificate)

    stage_digests = StageDigests(
        contract_hash=convention_fingerprint,
        market_snapshot_hash=snapshot.snapshot_hash,
        schedule_hash=sha256_canonical_json(schedule_dict),
        cashflow_hash=sha256_canonical_json(cashflow_dict),
        valuation_hash=sha256_canonical_json(valuation_dict),
        arsc_hash=sha256_canonical_json(arsc_dict) if arsc_dict is not None else None,
        verification_hash=sha256_canonical_json(verification_dict),
    )

    calculation_payload: dict[str, object] = {
        "arsc_certificate": arsc_dict,
        "calendars": calendars_dict,
        "canonical_contract": contract_dict,
        "cashflow_trace": cashflow_dict,
        "contract_provenance": prov_dict,
        "convention_fingerprint": convention_fingerprint,
        "market_quality_policy": (
            _serialize_quality_policy(quality_policy) if quality_policy is not None else None
        ),
        "market_snapshot": market_dict,
        "market_snapshot_hash": snapshot.snapshot_hash,
        "numerical_policy": numerical_policy_dict,
        "schedule_trace": schedule_dict,
        "stage_hashes": stage_digests.to_canonical_dict(),
        "valuation_result": valuation_dict,
        "verification_result": verification_dict,
    }

    alg_dict: dict[str, object] = dict(algorithm_versions.to_canonical_dict())
    calc_hash = compute_receipt_calculation_hash(
        receipt_schema_version=RECEIPT_SCHEMA_VERSION,
        engine_version=engine_version,
        algorithm_versions=alg_dict,
        calculation_payload=calculation_payload,
    )

    # Validate non_deterministic_metadata is canonicalizable before sealing
    nondet_clean = (
        dict(non_deterministic_metadata) if non_deterministic_metadata is not None else {}
    )
    _ = canonical_json_encode(nondet_clean)
    nondet_hash = sha256_canonical_json(nondet_clean)

    return ValuationEvidenceReceipt(
        receipt_schema_version=RECEIPT_SCHEMA_VERSION,
        engine_version=engine_version,
        algorithm_versions=algorithm_versions,
        integrity_notice=INTEGRITY_LIMITATION_NOTICE,
        calculation_payload=calculation_payload,
        calculation_hash=calc_hash,
        non_deterministic_metadata=nondet_clean,
        non_deterministic_metadata_hash=nondet_hash,
    )
