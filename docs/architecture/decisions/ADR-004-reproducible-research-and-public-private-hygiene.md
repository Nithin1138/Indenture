# ADR-004: Reproducible Research Controls and Public/Private Repository Hygiene

- **Status:** Accepted (Phase 0)
- **Date:** 2026-12-05

## Context

Indenture combines an open-source public deliverable repository with rigorous quantitative research (C2D, ARSC, ablations) and agent-orchestrated engineering. Mixing internal prompts, raw assessment PDFs, credentials, or ephemeral research artifacts into the public Git tree degrades repository quality and violates governance boundaries.

## Decision

1. Keep all internal AI prompts, phase runbooks, agent-control logs (`private/agent-control/`), Antigravity rules/skills (`.agents/`, `AGENTS.md`), local datasets, and original assessment PDFs (`docs/reference/`) strictly local and Git-ignored.
2. Publish only verified engineering deliverables, product/mathematical/research specs, source code, tests, lockfiles, and reproducible results to the public `main` branch.
3. Require independent ground truth, fixed random seeds, disjoint held-out scenario families, and explicit falsification/null-result reporting for all research experiments.

## Alternatives Considered

- **Committing internal agent coordination files and prompts publicly:** Adds noise unrelated to product verification and leaks internal prompt scaffolding.

## Consequences

- Clean, reviewer-friendly public GitHub repository verified via `git check-ignore` and `PUBLICATION_AUDIT.md`.
- Complete local audit trail preserved in `private/agent-control/` for engineering traceability and mandatory AI audit reporting.
