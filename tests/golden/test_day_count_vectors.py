"""Independent golden vector tests for all six Release 1 day-count conventions."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction

import pytest

from indenture.conventions.day_count import (
    DEFAULT_DAY_COUNT_REGISTRY,
    DayCountContext,
)
from indenture.domain.enums import DayCountConvention

_US = DayCountConvention.THIRTY_360_US_NASD
_EU = DayCountConvention.THIRTY_E_360_EURO


@pytest.mark.golden
@pytest.mark.parametrize(
    ("convention", "start", "end", "eom", "expected_num", "expected_den"),
    [
        # 30_360_US_NASD vs 30E_360_EURO edge cases (CONVENTION_MATRIX.md §2)
        (_US, date(2025, 1, 30), date(2025, 3, 31), True, 60, 360),
        (_US, date(2025, 1, 30), date(2025, 3, 31), False, 60, 360),
        (_EU, date(2025, 1, 30), date(2025, 3, 31), None, 60, 360),
        (_US, date(2025, 1, 29), date(2025, 3, 31), True, 62, 360),
        (_EU, date(2025, 1, 29), date(2025, 3, 31), None, 61, 360),
        (_US, date(2025, 2, 28), date(2025, 3, 31), True, 30, 360),
        (_US, date(2025, 2, 28), date(2025, 3, 31), False, 33, 360),
        (_EU, date(2025, 2, 28), date(2025, 3, 31), None, 32, 360),
        (_US, date(2024, 2, 29), date(2025, 2, 28), True, 360, 360),
        (_US, date(2024, 2, 29), date(2025, 2, 28), False, 359, 360),
        (_EU, date(2024, 2, 29), date(2025, 2, 28), None, 359, 360),
        # Feb leap-year boundary (Worked Example 2: 2024-02-29 to 2024-03-31)
        (_US, date(2024, 2, 29), date(2024, 3, 31), True, 30, 360),
        (_US, date(2024, 2, 29), date(2024, 3, 31), False, 32, 360),
        (_EU, date(2024, 2, 29), date(2024, 3, 31), None, 31, 360),
        (DayCountConvention.ACT_360, date(2024, 2, 29), date(2024, 3, 31), None, 31, 360),
        (DayCountConvention.ACT_365F, date(2024, 2, 29), date(2024, 3, 31), None, 31, 365),
        (DayCountConvention.ACT_ACT_ISDA, date(2024, 2, 29), date(2024, 3, 31), None, 31, 366),
        # 30_360_US_NASD EOM vs Euro on Feb-end coupon boundaries
        (_US, date(2024, 8, 31), date(2025, 2, 28), True, 178, 360),
        (_EU, date(2024, 8, 31), date(2025, 2, 28), None, 178, 360),
        (_US, date(2025, 2, 28), date(2025, 8, 31), True, 180, 360),
        (_EU, date(2025, 2, 28), date(2025, 8, 31), None, 182, 360),
        # Same-month 30->31 zero-day degeneracy
        (_US, date(2025, 3, 30), date(2025, 3, 31), False, 0, 360),
        (_EU, date(2025, 3, 30), date(2025, 3, 31), None, 0, 360),
        # Month-end 31->31 vectors catching d1==31 and d2==31 normalization rules
        (_US, date(2025, 1, 31), date(2025, 3, 31), True, 60, 360),
        (_US, date(2025, 1, 31), date(2025, 3, 31), False, 60, 360),
        (_EU, date(2025, 1, 31), date(2025, 3, 31), None, 60, 360),
        (_US, date(2025, 1, 31), date(2025, 5, 31), False, 120, 360),
    ],
)
def test_golden_standard_day_count_vectors(
    convention: DayCountConvention,
    start: date,
    end: date,
    eom: bool | None,
    expected_num: int,
    expected_den: int,
) -> None:
    """Standard day counts match hand-checked exact rational expectations."""
    impl = DEFAULT_DAY_COUNT_REGISTRY.get(convention)
    ctx = DayCountContext(end_of_month=eom) if eom is not None else DayCountContext()
    res = impl.fraction(start, end, ctx)

    expected = Fraction(expected_num, expected_den)
    actual = Fraction(res.exact_numerator, res.exact_denominator)
    assert actual == expected
    ctx50 = Context(prec=50, rounding=ROUND_HALF_EVEN)
    expected_dec = ctx50.divide(Decimal(expected.numerator), Decimal(expected.denominator))
    assert ctx50.abs(ctx50.subtract(res.fraction, expected_dec)) <= Decimal("1e-48")


@pytest.mark.golden
def test_golden_act_act_isda_cross_year_and_multi_year() -> None:
    """ACT_ACT_ISDA splits leap and non-leap year boundaries accurately."""
    impl = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA)

    r1 = impl.fraction(date(2024, 1, 1), date(2024, 7, 1))
    assert Fraction(r1.exact_numerator, r1.exact_denominator) == Fraction(182, 366)

    r2 = impl.fraction(date(2023, 10, 1), date(2024, 4, 1))
    expected_r2 = Fraction(92, 365) + Fraction(91, 366)
    assert Fraction(r2.exact_numerator, r2.exact_denominator) == expected_r2
    assert len(r2.slices) == 2

    r3 = impl.fraction(date(2023, 6, 15), date(2026, 6, 15))
    expected_r3 = Fraction(200, 365) + Fraction(366, 366) + Fraction(365, 365) + Fraction(165, 365)
    assert Fraction(r3.exact_numerator, r3.exact_denominator) == expected_r3


@pytest.mark.golden
def test_golden_act_act_icma_regular_and_stub_vectors() -> None:
    """ACT_ACT_ICMA handles regular periods, short stubs, long stubs, and mid-stub AI."""
    impl = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ICMA)

    # 1. Worked Example 2: 2024-02-29 to 2024-03-31 inside [2024-02-29, 2024-08-31) (184 days), m=2
    r_feb = impl.fraction(
        date(2024, 2, 29),
        date(2024, 3, 31),
        DayCountContext(
            frequency=2,
            reference_grid=(date(2024, 2, 29), date(2024, 8, 31)),
        ),
    )
    assert Fraction(r_feb.exact_numerator, r_feb.exact_denominator) == Fraction(31, 368)

    # 2. Regular semiannual period == 1/2 exactly
    r_reg = impl.fraction(
        date(2025, 1, 15),
        date(2025, 7, 15),
        DayCountContext(
            frequency=2,
            reference_grid=(date(2025, 1, 15), date(2025, 7, 15)),
        ),
    )
    assert Fraction(r_reg.exact_numerator, r_reg.exact_denominator) == Fraction(1, 2)

    # 3. Short initial stub [2025-03-01, 2025-07-15) (136 days) in [2025-01-15, 2025-07-15) (181d)
    r_short = impl.fraction(
        date(2025, 3, 1),
        date(2025, 7, 15),
        DayCountContext(
            frequency=2,
            reference_grid=(date(2025, 1, 15), date(2025, 7, 15)),
        ),
    )
    assert Fraction(r_short.exact_numerator, r_short.exact_denominator) == Fraction(136, 362)

    # 4. Long initial stub [2024-11-01, 2025-07-15) split at 2025-01-15
    long_grid = (date(2024, 7, 15), date(2025, 1, 15), date(2025, 7, 15))
    r_long = impl.fraction(
        date(2024, 11, 1),
        date(2025, 7, 15),
        DayCountContext(frequency=2, reference_grid=long_grid),
    )
    assert Fraction(r_long.exact_numerator, r_long.exact_denominator) == (
        Fraction(75, 368) + Fraction(1, 2)
    )

    # 5. Mid-stub accrued interest at 2024-12-01 and 2025-03-01 inside the long stub
    r_mid_dec = impl.fraction(
        date(2024, 11, 1),
        date(2024, 12, 1),
        DayCountContext(frequency=2, reference_grid=long_grid),
    )
    assert Fraction(r_mid_dec.exact_numerator, r_mid_dec.exact_denominator) == Fraction(30, 368)

    r_mid_mar = impl.fraction(
        date(2024, 11, 1),
        date(2025, 3, 1),
        DayCountContext(frequency=2, reference_grid=long_grid),
    )
    assert Fraction(r_mid_mar.exact_numerator, r_mid_mar.exact_denominator) == (
        Fraction(75, 368) + Fraction(45, 362)
    )

    # 6. Forward-anchored final stub [2025-07-15, 2025-10-15) (92d) in [2025-07-15, 2026-01-15)
    r_final_stub = impl.fraction(
        date(2025, 7, 15),
        date(2025, 10, 15),
        DayCountContext(
            frequency=2,
            reference_grid=(date(2025, 7, 15), date(2026, 1, 15)),
        ),
    )
    assert Fraction(r_final_stub.exact_numerator, r_final_stub.exact_denominator) == Fraction(
        92, 368
    )

    # 7. Regular full periods for annual (1), quarterly (4), and monthly (12) frequencies
    for freq, ref_end in (
        (1, date(2026, 1, 15)),
        (4, date(2025, 4, 15)),
        (12, date(2025, 2, 15)),
    ):
        r_freq = impl.fraction(
            date(2025, 1, 15),
            ref_end,
            DayCountContext(frequency=freq, reference_grid=(date(2025, 1, 15), ref_end)),
        )
        assert Fraction(r_freq.exact_numerator, r_freq.exact_denominator) == Fraction(1, freq)


@pytest.mark.golden
def test_golden_act_act_isda_year_9999_boundary() -> None:
    """ACT_ACT_ISDA handles intervals terminating in Python's maximum year 9999."""
    impl = DEFAULT_DAY_COUNT_REGISTRY.get(DayCountConvention.ACT_ACT_ISDA)
    r = impl.fraction(date(9999, 1, 1), date(9999, 12, 31))
    assert Fraction(r.exact_numerator, r.exact_denominator) == Fraction(364, 365)


