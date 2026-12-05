"""Deterministic batch execution, per-item error isolation, and INV-11 parity tests."""

from __future__ import annotations

import decimal
import json
from dataclasses import replace
from decimal import Context, Decimal, Inexact
from pathlib import Path

import pytest

from indenture.batch import (
    BatchExecutionMode,
    BatchItemSpec,
    parse_batch_manifest_mapping,
    run_batch_valuations,
)
from indenture.benchmark import build_mixed_batch_items, to_batch_manifest_dict
from indenture.cli import main
from indenture.domain.enums import MarketDataType, RoundingMode
from indenture.domain.errors import IndentureError
from indenture.numerics import DecimalPolicy


@pytest.mark.concurrency
@pytest.mark.invariant
def test_inv11_parallel_batch_parity_order_and_poisoned_parent_decimal_context() -> None:
    """INV-11: Spawn process-pool outputs strictly equal sequential outputs in input order."""
    mixed_valid = build_mixed_batch_items(20, include_arsc=True, include_risk=True)

    # Inject a corrupted item (binary float in termsheet) and a stale-quote item into the batch
    corrupted_termsheet = dict(mixed_valid[0].termsheet)
    corrupted_termsheet["coupon_rate"] = 0.055  # forbidden binary float
    bad_item = BatchItemSpec(
        item_id="BAD-FLOAT-ITEM",
        termsheet=corrupted_termsheet,
        observations=mixed_valid[0].observations,
        as_of=mixed_valid[0].as_of,
        quality_policy=mixed_valid[0].quality_policy,
        target_data_type=MarketDataType.YIELD,
        emit_receipt=True,
    )
    stale_item = BatchItemSpec(
        item_id="STALE-QUOTE-ITEM",
        termsheet=mixed_valid[1].termsheet,
        observations=mixed_valid[1].observations,
        as_of="2026-03-11T10:30:00+00:00",  # > 24h after observed_at, beyond reject_max_age=600
        quality_policy=mixed_valid[1].quality_policy,
        target_data_type=MarketDataType.YIELD,
        emit_receipt=True,
    )

    items = (*mixed_valid[:5], bad_item, *mixed_valid[5:10], stale_item, *mixed_valid[10:20])

    # Deliberately poison parent process ambient Decimal context before spawning workers
    saved_ctx = decimal.getcontext()
    try:
        decimal.setcontext(Context(prec=4, traps=[Inexact]))
        seq_res = run_batch_valuations(
            items,
            batch_id="INV11-SEQ",
            execution_mode=BatchExecutionMode.SEQUENTIAL,
        )
        pool_res = run_batch_valuations(
            items,
            batch_id="INV11-POOL",
            execution_mode=BatchExecutionMode.PROCESS_POOL,
            workers=2,
        )
    finally:
        decimal.setcontext(saved_ctx)

    assert seq_res.execution_mode_used == BatchExecutionMode.SEQUENTIAL
    assert pool_res.execution_mode_used == BatchExecutionMode.PROCESS_POOL
    assert seq_res.total_items == len(items)
    assert seq_res.succeeded_count == 20
    assert seq_res.failed_count == 2
    assert seq_res.items == pool_res.items

    # Verify strict input index ordering and no success receipt on failed items (PRD §13.3)
    for idx, item_res in enumerate(pool_res.items):
        assert item_res.input_index == idx
        assert item_res.item_id == items[idx].item_id
        if item_res.item_id in {"BAD-FLOAT-ITEM", "STALE-QUOTE-ITEM"}:
            assert item_res.status == "FAILED"
            assert item_res.receipt_dict is None
            assert item_res.receipt_calculation_hash is None
            assert len(item_res.errors) >= 1
        else:
            assert item_res.status == "SUCCEEDED"
            assert item_res.receipt_dict is not None
            assert item_res.dirty_price_per_100 is not None
            assert isinstance(item_res.dirty_price_per_100, Decimal)


@pytest.mark.concurrency
def test_auto_mode_switches_cleanly_at_parallel_threshold() -> None:
    """AUTO mode executes sequentially below threshold and spawns pool at threshold."""
    items = build_mixed_batch_items(12)
    below = run_batch_valuations(
        items, execution_mode=BatchExecutionMode.AUTO, workers=2, parallel_threshold=20
    )
    above = run_batch_valuations(
        items, execution_mode=BatchExecutionMode.AUTO, workers=2, parallel_threshold=10
    )
    assert below.execution_mode_used == BatchExecutionMode.SEQUENTIAL
    assert above.execution_mode_used == BatchExecutionMode.PROCESS_POOL
    assert below.items == above.items


