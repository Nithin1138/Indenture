"""Bounded synchronous HTTP batch orchestration adapter."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from typing import Any

from indenture.api.dependencies import MAX_HTTP_BATCH_ITEMS
from indenture.batch import (
    DEFAULT_PARALLEL_THRESHOLD,
    BatchExecutionMode,
    parse_batch_manifest_mapping,
    run_batch_valuations,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_API_BATCH_SEMAPHORE = threading.BoundedSemaphore(2)


class HttpBatchLimitExceededError(Exception):
    """Raised when a synchronous HTTP batch request exceeds MAX_HTTP_BATCH_ITEMS."""

    def __init__(self, item_count: int) -> None:
        self.item_count = item_count
        super().__init__(
            f"HTTP batch size ({item_count}) exceeds synchronous limit {MAX_HTTP_BATCH_ITEMS}."
        )


def run_http_batch(raw_payload: Mapping[str, Any]) -> dict[str, Any]:
    """Parse strict batch manifest, enforce HTTP ceiling, and execute deterministic batch."""
    raw_items = raw_payload.get("items")
    if isinstance(raw_items, list) and len(raw_items) > MAX_HTTP_BATCH_ITEMS:
        raise HttpBatchLimitExceededError(len(raw_items))

    mode_raw = raw_payload.get("execution_mode", BatchExecutionMode.AUTO.value)
    if not isinstance(mode_raw, str):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="execution_mode",
                    message="execution_mode must be AUTO, SEQUENTIAL, or PROCESS_POOL.",
                    remediation="Select a valid BatchExecutionMode string.",
                )
            ]
        )
    try:
        mode = BatchExecutionMode(mode_raw)
    except ValueError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="execution_mode",
                    message=f"Unsupported execution_mode '{mode_raw}'.",
                    remediation="Select AUTO, SEQUENTIAL, or PROCESS_POOL.",
                )
            ]
        ) from exc

    workers = raw_payload.get("workers", 4)
    parallel_threshold = raw_payload.get("parallel_threshold", DEFAULT_PARALLEL_THRESHOLD)
    if (
        isinstance(workers, bool)
        or not isinstance(workers, int)
        or isinstance(parallel_threshold, bool)
        or not isinstance(parallel_threshold, int)
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="workers",
                    message="workers and parallel_threshold must be strict integers.",
                    remediation="Supply integer workers (1..16) and parallel_threshold (>= 1).",
                )
            ]
        )

    batch_id, items = parse_batch_manifest_mapping(
        {
            "manifest_version": raw_payload.get("manifest_version"),
            "batch_id": raw_payload.get("batch_id"),
            "items": raw_items,
        }
    )
    with _API_BATCH_SEMAPHORE:
        result = run_batch_valuations(
            items,
            batch_id=batch_id,
            execution_mode=mode,
            workers=workers,
            parallel_threshold=parallel_threshold,
        )
    out = dict(result.to_canonical_dict())
    out["http_sync_max_items"] = MAX_HTTP_BATCH_ITEMS
    return out