@pytest.mark.golden
def test_golden_isda_2006_thirty_360_us_feb_eom_semantics() -> None:
    """ISDA 2006 §4.16(f) 30U/360 sets D2=30 only when both D1 and D2 are February EOM."""
    impl = DEFAULT_DAY_COUNT_REGISTRY.get(_US)

    # Full-year Feb-end to Feb-end (both Feb EOM under EOM=True -> exact 1.0)
    feb_to_feb = impl.fraction(
        date(2025, 2, 28), date(2026, 2, 28), DayCountContext(end_of_month=True)
    )
    assert Fraction(feb_to_feb.exact_numerator, feb_to_feb.exact_denominator) == Fraction(360, 360)

    # Start is Aug 31 (not Feb EOM), end is Feb 28 -> ISDA 30U/360 leaves D2=28 (178/360)
    aug_to_feb = impl.fraction(
        date(2024, 8, 31), date(2025, 2, 28), DayCountContext(end_of_month=True)
    )
    assert Fraction(aug_to_feb.exact_numerator, aug_to_feb.exact_denominator) == Fraction(178, 360)

    # Leap-year Feb 28/29 -> non-leap Feb 28 (both Feb EOM when EOM=True -> 360/360)
    leap_to_std = impl.fraction(
        date(2024, 2, 29), date(2025, 2, 28), DayCountContext(end_of_month=True)
    )
    assert Fraction(leap_to_std.exact_numerator, leap_to_std.exact_denominator) == Fraction(
        360, 360
    )