@pytest.mark.concurrency
def test_manifest_parser_isolates_malformed_item_and_rejects_duplicates() -> None:
    """Malformed per-item manifest entries isolate as FAILED without corrupting siblings."""
    items = build_mixed_batch_items(2)
    manifest = to_batch_manifest_dict(items, batch_id="MANIFEST-ISO")
    raw_items_obj = manifest["items"]
    assert isinstance(raw_items_obj, list)
    raw_items = list(raw_items_obj)
    raw_items.append(
        {
            "item_id": "BAD-ITEM-EXTRA-KEY",
            "termsheet": {},
            "market": {},
            "as_of": "not-an-iso-timestamp",
            "quality_policy": {},
            "unknown_key": True,
        }
    )
    manifest["items"] = raw_items
    batch_id, parsed_items = parse_batch_manifest_mapping(manifest)
    res = run_batch_valuations(
        parsed_items, batch_id=batch_id, execution_mode=BatchExecutionMode.SEQUENTIAL
    )
    assert res.total_items == 3
    assert res.succeeded_count == 2
    assert res.failed_count == 1
    assert res.items[2].status == "FAILED"
    assert res.items[2].receipt_dict is None

    # Duplicate item_id at manifest level fails explicitly
    manifest["items"] = [raw_items[0], raw_items[0]]
    with pytest.raises(IndentureError):
        parse_batch_manifest_mapping(manifest)


