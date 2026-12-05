# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `e93fabe` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T17:15:03.952662+00:00` | **Peak Self RSS:** `1487680` KiB
- **Spawn Pool Startup Overhead:** `136.77` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `8.317` | `1.269` | `1.338` | `1.369` | `787.8` | `165.7` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `11.581` | `1.830` | `1.867` | `1.884` | `546.4` | `201.3` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `14.406` | `2.208` | `2.403` | `2.433` | `453.0` | `235.3` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `7.582` | `1.204` | `1.224` | `1.225` | `830.7` | `133.8` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `7.131` | `1.069` | `1.093` | `1.093` | `935.2` | `110.0` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (Regular 5Y (receipt=OFF, ARSC=OFF)) | `0.449` | `0.451` | `2225.1` | `36.5` |
| `reg_receipt_only` (Regular 5Y (receipt=ON, ARSC=OFF)) | `1.215` | `1.246` | `823.1` | `133.2` |
| `reg_receipt_and_arsc` (Regular 5Y (receipt=ON, ARSC=ON)) | `1.920` | `1.963` | `521.0` | `141.2` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `1.74` | `573.1` | `153.43` | `6.5` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `16.83` | `594.0` | `154.19` | `64.9` | `0.11x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `81.88` | `610.6` | `167.31` | `298.9` | `0.49x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `158.50` | `630.9` | `197.44` | `506.5` | `0.80x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `394.54` | `633.6` | `280.16` | `892.4` | `1.41x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `798.09` | `626.5` | `396.11` | `1262.3` | `2.01x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1574.59` | `635.1` | `723.01` | `1383.1` | `2.18x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4117.39` | `607.2` | `1785.03` | `1400.5` | `2.31x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `17728.05` | `564.1` | `6832.83` | `1463.5` | `2.59x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5149.45` | `1942.0` | `1932.15` | `5175.6` | `2.67x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `51527.43` | `1940.7` | `20957.73` | `4771.5` | `2.46x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:50:canonical_json_encode` | `2600` | `0.2345` | `0.5204` | `14.84%` |
| `decimals.py:267:<genexpr>` | `1336560` | `0.1028` | `0.1028` | `6.50%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.1001` | `0.1001` | `6.34%` |
| `~:0:<built-in method builtins.isinstance>` | `1970730` | `0.0961` | `0.1167` | `6.09%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0830` | `0.5556` | `5.26%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0748` | `0.1457` | `4.73%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0710` | `0.0710` | `4.50%` |
| `decimals.py:210:canonical_output_decimal_str` | `49600` | `0.0652` | `0.2770` | `4.13%` |
| `context.py:177:<genexpr>` | `97920` | `0.0389` | `0.0571` | `2.46%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0326` | `0.0499` | `2.06%` |

## 5. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `136.77` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety:** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives peak process RSS above `1487680` KiB due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` streams chunk-by-chunk in `O(chunk_size)` RAM up to `MAX_BATCH_ITEMS=100,000`.

