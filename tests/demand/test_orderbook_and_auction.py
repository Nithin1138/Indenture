"""Tests for order-book demand curves, chain-rule transformation, auctions, and generators."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, Inexact, localcontext
from typing import Any

import pytest

from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions.calendars import DEFAULT_CALENDAR_REGISTRY
from indenture.demand import (
    CHAIN_RULE_CAVEATS,
    AuctionConfig,
    InvestorOrder,
    OrderBookDemandManifest,
    build_orderbook_demand_curve,
    clear_order_book_auction,
    compute_stepwise_arc_elasticity,
    estimate_log_log_elasticity,
    generate_concentrated_stress_order_book,
    generate_heterogeneous_order_book,
    generate_yield_exponential_demand,
    query_cumulative_demand,
    transform_yield_elasticity_to_price,
)
from indenture.domain import (
    AuctionMethod,
    DataProvenance,
    DayCountConvention,
    DemandEstimationMode,
    ErrorCode,
    IndentureError,
    NonCompetitiveAllocationMode,
    OrderLimitType,
    PriceBasis,
    TieBreakingRule,
)
from indenture.numerics import DecimalPolicy, build_decimal_context
from indenture.pricing import price_bond_from_yield
from indenture.schedule import compile_schedule
from indenture.schema import parse_orderbook_demand

_BASE_TS = datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)
_CHECK_CTX = build_decimal_context()


def _worked_example_1_bond(valid_bullet_termsheet_dict: dict[str, Any]) -> tuple[Any, Any, Any]:
    raw = deepcopy(valid_bullet_termsheet_dict)
    raw["instrument_id"] = "PB-GOV-001"
    raw["coupon_rate"] = "0.08"
    raw["issue_date"] = "2025-01-15"
    raw["accrual_start_date"] = "2025-01-15"
    raw["first_coupon_date"] = "2025-07-15"
    raw["maturity_date"] = "2027-01-15"
    raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    raw["accrual_day_count"] = DayCountConvention.THIRTY_360_US_NASD.value
    raw["yield_convention"]["time_basis"] = DayCountConvention.THIRTY_360_US_NASD.value
    raw["settlement"]["settlement_date"] = "2025-01-15"
    contract = compile_term_sheet(raw).contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    sched = compile_schedule(contract, cal)
    ledger = generate_cash_flows(contract, sched)
    return contract, sched, ledger


@pytest.mark.demand
def test_worked_example_4_orderbook_step_curve_and_chain_rule(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Verify Worked Example 4 stepwise curve, arc elasticity, and clean/dirty chain rule."""
    contract, sched, ledger = _worked_example_1_bond(valid_bullet_termsheet_dict)

    manifest = parse_orderbook_demand(
        {
            "schema_version": "1.0",
            "instrument_id": "PB-GOV-001",
            "estimation_mode": "ORDERBOOK_IMPLIED",
            "data_provenance": "SYNTHETIC_EXPERIMENT",
            "price_basis": "DIRTY_PRICE",
            "quantity_unit": "FACE_AMOUNT",
            "orders": [
                {
                    "order_id": "BID-A",
                    "instrument_id": "PB-GOV-001",
                    "quantity": "500",
                    "quantity_unit": "FACE_AMOUNT",
                    "limit_type": "MINIMUM_YIELD",
                    "limit_value": "0.06",
                    "valid_from": "2026-12-04T09:00:00Z",
                    "valid_until": "2026-12-04T12:00:00Z",
                    "source_type": "SYNTHETIC_ORDERBOOK",
                },
                {
                    "order_id": "BID-B",
                    "instrument_id": "PB-GOV-001",
                    "quantity": "700",
                    "quantity_unit": "FACE_AMOUNT",
                    "limit_type": "MINIMUM_YIELD",
                    "limit_value": "0.08",
                    "valid_from": "2026-12-04T09:00:00Z",
                    "valid_until": "2026-12-04T12:00:00Z",
                    "source_type": "SYNTHETIC_ORDERBOOK",
                },
                {
                    "order_id": "BID-EXPIRED",
                    "instrument_id": "PB-GOV-001",
                    "quantity": "999",
                    "quantity_unit": "FACE_AMOUNT",
                    "limit_type": "MAXIMUM_PRICE",
                    "limit_value": "104.0",
                    "valid_from": "2026-12-04T07:00:00Z",
                    "valid_until": "2026-12-04T08:00:00Z",
                    "source_type": "SYNTHETIC_ORDERBOOK",
                },
            ],
            "auction": {
                "supply_quantity": "800",
                "auction_method": "UNIFORM_PRICE",
                "lot_size": "1",
                "tie_breaking": "PRO_RATA",
                "non_competitive_allocation": "NONE",
            },
        }
    )

    as_of = datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)
    curve = build_orderbook_demand_curve(contract, sched, ledger, manifest, as_of=as_of)
    assert curve.is_step_function is True
    assert curve.point_derivative_exists is False
    assert curve.provenance_label == "[SYNTHETIC_EXPERIMENT | ORDERBOOK_IMPLIED]"
    assert query_cumulative_demand(curve, "100.0") == Decimal("1200")
    assert query_cumulative_demand(curve, "102.0") == Decimal("500")
    assert query_cumulative_demand(curve, "105.0") == Decimal("0")

    step_arc = compute_stepwise_arc_elasticity(curve, "100.0", "102.0")
    expected_step_arc = _CHECK_CTX.divide(
        _CHECK_CTX.divide(Decimal("-700"), Decimal("850")),
        _CHECK_CTX.divide(Decimal("2"), Decimal("101")),
    )
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(step_arc.signed_elasticity, expected_step_arc)
    ) <= Decimal("1E-12")
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(step_arc.signed_elasticity, Decimal("-41.58823529"))
    ) < Decimal("1E-5")
    assert step_arc.point_derivative_exists is False

    # Uniform-price auction clearing with supply=800 -> clearing at 100.0000 (Bid A 500, Bid B 300)
    clr = clear_order_book_auction(contract, sched, ledger, manifest, as_of=as_of)
    assert clr.clearing_price_per_100 == Decimal("100")
    by_id = {a.order_id: a for a in clr.allocations}
    assert by_id["BID-A"].allocated_quantity == Decimal("500")
    assert by_id["BID-A"].pay_price_per_100 == Decimal("100")
    assert by_id["BID-B"].allocated_quantity == Decimal("300")
    assert by_id["BID-B"].fill_status == "FILLED_PARTIAL"
    assert by_id["BID-EXPIRED"].fill_status == "INACTIVE_OUTSIDE_WINDOW"

    # Zero cumulative demand interval & invalid chain-rule domain
    with pytest.raises(IndentureError) as exc_zd:
        compute_stepwise_arc_elasticity(curve, "105.0", "106.0")
    assert exc_zd.value.details[0].code == ErrorCode.INSUFFICIENT_DEMAND_DATA

    # Chain-rule transformation + finite-difference check on mid-period CLEAN vs DIRTY price
    mid_raw = deepcopy(valid_bullet_termsheet_dict)
    mid_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    mid_contract = compile_term_sheet(mid_raw).contract
    mid_cal = DEFAULT_CALENDAR_REGISTRY.get(
        mid_contract.schedule.calendar_id, mid_contract.schedule.calendar_version
    )
    mid_sched = compile_schedule(mid_contract, mid_cal)
    mid_ledger = generate_cash_flows(mid_contract, mid_sched)

    for basis in (PriceBasis.DIRTY_PRICE, PriceBasis.CLEAN_PRICE):
        cr = transform_yield_elasticity_to_price(
            mid_contract,
            mid_sched,
            mid_ledger,
            yield_annual="0.0700",
            d_ln_q_dy="25.0",
            price_basis=basis,
            data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
            fd_bump="0.000001",
        )
        assert cr.caveats == CHAIN_RULE_CAVEATS
        assert cr.fd_price_elasticity is not None
        assert cr.fd_d_ln_p_basis_dy is not None
        assert _CHECK_CTX.abs(
            _CHECK_CTX.subtract(cr.price_elasticity, cr.fd_price_elasticity)
        ) < Decimal("1E-7")


