"""Immutable models and manifest validation for deterministic batch execution."""

from __future__ import annotations

from collections.abc import Mapping, MutableSet
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.enums import MarketDataType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata import MarketQualityPolicy
from indenture.numerics import DEFAULT_DECIMAL_POLICY, DecimalPolicy

DEFAULT_PARALLEL_THRESHOLD = 250
DEFAULT_MAX_WORKERS = 4
DEFAULT_STREAM_CHUNK_SIZE = 500
MAX_BATCH_WORKERS = 16
MAX_BATCH_ITEMS = 100_000


class BatchExecutionMode(StrEnum):
    """Execution mode for batch valuation orchestration."""

    SEQUENTIAL = "SEQUENTIAL"
    PROCESS_POOL = "PROCESS_POOL"
    AUTO = "AUTO"


def _copy_mapping_plain(raw: Mapping[object, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in raw.items():
        if isinstance(v, Mapping):
            out[str(k)] = _copy_mapping_plain(v)
        elif isinstance(v, list):
            out[str(k)] = [_copy_mapping_plain(el) if isinstance(el, Mapping) else el for el in v]
        else:
            out[str(k)] = v
    return out


@dataclass(frozen=True, slots=True)
class BatchItemSpec:
    """Typed single-item request submitted to the deterministic batch engine."""

    item_id: str
    termsheet: Mapping[str, Any]
    observations: tuple[Mapping[str, Any], ...]
    as_of: datetime | str
    quality_policy: MarketQualityPolicy | Mapping[str, Any]
    target_data_type: MarketDataType | None = None
    include_arsc: bool = False
    include_risk: bool = False
    emit_receipt: bool = True
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY


@dataclass(frozen=True, slots=True)
class InvalidBatchManifestItem:
    """Isolated invalid manifest entry captured without aborting sibling batch items."""

    item_id: str
    errors: tuple[dict[str, str | None], ...]


@dataclass(frozen=True, slots=True)
class BatchItemResult:
    """Deterministic outcome for one batch item (preserving input order)."""

    input_index: int
    item_id: str
    status: str  # "SUCCEEDED" | "FAILED"
    instrument_id: str | None
    dirty_price_per_100: Decimal | None
    clean_price_per_100: Decimal | None
    accrued_interest_per_100: Decimal | None
    receipt_calculation_hash: str | None
    receipt_dict: dict[str, Any] | None
    errors: tuple[dict[str, str | None], ...] = field(default_factory=tuple)

    def to_canonical_dict(self) -> dict[str, object]:
        """Serialize item outcome deterministically for batch outputs."""
        return {
            "accrued_interest_per_100": (
                canonical_output_decimal_str(self.accrued_interest_per_100)
                if self.accrued_interest_per_100 is not None
                else None
            ),
            "clean_price_per_100": (
                canonical_output_decimal_str(self.clean_price_per_100)
                if self.clean_price_per_100 is not None
                else None
            ),
            "dirty_price_per_100": (
                canonical_output_decimal_str(self.dirty_price_per_100)
                if self.dirty_price_per_100 is not None
                else None
            ),
            "errors": [dict(err) for err in self.errors],
            "input_index": self.input_index,
            "instrument_id": self.instrument_id,
            "item_id": self.item_id,
            "receipt": self.receipt_dict,
            "receipt_calculation_hash": self.receipt_calculation_hash,
            "status": self.status,
        }

    def to_lean_dict(self) -> dict[str, object]:
        """Serialize compact item outcome omitting full ~51 KB embedded receipts."""
        return {
            "accrued_interest_per_100": (
                canonical_output_decimal_str(self.accrued_interest_per_100)
                if self.accrued_interest_per_100 is not None
                else None
            ),
            "clean_price_per_100": (
                canonical_output_decimal_str(self.clean_price_per_100)
                if self.clean_price_per_100 is not None
                else None
            ),
            "dirty_price_per_100": (
                canonical_output_decimal_str(self.dirty_price_per_100)
                if self.dirty_price_per_100 is not None
                else None
            ),
            "errors": [dict(err) for err in self.errors],
            "input_index": self.input_index,
            "instrument_id": self.instrument_id,
            "item_id": self.item_id,
            "receipt_calculation_hash": self.receipt_calculation_hash,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class BatchExecutionResult:
    """Aggregate immutable result for a deterministic batch valuation run."""

    batch_id: str
    execution_mode_requested: BatchExecutionMode
    execution_mode_used: BatchExecutionMode
    workers: int
    parallel_threshold: int
    total_items: int
    succeeded_count: int
    failed_count: int
    items: tuple[BatchItemResult, ...]

    def to_canonical_dict(self) -> dict[str, object]:
        """Serialize aggregate summary and ordered item outcomes canonically."""
        return {
            "batch_id": self.batch_id,
            "execution_mode_requested": self.execution_mode_requested.value,
            "execution_mode_used": self.execution_mode_used.value,
            "failed_count": self.failed_count,
            "items": [item.to_canonical_dict() for item in self.items],
            "parallel_threshold": self.parallel_threshold,
            "succeeded_count": self.succeeded_count,
            "total_items": self.total_items,
            "workers": self.workers,
        }


def parse_aware_iso_timestamp(
    raw_as_of: str,
    *,
    field_path: str = "as_of",
) -> datetime:
    """Parse a strict timezone-aware ISO-8601 timestamp or raise IndentureError."""
    if not isinstance(raw_as_of, str) or not raw_as_of.strip():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path=field_path,
                    message=f"Explicit timezone-aware timestamp '{field_path}' is required.",
                    remediation="Supply a timezone-aware ISO-8601 timestamp (e.g. +00:00).",
                )
            ]
        )
    try:
        parsed = datetime.fromisoformat(raw_as_of.strip())
    except ValueError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=f"Invalid timestamp '{raw_as_of}': {exc}.",
                    remediation="Supply a timezone-aware ISO-8601 timestamp.",
                )
            ]
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=field_path,
                    message=(
                        f"Timestamp '{field_path}' must include explicit timezone offset "
                        "(e.g. +00:00)."
                    ),
                    remediation="Include timezone designator such as 'Z' or '+05:30'.",
                )
            ]
        )
    return parsed


