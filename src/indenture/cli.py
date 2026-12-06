"""Command-line entrypoint for Indenture."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TextIO

from indenture import PROJECT_STATUS, __version__
from indenture.batch import (
    DEFAULT_PARALLEL_THRESHOLD,
    DEFAULT_STREAM_CHUNK_SIZE,
    MAX_BATCH_ITEMS,
    BatchExecutionMode,
    BatchItemResult,
    BatchItemSpec,
    DiskBackedItemIdIndex,
    InvalidBatchManifestItem,
    iter_batch_chunk_valuations,
    parse_batch_item_mapping,
    parse_batch_manifest_mapping,
    run_batch_valuations,
)
from indenture.benchmark import (
    benchmark_to_canonical_dict,
    render_benchmark_markdown,
    run_benchmark_suite,
    run_multi_worker_api_benchmark,
)
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import resolve_contract_calendars
from indenture.demand import (
    build_orderbook_demand_curve,
    clear_order_book_auction,
    estimate_log_log_elasticity,
    estimate_two_point_arc_elasticity,
)
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.domain.enums import MarketDataType, ReplayOutcome
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.evaluation import run_evaluation_showcase
from indenture.json_boundary import decode_strict_json_object_bytes
from indenture.marketdata import (
    DEFAULT_QUOTE_UNIT_COMPATIBILITY,
    DataTypeRulePolicy,
    MarketQualityPolicy,
    build_validated_snapshot,
    parse_quality_policy_mapping,
)
from indenture.pricing import value_bond_from_snapshot
from indenture.receipts import build_valuation_receipt
from indenture.replay import verify_and_replay_receipt
from indenture.research import (
    render_markdown_report,
    run_all_research_experiments,
    suite_to_canonical_dict,
)
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule
from indenture.schema import (
    MarketSnapshotInput,
    parse_market_snapshot,
    parse_observed_demand,
    parse_orderbook_demand,
)

_MAX_INPUT_BYTES = 5 * 1024 * 1024  # 5 MiB input cap for single-document JSON files
_MAX_NDJSON_BYTES = 512 * 1024 * 1024  # 512 MiB bounded cap for streamed NDJSON batches
_MAX_NDJSON_LINE_BYTES = 256 * 1024  # 256 KiB per-line JSON limit
_SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$", re.ASCII)


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level Indenture CLI parser."""
    parser = argparse.ArgumentParser(
        prog="indenture",
        allow_abbrev=False,
        description=(
            "Indenture: deterministic, convention-aware bond valuation "
            "and demand-elasticity research system."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser(
        "status",
        help="Report package version, Python runtime compatibility, and implementation status.",
    )
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate and compile a term-sheet JSON file into a canonical bond contract.",
    )
    validate_parser.add_argument(
        "--termsheet",
        required=True,
        help="Path to the JSON term-sheet file.",
    )

    price_parser = subparsers.add_parser(
        "price",
        help="Compile terms, gate market quotes, value a bond, and emit a canonical receipt.",
    )
    price_parser.add_argument("--termsheet", required=True, help="Path to JSON term-sheet file.")
    price_parser.add_argument("--market", required=True, help="Path to JSON market snapshot file.")
    price_parser.add_argument(
        "--as-of",
        required=True,
        help="Explicit timezone-aware ISO-8601 evaluation timestamp.",
    )
    price_parser.add_argument(
        "--policy",
        help="Path to explicit MarketQualityPolicy JSON file.",
    )
    price_parser.add_argument(
        "--warn-age-seconds",
        type=int,
        help="Explicit warning staleness threshold in seconds (when --policy is omitted).",
    )
    price_parser.add_argument(
        "--reject-age-seconds",
        type=int,
        help="Explicit rejection staleness threshold in seconds (when --policy is omitted).",
    )
    price_parser.add_argument(
        "--target-data-type",
        choices=[d.value for d in MarketDataType],
        help="Target quote type when the snapshot contains multiple quote types.",
    )
    price_parser.add_argument(
        "--include-arsc",
        action="store_true",
        help="Compute ARSC forward rounding-stability interval certificate.",
    )
    price_parser.add_argument(
        "--include-risk",
        action="store_true",
        help="Compute analytical and finite-difference duration, convexity, and DV01.",
    )
    price_parser.add_argument(
        "--out",
        help="Optional output file path to write the canonical receipt JSON.",
    )

    replay_parser = subparsers.add_parser(
        "replay",
        help="Verify receipt integrity, stage digests, and deterministically replay the valuation.",
    )
    replay_parser.add_argument("--receipt", required=True, help="Path to JSON receipt file.")
    replay_parser.add_argument(
        "--trusted-digest",
        help="Optional external SHA-256 calculation_hash digest anchor.",
    )
    replay_parser.add_argument(
        "--out",
        help="Optional output path to write the replayed canonical receipt JSON.",
    )

    verify_parser = subparsers.add_parser(
        "verify",
        help="Verify receipt integrity, version compatibility, and deterministic replay.",
    )
    verify_parser.add_argument("--receipt", required=True, help="Path to JSON receipt file.")
    verify_parser.add_argument(
        "--trusted-digest",
        help="Optional external SHA-256 calculation_hash digest anchor.",
    )

    research_parser = subparsers.add_parser(
        "research",
        help="Run reproducible C2D, ARSC, synthetic demand recovery, and ablation experiments.",
    )
    research_sub = research_parser.add_subparsers(dest="research_command")
    research_run_parser = research_sub.add_parser(
        "run",
        help="Execute the full research suite and optionally write JSON/Markdown reports.",
    )
    research_run_parser.add_argument(
        "--out-dir",
        help="Optional directory path to write raw_results.json and EXPERIMENT_RESULTS.md.",
    )

    batch_parser = subparsers.add_parser(
        "batch",
        help="Execute deterministic sequential or process-pool batch bond valuations.",
    )
    batch_parser.add_argument(
        "--manifest",
        required=True,
        help="Path to JSON batch manifest file.",
    )
    batch_parser.add_argument(
        "--mode",
        choices=[m.value for m in BatchExecutionMode],
        default=BatchExecutionMode.AUTO.value,
        help="Execution mode (AUTO, SEQUENTIAL, or PROCESS_POOL).",
    )
    batch_parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Maximum worker count when process pool is active.",
    )
    batch_parser.add_argument(
        "--parallel-threshold",
        type=int,
        default=DEFAULT_PARALLEL_THRESHOLD,
        help="Minimum item count for AUTO mode to dispatch ProcessPoolExecutor.",
    )
    batch_parser.add_argument(
        "--out",
        help="Optional output file path to write canonical batch results JSON or NDJSON.",
    )
    batch_parser.add_argument(
        "--input-format",
        choices=["auto", "json", "ndjson"],
        default="auto",
        help="Batch manifest format ('auto' detects .ndjson/.jsonl by extension).",
    )
    batch_parser.add_argument(
        "--batch-id",
        help="Optional batch_id override when reading NDJSON item streams.",
    )
    batch_parser.add_argument(
        "--lean",
        action="store_true",
        help="Omit ~51 KB embedded receipts per item (sets emit_receipt=False).",
    )
    batch_parser.add_argument(
        "--ndjson-out",
        action="store_true",
        help="Stream compact newline-delimited JSON output lines (header, items, summary).",
    )
    batch_parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_STREAM_CHUNK_SIZE,
        help="Bounded chunk size (1..5000) used when streaming NDJSON batch manifests.",
    )

    bench_parser = subparsers.add_parser(
        "benchmark",
        help="Measure latency percentiles, throughput, break-even batch size, and hotspots.",
    )
    bench_parser.add_argument(
        "--profile",
        choices=["quick", "standard"],
        default="standard",
        help="Benchmark sweep size profile ('quick' or 'standard').",
    )
    bench_parser.add_argument(
        "--workers",
        type=int,
        help="Explicit worker count for process-pool scaling benchmarks.",
    )
    bench_parser.add_argument(
        "--include-100k",
        action="store_true",
        help="Include N=100,000 batch point in standard scaling sweep.",
    )
    bench_parser.add_argument(
        "--lean",
        action="store_true",
        help="Measure scaling curve in lean mode (emit_receipt=False).",
    )
    bench_parser.add_argument(
        "--include-api",
        action="store_true",
        help="Include concurrent FastAPI/Uvicorn HTTP load benchmarks (standard default).",
    )
    bench_parser.add_argument(
        "--include-api-matrix",
        action="store_true",
        help=(
            "Include multi-worker Uvicorn worker/concurrency scaling matrix "
            "& 1,600-req sustained wave."
        ),
    )
    bench_parser.add_argument(
        "--out-dir",
        help="Optional directory to write raw_benchmark_results.json and BENCHMARK_RESULTS.md.",
    )

    demand_parser = subparsers.add_parser(
        "demand",
        help="Run separated observed or order-book demand elasticity pipelines.",
    )
    demand_sub = demand_parser.add_subparsers(dest="demand_mode")
    dem_obs_parser = demand_sub.add_parser(
        "observed",
        help="Estimate price elasticity from observed price/quantity samples.",
    )
    dem_obs_parser.add_argument(
        "--input",
        required=True,
        help="Path to ObservedDemandInput JSON manifest.",
    )
    dem_obs_parser.add_argument("--out", help="Optional output file path.")

    dem_ob_parser = demand_sub.add_parser(
        "orderbook",
        help="Build stepwise reservation demand curve and optional auction clearing.",
    )
    dem_ob_parser.add_argument(
        "--termsheet",
        required=True,
        help="Path to bond JSON term-sheet file.",
    )
    dem_ob_parser.add_argument(
        "--input",
        required=True,
        help="Path to OrderBookDemandInput JSON manifest.",
    )
    dem_ob_parser.add_argument(
        "--as-of",
        help="Optional timezone-aware ISO-8601 timestamp to filter active order windows.",
    )
    dem_ob_parser.add_argument("--out", help="Optional output file path.")

    eval_parser = subparsers.add_parser(
        "evaluate",
        help="Run offline 13-point end-to-end verification and mini-benchmark showcase.",
    )
    eval_parser.add_argument("--out", help="Optional output file path.")
    return parser


