"""Indenture: deterministic, convention-aware bond valuation and research system.

Currently includes strict boundary schemas, typed domain errors,
immutable canonical contract compilation, provenance tracking,
convention/calendar registries, six verified day-count implementations,
bond schedule compilation, and CLI validation.
Financial cashflow generation, pricing, yield solving, demand curves,
ARSC, and replay modules follow in subsequent releases.
"""

from __future__ import annotations

__all__ = ["PROJECT_STATUS", "__version__"]

__version__ = "0.1.0"
PROJECT_STATUS = "conventions-and-schedule"