def extract_observation_mappings(raw_market: object) -> tuple[Mapping[str, Any], ...]:
    """Normalize a single-snapshot dict or {'observations': [...]} wrapper."""
    if not isinstance(raw_market, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="market",
                    message="Market input must be a JSON object.",
                    remediation="Supply a market snapshot object or {'observations': [...]}.",
                )
            ]
        )
    if "observations" in raw_market:
        extra = set(raw_market.keys()) - {"observations"}
        if extra:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="market",
                        message=f"Unexpected wrapper keys with 'observations': {sorted(extra)}.",
                        remediation="Pass either a single snapshot or {'observations': [...]}.",
                    )
                ]
            )
        obs_list = raw_market["observations"]
        if not isinstance(obs_list, list) or not obs_list:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="market.observations",
                        message="'observations' must be a non-empty list of market quote objects.",
                        remediation="Provide one or more valid market quote objects.",
                    )
                ]
            )
        result: list[Mapping[str, Any]] = []
        for idx, entry in enumerate(obs_list):
            if not isinstance(entry, Mapping):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path=f"market.observations[{idx}]",
                            message="Each element in 'observations' must be a JSON object.",
                            remediation="Ensure each market observation is a JSON object.",
                        )
                    ]
                )
            result.append(dict(entry))
        return tuple(result)
    return (dict(raw_market),)


_REQUIRED_MANIFEST_KEYS = frozenset({"manifest_version", "batch_id", "items"})
_REQUIRED_ITEM_KEYS = frozenset({"item_id", "termsheet", "market", "as_of", "quality_policy"})
_OPTIONAL_ITEM_KEYS = frozenset(
    {"target_data_type", "include_arsc", "include_risk", "emit_receipt"}
)
_ALL_ITEM_KEYS = _REQUIRED_ITEM_KEYS | _OPTIONAL_ITEM_KEYS


