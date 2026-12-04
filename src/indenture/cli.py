"""Command-line entrypoint for the Indenture repository scaffold."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from indenture import PROJECT_STATUS, __version__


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
    return parser


def format_status_payload() -> dict[str, str]:
    """Return a structured status payload for the current scaffold."""
    return {
        "product": "Indenture",
        "package": "indenture",
        "version": __version__,
        "status": PROJECT_STATUS,
        "python_version": (
            f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        ),
        "note": "Governance and CI scaffold ready; financial calculation modules are planned.",
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the Indenture CLI and return an OS exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "status":
        print(json.dumps(format_status_payload(), indent=2, sort_keys=True))
        return 0

    parser.print_help()
    return 0
