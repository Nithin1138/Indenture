"""Property-based tests for canonical decimal normalization and contract fingerprints."""

from __future__ import annotations

from copy import deepcopy as clone_payload
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from indenture.compiler import compile_term_sheet
from indenture.domain.decimals import canonical_decimal_str


@pytest.mark.property
@given(
    whole=st.integers(min_value=0, max_value=9999),
    frac=st.integers(min_value=0, max_value=999999),
    extra_zeros=st.integers(min_value=0, max_value=6),
)
def test_canonical_decimal_trailing_zero_normalization(
    whole: int,
    frac: int,
    extra_zeros: int,
) -> None:
    """Adding trailing fractional zeros preserves canonical decimal string representation."""
    base_str = f"{whole}.{frac:06d}"
    padded_str = base_str + ("0" * extra_zeros)
    assert canonical_decimal_str(Decimal(base_str)) == canonical_decimal_str(Decimal(padded_str))


@pytest.mark.property
@given(
    trailing_zeros=st.integers(min_value=0, max_value=6),
    coupon_bp=st.integers(min_value=1, max_value=1500),
)
def test_fingerprint_invariant_to_trailing_zeros_and_sensitive_to_coupon(
    valid_bullet_termsheet_dict: dict[str, Any],
    trailing_zeros: int,
    coupon_bp: int,
) -> None:
    """Semantically equal decimal representations yield identical convention fingerprints."""
    rate_dec = Decimal(coupon_bp) / Decimal("10000")
    p1 = clone_payload(valid_bullet_termsheet_dict)
    p1["coupon_rate"] = format(rate_dec, "f")

    p2 = clone_payload(valid_bullet_termsheet_dict)
    p2["coupon_rate"] = format(rate_dec, "f") + ("0" * trailing_zeros)

    r1 = compile_term_sheet(p1)
    r2 = compile_term_sheet(p2)
    assert r1.convention_fingerprint == r2.convention_fingerprint

    # Bump coupon by 1bp and verify fingerprint changes
    p3 = clone_payload(valid_bullet_termsheet_dict)
    p3["coupon_rate"] = format(rate_dec + Decimal("0.0001"), "f")
    r3 = compile_term_sheet(p3)
    assert r3.convention_fingerprint != r1.convention_fingerprint
