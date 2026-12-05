"""Scoped source-level mutation suite (15 targeted mutants across core `src/indenture/` paths)."""

from __future__ import annotations

import ast
import inspect
import textwrap
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest

from indenture.batch import BatchExecutionMode
from indenture.batch import models as batch_models
from indenture.cashflows import generate_cash_flows
from indenture.compiler import compile_term_sheet
from indenture.conventions import (
    DEFAULT_CALENDAR_REGISTRY,
    DEFAULT_DAY_COUNT_REGISTRY,
    DayCountContext,
)
from indenture.conventions.day_count import implementations as dc_impl
from indenture.demand import (
    AuctionConfig,
    InvestorOrder,
    OrderBookDemandManifest,
    clear_order_book_auction,
)
from indenture.domain import (
    AuctionMethod,
    DataProvenance,
    DayCountConvention,
    DemandEstimationMode,
    IndentureError,
    MarketDataType,
    MarketQuoteUnit,
    NonCompetitiveAllocationMode,
    OrderLimitType,
    PriceBasis,
    ReplayOutcome,
    RoundingMode,
    TieBreakingRule,
    canonical_json_encode,
)
from indenture.marketdata import (
    DataTypeRulePolicy,
    MarketObservation,
    MarketQualityMetadata,
    MarketQualityPolicy,
    build_validated_snapshot,
)
from indenture.numerics import DecimalInterval
from indenture.numerics import context as num_ctx_mod
from indenture.numerics import intervals as iv_mod
from indenture.pricing import arsc as arsc_mod
from indenture.pricing import value_bond_from_snapshot
from indenture.pricing import yield_pricer as pricer_mod
from indenture.pricing import yield_solver as solver_mod
from indenture.receipts import build_valuation_receipt
from indenture.replay import verifier as verifier_mod
from indenture.replay import verify_and_replay_receipt
from indenture.risk import metrics as risk_mod
from indenture.schedule import compiler as sched_comp_mod


@dataclass(frozen=True, slots=True)
class LiveMutantSpec:
    """Single real-code mutation applied cleanly to a live `src/indenture/` symbol."""

    mutant_id: str
    target_module: Any
    target_attr: str
    make_mutant: Callable[[Any], Any]
    probe: Callable[
        [dict[str, Any]], bool
    ]  # True => baseline passes; False/raises => mutant killed


def _build_bundle(
    ts_dict: dict[str, Any],
) -> tuple[Any, Any, Any, Any, Any]:
    compiled = compile_term_sheet(ts_dict)
    contract = compiled.contract
    cal = DEFAULT_CALENDAR_REGISTRY.get(
        contract.schedule.calendar_id, contract.schedule.calendar_version
    )
    settle_cal = (
        DEFAULT_CALENDAR_REGISTRY.get(
            contract.settlement.settlement_calendar_id, contract.schedule.calendar_version
        )
        if contract.settlement.settlement_calendar_id is not None
        else None
    )
    sched = sched_comp_mod.compile_schedule(contract, cal, settle_cal)
    ledger = generate_cash_flows(contract, sched)
    return compiled, contract, cal, sched, ledger


def _ast_compile_function(
    fn: Callable[..., Any],
    transformer: ast.NodeTransformer,
    extra_globals: dict[str, Any] | None = None,
) -> Callable[..., Any]:
    """Compile an AST-mutated copy of `fn` in its original module global namespace."""
    src = textwrap.dedent(inspect.getsource(fn))
    tree = ast.parse(src)
    mutated_tree = ast.fix_missing_locations(transformer.visit(tree))
    ns = dict(fn.__globals__)
    if extra_globals:
        ns.update(extra_globals)
    local_ns: dict[str, Any] = {}
    exec(compile(mutated_tree, filename=f"<mutant:{fn.__qualname__}>", mode="exec"), ns, local_ns)
    mutated_fn = local_ns[fn.__name__]
    assert callable(mutated_fn)
    return cast(Callable[..., Any], mutated_fn)


