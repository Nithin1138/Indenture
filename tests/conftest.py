"""Shared pytest fixtures for the Indenture test suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """Return the root directory of the Indenture repository."""
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def valid_bullet_termsheet_dict() -> dict[str, Any]:
    """Return a valid fixed-rate bullet bond term-sheet dictionary."""
    return {
        "schema_version": "1.0",
        "instrument_id": "IND-GOV-001",
        "instrument_type": "FIXED_RATE_BULLET",
        "currency": "INR",
        "face_value_per_unit": "100.00",
        "coupon_rate": "0.0725",
        "coupon_frequency_per_year": 2,
        "issue_date": "2025-01-15",
        "accrual_start_date": "2025-01-15",
        "first_coupon_date": "2025-07-15",
        "last_coupon_date": None,
        "maturity_date": "2030-01-15",
        "schedule": {
            "generation_direction": "BACKWARD",
            "roll_convention": "DAY_15",
            "end_of_month": False,
            "stub_rule": "NONE",
            "business_day_convention": "MODIFIED_FOLLOWING",
            "calendar_id": "EXAMPLE_INR_CALENDAR",
            "calendar_version": "2026.1",
        },
        "accrual_day_count": "30_360_US_NASD",
        "settlement": {
            "trade_date": None,
            "settlement_date": "2026-02-10",
            "settlement_lag_business_days": None,
            "settlement_calendar_id": None,
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": 2,
            "time_basis": "30_360_US_NASD",
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_UP",
        },
        "provenance": {
            "term_sheet_source": "sample_dataset",
            "source_reference": "fixtures/bonds/IND-GOV-001.json",
        },
    }


@pytest.fixture(scope="session")
def valid_zero_coupon_termsheet_dict() -> dict[str, Any]:
    """Return a valid zero-coupon bond term-sheet dictionary using T+1 lag."""
    return {
        "schema_version": "1.0",
        "instrument_id": "IND-ZCB-001",
        "instrument_type": "ZERO_COUPON",
        "currency": "USD",
        "face_value_per_unit": "100",
        "coupon_rate": "0",
        "coupon_frequency_per_year": None,
        "issue_date": "2025-03-01",
        "accrual_start_date": "2025-03-01",
        "first_coupon_date": None,
        "last_coupon_date": None,
        "maturity_date": "2027-03-01",
        "schedule": {
            "generation_direction": "BACKWARD",
            "roll_convention": "DAY_01",
            "end_of_month": False,
            "stub_rule": "NONE",
            "business_day_convention": "FOLLOWING",
            "calendar_id": "WEEKEND_ONLY",
            "calendar_version": "2026.1",
        },
        "accrual_day_count": "ACT_365F",
        "settlement": {
            "trade_date": "2026-02-10",
            "settlement_date": None,
            "settlement_lag_business_days": 1,
            "settlement_calendar_id": "WEEKEND_ONLY",
        },
        "yield_convention": {
            "method": "NOMINAL_PERIODIC",
            "compounding_frequency_per_year": 2,
            "time_basis": "ACT_365F",
        },
        "quote": {
            "basis": "PER_100_FACE",
            "tick": "0.0001",
            "rounding_mode": "ROUND_HALF_EVEN",
        },
        "provenance": {
            "term_sheet_source": "synthetic_fixture",
            "source_reference": "fixtures/bonds/IND-ZCB-001.json",
        },
    }
