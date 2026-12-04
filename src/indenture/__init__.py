"""Indenture: deterministic, convention-aware bond valuation and research system.

Currently includes strict boundary schemas, typed domain errors,
immutable canonical contract compilation, provenance tracking,
convention/calendar registries, six verified day-count implementations,
bond schedule compilation, Decimal numerical policy, outward-rounded interval
primitives, contractual cash-flow generation, market-data trust gates and
immutable snapshots, baseline periodic yield pricing, safeguarded price-to-yield
solving, analytical/FD risk sensitivities, forward ARSC stability certification,
and CLI validation.
Demand analytics, receipts, and replay modules follow in subsequent releases.
"""

from __future__ import annotations

__all__ = ["PROJECT_STATUS", "__version__"]

__version__ = "0.1.0"
PROJECT_STATUS = "trust-gate-and-arsc"