def format_status_payload() -> dict[str, str]:
    """Return a structured status payload for the current package state."""
    return {
        "product": "Indenture",
        "package": "indenture",
        "version": __version__,
        "status": PROJECT_STATUS,
        "python_version": (
            f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        ),
        "note": (
            "Full evaluation showcase, compiler, conventions, schedule, trust gate, cash-flow, "
            "pricing, solver, risk, ARSC, demand, canonical receipts, replay, batch, and "
            "benchmark engines active."
        ),
    }


def _load_json_object(path_str: str, *, field_path: str = "termsheet") -> dict[str, object]:
    path = Path(path_str)
    if path.is_symlink() or (path.parent.exists() and path.parent.is_symlink()):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path=field_path,
                    message=f"Refusing symlink input path '{path_str}'.",
                    remediation="Provide a regular UTF-8 JSON file path.",
                )
            ]
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INPUT_FILE_ERROR,
                            field_path=field_path,
                            message=f"Input path '{path_str}' is not a regular file.",
                            remediation="Provide a path to a regular UTF-8 JSON file.",
                        )
                    ]
                )
            if st.st_size > _MAX_INPUT_BYTES:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INPUT_FILE_ERROR,
                            field_path=field_path,
                            message=(
                                f"Input file exceeds {_MAX_INPUT_BYTES} byte limit "
                                f"({st.st_size} bytes)."
                            ),
                            remediation="Provide a valid single JSON file within size limits.",
                        )
                    ]
                )
        except Exception:
            os.close(fd)
            raise
        with os.fdopen(fd, "rb") as handle:
            raw_bytes = handle.read(_MAX_INPUT_BYTES + 1)
    except OSError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path=field_path,
                    message=f"Unable to access input file '{path_str}': {exc.strerror or exc}.",
                    remediation="Verify the file path exists and is readable.",
                )
            ]
        ) from exc

    try:
        return decode_strict_json_object_bytes(
            raw_bytes,
            max_bytes=_MAX_INPUT_BYTES,
            field_path=field_path,
        )
    except ValueError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path=field_path,
                    message=f"Input file exceeds {_MAX_INPUT_BYTES} byte limit.",
                    remediation="Provide a valid single JSON file within size limits.",
                )
            ]
        ) from exc


