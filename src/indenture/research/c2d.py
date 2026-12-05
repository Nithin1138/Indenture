"""Convention-to-Demand (C2D) perturbation & propagation runner (RQ1, RQ2, H1, H2)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from fractions import Fraction

from indenture.cashflows import CashFlowLedger, generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import DEFAULT_CALENDAR_REGISTRY
from indenture.demand import (
    AuctionConfig,
    build_orderbook_demand_curve,
    clear_order_book_auction,
    compute_stepwise_arc_elasticity,
    generate_heterogeneous_order_book,
    query_cumulative_demand,
)
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import (
    AuctionMethod,
    NonCompetitiveAllocationMode,
    PriceBasis,
    TieBreakingRule,
)
from indenture.domain.errors import IndentureError
from indenture.numerics import DEFAULT_DECIMAL_POLICY, DecimalPolicy, build_decimal_context
from indenture.pricing import price_bond_from_yield, solve_yield_from_price
from indenture.research.corpus import (
    DEVELOPMENT_SEED,
    HELD_OUT_SEED,
    PERTURBATION_CATALOG,
    RESEARCH_GENERATOR_VERSION,
    apply_perturbation,
    build_development_scenarios,
    build_held_out_scenarios,
)
from indenture.research.ground_truth import independent_analytic_dirty_price_per_100
from indenture.research.models import (
    C2DScenarioRecord,
    C2DStudyResult,
    C2DSummaryMetrics,
    HypothesisVerdict,
    ResearchScenarioSpec,
)
from indenture.schedule import BondSchedule, compile_schedule


def _median_decimal(
    values: list[Decimal],
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> Decimal:
    if not values:
        return Decimal("0")
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    ctx = build_decimal_context(policy)
    return ctx.divide(ctx.add(ordered[mid - 1], ordered[mid]), Decimal(2))


def _resolve_calendars(contract: CanonicalBondContract) -> tuple[object, object | None]:
    sched_cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    settle_cal = (
        DEFAULT_CALENDAR_REGISTRY.get(
            contract.settlement.settlement_calendar_id, contract.schedule.calendar_version
        )
        if contract.settlement.settlement_calendar_id is not None
        else None
    )
    return sched_cal, settle_cal


def _compile_schedule_ledger(
    termsheet: dict[str, object],
    policy: DecimalPolicy,
) -> tuple[CanonicalBondContract, BondSchedule, CashFlowLedger]:
    contract = compile_term_sheet(termsheet).contract
    sched_cal, settle_cal = _resolve_calendars(contract)
    schedule = compile_schedule(contract, sched_cal, settle_cal)  # type: ignore[arg-type]
    ledger = generate_cash_flows(contract, schedule, policy=policy)
    return contract, schedule, ledger


def _count_cf_date_mismatches(
    base_dates: tuple[date, ...],
    pert_dates: tuple[date, ...],
) -> int:
    common = min(len(base_dates), len(pert_dates))
    mismatches = abs(len(base_dates) - len(pert_dates))
    for idx in range(common):
        if base_dates[idx] != pert_dates[idx]:
            mismatches += 1
    return mismatches


def run_c2d_study(
    *,
    scenarios: tuple[ResearchScenarioSpec, ...] | None = None,
    policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> C2DStudyResult:
    """Execute controlled C2D baseline and single/factorial perturbation experiments."""
    corpus = (
        scenarios
        if scenarios is not None
        else (*build_development_scenarios(), *build_held_out_scenarios())
    )
    ctx = build_decimal_context(policy)
    records: list[C2DScenarioRecord] = []

    for spec in corpus:
        base_contract, base_sched, base_ledger = _compile_schedule_ledger(spec.termsheet, policy)
        base_val = price_bond_from_yield(
            base_contract,
            base_sched,
            base_ledger,
            spec.baseline_yield,
            policy=policy,
        )
        oracle_dirty = independent_analytic_dirty_price_per_100(base_contract, spec.baseline_yield)
        oracle_diff = (
            ctx.abs(ctx.subtract(base_val.dirty_price_per_100, oracle_dirty))
            if oracle_dirty is not None
            else None
        )
        if oracle_diff is not None and oracle_diff > Decimal("1e-44"):
            raise AssertionError(
                f"C2D scenario {spec.scenario_id} baseline deviated from independent oracle: "
                f"diff={oracle_diff}"
            )

        # Shared order book with explicit synthetic orderbook provenance applied to both base & pert
        supply_lots = max(6, spec.order_count * 4)
        auction_cfg = AuctionConfig(
            supply_quantity=ctx.multiply(Decimal(supply_lots), Decimal("1000")),
            auction_method=AuctionMethod.UNIFORM_PRICE,
            lot_size=Decimal("1000"),
            tie_breaking=TieBreakingRule.PRO_RATA,
            non_competitive_allocation=NonCompetitiveAllocationMode.NONE,
        )
        synth_book = generate_heterogeneous_order_book(
            contract=base_contract,
            seed=spec.seed,
            num_competitive_orders=spec.order_count,
            base_yield=spec.baseline_yield,
            spread_bps_max=100,
            lot_size=Decimal("1000"),
            min_lots_per_order=2,
            max_lots_per_order=10,
            price_basis=PriceBasis.DIRTY_PRICE,
            auction=auction_cfg,
            policy=policy,
        )
        if synth_book.orderbook_manifest is None:
            raise RuntimeError(f"Scenario {spec.scenario_id} missing orderbook_manifest")
        base_manifest = synth_book.orderbook_manifest

        base_curve = build_orderbook_demand_curve(
            base_contract,
            base_sched,
            base_ledger,
            base_manifest,
            policy=policy,
        )
        base_auction = clear_order_book_auction(
            base_contract,
            base_sched,
            base_ledger,
            base_manifest,
            policy=policy,
        )
        base_prices = [
            o.reservation_price_per_100
            for o in base_curve.mapped_orders
            if o.reservation_price_per_100 is not None
        ]
        min_res_p = min(base_prices)
        max_res_p = max(base_prices)
        # Fixed common price grid across [p_low - 3, p_high + 3] for NIAD computation
        grid_low = max(Decimal("1"), ctx.subtract(min_res_p, Decimal("3")))
        grid_high = ctx.add(max_res_p, Decimal("3"))
        step = spec.quantity_grid_step
        price_grid: list[Decimal] = []
        cursor = grid_low
        while cursor <= grid_high:
            price_grid.append(cursor)
            cursor = ctx.add(cursor, step)

        total_book_q = Fraction(
            sum((Fraction(o.quantity) for o in base_manifest.orders), Fraction(0))
        )
        base_q_on_grid = [
            Fraction(query_cumulative_demand(base_curve, p_g, policy=policy)) for p_g in price_grid
        ]
        # Interior arc window spanning [p_low + 25% span, p_high - 25% span]
        span = ctx.subtract(max_res_p, min_res_p)
        arc_low = ctx.add(min_res_p, ctx.multiply(span, Decimal("0.25")))
        arc_high = ctx.subtract(max_res_p, ctx.multiply(span, Decimal("0.25")))
        base_arc = compute_stepwise_arc_elasticity(base_curve, arc_low, arc_high, policy=policy)
        base_clear_yield: Decimal | None = None
        if base_auction.clearing_price_per_100 is not None:
            base_clear_yield = solve_yield_from_price(
                base_contract,
                base_sched,
                base_ledger,
                base_auction.clearing_price_per_100,
                PriceBasis.DIRTY_PRICE,
                policy=policy,
            ).yield_annual

        base_rem_dates = tuple(ev.payment_date for ev in base_ledger.remaining_events)

        for pert in PERTURBATION_CATALOG:
            pert_ts = apply_perturbation(spec.termsheet, pert.perturbation_id)
            try:
                p_contract, p_sched, p_ledger = _compile_schedule_ledger(pert_ts, policy)
                p_val = price_bond_from_yield(
                    p_contract,
                    p_sched,
                    p_ledger,
                    spec.baseline_yield,
                    policy=policy,
                )
                p_curve = build_orderbook_demand_curve(
                    p_contract,
                    p_sched,
                    p_ledger,
                    base_manifest,
                    policy=policy,
                )
                p_auction = clear_order_book_auction(
                    p_contract,
                    p_sched,
                    p_ledger,
                    base_manifest,
                    policy=policy,
                )
            except IndentureError as exc:
                records.append(
                    C2DScenarioRecord(
                        scenario_id=spec.scenario_id,
                        split=spec.split,
                        structure_regime=spec.structure_regime,
                        perturbation_id=pert.perturbation_id,
                        factor_count=pert.factor_count,
                        perturbed_terms=pert.perturbed_terms,
                        status="STRUCTURALLY_REJECTED",
                        independent_oracle_dirty_diff=oracle_diff,
                        cash_flow_date_mismatches=0,
                        accrued_interest_abs_error=Decimal("0"),
                        dirty_price_abs_error=Decimal("0"),
                        clean_price_abs_error=Decimal("0"),
                        dirty_price_error_bps=Decimal("0"),
                        implied_yield_error_bps=None,
                        mean_reservation_price_displacement=Decimal("0"),
                        max_reservation_price_displacement=Decimal("0"),
                        demand_curve_niad=Decimal("0"),
                        elasticity_abs_delta=None,
                        clearing_price_delta=None,
                        clearing_yield_delta_bps=None,
                        step_absorbed_null_demand_shift=False,
                        error_note=exc.details[0].message,
                    )
                )
                continue

            if p_contract == base_contract:
                records.append(
                    C2DScenarioRecord(
                        scenario_id=spec.scenario_id,
                        split=spec.split,
                        structure_regime=spec.structure_regime,
                        perturbation_id=pert.perturbation_id,
                        factor_count=pert.factor_count,
                        perturbed_terms=pert.perturbed_terms,
                        status="NO_OP",
                        independent_oracle_dirty_diff=oracle_diff,
                        cash_flow_date_mismatches=0,
                        accrued_interest_abs_error=Decimal("0"),
                        dirty_price_abs_error=Decimal("0"),
                        clean_price_abs_error=Decimal("0"),
                        dirty_price_error_bps=Decimal("0"),
                        implied_yield_error_bps=Decimal("0"),
                        mean_reservation_price_displacement=Decimal("0"),
                        max_reservation_price_displacement=Decimal("0"),
                        demand_curve_niad=Decimal("0"),
                        elasticity_abs_delta=Decimal("0"),
                        clearing_price_delta=Decimal("0"),
                        clearing_yield_delta_bps=Decimal("0"),
                        step_absorbed_null_demand_shift=False,
                        error_note=(
                            "Structural identity perturbation (compiled convention_fingerprint "
                            "unchanged); excluded from EVALUATED."
                        ),
                    )
                )
                continue

            p_rem_dates = tuple(ev.payment_date for ev in p_ledger.remaining_events)
            cf_mismatch = _count_cf_date_mismatches(base_rem_dates, p_rem_dates)
            ai_err = ctx.abs(
                ctx.subtract(
                    p_val.accrued_interest.accrued_interest_per_100,
                    base_val.accrued_interest.accrued_interest_per_100,
                )
            )
            dirty_err = ctx.abs(
                ctx.subtract(p_val.dirty_price_per_100, base_val.dirty_price_per_100)
            )
            clean_err = ctx.abs(
                ctx.subtract(p_val.clean_price_per_100, base_val.clean_price_per_100)
            )
            dirty_bps = ctx.multiply(
                ctx.divide(dirty_err, base_val.dirty_price_per_100), Decimal("10000")
            )

            implied_y_err_bps: Decimal | None = None
            try:
                solved_pert_on_base = solve_yield_from_price(
                    p_contract,
                    p_sched,
                    p_ledger,
                    base_val.dirty_price_per_100,
                    PriceBasis.DIRTY_PRICE,
                    policy=policy,
                )
                implied_y_err_bps = ctx.multiply(
                    ctx.abs(ctx.subtract(solved_pert_on_base.yield_annual, spec.baseline_yield)),
                    Decimal("10000"),
                )
            except IndentureError:
                implied_y_err_bps = None

            displacements = [
                ctx.abs(
                    ctx.subtract(
                        o_p.reservation_price_per_100 or Decimal("0"),
                        o_b.reservation_price_per_100 or Decimal("0"),
                    )
                )
                for o_b, o_p in zip(base_curve.mapped_orders, p_curve.mapped_orders, strict=True)
            ]
            disp_sum = Decimal("0")
            for disp in displacements:
                disp_sum = ctx.add(disp_sum, disp)
            mean_disp = (
                ctx.divide(disp_sum, Decimal(len(displacements))) if displacements else Decimal("0")
            )
            max_disp = max(displacements) if displacements else Decimal("0")

            # Exact Fraction NIAD across sampled discrete price grid span
            step_frac = Fraction(step)
            grid_span = Fraction(len(price_grid)) * step_frac
            niad_sum = Fraction(0)
            for idx, p_g in enumerate(price_grid):
                p_q = Fraction(query_cumulative_demand(p_curve, p_g, policy=policy))
                niad_sum += abs(base_q_on_grid[idx] - p_q) * step_frac
            niad_frac = (
                niad_sum / (grid_span * total_book_q)
                if grid_span > 0 and total_book_q > 0
                else Fraction(0)
            )
            niad_dec = ctx.divide(Decimal(niad_frac.numerator), Decimal(niad_frac.denominator))

            arc_delta: Decimal | None = None
            try:
                p_arc = compute_stepwise_arc_elasticity(p_curve, arc_low, arc_high, policy=policy)
                arc_delta = ctx.abs(
                    ctx.subtract(p_arc.signed_elasticity, base_arc.signed_elasticity)
                )
            except IndentureError:
                arc_delta = None

            clr_p_delta: Decimal | None = None
            clr_y_delta_bps: Decimal | None = None
            if (
                base_auction.clearing_price_per_100 is not None
                and p_auction.clearing_price_per_100 is not None
            ):
                clr_p_delta = ctx.abs(
                    ctx.subtract(
                        p_auction.clearing_price_per_100, base_auction.clearing_price_per_100
                    )
                )
                if base_clear_yield is not None:
                    try:
                        p_clr_y = solve_yield_from_price(
                            p_contract,
                            p_sched,
                            p_ledger,
                            p_auction.clearing_price_per_100,
                            PriceBasis.DIRTY_PRICE,
                            policy=policy,
                        ).yield_annual
                        clr_y_delta_bps = ctx.multiply(
                            ctx.abs(ctx.subtract(p_clr_y, base_clear_yield)), Decimal("10000")
                        )
                    except IndentureError:
                        clr_y_delta_bps = None

            null_absorbed = niad_dec == Decimal("0")
            records.append(
                C2DScenarioRecord(
                    scenario_id=spec.scenario_id,
                    split=spec.split,
                    structure_regime=spec.structure_regime,
                    perturbation_id=pert.perturbation_id,
                    factor_count=pert.factor_count,
                    perturbed_terms=pert.perturbed_terms,
                    status="EVALUATED",
                    independent_oracle_dirty_diff=oracle_diff,
                    cash_flow_date_mismatches=cf_mismatch,
                    accrued_interest_abs_error=ai_err,
                    dirty_price_abs_error=dirty_err,
                    clean_price_abs_error=clean_err,
                    dirty_price_error_bps=dirty_bps,
                    implied_yield_error_bps=implied_y_err_bps,
                    mean_reservation_price_displacement=mean_disp,
                    max_reservation_price_displacement=max_disp,
                    demand_curve_niad=niad_dec,
                    elasticity_abs_delta=arc_delta,
                    clearing_price_delta=clr_p_delta,
                    clearing_yield_delta_bps=clr_y_delta_bps,
                    step_absorbed_null_demand_shift=null_absorbed,
                )
            )

    evaluated = [r for r in records if r.status == "EVALUATED"]
    noop_runs = sum(1 for r in records if r.status == "NO_OP")
    reg_errs = [r.dirty_price_abs_error for r in evaluated if r.structure_regime == "regular"]
    irr_errs = [r.dirty_price_abs_error for r in evaluated if r.structure_regime == "irregular"]
    sf_niads = [r.demand_curve_niad for r in evaluated if r.factor_count == 1]
    fact_niads = [r.demand_curve_niad for r in evaluated if r.factor_count >= 2]
    held_niads = [r.demand_curve_niad for r in evaluated if r.split == "held_out"]

    summary = C2DSummaryMetrics(
        total_runs=len(records),
        evaluated_runs=len(evaluated),
        rejected_perturbation_runs=sum(1 for r in records if r.status == "STRUCTURALLY_REJECTED"),
        null_step_absorbed_runs=sum(1 for r in evaluated if r.step_absorbed_null_demand_shift),
        regular_median_dirty_error=_median_decimal(reg_errs, policy),
        irregular_median_dirty_error=_median_decimal(irr_errs, policy),
        single_factor_median_niad=_median_decimal(sf_niads, policy),
        factorial_median_niad=_median_decimal(fact_niads, policy),
        held_out_median_niad=_median_decimal(held_niads, policy),
        max_dirty_price_error_bps=max(
            (r.dirty_price_error_bps for r in evaluated), default=Decimal("0")
        ),
        max_niad=max((r.demand_curve_niad for r in evaluated), default=Decimal("0")),
        max_clearing_price_delta=max(
            (r.clearing_price_delta for r in evaluated if r.clearing_price_delta is not None),
            default=Decimal("0"),
        ),
    )

    # Evaluate H1 against RESEARCH.md §3 falsification criteria
    tick = Decimal("0.0001")
    h1_falsified = (
        summary.irregular_median_dirty_error < tick
        or summary.irregular_median_dirty_error < summary.regular_median_dirty_error
    )
    h1_verdict = HypothesisVerdict(
        hypothesis_id="H1",
        statement=(
            "Irregular/boundary schedules exhibit larger valuation error under convention "
            "perturbation than regular bonds (>= 1 tick median error)."
        ),
        falsified=h1_falsified,
        status="FALSIFIED" if h1_falsified else "SUPPORTED",
        evidence_summary=(
            f"irregular_median_dirty_error={summary.irregular_median_dirty_error:.6f}, "
            f"regular_median_dirty_error={summary.regular_median_dirty_error:.6f}, "
            f"max_dirty_price_error_bps={summary.max_dirty_price_error_bps:.2f}"
        ),
        caveat_or_null_finding=(
            f"{summary.rejected_perturbation_runs} structurally inconsistent perturbations and "
            f"{noop_runs} identity NO_OP perturbations were excluded from evaluated error medians."
        ),
    )

    shifted_runs = sum(
        1
        for r in evaluated
        if r.demand_curve_niad > Decimal("0")
        or r.max_reservation_price_displacement > Decimal("0")
        or (r.clearing_price_delta is not None and r.clearing_price_delta > Decimal("0"))
    )
    h2_supported = (
        bool(evaluated)
        and shifted_runs * 2 >= len(evaluated)
        and summary.factorial_median_niad > Decimal("0")
        and summary.held_out_median_niad > Decimal("0")
    )
    h2_verdict = HypothesisVerdict(
        hypothesis_id="H2",
        statement=(
            "Contractual convention misinterpretation measurably shifts reservation prices, "
            "cumulative demand NIAD, and auction clearing outcomes."
        ),
        falsified=not h2_supported,
        status="SUPPORTED" if h2_supported else "FALSIFIED",
        evidence_summary=(
            f"single_factor_median_niad={summary.single_factor_median_niad:.6f}, "
            f"factorial_median_niad={summary.factorial_median_niad:.6f}, "
            f"held_out_median_niad={summary.held_out_median_niad:.6f}, "
            f"max_clearing_price_delta={summary.max_clearing_price_delta:.4f}"
        ),
        caveat_or_null_finding=(
            f"{summary.null_step_absorbed_runs}/{summary.evaluated_runs} active evaluated runs "
            f"showed step-absorbed NIAD=0; {noop_runs} identity NO_OP runs were excluded."
        ),
    )

    return C2DStudyResult(
        generator_version=RESEARCH_GENERATOR_VERSION,
        dev_seed=DEVELOPMENT_SEED,
        held_out_seed=HELD_OUT_SEED,
        records=tuple(records),
        summary=summary,
        h1_verdict=h1_verdict,
        h2_verdict=h2_verdict,
    )
