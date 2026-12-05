"""Command-line entrypoint for Indenture."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

from indenture import PROJECT_STATUS, __version__
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.decimals import parse_strict_decimal
from indenture.domain.enums import MarketDataType, ReplayOutcome
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.marketdata import (
    DEFAULT_QUOTE_UNIT_COMPATIBILITY,
    DataTypeRulePolicy,
    MarketQualityPolicy,
    build_validated_snapshot,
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
from indenture.schema import MarketSnapshotInput, parse_market_snapshot

_MAX_INPUT_BYTES = 5 * 1024 * 1024  # 5 MiB input cap for untrusted JSON files
_SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$", re.ASCII)
_REQUIRED_POLICY_KEYS = frozenset(
    {
        "policy_id",
        "policy_version",
        "instrument_profile",
        "rules_by_type",
        "max_clock_skew_seconds",
        "require_policy_metadata_match",
        "allow_exact_duplicate_dedup",
        "allow_warn_outcomes",
    }
)
_REQUIRED_RULE_KEYS = frozenset(
    {
        "warn_max_age_seconds",
        "reject_max_age_seconds",
        "allowed_units",
        "warn_min_value",
        "warn_max_value",
        "reject_min_value",
        "reject_max_value",
        "max_abs_deviation_from_peer_median",
    }
)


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
            "Contract compiler, conventions, schedule, trust gate, cash-flow, pricing, "
            "solver, risk, ARSC, demand, canonical receipts, and replay engines active."
        ),
    }


def _reject_nonfinite_json_constant(token: str) -> object:
    raise ValueError(f"Non-standard JSON constant {token!r} is forbidden.")


def _reject_duplicate_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, val in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key {key!r} is forbidden.")
        result[key] = val
    return result


def _load_json_object(path_str: str, *, field_path: str = "termsheet") -> dict[str, object]:
    path = Path(path_str)
    try:
        with path.open("rb") as handle:
            st = os.fstat(handle.fileno())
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

    if len(raw_bytes) > _MAX_INPUT_BYTES:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path=field_path,
                    message=f"Input file exceeds {_MAX_INPUT_BYTES} byte limit.",
                    remediation="Provide a valid single JSON file within size limits.",
                )
            ]
        )

    try:
        raw_text = raw_bytes.decode("utf-8")
        data = json.loads(
            raw_text,
            parse_constant=_reject_nonfinite_json_constant,
            object_pairs_hook=_reject_duplicate_json_keys,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path=field_path,
                    message=f"Failed to parse JSON input: {exc}.",
                    remediation="Ensure the file is strict UTF-8 JSON with unique keys.",
                )
            ]
        ) from exc

    if not isinstance(data, dict):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="<root>",
                    message="JSON root must be an object.",
                    remediation="Wrap input fields in a JSON object {...}.",
                )
            ]
        )
    return data


def _write_canonical_output(path_str: str, content: str) -> None:
    out_path = Path(path_str)
    if out_path.is_symlink() or (out_path.exists() and out_path.is_dir()):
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
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(out_path, flags, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content + "\n")
    except OSError as exc:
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
    missing_top = sorted(_REQUIRED_POLICY_KEYS - set(raw.keys()))
    extra_top = sorted(set(raw.keys()) - _REQUIRED_POLICY_KEYS)
    if missing_top or extra_top:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM
                    if missing_top
                    else ErrorCode.INVALID_INPUT_TYPE,
                    field_path="policy",
                    message=(
                        f"MarketQualityPolicy keys must match schema cleanly "
                        f"(missing={missing_top}, extra={extra_top})."
                    ),
                    remediation="Supply all explicit MarketQualityPolicy fields with no extras.",
                )
            ]
        )

    def _req_str(mapping: Mapping[str, object], key: str, path: str) -> str:
        val = mapping[key]
        if not isinstance(val, str) or not val.strip():
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=path,
                        message=f"Field '{path}' must be a non-empty string.",
                        remediation=f"Supply an explicit non-empty string for {path}.",
                    )
                ]
            )
        return val.strip()

    def _req_bool(mapping: Mapping[str, object], key: str, path: str) -> bool:
        val = mapping[key]
        if not isinstance(val, bool):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=path,
                        message=f"Field '{path}' must be a strict boolean.",
                        remediation=f"Supply JSON true or false for {path}.",
                    )
                ]
            )
        return val

    def _req_int(mapping: Mapping[str, object], key: str, path: str) -> int:
        val = mapping[key]
        if isinstance(val, bool) or not isinstance(val, int):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=path,
                        message=f"Field '{path}' must be a strict integer.",
                        remediation=f"Supply an integer value for {path}.",
                    )
                ]
            )
        return val

    rules_raw = raw["rules_by_type"]
    if not isinstance(rules_raw, Mapping) or not rules_raw:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="policy.rules_by_type",
                    message="MarketQualityPolicy JSON must define non-empty 'rules_by_type'.",
                    remediation="Define rules keyed by MarketDataType (e.g. YIELD, CLEAN_PRICE).",
                )
            ]
        )

    def _opt_dec(val: object, path: str) -> object:
        if val is None:
            return None
        if isinstance(val, bool) or not isinstance(val, (str, int)):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=path,
                        message=f"Expected strict string or integer Decimal for '{path}'.",
                        remediation="Encode numeric policy bounds as JSON strings (no floats).",
                    )
                ]
            )
        return parse_strict_decimal(val, field_path=path)

    rules: dict[MarketDataType, DataTypeRulePolicy] = {}
    for dtype_str, rule_obj in rules_raw.items():
        try:
            dtype = MarketDataType(dtype_str)
        except ValueError as exc:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="policy.rules_by_type",
                        message=f"Unsupported MarketDataType {dtype_str!r}.",
                        remediation="Use YIELD, CLEAN_PRICE, DIRTY_PRICE, or DISCOUNT_FACTOR.",
                    )
                ]
            ) from exc
        if not isinstance(rule_obj, Mapping):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"policy.rules_by_type.{dtype_str}",
                        message="Rule entry must be a JSON object.",
                        remediation="Supply explicit staleness and unit rule fields.",
                    )
                ]
            )
        missing_rule = sorted(_REQUIRED_RULE_KEYS - set(rule_obj.keys()))
        extra_rule = sorted(set(rule_obj.keys()) - _REQUIRED_RULE_KEYS)
        if missing_rule or extra_rule:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM
                        if missing_rule
                        else ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"policy.rules_by_type.{dtype_str}",
                        message=(
                            f"Rule keys for {dtype_str} must match schema cleanly "
                            f"(missing={missing_rule}, extra={extra_rule})."
                        ),
                        remediation=(
                            "Specify all rule fields explicitly (use null for unset bounds)."
                        ),
                    )
                ]
            )
        units_raw = rule_obj["allowed_units"]
        if not isinstance(units_raw, list) or not all(isinstance(u, str) for u in units_raw):
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"policy.rules_by_type.{dtype_str}.allowed_units",
                        message="allowed_units must be a list of non-empty unit strings.",
                        remediation="Provide explicit unit strings.",
                    )
                ]
            )
        rules[dtype] = DataTypeRulePolicy(
            warn_max_age_seconds=_req_int(
                rule_obj,
                "warn_max_age_seconds",
                f"policy.rules_by_type.{dtype_str}.warn_max_age_seconds",
            ),
            reject_max_age_seconds=_req_int(
                rule_obj,
                "reject_max_age_seconds",
                f"policy.rules_by_type.{dtype_str}.reject_max_age_seconds",
            ),
            allowed_units=frozenset(units_raw),
            warn_min_value=_opt_dec(rule_obj["warn_min_value"], "warn_min_value"),  # type: ignore[arg-type]
            warn_max_value=_opt_dec(rule_obj["warn_max_value"], "warn_max_value"),  # type: ignore[arg-type]
            reject_min_value=_opt_dec(rule_obj["reject_min_value"], "reject_min_value"),  # type: ignore[arg-type]
            reject_max_value=_opt_dec(rule_obj["reject_max_value"], "reject_max_value"),  # type: ignore[arg-type]
            max_abs_deviation_from_peer_median=_opt_dec(
                rule_obj["max_abs_deviation_from_peer_median"],
                "max_abs_deviation_from_peer_median",
            ),  # type: ignore[arg-type]
        )

    return MarketQualityPolicy(
        policy_id=_req_str(raw, "policy_id", "policy.policy_id"),
        policy_version=_req_str(raw, "policy_version", "policy.policy_version"),
        instrument_profile=_req_str(raw, "instrument_profile", "policy.instrument_profile"),
        rules_by_type=rules,
        max_clock_skew_seconds=_req_int(
            raw, "max_clock_skew_seconds", "policy.max_clock_skew_seconds"
        ),
        require_policy_metadata_match=_req_bool(
            raw, "require_policy_metadata_match", "policy.require_policy_metadata_match"
        ),
        allow_exact_duplicate_dedup=_req_bool(
            raw, "allow_exact_duplicate_dedup", "policy.allow_exact_duplicate_dedup"
        ),
        allow_warn_outcomes=_req_bool(raw, "allow_warn_outcomes", "policy.allow_warn_outcomes"),
    )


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
        schedule_cal = DEFAULT_CALENDAR_REGISTRY.get(
            contract.schedule.calendar_id, contract.schedule.calendar_version
        )
        settlement_cal = (
            DEFAULT_CALENDAR_REGISTRY.get(
                contract.settlement.settlement_calendar_id,
                contract.schedule.calendar_version,
            )
            if contract.settlement.settlement_calendar_id is not None
            else None
        )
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


def _handle_research_run(args: argparse.Namespace) -> int:
    try:
        out_dir: Path | None = None
        if args.out_dir is not None:
            out_dir = Path(str(args.out_dir))
            if out_dir.is_symlink() or (out_dir.exists() and not out_dir.is_dir()):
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

    parser.print_help()
    return 0
