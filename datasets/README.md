# Datasets

> **Status:** Scaffold placeholder; no datasets or fixtures are committed yet.

## Data Governance Rules

1. **Deterministic core fixtures:** Sample evaluation term sheets and reference vectors committed in future phases must be small, deterministic, offline-accessible, and free of proprietary or sensitive data.
2. **Explicit provenance:** Every dataset must record its source, schema version, units, timestamps, and explicit `data_provenance` (`EMPIRICAL` or `SYNTHETIC_EXPERIMENT`).
3. **Local/private data isolation:** Local working datasets and private data files belong under `datasets/local/` or `datasets/private/`, both of which are Git-ignored (`*.parquet` and `*.feather` are also Git-ignored).