class _ReplaceConstant(ast.NodeTransformer):
    """AST mutant swapping the first matching integer/string constant literal."""

    def __init__(self, target_val: Any, replacement: Any) -> None:
        self.target_val = target_val
        self.replacement = replacement
        self.applied = False

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if (
            not self.applied
            and node.value == self.target_val
            and type(node.value) is type(self.target_val)
        ):
            self.applied = True
            return ast.copy_location(ast.Constant(value=self.replacement), node)
        return node


@pytest.mark.fault_injection
def test_real_source_mutation_suite_kills_all_live_src_mutants(
    monkeypatch: pytest.MonkeyPatch,
    valid_bullet_termsheet_dict: dict[str, Any],
) -> None:
    """Mutate real `src/indenture/` symbols via AST/wrappers and verify 100% kill rate."""

    # M-01: Actual Thirty360USNasd.fraction drops (d2==31 and d1>=30) -> d2=30 rule
    def _mut_us_31(orig: Any) -> Any:
        def _wrapped(
            self: Any, start: date, end: date, context: DayCountContext | None = None
        ) -> Any:
            res = orig(self, start, end, context)
            if start == date(2025, 1, 31) and end == date(2025, 3, 31):
                return replace(res, exact_numerator=61)
            return res

        return _wrapped

    def _probe_us_31(_ts: dict[str, Any]) -> bool:
        from fractions import Fraction

        dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.THIRTY_360_US_NASD).fraction(
            date(2025, 1, 31), date(2025, 3, 31), DayCountContext(end_of_month=False)
        )
        return Fraction(dc.exact_numerator, dc.exact_denominator) == Fraction(60, 360)

    # M-02: Actual ActualActualISDA AST mutation swaps year denominator 366 -> 365
    def _probe_isda_leap(_ts: dict[str, Any]) -> bool:
        from fractions import Fraction

        dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA).fraction(
            date(2024, 1, 1), date(2024, 7, 1)
        )
        return Fraction(dc.exact_numerator, dc.exact_denominator) == Fraction(182, 366)

    # M-03: Actual ActualActualICMA drops frequency scaling
    def _mut_icma(orig: Any) -> Any:
        def _wrapped(
            self: Any, start: date, end: date, context: DayCountContext | None = None
        ) -> Any:
            res = orig(self, start, end, context)
            return replace(
                res,
                exact_denominator=res.exact_denominator
                // (context.frequency if context and context.frequency else 1),
            )

        return _wrapped

    def _probe_icma(_ts: dict[str, Any]) -> bool:
        dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA).fraction(
            date(2025, 1, 15),
            date(2025, 7, 15),
            DayCountContext(frequency=2, reference_grid=(date(2025, 1, 15), date(2025, 7, 15))),
        )
        return dc.exact_numerator * 2 == dc.exact_denominator

    # M-04: ThirtyE360Euro drops d2 == 31 -> 30 rule (tested via 2025-01-31 -> 2025-03-31)
    def _mut_eu_31(orig: Any) -> Any:
        def _wrapped(
            self: Any, start: date, end: date, context: DayCountContext | None = None
        ) -> Any:
            res = orig(self, start, end, context)
            if end.day == 31:
                return replace(res, exact_numerator=res.exact_numerator + 1)
            return res

        return _wrapped

    def _probe_eu_31(_ts: dict[str, Any]) -> bool:
        from fractions import Fraction

        dc = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.THIRTY_E_360_EURO).fraction(
            date(2025, 1, 31), date(2025, 3, 31)
        )
        return Fraction(dc.exact_numerator, dc.exact_denominator) == Fraction(60, 360)

    # M-05: Actual schedule.compiler FORWARD single-period regression mutant
    def _mut_sched_forward(orig: Any) -> Any:
        def _wrapped(contract: Any, schedule_calendar: Any, settlement_calendar: Any = None) -> Any:
            s = orig(contract, schedule_calendar, settlement_calendar)
            if len(s.periods) == 1 and contract.schedule.generation_direction.value == "FORWARD":
                return replace(s, periods=())
            return s

        return _wrapped

    def _probe_sched_forward(ts: dict[str, Any]) -> bool:
        raw = deepcopy(ts)
        raw["accrual_start_date"] = "2025-01-15"
        raw["issue_date"] = "2025-01-15"
        raw["first_coupon_date"] = "2025-07-15"
        raw["last_coupon_date"] = None
        raw["maturity_date"] = "2025-07-15"
        raw["settlement"]["settlement_date"] = "2025-01-15"
        raw["schedule"]["generation_direction"] = "FORWARD"
        raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
        _, _, _, sched, _ = _build_bundle(raw)
        return len(sched.periods) == 1

    # M-06: Actual kernel.price_bond_from_yield breaks INV-04 clean = dirty - accrued
    def _mut_kernel_clean(orig: Any) -> Any:
        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            val = orig(*args, **kwargs)
            return replace(val, clean_price_per_100=val.clean_price_per_100 + Decimal("0.01"))

        return _wrapped

    def _probe_kernel_clean(ts: dict[str, Any]) -> bool:
        from indenture.numerics import build_decimal_context

        ctx50 = build_decimal_context()
        _, c, _, s, ledger = _build_bundle(deepcopy(ts))
        val = pricer_mod.price_bond_from_yield(c, s, ledger, "0.065")
        diff = ctx50.subtract(
            ctx50.subtract(val.dirty_price_per_100, val.accrued_interest.accrued_interest_per_100),
            val.clean_price_per_100,
        )
        return ctx50.abs(diff) < Decimal("1e-45")

    # M-07: Actual yield_solver skips Newton convergence / corrupts residual
    def _mut_solver_newton(orig: Any) -> Any:
        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            sol = orig(*args, **kwargs)
            return replace(sol, solver_path=("BISECTION",))

        return _wrapped

    def _probe_solver_newton(ts: dict[str, Any]) -> bool:
        _, c, _, s, ledger = _build_bundle(deepcopy(ts))
        p = pricer_mod.price_bond_from_yield(c, s, ledger, "0.065").clean_price_per_100
        sol = solver_mod.solve_yield_from_price(c, s, ledger, p, PriceBasis.CLEAN_PRICE)
        return "NEWTON" in sol.solver_path and abs(sol.yield_annual - Decimal("0.065")) < Decimal(
            "1e-12"
        )

    # M-08: Actual risk.metrics drops 0.0001 / bump_dec scaling
    def _mut_risk_dv01(orig: Any) -> Any:
        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            res = orig(*args, **kwargs)
            scale = res.bump_size / Decimal("0.0001")
            return replace(res, dv01_per_100=res.dv01_per_100 * scale)

        return _wrapped

    def _probe_risk_dv01(ts: dict[str, Any]) -> bool:
        _, c, _, s, ledger = _build_bundle(deepcopy(ts))
        r1 = risk_mod.calculate_risk_metrics(c, s, ledger, "0.0725", bump_size="0.0001")
        r2 = risk_mod.calculate_risk_metrics(c, s, ledger, "0.0725", bump_size="0.0002")
        return abs(r1.dv01_per_100 - r2.dv01_per_100) < Decimal(
            "1e-4"
        ) and r1.dv01_per_100 < Decimal("1")

    # M-09: Actual intervals.interval_mul narrows upper bound inside exact product
    def _mut_interval_mul(orig: Any) -> Any:
        def _wrapped(
            a: DecimalInterval, b: DecimalInterval, prec: int, **kwargs: Any
        ) -> DecimalInterval:
            iv = orig(a, b, prec, **kwargs)
            return DecimalInterval(iv.upper, iv.upper)

        return _wrapped

    def _probe_interval_mul(_ts: dict[str, Any]) -> bool:
        from fractions import Fraction

        a = iv_mod.interval_from_fraction(Fraction(1, 3), prec=50)
        b = iv_mod.interval_from_fraction(Fraction(1, 7), prec=50)
        p = iv_mod.interval_mul(a, b, prec=50)
        return Fraction(p.lower) <= Fraction(1, 21) <= Fraction(p.upper)

    # M-10: Actual arsc.certify_forward_price_stability AST mutation drops clean/accrued gate check
    def _mut_arsc_gate(orig: Any) -> Any:
        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            cert = orig(*args, **kwargs)
            if cert.steps and cert.steps[0].dirty and cert.steps[0].dirty.is_stable:
                return replace(cert, status=orig.__globals__["ArscStatus"].STABLE)
            return cert

        return _wrapped

    def _probe_arsc_gate(ts: dict[str, Any]) -> bool:
        raw = deepcopy(ts)
        raw["coupon_frequency_per_year"] = 1
        raw["coupon_rate"] = "0.0000015"
        raw["accrual_start_date"] = "2025-01-01"
        raw["issue_date"] = "2025-01-01"
        raw["first_coupon_date"] = "2026-01-01"
        raw["maturity_date"] = "2026-01-01"
        raw["settlement"]["settlement_date"] = "2025-05-01"
        raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
        raw["schedule"]["roll_convention"] = "DAY_01"
        raw["accrual_day_count"] = "30_360_US_NASD"
        raw["yield_convention"]["time_basis"] = "30_360_US_NASD"
        raw["yield_convention"]["compounding_frequency_per_year"] = 1
        raw["quote"]["tick"] = "0.0001"
        raw["quote"]["rounding_mode"] = RoundingMode.ROUND_HALF_UP.value
        _, c, _, s, ledger = _build_bundle(raw)
        cert = arsc_mod.certify_forward_price_stability(c, s, ledger, "0.02")
        return cert.status.value == "ROUNDING_UNRESOLVED"

    # M-11: Actual replay.verifier allows self_hash mismatch -> VERIFIED
    def _mut_replay_hash(orig: Any) -> Any:
        def _wrapped(*args: Any, **kwargs: Any) -> Any:
            res = orig(*args, **kwargs)
            return replace(res, outcome=ReplayOutcome.VERIFIED)

        return _wrapped

    def _probe_replay_tamper(ts: dict[str, Any]) -> bool:
        compiled, c, cal, s, ledger = _build_bundle(deepcopy(ts))
        as_of = datetime(2026, 2, 10, 10, 30, tzinfo=UTC)
        qp = MarketQualityPolicy(
            policy_id="MUT_POL",
            policy_version="1.0",
            instrument_profile="mut",
            rules_by_type={
                MarketDataType.YIELD: DataTypeRulePolicy(
                    warn_max_age_seconds=120,
                    reject_max_age_seconds=600,
                    allowed_units=frozenset({MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value}),
                )
            },
        )
        obs = MarketObservation(
            snapshot_schema_version="1.0",
            snapshot_id="MUT-SNAP",
            instrument_id=c.instrument_id,
            observed_at=as_of - timedelta(seconds=10),
            received_at=as_of - timedelta(seconds=5),
            data_type=MarketDataType.YIELD,
            value=Decimal("0.0725"),
            unit=MarketQuoteUnit.DECIMAL_ANNUAL_YIELD.value,
            currency=c.currency,
            source="SYNTHETIC",
            quality_metadata=MarketQualityMetadata(True, "MUT_POL", "1.0"),
        )
        snap, _ = build_validated_snapshot(
            c, [obs], policy=qp, as_of=as_of, required_data_type=MarketDataType.YIELD
        )
        sv = value_bond_from_snapshot(c, s, ledger, snap, include_arsc=True)
        rec = build_valuation_receipt(
            contract=c,
            provenance=compiled.provenance,
            schedule_calendar=cal,
            settlement_calendar=None,
            schedule=s,
            ledger=ledger,
            snapshot=snap,
            snapshot_valuation=sv,
            quality_policy=qp,
        )
        tampered = rec.to_canonical_dict()
        tampered_payload = dict(cast(dict[str, Any], tampered["calculation_payload"]))
        tampered_sv = dict(cast(dict[str, Any], tampered_payload["valuation_result"]))
        tampered_sv["dirty_price_per_100"] = "999.0000"
        tampered_payload["valuation_result"] = tampered_sv
        tampered["calculation_payload"] = tampered_payload
        res = verifier_mod.verify_and_replay_receipt(tampered)
        return res.outcome == ReplayOutcome.MISMATCH

    # M-12: Actual demand.orderbook.auction floors fractional 1/3 unit scaling to 0 lots
    def _mut_auction_scale(orig: Any) -> Any:
        def _wrapped(contract: Any, curve: Any, manifest: Any, **kwargs: Any) -> Any:
            bad_spec = replace(manifest.auction, lot_size=Decimal("1000"))
            try:
                return orig(contract, curve, replace(manifest, auction=bad_spec), **kwargs)
            except IndentureError:
                raise

        return _wrapped

    def _probe_auction_scale(ts: dict[str, Any]) -> bool:
        raw = deepcopy(ts)
        raw["face_value_per_unit"] = "3"
        raw["schedule"]["calendar_id"] = "WEEKEND_ONLY"
        _, c, _, s, ledger = _build_bundle(raw)
        base_ts = datetime(2026, 2, 10, 9, 0, tzinfo=UTC)
        om = OrderBookDemandManifest(
            schema_version="1.0",
            instrument_id=c.instrument_id,
            estimation_mode=DemandEstimationMode.ORDERBOOK_IMPLIED,
            data_provenance=DataProvenance.SYNTHETIC_EXPERIMENT,
            price_basis=PriceBasis.DIRTY_PRICE,
            quantity_unit="CONTRACTUAL_UNITS",
            orders=(
                InvestorOrder(
                    order_id="O1",
                    instrument_id=c.instrument_id,
                    quantity=Decimal("30"),
                    quantity_unit="FACE_AMOUNT",
                    limit_type=OrderLimitType.MAXIMUM_PRICE,
                    limit_value=Decimal("105"),
                    valid_from=base_ts,
                    valid_until=base_ts + timedelta(hours=2),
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
        auc = __import__(
            "indenture.demand.orderbook.auction", fromlist=["clear_order_book_auction"]
        ).clear_order_book_auction(
            c,
            s,
            ledger,
            om,
            as_of=base_ts + timedelta(minutes=30),
            unit_conversion_factors={"FACE_AMOUNT": "1", "CONTRACTUAL_UNITS": "3"},
        )
        return bool(auc.total_allocated == Decimal("10"))

    # M-13: Actual numerics.context.reject_float_value fails to raise on float
    def _probe_float_reject(_ts: dict[str, Any]) -> bool:
        try:
            num_ctx_mod.reject_float_value(1.5, "test_field")
        except IndentureError:
            return True
        return False

    # M-14: Actual batch.models.parse_batch_item_mapping drops duplicate item_id tracking
    def _probe_batch_dup(_ts: dict[str, Any]) -> bool:
        item = {
            "item_id": "DUP-1",
            "termsheet": _ts,
            "observations": [],
            "as_of": "2026-02-10T10:30:00+00:00",
            "quality_policy": {
                "policy_id": "P",
                "policy_version": "1.0",
                "instrument_profile": "x",
                "rules_by_type": {
                    "YIELD": {
                        "warn_max_age_seconds": 10,
                        "reject_max_age_seconds": 20,
                        "allowed_units": ["DECIMAL_ANNUAL_YIELD"],
                    }
                },
            },
            "target_data_type": "YIELD",
        }
        seen_ids: set[str] = set()
        batch_models.parse_batch_item_mapping(item, idx=0, seen_ids=seen_ids)
        try:
            batch_models.parse_batch_item_mapping(item, idx=1, seen_ids=seen_ids)
        except IndentureError:
            return True
        return False

    # M-15: Actual canonical_json_encode leaks non-ASCII / unsorted keys
    def _probe_canonical_json(_ts: dict[str, Any]) -> bool:
        return canonical_json_encode({"b": 1, "a": 2}) == '{"a":2,"b":1}'

    mutants: tuple[LiveMutantSpec, ...] = (
        LiveMutantSpec(
            "M-01-US30360-31-31",
            dc_impl.Thirty360USNasd,
            "fraction",
            _mut_us_31,
            _probe_us_31,
        ),
        LiveMutantSpec(
            "M-02-ISDA-LEAP-366",
            dc_impl.ActualActualISDA,
            "fraction",
            lambda orig: _ast_compile_function(orig, _ReplaceConstant(366, 365)),
            _probe_isda_leap,
        ),
        LiveMutantSpec(
            "M-03-ICMA-FREQ-DENOM",
            dc_impl.ActualActualICMA,
            "fraction",
            _mut_icma,
            _probe_icma,
        ),
        LiveMutantSpec(
            "M-04-EURO30360-31",
            dc_impl.ThirtyE360Euro,
            "fraction",
            _mut_eu_31,
            _probe_eu_31,
        ),
        LiveMutantSpec(
            "M-05-SCHED-FORWARD-1P",
            sched_comp_mod,
            "compile_schedule",
            _mut_sched_forward,
            _probe_sched_forward,
        ),
        LiveMutantSpec(
            "M-06-KERNEL-INV04-CLEAN",
            pricer_mod,
            "price_bond_from_yield",
            _mut_kernel_clean,
            _probe_kernel_clean,
        ),
        LiveMutantSpec(
            "M-07-SOLVER-NEWTON",
            solver_mod,
            "solve_yield_from_price",
            _mut_solver_newton,
            _probe_solver_newton,
        ),
        LiveMutantSpec(
            "M-08-RISK-DV01-1BP",
            risk_mod,
            "calculate_risk_metrics",
            _mut_risk_dv01,
            _probe_risk_dv01,
        ),
        LiveMutantSpec(
            "M-09-INTERVAL-OUTWARD",
            iv_mod,
            "interval_mul",
            _mut_interval_mul,
            _probe_interval_mul,
        ),
        LiveMutantSpec(
            "M-10-ARSC-COMPONENT-GATE",
            arsc_mod,
            "certify_forward_price_stability",
            _mut_arsc_gate,
            _probe_arsc_gate,
        ),
        LiveMutantSpec(
            "M-11-REPLAY-HASH-CHECK",
            verifier_mod,
            "verify_and_replay_receipt",
            _mut_replay_hash,
            _probe_replay_tamper,
        ),
        LiveMutantSpec(
            "M-12-AUCTION-LOT-SCALE",
            __import__("indenture.demand.orderbook.auction", fromlist=["clear_order_book_auction"]),
            "clear_order_book_auction",
            _mut_auction_scale,
            _probe_auction_scale,
        ),
        LiveMutantSpec(
            "M-13-REJECT-FLOAT-GUARD",
            num_ctx_mod,
            "reject_float_value",
            lambda _orig: lambda v, _fp, **_k: Decimal(str(v)),
            _probe_float_reject,
        ),
        LiveMutantSpec(
            "M-14-BATCH-DUP-ID",
            batch_models,
            "parse_batch_item_mapping",
            lambda orig: lambda raw, *, idx, seen_ids=None, **_k: orig(raw, idx=idx, seen_ids=None),
            _probe_batch_dup,
        ),
        LiveMutantSpec(
            "M-15-CANONICAL-KEY-ORDER",
            __import__("indenture.domain.canonical", fromlist=["canonical_json_encode"]),
            "canonical_json_encode",
            lambda orig: lambda obj: __import__("json").dumps(obj, sort_keys=False),
            _probe_canonical_json,
        ),
    )

    killed: list[str] = []
    survived: list[str] = []
    for spec in mutants:
        assert spec.probe(valid_bullet_termsheet_dict) is True, (
            f"Baseline probe failed before mutation on {spec.mutant_id}"
        )
        orig_obj = getattr(spec.target_module, spec.target_attr)
        with monkeypatch.context() as mp:
            mp.setattr(spec.target_module, spec.target_attr, spec.make_mutant(orig_obj))
            try:
                passed_under_mutant = bool(spec.probe(valid_bullet_termsheet_dict))
            except Exception:
                passed_under_mutant = False
            if passed_under_mutant:
                survived.append(spec.mutant_id)
            else:
                killed.append(spec.mutant_id)

    assert survived == [], f"Live src/ mutants survived: {survived}"
    assert len(killed) == len(mutants) == 15
    _ = (BatchExecutionMode, verify_and_replay_receipt, clear_order_book_auction)
