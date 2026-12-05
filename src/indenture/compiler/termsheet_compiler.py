"""Canonical bond contract compiler, semantic validation, and fingerprinting."""

from __future__ import annotations

import calendar
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from indenture.domain.contract import (
    CanonicalBondContract,
    QuoteSpec,
    ScheduleSpec,
    SettlementSpec,
    YieldConventionSpec,
)
from indenture.domain.decimals import canonical_decimal_str, safe_value_preview
from indenture.domain.enums import (
    DayCountConvention,
    DiscountDateBasis,
    GenerationDirection,
    InstrumentType,
    StubRule,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.provenance.models import ContractProvenance, FieldProvenance
from indenture.schema.common import translate_pydantic_error
from indenture.schema.termsheet import TermSheetInput

_SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0"})
_SUPPORTED_COUPON_FREQUENCIES = frozenset({1, 2, 4, 12})
_ROLL_DAY_RE = re.compile(r"^DAY_([0-9]{1,2})$", re.ASCII)


@dataclass(frozen=True, slots=True)
class CompiledContractResult:
    """Result of compiling a validated term sheet into canonical form."""

    contract: CanonicalBondContract
    convention_fingerprint: str
    provenance: ContractProvenance
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BatchItemOutcome:
    """Per-item outcome preserving order and isolating errors during batch compilation."""

    index: int
    ok: bool
    result: CompiledContractResult | None = None
    error: IndentureError | None = None


@dataclass(frozen=True, slots=True)
class BatchCompileResult:
    """Aggregate result of compiling a batch of term sheets."""

    items: tuple[BatchItemOutcome, ...]
    success_count: int
    failure_count: int


def _normalize_roll_convention(raw_roll: str) -> str:
    upper = raw_roll.strip().upper()
    if upper == "EOM":
        return "EOM"
    match = _ROLL_DAY_RE.match(upper)
    if match:
        day = int(match.group(1))
        if 1 <= day <= 31:
            return f"DAY_{day:02d}"
    raise IndentureError(
        [
            ErrorDetail(
                code=ErrorCode.UNSUPPORTED_CONVENTION,
                field_path="schedule.roll_convention",
                message=f"Unsupported roll convention {safe_value_preview(raw_roll)}.",
                remediation="Use 'EOM' or 'DAY_01' through 'DAY_31'.",
                value_preview=safe_value_preview(raw_roll),
            )
        ]
    )


def _is_last_day_of_month(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def compute_convention_fingerprint(contract: CanonicalBondContract) -> str:
    """Compute SHA-256 fingerprint over canonical normalized contract and convention fields."""
    canonical_json = json.dumps(
        contract.to_canonical_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    digest = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def _collect_semantic_errors(parsed: TermSheetInput) -> list[ErrorDetail]:
    errors: list[ErrorDetail] = []

    if "schema_version" in parsed.model_fields_set and parsed.schema_version is None:
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_INPUT_TYPE,
                field_path="schema_version",
                message="schema_version cannot be null when provided.",
                remediation="Use supported schema_version '1.0' or omit schema_version.",
                value_preview="null",
            )
        )
    elif (
        parsed.schema_version is not None
        and parsed.schema_version not in _SUPPORTED_SCHEMA_VERSIONS
    ):
        errors.append(
            ErrorDetail(
                code=ErrorCode.UNSUPPORTED_CONVENTION,
                field_path="schema_version",
                message=(
                    f"Unsupported term-sheet schema version "
                    f"{safe_value_preview(parsed.schema_version)}."
                ),
                remediation="Use supported schema_version '1.0'.",
                value_preview=safe_value_preview(parsed.schema_version),
            )
        )

    if "provenance" in parsed.model_fields_set and parsed.provenance is None:
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_INPUT_TYPE,
                field_path="provenance",
                message="provenance cannot be null when provided.",
                remediation="Provide a provenance object or omit provenance.",
                value_preview="null",
            )
        )

    if parsed.face_value_per_unit <= Decimal("0"):
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_INPUT_TYPE,
                field_path="face_value_per_unit",
                message="face_value_per_unit must be strictly positive (> 0).",
                remediation="Provide a positive face value per unit (e.g., '100.00').",
                value_preview=canonical_decimal_str(parsed.face_value_per_unit),
            )
        )

    if parsed.coupon_rate < Decimal("0"):
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_INPUT_TYPE,
                field_path="coupon_rate",
                message="coupon_rate cannot be negative.",
                remediation="Provide a non-negative decimal coupon rate (e.g., '0.0725').",
                value_preview=canonical_decimal_str(parsed.coupon_rate),
            )
        )

    if parsed.quote.tick <= Decimal("0"):
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_INPUT_TYPE,
                field_path="quote.tick",
                message="quote.tick must be strictly positive (> 0).",
                remediation="Provide a positive quote tick increment (e.g., '0.0001').",
                value_preview=canonical_decimal_str(parsed.quote.tick),
            )
        )

    # Instrument-specific coupon, stub, and frequency checks
    if parsed.instrument_type == InstrumentType.ZERO_COUPON:
        if parsed.coupon_rate != Decimal("0"):
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="coupon_rate",
                    message="ZERO_COUPON instrument must have coupon_rate == '0'.",
                    remediation="Set coupon_rate to '0' or use FIXED_RATE_BULLET.",
                    value_preview=canonical_decimal_str(parsed.coupon_rate),
                )
            )
        if parsed.coupon_frequency_per_year is not None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="coupon_frequency_per_year",
                    message="ZERO_COUPON instrument must set coupon_frequency_per_year to null.",
                    remediation="Set coupon_frequency_per_year to null for zero-coupon bonds.",
                    value_preview=safe_value_preview(parsed.coupon_frequency_per_year),
                )
            )
        if parsed.first_coupon_date is not None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="first_coupon_date",
                    message="ZERO_COUPON instrument cannot specify first_coupon_date.",
                    remediation="Set first_coupon_date to null for zero-coupon bonds.",
                    value_preview=parsed.first_coupon_date.isoformat(),
                )
            )
        if parsed.last_coupon_date is not None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="last_coupon_date",
                    message="ZERO_COUPON instrument cannot specify last_coupon_date.",
                    remediation="Set last_coupon_date to null for zero-coupon bonds.",
                    value_preview=parsed.last_coupon_date.isoformat(),
                )
            )
        if parsed.schedule.stub_rule != StubRule.NONE:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.stub_rule",
                    message="ZERO_COUPON instrument requires schedule.stub_rule == 'NONE'.",
                    remediation="Set stub_rule to 'NONE' for zero-coupon bonds.",
                    value_preview=parsed.schedule.stub_rule.value,
                )
            )
        if parsed.accrual_day_count == DayCountConvention.ACT_ACT_ICMA:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="accrual_day_count",
                    message=(
                        "ACT_ACT_ICMA is disallowed on ZERO_COUPON bonds without an explicit "
                        "notional reference frequency and schedule."
                    ),
                    remediation=(
                        "Use a period-independent day count such as ACT_365F or ACT_ACT_ISDA."
                    ),
                    value_preview=parsed.accrual_day_count.value,
                )
            )
        if parsed.yield_convention.time_basis == DayCountConvention.ACT_ACT_ICMA:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="yield_convention.time_basis",
                    message="ACT_ACT_ICMA yield time basis requires coupon schedule periods.",
                    remediation="Use a period-independent yield time_basis for zero-coupon bonds.",
                    value_preview=parsed.yield_convention.time_basis.value,
                )
            )
    else:
        if parsed.coupon_frequency_per_year is None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="coupon_frequency_per_year",
                    message="FIXED_RATE_BULLET requires coupon_frequency_per_year.",
                    remediation="Specify 1, 2, 4, or 12 for coupon_frequency_per_year.",
                )
            )
        elif parsed.coupon_frequency_per_year not in _SUPPORTED_COUPON_FREQUENCIES:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="coupon_frequency_per_year",
                    message=(f"Unsupported coupon frequency {parsed.coupon_frequency_per_year}."),
                    remediation="Use a supported frequency in {1, 2, 4, 12}.",
                    value_preview=safe_value_preview(parsed.coupon_frequency_per_year),
                )
            )
        elif (
            parsed.yield_convention.time_basis == DayCountConvention.ACT_ACT_ICMA
            and parsed.yield_convention.compounding_frequency_per_year
            != parsed.coupon_frequency_per_year
        ):
            errors.append(
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                    field_path="yield_convention.time_basis",
                    message=(
                        "ACT_ACT_ICMA yield time_basis requires compounding_frequency_per_year "
                        "to match coupon_frequency_per_year."
                    ),
                    remediation=(
                        "Align compounding_frequency_per_year with coupon_frequency_per_year."
                    ),
                    value_preview=safe_value_preview(
                        parsed.yield_convention.compounding_frequency_per_year
                    ),
                )
            )

    if parsed.yield_convention.compounding_frequency_per_year not in _SUPPORTED_COUPON_FREQUENCIES:
        errors.append(
            ErrorDetail(
                code=ErrorCode.UNSUPPORTED_CONVENTION,
                field_path="yield_convention.compounding_frequency_per_year",
                message=(
                    f"Unsupported compounding frequency "
                    f"{parsed.yield_convention.compounding_frequency_per_year}."
                ),
                remediation="Use a supported compounding frequency in {1, 2, 4, 12}.",
                value_preview=safe_value_preview(
                    parsed.yield_convention.compounding_frequency_per_year
                ),
            )
        )

    # Date ordering checks
    if parsed.accrual_start_date >= parsed.maturity_date:
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_DATE_ORDER,
                field_path="accrual_start_date",
                message="accrual_start_date must be strictly earlier than maturity_date.",
                remediation="Ensure accrual_start_date < maturity_date.",
                value_preview=parsed.accrual_start_date.isoformat(),
            )
        )
    elif (parsed.maturity_date - parsed.accrual_start_date).days > 73_050:
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_DATE_ORDER,
                field_path="maturity_date",
                message=(
                    "Bond tenor exceeds 200-year maximum supported bound "
                    "(73,050 days / 2,400 monthly periods)."
                ),
                remediation="Supply a maturity_date within 200 years of accrual_start_date.",
                value_preview=parsed.maturity_date.isoformat(),
            )
        )
    if parsed.issue_date > parsed.maturity_date:
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_DATE_ORDER,
                field_path="issue_date",
                message="issue_date cannot be later than maturity_date.",
                remediation="Ensure issue_date <= maturity_date.",
                value_preview=parsed.issue_date.isoformat(),
            )
        )
    if parsed.first_coupon_date is not None and not (
        parsed.accrual_start_date < parsed.first_coupon_date <= parsed.maturity_date
    ):
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_DATE_ORDER,
                field_path="first_coupon_date",
                message=(
                    "first_coupon_date must satisfy "
                    "accrual_start_date < first_coupon_date <= maturity_date."
                ),
                remediation=(
                    "Correct first_coupon_date relative to accrual_start_date and maturity_date."
                ),
                value_preview=parsed.first_coupon_date.isoformat(),
            )
        )
    if parsed.last_coupon_date is not None and not (
        parsed.accrual_start_date < parsed.last_coupon_date < parsed.maturity_date
    ):
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_DATE_ORDER,
                field_path="last_coupon_date",
                message=(
                    "last_coupon_date must satisfy "
                    "accrual_start_date < last_coupon_date < maturity_date."
                ),
                remediation=(
                    "Correct last_coupon_date relative to accrual_start_date and maturity_date."
                ),
                value_preview=parsed.last_coupon_date.isoformat(),
            )
        )
    if (
        parsed.first_coupon_date is not None
        and parsed.last_coupon_date is not None
        and parsed.first_coupon_date > parsed.last_coupon_date
    ):
        errors.append(
            ErrorDetail(
                code=ErrorCode.INVALID_DATE_ORDER,
                field_path="first_coupon_date",
                message="first_coupon_date cannot be later than last_coupon_date.",
                remediation="Ensure first_coupon_date <= last_coupon_date.",
                value_preview=parsed.first_coupon_date.isoformat(),
            )
        )

    # Schedule EOM, roll anchor, and direction/stub consistency
    anchor = (
        parsed.maturity_date
        if parsed.schedule.generation_direction == GenerationDirection.BACKWARD
        else parsed.accrual_start_date
    )
    roll_norm: str | None = None
    try:
        roll_norm = _normalize_roll_convention(parsed.schedule.roll_convention)
        if roll_norm == "EOM" and not parsed.schedule.end_of_month:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="schedule.end_of_month",
                    message="roll_convention='EOM' requires end_of_month=true.",
                    remediation="Set end_of_month=true or use a DAY_DD roll_convention.",
                    value_preview=repr(parsed.schedule.end_of_month),
                )
            )
    except IndentureError as exc:
        errors.extend(exc.details)

    if parsed.schedule.end_of_month:
        if not _is_last_day_of_month(anchor):
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_EOM_ANCHOR,
                    field_path="schedule.end_of_month",
                    message=(
                        f"end_of_month=true requires schedule anchor {anchor.isoformat()} "
                        "to be the last day of its month."
                    ),
                    remediation="Set end_of_month=false or align the anchor date to month-end.",
                    value_preview=anchor.isoformat(),
                )
            )
        elif roll_norm is not None and roll_norm not in {"EOM", "DAY_31"}:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_CONVENTION,
                    field_path="schedule.roll_convention",
                    message=(
                        f"roll_convention={roll_norm!r} conflicts with end_of_month=true "
                        f"on anchor {anchor.isoformat()}."
                    ),
                    remediation="Use roll_convention='EOM' when end_of_month=true.",
                    value_preview=roll_norm,
                )
            )
    elif roll_norm is not None and roll_norm.startswith("DAY_"):
        roll_day = int(roll_norm[4:])
        expected_day = min(roll_day, calendar.monthrange(anchor.year, anchor.month)[1])
        if expected_day != anchor.day:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.roll_convention",
                    message=(
                        f"roll_convention={roll_norm!r} does not match schedule anchor "
                        f"{anchor.isoformat()}."
                    ),
                    remediation="Align roll_convention with the regular schedule anchor day.",
                    value_preview=roll_norm,
                )
            )

    if parsed.schedule.generation_direction == GenerationDirection.BACKWARD:
        if parsed.schedule.stub_rule in {StubRule.SHORT_FINAL, StubRule.LONG_FINAL}:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.stub_rule",
                    message=(
                        f"stub_rule={parsed.schedule.stub_rule.value} requires FORWARD generation."
                    ),
                    remediation=(
                        "Use SHORT_INITIAL/LONG_INITIAL/NONE with BACKWARD, or switch to FORWARD."
                    ),
                    value_preview=parsed.schedule.stub_rule.value,
                )
            )
        if (
            parsed.schedule.stub_rule in {StubRule.SHORT_INITIAL, StubRule.LONG_INITIAL}
            and parsed.last_coupon_date is not None
        ):
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="last_coupon_date",
                    message="Initial-stub BACKWARD schedules cannot specify last_coupon_date.",
                    remediation="Set last_coupon_date to null for initial-stub schedules.",
                    value_preview=parsed.last_coupon_date.isoformat(),
                )
            )
    elif parsed.schedule.generation_direction == GenerationDirection.FORWARD:
        if parsed.schedule.stub_rule in {StubRule.SHORT_INITIAL, StubRule.LONG_INITIAL}:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="schedule.stub_rule",
                    message=(
                        f"stub_rule={parsed.schedule.stub_rule.value} requires BACKWARD generation."
                    ),
                    remediation=(
                        "Use SHORT_FINAL/LONG_FINAL/NONE with FORWARD, or switch to BACKWARD."
                    ),
                    value_preview=parsed.schedule.stub_rule.value,
                )
            )
        if (
            parsed.schedule.stub_rule in {StubRule.SHORT_FINAL, StubRule.LONG_FINAL}
            and parsed.first_coupon_date is not None
        ):
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_SCHEDULE_STUB,
                    field_path="first_coupon_date",
                    message="Final-stub FORWARD schedules cannot specify first_coupon_date.",
                    remediation="Set first_coupon_date to null for final-stub schedules.",
                    value_preview=parsed.first_coupon_date.isoformat(),
                )
            )

    # Settlement mutually exclusive and date-order checks
    has_direct = parsed.settlement.settlement_date is not None
    has_lag = parsed.settlement.settlement_lag_business_days is not None
    if has_direct and has_lag:
        errors.append(
            ErrorDetail(
                code=ErrorCode.AMBIGUOUS_SETTLEMENT,
                field_path="settlement",
                message="settlement_date and settlement_lag_business_days are mutually exclusive.",
                remediation=(
                    "Provide either settlement_date or settlement_lag_business_days, not both."
                ),
            )
        )
    elif not has_direct and not has_lag:
        errors.append(
            ErrorDetail(
                code=ErrorCode.MISSING_REQUIRED_TERM,
                field_path="settlement",
                message="Either settlement_date or settlement_lag_business_days must be provided.",
                remediation="Supply settlement_date or trade_date + settlement_lag_business_days.",
            )
        )
    elif has_direct and parsed.settlement.settlement_date is not None:
        if parsed.settlement.settlement_calendar_id is not None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.AMBIGUOUS_SETTLEMENT,
                    field_path="settlement.settlement_calendar_id",
                    message="settlement_calendar_id is unused when direct settlement_date is set.",
                    remediation="Set settlement_calendar_id to null with direct settlement_date.",
                    value_preview=parsed.settlement.settlement_calendar_id,
                )
            )
        settle_dt = parsed.settlement.settlement_date
        if settle_dt < parsed.accrual_start_date:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="settlement.settlement_date",
                    message="settlement_date cannot precede accrual_start_date.",
                    remediation="Ensure settlement_date >= accrual_start_date.",
                    value_preview=settle_dt.isoformat(),
                )
            )
        elif settle_dt >= parsed.maturity_date:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.MATURED_INSTRUMENT,
                    field_path="settlement.settlement_date",
                    message="settlement_date must be strictly earlier than maturity_date.",
                    remediation="Ensure settlement_date < maturity_date.",
                    value_preview=settle_dt.isoformat(),
                )
            )
        if parsed.settlement.trade_date is not None and parsed.settlement.trade_date > settle_dt:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.INVALID_DATE_ORDER,
                    field_path="settlement.trade_date",
                    message="trade_date cannot be later than settlement_date.",
                    remediation="Ensure trade_date <= settlement_date.",
                    value_preview=parsed.settlement.trade_date.isoformat(),
                )
            )
    elif has_lag:
        if parsed.settlement.trade_date is None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="settlement.trade_date",
                    message="Lag-based settlement requires trade_date.",
                    remediation=(
                        "Supply settlement.trade_date when using settlement_lag_business_days."
                    ),
                )
            )
        if parsed.settlement.settlement_calendar_id is None:
            errors.append(
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="settlement.settlement_calendar_id",
                    message="Lag-based settlement requires explicit settlement_calendar_id.",
                    remediation="Supply settlement.settlement_calendar_id explicitly.",
                )
            )

    if (
        parsed.yield_convention.time_basis == DayCountConvention.ACT_ACT_ICMA
        and parsed.yield_convention.discount_date_basis == DiscountDateBasis.ADJUSTED_PAYMENT_DATE
    ):
        errors.append(
            ErrorDetail(
                code=ErrorCode.UNSUPPORTED_CONVENTION,
                field_path="yield_convention.discount_date_basis",
                message=(
                    "ACT_ACT_ICMA yield discounting requires UNADJUSTED_ACCRUAL_DATE "
                    "and cannot use ADJUSTED_PAYMENT_DATE."
                ),
                remediation="Use UNADJUSTED_ACCRUAL_DATE or omit discount_date_basis.",
                value_preview=parsed.yield_convention.discount_date_basis.value,
            )
        )

    return errors


