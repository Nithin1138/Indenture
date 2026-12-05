"""Configurable primary bond auction clearing engine (FR-DEM-09)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from fractions import Fraction

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountRegistry
from indenture.demand.diagnostics.validation import (
    coerce_orderbook_manifest,
    fraction_to_demand_decimal,
    resolve_quantity_scale_factor,
)
from indenture.demand.models import (
    AuctionClearingResult,
    AuctionOrderAllocation,
    MappedInvestorOrder,
    OrderBookDemandManifestLike,
)
from indenture.demand.orderbook.curve import build_orderbook_demand_curve
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import (
    AuctionMethod,
    NonCompetitiveAllocationMode,
    TieBreakingRule,
)
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    build_decimal_context,
)
from indenture.schedule.models import BondSchedule


def _whole_lots(qty_exact: Fraction, lot_exact: Fraction) -> int:
    num_frac = qty_exact / lot_exact
    return num_frac.numerator // num_frac.denominator


def _allocate_lots_pro_rata_hamilton(
    eligible: list[tuple[str, int]],
    target_lots: int,
) -> dict[str, int]:
    """Exact Hamilton largest-remainder lot allocation breaking ties by ascending order_id."""
    if target_lots <= 0 or not eligible:
        return {oid: 0 for oid, _ in eligible}
    total_lots = sum(lots for _, lots in eligible)
    if total_lots <= target_lots:
        return {oid: lots for oid, lots in eligible}

    allocs: dict[str, int] = {}
    remainders: list[tuple[Fraction, str]] = []
    assigned = 0
    for oid, q_lots in sorted(eligible, key=lambda item: item[0]):
        exact = Fraction(target_lots * q_lots, total_lots)
        floor_lots = min(q_lots, exact.numerator // exact.denominator)
        allocs[oid] = floor_lots
        assigned += floor_lots
        remainders.append((exact - floor_lots, oid))

    leftover = target_lots - assigned
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for _, oid in remainders:
        if leftover <= 0:
            break
        max_q = dict(eligible)[oid]
        if allocs[oid] < max_q:
            allocs[oid] += 1
            leftover -= 1
    return allocs


def _allocate_lots_fifo(
    eligible: list[tuple[str, int]],
    target_lots: int,
) -> dict[str, int]:
    rem = target_lots
    allocs: dict[str, int] = {}
    for oid, q_lots in sorted(eligible, key=lambda item: item[0]):
        take = min(q_lots, rem)
        allocs[oid] = take
        rem -= take
    return allocs


def clear_order_book_auction(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    manifest: OrderBookDemandManifestLike,
    *,
    as_of: datetime | None = None,
    target_quantity_unit: str | None = None,
    unit_conversion_factors: Mapping[str, Decimal | str | int] | None = None,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> AuctionClearingResult:
    """Execute explicit MULTIPLE_PRICE or UNIFORM_PRICE primary auction allocation."""
    coerced = coerce_orderbook_manifest(manifest)
    if coerced.auction is None:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.MISSING_REQUIRED_TERM,
                    field_path="auction",
                    message=(
                        "Auction clearing requires explicit AuctionConfig (auction_method, "
                        "lot_size, tie_breaking, non_competitive_allocation, supply_quantity)."
                    ),
                    remediation="Provide explicit auction configuration; never invent rules.",
                )
            ]
        )

    auction = coerced.auction
    curve = build_orderbook_demand_curve(
        contract,
        schedule,
        ledger,
        coerced,
        as_of=as_of,
        target_quantity_unit=target_quantity_unit,
        unit_conversion_factors=unit_conversion_factors,
        day_count_registry=day_count_registry,
        policy=policy,
    )

    ctx = build_decimal_context(policy)
    auction_scale = resolve_quantity_scale_factor(
        coerced.quantity_unit, curve.quantity_unit, unit_conversion_factors
    )
    lot_exact = Fraction(auction.lot_size) * auction_scale
    supply_exact = Fraction(auction.supply_quantity) * auction_scale
    supply_lots = _whole_lots(supply_exact, lot_exact)
    lot_dec = fraction_to_demand_decimal(lot_exact, ctx, "auction.lot_size")
    supply_dec = fraction_to_demand_decimal(supply_exact, ctx, "auction.supply_quantity")

    warnings: list[str] = []
    if supply_exact % lot_exact != 0:
        warnings.append(
            "SUPPLY_FLOORED_TO_LOT_SIZE: Auction supply rounded down to integer lot_size multiples."
        )

    exact_qty_by_id: dict[str, Fraction] = {}
    for orig_order in coerced.orders:
        exact_qty_by_id[orig_order.order_id] = Fraction(
            orig_order.quantity
        ) * resolve_quantity_scale_factor(
            orig_order.quantity_unit,
            curve.quantity_unit,
            unit_conversion_factors,
        )

    active_nc: list[MappedInvestorOrder] = []
    active_comp: list[MappedInvestorOrder] = []
    seen_order_ids: set[str] = set()
    floored_orders: list[str] = []
    for m_order in curve.mapped_orders:
        if m_order.order_id in seen_order_ids:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path=f"orders.{m_order.order_id}",
                        message=f"Duplicate order_id '{m_order.order_id}' in auction clearing.",
                        remediation="Ensure every order_id in the book is unique.",
                    )
                ]
            )
        seen_order_ids.add(m_order.order_id)
        if not m_order.is_active:
            continue
        if exact_qty_by_id[m_order.order_id] % lot_exact != 0:
            floored_orders.append(m_order.order_id)
        if m_order.is_non_competitive:
            active_nc.append(m_order)
        else:
            active_comp.append(m_order)

    if floored_orders:
        warnings.append(
            f"ORDER_QUANTITY_FLOORED_TO_LOT_SIZE: Order(s) {floored_orders} truncated to "
            "integer lot_size multiples."
        )

    if active_nc and auction.non_competitive_allocation == NonCompetitiveAllocationMode.NONE:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="orders",
                    message=(
                        "Non-competitive bids cannot be cleared when "
                        "non_competitive_allocation is NONE."
                    ),
                    remediation=(
                        "Configure CAPPED_PRO_RATA with non_competitive_cap or remove NC bids."
                    ),
                )
            ]
        )

    # Step 1: Non-competitive carve-out
    nc_alloc_lots: dict[str, int] = {}
    nc_total_lots = 0
    if auction.non_competitive_allocation == NonCompetitiveAllocationMode.CAPPED_PRO_RATA:
        if auction.non_competitive_cap is None:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM,
                        field_path="auction.non_competitive_cap",
                        message="CAPPED_PRO_RATA requires non_competitive_cap.",
                        remediation="Supply a positive non_competitive_cap <= supply_quantity.",
                    )
                ]
            )
        cap_exact = Fraction(auction.non_competitive_cap) * auction_scale
        cap_lots = min(supply_lots, _whole_lots(cap_exact, lot_exact))
        nc_items = [
            (o.order_id, _whole_lots(exact_qty_by_id[o.order_id], lot_exact)) for o in active_nc
        ]
        nc_alloc_lots = _allocate_lots_pro_rata_hamilton(nc_items, cap_lots)
        nc_total_lots = sum(nc_alloc_lots.values())

    comp_supply_lots = max(0, supply_lots - nc_total_lots)

    # Step 2: Competitive cut-off price floor filter & descending price sort
    cutoff = (
        Fraction(auction.cut_off_price_floor) if auction.cut_off_price_floor is not None else None
    )
    below_cutoff: list[MappedInvestorOrder] = []
    eligible_comp: list[MappedInvestorOrder] = []
    for o in active_comp:
        if o.reservation_price_per_100 is None:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.MISSING_REQUIRED_TERM,
                        field_path=f"orders.{o.order_id}.reservation_price_per_100",
                        message="Competitive order missing mapped reservation price.",
                        remediation="Map order limits through build_orderbook_demand_curve.",
                    )
                ]
            )
        if cutoff is not None and Fraction(o.reservation_price_per_100) < cutoff:
            below_cutoff.append(o)
        else:
            eligible_comp.append(o)

    eligible_comp.sort(
        key=lambda o: (-Fraction(o.reservation_price_per_100 or Decimal("0")), o.order_id)
    )

    comp_alloc_lots: dict[str, int] = {o.order_id: 0 for o in eligible_comp}
    clearing_price: Decimal | None = None
    total_eligible_lots = sum(
        _whole_lots(exact_qty_by_id[o.order_id], lot_exact) for o in eligible_comp
    )
    is_undersubscribed = total_eligible_lots < comp_supply_lots

    if comp_supply_lots == 0 or not eligible_comp:
        clearing_price = None
    elif is_undersubscribed:
        filled_prices: list[Decimal] = []
        for o in eligible_comp:
            lots = _whole_lots(exact_qty_by_id[o.order_id], lot_exact)
            comp_alloc_lots[o.order_id] = lots
            if lots > 0 and o.reservation_price_per_100 is not None:
                filled_prices.append(o.reservation_price_per_100)
        clearing_price = filled_prices[-1] if filled_prices else None
    else:
        buckets: dict[Fraction, list[MappedInvestorOrder]] = defaultdict(list)
        ordered_levels: list[Fraction] = []
        for o in eligible_comp:
            if o.reservation_price_per_100 is None:
                raise IndentureError(
                    [
                        ErrorDetail(
                            code=ErrorCode.MISSING_REQUIRED_TERM,
                            field_path=f"orders.{o.order_id}.reservation_price_per_100",
                            message="Competitive order missing mapped reservation price.",
                            remediation="Map order limits through build_orderbook_demand_curve.",
                        )
                    ]
                )
            p_key = Fraction(o.reservation_price_per_100)
            if p_key not in buckets:
                ordered_levels.append(p_key)
            buckets[p_key].append(o)

        rem_lots = comp_supply_lots
        for p_key in ordered_levels:
            level_orders = buckets[p_key]
            level_lots = [
                (o.order_id, _whole_lots(exact_qty_by_id[o.order_id], lot_exact))
                for o in level_orders
            ]
            level_demand = sum(lots for _, lots in level_lots)
            if level_demand < rem_lots:
                for oid, q_lots in level_lots:
                    comp_alloc_lots[oid] = q_lots
                rem_lots -= level_demand
            else:
                clearing_price = level_orders[0].reservation_price_per_100
                if auction.tie_breaking == TieBreakingRule.PRO_RATA:
                    marginal_alloc = _allocate_lots_pro_rata_hamilton(level_lots, rem_lots)
                else:
                    marginal_alloc = _allocate_lots_fifo(level_lots, rem_lots)
                for oid, alloc in marginal_alloc.items():
                    comp_alloc_lots[oid] = alloc
                rem_lots = 0
                break

    # Step 3: Compute weighted average competitive pay price for MULTIPLE_PRICE NC settlement
    comp_total_alloc_lots = sum(comp_alloc_lots.values())
    weighted_avg_comp_price: Decimal | None = None
    if comp_total_alloc_lots > 0:
        num_sum = Fraction(0, 1)
        den_sum = Fraction(0, 1)
        for o in eligible_comp:
            alloc_l = comp_alloc_lots[o.order_id]
            if alloc_l > 0 and o.reservation_price_per_100 is not None:
                q_fill = Fraction(alloc_l) * lot_exact
                num_sum += q_fill * Fraction(o.reservation_price_per_100)
                den_sum += q_fill
        if den_sum > 0:
            weighted_avg_comp_price = fraction_to_demand_decimal(
                num_sum / den_sum, ctx, "auction.weighted_avg_competitive_price"
            )

    if nc_total_lots > 0 and comp_total_alloc_lots == 0:
        if auction.auction_method == AuctionMethod.MULTIPLE_PRICE:
            warnings.append(
                "MULTIPLE_PRICE_NC_UNPRICED: No competitive bids filled; weighted average pay "
                "price unavailable for non-competitive bids."
            )
        else:
            warnings.append(
                "UNIFORM_PRICE_NC_UNPRICED: No competitive bids filled; clearing price "
                "unavailable for non-competitive bids."
            )

    # Step 4: Emit deterministic per-order allocations sorted by input manifest order
    below_cutoff_ids = {o.order_id for o in below_cutoff}
    alloc_records: list[AuctionOrderAllocation] = []
    for m_order in curve.mapped_orders:
        if not m_order.is_active:
            alloc_records.append(
                AuctionOrderAllocation(
                    order_id=m_order.order_id,
                    is_non_competitive=m_order.is_non_competitive,
                    submitted_quantity=m_order.quantity,
                    allocated_quantity=Decimal("0"),
                    unfilled_quantity=m_order.quantity,
                    reservation_price_per_100=m_order.reservation_price_per_100,
                    pay_price_per_100=None,
                    fill_status="INACTIVE_OUTSIDE_WINDOW",
                )
            )
            continue

        if m_order.is_non_competitive:
            a_lots = nc_alloc_lots.get(m_order.order_id, 0)
            a_exact = Fraction(a_lots) * lot_exact
            q_exact = exact_qty_by_id[m_order.order_id]
            a_dec = fraction_to_demand_decimal(a_exact, ctx, f"orders.{m_order.order_id}.alloc")
            u_dec = fraction_to_demand_decimal(
                q_exact - a_exact, ctx, f"orders.{m_order.order_id}.unfilled"
            )
            pay_p = (
                clearing_price
                if auction.auction_method == AuctionMethod.UNIFORM_PRICE
                else weighted_avg_comp_price
            )
            if a_lots == 0:
                status = "UNFILLED"
                pay_p = None
            elif a_exact == q_exact:
                status = "FILLED_NON_COMPETITIVE"
            else:
                status = "PARTIAL_NON_COMPETITIVE"
            alloc_records.append(
                AuctionOrderAllocation(
                    order_id=m_order.order_id,
                    is_non_competitive=True,
                    submitted_quantity=m_order.quantity,
                    allocated_quantity=a_dec,
                    unfilled_quantity=u_dec,
                    reservation_price_per_100=None,
                    pay_price_per_100=pay_p,
                    fill_status=status,
                )
            )
            continue

        if m_order.order_id in below_cutoff_ids:
            alloc_records.append(
                AuctionOrderAllocation(
                    order_id=m_order.order_id,
                    is_non_competitive=False,
                    submitted_quantity=m_order.quantity,
                    allocated_quantity=Decimal("0"),
                    unfilled_quantity=m_order.quantity,
                    reservation_price_per_100=m_order.reservation_price_per_100,
                    pay_price_per_100=None,
                    fill_status="REJECTED_BELOW_CUTOFF",
                )
            )
            continue

        a_lots = comp_alloc_lots.get(m_order.order_id, 0)
        a_exact = Fraction(a_lots) * lot_exact
        q_exact = exact_qty_by_id[m_order.order_id]
        a_dec = fraction_to_demand_decimal(a_exact, ctx, f"orders.{m_order.order_id}.alloc")
        u_dec = fraction_to_demand_decimal(
            q_exact - a_exact, ctx, f"orders.{m_order.order_id}.unfilled"
        )
        if a_lots == 0:
            pay_p = None
            status = "UNFILLED_BELOW_CLEARING"
        else:
            pay_p = (
                clearing_price
                if auction.auction_method == AuctionMethod.UNIFORM_PRICE
                else m_order.reservation_price_per_100
            )
            status = "FILLED_FULL" if a_exact == Fraction(m_order.quantity) else "FILLED_PARTIAL"
        alloc_records.append(
            AuctionOrderAllocation(
                order_id=m_order.order_id,
                is_non_competitive=False,
                submitted_quantity=m_order.quantity,
                allocated_quantity=a_dec,
                unfilled_quantity=u_dec,
                reservation_price_per_100=m_order.reservation_price_per_100,
                pay_price_per_100=pay_p,
                fill_status=status,
            )
        )

    nc_alloc_dec = fraction_to_demand_decimal(
        Fraction(nc_total_lots) * lot_exact, ctx, "auction.non_competitive_allocated"
    )
    comp_sup_dec = fraction_to_demand_decimal(
        Fraction(comp_supply_lots) * lot_exact, ctx, "auction.competitive_supply_available"
    )
    comp_alloc_dec = fraction_to_demand_decimal(
        Fraction(comp_total_alloc_lots) * lot_exact, ctx, "auction.competitive_allocated"
    )
    tot_alloc_dec = fraction_to_demand_decimal(
        Fraction(nc_total_lots + comp_total_alloc_lots) * lot_exact,
        ctx,
        "auction.total_allocated",
    )

    return AuctionClearingResult(
        instrument_id=curve.instrument_id,
        estimation_mode=curve.estimation_mode,
        data_provenance=curve.data_provenance,
        provenance_label=curve.provenance_label,
        price_basis=curve.price_basis,
        quantity_unit=curve.quantity_unit,
        auction_method=auction.auction_method,
        tie_breaking=auction.tie_breaking,
        non_competitive_allocation=auction.non_competitive_allocation,
        lot_size=lot_dec,
        supply_quantity=supply_dec,
        non_competitive_allocated=nc_alloc_dec,
        competitive_supply_available=comp_sup_dec,
        competitive_allocated=comp_alloc_dec,
        total_allocated=tot_alloc_dec,
        clearing_price_per_100=clearing_price,
        weighted_avg_competitive_price_per_100=weighted_avg_comp_price,
        is_undersubscribed=is_undersubscribed,
        allocations=tuple(alloc_records),
        warnings=tuple(warnings),
        decimal_policy=policy,
    )
