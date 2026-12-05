"""Adversarial malformed, oversized, type-confused, and financial-extreme boundary tests."""

from __future__ import annotations

import json
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.cli import main
from indenture.compiler import compile_term_sheet, compile_term_sheet_batch
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain import (
    ArscStatus,
    DayCountConvention,
    ErrorCode,
    IndentureError,
    ReplayOutcome,
    canonical_decimal_str,
    canonical_output_decimal_str,
    parse_strict_decimal,
)
from indenture.numerics import DecimalPolicy, build_decimal_context, round_to_tick
from indenture.pricing import certify_forward_price_stability, price_bond_from_yield
from indenture.replay import verify_and_replay_receipt
from indenture.schedule import compile_schedule


@pytest.mark.adversarial
def test_adversarial_cli_and_file_hygiene(
    tmp_path: Path,
    valid_bullet_termsheet_dict: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Reject >5MiB files, deep nesting, duplicate keys, NaN constants, bad UTF-8, & symlinks."""
    # 1. Oversized file (> 5 MiB limit)
    huge_file = tmp_path / "huge.json"
    huge_file.write_bytes(b"{" + b" " * (5 * 1024 * 1024 + 32) + b"}")
    assert main(["validate", "--termsheet", str(huge_file)]) == 1
    err_huge = json.loads(capsys.readouterr().out)
    assert err_huge["errors"][0]["code"] == ErrorCode.INPUT_FILE_ERROR.value

    # 2. Deep nesting triggering RecursionError
    nested = tmp_path / "deep.json"
    nested.write_text(("[" * 2000) + "0" + ("]" * 2000), encoding="utf-8")
    assert main(["validate", "--termsheet", str(nested)]) == 1
    capsys.readouterr()

    # 3. Duplicate JSON keys rejected cleanly
    dup_file = tmp_path / "dup.json"
    dup_file.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    assert main(["validate", "--termsheet", str(dup_file)]) == 1
    capsys.readouterr()

    # 4. Bare NaN / Infinity JSON constants rejected cleanly
    for const in ("NaN", "Infinity", "-Infinity"):
        bad_const = tmp_path / f"const_{const}.json"
        bad_const.write_text(f'{{"coupon_rate": {const}}}', encoding="utf-8")
        assert main(["validate", "--termsheet", str(bad_const)]) == 1
        capsys.readouterr()

    # 5. Invalid UTF-8 bytes & non-object JSON array root
    bad_bytes = tmp_path / "bad_utf8.json"
    bad_bytes.write_bytes(b"\xff\xfe\x00\x00")
    assert main(["validate", "--termsheet", str(bad_bytes)]) == 1
    capsys.readouterr()

    arr_file = tmp_path / "array.json"
    arr_file.write_text("[1, 2, 3]", encoding="utf-8")
    assert main(["validate", "--termsheet", str(arr_file)]) == 1
    capsys.readouterr()

    # 6. Directory & symlink paths (including dangling symlink) rejected cleanly
    assert main(["validate", "--termsheet", str(tmp_path)]) == 1
    capsys.readouterr()
    assert main(["replay", "--receipt", str(tmp_path)]) == 1
    capsys.readouterr()

    ts_good = tmp_path / "ts_good.json"
    mkt_good = tmp_path / "mkt_good.json"
    ts_good.write_text(json.dumps(valid_bullet_termsheet_dict), encoding="utf-8")
    mkt_good.write_text(
        json.dumps(
            {
                "snapshot_schema_version": "1.0",
                "snapshot_id": "SNAP-ADV-SYM",
                "instrument_id": valid_bullet_termsheet_dict["instrument_id"],
                "observed_at": "2026-02-10T10:29:00+00:00",
                "received_at": "2026-02-10T10:29:30+00:00",
                "data_type": "YIELD",
                "value": "0.0725",
                "unit": "DECIMAL_ANNUAL_YIELD",
                "currency": valid_bullet_termsheet_dict["currency"],
                "source": "ADV_FEED",
                "quality_metadata": {
                    "is_synthetic": True,
                    "quality_policy_id": "ADV_POL",
                    "quality_policy_version": "1.0",
                },
            }
        ),
        encoding="utf-8",
    )
    existing_target = tmp_path / "existing_target.json"
    existing_target.write_text("KEEP", encoding="utf-8")
    live_link = tmp_path / "live_out.json"
    live_link.symlink_to(existing_target)
    dangling_link = tmp_path / "dangling_out.json"
    dangling_link.symlink_to(tmp_path / "missing_target.json")

    for bad_out in (live_link, dangling_link):
        assert (
            main(
                [
                    "price",
                    "--termsheet",
                    str(ts_good),
                    "--market",
                    str(mkt_good),
                    "--as-of",
                    "2026-02-10T10:30:00+00:00",
                    "--warn-age-seconds",
                    "120",
                    "--reject-age-seconds",
                    "600",
                    "--out",
                    str(bad_out),
                ]
            )
            == 1
        )
        capsys.readouterr()
    assert existing_target.read_text(encoding="utf-8") == "KEEP"
    assert not (tmp_path / "missing_target.json").exists()

    bad_policy = tmp_path / "bad_policy.json"
    bad_policy.write_text('{"policy_id": "X"}', encoding="utf-8")
    assert (
        main(
            [
                "price",
                "--termsheet",
                str(ts_good),
                "--market",
                str(mkt_good),
                "--as-of",
                "2026-02-10T10:30:00+00:00",
                "--policy",
                str(bad_policy),
            ]
        )
        == 1
    )
    capsys.readouterr()

    # Empty --trusted-digest is rejected cleanly
    assert main(["verify", "--receipt", str(ts_good), "--trusted-digest", ""]) == 1
    capsys.readouterr()

    # 7. Replay handles corrupted/non-mapping structures safely
    assert verify_and_replay_receipt(["not", "a", "receipt"]).outcome == ReplayOutcome.MISMATCH  # type: ignore[arg-type]


@pytest.mark.adversarial
def test_adversarial_decimal_unicode_oversized_and_type_confusion(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Reject underscores, sci-notation strings, Unicode digits, 5000-digit ints, & bools."""
    bad_inputs: list[object] = [
        1.5,
        True,
        False,
        "1_000",
        "1e-4",
        "1E+2",
        "\u0661\u0660\u0660.\u0665",  # Arabic-Indic digits
        "\uff11\uff10\uff10",  # Fullwidth digits
        "1" + ("0" * 5000),  # Oversized integer string DoS attempt
        "0." + ("1" * 100),  # > 64 fractional digits for untrusted scalar boundary
        "NaN",
        "Infinity",
        "-Infinity",
        "",
        "   ",
        None,
    ]
    for bad in bad_inputs:
        with pytest.raises(IndentureError):
            parse_strict_decimal(bad, field_path="adversarial")

    # Unknown nested term-sheet keys & missing required conventions
    extra = deepcopy(valid_bullet_termsheet_dict)
    extra["schedule"]["secret_flag"] = True
    with pytest.raises(IndentureError) as exc_extra:
        compile_term_sheet(extra)
    assert exc_extra.value.details[0].code == ErrorCode.UNKNOWN_FIELD_FORBIDDEN

    missing = deepcopy(valid_bullet_termsheet_dict)
    del missing["accrual_day_count"]
    with pytest.raises(IndentureError) as exc_miss:
        compile_term_sheet(missing)
    assert exc_miss.value.details[0].code == ErrorCode.MISSING_REQUIRED_TERM

    # Mixed valid + adversarial batch isolates failures per item index cleanly
    bad_face = deepcopy(valid_bullet_termsheet_dict)
    bad_face["face_value_per_unit"] = 100.0  # binary float!
    batch_res = compile_term_sheet_batch([valid_bullet_termsheet_dict, bad_face, missing])
    assert batch_res.success_count == 1
    assert batch_res.failure_count == 2
    assert batch_res.items[0].ok and batch_res.items[0].index == 0
    assert not batch_res.items[1].ok and batch_res.items[1].index == 1
    assert not batch_res.items[2].ok and batch_res.items[2].index == 2


@pytest.mark.adversarial
def test_adversarial_extreme_financial_regimes(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Test extreme notional, 50-year monthly bond, near-singularity yields, & tiny ticks."""
    # 1. 50-year monthly bond (600 coupon events) + ultra-large notional (10^15)
    long_raw = deepcopy(valid_bullet_termsheet_dict)
    long_raw["instrument_id"] = "EXTREME-50Y-MONTHLY"
    long_raw["face_value_per_unit"] = "1000000000000000"  # 10^15
    long_raw["coupon_rate"] = "0"  # 0% coupon bullet
    long_raw["coupon_frequency_per_year"] = 12
    long_raw["issue_date"] = "2025-01-15"
    long_raw["accrual_start_date"] = "2025-01-15"
    long_raw["first_coupon_date"] = None
    long_raw["last_coupon_date"] = None
    long_raw["maturity_date"] = "2075-01-15"
    long_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    long_raw["accrual_day_count"] = DayCountConvention.ACT_365F.value
    long_raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_365F.value
    long_raw["yield_convention"]["compounding_frequency_per_year"] = 12
    long_raw["quote"]["tick"] = "0.000000000001"  # 10^-12 ultra-fine tick

    c_long = compile_term_sheet(long_raw).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        c_long.schedule.calendar_id, c_long.schedule.calendar_version
    )
    sched = compile_schedule(c_long, cal)
    assert len(sched.periods) == 600
    ledger = generate_cash_flows(c_long, sched)
    assert len(ledger.events) == 600
    val_high = price_bond_from_yield(c_long, sched, ledger, "25.0")  # deep distressed +2500% yield
    assert val_high.dirty_price_per_100 >= Decimal("0")
    ctx_50 = build_decimal_context(val_high.decimal_policy)
    assert val_high.dirty_consideration == ctx_50.multiply(
        val_high.dirty_price_per_100, Decimal("10000000000000")
    )

    # 2. Extreme ARSC near compounding singularity (-1.9999 on freq=2) under tight overflow guard
    sing_raw = deepcopy(valid_bullet_termsheet_dict)
    sing_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    sing_raw["accrual_day_count"] = DayCountConvention.ACT_365F.value
    sing_raw["yield_convention"]["time_basis"] = DayCountConvention.ACT_365F.value
    c_sing = compile_term_sheet(sing_raw).contract
    s_sing = compile_schedule(c_sing, cal)
    l_sing = generate_cash_flows(c_sing, s_sing)
    cert_ovf = certify_forward_price_stability(
        c_sing,
        s_sing,
        l_sing,
        "-1.9999999",
        base_policy=DecimalPolicy(prec=50, emin=-3, emax=3),
    )
    assert cert_ovf.status == ArscStatus.ROUNDING_UNRESOLVED

    # 3. Canonical & rounding formatters handle >4300-digit / tiny inputs safely
    tiny = round_to_tick(Decimal("1e-500"), Decimal("1e-12"), c_long.quote.rounding_mode)
    assert tiny == Decimal("0")
    huge_arsc = Decimal("1" + ("0" * 4400) + ".123")
    assert round_to_tick(huge_arsc, Decimal("1"), c_long.quote.rounding_mode) == Decimal(
        "1" + ("0" * 4400)
    )
    assert canonical_decimal_str(Decimal("-0.0000")) == "0"
    assert canonical_output_decimal_str(Decimal("-0.0000")) == "0"

    # 4. Security & DoS bounds: JSON depth > 64, >200Y tenor, Year 10000, tick exponent gap
    from indenture.domain import canonical_json_encode
    from indenture.json_boundary import (
        decode_strict_json_object_bytes,
        normalize_json_decimals_for_wire,
    )

    nested_bytes = (b'{"a":' * 80) + b"1" + (b"}" * 80)
    with pytest.raises(IndentureError) as exc_depth:
        normalize_json_decimals_for_wire(
            decode_strict_json_object_bytes(nested_bytes, max_bytes=1024 * 1024, field_path="body")
        )
    assert exc_depth.value.details[0].code in {
        ErrorCode.INPUT_FILE_ERROR,
        ErrorCode.INVALID_INPUT_TYPE,
    }

    deep_py: dict[str, Any] = {"leaf": "1"}
    for _ in range(70):
        deep_py = {"k": deep_py}
    with pytest.raises(ValueError, match="depth limit"):
        canonical_json_encode(deep_py)

    too_long = deepcopy(valid_bullet_termsheet_dict)
    too_long["issue_date"] = "2025-01-15"
    too_long["accrual_start_date"] = "2025-01-15"
    too_long["maturity_date"] = "2300-01-15"  # > 73,050 days / ~200Y DoS bound
    with pytest.raises(IndentureError) as exc_long:
        compile_term_sheet(too_long)
    assert exc_long.value.details[0].code == ErrorCode.INVALID_DATE_ORDER

    y9999_bond = deepcopy(valid_bullet_termsheet_dict)
    y9999_bond["issue_date"] = "9999-06-15"
    y9999_bond["accrual_start_date"] = "9999-06-15"
    y9999_bond["first_coupon_date"] = None
    y9999_bond["last_coupon_date"] = None
    y9999_bond["maturity_date"] = "9999-12-31"
    y9999_bond["settlement"]["settlement_date"] = "9999-06-15"
    y9999_bond["schedule"]["generation_direction"] = "FORWARD"
    y9999_bond["schedule"]["stub_rule"] = "SHORT_FINAL"
    y9999_bond["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    c_9999 = compile_term_sheet(y9999_bond).contract
    with pytest.raises(IndentureError) as exc_y10k:
        compile_schedule(c_9999, cal)
    assert exc_y10k.value.details[0].code == ErrorCode.INVALID_SCHEDULE_STUB

    with pytest.raises(IndentureError) as exc_gap:
        round_to_tick(Decimal("1E20000"), Decimal("0.0001"), c_long.quote.rounding_mode)
    assert exc_gap.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE
