"""CLI-level NDJSON duplicate-ID streaming, schedule guard, and memory regression tests."""

from __future__ import annotations

import json
import tracemalloc
from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from indenture.benchmark.workloads import build_mixed_batch_items, to_batch_manifest_dict
from indenture.cli import main
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import ErrorCode, IndentureError
from indenture.schedule import compile_schedule
from indenture.schedule import compiler as sched_compiler
from indenture.schedule.compiler import MAX_SCHEDULE_PERIODS


def _write_ndjson_items(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


@pytest.mark.integration
@pytest.mark.concurrency
@pytest.mark.parametrize(
    ("scenario", "total_items", "chunk_size", "src_idx", "dup_idx"),
    [
        ("within_single_chunk", 6, 3, 0, 2),
        ("across_adjacent_chunks", 6, 2, 1, 3),
        ("first_position_duplicate", 6, 2, 0, 1),
        ("final_position_duplicate", 6, 2, 4, 5),
        ("first_to_final_chunk_spanning", 12, 3, 0, 11),
    ],
)
def test_cli_ndjson_duplicate_id_scenarios_block_summary_and_partial_files(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    scenario: str,
    total_items: int,
    chunk_size: int,
    src_idx: int,
    dup_idx: int,
) -> None:
    """Verify direct CLI NDJSON rejects duplicate IDs at all chunk positions cleanly."""
    items = build_mixed_batch_items(total_items, include_risk=False, emit_receipt=False)
    manifest_dict = to_batch_manifest_dict(items, batch_id=f"CLI-DUP-{scenario}")
    raw_items_obj = manifest_dict["items"]
    assert isinstance(raw_items_obj, list)
    raw_items: list[dict[str, object]] = [dict(r) for r in raw_items_obj]
    dup_id = str(raw_items[src_idx]["item_id"])
    raw_items[dup_idx] = dict(raw_items[dup_idx], item_id=dup_id)

    in_path = tmp_path / f"{scenario}.ndjson"
    out_path = tmp_path / f"{scenario}_out.ndjson"
    _write_ndjson_items(in_path, raw_items)

    # 1. File output (--out): atomic staging ensures NO partial/misleading file is created
    rc_file = main(
        [
            "batch",
            "--manifest",
            str(in_path),
            "--input-format",
            "ndjson",
            "--chunk-size",
            str(chunk_size),
            "--lean",
            "--ndjson-out",
            "--out",
            str(out_path),
        ]
    )
    out_text = capsys.readouterr().out
    assert rc_file == 1
    assert not out_path.exists()
    err_obj = json.loads(out_text)
    assert err_obj["status"] == "ERROR"
    assert "batch_summary" not in out_text
    assert dup_id in err_obj["errors"][0]["message"]
    assert f"[{dup_idx}].item_id" in err_obj["errors"][0]["field_path"]

    # 2. Stdout streaming (no --out): emits structured batch_error, NEVER batch_summary
    rc_stdout = main(
        [
            "batch",
            "--manifest",
            str(in_path),
            "--input-format",
            "ndjson",
            "--chunk-size",
            str(chunk_size),
            "--lean",
            "--ndjson-out",
        ]
    )
    stdout_lines = [json.loads(ln) for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert rc_stdout == 1
    assert all(rec.get("record_type") != "batch_summary" for rec in stdout_lines)
    assert stdout_lines[-1]["record_type"] == "batch_error"
    assert stdout_lines[-1]["status"] == "ERROR"
    assert dup_id in stdout_lines[-1]["errors"][0]["message"]


@pytest.mark.integration
@pytest.mark.concurrency
def test_cli_ndjson_valid_multi_chunk_preserves_counts_and_determinism(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Valid unique IDs across multiple chunks pass with deterministic counts & parity."""
    items = build_mixed_batch_items(10, include_risk=False, emit_receipt=False)
    manifest_dict = to_batch_manifest_dict(items, batch_id="CLI-VALID-CHUNKS")
    raw_items_obj = manifest_dict["items"]
    assert isinstance(raw_items_obj, list)
    raw_items: list[dict[str, object]] = [dict(r) for r in raw_items_obj]

    in_path = tmp_path / "valid_chunks.ndjson"
    _write_ndjson_items(in_path, raw_items)
    seq_out = tmp_path / "seq_out.ndjson"
    pool_out = tmp_path / "pool_out.ndjson"

    rc_seq = main(
        [
            "batch",
            "--manifest",
            str(in_path),
            "--input-format",
            "ndjson",
            "--mode",
            "SEQUENTIAL",
            "--chunk-size",
            "3",
            "--lean",
            "--ndjson-out",
            "--out",
            str(seq_out),
        ]
    )
    capsys.readouterr()
    rc_pool = main(
        [
            "batch",
            "--manifest",
            str(in_path),
            "--input-format",
            "ndjson",
            "--mode",
            "PROCESS_POOL",
            "--workers",
            "2",
            "--chunk-size",
            "3",
            "--lean",
            "--ndjson-out",
            "--out",
            str(pool_out),
        ]
    )
    capsys.readouterr()
    assert rc_seq == 0
    assert rc_pool == 0
    seq_lines = [json.loads(ln) for ln in seq_out.read_text(encoding="utf-8").splitlines()]
    pool_lines = [json.loads(ln) for ln in pool_out.read_text(encoding="utf-8").splitlines()]
    assert seq_lines[0]["record_type"] == "batch_header"
    assert seq_lines[-1]["record_type"] == "batch_summary"
    assert seq_lines[-1]["total_items"] == 10
    assert seq_lines[-1]["succeeded_count"] == 10
    assert seq_lines[-1]["failed_count"] == 0
    assert seq_lines[1:-1] == pool_lines[1:-1]


@pytest.mark.adversarial
def test_schedule_guard_boundary_2400_and_o1_pregeneration_rejection(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Verify 2,400 periods pass, 2,401 fail, and oversized spans reject in O(1) before looping."""
    cal = DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1")
    base = deepcopy(valid_bullet_termsheet_dict)
    base["coupon_frequency_per_year"] = 12
    base["yield_convention"]["compounding_frequency_per_year"] = 12
    base["issue_date"] = "1900-01-15"
    base["accrual_start_date"] = "1900-01-15"
    base["first_coupon_date"] = None
    base["last_coupon_date"] = None
    base["maturity_date"] = "2100-01-15"  # Exactly 2,400 monthly periods (73,049 <= 73,050 days)
    base["settlement"]["settlement_date"] = "2025-01-16"
    base["schedule"]["business_day_convention"] = "UNADJUSTED"
    base["schedule"]["calendar_id"] = "WEEKEND_ONLY"

    c_2400 = compile_term_sheet(base).contract
    s_2400 = compile_schedule(c_2400, cal)
    assert len(s_2400.periods) == MAX_SCHEDULE_PERIODS == 2400

    # Term-sheet compiler rejects > 73,050 days; direct contract tests compile_schedule O(1) guard
    too_long_contract = replace(
        c_2400,
        instrument_id="EXCESS-5000Y",
        issue_date=date(1000, 1, 15),
        accrual_start_date=date(1000, 1, 15),
        maturity_date=date(6000, 1, 15),
    )

    with patch.object(sched_compiler, "_add_months_roll") as roll_spy:
        tracemalloc.start()
        with pytest.raises(IndentureError) as exc_info:
            compile_schedule(too_long_contract, cal)
        _curr, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    assert exc_info.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB
    assert roll_spy.call_count == 0
    assert peak_bytes < 16384

    # Exact 2,401-period boundary via shifted start date cleanly within 73,050 days:
    # 1900-01-14..2100-01-15 with short initial stub yields 2,401 periods (<= 73,050 days).
    over_base = deepcopy(base)
    over_base["issue_date"] = "1900-01-14"
    over_base["accrual_start_date"] = "1900-01-14"
    over_base["schedule"]["stub_rule"] = "SHORT_INITIAL"
    c_2401 = compile_term_sheet(over_base).contract
    with pytest.raises(IndentureError) as exc_2401:
        compile_schedule(c_2401, cal)
    assert exc_2401.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB
