"""Immutable provenance metadata models for compiled contracts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class FieldProvenance:
    """Source attribution for an individual contractual term."""

    field_path: str
    raw_value: str | None
    source_kind: str


@dataclass(frozen=True, slots=True)
class ContractProvenance:
    """Term-sheet source metadata preserved alongside a compiled contract."""

    term_sheet_source: str
    source_reference: str
    field_sources: Mapping[str, FieldProvenance] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.field_sources, MappingProxyType):
            object.__setattr__(
                self,
                "field_sources",
                MappingProxyType(dict(self.field_sources)),
            )
