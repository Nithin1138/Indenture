# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `d00aae6` *(measured on identical code bytes prior to final freeze commit)* | **uv.lock:** `sha256:4e6fc67f35a6c98ba0d814cca98b4585b7ee577df8c962661e9eb7b8d9f37a68`
- **Measured At (UTC):** `2026-12-06T04:14:23.820931+00:00` | **Peak Self RSS:** `1331984` KiB | **Peak Single Worker RSS (`RUSAGE_CHILDREN`):** `50944` KiB
- **Spawn Pool Startup Overhead:** `159.83` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `2.464` | `1.579` | `1.711` | `1.757` | `633.4` | `138.0` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `2.259` | `2.196` | `2.292` | `2.321` | `455.4` | `205.8` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `2.716` | `2.573` | `2.669` | `2.678` | `388.6` | `238.6` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `1.585` | `1.549` | `1.631` | `1.642` | `645.6` | `137.8` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `1.592` | `1.410` | `1.473` | `1.497` | `709.0` | `114.5` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (End-to-End Batch 5Y (receipt=OFF, ARSC=OFF)) | `0.781` | `0.858` | `1280.0` | `38.9` |
| `reg_receipt_only` (End-to-End Batch 5Y (receipt=ON, ARSC=OFF)) | `1.593` | `1.653` | `627.6` | `138.1` |
| `reg_receipt_and_arsc` (End-to-End Batch 5Y (receipt=ON, ARSC=ON)) | `2.304` | `2.394` | `434.1` | `145.5` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `2.17` | `461.3` | `148.67` | `6.7` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `18.55` | `539.1` | `186.72` | `53.6` | `0.10x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `83.66` | `597.6` | `205.96` | `242.8` | `0.41x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `167.10` | `598.4` | `233.96` | `427.4` | `0.71x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `407.75` | `613.1` | `327.85` | `762.5` | `1.24x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `865.74` | `577.5` | `459.46` | `1088.2` | `1.88x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1694.79` | `590.0` | `796.71` | `1255.2` | `2.13x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4039.17` | `618.9` | `1832.18` | `1364.5` | `2.20x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `16432.26` | `608.6` | `6647.01` | `1504.4` | `2.47x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5153.93` | `1940.3` | `1905.62` | `5247.6` | `2.70x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `51401.36` | `1945.5` | `18777.12` | `5325.6` | `2.74x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:53:canonical_json_encode` | `2600` | `0.2131` | `0.4660` | `15.60%` |
| `decimals.py:284:<genexpr>` | `1336560` | `0.0938` | `0.0938` | `6.86%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0875` | `0.0875` | `6.41%` |
| `~:0:<built-in method builtins.isinstance>` | `1971138` | `0.0836` | `0.1012` | `6.12%` |
| `~:0:<method 'join' of 'str' objects>` | `60441` | `0.0719` | `0.5016` | `5.26%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0682` | `0.1302` | `4.99%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0621` | `0.0621` | `4.54%` |
| `decimals.py:227:canonical_output_decimal_str` | `49600` | `0.0571` | `0.2466` | `4.18%` |
| `context.py:177:<genexpr>` | `97920` | `0.0337` | `0.0495` | `2.47%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0282` | `0.0434` | `2.07%` |

## 5. Concurrent HTTP API Service Benchmarks (`FastAPI + Uvicorn`)

- **Server Process (`FASTAPI_ASGI_EXECUTOR`, `workers=1`):** Process CPU time `4666.92` ms | Peak Server RSS `1331984` KiB

| Scenario | Conc | Reqs | Status | OK/Fail | P50 (ms) | P95 (ms) | P99 (ms) | Req/s | Eff val/s |
|---|---:|---:|---:|:---:|---:|---:|---:|---:|---:|
| `api_price_baseline` (POST /valuations/price (receipt=ON, risk=OFF, ARSC=OFF)) | `8` | `200` | `200` | `200/0` | `18.656` | `24.748` | `31.790` | `420.6` | `420.6` |
| `api_price_full_arsc_risk` (POST /valuations/price (receipt=ON, risk=ON, ARSC=ON)) | `8` | `200` | `200` | `200/0` | `27.884` | `37.508` | `42.085` | `283.4` | `283.4` |
| `api_price_stale_reject` (POST /valuations/price Stale Quote Reject (HTTP 422)) | `8` | `200` | `422` | `200/0` | `5.089` | `7.025` | `8.071` | `1545.9` | `1545.9` |
| `api_price_invalid_contract` (POST /valuations/price Invalid Schema Reject (HTTP 422)) | `8` | `200` | `422` | `200/0` | `1.684` | `2.609` | `2.946` | `4488.1` | `4488.1` |
| `api_batch_50` (POST /valuations/batch (50 items/req, receipt=ON)) | `4` | `24` | `200` | `24/0` | `355.883` | `434.017` | `438.448` | `10.4` | `521.5` |

## 6. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `159.83` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety (`O(chunk_size)` host RAM):** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives parent process peak RSS to `1331984` KiB (`RUSAGE_SELF`) and single-worker peak RSS to `50944` KiB (`RUSAGE_CHILDREN`) due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` uses `O(chunk_size)` bounded host RAM via a temporary disk-backed SQLite uniqueness index (`DiskBackedItemIdIndex`, 1 MiB page cache) up to `MAX_BATCH_ITEMS=100,000`.