def _build_provenance(
    parsed: TermSheetInput,
    contract: CanonicalBondContract,
) -> ContractProvenance:
    if parsed.provenance is not None:
        source_kind = parsed.provenance.term_sheet_source
        source_ref = parsed.provenance.source_reference
    else:
        source_kind = "EXTERNAL_INPUT"
        source_ref = "OMITTED_PROVENANCE"
    raw_entries: list[tuple[str, str | None]] = [
        ("schema_version", contract.schema_version),
        ("instrument_id", contract.instrument_id),
        ("instrument_type", contract.instrument_type.value),
        ("currency", contract.currency),
        ("face_value_per_unit", canonical_decimal_str(contract.face_value_per_unit)),
        ("coupon_rate", canonical_decimal_str(contract.coupon_rate)),
        (
            "coupon_frequency_per_year",
            str(contract.coupon_frequency_per_year)
            if contract.coupon_frequency_per_year is not None
            else None,
        ),
        ("issue_date", contract.issue_date.isoformat()),
        ("accrual_start_date", contract.accrual_start_date.isoformat()),
        (
            "first_coupon_date",
            contract.first_coupon_date.isoformat()
            if contract.first_coupon_date is not None
            else None,
        ),
        (
            "last_coupon_date",
            contract.last_coupon_date.isoformat()
            if contract.last_coupon_date is not None
            else None,
        ),
        ("maturity_date", contract.maturity_date.isoformat()),
        ("schedule.generation_direction", contract.schedule.generation_direction.value),
        ("schedule.roll_convention", contract.schedule.roll_convention),
        ("schedule.end_of_month", str(contract.schedule.end_of_month).lower()),
        ("schedule.stub_rule", contract.schedule.stub_rule.value),
        ("schedule.business_day_convention", contract.schedule.business_day_convention.value),
        ("schedule.calendar_id", contract.schedule.calendar_id),
        ("schedule.calendar_version", contract.schedule.calendar_version),
        ("accrual_day_count", contract.accrual_day_count.value),
        (
            "settlement.trade_date",
            contract.settlement.trade_date.isoformat()
            if contract.settlement.trade_date is not None
            else None,
        ),
        (
            "settlement.settlement_date",
            contract.settlement.settlement_date.isoformat()
            if contract.settlement.settlement_date is not None
            else None,
        ),
        (
            "settlement.settlement_lag_business_days",
            str(contract.settlement.settlement_lag_business_days)
            if contract.settlement.settlement_lag_business_days is not None
            else None,
        ),
        ("settlement.settlement_calendar_id", contract.settlement.settlement_calendar_id),
        ("yield_convention.method", contract.yield_convention.method.value),
        (
            "yield_convention.compounding_frequency_per_year",
            str(contract.yield_convention.compounding_frequency_per_year),
        ),
        ("yield_convention.time_basis", contract.yield_convention.time_basis.value),
        ("quote.basis", contract.quote.basis.value),
        ("quote.tick", canonical_decimal_str(contract.quote.tick)),
        ("quote.rounding_mode", contract.quote.rounding_mode.value),
    ]
    field_sources = {
        path: FieldProvenance(path, raw_val, source_kind) for path, raw_val in raw_entries
    }
    return ContractProvenance(
        term_sheet_source=source_kind,
        source_reference=source_ref,
        field_sources=field_sources,
    )


