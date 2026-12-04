# API and CLI Reference

## Implemented CLI (Current Scaffold)

### `indenture --version`

Prints the installed package version (`indenture 0.1.0`).

### `indenture status`

Emits deterministic JSON describing package identity, runtime Python version, and scaffold status:

```json
{
  "note": "Governance and CI scaffold ready; financial calculation modules are planned.",
  "package": "indenture",
  "product": "Indenture",
  "python_version": "3.12.13",
  "status": "scaffold",
  "version": "0.1.0"
}
```

## Planned CLI Surface (PRD Section 12)

The following subcommands are specified in [`docs/product/PRD.md`](../product/PRD.md) and are **not yet implemented**:

- `indenture price` — Single-bond valuation and canonical receipt generation.
- `indenture batch` — Deterministic sequential/parallel batch valuation.
- `indenture replay` — Version-aware receipt recomputation and stage-hash comparison.
- `indenture verify` — Integrity and verification suite check on a receipt.
- `indenture demand observed` / `indenture demand orderbook` — Separated demand-elasticity pipelines.
- `indenture research run` — Reproducible C2D, ARSC, and ablation experiment suites.
- `indenture benchmark` — Throughput and tail-latency measurement harness.