@contextmanager
def _open_safe_output_writer(path_str: str) -> Iterator[TextIO]:
    out_path = Path(path_str)
    if (
        out_path.is_symlink()
        or out_path.parent.is_symlink()
        or (out_path.exists() and not out_path.is_file())
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="out",
                    message=f"Refusing to write to symlink or non-regular path '{path_str}'.",
                    remediation="Provide a regular file path for --out.",
                )
            ]
        )
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    tmp_path = out_path.with_name(f".{out_path.name}.{os.getpid()}.tmp")
    if tmp_path.is_symlink() or tmp_path.exists():
        with suppress(OSError):
            tmp_path.unlink(missing_ok=True)
    try:
        fd = os.open(tmp_path, flags, 0o644)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            os.close(fd)
            tmp_path.unlink(missing_ok=True)
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path="out",
                        message=f"Refusing to write to non-regular file '{path_str}'.",
                        remediation="Provide a regular file path for --out.",
                    )
                ]
            )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                yield handle
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        os.replace(tmp_path, out_path)
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="out",
                    message=f"Unable to write output file '{path_str}': {exc.strerror or exc}.",
                    remediation=(
                        "Verify parent directory exists, is writable, and is not a symlink."
                    ),
                )
            ]
        ) from exc


def _write_canonical_lines(path_str: str, lines: Iterable[str]) -> None:
    with _open_safe_output_writer(path_str) as handle:
        for line in lines:
            handle.write(line + "\n")


def _write_canonical_output(path_str: str, content: str) -> None:
    _write_canonical_lines(path_str, (content,))


def _parse_as_of(raw_as_of: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(raw_as_of)
    except ValueError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message=f"Invalid --as-of timestamp '{raw_as_of}': {exc}.",
                    remediation="Supply a timezone-aware ISO-8601 timestamp.",
                )
            ]
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="as_of",
                    message=(
                        "--as-of timestamp must include explicit timezone offset (e.g. +00:00)."
                    ),
                    remediation="Include timezone designator such as 'Z' or '+05:30'.",
                )
            ]
        )
    return parsed


def _parse_market_observations(raw_market: dict[str, object]) -> list[MarketSnapshotInput]:
    if "observations" in raw_market:
        extra = set(raw_market.keys()) - {"observations"}
        if extra:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="market",
                        message=f"Unexpected wrapper keys with 'observations': {sorted(extra)}.",
                        remediation=(
                            "Pass either a single snapshot object or {'observations': [...]}."
                        ),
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
                        remediation="Provide one or more valid MarketSnapshotInput items.",
                    )
                ]
            )
        parsed_items: list[MarketSnapshotInput] = []
        for item in obs_list:
            if not isinstance(item, Mapping):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="market.observations",
                            message="Each element in 'observations' must be a JSON object.",
                            remediation="Ensure each market observation is a JSON object.",
                        )
                    ]
                )
            parsed_items.append(parse_market_snapshot(item))
        return parsed_items
    return [parse_market_snapshot(raw_market)]


def _parse_quality_policy_json(raw: dict[str, object]) -> MarketQualityPolicy:
    return parse_quality_policy_mapping(raw)


def _resolve_cli_policy(
    args: argparse.Namespace,
    observations: list[MarketSnapshotInput],
) -> MarketQualityPolicy:
    has_policy_file = args.policy is not None
    has_warn = args.warn_age_seconds is not None
    has_reject = args.reject_age_seconds is not None
    if has_policy_file and (has_warn or has_reject):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="policy",
                    message=(
                        "Specify either --policy OR --warn-age-seconds/--reject-age-seconds, "
                        "not both."
                    ),
                    remediation="Remove ambiguous policy flags.",
                )
            ]
        )
    if has_policy_file:
        raw_policy = _load_json_object(str(args.policy), field_path="policy")
        return _parse_quality_policy_json(raw_policy)
    if not (has_warn and has_reject):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="policy",
                    message=(
                        "Market quality policy is required: provide --policy or both "
                        "--warn-age-seconds and --reject-age-seconds."
                    ),
                    remediation="Supply explicit staleness policy parameters (no hidden defaults).",
                )
            ]
        )

    meta_pairs = {
        (obs.quality_metadata.quality_policy_id, obs.quality_metadata.quality_policy_version)
        for obs in observations
    }
    if len(meta_pairs) != 1:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.SNAPSHOT_BINDING_ERROR,
                    field_path="market.quality_metadata",
                    message=(
                        "Observations contain conflicting quality_policy_id/version tags; "
                        "supply an explicit --policy file or uniform metadata."
                    ),
                    remediation="Ensure all observations share one policy tag or supply --policy.",
                )
            ]
        )
    policy_id, policy_ver = next(iter(meta_pairs))
    rules = {
        dtype: DataTypeRulePolicy(
            warn_max_age_seconds=args.warn_age_seconds,
            reject_max_age_seconds=args.reject_age_seconds,
            allowed_units=units,
        )
        for dtype, units in DEFAULT_QUOTE_UNIT_COMPATIBILITY.items()
    }
    return MarketQualityPolicy(
        policy_id=policy_id,
        policy_version=policy_ver,
        instrument_profile="cli_explicit",
        rules_by_type=rules,
        require_policy_metadata_match=True,
    )


