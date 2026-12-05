"""Indenture: deterministic, convention-aware bond valuation and research system.

Currently includes strict boundary schemas, typed domain errors,
immutable canonical contract compilation, provenance tracking,
convention/calendar registries, six verified day-count implementations,
bond schedule compilation, Decimal numerical policy, outward-rounded
interval primitives, contractual cash-flow generation, market-data trust gates and
immutable snapshots, baseline periodic yield pricing, safeguarded price-to-yield
solving, analytical/FD risk sensitivities, forward ARSC stability certification,
separated observed & order-book demand analytics, canonical evidence receipts,
version-aware deterministic replay, CLI validation/pricing/verification/research,
and reproducible C2D/ARSC/demand/ablation research runners.
Batch orchestration and performance benchmarks follow in subsequent releases.
"""

from __future__ import annotations

from indenture.domain.canonical import DEFAULT_ENGINE_VERSION

__all__ = ["PROJECT_STATUS", "__version__"]

__version__ = DEFAULT_ENGINE_VERSION
PROJECT_STATUS = "research-experiments-ready"