@pytest.mark.demand
def test_configurable_auctions_hamilton_pro_rata_fifo_nc_cutoff_and_undersubscription(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Test MULTIPLE_PRICE, Hamilton pro-rata, FIFO, NC carve-out, and undersubscription."""
    contract, sched, ledger = _worked_example_1_bond(valid_bullet_termsheet_dict)

    # Build mixed book: 2 non-competitive bids + 1 high bid + 3 tied marginal bids + 1 below floor
    orders = (
        InvestorOrder(
            order_id="NC-1",
            instrument_id="PB-GOV-001",
            quantity=Decimal("200"),
            quantity_unit="FACE_AMOUNT",
            limit_type=None,
            limit_value=None,
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
            is_non_competitive=True,
        ),
        InvestorOrder(
            order_id="NC-2",
            instrument_id="PB-GOV-001",
            quantity=Decimal("200"),
            quantity_unit="FACE_AMOUNT",
            limit_type=None,
            limit_value=None,
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
            is_non_competitive=True,
        ),
        InvestorOrder(
            order_id="C-TOP",
            instrument_id="PB-GOV-001",
            quantity=Decimal("300"),
            quantity_unit="FACE_AMOUNT",
            limit_type=OrderLimitType.MAXIMUM_PRICE,
            limit_value=Decimal("102.00"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
        ),
        InvestorOrder(
            order_id="C-TIE-1",
            instrument_id="PB-GOV-001",
            quantity=Decimal("200"),
            quantity_unit="FACE_AMOUNT",
            limit_type=OrderLimitType.MAXIMUM_PRICE,
            limit_value=Decimal("100.00"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
        ),
        InvestorOrder(
            order_id="C-TIE-2",
            instrument_id="PB-GOV-001",
            quantity=Decimal("300"),
            quantity_unit="FACE_AMOUNT",
            limit_type=OrderLimitType.MAXIMUM_PRICE,
            limit_value=Decimal("100.00"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
        ),
        InvestorOrder(
            order_id="C-TIE-3",
            instrument_id="PB-GOV-001",
            quantity=Decimal("200"),
            quantity_unit="FACE_AMOUNT",
            limit_type=OrderLimitType.MAXIMUM_PRICE,
            limit_value=Decimal("100.00"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
        ),
        InvestorOrder(
            order_id="C-LOW",
            instrument_id="PB-GOV-001",
            quantity=Decimal("500"),
            quantity_unit="FACE_AMOUNT",
            limit_type=OrderLimitType.MAXIMUM_PRICE,
            limit_value=Decimal("95.00"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTHETIC",
        ),
    )

    # Supply = 1000 (10 lots of 100); NC cap = 200 (2 lots) -> NC-1=100, NC-2=100; Comp supply = 800
    # C-TOP fills 300 -> 500 (5 lots) left for tied [2, 3, 2] = 7 lots:
    # Exact = [10/7=1.428, 15/7=2.142, 10/7=1.428] -> floor=[1,2,1]=4, remainder=[3/7,1/7,3/7]
    # 1 extra lot goes to C-TIE-1 (tie-break ascending order_id vs C-TIE-3) -> [200, 200, 100]!
    mp_pro_rata = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        orders=orders,
        auction=AuctionConfig(
            supply_quantity=Decimal("1000"),
            auction_method=AuctionMethod.MULTIPLE_PRICE,
            lot_size=Decimal("100"),
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.CAPPED_PRO_RATA,
            non_competitive_cap=Decimal("200"),
            cut_off_price_floor=Decimal("98.00"),
        ),
    )
    clr_mp = clear_order_book_auction(contract, sched, ledger, mp_pro_rata)
    by_id_mp = {a.order_id: a for a in clr_mp.allocations}
    assert clr_mp.non_competitive_allocated == Decimal("200")
    assert clr_mp.competitive_allocated == Decimal("800")
    assert clr_mp.total_allocated == Decimal("1000")
    assert by_id_mp["NC-1"].allocated_quantity == Decimal("100")
    assert by_id_mp["NC-2"].allocated_quantity == Decimal("100")
    assert by_id_mp["C-TIE-1"].allocated_quantity == Decimal("200")
    assert by_id_mp["C-TIE-2"].allocated_quantity == Decimal("200")
    assert by_id_mp["C-TIE-3"].allocated_quantity == Decimal("100")
    assert by_id_mp["C-LOW"].fill_status == "REJECTED_BELOW_CUTOFF"
    assert by_id_mp["C-TOP"].pay_price_per_100 == Decimal("102.00")
    assert by_id_mp["C-TIE-1"].pay_price_per_100 == Decimal("100.00")
    expected_wavg = (
        Decimal("300") * Decimal("102.00") + Decimal("500") * Decimal("100.00")
    ) / Decimal("800")
    assert clr_mp.weighted_avg_competitive_price_per_100 == expected_wavg
    assert by_id_mp["NC-1"].pay_price_per_100 == expected_wavg

    # Same book with FIFO_ORDER_ID -> C-TIE-1=200, C-TIE-2=300, C-TIE-3=0
    fifo_manifest = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        orders=orders,
        auction=AuctionConfig(
            supply_quantity=Decimal("1000"),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            lot_size=Decimal("100"),
            tie_breaking=TieBreakingRule.FIFO_ORDER_ID,
            non_competitive_allocation=NonCompetitiveAllocationMode.CAPPED_PRO_RATA,
            non_competitive_cap=Decimal("200"),
            cut_off_price_floor=Decimal("98.00"),
        ),
    )
    clr_fifo = clear_order_book_auction(contract, sched, ledger, fifo_manifest)
    by_id_fifo = {a.order_id: a for a in clr_fifo.allocations}
    assert by_id_fifo["C-TIE-1"].allocated_quantity == Decimal("200")
    assert by_id_fifo["C-TIE-2"].allocated_quantity == Decimal("300")
    assert by_id_fifo["C-TIE-3"].allocated_quantity == Decimal("0")
    assert by_id_fifo["NC-1"].pay_price_per_100 == Decimal("100.00")

    # Under-subscribed auction fills all eligible bids & reports clearing price at lowest accepted
    under_manifest = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        orders=(orders[2], orders[3]),
        auction=AuctionConfig(
            supply_quantity=Decimal("2000"),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            lot_size=Decimal("100"),
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.NONE,
        ),
    )
    clr_under = clear_order_book_auction(contract, sched, ledger, under_manifest)
    assert clr_under.is_undersubscribed is True
    assert clr_under.total_allocated == Decimal("500")
    assert clr_under.clearing_price_per_100 == Decimal("100.00")

    # Reject clearing without AuctionConfig & reject NC bids when allocation is NONE
    no_auc = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        orders=(orders[2],),
        auction=None,
    )
    with pytest.raises(IndentureError) as exc_no_auc:
        clear_order_book_auction(contract, sched, ledger, no_auc)
    assert exc_no_auc.value.details[0].code == ErrorCode.MISSING_REQUIRED_TERM

    nc_forbidden = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        orders=(orders[0], orders[2]),
        auction=AuctionConfig(
            supply_quantity=Decimal("500"),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            lot_size=Decimal("100"),
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.NONE,
        ),
    )
    with pytest.raises(IndentureError) as exc_nc:
        clear_order_book_auction(contract, sched, ledger, nc_forbidden)
    assert exc_nc.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE


@pytest.mark.demand
def test_synthetic_orderbook_and_yield_exponential_generators_reproducible(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Seeded generators produce identical outputs across runs and verify yield chain rule."""
    contract, sched, ledger = _worked_example_1_bond(valid_bullet_termsheet_dict)

    het1 = generate_heterogeneous_order_book(
        contract=contract,
        seed=99,
        num_competitive_orders=12,
        base_yield="0.0725",
        num_non_competitive_orders=2,
    )
    het2 = generate_heterogeneous_order_book(
        contract=contract,
        seed=99,
        num_competitive_orders=12,
        base_yield="0.0725",
        num_non_competitive_orders=2,
    )
    assert het1 == het2
    assert het1.orderbook_manifest is not None
    het_curve = build_orderbook_demand_curve(contract, sched, ledger, het1.orderbook_manifest)
    assert len(het_curve.steps) >= 1
    assert het_curve.non_competitive_total_quantity > Decimal("0")

    stress = generate_concentrated_stress_order_book(
        contract=contract,
        seed=15,
        whale_yield="0.0700",
        whale_lots=90,
        num_retail_orders=6,
    )
    assert stress.orderbook_manifest is not None
    stress_curve = build_orderbook_demand_curve(contract, sched, ledger, stress.orderbook_manifest)
    assert stress_curve.steps[0].marginal_quantity_at_threshold >= Decimal("90000")

    # Yield exponential generator + local chain-rule log-log recovery verification
    y_grid = ["0.068", "0.069", "0.070", "0.071", "0.072"]
    p_grid = [price_bond_from_yield(contract, sched, ledger, y).dirty_price_per_100 for y in y_grid]
    y_exp = generate_yield_exponential_demand(
        contract=contract,
        seed=5,
        q0="1000",
        y0="0.070",
        beta_yield_sensitivity="30.0",
        yield_grid=y_grid,
        prices_per_100=p_grid,
    )
    assert y_exp.observed_manifest is not None
    ols_fit = estimate_log_log_elasticity(y_exp.observed_manifest)
    chain_exact = transform_yield_elasticity_to_price(
        contract,
        sched,
        ledger,
        yield_annual="0.070",
        d_ln_q_dy="30.0",
        price_basis=PriceBasis.DIRTY_PRICE,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
    )
    assert _CHECK_CTX.abs(
        _CHECK_CTX.subtract(ols_fit.estimated_elasticity, chain_exact.price_elasticity)
    ) < Decimal("0.05")

    # Schema JSON validation accepts explicit non-competitive orders
    parsed_nc = parse_orderbook_demand(
        {
            "schema_version": "1.0",
            "instrument_id": "PB-GOV-001",
            "estimation_mode": "ORDERBOOK_IMPLIED",
            "data_provenance": "EMPIRICAL",
            "price_basis": "DIRTY_PRICE",
            "quantity_unit": "FACE_AMOUNT",
            "orders": [
                {
                    "order_id": "NC-JSON-1",
                    "instrument_id": "PB-GOV-001",
                    "quantity": "100",
                    "quantity_unit": "FACE_AMOUNT",
                    "limit_type": None,
                    "limit_value": None,
                    "valid_from": "2026-12-04T10:00:00Z",
                    "valid_until": "2026-12-04T12:00:00Z",
                    "source_type": "PRIMARY_AUCTION",
                    "is_non_competitive": True,
                }
            ],
        }
    )
    assert parsed_nc.orders[0].is_non_competitive is True


@pytest.mark.demand
def test_demand_edge_guards_unit_scaled_auction_sublot_clearing_and_isolation(
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Test sub-lot clearing, target_quantity_unit auction scaling, ULP bump, and isolation."""
    contract, sched, ledger = _worked_example_1_bond(valid_bullet_termsheet_dict)

    # 1. Undersubscribed auction with trailing sub-lot order skips unfilled sub-lot price
    sublot_manifest = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id="PB-GOV-001",
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="FACE_AMOUNT",
        orders=(
            InvestorOrder(
                order_id="O-FILL",
                instrument_id="PB-GOV-001",
                quantity=Decimal("200"),
                quantity_unit="FACE_AMOUNT",
                limit_type=OrderLimitType.MAXIMUM_PRICE,
                limit_value=Decimal("101"),
                valid_from=_BASE_TS,
                valid_until=_BASE_TS + timedelta(hours=2),
                source_type="SYNTH",
            ),
            InvestorOrder(
                order_id="O-SUBLOT",
                instrument_id="PB-GOV-001",
                quantity=Decimal("50"),
                quantity_unit="FACE_AMOUNT",
                limit_type=OrderLimitType.MAXIMUM_PRICE,
                limit_value=Decimal("99"),
                valid_from=_BASE_TS,
                valid_until=_BASE_TS + timedelta(hours=2),
                source_type="SYNTH",
            ),
        ),
        auction=AuctionConfig(
            supply_quantity=Decimal("500"),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            lot_size=Decimal("100"),
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.NONE,
        ),
    )
    clr_sub = clear_order_book_auction(contract, sched, ledger, sublot_manifest)
    assert clr_sub.clearing_price_per_100 == Decimal("101")
    assert any("ORDER_QUANTITY_FLOORED_TO_LOT_SIZE" in w for w in clr_sub.warnings)

    # 2. target_quantity_unit scaling applies consistently across orders and AuctionConfig
    clr_lots = clear_order_book_auction(
        contract,
        sched,
        ledger,
        sublot_manifest,
        target_quantity_unit="LOTS_100",
        unit_conversion_factors={"FACE_AMOUNT": "1", "LOTS_100": "100"},
    )
    assert clr_lots.quantity_unit == "LOTS_100"
    assert clr_lots.supply_quantity == Decimal("5")
    assert clr_lots.lot_size == Decimal("1")
    assert clr_lots.competitive_allocated == Decimal("2")

    # 3. UNIFORM_PRICE / MULTIPLE_PRICE with filled NC and zero filled competitive warns clearly
    nc_only_orders = (
        InvestorOrder(
            order_id="NC-ONLY",
            instrument_id="PB-GOV-001",
            quantity=Decimal("100"),
            quantity_unit="FACE_AMOUNT",
            limit_type=None,
            limit_value=None,
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTH",
            is_non_competitive=True,
        ),
        InvestorOrder(
            order_id="C-REJ",
            instrument_id="PB-GOV-001",
            quantity=Decimal("100"),
            quantity_unit="FACE_AMOUNT",
            limit_type=OrderLimitType.MAXIMUM_PRICE,
            limit_value=Decimal("90"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=2),
            source_type="SYNTH",
        ),
    )
    for method, expected_warn in (
        (AuctionMethod.UNIFORM_PRICE, "UNIFORM_PRICE_NC_UNPRICED"),
        (AuctionMethod.MULTIPLE_PRICE, "MULTIPLE_PRICE_NC_UNPRICED"),
    ):
        nc_res = clear_order_book_auction(
            contract,
            sched,
            ledger,
            OrderBookDemandManifest(
                schema_version="1.0",
                instrument_id="PB-GOV-001",
                estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
                data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
                price_basis=PriceBasis.DIRTY_PRICE,
                quantity_unit="FACE_AMOUNT",
                orders=nc_only_orders,
                auction=AuctionConfig(
                    supply_quantity=Decimal("500"),
                    auction_method=method,
                    lot_size=Decimal("100"),
                    tie_breaking=TieBreakingRule.PRO_RATA,
                    non_competitive_allocation=NonCompetitiveAllocationMode.CAPPED_PRO_RATA,
                    non_competitive_cap=Decimal("100"),
                    cut_off_price_floor=Decimal("95"),
                ),
            ),
        )
        assert any(expected_warn in w for w in nc_res.warnings)

    # 4. Duplicate order_id & invalid enum rejected in direct domain manifests
    with pytest.raises(IndentureError) as exc_dup:
        OrderBookDemandManifest(
            schema_version="1.0",
            instrument_id="PB-GOV-001",
            estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
            data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
            price_basis=PriceBasis.DIRTY_PRICE,
            quantity_unit="FACE_AMOUNT",
            orders=(sublot_manifest.orders[0], sublot_manifest.orders[0]),
        )
    assert exc_dup.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with pytest.raises(IndentureError) as exc_lt:
        InvestorOrder(
            order_id="BAD-LT",
            instrument_id="PB-GOV-001",
            quantity=Decimal("100"),
            quantity_unit="FACE_AMOUNT",
            limit_type="MAXIMUM_PRICE",  # type: ignore[arg-type]
            limit_value=Decimal("100"),
            valid_from=_BASE_TS,
            valid_until=_BASE_TS + timedelta(hours=1),
            source_type="SYNTH",
        )
    assert exc_lt.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    # 5. Chain-rule ULP cancellation fd_bump & ambient getcontext(prec=5, Inexact) isolation
    with pytest.raises(IndentureError) as exc_ulp:
        transform_yield_elasticity_to_price(
            contract,
            sched,
            ledger,
            yield_annual="0.0700",
            d_ln_q_dy="25.0",
            price_basis=PriceBasis.DIRTY_PRICE,
            data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
            fd_bump="0." + ("0" * 58) + "1",
        )
    assert exc_ulp.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    with localcontext(Context(prec=5, traps=[Inexact])):
        het = generate_heterogeneous_order_book(
            contract=contract,
            seed=3,
            num_competitive_orders=6,
            base_yield="0.0725",
            policy=DecimalPolicy(prec=50),
        )
        stress = generate_concentrated_stress_order_book(
            contract=contract,
            seed=4,
            whale_yield="0.0700",
            policy=DecimalPolicy(prec=50),
        )
        assert het.orderbook_manifest is not None and stress.orderbook_manifest is not None
        curve_iso = build_orderbook_demand_curve(
            contract, sched, ledger, het.orderbook_manifest, policy=DecimalPolicy(prec=50)
        )
        assert len(curve_iso.steps) >= 1

    # 6. Adversarial schema rejections (duplicate ID, float, NC limits, bad cap)
    with pytest.raises(IndentureError) as exc_sc_nc:
        parse_orderbook_demand(
            {
                "schema_version": "1.0",
                "instrument_id": "PB-GOV-001",
                "estimation_mode": "ORDERBOOK_IMPLIED",
                "data_provenance": "EMPIRICAL",
                "price_basis": "DIRTY_PRICE",
                "quantity_unit": "FACE_AMOUNT",
                "orders": [
                    {
                        "order_id": "NC-BAD",
                        "instrument_id": "PB-GOV-001",
                        "quantity": "100",
                        "quantity_unit": "FACE_AMOUNT",
                        "limit_type": "MAXIMUM_PRICE",
                        "limit_value": "100",
                        "valid_from": "2026-12-04T10:00:00Z",
                        "valid_until": "2026-12-04T12:00:00Z",
                        "source_type": "PRIMARY",
                        "is_non_competitive": True,
                    }
                ],
            }
        )
    assert exc_sc_nc.value.details[0].code == ErrorCode.INVALID_INPUT_TYPE

    # 7. Exact fractional 1/3 lot scaling (CONTRACTUAL_UNITS -> FACE_AMOUNT, face=3)
    third_raw = deepcopy(valid_bullet_termsheet_dict)
    third_raw["face_value_per_unit"] = "3"
    third_raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
    c_third = compile_term_sheet(third_raw).contract
    s_third = compile_schedule(c_third, DEFAULT_CALENDAR_REGISTRY.get("WEEKEND_ONLY", "2026.1"))
    l_third = generate_cash_flows(c_third, s_third)
    manifest_third = OrderBookDemandManifest(
        schema_version="1.0",
        instrument_id=c_third.instrument_id,
        estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
        data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
        price_basis=PriceBasis.DIRTY_PRICE,
        quantity_unit="CONTRACTUAL_UNITS",
        orders=(
            InvestorOrder(
                order_id="ORD-THIRD",
                instrument_id=c_third.instrument_id,
                quantity=Decimal("30"),
                quantity_unit="FACE_AMOUNT",
                limit_type=OrderLimitType.MAXIMUM_PRICE,
                limit_value=Decimal("105"),
                valid_from=_BASE_TS,
                valid_until=_BASE_TS + timedelta(hours=2),
                source_type="SYNTHETIC",
            ),
        ),
        auction=AuctionConfig(
            supply_quantity=Decimal("10"),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.CAPPED_PRO_RATA,
            non_competitive_cap=Decimal("5"),
            lot_size=Decimal("5"),
        ),
    )
    auc_third = clear_order_book_auction(
        c_third,
        s_third,
        l_third,
        manifest_third,
        as_of=_BASE_TS + timedelta(minutes=30),
        unit_conversion_factors={"FACE_AMOUNT": "1", "CONTRACTUAL_UNITS": "3"},
    )
    assert auc_third.total_allocated == Decimal("10")
    assert auc_third.allocations[0].allocated_quantity == Decimal("10")
    assert auc_third.allocations[0].unfilled_quantity == Decimal("0")
