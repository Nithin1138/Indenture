"""Command-line entrypoint for Indenture."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from collections.abc import Sequence
from pathlib import Path

from indenture import PROJECT_STATUS, __version__
from indenture.compiler import compile_term_sheet
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

_MAX_INPUT_BYTES = 5 * 1024 * 1024  # 5 MiB input cap for untrusted JSON files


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
            "Contract compiler, conventions, schedule, market-data trust gate, cash-flow, "
            "pricing, yield solver, risk, and ARSC engines active; demand/receipt engines follow."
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


def _load_json_object(path_str: str) -> dict[str, object]:
    path = Path(path_str)
    try:
        with path.open("rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode):
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.INPUT_FILE_ERROR,
                            field_path="termsheet",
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
                            field_path="termsheet",
                            message=(
                                f"Input file exceeds {_MAX_INPUT_BYTES} byte limit "
                                f"({st.st_size} bytes)."
                            ),
                            remediation=(
                                "Provide a valid single term-sheet JSON file within size limits."
                            ),
                        )
                    ]
                )
            raw_bytes = handle.read(_MAX_INPUT_BYTES + 1)
    except OSError as exc:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="termsheet",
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
                    field_path="termsheet",
                    message=f"Input file exceeds {_MAX_INPUT_BYTES} byte limit.",
                    remediation="Provide a valid single term-sheet JSON file within size limits.",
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
                    field_path="termsheet",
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
                    message="Term-sheet JSON root must be an object.",
                    remediation="Wrap term-sheet fields in a JSON object {...}.",
                )
            ]
        )
    return data


def _handle_validate(termsheet_path: str) -> int:
    try:
        raw = _load_json_object(termsheet_path)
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


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the Indenture CLI and return an OS exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "status":
        print(json.dumps(format_status_payload(), indent=2, sort_keys=True))
        return 0

    if args.command == "validate":
        return _handle_validate(str(args.termsheet))

    parser.print_help()
    return 0
