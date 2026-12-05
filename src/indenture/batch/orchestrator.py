"""Deterministic sequential and process-pool batch valuation orchestrator."""

from __future__ import annotations

import decimal
import multiprocessing
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from indenture.batch.models import (
    DEFAULT_MAX_WORKERS,
    DEFAULT_PARALLEL_THRESHOLD,
    MAX_BATCH_ITEMS,
    MAX_BATCH_WORKERS,
    BatchExecutionMode,
    BatchExecutionResult,
    BatchItemResult,
    BatchItemSpec,
    InvalidBatchManifestItem,
    parse_aware_iso_timestamp,
)
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.enums import MarketDataType, RoundingMode
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata import (
    MarketQualityPolicy,
    build_validated_snapshot,
    market_quality_policy_to_dict,
    parse_quality_policy_mapping,
)
from indenture.numerics import DEFAULT_DECIMAL_POLICY, DecimalPolicy, build_decimal_context
from indenture.pricing import value_bond_from_snapshot
from indenture.receipts import build_valuation_receipt
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule
from indenture.schema import parse_market_snapshot


@dataclass(frozen=True, slots=True)
class _SerializedWorkItem:
    """Pickle-safe primitive work item transmitted cleanly over process IPC."""

    input_index: int
    item_id: str
    pre_errors: tuple[dict[str, str | None], ...] | None
    termsheet: dict[str, Any]
    observations: tuple[dict[str, Any], ...]
    as_of_iso: str
    quality_policy_dict: dict[str, Any]
    target_data_type: str | None
    include_arsc: bool
    include_risk: bool
    emit_receipt: bool
    policy_version: str
    policy_prec: int
    policy_rounding_mode: str
    policy_emin: int
    policy_emax: int
    policy_clamp: int
    policy_traps: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _SerializedWorkResult:
    """Pickle-safe primitive item result returned by worker processes."""

    input_index: int
    item_id: str
    status: str
    instrument_id: str | None
    dirty_price_str: str | None
    clean_price_str: str | None
    accrued_interest_str: str | None
    receipt_calculation_hash: str | None
    receipt_dict: dict[str, Any] | None
    errors: tuple[dict[str, str | None], ...]


def _init_worker_decimal_context() -> None:
    """Initialize an isolated Decimal context explicitly in every worker process."""
    decimal.setcontext(build_decimal_context(DEFAULT_DECIMAL_POLICY))


