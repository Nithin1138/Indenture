# Indenture — Performance, Batch Scalability & Profiling Report

- **Engine Version:** `0.1.0` | **Benchmark Profile:** `standard`
- **OS / CPU / Python:** `Darwin-27.2.0` (`arm64`, `10` logical CPUs), Python `3.12.13`
- **Git Commit:** `d2f13ab` | **uv.lock:** `sha256:c200af73c55f5784e8ccbf7514ee9385c70f6c463d974479a7b7aeef5eca15c0`
- **Measured At (UTC):** `2026-12-05T19:29:18.925749+00:00` | **Peak Self RSS:** `1326336` KiB | **Peak Single Worker RSS (`RUSAGE_CHILDREN`):** `79328` KiB
- **Spawn Pool Startup Overhead:** `147.24` ms | **Measured Break-Even Threshold:** `N >= 250` (configured `AUTO` threshold: `250`)

## 1. Single-Instrument Cold vs. Warmed Latency & Throughput

| Workload | Cold (ms) | Warm P50 (ms) | Warm P95 (ms) | Warm P99 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|---:|---:|
| `single_regular_bullet` (5Y USD 30/360 Regular Semi-Annual) | `1.749` | `1.274` | `1.344` | `1.443` | `784.7` | `134.6` |
| `single_irregular_stub` (6Y INR ACT/365F SHORT_INITIAL + T+1 Holiday Lag) | `1.983` | `1.883` | `1.961` | `1.995` | `531.2` | `202.3` |
| `single_eom_leap` (5Y USD ACT/ACT ISDA EOM Leap Quarterly) | `2.346` | `2.274` | `2.356` | `2.368` | `439.8` | `235.4` |
| `single_negative_yield` (5Y EUR Negative Yield (-50 bps)) | `1.308` | `1.233` | `1.309` | `1.335` | `811.1` | `134.6` |
| `single_icma_eom` (7Y EUR ACT/ACT ICMA Annual EOM) | `1.166` | `1.089` | `1.157` | `1.197` | `917.9` | `111.2` |

## 2. Receipt & ARSC Overhead Comparison

| Configuration | Warm P50 (ms) | Warm P95 (ms) | Throughput (val/s) | Traced Peak (KiB) |
|---|---:|---:|---:|---:|
| `reg_no_receipt_no_arsc` (End-to-End Batch 5Y (receipt=OFF, ARSC=OFF)) | `0.456` | `0.520` | `2192.1` | `36.2` |
| `reg_receipt_only` (End-to-End Batch 5Y (receipt=ON, ARSC=OFF)) | `1.271` | `1.339` | `786.9` | `134.6` |
| `reg_receipt_and_arsc` (End-to-End Batch 5Y (receipt=ON, ARSC=ON)) | `1.975` | `2.058` | `506.4` | `141.9` |

## 3. Sequential vs. Spawn Process-Pool Scaling Curve (`INV-11` Parity)

| Batch Size | Receipt Mode | Workers | Seq Wall (ms) | Seq (val/s) | Pool Wall (ms) | Pool (val/s) | Speedup | INV-11 Parity |
|---:|:---|---:|---:|---:|---:|---:|---:|:---:|
| `1` | full (`emit_receipt=ON`) | `4` | `1.70` | `587.1` | `137.25` | `7.3` | `0.01x` | PASS |
| `10` | full (`emit_receipt=ON`) | `4` | `17.86` | `559.9` | `173.44` | `57.7` | `0.10x` | PASS |
| `50` | full (`emit_receipt=ON`) | `4` | `85.74` | `583.2` | `191.97` | `260.5` | `0.45x` | PASS |
| `100` | full (`emit_receipt=ON`) | `4` | `163.72` | `610.8` | `223.15` | `448.1` | `0.73x` | PASS |
| `250` | full (`emit_receipt=ON`) | `4` | `410.54` | `608.9` | `301.79` | `828.4` | `1.36x` | PASS |
| `500` | full (`emit_receipt=ON`) | `4` | `815.94` | `612.8` | `462.98` | `1080.0` | `1.76x` | PASS |
| `1000` | full (`emit_receipt=ON`) | `4` | `1716.31` | `582.6` | `871.85` | `1147.0` | `1.97x` | PASS |
| `2500` | full (`emit_receipt=ON`) | `4` | `4107.29` | `608.7` | `1794.39` | `1393.2` | `2.29x` | PASS |
| `10000` | full (`emit_receipt=ON`) | `4` | `16689.48` | `599.2` | `6921.23` | `1444.8` | `2.41x` | PASS |
| `10000` | lean (`emit_receipt=OFF`) | `4` | `5143.50` | `1944.2` | `1893.52` | `5281.2` | `2.72x` | PASS |
| `100000` | lean (`emit_receipt=OFF`) | `4` | `51332.16` | `1948.1` | `18585.21` | `5380.6` | `2.76x` | PASS |

