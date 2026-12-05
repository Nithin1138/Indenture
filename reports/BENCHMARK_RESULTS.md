# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `6aa0338` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T18:51:24.672312+00:00` | **Peak Self RSS:** `1488752` KiB
- **Spawn Pool Startup Overhead:** `138.61` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `8.576` | `1.242` | `1.348` | `1.362` | `805.4` | `165.5` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `11.585` | `1.831` | `1.906` | `1.920` | `546.0` | `202.2` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `14.332` | `2.214` | `2.273` | `2.298` | `451.6` | `235.6` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `7.587` | `1.201` | `1.289` | `1.353` | `832.9` | `134.3` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `6.855` | `1.079` | `1.129` | `1.131` | `927.0` | `110.5` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (Regular 5Y (receipt=OFF, ARSC=OFF)) | `0.446` | `0.487` | `2242.6` | `36.1` |
| `reg_receipt_only` (Regular 5Y (receipt=ON, ARSC=OFF)) | `1.226` | `1.342` | `815.9` | `133.2` |
| `reg_receipt_and_arsc` (Regular 5Y (receipt=ON, ARSC=ON)) | `1.921` | `2.038` | `520.5` | `141.4` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `1.89` | `528.4` | `127.29` | `7.9` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `16.86` | `593.2` | `157.21` | `63.6` | `0.11x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `80.86` | `618.3` | `173.98` | `287.4` | `0.46x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `158.30` | `631.7` | `205.73` | `486.1` | `0.77x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `392.10` | `637.6` | `279.18` | `895.5` | `1.40x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `791.67` | `631.6` | `396.02` | `1262.6` | `2.00x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1583.97` | `631.3` | `764.74` | `1307.6` | `2.07x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4134.64` | `604.6` | `1649.95` | `1515.2` | `2.51x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `16635.34` | `601.1` | `6629.24` | `1508.5` | `2.51x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5153.14` | `1940.6` | `1866.45` | `5357.8` | `2.76x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `50697.90` | `1972.5` | `17755.05` | `5632.2` | `2.86x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:50:canonical_json_encode` | `2600` | `0.2026` | `0.4496` | `15.09%` |
| `decimals.py:267:<genexpr>` | `1336560` | `0.0911` | `0.0911` | `6.79%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0871` | `0.0871` | `6.49%` |
| `~:0:<built-in method builtins.isinstance>` | `1970730` | `0.0836` | `0.1010` | `6.23%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0707` | `0.4849` | `5.26%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0652` | `0.1272` | `4.86%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0621` | `0.0621` | `4.63%` |
| `decimals.py:210:canonical_output_decimal_str` | `49600` | `0.0565` | `0.2430` | `4.21%` |
| `context.py:177:<genexpr>` | `97920` | `0.0335` | `0.0492` | `2.50%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0279` | `0.0429` | `2.08%` |

## 5. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `138.61` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety:** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives peak process RSS above `1488752` KiB due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` streams chunk-by-chunk in `O(chunk_size)` RAM up to `MAX_BATCH_ITEMS=100,000`.