def _plain_dict(mapping: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in mapping.items():
        if isinstance(val, Mapping):
            out[str(key)] = _plain_dict(val)
        elif isinstance(val, list):
            out[str(key)] = [_plain_dict(el) if isinstance(el, Mapping) else el for el in val]
        else:
            out[str(key)] = val
    return out


def _serialize_item(
    idx: int,
    item: BatchItemSpec | InvalidBatchManifestItem,
) -> _SerializedWorkItem:
    if isinstance(item, InvalidBatchManifestItem):
        return _SerializedWorkItem(
            input_index=idx,
            item_id=item.item_id,
            pre_errors=item.errors,
            termsheet={},
            observations=(),
            as_of_iso="",
            quality_policy_dict={},
            target_data_type=None,
            include_arsc=False,
            include_risk=False,
            emit_receipt=True,
            policy_version=DEFAULT_DECIMAL_POLICY.policy_version,
            policy_prec=DEFAULT_DECIMAL_POLICY.prec,
            policy_rounding_mode=DEFAULT_DECIMAL_POLICY.rounding_mode.value,
            policy_emin=DEFAULT_DECIMAL_POLICY.emin,
            policy_emax=DEFAULT_DECIMAL_POLICY.emax,
            policy_clamp=DEFAULT_DECIMAL_POLICY.clamp,
            policy_traps=DEFAULT_DECIMAL_POLICY.traps,
        )

    pol_dict = (
        market_quality_policy_to_dict(item.quality_policy)
        if isinstance(item.quality_policy, MarketQualityPolicy)
        else _plain_dict(item.quality_policy)
    )
    as_of_str = item.as_of.isoformat() if isinstance(item.as_of, datetime) else str(item.as_of)
    return _SerializedWorkItem(
        input_index=idx,
        item_id=item.item_id,
        pre_errors=None,
        termsheet=_plain_dict(item.termsheet),
        observations=tuple(_plain_dict(obs) for obs in item.observations),
        as_of_iso=as_of_str,
        quality_policy_dict=pol_dict,
        target_data_type=item.target_data_type.value if item.target_data_type is not None else None,
        include_arsc=item.include_arsc,
        include_risk=item.include_risk,
        emit_receipt=item.emit_receipt,
        policy_version=item.policy.policy_version,
        policy_prec=item.policy.prec,
        policy_rounding_mode=item.policy.rounding_mode.value,
        policy_emin=item.policy.emin,
        policy_emax=item.policy.emax,
        policy_clamp=item.policy.clamp,
        policy_traps=item.policy.traps,
    )


def _execute_serialized_item(work: _SerializedWorkItem) -> _SerializedWorkResult:
    if work.pre_errors is not None:
        return _SerializedWorkResult(
            input_index=work.input_index,
            item_id=work.item_id,
            status="FAILED",
            instrument_id=None,
            dirty_price_str=None,
            clean_price_str=None,
            accrued_interest_str=None,
            receipt_calculation_hash=None,
            receipt_dict=None,
            errors=work.pre_errors,
        )

    try:
        dec_policy = DecimalPolicy(
            policy_version=work.policy_version,
            prec=work.policy_prec,
            rounding_mode=RoundingMode(work.policy_rounding_mode),
            emin=work.policy_emin,
            emax=work.policy_emax,
            clamp=work.policy_clamp,
            traps=work.policy_traps,
        )
        compiled = compile_term_sheet(work.termsheet)
        contract = compiled.contract
        if not work.observations:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM,
                        field_path="observations",
                        message="At least one market observation is required.",
                        remediation="Provide one or more MarketSnapshotInput entries.",
                    )
                ]
            )
        obs_inputs = [parse_market_snapshot(obs) for obs in work.observations]
        as_of_dt = parse_aware_iso_timestamp(work.as_of_iso, field_path="as_of")
        quality_policy = parse_quality_policy_mapping(work.quality_policy_dict)
        target_dtype = (
            MarketDataType(work.target_data_type) if work.target_data_type is not None else None
        )

        sched_cal = DEFAULT_CALENDAR_REGISTRY.get(
            contract.schedule.calendar_id, contract.schedule.calendar_version
        )
        settle_cal = (
            DEFAULT_CALENDAR_REGISTRY.get(
                contract.settlement.settlement_calendar_id,
                contract.schedule.calendar_version,
            )
            if contract.settlement.settlement_calendar_id is not None
            else None
        )
        schedule = compile_schedule(contract, sched_cal, settle_cal)
        ledger = generate_cash_flows(contract, schedule, policy=dec_policy)
        snapshot, _trust_report = build_validated_snapshot(
            contract=contract,
            observations=obs_inputs,
            policy=quality_policy,
            as_of=as_of_dt,
            required_data_type=target_dtype,
        )
        snap_val = value_bond_from_snapshot(
            contract,
            schedule,
            ledger,
            snapshot,
            target_data_type=target_dtype,
            include_arsc=work.include_arsc,
            policy=dec_policy,
        )
        risk_res = (
            calculate_risk_metrics(
                contract,
                schedule,
                ledger,
                snap_val.valuation.yield_annual,
                policy=dec_policy,
            )
            if work.include_risk
            else None
        )

        receipt_hash: str | None = None
        receipt_dict: dict[str, Any] | None = None
        if work.emit_receipt:
            receipt = build_valuation_receipt(
                contract=contract,
                provenance=compiled.provenance,
                schedule_calendar=sched_cal,
                settlement_calendar=settle_cal,
                schedule=schedule,
                ledger=ledger,
                snapshot=snapshot,
                snapshot_valuation=snap_val,
                quality_policy=quality_policy,
                risk_metrics=risk_res,
            )
            receipt_hash = receipt.calculation_hash
            receipt_dict = receipt.to_canonical_dict()

        val = snap_val.valuation
        return _SerializedWorkResult(
            input_index=work.input_index,
            item_id=work.item_id,
            status="SUCCEEDED",
            instrument_id=contract.instrument_id,
            dirty_price_str=canonical_output_decimal_str(val.dirty_price_per_100),
            clean_price_str=canonical_output_decimal_str(val.clean_price_per_100),
            accrued_interest_str=canonical_output_decimal_str(
                val.accrued_interest.accrued_interest_per_100
            ),
            receipt_calculation_hash=receipt_hash,
            receipt_dict=receipt_dict,
            errors=(),
        )
    except IndentureError as exc:
        return _SerializedWorkResult(
            input_index=work.input_index,
            item_id=work.item_id,
            status="FAILED",
            instrument_id=None,
            dirty_price_str=None,
            clean_price_str=None,
            accrued_interest_str=None,
            receipt_calculation_hash=None,
            receipt_dict=None,
            errors=tuple(detail.to_dict() for detail in exc.details),
        )


