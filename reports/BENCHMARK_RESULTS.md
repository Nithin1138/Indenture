# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `dea2609` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T18:46:01.678231+00:00` | **Peak Self RSS:** `1488960` KiB
- **Spawn Pool Startup Overhead:** `133.87` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `8.603` | `1.285` | `1.452` | `1.502` | `778.1` | `165.8` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `11.780` | `1.867` | `1.961` | `1.989` | `535.5` | `201.8` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `14.481` | `2.256` | `2.348` | `2.384` | `443.3` | `235.6` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `7.617` | `1.199` | `1.276` | `1.299` | `834.1` | `133.8` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `6.911` | `1.075` | `1.141` | `1.149` | `930.1` | `110.3` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (Regular 5Y (receipt=OFF, ARSC=OFF)) | `0.452` | `0.471` | `2209.9` | `36.1` |
| `reg_receipt_only` (Regular 5Y (receipt=ON, ARSC=OFF)) | `1.233` | `1.310` | `811.3` | `133.3` |
| `reg_receipt_and_arsc` (Regular 5Y (receipt=ON, ARSC=ON)) | `1.938` | `2.023` | `516.1` | `141.0` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `1.71` | `583.6` | `126.62` | `7.9` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `17.13` | `583.7` | `160.57` | `62.3` | `0.11x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `81.06` | `616.9` | `175.54` | `284.8` | `0.46x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `163.83` | `610.4` | `207.61` | `481.7` | `0.79x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `393.88` | `634.7` | `286.51` | `872.6` | `1.37x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `805.76` | `620.5` | `396.35` | `1261.5` | `2.03x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1598.42` | `625.6` | `743.74` | `1344.6` | `2.15x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4183.60` | `597.6` | `1583.38` | `1578.9` | `2.64x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `16749.72` | `597.0` | `6560.67` | `1524.2` | `2.55x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5172.03` | `1933.5` | `1854.32` | `5392.8` | `2.79x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `50942.03` | `1963.0` | `17533.79` | `5703.3` | `2.91x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:50:canonical_json_encode` | `2600` | `0.2000` | `0.4472` | `14.97%` |
| `decimals.py:267:<genexpr>` | `1336560` | `0.0913` | `0.0913` | `6.83%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0866` | `0.0866` | `6.48%` |
| `~:0:<built-in method builtins.isinstance>` | `1970730` | `0.0835` | `0.1009` | `6.25%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0705` | `0.4828` | `5.28%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0652` | `0.1276` | `4.88%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0624` | `0.0624` | `4.67%` |
| `decimals.py:210:canonical_output_decimal_str` | `49600` | `0.0552` | `0.2410` | `4.13%` |
| `context.py:177:<genexpr>` | `97920` | `0.0332` | `0.0487` | `2.49%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0277` | `0.0426` | `2.07%` |

## 5. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `133.87` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety:** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives peak process RSS above `1488960` KiB due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` streams chunk-by-chunk in `O(chunk_size)` RAM up to `MAX_BATCH_ITEMS=100,000`.

