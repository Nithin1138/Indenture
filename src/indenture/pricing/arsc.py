"""Adaptive Rounding Stability Certificate (ARSC) for forward periodic pricing."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction

from indenture.cashflows.models import CashFlowLedger
from indenture.conventions.day_count import DEFAULT_DAY_COUNT_REGISTRY, DayCountRegistry
from indenture.domain.contract import CanonicalBondContract
from indenture.domain.enums import ArscStatus, InstrumentType
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.numerics.context import (
    DEFAULT_DECIMAL_POLICY,
    DecimalPolicy,
    reject_float_value,
)
from indenture.numerics.intervals import (
    DecimalInterval,
    certify_interval_tick_stability,
    interval_add,
    interval_div,
    interval_exp,
    interval_from_decimal,
    interval_from_fraction,
    interval_ln,
    interval_mul,
    interval_sub,
)
from indenture.pricing.kernel import prepare_valuation_context
from indenture.pricing.models import (
    ArscCertificate,
    ArscComponentStability,
    ArscFixedPrecisionRun,
    ArscReferenceComparison,
    ArscStepEvidence,
)
from indenture.pricing.yield_pricer import price_bond_from_yield
from indenture.schedule.models import BondSchedule

DEFAULT_ARSC_PRECISION_LADDER: tuple[int, ...] = (50, 80, 120, 180, 256)
ARSC_CERTIFICATE_VERSION = "1.0"
ARSC_INTERVAL_METHOD_VERSION = "1.0"
ARSC_PATH_SCOPE = "FORWARD_PERIODIC_YIELD_TO_PRICE_ONLY"
ARSC_SCOPE_DISCLAIMER = (
    "ARSC certifies quote-rounding stability of the implemented forward nominal "
    "periodic-compounding numerical path under declared inputs and assumptions; it does not "
    "validate contractual interpretation, market-data truth, or economic model validity."
)


def _validate_precision_ladder(precision_ladder: Sequence[int]) -> tuple[int, ...]:
    if not precision_ladder:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="arsc.precision_ladder",
                    message="precision_ladder cannot be empty.",
                    remediation=(
                        "Supply a non-empty increasing tuple such as (50, 80, 120, 180, 256)."
                    ),
                )
            ]
        )
    ladder = tuple(precision_ladder)
    prev = 0
    for prec in ladder:
        if isinstance(prec, bool) or not isinstance(prec, int) or prec <= 0 or prec > 1000:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="arsc.precision_ladder",
                        message=(
                            "Each precision in precision_ladder must be an integer in [1, 1000]."
                        ),
                        remediation="Supply strictly positive integer precisions <= 1000.",
                        value_preview=str(prec),
                    )
                ]
            )
        if prec <= prev:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="arsc.precision_ladder",
                        message="precision_ladder must be strictly increasing.",
                        remediation="Order precisions in ascending order.",
                        value_preview=str(ladder),
                    )
                ]
            )
        prev = prec
    return ladder


def certify_forward_price_stability(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    yield_annual: Decimal | str | int,
    *,
    precision_ladder: Sequence[int] = DEFAULT_ARSC_PRECISION_LADDER,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    base_policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> ArscCertificate:
    """Certify forward yield-to-price tick-rounding stability via adaptive outward intervals."""
    ladder = _validate_precision_ladder(precision_ladder)
    max_prec = ladder[-1]
    input_policy = DecimalPolicy(
        policy_version=base_policy.policy_version,
        prec=max(base_policy.prec, max_prec),
        rounding_mode=base_policy.rounding_mode,
        emin=base_policy.emin,
        emax=base_policy.emax,
        clamp=base_policy.clamp,
        traps=base_policy.traps,
    )
    y_dec = reject_float_value(yield_annual, "yield_annual", policy=input_policy)

    prepared = prepare_valuation_context(
        contract,
        schedule,
        ledger,
        day_count_registry=day_count_registry,
        policy=base_policy,
    )
    m_y = prepared.compounding_frequency
    exact_base = Fraction(1, 1) + Fraction(y_dec) / Fraction(m_y, 1)
    if exact_base <= 0:
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_COMPOUNDING_DOMAIN,
                    field_path="yield_annual",
                    message=(f"Yield {y_dec} violates nominal periodic domain (1 + y/{m_y} <= 0)."),
                    remediation=f"Supply yield > {-m_y} for m={m_y}.",
                    value_preview=str(y_dec),
                )
            ]
        )

    c_exact = Fraction(contract.coupon_rate)
    y_exact = Fraction(y_dec)
    m_exact = Fraction(m_y, 1)
    quote_tick = contract.quote.tick
    quote_mode = contract.quote.rounding_mode
    emin = base_policy.emin
    emax = base_policy.emax

    steps: list[ArscStepEvidence] = []
    last_dirty: DecimalInterval | None = None
    last_clean: DecimalInterval | None = None
    last_accrued: DecimalInterval | None = None
    last_reason: str | None = None

    for prec in ladder:
        flags: set[str] = {"EXACT_RATIONAL_REENCLOSURE"}
        try:
            hund_int = interval_from_decimal(
                Decimal(100), prec, emin=emin, emax=emax, flag_sink=flags
            )
            one_int = interval_from_decimal(Decimal(1), prec, emin=emin, emax=emax, flag_sink=flags)
            c_int = interval_from_fraction(c_exact, prec, emin=emin, emax=emax, flag_sink=flags)
            y_int = interval_from_fraction(y_exact, prec, emin=emin, emax=emax, flag_sink=flags)
            m_int = interval_from_fraction(m_exact, prec, emin=emin, emax=emax, flag_sink=flags)
            neg_m_int = interval_from_decimal(
                Decimal(-m_y), prec, emin=emin, emax=emax, flag_sink=flags
            )

            b_int = interval_add(
                one_int,
                interval_div(y_int, m_int, prec, emin=emin, emax=emax, flag_sink=flags),
                prec,
                emin=emin,
                emax=emax,
                flag_sink=flags,
            )
            if b_int.lower <= Decimal("0"):
                flags.add("DOMAIN_BASE_NONPOSITIVE_AT_PREC")
                reason = (
                    f"Outward interval base lower endpoint {b_int.lower} <= 0 at prec={prec} "
                    "while exact 1 + y/m > 0; escalating precision."
                )
                steps.append(
                    ArscStepEvidence(
                        precision=prec,
                        dirty=None,
                        clean=None,
                        accrued=None,
                        step_stable=False,
                        escalation_reason=reason,
                        arithmetic_flags=tuple(sorted(flags)),
                    )
                )
                last_reason = reason
                continue

            ln_b = interval_ln(b_int, prec, emin=emin, emax=emax, flag_sink=flags)
            dirty_int = interval_from_decimal(
                Decimal("0"), prec, emin=emin, emax=emax, flag_sink=flags
            )

            for flow in prepared.flows:
                ev = flow.event
                if c_exact == 0 or ev.accrual_fraction_numerator == 0:
                    cf_coupon = interval_from_decimal(
                        Decimal("0"), prec, emin=emin, emax=emax, flag_sink=flags
                    )
                else:
                    alpha_i = interval_from_fraction(
                        Fraction(ev.accrual_fraction_numerator, ev.accrual_fraction_denominator),
                        prec,
                        emin=emin,
                        emax=emax,
                        flag_sink=flags,
                    )
                    cf_coupon = interval_mul(
                        interval_mul(hund_int, c_int, prec, emin=emin, emax=emax, flag_sink=flags),
                        alpha_i,
                        prec,
                        emin=emin,
                        emax=emax,
                        flag_sink=flags,
                    )
                if ev.principal_per_100 == Decimal("0"):
                    cf_principal = interval_from_decimal(
                        Decimal("0"), prec, emin=emin, emax=emax, flag_sink=flags
                    )
                else:
                    cf_principal = interval_from_fraction(
                        Fraction(ev.principal_per_100),
                        prec,
                        emin=emin,
                        emax=emax,
                        flag_sink=flags,
                    )

                cf_int = interval_add(
                    cf_coupon, cf_principal, prec, emin=emin, emax=emax, flag_sink=flags
                )
                tau_int = interval_from_fraction(
                    flow.tau_exact, prec, emin=emin, emax=emax, flag_sink=flags
                )
                exp_arg = interval_mul(
                    interval_mul(neg_m_int, tau_int, prec, emin=emin, emax=emax, flag_sink=flags),
                    ln_b,
                    prec,
                    emin=emin,
                    emax=emax,
                    flag_sink=flags,
                )
                df_int = interval_exp(exp_arg, prec, emin=emin, emax=emax, flag_sink=flags)
                pv_int = interval_mul(cf_int, df_int, prec, emin=emin, emax=emax, flag_sink=flags)
                dirty_int = interval_add(
                    dirty_int, pv_int, prec, emin=emin, emax=emax, flag_sink=flags
                )

            if contract.instrument_type == InstrumentType.ZERO_COUPON:
                ai_int = interval_from_decimal(
                    Decimal("0"), prec, emin=emin, emax=emax, flag_sink=flags
                )
            else:
                ai_res = prepared.accrued_interest
                alpha_ai = interval_from_fraction(
                    Fraction(
                        ai_res.accrual_fraction_numerator,
                        ai_res.accrual_fraction_denominator,
                    ),
                    prec,
                    emin=emin,
                    emax=emax,
                    flag_sink=flags,
                )
                ai_int = interval_mul(
                    interval_mul(hund_int, c_int, prec, emin=emin, emax=emax, flag_sink=flags),
                    alpha_ai,
                    prec,
                    emin=emin,
                    emax=emax,
                    flag_sink=flags,
                )

            clean_int = interval_sub(dirty_int, ai_int, prec, emin=emin, emax=emax, flag_sink=flags)

            d_chk = certify_interval_tick_stability(dirty_int, quote_tick, quote_mode)
            c_chk = certify_interval_tick_stability(clean_int, quote_tick, quote_mode)
            a_chk = certify_interval_tick_stability(ai_int, quote_tick, quote_mode)

            dirty_comp = ArscComponentStability(
                interval=dirty_int,
                rounded_lower=d_chk.lower_tick,
                rounded_upper=d_chk.upper_tick,
                is_stable=d_chk.is_stable,
            )
            clean_comp = ArscComponentStability(
                interval=clean_int,
                rounded_lower=c_chk.lower_tick,
                rounded_upper=c_chk.upper_tick,
                is_stable=c_chk.is_stable,
            )
            ai_comp = ArscComponentStability(
                interval=ai_int,
                rounded_lower=a_chk.lower_tick,
                rounded_upper=a_chk.upper_tick,
                is_stable=a_chk.is_stable,
            )

            last_dirty = dirty_int
            last_clean = clean_int
            last_accrued = ai_int

            if d_chk.is_stable and c_chk.is_stable and a_chk.is_stable:
                steps.append(
                    ArscStepEvidence(
                        precision=prec,
                        dirty=dirty_comp,
                        clean=clean_comp,
                        accrued=ai_comp,
                        step_stable=True,
                        escalation_reason=None,
                        arithmetic_flags=tuple(sorted(flags)),
                    )
                )
                return ArscCertificate(
                    certificate_version=ARSC_CERTIFICATE_VERSION,
                    interval_method_version=ARSC_INTERVAL_METHOD_VERSION,
                    path_scope=ARSC_PATH_SCOPE,
                    scope_disclaimer=ARSC_SCOPE_DISCLAIMER,
                    instrument_id=contract.instrument_id,
                    settlement_date=schedule.settlement_date,
                    yield_annual=y_dec,
                    quote_tick=quote_tick,
                    quote_rounding_mode=quote_mode,
                    precision_ladder=ladder,
                    status=ArscStatus.STABLE,
                    resolved_precision=prec,
                    dirty_interval=dirty_int,
                    clean_interval=clean_int,
                    accrued_interval=ai_int,
                    certified_dirty_price_per_100=d_chk.lower_tick,
                    certified_clean_price_per_100=c_chk.lower_tick,
                    certified_accrued_interest_per_100=a_chk.lower_tick,
                    steps=tuple(steps),
                    unresolved_reason=None,
                )

            mismatches: list[str] = []
            if not d_chk.is_stable:
                mismatches.append(f"dirty [{d_chk.lower_tick}, {d_chk.upper_tick}]")
            if not c_chk.is_stable:
                mismatches.append(f"clean [{c_chk.lower_tick}, {c_chk.upper_tick}]")
            if not a_chk.is_stable:
                mismatches.append(f"accrued [{a_chk.lower_tick}, {a_chk.upper_tick}]")
            reason = f"Tick boundary disagreement at prec={prec}: {', '.join(mismatches)}."
            last_reason = reason
            steps.append(
                ArscStepEvidence(
                    precision=prec,
                    dirty=dirty_comp,
                    clean=clean_comp,
                    accrued=ai_comp,
                    step_stable=False,
                    escalation_reason=reason,
                    arithmetic_flags=tuple(sorted(flags)),
                )
            )
        except IndentureError as exc:
            if exc.details[0].code != ErrorCode.ROUNDING_UNRESOLVED:
                raise
            flags.add("INTERVAL_OVERFLOW_OR_LIMIT")
            reason = f"Arithmetic boundary at prec={prec}: {exc.details[0].message}"
            last_reason = reason
            steps.append(
                ArscStepEvidence(
                    precision=prec,
                    dirty=None,
                    clean=None,
                    accrued=None,
                    step_stable=False,
                    escalation_reason=reason,
                    arithmetic_flags=tuple(sorted(flags)),
                )
            )

    return ArscCertificate(
        certificate_version=ARSC_CERTIFICATE_VERSION,
        interval_method_version=ARSC_INTERVAL_METHOD_VERSION,
        path_scope=ARSC_PATH_SCOPE,
        scope_disclaimer=ARSC_SCOPE_DISCLAIMER,
        instrument_id=contract.instrument_id,
        settlement_date=schedule.settlement_date,
        yield_annual=y_dec,
        quote_tick=quote_tick,
        quote_rounding_mode=quote_mode,
        precision_ladder=ladder,
        status=ArscStatus.ROUNDING_UNRESOLVED,
        resolved_precision=None,
        dirty_interval=last_dirty,
        clean_interval=last_clean,
        accrued_interval=last_accrued,
        certified_dirty_price_per_100=None,
        certified_clean_price_per_100=None,
        certified_accrued_interest_per_100=None,
        steps=tuple(steps),
        unresolved_reason=last_reason or f"Rounding unresolved across precision ladder {ladder}.",
    )


def compare_arsc_against_references(
    contract: CanonicalBondContract,
    schedule: BondSchedule,
    ledger: CashFlowLedger,
    yield_annual: Decimal | str | int,
    *,
    fixed_precisions: Sequence[int] = (50, 120),
    reference_precision: int = 600,
    precision_ladder: Sequence[int] = DEFAULT_ARSC_PRECISION_LADDER,
    day_count_registry: DayCountRegistry = DEFAULT_DAY_COUNT_REGISTRY,
    base_policy: DecimalPolicy = DEFAULT_DECIMAL_POLICY,
) -> ArscReferenceComparison:
    """Audit ARSC enclosures against fixed-precision runs and a high-precision oracle."""
    if (
        isinstance(reference_precision, bool)
        or not isinstance(reference_precision, int)
        or reference_precision < 512
        or reference_precision > 1000
    ):
        raise IndentureError(
            [
                ErrorDetail(
                    code=ErrorCode.INVALID_INPUT_TYPE,
                    field_path="arsc.reference_precision",
                    message="reference_precision must be an integer in [512, 1000].",
                    remediation="Supply reference_precision >= 512 (default 600).",
                )
            ]
        )
    for fp in fixed_precisions:
        if isinstance(fp, bool) or not isinstance(fp, int) or fp <= 0 or fp > 1000:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="arsc.fixed_precisions",
                        message="Each fixed precision must be an integer in [1, 1000].",
                        remediation="Supply positive integer precisions <= 1000.",
                    )
                ]
            )

    cert = certify_forward_price_stability(
        contract,
        schedule,
        ledger,
        yield_annual,
        precision_ladder=precision_ladder,
        day_count_registry=day_count_registry,
        base_policy=base_policy,
    )
    ref_policy = DecimalPolicy(
        policy_version=base_policy.policy_version,
        prec=reference_precision,
        rounding_mode=base_policy.rounding_mode,
        emin=base_policy.emin,
        emax=base_policy.emax,
        clamp=base_policy.clamp,
        traps=base_policy.traps,
    )
    ref_val = price_bond_from_yield(
        contract,
        schedule,
        ledger,
        yield_annual,
        day_count_registry=day_count_registry,
        policy=ref_policy,
    )

    encloses_dirty = cert.dirty_interval is not None and cert.dirty_interval.contains(
        ref_val.dirty_price_per_100
    )
    encloses_clean = cert.clean_interval is not None and cert.clean_interval.contains(
        ref_val.clean_price_per_100
    )
    encloses_ai = cert.accrued_interval is not None and cert.accrued_interval.contains(
        ref_val.accrued_interest.accrued_interest_per_100
    )

    runs: list[ArscFixedPrecisionRun] = []
    for fp in fixed_precisions:
        fp_policy = DecimalPolicy(
            policy_version=base_policy.policy_version,
            prec=fp,
            rounding_mode=base_policy.rounding_mode,
            emin=base_policy.emin,
            emax=base_policy.emax,
            clamp=base_policy.clamp,
            traps=base_policy.traps,
        )
        fp_val = price_bond_from_yield(
            contract,
            schedule,
            ledger,
            yield_annual,
            day_count_registry=day_count_registry,
            policy=fp_policy,
        )
        runs.append(
            ArscFixedPrecisionRun(
                precision=fp,
                dirty_price_per_100=fp_val.dirty_price_per_100,
                clean_price_per_100=fp_val.clean_price_per_100,
                rounded_dirty_price_per_100=fp_val.rounded_dirty_price_per_100,
                rounded_clean_price_per_100=fp_val.rounded_clean_price_per_100,
                matches_reference_rounded_dirty=(
                    fp_val.rounded_dirty_price_per_100 == ref_val.rounded_dirty_price_per_100
                ),
                matches_reference_rounded_clean=(
                    fp_val.rounded_clean_price_per_100 == ref_val.rounded_clean_price_per_100
                ),
            )
        )

    return ArscReferenceComparison(
        arsc_certificate=cert,
        reference_precision=reference_precision,
        reference_dirty_price_per_100=ref_val.dirty_price_per_100,
        reference_clean_price_per_100=ref_val.clean_price_per_100,
        reference_accrued_interest_per_100=ref_val.accrued_interest.accrued_interest_per_100,
        reference_rounded_dirty_price_per_100=ref_val.rounded_dirty_price_per_100,
        reference_rounded_clean_price_per_100=ref_val.rounded_clean_price_per_100,
        encloses_dirty_reference=encloses_dirty,
        encloses_clean_reference=encloses_clean,
        encloses_accrued_reference=encloses_ai,
        zero_under_enclosures=(encloses_dirty and encloses_clean and encloses_ai),
        fixed_runs=tuple(runs),
    )