def _deserialize_result(raw: _SerializedWorkResult) -> BatchItemResult:
    return BatchItemResult(
        input_index=raw.input_index,
        item_id=raw.item_id,
        status=raw.status,
        instrument_id=raw.instrument_id,
        dirty_price_per_100=(
            Decimal(raw.dirty_price_str) if raw.dirty_price_str is not None else None
        ),
        clean_price_per_100=(
            Decimal(raw.clean_price_str) if raw.clean_price_str is not None else None
        ),
        accrued_interest_per_100=(
            Decimal(raw.accrued_interest_str) if raw.accrued_interest_str is not None else None
        ),
        receipt_calculation_hash=raw.receipt_calculation_hash,
        receipt_dict=raw.receipt_dict,
        errors=raw.errors,
    )


def run_batch_valuations(
    items: Sequence[BatchItemSpec | InvalidBatchManifestItem],
    *,
    batch_id: str = "BATCH",
    execution_mode: BatchExecutionMode = BatchExecutionMode.AUTO,
    workers: int = DEFAULT_MAX_WORKERS,
    parallel_threshold: int = DEFAULT_PARALLEL_THRESHOLD,
) -> BatchExecutionResult:
    """Execute deterministic bond valuations sequentially or via bounded process pool."""
    if not items:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="items",
                    message="Batch items sequence cannot be empty.",
                    remediation="Supply one or more BatchItemSpec entries.",
                )
            ]
        )
    if len(items) > MAX_BATCH_ITEMS:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="items",
                    message=f"Batch length {len(items)} exceeds bound ({MAX_BATCH_ITEMS}).",
                    remediation=f"Submit <= {MAX_BATCH_ITEMS} items per batch.",
                )
            ]
        )
    if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="workers",
                    message="workers must be an integer >= 1.",
                    remediation="Specify workers >= 1.",
                )
            ]
        )
    if workers > MAX_BATCH_WORKERS:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="workers",
                    message=f"workers={workers} exceeds safety limit ({MAX_BATCH_WORKERS}).",
                    remediation=f"Specify workers <= {MAX_BATCH_WORKERS}.",
                )
            ]
        )
    if (
        isinstance(parallel_threshold, bool)
        or not isinstance(parallel_threshold, int)
        or parallel_threshold < 1
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="parallel_threshold",
                    message="parallel_threshold must be an integer >= 1.",
                    remediation="Specify parallel_threshold >= 1.",
                )
            ]
        )
    if not isinstance(execution_mode, BatchExecutionMode):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="execution_mode",
                    message="execution_mode must be a BatchExecutionMode value.",
                    remediation="Use SEQUENTIAL, PROCESS_POOL, or AUTO.",
                )
            ]
        )

    seen_ids: set[str] = set()
    for idx, item in enumerate(items):
        if item.item_id in seen_ids:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"items[{idx}].item_id",
                        message=f"Duplicate batch item_id {item.item_id!r}.",
                        remediation="Assign a unique item_id per item.",
                    )
                ]
            )
        seen_ids.add(item.item_id)

    use_pool = (
        execution_mode == BatchExecutionMode.PROCESS_POOL
        or (execution_mode == BatchExecutionMode.AUTO and len(items) >= parallel_threshold)
    ) and workers > 1
    mode_used = BatchExecutionMode.PROCESS_POOL if use_pool else BatchExecutionMode.SEQUENTIAL
    effective_workers = workers if use_pool else 1

    work_items = [_serialize_item(idx, item) for idx, item in enumerate(items)]
    if use_pool:
        chunk_size = max(1, min(64, len(work_items) // (effective_workers * 4) or 1))
        mp_ctx = multiprocessing.get_context("spawn")
        with ProcessPoolExecutor(
            max_workers=effective_workers,
            mp_context=mp_ctx,
            initializer=_init_worker_decimal_context,
        ) as executor:
            raw_results = list(
                executor.map(_execute_serialized_item, work_items, chunksize=chunk_size)
            )
    else:
        raw_results = [_execute_serialized_item(work) for work in work_items]

    raw_results.sort(key=lambda r: r.input_index)
    ordered_items = tuple(_deserialize_result(raw) for raw in raw_results)
    succeeded = sum(1 for item in ordered_items if item.status == "SUCCEEDED")
    return BatchExecutionResult(
        batch_id=batch_id,
        execution_mode_requested=execution_mode,
        execution_mode_used=mode_used,
        workers=effective_workers,
        parallel_threshold=parallel_threshold,
        total_items=len(ordered_items),
        succeeded_count=succeeded,
        failed_count=len(ordered_items) - succeeded,
        items=ordered_items,
    )