## 4. Measured `cProfile` Top CPU Hotspots

| Frame (`file:line:func`) | Calls | Self Time (s) | Cumulative (s) | Self Share |
|---|---:|---:|---:|---:|
| `canonical.py:53:canonical_json_encode` | `2600` | `0.2186` | `0.4768` | `15.76%` |
| `decimals.py:284:<genexpr>` | `1336560` | `0.0922` | `0.0922` | `6.65%` |
| `~:0:<method 'exp' of 'decimal.Context' objects>` | `10800` | `0.0887` | `0.0887` | `6.40%` |
| `~:0:<built-in method builtins.isinstance>` | `1970730` | `0.0855` | `0.1033` | `6.16%` |
| `~:0:<method 'join' of 'str' objects>` | `60440` | `0.0728` | `0.5083` | `5.25%` |
| `canonical.py:24:_encode_json_string` | `540720` | `0.0673` | `0.1314` | `4.85%` |
| `~:0:<method 'match' of 're.Pattern' objects>` | `540960` | `0.0641` | `0.0641` | `4.62%` |
| `decimals.py:227:canonical_output_decimal_str` | `49600` | `0.0577` | `0.2470` | `4.16%` |
| `context.py:177:<genexpr>` | `97920` | `0.0339` | `0.0500` | `2.44%` |
| `intervals.py:111:_outward_contexts` | `22600` | `0.0292` | `0.0447` | `2.11%` |

## 5. Concurrent HTTP API Service Benchmarks (`FastAPI + Uvicorn`)

- **Server Process (`UVICORN_LOOPBACK_TCP`, `workers=1`):** Process CPU time `4176.82` ms | Peak Server RSS `79328` KiB

| Scenario | Conc | Reqs | Status | OK/Fail | P50 (ms) | P95 (ms) | P99 (ms) | Req/s | Eff val/s |
|---|---:|---:|---:|:---:|---:|---:|---:|---:|---:|
| `api_price_baseline` (POST /valuations/price (receipt=ON, risk=OFF, ARSC=OFF)) | `8` | `200` | `200` | `200/0` | `17.082` | `20.144` | `23.561` | `462.9` | `462.9` |
| `api_price_full_arsc_risk` (POST /valuations/price (receipt=ON, risk=ON, ARSC=ON)) | `8` | `200` | `200` | `200/0` | `26.001` | `35.776` | `38.733` | `300.8` | `300.8` |
| `api_price_stale_reject` (POST /valuations/price Stale Quote Reject (HTTP 422)) | `8` | `200` | `422` | `200/0` | `3.913` | `5.178` | `5.599` | `2006.3` | `2006.3` |
| `api_price_invalid_contract` (POST /valuations/price Invalid Schema Reject (HTTP 422)) | `8` | `200` | `422` | `200/0` | `1.412` | `1.554` | `1.577` | `5463.2` | `5463.2` |
| `api_batch_50` (POST /valuations/batch (50 items/req, receipt=ON)) | `4` | `24` | `200` | `24/0` | `341.096` | `375.339` | `377.977` | `11.5` | `575.2` |

## 6. Ten-Times Workload & Bottleneck Analysis (`PRD §16.4`)

- **IPC & Process Startup vs. Serialization:** Spawn-isolated process pools pay `147.24` ms startup plus Pydantic/JSON term-sheet pickling overhead; calibrating `DEFAULT_PARALLEL_THRESHOLD` (`250`) to the measured break-even point preserves fast sequential latency on small manifests while delivering multi-worker speedups on large batches.
- **Measured Profile Hotspots & Remediations:** Profiling confirmed canonical JSON string escaping as the primary single-core bottleneck prior to remediation; adding a strict ASCII fast-path (`_SAFE_ASCII_JSON_RE`) with zero output drift leaves the measured CPU distribution above balanced across dict traversal, `Decimal` formatting/exponentials, and schema validation, pointing to fingerprint-keyed schedule caching as the main 10x optimization for static contract quote ticks.
- **Bounded Batch & Memory Safety (`O(chunk_size + N)`):** Full-receipt monolithic scaling (`1..10,000` with sequential vs. spawn parity) drives parent process peak RSS to `1326336` KiB (`RUSAGE_SELF`) and single-worker peak RSS to `79328` KiB (`RUSAGE_CHILDREN`) due to materialized `~51 KB` receipts; `N=10,000` lean vs. `N=100,000` lean isolates exact `10x` compute scaling without full receipt allocation, and `indenture batch --lean --ndjson-out` uses `O(chunk_size + N)` total host memory (`O(chunk_size)` bounded worker/receipt RAM plus `O(N)` 32-byte SHA-256 `item_id` deduplication hashes up to `MAX_BATCH_ITEMS=100,000`).