def _handle_validate(termsheet_path: str) -> int:
    try:
        raw = _load_json_object(termsheet_path, field_path="termsheet")
        compiled = compile_term_sheet(raw)
    except IndentureError as exc:
        payload = {
            "status": "INVALID",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 1

    output = {
        "status": "VALID",
        "instrument_id": compiled.contract.instrument_id,
        "convention_fingerprint": compiled.convention_fingerprint,
        "canonical_contract": compiled.contract.to_canonical_dict(),
        "warnings": list(compiled.warnings),
    }
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


def _handle_price(args: argparse.Namespace) -> int:
    try:
        raw_ts = _load_json_object(str(args.termsheet), field_path="termsheet")
        compiled = compile_term_sheet(raw_ts)
        raw_mkt = _load_json_object(str(args.market), field_path="market")
        observations = _parse_market_observations(raw_mkt)
        as_of = _parse_as_of(str(args.as_of))
        policy = _resolve_cli_policy(args, observations)
        target_dtype = (
            MarketDataType(str(args.target_data_type))
            if args.target_data_type is not None
            else None
        )

        contract = compiled.contract
        schedule_cal, settlement_cal = resolve_contract_calendars(contract)
        schedule = compile_schedule(contract, schedule_cal, settlement_cal)
        ledger = generate_cash_flows(contract, schedule)
        snapshot, _ = build_validated_snapshot(
            contract,
            observations,
            policy=policy,
            as_of=as_of,
            required_data_type=target_dtype,
        )
        snapshot_val = value_bond_from_snapshot(
            contract,
            schedule,
            ledger,
            snapshot,
            target_data_type=target_dtype,
            include_arsc=bool(args.include_arsc),
        )
        risk_metrics = (
            calculate_risk_metrics(contract, schedule, ledger, snapshot_val.valuation.yield_annual)
            if args.include_risk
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
            quality_policy=policy,
            risk_metrics=risk_metrics,
        )
        if args.out is not None:
            _write_canonical_output(str(args.out), receipt.to_canonical_json())
    except IndentureError as exc:
        payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 1

    print(json.dumps(receipt.to_canonical_dict(), indent=2, sort_keys=True))
    return 0


def _parse_trusted_digest(raw_digest: object) -> str | None:
    if raw_digest is None:
        return None
    if not isinstance(raw_digest, str) or not _SHA256_DIGEST_RE.match(raw_digest):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="trusted_digest",
                    message=(
                        "--trusted-digest must be a non-empty sha256:<64 lowercase hex> anchor."
                    ),
                    remediation="Supply a valid sha256:... calculation_hash or omit the flag.",
                )
            ]
        )
    return raw_digest


def _handle_verify_or_replay(args: argparse.Namespace, *, allow_out: bool) -> int:
    try:
        trusted_digest = _parse_trusted_digest(args.trusted_digest)
        raw_receipt = _load_json_object(str(args.receipt), field_path="receipt")
        result = verify_and_replay_receipt(
            raw_receipt,
            trusted_digest=trusted_digest,
        )
        if (
            allow_out
            and args.out is not None
            and result.outcome == ReplayOutcome.VERIFIED
            and result.replayed_receipt is not None
        ):
            _write_canonical_output(str(args.out), result.replayed_receipt.to_canonical_json())
    except IndentureError as exc:
        payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 1

    print(json.dumps(result.to_canonical_dict(), indent=2, sort_keys=True))
    return 0 if result.outcome == ReplayOutcome.VERIFIED else 1


def _validate_out_dir_arg(out_dir_raw: object) -> Path | None:
    if out_dir_raw is None:
        return None
    out_dir = Path(str(out_dir_raw))
    if (
        out_dir.is_symlink()
        or (out_dir.parent.exists() and out_dir.parent.is_symlink())
        or (out_dir.exists() and not out_dir.is_dir())
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="out_dir",
                    message=f"Refusing non-directory or symlink --out-dir '{out_dir}'.",
                    remediation="Provide a regular directory path for --out-dir.",
                )
            ]
        )
    return out_dir


def _handle_research_run(args: argparse.Namespace) -> int:
    try:
        out_dir = _validate_out_dir_arg(args.out_dir)
        suite = run_all_research_experiments()
        canonical_payload = suite_to_canonical_dict(suite)
        report_md = render_markdown_report(suite)
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            _write_canonical_output(
                str(out_dir / "raw_results.json"),
                json.dumps(canonical_payload, indent=2, sort_keys=True),
            )
            _write_canonical_output(str(out_dir / "EXPERIMENT_RESULTS.md"), report_md)
    except IndentureError as exc:
        payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 1

    c2d_dict = canonical_payload["c2d_study"]
    summary_out = {
        "status": "COMPLETED",
        "engine_version": suite.engine_version,
        "generator_version": suite.generator_version,
        "config_hash": suite.config_hash,
        "dataset_hash": suite.dataset_hash,
        "c2d_summary": c2d_dict["summary"],  # type: ignore[index]
        "hypotheses": canonical_payload["hypotheses"],
    }
    print(json.dumps(summary_out, indent=2, sort_keys=True))
    return 0


