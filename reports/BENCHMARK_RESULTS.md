# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `b440b25` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T19:50:19.586877+00:00` | **Peak Self RSS:** `1325952` KiB | **Peak Single Worker RSS (`RUSAGE_CHILDREN`):** `78800` KiB
- **Spawn Pool Startup Overhead:** `161.00` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `6.190` | `1.594` | `1.808` | `1.955` | `627.5` | `138.2` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `2.228` | `2.152` | `2.255` | `2.294` | `464.7` | `205.9` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `2.640` | `2.601` | `2.799` | `2.824` | `384.5` | `238.0` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `1.626` | `1.541` | `1.650` | `1.724` | `649.0` | `137.2` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `1.476` | `1.391` | `1.531` | `1.571` | `718.7` | `114.2` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (End-to-End Batch 5Y (receipt=OFF, ARSC=OFF)) | `0.768` | `0.827` | `1302.8` | `38.9` |
| `reg_receipt_only` (End-to-End Batch 5Y (receipt=ON, ARSC=OFF)) | `1.576` | `1.790` | `634.7` | `137.4` |
| `reg_receipt_and_arsc` (End-to-End Batch 5Y (receipt=ON, ARSC=ON)) | `2.293` | `2.467` | `436.1` | `145.4` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `2.16` | `463.7` | `149.05` | `6.7` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `18.13` | `551.6` | `192.48` | `52.0` | `0.09x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `100.91` | `495.5` | `248.11` | `201.5` | `0.41x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `162.53` | `615.3` | `231.49` | `432.0` | `0.70x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `420.62` | `594.4` | `332.53` | `751.8` | `1.26x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `907.09` | `551.2` | `563.70` | `887.0` | `1.61x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1867.67` | `535.4` | `932.52` | `1072.4` | `2.00x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4076.82` | `613.2` | `1899.66` | `1316.0` | `2.15x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `16526.99` | `605.1` | `7044.23` | `1419.6` | `2.35x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5126.26` | `1950.7` | `1946.92` | `5136.3` | `2.63x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `51819.04` | `1929.8` | `20087.96` | `4978.1` | `2.58x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:53:canonical_json_encode` | `2600` | `0.2159` | `0.5471` | `14.69%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.1412` | `0.2048` | `9.61%` |
| `decimals.py:284:<genexpr>` | `1336560` | `0.0945` | `0.0945` | `6.43%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0897` | `0.0897` | `6.11%` |
| `~:0:<built-in method builtins.isinstance>` | `1971138` | `0.0865` | `0.1047` | `5.88%` |
| `~:0:<method 'join' of 'str' objects>` | `60441` | `0.0735` | `0.5107` | `5.00%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0636` | `0.0636` | `4.33%` |
| `decimals.py:227:canonical_output_decimal_str` | `49600` | `0.0589` | `0.2524` | `4.01%` |
| `context.py:177:<genexpr>` | `97920` | `0.0342` | `0.0504` | `2.33%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0296` | `0.0452` | `2.01%` |

## 5. Concurrent HTTP API Service Benchmarks (`FastAPI + Uvicorn`)

- **Server Process (`UVICORN_LOOPBACK_TCP`, `workers=1`):** Process CPU time `4210.10` ms | Peak Server RSS `78800` KiB

| Scenario | Conc | Reqs | Status | OK/Fail | P50 (ms) | P95 (ms) | P99 (ms) | Req/s | Eff val/s |
|---|---:|---:|---:|:---:|---:|---:|---:|---:|---:|
| `api_price_baseline` (POST /valuations/price (receipt=ON, risk=OFF, ARSC=OFF)) | `8` | `200` | `200` | `200/0` | `17.012` | `20.831` | `25.738` | `466.0` | `466.0` |
| `api_price_full_arsc_risk` (POST /valuations/price (receipt=ON, risk=ON, ARSC=ON)) | `8` | `200` | `200` | `200/0` | `26.448` | `35.179` | `38.746` | `294.9` | `294.9` |
| `api_price_stale_reject` (POST /valuations/price Stale Quote Reject (HTTP 422)) | `8` | `200` | `422` | `200/0` | `3.804` | `5.706` | `6.548` | `2014.9` | `2014.9` |
| `api_price_invalid_contract` (POST /valuations/price Invalid Schema Reject (HTTP 422)) | `8` | `200` | `422` | `200/0` | `1.400` | `1.487` | `1.521` | `5572.8` | `5572.8` |
| `api_batch_50` (POST /valuations/batch (50 items/req, receipt=ON)) | `4` | `24` | `200` | `24/0` | `344.627` | `356.827` | `401.743` | `11.5` | `574.7` |

## 6. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `161.00` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety (`O(chunk_size)` host RAM):** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives parent process peak RSS to `1325952` KiB (`RUSAGE_SELF`) and single-worker peak RSS to `78800` KiB (`RUSAGE_CHILDREN`) due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` uses `O(chunk_size)` bounded host RAM via a temporary disk-backed SQLite uniqueness index (`DiskBackedItemIdIndex`, 1 MiB page cache) up to `MAX_BATCH_ITEMS=100,000`.

