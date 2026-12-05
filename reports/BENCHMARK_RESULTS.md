# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `e262f6c` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T15:51:05.883733+00:00` | **Peak Self RSS:** `1728560` KiB
- **Spawn Pool Startup Overhead:** `154.08` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `8.432` | `1.335` | `1.429` | `1.444` | `749.2` | `164.6` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `11.838` | `1.989` | `2.444` | `2.720` | `502.9` | `200.8` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `15.116` | `2.333` | `2.460` | `2.466` | `428.7` | `233.8` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `8.619` | `1.365` | `1.969` | `2.125` | `732.8` | `133.3` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `13.830` | `1.178` | `1.390` | `1.471` | `848.5` | `109.0` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (Regular 5Y (receipt=OFF, ARSC=OFF)) | `0.457` | `0.472` | `2188.9` | `35.1` |
| `reg_receipt_only` (Regular 5Y (receipt=ON, ARSC=OFF)) | `1.254` | `1.344` | `797.3` | `132.2` |
| `reg_receipt_and_arsc` (Regular 5Y (receipt=ON, ARSC=ON)) | `2.317` | `2.940` | `431.6` | `139.9` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `1.73` | `577.1` | `133.08` | `7.5` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `19.87` | `503.3` | `168.01` | `59.5` | `0.12x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `83.88` | `596.1` | `202.05` | `247.5` | `0.42x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `169.33` | `590.6` | `239.14` | `418.2` | `0.71x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `451.09` | `554.2` | `303.94` | `822.5` | `1.48x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `835.19` | `598.7` | `419.80` | `1191.0` | `1.99x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1663.52` | `601.1` | `664.43` | `1505.0` | `2.50x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4155.66` | `601.6` | `1644.22` | `1520.5` | `2.53x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `16824.22` | `594.4` | `6829.77` | `1464.2` | `2.46x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `55258.32` | `1809.7` | `18758.21` | `5331.0` | `2.95x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:50:canonical_json_encode` | `2600` | `0.2055` | `0.4542` | `15.26%` |
| `decimals.py:267:<genexpr>` | `1336560` | `0.0919` | `0.0919` | `6.82%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0875` | `0.0875` | `6.49%` |
| `~:0:<built-in method builtins.isinstance>` | `1970725` | `0.0837` | `0.1032` | `6.21%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0708` | `0.4893` | `5.25%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0659` | `0.1277` | `4.89%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0618` | `0.0618` | `4.59%` |
| `decimals.py:210:canonical_output_decimal_str` | `49600` | `0.0560` | `0.2427` | `4.16%` |
| `context.py:177:<genexpr>` | `97920` | `0.0336` | `0.0494` | `2.50%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0288` | `0.0437` | `2.13%` |

## 5. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `154.08` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch Safety:** `MAX_BATCH_ITEMS=100,000` and chunked `ProcessPoolExecutor` dispatch prevent worker starvation and memory spikes under 10x.

