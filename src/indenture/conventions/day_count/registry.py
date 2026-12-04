"""Day-count convention registry with conformance gating."""

from __future__ import annotations

from indenture.conventions.day_count.base import DayCountSpec
from indenture.conventions.day_count.implementations import (
    Actual360,
    Actual365Fixed,
    ActualActualICMA,
    ActualActualISDA,
    Thirty360USNasd,
    ThirtyE360Euro,
)
from indenture.domain.enums import DayCountConvention
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError


class DayCountRegistry:
    """Explicit registry mapping stable convention IDs to verified implementations."""

    def __init__(self) -> None:
        self._entries: dict[DayCountConvention, DayCountSpec] = {}
        self._frozen = False

    @property
    def is_frozen(self) -> bool:
        """Return True once the registry has been locked against further writes."""
        return self._frozen

    def freeze(self) -> None:
        """Lock the registry so built-in conventions cannot be mutated globally."""
        self._frozen = True

    def register(self, spec: DayCountSpec) -> None:
        """Register a day-count implementation requiring declared conformance vectors."""
        if self._frozen:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION_CONTEXT,
                        field_path="day_count.registry",
                        message="DayCountRegistry is frozen and cannot be mutated.",
                        remediation="Create a new DayCountRegistry instance for custom tests.",
                    )
                ]
            )
        if not spec.has_conformance_vectors:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION,
                        field_path="day_count.registry",
                        message=(
                            f"Convention {spec.convention_id.value} cannot be registered "
                            "without conformance vectors."
                        ),
                        remediation="Supply verified conformance vectors before registration.",
                        value_preview=spec.convention_id.value,
                    )
                ]
            )
        self._entries[spec.convention_id] = spec

    def get(self, convention_id: DayCountConvention) -> DayCountSpec:
        """Retrieve a registered day-count convention or raise UNSUPPORTED_CONVENTION."""
        if convention_id not in self._entries:
            raise IndentureError(
                [
                    ErrorDetail(
                        code=ErrorCode.UNSUPPORTED_CONVENTION,
                        field_path="day_count.convention_id",
                        message=f"Day-count convention {convention_id.value!r} is not registered.",
                        remediation="Use one of the six supported Release 1 day counts.",
                        value_preview=convention_id.value,
                    )
                ]
            )
        return self._entries[convention_id]

    def supported_ids(self) -> tuple[DayCountConvention, ...]:
        """Return all registered convention IDs in deterministic enum order."""
        return tuple(c for c in DayCountConvention if c in self._entries)

    def list_conventions(self) -> tuple[DayCountSpec, ...]:
        """Return all registered convention specs in deterministic order."""
        return tuple(self._entries[c] for c in self.supported_ids())


def _build_default_registry() -> DayCountRegistry:
    registry = DayCountRegistry()
    for spec in (
        Thirty360USNasd(),
        ThirtyE360Euro(),
        Actual360(),
        Actual365Fixed(),
        ActualActualISDA(),
        ActualActualICMA(),
    ):
        registry.register(spec)
    registry.freeze()
    return registry


DEFAULT_DAY_COUNT_REGISTRY = _build_default_registry()
