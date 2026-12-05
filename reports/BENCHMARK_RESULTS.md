# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `8d6a6d1` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T17:46:04.395821+00:00` | **Peak Self RSS:** `1488880` KiB
- **Spawn Pool Startup Overhead:** `135.37` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `8.346` | `1.242` | `1.293` | `1.326` | `805.2` | `165.5` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `11.556` | `1.849` | `1.969` | `1.971` | `541.0` | `201.6` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `14.359` | `2.227` | `2.285` | `2.286` | `449.1` | `235.4` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `7.513` | `1.219` | `1.286` | `1.319` | `820.5` | `134.2` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `6.903` | `1.118` | `2.996` | `3.179` | `894.8` | `110.6` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (Regular 5Y (receipt=OFF, ARSC=OFF)) | `0.460` | `0.467` | `2174.9` | `36.0` |
| `reg_receipt_only` (Regular 5Y (receipt=ON, ARSC=OFF)) | `1.244` | `1.316` | `804.1` | `133.1` |
| `reg_receipt_and_arsc` (Regular 5Y (receipt=ON, ARSC=ON)) | `1.939` | `2.003` | `515.8` | `141.1` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `1.74` | `574.1` | `126.08` | `7.9` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `16.51` | `605.9` | `153.43` | `65.2` | `0.11x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `81.33` | `614.8` | `173.47` | `288.2` | `0.47x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `159.48` | `627.0` | `201.60` | `496.0` | `0.79x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `397.15` | `629.5` | `273.59` | `913.8` | `1.45x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `796.72` | `627.6` | `391.10` | `1278.5` | `2.04x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1595.49` | `626.8` | `726.90` | `1375.7` | `2.19x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4151.76` | `602.2` | `1701.52` | `1469.3` | `2.44x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `17824.66` | `561.0` | `6808.22` | `1468.8` | `2.62x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5399.17` | `1852.1` | `2030.86` | `4924.0` | `2.66x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `51111.18` | `1956.5` | `18023.05` | `5548.5` | `2.84x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:50:canonical_json_encode` | `2600` | `0.2031` | `0.4522` | `15.08%` |
| `decimals.py:267:<genexpr>` | `1336560` | `0.0923` | `0.0923` | `6.85%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0873` | `0.0873` | `6.48%` |
| `~:0:<built-in method builtins.isinstance>` | `1970730` | `0.0841` | `0.1020` | `6.24%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0710` | `0.4881` | `5.27%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0658` | `0.1277` | `4.89%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0619` | `0.0619` | `4.60%` |
| `decimals.py:210:canonical_output_decimal_str` | `49600` | `0.0556` | `0.2429` | `4.13%` |
| `context.py:177:<genexpr>` | `97920` | `0.0334` | `0.0494` | `2.48%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0287` | `0.0436` | `2.13%` |

## 5. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `135.37` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety:** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives peak process RSS above `1488880` KiB due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` streams chunk-by-chunk in `O(chunk_size)` RAM up to `MAX_BATCH_ITEMS=100,000`.

