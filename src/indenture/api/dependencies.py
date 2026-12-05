"""Configuration, limits, CORS policy, and allow-listed sample fixture discovery."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError

API_SCHEMA_VERSION = "1.0.0"
MAX_HTTP_REQUEST_BYTES = 5 * 1024 * 1024  # 5 MiB ceiling matching CLI
MAX_HTTP_BATCH_ITEMS = 1000  # Synchronous HTTP bound preventing RSS exhaustion
DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


@dataclass(frozen=True, slots=True)
class SampleFixtureEntry:
    """Metadata describing an allow-listed sample JSON fixture."""

    fixture_id: str
    category: str
    title: str
    description: str
    relative_path: str
    provenance_note: str


FIXTURE_CATALOG: tuple[SampleFixtureEntry, ...] = (
    SampleFixtureEntry(
        fixture_id="bond_regular_usd_5y",
        category="termsheet",
        title="Regular 5Y USD Semi-Annual Bullet Bond",
        description=(
            "Fixed-rate 5.50% USD bullet bond using 30/360 US NASD and explicit "
            "2026-03-10 settlement."
        ),
        relative_path="fixtures/bonds/regular_usd_5y.json",
        provenance_note="SYNTHETIC_SAMPLE_FIXTURE",
    ),
    SampleFixtureEntry(
        fixture_id="market_regular_usd_yield",
        category="market_snapshot",
        title="Sample USD 5Y Yield Quote (0.0525)",
        description="Synthetic annual yield observation (5.25%) bound to EVAL_EXPLICIT_POLICY.",
        relative_path="fixtures/market/regular_usd_yield.json",
        provenance_note="SYNTHETIC_EVAL_FEED",
    ),
    SampleFixtureEntry(
        fixture_id="policy_explicit_market",
        category="quality_policy",
        title="Explicit Market-Data Quality Policy",
        description=(
            "Zero-hidden-default trust-gate policy for yield, clean price, and dirty quotes."
        ),
        relative_path="fixtures/policy/explicit_market_policy.json",
        provenance_note="EXPLICIT_SAMPLE_POLICY",
    ),
    SampleFixtureEntry(
        fixture_id="batch_sample_manifest",
        category="batch_manifest",
        title="Sample Mixed Batch Manifest",
        description=(
            "Deterministic batch manifest mixing regular USD, INR short-stub, and "
            "USD leap-EOM bonds."
        ),
        relative_path="fixtures/batch/sample_batch.json",
        provenance_note="SYNTHETIC_SAMPLE_FIXTURE",
    ),
    SampleFixtureEntry(
        fixture_id="demand_observed_sample",
        category="demand_observed",
        title="Observed Price/Quantity Isoelastic Sample",
        description=(
            "Five-point synthetic observed demand sample (SYNTHETIC_EXPERIMENT provenance)."
        ),
        relative_path="fixtures/demand/observed_sample.json",
        provenance_note="SYNTHETIC_EXPERIMENT",
    ),
    SampleFixtureEntry(
        fixture_id="demand_orderbook_sample",
        category="demand_orderbook",
        title="Order-Book + Uniform-Price Auction Sample",
        description=(
            "Three competitive yield-limit orders plus one non-competitive bid and "
            "explicit auction config."
        ),
        relative_path="fixtures/demand/orderbook_sample.json",
        provenance_note="SYNTHETIC_EXPERIMENT",
    ),
)

_FIXTURE_MAP: dict[str, SampleFixtureEntry] = {entry.fixture_id: entry for entry in FIXTURE_CATALOG}


def resolve_repo_root() -> Path:
    """Locate repository root cleanly from package path or working directory."""
    env_root = os.environ.get("INDENTURE_ROOT")
    if env_root:
        candidate = Path(env_root).resolve()
        if (candidate / "fixtures").is_dir():
            return candidate
    pkg_root = Path(__file__).resolve().parents[3]
    if (pkg_root / "fixtures").is_dir():
        return pkg_root
    cwd_root = Path.cwd().resolve()
    if (cwd_root / "fixtures").is_dir():
        return cwd_root
    return pkg_root


def get_cors_origins() -> list[str]:
    """Return explicit non-wildcard CORS allowlist from env or localhost defaults."""
    raw = os.environ.get("INDENTURE_CORS_ORIGINS", "")
    if not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)
    origins: list[str] = []
    for item in raw.split(","):
        cleaned = item.strip()
        if cleaned and cleaned != "*":
            origins.append(cleaned)
    return origins or list(DEFAULT_CORS_ORIGINS)


def load_allowlisted_fixture(fixture_id: str) -> tuple[SampleFixtureEntry, dict[str, Any]]:
    """Read an allow-listed sample fixture safely without user-supplied file paths."""
    entry = _FIXTURE_MAP.get(fixture_id)
    if entry is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="fixture_id",
                    message=f"Unknown sample fixture '{fixture_id}'.",
                    remediation=(
                        "Select an allow-listed fixture_id returned by GET /api/v1/fixtures."
                    ),
                )
            ]
        )
    repo_root = resolve_repo_root()
    target = (repo_root / entry.relative_path).resolve()
    fixtures_dir = (repo_root / "fixtures").resolve()
    if not target.is_relative_to(fixtures_dir) or not target.is_file():
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="fixture_id",
                    message=f"Sample fixture '{fixture_id}' is not available on this host.",
                    remediation="Ensure bundled repository fixtures/ directory is present.",
                )
            ]
        )
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INPUT_FILE_ERROR,
                    field_path="fixture_id",
                    message=f"Fixture '{fixture_id}' is not a valid JSON object.",
                    remediation="Verify fixture JSON file integrity.",
                )
            ]
        )
    return entry, raw