def parse_batch_item_mapping(
    entry: object,
    *,
    idx: int,
    seen_ids: MutableSet[str] | None = None,
    field_prefix: str = "manifest.items",
) -> BatchItemSpec | InvalidBatchManifestItem:
    """Parse one batch item JSON mapping with strict structure and error isolation."""
    if not isinstance(entry, Mapping):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path=f"{field_prefix}[{idx}]",
                    message="Each batch item entry must be a JSON object.",
                    remediation="Ensure every item entry is a JSON object.",
                )
            ]
        )
    item_id_raw = entry.get("item_id")
    if not isinstance(item_id_raw, str) or not item_id_raw.strip():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path=f"{field_prefix}[{idx}].item_id",
                    message="Every batch item must define a unique non-empty string item_id.",
                    remediation="Assign a unique item_id string per item.",
                )
            ]
        )
    item_id = item_id_raw.strip()
    if seen_ids is not None:
        if item_id in seen_ids:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"{field_prefix}[{idx}].item_id",
                        message=f"Duplicate batch item_id {item_id!r}.",
                        remediation="Ensure every batch item has a unique item_id.",
                    )
                ]
            )
        seen_ids.add(item_id)

    try:
        missing_item = sorted(_REQUIRED_ITEM_KEYS - set(entry.keys()))
        extra_item = sorted(set(entry.keys()) - _ALL_ITEM_KEYS)
        if missing_item or extra_item:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=(
                            ErrorCode.MISSING_REQUIRED_TERM
                            if missing_item
                            else ErrorCode.INVALID_INPUT_TYPE
                        ),
                        field_path=f"{field_prefix}[{idx}]",
                        message=(
                            f"Item {item_id!r} keys invalid "
                            f"(missing={missing_item}, extra={extra_item})."
                        ),
                        remediation="Provide required batch item keys with no unknown fields.",
                    )
                ]
            )
        raw_ts = entry["termsheet"]
        if not isinstance(raw_ts, Mapping):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"{field_prefix}[{idx}].termsheet",
                        message="termsheet must be a JSON object.",
                        remediation="Supply a term-sheet JSON object.",
                    )
                ]
            )
        raw_pol = entry["quality_policy"]
        if not isinstance(raw_pol, Mapping):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"{field_prefix}[{idx}].quality_policy",
                        message="quality_policy must be an explicit policy JSON object.",
                        remediation="Supply an explicit MarketQualityPolicy JSON object.",
                    )
                ]
            )
        raw_as_of = entry["as_of"]
        if not isinstance(raw_as_of, str):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"{field_prefix}[{idx}].as_of",
                        message="as_of must be an ISO-8601 datetime string.",
                        remediation="Provide a timezone-aware ISO-8601 string.",
                    )
                ]
            )
        obs = extract_observation_mappings(entry["market"])

        target_raw = entry.get("target_data_type")
        target_dtype: MarketDataType | None = None
        if target_raw is not None:
            if not isinstance(target_raw, str):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path=f"{field_prefix}[{idx}].target_data_type",
                            message="target_data_type must be a MarketDataType string or null.",
                            remediation="Supply YIELD, CLEAN_PRICE, DIRTY_PRICE, or null.",
                        )
                    ]
                )
            try:
                target_dtype = MarketDataType(target_raw)
            except ValueError as exc:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path=f"{field_prefix}[{idx}].target_data_type",
                            message=f"Unsupported target_data_type {target_raw!r}.",
                            remediation="Use a valid MarketDataType enum value.",
                        )
                    ]
                ) from exc

        def _opt_flag(key: str, default: bool, row: Mapping[object, Any], row_idx: int) -> bool:
            val = row.get(key, default)
            if not isinstance(val, bool):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path=f"{field_prefix}[{row_idx}].{key}",
                            message=f"Field '{key}' must be a boolean.",
                            remediation=f"Set '{key}' to true or false.",
                        )
                    ]
                )
            return val

        return BatchItemSpec(
            item_id=item_id,
            termsheet=MappingProxyType(_copy_mapping_plain(raw_ts)),
            observations=obs,
            as_of=raw_as_of,
            quality_policy=_copy_mapping_plain(raw_pol),
            target_data_type=target_dtype,
            include_arsc=_opt_flag("include_arsc", False, entry, idx),
            include_risk=_opt_flag("include_risk", False, entry, idx),
            emit_receipt=_opt_flag("emit_receipt", True, entry, idx),
        )
    except IndentureError as exc:
        return InvalidBatchManifestItem(
            item_id=item_id,
            errors=tuple(detail.to_dict() for detail in exc.details),
        )


def parse_batch_manifest_mapping(
    raw: Mapping[str, object],
) -> tuple[str, tuple[BatchItemSpec | InvalidBatchManifestItem, ...]]:
    """Parse a JSON batch manifest with strict top-level checks and per-item isolation."""
    missing = sorted(_REQUIRED_MANIFEST_KEYS - set(raw.keys()))
    extra = sorted(set(raw.keys()) - _REQUIRED_MANIFEST_KEYS)
    if missing or extra:
        raise IndentureError(
            [
                ErrorDetail(
                    code=(
                        ErrorCode.MISSING_REQUIRED_TERM if missing else ErrorCode.INVALID_INPUT_TYPE
                    ),
                    field_path="manifest",
                    message=(
                        f"Batch manifest keys must be exact (missing={missing}, extra={extra})."
                    ),
                    remediation="Supply manifest_version, batch_id, and items cleanly.",
                )
            ]
        )
    if raw["manifest_version"] != "1.0":
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.UNSUPPORTED_REPLAY_VERSION,
                    field_path="manifest.manifest_version",
                    message=f"Unsupported batch manifest_version {raw['manifest_version']!r}.",
                    remediation="Set manifest_version to '1.0'.",
                )
            ]
        )
    batch_id = raw["batch_id"]
    if not isinstance(batch_id, str) or not batch_id.strip():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="manifest.batch_id",
                    message="batch_id must be a non-empty string.",
                    remediation="Supply an explicit non-empty batch_id string.",
                )
            ]
        )
    raw_items = raw["items"]
    if not isinstance(raw_items, list) or not raw_items:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="manifest.items",
                    message="manifest.items must be a non-empty list.",
                    remediation="Include at least one batch item entry.",
                )
            ]
        )
    if len(raw_items) > MAX_BATCH_ITEMS:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="manifest.items",
                    message=f"Batch item count {len(raw_items)} exceeds limit ({MAX_BATCH_ITEMS}).",
                    remediation=f"Split batch into <= {MAX_BATCH_ITEMS} items per manifest.",
                )
            ]
        )

    seen_ids: set[str] = set()
    parsed = [
        parse_batch_item_mapping(entry, idx=idx, seen_ids=seen_ids)
        for idx, entry in enumerate(raw_items)
    ]
    return batch_id.strip(), tuple(parsed)
