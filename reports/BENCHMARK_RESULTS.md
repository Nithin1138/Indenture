# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `f001c33` | **uv.lock:** `sha256:8455ff1150e98ea5d0fa97ea7caf91b1fd916aad8d4a89c26da580e569e7e7c6`
- **Measured At (UTC):** `2026-12-05T10:54:02.052212+00:00` | **Peak Self RSS:** `1489088` KiB
- **Spawn Pool Startup Overhead:** `132.91` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `8.386` | `1.224` | `1.262` | `1.277` | `817.1` | `164.4` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `11.344` | `1.828` | `1.919` | `1.960` | `546.9` | `200.7` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `14.165` | `2.231` | `2.282` | `2.299` | `448.2` | `234.6` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `7.400` | `1.184` | `1.197` | `1.200` | `844.3` | `133.2` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `6.681` | `1.055` | `1.089` | `1.101` | `947.9` | `109.9` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (Regular 5Y (receipt=OFF, ARSC=OFF)) | `0.448` | `0.470` | `2233.2` | `35.6` |
| `reg_receipt_only` (Regular 5Y (receipt=ON, ARSC=OFF)) | `1.224` | `1.244` | `817.1` | `132.2` |
| `reg_receipt_and_arsc` (Regular 5Y (receipt=ON, ARSC=ON)) | `1.917` | `1.946` | `521.6` | `140.6` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|---:|---:|---:|---:|---:|---:|:---:|
| `1` | `4` | `1.77` | `565.4` | `123.02` | `8.1` | `0.01x` | PASS |
| `10` | `4` | `16.30` | `613.6` | `147.56` | `67.8` | `0.11x` | PASS |
| `50` | `4` | `79.52` | `628.7` | `166.60` | `300.1` | `0.48x` | PASS |
| `100` | `4` | `158.87` | `629.5` | `195.06` | `512.7` | `0.81x` | PASS |
| `250` | `4` | `390.98` | `639.4` | `270.45` | `924.4` | `1.45x` | PASS |
| `500` | `4` | `783.73` | `638.0` | `380.99` | `1312.4` | `2.06x` | PASS |
| `1000` | `4` | `1610.06` | `621.1` | `636.53` | `1571.0` | `2.53x` | PASS |
| `2500` | `4` | `4150.49` | `602.3` | `1568.78` | `1593.6` | `2.65x` | PASS |
| `10000` | `4` | `16381.03` | `610.5` | `6123.89` | `1632.9` | `2.67x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:50:canonical_json_encode` | `2600` | `0.1989` | `0.4497` | `14.92%` |
| `decimals.py:267:<genexpr>` | `1336560` | `0.0907` | `0.0907` | `6.80%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0865` | `0.0865` | `6.49%` |
| `~:0:<built-in method builtins.isinstance>` | `1970725` | `0.0829` | `0.1002` | `6.22%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0707` | `0.4846` | `5.31%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0653` | `0.0653` | `4.90%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0652` | `0.1305` | `4.89%` |
| `decimals.py:210:canonical_output_decimal_str` | `49600` | `0.0551` | `0.2403` | `4.13%` |
| `context.py:177:<genexpr>` | `97920` | `0.0333` | `0.0492` | `2.50%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0277` | `0.0425` | `2.08%` |

## 5. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `132.91` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch Safety:** `MAX_BATCH_ITEMS=100,000` and chunked `ProcessPoolExecutor` dispatch prevent worker starvation and memory spikes under 10x.