def _open_ndjson_manifest_stream(
    path_str: str,
    *,
    batch_id_override: str | None = None,
    lean_mode: bool = False,
    chunk_size: int = DEFAULT_STREAM_CHUNK_SIZE,
) -> tuple[str, Iterator[tuple[BatchItemSpec | InvalidBatchManifestItem, ...]]]:
    path = Path(path_str)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="manifest",
                    message=f"Input path '{path_str}' must be a regular file.",
                    remediation="Provide a path to a regular UTF-8 NDJSON file.",
                )
            ]
        )
    resolved_batch_id = (
        batch_id_override.strip() if batch_id_override else (path.stem or "NDJSON-BATCH")
    )
    initial_items: list[BatchItemSpec | InvalidBatchManifestItem] = []

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
        handle = os.fdopen(fd, "rb")
    except OSError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="manifest",
                    message=f"Unable to read NDJSON file '{path_str}': {exc.strerror or exc}.",
                    remediation="Verify manifest path exists and is readable.",
                )
            ]
        ) from exc

    line_no = 0
    item_idx = 0
    id_index = DiskBackedItemIdIndex(flush_threshold=chunk_size)

    def _parse_line(raw_line: bytes, lno: int) -> dict[str, object]:
        if len(raw_line) > _MAX_NDJSON_LINE_BYTES:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path=f"manifest.line_{lno}",
                        message=(f"NDJSON line {lno} exceeds {_MAX_NDJSON_LINE_BYTES} byte limit."),
                        remediation="Keep each item JSON line under 256 KiB.",
                    )
                ]
            )
        return decode_strict_json_object_bytes(
            raw_line,
            max_bytes=_MAX_NDJSON_LINE_BYTES,
            field_path=f"manifest.line_{lno}",
        )

    def _to_item(obj: Mapping[str, object]) -> BatchItemSpec | InvalidBatchManifestItem:
        nonlocal item_idx
        if item_idx >= MAX_BATCH_ITEMS:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path="manifest.items",
                        message=f"NDJSON item count exceeds limit ({MAX_BATCH_ITEMS}).",
                        remediation=f"Split batch into <= {MAX_BATCH_ITEMS} items.",
                    )
                ]
            )
        parsed_item = parse_batch_item_mapping(
            obj,
            idx=item_idx,
            seen_ids=id_index,
            field_prefix="manifest.ndjson",
        )
        if lean_mode and isinstance(parsed_item, BatchItemSpec):
            parsed_item = replace(parsed_item, emit_receipt=False)
        item_idx += 1
        return parsed_item

    try:
        st = os.fstat(handle.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path="manifest",
                        message=f"Input path '{path_str}' is not a regular file.",
                        remediation="Provide a regular NDJSON batch manifest file.",
                    )
                ]
            )
        if st.st_size > _MAX_NDJSON_BYTES:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path="manifest",
                        message=f"NDJSON manifest exceeds {_MAX_NDJSON_BYTES} byte limit.",
                        remediation="Split batch into files under 512 MiB.",
                    )
                ]
            )

        first_item_found = False
        hdr_found = False
        while True:
            raw_line = handle.readline(_MAX_NDJSON_LINE_BYTES + 2)
            if not raw_line:
                break
            line_no += 1
            if len(raw_line) > _MAX_NDJSON_LINE_BYTES:
                _parse_line(raw_line, line_no)
            stripped = raw_line.strip()
            if not stripped:
                continue
            obj = _parse_line(stripped, line_no)
            if set(obj.keys()) == {"manifest_version", "batch_id"}:
                if obj.get("manifest_version") != "1.0":
                    raise IndentureError(
                        [
                            ErrorDetail(
                                code=ErrorCode.UNSUPPORTED_REPLAY_VERSION,
                                field_path="manifest.manifest_version",
                                message=(
                                    f"Unsupported manifest_version {obj.get('manifest_version')!r}."
                                ),
                                remediation="Set manifest_version to '1.0'.",
                            )
                        ]
                    )
                hdr_id = obj.get("batch_id")
                if not isinstance(hdr_id, str) or not hdr_id.strip():
                    raise IndentureError(
                        [
                            ErrorDetail(
                                code=ErrorCode.INVALID_INPUT_TYPE,
                                field_path="manifest.batch_id",
                                message="batch_id header must be a non-empty string.",
                                remediation="Supply a non-empty batch_id header string.",
                            )
                        ]
                    )
                if not batch_id_override:
                    resolved_batch_id = hdr_id.strip()
                hdr_found = True
                break
            initial_items.append(_to_item(obj))
            first_item_found = True
            break
        if not first_item_found and not hdr_found:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="manifest",
                        message="NDJSON manifest must contain at least one batch item.",
                        remediation="Supply one JSON batch item object per line.",
                    )
                ]
            )
    except Exception:
        id_index.close()
        handle.close()
        raise

    def _chunk_generator() -> Iterator[tuple[BatchItemSpec | InvalidBatchManifestItem, ...]]:
        nonlocal line_no
        buf: list[BatchItemSpec | InvalidBatchManifestItem] = list(initial_items)
        initial_items.clear()
        emitted_any = bool(buf)
        try:
            while True:
                raw_line = handle.readline(_MAX_NDJSON_LINE_BYTES + 2)
                if not raw_line:
                    break
                line_no += 1
                if len(raw_line) > _MAX_NDJSON_LINE_BYTES:
                    _parse_line(raw_line, line_no)
                stripped = raw_line.strip()
                if not stripped:
                    continue
                obj = _parse_line(stripped, line_no)
                buf.append(_to_item(obj))
                emitted_any = True
                if len(buf) >= chunk_size:
                    yield tuple(buf)
                    buf.clear()
            if not emitted_any:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INVALID_INPUT_TYPE,
                            field_path="manifest",
                            message="NDJSON manifest must contain at least one batch item.",
                            remediation="Supply one JSON batch item object per line.",
                        )
                    ]
                )
            if buf:
                yield tuple(buf)
                buf.clear()
        except OSError as exc:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INPUT_FILE_ERROR,
                        field_path="manifest",
                        message=f"Unable to read NDJSON file '{path_str}': {exc.strerror or exc}.",
                        remediation="Verify manifest path exists and is readable.",
                    )
                ]
            ) from exc
        finally:
            id_index.close()
            handle.close()

    return resolved_batch_id, _chunk_generator()


def _serialize_batch_item_line(item: BatchItemResult, *, lean_mode: bool) -> str:
    item_obj = item.to_lean_dict() if lean_mode else item.to_canonical_dict()
    return json.dumps(item_obj, sort_keys=True, separators=(",", ":"))


