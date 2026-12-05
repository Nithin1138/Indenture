"""Comprehensive API tests covering validation, parity, decimal precision, errors, and security."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from indenture import __version__
from indenture.api.app import app
from indenture.api.dependencies import MAX_HTTP_BATCH_ITEMS, MAX_HTTP_REQUEST_BYTES
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.domain.decimals import canonical_output_decimal_str
from indenture.marketdata import build_validated_snapshot
from indenture.marketdata.policy_parser import parse_quality_policy_mapping
from indenture.pricing import value_bond_from_snapshot
from indenture.risk import calculate_risk_metrics
from indenture.schedule import compile_schedule
from indenture.schema import parse_market_snapshot

_CLIENT = TestClient(app)


def _load_fixture(repo_root: Path, rel_path: str) -> dict[str, Any]:
    raw = json.loads((repo_root / rel_path).read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    return raw


@pytest.mark.api
def test_health_capabilities_fixtures_and_openapi(repo_root: Path) -> None:
    """System metadata, allow-listed fixtures, and OpenAPI docs must expose explicit scope."""
    health_resp = _CLIENT.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.headers.get("x-content-type-options") == "nosniff"
    assert health_resp.headers.get("cache-control") == "no-store"
    health = health_resp.json()
    assert health["status"] == "OK"
    assert health["product"] == "Indenture"
    assert health["version"] == __version__

    cap_resp = _CLIENT.get("/api/v1/capabilities")
    assert cap_resp.status_code == 200
    caps = cap_resp.json()
    assert caps["instrument_types"] == ["FIXED_RATE_BULLET", "ZERO_COUPON"]
    assert "ACT_ACT_ICMA" in caps["day_count_conventions"]
    assert caps["max_http_batch_items"] == MAX_HTTP_BATCH_ITEMS
    assert caps["max_http_request_bytes"] == MAX_HTTP_REQUEST_BYTES
    assert len(caps["unsupported_scope_notice"]) >= 3

    list_resp = _CLIENT.get("/api/v1/fixtures")
    assert list_resp.status_code == 200
    fixtures = list_resp.json()["fixtures"]
    fixture_ids = {item["fixture_id"] for item in fixtures}
    assert "bond_regular_usd_5y" in fixture_ids

    detail_resp = _CLIENT.get("/api/v1/fixtures/bond_regular_usd_5y")
    assert detail_resp.status_code == 200
    expected_bond = _load_fixture(repo_root, "fixtures/bonds/regular_usd_5y.json")
    assert detail_resp.json()["payload"] == expected_bond

    missing_resp = _CLIENT.get("/api/v1/fixtures/nonexistent_id")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error_category"] == "INPUT_ERROR"

    traversal_resp = _CLIENT.get("/api/v1/fixtures/..%2F..%2Fpyproject.toml")
    assert traversal_resp.status_code == 404

    openapi_resp = _CLIENT.get("/openapi.json")
    assert openapi_resp.status_code == 200
    paths = openapi_resp.json()["paths"]
    for expected_path in (
        "/api/v1/health",
        "/api/v1/capabilities",
        "/api/v1/fixtures",
        "/api/v1/termsheets/validate",
        "/api/v1/valuations/price",
        "/api/v1/valuations/batch",
        "/api/v1/demand/observed",
        "/api/v1/demand/orderbook",
        "/api/v1/receipts/verify",
        "/api/v1/receipts/replay",
        "/api/v1/research/run",
        "/api/v1/research/benchmarks",
    ):
        assert expected_path in paths


@pytest.mark.api
def test_termsheet_validate_accepts_valid_and_reports_structured_errors(repo_root: Path) -> None:
    """Contract validation returns canonical contract on valid input and explicit field errors."""
    bond = _load_fixture(repo_root, "fixtures/bonds/regular_usd_5y.json")

    ok_resp = _CLIENT.post("/api/v1/termsheets/validate", json={"termsheet": bond})
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["status"] == "VALID"
    assert ok_data["instrument_id"] == bond["instrument_id"]
    assert ok_data["convention_fingerprint"].startswith("sha256:")
    assert ok_data["errors"] == []

    bad_bond = copy.deepcopy(bond)
    del bad_bond["accrual_day_count"]
    inv_resp = _CLIENT.post("/api/v1/termsheets/validate", json={"termsheet": bad_bond})
    assert inv_resp.status_code == 200
    inv_data = inv_resp.json()
    assert inv_data["status"] == "INVALID"
    assert len(inv_data["errors"]) >= 1
    assert any("accrual_day_count" in str(err["field_path"]) for err in inv_data["errors"])


@pytest.mark.api
def test_valuation_price_matches_engine_and_preserves_decimal_strings(repo_root: Path) -> None:
    """API valuation must match direct Python engine execution bit-for-bit with string decimals."""
    bond = _load_fixture(repo_root, "fixtures/bonds/regular_usd_5y.json")
    market = _load_fixture(repo_root, "fixtures/market/regular_usd_yield.json")
    policy = _load_fixture(repo_root, "fixtures/policy/explicit_market_policy.json")
    as_of = "2026-03-10T10:30:00+00:00"

    resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": bond,
            "market": market,
            "as_of": as_of,
            "policy": policy,
            "include_arsc": True,
            "include_risk": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "SUCCEEDED"
    assert data["trust_gate"]["trust_status"] == "ACCEPT"
    assert data["arsc_certificate"]["status"] == "STABLE"
    assert isinstance(data["valuation"]["dirty_price_per_100"], str)
    assert isinstance(data["valuation"]["clean_price_per_100"], str)
    assert isinstance(data["risk_metrics"]["modified_duration_years"], str)

    # Compare directly against Python engine call
    compiled = compile_term_sheet(bond)
    contract = compiled.contract
    sched_cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, sched_cal, None)
    ledger = generate_cash_flows(contract, sched)
    snap, _ = build_validated_snapshot(
        contract,
        [parse_market_snapshot(market)],
        policy=parse_quality_policy_mapping(policy),
        as_of=parse_market_snapshot(market).received_at.replace(minute=30, second=0),
    )
    eng_val = value_bond_from_snapshot(contract, sched, ledger, snap, include_arsc=True)
    eng_risk = calculate_risk_metrics(contract, sched, ledger, eng_val.valuation.yield_annual)

    assert data["valuation"]["dirty_price_per_100"] == canonical_output_decimal_str(
        eng_val.valuation.dirty_price_per_100
    )
    assert data["valuation"]["clean_price_per_100"] == canonical_output_decimal_str(
        eng_val.valuation.clean_price_per_100
    )
    assert data["risk_metrics"]["dv01_per_100"] == canonical_output_decimal_str(
        eng_risk.dv01_per_100
    )
    assert len(data["valuation"]["cash_flow_traces"]) == len(eng_val.valuation.cash_flow_traces)

    # Multi-observation list input works cleanly
    list_mkt_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": bond,
            "market": [market],
            "as_of": "2026-03-10T10:33:05+00:00",
            "policy": policy,
            "include_arsc": False,
            "include_risk": False,
        },
    )
    assert list_mkt_resp.status_code == 200
    assert list_mkt_resp.json()["trust_gate"]["trust_status"] == "WARN"
    assert list_mkt_resp.json()["risk_metrics"] is None


@pytest.mark.api
def test_valuation_rejects_floats_unsupported_instruments_and_arsc_on_price(
    repo_root: Path,
) -> None:
    """Boundary guards accept lossless JSON numbers and reject unsafe inputs & ARSC on price."""
    bond = _load_fixture(repo_root, "fixtures/bonds/regular_usd_5y.json")
    market = _load_fixture(repo_root, "fixtures/market/regular_usd_yield.json")
    policy = _load_fixture(repo_root, "fixtures/policy/explicit_market_policy.json")
    as_of = "2026-03-10T10:30:00+00:00"

    # Canonical string baseline vs raw JSON numeric literal parity
    base_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={"termsheet": bond, "market": market, "as_of": as_of, "policy": policy},
    )
    assert base_resp.status_code == 200

    json_num_bond = copy.deepcopy(bond)
    json_num_bond["coupon_rate"] = 0.055
    json_num_bond["face_value_per_unit"] = 1000.0
    json_num_mkt = copy.deepcopy(market)
    json_num_mkt["value"] = 0.0525
    num_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": json_num_bond,
            "market": json_num_mkt,
            "as_of": as_of,
            "policy": policy,
        },
    )
    assert num_resp.status_code == 200
    assert (
        num_resp.json()["valuation"]["dirty_price_per_100"]
        == base_resp.json()["valuation"]["dirty_price_per_100"]
    )
    assert (
        num_resp.json()["receipt"]["calculation_hash"]
        == base_resp.json()["receipt"]["calculation_hash"]
    )

    # Out-of-bounds scientific JSON float rejected cleanly
    extreme_bond = copy.deepcopy(bond)
    extreme_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        content=json.dumps(
            {
                "termsheet": {**extreme_bond, "coupon_rate": 1e500},
                "market": market,
                "as_of": as_of,
                "policy": policy,
            },
            allow_nan=True,
        ),
        headers={"content-type": "application/json"},
    )
    assert extreme_resp.status_code == 400
    assert extreme_resp.json()["status"] == "ERROR"
    assert extreme_resp.json()["error_category"] == "INPUT_ERROR"

    # Unsupported instrument rejected cleanly
    callable_bond = copy.deepcopy(bond)
    callable_bond["instrument_type"] = "CALLABLE_BOND"
    unsup_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": callable_bond,
            "market": market,
            "as_of": as_of,
            "policy": policy,
        },
    )
    assert unsup_resp.status_code == 422
    assert unsup_resp.json()["status"] == "ERROR"

    # ARSC explicitly disallowed on inverse price solve
    clean_mkt = copy.deepcopy(market)
    clean_mkt["data_type"] = "CLEAN_PRICE"
    clean_mkt["unit"] = "PER_100_FACE"
    clean_mkt["value"] = "101.0000"
    arsc_price_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": bond,
            "market": clean_mkt,
            "as_of": as_of,
            "policy": policy,
            "include_arsc": True,
        },
    )
    assert arsc_price_resp.status_code == 422
    assert any(
        err["code"] == "UNSUPPORTED_CONVENTION_CONTEXT" for err in arsc_price_resp.json()["errors"]
    )

    # Stale observation triggers trust-gate REJECT
    stale_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": bond,
            "market": market,
            "as_of": "2026-03-10T11:00:00+00:00",
            "policy": policy,
        },
    )
    assert stale_resp.status_code == 422
    assert any(err["code"] == "STALE_MARKET_DATA" for err in stale_resp.json()["errors"])

    # Successful CLEAN_PRICE reverse solve
    solve_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": bond,
            "market": clean_mkt,
            "as_of": as_of,
            "policy": policy,
            "include_arsc": False,
        },
    )
    assert solve_resp.status_code == 200
    assert solve_resp.json()["valuation"]["solve_result"]["status"] == "CONVERGED"


@pytest.mark.api
def test_receipt_verify_and_replay_roundtrip_and_tamper_detection(repo_root: Path) -> None:
    """Verify & replay must detect tampering, trusted digest mismatches, and bad versions."""
    bond = _load_fixture(repo_root, "fixtures/bonds/regular_usd_5y.json")
    market = _load_fixture(repo_root, "fixtures/market/regular_usd_yield.json")
    policy = _load_fixture(repo_root, "fixtures/policy/explicit_market_policy.json")

    price_resp = _CLIENT.post(
        "/api/v1/valuations/price",
        json={
            "termsheet": bond,
            "market": market,
            "as_of": "2026-03-10T10:30:00+00:00",
            "policy": policy,
            "include_arsc": True,
            "include_risk": True,
        },
    )
    assert price_resp.status_code == 200
    receipt = price_resp.json()["receipt"]
    calc_hash = receipt["calculation_hash"]

    verify_ok = _CLIENT.post(
        "/api/v1/receipts/verify",
        json={"receipt": receipt, "trusted_digest": calc_hash},
    )
    assert verify_ok.status_code == 200
    vdata = verify_ok.json()
    assert vdata["outcome"] == "VERIFIED"
    assert vdata["verification_mode"] == "DIGEST_INTEGRITY_ONLY"
    assert vdata["trusted_digest_matches"] is True
    assert "do not authenticate" in vdata["integrity_notice"] or (
        "independently stored" in vdata["integrity_notice"]
    )

    replay_ok = _CLIENT.post(
        "/api/v1/receipts/replay",
        json={"receipt": receipt, "trusted_digest": calc_hash},
    )
    assert replay_ok.status_code == 200
    rdata = replay_ok.json()
    assert rdata["outcome"] == "VERIFIED"
    assert rdata["verification_mode"] == "FULL_DETERMINISTIC_REPLAY"
    assert len(rdata["stage_comparisons"]) == 7
    assert all(stage["matches"] is True for stage in rdata["stage_comparisons"])

    # Tamper valuation result inside receipt without updating hashes -> MISMATCH
    tampered = copy.deepcopy(receipt)
    tampered["calculation_payload"]["valuation_result"]["dirty_price_per_100"] = "999.0000"
    replay_bad = _CLIENT.post("/api/v1/receipts/replay", json={"receipt": tampered})
    assert replay_bad.status_code == 200
    assert replay_bad.json()["outcome"] == "MISMATCH"
    assert len(replay_bad.json()["mismatches"]) >= 1

    # Trusted digest mismatch & invalid format check
    bad_fmt = _CLIENT.post(
        "/api/v1/receipts/verify",
        json={"receipt": receipt, "trusted_digest": "not-a-digest"},
    )
    assert bad_fmt.status_code == 422

    wrong_digest = "sha256:" + ("0" * 64)
    digest_bad = _CLIENT.post(
        "/api/v1/receipts/verify",
        json={"receipt": receipt, "trusted_digest": wrong_digest},
    )
    assert digest_bad.status_code == 200
    assert digest_bad.json()["outcome"] == "MISMATCH"
    assert digest_bad.json()["trusted_digest_matches"] is False

    # Unsupported engine version -> UNSUPPORTED_VERSION
    old_ver = copy.deepcopy(receipt)
    old_ver["engine_version"] = "0.0.1"
    ver_old = _CLIENT.post("/api/v1/receipts/verify", json={"receipt": old_ver})
    assert ver_old.status_code == 200
    assert ver_old.json()["outcome"] == "UNSUPPORTED_VERSION"


@pytest.mark.api
def test_demand_endpoints_preserve_mode_separation_and_provenance(repo_root: Path) -> None:
    """Observed demand and order-book demand must remain separated and use exact kernel pricing."""
    obs = _load_fixture(repo_root, "fixtures/demand/observed_sample.json")
    obs_resp = _CLIENT.post("/api/v1/demand/observed", json={"demand": obs})
    assert obs_resp.status_code == 200
    odata = obs_resp.json()
    assert odata["method"] == "gated_log_log_ols"
    assert odata["estimation_mode"] == "OBSERVED_PRICE_QUANTITY"
    assert odata["data_provenance"] == "SYNTHETIC_EXPERIMENT"
    assert Decimal(odata["signed_elasticity"]) < Decimal("-2.0")
    assert len(odata["caveats"]) >= 1

    # Two-point observed midpoint arc elasticity
    two_pt = copy.deepcopy(obs)
    two_pt["observations"] = obs["observations"][:2]
    arc_resp = _CLIENT.post("/api/v1/demand/observed", json={"demand": two_pt})
    assert arc_resp.status_code == 200
    assert arc_resp.json()["method"] == "two_point_midpoint_arc"
    assert Decimal(arc_resp.json()["signed_elasticity"]) < Decimal("-2.0")

    bond = _load_fixture(repo_root, "fixtures/bonds/regular_usd_5y.json")
    book = _load_fixture(repo_root, "fixtures/demand/orderbook_sample.json")
    ob_resp = _CLIENT.post(
        "/api/v1/demand/orderbook",
        json={"termsheet": bond, "orderbook": book, "as_of": "2026-03-10T10:30:00+00:00"},
    )
    assert ob_resp.status_code == 200
    obdata = ob_resp.json()
    assert obdata["estimation_mode"] == "ORDERBOOK_IMPLIED"
    assert obdata["data_provenance"] == "SYNTHETIC_EXPERIMENT"
    assert obdata["is_step_function"] is True
    assert obdata["point_derivative_exists"] is False
    assert obdata["steps_count"] == 3
    assert obdata["auction"]["auction_method"] == "UNIFORM_PRICE"
    assert obdata["auction"]["total_allocated"] == "6000"


@pytest.mark.api
def test_batch_isolation_parity_and_http_item_limit(repo_root: Path) -> None:
    """Batch endpoint isolates bad items cleanly and blocks >MAX_HTTP_BATCH_ITEMS manifests."""
    manifest = _load_fixture(repo_root, "fixtures/batch/sample_batch.json")
    bad_item = copy.deepcopy(manifest["items"][0])
    bad_item["item_id"] = "BAD-ITEM-01"
    bad_item["termsheet"]["coupon_rate"] = "-0.05"
    mixed = {
        "manifest_version": "1.0",
        "batch_id": "API-MIXED-TEST",
        "items": [*manifest["items"], bad_item],
        "execution_mode": "SEQUENTIAL",
    }
    resp = _CLIENT.post("/api/v1/valuations/batch", json=mixed)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_items"] == len(manifest["items"]) + 1
    assert data["succeeded_count"] == len(manifest["items"])
    assert data["failed_count"] == 1
    assert data["items"][-1]["item_id"] == "BAD-ITEM-01"
    assert data["items"][-1]["status"] == "FAILED"

    # PROCESS_POOL parity check via HTTP batch
    seq_valid = _CLIENT.post(
        "/api/v1/valuations/batch",
        json={
            "manifest_version": "1.0",
            "batch_id": "PARITY-CHK",
            "items": manifest["items"],
            "execution_mode": "SEQUENTIAL",
        },
    )
    pool_valid = _CLIENT.post(
        "/api/v1/valuations/batch",
        json={
            "manifest_version": "1.0",
            "batch_id": "PARITY-CHK",
            "items": manifest["items"],
            "execution_mode": "PROCESS_POOL",
            "workers": 2,
        },
    )
    assert seq_valid.status_code == 200 and pool_valid.status_code == 200
    assert seq_valid.json()["items"] == pool_valid.json()["items"]

    too_many = {
        "manifest_version": "1.0",
        "batch_id": "TOO-LARGE",
        "items": [manifest["items"][0]] * (MAX_HTTP_BATCH_ITEMS + 1),
    }
    limit_resp = _CLIENT.post("/api/v1/valuations/batch", json=too_many)
    assert limit_resp.status_code == 413
    assert limit_resp.json()["error_category"] == "INPUT_ERROR"


@pytest.mark.api
def test_research_and_benchmark_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    """Research run & benchmark endpoints return reproducible provenance and real metrics."""
    res_resp = _CLIENT.post("/api/v1/research/run", json={"force_refresh": False})
    assert res_resp.status_code == 200
    rdata = res_resp.json()
    assert rdata["config_hash"].startswith("sha256:")
    assert rdata["dataset_hash"].startswith("sha256:")
    assert len(rdata["hypotheses"]) == 5

    # Research run with empty body works; invalid option rejected
    empty_res = _CLIENT.post("/api/v1/research/run")
    assert empty_res.status_code == 200

    bad_res = _CLIENT.post("/api/v1/research/run", json={"unknown_opt": True})
    assert bad_res.status_code == 422

    bench_resp = _CLIENT.get("/api/v1/research/benchmarks")
    assert bench_resp.status_code == 200
    bdata = bench_resp.json()
    assert bdata["source"] in {"RECORDED_STANDARD_ARTIFACT", "LIVE_QUICK_PROFILE"}
    assert len(bdata["scaling_curve"]) >= 1

    # Fallback live quick-profile benchmark when recorded artifact absent
    monkeypatch.setattr(
        "indenture.api.services.research_service._CACHED_QUICK_BENCHMARK",
        None,
    )
    monkeypatch.setattr(
        "indenture.api.services.research_service.resolve_repo_root",
        lambda: Path("/nonexistent/repo"),
    )
    quick_bench_resp = _CLIENT.get("/api/v1/research/benchmarks")
    assert quick_bench_resp.status_code == 200
    quick_data = quick_bench_resp.json()
    assert quick_data["source"] == "LIVE_QUICK_PROFILE"
    assert quick_data["reproduction_command"] == "indenture benchmark --profile quick"

    # CORS env resolution helper and bad UTF-8 rejection
    monkeypatch.setenv("INDENTURE_CORS_ORIGINS", "https://workbench.local, *")
    from indenture.api.dependencies import get_cors_origins

    assert get_cors_origins() == ["https://workbench.local"]

    utf8_resp = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=b"\xff\xfe",
        headers={"Content-Type": "application/json"},
    )
    assert utf8_resp.status_code == 400


@pytest.mark.api
def test_strict_json_boundary_size_limits_and_cors() -> None:
    """API middleware must reject duplicate keys, NaN, oversized bodies, and untrusted origins."""
    dup_resp = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=b'{"termsheet": {}, "termsheet": {"a": "1"}}',
        headers={"Content-Type": "application/json"},
    )
    assert dup_resp.status_code == 400
    assert dup_resp.json()["error_category"] == "INPUT_ERROR"

    nan_resp = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=b'{"termsheet": {"coupon_rate": NaN}}',
        headers={"Content-Type": "application/json"},
    )
    assert nan_resp.status_code == 400

    arr_resp = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=b"[1, 2, 3]",
        headers={"Content-Type": "application/json"},
    )
    assert arr_resp.status_code == 400

    oversized_bytes = b'{"termsheet": {"pad": "' + (b"x" * MAX_HTTP_REQUEST_BYTES) + b'"}}'
    big_resp = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=oversized_bytes,
        headers={"Content-Type": "application/json"},
    )
    assert big_resp.status_code == 413

    allowed_cors = _CLIENT.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed_cors.headers.get("access-control-allow-origin") == "http://localhost:3000"

    blocked_cors = _CLIENT.options(
        "/api/v1/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in blocked_cors.headers

    # CORS middleware wraps error responses too (400 & 413 carry Access-Control-Allow-Origin)
    err_400_cors = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=b'{"termsheet": {"coupon_rate": NaN}}',
        headers={"Content-Type": "application/json", "Origin": "http://localhost:3000"},
    )
    assert err_400_cors.status_code == 400
    assert err_400_cors.headers.get("access-control-allow-origin") == "http://localhost:3000"

    err_413_cors = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=oversized_bytes,
        headers={"Content-Type": "application/json", "Origin": "http://localhost:3000"},
    )
    assert err_413_cors.status_code == 413
    assert err_413_cors.headers.get("access-control-allow-origin") == "http://localhost:3000"

    # Deep JSON nesting returns HTTP 400 INPUT_ERROR (never 500 RecursionError)
    deep_json_bytes = (b'{"termsheet":' + b'{"a":' * 80) + b"1" + (b"}" * 80) + b"}"
    deep_resp = _CLIENT.post(
        "/api/v1/termsheets/validate",
        content=deep_json_bytes,
        headers={"Content-Type": "application/json"},
    )
    assert deep_resp.status_code == 400
    assert deep_resp.json()["error_category"] == "INPUT_ERROR"

    # /api/v1/receipts/verify rejects stripped payload keys & forged integrity_notice
    from indenture.receipts import ReceiptAlgorithmVersions

    minimal_receipt = {
        "receipt_schema_version": "1.0",
        "engine_version": __version__,
        "calculation_hash": "sha256:" + ("0" * 64),
        "non_deterministic_metadata_hash": "sha256:" + ("0" * 64),
        "algorithm_versions": ReceiptAlgorithmVersions().to_canonical_dict(),
        "non_deterministic_metadata": {},
        "integrity_notice": "TAMPERED_NOTICE",
        "calculation_payload": {"canonical_contract": {}},
    }
    stripped_verify = _CLIENT.post("/api/v1/receipts/verify", json={"receipt": minimal_receipt})
    assert stripped_verify.status_code == 200
    sv_data = stripped_verify.json()
    assert sv_data["outcome"] == "MISMATCH"
    assert any(
        "envelope" in m or "payload" in m or "integrity_notice" in m for m in sv_data["mismatches"]
    )