def compile_term_sheet(raw: Mapping[str, Any]) -> CompiledContractResult:
    """Validate and compile a raw term-sheet mapping into a canonical immutable contract."""
    try:
        parsed = TermSheetInput.model_validate(raw)
    except ValidationError as exc:
        raise translate_pydantic_error(exc) from exc
    except RecursionError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="<root>",
                    message="Input structure exceeds maximum supported nesting depth.",
                    remediation="Flatten nested structures to conform to the term-sheet schema.",
                )
            ]
        ) from exc

    semantic_errors = _collect_semantic_errors(parsed)
    if semantic_errors:
        raise IndentureError(semantic_errors)

    warnings: list[str] = []
    if parsed.schema_version is None:
        resolved_schema_version = "1.0"
        warnings.append("schema_version omitted; defaulted to '1.0'.")
    else:
        resolved_schema_version = parsed.schema_version
    if parsed.provenance is None:
        warnings.append("provenance omitted; defaulted to EXTERNAL_INPUT / OMITTED_PROVENANCE.")

    roll_norm = (
        "EOM"
        if parsed.schedule.end_of_month
        else _normalize_roll_convention(parsed.schedule.roll_convention)
    )
    inline_holidays = (
        tuple(sorted(set(parsed.schedule.holidays)))
        if parsed.schedule.holidays is not None
        else None
    )

    contract = CanonicalBondContract(
        schema_version=resolved_schema_version,
        instrument_id=parsed.instrument_id,
        instrument_type=parsed.instrument_type,
        currency=parsed.currency,
        face_value_per_unit=Decimal(canonical_decimal_str(parsed.face_value_per_unit)),
        coupon_rate=Decimal(canonical_decimal_str(parsed.coupon_rate)),
        coupon_frequency_per_year=parsed.coupon_frequency_per_year,
        issue_date=parsed.issue_date,
        accrual_start_date=parsed.accrual_start_date,
        first_coupon_date=parsed.first_coupon_date,
        last_coupon_date=parsed.last_coupon_date,
        maturity_date=parsed.maturity_date,
        schedule=ScheduleSpec(
            generation_direction=parsed.schedule.generation_direction,
            roll_convention=roll_norm,
            end_of_month=parsed.schedule.end_of_month,
            stub_rule=parsed.schedule.stub_rule,
            business_day_convention=parsed.schedule.business_day_convention,
            calendar_id=parsed.schedule.calendar_id,
            calendar_version=parsed.schedule.calendar_version,
            holidays=inline_holidays,
        ),
        accrual_day_count=parsed.accrual_day_count,
        settlement=SettlementSpec(
            trade_date=parsed.settlement.trade_date,
            settlement_date=parsed.settlement.settlement_date,
            settlement_lag_business_days=parsed.settlement.settlement_lag_business_days,
            settlement_calendar_id=parsed.settlement.settlement_calendar_id,
        ),
        yield_convention=YieldConventionSpec(
            method=parsed.yield_convention.method,
            compounding_frequency_per_year=parsed.yield_convention.compounding_frequency_per_year,
            time_basis=parsed.yield_convention.time_basis,
            discount_date_basis=parsed.yield_convention.discount_date_basis,
        ),
        quote=QuoteSpec(
            basis=parsed.quote.basis,
            tick=Decimal(canonical_decimal_str(parsed.quote.tick)),
            rounding_mode=parsed.quote.rounding_mode,
        ),
    )

    fingerprint = compute_convention_fingerprint(contract)
    provenance = _build_provenance(parsed, contract)
    return CompiledContractResult(
        contract=contract,
        convention_fingerprint=fingerprint,
        provenance=provenance,
        warnings=tuple(warnings),
    )


def compile_term_sheet_batch(
    raw_items: Sequence[Mapping[str, Any]],
) -> BatchCompileResult:
    """Compile a sequence of term sheets sequentially while isolating item-level errors."""
    outcomes: list[BatchItemOutcome] = []
    success_count = 0
    failure_count = 0

    for idx, item in enumerate(raw_items):
        try:
            compiled = compile_term_sheet(item)
            outcomes.append(BatchItemOutcome(index=idx, ok=True, result=compiled))
            success_count += 1
        except IndentureError as exc:
            outcomes.append(BatchItemOutcome(index=idx, ok=False, error=exc))
            failure_count += 1

    return BatchCompileResult(
        items=tuple(outcomes),
        success_count=success_count,
        failure_count=failure_count,
    )
