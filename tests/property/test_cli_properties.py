"""Property-based tests for CLI parsing and deterministic payload behavior."""

from __future__ import annotations

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from indenture.cli import format_status_payload, main


@pytest.mark.property
@given(
    unknown_flag=st.text(
        alphabet=st.characters(min_codepoint=97, max_codepoint=122),
        min_size=2,
        max_size=16,
    ).filter(lambda s: s not in {"help", "version", "status"})
)
def test_unknown_flags_fail_predictably(unknown_flag: str) -> None:
    """Arbitrary unrecognized flags terminate cleanly via SystemExit(2)."""
    with pytest.raises(SystemExit) as exc_info:
        main([f"--{unknown_flag}"])
    assert exc_info.value.code == 2


@pytest.mark.property
def test_status_payload_json_roundtrip_is_deterministic() -> None:
    """Repeated status serialization produces identical canonical JSON."""
    first = json.dumps(format_status_payload(), sort_keys=True)
    second = json.dumps(format_status_payload(), sort_keys=True)
    assert first == second
