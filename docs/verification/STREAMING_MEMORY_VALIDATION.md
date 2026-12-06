# Streaming Memory & Process-Level Peak RSS Validation

> **Status:** Executed & Measured (`macOS-27.2.0-arm64`, Python `3.12.13`, `/usr/bin/time -l` kernel `maximum resident set size`)

---

## 1. Memory & Disk Complexity Accounting

Indenture separates its batch output and deduplication modes explicitly so callers never confuse in-memory JSON collection with bounded-memory NDJSON streaming:

1. **Streaming NDJSON Mode (`indenture batch --input-format ndjson --lean --ndjson-out --chunk-size C`):**
   - **Process Heap RAM:** $O(C)$ where $C$ is `--chunk-size` (`1..5000`). Input items are parsed and valued one chunk of size $C$ at a time (`_open_ndjson_manifest_stream` + `iter_batch_chunk_valuations`).
   - **Cross-Chunk Uniqueness Index (`DiskBackedItemIdIndex`):** Stores unique `item_id` strings in an unlogged temporary SQLite `WITHOUT ROWID` table (`PRAGMA cache_size = -1024`, capping page cache at `1 MiB` regardless of $N$) backed by a staging buffer of at most $C$ entries. Thus heap deduplication overhead stays $O(C + \text{1 MiB})$, while temporary disk storage scales as $O(N)$.
2. **Collected JSON Output Mode (`indenture batch` without `--ndjson-out`, or non-`--lean` receipts):**
   - Materializes all $N$ `BatchItemResult` objects (and optional `~51 KB` canonical receipts) before emitting a single sorted JSON document, scaling host RAM as $O(N)$.

---

## 2. Independent Process-Level Peak RSS Measurements Up to `100,000` Records (`/usr/bin/time -l`)

Measured on fresh isolated subprocesses running `.venv/bin/indenture batch --manifest <file> --input-format ndjson --mode SEQUENTIAL --chunk-size 250 --lean`:

| Workload | `N` | Input Size | Output Size | Exit Code | Wall Time (ms) | Kernel Peak RSS (`KiB` / `MiB`) | Behavior Verified |
|---|---:|---:|---:|---:|---:|---:|---|
| Streaming (`--ndjson-out`) | `2,000` | `4.97 MiB` | `0.72 MiB` | `0` | `2,481.1` | `57,968 KiB` (`56.61 MiB`) | Baseline stream floor |
| Streaming (`--ndjson-out`) | `10,000` | `24.86 MiB` | `3.59 MiB` | `0` | `11,929.8` | `58,480 KiB` (`57.11 MiB`) | `5x` input, `+0.50 MiB` RSS |
| Streaming (`--ndjson-out`) | `30,000` | `74.59 MiB` | `10.80 MiB` | `0` | `35,582.0` | `59,328 KiB` (`57.94 MiB`) | `15x` input, `+1.33 MiB` RSS |
| Streaming (`--ndjson-out`) | **`100,000`** | **`248.62 MiB`** | **`36.04 MiB`** | **`0`** | **`118,573.0`** | **`60,576 KiB` (`59.16 MiB`)** | **`50x` (`MAX_BATCH_ITEMS`), only `+2.55 MiB` total RSS growth (`<= 60 MiB`)** |
| Stream + Last-Item Dup (`100k`) | `100,000` | `248.62 MiB` | *not written* | `1` | `117,680.1` | `60,496 KiB` (`59.08 MiB`) | Duplicate `MEM-000000` caught across 400 chunks; `--out` absent |
| Collected JSON (no `--ndjson-out`) | `10,000` | `24.86 MiB` | collected | `0` | `11,949.2` | `204,208 KiB` (`199.42 MiB`) | `3.49x` higher RSS at `10k` due to $O(N)$ buffering |

---

## 3. Functional Guarantees Preserved Under Streaming

- **Within-Chunk & Cross-Chunk Duplicate Rejection:** Verified up to the hard `MAX_BATCH_ITEMS = 100,000` ceiling (duplicate at index `99,999` across `400` chunks fails cleanly with `rc=1` and zero output file leakage) plus automated tests ([test_ndjson_and_schedule_guards.py](../../tests/integration/test_ndjson_and_schedule_guards.py)) for within-chunk, adjacent-chunk, first-position, final-position, and first-to-final spanning duplicates.
- **No Misleading Summary or Partial File:** Atomic temporary-file staging (`_open_safe_output_writer`) guarantees zero output file creation on failure; stdout mode terminates with `batch_error` (`exit=1`) and never emits `batch_summary`.
- **Error Isolation & Determinism:** Malformed items (`exit=2`) produce isolated item errors while remaining valid items succeed identically across `SEQUENTIAL` and `PROCESS_POOL` execution (`INV-11`).
