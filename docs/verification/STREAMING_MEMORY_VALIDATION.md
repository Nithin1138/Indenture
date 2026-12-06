# Streaming Memory & Process-Level Peak RSS Validation

> **Status:** Executed & Measured (`macOS-27.2.1-arm64-arm-64bit`, Python `3.12.13`, `/usr/bin/time -l` kernel `maximum resident set size`)

---

## 1. Memory & Disk Complexity Accounting

Indenture separates its batch output and deduplication modes explicitly so callers never confuse in-memory JSON collection with bounded-memory NDJSON streaming:

1. **Streaming NDJSON Mode (`indenture batch --input-format ndjson --lean --ndjson-out --chunk-size C`):**
   - **Process Heap RAM:** $O(C)$ where $C$ is `--chunk-size` (`1..5000`). Input items are parsed and valued one chunk of size $C$ at a time (`_open_ndjson_manifest_stream` + `iter_batch_chunk_valuations`).
   - **Cross-Chunk Uniqueness Index (`DiskBackedItemIdIndex`):** Stores unique `item_id` strings in an unlogged temporary SQLite `WITHOUT ROWID` table (`PRAGMA cache_size = -1024`, capping page cache at `1 MiB` regardless of $N$) backed by a staging buffer of at most $C$ entries. Thus heap deduplication overhead stays $O(C + \text{1 MiB})$, while temporary disk storage scales as $O(N)$.
2. **Collected JSON Output Mode (`indenture batch` without `--ndjson-out`, or non-`--lean` receipts):**
   - Materializes all $N$ `BatchItemResult` objects (and optional `~51 KB` canonical receipts) before emitting a single sorted JSON document, scaling host RAM as $O(N)$.

---

## 2. Independent Process-Level Peak RSS Measurements (`/usr/bin/time -l`)

Measured on fresh isolated subprocesses running `.venv/bin/indenture batch --input-format ndjson --mode SEQUENTIAL --chunk-size 250 --lean`:

| Workload | `N` | Input Size | Output Size | Exit Code | Wall Time (ms) | Kernel Peak RSS (`KiB` / `MiB`) | Behavior Verified |
|---|---:|---:|---:|---:|---:|---:|---|
| Streaming (`--ndjson-out`) | `2,000` | `5.00 MiB` | `0.72 MiB` | `0` | `1,721.1` | `61,232 KiB` (`59.80 MiB`) | Baseline stream floor |
| Streaming (`--ndjson-out`) | `10,000` | `24.99 MiB` | `3.61 MiB` | `0` | `5,850.8` | `59,056 KiB` (`57.67 MiB`) | `5x` input, `0` RSS growth |
| Streaming (`--ndjson-out`) | `30,000` | `74.98 MiB` | `10.84 MiB` | `0` | `17,320.5` | `60,080 KiB` (`58.67 MiB`) | `15x` input, flat RSS (`~58.7 MiB`) |
| Stream + Isolated Errors | `10,000` | `~25 MiB` | `~3.6 MiB` | `2` | `6,030.1` | `59,280 KiB` | `9,996` succeeded, `4` failed cleanly |
| Stream + Last-Item Dup ID | `10,000` | `~25 MiB` | *not written* | `1` | `5,904.5` | `59,184 KiB` | Duplicate `MEM-000000` caught; `--out` absent |
| Collected JSON (no `--ndjson-out`) | `10,000` | `24.99 MiB` | collected | `0` | `6,002.7` | `202,624 KiB` (`197.88 MiB`) | `3.43x` higher RSS due to $O(N)$ buffering |

---

## 3. Functional Guarantees Preserved Under Streaming

- **Within-Chunk & Cross-Chunk Duplicate Rejection:** Verified in CLI subprocess benchmarks (`N=10,000` failing at index `9,999`) and automated regression tests (`tests/integration/test_ndjson_and_schedule_guards.py`) for within-chunk, adjacent-chunk, first-position, final-position, and first-to-final spanning duplicates.
- **No Misleading Summary or Partial File:** Atomic temporary-file staging (`_open_safe_output_writer`) guarantees zero output file creation on failure; stdout mode terminates with `batch_error` (`exit=1`) and never emits `batch_summary`.
- **Error Isolation & Determinism:** Malformed items (`exit=2`) produce isolated item errors while remaining valid items succeed identically across `SEQUENTIAL` and `PROCESS_POOL` execution (`INV-11`).