@pytest.mark.concurrency
@pytest.mark.integration
def test_cli_batch_command_success_partial_failure_and_symlink_refusal(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI `indenture batch` handles full success, partial exit=2, and refuses symlinks."""
    items = build_mixed_batch_items(3)
    manifest_ok = to_batch_manifest_dict(items, batch_id="CLI-BATCH-OK")
    manifest_ok_path = tmp_path / "batch_ok.json"
    manifest_ok_path.write_text(json.dumps(manifest_ok), encoding="utf-8")
    out_ok_path = tmp_path / "batch_ok_out.json"

    exit_ok = main(
        [
            "batch",
            "--manifest",
            str(manifest_ok_path),
            "--mode",
            "SEQUENTIAL",
            "--out",
            str(out_ok_path),
        ]
    )
    payload_ok = json.loads(capsys.readouterr().out)
    assert exit_ok == 0
    assert payload_ok["succeeded_count"] == 3
    assert payload_ok["failed_count"] == 0
    assert out_ok_path.is_file()

    # Partial failure returns exit=2 and still writes per-item status cleanly
    raw_ok_items_obj = manifest_ok["items"]
    assert isinstance(raw_ok_items_obj, list)
    raw_items = list(raw_ok_items_obj)
    bad_entry = dict(raw_items[0])
    bad_entry["item_id"] = "BAD-AS-OF"
    bad_entry["as_of"] = "2026-03-10T10:30:00"  # missing explicit timezone offset
    manifest_partial = {
        "manifest_version": "1.0",
        "batch_id": "CLI-BATCH-PARTIAL",
        "items": [raw_items[0], bad_entry],
    }
    manifest_partial_path = tmp_path / "batch_partial.json"
    manifest_partial_path.write_text(json.dumps(manifest_partial), encoding="utf-8")
    exit_partial = main(
        [
            "batch",
            "--manifest",
            str(manifest_partial_path),
            "--mode",
            "PROCESS_POOL",
            "--workers",
            "2",
        ]
    )
    payload_partial = json.loads(capsys.readouterr().out)
    assert exit_partial == 2
    assert payload_partial["succeeded_count"] == 1
    assert payload_partial["failed_count"] == 1

    # Symlink --out target is refused fail-fast without running batch
    target = tmp_path / "protected.json"
    target.write_text("keep", encoding="utf-8")
    link = tmp_path / "out_link.json"
    link.symlink_to(target)
    exit_sym = main(["batch", "--manifest", str(manifest_ok_path), "--out", str(link)])
    capsys.readouterr()
    assert exit_sym == 1
    assert target.read_text(encoding="utf-8") == "keep"


@pytest.mark.concurrency
def test_custom_decimal_policy_preserved_across_spawn_workers(tmp_path: Path) -> None:
    """Custom DecimalPolicy bounds, clamp, and rounding preserve exact IPC parity."""
    base = build_mixed_batch_items(1)[0]
    custom_policy = DecimalPolicy(
        policy_version="2.0",
        prec=60,
        rounding_mode=RoundingMode.ROUND_HALF_UP,
        emin=-500,
        emax=500,
        clamp=1,
    )
    spec = BatchItemSpec(
        item_id="CUSTOM-POLICY-01",
        termsheet=base.termsheet,
        observations=base.observations,
        as_of=base.as_of,
        quality_policy=base.quality_policy,
        target_data_type=base.target_data_type,
        include_arsc=False,
        include_risk=False,
        emit_receipt=True,
        policy=custom_policy,
    )
    seq_res = run_batch_valuations(
        (spec,), batch_id="CUST-SEQ", execution_mode=BatchExecutionMode.SEQUENTIAL
    )
    pool_res = run_batch_valuations(
        (spec,), batch_id="CUST-POOL", execution_mode=BatchExecutionMode.PROCESS_POOL, workers=2
    )
    assert seq_res.items == pool_res.items
    assert seq_res.items[0].status == "SUCCEEDED"

    # Symlink parent directory for --out is also refused fail-fast
    real_dir = tmp_path / "real_parent"
    real_dir.mkdir()
    sym_parent = tmp_path / "sym_parent"
    sym_parent.symlink_to(real_dir)
    manifest_p = tmp_path / "m.json"
    manifest_p.write_text(
        json.dumps(to_batch_manifest_dict((base,), batch_id="PCHECK")),
        encoding="utf-8",
    )
    assert (
        main(["batch", "--manifest", str(manifest_p), "--out", str(sym_parent / "out.json")]) == 1
    )


@pytest.mark.concurrency
@pytest.mark.integration
def test_cli_batch_lean_ndjson_streaming_supports_compact_large_scale_runs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Chunked NDJSON streaming (--chunk-size) & --lean --ndjson-out preserve item order."""
    items = build_mixed_batch_items(5)
    manifest_dict = to_batch_manifest_dict(items, batch_id="NDJSON-BATCH-01")
    raw_items = manifest_dict["items"]
    assert isinstance(raw_items, list)

    ndjson_in = tmp_path / "batch_stream.ndjson"
    lines = [json.dumps({"manifest_version": "1.0", "batch_id": "NDJSON-STREAM-01"})]
    lines.extend(json.dumps(item) for item in raw_items)
    ndjson_in.write_text("\n".join(lines) + "\n", encoding="utf-8")

    ndjson_out = tmp_path / "batch_out.ndjson"
    exit_code = main(
        [
            "batch",
            "--manifest",
            str(ndjson_in),
            "--mode",
            "SEQUENTIAL",
            "--lean",
            "--ndjson-out",
            "--chunk-size",
            "2",
            "--out",
            str(ndjson_out),
        ]
    )
    summary_stdout = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert summary_stdout["batch_id"] == "NDJSON-STREAM-01"
    assert summary_stdout["total_items"] == 5
    assert summary_stdout["succeeded_count"] == 5
    assert summary_stdout["chunk_size"] == 2
    assert summary_stdout["lean"] is True

    out_lines = [json.loads(line) for line in ndjson_out.read_text(encoding="utf-8").splitlines()]
    assert len(out_lines) == 7
    assert out_lines[0]["record_type"] == "batch_header"
    assert out_lines[-1]["record_type"] == "batch_summary"
    for idx, item_row in enumerate(out_lines[1:-1]):
        assert "receipt" not in item_row
        assert item_row["input_index"] == idx
        assert item_row["status"] == "SUCCEEDED"
        assert item_row["dirty_price_per_100"] is not None

    # Streamed chunked pool execution matches single-call run_batch_valuations byte-for-byte
    from indenture.batch import BatchItemResult, iter_batch_chunk_valuations

    lean_specs = [replace(item, emit_receipt=False) for item in items]
    ref_pool = run_batch_valuations(
        lean_specs,
        batch_id="REF-STREAM-PARITY",
        execution_mode=BatchExecutionMode.PROCESS_POOL,
        workers=2,
    )
    streamed_items: list[BatchItemResult] = []
    for _mode, _workers, ch_res in iter_batch_chunk_valuations(
        (lean_specs[i : i + 2] for i in range(0, len(lean_specs), 2)),
        execution_mode=BatchExecutionMode.PROCESS_POOL,
        workers=2,
    ):
        streamed_items.extend(ch_res)
    assert tuple(streamed_items) == ref_pool.items

    # Hardened CLI NDJSON security & streaming regression tests
    # (a) JSON input with --ndjson-out emits unified batch_header -> items -> batch_summary
    json_in = tmp_path / "batch_in.json"
    json_in.write_text(json.dumps(manifest_dict), encoding="utf-8")
    ndjson_from_json = tmp_path / "from_json.ndjson"
    assert (
        main(
            [
                "batch",
                "--manifest",
                str(json_in),
                "--input-format",
                "json",
                "--mode",
                "SEQUENTIAL",
                "--lean",
                "--ndjson-out",
                "--out",
                str(ndjson_from_json),
            ]
        )
        == 0
    )
    capsys.readouterr()
    jlines = [json.loads(ln) for ln in ndjson_from_json.read_text(encoding="utf-8").splitlines()]
    assert jlines[0]["record_type"] == "batch_header"
    assert jlines[-1]["record_type"] == "batch_summary"
    assert len(jlines) == 7

    # (b) Symlink NDJSON input & output refused cleanly (O_NOFOLLOW)
    sym_in = tmp_path / "sym_in.ndjson"
    sym_in.symlink_to(ndjson_in)
    assert main(["batch", "--manifest", str(sym_in), "--input-format", "ndjson"]) == 1
    sym_err = json.loads(capsys.readouterr().out)
    assert sym_err["errors"][0]["code"] == "INPUT_FILE_ERROR"

    real_out = tmp_path / "real_out.json"
    sym_out = tmp_path / "sym_out.json"
    sym_out.symlink_to(real_out)
    assert main(["batch", "--manifest", str(json_in), "--out", str(sym_out)]) == 1
    capsys.readouterr()
    assert not real_out.exists()

    # (c) Oversized NDJSON line (> 1 MiB) emits structured batch_error on stdout NDJSON stream
    huge_ndjson = tmp_path / "huge_line.ndjson"
    huge_ndjson.write_bytes(b'{"item_id":"H","pad":"' + (b"x" * (1024 * 1024 + 64)) + b'"}\n')
    assert (
        main(
            [
                "batch",
                "--manifest",
                str(huge_ndjson),
                "--input-format",
                "ndjson",
                "--ndjson-out",
            ]
        )
        == 1
    )
    stream_lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    err_rec = json.loads(stream_lines[-1])
    assert err_rec["record_type"] == "batch_error"
    assert err_rec["status"] == "ERROR"


@pytest.mark.concurrency
def test_disk_backed_id_index_maintains_bounded_memory_and_exact_uniqueness() -> None:
    """DiskBackedItemIdIndex bounds pending RAM <= flush_threshold while keeping exact lookup."""
    from indenture.batch import DiskBackedItemIdIndex

    temp_db: Path | None = None
    with DiskBackedItemIdIndex(flush_threshold=16) as idx:
        temp_db = Path(idx._db_path)
        assert temp_db.is_file()
        for i in range(100):
            key = f"ITEM-{i:04d}"
            assert key not in idx
            idx.add(key)
            assert idx.pending_buffer_size < 16
        assert len(idx) == 100
        # Previously flushed items and in-buffer items both report exact membership
        assert "ITEM-0000" in idx
        assert "ITEM-0050" in idx
        assert "ITEM-0099" in idx
        assert "ITEM-MISSING" not in idx
        # Re-adding an already flushed ID is idempotent
        idx.add("ITEM-0000")
        assert len(idx) == 100
    assert temp_db is not None
    assert not temp_db.exists()


@pytest.mark.concurrency
@pytest.mark.integration
def test_ndjson_streaming_enforces_within_chunk_cross_chunk_duplicates_and_parity(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """NDJSON CLI streaming rejects within/cross-chunk duplicates & keeps error isolation/parity."""
    items = build_mixed_batch_items(6, include_risk=False, emit_receipt=False)
    manifest_dict = to_batch_manifest_dict(items, batch_id="NDJSON-DUP-CHECK")
    raw_items_obj = manifest_dict["items"]
    assert isinstance(raw_items_obj, list)
    raw_items: list[dict[str, object]] = [dict(r) for r in raw_items_obj]

    # 1. Within-chunk duplicate inside chunk 1 (chunk_size=3, items[0] and items[2] share item_id)
    within_rows = list(raw_items[:4])
    within_rows[2] = dict(within_rows[2], item_id=within_rows[0]["item_id"])
    within_ndjson = tmp_path / "within_dup.ndjson"
    within_ndjson.write_text(
        "\n".join(json.dumps(r) for r in within_rows) + "\n",
        encoding="utf-8",
    )
    within_out = tmp_path / "within_out.ndjson"
    exit_within = main(
        [
            "batch",
            "--manifest",
            str(within_ndjson),
            "--input-format",
            "ndjson",
            "--chunk-size",
            "3",
            "--lean",
            "--ndjson-out",
            "--out",
            str(within_out),
        ]
    )
    within_stdout = capsys.readouterr().out
    assert exit_within == 1
    assert "Duplicate batch item_id" in within_stdout
    assert not within_out.exists()

    # 2. Cross-chunk duplicate: chunk 1 item[0] vs chunk 3 invalid item[4] (chunk_size=2)
    cross_rows = [dict(r) for r in raw_items]
    cross_rows[4] = {
        "item_id": cross_rows[0]["item_id"],
        "unexpected_broken_payload": True,
    }
    cross_ndjson = tmp_path / "cross_dup.ndjson"
    cross_ndjson.write_text(
        "\n".join(json.dumps(r) for r in cross_rows) + "\n",
        encoding="utf-8",
    )
    cross_out = tmp_path / "cross_out.ndjson"
    exit_cross = main(
        [
            "batch",
            "--manifest",
            str(cross_ndjson),
            "--input-format",
            "ndjson",
            "--chunk-size",
            "2",
            "--lean",
            "--ndjson-out",
            "--out",
            str(cross_out),
        ]
    )
    cross_stdout = capsys.readouterr().out
    assert exit_cross == 1
    assert "Duplicate batch item_id" in cross_stdout
    assert not cross_out.exists()

    # 3. Direct iter_batch_chunk_valuations rejects cross-chunk duplicates deterministically
    from indenture.batch import iter_batch_chunk_valuations

    dup_chunks = (items[:2], items[2:4], (items[0], items[4]))
    with pytest.raises(IndentureError) as exc_dup:
        list(iter_batch_chunk_valuations(dup_chunks, execution_mode=BatchExecutionMode.SEQUENTIAL))
    assert exc_dup.value.details[0].code.value == "INVALID_INPUT_TYPE"
    assert "Duplicate batch item_id" in exc_dup.value.details[0].message

    # 4. Non-duplicate invalid item in NDJSON preserves error isolation & seq/pool INV-11 parity
    isolated_rows = [dict(r) for r in raw_items]
    isolated_rows[2] = {
        "item_id": "ISOLATED-INVALID-02",
        "bad_key": "rejected",
    }
    iso_ndjson = tmp_path / "isolated_stream.ndjson"
    iso_ndjson.write_text(
        "\n".join(json.dumps(r) for r in isolated_rows) + "\n",
        encoding="utf-8",
    )
    seq_out = tmp_path / "seq_iso.ndjson"
    pool_out = tmp_path / "pool_iso.ndjson"
    exit_seq = main(
        [
            "batch",
            "--manifest",
            str(iso_ndjson),
            "--input-format",
            "ndjson",
            "--mode",
            "SEQUENTIAL",
            "--chunk-size",
            "2",
            "--lean",
            "--ndjson-out",
            "--out",
            str(seq_out),
        ]
    )
    capsys.readouterr()
    exit_pool = main(
        [
            "batch",
            "--manifest",
            str(iso_ndjson),
            "--input-format",
            "ndjson",
            "--mode",
            "PROCESS_POOL",
            "--workers",
            "2",
            "--chunk-size",
            "2",
            "--lean",
            "--ndjson-out",
            "--out",
            str(pool_out),
        ]
    )
    capsys.readouterr()
    assert exit_seq == 2
    assert exit_pool == 2
    seq_lines = [json.loads(ln) for ln in seq_out.read_text(encoding="utf-8").splitlines()]
    pool_lines = [json.loads(ln) for ln in pool_out.read_text(encoding="utf-8").splitlines()]
    # Item lines and counts match deterministically across SEQUENTIAL and PROCESS_POOL
    assert seq_lines[1:-1] == pool_lines[1:-1]
    assert seq_lines[-1]["succeeded_count"] == 5
    assert seq_lines[-1]["failed_count"] == 1
    assert seq_lines[3]["status"] == "FAILED"
    assert seq_lines[3].get("receipt") is None