def _handle_batch(args: argparse.Namespace) -> int:
    try:
        chunk_size = int(args.chunk_size)
        if chunk_size < 1 or chunk_size > 5000:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="chunk_size",
                        message="chunk_size must be between 1 and 5000.",
                        remediation="Pass --chunk-size in [1, 5000].",
                    )
                ]
            )
        out_path_str = _preflight_out_file(args.out)
        manifest_str = str(args.manifest)
        fmt = str(args.input_format)
        lean_mode = bool(args.lean)
        use_ndjson_in = fmt == "ndjson" or (
            fmt == "auto" and Path(manifest_str).suffix.lower() in {".ndjson", ".jsonl"}
        )

        if use_ndjson_in and bool(args.ndjson_out):
            batch_id, chunk_iter = _open_ndjson_manifest_stream(
                manifest_str,
                batch_id_override=args.batch_id,
                lean_mode=lean_mode,
                chunk_size=chunk_size,
            )
            exec_req = BatchExecutionMode(str(args.mode))
            mode_used = BatchExecutionMode.SEQUENTIAL
            eff_workers = 1
            total_items = 0
            succeeded_count = 0
            failed_count = 0
            header_line = json.dumps(
                {
                    "record_type": "batch_header",
                    "batch_id": batch_id,
                    "execution_mode_requested": exec_req.value,
                    "lean": lean_mode,
                    "chunk_size": chunk_size,
                },
                sort_keys=True,
                separators=(",", ":"),
            )

            def _emit_stream(emit_line: Callable[[str], object]) -> None:
                nonlocal mode_used, eff_workers, total_items, succeeded_count, failed_count
                emit_line(header_line)
                for chunk_mode, chunk_workers, chunk_results in iter_batch_chunk_valuations(
                    chunk_iter,
                    execution_mode=exec_req,
                    workers=args.workers,
                    parallel_threshold=args.parallel_threshold,
                ):
                    mode_used = chunk_mode
                    eff_workers = chunk_workers
                    for item in chunk_results:
                        total_items += 1
                        if item.status == "SUCCEEDED":
                            succeeded_count += 1
                        else:
                            failed_count += 1
                        emit_line(_serialize_batch_item_line(item, lean_mode=lean_mode))

            if out_path_str is not None:
                with _open_safe_output_writer(out_path_str) as handle:
                    _emit_stream(lambda line: handle.write(line + "\n"))
                    summary_line = {
                        "record_type": "batch_summary",
                        "batch_id": batch_id,
                        "execution_mode_requested": exec_req.value,
                        "execution_mode_used": mode_used.value,
                        "workers": eff_workers,
                        "parallel_threshold": args.parallel_threshold,
                        "total_items": total_items,
                        "succeeded_count": succeeded_count,
                        "failed_count": failed_count,
                        "lean": lean_mode,
                        "chunk_size": chunk_size,
                    }
                    handle.write(
                        json.dumps(summary_line, sort_keys=True, separators=(",", ":")) + "\n"
                    )
                print(json.dumps(summary_line, indent=2, sort_keys=True))
            else:
                _emit_stream(print)
                summary_line = {
                    "record_type": "batch_summary",
                    "batch_id": batch_id,
                    "execution_mode_requested": exec_req.value,
                    "execution_mode_used": mode_used.value,
                    "workers": eff_workers,
                    "parallel_threshold": args.parallel_threshold,
                    "total_items": total_items,
                    "succeeded_count": succeeded_count,
                    "failed_count": failed_count,
                    "lean": lean_mode,
                    "chunk_size": chunk_size,
                }
                print(json.dumps(summary_line, sort_keys=True, separators=(",", ":")))
            return 0 if failed_count == 0 else 2

        if use_ndjson_in:
            batch_id, chunk_iter = _open_ndjson_manifest_stream(
                manifest_str,
                batch_id_override=args.batch_id,
                lean_mode=lean_mode,
                chunk_size=chunk_size,
            )
            collected_items: list[BatchItemSpec | InvalidBatchManifestItem] = []
            for ch in chunk_iter:
                collected_items.extend(ch)
            items: tuple[BatchItemSpec | InvalidBatchManifestItem, ...] = tuple(collected_items)
        else:
            raw_manifest = _load_json_object(manifest_str, field_path="manifest")
            batch_id, items = parse_batch_manifest_mapping(raw_manifest)
            if args.batch_id:
                batch_id = str(args.batch_id).strip() or batch_id
            if lean_mode:
                items = tuple(
                    replace(it, emit_receipt=False) if isinstance(it, BatchItemSpec) else it
                    for it in items
                )

        result = run_batch_valuations(
            items,
            batch_id=batch_id,
            execution_mode=BatchExecutionMode(str(args.mode)),
            workers=args.workers,
            parallel_threshold=args.parallel_threshold,
        )

        if args.ndjson_out:
            header_line = json.dumps(
                {
                    "record_type": "batch_header",
                    "batch_id": result.batch_id,
                    "execution_mode_requested": result.execution_mode_requested.value,
                    "lean": lean_mode,
                    "chunk_size": chunk_size,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            summary_line = {
                "record_type": "batch_summary",
                "batch_id": result.batch_id,
                "execution_mode_requested": result.execution_mode_requested.value,
                "execution_mode_used": result.execution_mode_used.value,
                "workers": result.workers,
                "parallel_threshold": result.parallel_threshold,
                "total_items": result.total_items,
                "succeeded_count": result.succeeded_count,
                "failed_count": result.failed_count,
                "lean": lean_mode,
                "chunk_size": chunk_size,
            }
            if out_path_str is not None:
                with _open_safe_output_writer(out_path_str) as handle:
                    handle.write(header_line + "\n")
                    for item in result.items:
                        handle.write(_serialize_batch_item_line(item, lean_mode=lean_mode) + "\n")
                    handle.write(
                        json.dumps(summary_line, sort_keys=True, separators=(",", ":")) + "\n"
                    )
                print(json.dumps(summary_line, indent=2, sort_keys=True))
            else:
                print(header_line)
                for item in result.items:
                    print(_serialize_batch_item_line(item, lean_mode=lean_mode))
                print(json.dumps(summary_line, sort_keys=True, separators=(",", ":")))
            return 0 if result.failed_count == 0 else 2

        if lean_mode:
            out_payload: dict[str, object] = {
                "batch_id": result.batch_id,
                "execution_mode_requested": result.execution_mode_requested.value,
                "execution_mode_used": result.execution_mode_used.value,
                "failed_count": result.failed_count,
                "items": [item.to_lean_dict() for item in result.items],
                "lean": True,
                "parallel_threshold": result.parallel_threshold,
                "succeeded_count": result.succeeded_count,
                "total_items": result.total_items,
                "workers": result.workers,
            }
        else:
            out_payload = result.to_canonical_dict()

        if out_path_str is not None:
            _write_canonical_output(out_path_str, json.dumps(out_payload, indent=2, sort_keys=True))
    except IndentureError as exc:
        err_payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        if bool(getattr(args, "ndjson_out", False)) and getattr(args, "out", None) is None:
            print(
                json.dumps(
                    {"record_type": "batch_error", **err_payload},
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            print(json.dumps(err_payload, indent=2, sort_keys=True))
        return 1

    print(json.dumps(out_payload, indent=2, sort_keys=True))
    return 0 if result.failed_count == 0 else 2


def _canonicalize_decimal_tree(value: object) -> object:
    if isinstance(value, Decimal):
        return canonical_output_decimal_str(value)
    if isinstance(value, Mapping):
        return {str(k): _canonicalize_decimal_tree(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonicalize_decimal_tree(v) for v in value]
    return value


def _handle_benchmark(args: argparse.Namespace) -> int:
    try:
        out_dir = _validate_out_dir_arg(args.out_dir)
        workers_arg: int | None = args.workers
        if workers_arg is not None and (workers_arg < 1 or workers_arg > 16):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="workers",
                        message="workers must be between 1 and 16.",
                        remediation="Pass --workers in [1, 16].",
                    )
                ]
            )
        suite = run_benchmark_suite(
            profile=str(args.profile),
            workers=workers_arg,
            include_100k=bool(args.include_100k),
            lean=bool(args.lean),
            include_api=True if bool(args.include_api) else None,
        )
        canonical_payload = benchmark_to_canonical_dict(suite)
        report_md = render_benchmark_markdown(suite)
        api_matrix_payload: object | None = None
        if bool(args.include_api_matrix):
            api_matrix_summary = run_multi_worker_api_benchmark()
            api_matrix_payload = _canonicalize_decimal_tree(asdict(api_matrix_summary))
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            _write_canonical_output(
                str(out_dir / "raw_benchmark_results.json"),
                json.dumps(canonical_payload, indent=2, sort_keys=True),
            )
            _write_canonical_output(str(out_dir / "BENCHMARK_RESULTS.md"), report_md)
            if api_matrix_payload is not None:
                _write_canonical_output(
                    str(out_dir / "raw_api_matrix_results.json"),
                    json.dumps(api_matrix_payload, indent=2, sort_keys=True),
                )
    except IndentureError as exc:
        err_payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        if bool(getattr(args, "ndjson_out", False)) and getattr(args, "out", None) is None:
            print(
                json.dumps(
                    {"record_type": "batch_error", **err_payload},
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            print(json.dumps(err_payload, indent=2, sort_keys=True))
        return 1

    summary_out: dict[str, object] = {
        "status": "COMPLETED",
        "profile": suite.profile,
        "environment": canonical_payload["environment"],
        "pool_startup_overhead_ms": canonical_payload["pool_startup_overhead_ms"],
        "empirical_break_even_batch_size": suite.empirical_break_even_batch_size,
        "scaling_curve": canonical_payload["scaling_curve"],
        "cprofile_hotspots": canonical_payload["cprofile_hotspots"],
    }
    if api_matrix_payload is not None:
        summary_out["api_matrix"] = api_matrix_payload
    print(json.dumps(summary_out, indent=2, sort_keys=True))
    return 0


def _preflight_out_file(out_arg: object) -> str | None:
    if out_arg is None:
        return None
    out_str = str(out_arg)
    out_p = Path(out_str)
    if out_p.is_symlink() or out_p.parent.is_symlink() or (out_p.exists() and not out_p.is_file()):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="out",
                    message=f"Refusing to write to symlink or non-regular path '{out_str}'.",
                    remediation="Provide a regular file path for --out.",
                )
            ]
        )
    return out_str


def _handle_demand_observed(args: argparse.Namespace) -> int:
    try:
        out_path_str = _preflight_out_file(args.out)
        raw = _load_json_object(str(args.input), field_path="input")
        obs_input = parse_observed_demand(raw)
        if len(obs_input.observations) == 2:
            arc_res = estimate_two_point_arc_elasticity(obs_input)
            out_payload: dict[str, object] = {
                "status": "VALID",
                "method": "two_point_midpoint_arc",
                "instrument_id": arc_res.instrument_id,
                "estimation_mode": arc_res.estimation_mode.value,
                "data_provenance": arc_res.data_provenance.value,
                "provenance_label": arc_res.provenance_label,
                "price_basis": arc_res.price_basis.value,
                "quantity_unit": arc_res.quantity_unit,
                "signed_elasticity": canonical_output_decimal_str(arc_res.signed_elasticity),
                "abs_elasticity": canonical_output_decimal_str(arc_res.abs_elasticity),
                "warnings": list(arc_res.warnings),
            }
        else:
            ols_res = estimate_log_log_elasticity(obs_input)
            out_payload = {
                "status": "VALID",
                "method": "gated_log_log_ols",
                "instrument_id": ols_res.instrument_id,
                "estimation_mode": ols_res.estimation_mode.value,
                "data_provenance": ols_res.data_provenance.value,
                "provenance_label": ols_res.provenance_label,
                "price_basis": ols_res.price_basis.value,
                "quantity_unit": ols_res.quantity_unit,
                "sample_size": ols_res.sample_size,
                "distinct_price_count": ols_res.distinct_price_count,
                "estimated_elasticity": canonical_output_decimal_str(ols_res.estimated_elasticity),
                "r_squared": canonical_output_decimal_str(ols_res.r_squared),
                "ci_95_lower_normal": canonical_output_decimal_str(ols_res.ci_95_lower_normal),
                "ci_95_upper_normal": canonical_output_decimal_str(ols_res.ci_95_upper_normal),
                "student_t_critical_95": canonical_output_decimal_str(
                    ols_res.student_t_critical_95
                ),
                "ci_95_lower_student_t": canonical_output_decimal_str(
                    ols_res.ci_95_lower_student_t
                ),
                "ci_95_upper_student_t": canonical_output_decimal_str(
                    ols_res.ci_95_upper_student_t
                ),
                "elasticity_se_hc3": (
                    canonical_output_decimal_str(ols_res.elasticity_se_hc3)
                    if ols_res.elasticity_se_hc3 is not None
                    else None
                ),
                "ci_95_lower_hc3_student_t": (
                    canonical_output_decimal_str(ols_res.ci_95_lower_hc3_student_t)
                    if ols_res.ci_95_lower_hc3_student_t is not None
                    else None
                ),
                "ci_95_upper_hc3_student_t": (
                    canonical_output_decimal_str(ols_res.ci_95_upper_hc3_student_t)
                    if ols_res.ci_95_upper_hc3_student_t is not None
                    else None
                ),
                "ci_95_lower_bootstrap": (
                    canonical_output_decimal_str(ols_res.ci_95_lower_bootstrap)
                    if ols_res.ci_95_lower_bootstrap is not None
                    else None
                ),
                "ci_95_upper_bootstrap": (
                    canonical_output_decimal_str(ols_res.ci_95_upper_bootstrap)
                    if ols_res.ci_95_upper_bootstrap is not None
                    else None
                ),
                "max_cooks_distance": canonical_output_decimal_str(ols_res.max_cooks_distance),
                "influential_observation_ids": list(ols_res.influential_observation_ids),
                "log_price_span": canonical_output_decimal_str(ols_res.log_price_span),
                "warnings": list(ols_res.warnings),
                "caveats": list(ols_res.caveats),
            }
        if out_path_str is not None:
            _write_canonical_output(out_path_str, json.dumps(out_payload, indent=2, sort_keys=True))
    except IndentureError as exc:
        err_payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        if bool(getattr(args, "ndjson_out", False)) and getattr(args, "out", None) is None:
            print(
                json.dumps(
                    {"record_type": "batch_error", **err_payload},
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            print(json.dumps(err_payload, indent=2, sort_keys=True))
        return 1
    print(json.dumps(out_payload, indent=2, sort_keys=True))
    return 0


def _handle_demand_orderbook(args: argparse.Namespace) -> int:
    try:
        out_path_str = _preflight_out_file(args.out)
        raw_ts = _load_json_object(str(args.termsheet), field_path="termsheet")
        compiled = compile_term_sheet(raw_ts)
        contract = compiled.contract
        sched_cal, settle_cal = resolve_contract_calendars(contract)
        sched = compile_schedule(contract, sched_cal, settle_cal)
        ledger = generate_cash_flows(contract, sched)
        as_of_dt = _parse_as_of(str(args.as_of)) if args.as_of is not None else None
        raw_book = _load_json_object(str(args.input), field_path="input")
        ob_input = parse_orderbook_demand(raw_book)
        curve = build_orderbook_demand_curve(contract, sched, ledger, ob_input, as_of=as_of_dt)
        auction_summary: dict[str, object] | None = None
        if ob_input.auction is not None:
            clr = clear_order_book_auction(contract, sched, ledger, ob_input, as_of=as_of_dt)
            auction_summary = {
                "auction_method": clr.auction_method.value,
                "tie_breaking": clr.tie_breaking.value,
                "non_competitive_allocated": canonical_output_decimal_str(
                    clr.non_competitive_allocated
                ),
                "competitive_allocated": canonical_output_decimal_str(clr.competitive_allocated),
                "total_allocated": canonical_output_decimal_str(clr.total_allocated),
                "clearing_price_per_100": (
                    canonical_output_decimal_str(clr.clearing_price_per_100)
                    if clr.clearing_price_per_100 is not None
                    else None
                ),
                "is_undersubscribed": clr.is_undersubscribed,
                "warnings": list(clr.warnings),
            }
        out_payload: dict[str, object] = {
            "status": "VALID",
            "instrument_id": curve.instrument_id,
            "estimation_mode": curve.estimation_mode.value,
            "data_provenance": curve.data_provenance.value,
            "provenance_label": curve.provenance_label,
            "price_basis": curve.price_basis.value,
            "quantity_unit": curve.quantity_unit,
            "is_step_function": curve.is_step_function,
            "point_derivative_exists": curve.point_derivative_exists,
            "steps_count": len(curve.steps),
            "steps": [
                {
                    "price_threshold_per_100": canonical_output_decimal_str(
                        st.price_threshold_per_100
                    ),
                    "cumulative_quantity": canonical_output_decimal_str(st.cumulative_quantity),
                    "marginal_quantity_at_threshold": canonical_output_decimal_str(
                        st.marginal_quantity_at_threshold
                    ),
                }
                for st in curve.steps
            ],
            "auction": auction_summary,
        }
        if out_path_str is not None:
            _write_canonical_output(out_path_str, json.dumps(out_payload, indent=2, sort_keys=True))
    except IndentureError as exc:
        err_payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        if bool(getattr(args, "ndjson_out", False)) and getattr(args, "out", None) is None:
            print(
                json.dumps(
                    {"record_type": "batch_error", **err_payload},
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            print(json.dumps(err_payload, indent=2, sort_keys=True))
        return 1
    print(json.dumps(out_payload, indent=2, sort_keys=True))
    return 0


def _handle_evaluate(args: argparse.Namespace) -> int:
    try:
        out_path_str = _preflight_out_file(args.out)
        summary = run_evaluation_showcase()
        if out_path_str is not None:
            _write_canonical_output(out_path_str, json.dumps(summary, indent=2, sort_keys=True))
    except IndentureError as exc:
        err_payload = {
            "status": "ERROR",
            "errors": [detail.to_dict() for detail in exc.details],
        }
        if bool(getattr(args, "ndjson_out", False)) and getattr(args, "out", None) is None:
            print(
                json.dumps(
                    {"record_type": "batch_error", **err_payload},
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            print(json.dumps(err_payload, indent=2, sort_keys=True))
        return 1
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary.get("status") == "PASS" else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the Indenture CLI and return an OS exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "status":
        print(json.dumps(format_status_payload(), indent=2, sort_keys=True))
        return 0

    if args.command == "validate":
        return _handle_validate(str(args.termsheet))

    if args.command == "price":
        return _handle_price(args)

    if args.command == "replay":
        return _handle_verify_or_replay(args, allow_out=True)

    if args.command == "verify":
        return _handle_verify_or_replay(args, allow_out=False)

    if args.command == "research" and getattr(args, "research_command", None) == "run":
        return _handle_research_run(args)

    if args.command == "batch":
        return _handle_batch(args)

    if args.command == "benchmark":
        return _handle_benchmark(args)

    if args.command == "demand":
        d_mode = getattr(args, "demand_mode", None)
        if d_mode == "observed":
            return _handle_demand_observed(args)
        if d_mode == "orderbook":
            return _handle_demand_orderbook(args)

    if args.command == "evaluate":
        return _handle_evaluate(args)

    parser.print_help()
    return 0
